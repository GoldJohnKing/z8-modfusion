"""D 组：movz/movk 立即数物化扫描。找出把给定 64 位（或 32 位）常量装进寄存器的指令组。
用法：uv run python movz.py <镜像> <目标值> [...]
只扫描代码区 [0x40160000, 0x412A31F4) 以内 4 字节对齐的字（代码段结束于 0x408BF8F0 与 0x412A31F4 之间的两段）。"""
import sys
import numpy as np
img = open(sys.argv[1], "rb").read()
base = 0x40160000
targets = [int(t, 16) for t in sys.argv[2:]]
tset = set(targets)
CODE_HI = 0x412A31F4 - base  # 文件偏移上限（数据/资源段起点）
n = min(len(img) - (len(img) % 4), CODE_HI)
arr = np.frombuffer(img[:n], dtype="<u4").astype(np.int64)
w = arr
N = len(w)
def decode(i):
    ww = int(w[i])
    sf = (ww >> 31) & 1; opc = (ww >> 29) & 3; hw = (ww >> 21) & 3; imm = (ww >> 5) & 0xFFFF; rd = ww & 31
    return sf, opc, hw, imm, rd
hits = 0
for i in range(N):
    ww = int(w[i])
    if (ww & 0xFF800000) != 0xD2800000:  # 64-bit MOVZ
        continue
    sf, opc, hw, imm, rd = decode(i)
    if hw != 0:
        continue
    val = imm; last = i; ok = True
    j = i + 1
    while j < min(N, i + 10):
        ww2 = int(w[j])
        if (ww2 & 0xFF800000) == 0xF2800000 and (ww2 & 31) == rd:  # MOVK same reg
            hw2 = (ww2 >> 21) & 3
            val = (val & ~(0xFFFF << (16 * hw2))) | (((ww2 >> 5) & 0xFFFF) << (16 * hw2))
            last = j
        elif (ww2 & 0xFF800000) == 0xD2800000 and (ww2 & 31) == rd:
            break
        j += 1
    if val in tset or (val & 0xFFFFFFFF) in tset:
        hits += 1
        print(f"movz/movk x{rd} @{base + i*4:#x}..{base + last*4:#x} = {val:#x}{' <==' if val in tset else ' (low32)'}")
    # 32-bit materializations start with MOVZ w (0x52800000) handled below
for i in range(N):
    ww = int(w[i])
    if (ww & 0xFF800000) != 0x52800000:
        continue
    hw = (ww >> 21) & 3; imm = (ww >> 5) & 0xFFFF; rd = ww & 31
    if hw != 0:
        continue
    val = imm; last = i
    j = i + 1
    while j < min(N, i + 6):
        ww2 = int(w[j])
        if (ww2 & 0xFF800000) == 0x72800000 and (ww2 & 31) == rd:
            hw2 = (ww2 >> 21) & 3
            val = (val & ~(0xFFFF << (16 * hw2))) | (((ww2 >> 5) & 0xFFFF) << (16 * hw2)); last = j
        elif (ww2 & 0xFF800000) == 0x52800000 and (ww2 & 31) == rd:
            break
        j += 1
    if val in tset:
        hits += 1
        print(f"movz/movk w{rd} @{base + i*4:#x}..{base + last*4:#x} = {val:#x} <== (32-bit)")
print("hits", hits)
