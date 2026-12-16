#!/usr/bin/env python3
"""H2 组第二轮：交互会话的端口、时长、卡文件与关电时间线索（只读）。"""
import json, os, re, sys
from pathlib import Path
D = Path("/tmp/opencode/v5-ui-out-0xF9CAEA98")
print("control-endpoint.json:", (D / "control-endpoint.json").read_text())
card = Path("/tmp/opencode/v5-run-0xF9CAEA98.raw")
print("card copy exists:", card.exists(), "size:", card.stat().st_size if card.exists() else None, "mtime:", card.stat().st_mtime if card.exists() else None)
for name in ("SCSEL1.CFG", "WarmFilm.cube", "test_shutter.wav", "ZF_GRAIN.BIN"):
    print(f"  card contains {name!r} (UTF-16):", name.encode("utf-16-le") in card.read_bytes() if card.exists() else None, " (ASCII):", name.encode() in card.read_bytes() if card.exists() else None)
tpl = Path("build/cards/v5-lut-r31.raw")
print("template:", tpl.exists(), tpl.stat().st_size if tpl.exists() else None, os.path.realpath(tpl))
# stderr.log 里带时间戳的 powered_down 行
lines = (D / "stderr.log").read_text(errors="replace").splitlines()
hits = []
for i, l in enumerate(lines):
    if "powered_down" in l and ("True" in l or "true" in l):
        hits.append(i)
print("stderr lines with powered_down true:", len(hits), "first line idx:", hits[:1])
for i in hits[:2]:
    print("   ", lines[i][:260])
# 找任何带虚拟时间的行格式
for pat in (r"virtual[_ ]?(?:time|seconds|ns)", r"elapsed_virtual_seconds", r"\bt=\d", r"powered_down"):
    m = [i for i, l in enumerate(lines) if re.search(pat, l)]
    print(f"  pattern {pat!r}: {len(m)} lines", (lines[m[0]][:200] if m else ""))
# 第一次 powered_down 变 true：扫描包含 powered_down 的状态行，取第一个 True
first_true = None
for i, l in enumerate(lines):
    m = re.search(r"powered_down[^A-Za-z]*(true|True)", l)
    if m:
        first_true = i
        break
print("first line with powered_down true:", first_true, lines[first_true][:300] if first_true is not None else None)
prev = lines[max(0, (first_true or 1) - 1)][:300] if first_true else None
print("previous line:", prev)
