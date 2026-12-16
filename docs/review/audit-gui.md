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


## 第二轮：bb910332 到 47ae8cc

- 第二轮目标提交：`47ae8cced5ff0316af1da176475bd0fd676d517f`（main）
- 第二轮起始提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（第一轮截止点）
- 审计时间：2026-12-16
- 审计组：F2 组（第二轮：GUI 代码与测试改动审计，PySide6/Qt GUI 开发和软件测试角色）
- 审计范围：`bb910332..47ae8cc` 里的 GUI 代码改动和测试改动。`src/z8aio_gui` 的 widgets.py、model_catalog.py、theme.py、app.py、help_window.py、companion_tools.py、shutter_sound.py；`tests` 的 test_gui_app.py、test_gui_data.py、test_gui_companion_tools.py、test_gui_shutter_sound.py。
- 本章只追加在第一轮报告之后。第一轮的正文没有改动。第一轮结论有误的地方写在本章第 11 节。

实验环境与第一轮相同：WSL2 Linux，Python 3.12.13（uv），PySide6-Essentials 6.12.1 的 offscreen 平台。本组没有修改任何被跟踪文件（审计报告和证据除外）。实验脚本在 `build/audit-exp-f2/`，证据在 `docs/review/audit-evidence/`，文件名带 `.f2`。本组不涉及固件地址，`registry.f2.tsv` 只有表头。

### 0. 结论摘要

1. 本组没有发现 P0、P1 问题。GUI 问题 7 条：P2 一条（AUDIT-F-20），P3 一条（AUDIT-F-21），P4 五条（AUDIT-F-22 到 AUDIT-F-26）。测试问题 3 条：P3 两条（AUDIT-G-20、AUDIT-G-21），P4 一条（AUDIT-G-22），写在 `docs/review/audit-tests.md` 第二轮 F2 小节。
2. 模型目录与注册表一一对应。注册表有 7 类 22 个变体（7 个原厂加 15 个修改版），不是第一轮报告写的 21 个。`VARIANT_ORDER`、`CATALOG`、`render_model_info_json()` 和两份 `model-info.json` 里的变体键、名称、默认标记、文件哈希全部对得上，见第 3 节和第 11 节。
3. 两份 `model-info.json` 的差异只来自本轮有意的改动：7 个类别里变体键的顺序、2 条分组副标题、2 个 QData 类别的显示名、8 个 QData 变体的名称。`summary`、`scenarios`、`metrics` 的文字一个字没变。数据目录 43 个文件里只有 `model-info.json` 和 `release-manifest.json` 与第一轮不同。
4. 界面选择到构建参数的链路没有回归。第一轮的 64 项模型选择测试在 47ae8cc 上原样重跑通过，加上本轮新写的 15 项共 79 项通过。另外 5 次真实生成里，用鼠标点开下拉列表选变体，输出 SHA-256 都等于组合表里的对应条目。
5. 说明卡片（`ModelInfoPopover`）的几何计算正确。7 个类别乘 4 种限高乘 3 次显示共 84 个情形，高度都等于「需要的高度」和「上限」中较小的一个，滚动条只在限高时出现，标签没有被压扁，滚到底最后一行完整可见。`QT_SCALE_FACTOR=1.5` 下结果相同。位置、悬停时间、点击交焦点、主题切换后的颜色、窗口销毁时的清理都符合设计。三个小问题见 AUDIT-F-22、AUDIT-F-23、AUDIT-F-24。
6. 固定窗口尺寸与内容基本匹配，但主窗口在矮屏幕上放不下。帮助窗口（860 乘 620）和许可弹窗（700 乘 520）内容变多时靠滚动，没有裁切。主窗口在配套工具页和「选中文件且展开模型卡片」的固件页高 916 像素：在 1366 乘 768 屏和 1920 乘 1080 屏的 150% 缩放下，配套工具页最后一张卡片（快门声剪辑工具）的按钮落到可见区域以下，固件页的「生成并校验」按钮也是，见 AUDIT-F-20。这个条件在第一轮已经存在（当时 901 像素，按钮同样在工作区以外），本轮增高 15 像素。
7. 快门声导出没有回归。12 个边界输入经快门声窗口本身导出，全部被相机端解析代码的移植版本接受，两个应当失败的输入照常报错、不产出文件。
8. 针对本轮新代码做了 43 个变异实验，33 个被现有测试检出，10 个没有检出。没有检出的里面有 4 个会改变用户看得到的行为：点击卡片外部不再关闭、折叠箭头方向对调、右侧放不下时不翻到左侧、快门声窗口固定高度比内容少 100 像素。详见第 8 节和 AUDIT-G-20。
9. 第一轮的 13 条 GUI 问题（AUDIT-F-01 到 F-13）和 AUDIT-D-05 在 47ae8cc 上全部没有修复，涉及文件在本范围内没有改动。`device_verified` 已改成 true，界面仍然不显示；帮助窗口里 5 条功能说明还写着「本整合版本待真机确认」，见 AUDIT-F-21。
10. 主审计组在 47ae8cc 构建的 `build/audit-r2-gui-data` 有 43 个文件，构成与第一轮相同，模型文件哈希等于注册表，`model-info.json` 与 `render_model_info_json()` 逐字节相同。`--prepare-stage` 在 WSL 里可以运行，输出 75 个文件。


### 1. 改动概览（逐提交）

本范围里与 GUI 有关的提交共 14 个。下表的「意图」来自提交说明和设计文档，「实现位置」是本组读代码核对的结论。

| 提交 | 标题 | 意图 | 实现位置（本组核对） |
|---|---|---|---|
| 7af3f82 | add the focus model card rules to the theme stylesheet | 把模型卡片的样式规则放进主题样式表 | `theme.py` 新增 10 条规则，用 objectName（`modelToggle`、`modelStateBadge`、`modelReset`、`modelGroup`、`modelDivider`、`modelInfoScroll`）和动态属性 `state` 选择；`LABEL_FONT_PT` 新增两个角色 |
| 318e11b | order the model catalog newest first and shorten the QData names | 目录按新到旧排序，QData 名称缩短 | `model_catalog.py` 新增 `VARIANT_ORDER` 和 `ordered_variants()`；`build_model_info_payload()` 按它输出；分组副标题、QData 的 label 和 name 改短 |
| d0699a7 | validate the variant order table in load_model_info | 启动时校验顺序表 | `_check_variant_order()`：顺序表必须是类别变体集合的排列，首项必须等于默认版本。`load_model_info()` 和 `build_model_info_payload()` 都调用它 |
| f664a6b | redesign the focus model card header and group panels | 卡片头部和分组面板重设计 | `widgets.py`：`ModelSelectorCard` 头部固定高 38 像素，箭头改为自绘图标，状态标签常显，分组改成 `QFrame#modelGroup` 面板，下拉顺序取 `ordered_variants()`，说明卡片标题加分组名并加「默认」标签 |
| dfe05e4 | describe the redesigned focus model card | 文档和帮助文字同步 | `help_window.py` 的功能分组备注加一句排序说明；README 等三份文档 |
| 1faee57 | keep the model info popover full height and inside the screen | 修复说明卡片高度不对、超出屏幕 | 正文放进 `QScrollArea`；`show_category()` 先 `show()` 新建控件再量高度；限高为屏幕可用高度减 32；`_position_near()` 按实际高度限制位置 |
| a1d498e | keep popover colors on theme change and polish the model card | 切主题时说明卡片颜色跟着变 | 说明卡片里的标签不再各带内联样式，改用属性选择器 `QLabel[kind=...]`，`set_palette()` 重设整张样式表 |
| 440d5c8 | rename the F LUT package tool | 工具改名 | `companion_tools.py` 的标题和说明、`help_window.py` 的组件说明、三份文档 |
| 46c2e8d | keep popover names on one line and show the popover only while hovered | 名称不提前换行；说明卡片只跟随鼠标 | `_fit_name_rows()` 按一行文字的宽度设最小宽度；去掉 `_pinned`，`schedule_hide()` 无条件启动；`keyPressEvent()` 支持方向键滚动 |
| 32d7ef3 | fix the size of every application window | 所有窗口尺寸固定 | 主窗口 `setFixedSize`；帮助窗口 860 乘 620；许可弹窗 700 乘 520；快门声窗口 760 乘内容高度；文件名标签加悬停提示 |
| 7edb323 | hand focus to the popover on click and drop the spurious scrollbar | 点击交焦点；去掉多余滚动条 | `_on_help_clicked()` 调 `activateWindow()` 和 `setFocus()`；`dismiss()` 把焦点交还问号按钮；`_lock_scroll_to_content()` 在未限高时关闭滚动条；应用级事件过滤器处理 Esc |
| d90ee05 | measure the popover height correctly when it is already visible | 卡片已显示时再量高度仍然正确 | 新增 `_relayout_body()`：先让内层布局失效并重排，再量高度；同一个问号按钮再次点击不重建内容 |
| e3ce476 | close the deferred review minors | 评审小项 | 评审时提出的小改动，涉及 `app.py`、`theme.py`、`widgets.py`、`model_catalog.py`、`companion_tools.py`，属于上面各项的收尾 |
| 47ae8cc | protect the same-anchor popover fixes | 补测试 | 只改 `tests/test_gui_app.py`（同一个问号按钮再次显示的用例） |

固件合成链路（`src/z8aio`、`scripts`、`rules`、`model-combinations.json`）在这个范围内没有改动。`git diff --stat bb910332 47ae8cc` 对这些路径只列出 `release-manifest.json` 一行（`device_verified` 由 false 改成 true，提交 fdbd9b8）。

测试基线（本组在 47ae8cc 上运行，日志 `baseline-gui.f2.log`）：`test_gui_app.py`、`test_gui_shutter_sound.py`、`test_gui_companion_tools.py`、`test_gui_controller.py` 共 254 项通过。主审计组的第二轮基线是非慢速 328 通过、GUI 313 通过 1 跳过（`build/audit-logs/round2-nonslow.log`、`round2-gui.log`），本组引用这两个数字，没有重复运行。


### 2. widgets.py 新增代码逐段审查

本节按任务书列的方面逐项写。行号指 47ae8cc 的 `src/z8aio_gui/widgets.py`。实验脚本是 `10_popover.f2.py`、`11_popover_focus.f2.py`、`12_popover_theme_pixels.f2.py`、`14_qss_names.f2.py`，输出是 `popover.f2.json`、`popover-scale-1.5.f2.json`、`popover-scale-2.f2.json`、`popover-focus.f2.log`、`qss-names.f2.txt`。

#### 2.1 信号与槽的连接和断开

| 发出方 | 信号 | 接收方 | 核对结论 |
|---|---|---|---|
| `_ModelHelpButton` | `hovered_in(str, object)` | `ModelSelectorCard._on_help_hover_in` | 第 1118 行连接。按钮是卡片的子孙对象，卡片销毁时连接随对象一起断开 |
| `_ModelHelpButton` | `hovered_out()` | `_on_help_hover_out` | 第 1119 行连接，`hovered_out` 不带参数 |
| `_ModelHelpButton` | `help_clicked`（原 `pinned_clicked`） | `_on_help_clicked` | 第 1120 行连接。第一轮的 `pinned_clicked` 已经没有引用 |
| `_ModelHelpButton.clicked` | 按钮自己的 lambda | 发 `help_clicked` | lambda 捕获 `self`，与按钮同寿命 |
| `QComboBox.currentIndexChanged` | 带 `k=key` 默认参数的 lambda | `_on_combo_changed` | 第 1111 到 1113 行，默认参数保证每个下拉各用自己的类别键 |
| `QComboBox.currentIndexChanged`（`reset_defaults`） | `blockSignals(True)` 包住 | 不发 `selection_changed` | 第 1178 到 1188 行，恢复默认只在最后发一次 |
| `_hide_timer.timeout` | 单次定时器 | `_on_hide_timeout` | 父对象是卡片窗口自己 |
| `_hover_timer.timeout` | 单次定时器 | `_on_hover_timeout` | 父对象是 `ModelSelectorCard` |

没有发现重复连接或在连接里引用已销毁对象的路径。`reset_defaults()` 先调 `popover.dismiss()`。

#### 2.2 对象生命周期

- 说明卡片是 `ModelSelectorCard` 的子对象（第 957 行 `parent=self`），窗口标志带 `Qt.Tool`，所以它是一个独立的顶层窗口，但父子关系仍在，卡片销毁时它一起销毁。实验 `lifecycle`：说明卡片显示着关闭并销毁主窗口后，`shiboken6.isValid(popover)` 为假，之后再创建新窗口、发鼠标和键盘事件，`sys.excepthook` 没有收到任何异常。
- 每次显示都重建正文。`_clear_body()` 把旧的控件从布局里取出并 `deleteLater()`（第 534 到 540 行），新控件用 `fresh` 列表逐个 `show()`（第 663 到 664 行）。旧控件要到下一次事件循环才删除，这段时间 `_body_container.findChildren()` 还能找到它们，`_relayout_body()` 会多刷新几个即将删除的布局，没有副作用。
- 应用级事件过滤器在 `show_category()` 末尾安装、在 `dismiss()` 和 `closeEvent()` 里移除，用 `_filter_installed` 防止重复安装。实验：Esc 关闭后 `_filter_installed` 为假，折叠后也为假。

