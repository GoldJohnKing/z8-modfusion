#!/usr/bin/env python3
"""
validate_and_prune_recipes.py

Phase 1 helper for Z8 ModFusion v2 (Tauri v2):
1. Validates `recipes.json` strictly (schema, 1-2 recipe cap, single default,
   target path safety, duplicate targets, optional SHA-256 & byte-size checks).
2. Computes the exact set of referenced files and optionally prunes unused model
   weights under `--models-dir` (dry-run by default; pass `--apply` to delete).

Usage:
    python3 validate_and_prune_recipes.py path/to/recipes.json \
        --assets-root path/to/src-tauri/resources \
        --models-dir path/to/src-tauri/resources/assets/models \
        [--apply] [--json-report report.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath
from typing import Any


REQUIRED_TOP_KEYS = {"schema_version", "baseline", "common_assets", "recipes"}
VALID_MODEL_KINDS = {"replacement", "additive"}


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest().lower()


def is_safe_relative_path(raw: str) -> bool:
    if not raw or raw.startswith("/") or "\\" in raw:
        return False
    p = PurePosixPath(raw)
    if p.is_absolute() or ".." in p.parts or any(part == "" for part in p.parts):
        return False
    return True


def is_valid_sha256(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    try:
        int(value, 16)
        return True
    except ValueError:
        return False


def validate_entry(
    entry: dict[str, Any],
    context: str,
    assets_root: Path | None,
    errors: list[str],
    warnings: list[str],
    seen_targets: set[str],
    referenced_sources: set[str],
    verify_hashes: bool,
) -> None:
    source = entry.get("source")
    target = entry.get("target")
    expected_sha = entry.get("sha256")
    expected_size = entry.get("size_bytes")

    if not isinstance(source, str) or not is_safe_relative_path(source):
        errors.append(f"{context}: invalid relative 'source' path: {source!r}")
        return
    if not isinstance(target, str) or not is_safe_relative_path(target):
        errors.append(f"{context}: invalid relative 'target' path: {target!r}")
        return
    if not target.upper().startswith("FWEXT/"):
        warnings.append(f"{context}: target '{target}' is outside FWEXT/ directory")

    norm_target = target.lower()
    if norm_target in seen_targets:
        errors.append(f"{context}: duplicate target path '{target}' within same recipe scope")
    seen_targets.add(norm_target)
    referenced_sources.add(source)

    if not is_valid_sha256(expected_sha):
        warnings.append(f"{context}: 'sha256' is not a valid 64-char hex digest: {expected_sha!r}")

    if expected_size is not None and (not isinstance(expected_size, int) or expected_size < 0):
        errors.append(f"{context}: 'size_bytes' must be a non-negative integer, got {expected_size!r}")

    if "kind" in entry and entry["kind"] not in VALID_MODEL_KINDS:
        errors.append(
            f"{context}: invalid 'kind' {entry['kind']!r}; expected one of {sorted(VALID_MODEL_KINDS)}"
        )

    if assets_root is not None:
        disk_path = assets_root / Path(*PurePosixPath(source).parts)
        if not disk_path.is_file():
            errors.append(f"{context}: referenced file not found: {disk_path}")
            return
        actual_size = disk_path.stat().st_size
        if isinstance(expected_size, int) and actual_size != expected_size:
            errors.append(
                f"{context}: size mismatch for '{source}' (expected {expected_size}, got {actual_size})"
            )
        if verify_hashes and is_valid_sha256(expected_sha):
            actual_sha = sha256_file(disk_path)
            if actual_sha != expected_sha.lower():
                errors.append(
                    f"{context}: SHA-256 mismatch for '{source}' "
                    f"(expected {expected_sha.lower()}, got {actual_sha})"
                )


def validate_recipes(
    data: dict[str, Any],
    assets_root: Path | None,
    verify_hashes: bool,
) -> tuple[list[str], list[str], set[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    referenced_sources: set[str] = set()

    if not isinstance(data, dict):
        return ["Root JSON value must be an object."], warnings, referenced_sources

    missing = REQUIRED_TOP_KEYS - data.keys()
    if missing:
        errors.append(f"Missing required top-level keys: {sorted(missing)}")

    if data.get("schema_version") != 1:
        errors.append(f"Unsupported schema_version: {data.get('schema_version')!r} (expected 1)")

    baseline = data.get("baseline") or {}
    if not isinstance(baseline, dict):
        errors.append("'baseline' must be an object")
    else:
        for key in ("camera", "official_firmware", "expected_filename", "expected_sha256"):
            if not baseline.get(key):
                errors.append(f"baseline.{key} is required")
        if baseline.get("expected_sha256") and not is_valid_sha256(baseline["expected_sha256"]):
            warnings.append("baseline.expected_sha256 is not a valid 64-char hex digest")

    common_assets = data.get("common_assets", [])
    if not isinstance(common_assets, list):
        errors.append("'common_assets' must be a list")
        common_assets = []

    common_targets: set[str] = set()
    for i, entry in enumerate(common_assets):
        if not isinstance(entry, dict):
            errors.append(f"common_assets[{i}] must be an object")
            continue
        validate_entry(
            entry=entry,
            context=f"common_assets[{i}]",
            assets_root=assets_root,
            errors=errors,
            warnings=warnings,
            seen_targets=common_targets,
            referenced_sources=referenced_sources,
            verify_hashes=verify_hashes,
        )

    recipes = data.get("recipes", [])
    if not isinstance(recipes, list):
        errors.append("'recipes' must be a list")
        return errors, warnings, referenced_sources

    if len(recipes) < 1 or len(recipes) > 2:
        errors.append(
            f"Policy requires 1 to 2 preset recipes (got {len(recipes)}). "
            "Remove extra recipes or merge into the recommended/experimental presets."
        )

    default_count = 0
    seen_ids: set[str] = set()
    for i, recipe in enumerate(recipes):
        ctx = f"recipes[{i}]"
        if not isinstance(recipe, dict):
            errors.append(f"{ctx} must be an object")
            continue
        rid = recipe.get("id")
        if not isinstance(rid, str) or not rid.strip():
            errors.append(f"{ctx}: missing non-empty 'id'")
        elif rid in seen_ids:
            errors.append(f"{ctx}: duplicate recipe id '{rid}'")
        else:
            seen_ids.add(rid)
            ctx = f"recipe '{rid}'"

        if not recipe.get("name"):
            errors.append(f"{ctx}: missing 'name'")
        if recipe.get("is_default") is True:
            default_count += 1

        files = recipe.get("files", [])
        if not isinstance(files, list):
            errors.append(f"{ctx}: 'files' must be a list")
            continue

        recipe_targets = set(common_targets)
        for j, fentry in enumerate(files):
            if not isinstance(fentry, dict):
                errors.append(f"{ctx}.files[{j}] must be an object")
                continue
            validate_entry(
                entry=fentry,
                context=f"{ctx}.files[{j}]",
                assets_root=assets_root,
                errors=errors,
                warnings=warnings,
                seen_targets=recipe_targets,
                referenced_sources=referenced_sources,
                verify_hashes=verify_hashes,
            )

        guidance = recipe.get("camera_guidance", [])
        if not isinstance(guidance, list):
            errors.append(f"{ctx}: 'camera_guidance' must be a list")
        else:
            for j, g in enumerate(guidance):
                if not isinstance(g, dict) or not g.get("title") or not g.get("detail"):
                    errors.append(f"{ctx}.camera_guidance[{j}] requires 'title' and 'detail'")

    if len(recipes) >= 1 and default_count != 1:
        errors.append(f"Exactly one recipe must have 'is_default: true' (found {default_count})")

    return errors, warnings, referenced_sources


def prune_unused_models(
    models_dir: Path,
    assets_root: Path,
    referenced_sources: set[str],
    apply_delete: bool,
) -> tuple[list[Path], int]:
    """Find (and optionally delete) files under models_dir not referenced by recipes.json."""
    referenced_abs = {
        (assets_root / Path(*PurePosixPath(src).parts)).resolve()
        for src in referenced_sources
    }
    unused: list[Path] = []
    reclaimed_bytes = 0

    for item in sorted(models_dir.rglob("*")):
        if not item.is_file():
            continue
        if item.resolve() not in referenced_abs:
            size = item.stat().st_size
            unused.append(item)
            reclaimed_bytes += size
            if apply_delete:
                item.unlink()

    # Clean empty subdirectories when applying
    if apply_delete:
        for d in sorted(models_dir.rglob("*"), reverse=True):
            if d.is_dir() and not any(d.iterdir()):
                d.rmdir()

    return unused, reclaimed_bytes


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate recipes.json and prune unreferenced models.")
    parser.add_argument("recipes_json", type=Path, help="Path to recipes.json")
    parser.add_argument("--assets-root", type=Path, default=None, help="Base dir for relative 'source' paths")
    parser.add_argument("--models-dir", type=Path, default=None, help="Directory of model weights to prune")
    parser.add_argument("--verify-hashes", action="store_true", help="Compute SHA-256 for every referenced file")
    parser.add_argument("--apply", action="store_true", help="Actually delete unused model files (default: dry-run)")
    parser.add_argument("--json-report", type=Path, default=None, help="Optional path to write JSON summary report")
    args = parser.parse_args()

    if not args.recipes_json.is_file():
        print(f"[ERROR] recipes.json not found: {args.recipes_json}", file=sys.stderr)
        return 1

    try:
        data = json.loads(args.recipes_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[ERROR] Invalid JSON: {exc}", file=sys.stderr)
        return 1

    errors, warnings, referenced = validate_recipes(
        data=data,
        assets_root=args.assets_root,
        verify_hashes=args.verify_hashes,
    )

    for w in warnings:
        print(f"[WARN]  {w}")
    for e in errors:
        print(f"[ERROR] {e}", file=sys.stderr)

    unused_files: list[Path] = []
    reclaimed = 0
    if not errors and args.models_dir is not None:
        if args.assets_root is None:
            print("[ERROR] --assets-root is required when using --models-dir", file=sys.stderr)
            return 1
        if args.models_dir.is_dir():
            unused_files, reclaimed = prune_unused_models(
                models_dir=args.models_dir,
                assets_root=args.assets_root,
                referenced_sources=referenced,
                apply_delete=args.apply,
            )
            action = "Deleted" if args.apply else "Would delete"
            print(
                f"[PRUNE] {action} {len(unused_files)} unreferenced file(s) "
                f"({reclaimed / (1024 * 1024):.2f} MB)"
            )
            for p in unused_files:
                print(f"        - {p}")
        else:
            print(f"[WARN]  models-dir does not exist, skipping prune: {args.models_dir}")

    if args.json_report:
        report = {
            "valid": len(errors) == 0,
            "recipe_count": len(data.get("recipes", [])) if isinstance(data, dict) else 0,
            "errors": errors,
            "warnings": warnings,
            "referenced_count": len(referenced),
            "unused_files": [str(p) for p in unused_files],
            "reclaimed_bytes": reclaimed,
            "pruned": args.apply and len(errors) == 0,
        }
        args.json_report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if errors:
        print(f"[FAIL]  Validation failed with {len(errors)} error(s).")
        return 1

    print(
        f"[OK]    recipes.json valid ({len(data['recipes'])} recipe(s), "
        f"{len(referenced)} referenced asset(s))."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())