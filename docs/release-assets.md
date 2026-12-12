# Release 资产清单（v1.0.0，补丁式发布）

本文是 GitHub Release 的资产准备清单：每个文件的用途、来源、大小、
SHA-256 与分发许可状态。发布执行时按「组装步骤」操作，产物哈希以组装
输出为准。本文不创建 Release，只做发布准备。

发布版本一致性约束分两条来源：Release 标签为 `v1.0.0/05.00p1`（GUI 工具
版本与固件身份的复合形式），命令行套件名跟 GUI 工具版本
（`z8-modfusion-kit-v1.0.0.zip`）；发布说明、
`release-manifest.json`、脚本内版本信息与产物文件名同源于固件冻结值
（固件身份 `05.00.p1`，对外版本 5.00，Build ID `0xD5E590E5`，见 [BASELINE.md](../BASELINE.md)）。
固件版本号是内嵌内容线，在发布说明中单独写明。

**发布形态（2026-12-11 维护者决定）：只分发预编译补丁，不分发任何
携带原厂固件内容的二进制。** 补丁的 copy/data 记录设计使原厂内容
不出现在补丁中（≥16 字节的原厂子串一律编码为「从用户原厂文件复制」
的指令）。用户自备官方 C 3.11 原厂包，在本地应用补丁生成升级包。

## 一、推荐资产

| 资产名称 | 格式 | 大小 | SHA-256 | 用途 | 是否公开分发 |
|---|---|---:|---|---|---|
| `z8-modfusion-gui-v1.0.0-win64.exe` | exe | 构建时生成，见 [gui-exe-build.md](analysis/gui-exe-build.md) | 构建时生成 | 普通用户推荐的 Windows 图形界面程序：内嵌预编译补丁、FENESTRA 卡文件和许可文本，界面用 PySide6，Nuitka 打包成单文件 | 是（不含原厂内容；内含的 FENESTRA 卡文件按 CC BY-NC-SA 4.0 条件） |
| `z8-modfusion-kit-v1.0.0.zip` | zip | 组装时生成 | 组装时生成 | 高级用户备用的命令行固件生成套件：脚本 + 预编译补丁 + vendor 封包代码 + manifest | 是（补丁不含原厂内容） |
| `Z_8_AIO_0500p1.patch` | bin | 7,499,993 B | `703ae5c2311ac3c33a3dfdbacf991573554c540ad0d1823a25e4d0264c717627` | 预编译补丁（套件内已附带；单独资产供重新下载） | 是 |
| `fenestra-card-files.zip` | zip | 组装时生成 | 组装时生成 | 命令行方式使用的 FENESTRA 存储卡六文件 + 许可文本 | 是（CC BY-NC-SA 4.0 条件下） |
| `SHA256SUMS.txt` | 文本 | 组装时生成 | — | 全部资产的 SHA-256 清单 | 是 |
| `Z_8_AIO_0500p1.bin` | bin | 99,099,685 B | `12290f9faf699984e282fa3903cdcd58bc9bb435b1fbb3ff04c9882f8d2e5079` | 用户本地生成的最终升级包（冻结校验目标） | 否：携带原厂内容，不作为资产分发 |

不提供直接下载的最终升级包 `Z_8_AIO_0500p1.bin`：它携带原厂固件内容
（四个原厂模块与大部分原厂 MAIN 字节），分发它就回到补丁式发布要
规避的问题。用户按指南自行生成并验证。

## 二、文件归类

