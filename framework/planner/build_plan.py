"""GlobalPlanner and deterministic BuildPlan (all 6 TargetLocators, FKB protected regions,
16-check ConflictResolver, base_intervals, and explicit step dispositions)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..conflict.detector import ConflictDetector
from ..conflict.models import BaseWriteInterval, ConflictRecord
from ..conflict.resolver import (
    ConflictPolicyStore,
    ConflictResolver,
    ResolvedConflictOutcome,
)
from ..core.artifacts import (
    Address,
    AddressSpace,
    ConflictClassification,
    ModificationSourceType,
)
from ..core.context import BuildContext
from ..core.ids import deterministic_id, sha256_bytes
from ..dependency.types import DependencyEdge
from ..knowledge.locator import LocatorMethod, ResolvedTarget, TargetLocator
from ..knowledge.structures import KnowledgeBase, RegionDef
from ..modification.manifest import FeatureManager
from ..modification.models import Modification
from ..modification.operations import (
    CodeInjection,
    CodeRelocation,
    ConditionalModification,
    FirmwareIdentityModification,
    FunctionWrapper,
    Hook,
    HookChain,
    HookDispatcher,
    OperationKind,
    ResourceAppend,
    Trampoline,
)
from ..resources.code_allocator import AllocationPolicy
from ..resources.hook_registry import HookContract, HookEntry, HookMode, HookParticipant
from ..resources.id_allocator import IdAllocation
from ..resources.registry import Allocation, ResourceKind, ResourceRegistry
from .dependencies import FeatureDependencyPlanner, ModificationDependencyPlanner


class PlanningError(RuntimeError):
    """Raised when any planning stage fails (blocks all binary writes)."""


class StepDisposition(StrEnum):
    """Auditable per-step planning disposition."""

    APPLY = "APPLY"
    SKIP_SUPERSEDED = "SKIP_SUPERSEDED"
    SKIP_EMBEDDED = "SKIP_EMBEDDED"
    SKIP_IDENTICAL = "SKIP_IDENTICAL"
    SKIP_OVERRIDDEN = "SKIP_OVERRIDDEN"
    APPLIED_IN_BASE = "APPLIED_IN_BASE"


@dataclass(frozen=True)
class PlannedStep:
    """Single deterministic execution or audited-skip step inside a BuildPlan."""

    order: int
    modification: Modification
    resolved_target: ResolvedTarget | None
    disposition: str = StepDisposition.APPLY.value
    disposition_reason: str = ""
    allocation: Allocation | None = None
    resolution_id: str | None = None
    superseded_by: tuple[str, ...] = ()

    @property
    def reason(self) -> str:
        return self.disposition_reason

    def to_dict(self) -> dict[str, Any]:
        return {
            "order": self.order,
            "modification_id": self.modification.modification_id,
            "feature_id": self.modification.feature_id,
            "source_type": self.modification.source_type.value,
            "operation_kind": self.modification.operation.kind.value,
            "executable": self.modification.executable,
            "disposition": self.disposition,
            "disposition_reason": self.disposition_reason,
            "resolved_target": self.resolved_target.to_dict() if self.resolved_target else None,
            "allocation": self.allocation.to_dict() if self.allocation else None,
            "resolution_id": self.resolution_id,
            "superseded_by": list(self.superseded_by),
        }


@dataclass(frozen=True)
class BuildPlan:
    """Complete, deterministic, auditable Build Plan emitted BEFORE any binary write."""

    plan_id: str
    plan_sha256: str
    profile_id: str
    feature_order: tuple[str, ...]
    steps: tuple[PlannedStep, ...]
    conflicts: tuple[ConflictRecord, ...] = ()
    resolutions: tuple[ResolvedConflictOutcome, ...] = ()
    allocations: tuple[Allocation, ...] = ()
    hook_entries: tuple[HookEntry, ...] = ()
    id_allocations: tuple[IdAllocation, ...] = ()
    allocation_map_sha256: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def hook_chains(self) -> tuple[HookEntry, ...]:
        """Compatibility view exposing registered hook entries."""
        return self.hook_entries

    def active_steps(self) -> list[PlannedStep]:
        return [s for s in self.steps if s.disposition == StepDisposition.APPLY.value]

    def skipped_steps(self) -> list[PlannedStep]:
        return [s for s in self.steps if s.disposition != StepDisposition.APPLY.value]

    def superseded_steps(self) -> list[PlannedStep]:
        return [s for s in self.steps if s.disposition == StepDisposition.SKIP_SUPERSEDED.value]

    def base_steps(self) -> list[PlannedStep]:
        return [s for s in self.steps if s.disposition == StepDisposition.APPLIED_IN_BASE.value]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-plan/v2",
            "plan_id": self.plan_id,
            "plan_sha256": self.plan_sha256,
            "profile_id": self.profile_id,
            "feature_order": list(self.feature_order),
            "modification_count": len(self.steps),
            "active_count": len(self.active_steps()),
            "skipped_count": len(self.skipped_steps()),
            "conflict_count": len(self.conflicts),
            "resolved_conflicts": len(self.resolutions),
            "allocation_map_sha256": self.allocation_map_sha256,
            "steps": [s.to_dict() for s in self.steps],
            "conflicts": [c.to_dict() for c in self.conflicts],
            "resolutions": [r.to_dict() for r in self.resolutions],
            "allocations": [a.to_dict() for a in self.allocations],
            "hook_entries": [h.to_dict() for h in self.hook_entries],
            "id_allocations": [i.to_dict() for i in self.id_allocations],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


def _compute_superseded_map(modifications: Sequence[Modification]) -> dict[str, tuple[str, ...]]:
    """Map every superseded modification_id to the sorted active modification IDs superseding it."""
    by_id = {m.modification_id: m for m in modifications}
    direct_superseded_by: dict[str, set[str]] = {}
    for m in modifications:
        for orig_id in m.supersedes:
            direct_superseded_by.setdefault(orig_id, set()).add(m.modification_id)

    # Identify active superseder chains
    result: dict[str, tuple[str, ...]] = {}
    for orig_id in sorted(direct_superseded_by):
        if orig_id not in by_id:
            continue
        superseders = sorted(direct_superseded_by[orig_id])
        result[orig_id] = tuple(superseders)
    return result


def _protected_write_regions(kb: KnowledgeBase) -> list[RegionDef]:
    """Return FKB PROTECTED regions excluding the profile's boot copy coverage range."""
    boot_copy_id = str(
        kb.identity_layout().get("boot_copy_range_region", "main.boot.copy_range")
    )
    return sorted(
        (
            r
            for r in kb.regions.values()
            if r.state == "PROTECTED" and r.region_id != boot_copy_id
        ),
        key=lambda r: r.region_id,
    )


