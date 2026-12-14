# 配套工具内嵌（Nikon Slot Manager 与 LUT → NP3）实施计划

> 致执行者：请使用 superpowers:subagent-driven-development 或 superpowers:executing-plans 按任务顺序逐项推进。每步采用复选框跟踪，严格执行测试先行、最小实现、验证通过与按任务提交。每个任务提交后全量测试必须保持通过。

目标：将上游离线单文件工具 `YCX81/nikon-slot-manager` 与 `YCX81/lut-to-np3` 作为 git 子模块接入并随 Nuitka 单文件 exe 离线分发，在 648 像素主窗口落地 U1 双模式切换界面（预留未来快门声剪辑工具扩展位），点击时按 SHA-256 同步至 `%LOCALAPPDATA%\Z8ModFusion\tools\` 后由系统默认浏览器打开。

架构：新增纯标准库模块 `src/z8aio_gui/companion_tools.py` 统一管理配套工具注册表、缓存目录路径解析与安全原子同步。`src/z8aio_gui/__init__.py`、`src/z8aio_gui/resources.py`、`scripts/build_gui_data.py` 与 `scripts/build_gui_exe.ps1` 共享同一注册表完成构建期校验和 Nuitka 打包。界面层在 `theme.py`、`widgets.py`、`app.py`、`help_window.py` 中实现顶部「固件生成 | 配套工具」切换栏、数据驱动卡片列表、后台线程同步启动、结果页快捷跳转及许可展示。

技术栈：Python 3.12+（`uv` 管理）、`PySide6-Essentials==6.12.1`、pytest（Qt 用例使用 `QT_QPA_PLATFORM=offscreen` 与 `tools-src/gui-build` 环境）、ruff、Nuitka（Windows 构建）。

设计文档：`docs/superpowers/specs/2026-12-14-companion-tools-embed-design.md`

## 全局约束

- Python 依赖、测试与检查均通过 `uv run` 执行（Qt 界面测试使用 `QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest`），不新增任何第三方依赖。
- 两个上游仓库仅通过 `refs/` 下的 git 子模块引用，禁止把上游 HTML 文件提交进本仓库 git 历史。
- 上游固定提交与期望校验值：
  - `refs/nikon-slot-manager`：`https://github.com/YCX81/nikon-slot-manager.git`，提交 `c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b`，`Nikon-Slot-Manager.html` 大小 `507419` 字节、SHA-256 `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07`。
  - `refs/lut-to-np3`：`https://github.com/YCX81/lut-to-np3.git`，提交 `1c9efdca1eb596d38611e7e1428cc2de9b9905ba`，`LUT-to-NP3.html` 大小 `11938038` 字节、SHA-256 `09366200cd875f633b4f447ce10196eb3838c644c093adef179a53723c74822b`。
- 许可要求：`refs/nikon-slot-manager/LICENSE` 加入 `LICENSE_SOURCES` 暂存为 `nikon-slot-manager-LICENSE`（许可总数 12 增至 13）。`YCX81/lut-to-np3` 保持无许可嵌入（`licenses=()`，与 `expeed7-models` 一致），严禁标注为 MIT 或其他未声明许可。
- 主窗口保持固定宽 648 像素，继续保留原有 `self._pages` 作为固件生成两步向导栈，不改动固件补丁格式、冻结哈希、`release-manifest.json` 和命令行套件。
- 界面文案与文档遵循平实中文，无破折号，无装饰性加粗，不使用分号连接中文句子。

## 重点审查风险（Review Focus）

1. 用户点击「打开工具」后在同步线程结束前关闭主窗口：后台线程必须安全结束，不得弹出「正在生成固件」确认框，也不得在窗口关闭后再打开浏览器或弹出错误框（由 Task 4 用例验证）。
2. 用户连点同一张卡片的「打开工具」按钮，或同时触发两张不同卡片的同步：同一工具必须防重入避免并发写同一缓存文件，不同工具可独立完成并各自恢复按钮状态（由 Task 4 用例验证）。
3. 缓存目录中旧版 HTML 带有只读属性，且新版程序携带更新后的 HTML：必须在确认目标非符号链接和目录联接后清除只读属性并完成原子替换，失败时不得残留 `.tmp` 临时文件（由 Task 1 用例验证）。
4. 用户在「配套工具」页拖入 `.cube` 或 `.NP3` 文件，或在固件后台生成期间切到「配套工具」页直至生成结束：配套工具页必须拒绝文件拖放，生成完成时必须自动切回「固件生成」页并正常显示结果卡片与完成弹窗（由 Task 4 用例验证）。
5. 用户的 `%LOCALAPPDATA%` 或测试环境的 `/tmp` 本身位于符号链接路径之下，同时应用自有子目录层级存在符号链接或 NTFS 目录联接：安全校验不能误拦基准目录之上的系统链接，同时必须拦截自有层级内的符号链接与目录联接（由 Task 1 用例验证）。

---

### Task 1：接入上游子模块并实现 `companion_tools.py` 注册表与安全同步

