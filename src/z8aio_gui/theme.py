"""配色、样式表、系统主题和字体。界面不直接写颜色和字号，都从这里取。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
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
    # 帮助窗口与许可弹窗的语义色
    rail: str
    accent_soft: str
    warn_bg: str
    warn_border: str
    code_bg: str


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
    rail="#ebebeb",
    accent_soft="#e4eff9",
    warn_bg="#fff8e6",
    warn_border="#e6c677",
    code_bg="#f6f6f6",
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
    rail="#252525",
    accent_soft="#263844",
    warn_bg="#332c1c",
    warn_border="#6b582a",
    code_bg="#232323",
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
    "model_badge": (10, "normal"),
    "model_reset": (10.5, "normal"),
    "model_group_title": (11.5, "bold"),
    "model_group_desc": (10.5, "normal"),
    "mono": (9.5, "normal"),
    # 帮助窗口与许可弹窗的 QLabel 角色
    "page_title": (16, "bold"),
    "group_title": (13, "bold"),
    "step_badge": (11, "bold"),
    "help_body": (11.5, "normal"),
    "help_note": (11.5, "normal"),
    # 配套工具卡片标签胶囊
    "badge": (10.5, "normal"),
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
BODY_FAMILY_PREFERENCE = (
    "Sarasa UI SC",
    "Microsoft YaHei UI",
    "Microsoft YaHei",
    "Segoe UI Variable Text",
    "Segoe UI",
)
MONO_FAMILY = "Cascadia Mono"
FONT_FAMILIES = {"mono": MONO_FAMILY}
_LOADED_FONT_PATHS: set[Path] = set()
_LOADED_FONT_FAMILIES: set[str] = set()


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


def load_embedded_fonts(font_paths: Sequence[Path]) -> tuple[str, ...]:
    """把随程序分发的字体注册进 Qt 字体库；同一路径只注册一次，无效文件静默跳过。"""
    if QGuiApplication.instance() is None:
        return ()
    registered: list[str] = []
    for raw_path in font_paths:
        path = Path(raw_path).resolve()
        if path in _LOADED_FONT_PATHS or not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id >= 0:
            _LOADED_FONT_PATHS.add(path)
            families = tuple(QFontDatabase.applicationFontFamilies(font_id))
            _LOADED_FONT_FAMILIES.update(families)
            registered.extend(families)
    return tuple(dict.fromkeys(registered))


def body_family() -> str | None:
    """当前系统或已加载字体库中可用的正文字体。"""
    if QGuiApplication.instance() is None:
        return None
    # 已注册的内嵌字体优先，直接命中首选字体，不必枚举系统全部字体。
    for name in BODY_FAMILY_PREFERENCE:
        if name in _LOADED_FONT_FAMILIES:
            return name
    available = set(QFontDatabase.families())
    for name in BODY_FAMILY_PREFERENCE:
        if name in available:
            return name
    return None


def font(role: str) -> QFont:
    points, weight = FONT_PT[role]
    result = QFont()
    result.setPointSizeF(float(points))
    result.setWeight(WEIGHTS[weight])
    if role in FONT_FAMILIES:
        result.setFamily(FONT_FAMILIES[role])
    else:
        family = body_family()
        if family is not None:
            result.setFamily(family)
    return result


def stylesheet(p: Palette) -> str:
    """整套样式表。圆角统一由 Qt 抗锯齿绘制。"""
    # Qt 在 Windows 上解析多字体回退列表会明显拖慢首次布局，这里只指定首选字体。
    body_family_name = body_family() or _default_family()
    body_css = f'"{body_family_name}"'
    # 等宽字体固定使用内嵌的 Cascadia Mono，不声明系统回退列表。
    mono_css = f'"{MONO_FAMILY}"'
    mono_pt = f"{LABEL_FONT_PT['mono'][0]:g}"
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
    title_pt, title_weight = LABEL_FONT_PT["card_title"]
    title_weight_css = QSS_WEIGHTS[title_weight]
    badge_pt = f"{LABEL_FONT_PT['model_badge'][0]:g}"
    reset_pt = f"{LABEL_FONT_PT['model_reset'][0]:g}"
    return f"""
QWidget {{
    background: {p.window};
    color: {p.text};
    font-family: {body_css};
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
/* 忙碌中的主按钮虽然禁用，背景保持平时的强调色 */
QPushButton#primary[busy="true"]:disabled {{ background: {p.accent}; }}
QPushButton#icon {{ padding: 0; }}
QPushButton#waveIconButton {{ padding: 0; }}

/* 顶部双模式切换栏与配套工具页 */
QFrame#modeSwitcher {{
    background: {p.rail};
    border: 1px solid {p.border};
    border-radius: 8px;
}}
QPushButton#modeTab {{
    background: transparent;
    color: {p.secondary};
    border: none;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: normal;
}}
QPushButton#modeTab:hover {{
    color: {p.text};
}}
QPushButton#modeTab:pressed {{
    background: {p.panel};
    color: {p.text};
}}
QPushButton#modeTab:checked {{
    background: {p.panel};
    color: {p.text};
    font-weight: bold;
}}
QPushButton#modeTab:disabled {{
    color: {p.disabled};
}}
QLabel#toolBadgeAccent {{
    background: {p.accent_soft};
    color: {p.accent};
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 2px 8px;
}}
QLabel#toolBadgeNeutral {{
    background: {p.window};
    color: {p.secondary};
    border: 1px solid {p.border};
    border-radius: 9px;
    padding: 2px 8px;
}}

