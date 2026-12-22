# Z8 ModFusion

## 项目简介

Z8 ModFusion 是一个面向 Nikon Z8 的第三方固件整合项目。它以官方固件 C 3.11 为基础，把多个公开的功能扩展和优化补丁整合到同一个升级包中。

当前固件版本为 5.01（内部版本身份为 05.01.p1），相机“固件版本”页显示为 05.01。本版以 z8-extended 的 C 4.71 为底座（作者 YCX81，提交 `80f3a63`，底座内部身份 `04.71.p3`，底座 Build ID `0xABB06030`），NikonFirmwarePatch v0.5.2 已经在这个底座里。合成的 Build ID 是 `0x5503F436`，升级包 `Z_8_AIO_0501p1.bin` 是 99,118,352 字节，SHA-256 是 `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba`。对焦优化模型不再写进固件，改由存储卡 `FWEXT` 目录里的文件提供，图形界面程序按用户的选择把文件放进去。本版通过了 z8-qemu 自动化冒烟（V1 到 V4，含 `SAFE.FLAG` 在三个位置的旁路、老卡兼容和空 `FWEXT` 卡激活）和快速测试套件。本版没有上过真机，模拟器里的交互核验也没有做，`release-manifest.json` 的 `device_verified` 是 `false`。验证记录见 [人工核验清单](docs/manual-verification.md) 与 [真机分阶段刷写方案](docs/plan-device-stages.md)。

本项目与 Nikon 没有任何关联，也未获得 Nikon 的认可或支持。这不是官方固件。

## 功能概览

本项目目前整合的主要功能包括：

- z8-extended 扩展（提交 `80f3a63`，C 4.71）：入口在“设定菜单”第 0 行 `Z8 扩展设置`，根页有 10 行，提供连续实况照片、胶片模拟与三风格高光柔焦 HDF、实时 3D LUT 调色、C64 Picture Control 滤镜槽、竖屏录像、原生慢与快动作 S&Q、人脸优先与注册、AI 对焦策略，另带只读诊断页和每行的帮助页。固件自带默认的胶片颗粒数据，卡上放 `ZF_GRAIN.BIN` 时优先用卡上的。
- NikonFirmwarePatch v0.5.2：N-RAW 3:2 / Open Gate、N-RAW 四档画质、ProRes 画质选项、H.265 码率控制、变形宽银幕反挤压显示、N-Log / S-Log3 / Log3G10 三种 Log 曲线、SDR HEIF、4:3 / 2.39:1 / 65:24 照片画幅、机内 Pixel Shift 像素位移合成、RAW 不裁切、C15 / C30 / C60 / C120 RAW 预拍。
- 单点 AF 主体侦测（单点 AF 模式下使用主体识别引擎，对焦框与主体识别框同时显示）。
- 对焦优化模型：人物、动物、鸟类、车辆、飞机五类主体识别模型，以及自动模式动物和自动模式车辆两类对象分类模型，各有几个可选版本。模型文件由图形界面程序放进存储卡的 `FWEXT` 目录，固件从卡上读取。
- 存储卡自定义 WAV 快门音，配图形界面里的快门声剪辑工具。

完整功能说明、截图和项目来源见 [Z8 ModFusion 功能清单](docs/feature-catalog.md)。

## 使用说明

普通用户使用 Windows 图形界面程序生成固件，不需要安装 Python，不需要克隆本仓库，也不需要执行命令行。

1. 打开本仓库的 GitHub Releases 页面，下载 `z8-modfusion-gui-v1.1.0-win64.exe` 和 `SHA256SUMS.txt`，并核对下载文件的 SHA-256。程序文件名在换底座前后不变，都是 `z8-modfusion-gui-v1.1.0-win64.exe`。本版的构建靠 `SHA256SUMS.txt` 里的程序哈希和它生成的升级包哈希 `89e9f3dc` 识别。此前构建的同名程序生成的是旧版固件（r32 底座的构建生成 `1abff5b6…`，r31 底座的构建生成 `e58a94fc…`），不是本版。
2. 自行取得官方 `Z_8_0311.bin`。文件必须恰好是 C 3.11，其他版本会被程序拒绝。
3. 双击运行图形界面程序，选择官方 `Z_8_0311.bin`，按需在「自定义对焦优化模型」卡片里选各类模型的版本，然后点击“生成并校验”。
4. 校验通过后，把 `out` 文件夹里的 `.bin` 升级包和 `FWEXT` 文件夹复制到存储卡根目录。`FWEXT` 里是这次选定的模型文件和 `ZF_GRAIN.BIN`。卡上只保留一个用于升级的 `.bin` 文件。
5. 在相机中进入“设定菜单 → 固件版本 → 升级”，按屏幕提示完成升级，然后确认版本显示为 05.01（对应内部身份 05.01.p1）。

