"""BuildManifest (`modfusion-build/v2`) and blocking ReleaseManager (Master Prompt §3.17 & §3.19)."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from .. import __version__ as FRAMEWORK_VERSION
from ..audit.engine import AuditReport
from ..core.artifacts import (
    CompatibilityStatus,
    EvidenceStatus,
    ModificationSourceType,
)
from ..core.context import BuildContext, BuildResult
from ..core.ids import sha256_bytes, sha256_file
from ..engine.transaction import BuildTransaction
from ..modification.manifest import FeatureManifest
from ..modification.operations import FirmwareIdentityModification
from ..modification.registry import UnifiedModificationRegistry
from ..planner.build_plan import BuildPlan
from ..provenance.graph import ProvenanceGraph
from ..upstream.integrity import UpstreamIntegrityReport
from ..upstream.manager import UpstreamManager, toolchain_snapshot
from ..validation.models import ValidationReport
from .gates import GateEvaluation, ReleaseGateError, ReleaseGateEvaluator


def _resolve_git_commit(repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except OSError:
        pass
    return "unknown"


def _collect_upstreams_summary(
    context: BuildContext,
    upstream_report: UpstreamIntegrityReport | None,
) -> dict[str, Any]:
    lock_path = context.repo_root / "upstreams" / "upstreams.lock.yaml"
    upstreams_info: dict[str, Any] = {}
    assets_info: dict[str, Any] = {}

    lockfile_error: str | None = None
    if lock_path.is_file():
        try:
            mgr = UpstreamManager(context.repo_root)
            for up in mgr.list_upstreams():
                chk = (
                    upstream_report.upstream_results.get(up.id)
                    if upstream_report is not None
                    else None
                )
                upstreams_info[up.id] = {
                    "commit": up.commit,
                    "tag": up.tag,
                    "ref": up.ref,
                    "category": up.category,
                    "license": up.license,
                    "redistribution_status": up.redistribution_status.value,
                    "verified": chk.passed if chk is not None else None,
                }
            for asset in mgr.list_assets():
                chk = (
                    upstream_report.asset_results.get(asset.id)
                    if upstream_report is not None
                    else None
                )
                assets_info[asset.id] = {
                    "name": asset.name,
                    "upstream_id": asset.upstream_id,
                    "sha256": asset.sha256,
                    "size": asset.size,
                    "license": asset.license,
                    "redistribution_status": asset.redistribution_status.value,
                    "verified": chk.passed if chk is not None else None,
                }
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            lockfile_error = str(exc)

    if not upstreams_info and context.config.upstreams:
        for uid, sel in sorted(context.config.upstreams.items()):
            upstreams_info[uid] = sel.to_dict()

    summary: dict[str, Any] = {
        "repositories": upstreams_info,
        "assets": assets_info,
        "integrity_passed": upstream_report.passed if upstream_report is not None else None,
    }
    if lockfile_error is not None:
        summary["lockfile_error"] = lockfile_error
    return summary


def _collect_adapters_summary(
    plan: BuildPlan,
    explicit_adapters: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {str(k): v for k, v in (explicit_adapters or {}).items()}
    for step in plan.steps:
        prov = step.modification.provenance
        if prov.adapter_version:
            key = prov.upstream_id or prov.source_project
            out.setdefault(key, {"version": prov.adapter_version})
    return out


def _honest_build_status(
    audit_report: AuditReport,
    validation_report: ValidationReport,
    *,
    dry_run: bool,
) -> str:
    """Compute honest build status (NEVER 'VERIFIED' while V4/V5 are NOT_TESTED)."""
    if not audit_report.passed:
        base_status = EvidenceStatus.INVALID.value
    else:
        base_status = validation_report.overall_status.value
    if dry_run:
        return f"DRY_RUN_{base_status}"
    return base_status


@dataclass(frozen=True)
class BuildManifest:
    """Official ModFusion Next Build Manifest (`modfusion-build/v2`, Master Prompt §3.17)."""

    schema: str
    build_id: str | None
    timestamp: str
    framework_version: str
    modfusion_git_commit: str
    status: str
    profile_id: str
    firmware_filename: str
    firmware_sha256: str
    firmware_size: int
    package_sha256: str | None
    stock_main_sha256: str | None
    base_main_sha256: str
    environment: dict[str, Any]
    upstreams: dict[str, Any]
    adapters: dict[str, Any]
    artifact_graph: dict[str, Any]
    plan_id: str
    plan_sha256: str
    modification_count: int
    active_modification_count: int
    conflict_count: int
    resolved_conflicts: int
    allocation_map_sha256: str
    features: tuple[dict[str, Any], ...]
    capabilities: tuple[dict[str, Any], ...]
    embedded_capabilities: tuple[dict[str, Any], ...]
    modifications: tuple[dict[str, Any], ...]
    integrations: tuple[dict[str, Any], ...]
    superseded: tuple[dict[str, Any], ...]
    skipped: tuple[dict[str, Any], ...]
    conflicts: tuple[dict[str, Any], ...]
    resolutions: tuple[dict[str, Any], ...]
    resources: dict[str, Any]
    audit: dict[str, Any]
    validation: dict[str, str]
    validation_overall_status: str
    validation_results: tuple[dict[str, Any], ...]
    gate: GateEvaluation
    output_main_sha256: str
    output_main_size: int
    output_package_sha256: str | None
    output_package_size: int
    output_files: tuple[dict[str, Any], ...] = ()
    limitations: tuple[str, ...] = ()
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "build": {
                "build_id": self.build_id,
                "timestamp": self.timestamp,
                "framework_version": self.framework_version,
                "modfusion_git_commit": self.modfusion_git_commit,
                "status": self.status,
                "dry_run": self.dry_run,
                "environment": dict(self.environment),
            },
            "input": {
                "profile_id": self.profile_id,
                "firmware_filename": self.firmware_filename,
                "firmware_sha256": self.firmware_sha256,
                "firmware_size": self.firmware_size,
                "package_sha256": self.package_sha256,
                "stock_main_sha256": self.stock_main_sha256,
                "base_main_sha256": self.base_main_sha256,
            },
            "upstreams": dict(self.upstreams),
            "adapters": dict(self.adapters),
            "artifact_graph": dict(self.artifact_graph),
            "plan": {
                "plan_id": self.plan_id,
                "sha256": self.plan_sha256,
                "modification_count": self.modification_count,
                "active_modification_count": self.active_modification_count,
                "conflict_count": self.conflict_count,
                "resolved_conflicts": self.resolved_conflicts,
            },
            "features": list(self.features),
            "capabilities": list(self.capabilities),
            "embedded_capabilities": list(self.embedded_capabilities),
            "modifications": list(self.modifications),
            "integrations": list(self.integrations),
            "superseded": list(self.superseded),
            "skipped": list(self.skipped),
            "conflicts": {
                "detected": list(self.conflicts),
                "resolutions": list(self.resolutions),
            },
            "resources": {
                "allocation_map_sha256": self.allocation_map_sha256,
                **dict(self.resources),
            },
            "audit": dict(self.audit),
            "validation": {
                "overall_status": self.validation_overall_status,
                "levels": dict(self.validation),
                "results": list(self.validation_results),
            },
            "governance": self.gate.to_dict(),
            "output": {
                "build_id": self.build_id,
                "main_sha256": self.output_main_sha256,
                "main_size": self.output_main_size,
                "package_sha256": self.output_package_sha256,
                "package_size": self.output_package_size,
                "files": list(self.output_files),
            },
            "limitations": list(self.limitations),
        }

    def to_yaml(self) -> str:
        return yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


@dataclass
class ReleaseManager:
    """Enforces blocking release gates, repacks via EnvelopeProvider, commits atomically, and verifies on-disk SHA-256s."""

    gate_evaluator: ReleaseGateEvaluator | None = field(default=None)

    def _resolve_evaluator(self, repo_root: Path) -> ReleaseGateEvaluator:
        if self.gate_evaluator is not None:
            return self.gate_evaluator
        policy_path = Path(repo_root) / "policies" / "release-gates.yaml"
        return ReleaseGateEvaluator.from_yaml_file(policy_path)

    def create(
        self,
        *,
        context: BuildContext,
        transaction: BuildTransaction,
        plan: BuildPlan,
        audit_report: AuditReport,
        validation_report: ValidationReport,
        feature_manifests: Mapping[str, FeatureManifest],
        compatibility_status: CompatibilityStatus | Any | str | None = None,
        upstream_report: UpstreamIntegrityReport | None = None,
        registry: UnifiedModificationRegistry | None = None,
        intermediate_artifacts: Sequence[Any] = (),
        embedded_capabilities: Sequence[Any] = (),
        capabilities_summary: Sequence[dict[str, Any]] = (),
        adapters_summary: Mapping[str, Any] | None = None,
        artifact_graph_summary: Mapping[str, Any] | None = None,
        environment_snapshot: Mapping[str, Any] | None = None,
        deterministic_timestamp: str | None = None,
    ) -> BuildResult:
        evaluator = self._resolve_evaluator(context.repo_root)

        # 1. Evaluate release gates FIRST — block BEFORE any file is written to disk!
        try:
            gate = evaluator.evaluate(
                gate_profile=context.config.validation.profile,
                plan=plan,
                audit_report=audit_report,
                validation_report=validation_report,
                feature_manifests=feature_manifests,
                compatibility_status=compatibility_status,
                allow_unverified_release=context.config.output.allow_unverified_release,
            )
        except Exception:
            transaction.discard()
            raise

        if not gate.release_allowed:
            transaction.discard()
            raise ReleaseGateError(
                "; ".join(gate.blocking_reasons)
                or f"release gate blocked output under profile {context.config.validation.profile!r}"
            )

        # 2. Finalize bytes, Build ID, and ProvenanceGraph
        final_bytes = transaction.finalize_bytes()
        out_sha = sha256_bytes(final_bytes)
        bid = transaction.extract_build_id()
        bid_str = hex(bid) if bid is not None else None

        provenance = ProvenanceGraph.build(
            plan,
            transaction,
            registry=registry,
            intermediate_artifacts=intermediate_artifacts,
            embedded_capabilities=embedded_capabilities,
            audit_report=audit_report,
            validation_report=validation_report,
        )

        # 3. Optional container repack via EnvelopeProvider (ZERO z8aio imports or Z8 hardcoding!)
        layout = context.knowledge.identity_layout()
        fw_version = context.config.output.firmware_version
        for step in plan.active_steps():
            if isinstance(step.modification.operation, FirmwareIdentityModification):
                fw_version = step.modification.operation.firmware_version
        pkg_prefix = str(layout.get("package_prefix") or "MODFUSION_")
        pkg_filename = f"{pkg_prefix}{fw_version.replace('.', '')}.bin"
        min_stock_main_size = layout.get("stock_main_size")
        meets_size_for_repack = (
            min_stock_main_size is None or len(final_bytes) >= int(min_stock_main_size)
        )

        pkg_bytes: bytes | None = None
        pkg_sha: str | None = None
        pkg_size = 0
        if (
            not transaction.dry_run
            and context.config.firmware_input.is_file()
            and context.config.firmware_input.suffix.lower() == ".bin"
            and meets_size_for_repack
        ):
            from adapters.providers.envelope import EnvelopeProvider

            env_provider = EnvelopeProvider(context.repo_root)
            pkg_bytes = env_provider.repack(
                final_bytes,
                context.config.firmware_input.read_bytes(),
                version=fw_version,
            )
            pkg_sha = sha256_bytes(pkg_bytes)
            pkg_size = len(pkg_bytes)

        # 4. Assemble BuildManifest (`modfusion-build/v2`) with all Master Prompt §3.17 fields
        feat_entries: list[dict[str, Any]] = []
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

        active_steps = plan.active_steps()
        mod_entries = [
            {
                "modification_id": s.modification.modification_id,
                "feature_id": s.modification.feature_id,
                "source_type": s.modification.source_type.value,
                "operation_kind": s.modification.operation.kind.value,
                "tag": s.modification.tag,
                "upstream_id": s.modification.provenance.upstream_id,
                "source_revision": s.modification.provenance.source_revision,
            }
            for s in active_steps
        ]
        integ_entries = [
            {
                "modification_id": s.modification.modification_id,
                "feature_id": s.modification.feature_id,
                "operation_kind": s.modification.operation.kind.value,
                "supersedes": list(s.modification.supersedes),
                "tag": s.modification.tag,
            }
            for s in active_steps
            if s.modification.source_type == ModificationSourceType.INTEGRATION_DERIVED
        ]
        superseded_entries = [
            {
                "modification_id": s.modification.modification_id,
                "feature_id": s.modification.feature_id,
                "superseded_by": list(s.superseded_by),
                "reason": s.disposition_reason,
            }
            for s in plan.superseded_steps()
        ]
        skipped_entries = [
            {
                "modification_id": s.modification.modification_id,
                "feature_id": s.modification.feature_id,
                "disposition": s.disposition,
                "reason": s.disposition_reason,
            }
            for s in plan.skipped_steps()
        ]

        status = _honest_build_status(
            audit_report, validation_report, dry_run=transaction.dry_run
        )
        ts = deterministic_timestamp or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        env_info = (
            dict(environment_snapshot)
            if environment_snapshot is not None
            else toolchain_snapshot(context.repo_root)
        )
        upstreams_info = _collect_upstreams_summary(context, upstream_report)
        adapters_info = _collect_adapters_summary(plan, adapters_summary)
        art_graph_info = (
            dict(artifact_graph_summary)
            if artifact_graph_summary is not None
            else {
                "input_artifact_id": context.firmware.artifact_id,
                "intermediate_artifacts": list(provenance.intermediate_artifacts),
            }
        )

        # Pre-serialize companion reports so output_files lists exact SHA-256s & sizes
        companion_files: dict[str, bytes] = {}
        if pkg_bytes is not None:
            companion_files[pkg_filename] = pkg_bytes
        if not transaction.dry_run and context.config.output.include_report:
            companion_files["build-plan.json"] = (plan.to_json() + "\n").encode("utf-8")
            companion_files["audit-report.json"] = (audit_report.to_json() + "\n").encode("utf-8")
            companion_files["validation-report.json"] = (
                validation_report.to_json() + "\n"
            ).encode("utf-8")
            companion_files["provenance-graph.json"] = (provenance.to_json() + "\n").encode(
                "utf-8"
            )

        output_files_list: list[dict[str, Any]] = [
            {"filename": "main.main", "size": len(final_bytes), "sha256": out_sha}
        ]
        for rel_name, content in sorted(companion_files.items()):
            output_files_list.append(
                {
                    "filename": rel_name,
                    "size": len(content),
                    "sha256": sha256_bytes(content),
                }
            )

        manifest = BuildManifest(
            schema="modfusion-build/v2",
            build_id=bid_str,
            timestamp=ts,
            framework_version=FRAMEWORK_VERSION,
            modfusion_git_commit=_resolve_git_commit(context.repo_root),
            status=status,
            profile_id=context.profile.profile_id,
            firmware_filename=context.firmware.filename,
            firmware_sha256=context.firmware.sha256,
            firmware_size=context.firmware.size,
            package_sha256=context.profile.package_sha256,
            stock_main_sha256=context.profile.stock_main_sha256,
            base_main_sha256=transaction.base_sha256,
            environment=env_info,
            upstreams=upstreams_info,
            adapters=adapters_info,
            artifact_graph=art_graph_info,
            plan_id=plan.plan_id,
            plan_sha256=plan.plan_sha256,
            modification_count=len(plan.steps),
            active_modification_count=len(active_steps),
            conflict_count=len(plan.conflicts),
            resolved_conflicts=len(plan.resolutions),
            allocation_map_sha256=plan.allocation_map_sha256,
            features=tuple(feat_entries),
            capabilities=tuple(dict(c) for c in capabilities_summary),
            embedded_capabilities=tuple(provenance.embedded_capabilities),
            modifications=tuple(mod_entries),
            integrations=tuple(integ_entries),
            superseded=tuple(superseded_entries),
            skipped=tuple(skipped_entries),
            conflicts=tuple(c.to_dict() for c in plan.conflicts),
            resolutions=tuple(r.to_dict() for r in plan.resolutions),
            resources={
                "allocations": [a.to_dict() for a in plan.allocations],
                "hook_entries": [h.to_dict() for h in plan.hook_entries],
                "id_allocations": [i.to_dict() for i in plan.id_allocations],
            },
            audit={
                "passed": audit_report.passed,
                "modified_bytes_count": audit_report.modified_bytes_count,
                "declared_writes_count": audit_report.declared_writes_count,
                "findings": [f.to_dict() for f in audit_report.findings],
            },
            validation=validation_report.level_summary,
            validation_overall_status=validation_report.overall_status.value,
            validation_results=tuple(r.to_dict() for r in validation_report.results),
            gate=gate,
            output_main_sha256=out_sha,
            output_main_size=len(final_bytes),
            output_package_sha256=pkg_sha,
            output_package_size=pkg_size,
            output_files=tuple(output_files_list),
            limitations=context.profile.limitations,
            dry_run=transaction.dry_run,
        )

        # 5. Atomic commit of ALL outputs + post-commit on-disk SHA-256 verification
        out_dir: Path | None = None
        artifacts: dict[str, Path] = {}
        if not transaction.dry_run:
            out_dir = context.config.output.directory
            if not out_dir.is_absolute():
                out_dir = context.repo_root / out_dir

            extra_files = dict(companion_files)
            if context.config.output.include_report:
                extra_files["build-manifest.yaml"] = manifest.to_yaml().encode("utf-8")
                extra_files["build-manifest.json"] = (manifest.to_json() + "\n").encode("utf-8")

            expected_digests: dict[str, str] = {"main.main": out_sha}
            for rel_name, content in extra_files.items():
                expected_digests[rel_name] = sha256_bytes(content)

            committed = transaction.commit(out_dir, extra_files=extra_files, filename="main.main")

            # Verify every committed file on disk matches expected SHA-256 & manifest!
            for rel_name, expected_sha in expected_digests.items():
                disk_path = committed.get(rel_name)
                if disk_path is None or not disk_path.is_file():
                    raise ReleaseGateError(
                        f"committed output file missing on disk after commit: {rel_name!r}"
                    )
                actual_sha = sha256_file(disk_path)
                if actual_sha != expected_sha:
                    raise ReleaseGateError(
                        f"on-disk SHA-256 mismatch for {rel_name!r}: "
                        f"expected {expected_sha}, got {actual_sha}"
                    )

            artifacts["main"] = committed["main.main"]
            if pkg_filename in committed:
                artifacts["package"] = committed[pkg_filename]
            key_map = {
                "build-manifest.yaml": "build_manifest_yaml",
                "build-manifest.json": "build_manifest_json",
                "build-plan.json": "build_plan",
                "audit-report.json": "audit_report",
                "validation-report.json": "validation_report",
                "provenance-graph.json": "provenance_graph",
            }
            for fname, art_key in key_map.items():
                if fname in committed:
                    artifacts[art_key] = committed[fname]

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
