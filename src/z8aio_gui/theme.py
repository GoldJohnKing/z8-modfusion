"""配色、样式表、系统主题和字体。界面不直接写颜色和字号，都从这里取。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication


@dataclass(frozen=True)
class Palette:
    """一套配色。浅色和深色各一份，样式表、调色板和自绘控件都按它取色。"""

    window: str
    panel: str
    border: str
    text: str
    secondary: str
    hint: str
    disabled: str
    button: str
    button_border: str
    button_hover: str
    accent: str
    accent_hover: str
    accent_text: str
    accent_disabled: str
    accent_disabled_text: str
    drop: str
    drop_border: str
    track: str
    ok: str
    bad: str
    link: str
    separator: str
    idle: str
    idle_text: str


LIGHT = Palette(
    window="#f3f3f3",
    panel="#ffffff",
    border="#e2e2e2",
    text="#1b1b1b",
    secondary="#5d5d5d",
    hint="#6b6b6b",
    disabled="#9a9a9a",
    button="#ffffff",
    button_border="#c9c9c9",
    button_hover="#a8a8a8",
    accent="#0067c0",
    accent_hover="#1f7cd0",
    accent_text="#ffffff",
    accent_disabled="#c6c6c6",
    accent_disabled_text="#595959",
    drop="#fafafa",
    drop_border="#b4b4b4",
    track="#dedede",
    ok="#0f7b0f",
    bad="#c42b1c",
    link="#0067c0",
    separator="#d6d6d6",
    idle="#d6d6d6",
    idle_text="#6a6a6a",
)
DARK = Palette(
    window="#1f1f1f",
    panel="#2b2b2b",
    border="#3f3f3f",
    text="#f4f4f4",
    secondary="#b9b9b9",
    hint="#a6a6a6",
    disabled="#707070",
    button="#2b2b2b",
    button_border="#4c4c4c",
    button_hover="#6a6a6a",
    accent="#4cc2ff",
    accent_hover="#79d1ff",
    accent_text="#0a0a0a",
    accent_disabled="#3d4a55",
    accent_disabled_text="#a8b6c2",
    drop="#252525",
    drop_border="#6c6c6c",
    track="#3a3a3a",
    ok="#6ccb5f",
    bad="#ff6b5e",
    link="#4cc2ff",
    separator="#3d3d3d",
    idle="#3d3d3d",
    idle_text="#9a9a9a",
)

BODY_PT = 13
# 角色到 (磅, 字重)。尺寸按演示稿的 1.5 倍定，磅为单位，Qt 会按系统 DPI 缩放。
# QLabel 角色生成样式表规则，自绘角色仅供 QPainter 使用。
LABEL_FONT_PT: dict[str, tuple[float, str]] = {
    "title": (16.5, "bold"),
    "author": (11, "normal"),
    "small": (11, "normal"),
    "status": (12, "normal"),
    "card_title": (13, "bold"),
    "card_body": (12, "normal"),
    "mono": (9.5, "normal"),
}
PAINTER_FONT_PT: dict[str, tuple[float, str]] = {
    "step": (11, "normal"),
    "step_num": (11, "normal"),
}
FONT_PT: dict[str, tuple[float, str]] = {**LABEL_FONT_PT, **PAINTER_FONT_PT}
QSS_WEIGHTS = {"normal": "normal", "bold": "bold"}
WEIGHTS = {
    "normal": QFont.Weight.Normal,
    "bold": QFont.Weight.Bold,
}
BODY_FAMILY_PREFERENCE = ("Segoe UI Variable Text", "Segoe UI")
FONT_FAMILIES = {"mono": ("Cascadia Mono", "Consolas")}


def palette_for(mode: str) -> Palette:
    return DARK if mode == "dark" else LIGHT


def system_theme() -> str:
    """系统的应用主题：深色返回 "dark"，其余返回 "light"。

    Qt 6.5 起自己读系统的应用主题，变化时会发 colorSchemeChanged 信号。
    还没有 QApplication 时只能返回 "light"。
    """
    app = QGuiApplication.instance()
    if app is None:
        return "light"
    scheme = app.styleHints().colorScheme()
    return "dark" if scheme == Qt.ColorScheme.Dark else "light"


def _available_family(preference: tuple[str, ...]) -> str | None:
    app = QGuiApplication.instance()
    if app is None:
        return None
    available = set(QFontDatabase.families())
    for name in preference:
        if name in available:
            return name
    return None


def body_family() -> str | None:
    return _available_family(BODY_FAMILY_PREFERENCE)


def font(role: str) -> QFont:
    points, weight = FONT_PT[role]
    result = QFont()
    result.setPointSizeF(float(points))
    result.setWeight(WEIGHTS[weight])
    family = (
        _available_family(FONT_FAMILIES[role])
        if role in FONT_FAMILIES
        else body_family()
    )
    if family is not None:
        result.setFamily(family)
    return result


def stylesheet(p: Palette) -> str:
    """整套样式表。圆角统一由 Qt 抗锯齿绘制。"""
    family = body_family() or _default_family()
    mono = _available_family(FONT_FAMILIES["mono"])
    mono_css = ", ".join(f'"{name}"' for name in (mono, "monospace") if name)
    label_rules = "\n".join(
        f'QLabel[role="{role}"] {{ font-size: {points:g}pt;'
        f' font-weight: {QSS_WEIGHTS[weight]};'
        + (f" font-family: {mono_css};" if role in FONT_FAMILIES else "")
        + " }"
        for role, (points, weight) in LABEL_FONT_PT.items()
    )
    tone_rules = (
        f'QLabel[tone="secondary"] {{ color: {p.secondary}; }}\n'
        f'QLabel[tone="hint"] {{ color: {p.hint}; }}'
    )
    return f"""
