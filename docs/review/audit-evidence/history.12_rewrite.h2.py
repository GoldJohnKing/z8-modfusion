#!/usr/bin/env python3
"""H2 组第二轮：history rewrite 的证据。只读 git。"""
import subprocess
def g(*a):
    return subprocess.run(["git", *a], capture_output=True, text=True).stdout
print("== 1. reflog 里与改写有关的条目")
for l in g("reflog", "show", "main", "--format=%h %gd %gs", "-n", "40").splitlines():
    if any(k in l for k in ("rebase", "83c9ed6", "fdbd9b8", "rename", "size of every", "one line", "verify-records")):
        print("  ", l)
print("== 2. 两个签收提交")
for c in ("83c9ed6", "fdbd9b8"):
    print("  ", g("log", "-1", "--format=%H parent=%P author-date=%ad %s", "--date=iso", c).strip())
    print("     branches containing:", [b for b in g("branch", "-a", "--contains", c).split() if b] or "无（不在任何分支的历史里）")
    print("     object type:", g("cat-file", "-t", c).strip())
print("== 3. 两者差异")
print(g("diff", "--stat", "83c9ed6", "fdbd9b8").rstrip())
print("   差异行里出现的词：")
for l in g("diff", "83c9ed6", "fdbd9b8").splitlines():
    if l.startswith("-") and not l.startswith("---") and "视频后期" in l:
        print("     - （83c9ed6 有）含「视频后期」")
    if l.startswith("+") and not l.startswith("+++") and "后期 F LUT" in l and "视频后期" not in l:
        print("     + （fdbd9b8 有）不含「视频后期」的「后期 F LUT」")
print("== 4. 被改写掉的旧链（reflog）与现链")
old = ["83c9ed6", "06be908", "467b2c6", "b23ed71"]
for c in old:
    print("   old", g("log", "-1", "--format=%h %s", c).strip(), "| in main now:", "是" if g("merge-base", "--is-ancestor", c, "47ae8cc").strip() == "" and subprocess.run(["git", "merge-base", "--is-ancestor", c, "47ae8cc"]).returncode == 0 else "否")
for c in ("fdbd9b8", "58f0894", "440d5c8", "46c2e8d", "32d7ef3"):
    print("   new", g("log", "-1", "--format=%h %s", c).strip())
print("== 5. 第一轮审计报告里对 83c9ed6 的引用")
import pathlib
for p in sorted(pathlib.Path("docs/review").glob("*.md")):
    for i, l in enumerate(p.read_text().splitlines(), 1):
        if "83c9ed6" in l:
            print(f"   {p}:{i}: {l.strip()[:110]}")
print("== 6. 范围内文档新增行里引用的提交号")
import re
files = g("diff", "--name-only", "bb910332", "47ae8cc", "--", "README.md", "BASELINE.md", "docs").split()
seen = set()
for f in files:
    if f.startswith("docs/review"):
        continue
    for l in g("diff", "-U0", "bb910332", "47ae8cc", "--", f).splitlines():
        if not l.startswith("+") or l.startswith("+++"):
            continue
        for c in re.findall(r"(?<![0-9a-zA-Z_./-])([0-9a-f]{7})(?![0-9a-zA-Z_./-])", l):
            if c in seen:
                continue
            seen.add(c)
            t = g("cat-file", "-t", c + "^{commit}").strip()
            if t == "commit":
                on = [b for b in g("branch", "-a", "--contains", c, "--format=%(refname:short)").split() if b]
                print(f"   {c}  commit  在分支上: {'是' if on else '否'}  {'范围内' if subprocess.run(['git','merge-base','--is-ancestor',c,'47ae8cc']).returncode == 0 and subprocess.run(['git','merge-base','--is-ancestor',c,'bb910332']).returncode != 0 else '早于范围'}  ({f})")
            else:
                sub = ""
                for d in sorted(pathlib.Path("refs").iterdir()):
                    if d.is_dir():
                        r = subprocess.run(["git", "-C", str(d), "cat-file", "-t", c + "^{commit}"], capture_output=True, text=True)
                        if r.stdout.strip() == "commit":
                            sub = d.name
                            break
                if sub:
                    print(f"   {c}  子模块 refs/{sub} 的提交  ({f})")
