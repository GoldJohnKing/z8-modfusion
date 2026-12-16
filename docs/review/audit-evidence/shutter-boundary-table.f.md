# 快门声剪辑工具边界输入结果（F 组实验 f10b）

每个输入走未改动的 `decode_audio`（peak_points=1600）、`render_clip`（0 到 min(1.5 秒, 时长)）、`export_clip`。
导出文件由独立脚本解析 RIFF 结构，并用 mark2_import.c 的 parse() 的 Python 移植版模拟相机端是否接受。
host 列是主机完整版 ffmpeg 8.0.1，slim 列是 build/ffmpeg-slim/win64/ffmpeg.exe 9.0.2（经 WSL interop，输入路径换成 Windows 路径）。
WAV 走 Python 解析器，两列相同；其它格式走 ffmpeg。报错文字里的内存地址写成 <地址>。

| 类别 | 输入 | 说明 | host 解码 | host 导出 | 帧数 | 相机端模拟 / 峰值 dBFS | slim 解码 | slim 导出 | 帧数 | 相机端模拟 / 峰值 dBFS |
|---|---|---|---|---|---|---|---|---|---|---|
| 空文件 | `w_empty.wav` | 0 字节，.wav 扩展名 | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  |
| 空文件 | `a_empty_file.dts` | 0 字节，非 WAV 扩展名 | 报错：无法解码音频：Error opening output files: Invalid argument | 未执行 |  |  | 报错：无法解码音频：Error opening output files: Invalid argument | 未执行 |  |  |
| 损坏的 WAV | `w_truncated_half.wav` | data 块声明 96000 字节，文件只剩一半 | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 损坏的 WAV | `w_truncated_header_only.wav` | 只剩 44 字节头 | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 损坏的 WAV | `w_datasize_zero.wav` | data 块大小字段写 0（流式录音常见） | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 损坏的 WAV | `w_datasize_ffffffff.wav` | data 块大小字段写 0xFFFFFFFF | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 损坏的 WAV | `w_chunk_overflow.wav` | JUNK 块声明 0xFFFFFFFF 字节 | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 损坏的 WAV | `w_odd_datasize.wav` | data 块末尾少 1 字节 | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 非法 WAV | `w_garbage_after_header.wav` | RIFF/WAVE 头后面是随机字节 | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 非法 WAV | `w_no_fmt.wav` | 没有 fmt 块 | 报错：WAV 文件缺少 fmt 或 data 块 | 未执行 |  |  | 报错：WAV 文件缺少 fmt 或 data 块 | 未执行 |  |  |
| 非法 WAV | `w_no_data.wav` | 没有 data 块 | 报错：WAV 文件缺少 fmt 或 data 块 | 未执行 |  |  | 报错：WAV 文件缺少 fmt 或 data 块 | 未执行 |  |  |
| 非法 WAV | `w_fmt_size_12.wav` | fmt 块 12 字节 | 报错：WAV fmt 块大小无效 | 未执行 |  |  | 报错：WAV fmt 块大小无效 | 未执行 |  |  |
| 非法 WAV | `w_duplicate_data.wav` | 两个 data 块 | 报错：WAV 文件包含重复的 data 块 | 未执行 |  |  | 报错：WAV 文件包含重复的 data 块 | 未执行 |  |  |
| 非法 WAV | `w_0ch.wav` | 声道数 0 | 报错：不支持的声道数：0 | 未执行 |  |  | 报错：不支持的声道数：0 | 未执行 |  |  |
| 非法 WAV | `w_rate_0hz.wav` | 采样率 0 | 报错：不支持的采样率：0 | 未执行 |  |  | 报错：不支持的采样率：0 | 未执行 |  |  |
| 非法 WAV | `w_rate_max_dword.wav` | 采样率 4294967295 | 报错：不支持的采样率：4294967295 | 未执行 |  |  | 报错：不支持的采样率：4294967295 | 未执行 |  |  |
| 非法 WAV | `w_65ch.wav` | 65 声道 | 报错：不支持的声道数：65 | 未执行 |  |  | 报错：不支持的声道数：65 | 未执行 |  |  |
| 非法 WAV | `w_trailing_junk.wav` | 有效 WAV 后面多 9 字节 | 报错：WAV 文件不完整 | 未执行 |  |  | 报错：WAV 文件不完整 | 未执行 |  |  |
| 非法 WAV | `w_riffsize_wrong.wav` | RIFF 大小字段错误（1000），块完整 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 损坏的压缩文件 | `corrupt_trunc60_a_aac.m4a` | M4A 截断到 60% | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  |
| 损坏的压缩文件 | `corrupt_trunc60_a_mp3_cbr.mp3` | MP3 截断到 60% | 成功 | 成功 | 13871 | M2_OK -0.3 | 成功 | 成功 | 13871 | M2_OK -0.3 |
| 损坏的压缩文件 | `corrupt_trunc60_a_flac.flac` | FLAC 截断到 60% | 成功 | 成功 | 9216 | M2_OK -0.3 | 成功 | 成功 | 9216 | M2_OK -0.3 |
| 损坏的压缩文件 | `corrupt_trunc60_v_mp4.mp4` | MP4 截断到 60% | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  |
| 损坏的压缩文件 | `corrupt_trunc60_v_mkv.mkv` | MKV 截断到 60% | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 非音频文件 | `v_garbage.mp4` | 200 KB 随机字节 | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  |
| 非音频文件 | `a_garbage.flac` | 50 KB 随机字节 | 报错：无法解码音频：[out#0/f32le @ <地址>] Nothing was written into output file, because at least one of its streams received no packets. | 未执行 |  |  | 报错：无法解码音频：[out#0/f32le @ 0000020b7e59db00] Nothing was written into output file, because at least one of its streams received no packets. | 未执行 |  |  |
| 非音频文件 | `names/not audio.txt` | 文本文件 | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  | 报错：无法解码音频：Error opening input files: Invalid data found when processing input | 未执行 |  |  |
| 非 WAV 头的 WAV | `w_format_ulaw.wav` | format=7，data 块内容不是有效 µ-law | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_format_alaw.wav` | format=6，data 块内容不是有效 A-law | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_format_mpeg_layer3.wav` | format=0x55，内容是随机字节 | 报错：无法解码音频：[aist#0:0/mp3 @ <地址>] [dec:mp3float @ <地址>] Terminating thread with return code -1145393733 (Error number -1145393733 occurred) | 未执行 |  |  | 报错：无法解码音频：[aist#0:0/mp3 @ 0000029cfd5f4c80] [dec:mp3float @ 0000029cfd5fbdc0] Terminating thread with return code -1145393733 (Error number -1145393733 occurred) | 未执行 |  |  |
| 非 WAV 头的 WAV | `w_format_extensible_badsub.wav` | EXTENSIBLE 但 fmt 块 10 字节 | 报错：WAVE_FORMAT_EXTENSIBLE 的 fmt 块不完整 | 未执行 |  |  | 报错：WAVE_FORMAT_EXTENSIBLE 的 fmt 块不完整 | 未执行 |  |  |
| 非 WAV 头的 WAV | `w_format_extensible_pcm24.wav` | EXTENSIBLE 24-bit PCM | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_format_extensible_float32.wav` | EXTENSIBLE 32-bit float | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_fmt18_cbz0.wav` | fmt 18 字节，cbSize=0 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_fmt18_cbz_nonzero.wav` | fmt 18 字节，cbSize=22 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_data_before_fmt.wav` | data 块在 fmt 块之前 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_rf64.wav` | RF64 大文件格式 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 非 WAV 头的 WAV | `w_zero_chunk_tail.wav` | 末尾有一个大小为 0 的 JUNK 块 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 多声道 | `w_3ch.wav` | 3 声道 | 成功 | 成功 | 12000 | M2_OK -0.3 | 成功 | 成功 | 12000 | M2_OK -0.3 |
| 多声道 | `w_4ch.wav` | 4 声道 | 成功 | 成功 | 12000 | M2_OK -0.3 | 成功 | 成功 | 12000 | M2_OK -0.3 |
| 多声道 | `w_6ch.wav` | 6 声道 | 成功 | 成功 | 12000 | M2_OK -0.3 | 成功 | 成功 | 12000 | M2_OK -0.3 |
| 多声道 | `w_8ch.wav` | 8 声道 | 成功 | 成功 | 12000 | M2_OK -0.3 | 成功 | 成功 | 12000 | M2_OK -0.3 |
| 多声道 | `w_32ch.wav` | 32 声道 | 报错：无法解码音频：[out#0/f32le @ <地址>] Nothing was written into output file, because at least one of its streams received no packets. | 未执行 |  |  | 报错：无法解码音频：[out#0/f32le @ 00000150fa46c6c0] Nothing was written into output file, because at least one of its streams received no packets. | 未执行 |  |  |
| 多声道 | `w_64ch.wav` | 64 声道 | 报错：无法解码音频：[out#0/f32le @ <地址>] Nothing was written into output file, because at least one of its streams received no packets. | 未执行 |  |  | 报错：无法解码音频：[out#0/f32le @ 0000028908a7df40] Nothing was written into output file, because at least one of its streams received no packets. | 未执行 |  |  |
| 多声道 | `a_aac_5ch.m4a` | AAC 5 声道 | 成功 | 成功 | 24576 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 多声道 | `a_opus_5ch.opus` | Opus 5 声道 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 多声道 | `v_mp4_5ch_aac.mp4` | MP4，AAC 5.1 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 极低采样率 | `w_rate_1hz.wav` | 1 Hz，3 帧 | 成功 | 成功 | 72000 | M2_OK 全零 | 成功 | 成功 | 72000 | M2_OK 全零 |
| 极低采样率 | `w_rate_100hz.wav` | 100 Hz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 极低采样率 | `w_rate_3999hz.wav` | 3999 Hz | 成功 | 成功 | 23994 | M2_OK -0.3 | 成功 | 成功 | 23994 | M2_OK -0.3 |
| 极低采样率 | `w_rate_4000hz.wav` | 4000 Hz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 极低采样率 | `w_rate_8000hz.wav` | 8000 Hz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 极低采样率 | `a_mp3_8khz.mp3` | MP3 8 kHz 单声道 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 常规采样率 | `w_rate_44100hz.wav` | 44.1 kHz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 高采样率 | `w_rate_192000hz.wav` | 192 kHz | 成功 | 成功 | 12000 | M2_OK -0.3 | 成功 | 成功 | 12000 | M2_OK -0.3 |
| 高采样率 | `w_rate_384000hz.wav` | 384 kHz | 成功 | 成功 | 4800 | M2_OK -0.3 | 成功 | 成功 | 4800 | M2_OK -0.3 |
| 高采样率 | `w_rate_1000000hz.wav` | 1 MHz | 成功 | 成功 | 960 | M2_OK -0.3 | 成功 | 成功 | 960 | M2_OK -0.3 |
| 高采样率 | `a_flac_192k.flac` | FLAC 192 kHz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 高采样率 | `a_f32_192k.wav` | 32-bit float 192 kHz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 极短音频 | `w_0frames.wav` | 0 帧 | 报错：WAV 数据块为空 | 未执行 |  |  | 报错：WAV 数据块为空 | 未执行 |  |  |
| 极短音频 | `w_1frames.wav` | 1 帧（20.8 微秒） | 成功 | 成功 | 1 | M2_OK 全零 | 成功 | 成功 | 1 | M2_OK 全零 |
| 极短音频 | `w_2frames.wav` | 2 帧 | 成功 | 成功 | 2 | M2_OK 全零 | 成功 | 成功 | 2 | M2_OK 全零 |
| 极短音频 | `w_3frames.wav` | 3 帧 | 成功 | 成功 | 3 | M2_OK -0.3 | 成功 | 成功 | 3 | M2_OK -0.3 |
| 极短音频 | `w_10frames.wav` | 10 帧 | 成功 | 成功 | 10 | M2_OK -0.3 | 成功 | 成功 | 10 | M2_OK -0.3 |
| 极短音频 | `w_47frames.wav` | 47 帧（不到 1 毫秒） | 成功 | 成功 | 47 | M2_OK -0.3 | 成功 | 成功 | 47 | M2_OK -0.3 |
| 极短音频 | `w_48frames.wav` | 48 帧（1 毫秒） | 成功 | 成功 | 48 | M2_OK -0.3 | 成功 | 成功 | 48 | M2_OK -0.3 |
| 极短音频 | `w_96frames.wav` | 96 帧（2 毫秒） | 成功 | 成功 | 96 | M2_OK -0.3 | 成功 | 成功 | 96 | M2_OK -0.3 |
| 极短音频 | `w_100frames.wav` | 100 帧 | 成功 | 成功 | 100 | M2_OK -0.3 | 成功 | 成功 | 100 | M2_OK -0.3 |
| 极短音频 | `a_aac_tiny.m4a` | AAC，只有 1 个 1024 采样帧 | 成功 | 成功 | 1024 | M2_OK -0.3 | 成功 | 成功 | 48 | M2_OK -0.3 |
| 极短音频 | `a_mp3_tiny.mp3` | MP3，只有 1 帧 | 成功 | 成功 | 47 | M2_OK -0.3 | 成功 | 成功 | 47 | M2_OK -0.3 |
| 极短音频 | `a_flac_tiny.flac` | FLAC，极短 | 成功 | 成功 | 24 | M2_OK -0.3 | 成功 | 成功 | 24 | M2_OK -0.3 |
| 极短音频 | `a_opus_tiny.opus` | Opus，极短 | 成功 | 成功 | 48 | M2_OK -0.3 | 成功 | 成功 | 48 | M2_OK -0.3 |
| 极短音频 | `v_mp4_short_audio.mp4` | MP4，视频 2 秒，音轨 20 毫秒 | 成功 | 成功 | 1024 | M2_OK -0.3 | 成功 | 成功 | 960 | M2_OK -0.3 |
| 超长输入 | `a_long_31min.mp3` | MP3 31 分钟（1.9 MB） | 报错：音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。 | 未执行 |  |  | 报错：音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。 | 未执行 |  |  |
| 超长输入 | `v_long_31min.mp4` | MP4 31 分钟（4.8 MB） | 报错：音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。 | 未执行 |  |  | 报错：音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。 | 未执行 |  |  |
| 没有音轨的视频 | `v_noaudio.mp4` | MP4 只有视频 | 报错：无法解码音频：Error opening output files: Invalid argument | 未执行 |  |  | 报错：无法解码音频：Error opening output files: Invalid argument | 未执行 |  |  |
| 没有音轨的视频 | `v_noaudio.mkv` | MKV 只有视频 | 报错：无法解码音频：Error opening output files: Invalid argument | 未执行 |  |  | 报错：无法解码音频：Error opening output files: Invalid argument | 未执行 |  |  |
| 全静音 | `w_silence.wav` | 16-bit 全 0 | 成功 | 成功 | 24000 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `w_silence_tiny.wav` | 幅度 1e-9 | 成功 | 成功 | 24000 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `a_silence.mp3` | MP3 编码的静音 | 成功 | 成功 | 24000 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `a_silence.m4a` | AAC 编码的静音 | 成功 | 成功 | 24576 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `a_silence.opus` | Opus 编码的静音 | 成功 | 成功 | 24000 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `w_quiet_minus90dB.wav` | 16-bit -90 dBFS（量化后为 0） | 成功 | 成功 | 24000 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `w_quiet_minus140dB_f32.wav` | float 约 -140 dBFS | 成功 | 成功 | 24000 | M2_OK 全零 | 成功 | 成功 | 24000 | M2_OK 全零 |
| 全静音 | `w_sound_only_at_end.wav` | 3 秒音频，前 2.8 秒静音（默认选区落在静音段） | 成功 | 成功 | 72000 | M2_OK 全零 | 成功 | 成功 | 72000 | M2_OK 全零 |
| 接近满幅 | `w_near_full_int16_square.wav` | 16-bit 方波 +32767/-32768 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 接近满幅 | `w_near_full_sine.wav` | 正弦 0.999 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 接近满幅 | `w_float32_over.wav` | float32 峰值 +4.0 / -2.5（超过满幅） | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 接近满幅 | `w_float32_nan_inf.wav` | float32 含 NaN、+Inf、-Inf | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 接近满幅 | `w_right_channel_silent.wav` | 左声道 0.9，右声道全 0 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 16-bit | `w_int16_mono.wav` | 16-bit 单声道 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 16-bit | `a_1p5s.wav` | 16-bit 48 kHz，正好 1.5 秒 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| PCM 16-bit | `a_2s.wav` | 16-bit 48 kHz，2 秒 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| PCM 24-bit | `w_int24.wav` | 24-bit PCM | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 24-bit | `a_pcm24.wav` | ffmpeg 写的 24-bit WAV | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 24-bit | `a_aiff24.aif` | AIFF 24-bit 大端 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 32-bit | `w_int32.wav` | 32-bit 整数 PCM | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 32-bit | `a_pcm32.wav` | ffmpeg 写的 32-bit WAV | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| PCM 32-bit | `v_mp4_pcm32.mp4` | MP4，32-bit PCM 音轨 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| PCM 8-bit | `w_uint8.wav` | 8-bit 无符号 PCM | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 浮点 32/64-bit | `a_f32.wav` | 32-bit float WAV | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 浮点 32/64-bit | `a_f64.wav` | 64-bit float WAV | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 浮点 32/64-bit | `w_float64.wav` | 64-bit float WAV（Python 构造） | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 浮点 32/64-bit | `a_aiff32f.aif` | AIFF 32-bit float 大端 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| AAC | `a_aac.m4a` | M4A 128k | 成功 | 成功 | 24576 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| AAC | `a_aac_adts.aac` | ADTS .aac | 成功 | 成功 | 25600 | M2_OK -0.3 | 成功 | 成功 | 25600 | M2_OK -0.3 |
| AAC | `a_alac.m4a` | ALAC | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| AAC | `v_mp4_alac.mp4` | MP4，ALAC 音轨 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| MP3 | `a_mp3_cbr.mp3` | CBR 128k | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| MP3 | `a_mp3_vbr.mp3` | VBR，带 ID3v2 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| MP3 | `a_mp3_dash.mp3` | 文件名以减号开头 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| MP3 | `a_mp2.mp2` | MP2 | 成功 | 成功 | 24192 | M2_OK -0.3 | 成功 | 成功 | 24192 | M2_OK -0.3 |
| FLAC | `a_flac.flac` | 16-bit | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| FLAC | `a_flac_24bit.flac` | 24-bit 96 kHz | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| FLAC | `v_mkv_flac192k.mkv` | MKV，FLAC 192 kHz | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| Opus | `a_opus.opus` | .opus | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| Opus | `a_opus.webm` | 音频-only WebM | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| Vorbis | `a_vorbis.ogg` | .ogg | 成功 | 成功 | 24064 | M2_OK -0.3 | 成功 | 成功 | 24064 | M2_OK -0.3 |
| WMA | `a_wma.wma` | wmav2 | 成功 | 成功 | 22528 | M2_OK -0.3 | 成功 | 成功 | 22528 | M2_OK -0.3 |
| WMA | `v_asf.wmv` | WMV，wmav1 音轨 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| AC-3 / E-AC-3 | `a_ac3.ac3` | AC-3 | 成功 | 成功 | 24576 | M2_OK -0.3 | 成功 | 成功 | 24576 | M2_OK -0.3 |
| AC-3 / E-AC-3 | `a_ac3_eac3.eac3` | E-AC-3 | 成功 | 成功 | 24576 | M2_OK -0.3 | 成功 | 成功 | 24576 | M2_OK -0.3 |
| AC-3 / E-AC-3 | `v_mts.mts` | AVCHD TS，H.264 + AC-3 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| MLP / TrueHD | `a_mlp.mlp` | MLP | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| MLP / TrueHD | `a_truehd.thd` | TrueHD | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| WavPack | `a_wavpack.wv` | .wv | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| µ-law / ADPCM | `a_pcm_mulaw.wav` | WAV format=7 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| µ-law / ADPCM | `a_adpcm_ima.wav` | IMA ADPCM WAV | 成功 | 成功 | 24408 | M2_OK -0.3 | 成功 | 成功 | 24408 | M2_OK -0.3 |
| µ-law / ADPCM | `a_adpcm_ms.wav` | MS ADPCM WAV | 成功 | 成功 | 24288 | M2_OK -0.3 | 成功 | 成功 | 24288 | M2_OK -0.3 |
| AIFF | `a_aiff16.aiff` | 16-bit 大端 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 视频容器 | `v_mp4.mp4` | MP4 H.264 + AAC | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_mov.mov` | MOV H.264 + PCM | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_mkv.mkv` | MKV H.264 + MP3 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_avi.avi` | AVI MPEG-4 + MP3 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_webm.webm` | WebM VP8 + Opus | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_3gp.3gp` | 3GP H.263 + AAC | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_m2ts_h265.m2ts` | AVCHD TS，H.265 + AAC | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_flv.flv` | FLV | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_mpg.mpg` | MPEG-PS，MPEG-2 + MP2 | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 视频容器 | `v_m4v.mp4` | MP4 MPEG-4 Part 2 + AAC | 成功 | 成功 | 72000 | M2_OK -0.3 | 成功 | 成功 | 72000 | M2_OK -0.3 |
| 扩展名与内容不符 | `a_ape_like.bin` | FLAC 数据，.bin 扩展名 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 特殊文件名 | `names/-dash leading.mp3` | 以减号开头，含空格 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 特殊文件名 | `names/a b'c(d)&e^f%g.mp3` | 空格、单引号、括号、& ^ % | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 特殊文件名 | `names/it's.mp3` | 单引号 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 特殊文件名 | `names/semi;colon.mp3` | 分号 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |
| 特殊文件名 | `names/中文 文件名.mp3` | 中文加空格 | 成功 | 成功 | 24000 | M2_OK -0.3 | 成功 | 成功 | 24000 | M2_OK -0.3 |

表中未归类而实测过的输入：`w_big_15min.wav`。

host 与 slim 的成功或报错结论不同的输入：无。

两边都成功但导出帧数不同的输入：`a_aac_5ch.m4a`（host 24576 帧，slim 24000 帧）, `a_aac_tiny.m4a`（host 1024 帧，slim 48 帧）, `v_mp4_short_audio.mp4`（host 1024 帧，slim 960 帧）, `a_silence.m4a`（host 24576 帧，slim 24000 帧）, `a_aac.m4a`（host 24576 帧，slim 24000 帧） 原因是两个 ffmpeg 版本对 MP4 里 AAC 末尾补齐静音的裁剪不同，9.0.2 按容器时长裁掉，8.0.1 保留到整帧。

## 报错文字原文（host）

| 输入 | 错误文字 |
|---|---|
| `w_empty.wav` | 无法解码音频：Error opening input files: Invalid data found when processing input |
| `a_empty_file.dts` | 无法解码音频：Error opening output files: Invalid argument |
| `w_truncated_half.wav` | WAV 文件不完整 |
| `w_truncated_header_only.wav` | WAV 文件不完整 |
| `w_datasize_zero.wav` | WAV 文件不完整 |
| `w_datasize_ffffffff.wav` | WAV 文件不完整 |
| `w_chunk_overflow.wav` | WAV 文件不完整 |
| `w_odd_datasize.wav` | WAV 文件不完整 |
| `w_garbage_after_header.wav` | WAV 文件不完整 |
| `w_no_fmt.wav` | WAV 文件缺少 fmt 或 data 块 |
| `w_no_data.wav` | WAV 文件缺少 fmt 或 data 块 |
| `w_fmt_size_12.wav` | WAV fmt 块大小无效 |
| `w_duplicate_data.wav` | WAV 文件包含重复的 data 块 |
| `w_0ch.wav` | 不支持的声道数：0 |
| `w_rate_0hz.wav` | 不支持的采样率：0 |
| `w_rate_max_dword.wav` | 不支持的采样率：4294967295 |
| `w_65ch.wav` | 不支持的声道数：65 |
| `w_trailing_junk.wav` | WAV 文件不完整 |
| `corrupt_trunc60_a_aac.m4a` | 无法解码音频：Error opening input files: Invalid data found when processing input |
| `corrupt_trunc60_v_mp4.mp4` | 无法解码音频：Error opening input files: Invalid data found when processing input |
| `v_garbage.mp4` | 无法解码音频：Error opening input files: Invalid data found when processing input |
| `a_garbage.flac` | 无法解码音频：[out#0/f32le] Nothing was written into output file, because at least one of its streams received no packets. |
| `names/not audio.txt` | 无法解码音频：Error opening input files: Invalid data found when processing input |
| `w_format_mpeg_layer3.wav` | 无法解码音频：[aist#0:0/mp3] [dec:mp3float] Terminating thread with return code -1145393733 (Error number -1145393733 occurred) |
| `w_format_extensible_badsub.wav` | WAVE_FORMAT_EXTENSIBLE 的 fmt 块不完整 |
| `w_32ch.wav` | 无法解码音频：[out#0/f32le] Nothing was written into output file, because at least one of its streams received no packets. |
| `w_64ch.wav` | 无法解码音频：[out#0/f32le] Nothing was written into output file, because at least one of its streams received no packets. |
| `w_0frames.wav` | WAV 数据块为空 |
| `a_long_31min.mp3` | 音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。 |
| `v_long_31min.mp4` | 音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。 |
| `v_noaudio.mp4` | 无法解码音频：Error opening output files: Invalid argument |
| `v_noaudio.mkv` | 无法解码音频：Error opening output files: Invalid argument |
