"""主审计组：独立检查基础补丁的数据记录里是否含有 >=16 字节的原厂 MAIN 子串。
方法：把原厂 MAIN 的全部 8 字节窗口（8 个对齐相位）建成排序索引；对每条 data 记录的每个 8 字节窗口二分查找，
命中后逐字节核对后续 8 字节；命中即沿两个方向延伸求最长公共子串。"""
import sys, hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0, "src")
from z8aio.release import parse_patch
stock = Path("build/inputs/stock_main.bi").read_bytes()
patch = parse_patch(Path("build/audit-freeze/Z_8_AIO_0501p1.patch").read_bytes())
recs = patch["records"]
kinds = {}
for r in recs: kinds[r["op"]] = kinds.get(r["op"], 0) + 1
print("records:", kinds, "header keys:", sorted(k for k in patch if k != "records"))
# index
S = np.frombuffer(stock, dtype=np.uint8)
keys, poss = [], []
for off in range(8):
    a = np.frombuffer(stock[off: off + ((len(stock) - off) // 8) * 8], dtype="<u8")
    keys.append(a); poss.append(np.arange(off, off + len(a) * 8, 8, dtype=np.int64))
keys = np.concatenate(keys); poss = np.concatenate(poss)
order = np.argsort(keys, kind="stable"); keys = keys[order]; poss = poss[order]
print("index windows:", len(keys))
def longest_common_at(p, d, i):
    # extend match of stock[p:p+16] == d[i:i+16]
    n = 16
    while p + n < len(stock) and i + n < len(d) and stock[p + n] == d[i + n]: n += 1
    back = 0
    while p - back - 1 >= 0 and i - back - 1 >= 0 and stock[p - back - 1] == d[i - back - 1]: back += 1
    return n + back, p - back, i - back
hits = []
total_data = 0
for r in recs:
    if r["op"] != "data": continue
    d = bytes.fromhex(r["hex"]) if isinstance(r["hex"], str) else bytes(r["hex"])
    total_data += len(d)
    if len(d) < 16: continue
    # unaligned windows in d: 8 phases
    for off in range(8):
        if len(d) - off < 16: break
        a = np.frombuffer(d[off: off + ((len(d) - off) // 8) * 8], dtype="<u8")
        lo = np.searchsorted(keys, a, side="left"); hi = np.searchsorted(keys, a, side="right")
        for j in np.nonzero(hi > lo)[0]:
            i = off + int(j) * 8
            for k in range(int(lo[j]), int(hi[j])):
                p = int(poss[k])
                if stock[p + 8: p + 16] == d[i + 8: i + 16]:
                    n, ps, ds = longest_common_at(p, d, i)
                    hits.append((n, ps, r.get("offset", -1) + ds))
print("data bytes total:", total_data)
print("hits (>=16B stock substrings):", len(hits))
for n, ps, ds in sorted(hits, reverse=True)[:10]: print(f"  len={n} stock_off={ps:#x} patch_data_off={ds:#x}")
