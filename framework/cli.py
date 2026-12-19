"""ModFusion Next Unified CLI implementing all Master Prompt §6.2 commands."""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml

from adapters.registry import list_all_feature_catalog, load_default_providers

from .artifact.graph import ArtifactTransformationGraph
from .artifact.resolver import BuildGraphResolver
from .compatibility.matrix import CompatibilityMatrix
from .compatibility.resolver import CompatibilityResolver
from .config import load_build_config
from .core.artifacts import CompatibilityStatus
from .core.ids import compute_build_id, sha256_file
from .dependency.source_graph import SourceDependencyGraph
from .knowledge.profile import (
    ProfileIdentificationError,
    ProfileRegistry,
    identify_firmware,
)
from .knowledge.structures import KnowledgeBase
from .orchestrator import (
    _select_graph_stages,
    build_firmware,
    default_repo_root,
    plan_firmware,
)
from .upstream.manager import UpstreamManager


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _resolve_config_path(raw: str | None, repo_root: Path) -> Path:
    if raw is None:
        return (repo_root / "modfusion.yaml").resolve()
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    if p.is_file():
        return p.resolve()
    cand = (repo_root / p).resolve()
    return cand if cand.is_file() else p.resolve()


def _verify_on_disk_manifest_files(result_dir: Path) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    """Re-verify build-manifest.json and every listed output file's on-disk size and SHA-256."""
    errors: list[str] = []
    checks: list[dict[str, Any]] = []
    manifest_path = result_dir / "build-manifest.json"
    if not manifest_path.is_file():
        return {}, [f"build-manifest.json not found in {result_dir}"], checks

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [f"invalid build-manifest.json: {exc}"], checks

    output_sec = manifest.get("output") or {}
    files = output_sec.get("files") or []
    if not isinstance(files, list) or not files:
        errors.append("build-manifest.json output.files is empty")
    else:
        for entry in files:
            fname = str(entry.get("filename", ""))
            exp_sha = str(entry.get("sha256", "")).lower()
            exp_size = int(entry.get("size", -1))
            fpath = result_dir / fname
            if not fpath.is_file():
                errors.append(f"listed output file missing: {fname}")
                checks.append({"filename": fname, "exists": False, "passed": False})
                continue
            actual_size = fpath.stat().st_size
            actual_sha = sha256_file(fpath).lower()
            ok = actual_size == exp_size and actual_sha == exp_sha
            if not ok:
                errors.append(
                    f"integrity mismatch for {fname}: size={actual_size} (want {exp_size}), "
                    f"sha256={actual_sha[:16]}... (want {exp_sha[:16]}...)"
                )
            checks.append(
                {
                    "filename": fname,
                    "exists": True,
                    "size": actual_size,
                    "expected_size": exp_size,
                    "sha256": actual_sha,
                    "expected_sha256": exp_sha,
                    "passed": ok,
                }
            )

    # Cross-check main.main SHA-256 and Build ID self-consistency when present on disk
    main_path = result_dir / "main.main"
    exp_main_sha = str(output_sec.get("main_sha256", "")).lower()
    if main_path.is_file() and exp_main_sha:
        actual_main_sha = sha256_file(main_path).lower()
        if actual_main_sha != exp_main_sha:
            errors.append(
                f"main.main SHA-256 mismatch: {actual_main_sha} != manifest {exp_main_sha}"
            )
        exp_bid_str = output_sec.get("build_id") or (manifest.get("build") or {}).get("build_id")
        if isinstance(exp_bid_str, str) and exp_bid_str.startswith("0x"):
            main_bytes = main_path.read_bytes()
            if len(main_bytes) >= 0x9E064:
                stored_bid = struct.unpack_from("<I", main_bytes, 0x9E060)[0]
                computed_bid = compute_build_id(main_bytes, build_id_offset=0x9E060)
                exp_bid = int(exp_bid_str, 16)
                if stored_bid != exp_bid or computed_bid != exp_bid:
                    errors.append(
                        f"main.main Build ID mismatch: stored={stored_bid:#x}, "
                        f"computed={computed_bid:#x}, manifest={exp_bid:#x}"
                    )

    return manifest, errors, checks


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------


