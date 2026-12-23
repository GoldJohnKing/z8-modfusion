# Release 资产清单（补丁式发布）

本文是 GitHub Release 的资产准备清单：每个文件的用途、来源与分发许可状态。
发布执行时按「组装步骤」操作，产物哈希以组装输出为准。本文不创建 Release，
只做发布准备。

发布版本一致性约束分两条来源：Release 标签与命令行套件名跟 GUI 工具版本
（复合形式见「发布前人工确认清单」第 3 项）。发布说明、`release-manifest.json`、
脚本内版本信息与产物文件名同源于固件冻结值，固件身份（版本号、Build ID、
升级包哈希）以 `release-manifest.json` 为准，本文不抄录。真机验证状态看
清单的 `device_verified` 字段，签收结果写进发布提交说明。

发布形态（维护者决定）：只分发预编译补丁，不分发任何携带原厂固件内容的
二进制。补丁的 copy/data 记录设计使原厂内容不出现在补丁中（≥16 字节的原厂
子串一律编码为「从用户原厂文件复制」的指令）。用户自备官方 C 3.11 原厂包，
在本地应用补丁生成升级包。

## 一、推荐资产

| 资产名称 | 格式 | 用途 | 是否公开分发 |
|---|---|---|---|
| `z8-modfusion-gui-<版本>-win64.exe` | exe | Windows 图形界面程序，内嵌数据目录与预编译补丁；构建方法见 [gui-exe-build.md](analysis/gui-exe-build.md)，产物哈希以 Release 的 `SHA256SUMS.txt` 为准 | 是 |
| `z8-modfusion-kit-<版本>.zip` | zip | 高级用户备用的命令行固件生成套件：脚本、预编译补丁、`card-models.json`、vendor 封包代码和 manifest。套件不带模型文件 | 是（补丁不含原厂内容） |
| `Z_8_AIO_0501p1.patch` | bin | 预编译补丁（不含对焦优化模型，套件内已附带，单独资产供重新下载）。大小与 SHA-256 见 `release-manifest.json` | 是 |
| `card-models.json` | json | 卡上模型文件清单：`FWEXT` 里的固定文件名、各类别的可选版本与默认选择、每个模型文件的大小和 SHA-256。手动往 `FWEXT` 复制模型文件的用户按它核对 | 是 |
| `SHA256SUMS.txt` | 文本 | 全部资产的 SHA-256 清单，组装时生成 | 是 |

不提供直接下载的最终升级包：它携带原厂固件内容（四个原厂模块与大部分
原厂 MAIN 字节），分发它就回到补丁式发布要规避的问题。用户按指南自行
生成并验证。

`card-models.json` 由 `scripts/build_release_patch.py` 从 `rules/card-assets.json`
和模型目录（`z8aio.catalog`）生成，写在补丁旁边（`build/aio-z8ext/`），
不入 git。入库的 `release-manifest.json` 记它的大小和 SHA-256。

## 二、文件归类

