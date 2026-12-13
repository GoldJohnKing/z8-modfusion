"""PCNNP 模型层测试：表完整性、写前校验（合成 fixture）、Write 生成与报告。

合成 fixture 不依赖真实固件与子模块内容（monkeypatch MODELS 为两条小表）；
真实输入的 slow 集成测试走 compose 全流程金样。
"""

import dataclasses
import hashlib
import struct
import zlib
from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace

import pytest

from z8aio import pcnnp
from z8aio.pcnnp import ModelSpec


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _write_record(img: bytearray, offset: int, header: int, body: bytes, pad: int) -> None:
    """写入一条合成 PCNNP 记录：头（魔数 + 三个 LE64 长度字段）+ body + 零填充尾。"""
    total = header + len(body) + pad
    img[offset : offset + 8] = b"PCNNP\x00\x00\x00"
    struct.pack_into("<Q", img, offset + 0x18, header)
    struct.pack_into("<Q", img, offset + 0x20, len(body))
    struct.pack_into("<Q", img, offset + 0x28, total)
    img[offset + header : offset + header + len(body)] = body


def _wrap_z8m1(body: bytes) -> bytes:
    """构造合法 64 字节 Z8M1 包装头（魔数、长度与双 CRC-32）+ body。"""
    hdr = bytearray(0x40)
    hdr[:4] = b"Z8M1"
    struct.pack_into("<I", hdr, 0x10, len(body))
    struct.pack_into("<I", hdr, 0x14, zlib.crc32(body) & 0xFFFFFFFF)
    struct.pack_into("<I", hdr, 0x3C, zlib.crc32(hdr[:0x3C]) & 0xFFFFFFFF)
    return bytes(hdr) + body


def _make_case(tmp_path: Path):
    """两条合成模型：仿 700（0xF0 头 + 4 字节零尾）、仿 740（0xB0 头 + 12 字节零尾）。

    返回 (stock, image, models_dir, specs, new_bodies)。image 初始等于 stock。
    """
    stock = bytearray(0x30000)
    _write_record(stock, 0x10000, 0xF0, b"\x00" * 0x40, 4)
    _write_record(stock, 0x20000, 0xB0, b"\x00" * 0x30, 12)
    new = {"700": b"\xAA\xBB\xCC" + b"\x00" * (0x40 - 3), "740": b"\x11" * 0x30}
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    specs = {}
    for key, label, off, header, body, pad in (
        ("700", "人 People", 0x10000, 0xF0, 0x40, 4),
        ("740", "动物 Animal", 0x20000, 0xB0, 0x30, 12),
    ):
        raw = _wrap_z8m1(new[key])
        (models_dir / f"MODEL{key}.BIN").write_bytes(raw)
        specs[key] = ModelSpec(
            key=key,
            label=label,
            file=f"MODEL{key}.BIN",
            offset=off,
            header=header,
            body=body,
            total=header + body + pad,
            header_sha256=_sha(bytes(stock[off : off + header])),
            file_sha256=_sha(raw),
            body_sha256=_sha(new[key]),
        )
    return bytes(stock), bytearray(stock), models_dir, specs, new


@pytest.fixture
def case(tmp_path, monkeypatch):
    stock, image, models_dir, specs, new = _make_case(tmp_path)
    monkeypatch.setattr(pcnnp, "MODELS", specs)
    return SimpleNamespace(
        stock=stock, image=image, models_dir=models_dir, models=specs, new=new
    )


# ---- 表完整性（真实 MODELS，无输入依赖） ----


def test_models_table_integrity():
    from z8aio.compose import MAIN_STOCK_LEN

    assert set(pcnnp.MODELS) == {"700", "740", "744", "750", "754"}
    hexchars = set("0123456789abcdef")
    for spec in pcnnp.MODELS.values():
        for h in (spec.header_sha256, spec.file_sha256, spec.body_sha256):
            assert len(h) == 64 and set(h) <= hexchars
        assert 0 <= spec.total - spec.header - spec.body < 16
        assert spec.offset + spec.total <= MAIN_STOCK_LEN
    spans = sorted(pcnnp.MODELS.values(), key=lambda s: s.offset)
    for prev, cur in pairwise(spans):
        assert prev.offset + prev.total <= cur.offset


# ---- 写前校验（合成 fixture，逐分支断言报错） ----


def test_derive_pcnnp_rejects_missing_file(case):
    for p in case.models_dir.iterdir():
        p.unlink()
    with pytest.raises(RuntimeError, match="model file"):
        pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)


