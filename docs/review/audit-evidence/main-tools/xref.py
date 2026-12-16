"""主审计组交叉引用工具：扫描镜像内全部 B/BL/B.cond/CBZ/TBZ 的直接分支目标，找指向给定地址的分支。
用法: python xref.py <image> <target_va> [<target_va> ...]   （只扫原厂代码区 0x40160000..0x40F00000 以内 4 字节对齐的字）"""
import sys, struct
import numpy as np
img = open(sys.argv[1], "rb").read(); img = img[: len(img) - (len(img) % 4)]
base = 0x40160000
targets = set(int(t, 16) for t in sys.argv[2:])
arr = np.frombuffer(img, dtype='<u4')
idx = np.arange(len(arr), dtype=np.int64)
w = arr.astype(np.int64)
pc = base + idx * 4
# B / BL : bits[30:26] == 00101
is_b = ((w >> 26) & 0x1F) == 0b00101  # bits[30:26] == 00101，同时匹配 B 和 BL
imm26 = w & 0x3FFFFFF
imm26 = np.where(imm26 >= (1 << 25), imm26 - (1 << 26), imm26)
tgt_b = pc + imm26 * 4
# B.cond : bits[30:25] == 010101
is_bc = (w & 0xFF000010) == 0x54000000  # B.cond：bits[30:24] == 0101010 且 bit4 == 0（旧掩码会把 mov w0,w23 之类的 ORR 误判）
imm19 = (w >> 5) & 0x7FFFF
imm19 = np.where(imm19 >= (1 << 18), imm19 - (1 << 19), imm19)
tgt_bc = pc + imm19 * 4
# CBZ/CBNZ (32/64): bits[30:25] == 011010 / 011011
is_cb = (((w >> 25) & 0x3F) == 0b011010) | (((w >> 25) & 0x3F) == 0b011011)
tgt_cb = pc + imm19 * 4
# TBZ/TBNZ: bits[30:24] == 0110111
is_tb = ((w >> 24) & 0x7F) == 0b0110111
imm14 = (w >> 5) & 0x3FFF
imm14 = np.where(imm14 >= (1 << 13), imm14 - (1 << 14), imm14)
tgt_tb = pc + imm14 * 4
for name, mask, tgt in (('B/BL', is_b, tgt_b), ('B.cond', is_bc, tgt_bc), ('CBZ/CBNZ', is_cb, tgt_cb), ('TBZ/TBNZ', is_tb, tgt_tb)):
    hit = mask & np.isin(tgt, list(targets))
    for i in np.nonzero(hit)[0]:
        word = int(arr[i])
        link = 'BL' if (name == 'B/BL' and (word >> 31) & 1) else name
        print(f"{link:9s} at {base + int(i) * 4:#x} -> {int(tgt[i]):#x}  word={word:08x}")
# ADRP-capable pointer words (literal pools / data) equal to target
for t in targets:
    for width, fmt in ((8, '<u8'), (4, '<u4')):
        a = np.frombuffer(img[: len(img) - (len(img) % width)], dtype=fmt).astype(np.int64)
        hits = np.nonzero(a == t)[0]
        for h in hits[:20]:
            print(f"DATA{width*8} at {base + int(h) * width:#x} == {t:#x}")
        if len(hits) > 20: print(f"  ... {len(hits)} hits for {t:#x}")
