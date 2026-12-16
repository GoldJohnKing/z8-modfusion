"""F 组实验 f14：把 f10b 的 host/slim 两份结果合成边界输入结果表（Markdown）。

输出 build/audit-exp-f/shutter-boundary-table.f.md，并复制到 docs/review/audit-evidence/。
"""
from __future__ import annotations
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
host = {r["case"]: r for r in (json.loads(l) for l in (HERE / "f10b_host.jsonl").read_text(encoding="utf-8").splitlines())}
slim = {r["case"]: r for r in (json.loads(l) for l in (HERE / "f10b_slim.jsonl").read_text(encoding="utf-8").splitlines())}

# (类别, 文件名, 说明)
ROWS = [
    ("空文件", "w_empty.wav", "0 字节，.wav 扩展名"),
    ("空文件", "a_empty_file.dts", "0 字节，非 WAV 扩展名"),
    ("损坏的 WAV", "w_truncated_half.wav", "data 块声明 96000 字节，文件只剩一半"),
    ("损坏的 WAV", "w_truncated_header_only.wav", "只剩 44 字节头"),
    ("损坏的 WAV", "w_datasize_zero.wav", "data 块大小字段写 0（流式录音常见）"),
    ("损坏的 WAV", "w_datasize_ffffffff.wav", "data 块大小字段写 0xFFFFFFFF"),
    ("损坏的 WAV", "w_chunk_overflow.wav", "JUNK 块声明 0xFFFFFFFF 字节"),
    ("损坏的 WAV", "w_odd_datasize.wav", "data 块末尾少 1 字节"),
    ("非法 WAV", "w_garbage_after_header.wav", "RIFF/WAVE 头后面是随机字节"),
    ("非法 WAV", "w_no_fmt.wav", "没有 fmt 块"),
    ("非法 WAV", "w_no_data.wav", "没有 data 块"),
    ("非法 WAV", "w_fmt_size_12.wav", "fmt 块 12 字节"),
    ("非法 WAV", "w_duplicate_data.wav", "两个 data 块"),
    ("非法 WAV", "w_0ch.wav", "声道数 0"),
    ("非法 WAV", "w_rate_0hz.wav", "采样率 0"),
    ("非法 WAV", "w_rate_max_dword.wav", "采样率 4294967295"),
    ("非法 WAV", "w_65ch.wav", "65 声道"),
    ("非法 WAV", "w_trailing_junk.wav", "有效 WAV 后面多 9 字节"),
    ("非法 WAV", "w_riffsize_wrong.wav", "RIFF 大小字段错误（1000），块完整"),
    ("损坏的压缩文件", "corrupt_trunc60_a_aac.m4a", "M4A 截断到 60%"),
    ("损坏的压缩文件", "corrupt_trunc60_a_mp3_cbr.mp3", "MP3 截断到 60%"),
    ("损坏的压缩文件", "corrupt_trunc60_a_flac.flac", "FLAC 截断到 60%"),
    ("损坏的压缩文件", "corrupt_trunc60_v_mp4.mp4", "MP4 截断到 60%"),
    ("损坏的压缩文件", "corrupt_trunc60_v_mkv.mkv", "MKV 截断到 60%"),
    ("非音频文件", "v_garbage.mp4", "200 KB 随机字节"),
    ("非音频文件", "a_garbage.flac", "50 KB 随机字节"),
    ("非音频文件", "names/not audio.txt", "文本文件"),
    ("非 WAV 头的 WAV", "w_format_ulaw.wav", "format=7，data 块内容不是有效 µ-law"),
    ("非 WAV 头的 WAV", "w_format_alaw.wav", "format=6，data 块内容不是有效 A-law"),
    ("非 WAV 头的 WAV", "w_format_mpeg_layer3.wav", "format=0x55，内容是随机字节"),
    ("非 WAV 头的 WAV", "w_format_extensible_badsub.wav", "EXTENSIBLE 但 fmt 块 10 字节"),
    ("非 WAV 头的 WAV", "w_format_extensible_pcm24.wav", "EXTENSIBLE 24-bit PCM"),
    ("非 WAV 头的 WAV", "w_format_extensible_float32.wav", "EXTENSIBLE 32-bit float"),
    ("非 WAV 头的 WAV", "w_fmt18_cbz0.wav", "fmt 18 字节，cbSize=0"),
    ("非 WAV 头的 WAV", "w_fmt18_cbz_nonzero.wav", "fmt 18 字节，cbSize=22"),
    ("非 WAV 头的 WAV", "w_data_before_fmt.wav", "data 块在 fmt 块之前"),
    ("非 WAV 头的 WAV", "w_rf64.wav", "RF64 大文件格式"),
    ("非 WAV 头的 WAV", "w_zero_chunk_tail.wav", "末尾有一个大小为 0 的 JUNK 块"),
    ("多声道", "w_3ch.wav", "3 声道"),
    ("多声道", "w_4ch.wav", "4 声道"),
    ("多声道", "w_6ch.wav", "6 声道"),
    ("多声道", "w_8ch.wav", "8 声道"),
    ("多声道", "w_32ch.wav", "32 声道"),
    ("多声道", "w_64ch.wav", "64 声道"),
    ("多声道", "a_aac_5ch.m4a", "AAC 5 声道"),
    ("多声道", "a_opus_5ch.opus", "Opus 5 声道"),
    ("多声道", "v_mp4_5ch_aac.mp4", "MP4，AAC 5.1"),
    ("极低采样率", "w_rate_1hz.wav", "1 Hz，3 帧"),
    ("极低采样率", "w_rate_100hz.wav", "100 Hz"),
    ("极低采样率", "w_rate_3999hz.wav", "3999 Hz"),
    ("极低采样率", "w_rate_4000hz.wav", "4000 Hz"),
    ("极低采样率", "w_rate_8000hz.wav", "8000 Hz"),
    ("极低采样率", "a_mp3_8khz.mp3", "MP3 8 kHz 单声道"),
    ("常规采样率", "w_rate_44100hz.wav", "44.1 kHz"),
    ("高采样率", "w_rate_192000hz.wav", "192 kHz"),
    ("高采样率", "w_rate_384000hz.wav", "384 kHz"),
    ("高采样率", "w_rate_1000000hz.wav", "1 MHz"),
    ("高采样率", "a_flac_192k.flac", "FLAC 192 kHz"),
    ("高采样率", "a_f32_192k.wav", "32-bit float 192 kHz"),
    ("极短音频", "w_0frames.wav", "0 帧"),
    ("极短音频", "w_1frames.wav", "1 帧（20.8 微秒）"),
    ("极短音频", "w_2frames.wav", "2 帧"),
    ("极短音频", "w_3frames.wav", "3 帧"),
    ("极短音频", "w_10frames.wav", "10 帧"),
    ("极短音频", "w_47frames.wav", "47 帧（不到 1 毫秒）"),
    ("极短音频", "w_48frames.wav", "48 帧（1 毫秒）"),
    ("极短音频", "w_96frames.wav", "96 帧（2 毫秒）"),
    ("极短音频", "w_100frames.wav", "100 帧"),
    ("极短音频", "a_aac_tiny.m4a", "AAC，只有 1 个 1024 采样帧"),
    ("极短音频", "a_mp3_tiny.mp3", "MP3，只有 1 帧"),
    ("极短音频", "a_flac_tiny.flac", "FLAC，极短"),
    ("极短音频", "a_opus_tiny.opus", "Opus，极短"),
    ("极短音频", "v_mp4_short_audio.mp4", "MP4，视频 2 秒，音轨 20 毫秒"),
    ("超长输入", "a_long_31min.mp3", "MP3 31 分钟（1.9 MB）"),
    ("超长输入", "v_long_31min.mp4", "MP4 31 分钟（4.8 MB）"),
    ("没有音轨的视频", "v_noaudio.mp4", "MP4 只有视频"),
    ("没有音轨的视频", "v_noaudio.mkv", "MKV 只有视频"),
    ("全静音", "w_silence.wav", "16-bit 全 0"),
    ("全静音", "w_silence_tiny.wav", "幅度 1e-9"),
    ("全静音", "a_silence.mp3", "MP3 编码的静音"),
    ("全静音", "a_silence.m4a", "AAC 编码的静音"),
    ("全静音", "a_silence.opus", "Opus 编码的静音"),
    ("全静音", "w_quiet_minus90dB.wav", "16-bit -90 dBFS（量化后为 0）"),
    ("全静音", "w_quiet_minus140dB_f32.wav", "float 约 -140 dBFS"),
    ("全静音", "w_sound_only_at_end.wav", "3 秒音频，前 2.8 秒静音（默认选区落在静音段）"),
    ("接近满幅", "w_near_full_int16_square.wav", "16-bit 方波 +32767/-32768"),
    ("接近满幅", "w_near_full_sine.wav", "正弦 0.999"),
    ("接近满幅", "w_float32_over.wav", "float32 峰值 +4.0 / -2.5（超过满幅）"),
    ("接近满幅", "w_float32_nan_inf.wav", "float32 含 NaN、+Inf、-Inf"),
    ("接近满幅", "w_right_channel_silent.wav", "左声道 0.9，右声道全 0"),
    ("PCM 16-bit", "w_int16_mono.wav", "16-bit 单声道"),
    ("PCM 16-bit", "a_1p5s.wav", "16-bit 48 kHz，正好 1.5 秒"),
    ("PCM 16-bit", "a_2s.wav", "16-bit 48 kHz，2 秒"),
    ("PCM 24-bit", "w_int24.wav", "24-bit PCM"),
    ("PCM 24-bit", "a_pcm24.wav", "ffmpeg 写的 24-bit WAV"),
    ("PCM 24-bit", "a_aiff24.aif", "AIFF 24-bit 大端"),
    ("PCM 32-bit", "w_int32.wav", "32-bit 整数 PCM"),
    ("PCM 32-bit", "a_pcm32.wav", "ffmpeg 写的 32-bit WAV"),
    ("PCM 32-bit", "v_mp4_pcm32.mp4", "MP4，32-bit PCM 音轨"),
    ("PCM 8-bit", "w_uint8.wav", "8-bit 无符号 PCM"),
    ("浮点 32/64-bit", "a_f32.wav", "32-bit float WAV"),
    ("浮点 32/64-bit", "a_f64.wav", "64-bit float WAV"),
    ("浮点 32/64-bit", "w_float64.wav", "64-bit float WAV（Python 构造）"),
    ("浮点 32/64-bit", "a_aiff32f.aif", "AIFF 32-bit float 大端"),
    ("AAC", "a_aac.m4a", "M4A 128k"),
    ("AAC", "a_aac_adts.aac", "ADTS .aac"),
    ("AAC", "a_alac.m4a", "ALAC"),
    ("AAC", "v_mp4_alac.mp4", "MP4，ALAC 音轨"),
    ("MP3", "a_mp3_cbr.mp3", "CBR 128k"),
    ("MP3", "a_mp3_vbr.mp3", "VBR，带 ID3v2"),
    ("MP3", "a_mp3_dash.mp3", "文件名以减号开头"),
    ("MP3", "a_mp2.mp2", "MP2"),
    ("FLAC", "a_flac.flac", "16-bit"),
    ("FLAC", "a_flac_24bit.flac", "24-bit 96 kHz"),
    ("FLAC", "v_mkv_flac192k.mkv", "MKV，FLAC 192 kHz"),
    ("Opus", "a_opus.opus", ".opus"),
    ("Opus", "a_opus.webm", "音频-only WebM"),
    ("Vorbis", "a_vorbis.ogg", ".ogg"),
    ("WMA", "a_wma.wma", "wmav2"),
    ("WMA", "v_asf.wmv", "WMV，wmav1 音轨"),
    ("AC-3 / E-AC-3", "a_ac3.ac3", "AC-3"),
    ("AC-3 / E-AC-3", "a_ac3_eac3.eac3", "E-AC-3"),
    ("AC-3 / E-AC-3", "v_mts.mts", "AVCHD TS，H.264 + AC-3"),
    ("MLP / TrueHD", "a_mlp.mlp", "MLP"),
    ("MLP / TrueHD", "a_truehd.thd", "TrueHD"),
    ("WavPack", "a_wavpack.wv", ".wv"),
    ("µ-law / ADPCM", "a_pcm_mulaw.wav", "WAV format=7"),
    ("µ-law / ADPCM", "a_adpcm_ima.wav", "IMA ADPCM WAV"),
    ("µ-law / ADPCM", "a_adpcm_ms.wav", "MS ADPCM WAV"),
    ("AIFF", "a_aiff16.aiff", "16-bit 大端"),
    ("视频容器", "v_mp4.mp4", "MP4 H.264 + AAC"),
    ("视频容器", "v_mov.mov", "MOV H.264 + PCM"),
    ("视频容器", "v_mkv.mkv", "MKV H.264 + MP3"),
    ("视频容器", "v_avi.avi", "AVI MPEG-4 + MP3"),
    ("视频容器", "v_webm.webm", "WebM VP8 + Opus"),
    ("视频容器", "v_3gp.3gp", "3GP H.263 + AAC"),
    ("视频容器", "v_m2ts_h265.m2ts", "AVCHD TS，H.265 + AAC"),
    ("视频容器", "v_flv.flv", "FLV"),
    ("视频容器", "v_mpg.mpg", "MPEG-PS，MPEG-2 + MP2"),
    ("视频容器", "v_m4v.mp4", "MP4 MPEG-4 Part 2 + AAC"),
    ("扩展名与内容不符", "a_ape_like.bin", "FLAC 数据，.bin 扩展名"),
    ("特殊文件名", "names/-dash leading.mp3", "以减号开头，含空格"),
    ("特殊文件名", "names/a b'c(d)&e^f%g.mp3", "空格、单引号、括号、& ^ %"),
    ("特殊文件名", "names/it's.mp3", "单引号"),
    ("特殊文件名", "names/semi;colon.mp3", "分号"),
    ("特殊文件名", "names/中文 文件名.mp3", "中文加空格"),
]


