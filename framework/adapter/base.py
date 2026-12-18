"""Base protocol and standardized output model for ModFusion Next Native Adapters (§3.5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from ..artifact.store import IntermediateArtifactRecord
from ..capability.models import CapabilitySpec
from ..conflict.models import BaseWriteInterval
from ..core.artifacts import EvidenceRecord
from ..modification.models import Modification
from .contract import AdapterContract, AdapterValidationResult


class AdapterError(RuntimeError):
    """Raised when an upstream adapter fails contract, integrity, or build checks."""


@dataclass(frozen=True)
class AdapterExecutionContext:
    """Isolated read-only execution inputs provided to an Adapter."""

    repo_root: Path
    work_dir: Path
    stock_package_path: Path | None = None
    stock_main: bytes | None = None
    base_main: bytes | None = None
    profile_id: str = "nikon-z8-c3.11-stock"
    options: dict[str, Any] = field(default_factory=dict)
    allow_cached_intermediate: bool = True


@dataclass(frozen=True)
class AdapterOutput:
    """Standardized immutable output returned by every firmware-modifying Adapter.

    Adapters NEVER write directly to final release firmware. They return declarative
    Modifications, Capabilities, optional immutable IntermediateArtifacts, and
    provenance/validation records for the Integration Layer and Global Planner.
    """

    adapter_id: str
    adapter_version: str
    upstream_id: str
    upstream_revision: str
    modifications: tuple[Modification, ...] = ()
    capabilities: tuple[CapabilitySpec, ...] = ()
    embedded_capabilities: tuple[str, ...] = ()
    intermediate_artifact: IntermediateArtifactRecord | None = None
    intermediate_bytes: bytes | None = field(default=None, repr=False)
    base_intervals: tuple[BaseWriteInterval, ...] = ()
    validation_results: tuple[AdapterValidationResult, ...] = ()
    evidence: tuple[EvidenceRecord, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "adapter_id": self.adapter_id,
            "adapter_version": self.adapter_version,
            "upstream_id": self.upstream_id,
            "upstream_revision": self.upstream_revision,
            "modification_count": len(self.modifications),
            "capability_ids": [c.capability_id for c in self.capabilities],
            "embedded_capabilities": list(self.embedded_capabilities),
            "intermediate_artifact": (
                self.intermediate_artifact.to_dict()
                if self.intermediate_artifact is not None
                else None
            ),
            "base_interval_count": len(self.base_intervals),
            "validation_results": [v.to_dict() for v in self.validation_results],
            "metadata": dict(self.metadata),
        }


class UpstreamAdapter(Protocol):
    """Unified interface for Source, Build, and Binary Upstream Adapters."""

    @property
    def contract(self) -> AdapterContract: ...

    def verify_upstream(self) -> AdapterValidationResult: ...

    def execute(self, context: AdapterExecutionContext) -> AdapterOutput: ...