def test_derive_pcnnp_rejects_wrong_length(case):
    p = case.models_dir / "MODEL700.BIN"
    p.write_bytes(p.read_bytes()[:-1])
    with pytest.raises(RuntimeError, match="bytes, expected"):
        pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)


def test_derive_pcnnp_rejects_wrong_file_sha(case):
    p = case.models_dir / "MODEL700.BIN"
    raw = bytearray(p.read_bytes())
    raw[-1] ^= 0xFF
    p.write_bytes(bytes(raw))
    with pytest.raises(RuntimeError, match="sha256"):
        pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)


def test_derive_pcnnp_rejects_wrong_magic(case):
    stock = bytearray(case.stock)
    stock[0x10000] = 0x58  # 魔数第一字节
    with pytest.raises(RuntimeError, match="PCNNP"):
        pcnnp.derive_pcnnp(bytes(stock), case.image, case.models_dir)


def test_derive_pcnnp_rejects_wrong_length_fields(case):
    stock = bytearray(case.stock)
    struct.pack_into("<I", stock, 0x10000 + 0x18, 0xF1)
    with pytest.raises(RuntimeError, match="length"):
        pcnnp.derive_pcnnp(bytes(stock), case.image, case.models_dir)


def test_derive_pcnnp_rejects_wrong_header_sha(case):
    stock = bytearray(case.stock)
    stock[0x10000 + 0x30] ^= 0xFF  # 头内非魔数非长度字段
    with pytest.raises(RuntimeError, match="differs from stock"):
        pcnnp.derive_pcnnp(bytes(stock), case.image, case.models_dir)


def test_derive_pcnnp_rejects_image_header_drift(case):
    image = bytearray(case.image)
    image[0x10000 + 0x40] ^= 0xFF  # 头内字节漂移（0x40 < 0xF0）
    with pytest.raises(RuntimeError, match="drifted from stock"):
        pcnnp.derive_pcnnp(case.stock, image, case.models_dir)


# ---- 成功路径与报告 ----


def test_derive_pcnnp_builds_writes(case):
    writes = pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)
    assert len(writes) == 2
    by_tag = {w.tag: w for w in writes}
    assert set(by_tag) == {"pcnnp:700", "pcnnp:740"}
    for key, off, header, body in (
        ("700", 0x10000, 0xF0, 0x40),
        ("740", 0x20000, 0xB0, 0x30),
    ):
        w = by_tag[f"pcnnp:{key}"]
        assert w.owner == "z8aio/pcnnp"
        assert w.offset == off + header
        assert len(w.old) == len(w.new) == body
        assert w.old == case.stock[off + header : off + header + body]
        assert w.new == case.new[key]


def test_pcnnp_report_shape(case):
    writes = pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)
    report = pcnnp.pcnnp_report(writes)
    assert report["source"] == pcnnp.SOURCE
    assert report["pinned_commit"] == pcnnp.SUBMODULE_PIN
    assert report["applied"] is True
    models = {m["key"]: m for m in report["models"]}
    assert set(models) == {"700", "740"}
    m = models["700"]
    assert m["label"] == "人 People"
    assert m["file"] == "MODEL700.BIN"
    assert m["record_offset"] == hex(0x10000)
    assert m["body_offset"] == hex(0x10000 + 0xF0)
    assert m["body_bytes"] == 0x40
    assert m["body_sha256"] == _sha(case.new["700"])
    assert m["diff_bytes"] == 3
    assert models["740"]["diff_bytes"] == 0x30


def test_derive_pcnnp_preimage_is_stock_body(case):
    """前像取 stock body，不取当前镜像：镜像 body 被别的层改过时前像仍为 stock。"""
    image = bytearray(case.image)
    image[0x10000 + 0xF0] ^= 0xFF  # body 首字节被其它层改过（记录头不动）
    writes = pcnnp.derive_pcnnp(case.stock, image, case.models_dir)
    by_tag = {w.tag: w for w in writes}
    w = by_tag["pcnnp:700"]
    assert w.old == case.stock[0x10000 + 0xF0 : 0x10000 + 0xF0 + 0x40]
    assert w.old[0] != image[0x10000 + 0xF0]


# ---- 子模块钉版与对账漂移 ----






