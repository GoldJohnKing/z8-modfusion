"""审计引擎测试：合成数据（快档）与真实底座上的合成镜像（slow、release）。"""

import itertools
import json

import pytest

from z8aio.audit.base_integrity import assert_base_integrity, reconciled_ranges
from z8aio.audit.intersect import occupancy_map, pairwise_conflicts
from z8aio.audit.nfp_windows import assert_nfp_windows
from z8aio.rules import Entry, load_rules
from z8aio.writeset import Write, WriteSet

VA_BASE = 0x40160000


def _ws(owner, chunks):
    return WriteSet(
        [
            Write(off, b"\x00" * n, bytes([0xAB]) * n, owner, f"{owner}@{hex(off)}")
            for off, n in chunks
        ]
    )


def test_occupancy_map_merges_and_attributes():
    big = _ws("layer-a", [(0x401A0000 - VA_BASE, 0x28000), (0x1CE130, 4)])
    small = _ws("layer-b", [(0x40000, 1552), (0x84000, 7600)])
    regions = occupancy_map({"layer-a": big, "layer-b": small})
    # layer-b 的第一段与 layer-a 的大区同起点 → 归并为双 owner
    by_start = {r.start: r for r in regions}
    assert 0x40000 in by_start
    assert by_start[0x40000].owners == frozenset({"layer-a", "layer-b"})
    assert by_start[0x40000].end == 0x40000 + 1552
    assert by_start[0x40000 + 1552].owners == frozenset({"layer-a"})
    assert by_start[0x84000].owners == frozenset({"layer-b"})
    # 区间按 start 排序且互不重叠
    starts = [r.start for r in regions]
    assert starts == sorted(starts)
    for r1, r2 in itertools.pairwise(regions):
        assert r1.end <= r2.start


def test_pairwise_conflicts_reports_each_overlapping_pair():
    a = _ws("layer-a", [(0x100, 0x20)])
    b = _ws("layer-b", [(0x110, 0x20)])
    c = _ws("layer-c", [(0x200, 0x10)])
    conflicts = pairwise_conflicts({"layer-a": a, "layer-b": b, "layer-c": c})
    assert set(conflicts) == {("layer-a", "layer-b")}
    pairs = next(iter(conflicts.values()))
    assert len(pairs) == 1
    first, second = pairs[0]
    assert first is a.writes[0] and second is b.writes[0]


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
    # manifest 里一个窗口也没有：没有东西可查，失败
    (bundle / "manifest.json").write_text(json.dumps({"apply_v050": [], "revert_v040": []}))
    with pytest.raises(RuntimeError, match="no windows"):
        assert_nfp_windows(image, base, set(), bundle)


def test_base_integrity_rejects_a_wrong_byte_inside_a_write():
    base = bytearray(0x100)
    blob = Write(0x40, bytes(0x20), bytes(range(0x20)), "layer-a", "a-blob")
    image = bytearray(base)
    image[0x40:0x60] = blob.new
    assert assert_base_integrity(image, base, [blob], set())["stray_bytes"] == 0
    # 登记写入区间之内的一个字节不等于登记的 new 字节，也没有别的写入盖住它：失败，消息带 VA 和 tag
    image[0x55] ^= 0xFF
    with pytest.raises(RuntimeError) as wrong:
        assert_base_integrity(image, base, [blob], set())
    text = str(wrong.value)
    assert "0x40160055" in text and "a-blob" in text
    assert "layer-a" in text
    # 后一层在同一位置写了自己的字节（多写者位点）：字节等于后一层的 new 字节，通过
    image = bytearray(base)
    image[0x40:0x60] = blob.new
    hook = Write(0x54, bytes(blob.new[0x14:0x18]), b"\x01\x02\x03\x04", "layer-b", "hook")
    image[0x54:0x58] = hook.new
    assert assert_base_integrity(image, base, [blob, hook], set())["stray_bytes"] == 0
    # 底座完整性的两道检查各管一件事：写入区间里的错误字节不是越界字节，消息不叫越界
    image[0x55] ^= 0xFF
    with pytest.raises(RuntimeError) as wrong:
        assert_base_integrity(image, base, [blob, hook], set())
    assert "outside every registered write" not in str(wrong.value)


