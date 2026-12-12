# Z8 ModFusion 图形界面帮助窗口改版设计

日期：2026-12-12
状态：已批准（2026-12-12 用户批准，并明确要求从帮助窗口中移除「权重派生自厂方固件数据，检测效果尚未在真机上验证」表述）
基线与实施顺序：基于当前仓库 `HEAD`（`18d721a`）优先实施。同日的全面评审修复批次（`docs/superpowers/specs/2026-12-12-review-fixes-design.md`）排在本次改动之后实施，届时移除该文档中暂不改动帮助页与保留 8 份许可的临时限制。
关联文档：`docs/feature-catalog.md`、`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`、`docs/review/2026-12-12-comprehensive-review.md`、`docs/superpowers/specs/2026-12-12-review-fixes-design.md`

## 1. 意图与背景

目前 `src/z8aio_gui/app.py` 里的 `HelpWindow` 用单个 `QTextBrowser` 展示全部帮助信息。它把 3 步使用说明、5 行上游组件表、混在一起的合规声明以及 8 份超过 2600 行的许可原文全堆在同一页里。

这种单页平铺结构带来三个问题。第一，用户打开帮助后会被极长的许可原文淹没，很难检索功能说明、操作步骤或某一份许可。第二，简陋的 HTML 表格和 `<pre>` 文本块与主窗口的 Windows 11 卡片风格脱节。第三，现有内容缺少来自 `docs/feature-catalog.md` 的完整功能列表与相机刷机步骤，也遗漏了 `NikonFirmwarePatch` 署名与声明、`expeed7-models` 的 YCX81 与 RdWing 署名、Primer Octicons 的 MIT 许可和 `fenestra-z8` 的商业摄影豁免文件。

本次改版将帮助窗口重构为美观、简洁、分类清晰且支持检索的导航式界面，同时保证单文件 exe 的开源许可随包附带义务完整履行。

## 2. 目标、非目标与反目标

### 目标

1. 采用左侧导航栏加右侧卡片页的四页结构，把「功能列表」「使用步骤」「刷机步骤」「组件与许可」分开呈现，风格与主窗口保持一致并跟随系统浅色与深色主题。
2. 参考 `docs/feature-catalog.md` 在「功能列表」页展示 6 个分类共 30 项面向相机用户的功能，并提供分类筛选按钮和实时关键词搜索框，便于用户快速检索。
3. 精简「使用步骤」与「刷机步骤」文案，剔除用户无需关注的命令行说明与底层技术细节，使每页短小直观、一遍读懂。
4. 在「组件与许可」页实现 8 个组件与许可证的一一对应，不再把许可全文平铺在帮助页上。
5. 将全部 11 份必需的许可与声明原文内嵌进 exe，点击组件对应的许可按钮时弹出独立查看窗口，支持多文件切换、关键词搜索与复制全文。
6. 将内嵌许可元数据集中到 `src/z8aio_gui/__init__.py`，由 `src/z8aio_gui/resources.py` 与 `scripts/build_gui_data.py` 共用，消除重复硬编码，并补齐 `docs/review/2026-12-12-comprehensive-review.md` 问题 2 中的模型署名、第三方固件风险提示与 Primer Octicons MIT 许可（派生自厂方固件数据与未上机验证表述按用户决定不放入帮助窗口）。

### 非目标

1. 不改动主窗口的两步向导流程、按钮布局、生成逻辑、完成弹窗文案或命令行发布工具。
2. 不改动任何固件冻结产物、补丁格式、`release-manifest.json` 内容或 GUI 程序版本号。
3. 不在帮助窗口中联网加载或内嵌 `docs/feature-catalog.md` 里的二十余张远程 PNG 截图（exe 保持纯离线且禁用 Qt TLS 插件，也不引入额外图片体积）。
4. 不引入 `PySide6-Essentials` 之外的新第三方库或新的 Qt 插件。
5. 不在本任务中实施 `docs/superpowers/specs/2026-12-12-review-fixes-design.md` 中的非帮助页修复项（如流式补丁、内存优化、打包模块裁剪等，排在后续批次实施）。

### 反目标

