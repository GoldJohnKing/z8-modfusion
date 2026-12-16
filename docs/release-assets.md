# Release 资产清单（v1.1.0，补丁式发布）

本文是 GitHub Release 的资产准备清单：每个文件的用途、来源、大小、
SHA-256 与分发许可状态。发布执行时按「组装步骤」操作，产物哈希以组装
输出为准。本文不创建 Release，只做发布准备。

发布版本一致性约束分两条来源：Release 标签为 `v1.1.0/05.01p1`（GUI 工具
版本与固件身份的复合形式），命令行套件名跟 GUI 工具版本
（`z8-modfusion-kit-v1.1.0.zip`）；发布说明、
`release-manifest.json`、脚本内版本信息与产物文件名同源于固件冻结值
（固件身份 `05.01.p1`，对外版本 5.01，默认推荐组合 Build ID `0xF9CAEA98`，基础补丁 Build ID `0x97D1176C`，见 [BASELINE.md](../BASELINE.md)）。
固件版本号是内嵌内容线，在发布说明中单独写明。

当前状态（2026-12-16 更新，V71.7-r32 底座并加入自动模式对象分类模型）：05.01.p1 以 fenestra-z8 V71.7-r32 为底座，相机「固件版本」页显示 `05.01`（内部身份 `05.01.p1`）。版本号、升级包名与补丁名都和上一冻结（Build ID `0x3F36A3C0`，r31 底座；以及 r32 底座首版 `0x81EF5A99`）相同，各版靠 Build ID 与 SHA-256 区分。基础补丁保持 r32 冻结值（1,951,745 B，不含 7 类对焦优化模型），GUI 与命令行套件携带 15 个修改版模型（5 类主体识别与 2 类自动模式对象分类），并通过 `model-combinations.json` 预置全部 1920 种组合的强校验哈希。默认推荐组合为 `700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2`（鸟类默认 `PCNNP744_V4`，自动模式动物和车辆默认 V2），Build ID 为 `0xF9CAEA98`。`release-manifest.json` 的 `device_verified` 已于 2026-12-16 改为 `true`。本版已通过 z8-qemu 自动化冒烟（V1 到 V3c）与交互核验，并由用户于 2026-12-15 在真机上按阶段确认后签收。这次验证不是严谨的全覆盖测试，没有逐项结论，已知问题见 `README.md` 的「已知限制」。问号说明卡片只显示文字，不打包对比图；此前的 v1.1.0 曾多次重建，换 r32 底座后需要随新的模型、清单和界面改动重新构建，桌面双击人工验收待做。

发布形态（2026-12-11 维护者决定）：只分发预编译补丁，不分发任何携带原厂固件内容的二进制。补丁的 copy/data 记录设计使原厂内容不出现在补丁中（≥16 字节的原厂子串一律编码为「从用户原厂文件复制」的指令）。用户自备官方 C 3.11 原厂包，在本地应用补丁生成升级包。

## 一、推荐资产

| 资产名称 | 格式 | 大小 | SHA-256 | 用途 | 是否公开分发 |
|---|---|---:|---|---|---|
| `z8-modfusion-gui-v1.1.0-win64.exe` | exe | 待 Windows 侧随新清单重建后填入（见 [gui-exe-build.md](analysis/gui-exe-build.md)） | 待 Windows 侧随新清单重建后填入（现有的 v1.1.0 构建都内嵌旧版补丁与 9 个模型，程序哈希见 [gui-exe-build.md](analysis/gui-exe-build.md)） | 普通用户推荐的 Windows 图形界面程序：内嵌预编译基础补丁、15 个修改版模型、1920 组合校验表和许可文本；问号说明卡片只显示文字，不包含图片；生成后会在输出目录建一个空的 `FENESTRA` 目录，界面用 PySide6，Nuitka 打包成单文件 | 是（不含原厂内容） |
| `z8-modfusion-kit-v1.1.0.zip` | zip | 组装时生成 | 组装时生成 | 高级用户备用的命令行固件生成套件：脚本 + 基础补丁 + 15 个修改版模型 + `model-combinations.json` + vendor 封包代码 + manifest | 是（补丁不含原厂内容） |
| `Z_8_AIO_0501p1.patch` | bin | 1,951,745 B | `f17853cdc46d1523f9318b3e477b743bb4d0b1d712618399bb80f0ce9ae7035e` | 预编译基础补丁（不含 7 类对焦优化模型，套件内已附带；单独资产供重新下载） | 是 |
| `model-combinations.json` | json | 647,495 B | `69f42cb32f3d86cd877ca179a61685616d0af0ecd689b29cd2f5ea69351a6e60` | 全部 1920 种对焦优化模型组合（5 类主体识别 + 2 类对象分类）的 Build ID、合成 MAIN 与升级包 SHA-256 预置映射表 | 是 |
| `SHA256SUMS.txt` | 文本 | 组装时生成 | 无 | 全部资产的 SHA-256 清单 | 是 |
| `Z_8_AIO_0501p1.bin` | bin | 99,099,685 B | `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e` | 默认推荐模型组合本地生成的最终升级包（冻结校验目标） | 否：携带原厂内容，不作为资产分发 |

