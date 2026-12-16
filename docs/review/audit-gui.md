# 图形界面、配套工具、快门声剪辑工具与 FFmpeg 集成审计（F 组）

- 目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（main，origin/main）
- 基准提交：`0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`（tag `v1.0.0/05.00p1`）
- 审计时间：2026-12-15
- 审计组：F 组（Windows 图形界面程序、配套工具、快门声剪辑工具和 FFmpeg 集成：PySide6/Qt GUI 开发、Python 开发、软件测试角色）
- 工作区：`/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332`

## 审计范围

源码：`src/z8aio_gui/` 全部 11 个文件，`scripts/build_gui_data.py`、`scripts/build_gui_exe.ps1`、`scripts/build_ffmpeg_slim.py`，`assets/`，`tools-src/gui-build/pyproject.toml`。
上游参考：`refs/z8-card-wav`（相机端 WAV 解析代码），`refs/nikon-slot-manager`、`refs/lut-to-np3`（内嵌网页）。
被调用的用户侧代码只读接口契约：`src/z8aio/release.py` 的 `run_build`、`load_manifest`、`load_combinations`、`load_stock`，`src/z8aio/models.py`、`pcnnp.py`、`qdata.py` 的模型装载。

本组没有修改任何被跟踪文件。实验脚本在 `build/audit-exp-f/`，证据在 `docs/review/audit-evidence/`，文件名带 `.f`。本组不涉及固件地址，`registry.f.tsv` 只有表头。

实验环境：WSL2 Linux，Python 3.12.13（uv），PySide6-Essentials 6.12.1 的 offscreen 平台，主机完整版 ffmpeg 8.0.1，主审计组构建的 `build/ffmpeg-slim/win64/ffmpeg.exe`（9.0.2，SHA-256 `4759d609…a3beb`，经 WSL interop 运行）。数据目录用主审计组构建的 `build/gui-data`（43 个文件），本组又重建了一次并逐文件比对。原厂包用 `z8-qemu/.local/firmware/Z_8_0311.bin`。Windows 冻结 EXE 本组没有运行，见第 9 节。

## 0. 结论摘要

1. 本组没有发现 P0、P1、P2 问题。发现 5 个 P3 和 9 个 P4。
2. 模型选择从界面到固件的路径一致。21 个变体逐个经过 `ModelSelectorCard`、`normalize_selection`、`combination_key`、组合表和 `derive_models`，界面值都等于 `models.py` 的变体键，写入固件的字节等于所选变体的模型文件。3 次自定义组合的真实生成，输出 SHA-256 都等于组合表里的对应条目。
3. 快门声导出的 WAV 结构合法。host 模式 115 个成功导出、slim 模式 114 个成功导出，RIFF 大小、fmt 块、data 块、首末帧、峰值全部符合相机端 `mark2_import.c` 的要求，用逐行移植的相机解析代码模拟全部接受。
4. P3 问题有五个：生成中关窗后后台继续写 out 且没有单实例保护（AUDIT-F-01）；ffmpeg 清理阶段的 `process.stdout.close()` 在特定条件下永久阻塞（AUDIT-F-02）；ffmpeg 失败原因取错行并带内部信息（AUDIT-F-03）；清单的 `device_verified` 在界面上完全不显示（AUDIT-F-04）；模型说明卡片的指标没有来源说明（AUDIT-F-05，与 AUDIT-D-05 是同一件事，本组同意 P3）。
5. 关窗、重复点击、文件被删、路径异常、数据文件损坏、输出目录异常这些路径都做了实验，界面状态与提示基本正确，细节见第 1 节。

## 1. GUI 核心流程

### 1.1 应用初始化

入口是 `__main__.main()`（`__main__.py` 第 273 行起）。顺序是 `load_resources()`、`_make_application()`、`theme.load_embedded_fonts()`、`app.App()`、`application.exec()`。

`load_resources()`（`resources.py` 第 99 行）只检查必需文件是否存在，不核对哈希。冻结模式多要求一个 `ffmpeg.exe`。缺文件时抛 `ResourceError`，`main()` 弹「程序数据缺失」并返回 2。实验 f20 的 `main_missing_data`：删掉一个模型文件后，弹窗文字是「程序数据缺失：内嵌数据缺失：<路径>」，返回码 2。数据完好时 `main()` 正常进入事件循环。

启动阶段任何未捕获异常走 `_startup_failed()`（`__main__.py` 第 24 到 46 行），弹「程序无法启动」，内容是 `traceback.format_exception()` 的完整堆栈。实验 f20 的 `startup_failure` 证实了这一点，见 AUDIT-F-09。

`data_root()`（`resources.py` 第 38 行）的优先级是：源码模式下的环境变量 `Z8AIO_GUI_DATA`，然后 `src/z8aio_gui_data`，然后 `build/gui-data`。`"__compiled__" in globals()` 为真时忽略环境变量，只用 `__file__` 上两级的 `z8aio_gui_data`。实验里设置环境变量后 `data_root()` 会返回环境变量指定的目录。

### 1.2 固件导入在哪里验证

分两层，两层都在后台线程里。

第一层是 `controller.check_input`（`controller.py` 第 107 行）：文件存在且不是文件夹，大小等于 `manifest.stock.size`，然后算 SHA-256 与 `manifest.stock.sha256` 比较。大小不符时不算哈希。结果写进状态行，只有一致时「生成并校验」才可点。

第二层是 `run_build` 里的 `load_stock`（`release.py` 第 743 行）：重新检查存在、大小、SHA-256、官方输入轮廓（`refs/z8-card-wav/resources/input.json`）和容器结构，然后 `extract_stock_main` 再核对提取出的 MAIN 的大小和 SHA-256。所以「格式和版本」的判定就是整包 SHA-256 精确匹配官方 C 3.11 的那一个包。

实验 f20 的 `failures`：

| 情形 | 界面结果 | out 目录 | 进度 |
|---|---|---|---|
| 选中后原厂包被删除 | 红色卡片「生成失败（原厂固件文件不存在），请查看 out/verification.json」，无弹窗 | 只有 verification.json | 停在 2/8 |
| 选中后被同大小错误内容替换 | 「生成失败（原厂固件 SHA-256 不匹配），请查看 out/verification.json」 | 只有 verification.json | 停在 2/8 |
| 校验途中文件被删除 | 状态行「文件不存在」，生成按钮禁用 | 未创建 | 无 |
| 拖入文件夹 | 状态行「请选择文件，不是文件夹」 | 未创建 | 无 |

最终判定在第二层：即使第一层通过后文件被换掉，也不会生成错误固件。

### 1.3 生成、进度与后台任务

`App.generate()`（`app.py` 第 830 行）依次做：`_is_inside_out` 拦截（原厂包在 out 里时拒绝）、`inspect_out`、out 已存在时弹确认框（默认「否」）并 `delete_out`、`_enter_step_two`、`_start_worker(controller.generate)`。

进度条按步骤计数，`STEP_TOTAL` 是 8（`controller.STEP_LABELS`）。`run_build` 发 7 步，controller 在成功创建 FENESTRA 目录时记第 8 步。每步固定占 12.5%，与耗时无关。失败时进度条停在那一步，例如原厂包失败 25%、补丁失败 50%、模型失败 62.5%、组合表失败 12.5%。真实一次生成在本机约 4.0 秒，其中「读回校验」占 2.2 秒，这段时间进度条停在 87.5%。

后台任务用 `QThread` 子类 `_Worker`。`run()` 捕获 `Exception` 后用 `_Failed` 包装，经 `delivered` 信号回主线程；主线程在 `_on_worker_delivered` 里用 `sender()` 找到线程对象，`wait(5000)` 后 `deleteLater()`。没有取消生成的接口。

### 1.4 逐项回答任务书里的检查点

关闭窗口时后台任务是否继续并写文件：是。没有任务时立即关闭。校验或工具同步进行中时，窗口关闭，任务结束后进程退出。生成进行中时弹「正在生成，确定现在关闭窗口？」（默认「否」）。选「是」后窗口隐藏，线程不被中断，继续把升级包、verification.json 和 FENESTRA 目录写进 out，然后调用一次 `app.quit()`。实验 f20 的 `close_yes_during_generation`：关窗后 3.82 秒出现 `Z_8_AIO_0501p1.bin`，4.02 秒出现 FENESTRA 目录和 verification.json，报告结果 PASS，全程没有弹任何框，`quit()` 恰好调用 1 次。选「否」时窗口保留，完成后正常显示结果卡片和「生成完成」框。这个行为有测试固定（`tests/test_gui_app.py` 第 1841 行和第 1886 行），是有意设计，但确认框文字没有说明后台会继续写文件，见 AUDIT-F-01。

