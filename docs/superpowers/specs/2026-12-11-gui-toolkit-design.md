# 图形界面固件生成工具设计（Windows 单文件 exe）

日期：2026-12-11
状态：待维护者批准
分支：gui-toolkit

## 一、目的

用户现在要生成升级包，需要先装 Python，再在命令行里跑脚本。目标是把这一步做成一个双击就能用的 Windows 单文件程序：用户选好原厂 C 3.11 升级包，点一下生成，就得到可以直接刷写的升级包和存储卡文件。程序不要求安装 Python、编译器或任何依赖。

## 二、目标

1. 双击运行，零安装。
2. 界面只有两步：选择固件，生成并校验。
3. 只认两个哈希：输入原厂包的 SHA-256，输出升级包的 SHA-256。
4. 产物固定写到程序所在目录的 `out` 文件夹，里面是升级包、`FENESTRA` 文件夹和校验报告，用户整份拷到卡上。
5. 界面主题跟随系统的浅色和深色。
6. 生成完成后，`out` 里有升级包和 `FENESTRA` 文件夹。

## 三、不做的事

- 不做 Linux 和 macOS 的图形界面，这两个平台继续用脚本和命令行。
- 不校验程序自身的哈希。
- 不让用户配置输出目录。
- 不做「校验已有产物」功能。
- 不改补丁格式、清单、冻结值、compose 流程和命令行入口。
- 不做批量处理。

## 四、约束

- 冻结值不变。`release-manifest.json` 是唯一依据，当前指向 04.06.p1：补丁 `Z_8_AIO_0406p1.patch`（7,499,991 字节，`46bf5add…`）、原厂包 `Z_8_0311.bin`（99,051,117 字节，`d67413c2…`）、输出包 `Z_8_AIO_0406p1.bin`（99,099,685 字节，`2d923ca9…`）。
- 构建只能在 Windows 侧做。已确认的环境：MSVC 14.52.37025 与 14.44.35207、`vcvars64.bat`、Windows SDK 10.0.28000.0、uv 0.9.5、uv 管理的 CPython 3.13.9（自带 tkinter，Tcl/Tk 8.6）。Nuitka 尚未安装。
- 仓库在 WSL 的 ext4 上。构建脚本先把需要的源码复制到 Windows 临时目录，再在那边编译。
- 用户侧逻辑保持纯标准库。图形界面调用 `src/z8aio/release.py` 里现成的 `run_build(stock=…, patch=…, output_dir=…, manifest=…)`，不复制其中的逻辑。这个函数只收关键字参数；界面先删掉 `out`，所以用不上 `force`。
- 构建环境是一个独立的最小环境，放在 `tools-src/gui-build/`，只装 nuitka、sv_ttk、tkinterdnd2，不改仓库的 `pyproject.toml` 和 `uv.lock`。`release.py` 有三个开发侧函数在函数内部 import numpy（`_gram_index`、`diff_records`、`stock_leak_stats`），构建环境里不能有 numpy，构建脚本加 `--nofollow-import-to=numpy`。
- 编译器用 MSVC。构建脚本传 `--msvc=latest`，先检测 MSVC 是否存在，找不到就直接失败，不让 Nuitka 自动下载 MinGW64（那会在项目目录和临时目录之外装东西）。
- 第三方依赖按哈希锁定。tkinterdnd2 在 2026 年 7 月的 0.6.0 有过恶意版本事件（ReversingLabs 记录），当前 0.7.0 扫描没有恶意证据。构建脚本按 wheel 的 SHA-256 锁定 0.7.0，不跟随最新版。
- 许可证：仓库自有代码 AGPL-3.0；内嵌的 z8-card-wav 代码 GPL-3.0-only；内嵌的 FENESTRA 卡文件 CC BY-NC-SA 4.0（权利人 YCX81），仅限非商业使用。
- 环境规范：Windows 侧的 Python 用 uv 管理；多条 PowerShell 命令写进 `.ps1` 再执行；不在项目目录之外安装东西。

## 五、方案对比

打包方式：

