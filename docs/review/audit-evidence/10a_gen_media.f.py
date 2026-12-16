"""F 组实验 f10a：生成快门声边界输入素材（用主机完整版 ffmpeg 与纯 Python 构造 WAV）。

输出目录 build/audit-exp-f/media/。不改动仓库被跟踪文件。
"""
from __future__ import annotations

import math
import os
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEDIA = HERE / "media"
FF = "/usr/bin/ffmpeg"


def run(args: list[str]) -> tuple[int, str]:
    p = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *args],
                       capture_output=True, text=True)
    return p.returncode, (p.stderr or "").strip()


def tone(sr: int, seconds: float, freq: float = 440.0, amp: float = 0.999, ch: int = 2) -> list[list[int]]:
    n = int(sr * seconds)
    out = []
    for c in range(ch):
        col = []
        for i in range(n):
            v = math.sin(2 * math.pi * freq * i / sr) * amp
            if c == 1:
                v *= 0.5
            col.append(v)
        out.append(col)
    return out


def wav_bytes(chs: list[list[int]], sr: int, bits: int, tag: int = 1, *, riff_size=None,
              data_size=None, fmt_extra: bytes = b"", omit: set[str] = set(),
              extra_chunks: tuple = (), riff: bytes = b"RIFF", wave_id: bytes = b"WAVE",
              byte_rate=None, block_align=None, raw: bytes | None = None, enc_tag: int | None = None) -> bytes:
    """手工拼 RIFF/WAV，允许故意写错字段。raw 非空时直接当 data 块内容。enc_tag 是 data 块实际编码。"""
    n = len(chs[0])
    c = len(chs)
    enc = tag if enc_tag is None else enc_tag
    if raw is not None:
        data = bytearray(raw)
        n_frames = 0
    else:
        n_frames = n
    if raw is not None:
        pass
    elif enc == 1 and bits == 8:
        data = bytearray()
        for i in range(n):
            for col in chs:
                data.append(int(round((max(-1.0, min(1.0, col[i])) + 1.0) * 127.5)) & 0xFF)
    elif enc == 1 and bits == 16:
        data = bytearray()
        for i in range(n):
            for col in chs:
                data += struct.pack("<h", int(round(max(-1.0, min(1.0, col[i])) * 32767)))
    elif enc == 1 and bits == 24:
        data = bytearray()
        for i in range(n):
            for col in chs:
                v = int(round(max(-1.0, min(1.0, col[i])) * 8388607)) & 0xFFFFFF
                data += struct.pack("<I", v)[:3]
    elif enc == 1 and bits == 32:
        data = bytearray()
        for i in range(n):
            for col in chs:
                data += struct.pack("<i", int(round(max(-1.0, min(1.0, col[i])) * 2147483647)))
    elif enc == 3 and bits == 32:
        data = bytearray()
        for i in range(n):
            for col in chs:
                data += struct.pack("<f", col[i])
    elif enc == 3 and bits == 64:
        data = bytearray()
        for i in range(n):
            for col in chs:
                data += struct.pack("<d", col[i])
    else:
        raise ValueError((tag, bits))
    if raw is None and n == 0:
        data = bytearray()
    ba = block_align if block_align is not None else c * bits // 8
    br = byte_rate if byte_rate is not None else sr * ba
    fmt = struct.pack("<HHIIHH", tag, c, sr, br, ba, bits) + fmt_extra
    chunks = b""
    if "fmt" not in omit:
        chunks += b"fmt " + struct.pack("<I", len(fmt)) + fmt + (b"\x00" if len(fmt) & 1 else b"")
    for cid, payload in extra_chunks:
        chunks += cid + struct.pack("<I", len(payload)) + payload + (b"\x00" if len(payload) & 1 else b"")
    if "data" not in omit:
        ds = len(data) if data_size is None else data_size
        chunks += b"data" + struct.pack("<I", ds) + bytes(data) + (b"\x00" if len(data) & 1 else b"")
    rs = (4 + len(wave_id) + len(chunks)) if riff_size is None else riff_size
    return riff + struct.pack("<I", rs) + wave_id + chunks


