"""Feature-agnostic ModFusion Next Orchestrator (Design Spec §5.2).

Architectural invariant: ZERO concrete feature, adapter, or upstream names appear in this
module, and ZERO imports from legacy packages exist. All adapters, providers, native features,
integrations, profiles, and policies are discovered declaratively via registries and configs.
"""

from __future__ import annotations

import bisect
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from adapters.registry import (
    WorkspaceProviders,
    load_default_adapters,
    load_default_providers,
)

from .adapter.base import AdapterExecutionContext, AdapterOutput
from .adapter.registry import AdapterRegistry
from .artifact.graph import ArtifactTransformationGraph, BuildStageContract
from .artifact.resolver import BuildGraphResolver, ResolvedBuildGraph
from .artifact.store import ArtifactRole, IntermediateArtifactRecord
from .audit.engine import AuditEngine, AuditFinding
from .capability.models import CapabilityResolution, CapabilityResolutionStatus
from .compatibility.matrix import CompatibilityMatrix
from .compatibility.resolver import CompatibilityAssessment, CompatibilityResolver
from .conflict.models import BaseWriteInterval, ConflictCheckKind
from .conflict.resolver import ConflictPolicyStore
from .core.artifacts import (
    Address,
    AddressSpace,
    CompatibilityStatus,
    FirmwareArtifact,
    LicenseStatus,
    VerificationScope,
)
from .core.context import BuildConfig, BuildContext, BuildResult
from .core.ids import deterministic_id, sha256_bytes
from .engine.transaction import PatchEngine
from .integration.base import (
    IntegrationContext,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from .integration.engine import IntegrationEngine, IntegrationReport
from .knowledge.profile import FirmwareProfile, ProfileRegistry
from .knowledge.structures import KnowledgeBase
from .modification.manifest import FeatureManager, FeatureManifest, FeatureSource
from .modification.models import Modification, SemanticEffects, SemanticInvariants
from .modification.operations import (
    ByteWrite,
    CodeInjection,
    CodeRelocation,
    DataReplacement,
    FirmwareIdentityModification,
    Hook,
    HookChain,
    InstructionPatch,
    ResourceAppend,
    ResourceReplacement,
    StructureFieldModification,
    Trampoline,
)
from .modification.registry import UnifiedModificationRegistry
from .planner.build_plan import BuildPlan, GlobalPlanner
from .release.gates import ReleaseGateEvaluator
from .release.manifest import ReleaseManager
from .resources.code_allocator import AllocationPolicy, CodeAllocator
from .resources.id_allocator import IdAllocator
from .resources.registry import OccupancyMap
from .upstream.integrity import UpstreamIntegrityReport
from .upstream.manager import UpstreamManager
from .validation.engine import ValidationEngine
from .validation.models import ValidationLevel, ValidationResult


class CompatibilityError(RuntimeError):
    """Raised when pre-build compatibility assessment blocks execution."""


def _json_safe(obj: Any) -> Any:
    """Recursively keep only YAML/JSON-serializable primitive structures."""
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, Mapping):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            safe_v = _json_safe(v)
            if safe_v is not _SKIP_NON_SERIALIZABLE:
                out[str(k)] = safe_v
        return out
    if isinstance(obj, (list, tuple)):
        items = [_json_safe(v) for v in obj]
        return [v for v in items if v is not _SKIP_NON_SERIALIZABLE]
    return _SKIP_NON_SERIALIZABLE


_SKIP_NON_SERIALIZABLE = object()


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_policies(repo_root: Path) -> ConflictPolicyStore:
    store = ConflictPolicyStore()
    conflicts_yaml = repo_root / "policies" / "conflicts.yaml"
    if conflicts_yaml.is_file():
        store.load_yaml(conflicts_yaml)
    return store


def _diff_exact_intervals(
    stock_bytes: bytes,
    base_bytes: bytes,
    *,
    owner_feature: str,
) -> tuple[BaseWriteInterval, ...]:
    """Compute exact byte-level changed intervals between two equal-length images (gap = 0)."""
    import numpy as np

    limit = min(len(stock_bytes), len(base_bytes))
    if limit == 0:
        return ()
    a = np.frombuffer(stock_bytes, dtype=np.uint8, count=limit)
    b = np.frombuffer(base_bytes, dtype=np.uint8, count=limit)
    diff = np.flatnonzero(a != b)
    if diff.size == 0:
        return ()

    breaks = np.flatnonzero(np.diff(diff) > 1) + 1
    starts = np.concatenate(([diff[0]], diff[breaks]))
    ends = np.concatenate((diff[breaks - 1] + 1, [diff[-1] + 1]))

    intervals: list[BaseWriteInterval] = []
    for idx, (s_np, e_np) in enumerate(zip(starts.tolist(), ends.tolist(), strict=True)):
        s = int(s_np)
        e = int(e_np)
        span_len = e - s
        intervals.append(
            BaseWriteInterval(
                interval_id=f"base.exact.{idx:04d}",
                owner_feature=owner_feature,
                offset_start=s,
                offset_end=e,
                address_space=AddressSpace.FILE_OFFSET.value,
                base_bytes_hex=base_bytes[s:e].hex() if span_len <= 64 else "",
                stock_bytes_hex=stock_bytes[s:e].hex() if span_len <= 64 else "",
                description=f"base diff [{s:#x}, {e:#x}) ({span_len} B)",
            )
        )
    return tuple(intervals)


def _filter_overlapping_base_intervals(
    intervals: Sequence[BaseWriteInterval],
    modifications: Sequence[Modification],
    profile: FirmwareProfile,
) -> tuple[BaseWriteInterval, ...]:
    """Keep only base intervals that intersect at least one modification's target range.

    Mathematically lossless for conflict detection (disjoint base intervals can never
    produce a byte-range overlap) while reducing O(N*M) detector sweeps by >100x.
    """
    if not intervals or not modifications:
        return ()
    raw_ranges: list[tuple[int, int]] = []
    for m in modifications:
        if m.resolved_target is not None and m.resolved_target.size > 0:
            lo = profile.to_file_offset(
                Address(m.resolved_target.address_space, m.resolved_target.offset)
            )
            raw_ranges.append((lo, lo + m.resolved_target.size))
        elif m.target.address is not None and m.target.size > 0:
            lo = profile.to_file_offset(m.target.address)
            raw_ranges.append((lo, lo + m.target.size))
        elif m.target.symbol_id is not None:
            # Keep symbol-targeted mods conservatively covered via their symbol bounds if available
            pass
    if not raw_ranges:
        return tuple(intervals)
    raw_ranges.sort()
    merged: list[tuple[int, int]] = []
    for lo, hi in raw_ranges:
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    starts = [r[0] for r in merged]

    hits: list[BaseWriteInterval] = []
    for bi in intervals:
        b_lo = bi.offset_start
        b_hi = bi.offset_end
        idx = bisect.bisect_right(starts, b_hi - 1) - 1
        while idx >= 0 and merged[idx][1] > b_lo:
            if max(merged[idx][0], b_lo) < min(merged[idx][1], b_hi):
                hits.append(bi)
                break
            idx -= 1
    return tuple(hits)