| 方案 | 结论 |
|---|---|
| Nuitka 单文件 | 采用，维护者选定。启动时间和杀毒软件拦截情况没有公开证据，以实测为准。 |
| PyInstaller 单文件 | 未采用。 |
| 免安装 Python 加启动脚本 | 未采用。不是单个可执行文件。 |

界面技术：

| 方案 | 结论 |
|---|---|
| tkinter 加 sv_ttk | 采用。sv_ttk 2.6.1，MIT 许可，没有额外依赖，wheel 约 50 KB。 |
| tkinter 手工主题 | 未采用。现代感有限。 |
| PySide6 | 未采用。体积多 50 MB 以上，许可和打包都更重。 |

拖拽：tkinterdnd2 0.7.0（Eliav2 维护，MIT 许可，wheel 约 820 KB）。Nuitka 单文件模式下它的 tkdnd 二进制默认不会被打进程序，构建脚本要显式加入数据目录（Nuitka issue 1562）。

界面布局：在单栏卡片、左右分栏、三步向导三版里采用向导，并按维护者要求把校验和完成并成一步。拷卡提示放在完成弹窗里，不占主界面。

## 六、界面

主窗口：

- 左上角：项目名 Z8 ModFusion、作者 GoldJohnKing、版本 v0.0.1（占位）。
- 右上角：GitHub 图标按钮（打开项目主页）和帮助按钮。
- 步骤条两步：选择固件，生成并校验。
- 第一步：一个「选择原厂固件」按钮，点击后弹出 Windows 的选择文件对话框。整个窗口是拖放区域。已选文件用一行显示文件名，以及「SHA-256 与期望值一致」或「SHA-256 不匹配」。
- 第一步底部：「生成并校验」按钮，没有有效文件时禁用。
- 第二步：进度条、当前步骤文字（例如「应用预编译补丁」）、结果块（文件名、字节数、实际 SHA-256、期望 SHA-256、「打开输出文件夹」、「复制哈希」）、「重新选择固件」。
- 主题：sv_ttk。sv_ttk 2.6.1 自己不读系统设置，程序用 `winreg` 读 `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\AppsUseLightTheme`，启动时读一次，窗口获得焦点时再读一次，有变化就调 `sv_ttk.set_theme`。标题栏用 ctypes 调 `DwmSetWindowAttribute` 设成深色，不加新依赖。
- 拖放：tkinterdnd2 按控件登记投放目标。界面建好后遍历所有子控件逐个登记，之后新建的控件也要登记，否则落在按钮或框架上的拖放收不到。
- 不显示固件版本。文件名里带的版本号除外。

弹窗三个：

1. 确认删除。`out` 已存在时出现，写明完整路径和里面的文件数量，确认后整个目录删除。
2. 完成提示。生成成功后出现，说明把 `out` 里的所有文件复制到存储卡根目录，卡上只保留这一个 `.bin` 文件，其它 `.bin` 文件先删掉，然后在相机上执行固件升级。不加刷写风险提示。
3. 帮助。显示简要使用说明、包含的上游项目和功能、许可证、仓库地址。

## 七、行为

输入校验：选中或拖入文件后立刻计算 SHA-256，与清单里原厂包的期望值比对。不一致时提示，并禁用生成按钮。文件对话框按 `*.bin` 过滤，是否接受只看哈希，不看文件名。拖入多个文件时取第一个，并在状态行提示。

生成流程（在后台线程里跑）：

1. `out` 已存在：弹确认框，确认后整个目录删除。取消则回到第一步，不动任何文件。
2. 调用 `run_build`，输出目录是 `out`，清单和补丁用内嵌资源。
3. 同时替换 `sys.stdout` 和 `sys.stderr`（`run_build` 的报错走 stderr），把六步进度显示在界面上。冻结后的程序没有控制台，标准流指向 NUL，不替换就什么都收不到。
4. `run_build` 第一行会打印工具版本、固件版本和 Build ID，这一行不显示。六步进度映射成固定的中文步骤文字，不把原始输出直接贴到界面上，原始行里有完整路径。
5. `run_build` 返回 0：把内嵌的六个 FENESTRA 卡文件写入 `out/FENESTRA/`，然后弹完成提示。
6. 返回 1：显示错误，提示查看 `out/verification.json`。
7. 返回 2（输出目录建不出来、清单读不了）：不写报告，单独提示，不让用户去看报告。

