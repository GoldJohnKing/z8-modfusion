## 功能列表

本项目以 Nikon Z8 官方固件 C 3.11 为基准，整合多个已公开的第三方功能扩展。以下功能列表以本项目实际锁定的上游版本和提交为准，而非各上游仓库当前最新版本。

本版的 Build ID 是 `0x5503F436`，固件身份 05.01.p1。它通过了 z8-qemu 自动化冒烟和测试套件，没有上过真机。下面各表里的功能说明按上游文档和源码整理，除特别注明的地方外，在本整合版本上都没有真机结论。

### 整合结构：三层

本版的功能分三层，每层的来源和验证方式不同。

1. 底座层：z8-extended 的 C 4.71（提交 `80f3a63`，内部身份 `04.71.p3`，Build ID `0xABB06030`）。它从原厂 `Z_8_0311.bin` 构建，产物与原厂等长，NikonFirmwarePatch v0.5.2 以重定位包的形式叠在它里面。第 1 节和第 2 节的功能都在这一层。
2. 叠加层：本项目自己的三层写入，在底座之上合成。它们是 card-wav（存储卡自定义 WAV 快门音）、spaf（单点 AF 主体侦测）和连接它们的胶水层（三方文本链、N-RAW 跳板、Live 录音保护、单点主体侦测默认全开、连拍修复）。第 3 节的 3.1、3.2 两项和第 4 节的适配在这一层。card-wav 的代码单元在 MAIN 尾部的追加区里（`0x44F6C000` 到 `0x44F70708`），spaf 的两个单元和连接它们的跳板在追加区之后的四页里（`0x44F71000` 到 `0x44F75000`）。合成 MAIN 因此比原厂长 67,235 字节：card-wav 追加区 48,555 字节，补零到页边界 2,296 字节，四页 16,384 字节（设计 4.4）。
3. 卡上文件层：对焦优化模型和 `ZF_GRAIN.BIN`。固件里不写任何模型，图形界面程序把用户选的文件放进存储卡的 `FWEXT` 目录，固件从卡上读取（第 3 节的 3.3）。这一层可以不改固件就换文件。

三层的固定值和合成记录见 [BASELINE.md](../BASELINE.md)。

### 1. z8-extended 扩展

