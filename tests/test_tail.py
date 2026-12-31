"""尾部追加区布局（z8aio/tail）单元测试：四页布局、分支距离、可执行映射记录。"""

import struct

import pytest

from z8aio import tail


def test_assert_layout_accepts_the_plan_layout():
    tail.assert_layout()


def test_assert_layout_rejects_overlap_and_out_of_page(monkeypatch):
    units = dict(tail.UNITS); units["chain-shim"] = (0x44F65000 + 100, 32)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(AssertionError, match="chain-shim"):
        tail.assert_layout()
    units = dict(tail.UNITS); units["nraw-shim"] = (0x40A36000, 40)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(AssertionError, match="nraw-shim"):
        tail.assert_layout()


def test_assert_layout_rejects_a_unit_below_stock_main_end(monkeypatch):
    """原厂 MAIN 末尾晚于 spaf core 起点：报 spaf-core，不报单元之间的重叠。"""
    monkeypatch.setattr(tail, "STOCK_MAIN_END", 0x44F65800)
    with pytest.raises(AssertionError, match="spaf-core"):
        tail.assert_layout()


def test_assert_layout_rejects_an_image_length_that_moves_the_banner(monkeypatch):
    """镜像比尾部末尾长一页：横幅不再占镜像的末尾 13 字节，报 banner。"""
    monkeypatch.setattr(tail, "IMAGE_LEN", 81_825_792 + 4096)
    with pytest.raises(AssertionError, match="banner"):
        tail.assert_layout()


def test_spaf_window_is_the_four_tail_pages():
    """换窗窗口是尾部四页：plan_relocation 要求窗长不小于 0x33C0，三页（0x3000）不够。"""
    assert tail.spaf_window() == (0x44F65000, 0x44F69000)


def test_assert_branch_range():
    tail.assert_branch_range(0x44F65800, 0x4032E130)
    with pytest.raises(ValueError):
        tail.assert_branch_range(0x44F65800, 0x44F65800 + 0x8000000)


def test_exec_map_records():
    # 记录是 32 字节的 <IIQQQ>：前像是原厂空槽，后像为尾部四页 [0x44F65000, 0x44F69000) 建立 RX 映射。
    assert tail.EXEC_MAP_PREIMAGE == struct.pack("<IIQQQ", 1, 15, 0xA02AB5000, 0xA02AB5000, 0)
    assert tail.EXEC_MAP_POSTIMAGE == struct.pack("<IIQQQ", 2, 15, 0x44F65000, 0x44F69000, 0x44F65000)
    assert tail.padding(0x44F6495D - 0x40160000) == bytes(0x44F65000 - 0x44F6495D)
