# Release 资产清单（v1.1.0，补丁式发布）

本文是 GitHub Release 的资产准备清单：每个文件的用途、来源、大小、SHA-256 与分发许可状态。发布执行时按「组装步骤」操作，产物哈希以组装输出为准。本文不创建 Release，只做发布准备。

发布版本一致性约束分两条来源：Release 标签为 `v1.1.0/05.01p1`（GUI 工具版本与固件身份的复合形式），命令行套件名跟 GUI 工具版本（`z8-modfusion-kit-v1.1.0.zip`）。发布说明、`release-manifest.json`、脚本内版本信息与产物文件名同源于固件冻结值：固件身份 `05.01.p1`，对外版本 5.01，Build ID `0x5503F436`，基础补丁的 Build ID（z8-extended 底座）`0xABB06030`，见 [BASELINE.md](../BASELINE.md)。固件版本号是内嵌内容线，在发布说明中单独写明。

当前状态（2026-12-22 更新，z8-extended 底座，卡上模型文件方案）：05.01.p1 以 z8-extended 的 C 4.71 为底座（提交 `80f3a63`，NikonFirmwarePatch v0.5.2 在底座里），相机「固件版本」页显示 `05.01`（内部身份 `05.01.p1`）。版本号、升级包名与补丁名都和 r31、r32 底座的各版相同，各版靠 Build ID 与 SHA-256 区分。固件只有一份，Build ID `0x5503F436`，固件里不含对焦优化模型。模型文件由图形界面程序按用户的选择放进存储卡的 `FWEXT` 目录，图形界面数据目录和套件附带 `card-models.json`（8 个固定文件名、每个类别的版本和默认选择、每个文件的 SHA-256）。`release-manifest.json` 的 `device_verified` 是 `false`。本版通过了 z8-qemu 自动化冒烟（V1 到 V4，含 `SAFE.FLAG` 三个位置、老卡兼容和空 `FWEXT` 卡激活）和快速测试套件，没有上过真机，模拟器里的交互核验没有做。真机验证由用户按 [真机分阶段刷写方案](plan-device-stages.md) 执行并签收，签收后才把 `device_verified` 改为 `true`。

发布形态（2026-12-11 维护者决定）：只分发预编译补丁，不分发任何携带原厂固件内容的二进制。补丁的 copy/data 记录设计使原厂内容不出现在补丁中（≥16 字节的原厂子串一律编码为「从用户原厂文件复制」的指令）。用户自备官方 C 3.11 原厂包，在本地应用补丁生成升级包。

## 一、推荐资产

| 资产名称 | 格式 | 大小 | SHA-256 | 用途 | 是否公开分发 |
|---|---|---:|---|---|---|
| `z8-modfusion-gui-v1.1.0-win64.exe` | exe | 待 Windows 侧随新的数据目录重建后填入（见 [gui-exe-build.md](analysis/gui-exe-build.md)） | 待 Windows 侧随新的数据目录重建后填入（现有的 v1.1.0 构建都内嵌 r32 时期的补丁和模型，程序哈希见 [gui-exe-build.md](analysis/gui-exe-build.md)） | 普通用户推荐的 Windows 图形界面程序：内嵌预编译补丁、18 个卡上资源文件、`card-models.json`、两份配套工具网页、F LUT 包 v0.5.2、两份使用手册和许可文本。生成后在输出目录建 `FWEXT` 目录并放入所选的模型文件，界面用 PySide6，Nuitka 打包成单文件 | 是（不含原厂内容） |
| `z8-modfusion-kit-v1.1.0.zip` | zip | 组装时生成 | 组装时生成 | 高级用户备用的命令行固件生成套件：脚本、预编译补丁、`card-models.json`、vendor 封包代码和 manifest。套件不带模型文件 | 是（补丁不含原厂内容） |
| `Z_8_AIO_0501p1.patch` | bin | 2,471,714 B | `6781275f303e2fdb68933d760ca828bb68a81dfcdbbc09e72721829b3570072b` | 预编译补丁（不含对焦优化模型，套件内已附带，单独资产供重新下载） | 是 |
| `card-models.json` | json | 8,397 B | `af5f42892013591819948b238b1da2aeb53c6bfcb0ee60734596cf14e14a0dea` | 卡上模型文件清单：`FWEXT` 里的 8 个固定文件名、7 个类别的可选版本与默认选择、18 个模型文件的大小和 SHA-256。手动往 `FWEXT` 复制模型文件的用户按它核对 | 是 |
| `SHA256SUMS.txt` | 文本 | 组装时生成 | 无 | 全部资产的 SHA-256 清单 | 是 |
| `Z_8_AIO_0501p1.bin` | bin | 99,118,352 B | `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba` | 本地生成的最终升级包（冻结校验目标，比原厂包长 67,235 字节） | 否：携带原厂内容，不作为资产分发 |

不提供直接下载的最终升级包 `Z_8_AIO_0501p1.bin`：它携带原厂固件内容（四个原厂模块与大部分原厂 MAIN 字节），分发它就回到补丁式发布要规避的问题。用户按指南自行生成并验证。

