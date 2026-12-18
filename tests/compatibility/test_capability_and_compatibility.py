"""Tests for Stage 4: Capability Registry, Compatibility Matrix, Resolver, and Pairwise Suite."""

from __future__ import annotations

import itertools
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from framework.capability import (
    CapabilityRegistry,
    CapabilityResolutionStatus,
    CapabilitySpec,
    default_z8_capability_registry,
)
from framework.compatibility import (
    CompatibilityMatrix,
    CompatibilityResolver,
    default_z8_compatibility_matrix,
    generate_pairwise_cases,
)
from framework.core import (
    BuildConfig,
    CompatibilityStatus,
    EvidenceStatus,
    ModificationSourceType,
    UpstreamSelection,
)
from framework.knowledge import ProfileRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = REPO_ROOT / "policies" / "compatibility.yaml"
FIRMWARE_ROOT = REPO_ROOT / "firmware"

PINNED_UPSTREAMS: dict[str, str] = {
    "fenestra_z8": "c027a6b64e8c37a64be4e6976674aace52ad90f4",
    "nikon_firmware_patch": "25fefa1e17f321ee285bea77b3c54427f9912e4b",
    "z8_single_point_subject_detection": "f1f6ac97fc7eff3b04bfbce72c23597a351f88f0",
    "z8_card_wav": "2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6",
    "expeed7_models": "ba7270a658793eb3cb0d1136e5aa2241d54ccb0c",
}

NFP_CAPABILITIES: tuple[str, ...] = (
    "nfp.video_recording",
    "nfp.log_colour",
    "nfp.still_photo_tools",
    "nfp.raw_precapture",
)

AIO_DEFAULT_FEATURES: tuple[str, ...] = (
    "fenestra.pure_el1",
    *NFP_CAPABILITIES,
    "spaf.single_point_subject_detection",
    "card_wav.custom_shutter_sound",
    "models.subject_detection",
    "native.spaf_defaults",
    "native.identity",
)

AIO_NOMODELS_FEATURES: tuple[str, ...] = tuple(
    f for f in AIO_DEFAULT_FEATURES if f != "models.subject_detection"
)

BASE_ONLY_FEATURES: tuple[str, ...] = (
    "fenestra.pure_el1",
    *NFP_CAPABILITIES,
)

MODEL_OPTION_DOMAINS: dict[str, tuple[str, ...]] = {
    "700": ("stock", "opt"),
    "740": ("stock", "opt"),
    "744": ("stock", "v2", "v3", "v3_cal", "v4"),
    "750": ("stock", "opt", "cal"),
    "754": ("stock", "opt"),
    "qdata_ani": ("stock", "v1", "cal", "v2"),
    "qdata_veh": ("stock", "v1", "cal", "v2"),
}

DEFAULT_MODEL_OPTIONS: dict[str, str] = {
    "700": "opt",
    "740": "opt",
    "744": "v4",
    "750": "cal",
    "754": "opt",
    "qdata_ani": "v2",
    "qdata_veh": "v2",
}


def _make_resolver() -> CompatibilityResolver:
    matrix = default_z8_compatibility_matrix(POLICY_PATH)
    profiles = ProfileRegistry(FIRMWARE_ROOT)
    return CompatibilityResolver(matrix, profiles=profiles)


def _assert_full_pairwise_coverage(
    parameters: dict[str, tuple[Any, ...]],
    cases: list[dict[str, Any]],
) -> None:
    keys = list(parameters.keys())
    for p1, p2 in itertools.combinations(keys, 2):
        observed = {(c[p1], c[p2]) for c in cases}
        expected = {(v1, v2) for v1 in parameters[p1] for v2 in parameters[p2]}
        missing = expected - observed
        assert not missing, f"missing pairwise coverage for ({p1}, {p2}): {missing}"


# ---------------------------------------------------------------------------
# 1. Policy Schema, Vocabulary & Scope Hygiene
# ---------------------------------------------------------------------------