1. 在帮助主页面中再次平铺展示大段许可全文。
2. 从单文件 exe 中删去 LGPLv3、GPLv3、AGPL-3.0、MIT、`NikonFirmwarePatch` 或 `fenestra-z8` 许可与声明副本（会导致独立 exe 分发缺少随包附带的许可文本）。
3. 在帮助页「使用步骤」或「刷机步骤」中重新带入已明确排除的冗余或底层技术内容（启动程序与 SmartScreen 步骤、免安装 Python、命令行卡文件压缩包、变长容器与 48,568 字节、基线、无需改名、`verification.json`、打开仓门、回退路径未实测、已知限制、联系售后并如实说明）。
4. 在「功能列表」或界面文案中带入远程断图占位、内部仓库路径（如 `menus-r17.md`、`docs/analysis/pcnnp-r17.md`）、工程工具名（如 Python、LLVM、QEMU）或向已在软件内的用户推销「GUI 一键工具」的冗余条目。
5. 在许可弹窗或界面文案中暴露内部暂存文件名或图标内部编号（如 `fenestra-LICENSE-Z8.md`、`mark-github-16`）。
6. 遗漏 `expeed7-models` 的 YCX81 与 RdWing 署名，或在帮助窗口中重新加入用户明确要求移除的「权重派生自厂方固件数据，检测效果尚未在真机上验证」表述。

## 3. 约束

1. 技术栈限定为已锁定的 `PySide6-Essentials` 6.12.1（Qt Widgets 与 QSS 样式表），不增加额外依赖或 Nuitka 插件，程序保持零联网请求。
2. 主题切换必须支持运行中实时响应系统浅色与深色变化，帮助窗口与已打开的许可弹窗都必须同步更新配色。
3. 单实例与生命周期要求不变：`App.show_help()` 重复调用时返回并前置已有 `HelpWindow`，关闭 `App` 时一并关闭 `HelpWindow` 与其子弹窗，窗口关闭后正确释放对象。
4. 动态文件名必须来自 `resources.manifest`（`stock.filename` 与 `output.filename`），不在帮助页中写死 `Z_8_0311.bin` 或 `Z_8_AIO_0406p1.bin`。
5. 窗口不显示固件版本号（目录示意中的输出包文件名除外），与 `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md` 一致。
6. 本任务直接基于当前 `HEAD`（`18d721a`）实施，并在本次改动中直接将 `LICENSE_SOURCES` 与 `LICENSE_NAMES`（11 项）迁入 `src/z8aio_gui/__init__.py` 作为共享常量，供 `src/z8aio_gui/resources.py` 与 `scripts/build_gui_data.py` 复用。

## 4. 方案对比

我们在浏览器交互草图中对比了三套方案，最终由用户选定方案 A：

1. 方案 A（已选定）：左侧 4 项导航栏（功能列表、使用步骤、刷机步骤、组件与许可）加右侧卡片内容页，点击组件对应的许可按钮后弹出独立的轻量许可查看窗。优点是每页信息聚焦、贴近 Windows 11 原生设置页与主窗口卡片风格，关闭许可弹窗后停留在组件表原位置。代价是窗口默认宽度稍宽（约 860 像素）且查看许可时多一层轻量弹窗。
2. 方案 B（未采用）：顶部 3 个胶囊标签页（功能列表、使用与刷机、组件与许可）加页内下钻返回式许可阅读器。优点是单栏紧凑、没有二次弹窗。缺点是使用与刷机合并在一页后滚动较长，顶部标签扩展性也弱于侧边栏。
3. 方案 C（未采用）：左侧分组导航加同窗多文件许可浏览页。优点是没有额外弹窗且支持直接浏览全部许可。缺点是左侧栏常驻许可正文入口，对只想看使用步骤的普通用户略显繁杂。

## 5. 详细设计

### 5.1 窗口结构与导航（用户已确认方案 A，具体尺寸与控件选型为设计判断）

