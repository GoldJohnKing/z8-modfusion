"""D 组核查 1（修订）：Z8M1 头逐字段解码并与原厂记录头对照。"""
import hashlib, struct, sys, zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from z8aio import pcnnp, qdata
stock = (ROOT / "build/inputs/stock_main.bi").read_bytes()
SUB = ROOT / "refs/expeed7-models"
out = []
def p(*a):
    s = " ".join(str(x) for x in a); out.append(s); print(s)
p("Z8M1 header decode (u32 fields at +0x04,+0x08,+0x0C,+0x10,+0x14,+0x18,+0x1C,+0x20; u32 at +0x3C)")
for key, cat in pcnnp.CATEGORIES.items():
    rec = stock[cat.offset: cat.offset + cat.header]
    for vk, var in cat.variants.items():
        if var.file is None: continue
        raw = (SUB / "optimized_models/ipu" / var.file).read_bytes()
        f = struct.unpack_from("<8I", raw, 4)
        crc = struct.unpack_from("<I", raw, 0x3C)[0]
        mid = raw[0x24:0x3C]
        p(f"{key}:{vk} {var.file}: ver={f[0]} f08={f[1]} f0c={f[2]} body_len={f[3]} body_crc32={f[4]:#010x} f18={f[5]} hdr_len={f[6]:#x} f20={f[7]:#x}({f[7]}) zeros[0x24:0x3C]={mid == bytes(24)} hdr_crc32={crc:#010x}")
        p(f"    vs stock record: hdr_len match={f[6] == cat.header} body_len match={f[3] == cat.body} f20==int(key)={f[7] == int(key)} body_crc32(stock body)={zlib.crc32(stock[cat.offset+cat.header:cat.offset+cat.header+cat.body]) & 0xFFFFFFFF:#010x}")
        # first 64 bytes of body vs stock body first 64
        sb = stock[cat.offset + cat.header: cat.offset + cat.header + 64]
        p(f"    body[0:64]==stock body[0:64]: {raw[0x40:0x80] == sb}; body[0:64]={raw[0x40:0x80].hex()}")
        p(f"    stock body[0:64]={sb.hex()}")
(ROOT / "build/audit-exp-d/01b_z8m1.out.txt").write_text("\n".join(out) + "\n")
