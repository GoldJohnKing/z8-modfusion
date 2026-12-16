#!/usr/bin/env python3
"""H2 组第二轮：交互会话的按键时间、关电时间、启动参数（只读）。"""
import json, sys
from pathlib import Path
D = Path(sys.argv[1])
j = json.loads((D / "result.json").read_text())
ev = j["native_interactive_inputs"]
print("inputs:", len(ev))
print("first:", json.dumps(ev[0], ensure_ascii=False)[:300])
print("last :", json.dumps(ev[-1], ensure_ascii=False)[:300])
def tsec(e):
    for k in ("elapsed_virtual_seconds", "virtual_seconds", "t"):
        if k in e:
            return float(e[k])
    if "virtual_ns" in e:
        return e["virtual_ns"] / 1e9
    for k, v in e.items():
        if "virtual" in k.lower() and isinstance(v, (int, float)):
            return v / 1e9 if v > 1e6 else v
    return None
ts = [tsec(e) for e in ev]
print("input times (virtual s): first", ts[0], "last", ts[-1], "min", min(t for t in ts if t is not None), "max", max(t for t in ts if t is not None))
from collections import Counter
print("input kinds:", dict(Counter(str(e.get("key") or e.get("button") or e.get("control") or e.get("kind") or e.get("action")) for e in ev)))
samples = j["native_samples"]
print("samples:", len(samples), "sample keys:", sorted(samples[0].keys())[:20])
def stsec(s):
    for k in ("elapsed_virtual_seconds", "virtual_seconds", "t", "virtual_time"):
        if k in s:
            return float(s[k])
    if "virtual_ns" in s:
        return s["virtual_ns"] / 1e9
    for k, v in s.items():
        if "virtual" in k.lower() and isinstance(v, (int, float)):
            return v / 1e9 if v > 1e6 else v
    return None
pd = [(stsec(s), s.get("powered_down")) for s in samples]
first_pd = next((t for t, p in pd if p), None)
print("first powered_down sample at virtual s:", first_pd, " last sample at:", pd[-1][0])
print("powered_down value set:", dict(Counter(str(p) for _, p in pd)))
cmd = j["command"]
print("port arg:", [a for a in cmd if "8778" in a], " port-ish:", [a for a in cmd if "port" in a.lower()][:6])
print("kernel:", [a for a in cmd if a.endswith("main.main")])
print("native_controls:", j["native_controls"], "native_mode_controls:", j["native_mode_controls"], "native_powered_down:", j["native_powered_down"])
pc = j["persistent_card"]
print("persistent_card:", {k: (v if not isinstance(v, (list, dict)) else (type(v).__name__, len(v))) for k, v in pc.items()})
print("card files mentions SCSEL1:", "SCSEL1" in json.dumps(pc), " count:", json.dumps(pc).count("SCSEL1.CFG"))
caps = j["captures"]
print("captures:", len(caps), "first:", json.dumps(caps[0], ensure_ascii=False)[:200])
# 进入拍摄就绪：找第一个含 ready 字样的样本键
s0 = samples[0]
print("sample[0]:", json.dumps(s0, ensure_ascii=False)[:500])
