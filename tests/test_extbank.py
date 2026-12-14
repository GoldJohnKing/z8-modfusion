"""extbank 修复单元测试：carrier 剔除、保存桩作废与终检的形状和失败模式。"""

import struct
import dataclasses

import pytest

from z8aio import extbank, fixtures
from z8aio.harvest.spaf import SpafLayer, UnitPlacement, harvest_spaf

VA_BASE = extbank.VA_BASE


@pytest.fixture(scope="module")
def spaf_layer() -> SpafLayer:
    return harvest_spaf()


def test_drop_carrier_repoints_removes_exactly_four(spaf_layer):
    layer, dropped = extbank.drop_carrier_repoints(spaf_layer)
    assert sorted(w.tag for w in dropped) == sorted(extbank.CARRIER_PATCH_TAGS)
    assert len(layer.patches) == len(spaf_layer.patches) - 4
    by_tag = {w.tag: w for w in dropped}
    # 被剔除的 4 条补丁恰是两个 DS 条目表条目的 storage/defaults 字段
    assert by_tag["carrier_video_storage"].offset == (
        extbank.EXTBANK_ITEM_ENTRY_VA + 8 - VA_BASE
    )
    assert by_tag["carrier_video_aux"].offset == (
        extbank.EXTBANK_ITEM_ENTRY_VA + 16 - VA_BASE
    )
    assert by_tag["carrier_photo_storage"].offset == (
        extbank.PHOTO_ITEM_ENTRY_VA + 8 - VA_BASE
    )
    assert by_tag["carrier_photo_aux"].offset == (
        extbank.PHOTO_ITEM_ENTRY_VA + 16 - VA_BASE
    )
    # 前像即原厂字段值（剔除即回归原厂），且与 STOCK_ITEM_FIELDS 记载一致
    stock = fixtures.ensure_stock_main().read_bytes()
    for w in dropped:
        assert bytes(stock[w.offset : w.offset + len(w.old)]) == w.old
    for entry_va, fields in extbank.STOCK_ITEM_FIELDS.items():
        off = entry_va - VA_BASE
        assert bytes(stock[off + 8 : off + 16]) == fields[0]
        assert bytes(stock[off + 16 : off + 20]) == fields[1]


def test_drop_carrier_repoints_drift_fails(spaf_layer):
    """上游若改动这 4 条补丁的字节，剔除逻辑必须报错而不是静默放行。"""
    layer, _ = extbank.drop_carrier_repoints(spaf_layer)
    bad = dataclasses.replace(spaf_layer)
    bad.patches = [
        dataclasses.replace(w, new=b"\x00" * len(w.new))
        if w.tag == "carrier_video_storage"
        else w
        for w in spaf_layer.patches
    ]
    with pytest.raises(RuntimeError, match="bytes drifted"):
        extbank.drop_carrier_repoints(bad)
    missing = dataclasses.replace(spaf_layer)
    missing.patches = [
        w for w in spaf_layer.patches if w.tag != "carrier_video_storage"
    ]
    with pytest.raises(RuntimeError, match="carrier_video_storage"):
        extbank.drop_carrier_repoints(missing)


def test_neutralize_toggle_stub_replaces_acquire(spaf_layer):
    """保存桩 acquire 位是 bl 0x41014524，作废后是 mov x0, xzr；其余字节不动。"""
    layer, info = extbank.neutralize_toggle_stub(spaf_layer)
    off = extbank.TOGGLE_STUB_ARENA_OFF + extbank.ACQUIRE_BL_STUB_OFF
    orig = spaf_layer.units["arena"].data
    patched = layer.units["arena"].data
    assert struct.unpack_from("<I", patched, off)[0] == extbank.MOV_X0_XZR
    assert len(patched) == len(orig)
    assert patched[:off] == orig[:off]
    assert patched[off + 4 :] == orig[off + 4 :]
    assert info["old_word"] == hex(struct.unpack_from("<I", orig, off)[0])
    assert info["new_word"] == hex(extbank.MOV_X0_XZR)


def test_neutralize_toggle_stub_wrong_preimage_fails(spaf_layer):
    arena = spaf_layer.units["arena"]
    data = bytearray(arena.data)
    off = extbank.TOGGLE_STUB_ARENA_OFF + extbank.ACQUIRE_BL_STUB_OFF
    struct.pack_into("<I", data, off, 0xD503201F)  # nop，不是 bl
    bad = dataclasses.replace(
        spaf_layer,
        units={
            **spaf_layer.units,
            "arena": UnitPlacement(arena.name, arena.file_offset, arena.va, bytes(data)),
        },
    )
    with pytest.raises(RuntimeError, match="does not bl"):
        extbank.neutralize_toggle_stub(bad)


def test_assert_extbank_integrity_roundtrip(spaf_layer):
    """终检对「原厂字段 + 已作废桩」通过，对任一破坏报错。"""
    stock = bytearray(fixtures.ensure_stock_main().read_bytes())
    layer, _ = extbank.neutralize_toggle_stub(spaf_layer)
    arena = layer.units["arena"]
    image = bytearray(stock)
    # 模拟单元落位：把已作废的桩位写进镜像（其余区域本就在条目表上与原厂一致）
    off = extbank.TOGGLE_STUB_ARENA_OFF + extbank.ACQUIRE_BL_STUB_OFF
    struct.pack_into("<I", image, arena.file_offset + off, extbank.MOV_X0_XZR)
    extbank.assert_extbank_integrity(bytes(image), bytes(stock), layer)

    # 字段被改回 spaf 重定向 → 报错
    img_bad = bytearray(image)
    ext_off = extbank.EXTBANK_ITEM_ENTRY_VA - VA_BASE
    img_bad[ext_off + 8 : ext_off + 16] = bytes.fromhex("7006a6020a000000")
    with pytest.raises(RuntimeError, match="diverges from stock"):
        extbank.assert_extbank_integrity(bytes(img_bad), bytes(stock), layer)

    # 桩位未被作废 → 报错
    img_stub = bytearray(image)
    struct.pack_into("<I", img_stub, arena.file_offset + off, 0x9438C040)
    with pytest.raises(RuntimeError, match="mov x0, xzr"):
        extbank.assert_extbank_integrity(bytes(img_stub), bytes(stock), layer)