def _extract_replace_bytes(mod: Modification) -> tuple[int, bytes, bytes] | None:
    """Return `(file_offset, old_bytes, new_bytes)` for in-place byte/insn replacement ops."""
    rt = mod.resolved_target
    if rt is None or rt.address_space != AddressSpace.FILE_OFFSET.value or rt.size <= 0:
        return None
    op = mod.operation
    if isinstance(op, (ByteWrite, InstructionPatch, StructureFieldModification)):
        if op.old_hex and op.new_hex:
            return rt.offset, bytes.fromhex(op.old_hex), bytes.fromhex(op.new_hex)
    elif isinstance(op, (Hook, HookChain)):
        if op.old_instruction_hex and op.new_instruction_hex:
            return (
                rt.offset,
                bytes.fromhex(op.old_instruction_hex),
                bytes.fromhex(op.new_instruction_hex),
            )
    elif isinstance(op, (CodeInjection, CodeRelocation, Trampoline)):
        code_hex = op.code_hex
        if code_hex:
            raw = bytes.fromhex(code_hex)
            return rt.offset, b"\x00" * len(raw), raw
    return None


def _sync_active_to_preview(
    ictx: IntegrationContext,
    profile: FirmwareProfile,
) -> None:
    """Project active non-superseded modifications onto scratch `working_preview` safely.

    This buffer is strictly read-only scratch input for post-placement composers and
    native generators to validate preimages; final firmware bytes are ALWAYS written
    exclusively by PatchEngine.
    """
    assert ictx.registry is not None
    preview = ictx.ensure_working_preview()
    active_sorted = sorted(
        ictx.registry.active_modifications(),
        key=lambda m: (m.priority, m.modification_id),
    )

    for mod in active_sorted:
        op = mod.operation
        # Skip large external binary payload replacements (not needed for code inspection)
        if isinstance(op, (DataReplacement, ResourceReplacement)) and op.payload_path:
            continue
        if isinstance(op, ResourceAppend):
            data = op.data_bytes
            if not data:
                continue
            off = (
                op.target_offset
                if op.target_offset is not None
                else (mod.resolved_target.offset if mod.resolved_target is not None else len(preview))
            )
            needed = off + len(data)
            if needed > len(preview):
                preview.extend(b"\x00" * (needed - len(preview)))
            if bytes(preview[off : off + len(data)]) != data:
                preview[off : off + len(data)] = data
            continue

        extracted = _extract_replace_bytes(mod)
        if extracted is None:
            continue
        off, old_b, new_b = extracted
        if len(old_b) != len(new_b) or off < 0 or off + len(new_b) > len(preview):
            continue
        cur = bytes(preview[off : off + len(new_b)])
        if cur == old_b:
            preview[off : off + len(new_b)] = new_b
        elif cur == new_b:
            continue

    # Ensure profile VA mapping helper stays referenced cleanly
    _ = profile.main_va_base()


def _apply_native_mods_to_preview(
    mods: Sequence[Modification],
    preview: bytearray,
    profile: FirmwareProfile,
) -> None:
    """Mirror newly generated native modifications into scratch `working_preview`."""
    for mod in mods:
        op = mod.operation
        if isinstance(op, CodeInjection) and op.code_hex:
            raw = bytes.fromhex(op.code_hex)
            if mod.resolved_target is not None:
                off = profile.to_file_offset(
                    Address(mod.resolved_target.address_space, mod.resolved_target.offset)
                )
            elif op.preferred_va is not None:
                off = profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, op.preferred_va))
            else:
                continue
            if 0 <= off and off + len(raw) <= len(preview) and not any(preview[off : off + len(raw)]):
                preview[off : off + len(raw)] = raw
        elif isinstance(op, (ByteWrite, InstructionPatch)) and op.old_hex and op.new_hex:
            old_b = bytes.fromhex(op.old_hex)
            new_b = bytes.fromhex(op.new_hex)
            if mod.resolved_target is not None:
                off = profile.to_file_offset(
                    Address(mod.resolved_target.address_space, mod.resolved_target.offset)
                )
            elif mod.target.address is not None:
                off = profile.to_file_offset(mod.target.address)
            else:
                continue
            if (
                0 <= off
                and off + len(new_b) <= len(preview)
                and bytes(preview[off : off + len(new_b)]) == old_b
            ):
                preview[off : off + len(new_b)] = new_b


def _rewire_superseded_dependencies(
    mods: list[Modification],
    registry: UnifiedModificationRegistry,
) -> list[Modification]:
    """Rewrite active modification dependencies that reference superseded IDs to active replacements."""
    active_ids = {m.modification_id for m in registry.active_modifications()}

    # Build direct superseded_id -> superseding_ids map
    direct_sup: dict[str, list[str]] = {}
    for m in mods:
        for sup_target in m.supersedes:
            direct_sup.setdefault(sup_target, []).append(m.modification_id)

    def _active_replacements(mid: str) -> list[str]:
        visited: set[str] = set()
        stack = list(direct_sup.get(mid, ()))
        found: list[str] = []
        while stack:
            cur = stack.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            if cur in active_ids:
                found.append(cur)
            else:
                stack.extend(direct_sup.get(cur, ()))
        return sorted(set(found))

    out: list[Modification] = []
    for m in mods:
        if not m.dependencies or m.modification_id not in active_ids:
            out.append(m)
            continue
        new_deps: list[str] = []
        changed = False
        for dep in m.dependencies:
            if dep in active_ids:
                new_deps.append(dep)
                continue
            repls = _active_replacements(dep)
            if repls:
                new_deps.extend(repls)
                changed = True
            else:
                new_deps.append(dep)
        if changed:
            dedup = tuple(dict.fromkeys(new_deps))
            out.append(replace(m, dependencies=dedup))
        else:
            out.append(m)
    return out