#### 2.3 事件过滤器（第 812 到 839 行）

过滤器装在 `QApplication` 上，只在卡片可见时起作用，处理两种事件：

1. 任意对象收到 Esc 的 `KeyPress`：`dismiss()`，然后返回假，事件继续传给原目标。卡片自己有焦点时 `keyPressEvent()` 会再调一次 `dismiss()`，两次调用结果相同，没有问题。
2. `MouseButtonPress`：按全局坐标判断按在卡片内、问号按钮内还是别处，别处才 `dismiss()`。

实验：悬停显示时在主窗口按 Esc，卡片关闭；按下拉框（卡片外的控件）时卡片关闭。这一分支没有测试覆盖，见第 8 节的 F2-M15。

#### 2.4 定时器

- `HOVER_DELAY_MS = 250`、`HIDE_DELAY_MS = 180`。实验：进入问号按钮 150 毫秒时不可见，320 毫秒时可见；离开 120 毫秒时还可见，300 毫秒时不可见。
- 离开按钮时 `_on_help_hover_out` 先停悬停定时器、清空 `_hover_target`，再 `schedule_hide()`。进入卡片时 `enterEvent` 停隐藏定时器。`_on_hide_timeout()` 还会检查 `underMouse()`。
- 从按钮直接移到另一个问号按钮：离开时启动 180 毫秒的隐藏定时器，进入新按钮时先 `cancel_hide()` 再启动 250 毫秒的悬停定时器，所以卡片不会在两个按钮之间闪一下。250 毫秒后 `_on_hover_timeout` 发现当前显示的问号按钮不是新按钮，就为新类别重建内容。
- 卡片已为新问号按钮显示时，再悬停同一个问号按钮不重建内容（`_on_hover_timeout`，第 1262 行起）。实验和测试 `test_popover_click_shows_at_once_and_leaving_hides` 都确认 `_name_labels[0]` 是同一个对象。

#### 2.5 焦点链

- 点击问号：`_on_help_clicked()` 先 `cancel_hide()`，再分两种情况。卡片已为同一个问号显示时只重新定位、`raise_()`、`activateWindow()`、`setFocus()`；否则先 `show_category()` 再做同样三步。实验：点击后 10 毫秒内可见，`qapp.focusWidget()` 是卡片。
- 关闭：`dismiss()` 在卡片是活动窗口时调 `self._anchor.window().activateWindow()` 和 `self._anchor.setFocus()`。实验：按 Esc 后焦点回到问号按钮。
- 问题一：仅靠悬停显示也会让卡片成为活动窗口，键盘焦点跟着进入卡片。`11_popover_focus.f2.py` 的结果（`popover-focus.f2.log`）：把焦点放在「生成并校验」按钮上，鼠标进入问号按钮 320 毫秒后，`pop.isActiveWindow()` 为真，`app.isActiveWindow()` 为假，焦点在卡片里的 `QScrollArea` 上；鼠标离开、卡片关闭后，焦点落在问号按钮，不是原来的「生成并校验」按钮。把焦点放在下拉框上重复一遍，结果相同。这是 AUDIT-F-22。
- 键盘滚动：限高出现滚动条时，卡片自己处理 Up、Down、PageUp、PageDown、Home、End（第 845 到 872 行）。实验（`keyboard_scroll_values`）：Down 滚 20 像素，End 到最大值，Home 回 0。

#### 2.6 窗口标志

第 439 到 444 行：`Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint`，与第一轮相同。实验确认三个标志都在、`parent()` 是卡片、焦点策略是 `StrongFocus`、宽度固定 420。没有改用 `Qt.Popup` 或 `WA_ShowWithoutActivating`，所以显示卡片会激活它的窗口，这是 2.5 里问题一的原因。

#### 2.7 样式表选择器与 objectName、动态属性

`qss-names.f2.txt` 把本轮新增的规则逐条对到代码：

| 选择器 | 规则所在文件 | 代码里的设置 |
|---|---|---|
| `QPushButton#modelToggle`、`QPushButton#modelReset`、`QFrame#modelGroup`、`QFrame#modelDivider`、`QScrollArea#modelInfoScroll` 及其两条子控件规则 | `theme.py` | 各有 1 处 `setObjectName` |
| `QLabel#modelStateBadge[state="default"]`、`[state="custom"]` | `theme.py` | `setObjectName` 1 处；`setProperty("state", ...)` 在第 990、994、1243 行，每次改动后调 `_repolish()` |
| `QFrame#benchmarkPopover`、`QFrame#popoverDivider`、`QLabel#popoverDefaultTag` | `widgets.py`（卡片自己的样式表） | 各有 1 处 `setObjectName` |
| `QLabel[kind="variantName"]`、`[kind="scenario"]`、`[kind="metrics"]` | `widgets.py` | 第 603、642、653 行 |

每条规则都有对应的控件，每个新增的 objectName 和属性都有规则。颜色只在两处出现：主题样式表从 `Palette` 取，卡片样式表在 `set_palette()` 里从传入的 `Palette` 取。

主题切换是否真的换了颜色，本组用渲染结果核对（`12_popover_theme_pixels.f2.py`）：浅色时卡片背景像素是 `#ffffff`（`LIGHT.panel`），文字是 `#1b1b1b`（`LIGHT.text`）；切到深色后背景是 `#2b2b2b`（`DARK.panel`），文字是 `#f4f4f4`，次要文字是 `#a6a6a6`（`DARK.hint`）；切回浅色后恢复。滚动区视口的背景与卡片背景相同，没有露出调色板的窗口色。卡片里的 QLabel 没有一个带内联样式表。切换前后高度不变（700 类 405 像素，744 类 768 像素）。

#### 2.8 几何计算（高度、高 DPI、小屏幕）

`show_category()` 的量法（第 663 到 689 行）：先对所有新建控件 `show()`，再按 `inner = 420 - 2 × frameWidth - 左右边距` 设名称标签的最小宽度，`_relayout_body()` 后用 `_needed_height(inner)` 量总高和正文高。需要的高度超过上限时，把 `inner` 减去滚动条宽度 10 像素再量一次，最后 `setFixedHeight(min(total, max_h))`。未限高时 `_lock_scroll_to_content()` 把滚动区最小高度设成正文高度并关闭滚动条；限高时恢复按需滚动。

实验 `popover.f2.json`，7 个类别乘 4 种上限（不限、400、250、按屏幕 768）乘 3 次显示（第一次、同一个问号按钮再显示、换一个问号按钮显示）：

| 类别 | 不限高时需要 | 上限 400 | 上限 250 | 按屏幕上限 768 |
|---|---|---|---|---|
| 700 | 405 | 400，滚动 24 | 250，滚动 174 | 405 |
| 740 | 386 | 386（不需要滚动） | 250，滚动 136 | 386 |
| 744 | 1114 | 400，滚动 714 | 250，滚动 864 | 768，滚动 346 |
| 750 | 635 | 400，滚动 235 | 250，滚动 385 | 635 |
| 754 | 405 | 400，滚动 5 | 250，滚动 155 | 405 |
| qdata_ani | 884 | 400，滚动 484 | 250，滚动 634 | 768，滚动 116 |
| qdata_veh | 865 | 400，滚动 484 | 250，滚动 634 | 768，滚动 116 |

84 个情形全部满足：高度等于 `min(需要的高度, 上限)`；滚动条可见当且仅当需要的高度超过上限；横向滚动条最大值是 0；正文容器高度不小于布局需要的高度；每个可见标签的高度不小于它在自己宽度下需要的高度；名称都在一行；滚到底时最后一行完整可见；换一个问号按钮显示时高度等于新类别的需要值。`QT_SCALE_FACTOR=1.5`（逻辑屏幕 533 乘 533，上限 501）下 84 个情形全部满足，`QT_SCALE_FACTOR=2`（逻辑屏幕 400 乘 400）下 84 个几何情形也全部满足。

`_relayout_body()` 是 d90ee05 的修复。变异 F2-M12 把它改成空操作后 `test_popover_reshown_while_visible_keeps_full_height` 失败，说明「卡片已显示时再量高度」这条路径现在有测试保护。

#### 2.9 弹窗超出屏幕的处理

- 上限：`_max_height()` 取问号按钮右上角所在屏幕的 `availableGeometry().height() - 32`。找不到屏幕时回退到主屏幕（实验 `screen_fallback`：`_screen_at` 返回 None 时上限等于主屏幕可用高度减 32，卡片正常显示）。
- 位置：优先放在问号右侧 8 像素处；右侧放不下时放到左侧（`x = 问号左边 - 卡片宽度 - 8`）；再把 `x` 夹在屏幕左右各留 8 像素的范围内；下方放不下时上移，上移后仍低于屏幕顶边加 8 时取顶边加 8。
- 实验 `positions`：主窗口放在左上、贴右、右下、左下、右半边出屏、居中 6 个位置，每个位置显示 3 个类别，共 18 个情形，卡片都在屏幕内（四边各留 8 像素），都没有盖住问号按钮。offscreen 屏幕宽 800，648 宽的主窗口里问号按钮在窗口右侧约 600 像素处，所以 18 个情形里卡片都落在问号左侧。按这个几何关系，屏幕逻辑宽度小于约 1056 像素时，卡片总是盖在模型卡片下半部分（下拉框）的上面；1920 乘 1080 在 150% 缩放下逻辑宽度是 1280，主窗口居中时右侧放不下，卡片出现在左侧，盖住下拉框。鼠标移开后 180 毫秒卡片关闭，不影响操作。设计文档写的就是「右侧放不下时放到左侧」，本组只记录现象。
- 变异 F2-M18（右侧放不下时不翻到左侧）没有被测试检出：`test_popover_stays_inside_the_screen` 把主窗口移到右下角，问号按钮已经在屏幕外，不翻转时卡片也被夹在屏幕内，断言照样成立。见 AUDIT-G-20。

#### 2.10 其它逐段结论

| 代码段 | 结论 |
|---|---|
| `_render_chevron()`（第 380 到 410 行） | 用 1 倍和 2 倍两张位图，`setDevicePixelRatio` 后逻辑尺寸都是 12 像素，带 Disabled 模式。两个方向的三角形顶点坐标互为转置，形状对称。方向对调没有测试能发现（F2-M22） |
| 状态标签宽度（第 985 到 997 行） | 构造时分别按「默认」「自定义」两种文字量 `sizeHint`，取较宽的固定宽度。两个字都是 2 个汉字，宽度相同 |
| 类型名称栏（第 1128 到 1135 行） | 7 个名称按最宽的一个固定宽度。标签文字取 `model-info.json` 的 `label`（不再取注册表的 `cat.label`），所以两个分组里各有一个「动物」和一个「车辆」，靠分组标题区分。设计文档第 2 节写明这是有意的 |
| `_update_custom_badge()`（第 1239 到 1246 行） | 改文字、改属性、`_repolish()`、按是否自定义显示「恢复默认」。折叠时按钮仍可见，变异 F2-M41 被测试检出 |
| 下拉列表弹出宽度（`15_combo_popup.f2.py`） | offscreen 平台上弹出列表与下拉框同宽（464 像素），7 个下拉里最宽的一项是 354 像素，都在视口内。Windows 上弹出列表的宽度本组没有验证 |
| `show_category()` 的标题（第 549 到 557 行） | 标题是「分组标题 · 类别名模型说明」，分组标题由 `_category_info()` 从 `model_info["groups"]` 查出来 |
| 「默认」标签（第 573、613 到 621 行） | 标在 `default_variant` 对应的版本后面，`default_variant` 取自 `model-info.json`，不取注册表。见 AUDIT-F-24 |
| 卡片未限高时 `_body_container.setMinimumHeight(body_h)` 与 `_scroll.setMinimumHeight(body_h)` | 两处一起保证正文不被压扁。变异 F2-M13 被检出 |


### 3. 模型目录（核查 2）

脚本是 `01_catalog.f2.py`，输出是 `catalog-consistency.f2.json` 和 `catalog-consistency.f2.tsv`。比较对象是 `src/z8aio/models.py` 的 `CATEGORIES`（由 `pcnnp.CATEGORIES` 和 `qdata.CATEGORIES` 合成，权威来源）、`model_catalog.py` 的 `VARIANT_ORDER` 和 `CATALOG`、`build_model_info_payload()` 的输出、第一轮的 `build/gui-data/model-info.json`（SHA-256 `4b541102…f40f238`）和本轮的 `build/audit-r2-gui-data/model-info.json`（SHA-256 `bd9e7f1b…930b386`）。

#### 3.1 7 类变体与注册表的对应

