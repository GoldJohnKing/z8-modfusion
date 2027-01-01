#!/usr/bin/env python3
"""Assemble and verify Tauri v2 bundled resources and FFmpeg sidecar for Z8 ModFusion GUI v2.

Usage:
    uv run python scripts/build_gui_data.py
    uv run python scripts/build_gui_data.py --out z8-modfusion-gui/src-tauri/resources \
        --binaries-out z8-modfusion-gui/src-tauri/binaries [--allow-missing-manuals]

This script verifies every bundled file against repository manifests and SHA-256 digests,
generates recipes.json (single default recommended recipe matching z8aio.catalog defaults),
runs validate_and_prune_recipes.py --verify-hashes --apply to prune unreferenced models,
and optionally copies the verified slim Windows FFmpeg binary as the Tauri sidecar.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import card_assets, catalog
from z8aio.release import (
    RELEASE_PRODUCTS_DIR,
    check_file_against_spec,
    load_manifest,
    sha256_file,
)

DEFAULT_RESOURCES_REL = Path("z8-modfusion-gui/src-tauri/resources")
DEFAULT_BINARIES_REL = Path("z8-modfusion-gui/src-tauri/binaries")
SIDECAR_FFMPEG_NAME = "ffmpeg-x86_64-pc-windows-msvc.exe"
FFMPEG_SLIM_REL = Path("build/ffmpeg-slim/win64/ffmpeg.exe")
FFMPEG_MANIFEST_REL = Path("build/ffmpeg-slim/manifest.json")
FFMPEG_MAX_BYTES = 8 * 1024 * 1024

@dataclass(frozen=True)
class BundledFileSpec:
    key: str
    source_rel: str
    dest_rel: str
    expected_size: int
    expected_sha256: str
    optional_manual: bool = False
    hint_url: str | None = None


COMPANION_FILES: tuple[BundledFileSpec, ...] = (
    BundledFileSpec(
        key="slot_manager",
        source_rel="refs/nikon-slot-manager/Nikon-Slot-Manager.html",
        dest_rel="tools/Nikon-Slot-Manager.html",
        expected_size=523901,
        expected_sha256="b20415c8ea9c569257cd068091d4badb73906067a3ccfbc593c49dcaf5fedaf4",
    ),
    BundledFileSpec(
        key="lut_to_np3",
        source_rel="refs/lut-to-np3/LUT-to-NP3.html",
        dest_rel="tools/LUT-to-NP3.html",
        expected_size=11952280,
        expected_sha256="95453932f2199da79a5bc2ff8dc55b1a90222c31d69e440f1e5895b40d93a1f1",
    ),
    BundledFileSpec(
        key="nfp_f_lut",
        source_rel="build/inputs/lut/NikonFirmwarePatch-v0.5.2-F-LUT.zip",
        dest_rel="docs/NikonFirmwarePatch-v0.5.2-F-LUT.zip",
        expected_size=1588621,
        expected_sha256="ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53",
        hint_url="https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/v0.5.2/NikonFirmwarePatch-v0.5.2-F-LUT.zip",
    ),
    BundledFileSpec(
        key="manual_beginner",
        source_rel="manuals/Z8-Beginner-Guide.pdf",
        dest_rel="docs/Z8-Beginner-Guide.pdf",
        expected_size=4214057,
        expected_sha256="76ead8275089f133a7580dd66807313757d48e49f6be1134d7dbb137ddf67d11",
        optional_manual=True,
        hint_url="https://github.com/YCX81/z8-extended",
    ),
    BundledFileSpec(
        key="manual_full",
        source_rel="manuals/YCXz8固件功能及使用说明.pdf",
        dest_rel="docs/YCXz8-firmware-manual.pdf",
        expected_size=4900649,
        expected_sha256="2b67bd3260a509f6804daef07522968ddb2b03fa12b5df18f79ab59de695aa9e",
        optional_manual=True,
        hint_url="https://github.com/YCX81/z8-extended",
    ),
)

# Licenses strictly corresponding to bundled components (no PySide6, Qt, or bundled fonts).
LICENSE_SOURCES: tuple[tuple[str, str], ...] = (
    ("LICENSE", "LICENSE"),
    ("refs/z8-extended/LICENSE", "z8-extended-LICENSE"),
    ("refs/z8-extended/NOTICE.md", "z8-extended-NOTICE.md"),
    ("assets/LICENSE-GPL-3.0.txt", "z8ui-LICENSE"),
    ("assets/Z8UI-NOTICE.md", "z8ui-NOTICE.md"),
    ("refs/Z8UI/lvgl/LICENCE.txt", "lvgl-LICENSE"),
    ("refs/NikonFirmwarePatch/NOTICE.md", "nfp-NOTICE.md"),
    ("refs/z8-single-point-subject-detection/LICENSE", "spaf-LICENSE"),
    ("refs/z8-single-point-subject-detection/NOTICE", "spaf-NOTICE"),
    ("assets/LICENSE-GPL-3.0.txt", "z8-card-wav-LICENSE"),
    ("refs/z8-extended/modules/card-wav/NOTICE.md", "z8-card-wav-NOTICE"),
    ("refs/expeed7-models/LICENSE", "expeed7-models-LICENSE.txt"),
    ("refs/expeed7-models/EXCEPTIONS.md", "expeed7-models-EXCEPTIONS.md"),
    ("refs/expeed7-models/NOTICE.md", "expeed7-models-NOTICE.md"),
    ("assets/LICENSE-LGPL-2.1.txt", "LGPL-2.1.txt"),
    ("assets/FFmpeg-NOTICE.md", "FFmpeg-NOTICE.md"),
    ("refs/nikon-slot-manager/LICENSE", "nikon-slot-manager-LICENSE"),
    ("refs/lut-to-np3/LICENSE", "lut-to-np3-LICENSE"),
    ("refs/lut-to-np3/NOTICE.md", "lut-to-np3-NOTICE.md"),
)


def _build_recipes_payload(
    manifest_raw: dict,
    card_manifest: dict,
) -> tuple[dict, list[tuple[str, str]]]:
    """Build recipes.json payload and list of (card_assets_rel, resource_rel) copies."""
    categories = catalog.build_categories(card_manifest)
    files_by_path = {entry["path"]: entry for entry in card_manifest["files"]}

    grain_rel = "filmsim/ZF_GRAIN.BIN"
    if grain_rel not in files_by_path:
        raise RuntimeError(f"missing {grain_rel} in rules/card-assets.json")
    grain = files_by_path[grain_rel]

    copies: list[tuple[str, str]] = [(grain_rel, "assets/card/ZF_GRAIN.BIN")]
    copied_paths: set[str] = {grain_rel}
    recipe_files: list[dict] = []
    experimental_overrides = {"750": "cal"}
    experimental_files: list[dict] = []

    for cat in categories.values():
        variant = cat.variants[cat.default_variant]
        if variant.path is None or variant.size is None or variant.file_sha256 is None:
            raise RuntimeError(
                f"default variant {cat.key}:{cat.default_variant} has no card file"
            )
        resource_source = f"assets/models/{variant.path}"
        if variant.path not in copied_paths:
            copies.append((variant.path, resource_source))
            copied_paths.add(variant.path)
        recipe_files.append(
            {
                "source": resource_source,
                "target": f"FWEXT/{variant.card_name}",
                "sha256": variant.file_sha256.lower(),
                "size_bytes": variant.size,
                "kind": cat.kind,
            }
        )

        exp_key = experimental_overrides.get(cat.key, cat.default_variant)
        exp_variant = cat.variants[exp_key]
        if (
            exp_variant.path is None
            or exp_variant.size is None
            or exp_variant.file_sha256 is None
        ):
            raise RuntimeError(
                f"experimental variant {cat.key}:{exp_key} has no card file"
            )
        exp_source = f"assets/models/{exp_variant.path}"
        if exp_variant.path not in copied_paths:
            copies.append((exp_variant.path, exp_source))
            copied_paths.add(exp_variant.path)
        experimental_files.append(
            {
                "source": exp_source,
                "target": f"FWEXT/{exp_variant.card_name}",
                "sha256": exp_variant.file_sha256.lower(),
                "size_bytes": exp_variant.size,
                "kind": cat.kind,
            }
        )

    guidance = [
        {
            "id": "strategy-switch",
            "title": "开启「策略开关」以启用替换权重模型",
            "detail": "设定菜单 → Z8 扩展设置 → 对焦策略 → 打开「策略开关」（默认关闭）。",
            "requires_reboot": False,
        },
        {
            "id": "qdata-reboot",
            "title": "重启相机一次使自动模式分类生效",
            "detail": "自动模式对象分类（QData）读取卡上配置，打开开关后需重启相机一次。",
            "requires_reboot": True,
        },
    ]

    stock = manifest_raw["stock_package"]
    payload = {
        "schema_version": 1,
        "baseline": {
            "camera": "Nikon Z8",
            "official_firmware": "C 3.11",
            "expected_filename": stock["filename"],
            "expected_sha256": stock["sha256"].lower(),
        },
        "common_assets": [
            {
                "id": "zf-grain",
                "source": "assets/card/ZF_GRAIN.BIN",
                "target": "FWEXT/ZF_GRAIN.BIN",
                "sha256": grain["sha256"].lower(),
                "size_bytes": grain["size"],
                "required": True,
            }
        ],
        "recipes": [
            {
                "id": "stable-recommended",
                "name": "推荐稳定版",
                "short_description": "包含 bird-af 成对网络与当前默认 14 类主体识别模型。",
                "badge": "默认推荐",
                "is_default": True,
                "is_experimental": False,
                "files": recipe_files,
                "camera_guidance": guidance,
            },
            {
                "id": "experimental-preview",
                "name": "实验预览版",
                "short_description": "在推荐稳定版基础上，将车辆主体识别模型（PCNNP750.BIN）替换为阈值校准版（PCNNP750_CAL.BIN）。",
                "badge": "实验预览",
                "is_default": False,
                "is_experimental": True,
                "files": experimental_files,
                "camera_guidance": guidance,
            },
        ],
    }
    return payload, copies


def _stage_ffmpeg_sidecar(
    repo_root: Path, binaries_out: Path, *, require_ffmpeg: bool
) -> Path | None:
    ffmpeg_src = repo_root / FFMPEG_SLIM_REL
    manifest_src = repo_root / FFMPEG_MANIFEST_REL
    if not ffmpeg_src.is_file() or not manifest_src.is_file():
        if require_ffmpeg:
            raise RuntimeError(
                f"missing slim FFmpeg or manifest: {ffmpeg_src} / {manifest_src}. "
                "Run scripts/build_ffmpeg_slim.py first."
            )
        return None

    ff_meta = json.loads(manifest_src.read_text(encoding="utf-8"))
    actual_size = ffmpeg_src.stat().st_size
    if actual_size != ff_meta["binary_size"]:
        raise RuntimeError(
            f"slim FFmpeg size mismatch: expected {ff_meta['binary_size']}, got {actual_size}"
        )
    if actual_size > FFMPEG_MAX_BYTES:
        raise RuntimeError(
            f"slim FFmpeg exceeds size cap ({FFMPEG_MAX_BYTES} bytes): {actual_size}"
        )
    actual_sha = sha256_file(ffmpeg_src)
    if actual_sha != ff_meta["binary_sha256"].lower():
        raise RuntimeError(
            f"slim FFmpeg SHA-256 mismatch: expected {ff_meta['binary_sha256']}, got {actual_sha}"
        )

    binaries_out.mkdir(parents=True, exist_ok=True)
    dest = binaries_out / SIDECAR_FFMPEG_NAME
    shutil.copy2(ffmpeg_src, dest)
    return dest


def assemble_resources(
    *,
    repo_root: Path,
    out_dir: Path,
    binaries_out: Path | None = None,
    patch_path: Path | None = None,
    allow_missing_manuals: bool = False,
    require_ffmpeg: bool = False,
) -> dict:
    repo_root = repo_root.resolve()
    manifest_path = repo_root / "release-manifest.json"
    manifest = load_manifest(manifest_path)
    manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))

    # Verify patch file against release-manifest.json
    resolved_patch = (
        patch_path.resolve()
        if patch_path is not None
        else (repo_root / RELEASE_PRODUCTS_DIR / manifest.patch.filename)
    )
    check_file_against_spec(resolved_patch, manifest.patch, label="patch")

    # Verify rules/card-assets.json and local card-assets/
    card_manifest_path = repo_root / "rules" / "card-assets.json"
    check_file_against_spec(card_manifest_path, manifest.card_assets, label="card-assets")
    card_manifest = card_assets.load_manifest(card_manifest_path)
    assets_src_dir = repo_root / card_assets.CARD_ASSETS_DIRNAME
    if not assets_src_dir.is_dir():
        raise RuntimeError(f"missing local card-assets directory: {assets_src_dir}")
    card_assets.verify_card_assets(card_manifest, assets_src_dir)

    recipes_payload, asset_copies = _build_recipes_payload(manifest_raw, card_manifest)

    # Verify companion tools & manuals before writing output
    staged_companions: list[tuple[BundledFileSpec, bytes | None]] = []
    missing_manuals: list[str] = []
    for spec in COMPANION_FILES:
        src = repo_root / spec.source_rel
        if not src.is_file():
            if spec.optional_manual and allow_missing_manuals:
                missing_manuals.append(spec.dest_rel)
                continue
            hint = f" (download from {spec.hint_url})" if spec.hint_url else ""
            raise RuntimeError(f"missing companion file: {src}{hint}")
        content = None
        size = src.stat().st_size
        digest = sha256_file(src)
        if size != spec.expected_size:
            raise RuntimeError(
                f"companion file size mismatch for {spec.key}: expected {spec.expected_size}, got {size}"
            )
        if digest != spec.expected_sha256:
            raise RuntimeError(
                f"companion file SHA-256 mismatch for {spec.key}: expected {spec.expected_sha256}, got {digest}"
            )
        staged_companions.append((spec, content))

    # Verify all license files exist
    for src_rel, _dst_name in LICENSE_SOURCES:
        src = repo_root / src_rel
        if not src.is_file():
            raise RuntimeError(f"missing license file: {src}")

    # Clean and rebuild output directory cleanly
    out_dir = out_dir.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Manifest & patch
    shutil.copy2(manifest_path, out_dir / "release-manifest.json")
    patch_dst = out_dir / "patch" / manifest.patch.filename
    patch_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(resolved_patch, patch_dst)

    # 2. Recipes & referenced card assets / models
    for src_rel, dst_rel in asset_copies:
        src = assets_src_dir / src_rel
        dst = out_dir / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)

    recipes_path = out_dir / "recipes.json"
    recipes_path.write_text(
        json.dumps(recipes_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # 3. Companion tools & docs
    for spec, content in staged_companions:
        dst = out_dir / spec.dest_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if content is not None:
            dst.write_bytes(content)
        else:
            shutil.copy2(repo_root / spec.source_rel, dst)

    # 4. Licenses
    lic_dir = out_dir / "licenses"
    lic_dir.mkdir(parents=True, exist_ok=True)
    for src_rel, dst_name in LICENSE_SOURCES:
        shutil.copy2(repo_root / src_rel, lic_dir / dst_name)

    # 5. Validate recipes.json and prune any unreferenced model weights
    _validate_recipes(repo_root, out_dir)

    # 6. Optional FFmpeg sidecar
    sidecar_path = None
    if binaries_out is not None:
        sidecar_path = _stage_ffmpeg_sidecar(
            repo_root, binaries_out.resolve(), require_ffmpeg=require_ffmpeg
        )

    return {
        "resources_dir": str(out_dir),
        "recipes_count": len(recipes_payload["recipes"]),
        "models_count": len(recipes_payload["recipes"][0]["files"]),
        "missing_manuals": missing_manuals,
        "ffmpeg_sidecar": str(sidecar_path) if sidecar_path else None,
        "firmware_version": manifest.version,
        "build_id": f"0x{manifest.build_id:08X}",
    }


def _validate_recipes(repo_root: Path, out_dir: Path) -> None:
    """Verify every recipe file hash in out_dir and prune unreferenced models."""
    recipes_path = out_dir / "recipes.json"
    validator = repo_root / "scripts" / "validate_and_prune_recipes.py"
    val_proc = subprocess.run(
        [
            sys.executable,
            str(validator),
            str(recipes_path),
            "--assets-root",
            str(out_dir),
            "--models-dir",
            str(out_dir / "assets" / "models"),
            "--verify-hashes",
            "--apply",
        ],
        capture_output=True,
        text=True,
    )
    if val_proc.returncode != 0:
        raise RuntimeError(
            f"recipes validation failed:\n{val_proc.stdout}\n{val_proc.stderr}"
        )


BUNDLE_MAGIC = b"Z8MBNDL1"
FOOTER_MAGIC = b"Z8MFOOT1"


def pack_single_exe(
    *,
    base_exe: Path,
    resources_dir: Path,
    ffmpeg_exe: Path,
    out_exe: Path,
) -> dict:
    """Append zlib-compressed resources/ + ffmpeg.exe + Z8MFOOT1 footer to base_exe."""
    base_exe = base_exe.resolve()
    resources_dir = resources_dir.resolve()
    ffmpeg_exe = ffmpeg_exe.resolve()
    out_exe = out_exe.resolve()

    if not base_exe.is_file():
        raise RuntimeError(f"missing base executable: {base_exe}")
    if not (resources_dir / "recipes.json").is_file():
        raise RuntimeError(f"missing resources/recipes.json in {resources_dir}")
    if not ffmpeg_exe.is_file():
        raise RuntimeError(f"missing slim ffmpeg.exe: {ffmpeg_exe}")

    entries: list[tuple[str, Path]] = []
    for p in sorted(resources_dir.rglob("*")):
        if p.is_file():
            rel = "resources/" + p.relative_to(resources_dir).as_posix()
            entries.append((rel, p))
    entries.append(("ffmpeg.exe", ffmpeg_exe))

    raw = bytearray()
    raw.extend(BUNDLE_MAGIC)
    raw.extend(struct.pack("<I", len(entries)))
    for rel, path in entries:
        rel_bytes = rel.encode("utf-8")
        data = path.read_bytes()
        raw.extend(struct.pack("<I", len(rel_bytes)))
        raw.extend(rel_bytes)
        raw.extend(struct.pack("<Q", len(data)))
        raw.extend(data)

    compressed = zlib.compress(bytes(raw), level=6)
    payload_sha256 = hashlib.sha256(compressed).digest()

    base_bytes = base_exe.read_bytes()
    payload_offset = len(base_bytes)
    footer = (
        struct.pack("<QQ", payload_offset, len(compressed))
        + payload_sha256
        + FOOTER_MAGIC
    )

    out_exe.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_exe.with_suffix(".exe.tmp")
    with tmp_out.open("wb") as f:
        f.write(base_bytes)
        f.write(compressed)
        f.write(footer)
    tmp_out.replace(out_exe)

    return {
        "out_exe": str(out_exe),
        "base_bytes": len(base_bytes),
        "raw_bundle_bytes": len(raw),
        "compressed_bundle_bytes": len(compressed),
        "total_bytes": out_exe.stat().st_size,
        "entry_count": len(entries),
        "payload_sha256": payload_sha256.hex(),
        "exe_sha256": sha256_file(out_exe),
    }


def _read_packed_entries(exe: Path) -> list[tuple[str, bytes]]:
    """Read and integrity-check the entries that pack_single_exe() appended to exe."""
    blob = exe.read_bytes()
    footer_len = 56
    if len(blob) < footer_len or blob[-8:] != FOOTER_MAGIC:
        raise RuntimeError(f"no embedded resource bundle in {exe}")
    offset, length = struct.unpack("<QQ", blob[-footer_len : -footer_len + 16])
    if offset + length + footer_len != len(blob):
        raise RuntimeError(f"embedded bundle footer does not match file size: {exe}")
    compressed = blob[offset : offset + length]
    if hashlib.sha256(compressed).digest() != blob[-40:-8]:
        raise RuntimeError(f"embedded bundle SHA-256 mismatch: {exe}")

    raw = zlib.decompress(compressed)
    if raw[:8] != BUNDLE_MAGIC:
        raise RuntimeError(f"embedded bundle magic mismatch: {exe}")
    (count,) = struct.unpack_from("<I", raw, 8)
    pos = 12
    entries: list[tuple[str, bytes]] = []
    for _ in range(count):
        (name_len,) = struct.unpack_from("<I", raw, pos)
        pos += 4
        name = raw[pos : pos + name_len].decode("utf-8")
        pos += name_len
        (data_len,) = struct.unpack_from("<Q", raw, pos)
        pos += 8
        data = raw[pos : pos + data_len]
        if len(data) != data_len:
            raise RuntimeError(f"embedded bundle is truncated at {name}")
        pos += data_len
        entries.append((name, data))
    if pos != len(raw):
        raise RuntimeError(f"embedded bundle has trailing bytes: {exe}")
    return entries


def extract_resources_from_exe(*, repo_root: Path, exe: Path, out_dir: Path) -> dict:
    """Rebuild resources/ from a released single-file Windows exe instead of local inputs.

    The exe is only read, never run. It must embed the same release-manifest.json as this
    checkout, and every file is checked against the repository's own digests. License texts
    kept in this repository replace the embedded copies.
    """
    repo_root = repo_root.resolve()
    out_dir = out_dir.resolve()
    manifest_path = repo_root / "release-manifest.json"
    manifest = load_manifest(manifest_path)

    prefix = "resources/"
    files: dict[str, bytes] = {}
    for name, data in _read_packed_entries(exe):
        if not name.startswith(prefix):
            continue  # ffmpeg.exe
        rel = name[len(prefix) :]
        if "\\" in rel or ":" in rel or any(p in ("", ".", "..") for p in rel.split("/")):
            raise RuntimeError(f"unsafe path in embedded bundle: {name}")
        files[rel] = data

    if files.get("release-manifest.json") != manifest_path.read_bytes():
        raise RuntimeError(
            f"{exe.name} was built from a different release-manifest.json than this checkout; "
            "use the exe of the matching release"
        )
    for spec in COMPANION_FILES:
        data = files.get(spec.dest_rel)
        if data is None or hashlib.sha256(data).hexdigest() != spec.expected_sha256:
            raise RuntimeError(f"companion file missing or changed in {exe.name}: {spec.dest_rel}")
    card_manifest = card_assets.load_manifest(repo_root / "rules" / "card-assets.json")
    expected_recipes, _ = _build_recipes_payload(
        json.loads(manifest_path.read_text(encoding="utf-8")), card_manifest
    )
    if json.loads(files.get("recipes.json", b"null")) != expected_recipes:
        raise RuntimeError(f"recipes.json in {exe.name} does not match this checkout")
    for src_rel, dst_name in LICENSE_SOURCES:
        src = repo_root / src_rel
        if src.is_file():
            files[f"licenses/{dst_name}"] = src.read_bytes()
        elif f"licenses/{dst_name}" not in files:
            raise RuntimeError(f"missing license file: {src}")

    if out_dir.exists():
        shutil.rmtree(out_dir)
    for rel, data in files.items():
        dst = out_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)

    check_file_against_spec(
        out_dir / "patch" / manifest.patch.filename, manifest.patch, label="patch"
    )
    _validate_recipes(repo_root, out_dir)
    return {
        "resources_dir": str(out_dir),
        "source_exe": str(exe),
        "file_count": len(files),
        "firmware_version": manifest.version,
        "build_id": f"0x{manifest.build_id:08X}",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Assemble and verify Tauri v2 bundled resources for Z8 ModFusion GUI v2."
    )
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output resources directory (default: <repo-root>/z8-modfusion-gui/src-tauri/resources)",
    )
    parser.add_argument(
        "--binaries-out",
        type=Path,
        default=None,
        help="Output Tauri binaries directory for FFmpeg sidecar (default: <repo-root>/z8-modfusion-gui/src-tauri/binaries)",
    )
    parser.add_argument("--patch", type=Path, default=None)
    parser.add_argument(
        "--allow-missing-manuals",
        action="store_true",
        help="Allow missing optional PDF manuals in manuals/ during local development.",
    )
    parser.add_argument(
        "--require-ffmpeg",
        action="store_true",
        help="Fail if slim Windows ffmpeg.exe is missing.",
    )
    parser.add_argument(
        "--from-exe",
        type=Path,
        default=None,
        help="Take resources from a released Windows single-file exe instead of local build "
        "inputs (card-assets/, manuals/, build/). The exe is read, never executed.",
    )
    parser.add_argument(
        "--pack-exe",
        type=Path,
        default=None,
        help="Base compiled Tauri exe to pack into a standalone single-file exe.",
    )
    parser.add_argument(
        "--pack-out",
        type=Path,
        default=None,
        help="Destination path for the standalone single-file exe.",
    )
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve()
    out_dir = args.out if args.out is not None else repo_root / DEFAULT_RESOURCES_REL
    binaries_out = (
        args.binaries_out
        if args.binaries_out is not None
        else repo_root / DEFAULT_BINARIES_REL
    )

    if args.pack_exe is not None:
        if args.pack_out is None:
            raise SystemExit("--pack-out is required when --pack-exe is provided")
        ffmpeg_exe = binaries_out / SIDECAR_FFMPEG_NAME
        summary = pack_single_exe(
            base_exe=args.pack_exe,
            resources_dir=out_dir,
            ffmpeg_exe=ffmpeg_exe,
            out_exe=args.pack_out,
        )
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    if args.from_exe is not None:
        summary = extract_resources_from_exe(
            repo_root=repo_root, exe=args.from_exe, out_dir=out_dir
        )
        print(json.dumps(summary, ensure_ascii=False))
        return 0

    summary = assemble_resources(
        repo_root=repo_root,
        out_dir=out_dir,
        binaries_out=binaries_out,
        patch_path=args.patch,
        allow_missing_manuals=args.allow_missing_manuals,
        require_ffmpeg=args.require_ffmpeg,
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
