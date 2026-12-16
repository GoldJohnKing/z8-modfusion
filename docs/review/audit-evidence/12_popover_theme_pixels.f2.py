import os, sys, json
from pathlib import Path
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel
from z8aio_gui import app as gui_app, theme
from z8aio_gui.resources import load_resources

qapp = QApplication.instance() or QApplication([])
out = Path("/tmp/opencode/f2-pop-img"); out.mkdir(parents=True, exist_ok=True)
res = load_resources(ROOT / "build/audit-exp-f2/gui-data-f2")
app = gui_app.App(res, Path("/tmp/opencode/f2-pop-out"))
app.show(); qapp.processEvents(); QTest.qWait(30)
sel = app.model_selector; sel.set_expanded(True); qapp.processEvents(); QTest.qWait(30)
pop = sel.popover
print("LIGHT", theme.LIGHT.text, theme.LIGHT.panel, theme.LIGHT.hint, theme.LIGHT.secondary, "DARK", theme.DARK.text, theme.DARK.panel, theme.DARK.hint)
def settle(ms=40):
    for _ in range(3): qapp.processEvents()
    QTest.qWait(ms)
def hist(img, name):
    h = {}
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixel(x, y); h[c] = h.get(c, 0) + 1
    top = sorted(h.items(), key=lambda kv: -kv[1])[:8]
    print(name, "size", img.width(), img.height(), "top colors", [(hex(c), n) for c, n in top])
    img.save(str(out / name))
for key in ("744",):
    pop.show_category(sel._category_info(key), sel.help_button(key)); settle()
    img = pop.grab().toImage(); hist(img, f"{key}-light-initial.png")
    # 直接渲染到 QPixmap（不用 grab）
    pm = QPixmap(pop.size()); pop.render(pm); hist(pm.toImage(), f"{key}-light-render.png")
    app.on_color_scheme_changed(Qt.ColorScheme.Dark); settle()
    hist(pop.grab().toImage(), f"{key}-dark.png")
    app.on_color_scheme_changed(Qt.ColorScheme.Light); settle()
    hist(pop.grab().toImage(), f"{key}-light-back.png")
    lab = pop._name_labels[0]
    print("name label palette color", lab.palette().color(lab.foregroundRole()).name(), "size", lab.width(), lab.height(), "visible", lab.isVisible(), "text", lab.text())
    print("scen label palette", pop.findChildren(QLabel)[5].palette().color(pop.findChildren(QLabel)[5].foregroundRole()).name() if len(pop.findChildren(QLabel))>5 else None)
    qapp.processEvents()
    hist(pop.grab().toImage(), f"{key}-light-back2.png")
    # 主窗口里标签的颜色
    print("selector badge palette", sel.badge_label.palette().color(sel.badge_label.foregroundRole()).name())
app.close()
