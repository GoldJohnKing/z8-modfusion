import os, sys, time, json
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import Qt, QEvent, QPoint, QModelIndex
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionComboBox, QAbstractItemView
from z8aio_gui import app as gui_app, theme
from z8aio_gui.resources import load_resources
from z8aio_gui.widgets import ModelSelectorCard
from z8aio_gui.model_catalog import load_model_info

app = QApplication.instance() or QApplication([])
res = load_resources(ROOT / "build/audit-exp-f2/gui-data-f2")
w = gui_app.App(res, Path("/tmp/opencode/f2-dbg-out"))
w.show()
app.processEvents(); QTest.qWait(20)
QTest.mouseClick(w.model_selector._toggle_button, Qt.MouseButton.LeftButton)
app.processEvents(); QTest.qWait(20)
sel = w.model_selector
print("app style", app.style().objectName(), "combo style", sel._combos["744"].style().objectName())
def info(tag, combo, opened_by):
    v = combo.view()
    opt = QStyleOptionComboBox()
    combo.initStyleOption(opt)
    print(tag, "opened_by", opened_by,
          "SH_ComboBox_Popup", combo.style().styleHint(QStyle.StyleHint.SH_ComboBox_Popup, opt, combo),
          "combo.sizeHint", combo.sizeHint().toTuple(), "combo minHint", combo.minimumSizeHint().toTuple(), "combo geom", combo.geometry().size().toTuple(),
          "container size", v.window().size().toTuple(), "view geom", v.geometry().getRect(), "viewport", v.viewport().size().toTuple(),
          "colHint", v.sizeHintForColumn(0), "view.sizeHint", v.sizeHint().toTuple(),
          "hbar max", v.horizontalScrollBar().maximum(), "elide", v.textElideMode(), "wrap", v.isWrapping(), "flow", v.flow(),
          "container visible", v.window().isVisible(), "container pos", v.window().pos().toTuple())
combo = sel._combos["744"]
QTest.mouseClick(combo, Qt.MouseButton.LeftButton)
app.processEvents(); QTest.qWait(20)
info("A", combo, "mouseClick")
idx = combo.model().index(3, 0)
rect = combo.view().visualRect(idx)
vp = combo.view().viewport()
print("click at", rect.center(), "viewport size", vp.size().toTuple(), "indexAt", combo.view().indexAt(rect.center()).row(), "visibleRegion empty", combo.view().visibleRegion().isEmpty(), "view rect contains", combo.view().rect().contains(rect.center()))
QTest.mouseClick(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
app.processEvents(); QTest.qWait(20)
print("A after click: current", combo.currentIndex(), combo.currentData(), "container visible", combo.view().window().isVisible(), "selection", sel.selection()["744"])
if combo.view().window().isVisible():
    combo.hidePopup()
app.processEvents(); QTest.qWait(20)
combo.showPopup()
app.processEvents(); QTest.qWait(20)
info("B", combo, "showPopup")
idx = combo.model().index(3, 0)
rect = combo.view().visualRect(idx)
QTest.mouseClick(combo.view().viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
app.processEvents(); QTest.qWait(20)
print("B after click: current", combo.currentIndex(), combo.currentData(), "container visible", combo.view().window().isVisible(), "selection", sel.selection()["744"])
if combo.view().window().isVisible():
    combo.hidePopup()
app.processEvents(); QTest.qWait(20)
# keyboard path: open popup, Down x3, Enter
QTest.keyClick(combo, Qt.Key.Key_Down); QTest.keyClick(combo, Qt.Key.Key_Down); QTest.keyClick(combo, Qt.Key.Key_Down)
app.processEvents(); QTest.qWait(20)
print("C after 3x Down (no popup): current", combo.currentIndex(), combo.currentData(), "badge", sel.badge_label.text())
combo.showPopup(); app.processEvents(); QTest.qWait(20)
QTest.keyClick(combo.view(), Qt.Key.Key_Down); QTest.keyClick(combo.view(), Qt.Key.Key_Down); QTest.keyClick(combo.view(), Qt.Key.Key_Return)
app.processEvents(); QTest.qWait(20)
print("C popup Down Down Enter: current", combo.currentIndex(), combo.currentData(), "container visible", combo.view().window().isVisible(), "selection", sel.selection()["744"], "badge", sel.badge_label.text())
w.close()

# standalone card like round-1 pytest
info2 = load_model_info(res.model_info_path)
card = ModelSelectorCard(info2, palette=theme.LIGHT, help_svg_path=res.root / "help.svg")
card.show(); app.processEvents(); QTest.qWait(20)
combo = card._combos["744"]
combo.showPopup(); app.processEvents(); QTest.qWait(20)
info("S", combo, "showPopup")
idx = combo.model().index(3, 0)
rect = combo.view().visualRect(idx)
QTest.mouseClick(combo.view().viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
app.processEvents(); QTest.qWait(20)
print("S after click: current", combo.currentIndex(), combo.currentData())
card.close()

# 渲染下拉弹层，量文字实际画到的最右列
w.show(); app.processEvents(); QTest.qWait(20)
combo = sel._combos["744"]
combo.showPopup(); app.processEvents(); QTest.qWait(30)
container = combo.view().window()
pm = container.grab()
img = pm.toImage()
wpx, hpx = img.width(), img.height()
bg = img.pixel(2, 2)
rightmost = -1
for y in range(hpx):
    for x in range(wpx - 1, -1, -1):
        if img.pixel(x, y) != bg:
            rightmost = max(rightmost, x)
            break
print("popup grab", wpx, hpx, "bg", hex(bg), "rightmost painted column", rightmost, "of", wpx - 1)
print("row rects", [combo.view().visualRect(combo.model().index(i, 0)).getRect() for i in range(combo.count())])
print("name widths", [combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count())])
combo.hidePopup()
# 第一轮数据（名称更长）同样的量法
info1 = json.loads((ROOT / "build/gui-data/model-info.json").read_text(encoding="utf-8"))
card1 = ModelSelectorCard(info1, palette=theme.LIGHT, help_svg_path=res.root / "help.svg")
card1.resize(648, card1.sizeHint().height()); card1.show(); app.processEvents(); QTest.qWait(20)
QTest.mouseClick(card1._toggle_button, Qt.MouseButton.LeftButton); app.processEvents(); QTest.qWait(20)
fm = card1._combos["744"].fontMetrics()
print("round1 names with new-code font widths (qdata_ani):", [(card1._combos["qdata_ani"].itemText(i), fm.horizontalAdvance(card1._combos["qdata_ani"].itemText(i))) for i in range(card1._combos["qdata_ani"].count())])
card1.close()