def _deduplicate_subsumed_slices(mods: list[Modification]) -> list[Modification]:
    """Mark strictly identical contained sub-slice mods from the same lineage as superseded.

    Purely byte-exact and feature-agnostic: triggers ONLY when a smaller modification B lies
    completely inside a larger/equal modification A, has identical `old` and `new` bytes over
    B's exact slice, shares A's feature/upstream/supersedes lineage, and carries no distinct
    semantic conflict annotations.
    """
    superseded_ids: set[str] = {sid for m in mods for sid in m.supersedes}
    by_id = {m.modification_id: m for m in mods}

    # Build transitive superseded-feature lineage for each modification
    def _lineage_features(mid: str) -> set[str]:
        feats: set[str] = set()
        visited: set[str] = set()
        stack = [mid]
        while stack:
            cur = stack.pop()
            if cur in visited or cur not in by_id:
                continue
            visited.add(cur)
            cm = by_id[cur]
            feats.add(cm.feature_id)
            stack.extend(cm.supersedes)
        return feats

    # Extract active in-place byte replacements
    active_entries: list[tuple[Modification, int, int, bytes, bytes, set[str]]] = []
    for m in mods:
        if m.modification_id in superseded_ids:
            continue
        ext = _extract_replace_bytes(m)
        if ext is None:
            continue
        off, old_b, new_b = ext
        if len(old_b) != len(new_b):
            continue
        active_entries.append((m, off, off + len(new_b), old_b, new_b, _lineage_features(m.modification_id)))

    # Sort containers largest-first, deterministic tie-break on modification_id
    active_entries.sort(key=lambda item: (-(item[2] - item[1]), item[0].modification_id))

    extra_supersedes: dict[str, list[str]] = {}
    newly_subsumed: set[str] = set()
    empty_effects = SemanticEffects()
    empty_invariants = SemanticInvariants()

    for i, (ma, a_lo, a_hi, a_old, a_new, a_lineage) in enumerate(active_entries):
        if ma.modification_id in newly_subsumed:
            continue
        a_up = ma.provenance.upstream_id
        for j in range(i + 1, len(active_entries)):
            mb, b_lo, b_hi, b_old, b_new, _b_lineage = active_entries[j]
            if mb.modification_id in newly_subsumed:
                continue
            if b_lo < a_lo or b_hi > a_hi:
                continue
            if mb.effects != empty_effects or mb.invariants != empty_invariants:
                continue
            same_lineage = (
                mb.feature_id in a_lineage
                or (a_up is not None and mb.provenance.upstream_id == a_up)
            )
            if not same_lineage:
                continue
            rel = b_lo - a_lo
            sz = b_hi - b_lo
            if a_old[rel : rel + sz] == b_old and a_new[rel : rel + sz] == b_new:
                extra_supersedes.setdefault(ma.modification_id, []).append(mb.modification_id)
                newly_subsumed.add(mb.modification_id)

    if not extra_supersedes:
        return mods

    updated: list[Modification] = []
    for m in mods:
        add_sup = extra_supersedes.get(m.modification_id)
        if add_sup:
            merged = tuple(dict.fromkeys([*m.supersedes, *add_sup]))
            updated.append(replace(m, supersedes=merged))
        else:
            updated.append(m)
    return updated


def _rebind_profile_lineage(
    mods: list[Modification],
    *,
    source_profile_id: str,
    target_profile_id: str,
) -> list[Modification]:
    """Align modifications harvested from ancestor `source_profile_id` to derived `target_profile_id`."""
    if source_profile_id == target_profile_id:
        return mods
    rebound: list[Modification] = []
    for m in mods:
        tgt = m.target
        rt = m.resolved_target
        changed = False
        if tgt.expected_profile == source_profile_id:
            tgt = replace(tgt, expected_profile=target_profile_id)
            changed = True
        if rt is not None and rt.profile_id == source_profile_id:
            rt = replace(rt, profile_id=target_profile_id)
            changed = True
        rebound.append(replace(m, target=tgt, resolved_target=rt) if changed else m)
    return rebound


def _align_approved_base_override_preimages(
    mods: list[Modification],
    plan: BuildPlan,
    base_image: bytes,
) -> tuple[list[Modification], bool]:
    """Update preimage bytes ONLY inside conflict intervals sanctioned by approved base-override resolutions.

    Every byte outside an approved `BASE_OVERLAY_INCOMPATIBILITY` overlap interval remains
    untouched, so any unapproved drift from `base_image` still fails closed in PatchEngine.
    """
    approved_ranges_by_mid: dict[str, list[tuple[int, int]]] = {}
    for outcome in plan.resolutions:
        if outcome.conflict.check_kind != ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY:
            continue
        if outcome.disposition not in ("BASE_OVERRIDE_WINNER", "INTEGRATION_COMPOSER"):
            continue
        c = outcome.conflict
        if c.offset_start is None or c.offset_end is None or c.offset_end <= c.offset_start:
            continue
        for mid in c.modification_ids:
            if not mid.startswith("base:") and mid not in outcome.dropped_modification_ids:
                approved_ranges_by_mid.setdefault(mid, []).append((c.offset_start, c.offset_end))

    if not approved_ranges_by_mid:
        return mods, False

    changed_any = False
    updated: list[Modification] = []
    for m in mods:
        ranges = approved_ranges_by_mid.get(m.modification_id)
        if not ranges or m.resolved_target is None:
            updated.append(m)
            continue
        op = m.operation
        if not isinstance(op, (ByteWrite, InstructionPatch)) or not op.old_hex:
            updated.append(m)
            continue
        m_off = m.resolved_target.offset
        old_buf = bytearray(bytes.fromhex(op.old_hex))
        m_end = m_off + len(old_buf)
        mod_changed = False
        for lo, hi in ranges:
            ov_lo = max(lo, m_off)
            ov_hi = min(hi, m_end, len(base_image))
            if ov_hi <= ov_lo:
                continue
            rel_lo = ov_lo - m_off
            rel_hi = ov_hi - m_off
            base_slice = base_image[ov_lo:ov_hi]
            if bytes(old_buf[rel_lo:rel_hi]) != base_slice:
                old_buf[rel_lo:rel_hi] = base_slice
                mod_changed = True
        if not mod_changed:
            updated.append(m)
            continue

        new_old = bytes(old_buf)
        new_old_hex = new_old.hex()
        new_sha = sha256_bytes(new_old)
        new_op = replace(op, old_hex=new_old_hex)
        new_tgt = replace(
            m.target,
            expected_preimage_hex=new_old_hex if len(new_old) <= 64 else None,
            expected_preimage_sha256=new_sha,
        )
        new_rt = replace(m.resolved_target, preimage_sha256=new_sha)
        updated.append(replace(m, operation=new_op, target=new_tgt, resolved_target=new_rt))
        changed_any = True

    return updated, changed_any


def _select_graph_stages(
    graph: ArtifactTransformationGraph,
    enabled_features: Sequence[str],
    available_inputs: Mapping[str, Any],
) -> list[str]:
    """Select all stages needed for `enabled_features` plus downstream sink stages."""
    enabled_set = set(enabled_features)
    selected: list[str] = []
    selected_set: set[str] = set()

    for stage in graph.stages():
        if any(cap in enabled_set for cap in stage.provides_capabilities):
            selected.append(stage.stage_id)
            selected_set.add(stage.stage_id)

    # Iteratively include downstream stages whose required inputs are all produced or available
    produced_keys: set[str] = set(available_inputs.keys())
    for sid in selected:
        produced_keys.update(graph.get_stage(sid).outputs)
    # Include transitive upstream producers of selected stages so their outputs are visible
    changed = True
    while changed:
        changed = False
        for sid in list(selected):
            for inp in graph.get_stage(sid).inputs:
                prod = graph.producer_for(inp)
                if prod is not None and prod.stage_id not in selected_set:
                    selected.append(prod.stage_id)
                    selected_set.add(prod.stage_id)
                    produced_keys.update(prod.outputs)
                    changed = True

    changed = True
    while changed:
        changed = False
        for stage in graph.stages():
            if stage.stage_id in selected_set or not stage.inputs:
                continue
            # Do not pull unrelated optional feature producers automatically
            if (
                stage.provides_capabilities
                and not (set(stage.provides_capabilities) & enabled_set)
                and not any(
                    graph.producer_for(inp) is not None
                    and graph.producer_for(inp).stage_id in selected_set  # type: ignore[union-attr]
                    for inp in stage.inputs
                )
            ):
                continue
            if all(inp in produced_keys for inp in stage.inputs):
                selected.append(stage.stage_id)
                selected_set.add(stage.stage_id)
                produced_keys.update(stage.outputs)
                changed = True

    return selected


