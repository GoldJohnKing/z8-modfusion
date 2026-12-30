## 功能列表

本项目以 Nikon Z8 官方固件 C 3.11 为基准，整合多个已公开的第三方功能扩展。以下功能列表以本项目实际锁定的上游版本和提交为准，而非各上游仓库当前最新版本。

固件身份与验证状态以 `release-manifest.json` 为准（`device_verified` 字段承载真机验证状态）。下面各表里的功能说明按上游文档和源码整理，除特别注明的地方外，在整合版本上都没有真机结论。

### 整合结构：三层

本版的功能分三层，每层的来源和验证方式不同。

1. 底座层：z8-extended（固定提交见子模块索引）。它从原厂 `Z_8_0311.bin` 构建，产物与原厂等长，NikonFirmwarePatch 以重定位包的形式叠在它里面。第 1 节和第 2 节的功能都在这一层。
2. 叠加层：本项目自己的三层写入，在底座之上合成。它们是 card-wav（存储卡自定义 WAV 快门音）、spaf（单点 AF 主体侦测）和连接它们的胶水层（三方文本链、N-RAW 跳板、Live 录音保护、单点主体侦测默认全开、连拍修复）。第 3 节的 3.1、3.2 两项和第 4 节的适配在这一层。card-wav 的代码单元在 MAIN 尾部的追加区里（`0x44F6C000` 到 `0x44F70708`），spaf 的两个单元和连接它们的跳板在追加区之后的四页里（`0x44F71000` 到 `0x44F75000`）。合成 MAIN 因此比原厂长 67,235 字节：card-wav 追加区 48,555 字节，补零到页边界 2,296 字节，四页 16,384 字节。
3. 卡上文件层：对焦优化模型和 `ZF_GRAIN.BIN`。固件里不写任何模型，图形界面程序把用户选的文件放进存储卡的 `FWEXT` 目录，固件从卡上读取（第 3 节的 3.3）。这一层可以不改固件就换文件。

三层的固定值与合成记录见 [DEVELOPMENT.md](../DEVELOPMENT.md) 的第二节与 [release-manifest.json](../release-manifest.json)。

### 1. z8-extended 扩展

