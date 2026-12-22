"""界面控件：步骤条、状态点、页面栈、拖放区、卡片、进度条、模式切换栏与配套工具列表。

样式表管不到的图形（圆、对勾、分隔线）在这里用 QPainter 画，全部开抗锯齿。
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QScreen,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QProgressBar,
    QProxyStyle,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from z8aio.catalog import CATEGORIES, DEFAULT_SELECTION

from .companion_tools import CompanionToolSpec
from .controller import ZF_GRAIN_CHECK_LABEL
from .model_catalog import VARIANT_ORDER, ordered_variants
from .theme import LIGHT, Palette, font

# 「写入 ZF_GRAIN.BIN」复选框的悬停说明（设计 D14）。
ZF_GRAIN_CHECK_TOOLTIP = (
    "勾选时把胶片颗粒数据文件 ZF_GRAIN.BIN 放进 FWEXT。"
    "不勾选时 FWEXT 里不放这个文件，固件使用自带的默认颗粒数据。"
)


class Dot(QWidget):
    """状态点。背景色由使用方给，圆用抗锯齿画。"""

    SIZE = 15

    def __init__(
        self,
        background: str = LIGHT.window,
        color: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._background = background
        self._color = color
        self.setFixedSize(self.SIZE, self.SIZE)

    def set_color(self, color: str | None) -> None:
        self._color = color
        self.update()

    def set_background(self, background: str) -> None:
        self._background = background
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(self._background))
        if self._color:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(self._color))
            painter.drawEllipse(QRectF(1.5, 1.5, self.SIZE - 3, self.SIZE - 3))


class StepIndicator(QWidget):
    """两步的步骤条：编号圆点、步骤名、中间一条分隔线。"""

    RADIUS = 14
    HEIGHT = 42
    GAP = 9
    LINE_GAP = 15

    def __init__(
        self,
        titles: tuple[str, str],
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._titles = tuple(titles)
        self._palette = palette
        self._current = 1
        self._first_done = False
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @property
    def titles(self) -> tuple[str, str]:
        return self._titles

    @property
    def current(self) -> int:
        return self._current

    @property
    def first_done(self) -> bool:
        return self._first_done

    def sizeHint(self) -> QSize:
        return QSize(300, self.HEIGHT)

    def set_state(self, current: int, first_done: bool) -> None:
        self._current = current
        self._first_done = first_done
        self.update()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    @staticmethod
    def _circle(painter: QPainter, x: float, y: float, radius: float, color: str) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QPointF(x, y), radius, radius)

    @staticmethod
    def _check(painter: QPainter, x: float, y: float, color: str) -> None:
        pen = QPen(QColor(color), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(x - 6.5, y + 0.8))
        path.lineTo(x - 1.8, y + 5.4)
        path.lineTo(x + 7, y - 5)
        painter.drawPath(path)

    def paintEvent(self, _event) -> None:
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(palette.window))
        radius, y = self.RADIUS, self.HEIGHT / 2
        first, second = self._titles

        if self._first_done:
            first_circle = (palette.ok, "#ffffff", "✓")
            first_text = palette.secondary
        elif self._current == 1:
            first_circle = (palette.accent, palette.accent_text, "1")
            first_text = palette.text
        else:
            first_circle = (palette.idle, palette.idle_text, "1")
            first_text = palette.idle_text

        if self._current == 2:
            second_circle = (palette.accent, palette.accent_text, "2")
            second_text = palette.text
        else:
            second_circle = (palette.idle, palette.idle_text, "2")
            second_text = palette.idle_text
        circles = [first_circle, second_circle]
        text_colors = [first_text, second_text]

        x1 = radius
        self._circle(painter, x1, y, radius, circles[0][0])
        painter.setFont(font("step_num"))
        painter.setPen(QColor(circles[0][1]))
        box = QRectF(x1 - radius, y - radius, 2 * radius, 2 * radius)
        if circles[0][2] == "✓":
            self._check(painter, x1, y, circles[0][1])
        else:
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, circles[0][2])

        step_font = font("step")
        metrics = QFontMetricsF(step_font)
        painter.setFont(step_font)
        first_x = 2 * radius + self.GAP
        painter.setPen(QColor(text_colors[0]))
        painter.drawText(
            QRectF(first_x, 0, metrics.horizontalAdvance(first), self.HEIGHT),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            first,
        )

        second_width = metrics.horizontalAdvance(second)
        x2 = max(self.width() - second_width - self.GAP - radius, first_x + 2 * radius)
        self._circle(painter, x2, y, radius, circles[1][0])
        painter.setFont(font("step_num"))
        painter.setPen(QColor(circles[1][1]))
        painter.drawText(
            QRectF(x2 - radius, y - radius, 2 * radius, 2 * radius),
            Qt.AlignmentFlag.AlignCenter,
            circles[1][2],
        )
        painter.setFont(step_font)
        painter.setPen(QColor(text_colors[1]))
        painter.drawText(
            QRectF(x2 + radius + self.GAP, 0, second_width, self.HEIGHT),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            second,
        )

        line_start = first_x + metrics.horizontalAdvance(first) + self.LINE_GAP
        line_end = x2 - radius - self.LINE_GAP
        if line_end > line_start:
            painter.setPen(QPen(QColor(palette.separator), 1))
            painter.drawLine(QPointF(line_start, y), QPointF(line_end, y))


class Pages(QStackedWidget):
    """跟着当前页定高度的页面栈。默认的 QStackedWidget 按最高的一页定高度，
    第一步下面会留出第二步的空白；切页时把非当前页的尺寸策略设为 Ignored，
    避免隐藏页的 minimumSize 在 heightForWidth 计算时撑高容器。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._original_policies: dict[int, QSizePolicy] = {}
        self._destroy_tokens: dict[int, object] = {}
        self.currentChanged.connect(self._on_page_changed)

    def _remember_policy(self, widget: QWidget) -> None:
        wid = id(widget)
        if wid in self._original_policies:
            return
        self._original_policies[wid] = QSizePolicy(widget.sizePolicy())
        token = object()
        self._destroy_tokens[wid] = token
        policies = self._original_policies
        tokens = self._destroy_tokens

        def _cleanup(_obj=None, key: int = wid, expected: object = token) -> None:
            if tokens.get(key) is expected:
                tokens.pop(key, None)
                policies.pop(key, None)

        widget.destroyed.connect(_cleanup)

    def _sync_page_policies(self) -> None:
        current = self.currentWidget()
        for index in range(self.count()):
            widget = self.widget(index)
            if widget is None:
                continue
            wid = id(widget)
            if widget is current:
                original = self._original_policies.get(wid)
                if original is not None:
                    widget.setSizePolicy(QSizePolicy(original))
            else:
                widget.setSizePolicy(
                    QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
                )
            widget.updateGeometry()
        self.updateGeometry()

    def addWidget(self, w: QWidget) -> int:
        self._remember_policy(w)
        index = super().addWidget(w)
        self._sync_page_policies()
        return index

    def insertWidget(self, index: int, w: QWidget) -> int:
        self._remember_policy(w)
        inserted = super().insertWidget(index, w)
        self._sync_page_policies()
        return inserted

    def removeWidget(self, w: QWidget) -> None:
        wid = id(w)
        original = self._original_policies.pop(wid, None)
        self._destroy_tokens.pop(wid, None)
        super().removeWidget(w)
        if original is not None:
            w.setSizePolicy(QSizePolicy(original))
            w.updateGeometry()
        self._sync_page_policies()

    def _on_page_changed(self, _index: int) -> None:
        self._sync_page_policies()

    def sizeHint(self) -> QSize:
        current = self.currentWidget()
        return current.sizeHint() if current is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        current = self.currentWidget()
        return current.minimumSizeHint() if current is not None else super().minimumSizeHint()