`card-models.json` 由 `scripts/build_release_patch.py` 从 `rules/card-assets.json` 和模型目录（`z8aio.catalog`）生成，写在补丁旁边（`build/aio-z8ext/`），不入 git。入库的 `release-manifest.json` 记它的大小和 SHA-256。

## 二、文件归类

| 类别 | 文件 | 说明 |
|---|---|---|
| 套件自带 | `scripts/release_firmware.py`、`src/z8aio/{__init__,identity,envelope,writeset,release}.py`、`refs/z8-card-wav/` vendor 子集、`release-manifest.json`、`LICENSE`、`docs/release-user-guide.md`、`README.txt`、`inputs/README.txt` | 生成与验证工具本体。套件布局与仓库一致，套件内入口是 `python scripts/release_firmware.py`（`uv run z8aio` 入口只在仓库开发环境可用） |
| 套件自带 | `refs/z8-card-wav/` vendor 子集：`z8cardwav/{__init__,builder,envelope,stack}.py`、`resources/input.json`、`LICENSE`、`NOTICE.md`、`source-manifest.json`、`z8cardwav/{LICENSE,NOTICE,source-provenance.json}` | 上游 GPL-3.0-only 代码原样复制，不修改。`builder.py` 仅因 `stack.py` 模块级导入而包含，其功能不被调用。组装时逐文件对照上游 `source-manifest.json` 核对哈希 |
| 套件自带 | `inputs/Z_8_AIO_0501p1.patch`、套件根目录的 `card-models.json` | 预编译补丁（copy/data 记录，二进制流 + zlib）和卡上模型文件清单。用户侧流程不读 `card-models.json`，它只按清单核对大小和哈希 |
| 图形界面程序自带 | `src/z8aio_gui/`（界面、流程接线、资源定位）、`src/z8aio/` 整个包（套件带的那一组是 `src/z8aio/{__init__,identity,envelope,release}.py` 加 `writeset.py`）、`refs/z8-card-wav/` vendor 子集（`z8cardwav` 封包代码与 `resources/input.json`）、`assets/app.ico`、`assets/github.svg`、`assets/help.svg`、PySide6-Essentials 6.12.1 运行时（DLL 与插件清单见 [gui-exe-build.md](analysis/gui-exe-build.md) 第四节）、本项目用 LLVM-MinGW 精简构建的 Windows 版 FFmpeg 9.0.2 可执行文件（`z8aio_gui_data/ffmpeg.exe`，源码环境使用系统 PATH 中的 ffmpeg）、与套件相同的补丁和 `card-models.json`、`card-assets.json`（入库清单 `rules/card-assets.json` 的副本）、`model-info.json`、18 个模型文件（`models/` 下，相对路径与 `card-assets/` 相同）、两份配套工具离线网页（`tools/Nikon-Slot-Manager.html` 与 `tools/LUT-to-NP3.html`）、NikonFirmwarePatch 视频后期 F LUT 包（`tools/NikonFirmwarePatch-v0.5.2-F-LUT.zip`）、两份使用手册（`manuals/Z8-Beginner-Guide.pdf` 与 `manuals/YCXz8-firmware-manual.pdf`）、三份内嵌字体（正文 `SarasaUiSC-Regular.ttf`、`SarasaUiSC-Bold.ttf` 与等宽 `CascadiaMono-Regular.ttf`）、十四份许可与声明文本（在 `licenses/` 下，含 AGPL-3.0、LGPLv3、LGPL-2.1、GPL-3.0、MIT 与 SIL OFL 1.1 正文，以及 z8-extended、z8-card-wav、NikonFirmwarePatch、nikon-slot-manager 的 LICENSE 或 NOTICE） | 由 `scripts/build_gui_exe.ps1` 经白名单暂存打包，数据目录白名单总数为 47 个文件（根目录 7 个，`models/` 18 个，`tools/` 3 个，`manuals/` 2 个，`fonts/` 3 个，`licenses/` 14 个）。补丁、用户侧模块和封包代码都与套件里的同一份。内嵌的精简 FFmpeg 9.0.2 由 `scripts/build_ffmpeg_slim.py` 按固定源码 SHA-256 和 LLVM-MinGW 工具链构建，`assets/FFmpeg-NOTICE.md` 记录源码和工具链来源，完整配置参数与产物校验值写入 `build/ffmpeg-slim/manifest.json`。数据目录由 `scripts/build_gui_data.py` 从 `card-assets/`、`manuals/`、`build/inputs/lut/` 和 `build/aio-z8ext/` 生成，每一步都按清单核对大小和 SHA-256。许可原文都在帮助窗口的许可弹窗里查看 |
| 用户自取 | `Z_8_0311.bin`（99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`） | 用户自行取得（必须恰好 C 3.11）。原厂固件不得随本项目分发，它既是封包骨架也是补丁基底，工具会按哈希与结构双重校验 |
| 本地保留，不入 git | `card-assets/`（18 个文件）、`manuals/`（2 份 PDF）、`build/inputs/lut/NikonFirmwarePatch-v0.5.2-F-LUT.zip`、`build/aio-z8ext/` | 图形界面数据构建的输入。构建前要备齐，缺失时 `build_gui_data.py` 报错并停下 |
| 绝不分发 | `Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`、`build/inputs/key.json`、`build/inputs/stock_main.bi`、`build/aio-z8ext/main.main`、`build/` 全部中间产物、卡镜像 | 密钥恢复与开发流水线专用，用户流程不需要 |

### 卡上资源文件（`rules/card-assets.json`）

`card-assets/` 下共 18 个文件，合计 21,936,362 字节，分三个子目录：`ipu/` 11 个，`neupro_s/` 6 个，`filmsim/` 1 个。清单 `rules/card-assets.json`（6,194 字节，SHA-256 `bed122f9ce91c34670e2fc38c2619de8bd8352ddbf325e22f847cea0515debb5`）入库，文件本身不入库。15 个文件与 expeed7-models（固定在 `ba7270a`）里的文件逐字节相同。`PCNNP744_TRUNK1.BIN` 和 `PCNNP744_FIELD1.BIN` 来自百度贴吧尼康吧吧友「残念ながら.」的项目 E7.5-preview（https://tieba.baidu.com/p/11307392932）。`ZF_GRAIN.BIN` 从尼康固件提取。IPU 文件的 64 字节 `Z8M1` 头里，`+0x08` 是槽号（`PCNNP744.BIN` 为 0，`PCNNP754.BIN` 为 4，`PCNNP700.BIN` 为 5，`PCNNP740.BIN` 为 6，`PCNNP750.BIN` 为 7），图形界面投放前核对槽号与目标文件名一致。

| 源文件 | 投放到 `FWEXT` 时的文件名 | 大小 | SHA-256 | 来源 |
|---|---|---:|---|---|
| `card-assets/ipu/PCNNP700.BIN` | `PCNNP700.BIN` | 1,301,036 B | `f5b0800857bbe9aacd9e4ae0ff8da704c2f79c941d11779a7a06bc94450df556` | expeed7-models |
| `card-assets/ipu/PCNNP740.BIN` | `PCNNP740.BIN` | 1,165,700 B | `7601c2aa6877a81c729c79a21ca12973ab5905f1f440818b9fd9cb29e3d15d1b` | expeed7-models |
| `card-assets/ipu/PCNNP744_V2.BIN` | `PCNNP744.BIN` | 1,543,790 B | `608ef3d22fa15d9b7522d21735b3a87d3e41c13ae103de785b6c32a41c6b2196` | expeed7-models |
| `card-assets/ipu/PCNNP744_V3.BIN` | `PCNNP744.BIN` | 1,543,790 B | `76ac843ec014c259cb7078922aa7890ba89bbc3367da5d83ed853858c3ed2543` | expeed7-models |
| `card-assets/ipu/PCNNP744_V3_CAL.BIN` | `PCNNP744.BIN` | 1,543,790 B | `8b1d904215e7e967e6b18e6097d199f826082a3f5f0309a88f6617147f927205` | expeed7-models |
| `card-assets/ipu/PCNNP744_V4.BIN` | `PCNNP744.BIN` | 1,543,790 B | `e8bdffbbd230db63e8e8d451afa4377cdabfc5ac3d24ea759d97af158d12694a` | expeed7-models |
| `card-assets/ipu/PCNNP744_TRUNK1.BIN` | `PCNNP744.BIN` | 1,543,790 B | `7b7e8886e41bdfbd3aa8117e5f66eab56bb922806d5cd2cef5884a1bcb5bc820` | E7.5-preview |
| `card-assets/ipu/PCNNP744_FIELD1.BIN` | `PCNNP744.BIN` | 1,543,790 B | `a75e898b0868377d0e390f9bf2a74e076d88201d21acafbfe19933e470183114` | E7.5-preview |
| `card-assets/ipu/PCNNP750.BIN` | `PCNNP750.BIN` | 1,130,174 B | `943f6f89c3da241546383c5d0e1eefa3d5a7907597cddf041e5b227d3152992d` | expeed7-models |
| `card-assets/ipu/PCNNP750_CAL.BIN` | `PCNNP750.BIN` | 1,130,174 B | `a5f1bb540d83d3dc44338e595feca75d4634e9330ff0986d0fc70d9d7f150d0c` | expeed7-models |
| `card-assets/ipu/PCNNP754.BIN` | `PCNNP754.BIN` | 1,540,614 B | `ebfdf5c2a568799c7ecc74f3bfd0fadc8c0f325c96d1368c0e90c8034b332682` | expeed7-models |
| `card-assets/neupro_s/QDATA_ANI.BIN` | `QDATA_ANI.BIN` | 1,083,248 B | `a897c6798e7d9dbca3f23fb683c7c35a25c324baec45c4b67c53ab25525aade2` | expeed7-models |
| `card-assets/neupro_s/QDATA_ANI_CAL.BIN` | `QDATA_ANI.BIN` | 1,083,248 B | `45e9faaf433bed01e663691e1951ea7b65ad7c86b44629d6da04247623545bbd` | expeed7-models |
| `card-assets/neupro_s/QDATA_ANI_V2.BIN` | `QDATA_ANI.BIN` | 1,083,248 B | `1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d` | expeed7-models |
| `card-assets/neupro_s/QDATA_VEH.BIN` | `QDATA_VEH.BIN` | 1,042,864 B | `b8a6e29584106e06206bd24bda07dc279cb5e8eb9ef9da29965cb10f7119a018` | expeed7-models |
| `card-assets/neupro_s/QDATA_VEH_CAL.BIN` | `QDATA_VEH.BIN` | 1,042,864 B | `ce48782809f706c3c978b9372a647d8d799be5959b291dfd3e58a86a6e455498` | expeed7-models |
| `card-assets/neupro_s/QDATA_VEH_V2.BIN` | `QDATA_VEH.BIN` | 1,042,864 B | `70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e` | expeed7-models |
| `card-assets/filmsim/ZF_GRAIN.BIN` | `ZF_GRAIN.BIN` | 27,588 B | `99c70fa224b701d34621edd159be09b3536f00b45173ac07e57b12cdaa18433d` | Nikon 固件提取 |

### 内嵌的使用手册

| 数据目录里的文件 | 源文件 | 大小 | SHA-256 | 界面上的标题 |
|---|---|---:|---|---|
| `manuals/Z8-Beginner-Guide.pdf` | `manuals/Z8-Beginner-Guide.pdf` | 4,214,057 B | `76ead8275089f133a7580dd66807313757d48e49f6be1134d7dbb137ddf67d11` | 入门指南（初级用户） |
| `manuals/YCXz8-firmware-manual.pdf` | `manuals/YCXz8固件功能及使用说明.pdf` | 4,900,649 B | `2b67bd3260a509f6804daef07522968ddb2b03fa12b5df18f79ab59de695aa9e` | 固件功能及使用说明（详细） |

两份手册的作者是 z8-extended 的作者 YCX81，版权归他。本项目按设计 D19 把它们随图形界面程序分发，PDF 内容不改，数据构建时改用 ASCII 文件名并核对大小和 SHA-256。源文件在 `manuals/` 下，不入 git。点击「打开」时，程序把 PDF 释放到本机缓存目录后交给系统默认程序。

### 补丁构成实测

本版补丁 `6781275f…` 的实测值（2026-12-22，`build/aio-z8ext/Z_8_AIO_0501p1.patch`，从原厂 MAIN `2b43a31c…` 到合成 MAIN `bae99685…`）：共 540,364 条记录，data 记录携带新字节合计 2,856,861 B，copy 复制指令合计 90,410 B。对 C 3.11 stock MAIN 的 16 字节重合是 0 段 / 0 B。12 字节残留是 2,686 段 / 34,861 B（占 data 总字节 1.22%），8 字节残留是 19,622 段 / 189,545 B（占 6.63%）。与 `z8-qemu/.local/firmware/MAIN_0447n1.bi` 和 `MAIN_0448p0.bi` 的 16 字节重合都是 3,151 段 / 125,521 B。

测量方法与 r32 时期相同：12 字节和 8 字节残留按 `stock_leak_stats` 的连续窗口合并规则计算（相邻命中位置差 1 且同属一条记录时并为一段，段长加 N 减 1）。动手前先用 r32 底座的补丁（`f17853cd…`）复核，12 字节残留 3,701 段 / 49,827 B、8 字节残留 18,872 段 / 191,836 B，与 `MAIN_0447n1.bi`、`MAIN_0448p0.bi` 的 16 字节重合 126,070 B 和 141,848 B，都和 2026-12-15 的记录逐项相同，方法才用于本版补丁。

泄漏保障共三道：构造（copy 指令化 ≥16 字节原厂子串）、生成器自检（`render_patch` 调 `stock_leak_stats`，命中即拒绝生成并写入补丁头的 `stock_leak_check` 字段，本次生成实测 0 段）、自动化测试（对真实补丁断言零泄漏段）。data 记录中 ≥16 字节的原厂子串为零。

对照范围说明（2026-12-11 溯源，已解除发布阻挡）：「≥16 字节原厂子串为零」的对照物是 C 3.11 stock MAIN。`z8-qemu/.local/firmware/` 下的 `MAIN_0447n1.bi`、`MAIN_0448p0.bi` 经溯源确认为作者实验构建（fenestra-z8 from-stock 构建器以 04.47.n1 / 04.48.p0 版本号产出的早期实验，不是 Nikon 原厂），Build ID 为零，改动区间与 fenestra r17 底座重合，Nikon 没有任何公开 Z8 固件使用 04.xx 编号。本版补丁 data 记录与它们的 16 字节重合反映的是同一构建谱系的共同内容，不存在「无法从 C 3.11 复制的 Nikon 原厂代码」。

r32 时期的记录（历史）：r32 冻结的补丁 `f17853cd…` 共 495,667 条记录，data 记录携带新字节合计 2,309,903 B，copy 指令合计 95,034 B，12 字节残留 3,701 段 / 49,827 B，8 字节残留 18,872 段 / 191,836 B，与 04.47/04.48 镜像的重合是 126,070 / 141,848 B。r31 时期对拆分前的合并补丁（含 5 段模型）实测过，12/8 字节残留与拆分后的基础补丁逐项相同。

升级说明（设计 D7）：z8-extended 在卡上同时有 `FWEXT` 和 `FENESTRA` 两个目录时，配置从 `FWEXT` 读，只有一个例外：4 个人脸模型文件在 `FWEXT` 里凑不齐、`FENESTRA` 里齐全时，这 4 个文件转到 `FENESTRA` 读。从 05.01.p1（r32 底座）升级的用户要把卡上的 `FENESTRA` 文件夹改名为 `FWEXT`，不要两个并存。内嵌的滤镜槽管理工具已在打包时改成只认 `FWEXT`（见第三节）。

## 三、许可与分发注意

| 组件 | 许可证 | 对发布的影响 |
|---|---|---|
| z8-extended（底座，`refs/z8-extended` 固定在 `80f3a63`） | GPL-3.0-only，NOTICE 带署名条款 | 预编译补丁的 data 记录里包含它的机器码。NOTICE 按 GPL 第 5 节和第 7(b) 条要求再分发时保留版权声明（Copyright (c) 2026 YCX81）、注明基于 YCX81/z8-extended、标明修改和日期，并以 GPL-3.0-only 公开对应源码。本项目对它只做整合和适配，没有修改它的文件，源码在本仓库和上游的固定提交。图形界面数据目录带 `z8-extended-LICENSE` 和 `z8-extended-NOTICE.md`，帮助窗口「组件与许可」页有署名。与项目的 AGPL-3.0 相容 |
| `refs/z8-card-wav` vendor 子集 | GPL-3.0-only（整体，个别文件 GPL-3.0-or-later） | 套件包含其代码，套件作为组合作品须保持 GPL-3.0 相容分发。原样复制并保留 LICENSE、NOTICE 与逐文件来源声明，不得换成更宽松许可 |
| 预编译补丁中的修改字节 | 多来源混合，全部是 GPL 家族 | 补丁不含对焦优化模型权重。data 记录的新字节是各层修改代码的机器码片段：z8-extended `80f3a63` 与 NikonFirmwarePatch v0.5.2 单元（GPL-3.0-only）、z8-card-wav v0.1.1 单元（GPL-3.0-only）、spaf v36-lite（GPL-3.0）和本项目自有代码（AGPL-3.0）。对 C 3.11 的 ≥16 字节原厂子串为零（构造、生成器自检、自动化测试三重确认，见「补丁构成实测」）。对应源码都公开可得（上游仓库的固定提交见 BASELINE.md 和本仓库）。r32 时期补丁里的 fenestra-z8 片段（CC BY-NC-SA 4.0）已随底座更换离开本版，GPL 与 NC 同文件共存的问题不再存在 |
| 图形界面程序用的 Qt 和 PySide6 | LGPLv3 | 程序动态链接 Qt 和 PySide6。单文件 exe 启动时把 Qt 动态库解压到临时目录。随程序带 LGPLv3 和 GPLv3 正文（`assets/LICENSE-LGPL-3.0.txt`、`assets/LICENSE-GPL-3.0.txt`），帮助窗口里写明并给出 Qt 和 PySide6 的源码地址。本项目公开完整源码和构建脚本（含 `-Mode standalone` 目录形态），用户可用自行编译的 Qt 或 PySide6 替换后重新构建，也可以直接从源码运行，满足 LGPLv3 第 4 节要求。与项目的 AGPL-3.0 相容 |
| 音频解码内嵌精简 FFmpeg（本项目用 FFmpeg 9.0.2 源码与 LLVM-MinGW 20261202 工具链构建，源码 SHA-256 `8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e`，来源见 `assets/FFmpeg-NOTICE.md`，完整配置与产物校验值见 `build/ffmpeg-slim/manifest.json`） | LGPL-2.1-or-later | 随图形界面程序原样分发未修改的 FFmpeg 源码构建产物，启用 GPL 组件、外部编码库、视频解码、网络和硬件加速均为否。构建脚本为 `scripts/build_ffmpeg_slim.py`，构建步骤嵌入 `scripts/build_gui_exe.ps1`，通过项目 `tools/mingw-w64/` 中的 LLVM-MinGW 交叉编译。随程序内嵌 `assets/LICENSE-LGPL-2.1.txt`（暂存为 `LGPL-2.1.txt`）和 `assets/FFmpeg-NOTICE.md`，并在帮助窗口「组件与许可」中展示。与项目 AGPL-3.0 相容 |
| 界面按钮矢量图标（`assets/github.svg`、`assets/help.svg`） | Primer Octicons 的 `mark-github-16` 与 `question-16`，MIT。GitHub 标志本身是 GitHub 的商标 | `github.svg` 只用来链接到本项目仓库且不改形，`help.svg` 用于打开帮助窗口 |
| 内嵌正文界面字体（`SarasaUiSC-Regular.ttf`、`SarasaUiSC-Bold.ttf`，来自 `be5invis/Sarasa-Gothic` v1.0.44） | SIL OFL 1.1 | 随单文件 exe 分发并附带 `assets/LICENSE-Sarasa-OFL-1.1.txt` 正文，在帮助窗口「组件与许可」中展示。未加载时回退微软雅黑 UI |
| 内嵌等宽字体（`CascadiaMono-Regular.ttf`，来自 `microsoft/cascadia-code` v2407.24，字体二进制存放在 gitignored 的 `build/inputs/fonts/`） | SIL OFL 1.1 | 随单文件 exe 分发并附带 `assets/LICENSE-CascadiaMono-OFL-1.1.txt` 正文，在帮助窗口「组件与许可」中展示。帮助页代码和许可正文始终使用该字体，不声明系统回退 |
| 配套工具 Nikon Slot Manager（`refs/nikon-slot-manager` 固定在 `c4753af`，内嵌为 `tools/Nikon-Slot-Manager.html`） | MIT（版权归 YCX81，2026。文件内另含第三方 MIT 许可区块） | 打包时有改动：`scripts/build_gui_data.py` 先核对源文件（507,419 字节，SHA-256 `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07`），再把 113 处大写的 `FENESTRA` 换成 `FWEXT`（目录名、两处正则和导出文件名 `Nikon-FWEXT-Slots.zip`），变量名和界面文字里的 `Fenestra`、`fenestra` 不动。改写结果 507,080 字节，SHA-256 `90d8612c9ffdcee3c3c6b8cd9b38b2fa7ade5c035a71805d1e4938c9e49fc53b`，记在 `src/z8aio_gui/companion_tools.py` 里，冻结程序的自检按它核对。改动不进上游仓库。改写后工具只认 `FWEXT`。随程序内嵌 `nikon-slot-manager-LICENSE`，并在帮助窗口「组件与许可」中展示。与项目 AGPL-3.0 相容 |
| 配套工具 LUT → NP3（`refs/lut-to-np3`，内嵌 `tools/LUT-to-NP3.html`） | 无许可授予（来源仓库 YCX81/lut-to-np3 没有 LICENSE 文件，项目自身代码未声明许可，仅内嵌第三方 MIT 许可与预设） | 随图形界面程序原样离线分发，采用与 `expeed7-models` 一致的无许可嵌入方式。帮助窗口保留署名、说明和仓库链接，不提供许可按钮。发布前须获得来源仓库权利人明确许可，或由维护者显式接受再分发风险 |
| 配套工具视频后期 F LUT 包（NikonFirmwarePatch release v0.5.2 的资产 `NikonFirmwarePatch-v0.5.2-F-LUT.zip`，1,588,621 字节，SHA-256 `ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53`，内嵌为 `tools/NikonFirmwarePatch-v0.5.2-F-LUT.zip`） | GPL-3.0-only | 随图形界面程序原样再分发，不修改。压缩包自带 LICENSE 与 NOTICE.md。构建期校验大小与 SHA-256。与项目 AGPL-3.0 相容 |
| 使用手册（z8-extended 作者 YCX81 的两份 PDF，内嵌为 `manuals/` 下的两个文件） | 版权归 YCX81。本项目不改动 PDF 的内容 | 设计 D19 决定随图形界面程序分发。数据构建核对大小和 SHA-256。帮助窗口「组件与许可」页有一行「z8-extended 使用手册」，列出作者和上游仓库 |
| 在线工具色彩图鉴（Chroma Atlas） | 不适用（图形界面程序只内嵌它的网址，不内嵌它的任何内容） | 点击「打开」后由系统默认浏览器打开在线网页，需要联网。程序不分发该工具的页面、数据或文件 |
| 本项目自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts/`、`tests/` 等） | AGPL-3.0（2026-12-11 选定，见根目录 LICENSE） | 不覆盖子模块（各自保留原许可）与固件产物 |
| 对焦优化模型权重（expeed7-models 的 15 个文件加 E7.5-preview 的 2 个文件，作为独立文件随图形界面程序分发） | 无许可授予（expeed7-models 仓库无 LICENSE，权重派生自 Nikon 固件数据，其中 CAL 校准文件由贡献者 RdWing 提交。TRUNK1 和 FIELD1 由用户提供，本项目没有记录它们的许可条款） | 固件不再含模型，分发模型文件就是再分发这些派生数据。发布前须获得来源仓库权利人明确许可或由维护者显式接受风险（见下方决策记录）。文件哈希见 `rules/card-assets.json`，PCNNP 文件的来源分析见 [pcnnp-r17.md](analysis/pcnnp-r17.md) |
| `ZF_GRAIN.BIN`（`card-assets/filmsim/ZF_GRAIN.BIN`，27,588 字节，随图形界面程序分发） | Nikon 版权。它是从尼康固件提取的相机素材 | z8-extended 不分发它，它的 NOTICE 写明不分发从相机提取的素材。本项目从本版起把它随图形界面程序分发（设计 D14），没有它的分发许可，分发风险由维护者承担（见下方决策记录）。用户在图形界面里可以取消勾选，不放这个文件 |
| `Z_8_0311.bin` | Nikon 版权 | 不分发，用户自备 |
| spaf 子模块 `data/` | 上游 NOTICE 警告含 Nikon 衍生短字节序列 | 本发布不包含该目录。spaf 进入补丁的字节若为原厂子串会被 copy 指令化 |

