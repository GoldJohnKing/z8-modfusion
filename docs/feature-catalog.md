## 功能列表

本项目以 Nikon Z8 官方固件 C 3.11 为基准，整合多个已公开的第三方功能扩展。以下功能列表以本项目实际锁定的上游版本和提交为准，而非各上游仓库当前最新版本。

### 1. FENESTRA 扩展

上游：[YCX81/fenestra-z8](https://github.com/YCX81/fenestra-z8)，整合版本 `V71.7-r17`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| **FENESTRA 扩展菜单与插件管理器**：在相机中提供 FENESTRA 扩展入口和插件管理界面，集成胶片模拟、实况照片、3D LUT 调色、C64 滤镜槽和竖屏录像五个功能模块。 | ![FENESTRA 主菜单](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-fenestra-home-zh.png) ![插件管理器](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-plugin-manager-5wlm-zh.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **Nikon Zf 胶片颗粒模拟**：引入 Zf 风格的银盐颗粒效果，提供 6 档颗粒强度、3 档颗粒尺寸，以及柔和（Zf）和清晰两种颗粒质感选择。颗粒参数可以关联不同的 Picture Control 配方。需要用户自行准备 `ZF_GRAIN.BIN` 颗粒数据文件，本项目不提供该文件。 | ![胶片模拟设置](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-filmsim-root-zh.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **高光柔焦 HDF（Highlight Diffusion Filter）**：提供理光光学风格的高光扩散效果，可选择关闭、弱（1/8）、中（1/4）、强（1/2）四档，并可与胶片颗粒效果组合使用。 | ![HDF 强度选项](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v71-filmsim-hdf-picker-zh.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **连续实况照片（Live Photo）**：拍摄照片时同步记录配对的短视频，采用约 3 秒的 1280×852 HEVC 视频；支持连续拍摄及最多 4 路重叠实况照片记录。照片与短片可以关联回放。 | ![Live Photo 设置](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-livephoto-root-zh.png) ![Live Photo 回放](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/playback-live-photo.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **Live Photo 状态显示与快捷回放**：在取景及照片回放界面显示 Live 状态标识，并可通过 REC 按键作为 Live Photo 的快捷回放入口。 | ![Live 状态显示](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/liveview-lcd-live.png) ![Live Photo 视频回放](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/playback-mov-player.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **实时 3D LUT 调色**：从存储卡加载标准 `.cube` LUT 文件，支持按分类浏览、分页选择和载入状态显示；通过照片拍摄菜单第 47 项（选择 LUT）调用，并提供 EVF / LCD 实时取景预览。还可分别控制静态 JPEG 和 Live Photo 的 LUT 应用。14-bit NEF RAW 不应用该 LUT。 | ![LUT 菜单入口](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-lut-photo-menu-zh.png) ![LUT 分类浏览](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-lut-categories-zh.png) ![LUT 实时预览](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v717-lut-liveview-active.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **C64 Picture Control 滤镜槽**：扩展 Picture Control 配置槽位管理，支持 C32 / C64 槽位容量选择、双卡存储卡选择，并提供 `[FC]C-10` 至 `[FC]C-64` 原生图标和 Fn 拨盘、i 菜单快速调用方式。 | ![C64 滤镜槽](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v71-slotcard-zh.png) ![Fn 拨盘](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v715-c64-fn-strip-zh.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |
| **竖屏录像（Portrait Video）**：提供竖屏视频录制的运行期开关，并在视频文件及回放元数据中保留正确的竖屏方向信息，使竖屏视频能够按正确方向识别和播放。 | ![竖屏录像插件](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/v71-portrait-wlm-zh.png) ![竖屏录像画面](https://raw.githubusercontent.com/YCX81/fenestra-z8/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4/docs/images/portrait-video-rec.png) | [fenestra-z8](https://github.com/YCX81/fenestra-z8/tree/fe56c7e55abd7ed984de2c0b06b97d91ec2465e4) |

### 2. NikonFirmwarePatch 功能扩展

上游：[XinmiaoZhao/NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch)，整合版本 `v0.5.1`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| **N-RAW 12-bit 3:2 / Open Gate**：新增独立的 N-RAW 12-bit 3:2（NEV）视频文件类型，支持 8.3K（8256×5504）30p / 25p / 24p，以及 4.1K（4128×2752）120p / 100p / 60p / 50p / 30p / 25p / 24p。取景、对焦区域和回放均按照 3:2 画幅显示。 | ![N-RAW 3:2 文件类型](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/video-file-type-nraw32.png) ![Open Gate 帧率选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/opengate-frame-rates.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **N-RAW 四档画质选择**：提供 High、Fine、Normal、Basic 四种 N-RAW 画质选项，供用户根据画面细节、文件体积和录制需求选择。 | ![N-RAW 四档画质](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/nraw-quality-tiers.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **变形宽银幕反挤压显示（Anamorphic Desqueeze）**：支持关闭、1.25×、1.30×、1.33×、1.50×、1.60×、1.80×、2.00× 等倍率，按照镜头的压缩倍率校正取景、对焦辅助显示和影片回放画面。录像文件保留原始像素比例，后期仍需按对应倍率处理。 | ![反挤压倍率](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/desqueeze-options.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **ProRes 画质选择**：提供 ProRes HQ、422（Standard）、LT、Proxy 四档画质，并为 HQ 档提供原生星标显示。各视频拍摄菜单库可以分别保存画质选择。 | ![ProRes 画质选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/prores-quality-options.png) ![ProRes HQ 标识](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/prores-quality-value.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **H.265 视频码率选择**：提供原厂标称码率的 100%、60%、45%、30%、20% 五档目标码率，方便根据视频细节、运动量和存储需求选择录制质量。 | ![H.265 码率选项](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/h265-bitrate.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **Log 色彩模式扩展**：提供 N-Log / BT.2020、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB 三种 Log 曲线与色域组合，并包含对应的菜单标签、图标和机内显示辅助（View Assist）。显示辅助仅用于监看，不会烘焙进录像文件。 | ![Log 设置](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/log-settings.png) ![Log 色彩空间](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/log-colour-spaces-zh.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **SDR HEIF 照片格式**：允许在 SDR 色调模式下选择 HEIF 格式，拍摄 10-bit HEIF（`.HIF`）照片，无需切换到 HLG。支持 sRGB 和 Adobe RGB 色彩空间。 | ![SDR HEIF 格式](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/sdr-heif-format.png) ![SDR HEIF 色调模式](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/tone-mode-heif.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **新增照片画幅比例**：增加 4:3、2.39:1 和 65:24（XPan）三种图像区域，可通过照片拍摄菜单、i 菜单或指定 Fn 按键选择。JPEG、HEIF 和 NEF 均按照所选画幅实际裁切输出。 | ![照片裁切比例](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/image-area-crops.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **机内 Pixel Shift 像素位移合成**：在相机内浏览两张存储卡中的像素位移拍摄组，选择一组或多组进行合成，生成 NEFX 文件。支持完整的 4 / 8 / 16 / 32 张 FX、L、14-bit 无损压缩 NEF 组。 | ![像素位移组选择](https://raw.githubusercontent.com/XinmiaoZhao/NikonFirmwarePatch/25fefa1e17f321ee285bea77b3c54427f9912e4b/docs/images/pixelshift-groups.png) | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |
| **C15 / C30 RAW 预拍（RAW Pre-Capture）**：支持在 C15 / C30 高速连拍模式下缓存快门释放前的历史画面，并与正式拍摄帧一起输出 RAW、RAW+JPEG 或 JPEG。支持 FX / DX 画幅以及 HE / HE★ RAW 画质选择。 | — | [NikonFirmwarePatch](https://github.com/XinmiaoZhao/NikonFirmwarePatch/tree/25fefa1e17f321ee285bea77b3c54427f9912e4b) |

### 3. 其他上游功能扩展

#### 3.1 单点主体侦测

上游：[South-Bridge/z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection)，整合版本 `v36-lite`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| **单点 AF 主体侦测**：使 Nikon Z8 在照片拍摄单点 AF 模式下也能使用现有的拍摄对象侦测引擎，在单点 AF 区域内识别拍摄对象。 | — | [z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection/tree/f1f6ac97fc7eff3b04bfbce72c23597a351f88f0) |
| **单点 AF 双框显示**：同时显示单点 AF 对焦框和主体识别框，两个框可以共存。 | — | [z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection/tree/f1f6ac97fc7eff3b04bfbce72c23597a351f88f0) |
| **主体侦测选项与状态持久化**：增加活动拍摄对象侦测选项菜单，切换选项后立即刷新显示，并在关机、重新开机及待机恢复后保留设置。 | — | [z8-single-point-subject-detection](https://github.com/South-Bridge/z8-single-point-subject-detection/tree/f1f6ac97fc7eff3b04bfbce72c23597a351f88f0) |

#### 3.2 存储卡自定义 WAV 快门音

上游：[PIPA12344/z8-card-wav](https://github.com/PIPA12344/z8-card-wav)，整合版本 `v0.1.1`。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| **自定义 WAV 快门音**：允许从存储卡加载用户自己的 WAV 文件作为快门声音。用户可以在 `CUSTOM_SOUND` 文件夹中存放多个声音文件，在相机的「设定菜单 → 照相机声音 → 快门音类型」中选择 `Load WAV from card`，然后选取需要的声音。 | — | [z8-card-wav](https://github.com/PIPA12344/z8-card-wav/tree/2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6) |
| **自定义快门音管理**：支持最多 20 个不同内容的 WAV 文件，选中后显示 `CUS`，并保存所选项目；原厂 A–E 快门音仍然可以正常选择和使用。 | — | [z8-card-wav](https://github.com/PIPA12344/z8-card-wav/tree/2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6) |

WAV 格式要求：48 kHz、双声道、16-bit PCM，时长不超过 1.5 秒。

#### 3.3 EXPEED 7 主体识别模型优化

上游：[YCX81/expeed7-models](https://github.com/YCX81/expeed7-models)，整合五个主体检测器的优化权重。具体模型文件以本项目 `docs/analysis/pcnnp-r17.md` 为准。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| **人物识别模型优化（PCNNP700）**：优化 EXPEED 7 人物主体检测模型，针对人物身体、头部和面部识别。 | ![人物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/a42d18480b2ddc098610d267b046e715d3601661/benchmarks/visuals/cmp_03_people_700.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/a42d18480b2ddc098610d267b046e715d3601661) |
| **动物识别模型优化（PCNNP740）**：优化动物主体检测模型，覆盖动物身体、头部和眼部识别。 | ![动物检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/a42d18480b2ddc098610d267b046e715d3601661/benchmarks/visuals/cmp_04_animal_740.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/a42d18480b2ddc098610d267b046e715d3601661) |
| **鸟类识别模型优化（PCNNP744_V3_CAL）**：采用经过阈值校准的鸟类检测权重，优化鸟类身体、头部及眼部识别，在鸟类检出与无鸟画面误报控制之间进行平衡。 | — | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/a42d18480b2ddc098610d267b046e715d3601661) |
| **车辆识别模型优化（PCNNP750_CAL）**：采用经过阈值校准的车辆检测权重，优化车辆及相关目标识别。 | — | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/a42d18480b2ddc098610d267b046e715d3601661) |
| **飞机识别模型优化（PCNNP754）**：优化飞机主体检测模型，覆盖机身、机头及驾驶舱等目标区域。 | ![飞机检测对比](https://raw.githubusercontent.com/YCX81/expeed7-models/a42d18480b2ddc098610d267b046e715d3601661/benchmarks/visuals/cmp_02_airplane_754.png) | [expeed7-models](https://github.com/YCX81/expeed7-models/tree/a42d18480b2ddc098610d267b046e715d3601661) |

注：以上模型对比图来自上游项目的测试素材，并非 ModFusion 独立测试报告。特别是鸟类和车辆模型采用了本项目实际使用的 CAL 权重，不应直接将上游其他模型配置的对比数据当成本项目的测试结论。

### 4. ModFusion 自有适配与工具

以下内容是 Z8 ModFusion 在整合过程中自行实现的功能行为适配或配套工具，不属于上述上游项目原生功能。此部分仅列出实际影响用户使用或生成流程的内容，不列出内部补丁合并、Hook、地址、字符串 ID 等纯工程实现细节。

| 功能 | 截图 | 项目来源 |
|---|---|---|
| **N-RAW 画质行为恢复**：恢复整合后 N-RAW 画质选择的快照归一化行为，使 Fine 对应 High、Basic 对应 Normal，避免与原有拍摄设置的画质记录行为不一致。 | — | [Z8 ModFusion：menus-r17.md](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/analysis/menus-r17.md) |
| **Live Photo 与自定义快门音协调**：Live Photo 录制期间由 FENESTRA 接管快门声音请求，自定义 WAV 在 Live Photo 录制期间不播放；Live Photo 关闭时，自定义 WAV 快门音恢复正常。 | — | [Z8 ModFusion：menus-r17.md](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/analysis/menus-r17.md) |
| **GUI 一键固件生成与验证工具**：提供 Windows 图形界面，用户选择自备的官方 Z8 C 3.11 固件后，即可执行输入校验、预编译补丁应用、升级包生成和最终结果验证，并自动生成 FENESTRA 所需的存储卡文件。普通用户无需克隆源码仓库，也无需安装 Python、LLVM 或 QEMU。 | — | [Z8 ModFusion：GUI 实现](https://github.com/GoldJohnKing/z8-modfusion/tree/main/src/z8aio_gui) · [用户使用说明](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/release-user-guide.md) |
