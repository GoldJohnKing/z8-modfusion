# Z8 ModFusion GUI v2 设计规范（Tauri v2）

> 冻结说明：本文为 GUI v2 重写的设计冻结文档，随实现方案固定。固件版本、文件大小、SHA-256 与 Build ID 的权威来源仍是仓库内的 `release-manifest.json`、`rules/card-assets.json`、`src/z8aio/catalog.py` 与 git 子模块索引，不在本文重复固定。

## 1. 目标与范围

本项目将 Windows 10/11 桌面端固件生成器重写为 Tauri v2 应用（`z8-modfusion-gui/`），彻底移除旧版 Python/PySide6 GUI 及其构建环境和旧测试，保持全离线开箱即用。

核心边界：
- 仅面向 Windows 10/11 打包分发；Rust 核心模块与前端组件支持在 WSL/Linux 下直接运行单元和集成测试。
- WebView2 采用 Tauri v2 默认 Bootstrapper 模式，不打包 Fixed Version 离线运行时。
- 不打包内嵌中文字体（直接复用 Windows 系统字体栈），移除 PySide6/Qt 运行时。
- 固件版本和默认配方与当前仓库一致：`recipes.json` 当前仅包含 1 套默认推荐配方（`stable-recommended`，涵盖 `card-models.json` 的全部 16 个默认模型与公共资源 `ZF_GRAIN.BIN`）。UI 完整支持 1–2 套配方，当 `recipes.length === 1` 时自动隐藏配方切换卡片。
- 正式发布版不包含 HTML 原型底部的异常场景模拟器。

## 2. 技术栈与目录结构

- 壳体与后端：Tauri v2（Rust + Tokio + `serde` + `sha2` + `sha1` + `flate2` + `windows-sys`），所有文件 I/O、流式哈希、补丁合成与 FFmpeg 解码均在后台线程执行，进度事件按 60 ms 节流经 `tauri::ipc::Channel` 推送。
- 前端：Preact + TypeScript + Vite + Tailwind CSS v3 + `lucide-preact`，使用 `bun` 管理依赖，不引入重型状态管理库。
- 精简 FFmpeg：沿用 `scripts/build_ffmpeg_slim.py` 产出的 Windows 精简 `ffmpeg.exe`（LGPL-2.1-or-later），作为 Tauri sidecar 放入 `z8-modfusion-gui/src-tauri/binaries/ffmpeg-x86_64-pc-windows-msvc.exe`。

关键目录与文件：
- `z8-modfusion-gui/`：Tauri v2 工程根目录（`src/` 前端源码，`src-tauri/` Rust 源码、配置、sidecar 与资源目录）。
- `scripts/validate_and_prune_recipes.py`：`recipes.json` 严格校验与未引用模型裁剪脚本。
- `scripts/build_gui_data.py`：校验并组装 `z8-modfusion-gui/src-tauri/resources/`、生成 `recipes.json`、自动执行裁剪与哈希核对、复制精简 `ffmpeg.exe` sidecar。
- `scripts/build_gui_exe.ps1`：Windows 一键打包脚本（UTF-8 BOM），串联精简 FFmpeg 构建、资源组装校验与 `tauri build`，输出产物至 `build/gui/`。

## 3. 数据契约（`recipes.json`）

`scripts/build_gui_data.py` 从 `release-manifest.json`、`rules/card-assets.json` 与 `src/z8aio/catalog.py` 生成 `src-tauri/resources/recipes.json`：
- `schema_version`: `1`
- `baseline`: `camera`（`Nikon Z8`）、`official_firmware`（`C 3.11`）、`expected_filename`（`Z_8_0311.bin`）、`expected_sha256`（取自 `release-manifest.json`）
- `common_assets`: `ZF_GRAIN.BIN`（`assets/card/ZF_GRAIN.BIN` → `FWEXT/ZF_GRAIN.BIN`）
- `recipes`: 当前含 1 项 `stable-recommended`（`is_default: true`，`is_experimental: false`），包含 16 个默认模型文件（`kind` 为 `replacement` 或 `additive`）与 `camera_guidance`（策略开关与重启提示）

未被引用的模型变体由 `scripts/validate_and_prune_recipes.py --verify-hashes --apply` 在构建期自动清理。

## 4. Rust 后端模块与安全约束

### 4.1 `core/hash.rs` 与 `core/recipe.rs`
- 流式 SHA-256（1 MiB 缓冲，支持 `AtomicBool` 取消与字节进度回调）与大端 CRC16-HQX（多项式 `0x1021`，初始值 `0`）。
- 解析 `recipes.json` 与 `release-manifest.json`，提取输出固件文件名（如 `Z_8_AIO_0501p1.bin`）、期望大小与哈希、Build ID、补丁文件与 `owned_names`。

### 4.2 `core/patcher.rs`（纯 Rust 补丁合成）
- 校验原厂 `Z_8_0311.bin`：检查文件长度与 SHA-256；能识别其他版本固件时返回 `WRONG_VERSION`，否则返回 `HASH_MISMATCH`。
- 解包原厂包：按固定偏移恢复 XOR 表（A/B/C），解密包体，校验 5 模块目录、CRC16-HQX、SHA-1 与固定模块 SHA-256，提取 `stock_main`。
- 解析并应用 `Z8MODPT1` 补丁：核对头部 JSON 与 `release-manifest.json`，受限 zlib 解压，单遍执行 varuint `copy` / `data` 记录并校验边界与追加区全覆盖，核对合成 MAIN 的 SHA-256。
- 重封升级包：拼接 EG 模块与 CRC16-HQX，按 `release-manifest.json` 版本派生模块名重写目录，重算包体 CRC16-HQX、SHA-1 与 XOR 加密，核对最终输出大小与 SHA-256。

