"""模型目录测试（z8aio.catalog）。

真实数据只有入库的 rules/card-assets.json。合成清单由真实清单深拷贝后改写，不写文件。
"""

import copy
import dataclasses
import importlib.util
import inspect
from pathlib import PurePosixPath

import pytest

from z8aio import card_assets, catalog

# 类别键 -> (标签, 投放到 FWEXT 的固定文件名, 默认版本, 按显示顺序的版本键)。
CATEGORIES = {
    "700": ("人物", "PCNNP700.BIN", "opt", ("opt", "stock")),
    "740": ("动物", "PCNNP740.BIN", "opt", ("opt", "stock")),
    "744": (
        "鸟类",
        "PCNNP744.BIN",
        "field1",
        ("field1", "trunk1", "v4", "v3_cal", "v3", "v2", "stock"),
    ),
    "750": ("车辆", "PCNNP750.BIN", "cal", ("cal", "opt", "stock")),
    "754": ("飞机", "PCNNP754.BIN", "opt", ("opt", "stock")),
    "qdata_ani": ("自动模式动物", "QDATA_ANI.BIN", "v2", ("v2", "cal", "v1", "stock")),
    "qdata_veh": ("自动模式车辆", "QDATA_VEH.BIN", "v2", ("v2", "cal", "v1", "stock")),
}

# D17 的原文，逐字。
TRUNK1_DESCRIPTION = "来自贴吧用户 残念ながら. 的鸟类对焦模型，据测试是目前效果最好的模型"
FIELD1_DESCRIPTION = "来自贴吧用户 残念ながら. 的另一款鸟类对焦模型，在 TRUNK1 的基础上减少了误报"

# D18 的署名。
ATTRIBUTION = {
    "author": "残念ながら.",
    "community": "百度贴吧尼康吧",
    "project": "E7.5-preview",
    "url": "https://tieba.baidu.com/p/11307392932",
}

# 每个类别的简短标签，顺序同上。旧版本的标签沿用旧模块的写法，两个新版本同一格式。
VARIANT_LABELS = {
    "700": ("人 People", "原厂"),
    "740": ("动物 Animal", "原厂"),
    "744": (
        "鸟 Bird (FIELD1)",
        "鸟 Bird (TRUNK1)",
        "鸟 Bird (V4)",
        "鸟 Bird (V3_CAL)",
        "鸟 Bird (V3)",
        "鸟 Bird (V2)",
        "原厂",
    ),
    "750": ("车辆 Vehicle (CAL)", "车辆 Vehicle", "原厂"),
    "754": ("飞机 Airplane", "原厂"),
    "qdata_ani": (
        "自动模式动物 Animal (V2)",
        "自动模式动物 Animal (CAL)",
        "自动模式动物 Animal (V1)",
        "原厂",
    ),
    "qdata_veh": (
        "自动模式车辆 Vehicle (V2)",
        "自动模式车辆 Vehicle (CAL)",
        "自动模式车辆 Vehicle (V1)",
        "原厂",
    ),
}

DEFAULT_KEY = "700:opt|740:opt|744:field1|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2"
MODEL_FILES = 17  # 清单里 7 个模型类别的文件数。ZF_GRAIN.BIN 不属于模型类别。


def _manifest() -> dict:
    return card_assets.load_manifest()


def test_catalog_lists_the_seven_categories_in_display_order():
    assert list(catalog.CATEGORIES) == list(CATEGORIES)
    for key, (label, card_name, default, versions) in CATEGORIES.items():
        cat = catalog.CATEGORIES[key]
        assert (cat.key, cat.label, cat.card_name, cat.default_variant) == (
            key,
            label,
            card_name,
            default,
        )
        assert tuple(cat.variants) == versions
        assert all(cat.variants[version].variant == version for version in versions)
        assert tuple(var.label for var in cat.variants.values()) == VARIANT_LABELS[key]


def test_bird_default_is_field1():
    assert catalog.CATEGORIES["744"].default_variant == "field1"
    assert catalog.DEFAULT_SELECTION["744"] == "field1"
    assert catalog.DEFAULT_SELECTION == {
        key: cat.default_variant for key, cat in catalog.CATEGORIES.items()
    }


def test_bird_descriptions_are_the_d17_text_verbatim():
    bird = catalog.CATEGORIES["744"].variants
    assert bird["trunk1"].description == TRUNK1_DESCRIPTION
    assert bird["field1"].description == FIELD1_DESCRIPTION


def test_bird_attribution_is_d18():
    bird = catalog.CATEGORIES["744"].variants
    for version in ("trunk1", "field1"):
        got = bird[version].attribution
        assert got is not None, version
        assert vars(got) == ATTRIBUTION
    others = [
        var
        for cat in catalog.CATEGORIES.values()
        for version, var in cat.variants.items()
        if cat.key != "744" or version not in ("trunk1", "field1")
    ]
    assert len(others) == 22  # 全部 24 个版本减去鸟类的两个新版本
    assert all(var.attribution is None for var in others)
    assert all(var.description is None for var in others)


def test_file_facts_come_from_the_manifest():
    entries = {(e["category"], e["version"]): e for e in _manifest()["files"]}
    for key, cat in catalog.CATEGORIES.items():
        for version, var in cat.variants.items():
            if version == "stock":
                continue
            entry = entries[(key, version)]
            assert (var.file, var.path) == (
                PurePosixPath(entry["path"]).name,
                entry["path"],
            )
            assert var.size == entry["size"]
            assert var.file_sha256 == entry["sha256"]
            assert var.source == entry["source"]
            assert var.card_name == entry["card_name"] == cat.card_name