| 类别 | 文件 | 说明 |
|---|---|---|
| 套件自带 | `scripts/release_firmware.py`、`src/z8aio/{__init__,identity,envelope,writeset,release}.py`、`refs/z8-card-wav/` vendor 子集、`release-manifest.json`、`LICENSE`、`docs/release-user-guide.md`、`README.txt`、`inputs/README.txt` | 生成与验证工具本体。套件布局与仓库一致，套件内入口是 `python scripts/release_firmware.py`（`uv run z8aio` 入口只在仓库开发环境可用） |
| 套件自带 | `refs/z8-card-wav/` vendor 子集 | 上游 GPL-3.0-only 代码原样复制，不修改。组装时逐文件对照上游 `source-manifest.json` 核对哈希 |
| 套件自带 | `inputs/Z_8_AIO_0501p1.patch`、套件根目录的 `card-models.json` | 预编译补丁（copy/data 记录，二进制流 + zlib）和卡上模型文件清单。用户侧流程不读 `card-models.json`，它只按清单核对大小和哈希 |
| 图形界面程序自带 | `src/z8aio_gui/`、`src/z8aio/` 用户侧模块、`refs/z8-card-wav/` vendor 子集、图标、PySide6 运行时、本项目用 LLVM-MinGW 精简构建的 Windows 版 FFmpeg（`z8aio_gui_data/ffmpeg.exe`，源码环境使用系统 PATH 中的 ffmpeg）、与套件相同的补丁和 `card-models.json`、`card-assets.json`、`model-info.json`、模型文件（`models/` 下，相对路径与 `card-assets/` 相同）、两份配套工具离线网页、NikonFirmwarePatch 的视频后期 F LUT 压缩包、两份使用手册、内嵌字体与许可文本 | 由 `scripts/build_gui_exe.ps1` 经白名单暂存打包（DLL 与插件清单见 [gui-exe-build.md](analysis/gui-exe-build.md) 第四节）。数据目录按白名单逐项核对大小和 SHA-256，方法见 [gui-exe-build.md](analysis/gui-exe-build.md)。许可原文都在帮助窗口的许可弹窗里查看 |
| 用户自取 | `Z_8_0311.bin` | 用户自行取得（必须恰好 C 3.11）。原厂固件不得随本项目分发，它既是封包骨架也是补丁基底，工具会按哈希与结构双重校验 |
| 本地保留，不入 git | `card-assets/`、`manuals/`、`build/inputs/lut/` 下的 F LUT 压缩包、`build/aio-z8ext/` | 图形界面数据构建的输入。构建前要备齐，缺失时 `build_gui_data.py` 报错并停下 |
| 绝不分发 | `Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`、`build/inputs/key.json`、`build/inputs/stock_main.bi`、`build/aio-z8ext/main.main`、`build/` 全部中间产物、卡镜像 | 密钥恢复与开发流水线专用，用户流程不需要 |

### 卡上资源文件（`rules/card-assets.json`）

`card-assets/` 下的文件分五个子目录：`ipu/`（主体识别主路模型）、
`neupro_s/`（QData 文件、鸟眼精修与 VIP 人脸识别）、`core2_hd/`（Core 2
副路高清模型）、`arm64/`（CPU 辅助与人体续追模型）、`filmsim/`
（`ZF_GRAIN.BIN`）。清单 `rules/card-assets.json` 入库，文件本身不入库。
清单逐文件记录路径、大小、SHA-256、来源、投放名、类别和版本。文件头按
魔数分派校验：`Z8M1` 头的按槽号核对（槽号在 +0x08），`BC2U`、`M1U3`、
`Z8BD`、`Z8FA`、`Z8L5` 的只核对魔数；`M1U480.BIN` 有两种魔数（M1U3 与
BC2U，对应两个规格）。逐文件的哈希不抄进本文，以清单为准。

### 内嵌的使用手册

两份 PDF 手册的作者是 z8-extended 的作者 YCX81，版权归他。本项目随图形
界面程序分发，PDF 内容不改，数据构建时改用 ASCII 文件名并核对大小和
SHA-256（期望值记在 `src/z8aio_gui/companion_tools.py`）。源文件在
`manuals/` 下，不入 git。点击「打开」时，程序把 PDF 释放到本机缓存目录后
交给系统默认程序。

### 卡上目录的升级说明

z8-extended 在卡上同时有 `FWEXT` 和 `FENESTRA` 两个目录时，配置从
`FWEXT` 读，只有一个例外：4 个人脸模型文件在 `FWEXT` 里凑不齐、
`FENESTRA` 里齐全时，这 4 个文件转到 `FENESTRA` 读。存储卡上只有旧版
`FENESTRA` 文件夹而没有 `FWEXT` 时，图形界面程序在生成或更新模型写入前
自动把 `FENESTRA` 改名为 `FWEXT`，里面的 `.CFG` 配置文件和 `LUTS` 里的
LUT 文件保留，固件继续读取；两个文件夹并存时程序警告并保留 `FENESTRA`
不动（相机只读 `FWEXT`），建议自行删除闲置的 `FENESTRA`。手动管理文件的
用户把 `FENESTRA` 目录整个改名为 `FWEXT` 即可。内嵌的滤镜槽管理工具在
打包时改成只认 `FWEXT`（见第三节）。