重复点击：`generate()` 开头检查 `_generating or _checking or _selected_path is None`。实验里连续调用 3 次只有 1 个线程。生成期间 `reselect()`、`select_firmware()`、拖放、`_start_check()` 全部被忽略；切到配套工具页允许，完成后自动切回固件页并显示结果。没有选中文件时调用 `generate()` 什么都不做。

进度到 100% 但底层失败：创建 FENESTRA 目录失败时出现。`controller.generate` 先记「创建 FENESTRA 目录」这一步再调用 `write_fenestra`（`controller.py` 第 448 到 452 行）。实验 f20 的 `progress_full_but_failed`：进度条 100%，步骤文字「创建 FENESTRA 目录」，红色卡片写「创建 FENESTRA 目录失败：目标已存在：<完整路径>」。此时升级包和报告已被 `_cleanup_partial_out` 删除，不会留下看似有效的产物。见 AUDIT-F-08。

异常退出后的残留文件：实验 f23 用 SIGKILL 在写盘途中杀掉进程。3.95 秒杀时留下 `.Z_8_AIO_0501p1.bin.<随机名>.tmp`（99,099,685 字节），4.05 秒杀时留下没有报告和 FENESTRA 目录的 `Z_8_AIO_0501p1.bin`，3.85 秒之前杀时不留文件。下一次生成时界面会报 out 里有几个文件并要求确认删除，所以残留会被清掉。见 AUDIT-F-14。

选择文件后被移动或删除：见 1.2，第二层拦住。

路径含特殊字符、中文、空格、超长：实验 f20 的 `paths`。原厂包放在 `中文 目录 (测试) & it's [ok]/  nested space  /Z_8 0311 - 原厂 & copy's.bin`，out 放在 `输出 out 目录/deep`，生成 PASS。「打开输出文件夹」得到的是正确编码的 file URL，剪贴板里的哈希正确。622 字符的路径也 PASS。这些是 Linux 结果，Windows 的长路径没有验证。

旧版本残留资源是否被误加载：数据目录由 `build_gui_data.py` 整目录重建（先 `shutil.rmtree`），`prepare_nuitka_stage` 再逐文件比对数据目录与仓库源文件，不一致就报错。onefile 模式数据在 exe 内部，按 Nuitka 的说明每次运行解到新的临时目录（本组未验证）；standalone 模式数据在 exe 旁的 `z8aio_gui_data`。out 和 CUSTOM_SOUND 是用户数据，跨版本保留；out 在下次生成时经确认后整个删除。配套工具缓存按哈希比对，不一致就重新同步（实验 f20 的 `resync_after_tamper`：篡改缓存文件后再点，缓存恢复为 507419 字节、哈希等于固定值）。

运行时对补丁和模型是否再校验：启动时不校验，生成时校验。实验 f20_bad：模型文件翻 1 个字节，启动正常，生成在第 5 步失败，卡片「生成失败（对焦优化模型校验或写入失败）」；补丁翻 1 个字节，第 4 步失败「生成失败（内嵌补丁 SHA-256 不匹配）」；组合表翻 1 个字节，第 1 步失败「生成失败（模型组合映射表校验失败）」。三种情况 out 里都只有 verification.json。

界面选择值与传给 run_build 的参数：见第 2 节。

输出目录的各种状态：out 已存在且有文件时弹确认，回答「否」什么都不动；out 是普通文件时报「是文件，不是文件夹」；out 是符号链接时报「是符号链接，不是普通文件夹」，链接目标不被删除；原厂包在 out 里时拒绝并说明会删除整个文件夹。

异常弹窗：后台抛出非 `ReleaseError` 异常时弹「生成过程中出错：{str(exc)}」，卡片同样文字，不含堆栈，但会带内部路径。实验里是「生成过程中出错：[Errno 2] No such file or directory: '/internal/path/x.bin'」。`run_build` 返回 2 时（清单在启动后被删）卡片显示「输出目录不可用或清单无法读取，请把程序放到可写位置后重试」，这时没有 verification.json，提示也没有让人去看报告，文字与实际一致。

主题切换：生成途中切到深色再切回浅色，不中断，结果卡片和状态行颜色跟着调色板变（实验 f20 的 `theme_and_selection`）。

帮助窗口：四页切换、分类筛选（NikonFirmwarePatch 10 项、FENESTRA 9 项）、关键词搜索、无匹配时的空提示、许可弹窗（多文档切换、查找、关闭时随帮助窗关闭）、深浅色切换都正常，实验 f23 的 `help_window`。帮助窗口里所有外链都是 https。

## 2. 模型选择界面

七类分两组显示：`MODEL_GROUPS` 先列对象分类模型（`qdata_ani`、`qdata_veh`），再列主体识别模型（`700`、`740`、`744`、`750`、`754`）。每个类别一个 `QComboBox`，选项按 `CATEGORIES[key].variants` 的顺序加入，显示文字取 `model-info.json` 的 `name`，没有就用 `models.py` 的 `label`，下拉项的数据是变体键。默认选中项是 `DEFAULT_SELECTION[key]`。

`selection()` 返回 `{类别: str(combo.currentData())}`，`App.generate()` 原样传给 `controller.generate(model_selection=...)`，再到 `run_build`、`normalize_selection`、`combination_key`、组合表查找和 `derive_models`。中间没有任何字符串转换或映射表。

测试 `test_model_selection.f.py`（64 项全部通过，日志 `model-selection-pytest.f.log`）验证了：

1. 对 21 个变体逐个设置后，`selection()` 里这一类的值等于 `models.py` 的变体键，`normalize_selection` 不改变它，`combination_key` 等于按 `models.py` 独立拼出的键，并且这个键在组合表里。
2. 用界面枚举出的 1920 个组合键与组合表的键集合完全相等。
3. 每个下拉项的文字等于 `model-info.json` 的 `name`，非原厂项的文字包含对应模型文件的主名（例如 `PCNNP744_V4`），「推荐」只出现在默认变体上。D 组已核对过名称、标签、默认值、文件名的一致，本组从界面一侧独立得到了相同结论。
4. 对 15 个非原厂变体，只选这一类这一个变体调用 `derive_models`，得到的唯一一条 Write 的内容等于数据目录里该变体模型文件的 body（PCNNP 去掉 64 字节 Z8M1 头，QData 是整文件）。所以不存在「显示一种、打包另一种」的路径。
5. 默认选择、`CATALOG` 的 `default_variant`、清单的 `combinations.default` 三者相同，默认组合的输出哈希等于清单 `output.sha256`。
6. `model-info.json` 与 `render_model_info_json()` 的输出逐字节相同。本组重建 `build/gui-data` 得到的 43 个文件与主审计组的逐字节相同（`gui-data-hashes.f.txt`）。

真实生成：实验 f22 在界面里选了三种自定义组合后生成。`744=v2,750=opt` 的输出 SHA-256 是 `2e4dd9af…8be9e`、Build ID `0x1B17C210`；全部原厂是 `e6418c5c…94de`、`0x97D1176C`（等于清单的 `base_build_id`）；`744=v3_cal,qdata=v1` 是 `2ff60c63…af9b`、`0xEF131A92`。三者都等于组合表对应条目，verification.json 里的组合键、Build ID、输出哈希一致，卡片上的模型行只列出改动的类别。默认组合的真实生成输出 `1abff5b6…ccb8e`，等于清单 `output.sha256`。

恢复默认：`reset_defaults()` 逐类找回默认项，不发中间信号，徽标隐藏。`set_variant` 遇到未知变体抛 `ValueError`。

`model-info.json` 的来源是 `model_catalog.CATALOG`，文字取自上游 `expeed7-models` 的 `README.zh-CN.md`（D 组已核对来源）。`load_model_info` 启动时只校验类别键集合、变体键集合和分组，不校验 `name`、`summary`、`metrics` 的文字。

帮助图标：问号按钮弹出 `ModelInfoPopover`，只有文字（名称、摘要、适用场景、三条指标）和分隔线，没有图片。卡片没有固定的来源说明，只有两个 QData CAL 变体的「适用场景」里写了「离线测量，尚未在相机上实测」。这是 AUDIT-D-05，本组的严重程度判断见 AUDIT-F-05。

真机验证状态：主窗口和帮助窗口都不再显示。详见 AUDIT-F-04。

## 3. 配套工具页

