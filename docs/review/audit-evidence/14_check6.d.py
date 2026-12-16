"""D 组核查 6：build_release_patch.py 三个问题的实际风险验证（小规模，不跑完整脚本）。
用法：uv run python build/audit-exp-d/14_check6.py"""
from __future__ import annotations
import dataclasses, hashlib, importlib.util, json, shutil, struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import z8aio.models as reg
import z8aio.pcnnp as pcnnp
from z8aio import release
lines = []
def p(*a):
    s = " ".join(str(x) for x in a); lines.append(s); print(s)
spec = importlib.util.spec_from_file_location("brp", ROOT / "scripts/build_release_patch.py")
brp = importlib.util.module_from_spec(spec); spec.loader.exec_module(brp)
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
base_main = (ROOT / "build/audit-exp-d/compose-base/main.main").read_bytes()
p("== 6a 类别区间重叠：注册表加入与 744 完全同区间的类别 744x ==")
cat744 = reg.CATEGORIES["744"]
dup = dataclasses.replace(cat744, key="744x")
saved_pc = dict(pcnnp.CATEGORIES); saved_q = dict(__import__("z8aio.qdata", fromlist=["CATEGORIES"]).CATEGORIES)
try:
    pcnnp.CATEGORIES["744x"] = dup
    reg.CATEGORIES = {**pcnnp.CATEGORIES, **saved_q}
    brp.CATEGORIES = reg.CATEGORIES
    sel = {"744": "v2", "744x": "v3"}
    try:
        w = reg.derive_models(stock, base_main, selection=sel)
        p(f"  derive_models(selection with overlapping categories): NO ERROR, writes={[(w_.tag, hex(w_.offset)) for w_ in w]}")
    except Exception as e:
        p(f"  derive_models raises {type(e).__name__}: {str(e)[:140]}")
    try:
        bodies = brp._load_verified_bodies(stock, base_main)
        p(f"  _load_verified_bodies: NO ERROR, {len(bodies)} bodies (contains 744x: {[k for k in bodies if k[0]=='744x']})")
    except Exception as e:
        p(f"  _load_verified_bodies raises {type(e).__name__}: {str(e)[:140]}")
    # _compute_combination 的写入循环（按 sel.items() 顺序）
    brp._PARENT_BASE_MAIN = base_main; brp._PARENT_BODIES = bodies
    from z8aio.models import body_offset
    buf = bytearray(base_main)
    order = []
    for k, v in sorted(sel.items()):
        body = bodies[(k, v)]; start = body_offset(reg.CATEGORIES[k]); buf[start:start + len(body)] = body; order.append(k)
    p(f"  write order by sorted key: {order}; final bytes at 744 body == v3 body: {bytes(buf[body_offset(dup):body_offset(dup)+len(bodies[('744x','v3')])]) == bodies[('744x','v3')]}; == v2 body: {bytes(buf[body_offset(dup):body_offset(dup)+len(bodies[('744','v2')])]) == bodies[('744','v2')]}")
    # 越界：把类别 offset 改到镜像末尾之外，看 derive 与切片写入的行为
    oob = dataclasses.replace(cat744, key="744oob", offset=len(base_main) - 10)
    pcnnp.CATEGORIES["744oob"] = oob; reg.CATEGORIES = {**pcnnp.CATEGORIES, **saved_q}
    try:
        reg.derive_models(stock, base_main, selection={"744oob": "v2"}); p("  derive_models with out-of-bounds category: NO ERROR")
    except Exception as e:
        p(f"  derive_models with out-of-bounds category raises {type(e).__name__}: {str(e)[:140]}")
    buf = bytearray(base_main); n0 = len(buf)
    buf[len(buf):len(buf)] = b"ABCD"
    p(f"  python slice write at start==len(buf): len {n0} -> {len(buf)} (appends silently)")
    buf = bytearray(base_main); buf[len(buf) + 100:len(buf) + 104] = b"ABCD"
    p(f"  python slice write at start>len(buf): len stays {len(buf)} (writes nothing silently)")
finally:
    pcnnp.CATEGORIES.clear(); pcnnp.CATEGORIES.update(saved_pc)
    reg.CATEGORIES = {**saved_pc, **saved_q}
p("== 6b device_verified 默认值 ==")
tmp = ROOT / "build/audit-exp-d/fail/manifest-nodv.json"
m = json.loads((ROOT / "release-manifest.json").read_text()); m.pop("device_verified")
tmp.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
p(f"  raw_manifest.get('device_verified', True) on manifest without the key -> {m.get('device_verified', True)!r}")
try:
    release.load_manifest(tmp); p("  load_manifest accepts")
except Exception as e:
    p(f"  release.load_manifest rejects: {type(e).__name__}: {e}")
m2 = json.loads((ROOT / "release-manifest.json").read_text())
p(f"  current manifest device_verified={m2['device_verified']!r}; script carries the old value into the new manifest regardless of whether the models changed (code: raw_manifest.get(...))")
p("== 6c 重复键 ==")
from z8aio.models import iter_all_selections
keys = [reg.combination_key(s) for s in iter_all_selections()]
p(f"  selections={len(keys)} unique keys={len(set(keys))}")
(ROOT / "build/audit-exp-d/14_check6.out.txt").write_text("\n".join(lines) + "\n")