上游：[YCX81/z8-extended](https://github.com/YCX81/z8-extended)，提交 `80f3a63`（C 4.71，内部身份 `04.71.p3`，上游没有打 tag）。全部功能直接编译在固件里，不需要插件文件，存储卡上只需要一个 `FWEXT` 目录。入口在「设定菜单」第 0 行 `Z8 扩展设置`（页面 `0x5D5`），根页有 10 行：实况照片、胶片模拟 / HDF、3D LUT 调色、C64 滤镜槽、竖屏录像、慢与快动作 (S&Q)、人脸优先与注册、对焦策略、诊断与恢复默认、返回。每一行按机身 `?` 键可以打开多行可滚动的帮助页。卡上有 `SAFE.FLAG`，或者两张卡上都没有 `FWEXT` 目录时，扩展功能进入安全旁路，根页只剩 4 行。本节的截图来自上游仓库。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| Z8 扩展菜单与只读诊断：提供上面 10 行的扩展菜单。诊断页第 1 行的固件字样是 `C 4.71r2 AI+S&Q EL1`，这是上游写进固件的文字（合成 MAIN 偏移 `0x6E1FD`），和本项目在相机「固件版本」页显示的 05.01（对应内部身份 05.01.p1）不同。安全旁路的页面上可以在机内创建 `FWEXT` 目录。 | ![设定菜单第 0 行](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-setup-menu-zh.png) ![C 4.71 扩展设置根页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-ext-root-zh.png) ![安全旁路，无卡](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-safe-bypass-nocard-zh.png) ![诊断页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-ext-diag-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 人脸优先与注册：最多注册 8 位 VIP 人脸，对焦时优先跟拍已注册的人。注册走拍照或相册两条照片链路，有一个 2×4 的头像网格，可以绑定到原厂 `f2` 自定义控制。照片和视频模式都支持。 | ![人脸优先菜单](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-faceprio-menu-zh.png) ![2×4 头像网格](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-p0-grid-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 对焦策略：主页面 10 行加高级设置 5 行。`策略开关` 是总开关，也是卡上模型文件的加载条件。它下面有场景预设（飞鸟生态、人像活动、运动抓拍、交通赛车、自定义 CFG）、对焦风格（标准、松下风格、索尼风格、融合）、遮挡续追、部位稳定、副路高清加速、飞鸟主路模型（稳健单路、高召回雷达）。高级设置里有防背景抢焦、景深缩窗和 Wave 2 眼部/防树枝。 | ![对焦策略主页面](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-afopt-main-zh.png) ![对焦策略激活](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-afopt-active-zh.png) ![高级设置](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-afopt-more-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| Nikon Zf 动态胶片颗粒模拟：提供 Zf 风格的银盐颗粒，有 6 档颗粒强度、小、中、大 3 档颗粒尺寸，以及清晰和 Zf 原版两种颗粒锐度，颗粒参数可以关联不同的优化校准。固件自带一份默认颗粒数据，卡上放 `ZF_GRAIN.BIN`（27,588 字节）时优先用卡上的。本项目的图形界面程序默认把这个文件放进 `FWEXT`，来源和分发约束见 [Release 资产清单](release-assets.md)。 | ![胶片模拟与 HDF 子页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-ext-filmsim-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 三风格高光柔焦 HDF（Highlight Diffusion Filter）：提供高光扩散效果，有标准、黑柔、白柔三种风格，每种风格有关闭、弱（1/8）、中（1/4）、强（1/2）四档，可以与胶片颗粒同时使用。连拍与回放期间的 HDF 在后台分步处理。胶片模拟子菜单的「RAW 预览应用」决定 NEF 内嵌预览是否套用 HDF 与颗粒，有关闭、仅 HDF、HDF 加颗粒三档，默认关闭。 | ![HDF 标准](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r30-hdf-standard.png) ![HDF 黑柔](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r30-hdf-blackmist.png) ![HDF 白柔](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r30-hdf-whitemist.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 连续实况照片（Live Photo）：拍摄照片时同步记录一段 1280×852 的 HEVC 短视频，码率 12 Mbps，带 48 kHz 24-bit 立体声，支持连续拍摄。照片与短片可以关联回放，按 `REC` 键用原厂的有声播放器播放短片。短片和照片默认写到 `DCIM/100LIVE_`，iPhone 和 Mac 可以直接识别为 Live Photo。拍摄画质要设为 JPEG 或 RAW + JPEG。 | ![实况照片子页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-ext-livephoto-zh.png) ![取景时的 Live 状态](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-liveview-ready.png) ![REC 键回放](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/playback-mov-player.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| Live Photo 状态显示与快捷回放：在取景及照片回放界面显示 Live 状态标识，可以指定 `REC` 按键作为 Live Photo 短片的快捷回放入口。 | ![回放页的 Live 状态](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-playback-live-badge.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 实时 3D LUT 调色：从存储卡的 `FWEXT` 目录（可以分一级分类目录）加载 `.cube` LUT 文件，单个文件不超过 2 MiB，文件名用 ASCII 字符。通过照片拍摄菜单第 47 项（选择 LUT）调用，浏览器每页 20 项。实时取景预览、照片直出应用和实况视频应用可以分别开关，14-bit NEF RAW 不应用该 LUT。上游文档提示，开启实时取景预览后取景帧数可能在 60 和 30 之间变化，关闭预览即可恢复。 | ![照片菜单的选择 LUT](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717-lut-photo-menu-zh.png) ![LUT 分类列表](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717-lut-categories-zh.png) ![LUT 文件列表](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717-lut-list-zh.png) ![实时取景的 LUT 效果](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-liveview-lut-active.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| C64 Picture Control 滤镜槽：把照片与视频的自定义优化校准槽位从原厂 9 槽扩展到 64 槽，槽位上限可选 64、32、9 三档，可以选择首选存储卡，并提供 `[FC]C-10` 至 `[FC]C-64` 的原生图标和 Fn 拨盘切槽。 | ![i 菜单的 C-10 图标](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v715-c64-imenu-zh.png) ![Fn 拨盘切槽](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v715-c64-fn-strip-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 竖屏录像（Portrait Video）：在「Z8 扩展设置」根页就地开关，录像文件与回放元数据里保留正确的竖屏方向信息，开关状态保存到存储卡。 | ![竖屏录像待机](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/portrait-video-standby.png) ![竖屏录像画面](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/portrait-video-rec.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 原生慢与快动作（S&Q）：提供 5 档慢动作（24p、25p、30p、50p、60p）和 6 档快动作（2x、4x、8x、12x、24x、30x）。H.264、H.265 和 Proxy MP4 走一条录制管线，ProRes 和 N-RAW 走另一条，两条管线都支持。入口有三处：视频拍摄菜单第 45 行（子菜单共 13 行）、g2 自定义控制第 94 项和 g1 视频 i 菜单第 39 项。S&Q 激活时录像固定静音，子菜单里没有静音开关，可用的档位随当前拍摄帧率限定。 | ![视频拍摄菜单第 45 行](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r31-video-menu-row45-sq.png) ![S&Q 菜单页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-sq-page551-zh.png) ![g2 绑定 S&Q](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r31-g2-fn2-bound-sq.png) ![g1 视频 i 菜单的 S&Q](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r31-g1-imenu-bound-sq.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |

### 2. NikonFirmwarePatch 功能扩展

上游：[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)，整合版本 `v0.5.2`（提交 `b01d1a6`）。它由 z8-extended 的兼容层重定位后叠在底座里，没有拷贝或 fork 上游代码。上游 v0.5.2 新增的机内「关于NFP」页面在这个底座里没有保留，署名改由图形界面的「组件与许可」页和 [Release 资产清单](release-assets.md) 给出。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| N-RAW 12-bit 3:2 / Open Gate：新增独立的 N-RAW 12-bit 3:2（NEV）视频文件类型，支持 8.3K（8256×5504）30p / 25p / 24p，以及 4.1K（4128×2752）120p / 100p / 60p / 50p / 30p / 25p / 24p。取景、对焦区域和回放均按照 3:2 画幅显示。 | ![N-RAW 3:2 文件类型](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/video-file-type-nraw32.png) ![Open Gate 帧率选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/opengate-frame-rates.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| N-RAW 四档画质选择：提供 High、Fine、Normal、Basic 四种 N-RAW 画质选项。 | ![N-RAW 四档画质](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/nraw-quality-tiers.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| 变形宽银幕反挤压显示（Anamorphic Desqueeze）：支持关闭、1.25×、1.30×、1.33×、1.50×、1.60×、1.80×、2.00× 等倍率，按照镜头的压缩倍率校正取景、对焦辅助显示和影片回放画面。录像文件保留原始像素比例，后期仍需按对应倍率处理。 | ![反挤压倍率](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/desqueeze-options.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| ProRes 画质选择：提供 ProRes HQ、422（Standard）、LT、Proxy 四档画质，并为 HQ 档提供原生星标显示。各视频拍摄菜单库可以分别保存画质选择。 | ![ProRes 画质选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/prores-quality-options.png) ![ProRes HQ 标识](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/prores-quality-value.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| H.265 视频码率选择：提供原厂标称码率的 100%、60%、45%、30%、20% 五档目标码率。 | ![H.265 码率选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/h265-bitrate.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| Log 色彩模式扩展：提供 N-Log / BT.2020、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB 三种 Log 曲线与色域组合，并包含对应的菜单标签、图标和机内显示辅助（View Assist）。显示辅助仅用于监看，不会烘焙进录像文件。 | ![Log 设置](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/log-settings.png) ![Log 色彩空间](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/log-colour-spaces-zh.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| SDR HEIF 照片格式：允许在 SDR 色调模式下选择 HEIF 格式，拍摄 10-bit HEIF（`.HIF`）照片，无需切换到 HLG。支持 sRGB 和 Adobe RGB 色彩空间。 | ![SDR HEIF 格式](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/sdr-heif-format.png) ![SDR HEIF 色调模式](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/tone-mode-heif.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| 新增照片画幅比例：增加 4:3、2.39:1 和 65:24（XPan）三种图像区域，可通过照片拍摄菜单、i 菜单或指定 Fn 按键选择。JPEG、HEIF 和 NEF 均按照所选画幅实际裁切输出。上游提醒，刷入其他固件之前先把照片的图像区域改回 FX。 | ![照片裁切比例](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/image-area-crops.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| RAW 不裁切（v0.5.2 新增）：在照片拍摄菜单的「图像区域」里打开后，可以按 DX、1:1、4:3、16:9、2.39:1 或 65:24 构图，取景和配套的 JPEG / HEIF 保持所选范围，NEF 保留 FX 全幅数据。C15 到 C120 的高速画面捕捉不使用这个开关。 | 无截图 | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| 机内 Pixel Shift 像素位移合成：在相机内浏览两张存储卡中的像素位移拍摄组，选择一组或多组进行合成，生成 NEFX 文件。支持完整的 4 / 8 / 16 / 32 张 FX、L、14-bit 无损压缩 NEF 组。 | ![像素位移组选择](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/pixelshift-groups.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| RAW 预拍（RAW Pre-Capture）：在高速连拍模式下缓存快门释放前的画面，并与正式拍摄帧一起输出。v0.5.2 在 C15 / C30（FX 或 DX）之外增加 C60（DX）和 C120（FX 视角、S）两档，支持 HE / HE★ RAW 画质，四档都可以写 NEF。 | 无截图 | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |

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
| 自定义快门音管理：支持最多 20 个不同内容的 WAV 文件，选中后显示 `CUS`，并保存所选项目，原厂 A 到 E 快门音仍然可以正常选择和使用。 | 无截图 | [z8-card-wav](https://github.com/PIPA12344/z8-card-wav/tree/2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6) |

WAV 格式要求：48 kHz、双声道、16-bit PCM，时长不超过 1.5 秒。

#### 3.3 卡上文件提供的对焦优化模型

模型文件的来源有两个。15 个文件来自 [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)（提交 `ba7270a`），鸟类的 TRUNK1 和 FIELD1 两个文件来自百度贴吧尼康吧吧友「残念ながら.」的项目 E7.5-preview（https://tieba.baidu.com/p/11307392932）。18 个文件的大小、SHA-256 和来源记在 `rules/card-assets.json`，文件本身不入 Git，只在本地 `card-assets/` 目录和图形界面程序里。

固件里不写模型。图形界面第一步的「自定义对焦优化模型」卡片展开后先显示「对象分类模型」，再显示「主体识别模型」。前者包含自动模式动物、自动模式车辆两类，后者包含人物、动物、鸟类、车辆、飞机五类。每个类别都可以选一个版本或选「原厂」，下拉按版本从新到旧排列，默认推荐在最上面。选了某个版本，程序把对应的文件按固定文件名放进 `FWEXT`，同一时间一个文件名只能放一个版本，所以带后缀的文件（例如 `PCNNP744_FIELD1.BIN`）投放时改名（成为 `PCNNP744.BIN`）。选「原厂」的类别不放文件，卡上已有的同名文件被删除。程序只管下面 7 个模型文件名加 `ZF_GRAIN.BIN` 这 8 个名字，其他文件不动，列在报告里。

| 类别 | `FWEXT` 里的文件名 | 可选版本（第一个是默认） | 来源 |
|---|---|---|---|
| 人物 700 | `PCNNP700.BIN` | opt（「人 People」）、原厂 | expeed7-models |
| 动物 740 | `PCNNP740.BIN` | opt（「动物 Animal」）、原厂 | expeed7-models |
| 鸟类 744 | `PCNNP744.BIN` | field1、trunk1、v4、v3_cal、v3、v2、原厂 | field1 和 trunk1 来自 E7.5-preview，其余来自 expeed7-models |
| 车辆 750 | `PCNNP750.BIN` | cal、opt、原厂 | expeed7-models |
| 飞机 754 | `PCNNP754.BIN` | opt（「飞机 Airplane」）、原厂 | expeed7-models |
| 自动模式动物 | `QDATA_ANI.BIN` | v2、cal、v1、原厂 | expeed7-models |
| 自动模式车辆 | `QDATA_VEH.BIN` | v2、cal、v1、原厂 | expeed7-models |

| 功能 | 截图 | 项目来源 |
|---|---|---|
| 自动模式动物模型优化（默认 QDATA_ANI_V2）：优化 Auto 模式动物与鸟类检测，默认 V2 降低天空小飞机误判为鸟。可选原厂、V1、CAL、V2。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 自动模式车辆模型优化（默认 QDATA_VEH_V2）：优化 Auto 模式车辆与飞机检测，默认 V2 减少飞机误判为汽车。可选原厂、V1、CAL、V2。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 人物识别模型优化（PCNNP700）：优化 EXPEED 7 人物主体检测模型，针对人物身体、头部和面部识别。 | ![人物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c/benchmarks/visuals/cmp_03_people_700.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 动物识别模型优化（PCNNP740）：优化动物主体检测模型，覆盖动物身体、头部和眼部识别。 | ![动物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c/benchmarks/visuals/cmp_04_animal_740.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 鸟类识别模型优化（默认 FIELD1）：默认 FIELD1，「来自贴吧用户 残念ながら. 的另一款鸟类对焦模型，在 TRUNK1 的基础上减少了误报」。可选 TRUNK1（「来自贴吧用户 残念ながら. 的鸟类对焦模型，据测试是目前效果最好的模型」）、V4、V3_CAL、V3、V2 或原厂。FIELD1 和 TRUNK1 投放时都改名为 `PCNNP744.BIN`。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c)、E7.5-preview |
| 车辆识别模型优化（默认 PCNNP750_CAL）：默认采用经过阈值校准的车辆检测权重，可选未校准的原版或原厂。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |
| 飞机识别模型优化（PCNNP754）：优化飞机主体检测模型，覆盖机身、机头及驾驶舱等目标区域。 | ![飞机检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c/benchmarks/visuals/cmp_02_airplane_754.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/ba7270a658793eb3cb0d1136e5aa2241d54ccb0c) |

模型生效的条件（按 z8-extended 的源码 `modules/ai-af/z8_allinone_probe.c` 和 `z8_route_b_loader.c`）：

- 五类主体识别模型（PCNNP）在下面四个条件里任一成立时从卡上加载：「策略开关」打开，「飞鸟主路模型」选「高召回雷达」，卡上有 `SNAP*.REQ`，卡上有 `PCNNP_FORCE.REQ`。
- 两类对象分类模型（QData）在「策略开关」打开（读的是卡上保存的 `AFOPT0/1.CFG`，所以打开后要重启一次相机）或卡上有 `ROUTEB_FORCE.REQ` 时加载。
- 「策略开关」默认关闭。打开它不只换权重，还会打开 z8-extended 的整套对焦策略，详见 [普通用户使用说明](release-user-guide.md) 第四节。
- 两条通路都先在缓冲区里校验文件，校验不过就不碰正在使用的权重。

z8-extended 还能从 `FWEXT` 读下面这些模型文件，本项目不分发它们，图形界面程序也不投放它们。用户自己把它们放进 `FWEXT` 时，程序不动它们，只在报告里列为不是本程序管理的文件。

| 文件 | 用途（按 z8-extended 文档） |
|---|---|
| `BIRD_C2.BIN` | 照片模式下飞鸟的局部高清放大与双 NPU 复核，与「高召回雷达」联动 |
| `M1U480.BIN` | 照片模式下自动模式的 480p 30 Hz 全幅高清检测器（副路高清加速） |
| `FACE_C2.BIN` | 照片和视频模式下人物远景、小脸的高清放大 |
| `FACEMDL_A1A.BIN` | ARM64 INT8 人脸复核模型，与 `FACENP` 交叉核对 |
| `BODYNP.BIN` | 人体 Re-ID 续追模型 |
| `PCNNP74R.BIN` | 飞鸟主路的「高召回雷达」检测器 |
| `FACENP_V3_PCS16.BIN` | VIP 人脸优先的 96×96 模型（投放时改名为 `FACENP.BIN`） |

注：表格中的对比图是上游项目文档的测试素材，不是图形界面说明卡片的内容，也不是 ModFusion 独立测试报告。上游离线测量里的检出与误报取舍见 [主体识别模型分析](analysis/pcnnp-r17.md)（r17 底座时期的记录），这些数字不是本版的真机测量结果。

### 4. ModFusion 自有适配与工具

以下内容是 Z8 ModFusion 在整合过程中自行实现的功能行为适配或配套工具，不属于上述上游项目原生功能。此部分仅列出实际影响用户使用或生成流程的内容，不列出内部补丁合并、Hook、地址、字符串 ID 等纯工程实现细节。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| N-RAW 画质行为恢复：恢复整合后 N-RAW 画质选择的快照归一化行为，使 Fine 对应 High、Basic 对应 Normal，避免与原有拍摄设置的画质记录行为不一致。 | 无截图 | [整合设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md) |
| Live Photo 与自定义快门音协调：Live Photo 录制期间由 z8-extended 接管快门声音请求，自定义 WAV 在 Live Photo 录制期间不播放。Live Photo 关闭时，自定义 WAV 快门音恢复正常。 | 无截图 | [整合设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md) |
| 单点主体侦测默认全开：上游单点主体侦测在设置块初始全零（例如首次刷机）时默认关闭全部对焦模式的主体识别。本项目在不修改上游子模块的前提下通过合成期初始化逻辑改为首次刷机默认开启照片全部 10 项与视频全部 7 项（r31 底座上已真机验证），旧版已有非 0 勾选配置升级后原样保留，用户手动关闭后掉电重启仍保持关闭。如果重设清零该设置块，也会按同样逻辑重新全开，但「重设全部设置」是否清零该块尚未实测。 | 无截图 | [默认全开设计](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md) |
| GUI 一键固件生成与验证工具：提供 Windows 图形界面，用户选择自备的官方 Z8 C 3.11 固件、按需选好模型版本后，即可执行输入校验、预编译补丁应用、升级包生成和最终结果验证，并在输出目录里建好 `FWEXT` 文件夹、放入所选的模型文件和 `ZF_GRAIN.BIN`，写出 `card-models.json`。普通用户无需克隆源码仓库，也无需安装 Python、LLVM 或 QEMU。 | 无截图 | [Z8 ModFusion：GUI 实现](https://github.com/GoldJohnKing/z8-modfusion/tree/main/src/z8aio_gui) · [用户使用说明](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/release-user-guide.md) |
| 配套工具与使用手册：图形界面的「配套工具」页内嵌滤镜槽管理（Nikon Slot Manager）、LUT 转 NP3 工具、NikonFirmwarePatch 的视频后期 F LUT 包 v0.5.2 和内置的快门声剪辑工具，另有在线的色彩图鉴。「使用手册」区内嵌 z8-extended 作者 YCX81 编写的两份 PDF：入门指南（初级用户）和固件功能及使用说明（详细）。滤镜槽管理工具在打包时把目录名从 `FENESTRA` 改成 `FWEXT`，改动不进上游仓库。 | 无截图 | [用户使用说明](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/release-user-guide.md) |