维护者决策记录（主体识别模型权重）：2026-12-11，主线烘焙方案已由维护者知悉并接受，p1 的预编译补丁 data 记录携带 expeed7-models 权重字节（700、740、754 由 YCX81 提供，两个 CAL 文件由贡献者 RdWing 提供，换权差异约 4.5 MB），分发 p1 补丁即再分发这些派生自厂方固件数据的权重。当时决定 p0 与 p1 的对外发布统一延后，换权探针的引导冒烟结果仅作内部记录（[pcnnp-r17.md](analysis/pcnnp-r17.md)），不对外引用。当时列出的 p1 发布前置项包括权利人条目入档、真机验证状态声明和 12/8 字节级 gram 残留重测。

2026-12-12 状态更新：04.06.p1 和五类主体识别模型完成了真机验证，当时的发布说明与 README 按这个结论表述。其他发布决定不因真机验证完成而自动改变。

2026-12-13 状态更新：底座换成 V71.7-r31 之后，05.01.p1（`0x1F84ADA1`）于 2026-12-13 完成 z8-qemu 核验与真机分阶段验证 D1 到 D7（含五类主体识别模型在 D4 的实拍验证与自定义快门音在 D5 的验证），当时 `release-manifest.json` 的 `device_verified` 改为 `true`。关于模型权重再分发许可的发布决定不因真机验证完成而自动改变。

