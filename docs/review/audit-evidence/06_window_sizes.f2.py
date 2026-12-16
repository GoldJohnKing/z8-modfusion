"""F2 核查 4：固定尺寸窗口与内容是否匹配（offscreen，逻辑像素）。

量每个窗口在每个状态下的尺寸、minimumSizeHint，并做两种检查：
  overflow  可见子控件的矩形越出父控件；
  clipped   可见 QLabel 没有自动换行时宽度小于建议宽度，自动换行时高度小于需要的高度。
用法：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python build/audit-exp-f2/f2_03_window_sizes.py <tree> <data> <out.json>
"""
import json
import os
import sys
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TREE = Path(sys.argv[1]).resolve()
DATA = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3]).resolve()
sys.path.insert(0, str(TREE / "src"))

from PySide6.QtCore import QPoint, Qt, QUrl  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QWidget  # noqa: E402

from z8aio_gui import app as gui_app  # noqa: E402
from z8aio_gui import help_window as gui_help  # noqa: E402
from z8aio_gui import theme  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402
from z8aio_gui.shutter_sound import ShutterSoundDialog  # noqa: E402

qapp = QApplication.instance() or QApplication([])
tmp = OUT.parent / "f2-03-tmp"
tmp.mkdir(parents=True, exist_ok=True)


def settle(n=4):
    for _ in range(n):
        qapp.processEvents()
        QTest.qWait(5)


def describe(w):
    return {"type": type(w).__name__, "objectName": w.objectName(), "text": (w.text()[:24] if isinstance(w, QLabel) else ""), "geometry": w.geometry().getRect()}


def overflow(win, skip_kinds=()):
    bad = []

    def visit(w):
        for child in w.children():
            if isinstance(child, QWidget) and not child.isWindow() and child.isVisible():
                g = child.geometry()
                pr = w.rect()
                inside = pr.contains(g.topLeft()) and pr.contains(g.bottomRight())
                if not inside and not isinstance(child, skip_kinds):
                    bad.append({**describe(child), "parent": describe(w), "parent_size": [w.width(), w.height()]})
                visit(child)
    visit(win)
    return bad


def clipped_labels(win):
    res = []
    for lb in win.findChildren(QLabel):
        if not lb.isVisible() or not lb.text():
            continue
        if lb.wordWrap():
            need = lb.heightForWidth(lb.width())
            if lb.height() < need:
                res.append({**describe(lb), "needs_height": need})
        elif lb.width() < lb.sizeHint().width():
            res.append({**describe(lb), "needs_width": lb.sizeHint().width()})
    return res


def in_window(win, w):
    """控件是否完全落在窗口矩形里（对滚动区里的内容不适用）。"""
    tl = w.mapTo(win, QPoint(0, 0))
    return tl.x() >= 0 and tl.y() >= 0 and tl.x() + w.width() <= win.width() and tl.y() + w.height() <= win.height()


result = {"screen": qapp.primaryScreen().availableGeometry().getRect(), "logical_dpi": qapp.primaryScreen().logicalDotsPerInch()}
res = load_resources(DATA)

# ---------- 主窗口 ----------
app = gui_app.App(load_resources(DATA), tmp / "out")
app.show()
settle()
main = {}
main["collapsed"] = {"size": app.size().toTuple(), "min": app.minimumSize().toTuple(), "max": app.maximumSize().toTuple(), "minHint": app.minimumSizeHint().toTuple(), "overflow": overflow(app), "clipped": clipped_labels(app)}
app.model_selector.set_expanded(True)
settle()
app._status_name.setText("Z_8 0311.bin")
app._status_message.setText("SHA-256 与期望值一致")
app._status_row.setVisible(True)
app._relayout()
settle()
main["expanded_file"] = {"size": app.size().toTuple(), "minHint": app.minimumSizeHint().toTuple(), "overflow": overflow(app), "clipped": clipped_labels(app)}
gen = app._generate_button
main["expanded_file"]["generate_button_y_range"] = [gen.mapTo(app, QPoint(0, 0)).y(), gen.mapTo(app, QPoint(0, 0)).y() + gen.height()]
main["expanded_file"]["generate_button_inside_window"] = in_window(app, gen)
# 下拉列表：每项的建议宽度是否放得进弹出列表
combos = {}
for key, combo in app.model_selector._combos.items():
    combo.showPopup()
    settle(2)
    view = combo.view()
    widths = [view.sizeHintForIndex(combo.model().index(i, 0)).width() for i in range(combo.count())]
    combos[key] = {"combo_width": combo.width(), "popup_width": view.window().width(), "viewport_width": view.viewport().width(), "widest_item": max(widths), "fits": max(widths) <= view.viewport().width(), "elide": view.textElideMode().name, "SH_ComboBox_Popup": combo.style().styleHint(combo.style().StyleHint.SH_ComboBox_Popup, None, combo)}
    combo.hidePopup()
    settle(2)
main["combo_popups"] = combos
app.model_selector.set_expanded(False)
settle()
# 工具页
app.set_mode("tools")
settle()
main["tools_page"] = {"size": app.size().toTuple(), "overflow": overflow(app), "clipped": clipped_labels(app), "tools_scroll_vmax": app._tools_scroll.verticalScrollBar().maximum()}
app.set_mode("firmware")
settle()
result["main_window"] = main