- 模块拆分（设计判断）：新建 `src/z8aio_gui/help_window.py`，承载 `HelpWindow` 与 `LicenseDialog`，以及页面数据结构与文案定义。`src/z8aio_gui/app.py` 改为从 `.help_window` 导入 `HelpWindow`，移除旧的 `help_html()`、`UPSTREAM_ROWS`、`QT_NOTICE`、`QT_SOURCE_URL`、`PYSIDE_SOURCE_URL`。
- 控件选型（设计判断）：`HelpWindow` 四页内容使用原生 Qt Widgets（`QStackedWidget`、`QScrollArea`、`QFrame` 卡片、`QLabel`、`QPushButton`、`QLineEdit`），复用主窗口同一套圆角、边框与字体体系，替代旧的单页 HTML 渲染。`LicenseDialog` 正文区域使用只读 `QPlainTextEdit`，等宽字体显示并支持选词复制与内置关键词查找。
- 窗口尺寸（设计判断）：`HelpWindow` 默认尺寸 860 × 620，可自由缩放，最小尺寸 740 × 520，标题为 `f"{APP_NAME} 帮助"`。
- 左侧导航栏：固定宽度 200 像素，采用与主内容区区分的浅底色表面（浅色 `#ebebeb`，深色 `#252525`）加右侧 1 像素边框。
  - 顶部品牌区：显示 `APP_NAME`（`Z8 ModFusion`）与 `APP_VERSION`（`v0.0.1`），下方一条 1 像素水平分隔线。
  - 中部导航组：4 个互斥可选中按钮（`QButtonGroup`），标签统一为「功能列表」「使用步骤」「刷机步骤」「组件与许可」。选中项显示卡片底色与左侧 3 像素强调色指示条。
  - 底部固定区：上方一条分隔线，显示「项目主页」标签与可点击的「GitHub 仓库 ↗」链接，点击通过 `QDesktopServices.openUrl(QUrl(REPO_URL))` 在浏览器打开仓库主页。
- 右侧内容区：`QStackedWidget` 内含 4 个页面，每页外包无边框 `QScrollArea`（`widgetResizable=True`，内边距左右 26 像素、上下 22 像素）。切换导航页时，目标页垂直滚动条自动回到顶部。

### 5.2 四页具体内容

所有动态文件名按以下来源取值：`stock_name = resources.manifest.stock.filename`，`output_name = resources.manifest.output.filename`。

#### 第一页：功能列表（内容来自 `docs/feature-catalog.md`，分类筛选与搜索栏为设计判断）

- 标题：功能列表
- 副标题：基于 Nikon Z8 官方固件 C 3.11，整合以下六类共 30 项功能。
- 顶部检索条（设计判断，解决 30 项功能快速检索问题）：
  - 关键词搜索框（`QLineEdit`，占位文本「搜索功能关键词，例如 LUT、Open Gate、快门音…」），输入时按功能标题、说明与分组名做大小写不敏感的实时过滤，无匹配时显示温和空态提示「没有找到匹配的功能」。
  - 分类筛选胶囊按钮组（互斥单选，默认选中「全部」）：「全部」「FENESTRA」「NikonFirmwarePatch」「单点主体侦测」「自定义快门音」「主体识别模型」「兼容适配」。切换分类或输入关键词同时生效，且滚动条回到顶部。
- 纯文本卡片呈现（设计判断）：不加载 `docs/feature-catalog.md` 中的远程 PNG 截图。每个分组顶部显示分组标题、整合版本与可点击的外部来源链接（`查看来源 ↗`），下接该组功能卡片，必要时在分组末尾附一行简明补充提示。
- 6 个分组共 30 项功能明细（忠实取自 `docs/feature-catalog.md`，仅去除内部仓库文档路径与面向开发者的工具描述，并略去对已在软件内用户冗余的「GUI 一键工具」条目）：

1. 分组「FENESTRA 扩展」（来源 `fenestra-z8 V71.7-r17`，链接 `https://github.com/YCX81/fenestra-z8`），共 8 项：
   - FENESTRA 扩展菜单与插件管理器：在相机中提供 FENESTRA 扩展入口和插件管理界面，集成胶片模拟、实况照片、3D LUT 调色、C64 滤镜槽和竖屏录像五个功能模块。
   - Nikon Zf 胶片颗粒模拟：引入 Zf 风格的银盐颗粒效果，提供 6 档颗粒强度、3 档颗粒尺寸，以及柔和（Zf）和清晰两种颗粒质感选择。颗粒参数可以关联不同的 Picture Control 配方。需要用户自行准备 `ZF_GRAIN.BIN` 颗粒数据文件，本项目不提供该文件。
   - 高光柔焦 HDF（Highlight Diffusion Filter）：提供理光光学风格的高光扩散效果，可选择关闭、弱（1/8）、中（1/4）、强（1/2）四档，并可与胶片颗粒效果组合使用。
   - 连续实况照片（Live Photo）：拍摄照片时同步记录配对的短视频，采用约 3 秒的 1280×852 HEVC 视频，支持连续拍摄及最多 4 路重叠实况照片记录。照片与短片可以关联回放。
   - Live Photo 状态显示与快捷回放：在取景及照片回放界面显示 Live 状态标识，并可通过 REC 按键作为 Live Photo 的快捷回放入口。
   - 实时 3D LUT 调色：从存储卡加载标准 `.cube` LUT 文件，支持按分类浏览、分页选择和载入状态显示，通过照片拍摄菜单第 47 项（选择 LUT）调用，并提供 EVF / LCD 实时取景预览。还可分别控制静态 JPEG 和 Live Photo 的 LUT 应用。14-bit NEF RAW 不应用该 LUT。
   - C64 Picture Control 滤镜槽：扩展 Picture Control 配置槽位管理，支持 C32 / C64 槽位容量选择、双卡存储卡选择，并提供 `[FC]C-10` 至 `[FC]C-64` 原生图标和 Fn 拨盘、i 菜单快速调用方式。
   - 竖屏录像（Portrait Video）：提供竖屏视频录制的运行期开关，并在视频文件及回放元数据中保留正确的竖屏方向信息，使竖屏视频能够按正确方向识别和播放。

