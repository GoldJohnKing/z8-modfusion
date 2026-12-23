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
    "744": (
        "鸟类",
        "replacement",
        ("PCNNP744.BIN",),
        "v4",
        ("v4", "v5_1", "v5_384", "trunk1", "v3_cal", "v3", "v2", "stock"),
    ),
    "74r": ("飞鸟主路雷达", "additive", ("PCNNP74R.BIN",), "radar1", ("radar1",)),
    "750": ("车辆", "replacement", ("PCNNP750.BIN",), "cal", ("cal", "opt", "stock")),
    "754": ("飞机", "replacement", ("PCNNP754.BIN",), "opt", ("opt", "stock")),
    "qdata_ani": (
        "自动模式动物",
        "replacement",
        ("QDATA_ANI.BIN",),
        "v2",
        ("v2", "cal", "v1", "stock"),
    ),
    "qdata_veh": (
        "自动模式车辆",
        "replacement",
        ("QDATA_VEH.BIN",),
        "v2",
        ("v2", "cal", "v1", "stock"),
    ),
    "bird_c2": (
        "飞鸟高清",
        "additive",
        ("BIRD_C2.BIN",),
        "v5",
        ("v5", "v6", "v4l_576"),
    ),
    "m1u": (
        "自动主体高清",
        "additive",
        ("M1U384.BIN", "M1U480.BIN"),
        "m1u480_v3",
        ("m1u480_v3", "m1u384", "v4l_auto_576"),
    ),
    "face_c2": ("人物高清", "additive", ("FACE_C2.BIN",), "v2", ("v2",)),
    "birdnp": ("鸟眼精修", "additive", ("BIRDNP.BIN",), "v2", ("v2",)),
    "facenp": ("VIP 人脸识别", "additive", ("FACENP.BIN",), "v4", ("v4", "v3_pcs16")),
    "a1a": ("人脸 CPU 兜底", "additive", ("FACEMDL_A1A.BIN",), "v2", ("v2",)),
    "land5": ("人脸关键点", "additive", ("LAND5MDL.BIN",), "v2", ("v2",)),
    "bodynp": ("人体续追", "additive", ("BODYNP.BIN",), "compact89k", ("compact89k",)),
}

# 每个类别的简短标签，顺序同上。
VARIANT_LABELS = {
    "700": ("人 People", "原厂"),
    "740": ("动物 Animal", "原厂"),
    "744": (
        "鸟 Bird (V4)",
        "鸟 Bird (V5_1)",
        "鸟 Bird (V5_384)",
        "鸟 Bird (TRUNK1)",
        "鸟 Bird (V3_CAL)",
        "鸟 Bird (V3)",
        "鸟 Bird (V2)",
        "原厂",
    ),
    "74r": ("飞鸟主路雷达 (RADAR1)",),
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
    "bird_c2": ("飞鸟高清 (V5)", "飞鸟高清 (V6)", "飞鸟高清 (V4L_576)"),
    "m1u": (
        "自动主体高清 (M1U480_V3)",
        "自动主体高清 (M1U384)",
        "自动主体高清 (V4L_AUTO_576)",
    ),
    "face_c2": ("人物高清 (V2)",),
    "birdnp": ("鸟眼精修 (V2)",),
    "facenp": ("VIP 人脸识别 (V4)", "VIP 人脸识别 (V3_PCS16)"),
    "a1a": ("人脸 CPU 兜底 (V2)",),
    "land5": ("人脸关键点 (V2)",),
    "bodynp": ("人体续追 (COMPACT89K)",),
}

# m1u 的三个版本各自投放的卡名（一对多）；其余类别的版本都投放类别的唯一卡名。
M1U_CARD_NAMES = {
    "m1u480_v3": "M1U480.BIN",
    "m1u384": "M1U384.BIN",
    "v4l_auto_576": "M1U480.BIN",
}

# 上游的说明文字，逐字。
TRUNK1_DESCRIPTION = (
    "上游的原始高召回雷达骨干（BA2 校准前原始版，与贴吧 E7.5-preview 发布的同名文件相同；"
    "生产环境建议用飞鸟主路雷达的 RADAR1）。"
)
RADAR1_DESCRIPTION = (
    "TRUNK1 的 BA2 安全校准版：小鸟召回高、枯枝单眼误报为零，配 BIRD_C2 "
    "双 NPU 复核。相机内可在「稳健单路」与「高召回雷达」间切换。"
)

# 上游 YCX81/expeed7-models 的署名（TRUNK1 与 RADAR1）。
ATTRIBUTION = {
    "author": "YCX81",
    "community": "GitHub",
    "project": "expeed7-models",
    "url": "https://github.com/YCX81/expeed7-models",
}

DEFAULT_KEY = (
    "700:opt|740:opt|744:v4|74r:radar1|750:cal|754:opt|a1a:v2|bird_c2:v5|birdnp:v2|"
    "bodynp:compact89k|face_c2:v2|facenp:v4|land5:v2|m1u:m1u480_v3|qdata_ani:v2|qdata_veh:v2"
)
MODEL_FILES = 32  # 清单里 16 个模型类别的文件数。ZF_GRAIN.BIN 不属于模型类别。


def _manifest() -> dict:
    return card_assets.load_manifest()


def test_catalog_lists_the_sixteen_categories_in_display_order():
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
            expected = M1U_CARD_NAMES.get(version) if key == "m1u" else card_names[0]
            assert var.card_name == expected, (key, version)