def test_compatibility_policy_v2_schema_vocabulary_and_locked_scope() -> None:
    raw_text = POLICY_PATH.read_text(encoding="utf-8")
    raw = yaml.safe_load(raw_text)
    assert raw["schema"] == "modfusion-compatibility/v2"

    # Zero historical r31 or NFP v0.5.0 / v0.5.2 combination/version entries.
    assert "r31" not in raw_text.lower()
    assert "ee81d180" not in raw_text.lower()
    assert "v0.5.2" not in raw_text.lower()
    assert "v0.5.0" not in raw_text.lower()

    # Zero legacy compatibility vocabulary strings anywhere in status/on_violation fields.
    legacy_statuses = {"SUPPORTED", "PARTIAL", "NEEDS_ADAPTATION"}
    for combo in raw["combinations"]:
        assert combo["status"] not in legacy_statuses
        assert combo["status"] in {s.value for s in CompatibilityStatus}
    for rule in raw["rules"]:
        assert rule["on_violation"] not in legacy_statuses
        assert rule["on_violation"] in {s.value for s in CompatibilityStatus}
    # Ensure no standalone legacy tokens appear as status values in raw text.
    assert not re.search(r"status:\s*(SUPPORTED|PARTIAL|NEEDS_ADAPTATION)\b", raw_text)

    matrix = default_z8_compatibility_matrix(POLICY_PATH)
    assert list(matrix.combinations.keys()) == [
        "z8_c311_r32_aio_default",
        "z8_c311_r32_aio_base_nomodels",
        "z8_c311_r32_base_only",
        "z8_c311_stock_without_fenestra_overlays",
        "z8_c311_r32_spaf_without_extbank",
    ]
    assert matrix.stock_input_profiles == ("nikon-z8-c3.11-stock",)
    assert set(matrix.pinned_upstreams.keys()) == set(PINNED_UPSTREAMS.keys())
    for uid, expected_sha in PINNED_UPSTREAMS.items():
        assert matrix.pinned_upstreams[uid]["revision"] == expected_sha

    # Matrix query helpers
    assert len(matrix.query_by_profile("nikon-z8-c3.11-stock")) == 5
    assert len(matrix.query_by_upstream("expeed7_models", PINNED_UPSTREAMS["expeed7_models"])) == 1
    assert len(matrix.query_by_upstream("expeed7_models", "0" * 40)) == 0
    assert "z8_c311_r32_aio_default" in [
        c.combination_id for c in matrix.query_by_feature("models.subject_detection")
    ]
    assert len(matrix.query(status=CompatibilityStatus.INCOMPATIBLE)) == 2
    assert len(matrix.query(status=CompatibilityStatus.PARTIALLY_VERIFIED)) == 3


def test_matrix_rejects_legacy_schema_and_non_canonical_statuses() -> None:
    with pytest.raises(ValueError, match="unsupported compatibility matrix schema"):
        CompatibilityMatrix.from_dict({"schema": "modfusion-compatibility/v1"})

    for bad_status in ("SUPPORTED", "PARTIAL", "NEEDS_ADAPTATION"):
        with pytest.raises(ValueError, match="invalid CompatibilityStatus"):
            CompatibilityMatrix.from_dict(
                {
                    "schema": "modfusion-compatibility/v2",
                    "profiles": {"nikon-z8-c3.11-stock": {"role": "stock_input"}},
                    "pinned_upstreams": {},
                    "combinations": [
                        {
                            "combination_id": "bad",
                            "input_profile": "nikon-z8-c3.11-stock",
                            "status": bad_status,
                        }
                    ],
                    "rules": [],
                }
            )


# ---------------------------------------------------------------------------
# 2. Capability Registry & Strict Equivalence-Backed Deduplication
# ---------------------------------------------------------------------------


