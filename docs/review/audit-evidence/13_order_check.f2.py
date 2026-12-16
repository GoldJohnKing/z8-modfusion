"""F2 核查 2 的实验：变体顺序表校验在什么输入下报错、报错后界面怎样；model-info.json 的键顺序和 default_variant 不受校验时的表现。

用法：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python build/audit-exp-f2/f2_08_order_check.py <out.json>
"""
import json
import os
import shutil
import sys
import traceback
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEvent, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from z8aio_gui import __main__ as gui_main  # noqa: E402
from z8aio_gui import app as gui_app  # noqa: E402
import z8aio_gui.model_catalog as catalog  # noqa: E402

OUT = Path(sys.argv[1])
DATA = ROOT / "build/audit-r2-gui-data"
qapp = QApplication.instance() or QApplication([])
captured = []
QMessageBox.critical = staticmethod(lambda *a, **k: captured.append((a[1], a[2])) or QMessageBox.StandardButton.Ok)  # type: ignore
result = {"cases": []}
GOOD = dict(catalog.VARIANT_ORDER)


def close_all():
    for w in list(qapp.topLevelWidgets()):
        w.close()
        w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qapp.processEvents()


def run_main(tag, mutate_table=None, mutate_json=None):
    captured.clear()
    catalog.VARIANT_ORDER.clear()
    catalog.VARIANT_ORDER.update(GOOD)
    data = DATA
    if mutate_json is not None:
        data = OUT.parent / "f2-08-data" / tag
        if data.exists():
            shutil.rmtree(data)
        shutil.copytree(DATA, data)
        info = json.loads((data / "model-info.json").read_text(encoding="utf-8"))
        mutate_json(info)
        (data / "model-info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if mutate_table is not None:
        mutate_table(catalog.VARIANT_ORDER)
    os.environ["Z8AIO_GUI_DATA"] = str(data)
    rec = {"case": tag}
    QTimer.singleShot(150, qapp.quit)  # 启动成功时 main() 进事件循环，到点退出
    try:
        rec["main_return"] = gui_main.main([])
        rec["exception"] = None
    except SystemExit as exc:
        rec["main_return"] = f"SystemExit({exc.code})"
        rec["exception"] = None
    except BaseException as exc:  # noqa: BLE001
        # 与真实入口（__main__ 的 except 块）相同：先 _startup_failed，再把异常抛出去
        rec["main_return"] = "异常从 main() 抛出（入口随后重新抛出，进程以非零码结束）"
        rec["exception"] = f"{type(exc).__name__}: {exc}"
        gui_main._startup_failed(exc)
    finally:
        os.environ.pop("Z8AIO_GUI_DATA", None)
    rec["dialogs"] = [(t, (txt or "").replace(chr(10), " / ")[:900]) for t, txt in captured]
    if mutate_table is None:
        app = next((w for w in qapp.topLevelWidgets() if isinstance(w, gui_app.App)), None)
        rec["app_window_exists"] = app is not None
        if app is not None:
            sel = app.model_selector
            sel.set_expanded(True)
            qapp.processEvents()
            QTest.qWait(30)
            pop = sel.popover
            rec["combo_default_items"] = {k: c.itemText(c.currentIndex()) for k, c in sel._combos.items()}
            pop.show_category(sel._category_info("qdata_ani"), sel.help_button("qdata_ani"))
            QTest.qWait(30)
            rec["popover_names_qdata_ani"] = pop.variant_names()
            rec["popover_default_tag_after_first_name"] = pop.default_tags()[0].x() == pop._name_labels[0].x() + pop._name_labels[0].width() + pop.NAME_ROW_GAP
            pop.show_category(sel._category_info("744"), sel.help_button("744"))
            QTest.qWait(30)
            rec["popover_names_744"] = pop.variant_names()
            pop.dismiss()
    else:
        rec["app_window_exists"] = any(isinstance(w, gui_app.App) for w in qapp.topLevelWidgets())
    result["cases"].append(rec)
    close_all()


run_main("baseline_untouched")
run_main("table_duplicate", mutate_table=lambda t: t.__setitem__("qdata_ani", ("v2", "cal", "v1", "stock", "v2")))
run_main("table_not_a_permutation", mutate_table=lambda t: t.__setitem__("744", ("stock", "v4")))
run_main("table_default_not_first", mutate_table=lambda t: t.__setitem__("qdata_ani", ("v1", "v2", "cal", "stock")))
run_main("table_missing_category", mutate_table=lambda t: t.pop("754"))


def reorder_json(info):
    for key in info["categories"]:
        v = info["categories"][key]["variants"]
        info["categories"][key]["variants"] = dict(reversed(list(v.items())))


def wrong_default(info):
    info["categories"]["qdata_ani"]["default_variant"] = "v1"


def wrong_variant_field(info):
    info["categories"]["744"]["variants"]["v3"]["variant"] = "v3_cal"


def wrong_name(info):
    info["categories"]["744"]["variants"]["v4"]["name"] = "鸟类 V4 姿态均衡 (PCNNP744_V3，推荐)"


for tag, fn in (("json_reversed_order", reorder_json), ("json_wrong_default_variant", wrong_default), ("json_wrong_variant_field", wrong_variant_field), ("json_wrong_name_file", wrong_name)):
    run_main(tag, mutate_json=fn)

catalog.VARIANT_ORDER.clear()
catalog.VARIANT_ORDER.update(GOOD)
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
for rec in result["cases"]:
    print("==", rec["case"], "| main:", rec["main_return"], "| 异常:", rec["exception"], "| 主窗口存在:", rec.get("app_window_exists"))
    for t, txt in rec["dialogs"]:
        print("     弹窗标题:", t, "| 正文:", txt[:430])
    for k in ("combo_default_items", "popover_names_qdata_ani", "popover_default_tag_after_first_name", "popover_names_744"):
        if k in rec:
            print("     ", k, json.dumps(rec[k], ensure_ascii=False)[:400])
