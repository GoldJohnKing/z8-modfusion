"""D 组核查 5：1920 组合的独立枚举与验证。
不调用 scripts/build_release_patch.py 的任何函数。注册表常量从 z8aio.models.CATEGORIES 读取（只取数据），
枚举、Build ID、封包调用、比较全部在本脚本内独立实现。

用法：uv run python build/audit-exp-d/05_enum.py [--jobs N]
产物：build/audit-exp-d/05_enum.out.txt、05_enum_results.tsv、05_enum_mismatch.tsv
"""
from __future__ import annotations
import argparse, binascii, hashlib, itertools, json, multiprocessing, os, struct, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg  # 只取 CATEGORIES 常量
from z8aio.compose import compose

EXP = ROOT / "build/audit-exp-d"
BUILD_ID_OFF = 0x9E060
VERSION = "05.01.p1"
CATS = reg.CATEGORIES  # key -> category dataclass (offset/header/body/variants)

def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def my_build_id(main: bytes | bytearray) -> int:
    h = hashlib.sha256()
    h.update(memoryview(main)[:BUILD_ID_OFF])
    h.update(b"\x00\x00\x00\x00")
    h.update(memoryview(main)[BUILD_ID_OFF + 4:])
    return struct.unpack("<I", h.digest()[:4])[0] | 0x01000000

def my_module_name(version: str) -> str:
    return "eg2070_" + version.replace(".", "") + ".bi"

def my_key(sel: dict[str, str]) -> str:
    return "|".join(f"{k}:{sel[k]}" for k in sorted(sel))

def my_enumerate():
    keys = sorted(CATS)
    lists = [sorted(CATS[k].variants.keys()) for k in keys]
    for combo in itertools.product(*lists):
        yield dict(zip(keys, combo, strict=True))

def load_bodies() -> dict[tuple[str, str], tuple[int, bytes, str]]:
    """(key, variant) -> (body_offset, body, kind)；逐个核对文件 SHA-256。"""
    out = {}
    for key, cat in CATS.items():
        hdr = int(getattr(cat, "header", 0))
        for vk, var in cat.variants.items():
            if var.file is None:
                continue
            sub = "ipu" if hasattr(var, "body_sha256") else "neupro_s"
            path = ROOT / "refs/expeed7-models/optimized_models" / sub / var.file
            raw = path.read_bytes()
            if sha256(raw) != var.file_sha256:
                raise SystemExit(f"file sha mismatch {path}")
            body = raw[0x40:] if sub == "ipu" else raw
            if len(body) != cat.body:
                raise SystemExit(f"body len mismatch {path}")
            out[(key, vk)] = (cat.offset + hdr, body, "pcnnp" if sub == "ipu" else "qdata")
    return out

# fork 继承的只读上下文
G: dict = {}

def _z8cardwav():
    sys.path.insert(0, str(ROOT / "refs/z8-card-wav"))
    try:
        from z8cardwav import envelope as z8env, stack as z8stack
    finally:
        sys.path.remove(str(ROOT / "refs/z8-card-wav"))
    return z8env, z8stack