五个卡片：滤镜槽管理（HTML）、LUT 转 NP3（HTML）、后期 F LUT 包（ZIP）、色彩图鉴（在线链接）、快门声剪辑工具（内置窗口）。前三种和在线工具的实现是 `companion_tools.py`。

### 3.1 哈希校验

固定哈希写在 `CompanionToolSpec.expected_sha256`。核对的时机有三处：`build_gui_data.py` 构建数据目录时核对源文件（大小加 SHA-256）；`prepare_nuitka_stage` 再核对一次数据目录并要求与仓库源文件逐字节相同；`--verify-bundle` 在编译模式下 `strict_hashes=True` 时核对。正常运行时 `sync_tool_file` 只算源文件的哈希并要求缓存副本与它一致，不与固定哈希比较。实验 f20 的 `companion.sync_tampered_source_accepted`：把源文件换成 17 字节的内容，同步照常完成。onefile 模式下源文件在 exe 内部，替换它等于替换 exe，所以这一点主要影响源码模式和 standalone 模式（onefile 的行为本组未验证）。见 AUDIT-F-10。

### 3.2 缓存同步的路径处理

`sync_tool_file`（`companion_tools.py` 第 269 行）：

- `staged_name` 不能为空、不能是 `.` 或 `..`、不能含 `/` 或 `\`，`Path(name).name` 必须等于自身。实验里 `../outside/evil.html`、`..`、`..\evil.html`、空串都被拒绝。
- 缓存目录路径不能含 `..`；给了 `boundary_root` 时缓存目录必须在它之下（前缀相同但不是子目录的兄弟目录也被拒绝），并逐级检查符号链接和 NTFS 目录联接（`is_junction`）。实验里缓存链上的符号链接被拒绝。
- 目标缓存文件是符号链接、目录或非常规文件时拒绝覆盖；实验里符号链接目标没有被改动。
- 临时文件用 `O_EXCL` 创建，写完校验哈希再 `os.replace`，失败时删除临时文件。实验后没有 `.tmp` 残留。
- 只写 `cache/<staged_name>` 一个路径，不会碰别的文件。
- 缓存目录与数据目录隔离：缓存在 `%LOCALAPPDATA%\Z8ModFusion\tools`（Linux 下是 `~/.cache/Z8ModFusion/tools`），数据目录在程序内或程序旁。打开的是缓存里的副本（实验 f20 的 `companion.opened` 四个 URL）。

### 3.3 启动外部程序与失败处理

`QDesktopServices.openUrl`，参数是缓存文件的 file URL 或在线工具的 https URL。不经过 shell，不执行外部程序。返回假时弹「无法打开工具」并给出文件位置或网址。源文件缺失时抛 `CompanionToolError`，界面弹「准备<工具>失败：<原因>」。同步进行中按钮变忙碌并禁用，重复点击被忽略。

### 3.4 联网标注与离线核对

色彩图鉴的徽标是「在线」，其余三种是「离线」，快门声是「内置」。在线卡片的说明文字没有写「需要联网」，只有徽标。

离线核对分两步。静态扫描（`html-scan.f.json`、`html-scan2.f.json`、`html-context.f.txt`）：两份 HTML 各有 9 个 `<script>`，全部内联，没有 `src`；没有 `<link>`、`<img>`、CSS `url()`、`@import`、`fetch`、`XMLHttpRequest`、`WebSocket`、动态 `import`。`postMessage` 只用于从 Blob URL 创建的 Web Worker。LUT-to-NP3 里的 39 个 github.com、8 个 fujifilm-x.com、8 个 ricoh-imaging 链接是来源说明里的 `<a href>`，只有点击才跳转。动态核对（`edge-offline.f.json`）：用主机上的 Edge 无头模式打开两份文件，标题正确（「Nikon 滤镜槽管理器 · Nikon Slot Manager」「LUT → NP3 · Nikon Flexible Color 转换器」），脚本生成了页面内容，网络日志里没有任何由页面发起的请求，只有 Edge 自己的后台请求。

### 3.5 内容抽查

两份 HTML：与子模块里的文件哈希相同，能打开。

后期 F LUT 压缩包（SHA-256 `a88ecb13…92`，与固定值一致）：`unzip -t` 无错误，6 个文件，含 `LICENSE`（GPL-3.0 正文，哈希 `3972dc97…`）、`NOTICE.md`、`README.md`、`RWG_Log3G10_F_v1_65.cube`（7,415,148 字节，SHA-256 `2862a0c6…3da`，等于 README 里写的值）、身份 JSON 和核验 JSON。README 里的三个同目录相对链接都存在，四个 `../docs/...` 链接在压缩包里不存在（AUDIT-F-13）。

许可文本：Nikon Slot Manager 有 MIT 许可并随程序分发；LUT-to-NP3 上游没有 LICENSE 文件，帮助页对该组件显示「上游无 LICENSE」徽标（`_component_card`），没有内嵌许可原文。

## 4. 快门声剪辑工具

### 4a. 相机端接受的 WAV 规格

来源是 `refs/z8-card-wav/z8cardwav/firmware/mark2_import.c` 的 `parse()`、`mark2_import.h` 的常量、`profile.c` 的 `path_ok()` 和 `picker.c` 的 `collect()`。README 的表格与代码一致，下面以代码为准。

| 项目 | 相机端要求 | 代码位置 |
|---|---|---|
| 容器 | `RIFF`，偏移 8 处 `WAVE`，RIFF 大小加 8 必须等于文件字节数（尾部多一个字节也拒绝） | `parse()` |
| 文件大小 | 12 字节到 524,288 字节 | `M2_FILE_MAX` |
| chunk 数 | 最多 512 | `M2_SCAN_MAX` |
| fmt 块 | 只能出现一次，大小 16 或 18；格式标签 1、2 声道、48000 Hz、字节率 192000、块对齐 4、16 位；18 字节时 cbSize 必须为 0 | `parse()` |
| data 块 | 只能出现一次；大小大于 0、是 4 的倍数、不超过 288,000 字节 | `parse()`、`M2_PCM_MAX` |
| 播放长度 | 补静音到 192 字节的整数倍，结果不超过 288,000 | `parse()` |
| 时长 | 大于 0，最长 1.5 秒（288,000 字节 = 72,000 帧） | 同上 |
| 文件名 | 可打印 ASCII，不含 `/ \ : * ? " < > |`，以 `.wav` 结尾（不分大小写），含扩展名最多 111 字符 | `profile.c` 的 `path_ok()`、`picker.c` 的 `name[112]` |
| 数量 | 目录里最多 20 个文件 | `picker.c` 的 `FILE_LIMIT` |
| 存放位置 | 卡根目录的 `CUSTOM_SOUND` 文件夹 | `picker.c` |

相机不做格式转换，也不检查音量。

### 4b. 导出代码逐项核对

导出路径是 `render_clip()`（`shutter_audio.py` 第 936 行起）和 `to_wav_bytes()`（第 131 行起），用标准库 `wave` 写文件，`export_clip()`（第 1020 行起）原子落盘。

| 相机端要求 | 导出代码怎么做 | 实测（f10b，独立解析 RIFF 结构） |
|---|---|---|
| RIFF 大小加 8 等于文件大小 | `wave` 模块写 36 加数据长度 | 115 个文件全部相等，尾部字节 0 |
| fmt 块 16 字节，六个字段固定 | `setnchannels(2)`、`setsampwidth(2)`、`setframerate(48000)` | 全部是标签 1、2、48000、192000、4、16 |
| data 块是 4 的倍数、不超过 288,000 | `MAX_FRAMES = 72000`，选区超过 1.5 秒报错，`to_wav_bytes` 再检查 | 1.5 秒正好 72000 帧、288,000 字节 |
| 文件不超过 524,288，chunk 不超过 512 | 1.5 秒时文件 288,044 字节，2 个 chunk | 全部满足 |
| 播放长度不超过 288,000 | data 最大 288,000，补齐后仍是 288,000 | 相机端模拟全部 `M2_OK` |
| 首末帧为 0 | 淡入淡出增益首项为 0 | 全部首帧和末帧都是 0 |
| 峰值 | `TARGET_PEAK_DB = -0.3` | 最大采样 31655，约 -0.30 dBFS |
| 文件名 | `validate_output_filename`（第 158 行） | 见 4e 与 `render-math.f.json` |

填充字节：data 大小总是 4 的倍数，所以没有填充字节；导出文件里没有 fmt 18、LIST、fact 之类的额外块。

用逐行移植的 `parse()` 模拟相机端：host 模式 115 个、slim 模式 114 个成功导出的文件全部返回 `M2_OK`。

### 4c. 边界输入实验

