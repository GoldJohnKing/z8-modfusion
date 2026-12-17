"""GlobalPlanner and deterministic BuildPlan (Spec Section 7.2 11-stage pipeline)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..core.artifacts import Address
from ..core.context import BuildContext
from ..core.ids import deterministic_id, sha256_bytes
from ..knowledge.locator import LocatorMethod, ResolvedTarget, TargetLocator
from ..modification.manifest import FeatureManager
from ..modification.models import Modification
from ..modification.operations import (
    CodeInjection,
    HookInstall,
    IdentityUpdate,
    OperationKind,
    ResourceAppend,
)
from ..resources.hook_registry import (
    HookChainPlan,
    HookContract,
    HookMode,
    HookParticipant,
)
from ..resources.id_allocator import IdAllocation
from ..resources.registry import Allocation, ResourceKind, ResourceRegistry
from .conflicts import ConflictDetector, ConflictRecord
from .dependencies import FeatureDependencyPlanner, ModificationDependencyPlanner
from .resolver import ConflictPolicyStore, ConflictResolver, ResolvedConflictOutcome


class PlanningError(RuntimeError):
    """Raised when any of the 11 planning stages fails (blocks all binary writes)."""


@dataclass(frozen=True)
class PlannedStep:
    """Single deterministic execution step inside a BuildPlan."""

    order: int
    modification: Modification
    resolved_target: ResolvedTarget | None
    disposition: str = "APPLY"  # APPLY | SKIP | CHAINED | TRANSFORMED
    allocation: Allocation | None = None
    resolution_id: str | None = None
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "order": self.order,
            "modification_id": self.modification.modification_id,
            "feature_id": self.modification.feature_id,
            "operation_kind": self.modification.operation.kind.value,
            "disposition": self.disposition,
            "resolved_target": self.resolved_target.to_dict() if self.resolved_target else None,
            "allocation": self.allocation.to_dict() if self.allocation else None,
            "resolution_id": self.resolution_id,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class BuildPlan:
    """Complete, deterministic, auditable Build Plan emitted BEFORE any binary write (ADR-003)."""

    plan_id: str
    plan_sha256: str
    profile_id: str
    feature_order: tuple[str, ...]
    steps: tuple[PlannedStep, ...]
    conflicts: tuple[ConflictRecord, ...] = ()
    resolutions: tuple[ResolvedConflictOutcome, ...] = ()
    allocations: tuple[Allocation, ...] = ()
    hook_chains: tuple[HookChainPlan, ...] = ()
    id_allocations: tuple[IdAllocation, ...] = ()
    allocation_map_sha256: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def active_steps(self) -> list[PlannedStep]:
        return [s for s in self.steps if s.disposition != "SKIP"]

    def skipped_steps(self) -> list[PlannedStep]:
        return [s for s in self.steps if s.disposition == "SKIP"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-plan/v1",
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
            "hook_chains": [h.to_dict() for h in self.hook_chains],
            "id_allocations": [i.to_dict() for i in self.id_allocations],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


class GlobalPlanner:
    """Executes the 11-stage planning pipeline (Spec Section 7.2).

    Never writes to the output firmware image.
    """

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
        # CodeInjection / ResourceAppend / IdentityUpdate may not have a pre-allocated target offset yet
        if isinstance(mod.operation, (CodeInjection, ResourceAppend, IdentityUpdate)) and t.address is None and t.symbol_id is None:
            return None

        exp_bytes = bytes.fromhex(t.expected_preimage_hex) if t.expected_preimage_hex else None
        method = LocatorMethod(t.method)
        if method == LocatorMethod.SEMANTIC_SYMBOL:
            if not t.symbol_id:
                raise PlanningError(f"modification {mod.modification_id!r} missing target.symbol_id")
            return locator.resolve_symbol(
                t.symbol_id,
                image=image,
                offset_delta=t.offset_delta,
                size_override=t.size if t.size > 0 else None,
                expected_bytes=exp_bytes,
                expected_sha256=t.expected_preimage_sha256,
            )
        if method == LocatorMethod.EXACT_ADDRESS:
            if t.address is None:
                raise PlanningError(f"modification {mod.modification_id!r} missing target.address")
            return locator.resolve_exact_address(
                t.address,
                size=t.size,
                image=image,
                expected_profile=t.expected_profile,
                expected_bytes=exp_bytes,
                expected_sha256=t.expected_preimage_sha256,
                symbol_id=t.symbol_id,
                evidence_ids=mod.provenance.evidence_ids,
                allow_append=t.allow_append,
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
                expected_bytes=exp_bytes,
            )
        if method == LocatorMethod.BYTE_SIGNATURE:
            if image is None or not t.byte_pattern_hex:
                raise PlanningError(
                    f"BYTE_SIGNATURE target on {mod.modification_id!r} requires loaded image and byte_pattern_hex"
                )
            pat = bytes.fromhex(t.byte_pattern_hex)
            mask = bytes.fromhex(t.byte_mask_hex) if t.byte_mask_hex else None
            return locator.resolve_byte_signature(
                pat,
                image,
                mask=mask,
                size=t.size or len(pat),
                symbol_id=t.symbol_id,
                offset_delta=t.offset_delta,
            )
        raise PlanningError(f"unsupported target locator method {t.method!r} on {mod.modification_id!r}")

    def resolve(
        self,
        context: BuildContext,
        modifications: list[Modification],
        *,
        feature_order: list[str] | None = None,
    ) -> BuildPlan:
        """Run stages 2..11 of Spec Section 7.2 and emit an immutable, deterministic BuildPlan."""
        profile = context.profile
        kb = context.knowledge
        image = context.base_image if context.base_image is not None else context.stock_image

        # Stage 2: Feature dependencies (when FeatureManager is attached)
        if feature_order is None:
            enabled = sorted({m.feature_id for m in modifications})
            if self.feature_manager is not None:
                manifests = {
                    fid: self.feature_manager.get_manifest(fid)
                    for fid in enabled
                    if fid in {m.feature_id for m in self.feature_manager.list_features()}
                }
                if set(manifests) == set(enabled):
                    for fid in enabled:
                        self.feature_manager.check_capabilities(fid, context)
                    feature_order = self._feat_dag.resolve(
                        enabled, manifests, available_capabilities=profile.capabilities
                    )
                else:
                    feature_order = enabled
            else:
                feature_order = enabled

        # Stage 4 & 5: Resolve targets & validate preconditions
        locator = TargetLocator(kb)
        resolved_mods: list[Modification] = []
        for mod in modifications:
            # IdentityUpdate restricted exclusively to identity feature/module (Spec 4.6)
            if (
                mod.operation.kind == OperationKind.IDENTITY_UPDATE
                and mod.feature_id not in ("identity", "z8aio/identity")
            ):
                raise PlanningError(
                    f"IdentityUpdate operation in {mod.modification_id!r} is only permitted for "
                    f"the identity module, got feature_id={mod.feature_id!r}"
                )
            # Check capability constraints on modification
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

        # Stage 6: Build Modification Dependency DAG & validate acyclicity
        ordered_mods = self._mod_dag.sort(resolved_mods, feature_order=feature_order)
        mod_by_id = {m.modification_id: m for m in ordered_mods}

        # Stage 7: Detect Conflicts (C1..C8)
        conflicts = self._detector.detect(ordered_mods)

        # Stage 8: Apply Conflict Policies (fail-closed)
        va_base = profile.main_va_base()
        resolver = ConflictResolver(self.policy_store, va_base=va_base)
        outcomes = resolver.resolve_all(conflicts, mod_by_id)

        dropped_ids: dict[str, tuple[str, str]] = {}
        chained_ids: dict[str, str] = {}
        for outcome in outcomes:
            for dmid in outcome.dropped_modification_ids:
                dropped_ids[dmid] = (outcome.record.conflict_id, outcome.action_taken)
            if outcome.chained_hook_id is not None:
                for mid in outcome.conflict.modification_ids:
                    chained_ids[mid] = outcome.record.conflict_id

        # Stage 9: Allocate Shared Resources (CodeAllocator, HookRegistry, IdAllocator)
        resources = ResourceRegistry(kb)
        mod_allocs: dict[str, Allocation] = {}
        for mod in ordered_mods:
            if mod.modification_id in dropped_ids:
                continue
            op = mod.operation
            if isinstance(op, CodeInjection):
                alloc = resources.code.allocate(
                    resource_id=op.resource_id,
                    owner_feature=mod.feature_id,
                    modification_id=mod.modification_id,
                    size=len(op.code_bytes),
                    alignment=op.alignment,
                    kind=ResourceKind.CODE_CAVE,
                    preferred_va=op.preferred_va,
                    branch_reach_from_vas=op.branch_reach_from_vas,
                    image=image,
                    require_zero=op.require_zero_preimage,
                )
                mod_allocs[mod.modification_id] = alloc
            elif isinstance(op, HookInstall):
                tramp_va = op.trampoline_va
                if op.trampoline_code_hex:
                    res_id = op.trampoline_resource_id or f"trampoline:{mod.modification_id}"
                    alloc = resources.code.allocate(
                        resource_id=res_id,
                        owner_feature=mod.feature_id,
                        modification_id=mod.modification_id,
                        size=len(bytes.fromhex(op.trampoline_code_hex)),
                        alignment=16,
                        kind=ResourceKind.HOOK_TRAMPOLINE,
                        preferred_va=op.trampoline_va,
                        image=image,
                        require_zero=True,
                    )
                    mod_allocs[mod.modification_id] = alloc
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
                    modification_id=mod.modification_id,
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

        # Allocate any declared string_id resources from FeatureManifests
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

        hook_chains = tuple(resources.hooks.build_all_chains())
        all_allocs = tuple(resources.occupancy.all_allocations())
        id_allocs = tuple(resources.ids.all_allocations())
        alloc_sha = resources.occupancy.sha256()

        # Stage 10 & 11: Emit Deterministic Build Plan
        steps: list[PlannedStep] = []
        for idx, mod in enumerate(ordered_mods):
            mid = mod.modification_id
            if mid in dropped_ids:
                rid, reason = dropped_ids[mid]
                steps.append(
                    PlannedStep(
                        order=idx,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition="SKIP",
                        allocation=None,
                        resolution_id=rid,
                        reason=reason,
                    )
                )
            else:
                disp = "CHAINED" if mid in chained_ids else "APPLY"
                steps.append(
                    PlannedStep(
                        order=idx,
                        modification=mod,
                        resolved_target=mod.resolved_target,
                        disposition=disp,
                        allocation=mod_allocs.get(mid),
                        resolution_id=chained_ids.get(mid),
                        reason="",
                    )
                )

        canonical_payload = {
            "profile_id": profile.profile_id,
            "feature_order": feature_order,
            "steps": [s.to_dict() for s in steps],
            "alloc_sha256": alloc_sha,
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
            hook_chains=hook_chains,
            id_allocations=id_allocs,
            allocation_map_sha256=alloc_sha,
        )