def test_every_model_file_in_the_manifest_is_a_catalog_variant():
    files = [
        (e["category"], e["version"])
        for e in _manifest()["files"]
        if e["category"] in card_assets.MODEL_CATEGORIES
    ]
    described = [
        (key, version)
        for key, cat in catalog.CATEGORIES.items()
        for version in cat.variants
        if version != "stock"
    ]
    assert len(files) == MODEL_FILES
    assert sorted(files) == sorted(described)
    assert "filmsim" not in catalog.CATEGORIES  # ZF_GRAIN.BIN 由 zf_grain 参数决定


def test_stock_variants_carry_no_file():
    for cat in catalog.CATEGORIES.values():
        stock = cat.variants["stock"]
        assert (
            stock.file,
            stock.path,
            stock.size,
            stock.file_sha256,
            stock.source,
        ) == (None, None, None, None, None)
        assert stock.card_name == cat.card_name


def test_normalize_selection_fills_the_defaults_and_rejects_unknown_versions():
    assert catalog.normalize_selection(None) == catalog.DEFAULT_SELECTION
    assert catalog.normalize_selection({}) == catalog.DEFAULT_SELECTION
    partial = catalog.normalize_selection({"744": "trunk1", "750": "stock"})
    assert partial == {**catalog.DEFAULT_SELECTION, "744": "trunk1", "750": "stock"}
    with pytest.raises(ValueError, match="unknown variant 'v9' for subject model category '744'"):
        catalog.normalize_selection({"744": "v9"})
    with pytest.raises(ValueError, match="unknown subject model category: '999'"):
        catalog.normalize_selection({"999": "opt"})


def test_combination_key_normalizes_and_sorts_categories():
    assert catalog.combination_key(None) == DEFAULT_KEY
    assert catalog.combination_key({}) == DEFAULT_KEY
    assert catalog.combination_key({"qdata_veh": "stock", "744": "v2"}) == (
        "700:opt|740:opt|744:v2|750:cal|754:opt|qdata_ani:v2|qdata_veh:stock"
    )
    with pytest.raises(ValueError):
        catalog.combination_key({"744": "v9"})


@pytest.mark.parametrize("missing", [True, False], ids=["missing_file", "extra_file"])
def test_build_categories_refuses_a_manifest_that_disagrees_with_the_catalog(missing):
    manifest = copy.deepcopy(_manifest())
    field1 = next(e for e in manifest["files"] if e["version"] == "field1")
    if missing:
        manifest["files"].remove(field1)
        expected = "field1"
    else:
        manifest["files"].append(
            {**field1, "version": "field2", "path": "ipu/PCNNP744_FIELD2.BIN"}
        )
        expected = "field2"
    with pytest.raises(ValueError, match=expected):
        catalog.build_categories(manifest)


@pytest.mark.parametrize("broken", ["default_not_first", "stock_not_last"])
def test_build_categories_refuses_a_declaration_that_breaks_the_order_rule(
    monkeypatch, broken
):
    """手写的类别表必须默认版本在前、原厂在后；写错时导入或重建都报错。"""
    bird = catalog._DECLARATIONS[2]
    versions = bird.versions
    assert bird.key == "744" and len(versions) == 7
    if broken == "default_not_first":
        reordered = (versions[1], versions[0], *versions[2:])
    else:
        reordered = (*versions[:-2], versions[-1], versions[-2])
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(bird, versions=reordered),
        *catalog._DECLARATIONS[3:],
    )
    monkeypatch.setattr(catalog, "_DECLARATIONS", declarations)
    with pytest.raises(ValueError, match="must list its default version 'field1' first"):
        catalog.build_categories(_manifest())


def test_build_categories_refuses_a_declaration_that_lists_a_version_twice(monkeypatch):
    """手写的类别表里同一个版本写两次时拒绝。

    variants 以版本为键，重复的版本会被后一项覆盖，比较键的集合发现不了；
    所以拿顺序表的长度和声明的条数比。
    """
    bird = catalog._DECLARATIONS[2]
    assert bird.key == "744"
    duplicated = (*bird.versions[:-1], bird.versions[2], bird.versions[-1])
    assert len(duplicated) == len(bird.versions) + 1
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(bird, versions=duplicated),
        *catalog._DECLARATIONS[3:],
    )
    monkeypatch.setattr(catalog, "_DECLARATIONS", declarations)

    with pytest.raises(ValueError, match="lists version 'v4' twice"):
        catalog.build_categories(_manifest())


def test_build_categories_leaves_the_manifest_untouched():
    manifest = copy.deepcopy(_manifest())
    before = copy.deepcopy(manifest)
    categories = catalog.build_categories(manifest)
    assert manifest == before
    assert categories == catalog.CATEGORIES


def test_catalog_writes_nothing_into_main():
    for name in (
        "derive_models",
        "derive_pcnnp",
        "derive_qdata",
        "iter_all_selections",
        "assert_models_applied",
        "body_offset",
    ):
        assert not hasattr(catalog, name), name
    source = inspect.getsource(catalog)
    assert "writeset" not in source
    assert "Write(" not in source
    for module in ("z8aio.models", "z8aio.pcnnp", "z8aio.qdata"):
        assert importlib.util.find_spec(module) is None, module