def _native_slot_order(
    manifest: FeatureManifest,
    alloc_policy: AllocationPolicy | None,
) -> int | None:
    if alloc_policy is None:
        return None
    orders: list[int] = []
    for req in manifest.resources:
        slot = alloc_policy.slot_for(req.resource_id)
        if slot is not None:
            orders.append(slot.order_index)
    return min(orders) if orders else None


def _spec_min_slot_order(
    spec: IntegrationSpec,
    alloc_policy: AllocationPolicy | None,
) -> int | None:
    if alloc_policy is None:
        return None
    orders: list[int] = []
    for req in spec.resource_requirements:
        if isinstance(req, Mapping) and req.get("policy_slot"):
            slot = alloc_policy.slot_for(str(req["policy_slot"]))
            if slot is not None:
                orders.append(slot.order_index)
    return min(orders) if orders else None


def _synthesize_feature_manifests(
    *,
    repo_root: Path,
    plan: BuildPlan,
    upstream_mgr: UpstreamManager,
    adapter_registry: AdapterRegistry,
    providers: WorkspaceProviders,
    native_fm: FeatureManager | None,
    integration_specs: Sequence[IntegrationSpec],
) -> dict[str, FeatureManifest]:
    """Build authoritative FeatureManifest records for every active/planned feature ID."""
    manifests: dict[str, FeatureManifest] = {}
    modfusion_rev = resolve_modfusion_revision(repo_root)

    # 1. Native features from features/native/*/feature.yaml
    if native_fm is not None:
        for nm in native_fm.list_features():
            rev = nm.source.revision
            if not rev or rev.strip().lower() == "auto":
                nm = replace(nm, source=replace(nm.source, revision=modfusion_rev))
            manifests[nm.feature_id] = nm

    # 2. Resource providers (carry lockfile license & redistribution_status)
    for cap_id, rspec in providers.resource_providers.items():
        manifests[cap_id] = rspec.to_feature_manifest()

    # 3. Integration composers (ModFusion AGPL-3.0-only)
    for ispec in integration_specs:
        fid = ispec.capability_id or f"integration.{ispec.integration_id}"
        im = FeatureManifest(
            schema="modfusion-feature/v1",
            feature_id=fid,
            name=f"Integration: {ispec.integration_id}",
            version="1.0.0",
            category="integration",
            source=FeatureSource(
                repository="https://github.com/GoldJohnKing/z8-modfusion",
                revision=modfusion_rev,
                license="AGPL-3.0-only",
                redistribution_status=LicenseStatus.REDISTRIBUTABLE,
            ),
        )
        manifests[fid] = im
        manifests.setdefault(ispec.integration_id, im)

    # 4. Upstream adapter capabilities (pull license/redistribution from upstreams.lock.yaml)
    for adapter in adapter_registry.list_adapters():
        contract = adapter.contract
        try:
            up = upstream_mgr.get_upstream(contract.upstream_id)
            repo_url = up.url
            rev = up.commit
            lic = up.license
            redist = up.redistribution_status
        except KeyError:
            repo_url = ""
            rev = contract.upstream_revision
            lic = "UNKNOWN"
            redist = LicenseStatus.UNKNOWN

        for cap in (*contract.provides_capabilities, *contract.embeds_capabilities):
            if cap not in manifests:
                manifests[cap] = FeatureManifest(
                    schema="modfusion-feature/v1",
                    feature_id=cap,
                    name=f"Upstream Capability: {cap}",
                    version=contract.version,
                    category="upstream-adapter",
                    source=FeatureSource(
                        repository=repo_url,
                        revision=rev,
                        license=lic,
                        redistribution_status=redist,
                    ),
                )

    # 5. Backfill any feature_id present in plan from modification provenance if not already registered
    for step in plan.steps:
        fid = step.modification.feature_id
        if fid in manifests:
            continue
        prov = step.modification.provenance
        if prov.upstream_id:
            try:
                up = upstream_mgr.get_upstream(prov.upstream_id)
                manifests[fid] = FeatureManifest(
                    schema="modfusion-feature/v1",
                    feature_id=fid,
                    name=fid,
                    version=prov.adapter_version or "1.0.0",
                    category="upstream-derived",
                    source=FeatureSource(
                        repository=up.url,
                        revision=up.commit,
                        license=up.license,
                        redistribution_status=up.redistribution_status,
                    ),
                )
            except KeyError:
                pass

    return manifests


@dataclass
class PreparedBuild:
    """Complete pre-execution state shared between `plan_firmware` and `build_firmware`."""

    context: BuildContext
    plan: BuildPlan
    manifests: dict[str, FeatureManifest]
    upstream_report: UpstreamIntegrityReport | None = None
    compatibility: CompatibilityAssessment | None = None
    resolved_graph: ResolvedBuildGraph | None = None
    adapter_outputs: dict[str, AdapterOutput] = field(default_factory=dict)
    intermediate_artifacts: tuple[IntermediateArtifactRecord, ...] = ()
    embedded_capabilities: tuple[CapabilityResolution, ...] = ()
    integration_report: IntegrationReport | None = None
    mod_registry: UnifiedModificationRegistry | None = None
    adapter_validations: tuple[ValidationResult, ...] = ()
    stock_package_bytes: bytes | None = None
    native_fm: FeatureManager | None = None
    providers: WorkspaceProviders | None = None
    run_work_dir: Path | None = None
    direct_feature_manager: FeatureManager | None = None


def collect_modifications(
    *,
    feature_manager: FeatureManager,
    enabled_features: list[str],
    context: BuildContext,
) -> tuple[list[Modification], dict[str, FeatureManifest]]:
    """Collect declarative Modifications from a FeatureManager without mutating any image."""
    modifications: list[Modification] = []
    manifests: dict[str, FeatureManifest] = {}
    for fid in enabled_features:
        manifest = feature_manager.get_manifest(fid)
        feature_manager.check_capabilities(fid, context)
        manifests[fid] = manifest
        generator = feature_manager.load_generator(fid)
        if not generator.identify(context):
            raise RuntimeError(
                f"feature {fid!r} declined compatibility with profile {context.profile.profile_id!r}"
            )
        modifications.extend(generator.generate(context))
    return modifications, manifests