def _cmd_inspect_firmware(args: argparse.Namespace, repo_root: Path) -> int:
    artifact, matches = identify_firmware(Path(args.path), repo_root / "firmware")
    matched_profiles: list[dict[str, Any]] = []
    for prof, role in matches:
        kb = KnowledgeBase.load_for_profile(prof)
        matched_profiles.append(
            {
                "profile_id": prof.profile_id,
                "role": role,
                "device": prof.device,
                "capabilities": sorted(prof.capabilities),
                "knowledge_base": kb.summary(),
            }
        )
    payload = {
        "artifact": artifact.to_dict(),
        "matches": matched_profiles,
    }
    _print_json(payload)
    return 0 if matches else 2


def _cmd_firmware_inspect(args: argparse.Namespace, repo_root: Path) -> int:
    reg = ProfileRegistry(repo_root / "firmware")
    if args.profile_id == "list":
        _print_json([p.to_dict() for p in reg.list_profiles()])
        return 0
    prof = reg.get(args.profile_id)
    kb = KnowledgeBase.load_for_profile(prof)
    payload = {
        "profile": prof.to_dict(),
        "knowledge_base": kb.summary(),
        "symbols": [s.symbol_id for s in kb.symbols.find_for_profile(prof.profile_id)],
        "structures": sorted(kb.structures),
        "regions": {
            rid: {
                "space": r.address_space,
                "start": hex(r.start),
                "end": hex(r.end),
                "state": r.state,
            }
            for rid, r in sorted(kb.regions.items())
        },
    }
    _print_json(payload)
    return 0


def _cmd_upstream_list(_args: argparse.Namespace, repo_root: Path) -> int:
    mgr = UpstreamManager(repo_root)
    payload = {
        "upstreams": [u.to_dict() for u in mgr.list_upstreams()],
        "assets": [a.to_dict() for a in mgr.list_assets()],
    }
    _print_json(payload)
    return 0


def _cmd_upstream_versions(_args: argparse.Namespace, repo_root: Path) -> int:
    mgr = UpstreamManager(repo_root)
    payload = {
        "baseline": dict(mgr.baseline),
        "versions": {
            u.id: {
                "commit": u.commit,
                "tag": u.tag,
                "ref": u.ref,
                "category": u.category,
                "license": u.license,
                "redistribution_status": u.redistribution_status.value,
            }
            for u in mgr.list_upstreams()
        },
    }
    _print_json(payload)
    return 0


def _cmd_upstream_verify(args: argparse.Namespace, repo_root: Path) -> int:
    mgr = UpstreamManager(repo_root)
    report = mgr.verify_all(allow_missing_host_only=not bool(args.strict_host_assets))
    _print_json(report.to_dict())
    return 0 if report.passed else 1


def _cmd_compatibility(args: argparse.Namespace, repo_root: Path) -> int:
    policy_path = repo_root / "policies" / "compatibility.yaml"
    matrix = CompatibilityMatrix.from_yaml(policy_path)
    target = getattr(args, "target", None)

    if target == "check":
        cfg_path = _resolve_config_path(args.config, repo_root)
        cfg = load_build_config(cfg_path, repo_root=repo_root)
        prof_reg = ProfileRegistry(repo_root / "firmware")
        resolver = CompatibilityResolver(matrix, profiles=prof_reg)
        fw_prof = None
        if cfg.profile != "auto":
            try:
                fw_prof = prof_reg.get(cfg.profile)
            except ProfileIdentificationError:
                fw_prof = None
        assessment = resolver.evaluate_config(cfg, firmware_profile=fw_prof)
        _print_json(assessment.to_dict())
        ok = assessment.status in (
            CompatibilityStatus.VERIFIED,
            CompatibilityStatus.PARTIALLY_VERIFIED,
        )
        return 0 if ok else 1

    combos = (
        matrix.list_combinations()
        if target in (None, "all")
        else matrix.query_by_feature(str(target))
    )
    _print_json([c.to_dict() for c in combos])
    return 0


def _cmd_graph(args: argparse.Namespace, repo_root: Path) -> int:
    source_graph = SourceDependencyGraph.from_repo(repo_root)
    cfg_path = _resolve_config_path(args.config, repo_root)
    cfg = load_build_config(cfg_path, repo_root=repo_root)
    providers = load_default_providers(repo_root)
    art_graph = ArtifactTransformationGraph(providers.stage_contracts())

    avail: dict[str, Any] = {
        "stock_package": {
            "profile_id": cfg.profile,
            "state": "pristine_stock_only",
        }
    }
    requested = _select_graph_stages(art_graph, cfg.enabled_feature_ids(), avail)
    resolved = BuildGraphResolver(art_graph).resolve(requested, avail)

    _print_json(
        {
            "source_dependency_graph": source_graph.to_dict(),
            "artifact_transformation_graph": resolved.to_dict(),
        }
    )
    return 0


