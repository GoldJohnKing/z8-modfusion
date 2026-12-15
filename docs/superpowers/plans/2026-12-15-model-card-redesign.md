# 「自定义对焦优化模型」卡片样式改版实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按方案 B 重做「自定义对焦优化模型」卡片的标题行和分组面板，统一文字、排序和状态标签，并修复问号说明卡片的高度缺陷和标题行位移。

**Architecture:** 文字与顺序集中在 `model_catalog.py` 的 `VARIANT_ORDER` 表。样式规则写进 `theme.stylesheet`，控件只靠 objectName 和动态属性取样式。`ModelSelectorCard` 重建标题行和分组面板，`ModelInfoPopover` 改成滚动区并修正量高度的时机。

**Tech Stack:** Python 3.13，PySide6-Essentials 6.12.1（Qt 6.12.1），pytest 9，Nuitka 4.4.2（打包）。

**Spec:** `docs/superpowers/specs/2026-12-15-model-card-redesign-design.md`

## 全局约束

- 不改固件内容、模型文件、`model-combinations.json`、`release-manifest.json`。冻结哈希不变。
- 不改模型层 `z8aio.qdata`、`z8aio.pcnnp` 的类别名和版本名。
- 说明卡片只显示文字。
- 颜色只从 `theme.Palette` 取。新增样式规则写进 `theme.stylesheet`，不在控件里写内联样式表。`ModelInfoPopover.set_palette` 里针对说明卡片自身的规则除外。
- GUI 测试用 `tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q`，全程离屏。数据测试用 `.venv/bin/pytest tests/test_gui_data.py -q`。
- 文档遵守 ASD-STE100 风格：短句，主动语态，不用破折号和分号。
- 在 `main` 上按任务提交。提交信息沿用仓库风格，如 `feat(gui): ...`、`fix(gui): ...`。

## 评审关注点

1. 卡片折叠时问号卡片仍处于锁定状态。期望：卡片折叠后问号卡片随之关闭。测试放在任务 4。
2. 问号所在位置不在任何屏幕上（`QGuiApplication.screenAt` 返回空）。期望：回退到主屏幕计算高度上限，不崩溃。测试放在任务 4。
3. 问号卡片显示期间切换深色模式。期望：卡片继续显示，高度不变。测试放在任务 4。
4. 某个类型名称比其它名称长。期望：名称栏按最宽的名称对齐，所有下拉的左边缘在同一条线上。测试放在任务 3。
5. 生成固件期间调用 `set_controls_enabled(False)`。期望：标题按钮、恢复默认、下拉和问号按钮全部禁用，恢复后全部可用。测试放在任务 3。

---

### Task 1: 模型目录的文字与顺序

**Files:**
- Modify: `src/z8aio_gui/model_catalog.py`
- Test: `tests/test_gui_data.py`

**Interfaces:**
- Produces: `VARIANT_ORDER: dict[str, tuple[str, ...]]`，`ordered_variants(category_key: str) -> tuple[str, ...]`。`build_model_info_payload()` 按 `ordered_variants` 输出 `variants`，并在顺序表不是版本集合的排列或首项不是默认版本时抛 `ValueError`。

- [ ] **步骤 1：在 `tests/test_gui_data.py` 末尾写失败测试**

```python
def test_model_catalog_variant_order_is_newest_first_with_default_on_top():
    from z8aio_gui.model_catalog import VARIANT_ORDER, ordered_variants

    assert VARIANT_ORDER["744"] == ("v4", "v3_cal", "v3", "v2", "stock")
    assert VARIANT_ORDER["750"] == ("cal", "opt", "stock")
    assert VARIANT_ORDER["qdata_ani"] == ("v2", "cal", "v1", "stock")
    assert VARIANT_ORDER["qdata_veh"] == ("v2", "cal", "v1", "stock")
    assert VARIANT_ORDER["700"] == ("opt", "stock")
    for key, cat in CATEGORIES.items():
        assert set(ordered_variants(key)) == set(cat.variants)
        assert ordered_variants(key)[0] == cat.default_variant


def test_model_catalog_rejects_a_broken_variant_order(monkeypatch):
    import z8aio_gui.model_catalog as catalog

    monkeypatch.setitem(catalog.VARIANT_ORDER, "744", ("stock", "v4"))
    with pytest.raises(ValueError):
        catalog.build_model_info_payload()
```

- [ ] **步骤 2：在 `test_build_data_stages_models_combinations_and_model_info` 里补断言**

在现有断言之后加入：