| 类别 | 注册表里的变体键（原顺序） | `VARIANT_ORDER`（新顺序） | 默认 | 新顺序下的名称 |
|---|---|---|---|---|
| 700 | stock、opt | opt、stock | opt | 人物优化版 (PCNNP700，推荐)、原厂人物模型 |
| 740 | stock、opt | opt、stock | opt | 动物优化版 (PCNNP740，推荐)、原厂动物模型 |
| 744 | stock、v4、v3_cal、v3、v2 | v4、v3_cal、v3、v2、stock | v4 | 鸟类 V4 姿态均衡 (PCNNP744_V4，推荐)、鸟类 V3_CAL 极限锁眼 (PCNNP744_V3_CAL)、鸟类 V3 极低误报 (PCNNP744_V3)、鸟类 V2 远距高召回 (PCNNP744_V2)、原厂鸟类模型 |
| 750 | stock、cal、opt | cal、opt、stock | cal | 车辆校准版 (PCNNP750_CAL，推荐)、车辆优化版 (PCNNP750)、原厂车辆模型 |
| 754 | stock、opt | opt、stock | opt | 飞机优化版 (PCNNP754，推荐)、原厂飞机模型 |
| qdata_ani | stock、v1、cal、v2 | v2、cal、v1、stock | v2 | 动物 V2 (QDATA_ANI_V2，推荐)、动物 CAL (QDATA_ANI_CAL)、动物 V1 (QDATA_ANI)、原厂动物模型 |
| qdata_veh | stock、v1、cal、v2 | v2、cal、v1、stock | v2 | 车辆 V2 (QDATA_VEH_V2，推荐)、车辆 CAL (QDATA_VEH_CAL)、车辆 V1 (QDATA_VEH)、原厂车辆模型 |

脚本逐项核对的结果（`problems` 列表为空）：

1. 7 个类别的变体键集合在注册表、`VARIANT_ORDER`、`CATALOG`、两份 JSON 里完全相同，共 22 个变体。每个类别的 `VARIANT_ORDER` 是变体集合的排列（没有重复、没有缺少），首项等于注册表的 `default_variant`。
2. 排序规则与注释一致：版本新的在前，同一版本的校准版在普通版之前（744 的 v3_cal 在 v3 之前），原厂在最后。
3. 每个 `VariantInfo.variant`、JSON 里的 `variant` 字段都与变体键相同；`name` 在 `CATALOG`、`build_model_info_payload()` 和本轮的 JSON 里相同。
4. 15 个修改版变体的名称都包含对应模型文件的主名（例如 `PCNNP744_V4`、`QDATA_ANI_V2`），「推荐」只出现在默认变体上；7 个原厂变体在注册表里 `file` 为 None，名称以「原厂」开头。
5. 数据目录里 15 个模型文件的 SHA-256 等于注册表的 `file_sha256`，`MODEL_EXPECTED` 也等于注册表。
6. `render_model_info_json()` 在 47ae8cc 上的输出与 `build/audit-r2-gui-data/model-info.json` 逐字节相同，与第一轮的文件不同（预期的不同）。本组自己重建的数据目录 `build/audit-exp-f2/gui-data-f2` 与主审计组的 `build/audit-r2-gui-data` 43 个文件哈希全部相同（`gui-data-hashes-r2.f2.txt`）。
7. 界面枚举出的 1920 个组合键与组合表的 1920 条完全相等；默认组合键 `700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2` 等于清单的 `combinations.default`，组合表里这一条的 `output_sha256`（`1abff5b6…3ccb8e`）等于清单的 `output.sha256`。

#### 3.2 两份 model-info.json 的差异来源

脚本把两个 JSON 逐字段比较，得到 20 处差异，分成四类，全部是本轮有意的改动：

| 差异 | 处数 | 来源 |
|---|---|---|
| 7 个类别里 `variants` 的键顺序 | 7 | `build_model_info_payload()` 改为按 `VARIANT_ORDER` 输出（318e11b） |
| 分组副标题 | 2 | 「Auto 模式下的动物与车辆检测模型」改成「自动模式下的对象类型检测模型」；「人物、动物、鸟类、车辆与飞机的主体检测模型」改成「各类对焦主体的识别模型」（318e11b） |
| `qdata_ani`、`qdata_veh` 的 `label` | 2 | 「自动模式动物」「自动模式车辆」改成「动物」「车辆」（318e11b） |
| 两个 QData 类别 8 个变体的 `name` | 8 | 去掉「自动模式」前缀（318e11b） |

其余字段（`schema`、`key`、`default_variant`、全部 `summary`、`scenarios`、`metrics`，以及 5 个 PCNNP 类别的全部内容）完全相同。数据目录 43 个文件里另外 41 个与第一轮逐字节相同；`release-manifest.json` 的差异只有 `device_verified` 一行（false 改成 true，提交 fdbd9b8）。主审计组的 `build/audit-logs/round2-gui-data.sha256` 给出同样的结论。

#### 3.3 顺序校验在什么输入下报错，报错后界面怎样

`_check_variant_order()` 校验的是代码里的顺序表 `VARIANT_ORDER`，对照的是注册表 `CATEGORIES`，不看 JSON 文件。`load_model_info()` 调用它时传的是 `CATEGORIES` 的类别对象（`model_catalog.py` 第 457 行），所以它只在代码自身不一致时报错。实验 `13_order_check.f2.py`（输出 `order-check.f2.json`）：

| 输入 | 结果 |
|---|---|
| 顺序表有重复项（qdata_ani 写成 v2、cal、v1、stock、v2） | `ValueError: variant order invalid for category qdata_ani: not a permutation of the variants` |
| 顺序表缺项（744 只写 stock、v4） | `ValueError: variant order invalid for category 744: not a permutation of the variants` |
| 首项不是默认版本（qdata_ani 写成 v1、v2、cal、stock） | `ValueError: variant order invalid for category qdata_ani: default variant is not first` |
| 顺序表缺整个类别（删掉 754） | `ValueError: variant order invalid for category 754: not a permutation of the variants` |
| JSON 里变体键顺序全部反转 | 程序正常启动，下拉和说明卡片的顺序不变（都取代码里的顺序表） |
| JSON 里 `default_variant` 写错（qdata_ani 写成 v1） | 程序正常启动，下拉的默认项仍是对的，但说明卡片的「默认」标签标到了「动物 V1」后面（AUDIT-F-24） |
| JSON 里某个变体的 `variant` 字段写错 | 程序正常启动，界面没有用到这个字段，没有可见变化 |
| JSON 里某个 `name` 写错（V4 的名称写成 PCNNP744_V3） | 程序正常启动，下拉和说明卡片原样显示错误的名称。这是第一轮已经记下的情况：`load_model_info()` 不校验文字 |

报错后的表现：异常在 `App()` 构造时抛出，入口的 `except BaseException` 调 `_startup_failed()`，弹出标题为「程序无法启动」的对话框，正文以「启动失败:」开头，后面是完整的 Python traceback；对话框关闭后入口把异常重新抛出，进程以非零码结束。实验里四种报错之后 `QApplication.topLevelWidgets()` 里都没有 `App`，主窗口没有被创建。所以不会带着残缺的目录启动。弹窗显示完整 traceback 是第一轮的 AUDIT-F-09，没有修复。


### 4. 界面选择到构建参数（核查 3）

链路本身没有改动。`App.generate()`（`app.py` 第 883 到 890 行）仍然把 `self.model_selection()` 原样传给 `controller.generate(model_selection=...)`，后者调 `run_build(model_selection=...)`，再经 `normalize_selection()`、`combination_key()`、组合表和 `derive_models()`。`controller.py`、`release.py`、`models.py`、`pcnnp.py`、`qdata.py` 在这个范围内没有改动。`app.py` 在范围内只有 3 个改动块：常量 `_QT_MAX_SIZE`、`_apply_size_hint()` 的两处。

卡片这边的变化只有一处会影响取值：下拉的条目按 `ordered_variants(key)` 加入，`addItem(display, var_key)` 的数据仍然是变体键，`selection()` 仍然返回 `str(combo.currentData())`。显示名改为取 `model-info.json` 的 `name`，键不经过任何字符串转换。

#### 4.1 测试核对（`02_model_selection.f2.py`，日志 `model-selection-pytest.f2.log`）

把第一轮的 `test_model_selection.f.py` 原样用在 47ae8cc 上重跑，数据目录换成 `build/audit-r2-gui-data`，再追加 15 项顺序核对，共 79 项通过。原样的 64 项包括：

1. 22 个变体逐个设置后，`selection()` 里这一类的值等于 `models.py` 的变体键，`normalize_selection()` 不改变它，`combination_key()` 等于按 `models.py` 独立拼出的键，并且这个键在组合表里。
2. 界面枚举出的 1920 个组合键与组合表的键集合相等。
3. 每个下拉项的文字等于 `model-info.json` 的 `name`。
4. 15 个非原厂变体，只选这一类这一个变体调 `derive_models()`，唯一一条 Write 的内容等于数据目录里该变体模型文件的 body。
5. 默认选择、`CATALOG` 的 `default_variant`、清单的 `combinations.default` 三者相同。

追加的 15 项：注册表有 7 类 22 个变体、15 个模型文件；7 个类别的下拉条目数据等于 `VARIANT_ORDER`，首项是默认版本，末项是 stock；对每个下拉点开列表逐行点击（`showPopup()` 后在第 N 行按下、松开），选中的键等于 `VARIANT_ORDER` 的第 N 项；7 个类别的说明卡片名称顺序等于下拉顺序，「默认」标签紧跟第一个名称。

#### 4.2 真实生成（`03_real_build.f2.py`，输出 `real-build.f2.json`）

用真实数据目录、真实原厂包（`Z_8_0311.bin`）和真实生成。展开卡片用点击标题按钮完成，选变体用点开下拉列表再点第 N 行完成（N 是 `VARIANT_ORDER` 里的序号），没有调用 `set_variant()`。

| 组合 | 界面取值等于预期 | 组合键在组合表 | 输出 SHA-256 等于组合表 | Build ID | 报告 | 状态标签 |
|---|---|---|---|---|---|---|
| 默认（不点） | 是 | 是 | 是（`1abff5b6…3ccb8e`） | 0xF9CAEA98 | PASS，键相同 | 默认 |
| 744 第 3 行（v2），750 第 1 行（opt） | 是 | 是 | 是（`2e4dd9af…8be9e`） | 0x1B17C210 | PASS，键相同 | 自定义 |
| qdata_ani 第 1 行（cal），qdata_veh 第 2 行（v1），744 第 1 行（v3_cal） | 是 | 是 | 是（`97ce4afe…`） | 0xB3ACFFA6 | PASS，键相同 | 自定义 |
| 7 个下拉都点最后一行（全部原厂） | 是 | 是 | 是（`e6418c5c…94de`） | 0x97D1176C | PASS，键相同 | 自定义 |
| qdata_ani 第 1 行，qdata_veh 第 1 行（两个 CAL） | 是 | 是 | 是（`cad5e329…`） | 0xDFB8C171 | PASS，键相同 | 自定义 |

5 次的进度都是 1.0，结果卡片上的模型行只列出改动的类别，用的是模型层的全名（例如「自动模式动物=自动模式动物 Animal (CAL)」），与第一轮相同。第一轮用 `set_variant()` 做的前两种自定义组合得到相同的 SHA-256 和 Build ID。

结论：模型卡片重设计之后，从控件取值到传给 `run_build` 的链路与第一轮一致，没有回归。


### 5. 固定窗口尺寸（核查 4）

提交 32d7ef3 把四个窗口的尺寸改成固定值。实验脚本是 `05_probe_sizes.f2.py`、`06_window_sizes.f2.py`、`07_window_shrink.f2.py`、`08_main_window_rows.f2.py`、`04_probe_dpi.f2.py`，输出是 `window-sizes-main-r1.f2.json`、`window-sizes-main-r2.f2.json`、`window-sizes.f2.json`、`window-shrink.f2.json`、`main-window-rows.f2.json`。

#### 5.1 改了什么

| 窗口 | 第一轮 | 47ae8cc | 位置 |
|---|---|---|---|
| 主窗口 | 宽固定 648，高度按内容 `resize()`，最小高度 0 | `setFixedSize(width, target_h)`，每次内容变化都重新设 | `app.py` `_apply_size_hint()`，由 `_relayout()` 同步调用一次，再由 `_relayout_timer` 在下一拍调用一次 |
| 帮助窗口 | `resize(860, 620)`，最小 740 乘 520 | `setFixedSize(860, 620)`，`HELP_WINDOW_MIN_SIZE` 删除 | `help_window.py` 第 1013 行 |
| 许可弹窗 | `resize(700, 520)`，最小 520 乘 380 | `setFixedSize(700, 520)` | `help_window.py` 第 637 行 |
| 快门声窗口 | 最小宽 720，`resize(760, sizeHint().height())` | `setFixedSize(760, sizeHint().height())` | `shutter_sound.py` 第 1251 行 |

主窗口的做法是先把最小尺寸设成 648 乘 0、最大尺寸设成 648 乘 16777215，`adjustSize()`，再 `setFixedSize()`。每次 `_relayout()` 会有两次调整（`adjustSize()` 一次，`setFixedSize()` 一次），第一轮也是两次，没有新增闪烁路径。

#### 5.2 尺寸与内容（offscreen，逻辑像素）

