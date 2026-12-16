## 功能列表

本项目以 Nikon Z8 官方固件 C 3.11 为基准，整合多个已公开的第三方功能扩展。以下功能列表以本项目实际锁定的上游版本和提交为准，而非各上游仓库当前最新版本。

### 1. FENESTRA 扩展

上游：[YCX81/fenestra-z8](https://github.com/YCX81/fenestra-z8)，整合版本 `V71.7-r32`（提交 `c027a6b`，tag `v71.7-r32`）。这一版不再使用 EL0 插件机制，全部功能在内核态实现，存储卡上只需要一个空的 `FENESTRA` 目录。入口在「设定菜单」第 0 行 `Z8 Extensions`（`Z8 扩展设置`，页面 `0x5D5`）。r32 相对 r31 新增胶片模拟子菜单的「RAW 预览应用」一项，把连拍与回放期间的 HDF 改为后台分步处理，Live Photo 接受 HEIF 照片，S&Q 激活时录像固定静音、子菜单减为 13 行。上游 r32 还声称修复了 LUT 页外圈黑边、拍后自动回看不显示效果、10-bit `.HIF` 照片不含颗粒与 HDF 等问题。这些修复在本整合版本上没有得到真机证实：2026-12-15 用户在 Build ID `0xF9CAEA98` 上报告，10-bit `.HIF` 照片上的颗粒与 HDF 不生效，或者时生效时不生效，LUT 页黑边只在模拟器里确认没有出现，拍后自动回看没有单独结论。真机验证状态：r31 底座的 `0x1F84ADA1` 于 2026-12-13 在 Nikon Z8 真机通过 D1 到 D7，`0x35236C7C` 于 2026-12-14 通过真机复验；r32 底座的首版冻结（Build ID `0x81EF5A99`）已通过 z8-qemu 自动化冒烟；加入自动模式对象分类模型后的当前冻结版（Build ID `0xF9CAEA98`）已通过 z8-qemu 自动化冒烟（V1 到 V3c）与交互核验，并由用户于 2026-12-15 在真机上按阶段确认后签收，这次验证不是严谨的全覆盖测试，没有逐项结论。不含动态 Zf 颗粒功能。动态 Zf 颗粒需要用户自备 `ZF_GRAIN.BIN`，目前没有公开的 `ZF_GRAIN.BIN` 获取方法和途径，所以这项功能没有真机验证结论。本节截图来自上游 `fenestra-z8` 仓库，都是 r31 及更早版本的截图；其中诊断页截图显示的固件字样是 `C 4.16`，r32 实际显示 `C 4.17`，上游没有提供 r32 的诊断页截图。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| Z8 扩展菜单与只读诊断：在「设定菜单」第 0 行提供 `Z8 Extensions` 入口，包含实况照片、胶片模拟与 HDF、3D LUT 调色、C64 滤镜槽、慢与快动作 S&Q、诊断与恢复默认六个子页，另有竖屏录像开关。存储卡根目录有一个空的 `FENESTRA` 目录时，扩展功能启用。卡上放有 `SAFE.FLAG`，或者两张卡上都没有 `FENESTRA` 目录时，扩展功能进入安全旁路。菜单里带只读的 USB 诊断。诊断页的固件字样固定是 `C 4.17 Pure EL1 +USB`，这是上游写死的文字，与本项目在相机「固件版本」页显示的 05.01（对应内部身份 05.01.p1）不同。 | ![设定菜单第 0 行](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-setup-menu-zh.png) ![扩展设置根页](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-ext-root-zh.png) ![安全旁路，无 FENESTRA 目录](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-safe-bypass-nocard-zh.png) ![安全旁路，SAFE.FLAG](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-safe-bypass-flag-zh.png) ![诊断页](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r31-ext-diag-c416.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| Nikon Zf 动态胶片颗粒模拟：提供 Zf 风格的动态银盐颗粒，有 6 档颗粒强度、小、中、大 3 档颗粒尺寸，以及清晰和 Zf 原版两种颗粒锐度。颗粒参数可以关联不同的优化校准（Picture Control）。这项功能需要用户自备 `ZF_GRAIN.BIN` 颗粒数据文件，本项目不提供这个文件。目前没有公开的 `ZF_GRAIN.BIN` 获取方法和途径，所以该功能没有真机验证结论。 | ![胶片模拟与 HDF 子页](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-ext-filmsim-zh.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| 三风格高光柔焦 HDF（Highlight Diffusion Filter）：提供高光扩散效果，有标准、黑柔和白柔三种风格，每种风格有关闭、弱（1/8）、中（1/4）、强（1/2）四档，可以与胶片颗粒同时使用。胶片模拟子菜单第 8 行的「RAW 预览应用」决定 NEF 内嵌预览是否套用 HDF 与颗粒，有关闭、仅 HDF、HDF 加颗粒三档，默认关闭。r32 把连拍与回放期间的 HDF 改为在后台分步处理。 | ![HDF 标准](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r30-hdf-standard.png) ![HDF 黑柔](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r30-hdf-blackmist.png) ![HDF 白柔](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r30-hdf-whitemist.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| 连续实况照片（Live Photo）：拍摄照片时同步记录一段约 3 秒的 1280×852 HEVC 短视频，码率 12 Mbps，支持连续拍摄。照片与短片可以关联回放。r32 起照片存为 HEIF 格式（`.HIF` 或 `.HEIC`）时也可以拍摄实况照片。 | ![实况照片子页](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-ext-livephoto-zh.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| Live Photo 状态显示与快捷回放：在取景及照片回放界面显示 Live 状态标识，可以指定 REC 按键作为 Live Photo 短片的快捷回放入口。 | ![取景时的 Live 状态](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-liveview-ready.png) ![回放页的 Live 状态](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-playback-live-badge.png) ![REC 键回放](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-playback-rec-bridge.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| 实时 3D LUT 调色：从存储卡的 `FENESTRA` 目录加载标准 `.cube` LUT 文件，支持按分类浏览和分页选择；通过照片拍摄菜单第 47 项（选择 LUT）调用，并提供 EVF 和 LCD 的实时取景预览。静态照片和 Live Photo 短片的 LUT 应用可以分别开关。14-bit NEF RAW 不应用该 LUT。上游文档提示，开启实时取景预览后，取景和对焦的帧数可能不稳定，关闭预览即可恢复。 | ![照片菜单的选择 LUT](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-photo-lut-selected-zh.png) ![实时取景的 LUT 效果](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r25-liveview-lut-active.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| C64 Picture Control 滤镜槽：扩展 Picture Control 配置槽位管理，支持 9、32、64 三档槽位上限和首选存储卡选择，并提供 `[FC]C-10` 至 `[FC]C-64` 的原生图标和 Fn 拨盘切槽。 | 无截图 | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| 竖屏录像（Portrait Video）：提供竖屏视频录制的开关，并在视频文件及回放元数据中保留正确的竖屏方向信息。开关状态保存到存储卡，重启后不丢失。 | ![竖屏录像画面](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/portrait-video-rec.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |
| 原生慢与快动作（S&Q）：提供 5 档慢动作（24p、25p、30p、50p、60p）和 6 档快动作（2x、4x、8x、12x、24x、30x）。H.264 和 H.265 走一条录制管线，ProRes 和 N-RAW 走另一条，两条管线都支持。入口有三处：视频拍摄菜单第 45 行、g2 自定义控制第 94 项和 g1 视频 i 菜单第 39 项。r32 起 S&Q 子菜单共 13 行，S&Q 激活时录像固定静音，子菜单里没有静音开关；可用的慢动作与快动作档位随当前拍摄帧率限定。 | ![视频拍摄菜单第 45 行](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r31-video-menu-row45-sq.png) ![S&Q 菜单页](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r31-page551-sq-menu.png) ![g2 绑定 S&Q](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r31-g2-fn2-bound-sq.png) ![g1 视频 i 菜单的 S&Q](https://raw.githubusercontent.com/YCX81/fenestra-z8/c027a6b64e8c37a64be4e6976674aace52ad90f4/docs/images/v717r31-g1-imenu-bound-sq.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/c027a6b64e8c37a64be4e6976674aace52ad90f4) |

### 2. NikonFirmwarePatch 功能扩展

上游：[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)，整合版本 `v0.5.1`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| N-RAW 12-bit 3:2 / Open Gate：新增独立的 N-RAW 12-bit 3:2（NEV）视频文件类型，支持 8.3K（8256×5504）30p / 25p / 24p，以及 4.1K（4128×2752）120p / 100p / 60p / 50p / 30p / 25p / 24p。取景、对焦区域和回放均按照 3:2 画幅显示。 | ![N-RAW 3:2 文件类型](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/video-file-type-nraw32.png) ![Open Gate 帧率选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/opengate-frame-rates.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| N-RAW 四档画质选择：提供 High、Fine、Normal、Basic 四种 N-RAW 画质选项，供用户根据画面细节、文件体积和录制需求选择。 | ![N-RAW 四档画质](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/nraw-quality-tiers.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| 变形宽银幕反挤压显示（Anamorphic Desqueeze）：支持关闭、1.25×、1.30×、1.33×、1.50×、1.60×、1.80×、2.00× 等倍率，按照镜头的压缩倍率校正取景、对焦辅助显示和影片回放画面。录像文件保留原始像素比例，后期仍需按对应倍率处理。 | ![反挤压倍率](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/desqueeze-options.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| ProRes 画质选择：提供 ProRes HQ、422（Standard）、LT、Proxy 四档画质，并为 HQ 档提供原生星标显示。各视频拍摄菜单库可以分别保存画质选择。 | ![ProRes 画质选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/prores-quality-options.png) ![ProRes HQ 标识](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/prores-quality-value.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| H.265 视频码率选择：提供原厂标称码率的 100%、60%、45%、30%、20% 五档目标码率，方便根据视频细节、运动量和存储需求选择录制质量。 | ![H.265 码率选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/h265-bitrate.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| Log 色彩模式扩展：提供 N-Log / BT.2020、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB 三种 Log 曲线与色域组合，并包含对应的菜单标签、图标和机内显示辅助（View Assist）。显示辅助仅用于监看，不会烘焙进录像文件。 | ![Log 设置](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/log-settings.png) ![Log 色彩空间](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/log-colour-spaces-zh.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| SDR HEIF 照片格式：允许在 SDR 色调模式下选择 HEIF 格式，拍摄 10-bit HEIF（`.HIF`）照片，无需切换到 HLG。支持 sRGB 和 Adobe RGB 色彩空间。 | ![SDR HEIF 格式](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/sdr-heif-format.png) ![SDR HEIF 色调模式](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/tone-mode-heif.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| 新增照片画幅比例：增加 4:3、2.39:1 和 65:24（XPan）三种图像区域，可通过照片拍摄菜单、i 菜单或指定 Fn 按键选择。JPEG、HEIF 和 NEF 均按照所选画幅实际裁切输出。 | ![照片裁切比例](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/image-area-crops.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| 机内 Pixel Shift 像素位移合成：在相机内浏览两张存储卡中的像素位移拍摄组，选择一组或多组进行合成，生成 NEFX 文件。支持完整的 4 / 8 / 16 / 32 张 FX、L、14-bit 无损压缩 NEF 组。 | ![像素位移组选择](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/pixelshift-groups.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| C15 / C30 RAW 预拍（RAW Pre-Capture）：支持在 C15 / C30 高速连拍模式下缓存快门释放前的历史画面，并与正式拍摄帧一起输出 RAW、RAW+JPEG 或 JPEG。支持 FX / DX 画幅以及 HE / HE★ RAW 画质选择。 | 无截图 | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |

### 3. 其他上游功能扩展

#### 3.1 单点主体侦测

上游：[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)，整合版本 `v36-lite`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| 单点 AF 主体侦测：使 Nikon Z8 在照片拍摄单点 AF 模式下也能使用现有的拍摄对象侦测引擎，在单点 AF 区域内识别拍摄对象。 | 无截图 | [z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection/tree/f1f6ac97fc7eff3b04bfbce72c23597a351f88f0) |
| 单点 AF 双框显示：同时显示单点 AF 对焦框和主体识别框，两个框可以共存。 | 无截图 | [z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection/tree/f1f6ac97fc7eff3b04bfbce72c23597a351f88f0) |
| 主体侦测选项与状态持久化：增加活动拍摄对象侦测选项菜单，切换选项后立即刷新显示，并在关机、重新开机及待机恢复后保留设置。 | 无截图 | [z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection/tree/f1f6ac97fc7eff3b04bfbce72c23597a351f88f0) |

#### 3.2 存储卡自定义 WAV 快门音

上游：[PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav)，整合版本 `v0.1.1`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| 自定义 WAV 快门音：允许从存储卡加载用户自己的 WAV 文件作为快门声音。用户可以在 `CUSTOM_SOUND` 文件夹中存放多个声音文件，在相机的「设定菜单 → 照相机声音 → 快门音类型」中选择 `Load WAV from card`，然后选取需要的声音。 | 无截图 | [z8-card-wav](https://github.com/PIPA12344/z8-card-wav/tree/2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6) |
| 自定义快门音管理：支持最多 20 个不同内容的 WAV 文件，选中后显示 `CUS`，并保存所选项目；原厂 A 到 E 快门音仍然可以正常选择和使用。 | 无截图 | [z8-card-wav](https://github.com/PIPA12344/z8-card-wav/tree/2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6) |

WAV 格式要求：48 kHz、双声道、16-bit PCM，时长不超过 1.5 秒。

#### 3.3 EXPEED 7 对焦优化模型

上游：[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)，整合五类主体识别模型与两类自动模式对象分类模型的优化权重。具体模型文件以本项目 docs/analysis/pcnnp-r17.md 和 src/z8aio/qdata.py 为准。

图形界面第一步的「自定义对焦优化模型」卡片展开后先显示「对象分类模型」，再显示「主体识别模型」。前者包含动物、车辆两类，副标题是「自动模式下的对象类型检测模型」。后者包含人物、动物、鸟类、车辆、飞机五类，副标题是「各类对焦主体的识别模型」。每个类别都可以在原厂和修改版之间切换，下拉按版本从新到旧排列，默认推荐在最上面。点击每行右侧问号弹出的模型说明卡片只显示文字，不包含图片，顺序与下拉相同。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| 自动模式动物模型优化（默认 QDATA_ANI_V2）：优化 Auto 模式动物与鸟类检测，默认 V2 降低天空小飞机误判为鸟；可选原厂、V1、CAL、V2。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 自动模式车辆模型优化（默认 QDATA_VEH_V2）：优化 Auto 模式车辆与飞机检测，默认 V2 减少飞机误判为汽车；可选原厂、V1、CAL、V2。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 人物识别模型优化（PCNNP700）：优化 EXPEED 7 人物主体检测模型，针对人物身体、头部和面部识别。 | ![人物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c/benchmarks/visuals/cmp_03_people_700.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 动物识别模型优化（PCNNP740）：优化动物主体检测模型，覆盖动物身体、头部和眼部识别。 | ![动物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c/benchmarks/visuals/cmp_04_animal_740.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 鸟类识别模型优化（默认 PCNNP744_V4）：默认采用 V4 姿态均衡权重，兼顾难姿态鸟眼锁焦、小鸟起锁与无鸟画面误报控制；支持在图形界面第一步自定义切换 V2、V3、V3_CAL、V4 或原厂。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 车辆识别模型优化（PCNNP750_CAL）：采用经过阈值校准的车辆检测权重，优化车辆及相关目标识别。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 飞机识别模型优化（PCNNP754）：优化飞机主体检测模型，覆盖机身、机头及驾驶舱等目标区域。 | ![飞机检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c/benchmarks/visuals/cmp_02_airplane_754.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |

注：表格中的对比图是上游项目文档的测试素材，不是图形界面说明卡片的内容，也不是 ModFusion 独立测试报告。

### 4. ModFusion 自有适配与工具

以下内容是 Z8 ModFusion 在整合过程中自行实现的功能行为适配或配套工具，不属于上述上游项目原生功能。此部分仅列出实际影响用户使用或生成流程的内容，不列出内部补丁合并、Hook、地址、字符串 ID 等纯工程实现细节。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| N-RAW 画质行为恢复：恢复整合后 N-RAW 画质选择的快照归一化行为，使 Fine 对应 High、Basic 对应 Normal，避免与原有拍摄设置的画质记录行为不一致。 | 无截图 | [Z8 ModFusion：r31 整合设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md)，[r32 整合设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md) |
| Live Photo 与自定义快门音协调：Live Photo 录制期间由 FENESTRA 接管快门声音请求，自定义 WAV 在 Live Photo 录制期间不播放；Live Photo 关闭时，自定义 WAV 快门音恢复正常。 | 无截图 | [Z8 ModFusion：r31 整合设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md) |
| 单点主体侦测默认全开：上游单点主体侦测在设置块初始全零（例如首次刷机）时默认关闭全部对焦模式的主体识别。本项目在不修改上游子模块的前提下通过合成期初始化逻辑改为首次刷机默认开启照片全部 10 项与视频全部 7 项（已在真机验证），旧版已有非 0 勾选配置升级后原样保留，用户手动关闭后掉电重启仍保持关闭。如果重设清零该设置块，也会按同样逻辑重新全开，但「重设全部设置」是否清零该块尚未实测。 | 无截图 | [Z8 ModFusion：默认全开设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md) |
| GUI 一键固件生成与验证工具：提供 Windows 图形界面，用户选择自备的官方 Z8 C 3.11 固件后，即可执行输入校验、预编译补丁应用、升级包生成和最终结果验证，并在输出目录里生成一个空的 `FENESTRA` 文件夹。普通用户无需克隆源码仓库，也无需安装 Python、LLVM 或 QEMU。 | 无截图 | [Z8 ModFusion：GUI 实现](https://github.com/GoldJohnKing/z8-modfusion/tree/main/src/z8aio_gui) · [用户使用说明](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/release-user-guide.md) |
