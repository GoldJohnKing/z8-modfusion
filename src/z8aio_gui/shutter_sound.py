"""快门声剪辑窗口：波形裁剪、试听、淡入淡出、归一化与导出。

纯音频处理在 shutter_audio.py。本模块只依赖 PySide6-Essentials 的标准控件，
播放使用标准库 winsound 或系统 paplay/aplay，不依赖 QtMultimedia。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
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
    QPainter,
    QPainterPath,
    QPen,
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
    FADE_SECONDS,
    MAX_DURATION_SECONDS,
    MAX_FILENAME_LENGTH,
    MAX_FRAMES,
    MAX_PCM_BYTES,
    MIN_SELECTION_SECONDS,
    TARGET_CHANNELS,
    TARGET_PEAK_DB,
    TARGET_SAMPLE_BITS,
    TARGET_SAMPLE_RATE,
    AudioData,
    AudioError,
    ExportResult,
    RenderedClip,
    compute_peaks,
    decode_audio,
    export_clip,
    ffmpeg_version,
    find_ffmpeg_executable,
    render_clip,
    suggest_filename,
    validate_output_filename,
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
EXPORT_SUCCESS_TEMPLATE = (
    "导出完成。\n\n"
    "片段 {duration:.3f} 秒，{level}。\n\n"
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
    "FADE_SECONDS",
    "MAX_DURATION_SECONDS",
    "MAX_FILENAME_LENGTH",
    "MAX_FRAMES",
    "MAX_PCM_BYTES",
    "MIN_SELECTION_SECONDS",
    "TARGET_CHANNELS",
    "TARGET_PEAK_DB",
    "TARGET_SAMPLE_BITS",
    "TARGET_SAMPLE_RATE",
    "VIDEO_SUFFIXES",
    "WINDOW_TITLE",
    "AudioData",
    "AudioError",
    "ExportResult",
    "LoadingSpinner",
    "RenderedClip",
    "ShutterSoundDialog",
    "SystemPreviewBackend",
    "WaveformView",
    "compute_peaks",
    "decode_audio",
    "export_clip",
    "ffmpeg_version",
    "find_ffmpeg_executable",
    "render_clip",
    "suggest_filename",
    "validate_output_filename",
]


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
            )
            if self.isInterruptionRequested():
                return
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
    _ACTIVE_LOAD_WORKERS.discard(worker)
    worker.deleteLater()


class WaveformView(QWidget):
    """波形与裁剪选区。左右手柄可拖动，选区外波形变暗，选区内高亮。"""

    selection_changed = Signal(float, float)

    PAD_X = 16.0
    WAVE_TOP = 12.0
    WAVE_BOTTOM = 24.0
    HEIGHT = 164
    HANDLE_HIT_PX = 14.0
    HANDLE_WIDTH = 14.0
    HANDLE_HEIGHT = 24.0
    PEAK_POINTS = 1600

    def __init__(
        self,
        palette: Palette = LIGHT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._palette = palette
        self._audio: AudioData | None = None
        self._peaks: list[tuple[float, float]] = []
        self._duration = 0.0
        self._start_seconds = 0.0
        self._end_seconds = 0.0
        self._active_handle: str | None = None
        self._hover_handle: str | None = None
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
        if audio is None or audio.frame_count <= 0 or audio.duration <= 0:
            self._audio = None
            self._peaks = []
            self._duration = 0.0
            self._start_seconds = 0.0
            self._end_seconds = 0.0
        else:
            self._duration = audio.duration
            self._peaks = (
                list(peaks)
                if peaks is not None
                else compute_peaks(audio, self.PEAK_POINTS)
            )
            initial_end = min(MAX_DURATION_SECONDS, self._duration)
            self._start_seconds = 0.0
            self._end_seconds = initial_end
            self._start_seconds, self._end_seconds = self._clamp_selection(
                0.0, initial_end
            )
        self._active_handle = None
        self._hover_handle = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.updateGeometry()
        self.update()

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

    def set_selection(self, start: float, end: float, *, emit: bool = True) -> tuple[float, float]:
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

    def _plot_rect(self) -> QRectF:
        width = max(1.0, self.width() - 2.0 * self.PAD_X)
        height = max(1.0, self.height() - self.WAVE_TOP - self.WAVE_BOTTOM)
        return QRectF(self.PAD_X, self.WAVE_TOP, width, height)

    def x_for_time(self, seconds: float) -> float:
        plot = self._plot_rect()
        if self._duration <= 0:
            return plot.left()
        ratio = min(max(0.0, float(seconds) / self._duration), 1.0)
        return plot.left() + ratio * plot.width()

    def time_for_x(self, x: float) -> float:
        plot = self._plot_rect()
        if self._duration <= 0 or plot.width() <= 0:
            return 0.0
        ratio = min(max(0.0, (float(x) - plot.left()) / plot.width()), 1.0)
        return ratio * self._duration

    def _near_handle(self, x: float) -> str | None:
        if self._audio is None:
            return None
        start_dx = abs(x - self.x_for_time(self._start_seconds))
        end_dx = abs(x - self.x_for_time(self._end_seconds))
        candidates = []
        if start_dx <= self.HANDLE_HIT_PX:
            candidates.append((start_dx, "start"))
        if end_dx <= self.HANDLE_HIT_PX:
            candidates.append((end_dx, "end"))
        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1]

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
            new_end = max(min(self._duration, time_value), self._start_seconds + min_len)
            new_end = min(new_end, self._start_seconds + max_len)
            new_end = min(self._duration, new_end)
            if abs(new_end - self._end_seconds) > 1e-12:
                self._end_seconds = new_end
                changed = True
        if changed:
            self.update()
            self.selection_changed.emit(self._start_seconds, self._end_seconds)

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._audio is None:
            super().mousePressEvent(event)
            return
        x = event.position().x()
        near = self._near_handle(x)
        if near is not None:
            self._active_handle = near
            event.accept()
            return
        start_x = self.x_for_time(self._start_seconds)
        end_x = self.x_for_time(self._end_seconds)
        if x < start_x:
            self._active_handle = "start"
            self._update_handle_from_x("start", x)
            event.accept()
            return
        if x > end_x:
            self._active_handle = "end"
            self._update_handle_from_x("end", x)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._active_handle is not None:
            self._update_handle_from_x(self._active_handle, event.position().x())
            event.accept()
            return
        self._set_hover(self._near_handle(event.position().x()))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._active_handle is not None:
            self._active_handle = None
            self._set_hover(self._near_handle(event.position().x()))
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:
        if self._active_handle is None:
            self._set_hover(None)
        super().leaveEvent(event)

    def _set_hover(self, handle: str | None) -> None:
        if handle == self._hover_handle:
            return
        self._hover_handle = handle
        self.setCursor(
            Qt.CursorShape.SizeHorCursor
            if handle is not None
            else Qt.CursorShape.ArrowCursor
        )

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
        x1 = self.x_for_time(self._start_seconds)
        x2 = self.x_for_time(self._end_seconds)
        highlight = QColor(palette.accent)
        highlight.setAlpha(30)
        painter.fillRect(QRectF(x1, plot.top(), max(1.0, x2 - x1), plot.height()), highlight)

        mid = plot.center().y()
        painter.setPen(QPen(QColor(palette.separator), 1.0))
        painter.drawLine(QPointF(plot.left(), mid), QPointF(plot.right(), mid))

        peak_abs = 0.0
        for low, high in self._peaks:
            peak_abs = max(peak_abs, abs(low), abs(high))
        amplitude = plot.height() * 0.46
        scale = amplitude / peak_abs if peak_abs > 1e-7 else 0.0
        columns = max(1, int(plot.width()))
        selected_color = QColor(palette.accent)
        dim_color = QColor(palette.secondary)
        dim_color.setAlpha(115)
        for column in range(columns):
            x = plot.left() + column
            if columns > 1:
                x = plot.left() + column * plot.width() / (columns - 1)
            index = min(len(self._peaks) - 1, column * len(self._peaks) // columns)
            low, high = self._peaks[index]
            y_top = mid - high * scale
            y_bottom = mid - low * scale
            if y_bottom - y_top < 1.0:
                y_top = mid - 0.5
                y_bottom = mid + 0.5
            inside = x1 - 0.5 <= x <= x2 + 0.5
            painter.setPen(QPen(selected_color if inside else dim_color, 1.0))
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
            "0.000 s",
        )
        painter.drawText(
            QRectF(plot.left() + plot.width() / 2.0, label_y, plot.width() / 2.0, label_height),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"{self._duration:.3f} s",
        )

        for handle_x in (x1, x2):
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
        self.setMinimumWidth(720)
        self._build()
        self.set_palette(palette)
        if self._export_dir_error is not None:
            self._set_status(self._export_dir_error, "bad")
        self.resize(760, self.sizeHint().height())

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
        self.file_name_label = self._label("未选择文件", "small", "secondary")
        self.file_meta_label = self._label("", "small", "hint")
        file_info.addWidget(self.file_name_label)
        file_info.addWidget(self.file_meta_label)
        file_info.addStretch(1)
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
        self.waveform.selection_changed.connect(self._on_waveform_selection)
        self.preview_stack.addWidget(self.waveform)
        self.preview_stack.setCurrentWidget(self.empty_page)
        wave_card.body.addWidget(self.preview_stack)

        info_row = QHBoxLayout()
        info_row.setContentsMargins(0, 0, 0, 0)
        info_row.setSpacing(8)
        wave_hint = self._label(
            "拖动波形两端的蓝色手柄调整起点和终点，所选片段最长 1.500 秒。",
            "small",
            "hint",
        )
        wave_hint.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        wave_hint.setWordWrap(True)
        info_row.addWidget(wave_hint, 1)
        self.duration_label = self._label(
            f"已选 0.000 / {MAX_DURATION_SECONDS:.3f} 秒", "small", "secondary"
        )
        info_row.addWidget(self.duration_label, 0, Qt.AlignmentFlag.AlignVCenter)
        wave_card.body.addLayout(info_row)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(8)
        controls.addWidget(self._label("起点", "small", "secondary"))
        self.start_spin = self._time_spin()
        self.start_spin.valueChanged.connect(self._on_start_spin_changed)
        controls.addWidget(self.start_spin)
        controls.addSpacing(6)
        controls.addWidget(self._label("终点", "small", "secondary"))
        self.end_spin = self._time_spin()
        self.end_spin.valueChanged.connect(self._on_end_spin_changed)
        controls.addWidget(self.end_spin)
        controls.addStretch(1)
        self.play_button = self._button("播放预览")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self.toggle_preview)
        controls.addWidget(self.play_button)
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
        name_row.addWidget(self.filename_edit, 1)
        export_card.body.addLayout(name_row)
        root.addWidget(export_card)

        # 输出操作固定在所有卡片之外的最下方
        bottom = QWidget(self)
        bottom.setObjectName("row")
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(8)
        self.status_label = self._label("", "small", "hint")
        self.status_label.setWordWrap(True)
        self.status_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        bottom_layout.addWidget(self.status_label, 1)
        self.open_folder_button = self._button("打开输出文件夹")
        self.open_folder_button.clicked.connect(self._open_output_folder)
        bottom_layout.addWidget(self.open_folder_button)
        self.export_button = self._button("导出 WAV", primary=True)
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_file)
        bottom_layout.addWidget(self.export_button)
        root.addWidget(bottom)

    def _time_spin(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(self)
        spin.setObjectName("soundTime")
        spin.setDecimals(3)
        spin.setSingleStep(0.01)
        spin.setSuffix(" 秒")
        spin.setRange(0.0, 0.0)
        spin.setEnabled(False)
        spin.setKeyboardTracking(False)
        spin.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        spin.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        spin.setMinimumWidth(112)
        return spin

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

    # ---------- 状态行 ----------

    def _set_status(self, text: str, tone: str = "hint") -> None:
        self.status_label.setText(text)
        self.status_label.setProperty("tone", tone)
        style = self.status_label.style()
        style.unpolish(self.status_label)
        style.polish(self.status_label)
        self.status_label.update()

    # ---------- 打开与拖放 ----------

    @staticmethod
    def _empty_file_hint() -> str:
        return "支持常见音频和视频文件，内置 FFmpeg 自动提取音轨"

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
        self.file_name_label.setText(path.name)
        self.file_meta_label.setText("")
        self.loading_label.setText("正在解析音轨并生成波形…")
        self.preview_stack.setCurrentWidget(self.loading_page)
        self.loading_spinner.start()
        self._set_status("", "hint")
        worker = _LoadWorker(path)
        self._load_worker = worker
        _ACTIVE_LOAD_WORKERS.add(worker)
        worker.delivered.connect(
            lambda payload, w=worker: self._on_async_load_finished(w, payload)
        )
        worker.finished.connect(lambda w=worker: _discard_load_worker(w))
        worker.start()
        return True

    def _cancel_async_load(
        self,
        *,
        restore_ui: bool = False,
        message: str | None = None,
    ) -> None:
        worker = self._load_worker
        self._load_worker = None
        if worker is not None:
            try:
                worker.delivered.disconnect()
            except (RuntimeError, TypeError):
                pass
            worker.requestInterruption()
        if self._loading:
            self._loading = False
            if hasattr(self, "loading_spinner"):
                self.loading_spinner.stop()
            if hasattr(self, "choose_button"):
                self.choose_button.setEnabled(True)
            if restore_ui:
                self._restore_loaded_ui()
            if message is not None:
                self._set_status(message, "hint")

    def cancel_loading(self) -> None:
        if not self._loading and self._load_worker is None:
            return
        self.loading_label.setText("正在解析音轨并生成波形…")
        self._cancel_async_load(restore_ui=True, message="已取消载入。")

    def _restore_loaded_ui(self) -> None:
        self._loading = False
        self.choose_button.setEnabled(True)
        self.loading_spinner.stop()
        self.loading_label.setText("正在解析音轨并生成波形…")
        self.file_meta_label.setText(
            self._audio.metadata_text if self._audio is not None else ""
        )
        if self._audio is None:
            self.file_name_label.setText("未选择文件")
            self.filename_edit.clear()
            self.filename_edit.setEnabled(False)
            self.start_spin.setEnabled(False)
            self.end_spin.setEnabled(False)
            self.play_button.setEnabled(False)
            self.export_button.setEnabled(False)
            self.waveform.set_audio(None)
            self.preview_stack.setCurrentWidget(self.empty_page)
        else:
            self.file_name_label.setText(self._audio.path.name)
            self.filename_edit.setEnabled(True)
            self.start_spin.setEnabled(True)
            self.end_spin.setEnabled(True)
            self.play_button.setEnabled(True)
            self.export_button.setEnabled(True)
            self.preview_stack.setCurrentWidget(self.waveform)

    def _on_async_load_finished(self, worker: _LoadWorker, payload: object) -> None:
        if worker is not self._load_worker:
            return
        self._load_worker = None
        if isinstance(payload, _LoadFailure):
            self._restore_loaded_ui()
            self._set_status(f"无法打开音频或视频：{payload.exc}", "bad")
            return
        if isinstance(payload, _LoadedAudio):
            self._loading = False
            self.loading_spinner.stop()
            self.choose_button.setEnabled(True)
            self._apply_loaded_audio(payload.path, payload.audio, payload.peaks)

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
        self.file_name_label.setText(file_path.name)
        self.file_meta_label.setText(audio.metadata_text)
        self.filename_edit.setText(suggest_filename(file_path))
        self.filename_edit.setEnabled(True)
        self.play_button.setEnabled(True)
        self.export_button.setEnabled(True)
        self.preview_stack.setCurrentWidget(self.waveform)
        if audio.duration > MAX_DURATION_SECONDS:
            self._set_status(
                f"已载入 {audio.duration:.3f} 秒音频，默认选取开头 "
                f"{MAX_DURATION_SECONDS:.3f} 秒；请拖动起止手柄选择需要的片段。",
                "hint",
            )
        else:
            self._set_status(f"已载入音频，当前选中完整片段（{audio.duration:.3f} 秒）。", "hint")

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
            self._set_status(f"无法打开音频或视频：{exc}", "bad")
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
            self._set_status("只能拖入本地音频或视频文件。", "bad")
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
        self.duration_label.setText(
            f"已选 {max(0.0, end - start):.3f} / {MAX_DURATION_SECONDS:.3f} 秒"
        )

    def _apply_selection(self, start: float, end: float) -> tuple[float, float]:
        clamped = self.waveform.set_selection(start, end, emit=False)
        self._sync_selection_controls(*clamped)
        if self._preview_playing:
            self.stop_preview()
        return clamped

    def _on_waveform_selection(self, start: float, end: float) -> None:
        self._sync_selection_controls(start, end)
        if self._preview_playing:
            self.stop_preview()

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
            self._set_status("请先打开音频文件。", "bad")
            return False
        if self._preview_playing:
            self.stop_preview()
        start, end = self.selection_seconds()
        try:
            clip = render_clip(self._audio, start, end)
            payload = clip.to_wav_bytes()
        except AudioError as exc:
            self._set_status(f"无法生成预览：{exc}", "bad")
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
            self._set_status(f"无法创建预览临时文件：{exc}", "bad")
            return False
        if not self._preview_backend.play(temp_path):
            self._cleanup_preview_file()
            self._set_status(
                "无法播放预览：当前系统没有可用的音频输出方式。", "bad"
            )
            return False
        self._preview_playing = True
        self.play_button.setText("停止预览")
        self._preview_timer.start(max(120, round(clip.duration * 1000.0) + 220))
        self._set_status("正在播放预览，效果与导出一致。", "hint")
        return True

    def stop(self) -> None:
        self.stop_preview()

    def stop_preview(self) -> None:
        self._preview_timer.stop()
        if self._preview_playing:
            self._preview_backend.stop()
        self._preview_playing = False
        if hasattr(self, "play_button"):
            self.play_button.setText("播放预览")
        self._cleanup_preview_file()

    def _finish_preview(self) -> None:
        was_playing = self._preview_playing
        if was_playing:
            self._preview_backend.stop()
        self._preview_playing = False
        if hasattr(self, "play_button"):
            self.play_button.setText("播放预览")
        self._cleanup_preview_file()
        if was_playing:
            self._set_status("预览播放结束。", "hint")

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
            self._set_status(f"无法创建输出文件夹：{detail}", "bad")
            return False
        if not QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(self._export_dir.resolve()))
        ):
            self._set_status("无法打开输出文件夹。", "bad")
            return False
        return True

    def export_file(self) -> Path | None:
        if self._audio is None:
            self._set_status("请先打开音频文件。", "bad")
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
            self._set_status(f"导出失败：{exc}", "bad")
            return None
        if result.clip.peak_db is None:
            level = "片段为静音"
        else:
            level = f"增益 {result.clip.gain_db:+.2f} dB，峰值 {result.clip.peak_db:.2f} dBFS"
        message = EXPORT_SUCCESS_TEMPLATE.format(
            duration=result.clip.duration,
            level=level,
        )
        self._set_status(f"已导出：{result.path.name}", "ok")
        QMessageBox.information(self, EXPORT_SUCCESS_TITLE, message)
        return result.path

    def export(self) -> Path | None:
        return self.export_file()

    # ---------- 关闭 ----------

    def closeEvent(self, event) -> None:
        self._cancel_async_load()
        self.stop_preview()
        super().closeEvent(event)