存储卡上已有旧版的 `FENESTRA` 文件夹时（r32 或 r31 底座的 05.01.p1、05.00.p1），先把卡上的 `FENESTRA` 文件夹整个删掉，两个文件夹不要并存。需要保留里面的 `.CFG` 配置文件和 `LUTS` 里的 LUT 文件时，删掉之前先备份，之后把它们拷进新的 `FWEXT` 文件夹，固件会继续读取。然后把 `out` 文件夹里的 `FWEXT` 文件夹复制到存储卡根目录。

版本号与 r32、r31 底座的 05.01.p1 都相同，相机“固件版本”页分不出新旧。按上游文档，诊断页第 1 行的固件字样是 `C 4.71r2 AI+S&Q EL1`，这行文字在合成 MAIN 的偏移 `0x6E1FD`，本项目没有改它。r32 底座的版本显示 `C 4.17 Pure EL1 +USB`，r31 底座的版本显示 `C 4.16`。要确认刷入的是本版，用 `out\verification.json` 里的 Build ID `0x5503F436` 和升级包的 SHA-256。

固件版本号仅作为版本标识，无实际意义，不影响功能和刷机流程。Nikon Z8 允许任意升级和回退，不受版本号影响。

扩展功能靠存储卡上的 `FWEXT` 文件夹启用，存储卡上不再需要 `STARTUP-Z8.0` 和 `.wlm` 文件。

图形界面程序顶部还可以切换到“配套工具”，离线打开滤镜槽管理（Nikon Slot Manager）与 LUT 转 NP3 工具（LUT → NP3）。前者用于管理存储卡 `FWEXT` 目录中的 C-10 到 C-64 滤镜槽，后者用于将 `.cube` 文件转换为 `.NP3` 配方。同一页面内嵌了 NikonFirmwarePatch 发布的视频后期 F LUT 包，点击“打开”后由系统默认程序打开。页面最后是「使用手册」区，收录 z8-extended 作者 YCX81 编写的两份 PDF 手册，点击“打开”后由系统默认程序打开。在线工具色彩图鉴（Chroma Atlas）在系统默认浏览器中打开，这个工具需要联网。配套工具页的最大高度与固件生成页选中固件并展开「自定义对焦优化模型」区域时一致，内容超出时可用鼠标滚轮滚动。

内置的“快门声剪辑工具”可以拖放或打开音频和视频，并从视频自动提取音轨。窗口在波形上用起止手柄选择最长 1.5 秒的片段，也可以试听处理结果并导出到程序目录的 `CUSTOM_SOUND` 文件夹。波形右下角有放大、缩小、自适应和播放预览图标按钮。滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽可以平移视图。拖动高亮选区可以同时平移起点和终点，选区总时长保持不变。导入较长的视频或音频时，裁剪区域会显示旋转动画和取消按钮，音轨解析和波形生成在后台完成。程序内嵌精简构建的 FFmpeg 9.0.2，不需要另行安装。导出的文件为 48 kHz、立体声、16-bit PCM WAV，首尾自动添加 2 ms 淡入淡出，并把峰值统一到 -0.3 dBFS。

图形界面程序会生成升级包、带模型文件的 `FWEXT` 文件夹、`card-models.json`（列出放进卡上的文件和它们的 SHA-256）和校验报告。原厂固件获取、文件哈希、Windows 安全提示、详细刷写步骤、配套工具说明和故障处理见 [普通用户使用说明](docs/release-user-guide.md)。

## 已知限制