| 类别 | 文件 | 说明 |
|---|---|---|
| 套件自带 | `scripts/release_firmware.py`、`src/z8aio/{__init__,identity,envelope,release}.py`、`refs/z8-card-wav/` vendor 子集、`release-manifest.json`、`README.txt`、`inputs/README.txt` | 生成与验证工具本体。套件布局与仓库一致；套件内入口是 `python scripts/release_firmware.py`（`uv run z8aio` 入口只在仓库开发环境可用） |
| 套件自带 | `refs/z8-card-wav/` vendor 子集：`z8cardwav/{__init__,builder,envelope,stack}.py`、`resources/input.json`、`LICENSE`、`NOTICE.md`、`source-manifest.json`、`z8cardwav/{LICENSE,NOTICE,source-provenance.json}` | 上游 GPL-3.0-only 代码原样复制，不修改。`builder.py` 仅因 `stack.py` 模块级导入而包含，其功能不被调用；组装时逐文件对照上游 `source-manifest.json` 核对哈希 |
| 套件自带 | `inputs/Z_8_AIO_0500p1.patch` | 预编译补丁（copy/data 记录，二进制流 + zlib） |
| 图形界面程序自带 | `src/z8aio_gui/`（界面、流程接线、资源定位）、`src/z8aio/{__init__,identity,envelope,release}.py`、`refs/z8-card-wav/` vendor 子集（`z8cardwav` 封包代码与 `resources/input.json`）、`assets/app.ico`、`assets/github.svg`、`assets/help.svg`、PySide6-Essentials 6.12.1 运行时（DLL 与插件清单见 `docs/analysis/gui-exe-build.md` 第四节）、与套件相同的补丁、六个 FENESTRA 卡文件、两份 Sarasa UI SC 界面字体（`SarasaUiSC-Regular.ttf` 与 `SarasaUiSC-Bold.ttf`）、十二份许可与声明文本（含 LGPLv3、GPLv3、MIT 与 SIL OFL 1.1 正文） | 由 `scripts/build_gui_exe.ps1` 经白名单暂存打包；补丁、用户侧模块、封包代码和卡文件都与套件里的同一份。2026-12-12 帮助窗口改版与字体嵌入后，内嵌许可扩到十二份：补齐 fenestra 的商业摄影豁免原文（`fenestra-EXCEPTIONS.md`）、NikonFirmwarePatch 的声明（`nfp-NOTICE.md`）、Primer Octicons MIT 许可（`Octicons-MIT.txt`）与 Sarasa Gothic 字体许可（`Sarasa-OFL-1.1.txt`）。十二份原文都在帮助窗口的许可弹窗里查看 |
| 用户自取 | `Z_8_0311.bin`（99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`） | 用户自行取得（必须恰好 C 3.11）。原厂固件不得随本项目分发；它既是封包骨架也是补丁基底，工具会按哈希与结构双重校验 |
| 绝不分发 | `Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`、`build/inputs/key.json`、`build/inputs/stock_main.bi`、`build/aio/main.main`、`build/` 全部中间产物、卡镜像 | 密钥恢复与开发流水线专用；用户流程不需要 |

补丁构成实测（2026-12-12 05.00.p1 生成）：共 2,038,504 条记录，data 记录
携带新字节合计 6,875,066 B，copy 复制指令合计 96,821 B（与 04.06.p1 补丁仅版本字节不同）。相对 p0 补丁
（502,095 条记录、data 2,381,270 B）的增长来自主体识别模型 body：优化
权重与原厂的差异呈散点状，产生大量短 data 记录。泄漏保障共三道：构造（copy
指令化 ≥16 字节原厂子串）、生成器自检（`render_patch` 调 `stock_leak_stats`，
命中即拒绝生成并写入补丁头的 `stock_leak_check` 字段；05.00.p1 生成实测 0 段）、
自动化测试（对真实补丁断言零泄漏段）。**data 记录中 ≥16 字节的原厂子串为零（对 C 3.11
stock MAIN，构造保证 + 生成器自检 + 自动化测试三重确认）。** 2026-12-12
按 `stock_leak_stats` 相同的连续窗口合并规则，对 05.00.p1 补丁全部 data 记录
（6,875,066 B）对照 C 3.11 stock MAIN 完成重测，三档结果与 04.06.p1 补丁的
实测逐项一致（两补丁仅版本字节不同）。结果显示 16 字节重合为
0 段 / 0 B，12 字节 gram 残留为 3,538 段 / 47,449 B（占 data 总字节 0.69%），
8 字节 gram 残留为 19,087 段 / 192,467 B（占 data 总字节 2.80%）。这些残留
都是小于 16 字节短片段的巧合命中。

**对照范围如实说明（2026-12-11 溯源，已解除发布阻挡）**：上述
「≥16 字节原厂子串为零」的对照物是 C 3.11 stock MAIN。本机
`z8-qemu/.local/firmware/` 下的 `MAIN_0447n1.bi`、`MAIN_0448p0.bi`
经溯源确认为**作者实验构建**（fenestra-z8 from-stock 构建器以
04.47.n1 / 04.48.p0 版本号产出的早期实验，非 Nikon 原厂）：身份
串遵循项目家系命名（NN.NN.tag，与 spaf 04.47.l1、card-wav
04.23.w0、fenestra 04.06.p0 同族）；Build ID 为零（未盖章）；
96.5% / 98.1% 的改动区间与 fenestra r17 底座重合；Nikon 无任何
公开 Z8 固件使用 04.xx 编号。补丁 data 记录与它们的 ≥16 字节
重合（129,013 / 144,791 B）反映的是同一 fenestra/NFP 构建器
谱系的共同内容，不存在「无法从 C 3.11 复制的 Nikon 原厂代码」。

FENESTRA 卡文件（`fenestra-card-files.zip` 内容，来自 fenestra-z8
v71.7-r17 的 `research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/`）：

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `STARTUP-Z8.0` | 64 B | `2ec2832aba51a344eda779c13c4bbab56dde6ac82e270df276de7990cd477636` |
| `filmsim.wlm` | 32,540 B | `259f58db7f859e808829214675a76a37320e43b0b91706202abfe0eb1dd3817e` |
| `livephoto.wlm` | 15,860 B | `65a92348b4a963641c21e6674f42347646595ee294007e05d2160f670ba855f8` |
| `lut.wlm` | 15,624 B | `596e37ccfd957b595500206dd3a22a278c50210bdfd5d6493ac6c4e65eaecee2` |
| `portrait.wlm` | 7,348 B | `857a234dcafeec087bdcd01d6020f52e8638121e7513ee2b2cc6b78ec52d26b0` |
| `slotcard.wlm` | 56,552 B | `299a90e8706495d2bb47ba2431de980e93cdc9fa84f7c51d992f3b9176bc5d9f` |

`ZF_GRAIN.BIN` 不在发布范围内（需用户自行从 Zf 固件提取，颗粒功能未
验证）。

## 三、许可与分发注意

| 组件 | 许可证 | 对发布的影响 |
|---|---|---|
| `refs/z8-card-wav` vendor 子集 | GPL-3.0-only（整体；个别文件 GPL-3.0-or-later） | 套件包含其代码，套件作为组合作品须保持 GPL-3.0 相容分发；原样复制并保留 LICENSE、NOTICE 与逐文件来源声明，不得换成更宽松许可 |
| 预编译补丁中的修改字节 | 多来源混合 | data 记录的新字节是各层修改代码的机器码片段与主体识别模型权重（约 4.5 MB）：NFP v0.5.1 与 z8-card-wav v0.1.1 单元（GPL-3.0-only）、spaf v36-lite（GPL-3.0）、fenestra-z8 r17 贡献（CC BY-NC-SA 4.0）、本项目自有代码、expeed7-models 权重（见「主体识别模型权重」行）。对 C 3.11 的 ≥16 字节原厂子串为零（构造、生成器自检、自动化测试三重确认，见「补丁构成实测」）；GPL 部分对应源码公开可得（上游仓库钉版于 BASELINE.md + 本仓库）；fenestra 片段按 NC 条款须非商业分发、署名、保持其许可（免费 GitHub Release 满足） |
| FENESTRA 卡文件 | CC BY-NC-SA 4.0（fenestra-z8，权利人 YCX81 2026） | 允许非商业、署名、相同方式共享的再分发。zip 内附 fenestra-z8 的 `LICENSE`、`LICENSE-Z8.md`、`NOTICE`。EXCEPTIONS.md 的商业摄影豁免不覆盖销售软件或有偿刷机/激活/更新服务 |
| 图形界面程序用的 Qt 和 PySide6 | LGPLv3 | 程序动态链接 Qt 和 PySide6。单文件 exe 启动时把 Qt 动态库解压到临时目录。随程序带 LGPLv3 和 GPLv3 正文（`assets/LICENSE-LGPL-3.0.txt`、`assets/LICENSE-GPL-3.0.txt`），帮助窗口里写明并给出 Qt 和 PySide6 的源码地址。本项目公开完整源码和构建脚本（含 `-Mode standalone` 目录形态），用户可用自行编译的 Qt 或 PySide6 替换后重新构建，也可以直接从源码运行，满足 LGPLv3 第 4 节要求。与项目的 AGPL-3.0 相容 |
| 界面按钮矢量图标（`assets/github.svg`、`assets/help.svg`） | Primer Octicons 的 `mark-github-16` 与 `question-16`，MIT；GitHub 标志本身是 GitHub 的商标 | `github.svg` 只用来链接到本项目仓库且不改形；`help.svg` 用于打开帮助窗口 |
| 内嵌界面字体（`SarasaUiSC-Regular.ttf`、`SarasaUiSC-Bold.ttf`，来自 `be5invis/Sarasa-Gothic` v1.0.44） | SIL OFL 1.1 | 随单文件 exe 分发并附带 `assets/LICENSE-Sarasa-OFL-1.1.txt` 正文，在帮助窗口「组件与许可」末项展示；未加载时回退微软雅黑 UI |
| 本项目自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts/`、`tests/` 等） | **AGPL-3.0**（2026-12-11 选定，见根目录 LICENSE） | 不覆盖子模块（各自保留原许可）与固件产物 |
| 主体识别模型权重（expeed7-models，进入 p1 补丁 data 记录） | 无许可授予（该仓库无 LICENSE；权重派生自 Nikon 固件数据；来源仓库 YCX81/expeed7-models，其中 744_V3_CAL 与 750_CAL 两个文件由贡献者 RdWing 提交） | p1 补丁携带权重字节，分发即再分发该等派生数据；发布前须获得来源仓库权利人明确许可或由维护者显式接受风险（见下方决策记录）；钉版见 BASELINE.md，五个文件哈希见 docs/analysis/pcnnp-r17.md 与 src/z8aio/pcnnp.py 的 MODELS 表 |
| `Z_8_0311.bin` | Nikon 版权 | 不分发，用户自备 |
| spaf 子模块 `data/` | 上游 NOTICE 警告含 Nikon 衍生短字节序列 | 本发布不包含该目录；spaf 进入补丁的字节若为原厂子串会被 copy 指令化 |