## 三、许可与分发注意

| 组件 | 许可证 | 对发布的影响 |
|---|---|---|
| z8-extended（底座，`refs/z8-extended`） | GPL-3.0-only，NOTICE 带署名条款 | 预编译补丁的 data 记录里包含它的机器码。NOTICE 按 GPL 第 5 节和第 7(b) 条要求再分发时保留版权声明、注明基于 YCX81/z8-extended、标明修改和日期，并以 GPL-3.0-only 公开对应源码。本项目对它只做整合和适配，没有修改它的文件，源码在本仓库和上游的固定提交（见子模块索引）。图形界面数据目录带 `z8-extended-LICENSE` 和 `z8-extended-NOTICE.md`，帮助窗口「组件与许可」页有署名。与项目的 AGPL-3.0 相容 |
| `refs/z8-card-wav` vendor 子集 | GPL-3.0-only（整体，个别文件 GPL-3.0-or-later） | 套件包含其代码，套件作为组合作品须保持 GPL-3.0 相容分发。原样复制并保留 LICENSE、NOTICE 与逐文件来源声明，不得换成更宽松许可 |
| 预编译补丁中的修改字节 | 多来源混合，全部是 GPL 家族 | 补丁不含对焦优化模型权重。data 记录的新字节是各层修改代码的机器码片段（z8-extended 与 NikonFirmwarePatch 单元、z8-card-wav 单元、spaf 和本项目自有代码，各自许可见本表对应行）。对 C 3.11 的 ≥16 字节原厂子串为零（构造、生成器自检、自动化测试三重确认）。对应源码都公开可得（上游仓库的固定提交见子模块索引和本仓库） |
| 图形界面程序用的 Qt 和 PySide6 | LGPLv3 | 程序动态链接 Qt 和 PySide6。单文件 exe 启动时把 Qt 动态库解压到临时目录。随程序带 LGPLv3 和 GPLv3 正文，帮助窗口里写明并给出 Qt 和 PySide6 的源码地址。本项目公开完整源码和构建脚本（含 `-Mode standalone` 目录形态），用户可用自行编译的 Qt 或 PySide6 替换后重新构建，也可以直接从源码运行，满足 LGPLv3 第 4 节要求。与项目的 AGPL-3.0 相容 |
| 音频解码内嵌精简 FFmpeg | LGPL-2.1-or-later | 本项目用固定源码哈希的 FFmpeg 源码与 LLVM-MinGW 工具链构建（构建脚本 `scripts/build_ffmpeg_slim.py`，步骤嵌入 `scripts/build_gui_exe.ps1`）。随图形界面程序原样分发未修改的 FFmpeg 源码构建产物，启用 GPL 组件、外部编码库、视频解码、网络和硬件加速均为否。随程序内嵌 `assets/LICENSE-LGPL-2.1.txt` 和 `assets/FFmpeg-NOTICE.md`，并在帮助窗口「组件与许可」中展示。与项目 AGPL-3.0 相容 |
| 界面按钮矢量图标 | Primer Octicons，MIT。GitHub 标志本身是 GitHub 的商标 | `github.svg` 只用来链接到本项目仓库且不改形，`help.svg` 用于打开帮助窗口 |
| 内嵌正文界面字体（Sarasa UI SC，来自 `be5invis/Sarasa-Gothic`） | SIL OFL 1.1 | 随单文件 exe 分发并附带许可正文，在帮助窗口「组件与许可」中展示。未加载时回退微软雅黑 UI |
| 内嵌等宽字体（Cascadia Mono，来自 `microsoft/cascadia-code`，字体二进制存放在 gitignored 的 `build/inputs/fonts/`） | SIL OFL 1.1 | 随单文件 exe 分发并附带许可正文，在帮助窗口「组件与许可」中展示。帮助页代码和许可正文始终使用该字体，不声明系统回退 |
| 配套工具 Nikon Slot Manager（`refs/nikon-slot-manager`，内嵌为 `tools/Nikon-Slot-Manager.html`） | MIT（版权归 YCX81。文件内另含第三方 MIT 许可区块） | 打包时有改动：`scripts/build_gui_data.py` 先核对源文件，再把目录名相关的 `FENESTRA` 字样换成 `FWEXT`（目录名、正则和导出文件名），变量名和界面文字里的其他写法不动。改写结果的哈希记在 `src/z8aio_gui/companion_tools.py`，冻结程序的自检按它核对。改动不进上游仓库。改写后工具只认 `FWEXT`。随程序内嵌 `nikon-slot-manager-LICENSE`，并在帮助窗口「组件与许可」中展示。与项目 AGPL-3.0 相容 |
| 配套工具 LUT → NP3（`refs/lut-to-np3`，内嵌 `tools/LUT-to-NP3.html`） | 无许可授予（来源仓库没有 LICENSE 文件） | 随图形界面程序原样离线分发。帮助窗口保留署名、说明和仓库链接，不提供许可按钮。发布前须获得来源仓库权利人明确许可，或由维护者显式接受再分发风险 |
| 配套工具视频后期 F LUT 包（NikonFirmwarePatch 的 Release 资产，内嵌为 `tools/` 下的压缩包） | GPL-3.0-only | 随图形界面程序原样再分发，不修改。压缩包自带 LICENSE 与 NOTICE.md。构建期校验大小与 SHA-256。与项目 AGPL-3.0 相容 |
| 使用手册（z8-extended 作者的两份 PDF，内嵌为 `manuals/` 下的两个文件） | 版权归 YCX81。本项目不改动 PDF 的内容 | 随图形界面程序分发。数据构建核对大小和 SHA-256。帮助窗口「组件与许可」页有一行「z8-extended 使用手册」，列出作者和上游仓库 |
| 在线工具色彩图鉴（Chroma Atlas） | 不适用（程序只内嵌它的网址，不内嵌它的任何内容） | 点击「打开」后由系统默认浏览器打开在线网页，需要联网。程序不分发该工具的页面、数据或文件 |
| 本项目自有代码（`src/z8aio`、`src/z8aio_gui/`、`scripts/`、`tests/` 等） | AGPL-3.0（见根目录 LICENSE） | 不覆盖子模块（各自保留原许可）与固件产物。AGPLv3 第 13 条第二段允许把 AGPL 作品与 GPLv3 作品合并为单一组合作品并分发，因此与套件内 vendored z8cardwav 代码相容 |
| 对焦优化模型权重（expeed7-models 的全部文件，作为独立文件随图形界面程序分发） | CC BY-NC-SA 4.0 加摄影商用例外（LICENSE、EXCEPTIONS.md、NOTICE.md，权利人 YCX81，CAL 档含贡献者 RdWing 的校准） | 固件不含模型，分发模型文件即再分发该仓库的权重。再分发须署名指向 YCX81/expeed7-models、保留三份许可文件、标明修改、保持非商用（装进相机拍商业作品获例外）、衍生权重同许可。三份许可文件随图形界面数据目录分发并在帮助窗口「组件与许可」展示，满足署名要求。其中 TRUNK1 与贴吧 E7.5-preview 发布的同名文件相同 |
| `ZF_GRAIN.BIN`（`card-assets/filmsim/`，随图形界面程序分发） | Nikon 版权。它是从尼康固件提取的相机素材 | z8-extended 不分发它（它的 NOTICE 写明不分发从相机提取的素材）。本项目把它随图形界面程序分发，没有它的分发许可，分发风险由维护者承担（见下方维护者决策） |
| `Z_8_0311.bin` | Nikon 版权 | 不分发，用户自备 |
| spaf 子模块 `data/` | 上游 NOTICE 警告含 Nikon 衍生短字节序列 | 本发布不包含该目录。spaf 进入补丁的字节若为原厂子串会被 copy 指令化 |

