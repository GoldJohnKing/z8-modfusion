# 配套工具内嵌设计（Nikon Slot Manager 与 LUT → NP3）

日期：2026-12-14

状态：已批准（2026-12-14 用户批准界面布局 U1、本机缓存目录同步方案、无许可嵌入策略与只读旧文件替换约定）

分支：main

关联文档：`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`、`docs/superpowers/specs/2026-12-12-gui-help-redesign-design.md`、`docs/superpowers/specs/2026-12-14-custom-pcnnp-models-design.md`、`docs/analysis/gui-exe-build.md`、`docs/release-assets.md`

## 1 意图与背景

用户在相机刷入 Z8 ModFusion 固件后，还会反复处理存储卡上的滤镜槽和自定义 LUT。目前用户必须分别访问 GitHub Pages 或自行下载上游单文件网页，查找与保存都不方便。

本轮把 YCX81/nikon-slot-manager（滤镜槽管理工具）和 YCX81/lut-to-np3（LUT 转 NP3 配方工具）离线内嵌进 Windows 图形界面程序，让用户在一个入口里完成固件生成与日常滤镜配置。后续还计划加入面向存储卡 `CUSTOM_SOUND` 目录的「快门声剪辑工具」，本轮不实现该功能，但界面结构、工具注册表与窗口管理要提前预留扩展位，避免后续重构主窗口。

## 2 目标、非目标与反目标

### 目标

1. 将 `YCX81/nikon-slot-manager` 与 `YCX81/lut-to-np3` 作为 git 子模块接入 `refs/`，在构建期校验两份单文件 HTML 的大小与 SHA-256，并随 Nuitka 单文件 exe 离线分发（MIT 许可按既有 `LICENSE_SOURCES` 规则校验存在与源一致）。
2. 保持主窗口 648 像素固定宽度，在头部下方新增「固件生成 | 配套工具」双模式切换栏（布局方案 U1），完整保留现有两步固件生成向导。
3. 在「配套工具」页以数据驱动的卡片列表展示两个网页工具，并在固件生成成功后的结果卡片增加「前往配套工具」快捷按钮。
4. 用户点击「打开工具」时，按需将对应 HTML 文件按 SHA-256 同步到固定本机缓存目录 `%LOCALAPPDATA%\Z8ModFusion\tools\`，再交由系统默认浏览器打开。
5. 预留原生 Qt 窗口类型的工具注册机制，后续新增「快门声剪辑工具」时只需追加一条配置与独立编辑对话框，不改动主窗口骨架。
6. 更新帮助窗口「组件与许可」页与「使用步骤」页，更新 `--verify-bundle` 自检、自动化测试与相关说明文档。

### 非目标

1. 不改动固件生成逻辑、补丁格式、120 组合校验表、`release-manifest.json`、冻结哈希或命令行套件 `z8-modfusion-kit`。
2. 不引入 QtWebEngine、WebView2、pywebview 或任何新的第三方 Python 依赖，不启动本地 HTTP 服务，不强制指定特定浏览器。
3. 不修改两份上游 HTML 的内容，保持上游原始字节原样分发。
4. 不实现网页工具与固件生成向导之间的自动数据传递（例如自动将导出的 `.NP3` 写入 `out` 目录）。
5. 不在本轮实现快门声剪辑工具，也不创建 GitHub Release、git tag 或变更固件版本号。

### 反目标

1. 把需要 1020 到 1280 像素宽度的两份网页工具强行塞进 648 像素主窗口内显示。
2. 在程序启动阶段未经用户点击就往 `%LOCALAPPDATA%` 静默写出 12.4 MB 缓存文件。
3. 在测试或 `--verify-bundle` 自检中污染当前用户的真实 `%LOCALAPPDATA%` 目录。
4. 把未声明开源协议的 `YCX81/lut-to-np3` 错误标注为 MIT 或其他许可证。
5. 将两份大体积 HTML 文件直接提交进本仓库 git 历史（只通过 `refs/` 子模块引用）。

## 3 约束

1. 技术栈限定为已锁定的 `PySide6-Essentials==6.12.1`（Qt Widgets 与 QSS）和 Nuitka 单文件打包。程序继续禁用 Qt TLS 插件，全程不发起网络请求。
2. 体积影响：`Nikon-Slot-Manager.html` 原始 507,419 字节（压缩后约 0.14 MB），`LUT-to-NP3.html` 原始 11,938,038 字节（压缩后约 7.7 MB）。单文件 exe 体积预计从约 46.8 MB 增至约 54.7 MB。两个文件全部触发同步后，本机缓存目录共占约 12.4 MB。
3. 上游固定版本与期望校验值（均为本次调研实测核验结果）：
   - 子模块 `refs/nikon-slot-manager`（`https://github.com/YCX81/nikon-slot-manager.git`），固定提交 `c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b`（含 8 语言支持）。
     - `Nikon-Slot-Manager.html`：507,419 字节，SHA-256 `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07`。
     - `LICENSE`：1,062 字节（留档 SHA-256 `e8266762d2086fede045ec781dd827f4d9f0ff7c7cd3e819613a8bb673275518`）。构建期与既有 12 份许可一致，通过 `LICENSE_SOURCES` 校验文件存在且与子模块源文件逐字节一致，不额外维护单份许可的固定哈希常量（设计决策）。
   - 子模块 `refs/lut-to-np3`（`https://github.com/YCX81/lut-to-np3.git`），固定提交 `1c9efdca1eb596d38611e7e1428cc2de9b9905ba`（含 8 语言支持）。
     - `LUT-to-NP3.html`：11,938,038 字节，SHA-256 `09366200cd875f633b4f447ce10196eb3838c644c093adef179a53723c74822b`。