文件：
- 修改：`.gitmodules`（新增 `refs/nikon-slot-manager` 与 `refs/lut-to-np3`）
- 新建：`src/z8aio_gui/companion_tools.py`
- 测试：`tests/test_gui_companion_tools.py`

接口：
- 消费：`z8aio.release.sha256_file`
- 产出：
  - `CompanionToolError(RuntimeError)`
  - `CompanionToolSpec(key: str, title: str, kind: Literal["html", "native"], badges: tuple[tuple[str, str], ...], description: str, note: str, action_label: str, source_rel: str | None = None, staged_name: str | None = None, expected_size: int | None = None, expected_sha256: str | None = None)`
  - `COMPANION_TOOLS: tuple[CompanionToolSpec, ...]`（顺序：`slot_manager`、`lut_to_np3`）
  - `HTML_TOOL_SPECS: tuple[CompanionToolSpec, ...]`
  - `HTML_TOOL_FILES: tuple[str, ...]`（`("Nikon-Slot-Manager.html", "LUT-to-NP3.html")`）
  - `get_tool_spec(key: str) -> CompanionToolSpec`
  - `default_tools_cache_root() -> Path`
  - `default_tools_cache_dir() -> Path`
  - `sync_html_tool(src_path: Path, cache_dir: Path, staged_name: str, *, boundary_root: Path | None = None) -> Path`

- [ ] Step 1：添加并固定两个上游 git 子模块。

运行以下命令添加子模块并检出设计文档固定的提交哈希：

```bash
git submodule add https://github.com/YCX81/nikon-slot-manager.git refs/nikon-slot-manager
git -C refs/nikon-slot-manager checkout c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b
git submodule add https://github.com/YCX81/lut-to-np3.git refs/lut-to-np3
git -C refs/lut-to-np3 checkout 1c9efdca1eb596d38611e7e1428cc2de9b9905ba
```

校验两份 HTML 与 MIT 许可的字节数和 SHA-256 与全局约束完全一致。

- [ ] Step 2：在 `tests/test_gui_companion_tools.py` 编写失败测试。

覆盖以下用例与断言：
- `test_companion_tools_catalog_and_submodules_match_expected_hashes`：断言 `len(COMPANION_TOOLS) == 2`、`HTML_TOOL_FILES == ("Nikon-Slot-Manager.html", "LUT-to-NP3.html")`、`get_tool_spec("slot_manager").kind == "html"`、未知 key 抛 `KeyError`，且仓库 `refs/` 下两个真实 HTML 文件的大小和 SHA-256 严格匹配注册表。
- `test_default_tools_cache_dir_windows_and_posix`：通过 `monkeypatch` 分别模拟 `sys.platform == "win32"`（有和无 `LOCALAPPDATA`）与 `"linux"`（有和无 `XDG_CACHE_HOME`），断言返回 `<root>/Z8ModFusion/tools`。
- `test_sync_html_tool_copies_and_skips_unchanged`：首次同步后目标内容与源文件一致。修改目标 `mtime` 为旧时间后再同步一次，断言跳过写入且 `mtime` 保持不变。
- `test_sync_html_tool_replaces_outdated_corrupt_and_readonly_target`：目标内容被篡改或替换为旧版，且设只读权限 `0o444` 时，再次调用 `sync_html_tool` 能清除只读属性并替换为新版内容，目录中无 `.tmp` 残片。
- `test_sync_html_tool_rejects_reparse_links_within_boundary_only`：
  - `dst_path` 为符号链接时抛 `CompanionToolError` 且不改动链接目标。
  - `cache_dir` 或 `boundary_root / "Z8ModFusion"` 为符号链接时抛 `CompanionToolError`。
  - 通过 `monkeypatch` 模拟 `Path.is_junction` 对 `cache_dir` 返回 `True` 时，抛 `CompanionToolError`。
  - 当 `boundary_root` 位于一个符号链接目录之下（例如 `link_parent -> real_parent`，`boundary_root = link_parent / "base"`），而 `Z8ModFusion/tools` 是普通目录时，同步成功不误报。
- `test_sync_html_tool_rejects_bad_source_dir_target_and_cleans_tmp_on_replace_error`：源不存在、源是目录、`cache_dir` 是普通文件、`dst_path` 是目录、以及 `os.replace` 抛 `PermissionError` 时均抛 `CompanionToolError`，且最后一种情况不残留任何 `.tmp` 文件。

- [ ] Step 3：运行测试确认失败。

运行：`uv run pytest tests/test_gui_companion_tools.py -v`
预期：FAIL（`ModuleNotFoundError: No module named 'z8aio_gui.companion_tools'`）。

- [ ] Step 4：实现 `src/z8aio_gui/companion_tools.py`。

按接口块定义 `CompanionToolError`、`CompanionToolSpec`、`COMPANION_TOOLS`、`HTML_TOOL_SPECS`、`HTML_TOOL_FILES`、`get_tool_spec`、`default_tools_cache_root`、`default_tools_cache_dir`、`sync_html_tool`。

