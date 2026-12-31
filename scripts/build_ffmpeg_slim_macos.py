#!/usr/bin/env python3
"""Build the minimal macOS FFmpeg binary bundled in Z8 ModFusion.app.

Uses the same pinned FFmpeg source and feature set as build_ffmpeg_slim.py (audio decoding
only, LGPL-2.1-or-later), compiled natively with the Xcode command line tools for the host
architecture. Output: build/ffmpeg-slim/macos-<arch>/ffmpeg plus manifest.json.

    python3 scripts/build_ffmpeg_slim_macos.py [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_ffmpeg_slim import (
    FEATURE_FLAGS,
    FFMPEG_SOURCE_SHA256,
    FFMPEG_SOURCE_URL,
    FFMPEG_VERSION,
    _run,
    download_verified,
    sha256_file,
)

MACOS_MIN_VERSION = "11.0"
MANIFEST_SCHEMA = "z8aio-ffmpeg-slim-macos/v1"


def configure_flags(arch: str) -> list[str]:
    target = f"-arch {arch} -mmacosx-version-min={MACOS_MIN_VERSION}"
    return [
        "--prefix=/opt/ffmpeg-slim",
        "--cc=clang",
        f"--arch={arch}",
        *FEATURE_FLAGS,
        f"--extra-cflags=-O2 {target}",
        f"--extra-ldflags={target}",
    ]


def check_system_libraries_only(binary: Path) -> None:
    """The app must not depend on Homebrew or other locally installed libraries."""
    listing = subprocess.run(
        ["otool", "-L", str(binary)], capture_output=True, text=True, check=True
    ).stdout
    foreign = [
        line.split()[0]
        for line in listing.splitlines()[1:]
        if not line.strip().startswith(("/usr/lib/", "/System/Library/"))
    ]
    if foreign:
        raise RuntimeError(f"FFmpeg 链接了系统以外的库：{'、'.join(foreign)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建精简的 macOS FFmpeg 可执行文件")
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--force", action="store_true", help="忽略已有产物，强制重新编译")
    args = parser.parse_args(argv)

    if sys.platform != "darwin":
        raise RuntimeError("该脚本只能在 macOS 上运行")
    for tool in ("clang", "make", "strip", "codesign", "otool"):
        if shutil.which(tool) is None:
            raise RuntimeError(f"缺少 {tool}，请先运行 xcode-select --install")

    arch = platform.machine()
    flags = configure_flags(arch)
    compiler = subprocess.run(
        ["clang", "--version"], capture_output=True, text=True, check=True
    ).stdout.splitlines()[0]
    signature = hashlib.sha256(
        json.dumps([FFMPEG_SOURCE_SHA256, compiler, flags]).encode("utf-8")
    ).hexdigest()

    build_root = args.repo_root.resolve() / "build" / "ffmpeg-slim"
    output_dir = build_root / f"macos-{arch}"
    output_path = output_dir / "ffmpeg"
    manifest_path = output_dir / "manifest.json"
    if not args.force and output_path.is_file() and manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("signature") == signature and manifest.get(
            "binary_sha256"
        ) == sha256_file(output_path):
            print(f"FFmpeg 精简构建已是最新：{output_path}")
            return 0

    archive = download_verified(
        FFMPEG_SOURCE_URL,
        build_root / "cache" / f"ffmpeg-{FFMPEG_VERSION}.tar.xz",
        FFMPEG_SOURCE_SHA256,
    )
    env = {**os.environ, "LC_ALL": "C"}
    with tempfile.TemporaryDirectory(prefix="z8aio-ffmpeg-slim-") as tmp:
        work_dir = Path(tmp)
        with tarfile.open(archive, "r:xz") as tar:
            tar.extractall(work_dir / "src", filter="data")
        build_dir = work_dir / "build"
        build_dir.mkdir()
        print(f"configuring minimal FFmpeg {FFMPEG_VERSION} ({arch})")
        _run(
            [str(work_dir / "src" / f"ffmpeg-{FFMPEG_VERSION}" / "configure"), *flags],
            cwd=build_dir,
            env=env,
            log_path=work_dir / "configure.log",
        )
        print("building minimal FFmpeg")
        _run(
            ["make", f"-j{os.cpu_count() or 1}", "ffmpeg"],
            cwd=build_dir,
            env=env,
            log_path=work_dir / "make.log",
        )
        built = build_dir / "ffmpeg"
        check_system_libraries_only(built)
        subprocess.run(["strip", str(built)], check=True)
        # strip invalidates the linker's ad-hoc signature, which arm64 requires to run.
        subprocess.run(["codesign", "--force", "--sign", "-", str(built)], check=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(built, output_path)

    manifest = {
        "schema": MANIFEST_SCHEMA,
        "signature": signature,
        "ffmpeg_version": FFMPEG_VERSION,
        "license": "LGPL-2.1-or-later",
        "source_url": FFMPEG_SOURCE_URL,
        "source_sha256": FFMPEG_SOURCE_SHA256,
        "compiler_version": compiler,
        "configure_flags": flags,
        "binary_size": output_path.stat().st_size,
        "binary_sha256": sha256_file(output_path),
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"FFmpeg 精简构建完成：{output_path}（{manifest['binary_size']} 字节）")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
