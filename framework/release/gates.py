"""Release Gate Evaluator enforcing four independent governance axes from policies/release-gates.yaml."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..audit.engine import AuditReport
from ..core.artifacts import (
    CompatibilityStatus,
    ConflictClassification,
    EvidenceStatus,
    LicenseStatus,
)
from ..modification.manifest import FeatureManifest
from ..planner.build_plan import BuildPlan
from ..validation.models import ValidationReport, coerce_evidence_status


class ReleaseGateError(RuntimeError):
    """Raised when a build fails a mandatory release gate or violates gate policy."""


@dataclass(frozen=True)
class GateEvaluation:
    """Four strictly separated governance statuses plus blocking release decision."""

    gate_profile: str
    technical_build_status: str  # PASS | FAIL
    validation_status: str  # PASS | PARTIAL | FAIL
    license_status: str  # CLEAR | RESTRICTED | UNKNOWN_BLOCKED
    redistribution_status: str  # ALLOWED | INTERNAL_ONLY | BLOCKED
    release_allowed: bool = False
    blocking_reasons: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    compatibility_status: str | None = None
    allow_unverified_override_used: bool = False
    feature_licenses: dict[str, dict[str, str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "gate_profile": self.gate_profile,
            "technical_build_status": self.technical_build_status,
            "validation_status": self.validation_status,
            "license_status": self.license_status,
            "redistribution_status": self.redistribution_status,
            "compatibility_status": self.compatibility_status,
            "release_allowed": self.release_allowed,
            "allow_unverified_override_used": self.allow_unverified_override_used,
            "blocking_reasons": list(self.blocking_reasons),
            "reasons": list(self.reasons),
            "feature_licenses": dict(self.feature_licenses),
        }


class ReleaseGateEvaluator:
    """Evaluates build artifacts strictly against an explicit release-gates policy (zero inline fallback)."""

    def __init__(self, policy: dict[str, Any]) -> None:
        if not isinstance(policy, dict) or not isinstance(policy.get("profiles"), dict) or not policy["profiles"]:
            raise ReleaseGateError(
                "ReleaseGateEvaluator requires an explicit policy dict with 'profiles' "
                "(use ReleaseGateEvaluator.from_yaml_file(path))"
            )
        schema = policy.get("schema")
        if schema is not None and not str(schema).startswith("modfusion-release-gates/"):
            raise ReleaseGateError(
                f"unsupported release gates policy schema: {schema!r}"
            )
        self._policy = policy

    @classmethod
    def from_yaml_file(cls, path: Path) -> ReleaseGateEvaluator:
        p = Path(path)
        if not p.is_file():
            raise ReleaseGateError(f"release gates policy file not found: {p}")
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ReleaseGateError(f"invalid release gates policy YAML: {p}")
        return cls(raw)

    def evaluate(
        self,
        *,
        gate_profile: str,
        plan: BuildPlan,
        audit_report: AuditReport,
        validation_report: ValidationReport,
        feature_manifests: Mapping[str, FeatureManifest],
        compatibility_status: CompatibilityStatus | Any | str | None = None,
        allow_unverified_release: bool = False,
    ) -> GateEvaluation:
        prof_cfg = (self._policy.get("profiles") or {}).get(gate_profile)
        if not isinstance(prof_cfg, dict):
            raise ReleaseGateError(f"unknown release gate profile: {gate_profile!r}")

        allow_unverified_override = bool(prof_cfg.get("allow_unverified_override", False))
        if allow_unverified_release and not allow_unverified_override:
            raise ReleaseGateError(
                f"allow_unverified_release=True is prohibited under gate profile {gate_profile!r} "
                "(Master Prompt §3.19)"
            )

        hard_blocking: list[str] = []
        soft_blocking: list[str] = []
        warnings: list[str] = []

        # ------------------------------------------------------------------
        # 1. Technical build status (audit + unresolved/incompatible conflicts)
        # ------------------------------------------------------------------
        require_audit_pass = bool(prof_cfg.get("require_audit_pass", True))
        block_unresolved = bool(prof_cfg.get("block_unresolved_conflicts", True))
        tech_ok = True

        if require_audit_pass and not audit_report.passed:
            tech_ok = False
            hard_blocking.append("audit gate failed")

        if block_unresolved:
            resolved_ids: set[str] = set()
            for res in plan.resolutions:
                if res.classification in (
                    ConflictClassification.UNRESOLVED,
                    ConflictClassification.INCOMPATIBLE,
                ):
                    tech_ok = False
                    hard_blocking.append(
                        f"conflict {res.conflict.conflict_id!r} has blocking resolution "
                        f"classification {res.classification.value}"
                    )
                    continue
                if res.record.review_status != "approved" or not res.record.executor_implemented:
                    tech_ok = False
                    hard_blocking.append(
                        f"conflict resolution {res.record.conflict_id!r} is not approved/implemented"
                    )
                    continue
                resolved_ids.add(res.conflict.conflict_id)

            for conflict in plan.conflicts:
                if conflict.classification == ConflictClassification.INCOMPATIBLE:
                    tech_ok = False
                    hard_blocking.append(
                        f"incompatible conflict {conflict.conflict_id!r}: {conflict.reason}"
                    )
                elif conflict.conflict_id not in resolved_ids:
                    tech_ok = False
                    hard_blocking.append(
                        f"unresolved conflict {conflict.conflict_id!r} ({conflict.check_kind.value}): "
                        f"{conflict.reason}"
                    )

        tech_status = "PASS" if tech_ok else "FAIL"

        # ------------------------------------------------------------------
        # 2. Compatibility check
        # ------------------------------------------------------------------
        compat_label: str | None = None
        if compatibility_status is not None:
            release_eligible: bool | None = None
            if hasattr(compatibility_status, "status") and not isinstance(
                compatibility_status, CompatibilityStatus
            ):
                compat_enum = CompatibilityStatus(str(compatibility_status.status))
                release_eligible = bool(getattr(compatibility_status, "release_eligible", True))
            elif isinstance(compatibility_status, CompatibilityStatus):
                compat_enum = compatibility_status
            else:
                compat_enum = CompatibilityStatus(str(compatibility_status))
            compat_label = compat_enum.value

            if compat_enum in (
                CompatibilityStatus.INCOMPATIBLE,
                CompatibilityStatus.UNSUPPORTED,
                CompatibilityStatus.BLOCKED,
            ):
                hard_blocking.append(f"compatibility status is {compat_enum.value}")
            elif compat_enum == CompatibilityStatus.NOT_TESTED:
                if allow_unverified_release and allow_unverified_override:
                    warnings.append(
                        "compatibility status is NOT_TESTED (acknowledged via dev allow_unverified_release)"
                    )
                else:
                    soft_blocking.append("compatibility status is NOT_TESTED")
            elif release_eligible is False:
                if allow_unverified_release and allow_unverified_override:
                    warnings.append(
                        f"compatibility assessment not release_eligible ({compat_enum.value}; "
                        "acknowledged via dev allow_unverified_release)"
                    )
                else:
                    soft_blocking.append(
                        f"compatibility assessment is not release_eligible ({compat_enum.value})"
                    )

        # ------------------------------------------------------------------
        # 3. Validation status (V0..V5)
        # ------------------------------------------------------------------
        req_levels = [str(lvl).lower() for lvl in (prof_cfg.get("required_validation_levels") or ())]
        allow_not_tested = {
            str(lvl).lower() for lvl in (prof_cfg.get("allow_not_tested_levels") or ())
        }

        val_ok = True
        overall = coerce_evidence_status(validation_report.overall_status)
        if overall in (
            EvidenceStatus.INVALID,
            EvidenceStatus.UNSUPPORTED,
            EvidenceStatus.UNKNOWN,
            EvidenceStatus.INFERRED,
        ):
            val_ok = False
            hard_blocking.append(f"validation overall_status is {overall.value}")
        elif overall == EvidenceStatus.BLOCKED:
            val_ok = False
            hard_blocking.append("validation overall_status is BLOCKED")

        all_levels = ("v0", "v1", "v2", "v3", "v4", "v5")
        for lvl in all_levels:
            st = coerce_evidence_status(
                validation_report.level_summary.get(lvl, EvidenceStatus.NOT_TESTED.value)
            )
            if lvl in req_levels:
                if st != EvidenceStatus.VERIFIED:
                    val_ok = False
                    if (
                        st == EvidenceStatus.NOT_TESTED
                        and allow_unverified_release
                        and allow_unverified_override
                    ):
                        warnings.append(
                            f"required validation level {lvl.upper()} is NOT_TESTED "
                            "(acknowledged via dev allow_unverified_release)"
                        )
                    else:
                        hard_blocking.append(
                            f"required validation level {lvl.upper()} status is {st.value}"
                        )
            else:
                if st in (
                    EvidenceStatus.INVALID,
                    EvidenceStatus.UNSUPPORTED,
                    EvidenceStatus.UNKNOWN,
                    EvidenceStatus.INFERRED,
                ):
                    val_ok = False
                    hard_blocking.append(f"validation level {lvl.upper()} status is {st.value}")
                elif st == EvidenceStatus.BLOCKED:
                    val_ok = False
                    hard_blocking.append(f"validation level {lvl.upper()} is BLOCKED")
                elif st == EvidenceStatus.NOT_TESTED and lvl not in allow_not_tested:
                    val_ok = False
                    if allow_unverified_release and allow_unverified_override:
                        warnings.append(
                            f"validation level {lvl.upper()} is NOT_TESTED "
                            "(acknowledged via dev allow_unverified_release)"
                        )
                    else:
                        soft_blocking.append(
                            f"validation level {lvl.upper()} is NOT_TESTED and not in allow_not_tested_levels"
                        )

        any_not_tested = any(
            coerce_evidence_status(
                validation_report.level_summary.get(lvl, EvidenceStatus.NOT_TESTED.value)
            )
            == EvidenceStatus.NOT_TESTED
            for lvl in all_levels
        )
        if not val_ok:
            val_status = "FAIL"
        elif any_not_tested or overall == EvidenceStatus.PARTIALLY_VERIFIED:
            val_status = "PARTIAL"
        else:
            val_status = "PASS"

        # ------------------------------------------------------------------
        # 4. License & Redistribution status (strictly independent of tech!)
        # ------------------------------------------------------------------
        enforce_lic = bool(prof_cfg.get("enforce_redistribution_license_gate", True))
        never_promote_unknown = bool(prof_cfg.get("never_promote_unknown_license", True))
        allowed_pub = set(
            prof_cfg.get(
                "allowed_public_license_statuses",
                [
                    LicenseStatus.REDISTRIBUTABLE.value,
                    LicenseStatus.REDISTRIBUTABLE_WITH_CONDITIONS.value,
                ],
            )
        )

        feature_ids = list(
            dict.fromkeys(
                [
                    *plan.feature_order,
                    *(s.modification.feature_id for s in plan.active_steps()),
                ]
            )
        )
        feat_lic: dict[str, dict[str, str]] = {}
        unknown_features: list[str] = []
        restricted_features: list[str] = []

        for fid in feature_ids:
            m = feature_manifests.get(fid)
            if m is None:
                feat_lic[fid] = {
                    "license": "UNKNOWN",
                    "redistribution_status": LicenseStatus.UNKNOWN.value,
                }
                unknown_features.append(fid)
                warnings.append(f"feature {fid!r} has UNKNOWN redistribution license status")
                continue
            rstatus = m.source.redistribution_status.value
            feat_lic[fid] = {
                "license": m.source.license,
                "redistribution_status": rstatus,
                "repository": m.source.repository,
                "revision": m.source.revision,
            }
            if rstatus == LicenseStatus.UNKNOWN.value:
                unknown_features.append(fid)
                warnings.append(f"feature {fid!r} has UNKNOWN redistribution license status")
            elif rstatus not in allowed_pub:
                restricted_features.append(fid)
                warnings.append(f"feature {fid!r} redistribution status is {rstatus}")

        if unknown_features:
            lic_status = "UNKNOWN_BLOCKED" if never_promote_unknown else "RESTRICTED"
            redist_status = "BLOCKED"
            if enforce_lic:
                hard_blocking.append(
                    f"UNKNOWN license status blocks {gate_profile!r} release for features: "
                    f"{unknown_features}"
                )
        elif restricted_features:
            lic_status = "RESTRICTED"
            redist_status = "INTERNAL_ONLY"
            if enforce_lic:
                hard_blocking.append(
                    f"redistribution license gate blocks restricted features under "
                    f"{gate_profile!r}: {restricted_features}"
                )
        else:
            lic_status = "CLEAR"
            redist_status = (
                "ALLOWED"
                if (tech_ok and val_ok and not hard_blocking and not soft_blocking)
                else "BLOCKED"
            )

        blocking_reasons = tuple(dict.fromkeys([*hard_blocking, *soft_blocking]))
        all_reasons = tuple(dict.fromkeys([*blocking_reasons, *warnings]))
        release_allowed = len(blocking_reasons) == 0
        override_used = bool(
            allow_unverified_release and allow_unverified_override and bool(warnings)
        )

        return GateEvaluation(
            gate_profile=gate_profile,
            technical_build_status=tech_status,
            validation_status=val_status,
            license_status=lic_status,
            redistribution_status=redist_status,
            release_allowed=release_allowed,
            blocking_reasons=blocking_reasons,
            reasons=all_reasons,
            compatibility_status=compat_label,
            allow_unverified_override_used=override_used,
            feature_licenses=feat_lic,
        )
