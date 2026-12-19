"""Integration Composer: Live Photo audio guard for Card-WAV ``m2_api``.

Self-contained ModFusion Next integration composer (ZERO imports from ``src/z8aio/``).

During Fenestra Live Photo capture, Fenestra's ``live_shutter_dispatch`` expects the
stock shutter callback; Card-WAV's ``m2_api`` otherwise replaces the callback slot
and collides with Live Photo audio recording. This composer:

1. Resolves ``fenestra.live.runtime``, ``fenestra.live.wanted``, and
   ``hook.cardwav.liveguard`` from ``ctx.knowledge.symbols``.
2. Validates Fenestra ``runtime()`` prologue/epilogue and ``wanted()`` entry
   ``cbz x0 -> ret`` plus a Capstone basic-block-safe scan confirming ``wanted()``
   loads photo-mode address ``0xA03BD062C`` (clearing tracked registers across
   unconditional terminators, calls, and register clobbers).
3. Validates Card-WAV ``m2_api`` context around the hook site (``-8`` selected load
   ``0xB9455E68``, ``-4`` ``cbz -> 0x44F6C654``, hook word ``0xB85F4268``, and the
   5-word return-0 epilogue at ``0x44F6C654``).
4. Allocates a 36 B executable trampoline exclusively through ``ctx.code_allocator``
   using policy slot ``integration.liveguard`` (alignment ``0x1000``; never hardcoded).
5. Verifies the allocated trampoline region is all zero in ``stock_main``,
   ``base_main``, and ``working_preview``.
6. Synthesizes the 9-instruction 36 B guard trampoline and hook ``b allocated_va``.
7. Emits 2 ``INTEGRATION_DERIVED`` ``Modification``s:
   - ``CodeInjection`` (36 B at ``allocated_va``, zero preimage)
   - ``InstructionPatch`` at ``hook.cardwav.liveguard`` (``old_hex="68425fb8"``,
     explicit DAG dependency on Card-WAV ``appended-unit``).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.core.ids import sha256_bytes
from framework.engine.linker import encode_arm64_branch, verify_arm64_code
from framework.integration.base import (
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.knowledge.profile import FirmwareProfile
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    CodeInjection,
    InstructionPatch,
    ResourceAppend,
)
from framework.resources.registry import Allocation, ResourceConflictError, ResourceKind

INTEGRATION_ID = "liveguard"
FEATURE_ID = "integration.liveguard"
POLICY_SLOT = "integration.liveguard"
ALIGNMENT = 0x1000
SHIM_LEN = 0x24  # 9 AArch64 instructions (36 B)

RUNTIME_SYMBOL = "fenestra.live.runtime"
WANTED_SYMBOL = "fenestra.live.wanted"
HOOK_SYMBOL = "hook.cardwav.liveguard"

PATCH_ORIG = 0xB85F4268  # ldur w8, [x19, #-0xc] (little-endian hex: "68425fb8")
RETURN0_VA = 0x44F6C654  # mov w0, wzr + m2_api epilogue
PHOTO_MODE_VA = 0xA03BD062C  # Photo/Video mode flag (0 = photo)
SELECTED_LOAD = 0xB9455E68  # ldr w8, [x19, #0x55c] (state + 0x5C4 = selected)
RETURN0_WORDS: tuple[int, ...] = (
    0x2A1F03E0,  # mov w0, wzr
    0xA9424FF4,  # ldp x20, x19, [sp, #0x20]
    0xA94157F6,  # ldp x22, x21, [sp, #0x10]
    0xA8C37BFD,  # ldp x29, x30, [sp], #0x30
    0xD65F03C0,  # ret
)
RUNTIME_HEAD = 0xA9BF7BFD  # stp x29, x30, [sp, #-0x10]!
RUNTIME_TAIL_OFFSET = 0x3C
RUNTIME_TAIL: tuple[int, int] = (
    0xA8C17BFD,  # ldp x29, x30, [sp], #0x10
    0xD65F03C0,  # ret
)
WANTED_MAX_SPAN = 0x200

DEFAULT_CARDWAV_UNIT_DEP = "card_wav.appended.unit"
REQUIRED_CAPABILITY = "boot-copy-extended-40c00000"

_UNCONDITIONAL_TERMINATORS = frozenset(
    {
        "b",
        "br",
        "ret",
        "eret",
        "retaa",
        "retab",
        "drps",
        "svc",
        "hvc",
        "smc",
        "brk",
        "udf",
    }
)


@dataclass(frozen=True)
class LiveguardSpec:
    """Validated Live Photo guard trampoline and m2_api hook."""

    shim: bytes
    shim_va: int
    hook_word: int
    hook_va: int
    runtime_va: int
    wanted_va: int
    return0_va: int


def _va_to_off(profile: FirmwareProfile, va: int) -> int:
    return profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, va))


def _read_slice(
    img: bytes | bytearray,
    profile: FirmwareProfile,
    va: int,
    size: int,
    label: str,
) -> bytes:
    off = _va_to_off(profile, va)
    if off < 0 or off + size > len(img):
        raise IntegrationError(
            f"liveguard: {label} range [{va:#x}, {va + size:#x}) "
            f"(file [{off:#x}, {off + size:#x})) out of bounds ({len(img):#x})"
        )
    return bytes(img[off : off + size])


def _word_at_va(img: bytes | bytearray, profile: FirmwareProfile, va: int, label: str) -> int:
    return struct.unpack("<I", _read_slice(img, profile, va, 4, label))[0]


def _cbz_target(word: int, pc: int) -> int | None:
    """Decode target VA of ``cbz Wt/Xt, label``, or ``None`` if not a valid ``cbz``."""
    if (word >> 24) not in (0x34, 0xB4) or (word & 31) == 31:
        return None
    imm = (word >> 5) & 0x7FFFF
    if imm & 0x40000:
        imm -= 0x80000
    return pc + imm * 4


def _reg_index(name: str) -> int | None:
    if name in ("fp", "x29", "w29"):
        return 29
    if name in ("lr", "x30", "w30"):
        return 30
    if len(name) >= 2 and name[0] in ("x", "w") and name[1:].isdigit():
        idx = int(name[1:])
        if 0 <= idx <= 30:
            return idx
    return None


def _has_const_load(
    img: bytes | bytearray,
    start_va: int,
    end_va: int,
    target: int,
    *,
    va_base: int = 0x40160000,
) -> bool:
    """Scan ``[start_va, end_va)`` for a 64-bit ``movz``/``movk`` sequence loading ``target``.

    Basic-block-safe: clears all tracked registers on undecodable words or unconditional
    control-flow/exception terminators (``b``, ``br``, ``ret``, ``eret``, ``retaa``,
    ``retab``, ``drps``, ``svc``, ``hvc``, ``smc``, ``brk``, ``udf``), clears caller-saved
    registers across ``bl``/``blr``, and invalidates any register written by other instructions.
    """
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    regs: dict[int, int] = {}

    for va in range(start_va, end_va, 4):
        off = va - va_base
        if off < 0 or off + 4 > len(img):
            regs.clear()
            continue
        w = struct.unpack_from("<I", img, off)[0]
        op = w & 0xFF800000
        if op in (0xD2800000, 0xF2800000):
            rd = w & 31
            if rd == 31:
                continue
            shift = ((w >> 21) & 3) * 16
            imm = (w >> 5) & 0xFFFF
            if op == 0xD2800000:  # movz Xd, #imm16, lsl #shift
                regs[rd] = imm << shift
            elif rd in regs:  # movk Xd, #imm16, lsl #shift
                regs[rd] = (regs[rd] & ~(0xFFFF << shift)) | (imm << shift)
            else:
                continue
            if regs[rd] == target:
                return True
            continue

        ins = next(md.disasm(struct.pack("<I", w), va), None)
        if ins is None:
            regs.clear()
            continue
        if ins.mnemonic in _UNCONDITIONAL_TERMINATORS:
            regs.clear()
            continue
        if ins.mnemonic in ("bl", "blr"):
            for r in (*range(19), 30):
                regs.pop(r, None)
            continue
        if ins.mnemonic in ("cmp", "cmn", "tst"):
            continue
        _, regs_write = ins.regs_access()
        for r in regs_write:
            rd = _reg_index(ins.reg_name(r))
            if rd is not None:
                regs.pop(rd, None)
    return False


def _str_x0_pre16() -> int:
    """``str x0, [sp, #-0x10]!`` (pre-indexed, bits [11:10] = 11)."""
    return 0xF8000000 | (((-0x10) & 0x1FF) << 12) | (3 << 10) | (31 << 5) | 0


def _ldr_x0_post16() -> int:
    """``ldr x0, [sp], #0x10`` (post-indexed, bits [11:10] = 01)."""
    return 0xF8400000 | (0x10 << 12) | (1 << 10) | (31 << 5) | 0


def _cbz(wreg: int, delta: int) -> int:
    """``cbz Wt, pc+delta`` (32-bit form, opcode byte 0x34)."""
    if not (0 <= wreg <= 31):
        raise ValueError(f"cbz register out of range: {wreg}")
    if delta % 4 != 0:
        raise ValueError(f"cbz delta not multiple of 4: {delta}")
    off = delta // 4
    if not (-0x40000 <= off < 0x40000):
        raise ValueError(f"cbz delta out of signed 19-bit range: {delta}")
    return 0x34000000 | ((off & 0x7FFFF) << 5) | wreg


def _validate_preimages(
    base_main: bytes,
    working_preview: bytes | bytearray,
    *,
    profile: FirmwareProfile,
    runtime_va: int,
    wanted_va: int,
    hook_va: int,
) -> None:
    """Validate Fenestra ``runtime()``/``wanted()`` and Card-WAV ``m2_api`` invariants."""
    va_base = profile.main_va_base()

    # 1) Fenestra runtime(): prologue at +0x00 and epilogue at +0x3C
    if _word_at_va(base_main, profile, runtime_va, "runtime head") != RUNTIME_HEAD:
        raise IntegrationError(f"liveguard: fenestra runtime() head changed at {runtime_va:#x}")
    tail_va = runtime_va + RUNTIME_TAIL_OFFSET
    got_tail = (
        _word_at_va(base_main, profile, tail_va, "runtime tail[0]"),
        _word_at_va(base_main, profile, tail_va + 4, "runtime tail[1]"),
    )
    if got_tail != RUNTIME_TAIL:
        raise IntegrationError(
            f"liveguard: fenestra runtime() tail changed at {tail_va:#x}: "
            f"{[hex(w) for w in got_tail]}"
        )

    # 2) Fenestra wanted(): `cbz x0, <ret>` at entry, `ret` at target, loads PHOTO_MODE_VA
    w0 = _word_at_va(base_main, profile, wanted_va, "wanted head")
    wt = _cbz_target(w0, wanted_va)
    if (
        wt is None
        or (w0 >> 24) != 0xB4
        or (w0 & 31) != 0
        or wt <= wanted_va
        or wt - wanted_va > WANTED_MAX_SPAN
        or _va_to_off(profile, wt) + 4 > len(base_main)
        or _word_at_va(base_main, profile, wt, "wanted ret") != 0xD65F03C0
    ):
        raise IntegrationError(f"liveguard: fenestra wanted() head changed at {wanted_va:#x}")
    if not _has_const_load(base_main, wanted_va, wt, PHOTO_MODE_VA, va_base=va_base):
        raise IntegrationError(
            f"liveguard: fenestra wanted() missing photo-mode ({PHOTO_MODE_VA:#x}) load in "
            f"[{wanted_va:#x}, {wt:#x})"
        )

    # 3) Card-WAV m2_api patch site context and 5-word RETURN0_VA epilogue
    sel_word = _word_at_va(working_preview, profile, hook_va - 8, "m2_api selected load")
    if sel_word != SELECTED_LOAD:
        raise IntegrationError(
            f"liveguard: card-wav m2_api selected load mismatch at {hook_va - 8:#x}: "
            f"{sel_word:#010x} != {SELECTED_LOAD:#010x}"
        )
    cbz_word = _word_at_va(working_preview, profile, hook_va - 4, "m2_api selected cbz")
    if _cbz_target(cbz_word, hook_va - 4) != RETURN0_VA:
        raise IntegrationError(
            f"liveguard: card-wav m2_api selected zero-branch mismatch at {hook_va - 4:#x}"
        )
    site_word = _word_at_va(working_preview, profile, hook_va, "m2_api patch site")
    if site_word != PATCH_ORIG:
        raise IntegrationError(
            f"liveguard: card-wav m2_api patch site word {site_word:#010x} != {PATCH_ORIG:#010x} "
            f"at {hook_va:#x}"
        )
    ret_words = tuple(
        _word_at_va(working_preview, profile, RETURN0_VA + 4 * i, f"return0[{i}]")
        for i in range(len(RETURN0_WORDS))
    )
    if ret_words != RETURN0_WORDS:
        raise IntegrationError(
            f"liveguard: card-wav m2_api return-0 exit changed at {RETURN0_VA:#x}: "
            f"{[hex(w) for w in ret_words]}"
        )


def derive_liveguard_spec(
    base_main: bytes,
    working_preview: bytes | bytearray,
    stock_main: bytes,
    *,
    allocated_va: int,
    profile: FirmwareProfile,
    runtime_va: int,
    wanted_va: int,
    hook_va: int,
) -> LiveguardSpec:
    """Validate all liveguard invariants and synthesize the 36 B guard trampoline.

    ``allocated_va`` MUST come from ``CodeAllocator`` (no hardcoded fallback).
    """
    if allocated_va % 4 != 0:
        raise IntegrationError(f"liveguard: allocated_va {allocated_va:#x} is not 4-byte aligned")

    # 1) Allocated trampoline region must be all zero in stock, base, and working_preview
    for img_name, img in (
        ("stock", stock_main),
        ("base", base_main),
        ("working_preview", working_preview),
    ):
        region = _read_slice(img, profile, allocated_va, SHIM_LEN, f"{img_name} shim slot")
        if any(region):
            raise IntegrationError(
                f"liveguard: shim region not zero in {img_name} at {allocated_va:#x}"
            )

    # 2) Validate runtime(), wanted(), and m2_api preimages
    _validate_preimages(
        base_main,
        working_preview,
        profile=profile,
        runtime_va=runtime_va,
        wanted_va=wanted_va,
        hook_va=hook_va,
    )

    # 3) Synthesize exact 9-instruction 36 B shim at allocated_va
    try:
        shim_words = (
            _str_x0_pre16(),  # +0x00 str x0, [sp, #-0x10]!
            encode_arm64_branch(allocated_va + 0x04, runtime_va, link=True),  # +0x04 bl runtime
            encode_arm64_branch(allocated_va + 0x08, wanted_va, link=True),  # +0x08 bl wanted
            _cbz(0, 0x0C),  # +0x0C cbz w0, +0x18
            _ldr_x0_post16(),  # +0x10 ldr x0, [sp], #0x10
            encode_arm64_branch(allocated_va + 0x14, RETURN0_VA, link=False),  # +0x14 b RETURN0_VA
            _ldr_x0_post16(),  # +0x18 ldr x0, [sp], #0x10
            PATCH_ORIG,  # +0x1C ldur w8, [x19, #-0xc]
            encode_arm64_branch(allocated_va + 0x20, hook_va + 4, link=False),  # +0x20 b hook+4
        )
        hook_word = encode_arm64_branch(hook_va, allocated_va, link=False)
    except ValueError as exc:
        raise IntegrationError(f"liveguard: instruction encoding failed: {exc}") from exc

    shim = b"".join(struct.pack("<I", w) for w in shim_words)
    if len(shim) != SHIM_LEN:
        raise IntegrationError(f"liveguard: shim length {len(shim)} != {SHIM_LEN}")

    try:
        decoded = verify_arm64_code(shim, allocated_va)
    except ValueError as exc:
        raise IntegrationError(f"liveguard: synthesized shim invalid: {exc}") from exc
    if len(decoded) != 9:
        raise IntegrationError(f"liveguard: synthesized shim decoded {len(decoded)} insns != 9")

    return LiveguardSpec(
        shim=shim,
        shim_va=allocated_va,
        hook_word=hook_word,
        hook_va=hook_va,
        runtime_va=runtime_va,
        wanted_va=wanted_va,
        return0_va=RETURN0_VA,
    )


def _resolve_verified_va(ctx: IntegrationContext, symbol_id: str) -> int:
    try:
        sym = ctx.knowledge.symbols.get(symbol_id)
        binding = sym.require_verified_address(ctx.profile.profile_id)
    except (KeyError, ValueError) as exc:
        raise IntegrationError(
            f"liveguard: failed to resolve verified FKB symbol {symbol_id!r}: {exc}"
        ) from exc
    return ctx.profile.to_main_va(binding.address)


def _find_cardwav_unit_mod_id(ctx: IntegrationContext, hook_va: int) -> str:
    """Locate Card-WAV's ``appended-unit`` modification ID for explicit DAG dependency."""
    hook_off = _va_to_off(ctx.profile, hook_va)
    candidates: list[Modification] = []
    if ctx.registry is not None:
        candidates.extend(ctx.registry.active_modifications())
    for adapter_id in sorted(ctx.adapter_outputs):
        candidates.extend(ctx.adapter_outputs[adapter_id].modifications)

    for mod in sorted(candidates, key=lambda m: m.modification_id):
        if (
            mod.feature_id != "card_wav.custom_shutter_sound"
            and not mod.modification_id.startswith("card_wav.")
        ):
            continue
        if mod.tag == "appended-unit":
            return mod.modification_id
        if isinstance(mod.operation, ResourceAppend) and mod.operation.region_name == "appended-unit":
            return mod.modification_id
        if mod.resolved_target is not None and mod.resolved_target.size > 0:
            lo = ctx.profile.to_file_offset(
                Address(mod.resolved_target.address_space, mod.resolved_target.offset)
            )
            if lo <= hook_off and hook_off + 4 <= lo + mod.resolved_target.size:
                return mod.modification_id

    shared_id = ctx.shared_state.get("cardwav_appended_unit_mod_id")
    if isinstance(shared_id, str) and shared_id:
        return shared_id
    return DEFAULT_CARDWAV_UNIT_DEP


def _obtain_allocation(
    ctx: IntegrationContext,
    *,
    feature_id: str,
    shim_mod_id: str,
    reach_vas: tuple[int, ...],
    preview_bytes: bytes,
) -> Allocation:
    allocator = ctx.code_allocator
    if allocator is None:
        raise IntegrationError("liveguard requires ctx.code_allocator")
    if allocator.occupancy.has(POLICY_SLOT):
        alloc = allocator.occupancy.get(POLICY_SLOT)
        if alloc.va is None:
            raise IntegrationError(f"liveguard: allocation {POLICY_SLOT!r} lacks MAIN_VA")
        if alloc.size < SHIM_LEN:
            raise IntegrationError(
                f"liveguard: allocation {POLICY_SLOT!r} size {alloc.size} < {SHIM_LEN}"
            )
        if alloc.va % ALIGNMENT != 0:
            raise IntegrationError(
                f"liveguard: allocation {POLICY_SLOT!r} VA {alloc.va:#x} "
                f"not aligned to {ALIGNMENT:#x}"
            )
        return alloc
    try:
        return allocator.allocate(
            resource_id=POLICY_SLOT,
            owner_feature=feature_id,
            modification_id=shim_mod_id,
            size=SHIM_LEN,
            alignment=ALIGNMENT,
            kind=ResourceKind.HOOK_TRAMPOLINE,
            branch_reach_from_vas=reach_vas,
            image=preview_bytes,
            require_zero=True,
        )
    except ResourceConflictError as exc:
        raise IntegrationError(
            f"liveguard: CodeAllocator failed for {POLICY_SLOT!r}: {exc}"
        ) from exc


@dataclass
class LiveguardComposer:
    """IntegrationComposer yielding Card-WAV shutter audio while Fenestra Live Photo is active."""

    spec: IntegrationSpec

    def is_applicable(self, ctx: IntegrationContext) -> bool:
        return (
            "fenestra.pure_el1" in ctx.enabled_features
            and "card_wav.custom_shutter_sound" in ctx.enabled_features
            and ctx.profile.has_capability(REQUIRED_CAPABILITY)
        )

    def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
        if ctx.stock_main is None:
            raise IntegrationError("liveguard requires ctx.stock_main")
        if ctx.base_main is None:
            raise IntegrationError("liveguard requires ctx.base_main")
        preview = ctx.ensure_working_preview()

        runtime_va = _resolve_verified_va(ctx, RUNTIME_SYMBOL)
        wanted_va = _resolve_verified_va(ctx, WANTED_SYMBOL)
        hook_va = _resolve_verified_va(ctx, HOOK_SYMBOL)

        # Validate preimages BEFORE allocating a CodeAllocator slot
        _validate_preimages(
            ctx.base_main,
            preview,
            profile=ctx.profile,
            runtime_va=runtime_va,
            wanted_va=wanted_va,
            hook_va=hook_va,
        )

        feature_id = self.spec.capability_id or FEATURE_ID
        shim_mod_id = f"{feature_id}.shim"
        hook_mod_id = f"{feature_id}.hook"
        reach_vas = (hook_va, runtime_va, wanted_va, RETURN0_VA)

        alloc = _obtain_allocation(
            ctx,
            feature_id=feature_id,
            shim_mod_id=shim_mod_id,
            reach_vas=reach_vas,
            preview_bytes=bytes(preview),
        )
        assert alloc.va is not None
        allocated_va = alloc.va

        lg_spec = derive_liveguard_spec(
            ctx.base_main,
            preview,
            ctx.stock_main,
            allocated_va=allocated_va,
            profile=ctx.profile,
            runtime_va=runtime_va,
            wanted_va=wanted_va,
            hook_va=hook_va,
        )

        unit_dep = _find_cardwav_unit_mod_id(ctx, hook_va)
        revision = resolve_modfusion_revision(ctx.repo_root)
        prov = Provenance(
            source_project="z8-modfusion",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            source_revision=revision,
            license="AGPL-3.0-only",
            analysis_references=self.spec.evidence_refs,
            evidence_ids=("ev.r32.symbols.static", "ev.r32.device.historical_0xF9CAEA98"),
            notes=(
                f"Live Photo shutter audio guard: hook {hook_va:#x} -> trampoline {allocated_va:#x} "
                f"(runtime={runtime_va:#x}, wanted={wanted_va:#x}, yield={RETURN0_VA:#x})"
            ),
        )

        shim_off = _va_to_off(ctx.profile, allocated_va)
        hook_off = _va_to_off(ctx.profile, hook_va)
        zero_preimage = b"\x00" * SHIM_LEN
        old_hook_bytes = struct.pack("<I", PATCH_ORIG)
        new_hook_bytes = struct.pack("<I", lg_spec.hook_word)

        shim_mod = Modification(
            modification_id=shim_mod_id,
            feature_id=feature_id,
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            capability_ids=(feature_id,),
            executable=True,
            target=TargetSpec.from_main_va(
                allocated_va,
                SHIM_LEN,
                expected_preimage_hex=zero_preimage.hex(),
                symbol_id=POLICY_SLOT,
            ),
            operation=CodeInjection(
                resource_id=POLICY_SLOT,
                code_hex=lg_spec.shim.hex(),
                alignment=ALIGNMENT,
                executable=True,
                require_zero_preimage=True,
                preferred_va=allocated_va,
                branch_reach_from_vas=reach_vas,
            ),
            preconditions=(
                f"zero_region:{allocated_va:#x}+{SHIM_LEN:#x}",
                f"fenestra_runtime:{runtime_va:#x}",
                f"fenestra_wanted:{wanted_va:#x}",
            ),
            postconditions=(f"liveguard_shim_written:{allocated_va:#x}+{SHIM_LEN:#x}",),
            resource_requests=(
                {
                    "resource_id": POLICY_SLOT,
                    "policy_slot": POLICY_SLOT,
                    "kind": ResourceKind.HOOK_TRAMPOLINE.value,
                    "size": SHIM_LEN,
                    "alignment": ALIGNMENT,
                    "executable": True,
                },
            ),
            compatibility_requirements=(f"capability:{REQUIRED_CAPABILITY}",),
            evidence=self.spec.evidence_refs,
            dependencies=(),
            constraints=("capability:aarch64", f"capability:{REQUIRED_CAPABILITY}"),
            provenance=prov,
            verification=self.spec.validation_requirements,
            priority=320,
            tag="liveguard-shim",
            resolved_target=ResolvedTarget(
                symbol_id=POLICY_SLOT,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=shim_off,
                size=SHIM_LEN,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                evidence_ids=prov.evidence_ids,
                preimage_sha256=sha256_bytes(zero_preimage),
                profile_id=ctx.profile.profile_id,
            ),
        )

        hook_mod = Modification(
            modification_id=hook_mod_id,
            feature_id=feature_id,
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            capability_ids=(feature_id,),
            executable=True,
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id=HOOK_SYMBOL,
                size=4,
                allow_append=True,
            ),
            operation=InstructionPatch(
                old_hex=old_hook_bytes.hex(),
                new_hex=new_hook_bytes.hex(),
                architecture="aarch64",
                old_asm="ldur w8, [x19, #-0xc]",
                new_asm=f"b {allocated_va:#x}",
            ),
            preconditions=(
                f"post_placement_preimage:{hook_va:#x}=={old_hook_bytes.hex()}",
                f"return0_epilogue:{RETURN0_VA:#x}",
            ),
            postconditions=(f"branch:{hook_va:#x}->{allocated_va:#x}",),
            compatibility_requirements=(f"capability:{REQUIRED_CAPABILITY}",),
            evidence=self.spec.evidence_refs,
            dependencies=(unit_dep, shim_mod_id),
            constraints=("capability:aarch64", f"capability:{REQUIRED_CAPABILITY}"),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=self.spec.validation_requirements,
            priority=330,
            tag="liveguard-hook",
            resolved_target=ResolvedTarget(
                symbol_id=HOOK_SYMBOL,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=hook_off,
                size=4,
                locator_method=LocatorMethod.SEMANTIC_SYMBOL.value,
                confidence=1.0,
                evidence_ids=prov.evidence_ids,
                preimage_sha256=sha256_bytes(old_hook_bytes),
                profile_id=ctx.profile.profile_id,
            ),
        )

        # Update scratch working_preview atomically after all validations pass
        preview[shim_off : shim_off + SHIM_LEN] = lg_spec.shim
        preview[hook_off : hook_off + 4] = new_hook_bytes

        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=(shim_mod, hook_mod),
            allocations=(alloc,),
            notes=(
                (
                    f"Liveguard hook at {hook_va:#x} -> trampoline {allocated_va:#x} "
                    f"(36 B, depends on {unit_dep})"
                ),
            ),
            audit_metadata={
                "runtime_va": hex(runtime_va),
                "wanted_va": hex(wanted_va),
                "hook_va": hex(hook_va),
                "return0_va": hex(RETURN0_VA),
                "shim_va": hex(allocated_va),
                "shim_len": SHIM_LEN,
                "hook_old_hex": old_hook_bytes.hex(),
                "hook_new_hex": new_hook_bytes.hex(),
                "cardwav_unit_dep": unit_dep,
            },
        )


def create_composer(spec: IntegrationSpec) -> LiveguardComposer:
    """Factory function discovered dynamically by ``IntegrationEngine``."""
    return LiveguardComposer(spec=spec)
