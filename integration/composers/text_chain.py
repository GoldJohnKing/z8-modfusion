"""Integration Composer: Three-party UI text resolver chain & string ID collision migration.

Self-contained ModFusion Next composer (ZERO imports from ``src/z8aio/``):
- Allocates collision-free string IDs exclusively via FKB-driven ``IdAllocator``:
  - SPAF title ID on module slot 75 (deterministically ``0xFAD`` on r32), enumerating
    and migrating all 18 touchpoints of ID ``3137`` (``7 word32 + 11 cmp-imm12``).
  - Card-WAV 21 contiguous label IDs on module page >= 10 (deterministically
    ``0xFAE..0xFC2`` on r32), migrating ``[0xC54, 0xC69)`` across 5 unit
    ``cmp``/``add``/``sub`` imm12 hits + 1 table ``word32`` hit (``tables + 0xDC``).
- Allocates a 32 B (8-instruction) unstacking trampoline exclusively via FKB
  ``CodeAllocator`` (policy slot ``integration.text_chain``, alignment ``0x1000``,
  never hardcoded) restoring ``w0``/``w1``/``x2``/``x3``,
  popping ``x20,x19``, ``x22,x21``, ``x29,x30``, and branching ``b fenestra_handler``
  (resolved from FKB symbol ``fenestra.text.handler``).
- Chains ``0x4032E130`` -> Card-WAV entry (``0x44F6D0F8``) -> relocated SPAF entry
  (``core_va + 0x40``) -> 32 B unstacking shim -> Fenestra handler (``0x401EC618``).
"""

from __future__ import annotations

import re
import struct
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Any

import capstone
import numpy as np

from adapters.card_wav.adapter import MAIN_LEN as CARDWAV_MAIN_LEN
from adapters.card_wav.adapter import CardWavHarvestData
from adapters.common.diff_extract import RawDiffSpan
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
from framework.knowledge.structures import KnowledgeBase
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    ByteWrite,
    CodeRelocation,
    HookChain,
    ResourceAppend,
    Trampoline,
)
from framework.resources.registry import ResourceKind

from .spaf_relocation import (
    DEFAULT_VA_BASE,
    POLICY_SLOT_ARENA,
    POLICY_SLOT_CORE,
    UNIT_ALIGNMENT,
    SpafWorkingState,
    decode_branch_target,
    reencode_branch,
)

INTEGRATION_FEATURE_ID = "integration.text_resolver_chain"

CHAIN_VA = 0x4032E130
STOCK_134_WORD = 0xD299AB88  # stock movz x8, #0xcd5c at 0x4032E134

OLD_SPAF_STRING_ID = 3137  # 0xC41
EXPECTED_SPAF_TOUCHPOINTS = 18
EXPECTED_SPAF_WORD32 = 7
EXPECTED_SPAF_CMP_IMM12 = 11

CARDWAV_ID_FIRST = 0xC54
CARDWAV_ID_LAST_EXCL = 0xC69
CARDWAV_ID_COUNT = CARDWAV_ID_LAST_EXCL - CARDWAV_ID_FIRST  # 21
CARDWAV_OLD_LO = 0xC4F
CARDWAV_OLD_HI = 0xC69

CARDWAV_UNIT_ID_HITS: tuple[tuple[int, str, int], ...] = (
    (0x10F8, "cmp", 0xC54),
    (0x1100, "cmp", 0xC69),
    (0x2758, "add", 0xC4F),
    (0x2AA4, "cmp", 0xC54),
    (0x2BAC, "sub", 0xC55),
)
CARDWAV_TABLE_ID_HITS: tuple[tuple[int, str, int], ...] = (
    (0xDC, "word32", 0xC54),
)

SHIM_POLICY_SLOT = "integration.text_chain"
SHIM_SIZE = 32  # 8 ARM64 instructions
SHIM_ALIGNMENT = 0x1000

SPAF_ENTRY_OFFSET = 0x40
SPAF_MISS_OFFSET = 0x68  # SPAF_ENTRY_OFFSET + 0x28
SPAF_PROLOGUE_EXPECTED: tuple[int, ...] = (
    0xA9BD7BFD,  # stp x29, x30, [sp, #-0x30]!
    0xA90157F6,  # stp x22, x21, [sp, #0x10]
    0x910003FD,  # mov x29, sp
    0x2A0103F6,  # mov w22, w1
    0xA9024FF4,  # stp x20, x19, [sp, #0x20]
    0xAA0303F3,  # mov x19, x3
    0xAA0203F4,  # mov x20, x2
    0x2A0003F5,  # mov w21, w0
)

IMM12_MASK = 0x003FFC00  # ARM64 bits [21:10]
CMP_FAMILY = ("cmp", "subs", "cmn")
MIGRATE_FAMILY = ("cmp", "add", "sub")
_IMM_RE = re.compile(r"#(-?(?:0x[0-9a-fA-F]+|\d+))")

_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
_MD.detail = False


@dataclass(frozen=True)
class TouchPoint:
    """Single occurrence of a string ID inside SPAF units or external writes."""

    where: str  # core | arena | spans | hooks | patches
    offset: int  # absolute file offset
    va: int
    encoding: str  # cmp-imm12 | word32
    context: bytes


@dataclass(frozen=True)
class IdHit:
    """Single occurrence of a Card-WAV string ID inside appended unit or tables."""

    offset: int
    mnemonic: str  # cmp | add | sub | word32
    imm: int


@dataclass(frozen=True)
class TextChainSpec:
    """Complete synthesized three-party text resolver chain specification."""

    spaf_id: int
    cardwav_ids: range
    shim_va: int
    shim: bytes
    core_va: int
    arena_va: int
    cardwav_entry_va: int
    fenestra_handler_va: int
    head_word: int
    fenestra_hook_word: int
    cardwav_miss: tuple[int, int]  # (unit_rel_off, new_word)
    spaf_miss: tuple[int, int]  # (core_rel_off, new_word)
    cardwav_id_delta: int
    class_table_copy_offset: int
    spaf_touchpoints_count: int
    cardwav_unit_hits_count: int
    cardwav_table_hits_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "spaf_id": hex(self.spaf_id),
            "cardwav_first": hex(self.cardwav_ids.start),
            "cardwav_last_excl": hex(self.cardwav_ids.stop),
            "cardwav_id_delta": hex(self.cardwav_id_delta),
            "shim_va": hex(self.shim_va),
            "shim_len": len(self.shim),
            "core_va": hex(self.core_va),
            "arena_va": hex(self.arena_va),
            "cardwav_entry_va": hex(self.cardwav_entry_va),
            "fenestra_handler_va": hex(self.fenestra_handler_va),
            "head_word": hex(self.head_word),
            "fenestra_hook_word": hex(self.fenestra_hook_word),
            "class_table_copy_offset": hex(self.class_table_copy_offset),
            "spaf_touchpoints_count": self.spaf_touchpoints_count,
            "cardwav_unit_hits_count": self.cardwav_unit_hits_count,
            "cardwav_table_hits_count": self.cardwav_table_hits_count,
        }


# ---------------------------------------------------------------------------
# Pure ARM64 instruction encoders & string ID scanners (zero z8aio imports)
# ---------------------------------------------------------------------------


