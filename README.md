# Z8 ModFusion

## 项目简介

Z8 ModFusion 是一个面向 Nikon Z8 的第三方固件整合项目。它以官方固件 C 3.11 为基础，把多个公开的功能扩展和优化补丁整合到同一个升级包中。

当前固件的版本号、Build ID、升级包大小与 SHA-256 以 [release-manifest.json](release-manifest.json) 为准。对焦优化模型不写进固件，改由存储卡 `FWEXT` 目录里的文件提供，图形界面程序按用户的选择把文件放进去。自动化验证按 [人工核验清单](docs/manual-verification.md) 的方法执行，真机验证按 [真机分阶段刷写方案](docs/plan-device-stages.md) 分阶段进行，验证状态看 `release-manifest.json` 的 `device_verified` 字段。

本项目与 Nikon 没有任何关联，也未获得 Nikon 的认可或支持。这不是官方固件。

## 功能概览

本项目目前整合的主要功能包括：

- z8-extended 扩展：入口在“设定菜单”第 0 行 `Z8 扩展设置`，根页有 10 行，提供连续实况照片、胶片模拟与三风格高光柔焦 HDF、实时 3D LUT 调色、C64 Picture Control 滤镜槽、竖屏录像、原生慢与快动作 S&Q、人脸优先与注册、AI 对焦策略，另带只读诊断页和每行的帮助页。固件自带默认的胶片颗粒数据，卡上放 `ZF_GRAIN.BIN` 时优先用卡上的。
- NikonFirmwarePatch：N-RAW 3:2 / Open Gate、N-RAW 四档画质、ProRes 画质选项、H.265 码率控制、变形宽银幕反挤压显示、N-Log / S-Log3 / Log3G10 三种 Log 曲线、SDR HEIF、4:3 / 2.39:1 / 65:24 照片画幅、机内 Pixel Shift 像素位移合成、RAW 不裁切、C15 / C30 / C60 / C120 RAW 预拍。
- 单点 AF 主体侦测（单点 AF 模式下使用主体识别引擎，对焦框与主体识别框同时显示）。
- 对焦优化模型：16 个类别，分两种。替换权重类是人物、动物、鸟类、车辆、飞机五类主体识别模型加自动模式动物、车辆两类对象分类模型，可选版本或原厂；增强类是飞鸟主路雷达、飞鸟与人物高清副路、自动主体高清、鸟眼精修、VIP 人脸识别与人体续追等模型，固件里没有原厂对应，功能启停靠相机的 Z8 扩展设置菜单。模型文件全部来自 expeed7-models，由图形界面程序按选择写进存储卡的 `FWEXT` 目录，固件从卡上读取。
- 存储卡自定义 WAV 快门音，配图形界面里的快门声剪辑工具。

完整功能说明、截图和项目来源见 [Z8 ModFusion 功能清单](docs/feature-catalog.md)。

## 使用说明

普通用户使用 Windows 或 macOS 图形界面程序生成固件，不需要安装 Python，不需要克隆本仓库，也不需要执行命令行。

macOS 应用按 [图形界面程序构建方法](docs/analysis/gui-exe-build.md) 第三节构建，打开方法见 [普通用户使用说明](docs/release-user-guide.md) 第三节，界面和操作与 Windows 版相同。下面以 Windows 版为例。

1. 打开本仓库的 GitHub Releases 页面，下载 `z8-modfusion-gui-v1.1.0-win64.exe` 和 `SHA256SUMS.txt`，并核对下载文件的 SHA-256。程序文件名跟程序版本走（换底座不变、换程序版本会变），靠 `SHA256SUMS.txt` 里的程序哈希识别本次下载的构建；它生成的升级包哈希写在构建留档的 `verification.json` 里，与 `SHA256SUMS.txt` 同源。
2. 自行取得官方 `Z_8_0311.bin`。文件必须恰好是 C 3.11，其他版本会被程序拒绝。
3. 双击运行图形界面程序，选择官方 `Z_8_0311.bin`，按需在「自定义对焦优化模型」卡片里选各类模型的版本，然后点击“生成并校验”，按提示选择存储卡根目录。目标文件夹里有 `.bin` 文件时程序会列出清单请确认删除。
4. 生成和校验通过后，程序把固件升级包和 `FWEXT` 文件夹（这次选定的模型文件和 `ZF_GRAIN.BIN`）直接写进存储卡并逐个读回校验，确认过的旧 `.bin` 文件一并清理。想只换模型不重新生成固件时，用「更新对焦优化模型」按钮。
5. 在相机中进入“设定菜单 → 固件版本 → 升级”，按屏幕提示完成升级，然后确认版本显示与本次 Release 说明一致。

