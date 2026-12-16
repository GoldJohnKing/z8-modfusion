import math, struct
from pathlib import Path
M = Path(__file__).resolve().parent / "media"
n = 24000
data = bytearray()
for i in range(n):
    v = int(round(math.sin(2 * math.pi * 440 * i / 48000) * 0.9 * 32767))
    data += struct.pack("<hh", v, 0)
fmt = struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16)
body = b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(data)) + bytes(data)
(M / "w_right_channel_silent.wav").write_bytes(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body)
print("ok")