| 窗口和状态 | 第一轮（bb910332） | 47ae8cc | 布局最小高度 | 越界控件 | 被裁切的标签 |
|---|---|---|---|---|---|
| 主窗口，折叠，未选文件 | 648 乘 488 | 648 乘 483 | 483 | 0 | 0 |
| 主窗口，折叠，已选文件 | 648 乘 522 | 648 乘 517 | 517 | 0 | 0 |
| 主窗口，展开，未选文件 | 648 乘 867 | 648 乘 882 | 882 | 0 | 0 |
| 主窗口，展开，已选文件 | 648 乘 901 | 648 乘 916 | 916 | 0 | 0 |
| 主窗口，配套工具页 | 没有量 | 648 乘 916 | 没有量 | 滚动区内容 1 处（正常） | 0 |
| 帮助窗口 | 860 乘 620 | 860 乘 620 | 238 乘 329 | 0 | 0 |
| 许可弹窗 | 700 乘 520 | 700 乘 520 | 374 乘 239 | 0 | 0 |
| 快门声窗口，空、已载入 | 760 乘内容高 | 760 乘 622 | 733 乘 622 | 0 | 0 |

「越界控件」指可见子控件的矩形越出父控件；「被裁切的标签」指没有自动换行的 QLabel 宽度小于建议宽度，或者自动换行的 QLabel 高度小于它需要的宽度对应的高度。主窗口在三种状态下都没有越界和裁切。

缩放的影响：程序用内嵌字体，字号用磅，Windows 上缩放比例改变的是逻辑屏幕尺寸，不改变文字在逻辑像素里的大小。本组在 offscreen 上用 `QT_FONT_DPI=120`、`144` 和 `QT_SCALE_FACTOR=1.5` 确认：设备像素比变成 1.25、1.5，窗口和文字的逻辑尺寸不变（`04_probe_dpi.f2.py`）。所以小屏幕的问题只取决于「内容逻辑高度」和「屏幕逻辑高度」的差。

#### 5.3 主窗口在小屏幕和高缩放下

主窗口的高度只由内容决定，`_apply_size_hint()` 不看屏幕。两个页面高 916 像素：配套工具页（不需要选文件，也不需要展开卡片），以及「选中文件且展开模型卡片」的固件页。下表按常见屏幕估算，工作区高度等于逻辑屏幕高度减任务栏（40 或 48 像素），再减标题栏约 31 像素，并假设用户已经把窗口拖到屏幕最上沿（程序启动时把窗口放在居中偏上 40 像素处，可见高度更小）。这些是估算值，没有在 Windows 上实测。

| 屏幕和缩放 | 可见的客户区高度 | 固件页，展开且已选文件（916） | 配套工具页（916，滚动到底后） | 固件页，折叠且已选文件（517） |
|---|---|---|---|---|
| 1920 乘 1080，100% | 1009 | 放得下 | 放得下 | 放得下 |
| 1920 乘 1080，125%（逻辑 1536 乘 864） | 785 | 放不下：「飞机」下拉和「生成并校验」按钮（853 到 894）在工作区以下 | 5 张卡片都可见，最后一张的底边被切 | 放得下 |
| 1920 乘 1080，150%（逻辑 1280 乘 720） | 641 | 放不下：5 个主体识别下拉和「生成并校验」按钮在工作区以下 | 「色彩图鉴」卡片下半部和「快门声剪辑工具」整张卡片（696 到 894）在工作区以下，后者的按钮（717 到 758）看不到 | 放得下 |
| 1366 乘 768，100% | 697 | 放不下：「鸟类」「车辆」「飞机」下拉和「生成并校验」按钮在工作区以下 | 「快门声剪辑工具」卡片的按钮（717 到 758）在工作区以下，卡片标题露出一部分 | 放得下 |
| 2560 乘 1440，150%（逻辑 1707 乘 960） | 881 | 按钮上沿 853 在工作区内，下沿 894 在外，差 13 像素 | 放得下 | 放得下 |
| 2560 乘 1600，150%（逻辑 1707 乘 1067） | 988 | 放得下 | 放得下 | 放得下 |
| 2560 乘 1600，200%（逻辑 1280 乘 800） | 721 | 放不下：「鸟类」「车辆」「飞机」下拉和「生成并校验」按钮在工作区以下 | 「快门声剪辑工具」的按钮只露出上面 4 像素 | 放得下 |

配套工具页的内部滚动区域最高只能到「展开态固件页的高度」，滚动范围是 95 像素，滚到底之后最后一张卡片仍在窗口的 696 到 894 像素处，所以内部滚动帮不上忙（`tools-page.f2.json`，脚本 `f2_11_tools_page.py`）。固件页不在滚动区域里。固定尺寸之后用户不能把窗口缩小，鼠标够不到的按钮只能靠键盘 Tab 移过去按，或者把窗口的标题栏移出屏幕上沿。固件页还有一个办法：先折叠卡片再生成，折叠后下拉隐藏，选过的变体保留。

与第一轮的对比（`tools-resize-r1.f2.json`、`tools-resize-r2.f2.json`，脚本 `f2_12_tools_resize.py`）：bb910332 上配套工具页高 901 像素，最后一张卡片在 681 到 879 像素处，按钮在 702 到 743 像素处，按上表同样落在 1366 乘 768 和 1080p 150% 的工作区以外。第一轮的窗口名义上可以拖小（最小高度 256），但内部滚动区域的高度是固定的，拖小之后内容直接被切掉，滚动范围不变（实验：拖到 600 像素高后滚动范围仍是 110，按钮仍在 702 到 743 像素处）。所以这个条件不是本轮引入的，本轮的变化是高度从 901 增到 916，并且把尺寸明确固定下来。这是 AUDIT-F-20。

#### 5.4 帮助窗口和许可弹窗

帮助窗口四个页面都是 `QScrollArea`。860 乘 620 下，功能页内容高 4562 像素（滚动范围 3942），刷机页 1085 像素（滚动范围 465），组件与许可页 1728 像素（滚动范围 1108），使用说明页不需要滚动；四个页面横向滚动条最大值都是 0。`07_window_shrink.f2.py` 把窗口再改小试了三种尺寸：860 乘 520、760 乘 620、700 乘 620，四个页面仍然没有横向滚动条，没有被裁切的标签，内容的最小宽度在 184 到 396 像素之间。所以窗口比内容小时靠纵向滚动，不会出现看不到的内容。程序没有多语言机制，所有文字是写死的中文，最长的内容就是功能页。

许可弹窗 700 乘 520：四个文档按钮在同一行（纵向 70 到 100），查找行在 111，互不重叠，查找状态不越出右边距；许可正文显示在一个只读的 `QPlainTextEdit` 里（第 709 行），按控件宽度换行，可以滚动。许可弹窗加上标题栏约 551 像素，上表最小的可见高度 641 也放得下。

#### 5.5 快门声窗口

固定宽 760、高等于构造时的 `sizeHint().height()`。空、载入、选区各状态下控件都在窗口内（`window-sizes.f2.json`）。两点记录：

1. 长文件名。载入一个 76 个汉字文件名的 WAV 后，布局的最小宽度是 1393 像素，超过窗口宽度。布局把文件名标签压到 555 像素，文字被直接截断，没有省略号；右侧的「总时长」标签仍然完整可见；标签的悬停提示是完整文件名。第一轮窗口最小宽 720、可以拖宽，现在不能拖宽，只能靠悬停提示（提交 d90ee05 的说明写的就是这个目的）。这是 AUDIT-F-25。
2. 固定高度怎么来的。高度在 `set_palette()` 之后量，样式表已经生效，量到的 622 等于布局最小高度。`07_window_shrink.f2.py` 把高度改成少 100 像素：波形区下沿超出卡片 9 像素，缩放和播放按钮行、起点终点输入框上移到波形区上面，互相重叠 30 像素。变异 F2-M28（高度少 100 像素）没有任何测试失败，见 AUDIT-G-20。

#### 5.6 与屏幕相关的硬编码

没有写死的屏幕尺寸。与屏幕有关的常量只有说明卡片的 `MAX_HEIGHT_INSET = 32`、`SCREEN_MARGIN = 8`，以及主窗口启动时居中用的上移 40 像素（`_center()`，第一轮就有）。固定尺寸的常量是 648、860 乘 620、700 乘 520、760，都不随屏幕变。说明卡片的限高用 `availableGeometry()`（扣掉任务栏）；变异 F2-M17 把它换成 `geometry()` 没有测试能发现，因为 offscreen 屏幕的两个值相同。


### 6. 工具改名（核查 5）

证据是 `tool-rename-grep.f2.txt`（脚本 `16_round1_status.f2.sh` 的后半部分）。

#### 6.1 名称同步

| 位置 | 47ae8cc 的文字 | 结论 |
|---|---|---|
| `companion_tools.py` 第 86 行（配套工具页标题） | 视频后期 F LUT 包（NikonFirmwarePatch） | 已改 |
| `companion_tools.py` 第 90 行（说明） | 65 阶视频后期 LUT 压缩包 | 已改 |
| `help_window.py` 第 455 行（组件说明） | 另附视频后期 F LUT 包（Xinmiao Zhao 等） | 已改 |
| `README.md` 第 41、79 行 | 视频后期 F LUT 包、视频后期 F LUT 压缩包 | 已改 |
| `docs/release-user-guide.md` 第 125 行 | 视频后期 F LUT 包 | 已改 |
| `docs/release-user-guide.md` 第 131 行 | 视频后期 F LUT 包（NikonFirmwarePatch）：…65 阶后期 LUT 压缩包 | 标题已改，同一行里的「65 阶后期 LUT 压缩包」没有跟着改 |
| `docs/release-assets.md` 第 40、96 行 | 视频后期 F LUT 包 | 已改 |
| `scripts/build_gui_data.py` 第 10 行（模块说明） | 一个后期 LUT 压缩包 | 没有改，用户看不到 |
| `BASELINE.md` 第 9 行 | 2026-12-15 的记录，写「后期 F LUT 压缩包」 | 历史条目，设计文档规定不改 |
| `tests/test_gui_app.py` 第 2710、2713 行 | 注释写「后期 F LUT 包」，断言 `"后期 F LUT 包" in nfp.description` | 断言是子串判断，「视频后期 F LUT 包」包含这个子串，改名后照样通过，不再能约束名称 |
| `tests/test_gui_data.py` 第 346、356 行 | 断言 `"后期 F LUT 包" in readme_para` 等 | 同上 |

新的约束在 `tests/test_gui_companion_tools.py` 的 `test_companion_tool_titles_use_the_video_post_name`：标题里必须有新名、不能有不含「视频后期」的「后期 F LUT」，说明里必须有「65 阶视频后期 LUT 压缩包」，组件说明里不能有「另附后期 F LUT 包」。变异 F2-M37（标题改回旧名）被这个测试和 `test_companion_tools_file_spec_is_the_nfp_f_lut_zip` 检出。残留的三处旧说法是 AUDIT-F-26。

#### 6.2 键、文件名、缓存目录

- `EMBEDDED_TOOL_SPECS` 的键没有变：`slot_manager`、`lut_to_np3`、`nfp_f_lut`、`chroma_atlas`、`shutter_clipper`。
- `source_rel`、`staged_name`、`expected_size`、`expected_sha256` 都没有变。`nfp_f_lut` 的源文件仍是 `build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip`，暂存名仍是 `NikonFirmwarePatch-v0.5.1-F-LUT.zip`，大小 1,586,899 字节，SHA-256 `a88ecb13…0eed92`。
- 数据目录 `tools/` 下三个文件名与第一轮相同（`gui-data-hashes-r1.f2.txt` 对 `gui-data-hashes-r2.f2.txt`），文件内容也相同。
- 缓存目录按 `staged_name` 定位文件（`cache/<staged_name>`），同步时比较源文件和缓存副本的哈希。这两样都没有变，所以已经同步过的缓存文件继续有效，改名不触发重新同步。
- 配套工具页的卡片标题长了两个汉字。配套工具页没有被裁切的标签（`window-sizes.f2.json` 的 `tools_page` 一项）。


### 7. 快门声导出有没有回归（核查 6）

本轮对 `shutter_sound.py` 的改动只有两类：窗口尺寸（去掉最小宽 720，改成 `setFixedSize(760, sizeHint().height())`）和文件名标签的悬停提示（`_set_file_name()`，三处 `setText` 改成调它）。导出用的 `shutter_audio.py`（`render_clip()`、`to_wav_bytes()`、`export_clip()`、`validate_output_filename()`）在范围内没有改动。窗口的导出入口 `export_file()` 也没有改动：取 `selection_seconds()` 和 `filename_edit.text()`，调 `export_clip()`。

为了确认窗口这一层没有回归，`20_shutter_export.f2.py` 走窗口本身的路径：`handle_drop()` 载入，等后台线程结束，`set_selection(0, min(1.5, 时长))`，`filename_edit.setText("case.wav")`，`export()`。导出的 WAV 用第一轮写好的独立解析器 `parse_riff()` 和相机端 `parse()` 的移植 `camera_parse()` 核对（直接导入第一轮的 `f10b_audio_boundary.py`，没有改它）。输入取第一轮边界素材里的 14 个，输出是 `shutter-export.f2.json`：

