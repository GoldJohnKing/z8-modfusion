"""End-to-end ProvenanceGraph tracing every modified byte back to its feature & evidence."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..audit.engine import AuditReport
from ..core.artifacts import FirmwareArtifact
from ..core.ids import sha256_bytes
from ..engine.writeset import Write
from ..planner.build_plan import BuildPlan
from ..validation.models import ValidationReport


@dataclass(frozen=True)
class ProvenanceNode:
    node_id: str
    kind: str  # input_firmware | profile | feature | modification | plan | write | output_binary | validation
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


@dataclass
class ProvenanceGraph:
    """Complete lineage graph from Input Firmware through Plan & Writes to Final Binary."""

    nodes: list[ProvenanceNode] = field(default_factory=list)
    edges: list[ProvenanceEdge] = field(default_factory=list)
    write_index: list[dict[str, Any]] = field(default_factory=list)

    def add_node(self, node: ProvenanceNode) -> None:
        if not any(n.node_id == node.node_id for n in self.nodes):
            self.nodes.append(node)

    def add_edge(self, src: str, dst: str, relation: str) -> None:
        self.edges.append(ProvenanceEdge(src, dst, relation))

    @classmethod
    def build(
        cls,
        *,
        firmware: FirmwareArtifact,
        plan: BuildPlan,
        applied_writes: list[Write],
        output_sha256: str,
        output_size: int,
        audit_report: AuditReport | None = None,
        validation_report: ValidationReport | None = None,
    ) -> ProvenanceGraph:
        g = cls()
        inp_id = f"artifact:{firmware.artifact_id}"
        prof_id = f"profile:{plan.profile_id}"
        plan_id = f"plan:{plan.plan_id}"
        out_id = f"output:{output_sha256[:12]}"

        g.add_node(
            ProvenanceNode(
                inp_id,
                "input_firmware",
                firmware.filename,
                {"sha256": firmware.sha256, "size": firmware.size},
            )
        )
        g.add_node(ProvenanceNode(prof_id, "profile", plan.profile_id))
        g.add_edge(inp_id, prof_id, "identified_as")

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

        mod_map = {s.modification.modification_id: s for s in plan.steps}
        for step in plan.steps:
            m = step.modification
            mn_id = f"mod:{m.modification_id}"
            g.add_node(
                ProvenanceNode(
                    mn_id,
                    "modification",
                    m.modification_id,
                    {
                        "feature_id": m.feature_id,
                        "operation": m.operation.kind.value,
                        "disposition": step.disposition,
                        "source_project": m.provenance.source_project,
                        "source_revision": m.provenance.source_revision,
                        "resolution_id": step.resolution_id,
                    },
                )
            )
            g.add_edge(f"feature:{m.feature_id}", mn_id, "declares")
            g.add_edge(mn_id, plan_id, "planned_in")

        g.add_node(
            ProvenanceNode(
                out_id,
                "output_binary",
                f"main ({output_size} B)",
                {"sha256": output_sha256, "size": output_size},
            )
        )
        g.add_edge(plan_id, out_id, "executed_into")

        for idx, w in enumerate(applied_writes):
            wn_id = f"write:{idx:04d}:{w.offset:#x}"
            prov = w.provenance
            step = mod_map.get(prov.modification_id) if prov else None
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
                "modification_id": prov.modification_id if prov else None,
                "operation_id": prov.operation_id if prov else None,
                "source_revision": prov.source_revision if prov else None,
                "evidence_ids": list(prov.evidence_ids) if prov else [],
                "resolution_id": step.resolution_id if step else None,
                "preimage_sha256": sha256_bytes(w.old),
                "postimage_sha256": sha256_bytes(w.new),
            }
            g.write_index.append(entry)
            g.add_node(ProvenanceNode(wn_id, "write", w.tag, entry))
            if prov is not None:
                g.add_edge(f"mod:{prov.modification_id}", wn_id, "emits")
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
                    "PASS" if validation_report.passed else "FAIL",
                    {"levels": validation_report.level_summary},
                )
            )
            g.add_edge(out_id, vn_id, "validated_by")

        return g

    def trace_offset(self, file_offset: int) -> list[dict[str, Any]]:
        """Trace a single byte file offset to all Writes/Features/Modifications that touched it."""
        return [
            entry
            for entry in self.write_index
            if entry["offset"] <= file_offset < entry["end"]
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-provenance/v1",
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "write_count": len(self.write_index),
            "nodes": [n.to_dict() for n in self.nodes],
            "edges": [e.to_dict() for e in self.edges],
            "writes": list(self.write_index),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
