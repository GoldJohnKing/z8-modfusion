"""F2 核查 1 的实验部分：模型说明卡片（ModelInfoPopover）的几何、悬停、焦点、主题和生命周期。

在真实数据目录和真实主窗口里，对 7 个类别各做：不限高、限高 400、限高 250、按屏幕限高，
每种情况下第一次显示、同锚点再次显示、换锚点显示，核对高度、滚动条、标签是否完整。
另测：鼠标移入移出的时间、点击与焦点交接、Esc、点击外部、切换主题后的颜色与高度、
折叠时关闭、窗口销毁后的清理、找不到屏幕时的回退、锚点被隐藏时的表现、窗口位置贴边时的弹出位置。

用法：QT_QPA_PLATFORM=offscreen [QT_SCALE_FACTOR=1.5] uv run --with PySide6-Essentials==6.12.1 python build/audit-exp-f2/f2_04_popover.py <tree> <data> <out.json>
"""
import contextlib
import io
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TREE = Path(sys.argv[1]).resolve()
DATA = Path(sys.argv[2]).resolve()
OUT = Path(sys.argv[3]).resolve()
sys.path.insert(0, str(TREE / "src"))

from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402
import shiboken6  # noqa: E402

from z8aio.models import CATEGORIES, DEFAULT_SELECTION  # noqa: E402
from z8aio_gui import app as gui_app  # noqa: E402
from z8aio_gui import theme, widgets  # noqa: E402
from z8aio_gui.model_catalog import VARIANT_ORDER  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402

qapp = QApplication.instance() or QApplication([])
tmp = OUT.parent / "f2-04-tmp"
tmp.mkdir(parents=True, exist_ok=True)
res = load_resources(DATA)
result = {
    "qt_scale_factor": os.environ.get("QT_SCALE_FACTOR"),
    "screen": qapp.primaryScreen().availableGeometry().getRect(),
    "logical_dpi": qapp.primaryScreen().logicalDotsPerInch(),
    "dpr": qapp.primaryScreen().devicePixelRatio(),
}
hooks = []
sys.excepthook = lambda *a: hooks.append(repr(a[1]))


def settle(ms=30):
    for _ in range(3):
        qapp.processEvents()
    QTest.qWait(ms)


app = gui_app.App(res, tmp / "out")
app.show()
settle()
sel = app.model_selector
sel.set_expanded(True)
settle()
pop = sel.popover
info = json.loads((DATA / "model-info.json").read_text(encoding="utf-8"))["categories"]


def labels():
    return [lb for lb in pop.findChildren(QLabel) if lb.isVisible() and lb.text()]


def labels_fit():
    bad = []
    for lb in labels():
        if lb.wordWrap():
            need = lb.heightForWidth(lb.width())
            if lb.height() < need:
                bad.append((lb.text()[:16], lb.width(), lb.height(), need))
        elif lb.width() < lb.sizeHint().width():
            bad.append((lb.text()[:16], lb.width(), lb.sizeHint().width()))
    return bad


def state():
    bar = pop._scroll.verticalScrollBar()
    return {"value": bar.value(), "max": bar.maximum(), "visible": bar.isVisible(), "step": bar.singleStep(), "page": bar.pageStep()}


def geo():
    fr = pop.frameGeometry()
    return [fr.x(), fr.y(), fr.width(), fr.height()]


# ---------- 基本属性 ----------
result["window_flags"] = {
    "tool": bool(pop.windowFlags() & Qt.WindowType.Tool),
    "frameless": bool(pop.windowFlags() & Qt.WindowType.FramelessWindowHint),
    "stays_on_top": bool(pop.windowFlags() & Qt.WindowType.WindowStaysOnTopHint),
    "parent_is_card": pop.parent() is sel,
    "focus_policy": pop.focusPolicy().name,
    "width_fixed": [pop.minimumWidth(), pop.maximumWidth()],
    "frame_width": pop.frameWidth(),
    "object_names": {"popover": pop.objectName(), "scroll": pop._scroll.objectName(), "title": pop._title_label.objectName()},
}

