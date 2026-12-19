"""Integration Composer: SPAF v36-lite executable unit window relocation.

Self-contained ARM64 relocation engine (ZERO imports from ``src/z8aio/``):
- Allocates ``spaf.core`` (1,552 B, 0x1000-aligned) and ``spaf.arena`` (7,600 B,
  0x1000-aligned) exclusively through FKB ``CodeAllocator`` respecting
  ``policies/resource-allocation.yaml`` (never hardcoding target VAs).
- Re-encodes internal/cross-unit and external ``b``/``bl`` branches, ``movz``/``movk``
  32-bit VA loads, and 4-byte aligned ``word32`` literal pointers.
- Verifies post-relocation structural equivalence via Capstone and asserts zero
  stale references to the original upstream windows.
- Stores mutable scratch handoff ``SpafWorkingState`` in
  ``ctx.shared_state["spaf_working"]`` along with ``relocated_spaf``,
  ``core_alloc``, and ``arena_alloc``, and emits ``INTEGRATION_DERIVED``
  modifications superseding the raw ``spaf`` upstream modifications.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import capstone

from adapters.spaf.adapter import (
    SpafHarvestData,
    SpafHookData,
    SpafPatchData,
    SpafSpanData,
    SpafUnitData,
)
from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.core.ids import sha256_bytes
from framework.integration.base import (
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import (
    ByteWrite,
    CodeRelocation,
    Hook,
    InstructionPatch,
)
from framework.resources.registry import Allocation, ResourceKind

DEFAULT_VA_BASE = 0x40160000
DEFAULT_MAIN_LEN = 81_807_709
DEFAULT_IMAGE_HI_MARGIN = 0x60000
IMM16_MASK = 0x001FFFE0  # ARM64 bits [20:5]

POLICY_SLOT_CORE = "spaf.core"
POLICY_SLOT_ARENA = "spaf.arena"
UNIT_ALIGNMENT = 0x1000
INTEGRATION_FEATURE_ID = "integration.spaf_relocation"

_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
_MD.detail = False


@dataclass(frozen=True)
class AbsRef:
    """Classified VA-domain reference discovered inside a binary code unit."""

    kind: str  # branch | word32 | movzmovk
    offset: int  # byte offset within unit (for movzmovk, offset of movz)
    value: int  # referenced target VA
    note: str = ""


@dataclass
class SpafWorkingState:
    """Mutable scratch handoff shared across SPAF integration composers.

    Tracks the evolving ``SpafHarvestData`` plus the currently active
    modification ID for each unit, span, hook, and patch so downstream
    composers cleanly supersede the exact previous version.
    """

    harvest: SpafHarvestData
    original_harvest: SpafHarvestData
    core_alloc: Allocation
    arena_alloc: Allocation
    unit_mod_ids: dict[str, str]
    span_mod_ids: dict[int, str]
    hook_mod_ids: dict[int, str]
    patch_mod_ids: dict[str, str]
    dropped_hook_indices: set[int] = field(default_factory=set)
    dropped_span_indices: set[int] = field(default_factory=set)
    dropped_patch_names: set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# Pure Python ARM64 relocation primitives (reusable by sibling composers)
# ---------------------------------------------------------------------------


def reencode_branch(orig_word: int, pc_va: int, target_va: int) -> int:
    """Re-encode an AArch64 ``b`` or ``bl`` instruction word to target ``target_va``."""
    op = (orig_word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        raise ValueError(f"not a b/bl instruction: {orig_word:08x}")
    delta = target_va - pc_va
    if delta % 4 != 0 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError(f"branch out of range: {pc_va:#x} -> {target_va:#x}")
    return (orig_word & 0xFC000000) | ((delta >> 2) & 0x03FFFFFF)


def decode_branch_target(word: int, pc_va: int) -> int | None:
    """Decode target VA of an AArch64 ``b``/``bl`` instruction, or ``None``."""
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc_va + imm * 4


def _parse_mov(op_str: str) -> tuple[str, int, int]:
    """Parse ``movz``/``movk`` operands into ``(reg, imm16, shift_bits)``."""
    parts = [p.strip() for p in op_str.split(",")]
    reg = parts[0]
    imm = int(parts[1].lstrip("#"), 0)
    shift = 0
    for p in parts[2:]:
        if p.startswith("lsl"):
            shift = int(p.split("#")[1], 0)
    return reg, imm, shift


def _is_mov_imm(ins: capstone.CsInsn) -> str | None:
    """Return canonical ``'movz'`` / ``'movk'`` for immediate move forms, else ``None``."""
    m = ins.mnemonic
    if m == "movk":
        return "movk" if "#" in ins.op_str else None
    if m in ("mov", "movz"):
        return "movz" if "#" in ins.op_str else None
    return None


def _iter_instructions(data: bytes, base_va: int) -> Iterator[tuple[int, capstone.CsInsn]]:
    """Decode 4-byte aligned words individually (embedded literal pools break linear disasm)."""
    for off in range(0, len(data) - 3, 4):
        chunk = data[off : off + 4]
        for ins in _MD.disasm(chunk, base_va + off):
            if ins.address == base_va + off and ins.size == 4:
                yield off, ins
            break


def _pair_shifts(data: bytes, base_va: int, movz_off: int, movk_off: int) -> list[tuple[int, int]]:
    """Return ``[(offset, shift_bits), ...]`` for a ``movz``/``movk`` pair."""
    out: list[tuple[int, int]] = []
    for off in (movz_off, movk_off):
        ins = next(_MD.disasm(data[off : off + 4], base_va + off))
        _, _, shift = _parse_mov(ins.op_str)
        out.append((off, shift))
    return out


def scan_absolute_refs(
    data: bytes,
    base_va: int,
    *,
    va_base: int = DEFAULT_VA_BASE,
    image_hi: int | None = None,
) -> list[AbsRef]:
    """Enumerate all VA-domain references (``b``/``bl``, ``movz``/``movk``, aligned ``word32``)."""
    eff_hi = image_hi if image_hi is not None else (va_base + DEFAULT_MAIN_LEN + DEFAULT_IMAGE_HI_MARGIN)
    refs: list[AbsRef] = []
    tracked: dict[str, tuple[int, int]] = {}  # reg -> (value, movz_offset)

    for off, ins in _iter_instructions(data, base_va):
        word = struct.unpack_from("<I", data, off)[0]
        if ins.mnemonic in ("b", "bl") and "," not in ins.op_str:
            tgt = decode_branch_target(word, base_va + off)
            if tgt is not None and va_base <= tgt < eff_hi:
                refs.append(AbsRef("branch", off, tgt))
        elif _is_mov_imm(ins):
            reg, imm, shift = _parse_mov(ins.op_str)
            if _is_mov_imm(ins) == "movz":
                tracked[reg] = (imm << shift, off)
            else:
                base_val, base_off = tracked.get(reg, (0, off))
                val = (base_val & ~(0xFFFF << shift)) | (imm << shift)
                tracked[reg] = (val, base_off)
                if va_base <= val < eff_hi:
                    refs.append(AbsRef("movzmovk", base_off, val, note=f"movk@{off:#x}"))
            continue
        tokens = [t.strip() for t in ins.op_str.split(",")]
        if tokens and tokens[0] and tokens[0][0] in "wx":
            tracked.pop(tokens[0], None)

    for off in range(0, len(data) - 3, 4):
        val = struct.unpack_from("<I", data, off)[0]
        if va_base <= val < eff_hi:
            refs.append(AbsRef("word32", off, val))

    return sorted(refs, key=lambda r: (r.offset, r.kind))


def _map_addr(
    va: int,
    old_ranges: tuple[tuple[int, int], tuple[int, int]],
    new_vas: tuple[int, int],
) -> int | None:
    for (lo, hi), new_va in zip(old_ranges, new_vas, strict=True):
        if lo <= va < hi:
            return new_va + (va - lo)
    return None


def _rewrite_unit(
    data: bytes,
    old_va: int,
    old_ranges: tuple[tuple[int, int], tuple[int, int]],
    new_vas: tuple[int, int],
    *,
    va_base: int,
    image_hi: int,
) -> tuple[bytes, int]:
    """Relocate a single binary unit from ``old_va`` to its mapped VA."""
    out = bytearray(data)
    new_va = _map_addr(old_va, old_ranges, new_vas)
    if new_va is None:
        raise IntegrationError(f"unit base VA {old_va:#x} not found in relocation ranges")

    tracked: dict[str, tuple[int, int]] = {}
    for off, ins in _iter_instructions(data, old_va):
        word = struct.unpack_from("<I", data, off)[0]
        if ins.mnemonic in ("b", "bl") and "," not in ins.op_str:
            tgt = decode_branch_target(word, old_va + off)
            if tgt is None:
                continue
            mapped = _map_addr(tgt, old_ranges, new_vas)
            if mapped is not None:
                if mapped != tgt:
                    struct.pack_into("<I", out, off, reencode_branch(word, new_va + off, mapped))
            elif va_base <= tgt < image_hi:
                struct.pack_into("<I", out, off, reencode_branch(word, new_va + off, tgt))
            continue

        mov_kind = _is_mov_imm(ins)
        if mov_kind is not None:
            reg, imm, shift = _parse_mov(ins.op_str)
            if mov_kind == "movz":
                tracked[reg] = (imm << shift, off)
            else:
                base_val, base_off = tracked.get(reg, (0, off))
                val = (base_val & ~(0xFFFF << shift)) | (imm << shift)
                tracked[reg] = (val, base_off)
                mapped = _map_addr(val, old_ranges, new_vas)
                if mapped is not None and mapped != val:
                    for off_i, shift_i in _pair_shifts(data, old_va, base_off, off):
                        w = struct.unpack_from("<I", out, off_i)[0]
                        new_imm = (mapped >> shift_i) & 0xFFFF
                        w = (w & ~IMM16_MASK) | (new_imm << 5)
                        struct.pack_into("<I", out, off_i, w)
            continue

        tokens = [t.strip() for t in ins.op_str.split(",")]
        if tokens and tokens[0] and tokens[0][0] in "wx":
            tracked.pop(tokens[0], None)

    for off in range(0, len(data) - 3, 4):
        val = struct.unpack_from("<I", data, off)[0]
        mapped = _map_addr(val, old_ranges, new_vas)
        if mapped is not None and mapped != val:
            struct.pack_into("<I", out, off, mapped)

    relocated_bytes = bytes(out)
    changed_words = _verify_unit_relocation(
        data,
        relocated_bytes,
        old_va=old_va,
        new_va=new_va,
        old_ranges=old_ranges,
        new_vas=new_vas,
        va_base=va_base,
        image_hi=image_hi,
    )
    return relocated_bytes, changed_words


def _verify_unit_relocation(
    old_data: bytes,
    new_data: bytes,
    *,
    old_va: int,
    new_va: int,
    old_ranges: tuple[tuple[int, int], tuple[int, int]],
    new_vas: tuple[int, int],
    va_base: int,
    image_hi: int,
) -> int:
    """Validate Capstone structural equivalence and zero stale references to old windows."""
    changed = 0
    for off in range(0, len(old_data) - 3, 4):
        old_w = struct.unpack_from("<I", old_data, off)[0]
        new_w = struct.unpack_from("<I", new_data, off)[0]
        if old_w == new_w:
            continue
        changed += 1
        old_t = decode_branch_target(old_w, old_va + off)
        new_t = decode_branch_target(new_w, new_va + off)
        if old_t is not None and new_t is not None:
            mapped_t = _map_addr(old_t, old_ranges, new_vas)
            expected_t = mapped_t if mapped_t is not None else old_t
            if new_t != expected_t:
                raise IntegrationError(
                    f"relocation branch target mismatch at +{off:#x}: "
                    f"got {new_t:#x}, expected {expected_t:#x}"
                )
        elif _map_addr(old_w, old_ranges, new_vas) == new_w:
            continue
        else:
            oi = next(_MD.disasm(old_data[off : off + 4], old_va + off), None)
            ni = next(_MD.disasm(new_data[off : off + 4], new_va + off), None)
            if oi is None or ni is None:
                raise IntegrationError(
                    f"relocation produced undecodable word at +{off:#x}: "
                    f"{old_w:08x} -> {new_w:08x}"
                )
            if oi.mnemonic != ni.mnemonic:
                raise IntegrationError(
                    f"relocation changed instruction mnemonic at +{off:#x}: "
                    f"{oi.mnemonic} -> {ni.mnemonic}"
                )

    if new_va != old_va:
        refs = scan_absolute_refs(new_data, new_va, va_base=va_base, image_hi=image_hi)
        for ref in refs:
            if any(lo <= ref.value < hi for lo, hi in old_ranges):
                raise IntegrationError(
                    f"stale reference to old SPAF window after relocation: "
                    f"{ref.kind} at +{ref.offset:#x} -> {ref.value:#x}"
                )

    return changed


def _rewrite_external_blob(
    blob: bytes,
    file_offset: int,
    old_ranges: tuple[tuple[int, int], tuple[int, int]],
    new_vas: tuple[int, int],
    *,
    va_base: int,
    image_hi: int,
) -> tuple[bytes, bool]:
    out = bytearray(blob)
    changed = False
    for i in range(0, len(out) - 3, 4):
        if (file_offset + i) % 4 != 0:
            continue
        word = struct.unpack_from("<I", out, i)[0]
        pc = va_base + file_offset + i
        tgt = decode_branch_target(word, pc)
        if tgt is not None and va_base <= tgt < image_hi:
            mapped = _map_addr(tgt, old_ranges, new_vas)
            if mapped is not None and mapped != tgt:
                struct.pack_into("<I", out, i, reencode_branch(word, pc, mapped))
                changed = True
                continue
        mapped_val = _map_addr(word, old_ranges, new_vas)
        if mapped_val is not None and mapped_val != word:
            struct.pack_into("<I", out, i, mapped_val)
            changed = True
    return bytes(out), changed


def relocate_spaf_harvest(
    harvest: SpafHarvestData,
    core_va: int,
    arena_va: int,
    *,
    va_base: int = DEFAULT_VA_BASE,
    image_hi: int | None = None,
) -> tuple[SpafHarvestData, dict[str, Any]]:
    """Relocate ``core_lite``, ``arena_v35``, and all external hooks/spans/patches."""
    eff_hi = image_hi if image_hi is not None else (va_base + DEFAULT_MAIN_LEN + DEFAULT_IMAGE_HI_MARGIN)
    old_core = harvest.units["core"]
    old_arena = harvest.units["arena"]
    old_ranges = (
        (old_core.va, old_core.va + old_core.size),
        (old_arena.va, old_arena.va + old_arena.size),
    )
    new_vas = (core_va, arena_va)

    new_core_bytes, core_changed = _rewrite_unit(
        old_core.data,
        old_core.va,
        old_ranges,
        new_vas,
        va_base=va_base,
        image_hi=eff_hi,
    )
    new_arena_bytes, arena_changed = _rewrite_unit(
        old_arena.data,
        old_arena.va,
        old_ranges,
        new_vas,
        va_base=va_base,
        image_hi=eff_hi,
    )

    new_units = {
        "core": SpafUnitData(
            name="core",
            file_offset=core_va - va_base,
            va=core_va,
            data=new_core_bytes,
        ),
        "arena": SpafUnitData(
            name="arena",
            file_offset=arena_va - va_base,
            va=arena_va,
            data=new_arena_bytes,
        ),
    }

    new_hooks: list[SpafHookData] = []
    changed_hook_indices: list[int] = []
    for h in harvest.hooks:
        rewritten, changed = _rewrite_external_blob(
            h.new, h.offset, old_ranges, new_vas, va_base=va_base, image_hi=eff_hi
        )
        if changed:
            changed_hook_indices.append(h.index)
        new_hooks.append(
            SpafHookData(
                index=h.index,
                offset=h.offset,
                va=h.va,
                old=h.old,
                new=rewritten,
                symbol=h.symbol,
                hook_kind=h.hook_kind,
                is_text_resolver=h.is_text_resolver,
                is_passthrough=h.is_passthrough,
                tag=h.tag,
            )
        )

    new_spans: list[SpafSpanData] = []
    changed_span_indices: list[int] = []
    for s in harvest.spans:
        rewritten, changed = _rewrite_external_blob(
            s.new, s.offset, old_ranges, new_vas, va_base=va_base, image_hi=eff_hi
        )
        if changed:
            changed_span_indices.append(s.index)
        new_spans.append(
            SpafSpanData(
                index=s.index,
                offset=s.offset,
                va=s.va,
                old=s.old,
                new=rewritten,
                purpose=s.purpose,
                tag=s.tag,
            )
        )

    new_patches: list[SpafPatchData] = []
    changed_patch_names: list[str] = []
    for p in harvest.patches:
        rewritten, changed = _rewrite_external_blob(
            p.new, p.offset, old_ranges, new_vas, va_base=va_base, image_hi=eff_hi
        )
        if changed:
            changed_patch_names.append(p.name)
        new_patches.append(
            SpafPatchData(
                name=p.name,
                offset=p.offset,
                va=p.va,
                old=p.old,
                new=rewritten,
                note=p.note,
                is_carrier=p.is_carrier,
                is_identity=p.is_identity,
                is_instruction=p.is_instruction,
                tag=p.tag,
            )
        )

    relocated = SpafHarvestData(
        units=new_units,
        spans=tuple(new_spans),
        patches=tuple(new_patches),
        hooks=tuple(new_hooks),
        ds_gaps=harvest.ds_gaps,
        identity_sites=tuple(p for p in new_patches if p.is_identity),
        carrier_patches=tuple(p for p in new_patches if p.is_carrier),
        data_hashes=dict(harvest.data_hashes),
    )

    # Verify every relocated hook branch lands inside the relocated units
    new_core_end = core_va + len(new_core_bytes)
    new_arena_end = arena_va + len(new_arena_bytes)
    for h in relocated.hooks:
        w = struct.unpack("<I", h.new)[0]
        tgt = decode_branch_target(w, h.va)
        if tgt is not None and not (
            core_va <= tgt < new_core_end or arena_va <= tgt < new_arena_end
        ):
            raise IntegrationError(
                f"relocated SPAF hook {h.symbol!r} at {h.va:#x} targets {tgt:#x} "
                f"outside relocated units [{core_va:#x}, {new_core_end:#x}) / "
                f"[{arena_va:#x}, {new_arena_end:#x})"
            )

    stats = {
        "old_core_va": hex(old_core.va),
        "new_core_va": hex(core_va),
        "old_arena_va": hex(old_arena.va),
        "new_arena_va": hex(arena_va),
        "core_changed_words": core_changed,
        "arena_changed_words": arena_changed,
        "changed_hook_indices": changed_hook_indices,
        "changed_span_indices": changed_span_indices,
        "changed_patch_names": changed_patch_names,
    }
    return relocated, stats


# ---------------------------------------------------------------------------
# IntegrationComposer implementation
# ---------------------------------------------------------------------------


def _extract_spaf_harvest(ctx: IntegrationContext) -> SpafHarvestData:
    spaf_out = ctx.adapter_outputs.get("spaf")
    if spaf_out is not None:
        harvest = spaf_out.metadata.get("spaf_harvest")
        if isinstance(harvest, SpafHarvestData):
            return harvest
    fallback = ctx.shared_state.get("spaf_harvest")
    if isinstance(fallback, SpafHarvestData):
        return fallback
    raise IntegrationError(
        "spaf_relocation requires SpafHarvestData in ctx.adapter_outputs['spaf'].metadata['spaf_harvest']"
    )


class SpafRelocationComposer:
    """Relocates SPAF ``core_lite`` & ``arena_v35`` into FKB CodeAllocator slots."""

    def __init__(self, spec: IntegrationSpec) -> None:
        self.spec = spec

    def is_applicable(self, ctx: IntegrationContext) -> bool:
        return self.spec.is_mandatory_for(ctx.enabled_features)

    def _provenance(self, ctx: IntegrationContext, notes: str) -> Provenance:
        return Provenance(
            source_project="z8-modfusion",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            source_revision=resolve_modfusion_revision(ctx.repo_root),
            license="AGPL-3.0-only",
            analysis_references=self.spec.evidence_refs,
            notes=notes,
        )

    def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
        if ctx.code_allocator is None:
            raise IntegrationError("spaf_relocation requires ctx.code_allocator")

        harvest = _extract_spaf_harvest(ctx)
        va_base = ctx.profile.main_va_base()
        check_img = ctx.base_main if ctx.base_main is not None else ctx.stock_main
        img_len = max(len(check_img), DEFAULT_MAIN_LEN) if check_img is not None else DEFAULT_MAIN_LEN
        image_hi = va_base + img_len + DEFAULT_IMAGE_HI_MARGIN

        orig_core = harvest.units["core"]
        orig_arena = harvest.units["arena"]

        branch_reach_vas = tuple(
            sorted(
                {h.va for h in harvest.hooks}
                | {p.va for p in harvest.patches if p.is_instruction}
            )
        )

        core_mod_id = f"{INTEGRATION_FEATURE_ID}.unit.core_lite"
        arena_mod_id = f"{INTEGRATION_FEATURE_ID}.unit.arena_v35"

        core_alloc = ctx.code_allocator.allocate(
            resource_id=POLICY_SLOT_CORE,
            owner_feature=INTEGRATION_FEATURE_ID,
            modification_id=core_mod_id,
            size=orig_core.size,
            alignment=UNIT_ALIGNMENT,
            kind=ResourceKind.CODE_CAVE,
            branch_reach_from_vas=branch_reach_vas,
            image=check_img,
            require_zero=True,
        )
        arena_alloc = ctx.code_allocator.allocate(
            resource_id=POLICY_SLOT_ARENA,
            owner_feature=INTEGRATION_FEATURE_ID,
            modification_id=arena_mod_id,
            size=orig_arena.size,
            alignment=UNIT_ALIGNMENT,
            kind=ResourceKind.CODE_CAVE,
            branch_reach_from_vas=branch_reach_vas,
            image=check_img,
            require_zero=True,
        )

        # Verify stock_main is also strictly zero at both allocated windows when available
        if ctx.stock_main is not None:
            for label, alloc in (("core", core_alloc), ("arena", arena_alloc)):
                f_off = ctx.profile.to_file_offset(Address(alloc.address_space, alloc.start))
                if f_off < 0 or f_off + alloc.size > len(ctx.stock_main):
                    raise IntegrationError(
                        f"allocated SPAF {label} [{f_off:#x}, {f_off + alloc.size:#x}) "
                        "exceeds stock_main bounds"
                    )
                if any(ctx.stock_main[f_off : f_off + alloc.size]):
                    raise IntegrationError(
                        f"allocated SPAF {label} window at {alloc.start:#x} is not zero in stock_main"
                    )

        boot_copy_end = ctx.knowledge.boot_copy_end_va()
        if boot_copy_end is not None:
            for label, alloc in (("core", core_alloc), ("arena", arena_alloc)):
                if alloc.end > boot_copy_end:
                    raise IntegrationError(
                        f"allocated SPAF {label} end {alloc.end:#x} exceeds boot copy end {boot_copy_end:#x}"
                    )

        relocated, stats = relocate_spaf_harvest(
            harvest,
            core_alloc.start,
            arena_alloc.start,
            va_base=va_base,
            image_hi=image_hi,
        )

        # Build Modification index maps starting from raw SpafAdapter modification IDs
        unit_mod_ids: dict[str, str] = {
            "core": core_mod_id,
            "arena": arena_mod_id,
        }
        span_mod_ids: dict[int, str] = {
            s.index: f"spaf.span.{s.index:02d}.{s.va:#010x}" for s in relocated.spans
        }
        hook_mod_ids: dict[int, str] = {
            h.index: f"spaf.hook.{h.index:02d}.{h.va:#010x}" for h in relocated.hooks
        }
        patch_mod_ids: dict[str, str] = {
            p.name: f"spaf.patch.{p.name}" for p in relocated.patches
        }

        emitted: list[Modification] = []
        superseded: list[str] = []
        cap_ids = (self.spec.capability_id,) if self.spec.capability_id else ()

        # 1) Relocated core_lite & arena_v35 CodeRelocation modifications
        for unit_key, unit_name, orig_u, rel_u, mod_id, orig_mod_id, res_id, ref_cnt, prio in (
            (
                "core",
                "core_lite",
                orig_core,
                relocated.units["core"],
                core_mod_id,
                "spaf.unit.core_lite",
                POLICY_SLOT_CORE,
                stats["core_changed_words"],
                110,
            ),
            (
                "arena",
                "arena_v35",
                orig_arena,
                relocated.units["arena"],
                arena_mod_id,
                "spaf.unit.arena_v35",
                POLICY_SLOT_ARENA,
                stats["arena_changed_words"],
                130,
            ),
        ):
            zero_sha = sha256_bytes(b"\x00" * rel_u.size)
            emitted.append(
                Modification(
                    modification_id=mod_id,
                    feature_id=INTEGRATION_FEATURE_ID,
                    target=TargetSpec.from_main_va(
                        rel_u.va,
                        rel_u.size,
                        expected_preimage_sha256=zero_sha,
                        symbol_id=res_id,
                    ),
                    operation=CodeRelocation(
                        unit_name=unit_name,
                        old_base_va=orig_u.va,
                        new_base_va=rel_u.va,
                        resource_id=res_id,
                        code_hex=rel_u.data.hex(),
                        relocated_refs_count=ref_cnt,
                        alignment=UNIT_ALIGNMENT,
                        has_embedded_data=True,
                    ),
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    capability_ids=cap_ids,
                    supersedes=(orig_mod_id,),
                    provenance=self._provenance(
                        ctx,
                        f"Relocated SPAF {unit_name} ({rel_u.size} B): {orig_u.va:#x} -> {rel_u.va:#x}",
                    ),
                    priority=prio,
                    tag=f"integration:spaf_relocation:unit:{unit_key}",
                    resolved_target=ResolvedTarget(
                        symbol_id=res_id,
                        address_space=AddressSpace.FILE_OFFSET.value,
                        offset=rel_u.file_offset,
                        size=rel_u.size,
                        locator_method=LocatorMethod.EXACT_ADDRESS.value,
                        confidence=1.0,
                        preimage_sha256=zero_sha,
                        profile_id=ctx.profile.profile_id,
                    ),
                )
            )
            superseded.append(orig_mod_id)

        # 2) Relocated external hooks
        changed_hooks_set = set(stats["changed_hook_indices"])
        for h in relocated.hooks:
            if h.index not in changed_hooks_set:
                continue
            orig_mid = f"spaf.hook.{h.index:02d}.{h.va:#010x}"
            new_mid = f"{INTEGRATION_FEATURE_ID}.hook.{h.index:02d}.{h.va:#010x}"
            hook_mod_ids[h.index] = new_mid
            pre_sha = sha256_bytes(h.old)
            hook_id = (
                "nikon.text.resolver"
                if h.is_text_resolver
                else f"spaf.passthrough.{h.symbol}.{h.va:#010x}"
            )
            sym_id = "nikon.text.resolver" if h.is_text_resolver else None
            emitted.append(
                Modification(
                    modification_id=new_mid,
                    feature_id=INTEGRATION_FEATURE_ID,
                    target=TargetSpec.from_file_offset(
                        h.offset,
                        h.size,
                        expected_preimage_hex=h.old.hex(),
                        expected_preimage_sha256=pre_sha,
                        symbol_id=sym_id,
                    ),
                    operation=Hook(
                        hook_id=hook_id,
                        mode="CHAIN" if h.is_text_resolver else "PRE",
                        handler_name=h.symbol,
                        target_symbol=sym_id,
                        old_instruction_hex=h.old.hex(),
                        new_instruction_hex=h.new.hex(),
                        calling_convention="aapcs64",
                        preserve_original=True,
                        preserve_registers=True,
                        preserve_stack=True,
                        restore_control_flow=True,
                    ),
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    capability_ids=cap_ids,
                    supersedes=(orig_mid,),
                    allow_idempotent=True,
                    provenance=self._provenance(
                        ctx,
                        f"Relocated SPAF hook {h.symbol} at {h.va:#x} -> core {core_alloc.start:#x}",
                    ),
                    priority=120,
                    tag=(
                        f"integration:spaf_relocation:hook:text_resolver:{h.symbol}"
                        if h.is_text_resolver
                        else f"integration:spaf_relocation:hook:passthrough:{h.symbol}"
                    ),
                    resolved_target=ResolvedTarget(
                        symbol_id=sym_id,
                        address_space=AddressSpace.FILE_OFFSET.value,
                        offset=h.offset,
                        size=h.size,
                        locator_method=LocatorMethod.EXACT_ADDRESS.value,
                        confidence=1.0,
                        preimage_sha256=pre_sha,
                        profile_id=ctx.profile.profile_id,
                    ),
                )
            )
            superseded.append(orig_mid)

        # 3) Relocated external spans
        changed_spans_set = set(stats["changed_span_indices"])
        for s in relocated.spans:
            if s.index not in changed_spans_set:
                continue
            orig_mid = f"spaf.span.{s.index:02d}.{s.va:#010x}"
            new_mid = f"{INTEGRATION_FEATURE_ID}.span.{s.index:02d}.{s.va:#010x}"
            span_mod_ids[s.index] = new_mid
            pre_sha = sha256_bytes(s.old)
            emitted.append(
                Modification(
                    modification_id=new_mid,
                    feature_id=INTEGRATION_FEATURE_ID,
                    target=TargetSpec.from_file_offset(
                        s.offset,
                        s.size,
                        expected_preimage_hex=s.old.hex() if s.size <= 64 else None,
                        expected_preimage_sha256=pre_sha,
                    ),
                    operation=ByteWrite(
                        old_hex=s.old.hex(),
                        new_hex=s.new.hex(),
                    ),
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    capability_ids=cap_ids,
                    supersedes=(orig_mid,),
                    provenance=self._provenance(
                        ctx,
                        f"Relocated SPAF span #{s.index:02d} at {s.va:#x} ({s.size} B)",
                    ),
                    priority=100,
                    tag=f"integration:spaf_relocation:span:{s.index:02d}",
                    resolved_target=ResolvedTarget(
                        symbol_id=None,
                        address_space=AddressSpace.FILE_OFFSET.value,
                        offset=s.offset,
                        size=s.size,
                        locator_method=LocatorMethod.EXACT_ADDRESS.value,
                        confidence=1.0,
                        preimage_sha256=pre_sha,
                        profile_id=ctx.profile.profile_id,
                    ),
                )
            )
            superseded.append(orig_mid)

        # 4) Relocated external patches
        changed_patches_set = set(stats["changed_patch_names"])
        for p in relocated.patches:
            if p.name not in changed_patches_set:
                continue
            orig_mid = f"spaf.patch.{p.name}"
            new_mid = f"{INTEGRATION_FEATURE_ID}.patch.{p.name}"
            patch_mod_ids[p.name] = new_mid
            pre_sha = sha256_bytes(p.old)
            op = (
                InstructionPatch(
                    old_hex=p.old.hex(),
                    new_hex=p.new.hex(),
                    architecture="aarch64",
                    new_asm=p.note,
                )
                if p.is_instruction
                else ByteWrite(
                    old_hex=p.old.hex(),
                    new_hex=p.new.hex(),
                )
            )
            effects = (
                SemanticEffects(mutates_structures=("settings.storage.entry_table",))
                if p.is_carrier
                else SemanticEffects()
            )
            invariants = (
                SemanticInvariants(violates=("settings.persistence",))
                if p.is_carrier
                else SemanticInvariants()
            )
            emitted.append(
                Modification(
                    modification_id=new_mid,
                    feature_id=INTEGRATION_FEATURE_ID,
                    target=TargetSpec.from_file_offset(
                        p.offset,
                        p.size,
                        expected_preimage_hex=p.old.hex(),
                        expected_preimage_sha256=pre_sha,
                    ),
                    operation=op,
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    capability_ids=cap_ids,
                    supersedes=(orig_mid,),
                    allow_idempotent=True,
                    provenance=self._provenance(
                        ctx,
                        f"Relocated SPAF patch {p.name} at {p.va:#x}",
                    ),
                    effects=effects,
                    invariants=invariants,
                    priority=140,
                    tag=f"integration:spaf_relocation:patch:{p.name}",
                    resolved_target=ResolvedTarget(
                        symbol_id=None,
                        address_space=AddressSpace.FILE_OFFSET.value,
                        offset=p.offset,
                        size=p.size,
                        locator_method=LocatorMethod.EXACT_ADDRESS.value,
                        confidence=1.0,
                        preimage_sha256=pre_sha,
                        profile_id=ctx.profile.profile_id,
                    ),
                )
            )
            superseded.append(orig_mid)

        working = SpafWorkingState(
            harvest=relocated,
            original_harvest=harvest,
            core_alloc=core_alloc,
            arena_alloc=arena_alloc,
            unit_mod_ids=unit_mod_ids,
            span_mod_ids=span_mod_ids,
            hook_mod_ids=hook_mod_ids,
            patch_mod_ids=patch_mod_ids,
        )
        ctx.shared_state["spaf_working"] = working
        ctx.shared_state["relocated_spaf"] = relocated
        ctx.shared_state["core_alloc"] = core_alloc
        ctx.shared_state["arena_alloc"] = arena_alloc
        for s in relocated.spans:
            if s.index in changed_spans_set and s.size > 4:
                ctx.shared_state["spaf_af_span_mod_id"] = span_mod_ids[s.index]

        if ctx.base_main is not None or ctx.stock_main is not None:
            preview = ctx.ensure_working_preview()
            for u in (relocated.units["core"], relocated.units["arena"]):
                if u.end <= len(preview):
                    preview[u.file_offset : u.end] = u.data
            for s in relocated.spans:
                if s.index in changed_spans_set and s.size > 4 and s.end <= len(preview):
                    preview[s.offset : s.end] = s.new

        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=tuple(emitted),
            superseded_mod_ids=tuple(superseded),
            allocations=(core_alloc, arena_alloc),
            notes=(
                f"relocated spaf.core {orig_core.va:#x} -> {core_alloc.start:#x} ({orig_core.size} B)",
                f"relocated spaf.arena {orig_arena.va:#x} -> {arena_alloc.start:#x} ({orig_arena.size} B)",
                (
                    f"re-encoded {len(changed_hooks_set)} hooks, "
                    f"{len(changed_spans_set)} spans, {len(changed_patches_set)} patches"
                ),
            ),
            audit_metadata={
                **stats,
                "core_file_offset": hex(relocated.units["core"].file_offset),
                "arena_file_offset": hex(relocated.units["arena"].file_offset),
                "boot_copy_end_va": hex(boot_copy_end) if boot_copy_end is not None else None,
            },
        )


def create_composer(spec: IntegrationSpec) -> SpafRelocationComposer:
    """Factory used by IntegrationEngine to instantiate ``SpafRelocationComposer``."""
    return SpafRelocationComposer(spec)
