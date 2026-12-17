"""Extbank persistence guard feature declaring the settings.persistence semantic invariant.

In both offline planning and real 81MB Z8 builds:
- Preserves `settings.persistence` so GlobalPlanner drops SPAF's 4 carrier repoint patches
  via `conflict.settings.persistence.001` (zero byte overlap).
- On real Z8 builds, neutralizes SPAF's arena toggle stub acquire call (`bl 0x41014524`
  -> `mov x0, xzr`) after `spaf.unit.arena` is placed.
"""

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
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import ByteReplace, InstructionPatch
from framework.validation.models import TestSpec, ValidationLevel


def generate(context: BuildContext) -> list[Modification]:
    prov = Provenance(
        source_project="z8-modfusion",
        source_revision="main",
        source_repository="https://github.com/GoldJohnKing/z8-modfusion",
        license="AGPL-3.0-only",
        analysis_references=("docs/analysis/extbank-persistence.md",),
        evidence_ids=("device:0xF9CAEA98",),
    )

    if is_real_z8_build(context):
        state = prepare_real_z8_state(context)
        from z8aio.extbank import (
            ACQUIRE_BL_STUB_OFF,
            MOV_X0_XZR,
            PHOTO_ITEM_ENTRY_VA,
            TOGGLE_STUB_ARENA_OFF,
        )

        # Guard byte on DS 0x02001D76 header (idempotent read-verify; zero overlap with carrier repoints)
        guard_off = PHOTO_ITEM_ENTRY_VA - VA_BASE
        guard_hex = state.base[guard_off : guard_off + 4].hex()

        arena = state.spaf_relocated.units["arena"]
        stub_off = TOGGLE_STUB_ARENA_OFF + ACQUIRE_BL_STUB_OFF
        stub_va = arena.va + stub_off
        orig_bl = struct.unpack_from("<I", arena.data, stub_off)[0]

        return [
            Modification(
                modification_id="extbank.guard.ds_persistence",
                feature_id="extbank",
                target=TargetSpec(
                    method=LocatorMethod.SEMANTIC_SYMBOL.value,
                    symbol_id="settings.ds.photo_carrier_entry",
                    size=4,
                ),
                operation=ByteReplace(old_hex=guard_hex, new_hex=guard_hex),
                constraints=("capability:aarch64",),
                conflict_policy="TRANSFORM",
                provenance=prov,
                verification=("extbank-ds-stock-integrity",),
                effects=SemanticEffects(
                    reads=("settings.storage.entry_table",),
                    requires_persistence_of=("settings.storage.entry_table",),
                ),
                invariants=SemanticInvariants(
                    preserves=("settings.persistence", "settings.extbank.persistence"),
                    requires=("settings.persistence",),
                ),
                priority=46,
                tag="extbank-persistence-guard",
            ),
            Modification(
                modification_id="extbank.neutralize_toggle_stub",
                feature_id="extbank",
                target=TargetSpec.from_main_va(stub_va, 4),
                operation=InstructionPatch(
                    old_hex=struct.pack("<I", orig_bl).hex(),
                    new_hex=struct.pack("<I", MOV_X0_XZR).hex(),
                    old_asm="bl 0x41014524",
                    new_asm="mov x0, xzr",
                ),
                dependencies=("spaf.unit.arena",),
                constraints=("capability:aarch64",),
                conflict_policy="TRANSFORM",
                provenance=prov,
                verification=("extbank-toggle-stub-neutralized",),
                effects=SemanticEffects(
                    requires_persistence_of=("settings.storage.entry_table",),
                ),
                invariants=SemanticInvariants(preserves=("settings.extbank.persistence",)),
                priority=47,
                tag="extbank-neutralize-toggle-stub",
            ),
        ]

    return [
        Modification(
            modification_id="extbank.guard.ds_persistence",
            feature_id="extbank",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="settings.ds.photo_carrier_entry",
                size=4,
            ),
            operation=ByteReplace(
                old_hex="00000000",
                new_hex="00000000",
            ),
            constraints=("capability:aarch64",),
            conflict_policy="TRANSFORM",
            provenance=prov,
            verification=("extbank-ds-stock-integrity", "extbank-toggle-stub-neutralized"),
            effects=SemanticEffects(
                reads=("settings.storage.entry_table",),
                requires_persistence_of=("settings.storage.entry_table",),
            ),
            invariants=SemanticInvariants(
                preserves=("settings.persistence", "settings.extbank.persistence"),
                requires=("settings.persistence",),
            ),
            priority=46,
            tag="extbank-persistence-guard",
        )
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="extbank.persistence.reboot_roundtrip",
            feature_id="extbank",
            level=ValidationLevel.V4,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r31", "nikon-z8-c3.11-fenestra-r32"),
            fixture_type="emulator",
            scope_tags=("persistence",),
            assertions=("ds-0x0200054b-stock-storage", "toggle-stub-acquire-neutralized"),
        )
    ]
