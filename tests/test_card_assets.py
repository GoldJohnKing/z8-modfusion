"""卡上资源清单与 FWEXT 投放规则测试（z8aio.card_assets）。

合成数据都在 tmp_path 里现做：33 个合成文件，以及按这些文件算出大小和哈希的清单。
带模型头的文件按卡名写期望的头：Z8M1 槽号类写 64 字节头（+0x08 是 slot_id，
+0x20 是 model_version），BC2U、M1U3、Z8BD、Z8FA、Z8L5 魔数类写 4 字节魔数，
QDATA 与 ZF_GRAIN.BIN 写裸内容。真实数据有两项：入库的 rules/card-assets.json，
以及只在本地保留的 card-assets/（不入 Git，缺目录时跳过）。
"""

import copy
import hashlib
import json
import os
import stat
import struct
from pathlib import Path

import pytest

from z8aio import card_assets

# 源文件路径 -> (类别, 版本, 投放到 FWEXT 时的固定文件名)，与 rules/card-assets.json
# 的 33 个条目一致（expeed7-models@2b7dc26 加 Nikon 固件提取的 ZF_GRAIN.BIN）。
TABLE = {
    "ipu/PCNNP700.BIN": ("700", "opt", "PCNNP700.BIN"),
    "ipu/PCNNP740.BIN": ("740", "opt", "PCNNP740.BIN"),
    "ipu/PCNNP744_V2.BIN": ("744", "v2", "PCNNP744.BIN"),
    "ipu/PCNNP744_V3.BIN": ("744", "v3", "PCNNP744.BIN"),
    "ipu/PCNNP744_V3_CAL.BIN": ("744", "v3_cal", "PCNNP744.BIN"),
    "ipu/PCNNP744_V4.BIN": ("744", "v4", "PCNNP744.BIN"),
    "ipu/PCNNP744_V5_1.BIN": ("744", "v5_1", "PCNNP744.BIN"),
    "ipu/PCNNP744_V5_384.BIN": ("744", "v5_384", "PCNNP744.BIN"),
    "ipu/PCNNP744_TRUNK1.BIN": ("744", "trunk1", "PCNNP744.BIN"),
    "ipu/PCNNP744_RADAR1.BIN": ("74r", "radar1", "PCNNP74R.BIN"),
    "ipu/PCNNP750.BIN": ("750", "opt", "PCNNP750.BIN"),
    "ipu/PCNNP750_CAL.BIN": ("750", "cal", "PCNNP750.BIN"),
    "ipu/PCNNP754.BIN": ("754", "opt", "PCNNP754.BIN"),
    "core2_hd/BIRD_C2_V5_BC2U.BIN": ("bird_c2", "v5", "BIRD_C2.BIN"),
    "core2_hd/BIRD_C2_V6_BC2U.BIN": ("bird_c2", "v6", "BIRD_C2.BIN"),
    "core2_hd/BIRD_V4L_576_V1.BIN": ("bird_c2", "v4l_576", "BIRD_C2.BIN"),
    "core2_hd/FACE_C2_384_V2.BIN": ("face_c2", "v2", "FACE_C2.BIN"),
    "core2_hd/M1U384.BIN": ("m1u", "m1u384", "M1U384.BIN"),
    "core2_hd/M1U480_V3.BIN": ("m1u", "m1u480_v3", "M1U480.BIN"),
    "core2_hd/V4L_AUTO_576_V1.BIN": ("m1u", "v4l_auto_576", "M1U480.BIN"),
    "neupro_s/BIRDNP_V2.BIN": ("birdnp", "v2", "BIRDNP.BIN"),
    "neupro_s/FACENP_V3_PCS16.BIN": ("facenp", "v3_pcs16", "FACENP.BIN"),
    "neupro_s/FACENP_V4.BIN": ("facenp", "v4", "FACENP.BIN"),
    "neupro_s/QDATA_ANI.BIN": ("qdata_ani", "v1", "QDATA_ANI.BIN"),
    "neupro_s/QDATA_ANI_CAL.BIN": ("qdata_ani", "cal", "QDATA_ANI.BIN"),
    "neupro_s/QDATA_ANI_V2.BIN": ("qdata_ani", "v2", "QDATA_ANI.BIN"),
    "neupro_s/QDATA_VEH.BIN": ("qdata_veh", "v1", "QDATA_VEH.BIN"),
    "neupro_s/QDATA_VEH_CAL.BIN": ("qdata_veh", "cal", "QDATA_VEH.BIN"),
    "neupro_s/QDATA_VEH_V2.BIN": ("qdata_veh", "v2", "QDATA_VEH.BIN"),
    "arm64/BODYMDL_V1_COMPACT89K.BIN": ("bodynp", "compact89k", "BODYNP.BIN"),
    "arm64/FACEMDL_A1A_V2.BIN": ("a1a", "v2", "FACEMDL_A1A.BIN"),
    "arm64/LAND5MDL_V2.BIN": ("land5", "v2", "LAND5MDL.BIN"),
    "filmsim/ZF_GRAIN.BIN": ("filmsim", "grain", "ZF_GRAIN.BIN"),
}

# z8-extended 的 z8_ai_hub_abi.h（enum z8_ai_slot_id）：每个带 Z8M1 头的固定文件名
# 对应的槽。PCNNP74R.BIN 是 744 槽的雷达形态；BIRDNP.BIN 与 FACENP.BIN 是独立槽。
SLOTS = {
    "PCNNP744.BIN": 0,
    "PCNNP74R.BIN": 0,
    "PCNNP754.BIN": 4,
    "PCNNP700.BIN": 5,
    "PCNNP740.BIN": 6,
    "PCNNP750.BIN": 7,
    "BIRDNP.BIN": 8,
    "FACENP.BIN": 1,
}

