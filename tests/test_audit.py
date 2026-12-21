"""交叉分析引擎测试：合成数据 + 真实四层（slow）。"""

import itertools
import json
import struct

import pytest

from z8aio.audit.base_integrity import assert_base_integrity, reconciled_ranges
from z8aio.audit.intersect import occupancy_map, pairwise_conflicts
from z8aio.audit.nfp_windows import assert_nfp_windows
from z8aio.audit.pointers import ds_audit, pointer_census
from z8aio.audit.units_readonly import (
    PINNED_SELF_REFERENCES,
    STORE_WINDOW,
    assert_units_readonly,
    dropped_stub_offsets,
)
from z8aio.audit.windows import free_windows
from z8aio.harvest.spaf import UnitPlacement
from z8aio.menus import PASSTHROUGH_STUB_SIGNATURES
from z8aio.rules import Entry, load_rules
from z8aio.writeset import Write, WriteSet

VA_BASE = 0x40160000
SPAF_CORE_OFF = 0x40000
SPAF_ARENA_OFF = 0x84000


def _ws(owner, chunks):
    return WriteSet(
        [
            Write(off, b"\x00" * n, bytes([0xAB]) * n, owner, f"{owner}@{hex(off)}")
            for off, n in chunks
        ]
    )


def test_occupancy_map_merges_and_attributes():
    fen = _ws("fenestra", [(0x401A0000 - VA_BASE, 0x28000), (0x1CE130, 4)])
    spaf = _ws("spaf", [(SPAF_CORE_OFF, 1552), (SPAF_ARENA_OFF, 7600)])
    regions = occupancy_map({"fenestra": fen, "spaf": spaf})
    # spaf core 与 fenestra 大区同起点 → 归并为双 owner
    by_start = {r.start: r for r in regions}
    assert 0x401A0000 - VA_BASE in by_start
    core = by_start[SPAF_CORE_OFF]
    assert core.owners == frozenset({"fenestra", "spaf"})
    assert core.end == SPAF_CORE_OFF + 1552
    assert by_start[SPAF_CORE_OFF + 1552].owners == frozenset({"fenestra"})
    assert by_start[SPAF_ARENA_OFF].owners == frozenset({"spaf"})
    # 区间按 start 排序且互不重叠
    starts = [r.start for r in regions]
    assert starts == sorted(starts)
    for r1, r2 in itertools.pairwise(regions):
        assert r1.end <= r2.start


def test_pairwise_conflicts_finds_spaf_vs_fenestra_core_overlap():
    fen = _ws("fenestra", [(0x401A0000 - VA_BASE, 0x28000)])
    spaf = _ws("spaf", [(SPAF_CORE_OFF, 1552)])
    out = pairwise_conflicts({"fenestra": fen.writes, "spaf": spaf.writes})
    assert set(out.keys()) == {("fenestra", "spaf")}
    assert len(out[("fenestra", "spaf")]) == 1


def test_pointer_census_hits_fake_pointer_into_other_region():
    # spaf 写一块含指向 fenestra 区间内地址的 8 字节字面量
    target_va = 0x401B0000
    blob = (target_va).to_bytes(8, "little")
    spaf = WriteSet([Write(0x100, b"\x00" * 8, blob, "spaf", "lit")])
    fen = _ws("fenestra", [(0x401A0000 - VA_BASE, 0x28000)])
    hits = pointer_census(spaf, {"fenestra": fen})
    assert any(h.value == target_va and h.owner == "spaf" for h in hits)


def test_pointer_census_default_image_len_covers_the_tail_pages():
    """默认镜像长度是 81,874,944（设计 4.4）：指向尾部四页的文件映射指针在普查范围内。

    r32 的长度（81,856,277，VA 止于 0x44F70715）盖不到尾部四页，同一个指针会被漏掉。"""
    nraw_va = 0x44F71840  # 尾部页 A 的 N-RAW 跳板
    spaf = WriteSet([Write(0x100, b"\x00" * 8, nraw_va.to_bytes(8, "little"), "spaf", "lit")])
    nraw = _ws("z8aio/nraw", [(nraw_va - VA_BASE, 0x28)])
    hits = pointer_census(spaf, {"z8aio/nraw": nraw})
    assert [(h.value, h.target_owner) for h in hits] == [(nraw_va, "z8aio/nraw")]
    assert pointer_census(spaf, {"z8aio/nraw": nraw}, image_len=81_856_277) == []


def test_free_windows_avoids_occupancy_and_meets_range():
    # 占用 0x40A00000..0x40A10000（文件偏移 0x8A0000..0x8B0000）
    occ = occupancy_map({"fenestra": _ws("fenestra", [(0x40A00000 - VA_BASE, 0x10000)])})
    hooks = [0x1CE130, 0x28E460]  # 任意钩子位
    wins = free_windows(occ, need=0x2400, hook_sites=hooks, floor=0x40000)
    assert wins, "no free window found"
    for start, end in wins:
        assert start % 0x1000 == 0
        assert end - start >= 0x2400
        assert not (start < 0x8B0000 and 0x8A0000 < end)  # 不与占用相交


