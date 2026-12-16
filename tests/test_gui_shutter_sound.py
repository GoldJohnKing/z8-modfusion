"""快门声剪辑窗口测试（z8aio_gui.shutter_sound，基于 PySide6 offscreen）。"""

from __future__ import annotations

import io
import math
import os
import shutil
import struct
import sys
import threading
import time
import warnings
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6.QtWidgets", reason="需要 PySide6（构建环境依赖）")

from PySide6.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMessageBox,
    QPushButton,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from z8aio_gui import shutter_sound, theme
from z8aio_gui.shutter_audio import TARGET_SAMPLE_RATE
from z8aio_gui.shutter_sound import ShutterSoundDialog, WaveformView
from z8aio_gui.widgets import Card


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _cleanup_qt_widgets():
    yield
    app = QApplication.instance()
    if app is None:
        return
    for widget in list(app.topLevelWidgets()):
        try:
            widget.close()
            widget.deleteLater()
        except RuntimeError:
            pass
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def _write_wav(
    path: Path,
    duration: float = 3.0,
    *,
    rate: int = 44100,
    channels: int = 1,
    amp: float = 0.4,
    freq: float = 440.0,
) -> Path:
    frames = round(duration * rate)
    raw = bytearray()
    for i in range(frames):
        value = round(amp * math.sin(2.0 * math.pi * freq * i / rate) * 32767)
        for _ in range(channels):
            raw.extend(struct.pack("<h", value))
    block_align = channels * 2
    fmt = struct.pack("<HHIIHH", 1, channels, rate, rate * block_align, block_align, 16)
    riff_size = 4 + 8 + len(fmt) + 8 + len(raw)
    path.write_bytes(
        b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
        + b"fmt " + struct.pack("<I", len(fmt)) + fmt
        + b"data" + struct.pack("<I", len(raw)) + bytes(raw)
    )
    return path