边界情况：

- `out` 是同名文件而不是目录：报错，不删除。
- 删除用 `shutil.rmtree`。目录里有只读文件时要能继续删除，否则给出明确错误。
- 程序所在目录不可写：提示用户把程序放到可写位置，例如桌面或下载文件夹。
- 生成期间按钮禁用，不提供取消。点关闭时弹确认框，说明正在生成，退出后未完成的产物会在下次生成时删除，确认才退出。

结果块的数据来自 `out/verification.json` 的 `output` 段和 `result` 字段，再和清单里的期望值并排显示。`output` 段只有 `path`、`size`、`sha256`，失败时是 `null`，文件名从清单取。报告里的 `firmware_version` 和 `build_id` 不显示。

## 八、打包

- Nuitka 单文件，Windows x64，关闭控制台窗口。
- `z8cardwav` 用 `--include-plugin-directory=refs/z8-card-wav` 编译进程序，不用 `--include-data-dir`。Nuitka 的数据目录只复制非代码文件，`.py` 不会被复制（Nuitka issue 2666）。编译后模块的 `__file__` 在发布目录里，`z8cardwav/envelope.py` 按 `__file__` 的上一级找 `resources/input.json`，所以这个文件要放到发布目录的 `resources/` 下。这套代码只用标准库，`stack.py` 还会导入 `builder`。
- `src/z8aio` 的四个模块（`__init__.py`、`identity.py`、`envelope.py`、`release.py`）编译进程序。`z8aio.envelope.CARDWAV` 保持原样，编译进去之后导入会优先命中内置模块。
- 内嵌数据：`release-manifest.json`、补丁、六个 FENESTRA 卡文件、fenestra 的三个许可文本、仓库的 LICENSE、`resources/input.json`。
- sv_ttk 的包数据整个内嵌（`sv.tcl` 和 `theme/` 下的 `light.tcl`、`dark.tcl`、`sprites_*.tcl` 以及两张 spritesheet PNG），位置和编译后模块的 `__file__` 对应。
- tkinterdnd2 只内嵌 `tkdnd/win-x64` 整个子目录，包含 `pkgIndex.tcl`、`libtkdnd2.10.3.dll` 和七个 `tkdnd*.tcl`。CPython 3.13.9 用的是 Tcl 8.6，包里给 Tcl 9 的另一套目录不用内嵌。
- 原始程序路径用 `sys.argv[0]` 解析。Nuitka 单文件模式下 `__file__` 指向临时解压目录，不能用它定位 `out`。
- 六个 FENESTRA 卡文件取自 `refs/fenestra-z8`（钉在提交 `fe56c7e`）的 `research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/`。构建脚本按用户指南里的哈希逐个校验，和补丁一样。
- 体积先构建一次再量，然后写下载页。补丁 7.5 MB，每个固件版本要重新构建一次程序。
- 不做代码签名。下载页说明 Windows 的 SmartScreen 提示属正常，zip 套件保留作为后备。
- 构建完成后在 Windows 上验证四件事：主题加载成功，拖拽可用，`z8cardwav` 导入并读到 `input.json`，补丁应用成功。先用 standalone 构建验证 `z8cardwav` 和 `resources/input.json` 的位置，再做单文件。

## 九、哈希与验证

- 输入：原厂包 SHA-256 必须等于清单值，否则不生成。
- 输出：升级包 SHA-256 必须等于清单值。界面并排显示实际值和期望值，并提示与发布页公布的哈希核对。
- 程序自身的哈希不校验。发布页列出程序文件的 SHA-256，界面不涉及。

## 十、许可与署名