def work(sel: dict[str, str]):
    buf = bytearray(G["base"])
    for key in sorted(sel):
        vk = sel[key]
        if vk == "stock":
            continue
        start, body, _ = G["bodies"][(key, vk)]
        buf[start:start + len(body)] = body
    bid = my_build_id(buf)
    struct.pack_into("<I", buf, BUILD_ID_OFF, bid)
    target = bytes(buf)
    tsha = sha256(target)
    eg = target + binascii.crc_hqx(target, 0).to_bytes(2, "big")
    assert binascii.crc_hqx(eg, 0) == 0
    pkg = G["z8stack"].pack(G["stock_pkg"], eg, G["modname"])
    return my_key(sel), bid, tsha, len(pkg), sha256(pkg)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--jobs", type=int, default=16); ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    t0 = time.time()
    lines = []
    def p(*a):
        s = " ".join(str(x) for x in a); lines.append(s); print(s, flush=True)

    table = json.loads((ROOT / "model-combinations.json").read_text(encoding="utf-8"))
    p("== 组合表头部 ==")
    for k in ("schema", "firmware_version", "base_build_id", "base_main_sha256", "default_combination"):
        p(f"  {k} = {table.get(k)!r}")
    combos = table["combinations"]
    p(f"  entries = {len(combos)}; raw key count check: {len(table['combinations'].keys())}")

    # --- 1) 键格式、类别顺序、变体集合、默认组合 ---
    p("== 键与枚举 ==")
    my_keys = [my_key(s) for s in my_enumerate()]
    p(f"  registry categories (sorted) = {sorted(CATS)}")
    for k in sorted(CATS):
        p(f"    {k}: variants={sorted(CATS[k].variants)} default={CATS[k].default_variant}")
    p(f"  my enumeration count = {len(my_keys)}; unique = {len(set(my_keys))}")
    tbl_keys = list(combos.keys())
    p(f"  table count = {len(tbl_keys)}; unique = {len(set(tbl_keys))}")
    p(f"  table keys sorted (codepoint order)? {tbl_keys == sorted(tbl_keys)}")
    p(f"  key sets equal: {set(my_keys) == set(tbl_keys)}; only mine: {len(set(my_keys)-set(tbl_keys))}; only table: {len(set(tbl_keys)-set(my_keys))}")
    if set(my_keys) != set(tbl_keys):
        p("    only mine:", sorted(set(my_keys)-set(tbl_keys))[:10]); p("    only table:", sorted(set(tbl_keys)-set(my_keys))[:10])
    # 每个键的类别顺序与变体取值合法性
    bad_order = 0; bad_val = 0; bad_fmt = 0
    allowed = {k: set(CATS[k].variants) for k in CATS}
    for key in tbl_keys:
        parts = key.split("|")
        if [x.split(":", 1)[0] for x in parts] != sorted(CATS):
            bad_order += 1
        for x in parts:
            c, v = x.split(":", 1)
            if c not in allowed or v not in allowed[c]:
                bad_val += 1
    p(f"  keys with wrong category order = {bad_order}; parts with illegal variant = {bad_val}")
    my_default = my_key({k: CATS[k].default_variant for k in CATS})
    p(f"  default: mine={my_default} table={table['default_combination']} equal={my_default == table['default_combination']}")

    # --- 2) 基础 MAIN 两种来源 ---
    p("== 基础 MAIN ==")
    stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
    p(f"  stock sha256 {sha256(stock)} len {len(stock)}")
    out_dir = EXP / "compose-base"
    res = compose(out_dir=out_dir, version=VERSION, include_models=False)
    base_a = res.main.read_bytes()
    p(f"  (a) compose(include_models=False): main_sha256={res.main_sha256} build_id={res.build_id:#010x} len={len(base_a)} pkg={res.package_sha256} ({time.time()-t0:.1f}s)")
    del res
    aio = (ROOT / "build/aio/main.main").read_bytes()
    p(f"  build/aio/main.main sha256={sha256(aio)} len={len(aio)} build_id_field={struct.unpack_from('<I', aio, BUILD_ID_OFF)[0]:#010x} recomputed={my_build_id(aio):#010x}")
    base_b = bytearray(aio)
    for key, cat in CATS.items():
        hdr = int(getattr(cat, "header", 0))
        base_b[cat.offset:cat.offset + cat.body + hdr] = stock[cat.offset:cat.offset + cat.body + hdr]
    bid_b = my_build_id(base_b)
    p(f"  (b) restored from aio: recomputed build_id={bid_b:#010x}; build_id field still {struct.unpack_from('<I', base_b, BUILD_ID_OFF)[0]:#010x}")
    struct.pack_into("<I", base_b, BUILD_ID_OFF, bid_b)
    base_b = bytes(base_b)
    p(f"  (b) after stamping build id: sha256={sha256(base_b)}")
    p(f"  (a) == (b) bytes: {base_a == base_b}")
    if base_a != base_b:
        diff = [i for i in range(min(len(base_a), len(base_b))) if base_a[i] != base_b[i]]
        p(f"    diff count {len(diff)} first {diff[:20]}")
    _m = json.loads((ROOT/'release-manifest.json').read_text()); p(f"  manifest base_build_id/base_main.sha256: {_m['base_build_id']} / {_m['base_main']['sha256']}")
    p(f"  table base_build_id==0x{bid_b:08X}: {table['base_build_id'] == f'0x{bid_b:08X}'}; table base_main_sha256 equal: {table['base_main_sha256'] == sha256(base_b)}")
    base = base_a

    # --- 3) 全部 1920 组合 ---
    z8env, z8stack = _z8cardwav()
    stock_pkg_bytes = (ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin").read_bytes()
    p(f"  stock package sha256 {sha256(stock_pkg_bytes)} len {len(stock_pkg_bytes)}")
    G["base"] = base; G["bodies"] = load_bodies(); G["stock_pkg"] = z8env.Package(stock_pkg_bytes)
    G["z8stack"] = z8stack; G["modname"] = my_module_name(VERSION)
    sels = list(my_enumerate())
    if args.limit:
        sels = sels[:args.limit]
    p(f"== 计算 {len(sels)} 个组合 (jobs={args.jobs}) ==")
    t1 = time.time()
    results = {}
    rows = []
    if args.jobs > 1:
        ctx = multiprocessing.get_context("fork")
        with ctx.Pool(processes=args.jobs) as pool:
            for i, (key, bid, tsha, osize, osha) in enumerate(pool.imap_unordered(work, sels, chunksize=4), 1):
                results[key] = (bid, tsha, osize, osha)
                if i % 200 == 0:
                    p(f"    [{i}/{len(sels)}] {time.time()-t1:.0f}s")
    else:
        for i, sel in enumerate(sels, 1):
            key, bid, tsha, osize, osha = work(sel); results[key] = (bid, tsha, osize, osha)
    p(f"  computed in {time.time()-t1:.1f}s")
    (EXP / "05_enum_results_raw.json").write_text(json.dumps({k: [v[0], v[1], v[2], v[3]] for k, v in results.items()}))

    mism = []
    for key in my_keys:
        if key not in results:
            continue
        bid, tsha, osize, osha = results[key]
        e = combos.get(key)
        if e is None:
            mism.append((key, "missing-in-table", "", "")); continue
        checks = [
            ("build_id", e.get("build_id"), f"0x{bid:08X}"),
            ("target_main_sha256", e.get("target_main_sha256"), tsha),
            ("output_size", e.get("output_size"), osize),
            ("output_sha256", e.get("output_sha256"), osha),
        ]
        for name, got, exp in checks:
            if got != exp:
                mism.append((key, name, str(got), str(exp)))
        rows.append((key, f"0x{bid:08X}", tsha, str(osize), osha))
    p(f"== 比较 ==")
    p(f"  compared = {len(rows)}; mismatching fields = {len(mism)}; combos with any mismatch = {len({m[0] for m in mism})}")
    for m in mism[:50]:
        p("    MISMATCH", m)
    bids = [r[1] for r in rows]; tshas = [r[2] for r in rows]; oshas = [r[4] for r in rows]
    p(f"  unique build_id = {len(set(bids))}; unique target_main_sha256 = {len(set(tshas))}; unique output_sha256 = {len(set(oshas))}; unique output_size = {len({r[3] for r in rows})} sizes={sorted({r[3] for r in rows})}")
    all_stock = my_key({k: "stock" for k in CATS})
    p(f"  all-stock key = {all_stock}")
    p(f"    mine: build_id=0x{results[all_stock][0]:08X} main={results[all_stock][1]} pkg={results[all_stock][3]}")
    p(f"    table: {combos.get(all_stock)}")
    p(f"    base main sha = {sha256(base)}; base build id = 0x{my_build_id(base):08X}")
    d = combos[my_default]
    p(f"  default: mine=0x{results[my_default][0]:08X}/{results[my_default][1]}/{results[my_default][3]}")
    p(f"          table={d['build_id']}/{d['target_main_sha256']}/{d['output_sha256']}")
    man = json.loads((ROOT / "release-manifest.json").read_text())
    p(f"  manifest: build_id={man['build_id']} target_main={man['target_main']['sha256']} output={man['output']['sha256']} size={man['output']['size']} combinations.count={man['combinations']['count']}")
    p(f"  build/aio/main.main sha == table default target_main_sha256: {sha256(aio) == d['target_main_sha256']}; aio build id field == table default build_id: {struct.unpack_from('<I', aio, BUILD_ID_OFF)[0]:#010x} vs {d['build_id']}")
    aio_pkg = ROOT / "build/aio/Z_8_AIO_0501p1.bin"
    if aio_pkg.is_file():
        p(f"  build/aio package sha == table default output_sha256: {sha256(aio_pkg.read_bytes()) == d['output_sha256']}")
    (EXP / "05_enum_results.tsv").write_text("key\tbuild_id\ttarget_main_sha256\toutput_size\toutput_sha256\n" + "\n".join("\t".join(r) for r in rows) + "\n")
    (EXP / "05_enum_mismatch.tsv").write_text("".join("\t".join(m) + "\n" for m in mism))
    p(f"total {time.time()-t0:.1f}s")
    (EXP / "05_enum.out.txt").write_text("\n".join(lines) + "\n")

if __name__ == "__main__":
    main()