def test_ds_audit_expected_empty_on_synthetic_disjoint():
    spaf_ds = [0xA03D49D08, 0xA03D49D0C]
    others = {"fenestra": _ws("fenestra", [(0x401A0000 - VA_BASE, 0x28000)])}
    conflicts = ds_audit(spaf_gaps=spaf_ds, layers=others)
    assert conflicts == []


def test_ds_audit_flags_references_near_the_mask_unit():
    """区域比对（L8）：spaf 掩码字所在的 stock 单元 [0xA03D49D04, 0xA03D49D24) 及其两侧
    0x20 字节内的他方 RAM 指针都要报出；恰好 0x20 之外的单元起点不报。"""
    spaf_ds = [0xA03D49D08, 0xA03D49D0C]

    def layer(ptr):
        return WriteSet(
            [Write(0x100, b"\x00" * 8, ptr.to_bytes(8, "little"), "fenestra", "lit")]
        )

    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49D00)}) != []
    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49D08)}) != []
    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49D30)}) != []
    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49D43)}) != []
    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49D44)}) == []  # 上侧 0x20 之外
    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49CE5)}) != []
    assert ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": layer(0xA03D49CE4)}) == []
    # 代码里用 movz/movk 组出的地址（三条指令被差分切成两段相邻写入）同样要认出
    import struct as _st

    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    near = _st.pack("<III", 0xD293A008, 0xF2A07A88, 0xF2C00148)
    far = _st.pack("<III", 0xD293B208, 0xF2A07A88, 0xF2C00148)
    def decode(blob):
        return [f"{i.mnemonic} {i.op_str}" for i in md.disasm(blob, 0)]

    assert decode(near) == ["mov x8, #0x9d00", "movk x8, #0x3d4, lsl #16", "movk x8, #0xa, lsl #32"]
    assert decode(far) == ["mov x8, #0x9d90", "movk x8, #0x3d4, lsl #16", "movk x8, #0xa, lsl #32"]
    code = WriteSet(
        [
            Write(0x200, b"\x00" * 8, near[:8], "fenestra", "c0"),
            Write(0x208, b"\x00" * 4, near[8:], "fenestra", "c1"),
        ]
    )
    hits = ds_audit(spaf_gaps=spaf_ds, layers={"fenestra": code})
    assert hits and "0xa03d49d00" in hits[0].detail
    assert ds_audit(
        spaf_gaps=spaf_ds,
        layers={"fenestra": WriteSet([Write(0x200, b"\x00" * 12, far, "fenestra", "c")])},
    ) == []


@pytest.mark.slow
def test_real_conflict_report(tmp_path):
    from z8aio.audit.report import write_conflict_report

    # 写临时文档复核（不覆盖版本化文档——文档为人工冻结产物）
    doc = write_conflict_report(doc_path=tmp_path / "conflicts.md")
    assert doc.is_file()
    text = doc.read_text()
    # 关键事实在报告里：z8-extended 底座（链首挂 0x401ee070），写入集名 z8ext
    assert "0x4032e130" in text
    assert "0x401ee070" in text
    assert "z8-extended" in text
    assert "fenestra" not in text
    assert "free window" in text.lower() or "空闲窗口" in text
    # DS 审计一节：掩码字是 DS 条目的银行存储，报告里不叫「间隙」
    assert "掩码单元" in text and "掩码字" in text
    assert "间隙" not in text


# ---- Task 6（设计 4.7）：底座完整性、NFP 窗口完整性、自有单元只读 ----

CORE_VA = 0x44F71000  # 换窗之后 spaf core 的地址，即 tail.UNITS["spaf-core"]


def _one_window_bundle(tmp_path, va, size, purpose):
    """只含一个应用窗口的 NFP 重定位包 manifest（z8ext_facts.nfp_windows 读的格式）。"""
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {"apply_v050": [{"va": hex(va), "size": size, "purpose": purpose}], "revert_v040": []}
        )
    )
    return tmp_path


