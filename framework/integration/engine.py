"""IntegrationEngine implementing Master Prompt §3.12's 12-step Integration Layer flow.

Zero composer names or feature IDs are hardcoded in this module; all integration metadata,
mandatory triggers, dependency ordering, and composer module paths are loaded dynamically
from ``integration/registry/integrations.yaml``.
"""

from __future__ import annotations

import heapq
import importlib
import inspect
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import yaml

from ..conflict.detector import ConflictDetector
from ..conflict.models import BaseWriteInterval
from ..core.artifacts import ModificationSourceType
from ..modification.models import Modification
from ..modification.registry import BaseIncludedRecord, RegistryError
from ..resources.id_allocator import IdAllocation
from ..resources.registry import Allocation
from .base import (
    IntegrationComposer,
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)

INTEGRATIONS_SCHEMA = "modfusion-integrations/v1"


def _toposort_specs(specs: Sequence[IntegrationSpec]) -> tuple[IntegrationSpec, ...]:
    """Deterministic topological sort of IntegrationSpecs respecting ``depends_on_integrations``."""
    by_id: dict[str, IntegrationSpec] = {}
    for spec in specs:
        if spec.integration_id in by_id:
            raise IntegrationError(f"duplicate integration_id in registry: {spec.integration_id!r}")
        by_id[spec.integration_id] = spec

    in_degree: dict[str, int] = {iid: 0 for iid in by_id}
    dependents: dict[str, list[str]] = {iid: [] for iid in by_id}

    for iid, spec in by_id.items():
        for dep in spec.depends_on_integrations:
            if dep not in by_id:
                raise IntegrationError(
                    f"integration {iid!r} depends on unknown integration {dep!r}"
                )
            dependents[dep].append(iid)
            in_degree[iid] += 1

    heap: list[tuple[int, str]] = [
        (by_id[iid].execution_order, iid)
        for iid, deg in in_degree.items()
        if deg == 0
    ]
    heapq.heapify(heap)

    ordered: list[IntegrationSpec] = []
    while heap:
        _, cur_id = heapq.heappop(heap)
        ordered.append(by_id[cur_id])
        for nxt in dependents[cur_id]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                heapq.heappush(heap, (by_id[nxt].execution_order, nxt))

    if len(ordered) != len(by_id):
        remaining = sorted(iid for iid, deg in in_degree.items() if deg > 0)
        raise IntegrationError(
            f"cyclic depends_on_integrations detected among integrations: {remaining}"
        )

    return tuple(ordered)


def load_integration_specs(path: Path) -> tuple[IntegrationSpec, ...]:
    """Load and validate ``integration/registry/integrations.yaml`` in deterministic DAG order."""
    p = Path(path)
    if not p.is_file():
        raise IntegrationError(f"integration registry file not found: {p}")
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise IntegrationError(f"invalid integration registry YAML (expected mapping): {p}")
    schema = str(raw.get("schema", ""))
    if schema != INTEGRATIONS_SCHEMA:
        raise IntegrationError(
            f"unsupported integration registry schema {schema!r} in {p} "
            f"(expected {INTEGRATIONS_SCHEMA!r})"
        )
    entries = raw.get("integrations")
    if not isinstance(entries, list) or not entries:
        raise IntegrationError(f"integration registry {p} must define a non-empty 'integrations' list")

    specs: list[IntegrationSpec] = []
    for item in entries:
        if not isinstance(item, Mapping):
            raise IntegrationError(f"integration entry in {p} must be a mapping, got {item!r}")
        specs.append(IntegrationSpec.from_dict(item))
    return _toposort_specs(specs)