文案与数值严格采用设计文档 5.1 与 5.3.3 节：
- `slot_manager`：
  - `title="滤镜槽管理（Nikon Slot Manager）"`
  - `badges=(("离线", "accent"), ("FENESTRA", "neutral"))`
  - `description="直接读写存储卡 FENESTRA 目录中的 C-10 到 C-64 扩展优化校准槽，内置 39 套胶片预设，支持批量导入 .NP3 与 .cube。"`
  - `note="直写存储卡建议使用 Edge 或 Chrome，Firefox 下自动转为导出 ZIP。"`
  - `action_label="打开工具"`
- `lut_to_np3`：
  - `title="LUT 转 NP3 工具（LUT → NP3）"`
  - `badges=(("离线", "accent"), ("导出 .NP3", "neutral"))`
  - `description="将 .cube 3D LUT 转换为尼康云创 .NP3 配方，支持照片与 RAW 实时效果对比、双 LUT 混调和机内参数微调。"`
  - `note="导出的 .NP3 文件可直接拖入上方「滤镜槽管理」写入存储卡。"`
  - `action_label="打开工具"`

同步算法要点：
- 定义 `_is_reparse_link(path: Path) -> bool`，同时判定 `path.is_symlink()` 与 `bool(getattr(path, "is_junction", lambda: False)())`。
- 若传入 `boundary_root`，使用 `cache_dir.relative_to(boundary_root)` 逐级检查严格位于 `boundary_root` 之下的每个已存在节点（若 `cache_dir` 不在 `boundary_root` 之下则抛出 `CompanionToolError`）。若 `boundary_root is None`，仅检查 `cache_dir` 自身。随后检查 `dst_path`。
- 原子写入采用同目录隐藏临时文件 `.{staged_name}.{os.getpid()}.{secrets.token_hex(4)}.tmp`，复制后用 `sha256_file` 回读核对，若已存在只读 `dst_path` 则先 `os.chmod(dst_path, stat.S_IWRITE | stat.S_IREAD)` 再 `os.replace(tmp_path, dst_path)`，任何异常在清理临时文件后包装为 `CompanionToolError`。

- [ ] Step 5：运行测试与 lint 验证通过。

运行：`uv run pytest tests/test_gui_companion_tools.py -v && uv run ruff check src/z8aio_gui/companion_tools.py tests/test_gui_companion_tools.py`
预期：全部 PASS，ruff 无报错。

- [ ] Step 6：提交本任务改动。

```bash
git add -- .gitmodules refs/nikon-slot-manager refs/lut-to-np3 src/z8aio_gui/companion_tools.py tests/test_gui_companion_tools.py
git commit -m "feat(gui): add companion tools submodules, catalog, and hash-verified cache sync"
```

---

### Task 2：扩展许可清单、资源定位、构建与打包脚本，并同步帮助窗口组件许可

文件：
- 修改：`src/z8aio_gui/__init__.py`
- 修改：`src/z8aio_gui/resources.py`
- 修改：`src/z8aio_gui/help_window.py`（仅同步 `COMPONENTS`，保持 13 份许可与组件一一对应）
- 修改：`scripts/build_gui_data.py`
- 修改：`scripts/build_gui_exe.ps1`
- 测试：`tests/test_gui_data.py`、`tests/test_gui_app.py`（更新 `_fake_data()` 与许可数量断言）

接口：
- 消费：`z8aio_gui.companion_tools.HTML_TOOL_SPECS`、`HTML_TOOL_FILES`
- 产出：
  - `z8aio_gui.LICENSE_SOURCES`（13 项，新增 `("refs/nikon-slot-manager/LICENSE", "nikon-slot-manager-LICENSE")`）
  - `z8aio_gui.LICENSE_NAMES`（13 项）
  - `z8aio_gui.resources.Resources.tools_dir: Path`
  - `z8aio_gui.help_window.COMPONENTS`（11 项，含 `nikon_slot_manager` 与 `lut_to_np3`，共 15 个许可按钮）

- [ ] Step 1：在 `tests/test_gui_data.py` 与 `tests/test_gui_app.py` 更新并新增失败测试。

在 `tests/test_gui_data.py` 中：
- 夹具 `_fake_repo()` 增加写入 `refs/nikon-slot-manager/LICENSE` 与 `HTML_TOOL_SPECS` 对应假 HTML 文件，并同步更新脚本模块常量 `TOOL_EXPECTED` 替身以便测试。
- 更新 `LICENSE_SOURCES` 与 `STAGED_LICENSES` 夹具加入 `nikon-slot-manager-LICENSE`。
- 更新 `len(z8aio_gui.LICENSE_SOURCES) == 13` 与 `len(staged_data) == 39` 断言，校验 `tools/Nikon-Slot-Manager.html` 与 `tools/LUT-to-NP3.html` 均在 `out/tools/`、`res.tools_dir` 与 `staged_data` 中。
- 新增 `test_build_data_rejects_missing_or_corrupt_companion_tool`（覆盖缺失、字节数不符、哈希不符三种情况）。
- 新增 `test_prepare_stage_rejects_stale_or_missing_companion_tool`（覆盖数据目录缺失工具 HTML、数据目录哈希不符、数据目录与仓库源文件不一致）。
- 新增 `test_load_resources_fails_when_companion_tool_missing`。
- 扩展 `test_build_gui_exe_ps1_includes_model_bins_and_verifies_packed_data`（或新增独立测试），断言 `scripts/build_gui_exe.ps1` 包含 `--include-data-files=$stage\z8aio_gui_data\tools\*.html=z8aio_gui_data/tools/`。

