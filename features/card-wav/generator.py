"""Card WAV Shutter Sound declarative & real-binary feature generator."""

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
    ResourceAppend,
)
from framework.validation.models import TestSpec, ValidationLevel


def _generate_real_z8(context: BuildContext, prov: Provenance) -> list[Modification]:
    state = prepare_real_z8_state(context)
    spec = state.chain_spec
    lg = state.liveguard_spec
    cwb = state.cwburst_spec
    from z8aio.cwburst import (
        FRAME_STOP_HOOK_VA,
        GATE1_VA,
        GATE2_VA,
        KIND_CONST_VA,
        SEQ_END_VA,
    )
    from z8aio.liveguard import PATCH_ORIG, PATCH_VA

    mods: list[Modification] = []

    # 1. Three-party text chain shim (32 B @ 0x40A35000) + chain head branch @ 0x4032E130
    mods.append(
        Modification(
            modification_id="card-wav.chain.shim",
            feature_id="card-wav",
            target=TargetSpec.from_file_offset(spec.shim_va - VA_BASE, len(spec.shim)),
            operation=CodeInjection(
                resource_id="card-wav-chain-shim",
                code_hex=spec.shim.hex(),
                alignment=16,
                executable=True,
                preferred_va=spec.shim_va,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="RELOCATE",
            provenance=prov,
            verification=("preimage-check", "instruction-check"),
            priority=58,
            tag="chain-shim",
        )
    )
    mods.append(
        Modification(
            modification_id="card-wav.hook.text_resolver",
            feature_id="card-wav",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="nikon.text.resolver",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.text.resolver_chain",
                mode="CHAIN",
                handler_name="cardwav_text_stub",
                priority=100,
                target_symbol="nikon.text.resolver",
                old_instruction_hex=state.base[0x1CE130:0x1CE134].hex(),
                new_instruction_hex=struct.pack("<I", spec.head_word).hex(),
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            dependencies=("card-wav.chain.shim",),
            constraints=("capability:runtime-code-injection",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("preimage-check", "instruction-check"),
            effects=SemanticEffects(reads=("ui.string_id",)),
            priority=59,
            tag="chain-head",
        )
    )

    # 2. Active CardWAV in-MAIN writes (skipping R4 identity sites & chain site)
    frame_stop_off = FRAME_STOP_HOOK_VA - VA_BASE
    frame_stop_dep: str | None = None
    for idx, (w, actual_pre) in enumerate(state.cardwav_in_main_active):
        mid = f"card-wav.in_main.{idx:03d}.{w.offset:x}"
        if w.offset <= frame_stop_off < w.offset + len(w.new):
            frame_stop_dep = mid
        mods.append(
            Modification(
                modification_id=mid,
                feature_id="card-wav",
                target=TargetSpec(
                    method=LocatorMethod.EXACT_ADDRESS.value,
                    address=Address(AddressSpace.FILE_OFFSET.value, w.offset),
                    size=len(w.new),
                    expected_profile=context.profile.profile_id,
                    expected_preimage_hex=actual_pre.hex(),
                ),
                operation=ByteReplace(old_hex=actual_pre.hex(), new_hex=w.new.hex()),
                constraints=("capability:aarch64",),
                conflict_policy="REJECT",
                provenance=prov,
                verification=("preimage-check",),
                priority=61,
                tag=w.tag,
            )
        )

    # 3. Appended tables & code unit (with IDs migrated to [0xFAE, 0xFC3) & miss re-encoded)
    tables_w = state.cardwav_appended_tables
    unit_w = state.cardwav_appended_unit
    mods.append(
        Modification(
            modification_id="card-wav.appended.tables",
            feature_id="card-wav",
            target=TargetSpec.from_file_offset(tables_w.offset, len(tables_w.new), allow_append=True),
            operation=ResourceAppend(
                resource_id="card-wav-appended-tables",
                data_hex=tables_w.new.hex(),
                target_offset=tables_w.offset,
            ),
            constraints=("capability:extended-main",),
            conflict_policy="REJECT",
            provenance=prov,
            verification=("preimage-check",),
            priority=62,
            tag=tables_w.tag,
        )
    )
    mods.append(
        Modification(
            modification_id="card-wav.appended.unit",
            feature_id="card-wav",
            target=TargetSpec.from_file_offset(unit_w.offset, len(unit_w.new), allow_append=True),
            operation=ResourceAppend(
                resource_id="card-wav-appended-unit",
                data_hex=unit_w.new.hex(),
                target_offset=unit_w.offset,
            ),
            dependencies=("card-wav.appended.tables",),
            constraints=("capability:extended-main",),
            conflict_policy="REJECT",
            provenance=prov,
            verification=("preimage-check",),
            priority=63,
            tag=unit_w.tag,
        )
    )

    # 4. Live Photo audio guard (shim @ 0x40A37000 + hook @ 0x44F6C330 inside appended unit)
    mods.append(
        Modification(
            modification_id="card-wav.liveguard.shim",
            feature_id="card-wav",
            target=TargetSpec.from_file_offset(lg.shim_va - VA_BASE, len(lg.shim)),
            operation=CodeInjection(
                resource_id="card-wav-liveguard-shim",
                code_hex=lg.shim.hex(),
                alignment=16,
                executable=True,
                preferred_va=lg.shim_va,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="RELOCATE",
            provenance=prov,
            verification=("instruction-check",),
            priority=64,
            tag="liveguard-shim",
        )
    )
    mods.append(
        Modification(
            modification_id="card-wav.liveguard.hook",
            feature_id="card-wav",
            target=TargetSpec.from_file_offset(PATCH_VA - VA_BASE, 4, allow_append=True),
            operation=InstructionPatch(
                old_hex=struct.pack("<I", PATCH_ORIG).hex(),
                new_hex=struct.pack("<I", lg.hook_word).hex(),
            ),
            dependencies=("card-wav.appended.unit", "card-wav.liveguard.shim"),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("instruction-check",),
            priority=65,
            tag="liveguard-hook",
        )
    )

    # 5. Burst fix (3 shims @ 0x40A38200/40/80 + 5 instruction patches)
    for shim_name, shim_va, shim_bytes in (
        ("shim_a", cwb.shim_a_va, cwb.shim_a),
        ("shim_b", cwb.shim_b_va, cwb.shim_b),
        ("shim_c", cwb.shim_c_va, cwb.shim_c),
    ):
        mods.append(
            Modification(
                modification_id=f"card-wav.cwburst.{shim_name}",
                feature_id="card-wav",
                target=TargetSpec.from_file_offset(shim_va - VA_BASE, len(shim_bytes)),
                operation=CodeInjection(
                    resource_id=f"card-wav-cwburst-{shim_name}",
                    code_hex=shim_bytes.hex(),
                    alignment=16,
                    executable=True,
                    preferred_va=shim_va,
                ),
                constraints=("capability:boot-copy-extended-40c00000",),
                conflict_policy="RELOCATE",
                provenance=prov,
                verification=("kind-dispatch-test", "burst-state-test"),
                priority=66,
                tag=f"cwburst-{shim_name.replace('_', '-')}",
            )
        )

    cwb_patches = [
        ("gate1", GATE1_VA, cwb.gate1_pre, cwb.gate1_word, ("card-wav.appended.unit", "card-wav.cwburst.shim_a"), True),
        ("gate2", GATE2_VA, cwb.gate2_pre, cwb.gate2_word, ("card-wav.appended.unit", "card-wav.cwburst.shim_b"), True),
        ("slot_kind", KIND_CONST_VA, cwb.kind_const_pre, cwb.kind_const_word, ("card-wav.appended.unit",), True),
        (
            "frame_stop_revert",
            FRAME_STOP_HOOK_VA,
            cwb.frame_stop_pre,
            cwb.frame_stop_stock_word,
            (frame_stop_dep,) if frame_stop_dep else (),
            False,
        ),
        ("seq_end", SEQ_END_VA, cwb.seq_end_pre, cwb.seq_end_word, ("card-wav.cwburst.shim_c",), False),
    ]
    for pname, pva, pre_w, new_w, deps, in_append in cwb_patches:
        mods.append(
            Modification(
                modification_id=f"card-wav.cwburst.{pname}",
                feature_id="card-wav",
                target=TargetSpec.from_file_offset(pva - VA_BASE, 4, allow_append=in_append),
                operation=InstructionPatch(
                    old_hex=struct.pack("<I", pre_w).hex(),
                    new_hex=struct.pack("<I", new_w).hex(),
                ),
                dependencies=deps,
                constraints=("capability:boot-copy-extended-40c00000",),
                conflict_policy="CHAIN",
                provenance=prov,
                verification=("kind-dispatch-test", "burst-state-test"),
                invariants=SemanticInvariants(preserves=("cardwav.burst_sequence_release",)),
                priority=67,
                tag=f"cwburst-{pname.replace('_', '-')}",
            )
        )

    return mods


def generate(context: BuildContext) -> list[Modification]:
    prov = Provenance(
        source_project="z8-card-wav",
        source_revision="2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6",
        source_repository="https://github.com/PIPA12344/z8-card-wav",
        license="GPL-3.0-only",
        analysis_references=("docs/analysis/cardwav-burst.md", "src/z8aio/cwburst.py"),
        evidence_ids=("device:0xF9CAEA98",),
    )

    if is_real_z8_build(context):
        return _generate_real_z8(context, prov)

    # Lightweight offline semantic planning mode
    seq_end_shim_hex = "1f2003d5" * 14
    return [
        Modification(
            modification_id="card-wav.hook.text_resolver",
            feature_id="card-wav",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="nikon.text.resolver",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.text.resolver_chain",
                mode="CHAIN",
                handler_name="cardwav_text_stub",
                priority=100,
                target_symbol="nikon.text.resolver",
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:runtime-code-injection",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("preimage-check", "instruction-check"),
            effects=SemanticEffects(reads=("ui.string_id",)),
            priority=60,
            tag="cardwav-text-chain-head",
        ),
        Modification(
            modification_id="card-wav.burst.sequence_end_hook",
            feature_id="card-wav",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="nikon.capture.sequence_end",
                size=4,
            ),
            operation=HookInstall(
                hook_id="nikon.capture.sequence_end",
                mode="PRE",
                handler_name="card_wav_sequence_handler",
                priority=100,
                target_symbol="nikon.capture.sequence_end",
                trampoline_resource_id="card-wav-burst-trampoline",
                trampoline_code_hex=seq_end_shim_hex,
                trampoline_va=0x40A38280,
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:boot-copy-extended-40c00000",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("kind-dispatch-test", "burst-state-test"),
            effects=SemanticEffects(
                reads=("capture.sequence_state",),
                writes=("capture.sequence_state",),
            ),
            invariants=SemanticInvariants(preserves=("cardwav.burst_sequence_release",)),
            priority=65,
            tag="cwburst-seq-end",
        ),
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="card-wav.burst.sequence-end",
            feature_id="card-wav",
            level=ValidationLevel.V3,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r32",),
            fixture_type="emulator",
            scope_tags=("hook",),
            assertions=("all-kinds-dispatched", "no-premature-release", "sequence-end-release-once"),
            required_evidence=("trace", "state-dump"),
        )
    ]