补丁内 GPL 与 CC BY-NC-SA 片段共存于同一文件：GPL 家族禁止对分发
施加进一步限制，而 NC 恰是一种进一步限制，严格意义上两者无法同时
满足于「同一组合作品」的定性。本项目以「各片段保持各自许可、整包
非商业分发、全文署名、GPL 源码可得」执行，并把该定性问题如实列为
人工确认 1 的评估内容。

**维护者决策记录（2026-12-11，主体识别模型权重）**：主线烘焙方案已
由维护者知悉并接受——p1 的预编译补丁 data 记录携带 expeed7-models 权重字节（700、740、754 由 YCX81 提供，两个 CAL 文件由贡献者 RdWing 提供）
（换权差异约 4.5 MB），分发 p1 补丁即再分发该等派生自厂方固件数据的
权重。当前决定：p0 与 p1 的对外发布统一延后；换权探针的引导冒烟结果
仅作内部记录（docs/analysis/pcnnp-r17.md），不对外引用。当时列出的 p1 发布
前置项包括权利人条目入档、真机验证状态声明和 12/8 字节级 gram 残留重测。
2026-12-12 状态更新：04.06.p1 和五类主体识别模型均已通过真机验证，发布说明
与 README 改为声明这个结论。其他发布决定不因真机验证完成而自动改变。
后续如 YCX81 作出明确许可声明，以新声明为准。

