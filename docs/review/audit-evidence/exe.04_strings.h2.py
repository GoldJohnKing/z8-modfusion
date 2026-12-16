#!/usr/bin/env python3
"""H2 组第二轮：在 exe 里找 Nuitka onefile 负载的条目名与压缩块特征（只读）。"""
import sys
from pathlib import Path
data = Path(sys.argv[1]).read_bytes()
for pat in (b"z8aio_gui_data", b"release-manifest.json", b"Z_8_AIO_0501p1.patch", b"model-combinations.json", b"device_verified", b"F9CAEA98", b"1abff5b6", b"f17853cd", b"z8aio_gui_data/ffmpeg.exe", b"resources/input.json", b"CascadiaMono", b"Nuitka", b"onefile"):
    hits = []
    i = data.find(pat)
    while i != -1 and len(hits) < 5:
        hits.append(i)
        i = data.find(pat, i + 1)
    total = data.count(pat)
    print(f"{pat!r}: total {total}, first {[hex(h) for h in hits]}")
    for h in hits[:2]:
        print("     ctx:", data[max(0, h - 48):h + len(pat) + 40])
u16 = "device_verified".encode("utf-16-le")
print("utf16 device_verified:", data.count(u16))
# zlib / lzma / zstd 帧头统计
from collections import Counter
c = Counter()
for m in (b"\x78\xda", b"\x78\x9c", b"\x78\x01", b"\x5d\x00\x00", b"\xfd\x37\x7a\x58\x5a\x00", b"\x28\xb5\x2f\xfd", b"\x50\x2a\x4d\x18", b"\x04\x22\x4d\x18", b"\x50\x2a\x4d\x18", b"\x50\x2a\x4d\x18"):
    c[m] = data.count(m)
print("magic counts:", {m.hex(): n for m, n in c.items()})
rd = 0x27E00
print(".rdata head:", data[rd:rd + 96].hex())
print(".rdata tail:", data[0x3C35200 - 96:0x3C35200].hex())