def _cmd_capabilities_list(args: argparse.Namespace, repo_root: Path) -> int:
    policy_path = repo_root / "policies" / "compatibility.yaml"
    matrix = CompatibilityMatrix.from_yaml(policy_path)
    cap_reg = matrix.build_capability_registry()
    payload: dict[str, Any] = {
        "capabilities": [c.to_dict() for c in cap_reg.all_capabilities()],
    }
    cfg_path = _resolve_config_path(args.config, repo_root)
    if cfg_path.is_file():
        cfg = load_build_config(cfg_path, repo_root=repo_root)
        prof_reg = ProfileRegistry(repo_root / "firmware")
        resolver = CompatibilityResolver(matrix, capability_registry=cap_reg, profiles=prof_reg)
        assessment = resolver.evaluate_config(cfg)
        payload["resolutions"] = {
            cid: res.to_dict() for cid, res in sorted(assessment.capability_resolutions.items())
        }
    _print_json(payload)
    return 0


def _cmd_feature_list(_args: argparse.Namespace, repo_root: Path) -> int:
    _print_json(list_all_feature_catalog(repo_root))
    return 0


def _cmd_plan(args: argparse.Namespace, repo_root: Path, *, forced_view: str | None = None) -> int:
    cfg_path = _resolve_config_path(args.config, repo_root)
    cfg = load_build_config(cfg_path, repo_root=repo_root)
    _ctx, plan, _manifests = plan_firmware(cfg)
    sub = forced_view if forced_view is not None else getattr(args, "plan_view", None)
    if sub == "conflicts":
        _print_json(
            {
                "plan_id": plan.plan_id,
                "conflict_count": len(plan.conflicts),
                "conflicts": [c.to_dict() for c in plan.conflicts],
                "resolutions": [r.to_dict() for r in plan.resolutions],
            }
        )
    elif sub == "resources":
        _print_json(
            {
                "plan_id": plan.plan_id,
                "allocation_map_sha256": plan.allocation_map_sha256,
                "allocations": [a.to_dict() for a in plan.allocations],
                "hook_entries": [h.to_dict() for h in plan.hook_entries],
                "id_allocations": [i.to_dict() for i in plan.id_allocations],
            }
        )
    else:
        _print_json(plan.to_dict())
    return 0


def _cmd_build(args: argparse.Namespace, repo_root: Path) -> int:
    cfg_path = _resolve_config_path(args.config, repo_root)
    cfg = load_build_config(cfg_path, dry_run=bool(args.dry_run), repo_root=repo_root)
    if bool(getattr(args, "run_qemu", False)):
        cfg = replace(
            cfg,
            validation=replace(cfg.validation, run_qemu_smoke=True, emulator=True),
        )
    res = build_firmware(cfg)
    _print_json(res.manifest.to_dict() if res.manifest else {"plan_id": res.plan.plan_id})
    return 0


def _cmd_audit(args: argparse.Namespace, repo_root: Path) -> int:
    del repo_root
    build_dir = Path(args.result_dir).resolve()
    report_path = build_dir / "audit-report.json"
    if not report_path.is_file():
        print(f"error: audit report not found at {report_path}", file=sys.stderr)
        return 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    _manifest, integrity_errors, file_checks = _verify_on_disk_manifest_files(build_dir)
    passed = bool(data.get("passed")) and len(integrity_errors) == 0
    payload = {
        **data,
        "on_disk_integrity_passed": len(integrity_errors) == 0,
        "on_disk_integrity_errors": integrity_errors,
        "file_checks": file_checks,
        "overall_passed": passed,
    }
    _print_json(payload)
    return 0 if passed else 1


