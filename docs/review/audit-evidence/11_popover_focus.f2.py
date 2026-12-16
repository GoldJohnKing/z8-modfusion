"""F2 实验：说明卡片由悬停显示时，键盘焦点和活动窗口有没有变化（第一轮点击之前与之后）。"""
import os, sys, json
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from z8aio_gui import app as gui_app
from z8aio_gui.resources import load_resources

qapp = QApplication.instance() or QApplication([])
res = load_resources(ROOT / "build/audit-exp-f2/gui-data-f2")
app = gui_app.App(res, Path("/tmp/opencode/f2-focus-out"))
app.show(); qapp.processEvents(); QTest.qWait(30)
sel = app.model_selector; sel.set_expanded(True); qapp.processEvents(); QTest.qWait(30)
pop = sel.popover
btn = sel.help_button("744")
gen = app._generate_button

def snap(tag):
    fw = qapp.focusWidget()
    aw = QApplication.activeWindow()
    print(tag, "| popover visible", pop.isVisible(), "active", pop.isActiveWindow(), "| app active", app.isActiveWindow(),
          "| focus", type(fw).__name__ if fw else None, "" if fw is not btn else "(744 问号)", "| activeWindow is popover", aw is pop, "| activeWindow is app", aw is app)

def settle(ms=40):
    for _ in range(3): qapp.processEvents()
    QTest.qWait(ms)

gen.setFocus(); qapp.processEvents()
snap("0 初始（焦点放在生成按钮）")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter)); QTest.qWait(320)
snap("1 第一次悬停显示")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Leave)); QTest.qWait(300)
snap("2 鼠标离开后关闭")
btn.click(); QTest.qWait(20)
snap("3 点击显示")
QTest.keyClick(pop, Qt.Key.Key_Escape); settle(10)
snap("4 Esc 关闭")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter)); QTest.qWait(320)
snap("5 点击之后的悬停显示")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Leave)); QTest.qWait(300)
snap("6 鼠标离开后关闭")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter)); QTest.qWait(320)
snap("7 再次悬停显示")
# 悬停显示时按空格：触发的是哪个控件
QTest.keyClick(pop if pop.isActiveWindow() else app, Qt.Key.Key_Space); QTest.qWait(50)
snap("8 悬停显示时按空格之后")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Leave)); QTest.qWait(300)
snap("9")
# 主窗口之外有没有焦点：关闭说明卡片后焦点落在哪
combo = sel._combos["744"]; combo.setFocus(); qapp.processEvents()
snap("10 焦点放在下拉框")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter)); QTest.qWait(320)
snap("11 悬停显示")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Leave)); QTest.qWait(300)
snap("12 关闭后焦点")
app.close()
