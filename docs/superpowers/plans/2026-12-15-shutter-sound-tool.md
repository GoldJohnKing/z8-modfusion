# 快门声剪辑工具 Implementation Plan

> 状态：已完成。本计划记录 2026-12-15 的实现过程，最终行为以设计文档和代码为准。

**Goal:** 在现有 PySide6 GUI 的配套工具页交付一个可裁剪、试听、淡入淡出、归一化并导出 z8-card-wav 格式的「快门声剪辑工具」。

**Architecture:** 纯标准库模块 `shutter_audio.py` 处理流式音频解码、转换和 WAV 写出。Qt 模块 `shutter_sound.py` 提供自绘波形、编辑器窗口和播放后端。主窗口追加 native 工具注册与卡片配置。

**Tech Stack:** Python 3.12 标准库、PySide6-Essentials 6.12.1、pytest、ruff。

**Spec:** docs/superpowers/specs/2026-12-15-shutter-sound-tool-design.md

## Global Constraints

- 不导入 numpy、QtMultimedia 或 imageio-ffmpeg。发布版使用内嵌的精简 FFmpeg 9.0.2 解码非 WAV 音频、压缩 WAV、多声道 WAV 和视频音轨，源码环境使用系统 ffmpeg。
- 输出格式：48 kHz、双声道、16-bit PCM RIFF WAV，PCM 不超过 288,000 字节，时长不超过 1.5 秒。
- 淡入淡出各 2 毫秒，首尾采样为静音；峰值归一化到 -0.3 dBFS。
- 导出目录默认是 `exe_dir() / "CUSTOM_SOUND"`，导出成功后弹窗只说明把文件夹复制到存储卡根目录和相机选择步骤，不显示导出路径。
- 所有按钮 `setAutoDefault(False)`，配色只取 `theme.Palette`；正文使用内嵌 Sarasa UI SC，等宽内容使用内嵌 Cascadia Mono。

## Review Focus

- 输入时长超过 1.5 秒时，拖动起点或终点不能让选区超过上限。
- 长度不能被采样率整除的选区在重采样后不能超过 72,000 帧。
- 全静音或峰值极小的选区不能出现除零或异常增益。
- 非 ASCII、带路径分隔符、过长或 Windows 保留名的文件名必须被拒绝。
- 导出失败或预览失败时窗口不能卡死，也不能留下临时文件。
- 长音轨解码不能同时保留多份完整数据；取消和关闭窗口必须让后台线程及时退出。

---

### Task 1: 纯音频处理模块

**Files:**
- Create: src/z8aio_gui/shutter_audio.py
- Test: tests/test_gui_shutter_audio.py

**Interfaces:**
- Produces: `decode_audio(path, should_cancel=None, peak_points=None) -> AudioData`, `compute_peaks(audio, points) -> list[tuple[float,float]]`, `render_clip(audio, start, end) -> RenderedClip`, `validate_output_filename(name) -> str`, `suggest_filename(path) -> str`, `export_clip(audio, start, end, output_dir, filename) -> ExportResult`。

- [x] 编写 WAV 编解码、流式解码、重采样、淡化、归一化、文件名、取消和原子写出测试。
- [x] 实现 shutter_audio.py 并运行测试通过。

### Task 2: 波形控件与编辑窗口

**Files:**
- Create: src/z8aio_gui/shutter_sound.py
- Test: tests/test_gui_shutter_sound.py

**Interfaces:**
- Produces: `WaveformView`, `ShutterSoundDialog`, `SystemPreviewBackend`。窗口公开 load_audio、handle_drop、set_selection、selection_seconds、play/stop、export。

- [x] 编写波形手柄拖动、选区上限、高亮绘制、缩放平移、峰值聚合、拖放、预览、导出弹窗、关闭线程和主题测试。
- [x] 实现 waveform 绘制、窗口布局、播放后端和导出流程并运行测试通过。

### Task 3: 配套工具注册与主窗口接入

**Files:**
- Modify: src/z8aio_gui/companion_tools.py
- Modify: src/z8aio_gui/app.py
- Modify: src/z8aio_gui/theme.py
- Modify: tests/test_gui_companion_tools.py
- Modify: tests/test_gui_app.py

**Interfaces:**
- Consumes: ShutterSoundDialog。
- Produces: COMPANION_TOOLS 新增 key 为 shutter_clipper 的 native 条目，App 默认注册对应工厂。

- [x] 更新卡片数量、顺序和样式表测试。
- [x] 追加注册表条目、主题控件样式和 App 工厂注册，运行测试通过。

### Task 4: 用户文档与完整验证

**Files:**
- Modify: docs/release-user-guide.md
- Modify: README.md
- Modify: assets/FFmpeg-NOTICE.md
- Modify: scripts/build_ffmpeg_slim.py
- Modify: scripts/build_gui_exe.ps1

- [x] 更新说明文档。
- [x] 执行全部 GUI 相关测试、ruff 检查和源码态 `--verify-bundle`。
