# 图形界面改用 PySide6 的实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把界面层从 tkinter 换成 PySide6，做出和批准的演示稿一致的独立窗口程序，圆点和圆角没有锯齿，文字够大，帮助页有排版。

**Architecture:** `controller.py`、`resources.py`、数据目录组装和它们的测试不动。界面层重写成四个模块：`theme.py`（两套配色、样式表、系统主题、字体）、`widgets.py`（自绘的步骤条、状态点、拖放区、卡片、进度条）、`app.py`（两步向导、流程接线、弹窗、拖放、帮助窗口）、`__main__.py`（入口和打包自检）。后台任务用 `QThread` 加信号回主线程。

**Tech Stack:** Python 3.12+、PySide6-Essentials 6.12.1（Qt Widgets 加样式表，Qt Svg）、Nuitka 4.4.2（`--enable-plugin=pyside6`）、MSVC、uv。

**Spec:** `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`（2026-12-11 修订版）

## Global Constraints

- 冻结值、行为、输出目录、删除确认、完成提示、不显示固件版本，都和原设计相同。`controller.py` 的接口一个字不改：`check_input`、`inspect_out`、`delete_out`、`generate`、`write_fenestra`、`first_dropped_path`（注：该函数已在后续评审清理中移除）、`GenerationResult`、`STEP_LABELS`。
- 尺寸按演示稿的 1.5 倍：窗口宽 648 像素，标题 16.5 pt 粗体，正文和按钮 13 pt，辅助文字 11 pt，状态 12 pt，卡片标题 13 pt 粗体，等宽 10 pt。
- 不改仓库的 `pyproject.toml` 和 `uv.lock`。构建环境是 `tools-src/gui-build/`，依赖只有 `nuitka` 和 `PySide6-Essentials==6.12.1`，开发组加 `pytest`。不再依赖 sv-ttk 和 tkinterdnd2。
- 界面测试全程用 `QT_QPA_PLATFORM=offscreen`，任何平台都不弹窗口。测试文件在导入 PySide6 之前设置这个环境变量；PySide6 不可用时整份跳过。
- 许可：Qt 和 PySide6 是 LGPLv3。程序保持 Qt 的 DLL 为独立文件，随程序带许可声明，帮助窗口里写明。
- 开发时先在 Windows 上用 Python 直接跑自检和端到端生成，源码确认无误后再编译。编译前后的界面核对用 `QWidget.grab()` 截图，不往维护者桌面上弹窗口；只有最终人工验收才显示窗口，并且先说明。
- 测试沿用仓库约定：需要冻结输入或子模块的测试，缺文件即失败，不跳过。

## Review Focus

1. 拖进来的不是本地文件（比如浏览器里拖的一个链接）：忽略，不弹错误。测试在任务 4。
2. 拖进来的是文件夹：按路径处理，状态行显示「SHA-256 不匹配」。测试在任务 4。
3. 后台任务抛出未预期的异常：弹错误框，窗口不崩，仍可重新选择固件。测试在任务 4。
4. 系统主题在运行中切换：配色、样式表和帮助窗口跟着变，不用重启。测试在任务 4。
5. 生成期间点关闭：弹确认，取消则窗口留着。测试在任务 4。

---

### Task 1: 构建环境换成 PySide6

**Files:**
- Modify: `tools-src/gui-build/pyproject.toml`、`tools-src/gui-build/uv.lock`

**Interfaces:**
- Produces: `uv run --project tools-src/gui-build python`（带 PySide6-Essentials 6.12.1 和 pytest）。

- [ ] **Step 1: 改依赖并重新锁定**

`dependencies` 只留 `nuitka` 和 `PySide6-Essentials==6.12.1`，加 `[dependency-groups] dev = ["pytest>=9.2"]`。运行 `uv lock --project tools-src/gui-build` 和 `uv sync --project tools-src/gui-build`。

- [ ] **Step 2: 确认 offscreen 下能导入并建应用**

Run: `QT_QPA_PLATFORM=offscreen uv run --project tools-src/gui-build python -c "from PySide6.QtWidgets import QApplication; import PySide6; app = QApplication([]); print(PySide6.__version__)"`
Expected: 打印 `6.12.1`，没有报错。

- [ ] **Step 3: 确认环境里没有 numpy**

Run: `uv run --project tools-src/gui-build python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('numpy') is None else 1)"; echo $?`
Expected: `0`。

- [ ] **Step 4: 提交**

```bash
git add tools-src/gui-build/pyproject.toml tools-src/gui-build/uv.lock
git commit -m "build(gui): switch the build environment to PySide6-Essentials"
```

---

### Task 2: 配色、样式表和字体

