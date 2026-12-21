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


def test_assert_branch_range():
    tail.assert_branch_range(0x44F71800, 0x4032E130)
    with pytest.raises(ValueError):
        tail.assert_branch_range(0x44F71800, 0x44F71800 + 0x8000000)


def test_exec_map_records():
    # 记录是 32 字节的 <IIQQQ>（card-wav builder.py:118 写入的格式），不是 40 字节的 <5Q>。
    assert tail.EXEC_MAP_PREIMAGE == struct.pack("<IIQQQ", 2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000)
    assert tail.EXEC_MAP_POSTIMAGE[16:24] == struct.pack("<Q", 0x44F75000)
    assert tail.padding(0x44F70708 - 0x40160000) == bytes(0x44F71000 - 0x44F70708)
