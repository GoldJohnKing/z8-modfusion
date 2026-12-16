"""F2 核查 6：第二轮 HEAD 上，经快门声剪辑窗口导出 WAV 有没有回归。

和第一轮 f10b 不同，这里走窗口本身：handle_drop 载入 → set_selection → filename_edit → export()。
导出的 WAV 用第一轮写好的独立解析器 parse_riff 和相机端 parse() 的移植 camera_parse 核对
（直接 import 第一轮的 f10b_audio_boundary.py，不改它）。

用法：QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python build/audit-exp-f2/f2_06_shutter_export.py <tree> <out.json>
"""
import importlib.util
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
TREE = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(TREE / "src"))

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from z8aio_gui import theme  # noqa: E402
from z8aio_gui.shutter_sound import ShutterSoundDialog  # noqa: E402

spec = importlib.util.spec_from_file_location("f10b", ROOT / "build/audit-exp-f/f10b_audio_boundary.py")
f10b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f10b)
MEDIA = f10b.MEDIA

qapp = QApplication.instance() or QApplication([])
work = OUT.parent / "f2-06-tmp"
if work.exists():
    import shutil

    shutil.rmtree(work)
work.mkdir(parents=True)
dialogs = []
QMessageBox.information = staticmethod(lambda *a, **k: dialogs.append(("information", a[1], a[2])) or QMessageBox.StandardButton.Ok)  # type: ignore
QMessageBox.warning = staticmethod(lambda *a, **k: dialogs.append(("warning", a[1], a[2])) or QMessageBox.StandardButton.Ok)  # type: ignore
QMessageBox.critical = staticmethod(lambda *a, **k: dialogs.append(("critical", a[1], a[2])) or QMessageBox.StandardButton.Ok)  # type: ignore


def pump(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.005)


def wait_loaded(dlg, timeout=150):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if not dlg.is_loading and dlg._load_worker is None:
            pump(80)
            return True
        time.sleep(0.01)
    return False


CASES = [
    "a_1p5s.wav",
    "a_2s.wav",
    "w_3frames.wav",
    "w_1frames.wav",
    "w_near_full_sine.wav",
    "w_float32_nan_inf.wav",
    "w_silence.wav",
    "w_rate_1hz.wav",
    "w_format_extensible_float32.wav",
    "a_mp3_cbr.mp3",
    "v_mp4.mp4",
    "names/中文 文件名.mp3",
    "a_long_31min.mp3",
    "w_truncated_half.wav",
]
dlg = ShutterSoundDialog(export_dir=work / "CUSTOM_SOUND", palette=theme.LIGHT)
dlg.show()
pump(60)
rows = []
for case in CASES:
    path = MEDIA / case
    dialogs.clear()
    rec = {"case": case, "window_size": dlg.size().toTuple()}
    wait_loaded(dlg)
    t0 = time.monotonic()
    accepted = dlg.handle_drop([QUrl.fromLocalFile(str(path))])
    rec["drop_accepted"] = accepted
    rec["idle_after"] = wait_loaded(dlg)
    rec["load_s"] = round(time.monotonic() - t0, 3)
    rec["dialogs_after_load"] = list(dialogs)
    rec["label_shows_this_file"] = dlg.file_name_label.text() == path.name
    audio = dlg.audio
    if rec["label_shows_this_file"] and audio is not None:
        rec["duration"] = round(audio.duration, 6)
        rec["file_name_label"] = dlg.file_name_label.text()
        rec["tooltip_equals_label"] = dlg.file_name_label.toolTip() == dlg.file_name_label.text()
        rec["meta_label"] = dlg.file_meta_label.text()
        sel_end = min(1.5, audio.duration)
        got = dlg.set_selection(0.0, sel_end)
        rec["selection"] = [round(got[0], 6), round(got[1], 6)]
        dlg.filename_edit.setText("case.wav")
        dialogs.clear()
        result = dlg.export()
        rec["export_path"] = str(result) if result else None
        rec["dialogs_after_export"] = list(dialogs)
        if result and Path(result).is_file():
            payload = Path(result).read_bytes()
            info = f10b.wav_bytes_info(payload)
            st = info["structure"]
            rec["wav"] = {
                "bytes": len(payload),
                "riff_ok": st.get("riff_size_matches_file"),
                "fmt": st.get("fmt"),
                "chunk_count": st.get("chunk_count"),
                "trailing_bytes": st.get("trailing_bytes"),
                "camera_parse": info["camera_parse"],
                "pcm_frames": info.get("pcm_frames"),
                "max_abs_sample": info.get("max_abs_sample"),
                "peak_dbfs": info.get("peak_dbfs"),
                "first_last_zero": info.get("first_last_zero"),
                "all_zero": info.get("all_zero"),
            }
            ok = (
                st.get("riff_size_matches_file") is True
                and st.get("fmt") == {"tag": 1, "channels": 2, "sample_rate": 48000, "byte_rate": 192000, "block_align": 4, "bits": 16, "chunk_size": 16}
                and info["camera_parse"].get("status") == "M2_OK"
                and len(payload) <= f10b.M2_FILE_MAX
                and info.get("first_last_zero") is True
            )
            rec["export_ok"] = ok
    rec["window_size_after"] = dlg.size().toTuple()
    rows.append(rec)
dlg.close()
OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
for rec in rows:
    wav = rec.get("wav") or {}
    print(
        f"{rec['case']:<34} loaded={rec.get('loaded')} dur={rec.get('duration')} sel={rec.get('selection')} export_ok={rec.get('export_ok')} "
        f"frames={wav.get('pcm_frames')} cam={wav.get('camera_parse', {}).get('status')} peak={wav.get('peak_dbfs')} zero={wav.get('all_zero')} "
        f"dialogs={[d[2][:40] for d in rec.get('dialogs_after_load', []) + rec.get('dialogs_after_export', [])]} size={rec['window_size']}"
    )
