"""卡上资源清单与 FWEXT 投放规则。

图形界面拥有存储卡 FWEXT 目录里的 18 个固定文件名（设计 C12、D10、D14）：
17 个模型文件名加 ZF_GRAIN.BIN。模型类别分两种（kind）：
- replacement（替换权重）：固件里有原厂权重，选「原厂」时不放文件。
- additive（增强模型）：固件里没有对应权重，文件在卡上时功能才有模型可用；
  总是放置所选版本，功能的启停靠相机里的 Z8 扩展设置菜单。
本模块管五件事。

- rules/card-assets.json 记录 card-assets/ 下 33 个源文件的路径、大小、SHA-256 和
  来源，以及投放时的固定文件名、类别和版本。清单入库，文件不入库（D15）。
- verify_card_assets() 按清单核对资源目录。
- card_models_document() 和 render_card_models() 生成发布侧的卡上模型文件清单
  card-models.json（schema z8-modfusion-card-models/v2），它不是图形界面写进临时目录的
  那份同名文件。
- place_selection() 按用户的选择投放文件。非原厂版本写入或覆盖，replacement 类别选
  原厂时删除；类别内换版本或换卡名导致旧卡名不再投放时也删除（原因 superseded），
  ZF_GRAIN.BIN 总是写入。其他文件一律不动，只列进报告。

写入之前先核对全部源文件的大小、SHA-256 和文件头。文件头按魔数分派：Z8M1 的按
槽号核对，BC2U、M1U3、Z8BD、Z8FA、Z8L5 的只核对魔数。任何一项不符就抛
RuntimeError，这时目录还没有创建，也没有删除或写入任何文件。

一个类别可以拥有多个卡名：自动主体高清副 NPU（m1u）的三个规格里，m1u384 投放为
M1U384.BIN，另外两个投放为 M1U480.BIN。固件加载器先找 M1U384.BIN，找不到才用
M1U480.BIN（z8-extended modules/ai-af/m1/z8_m1_u384_arm64.c 的 m1_model_path 与
m1_stream_bundle 回退），所以两个卡名是同一功能位的二选一规格。

清单和源文件的位置按布局解析（裁定 R60）：
- 开发布局（源码运行）：仓库里的 rules/card-assets.json 和 card-assets/。
- 冻结布局（Nuitka 编译进 exe）：数据目录 z8aio_gui_data/ 里的 card-assets.json 和
  models/，33 个源文件在 models/ 下用与 card-assets/ 相同的相对路径。数据构建
  scripts/build_gui_data.py 按这个布局写，图形界面的资源定位 z8aio_gui.resources
  从这里取目录名。z8aio.catalog 在导入时读 MANIFEST，所以冻结程序没有这一份清单
  就启动不了。

Z8M1 头（z8-extended modules/ai-af/z8_ai_hub_abi.h 的 Z8AiManifestHdr，64 字节）：
+0x00 魔数 Z8M1，+0x04 版本，+0x08 slot_id，+0x0C flags，+0x10 payload_bytes，
+0x14 payload_crc32，+0x18 payload_magic，+0x1C target_offset，+0x20 model_version，
+0x24 min_fw_rev，+0x28 到 +0x38 保留，+0x3C header_crc32。
slot_id 是文件要装进的 AI Hub 槽。加载器要求它等于目标文件名对应的槽
（z8_ai_async_loader.c：z8_ai_manifest_verify() 之后还有 hdr.slot_id != sid 的判断）。
+0x20 是模型版本号，不是槽号。
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import stat
import struct
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parents[2]
CARD_ASSETS_DIRNAME = Path("card-assets")
CARD_MANIFEST_REL = Path("rules") / "card-assets.json"
MANIFEST_SCHEMA = "z8aio-card-assets/v1"
# 冻结布局的数据目录：与编译后的包目录并列，图形界面的资源定位用同一个名字。
DATA_DIR_NAME = "z8aio_gui_data"
DATA_MANIFEST_NAME = "card-assets.json"  # 数据目录根
DATA_ASSETS_DIRNAME = "models"  # 数据目录里放 33 个源文件的子目录


def is_frozen() -> bool:
    """本模块是否编译进了 exe。Nuitka 在每个编译模块的全局名字里放 __compiled__。"""
    return "__compiled__" in globals()


def frozen_data_root() -> Path | None:
    """冻结布局的数据目录 z8aio_gui_data/；开发布局返回 None。

    z8aio/card_assets.py 编译后位于 <根>/z8aio/ 下，数据目录是 <根>/z8aio_gui_data/，
    与 z8aio_gui.resources.data_root() 在冻结布局下的规则相同。
    """
    if not is_frozen():
        return None
    return Path(__file__).resolve().parents[1] / DATA_DIR_NAME


def manifest_path() -> Path:
    """卡上资源清单的位置：冻结布局在数据目录根，开发布局在仓库的 rules/ 下。"""
    frozen = frozen_data_root()
    if frozen is not None:
        return frozen / DATA_MANIFEST_NAME
    return REPO_ROOT / CARD_MANIFEST_REL


def card_assets_dir() -> Path:
    """33 个源文件所在的目录：冻结布局是数据目录的 models/，开发布局是仓库的 card-assets/。"""
    frozen = frozen_data_root()
    if frozen is not None:
        return frozen / DATA_ASSETS_DIRNAME
    return REPO_ROOT / CARD_ASSETS_DIRNAME


CARD_ASSETS_DIR = card_assets_dir()
MANIFEST = manifest_path()

# 发布侧的卡上模型文件清单 card-models.json：schema、文件名和它描述的存储卡目录。
CARD_MODELS_SCHEMA = "z8-modfusion-card-models/v2"
CARD_MODELS_FILENAME = "card-models.json"
CARD_DIR_NAME = "FWEXT"

# 图形界面拥有的 18 个 FWEXT 固定文件名（C12）。这个顺序也是报告的顺序，按类别分组：
# 主体识别、对象分类、AI 对焦增强、VIP 人脸优先，ZF_GRAIN.BIN 最后。
OWNED_NAMES: tuple[str, ...] = (
    "PCNNP700.BIN",
    "PCNNP740.BIN",
    "PCNNP744.BIN",
    "PCNNP74R.BIN",
    "PCNNP750.BIN",
    "PCNNP754.BIN",
    "QDATA_ANI.BIN",
    "QDATA_VEH.BIN",
    "BIRD_C2.BIN",
    "M1U384.BIN",
    "M1U480.BIN",
    "FACE_C2.BIN",
    "BIRDNP.BIN",
    "FACENP.BIN",
    "FACEMDL_A1A.BIN",
    "LAND5MDL.BIN",
    "BODYNP.BIN",
    "ZF_GRAIN.BIN",
)
ZF_GRAIN_NAME = "ZF_GRAIN.BIN"
STOCK_VERSION = "stock"  # 选原厂：卡上不放文件，固件用自带的模型（仅 replacement 类别）
# 报告里删除一个文件的两个原因：这个类别选了原厂；类别换了版本或卡名，旧卡名不再投放。
STOCK_REASON = "stock"
SUPERSEDED_REASON = "superseded"

# 每个固定文件名对应的模型类别。m1u 类别拥有 M1U384.BIN 和 M1U480.BIN 两个卡名
# （同一功能位的二选一规格），其余类别一个卡名。filmsim 只管 ZF_GRAIN.BIN。
CATEGORY_BY_CARD_NAME: dict[str, str] = {
    "PCNNP700.BIN": "700",
    "PCNNP740.BIN": "740",
    "PCNNP744.BIN": "744",
    "PCNNP74R.BIN": "74r",
    "PCNNP750.BIN": "750",
    "PCNNP754.BIN": "754",
    "QDATA_ANI.BIN": "qdata_ani",
    "QDATA_VEH.BIN": "qdata_veh",
    "BIRD_C2.BIN": "bird_c2",
    "M1U384.BIN": "m1u",
    "M1U480.BIN": "m1u",
    "FACE_C2.BIN": "face_c2",
    "BIRDNP.BIN": "birdnp",
    "FACENP.BIN": "facenp",
    "FACEMDL_A1A.BIN": "a1a",
    "LAND5MDL.BIN": "land5",
    "BODYNP.BIN": "bodynp",
    "ZF_GRAIN.BIN": "filmsim",
}

# 由选择决定去留的 16 个类别。ZF_GRAIN.BIN 不在其中，它总是写入。
MODEL_CATEGORIES: tuple[str, ...] = (
    "700",
    "740",
    "744",
    "74r",
    "750",
    "754",
    "qdata_ani",
    "qdata_veh",
    "bird_c2",
    "m1u",
    "face_c2",
    "birdnp",
    "facenp",
    "a1a",
    "land5",
    "bodynp",
)

# 每个类别的种类：replacement 固件里有原厂权重、可选原厂；additive 无原厂对应、
# 总是放置所选版本。
KIND_REPLACEMENT = "replacement"
KIND_ADDITIVE = "additive"
CATEGORY_KIND: dict[str, str] = {
    "700": KIND_REPLACEMENT,
    "740": KIND_REPLACEMENT,
    "744": KIND_REPLACEMENT,
    "74r": KIND_ADDITIVE,
    "750": KIND_REPLACEMENT,
    "754": KIND_REPLACEMENT,
    "qdata_ani": KIND_REPLACEMENT,
    "qdata_veh": KIND_REPLACEMENT,
    "bird_c2": KIND_ADDITIVE,
    "m1u": KIND_ADDITIVE,
    "face_c2": KIND_ADDITIVE,
    "birdnp": KIND_ADDITIVE,
    "facenp": KIND_ADDITIVE,
    "a1a": KIND_ADDITIVE,
    "land5": KIND_ADDITIVE,
    "bodynp": KIND_ADDITIVE,
}

# 每个类别拥有的卡名，按 OWNED_NAMES 的顺序。
CATEGORY_CARD_NAMES: dict[str, tuple[str, ...]] = {}
for _name in OWNED_NAMES:
    _category = CATEGORY_BY_CARD_NAME[_name]
    CATEGORY_CARD_NAMES.setdefault(_category, ())
    CATEGORY_CARD_NAMES[_category] += (_name,)
del _name, _category

# 带模型头的文件名对应的期望魔数（前 4 字节）。M1U480.BIN 有两个规格：
# m1u480_v3 是 M1U3 头，v4l_auto_576 是 BC2U 头。QDATA 与 ZF_GRAIN.BIN 没有固定魔数。
MAGIC_BY_CARD_NAME: dict[str, tuple[bytes, ...]] = {
    "PCNNP744.BIN": (b"Z8M1",),
    "PCNNP74R.BIN": (b"Z8M1",),
    "PCNNP754.BIN": (b"Z8M1",),
    "PCNNP700.BIN": (b"Z8M1",),
    "PCNNP740.BIN": (b"Z8M1",),
    "PCNNP750.BIN": (b"Z8M1",),
    "BIRDNP.BIN": (b"Z8M1",),
    "FACENP.BIN": (b"Z8M1",),
    "BIRD_C2.BIN": (b"BC2U",),
    "FACE_C2.BIN": (b"BC2U",),
    "M1U384.BIN": (b"M1U3",),
    "M1U480.BIN": (b"M1U3", b"BC2U"),
    "BODYNP.BIN": (b"Z8BD",),
    "FACEMDL_A1A.BIN": (b"Z8FA",),
    "LAND5MDL.BIN": (b"Z8L5",),
}

# 带 Z8M1 头的文件名对应的 AI Hub 槽（z8_ai_hub_abi.h 的 enum z8_ai_slot_id）。
# PCNNP74R.BIN 是 744 飞鸟主路槽的雷达形态；BIRDNP.BIN 与 FACENP.BIN 分别是
# Wave 2 与 Slot 35 的独立槽。
SLOT_BY_CARD_NAME: dict[str, int] = {
    "PCNNP744.BIN": 0,  # Z8_AI_SLOT_BIRD744
    "PCNNP74R.BIN": 0,  # Z8_AI_SLOT_BIRD744（雷达形态）
    "PCNNP754.BIN": 4,  # Z8_AI_SLOT_AIRPLANE754
    "PCNNP700.BIN": 5,  # Z8_AI_SLOT_PEOPLE700
    "PCNNP740.BIN": 6,  # Z8_AI_SLOT_ANIMAL740
    "PCNNP750.BIN": 7,  # Z8_AI_SLOT_VEHICLE750
    "BIRDNP.BIN": 8,  # Z8_BIRDNP_Z8M1_SLOT_ID
    "FACENP.BIN": 1,  # Slot 35 VIP 人脸识别
}

Z8M1_MAGIC = b"Z8M1"
Z8M1_HEADER_BYTES = 64
_SLOT_ID_OFFSET = 0x08
_MODEL_VERSION_OFFSET = 0x20
_ENTRY_STRINGS = ("path", "sha256", "source", "card_name", "category", "version")


def _u32(data: bytes, offset: int) -> int | None:
    """Z8M1 头里偏移 offset 处的小端 u32。头不存在或不足 64 字节时返回 None。"""
    if len(data) < Z8M1_HEADER_BYTES or bytes(data[:4]) != Z8M1_MAGIC:
        return None
    return struct.unpack_from("<I", data, offset)[0]


def slot_id(data: bytes) -> int | None:
    """Z8M1 头里 +0x08 的 slot_id；文件没有这个头时返回 None。"""
    return _u32(data, _SLOT_ID_OFFSET)


def model_version(data: bytes) -> int | None:
    """Z8M1 头里 +0x20 的 model_version；文件没有这个头时返回 None。"""
    return _u32(data, _MODEL_VERSION_OFFSET)


def _check_relative(rel: str) -> None:
    """清单里的路径必须是资源目录内的相对路径。"""
    pure = PurePosixPath(rel)
    if pure.is_absolute() or ".." in pure.parts or "\\" in rel or ":" in rel:
        raise ValueError(f"card asset path {rel!r} must be relative to the assets directory")


def _index(manifest: dict) -> dict[tuple[str, str], dict]:
    """(类别, 版本) -> 清单条目，并核对清单。

    条目的 card_name 必须是 8 个固定文件名之一，category 必须是这个文件名的类别
    （文件只在类别内改名），(类别, 版本) 和 path 都不能重复。不符时抛 ValueError。
    """
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, list) or not files:
        raise ValueError("card asset manifest has no files")
    index: dict[tuple[str, str], dict] = {}
    paths: set[str] = set()
    for entry in files:
        for key in _ENTRY_STRINGS:
            value = entry.get(key)
            if not isinstance(value, str) or not value:
                raise ValueError(
                    f"card asset entry needs a non-empty string in {key!r}: {entry!r}"
                )
        size = entry.get("size")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise ValueError(
                f"card asset {entry['path']!r}: size must be a non-negative integer, "
                f"found {size!r}"
            )
        _check_relative(entry["path"])
        card_name = entry["card_name"]
        if card_name not in CATEGORY_BY_CARD_NAME:
            raise ValueError(
                f"card asset {entry['path']!r}: card name {card_name!r} is not one of the "
                f"{len(OWNED_NAMES)} owned FWEXT names {list(OWNED_NAMES)}"
            )
        owner = CATEGORY_BY_CARD_NAME[card_name]
        if entry["category"] != owner:
            raise ValueError(
                f"card asset {entry['path']!r}: category {entry['category']!r} does not own "
                f"card name {card_name!r} (it belongs to category {owner!r}); a file is "
                "renamed only inside its category"
            )
        key = (entry["category"], entry["version"])
        if key in index:
            raise ValueError(
                f"card asset manifest lists category {key[0]!r} version {key[1]!r} twice: "
                f"{index[key]['path']!r} and {entry['path']!r}"
            )
        if entry["path"] in paths:
            raise ValueError(f"card asset manifest lists path {entry['path']!r} twice")
        index[key] = entry
        paths.add(entry["path"])
    return index


def load_manifest(path: Path = MANIFEST) -> dict:
    """读入清单，核对 schema 和条目，返回解析后的字典。"""
    path = Path(path)
    manifest = json.loads(path.read_text(encoding="utf-8"))
    schema = manifest.get("schema") if isinstance(manifest, dict) else None
    if schema != MANIFEST_SCHEMA:
        raise ValueError(
            f"unknown card asset schema {schema!r} in {path} (expected {MANIFEST_SCHEMA!r})"
        )
    _index(manifest)
    return manifest


def _sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _check_header(card_name: str, data: bytes, path: Path) -> None:
    """按卡名核对本程序投放的模型文件的文件头。

    魔数表里有名字的文件，前 4 字节必须是期望魔数之一（M1U480.BIN 的两个规格分别
    用 M1U3 和 BC2U 头）。头是 Z8M1 且槽号表里有名字的文件，+0x08 的 slot_id 必须
    等于该卡名对应的槽。QDATA 与 ZF_GRAIN.BIN 没有固定魔数，不做头校验。
    """
    expected_magics = MAGIC_BY_CARD_NAME.get(card_name)
    if expected_magics is not None:
        found_magic = bytes(data[:4]) if len(data) >= 4 else b""
        if found_magic not in expected_magics:
            wanted = " 或 ".join(m.decode("ascii") for m in expected_magics)
            found_text = found_magic.decode("ascii", "backslashreplace") if found_magic else "无"
            raise RuntimeError(
                f"card asset {path}: expected header magic {wanted} for card name "
                f"{card_name}, found {found_text}"
            )
    if bytes(data[:4]) == Z8M1_MAGIC:
        expected_slot = SLOT_BY_CARD_NAME.get(card_name)
        if expected_slot is not None:
            found_slot = slot_id(data)
            found_text = "no Z8M1 header" if found_slot is None else f"slot_id {found_slot}"
            if found_slot != expected_slot:
                raise RuntimeError(
                    f"card asset {path}: expected Z8M1 slot_id {expected_slot} for card name "
                    f"{card_name}, found {found_text}"
                )


def _verified_bytes(assets_dir: Path, entry: dict) -> bytes:
    """读一个源文件并核对大小、SHA-256 和 Z8M1 槽号。任何一项不符都抛 RuntimeError。"""
    path = Path(assets_dir) / entry["path"]
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        raise RuntimeError(
            f"card asset {path}: expected a regular file, found it missing"
        ) from None
    except OSError as exc:
        raise RuntimeError(
            f"card asset {path}: expected a readable file, found {exc.strerror}"
        ) from exc
    if len(data) != entry["size"]:
        raise RuntimeError(
            f"card asset {path}: expected size {entry['size']}, found {len(data)}"
        )
    found = hashlib.sha256(data).hexdigest()
    if found != entry["sha256"]:
        raise RuntimeError(
            f"card asset {path}: expected sha256 {entry['sha256']}, found {found}"
        )
    _check_header(entry["card_name"], data, path)
    return data


def verify_card_assets(manifest: dict, assets_dir: Path = CARD_ASSETS_DIR) -> dict:
    """按清单核对资源目录里的每个源文件。

    核对四项：文件存在，大小相同，SHA-256 相同，IPU 文件的 Z8M1 槽号正确。任何一项
    不符都抛 RuntimeError，消息里有路径、期望值和实际值。

    返回计数：files 是核对过的条目数，bytes 是它们的总字节数，unlisted_files 是目录里
    清单没有列出的文件数。清单没有列出的文件只计数，不报错。
    """
    assets_dir = Path(assets_dir)
    _index(manifest)
    total = 0
    for entry in manifest["files"]:
        total += len(_verified_bytes(assets_dir, entry))
    on_disk = {
        (Path(root) / name).relative_to(assets_dir).as_posix()
        for root, _dirs, names in os.walk(assets_dir)
        for name in names
    }
    listed = {entry["path"] for entry in manifest["files"]}
    return {
        "files": len(manifest["files"]),
        "bytes": total,
        "unlisted_files": len(on_disk - listed),
    }


def selection_files(manifest: dict, selection: dict[str, str]) -> list[dict]:
    """选择里每个非原厂版本对应的清单条目，按 OWNED_NAMES 的顺序排列。

    selection 是 {类别: 版本}。replacement 类别选 stock 时不放文件；additive 类别没有
    原厂对应，选 stock 抛 ValueError。类别必须是清单里的模型类别（filmsim 不算，
    ZF_GRAIN.BIN 总是写入，不归选择管），版本必须是 stock（仅 replacement）或清单里
    这个类别的版本，否则抛 ValueError。返回的是条目的副本，清单不改动。
    """
    index = _index(manifest)
    chosen: dict[str, dict] = {}
    for category, version in selection.items():
        if category not in MODEL_CATEGORIES:
            raise ValueError(
                f"category {category!r} is not a model category; {ZF_GRAIN_NAME} is "
                "always placed and does not follow the selection"
            )
        versions = sorted(v for c, v in index if c == category)
        if not versions:
            raise ValueError(
                f"unknown model category {category!r}; the manifest lists "
                f"{sorted(c for c in MODEL_CATEGORIES if any(k[0] == c for k in index))}"
            )
        if version == STOCK_VERSION:
            if CATEGORY_KIND[category] == KIND_ADDITIVE:
                raise ValueError(
                    f"category {category!r} is additive and has no stock variant; "
                    f"choose one of {versions}"
                )
            continue
        if version not in versions:
            raise ValueError(
                f"unknown version {version!r} for model category {category!r}; expected "
                f"{STOCK_VERSION!r} or one of {versions}"
            )
        entry = index[(category, version)]
        chosen[entry["card_name"]] = dict(entry)
    return [chosen[name] for name in OWNED_NAMES if name in chosen]


def card_models_document(manifest: dict) -> dict:
    """发布侧的卡上模型文件清单（card-models.json 的内容），按清单和模型目录拼出。

    顶层的键：
    - schema：CARD_MODELS_SCHEMA；card_dir：存储卡上的目录名 FWEXT。
    - owned_names：图形界面拥有的 18 个固定文件名，顺序同 OWNED_NAMES。
    - default_selection：{类别: 默认版本}，默认选择覆盖全部 16 个类别。
    - zf_grain_default：True，ZF_GRAIN.BIN 默认写入（D14）。
    - categories：16 个模型类别，键的顺序是目录的顺序。每个类别有 label、kind
      （replacement 或 additive）、card_names（该类别拥有的固定文件名数组，一般是
      一个，m1u 是两个）、default（默认版本）和 versions。每个版本有 label、
      card_name（这个版本写入的卡名）、path（相对 card-assets/ 的源文件路径）、
      size、sha256 和 source；replacement 类别选原厂（stock）的版本没有文件，后四项
      是 None，additive 类别没有 stock 条目。
    - zf_grain：ZF_GRAIN.BIN 的那一条（card_name、path、size、sha256、source）。

    清单里的每个文件在结果里出现一次。类别、版本、顺序、标签和默认版本取自模型目录
    （z8aio.catalog），文件事实取自 manifest。两者对不上时抛 ValueError（同
    catalog.build_categories）。manifest 不改动，同样的输入得到同样的结果。

    目录模块在导入时读本模块（它从 rules/card-assets.json 取文件事实），所以这里在
    函数里导入目录模块。
    """
    from . import catalog

    built = catalog.build_categories(manifest)
    categories: dict[str, dict] = {}
    for key, category in built.items():
        versions: dict[str, dict] = {}
        for version, variant in category.variants.items():
            versions[version] = {
                "label": variant.label,
                "card_name": variant.card_name,
                "path": variant.path,
                "size": variant.size,
                "sha256": variant.file_sha256,
                "source": variant.source,
            }
        categories[key] = {
            "label": category.label,
            "kind": category.kind,
            "card_names": list(category.card_names),
            "default": category.default_variant,
            "versions": versions,
        }
    grain = next(
        (entry for entry in manifest["files"] if entry["card_name"] == ZF_GRAIN_NAME), None
    )
    if grain is None:
        raise ValueError(f"the card asset manifest lists no entry for {ZF_GRAIN_NAME}")
    return {
        "schema": CARD_MODELS_SCHEMA,
        "card_dir": CARD_DIR_NAME,
        "owned_names": list(OWNED_NAMES),
        "default_selection": {key: cat.default_variant for key, cat in built.items()},
        "zf_grain_default": True,
        "categories": categories,
        "zf_grain": {
            "card_name": ZF_GRAIN_NAME,
            "path": grain["path"],
            "size": grain["size"],
            "sha256": grain["sha256"],
            "source": grain["source"],
        },
    }


def render_card_models(manifest: dict) -> bytes:
    """card-models.json 的字节内容：card_models_document() 的 JSON（缩进 2，UTF-8，末尾换行）。"""
    document = card_models_document(manifest)
    text = json.dumps(document, ensure_ascii=False, indent=2)
    return text.encode("utf-8") + b"\n"


# _write_replaced() 的临时文件名的前缀。生成被杀掉时会留下这种文件，下一次 place_selection()
# 按前缀认出它并删掉。前缀带点开头，普通的模型文件名不会以它开头。
TMP_PREFIX = ".z8aio-tmp-"


def _write_replaced(target: Path, data: bytes) -> None:
    """把 data 写成 target：先写同目录的临时文件，刷到磁盘后再 os.replace 到固定文件名。

    固定文件名上不会出现写到一半的短文件：写入途中出错时固定文件名不存在，
    临时文件删掉。临时文件名以 TMP_PREFIX 开头、以 .tmp 结尾，不是固定文件名。
    写完先 flush 和 fsync，做法与 release.atomic_write_bytes() 相同。
    """
    tmp = (
        target.parent
        / f"{TMP_PREFIX}{target.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    )
    try:
        fd = os.open(
            tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o644
        )
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _scan_fwext(fwext_dir: Path) -> tuple[dict[str, str], list[str], list[str]]:
    """列出目录里的固定文件名、其他名字和上次中断留下的临时文件。

    返回 (present, unowned, leftovers)。present 的键是固定文件名，值是它在磁盘上的写法。
    unowned 是其他名字，已排序。leftovers 是名字以 TMP_PREFIX 开头的普通文件，已排序：
    它们是上一次生成被中断时 _write_replaced() 留下的临时文件，不是用户文件，所以不列进
    unowned，place_selection() 在写入之前把它们删掉。以 TMP_PREFIX 开头的符号链接或目录
    不当临时文件，留在 unowned 里，不动。
    固定文件名不区分大小写：Windows 和存储卡的文件系统不区分，pcnnp744.bin 就是
    PCNNP744.BIN。同一个名字的大小写两种写法同时存在时分不清相机读哪一个，拒绝。
    固定文件名的位置上只能是一个普通文件，符号链接和目录都拒绝，否则会顺着链接
    改到别的文件。
    """
    present: dict[str, str] = {}
    unowned: list[str] = []
    leftovers: list[str] = []
    for on_disk in sorted(os.listdir(fwext_dir)):
        card_name = on_disk.upper() if on_disk.isascii() else None
        if card_name not in CATEGORY_BY_CARD_NAME:
            if on_disk.startswith(TMP_PREFIX) and stat.S_ISREG(
                os.lstat(fwext_dir / on_disk).st_mode
            ):
                leftovers.append(on_disk)
            else:
                unowned.append(on_disk)
            continue
        path = fwext_dir / on_disk
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise RuntimeError(
                f"{path} is not a regular file; the GUI replaces, writes and deletes "
                f"only regular files it owns (card name {card_name})"
            )
        if card_name in present:
            raise RuntimeError(
                f"{fwext_dir} holds both {present[card_name]} and {on_disk}; remove one "
                f"of them, the card name {card_name} must exist once"
            )
        present[card_name] = on_disk
    return present, unowned, leftovers


def place_selection(
    fwext_dir: Path,
    manifest: dict,
    selection: dict[str, str],
    assets_dir: Path = CARD_ASSETS_DIR,
    progress: dict[str, list] | None = None,
) -> dict:
    """按选择把模型文件投放到 fwext_dir（临时目录里的 FWEXT，也可以是别的目录）。

    规则（设计 4.6、C12、D14、S7、D35）：
    - 目录不存在就创建，已存在不报错。目录本身是符号链接时拒绝（RuntimeError），
      不顺着链接改别的目录。
    - 17 个模型固定文件名：选了非原厂版本就写入或覆盖（写入这个版本自己的卡名），
      replacement 类别选原厂就删除；类别换版本或换卡名导致某个拥有的卡名不再投放
      时，那个卡名也删除。additive 类别的选择必须是具体版本，没有原厂。selection
      必须给清单里的每个模型类别一个版本，漏掉类别是 ValueError，因为每个固定
      文件名的去留都要由选择明确决定。
    - ZF_GRAIN.BIN：总是写入或覆盖。清单里必须有它的条目。
    - 其他文件和子目录一律不动，名字列在报告的 unowned 里。
    - 目录里上一次生成被中断时留下的临时文件（名字以 TMP_PREFIX 开头的普通文件）
      在写入之前删掉，不列进 unowned。这样的符号链接和目录不动，列进 unowned。
    - 写入的文件一律用大写的固定文件名。

    顺序：先核对全部要写的源文件（大小、SHA-256、文件头），全部通过才创建目录，
    所以核对失败时目录没有创建，也没有删除或写入任何文件。然后先删除后写入：中途
    出错时卡上少一个模型文件（相机用原厂），不会留下用户没有选的旧文件。

    写入的每个文件先写进同目录的临时文件，再 os.replace 到固定文件名；固定文件名上
    原来的文件（包括硬链接到的文件）先删掉再放新文件，所以别的目录里通过硬链接
    连到同一个文件的文件不会被改写。

    返回 {"written": [...], "deleted": [...], "unowned": [名字，已排序]}。
    written 每项是 {card_name, source_version, sha256, overwritten}，sha256 是清单里
    源文件的哈希，overwritten 表示这个固定文件名原来有文件。deleted 每项是
    {card_name, reason, sha256}，sha256 是被删文件的哈希，reason 是促成这次删除的
    选择：这个类别选了原厂是 "stock"，类别换了版本或卡名是 "superseded"。

    progress 给一个字典时，函数把 deleted 和 written 用的两个列表放进去（键同报告）。
    中途出错时调用方从中读到已经删掉和已经写入的文件，异常本身不改变类型。
    """
    fwext_dir = Path(fwext_dir)
    if fwext_dir.is_symlink():
        raise RuntimeError(
            f"{fwext_dir} is a symbolic link; the GUI places files only in a real directory "
            "and does not write through links"
        )
    index = _index(manifest)
    selected = {entry["card_name"]: entry for entry in selection_files(manifest, selection)}
    silent = sorted(
        category
        for category in MODEL_CATEGORIES
        if any(key[0] == category for key in index) and category not in selection
    )
    if silent:
        raise ValueError(
            f"selection names no version for model categories {silent}; pass "
            f"{STOCK_VERSION!r} to remove the card file"
        )
    grain = next(
        (entry for entry in manifest["files"] if entry["card_name"] == ZF_GRAIN_NAME),
        None,
    )
    if grain is None:
        raise RuntimeError(
            f"card asset manifest lists no entry for {ZF_GRAIN_NAME}, cannot place it"
        )
    selected[ZF_GRAIN_NAME] = grain

    # 第一步：只核对，不动目录。
    present: dict[str, str] = {}
    unowned: list[str] = []
    leftovers: list[str] = []
    if fwext_dir.is_dir():
        present, unowned, leftovers = _scan_fwext(fwext_dir)
    deletes: list[tuple[str, str, str]] = []
    writes: list[tuple[str, dict, bytes, str | None]] = []
    for name in OWNED_NAMES:
        entry = selected.get(name)
        if entry is None:
            if name in present:
                category = CATEGORY_BY_CARD_NAME[name]
                reason = (
                    STOCK_REASON
                    if selection.get(category) == STOCK_VERSION
                    else SUPERSEDED_REASON
                )
                deletes.append((name, present[name], reason))
            continue
        writes.append((name, entry, _verified_bytes(assets_dir, entry), present.get(name)))

    # 第二步：先删除，后写入。
    fwext_dir.mkdir(parents=True, exist_ok=True)
    for name in leftovers:
        # 上一次生成被中断时留下的临时文件。别的名字一律不动，这种是本程序自己的。
        (fwext_dir / name).unlink(missing_ok=True)
    deleted: list[dict] = []
    written: list[dict] = []
    if progress is not None:
        progress["deleted"] = deleted
        progress["written"] = written
    for name, on_disk, reason in deletes:
        target = fwext_dir / on_disk
        digest = _sha256_file(target)
        target.unlink()
        deleted.append({"card_name": name, "reason": reason, "sha256": digest})
    for name, entry, data, on_disk in writes:
        if on_disk is not None:
            # 原来的文件先删掉再放新版本，大小写不同的同一个名字在这里换成大写。
            (fwext_dir / on_disk).unlink()
        _write_replaced(fwext_dir / name, data)
        written.append(
            {
                "card_name": name,
                "source_version": entry["version"],
                "sha256": entry["sha256"],
                "overwritten": on_disk is not None,
            }
        )
    return {"written": written, "deleted": deleted, "unowned": unowned}