2026-12-15 状态更新：底座换成 V71.7-r32 之后，05.01.p1 重冻结为 Build ID `0x81EF5A99`，`device_verified` 按重冻结先例置回 `false`。补丁里的 fenestra 片段来自 r32 底座，许可是 CC BY-NC-SA 4.0。同日加入两类自动模式对象分类模型后冻结为 `0xF9CAEA98`。

2026-12-16 状态更新：`0xF9CAEA98` 由用户于 2026-12-15 在 Nikon Z8 真机上按阶段确认后签收，`device_verified` 改为 `true`。这次验证不是严谨的全覆盖测试，已知问题见 `README.md` 的「已知限制」。

2026-12-22 状态更新：底座换成 z8-extended `80f3a63`，固件不再写模型，Build ID `0x5503F436`，`device_verified` 是 `false`。模型权重的分发方式变了：15 个 expeed7-models 文件加 2 个 E7.5-preview 文件作为独立文件随图形界面程序分发，2026-12-11 的决定（维护者接受再分发风险）继续适用于它们。新增两项由维护者承担风险的分发：`ZF_GRAIN.BIN`（尼康固件提取的素材）和 TRUNK1、FIELD1（本项目没有记录它们的许可条款）。r32 时期同名的发布文件（补丁、组合表、入库清单）归档在 `build/archive-0xF9CAEA98/`，只在本地保留，分发前按 Build ID 和 SHA-256 区分新旧文件。

