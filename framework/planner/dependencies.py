"""Deterministic Feature and Modification Dependency DAG planners with MUTUAL_EXCLUSION
and `after_all_writes` enforcement."""

from __future__ import annotations

from collections.abc import Sequence

from ..dependency.types import DependencyEdge, DependencyType
from ..modification.manifest import FeatureManifest
from ..modification.models import Modification
from ..modification.operations import ConditionalModification


class DependencyError(RuntimeError):
    """Raised on missing dependencies, mutual exclusions, or cycles in a DAG."""


def _is_after_all_writes(mod: Modification) -> bool:
    if mod.after_all_writes:
        return True
    op = mod.operation
    while isinstance(op, ConditionalModification):
        if not op.condition_met:
            return False
        op = op.inner_operation
    return bool(getattr(op, "after_all_writes", False))


def _extract_mutual_exclusions(
    mutual_exclusions: Sequence[tuple[str, str]] = (),
    dependency_edges: Sequence[DependencyEdge] = (),
) -> list[tuple[str, str, str]]:
    pairs: list[tuple[str, str, str]] = [
        (a, b, "declared mutual exclusion") for a, b in mutual_exclusions
    ]
    for edge in dependency_edges:
        if edge.dep_type == DependencyType.MUTUAL_EXCLUSION:
            pairs.append((edge.source, edge.target, edge.reason or "MUTUAL_EXCLUSION edge"))
    return pairs


class FeatureDependencyPlanner:
    """Resolves Feature-level dependencies, MUTUAL_EXCLUSION constraints, and deterministic order."""

    def resolve(
        self,
        selected_ids: list[str],
        manifests: dict[str, FeatureManifest],
        *,
        available_capabilities: frozenset[str] = frozenset(),
        mutual_exclusions: Sequence[tuple[str, str]] = (),
        dependency_edges: Sequence[DependencyEdge] = (),
    ) -> list[str]:
        selected = set(selected_ids)
        for fid in sorted(selected):
            if fid not in manifests:
                raise DependencyError(f"unknown selected feature: {fid!r}")

        # 1. Check explicit mutual exclusions and missing requirements
        for a, b, reason in _extract_mutual_exclusions(mutual_exclusions, dependency_edges):
            if a in selected and b in selected and a != b:
                raise DependencyError(
                    f"MUTUAL_EXCLUSION violation between enabled features {a!r} and {b!r}: {reason}"
                )

        for fid in sorted(selected):
            m = manifests[fid]
            for conflict_id in m.dependencies.conflicts:
                if conflict_id in selected:
                    raise DependencyError(
                        f"MUTUAL_EXCLUSION / feature conflict: {fid!r} conflicts with enabled feature {conflict_id!r}"
                    )
            for req in m.dependencies.requires:
                if req in selected or req in available_capabilities:
                    continue
                if req in manifests:
                    raise DependencyError(
                        f"feature {fid!r} requires feature {req!r}, which is not enabled"
                    )
                raise DependencyError(
                    f"feature {fid!r} requires missing dependency/capability {req!r}"
                )

        # 2. Build directed edges (A -> B means A must run before B)
        edges: dict[str, set[str]] = {fid: set() for fid in selected}
        in_deg: dict[str, int] = {fid: 0 for fid in selected}

        def _add_edge(src: str, dst: str) -> None:
            if src == dst:
                raise DependencyError(f"self-dependency cycle on feature {src!r}")
            if src in selected and dst in selected and dst not in edges[src]:
                edges[src].add(dst)
                in_deg[dst] += 1

        for fid in sorted(selected):
            m = manifests[fid]
            for req in m.dependencies.requires:
                if req in selected:
                    _add_edge(req, fid)
            for opt in m.dependencies.optional:
                if opt in selected:
                    _add_edge(opt, fid)
            for after_id in m.dependencies.after:
                if after_id in selected:
                    _add_edge(after_id, fid)
            for before_id in m.dependencies.before:
                if before_id in selected:
                    _add_edge(fid, before_id)

        # 3. Deterministic Kahn topological sort
        ready = sorted(fid for fid, deg in in_deg.items() if deg == 0)
        order: list[str] = []
        while ready:
            cur = ready.pop(0)
            order.append(cur)
            for nxt in sorted(edges[cur]):
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()

        if len(order) != len(selected):
            remaining = sorted(selected - set(order))
            raise DependencyError(f"cyclic feature dependency detected involving: {remaining}")
        return order