在 `tests/test_gui_app.py` 中：
- 更新 `_fake_data()`：创建 `data / "tools"` 目录并为 `HTML_TOOL_FILES` 写入最小合法 UTF-8 HTML 占位内容（如 `<!doctype html><title>{name}</title>`）。
- 更新 `test_help_licenses_page_maps_components_and_reuses_single_license_dialog`：将许可按钮数断言从 `14` 更新为 `15`，断言 `nikon_slot_manager` 挂载 `nikon-slot-manager-LICENSE` 的 `MIT` 按钮、`lut_to_np3` 的 `licenses == ()` 并展示 `上游无 LICENSE`。

- [ ] Step 2：运行测试确认失败。

运行：
```bash
uv run pytest tests/test_gui_data.py -v
QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -k "help_licenses" -v
```
预期：FAIL。

- [ ] Step 3：更新 `src/z8aio_gui/__init__.py`、`src/z8aio_gui/resources.py`、`src/z8aio_gui/help_window.py`、`scripts/build_gui_data.py` 与 `scripts/build_gui_exe.ps1`。

- `src/z8aio_gui/__init__.py`：在 `LICENSE_SOURCES` 中追加 `("refs/nikon-slot-manager/LICENSE", "nikon-slot-manager-LICENSE")`，同步更新注释里的数量说明（13 份）。
- `src/z8aio_gui/resources.py`：导入 `HTML_TOOL_FILES`，在 `Resources` 新增 `tools_dir: Path`，在 `load_resources()` 中将 `*(tools_dir / name for name in HTML_TOOL_FILES)` 加入 `required` 并传入 `Resources(..., tools_dir=tools_dir)`。
- `src/z8aio_gui/help_window.py`：在 `COMPONENTS`（`models` 之后、`qt` 之前）新增 `nikon_slot_manager`（MIT 许可 `nikon-slot-manager-LICENSE`）与 `lut_to_np3`（`licenses=()`，与 `expeed7-models` 一致），署名与仓库链接按设计文档 5.4 节填写。
- `scripts/build_gui_data.py`：从 `z8aio_gui.companion_tools` 导入 `HTML_TOOL_FILES`、`HTML_TOOL_SPECS`，导出模块级映射 `TOOL_EXPECTED = {spec.staged_name: (spec.expected_size, spec.expected_sha256) for spec in HTML_TOOL_SPECS}`。在 `build_data()` 与 `prepare_nuitka_stage()` 中分别完成存在性、大小、SHA-256、与仓库源文件逐字节一致校验，并将 `tools/<name>` 写入输出目录与 `staged_data_files`（注释同步更新为 39 个白名单文件）。
- `scripts/build_gui_exe.ps1`：在 `--include-data-files=$stage\z8aio_gui_data\models\*.BIN=z8aio_gui_data/models/` 下一行追加 `"--include-data-files=$stage\z8aio_gui_data\tools\*.html=z8aio_gui_data/tools/",`（保持文件 UTF-8 BOM）。

- [ ] Step 4：运行全部受影响测试与 lint 验证通过。

运行：
```bash
uv run pytest tests/test_gui_data.py tests/test_gui_companion_tools.py -q
QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -q
uv run ruff check src/z8aio_gui scripts/build_gui_data.py tests/test_gui_data.py tests/test_gui_app.py
```
预期：全部 PASS，ruff 无报错。

- [ ] Step 5：提交本任务改动。

```bash
git add -- src/z8aio_gui/__init__.py src/z8aio_gui/resources.py src/z8aio_gui/help_window.py scripts/build_gui_data.py scripts/build_gui_exe.ps1 tests/test_gui_data.py tests/test_gui_app.py
git commit -m "feat(gui-data): bundle companion tool HTMLs, MIT license, and help component entries"
```

---

### Task 3：实现主题样式与 U1 核心界面控件（`ModeSwitcher` 与 `CompanionToolsView`）

文件：
- 修改：`src/z8aio_gui/theme.py`
- 修改：`src/z8aio_gui/widgets.py`
- 测试：`tests/test_gui_app.py`