| 输入 | 时长（秒） | 选区（秒） | 导出帧数 | 相机端移植 | 峰值 dBFS | 全零 | 首末帧为 0 |
|---|---|---|---|---|---|---|---|
| `a_1p5s.wav`（正好 1.5 秒） | 1.5 | 0 到 1.5 | 72000 | M2_OK | -0.30 | 否 | 是 |
| `a_2s.wav` | 2.0 | 0 到 1.5 | 72000 | M2_OK | -0.30 | 否 | 是 |
| `w_3frames.wav` | 0.000063 | 全选 | 3 | M2_OK | -0.30 | 否 | 是 |
| `w_1frames.wav` | 0.000021 | 全选 | 1 | M2_OK | 无（全零） | 是 | 是 |
| `w_near_full_sine.wav` | 0.5 | 全选 | 24000 | M2_OK | -0.30 | 否 | 是 |
| `w_float32_nan_inf.wav` | 0.5 | 全选 | 24000 | M2_OK | -0.30 | 否 | 是 |
| `w_silence.wav` | 0.5 | 全选 | 24000 | M2_OK | 无（全零） | 是 | 是 |
| `w_rate_1hz.wav` | 3.0 | 0 到 1.5 | 72000 | M2_OK | 无（全零） | 是 | 是 |
| `w_format_extensible_float32.wav` | 0.5 | 全选 | 24000 | M2_OK | -0.30 | 否 | 是 |
| `a_mp3_cbr.mp3` | 0.5 | 全选 | 24000 | M2_OK | -0.30 | 否 | 是 |
| `v_mp4.mp4`（后台线程解码） | 3.008 | 0 到 1.5 | 72000 | M2_OK | -0.30 | 否 | 是 |
| `names/中文 文件名.mp3` | 0.5 | 全选 | 24000 | M2_OK | -0.30 | 否 | 是 |
| `a_long_31min.mp3` | 没有载入 | 没有导出 | 没有文件 | 提示「无法打开音频或视频：音轨超过 30 分钟，无法整段载入。请先把文件剪成较短的片段。」 | | | |
| `w_truncated_half.wav` | 没有载入 | 没有导出 | 没有文件 | 提示「无法打开音频或视频：WAV 文件不完整」 | | | |

12 个成功导出的文件都满足：RIFF 大小加 8 等于文件字节数；fmt 块是标签 1、2 声道、48000 Hz、字节率 192000、块对齐 4、16 位；文件不超过 524,288 字节。帧数和峰值与第一轮 4c 节的表逐项相同。中文文件名的那一项，标签文字和悬停提示相同。窗口尺寸在全部过程中是 760 乘 627（这个实验里没有先创建主窗口，字体与主窗口里不同，所以比 `window-sizes.f2.json` 的 622 高 5 像素）。

载入失败时窗口保留上一次载入的音频，文件名标签也保留上一次的名字，导出按钮仍可点。这是第一轮就有的行为，本次没有改动。

全静音和 1 帧的输入仍然导出成功并提示「导出完成」（第一轮的 AUDIT-F-07，没有修复）。

结论：`shutter_sound.py` 的改动对导出流程没有影响。


### 8. 新增测试的价值与变异矩阵（核查 7）

本节先逐条看新增和修改的测试在验证什么，再给针对本轮新代码的变异实验结果。测试侧的问题条目（AUDIT-G-20 到 G-22）按产物规则写在 `docs/review/audit-tests.md` 第二轮的 F2 小节。

#### 8.1 新增和修改的测试在验证什么

`tests/test_gui_app.py` 从 161 项增加到 182 项，新增 21 项；`tests/test_gui_data.py` 新增 4 项并扩展现有断言；`tests/test_gui_companion_tools.py` 新增 1 项并改 1 项；`tests/test_gui_shutter_sound.py` 改 2 项。

| 测试 | 验证的行为 | 评价 |
|---|---|---|
| `test_main_window_size_is_fixed_and_follows_content` | 最小尺寸等于最大尺寸，展开后变高，折叠后回到原高度 | 行为测试。变异 F2-M24、F2-M29 被检出 |
| `test_help_window_has_a_fixed_size`、许可弹窗里的 `QSize(700, 520)` 断言 | 固定尺寸等于同一个常量 | 只能发现「没有固定」，发现不了常量写错（F2-M25、F2-M26 没有检出） |
| `test_license_dialog_at_fixed_size_keeps_pills_and_status_visible`、`test_help_window_at_fixed_size_has_no_horizontal_scrollbars` | 固定尺寸下内容不溢出、没有横向滚动 | 行为测试。许可弹窗少 100 像素时被检出（F2-M27）；帮助窗口少 100 像素时内容靠滚动仍然满足断言 |
| `test_popover_reshown_while_visible_keeps_full_height` | 卡片已显示时再显示，高度和正文高度仍正确，标签完整 | 行为测试，用 `monkeypatch` 换掉 `_max_height` 来分别试不限高和限高。检出 F2-M12、F2-M49 |
| `test_popover_height_is_capped_to_screen_and_scrolls` | 限高 400 时高度是 400、滚动条可见、滚到底、Home 和 End、换类别后回到顶部 | 行为测试。限高值来自 `monkeypatch`，真正的 `_max_height()`（查屏幕）不在这个测试的路径上。检出 F2-M36 |
| `test_popover_falls_back_to_the_primary_screen` | `_screen_at` 返回 None 时 `_max_height()` 等于主屏幕可用高度减 32 | 公式断言。检出 F2-M16、F2-M39；`availableGeometry()` 换成 `geometry()` 检不出（F2-M17） |
| `test_popover_stays_inside_the_screen` | 主窗口贴右下角时卡片在屏幕内、在问号左侧 | 行为测试。测试里问号按钮已经在屏幕外，所以「翻到左侧」这条分支没有被真正考到（F2-M18 没有检出） |
| `test_popover_title_and_order_follow_the_group_and_variant_order`、`test_model_selector_combo_lists_newest_first` | 标题、下拉顺序、卡片名称顺序、「默认」标签 | 名称顺序有字面期望；下拉顺序有一半是拿 `ordered_variants()` 和 `VARIANT_ORDER` 互相比，只有 qdata_ani 有字面列表。说明卡片改用 JSON 键顺序时检不出（F2-M20） |
| `test_popover_name_rows_stay_on_one_line_and_tag_follows_the_name`、`test_popover_long_name_wraps_inside_the_row` | 名称保持一行，「默认」标签紧跟名称；超长名称在行内换行、没有横向滚动 | 行为测试。检出 F2-M21 |
| `test_popover_click_shows_at_once_and_leaving_hides`、`test_popover_hover_and_leave_delays` | 点击立即显示并拿到焦点；进入 250 毫秒后显示，离开 180 毫秒后关闭；离开再进入不重建内容；卡片内移动时保持 | 行为测试，用 `QApplication.sendEvent` 发 Enter 和 Leave。检出 F2-M07、F2-M08、F2-M09、F2-M23、F2-M35 |
| `test_popover_esc_closes_hovered_popover_without_focus` | 悬停显示后在主窗口按 Esc 关闭 | 断言与名字不符，见 AUDIT-G-21。Esc 分支的检出靠它（F2-M14） |
| `test_popover_closes_when_the_card_collapses_and_survives_theme_change` | 折叠后关闭；切主题后仍显示、高度不变；卡片样式表里有深色值、标签没有内联样式 | 前半是行为测试。后半是对样式表文字的断言，没有看渲染结果。检出 F2-M11、F2-M40 |
| `test_popover_uncapped_categories_do_not_show_scrollbar` | 700、740、754 不出现滚动条 | 行为测试。检出 F2-M13 |
| `test_model_selector_header_geometry_is_stable_across_states` | 折叠、展开、默认、自定义四种状态下标题行元素位置相同 | 行为测试 |
| `test_model_selector_rows_are_left_aligned_and_fill_width`、`test_model_selector_aligns_labels_to_the_widest_name` | 行内布局和名称栏宽度 | 行为测试。检出 F2-M34 |
| `test_model_selector_new_title_and_two_groups_with_qdata_first`（修改） | 标题文字、两种状态图标不同、分组文字 | 图标只比较 `cacheKey()` 是否不同，方向对调检不出（F2-M22） |
| `test_model_selector_disable_and_restore_controls` | 禁用和恢复全部控件，禁用态图标存在 | 行为测试 |
| `test_model_card_rules_live_in_the_theme_stylesheet` | 样式表里有逐字的规则 | 只验证实现细节：规则文字改一个颜色值就失败，控件实际渲染成什么样没有验证（检出 F2-M30、F2-M31 靠的就是逐字比对） |
| `test_help_feature_note_mentions_the_newest_first_order`、`test_companion_tool_titles_use_the_video_post_name`、`test_async_load_shows_animated_spinner_and_blocks_second_import`（修改） | 帮助备注、工具标题、长文件名的悬停提示 | 文字断言，检出 F2-M37、F2-M38 |
| `test_gui_data.py` 的 4 项 | `VARIANT_ORDER` 的字面值；用 `monkeypatch.setitem` 改坏顺序表后 `build_model_info_payload()` 和 `load_model_info()` 抛 `ValueError` | 对校验逻辑是合适的做法，检出 F2-M01 到 F2-M06 |

没有发现用 `Mock` 对象代替真实行为的用例。新测试都在真实的 `App`、`ModelSelectorCard` 和说明卡片上运行，数据目录由 `_fake_data()` 用真实的 `render_model_info_json()` 生成。两处替换点是 `monkeypatch` 换掉 `_max_height`（模拟矮屏幕）和模块级的 `_screen_at`（模拟找不到屏幕）。

#### 8.2 变异实验

方法：`30_mutate.f2.py` 从 `git archive 47ae8cc` 的副本（`build/audit-exp-f2/tree`，`refs` 和 `build/inputs` 用符号链接指向仓库）复制出 3 个工作副本，在副本的 `src/z8aio_gui` 里做精确文本替换（`31_mutants_def.f2.py`，每项的原文必须恰好出现 1 次），然后在副本目录里运行 `uv run --with PySide6-Essentials==6.12.1 python -m pytest`。每个变异跑完立即用保存的原始文件恢复，43 个变异的日志都记录「恢复原文: True」。导入位置核对用 F2-M00（把卡片标题改成「变异体标记」，有 1 个测试失败）和插件 `32_whereami.f2.py`（每个日志末尾的 `WHEREAMI` 行，模块路径都在 `build/audit-exp-f2/tree-wN/src/z8aio_gui/` 下）。没有修改任何被跟踪文件。

运行的测试文件：卡片、主题、主窗口、帮助窗口、快门声窗口的变异跑 `test_gui_app.py` 和 `test_gui_shutter_sound.py`（203 项）；`model_catalog.py` 的变异加跑 `test_gui_data.py`（255 项）；`companion_tools.py` 的变异跑 `test_gui_companion_tools.py` 和 `test_gui_app.py`（194 项）。检出指至少一个在基线里通过的用例失败或报错。

