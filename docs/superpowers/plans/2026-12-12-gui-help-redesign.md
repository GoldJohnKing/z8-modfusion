# Z8 ModFusion 图形界面帮助窗口改版实施计划

> For agentic workers: REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Goal: 将 Z8 ModFusion Windows 图形界面工具的帮助窗口从单页 HTML 重构为四页左侧导航卡片界面（功能列表、使用步骤、刷机步骤、组件与许可），配独立许可查看弹窗，并将 11 份内嵌许可清单集中维护。

Architecture: 新建 `src/z8aio_gui/help_window.py` 承载四页原生 Qt Widgets `HelpWindow`、独立 `LicenseDialog` 和结构化内容数据，`src/z8aio_gui/app.py` 移除旧 `help_html()` 改为接入新 `HelpWindow`。`src/z8aio_gui/theme.py` 增加 5 个语义色值与帮助窗口 QSS 规则。`src/z8aio_gui/__init__.py` 统一导出 11 份许可路径映射 `LICENSE_SOURCES` 与 `LICENSE_NAMES`，由 `resources.py` 与 `scripts/build_gui_data.py` 共用。

Tech Stack: Python 3.12+（WSL 主环境 `uv`、Windows 构建环境 `tools-src/gui-build/` 的 CPython 3.13 + PySide6-Essentials 6.12.1 + Nuitka 4.4.2）、pytest 9.2、ruff、PowerShell 5.1（UTF-8 BOM）。

Spec: `docs/superpowers/specs/2026-12-12-gui-help-redesign-design.md`（2026-12-12 已批准）

## Global Constraints

