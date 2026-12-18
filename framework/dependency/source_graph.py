"""Source Dependency Graph modeling source, capability, tool, and resource lineage.

IMPORTANT ARCHITECTURAL INVARIANT:
`SourceDependencyGraph` models source/capability/tool lineage (such as
`fenestra_z8 -> nikon_firmware_patch` via `EMBEDDED_CAPABILITY_DEPENDENCY`, or
`fenestra_z8 -> z8_qemu_ycx81` via `BUILD_TOOL_DEPENDENCY`).
It MUST NOT be used directly as binary artifact execution order (for example,
never infer `Stock -> NFP Binary -> Fenestra Binary` from source lineage).
Executable binary build order is determined strictly by `ArtifactTransformationGraph`
and `BuildGraphResolver` in `framework.artifact`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .types import (
    ARTIFACT_DEPENDENCY_TYPES,
    SOURCE_LINEAGE_DEPENDENCY_TYPES,
    DependencyEdge,
    DependencyType,
)


class DependencyCycleError(RuntimeError):
    """Raised when a directed dependency cycle is detected in SourceDependencyGraph."""


class SourceGraphOrderError(RuntimeError):
    """Raised if caller attempts to use SourceDependencyGraph as binary artifact execution order."""


@dataclass(frozen=True)
class SourceNode:
    """Node inside a SourceDependencyGraph (upstream, asset, capability, or tool)."""

    node_id: str
    kind: str = "upstream"
    name: str = ""
    category: str = ""
    embedded_capabilities: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.node_id or not isinstance(self.node_id, str):
            raise ValueError(f"node_id must be a non-empty string, got {self.node_id!r}")
        object.__setattr__(
            self,
            "embedded_capabilities",
            tuple(str(c) for c in (self.embedded_capabilities or ())),
        )
        object.__setattr__(self, "metadata", dict(self.metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.node_id,
            "kind": self.kind,
            "name": self.name,
            "category": self.category,
            "embedded_capabilities": list(self.embedded_capabilities),
            "metadata": dict(self.metadata),
        }


class SourceDependencyGraph:
    """Directed graph of source, tool, capability, version, and resource dependencies.

    This graph captures upstream source/capability lineage and MUST NOT be used directly
    as binary artifact execution order. Use `separate_edges()` / `source_edges()` /
    `artifact_edges()` to distinguish source lineage declarations from artifact edges,
    and use `framework.artifact.BuildGraphResolver` for executable binary build ordering.
    """

    def __init__(self) -> None:
        self._nodes: dict[str, SourceNode] = {}
        self._edges: list[DependencyEdge] = []

    def add_node(
        self,
        node_id: str,
        *,
        kind: str = "upstream",
        name: str = "",
        category: str = "",
        embedded_capabilities: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> SourceNode:
        node = SourceNode(
            node_id=node_id,
            kind=kind,
            name=name or node_id,
            category=category,
            embedded_capabilities=tuple(embedded_capabilities),
            metadata=dict(metadata or {}),
        )
        self._nodes[node_id] = node
        return node

    def add_edge(
        self,
        edge_or_source: DependencyEdge | str,
        target: str | None = None,
        dep_type: DependencyType | str | None = None,
        *,
        reason: str = "",
        version_constraint: str | None = None,
        embedded_capabilities: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> DependencyEdge:
        if isinstance(edge_or_source, DependencyEdge):
            edge = edge_or_source
        else:
            if target is None or dep_type is None:
                raise TypeError(
                    "add_edge(source, target, dep_type, ...) requires target and dep_type"
                )
            edge = DependencyEdge(
                source=edge_or_source,
                target=target,
                dep_type=(
                    dep_type
                    if isinstance(dep_type, DependencyType)
                    else DependencyType(str(dep_type))
                ),
                reason=reason,
                version_constraint=version_constraint,
                embedded_capabilities=tuple(embedded_capabilities),
                metadata=dict(metadata or {}),
            )

        if edge.source not in self._nodes:
            self.add_node(edge.source, kind="external")
        if edge.target not in self._nodes:
            self.add_node(edge.target, kind="external")
        self._edges.append(edge)
        return edge

    def nodes(self) -> list[str]:
        return list(self._nodes.keys())

    def get_node(self, node_id: str) -> SourceNode:
        if node_id not in self._nodes:
            raise KeyError(f"unknown node in SourceDependencyGraph: {node_id!r}")
        return self._nodes[node_id]

    def edges(self) -> list[DependencyEdge]:
        return list(self._edges)

    def dependencies_of(
        self,
        node_id: str,
        dep_type: DependencyType | str | None = None,
    ) -> list[DependencyEdge]:
        if node_id not in self._nodes:
            raise KeyError(f"unknown node in SourceDependencyGraph: {node_id!r}")
        target_type = (
            DependencyType(str(dep_type))
            if dep_type is not None and not isinstance(dep_type, DependencyType)
            else dep_type
        )
        return [
            e
            for e in self._edges
            if e.source == node_id and (target_type is None or e.dep_type == target_type)
        ]

    def dependents_of(
        self,
        node_id: str,
        dep_type: DependencyType | str | None = None,
    ) -> list[DependencyEdge]:
        if node_id not in self._nodes:
            raise KeyError(f"unknown node in SourceDependencyGraph: {node_id!r}")
        target_type = (
            DependencyType(str(dep_type))
            if dep_type is not None and not isinstance(dep_type, DependencyType)
            else dep_type
        )
        return [
            e
            for e in self._edges
            if e.target == node_id and (target_type is None or e.dep_type == target_type)
        ]

    def embedded_capabilities_of(self, node_id: str) -> tuple[str, ...]:
        node = self.get_node(node_id)
        caps: list[str] = list(node.embedded_capabilities)
        for edge in self.dependencies_of(
            node_id, dep_type=DependencyType.EMBEDDED_CAPABILITY_DEPENDENCY
        ):
            for cap in edge.embedded_capabilities:
                if cap not in caps:
                    caps.append(cap)
        return tuple(caps)

    def source_edges(self) -> list[DependencyEdge]:
        """Return edges describing source/capability/tool lineage (excluding ARTIFACT_DEPENDENCY)."""
        return [e for e in self._edges if e.dep_type in SOURCE_LINEAGE_DEPENDENCY_TYPES]

    def artifact_edges(self) -> list[DependencyEdge]:
        """Return declared ARTIFACT_DEPENDENCY edges (input artifact references, not a build schedule)."""
        return [e for e in self._edges if e.dep_type in ARTIFACT_DEPENDENCY_TYPES]

    def separate_edges(self) -> tuple[list[DependencyEdge], list[DependencyEdge]]:
        """Partition graph edges into `(source_lineage_edges, artifact_declaration_edges)`."""
        return self.source_edges(), self.artifact_edges()

    @staticmethod
    def assert_not_artifact_execution_order() -> None:
        """Explicit guardrail: refuse treating SourceDependencyGraph as binary execution order."""
        raise SourceGraphOrderError(
            "SourceDependencyGraph models source/capability lineage and MUST NOT be used "
            "directly as binary artifact execution order; resolve execution stages with "
            "framework.artifact.ArtifactTransformationGraph and BuildGraphResolver."
        )

    def _ordered_acyclic_nodes(self) -> list[str]:
        """Run Kahn's topological sort (dependencies before dependents) or raise DependencyCycleError."""
        for edge in self._edges:
            if edge.source == edge.target:
                raise DependencyCycleError(
                    f"self-dependency cycle detected on {edge.source!r} ({edge.dep_type.value})"
                )

        # Edge (source -> target) means `source` depends on `target`, so `target` precedes `source`.
        adj: dict[str, set[str]] = {nid: set() for nid in self._nodes}
        in_deg: dict[str, int] = {nid: 0 for nid in self._nodes}

        for edge in self._edges:
            if edge.dep_type == DependencyType.MUTUAL_EXCLUSION:
                continue
            if edge.source not in adj[edge.target]:
                adj[edge.target].add(edge.source)
                in_deg[edge.source] += 1

        ready = sorted(nid for nid, deg in in_deg.items() if deg == 0)
        order: list[str] = []
        while ready:
            cur = ready.pop(0)
            order.append(cur)
            for nxt in sorted(adj[cur]):
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()

        if len(order) != len(self._nodes):
            cycle_nodes = sorted(set(self._nodes) - set(order))
            raise DependencyCycleError(
                f"cyclic dependency detected in SourceDependencyGraph involving: {cycle_nodes}"
            )
        return order

    def check_cycles(self) -> None:
        """Validate acyclicity across directed dependency edges; raises DependencyCycleError."""
        self._ordered_acyclic_nodes()

    def topological_order(self) -> list[str]:
        """Return deterministic dependency-first topological order of source lineage nodes."""
        return self._ordered_acyclic_nodes()

    def to_dict(self) -> dict[str, Any]:
        src_edges, art_edges = self.separate_edges()
        return {
            "schema": "modfusion-source-dependency-graph/v1",
            "graph_role": "source_and_capability_lineage_only",
            "not_for_artifact_execution_order": True,
            "node_count": len(self._nodes),
            "edge_count": len(self._edges),
            "source_edge_count": len(src_edges),
            "artifact_edge_count": len(art_edges),
            "nodes": [self._nodes[k].to_dict() for k in sorted(self._nodes)],
            "edges": [e.to_dict() for e in self._edges],
            "source_edges": [e.to_dict() for e in src_edges],
            "artifact_edges": [e.to_dict() for e in art_edges],
        }

    @classmethod
    def from_registry_yaml(
        cls,
        registry_path: Path,
        *,
        lock_path: Path | None = None,
    ) -> SourceDependencyGraph:
        """Load SourceDependencyGraph directly from `upstreams/registry.yaml`."""
        reg_p = Path(registry_path).resolve()
        if not reg_p.is_file():
            raise FileNotFoundError(f"upstreams registry not found: {reg_p}")
        raw = yaml.safe_load(reg_p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TypeError(f"invalid upstreams registry YAML: {reg_p}")
        schema = str(raw.get("schema", ""))
        if not schema.startswith("modfusion-upstreams-registry/"):
            raise ValueError(f"unsupported registry schema {schema!r} in {reg_p}")

        locked_assets: dict[str, dict[str, Any]] = {}
        if lock_path is not None and Path(lock_path).is_file():
            lock_raw = yaml.safe_load(Path(lock_path).read_text(encoding="utf-8")) or {}
            for a in lock_raw.get("assets") or ():
                locked_assets[str(a["id"])] = dict(a)

        graph = cls()
        upstreams_raw = raw.get("upstreams") or ()
        for entry in upstreams_raw:
            uid = str(entry["id"])
            embedded = tuple(str(c) for c in (entry.get("embedded_capabilities") or ()))
            graph.add_node(
                uid,
                kind="upstream",
                name=str(entry.get("name", uid)),
                category=str(entry.get("category", "")),
                embedded_capabilities=embedded,
                metadata={
                    "integration_mechanism": str(entry.get("integration_mechanism", "")),
                    "verification_status": str(entry.get("verification_status", "UNKNOWN")),
                },
            )

        for aid, adata in locked_assets.items():
            if aid not in graph._nodes:
                graph.add_node(
                    aid,
                    kind="asset",
                    name=str(adata.get("name", aid)),
                    category=str(adata.get("role", "asset")),
                    metadata={
                        "path": str(adata.get("path", "")),
                        "sha256": str(adata.get("sha256", "")),
                    },
                )

        for entry in upstreams_raw:
            uid = str(entry["id"])
            node_embedded = tuple(str(c) for c in (entry.get("embedded_capabilities") or ()))
            for dep in entry.get("source_dependencies") or ():
                target = str(dep["target"])
                dtype = DependencyType(str(dep["type"]))
                dep_embedded = tuple(str(c) for c in (dep.get("embedded_capabilities") or ()))
                if not dep_embedded and dtype == DependencyType.EMBEDDED_CAPABILITY_DEPENDENCY:
                    dep_embedded = node_embedded
                if target not in graph._nodes:
                    graph.add_node(target, kind="asset_or_external", name=target)
                graph.add_edge(
                    DependencyEdge(
                        source=uid,
                        target=target,
                        dep_type=dtype,
                        reason=str(dep.get("reason", "")),
                        version_constraint=(
                            str(dep["version_constraint"])
                            if dep.get("version_constraint") is not None
                            else None
                        ),
                        embedded_capabilities=dep_embedded,
                        metadata={k: v for k, v in dep.items() if k not in {
                            "target",
                            "type",
                            "reason",
                            "version_constraint",
                            "embedded_capabilities",
                        }},
                    )
                )
        return graph

    @classmethod
    def from_repo(cls, repo_root: Path) -> SourceDependencyGraph:
        root = Path(repo_root).resolve()
        lock_file = root / "upstreams" / "upstreams.lock.yaml"
        return cls.from_registry_yaml(
            root / "upstreams" / "registry.yaml",
            lock_path=lock_file if lock_file.is_file() else None,
        )