| 编号 | 变异内容 | 结果 | 检出它的用例 |
|---|---|---|---|
| F2-M01 | 排列校验改成恒真 | 检出 | `test_model_catalog_rejects_a_duplicate_in_the_variant_order` |
| F2-M02 | 只去掉重复项（长度）校验 | 检出 | 同上 |
| F2-M03 | 首项等于默认版本的校验改成恒假 | 检出 | `test_model_catalog_rejects_a_wrong_default_on_top_in_payload_and_loader` |
| F2-M04 | 744 的顺序改成 v4、v2、v3、v3_cal、stock | 检出 | `test_model_catalog_variant_order_is_newest_first_with_default_on_top` |
| F2-M05 | qdata_veh 的顺序改成 v2、v1、cal、stock | 检出 | `test_build_data_stages_models_combinations_and_model_info`、同上 |
| F2-M06 | 动物 V1 的名称写成 QDATA_ANI_CAL | 检出 | 3 项（`test_gui_data.py` 的字面列表、下拉顺序、说明卡片顺序） |
| F2-M07 | 悬停不再等 250 毫秒 | 检出 | `test_popover_hover_and_leave_delays`、`test_popover_click_shows_at_once_and_leaving_hides` |
| F2-M08 | 悬停永不显示 | 检出 | 同上两项（`test_popover_esc_closes_hovered_popover_without_focus` 也失败） |
| F2-M09 | 点击后不把焦点交给说明卡片 | 检出 | `test_popover_click_shows_at_once_and_leaving_hides` |
| F2-M10 | 关闭时不把焦点交还问号按钮 | 检出 | `test_model_selector_popover_shows_all_category_variants_and_closes_on_esc` |
| F2-M11 | 说明卡片 `set_palette()` 改成空操作 | 检出 | `test_popover_closes_when_the_card_collapses_and_survives_theme_change` |
| F2-M12 | `_relayout_body()` 改成空操作 | 检出 | `test_popover_reshown_while_visible_keeps_full_height` |
| F2-M13 | 未限高时不关闭滚动条 | 检出 | `test_popover_uncapped_categories_do_not_show_scrollbar` |
| F2-M14 | 应用级事件过滤器不处理 Esc | 检出 | `test_popover_esc_closes_hovered_popover_without_focus` |
| F2-M15 | 点击卡片和问号以外的位置不再关闭 | 未检出 | |
| F2-M16 | 高度不受屏幕可用高度限制 | 检出 | `test_popover_falls_back_to_the_primary_screen` |
| F2-M17 | 限高用 `geometry()`，不扣任务栏 | 未检出 | offscreen 屏幕两个值相同 |
| F2-M18 | 右侧放不下时不翻到左侧 | 未检出 | |
| F2-M19 | 下拉条目改回注册表顺序 | 检出 | `test_model_selector_combo_lists_newest_first` |
| F2-M20 | 说明卡片改用 JSON 里的键顺序 | 未检出 | JSON 的键顺序与顺序表相同 |
| F2-M21 | `_fit_name_rows()` 改成空操作 | 检出 | `test_popover_name_rows_stay_on_one_line_and_tag_follows_the_name` |
| F2-M22 | 折叠箭头方向对调 | 未检出 | |
| F2-M23 | 鼠标离开说明卡片后不再安排关闭 | 检出 | `test_popover_click_shows_at_once_and_leaving_hides` |
| F2-M24 | 主窗口固定高度比内容少 100 像素 | 检出 | 4 项（页面高度、工具页高度等） |
| F2-M25 | 帮助窗口 860 乘 520 | 未检出 | 内容靠滚动仍然满足断言，实际也没有功能损失 |
| F2-M26 | 帮助窗口 760 乘 620 | 未检出 | 同上 |
| F2-M27 | 许可弹窗 700 乘 420 | 检出 | 2 项（固定尺寸断言、胶囊和状态可见） |
| F2-M28 | 快门声窗口固定高度比内容少 100 像素 | 未检出 | 实际表现是波形区和按钮行重叠（5.5 节） |
| F2-M29 | 主窗口不再固定高度 | 检出 | `test_main_window_size_is_fixed_and_follows_content` |
| F2-M30 | 分组面板底色从 window 改成 panel | 检出 | `test_model_card_rules_live_in_the_theme_stylesheet` |
| F2-M31 | 默认状态标签文字色从 secondary 改成 text | 检出 | 同上 |
| F2-M32 | 改动下拉后状态标签仍显示「默认」 | 检出 | `test_model_selector_expand_customize_and_reset` |
| F2-M33 | `_update_custom_badge()` 里折叠时隐藏「恢复默认」 | 未检出 | 折叠和展开时不调用这个函数，变异实际不改变行为 |
| F2-M34 | 类型名称不按最宽的名称对齐 | 检出 | `test_model_selector_aligns_labels_to_the_widest_name` |
| F2-M35 | 卡片已显示时再次悬停同一个问号也重建内容 | 检出 | `test_popover_click_shows_at_once_and_leaving_hides` |
| F2-M36 | 限高时方向键等不再滚动 | 检出 | `test_popover_height_is_capped_to_screen_and_scrolls` |
| F2-M37 | 配套工具页标题改回「后期 F LUT 包」 | 检出 | 2 项 |
| F2-M38 | 长文件名不设置悬停提示 | 检出 | `test_async_load_shows_animated_spinner_and_blocks_second_import` |
| F2-M39 | 找不到屏幕时不回退到主屏幕 | 检出 | `test_popover_falls_back_to_the_primary_screen`、`test_popover_stays_inside_the_screen` |
| F2-M40 | 折叠卡片时不再关闭说明卡片 | 检出 | `test_popover_closes_when_the_card_collapses_and_survives_theme_change` |
| F2-M41 | `set_expanded()` 里折叠时隐藏「恢复默认」 | 检出 | `test_model_selector_expand_customize_and_reset` |
| F2-M48 | 限高时不减去滚动条宽度重量一次 | 未检出 | 现有文字下没有可见差异 |
| F2-M49 | 限高后不把高度压到上限 | 检出 | 2 项 |

43 个变异里 33 个检出、10 个没有检出。没有检出的 10 个里，4 个会改变用户看得到的行为（F2-M15、F2-M18、F2-M22、F2-M28），1 个只在任务栏占高度的真实屏幕上有区别（F2-M17），1 个只在数据文件被改动时有区别（F2-M20），其余 4 个在现有内容和 offscreen 环境下没有可见差异（F2-M25、F2-M26、F2-M33、F2-M48）。测试侧的问题写在 AUDIT-G-20、AUDIT-G-21、AUDIT-G-22。


### 9. 第一轮 GUI 问题在新 HEAD 上的状态（核查 8）

证据是 `round1-status-grep.f2.txt`（脚本 `16_round1_status.f2.sh`）。第一轮问题涉及的文件里，`controller.py`、`shutter_audio.py`、`__main__.py`、`resources.py`、`release.py`、`models.py`、`scripts/build_gui_data.py`、`assets/` 在 `bb910332..47ae8cc` 没有改动（`git diff --stat` 没有输出）。`app.py` 只有 3 个改动块（常量和 `_apply_size_hint()`），`help_window.py` 只有 5 个（备注、组件说明、两个固定尺寸、删除最小尺寸常量），`companion_tools.py` 只有 1 个（标题和说明）。

| 编号 | 第一轮的问题 | 47ae8cc 上的状态 | 依据 |
|---|---|---|---|
| AUDIT-F-01 | 生成中关窗后后台继续写 out，没有单实例保护，确认框没有说明 | 未修复 | `CLOSE_CONFIRM_TEXT` 原文未变（`app.py` 第 100 行）；`closeEvent` 没有改动；全文件没有 `QLockFile`、互斥量或 `QLocalServer` |
| AUDIT-F-02 | ffmpeg 清理阶段先关 `stdout` 再等读取线程，特定条件下永久阻塞 | 未修复 | `shutter_audio.py` 没有改动，第 765 行 `process.stdout.close()` 仍在第 769 行 `reader.join(timeout=1.0)` 之前 |
| AUDIT-F-03 | ffmpeg 失败原因取 stderr 最后一行 | 未修复 | `shutter_audio.py` 第 732 行 `reason = detail[-1]` |
| AUDIT-F-04 | 清单的 `device_verified` 在界面上不显示 | 未修复，情况有变化 | `device_verified_status()` 仍然只有测试和 `--verify-bundle` 调用（`__main__.py` 第 263 行）；`test_device_verified_status_label_removed_from_main_window_and_help_rail` 仍然固定「不显示」。变化是清单已经改成 `true`（提交 fdbd9b8），界面照样什么都不显示；帮助窗口的文字没有跟着改，见 AUDIT-F-21 |
| AUDIT-F-05（同 AUDIT-D-05） | 说明卡片的指标没有来源说明 | 未修复 | `model_catalog.py` 里「离线测量」仍然只出现在两个 QData CAL 变体的 `scenarios`（第 295、346 行）；`widgets.py` 的 `show_category()` 仍然只把 `metrics` 逐条拼成文字 |
| AUDIT-F-06 | WAV 解析器对尾部多字节、data 大小写 0 的文件一律报「WAV 文件不完整」 | 未修复 | `shutter_audio.py` 没有改动；7 节的实验里 `w_truncated_half.wav` 仍报这个文字 |
| AUDIT-F-07 | 全静音或 1 到 2 帧的选区导出全零 WAV，照样提示「导出完成」 | 未修复 | 7 节的实验：`w_1frames.wav`、`w_silence.wav`、`w_rate_1hz.wav` 导出全零文件，提示是「导出完成」；代码里没有相关的检查 |
| AUDIT-F-08 | 创建 FENESTRA 目录失败时进度 100%、卡片报错，三种状态矛盾 | 未修复 | `controller.py` 第 448 行仍然先 `_record_step("fenestra")` 再调 `write_fenestra()` |
| AUDIT-F-09 | 启动失败的弹窗显示完整 traceback | 未修复 | `__main__.py` 第 26 行未变；3.3 节的实验里顺序表校验失败时弹的就是「启动失败:」加 traceback |
| AUDIT-F-10 | 正常运行时不核对配套工具、字体、许可文本的固定哈希 | 未修复 | `__main__.py` 里 `strict_hashes` 仍然只在 `"__compiled__" in globals()` 时为真，且只在 `--verify-bundle` 里用 |
| AUDIT-F-11 | 同名文件直接覆盖；中文文件名的默认导出名丢失中文 | 未修复 | `shutter_audio.py` 第 1044 行 `os.replace(temp_path, target)` 未变 |
| AUDIT-F-12 | 色彩图鉴的地址是临时隧道域名 | 未修复 | `companion_tools.py` 第 118 行仍是 `trycloudflare.com` 的地址 |
| AUDIT-F-13 | 压缩包里 README 的四个 `../docs/...` 链接不存在 | 未修复 | 压缩包没有变（数据目录里该文件的哈希与第一轮相同）；README 第 17 行仍然链接 `../docs/log-colour.md` 等 |
| AUDIT-D-05 | 模型指标卡片没有说明来源 | 未修复 | 同 AUDIT-F-05 |

统计：13 条 GUI 问题里 0 条已修复、0 条部分修复、13 条未修复、0 条不再适用；AUDIT-D-05 未修复。本范围内的 GUI 提交都在做新功能和样式，没有一条提交说明提到第一轮的问题编号。唯一与第一轮问题有关的变化是清单的 `device_verified`，它没有带来界面上的改动。


### 10. 新 HEAD 上的 GUI 数据构建（核查 9）

数据目录是主审计组在 47ae8cc 上构建的 `build/audit-r2-gui-data`（`build/audit-logs/round2-gui-data.sha256`）。本组的核对：

1. 文件数是 43，构成与第一轮相同：清单 1、补丁 1、组合表 1、模型说明 1、模型 15、配套工具 3、字体 3、许可文本 16、图标 2（`gui-data-hashes-r2.f2.txt`）。
2. 与第一轮的 `build/gui-data` 逐文件比较（`gui-data-hashes-r1.f2.txt`），41 个文件哈希相同，只有 `model-info.json`（`4b541102…` 改成 `bd9e7f1b…`）和 `release-manifest.json`（`9b1552d0…` 改成 `7833a477…`，`device_verified` 一行）不同。差异的来源见 3.2 节。
3. 15 个模型文件的哈希等于 `src/z8aio/models.py` 注册表的 `file_sha256`（`01_catalog.f2.py` 的第 5 条核对）。`model-combinations.json` 没有变。
4. `model-info.json` 与 `render_model_info_json()` 在 47ae8cc 上的输出逐字节相同；`load_model_info()` 对它校验通过。
5. 本组用 `scripts/build_gui_data.py --out build/audit-exp-f2/gui-data-f2` 自己重建了一次，43 个文件与主审计组的构建逐字节相同（`gui-data-hashes-own-build.f2.txt` 对 `gui-data-hashes-r2.f2.txt`）。也就是说重建结果不依赖构建目录，`model-info.json` 的顺序和名称完全由代码决定。
6. `--prepare-stage` 在 WSL 里可以运行：`uv run python scripts/build_gui_data.py --repo-root . --data-dir build/audit-r2-gui-data --prepare-stage /tmp/opencode/f2-stage` 退出码 0，标准输出一行 JSON 元数据（`app_name`、`app_author`、`app_version` v1.1.0、`file_version` 1.1.0.0、`exe_name`，见 `gui-prepare-stage.f2.json`），与 `src/z8aio_gui/__init__.py` 第 6 到 10 行的常量一致。暂存目录里 `z8aio_gui_data` 下正好 43 个文件，哈希与数据目录相同（`gui-prepare-stage.f2.hashes`）；另有 `assets/app.ico`、11 个 z8-card-wav 文件、8 个用户侧模块、12 个 GUI 模块，共 75 个文件（`gui-prepare-stage.f2.files.txt`），与第一轮的数量相同。

没有发现新问题。


### 11. 对第一轮报告的更正

1. 第一轮第 0 节第 2 条和第 2 节第 1 条写「21 个变体」。注册表实际有 22 个变体：700、740、754 各 2 个，750 有 3 个，744 有 5 个，qdata_ani 和 qdata_veh 各 4 个，合计 22 个，其中原厂 7 个、修改版 15 个。组合数 1920 等于 2 乘 2 乘 5 乘 3 乘 2 乘 4 乘 4，也只能由 22 个变体得出。第一轮的测试脚本 `test_model_selection.f.py` 枚举的是全部 22 个，只是报告里的数字写错了。
2. 第一轮 AUDIT-F-04 写「帮助页只有 8 条功能说明里各有一句『本整合版本待真机确认』」。47ae8cc 上（这部分文字在范围内只改了一条备注）含「待真机确认」的是 5 条功能说明，共 7 行（`help_window.py` 第 122、133、134、147、148、166、196 行）；另有第 120 行写「这项功能没有在真机上验证」。8 是提到真机验证状态的行数，不是功能说明的条数。
3. 第一轮第 2 节写「问号图标弹出 `ModelInfoPopover`，只有文字（名称、摘要、适用场景、三条指标）和分隔线」。47ae8cc 上卡片还多了一个「默认」标签（默认版本的名称后面），标题多了分组名。这是本轮的改动，不是第一轮写错，这里只说明现状。


### 12. 问题条目

本轮没有 P0、P1 问题。严重程度按 BRIEFING 的定义给出；证据只在 Linux offscreen 上取得的条目，在「验证状态」里写明。

#### AUDIT-F-20

