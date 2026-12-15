# 快门声剪辑工具 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有 PySide6 GUI 的配套工具页交付一个可裁剪、试听、淡入淡出、归一化并导出 z8-card-wav 格式的「快门声剪辑工具」。

**Architecture:** 纯标准库模块 shutter_audio.py 处理音频解码、转换和 WAV 写出。Qt 模块 shutter_sound.py 提供自绘波形、编辑器窗口和播放后端。主窗口只追加 native 工具注册与卡片配置。

**Tech Stack:** Python 3.12 标准库、PySide6-Essentials 6.12.1、pytest、ruff。

**Spec:** docs/superpowers/specs/2026-12-15-shutter-sound-tool-design.md

## Global Constraints

- 不导入 numpy 或 QtMultimedia；使用 imageio-ffmpeg 0.8.2 内嵌的 FFmpeg 9.0.2 解码非 WAV 音频和视频音轨，许可与来源随程序内嵌。
- 输出格式：48 kHz、双声道、16-bit PCM RIFF WAV，PCM 不超过 288,000 字节，时长不超过 1.5 秒。
- 淡入淡出各 2 毫秒，首尾采样为静音；峰值归一化到 -0.3 dBFS。
- 导出目录默认是 exe_dir() / "CUSTOM_SOUND"，导出成功后弹窗提示复制到存储卡根目录。
- 所有按钮 setAutoDefault(False)，配色只取 theme.Palette。

## Review Focus

- 输入时长超过 1.5 秒时，拖动起点或终点不能让选区超过上限。
- 长度不能被采样率整除的选区在重采样后不能超过 72,000 帧。
- 全静音或峰值极小的选区不能出现除零或异常增益。
- 非 ASCII、带路径分隔符、过长或 Windows 保留名的文件名必须被拒绝。
- 导出失败或预览失败时窗口不能卡死，也不能留下临时文件。

---

### Task 1: 纯音频处理模块

**Files:**
- Create: src/z8aio_gui/shutter_audio.py
- Test: tests/test_gui_shutter_audio.py

**Interfaces:**
- Produces: `decode_audio(path: Path) -> AudioData`, `compute_peaks(audio, points) -> list[tuple[float,float]]`, `render_clip(audio, start, end) -> RenderedClip`, `validate_output_filename(name) -> str`, `suggest_filename(path) -> str`, `export_clip(audio, start, end, output_dir, filename) -> ExportResult`。

- [ ] 编写 WAV 编解码、重采样、淡化、归一化、文件名和原子写出测试，先运行确认失败。
- [ ] 实现 shutter_audio.py 并运行测试通过。

### Task 2: 波形控件与编辑窗口

**Files:**
- Create: src/z8aio_gui/shutter_sound.py
- Test: tests/test_gui_shutter_sound.py

**Interfaces:**
- Produces: `WaveformView`, `ShutterSoundDialog`, `PreviewBackend`。窗口公开 load_audio、handle_drop、set_selection、selection_seconds、play/stop、export。

- [ ] 编写波形手柄拖动、选区上限、高亮绘制、拖放、预览、导出弹窗和主题测试，先运行确认失败。
- [ ] 实现 waveform 绘制、窗口布局、播放后端和导出流程并运行测试通过。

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

- [ ] 更新卡片数量、顺序和样式表测试，先运行确认失败。
- [ ] 追加注册表条目、主题控件样式和 App 工厂注册，运行测试通过。

### Task 4: 用户文档与完整验证

**Files:**
- Modify: docs/release-user-guide.md（如现有测试计数受影响则同步测试）
- Modify: README.md（仅在需要时补充工具说明）

- [ ] 更新说明文档，执行全部 GUI 相关测试、ruff 检查和源码态 --verify-bundle，确认无失败。
