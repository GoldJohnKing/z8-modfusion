#!/usr/bin/env python3
"""H2 组第二轮：读 exe 的 PE 链接器版本与 Rich 头（只读，不运行 exe）。"""
import struct, sys
from pathlib import Path

def rich(d):
    pe_off = struct.unpack_from("<I", d, 0x3C)[0]
    maj, mnr = d[pe_off + 24 + 2], d[pe_off + 24 + 3]
    print("  LinkerVersion:", f"{maj}.{mnr}")
    # Rich header: 位于 DOS stub 到 PE 头之间，以 "Rich" 结尾，前面有 "DanS" 及 XOR key
    end = d.find(b"Rich", 0, pe_off)
    if end == -1:
        print("  Rich header: not found")
        return
    key = struct.unpack_from("<I", d, end + 4)[0]
    start = end - 4
    while start >= 0:
        if struct.unpack_from("<I", d, start)[0] ^ key == 0x536E6144:  # "DanS"
            break
        start -= 4
    n = (end - start - 8) // 8
    from collections import Counter
    c = Counter()
    for i in range(n):
        a, b = struct.unpack_from("<II", d, start + 16 + 8 * i)
        a ^= key
        b ^= key
        c[(a >> 24, a & 0xFFFF, b & 0x5FFFFFFF)] += 1
    prods = sorted({(p, build) for (p, _sp, build), _ in c.items()})
    print("  Rich header products (prod_id, build):", prods)
    print("  Rich counts:", {(p, b): n for (p, sp, b), n in c.items()})

for p in sys.argv[1:]:
    d = Path(p).read_bytes()
    print(Path(p).name, len(d))
    rich(d)
