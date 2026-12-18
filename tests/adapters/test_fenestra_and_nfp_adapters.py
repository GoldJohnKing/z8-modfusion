"""Tests for Fenestra-Z8 Build Adapter and NikonFirmwarePatch Hybrid Adapter."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from adapters.common import assert_dir_unpolluted
from adapters.fenestra_z8 import (
    BASE_BUILD_ID,
    BASE_MAIN_SHA256,
    BASE_MAIN_SIZE,
    BASE_PACKAGE_SHA256,
    BASE_PROFILE_ID,
    EMBEDDED_NFP_CAPABILITIES,
    FENESTRA_PINNED_COMMIT,
    QEMU_YCX81_PINNED_COMMIT,
    FenestraZ8Adapter,
)
from adapters.nikon_firmware_patch import (
    NFP_PINNED_COMMIT,
    NFP_REF_PACKAGE_SHA256,
    NFP_TOOLKIT_ZIP_SHA256,
    NikonFirmwarePatchAdapter,
    verify_nfp_toolkit,
)
from framework.adapter.base import AdapterError, AdapterExecutionContext
from framework.adapter.contract import AdapterKind
from framework.adapter.registry import AdapterRegistry
from framework.artifact.store import ArtifactRole
from framework.capability.models import CapabilityResolutionStatus
from framework.capability.registry import CapabilityRegistry
from framework.core.artifacts import EvidenceStatus, ModificationSourceType
from framework.core.ids import sha256_bytes
from framework.modification.operations import ByteWrite

REPO_ROOT = Path(__file__).resolve().parents[2]
STOCK_PACKAGE_PATH = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"
STOCK_MAIN_PATH = REPO_ROOT / "build" / "inputs" / "stock_main.bi"


@pytest.fixture(scope="module")
def stock_main_bytes() -> bytes:
    return STOCK_MAIN_PATH.read_bytes()


def test_zero_z8aio_imports_in_fenestra_and_nfp_adapters() -> None:
    module_dirs = (
        REPO_ROOT / "adapters" / "fenestra_z8",
        REPO_ROOT / "adapters" / "nikon_firmware_patch",
    )
    checked = 0
    for mod_dir in module_dirs:
        for py_file in sorted(mod_dir.glob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not alias.name.startswith("z8aio"), (
                            f"{py_file} imports forbidden module {alias.name}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert not node.module.startswith("z8aio"), (
                        f"{py_file} imports from forbidden module {node.module}"
                    )
            checked += 1
    assert checked == 5


def test_adapter_registry_discovers_fenestra_and_nfp_contracts() -> None:
    registry = AdapterRegistry()
    discovered = registry.discover_contracts(REPO_ROOT / "adapters")
    by_id = {c.adapter_id: c for c in discovered}

    assert "fenestra_z8" in by_id
    assert "nikon_firmware_patch" in by_id

    fen = registry.get_contract("fenestra_z8")
    assert fen.adapter_type == AdapterKind.BUILD
    assert fen.version == "1.0.0"
    assert fen.upstream_id == "fenestra_z8"
    assert fen.upstream_revision == FENESTRA_PINNED_COMMIT
    assert fen.output_artifact_type == "intermediate_main"
    assert fen.output_firmware_profile == BASE_PROFILE_ID
    assert set(fen.provides_capabilities) == {"fenestra.pure_el1", "boot-copy-extended-40c00000"}
    assert fen.embeds_capabilities == EMBEDDED_NFP_CAPABILITIES
    assert len(fen.inputs) == 1
    assert fen.inputs[0].artifact_type == "stock_package"
    assert fen.inputs[0].required_firmware_profile == "nikon-z8-c3.11-stock"
    assert fen.inputs[0].accepted_state == "pristine_stock_only"
    assert set(fen.toolchains) == {
        "llvm-18.1.8-noble",
        "llvm-21.1.8-ubuntu",
        "msyh.ttc",
        "z8_qemu_ycx81",
    }

    nfp = registry.get_contract("nikon_firmware_patch")
    assert nfp.adapter_type == AdapterKind.HYBRID
    assert nfp.version == "1.0.0"
    assert nfp.upstream_id == "nikon_firmware_patch"
    assert nfp.upstream_revision == NFP_PINNED_COMMIT
    assert nfp.provides_capabilities == EMBEDDED_NFP_CAPABILITIES
    assert len(nfp.inputs) == 1
    assert nfp.inputs[0].artifact_type == "stock_package"


def test_capabilities_yaml_deduplication_via_capability_registry() -> None:
    cap_reg = CapabilityRegistry()
    cap_reg.load_from_yaml(REPO_ROOT / "adapters" / "fenestra_z8" / "capabilities.yaml")
    cap_reg.load_from_yaml(REPO_ROOT / "adapters" / "nikon_firmware_patch" / "capabilities.yaml")

    resolved = cap_reg.resolve_capabilities(
        EMBEDDED_NFP_CAPABILITIES,
        active_providers=("fenestra_z8", "nikon_firmware_patch"),
        active_upstreams={
            "fenestra_z8": FENESTRA_PINNED_COMMIT,
            "nikon_firmware_patch": NFP_PINNED_COMMIT,
        },
    )
    for cap_id in EMBEDDED_NFP_CAPABILITIES:
        res = resolved[cap_id]
        assert res.status == CapabilityResolutionStatus.SKIPPED_EMBEDDED
        assert res.embedded_by_provider == "fenestra_z8"
        assert res.original_upstream_id == "nikon_firmware_patch"
        assert res.original_revision == NFP_PINNED_COMMIT

    mismatched = cap_reg.resolve_capabilities(
        ("nfp.video_recording",),
        active_providers=("fenestra_z8", "nikon_firmware_patch"),
        active_upstreams={
            "fenestra_z8": FENESTRA_PINNED_COMMIT,
            "nikon_firmware_patch": "0" * 40,
        },
    )
    assert (
        mismatched["nfp.video_recording"].status
        == CapabilityResolutionStatus.CONFLICTING_DUPLICATE
    )


def test_fenestra_verify_upstream_and_cached_execute(
    tmp_path: Path, stock_main_bytes: bytes
) -> None:
    adapter = FenestraZ8Adapter(REPO_ROOT)

    ver = adapter.verify_upstream()
    assert ver.passed is True, ver.message
    assert ver.status == EvidenceStatus.VERIFIED
    assert ver.details["fenestra_z8"]["actual_commit"] == FENESTRA_PINNED_COMMIT
    assert ver.details["z8_qemu_ycx81"]["actual_commit"] == QEMU_YCX81_PINNED_COMMIT
    assert ver.details["nfp_bundle"]["schema"] == "v71r5.nfp_v051_bundle/v1"
    assert ver.details["nfp_bundle"]["target_commit"] == NFP_PINNED_COMMIT

    ctx = AdapterExecutionContext(
        repo_root=REPO_ROOT,
        work_dir=tmp_path / "fenestra-work",
        stock_package_path=STOCK_PACKAGE_PATH,
        stock_main=stock_main_bytes,
        allow_cached_intermediate=True,
    )
    out = adapter.execute(ctx)

    assert out.adapter_id == "fenestra_z8"
    assert out.upstream_revision == FENESTRA_PINNED_COMMIT
    assert out.metadata["cache_hit"] is True
    assert out.metadata["build_id"] == f"{BASE_BUILD_ID:#010x}"
    assert out.metadata["package_sha256"] == BASE_PACKAGE_SHA256

    rec = out.intermediate_artifact
    assert rec is not None
    assert rec.role == ArtifactRole.INTERMEDIATE_MAIN
    assert rec.profile_id == BASE_PROFILE_ID
    assert rec.sha256 == BASE_MAIN_SHA256
    assert rec.size == BASE_MAIN_SIZE
    assert rec.embedded_capabilities == EMBEDDED_NFP_CAPABILITIES
    assert rec.verification_status == EvidenceStatus.VERIFIED
    assert any("0x407138D0" in m for m in rec.included_modifications)
    assert any("0x40CF4620" in m for m in rec.included_modifications)
    assert any("0x41184D8C" in m for m in rec.included_modifications)
    assert any("0x4032DC80" in m for m in rec.included_modifications)
    assert any("0x4032DD60" in m for m in rec.included_modifications)
    assert any("0x40F3E78C" in m for m in rec.included_modifications)

    assert out.intermediate_bytes is not None
    assert len(out.intermediate_bytes) == BASE_MAIN_SIZE
    assert sha256_bytes(out.intermediate_bytes) == BASE_MAIN_SHA256

    assert len(out.base_intervals) == 775
    assert all(iv.owner_feature == "fenestra" for iv in out.base_intervals)
    assert out.embedded_capabilities == EMBEDDED_NFP_CAPABILITIES
    assert len(out.capabilities) == 6
    assert all(v.passed for v in out.validation_results)
    assert len(out.evidence) >= 1


def test_fenestra_fails_closed_on_corrupted_cache_and_missing_font(
    tmp_path: Path, stock_main_bytes: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = FenestraZ8Adapter(REPO_ROOT)

    # 1. Corrupted cache directory fails closed with AdapterError.
    bad_cache = tmp_path / "corrupt-base-r32"
    bad_cache.mkdir()
    (bad_cache / "main.main").write_bytes(b"\x00" * 64)
    (bad_cache / "Z_8_0417.bin").write_bytes(b"\x00" * 64)

    with pytest.raises(AdapterError, match="size mismatch"):
        adapter.execute(
            AdapterExecutionContext(
                repo_root=REPO_ROOT,
                work_dir=tmp_path / "work-corrupt",
                stock_package_path=STOCK_PACKAGE_PATH,
                stock_main=stock_main_bytes,
                allow_cached_intermediate=True,
                options={"cache_dir": str(bad_cache)},
            )
        )

    # 2. Incomplete cache directory (only one file) fails closed.
    incomplete_cache = tmp_path / "incomplete-base-r32"
    incomplete_cache.mkdir()
    (incomplete_cache / "main.main").write_bytes(b"partial")

    with pytest.raises(AdapterError, match="incomplete"):
        adapter.execute(
            AdapterExecutionContext(
                repo_root=REPO_ROOT,
                work_dir=tmp_path / "work-incomplete",
                stock_package_path=STOCK_PACKAGE_PATH,
                stock_main=stock_main_bytes,
                allow_cached_intermediate=True,
                options={"cache_dir": str(incomplete_cache)},
            )
        )

    # 3. Missing preflight font when allow_cached_intermediate=False fails closed before build.
    monkeypatch.delenv("Z8AIO_BASE_FONT", raising=False)
    missing_font = tmp_path / "does-not-exist-msyh.ttc"
    with pytest.raises(AdapterError, match="base build font"):
        adapter.execute(
            AdapterExecutionContext(
                repo_root=REPO_ROOT,
                work_dir=tmp_path / "work-missing-font",
                stock_package_path=STOCK_PACKAGE_PATH,
                stock_main=stock_main_bytes,
                allow_cached_intermediate=False,
                options={"font": str(missing_font)},
            )
        )


def test_nfp_verify_upstream_and_embedded_parity_audit(
    tmp_path: Path, stock_main_bytes: bytes
) -> None:
    adapter = NikonFirmwarePatchAdapter(REPO_ROOT)

    ver = adapter.verify_upstream()
    assert ver.passed is True, ver.message
    assert ver.status == EvidenceStatus.VERIFIED
    assert ver.details["nikon_firmware_patch"]["actual_commit"] == NFP_PINNED_COMMIT
    assert ver.details["toolkit"]["toolkit_zip_sha256"] == NFP_TOOLKIT_ZIP_SHA256
    assert ver.details["toolkit"]["unit_count"] == 20
    assert ver.details["toolkit"]["recipe_site_count"] == 1_323

    toolkit = verify_nfp_toolkit(REPO_ROOT)
    assert toolkit["unit_count"] == 20
    assert len(toolkit["units"]) == 20
    assert "pixelshift" in toolkit["units"]
    assert "precapture" in toolkit["units"]

    base_main = (REPO_ROOT / "build" / "base-r32" / "main.main").read_bytes()
    out = adapter.execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=tmp_path / "nfp-audit-work",
            stock_package_path=STOCK_PACKAGE_PATH,
            stock_main=stock_main_bytes,
            base_main=base_main,
            options={
                "embedded_in_base": True,
                "run_parity_audit": True,
            },
        )
    )

    assert out.adapter_id == "nikon_firmware_patch"
    assert out.modifications == ()  # Zero duplicate byte writes when embedded in base
    assert out.metadata["execution_mode"] == CapabilityResolutionStatus.SKIPPED_EMBEDDED.value
    assert set(out.metadata["capability_resolutions"].keys()) == set(EMBEDDED_NFP_CAPABILITIES)
    for cap_id in EMBEDDED_NFP_CAPABILITIES:
        res = out.metadata["capability_resolutions"][cap_id]
        assert res["status"] == CapabilityResolutionStatus.SKIPPED_EMBEDDED.value
        assert res["original_revision"] == NFP_PINNED_COMMIT

    parity = out.metadata["parity_summary"]
    assert parity["total_sites"] == 1_323
    assert parity["covered_count"] == 1_312
    assert parity["nfp_noop_count"] == 11
    assert parity["uncovered_count"] == 0
    assert parity["diverging_count"] == 275
    assert parity["uncovered_offsets"] == []
    assert len(parity["nfp_noop_offsets"]) == 11
    assert sum(parity["feature_counts"].values()) == 1_323
    assert out.metadata["nfp_ref_package_sha256"] == NFP_REF_PACKAGE_SHA256
    assert all(v.passed for v in out.validation_results)


def test_nfp_standalone_extraction_and_mismatched_revision_rejection(
    tmp_path: Path, stock_main_bytes: bytes
) -> None:
    adapter = NikonFirmwarePatchAdapter(REPO_ROOT)

    # Negative test: mismatched revision raises AdapterError (both standalone and embedded).
    with pytest.raises(AdapterError, match="unsupported NikonFirmwarePatch revision"):
        adapter.execute(
            AdapterExecutionContext(
                repo_root=REPO_ROOT,
                work_dir=tmp_path / "nfp-bad-rev",
                stock_package_path=STOCK_PACKAGE_PATH,
                stock_main=stock_main_bytes,
                options={
                    "embedded_in_base": False,
                    "requested_revision": "deadbeef" * 5,
                },
            )
        )

    # Standalone extraction against stock emits UPSTREAM_DERIVED ByteWrite modifications.
    out = adapter.execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=tmp_path / "nfp-standalone-work",
            stock_package_path=STOCK_PACKAGE_PATH,
            stock_main=stock_main_bytes,
            options={"embedded_in_base": False},
        )
    )
    assert out.metadata["execution_mode"] == CapabilityResolutionStatus.ACTIVE.value
    assert len(out.modifications) == 1_315  # 1,312 active recipe sites + 3 reference identity sites
    assert all(m.source_type == ModificationSourceType.UPSTREAM_DERIVED for m in out.modifications)
    assert all(isinstance(m.operation, ByteWrite) for m in out.modifications)
    assert all(m.provenance.source_revision == NFP_PINNED_COMMIT for m in out.modifications)

    # Applying extracted modifications to stock_main reproduces reference NFP MAIN bit-for-bit.
    reconstructed = bytearray(stock_main_bytes)
    for mod in out.modifications:
        assert mod.target.address is not None
        assert isinstance(mod.operation, ByteWrite)
        off = mod.target.address.value
        old_b = mod.operation.old_bytes
        new_b = mod.operation.new_bytes
        assert reconstructed[off : off + len(old_b)] == old_b
        reconstructed[off : off + len(new_b)] = new_b
    assert sha256_bytes(reconstructed) == out.metadata["nfp_main_sha256"]


def test_submodules_remain_unpolluted() -> None:
    for rel in (
        "refs/fenestra-z8",
        "refs/NikonFirmwarePatch",
        "refs/z8-qemu-ycx81",
        "refs/z8-card-wav",
    ):
        assert_dir_unpolluted(REPO_ROOT / rel)