def test_default_z8_capability_registry_and_nfp_embedded_provenance() -> None:
    reg = default_z8_capability_registry(POLICY_PATH)
    assert len(reg) >= 21

    # Dynamic package version resolved for native/integration entries (never hardcoded "main")
    for cap_id in ("native.spaf_defaults", "native.identity", "integration.extbank_persistence"):
        spec = reg.get(cap_id)
        assert spec.provider_version not in ("", "auto", "main")
        assert spec.upstream_id is None
        assert spec.upstream_revision is None

    # Embedded NFP capabilities cite BOTH assets/nfp_v050/manifest.json AND 1,323-site parity audit
    for nfp_cap in NFP_CAPABILITIES:
        emb = reg.get(nfp_cap, provider_id="fenestra_z8")
        standalone = reg.get(nfp_cap, provider_id="nikon_firmware_patch")
        assert emb.is_embedded and emb.embedded_in_artifact == "fenestra_base_main"
        assert not emb.independently_toggleable
        assert emb.upstream_id == "nikon_firmware_patch"
        assert emb.upstream_revision == PINNED_UPSTREAMS["nikon_firmware_patch"]
        assert emb.implementation_identity == standalone.implementation_identity
        assert emb.verification_status == EvidenceStatus.VERIFIED
        joined_ev = "\n".join(emb.equivalence_evidence)
        assert "assets/nfp_v050/manifest.json" in joined_ev
        assert "1,323" in joined_ev or "1323" in joined_ev
        assert "0 uncovered gaps" in joined_ev

    resolutions = reg.resolve_capabilities(
        AIO_DEFAULT_FEATURES,
        active_providers=(
            "fenestra_z8",
            "nikon_firmware_patch",
            "z8_single_point_subject_detection",
            "z8_card_wav",
            "expeed7_models",
            "modfusion.native.spaf_defaults",
            "modfusion.native.identity",
        ),
        active_upstreams=PINNED_UPSTREAMS,
    )
    assert resolutions["fenestra.pure_el1"].status == CapabilityResolutionStatus.ACTIVE
    for nfp_cap in NFP_CAPABILITIES:
        res = resolutions[nfp_cap]
        assert res.status == CapabilityResolutionStatus.SKIPPED_EMBEDDED
        assert res.embedded_by_provider == "fenestra_z8"
        assert res.original_upstream_id == "nikon_firmware_patch"
        assert res.original_revision == PINNED_UPSTREAMS["nikon_firmware_patch"]
        assert res.embedded_in_artifact == "fenestra_base_main"
        assert len(res.equivalence_evidence) >= 2


@pytest.mark.parametrize(
    ("mutator", "expected_reason_fragment"),
    [
        ("mismatch_revision", "does not match embedded revision"),
        ("empty_evidence", "lacks equivalence_evidence"),
        ("mismatch_identity", "implementation_identity mismatch"),
        ("empty_identity", "lacks implementation_identity"),
        ("status_unknown", "non-verified status UNKNOWN"),
        ("status_inferred", "non-verified status INFERRED"),
        ("status_invalid", "non-verified status INVALID"),
        ("status_not_tested", "non-verified status NOT_TESTED"),
    ],
)
def test_same_capability_id_never_deduplicates_without_full_equivalence_proof(
    mutator: str,
    expected_reason_fragment: str,
) -> None:
    """CRITICAL RULE (§3.6): Same capability_id MUST NOT deduplicate without revision + identity + evidence + verified status."""
    reg = CapabilityRegistry()
    base_spec = CapabilitySpec(
        capability_id="base.mod",
        provider_id="base_provider",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        provider_version="v1.0",
        upstream_id="base_up",
        upstream_revision="aaaa" * 10,
        embedded_capabilities=("feat.shared",),
        verification_status=EvidenceStatus.VERIFIED,
    )
    standalone_spec = CapabilitySpec(
        capability_id="feat.shared",
        provider_id="feat_provider",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        provider_version="v1.0",
        upstream_id="feat_up",
        upstream_revision="bbbb" * 10,
        implementation_identity="feat_up:v1.0:impl",
        equivalence_evidence=("standalone manifest",),
        verification_status=EvidenceStatus.VERIFIED,
    )

    emb_kwargs: dict[str, Any] = {
        "capability_id": "feat.shared",
        "provider_id": "base_provider",
        "source_type": ModificationSourceType.UPSTREAM_DERIVED,
        "provider_version": "v1.0",
        "upstream_id": "feat_up",
        "upstream_revision": "bbbb" * 10,
        "required_capabilities": ("base.mod",),
        "independently_toggleable": False,
        "implementation_identity": "feat_up:v1.0:impl",
        "equivalence_evidence": ("manifest.json binding", "1323-site parity audit"),
        "verification_status": EvidenceStatus.VERIFIED,
        "embedded_in_artifact": "base_main",
    }
    if mutator == "mismatch_revision":
        emb_kwargs["upstream_revision"] = "cccc" * 10
    elif mutator == "empty_evidence":
        emb_kwargs["equivalence_evidence"] = ()
    elif mutator == "mismatch_identity":
        emb_kwargs["implementation_identity"] = "feat_up:v1.0:different-impl"
    elif mutator == "empty_identity":
        emb_kwargs["implementation_identity"] = ""
    elif mutator == "status_unknown":
        emb_kwargs["verification_status"] = EvidenceStatus.UNKNOWN
    elif mutator == "status_inferred":
        emb_kwargs["verification_status"] = EvidenceStatus.INFERRED
    elif mutator == "status_invalid":
        emb_kwargs["verification_status"] = EvidenceStatus.INVALID
    elif mutator == "status_not_tested":
        emb_kwargs["verification_status"] = EvidenceStatus.NOT_TESTED

    reg.register(base_spec)
    reg.register(standalone_spec)
    reg.register(CapabilitySpec(**emb_kwargs))

    resolved = reg.resolve_capabilities(
        ("base.mod", "feat.shared"),
        active_providers=("base_provider", "feat_provider"),
        active_upstreams={"base_up": "aaaa" * 10, "feat_up": "bbbb" * 10},
    )
    res = resolved["feat.shared"]
    assert res.status == CapabilityResolutionStatus.CONFLICTING_DUPLICATE
    assert expected_reason_fragment in res.reason


