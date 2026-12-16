#!/usr/bin/env python3
"""H 组事实抽取脚本：从文档和源码注释里抽取哈希、Build ID、地址、字节数、提交 SHA，与事实来源比对。
输出 build/audit-exp-h/facts_raw.tsv（之后由 02_review.py 整理成 doc-facts.h.tsv）。"""
import ast, hashlib, json, os, re, subprocess, sys, tokenize, io
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/audit-exp-h"
EV = ROOT / "docs/review/audit-evidence"

def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()

# ---------------- 1. 事实来源池 ----------------
hash_pool = defaultdict(set)   # 64-hex lower -> labels
size_pool = defaultdict(set)   # int -> labels
buildid_pool = defaultdict(set)
commit_pool = set()            # all prefixes 7..40 of all commits
addr_pool = defaultdict(set)   # int -> labels

def add_hash(h, label):
    h = h.strip().lower()
    if re.fullmatch(r"[0-9a-f]{64}", h):
        hash_pool[h].add(label)

def add_size(n, label):
    if isinstance(n, int) and n > 0:
        size_pool[n].add(label)

def add_bid(b, label):
    b = b.strip().lower()
    if re.fullmatch(r"0x[0-9a-f]{8}", b):
        buildid_pool[b].add(label)

# 1a. 磁盘文件（本组亲自计算）
disk_files = [
    "build/aio/Z_8_AIO_0501p1.bin", "build/aio/Z_8_AIO_0501p1.patch", "build/aio/main.main",
    "build/base-r32/main.main", "build/base-r32/Z_8_0417.bin",
    "build/inputs/stock_main.bi", "z8-qemu/.local/firmware/Z_8_0311.bin",
    "release-manifest.json", "model-combinations.json",
    "build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip",
    "build/ffmpeg-slim/win64/ffmpeg.exe",
    "LICENSE", "assets/app.ico", "assets/github.svg", "assets/help.svg",
    "assets/FFmpeg-NOTICE.md",
]
disk_files += [str(p.relative_to(ROOT)) for p in (ROOT / "build/gui-data").rglob("*") if p.is_file()]
disk_files += [str(p.relative_to(ROOT)) for p in (ROOT / "build/inputs/fonts").rglob("*") if p.is_file()]
for rel in disk_files:
    p = ROOT / rel
    if p.is_file():
        add_hash(sha256_file(p), "disk:" + rel)
        add_size(p.stat().st_size, "disk:" + rel)

# expeed7-models 仓库里的模型文件
for p in (ROOT / "refs/expeed7-models").rglob("*.BIN"):
    rel = str(p.relative_to(ROOT))
    add_hash(sha256_file(p), "disk:" + rel)
    add_size(p.stat().st_size, "disk:" + rel)

# 1b. JSON
man = json.loads((ROOT / "release-manifest.json").read_text(encoding="utf-8"))
def walk_json(o, path, src):
    if isinstance(o, dict):
        for k, v in o.items():
            walk_json(v, path + "." + k, src)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            walk_json(v, f"{path}[{i}]", src)
    elif isinstance(o, str):
        if re.fullmatch(r"[0-9a-f]{64}", o):
            add_hash(o, src + path)
        if re.fullmatch(r"0x[0-9a-fA-F]{8}", o) and "build_id" in path:
            add_bid(o, src + path)
        if re.fullmatch(r"0x[0-9a-fA-F]+", o):
            addr_pool[int(o, 16)].add(src + path)
    elif isinstance(o, int) and ("size" in path or "len" in path or "bytes" in path):
        add_size(o, src + path)
