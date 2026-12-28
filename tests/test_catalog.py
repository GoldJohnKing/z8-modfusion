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

# 类别键 -> (标签, kind, 拥有的卡名, 默认版本, 按显示顺序的版本键)。
CATEGORIES = {
    "700": ("人物", "replacement", ("PCNNP700.BIN",), "opt", ("opt", "stock")),
    "740": ("动物", "replacement", ("PCNNP740.BIN",), "opt", ("opt", "stock")),
    "750": ("车辆", "replacement", ("PCNNP750.BIN",), "opt", ("opt", "cal", "stock")),
    "754": ("飞机", "replacement", ("PCNNP754.BIN",), "opt", ("opt", "stock")),
    "qdata_ani": ("自动动物", "replacement", ("QDATA_ANI.BIN",), "v2", ("v2", "stock")),
    "qdata_veh": ("自动车辆", "replacement", ("QDATA_VEH.BIN",), "v2", ("v2", "stock")),
    "birdfind": ("飞鸟主路找鸟", "additive", ("BIRDFIND.BIN",), "opt", ("opt",)),
    "birdexam": ("飞鸟副路检查", "additive", ("BIRDEXAM.BIN",), "opt", ("opt",)),
    "m1u": ("自动主体高清", "additive", ("M1U480.BIN",), "m1u480_v3", ("m1u480_v3",)),
    "face_c2": ("人物高清变焦", "additive", ("FACE_C2.BIN",), "v2", ("v2",)),
    "facenp": ("VIP 人脸识别", "additive", ("FACENP.BIN",), "v4", ("v4",)),
    "a1a": ("面部防火墙", "additive", ("FACEMDL_A1A.BIN",), "v2", ("v2",)),
    "land5": ("五点关键点", "additive", ("LAND5MDL.BIN",), "v2", ("v2",)),
    "bodynp": ("躯干续追", "additive", ("BODYNP.BIN",), "compact89k", ("compact89k",)),
}

# 每个类别的简短标签，顺序同上。
VARIANT_LABELS = {
    "700": ("人 People", "原厂"),
    "740": ("动物 Animal", "原厂"),
    "750": ("车 Vehicle", "车 Vehicle (CAL)", "原厂"),
    "754": ("飞机 Airplane", "原厂"),
    "qdata_ani": ("自动动物 (V2)", "原厂"),
    "qdata_veh": ("自动车辆 (V2)", "原厂"),
    "birdfind": ("飞鸟主路 (BIRDFIND)",),
    "birdexam": ("飞鸟副路 (BIRDEXAM)",),
    "m1u": ("自动主体高清 (M1U480 V3)",),
    "face_c2": ("人物高清变焦 (V2)",),
    "facenp": ("VIP 人脸识别 (V4)",),
    "a1a": ("面部防火墙 (A1A V2)",),
    "land5": ("五点关键点 (V2)",),
    "bodynp": ("躯干续追 (Compact 89K)",),
}

DEFAULT_KEY = (
    "700:opt|740:opt|750:opt|754:opt|a1a:v2|birdexam:opt|birdfind:opt|"
    "bodynp:compact89k|face_c2:v2|facenp:v4|land5:v2|m1u:m1u480_v3|qdata_ani:v2|qdata_veh:v2"
)
MODEL_FILES = 15  # 清单里 14 个模型类别的文件数（750 有 opt 与 cal 两版）。ZF_GRAIN.BIN 不属于模型类别。


def _manifest() -> dict:
    return card_assets.load_manifest()


def test_catalog_lists_the_fourteen_categories_in_display_order():
    assert list(catalog.CATEGORIES) == list(CATEGORIES)
    for key, (label, kind, card_names, default, versions) in CATEGORIES.items():
        cat = catalog.CATEGORIES[key]
        assert (cat.key, cat.label, cat.kind, cat.card_names, cat.default_variant) == (
            key,
            label,
            kind,
            card_names,
            default,
        )
        assert tuple(cat.variants) == versions
        assert all(cat.variants[version].variant == version for version in versions)
        assert tuple(var.label for var in cat.variants.values()) == VARIANT_LABELS[key]
        for version, var in cat.variants.items():
            assert var.card_name == card_names[0], (key, version)


def test_default_selection_matches_catalog_defaults():
    assert catalog.CATEGORIES["750"].default_variant == "opt"
    assert catalog.DEFAULT_SELECTION["750"] == "opt"
    assert catalog.DEFAULT_SELECTION == {
        key: cat.default_variant for key, cat in catalog.CATEGORIES.items()
    }
    assert set(catalog.DEFAULT_SELECTION) == set(CATEGORIES)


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
            assert var.card_name == entry["card_name"]
            assert var.card_name in cat.card_names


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
    assert "filmsim" not in catalog.CATEGORIES