# ---------- 帮助窗口 ----------
hw = gui_help.HelpWindow(res, theme.LIGHT)
hw.show()
settle()
help = {"size": hw.size().toTuple(), "min": hw.minimumSize().toTuple(), "max": hw.maximumSize().toTuple(), "minHint": hw.minimumSizeHint().toTuple(), "sizeHint": hw.sizeHint().toTuple()}
pages = {}
for page in gui_help.HelpWindow.PAGE_KEYS:
    hw.show_page(page)
    settle()
    area = hw._pages[page]
    pages[page] = {"vmax": area.verticalScrollBar().maximum(), "hmax": area.horizontalScrollBar().maximum(), "content_height": area.widget().height(), "viewport": [area.viewport().width(), area.viewport().height()], "overflow_outside_pages": overflow(hw, skip_kinds=(QScrollArea,)), "clipped": clipped_labels(hw)}
help["pages"] = pages
# 找到非滚动区里被裁切的标签：只看 rail 与顶部
rail_clipped = [c for c in clipped_labels(hw)]
help["rail_clipped"] = rail_clipped
result["help_window"] = help
hw.close()
settle()

# ---------- 许可弹窗 ----------
comp = next(c for c in gui_help.COMPONENTS if c.key == "fenestra")
ld = gui_help.LicenseDialog(res, theme.LIGHT, comp)
ld.show()
settle()
lic = {"size": ld.size().toTuple(), "min": ld.minimumSize().toTuple(), "max": ld.maximumSize().toTuple(), "minHint": ld.minimumSizeHint().toTuple(), "overflow": overflow(ld, skip_kinds=(QScrollArea,)), "clipped": clipped_labels(ld)}
buttons = ld._doc_buttons
find_top = ld._search_edit.geometry().y()
lic["doc_button_rows"] = sorted({b.geometry().y() for b in buttons})
lic["doc_buttons_max_bottom"] = max(b.geometry().bottom() for b in buttons)
lic["find_row_top_in_dialog"] = ld._search_edit.mapTo(ld, QPoint(0, 0)).y()
lic["doc_buttons_overlap_find_row"] = lic["doc_buttons_max_bottom"] >= lic["find_row_top_in_dialog"]
viewer = None
for sa in ld.findChildren(QScrollArea):
    if sa.isVisible():
        viewer = sa
        break
if viewer is not None:
    lic["text_viewer"] = {"viewport": [viewer.viewport().width(), viewer.viewport().height()], "vmax": viewer.verticalScrollBar().maximum(), "hmax": viewer.horizontalScrollBar().maximum()}
lic["visible_buttons"] = [describe(b) for b in ld.findChildren(QWidget) if b.isVisible() and b.__class__.__name__ in ("QPushButton", "QLineEdit") and b not in buttons]
result["license_dialog"] = lic
ld.close()
settle()

# ---------- 快门声窗口 ----------
def make_wav(path, seconds=3.0, rate=48000):
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        import math
        w.writeframes(b"".join(int(12000 * math.sin(2 * math.pi * 440 * n / rate)).to_bytes(2, "little", signed=True) * 2 for n in range(frames)))

snd = {}
dlg = ShutterSoundDialog(export_dir=tmp / "CUSTOM_SOUND", palette=theme.LIGHT)
dlg.show()
settle()
snd["empty"] = {"size": dlg.size().toTuple(), "min": dlg.minimumSize().toTuple(), "max": dlg.maximumSize().toTuple(), "minHint": dlg.minimumSizeHint().toTuple(), "sizeHint": dlg.sizeHint().toTuple(), "overflow": overflow(dlg), "clipped": clipped_labels(dlg)}
snd["empty"]["export_button_inside_window"] = in_window(dlg, dlg.export_button)
wav = tmp / "短文件名.wav"
make_wav(wav)
dlg.handle_drop([QUrl.fromLocalFile(str(wav))])
settle()
snd["loaded"] = {"size": dlg.size().toTuple(), "minHint": dlg.minimumSizeHint().toTuple(), "overflow": overflow(dlg), "clipped": clipped_labels(dlg), "name": dlg.file_name_label.text(), "meta": dlg.file_meta_label.text()}
snd["loaded"]["meta_label_inside_window"] = in_window(dlg, dlg.file_meta_label)
long_name = ("很长的音频文件名_用来确认固定宽度窗口里的文件名被截断后仍能通过悬停提示看完整" * 2) + ".wav"  # 76 个汉字，228 字节
longp = tmp / long_name
make_wav(longp)
dlg.handle_drop([QUrl.fromLocalFile(str(longp))])
settle()
snd["long_name"] = {"size": dlg.size().toTuple(), "minHint": dlg.minimumSizeHint().toTuple(), "minHint_width_gt_window": dlg.minimumSizeHint().width() > dlg.width(), "overflow": overflow(dlg), "clipped": clipped_labels(dlg), "name_len": len(dlg.file_name_label.text()), "tooltip_equals_text": dlg.file_name_label.toolTip() == dlg.file_name_label.text(), "meta": dlg.file_meta_label.text()}
snd["long_name"]["meta_label_inside_window"] = in_window(dlg, dlg.file_meta_label)
snd["long_name"]["meta_label_geometry"] = describe(dlg.file_meta_label)
snd["long_name"]["name_label_geometry"] = describe(dlg.file_name_label)
snd["long_name"]["export_button_inside_window"] = in_window(dlg, dlg.export_button)
result["shutter_dialog"] = snd
dlg.close()
settle()
app.close()
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(result, ensure_ascii=False, indent=1, default=str))
