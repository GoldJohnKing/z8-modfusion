"""P0 底座复现：原样调用 fenestra V71.7-r32（No-Fenestra Pure EL1）构建器并断言固定哈希。

上游构建器：refs/fenestra-z8 @ c027a6b6（V71.7-r32）的
research/z8-live/from-stock-v71r7/build.py（--variant nofenestra，只调用，不修改）。
参考哈希与该目录 build.py 里写死的 EXPECTED_NF_MAIN_SHA / EXPECTED_NF_PKG_SHA 一致（c027a6b6 的 README 固定哈希表只列到 r31，不含 r32 值）。
"""

from __future__ import annotations

import hashlib
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from . import env, fixtures

REPO_ROOT = Path(__file__).resolve().parents[2]
FENESTRA = REPO_ROOT / "refs" / "fenestra-z8"
QEMU_ROOT = REPO_ROOT / "refs" / "z8-qemu-ycx81"
BUILD_SCRIPT = "research/z8-live/from-stock-v71r7/build.py"

BASE_MAIN_SHA = "4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d"
BASE_PACKAGE_SHA = "a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a"
BASE_BUILD_ID = 0xB5D0BEF5

DEFAULT_OUT = REPO_ROOT / "build" / "base-r32"
DEFAULT_FONT = Path("/mnt/c/Windows/Fonts/msyh.ttc")


@dataclass
class BaseResult:
    out_dir: Path
    package: Path
    main: Path
    main_sha: str
    package_sha: str


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def reproduce_base(out_dir: Path = DEFAULT_OUT, font: Path | None = None) -> BaseResult:
    """跑 fenestra r32（--variant nofenestra）from-stock 流水线，校验固定哈希（幂等）。

    输出目录已有正确哈希的产物时直接复用（下游任务免重跑）；
    存在但哈希不符或产物缺失时报错并保留现场（不静默重建）。
    """
    out_dir = Path(out_dir)
    main = out_dir / "main.main"
    package = out_dir / "Z_8_0417.bin"
    if main.is_file() and package.is_file():
        m_sha, p_sha = _sha256(main), _sha256(package)
        if m_sha == BASE_MAIN_SHA and p_sha == BASE_PACKAGE_SHA:
            return BaseResult(
                out_dir=out_dir,
                package=package,
                main=main,
                main_sha=m_sha,
                package_sha=p_sha,
            )
        raise RuntimeError(
            f"stale base artifacts at {out_dir} (hash mismatch); remove the dir and retry"
        )
    if out_dir.exists():
        raise RuntimeError(f"incomplete base artifacts at {out_dir}; remove the dir and retry")
    core_clang = REPO_ROOT / "tools" / "llvm-18.1.8-noble" / "usr" / "lib" / "llvm-18" / "bin" / "clang-18"
    live_clang = (
        REPO_ROOT / "tools" / "llvm-21.1.8-ubuntu" / "usr" / "lib" / "llvm-21" / "bin" / "clang-21"
    )
    if font is not None:
        font_path = Path(font)
    elif env_font := os.environ.get("Z8AIO_BASE_FONT"):
        font_path = Path(env_font)
    else:
        font_path = DEFAULT_FONT
    for path, label in (
        (core_clang, "core clang-18"),
        (live_clang, "live clang-21"),
        (font_path, "base build font"),
    ):
        if not path.is_file():
            raise FileNotFoundError(
                f"missing required {label} for reproducible base build: {path}"
            )
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "build.log"
    llvm_bin = live_clang.parent
    proc = env.run_tool(
        [
            sys.executable,
            "-B",
            BUILD_SCRIPT,
            "--variant",
            "nofenestra",
            "--stock",
            str(fixtures.STOCK_PACKAGE),
            "--qemu-root",
            str(QEMU_ROOT),
            "--output-dir",
            str(out_dir.resolve()),
            "--core-clang",
            str(core_clang),
            "--live-clang",
            str(live_clang),
            "--llvm-bin",
            str(llvm_bin),
            "--font",
            str(font_path),
        ],
        cwd=FENESTRA,
        check=False,
    )
    out_dir.mkdir(parents=True, exist_ok=True)  # 构建失败也要留现场
    log_path.write_text(proc.stdout + "\n=== STDERR ===\n" + proc.stderr, errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(
            f"fenestra from-stock build failed ({proc.returncode}); see {log_path}"
        )
    main = out_dir / "main.main"
    package = out_dir / "Z_8_0417.bin"
    if not main.is_file() or not package.is_file():
        raise RuntimeError(f"expected outputs missing under {out_dir}; see {log_path}")
    result = BaseResult(
        out_dir=out_dir,
        package=package,
        main=main,
        main_sha=_sha256(main),
        package_sha=_sha256(package),
    )
    ok = result.main_sha == BASE_MAIN_SHA and result.package_sha == BASE_PACKAGE_SHA
    if not ok:
        # 哈希不符：保留现场供排查，不静默删除
        raise RuntimeError(
            "base hash mismatch:\n"
            f"  main:    {result.main_sha}\n  expect:  {BASE_MAIN_SHA}\n"
            f"  package: {result.package_sha}\n  expect:  {BASE_PACKAGE_SHA}\n"
            f"artifacts kept at {out_dir}"
        )
    return result


def clean_base(out_dir: Path = DEFAULT_OUT) -> None:
    """删除底座产物（再冻结/排障用）。"""
    if out_dir.exists():
        shutil.rmtree(out_dir)
