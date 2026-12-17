"""Core data types: FirmwareArtifact, typed Address, Evidence, and License status."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from .ids import deterministic_id, sha256_bytes, sha256_file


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
        if not isinstance(self.value, int) or self.value < 0:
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


class EvidenceLevel(StrEnum):
    """Evidence maturity levels (never auto-inherited across Firmware Profiles)."""

    HYPOTHESIS = "HYPOTHESIS"
    STATIC_VERIFIED = "STATIC_VERIFIED"
    EMULATOR_VERIFIED = "EMULATOR_VERIFIED"
    DEVICE_VERIFIED = "DEVICE_VERIFIED"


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
    level: EvidenceLevel
    profile_id: str
    conclusion: str
    image_sha256: str = ""
    tool_version: str = "0.1.0"
    timestamp: str = ""
    source: str = ""
    references: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "level": self.level.value,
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
        return cls(
            evidence_id=str(data["evidence_id"]),
            level=EvidenceLevel(str(data["level"])),
            profile_id=str(data["profile_id"]),
            conclusion=str(data.get("conclusion", "")),
            image_sha256=str(data.get("image_sha256", "")),
            tool_version=str(data.get("tool_version", "0.1.0")),
            timestamp=str(data.get("timestamp", "")),
            source=str(data.get("source", "")),
            references=tuple(data.get("references", ())),
        )


@dataclass(frozen=True)
class FirmwareArtifact:
    """Immutable descriptor for an input or intermediate firmware binary.

    Rules (Spec 4.1):
    - SHA-256 MUST always be computed from actual bytes.
    - Firmware identity MUST NOT be inferred from filename alone.
    - Every unpack/decrypt/repack creates a new FirmwareArtifact.
    """

    artifact_id: str
    filename: str
    sha256: str
    size: int
    container_format: str
    firmware_identity: str | None = None
    extracted_components: dict[str, str] = field(default_factory=dict)
    path: Path | None = None

    def __post_init__(self) -> None:
        if len(self.sha256) != 64:
            raise ValueError(f"sha256 must be 64 hex chars, got {self.sha256!r}")
        if self.size < 0:
            raise ValueError(f"size must be non-negative, got {self.size}")

    @classmethod
    def from_file(
        cls,
        path: Path,
        container_format: str = "raw",
        firmware_identity: str | None = None,
        extracted_components: dict[str, str] | None = None,
    ) -> FirmwareArtifact:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"firmware artifact not found: {p}")
        digest = sha256_file(p)
        size = p.stat().st_size
        aid = deterministic_id("artifact", {"sha256": digest, "size": size, "format": container_format})
        return cls(
            artifact_id=aid,
            filename=p.name,
            sha256=digest,
            size=size,
            container_format=container_format,
            firmware_identity=firmware_identity,
            extracted_components=dict(extracted_components or {}),
            path=p.resolve(),
        )

    @classmethod
    def from_bytes(
        cls,
        data: bytes | bytearray,
        filename: str = "memory.bin",
        container_format: str = "raw",
        firmware_identity: str | None = None,
        extracted_components: dict[str, str] | None = None,
    ) -> FirmwareArtifact:
        digest = sha256_bytes(data)
        size = len(data)
        aid = deterministic_id("artifact", {"sha256": digest, "size": size, "format": container_format})
        return cls(
            artifact_id=aid,
            filename=filename,
            sha256=digest,
            size=size,
            container_format=container_format,
            firmware_identity=firmware_identity,
            extracted_components=dict(extracted_components or {}),
            path=None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "filename": self.filename,
            "sha256": self.sha256,
            "size": self.size,
            "container_format": self.container_format,
            "firmware_identity": self.firmware_identity,
            "extracted_components": dict(self.extracted_components),
        }