方法：`10b_audio_boundary.f.py` 对 147 个输入逐个调用未改动的 `decode_audio`（`peak_points=1600`，与界面一致）、`render_clip`（0 到 min(1.5 秒, 时长)）、`export_clip`。导出文件由独立脚本解析，不看函数返回值。host 列用系统 ffmpeg 8.0.1，slim 列用内嵌的 `ffmpeg.exe` 9.0.2（经 interop，输入路径换成 Windows 路径）。另有一组 28 个输入放在真实的 `C:\` 路径下（目录名含中文、空格、括号，文件名含 `-` 开头、`'`、`&`、`^`、`%`），用内嵌 ffmpeg 的原始命令行解码，全部与上表一致（`shutter-boundary-slim-drive.f.jsonl`）。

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

报错文字原文（host 模式；地址已去掉）：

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


出问题的项目按类别归纳：

- 空文件、损坏和非法 WAV、非音频文件、没有音轨的视频、乱码压缩文件：全部报错，不产出文件，不残留临时文件。报错文字见 AUDIT-F-03 和 AUDIT-F-06。
- 多声道：3 到 8 声道由 ffmpeg 下混后成功；32 和 64 声道失败，原因是重混声道布局信息不足。
- 采样率 1 Hz 到 1 MHz 都成功，输出 72000 帧以内。
- 极短音频：0 帧报错；1 帧和 2 帧导出成功但内容全零；3 帧以上正常。
- 全静音和默认选区落在静音段：导出成功，内容全零，没有提示（AUDIT-F-07）。
- 超过 30 分钟的音轨：3.7 秒后报错「音轨超过 30 分钟，无法整段载入」，不残留。
- 接近满幅、超过满幅的 float、含 NaN 和 Inf 的 float：归一化后最大 31655，没有削波。
- 各种编码：AAC、MP3、MP2、FLAC、Opus、Vorbis、WMA（wmav1、wmav2）、AC-3、E-AC-3、MLP、TrueHD、WavPack、ALAC、µ-law、A-law（内容不合法的 A-law 和 µ-law 样本也不报错，照常解码）、IMA 和 MS ADPCM、PCM 8/16/24/32 位、float 32/64 位、AIFF 16/24/float 都成功。
- 非法文件名、同名覆盖、取消、ffmpeg 失败见 4e 和 4d。

### 4d. FFmpeg 集成

命令行（`shutter_audio.py` 第 609 行起）：`ffmpeg -v error -nostdin -i <路径> -vn -sn -dn -f f32le -acodec pcm_f32le -ac 2 -ar 48000 -`，参数以列表传给 `Popen`，不经 shell。

输入路径：作为 `-i` 后面的独立参数传入。ffmpeg 把 `-i` 后的一项当作文件名，即使它以减号开头。实验 `names/-dash leading.mp3` 在 host 和 slim 下都成功；`C:\...\-dash leading.mp3` 经内嵌 ffmpeg 也成功。含空格、中文、`'`、`&`、`^`、`%`、括号、分号的路径都成功。

退出状态与 stderr：stderr 写入 `tempfile.TemporaryFile()`。退出码非零时取 stderr 最后一行当原因，没有 stderr 时写「退出码 N」。部分输出后进程被杀（退出码 -9）时丢弃全部数据。输出的字节数不是 8 的倍数、或一帧都没有时报错。实验 f11（`ffmpeg-cancel-fail-*.f.json`）：退出 1 取最后一行；退出 0 无输出、7 字节、1002 字节都报「ffmpeg 没有返回有效的双声道音频数据」；1000 字节被当作 125 帧接受；5 MB 的 stderr 也能处理。

超时：`DECODE_TIMEOUT_SECONDS = 120`（第 51 行）。真实跑了 120 秒（`ffmpeg-timeout-*.f.json`）：输出一部分后挂起、完全不输出两种情况，host 和 slim 都在 120.0 秒返回「调用 ffmpeg 解码超时」，进程消失。

取消：循环每 0.1 秒检查一次。实验：视频解码 1 秒后取消，1.007 秒返回「操作已取消」；开始前取消不启动进程；WAV 解析中途取消 1.002 秒返回。`tasklist.exe` 确认内嵌 `ffmpeg.exe` 在取消后 0.6 秒内消失。界面层（f12）：取消后加载页立即收起、选择按钮恢复、线程对象 1.5 秒内回收，加载中关闭窗口用时 0.058 秒。

临时文件：解码不用临时输出文件；导出失败（目标是目录、目录只读）时不留 `.tmp`；预览文件 `z8modfusion_shutter_*.wav` 在停止、播完、关窗后都删除。

清理阶段的缺陷见 AUDIT-F-02。

播放后端：Windows 用 `winsound.PlaySound`（`SND_FILENAME | SND_ASYNC | SND_NODEFAULT`），其它系统找 `paplay` 或 `aplay`，不依赖 QtMultimedia。本组没有在 Windows 上验证播放。

精简 ffmpeg：`ffmpeg-slim-*.f.txt` 是实际的封装器、解码器、滤镜、协议列表。GUI 代码没有用到 ffprobe（12 个文件 grep 为 0）。文件对话框列出的扩展名里，`.ape`、`.tak` 没有编码器可造样本，`.m4v` 的裸流格式没有封装器，其余都实际解码成功。配置里没有的：AMR（老式 3GP）、MACE（老式 MOV）、Speex、WMA Voice、VOB 里的 DVD LPCM。这类文件会得到一条 ffmpeg 报错。

两个 ffmpeg 版本的差别：MP4 里的 AAC，9.0.2 按容器时长裁掉编码器在末尾补的静音，8.0.1 保留到整帧。冻结程序用 9.0.2，时长与容器一致。

源码模式的一个注意点：`shutil.which("ffmpeg")` 在 Windows 上可能解析到 `.bat` 或 `.cmd` 包装脚本，`Popen` 运行这类文件要经过 cmd.exe。冻结程序只用内嵌的 `ffmpeg.exe`，不受影响。本组没有在 Windows 上验证。

### 4e. 波形、淡入淡出、归一化的数学

归一化（`render_clip` 第 974 到 1009 行）：淡入淡出之后取两声道的最大绝对值 `peak`；`peak` 大于 1e-7 时增益是 `10^(-0.3/20) / peak`，否则增益是 1；乘增益后钳到 ±1，再乘 32767 取整并钳到 int16。实验 f13：输入峰值从 2e-7 到 1000 都得到最大采样 31655（-0.30 dBFS），没有超过满幅，没有削波；输入峰值 9e-8 和更小时输出全零。非对称信号按最大绝对值算。

淡入淡出（`_apply_fade` 第 917 行起）：升余弦，长度 `min(96, 帧数 // 2)`，至少 1 帧。首帧增益 0，所以首末帧严格为 0。选区不到 4 毫秒时淡入淡出自动缩到选区的一半，中间不重叠。实验：1 帧和 2 帧的选区整段变零；3 帧到 72000 帧首末帧为 0，中间部分的值与「未做淡入淡出的期望值」逐样本相等（最大差 0）。

重采样：WAV 走 Python 路径，降采样用区间平均，升采样用线性插值；其它格式交给 ffmpeg。实验：1 Hz 到 1 MHz、选区正好 1.5 秒时输出帧数等于 `round(输入帧数 × 48000 / 采样率)`，上限 72000。选区落在文件末尾、起点不在采样点上时输出帧数正确（1.5 秒为 72000，1.3 秒为 62400）。

错误条件：起点小于 0、终点不大于起点、终点超过时长、超过 1.5 秒、NaN、Inf、非数字都有对应的中文报错。容忍 1e-6 秒的舍入误差。

波形显示：`compute_peaks` 按段取最小值和最大值；长文件用 4096 帧一组的流式峰值再聚合；纵轴按整段最大绝对值缩放，全静音时画一条中线。起点和终点输入框显示 3 位小数，波形选区保留完整精度，两者最多差 0.5 毫秒，导出用的是波形选区的值。

文件名：`validate_output_filename` 的结果在 `render-math.f.json` 的 `filenames` 一节。设计内的拒绝都生效：中文名、`\/:*?"<>|`、超过 111 字符、保留名（CON、PRN、AUX、NUL、COM1 到 COM9、LPT1 到 LPT9，含 `NUL.txt.wav`）、扩展名前以空格或句点结尾、只有扩展名。大写扩展名会规范成小写。`COM0.wav`、`COM10.wav`、`CONOUT$.wav`、`CONIN$.wav` 被接受，本机用 cmd.exe 确认这四个名字在 Windows 上是普通文件。

