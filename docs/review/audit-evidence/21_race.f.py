"""F 组实验 f21：两个实例同时向同一个 out 目录生成。

实例 A（默认组合）先启动；偏移若干秒后实例 B 启动，像界面那样先删掉整个 out 目录，再用自定义组合（744=v2）生成。
A 相当于“关窗后仍在后台生成的那个实例”。记录双方结果、返回时的目录快照与最终目录状态。
运行：uv run python f21_race.py
"""
from __future__ import annotations
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "race_out"
EXPECT = {"default": "1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e", "744=v2": None}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def final_state() -> dict:
    if not OUT.exists():
        return {"<absent>": None}
    st = {}
    for p in sorted(OUT.rglob("*")):
        rel = str(p.relative_to(OUT))
        st[rel] = "dir" if p.is_dir() else (sha(p) if p.suffix == ".bin" else p.stat().st_size)
    vj = OUT / "verification.json"
    if vj.is_file():
        d = json.loads(vj.read_text(encoding="utf-8"))
        st["report.result"] = d.get("result")
        st["report.combination_key"] = (d.get("combination_key") or "")[:40]
        st["report.output_sha256"] = (d.get("output") or {}).get("sha256")
        st["report.fail"] = [c["id"] for c in d.get("checks", []) if c.get("status") == "FAIL"]
    return st


def table() -> dict:
    payload = json.loads((ROOT / "build/gui-data/model-combinations.json").read_text(encoding="utf-8"))
    return payload["combinations"]


def main() -> int:
    combos = table()
    custom_key = "700:opt|740:opt|744:v2|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2"
    expect_custom = combos[custom_key]["output_sha256"]
    expect_default = combos["700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2"]["output_sha256"]
    runs = []
    offsets = [float(x) for x in sys.argv[1:]] or [1.5, 2.5, 3.2, 3.5, 3.8]
    for offset in offsets:
        if OUT.exists():
            shutil.rmtree(OUT)
        a = subprocess.Popen([sys.executable, str(HERE / "f21_worker.py"), "default", str(OUT)], cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(offset)
        b = subprocess.Popen([sys.executable, str(HERE / "f21_worker.py"), "744=v2", str(OUT), "--delete-first"], cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        a_out, a_err = a.communicate(timeout=180)
        b_out, b_err = b.communicate(timeout=180)
        try:
            ra = json.loads(a_out.strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            ra = {"raw": a_out[-400:], "err": a_err[-400:]}
        try:
            rb = json.loads(b_out.strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            rb = {"raw": b_out[-400:], "err": b_err[-400:]}
        fin = final_state()
        bin_sha = fin.get("Z_8_AIO_0501p1.bin")
        verdict = {
            "bin_is_B_expected": bin_sha == expect_custom,
            "bin_is_A_expected": bin_sha == expect_default,
            "bin_missing": not isinstance(bin_sha, str),
            "report_matches_bin": (fin.get("report.output_sha256") == bin_sha) if isinstance(bin_sha, str) else None,
            "B_said_pass": rb.get("result") == "PASS",
            "A_said_pass": ra.get("result") == "PASS",
        }
        runs.append({"offset_s": offset, "A": ra, "B": rb, "final": fin, "verdict": verdict})
        print(json.dumps({"offset_s": offset, "A": {k: ra.get(k) for k in ("result", "message", "elapsed")},
                          "B": {k: rb.get(k) for k in ("result", "message", "elapsed")}, "verdict": verdict}, ensure_ascii=False), flush=True)
    (HERE / "f21_race.json").write_text(json.dumps(runs, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())