def test_nfp_windows_flag_a_stray_byte(tmp_path):
    va = 0x402CE18C
    off = va - VA_BASE
    bundle = _one_window_bundle(tmp_path, va, 4, "log: unit test window")
    base = bytearray(off + 0x100)
    base[off : off + 4] = b"\x39\x45\x76\xc9"
    image = bytearray(base)
    clean = assert_nfp_windows(image, base, set(), bundle)
    assert clean["windows_checked"] == 1
    assert clean["bytes_compared"] == 4
    assert clean["sanctioned_overlap_windows"] == 0
    # 窗口里一个字节与底座不同，又不在任何对账区间里：失败，消息带窗口 VA、用途和这个字节的 VA
    image[off + 2] ^= 0xFF
    with pytest.raises(RuntimeError) as stray:
        assert_nfp_windows(image, base, set(), bundle)
    text = str(stray.value)
    assert "0x402ce18c" in text and "0x402ce18e" in text and "log: unit test window" in text
    # 同一个字节落在对账区间里：通过，窗口记为有处置的交叠
    sanctioned = assert_nfp_windows(image, base, {range(off, off + 4)}, bundle)
    assert sanctioned["windows_checked"] == 1
    assert sanctioned["bytes_compared"] == 4
    assert sanctioned["sanctioned_overlap_windows"] == 1
    assert sanctioned["sanctioned"] == [
        {
            "va": "0x402ce18c",
            "size": 4,
            "group": "apply",
            "purpose": "log: unit test window",
            "differing_bytes": 1,
            "reconciled_ranges": [["0x402ce18c", "0x402ce190"]],
        }
    ]
    # 对账区间只盖住相邻的字节，不盖住这个字节：仍然失败
    with pytest.raises(RuntimeError, match="0x402ce18e"):
        assert_nfp_windows(image, base, {range(off, off + 2)}, bundle)
    # 窗口伸出底座末尾，无法比较：失败
    with pytest.raises(RuntimeError, match="0x402ce18c"):
        assert_nfp_windows(image, base[:-8], set(), bundle)


def test_base_integrity_flags_a_stray_byte():
    base = bytearray(0x2000)
    base[0x100:0x104] = b"\x01\x02\x03\x04"
    image = bytearray(base)
    inside = Write(0x100, bytes(base[0x100:0x104]), b"\x11\x22\x33\x44", "spaf", "inside")
    image[0x100:0x104] = inside.new
    clean = assert_base_integrity(image, base, [inside], set())
    assert clean == {
        "bytes_compared": 0x2000,
        "base_len": 0x2000,
        "bytes_beyond_base": 0,
        "bytes_differing": 4,
        "bytes_differing_in_base": 4,
        "bytes_differing_beyond_base": 0,
        "writes": 1,
        "reconciled_ranges": 0,
        "stray_bytes": 0,
        "first_stray_va": None,
    }
    # 一个字节与底座不同，又不在任何登记写入里：失败，消息带这个字节的 VA
    image[0x300] ^= 0x5A
    with pytest.raises(RuntimeError, match="0x40160300"):
        assert_base_integrity(image, base, [inside], set())
    # 同一个字节落在登记写入里：通过
    covered = Write(0x300, bytes([base[0x300]]), bytes([image[0x300]]), "cardwav", "covered")
    passed = assert_base_integrity(image, base, [inside, covered], set())
    assert passed["writes"] == 2
    assert passed["bytes_differing"] == 5
    assert passed["stray_bytes"] == 0
    # 同一个字节落在对账区间里：通过
    passed = assert_base_integrity(image, base, [inside], {range(0x300, 0x304)})
    assert passed["reconciled_ranges"] == 1
    assert passed["stray_bytes"] == 0
    # 底座之外的字节与零填充比较：落在登记写入里的不算，单独一个非零字节算
    grown = bytearray(image)
    grown.extend(bytes(0x1000))
    appended = Write(0x2000, b"", b"\xAA" * 16, "cardwav", "appended")
    grown[0x2000:0x2010] = appended.new
    writes = [inside, covered, appended]
    passed = assert_base_integrity(grown, base, writes, set())
    assert passed["bytes_compared"] == 0x3000
    assert passed["bytes_beyond_base"] == 0x1000
    assert passed["bytes_differing"] == 5 + 16
    assert passed["bytes_differing_beyond_base"] == 16
    grown[0x2F00] = 1
    with pytest.raises(RuntimeError, match="0x40162f00"):
        assert_base_integrity(grown, base, writes, set())
    # 合成镜像比底座短：底座的字节丢了，失败
    with pytest.raises(RuntimeError, match="shorter"):
        assert_base_integrity(base[:-1], base, [], set())


def test_reconciled_ranges_hold_only_the_entries_the_composite_wrote():
    base = bytearray(0x100)
    image = bytearray(base)
    image[0x10] = 1
    image[0x41] = 1
    entries = [
        Entry("va:0x40160010", ["spaf", "z8ext"], "R4", ""),
        Entry("range:0x40160020-0x40160030", ["spaf"], "R6", ""),  # 合成镜像没有写
        Entry("range:0x40160040-0x40160050", ["spaf"], "R4", ""),
        Entry("id:3137", ["spaf", "nfp", "z8ext"], "R6", ""),
    ]
    assert reconciled_ranges(image, base, entries) == {range(0x10, 0x14), range(0x40, 0x50)}
    # 条目伸到底座之外：合成镜像在那里有非零字节才算写过
    past_end = Entry("range:0x401600F0-0x40160100", ["z8aio/identity"], "R4", "")
    written = bytearray(image)
    written[0xF8] = 7
    assert range(0xF0, 0x100) in reconciled_ranges(written, base, entries + [past_end])
    assert range(0xF0, 0x100) not in reconciled_ranges(image, base, entries + [past_end])
    # 条目伸出合成镜像末尾：对账表与镜像不符，失败
    with pytest.raises(RuntimeError, match="0x40160100"):
        reconciled_ranges(image[:0xF0], base[:0xF0], entries + [past_end])