不提供直接下载的最终升级包 `Z_8_AIO_0501p1.bin`：它携带原厂固件内容
（四个原厂模块与大部分原厂 MAIN 字节），分发它就回到补丁式发布要
规避的问题。用户按指南自行生成并验证。

## 二、文件归类

| 类别 | 文件 | 说明 |
|---|---|---|
| 套件自带 | `scripts/release_firmware.py`、`src/z8aio/{__init__,identity,envelope,release}.py`、`refs/z8-card-wav/` vendor 子集、`release-manifest.json`、`README.txt`、`inputs/README.txt` | 生成与验证工具本体。套件布局与仓库一致；套件内入口是 `python scripts/release_firmware.py`（`uv run z8aio` 入口只在仓库开发环境可用） |
| 套件自带 | `refs/z8-card-wav/` vendor 子集：`z8cardwav/{__init__,builder,envelope,stack}.py`、`resources/input.json`、`LICENSE`、`NOTICE.md`、`source-manifest.json`、`z8cardwav/{LICENSE,NOTICE,source-provenance.json}` | 上游 GPL-3.0-only 代码原样复制，不修改。`builder.py` 仅因 `stack.py` 模块级导入而包含，其功能不被调用；组装时逐文件对照上游 `source-manifest.json` 核对哈希 |
| 套件自带 | `inputs/Z_8_AIO_0501p1.patch` | 预编译补丁（copy/data 记录，二进制流 + zlib） |
| 图形界面程序自带 | `src/z8aio_gui/`（界面、流程接线、资源定位）、`src/z8aio/{__init__,identity,envelope,release}.py`、`refs/z8-card-wav/` vendor 子集（`z8cardwav` 封包代码与 `resources/input.json`）、`assets/app.ico`、`assets/github.svg`、`assets/help.svg`、PySide6-Essentials 6.12.1 运行时（DLL 与插件清单见 `docs/analysis/gui-exe-build.md` 第四节）、本项目用 LLVM-MinGW 精简构建的 Windows 版 FFmpeg 9.0.2 可执行文件（`z8aio_gui_data/ffmpeg.exe`；源码环境使用系统 PATH 中的 ffmpeg）、与套件相同的补丁、15 个修改版模型与 `model-combinations.json`、两份配套工具离线网页（`tools/Nikon-Slot-Manager.html` 与 `tools/LUT-to-NP3.html`）、NikonFirmwarePatch 视频后期 F LUT 包（`tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip`）、三份内嵌字体（正文 `SarasaUiSC-Regular.ttf`、`SarasaUiSC-Bold.ttf` 与等宽 `CascadiaMono-Regular.ttf`）、十六份许可与声明文本（含 AGPL-3.0、LGPLv3、LGPL-2.1、GPLv3、MIT 与 SIL OFL 1.1 正文） | 由 `scripts/build_gui_exe.ps1` 经白名单暂存打包，数据目录白名单总数为 43 个文件。补丁、用户侧模块和封包代码都与套件里的同一份。内嵌的精简 FFmpeg 9.0.2 由 `scripts/build_ffmpeg_slim.py` 按固定源码 SHA-256 和 LLVM-MinGW 工具链构建，`assets/FFmpeg-NOTICE.md` 记录源码和工具链来源，完整配置参数与产物校验值写入 `build/ffmpeg-slim/manifest.json`。2026-12-12 帮助窗口改版与字体嵌入后内嵌许可扩到十二份；2026-12-14 嵌入两份配套工具离线网页并补充 `nikon-slot-manager-LICENSE` 后白名单从 36 增至 39；2026-12-15 嵌入 NikonFirmwarePatch 视频后期 F LUT 包后增至 40；2026-12-15 集成内嵌 FFmpeg 9.0.2 后曾增至 43；移除 imageio-ffmpeg 封装并加入 Cascadia Mono 字体及许可后调整为 44；2026-12-15 加入 6 个 QData 模型并移除 7 张对比图后调整为 43。十六份原文都在帮助窗口的许可弹窗里查看 |
| 用户自取 | `Z_8_0311.bin`（99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`） | 用户自行取得（必须恰好 C 3.11）。原厂固件不得随本项目分发；它既是封包骨架也是补丁基底，工具会按哈希与结构双重校验 |
| 绝不分发 | `Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`、`build/inputs/key.json`、`build/inputs/stock_main.bi`、`build/aio/main.main`、`build/` 全部中间产物、卡镜像 | 密钥恢复与开发流水线专用；用户流程不需要 |

补丁构成实测（2026-12-15 拆分基础补丁重测，随 V71.7-r32 底座重冻结的
05.01.p1 生成，补丁 `f17853cd…`）：基础补丁（不含 7 类对焦优化模型）共 495,667 条记录，data 记录
携带新字节合计 2,309,903 B，copy 复制指令合计 95,034 B。泄漏保障共三道：构造（copy
指令化 ≥16 字节原厂子串）、生成器自检（`render_patch` 调 `stock_leak_stats`，
命中即拒绝生成并写入补丁头的 `stock_leak_check` 字段；本次生成实测 0 段）、
自动化测试（对真实补丁断言零泄漏段）。data 记录中 ≥16 字节的原厂子串为零（对 C 3.11
stock MAIN，构造保证 + 生成器自检 + 自动化测试三重确认）。2026-12-15
按 `stock_leak_stats` 相同的连续窗口合并规则，对本次补丁全部 data 记录
（2,309,903 B）对照 C 3.11 stock MAIN 完成重测。结果显示 16 字节重合为
0 段 / 0 B，12 字节 gram 残留为 3,701 段 / 49,827 B（占 data 总字节 2.16%），
8 字节 gram 残留为 18,872 段 / 191,836 B（占 data 总字节 8.30%）。这些残留
都是小于 16 字节短片段的巧合命中。测量方法先用 r31 底座的上一份补丁
（`9af6501d…`）复核，12/8 字节残留与 2026-12-14 的记录逐项相同，再用于本次补丁。
r31 底座时期对拆分前的合并补丁（含 5 段模型，7,420,825 B，`53cd67e5…`）实测过，
12/8 字节残留与拆分后的基础补丁逐项相同（模型字节对 stock 无命中），记录数与 data 字节相应更大；
r32 的合并补丁没有重测这一项。同一方法对 05.00.p1 补丁复算，得到
3,538 段 / 47,449 B 与 19,087 段 / 192,467 B，和 2026-12-12 的记录逐项一致。

对照范围如实说明（2026-12-11 溯源，已解除发布阻挡）：上述
「≥16 字节原厂子串为零」的对照物是 C 3.11 stock MAIN。本机
`z8-qemu/.local/firmware/` 下的 `MAIN_0447n1.bi`、`MAIN_0448p0.bi`
经溯源确认为作者实验构建（fenestra-z8 from-stock 构建器以
04.47.n1 / 04.48.p0 版本号产出的早期实验，非 Nikon 原厂）：身份
串遵循项目家系命名（NN.NN.tag，与 spaf 04.47.l1、card-wav
04.23.w0、fenestra 04.06.p0 同族）；Build ID 为零（未盖章）；
96.5% / 98.1% 的改动区间与 fenestra r17 底座重合；Nikon 无任何
公开 Z8 固件使用 04.xx 编号。补丁 data 记录与它们的 ≥16 字节
重合反映的是同一 fenestra/NFP 构建器
谱系的共同内容，不存在「无法从 C 3.11 复制的 Nikon 原厂代码」。
2026-12-15 实测，本版 05.01.p1 补丁（`f17853cd…`）的这一项重合是 126,070 / 141,848 B。
同一方法对 05.00.p1 补丁复算得到 129,013 / 144,791 B，和当时的记录一致。

V71.7-r31 起不再需要 FENESTRA 存储卡文件（V71.7-r32 沿用）。存储卡根目录有一个空的 `FENESTRA`
目录就能启用扩展功能。用户用电脑手动建这个目录，或者在相机「设定菜单」
第 0 行里创建。

动态 Zf 颗粒功能需要用户自备 `ZF_GRAIN.BIN`，本项目不分发这个文件。目前
没有公开的 `ZF_GRAIN.BIN` 获取方法和途径，所以这项功能没有真机验证结论。

## 三、许可与分发注意

| 组件 | 许可证 | 对发布的影响 |
|---|---|---|
| `refs/z8-card-wav` vendor 子集 | GPL-3.0-only（整体；个别文件 GPL-3.0-or-later） | 套件包含其代码，套件作为组合作品须保持 GPL-3.0 相容分发；原样复制并保留 LICENSE、NOTICE 与逐文件来源声明，不得换成更宽松许可 |
| 预编译补丁中的修改字节 | 多来源混合 | 基础补丁的 data 记录不含 7 类对焦优化模型权重；这些权重作为独立文件放在套件和 GUI 数据目录（见「对焦优化模型权重」行）。data 记录的新字节是各层修改代码的机器码片段：NFP v0.5.1 与 z8-card-wav v0.1.1 单元（GPL-3.0-only）、spaf v36-lite（GPL-3.0）、fenestra-z8 r32 贡献（CC BY-NC-SA 4.0）和本项目自有代码。对 C 3.11 的 ≥16 字节原厂子串为零（构造、生成器自检、自动化测试三重确认，见「补丁构成实测」）；GPL 部分对应源码公开可得（上游仓库的固定提交见 BASELINE.md 和本仓库）；fenestra 片段按 NC 条款须非商业分发、署名、保持其许可（免费 GitHub Release 满足）；fenestra `EXCEPTIONS.md` 的商业摄影豁免不覆盖销售软件或有偿刷机、激活或更新服务 |
| 图形界面程序用的 Qt 和 PySide6 | LGPLv3 | 程序动态链接 Qt 和 PySide6。单文件 exe 启动时把 Qt 动态库解压到临时目录。随程序带 LGPLv3 和 GPLv3 正文（`assets/LICENSE-LGPL-3.0.txt`、`assets/LICENSE-GPL-3.0.txt`），帮助窗口里写明并给出 Qt 和 PySide6 的源码地址。本项目公开完整源码和构建脚本（含 `-Mode standalone` 目录形态），用户可用自行编译的 Qt 或 PySide6 替换后重新构建，也可以直接从源码运行，满足 LGPLv3 第 4 节要求。与项目的 AGPL-3.0 相容 |
| 音频解码内嵌精简 FFmpeg（本项目用 FFmpeg 9.0.2 源码与 LLVM-MinGW 20261202 工具链构建，源码 SHA-256 `8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e`；源码和工具链来源见 `assets/FFmpeg-NOTICE.md`，完整配置与产物校验值见 `build/ffmpeg-slim/manifest.json`） | FFmpeg 为 LGPL-2.1-or-later | 随图形界面程序原样分发未修改的 FFmpeg 源码构建产物，启用 GPL 组件、外部编码库、视频解码、网络和硬件加速均为否。构建脚本为 `scripts/build_ffmpeg_slim.py`，构建步骤嵌入 `scripts/build_gui_exe.ps1`，通过项目 `tools/mingw-w64/` 中的 LLVM-MinGW 交叉编译。随程序内嵌 `assets/LICENSE-LGPL-2.1.txt`（暂存为 `LGPL-2.1.txt`）和 `assets/FFmpeg-NOTICE.md`，并在帮助窗口「组件与许可」中展示。与项目 AGPL-3.0 相容 |
| 界面按钮矢量图标（`assets/github.svg`、`assets/help.svg`） | Primer Octicons 的 `mark-github-16` 与 `question-16`，MIT；GitHub 标志本身是 GitHub 的商标 | `github.svg` 只用来链接到本项目仓库且不改形；`help.svg` 用于打开帮助窗口 |
| 内嵌正文界面字体（`SarasaUiSC-Regular.ttf`、`SarasaUiSC-Bold.ttf`，来自 `be5invis/Sarasa-Gothic` v1.0.44） | SIL OFL 1.1 | 随单文件 exe 分发并附带 `assets/LICENSE-Sarasa-OFL-1.1.txt` 正文，在帮助窗口「组件与许可」中展示；未加载时回退微软雅黑 UI |
| 内嵌等宽字体（`CascadiaMono-Regular.ttf`，来自 `microsoft/cascadia-code` v2407.24，字体二进制存放在 gitignored 的 `build/inputs/fonts/`） | SIL OFL 1.1 | 随单文件 exe 分发并附带 `assets/LICENSE-CascadiaMono-OFL-1.1.txt` 正文，在帮助窗口「组件与许可」中展示；帮助页代码和许可正文始终使用该字体，不声明系统回退 |
| 配套工具 Nikon Slot Manager（`refs/nikon-slot-manager`，内嵌 `tools/Nikon-Slot-Manager.html`） | MIT（版权归 YCX81，2026。文件内另含第三方 MIT 许可区块） | 随图形界面程序原样离线分发，构建期校验大小与 SHA-256。随程序内嵌 `refs/nikon-slot-manager/LICENSE`（暂存为 `nikon-slot-manager-LICENSE`），并在帮助窗口「组件与许可」中展示。与项目 AGPL-3.0 相容 |
| 配套工具 LUT → NP3（`refs/lut-to-np3`，内嵌 `tools/LUT-to-NP3.html`） | 无许可授予（来源仓库 YCX81/lut-to-np3 没有 LICENSE 文件。项目自身代码未声明许可，仅内嵌第三方 MIT 许可与预设） | 随图形界面程序原样离线分发，采用与 `expeed7-models` 一致的无许可嵌入方式。帮助窗口保留署名、说明和仓库链接，不提供许可按钮。发布前须获得来源仓库权利人明确许可，或由维护者显式接受再分发风险 |
| 配套工具视频后期 F LUT 包（NikonFirmwarePatch release v0.5.1 的资产 `NikonFirmwarePatch-v0.5.1-F-LUT.zip`，1,586,899 字节，SHA-256 `a88ecb13365f6c16b777d755e80a4ce7e1dcd8ee0de2351329a5afdb005eed92`，内嵌为 `tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip`） | GPL-3.0-only | 随图形界面程序原样再分发，不修改。压缩包自带 LICENSE 与 NOTICE.md。构建期校验大小与 SHA-256。与项目 AGPL-3.0 相容 |
| 在线工具色彩图鉴（Chroma Atlas） | 不适用（图形界面程序只内嵌它的网址，不内嵌它的任何内容） | 点击「打开」后由系统默认浏览器打开在线网页，需要联网。程序不分发该工具的页面、数据或文件 |
| 本项目自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts/`、`tests/` 等） | AGPL-3.0（2026-12-11 选定，见根目录 LICENSE） | 不覆盖子模块（各自保留原许可）与固件产物 |
| 对焦优化模型权重（expeed7-models，作为独立文件随套件和 GUI 数据目录分发） | 无许可授予（该仓库无 LICENSE；权重派生自 Nikon 固件数据；来源仓库 YCX81/expeed7-models，其中 CAL 校准文件由贡献者 RdWing 提交） | 分发独立模型文件即再分发该等派生数据；发布前须获得来源仓库权利人明确许可或由维护者显式接受风险（见下方决策记录）；固定版本见 BASELINE.md，PCNNP 文件哈希见 docs/analysis/pcnnp-r17.md 与 src/z8aio/pcnnp.py，QData 文件哈希见 src/z8aio/qdata.py |
| `Z_8_0311.bin` | Nikon 版权 | 不分发，用户自备 |
| spaf 子模块 `data/` | 上游 NOTICE 警告含 Nikon 衍生短字节序列 | 本发布不包含该目录；spaf 进入补丁的字节若为原厂子串会被 copy 指令化 |

