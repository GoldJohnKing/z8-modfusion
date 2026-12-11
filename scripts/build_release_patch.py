#!/usr/bin/env python3
"""开发侧：从冻结产物生成预编译补丁（发布维护者用，普通用户不需要）。

用法：
    uv run python scripts/build_release_patch.py [--stock PATH] [--main PATH] [--out PATH]

输入哈希、版本与 Build ID 一律取自 release-manifest.json 并核对；
生成内置泄漏自检（data 记录不得含 ≥16 字节原厂子串）。产物默认写入
build/aio/<manifest 补丁文件名>，脚本会打印应写入 manifest 的
size/sha256 供人工核对。
"""

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.release import PatchError, render_patch, serialize_patch


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release_patch.py",
        description="从冻结产物生成 Z8 ModFusion 预编译补丁",
    )
    parser.add_argument(
        "--stock",
        type=Path,
        default=ROOT / "build" / "inputs" / "stock_main.bi",
        help="stock MAIN 路径（默认 build/inputs/stock_main.bi，按 manifest 校验）",
    )
    parser.add_argument(
        "--main",
        type=Path,
        default=ROOT / "build" / "aio" / "main.main",
        help="冻结合成 MAIN 路径（默认 build/aio/main.main，按 manifest 校验）",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="补丁输出路径（默认 build/aio/<manifest 补丁文件名>）",
    )
    args = parser.parse_args(argv)
    try:
        from z8aio.release import load_manifest

        m = load_manifest(ROOT / "release-manifest.json")
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot load manifest: {exc}", file=sys.stderr)
        return 1
    try:
        stock = args.stock.read_bytes()
        target = args.main.read_bytes()
    except OSError as exc:
        print(f"ERROR: cannot read input: {exc}", file=sys.stderr)
        return 1
    stock_sha = hashlib.sha256(stock).hexdigest()
    target_sha = hashlib.sha256(target).hexdigest()
    if stock_sha != m.stock_main.sha256:
        print(
            f"ERROR: stock main hash {stock_sha} != manifest {m.stock_main.sha256}",
            file=sys.stderr,
        )
        return 1
    if target_sha != m.target_main.sha256:
        print(
            f"ERROR: target main hash {target_sha} != manifest {m.target_main.sha256}",
            file=sys.stderr,
        )
        return 1
    try:
        patch = render_patch(
            stock,
            target,
            version=m.version,
            build_id=m.build_id,
            stock_sha=stock_sha,
            target_sha=target_sha,
        )
        blob = serialize_patch(patch)
    except PatchError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    out = args.out or ROOT / "build" / "aio" / m.patch.filename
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
    print(f"patch: stock leak check (>=16B): {patch['stock_leak_check']}")
    print(f"patch: size {len(blob)}")
    print(f"patch: sha256 {hashlib.sha256(blob).hexdigest()}")
    if len(blob) != m.patch.size or hashlib.sha256(blob).hexdigest() != m.patch.sha256:
        print(
            "patch: differs from manifest — update release-manifest.json"
            " (patch.size/patch.sha256) and commit"
        )
    else:
        print("patch: matches manifest")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())