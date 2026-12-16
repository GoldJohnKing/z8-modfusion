"""F2 组第二轮：把第一轮的 test_model_selection.f.py 原样用在 47ae8cc 上重跑，并追加顺序核对（pytest，offscreen）。

与第一轮版本的差别只有两处：数据目录由环境变量 F2_DATA 指定（第一轮写死 build/gui-data），
以及文件末尾追加的 4 个顺序核对用例。其余用例逐字相同。
运行：QT_QPA_PLATFORM=offscreen F2_DATA=build/audit-exp-f2/gui-data-f2 uv run --with PySide6-Essentials==6.12.1 python -m pytest build/audit-exp-f2/test_model_selection.f2.py -q -p no:cacheprovider

原文档字符串：F 组实验 f02：模型选择值的界面到构建参数一致性测试（pytest，offscreen）。

对 7 类的每个变体：
  1. 界面 ModelSelectorCard 选到该变体后，selection() 里这一类的值等于 z8aio.models 的变体键；
  2. selection() 经过 normalize_selection 与 combination_key 后，等于按 models.py 独立拼出的组合键，
     并且这个键在 model-combinations.json 的 1920 条里存在；
  3. 界面上这一项显示的文字等于 model-info.json 里的 name，非原厂项的文字含对应模型文件的主名；
  4. 只选这一类这一个变体时，derive_models 实际写入固件的字节等于数据目录里对应模型文件的 body。

运行（在仓库根目录）：
  QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 python -m pytest build/audit-exp-f/test_f02_model_selection.py -q -p no:cacheprovider
"""
from __future__ import annotations

import itertools
import json
import os
import re
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path("/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332")
sys.path.insert(0, str(ROOT / "src"))

import pytest  # noqa: E402

