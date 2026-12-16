#!/usr/bin/env python3
"""H2 组第二轮：在整个 exe 文件里找 zstd 帧并解压（只读，不运行 exe）。"""
import ctypes, ctypes.util, hashlib, sys
from pathlib import Path

EXE = Path(sys.argv[1])
OUT = Path(sys.argv[2])
data = EXE.read_bytes()
z = ctypes.CDLL(ctypes.util.find_library("zstd"))
z.ZSTD_decompress.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
z.ZSTD_decompress.restype = ctypes.c_size_t
z.ZSTD_getFrameContentSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
z.ZSTD_getFrameContentSize.restype = ctypes.c_ulonglong
z.ZSTD_isError.argtypes = [ctypes.c_size_t]
z.ZSTD_isError.restype = ctypes.c_uint
z.ZSTD_getErrorName.argtypes = [ctypes.c_size_t]
z.ZSTD_getErrorName.restype = ctypes.c_char_p

ZM = b"\x28\xb5\x2f\xfd"
hits = []
i = data.find(ZM)
while i != -1 and len(hits) < 5000:
    hits.append(i)
    i = data.find(ZM, i + 1)
print("zstd magic hits:", len(hits), "first:", [hex(h) for h in hits[:8]])
done = False
for h in hits:
    src = data[h:h + 70_000_000]
    buf = ctypes.create_string_buffer(src[:64])
    size = z.ZSTD_getFrameContentSize(buf, 64)
    if size in (0xFFFFFFFFFFFFFFFF, 0xFFFFFFFFFFFFFFFE) or size < 1_000_000:
        continue
    print(f"  frame at 0x{h:X}: content size {size}")
    dst = ctypes.create_string_buffer(size + 1024)
    got = z.ZSTD_decompress(dst, size, src, len(src))
    if z.ZSTD_isError(got):
        print("   decompress error:", z.ZSTD_getErrorName(got))
        continue
    payload = dst.raw[:got]
    print(f"   decompressed {got}")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "payload.bin").write_bytes(payload)
    (OUT / "payload.offset.txt").write_text(f"exe=0x{h:X} compressed_bytes_available={len(src)} decompressed={got}\n")
    done = True
    break
if not done:
    print("no decodable frame")
    sys.exit(2)

key = b'"device_verified"'
pos = 0
n = 0
while True:
    k = payload.find(key, pos)
    if k == -1:
        break
    n += 1
    print("  device_verified hit", n, "at", k, ":", payload[max(0, k - 60):k + 30])
    pos = k + 1
    if n > 12:
        break
for pat in (b'"build_id": "0x', b'F9CAEA98', b'1abff5b6', b'f17853cd', b'Z_8_AIO_0501p1.patch', b'release-manifest.json'):
    c = payload.count(pat)
    print(f"  count {pat!r}: {c}")
