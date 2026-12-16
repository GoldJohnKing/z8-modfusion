"""F2 核查 3：第二轮新 HEAD 上，从界面控件取值到 run_build 的真实生成。

和第一轮 f22 的做法相同：真实数据目录、真实原厂包、真实生成。差别是选变体的方式：
这里不调用 set_variant，而是点开下拉列表再点第 N 行，走用户实际操作经过的控件路径。
N 是 VARIANT_ORDER 里的序号。展开模型卡片也用点击标题按钮完成。

运行：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python build/audit-exp-f2/f2_02_real_build.py
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from z8aio.models import CATEGORIES, DEFAULT_SELECTION, combination_key  # noqa: E402
from z8aio.release import load_combinations, sha256_file  # noqa: E402
from z8aio_gui import app as gui_app  # noqa: E402
from z8aio_gui.model_catalog import VARIANT_ORDER  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402

STOCK = ROOT / "z8-qemu/.local/firmware/Z_8_0311.bin"
DATA = Path(os.environ.get("F2_DATA", str(ROOT / "build/audit-exp-f2/gui-data-f2"))).resolve()
WORK = Path(os.environ.get("F2_WORK", str(ROOT / "build/audit-exp-f2/app-f2-02"))).resolve()


def pump(ms):
    end = time.monotonic() + ms / 1000
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def wait_until(pred, timeout):
    end = time.monotonic() + timeout
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.01)
    return pred()


def pick_row(window, key, row):
    """点开 key 的下拉列表（showPopup），在下拉列表里按下并松开第 row 行。返回选中的变体键。

    不用 QTest.mouseClick(combo) 打开列表：offscreen 平台上这样打开后，紧接着的列表点击不被接受（见 dbg_popup2.py）。
    """
    combo = window.model_selector._combos[key]
    combo.showPopup()
    app = QApplication.instance()
    app.processEvents()
    QTest.qWait(15)
    popup_shown = combo.view().isVisible()
    idx = combo.model().index(row, combo.modelColumn())
    rect = combo.view().visualRect(idx)
    # 按下、处理事件、松开：和真实鼠标一样的两步（QTest.mouseClick 把两步连发，弹出列表不认）
    QTest.mousePress(combo.view().viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
    app.processEvents()
    QTest.mouseRelease(combo.view().viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
    app.processEvents()
    pump(20)
    closed = not combo.view().window().isVisible()
    return {"popup_shown": popup_shown, "row": row, "row_text": combo.itemText(row), "selected": combo.currentData(), "selection_value": window.model_selection()[key], "expected": VARIANT_ORDER[key][row], "popup_closed": closed}


app = QApplication.instance() or QApplication([])
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)  # type: ignore
QMessageBox.critical = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok)  # type: ignore
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)  # type: ignore
res = load_resources(DATA)
combos = load_combinations(res.combinations_path, res.manifest.combinations)

# 每项：类别 -> 要点的行号（VARIANT_ORDER 序号）。全部走下拉点击。
runs = [
    ("default_no_click", {}),
    ("744_row3_750_row1", {"744": 3, "750": 1}),
    ("qdata_ani_row1_qdata_veh_row2_744_row1", {"qdata_ani": 1, "qdata_veh": 2, "744": 1}),
    ("all_stock_last_row", {k: len(VARIANT_ORDER[k]) - 1 for k in CATEGORIES}),
    ("qdata_both_row1", {"qdata_ani": 1, "qdata_veh": 1}),
]
out = []
for label, clicks in runs:
    d = WORK / label
    if d.exists():
        shutil.rmtree(d)
    d.parent.mkdir(parents=True, exist_ok=True)
    window = gui_app.App(res, d, tools_cache_dir=WORK / "cache", tools_cache_root=WORK)
    window.show()
    pump(30)
    collapsed = window.size().toTuple()
    # 点击标题按钮展开
    QTest.mouseClick(window.model_selector._toggle_button, Qt.MouseButton.LeftButton)
    pump(30)
    expanded = window.size().toTuple()
    window._start_check(STOCK)
    wait_until(lambda: not window.is_checking, 90)
    picks = {}
    for key, row in clicks.items():
        picks[key] = pick_row(window, key, row)
    sel = window.model_selection()
    key = combination_key(sel)
    expected_sel = dict(DEFAULT_SELECTION)
    for k, row in clicks.items():
        expected_sel[k] = VARIANT_ORDER[k][row]
    badge = (window.model_selector.badge_label.text(), window.model_selector.badge_label.property("state"))
    window.generate()
    wait_until(lambda: not window.is_generating and not window._workers, 120)
    pump(200)
    vj = json.loads((d / "verification.json").read_text(encoding="utf-8")) if (d / "verification.json").is_file() else {}
    binp = d / "Z_8_AIO_0501p1.bin"
    actual = sha256_file(binp) if binp.is_file() else None
    out.append(
        {
            "label": label,
            "clicks": picks,
            "ui_selection_equals_expected": sel == expected_sel,
            "combination_key": key,
            "key_in_table": key in combos,
            "table_output_sha256": combos[key].output_sha256,
            "table_build_id": f"0x{combos[key].build_id:08X}",
            "bin_sha256": actual,
            "sha256_matches_table": actual == combos[key].output_sha256,
            "bin_size": binp.stat().st_size if binp.is_file() else None,
            "report_result": vj.get("result"),
            "report_key": vj.get("combination_key"),
            "report_build_id": vj.get("build_id"),
            "report_output_sha256": (vj.get("output") or {}).get("sha256"),
            "card_text": window.result_text(),
            "progress": window.progress_fraction,
            "badge": badge,
            "window_collapsed": collapsed,
            "window_expanded": expanded,
            "listing": sorted(str(p.relative_to(d)) for p in d.rglob("*")),
        }
    )
    window.close()
    window.deleteLater()
    app.processEvents()
dest = Path(os.environ.get("F2_OUT", str(ROOT / "build/audit-exp-f2/real-build.f2.json")))
dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