**Files:**
- Rewrite: `src/z8aio_gui/theme.py`
- Test: `tests/test_gui_app.py`（新建，先只放主题部分）

**Interfaces:**
- Produces:
  - `Palette`（字段 `window`、`panel`、`border`、`text`、`secondary`、`hint`、`disabled`、`button`、`button_border`、`button_hover`、`accent`、`accent_hover`、`accent_text`、`accent_disabled`、`drop`、`drop_border`、`track`、`ok`、`bad`、`link`、`separator`、`idle`、`idle_text`）、`LIGHT`、`DARK`、`palette_for(mode)`。
  - `system_theme() -> str`：读 `QGuiApplication.styleHints().colorScheme()`，返回 `"light"` 或 `"dark"`。
  - `stylesheet(p: Palette) -> str`：整套样式表。
  - `apply_palette(app, mode) -> None`：设 `QPalette` 和 `app.setStyleSheet`。
  - `font(role: str) -> QFont`，`role` 取 `title`、`author`、`body`、`body_bold`、`small`、`status`、`step`、`step_num`、`card_title`、`card_body`、`mono`、`link`。
  - `body_family() -> str | None`：`Segoe UI Variable Text`、`Segoe UI` 里系统上确实有的第一个。

- [ ] **Step 1: 写失败测试**

```python
def test_palette_for_mode(): assert palette_for("dark") is DARK; assert palette_for("light") is LIGHT
def test_stylesheet_uses_the_palette():
    css = theme.stylesheet(theme.DARK)
    assert DARK.window in css and DARK.accent in css and DARK.drop_border in css
    assert "border-radius" in css and "dashed" in css
def test_system_theme_matches_qt(qapp):
    assert theme.system_theme() in ("light", "dark")
    expected = "dark" if qapp.styleHints().colorScheme() == Qt.ColorScheme.Dark else "light"
    assert theme.system_theme() == expected
def test_apply_palette_sets_stylesheet_and_colors(qapp):
    theme.apply_palette(qapp, "dark")
    assert DARK.window in qapp.styleSheet()
    assert qapp.palette().color(QPalette.ColorRole.Window).name() == QColor(DARK.window).name()
def test_fonts_are_real_and_sized(qapp):
    for role in theme.FONT_PT:
        f = theme.font(role)
        assert f.pointSize() == pytest.approx(theme.FONT_PT[role][0])
    family = theme.body_family()
    assert family is None or family in QFontDatabase.families()
```

- [ ] **Step 2: 运行确认失败** — Run: `uv run --project tools-src/gui-build python -m pytest tests/test_gui_app.py -q`，Expected: 全部失败（`theme.py` 里没有这些名字）。

- [ ] **Step 3: 实现 `theme.py`** — 样式表覆盖：`QWidget` 底色和字体、`QLabel#secondary`、`#hint`、`#link`、`QPushButton`（含 `:hover`、`:pressed`、`:disabled`）、`QPushButton#primary`、`QPushButton#icon`、`QProgressBar` 和 `::chunk`、`QWidget#card`、`QWidget#dropZone`、`QTextBrowser`。圆角统一 6 到 8 像素。

- [ ] **Step 4: 运行确认通过** — Run 同 Step 2，Expected: 全部 passed。

- [ ] **Step 5: 提交** — `git add src/z8aio_gui/theme.py tests/test_gui_app.py && git commit -m "feat(gui): add Qt palette, stylesheet, theme and fonts"`

---

### Task 3: 自绘控件

**Files:**
- Rewrite: `src/z8aio_gui/widgets.py`
- Test: `tests/test_gui_app.py`（追加）

**Interfaces:**
- Produces:
  - `Dot(color="")`：`set_color(color | None)`，固定边长 15 像素。
  - `StepIndicator(titles)`：`set_state(current, first_done)`、`set_palette(p)`、属性 `current`、`first_done`、`titles`。高 42 像素。
  - `DropZone()`：`QFrame`，`objectName` 是 `dropZone`，内容放进 `.layout`。
  - `Card()`：`QFrame`，`objectName` 是 `card`，内容放进 `.body`。
  - `ProgressBar()`：`set_fraction(f)`、属性 `fraction`，高 6 像素，不显示文字。
  - `LinkButton(text)`：`QPushButton`，`objectName` 是 `link`。

- [ ] **Step 1: 写失败测试（像素级，用 `grab()` 取图）**

