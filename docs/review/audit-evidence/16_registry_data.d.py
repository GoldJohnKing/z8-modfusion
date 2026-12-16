"""D 组：7 个区间首尾 0x40 字节与前后相邻数据；原厂表与 loader 代码在合成 MAIN 里是否保持不变；输出 registry.d.tsv 的数据。
用法：uv run python build/audit-exp-d/16_registry_data.py"""
import hashlib, struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
aio = (ROOT / "build/aio/main.main").read_bytes()
base = (ROOT / "build/base-r32/main.main").read_bytes()
B = 0x40160000
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
def h(b): return hashlib.sha256(b).hexdigest()
def hx(b): return " ".join(f"{x:02x}" for x in b)
def defbody(key):
    c = reg.CATEGORIES[key]; v = c.variants[c.default_variant]
    sub = "ipu" if hasattr(v, "body_sha256") else "neupro_s"
    raw = (ROOT / "refs/expeed7-models/optimized_models" / sub / v.file).read_bytes()
    return raw[0x40:] if sub == "ipu" else raw, v
p("== 区间首尾 0x40 字节与相邻数据（stock / aio 默认组合）==")
for key in sorted(reg.CATEGORIES):
    c = reg.CATEGORIES[key]; hd = int(getattr(c, "header", 0))
    a, b = c.offset + hd, c.offset + hd + c.body
    body, v = defbody(key)
    p(f"[{key}] record [{c.offset:#x},{c.offset + int(getattr(c,'total',c.body)):#x}) body [{a:#x},{b:#x}) len {c.body}")
    p(f"   before record (0x40 @ {c.offset-0x40:#x}): {hx(stock[c.offset-0x40:c.offset])}")
    p(f"   record header ({hd:#x} @ {c.offset:#x}) stock : {hx(stock[c.offset:c.offset+0x40])}")
    p(f"   record header            aio   : {hx(aio[c.offset:c.offset+0x40])}  same={aio[c.offset:c.offset+hd]==stock[c.offset:c.offset+hd]}")
    p(f"   body first 0x40 (@ {a:#x}) stock: {hx(stock[a:a+0x40])}")
    p(f"   body first 0x40            aio  : {hx(aio[a:a+0x40])}")
    p(f"   body last 0x40  (@ {b-0x40:#x}) stock: {hx(stock[b-0x40:b])}")
    p(f"   body last 0x40             aio  : {hx(aio[b-0x40:b])}")
    tail_end = c.offset + int(getattr(c, "total", c.body))
    p(f"   after body [{b:#x},{b+0x40:#x}) stock: {hx(stock[b:b+0x40])}")
    p(f"   after body             aio  : {hx(aio[b:b+0x40])} same={aio[b:b+0x40]==stock[b:b+0x40]}")
    p(f"   stock body sha256={h(stock[a:b])}; default {v.file} body sha256={h(body)}; diff bytes={sum(1 for x,y in zip(stock[a:b], body) if x!=y)}")
    # 64K 区域内记录之外是否全零（PCNNP）
    if key[0] in "0123456789":
        region_end = (c.offset + 0xFFFF) & ~0xFFFF if False else ((c.offset + int(getattr(c,'total',c.body)) + 0xFFFF) & ~0xFFFF)
        gap = stock[tail_end:region_end]
        p(f"   region [record, next 64K) gap [{tail_end:#x},{region_end:#x}) len={len(gap)} allzero={gap==bytes(len(gap))}")
p("== 原厂表与 loader 代码在 base-r32 / aio 中是否与 stock 相同 ==")
ranges = {
    "loader 0x40C91F3C..0x40C92194": (0x40C91F3C, 0x40C92194),
    "state dispatcher 0x40CC71A0..0x40CC7310": (0x40CC71A0, 0x40CC7310),
    ".data tables A/B/C/D + ID table 0x44C7E050..0x44C7E4A0": (0x44C7E050, 0x44C7E4A0),
    "load plan 0x41F20040..0x41F20140": (0x41F20040, 0x41F20140),
    "jump table 0x4167CA68..0x4167CAA0": (0x4167CA68, 0x4167CAA0),
    "DSP ELFs 0x4167CAA0 / 0x41725BD0 / 0x41795120 (first 0x100)": (0x4167CAA0, 0x4167CBA0),
    "0x41725BD0..+0x100": (0x41725BD0, 0x41726BD0),
    "0x41795120..+0x100": (0x41795120, 0x41796120),
}
for name, (lo, hi) in ranges.items():
    lo -= B; hi -= B
    p(f"  {name}: base==stock {base[lo:hi]==stock[lo:hi]}; aio==stock {aio[lo:hi]==stock[lo:hi]}")
(ROOT / "build/audit-exp-d/16_registry_data.out.txt").write_text("\n".join(out) + "\n")
