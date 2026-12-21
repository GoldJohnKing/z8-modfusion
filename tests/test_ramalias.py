"""RAM 别名普查（设计文档 P2 第 3 项，M5）。"""

import struct

import pytest

from z8aio import tail
from z8aio.audit.ramalias import (
    INIT_DATA_END,
    INIT_DATA_OFF,
    INIT_DATA_VA,
    assert_no_alias_placement,
    file_off,
    ram_alias_census,
    ram_va,
)
from z8aio.writeset import Write, WriteSet


def test_alias_mapping_roundtrip():
    assert (INIT_DATA_OFF, INIT_DATA_END, INIT_DATA_VA) == (0x4B13000, 0x4DC0000, 0xA02808000)
    assert ram_va(INIT_DATA_OFF) == INIT_DATA_VA
    assert file_off(INIT_DATA_VA) == INIT_DATA_OFF
    assert ram_va(INIT_DATA_END - 1) == INIT_DATA_VA + INIT_DATA_END - INIT_DATA_OFF - 1
    assert file_off(ram_va(0x4BD6040)) == 0x4BD6040


def _image():
    return bytearray(INIT_DATA_END + 0x1000)


def _movz_movk(value: int) -> bytes:
    """x8 = value（64 位，高 16 位为 0）：movz + 两个 movk。"""
    import capstone

    words = (
        0xD2800000 | ((value & 0xFFFF) << 5) | 8,
        0xF2A00000 | (((value >> 16) & 0xFFFF) << 5) | 8,
        0xF2C00000 | (((value >> 32) & 0xFFFF) << 5) | 8,
    )
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    got = [f"{i.mnemonic} {i.op_str}" for i in md.disasm(struct.pack("<III", *words), 0)]
    assert got == [
        f"mov x8, #{hex(value & 0xFFFF)}",
        f"movk x8, #{hex((value >> 16) & 0xFFFF)}, lsl #16",
        f"movk x8, #{hex((value >> 32) & 0xFFFF)}, lsl #32",
    ], got
    return struct.pack("<III", *words)


def test_census_lists_window_writes_and_cross_refs():
    img = _image()
    cell_lo, cell_hi = ram_va(0x4B20000), ram_va(0x4B20004)  # 0xA02815000、0xA02815004
    # a 层改写窗口内 16 字节（两段相邻写入应并成一段）
    a = [Write(0x4B20000, b"\x00" * 8, b"\x01" * 8, "a", "w0"), Write(0x4B20008, b"\x00" * 8, b"\x02" * 8, "a", "w1")]
    # b 层在窗口外放了指向该单元中段的 8 字节字面量
    b = [Write(0x400000, b"\x00" * 8, cell_hi.to_bytes(8, "little"), "b", "lit")]
    img[0x400000:0x400008] = cell_hi.to_bytes(8, "little")
    # c 层用 movz/movk 组出指向 a 层写入起点的地址（被差分切成两段相邻写入）
    code = _movz_movk(cell_lo)
    c = [
        Write(0x401000, b"\x00" * 8, code[:8], "c", "c0"),
        Write(0x401008, b"\x00" * 4, code[8:], "c", "c1"),
    ]
    img[0x401000:0x40100C] = code
    # d 层引用窗口外的 RAM：不参与
    d = [Write(0x402000, b"\x00" * 8, (0xA02B0000).to_bytes(8, "little"), "d", "lit")]
    img[0x402000:0x402008] = (0xA02B0000).to_bytes(8, "little")
    # a 层自己也引用自己改写的单元：不算交叉
    a_ref = Write(0x403000, b"\x00" * 8, cell_hi.to_bytes(8, "little"), "a", "lit")
    img[0x403000:0x403008] = cell_hi.to_bytes(8, "little")

    census = ram_alias_census(img, {"a": a + [a_ref], "b": b, "c": c, "d": d})
    assert census.window_bytes == {"a": 16, "b": 0, "c": 0, "d": 0}
    assert census.window_writes["a"] == [(0x4B20000, 0x4B20010)]
    assert census.references == {"a": 1, "b": 1, "c": 1, "d": 0}
    assert {(x.owner, x.ram_va, x.file_off, x.writers) for x in census.cross_refs} == {
        ("b", 0xA02815004, 0x4B20004, ("a",)),
        ("c", 0xA02815000, 0x4B20000, ("a",)),
    }


def test_census_takes_write_set_objects_and_rejects_bad_image():
    img = _image()
    a = WriteSet([Write(0x4B20000, b"\x00" * 8, b"\x01" * 8, "a", "w0")])
    census = ram_alias_census(img, {"a": a})
    assert census.window_bytes == {"a": 8} and census.cross_refs == []
    with pytest.raises(RuntimeError, match="image"):
        ram_alias_census(bytearray(0x1000), {"a": a})


