# Z8 ModFusion

## 项目简介

Z8 ModFusion 是一个面向 Nikon Z8 的第三方固件整合项目。它以官方固件 C 3.11 为基础，把多个公开的功能扩展和优化补丁整合到同一个升级包中。

当前固件版本为 5.01（内部版本身份为 05.01.p1），相机“固件版本”页显示为 05.01。本版本以 fenestra-z8 V71.7-r32 为底座，默认推荐组合的 Build ID 为 `0xF9CAEA98`。本版在 r32 底座上加入自动模式动物与自动模式车辆两类对象分类模型的替换选项，可在图形界面第一步「自定义对焦优化模型」中选择。本版已通过 z8-qemu 自动化冒烟（V1 到 V3c）与交互核验，并由用户于 2026-12-15 在 Nikon Z8 真机上按阶段确认后签收，范围包括五类主体识别模型、两类自动模式对象分类模型、自定义快门音和单点主体侦测默认全开。这次验证不是严谨的全覆盖测试，没有逐项结论，发现的问题列在「已知限制」。版本号与上一冻结相同，两版靠 Build ID 区分。验证记录见 [人工核验清单](docs/manual-verification.md) 与 [真机分阶段刷写方案](docs/plan-device-stages.md)。

本项目与 Nikon 没有任何关联，也未获得 Nikon 的认可或支持。这不是官方固件。

## 功能概览

本项目目前整合的主要功能包括：

- FENESTRA 扩展（来自 fenestra-z8 V71.7-r32，不再使用插件机制）：入口在“设定菜单”第 0 行 `Z8 Extensions`，提供 Nikon Zf 动态胶片颗粒模拟、三风格高光柔焦 HDF、连续实况照片、实时 3D LUT 调色、C64 Picture Control 滤镜槽、竖屏录像和原生慢与快动作 S&Q。r32 新增胶片模拟子菜单的“RAW 预览应用”一项，决定 NEF 内嵌预览是否套用 HDF 与颗粒，默认关闭。
- 视频录制扩展：N-RAW 3:2 / Open Gate、ProRes 画质选项、H.265 码率控制和变形宽银幕反挤压显示等。
- Log 色彩扩展：N-Log、S-Log3、Log3G10 等 Log 曲线及色域选择。
- 静态照片扩展：SDR HEIF、4:3 / 2.39:1 / 65:24 照片画幅和机内 Pixel Shift 像素位移合成。
- RAW 预拍：C15 / C30 RAW 预拍。
- 对焦与主体识别扩展：单点 AF 主体侦测，人物、动物、鸟类、车辆和飞机五类主体识别模型的优化权重，以及自动模式动物和车辆两类对象分类模型的优化权重。
- 自定义快门音：从存储卡加载用户自己的 WAV 文件作为快门声音。

完整功能说明、截图和项目来源见 [Z8 ModFusion 功能清单](docs/feature-catalog.md)。

## 使用说明

普通用户使用 Windows 图形界面程序生成固件，不需要安装 Python，不需要克隆本仓库，也不需要执行命令行。

1. 打开本仓库的 GitHub Releases 页面，下载 `z8-modfusion-gui-v1.1.0-win64.exe` 和 `SHA256SUMS.txt`，并核对下载文件的 SHA-256。程序文件名在换底座前后不变，都是 `z8-modfusion-gui-v1.1.0-win64.exe`。本版的构建靠 `SHA256SUMS.txt` 里的程序哈希和它生成的升级包哈希 `1abff5b6` 识别。此前构建的同名程序生成的是旧版固件（2026-12-15 的 r31 底座构建生成 `e58a94fc…`，纯 r32 底座构建生成 `71d5a6f1…`），不是本版。
2. 自行取得官方 `Z_8_0311.bin`。文件必须恰好是 C 3.11，其他版本会被程序拒绝。
3. 双击运行图形界面程序，选择官方 `Z_8_0311.bin`，然后点击“生成并校验”。
4. 校验通过后，把 `out` 文件夹里的 `.bin` 升级包复制到存储卡根目录。再在根目录放一个空的 `FENESTRA` 文件夹，程序已经在 `out` 文件夹里建好了它，直接复制过去也可以。卡上只保留一个用于升级的 `.bin` 文件。
5. 在相机中进入“设定菜单 → 固件版本 → 升级”，按屏幕提示完成升级，然后确认版本显示为 05.01（对应内部身份 05.01.p1）。

