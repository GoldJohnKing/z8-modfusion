#!/usr/bin/env python3
"""H2 第二轮报告的自检：第一轮原文未改、文风、表格列数、问题条目字段。只读。"""
import re, subprocess
from pathlib import Path
p = Path("docs/review/audit-docs.md")
t = p.read_text()
i = t.index("# 第二轮：bb910332 到 47ae8cc")
r1, r2 = t[:i], t[i:]
head = subprocess.run(["git", "show", "HEAD:docs/review/audit-docs.md"], capture_output=True, text=True).stdout
print("第一轮原文前缀未被改动的长度:", len(r1), " HEAD 版本长度:", len(head), " 以 HEAD 版本开头:", r1.startswith(head.rstrip("\n")))
print("第二轮章节数:", len(re.findall(r"^## R\d+\.", r2, re.M)), " 问题条目数:", len(re.findall(r"^### AUDIT-H-\d+", r2, re.M)))
bad = ["——", "—", "弧", "腿", "锚", "环", "钉", "收口", "口径", "洞", "真源", "活体", "分库", "扳手", "楔", "停车", "泊定", "金标准", "合流", "看齐", "护栏", "活性", "赋能", "闭环", "抓手", "回填", "落盘", "对齐", "打通", "闭环"]
for w in bad:
    n = r2.count(w)
    if n:
        ctx = [m.start() for m in re.finditer(re.escape(w), r2)][:3]
        print(f"  文风词 {w!r}: {n} 处", [r2[max(0, c - 14):c + 10].replace("\n", " ") for c in ctx])
print("半角逗号夹在中文之间:", len(re.findall(r"[\u4e00-\u9fff],[\u4e00-\u9fff]", r2)), " 波浪号范围:", len(re.findall(r"\d~\d", r2)), " 加粗:", r2.count("**"))
# 表格列数
lines = r2.split("\n")
k = 0
issues = 0
while k < len(lines):
    if lines[k].startswith("|") and k + 1 < len(lines) and re.match(r"^\|[-|]+\|$", lines[k + 1].strip()):
        ncol = lines[k].count("|") - 1
        j = k + 2
        rows = 0
        while j < len(lines) and lines[j].startswith("|"):
            c = lines[j].count("|") - 1
            if c != ncol:
                print(f"  表格列数不一致: 第 {j + 1} 行有 {c} 列，表头 {ncol} 列: {lines[j][:70]}")
                issues += 1
            rows += 1
            j += 1
        k = j
    else:
        k += 1
print("表格列数问题:", issues)
# 问题条目字段
fields = ["严重程度", "所属模块", "受影响文件", "受影响提交", "涉及固件版本及 Build ID", "涉及固件地址", "问题描述", "独立核验过程", "实际代码或机器指令证据", "根本原因", "触发条件", "实际影响", "是否可能影响刷机或设备安全", "目前测试是否能够发现", "修复建议", "修复后需要增加的测试", "验证状态", "结论置信度"]
blocks = re.split(r"^### (AUDIT-H-\d+)\n", r2, flags=re.M)
sev = {}
for a in range(1, len(blocks), 2):
    name, body = blocks[a], blocks[a + 1]
    body = body.split("\n### ")[0] if "\n### " in body else body
    missing = [f for f in fields if f"- {f}：" not in body]
    m = re.search(r"- 严重程度：(P\d)", body)
    sev[name] = m.group(1) if m else "?"
    if missing:
        print("  ", name, "缺字段:", missing)
print("问题条目与严重程度:", sev)
from collections import Counter
print("按严重程度:", dict(Counter(sev.values())))
print("第二轮行数:", len(lines))
