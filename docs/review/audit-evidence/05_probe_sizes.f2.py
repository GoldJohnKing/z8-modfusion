"""F2 实验探针：主窗口在各状态下的尺寸（逻辑像素）。"""
import json, os, sys, time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(sys.argv[1]).resolve()
DATA = Path(sys.argv[2]).resolve()
STOCK = Path(sys.argv[3]).resolve()
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QEvent, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from z8aio_gui import app as gui_app
from z8aio_gui.resources import load_resources
from z8aio_gui import theme

qapp = QApplication.instance() or QApplication([])
out = Path(sys.argv[4]).resolve()
out.mkdir(parents=True, exist_ok=True)
app = gui_app.App(load_resources(DATA), out)
app.show()
for _ in range(5):
    qapp.processEvents()
    QTest.qWait(1)


def settle():
    for _ in range(5):
        qapp.processEvents()
        QTest.qWait(1)


def overflow(win):
    """列出几何越出父控件矩形的可见子控件。"""
    bad = []

    def visit(w):
        for child in w.children():
            if isinstance(child, QWidget) and not child.isWindow() and child.isVisible():
                g = child.geometry()
                if g.right() >= w.width() or g.bottom() >= w.height() or g.left() < 0 or g.top() < 0:
                    bad.append((type(child).__name__, child.objectName(), child.__class__.__name__ + str(g.getRect()), "parent " + str(w.width()) + "x" + str(w.height())))
                visit(child)
        if w.layout() is not None:
            pass
    visit(win)
    return bad


def clipped_labels(win):
    """可见的 QLabel：没有自动换行的宽度小于建议宽度，自动换行的高度不够。"""
    res = []
    for lb in win.findChildren(QLabel):
        if not lb.isVisible() or not lb.text():
            continue
        if lb.wordWrap():
            need = lb.heightForWidth(lb.width())
            if lb.height() < need:
                res.append((lb.objectName(), lb.text()[:30], lb.width(), lb.height(), need))
        else:
            if lb.width() < lb.sizeHint().width() and lb.sizePolicy().horizontalPolicy().name not in ("Ignored",):
                res.append((lb.objectName(), lb.text()[:30], lb.width(), lb.height(), lb.sizeHint().width()))
    return res


result = {}
scr = app.screen().availableGeometry()
result["screen"] = scr.getRect()
result["screen_logical_dpi"] = app.screen().logicalDotsPerInch()
result["collapsed"] = {"size": app.size().toTuple(), "min": app.minimumSize().toTuple(), "max": app.maximumSize().toTuple(), "minHint": app.minimumSizeHint().toTuple(), "sizeHint": app.sizeHint().toTuple()}
result["collapsed_overflow"] = overflow(app)
result["collapsed_clipped_labels"] = clipped_labels(app)
sel = app.model_selector
sel.set_expanded(True)
settle()
result["expanded_nofile"] = {"size": app.size().toTuple(), "minHint": app.minimumSizeHint().toTuple()}
result["expanded_nofile_overflow"] = overflow(app)
result["expanded_nofile_clipped_labels"] = clipped_labels(app)
result["panels"] = [p.size().toTuple() for p in getattr(sel, "_panels", [])]
result["combos"] = {k: c.geometry().getRect() for k, c in sel._combos.items()}
result["combo_popup_limit"] = {k: (c.view().windowType() == None) for k, c in []}

app._status_name.setText(STOCK.name)
app._status_message.setText("SHA-256 与期望值一致")
app._status_row.setVisible(True)
app._relayout()
settle()
result["expanded_file"] = {"size": app.size().toTuple(), "minHint": app.minimumSizeHint().toTuple()}
result["expanded_file_overflow"] = overflow(app)
result["expanded_file_clipped_labels"] = clipped_labels(app)
result["generate_button"] = app._generate_button.mapTo(app, QPoint(0, 0)).toTuple() + app._generate_button.size().toTuple()

sel.set_expanded(False)
settle()
result["collapsed_file"] = {"size": app.size().toTuple()}
settle()
result["collapsed_file_size2"] = app.size().toTuple()

hw = app.show_help()
qapp.processEvents()
settle()
result["help"] = {"size": hw.size().toTuple(), "minHint": hw.minimumSizeHint().toTuple(), "sizeHint": hw.sizeHint().toTuple()}
pages = {}
for page in gui_app.HelpWindow.PAGE_KEYS:
    hw.show_page(page)
    qapp.processEvents()
    area = hw._pages[page]
    pages[page] = {
        "vmax": area.verticalScrollBar().maximum(),
        "hmax": area.horizontalScrollBar().maximum(),
        "overflow": overflow(hw),
        "clipped": clipped_labels(hw),
    }
result["help_pages"] = pages
hw.close()
Path(sys.argv[5]).write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
app.close()