def test_two_standalone_providers_with_same_capability_id_conflict() -> None:
    reg = CapabilityRegistry()
    for pid in ("prov_a", "prov_b"):
        reg.register(
            CapabilitySpec(
                capability_id="audio.custom",
                provider_id=pid,
                source_type=ModificationSourceType.UPSTREAM_DERIVED,
                provider_version="1.0",
                implementation_identity="same-name-not-same-binary",
                equivalence_evidence=("ev",),
                verification_status=EvidenceStatus.VERIFIED,
            )
        )
    res = reg.resolve_capabilities(
        ("audio.custom",),
        active_providers=("prov_a", "prov_b"),
        active_upstreams={},
    )["audio.custom"]
    assert res.status == CapabilityResolutionStatus.CONFLICTING_DUPLICATE
    assert "multiple active standalone providers" in res.reason


def test_capability_registry_missing_and_implicit_embedded_fail_closed() -> None:
    reg = CapabilityRegistry()
    reg.register(
        CapabilitySpec(
            capability_id="base.mod",
            provider_id="base_prov",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            provider_version="1.0",
            upstream_id="base_up",
            upstream_revision="aaaa" * 10,
            embedded_capabilities=("feat.implicit",),
            verification_status=EvidenceStatus.VERIFIED,
        )
    )
    reg.register(
        CapabilitySpec(
            capability_id="feat.implicit",
            provider_id="feat_prov",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            provider_version="1.0",
            upstream_id="feat_up",
            upstream_revision="bbbb" * 10,
            implementation_identity="feat:1.0",
            equivalence_evidence=("ev",),
            verification_status=EvidenceStatus.VERIFIED,
        )
    )

    # Implicit embedded_capabilities without explicit embedded CapabilitySpec MUST NOT deduplicate
    res_implicit = reg.resolve_capabilities(
        ("base.mod", "feat.implicit", "no.such.cap"),
        active_providers=("base_prov", "feat_prov"),
        active_upstreams={"base_up": "aaaa" * 10, "feat_up": "bbbb" * 10},
    )
    assert res_implicit["feat.implicit"].status == CapabilityResolutionStatus.CONFLICTING_DUPLICATE
    assert res_implicit["no.such.cap"].status == CapabilityResolutionStatus.MISSING

    # Registered capability with no active provider resolves to MISSING
    res_inactive = reg.resolve_capabilities(
        ("feat.implicit",),
        active_providers=(),
        active_upstreams={},
    )
    assert res_inactive["feat.implicit"].status == CapabilityResolutionStatus.MISSING


# ---------------------------------------------------------------------------
# 3. CompatibilityResolver Positive Evaluations
# ---------------------------------------------------------------------------