# 每个卡名可接受的前 4 字节魔数。M1U480.BIN 的两个规格分别用 M1U3 和 BC2U 头；
# QDATA 与 ZF_GRAIN.BIN 没有固定魔数，不做头校验。
MAGICS = {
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

OWNED_NAMES = (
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

# 由选择决定去留的 16 个类别，按报告顺序。filmsim 不在其中，ZF_GRAIN.BIN 总是写入。
MODEL_CATEGORIES = (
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

# 每个类别的种类：replacement 固件里有原厂权重、可以选原厂；additive 没有原厂对应。
KINDS = {
    "700": "replacement",
    "740": "replacement",
    "744": "replacement",
    "74r": "additive",
    "750": "replacement",
    "754": "replacement",
    "qdata_ani": "replacement",
    "qdata_veh": "replacement",
    "bird_c2": "additive",
    "m1u": "additive",
    "face_c2": "additive",
    "birdnp": "additive",
    "facenp": "additive",
    "a1a": "additive",
    "land5": "additive",
    "bodynp": "additive",
}
REPLACEMENT_CATEGORIES = tuple(c for c in MODEL_CATEGORIES if KINDS[c] == "replacement")
ADDITIVE_CATEGORIES = tuple(c for c in MODEL_CATEGORIES if KINDS[c] == "additive")

# 每个类别拥有的卡名，按 OWNED_NAMES 的顺序。m1u 一对多，其余类别一个。
CATEGORY_CARD_NAMES = {
    "700": ("PCNNP700.BIN",),
    "740": ("PCNNP740.BIN",),
    "744": ("PCNNP744.BIN",),
    "74r": ("PCNNP74R.BIN",),
    "750": ("PCNNP750.BIN",),
    "754": ("PCNNP754.BIN",),
    "qdata_ani": ("QDATA_ANI.BIN",),
    "qdata_veh": ("QDATA_VEH.BIN",),
    "bird_c2": ("BIRD_C2.BIN",),
    "m1u": ("M1U384.BIN", "M1U480.BIN"),
    "face_c2": ("FACE_C2.BIN",),
    "birdnp": ("BIRDNP.BIN",),
    "facenp": ("FACENP.BIN",),
    "a1a": ("FACEMDL_A1A.BIN",),
    "land5": ("LAND5MDL.BIN",),
    "bodynp": ("BODYNP.BIN",),
    "filmsim": ("ZF_GRAIN.BIN",),
}

# 图形界面的默认选择（与 z8aio.catalog 一致，鸟类默认 V4）。
DEFAULT_SELECTION = {
    "700": "opt",
    "740": "opt",
    "744": "v4",
    "74r": "radar1",
    "750": "cal",
    "754": "opt",
    "qdata_ani": "v2",
    "qdata_veh": "v2",
    "bird_c2": "v5",
    "m1u": "m1u480_v3",
    "face_c2": "v2",
    "birdnp": "v2",
    "facenp": "v4",
    "a1a": "v2",
    "land5": "v2",
    "bodynp": "compact89k",
}

# _selection()（replacement 类别全部选原厂）投放的文件，按 OWNED_NAMES 的顺序。
BASE_WRITTEN = (
    ("74r", "radar1", "PCNNP74R.BIN"),
    ("bird_c2", "v5", "BIRD_C2.BIN"),
    ("m1u", "m1u480_v3", "M1U480.BIN"),
    ("face_c2", "v2", "FACE_C2.BIN"),
    ("birdnp", "v2", "BIRDNP.BIN"),
    ("facenp", "v4", "FACENP.BIN"),
    ("a1a", "v2", "FACEMDL_A1A.BIN"),
    ("land5", "v2", "LAND5MDL.BIN"),
    ("bodynp", "compact89k", "BODYNP.BIN"),
)
BASE_CARD_NAMES = tuple(card_name for _, _, card_name in BASE_WRITTEN)

# DEFAULT_SELECTION 投放的固定文件名：m1u 的默认版本 m1u480_v3 投放 M1U480.BIN，
# 所以 M1U384.BIN 不在其中。
DEFAULT_CARD_NAMES = tuple(name for name in OWNED_NAMES if name != "M1U384.BIN")

OLD_TIME = 1_600_000_000  # 2020-09-13，早于任何一次测试写入

needs_card_assets = pytest.mark.skipif(
    not card_assets.CARD_ASSETS_DIR.is_dir(),
    reason="card-assets/ 只在本地保留，不入 Git",
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _z8m1(slot: int, model_version: int, body: bytes) -> bytes:
    """最小的 Z8M1 文件：64 字节头加载荷。头里只填魔数、slot_id 和 model_version。"""
    header = bytearray(64)
    header[0:4] = b"Z8M1"
    struct.pack_into("<I", header, 0x08, slot)
    struct.pack_into("<I", header, 0x20, model_version)
    return bytes(header) + body


def _asset(category: str, version: str, card_name: str) -> bytes:
    """合成文件：按卡名写期望的文件头，M1U480.BIN 的 v4l_auto_576 规格用 BC2U 头。

    Z8M1 槽号类写 64 字节头；BC2U、M1U3、Z8BD、Z8FA、Z8L5 魔数类写 4 字节魔数；
    QDATA 与 ZF_GRAIN.BIN 没有固定魔数，写裸内容。
    """
    body = hashlib.sha256(f"{category}:{version}".encode()).digest() * 8
    if card_name in SLOTS:
        return _z8m1(SLOTS[card_name], 1, body)
    magics = MAGICS.get(card_name)
    if magics is None:
        return body
    magic = b"BC2U" if (category, version) == ("m1u", "v4l_auto_576") else magics[0]
    return magic + body


def _write(path: Path, data: bytes, old_time: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if old_time:
        os.utime(path, (OLD_TIME, OLD_TIME))


def _selection(**versions: str) -> dict[str, str]:
    """replacement 类别默认选原厂，additive 类别默认选默认版本，再用关键字参数覆盖。"""
    return {
        category: versions.get(
            category,
            "stock" if KINDS[category] == "replacement" else DEFAULT_SELECTION[category],
        )
        for category in MODEL_CATEGORIES
    }


def _base_report() -> dict:
    """_selection() 投放一次的报告：9 个 additive 类别的默认版本加 ZF_GRAIN.BIN。"""
    written = [
        {
            "card_name": card_name,
            "source_version": version,
            "sha256": _sha(_asset(category, version, card_name)),
            "overwritten": False,
        }
        for category, version, card_name in BASE_WRITTEN
    ]
    written.append(
        {
            "card_name": "ZF_GRAIN.BIN",
            "source_version": "grain",
            "sha256": _sha(_asset("filmsim", "grain", "ZF_GRAIN.BIN")),
            "overwritten": False,
        }
    )
    return {"written": written, "deleted": [], "unowned": []}


def _snapshot(root: Path) -> dict[str, tuple]:
    """root 里每一项的类型、内容和修改时间。root 自己不在内。"""
    out = {}
    for path in sorted(root.rglob("*")):
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            kind, data = "link", None
        elif stat.S_ISDIR(info.st_mode):
            kind, data = "dir", None
        else:
            kind, data = "file", path.read_bytes()
        out[path.relative_to(root).as_posix()] = (kind, data, info.st_mtime_ns)
    return out


@pytest.fixture
def synthetic(tmp_path: Path) -> tuple[dict, Path]:
    """写好 33 个合成文件，返回 (清单, 资源目录)。清单的大小和哈希由这些文件算出。"""
    assets_dir = tmp_path / "card-assets"
    files = []
    for path, (category, version, card_name) in TABLE.items():
        raw = _asset(category, version, card_name)
        _write(assets_dir / path, raw)
        files.append(
            {
                "path": path,
                "size": len(raw),
                "sha256": _sha(raw),
                "source": "synthetic",
                "card_name": card_name,
                "category": category,
                "version": version,
            }
        )
    return {"schema": "z8aio-card-assets/v1", "files": files}, assets_dir


# ---------------------------------------------------------------------------
# Z8M1 头
# ---------------------------------------------------------------------------


def test_slot_id_reads_plus_0x08_and_model_version_reads_plus_0x20():
    data = _z8m1(0, 9, b"body")
    assert card_assets.slot_id(data) == 0
    assert card_assets.model_version(data) == 9
    for without_header in (b"no header here", b"ZFG1" + bytes(60), b"Z8M1" + bytes(7)):
        assert card_assets.slot_id(without_header) is None
        assert card_assets.model_version(without_header) is None


def test_owned_names_categories_and_slots_follow_the_upstream_tables():
    assert card_assets.OWNED_NAMES == OWNED_NAMES
    assert card_assets.SLOT_BY_CARD_NAME == SLOTS
    expected = {card_name: category for _, (category, _, card_name) in TABLE.items()}
    assert card_assets.CATEGORY_BY_CARD_NAME == expected
    assert card_assets.MODEL_CATEGORIES == MODEL_CATEGORIES


def test_magic_by_card_name_dispatches_the_header_check():
    assert card_assets.MAGIC_BY_CARD_NAME == MAGICS
    # QDATA 与 ZF_GRAIN.BIN 没有魔数条目，不校验头
    for name in ("QDATA_ANI.BIN", "QDATA_VEH.BIN", "ZF_GRAIN.BIN"):
        assert name not in card_assets.MAGIC_BY_CARD_NAME


def test_category_kinds_split_the_sixteen_model_categories():
    """kind 常量覆盖 16 个类别：replacement 可以选原厂，additive 必须是具体版本。"""
    assert card_assets.KIND_REPLACEMENT == "replacement"
    assert card_assets.KIND_ADDITIVE == "additive"
    assert set(card_assets.CATEGORY_KIND) == set(MODEL_CATEGORIES)
    for category in MODEL_CATEGORIES:
        assert card_assets.CATEGORY_KIND[category] == KINDS[category], category


def test_category_card_names_group_the_m1u_pair_under_one_category():
    """每个类别拥有的卡名按 OWNED_NAMES 的顺序；m1u 一对多，其余类别一个。"""
    assert card_assets.CATEGORY_CARD_NAMES == CATEGORY_CARD_NAMES


# ---------------------------------------------------------------------------
# 清单
# ---------------------------------------------------------------------------


def _load(tmp_path: Path, manifest: dict) -> dict:
    path = tmp_path / "card-assets.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return card_assets.load_manifest(path)


def test_load_manifest_reads_a_clean_manifest_and_returns_it(synthetic, tmp_path):
    manifest, _ = synthetic
    assert _load(tmp_path, manifest) == manifest
    bad = {**manifest, "schema": "z8aio-card-assets/v2"}
    with pytest.raises(ValueError, match="schema"):
        _load(tmp_path, bad)


def test_manifest_entries_outside_their_category_are_refused(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    bird_cal = next(f for f in manifest["files"] if f["path"] == "ipu/PCNNP750_CAL.BIN")

    renamed_outside = copy.deepcopy(manifest)  # 人物的文件投成鸟类的名字
    renamed_outside["files"][0]["card_name"] = "PCNNP744.BIN"
    not_owned = copy.deepcopy(manifest)  # 投到程序不拥有的名字
    not_owned["files"][0]["card_name"] = "BIRD_C3.BIN"
    twice = copy.deepcopy(manifest)  # 同一类别同一版本两个文件
    twice["files"].append({**bird_cal, "path": "ipu/PCNNP750_CAL (copy).BIN"})

    for bad, fragment in (
        (renamed_outside, "category"),
        (not_owned, "owned"),
        (twice, "750"),
    ):
        with pytest.raises(ValueError) as ei:
            _load(tmp_path, bad)
        assert fragment in str(ei.value), fragment
        # 没经过 load_manifest 的字典也一样拦住
        with pytest.raises(ValueError):
            card_assets.selection_files(bad, _selection())

    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "PCNNP744.BIN", b"the file placed last time", old_time=True)
    before = _snapshot(fwext)
    with pytest.raises(ValueError):
        card_assets.place_selection(
            fwext, renamed_outside, _selection(), assets_dir=assets_dir
        )
    assert _snapshot(fwext) == before


def test_real_manifest_lists_the_design_table():
    manifest = card_assets.load_manifest()
    files = manifest["files"]
    assert manifest["schema"] == "z8aio-card-assets/v1"
    assert len(files) == 33
    assert {f["path"]: (f["category"], f["version"], f["card_name"]) for f in files} == TABLE
    assert sum(f["size"] for f in files) == 46_786_854  # expeed7-models@2b7dc26 的字节数
    for entry in files:
        assert entry["card_name"] in OWNED_NAMES
        assert len(entry["sha256"]) == 64
        assert entry["sha256"] == entry["sha256"].lower()
        int(entry["sha256"], 16)
        assert isinstance(entry["size"], int) and entry["size"] > 0
        assert entry["source"]
    by_path = {f["path"]: f for f in files}
    assert by_path["filmsim/ZF_GRAIN.BIN"]["source"] == "Nikon firmware extraction"
    assert sum(f["source"] == "expeed7-models@2b7dc26" for f in files) == 32


@needs_card_assets
def test_real_card_assets_match_the_manifest_and_their_slots(tmp_path):
    manifest = card_assets.load_manifest()
    counts = card_assets.verify_card_assets(manifest)
    assert counts == {"files": 33, "bytes": 46_786_854, "unlisted_files": 0}

    # +0x08 是槽号，+0x20 是模型版本号。Z8M1 文件的槽号都对得上卡名，其他文件没有
    # Z8M1 头。鸟类七个文件的槽号都是 0，版本号各不相同；雷达文件占同一个槽。
    bird_versions = {}
    radar_versions = {}
    for entry in manifest["files"]:
        data = (card_assets.CARD_ASSETS_DIR / entry["path"]).read_bytes()
        if entry["card_name"] not in SLOTS:
            assert card_assets.slot_id(data) is None  # 没有 Z8M1 头的文件
            continue
        assert card_assets.slot_id(data) == SLOTS[entry["card_name"]], entry["path"]
        if entry["category"] == "744":
            bird_versions[entry["version"]] = card_assets.model_version(data)
        if entry["category"] == "74r":
            radar_versions[entry["version"]] = card_assets.model_version(data)
    assert bird_versions == {
        "v2": 2,
        "v3": 3,
        "v3_cal": 3,
        "v4": 4,
        "v5_1": 6,
        "v5_384": 5,
        "trunk1": 8,
    }
    assert radar_versions == {"radar1": 6}

    # 用默认选择真实投放一次（744 默认 V4），逐字节相同。
    fwext = tmp_path / "FWEXT"
    report = card_assets.place_selection(fwext, manifest, DEFAULT_SELECTION)
    assert [w["card_name"] for w in report["written"]] == list(DEFAULT_CARD_NAMES)
    assert report["deleted"] == []
    assert report["unowned"] == []
    by_name = {w["card_name"]: w for w in report["written"]}
    assert by_name["PCNNP744.BIN"]["source_version"] == "v4"
    for entry in manifest["files"]:
        if entry["version"] == by_name.get(entry["card_name"], {}).get("source_version"):
            assert (fwext / entry["card_name"]).read_bytes() == (
                card_assets.CARD_ASSETS_DIR / entry["path"]
            ).read_bytes()


# ---------------------------------------------------------------------------
# verify_card_assets
# ---------------------------------------------------------------------------


def test_verify_card_assets_reports_a_wrong_hash(synthetic):
    manifest, assets_dir = synthetic
    total = sum(f["size"] for f in manifest["files"])
    assert card_assets.verify_card_assets(manifest, assets_dir) == {
        "files": 33,
        "bytes": total,
        "unlisted_files": 0,
    }

    entry = next(f for f in manifest["files"] if f["card_name"] == "PCNNP744.BIN")
    path = assets_dir / entry["path"]
    raw = bytearray(path.read_bytes())
    raw[-1] ^= 0xFF  # 长度不变，只有内容变
    path.write_bytes(bytes(raw))
    with pytest.raises(RuntimeError) as ei:
        card_assets.verify_card_assets(manifest, assets_dir)
    message = str(ei.value)
    assert entry["path"] in message
    assert entry["sha256"] in message
    assert _sha(raw) in message


def test_verify_card_assets_reports_a_missing_file_and_a_wrong_size(synthetic):
    manifest, assets_dir = synthetic
    grain = assets_dir / "filmsim/ZF_GRAIN.BIN"
    keep = grain.read_bytes()
    grain.unlink()
    with pytest.raises(RuntimeError) as ei:
        card_assets.verify_card_assets(manifest, assets_dir)
    assert "filmsim/ZF_GRAIN.BIN" in str(ei.value)
    assert "missing" in str(ei.value)
    grain.write_bytes(keep)

    vehicle = assets_dir / "neupro_s/QDATA_VEH_CAL.BIN"
    size = vehicle.stat().st_size
    vehicle.write_bytes(vehicle.read_bytes() + b"\x00")
    with pytest.raises(RuntimeError) as ei:
        card_assets.verify_card_assets(manifest, assets_dir)
    message = str(ei.value)
    assert "neupro_s/QDATA_VEH_CAL.BIN" in message
    assert f"expected size {size}, found {size + 1}" in message


def test_verify_card_assets_counts_files_the_manifest_does_not_list(synthetic):
    manifest, assets_dir = synthetic
    _write(assets_dir / "ipu" / "README.txt", b"not in the manifest")
    assert card_assets.verify_card_assets(manifest, assets_dir)["unlisted_files"] == 1


# ---------------------------------------------------------------------------
# selection_files
# ---------------------------------------------------------------------------


def test_selection_files_renames_inside_the_category(synthetic):
    manifest, assets_dir = synthetic
    untouched = copy.deepcopy(manifest)
    selection = _selection(**{"744": "v3_cal", "750": "cal", "qdata_ani": "cal", "qdata_veh": "v2"})

    files = card_assets.selection_files(manifest, selection)

    assert [(f["category"], f["version"], f["card_name"], f["path"]) for f in files] == [
        ("744", "v3_cal", "PCNNP744.BIN", "ipu/PCNNP744_V3_CAL.BIN"),
        ("74r", "radar1", "PCNNP74R.BIN", "ipu/PCNNP744_RADAR1.BIN"),
        ("750", "cal", "PCNNP750.BIN", "ipu/PCNNP750_CAL.BIN"),
        ("qdata_ani", "cal", "QDATA_ANI.BIN", "neupro_s/QDATA_ANI_CAL.BIN"),
        ("qdata_veh", "v2", "QDATA_VEH.BIN", "neupro_s/QDATA_VEH_V2.BIN"),
        ("bird_c2", "v5", "BIRD_C2.BIN", "core2_hd/BIRD_C2_V5_BC2U.BIN"),
        ("m1u", "m1u480_v3", "M1U480.BIN", "core2_hd/M1U480_V3.BIN"),
        ("face_c2", "v2", "FACE_C2.BIN", "core2_hd/FACE_C2_384_V2.BIN"),
        ("birdnp", "v2", "BIRDNP.BIN", "neupro_s/BIRDNP_V2.BIN"),
        ("facenp", "v4", "FACENP.BIN", "neupro_s/FACENP_V4.BIN"),
        ("a1a", "v2", "FACEMDL_A1A.BIN", "arm64/FACEMDL_A1A_V2.BIN"),
        ("land5", "v2", "LAND5MDL.BIN", "arm64/LAND5MDL_V2.BIN"),
        ("bodynp", "compact89k", "BODYNP.BIN", "arm64/BODYMDL_V1_COMPACT89K.BIN"),
    ]
    for entry in files:  # 卡名属于同一个类别，哈希等于源文件
        same_category = [e for e in manifest["files"] if e["category"] == entry["category"]]
        assert {e["card_name"] for e in same_category} == set(
            CATEGORY_CARD_NAMES[entry["category"]]
        )
        assert entry["card_name"] in CATEGORY_CARD_NAMES[entry["category"]]
        assert entry["sha256"] == _sha((assets_dir / entry["path"]).read_bytes())
    assert manifest == untouched
    # replacement 全部选原厂：只有 9 个 additive 类别的默认版本有文件
    base = card_assets.selection_files(manifest, _selection())
    assert [(f["category"], f["version"], f["card_name"]) for f in base] == [
        (category, version, card_name) for category, version, card_name in BASE_WRITTEN
    ]


def test_selection_files_places_the_m1u_card_name_of_the_chosen_variant(synthetic):
    """m1u 的三个版本投放两个卡名之一：m1u384 投 M1U384.BIN，另两个投 M1U480.BIN。"""
    manifest, _ = synthetic
    for version, card_name in (
        ("m1u384", "M1U384.BIN"),
        ("m1u480_v3", "M1U480.BIN"),
        ("v4l_auto_576", "M1U480.BIN"),
    ):
        files = card_assets.selection_files(manifest, {"m1u": version, "bodynp": "compact89k"})
        assert [(f["category"], f["version"], f["card_name"]) for f in files] == [
            ("m1u", version, card_name),
            ("bodynp", "compact89k", "BODYNP.BIN"),
        ]


def test_selection_files_refuses_stock_for_an_additive_category(synthetic):
    """additive 类别没有原厂对应：选 stock 抛 ValueError，消息里说明原因。"""
    manifest, _ = synthetic
    for category in ADDITIVE_CATEGORIES:
        with pytest.raises(ValueError) as ei:
            card_assets.selection_files(manifest, {category: "stock"})
        message = str(ei.value)
        assert "additive" in message
        assert category in message


# ---------------------------------------------------------------------------
# place_selection
# ---------------------------------------------------------------------------


def test_place_selection_leaves_unowned_files_alone(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    # 用户自己的文件和固件写的文件。有几个名字与固定文件名只差一点。
    unowned = {
        "BIRD_C3.BIN": b"user: another bird model",
        "M1U960.BIN": b"user: m1u960",
        "PCNNP745.BIN": b"user: looks like an owned name",
        "PCNNP744_V4.BIN": b"user: source name, not renamed",
        "PCNNP744.BIN.bak": b"user: backup of an old placement",
        "QDATA_ANI_V2.BIN": b"user: source name, not renamed",
        "ZF_GRAIN (copy).BIN": b"user: copy",
        "PCNNP_FORCE.REQ": b"",
        "ROUTEB_FORCE.REQ": b"",
        "AFOPT0.CFG": b"\x01\x00\x00\x00",
        "SCSEL1.CFG": b"\x00",
        "Thumbs.db": b"PK",
    }
    for name, data in unowned.items():
        _write(fwext / name, data, old_time=True)
    _write(fwext / "slots" / "slots-v1.json", b"{}", old_time=True)
    before = _snapshot(fwext)

    report = card_assets.place_selection(fwext, manifest, DEFAULT_SELECTION, assets_dir=assets_dir)

    after = _snapshot(fwext)
    for name in [*unowned, "slots", "slots/slots-v1.json"]:
        assert after[name] == before[name], name
    assert report["unowned"] == sorted([*unowned, "slots"])
    assert report["deleted"] == []
    assert [w["card_name"] for w in report["written"]] == list(DEFAULT_CARD_NAMES)
    assert (fwext / "PCNNP744.BIN").read_bytes() == (
        assets_dir / "ipu/PCNNP744_V4.BIN"
    ).read_bytes()
    assert set(os.listdir(fwext)) == set(unowned) | {"slots"} | set(DEFAULT_CARD_NAMES)


@pytest.mark.parametrize(
    ("path", "card_name", "bad_slot"),
    [
        ("ipu/PCNNP744_V4.BIN", "PCNNP744.BIN", 6),  # 鸟类文件带 740 的槽号
        ("ipu/PCNNP700.BIN", "PCNNP700.BIN", 0),  # 人物文件带鸟类的槽号
        ("ipu/PCNNP744_RADAR1.BIN", "PCNNP74R.BIN", 4),  # 雷达文件带飞机的槽号
        ("neupro_s/BIRDNP_V2.BIN", "BIRDNP.BIN", 1),  # 鸟眼文件带 VIP 人脸的槽号
        ("neupro_s/FACENP_V4.BIN", "FACENP.BIN", 8),  # VIP 人脸文件带鸟眼的槽号
    ],
)
def test_place_selection_refuses_a_slot_mismatch(
    synthetic, tmp_path, path, card_name, bad_slot
):
    manifest, assets_dir = synthetic
    # 改头里的槽号，再按改后的文件更新清单。SHA-256 核对能通过，只有槽号核对拦得住。
    source = assets_dir / path
    raw = bytearray(source.read_bytes())
    struct.pack_into("<I", raw, 0x08, bad_slot)
    source.write_bytes(bytes(raw))
    entry = next(f for f in manifest["files"] if f["path"] == path)
    entry["sha256"] = _sha(raw)

    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / card_name, b"the file placed last time", old_time=True)
    _write(fwext / "bird_c3.bin", b"user: another bird model", old_time=True)
    before = _snapshot(fwext)
    selection = _selection(**{entry["category"]: entry["version"]})

    with pytest.raises(RuntimeError) as ei:
        card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)

    message = str(ei.value)
    assert path in message
    assert card_name in message
    assert f"expected Z8M1 slot_id {SLOTS[card_name]}" in message
    assert f"found slot_id {bad_slot}" in message
    assert _snapshot(fwext) == before  # 已有的文件一个都没动

    fresh = tmp_path / "fresh" / "FWEXT"  # 新目录：拒绝后连目录都没建
    with pytest.raises(RuntimeError):
        card_assets.place_selection(fresh, manifest, selection, assets_dir=assets_dir)
    assert not fresh.parent.exists()


@pytest.mark.parametrize(
    ("path", "fragment"),
    [
        ("ipu/PCNNP744_V4.BIN", "expected header magic Z8M1"),  # Z8M1 文件换了错误魔数
        ("core2_hd/BIRD_C2_V5_BC2U.BIN", "expected header magic BC2U"),  # BC2U 文件
        ("core2_hd/M1U480_V3.BIN", "expected header magic M1U3 或 BC2U"),  # 两种魔数都不符
    ],
)
def test_place_selection_refuses_a_wrong_header_magic(synthetic, tmp_path, path, fragment):
    manifest, assets_dir = synthetic
    # 换掉前 4 字节再更新清单的哈希。SHA-256 核对能通过，只有魔数核对拦得住。
    source = assets_dir / path
    raw = bytearray(source.read_bytes())
    raw[0:4] = b"XXXX"
    source.write_bytes(bytes(raw))
    entry = next(f for f in manifest["files"] if f["path"] == path)
    entry["sha256"] = _sha(raw)

    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "PCNNP744.BIN", b"the file placed last time", old_time=True)
    before = _snapshot(fwext)
    selection = _selection(**{entry["category"]: entry["version"]})

    with pytest.raises(RuntimeError) as ei:
        card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)

    message = str(ei.value)
    assert path in message
    assert fragment in message
    assert "XXXX" in message
    assert _snapshot(fwext) == before  # 已有的文件一个都没动

    fresh = tmp_path / "fresh" / "FWEXT"  # 新目录：拒绝后连目录都没建
    with pytest.raises(RuntimeError):
        card_assets.place_selection(fresh, manifest, selection, assets_dir=assets_dir)
    assert not fresh.parent.exists()


@pytest.mark.parametrize(
    ("path", "card_name", "keep", "fragment"),
    [
        # 文件过短，连 4 字节魔数都读不满：found 是「无」
        ("core2_hd/BIRD_C2_V5_BC2U.BIN", "BIRD_C2.BIN", 3, "expected header magic BC2U"),
        # Z8M1 头不足 64 字节：魔数对，槽号读不出来
        ("neupro_s/FACENP_V4.BIN", "FACENP.BIN", 10, "found no Z8M1 header"),
    ],
)
def test_place_selection_refuses_a_truncated_header(
    synthetic, tmp_path, path, card_name, keep, fragment
):
    manifest, assets_dir = synthetic
    source = assets_dir / path
    raw = source.read_bytes()[:keep]
    source.write_bytes(raw)
    entry = next(f for f in manifest["files"] if f["path"] == path)
    entry["size"] = len(raw)
    entry["sha256"] = _sha(raw)

    fresh = tmp_path / "fresh" / "FWEXT"  # 拒绝后连目录都没建
    selection = _selection(**{entry["category"]: entry["version"]})
    with pytest.raises(RuntimeError) as ei:
        card_assets.place_selection(fresh, manifest, selection, assets_dir=assets_dir)

    message = str(ei.value)
    assert path in message
    assert card_name in message
    assert fragment in message
    assert not fresh.parent.exists()


def test_place_selection_accepts_both_m1u480_magics(synthetic, tmp_path):
    """M1U480.BIN 接受 M1U3 和 BC2U 两种魔数：m1u480_v3 用前者，v4l_auto_576 用后者。"""
    manifest, assets_dir = synthetic
    for version, magic in (("m1u480_v3", b"M1U3"), ("v4l_auto_576", b"BC2U")):
        fwext = tmp_path / version / "FWEXT"
        report = card_assets.place_selection(
            fwext, manifest, _selection(m1u=version), assets_dir=assets_dir
        )
        placed = next(w for w in report["written"] if w["card_name"] == "M1U480.BIN")
        assert placed["source_version"] == version
        data = (fwext / "M1U480.BIN").read_bytes()
        assert data[:4] == magic
        assert data == _asset("m1u", version, "M1U480.BIN")


def test_place_selection_overwrites_and_deletes(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    stale = {
        "PCNNP700.BIN": b"old: people",
        "PCNNP744.BIN": b"old: bird",
        "M1U480.BIN": b"old: m1u480",
        "ZF_GRAIN.BIN": b"old: grain",
    }
    for name, data in stale.items():
        _write(fwext / name, data, old_time=True)

    selection = _selection(
        **{
            "740": "opt",
            "744": "v4",
            "750": "cal",
            "qdata_ani": "cal",
            "qdata_veh": "v2",
            "m1u": "m1u384",
        }
    )
    report = card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)

    # 选原厂的类别：原因是 stock；m1u 换卡名：原因是 superseded。sha256 是被删文件的哈希
    assert report["deleted"] == [
        {"card_name": "PCNNP700.BIN", "reason": "stock", "sha256": _sha(b"old: people")},
        {"card_name": "M1U480.BIN", "reason": "superseded", "sha256": _sha(b"old: m1u480")},
    ]
    assert not (fwext / "PCNNP700.BIN").exists()
    assert not (fwext / "M1U480.BIN").exists()
    assert not (fwext / "PCNNP754.BIN").exists()
    assert [w["card_name"] for w in report["written"]] == [
        "PCNNP740.BIN",
        "PCNNP744.BIN",
        "PCNNP74R.BIN",
        "PCNNP750.BIN",
        "QDATA_ANI.BIN",
        "QDATA_VEH.BIN",
        "BIRD_C2.BIN",
        "M1U384.BIN",
        "FACE_C2.BIN",
        "BIRDNP.BIN",
        "FACENP.BIN",
        "FACEMDL_A1A.BIN",
        "LAND5MDL.BIN",
        "BODYNP.BIN",
        "ZF_GRAIN.BIN",
    ]
    assert [w["overwritten"] for w in report["written"]] == [
        False, True, False, False, False, False, False, False, False, False, False, False,
        False, False, True,
    ]
    v4 = (assets_dir / "ipu/PCNNP744_V4.BIN").read_bytes()
    assert report["written"][1] == {
        "card_name": "PCNNP744.BIN",
        "source_version": "v4",
        "sha256": _sha(v4),
        "overwritten": True,
    }
    for written in report["written"]:
        entry = next(
            f
            for f in manifest["files"]
            if f["card_name"] == written["card_name"] and f["version"] == written["source_version"]
        )
        assert written["sha256"] == entry["sha256"]
        assert (fwext / written["card_name"]).read_bytes() == (
            assets_dir / entry["path"]
        ).read_bytes()
    placed = {w["card_name"] for w in report["written"]}
    assert set(os.listdir(fwext)) == placed
    assert report["unowned"] == []


def test_place_selection_deletes_a_superseded_card_name(synthetic, tmp_path):
    """类别换版本或换卡名时旧卡名删除，原因是 superseded；选原厂的删除原因是 stock。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    first = card_assets.place_selection(
        fwext, manifest, _selection(m1u="m1u480_v3", **{"750": "cal"}), assets_dir=assets_dir
    )
    written = {w["card_name"]: w["source_version"] for w in first["written"]}
    assert written["M1U480.BIN"] == "m1u480_v3"
    assert written["PCNNP750.BIN"] == "cal"
    m1u480_sha = _sha(_asset("m1u", "m1u480_v3", "M1U480.BIN"))
    cal_sha = _sha(_asset("750", "cal", "PCNNP750.BIN"))

    second = card_assets.place_selection(
        fwext, manifest, _selection(m1u="m1u384", **{"750": "stock"}), assets_dir=assets_dir
    )
    assert second["deleted"] == [
        {"card_name": "PCNNP750.BIN", "reason": "stock", "sha256": cal_sha},
        {"card_name": "M1U480.BIN", "reason": "superseded", "sha256": m1u480_sha},
    ]
    assert not (fwext / "M1U480.BIN").exists()
    assert not (fwext / "PCNNP750.BIN").exists()
    placed = {w["card_name"]: w["source_version"] for w in second["written"]}
    assert placed["M1U384.BIN"] == "m1u384"
    assert "PCNNP750.BIN" not in placed
    assert (fwext / "M1U384.BIN").read_bytes() == _asset("m1u", "m1u384", "M1U384.BIN")


def test_place_selection_creates_a_missing_fwext_directory(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"

    report = card_assets.place_selection(fwext, manifest, _selection(), assets_dir=assets_dir)

    assert fwext.is_dir()
    assert sorted(os.listdir(fwext)) == sorted((*BASE_CARD_NAMES, "ZF_GRAIN.BIN"))
    grain = (assets_dir / "filmsim/ZF_GRAIN.BIN").read_bytes()
    assert (fwext / "ZF_GRAIN.BIN").read_bytes() == grain
    assert report == _base_report()


def test_place_selection_accepts_an_existing_fwext_directory(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "AFOPT0.CFG", b"\x01", old_time=True)

    report = card_assets.place_selection(fwext, manifest, _selection(), assets_dir=assets_dir)

    assert fwext.is_dir()
    # 已有的目录原样接受，里面不是本程序管理的文件一个字节都不动
    assert (fwext / "AFOPT0.CFG").read_bytes() == b"\x01"
    grain = (assets_dir / "filmsim/ZF_GRAIN.BIN").read_bytes()
    assert (fwext / "ZF_GRAIN.BIN").read_bytes() == grain
    assert report == {**_base_report(), "unowned": ["AFOPT0.CFG"]}


def test_place_selection_writes_only_additive_files_when_replacement_categories_pick_stock(
    synthetic, tmp_path
):
    """replacement 类别全部选原厂时只投放 9 个 additive 类别的文件；ZF_GRAIN.BIN 总是写入。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"

    report = card_assets.place_selection(fwext, manifest, _selection(), assets_dir=assets_dir)

    grain = (assets_dir / "filmsim/ZF_GRAIN.BIN").read_bytes()
    assert sorted(os.listdir(fwext)) == sorted((*BASE_CARD_NAMES, "ZF_GRAIN.BIN"))
    assert (fwext / "ZF_GRAIN.BIN").read_bytes() == grain
    for (category, version, card_name), w in zip(BASE_WRITTEN, report["written"]):
        assert w == {
            "card_name": card_name,
            "source_version": version,
            "sha256": _sha(_asset(category, version, card_name)),
            "overwritten": False,
        }
        assert (fwext / card_name).read_bytes() == _asset(category, version, card_name)
    assert report["deleted"] == []


def test_place_selection_needs_the_grain_entry(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    manifest["files"] = [f for f in manifest["files"] if f["card_name"] != "ZF_GRAIN.BIN"]
    fwext = tmp_path / "out" / "FWEXT"

    with pytest.raises(RuntimeError, match="ZF_GRAIN.BIN"):
        card_assets.place_selection(fwext, manifest, _selection(), assets_dir=assets_dir)

    assert not fwext.exists()


def test_place_selection_refuses_a_changed_source_and_writes_nothing(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    entry = next(f for f in manifest["files"] if f["path"] == "neupro_s/QDATA_ANI_V2.BIN")
    source = assets_dir / entry["path"]
    raw = bytearray(source.read_bytes())
    raw[0] ^= 0xFF  # 长度不变，只有内容变
    source.write_bytes(bytes(raw))
    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "QDATA_ANI.BIN", b"the file placed last time", old_time=True)
    before = _snapshot(fwext)
    selection = _selection(qdata_ani="v2")

    with pytest.raises(RuntimeError) as ei:
        card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)

    message = str(ei.value)
    assert entry["path"] in message
    assert entry["sha256"] in message
    assert _sha(raw) in message
    assert _snapshot(fwext) == before

    source.unlink()  # 源文件缺失：同样什么都不写
    with pytest.raises(RuntimeError, match="QDATA_ANI_V2"):
        card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)
    assert _snapshot(fwext) == before


def test_selection_errors_name_the_culprit_and_place_nothing(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "PCNNP744.BIN", b"the file placed last time", old_time=True)
    before = _snapshot(fwext)
    missing_category = {k: v for k, v in _selection().items() if k != "744"}
    cases = [
        (_selection(**{"744": "v9"}), "v9"),  # 版本拼错：不能当成原厂去删文件
        (_selection(m1u="stock"), "additive"),  # additive 类别没有原厂对应
        ({**_selection(), "745": "opt"}, "745"),  # 清单里没有的类别
        ({**_selection(), "filmsim": "grain"}, "filmsim"),  # ZF_GRAIN.BIN 总是写入，不归选择管
        (missing_category, "744"),  # 漏掉一个类别
    ]

    for selection, fragment in cases:
        with pytest.raises(ValueError) as ei:
            card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)
        assert fragment in str(ei.value), fragment
        assert _snapshot(fwext) == before
    for selection, fragment in cases[:4]:
        with pytest.raises(ValueError, match=fragment):
            card_assets.selection_files(manifest, selection)


