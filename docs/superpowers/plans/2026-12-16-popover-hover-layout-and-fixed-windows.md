# 说明卡片布局、悬停行为、窗口尺寸与工具改名实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复说明卡片名称行提前换行，把说明卡片改成只跟随鼠标，固定全部窗口尺寸，并把配套工具「后期 F LUT 包」改名为「视频后期 F LUT 包」。

**Architecture:** 名称标签按一行文字宽度设最小宽度。去掉 `ModelInfoPopover` 的锁定状态。各窗口用 `setFixedSize` 固定尺寸，主窗口高度仍由 `_apply_size_hint` 按内容计算。改名只动标题、说明文字和文档。

**Tech Stack:** Python 3.13，PySide6-Essentials 6.12.1，pytest 9，Nuitka 4.4.2（打包）。

**Spec:** `docs/superpowers/specs/2026-12-16-popover-hover-layout-and-fixed-windows-design.md`

## Global Constraints

- 不改固件内容、模型文件、`model-combinations.json`、`release-manifest.json`。冻结哈希不变。
- 说明卡片只显示文字，不改文字内容。
- 颜色只从 `theme.Palette` 取，不在控件里写内联样式表。
- GUI 测试用 `tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q`，全程离屏。数据测试用 `.venv/bin/pytest tests/test_gui_data.py -q`。
- 文档遵守 ASD-STE100 风格：短句，主动语态，不用破折号和分号。
- 在 `main` 上按任务提交，提交信息沿用仓库风格。

## Review Focus

1. 鼠标从问号按钮移进说明卡片内部再移出：卡片应在移出后关闭，在内部移动时保持显示。测试放在任务 1。
2. 主窗口先展开再收起：高度必须跟着内容缩回，不能被上一次的固定尺寸卡住。测试放在任务 2。
3. 帮助窗口内容在 860 × 620 里放不下时：滚动区仍可滚动，窗口不能被拖大。测试放在任务 2。
4. 改名后旧名字仍出现在用户可见的文字里：只允许出现在构建记录的历史条目中。测试放在任务 3。
5. 名称文字比可用宽度长（人为构造）：名称在可用宽度内换行，不裁切，不出现横向滚动条。测试放在任务 1。

---

### Task 1: 说明卡片名称行与悬停行为

**Files:**
- Modify: `src/z8aio_gui/widgets.py`（`ModelInfoPopover`、`_ModelHelpButton`、`ModelSelectorCard` 的问号处理）
- Test: `tests/test_gui_app.py`

**Interfaces:**
- Produces: `ModelInfoPopover.NAME_ROW_GAP = 6`；属性 `_name_rows: list[tuple[QLabel, int, QLabel | None]]`（名称标签、一行文字宽度、「默认」标签或 None）；方法 `_fit_name_rows(text_width: int) -> None`。`show_category(category_info: dict, anchor: QWidget)` 没有 `pin` 参数。删除 `is_pinned()` 和 `_pinned`。`_ModelHelpButton` 的信号改名为 `help_clicked = Signal(str, object)`。`variant_names()` 和 `default_tags()` 不变。

- [ ] **步骤 1：改写现有七个 popover 用例并新增三个用例**

所有 `popover.show_category(..., pin=True)` 和 `pin=False` 改为不带 `pin`。删除 `assert popover.is_pinned() is True` 这类断言。`test_model_selector_popover_shows_all_category_variants_and_closes_on_esc` 里点击后只断言 `popover.isVisible() is True`。

终审修复时补充：卡片已显示时再次显示的用例要在限高和不限高两种情况下都断言高度等于量出的需要高度。

新增：

