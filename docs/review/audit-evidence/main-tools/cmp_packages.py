"""主审计组：比较当前升级包与归档版本的封装结构、非 MAIN 模块和 card-wav 追加区。不依赖 Package 的长度检查。"""
import sys, hashlib, struct, binascii
from pathlib import Path
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "refs" / "z8-card-wav"))
from z8cardwav import envelope as z8env
M = Path("/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/build")
pk = {
    "stock": ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin",
    "cur(r32 0xF9CAEA98)": ROOT / "build/aio/Z_8_AIO_0501p1.bin",
    "arc 0x35236C7C (r31 device_verified)": M / "archive-0x35236C7C/Z_8_AIO_0501p1.bin",
    "arc 0x81EF5A99 (r31)": M / "archive-0x81EF5A99/Z_8_AIO_0501p1.bin",
    "arc 0x3F36A3C0 (r31)": M / "archive-0x3F36A3C0/Z_8_AIO_0501p1.bin",
}
stock_raw = pk["stock"].read_bytes()
tables = z8env.recover_tables(stock_raw[32:])
out = []
def p(*a): out.append(" ".join(str(x) for x in a)); 
mains = {}
for name, path in pk.items():
    raw = path.read_bytes()
    body = z8env.transform(raw[32:], tables)
    assert body[:32] == b' ' * 32
    hdr = struct.unpack_from('>4I', body, 32)
    p(f"== {name}: len={len(raw)} dir={hdr} bodyCRCok={binascii.crc_hqx(body[:-14],0)==0} sha1ok={hashlib.sha1(body+z8env.AUTH_APPEND).digest()==raw[:20]} trailer0={body[-14:]==bytes(14)}")
    cont = 208
    for i in range(5):
        nb, a, n, r0, r1 = struct.unpack_from('>16s4I', body, 48 + i * 32)
        data = body[a:a+n]
        p(f"   mod{i} {nb.rstrip(bytes(1)).decode():20s} start={a:>9} size={n:>9} r=({r0},{r1}) crc0={binascii.crc_hqx(data,0)==0} sha={hashlib.sha256(data).hexdigest()[:16]} contiguous={a==cont}")
        cont = a + n
        if i == 2: mains[name] = data[:-2]
    p(f"   tail after last module: {len(body)-cont} bytes, zero={body[cont+2:]==bytes(len(body)-cont-2)}")
p("")
p("== card-wav appended region [81807709, end) compared with current")
cur = mains["cur(r32 0xF9CAEA98)"]
for name, m in mains.items():
    if name == "stock" or name.startswith("cur"): continue
    app_c, app_o = cur[81807709:], m[81807709:]
    p(f"   {name}: appended len {len(app_o)} vs {len(app_c)}; identical={app_c==app_o}")
    if len(app_o) == len(app_c):
        diff = [i for i in range(len(app_c)) if app_c[i] != app_o[i]]
        # group into ranges
        rngs = []
        for i in diff:
            if rngs and i == rngs[-1][1]: rngs[-1][1] = i + 1
            else: rngs.append([i, i + 1])
        p(f"      differing bytes {len(diff)} in {len(rngs)} ranges (VA): " + ", ".join(f"[{0x44F6495D+a:#x},{0x44F6495D+b:#x})" for a, b in rngs[:20]))
    # first 81807709 bytes: how many differ from current
    n = sum(1 for a, b in zip(cur[:81807709], m[:81807709]) if a != b)
    p(f"   {name}: bytes differing from current inside stock-length prefix: {n}")
Path("build/audit-logs/cmp-packages.txt").write_text("\n".join(out))
print("\n".join(out))