def test_place_selection_treats_a_case_variant_of_an_owned_name_as_the_owned_file(
    synthetic, tmp_path
):
    """Windows 和存储卡的文件系统不区分大小写，pcnnp744.bin 就是 PCNNP744.BIN。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "pcnnp744.bin", b"old: bird", old_time=True)
    _write(fwext / "PcnnP700.Bin", b"old: people", old_time=True)
    _write(fwext / "bird_c3.bin", b"user: another bird model", old_time=True)

    report = card_assets.place_selection(
        fwext, manifest, _selection(**{"744": "v4"}), assets_dir=assets_dir
    )

    assert sorted(os.listdir(fwext)) == sorted(
        ["PCNNP744.BIN", "ZF_GRAIN.BIN", "bird_c3.bin", *BASE_CARD_NAMES]
    )
    assert (fwext / "PCNNP744.BIN").read_bytes() == (
        assets_dir / "ipu/PCNNP744_V4.BIN"
    ).read_bytes()
    assert report["deleted"] == [
        {"card_name": "PCNNP700.BIN", "reason": "stock", "sha256": _sha(b"old: people")}
    ]
    assert report["unowned"] == ["bird_c3.bin"]
    assert next(w for w in report["written"] if w["card_name"] == "PCNNP744.BIN")["overwritten"]


def test_place_selection_refuses_two_case_variants_of_one_owned_name(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    _write(fwext / "PCNNP744.BIN", b"a")
    _write(fwext / "pcnnp744.bin", b"b")
    if (fwext / "PCNNP744.BIN").read_bytes() == b"b":
        pytest.skip("文件系统不区分大小写，建不出两个文件")
    before = _snapshot(fwext)

    with pytest.raises(RuntimeError, match="pcnnp744.bin"):
        card_assets.place_selection(
            fwext, manifest, _selection(**{"744": "v4"}), assets_dir=assets_dir
        )

    assert _snapshot(fwext) == before


def test_place_selection_refuses_a_link_or_a_directory_at_an_owned_name(synthetic, tmp_path):
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    user_file = tmp_path / "user" / "my-bird.BIN"
    _write(user_file, b"user: bird model", old_time=True)
    fwext.mkdir(parents=True)
    try:
        (fwext / "PCNNP744.BIN").symlink_to(user_file)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"无法建符号链接：{exc}")
    (fwext / "QDATA_ANI.BIN").mkdir()  # 目录占着固定文件名
    before = _snapshot(fwext)

    with pytest.raises(RuntimeError, match="PCNNP744.BIN"):
        card_assets.place_selection(
            fwext, manifest, _selection(**{"744": "v4"}), assets_dir=assets_dir
        )

    assert _snapshot(fwext) == before
    assert user_file.read_bytes() == b"user: bird model"  # 没有顺着链接写进去
    assert os.lstat(user_file).st_mtime_ns == OLD_TIME * 10**9

    (fwext / "PCNNP744.BIN").unlink()
    with pytest.raises(RuntimeError, match="QDATA_ANI.BIN"):
        card_assets.place_selection(
            fwext, manifest, _selection(**{"744": "v4"}), assets_dir=assets_dir
        )
    assert _snapshot(fwext) == {k: v for k, v in before.items() if k != "PCNNP744.BIN"}


# ---------------------------------------------------------------------------
# 写入方式与顺序（裁定 R59）
# ---------------------------------------------------------------------------


def test_place_selection_refuses_a_symlinked_fwext_directory(synthetic, tmp_path):
    """目录本身是符号链接时拒绝（裁定 R59）：不顺着链接改别的目录，目标目录原样。"""
    manifest, assets_dir = synthetic
    real = tmp_path / "elsewhere"
    _write(real / "AFOPT0.CFG", b"user: config", old_time=True)
    fwext = tmp_path / "out" / "FWEXT"
    fwext.parent.mkdir()
    try:
        fwext.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"无法建符号链接：{exc}")
    before = _snapshot(real)

    with pytest.raises(RuntimeError, match="symbolic link"):
        card_assets.place_selection(
            fwext, manifest, DEFAULT_SELECTION, assets_dir=assets_dir
        )

    assert fwext.is_symlink()
    assert _snapshot(real) == before


def test_place_selection_writes_through_a_temporary_file_and_replaces_the_name(
    synthetic, tmp_path, monkeypatch
):
    """每个文件先写进同目录的临时文件，再 os.replace 到固定文件名。

    固定文件名上有硬链接时，换掉的是这个目录项，别的目录里的那个文件不被顺着链接改写。
    """
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    fwext.mkdir(parents=True)
    keep = tmp_path / "elsewhere" / "keep.BIN"
    _write(keep, b"old: bird", old_time=True)
    try:
        os.link(keep, fwext / "PCNNP744.BIN")
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"无法建硬链接：{exc}")
    replaced = []
    real_replace = os.replace

    def spy_replace(src, dst, *args, **kwargs):
        replaced.append((Path(src), Path(dst)))
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(card_assets.os, "replace", spy_replace)

    report = card_assets.place_selection(
        fwext, manifest, DEFAULT_SELECTION, assets_dir=assets_dir
    )

    written = {w["card_name"] for w in report["written"]}
    assert written == set(DEFAULT_CARD_NAMES)
    # 每个写入都经过 os.replace，临时文件在同一目录，名字不是固定文件名
    assert {dst.name for _src, dst in replaced} == written
    for src, dst in replaced:
        assert src.parent == fwext and src != dst
        assert src.name.endswith(".tmp") and src.name.upper() not in OWNED_NAMES
    # 结束后目录里只有 17 个投放的固定文件名，没有临时文件
    assert set(os.listdir(fwext)) == set(DEFAULT_CARD_NAMES)
    assert (fwext / "PCNNP744.BIN").read_bytes() == (
        assets_dir / "ipu/PCNNP744_V4.BIN"
    ).read_bytes()
    assert keep.read_bytes() == b"old: bird"
    assert os.lstat(keep).st_mtime_ns == OLD_TIME * 10**9
    assert os.stat(keep).st_nlink == 1


def test_place_selection_deletes_before_it_writes(synthetic, tmp_path, monkeypatch):
    """先删除后写入（裁定 R59）：第二个写入失败时，该删的已经删掉，第一个名字已是新内容。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    for name in OWNED_NAMES:
        _write(fwext / name, f"old: {name}".encode(), old_time=True)
    # 车辆 750 和飞机 754 选原厂；写入顺序是 PCNNP700、PCNNP740、PCNNP744、PCNNP74R、
    # 两个 QDATA、BIRD_C2、M1U480、其余 additive 文件、ZF_GRAIN
    selection = _selection(
        **{"700": "opt", "740": "opt", "744": "v4", "qdata_ani": "v2", "qdata_veh": "v2"}
    )
    real_replace = os.replace

    def fail_second_write(src, dst, *args, **kwargs):
        if Path(dst).name == "PCNNP740.BIN":
            raise OSError(28, "No space left on device")
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(card_assets.os, "replace", fail_second_write)

    with pytest.raises(OSError, match="No space left on device"):
        card_assets.place_selection(fwext, manifest, selection, assets_dir=assets_dir)

    # 选原厂的两个名字在第一次写入之前就已经删除；m1u 的默认版本投放 M1U480.BIN，
    # 旧卡名 M1U384.BIN 不再投放，同样先删除（原因是 superseded）
    for name in ("PCNNP750.BIN", "PCNNP754.BIN", "M1U384.BIN"):
        assert not (fwext / name).exists()
    # 第一个写入已完成：PCNNP700.BIN 是 opt 的新内容
    assert (fwext / "PCNNP700.BIN").read_bytes() == _asset("700", "opt", "PCNNP700.BIN")
    # 第二个写入失败：旧文件已经删掉，没有留下用户没有选的旧版本，也没有留下临时文件
    assert not (fwext / "PCNNP740.BIN").exists()
    # 还没轮到的名字保持原样
    handled = ("PCNNP700.BIN", "PCNNP740.BIN", "PCNNP750.BIN", "PCNNP754.BIN", "M1U384.BIN")
    untouched = [name for name in OWNED_NAMES if name not in handled]
    for name in untouched:
        assert (fwext / name).read_bytes() == f"old: {name}".encode()
    assert not [name for name in os.listdir(fwext) if name.endswith(".tmp")]