def _asm(*statements):
    """keystone 逐条汇编，每项是（语句, 地址）。"""
    import keystone

    ks = keystone.Ks(keystone.KS_ARCH_ARM64, keystone.KS_MODE_LITTLE_ENDIAN)
    out = b""
    for text, addr in statements:
        encoding, _ = ks.asm(text, addr)
        out += bytes(encoding)
    return out


def _adr(rd, pc, target):
    """adr xD, target 的编码（keystone 0.9.2 不接受这条指令的绝对目标）。"""
    delta = target - pc
    word = 0x10000000 | ((delta & 3) << 29) | (((delta >> 2) & 0x7FFFF) << 5) | rd
    return struct.pack("<I", word)


def _unit(name, va, offset, body):
    """单元数据：offset 个零字节，然后是 body，末尾补零到 4 字节的倍数。"""
    data = bytes(offset) + body
    return UnitPlacement(name, va - VA_BASE, va, data + bytes(-len(data) % 4))


SELF_STORE = _asm(("adrp x8, #0x44f71000", CORE_VA), ("str x8, [x8]", CORE_VA + 4))


def test_units_readonly_rejects_self_store_and_adrp():
    # 可达代码里 adrp 取单元自己的页，随后用它做存储地址：拒绝，消息带两条指令和它们的 VA
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": _unit("core", CORE_VA, 0x40, SELF_STORE)}, frozenset())
    text = str(bad.value)
    assert "adrp x8, #0x44f71000 at 0x44f71040 (core+0x40, bytes 08 00 00 90)" in text
    assert "str x8, [x8] at 0x44f71044 (core+0x44, bytes 08 01 00 f9)" in text
    assert "stores through x8" in text
    # 同两条指令落在被剔除的直通桩偏移上：通过，adrp 作为允许的自指指令列出
    passed = assert_units_readonly(
        {"core": _unit("core", CORE_VA, 0xD0, SELF_STORE)}, frozenset({0xD0})
    )
    assert passed["units"] == 1
    assert passed["instructions_scanned"] == 0xD8 // 4
    assert passed["stores_scanned"] == 1
    assert passed["self_referential_count"] == 1
    assert passed["self_referential"] == [
        {
            "unit": "core",
            "offset": "0xd0",
            "va": "0x44f710d0",
            "kind": "adrp",
            "instruction": "adrp x8, #0x44f71000",
            "target": "0x44f71000",
            "allowed_by": "dropped stub",
        }
    ]
    # adrp 指向单元之外的页：通过，不算自指
    outside = _asm(("adrp x8, #0x40200000", CORE_VA), ("str x8, [x8]", CORE_VA + 4))
    passed = assert_units_readonly({"core": _unit("core", CORE_VA, 0x40, outside)}, frozenset())
    assert passed["self_referential_count"] == 0
    assert passed["adrp_adr_outside"] == 1
    # adr 指向单元内部（core+0x104 的真实指令 adr x1, #0x44f71578）：直通桩之外拒绝
    adr = _adr(1, CORE_VA + 0x104, CORE_VA + 0x578) + bytes(0x480)  # 单元伸到目标之后
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": _unit("core", CORE_VA, 0x104, adr)}, frozenset())
    assert "adr x1, #0x44f71578 at 0x44f71104 (core+0x104, bytes a1 23 00 10)" in str(bad.value)
    # 单元内一个指向单元内部的 64 位字面量：拒绝
    literal = _unit("core", CORE_VA, 0x100, struct.pack("<Q", CORE_VA + 0x104))
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": literal}, frozenset())
    text = str(bad.value)
    assert "64-bit literal 0x44f71104 at 0x44f71100 (core+0x100, bytes 04 11 f7 44 00 00 00 00)" in text
    # 字面量指向单元之外：通过
    fine = _unit("core", CORE_VA, 0x100, struct.pack("<Q", 0x40200000))
    assert assert_units_readonly({"core": fine}, frozenset())["self_referential_count"] == 0


def _self_address_store(before=0, store="str x0, [x8]", reg="x8"):
    """movz/movk 拼出单元地址 0x44f71000，中间夹 before 条 nop，然后是一条存储指令。"""
    statements = [
        (f"mov {reg}, #0x1000", CORE_VA),
        (f"movk {reg}, #0x44f7, lsl #16", CORE_VA + 4),
    ]
    statements += [("nop", CORE_VA + 8 + 4 * i) for i in range(before)]
    statements.append((store, CORE_VA + 8 + 4 * before))
    return _asm(*statements)