def _drop(widget, urls):
    mime = QMimeData()
    mime.setUrls(urls)
    point = QPoint(10, 10)
    buttons = (Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        enter = QDragEnterEvent(point, Qt.DropAction.CopyAction, mime, *buttons)
        QApplication.sendEvent(widget, enter)
        drop = QDropEvent(point, Qt.DropAction.CopyAction, mime, *buttons)
    QApplication.sendEvent(widget, drop)
    return enter.isAccepted(), drop.isAccepted()


class _FakeBackend:
    def __init__(self, play_ok=True):
        self.play_ok = play_ok
        self.played: list[Path] = []
        self.played_bytes: list[bytes] = []
        self.stop_calls = 0

    def play(self, path: Path) -> bool:
        self.played.append(Path(path))
        self.played_bytes.append(Path(path).read_bytes())
        return self.play_ok

    def stop(self) -> None:
        self.stop_calls += 1


class _FakeDesktop:
    def __init__(self, ok=True):
        self.ok = ok
        self.urls = []

    def openUrl(self, url):
        self.urls.append(url)
        return self.ok


class _FakeMessageBox:
    StandardButton = QMessageBox.StandardButton

    def __init__(self):
        self.info = []
        self.warnings = []
        self.errors = []

    def information(self, _parent, title, text, *_args, **_kwargs):
        self.info.append((title, text))

    def warning(self, _parent, title, text, *_args, **_kwargs):
        self.warnings.append((title, text))

    def critical(self, _parent, title, text, *_args, **_kwargs):
        self.errors.append((title, text))


def test_waveform_selection_clamps_and_emits_signal(qapp):
    # 用内存构造的 AudioData 不依赖磁盘文件
    import array

    from z8aio_gui.shutter_audio import AudioData

    audio = AudioData(
        Path("fake.wav"),
        48000,
        (array.array("f", [0.0]) * 144000,),
        16,
        "PCM",
    )
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, 190)
    emitted: list[tuple[float, float]] = []
    view.selection_changed.connect(lambda a, b: emitted.append((a, b)))
    try:
        assert view.start_seconds == 0.0
        assert view.end_seconds == 0.0
        view.set_audio(audio)
        assert view.duration == pytest.approx(3.0)
        assert (view.start_seconds, view.end_seconds) == (0.0, 1.5)
        assert emitted == []

        view.set_selection(1.0, 2.0)
        assert (view.start_seconds, view.end_seconds) == pytest.approx((1.0, 2.0))
        assert emitted[-1] == pytest.approx((1.0, 2.0))

        view.set_selection(1.0, 3.5)
        assert (view.start_seconds, view.end_seconds) == pytest.approx((1.0, 2.5))

        view.set_selection(-1.0, 0.25)
        assert (view.start_seconds, view.end_seconds) == pytest.approx((0.0, 0.25))

        view.set_selection(1.0, 1.001)
        assert view.end_seconds - view.start_seconds == pytest.approx(0.01, abs=1e-9)

        view.set_selection(2.995, 3.0)
        assert (view.start_seconds, view.end_seconds) == pytest.approx((2.99, 3.0))

        view.set_audio(None)
        assert (view.start_seconds, view.end_seconds) == (0.0, 0.0)
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_waveform_drag_handles_updates_selection_and_highlights(qapp):
    import array

    from z8aio_gui.shutter_audio import AudioData

    samples = array.array("f", (0.4 * math.sin(i / 15.0) for i in range(48000 * 3)))
    audio = AudioData(Path("fake.wav"), 48000, (samples,), 16, "PCM")
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, 190)
    view.set_audio(audio)
    view.set_selection(0.5, 1.2)
    view.show()
    qapp.processEvents()
    try:
        before = view.grab().toImage()
        accent = QColor(theme.LIGHT.accent).rgb()
        accent_pixels = sum(
            1
            for y in range(before.height())
            for x in range(before.width())
            if before.pixel(x, y) == accent
        )
        assert accent_pixels > 20

        y = 90
        end_x = round(view.x_for_time(1.2))
        target_x = round(view.x_for_time(1.8))
        QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=QPoint(end_x, y))
        QTest.mouseMove(view, QPoint(target_x, y))
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=QPoint(target_x, y))
        qapp.processEvents()
        assert view.start_seconds == pytest.approx(0.5, abs=0.02)
        assert view.end_seconds == pytest.approx(1.8, abs=0.06)

        after = view.grab().toImage()
        assert before != after

        # 起点手柄向左拖到 0，但最长 1.5 秒，所以起点最多只能到 0.3 附近。
        start_x = round(view.x_for_time(0.5))
        target_start_x = round(view.x_for_time(0.0))
        QTest.mousePress(view, Qt.MouseButton.LeftButton, pos=QPoint(start_x, y))
        QTest.mouseMove(view, QPoint(target_start_x, y))
        QTest.mouseRelease(view, Qt.MouseButton.LeftButton, pos=QPoint(target_start_x, y))
        qapp.processEvents()
        assert view.end_seconds == pytest.approx(1.8, abs=0.06)
        assert view.start_seconds == pytest.approx(0.3, abs=0.06)
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_dialog_loads_audio_export_popup_and_theme(tmp_path, qapp, monkeypatch):
    source = _write_wav(tmp_path / "My Source.WAV", 2.0, rate=44100, channels=1)
    export_dir = tmp_path / "CUSTOM_SOUND"
    box = _FakeMessageBox()
    monkeypatch.setattr(shutter_sound, "QMessageBox", box)

    dialog = ShutterSoundDialog(export_dir=export_dir, palette=theme.LIGHT)
    dialog.show()
    assert dialog.minimumSize() == dialog.maximumSize() == dialog.size()
    qapp.processEvents()
    assert dialog.width() == 760
    try:
        assert dialog.windowTitle() == "快门声剪辑工具"
        assert dialog.export_dir == export_dir
        assert dialog.output_dir == export_dir
        # 窗口启动时就创建目标文件夹，打开按钮始终可用
        assert export_dir.is_dir()
        assert dialog.palette is theme.LIGHT
        assert dialog.audio is None
        assert not dialog.play_button.isEnabled()
        assert not dialog.export_button.isEnabled()
        assert not dialog.start_spin.isEnabled()
        assert dialog.open_folder_button.text() == "打开输出文件夹"
        assert dialog.open_folder_button.isEnabled() is True
        assert dialog.export_button.text() == "导出"
        assert not hasattr(dialog, "destination_label")
        assert not hasattr(dialog, "duration_label")
        assert not hasattr(dialog, "status_label")
        wave_buttons = (
            dialog.zoom_out_button,
            dialog.zoom_in_button,
            dialog.zoom_fit_button,
            dialog.play_button,
        )
        for button in wave_buttons:
            assert button.text() == ""
            assert not button.icon().isNull()
            assert button.iconSize().width() == shutter_sound.WAVE_ICON_PX
            assert button.iconSize().height() == shutter_sound.WAVE_ICON_PX
            assert button.width() == shutter_sound.WAVE_BUTTON_PX
            assert button.height() == shutter_sound.WAVE_BUTTON_PX
        assert len({button.y() for button in wave_buttons}) == 1
        assert (
            dialog.zoom_in_button.x()
            < dialog.zoom_out_button.x()
            < dialog.zoom_fit_button.x()
            < dialog.play_button.x()
        )
        # 四个图标按钮与操作提示同一行，提示文本行高与按钮一致。
        assert all(
            button.y() == dialog.wave_hint_label.y() for button in wave_buttons
        )
        assert dialog.wave_hint_label.height() == shutter_sound.WAVE_BUTTON_PX
        assert dialog.wave_hint_label.text() == (
            "滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽可平移视图。"
        )
        # 起点、终点的“秒”是独立标签，不可编辑也不可选中。
        for spin, unit in (
            (dialog.start_spin, dialog.start_unit_label),
            (dialog.end_spin, dialog.end_unit_label),
        ):
            assert spin.suffix() == ""
            assert "秒" not in spin.text()
            assert unit.text() == "秒"
            assert (
                unit.textInteractionFlags()
                == Qt.TextInteractionFlag.NoTextInteraction
            )
            assert unit.focusPolicy() == Qt.FocusPolicy.NoFocus
            assert spin.height() == shutter_sound.TIME_INPUT_HEIGHT
        assert dialog.filename_edit.height() == dialog.start_spin.height()
        assert dialog.filename_edit.height() == dialog.end_spin.height()
        assert dialog.play_button.toolTip() == "播放预览"
        assert dialog.zoom_in_button.toolTip() == "放大波形"
        assert dialog.zoom_out_button.toolTip() == "缩小波形"
        assert dialog.zoom_fit_button.toolTip() == "自适应显示整段波形"
        for button in dialog.findChildren(QPushButton):
            assert button.autoDefault() is False
            assert button.isDefault() is False

        # 两个导出操作按钮在所有卡片之外，且“打开输出文件夹”在“导出”左侧
        assert dialog.open_folder_button.x() < dialog.export_button.x()
        for button in (dialog.open_folder_button, dialog.export_button):
            node = button
            while node is not None:
                assert not isinstance(node, Card)
                if node is dialog:
                    break
                node = node.parentWidget()
            assert node is dialog

        # 页首标签单行、全部中性样式，副标题不再重复标签内容，导出路径不显示在界面
        badge_labels = [
            label
            for label in dialog.findChildren(QLabel)
            if label.objectName() in ("toolBadgeAccent", "toolBadgeNeutral")
        ]
        badge_texts = [label.text() for label in badge_labels]
        assert badge_texts == [
            "wav 格式",
            "48 kHz",
            "立体声",
            "16-bit PCM",
            "≤1.5 秒",
            "2 ms 淡入淡出",
            "峰值 -0.3 dBFS",
        ]
        assert all(label.objectName() == "toolBadgeNeutral" for label in badge_labels)
        assert len({label.y() for label in badge_labels}) == 1
        assert max(label.x() + label.width() for label in badge_labels) <= dialog.width() - 24
        all_texts = [label.text() for label in dialog.findChildren(QLabel)]
        assert "裁剪音频并转码为 Z8 自定义快门声" in all_texts
        assert "滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽可平移视图。" in all_texts
        assert not any("手柄" in text or "高亮" in text for text in all_texts)
        assert not any("已选 " in text or "已选时长" in text for text in all_texts)
        assert not any("：48 kHz" in text for text in all_texts)
        assert not any("导出位置" in text for text in all_texts)
        assert not any(str(export_dir) in text for text in all_texts)
        assert not any("添加 2 ms" in text for text in all_texts)
        assert dialog.preview_stack.currentWidget() is dialog.empty_page

        assert dialog.handle_drop([QUrl.fromLocalFile(str(source))]) is True
        assert dialog.audio is not None
        assert dialog.audio_path == source
        assert dialog.file_name_label.text() == source.name
        assert dialog.preview_stack.currentWidget() is dialog.waveform
        assert dialog.file_meta_label.text() == "总时长 2.000 秒"
        qapp.processEvents()
        meta_right = dialog.file_meta_label.mapTo(
            dialog, QPoint(dialog.file_meta_label.width(), 0)
        ).x()
        choose_right = dialog.choose_button.mapTo(
            dialog, QPoint(dialog.choose_button.width(), 0)
        ).x()
        assert abs(meta_right - choose_right) <= 2
        assert dialog.file_meta_label.mapTo(dialog, QPoint(0, 0)).x() > (
            dialog.file_name_label.mapTo(dialog, QPoint(0, 0)).x()
            + dialog.file_name_label.width()
            + 100
        )
        assert dialog.file_meta_label.alignment() & Qt.AlignmentFlag.AlignRight
        assert "44.1 kHz" not in dialog.file_meta_label.text()
        assert "单声道" not in dialog.file_meta_label.text()
        assert "16-bit" not in dialog.file_meta_label.text()
        assert dialog.filename_edit.text() == "My Source.wav"
        assert dialog.play_button.isEnabled() and dialog.export_button.isEnabled()
        assert dialog.start_spin.isEnabled() and dialog.end_spin.isEnabled()
        assert dialog.selection_seconds() == pytest.approx((0.0, 1.5))
        assert dialog.start_spin.maximum() == pytest.approx(2.0)
        assert dialog.end_spin.maximum() == pytest.approx(2.0)

        # 通过时间框修改选区，最长 1.5 秒约束在两个方向都生效。
        dialog.end_spin.setValue(1.4)
        assert dialog.selection_seconds() == pytest.approx((0.0, 1.4))
        dialog.start_spin.setValue(0.5)
        assert dialog.selection_seconds() == pytest.approx((0.5, 1.4))
        dialog.start_spin.setValue(0.0)
        assert dialog.selection_seconds() == pytest.approx((0.0, 1.4))
        dialog.start_spin.setValue(0.2)
        dialog.end_spin.setValue(2.0)
        assert dialog.selection_seconds() == pytest.approx((0.2, 1.7))
        dialog.start_spin.setValue(0.0)
        assert dialog.selection_seconds() == pytest.approx((0.2, 1.7))

        # 文件夹被删掉后，点击“打开输出文件夹”会重新创建并交给系统打开
        desktop = _FakeDesktop()
        monkeypatch.setattr(shutter_sound, "QDesktopServices", desktop)
        shutil.rmtree(export_dir)
        assert not export_dir.exists()
        dialog.open_folder_button.click()
        qapp.processEvents()
        assert export_dir.is_dir()
        assert desktop.urls == [QUrl.fromLocalFile(str(export_dir.resolve()))]

        dialog.filename_edit.setText("My Click.wav")
        path = dialog.export_file()
        assert path == export_dir / "My Click.wav"
        assert path.is_file()
        assert [p for p in export_dir.iterdir() if p.name.endswith(".tmp")] == []
        assert len(box.info) == 1
        title, text = box.info[0]
        assert title == "导出完成"
        assert str(path) not in text
        assert str(export_dir) not in text
        assert "已导出到：" not in text
        assert "CUSTOM_SOUND" in text
        assert "复制" in text and "存储卡根目录" in text
        assert "片段" not in text and "增益" not in text and "峰值" not in text
        assert "dB" not in text

        with wave.open(io.BytesIO(path.read_bytes()), "rb") as w:
            assert w.getnchannels() == 2
            assert w.getsampwidth() == 2
            assert w.getframerate() == TARGET_SAMPLE_RATE
            assert w.getnframes() == round(1.5 * TARGET_SAMPLE_RATE)

        # 非法文件名不弹成功框，写出失败由提示框说明。
        before_count = len(box.info)
        dialog.filename_edit.setText("bad/name.wav")
        assert dialog.export_file() is None
        assert len(box.info) == before_count
        assert any("导出失败" in text for _title, text in box.warnings)
        assert all(str(export_dir) not in text for _title, text in box.warnings)
        assert not (export_dir / "bad").exists()

        # 主题切换同步更新窗口样式和波形配色。
        dialog.set_palette(theme.DARK)
        assert dialog.palette is theme.DARK
        assert dialog._palette is theme.DARK
        assert theme.DARK.window in dialog.styleSheet()
        assert dialog.waveform._palette is theme.DARK
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_dialog_real_drop_events_and_non_local_rejection(tmp_path, qapp, monkeypatch):
    source = _write_wav(tmp_path / "drop.wav", 0.5, rate=48000, channels=2)
    box = _FakeMessageBox()
    monkeypatch.setattr(shutter_sound, "QMessageBox", box)
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    dialog.show()
    qapp.processEvents()
    try:
        accepted, dropped = _drop(dialog, [QUrl("https://example.com/a.wav")])
        assert not accepted and not dropped
        assert dialog.audio is None
        assert dialog.handle_drop([QUrl("https://example.com/a.wav")]) is False
        assert any("本地" in text for _title, text in box.warnings)

        accepted, dropped = _drop(dialog, [QUrl.fromLocalFile(str(source))])
        assert accepted and dropped
        assert dialog.audio is not None
        assert dialog.audio_path == source
        assert dialog.selection_seconds() == pytest.approx((0.0, 0.5))
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_dialog_open_file_and_load_error_keeps_previous_audio(tmp_path, qapp, monkeypatch):
    good = _write_wav(tmp_path / "good.wav", 1.0, rate=48000, channels=1)
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"broken audio bytes")

    class _FakeDialog:
        @staticmethod
        def getOpenFileName(*_args, **_kwargs):
            return str(good), "WAV 音频 (*.wav)"

    monkeypatch.setattr(shutter_sound, "QFileDialog", _FakeDialog)
    box = _FakeMessageBox()
    monkeypatch.setattr(shutter_sound, "QMessageBox", box)
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    try:
        dialog.open_file()
        assert dialog.audio_path == good
        assert dialog.selection_seconds() == pytest.approx((0.0, 1.0))

        assert dialog.load_audio(bad) is False
        assert dialog.audio_path == good
        assert any("无法打开音频" in text for _title, text in box.warnings)
        assert dialog.load_audio(tmp_path / "missing.wav") is False
        assert sum("无法打开音频" in text for _title, text in box.warnings) == 2
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_dialog_preview_uses_backend_stops_and_cleans_temp(tmp_path, qapp):
    source = _write_wav(tmp_path / "preview.wav", 1.2, rate=48000, channels=2, amp=0.2)
    backend = _FakeBackend()
    dialog = ShutterSoundDialog(
        export_dir=tmp_path / "out",
        palette=theme.LIGHT,
        preview_backend=backend,
    )
    dialog.show()
    qapp.processEvents()
    temp_path: Path | None = None
    try:
        assert dialog.load_audio(source) is True
        dialog.set_selection(0.2, 0.7)
        assert dialog.play() is True
        assert dialog.previewing is True
        assert dialog.play_button.toolTip() == "停止预览"
        assert dialog.play_button.accessibleName() == "停止预览"
        assert len(backend.played) == 1
        temp_path = backend.played[0]
        assert temp_path.suffix == ".wav"
        payload = backend.played_bytes[0]
        with wave.open(io.BytesIO(payload), "rb") as w:
            assert w.getnchannels() == 2
            assert w.getframerate() == TARGET_SAMPLE_RATE
            assert w.getnframes() == round(0.5 * TARGET_SAMPLE_RATE)
        # 首帧和末帧是静音
        frames = struct.unpack("<" + "h" * (w.getnframes() * 2), w.readframes(w.getnframes()))
        assert frames[0] == 0 and frames[1] == 0 and frames[-1] == 0 and frames[-2] == 0

        # 改变选区会停止预览并恢复播放图标。
        dialog.set_selection(0.3, 0.8)
        assert dialog.previewing is False
        assert backend.stop_calls >= 1
        assert dialog.play_button.toolTip() == "播放预览"

        assert dialog.play() is True
        temp_path = backend.played[-1]
        dialog.stop_preview()
        assert dialog.previewing is False
        assert backend.stop_calls >= 2
        assert dialog.play_button.toolTip() == "播放预览"

        # 失败的播放后端用提示框说明。
        failing = _FakeBackend(play_ok=False)
        box = _FakeMessageBox()
        old_box = shutter_sound.QMessageBox
        shutter_sound.QMessageBox = box
        dialog2 = ShutterSoundDialog(
            export_dir=tmp_path / "out", palette=theme.LIGHT, preview_backend=failing
        )
        try:
            dialog2.load_audio(source)
            assert dialog2.play() is False
            assert dialog2.previewing is False
            assert any("无法播放预览" in text for _title, text in box.warnings)
        finally:
            shutter_sound.QMessageBox = old_box
            dialog2.close()
            dialog2.deleteLater()

        # 关闭窗口时停止正在播放的预览。
        assert dialog.play() is True
        dialog.close()
        assert backend.stop_calls >= 3
        assert dialog.previewing is False
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_dialog_export_without_audio_shows_error(tmp_path, qapp):
    box = _FakeMessageBox()
    old = shutter_sound.QMessageBox
    shutter_sound.QMessageBox = box
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    try:
        assert dialog.export_file() is None
        assert not box.info
        assert any("请先打开音频文件" in text for _title, text in box.warnings)
        assert (tmp_path / "out").is_dir()
        assert dialog.open_folder_button.isEnabled() is True
    finally:
        shutter_sound.QMessageBox = old
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_file_filter_accepts_common_audio_and_video_formats():
    assert "*.wav" in shutter_sound.AUDIO_FILE_FILTER
    assert "*.mp3" in shutter_sound.AUDIO_FILE_FILTER
    assert "*.flac" in shutter_sound.AUDIO_FILE_FILTER
    assert "*.m4a" in shutter_sound.AUDIO_FILE_FILTER
    assert "*.mp4" in shutter_sound.AUDIO_FILE_FILTER
    assert "*.mov" in shutter_sound.AUDIO_FILE_FILTER
    assert "*.mkv" in shutter_sound.AUDIO_FILE_FILTER