def test_place_selection_fsyncs_each_temporary_file_before_the_replace(
    synthetic, tmp_path, monkeypatch
):
    """每个临时文件写完先 flush 和 fsync，再 os.replace（做法与 release.atomic_write_bytes 相同）。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    events: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def spy_fsync(fd):
        events.append("fsync")
        return real_fsync(fd)

    def spy_replace(src, dst, *args, **kwargs):
        events.append(f"replace:{Path(src).name}")
        return real_replace(src, dst, *args, **kwargs)

    monkeypatch.setattr(card_assets.os, "fsync", spy_fsync)
    monkeypatch.setattr(card_assets.os, "replace", spy_replace)

    report = card_assets.place_selection(
        fwext, manifest, DEFAULT_SELECTION, assets_dir=assets_dir
    )

    assert len(report["written"]) == len(DEFAULT_CARD_NAMES)
    # 每个文件的事件顺序都是 fsync 在前、replace 在后：每写一个文件只 fsync 一次，
    # 那一次紧跟的就是这个文件的 os.replace。
    assert [event.split(":")[0] for event in events] == ["fsync", "replace"] * len(
        DEFAULT_CARD_NAMES
    )
    for event in events:
        if event.startswith("replace:"):
            name = event.split(":", 1)[1]
            assert name.startswith(card_assets.TMP_PREFIX) and name.endswith(".tmp")
            assert name.upper() not in OWNED_NAMES
    assert set(os.listdir(fwext)) == set(DEFAULT_CARD_NAMES)


def test_place_selection_removes_a_leftover_temporary_file_and_leaves_the_rest(
    synthetic, tmp_path
):
    """上一次生成被杀掉时留下的临时文件（TMP_PREFIX 开头的普通文件）在投放时删掉，
    不列进 unowned。以这个前缀开头的目录不是临时文件：不动，列进 unowned。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    fwext.mkdir(parents=True)
    leftover_a = fwext / f"{card_assets.TMP_PREFIX}PCNNP744.BIN.4242.abcd.tmp"
    leftover_b = fwext / f"{card_assets.TMP_PREFIX}ZF_GRAIN.BIN.4243.beef.tmp"
    _write(leftover_a, b"half of a bird model")
    _write(leftover_b, b"half of the grain table")
    keep_dir = fwext / f"{card_assets.TMP_PREFIX}not-a-file"
    keep_dir.mkdir()
    _write(fwext / "AFOPT0.CFG", b"user: config")

    report = card_assets.place_selection(
        fwext, manifest, DEFAULT_SELECTION, assets_dir=assets_dir
    )

    assert not leftover_a.exists() and not leftover_b.exists()
    assert keep_dir.is_dir()
    assert (fwext / "AFOPT0.CFG").read_bytes() == b"user: config"
    assert set(os.listdir(fwext)) == set(DEFAULT_CARD_NAMES) | {"AFOPT0.CFG", keep_dir.name}
    assert report["unowned"] == sorted(["AFOPT0.CFG", keep_dir.name])
    assert set(report) == {"written", "deleted", "unowned"}


