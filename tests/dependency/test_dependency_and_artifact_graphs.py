"""Tests for Stage 3: SourceDependencyGraph, ArtifactTransformationGraph, and ArtifactStore."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from framework.artifact import (
    ArtifactContractError,
    ArtifactGraphCycleError,
    ArtifactRole,
    ArtifactTransformationGraph,
    ArtifactVerificationError,
    BuildGraphResolver,
    BuildStageContract,
    DuplicateArtifactProducerError,
    IntermediateArtifactRecord,
    IntermediateArtifactStore,
    MissingArtifactProducerError,
    default_nikon_z8_r32_contracts,
)
from framework.core.artifacts import EvidenceStatus
from framework.core.ids import sha256_bytes
from framework.dependency import (
    DependencyCycleError,
    DependencyEdge,
    DependencyType,
    SourceDependencyGraph,
    SourceGraphOrderError,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_BASE_MAIN = REPO_ROOT / "build" / "base-r32" / "main.main"
REAL_BASE_MAIN_SHA = "4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d"
REAL_BASE_MAIN_SIZE = 81807709


# ---------------------------------------------------------------------------
# 1. SourceDependencyGraph & All 10 DependencyType Values
# ---------------------------------------------------------------------------


def test_all_10_dependency_types_present() -> None:
    expected = {
        "SOURCE_DEPENDENCY",
        "BUILD_TOOL_DEPENDENCY",
        "FEATURE_DEPENDENCY",
        "CAPABILITY_DEPENDENCY",
        "ARTIFACT_DEPENDENCY",
        "VERSION_CONSTRAINT",
        "EMBEDDED_CAPABILITY_DEPENDENCY",
        "RUNTIME_DEPENDENCY",
        "RESOURCE_DEPENDENCY",
        "MUTUAL_EXCLUSION",
    }
    assert {dt.value for dt in DependencyType} == expected
    assert len(DependencyType) == 10

    edge = DependencyEdge(
        source="fenestra_z8",
        target="nikon_firmware_patch",
        dep_type=DependencyType.EMBEDDED_CAPABILITY_DEPENDENCY,
        reason="embeds v0.5.1 bundle",
        version_constraint="==25fefa1e",
        embedded_capabilities=("nfp.video_recording", "nfp.log_colour"),
        metadata={"stage": 0},
    )
    rt = DependencyEdge.from_dict(edge.to_dict())
    assert rt == edge


def test_source_dependency_graph_from_real_registry() -> None:
    graph = SourceDependencyGraph.from_registry_yaml(
        REPO_ROOT / "upstreams" / "registry.yaml",
        lock_path=REPO_ROOT / "upstreams" / "upstreams.lock.yaml",
    )
    graph.check_cycles()
    order = graph.topological_order()
    assert len(order) == len(graph.nodes())

    fen_deps = graph.dependencies_of("fenestra_z8")
    assert any(
        e.target == "nikon_firmware_patch"
        and e.dep_type == DependencyType.EMBEDDED_CAPABILITY_DEPENDENCY
        and "nfp.video_recording" in e.embedded_capabilities
        for e in fen_deps
    )
    assert any(
        e.target == "z8_qemu_ycx81" and e.dep_type == DependencyType.BUILD_TOOL_DEPENDENCY
        for e in fen_deps
    )

    embedded_caps = graph.embedded_capabilities_of("fenestra_z8")
    assert embedded_caps == (
        "nfp.video_recording",
        "nfp.log_colour",
        "nfp.still_photo_tools",
        "nfp.raw_precapture",
    )

    nfp_dependents = graph.dependents_of("nikon_firmware_patch")
    assert {e.source for e in nfp_dependents} >= {"fenestra_z8", "z8_card_wav"}

    # Dependencies must appear before dependents in topological_order
    assert order.index("nikon_firmware_patch") < order.index("fenestra_z8")
    assert order.index("z8_qemu_ycx81") < order.index("fenestra_z8")

    # Separate source/capability lineage edges vs artifact dependency edges
    src_edges, art_edges = graph.separate_edges()
    assert src_edges == graph.source_edges()
    assert art_edges == graph.artifact_edges()
    assert all(e.dep_type != DependencyType.ARTIFACT_DEPENDENCY for e in src_edges)
    assert all(e.dep_type == DependencyType.ARTIFACT_DEPENDENCY for e in art_edges)

    as_dict = graph.to_dict()
    assert as_dict["graph_role"] == "source_and_capability_lineage_only"
    assert as_dict["not_for_artifact_execution_order"] is True

    with pytest.raises(SourceGraphOrderError):
        graph.assert_not_artifact_execution_order()


def test_source_dependency_graph_cycle_detection_and_mutual_exclusion() -> None:
    g = SourceDependencyGraph()
    g.add_edge("a", "b", DependencyType.SOURCE_DEPENDENCY)
    g.add_edge("b", "c", DependencyType.CAPABILITY_DEPENDENCY)
    g.add_edge("c", "a", DependencyType.FEATURE_DEPENDENCY)

    with pytest.raises(DependencyCycleError):
        g.check_cycles()
    with pytest.raises(DependencyCycleError):
        g.topological_order()

    # Symmetric mutual exclusion does not form a directed prerequisite cycle
    g_mutex = SourceDependencyGraph()
    g_mutex.add_edge("opt_a", "opt_b", DependencyType.MUTUAL_EXCLUSION)
    g_mutex.add_edge("opt_b", "opt_a", DependencyType.MUTUAL_EXCLUSION)
    g_mutex.check_cycles()
    assert set(g_mutex.topological_order()) == {"opt_a", "opt_b"}

    # Self-dependency is always a cycle
    g_self = SourceDependencyGraph()
    g_self.add_edge("x", "x", DependencyType.BUILD_TOOL_DEPENDENCY)
    with pytest.raises(DependencyCycleError):
        g_self.check_cycles()


# ---------------------------------------------------------------------------
# 2. ArtifactTransformationGraph & BuildGraphResolver
# ---------------------------------------------------------------------------


def test_nikon_z8_r32_parallel_fan_out_resolution() -> None:
    contracts = default_nikon_z8_r32_contracts(REPO_ROOT)
    graph = ArtifactTransformationGraph(contracts)
    graph.check_cycles()

    requested = [
        "repack",
        "patch_engine",
        "expeed7_models",
        "nfp",
        "card_wav",
        "spaf",
        "fenestra_z8",
    ]
    available = {
        "stock_package": {
            "profile_id": "nikon-z8-c3.11-stock",
            "state": "pristine_stock_only",
        }
    }

    resolved = BuildGraphResolver(graph).resolve(
        requested, available, enforce_capabilities=True
    )
    # Determinism across reversed stage order
    resolved_rev = graph.resolve(
        list(reversed(requested)), available, enforce_capabilities=True
    )
    assert resolved.execution_order == resolved_rev.execution_order
    assert resolved.parallel_waves == resolved_rev.parallel_waves
    assert resolved.graph_sha256 == resolved_rev.graph_sha256

    # Parallel fan-out from stock_package / stock_main:
    # Wave 0: fenestra_z8, card_wav, nfp, unpack_stock (all consume stock_package)
    # Wave 1: expeed7_models, spaf (both consume stock_main)
    # Wave 2: patch_engine (converges fenestra_base_main + overlay modifications)
    # Wave 3: repack (final_main + stock_package -> final_package)
    assert resolved.parallel_waves[0] == ("card_wav", "fenestra_z8", "nfp", "unpack_stock")
    assert resolved.parallel_waves[1] == ("expeed7_models", "spaf")
    assert resolved.parallel_waves[2] == ("patch_engine",)
    assert resolved.parallel_waves[3] == ("repack",)

    # Crucial architectural invariant: NO Stock -> NFP -> Fenestra or Stock -> SPAF -> Fenestra edge!
    edge_pairs = {(e.source_stage, e.target_stage) for e in resolved.edges}
    assert ("nfp", "fenestra_z8") not in edge_pairs
    assert ("spaf", "fenestra_z8") not in edge_pairs
    assert ("card_wav", "fenestra_z8") not in edge_pairs
    assert ("fenestra_z8", "patch_engine") in edge_pairs
    assert ("spaf", "patch_engine") in edge_pairs
    assert ("card_wav", "patch_engine") in edge_pairs
    assert ("nfp", "patch_engine") in edge_pairs
    assert ("expeed7_models", "patch_engine") in edge_pairs
    assert ("patch_engine", "repack") in edge_pairs

    assert "fenestra.pure_el1" in resolved.provided_capabilities
    assert "nfp.video_recording" in resolved.embedded_capabilities
    assert resolved.to_dict()["graph_sha256"] == resolved.graph_sha256


def test_resolver_reuses_verified_cached_fenestra_base_and_skips_fenestra_stage() -> None:
    graph = ArtifactTransformationGraph(default_nikon_z8_r32_contracts(REPO_ROOT))
    store = IntermediateArtifactStore(REPO_ROOT / "build" / "artifacts")
    cached_base = store.verify_cached_artifact(
        REAL_BASE_MAIN,
        expected_sha256=REAL_BASE_MAIN_SHA,
        expected_size=REAL_BASE_MAIN_SIZE,
        expected_profile_id="nikon-z8-c3.11-fenestra-r32",
        role=ArtifactRole.INTERMEDIATE_MAIN,
        stage_id="fenestra_z8",
    )
    assert cached_base.verification_status == EvidenceStatus.VERIFIED

    resolved = graph.resolve(
        ["spaf", "patch_engine", "repack"],
        {
            "stock_package": {
                "profile_id": "nikon-z8-c3.11-stock",
                "state": "pristine_stock_only",
            },
            "fenestra_base_main": IntermediateArtifactRecord(
                artifact_id=cached_base.artifact_id,
                role=cached_base.role,
                profile_id="nikon-z8-c3.11-fenestra-r32",
                path=cached_base.path,
                sha256=cached_base.sha256,
                size=cached_base.size,
                provided_capabilities=("fenestra.pure_el1", "boot-copy-extended-40c00000"),
                embedded_capabilities=(
                    "nfp.video_recording",
                    "nfp.log_colour",
                    "nfp.still_photo_tools",
                    "nfp.raw_precapture",
                ),
                stage_id="fenestra_z8",
                verification_status=EvidenceStatus.VERIFIED,
            ),
        },
        enforce_capabilities=True,
    )
    assert "fenestra_z8" not in resolved.execution_order
    assert "spaf" in resolved.execution_order
    assert "unpack_stock" in resolved.execution_order
    assert resolved.execution_order[-2:] == ("patch_engine", "repack")


def test_artifact_graph_rejects_cycles_missing_duplicates_and_profile_mismatch() -> None:
    # 1. Cycle detection
    cyclic = ArtifactTransformationGraph(
        [
            BuildStageContract("a", "ad_a", inputs=("art_b",), outputs=("art_a",)),
            BuildStageContract("b", "ad_b", inputs=("art_a",), outputs=("art_b",)),
        ]
    )
    with pytest.raises(ArtifactGraphCycleError):
        cyclic.check_cycles()
    with pytest.raises(ArtifactGraphCycleError):
        cyclic.resolve(["a"], {})

    # 2. Missing artifact producer
    missing = ArtifactTransformationGraph(
        [
            BuildStageContract(
                "needs_missing",
                "ad",
                inputs=("nonexistent_artifact",),
                outputs=("out",),
            )
        ]
    )
    with pytest.raises(MissingArtifactProducerError):
        missing.resolve(["needs_missing"], {})

    # 3. Duplicate artifact producer
    with pytest.raises(DuplicateArtifactProducerError):
        ArtifactTransformationGraph(
            [
                BuildStageContract("p1", "ad1", inputs=("in",), outputs=("same_out",)),
                BuildStageContract("p2", "ad2", inputs=("in",), outputs=("same_out",)),
            ]
        )

    # 4. Contract profile mismatch
    profile_mismatch_graph = ArtifactTransformationGraph(
        [
            BuildStageContract(
                "stock_transform",
                "ad1",
                inputs=("stock_package",),
                outputs=("stock_mid",),
                accepted_input_profile="nikon-z8-c3.11-stock",
                output_profile="nikon-z8-c3.11-stock",
                accepted_state="pristine_stock_only",
            ),
            BuildStageContract(
                "r32_consumer",
                "ad2",
                inputs=("stock_mid",),
                outputs=("final",),
                accepted_input_profile="nikon-z8-c3.11-fenestra-r32",
                output_profile="nikon-z8-c3.11-fenestra-r32",
                accepted_state="verified_intermediate",
            ),
        ]
    )
    with pytest.raises(ArtifactContractError, match="profile mismatch"):
        profile_mismatch_graph.resolve(
            ["r32_consumer"],
            {"stock_package": {"profile_id": "nikon-z8-c3.11-stock", "state": "pristine_stock_only"}},
        )

    # 5. State mismatch: feeding intermediate artifact to `pristine_stock_only` stage
    state_mismatch_graph = ArtifactTransformationGraph(
        [
            BuildStageContract(
                "nfp_stage",
                "nfp",
                inputs=("stock_package",),
                outputs=("nfp_pkg",),
                accepted_input_profile="nikon-z8-c3.11-stock",
                output_profile="nikon-z8-c3.11-stock",
                accepted_state="pristine_stock_only",
                output_state="verified_intermediate",
            ),
            BuildStageContract(
                "fenestra_stage",
                "fenestra",
                inputs=("nfp_pkg",),
                outputs=("base_main",),
                accepted_input_profile="nikon-z8-c3.11-stock",
                output_profile="nikon-z8-c3.11-fenestra-r32",
                accepted_state="pristine_stock_only",
            ),
        ]
    )
    with pytest.raises(ArtifactContractError, match="state mismatch"):
        state_mismatch_graph.resolve(
            ["fenestra_stage"],
            {"stock_package": {"profile_id": "nikon-z8-c3.11-stock", "state": "pristine_stock_only"}},
        )


# ---------------------------------------------------------------------------
# 3. IntermediateArtifactStore & Tamper Rejection
# ---------------------------------------------------------------------------


def test_intermediate_artifact_store_roundtrip_and_tamper_rejection(tmp_path: Path) -> None:
    assert [r.value for r in ArtifactRole] == [
        "STOCK_PACKAGE",
        "STOCK_MAIN",
        "INTERMEDIATE_MAIN",
        "INTERMEDIATE_PACKAGE",
        "FINAL_MAIN",
        "FINAL_PACKAGE",
        "PATCH_OUTPUT",
        "MODEL_PAYLOAD",
    ]

    store = IntermediateArtifactStore(tmp_path / "artifacts")
    payload = b"FENESTRA-BASE-MAIN-BYTES"
    payload_sha = sha256_bytes(payload)

    rec = store.write_bytes(
        payload,
        "main.main",
        role=ArtifactRole.INTERMEDIATE_MAIN,
        profile_id="nikon-z8-c3.11-fenestra-r32",
        stage_id="fenestra_z8",
        input_sha256s={"stock_package": "a" * 64},
        upstream_id="fenestra_z8",
        upstream_revision="c027a6b64e8c37a64be4e6976674aace52ad90f4",
        asset_hashes={"host_font_msyh": "b" * 64},
        toolchain_versions={"clang-18": "18.1.8", "clang-21": "21.1.8"},
        build_parameters={"variant": "nofenestra"},
        included_modifications=("fenestra:stage0", "fenestra:stage3"),
        provided_capabilities=("fenestra.pure_el1", "boot-copy-extended-40c00000"),
        embedded_capabilities=("nfp.video_recording", "nfp.log_colour"),
        verification_status=EvidenceStatus.VERIFIED,
    )

    assert IntermediateArtifactRecord.from_dict(rec.to_dict()) == rec
    assert store.meta_path_for(rec.path).is_file()
    assert store.read_record(rec.path) == rec

    verified = store.verify_cached_artifact(
        rec.path,
        expected_sha256=payload_sha,
        expected_size=len(payload),
        expected_upstream_revision="c027a6b64e8c37a64be4e6976674aace52ad90f4",
        expected_profile_id="nikon-z8-c3.11-fenestra-r32",
    )
    assert verified.verification_status == EvidenceStatus.VERIFIED

    # Wrong upstream revision fails closed
    with pytest.raises(ArtifactVerificationError):
        store.verify_cached_artifact(
            rec.path,
            expected_sha256=payload_sha,
            expected_upstream_revision="deadbeef" * 5,
        )

    # Wrong expected size fails closed
    with pytest.raises(ArtifactVerificationError):
        store.verify_cached_artifact(
            rec.path,
            expected_sha256=payload_sha,
            expected_size=len(payload) + 1,
        )

    # Missing file fails closed
    with pytest.raises(ArtifactVerificationError):
        store.verify_cached_artifact(
            tmp_path / "artifacts" / "does_not_exist.bin",
            expected_sha256=payload_sha,
        )

    # Tampering companion metadata fails closed
    meta_path = store.meta_path_for(rec.path)
    orig_meta = json.loads(meta_path.read_text(encoding="utf-8"))
    bad_meta = dict(orig_meta)
    bad_meta["sha256"] = "c" * 64
    meta_path.write_text(json.dumps(bad_meta), encoding="utf-8")
    with pytest.raises(ArtifactVerificationError):
        store.verify_cached_artifact(rec.path, expected_sha256=payload_sha)

    # Restore valid metadata, then tamper artifact bytes on disk -> fails closed
    meta_path.write_text(json.dumps(orig_meta), encoding="utf-8")
    rec.path.write_bytes(b"TAMPERED-MAIN-BYTES!!!!!")
    with pytest.raises(ArtifactVerificationError):
        store.verify_cached_artifact(rec.path, expected_sha256=payload_sha)
    with pytest.raises(ArtifactVerificationError):
        store.read_record(rec.path)
