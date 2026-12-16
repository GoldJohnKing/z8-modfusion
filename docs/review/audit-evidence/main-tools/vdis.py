"""主审计组反汇编工具：python dis.py <image> <start_va> <stop_va>"""
import sys, capstone
img, start, stop = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
base = 0x40160000
data = open(img, 'rb').read()[start - base: stop - base]
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
for i in md.disasm(data, start):
    print(f"{i.address:#x}: {i.bytes.hex()}  {i.mnemonic:8s} {i.op_str}")
