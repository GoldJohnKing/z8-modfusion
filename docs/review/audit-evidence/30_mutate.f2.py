"""F2 变异实验驱动。

用法（在仓库根目录）：
  uv run python build/audit-exp-f2/f2_mut.py prepare          # 建立 3 个工作副本
  uv run python build/audit-exp-f2/f2_mut.py run <副本目录> <编号,编号,...>|BASE
  uv run python build/audit-exp-f2/f2_mut.py collect          # 汇总 results.json 与 TSV

做法：从 git archive 47ae8cc 的副本（build/audit-exp-f2/tree）复制出工作副本，
在副本的 src/z8aio_gui 里做精确文本替换，然后在副本目录里用
uv run --with PySide6-Essentials==6.12.1 python -m pytest 运行测试。
测试文件自己把 <副本>/src 插到 sys.path 最前面，所以导入的是副本。
每个变异跑完立即用 prepare 保存的原始文件恢复。被跟踪文件不参与。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
EXP = ROOT / "build/audit-exp-f2"
PRISTINE = EXP / "pristine"
OUT = EXP / "mut"
WORKERS = ("tree-w1", "tree-w2", "tree-w3")

sys.path.insert(0, str(EXP))
import f2_mutants_def as defs  # noqa: E402

PYTEST = [
    "uv", "run", "--with", "PySide6-Essentials==6.12.1", "python", "-m", "pytest",
    "-q", "-p", "no:cacheprovider", "-rfE", "--tb=line", "-p", "whereami",
]


def prepare() -> None:
    if PRISTINE.exists():
        shutil.rmtree(PRISTINE)
    PRISTINE.mkdir(parents=True)
    src = EXP / "tree" / "src" / "z8aio_gui"
    shutil.copytree(src, PRISTINE / "z8aio_gui", ignore=shutil.ignore_patterns("__pycache__"))
    for name in WORKERS:
        dst = EXP / name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(EXP / "tree", dst, symlinks=True)
        print("prepared", dst)


def run(tree_name: str, ids: str) -> dict:
    tree = EXP / tree_name
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for mid in ids.split(","):
        target = None
        if mid != "BASE":
            m = next(x for x in defs.MUTANTS if x["id"] == mid)
            target = tree / "src" / "z8aio_gui" / m["file"]
            original = (PRISTINE / "z8aio_gui" / m["file"]).read_text(encoding="utf-8")
            current = target.read_text(encoding="utf-8")
            if current != original:
                raise SystemExit(f"{target} 不是原始内容，拒绝继续")
            count = current.count(m["old"])
            if count != 1:
                raise SystemExit(f"{mid}: old 在 {m['file']} 里出现 {count} 次，要求恰好 1 次")
            target.write_text(current.replace(m["old"], m["new"]), encoding="utf-8")
            tests = m["tests"]
        else:
            tests = ["tests/test_gui_app.py", "tests/test_gui_shutter_sound.py", "tests/test_gui_data.py", "tests/test_gui_companion_tools.py"]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(EXP)
        env["QT_QPA_PLATFORM"] = "offscreen"
        started = time.monotonic()
        try:
            proc = subprocess.run(PYTEST + tests, cwd=tree, env=env, capture_output=True, text=True)
            out = proc.stdout + proc.stderr
        finally:
            if target is not None:
                target.write_text(original, encoding="utf-8")
                restored = target.read_text(encoding="utf-8") == original
            else:
                restored = True
        elapsed = round(time.monotonic() - started, 1)
        out = "\n".join(line for line in out.splitlines() if "propagateSizeHints" not in line and "does not support" not in line)
        (OUT / f"{mid}.log").write_text(
            f"# {mid}\n" + (f"# {m['desc']}\n# 文件 {m['file']}\n# 测试 {tests}\n" if mid != "BASE" else "# 基线，无变异\n")
            + f"# 恢复原文: {restored} 用时 {elapsed}s\n\n" + out + "\n", encoding="utf-8")
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (tests/[^ \n]+)", out, flags=re.M)))
        where = re.search(r"^WHEREAMI (.*)$", out, flags=re.M)
        summary = re.search(r"^(\d+ (?:failed|passed|error).*?)(?: in |$)", out, flags=re.M)
        results.append({
            "id": mid, "tree": tree_name, "restored": restored, "seconds": elapsed,
            "exit": proc.returncode, "failed": failed, "n_failed": len(failed),
            "summary": summary.group(1) if summary else out[-300:],
            "whereami": where.group(1) if where else None,
        })
        print(json.dumps({k: v for k, v in results[-1].items() if k != "whereami"}, ensure_ascii=False), flush=True)
    (OUT / f"results.{tree_name}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    return results


def collect() -> None:
    """从每个变异自己的日志（mut/<编号>.log）汇总，不依赖 worker 的中间结果文件。"""
    base_failed = set()
    rows = []
    base_log = OUT / "BASE.log"
    if base_log.is_file():
        base_out = base_log.read_text(encoding="utf-8")
        base_failed = set(re.findall(r"^(?:FAILED|ERROR) (tests/[^ \n]+)", base_out, flags=re.M))
    for m in defs.MUTANTS:
        path = OUT / f"{m['id']}.log"
        if not path.is_file():
            rows.append({**{k: m[k] for k in ("id", "area", "desc", "file")}, "status": "未运行"})
            continue
        out = path.read_text(encoding="utf-8")
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (tests/[^ \n]+)", out, flags=re.M)))
        where = re.search(r"^WHEREAMI (.*)$", out, flags=re.M)
        summary = re.search(r"^(\d+ (?:failed|passed|error).*?)(?: in |$)", out, flags=re.M)
        elapsed = re.search(r"^# 恢复原文: (True|False) 用时 ([\d.]+)s", out, flags=re.M)
        detected = sorted(set(failed) - base_failed)
        rows.append({
            "id": m["id"], "area": m["area"], "desc": m["desc"], "file": m["file"],
            "status": "检出" if detected else "未检出", "n_detected": len(detected),
            "detected_tests": detected, "summary": summary.group(1) if summary else "", "seconds": float(elapsed.group(2)) if elapsed else None,
            "restored": elapsed.group(1) == "True" if elapsed else None,
            "whereami": where.group(1) if where else None,
        })
    (OUT / "matrix.json").write_text(json.dumps({"base_failed": sorted(base_failed), "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    with (OUT / "matrix.tsv").open("w", encoding="utf-8") as fh:
        fh.write("编号\t代码区域\t变异内容\t文件\t检出状态\t检出用例数\t检出用例\t结果摘要\n")
        for row in rows:
            fh.write("\t".join([row["id"], row["area"], row["desc"], row["file"], row["status"], str(row.get("n_detected", "")), "; ".join(row.get("detected_tests", [])), row.get("summary", "")]) + "\n")
    for row in rows:
        print(row["id"], row["status"], row.get("n_detected", ""), "|", row["desc"], "|", row.get("summary", ""))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "prepare":
        prepare()
    elif cmd == "run":
        run(sys.argv[2], sys.argv[3])
    elif cmd == "collect":
        collect()