```python
    assert info["groups"][0]["description"] == "自动模式下的对象类型检测模型"
    assert info["groups"][1]["description"] == "各类对焦主体的识别模型"
    assert info["categories"]["qdata_ani"]["label"] == "动物"
    assert info["categories"]["qdata_veh"]["label"] == "车辆"
    qdata = info["categories"]["qdata_ani"]["variants"]
    assert [qdata[k]["name"] for k in qdata] == [
        "动物 V2 (QDATA_ANI_V2，推荐)",
        "动物 CAL (QDATA_ANI_CAL)",
        "动物 V1 (QDATA_ANI)",
        "原厂动物模型",
    ]
    veh = info["categories"]["qdata_veh"]["variants"]
    assert [veh[k]["name"] for k in veh] == [
        "车辆 V2 (QDATA_VEH_V2，推荐)",
        "车辆 CAL (QDATA_VEH_CAL)",
        "车辆 V1 (QDATA_VEH)",
        "原厂车辆模型",
    ]
    for cat_key in CATEGORIES:
        assert list(info["categories"][cat_key]["variants"]) == list(ordered_variants(cat_key))
```

- [ ] **步骤 3：运行测试，确认失败**

运行：`.venv/bin/pytest tests/test_gui_data.py -q -k 'variant_order or build_data_stages'`
预期：FAIL，错误信息包含 `ImportError: cannot import name 'VARIANT_ORDER'`。

- [ ] **步骤 4：改 `src/z8aio_gui/model_catalog.py`**

1. `MODEL_GROUPS` 两条 `description` 改为设计 4.1 的两句。
2. `CATALOG["qdata_ani"].label` 改为「动物」，`CATALOG["qdata_veh"].label` 改为「车辆」。
3. 两个 QData 类别的 8 个 `name` 改为设计 4.1 表格里的写法。其它字段不动。
4. 在 `CATALOG` 之后加入：

```python
# 每个类别在下拉和说明卡片里的显示顺序：版本新的在前，同一版本的校准版在普通版之前，原厂最后。
VARIANT_ORDER: dict[str, tuple[str, ...]] = {
    "700": ("opt", "stock"),
    "740": ("opt", "stock"),
    "744": ("v4", "v3_cal", "v3", "v2", "stock"),
    "750": ("cal", "opt", "stock"),
    "754": ("opt", "stock"),
    "qdata_ani": ("v2", "cal", "v1", "stock"),
    "qdata_veh": ("v2", "cal", "v1", "stock"),
}


def ordered_variants(category_key: str) -> tuple[str, ...]:
    """返回该类别从上到下的版本键顺序。"""
    return VARIANT_ORDER[category_key]
```

5. `build_model_info_payload` 里，`for var_key in CATEGORIES[key].variants:` 改为 `for var_key in ordered_variants(key):`，并在循环前校验：`set(order) != set(cat.variants)` 或 `order[0] != cat.default_variant` 时 `raise ValueError(f"variant order invalid for category {key}")`。

- [ ] **步骤 5：运行测试，确认通过**

运行：`.venv/bin/pytest tests/test_gui_data.py -q`
预期：全部 PASS。

- [ ] **步骤 6：提交**

```bash
git add src/z8aio_gui/model_catalog.py tests/test_gui_data.py
git commit -m "feat(gui): order the model catalog newest first and shorten the QData names"
```

---

### Task 2: 卡片样式规则

**Files:**
- Modify: `src/z8aio_gui/theme.py`（`stylesheet` 函数）
- Test: `tests/test_gui_app.py`

**Interfaces:**
- Produces: `stylesheet(p)` 里新增这些选择器：`QPushButton#modelToggle`、`QLabel#modelStateBadge`、`QLabel#modelStateBadge[state="default"]`、`QLabel#modelStateBadge[state="custom"]`、`QPushButton#modelReset`、`QFrame#modelGroup`、`QFrame#modelDivider`、`QScrollArea#modelInfoScroll`。

- [ ] **步骤 1：在 `tests/test_gui_app.py` 写失败测试**

```python
def test_model_card_rules_live_in_the_theme_stylesheet():
    light = theme.stylesheet(theme.LIGHT)
    dark = theme.stylesheet(theme.DARK)
    title_pt, title_weight = theme.LABEL_FONT_PT["card_title"]
    for sheet in (light, dark):
        assert f"QPushButton#modelToggle" in sheet
        assert f"font-size: {title_pt:g}pt; font-weight: {theme.QSS_WEIGHTS[title_weight]};" in sheet
        for selector in (
            "QLabel#modelStateBadge[state=",
            "QPushButton#modelReset",
            "QFrame#modelGroup",
            "QFrame#modelDivider",
            "QScrollArea#modelInfoScroll",
            'QLabel#modelStateBadge[state="default"]',
            'QLabel#modelStateBadge[state="custom"]',
        ):
            assert selector in sheet
    assert f'QLabel#modelStateBadge[state="default"] {{ background-color: {theme.LIGHT.rail}; color: {theme.LIGHT.secondary};' in light
    assert f'QLabel#modelStateBadge[state="custom"] {{ background-color: {theme.LIGHT.accent_soft}; color: {theme.LIGHT.accent};' in light
    assert f"QFrame#modelGroup {{ background: {theme.LIGHT.window}; border: none; border-radius: 6px; }}" in light
    assert f"QFrame#modelGroup {{ background: {theme.DARK.window}; border: none; border-radius: 6px; }}" in dark
```

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k model_card_rules`
预期：FAIL，`AssertionError` 指向 `QPushButton#modelToggle`。

