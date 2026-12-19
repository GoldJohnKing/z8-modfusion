"""Integration Composer: N-RAW Q3 ``derived_update`` equivalent-point hook recovery.

Self-contained ModFusion Next integration composer (ZERO imports from ``src/z8aio/``).

SPAF v36-lite's 41,680 B AF blob overwrites Fenestra/embedded-NFP's N-RAW Q3
``derived_update`` hook at ``0x40F3E78C``. This composer:

1. Reads ``nfp.nraw.derived_update_handler`` and ``hook.nraw.snapshot_store`` from
   ``ctx.knowledge.symbols`` via verified profile-bound address resolution.
2. Validates all 10 instructions of the 40 B normalization handler in ``base_main``
   via Capstone and verifies its tail branch targets stock continuation ``0x40F3E790``.
3. Validates the post-SPAF equivalent store site in ``working_preview`` is
   ``str w0, [x19, #0x378]`` followed by ``b 0x40F4101C``.
4. Allocates a 40 B executable trampoline exclusively through ``ctx.code_allocator``
   using policy slot ``integration.nraw`` (alignment ``0x1000``; never hardcoded).
5. Verifies the allocated trampoline range is strictly zero in ``stock_main``,
   ``base_main``, and ``working_preview``.
6. Copies the 40 B handler, re-encodes its tail branch at ``allocated_va + 0x24``
   to ``0x40F4101C``, and encodes ``b allocated_va`` at the equivalent store site.
7. Emits 2 ``INTEGRATION_DERIVED`` ``Modification``s:
   - ``CodeInjection`` (40 B trampoline at ``allocated_va`` with 40 zero-byte preimage)
   - ``InstructionPatch`` at ``hook.nraw.snapshot_store`` with exact post-SPAF preimage
     and explicit DAG dependency on the SPAF AF span modification.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.core.ids import sha256_bytes
from framework.engine.linker import (
    decode_arm64_branch_target,
    encode_arm64_branch,
    verify_arm64_code,
)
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
from framework.modification.operations import CodeInjection, InstructionPatch
from framework.resources.registry import Allocation, ResourceConflictError, ResourceKind

INTEGRATION_ID = "nraw_equivalent_hook"
FEATURE_ID = "integration.nraw_equivalent_hook"
POLICY_SLOT = "integration.nraw"
ALIGNMENT = 0x1000

HANDLER_SYMBOL = "nfp.nraw.derived_update_handler"
HOOK_SYMBOL = "hook.nraw.snapshot_store"

NRAW_HANDLER_LEN = 0x28  # 10 AArch64 instructions (40 B)
NRAW_HANDLER_TAIL_B = 0x40F3E790  # Stock continuation targeted by handler tail branch
BLOB_CONT_VA = 0x40F4101C  # SPAF AF blob function continuation target

DEFAULT_SPAF_AF_SPAN_DEP = "spaf.span.23.0x40f3911c"
REQUIRED_CAPABILITY = "boot-copy-extended-40c00000"

# Exact 10-instruction structural shape of NFP Q3 derived_update handler
_HANDLER_SHAPE: tuple[tuple[str, str | None], ...] = (
    ("mov", "w8, w0"),  # +0x00
    ("cmp", "w8, #2"),  # +0x04
    ("b.eq", None),  # +0x08 -> +0x1C
    ("cmp", "w8, #3"),  # +0x0C
    ("b.ne", None),  # +0x10 -> +0x20
    ("mov", "w8, #0"),  # +0x14
    ("b", None),  # +0x18 -> +0x20
    ("mov", "w8, #1"),  # +0x1C
    ("str", "w8, [x19, #0x378]"),  # +0x20
    ("b", None),  # +0x24 -> 0x40F3E790
)

_STORE_MNEMONIC = "str"
_STORE_OPERANDS = "w0, [x19, #0x378]"


@dataclass(frozen=True)
class NrawSpec:
    """Validated N-RAW Q3 normalization trampoline and equivalent-point hook."""

    shim: bytes
    shim_va: int
    hook_word: int
    hook_va: int
    hook_old_bytes: bytes
    handler_va: int
    cont_va: int


def _va_to_off(profile: FirmwareProfile, va: int) -> int:
    return profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, va))


def _read_slice(img: bytes | bytearray, profile: FirmwareProfile, va: int, size: int, label: str) -> bytes:
    off = _va_to_off(profile, va)
    if off < 0 or off + size > len(img):
        raise IntegrationError(
            f"nraw_equivalent_hook: {label} range [{va:#x}, {va + size:#x}) "
            f"(file [{off:#x}, {off + size:#x})) out of bounds ({len(img):#x})"
        )
    return bytes(img[off : off + size])


def _word_at_va(img: bytes | bytearray, profile: FirmwareProfile, va: int, label: str) -> int:
    raw = _read_slice(img, profile, va, 4, label)
    return struct.unpack("<I", raw)[0]


def _disasm_one(img: bytes | bytearray, profile: FirmwareProfile, va: int, label: str):
    import capstone

    raw = _read_slice(img, profile, va, 4, label)
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    return next(md.disasm(raw, va), None)


def _validate_preimages(
    base_main: bytes,
    working_preview: bytes | bytearray,
    *,
    profile: FirmwareProfile,
    handler_va: int,
    hook_va: int,
) -> tuple[bytes, bytes]:
    """Validate handler body in ``base_main`` and equivalent store site in ``working_preview``."""
    body = _read_slice(base_main, profile, handler_va, NRAW_HANDLER_LEN, "base handler")

    # 1) All 10 handler instructions in base_main must match expected shape
    for idx, (exp_mn, exp_ops) in enumerate(_HANDLER_SHAPE):
        ins_va = handler_va + idx * 4
        ins = _disasm_one(base_main, profile, ins_va, f"handler+{idx * 4:#x}")
        if ins is None or ins.mnemonic != exp_mn:
            got_mn = ins.mnemonic if ins is not None else "undecodable"
            raise IntegrationError(
                f"nraw_equivalent_hook: handler shape mismatch at {ins_va:#x} (+{idx * 4:#x}): "
                f"expected {exp_mn!r}, got {got_mn!r}"
            )
        if exp_ops is not None and ins.op_str != exp_ops:
            raise IntegrationError(
                f"nraw_equivalent_hook: handler operand mismatch at {ins_va:#x} (+{idx * 4:#x}): "
                f"expected {exp_ops!r}, got {ins.op_str!r}"
            )

    # 2) Final handler branch must be unconditional `b` targeting stock continuation 0x40F3E790
    tail_va = handler_va + NRAW_HANDLER_LEN - 4
    tail_word = _word_at_va(base_main, profile, tail_va, "handler tail")
    tail_tgt = decode_arm64_branch_target(tail_word, tail_va) if (tail_word >> 26) == 0x05 else None
    if tail_tgt != NRAW_HANDLER_TAIL_B:
        raise IntegrationError(
            f"nraw_equivalent_hook: handler tail branch at {tail_va:#x} targets "
            f"{hex(tail_tgt) if tail_tgt is not None else 'non-branch'}, "
            f"expected {NRAW_HANDLER_TAIL_B:#x}"
        )

    # 3) Post-SPAF working_preview at hook_va must be `str w0, [x19, #0x378]` followed by `b 0x40F4101C`
    store_ins = _disasm_one(working_preview, profile, hook_va, "equivalent store")
    if (
        store_ins is None
        or store_ins.mnemonic != _STORE_MNEMONIC
        or store_ins.op_str != _STORE_OPERANDS
    ):
        got_desc = (
            f"{store_ins.mnemonic} {store_ins.op_str}" if store_ins is not None else "undecodable"
        )
        raise IntegrationError(
            f"nraw_equivalent_hook: post-SPAF equivalent store mismatch at {hook_va:#x}: "
            f"expected '{_STORE_MNEMONIC} {_STORE_OPERANDS}', got {got_desc!r}"
        )

    cont_va = hook_va + 4
    cont_word = _word_at_va(working_preview, profile, cont_va, "blob continuation")
    cont_tgt = decode_arm64_branch_target(cont_word, cont_va) if (cont_word >> 26) == 0x05 else None
    if cont_tgt != BLOB_CONT_VA:
        raise IntegrationError(
            f"nraw_equivalent_hook: blob continuation at {cont_va:#x} targets "
            f"{hex(cont_tgt) if cont_tgt is not None else 'non-branch'}, "
            f"expected {BLOB_CONT_VA:#x}"
        )

    hook_old_bytes = _read_slice(working_preview, profile, hook_va, 4, "equivalent store preimage")
    return body, hook_old_bytes


def derive_nraw_spec(
    base_main: bytes,
    working_preview: bytes | bytearray,
    stock_main: bytes,
    *,
    allocated_va: int,
    profile: FirmwareProfile,
    handler_va: int,
    hook_va: int,
) -> NrawSpec:
    """Validate all N-RAW invariants and synthesize the 40 B trampoline and hook word.

    ``allocated_va`` MUST come from ``CodeAllocator`` (no hardcoded fallback).
    """
    if allocated_va % 4 != 0:
        raise IntegrationError(
            f"nraw_equivalent_hook: allocated_va {allocated_va:#x} is not 4-byte aligned"
        )

    body, hook_old_bytes = _validate_preimages(
        base_main,
        working_preview,
        profile=profile,
        handler_va=handler_va,
        hook_va=hook_va,
    )

    # 4) Allocated trampoline region must be all zero in stock, base, and working_preview
    for img_name, img in (
        ("stock", stock_main),
        ("base", base_main),
        ("working_preview", working_preview),
    ):
        region = _read_slice(img, profile, allocated_va, NRAW_HANDLER_LEN, f"{img_name} shim slot")
        if any(region):
            raise IntegrationError(
                f"nraw_equivalent_hook: shim region not zero in {img_name} at {allocated_va:#x}"
            )

    # 5) Copy 40 B handler and re-encode tail branch at allocated_va + 0x24 -> BLOB_CONT_VA
    shim = bytearray(body)
    shim_tail_va = allocated_va + NRAW_HANDLER_LEN - 4
    try:
        new_tail = encode_arm64_branch(shim_tail_va, BLOB_CONT_VA, link=False)
        hook_word = encode_arm64_branch(hook_va, allocated_va, link=False)
    except ValueError as exc:
        raise IntegrationError(f"nraw_equivalent_hook: branch encoding failed: {exc}") from exc

    struct.pack_into("<I", shim, NRAW_HANDLER_LEN - 4, new_tail)
    shim_bytes = bytes(shim)
    try:
        decoded = verify_arm64_code(shim_bytes, allocated_va)
    except ValueError as exc:
        raise IntegrationError(f"nraw_equivalent_hook: synthesized shim invalid: {exc}") from exc
    if len(decoded) != len(_HANDLER_SHAPE):
        raise IntegrationError(
            f"nraw_equivalent_hook: synthesized shim decoded {len(decoded)} instructions "
            f"(expected {len(_HANDLER_SHAPE)})"
        )

    return NrawSpec(
        shim=shim_bytes,
        shim_va=allocated_va,
        hook_word=hook_word,
        hook_va=hook_va,
        hook_old_bytes=hook_old_bytes,
        handler_va=handler_va,
        cont_va=BLOB_CONT_VA,
    )


def _resolve_verified_va(ctx: IntegrationContext, symbol_id: str) -> int:
    try:
        sym = ctx.knowledge.symbols.get(symbol_id)
        binding = sym.require_verified_address(ctx.profile.profile_id)
    except (KeyError, ValueError) as exc:
        raise IntegrationError(
            f"nraw_equivalent_hook: failed to resolve verified FKB symbol {symbol_id!r}: {exc}"
        ) from exc
    return ctx.profile.to_main_va(binding.address)


def _find_spaf_af_span_mod_id(ctx: IntegrationContext, hook_va: int) -> str:
    """Locate the SPAF AF span modification covering ``hook_va`` for explicit DAG ordering."""
    hook_off = _va_to_off(ctx.profile, hook_va)
    candidates: list[Modification] = []
    if ctx.registry is not None:
        candidates.extend(ctx.registry.active_modifications())
    for adapter_id in sorted(ctx.adapter_outputs):
        candidates.extend(ctx.adapter_outputs[adapter_id].modifications)

    for mod in sorted(candidates, key=lambda m: m.modification_id):
        if (
            mod.feature_id != "spaf.single_point_subject_detection"
            and not mod.modification_id.startswith("spaf.")
        ):
            continue
        start_off: int | None = None
        end_off: int | None = None
        if mod.resolved_target is not None and mod.resolved_target.size > 0:
            start_off = ctx.profile.to_file_offset(
                Address(mod.resolved_target.address_space, mod.resolved_target.offset)
            )
            end_off = start_off + mod.resolved_target.size
        elif mod.target.address is not None and mod.target.size > 0:
            start_off = ctx.profile.to_file_offset(mod.target.address)
            end_off = start_off + mod.target.size
        if start_off is not None and end_off is not None and start_off <= hook_off and hook_off + 4 <= end_off:
            return mod.modification_id

    shared_id = ctx.shared_state.get("spaf_af_span_mod_id")
    if isinstance(shared_id, str) and shared_id:
        return shared_id
    return DEFAULT_SPAF_AF_SPAN_DEP


def _obtain_allocation(
    ctx: IntegrationContext,
    *,
    feature_id: str,
    shim_mod_id: str,
    hook_va: int,
    preview_bytes: bytes,
) -> Allocation:
    allocator = ctx.code_allocator
    if allocator is None:
        raise IntegrationError("nraw_equivalent_hook requires ctx.code_allocator")
    if allocator.occupancy.has(POLICY_SLOT):
        alloc = allocator.occupancy.get(POLICY_SLOT)
        if alloc.va is None:
            raise IntegrationError(f"nraw_equivalent_hook: allocation {POLICY_SLOT!r} lacks MAIN_VA")
        if alloc.size < NRAW_HANDLER_LEN:
            raise IntegrationError(
                f"nraw_equivalent_hook: allocation {POLICY_SLOT!r} size {alloc.size} < {NRAW_HANDLER_LEN}"
            )
        if alloc.va % ALIGNMENT != 0:
            raise IntegrationError(
                f"nraw_equivalent_hook: allocation {POLICY_SLOT!r} VA {alloc.va:#x} "
                f"not aligned to {ALIGNMENT:#x}"
            )
        return alloc
    try:
        return allocator.allocate(
            resource_id=POLICY_SLOT,
            owner_feature=feature_id,
            modification_id=shim_mod_id,
            size=NRAW_HANDLER_LEN,
            alignment=ALIGNMENT,
            kind=ResourceKind.HOOK_TRAMPOLINE,
            branch_reach_from_vas=(hook_va, BLOB_CONT_VA),
            image=preview_bytes,
            require_zero=True,
        )
    except ResourceConflictError as exc:
        raise IntegrationError(
            f"nraw_equivalent_hook: CodeAllocator failed for {POLICY_SLOT!r}: {exc}"
        ) from exc


@dataclass
class NrawEquivalentHookComposer:
    """IntegrationComposer restoring N-RAW Q3 ``derived_update`` at post-SPAF ``0x40F3D814``."""

    spec: IntegrationSpec

    def is_applicable(self, ctx: IntegrationContext) -> bool:
        return (
            "fenestra.pure_el1" in ctx.enabled_features
            and "spaf.single_point_subject_detection" in ctx.enabled_features
            and ctx.profile.has_capability(REQUIRED_CAPABILITY)
        )

    def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
        if ctx.stock_main is None:
            raise IntegrationError("nraw_equivalent_hook requires ctx.stock_main")
        if ctx.base_main is None:
            raise IntegrationError("nraw_equivalent_hook requires ctx.base_main")
        preview = ctx.ensure_working_preview()

        handler_va = _resolve_verified_va(ctx, HANDLER_SYMBOL)
        hook_va = _resolve_verified_va(ctx, HOOK_SYMBOL)

        # Validate preimages BEFORE reserving a CodeAllocator slot so failures never pollute occupancy
        _validate_preimages(
            ctx.base_main,
            preview,
            profile=ctx.profile,
            handler_va=handler_va,
            hook_va=hook_va,
        )

        feature_id = self.spec.capability_id or FEATURE_ID
        shim_mod_id = f"{feature_id}.shim"
        hook_mod_id = f"{feature_id}.hook"

        alloc = _obtain_allocation(
            ctx,
            feature_id=feature_id,
            shim_mod_id=shim_mod_id,
            hook_va=hook_va,
            preview_bytes=bytes(preview),
        )
        assert alloc.va is not None
        allocated_va = alloc.va

        nraw_spec = derive_nraw_spec(
            ctx.base_main,
            preview,
            ctx.stock_main,
            allocated_va=allocated_va,
            profile=ctx.profile,
            handler_va=handler_va,
            hook_va=hook_va,
        )

        af_span_dep = _find_spaf_af_span_mod_id(ctx, hook_va)
        revision = resolve_modfusion_revision(ctx.repo_root)
        prov = Provenance(
            source_project="z8-modfusion",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            source_revision=revision,
            license="AGPL-3.0-only",
            analysis_references=self.spec.evidence_refs,
            evidence_ids=("ev.r32.symbols.static", "ev.r32.device.historical_0xF9CAEA98"),
            notes=(
                f"N-RAW Q3 derived_update equivalent-point recovery: "
                f"hook {hook_va:#x} -> trampoline {allocated_va:#x} -> {BLOB_CONT_VA:#x}"
            ),
        )

        shim_off = _va_to_off(ctx.profile, allocated_va)
        hook_off = _va_to_off(ctx.profile, hook_va)
        zero_preimage = b"\x00" * NRAW_HANDLER_LEN

        shim_mod = Modification(
            modification_id=shim_mod_id,
            feature_id=feature_id,
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            capability_ids=(feature_id,),
            executable=True,
            target=TargetSpec.from_main_va(
                allocated_va,
                NRAW_HANDLER_LEN,
                expected_preimage_hex=zero_preimage.hex(),
                symbol_id=POLICY_SLOT,
            ),
            operation=CodeInjection(
                resource_id=POLICY_SLOT,
                code_hex=nraw_spec.shim.hex(),
                alignment=ALIGNMENT,
                executable=True,
                require_zero_preimage=True,
                preferred_va=allocated_va,
                branch_reach_from_vas=(hook_va, BLOB_CONT_VA),
            ),
            preconditions=(
                f"zero_region:{allocated_va:#x}+{NRAW_HANDLER_LEN:#x}",
                f"handler_shape:{handler_va:#x}+{NRAW_HANDLER_LEN:#x}",
            ),
            postconditions=(f"nraw_shim_written:{allocated_va:#x}+{NRAW_HANDLER_LEN:#x}",),
            resource_requests=(
                {
                    "resource_id": POLICY_SLOT,
                    "policy_slot": POLICY_SLOT,
                    "kind": ResourceKind.HOOK_TRAMPOLINE.value,
                    "size": NRAW_HANDLER_LEN,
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
            priority=300,
            tag="nraw-shim",
            resolved_target=ResolvedTarget(
                symbol_id=POLICY_SLOT,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=shim_off,
                size=NRAW_HANDLER_LEN,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                evidence_ids=prov.evidence_ids,
                preimage_sha256=sha256_bytes(zero_preimage),
                profile_id=ctx.profile.profile_id,
            ),
        )

        hook_new_bytes = struct.pack("<I", nraw_spec.hook_word)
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
            ),
            operation=InstructionPatch(
                old_hex=nraw_spec.hook_old_bytes.hex(),
                new_hex=hook_new_bytes.hex(),
                architecture="aarch64",
                old_asm=f"{_STORE_MNEMONIC} {_STORE_OPERANDS}",
                new_asm=f"b {allocated_va:#x}",
            ),
            preconditions=(
                f"post_placement_preimage:{hook_va:#x}=={nraw_spec.hook_old_bytes.hex()}",
                f"continuation:{hook_va + 4:#x}->{BLOB_CONT_VA:#x}",
            ),
            postconditions=(f"branch:{hook_va:#x}->{allocated_va:#x}",),
            compatibility_requirements=(f"capability:{REQUIRED_CAPABILITY}",),
            evidence=self.spec.evidence_refs,
            dependencies=(af_span_dep, shim_mod_id),
            constraints=("capability:aarch64", f"capability:{REQUIRED_CAPABILITY}"),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=self.spec.validation_requirements,
            priority=310,
            tag="nraw-hook",
            resolved_target=ResolvedTarget(
                symbol_id=HOOK_SYMBOL,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=hook_off,
                size=4,
                locator_method=LocatorMethod.SEMANTIC_SYMBOL.value,
                confidence=1.0,
                evidence_ids=prov.evidence_ids,
                preimage_sha256=sha256_bytes(nraw_spec.hook_old_bytes),
                profile_id=ctx.profile.profile_id,
            ),
        )

        # Update scratch working_preview atomically after all validations pass
        preview[shim_off : shim_off + NRAW_HANDLER_LEN] = nraw_spec.shim
        preview[hook_off : hook_off + 4] = hook_new_bytes

        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=(shim_mod, hook_mod),
            allocations=(alloc,),
            notes=(
                (
                    f"N-RAW equivalent store hook at {hook_va:#x} -> trampoline {allocated_va:#x} "
                    f"(40 B, tail -> {BLOB_CONT_VA:#x}, depends on {af_span_dep})"
                ),
            ),
            audit_metadata={
                "handler_va": hex(handler_va),
                "hook_va": hex(hook_va),
                "shim_va": hex(allocated_va),
                "shim_len": NRAW_HANDLER_LEN,
                "continuation_va": hex(BLOB_CONT_VA),
                "hook_old_hex": nraw_spec.hook_old_bytes.hex(),
                "hook_new_hex": hook_new_bytes.hex(),
                "spaf_af_span_dep": af_span_dep,
            },
        )


def create_composer(spec: IntegrationSpec) -> NrawEquivalentHookComposer:
    """Factory function discovered dynamically by ``IntegrationEngine``."""
    return NrawEquivalentHookComposer(spec=spec)