- 基线与顺序：直接基于当前 `HEAD`（`18d721a`）优先实施，不等待也不执行 `docs/superpowers/specs/2026-12-12-review-fixes-design.md` 中的非帮助页改动。
- 依赖与联网：仅使用已锁定的 `PySide6-Essentials` 6.12.1，不新增第三方依赖或 Qt 插件，程序零联网，不在帮助页加载远程 PNG 截图。
- 主窗口与固件不变：不改动主窗口两步向导流程、生成逻辑、完成弹窗文案、固件冻结产物、`release-manifest.json` 和程序版本号 `v0.0.1`。
- 许可随包完整：11 份内嵌许可与声明原文全部随 exe 打包，帮助主页不平铺许可全文，点击组件对应的许可按钮后在 `LicenseDialog` 查看，界面不暴露内部暂存文件名或图标内部编号。
- 动态文件名与文案红线：帮助页动态读取 `resources.manifest.stock.filename` 与 `resources.manifest.output.filename`，不显示固件版本号（目录示意里的输出包名除外）。严格排除已移除词：`SmartScreen`、`免安装 Python`、`压缩包`、`变长容器`、`48,568`、`基线`、`无需改名`、`verification.json`、`打开仓门`、`未实测`、`已知限制`、`如实说明`、`menus-r17.md`、`pcnnp-r17.md`、`LLVM`、`QEMU`、`派生自厂方`、`尚未在真机上验证`。
- 样式测试约束：`theme.LABEL_FONT_PT` 中每个角色都必须用于真实 `QLabel`，不引入死字号角色，保留既有竖向滚动条和按钮规则。
- PowerShell 规范：Windows 侧多条命令必须先写进 `/tmp/opencode/*.ps1` 并用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File` 执行，不在项目与临时目录之外安装任何软件。
- 截图与桌面核验边界：Windows 侧测试全程 `QT_QPA_PLATFORM=offscreen`，版面自检用无弹窗 `widget.grab()` 存图检查，真实桌面交互验收交由用户人工完成。

## Review Focus

1. 运行期读取许可文件遇到 `OSError`（权限异常或文件损坏）：`LicenseDialog` 必须在正文区展示明确可读的错误提示而不是抛出未捕获异常。对应测试归属 Task 3。
2. 点击「复制全文」后 1.2 秒内关闭 `LicenseDialog`：还原按钮文案的 `QTimer` 必须绑定对话框生命周期并在关闭时停止，避免触发已销毁控件异常。对应测试归属 Task 3。
3. `LicenseDialog` 关键词搜索遇到空串、正则特殊字符（如 `(C)`、`[FC]`、`.*`）或无匹配词：必须按纯文本大小写不敏感匹配，无匹配时给出温和提示，命中多处时支持前后循环回绕。对应测试归属 Task 3。
4. 「功能列表」分类筛选与关键词搜索组合使用（含大小写混写、前后空格、零匹配空态）以及切换导航页：筛选与搜索同时生效，无匹配时显示空态提示且不残留空分组标题，切回「全部」恢复 30 项，切换分组或导航页后滚动条归零。对应测试归属 Task 4。
5. `LicenseDialog` 单实例复用与主题/关闭联动：打开一个组件的许可后再点另一个组件许可时复用或替换单一弹窗（不叠出多个孤立弹窗），运行期切换深浅色同步重绘 `HelpWindow` 与已打开的 `LicenseDialog`，关闭 `App` 时一并关闭帮助窗与许可弹窗。对应测试归属 Task 4。

---

## 文件结构总览

- Create: `assets/LICENSE-Octicons-MIT.txt`（从上游 `primer/octicons` 原样获取的 MIT 许可全文）
- Create: `src/z8aio_gui/help_window.py`（帮助页数据模型、`LicenseDialog`、`HelpWindow`）
- Modify: `src/z8aio_gui/__init__.py`（集中定义 `LICENSE_SOURCES` 与 `LICENSE_NAMES`，共 11 项）
- Modify: `src/z8aio_gui/resources.py`（复用 `z8aio_gui.LICENSE_NAMES`）
- Modify: `scripts/build_gui_data.py`（复用 `z8aio_gui.LICENSE_SOURCES`）
- Modify: `src/z8aio_gui/theme.py`（新增 5 个语义色值、帮助页字号角色与 QSS 规则）
- Modify: `src/z8aio_gui/app.py`（导入新 `HelpWindow`，移除旧 `help_html()` 与旧常量）
- Modify: `tests/test_gui_data.py`（更新 11 份内嵌许可与单一来源测试）
- Modify: `tests/test_gui_app.py`（更新主题测试并替换为 `HelpWindow` 与 `LicenseDialog` 成组测试）
- Modify: `assets/README.md`、`docs/release-assets.md`、`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`、`docs/analysis/gui-exe-build.md`

---

### Task 1: 集中 11 份内嵌许可清单与新增许可资产

Files:
- Create: `assets/LICENSE-Octicons-MIT.txt`
- Modify: `src/z8aio_gui/__init__.py:1-20`
- Modify: `src/z8aio_gui/resources.py:1-35`
- Modify: `scripts/build_gui_data.py:18-60`
- Modify: `assets/README.md:1-25`
- Test: `tests/test_gui_data.py:25-185`

Interfaces:
- Consumes: 现有 `refs/fenestra-z8/EXCEPTIONS.md`、`refs/NikonFirmwarePatch/NOTICE.md` 与既有的 8 份许可文件。
- Produces:
  - `z8aio_gui.LICENSE_SOURCES: tuple[tuple[str, str], ...]`（11 条 `(repo_rel_path, staged_name)` 有序元组）
  - `z8aio_gui.LICENSE_NAMES: tuple[str, ...]`（由 `LICENSE_SOURCES` 派生的 11 个暂存文件名元组，含新增的 `"fenestra-EXCEPTIONS.md"`、`"nfp-NOTICE.md"`、`"Octicons-MIT.txt"`）
  - `assets/LICENSE-Octicons-MIT.txt`（上游 `primer/octicons` 原样 MIT 正文）

- [ ] Step 1: 在 `tests/test_gui_data.py` 更新并补充失败测试

更新 `LICENSE_SOURCES` 与 `STAGED_LICENSES` 为 11 项，并在 `test_bundled_license_texts_are_the_real_ones` 中加入对 `assets/LICENSE-Octicons-MIT.txt`、`refs/fenestra-z8/EXCEPTIONS.md`、`refs/NikonFirmwarePatch/NOTICE.md` 的真实内容断言，再新增共享来源断言测试：

```python
def test_license_manifest_is_single_sourced(script, resources_mod):
    import z8aio_gui

    assert len(z8aio_gui.LICENSE_SOURCES) == 11
    assert z8aio_gui.LICENSE_NAMES == tuple(
        staged for _rel, staged in z8aio_gui.LICENSE_SOURCES
    )
    assert resources_mod.LICENSE_NAMES == z8aio_gui.LICENSE_NAMES
    assert dict(z8aio_gui.LICENSE_SOURCES) == script.LICENSE_SOURCES
    for name in ("fenestra-EXCEPTIONS.md", "nfp-NOTICE.md", "Octicons-MIT.txt"):
        assert name in z8aio_gui.LICENSE_NAMES
```

同时在 `test_bundled_license_texts_are_the_real_ones` 增加断言：

```python
    octicons = (REPO_ROOT / "assets" / "LICENSE-Octicons-MIT.txt").read_text(encoding="utf-8")
    assert "MIT License" in octicons and "GitHub" in octicons
    assert (REPO_ROOT / "refs" / "fenestra-z8" / "EXCEPTIONS.md").is_file()
    assert (REPO_ROOT / "refs" / "NikonFirmwarePatch" / "NOTICE.md").is_file()