补丁内 GPL 与 CC BY-NC-SA 片段共存于同一文件：GPL 家族禁止对分发
施加进一步限制，而 NC 恰是一种进一步限制，严格意义上两者无法同时
满足于「同一组合作品」的定性。本项目以「各片段保持各自许可、整包
非商业分发、全文署名、GPL 源码可得」执行，并把该定性问题如实列为
人工确认 1 的评估内容。

维护者决策记录（2026-12-11，主体识别模型权重）：主线烘焙方案已由维护者知悉并接受，p1 的预编译补丁 data 记录携带 expeed7-models 权重字节（700、740、754 由 YCX81 提供，两个 CAL 文件由贡献者 RdWing 提供，换权差异约 4.5 MB），分发 p1 补丁即再分发这些派生自厂方固件数据的权重。当时决定 p0 与 p1 的对外发布统一延后，换权探针的引导冒烟结果仅作内部记录（docs/analysis/pcnnp-r17.md），不对外引用。当时列出的 p1 发布前置项包括权利人条目入档、真机验证状态声明和 12/8 字节级 gram 残留重测。
2026-12-12 状态更新：04.06.p1 和五类主体识别模型完成了真机验证，当时的发布说明与 README 按这个结论表述。其他发布决定不因真机验证完成而自动改变。
2026-12-13 状态更新：底座换成 V71.7-r31 之后，05.01.p1（0x1F84ADA1）已于 2026-12-13 完成 z8-qemu 核验与真机分阶段验证 D1 到 D7（含五类主体识别模型在 D4 的实拍验证与自定义快门音在 D5 的验证），`release-manifest.json` 的 `device_verified` 已更新为 `true`。关于模型权重再分发许可的发布决定不因真机验证完成而自动改变。后续如 YCX81 作出明确许可声明，以新声明为准。
2026-12-15 状态更新：底座换成 V71.7-r32 之后，05.01.p1 重冻结为 Build ID `0x81EF5A99`（基础 `0x97D1176C`），版本号不变。`release-manifest.json` 的 `device_verified` 已按重冻结先例置回 `false`，本版通过 z8-qemu 自动化冒烟，真机验证待做（D1 到 D8）。r31 底座的 `0x3F36A3C0` 没有做完的两项复验并入本次 D5 与 D7。补丁里的 fenestra 片段来自 r32 底座，许可仍是 CC BY-NC-SA 4.0，署名与源码对应的做法不变。

