"""Validation levels (V0-V5), TestSpec, ValidationResult, and CompatibilityMatrix (Spec 10)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml


class ValidationLevel(StrEnum):
    V0 = "V0"  # Input & preconditions (hash, profile, preimage)
    V1 = "V1"  # Binary integrity (length, CRC, repack, identity)
    V2 = "V2"  # Static semantics (disassembly, branch targets, structure layout, hooks)
    V3 = "V3"  # System emulation (QEMU boot, runtime state, probes)
    V4 = "V4"  # Feature integration (multi-feature combinations, persistence, edge cases)
    V5 = "V5"  # Real device verification


class ValidationStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    PARTIAL = "PARTIAL"
    NOT_TESTED = "NOT_TESTED"
    SKIPPED = "SKIPPED"


class CompatibilityStatus(StrEnum):
    """Exact 6 compatibility statuses (Spec 10.4). Never auto-promoted from 'no conflicts'."""

    SUPPORTED = "SUPPORTED"
    PARTIAL = "PARTIAL"
    NEEDS_ADAPTATION = "NEEDS_ADAPTATION"
    INCOMPATIBLE = "INCOMPATIBLE"
    NOT_TESTED = "NOT_TESTED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class TestSpec:
    __test__ = False
    test_id: str
    feature_id: str
    level: ValidationLevel
    applies_to_profiles: tuple[str, ...] = ()
    fixture_type: str = "static"  # static | emulator | device
    scope_tags: tuple[str, ...] = ()  # e.g. ("model-payload", "hook", "persistence", "boot-chain")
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
    test_id: str
    level: ValidationLevel
    status: ValidationStatus
    message: str
    feature_id: str | None = None
    profile_id: str = ""
    build_id: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "test_id": self.test_id,
            "level": self.level.value,
            "status": self.status.value,
            "message": self.message,
            "feature_id": self.feature_id,
            "profile_id": self.profile_id,
            "build_id": self.build_id,
            "evidence": dict(self.evidence),
        }


@dataclass(frozen=True)
class ValidationReport:
    schema: str
    profile_id: str
    build_id: str | None
    feature_combination: tuple[str, ...]
    level_summary: dict[str, str]
    results: tuple[ValidationResult, ...]
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "profile_id": self.profile_id,
            "build_id": self.build_id,
            "feature_combination": list(self.feature_combination),
            "passed": self.passed,
            "levels": dict(self.level_summary),
            "results": [r.to_dict() for r in self.results],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


@dataclass(frozen=True)
class CompatibilityEntry:
    feature_id: str
    profile_id: str
    combination: tuple[str, ...]
    status: CompatibilityStatus
    evidence_level: str = "HYPOTHESIS"
    build_id: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature": self.feature_id,
            "profile": self.profile_id,
            "combination": list(self.combination),
            "status": self.status.value,
            "evidence_level": self.evidence_level,
            "build_id": self.build_id,
            "notes": self.notes,
        }


class CompatibilityMatrix:
    """Evidence-backed Feature x Firmware Profile x Combination matrix (Spec 10.4)."""

    def __init__(self, entries: list[CompatibilityEntry] | None = None) -> None:
        self._entries: list[CompatibilityEntry] = list(entries or [])

    @classmethod
    def from_yaml_file(cls, path: Path) -> CompatibilityMatrix:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        entries: list[CompatibilityEntry] = []
        for item in raw.get("entries") or []:
            entries.append(
                CompatibilityEntry(
                    feature_id=str(item["feature"]),
                    profile_id=str(item["profile"]),
                    combination=tuple(sorted(str(x) for x in (item.get("combination") or ()))),
                    status=CompatibilityStatus(str(item["status"])),
                    evidence_level=str(item.get("evidence_level", "HYPOTHESIS")),
                    build_id=str(item["build_id"]) if item.get("build_id") is not None else None,
                    notes=str(item.get("notes", "")),
                )
            )
        return cls(entries)

    def query_feature(self, feature_id: str) -> list[CompatibilityEntry]:
        return [e for e in self._entries if e.feature_id == feature_id]

    def status_for(
        self,
        feature_id: str,
        profile_id: str,
        combination: list[str] | tuple[str, ...] | None = None,
    ) -> CompatibilityStatus:
        """Fail-closed lookup: returns NOT_TESTED when no explicit evidence exists."""
        comb_set = set(combination) if combination is not None else None
        for e in self._entries:
            if e.feature_id != feature_id or e.profile_id != profile_id:
                continue
            if comb_set is None or set(e.combination) == comb_set or comb_set <= set(e.combination):
                return e.status
        return CompatibilityStatus.NOT_TESTED

    def all_entries(self) -> list[CompatibilityEntry]:
        return list(self._entries)
