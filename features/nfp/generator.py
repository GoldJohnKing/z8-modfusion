"""NFP & N-RAW snapshot normalization recovery feature generator."""

from __future__ import annotations

import struct

from adapters.legacy.real_z8_bridge import (
    VA_BASE,
    is_real_z8_build,
    prepare_real_z8_state,
)
from framework.core.context import BuildContext
from framework.knowledge.locator import LocatorMethod
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import (
    CodeInjection,
    HookInstall,
    InstructionPatch,
)
from framework.validation.models import TestSpec, ValidationLevel


def generate(context: BuildContext) -> list[Modification]:
    prov = Provenance(
        source_project="NikonFirmwarePatch",
        source_revision="25fefa1e17f321ee285bea77b3c54427f9912e4b",
        source_repository="https://github.com/XinmiaoZhao/NikonFirmwarePatch",
        license="GPL-3.0-only",
        analysis_references=("docs/analysis/nfp-parity-r32.md", "src/z8aio/nraw.py"),
        evidence_ids=("qemu:0xF9CAEA98",),
    )

    if is_real_z8_build(context):
        state = prepare_real_z8_state(context)
        ns = state.nraw_spec
        hook_off = ns.hook_va - VA_BASE
        pre_word = state.spaf_after_img[hook_off : hook_off + 4]
        return [
            Modification(
                modification_id="nfp.nraw.shim",
                feature_id="nfp",
                target=TargetSpec.from_file_offset(ns.shim_va - VA_BASE, len(ns.shim)),
                operation=CodeInjection(
                    resource_id="nfp-nraw-trampoline",
                    code_hex=ns.shim.hex(),
                    alignment=16,
                    executable=True,
                    preferred_va=ns.shim_va,
                ),
                constraints=("capability:boot-copy-extended-40c00000",),
                conflict_policy="RELOCATE",
                provenance=prov,
                verification=("nraw-derived-update-check",),
                invariants=SemanticInvariants(preserves=("nraw.quality_normalization",)),
                priority=54,
                tag="nraw-shim",
            ),
            Modification(
                modification_id="nfp.nraw.snapshot_store_hook",
                feature_id="nfp",
                target=TargetSpec.from_main_va(ns.hook_va, 4, symbol_id="hook.nraw.snapshot_store"),
                operation=InstructionPatch(
                    old_hex=pre_word.hex(),
                    new_hex=struct.pack("<I", ns.hook_word).hex(),
                    old_asm="str w0, [x19, #0x378]",
                    new_asm=f"b {ns.shim_va:#x}",
                ),
                dependencies=("spaf.span.af_blob", "nfp.nraw.shim"),
                constraints=("capability:boot-copy-extended-40c00000",),
                conflict_policy="CHAIN",
                provenance=prov,
                verification=("nraw-derived-update-check",),
                invariants=SemanticInvariants(preserves=("nraw.quality_normalization",)),
                priority=55,
                tag="nraw-hook",
            ),
        ]

    # Lightweight offline semantic planning mode
    nop_trampoline = "1f2003d5" * 10
    return [
        Modification(
            modification_id="nfp.nraw.snapshot_store_hook",
            feature_id="nfp",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="hook.nraw.snapshot_store",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.nraw.snapshot_store",
                mode="REPLACE",
                handler_name="nraw_derived_update_trampoline",
                priority=100,
                target_symbol="hook.nraw.snapshot_store",
                trampoline_resource_id="nfp-nraw-trampoline",
                trampoline_code_hex=nop_trampoline,
                trampoline_va=0x40A36000,
                preserve_original=False,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="TRANSFORM",
            provenance=prov,
            verification=("nraw-derived-update-check",),
            invariants=SemanticInvariants(preserves=("nraw.quality_normalization",)),
            priority=55,
            tag="nraw-hook",
        )
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="nfp.nraw.derived_update_mapping",
            feature_id="nfp",
            level=ValidationLevel.V2,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r31", "nikon-z8-c3.11-fenestra-r32"),
            scope_tags=("hook",),
            assertions=("map-0-to-0", "map-1-to-1", "map-2-to-1", "map-3-to-0"),
        )
    ]
