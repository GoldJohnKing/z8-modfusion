"""F2 核查 4 的补充：配套工具页上，第一轮代码和第二轮代码能不能把主窗口缩小。参数：<tree> <tag> <out.json>"""
import json, os, sys
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TREE = Path(sys.argv[1]).resolve()
TAG = sys.argv[2]
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(TREE / "src"))
from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from z8aio_gui import app as gui_app
from z8aio_gui.resources import load_resources

qapp = QApplication.instance() or QApplication([])


def settle(ms=30):
    for _ in range(3):
        qapp.processEvents()
    QTest.qWait(30)


data = ROOT / ("build/gui-data" if TAG == "r1" else "build/audit-r2-gui-data")
res = load_resources(data)
out = {"tag": TAG}
app = gui_app.App(res, Path(f"/tmp/opencode/f2-tools-{TAG}"))
app.show()
settle()
app.set_mode("tools")
settle()
out["tools_page_initial"] = {"size": app.size().toTuple(), "min": app.minimumSize().toTuple(), "max": app.maximumSize().toTuple(), "minimumSizeHint": app.minimumSizeHint().toTuple(), "scroll_max": app._tools_scroll.verticalScrollBar().maximum()}
cards = [c for c in app._companion_view.findChildren(QWidget) if c.objectName() == "card"]
last = cards[-1]
app._tools_scroll.verticalScrollBar().setValue(app._tools_scroll.verticalScrollBar().maximum())
settle(20)
tl = last.mapTo(app, QPoint(0, 0))
out["last_card_after_scroll_initial"] = [tl.y(), tl.y() + last.height()]
# 试着把窗口缩小到 600 像素高
app.resize(648, 600)
settle(60)
out["after_resize_600"] = {"size": app.size().toTuple(), "scroll_max": app._tools_scroll.verticalScrollBar().maximum()}
bar = app._tools_scroll.verticalScrollBar()
bar.setValue(bar.maximum())
settle(20)
tl = last.mapTo(app, QPoint(0, 0))
btn = [b for b in last.findChildren(QPushButton) if not b.objectName().startswith("icon")]
btl = btn[0].mapTo(app, QPoint(0, 0)) if btn else None
out["last_card_after_scroll_small"] = [tl.y(), tl.y() + last.height()]
out["last_button_after_scroll_small"] = [btl.y(), btl.y() + btn[0].height()] if btl else None
out["last_button_inside_window"] = (btl.y() >= 0 and btl.y() + btn[0].height() <= app.height()) if btl else None
app.close()
Path(sys.argv[3]).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False))
