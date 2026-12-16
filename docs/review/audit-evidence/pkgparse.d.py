"""D 组：解析变长升级包（不依赖 z8cardwav.Package 的定长检查），取回 MAIN。"""
import sys, struct
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "refs/z8-card-wav"))
from z8cardwav import envelope as z8env
_stock = None
def stock_tables():
    global _stock
    if _stock is None:
        _stock = z8env.Package((ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin").read_bytes())
    return _stock.tables, _stock
def parse(pkg_bytes):
    tables, sp = stock_tables()
    assert pkg_bytes[20:32] == z8env.OUTER_FIELD
    body = z8env.transform(pkg_bytes[32:], tables)
    assert body[:32] == b" " * 32 and struct.unpack_from(">4I", body, 32) == (5, 208, 0, 0)
    mods = []
    at = 208
    for i in range(5):
        label, start, size, r0, r1 = struct.unpack_from(">16s4I", body, 48 + i * 32)
        assert (start, r0, r1) == (at, 0, 0)
        data = body[start:start + size]
        mods.append((label.rstrip(b"\0").decode(), start, size, data))
        at = start + size
    assert at + 16 == len(body), (at, len(body))
    return mods, body
def main_of(pkg_bytes):
    mods, body = parse(pkg_bytes)
    eg = mods[2][3]
    return eg[:-2], mods, body
