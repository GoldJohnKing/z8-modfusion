"""F2 核查 1：样式表选择器与代码里设置的 objectName、动态属性是否一一对应（只看第二轮新增的规则）。"""
import re
from pathlib import Path

ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
theme = (ROOT / "src/z8aio_gui/theme.py").read_text(encoding="utf-8")
widgets = (ROOT / "src/z8aio_gui/widgets.py").read_text(encoding="utf-8")
Q = chr(34)

new_rules = [
    "QPushButton#modelToggle", "QLabel#modelStateBadge", 'QLabel#modelStateBadge[state="default"]', 'QLabel#modelStateBadge[state="custom"]',
    "QPushButton#modelReset", "QFrame#modelGroup", "QFrame#modelDivider", "QScrollArea#modelInfoScroll", "QScrollArea#modelInfoScroll > QWidget",
    "QScrollArea#modelInfoScroll > QWidget > QWidget",
]
pop_rules = ["QFrame#benchmarkPopover", "QFrame#benchmarkPopover QLabel", "QFrame#benchmarkPopover QFrame#popoverDivider",
             "QFrame#benchmarkPopover QLabel#popoverDefaultTag", 'QLabel[kind="variantName"]', 'QLabel[kind="scenario"]', 'QLabel[kind="metrics"]']
print("规则 | 规则所在文件 | 代码里对应的 objectName 设置次数")
for rule in new_rules:
    base = rule.split("[")[0].split(" > ")[0]
    name = base.split("#")[1] if "#" in base else None
    where = "theme.py" if rule in theme else ("widgets.py" if rule in widgets else "没有找到")
    print(" | ".join([rule, where, ("setObjectName(" + Q + name + Q + ") " + str(widgets.count(Q + name + Q)) + " 处") if name else ""]))
for rule in pop_rules:
    name = rule.split("#")[-1] if "#" in rule else None
    where = "widgets.py" if rule in widgets else ("theme.py" if rule in theme else "没有找到")
    print(" | ".join([rule, where, ("setObjectName(" + Q + name + Q + ") " + str(widgets.count(Q + name + Q)) + " 处") if name else ""]))
print()
print("动态属性 | 选择器所在文件 | 代码里 setProperty 的行号")
for prop, val in (("kind", "variantName"), ("kind", "scenario"), ("kind", "metrics"), ("state", "default"), ("state", "custom")):
    sel = "[" + prop + "=" + Q + val + Q + "]"
    where = " ".join(x for x, t in (("theme.py", theme), ("widgets.py", widgets)) if sel in t) or "没有找到"
    pat = re.compile(r'setProperty\(' + Q + prop + Q + r',\s*\n?\s*' + Q + val + Q)
    lines = [str(i + 1) for i, line in enumerate(widgets.splitlines()) if pat.search(line)]
    if prop == "state" and val == "custom":
        # 代码写法是 "custom" if customized else "default"
        lines = [str(i + 1) for i, line in enumerate(widgets.splitlines()) if Q + "custom" + Q in line and "if customized else" in line]
    print(" | ".join([prop + "=" + val, where, ",".join(lines) or "见 widgets.py 第 1227 到 1231 行的三元表达式"]))