## 四、发布前人工确认清单

发布前必须逐项确认，本文不代替这些决定：

1. 补丁分发的许可评估（2026-12-11 维护者已决定分发补丁，本项落实执行细节）。补丁对 C 3.11 的 ≥16 字节原厂子串为零，Nikon 版权问题已从设计上消除。剩余评估点：GPL 片段的源码对应（BASELINE.md 的固定提交加本仓库，建议 Release 说明中逐项列明来源与许可）。z8-extended NOTICE 的三项要求（版权声明、修改标注、GPL-3.0-only 源码）要在 Release 说明里写明。不提供 `main.main` 与最终升级包 `Z_8_AIO_0501p1.bin` 的直接下载。
2. 项目 LICENSE：已选定 AGPL-3.0（2026-12-11，维护者确认）。根目录已放置 `LICENSE`（GNU Affero General Public License v3）。覆盖范围：仓库自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts/`、`tests/`、`rules/`、`docs/`、`tools-src/`）。不覆盖各子模块（各自保留原许可：z8-extended GPL-3.0-only、z8-card-wav GPL-3.0-only、spaf GPL-3.0、NFP GPL-3.0-only、nikon-fw-key-tool GPL-3.0、z8-qemu GPL-2.0-or-later、nikon-slot-manager MIT）、原厂固件、构建产物。AGPLv3 第 13 条第二段允许把 AGPL 作品与 GPLv3 作品合并为单一组合作品并分发，因此与套件内 vendored z8cardwav 代码相容。
3. Release 标签与一致性。标签为 `v1.1.0/05.01p1`（工具版本与固件身份的复合形式），命令行套件名跟 GUI 工具版本。发布说明、`release-manifest.json`、脚本内版本与产物文件名同源于固件冻结值（固件身份 05.01.p1），后者作为内嵌内容线在发布说明中单独写明。发布说明要写明新的 Build ID `0x5503F436` 和升级包 SHA-256 `89e9f3dc…`，并提醒从 r32 底座升级的用户把卡上的 `FENESTRA` 改名为 `FWEXT`。
4. z8-qemu 子模块。BASELINE.md 记录 `z8-qemu` 固定在分支 `feature/experimental-grown-main` 的 `ac94090`，本地的远端跟踪分支 `origin/feature/experimental-grown-main` 包含这个提交。推送状态由维护者在发布前再确认一次。用户套件不受影响，套件不含 z8-qemu。
5. Nikon 官方下载途径，已裁决（2026-12-11，维护者）：接受现状。官方 C 3.11 页面已下线（NikonFirmwarePatch issue #11 记录 2026-10-29 起各语言版本 404，当前主推 C 3.12），用户自行通过可信渠道取得恰好的 C 3.11 原包。工具按 SHA-256 与包结构双重校验，只接受 C 3.11。发布说明如实写明官方页面下线事实与「必须恰好 C 3.11」的约束。本项不再是发布阻挡项。
6. 卡上文件的再分发许可（待办）。图形界面程序携带 18 个模型文件、`ZF_GRAIN.BIN` 和两份使用手册：发布前须获得来源权利人明确许可，或由维护者显式接受再分发风险（见第三节维护者决策记录）。`ZF_GRAIN.BIN`、TRUNK1 和 FIELD1 是本版新增的风险项。
7. 真机验证声明。本版没有真机验证结论，`device_verified` 是 `false`。发布说明按这个状态写。用户按 [真机分阶段刷写方案](plan-device-stages.md) 执行并签收后，才把 `device_verified` 改为 `true` 并同步各文档。r31、r32 底座的真机结论只对当时的构建有效。
8. 12/8 字节级 gram 残留重测（已完成，2026-12-22 随本版补丁 `6781275f…` 实测，数值见「补丁构成实测」）。本项不属于发布待办。
9. 套件组装（待做）。`_kit_readme` 的真机验证表述由清单的 `device_verified` 控制。按第五节步骤用新补丁和 `card-models.json` 组装并校验。
10. GUI 程序重新构建与验收（待做，在 Windows 上）。数据目录已经按新的清单生成（47 个文件）。Windows GUI 可执行文件需要重新构建并完成 `--verify-bundle --stock` 自检，目标哈希是 `89e9f3dc…`（Build ID `0x5503F436`）。`scripts/build_gui_exe.ps1` 里为 `models/` 子目录新加的 `--include-data-files` 写法还没有在 Windows 上跑过，第一次构建时暂存目录与打包目录的逐文件比对会验证它。构建前要备齐 F LUT 包 v0.5.2、`card-assets/`、`manuals/` 和 `build/aio-z8ext/`。

## 五、组装步骤（发布执行时照做）

前置：本仓库处于要发布的提交上，子模块已检出（至少 `refs/z8-card-wav`、`refs/z8-extended`、`refs/NikonFirmwarePatch`、`refs/expeed7-models`、`refs/nikon-slot-manager`、`refs/lut-to-np3`、`z8-qemu`），`build/aio-z8ext/main.main` 为冻结版本（SHA-256 与 `release-manifest.json` 一致），`build/inputs/stock_main.bi` 为基准版本（`2b43a31c…`），`card-assets/` 和 `manuals/` 的文件与清单一致。

第一步，生成预编译补丁（本机约 40 秒，含应用自检）。脚本先把同名的旧产物移入带 Build ID 的存档目录，再写出补丁、`card-models.json`，并把实测值写回 `release-manifest.json`：

```sh
uv run python scripts/build_release_patch.py
```

脚本打印补丁的 size 与 sha256。它与 `release-manifest.json` 不一致时，先弄清原因再继续。

第二步，组装套件目录（含补丁、`card-models.json`、vendor 子集、脚本、manifest）：

```sh
uv run python scripts/build_release_kit.py build/z8-modfusion-kit-v1.1.0
```

脚本会逐文件对照上游 `source-manifest.json` 核对 vendor 文件哈希、校验复制一致性，附带 `inputs/Z_8_AIO_0501p1.patch` 和套件根目录的 `card-models.json`，并在 `build/z8-modfusion-kit-v1.1.0/` 生成 `SHA256SUMS.txt`（覆盖套件内全部文件）。

第三步，从 `build/z8-modfusion-kit-v1.1.0` 生成 zip（带顶层目录，Linux 示例）：

```sh
cd build && zip -qr z8-modfusion-kit-v1.1.0.zip z8-modfusion-kit-v1.1.0
```

Windows（PowerShell，在 `build` 内）：

```powershell
Compress-Archive -Path z8-modfusion-kit-v1.1.0 -DestinationPath z8-modfusion-kit-v1.1.0.zip
```

第四步，构建图形界面程序（在 Windows 上做）。先确认 `build/inputs/lut/NikonFirmwarePatch-v0.5.2-F-LUT.zip`、`card-assets/`、`manuals/` 和 `build/aio-z8ext/` 都在：

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本打印产物的大小和 SHA-256。把 `build/gui/` 里的 exe 复制到本地临时目录，运行 `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <报告路径> --stock <Z_8_0311.bin 的路径>`，确认报告里资源、界面、z8cardwav、生成四项都是 PASS（带 `--stock` 会用编译后的程序把生成流程真跑一遍，核对输出的 SHA-256）。构建细节见 [gui-exe-build.md](analysis/gui-exe-build.md)。

第五步，为全部资产生成 `SHA256SUMS.txt` 并人工核对每个值与 `release-manifest.json`、上表一致。

第六步，创建 Release：标签 `v1.1.0/05.01p1`，发布说明引用 [release-user-guide.md](release-user-guide.md) 与 [BASELINE.md](../BASELINE.md)，上传上述资产（不含 `main.main` 与最终升级包）。发布说明中的哈希以 `SHA256SUMS.txt` 为准，按人工确认 1 列明补丁片段的来源与许可，并写明 z8-extended NOTICE 要求的署名。