def test_bird_default_is_v4():
    assert catalog.CATEGORIES["744"].default_variant == "v4"
    assert catalog.DEFAULT_SELECTION["744"] == "v4"
    assert catalog.DEFAULT_SELECTION == {
        key: cat.default_variant for key, cat in catalog.CATEGORIES.items()
    }
    assert set(catalog.DEFAULT_SELECTION) == set(CATEGORIES)


def test_m1u_owns_two_card_names_and_each_variant_writes_its_own():
    m1u = catalog.CATEGORIES["m1u"]
    assert m1u.kind == catalog.KIND_ADDITIVE
    assert m1u.card_names == ("M1U384.BIN", "M1U480.BIN")
    for version, card_name in M1U_CARD_NAMES.items():
        assert m1u.variants[version].card_name == card_name


def test_trunk1_and_radar1_descriptions_are_verbatim():
    assert catalog.CATEGORIES["744"].variants["trunk1"].description == TRUNK1_DESCRIPTION
    assert catalog.CATEGORIES["74r"].variants["radar1"].description == RADAR1_DESCRIPTION


def test_only_trunk1_and_radar1_carry_the_upstream_attribution():
    attributed = [
        (cat.key, version)
        for cat in catalog.CATEGORIES.values()
        for version, var in cat.variants.items()
        if var.attribution is not None
    ]
    assert attributed == [("744", "trunk1"), ("74r", "radar1")]
    for key, version in attributed:
        got = catalog.CATEGORIES[key].variants[version].attribution
        assert vars(got) == ATTRIBUTION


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
    assert "filmsim" not in catalog.CATEGORIES  # ZF_GRAIN.BIN 总是写入，不归选择管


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
        "700:opt|740:opt|744:v2|74r:radar1|750:cal|754:opt|a1a:v2|bird_c2:v5|birdnp:v2|"
        "bodynp:compact89k|face_c2:v2|facenp:v4|land5:v2|m1u:m1u480_v3|qdata_ani:v2|"
        "qdata_veh:stock"
    )
    with pytest.raises(ValueError):
        catalog.combination_key({"744": "v9"})


@pytest.mark.parametrize("missing", [True, False], ids=["missing_file", "extra_file"])
def test_build_categories_refuses_a_manifest_that_disagrees_with_the_catalog(missing):
    manifest = copy.deepcopy(_manifest())
    v5_1 = next(e for e in manifest["files"] if e["version"] == "v5_1")
    if missing:
        manifest["files"].remove(v5_1)
        expected = "v5_1"
    else:
        manifest["files"].append(
            {**v5_1, "version": "v5_9", "path": "ipu/PCNNP744_V5_9.BIN"}
        )
        expected = "v5_9"
    with pytest.raises(ValueError, match=expected):
        catalog.build_categories(manifest)


@pytest.mark.parametrize("broken", ["default_not_first", "stock_not_last"])
def test_build_categories_refuses_a_declaration_that_breaks_the_order_rule(
    monkeypatch, broken
):
    """手写的类别表必须默认版本在前、原厂在后；写错时导入或重建都报错。"""
    bird = catalog._DECLARATIONS[2]
    versions = bird.versions
    assert bird.key == "744" and len(versions) == 8
    if broken == "default_not_first":
        reordered = (versions[1], versions[0], *versions[2:])
        expected = "must list its default version 'v4' first"
    else:
        reordered = (*versions[:-2], versions[-1], versions[-2])
        expected = "must list 'stock' last"
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(bird, versions=reordered),
        *catalog._DECLARATIONS[3:],
    )
    monkeypatch.setattr(catalog, "_DECLARATIONS", declarations)
    with pytest.raises(ValueError, match=expected):
        catalog.build_categories(_manifest())


def test_build_categories_refuses_an_additive_declaration_that_lists_stock(monkeypatch):
    """additive 类别不许有原厂版本：给 74r 加一个 stock 条目时拒绝。"""
    radar = catalog._DECLARATIONS[3]
    assert radar.key == "74r"
    versions = (*radar.versions, ("stock", "PCNNP74R.BIN", "原厂", None, None))
    declarations = (
        *catalog._DECLARATIONS[:3],
        dataclasses.replace(radar, versions=versions),
        *catalog._DECLARATIONS[4:],
    )
    monkeypatch.setattr(catalog, "_DECLARATIONS", declarations)

    with pytest.raises(ValueError, match="additive and cannot list a 'stock' version"):
        catalog.build_categories(_manifest())


def test_build_categories_refuses_a_version_that_writes_a_foreign_card_name(monkeypatch):
    """版本声明的卡名必须属于类别拥有的卡名：让 744 的 v4 投 M1U384.BIN 时拒绝。"""
    bird = catalog._DECLARATIONS[2]
    v4 = bird.versions[0]
    assert v4[0] == "v4" and v4[1] == "PCNNP744.BIN"
    versions = (("v4", "M1U384.BIN", *v4[2:]), *bird.versions[1:])
    declarations = (
        *catalog._DECLARATIONS[:2],
        dataclasses.replace(bird, versions=versions),
        *catalog._DECLARATIONS[3:],
    )
    monkeypatch.setattr(catalog, "_DECLARATIONS", declarations)

    with pytest.raises(ValueError, match="does not own"):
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

    with pytest.raises(ValueError, match="lists version 'v5_384' twice"):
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
