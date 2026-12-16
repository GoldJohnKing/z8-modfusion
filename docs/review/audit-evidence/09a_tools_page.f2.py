"""F2 核查 4 的补充：配套工具页在滚动到底之后，每张卡片在主窗口里的纵向位置。"""
import json, os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from z8aio_gui import app as gui_app
from z8aio_gui.resources import load_resources

qapp = QApplication.instance() or QApplication([])
res = load_resources(ROOT / "build/audit-r2-gui-data")


def settle(ms=30):
    for _ in range(3):
        qapp.processEvents()
    QTest.qWait(30)


out = {}
app = gui_app.App(res, Path("/tmp/opencode/f2-tools-out2"))
app.show()
settle()
out["firmware_no_file"] = app.size().toTuple()
app.set_mode("tools")
settle()
bar = app._tools_scroll.verticalScrollBar()
out["tools_page"] = {"size": app.size().toTuple(), "scroll_max": bar.maximum(), "scroll_height": app._tools_scroll.height()}
cards = [c for c in app._companion_view.findChildren(QWidget) if c.objectName() == "card"]
rows = []
for value in (0, bar.maximum()):
    bar.setValue(value)
    settle(20)
    for i, c in enumerate(cards):
        title = next((lb.text() for lb in c.findChildren(QLabel) if lb.property("role") == "card_title"), "")
        buttons = [b for b in c.findChildren(QPushButton) if not b.objectName().startswith("icon")]
        tl = c.mapTo(app, QPoint(0, 0))
        rows.append({"scroll": value, "index": i, "title": title, "card_y": [tl.y(), tl.y() + c.height()], "buttons_y": [[b.mapTo(app, QPoint(0, 0)).y(), b.mapTo(app, QPoint(0, 0)).y() + b.height()] for b in buttons]})
out["cards"] = rows
out["work_areas"] = {}
for name, avail in {"1920×1080 @100%": 1040, "1920×1080 @125%": 816, "1920×1080 @150%": 672, "1366×768 @100%": 728, "2560×1600 @200%": 752}.items():
    client = avail - 31
    hidden = [r["title"] for r in rows if r["scroll"] == bar.maximum() and r["card_y"][0] > client]
    partly = [r["title"] for r in rows if r["scroll"] == bar.maximum() and r["card_y"][0] <= client < r["card_y"][1]]
    out["work_areas"][name] = {"visible_client_height": client, "cards_fully_below": hidden, "cards_partly_below": partly}
app.set_mode("firmware")
settle()
app.close()
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