def _region_file_bounds(kb: KnowledgeBase, region: RegionDef) -> tuple[int, int]:
    lo = kb.profile.to_file_offset(Address(region.address_space, region.start))
    hi = kb.profile.to_file_offset(Address(region.address_space, region.end))
    return lo, hi


class GlobalPlanner:
    """Executes the deterministic planning pipeline without ever mutating firmware bytes."""

    def __init__(
        self,
        policy_store: ConflictPolicyStore,
        feature_manager: FeatureManager | None = None,
    ) -> None:
        self.policy_store = policy_store
        self.feature_manager = feature_manager
        self._feat_dag = FeatureDependencyPlanner()
        self._mod_dag = ModificationDependencyPlanner()
        self._detector = ConflictDetector()

    def _resolve_target(
        self,
        mod: Modification,
        locator: TargetLocator,
        image: bytes | None,
    ) -> ResolvedTarget | None:
        if mod.resolved_target is not None:
            return mod.resolved_target
        t = mod.target
        if (
            isinstance(
                mod.operation,
                (
                    CodeInjection,
                    Trampoline,
                    CodeRelocation,
                    ResourceAppend,
                    FirmwareIdentityModification,
                ),
            )
            and t.address is None
            and t.symbol_id is None
            and not t.byte_pattern_hex
            and not t.instruction_pattern
            and not t.structure_id
            and not t.caller_symbol_id
        ):
            return None

        method = LocatorMethod(t.method)

        if method == LocatorMethod.EXACT_ADDRESS:
            if t.address is None:
                raise PlanningError(f"modification {mod.modification_id!r} missing target.address")
            return locator.resolve_exact_address(
                t.address,
                size=t.size,
                image=image,
                expected_profile=t.expected_profile,
                expected_preimage_hex=t.expected_preimage_hex,
                expected_sha256=t.expected_preimage_sha256,
                symbol_id=t.symbol_id,
                evidence_ids=mod.provenance.evidence_ids,
                allow_append=t.allow_append,
            )

        if method == LocatorMethod.SEMANTIC_SYMBOL:
            if not t.symbol_id:
                raise PlanningError(
                    f"modification {mod.modification_id!r} missing target.symbol_id"
                )
            return locator.resolve_symbol(
                t.symbol_id,
                image=image,
                offset_delta=t.offset_delta,
                size_override=t.size if t.size > 0 else None,
                expected_preimage_hex=t.expected_preimage_hex,
                expected_sha256=t.expected_preimage_sha256,
            )

        if method == LocatorMethod.BYTE_SIGNATURE:
            if image is None or not t.byte_pattern_hex:
                raise PlanningError(
                    f"BYTE_SIGNATURE target on {mod.modification_id!r} requires loaded image "
                    "and byte_pattern_hex"
                )
            pat = bytes.fromhex(t.byte_pattern_hex)
            mask = bytes.fromhex(t.byte_mask_hex) if t.byte_mask_hex else None
            return locator.resolve_byte_signature(
                pat,
                image,
                mask=mask,
                size=t.size if t.size > 0 else len(pat),
                symbol_id=t.symbol_id,
                offset_delta=t.offset_delta,
                search_range=t.search_range,
                expected_preimage_hex=t.expected_preimage_hex,
                expected_sha256=t.expected_preimage_sha256,
            )

        if method == LocatorMethod.INSTRUCTION_PATTERN:
            if image is None or not t.instruction_pattern:
                raise PlanningError(
                    f"INSTRUCTION_PATTERN target on {mod.modification_id!r} requires loaded image "
                    "and instruction_pattern"
                )
            search_range = t.search_range if t.search_range is not None else (0, len(image))
            return locator.resolve_instruction_pattern(
                list(t.instruction_pattern),
                image,
                search_range=search_range,
                symbol_id=t.symbol_id,
                offset_delta=t.offset_delta,
                size=t.size if t.size > 0 else None,
                expected_preimage_hex=t.expected_preimage_hex,
                expected_sha256=t.expected_preimage_sha256,
            )

        if method == LocatorMethod.CONTROL_FLOW:
            caller = t.caller_symbol_id or t.symbol_id
            if image is None or not caller:
                raise PlanningError(
                    f"CONTROL_FLOW target on {mod.modification_id!r} requires loaded image "
                    "and caller_symbol_id (or symbol_id)"
                )
            return locator.resolve_control_flow(
                caller,
                image,
                expected_target_symbol_id=t.expected_target_symbol_id,
                scan_bytes=t.scan_bytes,
                size=t.size if t.size > 0 else 4,
                expected_preimage_hex=t.expected_preimage_hex,
                expected_sha256=t.expected_preimage_sha256,
            )

        if method == LocatorMethod.STRUCTURE_FIELD:
            if not t.structure_id or not t.field_name:
                raise PlanningError(
                    f"modification {mod.modification_id!r} missing structure_id/field_name"
                )
            return locator.resolve_structure_field(
                t.structure_id,
                t.field_name,
                image=image,
                entry_index=t.entry_index,
                base_symbol_id=t.symbol_id,
                expected_preimage_hex=t.expected_preimage_hex,
                expected_sha256=t.expected_preimage_sha256,
            )

        raise PlanningError(
            f"unsupported target locator method {t.method!r} on {mod.modification_id!r}"
        )

    def _is_protected_write_sanctioned(
        self,
        mod: Modification,
        file_lo: int,
        file_hi: int,
        va_base: int,
    ) -> bool:
        if mod.operation.kind == OperationKind.FIRMWARE_IDENTITY_MODIFICATION:
            return True
        for rec in self.policy_store.all_records():
            if (
                rec.review_status == "approved"
                and rec.classification == ConflictClassification.COMPOSABLE
                and rec.executor_implemented
                and rec.covers_range(file_lo, file_hi, va_base)
                and mod.feature_id in rec.participants
                and mod.feature_id not in rec.drop_features
                and (rec.winner_feature is None or rec.winner_feature == mod.feature_id)
            ):
                return True
        return False

    def resolve(
        self,
        context: BuildContext,
        modifications: Sequence[Modification],
        *,
        feature_order: list[str] | None = None,
        base_intervals: Sequence[BaseWriteInterval] = (),
        base_modifications: Sequence[Modification] = (),
        embedded_capabilities: frozenset[str] | None = None,
        active_composers: frozenset[str] = frozenset(),
        allocation_policy: AllocationPolicy | None = None,
        mutual_exclusions: Sequence[tuple[str, str]] = (),
        dependency_edges: Sequence[DependencyEdge] = (),
    ) -> BuildPlan:
        """Execute deterministic global planning and emit an immutable BuildPlan."""
        profile = context.profile
        kb = context.knowledge
        image = context.base_image if context.base_image is not None else context.stock_image
        va_base = profile.main_va_base()

        # Normalize input permutation immediately so all downstream behavior is input-order independent
        sorted_input = sorted(modifications, key=lambda m: m.modification_id)
        sorted_base_mods = sorted(base_modifications, key=lambda m: m.modification_id)

        # Stage 1: Feature dependencies
        if feature_order is None:
            enabled = sorted({m.feature_id for m in sorted_input})
            if self.feature_manager is not None:
                known_fids = {m.feature_id for m in self.feature_manager.list_features()}
                manifests = {
                    fid: self.feature_manager.get_manifest(fid)
                    for fid in enabled
                    if fid in known_fids
                }
                if set(manifests) == set(enabled):
                    for fid in enabled:
                        self.feature_manager.check_capabilities(fid, context)
                    feature_order = self._feat_dag.resolve(
                        enabled,
                        manifests,
                        available_capabilities=profile.capabilities,
                        mutual_exclusions=mutual_exclusions,
                        dependency_edges=dependency_edges,
                    )
                else:
                    feature_order = enabled
            else:
                feature_order = enabled

        # Stage 2: Pre-classify superseded & embedded modifications before resolving against base image
        superseded_map = _compute_superseded_map(sorted_input)
        eff_embedded_caps = (
            embedded_capabilities
            if embedded_capabilities is not None
            else frozenset(profile.embedded_capabilities)
        )
        embedded_skip_reasons: dict[str, str] = {}
        for mod in sorted_input:
            if mod.modification_id in superseded_map:
                continue
            if (
                mod.source_type == ModificationSourceType.UPSTREAM_DERIVED
                and mod.capability_ids
                and set(mod.capability_ids).issubset(eff_embedded_caps)
            ):
                caps_str = ", ".join(sorted(mod.capability_ids))
                embedded_skip_reasons[mod.modification_id] = (
                    f"SKIPPED_EMBEDDED: capabilities [{caps_str}] already embedded in {profile.profile_id}"
                )

        # Stage 3: Resolve targets & validate modification-level constraints for active candidates
        locator = TargetLocator(kb)
        resolved_mods: list[Modification] = []
        for mod in sorted_input:
            is_pre_skipped = (
                mod.modification_id in superseded_map
                or mod.modification_id in embedded_skip_reasons
            )
            if not is_pre_skipped:
                for c in mod.constraints:
                    if c.startswith("capability:"):
                        cap = c.split(":", 1)[1]
                        if not profile.has_capability(cap):
                            raise PlanningError(
                                f"modification {mod.modification_id!r} requires capability {cap!r} "
                                f"missing from profile {profile.profile_id!r}"
                            )
                    elif c.startswith("profile:"):
                        req_prof = c.split(":", 1)[1]
                        if profile.profile_id != req_prof:
                            raise PlanningError(
                                f"modification {mod.modification_id!r} requires profile {req_prof!r}, "
                                f"active is {profile.profile_id!r}"
                            )
                rt = self._resolve_target(mod, locator, image)
                resolved_mods.append(mod.with_resolved_target(rt) if rt is not None else mod)
            else:
                resolved_mods.append(mod)

        # Stage 4: Build Modification Dependency DAG & validate acyclicity and MUTUAL_EXCLUSION
        ordered_mods = self._mod_dag.sort(
            resolved_mods,
            feature_order=feature_order,
            mutual_exclusions=mutual_exclusions,
            dependency_edges=dependency_edges,
        )
        mod_by_id = {m.modification_id: m for m in ordered_mods}

        # Collect base intervals (explicit + any base_modifications with resolved targets)
        all_base_intervals: list[BaseWriteInterval] = list(base_intervals)
        for bm in sorted_base_mods:
            if bm.resolved_target is not None and bm.resolved_target.size > 0:
                all_base_intervals.append(
                    BaseWriteInterval(
                        interval_id=bm.modification_id,
                        owner_feature=bm.feature_id,
                        offset_start=bm.resolved_target.offset,
                        offset_end=bm.resolved_target.end,
                        address_space=bm.resolved_target.address_space,
                        symbol_id=bm.resolved_target.symbol_id or bm.target.symbol_id,
                        description=bm.tag or bm.modification_id,
                    )
                )

        # Stage 5: Detect Conflicts across all 16 checks (excluding pre-skipped embedded/superseded)
        active_for_detection = [
            m
            for m in ordered_mods
            if m.modification_id not in superseded_map
            and m.modification_id not in embedded_skip_reasons
        ]
        avail_code_regions = [
            (
                profile.to_main_va(Address(r.address_space, r.start))
                if r.address_space != AddressSpace.MAIN_VA.value
                else r.start,
                profile.to_main_va(Address(r.address_space, r.end))
                if r.address_space != AddressSpace.MAIN_VA.value
                else r.end,
            )
            for r in kb.available_code_regions()
        ]
        conflicts = self._detector.detect(
            active_for_detection,
            base_intervals=all_base_intervals,
            va_base=va_base,
            code_regions=avail_code_regions,
        )

        # Stage 6: Resolve Conflicts strictly via 5-state ConflictResolver (fail-closed)
        resolver = ConflictResolver(
            self.policy_store,
            va_base=va_base,
            conflict_overrides=context.config.conflict_overrides,
            active_composers=active_composers,
        )
        outcomes = resolver.resolve_all(conflicts, mod_by_id)

        dropped_disposition: dict[str, tuple[str, str, str]] = {}  # mid -> (disp, res_id, reason)
        resolution_notes: dict[str, tuple[str, str]] = {}  # mid -> (res_id, reason)
        for outcome in outcomes:
            disp_for_drop = (
                StepDisposition.SKIP_IDENTICAL.value
                if outcome.classification == ConflictClassification.IDENTICAL
                else StepDisposition.SKIP_OVERRIDDEN.value
            )
            for dmid in outcome.dropped_modification_ids:
                dropped_disposition[dmid] = (
                    disp_for_drop,
                    outcome.record.conflict_id,
                    outcome.action_taken,
                )
            for mid in outcome.conflict.modification_ids:
                if mid in mod_by_id and mid not in dropped_disposition:
                    resolution_notes[mid] = (outcome.record.conflict_id, outcome.action_taken)

        # Stage 7: Enforce FKB PROTECTED regions on remaining active writes (zero hardcoded feature names!)
        protected_regions = [
            (r.region_id, *_region_file_bounds(kb, r)) for r in _protected_write_regions(kb)
        ]
        for mod in active_for_detection:
            if mod.modification_id in dropped_disposition:
                continue
            if mod.resolved_target is None or mod.resolved_target.size <= 0:
                continue
            rt = mod.resolved_target
            f_lo = profile.to_file_offset(Address(rt.address_space, rt.offset))
            f_hi = f_lo + rt.size
            for reg_id, p_lo, p_hi in protected_regions:
                if max(f_lo, p_lo) < min(f_hi, p_hi) and not self._is_protected_write_sanctioned(
                    mod, f_lo, f_hi, va_base
                ):
                    raise PlanningError(
                        f"modification {mod.modification_id!r} (feature={mod.feature_id!r}, "
                        f"op={mod.operation.kind.value}) targets FKB PROTECTED region "
                        f"{reg_id!r} [{p_lo:#x}, {p_hi:#x}) without FirmwareIdentityModification "
                        "or an approved COMPOSABLE override policy"
                    )

        # Stage 8: Allocate Shared Resources via FKB-driven ResourceRegistry & AllocationPolicy
        eff_policy = allocation_policy
        if eff_policy is None:
            default_policy_path = context.repo_root / "policies" / "resource-allocation.yaml"
            if default_policy_path.is_file():
                eff_policy = AllocationPolicy.from_yaml_file(default_policy_path)

        resources = ResourceRegistry(kb, allocation_policy=eff_policy)
        mod_allocs: dict[str, Allocation] = {}

        def _alloc_sort_key(item: tuple[int, Modification]) -> tuple[int, str, int]:
            idx, m = item
            op_cur = m.operation
            while isinstance(op_cur, ConditionalModification):
                if not op_cur.condition_met:
                    return (20_000, m.modification_id, idx)
                op_cur = op_cur.inner_operation
            rid = getattr(op_cur, "resource_id", None) or getattr(
                op_cur, "trampoline_resource_id", None
            ) or getattr(op_cur, "shim_resource_id", None) or ""
            if eff_policy is not None and rid:
                order_i, key_s = eff_policy.slot_order_key(str(rid))
                return (order_i, key_s, idx)
            return (10_000, m.modification_id, idx)

        for _idx, mod in sorted(enumerate(ordered_mods), key=_alloc_sort_key):
            mid = mod.modification_id
            if (
                mid in superseded_map
                or mid in embedded_skip_reasons
                or mid in dropped_disposition
            ):
                continue
            op = mod.operation
            while isinstance(op, ConditionalModification):
                if not op.condition_met:
                    break
                op = op.inner_operation
            if isinstance(op, ConditionalModification) and not op.condition_met:
                continue

            if isinstance(op, CodeInjection):
                alloc = resources.code.allocate(
                    resource_id=op.resource_id,
                    owner_feature=mod.feature_id,
                    modification_id=mid,
                    size=len(op.code_bytes),
                    alignment=op.alignment,
                    kind=ResourceKind.CODE_CAVE,
                    preferred_va=op.preferred_va,
                    branch_reach_from_vas=op.branch_reach_from_vas,
                    image=image,
                    require_zero=op.require_zero_preimage,
                )
                mod_allocs[mid] = alloc
            elif isinstance(op, CodeRelocation) and op.code_hex:
                alloc = resources.code.allocate(
                    resource_id=op.resource_id or op.unit_name,
                    owner_feature=mod.feature_id,
                    modification_id=mid,
                    size=len(op.code_bytes),
                    alignment=op.alignment,
                    kind=ResourceKind.CODE_CAVE,
                    preferred_va=op.new_base_va,
                    image=image,
                    require_zero=True,
                )
                mod_allocs[mid] = alloc
            elif isinstance(op, Trampoline) and op.code_hex:
                reach_vas = tuple(v for v in (op.target_va, op.return_va) if v is not None)
                alloc = resources.code.allocate(
                    resource_id=op.resource_id,
                    owner_feature=mod.feature_id,
                    modification_id=mid,
                    size=len(op.code_bytes),
                    alignment=op.alignment,
                    kind=ResourceKind.HOOK_TRAMPOLINE,
                    preferred_va=op.allocated_va,
                    branch_reach_from_vas=reach_vas,
                    image=image,
                    require_zero=True,
                )
                mod_allocs[mid] = alloc
            elif isinstance(op, Hook):
                tramp_va = op.trampoline_va
                if op.trampoline_code_hex:
                    res_id = op.trampoline_resource_id or f"trampoline:{mid}"
                    alloc = resources.code.allocate(
                        resource_id=res_id,
                        owner_feature=mod.feature_id,
                        modification_id=mid,
                        size=len(bytes.fromhex(op.trampoline_code_hex)),
                        alignment=16,
                        kind=ResourceKind.HOOK_TRAMPOLINE,
                        preferred_va=op.trampoline_va,
                        image=image,
                        require_zero=True,
                    )
                    mod_allocs[mid] = alloc
                    tramp_va = alloc.start

                target_va: int | None = None
                if mod.resolved_target is not None:
                    target_va = profile.to_main_va(
                        Address(mod.resolved_target.address_space, mod.resolved_target.offset)
                    )
                contract = HookContract(
                    preserve_original=op.preserve_original,
                    preserve_registers=op.preserve_registers,
                    preserve_stack=op.preserve_stack,
                    restore_control_flow=op.restore_control_flow,
                    calling_convention=op.calling_convention,
                )
                participant = HookParticipant(
                    feature_id=mod.feature_id,
                    modification_id=mid,
                    handler=op.handler_name,
                    priority=op.priority,
                    mode=HookMode(op.mode),
                    contract=contract,
                    entry_va=target_va,
                    trampoline_va=tramp_va,
                )
                resources.hooks.register(
                    op.hook_id,
                    op.target_symbol or mod.target.symbol_id or op.hook_id,
                    participant,
                    target_va=target_va,
                )
            elif isinstance(op, HookChain) and op.shim_code_hex:
                res_id = op.shim_resource_id or f"shim:{mid}"
                alloc = resources.code.allocate(
                    resource_id=res_id,
                    owner_feature=mod.feature_id,
                    modification_id=mid,
                    size=len(bytes.fromhex(op.shim_code_hex)),
                    alignment=16,
                    kind=ResourceKind.HOOK_TRAMPOLINE,
                    preferred_va=op.shim_va,
                    image=image,
                    require_zero=True,
                )
                mod_allocs[mid] = alloc
            elif isinstance(op, HookDispatcher) and op.dispatcher_code_hex:
                alloc = resources.code.allocate(
                    resource_id=f"dispatcher:{op.hook_id}",
                    owner_feature=mod.feature_id,
                    modification_id=mid,
                    size=len(bytes.fromhex(op.dispatcher_code_hex)),
                    alignment=16,
                    kind=ResourceKind.HOOK_TRAMPOLINE,
                    preferred_va=op.dispatcher_va,
                    image=image,
                    require_zero=True,
                )
                mod_allocs[mid] = alloc
            elif isinstance(op, FunctionWrapper) and op.wrapper_code_hex:
                alloc = resources.code.allocate(
                    resource_id=op.resource_id or f"wrapper:{mid}",
                    owner_feature=mod.feature_id,
                    modification_id=mid,
                    size=len(bytes.fromhex(op.wrapper_code_hex)),
                    alignment=16,
                    kind=ResourceKind.HOOK_TRAMPOLINE,
                    preferred_va=op.wrapper_va,
                    image=image,
                    require_zero=True,
                )
                mod_allocs[mid] = alloc

        if self.feature_manager is not None:
            known_fids = {m.feature_id for m in self.feature_manager.list_features()}
            for fid in feature_order:
                if fid not in known_fids:
                    continue
                manifest = self.feature_manager.get_manifest(fid)
                for req in manifest.resources:
                    if req.kind in ("string_id", "menu_id", "module_id", "model_slot"):
                        resources.ids.allocate(
                            namespace=req.kind,
                            resource_id=req.resource_id,
                            owner_feature=fid,
                            count=req.count,
                            preferred_start=req.preferred_va,
                        )

        hook_entries = tuple(resources.hooks.all_entries())
        all_allocs = tuple(resources.occupancy.all_allocations())
        id_allocs = tuple(resources.ids.all_allocations())
        alloc_sha = resources.occupancy.sha256()

        # Stage 9: Emit deterministic, fully auditable PlannedSteps
        steps: list[PlannedStep] = []
        order_counter = 0

        for bm in sorted_base_mods:
            steps.append(
                PlannedStep(
                    order=order_counter,
                    modification=bm,
                    resolved_target=bm.resolved_target,
                    disposition=StepDisposition.APPLIED_IN_BASE.value,
                    disposition_reason=f"already applied in base profile {profile.profile_id}",
                )
            )
            order_counter += 1

        for mod in ordered_mods:
            mid = mod.modification_id
            if mid in superseded_map:
                sup_ids = superseded_map[mid]
                steps.append(
                    PlannedStep(
                        order=order_counter,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition=StepDisposition.SKIP_SUPERSEDED.value,
                        disposition_reason=(
                            f"SUPERSEDED_BY_INTEGRATION: superseded by {', '.join(sup_ids)}"
                        ),
                        superseded_by=sup_ids,
                    )
                )
            elif mid in embedded_skip_reasons:
                steps.append(
                    PlannedStep(
                        order=order_counter,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition=StepDisposition.SKIP_EMBEDDED.value,
                        disposition_reason=embedded_skip_reasons[mid],
                    )
                )
            elif mid in dropped_disposition:
                disp, rid, reason = dropped_disposition[mid]
                steps.append(
                    PlannedStep(
                        order=order_counter,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition=disp,
                        disposition_reason=reason,
                        resolution_id=rid,
                    )
                )
            elif isinstance(mod.operation, ConditionalModification) and not mod.operation.condition_met:
                steps.append(
                    PlannedStep(
                        order=order_counter,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition=StepDisposition.SKIP_OVERRIDDEN.value,
                        disposition_reason=f"conditional guard false: {mod.operation.condition_expr}",
                    )
                )
            else:
                res_id, res_reason = resolution_notes.get(mid, (None, "scheduled for execution"))
                steps.append(
                    PlannedStep(
                        order=order_counter,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition=StepDisposition.APPLY.value,
                        disposition_reason=res_reason,
                        allocation=mod_allocs.get(mid),
                        resolution_id=res_id,
                    )
                )
            order_counter += 1

        canonical_payload = {
            "profile_id": profile.profile_id,
            "feature_order": list(feature_order),
            "steps": [s.to_dict() for s in steps],
            "conflicts": [c.to_dict() for c in conflicts],
            "resolutions": [r.to_dict() for r in outcomes],
            "alloc_sha256": alloc_sha,
            "id_allocations": [i.to_dict() for i in id_allocs],
        }
        plan_sha = sha256_bytes(
            json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )
        plan_id = deterministic_id("plan", canonical_payload)

        return BuildPlan(
            plan_id=plan_id,
            plan_sha256=plan_sha,
            profile_id=profile.profile_id,
            feature_order=tuple(feature_order),
            steps=tuple(steps),
            conflicts=tuple(conflicts),
            resolutions=tuple(outcomes),
            allocations=all_allocs,
            hook_entries=hook_entries,
            id_allocations=id_allocs,
            allocation_map_sha256=alloc_sha,
        )