4. 许可与合规处理（用户已确认）：
   - `YCX81/nikon-slot-manager` 为 MIT 许可证（版权归 YCX81，2026），文件内嵌 6 份第三方 MIT 许可区块。将其 `LICENSE` 纳入 `LICENSE_SOURCES` 随程序内嵌并在帮助窗口展示。
   - `YCX81/lut-to-np3` 仓库没有 `LICENSE` 文件，项目自身代码未声明许可（仅内嵌 6 份第三方 MIT 许可与 39 套 MIT 预设）。按用户决定，采用与 `expeed7-models` 相同的无许可嵌入方式：帮助窗口保留组件署名、说明与仓库链接，许可按钮留空，同时在 `README.md` 与 `docs/release-assets.md` 中如实注明未声明许可。
5. 构建环境约束沿用既有规范：Windows 侧使用 `uv` 与 MSVC 构建，`scripts/build_gui_exe.ps1` 通过白名单暂存与打包后逐文件哈希核验保证不漏打数据文件。

## 4 方案选择与权衡

### 4.1 运行承载方式对比

1. 方案 A（已选定）：内嵌 HTML，点击时按哈希同步到 `%LOCALAPPDATA%\Z8ModFusion\tools\`，再由系统默认浏览器打开本地 `file://` 文件。
   - 优点：零新增依赖，零后台线程，零端口监听。关闭主程序后，浏览器里已打开的工具依然可以继续操作、手动刷新并保留 `localStorage` 语言偏好。两份上游 HTML 均原生支持 Chrome 与 Edge 下的 `file://` 运行（含直写存储卡接口 `showDirectoryPicker` 与内联 Blob Worker）。
   - 代价：用户点击打开后会在 `%LOCALAPPDATA%` 占用最多约 12.4 MB 缓存。无法通过 URL 强加 `?lang=zh`（依赖浏览器系统语言自动识别，或由用户在页面右上角切换）。若默认浏览器为 Firefox，滤镜槽工具会自动降级为只读加导出 ZIP（界面卡片中提前说明）。
