#!/usr/bin/env python3
"""开发侧：生成 z8-extended C 4.71 底座的盘点表（Markdown 和 JSON）。

用法：
    uv run python scripts/z8ext_inventory.py [--output-dir DIR]

流程：
1. 读原厂 stock MAIN（fixtures.ensure_stock_main，缺失时解密生成），读底座目录
   z8ext_base.DEFAULT_OUT（目录名由 z8ext_nfp.Z8EXT_COMMIT 派生）里的 main.main 和 manifest.json；
2. 调用 z8ext_facts.inventory() 汇总底座事实：bank 与零区、位点、区域、NFP 窗口、spaf 被剔除的钩子、
   回执里的钩子和字符串 id；
3. 写出 base-z8ext-c471-inventory.md 和 base-z8ext-c471-inventory.json。输出目录默认是仓库的
   build/analysis。两个文件不含时间戳和路径，同样的输入得到同样的文件。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import fixtures, z8ext_base, z8ext_facts, z8ext_nfp

DEFAULT_OUTPUT_DIR = Path("build") / "analysis"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate the inventory of the z8-extended C 4.71 base."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="directory for the two inventory files (default: build/analysis)",
    )
    args = parser.parse_args(argv)
    output_dir = (
        args.output_dir
        if args.output_dir is not None
        else z8ext_nfp.REPO_ROOT / DEFAULT_OUTPUT_DIR
    )
    base_dir = z8ext_base.DEFAULT_OUT
    main_path = base_dir / z8ext_base.MAIN_FILE
    manifest_path = base_dir / z8ext_base.MANIFEST_FILE
    for path in (main_path, manifest_path):
        if not path.is_file():
            parser.error(
                f"{path} is missing; build the base first with "
                "z8aio.z8ext_base.reproduce_z8ext_base()"
            )
    stock = fixtures.ensure_stock_main().read_bytes()
    base = main_path.read_bytes()
    base_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report = z8ext_facts.inventory(
        stock, base, z8ext_nfp.BUNDLE_DIR, base_manifest, base_dir
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    md_path = output_dir / z8ext_facts.INVENTORY_MD
    json_path = output_dir / z8ext_facts.INVENTORY_JSON
    md_path.write_text(z8ext_facts.render_markdown(report), encoding="utf-8")
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {md_path}")
    print(f"wrote {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
