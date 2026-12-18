"""SPAF (Single-Point Subject Detection) declarative & real-binary feature generator."""

from __future__ import annotations

import struct

from adapters.legacy.real_z8_bridge import (
    VA_BASE,
    is_real_z8_build,
    prepare_real_z8_state,
)
from framework.core.artifacts import Address, AddressSpace
from framework.core.context import BuildContext
from framework.knowledge.locator import LocatorMethod
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import (
    ByteReplace,
    CodeInjection,
    HookInstall,
    InstructionPatch,
    StructureTransform,
)
from framework.validation.models import TestSpec, ValidationLevel

AF_BLOB_OFF = 0x40F3911C - VA_BASE


def _generate_real_z8(context: BuildContext, prov: Provenance) -> list[Modification]:
    state = prepare_real_z8_state(context)
    spaf = state.spaf_relocated
    mods: list[Modification] = []

    # 1. Text-resolver chain participant hook (chained with card-wav & fenestra)
    mods.append(
        Modification(
            modification_id="spaf.hook.text_resolver",
            feature_id="spaf",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="nikon.text.resolver",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.text.resolver_chain",
                mode="CHAIN",
                handler_name="spaf_text_classifier",
                priority=200,
                target_symbol="nikon.text.resolver",
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:runtime-code-injection",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("preimage-check", "id3137-zero-residue"),
            effects=SemanticEffects(reads=("ui.string_id",)),
            priority=40,
            tag="spaf-text-chain-mid",
        )
    )

    # 2. Active in-MAIN SPAF spans, patches, and hooks (after 3137->0xFAD, relocation, and 32 passthrough drops)
    af_blob_mod_id = "spaf.span.af_blob"
    emitted_spans: list[tuple[int, int, str]] = []
    for idx, (w, actual_pre) in enumerate(state.spaf_active_writes):
        is_af_blob = w.offset == AF_BLOB_OFF
        mid = af_blob_mod_id if is_af_blob else f"spaf.write.{idx:03d}.{w.offset:x}"
        # If an earlier SPAF write overlaps this write, declare explicit intra-feature dependency
        deps = tuple(
            prev_mid
            for lo, hi, prev_mid in emitted_spans
            if lo < w.offset + len(w.new) and w.offset < hi
        )
        emitted_spans.append((w.offset, w.offset + len(w.new), mid))
        mods.append(
            Modification(
                modification_id=mid,
                feature_id="spaf",
                target=TargetSpec(
                    method=LocatorMethod.EXACT_ADDRESS.value,
                    address=Address(AddressSpace.FILE_OFFSET.value, w.offset),
                    size=len(w.new),
                    expected_profile=context.profile.profile_id,
                    expected_preimage_hex=None if deps else actual_pre.hex(),
                ),
                operation=ByteReplace(old_hex=actual_pre.hex(), new_hex=w.new.hex()),
                dependencies=deps,
                constraints=("capability:aarch64",),
                conflict_policy="TRANSFORM",
                provenance=prov,
                verification=("preimage-check",),
                priority=42 if is_af_blob else 43,
                tag=w.tag,
            )
        )

    # 3. Emit the 4 upstream legacy carrier repoints WITH explicit persistence invariant violations
    #    so GlobalPlanner + extbank deterministically resolve & drop them via conflict.settings.persistence.001!
    for cw in state.carrier_patches:
        mods.append(
            Modification(
                modification_id=f"spaf.legacy.{cw.tag}",
                feature_id="spaf",
                target=TargetSpec(
                    method=LocatorMethod.EXACT_ADDRESS.value,
                    address=Address(AddressSpace.FILE_OFFSET.value, cw.offset),
                    size=len(cw.new),
                    expected_profile=context.profile.profile_id,
                ),
                operation=ByteReplace(old_hex=cw.old.hex(), new_hex=cw.new.hex()),
                constraints=("capability:aarch64",),
                conflict_policy="TRANSFORM",
                provenance=prov,
                verification=("preimage-check",),
                effects=SemanticEffects(
                    writes=("settings.storage.entry_table",),
                    mutates_structures=("nikon.ds.item_entry",),
                ),
                invariants=SemanticInvariants(
                    violates=("settings.persistence", "settings.extbank.persistence"),
                ),
                priority=44,
                tag=cw.tag,
            )
        )

    # 4. Relocated core & arena code units placed via unified CodeAllocator
    core_u = spaf.units["core"]
    arena_u = spaf.units["arena"]
    core_data = (
        state.spaf_core_chained
        if "card-wav" in context.config.enabled_feature_ids()
        else core_u.data
    )
    mods.append(
        Modification(
            modification_id="spaf.unit.core",
            feature_id="spaf",
            target=TargetSpec.from_file_offset(core_u.file_offset, len(core_data)),
            operation=CodeInjection(
                resource_id="spaf-unit-core",
                code_hex=core_data.hex(),
                alignment=0x1000,
                executable=True,
                preferred_va=core_u.va,
                has_embedded_data=True,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="RELOCATE",
            provenance=prov,
            verification=("preimage-check",),
            priority=45,
            tag="unit:core",
        )
    )
    mods.append(
        Modification(
            modification_id="spaf.unit.arena",
            feature_id="spaf",
            target=TargetSpec.from_file_offset(arena_u.file_offset, len(arena_u.data)),
            operation=CodeInjection(
                resource_id="spaf-unit-arena",
                code_hex=arena_u.data.hex(),
                alignment=0x1000,
                executable=True,
                preferred_va=arena_u.va,
                has_embedded_data=True,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="RELOCATE",
            provenance=prov,
            verification=("preimage-check",),
            priority=45,
            tag="unit:arena",
        )
    )

    # 5. SPAF defaults lazy-init shim + 3 hooks inside AF blob
    sd = state.spaf_defaults_spec
    mods.append(
        Modification(
            modification_id="spaf.defaults.shim",
            feature_id="spaf",
            target=TargetSpec.from_file_offset(sd.shim_va - VA_BASE, len(sd.shim)),
            operation=CodeInjection(
                resource_id="spaf-defaults-shim",
                code_hex=sd.shim.hex(),
                alignment=16,
                executable=True,
                preferred_va=sd.shim_va,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="RELOCATE",
            provenance=prov,
            verification=("spaf-defaults-init-check",),
            priority=50,
            tag="spaf-defaults-shim",
        )
    )
    for hook_va, orig_word, hook_word, tag in sd.hooks:
        mods.append(
            Modification(
                modification_id=f"spaf.defaults.{tag}",
                feature_id="spaf",
                target=TargetSpec.from_main_va(hook_va, 4),
                operation=InstructionPatch(
                    old_hex=struct.pack("<I", orig_word).hex(),
                    new_hex=struct.pack("<I", hook_word).hex(),
                ),
                dependencies=(af_blob_mod_id, "spaf.defaults.shim"),
                constraints=("capability:boot-copy-extended-40c00000",),
                conflict_policy="CHAIN",
                provenance=prov,
                verification=("spaf-defaults-init-check",),
                priority=51,
                tag=tag,
            )
        )

    return mods


def generate(context: BuildContext) -> list[Modification]:
    prov = Provenance(
        source_project="z8-single-point-subject-detection",
        source_revision="f1f6ac97fc7eff3b04bfbce72c23597a351f88f0",
        source_repository="https://github.com/South-Bridge/z8-single-point-subject-detection",
        license="GPL-3.0-only",
        analysis_references=(
            "docs/analysis/3137-touchpoints.md",
            "docs/analysis/extbank-persistence.md",
        ),
        evidence_ids=("device:0xF9CAEA98",),
    )

    if is_real_z8_build(context):
        return _generate_real_z8(context, prov)

    # Lightweight offline semantic planning mode (no 81MB firmware image required)
    return [
        Modification(
            modification_id="spaf.hook.text_resolver",
            feature_id="spaf",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="nikon.text.resolver",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.text.resolver_chain",
                mode="CHAIN",
                handler_name="spaf_text_classifier",
                priority=200,
                target_symbol="nikon.text.resolver",
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:runtime-code-injection",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("preimage-check", "id3137-zero-residue"),
            effects=SemanticEffects(reads=("ui.string_id",)),
            priority=40,
            tag="spaf-text-chain-mid",
        ),
        Modification(
            modification_id="spaf.legacy.carrier_repoint",
            feature_id="spaf",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="settings.ds.extbank_entry",
                offset_delta=8,
                size=8,
            ),
            operation=StructureTransform(
                structure_id="nikon.ds.item_entry",
                field_name="storage_ptr",
                old_hex="c881d4030a000000",
                new_hex="7006a6020a000000",
                transform_action="replace",
            ),
            constraints=("capability:aarch64",),
            conflict_policy="TRANSFORM",
            provenance=prov,
            verification=("preimage-check",),
            effects=SemanticEffects(
                writes=("settings.storage.entry_table",),
                mutates_structures=("nikon.ds.item_entry",),
            ),
            invariants=SemanticInvariants(
                violates=("settings.persistence", "settings.extbank.persistence"),
            ),
            priority=45,
            tag="carrier_video_storage",
        ),
        Modification(
            modification_id="spaf.defaults.af_gate_hook",
            feature_id="spaf",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="hook.spaf.defaults_gate",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.spaf.defaults_gate",
                mode="PRE",
                handler_name="spaf_defaults_lazy_init_gate",
                priority=100,
                target_symbol="hook.spaf.defaults_gate",
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("spaf-defaults-init-check",),
            priority=50,
            tag="spaf-defaults-gate",
        ),
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="spaf.defaults.lazy_init",
            feature_id="spaf",
            level=ValidationLevel.V2,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r31", "nikon-z8-c3.11-fenestra-r32"),
            scope_tags=("hook",),
            assertions=("photo-mask-0x5ff", "video-mask-0x6f1", "zaf2-magic-guarded"),
        )
    ]