- 程序内带仓库 LICENSE（AGPL-3.0）、z8-card-wav 的 LICENSE 与 NOTICE、fenestra 的 LICENSE、LICENSE-Z8.md 与 NOTICE。
- 帮助窗口列出上游项目、功能、许可证和仓库地址，并写明 FENESTRA 卡文件仅限非商业使用。
- `FENESTRA` 文件夹里只放六个卡文件，不放许可文本，保持卡上布局干净。许可文本随程序分发，在帮助窗口里可以查看。
- 独立的 `fenestra-card-files.zip` 资产保持不变，命令行用户仍然用它。
- GitHub 图标用 GitHub 的标志图形，只用于链接到本项目仓库，不改色不改形。
- 程序内嵌 04.06.p1 补丁，补丁携带 expeed7-models 的权重字节。该仓库没有 LICENSE 文件，`docs/release-assets.md` 已记录维护者知悉并接受这一分发风险。程序沿用同一决定。

帮助窗口里的上游清单：

| 功能 | 来源 | 许可证 |
|---|---|---|
| FENESTRA 扩展（胶片模拟等，存储卡加载六个组件文件） | fenestra-z8 | CC BY-NC-SA 4.0 |
| 单点被摄体侦测 | z8-single-point-subject-detection | GPL-3.0 |
| 存储卡自定义快门音 | z8-card-wav | GPL-3.0-only |
| 主体识别模型优化 | expeed7-models | 上游仓库没有 LICENSE 文件 |
| N-RAW 画质行为修复、Live 录音保护 | 本项目 | AGPL-3.0 |

## 十一、文档更新

- 用户指南增加图形界面流程，命令行流程保留。
- 用户指南第六节现在写着「必须改名为 `Z_8_0406.bin`」。维护者实测相机不检查文件名，只要是 `.bin` 文件且校验通过就能识别。这一节按维护者的验证结果直接改写：无需改名，卡上只保留一个 `.bin` 文件。不补实测条件。
- 发布资产说明增加程序文件。
- 命令行版没有平台分支，Linux 和 Windows 11 都实测过，macOS 没有实测，文档如实写。

## 十二、代码位置和命名（本文的判断，实现者可调整）

- 图形界面放 `src/z8aio_gui/`：`__main__.py`（Nuitka 入口）、`app.py`（tkinter 界面）、`controller.py`（不依赖 tkinter 的流程逻辑）、`resources.py`（内嵌资源定位）。这个包不进用户套件。
- 构建环境 `tools-src/gui-build/`，构建脚本 `scripts/build_gui_exe.ps1`，都在 Windows 侧使用。
- 界面图标和 GitHub 图标放 `assets/`，仓库里现在没有图标。
- 程序版本号独立编号，当前 v0.0.1（占位），不跟固件版本走。发布文件名 `z8-modfusion-gui-v0.0.1-win64.exe`。

## 十三、留给实现者

- 进度捕获的具体实现：线程、队列和界面轮询。
- 弹窗文案定稿。
- 构建脚本的细节：复制哪些源码到 Windows 临时目录、Nuitka 的参数、产物放回哪里。
- 测试：控制器用 pytest；界面在 Windows 上人工冒烟一次。
- 构建前要在 worktree 里初始化子模块（`refs/fenestra-z8`、`refs/z8-card-wav`）。补丁取自 `build/aio/Z_8_AIO_0406p1.patch`，这个目录不在版本库里；构建脚本要先确认补丁存在且哈希与清单一致，缺失时给出明确提示。

## 十四、已答复的问题

- 完成弹窗不加刷写风险提示。
- 用户指南按维护者的验证结果直接改写，不补实测条件。
- 发布页列出程序文件的 SHA-256。

## 十五、待确认

- 把六个 FENESTRA 卡文件（CC BY-NC-SA 4.0）打进 AGPL-3.0 的程序一起分发，是否在维护者已接受的范围里。`docs/release-assets.md` 把「补丁里 GPL 片段与 NC 片段同文件共存」的定性留作发布前的人工确认项，程序是新的组合形式。若不接受，改成卡文件随程序旁边的单独文件分发，或让程序请用户选择 zip。