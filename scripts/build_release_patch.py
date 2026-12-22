#!/usr/bin/env python3
"""开发侧：生成基础补丁（不含对焦优化模型）。

用法：
    uv run python scripts/build_release_patch.py [--out PATH]

流程：
1. 调用 compose() 产出不含模型的基础 MAIN 与基础 Build ID；
2. 对原厂 stock MAIN 与基础 MAIN 调用 render_patch() 生成基础补丁并写出。

模型由存储卡上的文件提供（设计 4.6），固件 MAIN 不写模型。本脚本不更新
release-manifest.json 和 model-combinations.json：仓库里的清单还记着 1920 个模型
组合的旧冻结值，随发布资产重冻结时一并重写。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import fixtures
from z8aio.compose import compose
from z8aio.identity import DEFAULT_VERSION
from z8aio.release import PatchError, render_patch, serialize_patch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release_patch.py",
        description="生成 Z8 ModFusion 基础补丁（不含对焦优化模型）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="基础补丁输出路径（默认 build/aio/<manifest 补丁文件名>）",
    )
    args = parser.parse_args(argv)

    manifest_path = ROOT / "release-manifest.json"
    try:
        raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot load manifest {manifest_path}: {exc}", file=sys.stderr)
        return 1

    version: str = raw_manifest.get("firmware_version", DEFAULT_VERSION)
    patch_filename: str = raw_manifest["patch"]["filename"]

    stock_main = fixtures.ensure_stock_main().read_bytes()
    stock_main_sha = hashlib.sha256(stock_main).hexdigest()
    if stock_main_sha != raw_manifest["stock_main"]["sha256"]:
        print(
            f"ERROR: stock main hash {stock_main_sha} != manifest {raw_manifest['stock_main']['sha256']}",
            file=sys.stderr,
        )
        return 1

    stock_pkg_bytes = fixtures.STOCK_PACKAGE.read_bytes()
    stock_pkg_sha = hashlib.sha256(stock_pkg_bytes).hexdigest()
    if stock_pkg_sha != raw_manifest["stock_package"]["sha256"]:
        print(
            f"ERROR: stock package hash {stock_pkg_sha} != manifest {raw_manifest['stock_package']['sha256']}",
            file=sys.stderr,
        )
        return 1

    print("1/2 composing base MAIN...")
    with tempfile.TemporaryDirectory(prefix="z8aio-base-compose-") as tmp_dir:
        base_res = compose(out_dir=Path(tmp_dir), version=version)
        base_main = base_res.main.read_bytes()
        base_build_id = base_res.build_id
        base_main_sha = base_res.main_sha256

    print(f"    base_build_id=0x{base_build_id:08X} base_main_sha256={base_main_sha}")

    print("2/2 rendering base patch...")
    try:
        patch = render_patch(
            stock_main,
            base_main,
            version=version,
            build_id=base_build_id,
            stock_sha=stock_main_sha,
            target_sha=base_main_sha,
        )
        patch_blob = serialize_patch(patch)
    except PatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    patch_out = args.out or (ROOT / "build" / "aio" / patch_filename)
    patch_out.parent.mkdir(parents=True, exist_ok=True)
    patch_out.write_bytes(patch_blob)
    recs = patch["records"]
    data_bytes = sum(len(bytes.fromhex(r["hex"])) for r in recs if r["op"] == "data")
    copy_bytes = sum(r["len"] for r in recs if r["op"] == "copy")
    print(f"    wrote {patch_out} ({len(patch_blob)} B, data={data_bytes} B, copy={copy_bytes} B)")
    print(f"    stock leak check (>=16B): {patch['stock_leak_check']}")
    print("release-manifest.json not updated (it still records the model combinations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
