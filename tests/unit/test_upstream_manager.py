"""Unit tests for Stage 3: Upstream Dependency Manager & integrity verification."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
import yaml

from framework.core.artifacts import EvidenceStatus, LicenseStatus
from framework.core.ids import sha256_bytes
from framework.upstream import (
    CONTROLLED_SUBPROCESS_ENV,
    LockedAsset,
    LockedUpstream,
    UpstreamError,
    UpstreamIntegrityError,
    UpstreamManager,
    isolated_work_dir,
    toolchain_snapshot,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _git(cwd: Path, *args: str) -> str:
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(cwd),
        "LC_ALL": "C",
        "TZ": "UTC",
        "GIT_AUTHOR_NAME": "ModFusion Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "ModFusion Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return proc.stdout.strip()


def _init_temp_git_repo(repo_dir: Path, files: dict[str, str]) -> str:
    repo_dir.mkdir(parents=True, exist_ok=True)
    _git(repo_dir, "init")
    for rel, content in files.items():
        fpath = repo_dir / rel
        fpath.parent.mkdir(parents=True, exist_ok=True)
        fpath.write_text(content, encoding="utf-8")
    _git(repo_dir, "add", ".")
    _git(repo_dir, "commit", "-m", "initial test commit")
    return _git(repo_dir, "rev-parse", "HEAD")


# ---------------------------------------------------------------------------
# 1. Real Repository Submodules, Assets, Toolchain Snapshot
# ---------------------------------------------------------------------------


def test_real_upstreams_load_and_verify_all_10_submodules() -> None:
    mgr = UpstreamManager(REPO_ROOT)

    upstreams = mgr.list_upstreams()
    assert len(upstreams) == 10
    assert {u.id for u in upstreams} == {
        "fenestra_z8",
        "nikon_firmware_patch",
        "z8_single_point_subject_detection",
        "z8_card_wav",
        "expeed7_models",
        "z8_qemu_ycx81",
        "nikon_fw_key_tool",
        "z8_qemu",
        "nikon_slot_manager",
        "lut_to_np3",
    }

    fenestra = mgr.get_upstream("fenestra_z8")
    assert fenestra.commit == "c027a6b64e8c37a64be4e6976674aace52ad90f4"
    assert fenestra.tag == "v71.7-r32"
    assert fenestra.redistribution_status == LicenseStatus.REDISTRIBUTABLE_WITH_CONDITIONS

    reg_fenestra = mgr.get_registry_entry("fenestra_z8")
    assert "fenestra.pure_el1" in reg_fenestra.provided_capabilities
    assert "nfp.video_recording" in reg_fenestra.embedded_capabilities
    assert reg_fenestra.verification_status == EvidenceStatus.PARTIALLY_VERIFIED

    versions = mgr.list_available_versions()
    assert versions["baseline"]["target_firmware_version"] == "05.01.p1"
    assert len(versions["upstreams"]) == 10
    assert len(versions["assets"]) == 6
    assert versions["upstreams"]["nikon_firmware_patch"]["tag"] == "v0.5.1"

    for up in upstreams:
        res = mgr.verify_upstream(up.id, check_worktree=True)
        assert res.passed, f"{up.id} failed verification: {res.reason}"
        assert res.status == EvidenceStatus.VERIFIED
        assert res.actual_commit == up.commit
        assert res.worktree_clean is True
        assert res.dirty_entries == ()


def test_real_assets_sha256_and_verify_all() -> None:
    mgr = UpstreamManager(REPO_ROOT)

    required_present_assets = (
        "nfp_v051_toolkit",
        "nfp_v051_f_lut",
        "stock_z8_c311_package",
        "stock_z8_c311_main",
        "z8_qemu_binary",
    )
    for asset_id in required_present_assets:
        res = mgr.verify_asset(asset_id)
        assert res.passed, f"asset {asset_id} failed: {res.reason}"
        assert res.status == EvidenceStatus.VERIFIED
        assert res.actual_sha256 == res.expected_sha256
        assert res.actual_size == res.expected_size

    report = mgr.verify_all(check_assets=True, allow_missing_host_only=True)
    assert report.passed is True
    assert report.failures == ()
    assert len(report.upstream_results) == 10
    assert len(report.asset_results) == 6

    host_res = report.asset_results["host_font_msyh"]
    if not Path("/mnt/c/Windows/Fonts/msyh.ttc").is_file():
        assert host_res.status == EvidenceStatus.BLOCKED
        assert host_res.status != EvidenceStatus.VERIFIED
        assert any("host_font_msyh" in w for w in report.warnings)

    report_dict = report.to_dict()
    assert report_dict["passed"] is True
    assert report_dict["upstream_count"] == 10
    assert report_dict["asset_count"] == 6


def test_real_toolchain_snapshot_and_isolated_work_dir(tmp_path: Path) -> None:
    snap = UpstreamManager.toolchain_snapshot(REPO_ROOT)
    assert snap["python_version"]
    assert snap["controlled_env"] == CONTROLLED_SUBPROCESS_ENV
    assert snap["controlled_env"] == {
        "LC_ALL": "C",
        "TZ": "UTC",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for llvm_name in ("llvm-18.1.8-noble", "llvm-21.1.8-ubuntu", "llvm-19.1.7"):
        assert llvm_name in snap["llvm_toolchains"]
        assert snap["llvm_toolchains"][llvm_name]["exists"] is True
        assert snap["llvm_toolchains"][llvm_name]["clang_exists"] is True

    assert snap["z8_qemu"]["exists"] is True
    assert snap["z8_qemu"]["size"] == 126141800
    assert (
        snap["z8_qemu"]["sha256"]
        == "0d388fde88cd6a8684ad6c5ad353f8ff3e5c6091529456161d1936f9c92f0c22"
    )
    assert snap == toolchain_snapshot(REPO_ROOT)

    work = UpstreamManager.isolated_work_dir(tmp_path, "fenestra_z8", "run-001")
    assert work.is_dir()
    assert work == (tmp_path / "build" / "work" / "fenestra_z8" / "run-001").resolve()
    assert not work.is_relative_to((tmp_path / "refs").resolve())

    with pytest.raises(UpstreamIntegrityError):
        isolated_work_dir(tmp_path, "../refs/evil", "run-001")
    with pytest.raises(UpstreamIntegrityError):
        isolated_work_dir(tmp_path, "fenestra_z8", "../../refs")


# ---------------------------------------------------------------------------
# 2. Negative Tests on Synthetic Git Repositories & Assets
# ---------------------------------------------------------------------------


def _write_synthetic_lock(
    workspace: Path,
    *,
    upstreams: list[dict[str, object]],
    assets: list[dict[str, object]] | None = None,
) -> Path:
    up_dir = workspace / "upstreams"
    up_dir.mkdir(parents=True, exist_ok=True)
    lock_path = up_dir / "upstreams.lock.yaml"
    lock_data = {
        "schema": "modfusion-upstreams-lock/v1",
        "baseline": {"name": "synthetic-test"},
        "upstreams": upstreams,
        "assets": assets or [],
    }
    lock_path.write_text(yaml.safe_dump(lock_data, sort_keys=False), encoding="utf-8")
    return lock_path


def test_negative_wrong_commit_dirty_tracked_and_pycache_detection(tmp_path: Path) -> None:
    repo_dir = tmp_path / "refs" / "demo_upstream"
    commit_a = _init_temp_git_repo(
        repo_dir,
        {
            ".gitignore": "__pycache__/\n*.pyc\n",
            "tool.py": "VALUE = 1\n",
        },
    )

    _write_synthetic_lock(
        tmp_path,
        upstreams=[
            {
                "id": "demo_upstream",
                "path": "refs/demo_upstream",
                "url": "https://example.invalid/demo.git",
                "commit": commit_a,
                "category": "firmware_modifying_upstream",
                "license": "GPL-3.0-only",
                "redistribution_status": "REDISTRIBUTABLE_WITH_CONDITIONS",
            }
        ],
    )
    mgr = UpstreamManager(tmp_path)

    # Clean repo passes initially
    ok_res = mgr.verify_upstream("demo_upstream")
    assert ok_res.passed is True
    assert ok_res.status == EvidenceStatus.VERIFIED

    # 1. Wrong commit SHA (new commit on HEAD)
    (repo_dir / "tool.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(repo_dir, "add", "tool.py")
    _git(repo_dir, "commit", "-m", "advance head")
    bad_commit_res = mgr.verify_upstream("demo_upstream")
    assert bad_commit_res.passed is False
    assert bad_commit_res.status == EvidenceStatus.INVALID
    assert bad_commit_res.actual_commit != commit_a

    # Reset back to pinned commit_a
    _git(repo_dir, "reset", "--hard", commit_a)
    assert mgr.verify_upstream("demo_upstream").passed is True

    # 2. Dirty tracked file
    (repo_dir / "tool.py").write_text("VALUE = 999\n", encoding="utf-8")
    dirty_res = mgr.verify_upstream("demo_upstream")
    assert dirty_res.passed is False
    assert dirty_res.status == EvidenceStatus.INVALID
    assert dirty_res.worktree_clean is False
    assert any("tool.py" in entry for entry in dirty_res.dirty_entries)

    # Restore tracked file
    _git(repo_dir, "checkout", "--", "tool.py")
    assert mgr.verify_upstream("demo_upstream").passed is True

    # 3. Untracked `__pycache__` pollution (even though gitignored!)
    pycache_dir = repo_dir / "__pycache__"
    pycache_dir.mkdir()
    (pycache_dir / "tool.cpython-312.pyc").write_bytes(b"\x00\x01\x02\x03")
    pyc_res = mgr.verify_upstream("demo_upstream")
    assert pyc_res.passed is False
    assert pyc_res.status == EvidenceStatus.INVALID
    assert pyc_res.worktree_clean is False
    assert any("__pycache__" in entry for entry in pyc_res.dirty_entries)

    # 4. Missing upstream directory
    _write_synthetic_lock(
        tmp_path,
        upstreams=[
            {
                "id": "missing_upstream",
                "path": "refs/does_not_exist",
                "url": "https://example.invalid/missing.git",
                "commit": commit_a,
                "redistribution_status": "INTERNAL_ONLY",
            }
        ],
    )
    mgr_missing = UpstreamManager(tmp_path)
    missing_res = mgr_missing.verify_upstream("missing_upstream")
    assert missing_res.passed is False
    assert missing_res.status == EvidenceStatus.INVALID


def test_negative_corrupted_asset_and_blocked_host_font(tmp_path: Path) -> None:
    asset_file = tmp_path / "build" / "inputs" / "payload.bin"
    asset_file.parent.mkdir(parents=True, exist_ok=True)
    good_bytes = b"MODFUSION-TEST-PAYLOAD"
    asset_file.write_bytes(good_bytes)
    good_sha = sha256_bytes(good_bytes)

    _write_synthetic_lock(
        tmp_path,
        upstreams=[],
        assets=[
            {
                "id": "test_payload",
                "name": "payload.bin",
                "role": "firmware_patch_toolkit",
                "upstream_id": None,
                "path": "build/inputs/payload.bin",
                "size": len(good_bytes),
                "sha256": good_sha,
                "license": "GPL-3.0-only",
                "redistribution_status": "REDISTRIBUTABLE_WITH_CONDITIONS",
            },
            {
                "id": "host_font_msyh",
                "name": "msyh.ttc",
                "role": "fenestra_stage3_font",
                "upstream_id": "fenestra_z8",
                "path": "/mnt/nonexistent_sandbox_fonts/msyh.ttc",
                "size": 19704352,
                "sha256": "d79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f",
                "license": "Microsoft Proprietary (Windows host build input only)",
                "redistribution_status": "INTERNAL_ONLY",
            },
        ],
    )
    mgr = UpstreamManager(tmp_path)
    assert mgr.verify_asset("test_payload").status == EvidenceStatus.VERIFIED

    # Inaccessible host font MUST be marked BLOCKED, NEVER VERIFIED
    blocked_tol = mgr.verify_asset("host_font_msyh", allow_missing_host_only=True)
    assert blocked_tol.status == EvidenceStatus.BLOCKED
    assert blocked_tol.status != EvidenceStatus.VERIFIED
    assert blocked_tol.passed is True
    assert blocked_tol.warnings

    blocked_strict = mgr.verify_asset("host_font_msyh", allow_missing_host_only=False)
    assert blocked_strict.status == EvidenceStatus.BLOCKED
    assert blocked_strict.passed is False

    strict_report = mgr.verify_all(check_assets=True, allow_missing_host_only=False)
    assert strict_report.passed is False
    assert any("host_font_msyh" in f for f in strict_report.failures)

    # Corrupt asset bytes -> must fail SHA-256 verification
    asset_file.write_bytes(b"TAMPERED-TEST-PAYLOAD!")
    corrupt_res = mgr.verify_asset("test_payload")
    assert corrupt_res.passed is False
    assert corrupt_res.status == EvidenceStatus.INVALID
    assert corrupt_res.actual_sha256 != good_sha

    report = mgr.verify_all(check_assets=True, allow_missing_host_only=True)
    assert report.passed is False
    assert any("test_payload" in f for f in report.failures)

    with pytest.raises(UpstreamError):
        mgr.get_upstream("nonexistent")
    with pytest.raises(UpstreamError):
        mgr.get_asset("nonexistent")
    with pytest.raises(ValueError):
        LockedUpstream(id="x", path="refs/x", url="", commit="not-a-hex-sha")
    with pytest.raises(ValueError):
        LockedAsset(
            id="x",
            name="x",
            role="r",
            upstream_id=None,
            path="x.bin",
            size=1,
            sha256="0" * 64,
        )
