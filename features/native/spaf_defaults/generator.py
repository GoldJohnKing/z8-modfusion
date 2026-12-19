"""ModFusion Native Feature: SPAF default-all-on lazy-initialization trampolines (3x64 B = 192 B).

Self-contained ModFusion Next generator (zero imports from ``src/z8aio/``).

Allocates its 192 B executable trampoline slot exclusively through FKB ``CodeAllocator``
(never hardcoding a fallback VA that bypasses the allocator), validates all post-SPAF
preimages, literal pools, and photo/video bit tables, and emits:
  - 1 ``CodeInjection`` modification (192 B at ``allocated_va``)
  - 3 ``InstructionPatch`` hook modifications (``0x40F411E8``, ``0x40F413B0``, ``0x40F41468``)
all tagged ``ModificationSourceType.MODFUSION_NATIVE`` with exact preimages and explicit
DAG dependencies on the SPAF AF span.

In offline/planning mode (when no post-SPAF image is available), emits ``executable=False``
symbolic placeholder modifications (never executable NOPs).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.core.context import BuildContext
from framework.engine.linker import encode_arm64_branch
from framework.integration.base import resolve_modfusion_revision
from framework.knowledge.locator import LocatorMethod
from framework.knowledge.profile import FirmwareProfile
from framework.knowledge.structures import KnowledgeBase
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import CodeInjection, Hook, InstructionPatch
from framework.resources.code_allocator import AllocationPolicy, CodeAllocator
from framework.resources.registry import Allocation, OccupancyMap, ResourceKind
from framework.validation.models import TestSpec, ValidationLevel

FEATURE_ID = "native.spaf_defaults"
POLICY_SLOT = "native.spaf_defaults"
ALIGNMENT = 0x1000
SHIM_LEN = 0xC0  # 3 entries x 64 bytes = 192 B
ENTRY_LEN = 0x40  # 16 instructions x 4 bytes

MASK_BASE_VA = 0x0A03D49D04  # DS group 0x0A item 0 bank 1 storage base
INIT_MAGIC = 0x3246415A  # ASCII 'ZAF2'
DEFAULT_PHOTO_MASK = 0x5FF  # 10 photo AF mode bits
DEFAULT_VIDEO_MASK = 0x6F1  # 7 video AF mode bits

# 64-bit literal pools holding MASK_BASE_VA inside SPAF AF span
LITERAL_A_VA = 0x40F41208
LITERAL_B_VA = 0x40F414F8

# Photo (10 entries) and video (7 entries) bit tables inside SPAF menu span
PHOTO_BITS_VA = 0x4327A528
PHOTO_BITS_COUNT = 10
VIDEO_BITS_VA = 0x4327A92C
VIDEO_BITS_COUNT = 7

DEFAULT_SPAF_AF_SPAN_DEP = "spaf.span.af_blob"


@dataclass(frozen=True)
class HookSite:
    """One SPAF entry site where ``orig_word`` is replaced with ``b entry_va``."""

    mod_suffix: str
    tag: str
    symbol_id: str
    hook_va: int
    orig_word: int
    orig_asm: str
    base_load_va: int
    base_load_word: int
    base_reg: int
    scratch_regs: tuple[int, int, int]
    return_va: int


HOOK_SITES: tuple[HookSite, ...] = (
    HookSite(
        mod_suffix="gate",
        tag="spaf-defaults-gate",
        symbol_id="hook.spaf.defaults_gate",
        hook_va=0x40F411E8,
        orig_word=0xB94005C9,
        orig_asm="ldr w9, [x14, #4]",
        base_load_va=0x40F411E4,
        base_load_word=0x5800012E,  # ldr x14, #0x40f41208
        base_reg=14,
        scratch_regs=(9, 11, 12),
        return_va=0x40F411EC,
    ),
    HookSite(
        mod_suffix="menu_populate",
        tag="spaf-defaults-menu-populate",
        symbol_id="hook.spaf.defaults_menu_populate",
        hook_va=0x40F413B0,
        orig_word=0x7106AD1F,
        orig_asm="cmp w8, #0x1ab",
        base_load_va=0x40F413AC,
        base_load_word=0x58000A69,  # ldr x9, #0x40f414f8
        base_reg=9,
        scratch_regs=(10, 11, 12),
        return_va=0x40F413B4,
    ),
    HookSite(
        mod_suffix="menu_toggle",
        tag="spaf-defaults-menu-toggle",
        symbol_id="hook.spaf.defaults_menu_toggle",
        hook_va=0x40F41468,
        orig_word=0x7106AD1F,
        orig_asm="cmp w8, #0x1ab",
        base_load_va=0x40F41464,
        base_load_word=0x580004B5,  # ldr x21, #0x40f414f8
        base_reg=21,
        scratch_regs=(9, 10, 11),
        return_va=0x40F4146C,
    ),
)


@dataclass(frozen=True)
class SpafDefaultsSpec:
    """Assembled 192 B trampoline payload and its three hook branch encodings."""

    shim: bytes
    shim_va: int
    # Each entry: (site, entry_va, hook_word)
    hooks: tuple[tuple[HookSite, int, int], ...]


# ---- Self-contained AArch64 instruction encoders ----


def _ldar_w(rt: int, rn: int) -> int:
    """``ldar Wt, [Xn]`` (32-bit acquire load)."""
    return 0x88DFFC00 | (rn << 5) | rt


def _stlr_w(rt: int, rn: int) -> int:
    """``stlr Wt, [Xn]`` (32-bit release store)."""
    return 0x889FFC00 | (rn << 5) | rt


def _ldr_w_imm(rt: int, rn: int, imm12: int) -> int:
    """``ldr Wt, [Xn, #imm12]`` (unsigned 4-byte scaled offset)."""
    if imm12 < 0 or imm12 % 4 != 0 or (imm12 // 4) >= 0x1000:
        raise ValueError(f"ldr imm12 out of range: {imm12}")
    return 0xB9400000 | ((imm12 // 4) << 10) | (rn << 5) | rt


def _str_w_imm(rt: int, rn: int, imm12: int) -> int:
    """``str Wt, [Xn, #imm12]`` (unsigned 4-byte scaled offset)."""
    if imm12 < 0 or imm12 % 4 != 0 or (imm12 // 4) >= 0x1000:
        raise ValueError(f"str imm12 out of range: {imm12}")
    return 0xB9000000 | ((imm12 // 4) << 10) | (rn << 5) | rt


def _movz_w(rd: int, imm16: int) -> int:
    return 0x52800000 | ((imm16 & 0xFFFF) << 5) | rd


def _movk_w(rd: int, imm16: int, lsl: int) -> int:
    if lsl not in (0, 16):
        raise ValueError(f"movk w-register shift must be 0 or 16, got {lsl}")
    return 0x72800000 | ((lsl // 16) << 21) | ((imm16 & 0xFFFF) << 5) | rd


def _cmp_w_reg(rn: int, rm: int) -> int:
    """``cmp Wn, Wm`` (``subs wzr, Wn, Wm``)."""
    return 0x6B00001F | (rm << 16) | (rn << 5)


def _orr_w_reg(rd: int, rn: int, rm: int) -> int:
    return 0x2A000000 | (rm << 16) | (rn << 5) | rd


def _imm19(delta: int, what: str) -> int:
    if delta % 4 != 0:
        raise ValueError(f"{what} delta not multiple of 4: {delta}")
    off = delta // 4
    if not (-0x40000 <= off < 0x40000):
        raise ValueError(f"{what} delta out of signed 19-bit range: {delta}")
    return off & 0x7FFFF


def _b_cond(cond: int, delta: int) -> int:
    """``b.cond pc+delta``."""
    return 0x54000000 | (_imm19(delta, "b.cond") << 5) | cond


def _cbnz_w(rt: int, delta: int) -> int:
    """``cbnz Wt, pc+delta``."""
    return 0x35000000 | (_imm19(delta, "cbnz") << 5) | rt


def _assemble_entry(site: HookSite, entry_va: int) -> bytes:
    """Assemble one 64-byte (16-instruction) lazy-init trampoline entry."""
    b = site.base_reg
    t0, t1, t2 = site.scratch_regs
    words = [
        _ldar_w(t0, b),                                       # +0x00 wT0 = [xB]
        _movz_w(t1, INIT_MAGIC & 0xFFFF),                     # +0x04
        _movk_w(t1, (INIT_MAGIC >> 16) & 0xFFFF, 16),         # +0x08 wT1 = 'ZAF2'
        _cmp_w_reg(t0, t1),                                   # +0x0C
        _b_cond(0, 0x28),                                     # +0x10 b.eq +0x38
        _ldr_w_imm(t0, b, 4),                                 # +0x14 wT0 = photo mask
        _ldr_w_imm(t2, b, 8),                                 # +0x18 wT2 = video mask
        _orr_w_reg(t0, t0, t2),                               # +0x1C wT0 = photo | video
        _cbnz_w(t0, 0x14),                                    # +0x20 cbnz wT0 -> +0x34
        _movz_w(t0, DEFAULT_PHOTO_MASK),                      # +0x24
        _str_w_imm(t0, b, 4),                                 # +0x28 [xB+4] = 0x5FF
        _movz_w(t0, DEFAULT_VIDEO_MASK),                      # +0x2C
        _str_w_imm(t0, b, 8),                                 # +0x30 [xB+8] = 0x6F1
        _stlr_w(t1, b),                                       # +0x34 [xB] = 'ZAF2'
        site.orig_word,                                       # +0x38 replay original instruction
        encode_arm64_branch(entry_va + 0x3C, site.return_va, link=False),  # +0x3C b hook+4
    ]
    out = b"".join(struct.pack("<I", w) for w in words)
    if len(out) != ENTRY_LEN:
        raise RuntimeError(f"spaf_defaults entry length {len(out)} != {ENTRY_LEN}")
    return out


def _va_to_off(profile: FirmwareProfile, va: int) -> int:
    return profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, va))


def _word_at_va(img: bytes | bytearray, profile: FirmwareProfile, va: int) -> int:
    off = _va_to_off(profile, va)
    if off < 0 or off + 4 > len(img):
        raise RuntimeError(f"spaf_defaults: VA {va:#x} (off {off:#x}) out of image bounds")
    return struct.unpack_from("<I", img, off)[0]


def _check_word(
    img: bytes | bytearray,
    profile: FirmwareProfile,
    va: int,
    want: int,
    what: str,
) -> None:
    got = _word_at_va(img, profile, va)
    if got != want:
        raise RuntimeError(
            f"spaf_defaults: {what} at {va:#x} mismatch: {got:08x} != {want:08x}"
        )


def _check_mask_literals(img: bytes | bytearray, profile: FirmwareProfile) -> None:
    for lit_va in (LITERAL_A_VA, LITERAL_B_VA):
        off = _va_to_off(profile, lit_va)
        if off < 0 or off + 8 > len(img):
            raise RuntimeError(f"spaf_defaults: literal pool {lit_va:#x} out of image bounds")
        val = struct.unpack_from("<Q", img, off)[0]
        if val != MASK_BASE_VA:
            raise RuntimeError(
                f"spaf_defaults: mask base literal at {lit_va:#x} is {val:#x}, "
                f"expected {MASK_BASE_VA:#x}"
            )


def _bits_or(img: bytes | bytearray, profile: FirmwareProfile, va: int, count: int) -> int:
    acc = 0
    for i in range(count):
        acc |= _word_at_va(img, profile, va + 4 * i)
    return acc


def build_spaf_defaults_spec(
    preview_image: bytes | bytearray,
    *,
    allocated_va: int,
    profile: FirmwareProfile,
    knowledge: KnowledgeBase | None = None,
    stock_image: bytes | None = None,
    base_image: bytes | None = None,
) -> SpafDefaultsSpec:
    """Validate all post-SPAF invariants and assemble the 192 B shim for ``allocated_va``.

    ``allocated_va`` MUST be supplied from a ``CodeAllocator`` allocation (no hardcoded fallback).
    """
    if allocated_va % 4 != 0:
        raise RuntimeError(f"spaf_defaults: allocated_va {allocated_va:#x} is not 4-byte aligned")

    # 1) Shim region must be strictly zero in stock, base, and post-SPAF preview images
    shim_off = _va_to_off(profile, allocated_va)
    named_images: list[tuple[str, bytes | bytearray]] = []
    if stock_image is not None:
        named_images.append(("stock", stock_image))
    if base_image is not None:
        named_images.append(("base", base_image))
    named_images.append(("preview", preview_image))

    for name, img in named_images:
        if shim_off < 0 or shim_off + SHIM_LEN > len(img):
            raise RuntimeError(
                f"spaf_defaults: shim region {allocated_va:#x} (+{SHIM_LEN:#x}) "
                f"out of bounds in {name}"
            )
        if any(img[shim_off : shim_off + SHIM_LEN]):
            raise RuntimeError(
                f"spaf_defaults: shim region not zero in {name} at {allocated_va:#x}"
            )

    # 2) Validate all 3 hook sites (FKB symbol consistency + hook preimage + base-load instruction)
    for site in HOOK_SITES:
        if knowledge is not None and site.symbol_id in knowledge.symbols:
            sym = knowledge.symbols.get(site.symbol_id)
            binding = sym.address_for(profile.profile_id)
            if binding is not None:
                bound_va = profile.to_main_va(binding.address)
                if bound_va != site.hook_va:
                    raise RuntimeError(
                        f"spaf_defaults: FKB symbol {site.symbol_id!r} VA {bound_va:#x} "
                        f"does not match expected hook VA {site.hook_va:#x}"
                    )
        _check_word(preview_image, profile, site.hook_va, site.orig_word, f"hook word ({site.tag})")
        _check_word(
            preview_image,
            profile,
            site.base_load_va,
            site.base_load_word,
            f"base load word ({site.tag})",
        )

    # 3) Validate both 64-bit literal pools point to MASK_BASE_VA
    _check_mask_literals(preview_image, profile)

    # 4) Validate photo & video bit tables bitwise OR to expected default-all-on masks
    photo_or = _bits_or(preview_image, profile, PHOTO_BITS_VA, PHOTO_BITS_COUNT)
    if photo_or != DEFAULT_PHOTO_MASK:
        raise RuntimeError(
            f"spaf_defaults: photo bit table OR is {photo_or:#x}, expected {DEFAULT_PHOTO_MASK:#x}"
        )
    video_or = _bits_or(preview_image, profile, VIDEO_BITS_VA, VIDEO_BITS_COUNT)
    if video_or != DEFAULT_VIDEO_MASK:
        raise RuntimeError(
            f"spaf_defaults: video bit table OR is {video_or:#x}, expected {DEFAULT_VIDEO_MASK:#x}"
        )

    # 5) Assemble all 3 entries dynamically anchored at allocated_va
    entries: list[bytes] = []
    hooks: list[tuple[HookSite, int, int]] = []
    for idx, site in enumerate(HOOK_SITES):
        entry_va = allocated_va + idx * ENTRY_LEN
        entries.append(_assemble_entry(site, entry_va))
        hook_word = encode_arm64_branch(site.hook_va, entry_va, link=False)
        hooks.append((site, entry_va, hook_word))

    shim = b"".join(entries)
    if len(shim) != SHIM_LEN:
        raise RuntimeError(f"spaf_defaults: assembled shim length {len(shim)} != {SHIM_LEN}")

    # 6) Assert zero RAM literal leakage in generated trampoline code
    if struct.pack("<I", MASK_BASE_VA & 0xFFFFFFFF) in shim or struct.pack("<Q", MASK_BASE_VA) in shim:
        raise RuntimeError("spaf_defaults: RAM literal leaked into generated shim bytes")

    return SpafDefaultsSpec(shim=shim, shim_va=allocated_va, hooks=tuple(hooks))


def _resolve_allocator(context: BuildContext, code_allocator: CodeAllocator | None) -> CodeAllocator:
    if code_allocator is not None:
        return code_allocator
    opt_alloc = context.options.get("code_allocator")
    if isinstance(opt_alloc, CodeAllocator):
        return opt_alloc
    policy_path = context.repo_root / "policies" / "resource-allocation.yaml"
    policy = AllocationPolicy.from_yaml_file(policy_path) if policy_path.is_file() else None
    return CodeAllocator(context.knowledge, OccupancyMap(), policy=policy)


def _obtain_allocation(
    allocator: CodeAllocator,
    *,
    preview_bytes: bytes,
) -> Allocation:
    if allocator.occupancy.has(POLICY_SLOT):
        alloc = allocator.occupancy.get(POLICY_SLOT)
        if alloc.va is None:
            raise RuntimeError(f"spaf_defaults allocation {POLICY_SLOT!r} has no MAIN_VA")
        if alloc.size < SHIM_LEN:
            raise RuntimeError(
                f"spaf_defaults allocation {POLICY_SLOT!r} size {alloc.size} < {SHIM_LEN}"
            )
        return alloc
    return allocator.allocate(
        resource_id=POLICY_SLOT,
        owner_feature=FEATURE_ID,
        modification_id=f"{FEATURE_ID}.shim",
        size=SHIM_LEN,
        alignment=ALIGNMENT,
        kind=ResourceKind.HOOK_TRAMPOLINE,
        branch_reach_from_vas=tuple(s.hook_va for s in HOOK_SITES),
        image=preview_bytes,
        require_zero=True,
    )


def _hook_target_spec(context: BuildContext, site: HookSite) -> TargetSpec:
    if site.symbol_id in context.knowledge.symbols:
        sym = context.knowledge.symbols.get(site.symbol_id)
        if sym.address_for(context.profile.profile_id) is not None:
            return TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id=site.symbol_id,
                size=4,
                expected_profile=context.profile.profile_id,
            )
    return TargetSpec.from_main_va(
        site.hook_va,
        4,
        symbol_id=site.symbol_id,
        expected_profile=context.profile.profile_id,
    )


def generate(
    context: BuildContext,
    *,
    preview_image: bytes | bytearray | None = None,
    code_allocator: CodeAllocator | None = None,
    spaf_af_span_mod_id: str | None = None,
) -> list[Modification]:
    """Generate ``MODFUSION_NATIVE`` modifications for ``native.spaf_defaults``.

    - Online mode (post-SPAF ``preview_image`` available): allocates 192 B via ``CodeAllocator``,
      validates all preimages/literals/bit tables, and emits 1 ``CodeInjection`` + 3
      ``InstructionPatch`` modifications (all ``executable=True``).
    - Offline/planning mode (``image is None``): emits 4 ``executable=False`` symbolic
      placeholder modifications (NEVER executable NOPs).
    """
    revision = resolve_modfusion_revision(context.repo_root)
    prov = Provenance(
        source_project="z8-modfusion",
        source_type=ModificationSourceType.MODFUSION_NATIVE,
        source_revision=revision,
        source_repository="https://github.com/GoldJohnKing/z8-modfusion",
        license="AGPL-3.0-only",
        analysis_references=(
            "docs/superpowers/specs/2026-12-18-modfusion-next-design.md",
            "policies/resource-allocation.yaml",
        ),
        evidence_ids=("ev.r32.symbols.static", "ev.r32.device.historical_0xF9CAEA98"),
        notes="ModFusion native lazy-init trampolines enabling all photo (0x5FF) & video (0x6F1) SPAF masks",
    )

    af_span_dep = (
        spaf_af_span_mod_id
        or str(context.options.get("spaf_af_span_mod_id") or "")
        or DEFAULT_SPAF_AF_SPAN_DEP
    )

    # Resolve inspection image (explicit preview > context option > base_image unless offline forced)
    offline_forced = bool(context.options.get("offline", False))
    eff_preview: bytes | bytearray | None
    if offline_forced and preview_image is None:
        eff_preview = None
    elif preview_image is not None:
        eff_preview = preview_image
    elif context.options.get("preview_image") is not None:
        eff_preview = context.options["preview_image"]
    else:
        eff_preview = context.base_image

    shim_mod_id = f"{FEATURE_ID}.shim"
    resource_req = (
        {
            "resource_id": POLICY_SLOT,
            "policy_slot": POLICY_SLOT,
            "kind": ResourceKind.HOOK_TRAMPOLINE.value,
            "size": SHIM_LEN,
            "alignment": ALIGNMENT,
            "executable": True,
        },
    )
    hook_vas = tuple(s.hook_va for s in HOOK_SITES)

    # ---- Offline / symbolic planning mode (NEVER emits executable NOPs) ----
    if eff_preview is None:
        mods: list[Modification] = [
            Modification(
                modification_id=shim_mod_id,
                feature_id=FEATURE_ID,
                source_type=ModificationSourceType.MODFUSION_NATIVE,
                capability_ids=(FEATURE_ID,),
                executable=False,
                target=TargetSpec(
                    method=LocatorMethod.EXACT_ADDRESS.value,
                    address=None,
                    size=SHIM_LEN,
                    expected_profile=context.profile.profile_id,
                    resource_region_id="main.zero.region.01",
                ),
                operation=CodeInjection(
                    resource_id=POLICY_SLOT,
                    code_hex="",
                    alignment=ALIGNMENT,
                    executable=False,
                    require_zero_preimage=True,
                    preferred_va=None,
                    branch_reach_from_vas=hook_vas,
                ),
                resource_requests=resource_req,
                dependencies=(af_span_dep,),
                constraints=("capability:aarch64", "capability:boot-copy-extended-40c00000"),
                compatibility_requirements=("capability:boot-copy-extended-40c00000",),
                provenance=prov,
                verification=(
                    "spaf-defaults-disassembly-valid",
                    "spaf-defaults-zero-ram-literals",
                    "spaf-defaults-unicorn-6-scenarios",
                ),
                priority=400,
                tag="spaf-defaults-shim:symbolic",
            )
        ]
        for site in HOOK_SITES:
            orig_hex = struct.pack("<I", site.orig_word).hex()
            mods.append(
                Modification(
                    modification_id=f"{FEATURE_ID}.hook.{site.mod_suffix}",
                    feature_id=FEATURE_ID,
                    source_type=ModificationSourceType.MODFUSION_NATIVE,
                    capability_ids=(FEATURE_ID,),
                    executable=False,
                    target=_hook_target_spec(context, site),
                    operation=Hook(
                        hook_id=site.symbol_id,
                        mode="PRE",
                        handler_name=site.tag,
                        priority=410,
                        target_symbol=site.symbol_id,
                        trampoline_resource_id=None,
                        trampoline_code_hex="",
                        trampoline_va=None,
                        old_instruction_hex=orig_hex,
                        new_instruction_hex="",
                    ),
                    dependencies=(af_span_dep, shim_mod_id),
                    constraints=("capability:aarch64", "capability:boot-copy-extended-40c00000"),
                    conflict_policy="CHAIN",
                    provenance=prov,
                    verification=("spaf-defaults-unicorn-6-scenarios",),
                    priority=410,
                    tag=f"{site.tag}:symbolic",
                )
            )
        return mods

    # ---- Online generation mode: allocate dynamically via CodeAllocator ----
    preview_bytes = bytes(eff_preview)
    allocator = _resolve_allocator(context, code_allocator)
    alloc = _obtain_allocation(allocator, preview_bytes=preview_bytes)
    assert alloc.va is not None
    allocated_va = alloc.va

    # Pass base_image separately only when distinct from preview_image
    base_for_check = (
        context.base_image
        if context.base_image is not None and context.base_image is not eff_preview
        else None
    )
    spec = build_spaf_defaults_spec(
        preview_bytes,
        allocated_va=allocated_va,
        profile=context.profile,
        knowledge=context.knowledge,
        stock_image=context.stock_image,
        base_image=base_for_check,
    )

    shim_mod = Modification(
        modification_id=shim_mod_id,
        feature_id=FEATURE_ID,
        source_type=ModificationSourceType.MODFUSION_NATIVE,
        capability_ids=(FEATURE_ID,),
        executable=True,
        target=TargetSpec.from_main_va(
            spec.shim_va,
            SHIM_LEN,
            expected_preimage_hex="00" * SHIM_LEN,
            expected_profile=context.profile.profile_id,
        ),
        operation=CodeInjection(
            resource_id=POLICY_SLOT,
            code_hex=spec.shim.hex(),
            alignment=ALIGNMENT,
            executable=True,
            require_zero_preimage=True,
            preferred_va=spec.shim_va,
            branch_reach_from_vas=hook_vas,
        ),
        preconditions=(
            f"zero_region:{spec.shim_va:#x}+{SHIM_LEN:#x}",
            f"literal:{LITERAL_A_VA:#x}=={MASK_BASE_VA:#x}",
            f"literal:{LITERAL_B_VA:#x}=={MASK_BASE_VA:#x}",
            f"photo_bits_or=={DEFAULT_PHOTO_MASK:#x}",
            f"video_bits_or=={DEFAULT_VIDEO_MASK:#x}",
        ),
        postconditions=(
            f"shim_written:{spec.shim_va:#x}+{SHIM_LEN:#x}",
            "zero_ram_literals_in_shim",
        ),
        resource_requests=resource_req,
        dependencies=(af_span_dep,),
        constraints=("capability:aarch64", "capability:boot-copy-extended-40c00000"),
        compatibility_requirements=("capability:boot-copy-extended-40c00000",),
        provenance=prov,
        verification=(
            "spaf-defaults-disassembly-valid",
            "spaf-defaults-zero-ram-literals",
            "spaf-defaults-unicorn-6-scenarios",
        ),
        priority=400,
        tag="spaf-defaults-shim",
    )

    hook_mods: list[Modification] = []
    for site, entry_va, hook_word in spec.hooks:
        orig_hex = struct.pack("<I", site.orig_word).hex()
        new_hex = struct.pack("<I", hook_word).hex()
        hook_mods.append(
            Modification(
                modification_id=f"{FEATURE_ID}.hook.{site.mod_suffix}",
                feature_id=FEATURE_ID,
                source_type=ModificationSourceType.MODFUSION_NATIVE,
                capability_ids=(FEATURE_ID,),
                executable=True,
                target=_hook_target_spec(context, site),
                operation=InstructionPatch(
                    old_hex=orig_hex,
                    new_hex=new_hex,
                    architecture="aarch64",
                    old_asm=site.orig_asm,
                    new_asm=f"b {entry_va:#x}",
                ),
                preconditions=(
                    f"preimage:{site.hook_va:#x}=={orig_hex}",
                    f"base_load:{site.base_load_va:#x}=={site.base_load_word:08x}",
                ),
                postconditions=(f"branch:{site.hook_va:#x}->{entry_va:#x}",),
                dependencies=(af_span_dep, shim_mod_id),
                constraints=("capability:aarch64", "capability:boot-copy-extended-40c00000"),
                conflict_policy="CHAIN",
                provenance=prov,
                verification=(
                    "spaf-defaults-disassembly-valid",
                    "spaf-defaults-unicorn-6-scenarios",
                ),
                priority=410,
                tag=site.tag,
            )
        )

    return [shim_mod, *hook_mods]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="native.spaf_defaults.unicorn_6_scenarios",
            feature_id=FEATURE_ID,
            level=ValidationLevel.V2,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r32",),
            fixture_type="emulator",
            scope_tags=("trampoline", "spaf", "unicorn"),
            assertions=(
                "disassembly-3x64b-valid",
                "zero-ram-literals-in-shim",
                "unicorn-6-scenarios-and-register-preservation",
            ),
        )
    ]
