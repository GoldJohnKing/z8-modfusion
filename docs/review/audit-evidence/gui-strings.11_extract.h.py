
import ast, re, json
from pathlib import Path
ROOT = Path(".")
CJK = re.compile(r"[\u4e00-\u9fff]")
out = []
for f in ["app.py", "widgets.py", "controller.py", "companion_tools.py", "shutter_sound.py", "shutter_audio.py", "__main__.py", "model_catalog.py", "resources.py", "__init__.py", "theme.py"]:
    p = ROOT / "src/z8aio_gui" / f
    src = p.read_text(encoding="utf-8")
    tree = ast.parse(src)
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.body and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant) and isinstance(node.body[0].value.value, str):
                docs.add(id(node.body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and CJK.search(node.value) and id(node) not in docs:
            out.append((f, node.lineno, node.value))
    # 注释里的中文（只列出含「提示」「说明」等用户相关词的注释，略）
with open("build/audit-exp-h/gui_strings.tsv", "w", encoding="utf-8") as fo:
    fo.write("file\tline\ttext\n")
    for f, ln, s in sorted(out, key=lambda x: (x[0], x[1])):
        fo.write(f"{f}\t{ln}\t{json.dumps(s, ensure_ascii=False)}\n")
from collections import Counter
print(Counter(f for f, _, _ in out))
print(len(out))
