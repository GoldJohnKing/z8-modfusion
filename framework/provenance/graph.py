"""End-to-end ProvenanceGraph tracing every modified byte back to modifications, supersedes chains,
intermediate artifacts, embedded capabilities, upstream commits, and asset hashes."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..audit.engine import AuditReport
from ..core.artifacts import FirmwareArtifact
from ..core.ids import sha256_bytes
from ..engine.writeset import Write
from ..modification.models import Modification
from ..planner.build_plan import BuildPlan, StepDisposition
from ..validation.models import ValidationReport

if TYPE_CHECKING:
    from ..engine.transaction import BuildTransaction
    from ..modification.registry import UnifiedModificationRegistry


@dataclass(frozen=True)
class ProvenanceNode:
    node_id: str
    kind: str  # input_firmware | intermediate_artifact | profile | upstream | feature | modification | embedded_capability | plan | write | output_binary | audit | validation
    label: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.node_id,
            "kind": self.kind,
            "label": self.label,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class ProvenanceEdge:
    src: str
    dst: str
    relation: str

    def to_dict(self) -> dict[str, str]:
        return {"from": self.src, "to": self.dst, "relation": self.relation}


def _locked_assets_for_upstream(repo_root: Path | None, upstream_id: str) -> dict[str, str]:
    """Lookup locked asset SHA-256s for `upstream_id` from upstreams.lock.yaml if present."""
    if repo_root is None or not upstream_id:
        return {}
    lock_path = Path(repo_root) / "upstreams" / "upstreams.lock.yaml"
    if not lock_path.is_file():
        return {}
    try:
        from ..upstream.manager import UpstreamManager

        mgr = UpstreamManager(repo_root)
        return {
            asset.id: asset.sha256
            for asset in mgr.list_assets()
            if asset.upstream_id == upstream_id
        }
    except (OSError, ValueError, RuntimeError, KeyError):
        return {}


def _normalize_intermediate_artifact(item: Any) -> dict[str, Any]:
    if isinstance(item, Mapping):
        return {
            "artifact_id": str(item.get("artifact_id", "")),
            "role": str(item.get("role", "INTERMEDIATE_MAIN")),
            "profile_id": str(item.get("profile_id") or ""),
            "sha256": str(item.get("sha256", "")),
            "size": int(item.get("size", 0)),
            "upstream_id": str(item.get("upstream_id") or ""),
            "upstream_revision": str(item.get("upstream_revision") or ""),
            "asset_hashes": dict(item.get("asset_hashes") or {}),
            "embedded_capabilities": list(item.get("embedded_capabilities") or ()),
            "stage_id": str(item.get("stage_id") or ""),
        }
    # IntermediateArtifactRecord or FirmwareArtifact
    role_raw = getattr(item, "role", "INTERMEDIATE_MAIN")
    role_str = role_raw.value if hasattr(role_raw, "value") else str(role_raw)
    upstream_id = str(getattr(item, "upstream_id", "") or "")
    upstream_rev = str(getattr(item, "upstream_revision", "") or "")
    if not upstream_id:
        up_revs = getattr(item, "upstream_revisions", None)
        if isinstance(up_revs, Mapping) and len(up_revs) == 1:
            upstream_id, upstream_rev = next(iter(up_revs.items()))
    return {
        "artifact_id": str(getattr(item, "artifact_id", "")),
        "role": role_str,
        "profile_id": str(getattr(item, "profile_id", "") or ""),
        "sha256": str(getattr(item, "sha256", "")),
        "size": int(getattr(item, "size", 0)),
        "upstream_id": upstream_id,
        "upstream_revision": upstream_rev,
        "asset_hashes": dict(getattr(item, "asset_hashes", {}) or {}),
        "embedded_capabilities": list(getattr(item, "embedded_capabilities", ()) or ()),
        "stage_id": str(getattr(item, "stage_id", "") or ""),
    }


def _normalize_embedded_capability(item: Any, repo_root: Path | None) -> list[dict[str, Any]]:
    """Normalize CapabilityResolution, CapabilitySpec, BaseIncludedRecord, dict, or str."""
    if isinstance(item, str):
        return [
            {
                "capability_id": item,
                "embedded_by": None,
                "embedded_in_artifact": None,
                "original_upstream_id": None,
                "original_revision": None,
                "embedded_upstream_id": None,
                "embedded_revision": None,
                "asset_hashes": {},
                "equivalence_evidence": [],
                "verification_status": "UNKNOWN",
            }
        ]

    if isinstance(item, Mapping):
        cap_id = str(item["capability_id"])
        orig_uid = item.get("original_upstream_id") or item.get("upstream_id")
        orig_rev = (
            item.get("original_revision")
            or item.get("upstream_revision")
            or item.get("commit")
        )
        asset_hashes = {str(k): str(v) for k, v in (item.get("asset_hashes") or {}).items()}
        if item.get("toolkit_sha256") and "toolkit_sha256" not in asset_hashes:
            asset_hashes["toolkit_sha256"] = str(item["toolkit_sha256"])
        if orig_uid and not asset_hashes:
            asset_hashes = _locked_assets_for_upstream(repo_root, str(orig_uid))
        vs_raw = item.get("verification_status", "UNKNOWN")
        vs_str = vs_raw.value if hasattr(vs_raw, "value") else str(vs_raw)
        return [
            {
                "capability_id": cap_id,
                "embedded_by": item.get("embedded_by")
                or item.get("embedded_by_provider")
                or item.get("provider_id"),
                "embedded_in_artifact": item.get("embedded_in_artifact"),
                "original_upstream_id": str(orig_uid) if orig_uid else None,
                "original_revision": str(orig_rev) if orig_rev else None,
                "embedded_upstream_id": item.get("embedded_upstream_id"),
                "embedded_revision": item.get("embedded_revision"),
                "asset_hashes": asset_hashes,
                "equivalence_evidence": [
                    str(e) for e in (item.get("equivalence_evidence") or ())
                ],
                "verification_status": vs_str,
            }
        ]

    # BaseIncludedRecord (has capability_ids tuple)
    if hasattr(item, "record_id") and hasattr(item, "capability_ids"):
        meta = dict(getattr(item, "metadata", {}) or {})
        orig_uid = meta.get("original_upstream_id") or meta.get("upstream_id")
        orig_rev = meta.get("original_revision") or getattr(item, "source_revision", None)
        asset_hashes = {str(k): str(v) for k, v in (meta.get("asset_hashes") or {}).items()}
        if orig_uid and not asset_hashes:
            asset_hashes = _locked_assets_for_upstream(repo_root, str(orig_uid))
        out: list[dict[str, Any]] = []
        for cap_id in getattr(item, "capability_ids", ()):
            out.append(
                {
                    "capability_id": str(cap_id),
                    "embedded_by": getattr(item, "owner_feature", None),
                    "embedded_in_artifact": getattr(item, "embedded_in_artifact_id", None),
                    "original_upstream_id": str(orig_uid) if orig_uid else None,
                    "original_revision": str(orig_rev) if orig_rev else None,
                    "embedded_upstream_id": getattr(item, "source_project", None),
                    "embedded_revision": getattr(item, "source_revision", None),
                    "asset_hashes": dict(asset_hashes),
                    "equivalence_evidence": [
                        str(e) for e in (meta.get("equivalence_evidence") or ())
                    ],
                    "verification_status": str(meta.get("verification_status", "VERIFIED")),
                }
            )
        return out

    # CapabilityResolution or CapabilitySpec
    cap_id = str(item.capability_id)
    orig_uid = getattr(item, "original_upstream_id", None) or getattr(item, "upstream_id", None)
    orig_rev = getattr(item, "original_revision", None) or getattr(
        item, "upstream_revision", None
    )
    asset_hashes = dict(getattr(item, "asset_hashes", {}) or {})
    if orig_uid and not asset_hashes:
        asset_hashes = _locked_assets_for_upstream(repo_root, str(orig_uid))
    vs_raw = getattr(item, "verification_status", "UNKNOWN")
    vs_str = vs_raw.value if hasattr(vs_raw, "value") else str(vs_raw)
    return [
        {
            "capability_id": cap_id,
            "embedded_by": getattr(item, "embedded_by_provider", None)
            or getattr(item, "provider_id", None),
            "embedded_in_artifact": getattr(item, "embedded_in_artifact", None),
            "original_upstream_id": str(orig_uid) if orig_uid else None,
            "original_revision": str(orig_rev) if orig_rev else None,
            "embedded_upstream_id": getattr(item, "embedded_upstream_id", None),
            "embedded_revision": getattr(item, "embedded_revision", None),
            "asset_hashes": asset_hashes,
            "equivalence_evidence": [
                str(e) for e in (getattr(item, "equivalence_evidence", ()) or ())
            ],
            "verification_status": vs_str,
        }
    ]


@dataclass
class ProvenanceGraph:
    """Complete lineage graph from Input Firmware & Upstreams through Plan & Writes to Final Binary."""

    nodes: list[ProvenanceNode] = field(default_factory=list)
    edges: list[ProvenanceEdge] = field(default_factory=list)
    write_index: list[dict[str, Any]] = field(default_factory=list)
    intermediate_artifacts: list[dict[str, Any]] = field(default_factory=list)
    embedded_capabilities: list[dict[str, Any]] = field(default_factory=list)
    _node_ids: dict[str, int] = field(default_factory=dict, repr=False, compare=False)
    _edge_keys: set[tuple[str, str, str]] = field(
        default_factory=set, repr=False, compare=False
    )

    def add_node(self, node: ProvenanceNode) -> None:
        if node.node_id not in self._node_ids:
            self._node_ids[node.node_id] = len(self.nodes)
            self.nodes.append(node)

    def upsert_upstream_node(
        self,
        upstream_id: str,
        *,
        source_project: str | None = None,
        source_revision: str | None = None,
        adapter_version: str | None = None,
        asset_hashes: Mapping[str, str] | None = None,
    ) -> str:
        uid = f"upstream:{upstream_id}"
        if uid not in self._node_ids:
            self.add_node(
                ProvenanceNode(
                    uid,
                    "upstream",
                    upstream_id,
                    {
                        "upstream_id": upstream_id,
                        "source_project": source_project or upstream_id,
                        "source_revision": source_revision,
                        "adapter_version": adapter_version,
                        "asset_hashes": dict(asset_hashes or {}),
                    },
                )
            )
            return uid
        idx = self._node_ids[uid]
        existing = self.nodes[idx]
        meta = dict(existing.metadata)
        if source_revision and not meta.get("source_revision"):
            meta["source_revision"] = source_revision
        if adapter_version and not meta.get("adapter_version"):
            meta["adapter_version"] = adapter_version
        merged_hashes = dict(meta.get("asset_hashes") or {})
        if asset_hashes:
            merged_hashes.update({str(k): str(v) for k, v in asset_hashes.items()})
        meta["asset_hashes"] = merged_hashes
        self.nodes[idx] = ProvenanceNode(uid, existing.kind, existing.label, meta)
        return uid

    def add_edge(self, src: str, dst: str, relation: str) -> None:
        key = (src, dst, relation)
        if key not in self._edge_keys:
            self._edge_keys.add(key)
            self.edges.append(ProvenanceEdge(src, dst, relation))

    @classmethod
    def build(
        cls,
        plan: BuildPlan,
        transaction: BuildTransaction | None = None,
        *,
        registry: UnifiedModificationRegistry | None = None,
        intermediate_artifacts: Sequence[Any] = (),
        embedded_capabilities: Sequence[Any] = (),
        firmware: FirmwareArtifact | None = None,
        applied_writes: Sequence[Write] | None = None,
        output_sha256: str | None = None,
        output_size: int | None = None,
        audit_report: AuditReport | None = None,
        validation_report: ValidationReport | None = None,
    ) -> ProvenanceGraph:
        g = cls()

        repo_root: Path | None = None
        if transaction is not None:
            repo_root = transaction.context.repo_root
            if firmware is None:
                firmware = transaction.context.firmware
            if applied_writes is None:
                applied_writes = transaction.applied_writes
            if output_sha256 is None or output_size is None:
                final_bytes = transaction.finalize_bytes()
                if output_sha256 is None:
                    output_sha256 = sha256_bytes(final_bytes)
                if output_size is None:
                    output_size = len(final_bytes)

        if firmware is None:
            raise ValueError("ProvenanceGraph.build requires `transaction` or `firmware`")
        writes_list = list(applied_writes or ())
        out_sha = output_sha256 or sha256_bytes(b"")
        out_size = output_size if output_size is not None else 0

        inp_id = f"artifact:{firmware.artifact_id}"
        prof_id = f"profile:{plan.profile_id}"
        plan_id = f"plan:{plan.plan_id}"
        out_id = f"output:{out_sha[:12]}"

        g.add_node(
            ProvenanceNode(
                inp_id,
                "input_firmware",
                firmware.filename,
                {
                    "sha256": firmware.sha256,
                    "size": firmware.size,
                    "profile_id": firmware.profile_id,
                    "role": firmware.role,
                },
            )
        )
        g.add_node(ProvenanceNode(prof_id, "profile", plan.profile_id))
        g.add_edge(inp_id, prof_id, "identified_as")

        # 1. Intermediate artifacts (e.g., stock_main.bi, fenestra_base_main)
        artifact_node_by_id: dict[str, str] = {firmware.artifact_id: inp_id}
        for raw_art in intermediate_artifacts:
            art = _normalize_intermediate_artifact(raw_art)
            aid = art["artifact_id"] or f"intermediate:{art['sha256'][:12]}"
            art_node_id = f"artifact:{aid}"
            artifact_node_by_id[aid] = art_node_id
            g.intermediate_artifacts.append(art)
            g.add_node(
                ProvenanceNode(
                    art_node_id,
                    "intermediate_artifact",
                    f"{art['role']} ({art['profile_id'] or aid})",
                    art,
                )
            )
            g.add_edge(inp_id, art_node_id, "transforms_into")
            g.add_edge(art_node_id, prof_id, "produces_baseline")
            if art["upstream_id"]:
                up_node = g.upsert_upstream_node(
                    art["upstream_id"],
                    source_revision=art["upstream_revision"] or None,
                    asset_hashes=art["asset_hashes"],
                )
                g.add_edge(up_node, art_node_id, "built_by")

        g.add_node(
            ProvenanceNode(
                plan_id,
                "plan",
                plan.plan_id,
                {"plan_sha256": plan.plan_sha256, "conflicts": len(plan.conflicts)},
            )
        )
        g.add_edge(prof_id, plan_id, "baseline_for")

        for fid in plan.feature_order:
            fn_id = f"feature:{fid}"
            g.add_node(ProvenanceNode(fn_id, "feature", fid))
            g.add_edge(prof_id, fn_id, "hosts")

        # 2. Collect ALL modifications from both plan.steps and registry (preserving superseded mods)
        step_by_mid = {s.modification.modification_id: s for s in plan.steps}
        all_mods: dict[str, Modification] = {
            s.modification.modification_id: s.modification for s in plan.steps
        }
        if registry is not None:
            for reg_mod in registry.all_modifications():
                all_mods.setdefault(reg_mod.modification_id, reg_mod)

        for mid in sorted(all_mods):
            m = all_mods[mid]
            step = step_by_mid.get(mid)
            disp = (
                step.disposition
                if step is not None
                else (
                    StepDisposition.SKIP_SUPERSEDED.value
                    if registry is not None and registry.is_superseded(mid)
                    else "REGISTERED"
                )
            )
            mn_id = f"mod:{mid}"
            fn_id = f"feature:{m.feature_id}"
            g.add_node(ProvenanceNode(fn_id, "feature", m.feature_id))
            g.add_node(
                ProvenanceNode(
                    mn_id,
                    "modification",
                    mid,
                    {
                        "feature_id": m.feature_id,
                        "operation": m.operation.kind.value,
                        "disposition": disp,
                        "source_type": m.source_type.value,
                        "source_project": m.provenance.source_project,
                        "upstream_id": m.provenance.upstream_id,
                        "source_revision": m.provenance.source_revision,
                        "adapter_version": m.provenance.adapter_version,
                        "asset_hashes": dict(m.provenance.asset_hashes),
                        "license": m.provenance.license,
                        "capability_ids": list(m.capability_ids),
                        "supersedes": list(m.supersedes),
                        "resolution_id": step.resolution_id if step is not None else None,
                    },
                )
            )
            g.add_edge(fn_id, mn_id, "declares")
            if step is not None:
                g.add_edge(mn_id, plan_id, "planned_in")
            if m.provenance.upstream_id:
                up_node = g.upsert_upstream_node(
                    m.provenance.upstream_id,
                    source_project=m.provenance.source_project,
                    source_revision=m.provenance.source_revision,
                    adapter_version=m.provenance.adapter_version,
                    asset_hashes=m.provenance.asset_hashes,
                )
                g.add_edge(up_node, mn_id, "originates")

        # Explicit `supersedes` edges (INTEGRATION_DERIVED -> superseded UPSTREAM_DERIVED)
        for mid in sorted(all_mods):
            m = all_mods[mid]
            mn_id = f"mod:{mid}"
            for orig_id in m.supersedes:
                orig_node_id = f"mod:{orig_id}"
                if orig_node_id not in g._node_ids:
                    g.add_node(
                        ProvenanceNode(
                            orig_node_id,
                            "modification",
                            orig_id,
                            {"disposition": StepDisposition.SKIP_SUPERSEDED.value},
                        )
                    )
                g.add_edge(mn_id, orig_node_id, "supersedes")

        # 3. Embedded capabilities (e.g., Fenestra r32 embedded NFP v0.5.1 -> nikon_firmware_patch@25fefa1e)
        ecap_items: list[Any] = list(embedded_capabilities)
        if registry is not None:
            for base_rec in registry.base_included_records():
                if base_rec.capability_ids:
                    ecap_items.append(base_rec)

        seen_ecaps: set[str] = set()
        for raw_ecap in ecap_items:
            for ecap in _normalize_embedded_capability(raw_ecap, repo_root):
                cap_id = ecap["capability_id"]
                if cap_id in seen_ecaps:
                    continue
                seen_ecaps.add(cap_id)
                g.embedded_capabilities.append(ecap)
                ec_node_id = f"ecap:{cap_id}"
                g.add_node(
                    ProvenanceNode(
                        ec_node_id,
                        "embedded_capability",
                        cap_id,
                        ecap,
                    )
                )
                emb_art = ecap.get("embedded_in_artifact")
                if emb_art and emb_art in artifact_node_by_id:
                    g.add_edge(artifact_node_by_id[emb_art], ec_node_id, "embeds_capability")
                else:
                    g.add_edge(prof_id, ec_node_id, "embeds_capability")

                orig_uid = ecap.get("original_upstream_id")
                if orig_uid:
                    up_node = g.upsert_upstream_node(
                        str(orig_uid),
                        source_revision=ecap.get("original_revision"),
                        asset_hashes=ecap.get("asset_hashes"),
                    )
                    g.add_edge(ec_node_id, up_node, "originates_from_upstream")

                # Link SKIP_EMBEDDED modifications to their embedded capability node
                for step in plan.steps:
                    if (
                        step.disposition == StepDisposition.SKIP_EMBEDDED.value
                        and cap_id in step.modification.capability_ids
                    ):
                        g.add_edge(
                            f"mod:{step.modification.modification_id}",
                            ec_node_id,
                            "satisfied_by_embedded",
                        )

        # 4. Output binary & Write index with transitive supersedes / upstream lineage
        g.add_node(
            ProvenanceNode(
                out_id,
                "output_binary",
                f"main ({out_size} B)",
                {"sha256": out_sha, "size": out_size},
            )
        )
        g.add_edge(plan_id, out_id, "executed_into")

        def _supersedes_chain(start_mid: str) -> list[dict[str, Any]]:
            chain: list[dict[str, Any]] = []
            visited: set[str] = {start_mid}
            start_mod = all_mods.get(start_mid)
            queue = list(start_mod.supersedes) if start_mod is not None else []
            while queue:
                cur_id = queue.pop(0)
                if cur_id in visited:
                    continue
                visited.add(cur_id)
                sm = all_mods.get(cur_id)
                if sm is not None:
                    chain.append(
                        {
                            "modification_id": sm.modification_id,
                            "feature_id": sm.feature_id,
                            "source_type": sm.source_type.value,
                            "source_project": sm.provenance.source_project,
                            "upstream_id": sm.provenance.upstream_id,
                            "source_revision": sm.provenance.source_revision,
                            "adapter_version": sm.provenance.adapter_version,
                            "asset_hashes": dict(sm.provenance.asset_hashes),
                        }
                    )
                    for nxt in sm.supersedes:
                        if nxt not in visited:
                            queue.append(nxt)
                else:
                    chain.append({"modification_id": cur_id, "source_type": None})
            return chain

        def _upstream_lineage(
            mod: Modification | None,
            superseded: list[dict[str, Any]],
        ) -> list[dict[str, Any]]:
            lineage: list[dict[str, Any]] = []
            seen_keys: set[tuple[str | None, str | None, str | None]] = set()
            candidates: list[dict[str, Any]] = []
            if mod is not None:
                candidates.append(
                    {
                        "modification_id": mod.modification_id,
                        "source_type": mod.source_type.value,
                        "source_project": mod.provenance.source_project,
                        "upstream_id": mod.provenance.upstream_id,
                        "source_revision": mod.provenance.source_revision,
                        "adapter_version": mod.provenance.adapter_version,
                        "asset_hashes": dict(mod.provenance.asset_hashes),
                    }
                )
            candidates.extend(superseded)
            for item in candidates:
                uid = item.get("upstream_id")
                rev = item.get("source_revision")
                proj = item.get("source_project")
                if not uid and not rev:
                    continue
                key = (uid, proj, rev)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                lineage.append(
                    {
                        "upstream_id": uid,
                        "source_project": proj,
                        "source_revision": rev,
                        "adapter_version": item.get("adapter_version"),
                        "asset_hashes": dict(item.get("asset_hashes") or {}),
                        "via_modification_id": item.get("modification_id"),
                    }
                )
            return lineage

        for idx, w in enumerate(writes_list):
            wn_id = f"write:{idx:04d}:{w.offset:#x}"
            prov = w.provenance
            mid = prov.modification_id if prov else None
            step = step_by_mid.get(mid) if mid else None
            mod = all_mods.get(mid) if mid else None
            superseded = _supersedes_chain(mid) if mid else []
            lineage = _upstream_lineage(mod, superseded)

            entry = {
                "write_id": wn_id,
                "offset": w.offset,
                "end": w.offset + len(w.new),
                "offset_hex": hex(w.offset),
                "end_hex": hex(w.offset + len(w.new)),
                "length": len(w.new),
                "owner": w.owner,
                "tag": w.tag,
                "feature_id": prov.feature_id if prov else w.owner,
                "modification_id": mid,
                "operation_id": prov.operation_id if prov else None,
                "source_type": mod.source_type.value if mod else None,
                "source_project": mod.provenance.source_project if mod else None,
                "upstream_id": mod.provenance.upstream_id if mod else None,
                "source_revision": (
                    mod.provenance.source_revision
                    if mod is not None
                    else (prov.source_revision if prov else None)
                ),
                "adapter_version": mod.provenance.adapter_version if mod else None,
                "asset_hashes": dict(mod.provenance.asset_hashes) if mod else {},
                "supersedes": list(mod.supersedes) if mod else [],
                "superseded_modifications": superseded,
                "upstream_lineage": lineage,
                "evidence_ids": list(prov.evidence_ids) if prov else [],
                "resolution_id": step.resolution_id if step else None,
                "preimage_sha256": sha256_bytes(w.old),
                "postimage_sha256": sha256_bytes(w.new),
            }
            g.write_index.append(entry)
            g.add_node(ProvenanceNode(wn_id, "write", w.tag, entry))
            if mid is not None:
                g.add_edge(f"mod:{mid}", wn_id, "emits")
            g.add_edge(wn_id, out_id, "mutates")

        if audit_report is not None:
            an_id = f"audit:{plan.plan_id}"
            g.add_node(
                ProvenanceNode(
                    an_id,
                    "audit",
                    "PASS" if audit_report.passed else "FAIL",
                    {"modified_bytes": audit_report.modified_bytes_count},
                )
            )
            g.add_edge(out_id, an_id, "audited_by")

        if validation_report is not None:
            vn_id = f"validation:{plan.plan_id}"
            g.add_node(
                ProvenanceNode(
                    vn_id,
                    "validation",
                    validation_report.overall_status.value,
                    {
                        "overall_status": validation_report.overall_status.value,
                        "passed": validation_report.passed,
                        "levels": validation_report.level_summary,
                    },
                )
            )
            g.add_edge(out_id, vn_id, "validated_by")

        return g

    def trace_offset(self, file_offset: int) -> list[dict[str, Any]]:
        """Trace a byte offset to its full provenance chain (writes -> mods -> superseded -> upstreams)."""
        return [
            entry
            for entry in self.write_index
            if entry["offset"] <= file_offset < entry["end"]
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-provenance/v2",
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "write_count": len(self.write_index),
            "intermediate_artifacts": list(self.intermediate_artifacts),
            "embedded_capabilities": list(self.embedded_capabilities),
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "writes": list(self.write_index),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