- [ ] **步骤 3：在 `theme.stylesheet` 的 QSS 末尾加一段**

把下面的规则加在 `QToolTip` 规则之后，标题字号取 `LABEL_FONT_PT["card_title"]`：

```
/* 自定义对焦优化模型卡片 */
QPushButton#modelToggle {{ border: none; background: transparent; padding: 0; text-align: left; font-size: {title_pt:g}pt; font-weight: {title_weight_css}; }}
QLabel#modelStateBadge {{ border-radius: 10px; padding: 0 8px; font-size: 10pt; }}
QLabel#modelStateBadge[state="default"] {{ background-color: {p.rail}; color: {p.secondary}; border: 1px solid {p.border}; }}
QLabel#modelStateBadge[state="custom"] {{ background-color: {p.accent_soft}; color: {p.accent}; border: 1px solid transparent; }}
QPushButton#modelReset {{ padding: 0 10px; font-size: 10.5pt; border-radius: 5px; }}
QFrame#modelGroup {{ background: {p.window}; border: none; border-radius: 6px; }}
QFrame#modelDivider {{ background: {p.border}; border: none; }}
QScrollArea#modelInfoScroll {{ background: transparent; border: none; }}
QScrollArea#modelInfoScroll > QWidget {{ background: transparent; }}
QScrollArea#modelInfoScroll > QWidget > QWidget {{ background: transparent; }}
```

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k model_card_rules`
预期：PASS。

- [ ] **步骤 5：提交**

```bash
git add src/z8aio_gui/theme.py tests/test_gui_app.py
git commit -m "feat(gui): add the focus model card rules to the theme stylesheet"
```

---

### Task 3: 卡片标题行与分组面板

**Files:**
- Modify: `src/z8aio_gui/widgets.py`（`ModelSelectorCard`，新增模块级 `_repolish`、`_render_chevron`）
- Test: `tests/test_gui_app.py`

**Interfaces:**
- Consumes: 任务 1 的 `ordered_variants`，任务 2 的样式选择器。
- Produces: `_repolish(widget: QWidget) -> None`（模块级，`CompanionToolsView._repolish` 改为调用它）；`_render_chevron(pointing: str, color: str, px: int = 12) -> QIcon`（`pointing` 取 `"right"` 或 `"down"`）；`ModelSelectorCard.HEADER_HEIGHT = 38`、`ROW_GAP = 8`、`PANEL_GAP = 12`；实例属性 `header: QWidget`、`_row_labels: dict[str, QLabel]`、`_panels: list[QFrame]`；`_toggle_button.text()` 在两种状态下都是 `MODEL_CARD_TITLE`，状态只体现在图标上；`_category_info(key)` 返回的字典多一个 `"group_title"` 键；删除 `_hint_label`。

- [ ] **步骤 1：改写现有三个用例，并新增四个用例**

改 `test_model_selector_expand_customize_and_reset`：

```python
        selector.set_expanded(True)
        qapp.processEvents()
        assert selector.badge_label.text() == "默认"
        assert selector.badge_label.property("state") == "default"
        assert selector.badge_label.isVisible() is True
        assert selector.reset_button.isHidden() is True

        selector.set_variant("744", "v3_cal")
        qapp.processEvents()
        assert selector.badge_label.text() == "自定义"
        assert selector.badge_label.property("state") == "custom"
        assert selector.reset_button.isVisible() is True

        selector.set_expanded(False)
        qapp.processEvents()
        assert selector.reset_button.isVisible() is True
        selector.reset_button.click()
        qapp.processEvents()
        assert selector.badge_label.text() == "默认"
        assert selector.reset_button.isHidden() is True
        assert selector.selection() == dict(DEFAULT_SELECTION)
```

改 `test_model_selector_new_title_and_two_groups_with_qdata_first`：

```python
        collapsed_icon = selector._toggle_button.icon().cacheKey()
        assert "自定义对焦优化模型" == selector._toggle_button.text()
        selector.set_expanded(True)
        qapp.processEvents()
        assert "自定义对焦优化模型" == selector._toggle_button.text()
        assert selector._toggle_button.icon().cacheKey() != collapsed_icon
        labels = [label.text() for label in selector.findChildren(QLabel)]
        assert "自动模式下的对象类型检测模型" in labels
        assert "各类对焦主体的识别模型" in labels
        assert "自动模式动物" not in labels
        assert labels.count("动物") == 2 and labels.count("车辆") == 2
        assert labels.index("对象分类模型") < labels.index("主体识别模型")
