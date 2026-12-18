"""Declarative Adapter input/output contract schema (Master Prompt §3.3 & §3.5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import EvidenceStatus


class AdapterKind(StrEnum):
    SOURCE = "source"
    BUILD = "build"
    BINARY = "binary"
    HYBRID = "hybrid"


@dataclass(frozen=True)
class AdapterInputContract:
    """Declared input artifact requirement for an Adapter."""

    artifact_type: str
    required_firmware_profile: str
    accepted_state: str = "pristine_stock_only"
    required_sha256: str | None = None
    required_size: int | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AdapterInputContract:
        return cls(
            artifact_type=str(data["artifact_type"]),
            required_firmware_profile=str(data["required_firmware_profile"]),
            accepted_state=str(data.get("accepted_state", "pristine_stock_only")),
            required_sha256=data.get("required_sha256"),
            required_size=int(data["required_size"]) if data.get("required_size") is not None else None,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_type": self.artifact_type,
            "required_firmware_profile": self.required_firmware_profile,
            "accepted_state": self.accepted_state,
            "required_sha256": self.required_sha256,
            "required_size": self.required_size,
        }


@dataclass(frozen=True)
class AdapterContract:
    """Machine-readable Adapter contract loaded from `adapter.yaml`."""

    adapter_id: str
    adapter_type: AdapterKind
    version: str
    upstream_id: str
    upstream_revision: str
    inputs: tuple[AdapterInputContract, ...] = ()
    source_dependencies: tuple[str, ...] = ()
    required_capabilities: tuple[str, ...] = ()
    required_artifacts: tuple[str, ...] = ()
    provides_capabilities: tuple[str, ...] = ()
    embeds_capabilities: tuple[str, ...] = ()
    output_artifact_type: str | None = None
    output_firmware_profile: str | None = None
    toolchains: tuple[str, ...] = ()
    preconditions: tuple[str, ...] = ()
    postconditions: tuple[str, ...] = ()
    verification_status: EvidenceStatus = EvidenceStatus.PARTIALLY_VERIFIED
    source_path: Path | None = None

    @classmethod
    def from_yaml_file(cls, path: Path) -> AdapterContract:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict) or "adapter" not in raw:
            raise ValueError(f"invalid adapter contract YAML: {path}")
        meta = raw["adapter"]
        deps = raw.get("dependencies") or {}
        prov = raw.get("provides") or {}
        out = raw.get("output") or {}
        val = raw.get("validation") or {}
        return cls(
            adapter_id=str(meta["id"]),
            adapter_type=AdapterKind(str(meta["type"])),
            version=str(meta.get("version", "1.0.0")),
            upstream_id=str(meta["upstream_id"]),
            upstream_revision=str(meta["upstream_revision"]),
            inputs=tuple(AdapterInputContract.from_dict(x) for x in (raw.get("inputs") or ())),
            source_dependencies=tuple(str(x) for x in (deps.get("source_dependencies") or ())),
            required_capabilities=tuple(str(x) for x in (deps.get("required_capabilities") or ())),
            required_artifacts=tuple(str(x) for x in (deps.get("required_artifacts") or ())),
            provides_capabilities=tuple(str(x) for x in (prov.get("capabilities") or ())),
            embeds_capabilities=tuple(str(x) for x in (prov.get("embedded_capabilities") or ())),
            output_artifact_type=out.get("artifact_type"),
            output_firmware_profile=out.get("firmware_profile"),
            toolchains=tuple(str(x) for x in (raw.get("toolchains") or ())),
            preconditions=tuple(str(x) for x in (val.get("preconditions") or ())),
            postconditions=tuple(str(x) for x in (val.get("postconditions") or ())),
            verification_status=EvidenceStatus(
                str(val.get("verification_status", EvidenceStatus.PARTIALLY_VERIFIED.value))
            ),
            source_path=Path(path).resolve(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": {
                "id": self.adapter_id,
                "type": self.adapter_type.value,
                "version": self.version,
                "upstream_id": self.upstream_id,
                "upstream_revision": self.upstream_revision,
            },
            "inputs": [x.to_dict() for x in self.inputs],
            "dependencies": {
                "source_dependencies": list(self.source_dependencies),
                "required_capabilities": list(self.required_capabilities),
                "required_artifacts": list(self.required_artifacts),
            },
            "provides": {
                "capabilities": list(self.provides_capabilities),
                "embedded_capabilities": list(self.embeds_capabilities),
            },
            "output": {
                "artifact_type": self.output_artifact_type,
                "firmware_profile": self.output_firmware_profile,
            },
            "toolchains": list(self.toolchains),
            "validation": {
                "preconditions": list(self.preconditions),
                "postconditions": list(self.postconditions),
                "verification_status": self.verification_status.value,
            },
        }


@dataclass(frozen=True)
class AdapterValidationResult:
    """Independent validation check emitted by an Adapter."""

    check_id: str
    status: EvidenceStatus
    passed: bool
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "status": self.status.value,
            "passed": self.passed,
            "message": self.message,
            "details": dict(self.details),
        }