def test_base_integrity_flags_a_stray_byte():
    base = bytearray(0x2000)
    base[0x100:0x104] = b"\x01\x02\x03\x04"
    image = bytearray(base)
    inside = Write(0x100, bytes(base[0x100:0x104]), b"\x11\x22\x33\x44", "layer-a", "inside")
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
    covered = Write(0x300, bytes([base[0x300]]), bytes([image[0x300]]), "layer-b", "covered")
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
    appended = Write(0x2000, b"", b"\xAA" * 16, "layer-b", "appended")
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


def test_reconciled_ranges_admit_only_ranges_whose_differing_bytes_are_registered():
    base = bytearray(0x100)
    image = bytearray(base)
    image[0x10] = 1
    image[0x40] = 1
    entries = [
        Entry("va:0x40160010", ["z8aio/identity", "z8ext"], "R4", ""),
        Entry("range:0x40160020-0x40160030", ["z8aio/identity"], "R4", ""),  # 合成镜像没有写
        Entry("range:0x40160040-0x40160050", ["z8aio/identity", "z8ext"], "R4", ""),
    ]
    writes = [
        Write(0x10, bytes([0]), bytes([1]), "z8aio/identity", "identity"),
        Write(0x40, bytes([0]), bytes([1]), "z8aio/identity", "banner"),
    ]
    # 两个区间里与底座不同的字节都在登记写入里：区间放行
    assert reconciled_ranges(image, base, entries, writes) == {range(0x10, 0x14), range(0x40, 0x50)}
    # 区间里多出一个不在任何登记写入里的不同字节：整个区间不放行，这个字节由底座完整性审计报出
    image[0x48] = 9
    assert reconciled_ranges(image, base, entries, writes) == {range(0x10, 0x14)}
    # 登记写入盖住这个字节：区间又放行
    writes.append(Write(0x48, bytes([0]), bytes([9]), "z8aio/identity", "patch2"))
    assert reconciled_ranges(image, base, entries, writes) == {range(0x10, 0x14), range(0x40, 0x50)}
    # 条目伸到底座之外：那里与零填充不同的字节也要都在登记写入里
    past_end = Entry("range:0x401600F0-0x40160100", ["z8aio/identity"], "R4", "")
    written = bytearray(image)
    written[0xF8] = 7
    banner = Write(0xF8, b"", bytes([7]), "z8aio/identity", "banner")
    assert range(0xF0, 0x100) in reconciled_ranges(written, base, entries + [past_end], writes + [banner])
    assert range(0xF0, 0x100) not in reconciled_ranges(written, base, entries + [past_end], writes)
    assert range(0xF0, 0x100) not in reconciled_ranges(image, base, entries + [past_end], writes)
    # 条目伸出合成镜像末尾：对账表与镜像不符，失败
    with pytest.raises(RuntimeError, match="0x40160100"):
        reconciled_ranges(image[:0xF0], base[:0xF0], entries + [past_end], writes)


def test_nfp_windows_do_not_sanction_a_stray_byte_in_an_entry_range(tmp_path):
    # 一字节在对账条目的区间里，也是 NFP 窗口里的字节，不在任何登记写入里
    va = 0x4327C6B8
    off = va - VA_BASE
    bundle = _one_window_bundle(tmp_path, va, 8, "menu row patch")
    base = bytearray(off + 0x100)
    image = bytearray(base)
    image[off + 2] = 5
    entry = Entry("range:0x4327C6B8-0x4327C6C0", ["z8aio/identity", "z8ext"], "R4", "")
    # 条目区间因为这一个字节才与底座不同，区间不放行，窗口审计报出这个字节
    reconciled = reconciled_ranges(image, base, [entry], [])
    assert reconciled == set()
    with pytest.raises(RuntimeError, match="0x4327c6ba"):
        assert_nfp_windows(image, base, reconciled, bundle)
    # 字节在登记写入里：区间放行，窗口按对账处置通过
    write = Write(off + 2, bytes([0]), bytes([5]), "z8aio/identity", "patch")
    reconciled = reconciled_ranges(image, base, [entry], [write])
    assert reconciled == {range(off, off + 8)}
    assert assert_nfp_windows(image, base, reconciled, bundle)["sanctioned_overlap_windows"] == 1


@pytest.fixture(scope="module")
def composite(shared_compose):
    return shared_compose["result"], shared_compose["main"]