维护者决策（主体识别模型权重与相关素材）：模型不进固件与补丁，作为独立
文件随图形界面程序分发。expeed7-models 的权重按 CC BY-NC-SA 4.0 加摄影
商用例外的再分发要求处理：署名指向 YCX81/expeed7-models、随程序保留
LICENSE、EXCEPTIONS.md 与 NOTICE.md、保持非商用、衍生权重同许可；其中
TRUNK1 与贴吧 E7.5-preview 发布的同名文件相同。剩余的无许可分发风险项为
`ZF_GRAIN.BIN` 与 LUT → NP3，由维护者承担。发布前仍须逐项确认：权利人
条目入档、真机验证状态声明、12/8 字节级 gram 残留重测（该项随每次补丁
实测，结果进发布提交说明）。

## 四、发布前人工确认清单

发布前必须逐项确认，本文不代替这些决定：

1. 补丁分发的许可评估（维护者已决定分发补丁，本项落实执行细节）。补丁对 C 3.11 的 ≥16 字节原厂子串为零，Nikon 版权问题已从设计上消除。剩余评估点：GPL 片段的源码对应（本仓库的子模块固定，建议 Release 说明中逐项列明来源与许可）。z8-extended NOTICE 的三项要求（版权声明、修改标注、GPL-3.0-only 源码）要在 Release 说明里写明。不提供 `main.main` 与最终升级包的直接下载。
2. 项目 LICENSE：AGPL-3.0（维护者确认），根目录 `LICENSE`。覆盖范围：仓库自有代码（`src/z8aio`、`src/z8aio_gui/`、`scripts/`、`tests/`、`rules/`、`docs/`、`tools-src/`）。不覆盖各子模块（各自保留原许可：z8-extended GPL-3.0-only、z8-card-wav GPL-3.0-only、spaf GPL-3.0、NFP GPL-3.0-only、nikon-fw-key-tool GPL-3.0、z8-qemu GPL-2.0-or-later、nikon-slot-manager MIT）、原厂固件、构建产物。
3. Release 标签与一致性。标签为 GUI 工具版本与固件身份的复合形式（模板：`v<GUI 工具版本>/<固件身份去掉分隔点>`，例如 `v1.1.0/05.01p1`），命令行套件名跟 GUI 工具版本。发布说明、`release-manifest.json`、脚本内版本与产物文件名同源于固件冻结值（固件身份以清单为准，后者作为内嵌内容线在发布说明中单独写明）。发布说明要写明本版 Build ID 与升级包 SHA-256（以 `SHA256SUMS.txt` 为准），并提醒存储卡上有旧 `FENESTRA` 文件夹的用户按「卡上目录的升级说明」处理。
4. z8-qemu 子模块。子模块索引固定 `z8-qemu` 在分支 `feature/experimental-grown-main` 上的提交，本地的远端跟踪分支包含这个提交。推送状态由维护者在发布前再确认一次。用户套件不受影响，套件不含 z8-qemu。
5. Nikon 官方下载途径（已裁决，维护者接受现状）：官方 C 3.11 页面已下线，用户自行通过可信渠道取得恰好的 C 3.11 原包。工具按 SHA-256 与包结构双重校验，只接受 C 3.11。发布说明如实写明官方页面下线事实与「必须恰好 C 3.11」的约束。
6. 卡上文件的再分发许可。图形界面程序携带模型文件、`ZF_GRAIN.BIN` 和两份使用手册：expeed7-models 的模型文件已有明确许可（CC BY-NC-SA 4.0 加摄影商用例外，三份许可文件随数据目录分发）；`ZF_GRAIN.BIN` 与 LUT → NP3 是剩余的无许可风险项，发布前由维护者确认接受（见第三节维护者决策）。
7. 真机验证声明。按 `release-manifest.json` 的 `device_verified` 如实声明。用户按 [真机分阶段刷写方案](plan-device-stages.md) 执行并签收后，才把它改为 `true`，签收结果写进发布提交说明。
8. 12/8 字节级 gram 残留重测。方法：按 `z8aio.release.stock_leak_stats` 的连续窗口合并规则实测（相邻命中位置差 1 且同属一条 data 记录时并为一段）。对照物只算 C 3.11 的 stock MAIN；`z8-qemu/.local/firmware/` 下 04.xx 编号的镜像是作者实验构建，不是 Nikon 原厂，不计入泄漏判定。结果进发布提交说明与补丁头的 `stock_leak_check` 字段。本项不属于发布待办。
9. 全量测试。发布前跑 `uv run pytest -o addopts=`，全部通过才继续。
10. 套件组装（待做）。`_kit_readme` 的真机验证表述由清单的 `device_verified` 控制。按第五节步骤用新补丁和 `card-models.json` 组装并校验。
11. GUI 程序重新构建与验收。按 [gui-exe-build.md](analysis/gui-exe-build.md) 的方法构建并跑 `--verify-bundle` 与 `--verify-bundle --stock` 自检。构建前要备齐 F LUT 压缩包、`card-assets/`、`manuals/` 和 `build/aio-z8ext/`。

