"""BuildManifest (modfusion-build/v1) and ReleaseManager (Spec Section 12)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from .. import __version__ as FRAMEWORK_VERSION
from ..audit.engine import AuditReport
from ..core.context import BuildContext, BuildResult
from ..core.ids import sha256_bytes
from ..engine.transaction import BuildTransaction
from ..modification.manifest import FeatureManifest
from ..planner.build_plan import BuildPlan
from ..provenance.graph import ProvenanceGraph
from ..validation.models import ValidationReport
from .gates import GateEvaluation, ReleaseGateEvaluator


@dataclass(frozen=True)
class BuildManifest:
    """Official ModFusion Next Build Manifest (modfusion-build/v1, Spec 12.1)."""

    schema: str
    build_id: str | None
    timestamp: str
    framework_version: str
    status: str
    profile_id: str
    package_sha256: str | None
    base_main_sha256: str
    features: tuple[dict[str, Any], ...]
    plan_sha256: str
    modification_count: int
    conflict_count: int
    resolved_conflicts: int
    allocation_map_sha256: str
    output_main_sha256: str
    output_main_size: int
    output_package_sha256: str | None
    output_package_size: int
    validation: dict[str, str]
    gate: GateEvaluation
    limitations: tuple[str, ...] = ()
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "build": {
                "build_id": self.build_id,
                "timestamp": self.timestamp,
                "framework_version": self.framework_version,
                "status": self.status,
                "dry_run": self.dry_run,
            },
            "input": {
                "profile_id": self.profile_id,
                "package_sha256": self.package_sha256,
                "base_main_sha256": self.base_main_sha256,
            },
            "features": list(self.features),
            "plan": {
                "sha256": self.plan_sha256,
                "modification_count": self.modification_count,
                "conflict_count": self.conflict_count,
                "resolved_conflicts": self.resolved_conflicts,
            },
            "resources": {
                "allocation_map_sha256": self.allocation_map_sha256,
            },
            "output": {
                "main_sha256": self.output_main_sha256,
                "main_size": self.output_main_size,
                "package_sha256": self.output_package_sha256,
                "package_size": self.output_package_size,
            },
            "validation": dict(self.validation),
            "governance": self.gate.to_dict(),
            "limitations": list(self.limitations),
        }

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


@dataclass
class ReleaseManager:
    """Produces BuildManifest, ProvenanceGraph, and atomic committed build outputs."""

    gate_evaluator: ReleaseGateEvaluator = field(default_factory=ReleaseGateEvaluator)

    def create(
        self,
        *,
        context: BuildContext,
        transaction: BuildTransaction,
        plan: BuildPlan,
        audit_report: AuditReport,
        validation_report: ValidationReport,
        feature_manifests: dict[str, FeatureManifest],
        deterministic_timestamp: str | None = None,
    ) -> BuildResult:
        final_bytes = transaction.finalize_bytes()
        out_sha = sha256_bytes(final_bytes)
        bid = transaction.extract_build_id()
        bid_str = hex(bid) if bid is not None else None

        gate = self.gate_evaluator.evaluate(
            gate_profile=context.config.validation.profile,
            plan=plan,
            audit_report=audit_report,
            validation_report=validation_report,
            feature_manifests=feature_manifests,
        )

        provenance = ProvenanceGraph.build(
            firmware=context.firmware,
            plan=plan,
            applied_writes=transaction.applied_writes,
            output_sha256=out_sha,
            output_size=len(final_bytes),
            audit_report=audit_report,
            validation_report=validation_report,
        )

        feat_entries = []
        for fid in plan.feature_order:
            m = feature_manifests.get(fid)
            feat_entries.append(
                {
                    "id": fid,
                    "version": m.version if m else "0.0.0",
                    "revision": m.source.revision if m else "",
                    "repository": m.source.repository if m else "",
                    "license": m.source.license if m else "UNKNOWN",
                    "redistribution_status": (
                        m.source.redistribution_status.value if m else "UNKNOWN"
                    ),
                }
            )

        status = "VERIFIED" if (audit_report.passed and validation_report.passed) else "FAILED"
        if transaction.dry_run and status == "VERIFIED":
            status = "DRY_RUN_VERIFIED"

        pkg_bytes: bytes | None = None
        pkg_sha: str | None = None
        pkg_size = 0
        pkg_filename = f"Z_8_AIO_{context.config.release.firmware_version.replace('.', '')}.bin"
        if (
            not transaction.dry_run
            and context.config.firmware_input.is_file()
            and context.config.firmware_input.suffix.lower() == ".bin"
            and len(final_bytes) > 81_807_709
        ):
            from z8aio.envelope import repack

            pkg_bytes = repack(
                final_bytes,
                context.config.firmware_input.read_bytes(),
                version=context.config.release.firmware_version,
            )
            pkg_sha = sha256_bytes(pkg_bytes)
            pkg_size = len(pkg_bytes)

        ts = deterministic_timestamp or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        manifest = BuildManifest(
            schema="modfusion-build/v1",
            build_id=bid_str,
            timestamp=ts,
            framework_version=FRAMEWORK_VERSION,
            status=status,
            profile_id=context.profile.profile_id,
            package_sha256=context.profile.package_sha256,
            base_main_sha256=transaction.base_sha256,
            features=tuple(feat_entries),
            plan_sha256=plan.plan_sha256,
            modification_count=len(plan.steps),
            conflict_count=len(plan.conflicts),
            resolved_conflicts=len(plan.resolutions),
            allocation_map_sha256=plan.allocation_map_sha256,
            output_main_sha256=out_sha,
            output_main_size=len(final_bytes),
            output_package_sha256=pkg_sha,
            output_package_size=pkg_size,
            validation=validation_report.level_summary,
            gate=gate,
            limitations=context.profile.limitations,
            dry_run=transaction.dry_run,
        )

        out_dir: Path | None = None
        artifacts: dict[str, Path] = {}
        if not transaction.dry_run:
            out_dir = context.config.release.output
            if not out_dir.is_absolute():
                out_dir = context.repo_root / out_dir
            main_path = transaction.commit(out_dir, filename="main.main")
            artifacts["main"] = main_path
            if pkg_bytes is not None:
                pkg_path = out_dir / pkg_filename
                pkg_path.write_bytes(pkg_bytes)
                artifacts["package"] = pkg_path
            if context.config.release.include_report:
                m_yaml = out_dir / "build-manifest.yaml"
                m_yaml.write_text(manifest.to_yaml(), encoding="utf-8")
                artifacts["build_manifest_yaml"] = m_yaml

                m_json = out_dir / "build-manifest.json"
                m_json.write_text(manifest.to_json() + "\n", encoding="utf-8")
                artifacts["build_manifest_json"] = m_json

                p_json = out_dir / "build-plan.json"
                p_json.write_text(plan.to_json() + "\n", encoding="utf-8")
                artifacts["build_plan"] = p_json

                a_json = out_dir / "audit-report.json"
                a_json.write_text(audit_report.to_json() + "\n", encoding="utf-8")
                artifacts["audit_report"] = a_json

                v_json = out_dir / "validation-report.json"
                v_json.write_text(validation_report.to_json() + "\n", encoding="utf-8")
                artifacts["validation_report"] = v_json

                prov_json = out_dir / "provenance-graph.json"
                prov_json.write_text(provenance.to_json() + "\n", encoding="utf-8")
                artifacts["provenance_graph"] = prov_json

        return BuildResult(
            build_id=bid,
            profile_id=context.profile.profile_id,
            dry_run=transaction.dry_run,
            plan=plan,
            output_image=None if transaction.dry_run else final_bytes,
            output_dir=out_dir,
            applied_writes=list(transaction.applied_writes),
            skipped_writes=list(transaction.skipped_writes),
            idempotent_writes=list(transaction.idempotent_writes),
            audit_report=audit_report,
            validation_report=validation_report,
            provenance_graph=provenance,
            manifest=manifest,
            artifacts=artifacts,
        )
