# 图形界面程序构建方法（Windows 单文件 exe）

本文只记构建与自检的方法。历次构建的具体结果（产物大小、哈希、耗时、逐次
验收）不进文档：发布时写进发布提交说明，历史见 Git。

## 一、构建环境

| 项 | 版本 |
|---|---|
| 系统 | Windows 11 |
| 编译器 | MSVC 14.5（`vswhere` 定位） |
| Python | uv 管理的 CPython 3.13 |
| Nuitka | 4.4.2（`nuitka[onefile]`，带 zstandard） |
| 界面库 | PySide6-Essentials 6.12.1（Qt 6.12.1） |
| 构建环境 | `tools-src/gui-build/`（`pyproject.toml` 加 `uv.lock`，不含 numpy） |
| 音频解码 | 本项目精简构建的 FFmpeg 9.0.2（LLVM-MinGW 交叉编译，LGPL-2.1-or-later；冻结程序只调用数据目录内的 ffmpeg.exe，源码环境使用系统 PATH 中的 ffmpeg） |

## 二、构建命令

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本先把 `tools-src/gui-build/` 下的 `pyproject.toml` 和 `uv.lock` 复制到
Windows 临时目录 `%TEMP%\z8modfusion-gui-build`，再用 `uv sync --locked`
创建构建环境。随后脚本调用 `scripts/build_gui_data.py --prepare-stage` 核对
`build/gui-data/`，核对内容如下：

- 数据目录里的 `release-manifest.json` 与仓库根目录的同名文件逐字节相同。
- 补丁与三份字体的哈希等于脚本里记录的期望值；数据目录只按白名单复制，
  不包含旧版 `FENESTRA/` 卡文件目录。
- 许可文本、配套工具文件、模型文件和图标与仓库里的源文件逐字节相同；
  问号说明卡片只显示文字，不打包对比图。
- `refs/z8-card-wav/` 里要复制的文件，哈希与上游 `source-manifest.json` 一致。

校验通过后，脚本只按白名单把文件复制到暂存目录，并从 `z8aio_gui` 读取程序名称、
作者、版本号和输出文件名。暂存内容是 `KIT_SRC_MODULES` 的用户侧模块、
`src/z8aio_gui/` 的全部 `.py` 文件、`KIT_CARDWAV_FILES` 列出的文件、`assets/app.ico`
和数据目录（暂存名 `z8aio_gui_data/`）。编译结束后产物复制到 `build/gui/`，脚本默认
自动删除临时暂存目录。需要排查编译产物时可以传 `-KeepStage` 保留暂存目录。
`-Mode standalone` 生成一个目录，用来核对程序里带了哪些文件。

精简 FFmpeg 构建：`scripts/build_gui_exe.ps1` 在 `build_gui_data.py --prepare-stage` 之前通过 `wsl.exe` 调用 `scripts/build_ffmpeg_slim.py`，使用 `tools/mingw-w64/bin` 中的 LLVM-MinGW 工具链，从固定 SHA-256 的 FFmpeg 源码交叉编译 `build/ffmpeg-slim/win64/ffmpeg.exe`。脚本只启用常见容器解复用、音频解码、`aresample` 滤镜和 `pcm_f32le` 输出，关闭视频解码、GPL 组件、网络、硬件加速和外部库；产物约 4.85 MB、LGPL-2.1-or-later，构建清单写入 `build/ffmpeg-slim/manifest.json`。缓存命中时脚本核对 manifest 后复用，配置或源码变化时自动重建。

注意：从 Windows 通过 `\\wsl.localhost` 传给 `--stock` 的路径不能穿过 WSL 侧的软链接（Windows 不跟随 WSL 的软链接，程序会报「原厂固件文件不存在」），要用固件文件的真实路径。

## 三、Nuitka 参数

| 参数 | 作用 |
|---|---|
| `--enable-plugin=pyside6` | 让 Nuitka 处理 Qt 的 DLL 和插件 |
| `--include-package=z8aio`、`z8aio_gui`、`z8cardwav` | 把三个包编译进程序（暂存目录的 `z8aio` 仅含用户侧模块） |
| `--nofollow-import-to=numpy` | `release.py` 里开发侧才用的 numpy 不进程序 |
| `--include-data-dir=<数据目录>=z8aio_gui_data` | 清单、补丁、模型、配套工具、内嵌字体、许可文本与图标，按白名单打包 |
| `--include-data-files=<input.json>=resources/input.json` | `z8cardwav` 按 `__file__` 的上一级找这个文件 |
| `--noinclude-qt-plugins=tls` | 不带 tls 插件和它依赖的联网支持 |
| `--noinclude-dlls=...` | 去掉软件 OpenGL 渲染器、三个多余的平台插件、八个用不到的图片格式插件 |
| `--windows-icon-from-ico=assets/app.ico` | 程序图标 |
| `--windows-console-mode=disable` | 不显示控制台窗口 |
| `--include-data-files=$slimFfmpeg=z8aio_gui_data/ffmpeg.exe` | 只把本项目精简构建的 FFmpeg 可执行文件放进数据目录，不用 imageio-ffmpeg 或系统 ffmpeg；构建脚本核对内嵌哈希和 8 MB 上限，自检执行数据目录内 `ffmpeg.exe -version` 并核对版本 |