2026-12-15 状态更新（自动模式对象分类模型）：在 V71.7-r32 底座之上加入 QData Animal 与 QData Vehicle 两类模型（共 6 个修改版文件），切换为 15 个模型和 1920 组合映射表，默认推荐组合 Build ID 变为 `0xF9CAEA98`（基础仍为 `0x97D1176C`）。基础补丁字节与 r32 冻结相同。`device_verified` 保持 `false`，z8-qemu 冒烟与真机验证待做。问号说明卡片只显示文字，不打包对比图。

2026-12-16 状态更新：`0xF9CAEA98` 已通过 z8-qemu 自动化冒烟（V1、V2、V3、V3b、V3c，V4 与 V5 固定巡检没有在这个冻结上执行）与交互核验（V5 到 V10、会话乙、会话丙），并由用户于 2026-12-15 在 Nikon Z8 真机上按阶段确认后签收（D1 到 D8 与两类自动模式对象分类模型）。这次验证不是严谨的全覆盖测试，没有逐项结论，D8 场景 4 未通过，已知问题见 `README.md` 的「已知限制」。`release-manifest.json` 的 `device_verified` 已改为 `true`。Windows 图形界面程序的界面核验仍待做。

## 四、发布前人工确认清单

发布前必须逐项确认，本文不代替这些决定：