def test_open_output_folder_failure_and_missing_nested_dir(tmp_path, qapp, monkeypatch):
    target = tmp_path / "nested" / "CUSTOM_SOUND"
    box = _FakeMessageBox()
    monkeypatch.setattr(shutter_sound, "QMessageBox", box)
    dialog = ShutterSoundDialog(export_dir=target, palette=theme.LIGHT)
    try:
        assert target.is_dir()
        desktop = _FakeDesktop(ok=False)
        monkeypatch.setattr(shutter_sound, "QDesktopServices", desktop)
        assert dialog._open_output_folder() is False
        assert any("无法打开输出文件夹" in text for _title, text in box.warnings)
        assert all(str(target) not in text for _title, text in box.warnings)
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_async_load_shows_animated_spinner_and_blocks_second_import(
    tmp_path, qapp, monkeypatch
):
    source = _write_wav(tmp_path / "source.wav", 0.4, rate=48000, channels=2)
    audio = shutter_sound.decode_audio(source)
    video = tmp_path / "很长的视频文件名_用来确认固定宽度窗口里的文件名被截断后仍能通过悬停提示看完整.mp4"
    video.write_bytes(b"fake video bytes")
    started = threading.Event()
    release = threading.Event()

    def fake_decode(path, *, should_cancel=None, peak_points=None):
        started.set()
        while not release.is_set():
            if should_cancel and should_cancel():
                raise shutter_sound.AudioError("操作已取消")
            time.sleep(0.01)
        return audio

    monkeypatch.setattr(shutter_sound, "decode_audio", fake_decode)
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    dialog.show()
    qapp.processEvents()
    try:
        assert dialog.handle_drop([QUrl.fromLocalFile(str(video))]) is True
        assert started.wait(2.0)
        qapp.processEvents()
        assert dialog.is_loading is True
        assert dialog.audio is None
        assert dialog.preview_stack.currentWidget() is dialog.loading_page
        assert dialog.loading_spinner.isVisible() is True
        assert dialog.loading_spinner.is_spinning()
        assert "正在解析" in dialog.loading_label.text()
        assert dialog.cancel_load_button.isVisible() is True
        assert dialog.cancel_load_button.isEnabled() is True
        assert dialog.file_name_label.text() == video.name
        assert dialog.file_name_label.toolTip() == dialog.file_name_label.text()
        assert dialog.choose_button.isEnabled() is False
        assert dialog.export_button.isEnabled() is False
        assert dialog.play_button.isEnabled() is False

        angle = dialog.loading_spinner._angle
        deadline = time.monotonic() + 0.6
        while time.monotonic() < deadline and dialog.loading_spinner._angle == angle:
            qapp.processEvents()
            time.sleep(0.02)
        assert dialog.loading_spinner._angle != angle

        # 加载中再次拖入文件时只在载入区域提示
        other = _write_wav(tmp_path / "other.wav", 0.2, rate=48000)
        assert dialog.handle_drop([QUrl.fromLocalFile(str(other))]) is False
        assert "请稍候" in dialog.loading_label.text()

        release.set()
        deadline = time.monotonic() + 3.0
        while dialog.is_loading and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        qapp.processEvents()
        assert dialog.is_loading is False
        assert dialog.audio is audio
        assert dialog.preview_stack.currentWidget() is dialog.waveform
        assert dialog.loading_label.text() == "正在解析音轨并生成波形…"
        assert dialog.file_name_label.text() == video.name
        assert dialog.file_meta_label.text() == f"总时长 {audio.duration:.3f} 秒"
        assert dialog.loading_spinner.is_spinning() is False
        assert dialog.choose_button.isEnabled() is True
        assert dialog.play_button.isEnabled() is True
        assert dialog.export_button.isEnabled() is True
    finally:
        release.set()
        deadline = time.monotonic() + 3.0
        while shutter_sound._ACTIVE_LOAD_WORKERS and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_async_load_failure_restores_previous_audio(tmp_path, qapp, monkeypatch):
    source = _write_wav(tmp_path / "good.wav", 0.3, rate=48000, channels=1)
    video = tmp_path / "broken.mp4"
    video.write_bytes(b"broken")
    box = _FakeMessageBox()
    monkeypatch.setattr(shutter_sound, "QMessageBox", box)
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    dialog.show()
    qapp.processEvents()
    try:
        assert dialog.load_audio(source) is True

        def failing_decode(_path, *, should_cancel=None, peak_points=None):
            raise shutter_sound.AudioError("坏视频")

        monkeypatch.setattr(shutter_sound, "decode_audio", failing_decode)
        assert dialog.handle_drop([QUrl.fromLocalFile(str(video))]) is True
        deadline = time.monotonic() + 3.0
        while dialog.is_loading and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        qapp.processEvents()
        assert dialog.is_loading is False
        assert dialog.audio_path == source
        assert dialog.file_name_label.text() == source.name
        assert dialog.file_meta_label.text() == f"总时长 {dialog.audio.duration:.3f} 秒"
        assert any("无法打开音频或视频" in text for _title, text in box.warnings)
        assert dialog.play_button.isEnabled() is True
        assert dialog.export_button.isEnabled() is True
        assert dialog.loading_spinner.is_spinning() is False
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_closing_dialog_cancels_async_worker(tmp_path, qapp, monkeypatch):
    source = _write_wav(tmp_path / "video.mp4", 0.1, rate=48000)
    started = threading.Event()

    def slow_decode(_path, *, should_cancel=None, peak_points=None):
        started.set()
        while True:
            if should_cancel and should_cancel():
                raise shutter_sound.AudioError("操作已取消")
            time.sleep(0.01)

    monkeypatch.setattr(shutter_sound, "decode_audio", slow_decode)
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    dialog.show()
    qapp.processEvents()
    assert dialog.handle_drop([QUrl.fromLocalFile(str(source))]) is True
    assert started.wait(2.0)
    worker = dialog._load_worker
    assert worker is not None
    dialog.close()
    assert worker.isFinished()
    assert dialog._load_worker is None
    assert not shutter_sound._ACTIVE_LOAD_WORKERS
    dialog.deleteLater()
    qapp.processEvents()