# ---------- P1 几何：7 类 × 4 种限高 × 3 次显示 ----------
orig_max_height = pop._max_height
cases = []
for key in sorted(CATEGORIES):
    for cap in (10**6, 400, 250, "screen"):
        if cap == "screen":
            pop._max_height = orig_max_height
        else:
            pop._max_height = (lambda _anchor, c=cap: c)
        limit = pop._max_height(sel.help_button(key))
        first = None
        for attempt, (label, anchor_key) in enumerate((("first", key), ("same_anchor", key), ("other_anchor", sorted(k for k in CATEGORIES if k != key)[0]))):
            pop.show_category(sel._category_info(anchor_key), sel.help_button(anchor_key))
            settle()
            needed_total, needed_body = pop._needed_height(pop._body_container.width())
            names = pop.variant_names()
            order = [info[anchor_key]["variants"][v]["name"] for v in VARIANT_ORDER[anchor_key]]
            rec = {
                "attempt": label, "category": anchor_key, "cap": cap, "limit": limit,
                "height": pop.height(), "expected_height": min(needed_total, limit), "height_ok": pop.height() == min(needed_total, limit),
                "needed_total": needed_total, "needed_body": needed_body,
                "scroll": state(), "capped": needed_total > limit,
                "scrollbar_matches_capped": state()["visible"] == (needed_total > limit),
                "hbar_max": pop._scroll.horizontalScrollBar().maximum(),
                "body_height": pop._body_container.height(), "body_ge_needed": pop._body_container.height() >= needed_body,
                "scroll_min_height": pop._scroll.minimumHeight(),
                "labels_fit": labels_fit(),
                "names_ok": names == order,
                "tags": [t.text() for t in pop.default_tags()],
                "first_name_one_line": pop._name_labels[0].height() <= pop._name_labels[0].fontMetrics().height() + 2,
                "visible": pop.isVisible(),
            }
            if label == "first":
                first = rec["height"]
                if rec["scroll"]["max"] > 0:
                    bar = pop._scroll.verticalScrollBar()
                    bar.setValue(bar.maximum())
                    settle(10)
                    last = labels()[-1]
                    rec["scrolled_to_end"] = {
                        "value": bar.value(), "last_label_bottom_in_viewport": last.mapTo(pop._scroll.viewport(), QPoint(0, 0)).y() + last.height(),
                        "viewport_height": pop._scroll.viewport().height(),
                    }
                    rec["scrolled_to_end"]["last_line_fully_visible"] = rec["scrolled_to_end"]["last_label_bottom_in_viewport"] <= rec["scrolled_to_end"]["viewport_height"]
                    bar.setValue(0)
                    settle(10)
                    # 键盘滚动
                    keys = {}
                    pop.setFocus()
                    for k in ("Down", "PageDown", "End", "Home", "Up"):
                        QTest.keyClick(pop, getattr(Qt.Key, "Key_" + k))
                        settle(5)
                        keys[k] = pop._scroll.verticalScrollBar().value()
                    rec["keyboard_scroll_values"] = keys
            else:
                rec["same_height_as_first"] = rec["height"] == first
            cases.append(rec)
pop._max_height = orig_max_height
result["geometry_cases"] = cases

