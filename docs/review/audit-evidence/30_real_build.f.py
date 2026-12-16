"""F 组实验 f30：用真实数据目录和真实原厂包跑 controller.generate（未经界面），记录步骤回调时间与结果。

用法：uv run python f30_real_build.py <选择> <输出目录名>
  选择：default | allstock | key=value,...
结果追加写到 f30_real_build.jsonl。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.models import CATEGORIES, DEFAULT_SELECTION, combination_key, normalize_selection  # noqa: E402
from z8aio.release import load_combinations, sha256_file  # noqa: E402
from z8aio_gui import controller  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402

STOCK = ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"


def main() -> int:
    sel_name = sys.argv[1]
    out_name = sys.argv[2]
    stock = Path(sys.argv[3]) if len(sys.argv) > 3 else STOCK
    if sel_name == "default":
        selection = dict(DEFAULT_SELECTION)
    elif sel_name == "allstock":
        selection = {k: "stock" for k in CATEGORIES}
    else:
        selection = {}
        for part in sel_name.split(","):
            k, v = part.split("=")
            selection[k] = v
        selection = normalize_selection(selection)
    resources = load_resources(ROOT / "build" / "gui-data")
    out_dir = HERE / "real_out" / out_name
    key = combination_key(selection)
    combos = load_combinations(resources.combinations_path, resources.manifest.combinations)
    expect = combos[key].output_sha256
    rec: dict = {"selection": key, "stock": str(stock), "out_dir": str(out_dir.relative_to(ROOT)),
                 "stock_size": stock.stat().st_size, "expected_from_table": expect}
    steps: list[tuple[float, str]] = []
    t0 = time.monotonic()
    try:
        result = controller.generate(stock, resources, out_dir, on_step=lambda s: steps.append((round(time.monotonic() - t0, 3), s)),
                                     model_selection=selection)
        rec["result"] = {"exit_code": result.exit_code, "result": result.result, "message": result.message,
                         "output_name": result.output_name, "output_size": result.output_size,
                         "output_sha256": result.output_sha256, "expected_sha256": result.expected_sha256,
                         "combination_key": result.combination_key}
    except Exception as exc:  # noqa: BLE001
        import traceback
        rec["exception"] = f"{type(exc).__name__}: {exc}"
        rec["traceback"] = traceback.format_exc()[-1500:]
    rec["elapsed_s"] = round(time.monotonic() - t0, 3)
    rec["steps"] = steps
    if out_dir.is_dir():
        rec["listing"] = {}
        for p in sorted(out_dir.rglob("*")):
            rel = str(p.relative_to(out_dir))
            rec["listing"][rel] = {"is_dir": p.is_dir(), "size": p.stat().st_size if p.is_file() else None}
            if p.is_file() and p.suffix == ".bin":
                rec["listing"][rel]["sha256"] = sha256_file(p)
    report = out_dir / "verification.json"
    if report.is_file():
        data = json.loads(report.read_text(encoding="utf-8"))
        rec["report"] = {"result": data.get("result"), "build_id": data.get("build_id"), "combination_key": data.get("combination_key"),
                         "output": data.get("output"), "n_checks": len(data.get("checks", [])),
                         "fail": [c for c in data.get("checks", []) if c.get("status") != "PASS"],
                         "model_selection": data.get("model_selection")}
    with (HERE / "f30_real_build.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in rec.items() if k != "listing"}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())