def test_cancel_button_stops_loading_and_restores_previous_view(tmp_path, qapp, monkeypatch):
    source = _write_wav(tmp_path / "good.wav", 0.3, rate=48000, channels=1)
    video = tmp_path / "long.mp4"
    video.write_bytes(b"fake video")
    started = threading.Event()

    def slow_decode(_path, *, should_cancel=None, peak_points=None):
        started.set()
        while True:
            if should_cancel and should_cancel():
                raise shutter_sound.AudioError("操作已取消")
            time.sleep(0.01)

    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    dialog.show()
    qapp.processEvents()
    try:
        # 先加载一段音频，再开始载入长视频，取消后应回到原来的波形
        assert dialog.load_audio(source) is True
        monkeypatch.setattr(shutter_sound, "decode_audio", slow_decode)
        assert dialog.handle_drop([QUrl.fromLocalFile(str(video))]) is True
        assert started.wait(2.0)
        qapp.processEvents()
        assert dialog.preview_stack.currentWidget() is dialog.loading_page
        dialog.cancel_load_button.click()
        qapp.processEvents()
        assert dialog.is_loading is False
        assert dialog.audio_path == source
        assert dialog.preview_stack.currentWidget() is dialog.waveform
        assert dialog.loading_spinner.is_spinning() is False
        assert dialog.file_name_label.text() == source.name
        assert dialog.file_meta_label.text() == f"总时长 {dialog.audio.duration:.3f} 秒"
        assert dialog.choose_button.isEnabled() is True
        assert dialog.play_button.isEnabled() is True
        assert dialog.export_button.isEnabled() is True
        deadline = time.monotonic() + 3.0
        while shutter_sound._ACTIVE_LOAD_WORKERS and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert not shutter_sound._ACTIVE_LOAD_WORKERS
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def _audio_with_sine(duration: float = 3.0, rate: int = 48000):
    import array

    from z8aio_gui.shutter_audio import AudioData

    frames = round(duration * rate)
    samples = array.array(
        "f",
        (0.4 * math.sin(2.0 * math.pi * 440.0 * i / rate) for i in range(frames)),
    )
    return AudioData(Path("fake.wav"), rate, (samples,), 16, "PCM")


