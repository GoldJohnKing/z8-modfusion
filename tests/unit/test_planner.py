"""Unit tests for Stage 5.4: Dependency DAG, after_all_writes, GlobalPlanner, all 6 locators, determinism."""

from __future__ import annotations

import random
import struct
from pathlib import Path

import pytest

from framework.conflict import (
    BaseWriteInterval,
    ConflictCheckKind,
    ConflictPolicyStore,
    ConflictResolutionError,
    ConflictResolutionRecord,
    ConflictStrategy,
)
from framework.core.artifacts import (
    Address,
    AddressSpace,
    ConflictClassification,
    EvidenceStatus,
    FirmwareArtifact,
    ModificationSourceType,
)
from framework.core.context import BuildConfig, BuildContext
from framework.core.ids import sha256_bytes
from framework.dependency.types import DependencyEdge, DependencyType
from framework.knowledge import (
    KnowledgeBase,
    LocatorError,
    LocatorMethod,
    ProfileRegistry,
    SemanticSymbol,
    SymbolAddress,
    SymbolKind,
)
from framework.modification import (
    ByteWrite,
    CodeInjection,
    FirmwareIdentityModification,
    InstructionPatch,
    Modification,
    StructureFieldModification,
    TargetSpec,
)
from framework.planner import (
    DependencyError,
    GlobalPlanner,
    ModificationDependencyPlanner,
    PlanningError,
    StepDisposition,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"
VA_BASE = 0x40160000


def _make_context(
    *,
    profile_id: str = "nikon-z8-c3.11-fenestra-r32",
    base_image: bytes | None = None,
    conflict_overrides: dict[str, str] | None = None,
) -> BuildContext:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    profile = reg.get(profile_id)
    kb = KnowledgeBase.load_for_profile(profile)
    art = (
        FirmwareArtifact.from_bytes(base_image, filename="test_main.bi", container_format="raw-main")
        if base_image is not None
        else FirmwareArtifact(
            artifact_id="planned:test",
            filename="test.bin",
            sha256="a" * 64,
            size=0,
            container_format="planned",
        )
    )
    cfg = BuildConfig(
        firmware_input=Path("test.bin"),
        profile=profile_id,
        conflict_overrides=dict(conflict_overrides or {}),
        repo_root=REPO_ROOT,
    )
    return BuildContext(
        firmware=art,
        profile=profile,
        config=cfg,
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=base_image,
    )


# ---------------------------------------------------------------------------
# 1. Dependency DAG: Ordering, Cycle Rejection, MUTUAL_EXCLUSION, after_all_writes
# ---------------------------------------------------------------------------


def test_modification_dag_ordering_cycle_mutual_exclusion_and_after_all_writes() -> None:
    dag = ModificationDependencyPlanner()

    m_first = Modification(
        modification_id="m:first",
        feature_id="f_b",
        priority=50,
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=ByteWrite("00000000", "11111111"),
    )
    m_second = Modification(
        modification_id="m:second",
        feature_id="f_a",
        priority=10,
        dependencies=("m:first",),
        target=TargetSpec.from_file_offset(0x110, 4),
        operation=ByteWrite("00000000", "22222222"),
    )
    # Non-identity modification with explicit after_all_writes=True must STILL run last!
    m_terminal = Modification(
        modification_id="m:aaa_terminal",
        feature_id="f_0",
        priority=1,
        after_all_writes=True,
        target=TargetSpec.from_file_offset(0x120, 4),
        operation=ByteWrite("00000000", "33333333"),
    )

    ordered = dag.sort([m_terminal, m_second, m_first])
    assert [m.modification_id for m in ordered] == ["m:first", "m:second", "m:aaa_terminal"]

    # Normal modification depending on an after_all_writes modification -> cycle rejected!
    m_bad_dep = Modification(
        modification_id="m:bad_dep",
        feature_id="f_c",
        dependencies=("m:aaa_terminal",),
        target=TargetSpec.from_file_offset(0x130, 4),
        operation=ByteWrite("00000000", "44444444"),
    )
    with pytest.raises(DependencyError, match="cyclic modification dependency"):
        dag.sort([m_bad_dep, m_terminal])

    # Explicit 2-node cycle rejected deterministically
    c_a = Modification(
        modification_id="m:cyc_a",
        feature_id="f",
        dependencies=("m:cyc_b",),
        target=TargetSpec.from_file_offset(0x140, 4),
        operation=ByteWrite("00000000", "11111111"),
    )
    c_b = Modification(
        modification_id="m:cyc_b",
        feature_id="f",
        dependencies=("m:cyc_a",),
        target=TargetSpec.from_file_offset(0x150, 4),
        operation=ByteWrite("00000000", "22222222"),
    )
    with pytest.raises(DependencyError, match=r"\['m:cyc_a', 'm:cyc_b'\]"):
        dag.sort([c_b, c_a])

    # MUTUAL_EXCLUSION via DependencyEdge rejected
    excl_edge = DependencyEdge(
        source="f_a",
        target="f_b",
        dep_type=DependencyType.MUTUAL_EXCLUSION,
        reason="incompatible features",
    )
    with pytest.raises(DependencyError, match="MUTUAL_EXCLUSION"):
        dag.sort([m_first, m_second], dependency_edges=[excl_edge])


# ---------------------------------------------------------------------------
# 2. All 6 TargetLocator Paths Wired Through GlobalPlanner
# ---------------------------------------------------------------------------


def test_global_planner_wires_all_6_target_locator_methods_with_preimage_checks() -> None:
    img = bytearray(0x2000)
    # 1) EXACT_ADDRESS @ 0x100
    img[0x100:0x104] = bytes.fromhex("00008052")
    # 2) SEMANTIC_SYMBOL @ 0x300 (ret)
    img[0x300:0x304] = bytes.fromhex("c0035fd6")
    # 3) BYTE_SIGNATURE @ 0x400
    sig = b"\xDE\xAD\xBE\xEF\x11\x22\x33\x44"
    img[0x400:0x408] = sig
    # 4) INSTRUCTION_PATTERN @ 0x600: mov w1, #7; ret
    ins_bytes = struct.pack("<II", 0x528000E1, 0xD65F03C0)
    img[0x600:0x608] = ins_bytes
    # 5) CONTROL_FLOW: caller @ 0x200 has bl -> 0x300 at 0x208
    bl_word = 0x94000000 | ((0x300 - 0x208) // 4)
    struct.pack_into("<I", img, 0x208, bl_word)
    # 6) STRUCTURE_FIELD: table @ 0x700, entry 1, field storage_ptr (+0x08, 8 B) -> offset 0x720
    field_bytes = struct.pack("<Q", 0xA03D49D04)
    img[0x720:0x728] = field_bytes

    ctx = _make_context(base_image=bytes(img))
    r32_id = ctx.profile.profile_id
    ctx.knowledge.symbols.register(
        SemanticSymbol(
            symbol_id="test.sym.callee",
            kind=SymbolKind.FUNCTION,
            description="callee",
            addresses={
                r32_id: SymbolAddress(
                    profile_id=r32_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x300),
                    size=4,
                    expected_bytes_hex="c0035fd6",
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )
    ctx.knowledge.symbols.register(
        SemanticSymbol(
            symbol_id="test.sym.caller",
            kind=SymbolKind.FUNCTION,
            description="caller",
            addresses={
                r32_id: SymbolAddress(
                    profile_id=r32_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x200),
                    size=4,
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )
    ctx.knowledge.symbols.register(
        SemanticSymbol(
            symbol_id="test.sym.ds_table",
            kind=SymbolKind.TABLE,
            description="synthetic ds table",
            addresses={
                r32_id: SymbolAddress(
                    profile_id=r32_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x700),
                    size=24,
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )

    # Note: CONTROL_FLOW resolves to 0x300 (same as test.sym.callee), so test it cleanly in a second plan
    # or at a distinct callee so all 6 resolve with zero conflict! Let's add a second callee @ 0x340.
    img[0x340:0x344] = bytes.fromhex("1f2003d5")  # nop
    bl_word_2 = 0x94000000 | ((0x340 - 0x20C) // 4)
    struct.pack_into("<I", img, 0x20C, bl_word_2)
    ctx.base_image = bytes(img)
    ctx.knowledge.symbols.register(
        SemanticSymbol(
            symbol_id="test.sym.cf_target",
            kind=SymbolKind.FUNCTION,
            description="cf target",
            addresses={
                r32_id: SymbolAddress(
                    profile_id=r32_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x340),
                    size=4,
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )

    mods = [
        # 1) EXACT_ADDRESS
        Modification(
            modification_id="m:1_exact",
            feature_id="f1",
            target=TargetSpec.from_file_offset(0x100, 4, expected_preimage_hex="00008052"),
            operation=ByteWrite("00008052", "1f2003d5"),
        ),
        # 2) SEMANTIC_SYMBOL
        Modification(
            modification_id="m:2_symbol",
            feature_id="f2",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="test.sym.callee",
                size=4,
                expected_preimage_hex="c0035fd6",
            ),
            operation=InstructionPatch("c0035fd6", "1f2003d5"),
        ),
        # 3) BYTE_SIGNATURE (with expected_preimage_hex & expected_preimage_sha256)
        Modification(
            modification_id="m:3_bytesig",
            feature_id="f3",
            target=TargetSpec(
                method=LocatorMethod.BYTE_SIGNATURE.value,
                byte_pattern_hex=sig.hex(),
                size=8,
                expected_preimage_hex=sig.hex(),
                expected_preimage_sha256=sha256_bytes(sig),
            ),
            operation=ByteWrite(sig.hex(), "00" * 8),
        ),
        # 4) INSTRUCTION_PATTERN
        Modification(
            modification_id="m:4_insnpat",
            feature_id="f4",
            target=TargetSpec(
                method=LocatorMethod.INSTRUCTION_PATTERN.value,
                instruction_pattern=(("mov", "w1, #7"), ("ret", "")),
                search_range=(0x580, 0x680),
                size=8,
                expected_preimage_hex=ins_bytes.hex(),
            ),
            operation=InstructionPatch(ins_bytes.hex(), "1f2003d5c0035fd6"),
        ),
        # 5) CONTROL_FLOW
        Modification(
            modification_id="m:5_ctrlflow",
            feature_id="f5",
            target=TargetSpec(
                method=LocatorMethod.CONTROL_FLOW.value,
                caller_symbol_id="test.sym.caller",
                expected_target_symbol_id="test.sym.cf_target",
                scan_bytes=0x40,
                size=4,
                expected_preimage_hex="1f2003d5",
            ),
            operation=InstructionPatch("1f2003d5", "c0035fd6"),
        ),
        # 6) STRUCTURE_FIELD
        Modification(
            modification_id="m:6_structfield",
            feature_id="f6",
            target=TargetSpec(
                method=LocatorMethod.STRUCTURE_FIELD.value,
                structure_id="nikon.ds.item_entry",
                field_name="storage_ptr",
                entry_index=1,
                symbol_id="test.sym.ds_table",
                size=8,
                expected_preimage_hex=field_bytes.hex(),
            ),
            operation=StructureFieldModification(
                structure_id="nikon.ds.item_entry",
                field_name="storage_ptr",
                entry_index=1,
                old_hex=field_bytes.hex(),
                new_hex="00" * 8,
            ),
        ),
    ]

    planner = GlobalPlanner(policy_store=ConflictPolicyStore())
    plan = planner.resolve(ctx, mods)
    by_mid = {s.modification.modification_id: s for s in plan.steps}
    assert len(plan.active_steps()) == 6
    assert by_mid["m:1_exact"].resolved_target.offset == 0x100  # type: ignore[union-attr]
    assert by_mid["m:1_exact"].resolved_target.locator_method == LocatorMethod.EXACT_ADDRESS.value  # type: ignore[union-attr]
    assert by_mid["m:2_symbol"].resolved_target.offset == 0x300  # type: ignore[union-attr]
    assert by_mid["m:2_symbol"].resolved_target.locator_method == LocatorMethod.SEMANTIC_SYMBOL.value  # type: ignore[union-attr]
    assert by_mid["m:3_bytesig"].resolved_target.offset == 0x400  # type: ignore[union-attr]
    assert by_mid["m:3_bytesig"].resolved_target.locator_method == LocatorMethod.BYTE_SIGNATURE.value  # type: ignore[union-attr]
    assert by_mid["m:4_insnpat"].resolved_target.offset == 0x600  # type: ignore[union-attr]
    assert by_mid["m:4_insnpat"].resolved_target.locator_method == LocatorMethod.INSTRUCTION_PATTERN.value  # type: ignore[union-attr]
    assert by_mid["m:5_ctrlflow"].resolved_target.offset == 0x340  # type: ignore[union-attr]
    assert by_mid["m:5_ctrlflow"].resolved_target.locator_method == LocatorMethod.CONTROL_FLOW.value  # type: ignore[union-attr]
    assert by_mid["m:6_structfield"].resolved_target.offset == 0x720  # type: ignore[union-attr]
    assert by_mid["m:6_structfield"].resolved_target.locator_method == LocatorMethod.STRUCTURE_FIELD.value  # type: ignore[union-attr]

    # BYTE_SIGNATURE MUST verify expected_preimage_hex and fail closed on mismatch!
    bad_sig_mod = Modification(
        modification_id="m:bad_sig",
        feature_id="f3",
        target=TargetSpec(
            method=LocatorMethod.BYTE_SIGNATURE.value,
            byte_pattern_hex=sig.hex(),
            size=8,
            expected_preimage_hex="00" * 8,
        ),
        operation=ByteWrite("00" * 8, "11" * 8),
    )
    with pytest.raises(LocatorError, match="preimage mismatch"):
        planner.resolve(ctx, [bad_sig_mod])


# ---------------------------------------------------------------------------
# 3. SUPERSEDED_BY_INTEGRATION, Embedded/Base/Identical Dispositions & Protected Regions
# ---------------------------------------------------------------------------


def test_superseded_embedded_identical_base_dispositions_and_protected_regions() -> None:
    ctx = _make_context()
    store = ConflictPolicyStore()
    store.load_yaml(REPO_ROOT / "policies" / "conflicts.yaml")
    planner = GlobalPlanner(policy_store=store)

    # Original SPAF unit in 0x401A0000 collides with Fenestra base, but is SUPERSEDED by integration!
    orig_spaf = Modification(
        modification_id="mod:spaf.core.orig",
        feature_id="spaf.single_point_subject_detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        target=TargetSpec.from_main_va(0x401A0000, 16),
        operation=ByteWrite("00" * 16, "11" * 16),
    )
    int_spaf = Modification(
        modification_id="mod:int.spaf_reloc.core",
        feature_id="integration.spaf_relocation",
        source_type=ModificationSourceType.INTEGRATION_DERIVED,
        supersedes=("mod:spaf.core.orig",),
        target=TargetSpec(),
        operation=CodeInjection(resource_id="spaf.core", code_hex="1f2003d5" * 4, alignment=0x1000),
    )
    # Embedded NFP upstream modification -> SKIP_EMBEDDED
    nfp_mod = Modification(
        modification_id="mod:nfp.video",
        feature_id="nfp.video_recording",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        capability_ids=("nfp.video_recording",),
        target=TargetSpec.from_main_va(0x40F3E78C, 4),
        operation=ByteWrite("00000000", "11111111"),
    )
    # Two strictly identical writes -> one APPLY, one SKIP_IDENTICAL
    ident_a = Modification(
        modification_id="mod:ident.a",
        feature_id="feat.a",
        target=TargetSpec.from_file_offset(0x2000, 4),
        operation=ByteWrite("11223344", "55667788"),
    )
    ident_b = Modification(
        modification_id="mod:ident.b",
        feature_id="feat.b",
        target=TargetSpec.from_file_offset(0x2000, 4),
        operation=ByteWrite("11223344", "55667788"),
    )
    # Authorized FirmwareIdentityModification (allowed on protected regions & runs last!)
    id_mod = Modification(
        modification_id="mod:identity.stamp",
        feature_id="custom.any_identity_provider",  # proves NO hardcoded feature_id check!
        source_type=ModificationSourceType.MODFUSION_NATIVE,
        target=TargetSpec(
            method=LocatorMethod.SEMANTIC_SYMBOL.value,
            symbol_id="identity.build_id",
            size=4,
        ),
        operation=FirmwareIdentityModification(firmware_version="05.01.p1"),
    )
    # Base-included modification record -> APPLIED_IN_BASE
    base_fen = Modification(
        modification_id="mod:base.fenestra_display",
        feature_id="fenestra.pure_el1",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        target=TargetSpec.from_main_va(0x401A0000, 0x100),
        operation=ByteWrite("00" * 4, "aa" * 4),
    )

    plan = planner.resolve(
        ctx,
        [orig_spaf, int_spaf, nfp_mod, ident_a, ident_b, id_mod],
        base_intervals=[
            BaseWriteInterval(
                interval_id="fen.display",
                owner_feature="fenestra.pure_el1",
                address_space=AddressSpace.MAIN_VA.value,
                offset_start=0x401A0000,
                offset_end=0x401E6000,
            )
        ],
        base_modifications=[base_fen],
    )

    step_by_id = {s.modification.modification_id: s for s in plan.steps}
    assert step_by_id["mod:base.fenestra_display"].disposition == StepDisposition.APPLIED_IN_BASE.value
    assert step_by_id["mod:spaf.core.orig"].disposition == StepDisposition.SKIP_SUPERSEDED.value
    assert "SUPERSEDED_BY_INTEGRATION" in step_by_id["mod:spaf.core.orig"].disposition_reason
    assert step_by_id["mod:spaf.core.orig"].superseded_by == ("mod:int.spaf_reloc.core",)
    assert step_by_id["mod:nfp.video"].disposition == StepDisposition.SKIP_EMBEDDED.value
    assert step_by_id["mod:ident.a"].disposition == StepDisposition.APPLY.value
    assert step_by_id["mod:ident.b"].disposition == StepDisposition.SKIP_IDENTICAL.value
    assert step_by_id["mod:int.spaf_reloc.core"].disposition == StepDisposition.APPLY.value
    assert step_by_id["mod:int.spaf_reloc.core"].allocation is not None
    assert step_by_id["mod:int.spaf_reloc.core"].allocation.va == 0x40A32000
    assert step_by_id["mod:identity.stamp"].disposition == StepDisposition.APPLY.value
    # after_all_writes identity runs last among active steps!
    assert plan.active_steps()[-1].modification.modification_id == "mod:identity.stamp"

    # Unauthorized non-identity write to FKB PROTECTED region (identity.build_id) -> PlanningError!
    rogue_mod = Modification(
        modification_id="mod:rogue.build_id",
        feature_id="rogue.feature",
        target=TargetSpec.from_main_va(0x401FE060, 4),
        operation=ByteWrite("00000000", "deadbeef"),
    )
    with pytest.raises(PlanningError, match="PROTECTED region"):
        planner.resolve(ctx, [rogue_mod])

    # Unresolved base_interval overlap fails closed via ConflictResolver!
    overlay_hit_base = Modification(
        modification_id="mod:hit_base",
        feature_id="unregistered.overlay",
        target=TargetSpec.from_main_va(0x40250000, 4),
        operation=ByteWrite("00000000", "11223344"),
    )
    with pytest.raises(ConflictResolutionError, match="BASE_OVERLAY_INCOMPATIBILITY"):
        planner.resolve(
            ctx,
            [overlay_hit_base],
            base_intervals=[
                BaseWriteInterval(
                    interval_id="fen.custom_site",
                    owner_feature="fenestra.pure_el1",
                    address_space=AddressSpace.MAIN_VA.value,
                    offset_start=0x40250000,
                    offset_end=0x40250004,
                )
            ],
        )


# ---------------------------------------------------------------------------
# 4. Deterministic plan_sha256 Across Shuffled Inputs
# ---------------------------------------------------------------------------


def test_global_planner_deterministic_plan_sha256_across_shuffled_inputs() -> None:
    ctx = _make_context()
    store = ConflictPolicyStore()
    store.add(
        ConflictResolutionRecord(
            conflict_id="override.shared.site",
            check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
            classification=ConflictClassification.COMPOSABLE,
            participants=("feat.alpha", "feat.beta"),
            strategy=ConflictStrategy.OVERRIDE,
            action="feat.alpha wins shared site",
            site_va_start=VA_BASE + 0x5000,
            site_va_end=VA_BASE + 0x5004,
            winner_feature="feat.alpha",
            drop_features=("feat.beta",),
        )
    )
    planner = GlobalPlanner(policy_store=store)

    mods = [
        Modification(
            modification_id="mod:01.base_write",
            feature_id="feat.alpha",
            target=TargetSpec.from_file_offset(0x5000, 4),
            operation=ByteWrite("00000000", "11111111"),
        ),
        Modification(
            modification_id="mod:02.overridden",
            feature_id="feat.beta",
            target=TargetSpec.from_file_offset(0x5000, 4),
            operation=ByteWrite("00000000", "22222222"),
        ),
        Modification(
            modification_id="mod:03.dep_child",
            feature_id="feat.gamma",
            dependencies=("mod:01.base_write",),
            target=TargetSpec.from_file_offset(0x5100, 4),
            operation=ByteWrite("00000000", "33333333"),
        ),
        Modification(
            modification_id="mod:04.cave_core",
            feature_id="integration.spaf_relocation",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            target=TargetSpec(),
            operation=CodeInjection("spaf.core", "1f2003d5" * 16),
        ),
        Modification(
            modification_id="mod:05.cave_arena",
            feature_id="integration.spaf_relocation",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            target=TargetSpec(),
            operation=CodeInjection("spaf.arena", "1f2003d5" * 32),
        ),
        Modification(
            modification_id="mod:06.terminal",
            feature_id="native.identity",
            after_all_writes=True,
            target=TargetSpec(),
            operation=FirmwareIdentityModification(firmware_version="05.01.p1"),
        ),
    ]

    baseline = planner.resolve(ctx, mods)
    rng = random.Random(20261218)
    for _ in range(8):
        shuffled = list(mods)
        rng.shuffle(shuffled)
        candidate = planner.resolve(ctx, shuffled)
        assert candidate.plan_sha256 == baseline.plan_sha256
        assert candidate.plan_id == baseline.plan_id
        assert [s.modification.modification_id for s in candidate.steps] == [
            s.modification.modification_id for s in baseline.steps
        ]
        assert [s.disposition for s in candidate.steps] == [s.disposition for s in baseline.steps]
