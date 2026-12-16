"""F 组实验 f13：渲染数学（归一化、淡入淡出、重采样）与导出文件名、同名覆盖、失败时临时文件清理。

只调用未改动的 z8aio_gui.shutter_audio。输出 f13.json 并在 stdout 打印要点。
"""
from __future__ import annotations

import array
import json
import math
import os
import shutil
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from z8aio_gui import shutter_audio as sa  # noqa: E402

OUT = HERE / "out" / "f13"


def audio_from(channels: list[list[float]], sr: int, bits: int | None = 16, name: str = "PCM") -> sa.AudioData:
    return sa.AudioData(path=Path("x.wav"), sample_rate=sr,
                        channels=tuple(array.array("f", c) for c in channels), bit_depth=bits, format_name=name)


def samples_of(clip: sa.RenderedClip) -> list[tuple[int, int]]:
    return list(zip(clip.samples[0], clip.samples[1]))


def wav_max(payload: bytes) -> int:
    n = struct.unpack_from("<I", payload, 40)[0]
    s = struct.unpack_from("<%dh" % (n // 2), payload, 44)
    return max(abs(x) for x in s)


def main() -> int:
    report: dict = {}
    # ---- 1. 归一化不会超过满幅 ----
    norm = []
    rng = __import__("random").Random(20261215)
    for label, peak in [("1e-8", 1e-8), ("9e-8", 9e-8), ("2e-7", 2e-7), ("1e-5", 1e-5), ("0.5", 0.5),
                        ("0.99999", 0.99999), ("1.0", 1.0), ("1.5", 1.5), ("4.0", 4.0), ("1000.0", 1000.0)]:
        n = 48000
        left = [rng.uniform(-peak, peak) for _ in range(n)]
        right = [rng.uniform(-peak, peak) for _ in range(n)]
        clip = sa.render_clip(audio_from([left, right], 48000), 0.0, 1.0)
        mx = max(max(abs(a), abs(b)) for a, b in samples_of(clip))
        payload = clip.to_wav_bytes()
        norm.append({"peak_in": label, "gain_db": round(clip.gain_db, 3), "max_out": mx, "peak_db": clip.peak_db,
                     "max_in_wav": wav_max(payload), "over_full_scale": mx > 32767, "clipped_at_31655": mx == 31655})
    report["normalization"] = norm
    # 非对称：最小 -0.5，最大 +1.0
    clip = sa.render_clip(audio_from([[1.0 if i % 2 else -0.5 for i in range(4800)], [-0.25] * 4800], 48000), 0.0, 0.1)
    report["asymmetric"] = {"gain_db": round(clip.gain_db, 3), "max": max(abs(a) for a, _ in samples_of(clip)), "min": min(a for a, _ in samples_of(clip))}
    # NaN/Inf 进入 render_clip（不经解码器）会怎样
    for label, ch in (("nan", [math.nan] * 4800), ("inf", [math.inf] * 4800), ("neg_inf", [-math.inf] * 4800)):
        try:
            clip = sa.render_clip(audio_from([ch, ch], 48000), 0.0, 0.1)
            report[f"render_with_{label}"] = {"ok": True, "gain_db": clip.gain_db, "peak_db": clip.peak_db,
                                             "max": max(abs(a) for a, _ in samples_of(clip))}
        except Exception as exc:  # noqa: BLE001
            report[f"render_with_{label}"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    # ---- 2. 淡入淡出 ----
    fade = []
    for frames in (1, 2, 3, 4, 5, 10, 47, 48, 95, 96, 97, 100, 191, 192, 193, 200, 72000):
        sig = [0.5] * frames
        clip = sa.render_clip(audio_from([sig, sig], 48000), 0.0, frames / 48000.0)
        s = [a for a, _ in samples_of(clip)]
        first_zero = s[0] == 0
        last_zero = s[-1] == 0
        expected_fade = max(1, min(96, frames // 2))
        middle = s[expected_fade: frames - expected_fade] if frames - 2 * expected_fade > 0 else []
        const_middle = (len(set(middle)) == 1) if middle else None
        # 中间段的值应等于 0.5*gain 量化结果；这里只检查恒定
        fade.append({"frames": frames, "fade_frames": expected_fade, "clip_frames": clip.frame_count,
                     "fade_seconds": clip.fade_seconds, "first_zero": first_zero, "last_zero": last_zero,
                     "middle_constant": const_middle, "middle_value": middle[0] if middle else None,
                     "nonzero": sum(1 for x in s if x), "peak_db": clip.peak_db})
    report["fade"] = fade
    # 淡入淡出是否只缩短了首尾各 fade_frames 个采样：比较未淡入淡出时的期望值
    n = 4800
    sig = [0.5 * math.sin(2 * math.pi * 100 * i / 48000) for i in range(n)]
    clip = sa.render_clip(audio_from([sig, sig], 48000), 0.0, 0.1)
    s = clip.samples[0]
    gain = 10 ** (sa.TARGET_PEAK_DB / 20) / max(abs(v) for v in sig)
    diffs = [abs(s[i] - round(sig[i] * gain * 32767)) for i in range(96, n - 96)]
    report["fade_middle_untouched"] = {"max_diff_middle": max(diffs), "fade_frames": 96}
    # ---- 3. 重采样与帧数 ----
    res = []
    for sr, seconds in ((1, 3.0), (100, 1.5), (4000, 1.5), (8000, 1.5), (11025, 1.5), (22050, 1.5), (44100, 1.5), (48000, 1.5),
                        (96000, 1.5), (192000, 1.5), (384000, 1.5), (500000, 0.1), (1000000, 0.05), (44100, 2.0), (44100, 0.01)):
        n = int(sr * seconds)
        sig = [math.sin(2 * math.pi * 440 * i / sr) * 0.9 for i in range(n)]
        a = audio_from([sig, sig], sr)
        end = min(1.5, a.duration)
        clip = sa.render_clip(a, 0.0, end)
        expected = max(1, min(72000, round(n * 48000 / sr))) if end == a.duration else None
        res.append({"sr": sr, "seconds": seconds, "in_frames": n, "duration": round(a.duration, 9), "selection_end": end,
                    "out_frames": clip.frame_count, "expected_out_frames": expected, "peak_db": clip.peak_db,
                    "container_bytes": len(clip.to_wav_bytes())})
    report["resample"] = res
    # 选区落在文件末尾、起点不在采样点上
    sr = 44100
    sig = [math.sin(2 * math.pi * 440 * i / sr) * 0.9 for i in range(sr * 3)]
    a = audio_from([sig, sig], sr)
    clip = sa.render_clip(a, a.duration - 1.5, a.duration)
    report["tail_selection"] = {"out_frames": clip.frame_count, "peak_db": clip.peak_db}
    clip = sa.render_clip(a, 0.1234567, 1.4234567)
    report["mid_selection_1.5s"] = {"out_frames": clip.frame_count, "peak_db": clip.peak_db}
    clip = sa.render_clip(a, 0.0001, 0.0001 + 1.5 - 0.00005)
    report["just_under_1.5s"] = {"out_frames": clip.frame_count}
    # ---- 4. 错误条件 ----
    errs = {}
    cases = {
        "start_negative": (-0.001, 1.0), "start_negative_eps": (-1e-9, 1.0), "end_le_start": (1.0, 1.0),
        "end_lt_start": (2.0, 1.0), "end_over_duration": (0.0, 3.0001), "end_over_duration_eps": (0.0, 3.0 + 1e-7),
        "over_1.5s": (0.0, 1.500002), "exactly_1.5s": (0.0, 1.5), "nan": (float("nan"), 1.0),
        "inf": (0.0, float("inf")), "string": ("abc", 1.0), "none": (None, 1.0), "bool": (False, True),
        "numeric_string": ("0.5", 1.5), "int": (0, 1),
    }
    for label, (s0, e0) in cases.items():
        try:
            clip = sa.render_clip(a, s0, e0)
            errs[label] = f"OK frames={clip.frame_count}"
        except sa.AudioError as exc:
            errs[label] = f"AudioError: {exc}"
        except Exception as exc:  # noqa: BLE001
            errs[label] = f"{type(exc).__name__}: {exc}"
    report["render_errors"] = errs
    # ---- 5. 文件名 ----
    names = ["a.wav", "A.WAV", "a.Wav", " a.wav ", "a.wav.wav", "a.b.wav", ".wav", "..wav", "a", "a.mp3", "a.txt",
             "CON.wav", "con.wav", "PRN.wav", "AUX.wav", "NUL.wav", "COM1.wav", "LPT9.wav", "COM0.wav", "COM10.wav",
             "NUL.txt.wav", "con .wav", "nul .wav", "CONOUT$.wav", "CONIN$.wav", "a .wav", "a. .wav", "a..wav",
             "a/b.wav", "a\\b.wav", "a:b.wav", "a*b.wav", "a?b.wav", 'a"b.wav', "a<b.wav", "a>b.wav", "a|b.wav",
             "快门.wav", "shutter·sound.wav", "a\tb.wav", "a\x7fb.wav", "x" * 107 + ".wav", "x" * 108 + ".wav",
             " " * 111 + ".wav", "a\u3000.wav", "a b.wav", "a'b.wav", "a;b.wav", "a&b.wav", "a%b.wav", "a^b.wav",
             "a=b.wav", "a+b.wav", "a,b.wav", "a!b.wav", "a#b.wav", "a$b.wav", "a~b.wav", "a@b.wav", "a[b].wav",
             "a{b}.wav", "a`b.wav", "-a.wav", "...wav", "a...", "..\\..\\x.wav", "C:\\x.wav", "\\\\srv\\s\\x.wav"]
    fn = {}
    for nm in names:
        try:
            fn[nm] = "OK -> " + sa.validate_output_filename(nm)
        except sa.AudioError as exc:
            fn[nm] = f"AudioError: {exc}"
    for bad in (123, None, b"a.wav"):
        try:
            fn[repr(bad)] = "OK -> " + sa.validate_output_filename(bad)
        except sa.AudioError as exc:
            fn[repr(bad)] = f"AudioError: {exc}"
    report["filenames"] = fn
    sug = {}
    for src in ("快门.mp3", "我的录音 1.mp3", "CON.mp3", "aux.mp3", "com1.mp3", "  x  .mp3", "___ mp3", "a" * 300 + ".mp3",
                "DSC_1234.MOV", "a.b.c.mp4", "x/y/z.wav", "日本語 テスト.wav", "é.wav", "", "-", "-.mp3", "..mp3", "....mp3",
                "COM10.wav", "LPT1.wav", "con.txt.mp3", "sound.wav", "A B.wav", "1.wav"):
        try:
            sug[src] = sa.suggest_filename(src)
        except Exception as exc:  # noqa: BLE001
            sug[src] = f"{type(exc).__name__}: {exc}"
    report["suggest_filename"] = sug
    # ---- 6. 同名覆盖、失败时的临时文件清理 ----
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    a = audio_from([[0.5] * 4800, [0.5] * 4800], 48000)
    r1 = sa.export_clip(a, 0.0, 0.1, OUT, "same.wav")
    first = r1.path.read_bytes()
    b = audio_from([[0.1] * 2400, [0.1] * 2400], 48000)
    r2 = sa.export_clip(b, 0.0, 0.05, OUT, "same.wav")
    second = r2.path.read_bytes()
    report["overwrite_same_name"] = {"first_bytes": len(first), "second_bytes": len(second), "replaced": first != second,
                                     "files": sorted(p.name for p in OUT.iterdir())}
    # 已有文件只读
    ro = OUT / "readonly.wav"
    ro.write_bytes(b"\x00" * 100)
    ro.chmod(0o444)
    try:
        sa.export_clip(a, 0.0, 0.1, OUT, "readonly.wav")
        report["overwrite_readonly"] = "OK"
    except sa.AudioError as exc:
        report["overwrite_readonly"] = f"AudioError: {exc}"
    # 目标是目录
    (OUT / "dir.wav").mkdir()
    try:
        sa.export_clip(a, 0.0, 0.1, OUT, "dir.wav")
        report["target_is_dir"] = "OK"
    except sa.AudioError as exc:
        report["target_is_dir"] = f"AudioError: {exc}"
    # 输出目录只读
    rodir = OUT / "rodir"
    rodir.mkdir()
    rodir.chmod(0o555)
    try:
        sa.export_clip(a, 0.0, 0.1, rodir, "x.wav")
        report["readonly_dir"] = "OK"
    except sa.AudioError as exc:
        report["readonly_dir"] = f"AudioError: {exc}"
    rodir.chmod(0o755)
    # 输出路径是文件
    fdir = OUT / "filedir"
    fdir.write_bytes(b"x")
    try:
        sa.export_clip(a, 0.0, 0.1, fdir, "x.wav")
        report["outdir_is_file"] = "OK"
    except sa.AudioError as exc:
        report["outdir_is_file"] = f"AudioError: {exc}"
    report["leftovers_after_failures"] = sorted(p.name for p in OUT.rglob("*") if p.name.endswith(".tmp"))
    report["final_listing"] = sorted(str(p.relative_to(OUT)) for p in OUT.rglob("*"))
    (HERE / "f13.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())