"""Dependency vocabulary (Master Prompt §3.4) and edge data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class DependencyType(StrEnum):
    """Canonical 10 dependency types defined in Master Prompt §3.4."""

    SOURCE_DEPENDENCY = "SOURCE_DEPENDENCY"
    BUILD_TOOL_DEPENDENCY = "BUILD_TOOL_DEPENDENCY"
    FEATURE_DEPENDENCY = "FEATURE_DEPENDENCY"
    CAPABILITY_DEPENDENCY = "CAPABILITY_DEPENDENCY"
    ARTIFACT_DEPENDENCY = "ARTIFACT_DEPENDENCY"
    VERSION_CONSTRAINT = "VERSION_CONSTRAINT"
    EMBEDDED_CAPABILITY_DEPENDENCY = "EMBEDDED_CAPABILITY_DEPENDENCY"
    RUNTIME_DEPENDENCY = "RUNTIME_DEPENDENCY"
    RESOURCE_DEPENDENCY = "RESOURCE_DEPENDENCY"
    MUTUAL_EXCLUSION = "MUTUAL_EXCLUSION"


SOURCE_LINEAGE_DEPENDENCY_TYPES: frozenset[DependencyType] = frozenset(
    {
        DependencyType.SOURCE_DEPENDENCY,
        DependencyType.BUILD_TOOL_DEPENDENCY,
        DependencyType.FEATURE_DEPENDENCY,
        DependencyType.CAPABILITY_DEPENDENCY,
        DependencyType.VERSION_CONSTRAINT,
        DependencyType.EMBEDDED_CAPABILITY_DEPENDENCY,
        DependencyType.RUNTIME_DEPENDENCY,
        DependencyType.RESOURCE_DEPENDENCY,
        DependencyType.MUTUAL_EXCLUSION,
    }
)

ARTIFACT_DEPENDENCY_TYPES: frozenset[DependencyType] = frozenset(
    {DependencyType.ARTIFACT_DEPENDENCY}
)


@dataclass(frozen=True)
class DependencyEdge:
    """Directed dependency or constraint edge between two nodes in a dependency graph."""

    source: str
    target: str
    dep_type: DependencyType
    reason: str = ""
    version_constraint: str | None = None
    embedded_capabilities: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.source or not isinstance(self.source, str):
            raise ValueError(f"edge source must be a non-empty string, got {self.source!r}")
        if not self.target or not isinstance(self.target, str):
            raise ValueError(f"edge target must be a non-empty string, got {self.target!r}")
        dtype = (
            self.dep_type
            if isinstance(self.dep_type, DependencyType)
            else DependencyType(str(self.dep_type))
        )
        object.__setattr__(self, "dep_type", dtype)
        object.__setattr__(
            self,
            "embedded_capabilities",
            tuple(str(c) for c in (self.embedded_capabilities or ())),
        )
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    @property
    def is_source_lineage(self) -> bool:
        return self.dep_type in SOURCE_LINEAGE_DEPENDENCY_TYPES

    @property
    def is_artifact_declaration(self) -> bool:
        return self.dep_type in ARTIFACT_DEPENDENCY_TYPES

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "type": self.dep_type.value,
            "reason": self.reason,
            "version_constraint": self.version_constraint,
            "embedded_capabilities": list(self.embedded_capabilities),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DependencyEdge:
        raw_type = data.get("dep_type") if "dep_type" in data else data["type"]
        return cls(
            source=str(data["source"]),
            target=str(data["target"]),
            dep_type=DependencyType(str(raw_type)),
            reason=str(data.get("reason", "")),
            version_constraint=(
                str(data["version_constraint"])
                if data.get("version_constraint") is not None
                else None
            ),
            embedded_capabilities=tuple(data.get("embedded_capabilities") or ()),
            metadata=dict(data.get("metadata") or {}),
        )
