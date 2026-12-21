"""交叉分析引擎测试：合成数据 + 真实四层（slow）。"""

import itertools

import pytest

from z8aio.audit.intersect import occupancy_map, pairwise_conflicts
from z8aio.audit.pointers import ds_audit, pointer_census
from z8aio.audit.windows import free_windows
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