def test_waveform_wheel_zoom_keeps_anchor_and_resets(qapp):
    audio = _audio_with_sine(3.0)
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, WaveformView.HEIGHT)
    view.set_audio(audio)
    view.show()
    qapp.processEvents()
    try:
        changes: list[tuple[float, float]] = []
        view.view_changed.connect(lambda a, b: changes.append((a, b)))
        assert view.zoom_factor == pytest.approx(1.0)
        assert not view.can_zoom_out
        assert view.can_zoom_in
        assert (view.view_start_seconds, view.view_end_seconds) == pytest.approx(
            (0.0, 3.0)
        )

        anchor_x = view.x_for_time(1.1)
        anchor_time = view.time_for_x(anchor_x)
        wheel = QWheelEvent(
            QPointF(anchor_x, 80.0),
            QPointF(anchor_x, 80.0),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        QApplication.sendEvent(view, wheel)
        assert wheel.isAccepted()
        assert view.zoom_factor > 1.2
        assert view.visible_duration < view.duration
        assert view.time_for_x(anchor_x) == pytest.approx(anchor_time, abs=1e-6)
        assert changes

        # 缩放到上限后继续放大不会超过最小可见时长。
        for _ in range(20):
            view.zoom_in()
        assert view.visible_duration == pytest.approx(
            view.MIN_VISIBLE_SECONDS, abs=1e-9
        )
        assert view.zoom_factor == pytest.approx(view.max_zoom_factor)

        # Shift+滚轮平移视图，不改变缩放比例。
        before_zoom = view.zoom_factor
        before_start = view.view_start_seconds
        pan_wheel = QWheelEvent(
            QPointF(anchor_x, 80.0),
            QPointF(anchor_x, 80.0),
            QPoint(0, 0),
            QPoint(0, -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.ShiftModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        QApplication.sendEvent(view, pan_wheel)
        assert pan_wheel.isAccepted()
        assert view.zoom_factor == pytest.approx(before_zoom)
        assert view.view_start_seconds > before_start

        view.reset_zoom()
        assert view.zoom_factor == pytest.approx(1.0)
        assert (view.view_start_seconds, view.view_end_seconds) == pytest.approx(
            (0.0, 3.0)
        )
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_waveform_drag_highlight_pans_selection_with_fixed_length(qapp):
    audio = _audio_with_sine(3.0)
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, WaveformView.HEIGHT)
    view.set_audio(audio)
    view.set_selection(0.5, 1.2)
    view.show()
    qapp.processEvents()
    emitted: list[tuple[float, float]] = []
    view.selection_changed.connect(lambda a, b: emitted.append((a, b)))
    try:
        y = WaveformView.HEIGHT // 2
        start_x = view.x_for_time(0.5)
        end_x = view.x_for_time(1.2)
        press_x = round((start_x + end_x) / 2.0)
        move_x = press_x + 80
        plot = view._plot_rect()
        expected_delta = (move_x - press_x) / plot.width() * view.visible_duration

        QTest.mousePress(
            view, Qt.MouseButton.LeftButton, pos=QPoint(press_x, y)
        )
        QTest.mouseMove(view, QPoint(move_x, y))
        QTest.mouseRelease(
            view, Qt.MouseButton.LeftButton, pos=QPoint(move_x, y)
        )
        qapp.processEvents()

        length = view.end_seconds - view.start_seconds
        assert length == pytest.approx(0.7, abs=1e-9)
        assert view.start_seconds == pytest.approx(0.5 + expected_delta, abs=0.03)
        assert view.end_seconds == pytest.approx(1.2 + expected_delta, abs=0.03)
        assert emitted
        assert emitted[-1] == pytest.approx(
            (view.start_seconds, view.end_seconds)
        )

        # 拖向最右端时夹在音频终点，选区总时长保持不变。
        current_start = view.x_for_time(view.start_seconds)
        current_end = view.x_for_time(view.end_seconds)
        press_x = round((current_start + current_end) / 2.0)
        QTest.mousePress(
            view, Qt.MouseButton.LeftButton, pos=QPoint(press_x, y)
        )
        QTest.mouseMove(view, QPoint(590, y))
        QTest.mouseRelease(
            view, Qt.MouseButton.LeftButton, pos=QPoint(590, y)
        )
        qapp.processEvents()
        assert view.end_seconds == pytest.approx(3.0, abs=1e-9)
        assert view.start_seconds == pytest.approx(2.3, abs=1e-9)

        # 缩放后拖拽高亮区域仍保持总时长，并跟随选区保持在视野内。
        view.set_selection(0.5, 1.2)
        view.set_zoom_factor(3.0, anchor_time=0.85)
        assert view.zoom_factor == pytest.approx(3.0)
        start_x = view.x_for_time(0.5)
        end_x = view.x_for_time(1.2)
        press_x = round((start_x + end_x) / 2.0)
        QTest.mousePress(
            view, Qt.MouseButton.LeftButton, pos=QPoint(press_x, y)
        )
        QTest.mouseMove(view, QPoint(press_x + 60, y))
        QTest.mouseRelease(
            view, Qt.MouseButton.LeftButton, pos=QPoint(press_x + 60, y)
        )
        qapp.processEvents()
        assert view.end_seconds - view.start_seconds == pytest.approx(0.7, abs=1e-9)
        assert view.zoom_factor == pytest.approx(3.0)
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_waveform_narrow_selection_keeps_center_pan_zone_and_handle_edges(qapp):
    audio = _audio_with_sine(3.0)
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, WaveformView.HEIGHT)
    view.set_audio(audio)
    view.set_selection(1.0, 1.06)
    view.show()
    qapp.processEvents()
    try:
        start_x = view.x_for_time(view.start_seconds)
        end_x = view.x_for_time(view.end_seconds)
        selection_width = end_x - start_x
        # 选区只有十几像素宽时，仍应给中间区域留出可拖拽平移的空间。
        assert selection_width < 2 * WaveformView.HANDLE_HIT_PX
        assert view._handle_hit_radius() <= WaveformView.HANDLE_HIT_PX
        assert view._handle_hit_radius() < selection_width / 2.0
        center_x = round((start_x + end_x) / 2.0)
        assert view._hit_test(center_x) == "selection"
        assert view._hit_test(round(start_x)) == "start"
        assert view._hit_test(round(end_x)) == "end"

        y = WaveformView.HEIGHT // 2
        QTest.mousePress(
            view, Qt.MouseButton.LeftButton, pos=QPoint(center_x, y)
        )
        QTest.mouseMove(view, QPoint(center_x + 8, y))
        QTest.mouseRelease(
            view, Qt.MouseButton.LeftButton, pos=QPoint(center_x + 8, y)
        )
        qapp.processEvents()
        assert view.start_seconds > 1.0
        assert view.end_seconds > 1.06
        assert view.end_seconds - view.start_seconds == pytest.approx(0.06, abs=1e-9)

        # 靠近两端手柄仍然可以单独调整终点。
        view.set_selection(1.0, 1.06)
        start_x = view.x_for_time(view.start_seconds)
        end_x = view.x_for_time(view.end_seconds)
        QTest.mousePress(
            view, Qt.MouseButton.LeftButton, pos=QPoint(round(end_x), y)
        )
        QTest.mouseMove(view, QPoint(round(end_x) + 5, y))
        QTest.mouseRelease(
            view, Qt.MouseButton.LeftButton, pos=QPoint(round(end_x) + 5, y)
        )
        qapp.processEvents()
        assert view.start_seconds == pytest.approx(1.0, abs=1e-9)
        assert view.end_seconds > 1.06
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_dialog_zoom_controls_follow_audio_and_zoom_state(tmp_path, qapp):
    source = _write_wav(tmp_path / "zoom.wav", 3.0, rate=48000, channels=2)
    dialog = ShutterSoundDialog(export_dir=tmp_path / "out", palette=theme.LIGHT)
    dialog.show()
    qapp.processEvents()
    try:
        assert not dialog.zoom_in_button.isEnabled()
        assert not dialog.zoom_out_button.isEnabled()
        assert not dialog.zoom_fit_button.isEnabled()
        assert dialog.zoom_in_button.autoDefault() is False
        assert "滚轮缩放" in dialog.waveform.toolTip()
        assert "按下鼠标滚轮并拖拽" in dialog.waveform.toolTip()
        for button in (
            dialog.zoom_out_button,
            dialog.zoom_in_button,
            dialog.zoom_fit_button,
            dialog.play_button,
        ):
            assert button.text() == ""
            assert not button.icon().isNull()
            assert button.iconSize().width() == shutter_sound.WAVE_ICON_PX
            assert button.iconSize().height() == shutter_sound.WAVE_ICON_PX

        assert dialog.load_audio(source) is True
        qapp.processEvents()
        assert dialog.zoom_in_button.isEnabled()
        assert not dialog.zoom_out_button.isEnabled()
        assert not dialog.zoom_fit_button.isEnabled()

        dialog.zoom_in_button.click()
        qapp.processEvents()
        assert dialog.waveform.zoom_factor > 1.0
        assert dialog.zoom_out_button.isEnabled()
        assert dialog.zoom_fit_button.isEnabled()

        dialog.zoom_out_button.click()
        qapp.processEvents()
        assert dialog.waveform.zoom_factor == pytest.approx(1.0)
        dialog.zoom_in_button.click()
        dialog.zoom_fit_button.click()
        qapp.processEvents()
        assert dialog.waveform.zoom_factor == pytest.approx(1.0)
    finally:
        dialog.close()
        dialog.deleteLater()
        qapp.processEvents()


def test_waveform_middle_button_drag_pans_view(qapp):
    audio = _audio_with_sine(3.0)
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, WaveformView.HEIGHT)
    view.set_audio(audio)
    view.set_selection(0.5, 1.2)
    view.set_zoom_factor(4.0, anchor_time=1.5)
    view.show()
    qapp.processEvents()
    try:
        before_start = view.view_start_seconds
        before_end = view.view_end_seconds
        before_selection = (view.start_seconds, view.end_seconds)
        y = WaveformView.HEIGHT // 2
        QTest.mousePress(
            view, Qt.MouseButton.MiddleButton, pos=QPoint(300, y)
        )
        QTest.mouseMove(view, QPoint(220, y))
        QTest.mouseRelease(
            view, Qt.MouseButton.MiddleButton, pos=QPoint(220, y)
        )
        qapp.processEvents()
        assert view.zoom_factor == pytest.approx(4.0)
        assert view.view_start_seconds > before_start
        assert view.view_end_seconds - view.view_start_seconds == pytest.approx(
            before_end - before_start
        )
        assert (view.start_seconds, view.end_seconds) == before_selection
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_waveform_peak_aggregation_keeps_transient(qapp):
    audio = _audio_with_sine(3.0)
    peaks = [(0.0, 0.0)] * WaveformView.PEAK_POINTS
    peaks[1] = (0.0, 1.0)
    view = WaveformView(palette=theme.LIGHT)
    view.resize(600, WaveformView.HEIGHT)
    view.set_audio(audio, peaks)
    try:
        aggregated = view._peaks_for_view(700)
        assert len(aggregated) == 700
        assert max(high for _low, high in aggregated) == pytest.approx(1.0)
    finally:
        view.close()
        view.deleteLater()
        qapp.processEvents()


