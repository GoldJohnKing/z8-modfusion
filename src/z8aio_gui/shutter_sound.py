"""快门声剪辑窗口：波形裁剪、试听、淡入淡出、归一化与导出。

纯音频处理在 shutter_audio.py。本模块只依赖 PySide6-Essentials 的标准控件，
播放使用标准库 winsound 或系统 paplay/aplay，不依赖 QtMultimedia。
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import (
    QPointF,
    QRectF,
    QSignalBlocker,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFontMetricsF,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .resources import exe_dir
from .shutter_audio import (
    CUSTOM_SOUND_DIR_NAME,
    MAX_DURATION_SECONDS,
    MAX_FILENAME_LENGTH,
    MIN_SELECTION_SECONDS,
    AudioData,
    AudioError,
    compute_peaks,
    decode_audio,
    export_clip,
    render_clip,
    suggest_filename,
)
from .theme import LIGHT, Palette, font, stylesheet
from .widgets import Card, DropZone

WINDOW_TITLE = "快门声剪辑工具"
AUDIO_FILE_FILTER = (
    "音频和视频文件 (*.wav *.wave *.mp3 *.flac *.m4a *.aac *.ogg *.opus *.wma "
    "*.aiff *.aif *.ape *.wv *.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mts *.m2ts *.3gp);;"
    "音频文件 (*.wav *.wave *.mp3 *.flac *.m4a *.aac *.ogg *.opus *.wma "
    "*.aiff *.aif *.ape *.wv);;"
    "视频文件 (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mts *.m2ts *.3gp);;"
    "WAV 音频 (*.wav *.wave);;所有文件 (*)"
)
VIDEO_SUFFIXES = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".m4v",
    ".mts",
    ".m2ts",
    ".3gp",
}
ASYNC_LOAD_BYTES = 1 << 20
EXPORT_SUCCESS_TITLE = "导出完成"
WAVE_BUTTON_PX = 30
WAVE_ICON_PX = 16
TIME_INPUT_HEIGHT = 32
EXPORT_SUCCESS_TEMPLATE = (
    "导出完成。\n\n"
    "请把 CUSTOM_SOUND 文件夹复制到存储卡根目录。\n"
    "在相机「设定菜单 → 照相机声音 → 快门音类型」中选择 Load WAV from card，"
    "再选择这个文件。\n"
    "修改同名 WAV 后，需要在相机里重新选择一次。"
)

__all__ = [
    "ASYNC_LOAD_BYTES",
    "AUDIO_FILE_FILTER",
    "CUSTOM_SOUND_DIR_NAME",
    "EXPORT_SUCCESS_TEMPLATE",
    "EXPORT_SUCCESS_TITLE",
    "MAX_DURATION_SECONDS",
    "MAX_FILENAME_LENGTH",
    "MIN_SELECTION_SECONDS",
    "TIME_INPUT_HEIGHT",
    "VIDEO_SUFFIXES",
    "WAVE_BUTTON_PX",
    "WAVE_ICON_PX",
    "WINDOW_TITLE",
    "AudioData",
    "AudioError",
    "LoadingSpinner",
    "ShutterSoundDialog",
    "SystemPreviewBackend",
    "WaveformView",
    "decode_audio",
    "shutdown_load_workers",
]


def _make_wave_icon(kind: str, color: str) -> QIcon:
    """生成波形操作按钮图标：放大、缩小、适应、播放和停止。"""
    icon = QIcon()
    for scale in (1, 2):
        side = WAVE_ICON_PX * scale
        pixmap = QPixmap(side, side)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(scale, scale)
        pen = QPen(QColor(color), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if kind in ("zoom_in", "zoom_out"):
            painter.drawEllipse(QPointF(7.0, 7.0), 4.3, 4.3)
            painter.drawLine(QPointF(10.2, 10.2), QPointF(13.8, 13.8))
            painter.drawLine(QPointF(5.0, 7.0), QPointF(9.0, 7.0))
            if kind == "zoom_in":
                painter.drawLine(QPointF(7.0, 5.0), QPointF(7.0, 9.0))
        elif kind == "fit":
            path = QPainterPath()
            path.moveTo(2.0, 6.0)
            path.lineTo(2.0, 2.0)
            path.lineTo(6.0, 2.0)
            path.moveTo(10.0, 2.0)
            path.lineTo(14.0, 2.0)
            path.lineTo(14.0, 6.0)
            path.moveTo(2.0, 10.0)
            path.lineTo(2.0, 14.0)
            path.lineTo(6.0, 14.0)
            path.moveTo(10.0, 14.0)
            path.lineTo(14.0, 14.0)
            path.lineTo(14.0, 10.0)
            painter.drawPath(path)
        elif kind == "play":
            path = QPainterPath()
            path.moveTo(5.2, 3.3)
            path.lineTo(12.8, 8.0)
            path.lineTo(5.2, 12.7)
            path.closeSubpath()
            painter.setBrush(QColor(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(path)
        elif kind == "stop":
            painter.setBrush(QColor(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(4.0, 4.0, 8.0, 8.0), 1.2, 1.2)
        painter.end()
        pixmap.setDevicePixelRatio(float(scale))
        icon.addPixmap(pixmap)
    return icon


class SystemPreviewBackend:
    """系统音频播放后端。Windows 用 winsound，其它系统尝试 paplay 或 aplay。"""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._playing = False

    def play(self, path: Path) -> bool:
        self.stop()
        if sys.platform == "win32":
            try:
                import winsound

                winsound.PlaySound(
                    str(path),
                    winsound.SND_FILENAME
                    | winsound.SND_ASYNC
                    | winsound.SND_NODEFAULT,
                )
            except (ImportError, OSError, RuntimeError):
                return False
            self._playing = True
            return True
        player = shutil.which("paplay") or shutil.which("aplay")
        if not player:
            return False
        args = [player, str(path)]
        if Path(player).name.lower().startswith("aplay"):
            args.insert(1, "-q")
        try:
            self._process = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return False
        self._playing = True
        return True

    def stop(self) -> None:
        if sys.platform == "win32" and self._playing:
            try:
                import winsound

                winsound.PlaySound(None, 0)
            except (ImportError, OSError, RuntimeError):
                pass
        process = self._process
        self._process = None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=0.5)
            except (OSError, subprocess.TimeoutExpired):
                process.kill()
        self._playing = False


class LoadingSpinner(QWidget):
    """加载中的旋转圆弧动画。"""

    SIZE = 24
    FRAME_MS = 40
    ARC_DEGREES = 110

    def __init__(self, palette: Palette = LIGHT, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = palette
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.setInterval(self.FRAME_MS)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._advance)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hide()

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def start(self) -> None:
        self._angle = 0
        self.show()
        self._timer.start()
        self.update()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()

    def is_spinning(self) -> bool:
        return self._timer.isActive()

    def _advance(self) -> None:
        self._angle = (self._angle + 30) % 360
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(QColor(self._palette.accent), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        inset = 2.6
        rect = QRectF(inset, inset, self.SIZE - inset * 2, self.SIZE - inset * 2)
        painter.drawArc(rect, -self._angle * 16, -self.ARC_DEGREES * 16)


@dataclass(frozen=True)
class _LoadedAudio:
    path: Path
    audio: AudioData
    peaks: list[tuple[float, float]]


class _LoadFailure:
    __slots__ = ("exc", "path")

    def __init__(self, path: Path, exc: BaseException) -> None:
        self.path = path
        self.exc = exc


_ACTIVE_LOAD_WORKERS: set[_LoadWorker] = set()


class _LoadWorker(QThread):
    """在后台解码音轨并生成波形峰值，避免长视频阻塞界面。"""

    delivered = Signal(object)

    def __init__(self, path: Path) -> None:
        super().__init__()
        self._path = path

    def run(self) -> None:
        try:
            audio = decode_audio(
                self._path,
                should_cancel=self.isInterruptionRequested,
                peak_points=WaveformView.PEAK_POINTS,
            )
            if self.isInterruptionRequested():
                return
            if audio.peaks is not None:
                peaks = list(audio.peaks)
            else:
                peaks = compute_peaks(
                    audio,
                    WaveformView.PEAK_POINTS,
                    should_cancel=self.isInterruptionRequested,
                )
        except Exception as exc:  # noqa: BLE001
            if not self.isInterruptionRequested():
                self.delivered.emit(_LoadFailure(self._path, exc))
            return
        if not self.isInterruptionRequested():
            self.delivered.emit(_LoadedAudio(self._path, audio, peaks))


def _discard_load_worker(worker: _LoadWorker) -> None:
    if worker not in _ACTIVE_LOAD_WORKERS:
        return
    _ACTIVE_LOAD_WORKERS.discard(worker)
    worker.deleteLater()


def shutdown_load_workers(timeout_ms: int = 5000) -> bool:
    """请求所有后台加载线程中断并等待退出；全部结束时返回 True。"""
    workers = list(_ACTIVE_LOAD_WORKERS)
    for worker in workers:
        worker.requestInterruption()
    deadline = time.monotonic() + max(0, timeout_ms) / 1000.0
    for worker in workers:
        if worker.isRunning():
            remaining = max(0, int((deadline - time.monotonic()) * 1000))
            worker.wait(remaining)
        if worker.isFinished():
            _discard_load_worker(worker)
    return not any(worker.isRunning() for worker in list(_ACTIVE_LOAD_WORKERS))


class WaveformView(QWidget):
    """波形与裁剪选区。支持滚轮缩放、视图平移和拖拽选区整体平移。"""

    selection_changed = Signal(float, float)
    view_changed = Signal(float, float)

    PAD_X = 16.0
    WAVE_TOP = 12.0
    WAVE_BOTTOM = 24.0
    HEIGHT = 164
    HANDLE_HIT_PX = 9.0
    HANDLE_MIN_HIT_PX = 2.0
    PAN_MIN_ZONE_PX = 8.0
    HANDLE_WIDTH = 14.0
    HANDLE_HEIGHT = 24.0
    PEAK_POINTS = 1600
    MIN_VISIBLE_SECONDS = 0.05
    ZOOM_STEP = 1.6
    DETAIL_PEAK_FRAMES = 300_000

    def __init__(
        self,
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._audio: AudioData | None = None
        self._peaks: list[tuple[float, float]] = []
        self._peak_abs = 0.0
        self._duration = 0.0
        self._start_seconds = 0.0
        self._end_seconds = 0.0
        self._view_start_seconds = 0.0
        self._view_end_seconds = 0.0
        self._view_peaks: list[tuple[float, float]] = []
        self._view_peaks_key: tuple[int, int, int, int] | None = None
        self._active_handle: str | None = None
        self._drag_origin_x = 0.0
        self._drag_origin_start = 0.0
        self._drag_origin_end = 0.0
        self._drag_origin_view_start = 0.0
        self._drag_origin_view_span = 0.0
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(self.HEIGHT)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    @property
    def start_seconds(self) -> float:
        return self._start_seconds

    @property
    def end_seconds(self) -> float:
        return self._end_seconds

    @property
    def duration(self) -> float:
        return self._duration

    @property
    def audio(self) -> AudioData | None:
        return self._audio

    @property
    def view_start_seconds(self) -> float:
        return self._view_start_seconds

    @property
    def view_end_seconds(self) -> float:
        return self._view_end_seconds

    @property
    def visible_duration(self) -> float:
        if self._audio is None or self._view_end_seconds <= self._view_start_seconds:
            return 0.0
        return self._view_end_seconds - self._view_start_seconds

    @property
    def zoom_factor(self) -> float:
        visible = self.visible_duration
        if self._duration <= 0 or visible <= 0:
            return 1.0
        return self._duration / visible

    @property
    def max_zoom_factor(self) -> float:
        if self._duration <= 0:
            return 1.0
        min_visible = min(self.MIN_VISIBLE_SECONDS, self._duration)
        return max(1.0, self._duration / min_visible)

    @property
    def can_zoom_in(self) -> bool:
        return (
            self._audio is not None
            and self.zoom_factor < self.max_zoom_factor - 1e-9
        )

    @property
    def can_zoom_out(self) -> bool:
        return self._audio is not None and self.zoom_factor > 1.0 + 1e-9

    def sizeHint(self) -> QSize:
        return QSize(640, self.HEIGHT)

    def minimumSizeHint(self) -> QSize:
        return QSize(420, self.HEIGHT)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def set_audio(
        self,
        audio: AudioData | None,
        peaks: list[tuple[float, float]] | None = None,
    ) -> None:
        self._audio = audio
        self._view_peaks = []
        self._view_peaks_key = None
        if audio is None or audio.frame_count <= 0 or audio.duration <= 0:
            self._audio = None
            self._peaks = []
            self._peak_abs = 0.0
            self._duration = 0.0
            self._start_seconds = 0.0
            self._end_seconds = 0.0
            self._view_start_seconds = 0.0
            self._view_end_seconds = 0.0
        else:
            self._duration = audio.duration
            self._peaks = (
                list(peaks)
                if peaks is not None
                else compute_peaks(audio, self.PEAK_POINTS)
            )
            self._peak_abs = 0.0
            for low, high in self._peaks:
                self._peak_abs = max(self._peak_abs, abs(low), abs(high))
            initial_end = min(MAX_DURATION_SECONDS, self._duration)
            self._start_seconds = 0.0
            self._end_seconds = initial_end
            self._start_seconds, self._end_seconds = self._clamp_selection(
                0.0, initial_end
            )
            self._view_start_seconds = 0.0
            self._view_end_seconds = self._duration
        self._active_handle = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.updateGeometry()
        self.update()
        self.view_changed.emit(self._view_start_seconds, self._view_end_seconds)

    def _clamp_selection(self, start: float, end: float) -> tuple[float, float]:
        duration = self._duration
        if duration <= 0:
            return 0.0, 0.0
        max_len = min(MAX_DURATION_SECONDS, duration)
        min_len = min(MIN_SELECTION_SECONDS, duration)
        start = min(max(0.0, float(start)), duration)
        end = min(max(0.0, float(end)), duration)
        if end < start:
            start, end = end, start
        if end - start > max_len:
            end = start + max_len
        if end - start < min_len:
            end = min(duration, start + min_len)
            start = max(0.0, end - min_len)
        return start, end

    def _clamp_view(self, start: float, end: float) -> tuple[float, float]:
        duration = self._duration
        if duration <= 0:
            return 0.0, 0.0
        min_span = min(self.MIN_VISIBLE_SECONDS, duration)
        span = float(end) - float(start)
        if not math.isfinite(span) or span <= 0:
            span = min_span
        span = min(max(span, min_span), duration)
        if span >= duration - 1e-12:
            return 0.0, duration
        start_value = min(max(0.0, float(start)), duration - span)
        return start_value, start_value + span

    def set_selection(
        self,
        start: float,
        end: float,
        *,
        emit: bool = True,
    ) -> tuple[float, float]:
        if self._audio is None:
            return 0.0, 0.0
        clamped = self._clamp_selection(start, end)
        changed = clamped != (self._start_seconds, self._end_seconds)
        self._start_seconds, self._end_seconds = clamped
        if changed:
            self.update()
        if emit:
            self.selection_changed.emit(self._start_seconds, self._end_seconds)
        return clamped

    def set_view(
        self,
        start: float,
        end: float,
        *,
        emit: bool = True,
    ) -> tuple[float, float]:
        if self._audio is None:
            return 0.0, 0.0
        clamped = self._clamp_view(start, end)
        changed = clamped != (
            self._view_start_seconds,
            self._view_end_seconds,
        )
        if changed:
            self._view_start_seconds, self._view_end_seconds = clamped
            self._view_peaks = []
            self._view_peaks_key = None
            self.update()
        if emit and changed:
            self.view_changed.emit(
                self._view_start_seconds, self._view_end_seconds
            )
        return clamped

    def _default_zoom_anchor(self) -> float:
        if self._audio is None or self._duration <= 0:
            return 0.0
        selection_center = (self._start_seconds + self._end_seconds) / 2.0
        if (
            self._view_start_seconds - 1e-9
            <= selection_center
            <= self._view_end_seconds + 1e-9
        ):
            return selection_center
        return (self._view_start_seconds + self._view_end_seconds) / 2.0

    def set_zoom_factor(
        self,
        factor: float,
        anchor_time: float | None = None,
        *,
        emit: bool = True,
    ) -> float:
        if self._audio is None or self._duration <= 0:
            return 1.0
        try:
            target = float(factor)
        except (TypeError, ValueError):
            target = 1.0
        if not math.isfinite(target) or target <= 0:
            target = 1.0
        target = min(max(target, 1.0), self.max_zoom_factor)
        if target <= 1.0 + 1e-9:
            self.set_view(0.0, self._duration, emit=emit)
            return self.zoom_factor
        current_span = self.visible_duration
        new_span = self._duration / target
        anchor = (
            self._default_zoom_anchor()
            if anchor_time is None
            else float(anchor_time)
        )
        anchor = min(max(anchor, 0.0), self._duration)
        if current_span > 0:
            ratio = (anchor - self._view_start_seconds) / current_span
            ratio = min(max(ratio, 0.0), 1.0)
        else:
            ratio = 0.5
        new_start = anchor - ratio * new_span
        self.set_view(new_start, new_start + new_span, emit=emit)
        return self.zoom_factor

    def zoom_in(self, factor: float | None = None) -> float:
        step = self.ZOOM_STEP if factor is None else float(factor)
        return self.set_zoom_factor(self.zoom_factor * step)

    def zoom_out(self, factor: float | None = None) -> float:
        step = self.ZOOM_STEP if factor is None else float(factor)
        return self.set_zoom_factor(self.zoom_factor / step)

    def reset_zoom(self) -> float:
        return self.set_zoom_factor(1.0)

    def pan_view_seconds(self, delta: float) -> float:
        if self._audio is None or self._duration <= 0:
            return 0.0
        span = self.visible_duration
        if span <= 0 or span >= self._duration - 1e-12:
            return self._view_start_seconds
        try:
            shift = float(delta)
        except (TypeError, ValueError):
            return self._view_start_seconds
        if not math.isfinite(shift) or shift == 0:
            return self._view_start_seconds
        self.set_view(
            self._view_start_seconds + shift,
            self._view_start_seconds + shift + span,
        )
        return self._view_start_seconds

    def reveal_time_range(self, start: float, end: float) -> None:
        if self._audio is None or self.zoom_factor <= 1.0 + 1e-9:
            return
        span = self.visible_duration
        if span <= 0:
            return
        start_value = float(start)
        end_value = float(end)
        if end_value - start_value >= span:
            center = (start_value + end_value) / 2.0
            new_start = center - span / 2.0
        elif start_value < self._view_start_seconds - 1e-9:
            new_start = start_value
        elif end_value > self._view_end_seconds + 1e-9:
            new_start = end_value - span
        else:
            return
        self.set_view(new_start, new_start + span)

    def reveal_selection(self) -> None:
        self.reveal_time_range(self._start_seconds, self._end_seconds)

    def _plot_rect(self) -> QRectF:
        width = max(1.0, self.width() - 2.0 * self.PAD_X)
        height = max(1.0, self.height() - self.WAVE_TOP - self.WAVE_BOTTOM)
        return QRectF(self.PAD_X, self.WAVE_TOP, width, height)

    def _raw_x_for_time(self, seconds: float) -> float:
        plot = self._plot_rect()
        if self._duration <= 0:
            return plot.left()
        span = self._view_end_seconds - self._view_start_seconds
        if span <= 0:
            return plot.left()
        ratio = (float(seconds) - self._view_start_seconds) / span
        return plot.left() + ratio * plot.width()

    def x_for_time(self, seconds: float) -> float:
        plot = self._plot_rect()
        if self._duration <= 0:
            return plot.left()
        span = self._view_end_seconds - self._view_start_seconds
        if span <= 0:
            return plot.left()
        ratio = (float(seconds) - self._view_start_seconds) / span
        ratio = min(max(ratio, 0.0), 1.0)
        return plot.left() + ratio * plot.width()

    def time_for_x(self, x: float) -> float:
        plot = self._plot_rect()
        span = self._view_end_seconds - self._view_start_seconds
        if self._duration <= 0 or span <= 0 or plot.width() <= 0:
            return 0.0
        ratio = (float(x) - plot.left()) / plot.width()
        ratio = min(max(ratio, 0.0), 1.0)
        return self._view_start_seconds + ratio * span

    def _selection_pixel_width(self) -> float:
        return abs(
            self._raw_x_for_time(self._end_seconds)
            - self._raw_x_for_time(self._start_seconds)
        )

    def _handle_hit_radius(self) -> float:
        """手柄命中半径随选区宽度收缩，给中间的高亮区域留出平移空间。"""
        width = self._selection_pixel_width()
        available = (width - self.PAN_MIN_ZONE_PX) / 2.0
        radius = min(self.HANDLE_HIT_PX, max(self.HANDLE_MIN_HIT_PX, available))
        return radius

    def _near_handle(self, x: float) -> str | None:
        if self._audio is None:
            return None
        plot = self._plot_rect()
        hit_radius = self._handle_hit_radius()
        candidates: list[tuple[float, str]] = []
        for name, seconds in (
            ("start", self._start_seconds),
            ("end", self._end_seconds),
        ):
            raw_x = self._raw_x_for_time(seconds)
            if raw_x < plot.left() - 0.5 or raw_x > plot.right() + 0.5:
                continue
            dx = abs(x - raw_x)
            if dx <= hit_radius:
                candidates.append((dx, name))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1]

    def _inside_selection(self, x: float) -> bool:
        if self._audio is None:
            return False
        plot = self._plot_rect()
        if x < plot.left() or x > plot.right():
            return False
        start_x = self._raw_x_for_time(self._start_seconds)
        end_x = self._raw_x_for_time(self._end_seconds)
        return start_x <= x <= end_x

    def _hit_test(self, x: float) -> str | None:
        near = self._near_handle(x)
        if near is not None:
            return near
        if self._inside_selection(x):
            return "selection"
        return None

    def _cursor_for_handle(self, handle: str | None) -> Qt.CursorShape:
        if handle in ("start", "end"):
            return Qt.CursorShape.SizeHorCursor
        if handle == "selection":
            return Qt.CursorShape.OpenHandCursor
        return Qt.CursorShape.ArrowCursor

    def _update_handle_from_x(self, handle: str, x: float) -> None:
        if self._audio is None or self._duration <= 0:
            return
        time_value = self.time_for_x(x)
        max_len = min(MAX_DURATION_SECONDS, self._duration)
        min_len = min(MIN_SELECTION_SECONDS, self._duration)
        changed = False
        if handle == "start":
            new_start = min(max(0.0, time_value), self._end_seconds - min_len)
            new_start = max(new_start, self._end_seconds - max_len)
            new_start = max(0.0, new_start)
            if abs(new_start - self._start_seconds) > 1e-12:
                self._start_seconds = new_start
                changed = True
        else:
            new_end = max(
                min(self._duration, time_value),
                self._start_seconds + min_len,
            )
            new_end = min(new_end, self._start_seconds + max_len)
            new_end = min(self._duration, new_end)
            if abs(new_end - self._end_seconds) > 1e-12:
                self._end_seconds = new_end
                changed = True
        if changed:
            self.update()
            self.selection_changed.emit(
                self._start_seconds, self._end_seconds
            )

    def _update_selection_drag_from_x(self, x: float) -> None:
        if self._audio is None or self._duration <= 0:
            return
        span = self.visible_duration
        plot = self._plot_rect()
        if span <= 0 or plot.width() <= 0:
            return
        delta = (x - self._drag_origin_x) / plot.width() * span
        length = self._drag_origin_end - self._drag_origin_start
        length = min(max(0.0, length), self._duration)
        max_start = max(0.0, self._duration - length)
        new_start = min(max(self._drag_origin_start + delta, 0.0), max_start)
        if new_start >= max_start - 1e-12:
            new_start = max_start
            new_end = self._duration
        else:
            new_end = new_start + length
        changed = (
            abs(new_start - self._start_seconds) > 1e-12
            or abs(new_end - self._end_seconds) > 1e-12
        )
        if not changed:
            return
        self._start_seconds = new_start
        self._end_seconds = new_end
        if self.zoom_factor > 1.0 + 1e-9:
            self.reveal_time_range(new_start, new_end)
        self.update()
        self.selection_changed.emit(self._start_seconds, self._end_seconds)

    def _update_view_drag_from_x(self, x: float) -> None:
        if self._audio is None or self._drag_origin_view_span <= 0:
            return
        plot = self._plot_rect()
        if plot.width() <= 0:
            return
        delta = -(x - self._drag_origin_x) / plot.width() * self._drag_origin_view_span
        start = self._drag_origin_view_start + delta
        self.set_view(start, start + self._drag_origin_view_span)

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.MiddleButton
            and self._audio is not None
            and self.zoom_factor > 1.0 + 1e-9
        ):
            self._active_handle = "view"
            self._drag_origin_x = event.position().x()
            self._drag_origin_view_start = self._view_start_seconds
            self._drag_origin_view_span = self.visible_duration
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton or self._audio is None:
            super().mousePressEvent(event)
            return
        x = event.position().x()
        near = self._near_handle(x)
        if near is not None:
            self._active_handle = near
            self._drag_origin_x = x
            event.accept()
            return
        if self._inside_selection(x):
            self._active_handle = "selection"
            self._drag_origin_x = x
            self._drag_origin_start = self._start_seconds
            self._drag_origin_end = self._end_seconds
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        start_x = self.x_for_time(self._start_seconds)
        end_x = self.x_for_time(self._end_seconds)
        if x < start_x:
            self._active_handle = "start"
            self._drag_origin_x = x
            self._update_handle_from_x("start", x)
            event.accept()
            return
        if x > end_x:
            self._active_handle = "end"
            self._drag_origin_x = x
            self._update_handle_from_x("end", x)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        x = event.position().x()
        if self._active_handle is not None:
            if self._active_handle in ("start", "end"):
                self._update_handle_from_x(self._active_handle, x)
            elif self._active_handle == "selection":
                self._update_selection_drag_from_x(x)
            elif self._active_handle == "view":
                self._update_view_drag_from_x(x)
            event.accept()
            return
        self._set_hover(self._hit_test(x))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._active_handle is not None:
            matching = (
                self._active_handle == "view"
                and event.button() == Qt.MouseButton.MiddleButton
            ) or (
                self._active_handle != "view"
                and event.button() == Qt.MouseButton.LeftButton
            )
            if matching:
                self._active_handle = None
                self._set_hover(self._hit_test(event.position().x()))
                event.accept()
                return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        if self._audio is None or self._duration <= 0:
            super().wheelEvent(event)
            return
        angle = event.angleDelta()
        dx, dy = angle.x(), angle.y()
        if dx == 0 and dy == 0:
            pixel = event.pixelDelta()
            dx, dy = pixel.x(), pixel.y()
        if dx == 0 and dy == 0:
            event.ignore()
            return
        span = self.visible_duration
        if span <= 0:
            event.ignore()
            return
        if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            if dx != 0:
                delta = dx / 120.0 * span * 0.12
            else:
                delta = -dy / 120.0 * span * 0.12
            self.pan_view_seconds(delta)
            event.accept()
            return
        if abs(dx) > abs(dy):
            self.pan_view_seconds(dx / 120.0 * span * 0.12)
            event.accept()
            return
        if angle.y() != 0:
            steps = dy / 120.0
        else:
            steps = dy / 40.0
        factor = 1.25 ** steps
        anchor = self.time_for_x(event.position().x())
        self.set_zoom_factor(self.zoom_factor * factor, anchor_time=anchor)
        event.accept()

    def leaveEvent(self, event) -> None:
        if self._active_handle is None:
            self._set_hover(None)
        super().leaveEvent(event)

    def _set_hover(self, handle: str | None) -> None:
        if self._active_handle is None:
            self.setCursor(self._cursor_for_handle(handle))

    @staticmethod
    def _aggregate_peaks(
        peaks: list[tuple[float, float]], columns: int
    ) -> list[tuple[float, float]]:
        """把峰值点按列合并，每列保留区间最小值和最大值，避免漏掉瞬态。"""
        if columns <= 0:
            return []
        if not peaks:
            return [(0.0, 0.0)] * columns
        total = len(peaks)
        if total == columns:
            return list(peaks)
        result: list[tuple[float, float]] = []
        for column in range(columns):
            if total > columns:
                start = column * total // columns
                end = max(start + 1, (column + 1) * total // columns)
                segment = peaks[start : min(end, total)]
                low = min(item[0] for item in segment)
                high = max(item[1] for item in segment)
            else:
                low, high = peaks[min(total - 1, column * total // columns)]
            result.append((low, high))
        return result

    def _peaks_for_view(self, columns: int) -> list[tuple[float, float]]:
        if self._audio is None or not self._peaks:
            return []
        key = (
            round(self._view_start_seconds, 9),
            round(self._view_end_seconds, 9),
            columns,
            len(self._peaks),
        )
        if key == self._view_peaks_key:
            return self._view_peaks
        if self.zoom_factor <= 1.0 + 1e-9:
            peaks = self._peaks
        else:
            audio = self._audio
            total_frames = audio.frame_count
            sample_rate = audio.sample_rate
            start_frame = max(
                0,
                min(
                    total_frames - 1,
                    math.floor(self._view_start_seconds * sample_rate),
                ),
            )
            end_frame = max(
                start_frame + 1,
                min(
                    total_frames,
                    math.ceil(self._view_end_seconds * sample_rate),
                ),
            )
            if end_frame - start_frame <= self.DETAIL_PEAK_FRAMES:
                peaks = compute_peaks(
                    audio,
                    points=max(1, columns),
                    start_frame=start_frame,
                    end_frame=end_frame,
                )
            else:
                total = len(self._peaks)
                start_index = max(
                    0,
                    min(
                        total - 1,
                        int(
                            self._view_start_seconds
                            / self._duration
                            * total
                        ),
                    ),
                )
                end_index = max(
                    start_index + 1,
                    min(
                        total,
                        math.ceil(
                            self._view_end_seconds
                            / self._duration
                            * total
                        ),
                    ),
                )
                peaks = self._peaks[start_index:end_index]
        self._view_peaks = self._aggregate_peaks(list(peaks), columns)
        self._view_peaks_key = key
        return self._view_peaks

    def paintEvent(self, _event) -> None:
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(outer, 8.0, 8.0)
        painter.fillPath(clip, QColor(palette.drop))
        painter.setPen(QPen(QColor(palette.border), 1.0))
        painter.drawPath(clip)
        painter.save()
        painter.setClipPath(clip)

        if self._audio is None or not self._peaks:
            painter.setFont(font("card_body"))
            painter.setPen(QColor(palette.hint))
            painter.drawText(
                outer,
                Qt.AlignmentFlag.AlignCenter,
                "把音频文件拖到这里，或点击右上角选择文件",
            )
            painter.restore()
            return

        plot = self._plot_rect()
        selection_start_x = self._raw_x_for_time(self._start_seconds)
        selection_end_x = self._raw_x_for_time(self._end_seconds)
        visible_start = max(self._view_start_seconds, self._start_seconds)
        visible_end = min(self._view_end_seconds, self._end_seconds)
        if visible_end > visible_start:
            xa = self.x_for_time(visible_start)
            xb = self.x_for_time(visible_end)
            highlight = QColor(palette.accent)
            highlight.setAlpha(30)
            painter.fillRect(
                QRectF(xa, plot.top(), max(1.0, xb - xa), plot.height()),
                highlight,
            )

        mid = plot.center().y()
        painter.setPen(QPen(QColor(palette.separator), 1.0))
        painter.drawLine(
            QPointF(plot.left(), mid), QPointF(plot.right(), mid)
        )

        amplitude = plot.height() * 0.46
        scale = amplitude / self._peak_abs if self._peak_abs > 1e-7 else 0.0
        columns = max(1, int(plot.width()))
        view_peaks = self._peaks_for_view(columns)
        selected_color = QColor(palette.accent)
        dim_color = QColor(palette.secondary)
        dim_color.setAlpha(115)
        for column in range(columns):
            x = plot.left() + column
            if columns > 1:
                x = plot.left() + column * plot.width() / (columns - 1)
            if view_peaks:
                low, high = view_peaks[min(column, len(view_peaks) - 1)]
            else:
                low = high = 0.0
            y_top = mid - high * scale
            y_bottom = mid - low * scale
            if y_bottom - y_top < 1.0:
                y_top = mid - 0.5
                y_bottom = mid + 0.5
            inside = (
                selection_start_x - 0.5
                <= x
                <= selection_end_x + 0.5
            )
            painter.setPen(
                QPen(selected_color if inside else dim_color, 1.0)
            )
            painter.drawLine(QPointF(x, y_top), QPointF(x, y_bottom))

        label_font = font("small")
        metrics = QFontMetricsF(label_font)
        painter.setFont(label_font)
        painter.setPen(QColor(palette.hint))
        label_height = max(16.0, metrics.height())
        label_y = self.height() - label_height - 3.0
        painter.drawText(
            QRectF(plot.left(), label_y, plot.width() / 2.0, label_height),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            f"{self._view_start_seconds:.3f} s",
        )
        painter.drawText(
            QRectF(
                plot.left() + plot.width() / 2.0,
                label_y,
                plot.width() / 2.0,
                label_height,
            ),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{self._view_end_seconds:.3f} s",
        )

        for handle_time in (self._start_seconds, self._end_seconds):
            handle_x = self._raw_x_for_time(handle_time)
            if handle_x < plot.left() - 0.5 or handle_x > plot.right() + 0.5:
                continue
            painter.setPen(QPen(QColor(palette.accent), 2.0))
            painter.drawLine(
                QPointF(handle_x, 6.0),
                QPointF(handle_x, plot.bottom() + 3.0),
            )
            pill = QRectF(
                handle_x - self.HANDLE_WIDTH / 2.0,
                4.0,
                self.HANDLE_WIDTH,
                self.HANDLE_HEIGHT,
            )
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(palette.accent))
            painter.drawRoundedRect(pill, 7.0, 7.0)
            grip_pen = QPen(QColor(palette.accent_text), 1.5)
            grip_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(grip_pen)
            for offset in (-2.5, 2.5):
                painter.drawLine(
                    QPointF(handle_x + offset, 11.0),
                    QPointF(handle_x + offset, 21.0),
                )

        painter.restore()


class ShutterSoundDialog(QDialog):
    """独立的快门声剪辑窗口。由主窗口的原生工具入口创建。"""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        export_dir: Path | str | None = None,
        output_dir: Path | str | None = None,
        palette: Palette = LIGHT,
        preview_backend=None,
    ) -> None:
        super().__init__(parent)
        if export_dir is not None and output_dir is not None:
            raise ValueError("export_dir and output_dir are aliases; pass only one")
        chosen_dir = export_dir if export_dir is not None else output_dir
        if chosen_dir is None:
            chosen_dir = exe_dir() / CUSTOM_SOUND_DIR_NAME
        self._export_dir = Path(chosen_dir)
        self._export_dir_error: str | None = None
        try:
            self._export_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            detail = exc.strerror or type(exc).__name__
            self._export_dir_error = f"无法创建输出文件夹：{detail}"
        self._palette = palette
        self.palette = palette
        self._audio: AudioData | None = None
        self._last_dir = Path.cwd()
        self._preview_backend = preview_backend or SystemPreviewBackend()
        self._preview_playing = False
        self._preview_temp_path: Path | None = None
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._finish_preview)
        self._syncing_selection = False
        self._loading = False
        self._load_worker: _LoadWorker | None = None

        self.setWindowTitle(WINDOW_TITLE)
        self.setAcceptDrops(True)
        self._build()
        self.set_palette(palette)
        if self._export_dir_error is not None:
            message = self._export_dir_error
            QTimer.singleShot(0, lambda: self._warn(message))
        self.setFixedSize(760, self.sizeHint().height())

    # ---------- 只读属性 ----------

    @property
    def audio(self) -> AudioData | None:
        return self._audio

    @property
    def audio_path(self) -> Path | None:
        return self._audio.path if self._audio is not None else None

    @property
    def export_dir(self) -> Path:
        return self._export_dir

    @property
    def output_dir(self) -> Path:
        return self._export_dir

    @property
    def previewing(self) -> bool:
        return self._preview_playing

    @property
    def is_loading(self) -> bool:
        return self._loading

    def selection_seconds(self) -> tuple[float, float]:
        waveform = getattr(self, "waveform", None)
        if waveform is None or self._audio is None:
            return 0.0, 0.0
        return waveform.start_seconds, waveform.end_seconds

    # ---------- 搭建界面 ----------

    def _label(self, text: str, role: str, tone: str = "") -> QLabel:
        label = QLabel(text, self)
        label.setProperty("role", role)
        if tone:
            label.setProperty("tone", tone)
        return label

    def _badge_row(self, items) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        for text in items:
            badge = self._label(text, "badge")
            badge.setObjectName("toolBadgeNeutral")
            badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            row.addWidget(badge)
        row.addStretch(1)
        return row

    @staticmethod
    def _button(text: str, *, primary: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setDefault(False)
        if primary:
            button.setObjectName("primary")
        return button

    @staticmethod
    def _icon_button(tooltip: str) -> QPushButton:
        button = ShutterSoundDialog._button("")
        button.setObjectName("waveIconButton")
        button.setFixedSize(WAVE_BUTTON_PX, WAVE_BUTTON_PX)
        button.setIconSize(QSize(WAVE_ICON_PX, WAVE_ICON_PX))
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        return button

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(10)

        header = QVBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(4)
        title = self._label(WINDOW_TITLE, "page_title")
        header.addWidget(title)
        subtitle = self._label(
            "裁剪音频并转码为 Z8 自定义快门声",
            "small",
            "secondary",
        )
        header.addWidget(subtitle)

        header.addLayout(
            self._badge_row(
                (
                    "wav 格式",
                    "48 kHz",
                    "立体声",
                    "16-bit PCM",
                    "≤1.5 秒",
                    "2 ms 淡入淡出",
                    "峰值 -0.3 dBFS",
                )
            )
        )
        root.addLayout(header)

        # 合并后的导入、拖放、波形与裁剪卡片
        wave_card = Card(self)
        wave_header = QHBoxLayout()
        wave_header.setContentsMargins(0, 0, 0, 0)
        wave_header.setSpacing(10)
        wave_header.addWidget(self._label("裁剪范围", "card_title"))
        wave_header.addStretch(1)
        self.choose_button = self._button("选择文件…")
        self.choose_button.clicked.connect(self.open_file)
        wave_header.addWidget(self.choose_button)
        wave_card.body.addLayout(wave_header)

        file_info = QHBoxLayout()
        file_info.setContentsMargins(0, 0, 0, 0)
        file_info.setSpacing(8)
        self.file_name_label = self._label("", "small", "secondary")
        self._set_file_name("未选择文件")
        self.file_meta_label = self._label("", "small", "hint")
        self.file_meta_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        file_info.addWidget(self.file_name_label)
        file_info.addStretch(1)
        file_info.addWidget(
            self.file_meta_label, 0, Qt.AlignmentFlag.AlignVCenter
        )
        wave_card.body.addLayout(file_info)

        self.preview_stack = QStackedWidget(self)
        self.preview_stack.setObjectName("row")
        self.preview_stack.setFixedHeight(WaveformView.HEIGHT)

        self.empty_page = DropZone(self.preview_stack)
        self.empty_page.setFixedHeight(WaveformView.HEIGHT)
        self.empty_page.body.setContentsMargins(18, 12, 18, 12)
        self.empty_page.body.setSpacing(4)
        empty_title = self._label("把音频或视频文件拖到这里", "card_body")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_hint = self._label(
            "支持常见音频和视频文件，内置 FFmpeg 自动提取音轨",
            "small",
            "hint",
        )
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_page.body.addWidget(empty_title)
        self.empty_page.body.addWidget(empty_hint)
        self.preview_stack.addWidget(self.empty_page)

        self.loading_page = QWidget(self.preview_stack)
        self.loading_page.setObjectName("row")
        self.loading_page.setFixedHeight(WaveformView.HEIGHT)
        loading_layout = QVBoxLayout(self.loading_page)
        loading_layout.setContentsMargins(0, 0, 0, 0)
        loading_layout.setSpacing(0)
        loading_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.loading_spinner = LoadingSpinner(self._palette, self.loading_page)
        self.loading_label = self._label("正在解析音轨并生成波形…", "small", "secondary")
        self.loading_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cancel_load_button = self._button("取消")
        self.cancel_load_button.clicked.connect(self.cancel_loading)
        loading_layout.addStretch(1)
        loading_layout.addWidget(self.loading_spinner, 0, Qt.AlignmentFlag.AlignHCenter)
        loading_layout.addSpacing(8)
        loading_layout.addWidget(self.loading_label, 0, Qt.AlignmentFlag.AlignHCenter)
        loading_layout.addSpacing(10)
        loading_layout.addWidget(
            self.cancel_load_button, 0, Qt.AlignmentFlag.AlignHCenter
        )
        loading_layout.addStretch(1)
        self.preview_stack.addWidget(self.loading_page)

        self.waveform = WaveformView(self._palette, self.preview_stack)
        self.waveform.setToolTip(
            "滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽平移视图；拖拽高亮选区整体平移"
        )
        self.waveform.selection_changed.connect(self._on_waveform_selection)
        self.waveform.view_changed.connect(self._on_waveform_view_changed)
        self.preview_stack.addWidget(self.waveform)
        self.preview_stack.setCurrentWidget(self.empty_page)
        wave_card.body.addWidget(self.preview_stack)

        info_row = QHBoxLayout()
        info_row.setContentsMargins(0, 0, 0, 0)
        info_row.setSpacing(6)
        self.wave_hint_label = self._label(
            "滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽可平移视图。",
            "small",
            "hint",
        )
        self.wave_hint_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.wave_hint_label.setMinimumHeight(WAVE_BUTTON_PX)
        self.wave_hint_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.wave_hint_label.setWordWrap(False)
        info_row.addWidget(self.wave_hint_label, 1)
        self.zoom_out_button = self._icon_button("缩小波形")
        self.zoom_out_button.setEnabled(False)
        self.zoom_out_button.clicked.connect(lambda: self.waveform.zoom_out())
        self.zoom_in_button = self._icon_button("放大波形")
        self.zoom_in_button.setEnabled(False)
        self.zoom_in_button.clicked.connect(lambda: self.waveform.zoom_in())
        self.zoom_fit_button = self._icon_button("自适应显示整段波形")
        self.zoom_fit_button.setEnabled(False)
        self.zoom_fit_button.clicked.connect(lambda: self.waveform.reset_zoom())
        self.play_button = self._icon_button("播放预览")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self.toggle_preview)
        for button in (
            self.zoom_in_button,
            self.zoom_out_button,
            self.zoom_fit_button,
            self.play_button,
        ):
            info_row.addWidget(button)
        wave_card.body.addLayout(info_row)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(6)
        controls.addWidget(self._label("起点", "small", "secondary"))
        self.start_spin = self._time_spin()
        self.start_spin.valueChanged.connect(self._on_start_spin_changed)
        controls.addWidget(self.start_spin)
        self.start_unit_label = self._unit_label()
        controls.addWidget(self.start_unit_label)
        controls.addSpacing(6)
        controls.addWidget(self._label("终点", "small", "secondary"))
        self.end_spin = self._time_spin()
        self.end_spin.valueChanged.connect(self._on_end_spin_changed)
        controls.addWidget(self.end_spin)
        self.end_unit_label = self._unit_label()
        controls.addWidget(self.end_unit_label)
        controls.addStretch(1)
        wave_card.body.addLayout(controls)
        root.addWidget(wave_card)

        # 导出卡片
        export_card = Card(self)
        export_header = QHBoxLayout()
        export_header.setContentsMargins(0, 0, 0, 0)
        export_header.setSpacing(10)
        export_header.addWidget(self._label("导出设置", "card_title"))
        export_header.addStretch(1)
        export_card.body.addLayout(export_header)

        name_row = QHBoxLayout()
        name_row.setContentsMargins(0, 0, 0, 0)
        name_row.setSpacing(8)
        name_row.addWidget(self._label("文件名", "small", "secondary"))
        self.filename_edit = QLineEdit()
        self.filename_edit.setObjectName("soundName")
        self.filename_edit.setPlaceholderText("shutter_sound.wav")
        self.filename_edit.setMaxLength(MAX_FILENAME_LENGTH)
        self.filename_edit.setAcceptDrops(False)
        self.filename_edit.setEnabled(False)
        self.filename_edit.setFixedHeight(TIME_INPUT_HEIGHT)
        self.filename_edit.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        name_row.addWidget(self.filename_edit, 1)
        export_card.body.addLayout(name_row)
        root.addWidget(export_card)

        # 输出操作固定在所有卡片之外的最下方
        bottom = QWidget(self)
        bottom.setObjectName("row")
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(8)
        bottom_layout.addStretch(1)
        self.open_folder_button = self._button("打开输出文件夹")
        self.open_folder_button.clicked.connect(self._open_output_folder)
        bottom_layout.addWidget(self.open_folder_button)
        self.export_button = self._button("导出", primary=True)
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_file)
        bottom_layout.addWidget(self.export_button)
        root.addWidget(bottom)

    def _time_spin(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(self)
        spin.setObjectName("soundTime")
        spin.setDecimals(3)
        spin.setSingleStep(0.01)
        spin.setRange(0.0, 0.0)
        spin.setEnabled(False)
        spin.setKeyboardTracking(False)
        spin.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        spin.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        spin.setFixedHeight(TIME_INPUT_HEIGHT)
        spin.setMinimumWidth(112)
        return spin

    def _unit_label(self) -> QLabel:
        label = self._label("秒", "small", "secondary")
        label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        label.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return label

    # ---------- 主题 ----------

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.palette = palette
        self.setStyleSheet(stylesheet(palette))
        waveform = getattr(self, "waveform", None)
        if waveform is not None:
            waveform.set_palette(palette)
        spinner = getattr(self, "loading_spinner", None)
        if spinner is not None:
            spinner.set_palette(palette)
        self._refresh_wave_button_icons()

    def _refresh_wave_button_icons(self) -> None:
        if not hasattr(self, "play_button"):
            return
        color = self._palette.text
        self.zoom_out_button.setIcon(_make_wave_icon("zoom_out", color))
        self.zoom_in_button.setIcon(_make_wave_icon("zoom_in", color))
        self.zoom_fit_button.setIcon(_make_wave_icon("fit", color))
        if self._preview_playing:
            kind = "stop"
            label = "停止预览"
        else:
            kind = "play"
            label = "播放预览"
        self.play_button.setIcon(_make_wave_icon(kind, color))
        self.play_button.setToolTip(label)
        self.play_button.setAccessibleName(label)

    def _warn(self, message: str) -> None:
        QMessageBox.warning(self, "提示", message)

    @staticmethod
    def _duration_text(audio: AudioData | None) -> str:
        if audio is None:
            return ""
        return f"总时长 {audio.duration:.3f} 秒"

    def _set_file_name(self, text: str) -> None:
        """设置文件名标签，并让悬停提示显示完整名称，避免长文件名被裁掉。"""
        self.file_name_label.setText(text)
        self.file_name_label.setToolTip(text)

    # ---------- 打开与拖放 ----------

    def _should_load_async(self, path: Path) -> bool:
        if path.suffix.lower() in VIDEO_SUFFIXES:
            return True
        try:
            return path.stat().st_size > ASYNC_LOAD_BYTES
        except OSError:
            return False

    def _load_from_ui(self, path: Path) -> bool:
        if self._loading or self._load_worker is not None:
            self.loading_label.setText("正在解析当前文件，请稍候…")
            return False
        if self._should_load_async(path):
            return self._start_async_load(path)
        return self.load_audio(path)

    def _start_async_load(self, path: Path) -> bool:
        self.stop_preview()
        self._loading = True
        self.choose_button.setEnabled(False)
        self.play_button.setEnabled(False)
        self.export_button.setEnabled(False)
        self.start_spin.setEnabled(False)
        self.end_spin.setEnabled(False)
        self.filename_edit.setEnabled(False)
        self._update_zoom_controls()
        self._set_file_name(path.name)
        self.file_meta_label.setText("")
        self.loading_label.setText("正在解析音轨并生成波形…")
        self.preview_stack.setCurrentWidget(self.loading_page)
        self.loading_spinner.start()
        worker = _LoadWorker(path)
        self._load_worker = worker
        _ACTIVE_LOAD_WORKERS.add(worker)
        worker.delivered.connect(
            self._on_load_worker_delivered,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.finished.connect(
            self._on_load_worker_finished,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.start()
        return True

    def _cancel_async_load(self, *, restore_ui: bool = False) -> _LoadWorker | None:
        worker = self._load_worker
        self._load_worker = None
        if worker is not None:
            worker.requestInterruption()
        if self._loading:
            self._loading = False
            if hasattr(self, "loading_spinner"):
                self.loading_spinner.stop()
            if hasattr(self, "choose_button"):
                self.choose_button.setEnabled(True)
            if restore_ui:
                self._restore_loaded_ui()
        return worker

    def cancel_loading(self) -> None:
        if not self._loading and self._load_worker is None:
            return
        self.loading_label.setText("正在解析音轨并生成波形…")
        self._cancel_async_load(restore_ui=True)

    def _restore_loaded_ui(self) -> None:
        self._loading = False
        self.choose_button.setEnabled(True)
        self.loading_spinner.stop()
        self.loading_label.setText("正在解析音轨并生成波形…")
        self.file_meta_label.setText(self._duration_text(self._audio))
        if self._audio is None:
            self._set_file_name("未选择文件")
            self.filename_edit.clear()
            self.filename_edit.setEnabled(False)
            self.start_spin.setEnabled(False)
            self.end_spin.setEnabled(False)
            self.play_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.waveform.set_audio(None)
            self.preview_stack.setCurrentWidget(self.empty_page)
        else:
            self._set_file_name(self._audio.path.name)
            self.filename_edit.setEnabled(True)
            self.start_spin.setEnabled(True)
            self.end_spin.setEnabled(True)
            self.play_button.setEnabled(True)
            self.export_button.setEnabled(True)
            self.preview_stack.setCurrentWidget(self.waveform)
        self._update_zoom_controls()

    def _on_load_worker_delivered(self, payload: object) -> None:
        worker = self.sender()
        if not isinstance(worker, _LoadWorker) or worker is not self._load_worker:
            return
        self._load_worker = None
        if isinstance(payload, _LoadFailure):
            self._restore_loaded_ui()
            self._warn(f"无法打开音频或视频：{payload.exc}")
            return
        if isinstance(payload, _LoadedAudio):
            self._loading = False
            self.loading_spinner.stop()
            self.choose_button.setEnabled(True)
            self._apply_loaded_audio(payload.path, payload.audio, payload.peaks)

    def _on_load_worker_finished(self) -> None:
        worker = self.sender()
        if isinstance(worker, _LoadWorker):
            _discard_load_worker(worker)

    def _apply_loaded_audio(
        self,
        file_path: Path,
        audio: AudioData,
        peaks: list[tuple[float, float]] | None = None,
    ) -> None:
        self._loading = False
        self.loading_spinner.stop()
        self.loading_label.setText("正在解析音轨并生成波形…")
        self.choose_button.setEnabled(True)
        self._audio = audio
        self._last_dir = file_path.parent
        self.waveform.set_audio(audio, peaks)
        self.start_spin.setRange(0.0, audio.duration)
        self.end_spin.setRange(0.0, audio.duration)
        self.start_spin.setEnabled(True)
        self.end_spin.setEnabled(True)
        self._sync_selection_controls(self.waveform.start_seconds, self.waveform.end_seconds)
        self._set_file_name(file_path.name)
        self.file_meta_label.setText(self._duration_text(audio))
        self.filename_edit.setText(suggest_filename(file_path))
        self.filename_edit.setEnabled(True)
        self.play_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self.preview_stack.setCurrentWidget(self.waveform)
        self._update_zoom_controls()

    def load_audio(self, path: Path | str) -> bool:
        """同步载入音频或视频，供测试和内部调用直接使用。"""
        self._cancel_async_load(restore_ui=True)
        file_path = Path(path)
        self.stop_preview()
        self._loading = False
        self.loading_spinner.stop()
        self.choose_button.setEnabled(True)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            audio = decode_audio(file_path)
        except (AudioError, OSError, ValueError) as exc:
            self._warn(f"无法打开音频或视频：{exc}")
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self._apply_loaded_audio(file_path, audio)
        return True

    @staticmethod
    def _first_local_path(urls) -> Path | None:
        for url in urls:
            if url.isLocalFile():
                local = url.toLocalFile()
                if local:
                    return Path(local)
        return None

    def handle_drop(self, urls) -> bool:
        path = self._first_local_path(urls)
        if path is None:
            self._warn("只能拖入本地音频或视频文件。")
            return False
        return self._load_from_ui(path)

    def dragEnterEvent(self, event) -> None:
        mime = event.mimeData()
        if mime.hasUrls() and any(url.isLocalFile() for url in mime.urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        mime = event.mimeData()
        if mime.hasUrls() and any(url.isLocalFile() for url in mime.urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if self.handle_drop(event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def open_file(self) -> bool:
        filename, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "选择音频或视频文件",
            str(self._last_dir),
            AUDIO_FILE_FILTER,
        )
        if not filename:
            return False
        return self._load_from_ui(Path(filename))

    # ---------- 选区 ----------

    def _sync_selection_controls(self, start: float, end: float) -> None:
        self._syncing_selection = True
        try:
            with QSignalBlocker(self.start_spin), QSignalBlocker(self.end_spin):
                self.start_spin.setValue(start)
                self.end_spin.setValue(end)
        finally:
            self._syncing_selection = False

    def _apply_selection(self, start: float, end: float) -> tuple[float, float]:
        clamped = self.waveform.set_selection(start, end, emit=False)
        self.waveform.reveal_selection()
        self._sync_selection_controls(*clamped)
        if self._preview_playing:
            self.stop_preview()
        return clamped

    def _on_waveform_selection(self, start: float, end: float) -> None:
        self._sync_selection_controls(start, end)
        if self._preview_playing:
            self.stop_preview()

    def _on_waveform_view_changed(self, _start: float, _end: float) -> None:
        self._update_zoom_controls()

    def _update_zoom_controls(self) -> None:
        waveform = getattr(self, "waveform", None)
        if waveform is None or not hasattr(self, "zoom_in_button"):
            return
        ready = (
            not self._loading
            and self._audio is not None
            and waveform.audio is not None
        )
        self.zoom_in_button.setEnabled(ready and waveform.can_zoom_in)
        self.zoom_out_button.setEnabled(ready and waveform.can_zoom_out)
        self.zoom_fit_button.setEnabled(ready and waveform.can_zoom_out)

    def set_selection(self, start: float, end: float) -> tuple[float, float]:
        if self._audio is None:
            return 0.0, 0.0
        return self._apply_selection(start, end)

    def _on_start_spin_changed(self, value: float) -> None:
        if self._syncing_selection or self._audio is None:
            return
        end = self.waveform.end_seconds
        duration = self.waveform.duration
        min_len = min(MIN_SELECTION_SECONDS, duration)
        max_len = min(MAX_DURATION_SECONDS, duration)
        low = max(0.0, end - max_len)
        high = max(low, end - min_len)
        start = min(max(float(value), low), high)
        self._apply_selection(start, end)

    def _on_end_spin_changed(self, value: float) -> None:
        if self._syncing_selection or self._audio is None:
            return
        start = self.waveform.start_seconds
        duration = self.waveform.duration
        min_len = min(MIN_SELECTION_SECONDS, duration)
        max_len = min(MAX_DURATION_SECONDS, duration)
        low = min(duration, start + min_len)
        high = min(duration, start + max_len)
        end = min(max(float(value), low), max(low, high))
        self._apply_selection(start, end)

    # ---------- 预览 ----------

    def toggle_preview(self) -> None:
        if self._preview_playing:
            self.stop_preview()
        else:
            self.play_preview()

    def play(self) -> bool:
        return self.play_preview()

    def play_preview(self) -> bool:
        if self._audio is None:
            self._warn("请先打开音频文件。")
            return False
        if self._preview_playing:
            self.stop_preview()
        start, end = self.selection_seconds()
        try:
            clip = render_clip(self._audio, start, end)
            payload = clip.to_wav_bytes()
        except AudioError as exc:
            self._warn(f"无法生成预览：{exc}")
            return False
        self._cleanup_preview_file()
        temp_path: Path | None = None
        try:
            handle, temp_name = tempfile.mkstemp(
                prefix="z8modfusion_shutter_", suffix=".wav"
            )
            os.close(handle)
            temp_path = Path(temp_name)
            self._preview_temp_path = temp_path
            temp_path.write_bytes(payload)
        except OSError as exc:
            self._cleanup_preview_file()
            self._warn(f"无法创建预览临时文件：{exc}")
            return False
        if not self._preview_backend.play(temp_path):
            self._cleanup_preview_file()
            self._warn("无法播放预览：当前系统没有可用的音频输出方式。")
            return False
        self._preview_playing = True
        self._refresh_wave_button_icons()
        self._preview_timer.start(max(120, round(clip.duration * 1000.0) + 220))
        return True

    def stop(self) -> None:
        self.stop_preview()

    def stop_preview(self) -> None:
        self._preview_timer.stop()
        if self._preview_playing:
            self._preview_backend.stop()
        self._preview_playing = False
        if hasattr(self, "play_button"):
            self._refresh_wave_button_icons()
        self._cleanup_preview_file()

    def _finish_preview(self) -> None:
        if self._preview_playing:
            self._preview_backend.stop()
        self._preview_playing = False
        if hasattr(self, "play_button"):
            self._refresh_wave_button_icons()
        self._cleanup_preview_file()

    def _cleanup_preview_file(self) -> None:
        path = self._preview_temp_path
        self._preview_temp_path = None
        if path is None:
            return
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    # ---------- 输出文件夹与导出 ----------

    def _open_output_folder(self) -> bool:
        try:
            self._export_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            detail = exc.strerror or type(exc).__name__
            self._warn(f"无法创建输出文件夹：{detail}")
            return False
        if not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self._export_dir.resolve()))
        ):
            self._warn("无法打开输出文件夹。")
            return False
        return True

    def export_file(self) -> Path | None:
        if self._audio is None:
            self._warn("请先打开音频文件。")
            return None
        self.stop_preview()
        start, end = self.selection_seconds()
        filename = self.filename_edit.text()
        try:
            result = export_clip(
                self._audio,
                start,
                end,
                self._export_dir,
                filename,
            )
        except AudioError as exc:
            self._warn(f"导出失败：{exc}")
            return None
        QMessageBox.information(
            self, EXPORT_SUCCESS_TITLE, EXPORT_SUCCESS_TEMPLATE
        )
        return result.path

    def export(self) -> Path | None:
        return self.export_file()

    # ---------- 关闭 ----------

    def closeEvent(self, event) -> None:
        worker = self._cancel_async_load()
        self.stop_preview()
        if worker is not None:
            if worker.isRunning():
                worker.wait(5000)
            if worker.isFinished():
                _discard_load_worker(worker)
        super().closeEvent(event)