def _instantiate_composer_from_module(spec: IntegrationSpec) -> IntegrationComposer:
    """Dynamically import ``spec.composer_module`` and instantiate its IntegrationComposer."""
    try:
        module = importlib.import_module(spec.composer_module)
    except ModuleNotFoundError as exc:
        raise IntegrationError(
            f"failed to import composer module {spec.composer_module!r} "
            f"for integration {spec.integration_id!r}: {exc}"
        ) from exc

    # 1. Explicit factory functions (preferred convention)
    for factory_name in ("build_composer", "create_composer", "get_composer"):
        factory = getattr(module, factory_name, None)
        if callable(factory):
            candidate = factory(spec)
            if isinstance(candidate, IntegrationComposer):
                return candidate
            raise IntegrationError(
                f"{spec.composer_module}.{factory_name} did not return an IntegrationComposer"
            )

    # 2. Module-level COMPOSER instance
    inst = getattr(module, "COMPOSER", None)
    if isinstance(inst, IntegrationComposer):
        return inst

    # 3. Concrete class defined in the module implementing is_applicable + compose
    for _name, obj in inspect.getmembers(module, inspect.isclass):
        if obj.__module__ != module.__name__:
            continue
        if hasattr(obj, "is_applicable") and hasattr(obj, "compose"):
            sig = inspect.signature(obj.__init__)
            params = [
                p
                for p in list(sig.parameters.values())[1:]
                if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
            ]
            if params:
                candidate = obj(spec)
            else:
                candidate = obj()
            if isinstance(candidate, IntegrationComposer):
                return candidate

    raise IntegrationError(
        f"composer module {spec.composer_module!r} for integration {spec.integration_id!r} "
        "exports no valid IntegrationComposer (expected build_composer/create_composer/COMPOSER/class)"
    )


def _enforce_integration_provenance(
    mod: Modification,
    spec: IntegrationSpec,
    modfusion_revision: str,
) -> Modification:
    """Verify INTEGRATION_DERIVED source_type and stamp dynamic ModFusion revision."""
    if mod.source_type != ModificationSourceType.INTEGRATION_DERIVED:
        raise IntegrationError(
            f"integration {spec.integration_id!r} returned modification {mod.modification_id!r} "
            f"with invalid source_type={mod.source_type.value!r} "
            "(must be INTEGRATION_DERIVED)"
        )

    prov = mod.provenance
    if prov.source_type != ModificationSourceType.INTEGRATION_DERIVED:
        raise IntegrationError(
            f"integration {spec.integration_id!r} returned modification {mod.modification_id!r} "
            f"with invalid provenance.source_type={prov.source_type.value!r} "
            "(must be INTEGRATION_DERIVED)"
        )

    rev = prov.source_revision
    if rev is not None and rev.strip().lower() == "main":
        raise IntegrationError(
            f"integration {spec.integration_id!r} modification {mod.modification_id!r} "
            "must not hardcode source_revision='main'; resolve revision dynamically"
        )

    if not rev or rev.strip().lower() == "auto":
        updated_prov = replace(prov, source_revision=modfusion_revision)
        return replace(mod, provenance=updated_prov)

    return mod


@dataclass(frozen=True)
class IntegrationReport:
    """Immutable report emitted by IntegrationEngine ready for GlobalPlanner re-planning."""

    applied_integrations: tuple[str, ...]
    superseded_mod_ids: tuple[str, ...]
    new_modifications: tuple[Modification, ...]
    allocations: tuple[Allocation, ...]
    id_allocations: tuple[IdAllocation, ...]
    audit_metadata: dict[str, Any] = field(default_factory=dict)
    notes: tuple[str, ...] = ()
    active_composer_ids: tuple[str, ...] = ()
    modfusion_revision: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-integration-report/v1",
            "modfusion_revision": self.modfusion_revision,
            "applied_integrations": list(self.applied_integrations),
            "active_composer_ids": list(self.active_composer_ids),
            "superseded_mod_ids": list(self.superseded_mod_ids),
            "new_modification_count": len(self.new_modifications),
            "new_modification_ids": [m.modification_id for m in self.new_modifications],
            "allocations": [a.to_dict() for a in self.allocations],
            "id_allocations": [i.to_dict() for i in self.id_allocations],
            "notes": list(self.notes),
            "audit_metadata": dict(self.audit_metadata),
        }