def _cmd_validate(args: argparse.Namespace, repo_root: Path) -> int:
    build_dir = Path(args.result_dir).resolve()
    report_path = build_dir / "validation-report.json"
    if not report_path.is_file():
        print(f"error: validation report not found at {report_path}", file=sys.stderr)
        return 1

    val_data = json.loads(report_path.read_text(encoding="utf-8"))
    manifest, integrity_errors, file_checks = _verify_on_disk_manifest_files(build_dir)

    gate_errors: list[str] = []
    requested_profile = args.profile
    gates_path = repo_root / "policies" / "release-gates.yaml"
    if gates_path.is_file():
        policy = yaml.safe_load(gates_path.read_text(encoding="utf-8")) or {}
        prof_cfg = (policy.get("profiles") or {}).get(requested_profile)
        if not isinstance(prof_cfg, dict):
            gate_errors.append(f"unknown release gate profile: {requested_profile!r}")
        else:
            levels = val_data.get("levels") or val_data.get("level_summary") or {}
            req_levels = [str(x).lower() for x in (prof_cfg.get("required_validation_levels") or ())]
            allow_nt = {str(x).lower() for x in (prof_cfg.get("allow_not_tested_levels") or ())}
            for lvl in ("v0", "v1", "v2", "v3", "v4", "v5"):
                st = str(levels.get(lvl, "NOT_TESTED"))
                if lvl in req_levels and st != "VERIFIED":
                    gate_errors.append(f"required level {lvl.upper()} is {st} (expected VERIFIED)")
                elif st in ("INVALID", "UNSUPPORTED", "UNKNOWN", "INFERRED", "BLOCKED"):
                    gate_errors.append(f"level {lvl.upper()} is {st}")
                elif st == "NOT_TESTED" and lvl not in allow_nt:
                    gate_errors.append(f"level {lvl.upper()} is NOT_TESTED and not allowed in {requested_profile!r}")

            if bool(prof_cfg.get("enforce_redistribution_license_gate", True)) and manifest:
                allowed_lic = set(prof_cfg.get("allowed_public_license_statuses") or ())
                for feat in manifest.get("features") or ():
                    rstat = str(feat.get("redistribution_status", "UNKNOWN"))
                    if rstat not in allowed_lic:
                        gate_errors.append(
                            f"feature {feat.get('id')!r} redistribution_status={rstat} "
                            f"blocked under {requested_profile!r}"
                        )

    passed = bool(val_data.get("passed")) and not integrity_errors and not gate_errors
    payload = {
        **val_data,
        "checked_gate_profile": requested_profile,
        "on_disk_integrity_passed": len(integrity_errors) == 0,
        "on_disk_integrity_errors": integrity_errors,
        "file_checks": file_checks,
        "gate_errors": gate_errors,
        "overall_passed": passed,
    }
    _print_json(payload)
    return 0 if passed else 1


def _cmd_manifest_show(args: argparse.Namespace, _repo_root: Path) -> int:
    build_dir = Path(args.result_dir).resolve()
    manifest_path = build_dir / "build-manifest.json"
    if not manifest_path.is_file():
        print(f"error: build manifest not found at {manifest_path}", file=sys.stderr)
        return 1
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    _print_json(data)
    return 0


def _cmd_provenance(args: argparse.Namespace, _repo_root: Path) -> int:
    build_dir = Path(args.result_dir).resolve()
    prov_path = build_dir / "provenance-graph.json"
    if not prov_path.is_file():
        print(f"error: provenance graph not found at {prov_path}", file=sys.stderr)
        return 1
    data = json.loads(prov_path.read_text(encoding="utf-8"))
    if args.offset is not None:
        off = int(args.offset, 0)
        hits = [w for w in data.get("writes", []) if w["offset"] <= off < w["end"]]
        _print_json(
            {
                "offset": hex(off),
                "hits": hits,
                "embedded_capabilities": data.get("embedded_capabilities", []),
            }
        )
        return 0
    _print_json(data)
    return 0


def _cmd_test(args: argparse.Namespace, repo_root: Path) -> int:
    suite_map: dict[str, list[str]] = {
        "unit": ["tests/unit"],
        "adapter": ["tests/adapters"],
        "dependency": ["tests/dependency"],
        "compatibility": ["tests/compatibility"],
        "integration": ["tests/integration"],
        "regression": ["tests/regression"],
        "e2e": ["tests/e2e"],
        "all": [
            "tests/unit",
            "tests/adapters",
            "tests/dependency",
            "tests/compatibility",
            "tests/integration",
        ],
    }
    suite = str(args.suite)
    targets = [
        str((repo_root / rel).resolve())
        for rel in suite_map[suite]
        if (repo_root / rel).exists()
    ]
    if not targets:
        print(f"error: no test directories found for suite {suite!r} under {repo_root}", file=sys.stderr)
        return 1
    cmd = [sys.executable, "-B", "-m", "pytest", *targets, "-v"]
    proc = subprocess.run(cmd, cwd=str(repo_root), check=False)
    return int(proc.returncode)