2. 分组「NikonFirmwarePatch 扩展」（来源 `NikonFirmwarePatch v0.5.1`，链接 `https://github.com/XinmiaoZhao/NikonFirmwarePatch`），共 10 项：
   - N-RAW 12-bit 3:2 / Open Gate：新增独立的 N-RAW 12-bit 3:2（NEV）视频文件类型，支持 8.3K（8256×5504）30p / 25p / 24p，以及 4.1K（4128×2752）120p / 100p / 60p / 50p / 30p / 25p / 24p。取景、对焦区域和回放均按照 3:2 画幅显示。
   - N-RAW 四档画质选择：提供 High、Fine、Normal、Basic 四种 N-RAW 画质选项，供用户根据画面细节、文件体积和录制需求选择。
   - 变形宽银幕反挤压显示（Anamorphic Desqueeze）：支持关闭、1.25×、1.30×、1.33×、1.50×、1.60×、1.80×、2.00× 等倍率，按照镜头的压缩倍率校正取景、对焦辅助显示和影片回放画面。录像文件保留原始像素比例，后期仍需按对应倍率处理。
   - ProRes 画质选择：提供 ProRes HQ、422（Standard）、LT、Proxy 四档画质，并为 HQ 档提供原生星标显示。各视频拍摄菜单库可以分别保存画质选择。
   - H.265 视频码率选择：提供原厂标称码率的 100%、60%、45%、30%、20% 五档目标码率，方便根据视频细节、运动量和存储需求选择录制质量。
   - Log 色彩模式扩展：提供 N-Log / BT.2020、S-Log3 / S-Gamut3.Cine、Log3G10 / REDWideGamutRGB 三种 Log 曲线与色域组合，并包含对应的菜单标签、图标和机内显示辅助（View Assist）。显示辅助仅用于监看，不会烘焙进录像文件。
   - SDR HEIF 照片格式：允许在 SDR 色调模式下选择 HEIF 格式，拍摄 10-bit HEIF（`.HIF`）照片，无需切换到 HLG。支持 sRGB 和 Adobe RGB 色彩空间。
   - 新增照片画幅比例：增加 4:3、2.39:1 和 65:24（XPan）三种图像区域，可通过照片拍摄菜单、i 菜单或指定 Fn 按键选择。JPEG、HEIF 和 NEF 均按照所选画幅实际裁切输出。
   - 机内 Pixel Shift 像素位移合成：在相机内浏览两张存储卡中的像素位移拍摄组，选择一组或多组进行合成，生成 NEFX 文件。支持完整的 4 / 8 / 16 / 32 张 FX、L、14-bit 无损压缩 NEF 组。
   - C15 / C30 RAW 预拍（RAW Pre-Capture）：支持在 C15 / C30 高速连拍模式下缓存快门释放前的历史画面，并与正式拍摄帧一起输出 RAW、RAW+JPEG 或 JPEG。支持 FX / DX 画幅以及 HE / HE★ RAW 画质选择。

3. 分组「单点主体侦测」（来源 `z8-single-point-subject-detection v36-lite`，链接 `https://github.com/South-Bridge/z8-single-point-subject-detection`），共 3 项：
   - 单点 AF 主体侦测：使 Nikon Z8 在照片拍摄单点 AF 模式下也能使用现有的拍摄对象侦测引擎，在单点 AF 区域内识别拍摄对象。
   - 单点 AF 双框显示：同时显示单点 AF 对焦框和主体识别框，两个框可以共存。
   - 主体侦测选项与状态持久化：增加活动拍摄对象侦测选项菜单，切换选项后立即刷新显示，并在关机、重新开机及待机恢复后保留设置。