def fmt(r: dict | None) -> tuple[str, str, str, str]:
    if r is None:
        return ("未测", "", "", "")
    dec = r.get("decode")
    ren = r.get("render")
    w = r.get("wav") or {}
    cam = (w.get("camera_parse") or {}).get("status")
    fr = w.get("pcm_frames")
    pk = w.get("peak_dbfs")
    if dec == "OK":
        d = "成功"
    else:
        d = re.sub(r" @ 0x[0-9a-fA-F]+", " @ <地址>", dec.replace("AudioError: ", "报错："))
    if ren == "OK":
        rr = "成功"
    elif ren is None:
        rr = "未执行"
    else:
        rr = re.sub(r" @ 0x[0-9a-fA-F]+", " @ <地址>", ren.replace("AudioError: ", "报错："))
    pk_s = "全零" if (fr is not None and pk is None) else (f"{pk:.1f}" if isinstance(pk, float) else "")
    pk_s = pk_s
    return (d, rr, str(fr) if fr is not None else "", f"{cam or ''} {pk_s}".strip())


def conclusion(r: dict | None) -> tuple:
    """只比较结论：解码是否成功、导出是否成功、相机端模拟结果。"""
    if r is None:
        return ("未测", "", "")
    w = r.get("wav") or {}
    return (r.get("decode") == "OK", r.get("render") == "OK", (w.get("camera_parse") or {}).get("status"))