存储卡上只有旧版的 `FENESTRA` 文件夹而没有 `FWEXT` 时，程序写入前自动把 `FENESTRA` 改名为 `FWEXT`，里面的 `.CFG` 配置文件和 `LUTS` 里的 LUT 文件保留；两个文件夹并存时程序警告并保留 `FENESTRA` 不动，建议自行删除闲置的那一个。

版本号相同的构建在相机“固件版本”页分不出新旧，要确认刷入的是本次下载的版本，用构建留档 `verification.json` 里的 Build ID 和升级包 SHA-256（与 `SHA256SUMS.txt` 同源），完成弹窗里给了留档路径。

固件版本号仅作为版本标识，无实际意义，不影响功能和刷机流程。Nikon Z8 允许任意升级和回退，不受版本号影响。

扩展功能靠存储卡上的 `FWEXT` 文件夹启用，存储卡上不需要 `STARTUP-Z8.0` 和 `.wlm` 文件。

图形界面程序左侧导航栏还提供「快门声工作台」、「滤镜槽管理」（Nikon Slot Manager）、「LUT 转 NP3」（LUT → NP3）与「手册与资源」四个独立入口。滤镜槽管理自动同步当前选中的存储卡 `FWEXT` 目录，用于管理 C-10 到 C-64 滤镜槽；LUT 转 NP3 用于离线将 `.cube` 转换为 `.NP3` 配方。「手册与资源」内嵌 z8-extended 的两份 PDF 手册（入门指南与使用说明）以及 NikonFirmwarePatch 发布的视频后期 F LUT 包，并提供在系统默认浏览器中打开在线工具色彩图鉴（Chroma Atlas）的入口。

内置的“快门声剪辑工具”可以拖放或打开音频和视频，并从视频自动提取音轨。窗口在波形上用起止手柄选择最长 1.5 秒的片段，也可以试听处理结果并导出到程序目录的 `CUSTOM_SOUND` 文件夹。波形右下角有放大、缩小、自适应和播放预览图标按钮。滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽可以平移视图。拖动高亮选区可以同时平移起点和终点，选区总时长保持不变。导入较长的视频或音频时，裁剪区域会显示旋转动画和取消按钮，音轨解析和波形生成在后台完成。程序内嵌精简构建的 FFmpeg，不需要另行安装。导出的文件为 48 kHz、立体声、16-bit PCM WAV，首尾自动添加 2 ms 淡入淡出，并把峰值统一到 -0.3 dBFS。

图形界面程序会把升级包和带模型文件的 `FWEXT` 文件夹写进用户选择的存储卡根目录，逐个读回校验；中间产物（固件、`card-models.json` 投放清单和 `verification.json` 校验报告）留在系统临时目录的构建留档里，不进存储卡。原厂固件获取、文件哈希、Windows 安全提示、详细刷写步骤、配套工具说明和故障处理见 [普通用户使用说明](docs/release-user-guide.md)。

## 已知限制

