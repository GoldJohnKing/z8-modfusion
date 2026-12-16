
import hashlib, struct, subprocess, sys
from pathlib import Path
import numpy as np
ROOT = Path(".").resolve()
BASE = 0x40160000
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""): h.update(c)
    return h.hexdigest()
out = []
# 1. qemu binary hash
try:
    out.append(("qemu-system-aarch64", sha(ROOT / "z8-qemu/.local/build/qemu-system-aarch64")[:16], (ROOT / "z8-qemu/.local/build/qemu-system-aarch64").stat().st_size))
except Exception as e:
    out.append(("qemu", "ERR", str(e)))
# 2. EX.bi hash (audit-verification says 8ce129fa…)
try:
    out.append(("EX.bi", sha(ROOT / "z8-qemu/.local/firmware/EX.bi")[:16], (ROOT / "z8-qemu/.local/firmware/EX.bi").stat().st_size))
except Exception as e:
    out.append(("EX.bi", "ERR", str(e)))
# 3. msyh.ttc
try:
    p = Path("/mnt/c/Windows/Fonts/msyh.ttc")
    out.append(("msyh.ttc", sha(p) if p.exists() else "missing", p.stat().st_size if p.exists() else 0))
except Exception as e:
    out.append(("msyh.ttc", "ERR", str(e)))
stock = open("build/inputs/stock_main.bi", "rb").read()
base32 = open("build/base-r32/main.main", "rb").read()
base31 = open("z8-qemu/.local/firmware/MAIN_vanilla31.bi", "rb").read()
aio = open("build/aio/main.main", "rb").read()
def w(img, va): o = va - BASE; return img[o:o+4].hex()
out.append(("0x4032E130 stock/base31/base32/aio", w(stock,0x4032E130), w(base31,0x4032E130), w(base32,0x4032E130), w(aio,0x4032E130)))
out.append(("0x4032E134", w(stock,0x4032E134), w(base31,0x4032E134), w(base32,0x4032E134), w(aio,0x4032E134)))
out.append(("0x410129D0 crc16 hood", w(stock,0x410129D0), w(base32,0x410129D0), w(aio,0x410129D0)))
# 0x44DC3150 table dump (stock): 16-byte records?
o = 0x44DC3140 - BASE
out.append(("0x44DC3140..3180 stock", stock[o:o+0x40].hex()))
o = 0x44DC2E68 - BASE
out.append(("0x44DC2E68..2EA0 stock", stock[o:o+0x38].hex()))
# count records: scan from 0x44DC2E68 while records look like {u32 kind<=5, u64 addr in 0xA0.., u32 size}
# xref: who calls 0x40F9D00C (stock) and 0x40F9D06C
def xref(img, target):
    arr = np.frombuffer(img[:len(img)-(len(img)%4)], dtype="<u4").astype(np.int64)
    idx = np.arange(len(arr)); pc = BASE + idx*4
    is_b = ((arr >> 26) & 0x1F) == 0b00101
    imm = arr & 0x3FFFFFF; imm = np.where(imm >= (1<<25), imm - (1<<26), imm)
    tgt = pc + imm*4
    hit = is_b & (tgt == target)
    res = []
    for i in np.nonzero(hit)[0]:
        res.append((hex(BASE+int(i)*4), "BL" if (int(arr[i])>>31)&1 else "B"))
    return res
out.append(("stock callers of 0x40F9D00C", xref(stock, 0x40F9D00C)))
out.append(("stock callers of 0x40F9D06C", xref(stock, 0x40F9D06C)))
out.append(("stock callers of 0x40E3133C", xref(stock, 0x40E3133C)[:10]))
# 0x4032E130 callers count in stock
out.append(("stock callers of 0x4032E130", len(xref(stock, 0x4032E130))))
# Z8M1 header size check: first 64 bytes of PCNNP700.BIN vs stock record at 0x1ed0000
m = open("refs/expeed7-models/optimized_models/ipu/PCNNP700.BIN","rb").read() if (ROOT/"refs/expeed7-models/optimized_models/ipu/PCNNP700.BIN").exists() else None
if m:
    out.append(("PCNNP700.BIN len", len(m), m[:64].hex()))
    out.append(("stock@0x1ed0000 64B", stock[0x1ed0000:0x1ed0040].hex()))
    out.append(("body equal to stock after header?", m[64:64+1300972] == stock[0x1ed00f0:0x1ed00f0+1300972]))
# fonts
for f in ["CascadiaMono-Regular.ttf","SarasaUiSC-Bold.ttf","SarasaUiSC-Regular.ttf"]:
    p = ROOT/"build/inputs/fonts"/f
    out.append((f, p.stat().st_size, sha(p)[:16]))
for r in out: print(r)
