"""D 组核查 2d/3b：全镜像找落在 7 个模型 body 区间内部（不含区间起点）的 64 位字、32 位字与 movz/movk 常量。
用法：uv run python build/audit-exp-d/08_interior_refs.py"""
import struct, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg
img = (ROOT / "build/inputs/stock_main.bi").read_bytes()
B = 0x40160000
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
ranges = {}
for k, c in reg.CATEGORIES.items():
    h = int(getattr(c, "header", 0))
    ranges[k] = (c.offset + h + B, c.offset + h + c.body + B)
def which(v):
    for k, (lo, hi) in ranges.items():
        if lo < v < hi:  # 不含起点
            return k, v - lo
    return None
p("== 64-bit words inside model bodies (excluding exact starts) ==")
a8 = np.frombuffer(img[: len(img) - (len(img) % 8)], dtype="<u8").astype(np.int64)
for k, (lo, hi) in ranges.items():
    hits = np.nonzero((a8 > lo) & (a8 < hi))[0]
    p(f"  {k} ({lo:#x},{hi:#x}): {len(hits)} hits")
    for h in hits[:40]:
        p(f"     @{B + int(h)*8:#x} -> {int(a8[h]):#x} (+{int(a8[h]) - lo:#x})")
p("== 64-bit words equal to the exact starts/ends ==")
for k, (lo, hi) in ranges.items():
    for name, v in (("start", lo), ("end", hi), ("record_start", lo - int(getattr(reg.CATEGORIES[k], 'header', 0)))):
        hits = np.nonzero(a8 == v)[0]
        p(f"  {k} {name} {v:#x}: {len(hits)} hits: " + " ".join(f"{B + int(h)*8:#x}" for h in hits[:30]))
p("== 32-bit words (4-aligned) inside model bodies (excluding exact starts) ==")
arr = np.frombuffer(img[: len(img) - (len(img) % 4)], dtype="<u4").astype(np.int64)
for k, (lo, hi) in ranges.items():
    hits = np.nonzero((arr > lo) & (arr < hi))[0]
    code_hi = 0x412A31F4 - B
    incode = [h for h in hits if h < code_hi]
    p(f"  {k}: {len(hits)} hits in whole image (float data coincidences included); {len(incode)} in code region [0x40160000,0x412A31F4)")
    for h in incode[:80]:
        p(f"     @{B + int(h)*4:#x} -> {int(arr[h]):#x} (+{int(arr[h]) - lo:#x})")
p("== 32-bit words equal to exact starts/ends ==")
for k, (lo, hi) in ranges.items():
    for name, v in (("start", lo), ("end", hi)):
        hits = np.nonzero(arr == v)[0]
        p(f"  {k} {name} {v:#x}: {len(hits)} hits: " + " ".join(f"{B + int(h)*4:#x}" for h in hits[:30]))
(ROOT / "build/audit-exp-d/08_interior_refs.out.txt").write_text("\n".join(out) + "\n")
