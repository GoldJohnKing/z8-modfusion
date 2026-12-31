#!/usr/bin/env python3
"""开发侧：从 z8-extended C 4.71 底座构建第一回退包 05.01.p0（原厂长度）。

用法：
    uv run python scripts/build_fallback_package.py [--base-main FILE] [--out-dir DIR]
        [--version VERSION] [--allow-unpinned-base]

流程：
1. 读底座 MAIN（默认 z8ext_base.DEFAULT_OUT 下的 main.main，目录名由 z8ext_nfp.Z8EXT_COMMIT
   派生，形如 build/base-z8ext-c471-<提交短号>），核对它的 SHA-256 等于固定值
   （--allow-unpinned-base 跳过这一项），核对底座形态；
2. 盖身份，附 2 字节大端 CRC16，用 z8aio.envelope.pack_main 封包；
3. 用 nikon-fw-key-tool 验包；
4. 把 main.main、Z_8_<版本去掉点>.bin 和 report.json 写进输出目录（默认 build/fallback-0501p0），
   并打印一张 Markdown 表。输出目录已存在时，只有它为空，或者只含早先一次运行写出的这三个
   文件时，才删除后重建。里面有别的文件或子目录就拒绝，并列出这些条目，目录里的内容不动。

全部逻辑在 z8aio.fallback.build_fallback_package，本脚本只解析参数和打印结果。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import fallback, z8ext_base


def render_table(result: fallback.FallbackResult, version: str) -> str:
    """把构建结果排成一张 Markdown 表：两个文件的大小和 SHA-256、Build ID、5 个模块。"""
    rows = [
        ("输出目录", f"`{result.out_dir}`"),
        ("版本", f"`{version}`"),
        ("Build ID", f"`0x{result.build_id:08X}`"),
        (
            f"`{result.main.name}`",
            f"{result.main.stat().st_size:,} 字节，SHA-256 `{result.main_sha256}`",
        ),
        (
            f"`{result.package.name}`",
            f"{result.package.stat().st_size:,} 字节，SHA-256 `{result.package_sha256}`",
        ),
    ]
    for index, (name, start, length) in enumerate(result.modules):
        rows.append((f"模块 {index}", f"`{name}`，起点 {start}，长度 {length}"))
    lines = ["| 项 | 值 |", "|---|---|"]
    lines.extend(f"| {item} | {value} |" for item, value in rows)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the first rollback package 05.01.p0 from the z8-extended base."
    )
    parser.add_argument(
        "--base-main",
        type=Path,
        default=z8ext_base.DEFAULT_OUT / z8ext_base.MAIN_FILE,
        help="base MAIN to stamp (default: main.main of the z8-extended base)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=fallback.DEFAULT_OUT,
        help="output directory (default: build/fallback-0501p0); an existing directory "
        "is replaced only when it is empty or holds nothing but the files of an "
        "earlier run, anything else is refused",
    )
    parser.add_argument(
        "--version",
        default=fallback.FALLBACK_VERSION,
        help=f"identity of the package (default: {fallback.FALLBACK_VERSION})",
    )
    parser.add_argument(
        "--allow-unpinned-base",
        action="store_true",
        help="stamp a base MAIN whose SHA-256 is not the pinned one",
    )
    args = parser.parse_args(argv)
    result = fallback.build_fallback_package(
        args.base_main, args.out_dir, args.version, args.allow_unpinned_base
    )
    print(render_table(result, args.version))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
