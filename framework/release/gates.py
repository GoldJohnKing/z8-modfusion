"""Release Gate Evaluator keeping technical, validation, license, and redistribution independent."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..audit.engine import AuditReport
from ..core.artifacts import LicenseStatus
from ..modification.manifest import FeatureManifest
from ..planner.build_plan import BuildPlan
from ..validation.models import ValidationReport, ValidationStatus


class ReleaseGateError(RuntimeError):
    """Raised when a build fails a mandatory release gate."""


@dataclass(frozen=True)
class GateEvaluation:
    """Four strictly separated statuses per Spec Section 19.5."""

    gate_profile: str
    technical_build_status: str  # PASS | FAIL
    validation_status: str  # PASS | PARTIAL | FAIL
    license_status: str  # CLEAR | RESTRICTED | UNKNOWN_BLOCKED
    redistribution_status: str  # ALLOWED | INTERNAL_ONLY | BLOCKED
    reasons: tuple[str, ...] = ()
    feature_licenses: dict[str, dict[str, str]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "gate_profile": self.gate_profile,
            "technical_build_status": self.technical_build_status,
            "validation_status": self.validation_status,
            "license_status": self.license_status,
            "redistribution_status": self.redistribution_status,
            "reasons": list(self.reasons),
            "feature_licenses": dict(self.feature_licenses),
        }


class ReleaseGateEvaluator:
    """Evaluates build artifacts against policies/release-gates.yaml."""

    def __init__(self, policy: dict[str, Any] | None = None) -> None:
        self._policy = policy or {
            "profiles": {
                "dev": {
                    "require_audit_pass": True,
                    "required_validation_levels": ["V0", "V1", "V2"],
                    "enforce_redistribution_license_gate": False,
                },
                "release": {
                    "require_audit_pass": True,
                    "required_validation_levels": ["V0", "V1", "V2"],
                    "enforce_redistribution_license_gate": True,
                    "allowed_public_license_statuses": [
                        LicenseStatus.REDISTRIBUTABLE.value,
                        LicenseStatus.REDISTRIBUTABLE_WITH_CONDITIONS.value,
                    ],
                },
            }
        }

    @classmethod
    def from_yaml_file(cls, path: Path) -> ReleaseGateEvaluator:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(raw)

    def evaluate(
        self,
        *,
        gate_profile: str,
        plan: BuildPlan,
        audit_report: AuditReport,
        validation_report: ValidationReport,
        feature_manifests: dict[str, FeatureManifest],
    ) -> GateEvaluation:
        prof_cfg = (self._policy.get("profiles") or {}).get(gate_profile)
        if prof_cfg is None:
            raise ReleaseGateError(f"unknown release gate profile: {gate_profile!r}")

        reasons: list[str] = []

        # 1. Technical build status
        tech_ok = audit_report.passed
        if not tech_ok:
            reasons.append("audit gate failed")
        tech_status = "PASS" if tech_ok else "FAIL"

        # 2. Validation status
        req_levels = [lvl.lower() for lvl in prof_cfg.get("required_validation_levels", [])]
        val_ok = validation_report.passed
        for lvl in req_levels:
            st = validation_report.level_summary.get(lvl, ValidationStatus.NOT_TESTED.value)
            if st != ValidationStatus.PASS.value:
                val_ok = False
                reasons.append(f"required validation level {lvl.upper()} status is {st}")
        if not val_ok:
            val_status = "FAIL"
        elif any(
            validation_report.level_summary.get(lvl) == ValidationStatus.NOT_TESTED.value
            for lvl in ("v3", "v4", "v5")
        ):
            val_status = "PARTIAL"
        else:
            val_status = "PASS"

        # 3. License & 4. Redistribution status (strictly independent of technical build!)
        allowed_pub = set(
            prof_cfg.get(
                "allowed_public_license_statuses",
                [
                    LicenseStatus.REDISTRIBUTABLE.value,
                    LicenseStatus.REDISTRIBUTABLE_WITH_CONDITIONS.value,
                ],
            )
        )
        feat_lic: dict[str, dict[str, str]] = {}
        has_unknown = False
        has_restricted = False
        for fid in plan.feature_order:
            m = feature_manifests.get(fid)
            if m is None:
                feat_lic[fid] = {
                    "license": "UNKNOWN",
                    "redistribution_status": LicenseStatus.UNKNOWN.value,
                }
                has_unknown = True
                continue
            rstatus = m.source.redistribution_status.value
            feat_lic[fid] = {
                "license": m.source.license,
                "redistribution_status": rstatus,
                "repository": m.source.repository,
                "revision": m.source.revision,
            }
            if rstatus == LicenseStatus.UNKNOWN.value:
                has_unknown = True
                reasons.append(f"feature {fid!r} has UNKNOWN redistribution license status")
            elif rstatus not in allowed_pub:
                has_restricted = True
                reasons.append(f"feature {fid!r} redistribution status is {rstatus}")

        if has_unknown:
            lic_status = "UNKNOWN_BLOCKED"
            redist_status = "BLOCKED"
        elif has_restricted:
            lic_status = "RESTRICTED"
            redist_status = "INTERNAL_ONLY"
        else:
            lic_status = "CLEAR"
            redist_status = "ALLOWED" if (tech_ok and val_ok) else "BLOCKED"

        return GateEvaluation(
            gate_profile=gate_profile,
            technical_build_status=tech_status,
            validation_status=val_status,
            license_status=lic_status,
            redistribution_status=redist_status,
            reasons=tuple(reasons),
            feature_licenses=feat_lic,
        )