- 真机验证状态以 `release-manifest.json` 的 `device_verified` 为准；未验证时，交互核验和真机分阶段验证都还没有做，历史版本的真机签收不适用于本版。
- 卡上的替换权重类模型（主体识别与对象分类）要在相机里打开「对焦策略 → 策略开关」才生效，这个开关默认关闭。打开它同时打开 z8-extended 的整套对焦策略：场景预设默认「飞鸟生态」，对焦风格「标准」，遮挡续追、部位稳定、防背景抢焦、「Wave2 眼部/防树枝」和副路高清加速都开着，景深缩窗随场景预设，默认的「飞鸟生态」预设下它也是开的。其中遮挡续追、部位稳定、防背景抢焦、景深缩窗、「Wave2 眼部/防树枝」和副路高清加速可以在菜单里单独关掉。场景预设和对焦风格只能换选项，没有“关”这一档，场景预设选「自定义 CFG」时 Hook B1 和 SubjectPolicy 仍然启用。只想换权重、不要对焦策略的用户可以关闭「策略开关」，按 [普通用户使用说明](docs/release-user-guide.md) 第四节的高级做法在 `FWEXT` 里放两个空文件 `PCNNP_FORCE.REQ` 和 `ROUTEB_FORCE.REQ`。增强类模型不经过「策略开关」，文件在卡上时按各自功能的菜单开关加载。
- 自动模式的两类对象分类模型（QData）在打开「策略开关」后要重启一次相机才生效，因为固件读的是卡上保存的 `AFOPT0/1.CFG`，不是菜单的即时状态。
- 各类模型的默认选择见 `card-models.json`。模型文件全部来自 expeed7-models；鸟类的 TRUNK1 版本与贴吧 E7.5-preview 发布的同名文件相同，V5_1 和 V5_384 是上游新增档位，这些都没有本项目的真机验证记录。在图形界面第一步展开「自定义对焦优化模型」，四组类别按需切换版本；替换权重类可以恢复原厂（不放文件），增强类总是放置所选版本。详见 [功能清单](docs/feature-catalog.md)。
- 增强类模型的实际识别效果没有本项目的真机验证结论；上游离线测量里的检出与误报取舍见上游仓库文档。
- `ZF_GRAIN.BIN` 现在随图形界面程序分发，写入时总是写进卡上的 `FWEXT`。这个文件是从尼康固件里提取的相机素材，z8-extended 不分发它，本项目同样没有它的分发许可。分发它的风险由本项目维护者承担。固件本身也自带一份默认颗粒数据。卡上这个文件的效果没有真机验证结论。
- 上游单点主体侦测（`z8-single-point-subject-detection`）在设置块初始全零时默认关闭所有对焦模式的主体识别开关。Z8 ModFusion 首次刷机时默认开启照片全部 10 项与视频全部 7 项（历史版本上真机验证过），同时保留旧版已有配置。如果重设清零该设置块，也会按同样逻辑重新全开，但“重设全部设置”是否清零该块尚未实测。详情见 [功能清单（ModFusion 自有适配与工具）](docs/feature-catalog.md#4-modfusion-自有适配与工具)。
- A/B 设置银行切换后，单点主体侦测的勾选状态可能丢失。
- “重设全部设置”对单点主体侦测选项的影响尚未测试。
- Live Photo 录制期间不播放自定义 WAV 快门音，关闭 Live Photo 后恢复。
- S&Q 激活时录像固定静音，S&Q 子菜单里没有静音开关。
- 下面几条是历史版本上的真机报告，在本版上没有重新验证，问题是否还存在没有结论。第一，胶片颗粒与高光柔焦 HDF 对 HIF 照片不生效，或者时生效时不生效。第二，连续拍摄 JPEG 时 HDF 时而生效、时而不生效。第三，LUT 选择页的黑色露边只在模拟器里确认没有出现，真机上没有单独结论。第四，拍后自动回看是否显示胶片模拟、HDF 或 3D LUT 预览效果没有单独结论，确认之前如果自动回看不显示，手动按 Playback 按钮查看。
- 固件数据更新后，图形界面程序要按新的数据目录重建（Windows 版在 Windows 侧，macOS 版在 Mac 上），否则生成的不是新版固件。构建方法见 [图形界面程序构建方法](docs/analysis/gui-exe-build.md)。

## 风险与免责声明

- 刷写第三方固件可能造成相机故障、数据丢失或无法开机。使用者自行承担由此产生的后果。
- 本项目只支持 Nikon Z8 和官方 C 3.11 基线。不要把其他机型或其他版本的固件用于本项目。
- 本升级包比原厂包长（变长容器）。Nikon 官方文档没有确认这种变长包格式；变长包已在 Nikon Z8 真机上完成过刷入与运行验证。
- 刷写前请备份存储卡内容，确保电池满电。
- 仿真和真机验证只代表本项目完成的测试，不构成对任何设备状态的承诺。
- 本项目不提供保修、官方支持或任何形式的安全承诺。使用即表示你已理解并接受这些风险。

## 发布方式与许可证

图形界面程序内嵌预编译基础补丁、卡上资源文件（含替换权重与增强类模型，清单是入库的 `rules/card-assets.json`）、卡上模型文件清单 `card-models.json`、三份 expeed7-models 许可文件、两份离线配套工具网页、NikonFirmwarePatch 的 F LUT 压缩包、z8-extended 作者的两份使用手册，以及本项目用 LLVM-MinGW 精简构建的 FFmpeg 可执行文件。用户提供官方 C 3.11 固件后，程序在本地应用补丁、生成升级包并校验结果，随后把固件和所选模型写进用户选择的存储卡；固件里不含任何模型。补丁只有一份，生成的升级包也只有一份，发布清单 `release-manifest.json` 记录卡上模型文件清单和卡上资源清单。补丁格式和冻结哈希见 [release-manifest.json](release-manifest.json) 与 [Release 资产清单](docs/release-assets.md)。

本项目自有代码采用 AGPL-3.0 许可证，见 [LICENSE](LICENSE)。各子模块保留原许可证：z8-extended 是 GPL-3.0-only，它的 NOTICE 按 GPL 第 5 节和第 7(b) 条要求再分发时保留版权声明（Copyright (c) 2026 YCX81）、注明基于 YCX81/z8-extended、标明修改和日期，并以 GPL-3.0-only 公开对应源码。本项目对它只做整合和适配，源码都在本仓库。z8-card-wav 是 GPL-3.0-only，spaf 是 GPL-3.0，NikonFirmwarePatch 是 GPL-3.0-only，z8-qemu-ycx81 是 GPL-2.0-or-later，nikon-slot-manager 是 MIT 许可证。expeed7-models 的权重采用 CC BY-NC-SA 4.0 加摄影商用例外，本项目按其署名、保留许可文件和非商用条款分发，三份许可文件随图形界面程序分发并在帮助窗口「组件与许可」展示。`ZF_GRAIN.BIN` 是从尼康固件提取的素材，版权归 Nikon，本项目没有它的分发许可，分发风险由维护者承担。lut-to-np3 采用 AGPL-3.0-only 许可证并附带 NOTICE.md。这几项的分发约束见 [Release 资产清单](docs/release-assets.md)。图形界面程序基于 Tauri v2（Rust + 系统 WebView2）与 Preact 构建，界面图标使用 Lucide（ISC 许可证），直接复用系统字体栈。图形界面程序内嵌的精简 FFmpeg 使用 LGPL-2.1-or-later 许可证，许可原文、构建来源和校验值随程序内嵌，并在「帮助与关于」页面中展示。

## 文档导航

| 文档 | 内容 |
|---|---|
| [普通用户使用说明](docs/release-user-guide.md) | GUI 下载、生成、刷写、限制、风险和命令行备用方式 |
| [功能清单](docs/feature-catalog.md) | 完整功能、截图和上游来源 |
| [release-manifest.json](release-manifest.json) | 当前发布版本的文件大小和 SHA-256 |
| [Release 资产清单](docs/release-assets.md) | 发布文件、许可和分发注意事项 |
| [DEVELOPMENT.md](DEVELOPMENT.md) | 开发环境、工具链与固定值位置 |
| [真机分阶段刷写方案](docs/plan-device-stages.md) | 真机验证的阶段、步骤与收尾流程 |
| [扩展拍摄菜单库持久化分析](docs/analysis/extbank-persistence.md) | 开关跨重启回 OFF 的根因（spaf 层劫持 DS 条目表字段）、修复与验证状态 |
| [自定义快门声连拍修复分析](docs/analysis/cardwav-burst.md) | 连拍 kind 集合与尾段释放点的独立验证、实现与验证状态 |
| [图形界面程序构建方法](docs/analysis/gui-exe-build.md) | Windows 与 macOS 程序的构建与自检方法 |

## 致谢 / Acknowledgments

本项目整合了多个开源社区项目的固件补丁与功能扩展，谨向所有原作者及贡献者致以诚挚感谢。

- [YCX81/z8-extended](https://github.com/YCX81/z8-extended)：感谢 **YCX81** 的 z8-extended 扩展固件。本项目的底座、扩展菜单、实况照片、胶片模拟与 HDF、3D LUT 调色、C64 滤镜槽、竖屏录像、慢与快动作、人脸优先和对焦策略都来自这个项目。程序内嵌的两份使用手册也由 YCX81 编写。z8-extended 的 NOTICE 写明，它的部分模块改编自 PIPA 的 Fenestra-Z8-C311-source，在此一并致谢。
- [XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)：感谢 **Xinmiao Zhao** 及该项目的所有贡献者。该项目实现了 N-RAW 3:2 / Open Gate、ProRes 画质选项、H.265 码率控制、Log 色彩模式扩展、SDR HEIF、照片画幅比例扩展、机内 Pixel Shift 像素位移合成、RAW 不裁切和 RAW 预拍等功能。
- [South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)：感谢 **South-Bridge** 提供的单点 AF 主体侦测补丁，使单点自动对焦模式也能够使用相机原有的主体识别引擎，并支持 AF 对焦框与主体识别框同时显示，以及主体侦测选项的状态持久化。
- [PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav)：感谢 **PIPA12344** 提供的存储卡自定义 WAV 快门音功能，使用户能够从存储卡加载和管理自己的快门声音。同时感谢该项目所继承的上游实现作者 **s3lemming**，以及 [z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) 项目的相关贡献者。
- [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)：感谢 **YCX81** 和 **RdWing** 提供的 EXPEED 7 模型优化权重。本项目随图形界面程序分发全部 16 个类别的模型（主体识别与对象分类的替换权重、飞鸟雷达、副路高清、鸟眼精修、VIP 人脸与人体续追等增强类），按 CC BY-NC-SA 4.0 加摄影商用例外分发，由用户选择后写进存储卡。
- 百度贴吧尼康吧吧友「残念ながら.」（项目 E7.5-preview，https://tieba.baidu.com/p/11307392932）：感谢提供的鸟类对焦模型 TRUNK1，上游仓库收录了同一份文件，本项目的鸟类版本里保留了它。
- [YCX81/nikon-slot-manager](https://github.com/YCX81/nikon-slot-manager)：感谢 YCX81 提供的离线滤镜槽管理工具，用于在电脑上直接管理存储卡 FWEXT 目录中的 C-10 到 C-64 扩展优化校准槽。本项目打包时把工具里的目录名从 FENESTRA 改成 FWEXT。
- [YCX81/lut-to-np3](https://github.com/YCX81/lut-to-np3)：感谢 YCX81 提供的离线 LUT 转 NP3 工具，用于将 .cube 3D LUT 转换为尼康 .NP3 配方。
- [FFmpeg](https://ffmpeg.org/)：感谢 FFmpeg 项目提供音视频解码能力。

除上述上游成果外，本项目的固件版本整合、补丁冲突处理、功能适配、构建工具、图形界面及自动化验证工作由 Z8 ModFusion 项目维护者 GoldJohnKing 完成。

特别感谢各位开发者公开发布自己的研究成果、技术方案和相关工具，让更多 Nikon Z8 用户能够探索和体验相机固件的更多可能性。开源社区的分享与协作，是本项目得以实现的重要基础。

## English summary

Z8 ModFusion integrates several public firmware modifications for the Nikon Z8 on top of official firmware C 3.11. The version identity, Build ID, and package hashes of the current release live in `release-manifest.json` and `SHA256SUMS.txt`. The firmware does not contain the focus optimization models. The GUI writes the firmware package and the model files that you select directly to the memory card that you pick, and reads every written file back to verify its SHA-256. Users who still have an old `FENESTRA` folder on the card get it renamed to `FWEXT` automatically before the write; when both folders exist, the program warns and leaves `FENESTRA` alone.

The verification state of the current release is the `device_verified` field in `release-manifest.json`. The verification methods are in docs/manual-verification.md (automated checks) and docs/plan-device-stages.md (staged device verification).

The card models come in two kinds. Replacement weights (subject detection and auto-mode classification) take effect only when you turn on “策略开关” (the strategy switch) under “对焦策略” in the Z8 extension menu; that switch also turns on the complete focus strategy of z8-extended, and the QData models need one camera restart after you turn it on. Additive models (bird radar, Core 2 HD, eye refinement, VIP face, body Re-ID) load when their files are on the card, and their features are switched in the camera's Z8 extension menu.

All model files come from YCX81/expeed7-models and ship with the GUI under CC BY-NC-SA 4.0 with a commercial-photography exception. `ZF_GRAIN.BIN` also ships with the GUI. It is a camera asset that comes from an extraction of Nikon firmware. z8-extended does not distribute it, and this project has no distribution license for it. The maintainer of this project carries that risk. The GUI always places the file into the `FWEXT` folder that it creates. The firmware also contains a default grain table.

A macOS app with the same interface can be built with `scripts/build_gui_macos.sh`; see docs/analysis/gui-exe-build.md.

Windows users generate the upgrade package with `z8-modfusion-gui-v1.1.0-win64.exe`. The GUI includes the precompiled patch. After generation and verification pass, it writes the package and the selected model files to the memory card root that you select; a separate “更新对焦优化模型” button updates the model files only, without regenerating the firmware. Users provide their own official `Z_8_0311.bin`, and the program generates and checks the package locally. You do not need Python, a source checkout, or command-line steps. The exe name did not change with the base swap. This build is identified by the exe hash in `SHA256SUMS.txt` and by the package hash in the build archive's `verification.json` (the completion dialog shows the archive path). Builds with the same exe name but a different hash generate a different firmware version.

This project does not distribute the complete upgrade package or Nikon stock firmware. It is unofficial and has no link to Nikon. Read the [user guide](docs/release-user-guide.md) for installation steps, known limitations, and risk guidance.