walk_json(man, "", "manifest")
combos = json.loads((ROOT / "model-combinations.json").read_text(encoding="utf-8"))
walk_json(combos, "", "combinations")
rep = json.loads((ROOT / "build/aio/report.json").read_text(encoding="utf-8"))
walk_json(rep, "", "report.json")
ffm = json.loads((ROOT / "build/ffmpeg-slim/manifest.json").read_text(encoding="utf-8"))
walk_json(ffm, "", "ffmpeg-manifest")
for k, v in combos["combinations"].items():
    add_bid(v["build_id"], "combinations:" + k)
    add_hash(v["target_main_sha256"], "combinations:" + k + ":main")
    add_hash(v["output_sha256"], "combinations:" + k + ":package")
    add_size(v["output_size"], "combinations:output_size")

# 1c. BASELINE.md 冻结表（历史，指定事实来源）
for ln, line in enumerate((ROOT / "BASELINE.md").read_text(encoding="utf-8").splitlines(), 1):
    for h in re.findall(r"\b[0-9a-f]{64}\b", line):
        add_hash(h, f"BASELINE.md:{ln}")
    if "Build ID" in line:
        for b in re.findall(r"0x[0-9A-F]{8}\b", line):
            add_bid(b, f"BASELINE.md:{ln}")
    for n in re.findall(r"(\d{1,3}(?:,\d{3})+|\d+)\s*B\b", line):
        add_size(int(n.replace(",", "")), f"BASELINE.md:{ln}")
    for a in re.findall(r"\b0x[0-9A-Fa-f]{6,16}\b", line):
        addr_pool[int(a, 16)].add(f"BASELINE.md:{ln}")

# 1d. E 组 Build ID 对照表
for ln, line in enumerate((EV / "build-id-table.e.tsv").read_text(encoding="utf-8").splitlines(), 1):
    cols = line.split("\t")
    for c in cols:
        for h in re.findall(r"\b[0-9a-f]{64}\b", c):
            add_hash(h, f"build-id-table.e:{ln}")
        for b in re.findall(r"0x[0-9A-F]{8}\b", c):
            add_bid(b, f"build-id-table.e:{ln}")
    if len(cols) > 3 and cols[2].isdigit():
        add_size(int(cols[2]), f"build-id-table.e:{ln}:main_len")

# 1e. F 组 gui-data 哈希
for ln, line in enumerate((EV / "gui-data-hashes.f.txt").read_text(encoding="utf-8").splitlines(), 1):
    m = re.match(r"([0-9a-f]{64})\s+(\S+)", line)
    if m:
        add_hash(m.group(1), "gui-data-hashes.f:" + m.group(2))
        add_size((ROOT / "build/gui-data" / m.group(2)).stat().st_size, "gui-data:" + m.group(2))

# 1f. 源码常量（非注释）：哈希与地址，标签带文件行号
src_files = sorted(list((ROOT / "src").rglob("*.py")) + list((ROOT / "scripts").glob("*.py")) + list((ROOT / "tests").glob("*.py")) + list((ROOT / "tools-src").rglob("*.py")))
code_hex = defaultdict(set)   # token -> locations (64-hex or 0x addresses appearing in code, not comments)
def iter_code_and_comments(path):
    """yield (kind, lineno, text) kind in {'comment','docstring'}；同时把非注释代码里的十六进制收集到 code_hex"""
    src = path.read_text(encoding="utf-8")
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except tokenize.TokenError:
        toks = []
    doc_lines = set()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.body and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant) and isinstance(node.body[0].value.value, str):
                    s = node.body[0]
                    for ln in range(s.lineno, s.end_lineno + 1):
                        doc_lines.add(ln)
    for t in toks:
        if t.type == tokenize.COMMENT:
            yield "comment", t.start[0], t.string
        elif t.type == tokenize.STRING:
            is_doc = t.start[0] in doc_lines and t.end[0] in doc_lines
            if is_doc:
                yield "docstring", t.start[0], t.string
            else:
                for m in re.finditer(r"\b[0-9a-fA-F]{64}\b|\b0x[0-9a-fA-F]{6,16}\b", t.string):
                    code_hex[m.group(0).lower()].add(f"{path.relative_to(ROOT)}:{t.start[0]}")
        elif t.type == tokenize.NUMBER:
            m = re.fullmatch(r"0[xX]([0-9a-fA-F]+)", t.string)
            if m:
                code_hex[("0x" + m.group(1)).lower()].add(f"{path.relative_to(ROOT)}:{t.start[0]}")
        elif t.type == tokenize.NAME:
            if re.fullmatch(r"[0-9a-fA-F]{64}", t.string):
                code_hex[t.string.lower()].add(f"{path.relative_to(ROOT)}:{t.start[0]}")

