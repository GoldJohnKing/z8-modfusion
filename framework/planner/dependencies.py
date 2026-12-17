"""Deterministic Feature and Modification Dependency DAG planners (Spec 7.2)."""

from __future__ import annotations

from ..modification.manifest import FeatureManifest
from ..modification.models import Modification


class DependencyError(RuntimeError):
    """Raised on missing dependencies, feature conflicts, or cycles in a DAG."""


class FeatureDependencyPlanner:
    """Resolves Feature-level dependencies, conflicts, and deterministic topological order."""

    def resolve(
        self,
        selected_ids: list[str],
        manifests: dict[str, FeatureManifest],
        *,
        available_capabilities: frozenset[str] = frozenset(),
    ) -> list[str]:
        selected = set(selected_ids)
        for fid in sorted(selected):
            if fid not in manifests:
                raise DependencyError(f"unknown selected feature: {fid!r}")

        # 1. Check explicit conflicts and missing requirements
        for fid in sorted(selected):
            m = manifests[fid]
            for conflict_id in m.dependencies.conflicts:
                if conflict_id in selected:
                    raise DependencyError(
                        f"feature conflict: {fid!r} conflicts with enabled feature {conflict_id!r}"
                    )
            for req in m.dependencies.requires:
                # A requirement may be another feature ID or a profile/firmware capability
                if req in selected:
                    continue
                if req in available_capabilities:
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
    """Builds and topologically orders the Modification Dependency DAG."""

    def sort(
        self,
        modifications: list[Modification],
        feature_order: list[str] | None = None,
    ) -> list[Modification]:
        by_id: dict[str, Modification] = {}
        for m in modifications:
            if m.modification_id in by_id:
                raise DependencyError(f"duplicate modification_id: {m.modification_id!r}")
            by_id[m.modification_id] = m

        edges: dict[str, set[str]] = {mid: set() for mid in by_id}
        in_deg: dict[str, int] = {mid: 0 for mid in by_id}

        for m in modifications:
            for dep in m.dependencies:
                if dep == m.modification_id:
                    raise DependencyError(f"modification {dep!r} depends on itself")
                if dep not in by_id:
                    raise DependencyError(
                        f"modification {m.modification_id!r} depends on missing modification {dep!r}"
                    )
                if m.modification_id not in edges[dep]:
                    edges[dep].add(m.modification_id)
                    in_deg[m.modification_id] += 1

        feat_rank = {fid: idx for idx, fid in enumerate(feature_order or ())}

        def _sort_key(mid: str) -> tuple[int, int, str, str]:
            mod = by_id[mid]
            # IdentityUpdate always runs last
            is_identity = 1 if mod.operation.kind.value == "IdentityUpdate" else 0
            return (
                is_identity,
                mod.priority,
                f"{feat_rank.get(mod.feature_id, 9999):04d}:{mod.feature_id}",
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
