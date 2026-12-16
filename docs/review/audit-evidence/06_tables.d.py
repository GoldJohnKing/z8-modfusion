"""D 组核查 2b：解码 .data 段 0x4B1E160..0x4B1E700 的结构（区间三元组与 20 字节 ID 记录）。
用法：uv run python build/audit-exp-d/06_tables.py"""
import struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
img = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "build/inputs/stock_main.bi")
s = open(img, "rb").read()
B = 0x40160000
RAM = 0xA02808000 - 0x4B13000  # file off -> RAM VA for the init data section
out = []
def p(*a):
    t = " ".join(str(x) for x in a); out.append(t); print(t)
lo, hi = 0x4B1E160, 0x4B1E700
p(f"image {img}; region file [{lo:#x},{hi:#x})")
# 1) triplets (u64 start, u64 end, u64 flag) scanned where start/end look like ROM VA 0x41xxxxxx-0x43xxxxxx
p("== 64-bit words in region that are ROM VA in [0x40C00000,0x44C73000) ==")
for a in range(lo, hi, 8):
    v = struct.unpack_from("<Q", s, a)[0]
    if 0x40C00000 <= v < 0x44C73000:
        p(f"  {a:#x} (RAM {a+RAM:#x}): {v:#x} -> file {v-B:#x}")
p("== 20-byte records (u64 id, u32 a, u32 b, u32 pad) from 0x4B1E330 ==")
a = 0x4B1E330
while a + 20 <= hi:
    i64, fa, fb, fpad = struct.unpack_from("<QIII", s, a)
    if i64 > 0xFFFF or fpad != 0:
        p(f"  stop at {a:#x}: id={i64:#x} a={fa:#x} b={fb:#x} pad={fpad:#x}; raw={s[a:a+32].hex()}")
        break
    p(f"  {a:#x} (RAM {a+RAM:#x}): id={i64}({i64:#x}) a={fa} b={fb} pad={fpad}")
    a += 20
p("== raw dump 0x4B1E480..0x4B1E560 ==")
for a in range(0x4B1E480, 0x4B1E560, 16):
    p(f"  {a:#x}: {s[a:a+16].hex(' ')}")
(ROOT / "build/audit-exp-d/06_tables.out.txt").write_text("\n".join(out) + "\n")