```

- [ ] Step 2: 运行测试确认失败

Run: `uv run pytest tests/test_gui_data.py -q`
Expected: FAIL（`z8aio_gui` 缺少 `LICENSE_SOURCES` / `LICENSE_NAMES`，且 `assets/LICENSE-Octicons-MIT.txt` 尚不存在）

- [ ] Step 3: 获取 `assets/LICENSE-Octicons-MIT.txt` 并实现共享许可常量

1. 从 `https://raw.githubusercontent.com/primer/octicons/main/LICENSE` 原样下载保存为 `assets/LICENSE-Octicons-MIT.txt`（不凭记忆手写），并更新 `assets/README.md` 表格登记该文件。
2. 在 `src/z8aio_gui/__init__.py` 新增 11 项 `LICENSE_SOURCES` 与 `LICENSE_NAMES`：
   - `("LICENSE", "LICENSE")`
   - `("refs/z8-card-wav/LICENSE", "z8-card-wav-LICENSE")`
   - `("refs/z8-card-wav/NOTICE.md", "z8-card-wav-NOTICE")`
   - `("refs/fenestra-z8/LICENSE", "fenestra-LICENSE")`
   - `("refs/fenestra-z8/LICENSE-Z8.md", "fenestra-LICENSE-Z8.md")`
   - `("refs/fenestra-z8/EXCEPTIONS.md", "fenestra-EXCEPTIONS.md")`
   - `("refs/fenestra-z8/NOTICE", "fenestra-NOTICE")`
   - `("refs/NikonFirmwarePatch/NOTICE.md", "nfp-NOTICE.md")`
   - `("assets/LICENSE-LGPL-3.0.txt", "LGPL-3.0.txt")`
   - `("assets/LICENSE-GPL-3.0.txt", "GPL-3.0.txt")`
   - `("assets/LICENSE-Octicons-MIT.txt", "Octicons-MIT.txt")`
3. 在 `src/z8aio_gui/resources.py` 删除本地 `LICENSE_NAMES` 定义，改为 `from . import FENESTRA_FILES, LICENSE_NAMES`。
4. 在 `scripts/build_gui_data.py` 删除本地 `LICENSE_SOURCES` 硬编码字典，改为从 `z8aio_gui` 导入 `LICENSE_SOURCES as _LICENSE_SOURCES` 并导出 `LICENSE_SOURCES = dict(_LICENSE_SOURCES)` 保持模块级接口兼容。

- [ ] Step 4: 运行测试与静态检查验证通过

Run: `uv run pytest tests/test_gui_data.py -q && uv run ruff check src/z8aio_gui/__init__.py src/z8aio_gui/resources.py scripts/build_gui_data.py tests/test_gui_data.py`
Expected: `tests/test_gui_data.py` 全部 PASS，`ruff check` 零告警。

- [ ] Step 5: 提交

```bash
git add assets/LICENSE-Octicons-MIT.txt assets/README.md src/z8aio_gui/__init__.py src/z8aio_gui/resources.py scripts/build_gui_data.py tests/test_gui_data.py
git commit -m "feat(gui): centralize 11 bundled licenses including Octicons MIT, NFP NOTICE, and FENESTRA exceptions"
```

---

### Task 2: 扩展 `theme.py` 帮助窗口配色与 QSS 样式表

Files:
- Modify: `src/z8aio_gui/theme.py:16-245`
- Test: `tests/test_gui_app.py:105-165`