## 四、发布前人工确认清单

发布前必须逐项确认，本文不代替这些决定：

1. **补丁分发的许可评估**（2026-12-11 维护者已决定分发补丁，本项
   落实执行细节）。补丁对 C 3.11 的 ≥16 字节原厂子串为零（构造、
   生成器自检、自动化测试三重确认，见「补丁构成实测」小节），Nikon
   版权问题已从设计上消除。剩余评估点：GPL 片段的源码对应（BASELINE.md 钉版 +
   本仓库，建议 Release 说明中逐项列明来源与许可）；fenestra 片段的
   NC/署名/相同方式共享义务（Release 说明署名 fenestra-z8 与上游
   链）；上表所述 GPL 与 NC 同文件共存的定性问题由维护者确认接受；
   「对照范围如实说明」小节所述 04.47/04.48 镜像来源的核实。**不
   提供** `main.main` 与最终升级包 `Z_8_AIO_0500p1.bin` 的直接下载
   （它们携带原厂内容，分发即回到补丁式发布要规避的问题）。
2. **项目 LICENSE：已选定 AGPL-3.0（2026-12-11，维护者确认）**。
   根目录已放置 `LICENSE`（GNU Affero General Public License v3）。
   覆盖范围：仓库自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts/`、`tests/`、
   `rules/`、`docs/`、`tools-src/`）。**不**覆盖：各子模块（保留
   各自许可：z8-card-wav GPL-3.0-only、fenestra-z8 CC BY-NC-SA
   4.0、spaf GPL-3.0、NFP GPL-3.0-only、nikon-fw-key-tool GPL-3.0、
   z8-qemu GPL-2.0-or-later）、原厂固件、构建产物。AGPLv3 §13
   第二段允许把 AGPL 作品与 GPLv3 作品合并为单一组合作品并分发，
   因此与套件内 vendored z8cardwav 代码相容。
3. **Release 标签与一致性**。标签为 `v1.0.0/05.00p1`（工具版本与固件身份的
   复合形式），命令行套件名跟 GUI 工具版本；发布说明、`release-manifest.json`、
   脚本内版本与产物文件名同源于固件冻结值（固件身份 05.00.p1），后者作为内嵌
   内容线在发布说明中单独写明。
4. **z8-qemu 子模块钉版提交未推送**（维护者确认暂不推送）。`z8-qemu`
   钉在本地分支 `feature/experimental-grown-main` 尖端（`ac94090`），
   未推送到 GitHub。全新克隆的开发者无法完整复现开发构建（用户套件
   不受影响，套件不含 z8-qemu）。推送时机由维护者另行决定。
5. **Nikon 官方下载途径——已裁决（2026-12-11，维护者）**：接受现状。官方
   C 3.11 页面疑似下线（NikonFirmwarePatch issue #11 记录 2026-10-29 起
   各语言版本 404，当前主推 C 3.12），用户自行通过可信渠道取得恰好的
   C 3.11 原包；工具按 SHA-256 与包结构双重校验，仅接受 C 3.11，任何
   其他版本被拒绝。发布说明如实写明官方页面下线事实与「必须恰好
   C 3.11」的约束。本项不再是发布阻挡项。
6. **主体识别模型权重的再分发许可**（04.06.p1 新增）。当前预编译补丁（05.00.p1，
   内容相同）携带
   expeed7-models 权重字节（700、740、754 由 YCX81 提供，两个 CAL
   文件由贡献者 RdWing 提供）：发布前须获得来源仓库权利人明确许可，
   或由维护者显式接受再分发风险（见第三节维护者决策记录）。
7. **真机验证声明（沿用 04.06.p1 结论）**。04.06.p1 和五类主体识别模型均已通过
   真机验证；05.00.p1 内容与 04.06.p1 相同（仅版本标识不同），并已通过 z8-qemu 冒烟
   （2026-12-12，208 项检查）。发布说明与 README 须按这个口径表述，不把真机验证列为待办。
8. **12/8 字节级 gram 残留重测（已完成，2026-12-12）**。已按
   `stock_leak_stats` 相同的连续窗口合并规则，对 05.00.p1 补丁全部 data 记录
   （6,875,066 B）对照 C 3.11 stock MAIN 完成重测。16 字节重合为 0 段 / 0 B，
   12 字节残留为 3,538 段 / 47,449 B，8 字节残留为 19,087 段 / 192,467 B
   （详见「补丁构成实测」）。本项不再属于发布待办。
9. **套件 README 模板同步（已完成，2026-12-12）**。`_kit_readme` 模板已改为真机验证完成
   口径（五类主体识别模型检测效果随 04.06.p1 通过真机验证；当前版本内容相同，仅版本标识不同），
   章节引用更新为用户指南第六、七节；套件已按 `build/z8-modfusion-kit-v1.0.0` 重新组装并核对
   （README 措辞与内附补丁哈希），`test_kit_readme_attributes_model_weights` 同步通过。
10. **GUI 许可清单与构建记录同步（重编与自检已完成，2026-12-12；待桌面人工验收）**。
    v1.0.0 exe 已重编（`z8-modfusion-gui-v1.0.0-win64.exe`，46,977,024 字节，SHA-256
    `f1c68b1c…`），隔离 `--verify-bundle --stock` 四项自检全部 PASS（生成哈希等于
    05.00.p1 冻结值 `12290f9f…`），`docs/analysis/gui-exe-build.md` 已补 v1.0.0 重编
    记录（v0.0.1 历史记录保留原文）。剩余发布前项为 Windows 真实桌面双击交互人工验收。

## 五、组装步骤（发布执行时照做）

前置：本仓库处于要发布的提交上，子模块 `refs/z8-card-wav` 已检出，
`build/aio/main.main` 为冻结版本（SHA-256 与 `release-manifest.json`
一致），`build/inputs/stock_main.bi` 为基准版本（2b43a31c…）。

第一步，生成预编译补丁（约 10 秒，含应用自检）：

```sh
uv run python scripts/build_release_patch.py
```

脚本打印补丁的 size 与 sha256；若与 `release-manifest.json` 不一致，
先更新 manifest 并提交，再继续。

第二步，组装套件目录（含补丁、vendor 子集、脚本、manifest）：

```sh
uv run python scripts/build_release_kit.py build/z8-modfusion-kit-v1.0.0
```

脚本会逐文件对照上游 `source-manifest.json` 核对 vendor 文件哈希、
校验复制一致性，附带 `inputs/Z_8_AIO_0500p1.patch`，并在
`build/z8-modfusion-kit-v1.0.0/` 生成 `SHA256SUMS.txt`（覆盖套件内全部文件）。

第三步，从 `build/z8-modfusion-kit-v1.0.0` 生成 zip（带顶层目录，Linux 示例）：

```sh
cd build && zip -qr z8-modfusion-kit-v1.0.0.zip z8-modfusion-kit-v1.0.0
```

Windows（PowerShell，在 `build` 内）：

```powershell
Compress-Archive -Path z8-modfusion-kit-v1.0.0 -DestinationPath z8-modfusion-kit-v1.0.0.zip
```

第四步，准备 FENESTRA 卡文件包：从 `refs/fenestra-z8`（v71.7-r17 检出）
复制上表六个文件与 `LICENSE`、`LICENSE-Z8.md`、`NOTICE` 到一个
`fenestra-card-files/` 目录并压缩为 `fenestra-card-files.zip`。

第五步，构建图形界面程序（在 Windows 上做）：

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本打印产物的大小和 SHA-256。把 `build/gui/` 里的 exe 复制到本地
临时目录，运行 `z8-modfusion-gui-v1.0.0-win64.exe --verify-bundle <报告路径> --stock <Z_8_0311.bin 的路径>`，
确认报告里资源、界面、z8cardwav、生成四项都是 PASS（带 `--stock` 会用
编译后的程序把生成流程真跑一遍，核对输出的 SHA-256）。构建细节见
[docs/analysis/gui-exe-build.md](analysis/gui-exe-build.md)。

第六步，为全部资产生成 `SHA256SUMS.txt` 并人工核对每个值与
`release-manifest.json`、上表一致。

第七步，创建 Release：标签 `v1.0.0/05.00p1`，发布说明引用
[docs/release-user-guide.md](release-user-guide.md) 与
[BASELINE.md](../BASELINE.md)，上传上述资产（不含 `main.main` 与最终
升级包）。发布说明中的哈希以 `SHA256SUMS.txt` 为准，并按人工确认 1
列明补丁片段的来源与许可。
