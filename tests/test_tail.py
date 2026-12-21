"""尾部追加区布局（z8aio/tail）单元测试：设计 4.4 的四页布局、分支距离、可执行映射记录。"""

import struct

import pytest

from z8aio import tail


def test_assert_layout_accepts_the_plan_layout():
    tail.assert_layout()


def test_assert_layout_rejects_overlap_and_out_of_page(monkeypatch):
    units = dict(tail.UNITS); units["chain-shim"] = (0x44F71000 + 100, 32)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(AssertionError, match="chain-shim"):
        tail.assert_layout()
    units = dict(tail.UNITS); units["nraw-shim"] = (0x40A36000, 40)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(AssertionError, match="nraw-shim"):
        tail.assert_layout()


def test_assert_layout_rejects_a_unit_below_the_card_wav_end(monkeypatch):
    """card-wav 追加区的末尾晚于 spaf core 的起点：报 spaf-core，不报单元之间的重叠。"""
    monkeypatch.setattr(tail, "CARDWAV_APPEND_END", 0x44F71800)
    with pytest.raises(AssertionError, match="spaf-core"):
        tail.assert_layout()


def test_assert_layout_rejects_an_image_length_that_moves_the_banner(monkeypatch):
    """镜像比尾部末尾长一页：横幅不再占镜像的末尾 13 字节，报 banner。"""
    monkeypatch.setattr(tail, "IMAGE_LEN", 81_874_944 + 4096)
    with pytest.raises(AssertionError, match="banner"):
        tail.assert_layout()


def test_spaf_window_is_the_four_tail_pages():
    """换窗窗口是尾部四页：plan_relocation 要求窗长不小于 0x33C0，三页（0x3000）不够。"""
    assert tail.spaf_window() == (0x44F71000, 0x44F75000)


def test_assert_branch_range():
    tail.assert_branch_range(0x44F71800, 0x4032E130)
    with pytest.raises(ValueError):
        tail.assert_branch_range(0x44F71800, 0x44F71800 + 0x8000000)


def test_exec_map_records():
    # 记录是 32 字节的 <IIQQQ>（card-wav builder.py:118 写入的格式），不是 40 字节的 <5Q>。
    assert tail.EXEC_MAP_PREIMAGE == struct.pack("<IIQQQ", 2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000)
    assert tail.EXEC_MAP_POSTIMAGE[16:24] == struct.pack("<Q", 0x44F75000)
    assert tail.padding(0x44F70708 - 0x40160000) == bytes(0x44F71000 - 0x44F70708)
