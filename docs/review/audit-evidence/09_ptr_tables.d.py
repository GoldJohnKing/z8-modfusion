"""D 组核查 2e：指向模型 body 内部的 64 位指针表是什么，指向的数据在替换版里是否保持同一结构。
用法：uv run python build/audit-exp-d/09_ptr_tables.py"""
import struct, sys, collections
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
B = 0x40160000
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
def body(key):
    c = reg.CATEGORIES[key]; h = int(getattr(c, "header", 0))
    return c.offset + h, c.body
def default_file(key):
    c = reg.CATEGORIES[key]; v = c.variants[c.default_variant]
    sub = "ipu" if hasattr(v, "body_sha256") else "neupro_s"
    raw = (ROOT / "refs/expeed7-models/optimized_models" / sub / v.file).read_bytes()
    return raw[0x40:] if sub == "ipu" else raw
a8 = np.frombuffer(stock[: len(stock) - (len(stock) % 8)], dtype="<u8").astype(np.int64)
for key in sorted(reg.CATEGORIES):
    lo, ln = body(key); lo += B; hi = lo + ln
    hits = np.nonzero((a8 > lo) & (a8 < hi))[0]
    if len(hits) == 0:
        p(f"[{key}] no interior 64-bit pointers"); continue
    # 把命中按“存放位置”聚簇（相邻 8 的倍数间隔 ≤ 0x40）
    sites = [B + int(h) * 8 for h in hits]
    clusters = []; cur = [sites[0]]
    for s in sites[1:]:
        if s - cur[-1] <= 0x40: cur.append(s)
        else: clusters.append(cur); cur = [s]
    clusters.append(cur)
    p(f"[{key}] interior 64-bit pointers: {len(hits)} in {len(clusters)} clusters; target offset range +{min(int(a8[h]) for h in hits)-lo:#x} .. +{max(int(a8[h]) for h in hits)-lo:#x}; body len {ln:#x}")
    rep = default_file(key)
    # 对每个簇：打印首条的上下文（前 4 个 u64），并统计指向位置前 64 字节在替换版里是否一致
    same64 = 0; diff64 = 0; same16 = 0
    for cl in clusters[:6] + (clusters[-3:] if len(clusters) > 9 else []):
        s0 = cl[0]
        ctx = [struct.unpack_from("<Q", stock, a - B)[0] for a in range(s0 - 16, s0 + 24, 8)]
        p(f"   cluster @{s0:#x}..{cl[-1]:#x} ({len(cl)} ptrs) context u64: {[hex(x) for x in ctx]}")
    for h in hits:
        t = int(a8[h]); off = t - lo
        if off + 64 <= ln:
            if stock[t - B:t - B + 64] == rep[off:off + 64]: same64 += 1
            else: diff64 += 1
            if stock[t - B:t - B + 16] == rep[off:off + 16]: same16 += 1
    p(f"   targets whose first 64 bytes are identical in default replacement: {same64}; different: {diff64}; first 16 identical: {same16}")
    for cl in clusters[:3]:
        t = int(a8[(cl[0] - B) // 8]); off = t - lo
        p(f"   target {t:#x} (+{off:#x}) stock[0:48]={stock[t-B:t-B+48].hex()}")
        p(f"                                  repl [0:48]={rep[off:off+48].hex()}")
(ROOT / "build/audit-exp-d/09_ptr_tables.out.txt").write_text("\n".join(out) + "\n")