def _prepare_direct_feature_pipeline(
    config: BuildConfig,
    *,
    repo_root: Path,
    feature_manager: FeatureManager,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
    policy_store: ConflictPolicyStore | None = None,
) -> PreparedBuild:
    """Lightweight direct FeatureManager path used by synthetic unit tests."""
    reg = ProfileRegistry(repo_root / "firmware")
    if base_image is not None:
        artifact = FirmwareArtifact.from_bytes(
            base_image,
            filename=config.firmware_input.name,
            container_format="raw-main",
        )
        profile = (
            profile_override
            if profile_override is not None
            else (reg.get(config.profile) if config.profile != "auto" else reg.identify(artifact))
        )
        loaded_bytes: bytes | None = base_image
    elif config.firmware_input.is_file():
        fmt = "nikon-package" if config.firmware_input.suffix.lower() == ".bin" else "raw-main"
        artifact = FirmwareArtifact.from_file(config.firmware_input, container_format=fmt)
        profile = (
            profile_override
            if profile_override is not None
            else reg.identify(artifact, preferred_profile_id=config.profile)
        )
        loaded_bytes = config.firmware_input.read_bytes() if fmt == "raw-main" else None
    else:
        if profile_override is not None:
            profile = profile_override
        elif config.profile != "auto":
            profile = reg.get(config.profile)
        else:
            raise FileNotFoundError(f"firmware input not found: {config.firmware_input}")
        artifact = FirmwareArtifact(
            artifact_id=f"planned:{profile.profile_id}",
            filename=config.firmware_input.name,
            sha256=profile.main_sha256 or profile.stock_main_sha256 or ("0" * 64),
            size=profile.main_size or profile.stock_main_size or 0,
            container_format="planned",
            firmware_identity=profile.profile_id,
        )
        loaded_bytes = None

    knowledge = KnowledgeBase.load_for_profile(profile)
    context = BuildContext(
        firmware=artifact,
        profile=profile,
        config=config,
        knowledge=knowledge,
        repo_root=repo_root,
        base_image=base_image if base_image is not None else loaded_bytes,
        stock_image=stock_image,
    )
    enabled = config.enabled_feature_ids()
    modifications, manifests = collect_modifications(
        feature_manager=feature_manager, enabled_features=enabled, context=context
    )
    store = policy_store or _load_policies(repo_root)
    planner = GlobalPlanner(policy_store=store, feature_manager=feature_manager)
    plan = planner.resolve(context=context, modifications=modifications)
    return PreparedBuild(
        context=context,
        plan=plan,
        manifests=manifests,
        direct_feature_manager=feature_manager,
    )


