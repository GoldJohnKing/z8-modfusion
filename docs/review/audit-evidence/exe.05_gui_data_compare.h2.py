#!/usr/bin/env python3
"""H2 组第二轮：只读核对主检出 build/gui-data 与 HEAD 源码生成的数据目录，并读 exe 的 PE 版本信息（不运行 exe）。"""
import hashlib, json, subprocess, sys
from pathlib import Path

MAIN = Path("/home/gjk/git-repos/Nikon_Z8_AIO_Firmware")
ROOT = Path.cwd()
BUILT = ROOT / "build" / "audit-exp-h2" / "gui-data"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

def listing(d):
    return sorted(str(p.relative_to(d)) for p in Path(d).rglob("*") if p.is_file())

a, b = listing(MAIN / "build" / "gui-data"), listing(BUILT)
print("main gui-data files:", len(a), " HEAD-built files:", len(b))
print("only in main:", sorted(set(a) - set(b)))
print("only in HEAD build:", sorted(set(b) - set(a)))
diff = [f for f in set(a) & set(b) if sha(MAIN / "build" / "gui-data" / f) != sha(BUILT / f)]
print("same name, different content:", sorted(diff))
for f in ("release-manifest.json", "Z_8_AIO_0501p1.patch", "model-combinations.json", "model-info.json", "ffmpeg.exe"):
    p = MAIN / "build" / "gui-data" / f
    q = BUILT / f
    print(f"  {f:28s} main {p.stat().st_size if p.exists() else '-'} {sha(p)[:24] if p.exists() else '-'} | HEAD {q.stat().st_size if q.exists() else '-'} {sha(q)[:24] if q.exists() else '-'}")
m1 = (MAIN / "build" / "gui-data" / "release-manifest.json").read_bytes()
m2 = (ROOT / "release-manifest.json").read_bytes()
print("main gui-data manifest == HEAD release-manifest.json:", m1 == m2)
man = json.loads(m1)
print("  build_id", man["build_id"], "device_verified", man["device_verified"], "patch sha", man["patch"]["sha256"][:16])
ff = MAIN / "build" / "ffmpeg-slim" / "win64" / "ffmpeg.exe"
print("ffmpeg-slim/win64/ffmpeg.exe:", ff.stat().st_size, sha(ff))
print("gui-data top-level dirs in main:", sorted(p.name for p in (MAIN / "build" / "gui-data").iterdir()))

exe = MAIN / "build" / "gui" / "z8-modfusion-gui-v1.1.0-win64.exe"
d = exe.read_bytes()
print("exe:", exe.stat().st_size, hashlib.sha256(d).hexdigest())
import datetime
print("exe mtime:", datetime.datetime.fromtimestamp(exe.stat().st_mtime).isoformat(), " selfcheck-report mtime:", datetime.datetime.fromtimestamp((MAIN / "build" / "gui" / "selfcheck-report.txt").stat().st_mtime).isoformat())
# PE 时间戳与版本信息
import struct
pe_off = struct.unpack_from("<I", d, 0x3C)[0]
ts = struct.unpack_from("<I", d, pe_off + 8)[0]
print("PE TimeDateStamp:", ts, datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat() if ts else "")
for name in ("FileVersion", "ProductVersion", "ProductName", "CompanyName", "OriginalFilename"):
    key = name.encode("utf-16-le") + b"\x00\x00"
    i = d.find(key)
    if i == -1:
        print("  ", name, "not found")
        continue
    j = i + len(key)
    while d[j:j + 2] == b"\x00\x00":
        j += 2
    v = d[j:j + 120].decode("utf-16-le", "replace").split("\x00")[0]
    print("  ", name, "=", v)