QWidget {{
    background: {p.window};
    color: {p.text};
    font-family: "{family}";
    font-size: {BODY_PT}pt;
}}
QWidget#row {{ background: transparent; }}
QLabel {{ background: transparent; }}
QWidget#card {{
    background: {p.panel};
    border: 1px solid {p.border};
    border-radius: 8px;
}}
QWidget#dropZone {{
    background: {p.drop};
    border: 2px dashed {p.drop_border};
    border-radius: 8px;
}}
{label_rules}
{tone_rules}
QPushButton {{
    background: {p.button};
    color: {p.text};
    border: 1px solid {p.button_border};
    border-radius: 6px;
    padding: 8px 18px;
}}
QPushButton:hover {{ border-color: {p.button_hover}; }}
QPushButton:pressed {{ background: {p.track}; }}
QPushButton:disabled {{ color: {p.disabled}; border-color: {p.border}; }}
QPushButton#primary {{
    background: {p.accent};
    color: {p.accent_text};
    border: none;
    font-weight: 600;
    padding: 10px 24px;
}}
QPushButton#primary:hover {{ background: {p.accent_hover}; }}
QPushButton#primary:pressed {{ background: {p.accent}; }}
QPushButton#primary:disabled {{ background: {p.accent_disabled}; color: {p.accent_disabled_text}; }}
QPushButton#icon {{ padding: 0; }}

QProgressBar {{
    background: {p.track};
    border: none;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
}}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 3px; }}
QTextBrowser, QDialog {{ background: {p.window}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {p.border}; border-radius: 5px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {p.hint}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QToolTip {{
    background: {p.panel};
    color: {p.text};
    border: 1px solid {p.border};
    padding: 4px 8px;
}}
"""


def _default_family() -> str:
    app = QGuiApplication.instance()
    if app is None:
        return "Sans Serif"
    return app.font().family()


def apply_palette(app: QApplication, mode: str) -> None:
    """设调色板和样式表。原生对话框（文件、消息框）靠调色板跟着变色。"""
    p = palette_for(mode)
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.window,
        QPalette.ColorRole.WindowText: p.text,
        QPalette.ColorRole.Base: p.panel,
        QPalette.ColorRole.AlternateBase: p.drop,
        QPalette.ColorRole.Text: p.text,
        QPalette.ColorRole.Button: p.button,
        QPalette.ColorRole.ButtonText: p.text,
        QPalette.ColorRole.Highlight: p.accent,
        QPalette.ColorRole.HighlightedText: p.accent_text,
        QPalette.ColorRole.Link: p.link,
        QPalette.ColorRole.ToolTipBase: p.panel,
        QPalette.ColorRole.ToolTipText: p.text,
        QPalette.ColorRole.PlaceholderText: p.hint,
        QPalette.ColorRole.Mid: p.border,
        QPalette.ColorRole.Dark: p.border,
        QPalette.ColorRole.Light: p.panel,
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(stylesheet(p))