4. 分组「存储卡自定义 WAV 快门音」（来源 `z8-card-wav v0.1.1`，链接 `https://github.com/PIPA12344/z8-card-wav`），共 2 项：
   - 自定义 WAV 快门音：允许从存储卡加载用户自己的 WAV 文件作为快门声音。可在存储卡 `CUSTOM_SOUND` 文件夹中存放多个声音文件，在相机「设定菜单 → 照相机声音 → 快门音类型」中选择 `Load WAV from card` 并选取需要的声音。
   - 自定义快门音管理：支持最多 20 个不同内容的 WAV 文件，选中后显示 `CUS` 并保存所选项目，原厂 A–E 快门音仍然可以正常选择和使用。
   - 分组末尾提示：WAV 格式要求为 48 kHz、双声道、16-bit PCM，时长不超过 1.5 秒。

5. 分组「主体识别模型优化」（来源 `expeed7-models`，YCX81 / RdWing，链接 `https://github.com/YCX81/expeed7-models`），共 5 项：
   - 人物识别模型优化（PCNNP700）：优化人物主体检测模型，针对人物身体、头部和面部识别。
   - 动物识别模型优化（PCNNP740）：优化动物主体检测模型，覆盖动物身体、头部和眼部识别。
   - 鸟类识别模型优化（PCNNP744_V3_CAL）：采用经过阈值校准的鸟类检测权重，优化鸟类身体、头部及眼部识别，在鸟类检出与无鸟画面误报控制之间进行平衡。
   - 车辆识别模型优化（PCNNP750_CAL）：采用经过阈值校准的车辆检测权重，优化车辆及相关目标识别。
   - 飞机识别模型优化（PCNNP754）：优化飞机主体检测模型，覆盖机身、机头及驾驶舱等目标区域。
   - 分组末尾提示：以上五个模型的优化权重由 YCX81 与 RdWing 提供。

6. 分组「ModFusion 兼容适配」（来源「本项目」，链接 `REPO_URL`），共 2 项：
   - N-RAW 画质行为恢复：恢复整合后 N-RAW 画质选择的快照归一化行为，使 Fine 对应 High、Basic 对应 Normal，避免与原有拍摄设置的画质记录行为不一致。
   - Live Photo 与自定义快门音协调：Live Photo 录制期间由 FENESTRA 接管快门声音请求，自定义 WAV 在 Live Photo 录制期间不播放。Live Photo 关闭时，自定义 WAV 快门音恢复正常。

#### 第二页：使用步骤（文案边界已由用户逐项确认）

- 标题：使用步骤
- 副标题：按以下三步生成升级包和存储卡文件。
- 三张带圆形数字序号（1、2、3）的步骤卡片：
  1. 标题「选择官方原厂固件」，正文「点击「选择原厂固件…」，或直接把官方 `{stock_name}` 拖进窗口。程序会自动校验文件，只有官方 C 3.11 原厂包可以通过。」
  2. 标题「生成并校验」，正文「状态行显示「SHA-256 与期望值一致」后，点击「生成并校验」。如果程序旁的 `out` 文件夹已存在，确认删除后再继续。」
  3. 标题「核对并取出文件」，正文「生成完成后，可对照发布页公布的 SHA-256 核对结果，并点击「打开输出文件夹」取出生成的 `.bin` 升级包和 `FENESTRA` 文件夹。」

#### 第三页：刷机步骤（文案边界已由用户逐项确认）

- 标题：刷机步骤
- 副标题：操作相机前请先完整阅读以下步骤。
- 顶部提醒卡片（柔和琥珀色提示底色与边框）：「本固件为第三方修改固件，刷写存在风险，后果由使用者自行承担。刷写前请确保电池满电、备份卡内数据，并保留官方 `{stock_name}` 备用。」
- 四张步骤卡片：
  1. 标题「1. 刷写前准备」，正文「确认相机为 Nikon Z8，确保电池满电。备份存储卡上的重要资料，记下关键自定义设置，并准备一张相机可正常读写的存储卡。」
  2. 标题「2. 拷贝文件到存储卡根目录」，正文「把 `out` 文件夹里的升级包 `.bin` 文件和 `FENESTRA` 文件夹复制到存储卡根目录。卡上只保留这一个 `.bin` 文件，其它 `.bin` 文件（例如 `{stock_name}`）请先移走或删掉。」下方附等宽目录示意框：
     ```text
     <存储卡根目录>/
     ├── {output_name}
     └── FENESTRA/
     ```
  3. 标题「3. 在相机上执行升级」，正文「将存储卡插入相机并开机，进入「设定菜单 → 固件版本 → 升级」，按屏幕提示确认。升级过程中屏幕可能黑屏较久，切勿断电。完成后相机自动重启，可在「固件版本」中确认升级结果。」
  4. 标题「4. 如果出现异常」，正文「升级出错或相机异常时请立即停止操作。可按相同拷卡流程刷回官方 `{stock_name}` 恢复原厂固件，若相机无法正常启动，请联系 Nikon 售后。」