/* 帮助窗口与许可弹窗 */
QFrame#helpRail {{
    background: {p.rail};
    border-right: 1px solid {p.border};
}}
QFrame#helpDivider {{
    background: transparent;
    border-top: 1px solid {p.separator};
}}
QFrame#helpCard {{
    background: {p.panel};
    border: 1px solid {p.border};
    border-radius: 8px;
}}
QFrame#helpWarn {{
    background: {p.warn_bg};
    border: 1px solid {p.warn_border};
    border-radius: 8px;
}}
QLabel#helpCode {{
    background: {p.code_bg};
    border: 1px solid {p.border};
    border-radius: 6px;
    font-family: {mono_css};
    font-size: {mono_pt}pt;
}}
QLabel#stepBadge {{
    background: {p.accent};
    color: {p.accent_text};
    border: none;
    border-radius: 12px;
    min-width: 24px;
    max-width: 24px;
    min-height: 24px;
    max-height: 24px;
}}
QLabel#badgeNone {{
    background: transparent;
    color: {p.hint};
    border: 1px dashed {p.border};
    border-radius: 5px;
    padding: 3px 8px;
}}
QPushButton#helpNav {{
    background: transparent;
    color: {p.text};
    border: none;
    border-left: 3px solid transparent;
    border-radius: 0;
    padding: 8px 12px;
    text-align: left;
}}
QPushButton#helpNav:hover {{ background: {p.accent_soft}; }}
QPushButton#helpNav:checked {{
    background: {p.panel};
    border-left: 3px solid {p.accent};
}}
QPushButton#filterPill {{
    background: transparent;
    color: {p.text};
    border: 1px solid {p.button_border};
    border-radius: 12px;
    padding: 4px 12px;
}}
QPushButton#filterPill:hover {{
    background: {p.accent_soft};
    border-color: {p.accent};
}}
QPushButton#filterPill:checked {{
    background: {p.accent};
    color: {p.accent_text};
    border-color: {p.accent};
}}
QPushButton#licenseBtn {{
    background: transparent;
    color: {p.link};
    border: 1px solid {p.button_border};
    border-radius: 6px;
    padding: 4px 10px;
}}
QPushButton#licenseBtn:hover {{ background: {p.accent_soft}; }}
QPushButton#licenseBtn:checked {{
    background: {p.accent};
    color: {p.accent_text};
    border-color: {p.accent};
}}
QPushButton#linkBtn {{
    background: transparent;
    color: {p.link};
    border: none;
    border-radius: 0;
    padding: 0;
    text-align: left;
}}
QPushButton#linkBtn:hover {{ text-decoration: underline; }}
QLineEdit#helpSearch {{
    background: {p.panel};
    border: 1px solid {p.button_border};
    border-radius: 6px;
    padding: 4px 8px;
}}
QLineEdit#helpSearch:focus {{ border-color: {p.accent}; }}
QPushButton#searchNav {{
    padding: 4px 10px;
    border-radius: 6px;
}}
QPlainTextEdit#licenseText {{
    background: {p.panel};
    border: 1px solid {p.border};
    border-radius: 6px;
    font-family: {mono_css};
    font-size: {mono_pt}pt;
}}
QScrollArea#helpScroll, QScrollArea#toolsScroll {{
    background: transparent;
    border: none;
}}
QScrollArea#toolsScroll > QWidget > QWidget {{
    background: transparent;
}}

/* 快门声剪辑窗口 */
QDoubleSpinBox#soundTime, QLineEdit#soundName {{
    background: {p.panel};
    color: {p.text};
    border: 1px solid {p.button_border};
    border-radius: 6px;
    padding: 4px 8px;
    selection-background-color: {p.accent};
    selection-color: {p.accent_text};
}}
QDoubleSpinBox#soundTime:focus, QLineEdit#soundName:focus {{
    border-color: {p.accent};
}}
QDoubleSpinBox#soundTime:disabled, QLineEdit#soundName:disabled {{
    color: {p.disabled};
    border-color: {p.border};
    background: {p.drop};
}}

QProgressBar {{
    background: {p.track};
    border: none;
    border-radius: 3px;
    min-height: 6px;
    max-height: 6px;
}}
QProgressBar::chunk {{ background: {p.accent}; border-radius: 3px; }}
QDialog {{ background: {p.window}; }}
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

/* 自定义对焦优化模型卡片 */
QPushButton#modelToggle {{ border: none; background: transparent; padding: 0; text-align: left; font-size: {title_pt:g}pt; font-weight: {title_weight_css}; }}
QLabel#modelStateBadge {{ border-radius: 10px; padding: 0 8px; font-size: {badge_pt}pt; }}
QLabel#modelStateBadge[state="default"] {{ background-color: {p.rail}; color: {p.secondary}; border: 1px solid {p.border}; }}
QLabel#modelStateBadge[state="custom"] {{ background-color: {p.accent_soft}; color: {p.accent}; border: 1px solid transparent; }}
QPushButton#modelReset {{ padding: 0 10px; font-size: {reset_pt}pt; border-radius: 5px; }}
QFrame#modelGroup {{ background: {p.window}; border: none; border-radius: 6px; }}
QFrame#modelDivider {{ background: {p.border}; border: none; }}
QScrollArea#modelInfoScroll {{ background: transparent; border: none; }}
QScrollArea#modelInfoScroll > QWidget {{ background: transparent; }}
QScrollArea#modelInfoScroll > QWidget > QWidget {{ background: transparent; }}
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