#!/usr/bin/env python3
"""开发侧：从冻结产物生成预编译补丁（发布维护者用，普通用户不需要）。

用法：
    uv run python scripts/build_release_patch.py [--stock PATH] [--main PATH] [--out PATH]

从 build/inputs/stock_main.bi 与 build/aio/main.main 生成
build/aio/Z_8_AIO_0406p0.patch，并把应写入 release-manifest.json 的
size/sha256 打印出来（人工核对后更新 manifest 与提交）。
"""

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.release import (
    PatchError,
    render_patch,
    serialize_patch,
)


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release_patch.py",
        description="从冻结产物生成 Z8 ModFusion 预编译补丁",
    )
    parser.add_argument(
        "--stock",
        type=Path,
        default=ROOT / "build" / "inputs" / "stock_main.bi",
        help="stock MAIN 路径（默认 build/inputs/stock_main.bi）",
    )
    parser.add_argument(
        "--main",
        type=Path,
        default=ROOT / "build" / "aio" / "main.main",
        help="冻结合成 MAIN 路径（默认 build/aio/main.main）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="补丁输出路径（默认 build/aio/<manifest 补丁文件名>）",
    )
    args = parser.parse_args(argv)
    try:
        stock = args.stock.read_bytes()
        target = args.main.read_bytes()
    except OSError as exc:
        print(f"ERROR: cannot read input: {exc}", file=sys.stderr)
        return 1
    try:
        patch = render_patch(
            stock,
            target,
            version="04.06.p0",
            build_id=0xBD0FEC37,
            stock_sha=hashlib.sha256(stock).hexdigest(),
            target_sha=hashlib.sha256(target).hexdigest(),
        )
        blob = serialize_patch(patch)
    except PatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    out = args.out or ROOT / "build" / "aio" / "Z_8_AIO_0406p0.patch"
    try:
        out.write_bytes(blob)
    except OSError as exc:
        print(f"ERROR: cannot write patch: {exc}", file=sys.stderr)
        return 1
    recs = patch["records"]
    data_bytes = sum(len(bytes.fromhex(r["hex"])) for r in recs if r["op"] == "data")
    copy_bytes = sum(r["len"] for r in recs if r["op"] == "copy")
    print(f"patch: wrote {out}")
    print(f"patch: {len(recs)} records, data {data_bytes} B, copy {copy_bytes} B")
    print(f"patch: size {len(blob)}")
    print(f"patch: sha256 {hashlib.sha256(blob).hexdigest()}")
    print("patch: update release-manifest.json (patch.size/patch.sha256) if changed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())