上游：[YCX81/z8-extended](https://github.com/YCX81/z8-extended)。全部功能直接编译在固件里，不需要插件文件，存储卡上只需要一个 `FWEXT` 目录。入口在「设定菜单」第 0 行 `Z8 扩展设置`（页面 `0x5D5`），提供实况照片、胶片模拟 / HDF、3D LUT 调色、C64 滤镜槽、竖屏录像、视频双卡录制、Gyroflow 数据、慢与快动作 (S&Q)、连拍速度、人脸优先与注册、对焦策略、DX 镜头允许 FX 画幅、诊断与恢复默认等入口。每一行按机身 `?` 键可以打开多行可滚动的帮助页。卡上有 `SAFE.FLAG`，或者两张卡上都没有 `FWEXT` 目录时，扩展功能进入安全旁路，根页只剩 4 行。本节的截图来自上游仓库。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| Z8 扩展菜单与只读诊断：提供上面 10 行的扩展菜单。诊断页第 1 行的固件字样是上游写进固件的文字，本项目没有改它，它和相机「固件版本」页显示的版本号不同。安全旁路的页面上可以在机内创建 `FWEXT` 目录。 | ![设定菜单第 0 行](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-setup-menu-zh.png) ![C 4.71 扩展设置根页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-ext-root-zh.png) ![安全旁路，无卡](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-safe-bypass-nocard-zh.png) ![诊断页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-ext-diag-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 人脸优先与注册：最多注册 8 位 VIP 人脸，对焦时优先跟拍已注册的人。注册走拍照或相册两条照片链路，有一个 2×4 的头像网格，可以绑定到原厂 `f2` 自定义控制。照片和视频模式都支持。 | ![人脸优先菜单](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-faceprio-menu-zh.png) ![2×4 头像网格](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-p0-grid-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 对焦策略：主页面 10 行加高级设置 5 行。`策略开关` 是总开关，也是卡上模型文件的加载条件。它下面有场景预设（飞鸟生态、人像活动、运动抓拍、交通赛车、自定义 CFG）、对焦风格（标准、松下风格、索尼风格、融合）、遮挡续追、部位稳定、副路高清加速、飞鸟主路模型（稳健单路、高召回雷达）。高级设置里有防背景抢焦、景深缩窗和 Wave2 眼部/防树枝。 | ![对焦策略主页面](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-afopt-main-zh.png) ![对焦策略激活](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-afopt-active-zh.png) ![高级设置](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-afopt-more-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| Nikon Zf 动态胶片颗粒模拟：提供 Zf 风格的银盐颗粒，有 6 档颗粒强度、小、中、大 3 档颗粒尺寸，以及清晰和 Zf 原版两种颗粒锐度，颗粒参数可以关联不同的优化校准。固件自带一份默认颗粒数据，卡上放 `ZF_GRAIN.BIN`（27,588 字节）时优先用卡上的。本项目的图形界面程序总是把这个文件放进 `FWEXT`，来源和分发约束见 [Release 资产清单](release-assets.md)。 | ![胶片模拟与 HDF 子页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-ext-filmsim-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 三风格高光柔焦 HDF（Highlight Diffusion Filter）：提供高光扩散效果，有标准、黑柔、白柔三种风格，每种风格有关闭、弱（1/8）、中（1/4）、强（1/2）四档，可以与胶片颗粒同时使用。连拍与回放期间的 HDF 在后台分步处理。胶片模拟子菜单的「RAW 预览应用」决定 NEF 内嵌预览是否套用 HDF 与颗粒，有关闭、仅 HDF、HDF 加颗粒三档，默认关闭。 | ![HDF 标准](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r30-hdf-standard.png) ![HDF 黑柔](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r30-hdf-blackmist.png) ![HDF 白柔](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r30-hdf-whitemist.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 连续实况照片（Live Photo）：拍摄照片时同步记录一段 1280×852 的 HEVC 短视频，码率 12 Mbps，带 48 kHz 24-bit 立体声，支持连续拍摄。照片与短片可以关联回放，按 `REC` 键用原厂的有声播放器播放短片。短片和照片默认写到 `DCIM/100LIVE_`，iPhone 和 Mac 可以直接识别为 Live Photo。拍摄画质要设为 JPEG 或 RAW + JPEG。 | ![实况照片子页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-ext-livephoto-zh.png) ![取景时的 Live 状态](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-liveview-ready.png) ![REC 键回放](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/playback-mov-player.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| Live Photo 状态显示与快捷回放：在取景及照片回放界面显示 Live 状态标识，可以指定 `REC` 按键作为 Live Photo 短片的快捷回放入口。 | ![回放页的 Live 状态](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-playback-live-badge.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 实时 3D LUT 调色：从存储卡的 `FWEXT` 目录（可以分一级分类目录）加载 `.cube` LUT 文件，单个文件不超过 2 MiB，文件名用 ASCII 字符。通过照片拍摄菜单第 47 项（选择 LUT）调用，浏览器每页 20 项。实时取景预览、照片直出应用和实况视频应用可以分别开关，14-bit NEF RAW 不应用该 LUT。上游文档提示，开启实时取景预览后取景帧数可能在 60 和 30 之间变化，关闭预览即可恢复。 | ![照片菜单的选择 LUT](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717-lut-photo-menu-zh.png) ![LUT 分类列表](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717-lut-categories-zh.png) ![LUT 文件列表](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717-lut-list-zh.png) ![实时取景的 LUT 效果](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r25-liveview-lut-active.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| C64 Picture Control 滤镜槽：把照片与视频的自定义优化校准槽位从原厂 9 槽扩展到 64 槽，槽位上限可选 64、32、9 三档，可以选择首选存储卡，并提供 `[FC]C-10` 至 `[FC]C-64` 的原生图标和 Fn 拨盘切槽。 | ![i 菜单的 C-10 图标](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v715-c64-imenu-zh.png) ![Fn 拨盘切槽](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v715-c64-fn-strip-zh.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 竖屏录像（Portrait Video）：在「Z8 扩展设置」根页就地开关，录像文件与回放元数据里保留正确的竖屏方向信息，开关状态保存到存储卡。 | ![竖屏录像待机](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/portrait-video-standby.png) ![竖屏录像画面](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/portrait-video-rec.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 原生慢与快动作（S&Q）：提供 5 档慢动作（24p、25p、30p、50p、60p）和 6 档快动作（2x、4x、8x、12x、24x、30x）。H.264、H.265 和 Proxy MP4 走一条录制管线，ProRes 和 N-RAW 走另一条，两条管线都支持。入口有三处：视频拍摄菜单第 45 行（子菜单共 13 行）、g2 自定义控制第 94 项和 g1 视频 i 菜单第 39 项。S&Q 激活时录像固定静音，子菜单里没有静音开关，可用的档位随当前拍摄帧率限定。 | ![视频拍摄菜单第 45 行](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r31-video-menu-row45-sq.png) ![S&Q 菜单页](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/c471-sq-page551-zh.png) ![g2 绑定 S&Q](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r31-g2-fn2-bound-sq.png) ![g1 视频 i 菜单的 S&Q](https://raw.githubusercontent.com/YCX81/z8-extended/80f3a63bf7f56cbee4738c138c46f388f0c49529/docs/images/v717r31-g1-imenu-bound-sq.png) | [z8-extended](https://github.com/YCX81/z8-extended/tree/80f3a63bf7f56cbee4738c138c46f388f0c49529) |
| 前拨轮与照片 i 菜单切换 LUT：在 3D LUT 总开关开启时，按住已分配「设定优化校准/LUT」的按键并转动前拨轮，可循环切换卡上的 LUT（创意优化校准仍调效果级别）。照片 i 菜单（f1）另提供「选择 LUT」格子。切换 .cube 文件采用连续流式载入。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |
| 飞鸟对焦追踪（Bird AF）：随实时取景逐帧跟踪目标并扣除机身转动，快门 1/1250 秒起跟踪鸟头，支持相位对焦四线加权滤波、运动状态机预测、FTZ 镜头近目标减速以及非 3:2 画幅坐标适配。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |
| 高速连拍提速（C30 40 张/秒、C120 140 张/秒）：在「Z8 扩展设置 → 连拍速度」中分别开关，默认关闭。C30 提升到 40 张/秒（支持 FX 和 DX），C120 提升到 140 张/秒（FX，最慢快门 1/160 秒），借助 NFP 的 RAW 预拍管线工作。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |
| 视频双卡录制：在「Z8 扩展设置 → 视频双卡录制」中配置。常规视频（H.264 / H.265 / ProRes 422 HQ）支持双卡同步录制，RAW 代理（N-RAW / ProRes RAW HQ）支持仅主卡、仅副卡、双卡或不写，具备副卡空间检查、单卡故障停录保护和 FAT32 4 GB 自动停录。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |
| DX 镜头允许 FX 画幅：在「Z8 扩展设置」中就地开关，默认关闭。开启后接上 DX 镜头仍按所选影像区域和视频画面尺寸拍摄。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |
| CL / CH RAW 预拍（实验功能）：由原厂 d3 预拍设置控制，CL 和 CH 各档速度均支持无时长限制的半按预拍（20 张/秒时上限 0.5 秒，其余最高 1 秒），未选中照片在显像前释放缓存，d3 关闭时保持原厂行为。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |
| Gyroflow 运动数据（实验功能）：在「Z8 扩展设置 → Gyroflow 数据」中开关（关闭、开启、原始，默认关闭）。录像时记录陀螺仪、加速度计、卷帘快门和机身防抖传感器位移，录后后台写入 MOV/MP4（N-RAW 另存同名 .gcsv 文件）供 Gyroflow 防抖使用。 | 暂无截图 | [z8-extended](https://github.com/YCX81/z8-extended) |

### 2. NikonFirmwarePatch 功能扩展

上游：[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)。它由 z8-extended 的兼容层重定位后叠在底座里，没有拷贝或 fork 上游代码。上游新增的机内「关于NFP」页面在这个底座里没有保留，署名改由图形界面的「组件与许可」页和 [Release 资产清单](release-assets.md) 给出。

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
| RAW 不裁切：在照片拍摄菜单的「图像区域」里打开后，可以按 DX、1:1、4:3、16:9、2.39:1 或 65:24 构图，取景和配套的 JPEG / HEIF 保持所选范围，NEF 保留 FX 全幅数据。C15 到 C120 的高速画面捕捉不使用这个开关。 | 无截图 | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| 机内 Pixel Shift 像素位移合成：在相机内浏览两张存储卡中的像素位移拍摄组，选择一组或多组进行合成，生成 NEFX 文件。支持完整的 4 / 8 / 16 / 32 张 FX、L、14-bit 无损压缩 NEF 组。 | ![像素位移组选择](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf/docs/images/pixelshift-groups.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |
| RAW 预拍（RAW Pre-Capture）：在高速连拍模式下缓存快门释放前的画面，并与正式拍摄帧一起输出。在 C15 / C30（FX 或 DX）之外提供 C60（DX）和 C120（FX 视角、S）两档，支持 HE / HE★ RAW 画质，四档都可以写 NEF。 | 无截图 | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf) |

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

模型文件来自 [YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)（固定提交见子模块索引，CC BY-NC-SA 4.0 加摄影商用例外，其中 CAL 档含贡献者 RdWing 的校准），鸟类的 TRUNK1 与百度贴吧尼康吧吧友「残念ながら.」的项目 E7.5-preview（https://tieba.baidu.com/p/11307392932）发布的同名文件逐字节相同。全部文件的大小、SHA-256 和来源记在 `rules/card-assets.json`，文件本身不入 Git，只在本地 `card-assets/` 目录和图形界面程序里。`ZF_GRAIN.BIN` 例外，它是从尼康固件提取的素材，见 [Release 资产清单](release-assets.md)。

固件里不写模型。图形界面第一步的「自定义对焦优化模型」卡片展开后有四组：主体识别模型、对象分类模型、AI 对焦增强模型、VIP 人脸优先模型。类别分两种，选择语义不同：

- 替换权重类（前两组，固件里有原厂权重）：每个类别选一个版本或「原厂」，下拉按版本从新到旧排列，默认推荐在最上面。选了版本，程序把文件按这个版本自己的固定文件名放进 `FWEXT`，同一时间一个文件名只有一个版本，所以带后缀的源文件（例如 `PCNNP744_V4.BIN`）投放时改名（成为 `PCNNP744.BIN`）；选「原厂」不放文件，卡上已有的同名文件被删除。
- 增强类（后两组，固件里没有原厂对应）：只有版本可选，程序总是放置所选版本，没有「原厂」一档。这类模型服务的功能在相机里有自己的开关：副路高清加速、飞鸟主路模型、Wave2 眼部/防树枝在「对焦策略」菜单，人脸优先在「人脸优先与注册 → 优先模式」（默认关闭）。文件在卡上时开关才有模型可用，功能启停由菜单决定。

自动主体高清副 NPU 的三个规格是同一功能位的二选一：m1u384 投放为 `M1U384.BIN`，另外两个投放为 `M1U480.BIN`；固件加载器先找 `M1U384.BIN`，没有它才用 `M1U480.BIN`。换版本导致某个固定文件名这次没有投放时，程序把卡上的旧文件删掉（换自动主体高清的规格就是这样删掉另一个 M1U 文件）。程序只管下面这些固定文件名加 `ZF_GRAIN.BIN`，`FWEXT` 里其他文件（相机写回的状态文件、LUT 等）一律不动，列在报告里。

| 类别 | `FWEXT` 里的文件名 | 可选版本（第一个是默认） | 来源 |
|---|---|---|---|
| 人物 700 | `PCNNP700.BIN` | opt（「人 People」）、原厂 | expeed7-models |
| 动物 740 | `PCNNP740.BIN` | opt（「动物 Animal」）、原厂 | expeed7-models |
| 鸟类 744 | `PCNNP744.BIN` | v4、v5_1、v5_384、trunk1、v3_cal、v3、v2、原厂 | expeed7-models（trunk1 与 E7.5-preview 同文件） |
| 飞鸟主路雷达 | `PCNNP74R.BIN` | radar1 | expeed7-models |
| 车辆 750 | `PCNNP750.BIN` | cal、opt、原厂 | expeed7-models |
| 飞机 754 | `PCNNP754.BIN` | opt（「飞机 Airplane」）、原厂 | expeed7-models |
| 自动模式动物 | `QDATA_ANI.BIN` | v2、cal、v1、原厂 | expeed7-models |
| 自动模式车辆 | `QDATA_VEH.BIN` | v2、cal、v1、原厂 | expeed7-models |
| 飞鸟高清 | `BIRD_C2.BIN` | v5、v6、v4l_576 | expeed7-models |
| 自动主体高清 | `M1U480.BIN` 或 `M1U384.BIN` | m1u480_v3、m1u384、v4l_auto_576 | expeed7-models |
| 人物高清 | `FACE_C2.BIN` | v2 | expeed7-models |
| 鸟眼精修 | `BIRDNP.BIN` | v2 | expeed7-models |
| VIP 人脸识别 | `FACENP.BIN` | v4、v3_pcs16 | expeed7-models |
| 人脸 CPU 兜底 | `FACEMDL_A1A.BIN` | v2 | expeed7-models |
| 人脸关键点 | `LAND5MDL.BIN` | v2 | expeed7-models |
| 人体续追 | `BODYNP.BIN` | compact89k | expeed7-models |

| 功能 | 截图 | 项目来源 |
|---|---|---|
| 自动模式动物模型优化（默认 QDATA_ANI_V2）：优化 Auto 模式动物与鸟类检测，默认 V2 降低天空小飞机误判为鸟。可选原厂、V1、CAL、V2。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 自动模式车辆模型优化（默认 QDATA_VEH_V2）：优化 Auto 模式车辆与飞机检测，默认 V2 减少飞机误判为汽车。可选原厂、V1、CAL、V2。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 人物识别模型优化（PCNNP700）：优化 EXPEED 7 人物主体检测模型，针对人物身体、头部和面部识别。 | ![人物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/2b7dc266132937907f5a06af336dff962288f45e/benchmarks/visuals/cmp_03_people_700.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 动物识别模型优化（PCNNP740）：优化动物主体检测模型，覆盖动物身体、头部和眼部识别。 | ![动物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/2b7dc266132937907f5a06af336dff962288f45e/benchmarks/visuals/cmp_04_animal_740.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 鸟类识别模型优化（默认 PCNNP744_V4）：默认 V4 姿态均衡档，上游选型指引的默认全能档。可选 V5_1（硬负样本强化，上游新增未实机验证）、V5_384（高清蒸馏，同上）、TRUNK1（上游的原始高召回雷达骨干，与贴吧 E7.5-preview 发布的同名文件相同）、V3_CAL、V3、V2 或原厂。全部版本投放时改名为 `PCNNP744.BIN`。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e)、E7.5-preview |
| 飞鸟主路雷达（PCNNP744_RADAR1）：TRUNK1 的 BA2 安全校准版，小鸟召回高、枯枝单眼误报为零。文件放在卡上后，相机内「飞鸟主路模型」菜单可以在「稳健单路」与「高召回雷达」之间切换。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 车辆识别模型优化（默认 PCNNP750_CAL）：默认采用经过阈值校准的车辆检测权重，可选未校准的原版或原厂。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 飞机识别模型优化（PCNNP754）：优化飞机主体检测模型，覆盖机身、机头及驾驶舱等目标区域。 | ![飞机检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/2b7dc266132937907f5a06af336dff962288f45e/benchmarks/visuals/cmp_02_airplane_754.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| 副路高清与鸟眼精修（BIRD_C2、M1U480/M1U384、FACE_C2、BIRDNP）：Core 2 副路的高清放大与复核模型，加 Wave 2 鸟眼亚像素精修与防树枝过滤。功能启停在「对焦策略 → 副路高清加速」和「Wave2 眼部/防树枝」。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |
| VIP 人脸优先模型（FACENP、FACEMDL_A1A、LAND5MDL、BODYNP）：指定人脸识别（96×96 128-D）、CPU 兜底与双模型交叉复核、5 点关键点对齐、人体躯干 Re-ID 续追。功能启停在「人脸优先与注册 → 优先模式」。 | 无截图 | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/2b7dc266132937907f5a06af336dff962288f45e) |

模型生效的条件（按 z8-extended 的源码 `modules/ai-af/z8_allinone_probe.c` 和 `z8_route_b_loader.c`）：

- 替换权重类的五类主体识别模型（PCNNP）在下面四个条件里任一成立时从卡上加载：「策略开关」打开，「飞鸟主路模型」选「高召回雷达」，卡上有 `SNAP*.REQ`，卡上有 `PCNNP_FORCE.REQ`。
- 两类对象分类模型（QData）在「策略开关」打开（读的是卡上保存的 `AFOPT0/1.CFG`，所以打开后要重启一次相机）或卡上有 `ROUTEB_FORCE.REQ` 时加载。
- 增强类模型不经过「策略开关」：文件在卡上时固件按各自功能的菜单开关加载（副路高清加速、飞鸟主路模型、Wave2、人脸优先与注册）。
- 「策略开关」默认关闭。打开它不只换权重，还会打开 z8-extended 的整套对焦策略，详见 [普通用户使用说明](release-user-guide.md) 第四节。
- 两条通路都先在缓冲区里校验文件，校验不过就不碰正在使用的权重。

注：表格中的对比图是上游项目文档的测试素材，不是图形界面说明卡片的内容，也不是 ModFusion 独立测试报告。上游离线测量里的检出与误报取舍见上游仓库文档，这些数字不是本版的真机测量结果。增强类模型的实际识别效果同样没有本项目的真机验证结论。

### 4. ModFusion 自有适配与工具

以下内容是 Z8 ModFusion 在整合过程中自行实现的功能行为适配或配套工具，不属于上述上游项目原生功能。此部分仅列出实际影响用户使用或生成流程的内容，不列出内部补丁合并、Hook、地址、字符串 ID 等纯工程实现细节。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| N-RAW 画质行为恢复：恢复整合后 N-RAW 画质选择的快照归一化行为，使 Fine 对应 High、Basic 对应 Normal，避免与原有拍摄设置的画质记录行为不一致。 | 无截图 | Z8 ModFusion 自有实现 |
| Live Photo 与自定义快门音协调：Live Photo 录制期间由 z8-extended 接管快门声音请求，自定义 WAV 在 Live Photo 录制期间不播放。Live Photo 关闭时，自定义 WAV 快门音恢复正常。 | 无截图 | Z8 ModFusion 自有实现 |
| 单点主体侦测默认全开：上游单点主体侦测在设置块初始全零（例如首次刷机）时默认关闭全部对焦模式的主体识别。本项目在不修改上游子模块的前提下通过合成期初始化逻辑改为首次刷机默认开启照片全部 10 项与视频全部 7 项（历史版本上真机验证过），旧版已有非 0 勾选配置升级后原样保留，用户手动关闭后掉电重启仍保持关闭。如果重设清零该设置块，也会按同样逻辑重新全开，但「重设全部设置」是否清零该块尚未实测。 | 无截图 | Z8 ModFusion 自有实现 |
| GUI 一键固件生成与写卡工具（Tauri v2）：提供 Windows 10/11 桌面界面（Rust 后端 + 系统 WebView2），支持「完整刷写」与「仅更新模型」两种模式。放入官方 Z8 C 3.11 固件后，程序在后台流式校验、纯 Rust 合成升级包并同步默认配方模型至存储卡 `FWEXT` 目录，自动将旧版 `FENESTRA` 无损重命名为 `FWEXT`（并存时警告），逐文件读回 SHA-256 校验通过后再删除用户确认的旧 `.bin` 文件，并在成功页提示将存储卡插入相机执行固件升级。内置快门声工作台（精简 FFmpeg 解码、Canvas 波形裁剪与 Web Audio 试听）以及按需懒加载的离线配套工具。 | 无截图 | [Z8 ModFusion：GUI 实现](https://github.com/GoldJohnKing/z8-modfusion/tree/main/z8-modfusion-gui) · [用户使用说明](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/release-user-guide.md) |
| 配套工具与使用手册：图形界面左侧导航提供独立的「快门声工作台」、「滤镜槽管理」（Nikon Slot Manager，自动同步所选存储卡 `FWEXT` 目录）、「LUT 转 NP3」和「手册与资源」页面。「手册与资源」内嵌 z8-extended 两份 PDF 手册（入门指南与使用说明）和视频后期 F LUT 压缩包，并提供使用系统默认浏览器打开在线工具色彩图鉴（Chroma Atlas）的入口。 | 无截图 | [用户使用说明](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/release-user-guide.md) |