#### 第四页：组件与许可

- 标题：组件与许可
- 副标题：各组件与对应许可证如下，点击右侧按钮可查看内嵌许可原文。
- 八张组件卡片（补入与「功能列表」第二组对应的 `NikonFirmwarePatch`），每张左侧展示组件名称、外部链接与简要说明，右侧展示该组件对应的许可按钮（点击打开 `LicenseDialog` 并直接定位到对应文档）：

| 组件名称 | 外部链接 | 说明 | 内嵌许可按钮（显示名 -> 内嵌文件键） |
|---|---|---|---|
| Z8 ModFusion | `REPO_URL`（仓库 ↗） | 本项目自有代码（兼容适配与本工具） | `AGPL-3.0` -> `LICENSE` |
| fenestra-z8 | `https://github.com/YCX81/fenestra-z8`（仓库 ↗） | FENESTRA 扩展与存储卡文件（权利人 YCX81，仅限非商业使用，含商业摄影豁免） | `CC BY-NC-SA 4.0` -> `fenestra-LICENSE`，`LICENSE-Z8` -> `fenestra-LICENSE-Z8.md`，`商业摄影豁免` -> `fenestra-EXCEPTIONS.md`，`NOTICE` -> `fenestra-NOTICE` |
| NikonFirmwarePatch | `https://github.com/XinmiaoZhao/NikonFirmwarePatch`（仓库 ↗） | N-RAW Open Gate、反挤压、ProRes、Log、HEIF、Pixel Shift、RAW 预拍等扩展（Xinmiao Zhao 等） | `GPL-3.0-only` -> `GPL-3.0.txt`，`NOTICE` -> `nfp-NOTICE.md` |
| z8-single-point-subject-detection | `https://github.com/South-Bridge/z8-single-point-subject-detection`（仓库 ↗） | 单点主体侦测（South-Bridge） | `GPL-3.0` -> `GPL-3.0.txt` |
| z8-card-wav | `https://github.com/PIPA12344/z8-card-wav`（仓库 ↗） | 存储卡自定义快门音与升级包处理（PIPA12344） | `GPL-3.0-only` -> `z8-card-wav-LICENSE`，`NOTICE` -> `z8-card-wav-NOTICE` |
| expeed7-models | `https://github.com/YCX81/expeed7-models`（仓库 ↗） | 主体识别模型优化（YCX81 / RdWing） | 无按钮，显示虚线标签「上游无 LICENSE」 |
| Qt / PySide6 | `https://download.qt.io`（Qt 源码 ↗）、`https://code.qt.io/cgit/pyside/pyside-setup.git`（PySide6 源码 ↗） | 图形界面运行库（动态链接，单文件程序启动时解压至临时目录，公开完整源码与构建脚本，支持自行替换后重新构建或从源码运行） | `LGPL-3.0` -> `LGPL-3.0.txt`，`GPL-3.0` -> `GPL-3.0.txt` |
| Primer Octicons | `https://github.com/primer/octicons`（仓库 ↗） | 界面右上角图标 | `MIT` -> `Octicons-MIT.txt` |

### 5.3 独立许可查看弹窗 `LicenseDialog`（设计判断，已随草图给用户核对）