# ---------- P3 位置：主窗口贴边 ----------
positions = []
screen = qapp.primaryScreen().availableGeometry()
pop.dismiss()
settle()
for name, (x, y) in {
    "top_left": (screen.left(), screen.top()),
    "right_edge": (screen.right() - app.width() + 1, screen.top() + 40),
    "bottom_right": (screen.right() - app.width() + 1, screen.bottom() - app.height() + 1),
    "bottom_left": (screen.left(), screen.bottom() - app.height() + 1),
    "half_off_right": (screen.right() - app.width() // 2, screen.top() + 40),
    "center": (screen.center().x() - app.width() // 2, screen.center().y() - app.height() // 2),
}.items():
    app.move(x, y)
    settle(20)
    for key in ("qdata_ani", "700", "744"):
        btn = sel.help_button(key)
        pop.show_category(sel._category_info(key), btn)
        settle()
        fr = pop.frameGeometry()
        btl = btn.mapToGlobal(QPoint(0, 0))
        anchor_rect = [btl.x(), btl.y(), btn.width(), btn.height()]
        inside = fr.left() >= screen.left() + 8 and fr.right() <= screen.right() - 8 and fr.top() >= screen.top() + 8 and fr.bottom() <= screen.bottom() - 8
        positions.append({
            "window_pos": name, "category": key, "popover": [fr.x(), fr.y(), fr.width(), fr.height()], "anchor": anchor_rect,
            "inside_screen_margin8": inside,
            "side": "right" if fr.left() >= anchor_rect[0] + anchor_rect[2] else ("left" if fr.right() < anchor_rect[0] else "covers"),
            "covers_anchor": fr.contains(btl.x() + 2, btl.y() + 2),
            "vertical": "same_top" if fr.top() == anchor_rect[1] else ("moved_up" if fr.top() < anchor_rect[1] else "moved_down"),
        })
pop.dismiss()
settle()
result["positions"] = positions
app.move(screen.center().x() - app.width() // 2, screen.center().y() - app.height() // 2)
settle(20)

# ---------- P4 悬停时间 ----------
btn = sel.help_button("700")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter))
QTest.qWait(150)
t150 = pop.isVisible()
QTest.qWait(170)
t320 = pop.isVisible()
QApplication.sendEvent(btn, QEvent(QEvent.Type.Leave))
QTest.qWait(120)
l120 = pop.isVisible()
QTest.qWait(180)
l300 = pop.isVisible()
result["hover_timing"] = {"visible_at_150ms": t150, "visible_at_320ms": t320, "visible_120ms_after_leave": l120, "visible_300ms_after_leave": l300}

# ---------- P5 点击与焦点 ----------
btn = sel.help_button("744")
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter))
QTest.qWait(40)
focus_before = qapp.focusWidget()
btn.click()
QTest.qWait(10)
click_shown = pop.isVisible()
focus_after_click = qapp.focusWidget()
QTest.keyClick(pop, Qt.Key.Key_Escape)
settle(10)
esc_hidden = not pop.isVisible()
focus_after_esc = qapp.focusWidget()
result["click_focus"] = {
    "click_shows_at_once": click_shown, "focus_before": type(focus_before).__name__ if focus_before else None,
    "focus_after_click_is_popover": focus_after_click is pop,
    "esc_hides": esc_hidden, "focus_after_esc_is_anchor": focus_after_esc is btn,
    "hide_timer_active_after_esc": pop._hide_timer.isActive(), "filter_installed_after_esc": pop._filter_installed,
}

# ---------- P6 悬停显示（无焦点）时按 Esc ----------
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter))
QTest.qWait(320)
hover_visible = pop.isVisible()
focus_during_hover = qapp.focusWidget()
QTest.keyClick(app, Qt.Key.Key_Escape)
settle(10)
result["hover_esc"] = {"visible": hover_visible, "focus_is_popover": focus_during_hover is pop, "hidden_after_esc": not pop.isVisible(), "focus_unchanged": qapp.focusWidget() is focus_during_hover}

# ---------- P5b 点击外部 ----------
btn.click()
QTest.qWait(20)
shown = pop.isVisible()
combo = sel._combos["744"]
QTest.mousePress(combo, Qt.MouseButton.LeftButton)
settle(10)
QApplication.sendEvent(combo, QEvent(QEvent.Type.Leave))
QTest.keyClick(combo, Qt.Key.Key_Escape)
settle(10)
result["click_outside"] = {"shown": shown, "hidden_after_press_on_combo": not pop.isVisible()}

# ---------- P7 主题切换 ----------
theme_res = {}
for key in ("700", "744"):
    pop.show_category(sel._category_info(key), sel.help_button(key))
    settle()
    h_before = pop.height()
    rec = {"height_before": h_before}
    for mode, scheme in (("dark", Qt.ColorScheme.Dark), ("light", Qt.ColorScheme.Light)):
        app.on_color_scheme_changed(scheme)
        settle(20)
        pal = theme.palette_for(mode)
        img = pop.grab().toImage()
        bg_title = img.pixel(6, 4)
        vp = pop._scroll.viewport()
        tl = vp.mapTo(pop, QPoint(0, 0))
        bg_viewport = img.pixel(tl.x() + 2, tl.y() + 2)
        # 文字像素：与背景色差明显的像素数
        diff = 0
        for yy in range(0, img.height(), 2):
            for xx in range(0, img.width(), 2):
                c = img.pixel(xx, yy)
                if abs(c & 0xFF - bg_title & 0xFF) > 60:
                    diff += 1
        rec[mode] = {
            "visible": pop.isVisible(), "height": pop.height(), "height_unchanged": pop.height() == h_before,
            "bg_title_px": hex(bg_title), "bg_viewport_px": hex(bg_viewport),
            "palette_panel": pal.panel, "bg_title_is_panel": QColor(bg_title).name() == QColor(pal.panel).name(),
            "bg_viewport_is_panel_or_equal": QColor(bg_viewport).name() == QColor(pal.panel).name() or bg_viewport == bg_title,
            "text_like_samples": diff, "label_inline_stylesheets": sum(1 for lb in pop.findChildren(QLabel) if lb.styleSheet()),
        }
    theme_res[key] = rec