@pytest.mark.slow
def test_compose_reports_the_two_audits(composite):
    """确认 report.json 写入的是两个审计函数对这份镜像的返回值（写入与回读一致）。

    只按镜像独立复算并与 report.json 整体比对，不写死写入条数。
    """
    from z8aio import z8ext_base
    from z8aio.compose import REPO_ROOT

    result, image = composite
    report = json.loads(result.report.read_text())
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")
    registered = [w for writes in result.applied.values() for w in writes]
    reconciled = reconciled_ranges(image, base, entries, registered)
    assert len(reconciled) > 0
    assert report["schema"] == "z8aio-compose/v3"
    assert report["base_integrity"] == assert_base_integrity(image, base, registered, reconciled)
    assert report["nfp_windows"] == assert_nfp_windows(image, base, reconciled)


@pytest.mark.release
def test_audit_counts_match_the_pinned_facts(composite):
    """发布档对账：report.json 的内部计数一致，NFP 窗口数等于 NikonFirmwarePatch bundle 的固定事实。

    写入条数只有身份五处；镜像与底座等长，不同的字节都在底座长度内。
    """
    from z8aio import z8ext_base
    from z8aio.compose import MAIN_STOCK_LEN, REPO_ROOT

    result, image = composite
    report = json.loads(result.report.read_text())
    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")
    registered = [w for writes in result.applied.values() for w in writes]
    reconciled = reconciled_ranges(image, base, entries, registered)
    bi = report["base_integrity"]
    assert bi["bytes_compared"] == len(image) == MAIN_STOCK_LEN
    assert bi["base_len"] == len(base)
    assert bi["bytes_beyond_base"] == 0
    assert bi["bytes_differing"] == bi["bytes_differing_in_base"]
    assert bi["bytes_differing_beyond_base"] == 0
    assert bi["bytes_differing_in_base"] > 0
    assert bi["writes"] == len(registered) == 5
    assert bi["reconciled_ranges"] == len(reconciled)
    assert bi["stray_bytes"] == 0
    assert bi["first_stray_va"] is None
    nfp = report["nfp_windows"]
    assert nfp["windows_checked"] == 2027
    assert nfp["bytes_compared"] == 2_225_932
    assert nfp["apply_windows"] == 1576
    assert nfp["revert_windows"] == 451
    assert nfp["flagged_windows"] == 0
    # 身份位不在任何 NFP 窗口里：没有需要放行的交叠窗口
    assert nfp["sanctioned_overlap_windows"] == 0
    assert nfp["sanctioned"] == []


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


def _flip_after_identity(monkeypatch, offset):
    """让身份终写之后再翻一个字节：offset 是文件偏移。返回替换后的 stamp_identity。"""
    import z8aio.compose as compose_module

    real_stamp = compose_module.stamp_identity

    def stamp_and_flip(image, version):
        build_id = real_stamp(image, version=version)
        image[offset] ^= 0xFF
        return build_id

    monkeypatch.setattr(compose_module, "stamp_identity", stamp_and_flip)


@pytest.mark.slow
@pytest.mark.parametrize(
    "va",
    [0x401A0004, 0x4032E134, 0x40F3E78C],
    ids=["ext menu bank", "chain continuation", "N-RAW hook site"],
)
def test_compose_rejects_the_bytes_the_reviewer_flipped(tmp_path, monkeypatch, va):
    """身份终写之后翻动的三个字节都不在登记写入里：合成失败，消息带这个字节的 VA。"""
    import z8aio.compose as compose_module

    _flip_after_identity(monkeypatch, va - VA_BASE)
    out = tmp_path / "aio"
    with pytest.raises(RuntimeError, match=hex(va).removeprefix("0x")) as rejected:
        compose_module.compose(out_dir=out)
    assert hex(va) in str(rejected.value)
    assert not out.exists()


@pytest.mark.slow
def test_compose_rejects_a_stray_byte_inside_an_nfp_window(tmp_path, monkeypatch):
    """0x402CE18C 是 NFP 的应用窗口（log: 402CE18C），不在任何登记写入里。

    合成失败，消息带它的 VA。底座完整性审计排在 NFP 窗口审计前面，先报出它。
    """
    import z8aio.compose as compose_module

    _flip_after_identity(monkeypatch, 0x402CE18C - VA_BASE)
    out = tmp_path / "aio"
    with pytest.raises(RuntimeError, match="0x402ce18c") as rejected:
        compose_module.compose(out_dir=out)
    assert "NFP window" not in str(rejected.value)
    assert not out.exists()