两个要知道的行为：

- Nuitka 的 `--include-qt-plugins` 只会在默认集合上往上加，往下减要用
  `--noinclude-qt-plugins`（按类）和 `--noinclude-dlls`（按文件，匹配发布
  目录里的路径）。
- 构建环境里没有 `zstandard` 时，单文件不压缩（产物大一倍多）。
- `build_gui_exe.ps1` 里为 `models/` 子目录写的包含项是每个子目录一条
  「源模式=目标目录/」；三段式「源=目标=模式」在 Nuitka 4.4.2 会报
  "matches more than one file, but target has no trailing slash"，
  `--include-data-dir` 又会忽略 `.BIN`。

## 四、发布目录内容（standalone 核对用）

用 `-Mode standalone -KeepStage` 检查 `%TEMP%\z8modfusion-gui-build\dist\z8aio_gui.build`：
Nuitka 编译并链接约 29 个 C 文件进入主程序，发布目录里没有单独的
`z8aio_gui.dll`，开发侧的 `compose`、`pcnnp`、`smoke`、`audit`、`harvest`
等模块不进入暂存目录，也不被编译。

发布目录中和界面有关的部分：

- 主程序：`z8-modfusion-gui-<版本>-win64.exe`。
- Qt 的 DLL：`qt6core`、`qt6gui`、`qt6widgets`、`qt6svg`，以及
  `qt6network`。`qt6network` 是 PySide6 的 QtGui 绑定模块自己依赖的，
  程序不联网。
- Qt 插件五个：`platforms/qwindows`、`styles/qmodernwindowsstyle`、
  `imageformats/qsvg`、`imageformats/qico`、`iconengines/qsvgicon`。
- Python 运行时：`python313.dll`、`libcrypto-3-x64.dll`（算 SHA-256 要用）、
  几个标准库扩展模块和 VC++ 运行库。
- 数据目录 `z8aio_gui_data/`（按 `build_gui_data.py` 的白名单）和
  `resources/input.json`。

没有带进去的：`opengl32sw.dll`、tls 插件、QML、翻译文件、Tcl/Tk。

## 五、自检方法

把 exe 复制到本地临时目录后运行：

```powershell
.\z8-modfusion-gui-<版本>-win64.exe --verify-bundle <报告路径> --stock <Z_8_0311.bin 的路径>
```

退出码 0 且各项 PASS 即通过。各项的含义：

- 资源：清单能正常解析，白名单里的补丁、字体、许可文本、配套工具文件、
  模型文件、图标和冻结程序数据目录内的 `ffmpeg.exe` 都在。补丁、字体和
  许可文本的 SHA-256 在组装数据目录与暂存时逐项校验，带 `--stock` 运行
  生成时，`run_build` 会再次校验补丁和输出包哈希。
- 界面：构造主窗口并加载 SVG 图标，不开窗口。
- z8cardwav：封包代码能导入，并且真的读到它运行时要用的 `input.json`。
- ffmpeg：冻结程序检查数据目录内的 `ffmpeg.exe` 能运行且版本正确；
  源码环境检查系统 PATH 中的 ffmpeg。
- 生成：用这个 exe 把生成流程跑一遍，核对输出包的 SHA-256 等于清单里的
  冻结值。临时目录用完即删，exe 旁边不留 `out`。

不带 `--stock` 时不运行生成，只检查资源、界面、配套工具、z8cardwav 和
ffmpeg。编译之前先在 Windows 上用 Python 直接跑过同样的自检。建议再在
干净隔离目录（只放 exe 和一份原厂包、裁剪 PATH、移除 PYTHONPATH、注入
干扰 `Z8AIO_GUI_DATA`、换工作目录）复跑一次，确认程序不被环境变量劫持。

## 六、已知限制

- 程序没有数字签名。第一次运行会出现「Windows 已保护你的电脑」，
  点「更多信息」，再点「仍要运行」。
- 单文件每次启动都把内容解压到 `%TEMP%\onefile_*`，约 3 秒。
- Windows 的 offscreen 平台没有字体数据库，「哈希行不被裁切」这项
  只有截图证据，没有自动化测试。
- 编译进 exe 的程序不读环境变量 `Z8AIO_GUI_DATA`，只认内嵌的数据目录。
  这个环境变量只在用源码运行时有效，是给测试和开发用的。
