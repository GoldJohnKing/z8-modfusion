"""快门声音频处理测试（z8aio_gui.shutter_audio）。"""

from __future__ import annotations

import array
import base64
import io
import itertools
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from z8aio_gui import shutter_audio
from z8aio_gui.shutter_audio import (
    FADE_SECONDS,
    MAX_FILENAME_LENGTH,
    MAX_FRAMES,
    MAX_PCM_BYTES,
    TARGET_PEAK_DB,
    TARGET_SAMPLE_RATE,
    AudioData,
    AudioError,
    compute_peaks,
    decode_audio,
    export_clip,
    ffmpeg_version,
    find_ffmpeg_executable,
    render_clip,
    suggest_filename,
    validate_output_filename,
)


def _write_wav(
    path: Path,
    samples: list[tuple[float, ...]],
    *,
    sample_rate: int = 48000,
    sampwidth: int = 2,
    float_format: bool = False,
) -> Path:
    channels = len(samples[0])
    if float_format:
        assert sampwidth == 4
        raw = b"".join(
            struct.pack("<" + "f" * channels, *frame)
            for frame in samples
        )
        bits = 32
        fmt_tag = 3
    else:
        bits = sampwidth * 8
        if sampwidth == 1:
            raw = bytes(round(max(-1.0, min(1.0, v)) * 127 + 128) for frame in samples for v in frame)
        elif sampwidth == 2:
            raw = b"".join(struct.pack("<" + "h" * channels, *(round(max(-1.0, min(1.0, v)) * 32767) for v in frame)) for frame in samples)
        elif sampwidth == 3:
            buf = bytearray()
            for frame in samples:
                for v in frame:
                    n = round(max(-1.0, min(1.0, v)) * 8388607)
                    if n < 0:
                        n += 1 << 24
                    buf.extend((n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF))
            raw = bytes(buf)
        elif sampwidth == 4:
            raw = b"".join(struct.pack("<" + "i" * channels, *(round(max(-1.0, min(1.0, v)) * 2147483647) for v in frame)) for frame in samples)
        else:
            raise AssertionError(sampwidth)
        fmt_tag = 1
    block_align = channels * (bits // 8)
    byte_rate = sample_rate * block_align
    fmt = struct.pack("<HHIIHH", fmt_tag, channels, sample_rate, byte_rate, block_align, bits)
    data_size = len(raw)
    riff_size = 4 + (8 + len(fmt)) + (8 + data_size)
    path.write_bytes(
        b"RIFF" + struct.pack("<I", riff_size) + b"WAVE"
        + b"fmt " + struct.pack("<I", len(fmt)) + fmt
        + b"data" + struct.pack("<I", data_size) + raw
    )
    return path


def _sine_frames(frames: int, channels: int = 1, freq: float = 1000.0, rate: int = 48000, amp: float = 0.5) -> list[tuple[float, ...]]:
    return [
        tuple(amp * math.sin(2 * math.pi * freq * i / rate) for _ in range(channels))
        for i in range(frames)
    ]


def test_render_clip_transcodes_mono_44k_to_48k_stereo_canonical_wav(tmp_path):
    src = _write_wav(tmp_path / "mono44k.wav", _sine_frames(22050, 1, 1000.0, 44100, 0.4), sample_rate=44100)
    audio = decode_audio(src)
    assert audio.sample_rate == 44100
    assert audio.channel_count == 1
    assert audio.frame_count == 22050
    assert audio.duration == pytest.approx(0.5)

    clip = render_clip(audio, 0.0, 0.5)
    assert clip.sample_rate == TARGET_SAMPLE_RATE == 48000
    assert clip.channels == 2
    assert clip.frame_count == 24000
    assert len(clip.samples) == 2
    assert list(clip.samples[0]) == list(clip.samples[1])
    assert clip.peak_db == pytest.approx(TARGET_PEAK_DB, abs=0.02)

    raw = clip.to_wav_bytes()
    assert len(raw) <= 524288
    assert raw[:4] == b"RIFF"
    assert struct.unpack_from("<I", raw, 4)[0] == len(raw) - 8
    assert raw[8:12] == b"WAVE"
    fmt_id, fmt_size = struct.unpack_from("<4sI", raw, 12)
    assert fmt_id == b"fmt "
    assert fmt_size == 16
    tag, channels, rate, byte_rate, align, bits = struct.unpack_from("<HHIIHH", raw, 20)
    assert (tag, channels, rate, byte_rate, align, bits) == (1, 2, 48000, 192000, 4, 16)
    data_id, data_size = struct.unpack_from("<4sI", raw, 36)
    assert data_id == b"data"
    assert data_size == 24000 * 4
    assert data_size % 4 == 0
    assert data_size <= MAX_PCM_BYTES

    with wave.open(io.BytesIO(raw), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (2, 2, 48000, 24000)
    assert clip.pcm_bytes == clip.to_wav_bytes()[44:]


def test_fade_starts_and_ends_at_silence_then_normalizes(tmp_path):
    frames = 4800
    src = _write_wav(tmp_path / "flat.wav", [(0.25, 0.25)] * frames)
    clip = render_clip(decode_audio(src), 0.0, 0.1)
    assert clip.fade_seconds == FADE_SECONDS == 0.002
    assert round(FADE_SECONDS * 48000) == 96
    fade_frames = round(FADE_SECONDS * 48000)
    for ch in clip.samples:
        assert ch[0] == 0
        assert ch[-1] == 0
        # 淡入段从静音单调上升，淡出段对称下降
        first = [abs(v) for v in ch[:fade_frames]]
        assert all(b >= a for a, b in itertools.pairwise(first))
        last = [abs(v) for v in ch[-fade_frames:]]
        assert all(b <= a for a, b in itertools.pairwise(last))
        # 淡入结束后到达正常电平
        assert abs(ch[fade_frames]) == max(abs(v) for v in ch) or abs(ch[fade_frames]) > 0.9 * max(abs(v) for v in ch)
    assert clip.peak_db == pytest.approx(TARGET_PEAK_DB, abs=0.02)


def test_normalization_matches_for_quiet_and_loud_inputs(tmp_path):
    quiet = _write_wav(tmp_path / "quiet.wav", _sine_frames(4800, 1, 500.0, 48000, 0.05))
    loud = _write_wav(tmp_path / "loud.wav", _sine_frames(4800, 1, 500.0, 48000, 0.9))
    q = render_clip(decode_audio(quiet), 0.0, 0.1)
    l = render_clip(decode_audio(loud), 0.0, 0.1)
    q_peak = max(abs(v) for ch in q.samples for v in ch)
    l_peak = max(abs(v) for ch in l.samples for v in ch)
    assert q_peak == pytest.approx(l_peak, abs=1)
    assert q.peak_db == pytest.approx(l.peak_db, abs=0.02)
    assert q.peak_db == pytest.approx(TARGET_PEAK_DB, abs=0.02)
    assert q.gain_db > l.gain_db


def test_silent_input_stays_silent_without_division(tmp_path):
    src = _write_wav(tmp_path / "silent.wav", [(0.0, 0.0)] * 4800)
    clip = render_clip(decode_audio(src), 0.0, 0.1)
    assert all(v == 0 for ch in clip.samples for v in ch)
    assert clip.peak_db is None
    assert clip.gain_db == 0.0


def test_selection_length_limit_and_resample_cap(tmp_path):
    src = _write_wav(tmp_path / "long44k.wav", _sine_frames(88200, 1, 440.0, 44100, 0.5), sample_rate=44100)
    audio = decode_audio(src)
    with pytest.raises(AudioError):
        render_clip(audio, 0.1, 1.61)
    with pytest.raises(AudioError):
        render_clip(audio, -0.1, 0.5)
    with pytest.raises(AudioError):
        render_clip(audio, 0.5, 0.5)
    clip = render_clip(audio, 0.1, 1.6)
    assert clip.frame_count == MAX_FRAMES == 72000
    assert clip.frame_count * 4 <= MAX_PCM_BYTES


def test_stereo_channel_balance_is_preserved(tmp_path):
    src = _write_wav(tmp_path / "stereo.wav", [(0.2, -0.8)] * 4800)
    clip = render_clip(decode_audio(src), 0.0, 0.1)
    left_peak = max(abs(v) for v in clip.samples[0])
    right_peak = max(abs(v) for v in clip.samples[1])
    assert right_peak == pytest.approx(left_peak * 4, rel=0.002)
    assert min(clip.samples[1]) < 0


def test_decode_wav_bit_depths_and_float(tmp_path):
    frames = [(0.5, -0.25), (-0.75, 0.25)] * 10
    for name, width, ff in [
        ("u8.wav", 1, False),
        ("s16.wav", 2, False),
        ("s24.wav", 3, False),
        ("s32.wav", 4, False),
        ("f32.wav", 4, True),
    ]:
        path = _write_wav(tmp_path / name, frames, sample_rate=48000, sampwidth=width, float_format=ff)
        audio = decode_audio(path)
        assert audio.channel_count == 2
        assert audio.frame_count == 20
        assert audio.sample_rate == 48000
        tol = 0.01 if width == 1 else 0.002
        assert audio.channels[0][0] == pytest.approx(0.5, abs=tol)
        assert audio.channels[1][0] == pytest.approx(-0.25, abs=tol)
        assert audio.channels[0][1] == pytest.approx(-0.75, abs=tol)
    with pytest.raises(AudioError):
        decode_audio(tmp_path / "missing.wav")
    bad = tmp_path / "bad.wav"
    bad.write_bytes(b"not a wav file at all")
    with pytest.raises(AudioError):
        decode_audio(bad)


def test_decode_wave_format_extensible_and_odd_chunks(tmp_path):
    path = tmp_path / "extensible.wav"
    rate = 48000
    channels = 2
    bits = 16
    block_align = channels * bits // 8
    pcm = struct.pack("<hhhh", 16384, -16384, 0, 8192)
    fmt = struct.pack(
        "<HHIIHHHHI",
        0xFFFE,
        channels,
        rate,
        rate * block_align,
        block_align,
        bits,
        22,
        bits,
        3,
    ) + struct.pack("<IHH8B", 1, 0, 0x0010, 0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71)
    assert len(fmt) == 40
    body = (
        b"fmt " + struct.pack("<I", len(fmt)) + fmt
        + b"JUNK" + struct.pack("<I", 3) + b"abc" + b"\x00"
        + b"data" + struct.pack("<I", len(pcm)) + pcm
    )
    path.write_bytes(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body)
    audio = decode_audio(path)
    assert audio.sample_rate == 48000
    assert audio.channel_count == 2
    assert audio.frame_count == 2
    assert audio.channels[0][0] == pytest.approx(0.5, abs=0.001)
    assert audio.channels[1][0] == pytest.approx(-0.5, abs=0.001)


def test_decode_non_wav_requires_ffmpeg(tmp_path, monkeypatch):
    path = tmp_path / "sound.mp3"
    path.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00not-a-real-mp3")
    monkeypatch.setattr(shutter_audio, "find_ffmpeg_executable", lambda: None)
    with pytest.raises(AudioError, match="FFmpeg"):
        decode_audio(path)


def test_find_ffmpeg_uses_path_in_source_and_only_bundled_when_frozen(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(shutter_audio, "_is_compiled", lambda: False)
    monkeypatch.setattr(
        shutter_audio.shutil,
        "which",
        lambda name: "/fake/ffmpeg" if name == "ffmpeg" else None,
    )
    assert find_ffmpeg_executable() == "/fake/ffmpeg"
    monkeypatch.setattr(shutter_audio.shutil, "which", lambda _name: None)
    assert find_ffmpeg_executable() is None
    assert ffmpeg_version() is None

    bundled = tmp_path / "ffmpeg.exe"
    bundled.write_bytes(b"MZ")
    monkeypatch.setattr(shutter_audio, "_is_compiled", lambda: True)
    monkeypatch.setattr(
        shutter_audio, "_bundled_data_ffmpeg_path", lambda: bundled
    )
    assert find_ffmpeg_executable() == str(bundled)

    monkeypatch.setattr(
        shutter_audio, "_bundled_data_ffmpeg_path", lambda: None
    )
    monkeypatch.setattr(
        shutter_audio.shutil,
        "which",
        lambda name: "/fake/ffmpeg" if name == "ffmpeg" else None,
    )
    assert find_ffmpeg_executable() is None


def test_system_ffmpeg_is_usable_when_present():
    exe = find_ffmpeg_executable()
    if not exe:
        pytest.skip("当前环境没有系统 FFmpeg")
    assert Path(exe).is_file()
    assert ffmpeg_version(exe) is not None


def test_decode_non_wav_uses_system_ffmpeg(tmp_path):
    exe = find_ffmpeg_executable()
    if not exe:
        pytest.skip("当前环境没有可用的 FFmpeg")
    wav = _write_wav(
        tmp_path / "source.wav",
        _sine_frames(8820, 2, 880.0, 44100, 0.4),
        sample_rate=44100,
    )
    flac = tmp_path / "shutter.flac"
    completed = subprocess.run(
        [exe, "-v", "error", "-y", "-i", str(wav), str(flac)],
        capture_output=True,
        timeout=30,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0:
        pytest.skip(f"当前 FFmpeg 不能编码 FLAC：{completed.stderr[:120]!r}")
    audio = decode_audio(flac)
    assert audio.format_name == "FFmpeg"
    assert audio.sample_rate == 48000
    assert audio.channel_count == 2
    assert audio.duration == pytest.approx(0.2, abs=0.01)


def test_decode_video_extracts_audio_track(tmp_path):
    exe = find_ffmpeg_executable()
    if not exe:
        pytest.skip("当前环境没有可用的 FFmpeg")
    video = tmp_path / "clip.mp4"
    completed = subprocess.run(
        [
            exe,
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=32x32:d=0.3",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:sample_rate=44100:duration=0.3",
            "-shortest",
            "-c:v",
            "mpeg4",
            "-c:a",
            "aac",
            str(video),
        ],
        capture_output=True,
        timeout=30,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0:
        pytest.skip(f"当前 FFmpeg 不能生成测试视频：{completed.stderr[:120]!r}")
    audio = decode_audio(video)
    assert audio.format_name == "FFmpeg"
    assert audio.sample_rate == 48000
    assert audio.channel_count == 2
    assert audio.duration == pytest.approx(0.3, abs=0.06)


def test_export_errors_do_not_leak_output_directory(tmp_path):
    src = _write_wav(tmp_path / "in.wav", _sine_frames(4800, 1, 800.0, 48000, 0.3))
    audio = decode_audio(src)
    obstacle = tmp_path / "not-a-directory"
    obstacle.write_bytes(b"file")
    secret_dir = str(obstacle)
    with pytest.raises(AudioError) as caught:
        export_clip(audio, 0.0, 0.1, obstacle, "click.wav")
    assert secret_dir not in str(caught.value)
    assert "not-a-directory" not in str(caught.value)


def test_compute_peaks_shape_and_values(tmp_path):
    src = _write_wav(tmp_path / "p.wav", [(0.1, -0.4), (0.3, -0.2), (0.2, 0.5), (-0.6, 0.0)])
    audio = decode_audio(src)
    peaks = compute_peaks(audio, points=2)
    assert len(peaks) == 2
    lo0, hi0 = peaks[0]
    assert lo0 == pytest.approx(-0.4, abs=0.002)
    assert hi0 == pytest.approx(0.3, abs=0.002)
    lo1, hi1 = peaks[1]
    assert lo1 == pytest.approx(-0.6, abs=0.002)
    assert hi1 == pytest.approx(0.5, abs=0.002)
    ranged = compute_peaks(audio, points=2, start_frame=2, end_frame=4)
    assert len(ranged) == 2
    assert ranged[0] == pytest.approx((0.2, 0.5), abs=0.002)
    assert ranged[1] == pytest.approx((-0.6, 0.0), abs=0.002)
    assert compute_peaks(audio, points=2, start_frame=4, end_frame=4) == []
    assert compute_peaks(AudioData(Path("x"), 48000, (array.array("f"),), 16, "PCM")) == []


def test_validate_output_filename_rules():
    assert validate_output_filename("my sound-01.wav") == "my sound-01.wav"
    assert validate_output_filename("  My_Sound.WAV ") == "My_Sound.wav"
    assert validate_output_filename("a.wav") == "a.wav"
    longest = "a" * (MAX_FILENAME_LENGTH - 4) + ".wav"
    assert len(longest) == MAX_FILENAME_LENGTH
    assert validate_output_filename(longest) == longest

    bad_names = [
        "",
        "   ",
        "sound",
        ".wav",
        "中文.wav",
        "a/b.wav",
        "a\\b.wav",
        "bad:name.wav",
        "bad*name.wav",
        "bad?name.wav",
        'bad"name.wav',
        "bad<name.wav",
        "bad>name.wav",
        "bad|name.wav",
        "CON.wav",
        "com1.wav",
        "trailing .wav",
        "a" * (MAX_FILENAME_LENGTH - 3) + ".wav",
    ]
    for name in bad_names:
        with pytest.raises(AudioError):
            validate_output_filename(name)


def test_suggest_filename_is_ascii_and_safe(tmp_path):
    assert suggest_filename(Path("/tmp/My Click 01.wav")) == "My Click 01.wav"
    assert suggest_filename(tmp_path / "测试 快门.wav") == "shutter_sound.wav"
    assert suggest_filename(tmp_path / "CON.wav") == "sound_CON.wav"
    long = suggest_filename(tmp_path / ("x" * 200 + ".wav"))
    assert len(long) <= MAX_FILENAME_LENGTH
    assert long.endswith(".wav")


def test_export_clip_writes_valid_file_atomically_and_overwrites(tmp_path):
    src = _write_wav(tmp_path / "in.wav", _sine_frames(4800, 1, 800.0, 48000, 0.3))
    audio = decode_audio(src)
    out_dir = tmp_path / "CUSTOM_SOUND"
    result = export_clip(audio, 0.0, 0.1, out_dir, "click.wav")
    assert result.path == out_dir / "click.wav"
    assert result.path.is_file()
    assert not [p for p in out_dir.iterdir() if p.name.endswith(".tmp")]
    raw = result.path.read_bytes()
    assert struct.unpack_from("<I", raw, 4)[0] == len(raw) - 8
    assert (struct.unpack_from("<I", raw, 40)[0]) == 4800 * 4
    assert result.clip.peak_db == pytest.approx(TARGET_PEAK_DB, abs=0.02)

    result2 = export_clip(audio, 0.0, 0.05, out_dir, "click.WAV")
    assert result2.path == out_dir / "click.wav"
    assert struct.unpack_from("<I", result2.path.read_bytes(), 40)[0] == 2400 * 4
    with pytest.raises(AudioError):
        export_clip(audio, 0.0, 0.1, out_dir, "../escape.wav")


def test_decode_wav_checks_cancellation_while_reading(tmp_path):
    src = _write_wav(
        tmp_path / "long.wav",
        _sine_frames(160000, 1, 440.0, 48000, 0.2),
    )
    calls = 0

    def should_cancel():
        nonlocal calls
        calls += 1
        return calls > 2

    with pytest.raises(AudioError, match="取消"):
        decode_audio(src, should_cancel=should_cancel)
    assert calls <= 5


def test_compressed_wav_falls_back_to_ffmpeg(tmp_path, monkeypatch):
    path = tmp_path / "compressed.wav"
    channels = 2
    bits = 4
    fmt = struct.pack("<HHIIHH", 2, channels, 48000, 48000, 2, bits)
    raw = b"\x00" * 16
    path.write_bytes(
        b"RIFF"
        + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(raw))
        + b"WAVE"
        + b"fmt " + struct.pack("<I", len(fmt)) + fmt
        + b"data" + struct.pack("<I", len(raw)) + raw
    )
    sentinel = AudioData(
        path,
        48000,
        (array.array("f", [0.1]), array.array("f", [0.1])),
        16,
        "FFmpeg",
    )
    called = []

    def fake_decode(target, *, should_cancel=None, peak_points=None):
        called.append((target, should_cancel, peak_points))
        return sentinel

    monkeypatch.setattr(shutter_audio, "_decode_with_ffmpeg", fake_decode)
    audio = decode_audio(path, peak_points=3)
    assert audio is sentinel
    assert called and called[0][0] == path
    assert called[0][2] == 3


def test_multichannel_wav_falls_back_to_ffmpeg(tmp_path, monkeypatch):
    path = tmp_path / "surround.wav"
    channels = 3
    bits = 16
    fmt = struct.pack("<HHIIHH", 1, channels, 48000, 48000 * 6, 6, bits)
    raw = struct.pack("<hhh", 1000, 2000, 3000)
    path.write_bytes(
        b"RIFF"
        + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(raw))
        + b"WAVE"
        + b"fmt " + struct.pack("<I", len(fmt)) + fmt
        + b"data" + struct.pack("<I", len(raw)) + raw
    )
    sentinel = AudioData(
        path,
        48000,
        (array.array("f", [0.1]), array.array("f", [0.1])),
        32,
        "FFmpeg",
    )
    monkeypatch.setattr(
        shutter_audio,
        "_decode_with_ffmpeg",
        lambda *_args, **_kwargs: sentinel,
    )
    assert decode_audio(path) is sentinel


def test_system_ffmpeg_decodes_compressed_wav(tmp_path):
    exe = find_ffmpeg_executable()
    if not exe:
        pytest.skip("当前环境没有系统 FFmpeg")
    wav = _write_wav(
        tmp_path / "source.wav",
        _sine_frames(9600, 2, 440.0, 48000, 0.4),
    )
    compressed = tmp_path / "compressed.wav"
    completed = subprocess.run(
        [exe, "-v", "error", "-y", "-i", str(wav), "-c:a", "adpcm_ms", str(compressed)],
        capture_output=True,
        timeout=30,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if completed.returncode != 0:
        pytest.skip(f"当前 FFmpeg 不能编码 ADPCM WAV：{completed.stderr[:120]!r}")
    audio = decode_audio(compressed)
    assert audio.format_name == "FFmpeg"
    assert audio.sample_rate == 48000
    assert audio.channel_count == 2
    assert audio.duration == pytest.approx(0.2, abs=0.02)


def test_decode_audio_collects_peaks_when_requested(tmp_path):
    src = _write_wav(tmp_path / "peaks.wav", [(0.1, -0.4), (0.3, -0.2), (0.2, 0.5)])
    audio = decode_audio(src, peak_points=2)
    assert audio.peaks is not None
    expected = compute_peaks(audio, 2)
    assert len(audio.peaks) == len(expected) == 2
    for got, want in zip(audio.peaks, expected, strict=True):
        assert got[0] == pytest.approx(want[0], abs=1e-6)
        assert got[1] == pytest.approx(want[1], abs=1e-6)

    long_src = _write_wav(tmp_path / "fine.wav", [(0.5, -0.5)] * 10000)
    long_audio = decode_audio(long_src, peak_points=1)
    assert long_audio.peaks is not None and len(long_audio.peaks) == 1
    low, high = long_audio.peaks[0]
    assert low == pytest.approx(-0.5, abs=0.001)
    assert high == pytest.approx(0.5, abs=0.001)


def test_decode_rejects_audio_longer_than_limit(tmp_path, monkeypatch):
    src = _write_wav(tmp_path / "short.wav", [(0.1, 0.1)] * 100)
    monkeypatch.setattr(shutter_audio, "MAX_DECODED_SECONDS", 0.001)
    with pytest.raises(AudioError, match="超过"):
        decode_audio(src)


def test_suggest_filename_rechecks_reserved_name_after_truncation(tmp_path):
    name = suggest_filename(tmp_path / ("CON" + " " * 104 + "x.wav"))
    assert validate_output_filename(name) == name
    assert len(name) <= MAX_FILENAME_LENGTH


_TINY_MP3_BASE64 = (
    "SUQzBAAAAAAAIlRTU0UAAAAOAAADTGF2ZjYyLjMuMTAwAAAAAAAAAAAAAAD/40jAAAAAAAAAAAAA"
    "SW5mbwAAAA8AAAADAAAEgACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgIDAwMDAwMDA"
    "wMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMD/////////////////////////////////////////"
    "//8AAAAATGF2YzYyLjExAAAAAAAAAAAAAAAAJAPgAAAAAAAABIA8+3zmAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/40jEADbzvmgK"
    "ZszpDAR15LEd9OJZPucCQoYEgmOHBMP7ksS42xLLfnAkRQCATKpCYr4cxHsyIZuwXAaLUYCA8K50"
    "DSNPwvNS9eDJTAQss0ZglHAuprpmLBSSCN6fbKIS78dd+aikTkcopYforcoil21GJz68by5K59iw"
    "tDkAiWIIYeT1yafPJoQYQxiCEHk7cmnZ5NCDCGQQQg8ndnp3aaEGIRBCItO7PTu04iEIgyIu7u7u"
    "7iIiIiIu7smndpoQYhEEEIsndnp3acQYhEGRF3dnh4eAAAAAAYeHh4eAAAAAIw8PHh5AAYBvgAB1"
    "G6Vi1tDJ6yU9pc5U4hmUfHR9sBKVWOSbS5JPcSiUj4lE66EDY2sOIHXGwEhS0Dqpnur/40jENzLE"
    "RoS2ZkbtRG4u1DaiRnuHCkMAGy8bIzbwAX+Viqt2XbJrbguLhQuTIeRKHreENS7c1Gb3ZTLdblN7"
    "lam7qmtfcpefVs/ulGIMBHAIVQQCWFE9CkTCvAhVgCRhRMoUigq7HYpGqygJLBVIMaxYarDUljUm"
    "NYsOlDWLGpMaksakxrFh0oaksakxrFI1Waksakx2KRqsoUuCvCuCsfk7vwAFayyggYMFZZQQMGCs"
    "sLKLLKLZ2cossp2diyizSiyiziwIDEgR6C83yaceQWiSNKOLKLKLKLBAgcssslllBAwQKyyyyWWW"
    "UFLLLLJZZZZLLKCBggQOWWAwQKyyyyWWUEDBAgcssBggVlllBArLLLJZZQQMECByywGCBA7/40jE"
    "fycL9fy+GYZ1WWAwQKyywGCBWWWAwQKyyygpVVVVTTTTRVVVVTSqTEFNRTMuMTAxIChiZXRhIDMp"
    "qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"
    "qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"
    "qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqq"
    "qqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqo="
)


@pytest.mark.skipif(sys.platform != "win32", reason="只在 Windows 执行内嵌 FFmpeg 烟雾测试")
def test_windows_bundled_slim_ffmpeg_decodes_mp3_smoke(tmp_path, monkeypatch):
    exe = REPO_ROOT / "build" / "ffmpeg-slim" / "win64" / "ffmpeg.exe"
    if not exe.is_file():
        pytest.skip("尚未构建精简 FFmpeg 可执行文件")
    assert ffmpeg_version(str(exe)) == "9.0.2"
    path = tmp_path / "tiny.mp3"
    path.write_bytes(base64.b64decode(_TINY_MP3_BASE64))
    monkeypatch.setattr(shutter_audio, "find_ffmpeg_executable", lambda: str(exe))
    audio = decode_audio(path, peak_points=16)
    assert audio.format_name == "FFmpeg"
    assert audio.sample_rate == 48000
    assert audio.channel_count == 2
    assert 0.005 < audio.duration < 0.2
    assert audio.peaks is not None and len(audio.peaks) == 16
