"""对焦优化模型目录：14 个类别的版本、默认选择和文件事实，只有数据。

图形界面按这份目录列出类别和版本。固件 MAIN 不写模型，模型由存储卡上的文件提供，
所以这里没有 MAIN 偏移，也没有写入 MAIN 的函数。

- 类别、标签、种类（replacement 或 additive）、默认版本、版本顺序和说明文字写在
  本文件里。
- 文件名、路径、大小、SHA-256 和来源取自 rules/card-assets.json，经
  card_assets.load_manifest() 读入，不在这里再写一遍。清单和目录对不上时，导入
  失败并报出对不上的版本。
- 版本顺序是界面上的显示顺序：默认版本在前，同类里版本新的在前，原厂最后
  （仅 replacement 类别有原厂，additive 类别总是放置所选版本）。
- replacement 类别替换固件里的原厂权重，可以选「原厂」不放文件；additive 类别是
  固件里没有的增强模型，功能启停靠相机 Z8 扩展设置里的菜单（bird-af 成对网络、
  副路高清加速、人脸优先与注册）。

全部模型的出处是 YCX81/expeed7-models（提交 4b5f8cd，CC BY-NC-SA 4.0 加摄影商用
例外）。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from . import card_assets

STOCK_VERSION = card_assets.STOCK_VERSION
KIND_REPLACEMENT = card_assets.KIND_REPLACEMENT
KIND_ADDITIVE = card_assets.KIND_ADDITIVE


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
    card_name: str  # 这个版本投放到的 FWEXT 固定文件名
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
    kind: str  # KIND_REPLACEMENT 或 KIND_ADDITIVE
    card_names: tuple[str, ...]  # 这个类别拥有的 FWEXT 固定文件名
    default_variant: str
    variants: dict[str, Variant]  # 按显示顺序


@dataclass(frozen=True)
class _Declaration:
    """手写的类别表。版本项是 (版本键, 卡名, 标签, 说明, 署名)，按显示顺序排列。"""

    key: str
    label: str
    kind: str
    default: str
    versions: tuple[tuple[str, str, str, str | None, Attribution | None], ...]


_DECLARATIONS: tuple[_Declaration, ...] = (
    _Declaration(
        "700",
        "人物",
        KIND_REPLACEMENT,
        "opt",
        (
            ("opt", "PCNNP700.BIN", "人 People", None, None),
            ("stock", "PCNNP700.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "740",
        "动物",
        KIND_REPLACEMENT,
        "opt",
        (
            ("opt", "PCNNP740.BIN", "动物 Animal", None, None),
            ("stock", "PCNNP740.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "750",
        "车辆",
        KIND_REPLACEMENT,
        "opt",
        (
            ("opt", "PCNNP750.BIN", "车 Vehicle", None, None),
            (
                "cal",
                "PCNNP750.BIN",
                "车 Vehicle (CAL)",
                "按机身 950 阈值校准：离线评测大目标车辆检出率高约 4.5 个百分点、误报高约 0.5 个百分点；尚未实机验证。",
                None,
            ),
            ("stock", "PCNNP750.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "754",
        "飞机",
        KIND_REPLACEMENT,
        "opt",
        (
            ("opt", "PCNNP754.BIN", "飞机 Airplane", None, None),
            ("stock", "PCNNP754.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "qdata_ani",
        "自动动物",
        KIND_REPLACEMENT,
        "v2",
        (
            ("v2", "QDATA_ANI.BIN", "自动动物 (V2)", None, None),
            ("stock", "QDATA_ANI.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "qdata_veh",
        "自动车辆",
        KIND_REPLACEMENT,
        "v2",
        (
            ("v2", "QDATA_VEH.BIN", "自动车辆 (V2)", None, None),
            ("stock", "QDATA_VEH.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "birdfind",
        "飞鸟主路找鸟",
        KIND_ADDITIVE,
        "opt",
        (
            (
                "opt",
                "BIRDFIND.BIN",
                "飞鸟主路 (BIRDFIND)",
                "bird-af 主路找鸟网络，须与 BIRDEXAM.BIN 成对放入 FWEXT。",
                None,
            ),
        ),
    ),
    _Declaration(
        "birdexam",
        "飞鸟副路检查",
        KIND_ADDITIVE,
        "opt",
        (
            (
                "opt",
                "BIRDEXAM.BIN",
                "飞鸟副路 (BIRDEXAM)",
                "bird-af Core 2 副路检查网络（Slot 35），须与 BIRDFIND.BIN 成对放入 FWEXT。",
                None,
            ),
        ),
    ),
    _Declaration(
        "m1u",
        "自动主体高清",
        KIND_ADDITIVE,
        "m1u480_v3",
        (
            (
                "m1u480_v3",
                "M1U480.BIN",
                "自动主体高清 (M1U480 V3)",
                "480×320 高清规格，Core 2 Slot 36 自动模式 30 Hz 主动流水线。",
                None,
            ),
        ),
    ),
    _Declaration(
        "face_c2",
        "人物高清变焦",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "FACE_C2.BIN",
                "人物高清变焦 (V2)",
                "照片与视频共用。退化强化版，对暗光和运动模糊更稳。",
                None,
            ),
        ),
    ),
    _Declaration(
        "facenp",
        "VIP 人脸识别",
        KIND_ADDITIVE,
        "v4",
        (
            (
                "v4",
                "FACENP.BIN",
                "VIP 人脸识别 (V4)",
                "96×96 128-D，退化强化版，与面部防火墙 A1A 和关键点模型配合使用。",
                None,
            ),
        ),
    ),
    _Declaration(
        "a1a",
        "面部防火墙",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "FACEMDL_A1A.BIN",
                "面部防火墙 (A1A V2)",
                "全模式通用 CPU 人脸识别与双模型防火墙，退化强化版。",
                None,
            ),
        ),
    ),
    _Declaration(
        "land5",
        "五点关键点",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "LAND5MDL.BIN",
                "五点关键点 (V2)",
                "48×48 五点人脸关键点对齐，退化强化版。",
                None,
            ),
        ),
    ),
    _Declaration(
        "bodynp",
        "躯干续追",
        KIND_ADDITIVE,
        "compact89k",
        (
            (
                "compact89k",
                "BODYNP.BIN",
                "躯干续追 (Compact 89K)",
                "Slot 3 常驻 ARM64 躯干 Re-ID，89.6 KiB，已实机验证。",
                None,
            ),
        ),
    ),
)


def _index_manifest(manifest: dict) -> dict[tuple[str, str], dict]:
    """把清单里的模型条目按 (category, version) 建索引。filmsim 不在这里。"""
    entries: dict[tuple[str, str], dict] = {}
    for entry in manifest["files"]:
        category = entry["category"]
        if category == "filmsim":
            continue
        key = (category, entry["version"])
        if key in entries:
            raise ValueError(
                f"duplicate card asset manifest entry for model category "
                f"{category!r} version {entry['version']!r}"
            )
        entries[key] = entry
    return entries


def build_categories(
    manifest: dict, declarations: tuple[_Declaration, ...] = _DECLARATIONS
) -> dict[str, Category]:
    """按声明和清单构造类别字典；两边有任何对不上就抛 ValueError。"""
    declared_keys = [decl.key for decl in declarations]
    expected_keys = list(card_assets.MODEL_CATEGORIES)
    if declared_keys != expected_keys:
        raise ValueError(
            f"catalog categories {declared_keys} do not match "
            f"card_assets.MODEL_CATEGORIES {expected_keys}"
        )

    entries = _index_manifest(manifest)
    described: set[tuple[str, str]] = set()
    categories: dict[str, Category] = {}
    for decl in declarations:
        expected_kind = card_assets.CATEGORY_KIND[decl.key]
        if decl.kind != expected_kind:
            raise ValueError(
                f"category {decl.key!r} declares kind {decl.kind!r}, "
                f"expected {expected_kind!r}"
            )
        card_names = card_assets.CATEGORY_CARD_NAMES[decl.key]
        variants: dict[str, Variant] = {}
        for version, card_name, label, description, attribution in decl.versions:
            if card_name not in card_names:
                raise ValueError(
                    f"category {decl.key!r} version {version!r} declares card name "
                    f"{card_name!r}, expected one of {list(card_names)}"
                )
            if version == STOCK_VERSION:
                if decl.kind != KIND_REPLACEMENT:
                    raise ValueError(
                        f"category {decl.key!r} is additive and cannot list a "
                        f"{STOCK_VERSION!r} version"
                    )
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
        if len(order) != len(decl.versions):
            listed = [version for version, *_rest in decl.versions]
            repeated = sorted(
                {version for version in listed if listed.count(version) > 1}
            )
            raise ValueError(
                f"category {decl.key!r} lists version {repeated[0]!r} twice: "
                f"{listed}"
            )
        if not order or order[0] != decl.default:
            raise ValueError(
                f"category {decl.key!r} must list its default version "
                f"{decl.default!r} first, found {order}"
            )
        if decl.kind == KIND_REPLACEMENT and order[-1] != STOCK_VERSION:
            raise ValueError(
                f"category {decl.key!r} is a replacement category and must list "
                f"{STOCK_VERSION!r} last, found {order}"
            )
        if decl.kind == KIND_ADDITIVE and order[-1] == STOCK_VERSION:
            raise ValueError(
                f"category {decl.key!r} is additive and must not list "
                f"{STOCK_VERSION!r}"
            )
        categories[decl.key] = Category(
            decl.key, decl.label, decl.kind, card_names, decl.default, variants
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
    """校验并补全模型选择字典，返回覆盖全部 14 类模型的规范字典。"""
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
    """将模型选择规范化为确定性组合键（14 类模型按类别键升序）。"""
    norm = normalize_selection(selection)
    return "|".join(f"{key}:{norm[key]}" for key in sorted(CATEGORIES))
