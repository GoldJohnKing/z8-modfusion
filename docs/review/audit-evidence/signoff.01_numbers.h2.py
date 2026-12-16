#!/usr/bin/env python3
"""H2 组第二轮：第九节第 1、2 小节数字的独立复算（只读，按区域聚合）。"""
import hashlib, json, struct, sys
from collections import Counter
from pathlib import Path
import numpy as np

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "src"))
V = ROOT / "build" / "verify-0xF9CAEA98"
MAIN = Path("/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/build")
OLD = MAIN / "archive-0x81EF5A99" / "main.main"

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def load(p):
    b = Path(p).read_bytes()
    return np.frombuffer(b, dtype=np.uint8), hashlib.sha256(b).hexdigest(), len(b)

print("== files")
for name, p in (("verify/aio/main.main", V / "aio" / "main.main"),
                ("verify/aio/Z_8_AIO_0501p1.bin", V / "aio" / "Z_8_AIO_0501p1.bin"),
                ("verify/patch/Z_8_AIO_0501p1.patch", V / "patch" / "Z_8_AIO_0501p1.patch"),
                ("verify/aio-base/main.main", V / "aio-base" / "main.main"),
                ("build/aio/main.main", ROOT / "build/aio/main.main"),
                ("build/aio/Z_8_AIO_0501p1.bin", ROOT / "build/aio/Z_8_AIO_0501p1.bin"),
                ("build/aio/Z_8_AIO_0501p1.patch", ROOT / "build/aio/Z_8_AIO_0501p1.patch"),
                ("verify/out/Z_8_AIO_0501p1.bin", V / "out" / "Z_8_AIO_0501p1.bin"),
                ("verify/out-recheck/Z_8_AIO_0501p1.bin", V / "out-recheck" / "Z_8_AIO_0501p1.bin"),
                ("archive-0x81EF5A99/main.main", OLD),
                ("archive-0x81EF5A99/Z_8_AIO_0501p1.bin", MAIN / "archive-0x81EF5A99" / "Z_8_AIO_0501p1.bin"),
                ("archive-0x35236C7C/Z_8_AIO_0501p1.bin", MAIN / "archive-0x35236C7C" / "Z_8_AIO_0501p1.bin"),
                ("archive-0x3F36A3C0/Z_8_AIO_0501p1.bin", MAIN / "archive-0x3F36A3C0" / "Z_8_AIO_0501p1.bin")):
    if p.exists():
        print(f"  {name:42s} {p.stat().st_size:12d}  {sha(p)}")
    else:
        print(f"  {name:42s} MISSING")

man = json.loads((ROOT / "release-manifest.json").read_text())
print("== manifest")
print("  build_id", man["build_id"], "base", man["base_build_id"], "device_verified", man["device_verified"])
for k in ("patch", "target_main", "output", "stock_package", "base_main", "combinations"):
    e = man.get(k)
    if isinstance(e, dict):
        print("  ", k, {kk: (vv[:20] if isinstance(vv, str) and len(vv) > 44 else vv) for kk, vv in e.items() if kk != "role"})

from z8aio.identity import BUILD_ID_OFF
from z8aio.models import CATEGORIES, body_offset
new, _, _ = load(V / "aio" / "main.main")
old, _, _ = load(OLD)
base, _, _ = load(V / "aio-base" / "main.main")
bid = lambda a: f"0x{struct.unpack_from('<I', a, BUILD_ID_OFF)[0]:08X}"
print("== build ids", "BUILD_ID_OFF", hex(BUILD_ID_OFF), "new", bid(new), "old", bid(old), "base", bid(base))

regions = [(body_offset(c), body_offset(c) + c.body, f"{c.key}") for c in CATEGORIES.values()]
regions.append((BUILD_ID_OFF, BUILD_ID_OFF + 4, "build_id"))
def owner(off):
    for lo, hi, name in regions:
        if lo <= off < hi:
            return name
    return "OUTSIDE"

for label, other in (("old 0x81EF5A99", old), ("base 0x97D1176C", base)):
    idx = np.flatnonzero(new != other)
    per = Counter(owner(int(i)) for i in idx)
    print(f"== new vs {label}: differing bytes = {int(idx.size)}")
    for k, v in sorted(per.items(), key=lambda kv: -kv[1]):
        lo, hi = next((lo, hi) for lo, hi, n in regions if n == k)
        print(f"   {k:10s} region [0x{lo:X}, 0x{hi:X}) len={hi-lo} differing={v}")
    out = [int(i) for i in idx if owner(int(i)) == "OUTSIDE"]
    print(f"   differing bytes outside the named regions: {len(out)}", (hex(out[0]), hex(out[-1])) if out else "")
    if label.startswith("old"):
        tot = sum(next(hi - lo for lo, hi, n in regions if n == k) for k in per)
        print(f"   total length of regions that differ = {tot}")

print("== category table")
for cat in CATEGORIES.values():
    off = body_offset(cat)
    print(f"   {cat.key:10s} offset=0x{off:X} body={cat.body} default={cat.default_variant}")
for key in ("qdata_ani", "qdata_veh"):
    cat = CATEGORIES[key]
    off = body_offset(cat)
    for label, img in (("new", new), ("old", old), ("base", base)):
        h = hashlib.sha256(img[off:off + cat.body].tobytes()).hexdigest()
        tag = [n for n, v in cat.variants.items() if v.file and v.file_sha256 == h]
        print(f"   {key} {label:4s} body sha256={h} -> variant {tag} {'STOCK' if h == cat.stock_sha256 else ''}")
    src = ROOT / "refs" / "expeed7-models" / "optimized_models" / "neupro_s"
    for vname, v in cat.variants.items():
        if v.file:
            p = src / v.file
            print(f"   {key} {vname} source file len={p.stat().st_size if p.exists() else 'MISSING'} sha256={sha(p)[:20] if p.exists() else ''}")

print("== verification.json")
for d in ("out", "out-recheck"):
    j = json.loads((V / d / "verification.json").read_text())
    checks = j["checks"]
    c = Counter(ch.get("result") for ch in checks)
    print(f"  {d}: result={j['result']} build_id={j.get('build_id')} mode={j.get('mode')} checks={len(checks)} {dict(c)}")
    print("     non-PASS:", [(ch.get("id") or ch.get("name"), ch.get("result")) for ch in checks if ch.get("result") != "PASS"])
    print("     output:", {k: (v[:20] if isinstance(v, str) and len(v) > 44 else v) for k, v in (j.get("output") or {}).items() if k != "role"})
    print("     model_selection:", j.get("model_selection"), "combination_key:", str(j.get("combination_key"))[:90])