版本号与 r31 底座的 05.01.p1 相同，相机“固件版本”页分不出新旧。要确认刷入的是本版，进入“设定菜单”第 0 行 `Z8 Extensions` 的诊断页：固件字样显示 `C 4.17 Pure EL1 +USB` 是本版（V71.7-r32 底座），显示 `C 4.16` 是 r31 底座的版本。这个字样是上游写在固件里的固定文字。

固件版本号仅作为版本标识，无实际意义，不影响功能和刷机流程。Nikon Z8 允许任意升级和回退，不受版本号影响。

扩展功能靠存储卡上的空 `FENESTRA` 文件夹启用，存储卡上不再需要 `STARTUP-Z8.0` 和 `.wlm` 文件。旧版本留下的配置文件可以继续使用。老存储卡的迁移步骤和 `SAFE.FLAG` 的说明见 [普通用户使用说明](docs/release-user-guide.md)。

图形界面程序顶部还可以切换到“配套工具”，离线打开滤镜槽管理（Nikon Slot Manager）与 LUT 转 NP3 工具（LUT → NP3）。前者用于管理存储卡 `FENESTRA` 目录中的 C-10 到 C-64 滤镜槽，后者用于将 `.cube` 文件转换为 `.NP3` 配方。同一页面还内嵌了 NikonFirmwarePatch 发布的视频后期 F LUT 包，点击“打开”后由系统默认程序打开。在线工具色彩图鉴（Chroma Atlas）在系统默认浏览器中打开，这个工具需要联网。配套工具页的最大高度与固件生成页选中固件并展开“自定义对焦优化模型”区域时一致，内容超出时可用鼠标滚轮滚动。

内置的“快门声剪辑工具”可以拖放或打开音频和视频，并从视频自动提取音轨。窗口在波形上用起止手柄选择最长 1.5 秒的片段，也可以试听处理结果并导出到程序目录的 `CUSTOM_SOUND` 文件夹。波形右下角有放大、缩小、自适应和播放预览图标按钮。滚轮缩放波形，Shift+滚轮或按下鼠标滚轮并拖拽可以平移视图。拖动高亮选区可以同时平移起点和终点，选区总时长保持不变。导入较长的视频或音频时，裁剪区域会显示旋转动画和取消按钮，音轨解析和波形生成在后台完成。程序内嵌精简构建的 FFmpeg 9.0.2，不需要另行安装。导出的文件为 48 kHz、立体声、16-bit PCM WAV，首尾自动添加 2 ms 淡入淡出，并把峰值统一到 -0.3 dBFS。

图形界面程序会生成升级包、一个空的 `FENESTRA` 文件夹和校验报告。原厂固件获取、文件哈希、Windows 安全提示、详细刷写步骤、配套工具说明和故障处理见 [普通用户使用说明](docs/release-user-guide.md)。

## 已知限制

