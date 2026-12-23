"""对焦优化模型目录：16 个类别的版本、默认选择和文件事实，只有数据。

图形界面按这份目录列出类别和版本。固件 MAIN 不写模型，模型由存储卡上的文件提供
（设计 4.6、D10），所以这里没有 MAIN 偏移，也没有写入 MAIN 的函数。

- 类别、标签、种类（replacement 或 additive）、默认版本、版本顺序和说明文字写在
  本文件里。
- 文件名、路径、大小、SHA-256 和来源取自 rules/card-assets.json，经
  card_assets.load_manifest() 读入，不在这里再写一遍。清单和目录对不上时，导入
  失败并报出对不上的版本。
- 版本顺序是界面上的显示顺序：默认版本在前，同类里版本新的在前，原厂最后
  （仅 replacement 类别有原厂，additive 类别总是放置所选版本）。
- replacement 类别替换固件里的原厂权重，可以选「原厂」不放文件；additive 类别是
  固件里没有的增强模型，功能启停靠相机 Z8 扩展设置里的菜单（副路高清加速、飞鸟
  主路模型、Wave2 眼部/防树枝、人脸优先与注册）。

全部模型的出处是 YCX81/expeed7-models（提交 2b7dc26，CC BY-NC-SA 4.0 加摄影商用
例外）。其中 PCNNP744_TRUNK1 与贴吧 E7.5-preview 发布的同名文件相同。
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


_UPSTREAM_AUTHOR = Attribution(
    author="YCX81",
    community="GitHub",
    project="expeed7-models",
    url="https://github.com/YCX81/expeed7-models",
)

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
        "744",
        "鸟类",
        KIND_REPLACEMENT,
        "v4",
        (
            ("v4", "PCNNP744.BIN", "鸟 Bird (V4)", None, None),
            (
                "v5_1",
                "PCNNP744.BIN",
                "鸟 Bird (V5_1)",
                "硬负样本强化档：负样本净帧与野外召回强。上游新增，未实机验证。",
                None,
            ),
            (
                "v5_384",
                "PCNNP744.BIN",
                "鸟 Bird (V5_384)",
                "高清蒸馏档：林鸟与小鸟召回增强，上游建议配合眼部确认。未实机验证。",
                None,
            ),
            (
                "trunk1",
                "PCNNP744.BIN",
                "鸟 Bird (TRUNK1)",
                (
                    "上游的原始高召回雷达骨干（BA2 校准前原始版，与贴吧 E7.5-preview 发布"
                    "的同名文件相同；生产环境建议用飞鸟主路雷达的 RADAR1）。"
                ),
                _UPSTREAM_AUTHOR,
            ),
            ("v3_cal", "PCNNP744.BIN", "鸟 Bird (V3_CAL)", None, None),
            ("v3", "PCNNP744.BIN", "鸟 Bird (V3)", None, None),
            ("v2", "PCNNP744.BIN", "鸟 Bird (V2)", None, None),
            ("stock", "PCNNP744.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "74r",
        "飞鸟主路雷达",
        KIND_ADDITIVE,
        "radar1",
        (
            (
                "radar1",
                "PCNNP74R.BIN",
                "飞鸟主路雷达 (RADAR1)",
                (
                    "TRUNK1 的 BA2 安全校准版：小鸟召回高、枯枝单眼误报为零，配 BIRD_C2 "
                    "双 NPU 复核。相机内可在「稳健单路」与「高召回雷达」间切换。"
                ),
                _UPSTREAM_AUTHOR,
            ),
        ),
    ),
    _Declaration(
        "750",
        "车辆",
        KIND_REPLACEMENT,
        "cal",
        (
            ("cal", "PCNNP750.BIN", "车辆 Vehicle (CAL)", None, None),
            ("opt", "PCNNP750.BIN", "车辆 Vehicle", None, None),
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
        "自动模式动物",
        KIND_REPLACEMENT,
        "v2",
        (
            ("v2", "QDATA_ANI.BIN", "自动模式动物 Animal (V2)", None, None),
            ("cal", "QDATA_ANI.BIN", "自动模式动物 Animal (CAL)", None, None),
            ("v1", "QDATA_ANI.BIN", "自动模式动物 Animal (V1)", None, None),
            ("stock", "QDATA_ANI.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "qdata_veh",
        "自动模式车辆",
        KIND_REPLACEMENT,
        "v2",
        (
            ("v2", "QDATA_VEH.BIN", "自动模式车辆 Vehicle (V2)", None, None),
            ("cal", "QDATA_VEH.BIN", "自动模式车辆 Vehicle (CAL)", None, None),
            ("v1", "QDATA_VEH.BIN", "自动模式车辆 Vehicle (V1)", None, None),
            ("stock", "QDATA_VEH.BIN", "原厂", None, None),
        ),
    ),
    _Declaration(
        "bird_c2",
        "飞鸟高清",
        KIND_ADDITIVE,
        "v5",
        (
            (
                "v5",
                "BIRD_C2.BIN",
                "飞鸟高清 (V5)",
                "生产主力鸟类 Core 2 复核器与自适应裁切，配雷达或稳健主路。",
                None,
            ),
            (
                "v6",
                "BIRD_C2.BIN",
                "飞鸟高清 (V6)",
                "实机验证的更新版本（上游数据：15.5 毫秒、每秒 27.9 帧）。",
                None,
            ),
            (
                "v4l_576",
                "BIRD_C2.BIN",
                "飞鸟高清 (V4L_576)",
                "1.10 MiB 轻量 576×384 规格，速度与体积的折中。",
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
                "自动主体高清 (M1U480_V3)",
                "480×320 高清统一自动主体副 NPU（实机验证，30 Hz）。",
                None,
            ),
            (
                "m1u384",
                "M1U384.BIN",
                "自动主体高清 (M1U384)",
                (
                    "384×256 标准规格。固件优先加载 M1U384.BIN，没有它才用 M1U480.BIN，"
                    "两个卡名是同一功能位的二选一。"
                ),
                None,
            ),
            (
                "v4l_auto_576",
                "M1U480.BIN",
                "自动主体高清 (V4L_AUTO_576)",
                "1.10 MiB 轻量 576×384 规格。",
                None,
            ),
        ),
    ),
    _Declaration(
        "face_c2",
        "人物高清",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "FACE_C2.BIN",
                "人物高清 (V2)",
                "照片与视频的人物远景、小脸、交错场景高清变焦。",
                None,
            ),
        ),
    ),
    _Declaration(
        "birdnp",
        "鸟眼精修",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "BIRDNP.BIN",
                "鸟眼精修 (V2)",
                "Wave 2 鸟眼亚像素精修与树枝误报过滤（96×96 双尺度）。",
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
                "96×96 128-D 指定人脸识别加 5 点眼部精定位，退化强化版。",
                None,
            ),
            (
                "v3_pcs16",
                "FACENP.BIN",
                "VIP 人脸识别 (V3_PCS16)",
                "上游文档的默认档，全通道 pcs≤16。",
                None,
            ),
        ),
    ),
    _Declaration(
        "a1a",
        "人脸 CPU 兜底",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "FACEMDL_A1A.BIN",
                "人脸 CPU 兜底 (V2)",
                "全模式 CPU 人脸识别兜底与双模型交叉复核，退化强化版。",
                None,
            ),
        ),
    ),
    _Declaration(
        "land5",
        "人脸关键点",
        KIND_ADDITIVE,
        "v2",
        (
            (
                "v2",
                "LAND5MDL.BIN",
                "人脸关键点 (V2)",
                "5 点人脸关键点对齐（VIP 人脸注册流程用），退化强化版。",
                None,
            ),
        ),
    ),
    _Declaration(
        "bodynp",
        "人体续追",
        KIND_ADDITIVE,
        "compact89k",
        (
            (
                "compact89k",
                "BODYNP.BIN",
                "人体续追 (COMPACT89K)",
                "Slot 3 常驻人体躯干 Re-ID 续追（实机验证），照片与视频人物模式用。",
                None,
            ),
        ),
    ),
)


def build_categories(manifest: dict) -> dict[str, Category]:
    """按手写的类别表和卡上资源清单拼出目录，返回 {类别键: Category}。

    清单里每个模型类别的文件都要在类别表里有对应的版本，类别表里每个非原厂版本
    都要在清单里有文件，版本的卡名必须属于类别的卡名。对不上时抛 ValueError，
    消息里有对不上的类别和版本。filmsim（ZF_GRAIN.BIN）不是模型类别，它由
    card_assets.place_selection() 总是写入，不进目录。manifest 不改动。
    """
    entries = {
        (entry["category"], entry["version"]): entry
        for entry in manifest["files"]
        if entry["category"] in card_assets.MODEL_CATEGORIES
    }
    described: set[tuple[str, str]] = set()
    categories: dict[str, Category] = {}
    for decl in _DECLARATIONS:
        card_names = card_assets.CATEGORY_CARD_NAMES[decl.key]
        variants: dict[str, Variant] = {}
        for version, card_name, label, description, attribution in decl.versions:
            if card_name not in card_names:
                raise ValueError(
                    f"category {decl.key!r} version {version!r} writes card name "
                    f"{card_name!r} which the category does not own ({card_names})"
                )
            if version == STOCK_VERSION:
                if decl.kind == KIND_ADDITIVE:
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
    """校验并补全模型选择字典，返回覆盖全部 16 类模型的规范字典。"""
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
    """将模型选择规范化为确定性组合键（16 类模型按类别键升序）。"""
    norm = normalize_selection(selection)
    return "|".join(f"{key}:{norm[key]}" for key in sorted(CATEGORIES))
