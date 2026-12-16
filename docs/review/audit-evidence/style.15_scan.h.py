# 文风与用词扫描：用户文档与 GUI 文案
import re, csv, json, ast
from pathlib import Path
ROOT = Path(".")
docs = ["README.md", "docs/release-user-guide.md", "docs/feature-catalog.md", "docs/manual-verification.md", "docs/plan-device-stages.md", "docs/release-assets.md"]
pats = {
 "破折号": re.compile(r"—|——"),
 "波浪号范围": re.compile(r"\d\s*~\s*\d"),
 "半角逗号夹中文": re.compile(r"[\u4e00-\u9fff],\s*[\u4e00-\u9fff]"),
 "半角冒号夹中文": re.compile(r"[\u4e00-\u9fff]:[\u4e00-\u9fff]"),
 "不是X而是Y": re.compile(r"不只是.{1,12}更是|不是.{1,12}而是"),
 "比喻词": re.compile(r"就像|如同|好比|犹如|堪称|骨架|生命线|护航"),
 "程度词": re.compile(r"全面提升|大幅|显著|重磅|极致|强大|完美|轻松|无需担心|诚意|全能首选|首选"),
 "黑话": re.compile(r"赋能|闭环|抓手|对齐|颗粒度|落地|收口|口径|真源|心智|打法|顶层设计|底层逻辑|合流|看齐|护栏"),
 "数字范围连字符": re.compile(r"\d-\d{1,2}\s*(项|个|张|次|秒|分钟)"),
}
rows = []
for d in docs:
    for ln, line in enumerate((ROOT / d).read_text(encoding="utf-8").splitlines(), 1):
        for name, p in pats.items():
            for m in p.finditer(line):
                s = max(0, m.start() - 30); e = min(len(line), m.end() + 30)
                rows.append((d, ln, name, line[s:e]))
CJK = re.compile(r"[\u4e00-\u9fff]")
for f in ["app.py", "widgets.py", "controller.py", "companion_tools.py", "shutter_sound.py", "shutter_audio.py", "help_window.py", "model_catalog.py", "__main__.py", "resources.py"]:
    p = ROOT / "src/z8aio_gui" / f
    src = p.read_text(encoding="utf-8"); tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CJK.search(node.value):
            for name, p2 in pats.items():
                for m in p2.finditer(node.value):
                    s = max(0, m.start() - 30); e = min(len(node.value), m.end() + 30)
                    rows.append(("src/z8aio_gui/" + f, node.lineno, name, node.value[s:e].replace("\n", " ")))
with open("build/audit-exp-h/style_hits.tsv", "w", encoding="utf-8") as fo:
    fo.write("file\tline\trule\tcontext\n")
    for r in rows: fo.write("\t".join(str(x) for x in r) + "\n")
from collections import Counter
print(Counter(r[2] for r in rows))
print(Counter(r[0] for r in rows))
for r in rows:
    if r[2] in ("破折号", "波浪号范围", "半角逗号夹中文", "不是X而是Y", "比喻词", "黑话", "数字范围连字符"):
        print(r[0], r[1], r[2], "|", r[3])
