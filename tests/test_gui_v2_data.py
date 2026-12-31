"""Tests for GUI v2 recipe validation, pruning, and Tauri v2 resource assembly."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATE_SCRIPT = REPO_ROOT / "scripts" / "validate_and_prune_recipes.py"
BUILD_DATA_SCRIPT = REPO_ROOT / "scripts" / "build_gui_data.py"
_ROOT_MANIFEST = json.loads(
    (REPO_ROOT / "release-manifest.json").read_text(encoding="utf-8")
)
PATCH_NAME = _ROOT_MANIFEST["patch"]["filename"]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_file(path: Path, data: bytes) -> tuple[int, str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return len(data), _sha256(data)


def _sample_recipes_env(tmp_path: Path, *, two_recipes: bool = False) -> tuple[Path, Path, Path]:
    assets_root = tmp_path / "resources"
    models_dir = assets_root / "assets" / "models"
    grain_sz, grain_sha = _write_file(assets_root / "assets" / "card" / "ZF_GRAIN.BIN", b"grain-bytes")
    m1_sz, m1_sha = _write_file(models_dir / "ipu" / "PCNNP700.BIN", b"model-700")
    m2_sz, m2_sha = _write_file(models_dir / "ipu" / "PCNNP744_V4.BIN", b"model-744-v4")
    m2_exp_sz, m2_exp_sha = _write_file(models_dir / "ipu" / "PCNNP744_V5_1.BIN", b"model-744-v5")
    # Unused model that should be pruned
    _write_file(models_dir / "ipu" / "UNUSED_MODEL.BIN", b"unused-bytes")
    _write_file(models_dir / "orphan_dir" / "DEAD.BIN", b"dead-bytes")

    recipes = [
        {
            "id": "stable-recommended",
            "name": "推荐稳定版",
            "short_description": "覆盖常规主体识别与对焦优化。",
            "badge": "默认推荐",
            "is_default": True,
            "is_experimental": False,
            "files": [
                {
                    "source": "assets/models/ipu/PCNNP700.BIN",
                    "target": "FWEXT/PCNNP700.BIN",
                    "sha256": m1_sha,
                    "size_bytes": m1_sz,
                    "kind": "replacement",
                },
                {
                    "source": "assets/models/ipu/PCNNP744_V4.BIN",
                    "target": "FWEXT/PCNNP744.BIN",
                    "sha256": m2_sha,
                    "size_bytes": m2_sz,
                    "kind": "replacement",
                },
            ],
            "camera_guidance": [
                {
                    "id": "strategy-switch",
                    "title": "开启策略开关",
                    "detail": "设定菜单 -> Z8 扩展设置 -> 对焦策略 -> 打开策略开关。",
                    "requires_reboot": False,
                }
            ],
        }
    ]
    if two_recipes:
        recipes.append(
            {
                "id": "experimental",
                "name": "实验版",
                "short_description": "含实验模型。",
                "badge": "实验",
                "is_default": False,
                "is_experimental": True,
                "files": [
                    {
                        "source": "assets/models/ipu/PCNNP700.BIN",
                        "target": "FWEXT/PCNNP700.BIN",
                        "sha256": m1_sha,
                        "size_bytes": m1_sz,
                        "kind": "replacement",
                    },
                    {
                        "source": "assets/models/ipu/PCNNP744_V5_1.BIN",
                        "target": "FWEXT/PCNNP744.BIN",
                        "sha256": m2_exp_sha,
                        "size_bytes": m2_exp_sz,
                        "kind": "replacement",
                    },
                ],
                "camera_guidance": [],
            }
        )

    payload = {
        "schema_version": 1,
        "baseline": {
            "camera": "Nikon Z8",
            "official_firmware": "C 3.11",
            "expected_filename": "Z_8_0311.bin",
            "expected_sha256": "a" * 64,
        },
        "common_assets": [
            {
                "id": "zf-grain",
                "source": "assets/card/ZF_GRAIN.BIN",
                "target": "FWEXT/ZF_GRAIN.BIN",
                "sha256": grain_sha,
                "size_bytes": grain_sz,
                "required": True,
            }
        ],
        "recipes": recipes,
    }
    recipes_json = assets_root / "recipes.json"
    recipes_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return recipes_json, assets_root, models_dir


def test_validate_and_prune_accepts_one_recipe_and_prunes_unused(tmp_path: Path):
    recipes_json, assets_root, models_dir = _sample_recipes_env(tmp_path, two_recipes=False)
    report_path = tmp_path / "report.json"

    # Dry-run first: must succeed and keep unused files intact
    dry = subprocess.run(
        [
            sys.executable,
            str(VALIDATE_SCRIPT),
            str(recipes_json),
            "--assets-root",
            str(assets_root),
            "--models-dir",
            str(models_dir),
            "--verify-hashes",
            "--json-report",
            str(report_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert (models_dir / "ipu" / "UNUSED_MODEL.BIN").exists()
    assert (models_dir / "ipu" / "PCNNP744_V5_1.BIN").exists()

    # Apply prune: deletes unreferenced models and empty directories
    applied = subprocess.run(
        [
            sys.executable,
            str(VALIDATE_SCRIPT),
            str(recipes_json),
            "--assets-root",
            str(assets_root),
            "--models-dir",
            str(models_dir),
            "--verify-hashes",
            "--apply",
            "--json-report",
            str(report_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert applied.returncode == 0, applied.stdout + applied.stderr
    assert (models_dir / "ipu" / "PCNNP700.BIN").exists()
    assert (models_dir / "ipu" / "PCNNP744_V4.BIN").exists()
    assert not (models_dir / "ipu" / "UNUSED_MODEL.BIN").exists()
    assert not (models_dir / "ipu" / "PCNNP744_V5_1.BIN").exists()
    assert not (models_dir / "orphan_dir").exists()
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["pruned"] is True
    assert report["errors"] == []
    assert len(report["unused_files"]) == 3


def test_validate_rejects_invalid_recipes(tmp_path: Path):
    recipes_json, assets_root, _models_dir = _sample_recipes_env(tmp_path, two_recipes=True)
    data = json.loads(recipes_json.read_text(encoding="utf-8"))

    # Path traversal in target
    bad_traversal = json.loads(json.dumps(data))
    bad_traversal["recipes"][0]["files"][0]["target"] = "../EVIL.BIN"
    recipes_json.write_text(json.dumps(bad_traversal), encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(VALIDATE_SCRIPT), str(recipes_json), "--assets-root", str(assets_root)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0

    # More than 2 recipes
    bad_cap = json.loads(json.dumps(data))
    third = json.loads(json.dumps(bad_cap["recipes"][1]))
    third["id"] = "third-recipe"
    bad_cap["recipes"].append(third)
    recipes_json.write_text(json.dumps(bad_cap), encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(VALIDATE_SCRIPT), str(recipes_json), "--assets-root", str(assets_root)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0

    # Two default recipes
    bad_defaults = json.loads(json.dumps(data))
    bad_defaults["recipes"][1]["is_default"] = True
    recipes_json.write_text(json.dumps(bad_defaults), encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(VALIDATE_SCRIPT), str(recipes_json), "--assets-root", str(assets_root)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0

    # Duplicate target inside same recipe
    bad_dup = json.loads(json.dumps(data))
    bad_dup["recipes"][0]["files"][1]["target"] = "FWEXT/PCNNP700.BIN"
    recipes_json.write_text(json.dumps(bad_dup), encoding="utf-8")
    res = subprocess.run(
        [sys.executable, str(VALIDATE_SCRIPT), str(recipes_json), "--assets-root", str(assets_root)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0


@pytest.mark.skipif(
    not (REPO_ROOT / "card-assets").is_dir()
    or not (REPO_ROOT / "build" / "aio-z8ext" / PATCH_NAME).is_file()
    or not (REPO_ROOT / "build" / "inputs" / "lut" / "NikonFirmwarePatch-v0.5.2-F-LUT.zip").is_file(),
    reason="local release/card-assets inputs not present",
)
def test_build_gui_data_assembles_pruned_tauri_resources(tmp_path: Path):
    out_resources = tmp_path / "resources"
    out_binaries = tmp_path / "binaries"

    res = subprocess.run(
        [
            sys.executable,
            str(BUILD_DATA_SCRIPT),
            "--repo-root",
            str(REPO_ROOT),
            "--out",
            str(out_resources),
            "--binaries-out",
            str(out_binaries),
            "--allow-missing-manuals",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr

    recipes_path = out_resources / "recipes.json"
    assert recipes_path.is_file()
    recipes_data = json.loads(recipes_path.read_text(encoding="utf-8"))
    assert recipes_data["schema_version"] == 1
    assert len(recipes_data["recipes"]) == 2
    default_recipe = recipes_data["recipes"][0]
    exp_recipe = recipes_data["recipes"][1]
    assert default_recipe["id"] == "stable-recommended"
    assert default_recipe["is_default"] is True
    assert default_recipe["is_experimental"] is False
    assert len(default_recipe["files"]) == 14
    assert exp_recipe["id"] == "experimental-preview"
    assert exp_recipe["is_default"] is False
    assert exp_recipe["is_experimental"] is True
    assert len(exp_recipe["files"]) == 14
    diff = [
        (a["target"], a["source"], b["source"])
        for a, b in zip(default_recipe["files"], exp_recipe["files"])
        if a != b
    ]
    assert diff == [
        ("FWEXT/PCNNP750.BIN", "assets/models/ipu/PCNNP750.BIN", "assets/models/ipu/PCNNP750_CAL.BIN")
    ]

    # Verify pruning: only the 15 referenced model files (14 default + PCNNP750_CAL) exist under assets/models/
    model_files = sorted(p for p in (out_resources / "assets" / "models").rglob("*") if p.is_file())
    assert len(model_files) == 15

    # Common asset ZF_GRAIN.BIN present
    assert (out_resources / "assets" / "card" / "ZF_GRAIN.BIN").is_file()

    # Patch & release-manifest present
    assert (out_resources / "release-manifest.json").is_file()
    assert (out_resources / "patch" / PATCH_NAME).is_file()

    # Companion HTML tools verified (upstream natively prioritizes FWEXT)
    slot_html = (out_resources / "tools" / "Nikon-Slot-Manager.html").read_bytes()
    assert b"FWEXT" in slot_html
    assert (out_resources / "tools" / "LUT-to-NP3.html").is_file()
    assert (out_resources / "docs" / "NikonFirmwarePatch-v0.5.2-F-LUT.zip").is_file()

    # No Qt/PySide6/Sarasa font licenses bundled; includes lut-to-np3 & spaf
    license_names = {p.name for p in (out_resources / "licenses").iterdir()}
    assert "LICENSE" in license_names
    assert "z8-extended-NOTICE.md" in license_names
    assert "z8ui-LICENSE" in license_names
    assert "z8ui-NOTICE.md" in license_names
    assert "lvgl-LICENSE" in license_names
    assert "expeed7-models-LICENSE.txt" in license_names
    assert "LGPL-2.1.txt" in license_names
    assert "lut-to-np3-LICENSE" in license_names
    assert "lut-to-np3-NOTICE.md" in license_names
    assert "spaf-LICENSE" in license_names
    assert "Sarasa-OFL-1.1.txt" not in license_names
    assert "LGPL-3.0.txt" not in license_names
    assert not (out_resources / "fonts").exists()

    # Validator exits 0 with zero unused models
    val = subprocess.run(
        [
            sys.executable,
            str(VALIDATE_SCRIPT),
            str(recipes_path),
            "--assets-root",
            str(out_resources),
            "--models-dir",
            str(out_resources / "assets" / "models"),
            "--verify-hashes",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert val.returncode == 0, val.stdout + val.stderr

    # Slim FFmpeg sidecar copied if built
    if (REPO_ROOT / "build" / "ffmpeg-slim" / "win64" / "ffmpeg.exe").is_file():
        assert (out_binaries / "ffmpeg-x86_64-pc-windows-msvc.exe").is_file()


def test_pack_single_exe_appends_verified_footer(tmp_path: Path):
    base_exe = tmp_path / "base.exe"
    base_exe.write_bytes(b"MZ-fake-pe-header-content")
    res_dir = tmp_path / "resources"
    (res_dir / "assets").mkdir(parents=True)
    (res_dir / "recipes.json").write_text('{"schema_version":1}', encoding="utf-8")
    (res_dir / "assets" / "sample.bin").write_bytes(b"sample-bytes")
    bins_dir = tmp_path / "binaries"
    bins_dir.mkdir()
    (bins_dir / "ffmpeg-x86_64-pc-windows-msvc.exe").write_bytes(b"fake-ffmpeg")
    out_exe = tmp_path / "standalone.exe"

    res = subprocess.run(
        [
            sys.executable,
            str(BUILD_DATA_SCRIPT),
            "--out",
            str(res_dir),
            "--binaries-out",
            str(bins_dir),
            "--pack-exe",
            str(base_exe),
            "--pack-out",
            str(out_exe),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    meta = json.loads(res.stdout)
    assert meta["entry_count"] == 3
    blob = out_exe.read_bytes()
    assert blob.startswith(b"MZ-fake-pe-header-content")
    assert blob[-8:] == b"Z8MFOOT1"
    assert len(blob) == meta["total_bytes"]


def _pack_fake_exe(tmp_path: Path, manifest: bytes) -> Path:
    import scripts_build_gui_data as mod

    res_dir = tmp_path / "resources"
    (res_dir / "docs").mkdir(parents=True)
    (res_dir / "recipes.json").write_bytes(b'{"schema_version":1}')
    (res_dir / "release-manifest.json").write_bytes(manifest)
    (res_dir / "docs" / "a.pdf").write_bytes(b"pdf")
    for name in ("base.exe", "ffmpeg.exe"):
        (tmp_path / name).write_bytes(name.encode())
    out_exe = tmp_path / "standalone.exe"
    mod.pack_single_exe(
        base_exe=tmp_path / "base.exe",
        resources_dir=res_dir,
        ffmpeg_exe=tmp_path / "ffmpeg.exe",
        out_exe=out_exe,
    )
    return out_exe


@pytest.fixture
def build_gui_data(monkeypatch: pytest.MonkeyPatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("scripts_build_gui_data", BUILD_DATA_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "scripts_build_gui_data", module)
    spec.loader.exec_module(module)
    return module


def test_packed_entries_round_trip_and_reject_tampering(tmp_path: Path, build_gui_data):
    exe = _pack_fake_exe(tmp_path, b"{}")
    entries = dict(build_gui_data._read_packed_entries(exe))
    assert entries == {
        "resources/docs/a.pdf": b"pdf",
        "resources/recipes.json": b'{"schema_version":1}',
        "resources/release-manifest.json": b"{}",
        "ffmpeg.exe": b"ffmpeg.exe",
    }

    blob = bytearray(exe.read_bytes())
    blob[len(b"base.exe") + 5] ^= 0xFF
    exe.write_bytes(bytes(blob))
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        build_gui_data._read_packed_entries(exe)


def test_from_exe_rejects_other_release_and_keeps_output(tmp_path: Path, build_gui_data):
    exe = _pack_fake_exe(tmp_path, b'{"other": "release"}')
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(RuntimeError, match="different release-manifest.json"):
        build_gui_data.extract_resources_from_exe(repo_root=REPO_ROOT, exe=exe, out_dir=out_dir)
    assert (out_dir / "keep.txt").is_file()
