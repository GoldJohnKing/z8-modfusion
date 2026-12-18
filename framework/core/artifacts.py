"""Core data types: canonical vocabularies, FirmwareArtifact, typed Address, and Evidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from .ids import deterministic_id, sha256_bytes, sha256_file

_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


class AddressSpace(StrEnum):
    """Explicit address space identifiers; never mix VA and file offsets untyped."""

    FILE_OFFSET = "FILE_OFFSET"
    MAIN_VA = "MAIN_VA"
    MODULE_OFFSET = "MODULE_OFFSET"
    RAM_VA = "RAM_VA"
    PACKET_OFFSET = "PACKET_OFFSET"
    RESOURCE_ID = "RESOURCE_ID"

    @classmethod
    def normalize(cls, space: str) -> str:
        """Normalize legacy/YAML shorthand names to canonical AddressSpace values."""
        aliases = {
            "main_file": cls.FILE_OFFSET.value,
            "file_offset": cls.FILE_OFFSET.value,
            "main_va": cls.MAIN_VA.value,
            "virtual_address": cls.MAIN_VA.value,
            "module_offset": cls.MODULE_OFFSET.value,
            "runtime_ram": cls.RAM_VA.value,
            "ram_va": cls.RAM_VA.value,
            "runtime_address": cls.RAM_VA.value,
            "packet_offset": cls.PACKET_OFFSET.value,
            "resource_id": cls.RESOURCE_ID.value,
        }
        key = space.strip()
        if key in cls._value2member_map_:
            return key
        lower = key.lower()
        if lower in aliases:
            return aliases[lower]
        return key


@dataclass(frozen=True)
class Address:
    """A typed address bound to an explicit address space."""

    space: str
    value: int

    def __post_init__(self) -> None:
        if not self.space or not isinstance(self.space, str):
            raise ValueError(f"Address space must be a non-empty string, got {self.space!r}")
        if not isinstance(self.value, int) or isinstance(self.value, bool) or self.value < 0:
            raise ValueError(f"Address value must be a non-negative int, got {self.value!r}")
        object.__setattr__(self, "space", AddressSpace.normalize(self.space))

    def offset_by(self, delta: int) -> Address:
        new_val = self.value + delta
        if new_val < 0:
            raise ValueError(f"Address offset underflow: {self.value:#x} + {delta}")
        return Address(space=self.space, value=new_val)

    def to_dict(self) -> dict[str, Any]:
        return {"space": self.space, "value": hex(self.value)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Address:
        raw = data["value"]
        val = int(raw, 0) if isinstance(raw, str) else int(raw)
        return cls(space=str(data["space"]), value=val)

    def __str__(self) -> str:
        return f"{self.space}:{self.value:#x}"


class EvidenceStatus(StrEnum):
    """Canonical 8-state evidence status vocabulary (Master Prompt §1.6 & §3.9)."""

    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    INFERRED = "INFERRED"
    UNKNOWN = "UNKNOWN"
    UNSUPPORTED = "UNSUPPORTED"
    BLOCKED = "BLOCKED"
    NOT_TESTED = "NOT_TESTED"
    INVALID = "INVALID"


class VerificationScope(StrEnum):
    """Canonical verification scope vocabulary (Master Prompt §1.6)."""

    STATIC_ANALYSIS = "STATIC_ANALYSIS"
    BINARY_DIFF = "BINARY_DIFF"
    OFFLINE_BUILD = "OFFLINE_BUILD"
    EMULATOR = "EMULATOR"
    QEMU = "QEMU"
    HISTORICAL_DEVICE = "HISTORICAL_DEVICE"
    DEVICE_NOT_TESTED = "DEVICE_NOT_TESTED"


class CompatibilityStatus(StrEnum):
    """Canonical 6-state compatibility matrix vocabulary (Master Prompt §3.10)."""

    VERIFIED = "VERIFIED"
    PARTIALLY_VERIFIED = "PARTIALLY_VERIFIED"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNSUPPORTED = "UNSUPPORTED"
    BLOCKED = "BLOCKED"
    NOT_TESTED = "NOT_TESTED"


class ConflictClassification(StrEnum):
    """Canonical 5-state conflict classification vocabulary (Master Prompt §3.14)."""

    IDENTICAL = "IDENTICAL"
    COMPOSABLE = "COMPOSABLE"
    MUTUALLY_EXCLUSIVE = "MUTUALLY_EXCLUSIVE"
    INCOMPATIBLE = "INCOMPATIBLE"
    UNRESOLVED = "UNRESOLVED"


class ModificationSourceType(StrEnum):
    """Canonical 3-state modification origin vocabulary (Master Prompt §3.12)."""

    UPSTREAM_DERIVED = "UPSTREAM_DERIVED"
    MODFUSION_NATIVE = "MODFUSION_NATIVE"
    INTEGRATION_DERIVED = "INTEGRATION_DERIVED"


class LicenseStatus(StrEnum):
    """Redistribution/license status, gated independently of technical build status."""

    REDISTRIBUTABLE = "REDISTRIBUTABLE"
    REDISTRIBUTABLE_WITH_CONDITIONS = "REDISTRIBUTABLE_WITH_CONDITIONS"
    INTERNAL_ONLY = "INTERNAL_ONLY"
    PERMISSION_REQUIRED = "PERMISSION_REQUIRED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class EvidenceRecord:
    """Audit-grade evidence record bound to a specific Firmware Profile & image hash."""

    evidence_id: str
    profile_id: str
    conclusion: str = ""
    status: EvidenceStatus = EvidenceStatus.UNKNOWN
    scope: VerificationScope = VerificationScope.STATIC_ANALYSIS
    image_sha256: str = ""
    tool_version: str = "0.1.0"
    timestamp: str = ""
    source: str = ""
    references: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "status": self.status.value,
            "scope": self.scope.value,
            "profile_id": self.profile_id,
            "tool_version": self.tool_version,
            "timestamp": self.timestamp,
            "source": self.source,
            "image_sha256": self.image_sha256,
            "conclusion": self.conclusion,
            "references": list(self.references),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvidenceRecord:
        status_raw = data.get("status", EvidenceStatus.UNKNOWN.value)
        scope_raw = data.get("scope", VerificationScope.STATIC_ANALYSIS.value)
        return cls(
            evidence_id=str(data["evidence_id"]),
            profile_id=str(data["profile_id"]),
            conclusion=str(data.get("conclusion", "")),
            status=EvidenceStatus(str(status_raw)),
            scope=VerificationScope(str(scope_raw)),
            image_sha256=str(data.get("image_sha256", "")),
            tool_version=str(data.get("tool_version", "0.1.0")),
            timestamp=str(data.get("timestamp", "")),
            source=str(data.get("source", "")),
            references=tuple(str(r) for r in (data.get("references") or ())),
        )


@dataclass(frozen=True)
class FirmwareArtifact:
    """Immutable descriptor for an input, intermediate, or output firmware binary.

    Rules:
    - SHA-256 MUST always be computed from actual bytes (no placeholder zeros on real artifacts).
    - Firmware identity MUST NOT be inferred from filename alone.
    - Every unpack/decrypt/transform/repack produces a new FirmwareArtifact linked by parent_artifact_ids.
    """

    artifact_id: str
    filename: str
    sha256: str
    size: int
    container_format: str
    firmware_identity: str | None = None
    extracted_components: dict[str, str] = field(default_factory=dict)
    path: Path | None = None
    role: str = "raw"
    profile_id: str | None = None
    parent_artifact_ids: tuple[str, ...] = ()
    upstream_revisions: dict[str, str] = field(default_factory=dict)
    embedded_capabilities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.size < 0:
            raise ValueError(f"size must be non-negative, got {self.size}")
        is_valid_hex_64 = len(self.sha256) == 64 and all(c in _HEX_CHARS for c in self.sha256)
        if self.container_format != "planned":
            if not is_valid_hex_64 or self.sha256 == "0" * 64:
                raise ValueError(
                    f"sha256 must be a valid non-zero 64-char hex digest for "
                    f"container_format={self.container_format!r}, got {self.sha256!r}"
                )
        elif self.sha256 and not is_valid_hex_64:
            raise ValueError(
                f"planned artifact sha256 must be empty or 64 hex chars, got {self.sha256!r}"
            )
        object.__setattr__(self, "parent_artifact_ids", tuple(self.parent_artifact_ids))
        object.__setattr__(self, "embedded_capabilities", tuple(self.embedded_capabilities))

    @classmethod
    def from_file(
        cls,
        path: Path,
        container_format: str = "raw",
        firmware_identity: str | None = None,
        extracted_components: dict[str, str] | None = None,
        *,
        role: str = "raw",
        profile_id: str | None = None,
        parent_artifact_ids: tuple[str, ...] = (),
        upstream_revisions: dict[str, str] | None = None,
        embedded_capabilities: tuple[str, ...] = (),
    ) -> FirmwareArtifact:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"firmware artifact not found: {p}")
        digest = sha256_file(p)
        size = p.stat().st_size
        aid = deterministic_id(
            "artifact", {"sha256": digest, "size": size, "format": container_format}
        )
        return cls(
            artifact_id=aid,
            filename=p.name,
            sha256=digest,
            size=size,
            container_format=container_format,
            firmware_identity=firmware_identity,
            extracted_components=dict(extracted_components or {}),
            path=p.resolve(),
            role=role,
            profile_id=profile_id,
            parent_artifact_ids=tuple(parent_artifact_ids),
            upstream_revisions=dict(upstream_revisions or {}),
            embedded_capabilities=tuple(embedded_capabilities),
        )

    @classmethod
    def from_bytes(
        cls,
        data: bytes | bytearray,
        filename: str = "memory.bin",
        container_format: str = "raw",
        firmware_identity: str | None = None,
        extracted_components: dict[str, str] | None = None,
        *,
        role: str = "raw",
        profile_id: str | None = None,
        parent_artifact_ids: tuple[str, ...] = (),
        upstream_revisions: dict[str, str] | None = None,
        embedded_capabilities: tuple[str, ...] = (),
    ) -> FirmwareArtifact:
        digest = sha256_bytes(data)
        size = len(data)
        aid = deterministic_id(
            "artifact", {"sha256": digest, "size": size, "format": container_format}
        )
        return cls(
            artifact_id=aid,
            filename=filename,
            sha256=digest,
            size=size,
            container_format=container_format,
            firmware_identity=firmware_identity,
            extracted_components=dict(extracted_components or {}),
            path=None,
            role=role,
            profile_id=profile_id,
            parent_artifact_ids=tuple(parent_artifact_ids),
            upstream_revisions=dict(upstream_revisions or {}),
            embedded_capabilities=tuple(embedded_capabilities),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "filename": self.filename,
            "sha256": self.sha256,
            "size": self.size,
            "container_format": self.container_format,
            "role": self.role,
            "profile_id": self.profile_id,
            "firmware_identity": self.firmware_identity,
            "parent_artifact_ids": list(self.parent_artifact_ids),
            "upstream_revisions": dict(self.upstream_revisions),
            "embedded_capabilities": list(self.embedded_capabilities),
            "extracted_components": dict(self.extracted_components),
        }