result["theme"] = theme_res

# ---------- P8 折叠时关闭 ----------
pop.show_category(sel._category_info("700"), sel.help_button("700"))
settle()
was_visible = pop.isVisible()
sel.set_expanded(False)
settle()
result["collapse"] = {"was_visible": was_visible, "hidden_after_collapse": not pop.isVisible(), "hide_timer_active": pop._hide_timer.isActive(), "hover_timer_active": sel._hover_timer.isActive(), "filter_installed": pop._filter_installed}
sel.set_expanded(True)
settle()

# ---------- P10 找不到屏幕时回退 ----------
orig_screen_at = widgets._screen_at
widgets._screen_at = lambda _pos: None
pop._screen_at = None
result["screen_fallback"] = {
    "max_height": pop._max_height(sel.help_button("700")),
    "expected": qapp.primaryScreen().availableGeometry().height() - 32,
}
try:
    pop.show_category(sel._category_info("700"), sel.help_button("700"))
    settle()
    result["screen_fallback"]["shown"] = pop.isVisible()
    result["screen_fallback"]["position"] = geo()
except Exception as exc:  # noqa: BLE001
    result["screen_fallback"]["exception"] = repr(exc)
widgets._screen_at = orig_screen_at
pop.dismiss()
settle()

# ---------- P11/P12 锚点被隐藏 ----------
btn = sel.help_button("700")
pop.show_category(sel._category_info("700"), btn)
settle()
app._pages.setCurrentIndex(1)
settle(300)
still_visible_page_hidden = pop.isVisible()
pop.dismiss()
settle()
app._pages.setCurrentIndex(0)
settle()
QApplication.sendEvent(btn, QEvent(QEvent.Type.Enter))
app._pages.setCurrentIndex(1)
QTest.qWait(400)
shown_after_anchor_hidden = pop.isVisible()
anchor_visible = btn.isVisible()
pop.dismiss()
QApplication.sendEvent(btn, QEvent(QEvent.Type.Leave))
app._pages.setCurrentIndex(0)
settle(50)
result["anchor_hidden"] = {"popover_stays_visible_when_page_hidden": still_visible_page_hidden, "hover_timer_shows_for_hidden_anchor": shown_after_anchor_hidden, "anchor_visible": anchor_visible}

# ---------- P9 生命周期 ----------
pop.show_category(sel._category_info("700"), sel.help_button("700"))
settle()
was_visible = pop.isVisible()
app.close()
app.deleteLater()
qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
qapp.processEvents()
alive = shiboken6.isValid(pop)
app2 = gui_app.App(res, tmp / "out")
app2.show()
QTest.mousePress(app2._github_button, Qt.MouseButton.LeftButton)
QTest.keyClick(app2, Qt.Key.Key_Escape)
settle(50)
result["lifecycle"] = {"visible_before_close": was_visible, "popover_destroyed_with_window": not alive, "python_exceptions_in_hooks": hooks}
app2.close()
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps({k: (v if k != "geometry_cases" else f"{len(v)} cases, problems={sum(1 for c in v if not (c['height_ok'] and c['scrollbar_matches_capped'] and c['hbar_max'] == 0 and c['body_ge_needed'] and not c['labels_fit'] and c['names_ok'] and c['visible'] and c['first_name_one_line'] and c.get('same_height_as_first', True) and c.get('scrolled_to_end', {}).get('last_line_fully_visible', True)))}") for k, v in result.items()}, ensure_ascii=False, indent=1, default=str))
