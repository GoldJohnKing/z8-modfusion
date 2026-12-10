#!/usr/bin/env python3
"""组装用户侧固件生成套件（发布维护者用，普通用户不需要本脚本）。

用法：
    uv run python scripts/build_release_kit.py build/kit [--main PATH]

详见 docs/release-assets.md 的组装步骤。
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.release import ManifestError, ReleaseError, build_kit


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release_kit.py",
        description="组装 Z8 ModFusion 用户侧固件生成套件目录",
    )
    parser.add_argument("out_dir", type=Path, help="套件输出目录（须为空或不存在）")
    parser.add_argument(
        "--main",
        type=Path,
        default=None,
        help=(
            "附带冻结 MAIN 进套件（默认不附带：二进制分发决定未做，"
            "见 docs/release-assets.md 人工确认 1；确认分发后传 build/aio/main.main）"
        ),
    )
    args = parser.parse_args(argv)
    try:
        build_kit(args.out_dir, main_source=args.main)
    except (ManifestError, ReleaseError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())