def test_valid_default_r32_aio_combination_via_build_config() -> None:
    resolver = _make_resolver()
    cfg = BuildConfig(
        firmware_input=Path("Z_8_0311.bin"),
        profile="nikon-z8-c3.11-stock",
        upstreams={
            uid: UpstreamSelection(revision=sha) for uid, sha in PINNED_UPSTREAMS.items()
        },
        features_enabled=AIO_DEFAULT_FEATURES,
        feature_options={
            "models.subject_detection": dict(DEFAULT_MODEL_OPTIONS),
            "native.identity": {"firmware_version": "05.01.p1"},
        },
        integration_mode="auto",
    )
    assessment = resolver.evaluate(cfg)
    assert assessment.status == CompatibilityStatus.PARTIALLY_VERIFIED
    assert assessment.combination_id == "z8_c311_r32_aio_default"
    assert assessment.release_eligible is True
    assert assessment.is_compatible is True
    assert set(assessment.required_integrations) == {
        "extbank_persistence",
        "spaf_relocation",
        "spaf_menu_filter",
        "text_resolver_chain",
        "nraw_equivalent_hook",
        "liveguard",
        "cwburst",
    }
    for nfp_cap in NFP_CAPABILITIES:
        cap_res = assessment.capability_resolutions[nfp_cap]
        assert cap_res.status == CapabilityResolutionStatus.SKIPPED_EMBEDDED
        assert cap_res.embedded_by_provider == "fenestra_z8"
        assert cap_res.original_upstream_id == "nikon_firmware_patch"
        assert cap_res.original_revision == PINNED_UPSTREAMS["nikon_firmware_patch"]
    assert any("0xF9CAEA98" in w for w in assessment.warnings)
    assert any("NOT_TESTED" in w for w in assessment.warnings)

    # JSON serialization round-trip cleanliness
    serialized = json.dumps(assessment.to_dict(), sort_keys=True)
    assert "z8_c311_r32_aio_default" in serialized


def test_valid_model_free_base_and_base_only_r32_combinations() -> None:
    resolver = _make_resolver()

    nomodels_upstreams = {k: v for k, v in PINNED_UPSTREAMS.items() if k != "expeed7_models"}
    nomodels = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams=nomodels_upstreams,
        enabled_features=AIO_NOMODELS_FEATURES,
        integration_mode="auto",
    )
    assert nomodels.status == CompatibilityStatus.PARTIALLY_VERIFIED
    assert nomodels.combination_id == "z8_c311_r32_aio_base_nomodels"
    assert nomodels.release_eligible is True
    assert "extbank_persistence" in nomodels.required_integrations
    for nfp_cap in NFP_CAPABILITIES:
        assert nomodels.capability_resolutions[nfp_cap].status == (
            CapabilityResolutionStatus.SKIPPED_EMBEDDED
        )

    base_only = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams={
            "fenestra_z8": PINNED_UPSTREAMS["fenestra_z8"],
            "nikon_firmware_patch": PINNED_UPSTREAMS["nikon_firmware_patch"],
        },
        enabled_features=BASE_ONLY_FEATURES,
        integration_mode="auto",
    )
    assert base_only.status == CompatibilityStatus.PARTIALLY_VERIFIED
    assert base_only.combination_id == "z8_c311_r32_base_only"
    assert base_only.release_eligible is True
    assert base_only.required_integrations == ()

    # Implicit embedded NFP when selecting only fenestra.pure_el1 also resolves to base_only with warning
    base_implicit = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams={"fenestra_z8": PINNED_UPSTREAMS["fenestra_z8"]},
        enabled_features=("fenestra.pure_el1",),
        integration_mode="auto",
    )
    assert base_implicit.status == CompatibilityStatus.PARTIALLY_VERIFIED
    assert base_implicit.combination_id == "z8_c311_r32_base_only"
    assert base_implicit.release_eligible is True
    assert any("non-toggleable embedded capabilities" in w for w in base_implicit.warnings)


# ---------------------------------------------------------------------------
# 4. CompatibilityResolver Negative & Fail-Closed Tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_nfp_sha",
    [
        "1111111111111111111111111111111111111111",
        "2222222222222222222222222222222222222222",  # hypothetical NFP v0.5.2 SHA
    ],
)
def test_different_nfp_revision_with_fenestra_r32_is_incompatible(bad_nfp_sha: str) -> None:
    resolver = _make_resolver()
    upstreams = dict(PINNED_UPSTREAMS)
    upstreams["nikon_firmware_patch"] = bad_nfp_sha

    res = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams=upstreams,
        enabled_features=AIO_DEFAULT_FEATURES,
        integration_mode="auto",
    )
    assert res.status == CompatibilityStatus.INCOMPATIBLE
    assert res.release_eligible is False
    for nfp_cap in NFP_CAPABILITIES:
        assert res.capability_resolutions[nfp_cap].status == (
            CapabilityResolutionStatus.CONFLICTING_DUPLICATE
        )
    joined = "\n".join(res.reasons)
    assert bad_nfp_sha in joined
    assert PINNED_UPSTREAMS["nikon_firmware_patch"] in joined

    # Even if user omits nfp.* from enabled_features, requesting mismatched NFP alongside Fenestra r32 fails INCOMPATIBLE
    res_implicit = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams={
            "fenestra_z8": PINNED_UPSTREAMS["fenestra_z8"],
            "nikon_firmware_patch": bad_nfp_sha,
        },
        enabled_features=("fenestra.pure_el1",),
        integration_mode="auto",
    )
    assert res_implicit.status == CompatibilityStatus.INCOMPATIBLE
    assert res_implicit.release_eligible is False