- 窗口行为：以 `HelpWindow` 为父窗口的单实例子对话框，按 Esc 或点「关闭」退出，随 `HelpWindow` 关闭自动销毁。默认尺寸 700 × 520，可缩放，最小尺寸 520 × 380，窗口标题为 `f"{component_name} · {license_label}"`。
- 头部区域：左侧显示组件名与当前文档的人类可读标签（不显示 `fenestra-LICENSE-Z8.md`、`nfp-NOTICE.md` 等内部文件名），右侧放「复制全文」和「关闭」按钮。点击「复制全文」把当前显示的许可原文复制到剪贴板，并短暂把按钮文案切为「已复制」约 1.2 秒后还原。
- 工具栏：左侧在组件包含多份内嵌文档时显示文档切换胶囊按钮（如 `fenestra-z8` 的 4 份、`NikonFirmwarePatch` 的 2 份、`z8-card-wav` 的 2 份、`Qt / PySide6` 的 2 份），单文档组件显示简洁标签「{license_label} 原文」。右侧提供关键词搜索框（`QLineEdit`，占位文本「在当前许可中搜索关键词…」）与「上一个」「下一个」查找按钮（在搜索框按回车跳到下一处匹配，到达末尾自动回绕到开头，无匹配时显示温和提示）。
- 正文区域：只读 `QPlainTextEdit`，使用 `theme.py` 中的等宽字体栈（`Cascadia Mono` / `Consolas`），开启自动换行。打开或切换文档时从 `resources.licenses[key]` 按 UTF-8 读取原文。如果读取遇到 `OSError`，在正文区展示明确的读取失败说明，不崩溃。
- 主题同步：`HelpWindow.set_palette(palette)` 调用时，如果当前存在打开的 `LicenseDialog`，同步更新其 `palette` 与动态样式。

### 5.4 内嵌许可资产扩展（由 8 份增至 11 份）

在现有 8 份内嵌许可与声明文本基础上新增 3 份：

1. `refs/fenestra-z8/EXCEPTIONS.md` -> 暂存名 `fenestra-EXCEPTIONS.md`（满足 `fenestra-LICENSE-Z8.md` 对保留商业摄影豁免文件的明确要求）。
2. `refs/NikonFirmwarePatch/NOTICE.md` -> 暂存名 `nfp-NOTICE.md`（补齐 `NikonFirmwarePatch` 的版权声明、贡献者署名与免责说明，对应其 `GPL-3.0-only` 许可共用 `GPL-3.0.txt`）。
3. `assets/LICENSE-Octicons-MIT.txt` -> 暂存名 `Octicons-MIT.txt`（从上游 `https://raw.githubusercontent.com/primer/octicons/main/LICENSE` 原样获取完整 MIT 原文存入 `assets/`，不凭记忆手写，并在 `assets/README.md` 登记来源，满足界面 SVG 图标的 MIT 许可随包附带要求）。

元数据集中放置（设计判断）：

- 本任务直接基于当前 `HEAD` 在 `src/z8aio_gui/__init__.py` 中新增 `LICENSE_SOURCES: tuple[tuple[str, str], ...]`（11 条相对路径到暂存文件名的有序映射）和 `LICENSE_NAMES: tuple[str, ...]`。
- `src/z8aio_gui/resources.py` 与 `scripts/build_gui_data.py` 共同从 `z8aio_gui` 导入这组常量，不再各自硬编码许可文件名。
- 同步更新 `assets/README.md`、`docs/release-assets.md` 以及 `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md` 中的帮助窗口与 11 份内嵌许可说明。

### 5.5 配色与样式扩展（`src/z8aio_gui/theme.py`）

在 `Palette` 数据类中增加 5 个语义色值（浅色与深色各一套），供帮助窗口与许可弹窗使用：

- `rail`：浅色 `#ebebeb`，深色 `#252525`（左侧导航栏底色）
- `accent_soft`：浅色 `#e4eff9`，深色 `#263844`（导航项悬停与许可按钮悬停浅底色）
- `warn_bg`：浅色 `#fff8e6`，深色 `#332c1c`（刷机提醒卡片底色）
- `warn_border`：浅色 `#e6c677`，深色 `#6b582a`（刷机提醒卡片边框色）
- `code_bg`：浅色 `#f6f6f6`，深色 `#232323`（存储卡目录示意框底色）

样式表遵循既有测试约束：新增 QLabel 角色仅用于真实 QLabel，不引入死字号角色，保留既有竖向滚动条和按钮样式规则，同时为 `QScrollArea`、导航按钮、分类筛选胶囊按钮、许可按钮、搜索输入框和只读 `QPlainTextEdit` 添加清晰的 QSS 规则（含圆角、悬停态与选中态）。

### 5.6 验证与测试要求

