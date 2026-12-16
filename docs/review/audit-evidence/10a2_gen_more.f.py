"""F 组实验 f10a 补充：修正 EXTENSIBLE PCM24 测试文件，补几个极短与特殊样本。"""
from __future__ import annotations
import math, os, struct, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
MEDIA = HERE / "media"
FF = "/usr/bin/ffmpeg"


def run(args):
    p = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, text=True)
    if p.returncode != 0:
        print("GENFAIL", args[-1], p.stderr.strip()[-300:])


def tone(sr, seconds, freq=440.0, amp=0.999):
    n = int(sr * seconds)
    return [[math.sin(2 * math.pi * freq * i / sr) * amp * (1.0 if c == 0 else 0.5) for i in range(n)] for c in range(2)]


def wav_bytes(chs, sr, bits, tag=1, fmt_extra=b"", enc_tag=None):
    enc = tag if enc_tag is None else enc_tag
    data = bytearray()
    n = len(chs[0])
    for i in range(n):
        for col in chs:
            v = max(-1.0, min(1.0, col[i]))
            if enc == 1 and bits == 16:
                data += struct.pack("<h", int(round(v * 32767)))
            elif enc == 1 and bits == 24:
                data += struct.pack("<I", int(round(v * 8388607)) & 0xFFFFFF)[:3]
            elif enc == 3 and bits == 32:
                data += struct.pack("<f", col[i])
            else:
                raise ValueError
    c = len(chs)
    fmt = struct.pack("<HHIIHH", tag, c, sr, sr * c * bits // 8, c * bits // 8, bits) + fmt_extra
    body = b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + bytes(data)
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body


PCM_GUID = b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
FLOAT_GUID = b"\x03\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
ext = struct.pack("<HHI", 22, 24, 0x3) + struct.pack("<H", 1) + PCM_GUID
(MEDIA / "w_format_extensible_pcm24.wav").write_bytes(wav_bytes(tone(48000, 0.5), 48000, 24, tag=0xFFFE, fmt_extra=ext, enc_tag=1))
ext = struct.pack("<HHI", 22, 32, 0x3) + struct.pack("<H", 3) + FLOAT_GUID
(MEDIA / "w_format_extensible_float32.wav").write_bytes(wav_bytes(tone(48000, 0.5), 48000, 32, tag=0xFFFE, fmt_extra=ext, enc_tag=3))
# 子格式写错的 EXTENSIBLE（子格式 0x55）：Python 侧应交给 ffmpeg
ext = struct.pack("<HHI", 22, 16, 0x3) + struct.pack("<H", 0x55)
(MEDIA / "w_format_extensible_badsub.wav").write_bytes(wav_bytes(tone(48000, 0.5), 48000, 16, tag=0xFFFE, fmt_extra=ext, enc_tag=1).replace(
    b"data" + struct.pack("<I", 96000), b"data" + struct.pack("<I", 96000)))
# fmt 块 18 字节但 cbSize 非零（非法）
(MEDIA / "w_fmt18_cbz_nonzero.wav").write_bytes(wav_bytes(tone(48000, 0.5), 48000, 16, fmt_extra=b"\x16\x00"))
src = str(MEDIA / "w_near_full_sine.wav")
run(["-i", src, "-c:a", "aac", "-b:a", "64k", "-t", "0.001", str(MEDIA / "a_aac_tiny.m4a")])
run(["-i", src, "-c:a", "libmp3lame", "-b:a", "64k", "-t", "0.0005", str(MEDIA / "a_mp3_tiny.mp3")])
run(["-i", src, "-c:a", "flac", "-t", "0.0005", str(MEDIA / "a_flac_tiny.flac")])
run(["-i", src, "-c:a", "libopus", "-b:a", "32k", "-t", "0.001", str(MEDIA / "a_opus_tiny.opus")])
run(["-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=2", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.02",
     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(MEDIA / "v_mp4_short_audio.mp4")])
# 全静音的有损压缩
run(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "0.5", "-c:a", "libmp3lame", "-b:a", "128k", str(MEDIA / "a_silence.mp3")])
run(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "0.5", "-c:a", "aac", "-b:a", "128k", str(MEDIA / "a_silence.m4a")])
run(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "0.5", "-c:a", "libopus", str(MEDIA / "a_silence.opus")])
# 刻度极小的信号（-90 dBFS），看归一化是否放大
run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.5", "-af", "volume=-90dB", "-c:a", "pcm_s16le", str(MEDIA / "w_quiet_minus90dB.wav")])
run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.5", "-af", "volume=-140dB", "-c:a", "pcm_f32le", str(MEDIA / "w_quiet_minus140dB_f32.wav")])
# 只在结尾有声音、开头 1.4 秒静音（默认选区取前 1.5 秒）
run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3", "-af", "volume=0:enable='lt(t,2.8)',volume=1:enable='gte(t,2.8)'",
     "-c:a", "pcm_s16le", str(MEDIA / "w_sound_only_at_end.wav")])
# 立体声一条通道全静音
run(["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.5", "-af", "pan=stereo|c0=c0|c1=0", "-c:a", "pcm_s16le", str(MEDIA / "w_right_channel_silent.wav")])
# 24-bit / 32-bit / 192k 的视频音轨与 mpegts LPCM
run(["-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=3", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=3",
     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "6", str(MEDIA / "v_mp4_5ch_aac.mp4")])
run(["-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=3", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=96000:duration=3",
     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "flac", "-ar", "192000", str(MEDIA / "v_mkv_flac192k.mkv")])
run(["-f", "lavfi", "-i", "testsrc=size=64x48:rate=5:duration=3", "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=3",
     "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "wmav1", str(MEDIA / "v_asf.wmv")])
print("ok")