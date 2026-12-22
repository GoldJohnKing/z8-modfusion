#!/usr/bin/env python3
"""组装用户侧固件生成套件（发布维护者用，普通用户不需要本脚本）。

用法：
    uv run python scripts/build_release_kit.py build/kit [--patch PATH]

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
        "--patch",
        type=Path,
        default=None,
        help="预编译补丁路径（默认 build/aio-z8ext/<manifest 补丁文件名>，须与 manifest 哈希一致）",
    )
    args = parser.parse_args(argv)
    try:
        build_kit(args.out_dir, patch_source=args.patch)
    except (ManifestError, ReleaseError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())