def test_units_readonly_follows_a_self_address_to_the_store():
    # movz/movk 拼出单元内的地址，再用它做存储地址：拒绝
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": _unit("core", CORE_VA, 0, _self_address_store())}, frozenset())
    text = str(bad.value)
    assert "str x0, [x8] at 0x44f71008 (core+0x8, bytes 00 01 00 f9)" in text
    assert "which holds the unit address 0x44f71000 from movk x8, #0x44f7, lsl #16 at 0x44f71004" in text
    # 存储落在 STORE_WINDOW 条指令之外：地址不再算来自单元，通过；恰好差 STORE_WINDOW 条仍然拒绝
    far = _self_address_store(before=STORE_WINDOW)
    assert assert_units_readonly({"core": _unit("core", CORE_VA, 0, far)}, frozenset())[
        "self_referential_count"
    ] == 0
    edge = _self_address_store(before=STORE_WINDOW - 1)
    with pytest.raises(RuntimeError, match="stores through x8"):
        assert_units_readonly({"core": _unit("core", CORE_VA, 0, edge)}, frozenset())
    # 中间寄存器被改写：存储地址不再是单元地址，通过
    overwritten = _asm(
        ("mov x8, #0x1000", CORE_VA),
        ("movk x8, #0x44f7, lsl #16", CORE_VA + 4),
        ("mov x8, #0x5000", CORE_VA + 8),
        ("str x0, [x8]", CORE_VA + 12),
    )
    assert assert_units_readonly({"core": _unit("core", CORE_VA, 0, overwritten)}, frozenset())[
        "self_referential_count"
    ] == 0
    # bl 只清调用方保存的寄存器（x0 到 x17）：x19 跨调用保留，x0 不保留
    callee_saved = _asm(
        ("mov x19, #0x1000", CORE_VA),
        ("movk x19, #0x44f7, lsl #16", CORE_VA + 4),
        ("bl #0x40200000", CORE_VA + 8),
        ("str x1, [x19]", CORE_VA + 12),
    )
    with pytest.raises(RuntimeError, match="stores through x19"):
        assert_units_readonly({"core": _unit("core", CORE_VA, 0, callee_saved)}, frozenset())
    caller_saved = _asm(
        ("mov x0, #0x1000", CORE_VA),
        ("movk x0, #0x44f7, lsl #16", CORE_VA + 4),
        ("bl #0x40200000", CORE_VA + 8),
        ("str x1, [x0]", CORE_VA + 12),
    )
    assert assert_units_readonly({"core": _unit("core", CORE_VA, 0, caller_saved)}, frozenset())[
        "self_referential_count"
    ] == 0
    # 存储用别的寄存器做地址：通过
    other = _asm(
        ("mov x8, #0x1000", CORE_VA),
        ("movk x8, #0x44f7, lsl #16", CORE_VA + 4),
        ("str x0, [x2]", CORE_VA + 8),
    )
    assert assert_units_readonly({"core": _unit("core", CORE_VA, 0, other)}, frozenset())[
        "self_referential_count"
    ] == 0
    # 存储地址 = 单元地址 + 位移，位移把它带出单元：不算写单元
    displaced = _self_address_store(store="str x0, [x8, #0x1000]")
    assert assert_units_readonly({"core": _unit("core", CORE_VA, 0, displaced)}, frozenset())[
        "self_referential_count"
    ] == 0


def test_units_readonly_follows_a_literal_load_and_an_add():
    # 从单元内的字面量池装入一个单元内的地址，再做存储：字面量和存储各报一条
    code = _asm(("ldr x8, #0x44f71040", CORE_VA), ("str x0, [x8]", CORE_VA + 4))
    pool_self = UnitPlacement(
        "core", CORE_VA - VA_BASE, CORE_VA, code + bytes(0x38) + struct.pack("<Q", CORE_VA + 0x40)
    )
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": pool_self}, frozenset())
    text = str(bad.value)
    assert "64-bit literal 0x44f71040 at 0x44f71040 (core+0x40" in text
    assert "str x0, [x8] at 0x44f71004 (core+0x4" in text
    assert "which holds the unit address 0x44f71040 from ldr x8, #0x44f71040 at 0x44f71000" in text
    # 池里是单元之外的地址：通过
    pool_other = UnitPlacement(
        "core", CORE_VA - VA_BASE, CORE_VA, code + bytes(0x38) + struct.pack("<Q", 0x40200000)
    )
    assert assert_units_readonly({"core": pool_other}, frozenset())["self_referential_count"] == 0
    # 单元从页中间开始：adrp 的页在单元起点下方，不算指向单元；add 把地址带进单元，存储报出来
    unit_va = CORE_VA + 0x1080
    derived = _asm(
        ("adrp x8, #0x44f72000", unit_va),
        ("add x8, x8, #0x578", unit_va + 4),
        ("str x0, [x8, #0x10]", unit_va + 8),
    )

    def placed(body):
        return UnitPlacement("core", unit_va - VA_BASE, unit_va, body)

    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": placed(derived + bytes(0x600))}, frozenset())
    text = str(bad.value)
    assert "1 violation(s): str x0, [x8, #0x10] at 0x44f72088 (core+0x8" in text
    assert "which holds the unit address 0x44f72578 from add x8, x8, #0x578 at 0x44f72084" in text
    # add 没有把地址带进单元：通过
    away = _asm(
        ("adrp x8, #0x44f72000", unit_va),
        ("add x8, x8, #0x478", unit_va + 4),
        ("str x0, [x8]", unit_va + 8),
    )
    assert assert_units_readonly({"core": placed(away + bytes(0x10))}, frozenset())[
        "self_referential_count"
    ] == 0


