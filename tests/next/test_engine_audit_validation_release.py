"""End-to-end tests for PatchEngine, Transaction, Audit, Validation, Provenance, Release, and Adapters."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from adapters.base import AdapterInput
from adapters.binary_patch import BinaryPatchAdapter
from adapters.legacy import LegacyWriteSetAdapter, compare_binary_images
from framework.audit.engine import AuditEngine, AuditError
from framework.core.artifacts import LicenseStatus
from framework.core.context import (
    BuildConfig,
    FeatureSelectionConfig,
    ReleaseConfig,
    ValidationConfig,
)
from framework.core.ids import compute_build_id, sha256_bytes
from framework.engine.writeset import PreimageError, Write
from framework.knowledge.locator import LocatorMethod
from framework.modification.manifest import (
    FeatureManager,
    FeatureManifest,
    FeatureSource,
)
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    ByteReplace,
    CodeInjection,
    CompositeOperation,
    HookInstall,
    IdentityUpdate,
    InstructionPatch,
)
from framework.orchestrator import build_firmware
from framework.planner.resolver import ConflictPolicyStore
from framework.validation.engine import ValidationEngine
from framework.validation.models import TestSpec, ValidationLevel, ValidationStatus

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_synthetic_z8_image() -> bytes:
    """Create a 0x900000-byte synthetic Z8 image covering zero cave (0x40A32000 -> off 0x8D2000) and build_id (0x9E060)."""
    img = bytearray(0x900000)
    # Stock-like movz x9,#0xac48 at 0x4032E130 (off 0x1CE130)
    struct.pack_into("<I", img, 0x1CE130, 0xD2958909)
    # Stock-like movz x8,#0xcd5c at 0x4032E134 (off 0x1CE134)
    struct.pack_into("<I", img, 0x1CE134, 0xD299AB88)
    return bytes(img)


class _SyntheticDemoGenerator:
    def __init__(self, mods: list[Modification]) -> None:
        self._mods = mods

    def identify(self, context) -> bool:
        return True

    def describe(self, context):
        return None

    def generate(self, context) -> list[Modification]:
        return list(self._mods)

    def validate(self, context, result) -> list:
        return []

    def get_tests(self) -> list[TestSpec]:
        return [
            TestSpec("demo.hook.check", "demo-hook", ValidationLevel.V2, scope_tags=("hook",)),
            TestSpec("demo.model.check", "demo-hook", ValidationLevel.V1, scope_tags=("model-payload",)),
        ]


def test_end_to_end_transactional_build_audit_validation_provenance_and_determinism(tmp_path):
    base = _make_synthetic_z8_image()
    base_sha = sha256_bytes(base)

    fm = FeatureManager(tmp_path / "empty_features")
    demo_manifest = FeatureManifest(
        schema="modfusion-feature/v1",
        feature_id="demo-hook",
        name="Demo Hook Feature",
        version="1.0.0",
        category="test",
        source=FeatureSource(
            repository="https://example.invalid/demo",
            revision="abc1234",
            license="GPL-3.0-only",
            redistribution_status=LicenseStatus.REDISTRIBUTABLE,
        ),
        compatible_profiles=("nikon-z8-c3.11-fenestra-r32",),
    )
    id_manifest = FeatureManifest(
        schema="modfusion-feature/v1",
        feature_id="identity",
        name="Identity",
        version="1.0.0",
        category="identity",
        source=FeatureSource(
            repository="https://example.invalid/id",
            revision="main",
            license="AGPL-3.0-only",
            redistribution_status=LicenseStatus.REDISTRIBUTABLE,
        ),
    )

    # Valid ARM64 code: nop; ret (0xD503201F, 0xD65F03C0)
    code_hex = "1f2003d5c0035fd6"
    demo_mods = [
        Modification(
            modification_id="demo.code.cave",
            feature_id="demo-hook",
            target=TargetSpec.from_file_offset(0x8D2000, 8),
            operation=CodeInjection(
                resource_id="demo-cave-unit",
                code_hex=code_hex,
                alignment=16,
                preferred_va=0x40A32000,
            ),
            provenance=Provenance(source_project="demo-hook", source_revision="abc1234", evidence_ids=("ev:1",)),
            tag="demo-cave",
        ),
        Modification(
            modification_id="demo.hook.entry",
            feature_id="demo-hook",
            target=TargetSpec.from_file_offset(0x1CE130, 4, expected_preimage_hex="098995d2"),
            operation=HookInstall(
                hook_id="demo.text.hook",
                mode="PRE",
                handler_name="demo_handler",
                priority=100,
                trampoline_va=0x40A32000,
                old_instruction_hex="098995d2",
            ),
            dependencies=("demo.code.cave",),
            provenance=Provenance(source_project="demo-hook", source_revision="abc1234", evidence_ids=("ev:2",)),
            tag="demo-entry-hook",
        ),
    ]
    id_mods = [
        Modification(
            modification_id="identity.stamp",
            feature_id="identity",
            target=TargetSpec(method=LocatorMethod.SEMANTIC_SYMBOL.value, symbol_id="identity.build_id", size=4),
            operation=IdentityUpdate(
                firmware_version="05.01.p1",
                stamp_build_id=True,
                stamp_tail_banner=True,
                guard_crc16_neighborhood=False,
            ),
            provenance=Provenance(source_project="z8-modfusion", source_revision="main"),
            priority=1000,
            tag="identity:terminal",
        )
    ]

    fm.register_manifest(demo_manifest, _SyntheticDemoGenerator(demo_mods))
    fm.register_manifest(id_manifest, _SyntheticDemoGenerator(id_mods))

    # 1) Dry-run commits NOTHING to disk
    dry_out = tmp_path / "dry_out"
    dry_cfg = BuildConfig(
        firmware_input=Path("synth.main"),
        profile="nikon-z8-c3.11-fenestra-r32",
        features={
            "demo-hook": FeatureSelectionConfig("demo-hook", True),
            "identity": FeatureSelectionConfig("identity", True),
        },
        validation=ValidationConfig(profile="release"),
        release=ReleaseConfig(output=dry_out, include_report=True),
        dry_run=True,
        repo_root=REPO_ROOT,
    )
    dry_res = build_firmware(
        dry_cfg,
        base_image=base,
        feature_manager=fm,
        policy_store=ConflictPolicyStore(),
        deterministic_timestamp="2026-12-17T00:00:00Z",
    )
    assert dry_res.dry_run is True
    assert not dry_out.exists()
    assert dry_res.manifest is not None and dry_res.manifest.status == "DRY_RUN_VERIFIED"

    # 2) Real build #1 and #2 -> bit-for-bit deterministic!
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    cfg1 = BuildConfig(
        firmware_input=Path("synth.main"),
        profile="nikon-z8-c3.11-fenestra-r32",
        features=dry_cfg.features,
        validation=ValidationConfig(profile="release"),
        release=ReleaseConfig(output=out1, include_report=True),
        dry_run=False,
        repo_root=REPO_ROOT,
    )
    cfg2 = BuildConfig(
        firmware_input=Path("synth.main"),
        profile="nikon-z8-c3.11-fenestra-r32",
        features=dry_cfg.features,
        validation=ValidationConfig(profile="release"),
        release=ReleaseConfig(output=out2, include_report=True),
        dry_run=False,
        repo_root=REPO_ROOT,
    )
    res1 = build_firmware(
        cfg1,
        base_image=base,
        feature_manager=fm,
        policy_store=ConflictPolicyStore(),
        deterministic_timestamp="2026-12-17T00:00:00Z",
    )
    res2 = build_firmware(
        cfg2,
        base_image=base,
        feature_manager=fm,
        policy_store=ConflictPolicyStore(),
        deterministic_timestamp="2026-12-17T00:00:00Z",
    )

    # Immutable base untouched
    assert sha256_bytes(base) == base_sha
    assert res1.output_image is not None and res2.output_image is not None
    assert res1.output_image == res2.output_image
    assert res1.build_id == compute_build_id(res1.output_image)
    assert compare_binary_images(res1.output_image, res2.output_image)["identical"] is True

    # Audit & Validation checks
    assert res1.audit_report is not None and res1.audit_report.passed is True
    assert res1.validation_report is not None and res1.validation_report.passed is True
    assert res1.validation_report.level_summary["v0"] == ValidationStatus.PASS.value
    assert res1.validation_report.level_summary["v1"] == ValidationStatus.PASS.value
    assert res1.validation_report.level_summary["v2"] == ValidationStatus.PASS.value
    # V3/V4/V5 honestly reported as NOT_TESTED!
    assert res1.validation_report.level_summary["v3"] == ValidationStatus.NOT_TESTED.value
    assert res1.validation_report.level_summary["v5"] == ValidationStatus.NOT_TESTED.value

    # Incremental test selection selects only hook test, not model-payload test
    ve = ValidationEngine()
    gen = fm.load_generator("demo-hook")
    selected = ve.select_tests_for_plan(res1.plan, gen.get_tests())
    assert [t.test_id for t in selected] == ["demo.hook.check"]

    # Provenance traceability for modified offset 0x1CE130 and injected code 0x8D2000
    assert res1.provenance_graph is not None
    hits_hook = res1.provenance_graph.trace_offset(0x1CE130)
    assert len(hits_hook) == 1
    assert hits_hook[0]["feature_id"] == "demo-hook"
    assert hits_hook[0]["modification_id"] == "demo.hook.entry"

    hits_cave = res1.provenance_graph.trace_offset(0x8D2000)
    assert len(hits_cave) == 1
    assert hits_cave[0]["modification_id"] == "demo.code.cave"

    # Artifacts written cleanly
    assert (out1 / "main.main").is_file()
    assert (out1 / "build-manifest.yaml").is_file()
    assert (out1 / "provenance-graph.json").is_file()
    assert (out1 / "audit-report.json").is_file()
    assert (out1 / "validation-report.json").is_file()


def test_audit_rejects_undeclared_writes_and_transaction_discards_on_failure(tmp_path):
    base = _make_synthetic_z8_image()
    fm = FeatureManager(tmp_path / "empty")
    m = FeatureManifest(
        schema="modfusion-feature/v1",
        feature_id="broken",
        name="Broken",
        version="1.0.0",
        category="test",
        source=FeatureSource(license="MIT", redistribution_status=LicenseStatus.REDISTRIBUTABLE),
    )
    # Composite operation where 2nd sub-op fails preimage -> entire op rolls back & no output dir created
    bad_mod = Modification(
        modification_id="broken.composite",
        feature_id="broken",
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=CompositeOperation(
            operations=(
                ByteReplace("00000000", "11223344"),
                InstructionPatch("deadbeef", "1f2003d5"),  # will fail preimage!
            )
        ),
    )
    fm.register_manifest(m, _SyntheticDemoGenerator([bad_mod]))
    out_dir = tmp_path / "should_not_exist"
    cfg = BuildConfig(
        firmware_input=Path("synth.main"),
        profile="nikon-z8-c3.11-fenestra-r32",
        features={"broken": FeatureSelectionConfig("broken", True)},
        release=ReleaseConfig(output=out_dir),
        repo_root=REPO_ROOT,
    )
    with pytest.raises(PreimageError):
        build_firmware(cfg, base_image=base, feature_manager=fm, policy_store=ConflictPolicyStore())
    assert not out_dir.exists()

    # Now test AuditEngine catches undeclared byte mutations directly
    ok_mod = Modification(
        modification_id="ok.byte",
        feature_id="broken",
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=ByteReplace("00000000", "11223344"),
    )
    fm2 = FeatureManager(tmp_path / "empty2")
    fm2.register_manifest(m, _SyntheticDemoGenerator([ok_mod]))
    from framework.engine.transaction import PatchEngine
    from framework.orchestrator import plan_firmware

    ctx, plan, _ = plan_firmware(cfg, base_image=base, feature_manager=fm2, policy_store=ConflictPolicyStore())
    tx = PatchEngine().execute(ctx, plan, dry_run=True)
    assert tx.working_image is not None
    # Secretly mutate an undeclared byte outside WriteSet
    tx.working_image[0x500] = 0xFF
    with pytest.raises(AuditError, match="undeclared"):
        AuditEngine().verify(tx, plan, fail_on_error=True)


def test_release_gate_separates_technical_status_from_license_redistribution(tmp_path):
    """Spec Section 19.5: UNKNOWN / PERMISSION_REQUIRED license MUST NOT auto-promote to redistributable."""
    base = _make_synthetic_z8_image()
    fm = FeatureManager(tmp_path / "empty")
    m = FeatureManifest(
        schema="modfusion-feature/v1",
        feature_id="proprietary-weights",
        name="Vendor Weights",
        version="1.0.0",
        category="models",
        source=FeatureSource(license="UNKNOWN", redistribution_status=LicenseStatus.UNKNOWN),
    )
    mod = Modification(
        modification_id="weights.1",
        feature_id="proprietary-weights",
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=ByteReplace("00000000", "aabbccdd"),
    )
    fm.register_manifest(m, _SyntheticDemoGenerator([mod]))
    cfg = BuildConfig(
        firmware_input=Path("synth.main"),
        profile="nikon-z8-c3.11-fenestra-r32",
        features={"proprietary-weights": FeatureSelectionConfig("proprietary-weights", True)},
        validation=ValidationConfig(profile="release"),
        release=ReleaseConfig(output=tmp_path / "out_lic"),
        dry_run=True,
        repo_root=REPO_ROOT,
    )
    res = build_firmware(cfg, base_image=base, feature_manager=fm, policy_store=ConflictPolicyStore())
    assert res.manifest is not None
    gate = res.manifest.gate
    assert gate.technical_build_status == "PASS"
    assert gate.license_status == "UNKNOWN_BLOCKED"
    assert gate.redistribution_status == "BLOCKED"


def test_legacy_and_binary_patch_adapters():
    from framework.core.artifacts import FirmwareArtifact
    from framework.core.context import BuildContext
    from framework.knowledge.profile import ProfileRegistry
    from framework.knowledge.structures import KnowledgeBase

    reg = ProfileRegistry(REPO_ROOT / "firmware")
    prof = reg.get("nikon-z8-c3.11-fenestra-r32")
    kb = KnowledgeBase.load_for_profile(prof)
    base = b"\x00" * 0x1000
    patched = bytearray(base)
    patched[0x200:0x204] = b"\x11\x22\x33\x44"
    patched.extend(b"\xAA\xBB\xCC\xDD")

    ctx = BuildContext(
        firmware=FirmwareArtifact.from_bytes(base, filename="base.main"),
        profile=prof,
        config=BuildConfig(firmware_input=Path("base.main"), profile=prof.profile_id),
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=base,
    )

    # LegacyWriteSetAdapter
    leg = LegacyWriteSetAdapter(
        source=AdapterInput(feature_id="old-mod", revision="v1.0", license="GPL-3.0-only"),
        writes=[Write(0x200, b"\x00\x00\x00\x00", b"\x11\x22\x33\x44", "old-mod", "patch1")],
    )
    lmods = leg.generate_modifications(ctx)
    assert len(lmods) == 1
    assert lmods[0].feature_id == "old-mod"
    assert lmods[0].provenance.source_revision == "v1.0"

    # BinaryPatchAdapter: wrong baseline hash fails closed
    bad_bp = BinaryPatchAdapter(
        source=AdapterInput(feature_id="ext-bin"),
        expected_baseline_sha256="f" * 64,
        patched_image=bytes(patched),
        upstream_tool_version="0.9",
    )
    with pytest.raises(RuntimeError, match="baseline sha256 mismatch"):
        bad_bp.generate_modifications(ctx)

    # Correct baseline hash exports both in-place diff and appended region
    ok_bp = BinaryPatchAdapter(
        source=AdapterInput(feature_id="ext-bin"),
        expected_baseline_sha256=sha256_bytes(base),
        patched_image=bytes(patched),
        upstream_tool_version="0.9",
    )
    bmods = ok_bp.generate_modifications(ctx)
    assert len(bmods) == 2
    assert bmods[0].operation.kind.value == "ByteReplace"
    assert bmods[1].operation.kind.value == "ResourceAppend"
