"""D 组引用扫描：在 MAIN 里找指向给定 VA（或其所在页）的代码与数据引用。
用法：uv run python build/audit-exp-d/refscan.py <镜像> <目标VA> [目标VA...]
扫描项：
  ADRP+ADD / ADRP+LDR(imm, 64/32) 在其后 8 条指令内（rn == adrp.rd）
  ADR
  LDR literal (32/64) 的字面量等于目标
  64 位字 / 32 位字（4 字节对齐）等于目标
"""
import sys, struct
import numpy as np

img = open(sys.argv[1], "rb").read()
n = len(img) - (len(img) % 4)
base = 0x40160000
targets = [int(t, 16) for t in sys.argv[2:]]
tset = set(targets)
arr = np.frombuffer(img[:n], dtype="<u4").astype(np.int64)
idx = np.arange(len(arr), dtype=np.int64)
pc = base + idx * 4
w = arr

# ADRP
is_adrp = (w & 0x9F000000) == 0x90000000
rd = w & 31
immlo = (w >> 29) & 3
immhi = (w >> 5) & 0x7FFFF
imm = (immhi << 2) | immlo
imm = np.where(imm & (1 << 20), imm - (1 << 21), imm)
page = (pc & ~0xFFF) + (imm << 12)
adrp_pages = page[is_adrp]
adrp_pc = pc[is_adrp]
adrp_rd = rd[is_adrp]
adrp_w = w[is_adrp]
# ADR
is_adr = (w & 0x9F000000) == 0x10000000
a_imm = ((w >> 5) & 0x7FFFF) << 2 | ((w >> 29) & 3)
a_imm = np.where(a_imm & (1 << 20), a_imm - (1 << 21), a_imm)
adr_tgt = pc + a_imm

want_pages = {t & ~0xFFF for t in targets}
print("== ADR/ADRP whose target page equals a target page ==")
# for each adrp with page in want_pages, look ahead for ADD/LDR with same reg
sel = np.isin(adrp_pages, list(want_pages))
for k in np.nonzero(sel)[0]:
    p = int(adrp_pc[k]); r = int(adrp_rd[k]); pg = int(adrp_pages[k])
    i0 = (p - base) // 4
    desc = []
    for j in range(1, 9):
        if i0 + j >= len(w):
            break
        ww = int(w[i0 + j])
        op = ww & 0xFF800000
        if (ww & 0xFF800000) == 0x91000000 and ((ww >> 5) & 31) == r:  # ADD imm 64
            imm12 = (ww >> 10) & 0xFFF
            sh = (ww >> 22) & 1
            tgt = pg + (imm12 << (12 if sh else 0))
            desc.append(f"ADD @{base + (i0+j)*4:#x} -> {tgt:#x} {'<==' if tgt in tset else ''}")
        elif (ww & 0xFF800000) == 0x11000000 and ((ww >> 5) & 31) == r:  # ADD imm 32
            imm12 = (ww >> 10) & 0xFFF
            tgt = pg + (imm12 << (12 if ((ww >> 22) & 1) else 0))
            desc.append(f"ADD(w) @{base + (i0+j)*4:#x} -> {tgt:#x} {'<==' if tgt in tset else ''}")
        elif (ww & 0xFFC00000) == 0xF9400000 and ((ww >> 5) & 31) == r:  # LDR xt, [xn, #imm]
            imm12 = ((ww >> 10) & 0xFFF) << 3
            tgt = pg + imm12
            desc.append(f"LDR(x) @{base + (i0+j)*4:#x} -> [{tgt:#x}] {'<==' if tgt in tset else ''}")
        elif (ww & 0xFFC00000) == 0xB9400000 and ((ww >> 5) & 31) == r:  # LDR wt
            imm12 = ((ww >> 10) & 0xFFF) << 2
            tgt = pg + imm12
            desc.append(f"LDR(w) @{base + (i0+j)*4:#x} -> [{tgt:#x}] {'<==' if tgt in tset else ''}")
        elif (ww & 0xFF800000) == 0x90000000:
            break
    if desc:
        print(f"ADRP @{p:#x} x{r} = {pg:#x}: " + "; ".join(desc))

print("== ADR exact ==")
for k in np.nonzero(is_adr & np.isin(adr_tgt, list(tset)))[0]:
    print(f"ADR @{base + int(k)*4:#x} -> {int(adr_tgt[k]):#x}")

print("== LDR literal ==")
is_lit32 = (w & 0xFF000000) == 0x58000000
is_lit64 = (w & 0xFF000000) == 0x5C000000
for mask, width in ((is_lit32, 4), (is_lit64, 8)):
    ii = np.nonzero(mask)[0]
    for k in ii:
        i = int(k)
        imm19 = (int(w[i]) >> 5) & 0x7FFFF
        if imm19 & (1 << 18):
            imm19 -= 1 << 19
        lit = base + i * 4 + imm19 * 4
        off = lit - base
        if 0 <= off <= n - width:
            val = int.from_bytes(img[off:off + width], "little")
            if val in tset:
                print(f"LDR lit{width*8} @{base + i*4:#x} -> [{lit:#x}] = {val:#x}")

print("== 64-bit words ==")
a8 = np.frombuffer(img[: len(img) - (len(img) % 8)], dtype="<u8").astype(np.int64)
for t in targets:
    hits = np.nonzero(a8 == t)[0]
    print(f"{t:#x}: {len(hits)} hits: " + " ".join(f"{base + int(h)*8:#x}" for h in hits[:60]))
print("== 32-bit words (4-byte aligned, any slot) ==")
for t in targets:
    hits = np.nonzero(arr == t)[0]
    print(f"{t:#x}: {len(hits)} hits: " + " ".join(f"{base + int(h)*4:#x}" for h in hits[:60]))
