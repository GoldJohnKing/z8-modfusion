#!/usr/bin/env python3
"""Build the minimal Windows FFmpeg binary used by the GUI audio importer.

The build is reproducible from pinned FFmpeg 9.0.2 sources and the
LLVM-MinGW toolchain under tools/mingw-w64. Only the demuxers, decoders,
parsers, protocols and output components needed to extract audio from common
audio and video files are enabled. Video decoding, filters unrelated to audio
resampling, networking, hardware acceleration and external libraries are
disabled, which also keeps the result under LGPL-2.1-or-later.

Run in WSL/Linux:

    python3 scripts/build_ffmpeg_slim.py
    python3 scripts/build_ffmpeg_slim.py --force

The binary is written to build/ffmpeg-slim/win64/ffmpeg.exe with a manifest in
build/ffmpeg-slim/manifest.json. build_gui_exe.ps1 calls this script before
Nuitka so every release build rebuilds or verifies the same binary.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

FFMPEG_VERSION = "9.0.2"
FFMPEG_SOURCE_URL = "https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz"
FFMPEG_SOURCE_SHA256 = (
    "8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e"
)
TOOLCHAIN_RELEASE = "llvm-mingw-20261202-ucrt-ubuntu-22.04-x86_64"
TOOLCHAIN_SHA256 = (
    "a6e2251b0e80035795726afe6b8f5be7c095826ff28434188ce18c4b82f0802b"
)
SCRIPT_VERSION = 1
TOOLCHAIN_REL = Path("tools/mingw-w64")
CROSS_PREFIX = "x86_64-w64-mingw32-"
MANIFEST_SCHEMA = "z8aio-ffmpeg-slim/v1"

DEMUXERS = (
    "mov,matroska,webm,avi,mpegts,mpegps,flv,ogg,flac,mp3,aac,ac3,"
    "eac3,asf,wav,aiff,w64,caf,wv,ape,tak,dts,mlp,truehd"
)
DECODERS = (
    "aac,aac_fixed,aac_latm,alac,mp1,mp2,mp3,mp3float,flac,opus,vorbis,"
    "wmav1,wmav2,wmapro,wmalossless,ac3,ac3_fixed,eac3,dca,truehd,mlp,"
    "pcm_s16le,pcm_s16be,pcm_s24le,pcm_s24be,pcm_s32le,pcm_s32be,"
    "pcm_f32le,pcm_f32be,pcm_f64le,pcm_f64be,pcm_u8,pcm_alaw,pcm_mulaw,"
    "pcm_s16le_planar,pcm_s24le_planar,pcm_s32le_planar"
)
PARSERS = "aac,aac_latm,ac3,flac,mpegaudio,opus,vorbis,dca,mlp,tak"

# The output is decoded to raw float32 little-endian PCM through stdout/pipe.
# aresample is required by the ffmpeg CLI for sample-rate and format
# conversion; the other filters enabled automatically by --enable-ffmpeg are
# enough to pass audio through to the pcm_f32le muxer.
CONFIGURE_FLAGS = [
    "--prefix=/opt/ffmpeg-slim",
    "--target-os=mingw32",
    "--arch=x86_64",
    f"--cross-prefix={CROSS_PREFIX}",
    f"--cc={CROSS_PREFIX}clang",
    f"--cxx={CROSS_PREFIX}clang++",
    f"--ar={CROSS_PREFIX}ar",
    f"--ranlib={CROSS_PREFIX}ranlib",
    f"--strip={CROSS_PREFIX}strip",
    f"--nm={CROSS_PREFIX}nm",
    f"--windres={CROSS_PREFIX}windres",
    "--disable-everything",
    "--disable-doc",
    "--disable-debug",
    "--disable-network",
    "--disable-autodetect",
    "--disable-x86asm",
    "--disable-avdevice",
    "--enable-ffmpeg",
    "--disable-ffprobe",
    "--disable-ffplay",
    "--enable-protocol=file,pipe",
    f"--enable-demuxer={DEMUXERS}",
    f"--enable-decoder={DECODERS}",
    f"--enable-parser={PARSERS}",
    "--enable-filter=aresample",
    "--enable-encoder=pcm_f32le",
    "--enable-muxer=pcm_f32le",
    "--enable-bsf=null,aac_adtstoasc",
    "--extra-cflags=-O2",
    "--extra-ldflags=-s",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(url: str, destination: Path, expected_sha256: str) -> Path:
    if destination.is_file() and sha256_file(destination) == expected_sha256:
        print(f"using cached {destination}")
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_path = destination.with_suffix(destination.suffix + ".part")
    temp_path.unlink(missing_ok=True)
    print(f"downloading {url}")
    with urllib.request.urlopen(url, timeout=120) as response, temp_path.open(
        "wb"
    ) as output:
        shutil.copyfileobj(response, output, length=1 << 20)
    actual = sha256_file(temp_path)
    if actual != expected_sha256:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"下载的 {destination.name} SHA-256 不符：实际 {actual}，期望 {expected_sha256}"
        )
    os.replace(temp_path, destination)
    return destination


def _run(command: list[str], *, cwd: Path, env: dict[str, str], log_path: Path) -> None:
    completed = subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    log_path.write_text(completed.stdout, encoding="utf-8")
    if completed.returncode != 0:
        tail = "\n".join(completed.stdout.splitlines()[-60:])
        raise RuntimeError(
            f"命令执行失败（退出码 {completed.returncode}）：{' '.join(command)}\n{tail}"
        )


def _compiler_version(toolchain_bin: Path, env: dict[str, str]) -> str:
    clang = toolchain_bin / f"{CROSS_PREFIX}clang"
    completed = subprocess.run(
        [str(clang), "--version"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        errors="replace",
        check=True,
    )
    return completed.stdout.splitlines()[0].strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="构建精简的 Windows FFmpeg 9.0.2 可执行文件")
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="仓库根目录（默认脚本所在目录的上一级）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="忽略已有产物，强制重新编译",
    )
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve()

    if sys.platform == "win32":
        raise RuntimeError(
            "该交叉编译脚本需要在 WSL/Linux 中运行，由 build_gui_exe.ps1 自动通过 WSL 调用"
        )

    toolchain_bin = repo_root / TOOLCHAIN_REL / "bin"
    required_tools = (
        f"{CROSS_PREFIX}clang",
        f"{CROSS_PREFIX}clang++",
        f"{CROSS_PREFIX}ar",
        f"{CROSS_PREFIX}ranlib",
        f"{CROSS_PREFIX}strip",
        f"{CROSS_PREFIX}nm",
        f"{CROSS_PREFIX}windres",
    )
    missing = [
        name
        for name in required_tools
        if not (toolchain_bin / name).is_file()
    ]
    if missing:
        raise RuntimeError(
            "缺少 LLVM-MinGW 工具链："
            + "、".join(str(toolchain_bin / name) for name in missing)
            + f"（安装 {TOOLCHAIN_RELEASE} 到 {TOOLCHAIN_REL}）"
        )
    for host_tool in ("make", "gcc"):
        if shutil.which(host_tool) is None:
            raise RuntimeError(f"缺少主机编译工具：{host_tool}")

    env = dict(os.environ)
    env["PATH"] = f"{toolchain_bin}{os.pathsep}{env.get('PATH', '')}"
    env["LC_ALL"] = "C"
    compiler_version = _compiler_version(toolchain_bin, env)
    signature_payload = {
        "script_version": SCRIPT_VERSION,
        "ffmpeg_version": FFMPEG_VERSION,
        "source_url": FFMPEG_SOURCE_URL,
        "source_sha256": FFMPEG_SOURCE_SHA256,
        "toolchain_release": TOOLCHAIN_RELEASE,
        "compiler_version": compiler_version,
        "configure_flags": CONFIGURE_FLAGS,
    }
    signature = hashlib.sha256(
        json.dumps(signature_payload, sort_keys=True).encode("utf-8")
    ).hexdigest()

    build_root = repo_root / "build" / "ffmpeg-slim"
    output_dir = build_root / "win64"
    output_path = output_dir / "ffmpeg.exe"
    manifest_path = build_root / "manifest.json"
    if not args.force and output_path.is_file() and manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            manifest = None
        if (
            isinstance(manifest, dict)
            and manifest.get("signature") == signature
            and manifest.get("binary_size") == output_path.stat().st_size
            and manifest.get("binary_sha256") == sha256_file(output_path)
        ):
            print(
                f"FFmpeg 精简构建已是最新：{output_path}"
                f"（{manifest['binary_size']} 字节，SHA-256 {manifest['binary_sha256']}）"
            )
            return 0

    cache_dir = build_root / "cache"
    archive = download_verified(
        FFMPEG_SOURCE_URL,
        cache_dir / f"ffmpeg-{FFMPEG_VERSION}.tar.xz",
        FFMPEG_SOURCE_SHA256,
    )
    # 在 Linux 临时目录解压和编译，避免在 Windows 挂载盘上做大量小文件 IO；
    # 产物和清单仍写回仓库 build/ffmpeg-slim。
    work_dir = Path(tempfile.mkdtemp(prefix="z8aio-ffmpeg-slim-"))
    source_root = work_dir / "src"
    source_root.mkdir(parents=True)
    print(f"extracting {archive.name}")
    with tarfile.open(archive, "r:xz") as tar:
        tar.extractall(source_root, filter="data")
    source_dir = source_root / f"ffmpeg-{FFMPEG_VERSION}"
    build_dir = work_dir / "build"
    build_dir.mkdir()
    configure = source_dir / "configure"
    if not configure.is_file():
        raise RuntimeError(f"FFmpeg 源码目录缺少 configure：{source_dir}")

    print("configuring minimal FFmpeg 9.0.2")
    _run(
        [str(configure), *CONFIGURE_FLAGS],
        cwd=build_dir,
        env=env,
        log_path=work_dir / "configure.log",
    )
    print("building minimal FFmpeg 9.0.2")
    jobs = str(max(1, os.cpu_count() or 1))
    _run(
        ["make", f"-j{jobs}", "ffmpeg.exe"],
        cwd=build_dir,
        env=env,
        log_path=work_dir / "make.log",
    )
    built_exe = build_dir / "ffmpeg.exe"
    if not built_exe.is_file():
        raise RuntimeError(f"构建结束但没有找到 {built_exe}")
    _run(
        [f"{CROSS_PREFIX}strip", "--strip-all", str(built_exe)],
        cwd=build_dir,
        env=env,
        log_path=work_dir / "strip.log",
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    temp_output = output_dir / "ffmpeg.exe.tmp"
    shutil.copy2(built_exe, temp_output)
    os.replace(temp_output, output_path)
    binary_sha256 = sha256_file(output_path)
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "signature": signature,
        "ffmpeg_version": FFMPEG_VERSION,
        "license": "LGPL-2.1-or-later",
        "source_url": FFMPEG_SOURCE_URL,
        "source_sha256": FFMPEG_SOURCE_SHA256,
        "toolchain_release": TOOLCHAIN_RELEASE,
        "toolchain_sha256": TOOLCHAIN_SHA256,
        "compiler_version": compiler_version,
        "configure_flags": CONFIGURE_FLAGS,
        "binary_name": "ffmpeg-win-x86_64-v9.0.2.exe",
        "binary_size": output_path.stat().st_size,
        "binary_sha256": binary_sha256,
    }
    temp_manifest = manifest_path.with_suffix(".json.tmp")
    temp_manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temp_manifest, manifest_path)
    shutil.rmtree(work_dir, ignore_errors=True)
    print(
        f"FFmpeg 精简构建完成：{output_path}"
        f"（{manifest['binary_size']} 字节，SHA-256 {binary_sha256}）"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