@pytest.mark.parametrize(
    "unknown_fenestra_sha",
    [
        "ee81d1801940205261907556d4a2089361e65a97",  # historical r31 (out of scope, must never inherit r32)
        "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef",  # arbitrary unknown SHA
    ],
)
def test_unknown_fenestra_revision_is_rejected_and_never_inherits_r32(
    unknown_fenestra_sha: str,
) -> None:
    resolver = _make_resolver()
    upstreams = dict(PINNED_UPSTREAMS)
    upstreams["fenestra_z8"] = unknown_fenestra_sha

    res = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams=upstreams,
        enabled_features=AIO_DEFAULT_FEATURES,
        integration_mode="auto",
    )
    assert res.status in (CompatibilityStatus.UNSUPPORTED, CompatibilityStatus.NOT_TESTED)
    assert res.status == CompatibilityStatus.UNSUPPORTED
    assert res.release_eligible is False
    assert res.combination_id is None
    assert any(unknown_fenestra_sha in r for r in res.reasons)
    # Embedded NFP deduplication MUST NOT succeed on an unverified Fenestra revision
    for nfp_cap in NFP_CAPABILITIES:
        assert res.capability_resolutions[nfp_cap].status == (
            CapabilityResolutionStatus.CONFLICTING_DUPLICATE
        )


@pytest.mark.parametrize(
    "overlay_features",
    [
        ("spaf.single_point_subject_detection",),
        ("card_wav.custom_shutter_sound",),
        ("spaf.single_point_subject_detection", "card_wav.custom_shutter_sound"),
        ("native.spaf_defaults",),
        ("integration.cwburst",),
    ],
)
def test_stock_without_fenestra_overlays_is_incompatible(
    overlay_features: tuple[str, ...],
) -> None:
    resolver = _make_resolver()
    res = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams={
            "z8_single_point_subject_detection": PINNED_UPSTREAMS[
                "z8_single_point_subject_detection"
            ],
            "z8_card_wav": PINNED_UPSTREAMS["z8_card_wav"],
        },
        enabled_features=overlay_features,
        integration_mode="auto",
    )
    assert res.status == CompatibilityStatus.INCOMPATIBLE
    assert res.combination_id == "z8_c311_stock_without_fenestra_overlays"
    assert res.release_eligible is False
    joined = "\n".join(res.reasons)
    assert "boot-copy-extended-40c00000" in joined
    assert "0x408BF8F0" in joined


@pytest.mark.parametrize(
    ("integration_mode", "disabled_integrations"),
    [
        ("auto", ("extbank_persistence",)),
        ("auto", ("integration.extbank_persistence",)),
        ("disabled", ()),
    ],
)
def test_spaf_with_extbank_persistence_disabled_is_incompatible(
    integration_mode: str,
    disabled_integrations: tuple[str, ...],
) -> None:
    resolver = _make_resolver()
    res = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams=PINNED_UPSTREAMS,
        enabled_features=AIO_DEFAULT_FEATURES,
        integration_mode=integration_mode,
        disabled_integrations=disabled_integrations,
    )
    assert res.status == CompatibilityStatus.INCOMPATIBLE
    assert res.combination_id == "z8_c311_r32_spaf_without_extbank"
    assert res.release_eligible is False
    assert any("extbank_persistence" in r and "0x0200054B" in r for r in res.reasons)