Interfaces:
- Consumes: `src/z8aio_gui/theme.py` 既有 `Palette`、`LIGHT`、`DARK`、`LABEL_FONT_PT`、`stylesheet(p)`。
- Produces:
  - `Palette` 新增 5 个字段：`rail`、`accent_soft`、`warn_bg`、`warn_border`、`code_bg`，精确色值按规格 5.5（LIGHT: `#ebebeb` / `#e4eff9` / `#fff8e6` / `#e6c677` / `#f6f6f6`，DARK: `#252525` / `#263844` / `#332c1c` / `#6b582a` / `#232323`）。
  - `LABEL_FONT_PT` 新增角色（供 Task 3 与 Task 4 的真实 `QLabel` 使用）：`page_title: (16, "bold")`、`group_title: (13, "bold")`、`step_badge: (11, "bold")`、`help_body: (11.5, "normal")`、`help_note: (11.5, "normal")`（复用既有 `card_title`、`small`、`mono`、`title`、`author`）。
  - `stylesheet(p)` 新增帮助窗口专用选择器规则：
    - `QFrame#helpRail`（左侧导航栏底色 `p.rail` 与右边框 `p.border`）
    - `QFrame#helpDivider`（1px 分隔线 `p.separator`）
    - `QFrame#helpCard`（`p.panel`、`1px solid p.border`、`border-radius: 8px`）
    - `QFrame#helpWarn`（`p.warn_bg`、`1px solid p.warn_border`、`border-radius: 8px`）
    - `QFrame#helpCodeBox` / `QLabel#helpCode`（`p.code_bg`、`1px solid p.border`、`border-radius: 6px`、等宽字体）
    - `QLabel#stepBadge`（圆形强调色底 `p.accent`、文字 `p.accent_text`）
    - `QLabel#badgeNone`（虚线边框 `1px dashed p.border`、文字 `p.hint`）
    - `QPushButton#helpNav`（含 `:hover` 与 `:checked`，选中态采用 `p.panel` 底色与 `border-left: 3px solid p.accent`）
    - `QPushButton#filterPill`（圆角胶囊，含 `:hover` 与 `:checked` 强调色填充）
    - `QPushButton#licenseBtn`（轻量边框，文字 `p.link`，含 `:hover` `p.accent_soft` 与 `:checked` 强调色填充）
    - `QPushButton#linkBtn`（无边框透明背景、文字 `p.link`，悬停下划线）
    - `QLineEdit#helpSearch`（`p.panel` 底色、`p.button_border` 边框、`:focus` 强调色边框、`border-radius: 6px`）
    - `QPlainTextEdit#licenseText`（`p.panel` 底色、`p.border` 边框、`border-radius: 6px`、等宽字体）
    - `QScrollArea#helpScroll`（无边框透明底色）

- [ ] Step 1: 在 `tests/test_gui_app.py` 补充主题配色与样式表失败测试

在 `test_stylesheet_uses_the_palette` 之后新增 `test_help_theme_tokens_and_selectors`：

```python
def test_help_theme_tokens_and_selectors():
    assert theme.LIGHT.rail == "#ebebeb"
    assert theme.DARK.rail == "#252525"
    assert theme.LIGHT.warn_bg == "#fff8e6"
    assert theme.DARK.warn_bg == "#332c1c"
    for mode in ("light", "dark"):
        pal = theme.palette_for(mode)
        css = theme.stylesheet(pal)
        for token in (pal.rail, pal.accent_soft, pal.warn_bg, pal.warn_border, pal.code_bg):
            assert token in css
        for selector in (
            "QFrame#helpRail",
            "QPushButton#helpNav",
            "QPushButton#filterPill",
            "QPushButton#licenseBtn",
            "QFrame#helpWarn",
            "QLineEdit#helpSearch",
            "QPlainTextEdit#licenseText",
        ):
            assert selector in css
```

- [ ] Step 2: 在 Windows 侧运行测试确认失败