def test_decide_flags_body_drift(case):
    from z8aio.compose import _Reconciler
    from z8aio.rules import UncoveredConflict

    writes = pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)
    w = writes[0]
    drifted = bytearray(case.image)
    drifted[w.offset] ^= 0xFF  # body 首字节被别的层改过
    reconciler = _Reconciler(entries=[], fen_ws=[])
    with pytest.raises(UncoveredConflict):
        reconciler.decide(drifted, w, "z8aio/pcnnp")


# ---- Task 2：compose 集成（slow，真实金样输入） ----


@pytest.fixture(scope="module")
def composed(tmp_path_factory):
    from z8aio.compose import compose

    out = tmp_path_factory.mktemp("aio-pcnnp")
    r = compose(out_dir=out)
    return {"result": r, "main": r.main.read_bytes()}


@pytest.mark.slow
def test_compose_pcnnp_applied(composed):
    """五条模型 Write 落地：记录头不变、body 等于模型文件 body。"""
    from z8aio import fixtures

    main = composed["main"]
    r = composed["result"]
    stock = fixtures.ensure_stock_main().read_bytes()
    writes = r.applied.get("z8aio/pcnnp", [])
    assert len(writes) == 5
    assert {w.tag for w in writes} == {
        "pcnnp:700", "pcnnp:740", "pcnnp:744", "pcnnp:750", "pcnnp:754"
    }
    for spec in pcnnp.MODELS.values():
        assert main[spec.offset : spec.offset + spec.header] == stock[
            spec.offset : spec.offset + spec.header
        ]
        body = main[spec.offset + spec.header : spec.offset + spec.header + spec.body]
        assert hashlib.sha256(body).hexdigest() == spec.body_sha256


@pytest.mark.slow
def test_compose_pcnnp_report(composed):
    """report.json 的 pcnnp 段：钉版、五模型 diff_bytes 金样（默认 744=V4，合计 4494063）。"""
    import json

    report = json.loads(composed["result"].report.read_text())["pcnnp"]
    assert report["pinned_commit"] == pcnnp.SUBMODULE_PIN
    assert report["applied"] is True
    diff = {m["key"]: m["diff_bytes"] for m in report["models"]}
    assert diff == {"700": 790811, "740": 768759, "744": 1140663, "750": 757023, "754": 1036807}
    assert sum(diff.values()) == 4494063


@pytest.mark.slow
def test_compose_pcnnp_identity(composed):
    """版本身份：运行时/尾身份/横幅与公共版本指令族均为 05.01.p1 终写值。"""
    from z8aio.identity import pub_ver_words

    main = composed["main"]
    assert main[-13:] == b"Ver.05.01.p1\x00"
    assert main[0x14EAA90 : 0x14EAA99] == b"05.01.p1\x00"
    assert main[0x4E04954 : 0x4E0495D] == b"05.01.p1\x00"
    assert main[0xEB29FC : 0xEB29FC + 12] == pub_ver_words("05.01")


# ---- 评审 Minor 修复：构造期护栏 ----


def test_derive_pcnnp_rejects_body_sha_mismatch(case, monkeypatch):
    """表内 body_sha256 与文件不符（file_sha 一致）即表内部失配，构建失败。"""
    specs = dict(case.models)
    specs["700"] = dataclasses.replace(case.models["700"], body_sha256="0" * 64)
    monkeypatch.setattr(pcnnp, "MODELS", specs)
    with pytest.raises(RuntimeError, match="body sha256"):
        pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)


def test_derive_pcnnp_rejects_overlapping_models(tmp_path, monkeypatch):
    """两条模型的 body 区间相交：WriteSet 构造期强制互斥（规格 3.2）。"""
    stock = bytearray(0x30000)
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    specs = {}
    # A 记录 0x10000（头 0x30、body 0x40），B 记录 0x10030（头 0x30、body 0x40）：
    # B 的头落在 A 的 body 区内（无头校验冲突），B 的 body 起点 0x10060 < A 的 body 终点 0x10070。
    for key, off in (("700", 0x10000), ("740", 0x10030)):
        body = bytes(0x40)
        _write_record(stock, off, 0x30, body, 4)
        raw = _wrap_z8m1(b"\x5A" * 0x40)
        (models_dir / f"MODEL{key}.BIN").write_bytes(raw)
        specs[key] = ModelSpec(
            key=key, label=key, file=f"MODEL{key}.BIN",
            offset=off, header=0x30, body=0x40, total=0x30 + 0x40 + 4,
            header_sha256=_sha(bytes(stock[off : off + 0x30])),
            file_sha256=_sha(raw), body_sha256=_sha(b"\x5A" * 0x40),
        )
    monkeypatch.setattr(pcnnp, "MODELS", specs)
    image = bytearray(stock)  # 记录写入之后再拷贝（保持头一致）
    with pytest.raises(ValueError, match="overlapping writes"):
        pcnnp.derive_pcnnp(bytes(stock), image, models_dir)


