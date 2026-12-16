"""主审计组：扫描 ADRP(+ADD/LDR) 对给定地址的引用。用法: python adrp.py <image> <VA...>"""
import sys, numpy as np
img = open(sys.argv[1], "rb").read(); img = img[: len(img) - len(img) % 4]
base = 0x40160000
arr = np.frombuffer(img, dtype="<u4").astype(np.int64)
n = len(arr)
pc = base + np.arange(n) * 4
is_adrp = (arr & 0x9F000000) == 0x90000000
immlo = (arr >> 29) & 3
immhi = (arr >> 5) & 0x7FFFF
imm = (immhi << 2) | immlo
imm = np.where(imm >= (1 << 20), imm - (1 << 21), imm)   # 21-bit signed
page = (pc & ~0xFFF) + (imm << 12)
rd = arr & 31
targets = [int(t, 16) for t in sys.argv[2:]]
for t in targets:
    tp = t & ~0xFFF
    hits = np.nonzero(is_adrp & (page == tp))[0]
    print(f"target {t:#x}: {len(hits)} adrp to page {tp:#x}")
    shown = 0
    for i in hits:
        w = arr[i]; r = int(rd[i])
        # look ahead up to 4 instr for ADD rd, rd, #imm12 (64-bit: 0x91000000 mask 0xFF800000, shift bit 22) or LDR (unsigned off) 64/32-bit
        for k in range(1, 5):
            if i + k >= n: break
            x = arr[i + k]
            rn = (int(x) >> 5) & 31
            if rn != r: continue
            if (int(x) & 0xFF800000) == 0x91000000:   # ADD (immediate), 64-bit, shift 0
                off = (int(x) >> 10) & 0xFFF
                if int(x) & (1 << 22): off <<= 12
                if tp + off == t:
                    print(f"  {base + int(i) * 4:#x}: adrp x{r}, {tp:#x}; {base + int(i + k) * 4:#x}: add x{r}, x{r}, #{off:#x}  -> {t:#x}")
                    shown += 1
            elif (int(x) & 0xFFC00000) in (0xF9400000, 0xB9400000):  # LDR xt/wt, [xn, #imm12]
                off = ((int(x) >> 10) & 0xFFF) * (8 if (int(x) & 0xFFC00000) == 0xF9400000 else 4)
                if tp + off == t:
                    print(f"  {base + int(i) * 4:#x}: adrp x{r}, {tp:#x}; {base + int(i + k) * 4:#x}: ldr [x{r}, #{off:#x}]  -> {t:#x}")
                    shown += 1
        if shown > 40: print("  ..."); break