同名覆盖：`os.replace` 直接覆盖，没有确认，成功提示与首次相同（提示文字里写了「修改同名 WAV 后，需要在相机里重新选择一次」）。中文源文件名的默认导出名会丢掉全部中文：`快门.mp3` 和 `日本語 テスト.wav` 都变成 `shutter_sound.wav`，`我的录音 1.mp3` 变成 `1.wav`。见 AUDIT-F-11。

## 5. 打包与运行时完整性

白名单：`prepare_nuitka_stage` 列出的 43 个文件是清单 1、补丁 1、组合表 1、模型说明 1、模型 15、配套工具 3、字体 3、许可 16、图标 2。本组在 WSL 里运行 `--prepare-stage` 成功，暂存目录里 `z8aio_gui_data` 下正好 43 个文件，另有 8 个用户侧模块、12 个 GUI 模块、11 个 z8-card-wav 文件和 `app.ico`（`gui-prepare-stage.f.files.txt`），元数据 JSON 与 `__init__.py` 的常量一致。冻结程序的数据目录里还有 `ffmpeg.exe`，它由 Nuitka 参数单独加入并在脚本里单独核对。

Nuitka 参数（`build_gui_exe.ps1` 第 103 行起的参数表）：`--include-package=z8aio`、`z8aio_gui`、`z8cardwav`，`--nofollow-import-to=numpy`。用户侧模块只在开发侧函数里延迟导入 numpy（`release.py` 第 1620、1650、1710 行），所以冻结程序生成固件不需要 numpy。`z8cardwav.envelope` 用 `Path(__file__).resolve().parents[1] / 'resources'` 找 `input.json`，脚本把它放到 `resources/input.json`。按 Nuitka 的路径规则两者对应，这一点是推断，没有在冻结程序上验证。脚本在 Nuitka 之后逐文件比对暂存目录与 `z8aio_gui.dist\z8aio_gui_data` 的哈希，再比对内嵌 ffmpeg 的哈希和 8 MB 上限。

数据目录定位：见 1.1。环境变量只在源码模式有效，冻结程序忽略它。

运行时再校验：补丁、模型、组合表在生成时按清单和编译进程序的哈希校验（1.4）。清单本身、配套工具文件、字体、许可文本、图标在启动和运行时都不核对哈希。实验 f20_bad：字体被截断时程序照常启动，改用系统字体；`help.svg` 损坏时按钮显示「?」；许可文本为空时帮助窗口照常打开；配套工具 HTML 被截断时启动正常。

旧版本残留：见 1.4。

字体：`load_embedded_fonts` 用 `QFontDatabase.addApplicationFont` 注册三个文件，同一路径只注册一次，失败时静默跳过。样式表的正文字体取 `body_family()`，等宽字体固定为 `Cascadia Mono`。

Windows EXE 构建在 WSL 里能执行的部分，本组已执行：`build_ffmpeg_slim.py`（主审计组已做）、`build_gui_data.py` 的构建和 `--prepare-stage`。

不能执行的部分和需要的条件：

| 步骤 | 需要的条件 |
|---|---|
| `uv sync --locked --project tools-src/gui-build`，确认 PySide6 可导入 | Windows 上的 uv，能访问包仓库 |
| 找 MSVC（vswhere，VC Tools x86/x64） | 装了 C++ 工具链的 Visual Studio |
| `wsl.exe -e python3 scripts/build_ffmpeg_slim.py` | WSL 里有 python3、make、gcc，以及手工放在 `tools/mingw-w64` 的 LLVM-MinGW 20261202（该目录不入库） |
| Nuitka 编译、onefile 引导程序编译 | 同上的 MSVC，`cl.exe` |
| 打包后逐文件哈希比对 | 无额外条件 |
| 运行 EXE 做界面检查或 `--verify-bundle` | Windows 桌面环境 |

构建环境用的 Python 版本没有固定：`requires-python = ">=3.12"`，已有的构建日志显示实际用的是 CPython 3.13.9，本组实验用的是 3.12.13。

线索：`/tmp/opencode/build_gui_exe_final.log` 和 `z8_verify_exe_final.log`（2026-12-15 23:57）记录了一次从主检出发起的构建和一次冻结程序的 `--verify-bundle`，各项 PASS。这不是本组的实验，本组没有把它当作验证结果。

## 6. 资源和许可证文件

实验 f40（`assets-licenses.f.json`）：

- `LICENSE_SOURCES` 的 16 个源文件都存在，都是合法 UTF-8，`build/gui-data/licenses` 里的副本逐字节相同，暂存名没有重复，目录里没有多余文件。
- `assets/` 下 11 个文件都被代码引用，没有引用了却不存在的文件。`README.md` 里提到的字体文件按设计放在不入库的 `build/inputs/fonts/`。
- 三个字体的 SHA-256 等于 `build_gui_data.py` 的 `FONT_EXPECTED`。两个 SVG 图标的数据目录副本与 `assets/` 相同。
- 帮助窗口 13 个组件用到的 16 个许可文件键都存在，没有未被使用的许可文件。
- `app.ico` 含 5 个尺寸。
- 数据目录正好 43 个文件，与白名单相同。

许可证义务的实质审查由 I 组负责，本组只核对了存在性和哈希。

## 7. 错误提示和用户可见文案的功能正确性

- 运行期的错误弹窗不显示堆栈。`_Failed` 的文字是 `str(exc)`，可能带内部路径（1.4）。
- 启动失败的弹窗显示完整 traceback（AUDIT-F-09）。
- 成功提示与实际输出一致：卡片写文件名、字节数（99,099,685）、模型行、实际哈希和期望哈希，都与 out 里的文件和 verification.json 相同。「打开输出文件夹」打开的是 out 目录本身。
- 失败提示里的「请查看 out/verification.json」在返回码为 1 时准确；返回码为 2 时没有报告，提示也没有指向报告。
- 快门声窗口的导出提示与文件一致；导出目录无法创建时提示两次（打开窗口时一次，导出时一次），文字相同。
- ffmpeg 的错误文字见 AUDIT-F-03。

文案措辞归 H 组。

## 8. 问题条目

### AUDIT-F-01

- 严重程度：P3
- 所属模块：主窗口关闭流程、输出目录
- 受影响文件：src/z8aio_gui/app.py、src/z8aio_gui/controller.py
- 受影响提交：b3666dc（2026-12-11，关窗后等任务结束再退出）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：生成进行中关闭窗口并确认后，后台线程继续把升级包、verification.json 和 FENESTRA 目录写进 out，确认框文字「正在生成，确定现在关闭窗口？」没有说明这一点。程序没有单实例保护，两个实例共用同一个 out 时会互相破坏输出。
- 独立核验过程：f20 的 `close_yes_during_generation` 用真实数据目录和原厂包复现关窗后写文件。f21 启动两个独立进程，A 用默认组合先生成，偏移 1.5 到 3.8 秒后 B 像界面那样先删 out 再用 744=v2 生成。
- 实际代码或机器指令证据：app.py 第 1340 到 1393 行，确认后 `_closing = True`、`setQuitOnLastWindowClosed(False)`、`event.accept()`，线程没有中断；第 938 行 `_on_generated` 在 `_closing` 时直接返回。`two-instance-race.f.json`：偏移 1.5 秒时 A 报 PASS，B 报「创建 FENESTRA 目录失败：目标已存在」，B 的失败清理把 A 写好的升级包和报告删掉，out 里没有 .bin；偏移 2.5 到 3.8 秒时 A 报 PASS，B 报「输出文件已存在且内容不匹配」，out 里留下 A 的默认组合升级包和 B 的失败报告。
- 根本原因：关闭流程选择「等任务写完再退出」，但没有把这一点告诉用户；输出目录是程序旁固定的 `out`，没有锁，也没有检查另一个实例是否在写。
- 触发条件：生成中关窗并确认，然后在几秒内再开一个实例并生成。
- 实际影响：可见实例显示失败，需要重试。偏移 2.5 秒以后，out 里有一个与用户所选组合不同的升级包（默认组合）和一份失败报告，用户如果不看提示直接拷卡，刷进去的是默认组合而不是所选组合。两个组合都是合法固件。
- 是否可能影响刷机或设备安全：可能刷入与所选不同的模型组合，不会变砖。
- 目前测试是否能够发现：`test_confirmed_close_during_generation_quits_once_the_worker_ends` 固定了「继续写」的行为；没有测试覆盖两个实例。
- 修复建议：确认框写明「关闭后生成会在后台继续完成并写入 out」；或者关窗时中断生成并清理半成品。加一个 `QLockFile` 或互斥量做单实例保护，或者把 out 按实例隔离。
- 修复后需要增加的测试：两个进程同时向同一个 out 生成时，后启动的实例必须拒绝或等待；关窗后 out 的最终状态与提示一致。
- 验证状态：已验证（Linux，源码模式）
- 结论置信度：高