2. 方案 B（未采纳）：直接用默认浏览器打开 Nuitka 解压临时目录 `%TEMP%\onefile_*\z8aio_gui_data\tools\` 中的 HTML。
   - 未采纳原因：主程序退出后 Nuitka 会清理临时目录，用户刷新页面会报文件不存在，且每次重启临时路径都变化，导致浏览器保存的语言偏好丢失。
3. 方案 C（未采纳）：内置 Python 标准库本机回环 HTTP 服务（`127.0.0.1`），配合默认浏览器或 Edge `--app` 独立窗口打开。
   - 未采纳原因：引入额外后台服务线程，且主程序关闭后刷新页面同样断连。相比之下，固定本机缓存目录加默认浏览器更轻量且生命周期更友好。
4. 方案 D（未采纳）：进程内嵌入 `QtWebEngine` 或 `WebView2`。
   - 未采纳原因：`QtWebEngine` 会使单文件 exe 从 46.8 MB 增至约 140 MB 以上且 `showDirectoryPicker` 支持不稳定。`WebView2` 绑定会破坏最小依赖约束并增加 Nuitka 打包复杂度。

### 4.2 主窗口界面入口布局对比

1. 方案 U1（已选定）：保持主窗口 648 像素固定宽度，在头部下方增加「固件生成 | 配套工具」双模式分段切换栏。
   - 优点：固件生成页维持原有 648 像素布局和交互零改动。配套工具入口处于首屏显眼位置，刷完固件后日常打开即可直达。工具卡片采用数据驱动列表，未来加入快门声剪辑工具只需追加一项并弹出独立 Qt 对话框。
   - 代价：窗口顶部增加一行约 42 像素的切换栏，整体高度略微增加。
2. 方案 U2（未采纳）：采用与帮助窗口相同的左侧导航栏，窗口加宽至 840 像素。
   - 未采纳原因：主窗口体积明显变大，本轮只有两项导航时左侧栏留白过多，且原有按 648 像素调校的向导卡片比例需要重做。
3. 方案 U3（未采纳）：主窗口保持原样，仅在右上角新增图标按钮弹出独立的工具箱窗口。
   - 未采纳原因：入口过于隐蔽，高频使用配套工具时每次都多一次点击。

## 5 架构与模块设计

### 5.1 工具注册表与资源清单（单一来源）

新建模块 `src/z8aio_gui/companion_tools.py`（纯标准库，不依赖 Qt，类似 `controller.py` 与 `model_catalog.py`），作为配套工具元数据、缓存路径解析与哈希同步的单一来源。

定义不可变数据结构 `CompanionToolSpec`：

- `key: str`：唯一标识，本轮为 `"slot_manager"` 与 `"lut_to_np3"`。
- `title: str`：卡片标题。
- `kind: Literal["html", "native"]`：承载类型。本轮两项均为 `"html"`，`"native"` 为未来快门声剪辑工具预留。
- `badges: tuple[tuple[str, str], ...]`：标签列表，每项为 `(文案, 样式类)`，样式类为 `"accent"` 或 `"neutral"`。
- `description: str`：核心用途说明。
- `note: str`：底部辅助提示（例如浏览器兼容提示或文件衔接提示）。
- `action_label: str`：卡片右侧按钮文案（网页工具为 `"打开工具"`，未来原生工具可为 `"打开窗口"`）。
- `source_rel: str | None`：仓库内相对路径（供 `build_gui_data.py` 读取）。
- `staged_name: str | None`：数据目录 `tools/` 下的文件名与本机缓存文件名。
- `expected_size: int | None`：期望字节数。
- `expected_sha256: str | None`：期望 SHA-256。

本轮 `COMPANION_TOOLS` 注册两项（按顺序展示）：

| 项 | key | 标题 | 标签 | staged_name |
|---|---|---|---|---|
| 1 | `slot_manager` | `滤镜槽管理（Nikon Slot Manager）` | `离线`、`FENESTRA` | `Nikon-Slot-Manager.html` |
| 2 | `lut_to_np3` | `LUT 转 NP3 工具（LUT → NP3）` | `离线`、`导出 .NP3` | `LUT-to-NP3.html` |

同步扩展以下既有清单：

1. `src/z8aio_gui/__init__.py`：`LICENSE_SOURCES` 增加 `("refs/nikon-slot-manager/LICENSE", "nikon-slot-manager-LICENSE")`，随程序内嵌的许可文本从 12 份增至 13 份。
2. `src/z8aio_gui/resources.py`：`Resources` 增加字段 `tools_dir: Path`（指向 `root / "tools"`）。`load_resources()` 校验 `COMPANION_TOOLS` 中所有 `kind == "html"` 条目对应的 `tools_dir / spec.staged_name` 均为存在的文件，缺失时抛出 `ResourceError`。
3. 为保持 `resources.py` 与旧测试向后兼容，`Resources.tools_dir` 不提供静默空目录回落，测试夹具需补齐两份假 HTML 文件（与现有 `FONT_FILES`、`MODEL_FILES` 校验严格度一致）。

### 5.2 按需哈希同步与默认浏览器打开

`src/z8aio_gui/companion_tools.py` 提供以下纯 Python 函数：

1. `default_tools_cache_dir() -> Path`：
   - Windows（`sys.platform == "win32"`）：优先取 `os.environ.get("LOCALAPPDATA")`，若有效则返回 `Path(local_app_data) / "Z8ModFusion" / "tools"`。否则回落 `Path.home() / "AppData" / "Local" / "Z8ModFusion" / "tools"`。
   - 非 Windows（WSL 开发与测试环境）：优先取 `os.environ.get("XDG_CACHE_HOME")`，否则取 `Path.home() / ".cache"`，拼出 `Z8ModFusion/tools`。
2. `sync_html_tool(src_path: Path, cache_dir: Path, staged_name: str) -> Path`：
   - 仅在用户点击对应工具的「打开工具」按钮时触发，启动程序时不主动写入。
   - 安全校验：
     - `src_path` 必须是普通文件，否则抛出 `CompanionToolError`。
     - 若 `cache_dir` 本身或其上级已存在节点为符号链接，或 `cache_dir` 是同名普通文件，拒绝写入并抛出 `CompanionToolError`。
     - 目标文件 `dst_path = cache_dir / staged_name` 若已存在且为符号链接或目录，拒绝覆盖并抛出 `CompanionToolError`。
   - 哈希比对与跳过：计算源文件的大小和 SHA-256（与 `z8aio.release.sha256_file` 一致，按流式分块读取）。若 `dst_path` 已是普通文件、大小与源文件相同且 SHA-256 一致，则直接返回 `dst_path`，不做任何磁盘写入。
   - 原子写入与读回校验：
     - 确保 `cache_dir.mkdir(parents=True, exist_ok=True)`。
     - 先将源文件复制到同目录临时文件（例如 `.{staged_name}.{pid}.{nonce}.tmp`），再计算临时文件 SHA-256，确认与源文件一致。
     - 若 `dst_path` 已存在且带有只读属性，先在已确认其不是符号链接和目录联接的前提下清除只读属性（`os.chmod(dst_path, stat.S_IWRITE | stat.S_IREAD)`，仅在权限允许时执行），再调用 `os.replace(tmp_path, dst_path)` 完成原子替换。
     - 若复制、校验或替换中任意一步抛出 `OSError` 或哈希不符，在 `finally` 中尽力清理临时文件，并将错误包装为包含可读中文说明的 `CompanionToolError` 抛出。
   - 说明（设计决策）：运行期同步以「目标文件与内嵌源文件字节一致」为判据，而不是在 `sync_html_tool` 内部硬编码上游 SHA-256。上游固定哈希校验放在构建期（`build_gui_data.py`）和打包自检期（`--verify-bundle`）执行。这样既保证发布包里的 HTML 严格防篡改，又让单元测试可以用小型假 HTML 快速测试全部同步分支。

3. 打开方式与异步执行：
   - 同步 11.9 MB 的 `LUT-to-NP3.html` 在机械硬盘或杀毒实时扫描下可能需要数百毫秒到一两秒。点击「打开工具」后，复用 `App` 现有的 `_Worker(QThread)` 在后台线程执行 `sync_html_tool`，期间仅禁用被点击卡片的按钮并将按钮文案改为「正在准备…」，避免卡住界面。
   - 后台完成后在主线程调用 `QDesktopServices.openUrl(QUrl.fromLocalFile(str(target_path.resolve())))` 打开系统默认浏览器。若返回 `False`，弹出 `QMessageBox.warning` 告知无法拉起默认浏览器，并给出已同步好的本地文件路径供用户手动打开。
   - 若同步抛出 `CompanionToolError`（例如磁盘空间不足、目标被锁定或权限拒绝），弹出 `QMessageBox.warning` 提示具体原因，并恢复按钮状态。
   - 为便于单元测试，`App.__init__` 接受可选参数 `tools_cache_dir: Path | None = None` 与可覆盖的浏览器打开钩子（或沿用现有 `open_github` 的可替换方法模式 `_open_local_url(path: Path) -> bool`）。

### 5.3 主窗口界面设计与交互细节（U1）

1. 顶部双模式切换栏（`ModeSwitcher`）：
   - 位于主窗口头部下方（头部与切换栏间距 16 像素，切换栏与下方页面间距 18 像素），宽度撑满内容区（600 像素），保持 `WINDOW_WIDTH = 648` 不变。
   - 两个等宽按钮：「固件生成」（索引 0，启动默认选中）与「配套工具」（索引 1，右侧带胶囊计数徽标显示当前注册工具数量，本轮为 `2`）。
   - 外观采用现有 `Palette` 语义色：容器底色用 `rail` 加 `border` 边框，圆角 8 像素，内边距 4 像素。选中项用 `panel` 底色与 `text` 粗体文字，圆角 6 像素。未选中项透明底色配 `secondary` 文字。切换浅色与深色主题时自动更新，不新增过多色值（如有需要最多在 `Palette` 复用 `rail`、`panel`、`accent_soft`）。
   - 下方内容区改由外层 `Pages(QStackedWidget)`（记作 `_mode_pages`）承载两个顶层页：页 0 为现有固件生成向导容器（含 `StepIndicator` 与原有两步 `_pages`），页 1 为 `CompanionToolsView`（配套工具页）。
   - 切换模式时自动调用 `self._relayout()`，由于 `Pages` 按当前页计算高度，主窗口高度会随内容平滑增减，且不移动窗口位置。

2. 模式切换与后台任务交互规则：
   - 允许用户在固件校验或生成期间随时切换到「配套工具」页，固件后台任务继续运行不受干扰。
   - 若固件生成在后台完成（成功或失败）时用户正停留在「配套工具」页，程序自动切回「固件生成」页后再刷新结果卡片并弹出完成提示，确保用户能立即看到生成结果与哈希信息。
   - 关闭窗口保护（`closeEvent`）沿用现有规则：仅当固件正在生成（`self._generating` 为真）时弹确认框。若仅有配套工具同步线程正在跑，等待其自然结束再退出，不弹固件生成确认框。
   - 拖放限制：`_accepts_drop()` 增加前提条件「当前处于固件生成模式」。停留在「配套工具」页时拒绝文件拖放，避免用户把 `.cube` 或 `.NP3` 误拖进主窗口触发原厂固件哈希校验。

3. 「配套工具」页卡片内容：
   - 按 `COMPANION_TOOLS` 顺序渲染卡片列表（每张卡片沿用 `Card` 圆角面板风格，卡片间距 12 像素）：
     - 滤镜槽管理（Nikon Slot Manager）
       - 标签：`离线`、`FENESTRA`
       - 说明：`直接读写存储卡 FENESTRA 目录中的 C-10 到 C-64 扩展优化校准槽，内置 39 套胶片预设，支持批量导入 .NP3 与 .cube。`
       - 辅助提示：`直写存储卡建议使用 Edge 或 Chrome，Firefox 下自动转为导出 ZIP。`
       - 按钮：`打开工具`（主按钮样式 `primary`）
     - LUT 转 NP3 工具（LUT → NP3）
       - 标签：`离线`、`导出 .NP3`
       - 说明：`将 .cube 3D LUT 转换为尼康云创 .NP3 配方，支持照片与 RAW 实时效果对比、双 LUT 混调和机内参数微调。`
       - 辅助提示：`导出的 .NP3 文件可直接拖入上方「滤镜槽管理」写入存储卡。`
       - 按钮：`打开工具`（主按钮样式 `primary`）
   - 卡片列表下方放置一条圆角提示条（说明文字颜色为 `secondary`）：
     `配套工具均已离线内嵌在程序内，首次点击打开时会同步到本机缓存目录并在默认浏览器中打开。关闭本程序后，浏览器里已打开的工具仍可继续使用和刷新。`

4. 固件生成成功卡片的快捷跳转：
   - 第 2 步结果卡片的操作按钮行（现有「打开输出文件夹」与「复制哈希」）在生成成功（`kind == "ok"`）时增加第三个普通按钮「前往配套工具」，生成失败时隐藏。点击后将顶部模式切换栏切到「配套工具」。

5. 未来「快门声剪辑工具」预留扩展点：
   - `CompanionToolSpec.kind == "native"` 预留给后续内置 Qt 工具。
   - `App` 维护原生工具分发回调表（`self._native_tool_handlers: dict[str, Callable[[], None]]`）与已打开子窗口引用表。后续实现快门声剪辑工具时，只需：
     1. 在 `COMPANION_TOOLS` 追加一条 `kind="native"` 配置（标题「快门声剪辑工具」、标签 `内置窗口` 与 `CUSTOM_SOUND`、按钮「打开窗口」）。
     2. 在分发表中注册打开独立可调尺寸 `QDialog` 的方法（沿用 `HelpWindow` 的单实例前置、随主题换色、随主窗口关闭的生命周期模式）。
   - 顶部「配套工具」徽标计数、卡片渲染和主窗口布局均自动适配，无需修改主窗口结构。

### 5.4 帮助窗口与文档更新

1. `src/z8aio_gui/help_window.py`：
   - `COMPONENTS` 列表新增 2 项（总数由 9 增至 11）：
     - `nikon_slot_manager`：名称 `Nikon Slot Manager`，说明 `存储卡 FENESTRA 滤镜槽管理工具（YCX81）`，链接 `仓库 -> https://github.com/YCX81/nikon-slot-manager`，许可 `(LicenseDoc(label="MIT", resource_key="nikon-slot-manager-LICENSE"),)`。
     - `lut_to_np3`：名称 `LUT → NP3`，说明 `离线 .cube LUT 转尼康 .NP3 配方工具（YCX81）`，链接 `仓库 -> https://github.com/YCX81/lut-to-np3`，许可 `()`（与 `expeed7-models` 一致，不提供许可弹窗按钮）。
   - 「使用步骤」页补充一条简短说明，提示刷机完成后可在顶部切到「配套工具」管理存储卡滤镜槽与转换 LUT。