def test_units_readonly_allowance_applies_where_the_caller_says():
    arena_va = 0x44F72000  # tail.UNITS["spaf-arena"]
    arena_store = _asm(("adrp x8, #0x44f72000", arena_va + 0xD0), ("str x8, [x8]", arena_va + 0xD4))
    units = {"core": _unit("core", CORE_VA, 0, b""), "arena": _unit("arena", arena_va, 0xD0, arena_store)}
    # 一个集合对每个单元生效
    passed = assert_units_readonly(units, frozenset({0xD0}))
    assert passed["units"] == 2
    assert [(ref["unit"], ref["offset"]) for ref in passed["self_referential"]] == [("arena", "0xd0")]
    # 按单元名给出时只对点名的单元生效：arena+0xd0 不在被剔除的直通桩里，拒绝
    with pytest.raises(RuntimeError, match=r"adrp x8, #0x44f72000 at 0x44f720d0 \(arena\+0xd0"):
        assert_units_readonly(units, {"core": frozenset({0xD0})})


# ---- 裁定 R50：放行从直通桩签名表推出，可达代码里的一条逐字节钉定 ----

PINNED_WORD = bytes.fromhex("49 07 00 10")  # core+0x4EC：adr x9, #0x44f715d4
STUB_ALLOWANCE = {"core": dropped_stub_offsets(PASSTHROUGH_STUB_SIGNATURES)}


def _core_with_pinned_adr(extra=b"", word=PINNED_WORD):
    """真实 core 的形状：长 0x610 字节，钉定的那条 adr 在 core+0x4EC，extra 紧跟在它后面。"""
    data = bytearray(0x610)
    data[0x4EC : 0x4F0] = word
    data[0x4F0 : 0x4F0 + len(extra)] = extra
    return UnitPlacement("core", CORE_VA - VA_BASE, CORE_VA, bytes(data))


def test_dropped_stub_offsets_come_from_the_stub_signatures():
    # 每一组直通桩从它的相对偏移起，占签名里那么多条指令
    word = 0xD65F03C0
    assert dropped_stub_offsets({0x10: (word,), 0x20: (word, word, word)}) == frozenset(
        {0x10, 0x20, 0x24, 0x28}
    )
    # 真实签名表：8 组 24 条指令。兼容性审计列出的三条和它漏掉的两条都在里面
    real = STUB_ALLOWANCE["core"]
    assert len(real) == 24
    assert {0xD0, 0xDC, 0xEC, 0x104, 0x11C} <= real
    assert not {0x4EC, 0x40, 0x120} & real
    # 真实 core+0x104 的字（adr x1, #0x44f71578，fx_z8_font_leave 桩的第二条指令）：推出来的放行让它通过
    adr = bytes.fromhex("a1 23 00 10") + bytes(0x480)
    passed = assert_units_readonly({"core": _unit("core", CORE_VA, 0x104, adr)}, STUB_ALLOWANCE)
    assert [(ref["offset"], ref["allowed_by"]) for ref in passed["self_referential"]] == [
        ("0x104", "dropped stub")
    ]
    # 简报里手写的三条不够：同一个指令在只有 {0xD0, 0xDC, 0xEC} 时被拒绝
    brief = {"core": frozenset({0xD0, 0xDC, 0xEC})}
    with pytest.raises(
        RuntimeError, match=r"adr x1, #0x44f71578 at 0x44f71104 \(core\+0x104, bytes a1 23 00 10\)"
    ):
        assert_units_readonly({"core": _unit("core", CORE_VA, 0x104, adr)}, brief)