def test_derive_pcnnp_rejects_bounds(case):
    """stock 或 image 过短（记录区间越界）即构建失败。

    image 侧若无此检查，越界记录的空头像会退化成追加型写入（old 为空），
    被 WriteSet 当作合法 append 放行——这正是边界检查存在的理由。
    """
    with pytest.raises(RuntimeError, match="exceeds image bounds"):
        pcnnp.derive_pcnnp(case.stock[:0x15000], case.image, case.models_dir)
    with pytest.raises(RuntimeError, match="exceeds image bounds"):
        pcnnp.derive_pcnnp(case.stock, case.image[:0x15000], case.models_dir)


def test_assert_all_applied(case):
    """5d 落地不变式：全部 applied/idempotent，不得 skip 或缺数。"""
    ws = pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)
    pcnnp.assert_all_applied({"z8aio/pcnnp": ws}, {}, {}, ws)
    pcnnp.assert_all_applied({}, {"z8aio/pcnnp": ws}, {}, ws)
    with pytest.raises(RuntimeError, match="all 2 model writes"):
        pcnnp.assert_all_applied({"z8aio/pcnnp": ws[:1]}, {}, {}, ws)
    with pytest.raises(RuntimeError, match="model writes"):
        pcnnp.assert_all_applied({"z8aio/pcnnp": ws}, {}, {"z8aio/pcnnp": ws[:1]}, ws)


def test_submodule_pin_check(monkeypatch):
    monkeypatch.setattr(pcnnp, "_submodule_ready", lambda: False)
    with pytest.raises(RuntimeError, match="submodule update --init"):
        pcnnp.assert_submodule_pin()
    monkeypatch.setattr(pcnnp, "_submodule_ready", lambda: True)
    monkeypatch.setattr(pcnnp, "_submodule_head", lambda: "deadbeef")
    with pytest.raises(RuntimeError, match="pinned"):
        pcnnp.assert_submodule_pin()
    monkeypatch.setattr(pcnnp, "_submodule_head", lambda: pcnnp.SUBMODULE_PIN)
    assert pcnnp.assert_submodule_pin() is None


def test_derive_pcnnp_rejects_bad_z8m1_magic(case, monkeypatch):
    """Z8M1 魔数不符时即使文件哈希与表一致也必须拒绝。"""
    body = case.new["700"]
    hdr = bytearray(0x40)
    hdr[:4] = b"BAD!"
    struct.pack_into("<I", hdr, 0x10, len(body))
    struct.pack_into("<I", hdr, 0x14, zlib.crc32(body) & 0xFFFFFFFF)
    struct.pack_into("<I", hdr, 0x3C, zlib.crc32(hdr[:0x3C]) & 0xFFFFFFFF)
    raw = bytes(hdr) + body
    (case.models_dir / "MODEL700.BIN").write_bytes(raw)
    specs = dict(case.models)
    specs["700"] = dataclasses.replace(case.models["700"], file_sha256=_sha(raw))
    monkeypatch.setattr(pcnnp, "MODELS", specs)
    with pytest.raises(RuntimeError, match="Z8M1"):
        pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)