class DropZone(QFrame):
    """虚线圆角框。内容由使用方放进 body。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dropZone")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(24, 22, 24, 22)
        self.body.setAlignment(Qt.AlignmentFlag.AlignCenter)


class Card(QFrame):
    """结果卡片。内容由使用方放进 body。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)


class ProgressBar(QProgressBar):
    """6 像素高的细进度条，不显示文字。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(6)
        self.setTextVisible(False)
        self.setRange(0, 1000)
        self.setValue(0)

    @property
    def fraction(self) -> float:
        return self.value() / 1000

    def set_fraction(self, value: float) -> None:
        clamped = max(0.0, min(1.0, float(value)))
        self.setValue(round(clamped * 1000))



def _render_tinted_svg_icon(
    svg_path: Path | None, color: str, icon_px: int = 16
) -> QIcon | None:
    """把 SVG 按指定文字颜色填色并渲染为 1x/2x QIcon，与主窗口右上角图标一致。"""
    if svg_path is None or not svg_path.is_file():
        return None
    try:
        source = svg_path.read_text(encoding="utf-8")
        source = re.sub(r'fill="[^"]*"', f'fill="{color}"', source, count=1)
        renderer = QSvgRenderer(source.encode("utf-8"))
        if not renderer.isValid():
            return None
        icon = QIcon()
        for scale in (1, 2):
            side = icon_px * scale
            pixmap = QPixmap(side, side)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            pixmap.setDevicePixelRatio(scale)
            icon.addPixmap(pixmap)
        return icon
    except OSError:
        return None


def _repolish(widget: QWidget) -> None:
    """动态属性改了要让样式表重新套一遍。"""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def _render_chevron(
    pointing: str,
    color: str,
    px: int = 12,
    disabled_color: str | None = None,
) -> QIcon:
    """用抗锯齿画实心等腰三角形，返回 1x/2x 的折叠箭头图标。"""
    icon = QIcon()
    modes = [(color, QIcon.Mode.Normal)]
    if disabled_color is not None:
        modes.append((disabled_color, QIcon.Mode.Disabled))
    for scale in (1, 2):
        side = px * scale
        path = QPainterPath()
        if pointing == "down":
            path.moveTo(px * 0.18 * scale, px * 0.28 * scale)
            path.lineTo(px * 0.82 * scale, px * 0.28 * scale)
            path.lineTo(px * 0.50 * scale, px * 0.78 * scale)
        else:
            path.moveTo(px * 0.28 * scale, px * 0.18 * scale)
            path.lineTo(px * 0.78 * scale, px * 0.50 * scale)
            path.lineTo(px * 0.28 * scale, px * 0.82 * scale)
        path.closeSubpath()
        for draw_color, mode in modes:
            pixmap = QPixmap(side, side)
            pixmap.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pixmap)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(draw_color))
            painter.drawPath(path)
            painter.end()
            pixmap.setDevicePixelRatio(scale)
            icon.addPixmap(pixmap, mode)
    return icon


def _screen_at(global_pos: QPoint) -> QScreen | None:
    """返回全局坐标处的屏幕，测试可替换。"""
    return QGuiApplication.screenAt(global_pos)


class ModelInfoPopover(QFrame):
    """同类别全部模型的纯文字说明悬浮卡片：悬停 250 ms 或点击显示，鼠标离开问号按钮和卡片后关闭，Esc 和点击外部也关闭。"""

    HOVER_DELAY_MS = 250
    HIDE_DELAY_MS = 180
    POPOVER_WIDTH = 420
    NAME_ROW_GAP = 6
    # 与 theme.stylesheet 里 QScrollBar:vertical 的 width: 10px 一致。
    SCROLLBAR_WIDTH = 10
    SCREEN_MARGIN = 8
    MAX_HEIGHT_INSET = 32

    def __init__(
        self,
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._anchor: QWidget | None = None
        self._filter_installed = False

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._on_hide_timeout)

        self.setObjectName("benchmarkPopover")
        self.setFixedWidth(self.POPOVER_WIDTH)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(14, 12, 14, 12)
        self._layout.setSpacing(6)

        self._title_label = QLabel("")
        self._title_label.setWordWrap(True)
        self._title_label.setProperty("role", "card_title")
        self._layout.addWidget(self._title_label)

        self._scroll = QScrollArea(self)
        self._scroll.setObjectName("modelInfoScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._body_container = QWidget()
        self._body_container.setObjectName("row")
        self._body_layout = QVBoxLayout(self._body_container)
        self._body_layout.setContentsMargins(0, 4, 0, 0)
        self._body_layout.setSpacing(8)
        self._scroll.setWidget(self._body_container)
        self._layout.addWidget(self._scroll)

        self._body_text = ""
        self._name_labels: list[QLabel] = []
        self._tag_labels: list[QLabel] = []
        self._name_rows: list[tuple[QLabel, int, QLabel | None]] = []
        self.set_palette(palette)

    def title_text(self) -> str:
        return self._title_label.text()

    def body_text(self) -> str:
        return self._body_text

    def variant_names(self) -> list[str]:
        """按显示顺序返回各版本名称。"""
        return [label.text() for label in self._name_labels]

    def default_tags(self) -> tuple[QLabel, ...]:
        """按显示顺序返回正文里的「默认」标签。"""
        return tuple(self._tag_labels)

    def set_palette(self, palette: Palette) -> None:
        self.setStyleSheet(
            f"""
            QFrame#benchmarkPopover {{
                background-color: {palette.panel};
                border: 1px solid {palette.border};
                border-radius: 8px;
            }}
            QFrame#benchmarkPopover QLabel {{
                background: transparent;
                color: {palette.text};
            }}
            QFrame#benchmarkPopover QFrame#popoverDivider {{
                background-color: {palette.border};
                border: none;
            }}
            QFrame#benchmarkPopover QLabel#popoverDefaultTag {{ background-color: {palette.accent_soft}; color: {palette.accent}; border: none; border-radius: 8px; padding: 0 6px; font-size: 9.5pt; }}
            QFrame#benchmarkPopover QLabel[kind="variantName"] {{
                color: {palette.text};
                font-weight: bold;
                font-size: 10.5pt;
            }}
            QFrame#benchmarkPopover QLabel[kind="scenario"] {{
                color: {palette.secondary};
            }}
            QFrame#benchmarkPopover QLabel[kind="metrics"] {{
                color: {palette.hint};
            }}
            """
        )

    def _clear_body(self) -> None:
        while self._body_layout.count():
            item = self._body_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def show_category(
        self,
        category_info: dict,
        anchor: QWidget,
    ) -> None:
        self._hide_timer.stop()
        self._anchor = anchor

        cat_key = str(category_info.get("key", ""))
        cat_label = str(category_info.get("label", ""))
        group_title = str(category_info.get("group_title", ""))
        if cat_label:
            title = (
                f"{group_title} · {cat_label}模型说明"
                if group_title
                else f"{cat_label}模型说明"
            )
        else:
            title = "模型说明"
        self._title_label.setText(title)

        self._clear_body()
        self._name_labels = []
        self._tag_labels = []
        self._name_rows = []
        fresh: list[QWidget] = []
        variants_info = category_info.get("variants") or {}
        if cat_key in VARIANT_ORDER:
            ordered_keys = list(ordered_variants(cat_key))
        else:
            ordered_keys = list(variants_info.keys())

        default_var = category_info.get(
            "default_variant", DEFAULT_SELECTION.get(cat_key)
        )
        text_parts: list[str] = []
        shown = 0
        for var_key in ordered_keys:
            v_info = variants_info.get(var_key, {})
            if not v_info:
                continue
            if shown > 0:
                divider = QFrame(self._body_container)
                divider.setObjectName("popoverDivider")
                divider.setFrameShape(QFrame.Shape.HLine)
                divider.setFixedHeight(1)
                self._body_layout.addWidget(divider)
                fresh.append(divider)

            block = QWidget(self._body_container)
            block.setObjectName("row")
            block_layout = QVBoxLayout(block)
            block_layout.setContentsMargins(0, 0, 0, 0)
            block_layout.setSpacing(2)
            fresh.append(block)

            name = str(v_info.get("name", var_key))
            name_row = QHBoxLayout()
            name_row.setContentsMargins(0, 0, 0, 0)
            name_row.setSpacing(self.NAME_ROW_GAP)
            name_label = QLabel(name, block)
            name_label.setWordWrap(True)
            name_label.setProperty("kind", "variantName")
            name_label.ensurePolished()
            # Qt 文本布局按整像素向上取整，这里用 ceil 才能保证一行名称不换行。
            text_width = math.ceil(
                QFontMetricsF(name_label.font()).horizontalAdvance(name)
            )
            name_row.addWidget(name_label)
            self._name_labels.append(name_label)
            fresh.append(name_label)
            tag = None
            if var_key == default_var:
                tag = QLabel("默认", block)
                tag.setObjectName("popoverDefaultTag")
                tag.setSizePolicy(
                    QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
                )
                self._tag_labels.append(tag)
                name_row.addWidget(tag)
                fresh.append(tag)
            self._name_rows.append((name_label, text_width, tag))
            name_row.addStretch(1)
            block_layout.addLayout(name_row)
            text_parts.append(name)

            summary = str(v_info.get("summary", ""))
            if summary:
                summary_label = QLabel(summary, block)
                summary_label.setWordWrap(True)
                summary_label.setProperty("role", "small")
                block_layout.addWidget(summary_label)
                fresh.append(summary_label)
                text_parts.append(summary)

            scenarios = str(v_info.get("scenarios", ""))
            if scenarios:
                scen_text = f"适用场景：{scenarios}"
                scen_label = QLabel(scen_text, block)
                scen_label.setWordWrap(True)
                scen_label.setProperty("role", "small")
                scen_label.setProperty("kind", "scenario")
                block_layout.addWidget(scen_label)
                fresh.append(scen_label)
                text_parts.append(scen_text)

            metrics = v_info.get("metrics") or ()
            if metrics:
                metrics_text = "\n".join(f"• {m}" for m in metrics)
                metrics_label = QLabel(metrics_text, block)
                metrics_label.setWordWrap(True)
                metrics_label.setProperty("role", "small")
                metrics_label.setProperty("kind", "metrics")
                block_layout.addWidget(metrics_label)
                fresh.append(metrics_label)
                text_parts.append(metrics_text)

            attribution = v_info.get("attribution")
            if isinstance(attribution, dict) and attribution:
                # 社区作者版本的署名（设计 D18）：来源社区、作者、项目和发布帖地址。
                source_text = (
                    f"来源：{attribution.get('community', '')} 吧友 "
                    f"{attribution.get('author', '')}，项目 {attribution.get('project', '')}"
                    f"（{attribution.get('url', '')}）"
                )
                source_label = QLabel(source_text, block)
                source_label.setWordWrap(True)
                source_label.setProperty("role", "small")
                source_label.setProperty("kind", "attribution")
                source_label.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse
                )
                block_layout.addWidget(source_label)
                fresh.append(source_label)
                text_parts.append(source_text)

            self._body_layout.addWidget(block)
            shown += 1
        self._body_layout.addStretch(1)

        self._body_text = "\n".join(text_parts)
        for widget in fresh:
            widget.show()
        self.ensurePolished()
        margins = self._layout.contentsMargins()
        inner = (
            self.POPOVER_WIDTH
            - 2 * self.frameWidth()
            - margins.left()
            - margins.right()
        )
        self._fit_name_rows(inner)
        self._relayout_body()
        total, body_h = self._needed_height(inner)
        max_h = self._max_height(anchor)
        capped = total > max_h
        if capped:
            inner -= self.SCROLLBAR_WIDTH
            self._fit_name_rows(inner)
            self._relayout_body()
            total, body_h = self._needed_height(inner)
            total = min(total, max_h)
        body_h = max(body_h, 0)
        self._body_container.setMinimumHeight(body_h)
        self._lock_scroll_to_content(not capped, body_h)
        self._scroll.verticalScrollBar().setValue(0)
        self.setFixedHeight(total)
        self._position_near(anchor)
        self._install_app_filter()
        self.show()

    def _fit_name_rows(self, text_width: int) -> None:
        """按可用文字宽度设置名称标签的最小宽度，标签跟在一行名称后面。"""
        for name_label, label_width, tag in self._name_rows:
            available = text_width
            if tag is not None:
                tag.ensurePolished()
                available -= tag.sizeHint().width() + self.NAME_ROW_GAP
            name_label.setMinimumWidth(max(0, min(label_width, available)))

    def _relayout_body(self) -> None:
        """刷新正文里的全部布局，避免 heightForWidth 沿用换行变化前的缓存。"""
        nested = [
            layout
            for layout in self._body_container.findChildren(QLayout)
            if layout is not self._body_layout
        ]
        layouts = sorted(nested, key=self._layout_depth, reverse=True)
        layouts.append(self._body_layout)
        for layout in layouts:
            layout.invalidate()
        for layout in layouts:
            layout.setGeometry(layout.geometry())

    @staticmethod
    def _layout_depth(layout: QLayout) -> int:
        """返回布局嵌套在父布局中的层数，供子布局先于父布局刷新。"""
        depth = 0
        parent = layout.parent()
        while isinstance(parent, QLayout):
            depth += 1
            parent = parent.parent()
        return depth

    def _lock_scroll_to_content(self, locked: bool, body_h: int) -> None:
        """内容未限高时关闭滚动条并固定滚动区高度，限高时恢复按需滚动。"""
        if locked:
            self._scroll.setMinimumHeight(body_h)
            self._scroll.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
        else:
            self._scroll.setMinimumHeight(0)
            self._scroll.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAsNeeded
            )

    def _needed_height(self, text_width: int) -> tuple[int, int]:
        """按给定文字宽度返回卡片总高度和正文高度。"""
        margins = self._layout.contentsMargins()
        chrome = (
            margins.top()
            + margins.bottom()
            + self._layout.spacing()
            + 2 * self.frameWidth()
        )
        title_h = self._title_label.heightForWidth(text_width)
        body_h = self._body_layout.totalHeightForWidth(text_width)
        return (chrome + title_h + body_h, body_h)

    def _screen(self, global_pos: QPoint) -> QScreen | None:
        """取坐标处的屏幕，找不到时回退到主屏幕。"""
        return _screen_at(global_pos) or QGuiApplication.primaryScreen()

    def _max_height(self, anchor: QWidget) -> int:
        """卡片在该屏幕上的最大高度。"""
        screen = self._screen(anchor.mapToGlobal(QPoint(anchor.width(), 0)))
        if screen is None:
            return 10**6
        return screen.availableGeometry().height() - self.MAX_HEIGHT_INSET

    def _position_near(self, anchor: QWidget) -> None:
        top_right = anchor.mapToGlobal(QPoint(anchor.width() + 8, 0))
        x = top_right.x()
        y = top_right.y()
        screen = self._screen(top_right)
        if screen is not None:
            avail = screen.availableGeometry()
            w = self.width()
            h = self.height()
            margin = self.SCREEN_MARGIN
            if x + w > avail.right() - margin:
                left_side = anchor.mapToGlobal(QPoint(-w - 8, 0)).x()
                x = max(avail.left() + margin, left_side)
            x = max(avail.left() + margin, min(x, avail.right() - w - margin))
            if y + h > avail.bottom() - margin:
                y = avail.bottom() - h - margin
            y = max(avail.top() + margin, y)
        self.move(x, y)

    def schedule_hide(self) -> None:
        self._hide_timer.start(self.HIDE_DELAY_MS)

    def cancel_hide(self) -> None:
        self._hide_timer.stop()

    def dismiss(self) -> None:
        self._hide_timer.stop()
        if self.isActiveWindow() and self._anchor is not None:
            self._anchor.window().activateWindow()
            self._anchor.setFocus()
        self._remove_app_filter()
        self.hide()

    def _on_hide_timeout(self) -> None:
        if not self.underMouse():
            self.dismiss()

    def _install_app_filter(self) -> None:
        app = QApplication.instance()
        if app is not None and not self._filter_installed:
            app.installEventFilter(self)
            self._filter_installed = True

    def _remove_app_filter(self) -> None:
        app = QApplication.instance()
        if app is not None and self._filter_installed:
            app.removeEventFilter(self)
            self._filter_installed = False

    def eventFilter(self, watched, event) -> bool:
        if self.isVisible():
            if (
                event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape
            ):
                self.dismiss()
                return False
            if (
                event.type() == QEvent.Type.MouseButtonPress
                and hasattr(event, "globalPosition")
            ):
                pos = event.globalPosition().toPoint()
                in_popover = self.geometry().contains(pos)
                in_anchor = (
                    self._anchor is not None
                    and self._anchor.isVisible()
                    and self._anchor.rect().contains(
                        self._anchor.mapFromGlobal(pos)
                    )
                )
                if not in_popover and not in_anchor:
                    self.dismiss()
        return super().eventFilter(watched, event)

    def enterEvent(self, event) -> None:
        self._hide_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.schedule_hide()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            event.accept()
            return
        bar = self._scroll.verticalScrollBar()
        if bar.maximum() > bar.minimum():
            key = event.key()
            if key == Qt.Key.Key_Up:
                bar.setValue(bar.value() - bar.singleStep())
            elif key == Qt.Key.Key_Down:
                bar.setValue(bar.value() + bar.singleStep())
            elif key == Qt.Key.Key_PageUp:
                bar.setValue(bar.value() - bar.pageStep())
            elif key == Qt.Key.Key_PageDown:
                bar.setValue(bar.value() + bar.pageStep())
            elif key == Qt.Key.Key_Home:
                bar.setValue(bar.minimum())
            elif key == Qt.Key.Key_End:
                bar.setValue(bar.maximum())
            else:
                super().keyPressEvent(event)
                return
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self._remove_app_filter()
        super().closeEvent(event)


class _PaddedComboStyle(QProxyStyle):
    """保留系统原生下拉框与箭头绘制，按当前字体度量给文字区补自适应左侧内边距。"""

    def subControlRect(self, cc, opt, sc, widget=None):
        rect = super().subControlRect(cc, opt, sc, widget)
        if (
            cc == QStyle.ComplexControl.CC_ComboBox
            and sc == QStyle.SubControl.SC_ComboBoxEditField
        ):
            pad = (
                max(2, widget.fontMetrics().horizontalAdvance(" "))
                if widget is not None
                else 4
            )
            return rect.adjusted(pad, 0, 0, 0)
        return rect


class _ModelHelpButton(QPushButton):
    """模型行尾的 ? 按钮：与右上角帮助按钮同款 icon 样式，支持悬停与点击显示。"""

    hovered_in = Signal(str, object)
    hovered_out = Signal()
    help_clicked = Signal(str, object)

    def __init__(self, category_key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._category_key = category_key
        self.setObjectName("icon")
        self.setFixedSize(30, 30)
        self.setIconSize(QSize(16, 16))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("查看该类别全部模型的说明")
        self.clicked.connect(lambda: self.help_clicked.emit(self._category_key, self))

    def enterEvent(self, event) -> None:
        self.hovered_in.emit(self._category_key, self)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hovered_out.emit()
        super().leaveEvent(event)


MODEL_CARD_TITLE = "自定义对焦优化模型"


class ModelSelectorCard(Card):
    """第一步卡片下方的独立可折叠「自定义对焦优化模型」卡片（方案 B）。"""

    selection_changed = Signal(dict)
    toggled = Signal(bool)
    HEADER_HEIGHT = 38
    ROW_GAP = 8
    PANEL_GAP = 12

    def __init__(
        self,
        model_info: dict,
        palette: Palette = LIGHT,
        help_svg_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._model_info = model_info
        self._help_svg_path = help_svg_path
        self._palette = palette
        self._expanded = False
        self._combos: dict[str, QComboBox] = {}
        self._help_buttons: dict[str, _ModelHelpButton] = {}
        self._row_labels: dict[str, QLabel] = {}
        self._panels: list[QFrame] = []
        self._grain_box = QCheckBox(ZF_GRAIN_CHECK_LABEL)
        self._collapsed_icon = QIcon()
        self._expanded_icon = QIcon()
        self._hover_target: tuple[str, QWidget] | None = None

        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.timeout.connect(self._on_hover_timeout)

        self.popover = ModelInfoPopover(palette=palette, parent=self)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.body.setContentsMargins(14, 0, 14, 0)
        self.body.setSpacing(0)

        self.header = QWidget()
        self.header.setObjectName("row")
        self.header.setFixedHeight(self.HEADER_HEIGHT)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        self._toggle_button = QPushButton(MODEL_CARD_TITLE)
        self._toggle_button.setObjectName("modelToggle")
        self._toggle_button.setFlat(True)
        self._toggle_button.setFixedHeight(self.HEADER_HEIGHT)
        self._toggle_button.setIconSize(QSize(12, 12))
        self._toggle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_button.clicked.connect(
            lambda: self.set_expanded(not self._expanded)
        )
        header_layout.addWidget(self._toggle_button)

        self.badge_label = QLabel("默认")
        self.badge_label.setObjectName("modelStateBadge")
        self.badge_label.setFixedHeight(22)
        self.badge_label.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        widest_badge = 0
        for text, state in (("默认", "default"), ("自定义", "custom")):
            self.badge_label.setText(text)
            self.badge_label.setProperty("state", state)
            _repolish(self.badge_label)
            widest_badge = max(widest_badge, self.badge_label.sizeHint().width())
        self.badge_label.setText("默认")
        self.badge_label.setProperty("state", "default")
        _repolish(self.badge_label)
        # 按较长的文字固定宽度，切换状态时标题行里的元素不位移。
        self.badge_label.setFixedWidth(widest_badge)
        self.badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(self.badge_label)

        header_layout.addStretch(1)

        # ZF_GRAIN.BIN 默认写进 FWEXT（设计 D14），这个复选框可以不放。
        # 放在标题行里，卡片收起时也看得见。
        self._grain_box.setObjectName("zfGrainCheck")
        self._grain_box.setChecked(True)
        self._grain_box.setToolTip(ZF_GRAIN_CHECK_TOOLTIP)
        self._grain_box.toggled.connect(self._on_grain_toggled)
        header_layout.addWidget(self._grain_box)

        self.reset_button = QPushButton("恢复默认")
        self.reset_button.setObjectName("modelReset")
        self.reset_button.setFixedHeight(26)
        self.reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_button.clicked.connect(self.reset_defaults)
        header_layout.addWidget(self.reset_button)

        self.body.addWidget(self.header)

        self._divider = QFrame()
        self._divider.setObjectName("modelDivider")
        self._divider.setFrameShape(QFrame.Shape.HLine)
        self._divider.setFixedHeight(1)
        self._divider.hide()

        self._content = QWidget()
        self._content.setObjectName("row")
        content_layout = QVBoxLayout(self._content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self._divider)

        panels = QWidget()
        panels.setObjectName("row")
        panels_layout = QVBoxLayout(panels)
        panels_layout.setContentsMargins(0, 12, 0, 12)
        panels_layout.setSpacing(self.PANEL_GAP)

        categories_info = model_info.get("categories", {})
        groups = model_info.get("groups")
        if not isinstance(groups, list) or not groups:
            groups = [
                {
                    "title": "",
                    "description": "",
                    "categories": sorted(CATEGORIES),
                }
            ]
        for group in groups:
            if not isinstance(group, dict):
                continue
            title = str(group.get("title", ""))
            description = str(group.get("description", ""))
            panel = QFrame()
            panel.setObjectName("modelGroup")
            panel_layout = QVBoxLayout(panel)
            panel_layout.setContentsMargins(14, 10, 14, 12)
            panel_layout.setSpacing(8)
            if title:
                head = QWidget()
                head.setObjectName("row")
                head_layout = QHBoxLayout(head)
                head_layout.setContentsMargins(0, 0, 0, 0)
                head_layout.setSpacing(10)
                title_label = QLabel(title)
                title_label.setProperty("role", "model_group_title")
                head_layout.addWidget(
                    title_label, 0, Qt.AlignmentFlag.AlignVCenter
                )
                if description:
                    desc_label = QLabel(description)
                    desc_label.setProperty("role", "model_group_desc")
                    desc_label.setProperty("tone", "hint")
                    head_layout.addWidget(
                        desc_label, 0, Qt.AlignmentFlag.AlignVCenter
                    )
                head_layout.addStretch(1)
                panel_layout.addWidget(head)
            for key in group.get("categories", []):
                if key not in CATEGORIES:
                    continue
                cat = CATEGORIES[key]
                cat_info = categories_info.get(key, {})
                variants_info = cat_info.get("variants", {})

                row = QWidget()
                row.setObjectName("row")
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(0, 0, 0, 0)
                row_layout.setSpacing(self.ROW_GAP)

                label = QLabel(cat_info.get("label") or cat.label)
                label.setProperty("role", "card_body")
                label.setAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                )
                label.setSizePolicy(
                    QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
                )
                row_layout.addWidget(label)
                self._row_labels[key] = label

                combo = QComboBox()
                combo_style = _PaddedComboStyle()
                combo_style.setParent(combo)
                combo.setStyle(combo_style)
                combo.setSizePolicy(
                    QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
                )
                combo.setFixedHeight(32)
                default_index = 0
                for idx, var_key in enumerate(ordered_variants(key)):
                    v_info = variants_info.get(var_key, {})
                    display = v_info.get("name") or cat.variants[var_key].label
                    combo.addItem(display, var_key)
                    if var_key == DEFAULT_SELECTION[key]:
                        default_index = idx
                combo.setCurrentIndex(default_index)
                combo.currentIndexChanged.connect(
                    lambda _idx, k=key: self._on_combo_changed(k)
                )
                self._combos[key] = combo
                row_layout.addWidget(combo, 1)

                help_btn = _ModelHelpButton(key)
                help_btn.hovered_in.connect(self._on_help_hover_in)
                help_btn.hovered_out.connect(self._on_help_hover_out)
                help_btn.help_clicked.connect(self._on_help_clicked)
                self._help_buttons[key] = help_btn
                row_layout.addWidget(help_btn)
                panel_layout.addWidget(row)
            if panel_layout.count():
                panels_layout.addWidget(panel)
                self._panels.append(panel)

        if self._row_labels:
            for label in self._row_labels.values():
                label.ensurePolished()
            widest_label = max(
                label.sizeHint().width() for label in self._row_labels.values()
            )
            for label in self._row_labels.values():
                label.setFixedWidth(widest_label)

        content_layout.addWidget(panels)

        self._content.hide()
        self.body.addWidget(self._content)
        self.set_palette(palette)
        self._update_custom_badge()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self._toggle_button.setIcon(
            self._expanded_icon if self._expanded else self._collapsed_icon
        )
        self._divider.setVisible(self._expanded)
        self._content.setVisible(self._expanded)
        if not self._expanded:
            self._hover_timer.stop()
            self.popover.dismiss()
        self.updateGeometry()
        self.toggled.emit(self._expanded)

    def selection(self) -> dict[str, str]:
        return {
            key: str(combo.currentData())
            for key, combo in self._combos.items()
        }

    def zf_grain(self) -> bool:
        """「写入 ZF_GRAIN.BIN」复选框的状态：默认勾选。"""
        return self._grain_box.isChecked()

    def set_zf_grain(self, checked: bool) -> None:
        """设置复选框；状态变了就和其他改动一样更新角标并发出 selection_changed。"""
        self._grain_box.setChecked(bool(checked))

    def is_customized(self) -> bool:
        return self.selection() != dict(DEFAULT_SELECTION) or not self.zf_grain()

    def set_variant(self, category_key: str, variant_key: str) -> None:
        combo = self._combos[category_key]
        index = combo.findData(variant_key)
        if index < 0:
            raise ValueError(
                f"unknown variant {variant_key!r} for category {category_key!r}"
            )
        combo.setCurrentIndex(index)

    def reset_defaults(self) -> None:
        self.popover.dismiss()
        for key, default_var in DEFAULT_SELECTION.items():
            combo = self._combos[key]
            idx = combo.findData(default_var)
            if idx >= 0 and combo.currentIndex() != idx:
                combo.blockSignals(True)
                combo.setCurrentIndex(idx)
                combo.blockSignals(False)
        # 复选框回到默认的勾选状态；角标和信号在下面统一处理，这里不重复发。
        self._grain_box.blockSignals(True)
        self._grain_box.setChecked(True)
        self._grain_box.blockSignals(False)
        self._update_custom_badge()
        self.selection_changed.emit(self.selection())

    def help_button(self, category_key: str) -> QPushButton:
        return self._help_buttons[category_key]

    def set_controls_enabled(self, enabled: bool) -> None:
        self._toggle_button.setEnabled(enabled)
        self.reset_button.setEnabled(enabled)
        self._grain_box.setEnabled(enabled)
        for combo in self._combos.values():
            combo.setEnabled(enabled)
        for btn in self._help_buttons.values():
            btn.setEnabled(enabled)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._collapsed_icon = _render_chevron(
            "right", palette.text, disabled_color=palette.disabled
        )
        self._expanded_icon = _render_chevron(
            "down", palette.text, disabled_color=palette.disabled
        )
        self._toggle_button.setIcon(
            self._expanded_icon if self._expanded else self._collapsed_icon
        )

        icon = _render_tinted_svg_icon(self._help_svg_path, palette.text, icon_px=16)
        for btn in self._help_buttons.values():
            btn.setIcon(icon or QIcon())
            btn.setText("" if icon is not None else "?")
        self.popover.set_palette(palette)

    def _category_info(self, category_key: str) -> dict:
        group_title = ""
        groups = self._model_info.get("groups")
        if isinstance(groups, list):
            for group in groups:
                if not isinstance(group, dict):
                    continue
                if category_key in group.get("categories", []):
                    group_title = str(group.get("title", ""))
                    break
        cat_info = self._model_info.get("categories", {}).get(category_key, {})
        if not cat_info and category_key in CATEGORIES:
            return {
                "key": category_key,
                "label": CATEGORIES[category_key].label,
                "variants": {},
                "group_title": group_title,
            }
        return {**cat_info, "group_title": group_title}

    def _update_custom_badge(self) -> None:
        customized = self.is_customized()
        self.badge_label.setText("自定义" if customized else "默认")
        self.badge_label.setProperty(
            "state", "custom" if customized else "default"
        )
        _repolish(self.badge_label)
        self.reset_button.setVisible(customized)

    def _on_combo_changed(self, _category_key: str) -> None:
        self._update_custom_badge()
        self.selection_changed.emit(self.selection())

    def _on_grain_toggled(self, _checked: bool) -> None:
        """取消勾选也算自定义：角标和「恢复默认」按钮跟着变。"""
        self._update_custom_badge()
        self.selection_changed.emit(self.selection())

    def _on_help_hover_in(self, category_key: str, anchor: QWidget) -> None:
        self.popover.cancel_hide()
        self._hover_target = (category_key, anchor)
        self._hover_timer.start(ModelInfoPopover.HOVER_DELAY_MS)

    def _on_help_hover_out(self) -> None:
        self._hover_timer.stop()
        self._hover_target = None
        self.popover.schedule_hide()

    def _on_hover_timeout(self) -> None:
        if self._hover_target is None:
            return
        category_key, anchor = self._hover_target
        if self.popover.isVisible() and self.popover._anchor is anchor:
            return
        self.popover.show_category(self._category_info(category_key), anchor)

    def _on_help_clicked(self, category_key: str, anchor: QWidget) -> None:
        self.popover.cancel_hide()
        self._hover_timer.stop()
        if self.popover.isVisible() and self.popover._anchor is anchor:
            self.popover._position_near(anchor)
            self.popover.raise_()
            self.popover.activateWindow()
            self.popover.setFocus()
            return
        self.popover.show_category(self._category_info(category_key), anchor)
        self.popover.raise_()
        self.popover.activateWindow()
        self.popover.setFocus()


# 工具按钮忙碌时不显示文字，这句话只留给读屏软件和悬停提示。
TOOL_BUSY_LABEL = "正在准备…"


class ModeSwitcher(QFrame):
    """主窗口顶部的双模式分段切换栏。"""

    mode_changed = Signal(str)

    def __init__(
        self,
        modes: Sequence[tuple[str, str, int | None]],
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if not modes:
            raise ValueError("modes must not be empty")
        self._palette = palette
        self._labels: dict[str, str] = {}
        self._buttons: dict[str, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        self.setObjectName("modeSwitcher")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        first_key: str | None = None
        for key, label, count in modes:
            if key in self._buttons:
                raise ValueError(f"duplicate mode key: {key!r}")
            if first_key is None:
                first_key = key
            self._labels[key] = label
            button = QPushButton(self._format_label(label, count), self)
            button.setObjectName("modeTab")
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
            )
            button.clicked.connect(lambda _checked=False, k=key: self.set_mode(k))
            self._group.addButton(button)
            self._buttons[key] = button
            layout.addWidget(button, 1)

        assert first_key is not None
        self._current = first_key
        self._buttons[first_key].setChecked(True)

    @staticmethod
    def _format_label(label: str, count: int | None) -> str:
        if count is None:
            return label
        return f"{label} · {count}"

    @property
    def current_mode(self) -> str:
        return self._current

    def set_mode(self, key: str) -> None:
        if key not in self._buttons:
            raise KeyError(key)
        self._buttons[key].setChecked(True)
        if key == self._current:
            return
        self._current = key
        self.mode_changed.emit(key)

    def set_badge(self, key: str, count: int | None) -> None:
        if key not in self._buttons:
            raise KeyError(key)
        self._buttons[key].setText(self._format_label(self._labels[key], count))

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def button_for(self, key: str) -> QPushButton:
        return self._buttons[key]


class CompanionToolsView(QWidget):
    """「配套工具」页：按工具注册表渲染卡片列表。"""

    tool_requested = Signal(str)

    # 忙碌图标：一圈圆弧转一圈 12 帧，每帧 80 毫秒。
    # 转圈动画的节奏：每秒至少 20 帧、每帧至多 15 度，并用精确定时器。
    # 2026-12-15 人工核验反馈 12 帧 80 毫秒（12.5 帧每秒加 30 度跳变）在
    # Windows 粗定时器下看起来卡顿，最短忙碌时间里只能看到三四帧。
    BUSY_FRAME_COUNT = 24
    BUSY_FRAME_MS = 40
    BUSY_ARC_DEGREES = 110

    def __init__(
        self,
        specs: Sequence[CompanionToolSpec],
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("row")
        self._palette = palette
        self._specs: dict[str, CompanionToolSpec] = {}
        self._cards: dict[str, Card] = {}
        self._buttons: dict[str, QPushButton] = {}
        self._busy: dict[str, bool] = {}
        self._busy_sizes: dict[str, QSize] = {}
        self._frame_index = 0
        self._frame_cache: dict[tuple[str, int], tuple[QIcon, ...]] = {}
        self._spin_timer = QTimer(self)
        self._spin_timer.setInterval(self.BUSY_FRAME_MS)
        # 粗定时器在 Windows 上按约 15.6 毫秒的节拍取整，动画会忽快忽慢。
        self._spin_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._spin_timer.timeout.connect(self._advance_busy_frame)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        order: list[str] = []
        for spec in specs:
            if spec.key in self._specs:
                raise ValueError(f"duplicate tool key: {spec.key!r}")
            card, button = self._build_card(spec)
            self._specs[spec.key] = spec
            self._cards[spec.key] = card
            self._buttons[spec.key] = button
            self._busy[spec.key] = False
            order.append(spec.key)
            root.addWidget(card)
        self._order = tuple(order)

    def _build_card(self, spec: CompanionToolSpec) -> tuple[Card, QPushButton]:
        card = Card(self)
        card.body.setSpacing(8)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(12)

        header_col = QVBoxLayout()
        header_col.setContentsMargins(0, 0, 0, 0)
        header_col.setSpacing(6)

        title = QLabel(spec.title, card)
        title.setProperty("role", "card_title")
        title.setWordWrap(True)
        header_col.addWidget(title)

        if spec.badges:
            badges_row = QHBoxLayout()
            badges_row.setContentsMargins(0, 0, 0, 0)
            badges_row.setSpacing(6)
            for badge_text, style_kind in spec.badges:
                badge = QLabel(badge_text, card)
                badge.setProperty("role", "badge")
                badge.setObjectName(
                    "toolBadgeAccent" if style_kind == "accent" else "toolBadgeNeutral"
                )
                badge.setSizePolicy(
                    QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
                )
                badges_row.addWidget(badge)
            badges_row.addStretch(1)
            header_col.addLayout(badges_row)

        top_row.addLayout(header_col, 1)

        button = QPushButton(spec.action_label, card)
        button.setObjectName("primary")
        button.setProperty("busy", False)
        button.setAutoDefault(False)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        button.clicked.connect(
            lambda _checked=False, k=spec.key: self._on_tool_clicked(k)
        )
        top_row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)

        card.body.addLayout(top_row)

        if spec.description:
            desc = QLabel(spec.description, card)
            desc.setProperty("role", "card_body")
            desc.setWordWrap(True)
            card.body.addWidget(desc)

        if spec.note:
            note = QLabel(spec.note, card)
            note.setProperty("role", "small")
            note.setProperty("tone", "hint")
            note.setWordWrap(True)
            card.body.addWidget(note)

        return card, button

    def _on_tool_clicked(self, key: str) -> None:
        if self._busy[key]:
            return
        self.tool_requested.emit(key)

    def add_section_title(self, title: str, before_key: str) -> None:
        """在 before_key 这张卡片前面插入一个分组标题（例如「使用手册」）。

        标题只是一行文字，不占卡片的位置，card_keys() 不变。
        """
        card = self._cards[before_key]
        label = QLabel(title, self)
        label.setProperty("role", "model_group_title")
        self.layout().insertWidget(self.layout().indexOf(card), label)

    def card_keys(self) -> tuple[str, ...]:
        return self._order

    def button_for(self, key: str) -> QPushButton:
        return self._buttons[key]

    def set_tool_busy(self, key: str, busy: bool) -> None:
        """进入忙碌：清掉文字，改转圆弧图标，按钮禁用但大小不变。退出忙碌恢复原样。

        重复设置同一个状态不起作用，这样平时的大小只在文字还在的时候量一次。
        """
        button = self._buttons[key]
        spec = self._specs[key]
        is_busy = bool(busy)
        if self._busy[key] == is_busy:
            return
        self._busy[key] = is_busy
        if is_busy:
            # 先量好平时的大小再清文字，布局才不会跳。
            self._busy_sizes[key] = button.sizeHint()
            button.setMinimumSize(self._busy_sizes[key])
            button.setText("")
            icon, side = self._busy_icon(button)
            button.setIconSize(QSize(side, side))
            button.setIcon(icon)
            button.setAccessibleName(TOOL_BUSY_LABEL)
            button.setToolTip(TOOL_BUSY_LABEL)
            button.setProperty("busy", True)
            button.setEnabled(False)
            if not self._spin_timer.isActive():
                self._frame_index = 0
                self._spin_timer.start()
        else:
            button.setIcon(QIcon())
            button.setIconSize(QSize())
            button.setMinimumSize(0, 0)
            self._busy_sizes.pop(key, None)
            button.setText(spec.action_label)
            button.setAccessibleName("")
            button.setToolTip("")
            button.setProperty("busy", False)
            button.setEnabled(True)
            if not any(self._busy.values()):
                self._spin_timer.stop()
                self._frame_index = 0
        self._repolish(button)

    def is_tool_busy(self, key: str) -> bool:
        return self._busy[key]

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        # 圆弧颜色跟着配色变，缓存的帧全部作废，正在忙的按钮立刻换上新颜色。
        self._frame_cache.clear()
        for key, is_busy in self._busy.items():
            if is_busy:
                self._buttons[key].setIcon(self._busy_icon(self._buttons[key])[0])
        self.update()

    def _busy_icon(self, button: QPushButton) -> tuple[QIcon, int]:
        """当前这一帧的忙碌图标和它的边长（按钮字体的高度）。"""
        side = max(1, button.fontMetrics().height())
        color = self._palette.accent_text
        frames = self._frame_cache.get((color, side))
        if frames is None:
            frames = self._render_busy_frames(color, side)
            self._frame_cache[(color, side)] = frames
        return frames[self._frame_index % len(frames)], side

    def _advance_busy_frame(self) -> None:
        """定时器每响一次换下一帧。"""
        self._frame_index = (self._frame_index + 1) % self.BUSY_FRAME_COUNT
        for key, is_busy in self._busy.items():
            if is_busy:
                self._buttons[key].setIcon(self._busy_icon(self._buttons[key])[0])

    @classmethod
    def _render_busy_frames(cls, color: str, side: int) -> tuple[QIcon, ...]:
        """画一圈顺时针转的圆弧，每帧一个 QIcon。

        每种像素比各画一张。禁用态也登记同一张图，不然 Qt 会把禁用按钮上的图标变灰。
        """
        pen_width = max(2.0, side / 8.0)
        margin = pen_width / 2 + 0.5
        rect = QRectF(margin, margin, side - 2 * margin, side - 2 * margin)
        pen = QPen(QColor(color), pen_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        frames: list[QIcon] = []
        for frame in range(cls.BUSY_FRAME_COUNT):
            start = 360 * frame // cls.BUSY_FRAME_COUNT
            icon = QIcon()
            for scale in (1, 2):
                pixmap = QPixmap(side * scale, side * scale)
                pixmap.setDevicePixelRatio(scale)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                # drawArc 的角度逆时针为正，取负号让圆弧顺时针转。
                painter.drawArc(rect, -start * 16, -cls.BUSY_ARC_DEGREES * 16)
                painter.end()
                icon.addPixmap(pixmap, QIcon.Mode.Normal, QIcon.State.Off)
                icon.addPixmap(pixmap, QIcon.Mode.Disabled, QIcon.State.Off)
            frames.append(icon)
        return tuple(frames)

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        """动态属性改了要让样式表重新套一遍，按属性写的规则才会生效。"""
        _repolish(widget)