接口：
- 消费：`z8aio_gui.companion_tools.CompanionToolSpec`、`z8aio_gui.theme.Palette`、`z8aio_gui.widgets.Card`
- 产出：
  - `ModeSwitcher(modes: Sequence[tuple[str, str, int | None]], palette: Palette, parent: QWidget | None = None)`
    - 信号：`mode_changed = Signal(str)`
    - 属性与方法：`current_mode -> str`、`set_mode(key: str) -> None`、`set_badge(key: str, count: int | None) -> None`、`set_palette(palette: Palette) -> None`、`button_for(key: str) -> QPushButton`
  - `CompanionToolsView(specs: Sequence[CompanionToolSpec], palette: Palette, parent: QWidget | None = None)`
    - 信号：`tool_requested = Signal(str)`
    - 属性与方法：`card_keys() -> tuple[str, ...]`、`button_for(key: str) -> QPushButton`、`set_tool_busy(key: str, busy: bool) -> None`、`is_tool_busy(key: str) -> bool`、`set_palette(palette: Palette) -> None`

- [ ] Step 1：在 `tests/test_gui_app.py` 编写控件与主题失败测试。

新增以下用例：
- `test_theme_stylesheet_includes_companion_mode_and_tool_selectors`：断言 `theme.stylesheet(LIGHT)` 与 `theme.stylesheet(DARK)` 包含 `QFrame#modeSwitcher`、`QPushButton#modeTab`、`QLabel#toolBadgeAccent`、`QLabel#toolBadgeNeutral`、`QFrame#toolTipBox`。
- `test_mode_switcher_switches_mode_emits_signal_and_updates_badge`：构造两项 `("firmware", "固件生成", None)` 与 `("tools", "配套工具", 2)`，断言默认选中 `"firmware"`、点击第二项触发 `mode_changed("tools")` 且 `current_mode == "tools"`、重复点击当前项不重复发射、`set_badge("tools", 3)` 更新展示文字、`set_palette(DARK)` 正常无异常。
- `test_companion_tools_view_renders_cards_emits_key_and_tracks_busy_state`：用 `COMPANION_TOOLS` 构造 `CompanionToolsView`，断言 `card_keys() == ("slot_manager", "lut_to_np3")`、卡片文本含标题、说明与辅助提示、点击 `slot_manager` 按钮发射 `tool_requested("slot_manager")`、`set_tool_busy("slot_manager", True)` 禁用该按钮并显示「正在准备…」，同时不影响 `lut_to_np3` 按钮，恢复 `False` 后还原为 `打开工具`。

- [ ] Step 2：运行新增控件测试确认失败。

运行：`QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -k "companion_mode or mode_switcher or companion_tools_view" -v`
预期：FAIL（`ModeSwitcher`、`CompanionToolsView` 尚未定义）。

- [ ] Step 3：更新 `src/z8aio_gui/theme.py` 与 `src/z8aio_gui/widgets.py`。

- `src/z8aio_gui/theme.py`：在 `stylesheet(p)` 中增加 `QFrame#modeSwitcher`（背景 `p.rail`，边框 `1px solid p.border`，圆角 `8px`）、`QPushButton#modeTab`（透明底、`p.secondary` 字、无边框、圆角 `6px`、hover 字变 `p.text`、`checked` 时 `p.panel` 底色与 `p.text` 粗体）、`QLabel#toolBadgeAccent`（`p.accent_soft` 底、`p.accent` 字、圆角胶囊）、`QLabel#toolBadgeNeutral`（`p.window` 底、`p.secondary` 字、`1px solid p.border`、圆角胶囊）、`QFrame#toolTipBox`（`p.panel` 底、`1px solid p.border`、圆角 `8px`）。在 `LABEL_FONT_PT` 中添加 `"badge": (10.5, "normal")` 供标签胶囊使用。
- `src/z8aio_gui/widgets.py`：实现 `ModeSwitcher`（互斥 `QButtonGroup`，带计数时清晰展示数量）与 `CompanionToolsView`（按传入 `specs` 动态生成 `Card` 卡片与底部离线缓存说明条，主按钮 `objectName="primary"`，支持 `set_tool_busy`、`is_tool_busy` 与 `set_palette`）。

底部离线说明条文案固定为设计文档 5.3.3 节原文：
`配套工具均已离线内嵌在程序内，首次点击打开时会同步到本机缓存目录并在默认浏览器中打开。关闭本程序后，浏览器里已打开的工具仍可继续使用和刷新。`

- [ ] Step 4：运行测试与 lint 验证通过。

运行：`QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -q && uv run ruff check src/z8aio_gui/theme.py src/z8aio_gui/widgets.py tests/test_gui_app.py`
预期：全部 PASS，ruff 无报错。

- [ ] Step 5：提交本任务改动。

```bash
git add -- src/z8aio_gui/theme.py src/z8aio_gui/widgets.py tests/test_gui_app.py
git commit -m "feat(gui): add ModeSwitcher, CompanionToolsView widgets and theme styles"
```

---

### Task 4：主窗口 U1 集成、后台同步打开与 `--verify-bundle` 自检扩展

文件：
- 修改：`src/z8aio_gui/app.py`
- 修改：`src/z8aio_gui/__main__.py`
- 测试：`tests/test_gui_app.py`