通过写入 `/tmp/opencode/run_gui_tests.ps1` 并用 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File` 调用 Windows 构建环境执行：
`pytest tests/test_gui_app.py -k "palette or stylesheet or fonts or help_theme" -v`
Expected: `test_help_theme_tokens_and_selectors` FAIL（`Palette` 缺少 `rail` 等字段）。

- [ ] Step 3: 在 `src/z8aio_gui/theme.py` 添加 5 个色值、QLabel 角色和 QSS 规则

按 Interfaces 约定更新 `Palette`、`LIGHT`、`DARK`、`LABEL_FONT_PT` 和 `stylesheet(p)`，确保不添加未使用的字号角色且保持 `test_fonts_are_real_and_sized` 全部断言通过。

- [ ] Step 4: 运行 Windows 测试与 WSL `ruff check` 验证通过

Run (Windows `.ps1` via `-File`): `pytest tests/test_gui_app.py -k "palette or stylesheet or fonts or help_theme" -v`
Run (WSL): `uv run ruff check src/z8aio_gui/theme.py tests/test_gui_app.py`
Expected: 全部 PASS，零告警。

- [ ] Step 5: 提交

```bash
git add src/z8aio_gui/theme.py tests/test_gui_app.py
git commit -m "feat(gui): add theme palette tokens and QSS rules for help window and license dialog"
```

---

### Task 3: 实现帮助内容数据目录与独立许可查看弹窗 `LicenseDialog`

Files:
- Create: `src/z8aio_gui/help_window.py`
- Test: `tests/test_gui_app.py`

Interfaces:
- Consumes:
  - `z8aio_gui`: `APP_NAME`, `APP_VERSION`, `REPO_URL`
  - `z8aio_gui.resources.Resources`
  - `z8aio_gui.theme.Palette` 及 Task 2 新增的 QSS objectName 与 QLabel 角色
- Produces（位于 `src/z8aio_gui/help_window.py`）:
  - 不可变数据类与常量：`FeatureItem(title, description)`、`FeatureGroup(key, filter_label, title, source_label, url, items, note="")`、`FEATURE_GROUPS: tuple[FeatureGroup, ...]`（6 组共 30 项，严格按规格 5.2 第一页，6 个 `key` 依次固定为 `"fenestra"`、`"nfp"`、`"spaf"`、`"wav"`、`"models"`、`"compat"`，全选键为 `"all"`）
  - `LicenseDoc(label: str, resource_key: str)`、`ComponentEntry(key, name, description, links: tuple[tuple[str, str], ...], licenses: tuple[LicenseDoc, ...])`、`COMPONENTS: tuple[ComponentEntry, ...]`（8 个组件，严格按规格 5.2 第四页，覆盖全部 11 份内嵌许可键，8 个 `key` 依次固定为 `"z8modfusion"`、`"fenestra"`、`"nfp"`、`"spaf"`、`"cardwav"`、`"models"`、`"qt"`、`"octicons"`）
  - `QT_SOURCE_URL = "https://download.qt.io"`、`PYSIDE_SOURCE_URL = "https://code.qt.io/cgit/pyside/pyside-setup.git"`
  - `class LicenseDialog(QDialog)`:
    - `__init__(self, resources: Resources, palette: Palette, component: ComponentEntry, doc_index: int = 0, parent: QWidget | None = None) -> None`
    - `load_component(self, component: ComponentEntry, doc_index: int = 0) -> None`（支持单实例弹窗切换不同组件或不同内嵌文档）
    - `select_doc(self, index: int) -> None`
    - `search_text(self, query: str, *, backwards: bool = False) -> bool`（大小写不敏感纯文本查找，支持回绕，空串清除状态，无匹配更新状态标签）
    - `copy_text(self) -> None`（复制当前正文到剪贴板，1.2 秒内按钮变为「已复制」，`QTimer` 设 `parent=self` 并在 `closeEvent` 显式 `stop()`）
    - `set_palette(self, palette: Palette) -> None`
    - 只读测试属性：`current_component_key: str`、`current_doc_label: str`、`current_resource_key: str`、`body_text() -> str`、`search_status_text() -> str`、`header_texts() -> str`

- [ ] Step 1: 在 `tests/test_gui_app.py` 编写 `LicenseDialog` 与数据目录失败测试（含 Review Focus 1 到 3）

新增以下测试：
1. `test_help_catalog_matches_spec_counts_and_licenses`：断言 `len(FEATURE_GROUPS) == 6`、各组数量 `(8, 10, 3, 2, 5, 2)` 合计 30 项、`len(COMPONENTS) == 8`、全部组件的 `resource_key` 集合精确覆盖全部 11 份 `LICENSE_NAMES`。
2. `test_license_dialog_displays_all_bundled_docs_and_switches_tabs`：用 `_fake_data` 打开 `fenestra-z8`、`NikonFirmwarePatch`、`z8-card-wav`、`Qt / PySide6` 等多文档组件，验证切换文档胶囊按钮加载对应全文，且 `header_texts()` 与窗口标题不含原始文件名（如 `fenestra-LICENSE-Z8.md`、`nfp-NOTICE.md`、`LGPL-3.0.txt`）。
3. `test_license_dialog_handles_unreadable_file_gracefully`（Review Focus 1）：模拟 `Path.read_text` 抛出 `OSError("permission denied")`，打开或切换文档不崩溃，`body_text()` 包含可读错误提示且不含 traceback。
4. `test_license_dialog_copy_and_early_close_stops_timer`（Review Focus 2）：点击 `copy_text()` 验证剪贴板等于当前全文、按钮文案切为「已复制」，随后立即 `dialog.close()` 并处理事件，验证定时恢复安全停止不抛异常。
5. `test_license_dialog_search_literal_wrap_and_no_match`（Review Focus 3）：在正文含 `Copyright (C) [FC] 2026\nSecond (C) line` 时，依次测试搜索 `"(c)"`（验证大小写不敏感且不把括号当正则）、第二次搜索前进到下一处、第三次搜索回绕到第一处、向后查找、搜索 `"不存在的词"` 展示无匹配提示、搜索 `""` 清空提示。
6. `test_license_dialog_follows_palette_changes`：调用 `set_palette(theme.DARK)` 与 `set_palette(theme.LIGHT)` 验证 `dialog.palette` 同步切换。

- [ ] Step 2: 在 Windows 侧运行测试确认失败

Run (Windows `.ps1` via `-File`): `pytest tests/test_gui_app.py -k "help_catalog or license_dialog" -v`
Expected: FAIL（`z8aio_gui.help_window` 尚不存在）。

- [ ] Step 3: 创建 `src/z8aio_gui/help_window.py` 实现数据目录与 `LicenseDialog`

按 Interfaces 约定定义 `FEATURE_GROUPS`（严格对照规格 5.2 第一页 30 项，确保不含「派生自厂方」「尚未在真机上验证」「menus-r17.md」「pcnnp-r17.md」「LLVM」「QEMU」）、`COMPONENTS`（严格对照规格 5.2 第四页 8 个组件）和 `LicenseDialog`（默认尺寸 700 × 520，最小 520 × 380，只读 `QPlainTextEdit#licenseText`，头部组件名与可读标签，工具栏含多文件胶囊与关键词搜索框加「上一个」「下一个」按钮，支持回车查找与 Esc 关闭）。

