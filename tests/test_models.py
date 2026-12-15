"""统一主体模型层与 QData 自动模式模型测试。"""

from __future__ import annotations

import dataclasses
import hashlib
import itertools
from pathlib import Path

import pytest

from z8aio import models, pcnnp, qdata


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_qdata_categories_table_integrity():
    assert set(qdata.CATEGORIES) == {"qdata_ani", "qdata_veh"}
    assert qdata.DEFAULT_SELECTION == {"qdata_ani": "v2", "qdata_veh": "v2"}
    assert len(models.CATEGORIES) == 7
    assert set(models.CATEGORIES) == set(pcnnp.CATEGORIES) | set(qdata.CATEGORIES)
    assert len(models.DEFAULT_SELECTION) == 7
    assert models.DEFAULT_SELECTION["qdata_ani"] == "v2"
    assert models.DEFAULT_SELECTION["qdata_veh"] == "v2"
    expected = {
        "qdata_ani": (0x1CAF7E0, 1083248),
        "qdata_veh": (0x1BB0E30, 1042864),
    }
    non_stock = 0
    for key, (offset, body) in expected.items():
        cat = qdata.CATEGORIES[key]
        assert cat.offset == offset
        assert cat.body == body
        assert cat.default_variant == "v2"
        assert "stock" in cat.variants
        assert cat.variants["stock"].file is None
        assert len(cat.variants) == 4
        for vkey, var in cat.variants.items():
            assert var.variant == vkey
            if vkey != "stock":
                non_stock += 1
                assert var.file is not None
                assert len(var.file_sha256 or "") == 64
                path = qdata.MODELS_DIR / var.file
                assert path.is_file()
                assert len(path.read_bytes()) == body
                assert _sha(path.read_bytes()) == var.file_sha256
    assert non_stock == 6
    # 与 PCNNP 区间无交叠
    spans = sorted(
        [(c.offset, c.offset + c.body) for c in qdata.CATEGORIES.values()]
        + [(c.offset, c.offset + c.total) for c in pcnnp.CATEGORIES.values()]
    )
    for prev, cur in itertools.pairwise(spans):
        assert prev[1] <= cur[0]


def test_models_selection_key_and_enumerate_1920():
    assert (
        models.combination_key(None)
        == "700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2"
    )
    all_stock = {key: "stock" for key in models.CATEGORIES}
    assert "qdata_ani:stock" in models.combination_key(all_stock)
    selections = list(models.iter_all_selections())
    assert len(selections) == 1920
    keys = [models.combination_key(sel) for sel in selections]
    assert len(set(keys)) == 1920
    assert models.DEFAULT_SELECTION in selections
    with pytest.raises(ValueError):
        models.normalize_selection({"qdata_ani": "nope"})
    with pytest.raises(ValueError):
        models.normalize_selection({"unknown": "v2"})


def _make_qdata_case(tmp_path: Path):
    stock = bytearray(0x50000)
    body_ani = b"\x11" * 0x40
    body_veh = b"\x22" * 0x30
    # 前 16 字节模拟 XM6NeuPro 头
    header = b"\x09\x00\x00\x00XM6NeuPro\x00\x00\x00"
    stock[0x10000 : 0x10000 + 0x40] = header + body_ani[16:]
    stock[0x20000 : 0x20000 + 0x30] = header + body_veh[16:]
    new_ani = header + b"\xAA" * (0x40 - 16)
    new_veh = header + b"\xBB" * (0x30 - 16)
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    cats = {}
    for key, label, off, body_len, new in (
        ("qdata_ani", "自动模式动物", 0x10000, 0x40, new_ani),
        ("qdata_veh", "自动模式车辆", 0x20000, 0x30, new_veh),
    ):
        fname = f"MODEL_{key}.BIN"
        (models_dir / fname).write_bytes(new)
        cats[key] = qdata.ModelCategory(
            key=key,
            label=label,
            offset=off,
            body=body_len,
            stock_sha256=_sha(bytes(stock[off : off + body_len])),
            default_variant="v2",
            variants={
                "stock": qdata.ModelVariant("stock", "原厂", None, None),
                "v2": qdata.ModelVariant("v2", "V2", fname, _sha(new)),
            },
        )
    return bytes(stock), bytearray(stock), models_dir, cats, new_ani, new_veh