```

该用例后半段的 `assert "自动模式动物" in popover.title_text()` 改为 `assert "动物" in popover.title_text()`。`test_model_selector_popover_shows_all_category_variants_and_closes_on_esc` 里的 `assert "鸟类" in popover.title_text()` 不变。说明卡片标题带分组名是任务 4 的内容。

新增：

```python
def test_model_selector_header_geometry_is_stable_across_states(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    qapp.processEvents()
    selector = app.model_selector
    assert selector.header.height() == widgets.ModelSelectorCard.HEADER_HEIGHT == 38

    def box(widget):
        top_left = widget.mapTo(selector, QPoint(0, 0))
        return (top_left.x(), top_left.y(), widget.width(), widget.height())

    def geometry():
        return tuple(box(w) for w in (selector.header, selector._toggle_button, selector.badge_label))

    collapsed_default = geometry()
    collapsed_height = selector.height()
    selector.set_expanded(True)
    qapp.processEvents()
    expanded_default = geometry()
    selector.set_variant("744", "v3_cal")
    qapp.processEvents()
    expanded_custom = geometry()
    reset_expanded = box(selector.reset_button)
    selector.set_expanded(False)
    qapp.processEvents()
    collapsed_custom = geometry()
    assert collapsed_default == collapsed_custom == expanded_default == expanded_custom
    assert selector.height() == collapsed_height
    assert box(selector.reset_button) == reset_expanded
```

```python
def test_model_selector_rows_are_left_aligned_and_fill_width(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    assert len(selector._panels) == 2
    widths = set()
    for key, combo in selector._combos.items():
        label = selector._row_labels[key]
        help_btn = selector.help_button(key)
        panel = label.parentWidget().parentWidget()
        assert label.alignment() & Qt.AlignmentFlag.AlignLeft
        label_x = label.mapTo(selector, QPoint(0, 0)).x()
        assert label_x == panel.mapTo(selector, QPoint(0, 0)).x() + 14
        assert combo.x() - (label.x() + label.width()) == widgets.ModelSelectorCard.ROW_GAP
        assert help_btn.x() - (combo.x() + combo.width()) == widgets.ModelSelectorCard.ROW_GAP
        assert combo.height() == 32
        widths.add(label.width())
    assert len(widths) == 1
    assert widths.pop() <= label.fontMetrics().horizontalAdvance("动物") + 8


def test_model_selector_aligns_labels_to_the_widest_name(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    info = json.loads((data / "model-info.json").read_text(encoding="utf-8"))
    info["categories"]["754"]["label"] = "飞机飞机"
    (data / "model-info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    left_edges = {combo.x() for combo in selector._combos.values()}
    assert left_edges == {selector._combos["754"].x()}
    assert selector._row_labels["754"].width() == selector._row_labels["700"].width()


def test_model_selector_combo_lists_newest_first(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    from z8aio_gui.model_catalog import ordered_variants
    for key, combo in selector._combos.items():
        assert [combo.itemData(i) for i in range(combo.count())] == list(ordered_variants(key))
        assert combo.currentIndex() == 0
        assert "推荐" in combo.itemText(0)
    ani = selector._combos["qdata_ani"]
    assert [ani.itemText(i) for i in range(ani.count())] == [
        "动物 V2 (QDATA_ANI_V2，推荐)",
        "动物 CAL (QDATA_ANI_CAL)",
        "动物 V1 (QDATA_ANI)",
        "原厂动物模型",
    ]
    assert selector._row_labels["qdata_ani"].text() == "动物"


def test_model_selector_disable_and_restore_controls(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    selector.set_controls_enabled(False)
    controls = [selector._toggle_button, selector.reset_button, *selector._combos.values(), *selector._help_buttons.values()]
    assert all(not w.isEnabled() for w in controls)
    selector.set_controls_enabled(True)
    assert all(w.isEnabled() for w in controls)
```

测试文件已经导入了 `widgets`，用例里直接写 `widgets.ModelSelectorCard`。`header`、`_row_labels`、`_panels` 按任务 3 的接口使用。

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k model_selector`
预期：FAIL，错误包含 `AttributeError: 'ModelSelectorCard' object has no attribute 'header'`。

- [ ] **步骤 3：重写 `ModelSelectorCard`**

模块级辅助：

```python
def _repolish(widget: QWidget) -> None:
    """动态属性改了要让样式表重新套一遍。"""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
```

`CompanionToolsView._repolish` 的方法体改为调用 `_repolish(widget)`。`_render_chevron` 用 QPainter 在 1x 和 2x 的透明 QPixmap 上画实心等腰三角形（右指：顶点在右；下指：顶点在下），返回带两种像素比的 QIcon。

`ModelSelectorCard` 的结构：

1. 类常量 `HEADER_HEIGHT = 38`、`ROW_GAP = 8`、`PANEL_GAP = 12`。
2. `self.body.setContentsMargins(14, 0, 14, 0)`。
3. 标题行 `self.header = QWidget()`，objectName `row`，`setFixedHeight(HEADER_HEIGHT)`。QHBoxLayout 边距 0，间距 8。依次放：
   - `self._toggle_button = QPushButton(MODEL_CARD_TITLE)`，objectName `modelToggle`，flat，`setIconSize(QSize(12, 12))`，PointingHand。点击切换展开。
   - `self.badge_label = QLabel("默认")`，objectName `modelStateBadge`，`setFixedHeight(22)`，尺寸策略 Maximum/Fixed，属性 `state="default"`。
   - `addStretch(1)`。
   - `self.reset_button = QPushButton("恢复默认")`，objectName `modelReset`，`setFixedHeight(26)`，PointingHand，点击 `reset_defaults`。
4. 分隔线 `self._divider = QFrame()`，objectName `modelDivider`，`setFixedHeight(1)`。
5. 展开区 `self._content = QWidget()`（objectName `row`），QVBoxLayout 边距 `(0, 0, 0, 0)`，间距 0。先加分隔线，再加 `panels = QWidget()`（objectName `row`），QVBoxLayout 边距 `(0, 12, 0, 12)`，间距 `PANEL_GAP`。
6. 每个分组一个 `panel = QFrame()`，objectName `modelGroup`，记入 `self._panels`。QVBoxLayout 边距 `(10, 14, 12, 14)`，间距 8。分组有标题时先放一行 `head`（objectName `row`，QHBoxLayout 边距 0，间距 10）：标题 QLabel（role `model_group_title`）和副标题 QLabel（role `model_group_desc`，tone `hint`），都用 `Qt.AlignmentFlag.AlignVCenter` 加入，末尾 `addStretch(1)`。
7. 每个类别一行 `row`（objectName `row`，QHBoxLayout 边距 0，间距 `ROW_GAP`），直接加进该分组 panel 的 QVBoxLayout：
   - `label = QLabel(cat_info.get("label") or cat.label)`，role `card_body`，`AlignLeft | AlignVCenter`，尺寸策略 Maximum/Fixed，记入 `self._row_labels[key]`。
   - 下拉：高 32，条目按 `ordered_variants(key)` 加入，默认项选中。
   - 问号按钮不变。
   全部行建完后，取所有名称 `sizeHint().width()` 的最大值，对每个名称 `setFixedWidth(最大值)`。
8. `set_expanded(expanded)`：设图标（展开 `"down"`，折叠 `"right"`），分隔线和展开区随状态显示，折叠时停悬停计时器并 `popover.dismiss()`，`updateGeometry()`，发 `toggled`。标题文字不变。
9. `_update_custom_badge()`：按 `is_customized()` 设文字（「自定义」或「默认」）、属性 `state`（`"custom"` 或 `"default"`），调用 `_repolish(self.badge_label)`，`reset_button.setVisible(customized)`。
10. `set_palette(palette)`：用 `_render_chevron` 按 `palette.text` 重新渲染两种状态的图标并按当前状态设置，问号图标不变，`popover.set_palette(palette)`。删除所有内联样式表和 `_hint_label`。
11. `_category_info(key)`：在返回的字典里加 `"group_title"`，取 `model_info["groups"]` 里包含该类别的分组的 `title`，找不到时为空字符串。

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q`
预期：全部 PASS。

- [ ] **步骤 5：提交**

```bash
git add src/z8aio_gui/widgets.py tests/test_gui_app.py
git commit -m "feat(gui): redesign the focus model card header and group panels"
```

---

### Task 4: 说明卡片

**Files:**
- Modify: `src/z8aio_gui/widgets.py`（`ModelInfoPopover`）
- Test: `tests/test_gui_app.py`

**Interfaces:**
- Consumes: 任务 1 的 `ordered_variants`，任务 2 的 `QScrollArea#modelInfoScroll`，任务 3 的 `_category_info()["group_title"]`。
- Produces: 模块级 `_screen_at(global_pos: QPoint) -> QScreen | None`（只调用 `QGuiApplication.screenAt`，测试可替换）。`ModelInfoPopover.SCROLLBAR_WIDTH = 10`、`SCREEN_MARGIN = 8`、`MAX_HEIGHT_INSET = 32`；属性 `_scroll: QScrollArea`（objectName `modelInfoScroll`，`widgetResizable=True`，无框，横向滚动条 AlwaysOff，纵向 AsNeeded）；方法 `_screen(global_pos: QPoint) -> QScreen | None`（`_screen_at` 为空时返回主屏幕）、`_max_height(anchor: QWidget) -> int`（锚点所在屏幕可用高度减 `MAX_HEIGHT_INSET`，没有屏幕时返回 `10**6`）、`_needed_height(text_width: int) -> tuple[int, int]`（返回卡片总高度和正文高度）、`variant_names() -> list[str]`（按显示顺序返回各版本名称）、`default_tags() -> tuple[QLabel, ...]`（所有 objectName 为 `popoverDefaultTag` 的标签）。`show_category` 签名不变。

- [ ] **步骤 1：写失败的回归测试和功能测试**

先把任务 3 留下的两处标题断言改成精确标题：`assert "动物" in popover.title_text()` 改为 `assert popover.title_text() == "对象分类模型 · 动物模型说明"`，`assert "鸟类" in popover.title_text()` 改为 `assert popover.title_text() == "主体识别模型 · 鸟类模型说明"`。再在 `tests/test_gui_app.py` 加：

```python
def _visible_labels(popover):
    return [lb for lb in popover.findChildren(QLabel) if lb.isVisible()]


def _labels_fit(popover) -> bool:
    body = popover._body_container
    needed = popover._body_layout.totalHeightForWidth(body.width())
    return body.height() >= needed and all(
        lb.height() >= lb.heightForWidth(lb.width()) for lb in _visible_labels(popover)
    )


def test_popover_reshown_while_visible_keeps_full_height(qapp, tmp_path, monkeypatch):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    monkeypatch.setattr(popover, "_max_height", lambda _anchor: 10**6)
    btn = selector.help_button("744")
    popover.show_category(selector._category_info("744"), btn, pin=False)
    qapp.processEvents()
    assert popover.height() == popover._needed_height(popover._body_container.width())[0]
    # 卡片已显示时再次显示（悬停后再点击，或换一个问号），高度必须仍然正确
    popover.show_category(selector._category_info("744"), btn, pin=True)
    qapp.processEvents()
    assert popover.isVisible() is True
    assert _labels_fit(popover)
    popover.show_category(selector._category_info("qdata_ani"), selector.help_button("qdata_ani"), pin=True)
    qapp.processEvents()
    assert _labels_fit(popover)


def test_popover_height_is_capped_to_screen_and_scrolls(qapp, tmp_path, monkeypatch):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    monkeypatch.setattr(popover, "_max_height", lambda _anchor: 400)
    popover.show_category(selector._category_info("744"), selector.help_button("744"), pin=True)
    qapp.processEvents()
    assert popover.height() == 400
    assert popover._scroll.verticalScrollBar().isVisible() is True
    assert popover._body_container.height() > popover._scroll.viewport().height()
    assert _labels_fit(popover)


def test_popover_title_and_order_follow_the_group_and_variant_order(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    popover.show_category(selector._category_info("qdata_ani"), selector.help_button("qdata_ani"), pin=True)
    qapp.processEvents()
    assert popover.title_text() == "对象分类模型 · 动物模型说明"
    assert popover.variant_names() == [
        "动物 V2 (QDATA_ANI_V2，推荐)",
        "动物 CAL (QDATA_ANI_CAL)",
        "动物 V1 (QDATA_ANI)",
        "原厂动物模型",
    ]
    assert [tag.text() for tag in popover.default_tags()] == ["默认"]
    popover.show_category(selector._category_info("744"), selector.help_button("744"), pin=True)
    qapp.processEvents()
    assert popover.title_text() == "主体识别模型 · 鸟类模型说明"
    assert popover.variant_names()[0].startswith("鸟类 V4")
    assert popover.variant_names()[-1] == "原厂鸟类模型"
    assert [tag.text() for tag in popover.default_tags()] == ["默认"]


def test_popover_falls_back_to_the_primary_screen(qapp, tmp_path, monkeypatch):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    monkeypatch.setattr(widgets, "_screen_at", lambda _pos: None)
    monkeypatch.setattr(popover, "_position_near", lambda _anchor: None)
    popover.show_category(selector._category_info("700"), selector.help_button("700"), pin=True)
    qapp.processEvents()
    assert popover.isVisible() is True
    assert popover._max_height(selector.help_button("700")) == qapp.primaryScreen().availableGeometry().height() - 32


def test_popover_closes_when_the_card_collapses_and_survives_theme_change(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    popover.show_category(selector._category_info("744"), selector.help_button("744"), pin=True)
    qapp.processEvents()
    height = popover.height()
    app.on_color_scheme_changed(Qt.ColorScheme.Dark)
    qapp.processEvents()
    assert popover.isVisible() is True and popover.height() == height
    selector.set_expanded(False)
    qapp.processEvents()
    assert popover.isVisible() is False


def test_popover_stays_inside_the_screen(qapp, tmp_path):
    data, _stock = _fake_data(tmp_path)
    app = gui_app.App(load_resources(data), tmp_path / "out")
    app.show()
    screen = app.screen().availableGeometry()
    app.move(screen.right() - app.width() + 200, screen.bottom() - 120)
    selector = app.model_selector
    selector.set_expanded(True)
    qapp.processEvents()
    popover = selector.popover
    popover.show_category(selector._category_info("700"), selector.help_button("700"), pin=True)
    qapp.processEvents()
    geo = popover.frameGeometry()
    assert geo.left() >= screen.left() + 8 and geo.right() <= screen.right() - 8
    assert geo.top() >= screen.top() + 8 and geo.bottom() <= screen.bottom() - 8
    assert geo.right() < selector.help_button("700").mapToGlobal(QPoint(0, 0)).x()
```

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k popover`
预期：FAIL，错误包含 `AttributeError: ... has no attribute '_scroll'`。

- [ ] **步骤 3：改 `ModelInfoPopover`**

1. 类常量：`SCROLLBAR_WIDTH = 10`（与样式表里 `QScrollBar:vertical { width: 10px }` 一致，加注释指向那条规则）、`SCREEN_MARGIN = 8`、`MAX_HEIGHT_INSET = 32`。
2. 布局：`_layout` 里放 `_title_label`，再放 `self._scroll = QScrollArea()`（objectName `modelInfoScroll`，`setWidgetResizable(True)`，`setFrameShape(NoFrame)`，横向 `ScrollBarAlwaysOff`，纵向 `ScrollBarAsNeeded`），`_body_container` 改为 `_scroll.setWidget(...)`。`_body_container` 保持 objectName `row`。正文宽度由滚动区决定，不再依赖卡片宽度。
3. `show_category`：
   - 标题：`group_title = str(category_info.get("group_title", ""))`，有分组名时 `f"{group_title} · {cat_label}模型说明"`，否则沿用 `f"{cat_label}模型说明"`。
   - 版本顺序：`cat_key in VARIANT_ORDER` 时用 `ordered_variants(cat_key)`，否则用 `variants_info` 的键顺序。
   - 名称行改成 QHBoxLayout：名称标签后可放 `QLabel("默认")`（objectName `popoverDefaultTag`），条件是 `var_key == category_info.get("default_variant", DEFAULT_SELECTION.get(cat_key))`。名称行的控件都加进一个 `fresh: list[QWidget]` 列表。
   - 建完正文后先 `for w in fresh: w.show()`，再量高度。
   - 量高度：`self.ensurePolished()`。`inner = POPOVER_WIDTH - 2 * frameWidth() - 左右边距`。`total, body_h = self._needed_height(inner)`。`max_h = self._max_height(anchor)`。若 `total` 大于 `max_h`，`inner -= SCROLLBAR_WIDTH` 后重量一次，`total = min(total, max_h)`。`self._body_container.setMinimumHeight(body_h)`，`self.setFixedHeight(total)`。
   - 其余（定位、装过滤器、`show`、锁定时的 `raise_/activateWindow/setFocus`）不变。
4. `_needed_height(text_width)`：`chrome = 上下边距之和 + _layout.spacing() + 2 * frameWidth()`；`title_h = _title_label.heightForWidth(text_width)`；`body_h = _body_layout.totalHeightForWidth(text_width)`；返回 `(chrome + title_h + body_h, body_h)`。
5. 模块级 `_screen_at(global_pos)` 只调用 `QGuiApplication.screenAt(global_pos)`。`_screen(global_pos)`：`_screen_at(global_pos) or QGuiApplication.primaryScreen()`。`_max_height(anchor)`：先算锚点右上角的全局坐标，取 `_screen` 返回的屏幕的 `availableGeometry().height() - MAX_HEIGHT_INSET`。没有屏幕时返回 `10**6`。
6. `_position_near(anchor)`：沿用现有逻辑，把 `self.sizeHint().height()` 换成 `self.height()`。右侧放不下时放到问号左侧。
7. `set_palette`：在卡片自身的样式表里加 `QFrame#benchmarkPopover QLabel#popoverDefaultTag {{ background-color: {accent_soft}; color: {accent}; border: none; border-radius: 8px; padding: 0 6px; font-size: 9.5pt; }}`。
8. 新增 `variant_names()` 和 `default_tags()`，按正文布局顺序返回。

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q`
预期：全部 PASS。

- [ ] **步骤 5：提交**

```bash
git add src/z8aio_gui/widgets.py tests/test_gui_app.py
git commit -m "fix(gui): keep the model info popover full height and inside the screen"
```

---

### Task 5: 帮助窗口说明与用户文档

**Files:**
- Modify: `src/z8aio_gui/help_window.py`（对焦优化模型分组的 `note`）
- Modify: `README.md`（第 54 行附近那条说明）
- Modify: `docs/feature-catalog.md`（第 65 行那一段）
- Modify: `docs/release-user-guide.md`（第 152 行那条）
- Test: `tests/test_gui_app.py`

- [ ] **步骤 1：写失败测试**

```python
def test_help_feature_note_mentions_the_newest_first_order():
    notes = [
        group.note
        for group in gui_help.FEATURE_GROUPS
        if group.note and group.note.startswith("以上模型的优化权重")
    ]
    assert len(notes) == 1
    assert "下拉按版本从新到旧排列，默认推荐在最上面" in notes[0]
    assert "问号说明卡片只显示文字说明" in notes[0]
```

- [ ] **步骤 2：运行测试，确认失败**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q -k newest_first`
预期：FAIL。

- [ ] **步骤 3：改文字**

1. `help_window.py` 的 `note` 改为：「以上模型的优化权重由 YCX81 与 RdWing 提供。可在第一步页面按类别自定义模型版本或切回原厂，下拉按版本从新到旧排列，默认推荐在最上面。问号说明卡片只显示文字说明。」
2. `README.md` 那条改为：「鸟类默认采用姿态均衡版（`PCNNP744_V4`），车辆默认采用阈值校准版（`PCNNP750_CAL`），自动模式动物与自动模式车辆默认采用推荐版本 `QDATA_ANI_V2` 与 `QDATA_VEH_V2`。在图形界面第一步展开「自定义对焦优化模型」，可以在「对象分类模型」和「主体识别模型」两组中按需切换版本或恢复原厂。下拉按版本从新到旧排列，默认推荐在最上面。折叠时标题旁显示「默认」，改动后显示「自定义」和「恢复默认」。问号按钮弹出纯文字说明。详见 [功能清单](docs/feature-catalog.md)。」
3. `docs/feature-catalog.md` 第 65 行改为：「图形界面第一步的「自定义对焦优化模型」卡片展开后，先显示「对象分类模型」（动物、车辆，副标题「自动模式下的对象类型检测模型」），再显示「主体识别模型」（人物、动物、鸟类、车辆、飞机，副标题「各类对焦主体的识别模型」）。每个类别都可以在原厂和修改版之间切换，下拉按版本从新到旧排列，默认推荐在最上面。点击每行右侧问号弹出的模型说明卡片只显示文字，不包含图片，顺序与下拉相同。」
4. `docs/release-user-guide.md` 第 152 行那句改为：「图形界面每行右侧问号弹出的模型说明卡片只显示文字，不包含图片。下拉和说明卡片都按版本从新到旧排列，默认推荐在最上面。」

- [ ] **步骤 4：运行测试，确认通过**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py -q`
预期：全部 PASS。运行 `.venv/bin/pytest tests/test_release_tool.py -k doc_ -q`，预期 PASS。

- [ ] **步骤 5：提交**

```bash
git add src/z8aio_gui/help_window.py README.md docs/feature-catalog.md docs/release-user-guide.md tests/test_gui_app.py
git commit -m "docs: describe the redesigned focus model card"
```

---

### Task 6: 重建数据目录、构建可执行文件并记录

**Files:**
- Modify: `docs/analysis/gui-exe-build.md`（开头新增一条「本次构建」）
- Test: 无新增

- [ ] **步骤 1：重建 GUI 数据目录**

运行：`.venv/bin/python scripts/build_gui_data.py`
预期：输出 `wrote .../build/gui-data`，`build/gui-data/model-info.json` 里的 `qdata_ani` 标签为「动物」。

- [ ] **步骤 2：运行全部 GUI 与数据测试**

运行：`tools-src/gui-build/.venv/bin/python -m pytest tests/test_gui_app.py tests/test_gui_companion_tools.py tests/test_gui_shutter_sound.py tests/test_gui_shutter_audio.py -q`
预期：全部 PASS。
运行：`.venv/bin/pytest tests/test_gui_data.py tests/test_gui_controller.py -m 'not slow' -q`
预期：全部 PASS。

- [ ] **步骤 3：构建 Windows 可执行文件**

先把一段 PowerShell 写成 `.ps1` 文件再用 `-File` 执行。先尝试默认输出目录，被占用时加 `-OutDir` 到 `build\\gui-verify`：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

预期：日志末尾打印文件大小和 SHA-256，内嵌数据 43 个文件全部一致，内嵌 FFmpeg 哈希不变。

- [ ] **步骤 4：隔离自检**

把上一轮的 `z8_verify_new_exe.ps1` 的做法重复一遍：复制新 exe 和 `Z_8_0311.bin` 到 Windows 临时目录，运行 `--verify-bundle <report> --stock <bin>`，检查退出码为 0，报告里资源、界面、配套工具、z8cardwav、ffmpeg、生成六项都是 PASS，生成哈希等于 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`。把报告存为 `build/gui-verify/selfcheck-report.txt`（输出到 `build/gui` 时存到 `build/gui/selfcheck-report.txt`）。完成后删除临时目录。

- [ ] **步骤 5：写构建记录**

在 `docs/analysis/gui-exe-build.md` 开头把现有「本次构建」改为「前一版构建」，并在它前面新增一条「本次构建（2026-12-15 夜间，对焦优化模型卡片改版，Build ID `0xF9CAEA98`）：…」，内容照抄步骤 3 和 4 得到的数字：文件大小、SHA-256、自检退出码和耗时、生成哈希，并用一句话列出本轮界面改动。

- [ ] **步骤 6：提交**

```bash
git add docs/analysis/gui-exe-build.md
git commit -m "build(gui): record the rebuilt exe with the redesigned focus model card"
```

---

## 自检记录

- 设计 4.1 到 4.6 每一节都对应到一个任务：4.1 任务 1，4.2 任务 2 和 3，4.3 任务 4，4.4 任务 5 和 6，4.5 分布在任务 1、3、4、5，4.6 任务 6。
- 类型与签名：`ordered_variants`（任务 1）在任务 3 和 4 使用；`_category_info()["group_title"]`（任务 3）在任务 4 使用；`_needed_height`、`_max_height`（任务 4）在任务 4 的测试里使用。
- 评审关注点五条都各有测试。