for p in src_files:
    for kind, ln, text in iter_code_and_comments(p):
        pass
for tok, locs in code_hex.items():
    for loc in locs:
        if tok.startswith("0x"):
            addr_pool[int(tok, 16)].add("code:" + loc)
        else:
            add_hash(tok, "code:" + loc)

# 1g. 审计报告与登记表里的地址
for name in ["registry.a1.tsv", "registry.a2.tsv", "registry.b.tsv", "registry.c.tsv", "registry.d.tsv", "registry.e.tsv", "writetable.b.tsv", "base-diff-ranges.c.tsv", "base-diff-per-step.c.tsv"]:
    p = EV / name
    if not p.exists():
        continue
    for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        for a in re.findall(r"\b0x[0-9A-Fa-f]{6,16}\b", line):
            addr_pool[int(a, 16)].add(f"{name}:{ln}")
for name in ["audit-hooks-partA1.md", "audit-hooks-partA2.md", "audit-memory-map.md", "audit-upstream.md", "audit-conflicts.md", "audit-models.md", "audit-firmware.md", "audit-build.md", "audit-gui.md"]:
    p = ROOT / "docs/review" / name
    for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        for a in re.findall(r"\b0x[0-9A-Fa-f]{6,16}\b", line):
            addr_pool[int(a, 16)].add(f"{name}:{ln}")
        for h in re.findall(r"\b[0-9a-f]{64}\b", line):
            add_hash(h, f"{name}:{ln}")
for p in [ROOT / "rules/reconciliation.json"]:
    for a in re.findall(r"\b0x[0-9A-Fa-f]{6,16}\b", p.read_text(encoding="utf-8")):
        addr_pool[int(a, 16)].add("rules/reconciliation.json")

# 1h. 提交池
repos = [ROOT] + [ROOT / d for d in ["refs/NikonFirmwarePatch", "refs/z8-single-point-subject-detection", "refs/z8-card-wav", "nikon-fw-key-tool", "refs/fenestra-z8", "z8-qemu", "refs/z8-qemu-ycx81", "refs/expeed7-models", "refs/nikon-slot-manager", "refs/lut-to-np3"]]
commit_full = {}
for r in repos:
    try:
        out = subprocess.run(["git", "-C", str(r), "log", "--all", "--format=%H"], capture_output=True, text=True, timeout=120).stdout
    except Exception as e:
        out = ""
    for h in out.split():
        commit_full[h] = str(r.relative_to(ROOT)) if r != ROOT else "main"
        for L in range(7, 41):
            commit_pool.add(h[:L])
# tag objects (annotated)
for r in repos:
    out = subprocess.run(["git", "-C", str(r), "for-each-ref", "--format=%(objectname) %(objecttype)"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        h, t = line.split()
        if t == "tag":
            commit_full[h] = "tag:" + str(r.relative_to(ROOT))
            for L in range(7, 41):
                commit_pool.add(h[:L])

json.dump({"hash_pool": {k: sorted(v) for k, v in hash_pool.items()},
           "size_pool": {str(k): sorted(v) for k, v in size_pool.items()},
           "buildid_pool": {k: sorted(v) for k, v in buildid_pool.items()},
           "addr_pool": {hex(k): sorted(v) for k, v in addr_pool.items()},
           "commit_full": commit_full}, open(OUT / "pools.json", "w"), ensure_ascii=False, indent=0)
print("pool sizes: hash", len(hash_pool), "size", len(size_pool), "buildid", len(buildid_pool), "addr", len(addr_pool), "commit prefixes", len(commit_pool))