接口：
- 消费：Task 1 的 `COMPANION_TOOLS`、`HTML_TOOL_SPECS`、`CompanionToolError`、`default_tools_cache_dir`、`default_tools_cache_root`、`get_tool_spec`、`sync_html_tool`。Task 3 的 `ModeSwitcher`、`CompanionToolsView`。
- 产出：
  - `App.__init__(self, resources: Resources, out_dir: Path, parent: QWidget | None = None, *, tools_cache_dir: Path | None = None, tools_cache_root: Path | None = None)`
  - `App` 常量与公开接口：`MODE_FIRMWARE = "firmware"`、`MODE_TOOLS = "tools"`、`current_mode -> str`、`set_mode(mode: str) -> None`、`companion_tool_keys() -> tuple[str, ...]`、`open_companion_tool(key: str) -> None`、`register_native_tool(key: str, handler: Callable[[], QWidget | None]) -> None`、`_open_local_url(path: Path) -> bool`
  - `z8aio_gui.__main__._verify_companion_tools(resources: Resources, *, strict_hashes: bool) -> None`

- [ ] Step 1：在 `tests/test_gui_app.py` 编写主窗口 U1 与自检失败测试。

新增以下用例（涵盖 Review Focus 第 1、2、4 项及全部交互契约）：
- `test_app_mode_switcher_toggles_pages_relayouts_and_blocks_drop_in_tools_mode`：启动默认处于 `MODE_FIRMWARE`。切到 `MODE_TOOLS` 后 `current_mode == "tools"`、窗口宽度保持 `648`、高度随内容重排、`handle_drop([QUrl.fromLocalFile(...)])` 返回 `False`。切回 `MODE_FIRMWARE` 后恢复接受拖放，且切换深浅主题同步更新 `_mode_switcher` 和 `_companion_view`。
- `test_app_generation_in_background_auto_returns_from_tools_mode_on_completion`：开始后台生成后手动切到 `MODE_TOOLS`，生成完成时自动切回 `MODE_FIRMWARE`，显示成功卡片与完成弹窗。
- `test_step_two_goto_tools_button_visible_only_on_pass_and_switches_mode`：生成成功时结果卡片显示「前往配套工具」按钮，点击后切到 `MODE_TOOLS`。生成失败时该按钮隐藏。
- `test_open_companion_tool_syncs_in_worker_opens_browser_and_debounces_repeat_clicks`：通过 `tools_cache_dir=tmp_path / "cache" / "Z8ModFusion" / "tools"` 与 `tools_cache_root=tmp_path / "cache"` 构造 `App`，monkeypatch `_open_local_url` 返回 `True` 并记录路径。用阻塞事件控制同步过程，验证首次点击后按钮变忙、连点同一按钮被忽略（只触发 1 次同步）、同时点击另一工具可并行独立同步、完成后目标文件存在于临时缓存目录且 `_open_local_url` 收到对应缓存路径、按钮恢复可用。
- `test_open_companion_tool_shows_warning_on_sync_or_open_failure`：分别模拟 `sync_html_tool` 抛 `CompanionToolError` 与 `_open_local_url` 返回 `False`，断言弹出 `QMessageBox.warning` 且按钮恢复可用。
- `test_closing_window_during_tool_sync_does_not_confirm_or_open_browser`：在工具同步线程运行期间调用 `window.close()`，断言未弹「正在生成」确认框，同步结束后不调用 `_open_local_url` 且不弹错误框，worker 正常退出回收。
- `test_native_tool_registration_hooks_theme_and_close_lifecycle`：调用 `register_native_tool("shutter_clipper", ...)` 触发原生窗口打开，验证重复打开前置同一窗口、随主题切换收到 `set_palette`、随主窗口关闭一起关闭。
- `test_verify_bundle_checks_companion_tools_and_strict_hash_mode`：
  - 源码态 `--verify-bundle` 报告包含 `配套工具: PASS`，且在假 HTML 为空时返回码 1 并写 `配套工具: FAIL`。
  - 直接调用 `gui_main._verify_companion_tools(resources, strict_hashes=True)`：对假 HTML 抛 `RuntimeError`（哈希不符），对与期望值匹配的测试数据通过。

- [ ] Step 2：运行新测试确认失败。

运行：`QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -k "mode_switcher_toggles or auto_returns_from_tools or goto_tools_button or open_companion_tool or during_tool_sync or native_tool_registration or checks_companion_tools" -v`
预期：FAIL。

- [ ] Step 3：实现 `src/z8aio_gui/app.py` 与 `src/z8aio_gui/__main__.py`。