1. `tests/test_gui_data.py`：更新许可文件列表断言为 11 份，校验 `assets/LICENSE-Octicons-MIT.txt`、`refs/fenestra-z8/EXCEPTIONS.md` 与 `refs/NikonFirmwarePatch/NOTICE.md` 被正确校验并打包进 `licenses/`，验证 `resources.load_resources()` 在缺少任一份许可文件时抛出 `ResourceError`。
2. `tests/test_gui_app.py`：将原 `test_help_window_has_structured_html` 替换为覆盖新 `HelpWindow` 与 `LicenseDialog` 的成组测试，包括：
   - 4 个导航页存在且可切换，切换后滚动位置重置为 0。
   - 「功能列表」包含全部 6 个分组共 30 项功能，验证分类筛选按钮切换、关键词搜索过滤与无匹配空态提示，验证 WAV 格式提示以及 `expeed7-models` 的 YCX81 / RdWing 署名，且不含已排除词（`menus-r17.md`、`pcnnp-r17.md`、`LLVM`、`QEMU`、`派生自厂方`、`尚未在真机上验证`）。
   - 「使用步骤」共 3 步，动态读取 `manifest.stock.filename`，不含已排除词（`SmartScreen`、`免安装 Python`、`verification.json`、`压缩包`）。
   - 「刷机步骤」含第三方风险提醒、单 `.bin` 提示、动态 `output.filename` 与 `stock.filename`，不含已排除词（`变长容器`、`48,568`、`基线`、`无需改名`、`verification.json`、`打开仓门`、`未实测`、`已知限制`、`如实说明`）。
   - 「组件与许可」覆盖全部 8 个组件（含 `NikonFirmwarePatch`）及外部链接（`REPO_URL`、`download.qt.io`、`pyside-setup.git` 及各上游仓库），页面本体不包含许可全文。
   - 遍历全部许可按钮，验证每个按钮均打开 `LicenseDialog` 并正确展示全部 11 份内嵌文件的真实文本（无内部文件名泄漏），验证多文档组件切换、关键词搜索跳转、复制全文到剪贴板，以及深浅色主题动态切换同步到 `HelpWindow` 和 `LicenseDialog`。
   - 验证 `App.show_help()` 单实例复用以及关闭 `App` 时一并关闭帮助窗与许可弹窗。
3. 静态、截图与实机检查（沿用 `docs/analysis/gui-exe-build.md` 既有分工）：
   - 对修改的 `.py` 文件执行 `uv run ruff check`，结果零告警。
   - 在 WSL 运行 `uv run pytest tests/test_gui_data.py tests/test_gui_controller.py -q`，全部通过。
   - 实现代理通过 WSL 到 Windows 互操作执行：在 Windows offscreen 平台跑通 `tests/test_gui_app.py`，以无弹窗 `widget.grab()` 截取浅色与深色主题下的 4 个帮助页与 `LicenseDialog` 图片做版面自检，随后重跑 `scripts/build_gui_data.py` 与 `scripts/build_gui_exe.ps1 -Mode onefile`，在隔离临时目录执行 `--verify-bundle --stock` 验收并同步更新 `docs/analysis/gui-exe-build.md`（产物大小、SHA-256 与 11 份内嵌许可说明）和 `build/gui/SHA256SUMS.txt`。
   - Windows 真实桌面的双击启动与目视交互核验交由用户人工完成，未完成人工核验前不宣称桌面目视验收通过。

## 6. 留给实现者的细节

1. `HelpWindow` 与 `LicenseDialog` 内部私有辅助组件（如分类筛选栏、带序号的步骤卡片、可点击外链标签、组件卡片行）的具体类划分与布局边距微调。
2. 「功能列表」分类筛选栏在窄窗口下采用单行流式折行（`FlowLayout`）或两行紧凑布局的具体实现。
3. 许可弹窗内关键词搜索的高亮方式（使用 `QPlainTextEdit.find()` 选中匹配或配合 `ExtraSelection` 高亮全部命中）与匹配计数显示细节。
4. 复制全文按钮 1.2 秒后还原文案的 `QTimer` 生命周期安全处理（窗口提前关闭时不触发回调）。
5. 独立弹窗与 `HelpWindow` 之间的模态或非模态具体选项（只要满足单实例、按 Esc 关闭、不泄露对象且随 `HelpWindow` 关闭即可）。
6. 为 `tests/test_gui_app.py` 暴露的只读测试辅助属性或方法命名（如当前页名、当前打开的许可弹窗引用、功能搜索过滤触发方法等）。