1. 补丁分发的许可评估（2026-12-11 维护者已决定分发补丁，本项
   落实执行细节）。补丁对 C 3.11 的 ≥16 字节原厂子串为零（构造、
   生成器自检、自动化测试三重确认，见「补丁构成实测」小节），Nikon
   版权问题已从设计上消除。剩余评估点：GPL 片段的源码对应（BASELINE.md 的固定提交 +
   本仓库，建议 Release 说明中逐项列明来源与许可）；fenestra 片段的
   NC/署名/相同方式共享义务（Release 说明署名 fenestra-z8 与上游
   链）；上表所述 GPL 与 NC 同文件共存的定性问题由维护者确认接受；
   「对照范围如实说明」小节所述 04.47/04.48 镜像来源的核实。不提供
   `main.main` 与最终升级包 `Z_8_AIO_0501p1.bin` 的直接下载
   （它们携带原厂内容，分发即回到补丁式发布要规避的问题）。
2. 项目 LICENSE：已选定 AGPL-3.0（2026-12-11，维护者确认）。
   根目录已放置 `LICENSE`（GNU Affero General Public License v3）。
   覆盖范围：仓库自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts/`、`tests/`、
   `rules/`、`docs/`、`tools-src/`）。不覆盖各子模块（保留
   各自许可：z8-card-wav GPL-3.0-only、fenestra-z8 CC BY-NC-SA
   4.0、spaf GPL-3.0、NFP GPL-3.0-only、nikon-fw-key-tool GPL-3.0、
   z8-qemu GPL-2.0-or-later）、原厂固件、构建产物。AGPLv3 §13
   第二段允许把 AGPL 作品与 GPLv3 作品合并为单一组合作品并分发，
   因此与套件内 vendored z8cardwav 代码相容。
3. Release 标签与一致性。标签为 `v1.1.0/05.01p1`（工具版本与固件身份的
   复合形式），命令行套件名跟 GUI 工具版本；发布说明、`release-manifest.json`、
   脚本内版本与产物文件名同源于固件冻结值（固件身份 05.01.p1），后者作为内嵌
   内容线在发布说明中单独写明。
4. z8-qemu 子模块的提交未推送（维护者确认暂不推送）。`z8-qemu`
   固定在本地分支 `feature/experimental-grown-main` 尖端（`ac94090`），
   未推送到 GitHub。全新克隆的开发者无法完整复现开发构建（用户套件
   不受影响，套件不含 z8-qemu）。推送时机由维护者另行决定。
5. Nikon 官方下载途径，已裁决（2026-12-11，维护者）：接受现状。官方
   C 3.11 页面疑似下线（NikonFirmwarePatch issue #11 记录 2026-10-29 起
   各语言版本 404，当前主推 C 3.12），用户自行通过可信渠道取得恰好的
   C 3.11 原包；工具按 SHA-256 与包结构双重校验，仅接受 C 3.11，任何
   其他版本被拒绝。发布说明如实写明官方页面下线事实与「必须恰好
   C 3.11」的约束。本项不再是发布阻挡项。
6. 对焦优化模型权重的再分发许可（待办，04.06.p1 起引入）。当前套件和
   GUI 数据目录携带 15 个 expeed7-models 修改版模型文件（5 类主体识别与
   2 类自动模式对象分类；CAL 文件由贡献者 RdWing 提供）：发布前须获得
   来源仓库权利人明确许可，或由维护者显式接受再分发风险（见第三节
   维护者决策记录）。
7. 真机验证声明（当前默认组合冻结为 `0xF9CAEA98`，2026-12-15 用户真机验证签收）。基线 `0x1F84ADA1` 已于 2026-12-13 通过 z8-qemu 全项与真机 D1 到 D7（含 D4 五类主体识别模型与 D5 自定义快门音 V7）；`0x35236C7C` 于 2026-12-14 通过 z8-qemu 人工核验与真机复验。这两个结论都只对 r31 底座的构建有效。2026-12-15 换 r32 底座重冻结为 `0x81EF5A99` 时通过 z8-qemu 自动化冒烟；加入 QData 模型后的 `0xF9CAEA98` 已通过 z8-qemu 自动化冒烟（V1 到 V3c）与模拟器交互核验，并由用户于 2026-12-15 在真机上按阶段确认后签收（D1 到 D8，含从 `0x3F36A3C0` 并入的扩展拍摄菜单库开关持久化回归项与连拍快门声回归项；不是严谨的全覆盖测试）。`release-manifest.json` 的 `device_verified` 已于 2026-12-16 更新为 `true`。
8. 12/8 字节级 gram 残留重测（已完成，2026-12-15 随 `0x81EF5A99` 重测）。已按
   `stock_leak_stats` 相同的连续窗口合并规则，对本次拆分基础补丁全部 data 记录
   （2,309,903 B）对照 C 3.11 stock MAIN 完成重测。16 字节重合为 0 段 / 0 B，
   12 字节残留为 3,701 段 / 49,827 B，8 字节残留为 18,872 段 / 191,836 B
   （详见「补丁构成实测」）。本项不再属于发布待办。
9. 套件组装（待随新的清单和 15 个模型重建）。`_kit_readme` 模板的真机验证表述由清单的 `device_verified`（2026-12-16 起为 `true`）控制；需按第五节步骤用新清单、`model-combinations.json` 与 15 个模型重新组装并校验。
10. GUI 程序重新构建与验收（待随新的模型、清单和界面改动重建）。
    当前源码已改用「自定义对焦优化模型」标题和两组模型布局，问号说明卡片只显示文字，数据目录不再打包对比图。Windows GUI 可执行文件需重新构建并完成 `--verify-bundle --stock` 自检；默认推荐组合目标哈希为 `1abff5b6`（Build ID `0xF9CAEA98`）。

## 五、组装步骤（发布执行时照做）

前置：本仓库处于要发布的提交上，子模块 `refs/z8-card-wav` 已检出，
`build/aio/main.main` 为冻结版本（SHA-256 与 `release-manifest.json`
一致），`build/inputs/stock_main.bi` 为基准版本（2b43a31c…）。

第一步，生成预编译补丁（本机约 40 秒，含应用自检）：

```sh
uv run python scripts/build_release_patch.py
```

脚本打印补丁的 size 与 sha256；若与 `release-manifest.json` 不一致，
先更新 manifest 并提交，再继续。

第二步，组装套件目录（含补丁、vendor 子集、脚本、manifest）：

```sh
uv run python scripts/build_release_kit.py build/z8-modfusion-kit-v1.1.0
```

脚本会逐文件对照上游 `source-manifest.json` 核对 vendor 文件哈希、
校验复制一致性，附带 `inputs/Z_8_AIO_0501p1.patch`，并在
`build/z8-modfusion-kit-v1.1.0/` 生成 `SHA256SUMS.txt`（覆盖套件内全部文件）。

第三步，从 `build/z8-modfusion-kit-v1.1.0` 生成 zip（带顶层目录，Linux 示例）：

```sh
cd build && zip -qr z8-modfusion-kit-v1.1.0.zip z8-modfusion-kit-v1.1.0
```

Windows（PowerShell，在 `build` 内）：

```powershell
Compress-Archive -Path z8-modfusion-kit-v1.1.0 -DestinationPath z8-modfusion-kit-v1.1.0.zip
```

第四步，构建图形界面程序（在 Windows 上做）：

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本打印产物的大小和 SHA-256。把 `build/gui/` 里的 exe 复制到本地
临时目录，运行 `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <报告路径> --stock <Z_8_0311.bin 的路径>`，
确认报告里资源、界面、z8cardwav、生成四项都是 PASS（带 `--stock` 会用
编译后的程序把生成流程真跑一遍，核对输出的 SHA-256）。构建细节见
[docs/analysis/gui-exe-build.md](analysis/gui-exe-build.md)。

第五步，为全部资产生成 `SHA256SUMS.txt` 并人工核对每个值与
`release-manifest.json`、上表一致。

第六步，创建 Release：标签 `v1.1.0/05.01p1`，发布说明引用
[docs/release-user-guide.md](release-user-guide.md) 与
[BASELINE.md](../BASELINE.md)，上传上述资产（不含 `main.main` 与最终
升级包）。发布说明中的哈希以 `SHA256SUMS.txt` 为准，并按人工确认 1
列明补丁片段的来源与许可。
