"""Tests for Modification models, 11 Operations serialization, and FeatureManager."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.modification.manifest import FeatureManager
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import (
    BranchRelocation,
    ByteReplace,
    CodeInjection,
    CompositeOperation,
    DataReplace,
    HookInstall,
    IdentityUpdate,
    InstructionPatch,
    ResourceAppend,
    StructureTransform,
    TableTransform,
    operation_from_dict,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_all_eleven_operations_roundtrip_serialization():
    ops = [
        ByteReplace(old_hex="01020304", new_hex="05060708"),
        InstructionPatch(old_hex="1f2003d5", new_hex="c0035fd6", old_asm="nop", new_asm="ret"),
        HookInstall(hook_id="h1", mode="PRE", handler_name="fn_a", priority=50, trampoline_va=0x40A36000),
        CodeInjection(resource_id="res1", code_hex="1f2003d5c0035fd6", alignment=16),
        BranchRelocation(source_va=0x4032E130, old_target_va=0x401EC618, new_target_va=0x44F6D0F8),
        DataReplace(payload_id="744:v4", size=16, old_sha256="a" * 64, new_sha256="b" * 64),
        StructureTransform(structure_id="nikon.ds.item_entry", field_name="storage_ptr", old_hex="00" * 8, new_hex="11" * 8),
        TableTransform(table_id="menu.rows", action="rebuild", old_hex="00000000", new_hex="01000000"),
        ResourceAppend(resource_id="tail.unit", data_hex="deadbeef", target_offset=0x4E05000),
        IdentityUpdate(firmware_version="05.01.p1"),
        CompositeOperation(
            operations=(
                ByteReplace(old_hex="00", new_hex="01"),
                InstructionPatch(old_hex="1f2003d5", new_hex="c0035fd6"),
            ),
            description="atomic pair",
        ),
    ]
    for idx, op in enumerate(ops):
        rebuilt = operation_from_dict(op.to_dict())
        assert rebuilt == op

        mod = Modification(
            modification_id=f"test.mod.{idx}",
            feature_id="test-feature",
            target=TargetSpec.from_file_offset(0x100, 4),
            operation=op,
            dependencies=(),
            constraints=("capability:aarch64",),
            conflict_policy="REJECT",
            provenance=Provenance(source_project="test", source_revision="deadbeef"),
            verification=("preimage-check",),
            effects=SemanticEffects(reads=("r1",), writes=("w1",)),
            invariants=SemanticInvariants(preserves=("inv1",)),
        )
        as_json = mod.to_json()
        restored = Modification.from_json(as_json)
        assert restored == mod


def test_operation_validation_guards():
    with pytest.raises(ValueError, match="equal-length"):
        ByteReplace(old_hex="0102", new_hex="010203")
    with pytest.raises(ValueError, match="multiple of 4"):
        InstructionPatch(old_hex="0102", new_hex="0304", architecture="aarch64")
    with pytest.raises(ValueError, match="at least one"):
        CompositeOperation(operations=())


def test_feature_manager_discovers_all_migrated_features():
    fm = FeatureManager(REPO_ROOT / "features")
    ids = {m.feature_id for m in fm.list_features()}
    assert ids == {"card-wav", "extbank", "fenestra", "identity", "models", "nfp", "spaf"}

    for fid in ids:
        gen = fm.load_generator(fid)
        assert hasattr(gen, "generate")
        assert hasattr(gen, "identify")


def test_orchestrator_has_zero_hardcoded_feature_names():
    """Spec Section 15.1 invariant: orchestrator MUST NOT hardcode concrete feature names."""
    src = (REPO_ROOT / "framework" / "orchestrator.py").read_text(encoding="utf-8").lower()
    for forbidden in ("spaf", "card-wav", "cardwav", "extbank", "fenestra", "cwburst", "liveguard"):
        assert forbidden not in src, f"orchestrator.py must not hardcode feature name {forbidden!r}"