@pytest.mark.parametrize(
    "partial_features",
    [
        # Disabling card_wav while keeping spaf -> architecturally valid but NOT_TESTED
        tuple(f for f in AIO_NOMODELS_FEATURES if f != "card_wav.custom_shutter_sound"),
        # Disabling spaf + spaf_defaults while keeping card_wav -> NOT_TESTED
        tuple(
            f
            for f in AIO_NOMODELS_FEATURES
            if f not in ("spaf.single_point_subject_detection", "native.spaf_defaults")
        ),
        # Partial subset of non-toggleable embedded NFP -> NOT_TESTED
        ("fenestra.pure_el1", "nfp.video_recording", "nfp.log_colour"),
    ],
)
def test_partial_unverified_feature_subsets_fail_closed_as_not_tested(
    partial_features: tuple[str, ...],
) -> None:
    resolver = _make_resolver()
    res = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams=PINNED_UPSTREAMS,
        enabled_features=partial_features,
        integration_mode="auto",
    )
    assert res.status == CompatibilityStatus.NOT_TESTED
    assert res.combination_id is None
    assert res.release_eligible is False
    assert any("NOT_TESTED" in r or "no verified entry" in r for r in res.reasons)


def test_unknown_profile_derived_profile_as_input_and_invalid_model_options() -> None:
    resolver = _make_resolver()

    bad_profile = resolver.evaluate(
        "nikon-z9-c5.00-stock",
        upstreams=PINNED_UPSTREAMS,
        enabled_features=AIO_DEFAULT_FEATURES,
    )
    assert bad_profile.status == CompatibilityStatus.UNSUPPORTED
    assert bad_profile.release_eligible is False

    derived_as_input = resolver.evaluate(
        "nikon-z8-c3.11-fenestra-r32",
        upstreams=PINNED_UPSTREAMS,
        enabled_features=AIO_DEFAULT_FEATURES,
    )
    assert derived_as_input.status == CompatibilityStatus.UNSUPPORTED
    assert derived_as_input.release_eligible is False

    bad_model_opt = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams=PINNED_UPSTREAMS,
        enabled_features=AIO_DEFAULT_FEATURES,
        feature_options={"models.subject_detection": {"744": "v99_nonexistent"}},
    )
    assert bad_model_opt.status == CompatibilityStatus.UNSUPPORTED
    assert bad_model_opt.release_eligible is False
    assert any("v99_nonexistent" in r for r in bad_model_opt.reasons)

    # Missing required upstream pin fails closed (never silently substitutes revisions)
    missing_spaf_pin = resolver.evaluate(
        "nikon-z8-c3.11-stock",
        upstreams={
            k: v for k, v in PINNED_UPSTREAMS.items() if k != "z8_single_point_subject_detection"
        },
        enabled_features=AIO_DEFAULT_FEATURES,
    )
    assert missing_spaf_pin.status == CompatibilityStatus.UNSUPPORTED
    assert missing_spaf_pin.release_eligible is False
    assert any("z8_single_point_subject_detection" in r for r in missing_spaf_pin.reasons)

    # Passing FirmwareProfile directly or BuildConfig(profile="auto") with FirmwareProfile works
    stock_profile = ProfileRegistry(FIRMWARE_ROOT).get("nikon-z8-c3.11-stock")
    via_profile = resolver.evaluate(
        stock_profile,
        upstreams=PINNED_UPSTREAMS,
        enabled_features=AIO_DEFAULT_FEATURES,
    )
    assert via_profile.status == CompatibilityStatus.PARTIALLY_VERIFIED
    assert via_profile.combination_id == "z8_c311_r32_aio_default"
    assert via_profile.release_eligible is True

    auto_cfg = BuildConfig(
        firmware_input=Path("Z_8_0311.bin"),
        profile="auto",
        upstreams={
            uid: UpstreamSelection(revision=sha) for uid, sha in PINNED_UPSTREAMS.items()
        },
        features_enabled=AIO_DEFAULT_FEATURES,
    )
    via_auto = resolver.evaluate(auto_cfg, firmware_profile=stock_profile)
    assert via_auto.status == CompatibilityStatus.PARTIALLY_VERIFIED
    assert via_auto.combination_id == "z8_c311_r32_aio_default"
    assert via_auto.release_eligible is True


# ---------------------------------------------------------------------------
# 5. Pairwise Testing Helper & Evaluation Suite (Master Prompt §7.5)
# ---------------------------------------------------------------------------