`src/z8aio_gui/app.py` 要点：
- 定义常量 `MODE_FIRMWARE = "firmware"`、`MODE_TOOLS = "tools"`、`MODE_FIRMWARE_LABEL = "固件生成"`、`MODE_TOOLS_LABEL = "配套工具"`、`GOTO_TOOLS_LABEL = "前往配套工具"`。
- 在 `__init__` 保存 `self._tools_cache_dir` 与 `self._tools_cache_root`（未传 `tools_cache_dir` 时分别取 `default_tools_cache_dir()` 和 `default_tools_cache_root()`。只传 `tools_cache_dir` 且未传 `tools_cache_root` 时将 `_tools_cache_root` 设为 `None`）。维护 `self._syncing_tools: set[str] = set()`、`self._native_tool_handlers: dict[str, Callable[[], QWidget | None]] = {}`、`self._native_tool_windows: dict[str, QWidget] = {}`。
- `_build()` 中头部下方加入 `self._mode_switcher`（间隔 16px 上、18px 下）和外层 `self._mode_pages = Pages()`。外层页 0 放固件向导容器（内含原有 `self._stepper` 与 `self._pages`，不改变 `self._pages` 语义），外层页 1 放 `self._companion_view = CompanionToolsView(COMPANION_TOOLS, self.palette)` 并连接 `tool_requested -> self.open_companion_tool`。
- `set_mode(mode: str)`：校验 `mode in (MODE_FIRMWARE, MODE_TOOLS)`，离开固件页时调用 `self._model_selector.popover.dismiss()`，同步更新 `_mode_switcher` 与 `_mode_pages` 索引，调用 `self._relayout()`。
- `_accepts_drop()`：改为 `self.current_mode == MODE_FIRMWARE and not (self._generating or self._checking) and self.current_step == 1`。
- `_build_card()` / `_clear_card()` / `_fill_card()`：在结果卡片按钮行加入 `self._goto_tools_button = QPushButton(GOTO_TOOLS_LABEL)`（点击调 `lambda: self.set_mode(MODE_TOOLS)`），仅在 `kind == "ok"` 时显示并启用，`_clear_card()` 与失败时隐藏。
- `_on_generated()`：在更新 UI 前（已确认非 `_closing` 且非 `_confirming_close`），若 `self.current_mode != MODE_FIRMWARE` 先 `self.set_mode(MODE_FIRMWARE)`。
- `companion_tool_keys() -> tuple[str, ...]`：返回 `self._companion_view.card_keys()`。
- `open_companion_tool(key: str)`：
  - 若 `key` 在 `self._native_tool_windows` 且窗口有效，直接 `show/raise_/activateWindow` 并返回。若 `key` 已注册在 `self._native_tool_handlers`，调用 handler 获取窗口、登记到 `self._native_tool_windows` 并在 `destroyed` 时移除。
  - 否则查 `get_tool_spec(key)`：对 `kind == "html"`，若 `key in self._syncing_tools` 直接返回。标记加入 `_syncing_tools` 并调 `self._companion_view.set_tool_busy(key, True)`。通过 `_start_worker` 运行 `sync_html_tool(src_path, self._tools_cache_dir, spec.staged_name, boundary_root=self._tools_cache_root)`。完成回调中移除 `_syncing_tools` 并恢复按钮，若 `self._closing` 直接返回，失败时 `QMessageBox.warning`，成功时调 `self._open_local_url(synced_path)`，返回 `False` 时弹 `QMessageBox.warning` 附带本地路径。
- `_apply_theme()` 同步更新 `self._mode_switcher.set_palette(palette)`、`self._companion_view.set_palette(palette)` 与已打开的原生工具窗口（若有 `set_palette` 方法）。
- `closeEvent()` 关闭所有已打开的 `self._native_tool_windows`，保持仅 `self._generating` 为真时才弹确认框。

`src/z8aio_gui/__main__.py` 要点：
- 新增 `_verify_companion_tools(resources: Resources, *, strict_hashes: bool) -> None`：遍历 `HTML_TOOL_SPECS`，检查 `resources.tools_dir / spec.staged_name` 存在且文件大于 0 字节，当 `strict_hashes` 为真时额外核验文件大小与 `sha256_file` 严格等于 `spec.expected_size` 与 `spec.expected_sha256`。最后在 `tempfile.mkdtemp(prefix="z8modfusion-tools-verify-")` 下试跑 `sync_html_tool(..., boundary_root=scratch)` 并断言同步后的文件 SHA-256 与源文件一致，`finally` 中 `shutil.rmtree(scratch, ignore_errors=True)`。
- 在 `_verify_bundle()` 中调用 `_verify_companion_tools(resources, strict_hashes=("__compiled__" in globals()))` 并写入 `配套工具: PASS` 或 `配套工具: FAIL (...)`，同时在界面段校验 `window.companion_tool_keys() == tuple(spec.key for spec in COMPANION_TOOLS)`。

- [ ] Step 4：运行全部测试与 lint 验证通过。

运行：
```bash
QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py tests/test_gui_companion_tools.py tests/test_gui_data.py tests/test_gui_controller.py -q
uv run ruff check src/z8aio_gui scripts/build_gui_data.py tests/test_gui_*.py
```
预期：全部 PASS，ruff 无报错。

- [ ] Step 5：提交本任务改动。

