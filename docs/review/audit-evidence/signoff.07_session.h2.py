#!/usr/bin/env python3
"""H2 组第二轮：核对 manual-verification.md 第九节第 4 小节引用的交互会话数字（只读）。不列目录。"""
import datetime, json, re, sys
from collections import Counter
from pathlib import Path

D = Path(sys.argv[1])
rj = D / "result.json"
j = json.loads(rj.read_text())
print("result.json mtime:", datetime.datetime.fromtimestamp(rj.stat().st_mtime).isoformat())
print("top keys (type, len):")
for k in sorted(j.keys()):
    v = j[k]
    n = len(v) if isinstance(v, (list, dict, str)) else v
    print(f"   {k:36s} {type(v).__name__:5s} {n}")
checks = j["checks"]
print("checks:", len(checks), dict(Counter(c["name"] for c in checks)), "all passed:", all(c["passed"] for c in checks))
print("error:", j["error"], "unexpected:", j.get("unexpected"), "firmware_sha256:", j["firmware_sha256"][:16])
# 输入事件：找带时间戳的输入列表
cand = []
for k, v in j.items():
    if isinstance(v, list) and v and isinstance(v[0], dict) and any(x in json.dumps(v[0])[:400].lower() for x in ("key", "button", "control", "input", "press")):
        cand.append(k)
    if isinstance(v, dict) and any(x in k.lower() for x in ("input", "control", "contact")):
        cand.append(k)
print("input-ish keys:", cand)
def find_events(o, path="", out=None, depth=0):
    if out is None:
        out = []
    if depth > 4:
        return out
    if isinstance(o, dict):
        for k, v in o.items():
            find_events(v, path + "/" + k, out, depth + 1)
    elif isinstance(o, list) and o and isinstance(o[0], dict):
        keys = set(o[0].keys())
        lk = {k.lower() for k in keys}
        if ("key" in lk or "button" in lk or "control" in lk or "action" in lk) and ({"t", "time", "elapsed_virtual_seconds", "virtual_ns", "ts", "at"} & lk or any("elapsed" in k or "virtual" in k or "time" in k for k in lk)):
            out.append((path, len(o), sorted(keys)))
    return out
ev = find_events(j)
for e in ev:
    print("   event list:", e)
nl = D / "native-live.json"
if nl.exists():
    live = json.loads(nl.read_text())
    print("native-live.json type:", type(live).__name__, (list(live.keys())[:20] if isinstance(live, dict) else len(live)))
sl = D / "stderr.log"
lines = sl.read_text(errors="replace").splitlines()
print("stderr.log lines:", len(lines), "bytes:", sl.stat().st_size)
txt = "\n".join(lines)
print("  'panic' matches:", len(re.findall(r"(?i)\bpanic\b", txt)), " 'Z8_UNKNOWN' matches:", txt.count("Z8_UNKNOWN"))