def test_derive_qdata_builds_writes_and_rejects_invalid_input(tmp_path, monkeypatch):
    stock, image, models_dir, cats, new_ani, new_veh = _make_qdata_case(tmp_path)
    monkeypatch.setattr(qdata, "CATEGORIES", cats)
    monkeypatch.setattr(qdata, "_DEFAULT_CATEGORIES", cats)
    hits = qdata.derive_qdata(stock, image, models_dir)
    assert len(hits) == 2
    by_tag = {w.tag: w for w in hits}
    assert set(by_tag) == {"qdata:qdata_ani", "qdata:qdata_veh"}
    assert by_tag["qdata:qdata_ani"].offset == 0x10000
    assert by_tag["qdata:qdata_ani"].old == stock[0x10000 : 0x10000 + 0x40]
    assert by_tag["qdata:qdata_ani"].new == new_ani
    assert by_tag["qdata:qdata_veh"].new == new_veh
    report = qdata.qdata_report(hits)
    assert report["applied"] is True
    assert {m["key"] for m in report["models"]} == {"qdata_ani", "qdata_veh"}

    # 缺失文件
    for p in models_dir.iterdir():
        p.unlink()
    with pytest.raises(RuntimeError, match="model file"):
        qdata.derive_qdata(stock, image, models_dir)

    # 长度错误
    p = models_dir / "MODEL_qdata_ani.BIN"
    p.write_bytes(new_ani[:-1])
    with pytest.raises(RuntimeError, match="expected"):
        qdata.derive_qdata(stock, image, models_dir)

    # 哈希错误
    bad = bytearray(new_ani)
    bad[-1] ^= 0xFF
    p.write_bytes(bytes(bad))
    with pytest.raises(RuntimeError, match="sha256"):
        qdata.derive_qdata(stock, image, models_dir)

    # 恢复文件后测试头不一致
    p.write_bytes(new_ani)
    p2 = models_dir / "MODEL_qdata_veh.BIN"
    p2.write_bytes(new_veh)
    bad_hdr = bytearray(new_veh)
    bad_hdr[4:8] = b"XXXX"
    p2.write_bytes(bytes(bad_hdr))
    cats_bad = dict(cats)
    cats_bad["qdata_veh"] = dataclasses.replace(
        cats["qdata_veh"],
        variants={
            **cats["qdata_veh"].variants,
            "v2": qdata.ModelVariant("v2", "V2", "MODEL_qdata_veh.BIN", _sha(bytes(bad_hdr))),
        },
    )
    monkeypatch.setattr(qdata, "CATEGORIES", cats_bad)
    monkeypatch.setattr(qdata, "_DEFAULT_CATEGORIES", cats_bad)
    with pytest.raises(RuntimeError, match="header"):
        qdata.derive_qdata(stock, image, models_dir)


def test_derive_qdata_rejects_stock_and_image_drift(tmp_path, monkeypatch):
    stock, image, models_dir, cats, _new_ani, _ = _make_qdata_case(tmp_path)
    monkeypatch.setattr(qdata, "CATEGORIES", cats)
    monkeypatch.setattr(qdata, "_DEFAULT_CATEGORIES", cats)

    changed = bytearray(stock)
    changed[0x10000 + 0x20] ^= 0xFF
    with pytest.raises(RuntimeError, match="stock model payload"):
        qdata.derive_qdata(bytes(changed), image, models_dir)

    drifted = bytearray(stock)
    drifted[0x10000 + 0x20] ^= 0xFF
    with pytest.raises(RuntimeError, match="drifted from stock"):
        qdata.derive_qdata(stock, drifted, models_dir)

    with pytest.raises(RuntimeError, match="exceeds image bounds"):
        qdata.derive_qdata(stock, image[:0x18000], models_dir)


def test_models_derive_models_with_real_stock_and_reports():
    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    writes = models.derive_models(stock, stock)
    assert len(writes) == 7
    owners = {w.owner for w in writes}
    assert owners == {"z8aio/pcnnp", "z8aio/qdata"}
    # 全部原厂时没有写入
    all_stock = {key: "stock" for key in models.CATEGORIES}
    assert models.derive_models(stock, stock, selection=all_stock) == []
    # 联合落地断言
    applied = {}
    for w in writes:
        applied.setdefault(w.owner, []).append(w)
    models.assert_models_applied(applied, {}, {}, writes)
    with pytest.raises(RuntimeError):
        models.assert_models_applied({}, {}, {}, writes)