- 严重程度：P2
- 所属模块：主窗口尺寸与布局（固件页第一步、配套工具页）
- 受影响文件：src/z8aio_gui/app.py（`_apply_size_hint()` 第 699 到 714 行、`_relayout()` 第 670 到 697 行、`_compute_firmware_expanded_max_height()` 第 487 行起）
- 受影响提交：32d7ef3（窗口尺寸固定）；6e04df1（配套工具页高度取展开态固件页的高度，第一轮范围内的提交）；f664a6b（卡片重设计后增高 15 像素）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：主窗口的高度只由内容决定，不与屏幕比较。配套工具页恒为 916 像素高，不需要选文件，也不需要展开卡片；固件页在「已选文件且展开模型卡片」时也是 916 像素。32d7ef3 之后窗口不能缩小。配套工具页的内部滚动区域最高只能到展开态固件页的高度，滚动范围 95 像素，滚到底以后最后一张卡片（快门声剪辑工具）仍在窗口的 696 到 894 像素处，按钮在 717 到 758 像素处。固件页不在滚动区域里，「生成并校验」按钮在 853 到 894 像素处。屏幕矮的时候这些控件落在任务栏以下，鼠标点不到。
- 独立核验过程：`08_main_window_rows.f2.py` 在真实数据目录的主窗口里量折叠按钮、7 个下拉、「恢复默认」和「生成并校验」的纵向位置；`f2_11_tools_page.py` 量配套工具页滚动到底后 5 张卡片和按钮的位置；`f2_12_tools_resize.py` 在 bb910332 和 47ae8cc 的副本上各跑一次，比较窗口能不能缩小、缩小后滚动范围变不变。
- 实际代码或机器指令证据：`main-window-rows.f2.json`、`tools-page.f2.json`、`tools-resize-r1.f2.json`、`tools-resize-r2.f2.json`。按工作区高度减标题栏 31 像素估算可见的客户区高度：1366 乘 768 是 697，1920 乘 1080 的 125% 是 785，150% 是 641。配套工具页滚到底后，「快门声剪辑工具」的按钮在 717 到 758：1366 乘 768 下在工作区以下 20 像素，1080p 150% 下整张卡片都在工作区以下。固件页展开且已选文件时，「生成并校验」在 853 到 894：1080p 的 125% 和 150% 下都在工作区以下。折叠且已选文件时窗口高 517，上表所有屏幕都放得下。`_apply_size_hint()` 里没有任何读取屏幕的代码。
- 根本原因：`_apply_size_hint()` 把高度设成 `heightForWidth` 的结果，没有上限；固件页没有滚动区域；配套工具页滚动区域的高度在构造时就按展开态固件页的高度固定下来（`_tools_scroll.setFixedHeight(...)`），窗口变矮或屏幕变矮都不会重新计算。
- 触发条件：屏幕工作区减去标题栏后不到约 900 像素：1366 乘 768（任何缩放）、1920 乘 1080 的 125% 和 150%、2560 乘 1600 的 200%。
- 实际影响：这些屏幕上，配套工具页的快门声剪辑工具入口按钮鼠标点不到；展开模型卡片后「生成并校验」鼠标点不到。程序启动时窗口在居中偏上 40 像素处，把窗口拖到屏幕最上沿能多露出约 80 像素，但不足以解决。键盘 Tab 可以移到这些按钮再按空格或回车；固件页可以先折叠卡片再生成，选过的变体保留。这个条件在 bb910332 已经存在（当时窗口高 901，按钮在 702 到 743 和 838 到 879 像素处，同样落在这些屏幕的工作区以外），本轮增高 15 像素并明确固定。
- 是否可能影响刷机或设备安全：否。生成的固件不受影响。
- 目前测试是否能够发现：不能。`test_main_window_size_is_fixed_and_follows_content` 只验证最小尺寸等于最大尺寸，`test_tools_page_is_capped_to_expanded_firmware_height_and_scrolls_by_wheel` 验证的是工具页高度等于展开态固件页高度。没有任何测试在矮屏幕条件下检查控件是否可达。
- 修复建议：`_apply_size_hint()` 里把高度上限设成 `screen.availableGeometry().height()` 减去标题栏的高度；固件页的内容放进滚动区域，或者展开卡片时限制卡片区域的高度并让它内部滚动；配套工具页的滚动区域高度按窗口的实际高度算，不按展开态固件页的高度固定。
- 修复后需要增加的测试：把屏幕高度做成可替换的入口（现在只有说明卡片的 `_max_height()` 是），在客户区 600 像素高的模拟屏幕上断言：主窗口高度不超过屏幕；配套工具页滚到底后最后一张卡片的按钮在窗口内；固件页展开且已选文件时「生成并校验」可以滚动到窗口内。
- 验证状态：部分验证。几何数值来自 Linux offscreen 平台，字体是程序内嵌的 Sarasa Ui SC 和 Cascadia Mono；屏幕工作区高度和标题栏高度是估算；Windows 上没有实测。
- 结论置信度：中。问题存在是确定的；具体在哪些屏幕配置下出现取决于 Windows 上标题栏和任务栏的实际高度。严重程度按最坏合理情形给出：常见笔记本分辨率下有一个功能入口鼠标点不到。

#### AUDIT-F-21

- 严重程度：P3
- 所属模块：帮助窗口的功能说明、真机验证状态的显示
- 受影响文件：src/z8aio_gui/help_window.py（第 112 到 200 行的 5 条 `FeatureItem`）、src/z8aio_gui/resources.py（`device_verified_status()`）、src/z8aio_gui/app.py
- 受影响提交：fdbd9b8（清单 `device_verified` 改成 true，文档同步，没有改帮助窗口）；bcdb9a4487（删除界面上的验证状态显示，第一轮已记为 AUDIT-F-04）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：fdbd9b8 把清单的 `device_verified` 改成 true，并在 `docs/manual-verification.md` 第九节记下真机结果：S&Q 影片在机内回放卡住的问题没有再出现；HEIF（HIF）实况照片、实况照片关闭时连拍 9 张以上、HDF 异步处理都已有真机结论；HDF 在 JPEG 连拍里只有部分照片生效是新问题；10-bit HIF 的颗粒与 HDF 未通过。图形界面没有同步，有两点。第一，界面仍然不显示验证状态，清单是 true 还是 false 用户都看不到（第一轮 AUDIT-F-04 没有修复）。第二，帮助窗口「功能」页的 5 条说明里还有 7 行写「本整合版本待真机确认」，其中第 196 行（S&Q 回放）、第 147 行（HEIF 实况照片）、第 148 行（连拍卡死）、第 133 行（HDF 异步处理）、第 122 行（10-bit HIF 的颗粒与 HDF）都已经有真机结果；HDF 连拍只对部分照片生效这个已知问题，帮助窗口没有提。
- 独立核验过程：`grep` 帮助窗口里的「待真机确认」「真机」；读 `git show fdbd9b8` 的说明和 `docs/manual-verification.md` 第九节第 5 小节的表；对照 README 第 58、59 行。
- 实际代码或机器指令证据：`round1-status-grep.f2.txt` 的 AUDIT-F-04 一节：`device_verified_status()` 的调用方只有 `--verify-bundle`；`help_window.py` 第 122、133、134、147、148、166、196 行。`release-manifest.json` 第 7 行 `"device_verified": true`。`docs/manual-verification.md` 第九节：「D8 场景 8：S&Q 回放 | 旧问题没有再出现」「D8 其余场景（2、3、5、6、7）| 用户确认已验证，没有逐项结论 | 实况照片关闭时连拍 9 张以上、HEIF（HIF）实况照片、RAW 预览应用、拍后自动回看、LUT 页黑边」。
- 根本原因：帮助文字是写在代码里的常量，不随清单和核验记录变；fdbd9b8 只改了清单、测试和文档，没有改 `help_window.py`。
- 触发条件：用户打开帮助窗口的「功能」页。
- 实际影响：用户看到的验证状态比实际旧。已经验证过的功能还写着待确认，已经有已知问题的功能没有提醒。不影响固件功能。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_gui_text_never_claims_a_fixed_device_verification_result` 只禁止界面出现「已通过真机验证」；第 2647 到 2663 行的测试要求上游声称的修复一律写成「待真机确认」。没有测试检查帮助文字与核验记录是否一致。
- 修复建议：按第九节的结果改写这 5 条说明：已有结论的改成结论，HDF 连拍的问题写明；第 134、166 行「拍后自动回看不显示预览」在核验记录里没有单独结论，可以继续写待确认；10-bit HIF 的颗粒与 HDF 改成「已知问题」。另外按第一轮 AUDIT-F-04 的建议，在刷机页加一句由清单 `device_verified` 决定的状态文字。
- 修复后需要增加的测试：把允许出现「待真机确认」的条目列成一份明确的清单，断言帮助文字里这个词只出现在这些条目里；清单 `device_verified` 为 true 和 false 时界面文字不同。
- 验证状态：已验证（文字比对）。每一条应当怎么写以维护者的核验记录为准，本组只指出不一致的地方。
- 结论置信度：高（不一致存在）。

#### AUDIT-F-22

- 严重程度：P4
- 所属模块：模型说明卡片（`ModelInfoPopover`）的悬停显示与键盘焦点
- 受影响文件：src/z8aio_gui/widgets.py（`show_category()` 末尾的 `self.show()`、`dismiss()`、第 439 到 444 行的窗口标志）
- 受影响提交：46c2e8d（说明卡片改为只跟随鼠标）、7edb323（点击交焦点）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：只用鼠标悬停显示说明卡片时，卡片窗口被激活，键盘焦点进入卡片，落在卡片里的 `QScrollArea` 上。鼠标移开、卡片关闭后，`dismiss()` 把焦点设到问号按钮。用户原来的键盘焦点位置（例如「生成并校验」按钮或某个下拉框）丢失。设计里只有点击显示才交焦点，悬停显示得到的是同样的结果。
- 独立核验过程：`11_popover_focus.f2.py`：先把焦点放在「生成并校验」按钮上，鼠标进入问号按钮，320 毫秒后记录活动窗口和焦点控件；鼠标离开，卡片关闭后再记录。把焦点放在下拉框上重复一遍。
- 实际代码或机器指令证据：`popover-focus.f2.log`。第 1 步「第一次悬停显示：popover active True，app active False，focus QScrollArea」；第 2 步「鼠标离开后关闭：app active True，focus _ModelHelpButton (744 问号)」；第 10 到 12 步焦点从下拉框变成问号按钮。
- 根本原因：显示顶层窗口时没有设置 `Qt.WA_ShowWithoutActivating`，Qt 在显示窗口时激活它；`dismiss()` 只看卡片是不是活动窗口，不区分这次显示来自点击还是悬停。
- 触发条件：鼠标在问号按钮上停留 250 毫秒以上，同时用户在用键盘操作主窗口。
- 实际影响：键盘用户下一次按空格或回车触发的是问号按钮（卡片再次弹出）；Tab 键从问号按钮开始走。没有数据影响。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_popover_esc_closes_hovered_popover_without_focus` 只断言 `qapp.focusWidget() is not popover`，实际焦点在卡片的滚动区上，断言照样通过（见 AUDIT-G-21）。
- 修复建议：悬停显示时给卡片设 `Qt.WA_ShowWithoutActivating`，点击显示时再 `activateWindow()` 和 `setFocus()`；`dismiss()` 只在卡片是活动窗口、而且这次显示来自点击时才把焦点交还问号按钮。
- 修复后需要增加的测试：悬停显示后断言 `QApplication.focusWindow()` 仍是主窗口、`focusWidget()` 不是卡片的子孙控件；卡片关闭后焦点与显示前相同。
- 验证状态：已验证（Linux offscreen）。Windows 上 `Qt.Tool` 窗口显示时是否激活没有实测。
- 结论置信度：中。

#### AUDIT-F-23

- 严重程度：P4
- 所属模块：模型说明卡片与问号按钮的生命周期
- 受影响文件：src/z8aio_gui/widgets.py（`_on_hover_timeout()`、`eventFilter()`）
- 受影响提交：46c2e8d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：说明卡片显示期间，问号按钮所在的页面被切走（例如用键盘触发生成，界面进入第二步），卡片不会关闭，留在第二步页面上面。悬停定时器触发时如果问号按钮已经被隐藏，卡片照样按按钮原来的位置弹出。
- 独立核验过程：`10_popover.f2.py` 的 `anchor_hidden` 一段：卡片显示后把页面栈切到第二步，300 毫秒后看卡片；鼠标进入问号按钮后立刻切页，400 毫秒后看卡片。
- 实际代码或机器指令证据：`popover.f2.json`：`popover_stays_visible_when_page_hidden: true`，`hover_timer_shows_for_hidden_anchor: true`，`anchor_visible: false`。
- 根本原因：卡片的关闭只由鼠标离开、Esc、点击卡片外部和卡片折叠触发，没有监听问号按钮的隐藏；`_on_hover_timeout()` 不检查问号按钮是否可见。
- 触发条件：鼠标停在问号按钮上的同时用键盘触发页面切换（焦点在「生成并校验」上按空格或回车）。
- 实际影响：第二步页面上多出一张说明卡片。鼠标移开 180 毫秒后关闭，点击任意位置或按 Esc 也关闭。没有数据影响。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：在已有的应用级事件过滤器里判断 `watched is self._anchor` 且事件是 `QEvent.Hide` 时 `dismiss()`；`_on_hover_timeout()` 里问号按钮不可见时直接返回。
- 修复后需要增加的测试：卡片显示后把页面切到第二步，断言卡片不可见；悬停定时器触发之前隐藏问号按钮，断言卡片没有出现。
- 验证状态：已验证（Linux offscreen）。
- 结论置信度：高（现象存在）。

#### AUDIT-F-24

