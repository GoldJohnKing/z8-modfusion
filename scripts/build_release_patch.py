#!/usr/bin/env python3
"""开发侧：生成基础补丁（不含 7 类对焦优化模型）、1920 组合哈希映射表与 v4 清单。

用法：
    uv run python scripts/build_release_patch.py [--out PATH] [--combinations PATH] [--manifest PATH] [--jobs N]

流程：
1. 调用 compose(include_models=False) 产出不含 7 类模型的基础 MAIN 与基础 Build ID；
2. 对原厂 stock MAIN 与基础 MAIN 调用 render_patch() 生成不含 7 类模型的基础补丁；
3. 预加载 15 个经过完整校验的修改版模型载荷，遍历全部 1920 种模型组合，
   覆盖载荷、重算 Build ID 并重封升级包，生成 model-combinations.json；
4. 写出 schema 为 z8-modfusion-release/v4 的 release-manifest.json。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import struct
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import fixtures
from z8aio.compose import compose
from z8aio.envelope import CARDWAV, repack_package
from z8aio.identity import BUILD_ID_OFF, DEFAULT_VERSION, compute_build_id
from z8aio.models import (
    CATEGORIES,
    DEFAULT_SELECTION,
    body_offset,
    combination_key,
    derive_models,
    iter_all_selections,
)
from z8aio.pcnnp import assert_submodule_pin
from z8aio.release import COMBINATIONS_SCHEMA, PatchError, render_patch, serialize_patch

# fork 子进程继承的只读上下文；避免每个任务重复传输 80MB 级镜像和来源包对象。
_PARENT_BASE_MAIN: bytes | None = None
_PARENT_STOCK_PKG: object | None = None
_PARENT_BODIES: dict[tuple[str, str], bytes] | None = None
_PARENT_VERSION = ""


def _load_verified_bodies(stock: bytes, base_main: bytes) -> dict[tuple[str, str], bytes]:
    """借助 derive_models 对全部 15 个修改版模型做完整校验并缓存载荷。"""
    bodies: dict[tuple[str, str], bytes] = {}
    stock_sel = {key: "stock" for key in CATEGORIES}
    for cat_key, cat in CATEGORIES.items():
        for var_key in cat.variants:
            if var_key == "stock":
                continue
            sel = dict(stock_sel)
            sel[cat_key] = var_key
            writes = derive_models(stock, base_main, selection=sel)
            if len(writes) != 1:
                raise RuntimeError(f"expected 1 write for {cat_key}:{var_key}, got {len(writes)}")
            bodies[(cat_key, var_key)] = writes[0].new
    return bodies


def _load_stock_package(stock_pkg_bytes: bytes) -> object:
    sys.path.insert(0, str(CARDWAV))
    try:
        from z8cardwav import envelope as z8env
    finally:
        if sys.path and sys.path[0] == str(CARDWAV):
            sys.path.remove(str(CARDWAV))
    return z8env.Package(stock_pkg_bytes)


def _compute_combination(
    sel: dict[str, str],
) -> tuple[str, dict[str, object]]:
    assert _PARENT_BASE_MAIN is not None
    assert _PARENT_STOCK_PKG is not None
    assert _PARENT_BODIES is not None
    buf = bytearray(_PARENT_BASE_MAIN)
    for cat_key, var_key in sel.items():
        if var_key == "stock":
            continue
        cat = CATEGORIES[cat_key]
        body = _PARENT_BODIES[(cat_key, var_key)]
        start = body_offset(cat)
        buf[start : start + cat.body] = body
    bid = compute_build_id(buf)
    struct.pack_into("<I", buf, BUILD_ID_OFF, bid)
    target_bytes = bytes(buf)
    target_sha = hashlib.sha256(target_bytes).hexdigest()
    pkg_bytes = repack_package(target_bytes, _PARENT_STOCK_PKG, version=_PARENT_VERSION)
    pkg_sha = hashlib.sha256(pkg_bytes).hexdigest()
    key = combination_key(sel)
    return key, {
        "build_id": f"0x{bid:08X}",
        "target_main_sha256": target_sha,
        "output_size": len(pkg_bytes),
        "output_sha256": pkg_sha,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release_patch.py",
        description="生成 Z8 ModFusion 基础补丁、1920 组合映射表与 v4 清单",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="基础补丁输出路径（默认 build/aio/<manifest 补丁文件名>）",
    )
    parser.add_argument(
        "--combinations",
        type=Path,
        default=ROOT / "model-combinations.json",
        help="1920 组合映射表输出路径（默认仓库根目录 model-combinations.json）",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "release-manifest.json",
        help="发布清单路径（默认仓库根目录 release-manifest.json）",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=min(12, os.cpu_count() or 1),
        help="组合计算并行进程数，1 表示串行（默认最多 12）",
    )
    args = parser.parse_args(argv)
    jobs = max(1, args.jobs)

    try:
        raw_manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot load manifest {args.manifest}: {exc}", file=sys.stderr)
        return 1

    version: str = raw_manifest.get("firmware_version", DEFAULT_VERSION)
    patch_filename: str = raw_manifest["patch"]["filename"]
    output_filename: str = raw_manifest["output"]["filename"]

    assert_submodule_pin()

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

    print("1/4 composing base MAIN (include_models=False)...")
    with tempfile.TemporaryDirectory(prefix="z8aio-base-compose-") as tmp_dir:
        base_res = compose(out_dir=Path(tmp_dir), version=version, include_models=False)
        base_main = base_res.main.read_bytes()
        base_build_id = base_res.build_id
        base_main_sha = base_res.main_sha256

    base_build_id_hex = f"0x{base_build_id:08X}"
    print(f"    base_build_id={base_build_id_hex} base_main_sha256={base_main_sha}")

    print("2/4 rendering base patch...")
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
    patch_sha = hashlib.sha256(patch_blob).hexdigest()
    recs = patch["records"]
    data_bytes = sum(len(bytes.fromhex(r["hex"])) for r in recs if r["op"] == "data")
    copy_bytes = sum(r["len"] for r in recs if r["op"] == "copy")
    print(f"    wrote {patch_out} ({len(patch_blob)} B, data={data_bytes} B, copy={copy_bytes} B)")
    print(f"    stock leak check (>=16B): {patch['stock_leak_check']}")

    all_selections = list(iter_all_selections())
    print(f"3/4 computing {len(all_selections)} model combinations (jobs={jobs})...")
    bodies = _load_verified_bodies(stock_main, base_main)
    stock_pkg_obj = _load_stock_package(stock_pkg_bytes)

    global _PARENT_BASE_MAIN, _PARENT_STOCK_PKG, _PARENT_BODIES, _PARENT_VERSION
    _PARENT_BASE_MAIN = base_main
    _PARENT_STOCK_PKG = stock_pkg_obj
    _PARENT_BODIES = bodies
    _PARENT_VERSION = version

    combinations: dict[str, dict[str, object]] = {}
    pool = None
    ctx = None
    if jobs > 1 and sys.platform.startswith("linux"):
        try:
            ctx = multiprocessing.get_context("fork")
        except ValueError:
            ctx = None
    if ctx is not None:
        pool = ctx.Pool(processes=jobs)
        results = pool.imap_unordered(_compute_combination, all_selections, chunksize=4)
    else:
        results = map(_compute_combination, all_selections)
    try:
        for idx, (key, entry) in enumerate(results, 1):
            combinations[key] = entry
            if idx % 100 == 0 or idx == len(all_selections):
                print(f"    [{idx}/{len(all_selections)}] {key} -> {entry['build_id']}")
    finally:
        if pool is not None:
            pool.close()
            pool.join()

    combinations = {key: combinations[key] for key in sorted(combinations)}
    default_key = combination_key(DEFAULT_SELECTION)
    default_entry = combinations[default_key]

    combos_doc = {
        "schema": COMBINATIONS_SCHEMA,
        "firmware_version": version,
        "base_build_id": base_build_id_hex,
        "base_main_sha256": base_main_sha,
        "default_combination": default_key,
        "combinations": combinations,
    }
    combos_text = json.dumps(combos_doc, indent=2, ensure_ascii=False) + "\n"
    combos_bytes = combos_text.encode("utf-8")
    args.combinations.write_bytes(combos_bytes)
    combos_sha = hashlib.sha256(combos_bytes).hexdigest()
    print(f"    wrote {args.combinations} ({len(combinations)} combinations, {len(combos_bytes)} B)")

    print("4/4 updating release-manifest.json to z8-modfusion-release/v4...")
    v4_manifest = {
        "schema": "z8-modfusion-release/v4",
        "firmware_version": version,
        "build_id": default_entry["build_id"],
        "base_build_id": base_build_id_hex,
        "device_verified": raw_manifest.get("device_verified", True),
        "patch": {
            "filename": patch_filename,
            "size": len(patch_blob),
            "sha256": patch_sha,
            "role": "预编译基础补丁：对原厂 MAIN 的 copy/data 修改记录（不含 7 类对焦优化模型，≥16 字节原厂子串一律编码为复制指令，不携带原厂固件内容）",
            "source": raw_manifest["patch"]["source"],
        },
        "combinations": {
            "filename": args.combinations.name,
            "size": len(combos_bytes),
            "sha256": combos_sha,
            "count": len(combinations),
            "default": default_key,
            "role": "全部 1920 种对焦优化模型组合（5 类主体识别 + 2 类对象分类）的 Build ID、合成 MAIN 与最终升级包 SHA-256 预置映射表",
        },
        "stock_package": raw_manifest["stock_package"],
        "stock_main": raw_manifest["stock_main"],
        "base_main": {
            "size": len(base_main),
            "sha256": base_main_sha,
            "role": "基础补丁应用后的不含 7 类对焦优化模型的合成 MAIN",
        },
        "target_main": {
            "size": len(base_main),
            "sha256": default_entry["target_main_sha256"],
            "role": "默认推荐模型组合应用后的合成 MAIN",
        },
        "output": {
            "filename": output_filename,
            "size": default_entry["output_size"],
            "sha256": default_entry["output_sha256"],
            "role": raw_manifest["output"]["role"],
            "source": raw_manifest["output"]["source"],
        },
        "references": raw_manifest["references"],
    }
    manifest_text = json.dumps(v4_manifest, indent=2, ensure_ascii=False) + "\n"
    args.manifest.write_text(manifest_text, encoding="utf-8")
    print(f"    wrote {args.manifest}")
    print(f"    default combination: {default_key}")
    print(f"    default build_id:    {default_entry['build_id']}")
    print(f"    default output_sha:  {default_entry['output_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
