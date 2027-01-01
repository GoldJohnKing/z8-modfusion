# 图形界面程序构建方法

本文记录图形界面程序（`z8-modfusion-gui/`）的构建与自检方法。第一、二节是 Windows 单文件 exe，第三节是 macOS 应用。

## 一、Windows 构建环境

- Windows 10/11 宿主：MSVC（`vswhere` 定位）、Rust（`cargo`）、Bun（`bun`）。
- WSL2 侧：`uv`（Python 3.12 环境）与 `tools/mingw-w64/`（LLVM-MinGW，供精简 FFmpeg 交叉编译）。
- 产物为单一便携 `.exe` 文件，无需安装，静态链接 WebView2Loader 并复用系统 WebView2 与系统字体，不含 Python/Qt 运行时。

## 二、Windows 构建步骤

1. 准备并校验资源目录与精简 FFmpeg：

```sh
uv run python scripts/build_gui_data.py --require-ffmpeg
```

脚本核对 `release-manifest.json`、预编译补丁、`rules/card-assets.json`、`card-assets/`、配套工具网页（`Nikon-Slot-Manager.html` 与 `LUT-to-NP3.html`）、F LUT 压缩包、使用手册 PDF、许可文本与精简 FFmpeg，生成 `z8-modfusion-gui/src-tauri/resources/recipes.json`，并调用 `scripts/validate_and_prune_recipes.py --verify-hashes --apply` 自动裁剪未引用模型。

2. 在 Windows 侧执行一键构建脚本：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1
```

开发验证期间若本机未放置 `manuals/` 下的 PDF 手册，可附加 `-AllowMissingManuals`。脚本执行 `bun run tauri build --no-bundle` 编译裸可执行文件，再调用 `scripts/build_gui_data.py --pack-exe` 将校验后的资源目录与精简 `ffmpeg.exe` 压缩并附带 `Z8MFOOT1` 完整性尾标写入单一便携 `.exe`，输出至 `build/gui/`。

3. 自动隔离自检：脚本会把生成的单文件 `.exe` 复制到空白临时目录并执行 `--verify-bundle`，确认零外部文件即可完成自解压与全量清单校验。

## 三、macOS 构建

环境：Xcode 命令行工具、Rust、Bun（没有安装时脚本通过 `npx` 临时运行）、Python 3.12 或更高（有 `uv` 时优先用 `uv`）。产物架构与构建机一致，Apple 芯片与 Intel 各自在对应机器上构建。

本地数据输入齐备时：

```sh
scripts/build_gui_macos.sh
```

本地没有 `card-assets/`、`manuals/` 和预编译补丁时，从同一发布的 Windows 单文件 exe 读取数据资源。脚本只读取文件，不运行它；内嵌的 `release-manifest.json` 与当前检出不一致时报错停下：

```sh
scripts/build_gui_macos.sh --from-exe <Windows exe 路径>
```

脚本依次完成：

1. `scripts/build_ffmpeg_slim_macos.py` 用与 Windows 版相同的源码和功能集编译精简 FFmpeg，并确认它只链接系统库。
2. `scripts/build_gui_data.py` 组装并校验数据资源，暂存目录是 `build/gui-macos-stage/`。
3. 按 `src-tauri/tauri.bundle-macos.conf.json` 编译 `Z8 ModFusion.app`。数据资源放在 `Contents/Resources/resources/`，FFmpeg 放在 `Contents/MacOS/`，整体做 ad-hoc 签名。往可执行文件尾部附加数据会破坏签名，所以 macOS 不用 `Z8MFOOT1` 单文件格式。
4. 打包 DMG 到 `build/gui/`，再从挂载后的 DMG 执行 `--verify-bundle`，核对补丁和模型文件的 SHA-256。

应用没有 Apple 开发者签名和公证，用户首次打开要在系统设置里放行。

macOS 在 exFAT 卡上会为应用创建的文件附带 `._` 开头的伴生文件。写卡代码（`core-lib/src/appledouble.rs`）在写完每个文件后删除对应的伴生文件，避免卡根出现第二个 `.bin`。

## 四、开发期测试

- Python 资源组装、配方裁剪与单文件封装测试：`uv run pytest tests/test_gui_v2_data.py`
- Rust 核心逻辑、单文件解包器与真实固件合成测试：`cargo test --manifest-path z8-modfusion-gui/src-tauri/core-lib/Cargo.toml`
- 前端逻辑与生产构建校验：在 `z8-modfusion-gui/` 下执行 `bun test && bun run build`