def test_units_readonly_pins_the_reviewed_self_reference():
    # 常量钉的是单元名、偏移和四个字节
    assert [(pin.unit, hex(pin.offset), pin.word.hex(" ")) for pin in PINNED_SELF_REFERENCES] == [
        ("core", "0x4ec", "49 07 00 10")
    ]
    # 钉定的字节在 core+0x4EC：通过，记为钉定的自指指令
    passed = assert_units_readonly({"core": _core_with_pinned_adr()}, STUB_ALLOWANCE, PINNED_SELF_REFERENCES)
    assert [(ref["offset"], ref["instruction"], ref["allowed_by"]) for ref in passed["self_referential"]] == [
        ("0x4ec", "adr x9, #0x44f715d4", "pin reviewed 2026-12-21")
    ]
    # 不给钉定：同一条指令按规则 4 拒绝，消息带单元、偏移和字节
    with pytest.raises(
        RuntimeError, match=r"adr x9, #0x44f715d4 at 0x44f714ec \(core\+0x4ec, bytes 49 07 00 10\) targets"
    ):
        assert_units_readonly({"core": _core_with_pinned_adr()}, STUB_ALLOWANCE)
    # 同一偏移换成别的字节：钉定不认，失败，消息带单元、偏移和两边的字节
    other = _core_with_pinned_adr(word=bytes.fromhex("4d 07 00 10"))
    with pytest.raises(RuntimeError) as changed:
        assert_units_readonly({"core": other}, STUB_ALLOWANCE, PINNED_SELF_REFERENCES)
    text = str(changed.value)
    assert "core+0x4ec" in text and "49 07 00 10" in text and "4d 07 00 10" in text
    # 单元里没有这个偏移，或者没有这个单元：钉定对不上，失败
    with pytest.raises(RuntimeError, match=r"core\+0x4ec expects bytes 49 07 00 10, found nothing"):
        assert_units_readonly({"core": _unit("core", CORE_VA, 0, b"")}, {}, PINNED_SELF_REFERENCES)
    with pytest.raises(RuntimeError, match="there is no unit core"):
        assert_units_readonly({"arena": _unit("arena", CORE_VA, 0, b"")}, {}, PINNED_SELF_REFERENCES)
    # 钉定只放行这一条取地址的指令，不放行经它写单元：规则 1 照常
    storing = _core_with_pinned_adr(extra=_asm(("str x0, [x9]", CORE_VA + 0x4F0)))
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly({"core": storing}, STUB_ALLOWANCE, PINNED_SELF_REFERENCES)
    assert (
        "str x0, [x9] at 0x44f714f0 (core+0x4f0, bytes 20 01 00 f9) stores through x9, which holds "
        "the unit address 0x44f715d4 from adr x9, #0x44f715d4 at 0x44f714ec" in str(bad.value)
    )


def test_units_readonly_rejects_a_self_adr_in_reachable_code():
    # 可达代码里另一条指向单元内部的 adr（core+0x500）：直通桩组之外，也没有钉定，拒绝
    other = _adr(9, CORE_VA + 0x500, CORE_VA + 0x5D4)
    data = bytearray(_core_with_pinned_adr().data)
    data[0x500:0x504] = other
    units = {"core": UnitPlacement("core", CORE_VA - VA_BASE, CORE_VA, bytes(data))}
    with pytest.raises(RuntimeError) as bad:
        assert_units_readonly(units, STUB_ALLOWANCE, PINNED_SELF_REFERENCES)
    text = str(bad.value)
    assert "1 violation(s)" in text
    assert (
        f"adr x9, #0x44f715d4 at {CORE_VA + 0x500:#x} (core+0x500, bytes {other.hex(' ')}) "
        "targets the unit outside the dropped stubs" in text
    )


@pytest.fixture(scope="module")
def composite(tmp_path_factory):
    from z8aio.compose import compose

    result = compose(out_dir=tmp_path_factory.mktemp("aio-audit"))
    return result, result.main.read_bytes()