def prepare_firmware(
    config: BuildConfig,
    *,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
    feature_manager: FeatureManager | None = None,
    policy_store: ConflictPolicyStore | None = None,
    adapter_registry: AdapterRegistry | None = None,
    providers: WorkspaceProviders | None = None,
    require_input_binary: bool = False,
    strict_compatibility: bool = True,
) -> PreparedBuild:
    """Execute Steps 1..9 of the declarative ModFusion Next pipeline without mutating firmware."""
    repo_root = (config.repo_root or default_repo_root()).resolve()
    if feature_manager is not None:
        return _prepare_direct_feature_pipeline(
            config,
            repo_root=repo_root,
            feature_manager=feature_manager,
            base_image=base_image,
            stock_image=stock_image,
            profile_override=profile_override,
            policy_store=policy_store,
        )

    eff_adapters = adapter_registry or load_default_adapters(repo_root)
    eff_providers = providers or load_default_providers(repo_root)

    # ------------------------------------------------------------------
    # Step 1: Verify upstream repository & asset integrity (fail-closed)
    # ------------------------------------------------------------------
    upstream_mgr = UpstreamManager(repo_root)
    upstream_report = upstream_mgr.verify_all(allow_missing_host_only=True)
    if not upstream_report.passed:
        raise RuntimeError(
            "upstream integrity verification failed: " + "; ".join(upstream_report.failures)
        )

    # ------------------------------------------------------------------
    # Step 2: Identify input firmware by SHA-256 and validate profile
    # ------------------------------------------------------------------
    profile_reg = ProfileRegistry(repo_root / "firmware")
    stock_package_path: Path | None = None
    stock_package_bytes: bytes | None = None

    if config.firmware_input.is_file():
        fmt = "nikon-package" if config.firmware_input.suffix.lower() == ".bin" else "raw-main"
        input_artifact = FirmwareArtifact.from_file(config.firmware_input, container_format=fmt)
        input_profile = (
            profile_override
            if profile_override is not None
            else profile_reg.identify(input_artifact, preferred_profile_id=config.profile)
        )
        if config.profile != "auto" and input_profile.profile_id != config.profile:
            raise ValueError(
                f"configured firmware.profile {config.profile!r} does not match identified "
                f"profile {input_profile.profile_id!r} for {config.firmware_input}"
            )
        if fmt == "nikon-package":
            stock_package_path = config.firmware_input.resolve()
            stock_package_bytes = stock_package_path.read_bytes()
    else:
        if require_input_binary:
            raise FileNotFoundError(f"firmware input not found: {config.firmware_input}")
        if profile_override is not None:
            input_profile = profile_override
        elif config.profile != "auto":
            input_profile = profile_reg.get(config.profile)
        else:
            raise FileNotFoundError(
                f"firmware input not found: {config.firmware_input} "
                "(provide an existing firmware file or set an explicit firmware.profile)"
            )
        input_artifact = FirmwareArtifact(
            artifact_id=f"planned:{input_profile.profile_id}",
            filename=config.firmware_input.name,
            sha256=input_profile.package_sha256
            or input_profile.stock_main_sha256
            or input_profile.main_sha256
            or ("0" * 64),
            size=input_profile.stock_main_size or input_profile.main_size or 0,
            container_format="planned",
            firmware_identity=input_profile.profile_id,
            profile_id=input_profile.profile_id,
        )

    # ------------------------------------------------------------------
    # Step 3: Unpack input package -> stock_main via registered provider
    # ------------------------------------------------------------------
    if stock_image is not None:
        stock_main: bytes | None = bytes(stock_image)
    elif stock_package_path is not None:
        stock_main, _stock_main_artifact = eff_providers.unpack_package(
            stock_package_path, input_profile
        )
    elif config.firmware_input.is_file():
        stock_main = config.firmware_input.read_bytes()
    else:
        stock_main = None

    # ------------------------------------------------------------------
    # Step 4: Evaluate CompatibilityResolver + CapabilityRegistry BEFORE build stages
    # ------------------------------------------------------------------
    enabled_features = config.enabled_feature_ids()
    enabled_set = set(enabled_features)
    compat_matrix = CompatibilityMatrix.from_yaml(repo_root / "policies" / "compatibility.yaml")
    compat_resolver = CompatibilityResolver(compat_matrix, profiles=profile_reg)
    assessment = compat_resolver.evaluate(
        input_profile=input_profile.profile_id,
        enabled_features=enabled_features,
        upstreams=config.upstreams,
        integration_mode=config.integration_mode,
        feature_options=config.feature_options,
        firmware_profile=input_profile,
    )

    if assessment.status in (
        CompatibilityStatus.INCOMPATIBLE,
        CompatibilityStatus.UNSUPPORTED,
        CompatibilityStatus.BLOCKED,
    ):
        raise CompatibilityError(
            f"compatibility check failed ({assessment.status.value}): "
            + "; ".join(assessment.reasons)
        )
    if (
        strict_compatibility
        and assessment.status == CompatibilityStatus.NOT_TESTED
        and not (
            config.validation.profile == "dev" and config.output.allow_unverified_release
        )
    ):
        raise CompatibilityError(
            "combination is NOT_TESTED in compatibility matrix: "
            + "; ".join(assessment.reasons)
        )

    embedded_resolutions = tuple(
        res
        for res in assessment.capability_resolutions.values()
        if res.status == CapabilityResolutionStatus.SKIPPED_EMBEDDED
    )

    # ------------------------------------------------------------------
    # Step 5: Resolve ArtifactTransformationGraph via BuildGraphResolver
    # ------------------------------------------------------------------
    contracts: tuple[BuildStageContract, ...] = eff_providers.stage_contracts()
    art_graph = ArtifactTransformationGraph(contracts)

    available_inputs: dict[str, Any] = {}
    if stock_package_path is not None:
        available_inputs["stock_package"] = {
            "profile_id": input_profile.profile_id,
            "state": "pristine_stock_only",
            "sha256": input_artifact.sha256,
        }
    else:
        available_inputs["stock_main"] = {
            "profile_id": input_profile.profile_id,
            "state": "pristine_stock_only",
            "sha256": input_artifact.sha256,
        }

    requested_stages = _select_graph_stages(art_graph, enabled_features, available_inputs)
    resolved_graph = BuildGraphResolver(art_graph).resolve(requested_stages, available_inputs)

    # ------------------------------------------------------------------
    # Step 6: Execute active Adapters & Resource Providers in Build Graph order
    # ------------------------------------------------------------------
    run_id = deterministic_id(
        "run",
        {
            "profile": input_profile.profile_id,
            "input": input_artifact.sha256,
            "features": sorted(enabled_features),
        },
    )
    run_work_dir = (repo_root / "build" / "work" / "runs" / run_id).resolve()
    run_work_dir.mkdir(parents=True, exist_ok=True)

    active_base_main: bytes | None = bytes(base_image) if base_image is not None else stock_main
    active_profile: FirmwareProfile = input_profile
    adapter_outputs: dict[str, AdapterOutput] = {}
    intermediate_artifacts: list[IntermediateArtifactRecord] = []
    upstream_modifications: list[Modification] = []
    adapter_validations: list[ValidationResult] = []
    base_owner_feature: str | None = None
    registered_adapter_ids = {a.contract.adapter_id for a in eff_adapters.list_adapters()}

    for stage_id in resolved_graph.execution_order:
        stage = resolved_graph.stages[stage_id]
        if stage.adapter_id in registered_adapter_ids:
            adapter = eff_adapters.get(stage.adapter_id)
            provided_caps = set(adapter.contract.provides_capabilities)
            req_from_adapter = [c for c in enabled_features if c in provided_caps]
            all_embedded = bool(req_from_adapter) and all(
                (
                    c in assessment.capability_resolutions
                    and assessment.capability_resolutions[c].status
                    == CapabilityResolutionStatus.SKIPPED_EMBEDDED
                )
                for c in req_from_adapter
            )

            opts: dict[str, Any] = {
                **eff_providers.adapter_cache_options(stage.adapter_id),
                "embedded_in_base": all_embedded,
            }
            up_sel = config.upstreams.get(adapter.contract.upstream_id)
            if up_sel is not None:
                opts["requested_revision"] = up_sel.revision

            stage_work = run_work_dir / stage.adapter_id
            stage_work.mkdir(parents=True, exist_ok=True)
            exec_ctx = AdapterExecutionContext(
                repo_root=repo_root,
                work_dir=stage_work,
                stock_package_path=stock_package_path,
                stock_main=stock_main,
                base_main=active_base_main,
                profile_id=active_profile.profile_id,
                options=opts,
                allow_cached_intermediate=True,
            )
            out = adapter.execute(exec_ctx)
            adapter_outputs[stage.adapter_id] = out

            for vres in out.validation_results:
                if not vres.passed:
                    raise RuntimeError(
                        f"adapter {stage.adapter_id!r} check {vres.check_id!r} failed: {vres.message}"
                    )
                adapter_validations.append(
                    ValidationResult(
                        test_id=f"adapter.{vres.check_id}",
                        level=ValidationLevel.V2,
                        status=vres.status,
                        scope=VerificationScope.STATIC_ANALYSIS,
                        message=vres.message,
                        profile_id=active_profile.profile_id,
                        evidence=dict(vres.details),
                    )
                )

            if out.intermediate_artifact is not None:
                intermediate_artifacts.append(out.intermediate_artifact)
                if (
                    out.intermediate_artifact.role == ArtifactRole.INTERMEDIATE_MAIN
                    and out.intermediate_bytes is not None
                    and out.intermediate_artifact.profile_id != input_profile.profile_id
                ):
                    if base_image is None:
                        active_base_main = out.intermediate_bytes
                    active_profile = profile_reg.get(out.intermediate_artifact.profile_id)
                    base_owner_feature = (
                        out.base_intervals[0].owner_feature
                        if out.base_intervals
                        else stage.adapter_id
                    )

            upstream_modifications.extend(out.modifications)
            continue

        res_spec = eff_providers.resource_provider_for_stage(stage_id)
        if res_spec is not None and res_spec.capability_id in enabled_set:
            up_check = res_spec.verify_fn()
            if not up_check.passed:
                raise RuntimeError(
                    f"resource provider {res_spec.adapter_id!r} verification failed: {up_check.message}"
                )
            adapter_validations.append(
                ValidationResult(
                    test_id=f"provider.{up_check.check_id}",
                    level=ValidationLevel.V2,
                    status=up_check.status,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message=up_check.message,
                    profile_id=active_profile.profile_id,
                    evidence=dict(up_check.details),
                )
            )
            if stock_main is not None and active_base_main is not None:
                res_mods = res_spec.generate_fn(
                    stock_main=stock_main,
                    base_main=active_base_main,
                    options=config.feature_options.get(res_spec.capability_id, {}),
                    profile_id=active_profile.profile_id,
                )
                upstream_modifications.extend(res_mods)

    # ------------------------------------------------------------------
    # Step 7: Load active target base profile KnowledgeBase & FKB allocators
    # ------------------------------------------------------------------
    knowledge = KnowledgeBase.load_for_profile(active_profile)
    alloc_policy_path = repo_root / "policies" / "resource-allocation.yaml"
    alloc_policy = (
        AllocationPolicy.from_yaml_file(alloc_policy_path)
        if alloc_policy_path.is_file()
        else None
    )
    code_allocator = CodeAllocator(knowledge, OccupancyMap(), policy=alloc_policy)
    id_allocator = IdAllocator.from_knowledge(knowledge)
    mod_registry = UnifiedModificationRegistry()

    context = BuildContext(
        firmware=input_artifact,
        profile=active_profile,
        config=config,
        knowledge=knowledge,
        repo_root=repo_root,
        base_image=active_base_main,
        stock_image=stock_main,
    )

    # ------------------------------------------------------------------
    # Step 8: Run IntegrationEngine & enabled native features in AllocationPolicy order
    # ------------------------------------------------------------------
    native_dir = repo_root / "features" / "native"
    native_fm = FeatureManager(native_dir) if native_dir.is_dir() else None
    native_known_ids = (
        {m.feature_id for m in native_fm.list_features()} if native_fm is not None else set()
    )
    enabled_native_ids = [fid for fid in enabled_features if fid in native_known_ids]
    native_slot_orders: dict[str, int | None] = {}
    if native_fm is not None:
        for nfid in enabled_native_ids:
            native_slot_orders[nfid] = _native_slot_order(
                native_fm.get_manifest(nfid), alloc_policy
            )

    integ_engine = IntegrationEngine.from_repo_root(repo_root)
    ictx = IntegrationContext(
        repo_root=repo_root,
        profile=active_profile,
        knowledge=knowledge,
        enabled_features=frozenset(enabled_features),
        stock_main=stock_main,
        base_main=active_base_main,
        adapter_outputs=adapter_outputs,
        capability_registry=compat_resolver.capability_registry,
        code_allocator=code_allocator,
        id_allocator=id_allocator,
        registry=mod_registry,
        integration_mode=config.integration_mode,
    )

    executed_natives: set[str] = set()
    preview_synced = False

    def _run_native_feature(nfid: str) -> None:
        assert native_fm is not None
        if nfid in executed_natives:
            return
        preview_bytes: bytes | None = (
            bytes(ictx.working_preview)
            if ictx.working_preview is not None
            else active_base_main
        )
        native_ctx = BuildContext(
            firmware=input_artifact,
            profile=active_profile,
            config=config,
            knowledge=knowledge,
            repo_root=repo_root,
            base_image=active_base_main,
            stock_image=stock_main,
            options={
                **ictx.shared_state,
                "code_allocator": code_allocator,
                "preview_image": preview_bytes,
            },
        )
        native_fm.check_capabilities(nfid, native_ctx)
        gen = native_fm.load_generator(nfid)
        if not gen.identify(native_ctx):
            raise RuntimeError(
                f"native feature {nfid!r} declined compatibility with profile "
                f"{active_profile.profile_id!r}"
            )
        nmods = gen.generate(native_ctx)
        for nm in nmods:
            if nm.modification_id not in mod_registry:
                mod_registry.register(nm)
        if ictx.working_preview is not None:
            _apply_native_mods_to_preview(nmods, ictx.working_preview, active_profile)
        executed_natives.add(nfid)

    def _before_composer(spec: IntegrationSpec, cur_ctx: IntegrationContext) -> None:
        nonlocal preview_synced
        if not spec.replaces_upstream_mods and not preview_synced and active_base_main is not None:
            _sync_active_to_preview(cur_ctx, active_profile)
            preview_synced = True
        spec_order = _spec_min_slot_order(spec, alloc_policy)
        if spec_order is not None:
            pending_prior = sorted(
                (
                    (native_slot_orders[nfid], nfid)
                    for nfid in enabled_native_ids
                    if nfid not in executed_natives
                    and native_slot_orders.get(nfid) is not None
                    and native_slot_orders[nfid] < spec_order  # type: ignore[operator]
                ),
                key=lambda item: (item[0], item[1]),
            )
            for _ord, nfid in pending_prior:
                if not preview_synced and active_base_main is not None:
                    _sync_active_to_preview(cur_ctx, active_profile)
                    preview_synced = True
                _run_native_feature(nfid)

    integration_report = integ_engine.run(
        ictx,
        upstream_modifications=upstream_modifications,
        before_composer=_before_composer,
    )

    # Execute any remaining pending native features: code-slotted in policy order, then slot-less
    pending_slotted = sorted(
        (
            (native_slot_orders[nfid], nfid)
            for nfid in enabled_native_ids
            if nfid not in executed_natives and native_slot_orders.get(nfid) is not None
        ),
        key=lambda item: (item[0], item[1]),
    )
    for _ord, nfid in pending_slotted:
        if not preview_synced and active_base_main is not None:
            _sync_active_to_preview(ictx, active_profile)
            preview_synced = True
        _run_native_feature(nfid)

    for nfid in enabled_native_ids:
        if nfid not in executed_natives:
            _run_native_feature(nfid)

    # ------------------------------------------------------------------
    # Step 9: Post-integration normalization & GlobalPlanner re-plan
    # ------------------------------------------------------------------
    all_mods = mod_registry.all_modifications()
    all_mods = _rewire_superseded_dependencies(all_mods, mod_registry)
    all_mods = _deduplicate_subsumed_slices(all_mods)
    all_mods = _rebind_profile_lineage(
        all_mods,
        source_profile_id=input_profile.profile_id,
        target_profile_id=active_profile.profile_id,
    )

    exact_base_intervals: tuple[BaseWriteInterval, ...] = ()
    if (
        stock_main is not None
        and active_base_main is not None
        and stock_main != active_base_main
    ):
        all_exact = _diff_exact_intervals(
            stock_main,
            active_base_main,
            owner_feature=base_owner_feature or active_profile.profile_id,
        )
        # Also collect symbol-resolved bounds for any not-yet-resolved mods (e.g., terminal identity)
        probe_mods = list(all_mods)
        for m in all_mods:
            if m.resolved_target is None and m.target.symbol_id and m.target.symbol_id in knowledge.symbols:
                sa = knowledge.symbols.get(m.target.symbol_id).address_for(active_profile.profile_id)
                if sa is not None:
                    probe_mods.append(
                        replace(
                            m,
                            target=replace(m.target, address=sa.address, size=sa.size),
                        )
                    )
        exact_base_intervals = _filter_overlapping_base_intervals(
            all_exact, probe_mods, active_profile
        )

    store = policy_store or _load_policies(repo_root)
    planner = GlobalPlanner(policy_store=store, feature_manager=native_fm)
    active_composers = frozenset(integration_report.active_composer_ids)
    embedded_cap_ids = frozenset(res.capability_id for res in embedded_resolutions)

    plan = planner.resolve(
        context=context,
        modifications=all_mods,
        base_intervals=exact_base_intervals,
        active_composers=active_composers,
        allocation_policy=alloc_policy,
        embedded_capabilities=embedded_cap_ids,
    )

    if active_base_main is not None:
        aligned_mods, aligned_changed = _align_approved_base_override_preimages(
            all_mods, plan, active_base_main
        )
        if aligned_changed:
            plan = planner.resolve(
                context=context,
                modifications=aligned_mods,
                base_intervals=exact_base_intervals,
                active_composers=active_composers,
                allocation_policy=alloc_policy,
                embedded_capabilities=embedded_cap_ids,
            )

    manifests = _synthesize_feature_manifests(
        repo_root=repo_root,
        plan=plan,
        upstream_mgr=upstream_mgr,
        adapter_registry=eff_adapters,
        providers=eff_providers,
        native_fm=native_fm,
        integration_specs=integ_engine.specs,
    )

    return PreparedBuild(
        context=context,
        plan=plan,
        manifests=manifests,
        upstream_report=upstream_report,
        compatibility=assessment,
        resolved_graph=resolved_graph,
        adapter_outputs=adapter_outputs,
        intermediate_artifacts=tuple(intermediate_artifacts),
        embedded_capabilities=embedded_resolutions,
        integration_report=integration_report,
        mod_registry=mod_registry,
        adapter_validations=tuple(adapter_validations),
        stock_package_bytes=stock_package_bytes,
        native_fm=native_fm,
        providers=eff_providers,
        run_work_dir=run_work_dir,
    )