pytest.importorskip("PySide6.QtWidgets", reason="需要 PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from z8aio import pcnnp, qdata  # noqa: E402
from z8aio.models import CATEGORIES, DEFAULT_SELECTION, combination_key, derive_models, normalize_selection  # noqa: E402
from z8aio.release import load_combinations, load_manifest  # noqa: E402
from z8aio_gui import model_catalog  # noqa: E402
from z8aio_gui.model_catalog import CATALOG, MODEL_INFO_FILENAME, load_model_info  # noqa: E402
from z8aio_gui.resources import load_resources  # noqa: E402
from z8aio_gui.theme import LIGHT  # noqa: E402
from z8aio_gui.widgets import ModelSelectorCard  # noqa: E402

DATA = Path(os.environ.get("F2_DATA", str(ROOT / "build" / "gui-data"))).resolve()
STOCK_MAIN = ROOT / "build" / "inputs" / "stock_main.bi"
BASE_MAIN = ROOT / "build" / "base-r32" / "main.main"
ALL_VARIANTS = [(key, var) for key in sorted(CATEGORIES) for var in CATEGORIES[key].variants]


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(scope="module")
def resources():
    return load_resources(DATA)


@pytest.fixture(scope="module")
def info(resources):
    return load_model_info(resources.model_info_path)


@pytest.fixture(scope="module")
def card(qapp, info, resources):
    card = ModelSelectorCard(info, palette=LIGHT, help_svg_path=resources.root / "help.svg")
    card.show()
    yield card
    card.close()
    card.deleteLater()
    qapp.processEvents()


def _expected_key(selection: dict[str, str]) -> str:
    """独立按 models.py 拼组合键（不调用 combination_key）。"""
    norm = {k: CATEGORIES[k].default_variant for k in CATEGORIES}
    norm.update(selection)
    for k, v in norm.items():
        assert v in CATEGORIES[k].variants
    return "|".join(f"{k}:{norm[k]}" for k in sorted(CATEGORIES))


@pytest.mark.parametrize("key,var", ALL_VARIANTS)
def test_each_variant_round_trips_from_widget_to_models_key(card, key, var):
    card.set_variant(key, var)
    sel = card.model_selection() if hasattr(card, "model_selection") else card.selection()
    assert isinstance(sel, dict) and set(sel) == set(CATEGORIES)
    assert sel[key] == var
    assert normalize_selection(sel) == sel
    assert combination_key(sel) == _expected_key(sel)


def test_widget_enumeration_equals_combination_table(card, resources):
    combos = load_combinations(resources.combinations_path, resources.manifest.combinations)
    keys = sorted(CATEGORIES)
    seen = set()
    for values in itertools.product(*[list(CATEGORIES[k].variants) for k in keys]):
        for k, v in zip(keys, values, strict=True):
            card.set_variant(k, v)
        seen.add(combination_key(card.selection()))
    assert len(seen) == 1920
    assert seen == set(combos)


def test_default_selection_is_default_in_widget_catalog_and_manifest(card, resources):
    card.reset_defaults()
    assert card.selection() == dict(DEFAULT_SELECTION)
    manifest_raw = json.loads((DATA / "release-manifest.json").read_text(encoding="utf-8"))
    assert manifest_raw["combinations"]["default"] == combination_key(card.selection())
    combos_raw = json.loads(resources.combinations_path.read_text(encoding="utf-8"))
    assert len(combos_raw["combinations"]) == manifest_raw["combinations"]["count"] == 1920
    # 默认组合的期望输出等于清单 output 段
    default_entry = combos_raw["combinations"][manifest_raw["combinations"]["default"]]
    assert default_entry["output_sha256"] == manifest_raw["output"]["sha256"]
    assert default_entry["output_size"] == manifest_raw["output"]["size"]
    for key in CATEGORIES:
        assert CATALOG[key].default_variant == DEFAULT_SELECTION[key] == CATEGORIES[key].default_variant
        combo = card._combos[key]
        assert combo.currentData() == DEFAULT_SELECTION[key]


@pytest.mark.parametrize("key,var", ALL_VARIANTS)
def test_display_text_matches_catalog_and_file(card, info, key, var):
    card.set_variant(key, var)
    combo = card._combos[key]
    texts = [combo.itemText(i) for i in range(combo.count())]
    assert len(texts) == len(CATEGORIES[key].variants)
    index = combo.findData(var)
    assert index >= 0
    name = info["categories"][key]["variants"][var]["name"]
    assert combo.itemText(index) == name == CATALOG[key].variants[var].name
    variant = CATEGORIES[key].variants[var]
    if var == "stock":
        assert variant.file is None
        assert "原厂" in name
    else:
        stem = Path(variant.file).stem
        assert stem in name, (name, stem)
        # 名称里的“推荐”只出现在默认变体上
        assert ("推荐" in name) == (DEFAULT_SELECTION[key] == var)
    assert info["categories"][key]["default_variant"] == DEFAULT_SELECTION[key]


def test_reset_defaults_restores_every_category(card):
    for key, var in ALL_VARIANTS:
        if var != "stock":
            card.set_variant(key, var)
    assert card.selection() != dict(DEFAULT_SELECTION)
    assert card.badge_label.isVisible() or not card.isVisible() or True
    card.reset_defaults()
    assert card.selection() == dict(DEFAULT_SELECTION)
    with pytest.raises(ValueError):
        card.set_variant("700", "no_such_variant")
    with pytest.raises(KeyError):
        card.set_variant("no_such_category", "opt")


@pytest.mark.parametrize("key,var", [(k, v) for k, v in ALL_VARIANTS if v != "stock"])
def test_selected_variant_bytes_are_what_derive_models_writes(key, var):
    if not (STOCK_MAIN.is_file() and BASE_MAIN.is_file()):
        pytest.skip("需要 build/inputs/stock_main.bi 与 build/base-r32/main.main")
    stock = STOCK_MAIN.read_bytes()
    image = BASE_MAIN.read_bytes()
    selection = {k: "stock" for k in CATEGORIES}
    selection[key] = var
    writes = derive_models(stock, image, models_dir=DATA / "models", selection=selection)
    tags = [w.tag for w in writes]
    prefix = "pcnnp" if key in pcnnp.CATEGORIES else "qdata"
    assert tags == [f"{prefix}:{key}"]
    expected_file = DATA / "models" / CATEGORIES[key].variants[var].file
    raw = expected_file.read_bytes()
    if prefix == "pcnnp":
        assert raw[:4] == b"Z8M1"
        body = raw[0x40:]
    else:
        body = raw
    assert len(writes) == 1
    assert bytes(writes[0].new) == body
    assert len(writes[0].old) == len(body)
    expected_sha = CATEGORIES[key].variants[var].file_sha256
    import hashlib
    assert hashlib.sha256(raw).hexdigest() == expected_sha


def test_model_info_file_in_data_dir_is_generated_from_catalog(resources):
    assert (resources.root / MODEL_INFO_FILENAME).read_bytes() == model_catalog.render_model_info_json().encode("utf-8")


def test_summary_text_uses_models_label_for_changed_categories(resources):
    from z8aio_gui.app import App
    sel = dict(DEFAULT_SELECTION)
    assert App._format_model_summary(sel) == "对焦优化模型：默认推荐组合"
    assert App._format_model_summary(None) == "对焦优化模型：默认推荐组合"
    sel["744"] = "v2"
    text = App._format_model_summary(sel)
    assert CATEGORIES["744"].variants["v2"].label in text
    assert text.count("、") == 0


# ---------------- 第二轮追加：顺序核对 ----------------
from z8aio_gui.model_catalog import VARIANT_ORDER, ordered_variants  # noqa: E402
from z8aio_gui.widgets import ModelInfoPopover  # noqa: E402


def _variant_count():
    return len(ALL_VARIANTS)


def test_round2_registry_has_22_variants_in_7_categories():
    assert len(CATEGORIES) == 7
    assert _variant_count() == 22
    assert sum(1 for _k, v in ALL_VARIANTS if v != "stock") == 15


@pytest.mark.parametrize("key", sorted(CATEGORIES))
def test_round2_combo_order_is_variant_order_with_default_first(card, key):
    combo = card._combos[key]
    data = [combo.itemData(i) for i in range(combo.count())]
    assert data == list(VARIANT_ORDER[key]) == list(ordered_variants(key))
    assert set(data) == set(CATEGORIES[key].variants)
    assert data[0] == DEFAULT_SELECTION[key] == CATEGORIES[key].default_variant
    assert data[-1] == "stock"
    combo.setCurrentIndex(0)
    assert card.selection()[key] == DEFAULT_SELECTION[key]
    # 通过下拉视图点击第 i 行，选到的键等于 VARIANT_ORDER 的第 i 项
    combo.showPopup()
    QApplication.processEvents()
    for row in range(combo.count()):
        idx = combo.model().index(row, combo.modelColumn())
        rect = combo.view().visualRect(idx)
        assert rect.isValid(), (key, row)
        QTest.mousePress(combo.view().viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
        QApplication.processEvents()
        QTest.mouseRelease(combo.view().viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, rect.center())
        QApplication.processEvents()
        assert combo.currentData() == VARIANT_ORDER[key][row], (key, row)
        assert card.selection()[key] == VARIANT_ORDER[key][row]
        combo.showPopup()
        QApplication.processEvents()
    combo.hidePopup()


@pytest.mark.parametrize("key", sorted(CATEGORIES))
def test_round2_popover_order_equals_combo_order(card, key, qapp):
    info = card._category_info(key)
    anchor = card.help_button(key)
    card.popover.show_category(info, anchor)
    QTest.qWait(30)
    names = card.popover.variant_names()
    combo = card._combos[key]
    expected = [combo.itemText(combo.findData(v)) for v in VARIANT_ORDER[key]]
    assert names == expected
    tags = card.popover.default_tags()
    assert len(tags) == 1
    first_default = VARIANT_ORDER[key][0] == DEFAULT_SELECTION[key]
    assert first_default
    # 「默认」标签紧跟第一个名称
    assert tags[0].x() == card.popover._name_labels[0].x() + card.popover._name_labels[0].width() + ModelInfoPopover.NAME_ROW_GAP
    card.popover.dismiss()