```bash
git add -- src/z8aio_gui/app.py src/z8aio_gui/__main__.py tests/test_gui_app.py
git commit -m "feat(gui): integrate U1 mode switcher, async companion tool launcher, and bundle checks"
```

---

### Task 5：补充帮助窗口使用提示与仓库文档同步

文件：
- 修改：`src/z8aio_gui/help_window.py`（仅使用步骤页补充配套工具卡片）
- 修改：`tests/test_gui_app.py`
- 修改：`README.md`
- 修改：`docs/release-assets.md`
- 修改：`docs/release-user-guide.md`

接口：
- 消费：Task 2 已更新的 `help_window.COMPONENTS` 与既有 `_build_usage_page()`
- 产出：帮助窗口使用步骤页配套工具提示卡片、更新后的三份面向用户与发布清单文档

- [ ] Step 1：在 `tests/test_gui_app.py` 为使用步骤页补充失败断言。

在 `test_help_usage_and_flash_pages_use_manifest_names_and_omit_excluded_jargon` 中：
- 保持 3 个 `stepBadge` 断言 `["1", "2", "3"]` 不变。
- 额外断言 `usage` 页文本包含「配套工具」「滤镜槽管理」「LUT 转 NP3 工具」和「FENESTRA」，且不触发任何 `banned` 禁用词。

- [ ] Step 2：运行帮助使用步骤测试确认失败。

运行：`QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -k "help_usage" -v`
预期：FAIL。

- [ ] Step 3：更新 `src/z8aio_gui/help_window.py`、`README.md`、`docs/release-assets.md` 与 `docs/release-user-guide.md`。

- `src/z8aio_gui/help_window.py`：在 `_build_usage_page()` 的 3 个数字步骤卡片下方新增一张普通说明卡片（使用 `helpCard` 外框，不加 `stepBadge`），标题「配套工具（刷机后可选）」，正文写明：切换到主窗口顶部的「配套工具」，可以离线打开「滤镜槽管理」管理存储卡 FENESTRA 目录中的 C-10 到 C-64 滤镜槽，或打开「LUT 转 NP3 工具」将 .cube 转换为 .NP3 配方。文案严格避开测试禁用词。
- `README.md`：
  - 在「使用说明」补充图形界面程序顶部可切换到「配套工具」离线打开滤镜槽管理与 LUT 转 NP3 工具。
  - 在「发布方式与许可证」补充 `nikon-slot-manager` 采用 MIT 许可证、`lut-to-np3` 没有许可授予（与 `expeed7-models` 一致，分发约束见 `docs/release-assets.md`）。
  - 在「致谢」中补充两个项目的仓库链接与 YCX81 署名。
- `docs/release-assets.md`：
  - 更新「图形界面程序自带」文件清单（补入 `tools/Nikon-Slot-Manager.html`、`tools/LUT-to-NP3.html` 与第 13 份许可 `nikon-slot-manager-LICENSE`，白名单总数更新为 39），并在「许可与分发注意」表中补充两项组件。
- `docs/release-user-guide.md`：
  - 新增简短「配套工具」小节，说明如何通过顶部「配套工具」打开滤镜槽管理与 LUT 转 NP3 工具、首次打开时文件同步至 `%LOCALAPPDATA%\Z8ModFusion\tools\`，以及直写存储卡建议使用 Edge 或 Chrome（Firefox 自动转为导出 ZIP）。

- [ ] Step 4：运行全量非慢速测试、全部 GUI 测试与 ruff 检查。

运行：
```bash
uv run pytest -m "not slow" -q
QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py tests/test_gui_companion_tools.py tests/test_gui_data.py tests/test_gui_controller.py -q
uv run ruff check src/ scripts/ tests/
```
预期：全部 PASS，ruff 无报错。

- [ ] Step 5：提交本任务改动。

```bash
git add -- src/z8aio_gui/help_window.py tests/test_gui_app.py README.md docs/release-assets.md docs/release-user-guide.md
git commit -m "docs(gui): add companion tools usage guidance and update repository docs"
```

---

## 实施完成后的 Windows 侧构建核验（不在 WSL 自动化提交内）

全部代码任务完成后，在 Windows 宿主机按既有构建链执行最终核验：

1. 在仓库根目录运行 `python scripts/build_gui_data.py`（本机需已备妥 `build/aio/` 补丁与 `build/inputs/fonts/` 字体），确认 `build/gui-data/tools/` 下两份 HTML 与 13 份许可均通过校验。
2. 在 Windows PowerShell 运行 `scripts/build_gui_exe.ps1`，确认第 4.5 节输出「打包核验通过：39 个数据文件全部一致」并记录单文件 exe 实际体积。
3. 运行 `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <报告路径>`，确认资源、界面、配套工具（含编译态严格 SHA-256 校验）与 `z8cardwav` 全部 PASS。
4. 双击启动 exe，在 Windows 浅色与深色主题下人工核验顶部切换栏、生成完成页快捷按钮，以及点击两张工具卡片后 `%LOCALAPPDATA%\Z8ModFusion\tools\` 中文件生成和默认浏览器离线打开效果。