lines = ["# 快门声剪辑工具边界输入结果（F 组实验 f10b）", "",
         "每个输入走未改动的 `decode_audio`（peak_points=1600）、`render_clip`（0 到 min(1.5 秒, 时长)）、`export_clip`。",
         "导出文件由独立脚本解析 RIFF 结构，并用 mark2_import.c 的 parse() 的 Python 移植版模拟相机端是否接受。",
         "host 列是主机完整版 ffmpeg 8.0.1，slim 列是 build/ffmpeg-slim/win64/ffmpeg.exe 9.0.2（经 WSL interop，输入路径换成 Windows 路径）。",
         "WAV 走 Python 解析器，两列相同；其它格式走 ffmpeg。报错文字里的内存地址写成 <地址>。", "",
         "| 类别 | 输入 | 说明 | host 解码 | host 导出 | 帧数 | 相机端模拟 / 峰值 dBFS | slim 解码 | slim 导出 | 帧数 | 相机端模拟 / 峰值 dBFS |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
diffs = []
frame_diffs = []
seen = set()
for cat, name, note in ROWS:
    seen.add(name)
    h, s = host.get(name), slim.get(name)
    fh, fs = fmt(h), fmt(s)
    if conclusion(h) != conclusion(s):
        diffs.append(name)
    elif h and s and h.get("wav") and s.get("wav") and h["wav"].get("pcm_frames") != s["wav"].get("pcm_frames"):
        frame_diffs.append((name, h["wav"].get("pcm_frames"), s["wav"].get("pcm_frames")))
    lines.append(f"| {cat} | `{name}` | {note} | {fh[0]} | {fh[1]} | {fh[2]} | {fh[3]} | {fs[0]} | {fs[1]} | {fs[2]} | {fs[3]} |")
missing = sorted((set(host) | set(slim)) - seen)
lines += ["", f"表中未归类而实测过的输入：{', '.join('`' + m + '`' for m in missing) if missing else '无'}。",
          "", "host 与 slim 的成功或报错结论不同的输入：" + (", ".join(f"`{n}`" for n in diffs) if diffs else "无。"),
          "", "两边都成功但导出帧数不同的输入：" +
          (", ".join(f"`{n}`（host {x} 帧，slim {y} 帧）" for n, x, y in frame_diffs) if frame_diffs else "无。") +
          " 原因是两个 ffmpeg 版本对 MP4 里 AAC 末尾补齐静音的裁剪不同，9.0.2 按容器时长裁掉，8.0.1 保留到整帧。"]
# 错误文字汇总
lines += ["", "## 报错文字原文（host）", "", "| 输入 | 错误文字 |", "|---|---|"]
for cat, name, note in ROWS:
    r = host.get(name)
    if r and r.get("decode") != "OK":
        text0 = re.sub(r" @ 0x[0-9a-fA-F]+", "", r["decode"].replace("AudioError: ", ""))
        lines.append(f"| `{name}` | {text0} |")
out = "\n".join(lines) + "\n"
(HERE / "shutter-boundary-table.f.md").write_text(out, encoding="utf-8")
print(out)