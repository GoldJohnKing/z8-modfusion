"""F 组实验 f22：界面里选自定义模型组合后做真实生成，核对输出哈希与组合表；另补缓存目录边界测试。

运行：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python f22_custom_build.py
"""
from __future__ import annotations
import json, os, shutil, sys, time
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402
from z8aio.models import CATEGORIES, DEFAULT_SELECTION, combination_key  # noqa: E402
from z8aio.release import load_combinations, sha256_file  # noqa: E402
from z8aio_gui import app as gui_app  # noqa: E402
from z8aio_gui import companion_tools as ct  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402

STOCK = ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"
DATA = ROOT / "build/gui-data"
WORK = HERE / "app" / "f22"
rep: dict = {}


def pump(ms):
    end = time.monotonic() + ms / 1000
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents(); time.sleep(0.005)


def wait_until(pred, timeout):
    end = time.monotonic() + timeout
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.01)
    return pred()


app = QApplication.instance() or QApplication([])
old = (QMessageBox.information, QMessageBox.warning, QMessageBox.critical, QMessageBox.question)
msgs = []
QMessageBox.information = staticmethod(lambda *a, **k: msgs.append(("info", a[1], a[2])) or QMessageBox.StandardButton.Ok)
QMessageBox.critical = staticmethod(lambda *a, **k: msgs.append(("crit", a[1], a[2])) or QMessageBox.StandardButton.Ok)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
res = load_resources(DATA)
combos = load_combinations(res.combinations_path, res.manifest.combinations)
runs = [
    ("744=v2,750=opt", {"744": "v2", "750": "opt"}),
    ("all stock", {k: "stock" for k in CATEGORIES}),
    ("qdata both v1 + 744 v3_cal", {"qdata_ani": "v1", "qdata_veh": "v1", "744": "v3_cal"}),
]
out = []
for label, changes in runs:
    d = WORK / label.replace(" ", "_").replace(",", "_").replace("=", "-").replace("+", "and")
    if d.exists():
        shutil.rmtree(d)
    d.parent.mkdir(parents=True, exist_ok=True)
    window = gui_app.App(res, d, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
    window.show(); pump(30)
    window._start_check(STOCK)
    wait_until(lambda: not window.is_checking, 60)
    ms = window.model_selector
    for k, v in changes.items():
        ms.set_variant(k, v)
    sel = window.model_selection()
    key = combination_key(sel)
    window.generate()
    wait_until(lambda: not window.is_generating and not window._workers, 60)
    pump(200)
    vj = json.loads((d / "verification.json").read_text(encoding="utf-8")) if (d / "verification.json").is_file() else {}
    binp = d / "Z_8_AIO_0501p1.bin"
    out.append({
        "label": label, "ui_selection": sel, "combination_key": key,
        "table_output_sha256": combos[key].output_sha256, "table_build_id": f"0x{combos[key].build_id:08X}",
        "card_text": window.result_text(), "progress": window.progress_fraction,
        "bin_sha256": sha256_file(binp) if binp.is_file() else None,
        "bin_size": binp.stat().st_size if binp.is_file() else None,
        "report_result": vj.get("result"), "report_key": vj.get("combination_key"), "report_build_id": vj.get("build_id"),
        "report_output_sha256": (vj.get("output") or {}).get("sha256"),
        "badge_visible": ms.badge_label.isVisible(), "hint_visible": ms._hint_label.isVisible(),
        "listing": sorted(str(p.relative_to(d)) for p in d.rglob("*")),
        "dialogs": [(k, t) for k, t, _ in msgs],
    })
    msgs.clear()
    window.close(); window.deleteLater(); app.processEvents()
rep["custom_builds"] = out
# 缓存目录边界：boundary_root 之下才允许
root = WORK / "boundary"
if root.exists():
    shutil.rmtree(root)
(root / "cache").mkdir(parents=True)
(root / "outside").mkdir()
src = DATA / "tools" / "Nikon-Slot-Manager.html"
trials = {}
for label, kw in {
    "boundary_root_ok": dict(cache_dir=root / "cache", boundary_root=root),
    "boundary_root_rejects_outside": dict(cache_dir=root / "outside", boundary_root=root),
    "boundary_root_rejects_sibling_prefix": dict(cache_dir=root.parent / (root.name + "_x"), boundary_root=root),
    "boundary_root_rejects_parent": dict(cache_dir=root.parent, boundary_root=root),
    "no_boundary_allows_any_dir": dict(cache_dir=root / "outside", boundary_root=None),
}.items():
    try:
        p = ct.sync_tool_file(src, kw["cache_dir"], "Nikon-Slot-Manager.html", boundary_root=kw["boundary_root"])
        trials[label] = "OK -> " + str(p.relative_to(root)) if p.is_relative_to(root) else "OK -> " + str(p)
    except ct.CompanionToolError as exc:
        trials[label] = "CompanionToolError: " + str(exc).split("：", 1)[0]
rep["boundary_trials"] = trials
rep["default_cache"] = {"dir": str(ct.default_tools_cache_dir()), "root": str(ct.default_tools_cache_root())}
(HERE / "f22.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(rep, ensure_ascii=False, indent=1))