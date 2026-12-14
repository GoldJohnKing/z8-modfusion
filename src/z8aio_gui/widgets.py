"""自绘控件：步骤条、状态点、页面栈、拖放区、卡片、进度条。

样式表管不到的图形（圆、对勾、分隔线）在这里用 QPainter 画，全部开抗锯齿。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from z8aio.pcnnp import CATEGORIES, DEFAULT_SELECTION

from .theme import LIGHT, Palette, font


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
    第一步下面会留出第二步的空白。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.currentChanged.connect(self._on_page_changed)

    def _on_page_changed(self, _index: int) -> None:
        self.updateGeometry()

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



class _ImagePreviewDialog(QDialog):
    """点击评测缩略图后弹出的大图查看窗口。"""

    def __init__(
        self,
        image_path: Path,
        title: str,
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(str(image_path))
        if not pixmap.isNull():
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                avail = screen.availableGeometry()
                max_w = max(480, int(avail.width() * 0.85))
                max_h = max(360, int(avail.height() * 0.85))
                if pixmap.width() > max_w or pixmap.height() > max_h:
                    pixmap = pixmap.scaled(
                        max_w,
                        max_h,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
            label.setPixmap(pixmap)
            self.resize(min(pixmap.width() + 40, 1200), min(pixmap.height() + 40, 860))
        scroll.setWidget(label)
        layout.addWidget(scroll)
        self.setStyleSheet(
            f"QDialog {{ background-color: {palette.window}; color: {palette.text}; }}"
        )


class _ClickableThumbnail(QLabel):
    """可点击的评测对比缩略图。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class BenchmarkPopover(QFrame):
    """模型评测悬浮卡片：悬停 250 ms 显示、移入保持、点击锁定、Esc/点外部关闭。"""

    HOVER_DELAY_MS = 250
    HIDE_DELAY_MS = 180
    POPOVER_WIDTH = 360
    THUMBNAIL_WIDTH = 328
    THUMBNAIL_MAX_HEIGHT = 200

    def __init__(
        self,
        benchmarks_dir: Path,
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self._benchmarks_dir = Path(benchmarks_dir)
        self._palette = palette
        self._pinned = False
        self._anchor: QWidget | None = None
        self._current_image_path: Path | None = None
        self._current_title = ""
        self._filter_installed = False

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._on_hide_timeout)

        self.setObjectName("benchmarkPopover")
        self.setFixedWidth(self.POPOVER_WIDTH)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        self._title_label = QLabel("")
        self._title_label.setWordWrap(True)
        self._title_label.setProperty("role", "card_title")
        layout.addWidget(self._title_label)

        self._summary_label = QLabel("")
        self._summary_label.setWordWrap(True)
        self._summary_label.setProperty("role", "small")
        layout.addWidget(self._summary_label)

        self._scenarios_label = QLabel("")
        self._scenarios_label.setWordWrap(True)
        self._scenarios_label.setProperty("role", "small")
        layout.addWidget(self._scenarios_label)

        self._metrics_label = QLabel("")
        self._metrics_label.setWordWrap(True)
        self._metrics_label.setProperty("role", "small")
        layout.addWidget(self._metrics_label)

        self._thumbnail = _ClickableThumbnail(self)
        self._thumbnail.clicked.connect(self._open_full_image)
        self._thumbnail.hide()
        layout.addWidget(self._thumbnail)

        self._thumb_hint = QLabel("点击对比图查看大图")
        self._thumb_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb_hint.setProperty("role", "small")
        self._thumb_hint.hide()
        layout.addWidget(self._thumb_hint)

        self.set_palette(palette)

    @property
    def current_image_path(self) -> Path | None:
        return self._current_image_path

    def title_text(self) -> str:
        return self._title_label.text()

    def is_pinned(self) -> bool:
        return self._pinned

    def thumbnail_visible(self) -> bool:
        return self._thumbnail.isVisible()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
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
            """
        )
        self._scenarios_label.setStyleSheet(f"color: {palette.secondary};")
        self._thumb_hint.setStyleSheet(f"color: {palette.hint};")

    def show_variant(
        self,
        variant_info: dict,
        anchor: QWidget,
        *,
        pin: bool = False,
    ) -> None:
        self._hide_timer.stop()
        self._anchor = anchor
        self._pinned = pin
        self._current_title = str(variant_info.get("name", ""))
        self._title_label.setText(self._current_title)
        self._summary_label.setText(str(variant_info.get("summary", "")))
        scenarios = str(variant_info.get("scenarios", ""))
        self._scenarios_label.setText(f"适用场景：{scenarios}" if scenarios else "")
        self._scenarios_label.setVisible(bool(scenarios))

        metrics = variant_info.get("metrics") or ()
        if metrics:
            self._metrics_label.setText("\n".join(f"• {m}" for m in metrics))
            self._metrics_label.show()
        else:
            self._metrics_label.setText("")
            self._metrics_label.hide()

        image_name = variant_info.get("image")
        image_path = (
            self._benchmarks_dir / image_name
            if isinstance(image_name, str) and image_name
            else None
        )
        if image_path is not None and image_path.is_file():
            pixmap = QPixmap(str(image_path))
            if not pixmap.isNull():
                scaled = pixmap.scaled(
                    self.THUMBNAIL_WIDTH,
                    self.THUMBNAIL_MAX_HEIGHT,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._current_image_path = image_path
                self._thumbnail.setPixmap(scaled)
                self._thumbnail.show()
                self._thumb_hint.show()
            else:
                self._clear_thumbnail()
        else:
            self._clear_thumbnail()

        self.adjustSize()
        self._position_near(anchor)
        self._install_app_filter()
        self.show()
        if pin:
            self.raise_()
            self.activateWindow()
            self.setFocus()

    def _clear_thumbnail(self) -> None:
        self._current_image_path = None
        self._thumbnail.clear()
        self._thumbnail.hide()
        self._thumb_hint.hide()

    def _position_near(self, anchor: QWidget) -> None:
        top_right = anchor.mapToGlobal(QPoint(anchor.width() + 8, 0))
        x = top_right.x()
        y = top_right.y()
        screen = QGuiApplication.screenAt(top_right) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = self.width()
            h = self.sizeHint().height()
            if x + w > avail.right() - 8:
                left_side = anchor.mapToGlobal(QPoint(-w - 8, 0)).x()
                x = max(avail.left() + 8, left_side)
            x = max(avail.left() + 8, min(x, avail.right() - w - 8))
            if y + h > avail.bottom() - 8:
                y = avail.bottom() - h - 8
            y = max(avail.top() + 8, y)
        self.move(x, y)

    def schedule_hide(self) -> None:
        if not self._pinned:
            self._hide_timer.start(self.HIDE_DELAY_MS)

    def cancel_hide(self) -> None:
        self._hide_timer.stop()

    def dismiss(self) -> None:
        self._hide_timer.stop()
        self._pinned = False
        self._remove_app_filter()
        self.hide()

    def _on_hide_timeout(self) -> None:
        if not self._pinned and not self.underMouse():
            self.dismiss()

    def _open_full_image(self) -> None:
        if self._current_image_path is None or not self._current_image_path.is_file():
            return
        dialog = _ImagePreviewDialog(
            self._current_image_path,
            self._current_title or "评测对比图",
            palette=self._palette,
            parent=self,
        )
        dialog.exec()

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
        if (
            self.isVisible()
            and event.type() == QEvent.Type.MouseButtonPress
            and hasattr(event, "globalPosition")
        ):
            pos = event.globalPosition().toPoint()
            in_popover = self.geometry().contains(pos)
            in_anchor = (
                self._anchor is not None
                and self._anchor.isVisible()
                and self._anchor.rect().contains(self._anchor.mapFromGlobal(pos))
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
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self._remove_app_filter()
        super().closeEvent(event)


class _ModelHelpButton(QPushButton):
    """模型行尾的 ? 按钮：支持悬停 250 ms 信号与点击锁定信号。"""

    hovered_in = Signal(str, object)
    hovered_out = Signal()
    pinned_clicked = Signal(str, object)

    def __init__(self, category_key: str, parent: QWidget | None = None) -> None:
        super().__init__("?", parent)
        self._category_key = category_key
        self.setFixedSize(26, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("查看当前所选模型的评测说明与对比图")
        self.clicked.connect(lambda: self.pinned_clicked.emit(self._category_key, self))

    def enterEvent(self, event) -> None:
        self.hovered_in.emit(self._category_key, self)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.hovered_out.emit()
        super().leaveEvent(event)


class ModelSelectorCard(Card):
    """第一步卡片下方的独立可折叠「自定义主体识别模型」卡片（方案 A）。"""

    selection_changed = Signal(dict)
    toggled = Signal(bool)

    def __init__(
        self,
        model_info: dict,
        benchmarks_dir: Path,
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._model_info = model_info
        self._palette = palette
        self._expanded = False
        self._combos: dict[str, QComboBox] = {}
        self._help_buttons: dict[str, _ModelHelpButton] = {}
        self._hover_target: tuple[str, QWidget] | None = None

        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.timeout.connect(self._on_hover_timeout)

        self.popover = BenchmarkPopover(benchmarks_dir, palette=palette, parent=self)

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.body.setContentsMargins(14, 10, 14, 10)
        self.body.setSpacing(0)

        header = QWidget()
        header.setObjectName("row")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        self._toggle_button = QPushButton("▸ 自定义主体识别模型")
        self._toggle_button.setFlat(True)
        self._toggle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_button.clicked.connect(lambda: self.set_expanded(not self._expanded))
        header_layout.addWidget(self._toggle_button)

        self.badge_label = QLabel("已自定义")
        self.badge_label.setProperty("role", "small")
        self.badge_label.hide()
        header_layout.addWidget(self.badge_label)

        header_layout.addStretch(1)

        self._hint_label = QLabel("默认使用推荐组合")
        self._hint_label.setProperty("role", "small")
        header_layout.addWidget(self._hint_label)

        self.reset_button = QPushButton("恢复默认")
        self.reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_button.clicked.connect(self.reset_defaults)
        self.reset_button.hide()
        header_layout.addWidget(self.reset_button)

        self.body.addWidget(header)

        self._divider = QFrame()
        self._divider.setFrameShape(QFrame.Shape.HLine)
        self._divider.setFixedHeight(1)
        self._divider.hide()

        self._content = QWidget()
        self._content.setObjectName("row")
        content_layout = QVBoxLayout(self._content)
        content_layout.setContentsMargins(0, 10, 0, 2)
        content_layout.setSpacing(8)
        content_layout.addWidget(self._divider)

        categories_info = model_info.get("categories", {})
        for key in sorted(CATEGORIES):
            cat = CATEGORIES[key]
            cat_info = categories_info.get(key, {})
            variants_info = cat_info.get("variants", {})

            row = QWidget()
            row.setObjectName("row")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(8)

            label = QLabel(cat.label)
            label.setFixedWidth(48)
            label.setProperty("role", "small")
            row_layout.addWidget(label)

            combo = QComboBox()
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            default_index = 0
            for idx, var_key in enumerate(cat.variants):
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
            help_btn.pinned_clicked.connect(self._on_help_clicked)
            self._help_buttons[key] = help_btn
            row_layout.addWidget(help_btn)

            content_layout.addWidget(row)

        self._content.hide()
        self.body.addWidget(self._content)
        self.set_palette(palette)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = bool(expanded)
        self._toggle_button.setText(
            "▾ 自定义主体识别模型" if self._expanded else "▸ 自定义主体识别模型"
        )
        self._divider.setVisible(self._expanded)
        self._content.setVisible(self._expanded)
        self.reset_button.setVisible(self._expanded)
        self._hint_label.setVisible(not self._expanded and not self.is_customized())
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

    def is_customized(self) -> bool:
        return self.selection() != dict(DEFAULT_SELECTION)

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
        self._update_custom_badge()
        self.selection_changed.emit(self.selection())

    def help_button(self, category_key: str) -> QPushButton:
        return self._help_buttons[category_key]

    def set_controls_enabled(self, enabled: bool) -> None:
        self._toggle_button.setEnabled(enabled)
        self.reset_button.setEnabled(enabled)
        for combo in self._combos.values():
            combo.setEnabled(enabled)
        for btn in self._help_buttons.values():
            btn.setEnabled(enabled)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self._toggle_button.setStyleSheet(
            f"QPushButton {{ border: none; background: transparent; color: {palette.text}; "
            f"font-size: 11.5pt; font-weight: bold; text-align: left; padding: 2px 0; }}"
        )
        self._hint_label.setStyleSheet(
            f"QLabel {{ color: {palette.hint}; font-size: 10.5pt; }}"
        )
        self.badge_label.setStyleSheet(
            f"QLabel {{ background-color: {palette.accent_soft}; color: {palette.accent}; "
            f"border-radius: 9px; padding: 1px 8px; font-size: 10pt; }}"
        )
        self.reset_button.setStyleSheet(
            f"QPushButton {{ background: {palette.button}; color: {palette.text}; "
            f"border: 1px solid {palette.button_border}; border-radius: 5px; "
            f"padding: 3px 10px; font-size: 10.5pt; min-height: 0px; }}"
            f"QPushButton:hover {{ border-color: {palette.button_hover}; }}"
        )
        self._divider.setStyleSheet(f"background-color: {palette.border}; border: none;")
        combo_qss = (
            f"QComboBox {{ font-size: 11pt; padding: 4px 10px; min-height: 22px; "
            f"border: 1px solid {palette.button_border}; border-radius: 6px; "
            f"background: {palette.button}; color: {palette.text}; }}"
            f"QComboBox:hover {{ border-color: {palette.button_hover}; }}"
            f"QComboBox QAbstractItemView {{ font-size: 11pt; background: {palette.panel}; "
            f"color: {palette.text}; selection-background-color: {palette.accent_soft}; "
            f"selection-color: {palette.text}; }}"
        )
        for combo in self._combos.values():
            combo.setStyleSheet(combo_qss)
        help_qss = (
            f"QPushButton {{ min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; "
            f"padding: 0px; border-radius: 12px; border: 1.5px solid {palette.accent}; "
            f"background: transparent; color: {palette.accent}; "
            f"font-size: 10.5pt; font-weight: bold; }}"
            f"QPushButton:hover {{ background: {palette.accent_soft}; }}"
        )
        for btn in self._help_buttons.values():
            btn.setFixedSize(24, 24)
            btn.setStyleSheet(help_qss)
        self.popover.set_palette(palette)

    def _variant_info(self, category_key: str) -> dict:
        variant_key = str(self._combos[category_key].currentData())
        cat_info = self._model_info.get("categories", {}).get(category_key, {})
        return cat_info.get("variants", {}).get(variant_key, {})

    def _update_custom_badge(self) -> None:
        customized = self.is_customized()
        self.badge_label.setVisible(customized)
        self._hint_label.setVisible(not self._expanded and not customized)

    def _on_combo_changed(self, category_key: str) -> None:
        self._update_custom_badge()
        self.selection_changed.emit(self.selection())
        # 若悬浮卡片正锚定在这一行，立即刷新内容
        if (
            self.popover.isVisible()
            and self.popover._anchor is self._help_buttons[category_key]
        ):
            self.popover.show_variant(
                self._variant_info(category_key),
                self._help_buttons[category_key],
                pin=self.popover.is_pinned(),
            )

    def _on_help_hover_in(self, category_key: str, anchor: QWidget) -> None:
        if self.popover.is_pinned():
            return
        self.popover.cancel_hide()
        self._hover_target = (category_key, anchor)
        self._hover_timer.start(BenchmarkPopover.HOVER_DELAY_MS)

    def _on_help_hover_out(self) -> None:
        self._hover_timer.stop()
        self._hover_target = None
        self.popover.schedule_hide()

    def _on_hover_timeout(self) -> None:
        if self._hover_target is None or self.popover.is_pinned():
            return
        category_key, anchor = self._hover_target
        self.popover.show_variant(self._variant_info(category_key), anchor, pin=False)

    def _on_help_clicked(self, category_key: str, anchor: QWidget) -> None:
        self._hover_timer.stop()
        if (
            self.popover.isVisible()
            and self.popover.is_pinned()
            and self.popover._anchor is anchor
        ):
            self.popover.dismiss()
            return
        self.popover.show_variant(self._variant_info(category_key), anchor, pin=True)