"""F2 实验：固定窗口尺寸比内容小时会怎样（对应未检出的变异 F2-M25、M26、M28）。在运行中直接缩小固定尺寸，观察裁切。"""
import json, os, sys, wave, math
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import QUrl, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QMessageBox, QWidget
from z8aio_gui import app as gui_app, help_window as gui_help, theme
from z8aio_gui.resources import load_resources
from z8aio_gui.shutter_sound import ShutterSoundDialog

qapp = QApplication.instance() or QApplication([])
msgs = []
for name in ("information", "warning", "critical"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: msgs.append((a[1], a[2][:40])) or QMessageBox.StandardButton.Ok))
res = load_resources(ROOT / "build/audit-exp-f2/gui-data-f2")
tmp = Path("/tmp/opencode/f2-shrink"); tmp.mkdir(parents=True, exist_ok=True)

def settle(ms=40):
    for _ in range(3): qapp.processEvents()
    QTest.qWait(ms)

def describe(w):
    return {"type": type(w).__name__, "objectName": w.objectName(), "text": (w.text()[:20] if isinstance(w, QLabel) else ""), "geometry": w.geometry().getRect()}

def clipped(win):
    bad = []
    for lb in win.findChildren(QLabel):
        if lb.isVisible() and lb.text():
            if lb.wordWrap():
                if lb.height() < lb.heightForWidth(lb.width()): bad.append({**describe(lb), "needs_height": lb.heightForWidth(lb.width())})
            elif lb.width() < lb.sizeHint().width(): bad.append({**describe(lb), "needs_width": lb.sizeHint().width()})
    return bad

def outside(win):
    """可见控件里，矩形没有完全落在窗口内的（滚动区里的内容除外）。"""
    bad = []
    def in_scroll(w):
        p = w.parentWidget()
        while p is not None and p is not win:
            if isinstance(p, QScrollArea): return True
            p = p.parentWidget()
        return False
    def visit(w):
        for c in w.children():
            if isinstance(c, QWidget) and not c.isWindow() and c.isVisible() and not in_scroll(c):
                tl = c.mapTo(win, QPoint(0, 0))
                if tl.x() < 0 or tl.y() < 0 or tl.x() + c.width() > win.width() or tl.y() + c.height() > win.height():
                    bad.append({**describe(c), "bottom_in_window": tl.y() + c.height(), "right_in_window": tl.x() + c.width()})
                visit(c)
    visit(win)
    return bad

out = {}
app = gui_app.App(res, tmp / "out"); app.show(); settle()
# 快门声窗口
wav = tmp / "a.wav"
with wave.open(str(wav), "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\x00\x10" * 2 * 24000)
snd = {}
for tag, size in (("as_built", None), ("minus_100_height", (760, None)), ("minus_100_width", (660, None))):
    d = ShutterSoundDialog(export_dir=tmp / "CS", palette=theme.LIGHT); d.show(); settle()
    d.handle_drop([QUrl.fromLocalFile(str(wav))]); settle(200)
    if size:
        h = size[1] if size[1] is not None else d.sizeHint().height() - 100
        wd = size[0]
        d.setFixedSize(wd, h); settle(40)
    rec = {"size": d.size().toTuple(), "minHint": d.minimumSizeHint().toTuple(), "clipped_labels": clipped(d), "outside_window": outside(d)}
    for name in ("export_button", "filename_edit", "end_spin", "start_spin", "cancel_load_button", "play_button", "zoom_fit_button", "choose_button"):
        w = getattr(d, name)
        rec[name + "_fully_inside"] = w.isVisible() and (lambda tl: tl.x() >= 0 and tl.y() >= 0 and tl.x() + w.width() <= d.width() and tl.y() + w.height() <= d.height())(w.mapTo(d, QPoint(0, 0)))
    rec["waveform_height"] = d.waveform.height()
    snd[tag] = rec
    d.close(); settle(20)
out["shutter"] = snd
# 帮助窗口
hw = gui_help.HelpWindow(res, theme.LIGHT); hw.show(); settle()
help = {}
for tag, size in (("as_built", (860, 620)), ("height_520", (860, 520)), ("width_760", (760, 620)), ("width_700", (700, 620))):
    hw.setFixedSize(*size); settle(40)
    pages = {}
    for page in gui_help.HelpWindow.PAGE_KEYS:
        hw.show_page(page); settle(30)
        area = hw._pages[page]
        pages[page] = {"vmax": area.verticalScrollBar().maximum(), "hmax": area.horizontalScrollBar().maximum(), "viewport": [area.viewport().width(), area.viewport().height()], "content_w": area.widget().width(), "content_min_w": area.widget().minimumSizeHint().width()}
    help[tag] = {"size": hw.size().toTuple(), "minHint": hw.minimumSizeHint().toTuple(), "pages": pages, "clipped_labels": clipped(hw), "outside_window": outside(hw)}
out["help"] = help
hw.close(); settle(20)
# 许可弹窗
comp = next(c for c in gui_help.COMPONENTS if c.key == "fenestra")
lic = {}
for tag, size in (("as_built", (700, 520)), ("height_420", (700, 420))):
    ld = gui_help.LicenseDialog(res, theme.LIGHT, comp); ld.setFixedSize(*size); ld.show(); settle(40)
    rec = {"size": ld.size().toTuple(), "minHint": ld.minimumSizeHint().toTuple(), "clipped_labels": clipped(ld), "outside_window": outside(ld)}
    for name in ("_doc_buttons", "_search_edit", "_search_status"):
        w = getattr(ld, name)
        ws = w if isinstance(w, list) else [w]
        rec[name + "_inside"] = [x.isVisible() and (lambda tl: tl.x() >= 0 and tl.y() >= 0 and tl.x() + x.width() <= ld.width() and tl.y() + x.height() <= ld.height())(x.mapTo(ld, QPoint(0, 0))) for x in ws]
    vis = [sa for sa in ld.findChildren(QScrollArea) if sa.isVisible()]
    rec["viewer_viewport"] = [v.viewport().width(), v.viewport().height()] if vis else None
    rec["viewer_vmax"] = vis[0].verticalScrollBar().maximum() if vis else None
    lic[tag] = rec
    ld.close(); settle(20)
out["license"] = lic
app.close()
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