class ModificationDependencyPlanner:
    """Builds and topologically orders the Modification Dependency DAG.

    Enforces:
    - Duplicate modification ID rejection.
    - MUTUAL_EXCLUSION constraints (by modification ID or feature ID).
    - `after_all_writes` structural ordering (always runs after all normal writes;
      normal writes depending on `after_all_writes` are rejected as a cycle).
    - Deterministic cycle rejection and topological ordering independent of input permutation.
    """

    def sort(
        self,
        modifications: Sequence[Modification],
        feature_order: list[str] | None = None,
        *,
        mutual_exclusions: Sequence[tuple[str, str]] = (),
        dependency_edges: Sequence[DependencyEdge] = (),
    ) -> list[Modification]:
        by_id: dict[str, Modification] = {}
        for m in modifications:
            if m.modification_id in by_id:
                raise DependencyError(f"duplicate modification_id: {m.modification_id!r}")
            by_id[m.modification_id] = m

        present_features = {m.feature_id for m in by_id.values()}

        # 1. Check MUTUAL_EXCLUSION constraints (edges, pairs, and per-mod constraints)
        for a, b, reason in _extract_mutual_exclusions(mutual_exclusions, dependency_edges):
            if a == b:
                continue
            if a in by_id and b in by_id:
                raise DependencyError(
                    f"MUTUAL_EXCLUSION violation between modifications {a!r} and {b!r}: {reason}"
                )
            if a in present_features and b in present_features:
                raise DependencyError(
                    f"MUTUAL_EXCLUSION violation between features {a!r} and {b!r}: {reason}"
                )

        for mid in sorted(by_id):
            mod = by_id[mid]
            for c in mod.constraints:
                if c.startswith(("excludes:", "mutual_exclusion:")):
                    excl = c.split(":", 1)[1]
                    if excl != mid and excl in by_id:
                        raise DependencyError(
                            f"MUTUAL_EXCLUSION constraint on {mid!r} excludes modification {excl!r}"
                        )
                    if excl != mod.feature_id and excl in present_features:
                        raise DependencyError(
                            f"MUTUAL_EXCLUSION constraint on {mid!r} excludes feature {excl!r}"
                        )

        # 2. Build DAG edges (dep -> mod)
        edges: dict[str, set[str]] = {mid: set() for mid in by_id}
        in_deg: dict[str, int] = {mid: 0 for mid in by_id}

        def _add_edge(src: str, dst: str) -> None:
            if dst not in edges[src]:
                edges[src].add(dst)
                in_deg[dst] += 1

        for mid in sorted(by_id):
            m = by_id[mid]
            for dep in m.dependencies:
                if dep == mid:
                    raise DependencyError(f"modification {dep!r} depends on itself")
                if dep not in by_id:
                    raise DependencyError(
                        f"modification {mid!r} depends on missing modification {dep!r}"
                    )
                _add_edge(dep, mid)

        # 3. Structural `after_all_writes` ordering: every normal write precedes every after_all_writes mod
        normal_ids = sorted(mid for mid, m in by_id.items() if not _is_after_all_writes(m))
        terminal_ids = sorted(mid for mid, m in by_id.items() if _is_after_all_writes(m))
        for n_id in normal_ids:
            for t_id in terminal_ids:
                _add_edge(n_id, t_id)

        feat_rank = {fid: idx for idx, fid in enumerate(feature_order or ())}

        def _sort_key(mid: str) -> tuple[int, int, int, str, str]:
            mod = by_id[mid]
            is_terminal = 1 if _is_after_all_writes(mod) else 0
            return (
                is_terminal,
                mod.priority,
                feat_rank.get(mod.feature_id, 9999),
                mod.feature_id,
                mid,
            )

        ready = sorted((mid for mid, deg in in_deg.items() if deg == 0), key=_sort_key)
        ordered: list[Modification] = []
        while ready:
            cur = ready.pop(0)
            ordered.append(by_id[cur])
            for nxt in sorted(edges[cur]):
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort(key=_sort_key)

        if len(ordered) != len(by_id):
            remaining = sorted(set(by_id) - {m.modification_id for m in ordered})
            raise DependencyError(
                f"cyclic modification dependency detected involving: {remaining}"
            )
        return ordered
