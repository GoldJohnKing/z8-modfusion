"""对焦优化模型目录：7 个类别的版本、默认选择和文件事实，只有数据。

图形界面按这份目录列出类别和版本。固件 MAIN 不写模型，模型由存储卡上的文件提供
（设计 4.6、D10），所以这里没有 MAIN 偏移，也没有写入 MAIN 的函数。

- 类别、标签、默认版本、版本顺序和说明文字写在本文件里。
- 文件名、路径、大小、SHA-256 和来源取自 rules/card-assets.json，经
  card_assets.load_manifest() 读入，不在这里再写一遍。清单和目录对不上时，导入
  失败并报出对不上的版本。
- 版本顺序是界面上的显示顺序：默认版本在前，同类里版本新的在前，原厂最后。

鸟类 744 类的默认版本是 FIELD1（D16）。TRUNK1 和 FIELD1 的说明是 D17 的原文，
署名是 D18。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from . import card_assets

STOCK_VERSION = card_assets.STOCK_VERSION


@dataclass(frozen=True)
class Attribution:
    """模型的作者和出处（D18）。"""

    author: str  # 作者在社区里的名字
    community: str  # 发布模型的社区
    project: str  # 项目名
    url: str  # 发布帖的地址


@dataclass(frozen=True)
class Variant:
    """类别里的一个版本。原厂版本没有文件，文件各项是 None。"""

    variant: str  # 版本键，选择字典里的值
    label: str  # 简短标签
    card_name: str  # 投放到存储卡 FWEXT 目录时的固定文件名
    file: str | None = None  # 源文件名
    path: str | None = None  # 源文件相对 card-assets/ 的路径
    size: int | None = None
    file_sha256: str | None = None
    source: str | None = None  # 清单里的来源
    description: str | None = None  # 说明文字
    attribution: Attribution | None = None


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    card_name: str  # 这个类别的文件投放到 FWEXT 目录时用的固定文件名
    default_variant: str
    variants: dict[str, Variant]  # 按显示顺序


@dataclass(frozen=True)
class _Declaration:
    """手写的类别表。版本项是 (版本键, 标签, 说明, 署名)，按显示顺序排列。"""

    key: str
    label: str
    default: str
    versions: tuple[tuple[str, str, str | None, Attribution | None], ...]


_BIRD_AUTHOR = Attribution(
    author="残念ながら.",
    community="百度贴吧尼康吧",
    project="E7.5-preview",
    url="https://tieba.baidu.com/p/11307392932",
)

_DECLARATIONS: tuple[_Declaration, ...] = (
    _Declaration(
        "700", "人物", "opt", (("opt", "人 People", None, None), ("stock", "原厂", None, None))
    ),
    _Declaration(
        "740", "动物", "opt", (("opt", "动物 Animal", None, None), ("stock", "原厂", None, None))
    ),
    _Declaration(
        "744",
        "鸟类",
        "field1",
        (
            ("field1", "鸟 Bird (FIELD1)", "来自贴吧用户 残念ながら. 的另一款鸟类对焦模型，在 TRUNK1 的基础上减少了误报", _BIRD_AUTHOR),
            ("trunk1", "鸟 Bird (TRUNK1)", "来自贴吧用户 残念ながら. 的鸟类对焦模型，据测试是目前效果最好的模型", _BIRD_AUTHOR),
            ("v4", "鸟 Bird (V4)", None, None),
            ("v3_cal", "鸟 Bird (V3_CAL)", None, None),
            ("v3", "鸟 Bird (V3)", None, None),
            ("v2", "鸟 Bird (V2)", None, None),
            ("stock", "原厂", None, None),
        ),
    ),
    _Declaration(
        "750",
        "车辆",
        "cal",
        (
            ("cal", "车辆 Vehicle (CAL)", None, None),
            ("opt", "车辆 Vehicle", None, None),
            ("stock", "原厂", None, None),
        ),
    ),
    _Declaration(
        "754", "飞机", "opt", (("opt", "飞机 Airplane", None, None), ("stock", "原厂", None, None))
    ),
    _Declaration(
        "qdata_ani",
        "自动模式动物",
        "v2",
        (
            ("v2", "自动模式动物 Animal (V2)", None, None),
            ("cal", "自动模式动物 Animal (CAL)", None, None),
            ("v1", "自动模式动物 Animal (V1)", None, None),
            ("stock", "原厂", None, None),
        ),
    ),
    _Declaration(
        "qdata_veh",
        "自动模式车辆",
        "v2",
        (
            ("v2", "自动模式车辆 Vehicle (V2)", None, None),
            ("cal", "自动模式车辆 Vehicle (CAL)", None, None),
            ("v1", "自动模式车辆 Vehicle (V1)", None, None),
            ("stock", "原厂", None, None),
        ),
    ),
)


def build_categories(manifest: dict) -> dict[str, Category]:
    """按手写的类别表和卡上资源清单拼出目录，返回 {类别键: Category}。

    清单里每个模型类别的文件都要在类别表里有对应的版本，类别表里每个非原厂版本都要在
    清单里有文件。对不上时抛 ValueError，消息里有对不上的类别和版本。filmsim
    （ZF_GRAIN.BIN）不是模型类别，由 card_assets.place_selection() 的 zf_grain 参数
    决定，不进目录。manifest 不改动。
    """
    entries = {
        (entry["category"], entry["version"]): entry
        for entry in manifest["files"]
        if entry["category"] in card_assets.MODEL_CATEGORIES
    }
    card_names = {
        category: name for name, category in card_assets.CATEGORY_BY_CARD_NAME.items()
    }
    described: set[tuple[str, str]] = set()
    categories: dict[str, Category] = {}
    for decl in _DECLARATIONS:
        card_name = card_names[decl.key]
        variants: dict[str, Variant] = {}
        for version, label, description, attribution in decl.versions:
            if version == STOCK_VERSION:
                variants[version] = Variant(version, label, card_name)
                continue
            entry = entries.get((decl.key, version))
            if entry is None:
                raise ValueError(
                    f"the card asset manifest lists no file for model category "
                    f"{decl.key!r} version {version!r}"
                )
            described.add((decl.key, version))
            variants[version] = Variant(
                variant=version,
                label=label,
                card_name=card_name,
                file=PurePosixPath(entry["path"]).name,
                path=entry["path"],
                size=entry["size"],
                file_sha256=entry["sha256"],
                source=entry["source"],
                description=description,
                attribution=attribution,
            )
        order = list(variants)
        # variants 以版本为键，声明里重复的版本被后一项覆盖，键的集合里看不出来。
        # 所以拿顺序表的长度和声明的条数比。
        if len(order) != len(decl.versions):
            listed = [version for version, *_rest in decl.versions]
            repeated = sorted(
                {version for version in listed if listed.count(version) > 1}
            )
            raise ValueError(
                f"category {decl.key!r} lists version {repeated[0]!r} twice: "
                f"{listed}"
            )
        if not order or order[0] != decl.default or order[-1] != STOCK_VERSION:
            raise ValueError(
                f"category {decl.key!r} must list its default version {decl.default!r} "
                f"first and {STOCK_VERSION!r} last, found {order}"
            )
        categories[decl.key] = Category(
            decl.key, decl.label, card_name, decl.default, variants
        )
    for category, version in sorted(set(entries) - described):
        raise ValueError(
            f"the card asset manifest lists a file for model category {category!r} version "
            f"{version!r} that the catalog does not describe"
        )
    return categories


CATEGORIES: dict[str, Category] = build_categories(card_assets.load_manifest())

DEFAULT_SELECTION: dict[str, str] = {
    key: cat.default_variant for key, cat in CATEGORIES.items()
}


def normalize_selection(selection: dict[str, str] | None = None) -> dict[str, str]:
    """校验并补全模型选择字典，返回覆盖全部 7 类模型的规范字典。"""
    normalized = {key: cat.default_variant for key, cat in CATEGORIES.items()}
    if selection is None:
        return normalized
    for key, variant in selection.items():
        if key not in CATEGORIES:
            raise ValueError(f"unknown subject model category: {key!r}")
        if variant not in CATEGORIES[key].variants:
            raise ValueError(
                f"unknown variant {variant!r} for subject model category {key!r}; "
                f"expected one of {sorted(CATEGORIES[key].variants)}"
            )
        normalized[key] = variant
    return normalized


def combination_key(selection: dict[str, str] | None = None) -> str:
    """将模型选择规范化为确定性组合键（7 类模型按类别键升序）。"""
    norm = normalize_selection(selection)
    return "|".join(f"{key}:{norm[key]}" for key in sorted(CATEGORIES))
