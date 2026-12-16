#!/usr/bin/env python3
"""H 组：从被审文档与源码注释里抽取事实陈述，逐项比对。输出 build/audit-exp-h/facts_raw.tsv"""
import json, re, io, tokenize, ast
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "build/audit-exp-h"
P = json.load(open(OUT / "pools.json"))
hash_pool = P["hash_pool"]; size_pool = {int(k): v for k, v in P["size_pool"].items()}
buildid_pool = P["buildid_pool"]; addr_pool = {int(k, 16): v for k, v in P["addr_pool"].items()}
commit_pool = set(P["commit_full"])  # only full here; prefixes loaded separately
import pickle
# rebuild commit prefixes from full list
commit_full = P["commit_full"]
commit_prefix = defaultdict(set)
for h, repo in commit_full.items():
    for L in range(7, 41):
        commit_prefix[h[:L]].add(repo)
hash_prefix_index = defaultdict(list)
for h in hash_pool:
    hash_prefix_index[h[:8]].append(h)

RE_ADDR = re.compile(r"\b0x[0-9A-Fa-f]{6,16}\b")
RE_HEX = re.compile(r"(?<![0-9A-Za-z_])([0-9a-fA-F]{7,64})\s*(…)?(?![0-9A-Za-z_])")
RE_SIZE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)\s*(字节|B(?![A-Za-z])|bytes(?![A-Za-z])|Byte(?![A-Za-z]))")
RE_TEST = re.compile(r"(\d+)\s*(项|个|条|处|通过|失败|跳过|未选|取消选择)")
RE_VERIFICATION = re.compile(r"(已验证|真机验证|通过|全过|零告警|零 panic|零Panic|签收|PASS|已结项|已确认|实测)")

def category_docs():
    docs = [ROOT / "README.md", ROOT / "BASELINE.md"]
    docs += sorted(p for p in (ROOT / "docs").rglob("*.md") if not p.name.startswith("audit-") and "audit-evidence" not in p.parts)
    return docs

def code_comment_lines(path):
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
            for i, ln_text in enumerate(t.string.splitlines()):
                yield "comment", t.start[0] + i, ln_text
        elif t.type == tokenize.STRING and t.start[0] in doc_lines:
            # 多行 docstring：按行拆，行号从 t.start 起（跳过引号行）
            raw = t.string
            lines = raw.splitlines()
            for i, ln_text in enumerate(lines):
                yield "docstring", t.start[0] + i, ln_text

rows = []
def emit(doc, line, cat, token, context, verdict, matched, note=""):
    rows.append([doc, line, cat, token, context[:240].replace("\t", " ").replace("\n", " "), verdict, matched[:200], note])

def check_hash(tok, has_ellipsis):
    t = tok.lower()
    if len(t) == 64 and not has_ellipsis:
        if t in hash_pool: return "一致", ";".join(sorted(hash_pool[t])[:3]), ""
        if t in commit_full: return "提交SHA", commit_full[t], ""
        return "不一致", "", "64 位哈希不在任何事实来源里"
    if len(t) < 64 or has_ellipsis:
        if len(t) < 8:
            return "无法核对", "", "前缀短于 8 位"
        matches = [h for h in hash_prefix_index.get(t[:8], []) if h.startswith(t)]
        if len(matches) == 1:
            return "一致", ";".join(sorted(hash_pool[matches[0]])[:3]), ("前缀 " + str(len(t)) + " 位")
        if len(matches) > 1:
            return "无法核对", "", f"前缀多义，命中 {len(matches)} 个哈希"
        if t in commit_prefix:
            return "提交SHA", ";".join(sorted(commit_prefix[t])), ("前缀" if len(t) < 40 else "")
        return "不一致", "", "哈希前缀不在任何事实来源里"

def check_addr(tok):
    v = int(tok, 16)
    tl = tok.lower()
    if tl in buildid_pool:
        labels = buildid_pool[tl]
        return "buildid", "一致", ";".join(sorted(labels)[:3]), ""
    labs = addr_pool.get(v, [])
    kinds = set()
    for l in labs:
        if l.startswith("registry") or l.startswith("writetable") or l.startswith("base-diff") or l.startswith("nfp-v050"):
            kinds.add("登记表")
        elif "report.json" in l or "reconciliation" in l or l.startswith("manifest") or l.startswith("combinations"):
            kinds.add("合成报告/规则")
        elif l.startswith("audit-"):
            kinds.add("审计报告")
        elif l.startswith("code:"):
            kinds.add("源码常量")
        elif l.startswith("BASELINE.md"):
            kinds.add("仅BASELINE")
    if kinds:
        return "addr", "已登记", ";".join(sorted(kinds)), ""
    return "addr", "未登记", "", ""

def process(doc, line, text, kind):
    # 先取地址与 Build ID，并从文本里抹掉，再找裸哈希
    for m in RE_ADDR.finditer(text):
        cat, verdict, matched, note = check_addr(m.group(0))
        emit(doc, line, cat, m.group(0), text, verdict, matched, note)
    stripped = RE_ADDR.sub(" ", text)
    # 抹掉 URL 里的非提交部分不必要；抹掉文件名里的片段（如 0501p1 不满足正则）
    for m in RE_HEX.finditer(stripped):
        tok = m.group(1)
        if not re.search(r"[a-fA-F]", tok):
            continue  # 纯数字不是哈希
        verdict, matched, note = check_hash(tok, bool(m.group(2)))
        cat = "commit" if verdict == "提交SHA" else "hash"
        emit(doc, line, cat, tok + ("…" if m.group(2) else ""), text, verdict, matched, note)
    for m in RE_SIZE.finditer(text):
        n = int(m.group(1).replace(",", ""))
        if n in size_pool:
            emit(doc, line, "size", m.group(1) + m.group(2), text, "已登记", ";".join(sorted(size_pool[n])[:3]), "")
        else:
            emit(doc, line, "size", m.group(1) + m.group(2), text, "未登记", "", "")

for doc in category_docs():
    rel = str(doc.relative_to(ROOT))
    for ln, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
        process(rel, ln, line, "doc")

code_docs = sorted(list((ROOT / "src/z8aio").rglob("*.py")) + list((ROOT / "src/z8aio_gui").rglob("*.py")) + list((ROOT / "scripts").glob("*.py")))
for doc in code_docs:
    rel = str(doc.relative_to(ROOT))
    for kind, ln, text in code_comment_lines(doc):
        process(rel, ln, text, kind)

with open(OUT / "facts_raw.tsv", "w", encoding="utf-8") as f:
    f.write("doc\tline\tcategory\ttoken\tcontext\tverdict\tmatched\tnote\n")
    for r in rows:
        f.write("\t".join(str(x) for x in r) + "\n")

# 统计
from collections import Counter
c = Counter((r[2], r[5]) for r in rows)
for k in sorted(c): print(k, c[k])
print("rows", len(rows))