```python
def _pixel(widget, dx, dy):
    img = widget.grab().toImage()
    return img.pixelColor(dx, dy).name()

def test_step_indicator_paints_antialiased_circles(qapp):
    ind = StepIndicator(("选择固件", "生成并校验")); ind.set_palette(LIGHT); ind.resize(600, 42)
    center = ind.grab().toImage().pixelColor(14, 21).name()
    assert center == QColor(LIGHT.accent).name()
    # 圆和文字的高由控件自己决定，背景必须是窗口底色
    assert _pixel(ind, 599, 41) == QColor(LIGHT.window).name()
def test_step_indicator_tracks_state(qapp):
    ind = StepIndicator(("甲", "乙"))
    assert (ind.current, ind.first_done) == (1, False)
    ind.set_state(2, True)
    assert (ind.current, ind.first_done) == (2, True)
    assert ind.grab().toImage().pixelColor(14, 21).name() == QColor(LIGHT.ok).name()
def test_dot_color(qapp):
    dot = Dot(); dot.resize(15, 15)
    assert dot.grab().toImage().pixelColor(7, 7).name() == QColor(LIGHT.window).name()
    dot.set_color("#ff0000")
    assert dot.grab().toImage().pixelColor(7, 7).name() == "#ff0000"
def test_progress_fraction(qapp):
    bar = ProgressBar(); bar.set_fraction(0.25)
    assert bar.fraction == 0.25 and bar.isTextVisible() is False and bar.height() <= 8
```

- [ ] **Step 2: 运行确认失败** — Run: `... -k "indicator or dot_color or progress_fraction"`，Expected: 全部失败。

- [ ] **Step 3: 实现 `widgets.py`** — 全部用 `QPainter` 开 `RenderHint.Antialiasing`。步骤条：半径 14 的圆，当前步用强调色，完成步用成功色并画对勾，未到的步用 `idle`；两步之间一条 1 像素分隔线；第二个圆靠右对齐。

- [ ] **Step 4: 运行确认通过** — Run 同 Step 2。

- [ ] **Step 5: 提交** — `git commit -m "feat(gui): add antialiased custom widgets"`

---

### Task 4: 主窗口和流程

**Files:**
- Rewrite: `src/z8aio_gui/app.py`
- Test: `tests/test_gui_app.py`（追加）

**Interfaces:**
- Consumes: Task 2、3；`controller` 的全部接口。
- Produces: `App(resources, out_dir, parent=None)`（`QWidget`，固定宽 648）；`HelpWindow(resources, parent=None)`（`QDialog`，`html()` 返回 HTML 全文）。
  - 只读：`current_step`、`step_one_done`、`progress_fraction`、`palette`、`is_generating`、`step_titles()`、`status_text()`、`step_text()`、`result_text()`。
  - 命令：`select_firmware()`、`handle_drop(urls)`、`generate()`、`reselect()`、`open_out_dir()`、`copy_hash()`、`show_help()`、`open_github()`。
  - 事件：`dragEnterEvent`、`dropEvent`、`closeEvent`。
  - 测试要替换的模块级名字：`app.QMessageBox`、`app.QFileDialog`、`app.QDesktopServices`。

- [ ] **Step 1: 写失败测试** — 一个 `_FakeMessageBox`（记录 `question`、`information`、`warning`、`critical`，`question` 的返回值可改），`_select(window, path)`（替换 `QFileDialog.getOpenFileName` 后调用 `select_firmware()` 并等到状态行出现文件名），`_wait_until(cond)`（循环 `processEvents`）。用例：构造（不 `show`）后宽 648、步骤标题正确、界面上没有固件版本；选对文件后状态行是「SHA-256 与期望值一致」且生成按钮可用，选错文件后是「SHA-256 不匹配」且按钮禁用；`handle_drop` 取第一个文件；确认删除、取消删除、`out` 是文件时弹错误；生成走完六步、结果卡片、完成提示；失败时卡片只有错误文字；`out` 不可写返回 2；`reselect` 回第一步；`copy_hash` 写剪贴板、`open_out_dir` 打开目录；`show_help` 的 HTML 含上游项目、仓库地址和许可全文；`open_github` 打开仓库地址；生成期间 `closeEvent` 弹确认，取消则窗口还在；后台抛异常时弹错误框且窗口还在；非本地 URL 和文件夹的拖放（见 Review Focus 1、2）；主题切换后 `palette` 变、帮助窗口跟着变。

- [ ] **Step 2: 运行确认失败** — Run: `... -k "not indicator and not dot_color and not progress_fraction and not theme and not palette and not stylesheet and not fonts"`，Expected: 全部失败。