- 颗粒功能需要用户自备 `ZF_GRAIN.BIN`，本项目不分发这个文件。2026-12-15 用户报告里提到的「胶片颗粒」是不是这项功能、当时卡上有没有 `ZF_GRAIN.BIN`，都没有记录。目前没有公开的 `ZF_GRAIN.BIN` 获取方法和途径，所以这项功能没有真机验证结论。
- 上游单点主体侦测（`z8-single-point-subject-detection`）在设置块初始全零时默认关闭所有对焦模式的主体识别开关。Z8 ModFusion 已额外处理这一问题，首次刷机默认开启照片全部 10 项与视频全部 7 项（已在真机验证），同时保留旧版已有配置。如果重设清零该设置块，也会按同样逻辑重新全开，但“重设全部设置”是否清零该块尚未实测。详情见 [功能清单（ModFusion 自有适配与工具）](docs/feature-catalog.md#4-modfusion-自有适配与工具)。
- A/B 设置银行切换后，单点主体侦测的勾选状态可能丢失。
- “重设全部设置”对单点主体侦测选项的影响尚未测试。
- Live Photo 录制期间不播放自定义 WAV 快门音，关闭 Live Photo 后恢复。
- 鸟类默认采用姿态均衡版（`PCNNP744_V4`），车辆默认采用阈值校准版（`PCNNP750_CAL`），自动模式动物与自动模式车辆默认采用推荐版本 `QDATA_ANI_V2` 与 `QDATA_VEH_V2`。在图形界面第一步展开「自定义对焦优化模型」，可以在「对象分类模型」和「主体识别模型」两组中按需切换版本或恢复原厂。下拉按版本从新到旧排列，默认推荐在最上面。标题旁显示状态标签：默认时是「默认」，改动后是「自定义」，并出现「恢复默认」按钮。问号按钮弹出纯文字说明。详见 [功能清单](docs/feature-catalog.md)。
- LUT 选择页的黑色露边问题在模拟器里没有再出现，真机上没有单独结论。r17 底座的 LUT 选择页有黑色露边，返回分类页时个别行也可能短暂被黑框遮住，分析见 [LUT 浏览器页的黑色露边分析](docs/analysis/lut-page-frame.md)。V71.7-r31 换了 LUT 页的实现，这个问题在 r31 上是否还存在没有核验。上游 V71.7-r32 声称已修复 LUT 页外圈黑边（上游 Issue #2）。本版（Build ID `0xF9CAEA98`）在 2026-12-15 的 z8-qemu 人工核验里页面外圈没有黑边，返回分类页时没有行被黑框遮住。真机上没有单独记录这一项。
- 胶片颗粒与高光柔焦 HDF 对 HIF 照片不生效，或者时生效时不生效。用户 2026-12-15 在 Nikon Z8 真机上报告（Build ID `0xF9CAEA98`），原话是「胶片颗粒和HDF功能对原厂HLG、NFP的SDR HIF图片不生效或不稳定生效」。r31 底座上这些效果只在实时取景中显示，保存的 `.HIF` 文件不含颗粒或 HDF。上游 V71.7-r32 声称 10-bit `.HIF` 照片已经可以写入颗粒与 HDF，这个说法在本版本上没有得到真机证实。详见 [HIF 胶片颗粒、HDF 与自动回看分析](docs/analysis/hif-filmsim-and-auto-review.md)。
- 连续拍摄 JPEG 时 HDF 时而生效、时而不生效，一组连拍里只有部分照片带 HDF。这是用户 2026-12-15 在真机上的报告（Build ID `0xF9CAEA98`）。r31 底座上启用 HDF 后连续拍摄会让相机假死，不响应用户操作，要等很久才恢复，这个问题在本版没有再出现。用户推测原因是处理队列排满后，新照片被直接丢弃、不再处理。这是推测，没有证实。详见 [HIF 胶片颗粒、HDF 与自动回看分析](docs/analysis/hif-filmsim-and-auto-review.md)。
- 拍摄完成后立即触发的自动回看是否显示胶片模拟、HDF 或 3D LUT 预览效果待真机确认。r31 底座上自动回看不显示这些效果，要手动按下 Playback 按钮进入回看界面才能看到已写入 JPEG 文件的效果。上游 V71.7-r32 声称已修复这个问题（上游 Issue #3），2026-12-15 的真机验证（Build ID `0xF9CAEA98`）没有单独记录这一项，所以还没有真机结论。确认之前，如果自动回看不显示这些效果，手动按 Playback 按钮查看。详见 [HIF 胶片颗粒、HDF 与自动回看分析](docs/analysis/hif-filmsim-and-auto-review.md)。
- 上游 r32 的新改动有了初步的真机结论，但不是严谨的全覆盖测试。它们包括 HDF 异步处理、HEIF（HIF）实况照片、实况照片关闭时连拍 9 张以上的卡死、S&Q 的制式与帧率联动、S&Q 录像固定静音和慢动作影片回放。2026-12-15 用户在 Build ID `0xF9CAEA98` 上验证了 D8 的八个场景，没有出现卡顿或死机。用户明确报告的有三条。第一，启用 HDF 后连续拍摄会让相机假死的问题在本版没有再出现，但一组连拍里只有部分照片带 HDF。第二，胶片颗粒与 HDF 对 HIF 照片不生效，或者时生效时不生效。第三，S&Q 视频无法在机内回放的问题在本版没有再出现。其余场景没有逐项结论。它们列在真机验证的 D8 阶段，见 [真机分阶段刷写方案](docs/plan-device-stages.md)。
- “RAW 预览应用”是上游 r32 新增的选项。回退到 r31 底座的固件之前，先把这一项设回“关闭”，或者删除卡上 `FENESTRA` 目录里的 `FLMSIM0.CFG` 与 `FLMSIM1.CFG`。r31 会拒绝带有这项设置的胶片模拟配置。

## 风险与免责声明

- 刷写第三方固件可能造成相机故障、数据丢失或无法开机。使用者自行承担由此产生的后果。
- 本项目只支持 Nikon Z8 和官方 C 3.11 基线。不要把其他机型或其他版本的固件用于本项目。
- 本升级包比原厂包长 48,568 字节。Nikon 官方文档没有确认这种变长包格式。同样长度的变长包已经在 Nikon Z8 真机完成刷入与运行验证（2026-12-13 与 2026-12-14，r31 底座的 05.01.p1 各冻结版）。r32 底座的当前冻结版（Build ID `0xF9CAEA98`）已于 2026-12-15 由用户在真机上验证并签收，这次验证不是严谨的全覆盖测试。
- 刷写前请备份存储卡内容，确保电池满电，并准备回退文件。回退方法见 [普通用户使用说明](docs/release-user-guide.md)，从本版本回退的路径还没有经过真机测试。
- 仿真和真机验证只代表本项目完成的测试，不构成对任何设备状态的承诺。
- 本项目不提供保修、官方支持或任何形式的安全承诺。使用即表示你已理解并接受这些风险。

## 开发者信息

完整开发流程需要克隆仓库并初始化十个固定版本的子模块，安装开发依赖，准备原厂固件和 NFP Release 资产，然后运行合成、测试、审计和 z8-qemu 验证。开发环境还需要 LLVM 工具链、QEMU 和其他原厂输入，普通用户不需要这些内容。

命令行生成工具保留为高级用户和开发者的备用方式，使用方法见 [普通用户使用说明](docs/release-user-guide.md) 的命令行附录。整合输入、固定版本和构建产物记录见 [BASELINE.md](BASELINE.md)。

## 发布方式与许可证

图形界面程序内嵌预编译基础补丁、15 个可选修改版模型、`model-combinations.json` 1920 组合校验表、两份离线配套工具网页、一份视频后期 F LUT 压缩包，以及本项目用 LLVM-MinGW 精简构建的 FFmpeg 9.0.2 可执行文件。用户提供官方 C 3.11 固件后，程序在本地应用补丁、写入所选模型（默认推荐组合为 `700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2`，鸟类默认使用 `PCNNP744_V4`，自动模式动物和车辆默认使用 V2）、生成升级包并校验结果。本项目不直接分发完整的升级包，也不分发 Nikon 原厂固件。默认推荐组合升级包的 SHA-256 前缀为 `1abff5b6`，补丁格式和完整冻结哈希见 [release-manifest.json](release-manifest.json) 与 [Release 资产清单](docs/release-assets.md)。

本项目自有代码采用 AGPL-3.0 许可证，见 [LICENSE](LICENSE)。各子模块保留原许可证，包括 fenestra-z8 的 CC BY-NC-SA 4.0、z8-card-wav 的 GPL-3.0-only、spaf 的 GPL-3.0、NikonFirmwarePatch 的 GPL-3.0-only、z8-qemu 的 GPL-2.0-or-later 和 nikon-slot-manager 的 MIT 许可证。expeed7-models 的权重没有许可授予，并且派生自厂方固件数据。lut-to-np3 上游仓库同样没有许可授予，这两项的分发约束见 [Release 资产清单](docs/release-assets.md)。图形界面程序使用的 Qt 和 PySide6 采用 LGPLv3，界面图标使用的 Primer Octicons 采用 MIT 许可证，内嵌正文界面字体 Sarasa UI SC（Sarasa Gothic）和等宽字体 Cascadia Mono 均采用 SIL OFL 1.1 许可证。图形界面程序内嵌的精简 FFmpeg 9.0.2 使用 LGPL-2.1-or-later 许可证，许可原文、构建来源和校验值随程序内嵌，并在帮助窗口「组件与许可」中展示。

## 文档导航

| 文档 | 内容 |
|---|---|
| [普通用户使用说明](docs/release-user-guide.md) | GUI 下载、生成、刷写、限制、回退和命令行备用方式 |
| [功能清单](docs/feature-catalog.md) | 完整功能、截图和上游来源 |
| [BASELINE.md](BASELINE.md) | 整合输入、固定版本和构建产物记录 |
| [release-manifest.json](release-manifest.json) | 当前发布版本的文件大小和 SHA-256 |
| [Release 资产清单](docs/release-assets.md) | 发布文件、许可和分发注意事项 |
| [主体识别模型分析](docs/analysis/pcnnp-r17.md) | 模型来源与整合方式，以及 r17 底座时期（04.06.p1）的真机验证结论 |
| [扩展拍摄菜单库持久化分析](docs/analysis/extbank-persistence.md) | 开关跨重启回 OFF 的根因（spaf 层劫持 DS 条目表字段）、修复与验证状态 |
| [自定义快门声连拍修复分析](docs/analysis/cardwav-burst.md) | 连拍 kind 集合与尾段释放点的独立验证、实现与验证状态 |
| [LUT 黑色露边分析](docs/analysis/lut-page-frame.md) | 上一版底座（r17）上 LUT 页黑色露边的现象、成因和归属 |
| [HIF 胶片颗粒、HDF 与自动回看分析](docs/analysis/hif-filmsim-and-auto-review.md) | HIF 效果不生效、自动回看差异、补丁可行性与 XM6 工具链调研 |
| [图形界面程序构建记录](docs/analysis/gui-exe-build.md) | Windows 程序的构建和验证记录 |

## 致谢 / Acknowledgments

本项目整合了多个开源社区项目的固件补丁与功能扩展，谨向所有原作者及贡献者致以诚挚感谢。

- **[YCX81/fenestra-z8](https://github.com/YCX81/fenestra-z8)**：感谢 **YCX81** 为本项目带来了 FENESTRA 扩展框架、胶片颗粒模拟、高光柔焦（HDF）、Live Photo、实时 3D LUT 调色、C64 Picture Control 滤镜槽和竖屏录像等功能。同时感谢 [WonderLantern/Fenestra](https://github.com/WonderLantern/Fenestra) 项目的原作者，感谢其提供的基础框架及开源成果。
- **[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)**：感谢 **Xinmiao Zhao** 及该项目的所有贡献者。该项目实现了 N-RAW 3:2 / Open Gate、ProRes 画质选项、H.265 码率控制、Log 色彩模式扩展、SDR HEIF、照片画幅比例扩展、机内 Pixel Shift 像素位移合成和 C15 / C30 RAW 预拍等功能。
- **[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)**：感谢 **South-Bridge** 提供的单点 AF 主体侦测补丁，使单点自动对焦模式也能够使用相机原有的主体识别引擎，并支持 AF 对焦框与主体识别框同时显示，以及主体侦测选项的状态持久化。
- **[PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav)**：感谢 **PIPA12344** 提供的存储卡自定义 WAV 快门音功能，使用户能够从存储卡加载和管理自己的快门声音。同时感谢该项目所继承的上游实现作者 **s3lemming**，以及 [z9-firmware-patch](https://github.com/s3lemming/z9-firmware-patch) 项目的相关贡献者。
- **[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)**：感谢 **YCX81** 和 **RdWing** 提供的 EXPEED 7 模型优化权重。本项目整合了人物、动物、鸟类、车辆和飞机五类主体识别模型，以及自动模式动物和车辆两类对象分类模型的优化版本，为 Z8 的对焦与主体识别能力带来了进一步的改进。
- [YCX81/nikon-slot-manager](https://github.com/YCX81/nikon-slot-manager)：感谢 YCX81 提供的离线滤镜槽管理工具，用于在电脑上直接管理存储卡 FENESTRA 目录中的 C-10 到 C-64 扩展优化校准槽。
- [YCX81/lut-to-np3](https://github.com/YCX81/lut-to-np3)：感谢 YCX81 提供的离线 LUT 转 NP3 工具，用于将 .cube 3D LUT 转换为尼康 .NP3 配方。
- [FFmpeg](https://ffmpeg.org/)：感谢 FFmpeg 项目提供音视频解码能力。
- [Cascadia Code](https://github.com/microsoft/cascadia-code)：感谢 Microsoft 提供 Cascadia Mono 等宽字体。

除上述上游成果外，本项目的固件版本整合、补丁冲突处理、功能适配、构建工具、图形界面及自动化验证工作由 Z8 ModFusion 项目维护者 GoldJohnKing 完成。

特别感谢各位开发者公开发布自己的研究成果、技术方案和相关工具，让更多 Nikon Z8 用户能够探索和体验相机固件的更多可能性。开源社区的分享与协作，是本项目得以实现的重要基础。

## English summary

Z8 ModFusion integrates several public firmware modifications for the Nikon Z8 on top of official firmware C 3.11. Firmware 5.01 (internal identity 05.01.p1) uses fenestra-z8 V71.7-r32 as its base. The camera Firmware Version screen displays 05.01. This build adds replacement options for the two Auto-mode object classification models, animal and vehicle, under the "自定义对焦优化模型" card in the GUI. This build passed the automated z8-qemu smoke checks and the manual checks in the simulator. The user confirmed this build on a Nikon Z8 stage by stage on 2026-12-15 and signed it off. That verification was not a rigorous, full-coverage test, and one D8 scene did not pass. The version number is the same as the previous freeze, so the builds are told apart by Build ID (`0xF9CAEA98` for this build). The verification covered the five subject-detection models, the two Auto-mode object classification models, custom WAV shutter sounds, and default-all-on subject detection. The user reported two open issues. First, film grain and HDF do not apply, or apply at random, to HIF pictures (stock HLG and NFP SDR HEIF). Second, HDF applies to only some pictures in a JPEG burst. Read the "已知限制" (Known limitations) section above for the full list. It is not recorded whether dynamic Zf film grain itself was exercised on the camera. The user's report says only that film grain and HDF do not apply to HIF pictures. Dynamic Zf film grain needs a user-supplied `ZF_GRAIN.BIN`, and there is currently no public method or channel to obtain this file.

Windows users generate the upgrade package with `z8-modfusion-gui-v1.1.0-win64.exe`. The GUI includes the precompiled patch. It also creates an empty `FENESTRA` folder, which you copy to the memory card next to the upgrade package. Users provide their own official `Z_8_0311.bin`, and the program generates and checks the package locally. You do not need Python, a source checkout, or command-line steps. The exe name did not change with the base swap. This build is identified by the exe hash in `SHA256SUMS.txt` and by the package hash `1abff5b6` that it generates. Earlier builds with the same exe name generate the r31-base firmware (the 2026-12-15 builds generate `e58a94fc…`) or the earlier r32-base freeze (`71d5a6f1…`). Those packages are not this version.

This project does not distribute the complete upgrade package or Nikon stock firmware. It is unofficial and has no link to Nikon. Read the [user guide](docs/release-user-guide.md) for installation steps, known limitations, and rollback instructions.