@pytest.mark.slow
def test_compose_reports_the_three_audits(composite):
    """真实合成：三项审计的计数写进 report.json，测试按镜像独立复算出同样的结果。"""
    from z8aio import tail, z8ext_base
    from z8aio.compose import REPO_ROOT

    result, image = composite
    report = json.loads(result.report.read_text())
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")
    registered = [w for writes in result.applied.values() for w in writes]
    assert len(registered) == 102
    reconciled = reconciled_ranges(image, base, entries)
    assert len(reconciled) == 19
    assert report["base_integrity"] == assert_base_integrity(image, base, registered, reconciled)
    assert report["base_integrity"] == {
        "bytes_compared": 81_874_944,
        "base_len": 81_807_709,
        "bytes_beyond_base": 67_235,
        "bytes_differing": 69_820,
        "bytes_differing_in_base": 45_268,
        "bytes_differing_beyond_base": 24_552,
        "writes": 102,
        "reconciled_ranges": 19,
        "stray_bytes": 0,
        "first_stray_va": None,
    }
    assert report["nfp_windows"] == assert_nfp_windows(image, base, reconciled)
    nfp = report["nfp_windows"]
    assert nfp["windows_checked"] == 2027
    assert nfp["bytes_compared"] == 2_225_932
    assert nfp["apply_windows"] == 1576
    assert nfp["revert_windows"] == 451
    assert nfp["flagged_windows"] == 0
    assert nfp["sanctioned_overlap_windows"] == 2
    assert nfp["sanctioned"] == [
        {
            "va": "0x40f3e78c",
            "size": 4,
            "group": group,
            "purpose": (
                "opengate-nraw: Q3: hook derived_update: str w0,[x19,#0x378]: normalize the capture "
                "snapshot single-item update for 05001261h"
            ),
            "differing_bytes": 4,
            "reconciled_ranges": [["0x40f3e78c", "0x40f3e790"]],
        }
        for group in ("apply", "revert")
    ]
    # 自有单元只读（裁定 R50）：合成镜像里 spaf core 指向单元内部的 adrp、adr 共六条，五条在被剔除的
    # 直通桩组里（放行从签名表推出），core+0x4EC 在可达代码里（逐字节钉定）。arena 一条也没有。
    units = {}
    for name, key in (("core", "spaf-core"), ("arena", "spaf-arena")):
        va, length = tail.UNITS[key]
        units[name] = UnitPlacement(name, va - VA_BASE, va, image[va - VA_BASE : va - VA_BASE + length])
    units_report = report["units_readonly"]
    assert units_report == assert_units_readonly(units, STUB_ALLOWANCE, PINNED_SELF_REFERENCES)
    assert units_report["units"] == 2
    assert units_report["instructions_scanned"] == 2_270
    assert units_report["stores_scanned"] == 193
    assert units_report["adrp_adr_outside"] == 0
    assert units_report["self_referential_count"] == 6
    assert [
        (ref["unit"], ref["offset"], ref["instruction"], ref["target"], ref["allowed_by"])
        for ref in units_report["self_referential"]
    ] == [
        ("core", "0xd0", "adrp x8, #0x44f71000", "0x44f71000", "dropped stub"),
        ("core", "0xdc", "adrp x8, #0x44f71000", "0x44f71000", "dropped stub"),
        ("core", "0xec", "adr x1, #0x44f71578", "0x44f71578", "dropped stub"),
        ("core", "0x104", "adr x1, #0x44f71578", "0x44f71578", "dropped stub"),
        ("core", "0x11c", "adr x1, #0x44f71578", "0x44f71578", "dropped stub"),
        ("core", "0x4ec", "adr x9, #0x44f715d4", "0x44f715d4", "pin reviewed 2026-12-21"),
    ]


@pytest.mark.slow
def test_compose_rejects_a_stray_byte_outside_every_write(tmp_path, monkeypatch):
    """身份终写之后多出一个字节，不在任何登记写入和对账区间里：合成失败，消息带它的 VA。"""
    import z8aio.compose as compose_module

    real_stamp = compose_module.stamp_identity
    stray_offset = 0x1000  # VA 0x40161000

    def stamp_and_stray(image, version):
        build_id = real_stamp(image, version=version)
        image[stray_offset] ^= 0xFF
        return build_id

    monkeypatch.setattr(compose_module, "stamp_identity", stamp_and_stray)
    out = tmp_path / "aio"
    with pytest.raises(RuntimeError, match="0x40161000"):
        compose_module.compose(out_dir=out)
    assert not out.exists()


@pytest.mark.slow
def test_compose_rejects_a_self_adr_in_reachable_spaf_code(tmp_path, monkeypatch):
    """换窗之后 core+0x500 多出一条指向单元内部的 adr：自有单元只读审计让合成失败。

    core+0x500 不在被剔除的直通桩组里，也没有钉定。消息带单元、偏移和字节。
    """
    import dataclasses

    import z8aio.compose as compose_module

    real_neutralize = compose_module.neutralize_toggle_stub
    stray = _adr(9, CORE_VA + 0x500, CORE_VA + 0x5D4)

    def neutralize_and_inject(spaf):
        spaf, neutralized = real_neutralize(spaf)
        core = spaf.units["core"]
        data = bytearray(core.data)
        data[0x500:0x504] = stray
        units = {**spaf.units, "core": dataclasses.replace(core, data=bytes(data))}
        return dataclasses.replace(spaf, units=units), neutralized

    monkeypatch.setattr(compose_module, "neutralize_toggle_stub", neutralize_and_inject)
    out = tmp_path / "aio"
    with pytest.raises(RuntimeError) as rejected:
        compose_module.compose(out_dir=out)
    assert (
        f"adr x9, #0x44f715d4 at {CORE_VA + 0x500:#x} (core+0x500, bytes {stray.hex(' ')}) "
        "targets the unit outside the dropped stubs" in str(rejected.value)
    )
    assert not out.exists()