# ---------------------------------------------------------------------------
# Parser construction & entrypoint
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="modfusion",
        description="ModFusion Next — Semantic Firmware Modification & Compatibility Platform",
    )
    p.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root containing firmware/, upstreams/, adapters/, features/, and policies/",
    )
    sub = p.add_subparsers(dest="command", required=True)

    # 1. inspect-firmware <path> (plus backwards aliases `firmware identify|inspect`)
    insp = sub.add_parser("inspect-firmware", help="Identify firmware by SHA-256 and inspect FKB")
    insp.add_argument("path", help="Path to firmware package (.bin) or raw MAIN image")

    fw = sub.add_parser("firmware", help="Identify or inspect Firmware Knowledge Base profiles")
    fw_sub = fw.add_subparsers(dest="firmware_cmd", required=True)
    fw_id = fw_sub.add_parser("identify", help="Identify an input firmware by SHA-256")
    fw_id.add_argument("path", help="Path to firmware binary or package")
    fw_insp = fw_sub.add_parser("inspect", help="Inspect a FirmwareProfile (or 'list')")
    fw_insp.add_argument("profile_id", help="Profile ID (or 'list')")

    # 2-4. upstream list | versions | verify [--strict-host-assets]
    up = sub.add_parser("upstream", help="Inspect and verify pinned upstream repositories & assets")
    up_sub = up.add_subparsers(dest="upstream_cmd", required=True)
    up_sub.add_parser("list", help="List all registered upstreams and assets")
    up_sub.add_parser("versions", help="Show pinned upstream commit SHAs, tags, and licenses")
    up_ver = up_sub.add_parser("verify", help="Verify pinned upstream SHAs, clean worktrees, and assets")
    up_ver.add_argument(
        "--strict-host-assets",
        action="store_true",
        help="Fail if optional host-only assets (e.g. Windows fonts) are absent",
    )

    # 5. compatibility [check|<feature_id>] [--config ...]
    comp = sub.add_parser(
        "compatibility",
        help="Check build config compatibility ('check') or query Compatibility Matrix",
    )
    comp.add_argument(
        "target",
        nargs="?",
        default="all",
        help="'check' to evaluate --config, 'all', or a specific feature ID",
    )
    comp.add_argument("--config", default=None, help="Path to modfusion.yaml (for 'check')")

    # 6. graph [--config ...]
    gr = sub.add_parser(
        "graph",
        help="Print both SourceDependencyGraph and ArtifactTransformationGraph",
    )
    gr.add_argument("--config", default=None, help="Path to modfusion.yaml")

    # 7. capabilities list [--config ...]
    cap = sub.add_parser("capabilities", help="Inspect Capability Registry & embedded resolutions")
    cap_sub = cap.add_subparsers(dest="capabilities_cmd", required=True)
    cap_ls = cap_sub.add_parser("list", help="List registered capabilities and config resolutions")
    cap_ls.add_argument("--config", default=None, help="Optional modfusion.yaml for resolution view")

    # 8. feature list
    feat = sub.add_parser("feature", help="List upstream, native, and integration features")
    feat_sub = feat.add_subparsers(dest="feature_cmd", required=True)
    feat_sub.add_parser("list", help="List all upstream, native, and integration features")

    # 9. plan [conflicts|resources] [--config ...]
    pl = sub.add_parser("plan", help="Generate BuildPlan, or inspect conflicts/resources")
    pl.add_argument(
        "plan_view",
        nargs="?",
        choices=("conflicts", "resources"),
        default=None,
        help="Optional sub-view: conflicts or resources",
    )
    pl.add_argument("--config", default=None, help="Path to modfusion.yaml")

    # 10. conflicts [--config ...]
    cf = sub.add_parser("conflicts", help="Inspect detected conflicts and approved resolutions")
    cf.add_argument("--config", default=None, help="Path to modfusion.yaml")

    # 11. resources [--config ...]
    rs = sub.add_parser("resources", help="Inspect FKB code cave, hook, and string ID allocations")
    rs.add_argument("--config", default=None, help="Path to modfusion.yaml")

    # 12. build [--config ...] [--dry-run] [--run-qemu]
    bld = sub.add_parser("build", help="Plan, execute, audit, validate, and commit a firmware build")
    bld.add_argument("--config", default=None, help="Path to modfusion.yaml")
    bld.add_argument("--dry-run", action="store_true", help="Plan, audit, and validate without writing")
    bld.add_argument(
        "--run-qemu",
        action="store_true",
        help="Execute automated non-UI z8-qemu V3 smoke suite during build",
    )

    # 13. validate <result_dir> [--profile ...] (plus backwards alias `verify`)
    val = sub.add_parser(
        "validate",
        help="Re-validate on-disk manifest/binary SHA-256s, Build ID, and V0-V5 gate status",
    )
    val.add_argument("result_dir", help="Build output directory")
    val.add_argument("--profile", default="release", help="Release gate profile (dev|release)")

    ver = sub.add_parser("verify", help="Alias for 'validate'")
    ver.add_argument("result_dir", help="Build output directory")
    ver.add_argument("--profile", default="release", help="Release gate profile (dev|release)")

    # 14. audit <result_dir>
    aud = sub.add_parser("audit", help="Verify audit report and on-disk artifact integrity")
    aud.add_argument("result_dir", help="Build output directory")

    # 15a. manifest show <result_dir>
    man = sub.add_parser("manifest", help="Inspect emitted build-manifest.json")
    man_sub = man.add_subparsers(dest="manifest_cmd", required=True)
    man_show = man_sub.add_parser("show", help="Print build-manifest.json from result_dir")
    man_show.add_argument("result_dir", help="Build output directory")

    # 15b. provenance <result_dir> [--offset 0x...]
    prv = sub.add_parser("provenance", help="Inspect provenance graph or trace a file offset")
    prv.add_argument("result_dir", help="Build output directory")
    prv.add_argument("--offset", default=None, help="Optional file offset (hex or int) to trace")

    # 16. test [--suite ...]
    tst = sub.add_parser("test", help="Run pytest verification suites")
    tst.add_argument(
        "--suite",
        default="unit",
        choices=(
            "unit",
            "adapter",
            "dependency",
            "compatibility",
            "integration",
            "regression",
            "e2e",
            "all",
        ),
        help="Test suite to run (default: unit)",
    )

    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = (args.repo_root or default_repo_root()).resolve()
    try:
        if args.command == "inspect-firmware":
            return _cmd_inspect_firmware(args, repo_root)
        if args.command == "firmware":
            if args.firmware_cmd == "identify":
                return _cmd_inspect_firmware(args, repo_root)
            if args.firmware_cmd == "inspect":
                return _cmd_firmware_inspect(args, repo_root)
        elif args.command == "upstream":
            if args.upstream_cmd == "list":
                return _cmd_upstream_list(args, repo_root)
            if args.upstream_cmd == "versions":
                return _cmd_upstream_versions(args, repo_root)
            if args.upstream_cmd == "verify":
                return _cmd_upstream_verify(args, repo_root)
        elif args.command == "compatibility":
            return _cmd_compatibility(args, repo_root)
        elif args.command == "graph":
            return _cmd_graph(args, repo_root)
        elif args.command == "capabilities":
            if args.capabilities_cmd == "list":
                return _cmd_capabilities_list(args, repo_root)
        elif args.command == "feature":
            if args.feature_cmd == "list":
                return _cmd_feature_list(args, repo_root)
        elif args.command == "plan":
            return _cmd_plan(args, repo_root)
        elif args.command == "conflicts":
            return _cmd_plan(args, repo_root, forced_view="conflicts")
        elif args.command == "resources":
            return _cmd_plan(args, repo_root, forced_view="resources")
        elif args.command == "build":
            return _cmd_build(args, repo_root)
        elif args.command in ("validate", "verify"):
            return _cmd_validate(args, repo_root)
        elif args.command == "audit":
            return _cmd_audit(args, repo_root)
        elif args.command == "manifest":
            if args.manifest_cmd == "show":
                return _cmd_manifest_show(args, repo_root)
        elif args.command == "provenance":
            return _cmd_provenance(args, repo_root)
        elif args.command == "test":
            return _cmd_test(args, repo_root)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