```python
def test_popover_name_rows_stay_on_one_line_and_tag_follows_the_name(qapp, tmp_path, monkeypatch):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    for key, capped in (("qdata_veh", False), ("qdata_veh", True), ("744", False)):
        monkeypatch.setattr(popover, "_max_height", lambda _anchor, c=capped: 400 if c else 10**6)
        popover.show_category(selector._category_info(key), selector.help_button(key))
        QTest.qWait(1)
        for name in popover._name_labels:
            assert name.height() <= name.fontMetrics().height() + 2, (key, name.text())
        tags = popover.default_tags()
        assert len(tags) == 1
        first = popover._name_labels[0]
        assert tags[0].x() == first.x() + first.width() + widgets.ModelInfoPopover.NAME_ROW_GAP
    monkeypatch.setattr(popover, "_max_height", lambda _anchor: 10**6)


def test_popover_long_name_wraps_inside_the_row(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    info = json.loads((data / "model-info.json").read_text(encoding="utf-8"))
    info["categories"]["700"]["variants"]["opt"]["name"] = "人物优化版" * 12
    (data / "model-info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    popover.show_category(selector._category_info("700"), selector.help_button("700"))
    QTest.qWait(1)
    name = popover._name_labels[0]
    assert name.height() > name.fontMetrics().height() + 2
    assert name.width() <= popover._body_container.width()
    assert not popover._scroll.horizontalScrollBar().isVisible()


def test_popover_click_shows_at_once_and_leaving_hides(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    btn = selector.help_button("744")
    btn.click()
    QTest.qWait(1)
    assert popover.isVisible() is True
    QTest.mouseMove(btn, QPoint(btn.width() // 2, btn.height() // 2))
    QTest.qWait(260)
    assert popover.isVisible() is True
    QTest.mouseMove(popover, QPoint(20, 30))
    QTest.qWait(260)
    assert popover.isVisible() is True
    QTest.mouseMove(selector._combos["744"], QPoint(5, 5))
    QTest.qWait(260)
    assert popover.isVisible() is False
    assert not hasattr(popover, "is_pinned")
```

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k popover`
预期：FAIL，错误包含 `unexpected keyword argument 'pin'` 或 `AttributeError: ... _name_rows`。

- [ ] **步骤 3：改 `src/z8aio_gui/widgets.py`**

1. `ModelInfoPopover`：删除 `_pinned`、`is_pinned()` 和 `show_category` 的 `pin` 参数，删除锁定时的 `raise_`、`activateWindow`、`setFocus` 调用（保留 `show()`）。`schedule_hide` 无条件启动计时器，`_on_hide_timeout` 只检查 `underMouse()`。`keyPressEvent` 处理 Esc 和六个滚动键，滚动键只在 `self._scroll.verticalScrollBar().maximum() > minimum()` 时处理，不再看锁定状态。类的 docstring 改为「悬停 250 毫秒或点击显示，鼠标离开问号按钮和卡片后关闭，Esc 和点击外部也关闭」。终审修复时改为：点击问号按钮后保留 raise_、activateWindow 和 setFocus，把键盘焦点交给卡片。
2. 名称行：建名称标签时记录 `(name_label, text_width, tag)` 到 `self._name_rows`，其中 `text_width` 是 `name_label.ensurePolished()` 之后 `QFontMetricsF(name_label.font()).horizontalAdvance(name)` 的整数结果。保留 `name_row.addStretch(1)`。
3. 新增 `_fit_name_rows(text_width)`：对每一行算 `available = text_width`，有标签时再减去 `tag.ensurePolished()` 后的 `tag.sizeHint().width() + NAME_ROW_GAP`，然后 `name_label.setMinimumWidth(max(0, min(text_width_of_label, available)))`。
4. `show_category` 量高度前先调用 `_fit_name_rows(inner)`。限高后 `inner` 减去滚动条宽度时，再调用一次 `_fit_name_rows(inner)` 然后才重量。
5. `_ModelHelpButton`：信号改名 `help_clicked`。`ModelSelectorCard` 里连接改为 `help_btn.help_clicked.connect(self._on_help_clicked)`。`_on_help_hover_in`、`_on_hover_timeout` 删除对锁定的判断。`_on_help_clicked` 改为停悬停计时器后直接 `show_category`，不再切换关闭。

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q`
预期：全部 PASS。

- [ ] **步骤 5：提交**

```bash
git add -- src/z8aio_gui/widgets.py tests/test_gui_app.py
git commit -m "fix(gui): keep popover names on one line and show the popover only while hovered"
```

---

### Task 2: 窗口尺寸固定

