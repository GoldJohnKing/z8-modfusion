"""F 组实验 f12：快门声剪辑窗口（ShutterSoundDialog）在 offscreen 平台下的行为实验。

覆盖：异步加载后取消、关闭窗口时加载仍在进行、取消后立刻加载另一个文件、导出成功与失败时的提示文字、
同名覆盖、静音导出、预览临时文件清理、主题切换、拖放非法内容、同步加载对界面的阻塞时间。

运行：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python f12_shutter_dialog.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from PySide6.QtCore import QEvent, QMimeData, QTimer, QUrl, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import f10b_audio_boundary as fb  # noqa: E402  (复用 RIFF 解析与相机端模拟)
from z8aio_gui import shutter_audio as sa  # noqa: E402
from z8aio_gui import shutter_sound as ss  # noqa: E402
from z8aio_gui.theme import DARK, LIGHT  # noqa: E402

MEDIA = HERE / "media"
OUT = HERE / "out" / "f12"
OUT.mkdir(parents=True, exist_ok=True)
REPORT: dict = {}


def pump(ms: int) -> None:
    end = time.monotonic() + ms / 1000.0
    app = QApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def ffmpeg_count() -> int:
    n = 0
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cmd = (p / "cmdline").read_bytes()
        except OSError:
            continue
        if b"-nostdin" in cmd and b"pcm_f32le" in cmd:
            n += 1
    return n


def temp_files() -> list[str]:
    d = Path(tempfile.gettempdir())
    return sorted(p.name for p in d.iterdir() if p.name.startswith("z8modfusion_shutter"))


class FakeBackend:
    def __init__(self) -> None:
        self.played: list[str] = []
        self.stopped = 0

    def play(self, path: Path) -> bool:
        self.played.append(str(path))
        return True

    def stop(self) -> None:
        self.stopped += 1


class Boxes:
    """替换 QMessageBox 的静态方法，记录文字。"""

    def __init__(self) -> None:
        self.messages: list[tuple[str, str, str]] = []
        self.answer = QMessageBox.StandardButton.Ok

    def __enter__(self):
        self._old = (QMessageBox.information, QMessageBox.warning, QMessageBox.critical, QMessageBox.question)
        def rec(kind):
            def inner(_parent, title, text, *a, **k):
                self.messages.append((kind, title, text))
                if kind == "question":
                    return self.answer
                return QMessageBox.StandardButton.Ok
            return inner
        QMessageBox.information = rec("information")
        QMessageBox.warning = rec("warning")
        QMessageBox.critical = rec("critical")
        QMessageBox.question = rec("question")
        return self

    def __exit__(self, *a):
        QMessageBox.information, QMessageBox.warning, QMessageBox.critical, QMessageBox.question = self._old


def urls(*paths: Path) -> list[QUrl]:
    return [QUrl.fromLocalFile(str(p)) for p in paths]


def main() -> int:
    app = QApplication.instance() or QApplication([])
    boxes = Boxes().__enter__()
    backend = FakeBackend()
    dlg = ss.ShutterSoundDialog(None, export_dir=OUT, palette=LIGHT, preview_backend=backend)
    dlg.show()
    pump(50)
    tmp_before = temp_files()

    # ---- 1. 异步加载后取消 ----
    t0 = time.monotonic()
    assert dlg.handle_drop(urls(MEDIA / "v_long_31min.mp4")) is True
    state0 = {"loading": dlg.is_loading, "page_is_loading": dlg.preview_stack.currentWidget() is dlg.loading_page,
              "choose_enabled": dlg.choose_button.isEnabled(), "export_enabled": dlg.export_button.isEnabled(),
              "start_spin_enabled": dlg.start_spin.isEnabled(), "filename_enabled": dlg.filename_edit.isEnabled()}
    pump(600)
    during = {"ffmpeg_running": ffmpeg_count(), "loading": dlg.is_loading}
    # 加载期间再拖一个文件：应被拒绝并提示
    refused = dlg.handle_drop(urls(MEDIA / "a_mp3_cbr.mp3"))
    label_after_refuse = dlg.loading_label.text()
    dlg.cancel_loading()
    t_cancel = time.monotonic() - t0
    after = {"loading": dlg.is_loading, "worker": dlg._load_worker, "choose_enabled": dlg.choose_button.isEnabled(),
             "page_is_empty": dlg.preview_stack.currentWidget() is dlg.empty_page,
             "export_enabled": dlg.export_button.isEnabled(), "filename_enabled": dlg.filename_edit.isEnabled(),
             "spinner": dlg.loading_spinner.is_spinning(), "active_workers": len(ss._ACTIVE_LOAD_WORKERS)}
    pump(1500)
    after_later = {"ffmpeg_running": ffmpeg_count(), "active_workers": len(ss._ACTIVE_LOAD_WORKERS),
                   "temp_files": sorted(set(temp_files()) - set(tmp_before))}
    REPORT["cancel_async"] = {"immediate": state0, "during": during, "second_drop_accepted": refused,
                              "label_after_refuse": label_after_refuse, "after_cancel": after,
                              "after_cancel_1.5s": after_later, "cancel_to_return_s": round(t_cancel, 3),
                              "messages": list(boxes.messages)}
    boxes.messages.clear()

    # ---- 2. 取消后立刻加载另一个文件（两个解码可能短暂重叠） ----
    dlg.handle_drop(urls(MEDIA / "v_long_31min.mp4"))
    pump(300)
    dlg.cancel_loading()
    t0 = time.monotonic()
    ok = dlg.load_audio(MEDIA / "a_aac.m4a")
    REPORT["cancel_then_load"] = {"load_ok": ok, "audio": dlg.audio.path.name if dlg.audio else None,
                                  "duration": round(dlg.audio.duration, 4) if dlg.audio else None,
                                  "elapsed_s": round(time.monotonic() - t0, 3), "filename": dlg.filename_edit.text(),
                                  "messages": list(boxes.messages)}
    boxes.messages.clear()
    pump(1500)
    REPORT["cancel_then_load"]["ffmpeg_after"] = ffmpeg_count()
    REPORT["cancel_then_load"]["active_workers"] = len(ss._ACTIVE_LOAD_WORKERS)

    # ---- 3. 同步加载（小于 1 MiB 的非视频文件）阻塞界面线程的时间 ----
    sync = {}
    for name in ("a_aac.m4a", "a_mp3_cbr.mp3", "w_big_15min.wav", "a_long_31min.mp3", "v_mp4.mp4"):
        p = MEDIA / name
        t0 = time.monotonic()
        async_ = dlg._should_load_async(p)
        if async_:
            dlg.handle_drop(urls(p))
            pump(200)
            dlg.cancel_loading()
            elapsed = None
        else:
            dlg.load_audio(p)
            elapsed = round(time.monotonic() - t0, 3)
        sync[name] = {"size": p.stat().st_size, "async": async_, "ui_blocked_s": elapsed}
    pump(1500)
    REPORT["sync_load"] = sync
    boxes.messages.clear()

    # ---- 4. 拖放非法内容 ----
    drops = {}
    for label, u in (("non_local", [QUrl("https://example.com/a.mp3")]), ("directory", urls(MEDIA / "names" / "dir.mp3")),
                     ("empty_wav", urls(MEDIA / "w_empty.wav")), ("noaudio_video", urls(MEDIA / "v_noaudio.mp4")),
                     ("garbage", urls(MEDIA / "v_garbage.mp4")), ("trailing_junk_wav", urls(MEDIA / "w_trailing_junk.wav"))):
        before = dlg.audio.path.name if dlg.audio else None
        boxes.messages.clear()
        ret = dlg.handle_drop(u)
        pump(600)
        drops[label] = {"returned": ret, "messages": [m[2] for m in boxes.messages],
                        "audio_before": before, "audio_after": dlg.audio.path.name if dlg.audio else None,
                        "loading": dlg.is_loading, "page_empty": dlg.preview_stack.currentWidget() is dlg.empty_page}
    REPORT["drops"] = drops
    boxes.messages.clear()
    pump(500)

    # ---- 5. 导出：成功、文件名非法、同名覆盖、静音 ----
    exports = {}
    dlg.load_audio(MEDIA / "a_aac.m4a")
    base_sel = dlg.selection_seconds()
    dlg.filename_edit.setText("快门.wav")
    dlg.export_file()
    exports["non_ascii_name"] = {"messages": [m[2] for m in boxes.messages]}
    boxes.messages.clear()
    dlg.filename_edit.setText("ok sound.wav")
    p1 = dlg.export_file()
    exports["ok"] = {"path": str(p1.relative_to(OUT)) if p1 else None, "messages": [m[2] for m in boxes.messages],
                     "files": sorted(x.name for x in OUT.iterdir()), "selection": base_sel}
    if p1:
        exports["ok"]["wav"] = fb.wav_bytes_info(p1.read_bytes())
    boxes.messages.clear()
    first_bytes = p1.read_bytes()
    dlg.set_selection(0.1, 0.9)
    p2 = dlg.export_file()
    exports["same_name_again"] = {"replaced": p2.read_bytes() != first_bytes, "messages": [m[2] for m in boxes.messages],
                                  "any_confirmation": any(m[0] == "question" for m in boxes.messages),
                                  "files": sorted(x.name for x in OUT.iterdir())}
    boxes.messages.clear()
    dlg.load_audio(MEDIA / "w_silence.wav")
    p3 = dlg.export_file()
    exports["silence"] = {"path": p3.name if p3 else None, "messages": [m[2] for m in boxes.messages],
                          "wav": fb.wav_bytes_info(p3.read_bytes()) if p3 else None}
    boxes.messages.clear()
    dlg.load_audio(MEDIA / "w_sound_only_at_end.wav")
    p4 = dlg.export_file()
    exports["silent_default_selection"] = {"path": p4.name if p4 else None, "messages": [m[2] for m in boxes.messages],
                                           "wav": {k: v for k, v in fb.wav_bytes_info(p4.read_bytes()).items() if k in ("pcm_frames", "all_zero", "peak_dbfs")} if p4 else None,
                                           "selection": dlg.selection_seconds()}
    boxes.messages.clear()
    dlg.load_audio(MEDIA / "w_1frames.wav")
    p5 = dlg.export_file()
    exports["one_frame_input"] = {"path": p5.name if p5 else None, "messages": [m[2] for m in boxes.messages],
                                  "wav": {k: v for k, v in fb.wav_bytes_info(p5.read_bytes()).items() if k in ("pcm_frames", "all_zero")} if p5 else None,
                                  "spin_start": dlg.start_spin.value(), "spin_end": dlg.end_spin.value(), "meta": dlg.file_meta_label.text()}
    boxes.messages.clear()
    dlg.filename_edit.setText("a.wav ")
    p6 = dlg.export_file()
    exports["trailing_space_name"] = {"path": p6.name if p6 else None, "files": sorted(x.name for x in OUT.iterdir())}
    boxes.messages.clear()
    dlg.filename_edit.setText("x" * 111)
    exports["max_length_edit"] = {"len": len(dlg.filename_edit.text())}
    p7 = dlg.export_file()
    exports["too_long_no_ext"] = {"path": p7, "messages": [m[2] for m in boxes.messages]}
    boxes.messages.clear()
    REPORT["exports"] = exports
    REPORT["export_dir_listing"] = sorted(x.name for x in OUT.iterdir())
    REPORT["export_tmp_leftovers"] = [x for x in REPORT["export_dir_listing"] if x.endswith(".tmp")]

    # ---- 6. 预览 ----
    dlg.load_audio(MEDIA / "a_2s.wav")
    preview = {}
    tmp_before = temp_files()
    ok = dlg.play_preview()
    preview["play_ok"] = ok
    preview["previewing"] = dlg.previewing
    preview["temp_during"] = sorted(set(temp_files()) - set(tmp_before))
    preview["timer_ms"] = dlg._preview_timer.interval()
    for f in preview["temp_during"]:
        payload = (Path(tempfile.gettempdir()) / f).read_bytes()
        preview["preview_wav"] = {k: v for k, v in fb.wav_bytes_info(payload).items() if k in ("pcm_frames", "camera_parse", "peak_dbfs", "first_last_zero")}
    dlg.stop_preview()
    preview["temp_after_stop"] = sorted(set(temp_files()) - set(tmp_before))
    preview["backend_played"] = backend.played
    preview["backend_stopped"] = backend.stopped
    ok = dlg.play_preview()
    dlg._finish_preview()
    preview["temp_after_finish"] = sorted(set(temp_files()) - set(tmp_before))
    REPORT["preview"] = preview

    # ---- 7. 加载中切换主题、加载中关闭窗口 ----
    dlg.handle_drop(urls(MEDIA / "v_long_31min.mp4"))
    pump(400)
    try:
        dlg.set_palette(DARK)
        theme_ok = True
    except Exception as exc:  # noqa: BLE001
        theme_ok = f"{type(exc).__name__}: {exc}"
    pump(200)
    t0 = time.monotonic()
    dlg.close()
    pump(50)
    closed = not dlg.isVisible()
    close_s = round(time.monotonic() - t0, 3)
    pump(1500)
    REPORT["close_while_loading"] = {"theme_switch": theme_ok, "closed": closed, "close_blocked_s": close_s,
                                     "ffmpeg_after": ffmpeg_count(), "active_workers": len(ss._ACTIVE_LOAD_WORKERS),
                                     "temp_files": temp_files()}
    dlg.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()

    # ---- 8. 导出目录无法创建 ----
    bad = HERE / "out" / "f12_not_a_dir"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"x")
    boxes.messages.clear()
    d2 = ss.ShutterSoundDialog(None, export_dir=bad, palette=LIGHT, preview_backend=FakeBackend())
    d2.show()
    pump(100)
    d2.load_audio(MEDIA / "a_aac.m4a")
    r = d2.export_file()
    REPORT["bad_export_dir"] = {"messages": [m[2] for m in boxes.messages], "result": r}
    boxes.messages.clear()
    d2.close()
    d2.deleteLater()
    app.processEvents()

    # ---- 9. 文件名为空 / 只有扩展名 ----
    d3 = ss.ShutterSoundDialog(None, export_dir=OUT, palette=LIGHT, preview_backend=FakeBackend())
    d3.show()
    pump(50)
    d3.load_audio(MEDIA / "a_aac.m4a")
    for label, name in (("empty", ""), ("only_ext", ".wav"), ("reserved", "CON.wav"), ("upper_ext", "SHOT.WAV"), ("dot_end", "a..wav")):
        d3.filename_edit.setText(name)
        p = d3.export_file()
        REPORT.setdefault("name_cases", {})[label] = {"result": p.name if p else None, "messages": [m[2] for m in boxes.messages]}
        boxes.messages.clear()
    d3.close()
    (HERE / "f12.json").write_text(json.dumps(REPORT, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(REPORT, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())