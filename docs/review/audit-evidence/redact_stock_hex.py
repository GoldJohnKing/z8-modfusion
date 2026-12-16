"""主审计组：把审计证据里与原厂 MAIN 匹配的 >=16 字节十六进制片段替换成长度和哈希标注。
仓库原则是不携带原厂固件内容。替换后证据仍可按长度和 SHA-256 追溯。单一重复字节的片段（全 0 或全 FF）没有专有内容，保留原样。"""
import re, hashlib, sys
from pathlib import Path
stock = Path("build/inputs/stock_main.bi").read_bytes()
root = Path("docs/review/audit-evidence")
pat = re.compile(r"[0-9a-fA-F]{32,}")
tot = 0; nfiles = 0
for f in sorted(root.iterdir()):
    if not f.is_file() or f.name in ("redact_stock_hex.py",): continue
    try: text = f.read_text(encoding="utf-8")
    except UnicodeDecodeError: continue
    changed = 0
    def repl(m):
        global changed
        h = m.group(0)
        bb = bytes.fromhex(h[: len(h) // 2 * 2])
        if len(bb) >= 16 and len(set(bb)) > 1 and stock.find(bb[:16]) != -1:
            changed += 1
            return "<stock-bytes-omitted len=%d sha256=%s>" % (len(bb), hashlib.sha256(bb).hexdigest()[:16])
        return h
    new = pat.sub(repl, text)
    if changed:
        f.write_text(new, encoding="utf-8"); tot += changed; nfiles += 1
print("redacted runs", tot, "in files", nfiles)