**Files:**
- Modify: `src/z8aio_gui/app.py`（`_apply_size_hint`）
- Modify: `src/z8aio_gui/help_window.py`（`LicenseDialog.__init__`、`HelpWindow.__init__`，删除 `HELP_WINDOW_MIN_SIZE`）
- Modify: `src/z8aio_gui/shutter_sound.py`（`ShutterSoundDialog.__init__` 末尾两行）
- Test: `tests/test_gui_app.py`、`tests/test_gui_shutter_sound.py`

**Interfaces:**
- Produces: 四个窗口都满足 `minimumSize() == maximumSize() == size()`。主窗口宽度仍为 648。

- [ ] **步骤 1：写失败测试**

```python
def test_main_window_size_is_fixed_and_follows_content(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    for _ in range(3):
        qapp.processEvents()
        QTest.qWait(1)
    collapsed = app.size()
    assert app.minimumSize() == app.maximumSize() == collapsed
    app.model_selector.set_expanded(True)
    for _ in range(3):
        qapp.processEvents()
        QTest.qWait(1)
    expanded = app.size()
    assert app.minimumSize() == app.maximumSize() == expanded
    assert expanded.height() > collapsed.height()
    app.model_selector.set_expanded(False)
    for _ in range(3):
        qapp.processEvents()
        QTest.qWait(1)
    assert app.minimumSize() == app.maximumSize() == collapsed


def test_help_window_and_license_dialog_have_fixed_sizes(tmp_path, qapp):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    help_window = window = app.show_help()
    qapp.processEvents()
    assert window.minimumSize() == window.maximumSize() == QSize(*gui_help.HELP_WINDOW_SIZE)
    assert not hasattr(gui_help, "HELP_WINDOW_MIN_SIZE")
```

在 `tests/test_gui_shutter_sound.py` 里，找一个现成的构造 `ShutterSoundDialog` 的用例，在构造后加断言 `dialog.minimumSize() == dialog.maximumSize() == dialog.size()`。许可弹窗的断言加到 `tests/test_gui_app.py` 里现成的许可弹窗用例（搜索 `LicenseDialog(`）：`dialog.minimumSize() == dialog.maximumSize() == QSize(700, 520)`。

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k 'fixed or help_window_and_license'`
预期：FAIL。

- [ ] **步骤 3：改代码**

1. `App._apply_size_hint`：先 `self.setMinimumSize(0, 0)` 和 `self.setMaximumSize(16777215, 16777215)`，再 `adjustSize()` 和量 `target_h`（逻辑不变），最后 `target_h > 0` 时 `self.setFixedSize(self.width(), target_h)`，替换原来的 `resize`。保留 `setFixedWidth(WINDOW_WIDTH)`。
2. `HelpWindow.__init__`：`self.setFixedSize(*HELP_WINDOW_SIZE)`，删除 `setMinimumSize` 和常量 `HELP_WINDOW_MIN_SIZE`。
3. `LicenseDialog.__init__`：`self.setFixedSize(700, 520)`，删除 `setMinimumSize(520, 380)`。
4. `ShutterSoundDialog.__init__`：把 `self.setMinimumWidth(720)` 和末尾的 `self.resize(760, self.sizeHint().height())` 改为末尾 `self.setFixedSize(760, self.sizeHint().height())`。

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py tests/test_gui_shutter_sound.py -q`
预期：全部 PASS。

- [ ] **步骤 5：提交**

```bash
git add -- src/z8aio_gui/app.py src/z8aio_gui/help_window.py src/z8aio_gui/shutter_sound.py tests/test_gui_app.py tests/test_gui_shutter_sound.py
git commit -m "feat(gui): fix the size of every application window"
```

---

### Task 3: 工具改名与文档

**Files:**
- Modify: `src/z8aio_gui/companion_tools.py`、`src/z8aio_gui/help_window.py`（第 455 行附近的组件说明）
- Modify: `README.md`、`docs/release-user-guide.md`、`docs/release-assets.md`
- Test: `tests/test_gui_companion_tools.py`

- [ ] **步骤 1：写失败测试**