2. 仓库文档同步：
   - `README.md`：在功能/使用说明和许可段落中补充两个配套工具的内嵌说明，并如实说明 `nikon-slot-manager` 为 MIT 许可、`lut-to-np3` 未声明许可（与 `expeed7-models` 的说明方式一致）。
   - `docs/release-assets.md`：更新图形界面程序自带文件清单、数据目录白名单文件数（36 增至 39）与许可表格。
   - `docs/release-user-guide.md`：补充「配套工具」页的使用说明、缓存目录位置以及 Edge / Chrome 直写存储卡说明。

## 6 构建、打包与自检链路

1. Git 子模块：
   - 在 `.gitmodules` 中新增 `refs/nikon-slot-manager` 与 `refs/lut-to-np3`，分别固定到第 3 节记录的提交哈希。
2. `scripts/build_gui_data.py`：
   - 新增工具校验与拷贝逻辑，从 `companion_tools.COMPANION_TOOLS` 读取 `source_rel`、`staged_name`、`expected_size`、`expected_sha256`（单一来源，不重复硬编码）。
   - `build_data()` 校验两份 HTML 文件存在且大小与 SHA-256 均匹配期望值，然后复制到 `<out>/tools/`。同时因 `LICENSE_SOURCES` 已含 `nikon-slot-manager-LICENSE`，许可目录自动多出一份文件。
   - `prepare_nuitka_stage()` 核验 `<data_dir>/tools/*.html` 与期望哈希和仓库子模块源文件逐字节一致，并将 `tools/<name>` 加入 `staged_data_files`。白名单文件总数由 36 增至 39（新增 2 份 HTML 与 1 份 MIT 许可）。