def test_stock_variants_carry_no_file():
    """replacement 类别的原厂版本没有文件；additive 类别没有原厂条目。"""
    for cat in catalog.CATEGORIES.values():
        if cat.kind == catalog.KIND_ADDITIVE:
            assert "stock" not in cat.variants
            continue
        stock = cat.variants["stock"]
        assert (
            stock.file,
            stock.path,
            stock.size,
            stock.file_sha256,
            stock.source,
        ) == (None, None, None, None, None)
        assert stock.card_name in cat.card_names


def test_normalize_selection_fills_the_defaults_and_rejects_unknown_versions():
    assert catalog.normalize_selection(None) == catalog.DEFAULT_SELECTION
    assert catalog.normalize_selection({}) == catalog.DEFAULT_SELECTION
    partial = catalog.normalize_selection({"750": "cal", "740": "stock"})
    assert partial == {**catalog.DEFAULT_SELECTION, "750": "cal", "740": "stock"}
    with pytest.raises(ValueError, match="unknown variant 'v9' for subject model category '750'"):
        catalog.normalize_selection({"750": "v9"})
    with pytest.raises(ValueError, match="unknown subject model category: '999'"):
        catalog.normalize_selection({"999": "opt"})


def test_combination_key_normalizes_and_sorts_categories():
    assert catalog.combination_key(None) == DEFAULT_KEY
    assert catalog.combination_key({}) == DEFAULT_KEY
    assert catalog.combination_key({"qdata_veh": "stock", "750": "cal"}) == (
        "700:opt|740:opt|750:cal|754:opt|a1a:v2|birdexam:opt|birdfind:opt|"
        "bodynp:compact89k|face_c2:v2|facenp:v4|land5:v2|m1u:m1u480_v3|qdata_ani:v2|"
        "qdata_veh:stock"
    )
    with pytest.raises(ValueError):
        catalog.combination_key({"750": "v9"})


@pytest.mark.parametrize("missing", [True, False], ids=["missing_file", "extra_file"])
def test_build_categories_refuses_a_manifest_that_disagrees_with_the_catalog(missing):
    manifest = copy.deepcopy(_manifest())
    cal = next(e for e in manifest["files"] if e["category"] == "750" and e["version"] == "cal")
    if missing:
        manifest["files"].remove(cal)
        expected = "cal"
    else:
        manifest["files"].append(
            {**cal, "version": "v9", "path": "ipu/PCNNP750_V9.BIN"}
        )
        expected = "v9"
    with pytest.raises(ValueError, match=expected):
        catalog.build_categories(manifest)


@pytest.mark.parametrize("broken", ["default_not_first", "stock_not_last"])
def test_build_categories_refuses_a_declaration_that_breaks_the_order_rule(
    monkeypatch, broken
):
    veh = catalog._DECLARATIONS[2]
    versions = veh.versions
    assert veh.key == "750" and len(versions) == 3
    if broken == "default_not_first":
        reordered = (versions[1], versions[0], versions[2])
        expected = "must list its default version 'opt' first"
    else:
        reordered = (versions[0], versions[2], versions[1])
        expected = "must list 'stock' last"
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(veh, versions=reordered),
        *catalog._DECLARATIONS[3:],
    )
    with pytest.raises(ValueError, match=expected):
        catalog.build_categories(_manifest(), declarations)


def test_build_categories_refuses_an_additive_declaration_that_lists_stock(monkeypatch):
    bf = catalog._DECLARATIONS[6]
    assert bf.key == "birdfind"
    versions = (*bf.versions, ("stock", "BIRDFIND.BIN", "原厂", None, None))
    declarations = (
        *catalog._DECLARATIONS[:6],
        dataclasses.replace(bf, versions=versions),
        *catalog._DECLARATIONS[7:],
    )
    with pytest.raises(ValueError, match="additive and cannot list a 'stock' version"):
        catalog.build_categories(_manifest(), declarations)


def test_build_categories_refuses_a_version_that_writes_a_foreign_card_name(monkeypatch):
    veh = catalog._DECLARATIONS[2]
    opt = veh.versions[0]
    assert opt[0] == "opt" and opt[1] == "PCNNP750.BIN"
    versions = (("opt", "PCNNP700.BIN", *opt[2:]), *veh.versions[1:])
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(veh, versions=versions),
        *catalog._DECLARATIONS[3:],
    )
    with pytest.raises(ValueError, match="expected one of"):
        catalog.build_categories(_manifest(), declarations)


def test_build_categories_refuses_a_declaration_that_lists_a_version_twice(monkeypatch):
    veh = catalog._DECLARATIONS[2]
    assert veh.key == "750"
    duplicated = (veh.versions[0], veh.versions[1], veh.versions[1], veh.versions[2])
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(veh, versions=duplicated),
        *catalog._DECLARATIONS[3:],
    )
    with pytest.raises(ValueError, match="lists version 'cal' twice"):
        catalog.build_categories(_manifest(), declarations)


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