def write(name: str, payload: bytes) -> None:
    p = MEDIA / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(payload)


def main() -> int:
    if MEDIA.exists():
        shutil.rmtree(MEDIA)
    MEDIA.mkdir(parents=True)
    # ---- 1. 纯 Python 构造的 WAV ----
    t = tone(48000, 0.5)
    write("w_empty.wav", b"")
    full = wav_bytes(t, 48000, 16)
    write("w_truncated_half.wav", full[: len(full) // 2])
    write("w_truncated_header_only.wav", full[:44])
    write("w_datasize_zero.wav", wav_bytes(t, 48000, 16, data_size=0))
    write("w_datasize_ffffffff.wav", wav_bytes(t, 48000, 16, data_size=0xFFFFFFFF))
    write("w_riffsize_wrong.wav", wav_bytes(t, 48000, 16, riff_size=1000))
    write("w_trailing_junk.wav", full + b"JUNKJUNKJUNK")
    write("w_garbage_after_header.wav", b"RIFF" + struct.pack("<I", 100000) + b"WAVE" + os.urandom(99988))
    write("w_no_fmt.wav", wav_bytes(t, 48000, 16, omit={"fmt"}))
    write("w_no_data.wav", wav_bytes(t, 48000, 16, omit={"data"}))
    write("w_fmt_size_12.wav", b"RIFF" + struct.pack("<I", 36) + b"WAVE" + b"fmt " + struct.pack("<I", 12)
          + struct.pack("<HHII", 1, 2, 48000, 192000) + b"data" + struct.pack("<I", 0) )
    write("w_duplicate_data.wav", wav_bytes(t, 48000, 16, extra_chunks=((b"data", b"\x00" * 8),)))
    # JUNK 块声明 0xFFFFFFFF 字节但文件没有那么多内容
    write("w_chunk_overflow.wav", b"RIFF" + struct.pack("<I", 0xFFFFFFFE) + b"WAVE" + b"JUNK" + struct.pack("<I", 0xFFFFFFFF))
    write("w_zero_chunk_tail.wav", full + b"JUNK" + struct.pack("<I", 0))
    # 以下四个的 data 块内容不是对应编码的有效数据，只看头部格式走的路径与报错
    write("w_format_ulaw.wav", wav_bytes(t, 48000, 8, tag=7, raw=bytes((i * 7 + 0x55) & 0xFF for i in range(48000))))
    write("w_format_alaw.wav", wav_bytes(t, 48000, 8, tag=6, raw=bytes((i * 5 + 0xD5) & 0xFF for i in range(48000))))
    write("w_format_mpeg_layer3.wav", wav_bytes(t, 48000, 16, tag=0x55, raw=os.urandom(48000)))
    ext = struct.pack("<HHI", 22, 24, 0x3)  # cbSize=22, validBits, channel mask FL|FR
    ext += struct.pack("<H", 0)  # subformat tag at offset 24 of fmt payload: PCM
    ext += b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"  # KSDATAFORMAT_SUBTYPE_PCM
    write("w_format_extensible_pcm24.wav", wav_bytes(t, 48000, 24, tag=0xFFFE, fmt_extra=ext, enc_tag=1))
    extf = struct.pack("<HHI", 22, 32, 0x3) + struct.pack("<H", 3) + b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
    write("w_format_extensible_float32.wav", wav_bytes(t, 48000, 32, tag=0xFFFE, fmt_extra=extf, enc_tag=3))
    # 多声道
    for ch in (3, 4, 6, 8, 32, 64):
        write(f"w_{ch}ch.wav", wav_bytes(tone(48000, 0.25, ch=ch), 48000, 16))
    write("w_65ch.wav", wav_bytes(tone(48000, 0.02, ch=65), 48000, 16))
    write("w_0ch.wav", wav_bytes(t, 48000, 16).replace(struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16),
                                                        struct.pack("<HHIIHH", 1, 0, 48000, 192000, 4, 16), 1))
    # 采样率
    write("w_rate_1hz.wav", wav_bytes(tone(1, 3.0), 1, 16))
    write("w_rate_100hz.wav", wav_bytes(tone(100, 0.5), 100, 16))
    write("w_rate_3999hz.wav", wav_bytes(tone(3999, 0.5), 3999, 16))
    write("w_rate_4000hz.wav", wav_bytes(tone(4000, 0.5), 4000, 16))
    write("w_rate_8000hz.wav", wav_bytes(tone(8000, 0.5), 8000, 16))
    write("w_rate_44100hz.wav", wav_bytes(tone(44100, 0.5), 44100, 16))
    write("w_rate_192000hz.wav", wav_bytes(tone(192000, 0.25), 192000, 16))
    write("w_rate_384000hz.wav", wav_bytes(tone(384000, 0.1), 384000, 16))
    write("w_rate_1000000hz.wav", wav_bytes(tone(1000000, 0.02), 1000000, 16))
    write("w_rate_0hz.wav", wav_bytes(tone(48000, 0.1), 48000, 16).replace(
        struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16), struct.pack("<HHIIHH", 1, 2, 0, 0, 4, 16), 1))
    write("w_rate_max_dword.wav", wav_bytes(tone(48000, 0.1), 48000, 16).replace(
        struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16), struct.pack("<HHIIHH", 1, 2, 0xFFFFFFFF, 0xFFFFFFFF, 4, 16), 1))
    # 极短
    write("w_0frames.wav", wav_bytes(t, 48000, 16, raw=b""))
    for nf in (1, 2, 3, 10, 47, 48, 96, 100):
        write(f"w_{nf}frames.wav", wav_bytes(tone(48000, nf / 48000.0), 48000, 16))
    # 静音、近满幅、浮点越界、NaN
    sil = [[0.0] * 24000, [0.0] * 24000]
    write("w_silence.wav", wav_bytes(sil, 48000, 16))
    tiny = [[1e-9] * 24000, [-1e-9] * 24000]
    write("w_silence_tiny.wav", wav_bytes(tiny, 48000, 16))
    square = [[1.0, -1.0] * 12000, [1.0, -1.0] * 12000]
    write("w_near_full_int16_square.wav", wav_bytes(square, 48000, 16))
    write("w_near_full_sine.wav", wav_bytes(tone(48000, 0.5, amp=0.9999), 48000, 16))
    over = [[4.0 * math.sin(i) for i in range(24000)], [-2.5] * 24000]
    write("w_float32_over.wav", wav_bytes(over, 48000, 32, tag=3))
    nan = [[math.nan] * 100 + [math.inf] * 100 + [-math.inf] * 100 + [math.sin(i / 10) for i in range(23700)],
           [1.0] * 24000]
    write("w_float32_nan_inf.wav", wav_bytes(nan, 48000, 32, tag=3))
    write("w_float64.wav", wav_bytes(t, 48000, 64, tag=3))
    write("w_int32.wav", wav_bytes(t, 48000, 32))
    write("w_int24.wav", wav_bytes(t, 48000, 24))
    write("w_uint8.wav", wav_bytes(t, 48000, 8))
    write("w_int16_mono.wav", wav_bytes([t[0]], 48000, 16))
    write("w_odd_datasize.wav", wav_bytes(t, 48000, 16)[:-1])
    write("w_data_before_fmt.wav", b"RIFF" + struct.pack("<I", 4 + (8 + 4 + 96000) + (8 + 16)) + b"WAVE"
          + b"data" + struct.pack("<I", 96000) + wav_bytes(t, 48000, 16)[44:44 + 96000]
          + b"fmt " + struct.pack("<I", 16) + struct.pack("<HHIIHH", 1, 2, 48000, 192000, 4, 16))
    write("w_fmt18_cbz0.wav", wav_bytes(t, 48000, 16, fmt_extra=b"\x00\x00"))
    # RF64 / W64 / 错误的 RIFF 标识
    body = full[12:]
    rf64 = b"RF64" + struct.pack("<I", 0xFFFFFFFF) + b"WAVE" + b"ds64" + struct.pack("<I", 28) + struct.pack("<QQQI", len(full) - 8, len(full) - 8, 96000, 0) + body
    write("w_rf64.wav", rf64)
    # ---- 2. 主机 ffmpeg 生成的压缩格式与视频 ----
    src = str(MEDIA / "w_near_full_sine.wav")
    jobs = {
        "a_aac.m4a": ["-i", src, "-c:a", "aac", "-b:a", "128k"],
        "a_aac_5ch.m4a": ["-i", src, "-c:a", "aac", "-ac", "5", "-b:a", "128k"],
        "a_aac_adts.aac": ["-i", src, "-c:a", "aac", "-b:a", "96k", "-f", "adts"],
        "a_mp3_cbr.mp3": ["-i", src, "-c:a", "libmp3lame", "-b:a", "128k"],
        "a_mp3_vbr.mp3": ["-i", src, "-c:a", "libmp3lame", "-q:a", "5", "-id3v2_version", "3"],
        "a_mp3_8khz.mp3": ["-i", src, "-c:a", "libmp3lame", "-ar", "8000", "-ac", "1", "-b:a", "16k"],
        "a_flac.flac": ["-i", src, "-c:a", "flac"],
        "a_flac_192k.flac": ["-i", src, "-c:a", "flac", "-ar", "192000"],
        "a_flac_24bit.flac": ["-i", src, "-c:a", "flac", "-sample_fmt", "s32", "-ar", "96000"],
        "a_opus.opus": ["-i", src, "-c:a", "libopus", "-b:a", "48k"],
        "a_opus_5ch.opus": ["-i", src, "-c:a", "libopus", "-ac", "5", "-b:a", "96k"],
        "a_vorbis.ogg": ["-i", src, "-c:a", "libvorbis", "-q:a", "3"],
        "a_opus.webm": ["-i", src, "-c:a", "libopus", "-b:a", "48k"],
        "a_wma.wma": ["-i", src, "-c:a", "wmav2", "-b:a", "64k"],
        "a_ac3.ac3": ["-i", src, "-c:a", "ac3", "-b:a", "96k"],
        "a_alac.m4a": ["-i", src, "-c:a", "alac"],
        "a_aiff16.aiff": ["-i", src, "-c:a", "pcm_s16be", "-f", "aiff"],
        "a_aiff24.aif": ["-i", src, "-c:a", "pcm_s24be", "-f", "aiff"],
        "a_aiff32f.aif": ["-i", src, "-c:a", "pcm_f32be", "-f", "aiff"],
        "a_wavpack.wv": ["-i", src, "-c:a", "wavpack"],
        "a_pcm24.wav": ["-i", src, "-c:a", "pcm_s24le"],
        "a_pcm32.wav": ["-i", src, "-c:a", "pcm_s32le"],
        "a_f32.wav": ["-i", src, "-c:a", "pcm_f32le"],
        "a_f64.wav": ["-i", src, "-c:a", "pcm_f64le"],
        "a_f32_192k.wav": ["-i", src, "-c:a", "pcm_f32le", "-ar", "192000"],
        "a_pcm_mulaw.wav": ["-i", src, "-c:a", "pcm_mulaw"],
        "a_adpcm_ima.wav": ["-i", src, "-c:a", "adpcm_ima_wav"],
        "a_adpcm_ms.wav": ["-i", src, "-c:a", "adpcm_ms"],
        "a_mp2.mp2": ["-i", src, "-c:a", "mp2", "-b:a", "96k"],
        "a_dts.dts": ["-i", src, "-c:a", "dca", "-b:a", "96k"],
        "a_mlp.mlp": ["-i", src, "-c:a", "mlp"],
        "a_truehd.thd": ["-i", src, "-c:a", "truehd"],
        "a_ac3_eac3.eac3": ["-i", src, "-c:a", "eac3"],
        "a_mp3_dash.mp3": ["-i", src, "-c:a", "libmp3lame"],
        "a_ape_like.bin": ["-i", src, "-c:a", "flac", "-f", "flac"],
    }
    for name, args in jobs.items():
        rc, err = run([*args, str(MEDIA / name)])
        if rc != 0:
            print("GENFAIL", name, err[:200])
    # 特殊名字
    (MEDIA / "names").mkdir(parents=True, exist_ok=True)
    for name in ["-dash leading.mp3", "中文 文件名.mp3", "a b'c(d)&e^f%g.mp3", "it's.mp3", "semi;colon.mp3"]:
        rc, err = run(["-i", src, "-c:a", "libmp3lame", "-b:a", "64k", str(MEDIA / "names" / name)])
        if rc != 0:
            print("GENFAIL", name, err[:200])
    (MEDIA / "names" / "not audio.txt").write_text("hello", encoding="utf-8")
    (MEDIA / "names" / "dir.mp3").mkdir()
    # 视频
    base = ["-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=3", "-f", "lavfi", "-i",
            "sine=frequency=880:sample_rate=48000:duration=3"]
    vid = {
        "v_mp4.mp4": ["-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "64k"],
        "v_mov.mov": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le"],
        "v_mkv.mkv": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "libmp3lame"],
        "v_avi.avi": ["-c:v", "mpeg4", "-c:a", "libmp3lame"],
        "v_webm.webm": ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-c:a", "libopus"],
        "v_3gp.3gp": ["-c:v", "h263", "-c:a", "aac", "-b:a", "32k", "-f", "3gp"],
        "v_mts.mts": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "ac3", "-b:a", "96k", "-f", "mpegts"],
        "v_m2ts_h265.m2ts": ["-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-f", "mpegts"],
        "v_flv.flv": ["-c:v", "flv", "-c:a", "aac"],
        "v_mpg.mpg": ["-c:v", "mpeg2video", "-c:a", "mp2", "-f", "mpeg"],
        "v_m4v.mp4": ["-c:v", "mpeg4", "-c:a", "aac"],
        "v_noaudio.mp4": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an"],
        "v_noaudio.mkv": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an"],
        "v_subtitle_only.mkv": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an",
                                "-f", "lavfi", "-i", "sine=frequency=1:duration=0", "-map", "0:v", "-map", "2:a"],
        "v_mp4_pcm32.mp4": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "pcm_s32le"],
        "v_mp4_alac.mp4": ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "alac"],
    }
    for name, args in vid.items():
        if name == "v_subtitle_only.mkv":
            continue
        rc, err = run([*base, *args, str(MEDIA / name)])
        if rc != 0:
            print("GENFAIL", name, err[:200])
    # 损坏的视频：截断 60%
    for name in ("v_mp4.mp4", "v_mkv.mkv", "a_aac.m4a", "a_mp3_cbr.mp3", "a_flac.flac"):
        raw = (MEDIA / name).read_bytes()
        write("corrupt_trunc60_" + name, raw[: int(len(raw) * 0.6)])
    # 只含垃圾的伪容器
    write("v_garbage.mp4", os.urandom(200000))
    write("a_garbage.flac", os.urandom(50000))
    # 超长视频：31 分钟，1 fps 小画面 + 低码率 AAC
    long_base = ["-f", "lavfi", "-i", "testsrc=size=32x32:rate=1:duration=1865", "-f", "lavfi", "-i",
                 "sine=frequency=880:sample_rate=48000:duration=1865"]
    rc, err = run([*long_base, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "16k",
                   str(MEDIA / "v_long_31min.mp4")])
    print("long rc", rc, err[:200])
    # 超长音频：31 分钟 MP3（8 kHz 单声道 8 kbps 很小）
    rc, err = run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=8000:duration=1865", "-c:a", "libmp3lame",
                   "-b:a", "8k", str(MEDIA / "a_long_31min.mp3")])
    print("long audio rc", rc, err[:200])
    # 1.5 秒整与略超：用于裁剪边界
    rc, err = run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5", "-c:a", "pcm_s16le",
                   str(MEDIA / "a_1p5s.wav")])
    rc, err = run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2.0", "-c:a", "pcm_s16le",
                   str(MEDIA / "a_2s.wav")])
    total = sum(1 for _ in MEDIA.rglob("*") if _.is_file())
    print("files", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())