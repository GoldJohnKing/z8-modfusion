"""D 组核查 4：7 类 body 区间与其它写入区间的交叉。
用法：uv run python build/audit-exp-d/04_intersect.py
"""
import csv, hashlib, sys
csv.field_size_limit(1 << 30)
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import models as reg
B = 0x40160000
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)

def iv(key):
    c = reg.CATEGORIES[key]
    h = int(getattr(c, "header", 0))
    return (c.offset + h, c.offset + h + c.body)
def rec(key):
    c = reg.CATEGORIES[key]
    return (c.offset, c.offset + int(getattr(c, "total", c.body)))

body = {k: iv(k) for k in reg.CATEGORIES}
whole = {k: rec(k) for k in reg.CATEGORIES}
p("== 7 类 body 区间（文件偏移）==")
for k in sorted(body):
    p(f"  {k}: body [{body[k][0]:#x}, {body[k][1]:#x}) VA [{body[k][0]+B:#x}, {body[k][1]+B:#x}) len {body[k][1]-body[k][0]}; whole record/region [{whole[k][0]:#x}, {whole[k][1]:#x})")

def overlap(a, b):
    return max(a[0], b[0]) < min(a[1], b[1])

p("== 两两相交 ==")
n = 0
ks = sorted(body)
for i in range(len(ks)):
    for j in range(i + 1, len(ks)):
        if overlap(body[ks[i]], body[ks[j]]):
            p(f"  CROSS {ks[i]} x {ks[j]}"); n += 1
        if overlap(whole[ks[i]], whole[ks[j]]):
            p(f"  CROSS(whole) {ks[i]} x {ks[j]}"); n += 1
p(f"  pairwise body intersections: {n}")
# 相邻情况
p("== 相邻区间 ==")
for i in range(len(ks)):
    for j in range(len(ks)):
        if i != j and body[ks[i]][1] == body[ks[j]][0]:
            p(f"  {ks[i]} end == {ks[j]} start at {body[ks[i]][1]:#x}")
p(f"  gap qdata_ani end -> 700 record start: {whole['700'][0] - body['qdata_ani'][1]} bytes; veh start - (prev data) unknown")

# B 组写入表
rows = []
with open(ROOT / "docs/review/audit-evidence/writetable.b.tsv", encoding="utf-8") as f:
    rd = csv.DictReader(f, delimiter="\t")
    for r in rd:
        rows.append(r)
p(f"== writetable.b.tsv: {len(rows)} rows; owners: {sorted({r['owner'] for r in rows})} ==")
hits = []
for r in rows:
    if r["owner"] in ("z8aio/pcnnp", "z8aio/qdata"):
        continue
    lo = int(r["file_off"], 16); hi = lo + int(r["orig_len"])
    for k in body:
        if overlap((lo, hi), body[k]):
            hits.append((r["owner"], r["va"], r["file_off"], r["orig_len"], k, r["disposition"], r["purpose"][:60]))
        elif overlap((lo, hi), whole[k]):
            hits.append((r["owner"], r["va"], r["file_off"], r["orig_len"], k + "(whole)", r["disposition"], r["purpose"][:60]))
p(f"  intersections with non-model rows: {len(hits)}")
for h in hits:
    p("   ", h)
# 模型行本身
for r in rows:
    if r["owner"] in ("z8aio/pcnnp", "z8aio/qdata"):
        p(f"  model row: {r['owner']} va={r['va']} off={r['file_off']} len={r['orig_len']}->{r['new_len']} disp={r['disposition']} tag={r['tag']}")

# applied.tsv
hits = []
with open(ROOT / "build/audit-compose/applied.tsv", encoding="utf-8") as f:
    rd = csv.DictReader(f, delimiter="\t")
    cnt = 0; own = {}
    for r in rd:
        cnt += 1
        own[r["owner"]] = own.get(r["owner"], 0) + 1
        if r["owner"] in ("z8aio/pcnnp", "z8aio/qdata"):
            continue
        lo = int(r["offset"]); hi = lo + int(r["length"])
        for k in body:
            if overlap((lo, hi), body[k]) or overlap((lo, hi), whole[k]):
                hits.append((r["owner"], r["va"], r["offset"], r["length"], k, r["tag"]))
p(f"== applied.tsv: {cnt} rows, per owner {own}; intersections with non-model rows: {len(hits)} ==")
for h in hits:
    p("   ", h)

# C 组底座差异区间
hits = []; n = 0
with open(ROOT / "docs/review/audit-evidence/base-diff-ranges.c.tsv", encoding="utf-8") as f:
    rd = csv.DictReader(f, delimiter="\t")
    for r in rd:
        n += 1
        lo = int(r["va_start"], 16) - B; hi = int(r["va_end"], 16) - B
        for k in body:
            if overlap((lo, hi), body[k]):
                hits.append(("body", r["va_start"], r["va_end"], k, r["first_writer_step"]))
            elif overlap((lo, hi), whole[k]):
                hits.append(("whole", r["va_start"], r["va_end"], k, r["first_writer_step"]))
p(f"== base-diff-ranges.c.tsv: {n} rows; intersections: {len(hits)} ==")
for h in hits:
    p("   ", h)
# 最接近的距离
def nearest(k):
    best = None
    with open(ROOT / "docs/review/audit-evidence/base-diff-ranges.c.tsv", encoding="utf-8") as f:
        rd = csv.DictReader(f, delimiter="\t")
        for r in rd:
            lo = int(r["va_start"], 16) - B; hi = int(r["va_end"], 16) - B
            d = lo - whole[k][1] if lo >= whole[k][1] else (whole[k][0] - hi if hi <= whole[k][0] else 0)
            if best is None or abs(d) < abs(best[0]):
                best = (d, r["va_start"], r["va_end"])
    return best
for k in sorted(whole):
    p(f"  nearest base-diff range to {k}: {nearest(k)}")

# 字节级：base-r32 与 stock、aio 与 stock 在 7 个区间
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
base = (ROOT / "build/base-r32/main.main").read_bytes()
aio = (ROOT / "build/aio/main.main").read_bytes()
p("== 字节级核对 ==")
for k in sorted(whole):
    a, b = whole[k]
    sb = stock[a:b]; bb = base[a:b]; ab = aio[a:b]
    ba, bb_ = body[k]
    p(f"  {k}: base==stock in whole record: {bb == sb}; aio==stock in whole: {ab == sb}; aio==stock in record header only: {aio[a:ba] == stock[a:ba]}; aio==stock in pad tail: {aio[bb_:b] == stock[bb_:b]}; base sha {hashlib.sha256(bb).hexdigest()[:16]}")
# 模型区间之外 aio 相对 stock 的差异是否都落在 base 差异 + 身份位内？即 aio vs base 的差异只在 7 个 body + 身份位
diff = [i for i in range(len(aio)) if aio[i] != base[i]] if len(aio) == len(base) else None
p(f"  aio vs base-r32: same len {len(aio) == len(base)}; base-r32 len {len(base)} aio len {len(aio)}")
