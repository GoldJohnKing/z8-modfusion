"""D 组核查 2c：按 24 字节记录解码 0x4B1E168 起的各张表（代码里以 0x18 为步长、取 +0 的 u64 与 +0x10 的 u32）。
用法：uv run python build/audit-exp-d/06b_tables24.py"""
import struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
img = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "build/inputs/stock_main.bi")
s = open(img, "rb").read()
B = 0x40160000
RAM = 0xA02808000 - 0x4B13000
out = []
def p(*a):
    t = " ".join(str(x) for x in a); out.append(t); print(t)
def rec24(off):
    a, b, c, d = struct.unpack_from("<QQII", s, off)
    return a, b, c, d
for name, base in (("D 0x4B1E258", 0x4B1E258), ("C 0x4B1E244", 0x4B1E244), ("B 0x4B1E218", 0x4B1E218), ("A 0x4B1E168", 0x4B1E168)):
    p(f"== table {name} as 24-byte records ==")
    for i in range(0, 9):
        off = base + 24 * i
        if off + 24 > 0x4B1E330 + 0x150:
            break
        a, b, c, d = rec24(off)
        tag = ""
        if 0x40C00000 <= a < 0x44C73000: tag += f" f0->file {a-B:#x}"
        if 0x40C00000 <= b < 0x44C73000: tag += f" f1->file {b-B:#x}"
        p(f"  [{i}] @{off:#x} (RAM {off+RAM:#x}): f0={a:#x} f1={b:#x} f2={c:#x}({c}) f3={d:#x}{tag}")
p("== 8-byte records (u32 id, u32 idx) from 0x4B1E1C8 to 0x4B1E258 ==")
for off in range(0x4B1E1C8, 0x4B1E258, 8):
    a, b = struct.unpack_from("<II", s, off)
    p(f"  @{off:#x} (RAM {off+RAM:#x}): ({a:#x}={a}, {b})")
(ROOT / "build/audit-exp-d/06b_tables24.out.txt").write_text("\n".join(out) + "\n")
