"""D 组核查 2a：枚举原厂 MAIN 里全部 PCNNP 记录与 XM6NeuPro 魔数，解码记录头长度字段。
用法：uv run python build/audit-exp-d/03_records.py
"""
import hashlib, struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
B = 0x40160000
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)

def findall(m):
    hits = []; i = stock.find(m)
    while i != -1:
        hits.append(i); i = stock.find(m, i + 1)
    return hits

for m in [b"PCNNP", b"XM6NeuPro", b"Z8M1"]:
    hits = findall(m)
    p(f"magic {m!r}: {len(hits)} hits at file offsets: " + " ".join(f"{h:#x}" for h in hits))

p("")
p("== PCNNP records ==")
recs = []
for i in findall(b"PCNNP"):
    H = struct.unpack_from("<Q", stock, i + 0x18)[0]
    L = struct.unpack_from("<Q", stock, i + 0x20)[0]
    F = struct.unpack_from("<Q", stock, i + 0x28)[0]
    u32s = struct.unpack_from("<10I", stock, i + 8)
    recs.append((i, H, L, F))
    p(f"  file {i:#x} VA {i+B:#x}: u32[+0x08..+0x2f]={[hex(x) for x in u32s[:4]]} +0x18 hdr={H:#x} +0x20 body={L:#x}({L}) +0x28 f28={F:#x}({F}) hdr+body={H+L:#x}({H+L}) f28-(hdr+body)={F-H-L} rec_end_if_f28_total={i+F:#x} next64k={(i+F+0xFFFF)&~0xFFFF:#x}")
    hdr = stock[i:i + H]
    p(f"    header ({H} bytes):")
    for a in range(0, H, 16):
        p(f"      +{a:#05x}: " + " ".join(f"{b:02x}" for b in hdr[a:a+16]))
    pad = stock[i + H + L: i + F] if F >= H + L else b""
    p(f"    pad after body [{i+H+L:#x},{i+F:#x}) len={len(pad)} allzero={pad == bytes(len(pad))} bytes={pad.hex()}")
    nxt = stock[i + F: i + F + 64]
    p(f"    64 bytes at record+f28 ({i+F:#x}): {nxt.hex()}")
    gap_end = ((i + F + 0xFFFF) & ~0xFFFF)
    gap = stock[i + F: gap_end] if gap_end > i + F else b""
    p(f"    gap to next 64K [{i+F:#x},{gap_end:#x}) len={len(gap)} nonzero={sum(1 for b in gap if b)}")

p("")
p("== XM6NeuPro headers ==")
for i in findall(b"XM6NeuPro"):
    p(f"  file {i:#x} VA {i+B:#x}  first 128 bytes: {stock[i:i+128].hex()}")
    p(f"    64 bytes before: {stock[i-64:i].hex()}")

(ROOT / "build/audit-exp-d/03_records.out.txt").write_text("\n".join(out) + "\n")
