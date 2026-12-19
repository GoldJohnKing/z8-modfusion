"""Validation levels (V0-V5), TestSpec, ValidationResult, and ValidationReport."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..core.artifacts import CompatibilityStatus, EvidenceStatus, VerificationScope


class ValidationLevel(StrEnum):
    V0 = "V0"  # Input & preconditions (hash, profile, upstreams, preimage)
    V1 = "V1"  # Binary integrity (length, boot copy end, Build ID, container CRC)
    V2 = "V2"  # Static semantics & unit emulation (Capstone, Unicorn, NFP parity)
    V3 = "V3"  # Automated non-UI system emulation (z8-qemu S1..S3c)
    V4 = "V4"  # Interactive UI verification in z8-qemu (manual/user-confirmed; NOT_TESTED)
    V5 = "V5"  # Physical device flashing (prohibited by Master Prompt §1.6; NOT_TESTED)


class ValidationStatus(StrEnum):
    """Compatibility alias projecting legacy PASS/FAIL/PARTIAL onto canonical EvidenceStatus."""

    PASS = EvidenceStatus.VERIFIED.value
    FAIL = EvidenceStatus.INVALID.value
    PARTIAL = EvidenceStatus.PARTIALLY_VERIFIED.value
    NOT_TESTED = EvidenceStatus.NOT_TESTED.value
    BLOCKED = EvidenceStatus.BLOCKED.value
    SKIPPED = "SKIPPED"


_LEGACY_STATUS_COERCION: dict[str, EvidenceStatus] = {
    "PASS": EvidenceStatus.VERIFIED,
    "FAIL": EvidenceStatus.INVALID,
    "PARTIAL": EvidenceStatus.PARTIALLY_VERIFIED,
    "SKIPPED": EvidenceStatus.NOT_TESTED,
}


def coerce_evidence_status(raw: EvidenceStatus | ValidationStatus | str) -> EvidenceStatus:
    """Coerce canonical EvidenceStatus or legacy ValidationStatus string to EvidenceStatus."""
    if isinstance(raw, EvidenceStatus):
        return raw
    text = str(raw)
    if text in _LEGACY_STATUS_COERCION:
        return _LEGACY_STATUS_COERCION[text]
    return EvidenceStatus(text)


@dataclass(frozen=True)
class TestSpec:
    __test__ = False
    test_id: str
    feature_id: str
    level: ValidationLevel
    applies_to_profiles: tuple[str, ...] = ()
    fixture_type: str = "static"  # static | emulator | device
    scope_tags: tuple[str, ...] = ()
    assertions: tuple[str, ...] = ()
    required_evidence: tuple[str, ...] = ()
    version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.test_id,
            "feature": self.feature_id,
            "level": self.level.value,
            "applies_to": list(self.applies_to_profiles),
            "fixture_type": self.fixture_type,
            "scope_tags": list(self.scope_tags),
            "assertions": list(self.assertions),
            "required_evidence": list(self.required_evidence),
            "version": self.version,
        }


@dataclass(frozen=True)
class ValidationResult:
    """Single validation check outcome strictly using canonical `EvidenceStatus`.

    `passed` is derived automatically and is True ONLY for `EvidenceStatus.VERIFIED`.
    `NOT_TESTED`, `INVALID`, `BLOCKED`, `UNSUPPORTED`, `UNKNOWN`, `INFERRED`, and
    `PARTIALLY_VERIFIED` all have `passed == False`.
    """

    test_id: str
    level: ValidationLevel
    status: EvidenceStatus
    message: str
    feature_id: str | None = None
    profile_id: str = ""
    build_id: str | None = None
    scope: VerificationScope = VerificationScope.STATIC_ANALYSIS
    evidence: dict[str, Any] = field(default_factory=dict)
    passed: bool = field(init=False)

    def __post_init__(self) -> None:
        st = coerce_evidence_status(self.status)
        sc = (
            self.scope
            if isinstance(self.scope, VerificationScope)
            else VerificationScope(str(self.scope))
        )
        lvl = (
            self.level
            if isinstance(self.level, ValidationLevel)
            else ValidationLevel(str(self.level))
        )
        object.__setattr__(self, "level", lvl)
        object.__setattr__(self, "status", st)
        object.__setattr__(self, "scope", sc)
        object.__setattr__(self, "passed", st == EvidenceStatus.VERIFIED)

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "level": self.level.value,
            "status": self.status.value,
            "passed": self.passed,
            "scope": self.scope.value,
            "message": self.message,
            "feature_id": self.feature_id,
            "profile_id": self.profile_id,
            "build_id": self.build_id,
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class ValidationReport:
    """Aggregated V0-V5 validation report exposing honest `overall_status`."""

    schema: str
    profile_id: str
    build_id: str | None
    feature_combination: tuple[str, ...]
    level_summary: dict[str, str]
    results: tuple[ValidationResult, ...]
    passed: bool
    overall_status: EvidenceStatus = EvidenceStatus.NOT_TESTED

    def __post_init__(self) -> None:
        st = coerce_evidence_status(self.overall_status)
        # Never permit overall_status == VERIFIED when any level is NOT_TESTED
        if st == EvidenceStatus.VERIFIED and any(
            v == EvidenceStatus.NOT_TESTED.value for v in self.level_summary.values()
        ):
            st = EvidenceStatus.PARTIALLY_VERIFIED
        object.__setattr__(self, "overall_status", st)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "profile_id": self.profile_id,
            "build_id": self.build_id,
            "feature_combination": list(self.feature_combination),
            "passed": self.passed,
            "overall_status": self.overall_status.value,
            "levels": dict(self.level_summary),
            "results": [r.to_dict() for r in self.results],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


__all__ = [
    "CompatibilityStatus",
    "EvidenceStatus",
    "TestSpec",
    "ValidationLevel",
    "ValidationReport",
    "ValidationResult",
    "ValidationStatus",
    "VerificationScope",
    "coerce_evidence_status",
]