def _word_at(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _mov_reg(dst: str, src: str) -> int:
    """Encode ``mov Wd, Wm`` or ``mov Xd, Xm`` (``orr Rd, Rzr, Rm``)."""
    is_w = dst.startswith("w")
    if is_w != src.startswith("w"):
        raise ValueError(f"mismatched register widths: mov {dst}, {src}")
    base = 0x2A0003E0 if is_w else 0xAA0003E0
    return base | (int(src[1:]) << 16) | int(dst[1:])


def _ldp_sp(rt1: str, rt2: str, sp_off: int, *, writeback: bool = False) -> int:
    """Encode ``ldp Xt1, Xt2, [sp, #imm]`` or post-indexed ``ldp Xt1, Xt2, [sp], #imm``."""
    if sp_off % 8 != 0:
        raise ValueError(f"ldp offset must be multiple of 8, got {sp_off}")
    imm7 = sp_off // 8
    if not (-64 <= imm7 < 64):
        raise ValueError(f"ldp imm7 out of range: {sp_off}")
    base = 0xA8C00000 if writeback else 0xA9400000
    return base | ((imm7 & 0x7F) << 15) | (int(rt2[1:]) << 10) | (31 << 5) | int(rt1[1:])


def build_unstacking_shim(shim_va: int, fenestra_handler_va: int) -> bytes:
    """Assemble and Capstone-verify the 32 B (8-instruction) unstacking trampoline."""
    shim_words = (
        _mov_reg("w0", "w21"),
        _mov_reg("w1", "w22"),
        _mov_reg("x2", "x20"),
        _mov_reg("x3", "x19"),
        _ldp_sp("x20", "x19", 0x20),
        _ldp_sp("x22", "x21", 0x10),
        _ldp_sp("x29", "x30", 0x30, writeback=True),
        reencode_branch(0x14000000, shim_va + 7 * 4, fenestra_handler_va),
    )
    shim = b"".join(struct.pack("<I", w) for w in shim_words)
    if len(shim) != SHIM_SIZE:
        raise IntegrationError(f"unstacking shim length {len(shim)} != {SHIM_SIZE}")

    insns = list(_MD.disasm(shim, shim_va))
    expected_mnemonics = ["mov", "mov", "mov", "mov", "ldp", "ldp", "ldp", "b"]
    if [i.mnemonic for i in insns] != expected_mnemonics:
        raise IntegrationError(
            f"unstacking shim disassembly mismatch: {[i.mnemonic for i in insns]}"
        )
    tail_target = decode_branch_target(shim_words[-1], shim_va + 7 * 4)
    if tail_target != fenestra_handler_va:
        raise IntegrationError(
            f"unstacking shim tail target {tail_target} != fenestra handler {fenestra_handler_va:#x}"
        )
    return shim


def _word32_positions(data: bytes, value: int) -> list[int]:
    if len(data) < 4:
        return []
    a = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 3
    v = (
        a[0:n].astype(np.uint32)
        | (a[1 : n + 1].astype(np.uint32) << 8)
        | (a[2 : n + 2].astype(np.uint32) << 16)
        | (a[3 : n + 3].astype(np.uint32) << 24)
    )
    return [int(i) for i in np.nonzero(v == value)[0]]


def _iter_word_instructions(data: bytes, base_va: int) -> Iterator[tuple[int, capstone.CsInsn]]:
    for off in range(0, len(data) - 3, 4):
        for ins in _MD.disasm(data[off : off + 4], base_va + off):
            if ins.address == base_va + off and ins.size == 4:
                yield off, ins
            break


def _cmp_imm12_positions(data: bytes, base_va: int, value: int) -> list[int]:
    out: list[int] = []
    for off, ins in _iter_word_instructions(data, base_va):
        if ins.mnemonic in CMP_FAMILY and "#" in ins.op_str:
            for token in ins.op_str.split(","):
                tok = token.strip()
                if tok.startswith("#"):
                    try:
                        imm = int(tok[1:], 0)
                    except ValueError:
                        continue
                    if imm == value:
                        out.append(off)
                    break
    return out


def enumerate_spaf_id_touchpoints(
    spaf: SpafHarvestData,
    target_id: int = OLD_SPAF_STRING_ID,
    *,
    va_base: int = DEFAULT_VA_BASE,
) -> list[TouchPoint]:
    """Enumerate all ``word32`` and ``cmp-imm12`` occurrences of ``target_id`` in SPAF."""
    tps: list[TouchPoint] = []

    for unit_name in ("core", "arena"):
        unit = spaf.units[unit_name]
        for off in _word32_positions(unit.data, target_id):
            tps.append(
                TouchPoint(
                    where=unit_name,
                    offset=unit.file_offset + off,
                    va=unit.va + off,
                    encoding="word32",
                    context=unit.data[max(0, off - 4) : off + 12],
                )
            )
        for off in _cmp_imm12_positions(unit.data, unit.va, target_id):
            tps.append(
                TouchPoint(
                    where=unit_name,
                    offset=unit.file_offset + off,
                    va=unit.va + off,
                    encoding="cmp-imm12",
                    context=unit.data[max(0, off - 4) : off + 12],
                )
            )

    for group_name, entries in (
        ("spans", spaf.spans),
        ("hooks", spaf.hooks),
        ("patches", spaf.patches),
    ):
        for entry in entries:
            for off in _word32_positions(entry.new, target_id):
                tps.append(
                    TouchPoint(
                        where=group_name,
                        offset=entry.offset + off,
                        va=va_base + entry.offset + off,
                        encoding="word32",
                        context=entry.new[max(0, off - 4) : off + 12],
                    )
                )
            for off in _cmp_imm12_positions(entry.new, va_base + entry.offset, target_id):
                tps.append(
                    TouchPoint(
                        where=group_name,
                        offset=entry.offset + off,
                        va=va_base + entry.offset + off,
                        encoding="cmp-imm12",
                        context=entry.new[max(0, off - 4) : off + 12],
                    )
                )

    return sorted(set(tps), key=lambda t: (t.where, t.offset))


def migrate_spaf_id(
    spaf: SpafHarvestData,
    old_id: int,
    new_id: int,
    touchpoints: Sequence[TouchPoint],
) -> tuple[SpafHarvestData, dict[str, Any]]:
    """Encoding-aware migration of ``old_id`` -> ``new_id`` across SPAF units and spans."""
    if not (0 <= new_id <= 0xFFF):
        raise IntegrationError(f"new SPAF string ID {new_id:#x} exceeds 12-bit imm12 limit")

    def _rewrite_at(buf: bytearray, rel_off: int, tp: TouchPoint) -> None:
        cur = int.from_bytes(buf[rel_off : rel_off + 4], "little")
        if tp.encoding == "word32":
            if cur != old_id:
                raise IntegrationError(
                    f"SPAF word32 touchpoint mismatch at {tp.offset:#x}: {cur:#x} != {old_id:#x}"
                )
            buf[rel_off : rel_off + 4] = new_id.to_bytes(4, "little")
        elif tp.encoding == "cmp-imm12":
            imm = (cur >> 10) & 0xFFF
            if imm != old_id:
                raise IntegrationError(
                    f"SPAF cmp-imm12 touchpoint mismatch at {tp.offset:#x}: {imm:#x} != {old_id:#x}"
                )
            rewritten = (cur & ~IMM12_MASK) | (new_id << 10)
            buf[rel_off : rel_off + 4] = rewritten.to_bytes(4, "little")
        else:
            raise IntegrationError(f"unsupported touchpoint encoding {tp.encoding!r}")

    new_units = dict(spaf.units)
    changed_units: list[str] = []
    for unit_name in ("core", "arena"):
        unit = spaf.units[unit_name]
        u_hits = [tp for tp in touchpoints if tp.where == unit_name]
        if not u_hits:
            continue
        buf = bytearray(unit.data)
        for tp in u_hits:
            _rewrite_at(buf, tp.offset - unit.file_offset, tp)
        new_units[unit_name] = SpafUnitData(
            name=unit.name,
            file_offset=unit.file_offset,
            va=unit.va,
            data=bytes(buf),
        )
        changed_units.append(unit_name)

    new_spans: list[SpafSpanData] = []
    changed_span_indices: list[int] = []
    for s in spaf.spans:
        s_hits = [tp for tp in touchpoints if tp.where == "spans" and s.offset <= tp.offset < s.end]
        if not s_hits:
            new_spans.append(s)
            continue
        buf = bytearray(s.new)
        for tp in s_hits:
            _rewrite_at(buf, tp.offset - s.offset, tp)
        new_spans.append(replace(s, new=bytes(buf)))
        changed_span_indices.append(s.index)

    new_hooks: list[SpafHookData] = []
    changed_hook_indices: list[int] = []
    for h in spaf.hooks:
        h_hits = [tp for tp in touchpoints if tp.where == "hooks" and h.offset <= tp.offset < h.end]
        if not h_hits:
            new_hooks.append(h)
            continue
        buf = bytearray(h.new)
        for tp in h_hits:
            _rewrite_at(buf, tp.offset - h.offset, tp)
        new_hooks.append(replace(h, new=bytes(buf)))
        changed_hook_indices.append(h.index)

    new_patches: list[SpafPatchData] = []
    changed_patch_names: list[str] = []
    for p in spaf.patches:
        p_hits = [
            tp for tp in touchpoints if tp.where == "patches" and p.offset <= tp.offset < p.end
        ]
        if not p_hits:
            new_patches.append(p)
            continue
        buf = bytearray(p.new)
        for tp in p_hits:
            _rewrite_at(buf, tp.offset - p.offset, tp)
        new_patches.append(replace(p, new=bytes(buf)))
        changed_patch_names.append(p.name)

    migrated = replace(
        spaf,
        units=new_units,
        spans=tuple(new_spans),
        hooks=tuple(new_hooks),
        patches=tuple(new_patches),
    )
    return migrated, {
        "changed_units": changed_units,
        "changed_span_indices": changed_span_indices,
        "changed_hook_indices": changed_hook_indices,
        "changed_patch_names": changed_patch_names,
    }


def migrate_cardwav_unit_ids(
    unit: bytes,
    unit_va: int,
    delta: int,
) -> tuple[bytes, list[IdHit]]:
    """Migrate Card-WAV unit string IDs strictly in ``cmp``/``add``/``sub`` imm12 fields."""
    out = bytearray(unit)
    hits: list[IdHit] = []

    for off in range(0, len(unit) - 3, 4):
        val = _word_at(unit, off)
        if CARDWAV_OLD_LO <= val <= CARDWAV_OLD_HI:
            raise IntegrationError(
                f"card-wav unit word32 {val:#x} in old ID range at {unit_va + off:#x}"
            )

    for off, ins in _iter_word_instructions(unit, unit_va):
        m = _IMM_RE.search(ins.op_str)
        if m is None:
            continue
        imm = int(m.group(1), 0)
        if not (CARDWAV_OLD_LO <= imm <= CARDWAV_OLD_HI):
            continue
        word = _word_at(unit, off)
        if ins.mnemonic not in MIGRATE_FAMILY:
            raise IntegrationError(
                f"card-wav unit ID immediate in unexpected encoding at {unit_va + off:#x}: "
                f"{ins.mnemonic} {ins.op_str}"
            )
        if (word >> 22) & 1:
            raise IntegrationError(
                f"card-wav unit shifted immediate at {unit_va + off:#x}: {ins.mnemonic} {ins.op_str}"
            )
        new_imm = imm + delta
        if not (0 <= new_imm <= 0xFFF):
            raise IntegrationError(
                f"migrated card-wav immediate {new_imm:#x} exceeds 12-bit imm12 at {unit_va + off:#x}"
            )
        struct.pack_into("<I", out, off, (word & ~IMM12_MASK) | (new_imm << 10))
        hits.append(IdHit(offset=off, mnemonic=ins.mnemonic, imm=imm))

    return bytes(out), hits


def migrate_cardwav_table_ids(tables: bytes, delta: int) -> tuple[bytes, list[IdHit]]:
    """Migrate 4-byte aligned ``word32`` IDs inside Card-WAV ``appended-tables``."""
    out = bytearray(tables)
    hits: list[IdHit] = []
    for off in range(0, len(tables) - 3, 4):
        val = _word_at(tables, off)
        if CARDWAV_OLD_LO <= val <= CARDWAV_OLD_HI:
            struct.pack_into("<I", out, off, val + delta)
            hits.append(IdHit(offset=off, mnemonic="word32", imm=val))
    return bytes(out), hits


def verify_string_id_invariants(
    tables_bytes: bytes,
    tables_offset: int,
    unit_offset: int,
    class_table_copy_offset: int,
    spaf_id: int,
    cardwav_ids: range,
    knowledge: KnowledgeBase,
) -> None:
    """Enforce FKB string ID policy, zero-class bytes, and class-table zero-zone bounds."""
    policy = knowledge.string_id_policy()
    max_id = int(policy.get("max_id", 0xFFF))
    mod_base = int(policy.get("module_text_base", 0xCB6))
    mod_stride = int(policy.get("module_stride", 76))
    spaf_slot = int(policy.get("spaf_slot", 75))
    cw_min_page = int(policy.get("cardwav_min_module_page", 10))
    zz_raw = policy.get("class_table_zero_zone") or (0x1F40, 0x1F70)
    zero_zone_lo, zero_zone_hi = int(zz_raw[0]), int(zz_raw[1])

    reserved: list[tuple[int, int, str]] = []
    for entry in policy.get("reserved_ranges") or ():
        s = entry.get("start")
        e = entry.get("end")
        lo = int(s, 0) if isinstance(s, str) else int(s)
        hi = int(e, 0) if isinstance(e, str) else int(e)
        reserved.append((lo, hi, str(entry.get("name") or entry.get("reason") or "reserved")))

    if class_table_copy_offset < tables_offset:
        raise IntegrationError(
            f"class_table_copy_offset {class_table_copy_offset:#x} precedes appended-tables {tables_offset:#x}"
        )
    if class_table_copy_offset + zero_zone_hi > unit_offset:
        raise IntegrationError(
            f"class table zero-zone end {class_table_copy_offset + zero_zone_hi:#x} "
            f"exceeds card-wav unit start {unit_offset:#x}"
        )
    rel_class = class_table_copy_offset - tables_offset
    if rel_class + zero_zone_hi > len(tables_bytes):
        raise IntegrationError(
            f"appended-tables too short ({len(tables_bytes):#x}) for class table zero-zone "
            f"end +{rel_class + zero_zone_hi:#x}"
        )

    cw_list = list(cardwav_ids)
    if len(cw_list) != CARDWAV_ID_COUNT or cw_list != list(range(cw_list[0], cw_list[0] + len(cw_list))):
        raise IntegrationError(f"card-wav IDs are not {CARDWAV_ID_COUNT} contiguous IDs: {cw_list}")

    for v in (spaf_id, *cw_list):
        if v < 0:
            raise IntegrationError(f"string ID {v:#x} must be non-negative")
        for rlo, rhi, rname in reserved:
            if rlo <= v < rhi:
                raise IntegrationError(
                    f"string ID {v:#x} falls inside FKB reserved range {rname!r} [{rlo:#x}, {rhi:#x})"
                )
        if v > max_id:
            raise IntegrationError(f"string ID {v:#x} exceeds FKB max_id {max_id:#x}")
        cls_byte = tables_bytes[rel_class + v]
        if cls_byte != 0:
            raise IntegrationError(
                f"class byte for string ID {v:#x} is {cls_byte:#x}, expected 0"
            )

    zz_slice = tables_bytes[rel_class + zero_zone_lo : rel_class + zero_zone_hi]
    if any(zz_slice):
        bad_idx = next(i for i, b in enumerate(zz_slice) if b != 0)
        raise IntegrationError(
            f"class table zero-zone polluted at ID {zero_zone_lo + bad_idx:#x} "
            f"(byte {zz_slice[bad_idx]:#x})"
        )

    page, slot = divmod(spaf_id - mod_base, mod_stride)
    if page < 0 or slot != spaf_slot:
        raise IntegrationError(
            f"SPAF string ID {spaf_id:#x} is on module page {page} slot {slot}, "
            f"expected non-negative page slot {spaf_slot}"
        )
    if spaf_id in cw_list:
        raise IntegrationError(f"SPAF string ID {spaf_id:#x} collides with card-wav IDs")

    cw_pages = {(v - mod_base) // mod_stride for v in cw_list}
    if len(cw_pages) != 1:
        raise IntegrationError(
            f"card-wav IDs {cw_list[0]:#x}..{cw_list[-1]:#x} span multiple pages {sorted(cw_pages)}"
        )
    (cw_page,) = cw_pages
    if cw_page < cw_min_page:
        raise IntegrationError(
            f"card-wav IDs sit on module page {cw_page}, must be >= {cw_min_page}"
        )


def _resolve_symbol_va(ctx: IntegrationContext, symbol_id: str, fallback_va: int | None) -> int | None:
    if symbol_id in ctx.knowledge.symbols:
        sa = ctx.knowledge.symbols.get(symbol_id).address_for(ctx.profile.profile_id)
        if sa is not None:
            return ctx.profile.to_main_va(Address(sa.address.space, sa.address.value))
    return fallback_va


def _resolve_expected_word(ctx: IntegrationContext, symbol_id: str, fallback_word: int) -> int:
    if symbol_id in ctx.knowledge.symbols:
        sa = ctx.knowledge.symbols.get(symbol_id).address_for(ctx.profile.profile_id)
        if sa is not None and sa.expected_bytes_hex:
            raw = bytes.fromhex(sa.expected_bytes_hex)
            if len(raw) >= 4:
                return struct.unpack_from("<I", raw, 0)[0]
    return fallback_word


def _extract_cardwav_harvest(ctx: IntegrationContext) -> CardWavHarvestData:
    cw_out = ctx.adapter_outputs.get("card_wav")
    if cw_out is not None:
        harvest = cw_out.metadata.get("card_wav_harvest")
        if isinstance(harvest, CardWavHarvestData):
            return harvest
    fallback = ctx.shared_state.get("card_wav_harvest")
    if isinstance(fallback, CardWavHarvestData):
        return fallback
    raise IntegrationError(
        "text_resolver_chain requires CardWavHarvestData in "
        "ctx.adapter_outputs['card_wav'].metadata['card_wav_harvest']"
    )


class TextResolverChainComposer:
    """Synthesizes the three-party ``0x4032E130`` UI text resolver chain & string ID migrations."""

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
        if ctx.base_main is None:
            raise IntegrationError("text_resolver_chain requires ctx.base_main")
        if ctx.stock_main is None:
            raise IntegrationError("text_resolver_chain requires ctx.stock_main")
        if ctx.code_allocator is None:
            raise IntegrationError("text_resolver_chain requires ctx.code_allocator")
        if ctx.id_allocator is None:
            raise IntegrationError("text_resolver_chain requires ctx.id_allocator")

        working = ctx.shared_state.get("spaf_working")
        if not isinstance(working, SpafWorkingState):
            raise IntegrationError(
                "text_resolver_chain requires ctx.shared_state['spaf_working'] from spaf_relocation"
            )
        cardwav = _extract_cardwav_harvest(ctx)

        va_base = ctx.profile.main_va_base()
        chain_va = _resolve_symbol_va(ctx, "nikon.text.resolver", CHAIN_VA)
        assert chain_va is not None
        chain_off = chain_va - va_base

        expected_fen_handler = _resolve_symbol_va(ctx, "fenestra.text.handler", None)
        expected_134_word = _resolve_expected_word(ctx, "nikon.text.resolver_cont", STOCK_134_WORD)

        # 1) Verify Fenestra base hook at 0x4032E130 and stock continuation at 0x4032E134
        if chain_off < 0 or chain_off + 8 > len(ctx.base_main):
            raise IntegrationError(f"chain site {chain_va:#x} out of base_main bounds")
        fen_word = _word_at(ctx.base_main, chain_off)
        fen_handler = decode_branch_target(fen_word, chain_va)
        if fen_handler is None:
            raise IntegrationError(
                f"base hook at {chain_va:#x} is not a b/bl branch: {fen_word:08x}"
            )
        if expected_fen_handler is not None and fen_handler != expected_fen_handler:
            raise IntegrationError(
                f"base hook at {chain_va:#x} targets {fen_handler:#x}, "
                f"expected FKB fenestra.text.handler {expected_fen_handler:#x}"
            )
        word_134 = _word_at(ctx.base_main, chain_off + 4)
        if word_134 != expected_134_word:
            raise IntegrationError(
                f"base word at {chain_va + 4:#x} is {word_134:08x}, "
                f"expected stock {expected_134_word:08x}"
            )

        # 2) Verify Card-WAV hook at 0x4032E130, bounds cmp pair, and unique miss branch -> 0x4032E134
        cw_hooks = [s for s in cardwav.in_main if s.offset == chain_off]
        if len(cw_hooks) != 1 or len(cw_hooks[0].new) != 4:
            raise IntegrationError(
                f"card-wav hook write at {chain_va:#x} not found or invalid"
            )
        cw_entry_va = decode_branch_target(_word_at(cw_hooks[0].new, 0), chain_va)
        if cw_entry_va is None:
            raise IntegrationError(f"card-wav hook at {chain_va:#x} is not a b/bl branch")

        tables_span, unit_span = cardwav.appended
        unit_raw = unit_span.new
        unit_va = va_base + unit_span.offset
        entry_rel = cw_entry_va - unit_va
        if entry_rel < 0 or entry_rel + 12 > len(unit_raw):
            raise IntegrationError(
                f"card-wav entry {cw_entry_va:#x} outside appended-unit [{unit_va:#x}, {unit_va + len(unit_raw):#x})"
            )
        cmp_lo = _word_at(unit_raw, entry_rel)
        cmp_hi = _word_at(unit_raw, entry_rel + 8)
        for w, label, want_imm in (
            (cmp_lo, "lo", CARDWAV_ID_FIRST),
            (cmp_hi, "hi", CARDWAV_ID_LAST_EXCL),
        ):
            if (w >> 24) != 0x71:
                raise IntegrationError(f"card-wav stub {label}-bound is not cmp: {w:08x}")
            got_imm = (w >> 10) & 0xFFF
            if got_imm != want_imm:
                raise IntegrationError(
                    f"card-wav stub {label}-bound imm12 is {got_imm:#x}, expected {want_imm:#x}"
                )

        cw_miss_offsets = [
            off
            for off in range(0, len(unit_raw) - 3, 4)
            if decode_branch_target(_word_at(unit_raw, off), unit_va + off) == chain_va + 4
        ]
        if len(cw_miss_offsets) != 1:
            raise IntegrationError(
                f"expected exactly 1 branch to {chain_va + 4:#x} in card-wav unit, "
                f"found {len(cw_miss_offsets)}"
            )
        cw_miss_off = cw_miss_offsets[0]

        # 3) Verify relocated SPAF core entry at core_va + 0x40 (prologue + bl/cbnz + stock 0x4032E134)
        core_unit = working.harvest.units["core"]
        arena_unit = working.harvest.units["arena"]
        core_va = core_unit.va
        arena_va = arena_unit.va
        spaf_entry_va = core_va + SPAF_ENTRY_OFFSET
        if SPAF_MISS_OFFSET + 4 > len(core_unit.data):
            raise IntegrationError("relocated SPAF core_lite too small for text resolver entry")

        prologue = tuple(
            _word_at(core_unit.data, SPAF_ENTRY_OFFSET + i) for i in range(0, 0x20, 4)
        )
        if prologue != SPAF_PROLOGUE_EXPECTED:
            raise IntegrationError(
                f"SPAF prologue mismatch at {spaf_entry_va:#x}: {[f'{w:08x}' for w in prologue]}"
            )
        w20 = _word_at(core_unit.data, SPAF_ENTRY_OFFSET + 0x20)
        w24 = _word_at(core_unit.data, SPAF_ENTRY_OFFSET + 0x24)
        w28 = _word_at(core_unit.data, SPAF_MISS_OFFSET)
        if (w20 >> 26) != 0x25:
            raise IntegrationError(f"SPAF entry+0x20 is not bl: {w20:08x}")
        if (w24 >> 24) != 0x35:
            raise IntegrationError(f"SPAF entry+0x24 is not cbnz: {w24:08x}")
        if w28 != expected_134_word:
            raise IntegrationError(
                f"SPAF miss-block head at core+{SPAF_MISS_OFFSET:#x} is {w28:08x}, "
                f"expected stock {expected_134_word:08x}"
            )

        # 4) Allocate collision-free string IDs exclusively via FKB IdAllocator
        spaf_id_alloc = ctx.id_allocator.allocate_slot_id(
            INTEGRATION_FEATURE_ID,
            f"{INTEGRATION_FEATURE_ID}.spaf_id",
            base_image=ctx.base_main,
            reference_images={
                "stock": ctx.stock_main,
                "cardwav": cardwav.grown_main[: len(ctx.stock_main)],
            },
            resource_id="spaf.title_string_id",
        )
        spaf_id = spaf_id_alloc.start_id

        cw_id_allocs = ctx.id_allocator.allocate_contiguous_range(
            INTEGRATION_FEATURE_ID,
            f"{INTEGRATION_FEATURE_ID}.cardwav_ids",
            count=CARDWAV_ID_COUNT,
            min_page=ctx.id_allocator.cardwav_min_module_page,
            start_after=spaf_id,
            resource_id="cardwav.label_string_ids",
        )
        cardwav_ids = range(cw_id_allocs[0].start_id, cw_id_allocs[-1].start_id + 1)
        cw_delta = cardwav_ids.start - CARDWAV_ID_FIRST

        # 5) Allocate 32 B unstacking shim exclusively via FKB CodeAllocator
        shim_mod_id = f"{INTEGRATION_FEATURE_ID}.shim"
        shim_alloc = ctx.code_allocator.allocate(
            resource_id=SHIM_POLICY_SLOT,
            owner_feature=INTEGRATION_FEATURE_ID,
            modification_id=shim_mod_id,
            size=SHIM_SIZE,
            alignment=SHIM_ALIGNMENT,
            kind=ResourceKind.HOOK_TRAMPOLINE,
            branch_reach_from_vas=(core_va + SPAF_MISS_OFFSET, fen_handler),
            image=ctx.base_main,
            require_zero=True,
        )
        shim_va = shim_alloc.start
        shim_off = ctx.profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, shim_va))
        if shim_off < 0 or shim_off + SHIM_SIZE > len(ctx.stock_main):
            raise IntegrationError(f"allocated shim {shim_va:#x} out of stock_main bounds")
        if any(ctx.stock_main[shim_off : shim_off + SHIM_SIZE]):
            raise IntegrationError(f"allocated shim slot {shim_va:#x} is not zero in stock_main")

        shim_bytes = build_unstacking_shim(shim_va, fen_handler)

        # 6) Enumerate and migrate all 18 SPAF touchpoints of ID 3137 -> spaf_id
        spaf_tps = enumerate_spaf_id_touchpoints(
            working.harvest, target_id=OLD_SPAF_STRING_ID, va_base=va_base
        )
        w32_cnt = sum(1 for tp in spaf_tps if tp.encoding == "word32")
        cmp_cnt = sum(1 for tp in spaf_tps if tp.encoding == "cmp-imm12")
        if (
            len(spaf_tps) != EXPECTED_SPAF_TOUCHPOINTS
            or w32_cnt != EXPECTED_SPAF_WORD32
            or cmp_cnt != EXPECTED_SPAF_CMP_IMM12
        ):
            raise IntegrationError(
                f"expected {EXPECTED_SPAF_TOUCHPOINTS} SPAF ID {OLD_SPAF_STRING_ID} touchpoints "
                f"({EXPECTED_SPAF_WORD32} word32 + {EXPECTED_SPAF_CMP_IMM12} cmp-imm12), "
                f"got {len(spaf_tps)} ({w32_cnt} word32 + {cmp_cnt} cmp-imm12)"
            )

        migrated_spaf, mig_stats = migrate_spaf_id(
            working.harvest, OLD_SPAF_STRING_ID, spaf_id, spaf_tps
        )
        residual_spaf_tps = enumerate_spaf_id_touchpoints(
            migrated_spaf, target_id=OLD_SPAF_STRING_ID, va_base=va_base
        )
        if residual_spaf_tps:
            raise IntegrationError(
                f"residual SPAF ID {OLD_SPAF_STRING_ID} touchpoints remain after migration: "
                f"{[hex(t.va) for t in residual_spaf_tps]}"
            )

        # 7) Re-encode SPAF core+0x68 miss branch -> unstacking shim
        spaf_miss_word = reencode_branch(0x14000000, core_va + SPAF_MISS_OFFSET, shim_va)
        final_core_buf = bytearray(migrated_spaf.units["core"].data)
        struct.pack_into("<I", final_core_buf, SPAF_MISS_OFFSET, spaf_miss_word)
        final_core_unit = SpafUnitData(
            name="core",
            file_offset=core_unit.file_offset,
            va=core_va,
            data=bytes(final_core_buf),
        )
        final_units = dict(migrated_spaf.units)
        final_units["core"] = final_core_unit
        migrated_spaf = replace(migrated_spaf, units=final_units)

        # 8) Migrate Card-WAV unit & table IDs and re-encode miss branch -> spaf_entry_va
        migrated_unit_bytes, cw_unit_hits = migrate_cardwav_unit_ids(unit_raw, unit_va, cw_delta)
        got_unit_hits = tuple((h.offset, h.mnemonic, h.imm) for h in cw_unit_hits)
        if got_unit_hits != CARDWAV_UNIT_ID_HITS:
            raise IntegrationError(
                f"card-wav unit ID touchpoints changed: "
                f"got {[(hex(o), m, hex(i)) for o, m, i in got_unit_hits]}"
            )

        migrated_tables_bytes, cw_table_hits = migrate_cardwav_table_ids(tables_span.new, cw_delta)
        got_table_hits = tuple((h.offset, h.mnemonic, h.imm) for h in cw_table_hits)
        if got_table_hits != CARDWAV_TABLE_ID_HITS:
            raise IntegrationError(
                f"card-wav table ID touchpoints changed: "
                f"got {[(hex(o), m, hex(i)) for o, m, i in got_table_hits]}"
            )

        cw_miss_word = reencode_branch(
            _word_at(migrated_unit_bytes, cw_miss_off),
            unit_va + cw_miss_off,
            spaf_entry_va,
        )
        final_cw_unit_buf = bytearray(migrated_unit_bytes)
        struct.pack_into("<I", final_cw_unit_buf, cw_miss_off, cw_miss_word)
        final_cw_unit_bytes = bytes(final_cw_unit_buf)

        # Verify zero residual branches to 0x4032E134 in card-wav unit
        residual_cw_miss = [
            off
            for off in range(0, len(final_cw_unit_bytes) - 3, 4)
            if decode_branch_target(_word_at(final_cw_unit_bytes, off), unit_va + off)
            == chain_va + 4
        ]
        if residual_cw_miss:
            raise IntegrationError(
                f"residual card-wav branch(es) to {chain_va + 4:#x}: {[hex(o) for o in residual_cw_miss]}"
            )

        # Verify all FKB string ID policy & class-table zero-zone invariants
        verify_string_id_invariants(
            migrated_tables_bytes,
            tables_span.offset,
            unit_span.offset,
            cardwav.class_table_copy_offset,
            spaf_id,
            cardwav_ids,
            ctx.knowledge,
        )

        # 9) Chain head branch at 0x4032E130 -> Card-WAV entry
        head_word = reencode_branch(0x14000000, chain_va, cw_entry_va)
        head_new_bytes = struct.pack("<I", head_word)
        fen_word_bytes = struct.pack("<I", fen_word)

        # 10) Emit INTEGRATION_DERIVED Modifications superseding pre-migration versions
        emitted: list[Modification] = []
        superseded: list[str] = []
        cap_ids = (self.spec.capability_id,) if self.spec.capability_id else ()

        # 10a) Final migrated/chained SPAF core_lite
        prior_core_mod_id = working.unit_mod_ids["core"]
        core_mod_id = f"{INTEGRATION_FEATURE_ID}.unit.core_lite"
        core_zero_sha = sha256_bytes(b"\x00" * final_core_unit.size)
        emitted.append(
            Modification(
                modification_id=core_mod_id,
                feature_id=INTEGRATION_FEATURE_ID,
                target=TargetSpec.from_main_va(
                    final_core_unit.va,
                    final_core_unit.size,
                    expected_preimage_sha256=core_zero_sha,
                    symbol_id=POLICY_SLOT_CORE,
                ),
                operation=CodeRelocation(
                    unit_name="core_lite",
                    old_base_va=working.original_harvest.units["core"].va,
                    new_base_va=final_core_unit.va,
                    resource_id=POLICY_SLOT_CORE,
                    code_hex=final_core_unit.data.hex(),
                    relocated_refs_count=3,
                    alignment=UNIT_ALIGNMENT,
                    has_embedded_data=True,
                ),
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=cap_ids,
                supersedes=(prior_core_mod_id,),
                provenance=self._provenance(
                    ctx,
                    (
                        f"Final SPAF core_lite at {core_va:#x} (ID {OLD_SPAF_STRING_ID:#x}->{spaf_id:#x}, "
                        f"miss core+{SPAF_MISS_OFFSET:#x}->shim {shim_va:#x})"
                    ),
                ),
                priority=115,
                tag="integration:text_resolver_chain:unit:core",
                resolved_target=ResolvedTarget(
                    symbol_id=POLICY_SLOT_CORE,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=final_core_unit.file_offset,
                    size=final_core_unit.size,
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=core_zero_sha,
                    profile_id=ctx.profile.profile_id,
                ),
            )
        )
        superseded.append(prior_core_mod_id)
        working.unit_mod_ids["core"] = core_mod_id

        # 10b) Only re-emit arena_v35 if ID migration actually modified arena bytes
        if "arena" in mig_stats["changed_units"]:
            final_arena_unit = migrated_spaf.units["arena"]
            prior_arena_mod_id = working.unit_mod_ids["arena"]
            arena_mod_id = f"{INTEGRATION_FEATURE_ID}.unit.arena_v35"
            arena_zero_sha = sha256_bytes(b"\x00" * final_arena_unit.size)
            emitted.append(
                Modification(
                    modification_id=arena_mod_id,
                    feature_id=INTEGRATION_FEATURE_ID,
                    target=TargetSpec.from_main_va(
                        final_arena_unit.va,
                        final_arena_unit.size,
                        expected_preimage_sha256=arena_zero_sha,
                        symbol_id=POLICY_SLOT_ARENA,
                    ),
                    operation=CodeRelocation(
                        unit_name="arena_v35",
                        old_base_va=working.original_harvest.units["arena"].va,
                        new_base_va=final_arena_unit.va,
                        resource_id=POLICY_SLOT_ARENA,
                        code_hex=final_arena_unit.data.hex(),
                        relocated_refs_count=1,
                        alignment=UNIT_ALIGNMENT,
                        has_embedded_data=True,
                    ),
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    capability_ids=cap_ids,
                    supersedes=(prior_arena_mod_id,),
                    provenance=self._provenance(
                        ctx,
                        f"Migrated SPAF arena_v35 at {arena_va:#x} (ID {OLD_SPAF_STRING_ID:#x}->{spaf_id:#x})",
                    ),
                    priority=136,
                    tag="integration:text_resolver_chain:unit:arena",
                    resolved_target=ResolvedTarget(
                        symbol_id=POLICY_SLOT_ARENA,
                        address_space=AddressSpace.FILE_OFFSET.value,
                        offset=final_arena_unit.file_offset,
                        size=final_arena_unit.size,
                        locator_method=LocatorMethod.EXACT_ADDRESS.value,
                        confidence=1.0,
                        preimage_sha256=arena_zero_sha,
                        profile_id=ctx.profile.profile_id,
                    ),
                )
            )
            superseded.append(prior_arena_mod_id)
            working.unit_mod_ids["arena"] = arena_mod_id

        # 10c) Migrated SPAF spans (AF blob span 23 + checkbox span 27 + custom96 rows span 29)
        changed_span_set = set(mig_stats["changed_span_indices"])
        for s in migrated_spaf.spans:
            if s.index not in changed_span_set:
                continue
            prior_span_mid = working.span_mod_ids.get(
                s.index, f"spaf.span.{s.index:02d}.{s.va:#010x}"
            )
            new_span_mid = f"{INTEGRATION_FEATURE_ID}.span.{s.index:02d}.{s.va:#010x}"
            pre_sha = sha256_bytes(s.old)
            emitted.append(
                Modification(
                    modification_id=new_span_mid,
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
                    supersedes=(prior_span_mid,),
                    provenance=self._provenance(
                        ctx,
                        f"Migrated SPAF span #{s.index:02d} at {s.va:#x} (ID {OLD_SPAF_STRING_ID:#x}->{spaf_id:#x})",
                    ),
                    priority=105,
                    tag=f"integration:text_resolver_chain:span:{s.index:02d}",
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
            superseded.append(prior_span_mid)
            working.span_mod_ids[s.index] = new_span_mid

        # 10d) Final migrated Card-WAV appended-tables
        cw_tables_mod_id = f"{INTEGRATION_FEATURE_ID}.card_wav.appended_tables"
        cw_tables_orig_id = "card_wav.appended.tables"
        emitted.append(
            Modification(
                modification_id=cw_tables_mod_id,
                feature_id=INTEGRATION_FEATURE_ID,
                target=TargetSpec.from_file_offset(
                    tables_span.offset,
                    len(migrated_tables_bytes),
                    allow_append=True,
                    symbol_id="card_wav.appended_tables",
                ),
                operation=ResourceAppend(
                    region_name="appended-tables",
                    resource_id="card_wav.appended-tables",
                    data_hex=migrated_tables_bytes.hex(),
                    expected_base_length=CARDWAV_MAIN_LEN,
                    pad_alignment=4,
                    target_offset=tables_span.offset,
                ),
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=cap_ids,
                supersedes=(cw_tables_orig_id,),
                provenance=self._provenance(
                    ctx,
                    (
                        f"Migrated card-wav appended-tables (+{cw_delta:#x}: "
                        f"[{CARDWAV_ID_FIRST:#x},{CARDWAV_ID_LAST_EXCL:#x}) -> "
                        f"[{cardwav_ids.start:#x},{cardwav_ids.stop:#x}))"
                    ),
                ),
                priority=145,
                tag="integration:text_resolver_chain:cardwav:appended-tables",
                resolved_target=ResolvedTarget(
                    symbol_id="card_wav.appended_tables",
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=tables_span.offset,
                    size=len(migrated_tables_bytes),
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=sha256_bytes(b""),
                    profile_id=ctx.profile.profile_id,
                ),
            )
        )
        superseded.append(cw_tables_orig_id)

        # 10e) Final migrated & miss-rewired Card-WAV appended-unit
        cw_unit_mod_id = f"{INTEGRATION_FEATURE_ID}.card_wav.appended_unit"
        cw_unit_orig_id = "card_wav.appended.unit"
        emitted.append(
            Modification(
                modification_id=cw_unit_mod_id,
                feature_id=INTEGRATION_FEATURE_ID,
                target=TargetSpec.from_file_offset(
                    unit_span.offset,
                    len(final_cw_unit_bytes),
                    allow_append=True,
                    symbol_id="card_wav.appended_unit",
                ),
                operation=ResourceAppend(
                    region_name="appended-unit",
                    resource_id="card_wav.appended-unit",
                    data_hex=final_cw_unit_bytes.hex(),
                    expected_base_length=unit_span.offset,
                    pad_alignment=16,
                    target_offset=unit_span.offset,
                ),
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=cap_ids,
                supersedes=(cw_unit_orig_id,),
                provenance=self._provenance(
                    ctx,
                    (
                        f"Migrated card-wav appended-unit (+{cw_delta:#x}) and re-encoded "
                        f"miss branch +{cw_miss_off:#x} -> SPAF entry {spaf_entry_va:#x}"
                    ),
                ),
                priority=155,
                tag="integration:text_resolver_chain:cardwav:appended-unit",
                resolved_target=ResolvedTarget(
                    symbol_id="card_wav.appended_unit",
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=unit_span.offset,
                    size=len(final_cw_unit_bytes),
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=sha256_bytes(b""),
                    profile_id=ctx.profile.profile_id,
                ),
            )
        )
        superseded.append(cw_unit_orig_id)

        # 10f) Three-party chain head HookChain at 0x4032E130 (old_hex = Fenestra base hook)
        head_supersedes_list: list[str] = []
        seen_head_sup: set[str] = set()

        def _add_head_sup(mid: str) -> None:
            if mid and mid not in seen_head_sup:
                seen_head_sup.add(mid)
                head_supersedes_list.append(mid)

        for orig_h in working.original_harvest.hooks:
            if orig_h.offset == chain_off:
                if orig_h.index in working.hook_mod_ids:
                    _add_head_sup(working.hook_mod_ids[orig_h.index])
                _add_head_sup(f"spaf.hook.{orig_h.index:02d}.{orig_h.va:#010x}")
        for orig_s in working.original_harvest.spans:
            if orig_s.offset == chain_off:
                if orig_s.index in working.span_mod_ids:
                    _add_head_sup(working.span_mod_ids[orig_s.index])
                _add_head_sup(f"spaf.span.{orig_s.index:02d}.{orig_s.va:#010x}")
        _add_head_sup(f"card_wav.hook.{chain_va:#010x}")

        head_mod_id = f"{INTEGRATION_FEATURE_ID}.head"
        fen_pre_sha = sha256_bytes(fen_word_bytes)
        emitted.append(
            Modification(
                modification_id=head_mod_id,
                feature_id=INTEGRATION_FEATURE_ID,
                target=TargetSpec.from_file_offset(
                    chain_off,
                    4,
                    expected_preimage_hex=fen_word_bytes.hex(),
                    expected_preimage_sha256=fen_pre_sha,
                    symbol_id="nikon.text.resolver",
                ),
                operation=HookChain(
                    hook_id="nikon.text.resolver",
                    chain_order=("card_wav", "spaf", "fenestra"),
                    entry_va=chain_va,
                    dispatcher_va=cw_entry_va,
                    old_instruction_hex=fen_word_bytes.hex(),
                    new_instruction_hex=head_new_bytes.hex(),
                ),
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=cap_ids,
                supersedes=tuple(head_supersedes_list),
                provenance=self._provenance(
                    ctx,
                    (
                        f"Three-party text resolver head at {chain_va:#x}: "
                        f"b {cw_entry_va:#x} -> {spaf_entry_va:#x} -> shim {shim_va:#x} -> {fen_handler:#x}"
                    ),
                ),
                priority=160,
                tag="integration:text_resolver_chain:head",
                resolved_target=ResolvedTarget(
                    symbol_id="nikon.text.resolver",
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=chain_off,
                    size=4,
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=fen_pre_sha,
                    profile_id=ctx.profile.profile_id,
                ),
            )
        )
        superseded.extend(head_supersedes_list)

        # 10g) 32 B unstacking trampoline at shim_va (allocated by CodeAllocator)
        shim_zero_sha = sha256_bytes(b"\x00" * SHIM_SIZE)
        emitted.append(
            Modification(
                modification_id=shim_mod_id,
                feature_id=INTEGRATION_FEATURE_ID,
                target=TargetSpec.from_main_va(
                    shim_va,
                    SHIM_SIZE,
                    expected_preimage_hex="00" * SHIM_SIZE,
                    expected_preimage_sha256=shim_zero_sha,
                    symbol_id=SHIM_POLICY_SLOT,
                ),
                operation=Trampoline(
                    resource_id=SHIM_POLICY_SLOT,
                    code_hex=shim_bytes.hex(),
                    target_va=fen_handler,
                    return_va=core_va + SPAF_MISS_OFFSET,
                    alignment=SHIM_ALIGNMENT,
                    allocated_va=shim_va,
                ),
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=cap_ids,
                provenance=self._provenance(
                    ctx,
                    f"32 B unstacking trampoline at {shim_va:#x} -> Fenestra {fen_handler:#x}",
                ),
                priority=165,
                tag="integration:text_resolver_chain:shim",
                resolved_target=ResolvedTarget(
                    symbol_id=SHIM_POLICY_SLOT,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=shim_off,
                    size=SHIM_SIZE,
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=shim_zero_sha,
                    profile_id=ctx.profile.profile_id,
                ),
            )
        )

        # 11) Update shared_state (and optional working_preview) for downstream composers & audits
        working.harvest = migrated_spaf
        chain_spec = TextChainSpec(
            spaf_id=spaf_id,
            cardwav_ids=cardwav_ids,
            shim_va=shim_va,
            shim=shim_bytes,
            core_va=core_va,
            arena_va=arena_va,
            cardwav_entry_va=cw_entry_va,
            fenestra_handler_va=fen_handler,
            head_word=head_word,
            fenestra_hook_word=fen_word,
            cardwav_miss=(cw_miss_off, cw_miss_word),
            spaf_miss=(SPAF_MISS_OFFSET, spaf_miss_word),
            cardwav_id_delta=cw_delta,
            class_table_copy_offset=cardwav.class_table_copy_offset,
            spaf_touchpoints_count=len(spaf_tps),
            cardwav_unit_hits_count=len(cw_unit_hits),
            cardwav_table_hits_count=len(cw_table_hits),
        )
        ctx.shared_state["chain_spec"] = chain_spec
        ctx.shared_state["cardwav_appended_unit_mod_id"] = cw_unit_mod_id
        for s in migrated_spaf.spans:
            if s.index in changed_span_set and s.size > 0x4000:
                ctx.shared_state["spaf_af_span_mod_id"] = working.span_mod_ids[s.index]
        ctx.shared_state["cardwav_working"] = {
            "appended_tables": RawDiffSpan(
                offset=tables_span.offset,
                old=tables_span.old,
                new=migrated_tables_bytes,
                tag=tables_span.tag,
            ),
            "appended_unit": RawDiffSpan(
                offset=unit_span.offset,
                old=unit_span.old,
                new=final_cw_unit_bytes,
                tag=unit_span.tag,
            ),
            "appended_tables_mod_id": cw_tables_mod_id,
            "appended_unit_mod_id": cw_unit_mod_id,
            "class_table_copy_offset": cardwav.class_table_copy_offset,
        }

        preview = ctx.ensure_working_preview()
        needed_len = max(
            len(preview),
            tables_span.offset + len(migrated_tables_bytes),
            unit_span.offset + len(final_cw_unit_bytes),
            final_core_unit.end,
            shim_off + SHIM_SIZE,
        )
        if needed_len > len(preview):
            preview.extend(b"\x00" * (needed_len - len(preview)))
        preview[final_core_unit.file_offset : final_core_unit.end] = final_core_unit.data
        for s in migrated_spaf.spans:
            if s.index in changed_span_set and s.end <= len(preview):
                preview[s.offset : s.end] = s.new
        preview[chain_off : chain_off + 4] = head_new_bytes
        preview[shim_off : shim_off + SHIM_SIZE] = shim_bytes
        preview[tables_span.offset : tables_span.offset + len(migrated_tables_bytes)] = (
            migrated_tables_bytes
        )
        preview[unit_span.offset : unit_span.offset + len(final_cw_unit_bytes)] = (
            final_cw_unit_bytes
        )

        dedup_superseded = tuple(dict.fromkeys(superseded))
        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=tuple(emitted),
            superseded_mod_ids=dedup_superseded,
            allocations=(shim_alloc,),
            id_allocations=(spaf_id_alloc, *cw_id_allocs),
            notes=(
                f"migrated SPAF string ID {OLD_SPAF_STRING_ID:#x} -> {spaf_id:#x} across {len(spaf_tps)} touchpoints",
                (
                    f"migrated card-wav string IDs [{CARDWAV_ID_FIRST:#x},{CARDWAV_ID_LAST_EXCL:#x}) -> "
                    f"[{cardwav_ids.start:#x},{cardwav_ids.stop:#x}) (+{cw_delta:#x}; "
                    f"{len(cw_unit_hits)} unit + {len(cw_table_hits)} table hits)"
                ),
                (
                    f"chained {chain_va:#x} -> card-wav {cw_entry_va:#x} -> SPAF {spaf_entry_va:#x} "
                    f"-> shim {shim_va:#x} -> Fenestra {fen_handler:#x}"
                ),
            ),
            audit_metadata={
                **chain_spec.to_dict(),
                "spaf_word32_touchpoints": w32_cnt,
                "spaf_cmp_imm12_touchpoints": cmp_cnt,
                "migrated_spaf_span_indices": list(mig_stats["changed_span_indices"]),
            },
        )


def create_composer(spec: IntegrationSpec) -> TextResolverChainComposer:
    """Factory used by IntegrationEngine to instantiate ``TextResolverChainComposer``."""
    return TextResolverChainComposer(spec)
