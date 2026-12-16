"""D 组：按 u64 打印一段区域并标注指针。用法：uv run python dump64.py <loVA> <hiVA> [image]"""
import struct, sys
img = sys.argv[3] if len(sys.argv) > 3 else "build/inputs/stock_main.bi"
s = open(img, "rb").read()
B = 0x40160000
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
for a in range(lo - B, hi - B, 8):
    v = struct.unpack_from("<Q", s, a)[0]
    tag = ""
    if 0x40160000 <= v < 0x40160000 + len(s):
        tag = f"-> file {v-B:#x}"
        if 0x41d10000 <= v < 0x41d11000 or 0x41e0f000 <= v < 0x41e10000:
            tag += " " + repr(s[v-B:v-B+24])
    print(f"{a+B:#x}: {v:#018x} {tag}")