```python
def test_companion_tool_titles_use_the_video_post_name():
    titles = [spec.title for spec in COMPANION_TOOLS]
    assert "视频后期 F LUT 包（NikonFirmwarePatch）" in titles
    assert not any(title.startswith("后期 F LUT 包") for title in titles)
    descriptions = " ".join(entry.description for entry in gui_help.COMPONENTS)
    assert "视频后期 F LUT 包" in descriptions
    assert "另附后期 F LUT 包" not in descriptions
```

`tests/test_gui_companion_tools.py` 需要 `from z8aio_gui import help_window as gui_help`（文件顶部没有就加）。

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_companion_tools.py -q -k video_post`
预期：FAIL。

- [ ] **步骤 3：改名**

1. `src/z8aio_gui/companion_tools.py`：`title="视频后期 F LUT 包（NikonFirmwarePatch）"`。
2. `src/z8aio_gui/help_window.py`：组件说明里的「另附后期 F LUT 包」改为「另附视频后期 F LUT 包」。
3. `README.md` 第 41 行「发布的后期 F LUT 包」改为「发布的视频后期 F LUT 包」，第 78 行「一份后期 F LUT 压缩包」改为「一份视频后期 F LUT 压缩包」。
4. `docs/release-user-guide.md` 第 125 行和第 131 行的「后期 F LUT 包」改为「视频后期 F LUT 包」。
5. `docs/release-assets.md` 第 40 行的两处和第 96 行的一处「后期 F LUT 包」改为「视频后期 F LUT 包」。
6. 不改 `docs/analysis/` 下的历史记录和 `docs/superpowers/` 下的文档。

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_companion_tools.py tests/test_gui_app.py -q` 和 `.venv/bin/pytest tests/test_gui_data.py tests/test_release_tool.py -k 'not slow' -q`
预期：全部 PASS。

- [ ] **步骤 5：提交**

```bash
git add -- src/z8aio_gui/companion_tools.py src/z8aio_gui/help_window.py README.md docs/release-user-guide.md docs/release-assets.md tests/test_gui_companion_tools.py
git commit -m "feat(gui): rename the F LUT package tool to Video Post-Production F LUT Package"
```

---

### Task 4: 重建可执行文件并记录

**Files:**
- Modify: `docs/analysis/gui-exe-build.md`

- [ ] **步骤 1：重建数据目录并跑全部 GUI 与数据测试**

运行：`.venv/bin/python scripts/build_gui_data.py`，然后任务 2 步骤 4 和任务 3 步骤 4 的四条命令。预期全部 PASS。

- [ ] **步骤 2：构建到 `build/gui-verify`**

先确认 `tasklist.exe | grep -i z8-modfusion` 是否有实例在运行。`build/gui` 下的 exe 被占用时，构建命令加 `-OutDir "$(wslpath -w build/gui-verify)"`。读取日志末尾的大小和 SHA-256，核对 `43`。

- [ ] **步骤 3：隔离自检**

用 `/tmp/opencode/z8_verify_exe_task6.ps1` 的做法，把来源改为 `build\\gui-verify\\z8-modfusion-gui-v1.1.0-win64.exe`，报告写到 `build/gui-verify/selfcheck-report.txt`。预期退出码 0，六项 PASS，`build_id: 0xF9CAEA98`，`features: 34`，生成哈希 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`。

- [ ] **步骤 4：写构建记录**

在 `docs/analysis/gui-exe-build.md` 开头：现有的「本次构建」改为「前一版构建」，前面新增一条「本次构建（2026-12-16，说明卡片悬停显示、窗口尺寸固定与工具改名，Build ID `0xF9CAEA98`）：…」，写文件大小、SHA-256、43 个数据文件、内嵌 FFmpeg 哈希、自检退出码和耗时、生成哈希，再用短句列出本轮改动，并写明产物在 `build/gui-verify`，因为 `build/gui` 下的上一版仍在运行。第 4 行不用分号和破折号。日期行末尾追加「，2026-12-16 随说明卡片悬停显示与窗口尺寸固定重编」。

- [ ] **步骤 5：提交**

```bash
git add -- docs/analysis/gui-exe-build.md
git commit -m "build(gui): record the rebuilt exe with hover-only popover and fixed windows"
```