3. `scripts/build_gui_exe.ps1`：
   - 保留现有 `--include-data-dir=<stage>\z8aio_gui_data=z8aio_gui_data` 与第 4.5 节逐文件 SHA-256 核验。同时参考 `models\*.BIN` 的防漏打先例，显式追加 `--include-data-files=<stage>\z8aio_gui_data\tools\*.html=z8aio_gui_data/tools/`，双重防止 Nuitka 静默忽略 HTML 文件。
4. `src/z8aio_gui/__main__.py`（`--verify-bundle`，设计决策）：
   - 与内嵌字体和修改版模型保持同一分层策略：上游固定大小与 SHA-256 在 `scripts/build_gui_data.py` 和 `scripts/build_gui_exe.ps1` 第 4.5 节强制核验。2026-12-15 起模型说明卡片只显示文字，对比图不再打包。
   - `--verify-bundle` 在源码模式与编译模式下均校验 `resources.tools_dir` 下每份 HTML 存在且内容非空，校验主窗口切换栏与配套工具卡片数量与 `COMPANION_TOOLS` 一致，并在独立临时目录里试跑 `sync_html_tool(..., boundary_root=scratch)` 确认写入文件与源文件 SHA-256 一致（结束后清理临时目录，不触碰真实 `%LOCALAPPDATA%`）。
   - 当处于 Nuitka 编译态（`"__compiled__" in globals()`）时，`--verify-bundle` 额外逐项核验两份 HTML 的字节数和 SHA-256 严格等于 `COMPANION_TOOLS` 的上游期望值。这样既对最终分发的 exe 做端到端防篡改自检，又保证源码态的 `test_entry_runs_as_top_level_script` 等子进程测试继续使用轻量假数据、不依赖 12.4 MB 子模块文件。