def test_place_selection_leaves_a_leftover_alone_when_it_refuses_the_selection(
    synthetic, tmp_path
):
    """核对不过、拒绝投放时目录一个字节都不动，上次留下的临时文件也留着。"""
    manifest, assets_dir = synthetic
    fwext = tmp_path / "out" / "FWEXT"
    fwext.mkdir(parents=True)
    leftover = fwext / f"{card_assets.TMP_PREFIX}PCNNP744.BIN.4242.abcd.tmp"
    _write(leftover, b"half of a bird model")
    before = _snapshot(fwext)

    with pytest.raises(ValueError):
        card_assets.place_selection(
            fwext, manifest, {"700": "no-such-version"}, assets_dir=assets_dir
        )

    assert _snapshot(fwext) == before
    assert leftover.exists()


def test_card_models_document_lists_every_manifest_file_once(synthetic):
    """card_models_document() 把清单和目录拼成 card-models.json 的内容。

    清单里的 33 个文件各出现一次，大小、SHA-256 和来源与清单相同；replacement 类别的
    原厂版本没有文件，additive 类别没有原厂条目；18 个固定文件名、默认选择、每个类别
    的 kind 和 card_names 与目录一致，每个版本有自己的卡名；清单不改动；两次结果相同。
    """
    manifest, _assets_dir = synthetic
    before = copy.deepcopy(manifest)

    doc = card_assets.card_models_document(manifest)

    assert manifest == before
    assert doc["schema"] == card_assets.CARD_MODELS_SCHEMA
    assert doc["schema"] == "z8-modfusion-card-models/v2"
    assert doc["card_dir"] == "FWEXT"
    assert doc["owned_names"] == list(OWNED_NAMES)
    assert doc["default_selection"] == DEFAULT_SELECTION
    assert doc["zf_grain_default"] is True
    assert doc["zf_grain"]["card_name"] == "ZF_GRAIN.BIN"
    for path, (category, version, card_name) in TABLE.items():
        listed = (
            doc["zf_grain"]
            if category == "filmsim"
            else doc["categories"][category]["versions"][version]
        )
        entry = next(f for f in manifest["files"] if f["path"] == path)
        assert listed["card_name"] == card_name
        assert listed["path"] == path
        assert (listed["size"], listed["sha256"]) == (entry["size"], entry["sha256"])
        assert listed["source"] == entry["source"]
    assert list(doc["categories"]) == list(MODEL_CATEGORIES)
    for category in MODEL_CATEGORIES:
        info = doc["categories"][category]
        assert info["kind"] == KINDS[category]
        assert info["card_names"] == list(CATEGORY_CARD_NAMES[category])
        assert info["default"] == DEFAULT_SELECTION[category]
        versions = info["versions"]
        if KINDS[category] == "additive":  # additive 类别没有原厂条目
            assert "stock" not in versions
            continue
        assert versions["stock"]["sha256"] is None
        assert versions["stock"]["path"] is None
        assert versions["stock"]["card_name"] == info["card_names"][0]
    # m1u 一对多：三个版本各自投放的卡名
    m1u_versions = doc["categories"]["m1u"]["versions"]
    assert m1u_versions["m1u384"]["card_name"] == "M1U384.BIN"
    assert m1u_versions["m1u480_v3"]["card_name"] == "M1U480.BIN"
    assert m1u_versions["v4l_auto_576"]["card_name"] == "M1U480.BIN"
    # 确定性：两次结果逐字节相同
    assert card_assets.card_models_document(manifest) == doc
    blob = card_assets.render_card_models(manifest)
    assert blob == card_assets.render_card_models(manifest)
    assert blob.endswith(b"\n")
    assert json.loads(blob) == doc
