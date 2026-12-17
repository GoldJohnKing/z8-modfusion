"""Tests for GlobalPlanner, Dependency DAGs, Semantic/Byte Conflict Resolution, and real modfusion.yaml."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.config import load_build_config
from framework.core.artifacts import FirmwareArtifact
from framework.core.context import BuildConfig, BuildContext
from framework.knowledge.locator import LocatorMethod
from framework.knowledge.profile import ProfileRegistry
from framework.knowledge.structures import KnowledgeBase
from framework.modification.models import (
    Modification,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import ByteReplace, IdentityUpdate
from framework.orchestrator import plan_firmware
from framework.planner.build_plan import GlobalPlanner, PlanningError
from framework.planner.conflicts import ConflictType
from framework.planner.dependencies import (
    DependencyError,
    ModificationDependencyPlanner,
)
from framework.planner.resolver import ConflictPolicyStore, ConflictResolutionError

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_context(profile_id: str = "nikon-z8-c3.11-fenestra-r32") -> BuildContext:
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    prof = reg.get(profile_id)
    kb = KnowledgeBase.load_for_profile(prof)
    cfg = BuildConfig(firmware_input=Path("synthetic.main"), profile=profile_id, repo_root=REPO_ROOT)
    art = FirmwareArtifact.from_bytes(b"\x00" * 64, filename="synthetic.main")
    return BuildContext(firmware=art, profile=prof, config=cfg, knowledge=kb, repo_root=REPO_ROOT)


def test_real_modfusion_yaml_generates_deterministic_build_plan():
    cfg = load_build_config(REPO_ROOT / "modfusion.yaml")
    _ctx, plan1, _ = plan_firmware(cfg)
    _ctx2, plan2, _ = plan_firmware(cfg)

    # Determinism (ADR-009)
    assert plan1.plan_sha256 == plan2.plan_sha256
    assert plan1.allocation_map_sha256 == plan2.allocation_map_sha256
    assert plan1.feature_order == plan2.feature_order

    # 3-party text resolver hook chain synthesized in exact order: card-wav -> spaf -> fenestra
    text_chain = next(c for c in plan1.hook_chains if c.hook_id == "hook.text.resolver_chain")
    assert [p.feature_id for p in text_chain.ordered_participants] == ["card-wav", "spaf", "fenestra"]

    # Zero-byte-overlap semantic conflict (spaf carrier vs extbank persistence) detected & resolved!
    sem_conflicts = [c for c in plan1.conflicts if c.conflict_type == ConflictType.SEMANTIC_CONFLICT]
    assert len(sem_conflicts) == 1
    assert sem_conflicts[0].symbol_id == "settings.storage.entry_table"
    skipped_ids = [s.modification.modification_id for s in plan1.skipped_steps()]
    assert "spaf.legacy.carrier_repoint" in skipped_ids

    # Terminal IdentityUpdate is ordered LAST
    assert plan1.steps[-1].modification.modification_id == "identity.terminal.stamp"


def test_unowned_byte_and_semantic_conflicts_fail_closed():
    ctx = _make_context()
    empty_store = ConflictPolicyStore()
    planner = GlobalPlanner(policy_store=empty_store)

    # 1) Unowned byte overlap fails closed
    m1 = Modification("m1", "feat_a", TargetSpec.from_file_offset(0x100, 4), ByteReplace("00000000", "11111111"))
    m2 = Modification("m2", "feat_b", TargetSpec.from_file_offset(0x102, 4), ByteReplace("00000000", "22222222"))
    with pytest.raises(ConflictResolutionError, match="UNOWNED CONFLICT"):
        planner.resolve(ctx, [m1, m2])

    # 2) Identical writes auto-resolve via IDENTICAL (R1)
    m3 = Modification("m3", "feat_a", TargetSpec.from_file_offset(0x200, 4), ByteReplace("00000000", "aaaaaaaa"))
    m4 = Modification("m4", "feat_b", TargetSpec.from_file_offset(0x200, 4), ByteReplace("00000000", "aaaaaaaa"))
    plan = planner.resolve(ctx, [m3, m4])
    assert len(plan.active_steps()) == 1
    assert len(plan.skipped_steps()) == 1

    # 3) Zero-byte-overlap semantic conflict fails closed without policy!
    s1 = Modification(
        "s1",
        "feat_x",
        TargetSpec.from_file_offset(0x300, 4),
        ByteReplace("00000000", "11111111"),
        effects=SemanticEffects(writes=("settings.storage.entry_table",)),
        invariants=SemanticInvariants(violates=("settings.persistence",)),
    )
    s2 = Modification(
        "s2",
        "feat_y",
        TargetSpec.from_file_offset(0x900, 4),
        ByteReplace("00000000", "22222222"),
        effects=SemanticEffects(requires_persistence_of=("settings.storage.entry_table",)),
        invariants=SemanticInvariants(preserves=("settings.persistence",)),
    )
    with pytest.raises(ConflictResolutionError, match="SEMANTIC_CONFLICT"):
        planner.resolve(ctx, [s1, s2])


def test_r3_registered_but_unimplemented_compose_fails_closed():
    """Spec Section 7.5: registered R3 policy with executor_implemented=False MUST fail closed."""
    ctx = _make_context()
    store = ConflictPolicyStore()
    store.load_yaml(REPO_ROOT / "policies" / "conflicts.yaml")
    planner = GlobalPlanner(policy_store=store)

    # Two features colliding on boot.bss_size_field (0x401680E8..0x401680F0, legacy R3)
    m1 = Modification(
        "bss.cw",
        "card-wav",
        TargetSpec(method=LocatorMethod.SEMANTIC_SYMBOL.value, symbol_id="boot.bss_size_field", size=8),
        ByteReplace("00" * 8, "0020000000000000"),
    )
    m2 = Modification(
        "bss.fen",
        "fenestra",
        TargetSpec(method=LocatorMethod.SEMANTIC_SYMBOL.value, symbol_id="boot.bss_size_field", size=8),
        ByteReplace("00" * 8, "0040000000000000"),
    )
    with pytest.raises(ConflictResolutionError, match="no implemented executor"):
        planner.resolve(ctx, [m1, m2])


def test_non_identity_feature_cannot_execute_identity_update():
    ctx = _make_context()
    planner = GlobalPlanner(policy_store=ConflictPolicyStore())
    bad = Modification(
        "rogue.id",
        "card-wav",
        TargetSpec(method=LocatorMethod.SEMANTIC_SYMBOL.value, symbol_id="identity.build_id", size=4),
        IdentityUpdate(firmware_version="05.01.p1"),
    )
    with pytest.raises(PlanningError, match="only permitted for the identity module"):
        planner.resolve(ctx, [bad])


def test_modification_dependency_cycle_detection():
    dag = ModificationDependencyPlanner()
    a = Modification("a", "f1", TargetSpec.from_file_offset(0x10, 4), ByteReplace("00" * 4, "11" * 4), dependencies=("b",))
    b = Modification("b", "f1", TargetSpec.from_file_offset(0x20, 4), ByteReplace("00" * 4, "22" * 4), dependencies=("a",))
    with pytest.raises(DependencyError, match="cyclic"):
        dag.sort([a, b])