- 本版没有真机验证结论。它只通过了 z8-qemu 自动化冒烟和测试套件，扩展菜单的交互核验和真机分阶段验证都还没有做。r32 底座时期（Build ID `0xF9CAEA98`）的真机签收只对那一版有效，不适用于本版。
- 卡上的模型文件要在相机里打开「对焦策略 → 策略开关」才生效，这个开关默认关闭。打开它同时打开 z8-extended 的整套对焦策略：场景预设默认「飞鸟生态」，对焦风格「标准」，遮挡续追、部位稳定、防背景抢焦、「Wave2 眼部/防树枝」和副路高清加速都开着，景深缩窗随场景预设，默认的「飞鸟生态」预设下它也是开的。其中遮挡续追、部位稳定、防背景抢焦、景深缩窗、「Wave2 眼部/防树枝」和副路高清加速可以在菜单里单独关掉。场景预设和对焦风格只能换选项，没有“关”这一档，场景预设选「自定义 CFG」时 Hook B1 和 SubjectPolicy 仍然启用。只想换权重、不要对焦策略的用户可以关闭「策略开关」，按 [普通用户使用说明](docs/release-user-guide.md) 第四节的高级做法在 `FWEXT` 里放两个空文件 `PCNNP_FORCE.REQ` 和 `ROUTEB_FORCE.REQ`。
- 自动模式的两类对象分类模型（QData）在打开「策略开关」后要重启一次相机才生效，因为固件读的是卡上保存的 `AFOPT0/1.CFG`，不是菜单的即时状态。
- 模型的默认选择是 `700:opt|740:opt|744:field1|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2`，鸟类默认 FIELD1，车辆默认 CAL，自动模式动物和车辆默认 V2。鸟类新增的 FIELD1 和 TRUNK1 两个版本来自百度贴吧尼康吧吧友「残念ながら.」的项目 E7.5-preview，本项目没有它们的真机验证记录。在图形界面第一步展开「自定义对焦优化模型」，可以在「对象分类模型」和「主体识别模型」两组中按需切换版本或恢复原厂，选「原厂」的类别不放文件。详见 [功能清单](docs/feature-catalog.md)。
- 「Wave2 眼部/防树枝」和副路高清加速要用到 `BIRDNP.BIN`、`M1U480.BIN` 这些本项目不分发的模型文件。卡上没有这些文件时，它们只是在设置上开着。
- `ZF_GRAIN.BIN` 现在随图形界面程序分发，生成时总是写进 `out` 文件夹的 `FWEXT`。这个文件是从尼康固件里提取的相机素材，z8-extended 不分发它，本项目同样没有它的分发许可。分发它的风险由本项目维护者承担。固件本身也自带一份默认颗粒数据。卡上这个文件的效果没有真机验证结论。
- 上游单点主体侦测（`z8-single-point-subject-detection`）在设置块初始全零时默认关闭所有对焦模式的主体识别开关。Z8 ModFusion 已额外处理这一问题，首次刷机默认开启照片全部 10 项与视频全部 7 项（r31 底座上已真机验证），同时保留旧版已有配置。如果重设清零该设置块，也会按同样逻辑重新全开，但“重设全部设置”是否清零该块尚未实测。详情见 [功能清单（ModFusion 自有适配与工具）](docs/feature-catalog.md#4-modfusion-自有适配与工具)。
- A/B 设置银行切换后，单点主体侦测的勾选状态可能丢失。
- “重设全部设置”对单点主体侦测选项的影响尚未测试。
- Live Photo 录制期间不播放自定义 WAV 快门音，关闭 Live Photo 后恢复。
- S&Q 激活时录像固定静音，S&Q 子菜单里没有静音开关。
- 下面几条是用户 2026-12-15 在 r32 底座 Build ID `0xF9CAEA98` 上的真机报告，在本版上没有重新验证，问题是否还存在没有结论。第一，胶片颗粒与高光柔焦 HDF 对 HIF 照片不生效，或者时生效时不生效。第二，连续拍摄 JPEG 时 HDF 时而生效、时而不生效。第三，LUT 选择页的黑色露边只在模拟器里确认没有出现，真机上没有单独结论。第四，拍后自动回看是否显示胶片模拟、HDF 或 3D LUT 预览效果没有单独结论，确认之前如果自动回看不显示，手动按 Playback 按钮查看。分析见 [HIF 胶片颗粒、HDF 与自动回看分析](docs/analysis/hif-filmsim-and-auto-review.md) 与 [LUT 浏览器页的黑色露边分析](docs/analysis/lut-page-frame.md)。
- Windows 图形界面程序 v1.1.0 要在 Windows 侧随新的数据目录重建。现有的 v1.1.0 构建都内嵌 r32 时期的补丁和模型，生成的不是本版。构建记录见 [图形界面程序构建记录](docs/analysis/gui-exe-build.md)。

## 风险与免责声明

- 刷写第三方固件可能造成相机故障、数据丢失或无法开机。使用者自行承担由此产生的后果。
- 本项目只支持 Nikon Z8 和官方 C 3.11 基线。不要把其他机型或其他版本的固件用于本项目。
- 本升级包比原厂包长 67,235 字节。Nikon 官方文档没有确认这种变长包格式。比原厂长 48,568 字节的变长包已经在 Nikon Z8 真机完成刷入与运行验证（r31 底座的 05.01.p1 各冻结版，2026-12-13 与 2026-12-14。r32 底座的 Build ID `0xF9CAEA98`，2026-12-15）。本版的长度还没有在真机上刷过。
- 刷写前请备份存储卡内容，确保电池满电，并准备回退文件。回退方法见 [普通用户使用说明](docs/release-user-guide.md)，从本版本回退的路径还没有经过真机测试。
- 仿真和真机验证只代表本项目完成的测试，不构成对任何设备状态的承诺。
- 本项目不提供保修、官方支持或任何形式的安全承诺。使用即表示你已理解并接受这些风险。

## 开发者信息

完整开发流程需要克隆仓库并初始化十个固定版本的子模块，安装开发依赖，准备原厂固件和 NFP Release 资产，然后运行合成、测试、审计和 z8-qemu 验证。开发环境还需要 LLVM 工具链、QEMU 和其他原厂输入，普通用户不需要这些内容。

命令行生成工具保留为高级用户和开发者的备用方式，使用方法见 [普通用户使用说明](docs/release-user-guide.md) 的命令行附录。整合输入、固定版本和构建产物记录见 [BASELINE.md](BASELINE.md)。

## 发布方式与许可证

图形界面程序内嵌预编译基础补丁、18 个卡上资源文件（15 个 expeed7-models 模型文件、鸟类 TRUNK1 与 FIELD1 两个模型文件、1 个 `ZF_GRAIN.BIN`，合计 21,936,362 字节，清单是入库的 `rules/card-assets.json`）、卡上模型文件清单 `card-models.json`、两份离线配套工具网页、NikonFirmwarePatch 的 F LUT 压缩包 v0.5.2、z8-extended 作者的两份使用手册，以及本项目用 LLVM-MinGW 精简构建的 FFmpeg 9.0.2 可执行文件。用户提供官方 C 3.11 固件后，程序在本地应用补丁、生成升级包并校验结果，固件里不含任何模型。补丁只有一份，生成的升级包也只有一份，SHA-256 是 `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba`，不再有模型组合表。补丁格式和完整冻结哈希见 [release-manifest.json](release-manifest.json) 与 [Release 资产清单](docs/release-assets.md)。

本项目自有代码采用 AGPL-3.0 许可证，见 [LICENSE](LICENSE)。各子模块保留原许可证：z8-extended 是 GPL-3.0-only，它的 NOTICE 按 GPL 第 5 节和第 7(b) 条要求再分发时保留版权声明（Copyright (c) 2026 YCX81）、注明基于 YCX81/z8-extended、标明修改和日期，并以 GPL-3.0-only 公开对应源码。本项目对它只做整合和适配，源码都在本仓库。z8-card-wav 是 GPL-3.0-only，spaf 是 GPL-3.0，NikonFirmwarePatch 是 GPL-3.0-only，z8-qemu 是 GPL-2.0-or-later，nikon-slot-manager 是 MIT 许可证。expeed7-models 的权重没有许可授予，并且派生自厂方固件数据。`ZF_GRAIN.BIN` 是从尼康固件提取的素材，版权归 Nikon。本项目没有记录 TRUNK1 和 FIELD1 两个模型文件的许可条款，它们的来源见上文「已知限制」。lut-to-np3 上游仓库同样没有许可授予。这几项的分发约束见 [Release 资产清单](docs/release-assets.md)。图形界面程序使用的 Qt 和 PySide6 采用 LGPLv3，界面图标使用的 Primer Octicons 采用 MIT 许可证，内嵌正文界面字体 Sarasa UI SC（Sarasa Gothic）和等宽字体 Cascadia Mono 均采用 SIL OFL 1.1 许可证。图形界面程序内嵌的精简 FFmpeg 9.0.2 使用 LGPL-2.1-or-later 许可证，许可原文、构建来源和校验值随程序内嵌，并在帮助窗口「组件与许可」中展示。

## 文档导航

| 文档 | 内容 |
|---|---|
| [普通用户使用说明](docs/release-user-guide.md) | GUI 下载、生成、刷写、限制、回退和命令行备用方式 |
| [功能清单](docs/feature-catalog.md) | 完整功能、截图和上游来源 |
| [BASELINE.md](BASELINE.md) | 整合输入、固定版本和构建产物记录 |
| [release-manifest.json](release-manifest.json) | 当前发布版本的文件大小和 SHA-256 |
| [Release 资产清单](docs/release-assets.md) | 发布文件、许可和分发注意事项 |
| [真机分阶段刷写方案](docs/plan-device-stages.md) | 真机验证的阶段、步骤和回退顺序 |
| [主体识别模型分析](docs/analysis/pcnnp-r17.md) | 模型来源与整合方式，以及 r17 底座时期（04.06.p1）的真机验证结论（历史） |
| [扩展拍摄菜单库持久化分析](docs/analysis/extbank-persistence.md) | 开关跨重启回 OFF 的根因（spaf 层劫持 DS 条目表字段）、修复与验证状态 |
| [自定义快门声连拍修复分析](docs/analysis/cardwav-burst.md) | 连拍 kind 集合与尾段释放点的独立验证、实现与验证状态 |
| [LUT 黑色露边分析](docs/analysis/lut-page-frame.md) | 上一版底座（r17）上 LUT 页黑色露边的现象、成因和归属 |
| [HIF 胶片颗粒、HDF 与自动回看分析](docs/analysis/hif-filmsim-and-auto-review.md) | HIF 效果不生效、自动回看差异、补丁可行性与 XM6 工具链调研 |
| [图形界面程序构建记录](docs/analysis/gui-exe-build.md) | Windows 程序的构建和验证记录 |

## 致谢 / Acknowledgments

本项目整合了多个开源社区项目的固件补丁与功能扩展，谨向所有原作者及贡献者致以诚挚感谢。

- [YCX81/z8-extended](https://github.com/YCX81/z8-extended)：感谢 **YCX81** 的 C 4.71 扩展固件。本项目的底座、扩展菜单、实况照片、胶片模拟与 HDF、3D LUT 调色、C64 滤镜槽、竖屏录像、慢与快动作、人脸优先和对焦策略都来自这个项目。程序内嵌的两份使用手册也由 YCX81 编写。z8-extended 的 NOTICE 写明，它的部分模块改编自 PIPA 的 Fenestra-Z8-C311-source，在此一并致谢。
- [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)：感谢 **Xinmiao Zhao** 及该项目的所有贡献者。该项目实现了 N-RAW 3:2 / Open Gate、ProRes 画质选项、H.265 码率控制、Log 色彩模式扩展、SDR HEIF、照片画幅比例扩展、机内 Pixel Shift 像素位移合成、RAW 不裁切和 RAW 预拍等功能。
- [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)：感谢 **South-Bridge** 提供的单点 AF 主体侦测补丁，使单点自动对焦模式也能够使用相机原有的主体识别引擎，并支持 AF 对焦框与主体识别框同时显示，以及主体侦测选项的状态持久化。
- [PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav)：感谢 **PIPA12344** 提供的存储卡自定义 WAV 快门音功能，使用户能够从存储卡加载和管理自己的快门声音。同时感谢该项目所继承的上游实现作者 **s3lemming**，以及 [z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) 项目的相关贡献者。
- [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)：感谢 **YCX81** 和 **RdWing** 提供的 EXPEED 7 模型优化权重。本项目随图形界面程序分发人物、动物、鸟类、车辆和飞机五类主体识别模型，以及自动模式动物和车辆两类对象分类模型的优化版本，由用户选择后放到存储卡上。
- 百度贴吧尼康吧吧友「残念ながら.」（项目 E7.5-preview，https://tieba.baidu.com/p/11307392932）：感谢提供的两款鸟类对焦模型 TRUNK1 和 FIELD1。前者据测试是目前效果最好的模型，后者在前者的基础上减少了误报。
- [YCX81/nikon-slot-manager](https://github.com/YCX81/nikon-slot-manager)：感谢 YCX81 提供的离线滤镜槽管理工具，用于在电脑上直接管理存储卡 FWEXT 目录中的 C-10 到 C-64 扩展优化校准槽。本项目打包时把工具里的目录名从 FENESTRA 改成 FWEXT。
- [YCX81/lut-to-np3](https://github.com/YCX81/lut-to-np3)：感谢 YCX81 提供的离线 LUT 转 NP3 工具，用于将 .cube 3D LUT 转换为尼康 .NP3 配方。
- [FFmpeg](https://ffmpeg.org/)：感谢 FFmpeg 项目提供音视频解码能力。
- [Cascadia Code](https://github.com/microsoft/cascadia-code)：感谢 Microsoft 提供 Cascadia Mono 等宽字体。

除上述上游成果外，本项目的固件版本整合、补丁冲突处理、功能适配、构建工具、图形界面及自动化验证工作由 Z8 ModFusion 项目维护者 GoldJohnKing 完成。

特别感谢各位开发者公开发布自己的研究成果、技术方案和相关工具，让更多 Nikon Z8 用户能够探索和体验相机固件的更多可能性。开源社区的分享与协作，是本项目得以实现的重要基础。

## English summary

Z8 ModFusion integrates several public firmware modifications for the Nikon Z8 on top of official firmware C 3.11. Firmware 5.01 (internal identity 05.01.p1) uses the C 4.71 build of z8-extended (YCX81, commit `80f3a63`) as its base. NikonFirmwarePatch v0.5.2 is part of that base. The camera Firmware Version screen displays 05.01. The composite Build ID is `0x5503F436`. The upgrade package is 99,118,352 bytes with SHA-256 `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba`. The firmware does not contain the focus optimization models. The GUI places the model files that you select into the `FWEXT` folder, and the firmware reads them from the memory card. The card folder is now `FWEXT`. Users who upgrade from an earlier 05.01.p1 delete the old `FENESTRA` folder and copy the new `FWEXT` folder to the memory card. They do not keep both folders.

This build passed the automated z8-qemu smoke checks (V1 to V4) and the fast test suite. It did not run on a camera, and the manual checks in the simulator are not done. `device_verified` is `false` in `release-manifest.json`.

The card models take effect only when you turn on “策略开关” (the strategy switch) under “对焦策略” in the Z8 extension menu. That switch also turns on the complete focus strategy of z8-extended. The QData models need one camera restart after you turn on the switch.

`ZF_GRAIN.BIN` now ships with the GUI. It is a camera asset that comes from an extraction of Nikon firmware. z8-extended does not distribute it, and this project has no distribution license for it. The maintainer of this project carries that risk. The GUI always places the file into the `FWEXT` folder that it creates. The firmware also contains a default grain table.

Windows users generate the upgrade package with `z8-modfusion-gui-v1.1.0-win64.exe`. The GUI includes the precompiled patch. It also creates the `FWEXT` folder with the model files, which you copy to the memory card next to the upgrade package. Users provide their own official `Z_8_0311.bin`, and the program generates and checks the package locally. You do not need Python, a source checkout, or command-line steps. The exe name did not change with the base swap. This build is identified by the exe hash in `SHA256SUMS.txt` and by the package hash `89e9f3dc` that it generates. Earlier builds with the same exe name generate firmware on the r32 base (`1abff5b6…`) or the r31 base (`e58a94fc…`). Those packages are not this version. The exe for this version is not rebuilt at the time of this writing.

This project does not distribute the complete upgrade package or Nikon stock firmware. It is unofficial and has no link to Nikon. Read the [user guide](docs/release-user-guide.md) for installation steps, known limitations, and rollback instructions.
