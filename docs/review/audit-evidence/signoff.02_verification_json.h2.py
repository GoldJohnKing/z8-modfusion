#!/usr/bin/env python3
"""H2 组第二轮：verification.json 的 35 PASS 加 1 NOT_RUN 核对。"""
import json, sys
from collections import Counter
from pathlib import Path
V = Path.cwd() / "build" / "verify-0xF9CAEA98"
for d in ("out", "out-recheck"):
    j = json.loads((V / d / "verification.json").read_text())
    checks = j["checks"]
    print(d, "tool", j.get("tool"), j.get("tool_version"), "python", j.get("python"), "platform", j.get("platform"))
    print("  first check keys:", list(checks[0].keys()))
    sk = next((k for k in checks[0] if k not in ("id", "name", "detail", "details", "message") ), None)
    for k in ("status", "ok", "passed", "state"):
        if k in checks[0]:
            sk = k
    c = Counter(ch.get(sk) for ch in checks)
    print("  status field:", sk, "count", len(checks), dict(c))
    print("  not PASS:", [(ch.get("id"), ch.get(sk)) for ch in checks if ch.get(sk) != "PASS"])
    if d == "out":
        print("  sample:", json.dumps(checks[-1], ensure_ascii=False)[:400])
        print("  manifest device_verified:", (j.get("manifest") or {}).get("device_verified") if isinstance(j.get("manifest"), dict) else j.get("manifest"))