### AUDIT-F-02

- 严重程度：P3
- 所属模块：快门声工具的 ffmpeg 调用
- 受影响文件：src/z8aio_gui/shutter_audio.py
- 受影响提交：8b46831（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：`_decode_with_ffmpeg` 的 `finally` 里先 `process.kill()`、`process.wait(timeout=2)`，再 `process.stdout.close()`，最后才 `reader.join(timeout=1.0)`。读取线程正阻塞在 `stream.read()` 里并持有缓冲区对象的锁时，`close()` 会一直等这把锁。只要 ffmpeg 被杀后还有别的进程握着管道写端（包装脚本派生的子进程、无法被杀死的 ffmpeg），`close()` 永远不返回。
- 独立核验过程：f11b 把 `DECODE_TIMEOUT_SECONDS` 在实验进程内改成 3 秒，用两种包装脚本调用未改动的 `decode_audio`，15 秒后导出全部线程的 Python 栈。
- 实际代码或机器指令证据：`ffmpeg-cleanup-deadlock.f.log`。有子进程的那一组：15 秒后调用没有返回，解码线程停在 `shutter_audio.py` 第 765 行 `process.stdout.close()`，读取线程停在第 572 行 `stream.read()`。对照组（单个进程，用 exec 启动）3.01 秒返回「调用 ffmpeg 解码超时」。
- 根本原因：清理顺序错了，关闭缓冲对象发生在读取线程退出之前。
- 触发条件：超时或取消时，被杀的 ffmpeg 进程之外还有进程持有它的标准输出。冻结程序的内嵌 `ffmpeg.exe` 是单个进程，正常情况下不触发；源码模式下 PATH 里的 `ffmpeg` 如果是会派生子进程的包装脚本或 shim（例如 Chocolatey、Scoop 的 shim）且子进程挂住，就会触发；ffmpeg 卡在不可中断的 I/O 里时也会触发。
- 实际影响：解码线程永久挂起。界面上取消和关闭窗口都只能等 5 秒，线程对象留在 `_ACTIVE_LOAD_WORKERS` 里，主窗口关闭后 `_quit_when_ready` 永远等不到，进程不退出。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。现有测试的假 ffmpeg 都是单个进程。
- 修复建议：先 `reader.join(timeout)`，读取线程退出后再关闭 `process.stdout`；或者直接关闭底层的文件描述符，不经过带锁的缓冲对象；或者给 ffmpeg 的子进程用进程组一起结束。
- 修复后需要增加的测试：用一个派生子进程并挂住的假 ffmpeg，断言 `decode_audio` 在超时后返回 `AudioError`。
- 验证状态：已验证（Linux，源码模式）；Windows 冻结程序上不触发的判断来自代码阅读，未验证。
- 结论置信度：高（缺陷存在），中（实际触发概率）

### AUDIT-F-03

- 严重程度：P3
- 所属模块：快门声工具的错误提示
- 受影响文件：src/z8aio_gui/shutter_audio.py
- 受影响提交：376f12d（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：ffmpeg 失败时取 stderr 最后一行当原因。ffmpeg 的输出里最后一行常常是概括性的「Error opening output files: Invalid argument」或「Nothing was written into output file」，真正的原因在前面几行；有的行还带 `[aist#0:0/mp3] [dec:mp3float @ 0x…]` 这样的内部前缀和内存地址。
- 独立核验过程：f10b 记录每个输入的报错文字；`ffmpeg-stderr-full.f.log` 用同样的命令行直接运行 ffmpeg，保存完整 stderr。
- 实际代码或机器指令证据：shutter_audio.py 第 732 行 `reason = detail[-1]`。没有音轨的视频：用户看到「无法解码音频：Error opening output files: Invalid argument」，完整 stderr 的第一行是「Output file does not contain any stream」。32 声道 WAV：用户看到「Nothing was written into output file…」，第一行是「Rematrix is needed between 32 channels and stereo but there is not enough information to do it」。内容是乱码的 MP3-in-WAV：用户看到带 `0x5e28ff3c9ec0` 地址的「Terminating thread with return code -1145393733」。
- 根本原因：用「最后一行」代替「原因」。
- 触发条件：任何 ffmpeg 解码失败。
- 实际影响：用户看到的是内部日志片段，不知道原因是没有音轨、声道太多还是文件损坏。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。测试只断言消息里含有假 ffmpeg 写的那一行。
- 修复建议：界面按情况给固定文字（没有音轨、不支持的编码、文件损坏），ffmpeg 的 stderr 只在「查看详情」里完整显示。
- 修复后需要增加的测试：没有音轨的视频要得到「没有音轨」的提示；消息里不含 `0x` 地址。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-04

- 严重程度：P3
- 所属模块：主窗口、帮助窗口
- 受影响文件：src/z8aio_gui/app.py、src/z8aio_gui/help_window.py、src/z8aio_gui/resources.py、tests/test_gui_app.py
- 受影响提交：bcdb9a4487（2026-12-14，移除真机验证状态行）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98（清单 `device_verified` 为 false）
- 涉及固件地址：无
- 问题描述：清单的 `device_verified` 在正常界面上任何地方都不显示。提交 bcdb9a4487 删掉了主窗口标题区和帮助窗口左栏的两行文字，`resources.device_verified_status()` 现在没有界面调用方，只剩单元测试。唯一的输出点是 `--verify-bundle` 的自检报告（`__main__.py` 第 263 行），普通用户不会运行它。刷机页只有通用的「第三方修改固件，刷写存在风险」，没有说明本版没有做过真机验证；完成提示写「生成完成，全部校验通过」，容易被理解成固件经过验证。
- 独立核验过程：`git show bcdb9a4487` 看删除的代码；grep `device_verified` 的全部引用；f23 检查帮助窗口全部 QLabel 的文字。
- 实际代码或机器指令证据：删除的两处分别调用 `device_verified_status(self._resources.manifest.device_verified)`；`tests/test_gui_app.py` 第 599 行的测试名是 `test_device_verified_status_label_removed_from_main_window_and_help_rail`，断言界面不含「真机验证状态」。f23：`device_verified_label_anywhere_in_help = false`。帮助页只有 8 条功能说明里各有一句「本整合版本待真机确认」。
- 根本原因：有意移除，没有在别处补上。
- 触发条件：用户只看界面。
- 实际影响：只用图形界面的用户不知道这个版本没有真机验证结论。
- 是否可能影响刷机或设备安全：不直接。
- 目前测试是否能够发现：测试固定的是「不显示」。
- 修复建议：在刷机步骤页的提示框里加一句由清单 `device_verified` 决定的说明；完成提示改成「全部哈希校验通过」，避免与真机验证混淆。
- 修复后需要增加的测试：`device_verified` 为 true 和 false 时刷机页的文字不同，且只由清单决定。
- 验证状态：已验证
- 结论置信度：高。严重程度请主审计组结合文档组的结论复核。

### AUDIT-F-05

- 严重程度：P3
- 所属模块：模型说明卡片
- 受影响文件：src/z8aio_gui/model_catalog.py、src/z8aio_gui/widgets.py
- 受影响提交：01fe569、6b58867
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：与 AUDIT-D-05 相同。问号卡片显示的指标没有写明来自上游离线测量，也没有写明本版没有真机验证，只有两个 QData CAL 变体写了。
- 独立核验过程：读 `widgets.py` 第 454 到 540 行和 `model_catalog.py`；grep「离线测量」只有第 295 行和第 346 行。
- 实际代码或机器指令证据：`widgets.py` 第 523 行只把 `metrics` 逐条加上「• 」拼成文字，没有固定的来源说明。`model_catalog.py` 里有「推理延迟增加 0.0 ms」「零额外推理延迟」这类没有在本版真机上确认的说法。
- 根本原因：指标文字照搬上游，来源说明只写在用户指南里。
- 触发条件：用户打开问号卡片。
- 实际影响：用户可能把离线指标当成本版在相机上的表现，据此选模型。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：卡片标题下加一行固定文字，例如「以下数字来自上游离线测量，本版未做真机验证」。
- 修复后需要增加的测试：断言弹出卡片包含来源说明。
- 验证状态：已验证
- 结论置信度：高。本组同意 D 组的 P3。

### AUDIT-F-06