- [ ] **Step 3: 实现 `app.py`** — 后台任务用 `QThread` 子类，`progress(str)` 和 `done(object)` 两个信号接回主线程。文件对话框用 `QFileDialog.getOpenFileName(self, "选择原厂固件", "", "固件包 (*.bin)")`。拖放：`setAcceptDrops(True)`，`dragEnterEvent` 只接受带本地文件 URL 的拖入。帮助窗口用 `QTextBrowser.setHtml`，HTML 内嵌样式并从配色取色。GitHub 按钮的图标从数据目录读 `github.svg`，按配色填色后用 `QSvgRenderer` 渲染成 `QIcon`。主题：`styleHints().colorSchemeChanged` 接到切换槽。

- [ ] **Step 4: 运行确认通过** — Run 同 Step 2。

- [ ] **Step 5: 提交** — `git commit -m "feat(gui): add the Qt two-step window and its flow"`

---

### Task 5: 入口和打包自检

**Files:**
- Rewrite: `src/z8aio_gui/__main__.py`
- Test: `tests/test_gui_app.py`（追加）

**Interfaces:**
- Produces: `main(argv=None) -> int`；`--verify-bundle <报告路径>` 的报告行：`资源: PASS|FAIL`、`界面: PASS|FAIL`（构造 `QApplication` 和 `App`，加载 SVG 图标）、`z8cardwav: PASS|FAIL`，外加 `argv0:` 和 `out:` 两行；`_startup_failed(exc)`。

- [ ] **Step 1: 写失败测试** — `main([])` 把 `out` 设在 exe 旁边并进入事件循环（替换 `QApplication.exec`）；资源缺失时弹 `critical` 并返回 2；`--verify-bundle` 返回 0 且报告有四项（`界面: PASS`）；报告目录不存在返回 2；拖拽库不可用不再有这一项；把 `__main__.py` 当顶层脚本跑能出报告；`_startup_failed` 在自检模式下写报告。

- [ ] **Step 2: 运行确认失败** → **Step 3: 实现** → **Step 4: 运行确认通过** → **Step 5: 提交** `git commit -m "feat(gui): add the Qt entry point and bundle self-check"`

---

### Task 6: 图标资源、数据目录和构建脚本

**Files:**
- Create: `assets/github.svg`；Delete: `assets/github.png`；Modify: `assets/README.md`、`scripts/build_gui_data.py`、`scripts/build_gui_exe.ps1`、`tests/test_gui_data.py`

- [ ] **Step 1: 写失败测试** — `tests/test_gui_data.py` 里 `test_build_data_stages_github_icon_when_present` 改成 `github.svg`；新增 `test_build_script_uses_qt_not_tk`：读 `scripts/build_gui_exe.ps1`，断言含 `--enable-plugin=pyside6`、`--noinclude-dlls=PySide6/opengl32sw`、`--include-qt-plugins`，不含 `tk-inter`、`sv_ttk`、`tkdnd`。
- [ ] **Step 2: 运行确认失败** → **Step 3: 实现**（SVG 用 Octicons 的 `mark-github` 路径，16×16 视图框；数据目录组装复制 `github.svg`；构建脚本去掉 Tcl/Tk、sv_ttk、tkdnd 的参数，加上 Qt 的四个参数）→ **Step 4: 运行确认通过** → **Step 5: 提交** `git commit -m "build(gui): ship an SVG GitHub icon and package Qt with Nuitka"`

---

### Task 7: 核对、构建和文档

**Files:**
- Create: `docs/analysis/gui-exe-build.md`；Modify: `docs/release-assets.md`、`docs/release-user-guide.md`、`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`（如实现中有偏离）

- [ ] **Step 1: 在 Windows 上用 Python 直接核对界面** — 开发用脚本（不进仓库）在真实的 windows 平台上构造 `App` 的七个状态，`grab()` 存成 PNG，和演示稿逐项对比；不 `show()`，不弹窗口。不过关就改到过关。
- [ ] **Step 2: 在 Windows 上用 Python 跑自检和端到端生成** — `python -m z8aio_gui --verify-bundle` 三项 PASS；`controller.generate` 用真实原厂包跑出 `2d923ca9…`。
- [ ] **Step 3: 编译单文件并自检** — 跑 `scripts/build_gui_exe.ps1 -Mode onefile`，把 exe 复制到本地临时目录再运行 `--verify-bundle`，三项 PASS；记录体积和 SHA-256；核对发布目录里有 `qwindows.dll`、`qmodernwindowsstyle.dll`、`qsvg.dll`、`qsvgicon.dll`，没有 `opengl32sw.dll`。
- [ ] **Step 4: 请维护者做界面验收** — 先说明会弹窗口，再显示。
- [ ] **Step 5: 写构建记录、补 Qt 许可说明** → **Step 6: 提交** `git commit -m "docs: record the PySide6 build and Qt licensing"`