## 7 验证与测试计划

1. 新增 `tests/test_gui_companion_tools.py`：
   - 覆盖 `COMPANION_TOOLS` 元数据完整性与 `default_tools_cache_dir()` 跨平台回落逻辑。
   - 覆盖 `sync_html_tool()`：首次复制、命中哈希跳过不重写、目标损坏或旧版被原子覆盖、只读旧文件先清除只读属性再替换、自有目录层级为符号链接或目录联接时拒绝、基准目录之上存在符号链接时不误拦、不可写目录报可读错误且不残留 `.tmp` 文件。
2. 扩展 `tests/test_gui_data.py`：
   - 更新白名单文件总数（36 到 39）与许可总数（12 到 13）。
   - 覆盖工具 HTML 缺失、大小不符、哈希不符与暂存不一致报错。
   - 断言 `scripts/build_gui_exe.ps1` 显式包含 `tools\*.html`。
3. 扩展 `tests/test_gui_app.py`（PySide6 offscreen 平台）：
   - 测试「固件生成 | 配套工具」模式切换、窗口高度重排、浅色与深色主题同步。
   - 测试处于「配套工具」页时拒绝拖放固件。后台生成进行中切到「配套工具」再完成时自动切回并展示结果。
   - 测试点击「打开工具」通过后台线程同步到注入的临时缓存目录并调用注入的浏览器打开钩子，按钮进入准备态并正常恢复。测试同步失败和打开浏览器失败的警告弹窗。
   - 测试第 2 步成功卡片显示「前往配套工具」按钮并能跳转，失败卡片隐藏该按钮。
   - 测试帮助窗口组件列表包含 11 个组件（`Nikon Slot Manager` 可打开 MIT 许可弹窗，`LUT → NP3` 无许可按钮）。
   - 测试 `--verify-bundle` 校验内嵌 HTML 工具与缓存同步流程。
4. Windows 侧端到端验证（待实施后在 Windows Host 执行）：
   - 跑通 `build_gui_data.py` 与 `build_gui_exe.ps1`，核对打包后 exe 体积与 39 个数据文件逐项哈希。
   - 执行 `exe --verify-bundle` 并人工启动 exe，在浅色与深色主题下验证点击两张工具卡片后确实写入 `%LOCALAPPDATA%\Z8ModFusion\tools\` 并在默认浏览器正常打开离线运行。

## 8 留给实施者的决定

以下细节不改变用户可见行为与架构边界，由实施阶段按现有代码风格自行敲定：

1. `ModeSwitcher` 与 `CompanionToolsView` 是放在新建模块还是放入 `src/z8aio_gui/widgets.py`，按代码行数与职责清晰度决定。
2. 卡片内边距、徽标字号与按钮最小宽度等像素微调，按 `src/z8aio_gui/theme.py` 的字号体系与既有卡片风格保持一致。
3. 缓存目录临时文件命名中的防碰撞后缀实现（如 `os.getpid()` 加随机短串或 `tempfile.NamedTemporaryFile(dir=cache_dir, delete=False)`）。
4. 是否在 `sync_html_tool` 成功后清理历史遗留的同名 `.tmp` 残片。