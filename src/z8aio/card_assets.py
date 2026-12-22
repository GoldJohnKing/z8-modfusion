"""卡上资源清单与 FWEXT 投放规则。

图形界面只拥有存储卡 FWEXT 目录里的 8 个固定文件名（设计 C12、D10、D14）：
7 个模型文件名加 ZF_GRAIN.BIN。本模块管五件事。

- rules/card-assets.json 记录 card-assets/ 下 18 个源文件的路径、大小、SHA-256 和
  来源，以及投放时的固定文件名、类别和版本。清单入库，文件不入库（D15）。
- verify_card_assets() 按清单核对资源目录。
- card_models_document() 和 render_card_models() 生成发布侧的卡上模型文件清单
  card-models.json（schema z8-modfusion-card-models/v1），它不是图形界面写进输出目录的
  那份同名文件。
- place_selection() 按用户的选择投放文件。非原厂版本写入或覆盖，原厂删除，
  ZF_GRAIN.BIN 默认写入、复选框关掉时删除。其他文件一律不动，只列进报告。

写入之前先核对全部源文件的大小、SHA-256 和 IPU 文件的 Z8M1 槽号。任何一项不符
就抛 RuntimeError，这时目录还没有创建，也没有删除或写入任何文件。

清单和源文件的位置按布局解析（裁定 R60）：
- 开发布局（源码运行）：仓库里的 rules/card-assets.json 和 card-assets/。
- 冻结布局（Nuitka 编译进 exe）：数据目录 z8aio_gui_data/ 里的 card-assets.json 和
  models/，18 个源文件在 models/ 下用与 card-assets/ 相同的相对路径。数据构建
  scripts/build_gui_data.py 按这个布局写，图形界面的资源定位 z8aio_gui.resources
  从这里取目录名。z8aio.catalog 在导入时读 MANIFEST，所以冻结程序没有这一份清单
  就启动不了。

Z8M1 头（z8-extended modules/ai-af/z8_ai_hub_abi.h 的 Z8AiManifestHdr，64 字节）：
+0x00 魔数 Z8M1，+0x04 版本，+0x08 slot_id，+0x0C flags，+0x10 payload_bytes，
+0x14 payload_crc32，+0x18 payload_magic，+0x1C target_offset，+0x20 model_version，
+0x24 min_fw_rev，+0x28 到 +0x38 保留，+0x3C header_crc32。
slot_id 是文件要装进的 AI Hub 槽。加载器要求它等于目标文件名对应的槽
（z8_ai_async_loader.c：z8_ai_manifest_verify() 之后还有 hdr.slot_id != sid 的判断）。
+0x20 是模型版本号，不是槽号：expeed7-models 的 PCNNP700、740、750、754 四个文件
在这里恰好写了 700、740、750、754，鸟类六个文件写的是 2、3、3、4、8、9。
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
DATA_ASSETS_DIRNAME = "models"  # 数据目录里放 18 个源文件的子目录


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
    """18 个源文件所在的目录：冻结布局是数据目录的 models/，开发布局是仓库的 card-assets/。"""
    frozen = frozen_data_root()
    if frozen is not None:
        return frozen / DATA_ASSETS_DIRNAME
    return REPO_ROOT / CARD_ASSETS_DIRNAME


CARD_ASSETS_DIR = card_assets_dir()
MANIFEST = manifest_path()

# 发布侧的卡上模型文件清单 card-models.json：schema、文件名和它描述的存储卡目录。
CARD_MODELS_SCHEMA = "z8-modfusion-card-models/v1"
CARD_MODELS_FILENAME = "card-models.json"
CARD_DIR_NAME = "FWEXT"

# 图形界面拥有的 8 个 FWEXT 固定文件名（C12）。这个顺序也是报告的顺序。
OWNED_NAMES: tuple[str, ...] = (
    "PCNNP700.BIN",
    "PCNNP740.BIN",
    "PCNNP744.BIN",
    "PCNNP750.BIN",
    "PCNNP754.BIN",
    "QDATA_ANI.BIN",
    "QDATA_VEH.BIN",
    "ZF_GRAIN.BIN",
)
ZF_GRAIN_NAME = "ZF_GRAIN.BIN"
STOCK_VERSION = "stock"  # 选原厂：卡上不放文件，固件用自带的模型
# 报告里删除一个文件的原因：这个类别选了原厂，或者没有勾选写入 ZF_GRAIN.BIN。
STOCK_REASON = "stock"
ZF_GRAIN_UNCHECKED_REASON = "zf_grain unchecked"

# 每个固定文件名对应的模型类别（设计 4.6 的表）。源文件只在类别内改名。
CATEGORY_BY_CARD_NAME: dict[str, str] = dict(
    zip(
        OWNED_NAMES,
        ("700", "740", "744", "750", "754", "qdata_ani", "qdata_veh", "filmsim"),
        strict=True,
    )
)

# 由选择决定去留的 7 个类别。ZF_GRAIN.BIN 不在其中，它由 zf_grain 参数决定。
MODEL_CATEGORIES: tuple[str, ...] = tuple(
    CATEGORY_BY_CARD_NAME[name] for name in OWNED_NAMES if name != ZF_GRAIN_NAME
)

# 带 Z8M1 头的 5 个 PCNNP 文件名对应的 AI Hub 槽（z8_ai_hub_abi.h 的 enum z8_ai_slot_id）。
SLOT_BY_CARD_NAME: dict[str, int] = {
    "PCNNP744.BIN": 0,  # Z8_AI_SLOT_BIRD744
    "PCNNP754.BIN": 4,  # Z8_AI_SLOT_AIRPLANE754
    "PCNNP700.BIN": 5,  # Z8_AI_SLOT_PEOPLE700
    "PCNNP740.BIN": 6,  # Z8_AI_SLOT_ANIMAL740
    "PCNNP750.BIN": 7,  # Z8_AI_SLOT_VEHICLE750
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


def _check_slot(card_name: str, data: bytes, path: Path) -> None:
    """IPU 文件（投放到 PCNNP 名字的文件）的 Z8M1 槽号必须等于这个名字对应的槽。"""
    expected = SLOT_BY_CARD_NAME.get(card_name)
    if expected is None:
        return  # QData 与 ZF_GRAIN.BIN 没有 Z8M1 头
    found = slot_id(data)
    found_text = "no Z8M1 header" if found is None else f"slot_id {found}"
    if found != expected:
        raise RuntimeError(
            f"card asset {path}: expected Z8M1 slot_id {expected} for card name "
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
    _check_slot(entry["card_name"], data, path)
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

    selection 是 {类别: 版本}，版本是 stock 时这个类别不放文件。类别必须是清单里的
    模型类别（filmsim 不算，ZF_GRAIN.BIN 由 place_selection() 的 zf_grain 决定），
    版本必须是 stock 或清单里这个类别的版本，否则抛 ValueError。返回的是条目的副本，
    清单不改动。
    """
    index = _index(manifest)
    chosen: dict[str, dict] = {}
    for category, version in selection.items():
        if category not in MODEL_CATEGORIES:
            raise ValueError(
                f"category {category!r} is not a model category; {ZF_GRAIN_NAME} follows "
                "the zf_grain argument of place_selection(), not the selection"
            )
        versions = sorted(v for c, v in index if c == category)
        if not versions:
            raise ValueError(
                f"unknown model category {category!r}; the manifest lists "
                f"{sorted(c for c in MODEL_CATEGORIES if any(k[0] == c for k in index))}"
            )
        if version == STOCK_VERSION:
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
    - owned_names：图形界面拥有的 8 个固定文件名，顺序同 OWNED_NAMES。
    - default_selection：{类别: 默认版本}，默认选择（鸟类 744 是 field1，D16）。
    - zf_grain_default：True，ZF_GRAIN.BIN 默认写入（D14）。
    - categories：7 个模型类别，键的顺序是目录的顺序。每个类别有 label、card_name
      （投放时的固定文件名）、default（默认版本）和 versions。每个版本有 label、
      card_name、path（相对 card-assets/ 的源文件路径）、size、sha256 和 source；
      选原厂（stock）的版本没有文件，后四项是 None。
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
                "card_name": category.card_name,
                "path": variant.path,
                "size": variant.size,
                "sha256": variant.file_sha256,
                "source": variant.source,
            }
        categories[key] = {
            "label": category.label,
            "card_name": category.card_name,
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
    zf_grain: bool = True,
    assets_dir: Path = CARD_ASSETS_DIR,
    progress: dict[str, list] | None = None,
) -> dict:
    """按选择把模型文件投放到 fwext_dir（输出目录里的 FWEXT，可以直接是存储卡）。

    规则（设计 4.6、C12、D14、S7）：
    - 目录不存在就创建，已存在不报错。目录本身是符号链接时拒绝（RuntimeError），
      不顺着链接改别的目录。
    - 7 个模型固定文件名：选了非原厂版本就写入或覆盖，选原厂就删除，不存在时不做事。
      selection 必须给清单里的每个模型类别一个版本，漏掉类别是 ValueError，因为
      每个固定文件名的去留都要由选择明确决定。
    - ZF_GRAIN.BIN：zf_grain 为真时写入或覆盖，为假时删除。清单里必须有它的条目。
    - 其他文件和子目录一律不动，名字列在报告的 unowned 里。
    - 目录里上一次生成被中断时留下的临时文件（名字以 TMP_PREFIX 开头的普通文件）
      在写入之前删掉，不列进 unowned。这样的符号链接和目录不动，列进 unowned。
    - 写入的文件一律用大写的固定文件名。

    顺序：先核对全部要写的源文件（大小、SHA-256、Z8M1 槽号），全部通过才创建目录，
    所以核对失败时目录没有创建，也没有删除或写入任何文件。然后先删除后写入：中途
    出错时卡上少一个模型文件（相机用原厂），不会留下用户没有选的旧文件。

    写入的每个文件先写进同目录的临时文件，再 os.replace 到固定文件名；固定文件名上
    原来的文件（包括硬链接到的文件）先删掉再放新文件，所以别的目录里通过硬链接
    连到同一个文件的文件不会被改写。

    返回 {"written": [...], "deleted": [...], "unowned": [名字，已排序]}。
    written 每项是 {card_name, source_version, sha256, overwritten}，sha256 是清单里
    源文件的哈希，overwritten 表示这个固定文件名原来有文件。deleted 每项是
    {card_name, reason, sha256}，sha256 是被删文件的哈希，reason 是促成这次删除的
    选择：这个类别选了原厂是 "stock"，没有勾选 ZF_GRAIN.BIN 是 "zf_grain unchecked"。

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
    if zf_grain:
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
                reason = (
                    ZF_GRAIN_UNCHECKED_REASON
                    if name == ZF_GRAIN_NAME
                    else STOCK_REASON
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