### 4.3 `commands/cards.rs` 与 `commands/writer.rs`
- Windows 侧通过 Win32 API 枚举可移动驱动器，读取文件系统、卷标、剩余空间与只读状态；目录检测逻辑独立封装，支持无 Win32 环境下的单元测试。
- 检测卡目录状态：`none`、`clean`、`fenestra_only`、`coexist`、`old_bins`、`readonly`、`low_space`。
- 写入流水线安全底线：
  1. 输出固件文件名取自 `release-manifest.json` 的 `output.filename`，不写死为 `Z_8_0311.bin`。
  2. 仅存在 `FENESTRA` 时自动无损重命名为 `FWEXT`；两者并存时保留 `FENESTRA` 不动并给出警告。
  3. 写入采用同目录 `<name>.z8aio-tmp` 原子写入加 `flush` / `sync_all` 后重命名，写入前清理上次崩溃残留的 `.z8aio-tmp`。
  4. 写入后清理 `FWEXT/` 下属于 `owned_names` 但不在当前配方内的旧模型，绝不触碰 `.CFG`、`LUTS/`、`FACEGAL2.BIN`、`FACETHM.BIN` 或 `SAFE.FLAG`。
  5. 逐文件全量读回 SHA-256 校验，不通过则阻断并指出具体文件。
  6. 仅在全部读回校验通过后，才删除用户弹窗确认的旧 `.bin` 文件（禁止路径分隔符与 `..`，禁止误删本次新写入的升级包）。
  7. 留档 `verification.json` 至 `%TEMP%\z8-modfusion\build-<BuildID>-<ts>\`；取消操作通过 `AtomicBool` 在 1 MiB 块边界安全中止。

### 4.4 `commands/shutter.rs`（快门声工作台）
- 后台调用内置精简 FFmpeg（开发环境回退系统 `ffmpeg`）解码音视频至 48 kHz 双声道浮点 PCM（上限 30 分钟），流式计算 3,000 点峰值数组返回前端，不向前端传递巨量原始 PCM。
- 支持随时终止正在运行的 FFmpeg 子进程（`cancel_shutter_import`）。
- 试听接口仅渲染当前选区（0.15 s 至 1.50 s，首尾 2 ms 升余弦淡入淡出，`-0.3 dBFS` 峰值归一化）为小体积 WAV 字节交由前端 Web Audio API 播放。
- 导出接口严格按 48 kHz / 2ch / 16-bit PCM WAV 写出至目标目录 `CUSTOM_SOUND/`（文件名清理并限长 111 字符，体积上限 524,288 字节）。

### 4.5 `commands/system.rs`
- 提供应用元数据、Build ID、程序自身 SHA-256（后台计算）、配方清单、配套工具可用状态、许可文件只读查看（防路径穿越）、外部链接与系统默认程序打开（手册与 F LUT 包）。

## 5. 前端视图与视觉规范

完全遵循原型与设计规范的 Nikon 专业影像工具风格：
- 主题：默认跟随系统深/浅色并支持手动切换；深色背景 `#141416`、侧栏 `#1B1B1F`、卡片 `#1E1E22`；浅色背景 `#F5F6F8`、侧栏与卡片 `#FFFFFF`；主强调色 `#EAB308` / `#FACC15`。
- 布局：左侧窄导航栏（`>=1024px` 宽 `196px`，`768-1023px` 折叠为 `76px` 纯图标，`<768px` 转为顶部水平栏）加居中主舞台（`max-w-4xl`）。
- 四个主视图：
  1. `FlashView`：顶部「完整刷写 / 仅更新模型」切换、3 步线性流、`CardPicker`、`RecipeSelector`（单配方自动隐藏）、`OldBinsModal`、三阶段进度与取消、异常恢复与 `CameraChecklist`（含可折叠 Build ID 留档详情）。
  2. `ShutterView`：高 DPI `<canvas>` 波形编辑器（选区平移、左右手柄 0.15s–1.50s 缩放限制、滚轮缩放、`Shift+滚轮`/中键平移、导入遮罩与取消）、Web Audio 试听、文件名编辑与目标选择导出。
  3. `ToolsView`：按需懒加载子标签页（滤镜槽管理、LUT 转 NP3、LUT 包与手册）；离线 HTML 工具支持内嵌预览并提供「在浏览器中打开」以便使用 File System Access API 直写存储卡。
  4. `AboutView`：精简重写，不做冗长堆砌；呈现基线版本、Build ID 与程序 SHA-256 一键复制、三条简明风险声明，以及仅涵盖实际内置组件的开源许可清单与弹窗原文阅读器（包含 `ZF_GRAIN.BIN` 分发风险说明）。

## 6. 旧版清理与文档更新

- 移除 `src/z8aio_gui/`、`tools-src/gui-build/`、旧版 PySide6 测试（`tests/test_gui_*.py`）及不再使用的字体/Qt/Octicons 许可与图标资产。
- 保留 `src/z8aio/` 与命令行发布套件相关脚本及测试，清理 `src/z8aio/card_assets.py` 中对旧冻结布局的过时引用。
- 更新 `DEVELOPMENT.md`、`README.md`、`docs/release-assets.md`、`docs/release-user-guide.md` 与 `assets/README.md`，保持文档只描述当前状态且所有相对链接可解析。