- 严重程度：P4
- 所属模块：快门声工具的 WAV 读取
- 受影响文件：src/z8aio_gui/shutter_audio.py
- 受影响提交：376f12d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：Python 的 WAV 解析器对「RIFF 块之后还有字节」「data 大小字段写 0 或 0xFFFFFFFF」的文件一律报「WAV 文件不完整」，不回落到 ffmpeg。前者是文件尾部多了内容，说它「不完整」不准确；后者是一些流式录音和下载工具留下的形态，ffmpeg 能正常读。
- 独立核验过程：f10b 的 `w_trailing_junk.wav`、`w_datasize_zero.wav`、`w_datasize_ffffffff.wav`。
- 实际代码或机器指令证据：shutter_audio.py 第 426 行，条件是 `payload_start + chunk_size > file_size`。三个文件在 host 和 slim 下都是「WAV 文件不完整」。
- 根本原因：解析器按严格 RIFF 规则拒绝，没有为可恢复的情况设计回落。
- 触发条件：用户拖入这类 WAV。
- 实际影响：文件打不开，提示文字误导。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：遇到这两种情况时交给 ffmpeg；或者把文字改成「WAV 文件头部声明的大小与文件不符」。
- 修复后需要增加的测试：带尾部字节的 WAV 能加载；data 大小为 0 的 WAV 能加载。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-07

- 严重程度：P4
- 所属模块：快门声工具的导出
- 受影响文件：src/z8aio_gui/shutter_audio.py、src/z8aio_gui/shutter_sound.py
- 受影响提交：376f12d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：选区全静音，或者输入只有 1 到 2 帧时，导出的 WAV 内容全零，界面照样显示「导出完成」。1 帧的输入导出只有 4 字节 PCM 的文件，时间框显示 0.000 到 0.000 秒，「总时长 0.000 秒」。
- 独立核验过程：f12 的 `exports.silence`、`silent_default_selection`、`one_frame_input`；f10b 的 `w_1frames`、`w_2frames`。
- 实际代码或机器指令证据：`render-math.f.json`：1 帧和 2 帧时 `fade_frames = 1`，增益只有一项 0，整段变零；`peak ≤ 1e-7` 时增益为 1。f12：三种情况的提示都是「导出完成」，文件全部 `all_zero: true`。
- 根本原因：没有对输出做「是否有声音」的检查。
- 触发条件：静音选区或极短输入。
- 实际影响：用户把一个没有声音的文件拷到卡上。相机端解析接受这种文件，实际播放行为本组无法验证。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：导出的最大采样为 0 时提示「选区没有声音，仍然导出？」；选区不到一定长度时提示。
- 修复后需要增加的测试：全零输出触发提示。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-08

- 严重程度：P4
- 所属模块：生成流程的进度与失败提示
- 受影响文件：src/z8aio_gui/controller.py
- 受影响提交：5bc4ec3（2026-12-12）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：创建 FENESTRA 目录失败时，进度条是 100%，步骤文字是「创建 FENESTRA 目录」，卡片是红色失败文字，里面带 out 目录的完整路径。三种状态互相矛盾。
- 独立核验过程：f20 的 `progress_full_but_failed`，一次是真实失败（构建途中在 out 里放一个名为 FENESTRA 的文件），一次是替换 `write_fenestra` 让它抛 `OSError`。
- 实际代码或机器指令证据：controller.py 第 448 行先 `_record_step("fenestra")` 再调用 `write_fenestra`。两次实验进度都是 1.0，卡片文字分别是「创建 FENESTRA 目录失败：目标已存在：<路径>」和「创建 FENESTRA 目录失败：[Errno 13] Permission denied」。升级包和报告都被清理，out 目录在后一种情况被删除。
- 根本原因：步骤在动作之前计数。
- 触发条件：out 不可写，或者 out 里被别的进程放入了同名文件。
- 实际影响：界面看起来像已完成又像失败，需要读卡片文字才知道结果。
- 是否可能影响刷机或设备安全：否。失败时不留下升级包。
- 目前测试是否能够发现：不能。
- 修复建议：目录创建成功后再记这一步；失败文字去掉路径，或者只保留「目标已存在」。
- 修复后需要增加的测试：`write_fenestra` 失败时进度小于 1。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-09

- 严重程度：P4
- 所属模块：启动失败处理、资源加载
- 受影响文件：src/z8aio_gui/__main__.py、src/z8aio_gui/resources.py
- 受影响提交：8e63d89（2026-12-11）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：启动阶段的异常弹窗直接显示完整的 Python traceback。`model-info.json` 内容损坏时 `load_resources` 不检查，`App()` 构造时抛 `JSONDecodeError`，程序无法启动，用户看到的是堆栈。
- 独立核验过程：f20 的 `startup_failure` 和 `bad_data_dir.model_info_garbage`。
- 实际代码或机器指令证据：`__main__.py` 第 26 行 `text = "启动失败:\n" + "".join(traceback.format_exception(exc))`。实验弹窗文字以「启动失败:」开头，后面是 `Traceback (most recent call last):` 和源码行。`model_info_garbage`：`start_exception` 是 `JSONDecodeError: Expecting property name enclosed in double quotes`。
- 根本原因：没有把启动异常翻译成用户能懂的文字，也没有把 traceback 只写进日志。
- 触发条件：数据目录里的 `model-info.json` 被改坏，或者任何启动异常。
- 实际影响：用户看到堆栈，不知道该怎么办。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：弹窗只显示一句说明和「请重新下载完整程序」，堆栈写到日志文件；`load_resources` 顺便校验 `model-info.json` 能否解析。
- 修复后需要增加的测试：`model-info.json` 损坏时得到「程序数据缺失」而不是堆栈。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-10

- 严重程度：P4
- 所属模块：资源与配套工具的运行时校验
- 受影响文件：src/z8aio_gui/companion_tools.py、src/z8aio_gui/resources.py、src/z8aio_gui/__main__.py
- 受影响提交：1947cfc（2026-12-14，`strict_hashes` 只在自检里生效）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：正常运行时不核对配套工具、字体、许可文本的固定哈希，只检查文件存在。固定哈希只在构建数据目录时和编译模式的 `--verify-bundle` 里核对。
- 独立核验过程：f20 的 `companion.sync_tampered_source_accepted`；f20_bad 的 `font_truncated`、`license_empty`、`tool_html_truncated`。
- 实际代码或机器指令证据：`sync_tool_file` 第 296 到 309 行只算源文件哈希并与缓存比较；`__main__.py` 第 207 行 `strict_hashes=("__compiled__" in globals())`。实验：17 字节的源文件被同步到缓存；字体截断、许可为空、HTML 截断时程序都正常启动。
- 根本原因：固定哈希没有接进正常启动路径。
- 触发条件：数据目录里的这些文件被改动（源码模式或 standalone 模式）。
- 实际影响：损坏的网页或空许可文本会被打开。这些文件不影响生成的固件。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：`test_companion_tools_catalog_and_sources_match_expected_hashes` 只核对仓库源文件。
- 修复建议：`load_resources` 对字体、工具、许可文本核对固定哈希，缺失或不符时走「程序数据缺失」。
- 修复后需要增加的测试：篡改工具文件后启动要报「程序数据缺失」。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-11

- 严重程度：P4
- 所属模块：快门声工具的导出文件名
- 受影响文件：src/z8aio_gui/shutter_audio.py、src/z8aio_gui/shutter_sound.py
- 受影响提交：376f12d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：导出时同名文件直接覆盖，没有确认。中文文件名的默认导出名会丢掉全部中文，不同的中文源文件常常得到同一个默认名 `shutter_sound.wav`，第二次导出会静默覆盖第一次。
- 独立核验过程：f12 的 `same_name_again`，f13 的 `suggest_filename`。
- 实际代码或机器指令证据：`export_clip` 第 1044 行 `os.replace(temp_path, target)`；f12 `any_confirmation: false`。f13：`快门.mp3`、`日本語 テスト.wav`、`é.wav` 的默认名都是 `shutter_sound.wav`。
- 根本原因：文件名建议只保留 ASCII；导出没有检查目标是否存在。
- 触发条件：连续导出两个中文文件名的音频，没有改文件名。
- 实际影响：上一次导出的文件丢失，可以重新导出。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：`test_export_clip_writes_valid_file_atomically_and_overwrites` 固定了覆盖行为。
- 修复建议：目标已存在时弹确认；默认名加序号或保留原文件名的 ASCII 转写。
- 修复后需要增加的测试：同名导出触发确认。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-12

