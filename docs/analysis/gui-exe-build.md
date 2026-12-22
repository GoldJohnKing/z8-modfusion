# 图形界面程序构建记录（v1.1.0，PySide6 版）

日期：2026-12-11 首版，2026-12-12 完成帮助窗口改版、字体嵌入与 v1.0.0 改版重编，2026-12-13 升级底座至 fenestra-z8 V71.7-r31、固件改版 05.01.p1（真机验证完成）并升版 GUI 为 v1.1.0 后重编，2026-12-15 随 `0x3F36A3C0` 重冻结补丁重新构建并内嵌四个配套工具。2026-12-15 下午再编，加入快门声剪辑工具、内嵌 FFmpeg 9.0.2 与配套工具页滚动导航，2026-12-15 夜间随对焦优化模型卡片改版重编，2026-12-16 随说明卡片悬停显示与窗口尺寸固定重编。
本次构建（2026-12-22，界面修订定稿，Build ID `0x5503F436`）：`z8-modfusion-gui-v1.1.0-win64.exe`，69,274,112 字节，SHA-256 `88d7e218eeb15e5c1a9a58f04c4a3148e5a67a1e60e8e6e642667137bf09f50e`。数据目录仍为 47 个白名单文件，内嵌 `release-manifest.json` 是 `2d71e97890712209424788b88b566b0956b652ea79af2aba151e8444fd003e71`（套件 README 与 notes 的升级指引统一为「删除旧 `FENESTRA` 文件夹」之后的那一版，补丁 `6781275f…`、升级包 `89e9f3dc…`、`card-models.json` `af5f4289…` 均不变）。本版包含同日的五项界面与文档修订：移除「写入 ZF_GRAIN.BIN」复选框（该文件始终写入输出目录的 `FWEXT`，设计 D35）；「组件与许可」页新增 `ZF_GRAIN.bin` 条目（颗粒模拟功能所使用的颗粒定义文件，原作者未知，设计 D36）；完成弹窗不再提 `ZF_GRAIN.BIN`、写明升级包文件名、旧 `FENESTRA` 文件夹改为要求删除且不再列投放明细；帮助页与三份用户文档的升级指引同步改为删除。中间构建 `fecd714e…`（69,275,648 字节）包含前四项界面修订但内嵌的是旧说明的清单；`aec65f2d…`（69,270,528 字节）是修订前的首建。自检两次通过：`--verify-bundle` 退出码 0（五项 PASS，34 项功能计数）；`--verify-bundle --stock` 退出码 0，生成 PASS（`89e9f3dc…`）。
前一版构建（2026-12-22，z8-extended `80f3a63` 底座与卡上模型方案，Build ID `0x5503F436`）：`z8-modfusion-gui-v1.1.0-win64.exe`，69,270,528 字节，SHA-256 `aec65f2d3a9d742650e841e5b82389dfd3cfb6f3369fc89273071276ce38cc64`。数据目录 47 个白名单文件（新增 18 个卡上资源文件、两份作者手册、改写到 `FWEXT` 的滤镜槽管理工具、v0.5.2 的 F LUT 包与 `card-assets.json` 清单），Nuitka 核验 47 个数据文件全部一致。内嵌精简 `ffmpeg.exe` 4,847,104 字节，SHA-256 `d8d3a8ed3bf650c44fcece92d68f753d088d03a6aa94013cc613463bf9e1afd5`（与 2026-12-16 的构建相同）。构建在 Windows 11（MSVC VS 18 Enterprise，cl 14.5）、uv 管理的 CPython 3.13.9、Nuitka 4.4.2、PySide6-Essentials 6.12.1 上完成，仓库通过 `\\wsl.localhost` 从本 worktree 读取。两处脚本改动：`tools/mingw-w64` 在本 worktree 是指向主检出的软链接（FFmpeg 精简构建用它交叉编译）；`build_gui_exe.ps1` 第 117 到 119 行改为每个 `models/` 子目录一条「源模式=目标目录/」的包含项，因为三段式「源=目标=模式」在 Nuitka 4.4.2 报 "matches more than one file, but target has no trailing slash"，`--include-data-dir` 又会忽略 `.BIN`。自检两次通过：`--verify-bundle` 退出码 0（资源、界面、配套工具、z8cardwav、ffmpeg 五项 PASS，34 项功能计数，`build_id: 0x5503F436`，`device_verified: False`）；`--verify-bundle --stock <Z_8_0311.bin 的真实路径>` 退出码 0，生成 PASS，产物 SHA-256 `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba`，与合成升级包逐字节相同。注意：从 Windows 通过 `\\wsl.localhost` 传给 `--stock` 的路径不能穿过本 worktree 的 `z8-qemu/.local` 软链接（Windows 不跟随 WSL 的软链接，程序会报「原厂固件文件不存在」），要用主检出里固件文件的真实路径。
前一版构建（2026-12-16，遗留评审小项修复重编，Build ID `0xF9CAEA98`）：`z8-modfusion-gui-v1.1.0-win64.exe`，63,137,792 字节，SHA-256 `acf59a25088e2e2fe330a727ef049de5d5a0f302fd118bc13c4c5649b4ee0bd6`。数据目录 43 个白名单文件，Nuitka 核验 43 个数据文件全部一致。内嵌精简 `ffmpeg.exe` 4,847,104 字节，SHA-256 `30acb33e695b3af1c8f566866a5a45fc82b9657ee74977a0801bf8f3ea98b84c`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.10 秒，资源、界面、配套工具、z8cardwav、ffmpeg（数据目录内嵌 9.0.2）和生成全部通过，生成哈希等于 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`。本轮只修评审留下的小项。说明卡片在同一个问号上再次点击或再次悬停时不再重复重建内容，点击时会停止关闭计时器并重新定位。配套工具「视频后期 F LUT 包」的说明文字改为「65 阶视频后期 LUT 压缩包」。主窗口的尺寸约束合并为两次调用。产物在 `build/gui`。桌面双击人工验收待做。
前一版构建（2026-12-16，说明卡片悬停显示、窗口尺寸固定与工具改名，Build ID `0xF9CAEA98`）：`z8-modfusion-gui-v1.1.0-win64.exe`，63,133,696 字节，SHA-256 `a780b995b8d3b2fd3d92ec0adfcfc63ebf8cb6b7d931ca6b83a1d3a40d2c7921`。数据目录 43 个白名单文件，Nuitka 核验 43 个数据文件全部一致。内嵌精简 `ffmpeg.exe` 4,847,104 字节，SHA-256 `30acb33e695b3af1c8f566866a5a45fc82b9657ee74977a0801bf8f3ea98b84c`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 8.15 秒，资源、界面、配套工具、z8cardwav、ffmpeg（数据目录内嵌 9.0.2）和生成全部通过，生成哈希等于 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`。数据目录重新生成，包含 fdbd9b8 之后的发布清单。内嵌的 `release-manifest.json` 中 `device_verified` 为 true。本轮把模型说明卡片改为悬停或点击显示，鼠标离开后关闭。名称放得下时保持一行，后面紧跟「默认」标签。内容放得下时不再出现滚动条。主窗口、帮助窗口、许可弹窗和快门声剪辑窗口的尺寸全部固定，用户不能拖动调整。快门声剪辑窗口的文件名标签加了悬停提示，名称被截断时可以看到全文。配套工具页面的「后期 F LUT 包」改名为「视频后期 F LUT 包」。产物在 `build/gui`。桌面双击人工验收待做。
前一版构建（2026-12-15 夜间，对焦优化模型卡片改版，Build ID `0xF9CAEA98`）：`z8-modfusion-gui-v1.1.0-win64.exe`，63,132,672 字节，SHA-256 `2a0f2afb011d816d46a32d2cfc11dc59bff49488167d003f765623eaf2b61bf2`。数据目录 43 个白名单文件，Nuitka 核验 43 个数据文件全部一致。内嵌精简 `ffmpeg.exe` 4,847,104 字节，SHA-256 `30acb33e695b3af1c8f566866a5a45fc82b9657ee74977a0801bf8f3ea98b84c`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.11 秒，资源、界面、配套工具、z8cardwav、ffmpeg（数据目录内嵌 9.0.2）和生成全部通过，生成哈希等于 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`。本轮把第一步的「自定义对焦优化模型」卡片改为固定高度标题行、分组面板和靠左的类型名称。展开和收起时标题行不再位移。两个对象分类类别的名称改为「动物」和「车辆」。下拉和问号说明卡片按版本从新到旧排列。标题旁显示状态标签：默认时是「默认」，改动后是「自定义」，并出现「恢复默认」按钮。问号说明卡片加了标题分组名、「默认」标签和限高滚动。本轮还修复了说明卡片重复显示时高度塌陷的缺陷。说明卡片在显示期间切换系统主题后，文字颜色随之更新。桌面双击人工验收待做。
前一版构建（2026-12-15 夜间，许可弹窗与组件说明调整，Build ID `0x3F36A3C0`）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,437,568 字节，SHA-256 `09660bd7bdeb994d788f243f552cc36cdb24eabf988b0155d02a155000ea674a`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.14 秒，资源、界面、配套工具、z8cardwav、ffmpeg（数据目录内嵌 9.0.2）和生成全部通过，生成哈希等于 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。许可弹窗的“上一个”“下一个”按钮改为与搜索框同高。组件与许可页的字体说明改为“内嵌 Sarasa UI SC”和“内嵌 Cascadia Mono Regular”，Qt 说明改为“图形界面运行库”，两个字体组件都提供固定版本的发布页链接。
前一版构建（2026-12-15 评审修复重编，Build ID `0x3F36A3C0`）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,437,056 字节，SHA-256 `bea3bd7e2b2fa41692aa523589d5a496c6be158ef3717c67d1fd57f89e060e9f`。数据目录 44 个白名单文件（三份内嵌字体、十六份许可文本），Nuitka 核验 44 个数据文件全部一致；内嵌精简 `ffmpeg.exe` 4,847,104 字节，SHA-256 `30acb33e695b3af1c8f566866a5a45fc82b9657ee74977a0801bf8f3ea98b84c`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.12 秒，资源、界面、配套工具、z8cardwav、ffmpeg（数据目录内嵌 9.0.2）和生成全部通过，生成哈希等于 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。本轮移除 imageio-ffmpeg 依赖，冻结程序只调用数据目录内的 `ffmpeg.exe`，源码环境改用系统 ffmpeg；嵌入 Cascadia Mono Regular 等宽字体及 SIL OFL 1.1 许可，等宽样式固定使用该字体；精简 FFmpeg 补充 APE、WavPack、TAK、PCM s8 和 ADPCM 解码器，压缩 WAV 与多声道 WAV 回落 FFmpeg；解码改为分块流式并检查取消，超过 30 分钟的音轨拒绝整段载入；关闭窗口和主窗口时等待加载线程结束；波形按钮顺序改为放大、缩小、自适应、播放预览，停止图标改为实心方块，导出成功弹窗移除时长、增益和峰值；波峰按列合并保留瞬态，修复 PowerShell UNC 路径回退和文件名截断保留名问题，并同步文档与测试。
前一版构建（2026-12-15 深夜，Build ID `0x3F36A3C0`，手柄命中范围调整与提示补充）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,201,536 字节，SHA-256 `02bab9c0d26ab56a1fd17f497891aba8a9cea009aa3db10d0b1278f0010df9e4`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.13 秒，资源、界面、配套工具、z8cardwav、ffmpeg（9.0.2）和生成全部通过，生成哈希等于 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。操作提示补充按下鼠标滚轮并拖拽平移视图。手柄命中半径从 14 像素降到 9 像素，并随选区宽度自动收缩，在选区中间优先保留拖拽平移区域，两端保留最小 2 像素命中区。
前一版构建（2026-12-15 夜间，Build ID `0x3F36A3C0`，波形控制同行与输入样式统一）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,197,440 字节，SHA-256 `ed0b24d7e72523dd264f048b6c98050b995da814fdedef8bfb0716965f2619d7`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.12 秒，资源、界面、配套工具、z8cardwav、ffmpeg（9.0.2）和生成全部通过，生成哈希等于 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。总时长右对齐到界面最右侧。放大、缩小、自适应和播放预览按钮与滚轮操作提示同一行，提示文本行高与按钮行高一致。起点和终点的单位改为独立且不可选中的“秒”标签。文件名输入框与起点、终点输入框使用相同样式和高度。导出按钮文字改为“导出”。
前一版构建（2026-12-15 夜间，Build ID `0x3F36A3C0`，波形控制图标化与界面文案精简）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,193,344 字节，SHA-256 `0f1990e925d7cfc681efd5f0f80ffb81b58f0ac7ab6feecd48f0711da91ee31a`。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.12 秒，资源、界面、配套工具、z8cardwav、ffmpeg（9.0.2）和生成全部通过，生成哈希等于 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。放大、缩小、自适应和播放预览按钮改为 16 像素图标按钮，按钮尺寸统一为 30 像素，放在波形卡片右下角与时间输入同一行。移除波形右下角已选时长提示和窗口左下角文字提示，波形下方只保留滚轮缩放和视图平移说明。音频标题右侧只显示总时长。
更早构建（2026-12-15 晚间，Build ID `0x3F36A3C0`，启动优化与波形缩放平移）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,194,880 字节，SHA-256 `1815a6872e505adcaa4d7bcde18326c9066381e30878203e3664788978725535`。数据目录 43 个白名单文件，内嵌精简 `ffmpeg.exe` 4,755,968 字节，打包阶段逐字节核对哈希与 8 MB 上限通过。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.12 秒，资源、界面、配套工具、z8cardwav、ffmpeg（9.0.2）和生成全部通过，生成哈希等于 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。Windows 11 实测从双击到主窗口可见约 1.02 到 1.14 秒，上一版约 2.44 到 2.51 秒。启动优化包括：加载字体后优先使用已注册的内嵌字体并只生成单字体样式表，在构建界面前套用全局样式，避免 Qt 在 Windows 上解析多字体回退列表。把模型选择按钮中内嵌字体缺少的 ▸ 和 ▾ 换成 ▶ 和 ▼。帮助窗口、快门声窗口和音频模块按需导入。测量展开高度时从内到外刷新布局。快门声剪辑工具新增“缩小”“放大”“适应”按钮和滚轮缩放，支持 Shift+滚轮或按住鼠标中键拖动平移视图。按住高亮选区拖动可同时平移起点和终点，选区总时长保持不变。
更早构建（2026-12-15 下午，Build ID `0x3F36A3C0`，合并裁剪界面、精简 FFmpeg 9.0.2 与主体识别模型选择展开上限）：`z8-modfusion-gui-v1.1.0-win64.exe`，67,164,672 字节，SHA-256 `e0a97283a26ef2b47610b3f4d8e279f874a653ff97b8005e52d0d0480d8595a7`。数据目录 43 个白名单文件（新增 `imageio-ffmpeg-LICENSE`、`FFmpeg-NOTICE.md` 与 `LGPL-2.1.txt`），Nuitka 单文件负载 159,959,700 字节压缩到 66,918,040 字节，比内嵌完整 FFmpeg 的上一版缩小约 28.2 MB；内嵌精简 `ffmpeg.exe` 4,755,968 字节，打包阶段逐字节核对哈希与 8 MB 上限通过。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.12 秒，资源、界面、配套工具、z8cardwav、ffmpeg（9.0.2）和生成全部通过，生成哈希等于新冻结值 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。配套工具页最大高度限制为固件生成页选中固件并展开自定义主体识别模型区域时的页面高度并支持滚轮滚动；快门声剪辑工具合并为单张裁剪范围卡片，长视频后台解析时在裁剪区域显示旋转动画、说明和取消按钮。
更早构建（2026-12-15 下午，Build ID `0x3F36A3C0`，快门声剪辑工具与内嵌 FFmpeg 9.0.2）：`z8-modfusion-gui-v1.1.0-win64.exe`，95,421,952 字节，SHA-256 `1ea60308ad48da11bc4c7c3edf5ada87cd77de4f6c658c802c7cc2a22b97971d`。数据目录 42 个白名单文件（新增第 14、15 份许可文本 `imageio-ffmpeg-LICENSE` 与 `FFmpeg-NOTICE.md`），Nuitka 打包核验 42 个数据文件与内嵌 `ffmpeg-win-x86_64-v9.0.2.exe` 全部一致。隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.10 秒，资源、界面、配套工具、z8cardwav、ffmpeg 和生成各项全部通过，FFmpeg 版本为 `9.0.2-essentials_build-www.gyan.dev`，生成哈希等于新冻结值 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。配套工具页最大高度限制为固件生成页选中固件并展开自定义主体识别模型区域时的页面高度，超出内容使用鼠标滚轮滚动；快门声剪辑工具对视频和较大文件在后台解码并显示旋转动画。
更早构建（2026-12-15，Build ID `0x3F36A3C0`，重冻结补丁加配套工具）：`z8-modfusion-gui-v1.1.0-win64.exe`，65,153,024 字节，SHA-256 `1b79368610a4518ac5f622042c56213053b7d838d94a26537a5394172338cf62`。数据目录 40 个白名单文件（新增 `tools/Nikon-Slot-Manager.html`、`tools/LUT-to-NP3.html`、`tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip` 与第 13 份许可 `nikon-slot-manager-LICENSE`），隔离自检 `--verify-bundle --stock` 退出码 0，耗时 7.08 秒，生成哈希等于新冻结值 `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00`。桌面双击人工验收待做。
上一冻结构建产物（2026-12-13，Build ID `0x1F84ADA1`，已被合入 spaf 默认全开的 `0x35236C7C` 与后续重冻结取代）：`z8-modfusion-gui-v1.1.0-win64.exe`，46,848,000 字节，SHA-256
`516f4af83fd521cc9afe378297cd6795ebfac18f7ab13d3707a8c013ed36bd3e`。
更早的历史产物：2026-12-12 的 v1.0.0（05.00.p1）为 `f1c68b1ca92ae36ce6cdbebaf6e43c96c21f2fc5171689d0fbc7fe279620feaf`（46,977,024 字节）；同日 v0.0.1 依次为 `7d516852…`（首次改版，28,039,680 字节）、`83f883c1…`（最终修复波，28,040,704 字节）、`75d8e096…`（次要项清理，28,040,704 字节）、`d68920bf…`（内嵌 Sarasa UI SC 字体后，47,416,320 字节）、`e26754fa…`（全面评审三批次修复后，46,974,976 字节）与 `826ff9f3…`（最终评审修复重编，46,974,976 字节）；2026-12-11 首版为 27,961,344 字节（`140d1596d400c5846d0d60aaeb6efa77419a51121bdc14f891e9e1e19488f63d`）。
该上一冻结构建产物内嵌的固件数据对应当时 `release-manifest.json`（05.01.p1，Build ID `0x1F84ADA1`，`device_verified: true`，相机「固件版本」页显示 `05.01`）。数据目录 `z8aio_gui_data/` 共 18 个白名单文件，不含旧版 r17 的六个 FENESTRA 卡文件（V71.7-r31 改为由程序在生成成功后于输出目录新建空 `FENESTRA` 目录）。这 18 个文件包括清单 `release-manifest.json`、预编译补丁 `Z_8_AIO_0501p1.patch`（`6c090afc…`，7,420,618 字节）、两份 Sarasa UI SC 界面字体（`SarasaUiSC-Regular.ttf` 与 `SarasaUiSC-Bold.ttf`，来自 `be5invis/Sarasa-Gothic` v1.0.44，构建时由 `build/inputs/fonts/` 按 SHA-256 校验后打入）、两个 SVG 图标（`github.svg`、`help.svg`）和十二份许可与声明文本：项目 LICENSE（AGPL-3.0）、fenestra-z8 的 LICENSE、LICENSE-Z8.md、EXCEPTIONS.md 和 NOTICE，z8-card-wav 的 LICENSE 与 NOTICE，NikonFirmwarePatch 的 nfp-NOTICE.md，Primer Octicons 的 Octicons-MIT.txt，Sarasa Gothic 的 Sarasa-OFL-1.1.txt，以及 Qt 与 PySide6 对应的 LGPL-3.0.txt 和 GPL-3.0.txt。本文只记录构建和验证，不创建 Release。

## 一、构建环境

| 项 | 版本 |
|---|---|
| 系统 | Windows 11（内部版本 26300） |
| 编译器 | MSVC 14.52（`vswhere` 定位，构建日志显示 `cl 14.5`） |
| Python | uv 管理的 CPython 3.13.9 |
| Nuitka | 4.4.2（`nuitka[onefile]`，带 zstandard 0.26.0） |
| 界面库 | PySide6-Essentials 6.12.1（Qt 6.12.1） |
| 构建环境 | `tools-src/gui-build/`（`pyproject.toml` 加 `uv.lock`，不含 numpy） |
| 音频解码 | 本项目精简构建的 FFmpeg 9.0.2（LLVM-MinGW 20261202 交叉编译，LGPL-2.1-or-later；冻结程序只调用数据目录内的 ffmpeg.exe，源码环境使用系统 PATH 中的 ffmpeg） |

## 二、构建命令

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本先把 `tools-src/gui-build/` 下的 `pyproject.toml` 和 `uv.lock` 复制到
Windows 临时目录 `%TEMP%\z8modfusion-gui-build`，再用 `uv sync --locked`
创建构建环境。随后脚本调用 `scripts/build_gui_data.py --prepare-stage` 核对
`build/gui-data/`，核对内容如下：

- 数据目录里的 `release-manifest.json` 与仓库根目录的同名文件逐字节相同。
- 补丁的大小和 SHA-256 等于清单里的值。三份字体的 SHA-256 等于脚本里记录的期望值。数据目录不包含 `FENESTRA/` 卡文件目录，只按白名单复制 43 个文件。
- 十六份许可文本、三个配套工具文件、15 个修改版模型和两个 SVG 图标与仓库里的源文件逐字节相同。问号说明卡片只显示文字，不打包对比图。冻结程序还会在数据目录内带有内嵌的 `ffmpeg.exe`。
- `refs/z8-card-wav/` 里要复制的文件，哈希与上游 `source-manifest.json` 一致。

校验通过后，脚本只按白名单把文件复制到暂存目录，并从 `z8aio_gui` 读取程序名称、
作者、版本号和输出文件名。暂存内容是 `KIT_SRC_MODULES` 的八个用户侧模块
（`src/z8aio/` 下的 `__init__.py`、`identity.py`、`envelope.py`、`writeset.py`、`pcnnp.py`、`qdata.py`、`models.py`、`release.py`）、
`src/z8aio_gui/` 的全部 `.py` 文件、`KIT_CARDWAV_FILES` 列出的文件、`assets/app.ico`
和数据目录（暂存名 `z8aio_gui_data/`）。编译结束后产物复制到 `build/gui/`，脚本默认
自动删除临时暂存目录。需要排查编译产物时可以传 `-KeepStage` 保留暂存目录。
`-Mode standalone` 生成一个目录，用来核对程序里带了哪些文件。

精简 FFmpeg 构建：`scripts/build_gui_exe.ps1` 在 `build_gui_data.py --prepare-stage` 之前通过 `wsl.exe` 调用 `scripts/build_ffmpeg_slim.py`，使用 `tools/mingw-w64/bin` 中的 LLVM-MinGW 20261202 工具链，从固定 SHA-256 的 FFmpeg 9.0.2 源码（`8c385028…`）交叉编译 `build/ffmpeg-slim/win64/ffmpeg.exe`。脚本只启用常见容器解复用、音频解码、`aresample` 滤镜和 `pcm_f32le` 输出，关闭视频解码、GPL 组件、网络、硬件加速和外部库；产物约 4.85 MB、LGPL-2.1-or-later，构建清单写入 `build/ffmpeg-slim/manifest.json`。缓存命中时脚本核对 manifest 后复用，配置或源码变化时自动重建。

## 三、Nuitka 参数

| 参数 | 作用 |
|---|---|
| `--enable-plugin=pyside6` | 让 Nuitka 处理 Qt 的 DLL 和插件 |
| `--include-package=z8aio`、`z8aio_gui`、`z8cardwav` | 把三个包编译进程序（暂存目录的 `z8aio` 仅含 4 个用户侧模块） |
| `--nofollow-import-to=numpy` | `release.py` 里开发侧才用的 numpy 不进程序 |
| `--include-data-dir=<数据目录>=z8aio_gui_data` | 清单、补丁、模型、评测图、配套工具、三份内嵌字体、许可文本、GitHub 图标、帮助图标（共 44 个白名单文件，不含 FENESTRA 卡文件） |
| `--include-data-files=<input.json>=resources/input.json` | `z8cardwav` 按 `__file__` 的上一级找这个文件 |
| `--noinclude-qt-plugins=tls` | 不带 tls 插件和它依赖的联网支持 |
| `--noinclude-dlls=...` | 去掉软件 OpenGL 渲染器、三个多余的平台插件、八个用不到的图片格式插件 |
| `--windows-icon-from-ico=assets/app.ico` | 程序图标 |
| `--windows-console-mode=disable` | 不显示控制台窗口 |
| `--include-data-files=$slimFfmpeg=z8aio_gui_data/ffmpeg.exe` | 只把本项目精简构建的 FFmpeg 9.0.2 可执行文件放进数据目录，不再使用 imageio-ffmpeg 或系统 ffmpeg；构建脚本核对内嵌哈希和 8 MB 上限，自检执行数据目录内 `ffmpeg.exe -version` 并核对版本为 9.0.2 |

两个要知道的行为：

- Nuitka 的 `--include-qt-plugins` 只会在默认集合上往上加，往下减要用
  `--noinclude-qt-plugins`（按类）和 `--noinclude-dlls`（按文件，匹配发布
  目录里的路径）。
- 构建环境里没有 `zstandard` 时，单文件不压缩。第一次构建因此得到
  78,576,128 字节的产物；加上 `nuitka[onefile]` 后不到 28 MB。内嵌两份 Sarasa UI SC
  字体后，2026-12-12 全面评审及最终评审修复的重编产物均为 46,974,976 字节。

## 四、发布目录内容（standalone 构建实测）

2026-12-12 全面评审修复后重编的 standalone 目录未压缩 119.3 MiB（125,092,389 字节），
共 66 个文件。内嵌字体之前的构建是 60 个文件（78,457,621 字节）。多出的 6 个文件是两份
Sarasa UI SC 字体（共 47,946,252 字节）和四份新增许可文本，同时移除 24 个开发侧
`z8aio` 模块使编译产物缩小约 1.3 MB，部分抵消了字体体积增量。

用 `-Mode standalone -KeepStage` 检查 `%TEMP%\z8modfusion-gui-build\dist\z8aio_gui.build`
可见，Nuitka 共编译并链接 29 个 C 文件进入主程序
`z8aio_gui.dist\z8-modfusion-gui-v0.0.1-win64.exe`（6,949,888 字节）。发布目录里没有
单独的 `z8aio_gui.dll`。其中 `module.z8aio*.c` 共 12 个文件，属于 `z8aio` 包的只有
`module.z8aio.c`、`module.z8aio.envelope.c`、`module.z8aio.identity.c` 和
`module.z8aio.release.c` 这 4 个文件。其余 8 个都属于 `z8aio_gui` 包。开发期使用的
`compose`、`pcnnp`、`smoke`、`audit`、`harvest` 等模块没有进入暂存目录，也没有被编译。
全面评审（`docs/review/2026-12-12-comprehensive-review.md` 问题 3）记录的旧构建把 24 个
开发侧 `z8aio` 模块编进了 `z8aio_gui.dll`（8,275,456 字节）。

发布目录中和界面有关的部分：

- 主程序：`z8-modfusion-gui-v0.0.1-win64.exe`（6,949,888 字节）。
- Qt 的 DLL：`qt6core`、`qt6gui`、`qt6widgets`、`qt6svg`，以及
  `qt6network`。`qt6network` 是 PySide6 的 QtGui 绑定模块自己依赖的，
  程序不联网。
- Qt 插件五个：`platforms/qwindows`、`styles/qmodernwindowsstyle`、
  `imageformats/qsvg`、`imageformats/qico`、`iconengines/qsvgicon`。
- Python 运行时：`python313.dll`、`libcrypto-3-x64.dll`（算 SHA-256 要用）、
  几个标准库扩展模块和 VC++ 运行库。
- 数据目录 `z8aio_gui_data/`（历史 v0.0.1 与 v1.0.0 含六个 r17 卡文件共 24 个文件；v1.1.0 移除六个卡文件后为 18 个文件，含清单、补丁、两份字体、十二份许可文本与两个图标）和 `resources/input.json`。

没有带进去的：`opengl32sw.dll`、tls 插件、QML、翻译文件、Tcl/Tk。

## 五、自检结果

把 exe 复制到本地临时目录后运行
`z8-modfusion-gui-v0.0.1-win64.exe --verify-bundle <报告路径> --stock <Z_8_0311.bin 的路径>`，
早期版本 11 秒完成，2026-12-12 重编的产物实测 7.13 秒（包含单文件的解压和一次真实的
生成），退出码 0：

```text
资源: PASS (<解压目录>\z8aio_gui_data)
界面: PASS
z8cardwav: PASS
生成: PASS (2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511)
argv0: <exe 的实际路径>
out: <exe 所在目录>\out
```

各项的含义：

- 资源：清单能正常解析，补丁、三份字体、十六份许可文本、三个配套工具文件、15 个修改版模型、两个图标和冻结程序数据目录内的 `ffmpeg.exe` 都在（当前白名单 43 个文件，不再打包对比图，不含旧版六个 r17 卡文件）。补丁、三份字体和许可文本的 SHA-256 在 `scripts/build_gui_data.py` 组装数据目录与暂存时逐项校验，带 `--stock` 运行生成时，`run_build` 会再次校验补丁和输出包哈希。
- 界面：构造主窗口并加载 SVG 图标，不开窗口。
- z8cardwav：封包代码能导入，并且真的读到它运行时要用的 `input.json`。
- ffmpeg：冻结程序检查数据目录内的 `ffmpeg.exe` 能运行且版本为 9.0.2；源码环境检查系统 PATH 中的 ffmpeg。
- 生成：用这个 exe 把生成流程跑了一遍，核对输出包的 SHA-256 等于清单里的冻结值，并核对临时输出目录存在空的 `FENESTRA/` 目录（早期 v0.0.1 与 v1.0.0 核对六个 r17 卡文件）。临时目录用完即删，exe 旁边不留 `out`。

不带 `--stock` 时不运行生成，只检查资源、界面、配套工具、z8cardwav 和 ffmpeg。编译之前先在 Windows 上用 Python
直接跑过同样的自检。

2026-12-12 重编后在干净的隔离目录里又跑一遍：Windows 临时目录里只放新
exe 和一份原厂 `Z_8_0311.bin`，运行同样的命令，退出码 0，资源、界面、
z8cardwav、生成四项都是 PASS，生成的输出包 SHA-256 仍等于冻结值
`2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`。
隔离目录里没有留下 `out`，验收完整个目录删除。最终修复波重编后的产物
（`83f883c1…`）重复同样的隔离自检，结果相同：退出码 0，四项全 PASS，
输出包 SHA-256 等于冻结值，隔离目录删除。

2026-12-12 全面评审修复重编后的产物（`e26754fa…`，46,974,976 字节）在隔离
环境中完成了两项复验。验证时把新 exe 和原厂 `Z_8_0311.bin` 复制到全新的
`%TEMP%\z8-task8-clean-*` 目录，并在与 exe 不同的工作目录运行程序。环境变量方面，
验证把 `PATH` 裁剪到只剩系统目录，移除 `PYTHONPATH`，并注入指向伪造清单的干扰
`Z8AIO_GUI_DATA`。两项复验结果如下：

- 全路径执行 `--verify-bundle <报告> --stock <Z_8_0311.bin>`，耗时 7.13 秒，退出码 0。
  资源、界面、z8cardwav、生成四项全部 PASS，资源路径指向单文件解压目录，干扰
  `Z8AIO_GUI_DATA` 被忽略。输出升级包 SHA-256 为
  `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`，`FENESTRA` 六个
  卡文件核验通过。exe 同目录没有残留 `out`。
- 在只含 exe 目录与系统目录的最小 `PATH` 下，从不同工作目录以裸文件名执行
  `--verify-bundle <报告>`，耗时 3.05 秒，退出码 0。资源、界面、z8cardwav 三项全部
  PASS，干扰环境变量被忽略。报告中的 `out` 指向 exe 所在目录的 `out`。

验收完成后临时目录全部删除。另外确认默认不带 `-KeepStage` 执行
`scripts/build_gui_exe.ps1 -Mode onefile` 后，`%TEMP%\z8modfusion-gui-build`
已自动清理。

2026-12-12 最终评审修复后重编的产物（`826ff9f3…`，46,974,976 字节）在同样的干净
隔离环境（`%TEMP%\z8-final-fix-clean-*`，裁剪 `PATH`、移除 `PYTHONPATH`、注入
伪造 `Z8AIO_GUI_DATA`、使用不同工作目录）完成了两项复验：

- 全路径执行 `--verify-bundle <报告> --stock <Z_8_0311.bin>`，耗时 8.11 秒，退出码 0。
  资源、界面、z8cardwav、生成四项全部 PASS，干扰 `Z8AIO_GUI_DATA` 被忽略。输出
  升级包 SHA-256 为 `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`，
  `FENESTRA` 六个卡文件核验通过。exe 同目录和工作目录都没有残留 `out`。
- 在只含 exe 目录与系统目录的最小 `PATH` 下，从不同工作目录以裸文件名执行
  `--verify-bundle <报告>`，耗时 3.02 秒，退出码 0。资源、界面、z8cardwav 三项全部
  PASS，报告中的 `out` 指向 exe 所在目录的 `out`。

默认不带 `-KeepStage` 重编后，`%TEMP%\z8modfusion-gui-build` 已自动清理，全部
验证临时目录已删除且无残留。

### 用户侧生成内存与耗时复测

全面评审在 `d3744fa` 基线上实测 `release.run_build()` 处理真实 `04.06.p1`
补丁（2,038,504 条记录）与原厂 `Z_8_0311.bin` 时，峰值常驻内存（按
`ru_maxrss / 1024` 折算）达到 1,748.0 MiB，耗时 7.26 秒，
`z8cardwav.envelope.Package` 共构造 3 次。

2026-12-12 改为流式补丁应用（`load_patch_stream` 与 `apply_patch_stream`）并
复用已解析的 `stock_pkg` 后，在不修改上游 `refs/z8-card-wav` 且不删除其对象属性
的前提下，于 WSL 独立 Python 子进程连续两轮复测同一输入：

- `z8cardwav.envelope.Package` 全程只构造 1 次。
- 流式应用 204 万条补丁记录期间不构造字典列表和十六进制字符串，`ru_maxrss` 维持在
  `load_stock` 后的 513.7 MiB 没有上升。
- 全流程峰值 RSS 降至 759.6 MiB（777,852 KiB，十进制约 796.5 MB），按相同单位
  （`ru_maxrss / 1024`）较基线 1,748.0 MiB 下降 56.5% 且低于 850 MB 目标。两轮耗时
  分别为 4.440 秒与 4.436 秒（较基线缩短 38.8%）。
- 生成的升级包仍为 99,099,685 字节，SHA-256 为
  `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`。

修复前后的两组数字来自两次独立的测量，测量脚本和运行时刻都不同，耗时的变化只作参考。

## 六、界面核对

在 Windows 上用 Python 构造主窗口的十个状态（浅色和深色各有空状态、
已选文件、生成中、完成、失败）以及帮助窗口，不显示窗口，直接存成图片，
和批准的演示稿逐项对比。核对中发现并修掉的问题：

- 所有文字都是 13 磅。样式表里的全局字号规则会盖掉逐个控件设置的
  字体，改成把字号写进样式表。
- 第一步下面多了一截空白。默认的页面栈按最高的一页定高度，换成跟着
  当前页定高度。
- 哈希行最后一个字符被裁掉，卡片里的按钮被拉到整行宽。
- 帮助窗口的滚动条是系统默认的浅色，表格第一列太窄。

整分支的独立评审（glm-5.4 high）又找出四个严重问题和九个重要问题，都已
修复并各有测试：生成期间关窗口会让进程挂在后台，校验期间关窗口会让 Qt
中止进程；编译后的程序可以被环境变量指到别的清单和补丁；生成期间
「重新选择固件」没有锁住；另外九项是状态行切主题后的颜色、校验失败后
残留的选中文件、自检没有真读 `input.json`、FENESTRA 复制中途失败留半截
文件夹、窗口被拉回屏幕中央、结果页接受拖放和多个文件没有提示、缺
LGPLv3 正文、原厂固件放在 `out` 里会被连着删掉、后台线程对象泄漏。
第二轮独立评审（glm-5.4 high）发现的四参数自检启动异常未落盘、多文件拖放
报错后状态残留、文件夹提示文案、`DropZone.layout` 覆盖基类方法、死代码
以及文档与注释偏差也已全部修复并补充回归测试。

2026-12-12 帮助窗口改版的核对：在 Windows 上用 Python 以真实 `windows`
平台构造 `HelpWindow`（860x620）和 `LicenseDialog`（700x520），不调用
`show()`，手动刷新布局后 `widget.grab()` 存图，浅色和深色各五张（四个
导航页加一张 fenestra-z8 多文档许可弹窗），共 10 张，存于
`/tmp/opencode/help-screens/`。核对方式是几何断言加像素统计：四页和许可
正文都没有横向滚动条；折行标签的高度不小于排版需要的高度；功能列表 30 项
分六组、竖向可滚动；分类筛选胶囊折成两行、不出内容区；步骤徽章 24x24；
「上游无 LICENSE」虚线框按文字大小排到 146x30；许可弹窗四个文档胶囊排成
一行、正文约两万字符、等宽字体 Cascadia Mono 9.5 磅（行高 15 像素）、
正文只在竖向滚动；卡片圆角、导航栏底色、警示框底色都按样式表渲染；浅深
两套配色的正文、次要、提示、链接、代码、警示文字对比度都大于等于 4.8:1；
浅色与深色截图的平均亮度差大于 100。执行核对的会话读不了图片（模型不支持
图片输入），以上结论来自对截图的像素统计和对界面的几何断言，截图保留作
人工复核证据。鼠标悬停样式在无桌面的截图流程里模拟不了（悬停状态需要
真实鼠标事件），外链按钮下划线用的样式表 `text-decoration` 属性本身用
探针验证过会渲染。悬停效果与浅深色实际观感随真实桌面双击交互核验一起
待用户人工确认。

2026-12-12 最终修复波的核对：整分支评审发现两个 QDialog 的回车默认按钮
会被搜索框回车误触发，以及许可弹窗在 520x380 最小尺寸下裁切。修复后用
同样的真实平台流程重取截图并加最小尺寸几何断言：`HelpWindow` 收到
740x520，`LicenseDialog` 收到 700x520 和 520x380 两种尺寸，许可弹窗带上
「没有找到匹配的关键词」状态。隐藏控件的 resizeEvent 会被 Qt 挂起，截图
脚本在构造后手动全树重排（invalidate 后自顶向下 activate，再补发
LayoutRequest）。结果：520x380 下布局最小宽 411 像素，四个文档胶囊经
FlowLayout 折成两行且不出内容区，状态提示折行后高度足够、右边不越界；
700x520 下胶囊单行；740x520 下四页都没有横向滚动条。浅深两色全过，截图
更新为 740x520 的 `help-{light,dark}-features.png`、700x520 与 520x380
两种的 `license-{light,dark}-fenestra*.png`（共 6 张，含新增的
`-min520` 后缀文件）。

## 七、已知限制

- 程序没有数字签名。第一次运行会出现「Windows 已保护你的电脑」，
  点「更多信息」，再点「仍要运行」。
- 单文件每次启动都把内容解压到 `%TEMP%\onefile_*`，约 3 秒。
- Windows 的 offscreen 平台没有字体数据库，「哈希行不被裁切」这项
  只有截图证据，没有自动化测试。
- 编译进 exe 的程序不读环境变量 `Z8AIO_GUI_DATA`，只认内嵌的数据目录。
  这个环境变量只在用源码运行时有效，是给测试和开发用的。

## 八、人工验收

维护者已在 Windows 上完成双击验证（被测产物 `556b201a…`）；两轮独立评审及余下
次要项修复后重编的最终产物 `140d1596…` 保持相同的界面布局，并再次通过全部自动化
测试与四项 `--verify-bundle --stock` 自检。
验收过程中提出的界面调整均已落实并重编：右上角两个按钮统一为 40 像素见方
的图标按钮，帮助按钮换成带外圈的问号矢量图；固件生成期间去掉空白占位并同步
刷新布局，窗口高度紧贴进度条与当前步骤文字；「重新选择固件」在生成期间
隐藏，生成结束后以和「生成并校验」一致的主按钮样式显示。

2026-12-12 帮助窗口改版重编后的产物（`7d516852…`）通过全部自动化测试
（WSL 32 项、Windows 85 项加 1 项跳过，跳过项是 offscreen 平台无字体
数据库的已知跳过）和四项 `--verify-bundle --stock` 隔离自检。帮助窗口
改版后的真实桌面双击交互核验待用户人工确认。

整分支评审最终修复波（`83f883c1…`）、次要项清理（`75d8e096…`）以及
字体切换与帮助页排版微调后的重编产物（`d68920bf…`，47,416,320 字节，
内嵌 Sarasa UI SC 常规与粗体两份字体及 SIL OFL 1.1 许可；修正左下角仓库链接左对齐、组件描述向上对齐及
功能列表标题行右侧「查看详情」按钮）均已通过全部自动化测试（WSL 33 项
数据与控制器测试、`ruff check` 零告警，Windows 97 项界面测试加 1 项已知
offscreen 跳过）、真实 Windows 平台字体与几何校验以及四项
`--verify-bundle --stock` 隔离自检。

2026-12-12 全面评审三批次修复后的重编产物（`e26754fa…`，46,974,976 字节）已完成
全量回归。改动 Python 文件通过 `ruff check` 且零告警，WSL 核心测试 192 项全过。
Windows 界面测试 102 项通过并有 1 项已知 offscreen 跳过，standalone 核查确认只编译
4 个 `z8aio` 模块，两项干净隔离环境自检全过。

2026-12-12 最终评审修复波重编了产物（`826ff9f3…`，46,974,976 字节），修复了
`out` 符号链接拦截、不可读子目录提示和关窗回调冗余调用。改动 Python 文件通过
`ruff check` 且零告警，WSL 控制器、数据与发布工具非慢速测试 142 项全过。
Windows 界面测试 105 项通过并有 1 项已知 offscreen 跳过，两项干净隔离环境
自检全过。真实桌面双击交互核验仍待用户人工确认。

## 九、v1.0.0 改版重编（2026-12-12）

固件改版 05.00.p1 与 GUI 升版 v1.0.0（主窗口与帮助窗口新增内嵌固件补丁
版本行，从 manifest 动态派生；评审 Minor 修复）后，按同一命令重编 onefile
产物 `z8-modfusion-gui-v1.0.0-win64.exe`（46,977,024 字节，SHA-256
`f1c68b1ca92ae36ce6cdbebaf6e43c96c21f2fc5171689d0fbc7fe279620feaf`）。
Nuitka 打包与此前一致：onefile 压缩比 37.35%（125,098,023 到 46,730,256
字节），刻意排除的 Qt 插件与 DLL（qoffscreen、qgif、qwebp、qjpeg、
qdirect2d、qminimal、qpdf、qwbmp、qtiff、qicns、qtga）触发的
missing-file 警告与旧构建相同，属预期。

自检：从 WSL 以隔离工作目录直接执行 exe，报告写入临时目录，运行
`--verify-bundle <报告> --stock <Z_8_0311.bin>`，退出码 0。控制台输出版本
`z8aio-release 1.0.0` 与固件 `05.00.p1 (0xD5E590E5)`，六步流程走到读回校验 PASS。
报告内资源、界面、z8cardwav、生成四项全部 PASS，生成的升级包 SHA-256 为
`12290f9faf699984e282fa3903cdcd58bc9bb435b1fbb3ff04c9882f8d2e5079`（05.00.p1 冻结值）。
生成结果写入 Windows 临时目录并自动清理，exe 同目录（`build/gui/`）无 `out` 残留。

## 十、v1.1.0 改版重编与自检（2026-12-13）

2026-12-13 整合 fenestra-z8 V71.7-r31 底座、完成 05.01.p1（Build ID `0x1F84ADA1`，相机「固件版本」页显示 `05.01`）真机分阶段验证 D1 到 D7 并将 `release-manifest.json` 中 `device_verified` 改为 `true` 后，重编 GUI v1.1.0 单文件产物。

第一步，运行 `uv run python scripts/build_gui_data.py` 生成 `build/gui-data/`。数据目录包含 18 个白名单文件，不含旧版 r17 的六个卡文件和 `FENESTRA/` 目录，内嵌 `release-manifest.json` 的 `device_verified` 为 `true`。

第二步，在 Windows 11 宿主机执行 `scripts/build_gui_exe.ps1 -Mode onefile`（MSVC 14.5、CPython 3.13.9、Nuitka 4.4.2、PySide6-Essentials 6.12.1、zstandard 0.26.0），总耗时 88.63 秒，退出码 0。构建日志显示 Nuitka 编译链接 29 个 C 文件（仍仅含 4 个 `z8aio` 用户侧模块），`z8aio_gui_data` 打入 18 个数据文件，onefile 负载从 124,892,223 字节压缩到 46,601,256 字节（压缩比 37.31%）。刻意排除的 Qt 插件与 DLL 触发的 missing-file 警告与旧构建相同，属预期行为。构建结束后，临时暂存目录 `%TEMP%\z8modfusion-gui-build` 已自动清理。

产物核对：

- 文件路径：`build/gui/z8-modfusion-gui-v1.1.0-win64.exe`
- 大小：46,848,000 字节
- SHA-256：`516f4af83fd521cc9afe378297cd6795ebfac18f7ab13d3707a8c013ed36bd3e`（已更新 `build/gui/SHA256SUMS.txt` 并经 `sha256sum -c` 验证通过）
- PE 版本信息：`FileVersion = 1.1.0.0`、`ProductVersion = 1.1.0.0`、`CompanyName = GoldJohnKing`、`ProductName = Z8 ModFusion`

独立隔离自检：在 Windows 本地新建临时目录 `%TEMP%\z8-v110-verify`，只复制 `z8-modfusion-gui-v1.1.0-win64.exe` 与原厂 `Z_8_0311.bin`，通过 PowerShell 脚本以 `Start-Process -Wait -PassThru` 运行 `.\z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle .\verify-report.txt --stock .\Z_8_0311.bin`。实测耗时 8.11 秒，退出码 0，exe 所在目录没有残留 `out` 文件夹，验收结束后 `%TEMP%\z8-v110-verify` 已完整删除。完整自检报告如下：

```text
资源: PASS (C:\Users\GoldJohnKing\AppData\Local\Temp\onefile_8488_712920_XoTxqibvkNk\z8aio_gui_data)
界面: PASS
z8cardwav: PASS
生成: PASS (2d596688ac79036ac9a8a0149fce9d8e9017b8a28282cb797c7d1078ec7a5b8c)
argv0: C:\Users\GOLDJO~1\AppData\Local\Temp\z8-v110-verify\z8-modfusion-gui-v1.1.0-win64.exe
out: C:\Users\GoldJohnKing\AppData\Local\Temp\z8-v110-verify\out
```

报告确认四项全部通过：18 个白名单数据文件与 `device_verified: true` 清单解析正常，主窗口装配与图标加载正常，`z8cardwav` 及其 `resources/input.json` 读取正常，真实生成的升级包 SHA-256 等于 05.01.p1 冻结值 `2d596688ac79036ac9a8a0149fce9d8e9017b8a28282cb797c7d1078ec7a5b8c`，且临时输出目录存在空的 `FENESTRA` 目录。剩余发布前人工项为 Windows 真实桌面双击交互验收。
