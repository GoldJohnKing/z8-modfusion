"""D 组：在镜像里找低 24 位（或低 N 位）等于给定值的 32 位字 / 64 位字，用于发现换了高位基址的指针。
用法：uv run python lowbits.py <镜像> <低24位值> [...]"""
import sys
import numpy as np
img = open(sys.argv[1], "rb").read()
base = 0x40160000
n4 = len(img) - (len(img) % 4)
arr = np.frombuffer(img[:n4], dtype="<u4").astype(np.int64)
for t in sys.argv[2:]:
    t = int(t, 16)
    m = t & 0xFFFFFF
    hits = np.nonzero((arr & 0xFFFFFF) == m)[0]
    print(f"low24=={m:#x}: {len(hits)} hits")
    for h in hits[:40]:
        print(f"   @{base + int(h)*4:#x} (file {int(h)*4:#x}) value={int(arr[h]):#010x}")