def test_pairwise_model_options_coverage_and_deterministic_evaluation() -> None:
    cases = generate_pairwise_cases(MODEL_OPTION_DOMAINS)
    # Deterministic across repeated calls and compact relative to full 1,920 Cartesian product
    assert cases == generate_pairwise_cases(MODEL_OPTION_DOMAINS)
    assert 20 <= len(cases) < 60
    _assert_full_pairwise_coverage(MODEL_OPTION_DOMAINS, cases)

    resolver = _make_resolver()
    for selection in cases:
        res = resolver.evaluate(
            "nikon-z8-c3.11-stock",
            upstreams=PINNED_UPSTREAMS,
            enabled_features=AIO_DEFAULT_FEATURES,
            feature_options={"models.subject_detection": selection},
        )
        assert res.status == CompatibilityStatus.PARTIALLY_VERIFIED
        assert res.combination_id == "z8_c311_r32_aio_default"
        assert res.release_eligible is True
        if selection != DEFAULT_MODEL_OPTIONS:
            assert any("non-default option" in w for w in res.warnings)


def test_pairwise_joint_model_options_and_feature_toggles() -> None:
    joint_params: dict[str, tuple[Any, ...]] = {
        **MODEL_OPTION_DOMAINS,
        "fenestra": (False, True),
        "nfp_bundle": (False, True),
        "spaf": (False, True),
        "card_wav": (False, True),
        "models": (False, True),
        "spaf_defaults": (False, True),
        "identity": (False, True),
        "extbank_enabled": (False, True),
    }
    cases = generate_pairwise_cases(joint_params)
    assert cases == generate_pairwise_cases(joint_params)
    _assert_full_pairwise_coverage(joint_params, cases)

    resolver = _make_resolver()
    verified_ids = {
        "z8_c311_r32_aio_default",
        "z8_c311_r32_aio_base_nomodels",
        "z8_c311_r32_base_only",
    }
    observed_statuses: set[CompatibilityStatus] = set()

    for case in cases:
        enabled: list[str] = []
        if case["fenestra"]:
            enabled.append("fenestra.pure_el1")
        if case["nfp_bundle"]:
            enabled.extend(NFP_CAPABILITIES)
        if case["spaf"]:
            enabled.append("spaf.single_point_subject_detection")
        if case["card_wav"]:
            enabled.append("card_wav.custom_shutter_sound")
        if case["models"]:
            enabled.append("models.subject_detection")
        if case["spaf_defaults"]:
            enabled.append("native.spaf_defaults")
        if case["identity"]:
            enabled.append("native.identity")

        disabled_integ = () if case["extbank_enabled"] else ("extbank_persistence",)
        model_opts = {k: case[k] for k in MODEL_OPTION_DOMAINS}

        res1 = resolver.evaluate(
            "nikon-z8-c3.11-stock",
            upstreams=PINNED_UPSTREAMS,
            enabled_features=enabled,
            disabled_integrations=disabled_integ,
            feature_options={"models.subject_detection": model_opts},
        )
        res2 = resolver.evaluate(
            "nikon-z8-c3.11-stock",
            upstreams=PINNED_UPSTREAMS,
            enabled_features=enabled,
            disabled_integrations=disabled_integ,
            feature_options={"models.subject_detection": model_opts},
        )
        assert res1 == res2  # deterministic evaluation
        assert res1.reasons  # every evaluation yields explicit diagnostic reasons
        observed_statuses.add(res1.status)

        if res1.release_eligible:
            assert res1.combination_id in verified_ids
            assert res1.status in (
                CompatibilityStatus.VERIFIED,
                CompatibilityStatus.PARTIALLY_VERIFIED,
            )
            assert case["fenestra"] is True
            if case["spaf"]:
                assert case["extbank_enabled"] is True
        else:
            assert res1.status in (
                CompatibilityStatus.INCOMPATIBLE,
                CompatibilityStatus.UNSUPPORTED,
                CompatibilityStatus.BLOCKED,
                CompatibilityStatus.NOT_TESTED,
            )

        # Structural safety invariants must always hold across every pairwise case
        if not case["fenestra"] and (case["spaf"] or case["card_wav"] or case["spaf_defaults"]):
            assert res1.status == CompatibilityStatus.INCOMPATIBLE
            assert not res1.release_eligible
        if case["spaf"] and not case["extbank_enabled"]:
            assert res1.status == CompatibilityStatus.INCOMPATIBLE
            assert not res1.release_eligible

    assert CompatibilityStatus.INCOMPATIBLE in observed_statuses
    assert CompatibilityStatus.NOT_TESTED in observed_statuses