## 五、组装步骤（发布执行时照做）

前置：本仓库处于要发布的提交上，子模块已检出（至少 `refs/z8-card-wav`、`refs/z8-extended`、`refs/NikonFirmwarePatch`、`refs/expeed7-models`、`refs/nikon-slot-manager`、`refs/lut-to-np3`、`z8-qemu`），`build/aio-z8ext/main.main` 为冻结版本（SHA-256 与 `release-manifest.json` 一致），`build/inputs/stock_main.bi` 为基准版本，`card-assets/` 和 `manuals/` 的文件与清单一致。

第一步，生成预编译补丁（本机约 40 秒，含应用自检）。脚本先把同名的旧产物移入带 Build ID 的存档目录，再写出补丁、`card-models.json`，并把实测值写回 `release-manifest.json`：

```sh
uv run python scripts/build_release_patch.py
```

脚本打印补丁的 size 与 sha256。它与 `release-manifest.json` 不一致时，先弄清原因再继续。注意：脚本每次运行都把 `device_verified` 写回 `false`，签收改 `true` 要在最后一次脚本运行之后做。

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

第四步，构建图形界面程序（在 Windows 上做）。先确认 `build/inputs/lut/` 下的 F LUT 压缩包、`card-assets/`、`manuals/` 和 `build/aio-z8ext/` 都在：

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本打印产物的大小和 SHA-256。把 `build/gui/` 里的 exe 复制到本地临时目录，运行 `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <报告路径> --stock <Z_8_0311.bin 的路径>`，确认报告里资源、界面、z8cardwav、生成四项都是 PASS（带 `--stock` 会用编译后的程序把生成流程真跑一遍，核对输出的 SHA-256）。构建细节见 [gui-exe-build.md](analysis/gui-exe-build.md)。

第五步，为全部资产生成 `SHA256SUMS.txt` 并人工核对每个值与 `release-manifest.json`、第一步的脚本输出一致。

第六步，创建 Release：标签按确认清单第 3 项的复合形式，发布说明引用 [release-user-guide.md](release-user-guide.md)，上传上述资产（不含 `main.main` 与最终升级包）。发布说明中的哈希以 `SHA256SUMS.txt` 为准，按确认清单第 1 项列明补丁片段的来源与许可，并写明 z8-extended NOTICE 要求的署名。