- [ ] Step 4: 运行 Windows 测试与 WSL `ruff check` 验证通过

Run (Windows `.ps1` via `-File`): `pytest tests/test_gui_app.py -k "help_catalog or license_dialog" -v`
Run (WSL): `uv run ruff check src/z8aio_gui/help_window.py tests/test_gui_app.py`
Expected: 全部 PASS，零告警。

- [ ] Step 5: 提交

```bash
git add src/z8aio_gui/help_window.py tests/test_gui_app.py
git commit -m "feat(gui): add help content catalog and standalone LicenseDialog with search and copy"
```

---

### Task 4: 实现四页导航 `HelpWindow` 并接入 `App`

Files:
- Modify: `src/z8aio_gui/help_window.py`（新增 `HelpWindow` 及 4 页卡片构造）
- Modify: `src/z8aio_gui/app.py:55-180, 420-450, 855-905`（改从 `.help_window` 导入 `HelpWindow`，移除旧 `help_html()` 及旧常量）
- Test: `tests/test_gui_app.py:715-780`（替换旧 `test_help_window_has_structured_html` 并补充成组测试）

Interfaces:
- Consumes: Task 1 的 11 份 `resources.licenses`、Task 2 的 QSS 与配色、Task 3 的 `FEATURE_GROUPS`、`COMPONENTS` 与 `LicenseDialog`。
- Produces（位于 `src/z8aio_gui/help_window.py`）:
  - `class HelpWindow(QDialog)`:
    - `PAGE_KEYS = ("features", "usage", "flash", "licenses")`
    - `__init__(self, resources: Resources, palette: Palette, parent: QWidget | None = None) -> None`（默认 860 × 620，最小 740 × 520，标题 `f"{APP_NAME} 帮助"`）
    - `show_page(self, key: str) -> None`（切换导航选中态与 `QStackedWidget` 当前页，并将目标页垂直滚动条置 0）
    - `filter_features(self, *, category: str | None = None, query: str | None = None) -> int`（按分类与关键词实时过滤功能卡片，返回可见功能条数，无匹配时显示「没有找到匹配的功能」且隐藏空分组，切换分类时滚动条置 0）
    - `open_license(self, component_key: str, doc_index: int = 0) -> LicenseDialog`（单实例复用或创建以 `self` 为父窗口的 `LicenseDialog`，加载对应组件与文档并前置显示）
    - `set_palette(self, palette: Palette) -> None`（更新 `self.palette` 并同步转发给已打开的 `LicenseDialog`）
    - 只读测试属性/方法：`current_page: str`、`nav_titles() -> tuple[str, ...]`、`page_text(key: str) -> str`、`visible_feature_titles() -> list[str]`、`license_dialog() -> LicenseDialog | None`、`external_urls() -> set[str]`、`closeEvent` 中关闭并清理 `LicenseDialog`。

- [ ] Step 1: 在 `tests/test_gui_app.py` 替换旧帮助测试并编写完整 `HelpWindow` 测试（含 Review Focus 4 与 5）