def test_derive_pcnnp_rejects_bad_z8m1_length_and_crc(case, monkeypatch):
    """Z8M1 头长度字段、body CRC-32 或 header CRC-32 任一不符均必须拒绝。"""
    body = case.new["700"]
    base_raw = _wrap_z8m1(body)

    # 1) +0x10 body 长度不符（header CRC-32 重算为合法，仅长度字段出错）
    bad_len = bytearray(base_raw)
    struct.pack_into("<I", bad_len, 0x10, len(body) + 1)
    struct.pack_into("<I", bad_len, 0x3C, zlib.crc32(bad_len[:0x3C]) & 0xFFFFFFFF)

    # 2) +0x14 body CRC-32 不符（header CRC-32 重算为合法，仅 body CRC 出错）
    bad_body_crc = bytearray(base_raw)
    struct.pack_into("<I", bad_body_crc, 0x14, (zlib.crc32(body) ^ 1) & 0xFFFFFFFF)
    struct.pack_into("<I", bad_body_crc, 0x3C, zlib.crc32(bad_body_crc[:0x3C]) & 0xFFFFFFFF)

    # 3) +0x3C header CRC-32 不符（魔数、长度、body CRC 均合法，仅 header CRC 出错）
    bad_hdr_crc = bytearray(base_raw)
    orig_hdr_crc = struct.unpack_from("<I", bad_hdr_crc, 0x3C)[0]
    struct.pack_into("<I", bad_hdr_crc, 0x3C, (orig_hdr_crc ^ 1) & 0xFFFFFFFF)

    for variant, pattern in (
        (bytes(bad_len), "Z8M1 body length"),
        (bytes(bad_body_crc), "Z8M1 body crc32"),
        (bytes(bad_hdr_crc), "Z8M1 header crc32"),
    ):
        (case.models_dir / "MODEL700.BIN").write_bytes(variant)
        specs = dict(case.models)
        specs["700"] = dataclasses.replace(case.models["700"], file_sha256=_sha(variant))
        monkeypatch.setattr(pcnnp, "MODELS", specs)
        with pytest.raises(RuntimeError, match=pattern):
            pcnnp.derive_pcnnp(case.stock, case.image, case.models_dir)


def test_derive_pcnnp_rejects_nonzero_high32_record_length(case, monkeypatch):
    """PCNNP 记录头三个 LE64 长度字段任一高 32 位非零时必须按长度不符拒绝。"""
    for hi_off in (0x1C, 0x24, 0x2C):
        stock = bytearray(case.stock)
        struct.pack_into("<I", stock, 0x10000 + hi_off, 1)
        image = bytearray(stock)
        specs = dict(case.models)
        specs["700"] = dataclasses.replace(
            case.models["700"], header_sha256=_sha(bytes(stock[0x10000 : 0x10000 + 0xF0]))
        )
        monkeypatch.setattr(pcnnp, "MODELS", specs)
        with pytest.raises(RuntimeError, match="length"):
            pcnnp.derive_pcnnp(bytes(stock), image, case.models_dir)


def test_derive_pcnnp_rejects_image_missing_tail_padding(case):
    """image 截断在 body 末位或缺少记录尾零填充字节时必须按越界拒绝。"""
    spec = case.models["740"]  # offset=0x20000, header=0xB0, body=0x30, pad=12
    assert spec.total > spec.header + spec.body
    for cutoff in (spec.offset + spec.header + spec.body, spec.offset + spec.total - 1):
        with pytest.raises(RuntimeError, match="exceeds image bounds"):
            pcnnp.derive_pcnnp(case.stock, case.image[:cutoff], case.models_dir)


# ---- 多版本注册表与组合选择（Task 1） ----


def test_categories_table_integrity():
    from z8aio.compose import MAIN_STOCK_LEN

    assert set(pcnnp.CATEGORIES) == {"700", "740", "744", "750", "754"}
    assert pcnnp.DEFAULT_SELECTION == {
        "700": "opt",
        "740": "opt",
        "744": "v4",
        "750": "cal",
        "754": "opt",
    }
    hexchars = set("0123456789abcdef")
    non_stock_count = 0
    for key, cat in pcnnp.CATEGORIES.items():
        assert cat.key == key
        assert len(cat.header_sha256) == 64 and set(cat.header_sha256) <= hexchars
        assert 0 <= cat.total - cat.header - cat.body < 16
        assert cat.offset + cat.total <= MAIN_STOCK_LEN
        assert "stock" in cat.variants
        assert cat.default_variant == pcnnp.DEFAULT_SELECTION[key]
        assert cat.default_variant in cat.variants
        stock_var = cat.variants["stock"]
        assert stock_var.variant == "stock"
        assert stock_var.file is None
        assert stock_var.file_sha256 is None
        assert stock_var.body_sha256 is None
        for vkey, var in cat.variants.items():
            assert var.variant == vkey
            if vkey != "stock":
                non_stock_count += 1
                assert var.file is not None
                assert var.file_sha256 is not None
                assert var.body_sha256 is not None
                for h in (var.file_sha256, var.body_sha256):
                    assert len(h) == 64 and set(h) <= hexchars
    assert non_stock_count == 9
    spans = sorted(pcnnp.CATEGORIES.values(), key=lambda c: c.offset)
    for prev, cur in pairwise(spans):
        assert prev.offset + prev.total <= cur.offset


