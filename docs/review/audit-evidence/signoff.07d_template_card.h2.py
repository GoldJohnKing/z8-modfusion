#!/usr/bin/env python3
from pathlib import Path
t = Path("build/cards/v5-lut-r31.raw").read_bytes()
for name in ("SCSEL1.CFG", "FENESTRA", "WarmFilm.cube", "SAFE.FLAG", "test_shutter.wav", "CUSTOM_SOUND"):
    print(f"{name!r}: utf16={name.encode('utf-16-le') in t} ascii={name.encode() in t}")