先更新 `_fake_data(tmp_path)`，使其继续按最新 `LICENSE_NAMES` 生成全部 11 份许可文件（已自动遍历 `LICENSE_NAMES`，无需额外修改，但需核实断言覆盖 11 份）。移除旧的 `test_help_window_has_structured_html`，新增：
1. `test_help_window_navigation_and_scroll_reset`：验证 4 个导航标题精确为 `("功能列表", "使用步骤", "刷机步骤", "组件与许可")`，默认打开 `"features"`，滚动后切换页面再切回时垂直滚动条回到 0，且 `window.show_help() is help_window`。
2. `test_help_features_page_filter_and_search`（Review Focus 4）：验证默认可见 30 项功能，包含 WAV 格式要求与 YCX81 / RdWing 署名，不包含排除词（`menus-r17.md`、`pcnnp-r17.md`、`LLVM`、`QEMU`、`派生自厂方`、`尚未在真机上验证`、`GUI 一键`）。接着筛选分类 `"nfp"` 验证仅剩 10 项，在 `"all"` 下输入 `"  lut  "` 验证仅命中 LUT 相关项，输入 `"完全不存在的关键词"` 验证可见数为 0 且空态提示可见、无空分组头显示，最后清空筛选验证恢复 30 项。
3. `test_help_usage_and_flash_pages_use_manifest_names_and_omit_excluded_jargon`：使用自定义 `manifest.stock.filename` 与 `manifest.output.filename` 构造 `HelpWindow`，验证「使用步骤」共 3 步且引用动态 `stock.filename`，验证「刷机步骤」包含第三方风险提醒、卡上只保留一个 `.bin` 与动态 `output.filename` / `stock.filename`，且两页均不含已排除词（`SmartScreen`、`免安装 Python`、`压缩包`、`变长容器`、`48,568`、`基线`、`无需改名`、`verification.json`、`打开仓门`、`未实测`、`已知限制`、`如实说明`）。
4. `test_help_licenses_page_maps_components_and_reuses_single_license_dialog`（Review Focus 5）：验证「组件与许可」页包含全部 8 个组件和外部链接（`REPO_URL`、`https://download.qt.io`、`https://code.qt.io/cgit/pyside/pyside-setup.git` 及各上游仓库），包含「仅限非商业使用」和「重新构建」或「从源码运行」LGPLv3 说明，页面本体不包含 `"LICENSE 许可全文"` 或 `"LGPL-3.0.txt 许可全文"`。随后遍历触发全部 8 个组件里的许可按钮，验证复用同一个 `LicenseDialog` 实例且覆盖全部 11 份 `LICENSE_NAMES` 正文。
5. `test_help_external_links_open_via_desktop_services`：打桩 `QDesktopServices`，点击左侧栏「GitHub 仓库 ↗」及组件外链按钮，验证收到对应 `QUrl`。
6. `test_theme_change_and_app_close_propagate_to_help_and_license_dialog`（Review Focus 5）：打开 `HelpWindow` 并打开一个 `LicenseDialog`，触发 `window.on_color_scheme_changed(Qt.ColorScheme.Dark)` 验证 `window.palette`、`help_window.palette`、`license_dialog.palette` 均为 `theme.DARK`。随后调用 `window.close()` 验证 `help_window` 与 `license_dialog` 均被关闭且 `window._help_window is None`。

- [ ] Step 2: 在 Windows 侧运行测试确认失败

Run (Windows `.ps1` via `-File`): `pytest tests/test_gui_app.py -k "help or theme_change" -v`
Expected: FAIL（`HelpWindow` 尚为旧单页 `QTextBrowser` 实现）。

- [ ] Step 3: 实现 `HelpWindow` 并更新 `src/z8aio_gui/app.py`

1. 在 `src/z8aio_gui/help_window.py` 实现 `HelpWindow`，严格按规格 5.1 与 5.2 实现左侧 200px 导航栏（品牌区 + 4 项互斥导航 + 底部仓库外链）和右侧 4 个滚动卡片页（功能列表带搜索与分类胶囊、使用步骤 3 步、刷机步骤提醒卡加 4 步与目录框、组件与许可 8 组件映射按钮），所有外链通过 `QDesktopServices.openUrl` 打开。
2. 在 `src/z8aio_gui/app.py` 从 `.help_window` 导入 `HelpWindow`，删除旧 `QT_SOURCE_URL`、`PYSIDE_SOURCE_URL`、`QT_NOTICE`、`UPSTREAM_ROWS`、`help_html()` 和内联 `HelpWindow` 类。同时保留 `App.show_help()`、`_forget_help()`、`_apply_theme()` 中对 `self._help_window.set_palette(palette)` 的调用以及 `closeEvent()` 对 `self._help_window.close()` 的调用。

- [ ] Step 4: 运行全量 GUI 与数据测试及 `ruff check` 验证通过

Run (Windows `.ps1` via `-File`): `pytest tests/test_gui_app.py -rs -q`
Run (WSL): `uv run pytest tests/test_gui_data.py tests/test_gui_controller.py -q && uv run ruff check src/z8aio_gui tests/test_gui_app.py tests/test_gui_data.py`
Expected: `tests/test_gui_app.py` 全过（仅保留 offscreen 无字体库的 1 项预期跳过），WSL 测试全过，`ruff check` 零告警。

- [ ] Step 5: 提交

```bash
git add src/z8aio_gui/help_window.py src/z8aio_gui/app.py tests/test_gui_app.py
git commit -m "feat(gui): replace single-page help browser with 4-page navigation HelpWindow"
```

---