- 严重程度：P4
- 所属模块：模型说明卡片的「默认」标签、`load_model_info()` 的校验范围
- 受影响文件：src/z8aio_gui/widgets.py（第 573 到 575 行）、src/z8aio_gui/model_catalog.py（`load_model_info()`）
- 受影响提交：f664a6b（加「默认」标签）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：说明卡片的「默认」标签标在 `category_info["default_variant"]` 对应的版本后面，这个值取自 `model-info.json`。下拉框的默认项取自注册表（`DEFAULT_SELECTION`）。`load_model_info()` 校验类别键集合、变体键集合、分组和代码里的顺序表，不校验 JSON 的 `default_variant`。数据目录里的 JSON 被改动或者与程序版本不配时，下拉框默认选一个版本，卡片把「默认」标在另一个版本上。
- 独立核验过程：`13_order_check.f2.py` 把数据目录复制一份，把 qdata_ani 的 `default_variant` 改成 `v1`，正常启动后看下拉的当前项和卡片的标签位置。
- 实际代码或机器指令证据：`order-check.f2.json` 的 `json_wrong_default_variant`：`combo_default_items` 的 qdata_ani 仍是「动物 V2 (QDATA_ANI_V2，推荐)」，`popover_default_tag_after_first_name: false`（标签在「动物 V1」后面）。`catalog-consistency.f2.json`：正常构建的数据目录里两者一致。
- 根本原因：标签和下拉框用了两个不同的默认版本来源，其中 JSON 的那个不受校验。
- 触发条件：数据目录里的 `model-info.json` 被改动，或者数据目录与程序不是同一个版本。正常构建不会出现。
- 实际影响：只影响说明卡片上的标记，不影响选择值和生成的固件。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。没有测试改动 JSON 的 `default_variant`。
- 修复建议：标签改用 `DEFAULT_SELECTION[cat_key]`，与下拉框同一个来源；或者在 `load_model_info()` 里校验 JSON 的 `default_variant` 等于注册表。
- 修复后需要增加的测试：改动 JSON 的 `default_variant` 之后，要么 `load_model_info()` 报错，要么标签仍然标在下拉框的默认项上。
- 验证状态：已验证。
- 结论置信度：高。

#### AUDIT-F-25

- 严重程度：P4
- 所属模块：快门声剪辑窗口的文件名显示
- 受影响文件：src/z8aio_gui/shutter_sound.py（第 1251 行、第 1372 到 1373 行、第 1600 到 1603 行）
- 受影响提交：32d7ef3（窗口尺寸固定）、d90ee05（加悬停提示）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：窗口宽度固定 760 像素。文件名标签没有自动换行，也没有省略号，文件名超过约 40 个汉字时文字被直接切掉，只能把鼠标停在标签上看悬停提示。第一轮窗口可以拖宽，现在不能。
- 独立核验过程：`06_window_sizes.f2.py` 载入一个 76 个汉字文件名的 WAV，量标签宽度和布局最小宽度。
- 实际代码或机器指令证据：`window-sizes.f2.json` 的 `shutter_dialog.long_name`：`minHint` 宽 1393 大于窗口宽 760，文件名标签宽 555（文字需要 1188），「总时长」标签仍在窗口内，`tooltip_equals_text: true`。
- 根本原因：固定宽度之后没有给可能超长的文字留显示办法，悬停提示是事后的补救。
- 触发条件：打开文件名很长的音频或视频。
- 实际影响：看不到完整的文件名。导出用的文件名在下面的输入框里，可以看也可以改。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能发现显示效果的问题。`test_async_load_shows_animated_spinner_and_blocks_second_import` 只断言悬停提示等于标签文字。
- 修复建议：文件名标签用 `QFontMetrics.elidedText()` 显示中间省略号，并保持悬停提示。
- 修复后需要增加的测试：长文件名时标签高度不超过一行、「总时长」标签仍在窗口内、悬停提示是完整文件名。
- 验证状态：已验证（Linux offscreen）。
- 结论置信度：高。

#### AUDIT-F-26

- 严重程度：P4
- 所属模块：配套工具的名称、相关测试断言
- 受影响文件：scripts/build_gui_data.py（第 10 行）、docs/release-user-guide.md（第 131 行）、tests/test_gui_app.py（第 2710、2713 行）、tests/test_gui_data.py（第 346、356 行）
- 受影响提交：440d5c8
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：440d5c8 把「后期 F LUT 包」改成「视频后期 F LUT 包」，界面和三份文档改了，有三处没有跟上。用户指南第 131 行的标题改了，同一行里的「65 阶后期 LUT 压缩包」没有改。`scripts/build_gui_data.py` 的模块说明仍写「一个后期 LUT 压缩包」（用户看不到）。`BASELINE.md` 第 9 行是 2026-12-15 的记录，设计文档规定历史条目不改，这一处是有意的。另外两处测试断言是子串判断（`"后期 F LUT 包" in ...`），改名后照样通过，不再能约束名称。
- 独立核验过程：`tool-rename-grep.f2.txt`。
- 实际代码或机器指令证据：`docs/release-user-guide.md:131:   - 视频后期 F LUT 包（NikonFirmwarePatch）：NikonFirmwarePatch 发布的 65 阶后期 LUT 压缩包，…`；`scripts/build_gui_data.py:10: 一个后期 LUT 压缩包和两个界面图标；`；`tests/test_gui_app.py:2713:    assert "后期 F LUT 包" in nfp.description`。
- 根本原因：改名按字面「后期 F LUT 包」搜索替换，漏掉了「后期 LUT 压缩包」的说法；旧断言用的是子串。
- 触发条件：阅读用户指南或模块说明。
- 实际影响：文档里同一个工具两种叫法。界面上的名称是一致的。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：`test_companion_tool_titles_use_the_video_post_name` 约束界面和组件说明；没有测试约束用户指南第 131 行。
- 修复建议：用户指南第 131 行改成「65 阶视频后期 LUT 压缩包」；`build_gui_data.py` 的说明一并改；两处子串断言改成新名的完整字符串。
- 修复后需要增加的测试：文档测试断言「视频后期 F LUT 包」和「视频后期 LUT 压缩包」，并断言不出现不带「视频」的「后期 F LUT 包」。
- 验证状态：已验证。
- 结论置信度：高。


### 13. 未验证事项

1. Windows 冻结程序上的一切运行时表现。本组的几何、焦点和事件实验都在 Linux 的 offscreen 平台上。具体没有验证的有：主窗口、帮助窗口、快门声窗口在 Windows 上的像素高度（AUDIT-F-20 依赖这个数值）；`Qt.Tool` 窗口显示时是否激活（AUDIT-F-22）；按下拉列表里某一行、拖动滚动条时鼠标离开卡片的时序；长文件名的截断位置。需要的条件是在 Windows 上运行 `scripts/build_gui_exe.ps1` 的产物并做界面操作。
2. 说明卡片的 2 倍图标在 150% 和 200% 缩放下的实际清晰度。offscreen 只验证了逻辑尺寸。
3. AUDIT-F-20 的工作区高度和标题栏高度是估算值（任务栏 40 或 48 像素，标题栏 31 像素），没有在真实屏幕上量过。
4. 帮助窗口每一条「待真机确认」应当改成什么，以维护者的核验记录为准。本组只对照了 `docs/manual-verification.md` 第九节和 README，没有核对真机测试的原始记录。
5. 快门声导出的对照只在 host 模式（系统 ffmpeg 8.0.1）下做。内嵌的 `ffmpeg.exe`（slim 模式）本轮没有重跑，理由是 `shutter_audio.py` 和 `ffmpeg.exe` 都没有改动。


### 14. 跨模块依赖

1. 文档组（H 组第二轮）：AUDIT-F-21（帮助窗口文字与核验记录不一致）和 AUDIT-F-26（工具改名残留）同时涉及文档和界面文字，两组的结论需要合并。README 第 58、59 行已经写了真机结论，帮助窗口没有跟上是界面侧的问题。
2. 模型组（D 组第二轮）：AUDIT-F-24（「默认」标签的来源）与模型目录的校验范围有关；AUDIT-F-05（同 AUDIT-D-05）仍未修复。
3. 构建发布组（E 组第二轮）：`build/audit-r2-gui-data` 是该组在后台构建的，本组只做核对。重新打包的 exe 如果还没有包含 47ae8cc 的界面改动，需要该组确认。
4. 测试组（G 组第二轮）：AUDIT-G-20、AUDIT-G-21、AUDIT-G-22 写在 `docs/review/audit-tests.md` 第二轮的 F2 小节，内容与本报告第 8 节相同。
5. 主审计组：AUDIT-F-20 的严重程度请复核。本组按「常见笔记本分辨率下有功能入口鼠标点不到」给 P2，证据只在 offscreen 上取得；如果 Windows 上的实测高度明显更小，可以降为 P3。AUDIT-F-22 在 Windows 上的表现需要实测后决定是否保留。


### 15. 证据文件

全部在 `docs/review/audit-evidence/`，文件名带 `.f2`。实验脚本的工作副本在 `build/audit-exp-f2/`。

| 文件 | 内容 |
|---|---|
| `00_copy_evidence.f2.sh` | 证据复制脚本，含文件对应表 |
| `01_catalog.f2.py`，`catalog-consistency.f2.json`，`catalog-consistency.f2.tsv` | 模型目录与注册表、两份 `model-info.json` 的逐项比较；22 个变体的键、名称、默认标记、文件哈希 |
| `13_order_check.f2.py`，`order-check.f2.json` | 顺序表校验的 4 种报错输入和 JSON 被改动的 4 种输入，启动后的界面表现 |
| `02_model_selection.f2.py`，`model-selection-pytest.f2.log` | 第一轮 64 项模型选择测试加本轮 15 项，共 79 项的日志 |
| `03_real_build.f2.py`，`real-build.f2.json` | 点开下拉列表选变体后的 5 次真实生成 |
| `04_probe_dpi.f2.py` | offscreen 平台上 `QT_FONT_DPI`、`QT_SCALE_FACTOR` 对逻辑尺寸的影响 |
| `05_probe_sizes.f2.py`，`window-sizes-main-r1.f2.json`，`window-sizes-main-r2.f2.json` | 主窗口和帮助窗口在 bb910332 与 47ae8cc 的尺寸对比 |
| `06_window_sizes.f2.py`，`window-sizes.f2.json` | 四个窗口各状态的尺寸、越界控件、被裁切标签；下拉列表宽度；长文件名 |
| `07_window_shrink.f2.py`，`window-shrink.f2.json` | 固定尺寸比内容小时的裁切情况（对应未检出的变异 F2-M25、M26、M28） |
| `08_main_window_rows.f2.py`，`main-window-rows.f2.json` | 主窗口里各控件的纵向位置和常见屏幕工作区的对照 |
| `09a_tools_page.f2.py`，`09b_tools_resize.f2.py`，`tools-page.f2.json`，`tools-resize-r1.f2.json`，`tools-resize-r2.f2.json` | 配套工具页滚动到底后各卡片的位置；两个版本上窗口能否缩小 |
| `10_popover.f2.py`，`popover.f2.json`，`popover-scale-1.5.f2.json`，`popover-scale-2.f2.json` | 说明卡片 84 个几何情形、18 个位置情形、悬停时间、点击焦点、主题、折叠、回退、问号按钮隐藏、生命周期 |
| `11_popover_focus.f2.py`，`popover-focus.f2.log` | 悬停显示前后活动窗口和键盘焦点的 13 步记录 |
| `12_popover_theme_pixels.f2.py` | 说明卡片在浅色、深色、切回浅色时的像素颜色统计 |
| `14_qss_names.f2.py`，`qss-names.f2.txt` | 本轮新增的样式表规则与 objectName、动态属性的对应 |
| `15_combo_popup.f2.py` | 下拉列表弹出宽度的探针 |
| `16_round1_status.f2.sh`，`round1-status-grep.f2.txt` | 第一轮 13 条问题和 AUDIT-D-05 在 47ae8cc 上的代码核对 |
| `tool-rename-grep.f2.txt` | 工具改名的同步核对 |
| `20_shutter_export.f2.py`，`shutter-export.f2.json` | 14 个边界输入经快门声窗口导出的结果 |
| `30_mutate.f2.py`，`31_mutants_def.f2.py`，`32_whereami.f2.py` | 变异驱动、44 项变异定义、导入位置核对插件 |
| `mutation-matrix.f2.tsv`，`mutation-matrix.f2.json`，`mutation.f2.log` | 变异矩阵（43 个变异加 1 项导入核对）和每个变异的摘要日志；完整 pytest 输出在 `build/audit-exp-f2/mut/<编号>.log` |
| `gui-data-hashes-r1.f2.txt`，`gui-data-hashes-r2.f2.txt`，`gui-data-hashes-own-build.f2.txt` | 第一轮数据目录、主审计组的第二轮数据目录、本组自己重建的第二轮数据目录，各 43 个文件的哈希 |
| `gui-prepare-stage.f2.json`，`gui-prepare-stage.f2.files.txt`，`gui-prepare-stage.f2.hashes` | `--prepare-stage` 在 WSL 的运行结果 |
| `baseline-gui.f2.log` | 本组在 47ae8cc 上的 GUI 测试基线（254 项） |
| `registry.f2.tsv` | 固件地址登记表（只有表头） |