def test_stop_icon_is_filled_square(qapp):
    from PySide6.QtCore import QSize

    icon = shutter_sound._make_wave_icon("stop", theme.LIGHT.text)
    image = icon.pixmap(QSize(16, 16)).toImage()
    assert image.pixelColor(8, 8).alpha() > 0
    assert image.pixelColor(1, 1).alpha() == 0


def test_file_filter_formats_have_slim_ffmpeg_support():
    import importlib.util
    import re

    path = REPO_ROOT / "scripts" / "build_ffmpeg_slim.py"
    spec = importlib.util.spec_from_file_location("build_ffmpeg_slim", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    demuxers = set(script.DEMUXERS.split(","))
    decoders = set(script.DECODERS.split(","))
    extensions = set(re.findall(r"\*(\.[a-z0-9]+)", shutter_sound.AUDIO_FILE_FILTER))
    requirements = {
        ".wav": ({"wav"}, {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "pcm_u8", "pcm_s8", "adpcm_ima_wav", "adpcm_ms"}),
        ".wave": ({"wav"}, {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le"}),
        ".mp3": ({"mp3"}, {"mp3"}),
        ".flac": ({"flac"}, {"flac"}),
        ".m4a": ({"mov"}, {"aac", "alac"}),
        ".aac": ({"aac"}, {"aac"}),
        ".ogg": ({"ogg"}, {"vorbis", "opus", "flac"}),
        ".opus": ({"ogg"}, {"opus"}),
        ".wma": ({"asf"}, {"wmav1", "wmav2", "wmapro", "wmalossless"}),
        ".aiff": ({"aiff"}, {"pcm_s16be", "pcm_s24be", "pcm_s32be"}),
        ".aif": ({"aiff"}, {"pcm_s16be", "pcm_s24be", "pcm_s32be"}),
        ".ape": ({"ape"}, {"ape"}),
        ".wv": ({"wv"}, {"wavpack"}),
        ".mp4": ({"mov"}, {"aac", "alac"}),
        ".mov": ({"mov"}, {"aac", "alac"}),
        ".mkv": ({"matroska"}, {"aac", "flac", "opus", "vorbis", "ac3"}),
        ".avi": ({"avi"}, {"mp3", "ac3", "aac"}),
        ".webm": ({"matroska", "webm"}, {"opus", "vorbis"}),
        ".m4v": ({"mov"}, {"aac", "alac"}),
        ".mts": ({"mpegts"}, {"aac", "ac3"}),
        ".m2ts": ({"mpegts"}, {"aac", "ac3"}),
        ".3gp": ({"mov"}, {"aac"}),
    }
    for extension in extensions:
        assert extension in requirements, extension
        needed_demuxers, possible_decoders = requirements[extension]
        assert needed_demuxers <= demuxers, extension
        assert possible_decoders & decoders, extension
