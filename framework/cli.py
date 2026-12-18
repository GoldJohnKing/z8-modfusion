"""ModFusion Next CLI implementing all commands from Spec Section 14.2."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from .config import load_build_config
from .knowledge.profile import ProfileRegistry, identify_firmware
from .knowledge.structures import KnowledgeBase
from .modification.manifest import FeatureManager
from .orchestrator import build_firmware, default_repo_root, plan_firmware
from .validation.models import CompatibilityMatrix


def _print_json(data: object) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _cmd_firmware_identify(args: argparse.Namespace, repo_root: Path) -> int:
    artifact, matches = identify_firmware(Path(args.path), repo_root / "firmware")
    payload = {
        "artifact": artifact.to_dict(),
        "matches": [
            {"profile_id": prof.profile_id, "role": role, "device": prof.device}
            for prof, role in matches
        ],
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


def _cmd_feature_list(args: argparse.Namespace, repo_root: Path) -> int:
    fm = FeatureManager(repo_root / "features")
    _print_json([m.to_dict() for m in fm.list_features()])
    return 0


def _cmd_compatibility(args: argparse.Namespace, repo_root: Path) -> int:
    path = repo_root / "policies" / "compatibility.yaml"
    matrix = CompatibilityMatrix.from_yaml_file(path)
    entries = (
        matrix.all_entries()
        if args.feature_id in (None, "all")
        else matrix.query_feature(args.feature_id)
    )
    _print_json([e.to_dict() for e in entries])
    return 0


def _cmd_plan(args: argparse.Namespace, repo_root: Path) -> int:
    cfg = load_build_config(Path(args.config))
    _ctx, plan, _manifests = plan_firmware(cfg)
    sub = getattr(args, "plan_view", None)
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
                "hook_chains": [h.to_dict() for h in plan.hook_chains],
                "id_allocations": [i.to_dict() for i in plan.id_allocations],
            }
        )
    else:
        _print_json(plan.to_dict())
    return 0


def _cmd_build(args: argparse.Namespace, repo_root: Path) -> int:
    cfg = load_build_config(Path(args.config), dry_run=bool(args.dry_run))
    res = build_firmware(cfg)
    _print_json(res.manifest.to_dict() if res.manifest else {"plan_id": res.plan.plan_id})
    return 0


def _cmd_audit(args: argparse.Namespace, repo_root: Path) -> int:
    build_dir = Path(args.result_dir)
    report_path = build_dir / "audit-report.json"
    if not report_path.is_file():
        print(f"error: audit report not found at {report_path}", file=sys.stderr)
        return 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    _print_json(data)
    return 0 if data.get("passed") else 1


def _cmd_verify(args: argparse.Namespace, repo_root: Path) -> int:
    build_dir = Path(args.result_dir)
    report_path = build_dir / "validation-report.json"
    if not report_path.is_file():
        print(f"error: validation report not found at {report_path}", file=sys.stderr)
        return 1
    data = json.loads(report_path.read_text(encoding="utf-8"))
    data["checked_gate_profile"] = args.profile
    _print_json(data)
    return 0 if data.get("passed") else 1


def _cmd_provenance(args: argparse.Namespace, repo_root: Path) -> int:
    build_dir = Path(args.result_dir)
    prov_path = build_dir / "provenance-graph.json"
    if not prov_path.is_file():
        print(f"error: provenance graph not found at {prov_path}", file=sys.stderr)
        return 1
    data = json.loads(prov_path.read_text(encoding="utf-8"))
    if args.offset is not None:
        off = int(args.offset, 0)
        hits = [
            w for w in data.get("writes", []) if w["offset"] <= off < w["end"]
        ]
        _print_json({"offset": hex(off), "hits": hits})
        return 0
    _print_json(data)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="modfusion",
        description="ModFusion Next — Semantic Firmware Modification & Compatibility Platform",
    )
    p.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root containing firmware/, features/, and policies/",
    )
    sub = p.add_subparsers(dest="command", required=True)

    # firmware identify | inspect
    fw = sub.add_parser("firmware", help="Identify or inspect Firmware Knowledge Base profiles")
    fw_sub = fw.add_subparsers(dest="firmware_cmd", required=True)
    fw_id = fw_sub.add_parser("identify", help="Identify an input firmware by SHA-256")
    fw_id.add_argument("path", help="Path to firmware binary or package")
    fw_insp = fw_sub.add_parser("inspect", help="Inspect a FirmwareProfile (or 'list')")
    fw_insp.add_argument("profile_id", help="Profile ID (or 'list')")

    # feature list
    feat = sub.add_parser("feature", help="Inspect declarative Feature Modules")
    feat_sub = feat.add_subparsers(dest="feature_cmd", required=True)
    feat_sub.add_parser("list", help="List all discovered Feature Modules")

    # compatibility <feature_id>
    comp = sub.add_parser("compatibility", help="Query Feature x Profile compatibility matrix")
    comp.add_argument("feature_id", nargs="?", default="all", help="Feature ID or 'all'")

    # plan [conflicts|resources]
    pl = sub.add_parser("plan", help="Generate BuildPlan, inspect conflicts or resources")
    pl.add_argument(
        "plan_view",
        nargs="?",
        choices=("conflicts", "resources"),
        default=None,
        help="Optional sub-view: conflicts or resources",
    )
    pl.add_argument("--config", default="modfusion.yaml", help="Path to modfusion.yaml")

    # build [--dry-run] [--config ...]
    bld = sub.add_parser("build", help="Plan, execute, audit, and validate a firmware build")
    bld.add_argument("--config", default="modfusion.yaml", help="Path to modfusion.yaml")
    bld.add_argument("--dry-run", action="store_true", help="Plan & audit without committing artifacts")

    # audit <result_dir>
    aud = sub.add_parser("audit", help="Inspect audit report of a build output directory")
    aud.add_argument("result_dir", help="Build output directory")

    # verify <result_dir> [--profile release]
    ver = sub.add_parser("verify", help="Inspect validation report of a build output directory")
    ver.add_argument("result_dir", help="Build output directory")
    ver.add_argument("--profile", default="release", help="Validation gate profile")

    # provenance <result_dir> [--offset 0x...]
    prv = sub.add_parser("provenance", help="Inspect provenance graph or trace a specific offset")
    prv.add_argument("result_dir", help="Build output directory")
    prv.add_argument("--offset", default=None, help="Optional file offset (hex or int) to trace")

    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = (args.repo_root or default_repo_root()).resolve()
    try:
        if args.command == "firmware":
            if args.firmware_cmd == "identify":
                return _cmd_firmware_identify(args, repo_root)
            if args.firmware_cmd == "inspect":
                return _cmd_firmware_inspect(args, repo_root)
        elif args.command == "feature":
            if args.feature_cmd == "list":
                return _cmd_feature_list(args, repo_root)
        elif args.command == "compatibility":
            return _cmd_compatibility(args, repo_root)
        elif args.command == "plan":
            return _cmd_plan(args, repo_root)
        elif args.command == "build":
            return _cmd_build(args, repo_root)
        elif args.command == "audit":
            return _cmd_audit(args, repo_root)
        elif args.command == "verify":
            return _cmd_verify(args, repo_root)
        elif args.command == "provenance":
            return _cmd_provenance(args, repo_root)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