def test_iter_all_selections_has_120_unique_entries():
    selections = list(pcnnp.iter_all_selections())
    assert len(selections) == 120
    keys = [pcnnp.combination_key(sel) for sel in selections]
    assert len(set(keys)) == 120
    assert pcnnp.DEFAULT_SELECTION in selections
    all_stock = {k: "stock" for k in pcnnp.CATEGORIES}
    assert all_stock in selections


def test_combination_key_default_and_custom():
    assert pcnnp.combination_key(None) == "700:opt|740:opt|744:v4|750:cal|754:opt"
    assert (
        pcnnp.combination_key({"744": "v3_cal", "750": "stock"})
        == "700:opt|740:opt|744:v3_cal|750:stock|754:opt"
    )


def test_normalize_selection_rejects_unknown_variant_or_category():
    with pytest.raises(ValueError):
        pcnnp.normalize_selection({"744": "bad"})
    with pytest.raises(ValueError):
        pcnnp.normalize_selection({"999": "opt"})
    assert pcnnp.normalize_selection(None) == pcnnp.DEFAULT_SELECTION
    assert pcnnp.normalize_selection({"744": "v2"}) == {
        "700": "opt",
        "740": "opt",
        "744": "v2",
        "750": "cal",
        "754": "opt",
    }


def test_derive_pcnnp_all_stock_and_single_variant(tmp_path, monkeypatch):
    stock = bytearray(0x40000)
    _write_record(stock, 0x10000, 0xF0, b"\x00" * 0x40, 4)
    _write_record(stock, 0x20000, 0xB0, b"\x00" * 0x30, 12)
    _write_record(stock, 0x30000, 0xB0, b"\x00" * 0x50, 2)
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    body_744_v4 = b"\x5A" * 0x50
    raw_744_v4 = _wrap_z8m1(body_744_v4)
    (models_dir / "PCNNP744_V4.BIN").write_bytes(raw_744_v4)

    cats = {
        "700": pcnnp.ModelCategory(
            key="700",
            label="人物",
            offset=0x10000,
            header=0xF0,
            body=0x40,
            total=0xF0 + 0x40 + 4,
            header_sha256=_sha(bytes(stock[0x10000 : 0x10000 + 0xF0])),
            default_variant="stock",
            variants={"stock": pcnnp.ModelVariant("stock", "原厂", None, None, None)},
        ),
        "740": pcnnp.ModelCategory(
            key="740",
            label="动物",
            offset=0x20000,
            header=0xB0,
            body=0x30,
            total=0xB0 + 0x30 + 12,
            header_sha256=_sha(bytes(stock[0x20000 : 0x20000 + 0xB0])),
            default_variant="stock",
            variants={"stock": pcnnp.ModelVariant("stock", "原厂", None, None, None)},
        ),
        "744": pcnnp.ModelCategory(
            key="744",
            label="鸟类",
            offset=0x30000,
            header=0xB0,
            body=0x50,
            total=0xB0 + 0x50 + 2,
            header_sha256=_sha(bytes(stock[0x30000 : 0x30000 + 0xB0])),
            default_variant="v4",
            variants={
                "stock": pcnnp.ModelVariant("stock", "原厂", None, None, None),
                "v4": pcnnp.ModelVariant(
                    "v4",
                    "V4（推荐）",
                    "PCNNP744_V4.BIN",
                    _sha(raw_744_v4),
                    _sha(body_744_v4),
                ),
            },
        ),
    }
    monkeypatch.setattr(pcnnp, "CATEGORIES", cats)
    image = bytearray(stock)

    # All stock -> empty list
    all_stock = {"700": "stock", "740": "stock", "744": "stock"}
    assert pcnnp.derive_pcnnp(bytes(stock), image, models_dir, selection=all_stock) == []

    # Single variant 744=v4 -> 1 equal-length Write
    only_744 = {"700": "stock", "740": "stock", "744": "v4"}
    writes = pcnnp.derive_pcnnp(bytes(stock), image, models_dir, selection=only_744)
    assert len(writes) == 1
    w = writes[0]
    assert w.tag == "pcnnp:744"
    assert w.owner == "z8aio/pcnnp"
    assert w.offset == 0x30000 + 0xB0
    assert len(w.old) == len(w.new) == 0x50
    assert w.old == bytes(stock[0x30000 + 0xB0 : 0x30000 + 0xB0 + 0x50])
    assert w.new == body_744_v4