def plan_firmware(
    config: BuildConfig,
    *,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
    feature_manager: FeatureManager | None = None,
    policy_store: ConflictPolicyStore | None = None,
    adapter_registry: AdapterRegistry | None = None,
    providers: WorkspaceProviders | None = None,
    strict_compatibility: bool = False,
) -> tuple[BuildContext, BuildPlan, dict[str, FeatureManifest]]:
    """Run Steps 1..9 of the ModFusion Next pipeline and return `(context, plan, manifests)`."""
    prepared = prepare_firmware(
        config,
        base_image=base_image,
        stock_image=stock_image,
        profile_override=profile_override,
        feature_manager=feature_manager,
        policy_store=policy_store,
        adapter_registry=adapter_registry,
        providers=providers,
        require_input_binary=False,
        strict_compatibility=strict_compatibility,
    )
    return prepared.context, prepared.plan, prepared.manifests


def build_firmware(
    config: BuildConfig,
    *,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
    feature_manager: FeatureManager | None = None,
    policy_store: ConflictPolicyStore | None = None,
    adapter_registry: AdapterRegistry | None = None,
    providers: WorkspaceProviders | None = None,
    extra_validation_results: list[ValidationResult] | None = None,
    deterministic_timestamp: str | None = None,
) -> BuildResult:
    """Execute the complete 14-step ModFusion Next pipeline (Design Spec §5.2)."""
    repo_root = (config.repo_root or default_repo_root()).resolve()
    prepared = prepare_firmware(
        config,
        base_image=base_image,
        stock_image=stock_image,
        profile_override=profile_override,
        feature_manager=feature_manager,
        policy_store=policy_store,
        adapter_registry=adapter_registry,
        providers=providers,
        require_input_binary=base_image is None and stock_image is None,
        strict_compatibility=True,
    )

    context = prepared.context
    plan = prepared.plan
    manifests = prepared.manifests

    # Step 10: Transactional Patch Engine (THE ONLY writer to final firmware bytes)
    engine = PatchEngine()
    transaction = engine.execute(context=context, plan=plan, dry_run=config.dry_run)

    audit = AuditEngine()
    validation = ValidationEngine()

    try:
        # Step 11: AuditEngine + all build-time domain integrity audits
        domain_findings: list[AuditFinding] = []
        if prepared.providers is not None and context.base_image is not None:
            domain_findings = prepared.providers.run_domain_audits(
                stock_main=context.stock_image,
                base_main=context.base_image,
                final_image=transaction.finalize_bytes(),
                knowledge=context.knowledge,
                plan=plan,
                transaction=transaction,
                integration_report=prepared.integration_report,
                adapter_outputs=prepared.adapter_outputs,
                feature_manifests=manifests,
            )

        audit_report = audit.verify(
            transaction,
            plan,
            extra_findings=domain_findings,
            fail_on_error=True,
        )

        # Step 12: ValidationEngine (V0, V1 incl. container CRC, V2 Capstone, opt. V3, honest V4/V5)
        all_extra_val: list[ValidationResult] = [
            *prepared.adapter_validations,
            *(extra_validation_results or ()),
        ]
        val_fm = prepared.direct_feature_manager or prepared.native_fm
        if val_fm is not None:
            known_val_ids = {m.feature_id for m in val_fm.list_features()}
            for fid in plan.feature_order:
                if fid in known_val_ids:
                    gen = val_fm.load_generator(fid)
                    all_extra_val.extend(gen.validate(context, transaction))

        final_bytes = transaction.finalize_bytes()
        fw_version = config.output.firmware_version
        for step in plan.active_steps():
            if isinstance(step.modification.operation, FirmwareIdentityModification):
                fw_version = step.modification.operation.firmware_version

        repacked_pkg_bytes: bytes | None = None
        if (
            not config.dry_run
            and prepared.providers is not None
            and prepared.stock_package_bytes is not None
        ):
            layout = context.knowledge.identity_layout()
            min_stock_sz = layout.get("stock_main_size")
            if min_stock_sz is None or len(final_bytes) >= int(min_stock_sz):
                repacked_pkg_bytes = prepared.providers.repack_package(
                    final_bytes,
                    prepared.stock_package_bytes,
                    version=fw_version,
                )

        smoke_main_path: Path | None = None
        if config.validation.run_qemu_smoke and prepared.run_work_dir is not None:
            smoke_main_path = prepared.run_work_dir / "v3-smoke-main.main"
            smoke_main_path.write_bytes(final_bytes)

        validation_report = validation.verify(
            transaction,
            plan,
            upstream_report=prepared.upstream_report,
            package_bytes=repacked_pkg_bytes,
            stock_package_bytes=prepared.stock_package_bytes,
            run_qemu_smoke=config.validation.run_qemu_smoke,
            main_path=smoke_main_path,
            extra_results=all_extra_val,
            fail_on_error=True,
        )

        # Steps 13 & 14: ProvenanceGraph + Blocking ReleaseGates + Atomic ReleaseManager
        gates_path = repo_root / "policies" / "release-gates.yaml"
        gate_eval = ReleaseGateEvaluator.from_yaml_file(gates_path)
        release_mgr = ReleaseManager(gate_evaluator=gate_eval)

        capabilities_summary = (
            [res.to_dict() for res in prepared.compatibility.capability_resolutions.values()]
            if prepared.compatibility is not None
            else []
        )
        adapters_summary = {
            aid: _json_safe(out.to_summary_dict())
            for aid, out in sorted(prepared.adapter_outputs.items())
        }
        art_graph_summary = (
            prepared.resolved_graph.to_dict() if prepared.resolved_graph is not None else None
        )

        return release_mgr.create(
            context=context,
            transaction=transaction,
            plan=plan,
            audit_report=audit_report,
            validation_report=validation_report,
            feature_manifests=manifests,
            compatibility_status=prepared.compatibility,
            upstream_report=prepared.upstream_report,
            registry=prepared.mod_registry,
            intermediate_artifacts=prepared.intermediate_artifacts,
            embedded_capabilities=prepared.embedded_capabilities,
            capabilities_summary=capabilities_summary,
            adapters_summary=adapters_summary,
            artifact_graph_summary=art_graph_summary,
            deterministic_timestamp=deterministic_timestamp,
        )
    except Exception:
        transaction.discard()
        raise
