"""D 组：统计 stock MAIN 内全部 ADRP 目标页，找落在给定 VA 区间内的；并列出区间内所有 64 位值在 MAIN VA 范围内的字（可能的指针表）。
用法：uv run python build/audit-exp-d/adrp_pages.py <镜像> <loVA> <hiVA>
"""
import sys
import numpy as np
img = open(sys.argv[1], "rb").read()
n = len(img) - (len(img) % 4)
base = 0x40160000
lo, hi = int(sys.argv[2], 16), int(sys.argv[3], 16)
arr = np.frombuffer(img[:n], dtype="<u4").astype(np.int64)
idx = np.arange(len(arr), dtype=np.int64)
pc = base + idx * 4
w = arr
is_adrp = (w & 0x9F000000) == 0x90000000
rd = w & 31
immlo = (w >> 29) & 3
immhi = (w >> 5) & 0x7FFFF
imm = (immhi << 2) | immlo
imm = np.where(imm & (1 << 20), imm - (1 << 21), imm)
page = (pc & ~0xFFF) + (imm << 12)
pages = page[is_adrp]
pcs = pc[is_adrp]
sel = (pages >= lo) & (pages <= hi)
print(f"ADRP count total={len(pages)}; pages in [{lo:#x},{hi:#x}]: {sel.sum()}")
for k in np.nonzero(sel)[0][:200]:
    print(f"  ADRP @{int(pcs[k]):#x} -> page {int(pages[k]):#x}")
is_adr = (w & 0x9F000000) == 0x10000000
a_imm = (((w >> 5) & 0x7FFFF) << 2) | ((w >> 29) & 3)
a_imm = np.where(a_imm & (1 << 20), a_imm - (1 << 21), a_imm)
adr_tgt = pc + a_imm
sel2 = is_adr & (adr_tgt >= lo) & (adr_tgt <= hi)
print(f"ADR in range: {sel2.sum()}")
for k in np.nonzero(sel2)[0][:200]:
    print(f"  ADR @{base + int(k)*4:#x} -> {int(adr_tgt[k]):#x}")
# pointers into [lo,hi) stored as 64-bit words anywhere in image
a8 = np.frombuffer(img[: len(img) - (len(img) % 8)], dtype="<u8").astype(np.int64)
s3 = (a8 >= lo) & (a8 < hi)
print(f"64-bit words pointing into range: {s3.sum()}")
for k in np.nonzero(s3)[0][:200]:
    print(f"  @{base + int(k)*8:#x} -> {int(a8[k]):#x}")
# 32-bit words (file offsets or low halves)
s4 = (arr >= (lo - base)) & (arr < (hi - base))
print(f"32-bit words equal to file offsets in range: {s4.sum()}")
for k in np.nonzero(s4)[0][:100]:
    print(f"  @{base + int(k)*4:#x} -> file_off {int(arr[k]):#x} (VA {int(arr[k])+base:#x})")
