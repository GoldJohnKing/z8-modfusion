"""Canonical Capability models for ModFusion Next (Master Prompt §3.6)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from importlib import metadata as importlib_metadata
from typing import Any

from ..core.artifacts import EvidenceStatus, ModificationSourceType

_VERIFIED_EQUIVALENCE_STATUSES: frozenset[EvidenceStatus] = frozenset(
    {EvidenceStatus.VERIFIED, EvidenceStatus.PARTIALLY_VERIFIED}
)


def resolve_modfusion_version() -> str:
    """Resolve the active ModFusion package version dynamically at runtime."""
    try:
        return importlib_metadata.version("z8aio")
    except importlib_metadata.PackageNotFoundError:
        return "0.1.0"


class CapabilityResolutionStatus(StrEnum):
    """Resolution outcome for a requested capability."""

    ACTIVE = "ACTIVE"
    SKIPPED_EMBEDDED = "SKIPPED_EMBEDDED"
    CONFLICTING_DUPLICATE = "CONFLICTING_DUPLICATE"
    MISSING = "MISSING"


def _as_str_tuple(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        return (raw,)
    return tuple(str(item) for item in raw)


@dataclass(frozen=True)
class CapabilitySpec:
    """Declarative specification of a provided or embedded capability (Master Prompt §3.6)."""

    capability_id: str
    provider_id: str
    source_type: ModificationSourceType
    provider_version: str
    upstream_id: str | None = None
    upstream_revision: str | None = None
    required_capabilities: tuple[str, ...] = ()
    embedded_capabilities: tuple[str, ...] = ()
    independently_toggleable: bool = True
    alternative_implementations: tuple[str, ...] = ()
    implementation_identity: str = ""
    equivalence_evidence: tuple[str, ...] = ()
    verification_status: EvidenceStatus = EvidenceStatus.UNKNOWN
    compatible_profiles: tuple[str, ...] = ()
    embedded_in_artifact: str | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.capability_id or not isinstance(self.capability_id, str):
            raise ValueError(f"capability_id must be a non-empty string, got {self.capability_id!r}")
        if not self.provider_id or not isinstance(self.provider_id, str):
            raise ValueError(f"provider_id must be a non-empty string, got {self.provider_id!r}")

        src_type = (
            self.source_type
            if isinstance(self.source_type, ModificationSourceType)
            else ModificationSourceType(str(self.source_type))
        )
        ver_status = (
            self.verification_status
            if isinstance(self.verification_status, EvidenceStatus)
            else EvidenceStatus(str(self.verification_status))
        )
        prov_ver = (
            resolve_modfusion_version()
            if str(self.provider_version) == "auto"
            else str(self.provider_version)
        )
        if not prov_ver:
            raise ValueError(
                f"provider_version must be non-empty for {self.capability_id} ({self.provider_id})"
            )

        object.__setattr__(self, "source_type", src_type)
        object.__setattr__(self, "provider_version", prov_ver)
        object.__setattr__(
            self,
            "upstream_id",
            str(self.upstream_id) if self.upstream_id not in (None, "") else None,
        )
        object.__setattr__(
            self,
            "upstream_revision",
            str(self.upstream_revision).strip()
            if self.upstream_revision not in (None, "")
            else None,
        )
        object.__setattr__(
            self, "required_capabilities", _as_str_tuple(self.required_capabilities)
        )
        object.__setattr__(
            self, "embedded_capabilities", _as_str_tuple(self.embedded_capabilities)
        )
        object.__setattr__(
            self, "independently_toggleable", bool(self.independently_toggleable)
        )
        object.__setattr__(
            self,
            "alternative_implementations",
            _as_str_tuple(self.alternative_implementations),
        )
        object.__setattr__(
            self, "implementation_identity", str(self.implementation_identity or "").strip()
        )
        object.__setattr__(
            self,
            "equivalence_evidence",
            tuple(e.strip() for e in _as_str_tuple(self.equivalence_evidence) if e.strip()),
        )
        object.__setattr__(self, "verification_status", ver_status)
        object.__setattr__(self, "compatible_profiles", _as_str_tuple(self.compatible_profiles))
        object.__setattr__(
            self,
            "embedded_in_artifact",
            str(self.embedded_in_artifact)
            if self.embedded_in_artifact not in (None, "")
            else None,
        )
        object.__setattr__(self, "notes", str(self.notes or ""))

    @property
    def is_embedded(self) -> bool:
        return self.embedded_in_artifact is not None

    @property
    def is_verified_for_equivalence(self) -> bool:
        return self.verification_status in _VERIFIED_EQUIVALENCE_STATUSES

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability_id": self.capability_id,
            "provider_id": self.provider_id,
            "source_type": self.source_type.value,
            "provider_version": self.provider_version,
            "upstream_id": self.upstream_id,
            "upstream_revision": self.upstream_revision,
            "required_capabilities": list(self.required_capabilities),
            "embedded_capabilities": list(self.embedded_capabilities),
            "independently_toggleable": self.independently_toggleable,
            "alternative_implementations": list(self.alternative_implementations),
            "implementation_identity": self.implementation_identity,
            "equivalence_evidence": list(self.equivalence_evidence),
            "verification_status": self.verification_status.value,
            "compatible_profiles": list(self.compatible_profiles),
            "embedded_in_artifact": self.embedded_in_artifact,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CapabilitySpec:
        raw_ver = data.get("provider_version")
        if raw_ver is None:
            raw_ver = "auto"
        return cls(
            capability_id=str(data["capability_id"]),
            provider_id=str(data["provider_id"]),
            source_type=ModificationSourceType(str(data["source_type"])),
            provider_version=str(raw_ver),
            upstream_id=data.get("upstream_id"),
            upstream_revision=data.get("upstream_revision"),
            required_capabilities=_as_str_tuple(data.get("required_capabilities")),
            embedded_capabilities=_as_str_tuple(data.get("embedded_capabilities")),
            independently_toggleable=bool(data.get("independently_toggleable", True)),
            alternative_implementations=_as_str_tuple(data.get("alternative_implementations")),
            implementation_identity=str(data.get("implementation_identity", "")),
            equivalence_evidence=_as_str_tuple(data.get("equivalence_evidence")),
            verification_status=EvidenceStatus(
                str(data.get("verification_status", EvidenceStatus.UNKNOWN.value))
            ),
            compatible_profiles=_as_str_tuple(data.get("compatible_profiles")),
            embedded_in_artifact=data.get("embedded_in_artifact"),
            notes=str(data.get("notes", "")),
        )


@dataclass(frozen=True)
class CapabilityResolution:
    """Resolution result for a requested capability, preserving embedded provenance."""

    capability_id: str
    status: CapabilityResolutionStatus
    provider_id: str | None = None
    embedded_by_provider: str | None = None
    original_upstream_id: str | None = None
    original_revision: str | None = None
    embedded_upstream_id: str | None = None
    embedded_revision: str | None = None
    embedded_in_artifact: str | None = None
    implementation_identity: str = ""
    equivalence_evidence: tuple[str, ...] = ()
    verification_status: EvidenceStatus = EvidenceStatus.UNKNOWN
    reason: str = ""
    embedding_provider_revision_mismatch: bool = False

    def __post_init__(self) -> None:
        st = (
            self.status
            if isinstance(self.status, CapabilityResolutionStatus)
            else CapabilityResolutionStatus(str(self.status))
        )
        ver = (
            self.verification_status
            if isinstance(self.verification_status, EvidenceStatus)
            else EvidenceStatus(str(self.verification_status))
        )
        object.__setattr__(self, "status", st)
        object.__setattr__(self, "verification_status", ver)
        object.__setattr__(self, "equivalence_evidence", _as_str_tuple(self.equivalence_evidence))

    def to_dict(self) -> dict[str, Any]:
        return {
            "capability_id": self.capability_id,
            "status": self.status.value,
            "provider_id": self.provider_id,
            "embedded_by_provider": self.embedded_by_provider,
            "original_upstream_id": self.original_upstream_id,
            "original_revision": self.original_revision,
            "embedded_upstream_id": self.embedded_upstream_id,
            "embedded_revision": self.embedded_revision,
            "embedded_in_artifact": self.embedded_in_artifact,
            "implementation_identity": self.implementation_identity,
            "equivalence_evidence": list(self.equivalence_evidence),
            "verification_status": self.verification_status.value,
            "reason": self.reason,
            "embedding_provider_revision_mismatch": self.embedding_provider_revision_mismatch,
        }