def test_census_sanctions_writes_inside_a_reconciliation_entry():
    """裁定 R40：整条写入落在一条对账条目（va: 或 range:）的区间内、且写入的一方是该条目的当事方时，
    普查把它列为放行写入。

    放行的写入不计入窗口字节，也不算改写单元初值的写者，所以别的层引用这个单元时不报
    交叉引用。只有一部分落在条目里的写入不放行；id: 条目没有字节区间，也不放行；
    写入的一方不在条目的当事方里时不放行。不给条目时普查与以前相同。"""
    from z8aio.rules import Entry

    img = _image()
    cell = ram_va(0x4B20000)  # 0xA02815000
    a = [Write(0x4B20000, b"\x00" * 8, b"\x01" * 8, "a", "w0")]
    img[0x4B20000:0x4B20008] = b"\x01" * 8
    b = [Write(0x400000, b"\x00" * 8, cell.to_bytes(8, "little"), "b", "lit")]
    img[0x400000:0x400008] = cell.to_bytes(8, "little")

    plain = ram_alias_census(img, {"a": a, "b": b})
    assert plain.window_bytes == {"a": 8, "b": 0}
    assert [(x.owner, x.writers) for x in plain.cross_refs] == [("b", ("a",))]
    assert plain.sanctioned == {}

    # 文件偏移 0x4B20000 是 VA 0x44C80000
    entry = Entry(site="range:0x44C80000-0x44C80010", parties=["a"], rule="R3", action="t")
    got = ram_alias_census(img, {"a": a, "b": b}, [entry])
    assert got.window_bytes == {"a": 0, "b": 0}
    assert got.window_writes == {"a": [], "b": []}
    assert got.sanctioned == {"a": [(0x4B20000, 0x4B20008)]}
    assert got.cross_refs == []
    assert got.references == {"a": 0, "b": 1}

    # 条目只盖住写入的一半：不放行
    half = Entry(site="va:0x44C80000", parties=["a"], rule="R2", action="t")
    partial = ram_alias_census(img, {"a": a, "b": b}, [half])
    assert partial.window_bytes == {"a": 8, "b": 0}
    assert partial.sanctioned == {}
    assert [(x.owner, x.writers) for x in partial.cross_refs] == [("b", ("a",))]
    # id: 条目没有字节区间：不放行
    id_entry = Entry(site="id:3137", parties=["a"], rule="R6", action="t")
    assert ram_alias_census(img, {"a": a, "b": b}, [id_entry]).window_bytes == {"a": 8, "b": 0}
    # 条目区间比写入大也放行；写入自己的一方不变
    wide = Entry(site="range:0x44C70000-0x44C90000", parties=["a"], rule="R3", action="t")
    assert ram_alias_census(img, {"a": a, "b": b}, [wide]).sanctioned == {"a": [(0x4B20000, 0x4B20008)]}

    # 写入的一方不是条目的当事方（裁定 R40 收紧）：不放行，照常计入窗口字节并报出交叉引用
    other_party = Entry(site="range:0x44C80000-0x44C80010", parties=["z8aio/tail"], rule="R3", action="t")
    outsider = ram_alias_census(img, {"a": a, "b": b}, [other_party])
    assert outsider.window_bytes == {"a": 8, "b": 0}
    assert outsider.sanctioned == {}
    assert [(x.owner, x.writers) for x in outsider.cross_refs] == [("b", ("a",))]
    # 当事方里有 a：放行（同一条写入，只差当事方名单）
    party = Entry(site="range:0x44C80000-0x44C80010", parties=["z8aio/tail", "a"], rule="R3", action="t")
    assert ram_alias_census(img, {"a": a, "b": b}, [party]).sanctioned == {"a": [(0x4B20000, 0x4B20008)]}
    # 两条条目都能罩住写入：认 a 的那一条放行它
    wide_party = Entry(site="range:0x44C70000-0x44C90000", parties=["a"], rule="R3", action="t")
    both = ram_alias_census(img, {"a": a, "b": b}, [other_party, wide_party])
    assert both.sanctioned == {"a": [(0x4B20000, 0x4B20008)]} and both.cross_refs == []


def test_placement_guard():
    # 整合项目的单元与跳板（设计 4.4）：card-wav 追加区（底座之后）与尾部四页里的自有单元
    va_base = tail.VA_BASE
    own = [(tail.CARDWAV_APPEND_END - 0x48_555 - va_base, tail.CARDWAV_APPEND_END - va_base)]
    own += [(va - va_base, va - va_base + length) for va, length in tail.UNITS.values()]
    assert len(own) == 1 + len(tail.UNITS)
    assert own[-1][1] == tail.IMAGE_LEN
    assert assert_no_alias_placement(own) is None
    with pytest.raises(RuntimeError, match="alias"):
        assert_no_alias_placement([(0x4B20000, 0x4B20100)])
    with pytest.raises(RuntimeError, match="alias"):
        assert_no_alias_placement([(0x4DBFF00, 0x4DC0100)])  # 跨过窗口上界
