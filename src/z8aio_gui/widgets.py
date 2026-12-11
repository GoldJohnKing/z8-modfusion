"""自绘控件：步骤条、状态点、页面栈、拖放区、卡片、进度条。

样式表管不到的图形（圆、对勾、分隔线）在这里用 QPainter 画，全部开抗锯齿。
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QProgressBar,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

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