### Task 5: Windows 截图自检、文档同步、exe 重编与隔离验收

Files:
- Modify: `docs/release-assets.md:30-95`
- Modify: `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md:90-150`
- Modify: `docs/analysis/gui-exe-build.md:1-145`
- Update (local build artifact, gitignored): `build/gui-data/`、`build/gui/z8-modfusion-gui-v0.0.1-win64.exe`、`build/gui/SHA256SUMS.txt`

Interfaces:
- Consumes: Task 1 到 Task 4 的完整代码与测试、`build/aio/Z_8_AIO_0406p1.patch` 与原厂 `Z_8_0311.bin`。
- Produces: 刷新后的 `build/gui-data/`、重编并验证通过的 `build/gui/z8-modfusion-gui-v0.0.1-win64.exe` 与 `build/gui/SHA256SUMS.txt`、无弹窗浅深色截图自检证据、同步更新的 3 份项目文档。

- [ ] Step 1: 刷新 `build/gui-data/` 并同步项目文档

1. 运行 `uv run python scripts/build_gui_data.py`，确认 `build/gui-data/licenses/` 包含全部 11 份许可与声明文件。
2. 更新 `docs/release-assets.md`：将图形界面程序内嵌许可由「八份」更新为「十一份」，补充 `fenestra-EXCEPTIONS.md`、`nfp-NOTICE.md` 与 `Octicons-MIT.txt` 说明。
3. 更新 `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`：在第六节和第十节简明加注「2026-12-12 修订：帮助窗口改为四页左侧导航卡片布局加独立许可弹窗，内嵌许可扩展为 11 份，详见 `docs/superpowers/specs/2026-12-12-gui-help-redesign-design.md`」。

- [ ] Step 2: 在 Windows 侧用无弹窗 `widget.grab()` 截取浅深色全部页面图片并目视检查

编写临时脚本到 `/tmp/opencode/grab_help_screens.py` 与 `/tmp/opencode/grab_help_screens.ps1`，在 Windows 侧以 `windows11` 样式构造 `HelpWindow` 和 `LicenseDialog`（不显示到桌面），抓取浅色与深色各 5 张图（4 个导航页 + 1 张 `fenestra-z8` 多文档 `LicenseDialog`）存到 `/tmp/opencode/help-screens/`。逐张用 `tools.read` 检查文字折行、圆角、对比度、按钮宽度、搜索栏对齐和滚动条外观。若发现版面瑕疵，回改 `theme.py` 或 `help_window.py` 并重跑 Task 4 测试与重新截屏确认。

- [ ] Step 3: 重编 Windows 单文件 exe 并在隔离目录跑通 `--verify-bundle --stock`

编写 `/tmp/opencode/build_and_verify_gui.ps1` 并用 `-File` 执行：
1. 调用 `scripts/build_gui_exe.ps1 -Mode onefile` 生成新版 `build/gui/z8-modfusion-gui-v0.0.1-win64.exe`。
2. 复制到干净的 Windows 临时目录，运行 `z8-modfusion-gui-v0.0.1-win64.exe --verify-bundle <report> --stock <Z_8_0311.bin>`。
3. 断言退出码 0，报告包含 `资源: PASS`、`界面: PASS`、`z8cardwav: PASS`、`生成: PASS (2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511)`。
4. 更新 `build/gui/SHA256SUMS.txt` 记录新 exe 的 SHA-256。

- [ ] Step 4: 更新 `docs/analysis/gui-exe-build.md` 并执行全套回归验证

1. 在 `docs/analysis/gui-exe-build.md` 记录本次重编日期（2026-12-12）、新 exe 字节数与 SHA-256、11 份内嵌许可清单以及帮助窗口无弹窗截图核对结论，同时明确写明「真实桌面双击交互核验待用户人工确认」。
2. 执行最终全套检查：
   - WSL: `uv run pytest tests/test_gui_data.py tests/test_gui_controller.py -q && uv run ruff check src/z8aio_gui scripts/build_gui_data.py tests/test_gui_data.py tests/test_gui_app.py`
   - Windows (`.ps1` via `-File`): `pytest tests/test_gui_app.py -rs -q`
   Expected: 全部 PASS，零告警。

- [ ] Step 5: 提交设计与文档更新（不碰工作区里未跟踪的其它文件）

```bash
git add docs/superpowers/specs/2026-12-12-gui-help-redesign-design.md docs/superpowers/plans/2026-12-12-gui-help-redesign.md docs/release-assets.md docs/superpowers/specs/2026-12-11-gui-toolkit-design.md docs/analysis/gui-exe-build.md
git commit -m "docs(gui): record help window redesign spec, plan, and rebuilt exe verification"
```