class IntegrationEngine:
    """Orchestrates Master Prompt §3.12's 12-step Integration Layer flow."""

    def __init__(
        self,
        specs: Sequence[IntegrationSpec],
        *,
        composers: Mapping[str, IntegrationComposer] | None = None,
    ) -> None:
        self._specs: tuple[IntegrationSpec, ...] = _toposort_specs(specs)
        self._specs_by_id: dict[str, IntegrationSpec] = {
            s.integration_id: s for s in self._specs
        }
        self._composers: dict[str, IntegrationComposer] = {}
        if composers:
            for iid, comp in composers.items():
                if iid not in self._specs_by_id:
                    raise IntegrationError(
                        f"cannot register composer for undeclared integration_id {iid!r}"
                    )
                if not isinstance(comp, IntegrationComposer):
                    raise IntegrationError(
                        f"composer for {iid!r} does not implement IntegrationComposer protocol"
                    )
                self._composers[iid] = comp

    @classmethod
    def from_yaml(
        cls,
        path: Path,
        *,
        composers: Mapping[str, IntegrationComposer] | None = None,
    ) -> IntegrationEngine:
        return cls(load_integration_specs(path), composers=composers)

    @classmethod
    def from_repo_root(
        cls,
        repo_root: Path,
        *,
        composers: Mapping[str, IntegrationComposer] | None = None,
    ) -> IntegrationEngine:
        reg_path = Path(repo_root).resolve() / "integration" / "registry" / "integrations.yaml"
        return cls.from_yaml(reg_path, composers=composers)

    @property
    def specs(self) -> tuple[IntegrationSpec, ...]:
        """All IntegrationSpecs in deterministic topological dependency order."""
        return self._specs

    def get_spec(self, integration_id: str) -> IntegrationSpec:
        if integration_id not in self._specs_by_id:
            raise KeyError(f"unknown integration_id: {integration_id!r}")
        return self._specs_by_id[integration_id]

    def register_composer(
        self,
        composer: IntegrationComposer,
        *,
        replace: bool = False,
    ) -> None:
        if not isinstance(composer, IntegrationComposer):
            raise IntegrationError("object does not implement IntegrationComposer protocol")
        iid = composer.spec.integration_id
        if iid not in self._specs_by_id:
            raise IntegrationError(f"cannot register composer for undeclared integration {iid!r}")
        if iid in self._composers and not replace:
            raise IntegrationError(f"duplicate composer registration for {iid!r}")
        self._composers[iid] = composer

    def _is_disabled(
        self,
        spec: IntegrationSpec,
        *,
        disabled_integrations: Collection[str],
        integration_mode: str,
        enabled_integrations: Collection[str] | None,
    ) -> bool:
        if integration_mode == "disabled":
            return True
        if spec.integration_id in disabled_integrations:
            return True
        if spec.capability_id and spec.capability_id in disabled_integrations:
            return True
        if integration_mode == "explicit" and enabled_integrations is not None:
            return (
                spec.integration_id not in enabled_integrations
                and (spec.capability_id is None or spec.capability_id not in enabled_integrations)
            )
        return False

    def validate_mandatory(
        self,
        enabled_features: Collection[str],
        *,
        disabled_integrations: Collection[str] = (),
        integration_mode: str = "auto",
        enabled_integrations: Collection[str] | None = None,
    ) -> tuple[IntegrationSpec, ...]:
        """Verify no mandatory integration for ``enabled_features`` has been disabled."""
        mandatory: list[IntegrationSpec] = []
        for spec in self._specs:
            if not spec.is_mandatory_for(enabled_features):
                continue
            mandatory.append(spec)
            if self._is_disabled(
                spec,
                disabled_integrations=disabled_integrations,
                integration_mode=integration_mode,
                enabled_integrations=enabled_integrations,
            ):
                triggers = ", ".join(spec.mandatory_when_features)
                raise IntegrationError(
                    f"mandatory integration {spec.integration_id!r} cannot be disabled "
                    f"when feature(s) [{triggers}] are enabled "
                    f"(problem_solved: {spec.problem_solved})"
                )
        return tuple(mandatory)

    def _resolve_composer(
        self,
        spec: IntegrationSpec,
        *,
        is_mandatory: bool,
        ctx: IntegrationContext,
    ) -> IntegrationComposer | None:
        if spec.integration_id in self._composers:
            return self._composers[spec.integration_id]

        # Lazily import declared composer module; fail closed when mandatory or all capabilities present
        try:
            composer = _instantiate_composer_from_module(spec)
            self._composers[spec.integration_id] = composer
            return composer
        except IntegrationError:
            if is_mandatory:
                raise
            # If none of the required capabilities/features trigger this spec, treat as inapplicable
            all_active_caps = set(ctx.enabled_features) | set(ctx.profile.capabilities)
            if spec.required_capabilities and not all(
                c in all_active_caps for c in spec.required_capabilities
            ):
                return None
            if spec.mandatory_when_features and not spec.is_mandatory_for(ctx.enabled_features):
                return None
            raise

    def run(
        self,
        ctx: IntegrationContext,
        *,
        upstream_modifications: Sequence[Modification] = (),
        native_modifications: Sequence[Modification] = (),
        before_composer: Callable[[IntegrationSpec, IntegrationContext], None] | None = None,
        after_composer: Callable[[IntegrationSpec, IntegrationOutcome, IntegrationContext], None]
        | None = None,
    ) -> IntegrationReport:
        """Execute Master Prompt §3.12's 12-step Integration Layer pipeline."""
        registry = ctx.registry
        assert registry is not None
        modfusion_rev = resolve_modfusion_revision(ctx.repo_root)
        pipeline_steps: list[dict[str, Any]] = []

        # ------------------------------------------------------------------
        # Step 1: Collect UPSTREAM_DERIVED and MODFUSION_NATIVE modifications
        # ------------------------------------------------------------------
        collected_upstream = 0
        collected_native = 0
        base_intervals: list[BaseWriteInterval] = []

        for adapter_id in sorted(ctx.adapter_outputs):
            out = ctx.adapter_outputs[adapter_id]
            for mod in out.modifications:
                if mod.source_type != ModificationSourceType.UPSTREAM_DERIVED:
                    raise IntegrationError(
                        f"adapter {adapter_id!r} emitted modification {mod.modification_id!r} "
                        f"with source_type={mod.source_type.value!r} (expected UPSTREAM_DERIVED)"
                    )
                if mod.modification_id not in registry:
                    registry.register(mod)
                    collected_upstream += 1

            for bi in out.base_intervals:
                base_intervals.append(bi)
                rec_id = f"base:{adapter_id}:{bi.interval_id}"
                try:
                    registry.get_base_included(rec_id)
                except KeyError:
                    registry.register_base_included(
                        BaseIncludedRecord(
                            record_id=rec_id,
                            source_project=out.upstream_id,
                            owner_feature=bi.owner_feature,
                            address_space=bi.address_space,
                            offset_start=bi.offset_start,
                            offset_end=bi.offset_end,
                            symbol_id=bi.symbol_id,
                            capability_ids=out.embedded_capabilities,
                            source_revision=out.upstream_revision,
                            base_bytes_hex=bi.base_bytes_hex,
                            stock_bytes_hex=bi.stock_bytes_hex,
                            description=bi.description,
                            embedded_in_artifact_id=(
                                out.intermediate_artifact.artifact_id
                                if out.intermediate_artifact is not None
                                else None
                            ),
                        )
                    )

        for mod in sorted(upstream_modifications, key=lambda m: m.modification_id):
            if mod.source_type != ModificationSourceType.UPSTREAM_DERIVED:
                raise IntegrationError(
                    f"upstream_modifications entry {mod.modification_id!r} has "
                    f"source_type={mod.source_type.value!r} (expected UPSTREAM_DERIVED)"
                )
            if mod.modification_id not in registry:
                registry.register(mod)
                collected_upstream += 1

        for mod in sorted(native_modifications, key=lambda m: m.modification_id):
            if mod.source_type != ModificationSourceType.MODFUSION_NATIVE:
                raise IntegrationError(
                    f"native_modifications entry {mod.modification_id!r} has "
                    f"source_type={mod.source_type.value!r} (expected MODFUSION_NATIVE)"
                )
            if mod.modification_id not in registry:
                registry.register(mod)
                collected_native += 1

        pipeline_steps.append(
            {
                "step": 1,
                "name": "collect_modifications",
                "upstream_registered": collected_upstream,
                "native_registered": collected_native,
                "total_in_registry": len(registry),
                "base_intervals": len(base_intervals),
            }
        )

        # ------------------------------------------------------------------
        # Step 2: Inspect Capability Registry & profile capabilities
        # ------------------------------------------------------------------
        cap_snapshot: dict[str, Any] = {
            "profile_capabilities": sorted(ctx.profile.capabilities),
            "embedded_capabilities": list(ctx.profile.embedded_capabilities),
            "capability_registry_count": (
                len(ctx.capability_registry) if ctx.capability_registry is not None else 0
            ),
        }
        pipeline_steps.append({"step": 2, "name": "inspect_capabilities", **cap_snapshot})

        # ------------------------------------------------------------------
        # Step 3: Analyze modification targets, dependencies, and resource requests
        # ------------------------------------------------------------------
        initial_active = registry.active_modifications()
        resource_request_count = sum(len(m.resource_requests) for m in initial_active)
        features_present = sorted({m.feature_id for m in initial_active})
        pipeline_steps.append(
            {
                "step": 3,
                "name": "analyze_targets_and_resources",
                "active_modifications": len(initial_active),
                "features_present": features_present,
                "declared_resource_requests": resource_request_count,
            }
        )

        # ------------------------------------------------------------------
        # Step 4: Preliminary read-only conflict assessment
        # ------------------------------------------------------------------
        detector = ConflictDetector()
        va_base = ctx.profile.main_va_base()
        pre_conflicts = detector.detect(
            initial_active,
            base_intervals=base_intervals,
            base_capabilities=frozenset(ctx.profile.embedded_capabilities),
            va_base=va_base,
        )
        pipeline_steps.append(
            {
                "step": 4,
                "name": "preliminary_conflict_analysis",
                "pre_integration_conflict_count": len(pre_conflicts),
            }
        )

        # ------------------------------------------------------------------
        # Step 5: Deterministic dependency order from registry
        # ------------------------------------------------------------------
        ordered_ids = [s.integration_id for s in self._specs]
        pipeline_steps.append(
            {
                "step": 5,
                "name": "resolve_integration_order",
                "ordered_integration_ids": ordered_ids,
            }
        )

        # ------------------------------------------------------------------
        # Step 6: Enforce mandatory integrations
        # ------------------------------------------------------------------
        mandatory_specs = self.validate_mandatory(
            ctx.enabled_features,
            disabled_integrations=ctx.disabled_integrations,
            integration_mode=ctx.integration_mode,
            enabled_integrations=ctx.enabled_integrations,
        )
        mandatory_ids = frozenset(s.integration_id for s in mandatory_specs)
        pipeline_steps.append(
            {
                "step": 6,
                "name": "validate_mandatory_integrations",
                "mandatory_integrations": sorted(mandatory_ids),
            }
        )

        # ------------------------------------------------------------------
        # Step 7: Resolve applicable composers in dependency order
        # ------------------------------------------------------------------
        applicable_pairs: list[tuple[IntegrationSpec, IntegrationComposer]] = []
        skipped_integrations: dict[str, str] = {}
        for spec in self._specs:
            is_mand = spec.integration_id in mandatory_ids
            if self._is_disabled(
                spec,
                disabled_integrations=ctx.disabled_integrations,
                integration_mode=ctx.integration_mode,
                enabled_integrations=ctx.enabled_integrations,
            ):
                skipped_integrations[spec.integration_id] = "disabled_by_config"
                continue

            composer = self._resolve_composer(spec, is_mandatory=is_mand, ctx=ctx)
            if composer is None:
                skipped_integrations[spec.integration_id] = "not_applicable_unloaded"
                continue
            if composer.spec.integration_id != spec.integration_id:
                raise IntegrationError(
                    f"composer spec mismatch: expected {spec.integration_id!r}, "
                    f"got {composer.spec.integration_id!r}"
                )
            if composer.is_applicable(ctx):
                applicable_pairs.append((spec, composer))
            elif is_mand:
                raise IntegrationError(
                    f"mandatory integration {spec.integration_id!r} reported is_applicable=False "
                    f"for enabled features {sorted(ctx.enabled_features)}"
                )
            else:
                skipped_integrations[spec.integration_id] = "not_applicable"

        pipeline_steps.append(
            {
                "step": 7,
                "name": "select_applicable_composers",
                "applicable": [s.integration_id for s, _ in applicable_pairs],
                "skipped": dict(skipped_integrations),
            }
        )

        # Snapshot pre-existing allocations so we accurately track new ones
        prior_code_alloc_ids = (
            {a.allocation_id for a in ctx.code_allocator.occupancy.all_allocations()}
            if ctx.code_allocator is not None
            else set()
        )
        prior_id_alloc_keys = (
            {(a.namespace, a.resource_id, a.start_id, a.count) for a in ctx.id_allocator.all_allocations()}
            if ctx.id_allocator is not None
            else set()
        )

        # ------------------------------------------------------------------
        # Step 8 & 9: Execute composers and register INTEGRATION_DERIVED mods
        # ------------------------------------------------------------------
        applied_ids: list[str] = []
        active_composer_ids: list[str] = []
        new_modifications: list[Modification] = []
        superseded_ids_set: set[str] = set()
        collected_allocs: dict[str, Allocation] = {}
        collected_id_allocs: dict[tuple[str, str, int, int], IdAllocation] = {}
        all_notes: list[str] = []
        per_integration_audit: dict[str, dict[str, Any]] = {}

        for spec, composer in applicable_pairs:
            if before_composer is not None:
                before_composer(spec, ctx)
            outcome: IntegrationOutcome = composer.compose(ctx)
            if outcome.integration_id != spec.integration_id:
                raise IntegrationError(
                    f"composer {spec.integration_id!r} returned outcome with mismatched "
                    f"integration_id={outcome.integration_id!r}"
                )

            if not spec.replaces_upstream_mods and (
                outcome.superseded_mod_ids
                or any(m.supersedes for m in outcome.modifications)
            ):
                raise IntegrationError(
                    f"integration {spec.integration_id!r} declares replaces_upstream_mods=False "
                    "but attempted to supersede upstream modifications"
                )

            validated_mods: list[Modification] = []
            for raw_mod in outcome.modifications:
                enforced = _enforce_integration_provenance(raw_mod, spec, modfusion_rev)
                try:
                    registry.register(enforced)
                except RegistryError as exc:
                    raise IntegrationError(
                        f"failed to register integration modification {enforced.modification_id!r} "
                        f"from {spec.integration_id!r}: {exc}"
                    ) from exc
                validated_mods.append(enforced)
                new_modifications.append(enforced)
                superseded_ids_set.update(enforced.supersedes)

            superseded_ids_set.update(outcome.superseded_mod_ids)

            for alloc in outcome.allocations:
                collected_allocs[alloc.allocation_id] = alloc
            for id_alloc in outcome.id_allocations:
                key = (id_alloc.namespace, id_alloc.resource_id, id_alloc.start_id, id_alloc.count)
                collected_id_allocs[key] = id_alloc

            all_notes.extend(outcome.notes)
            applied_ids.append(spec.integration_id)
            if spec.capability_id:
                active_composer_ids.append(spec.capability_id)

            per_integration_audit[spec.integration_id] = {
                "strategy": spec.strategy,
                "replaces_upstream_mods": spec.replaces_upstream_mods,
                "alters_upstream_behavior": spec.alters_upstream_behavior,
                "behavior_change_notes": spec.behavior_change_notes,
                "emitted_modification_ids": [m.modification_id for m in validated_mods],
                "superseded_mod_ids": sorted(
                    set(outcome.superseded_mod_ids)
                    | {sid for m in validated_mods for sid in m.supersedes}
                ),
                "outcome_audit": dict(outcome.audit_metadata),
            }
            if after_composer is not None:
                after_composer(spec, outcome, ctx)

        pipeline_steps.append(
            {
                "step": 8,
                "name": "execute_composers",
                "applied_integrations": list(applied_ids),
            }
        )
        pipeline_steps.append(
            {
                "step": 9,
                "name": "register_integration_modifications",
                "registered_count": len(new_modifications),
                "superseded_count": len(superseded_ids_set),
                "modfusion_revision": modfusion_rev,
            }
        )

        # ------------------------------------------------------------------
        # Step 10: Validate registry supersedes graph & harvest allocator results
        # ------------------------------------------------------------------
        try:
            registry.validate_supersedes(require_targets_registered=False)
        except RegistryError as exc:
            raise IntegrationError(f"invalid supersedes graph after integration: {exc}") from exc

        if ctx.code_allocator is not None:
            for alloc in ctx.code_allocator.occupancy.all_allocations():
                if alloc.allocation_id not in prior_code_alloc_ids:
                    collected_allocs[alloc.allocation_id] = alloc

        if ctx.id_allocator is not None:
            for id_alloc in ctx.id_allocator.all_allocations():
                key = (id_alloc.namespace, id_alloc.resource_id, id_alloc.start_id, id_alloc.count)
                if key not in prior_id_alloc_keys:
                    collected_id_allocs[key] = id_alloc

        sorted_allocs = tuple(
            sorted(
                collected_allocs.values(),
                key=lambda a: (a.address_space, a.start, a.end, a.allocation_id),
            )
        )
        sorted_id_allocs = tuple(
            sorted(
                collected_id_allocs.values(),
                key=lambda a: (a.namespace, a.start_id, a.resource_id),
            )
        )
        pipeline_steps.append(
            {
                "step": 10,
                "name": "validate_supersedes_and_allocations",
                "code_allocations": len(sorted_allocs),
                "id_allocations": len(sorted_id_allocs),
            }
        )

        # ------------------------------------------------------------------
        # Step 11: Post-integration conflict re-check for GlobalPlanner readiness
        # ------------------------------------------------------------------
        post_active = registry.active_modifications()
        post_conflicts = detector.detect(
            post_active,
            base_intervals=base_intervals,
            base_capabilities=frozenset(ctx.profile.embedded_capabilities),
            va_base=va_base,
        )
        pipeline_steps.append(
            {
                "step": 11,
                "name": "post_integration_conflict_check",
                "active_modifications": len(post_active),
                "post_integration_conflict_count": len(post_conflicts),
            }
        )

        # ------------------------------------------------------------------
        # Step 12: Emit immutable IntegrationReport for GlobalPlanner re-plan
        # ------------------------------------------------------------------
        pipeline_steps.append(
            {
                "step": 12,
                "name": "emit_integration_report",
                "ready_for_replan": True,
            }
        )

        audit_metadata: dict[str, Any] = {
            "modfusion_revision": modfusion_rev,
            "pipeline_steps": pipeline_steps,
            "capabilities": cap_snapshot,
            "pre_integration_conflict_count": len(pre_conflicts),
            "post_integration_conflict_count": len(post_conflicts),
            "skipped_integrations": skipped_integrations,
            "integrations": per_integration_audit,
            "registry_summary": {
                "total_modifications": len(registry),
                "active_modifications": len(post_active),
                "superseded_modifications": len(registry.superseded_modifications()),
                "base_included_records": len(registry.base_included_records()),
            },
        }

        return IntegrationReport(
            applied_integrations=tuple(applied_ids),
            superseded_mod_ids=tuple(sorted(superseded_ids_set)),
            new_modifications=tuple(new_modifications),
            allocations=sorted_allocs,
            id_allocations=sorted_id_allocs,
            audit_metadata=audit_metadata,
            notes=tuple(all_notes),
            active_composer_ids=tuple(active_composer_ids),
            modfusion_revision=modfusion_rev,
        )