- 严重程度：P4
- 所属模块：配套工具页
- 受影响文件：src/z8aio_gui/companion_tools.py
- 受影响提交：33d1c21（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：「色彩图鉴」的在线地址写死为 `https://legend-authentication-phoenix-assess.trycloudflare.com`。`trycloudflare.com` 是 Cloudflare 的临时隧道域名，隧道重启后域名会变。
- 独立核验过程：2026-12-16 05:07 用 curl 访问，HTTP 200，标题「Chroma Atlas · Fenestra 色彩图鉴」，页面描述与卡片文字一致（905 款 LUT）。
- 实际代码或机器指令证据：companion_tools.py 第 118 行。
- 根本原因：用了临时域名做长期链接。
- 触发条件：上游隧道重启。
- 实际影响：在线工具打不开。界面在打不开时会显示网址，用户也无法自行找到新地址。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：改用固定域名，或者链接到上游仓库页面。
- 修复后需要增加的测试：无。
- 验证状态：已验证（审计时可访问）
- 结论置信度：中（域名何时失效无法验证）

### AUDIT-F-13

- 严重程度：P4
- 所属模块：配套工具页
- 受影响文件：src/z8aio_gui/companion_tools.py（内嵌的上游压缩包）
- 受影响提交：9b0f31f
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：后期 F LUT 压缩包里的 `README.md` 有四个链接指向 `../docs/…`，压缩包里没有这些文件。
- 独立核验过程：解压后逐个检查相对链接。
- 实际代码或机器指令证据：`../docs/log-colour-report.en.md`、`../docs/log-colour-report.md`、`../docs/log-colour.md`、`../docs/log-colour.md#english` 都不存在。
- 根本原因：上游打包时直接带了仓库里的 README。
- 触发条件：用户点击这些链接。
- 实际影响：点击无效。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：向上游反馈；卡片说明里给出仓库地址。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-14

- 严重程度：P4
- 所属模块：输出目录
- 受影响文件：src/z8aio_gui/app.py、src/z8aio_gui/controller.py
- 受影响提交：b3666dc
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：进程在写盘途中被强制结束时，out 里会留下一个 `.Z_8_AIO_0501p1.bin.<随机名>.tmp`，或者一个没有 verification.json 和 FENESTRA 目录的升级包。启动时不清理。
- 独立核验过程：f23 的 `kill_during_write`。
- 实际代码或机器指令证据：3.95 秒杀时留下 99,099,685 字节的 `.tmp`；4.05 秒杀时留下 `Z_8_AIO_0501p1.bin`。
- 根本原因：写盘不是在一个可以整体丢弃的位置完成。
- 触发条件：生成最后 0.2 秒内断电、被杀。
- 实际影响：out 里有一个没有报告的文件。下一次生成时界面会报文件数并要求确认删除。
- 是否可能影响刷机或设备安全：用户若直接拷走这个没有报告的升级包，它可能是完整的（4.05 秒时数据已写完，只差报告），也可能不完整；界面上没有任何成功提示。
- 目前测试是否能够发现：不能。
- 修复建议：启动时清理 out 里的 `.tmp` 文件，并提示有一个未完成的生成。
- 修复后需要增加的测试：存在 `.tmp` 时启动后消失。
- 验证状态：已验证
- 结论置信度：高

## 9. 未验证事项

1. Windows 冻结 EXE 的一切运行时行为：onefile 解压目录、`__file__` 的实际取值、`sys.argv[0]`、无控制台模式下 `print()` 的行为、`winsound` 播放、`CREATE_NO_WINDOW`、NTFS 目录联接的识别、长路径、只读文件覆盖、写盘途中被杀后的 onefile 临时目录。本组只有 Linux 源码模式的结果。需要的条件是在 Windows 上运行 `scripts/build_gui_exe.ps1` 和 `--verify-bundle`，再做界面操作。
2. 相机端对 1 到 2 帧的全零 WAV、-0.3 dBFS 的脉冲、192 字节补静音后的实际播放行为。本组只验证了解析代码接受。
3. `.ape`、`.tak` 样本，以及 `.m4v` 裸流。主机没有这些编码器。
4. Windows 上 PATH 里的 `ffmpeg` 是 `.bat`、`.cmd` 或 shim 时的行为。
5. 冻结程序的构建环境用 CPython 3.13.9，本组用 3.12.13。
6. Chroma Atlas 隧道域名的有效期。
7. z8-card-wav 上游自身是否在真机上验证过（其文档写明没有）。

## 10. 跨模块依赖

1. D 组：AUDIT-F-05 与 AUDIT-D-05 是同一问题，本组同意 P3。AUDIT-F-04 回答了 D 组关于 `device_verified` 显示位置的疑问。
2. E 组：本组只把 `run_build` 当接口使用。`independent.alternate_decoder` 在每份 verification.json 里都是 NOT_RUN，界面不显示。
3. H 组：AUDIT-F-03、AUDIT-F-04、AUDIT-F-09、AUDIT-F-13 的文字改动归文档和文案。
4. I 组：主检出那次构建记录的内嵌 ffmpeg.exe 哈希是 `30acb33e…`，本工作区重建的是 `4759d609…`，两次构建不逐字节相同。AUDIT-F-10、AUDIT-F-12、AUDIT-F-13 与许可和供应链有关。
5. 主审计组：AUDIT-F-01、AUDIT-F-02、AUDIT-F-04 的严重程度请复核；Windows 冻结程序的验证（第 9 节第 1 项）需要主审计组安排。

## 11. 证据文件

| 文件 | 内容 |
|---|---|
| 00_copy_evidence.f.sh | 证据复制脚本，含文件对应表 |
| 01_html_scan.f.py、01b_html_scan2.f.py、01c_html_context.f.py，html-scan.f.json、html-scan2.f.json、html-context.f.txt | 内嵌 HTML 的外部资源与联网调用扫描 |
| 05_edge_offline.f.py、edge-offline.f.json、edge-offline.f.log | Edge 无头模式打开两份 HTML 的 DOM 与网络日志 |
| test_model_selection.f.py、model-selection-pytest.f.log | 模型选择一致性测试（64 项） |
| 10a_gen_media.f.py、10a2_gen_more.f.py、10a3_one.f.py | 边界输入素材生成 |
| 10b_audio_boundary.f.py、10b_summary.f.py，shutter-boundary-host.f.jsonl、shutter-boundary-slim.f.jsonl、shutter-boundary-slim-drive.f.jsonl，两个 .table.txt | 边界输入实验的逐项结果 |
| 14_make_table.f.py、shutter-boundary-table.f.md | 本报告第 4c 节的表 |
| 11_cancel_fail.f.py，ffmpeg-cancel-fail-host.f.json、ffmpeg-cancel-fail-slim.f.json | 取消、进程终止、失败形态、找不到 ffmpeg |
| ffmpeg-timeout-host.f.json、ffmpeg-timeout-slim.f.json、两个 .f.log | 真实 120 秒超时 |
| 11b_deadlock.f.py、ffmpeg-cleanup-deadlock.f.log | 清理阶段阻塞的复现与线程栈 |
| ffmpeg-stderr-full.f.log | 8 种失败输入的完整 stderr |
| ffmpeg-slim-decoders.f.txt 等 6 个文件 | 内嵌 ffmpeg 的封装器、解码器、编码器、滤镜、协议、格式列表 |
| 12_shutter_dialog.f.py、shutter-dialog.f.json | 快门声窗口的取消、关闭、导出、预览实验 |
| 13_render_math.f.py、render-math.f.json | 归一化、淡入淡出、重采样、文件名、同名覆盖 |
| 20_app_lifecycle.f.py、app-lifecycle.f.json、app-lifecycle-bad-data.f.json | 主窗口生命周期实验 |
| 21_race.f.py、21_worker.f.py、two-instance-race.f.json、two-instance-race.f.log | 两个实例同时生成 |
| 22_custom_build.f.py、custom-selection-build.f.json | 界面选自定义组合后的真实生成 |
| 23_crash_leftover_and_help.f.py、crash-leftover-and-help.f.json | 写盘途中被杀的残留文件，帮助窗口功能 |
| 30_real_build.f.py、real-build.f.jsonl | 真实生成与步骤时间 |
| 40_assets_licenses.f.py、assets-licenses.f.json | 资源与许可证对照 |
| gui-data-hashes.f.txt、gui-prepare-stage.f.json、gui-prepare-stage.f.files.txt | 数据目录重建比对、白名单暂存 |
| gui-verify-bundle.f.txt、gui-verify-bundle-no-stock.f.txt、gui-verify-bundle.f.log | 源码模式的 `--verify-bundle` |
| registry.f.tsv | 固件地址登记表（只有表头） |