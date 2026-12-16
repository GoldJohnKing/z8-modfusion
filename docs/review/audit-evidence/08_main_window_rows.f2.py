"""F2 核查 4：主窗口展开态里每个可操作控件的纵向位置，对照几种常见屏幕工作区高度。"""
import json, os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from z8aio_gui import app as gui_app
from z8aio_gui.resources import load_resources

qapp = QApplication.instance() or QApplication([])
res = load_resources(ROOT / "build/audit-r2-gui-data")
tmp = Path("/tmp/opencode/f2-ys"); tmp.mkdir(parents=True, exist_ok=True)

def settle(ms=30):
    for _ in range(3): qapp.processEvents()
    QTest.qWait(ms)

app = gui_app.App(res, tmp / "out"); app.show(); settle()
def rows():
    out = {}
    def add(name, w):
        y = w.mapTo(app, QPoint(0, 0)).y()
        out[name] = [y, y + w.height()]
    sel = app.model_selector
    add("折叠/展开按钮", sel._toggle_button)
    add("「恢复默认」按钮", sel.reset_button) if sel.reset_button.isVisible() else None
    for k, c in sel._combos.items():
        add(f"下拉 {k}", c)
    add("「生成并校验」按钮", app._generate_button)
    return {"window": app.size().toTuple(), "rows": out}
result = {}
result["collapsed_no_file"] = rows()
sel = app.model_selector
sel.set_expanded(True); settle()
app._status_name.setText("Z_8 0311.bin"); app._status_message.setText("SHA-256 与期望值一致"); app._status_row.setVisible(True); app._relayout(); settle()
result["expanded_file"] = rows()
sel.set_variant("744", "v2"); settle()
result["expanded_file_custom"] = rows()
sel.set_expanded(False); settle()
result["collapsed_file_custom"] = rows()
sel.set_expanded(True); settle()
sel.reset_defaults()
app.set_mode("tools"); settle()
result["tools_page"] = {"window": app.size().toTuple(), "tools_vmax": app._tools_scroll.verticalScrollBar().maximum()}
app.close()
work_areas = {
    "1920×1080 @100%": 1080 - 40, "1920×1080 @125%（逻辑 1536×864）": 864 - 48, "1920×1080 @150%（逻辑 1280×720）": 720 - 48,
    "1366×768 @100%": 768 - 40, "2560×1440 @100%": 1440 - 48, "2560×1440 @150%（逻辑 1707×960）": 960 - 48,
    "2560×1600 @150%（逻辑 1707×1067）": 1067 - 48, "2560×1600 @200%（逻辑 1280×800）": 800 - 48, "1280×720 @100%": 720 - 40,
}
TITLE = 31  # Windows 11 标题栏约 31 个逻辑像素（未在本机实测，按常见值估算）
table = {}
for state in ("collapsed_no_file", "collapsed_file_custom", "expanded_file", "expanded_file_custom"):
    h = result[state]["window"][1]
    table[state] = {"window_height": h, "fits": {}}
    for name, avail in work_areas.items():
        client = avail - TITLE
        hidden = [k for k, (y0, y1) in result[state]["rows"].items() if y1 > client]
        table[state]["fits"][name] = {"client_visible": client, "whole_window_fits": h <= client, "controls_below_work_area": hidden}
result["work_area_table"] = table
result["work_area_note"] = "工作区高度 = 逻辑屏幕高度减任务栏（40 或 48 像素，按缩放估算），再减标题栏约 31 像素；都是估算值，没有在 Windows 上实测"
Path(sys.argv[1]).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=1))
