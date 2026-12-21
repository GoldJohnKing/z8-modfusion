"""对账表与规则引擎测试。"""

import json
import struct
from pathlib import Path

import pytest

from z8aio.rules import (
    R2_CHAIN,
    Entry,
    SingleWriterError,
    UncoveredConflict,
    assert_coverage,
    assert_single_writer,
    conflict_intervals,
    conflict_spans,
    identity_whitelist,
    load_rules,
    parse_site,
)
from z8aio.writeset import Write

VA_BASE = 0x40160000


def _entry(site: str, rule: str = R2_CHAIN, parties=("fenestra", "spaf", "cardwav")) -> Entry:
    return Entry(site=site, parties=list(parties), rule=rule, action="test", expected={})


def test_coverage_missing_conflict_is_named():
    entries = [_entry("va:0x4032E130")]
    conflicts = [
        (0x4032E130 - VA_BASE, 0x4032E134 - VA_BASE),
        (0x401A0500 - VA_BASE, 0x401A0600 - VA_BASE),
    ]
    with pytest.raises(UncoveredConflict) as ei:
        assert_coverage(entries, conflicts)
    assert "0x401a0500" in str(ei.value).lower()


def test_coverage_exactly_one_entry_per_conflict():
    entries = [_entry("va:0x4032E130"), _entry("range:0x401A0000-0x401E6000")]
    conflicts = [(0x4032E130 - VA_BASE, 0x4032E134 - VA_BASE)]
    assert_coverage(entries, conflicts)  # 唯一覆盖：通过
    dup = entries + [_entry("va:0x4032E130")]
    with pytest.raises(UncoveredConflict):
        assert_coverage(dup, conflicts)


def test_conflict_intervals_flattens_pairs():
    a = Write(0x10, b"\x00" * 4, b"\x11" * 4, "a", "t")
    b = Write(0x12, b"\x00" * 4, b"\x22" * 4, "b", "t")
    out = conflict_intervals({("a", "b"): [(a, b)]})
    assert out == [(0x12, 0x14)]


def test_single_writer_rejects_double_owner_outside_whitelist():
    with pytest.raises(SingleWriterError) as ei:
        assert_single_writer({0x100: {"a", "b"}, 0x101: {"a"}})
    assert "0x100" in str(ei.value)
    assert_single_writer({0x100: {"a"}, 0x101: {"a"}})  # 单写者：通过


def test_single_writer_whitelist_allows_identity_overlap():
    wl = identity_whitelist()
    owners = {off: {"fenestra", "spaf", "cardwav"} for off, _ in wl}
    assert_single_writer(owners)  # 身份位点多写者合法（R4 单写者终写）


def test_load_real_rules_table():
    path = Path("rules/reconciliation.json")
    entries = load_rules(path)
    assert entries, "reconciliation table empty"
    sites = {e.site for e in entries}
    assert "va:0x4032E130" in sites
    assert "range:0x401680E8-0x401680F0" in sites
    chain_entry = next(e for e in entries if e.site == "va:0x4032E130")
    assert "z8aio/chain" in chain_entry.parties
    assert chain_entry.expected["z8ext_word"] == "17faffd0"
    assert "id:3137" in sites
    assert any(e.site.startswith("range:0x401A0000") for e in entries)
    # 身份三处（0xEB29FC 12 字节族 / 0x14EAA90 / 0x44F64954，compose 审计放宽为
    # range: 键以覆盖整族）+ Build ID 位点
    for site in (
        "range:0x410129FC-0x41012A08",
        "range:0x4164AA90-0x4164AA99",
        "range:0x44F64954-0x44F6495D",
        "range:0x401FE060-0x401FE064",
        # z8-extended 底座（D23）：拷贝终点位点、可执行映射记录、横幅、Language35 目录项
        "va:0x41184D8C",
        "range:0x44F16050-0x44F16070",
        "range:0x44F74FF3-0x44F75000",
        "range:0x4327C6B8-0x4327C6C0",
    ):
        assert site in sites
    # 每条的 rule 合法
    from z8aio.rules import VALID_RULES

    assert all(e.rule in VALID_RULES for e in entries)
    # JSON 可序列化回写（round-trip）
    data = json.loads(path.read_text())
    assert data["schema"].startswith("z8aio-reconciliation/")


def test_dropped_passthrough_hooks_row_and_banner_parties():
    """裁定 R54（设计 4.7）：对账表登记 spaf 被剔除的 32 个直通桩钩子；横幅条的当事方里没有 card-wav。"""
    from z8aio.menus import EXPECTED_PASSTHROUGH_COUNT, PASSTHROUGH_BASE_HOOKS

    entries = load_rules(Path("rules/reconciliation.json"))
    entry = next(e for e in entries if e.site == "id:spaf-dropped-hooks")
    assert set(entry.parties) == {"spaf", "z8ext"}
    assert entry.rule == "R4"
    expected = entry.expected
    assert expected["dropped_count"] == EXPECTED_PASSTHROUGH_COUNT == 32
    assert (expected["stock_count"], expected["base_hook_count"]) == (28, 4)
    assert len(expected["base_hooks"]) == expected["base_hook_count"]
    hooks = {int(hook["va"], 16): hook for hook in expected["base_hooks"]}
    # 4 处由底座自己的钩子占用：位点是 menus.PASSTHROUGH_BASE_HOOKS，字是「原厂字 | 底座字」
    assert set(hooks) == PASSTHROUGH_BASE_HOOKS
    for hook in hooks.values():
        # *_word 是指令字的数值，*_bytes 是同一字在内存里的小端字节序
        assert struct.pack("<I", int(hook["z8ext_word"], 16)) == bytes.fromhex(hook["z8ext_bytes"])
    # 与盘点表（docs/analysis/base-z8ext-c471-inventory.json）逐项相同：32 行，28 行 STOCK，4 行 CHANGED
    inventory = json.loads(
        Path("docs/analysis/base-z8ext-c471-inventory.json").read_text(encoding="utf-8")
    )
    rows = inventory["spaf_dropped_hooks"]
    assert len(rows) == expected["dropped_count"]
    assert sum(row["status"] == "STOCK" for row in rows) == expected["stock_count"]
    changed = [row for row in rows if row["status"] == "CHANGED"]
    assert len(changed) == expected["base_hook_count"]
    for row in changed:
        assert row["owner"] == "z8ext"
        hook = hooks[row["va"]]
        assert hook["z8ext_bytes"] == row["base_hex"]
        assert struct.pack("<I", int(hook["stock_word"], 16)) == bytes.fromhex(row["stock_hex"])
    # 横幅条：card-wav 不写横幅（合成去掉它追加区末尾的上游横幅），当事方只有身份层
    banner = next(e for e in entries if e.site == "range:0x44F74FF3-0x44F75000")
    assert "cardwav" not in banner.parties
    assert banner.parties == ["z8aio/identity"]


@pytest.mark.parametrize(
    "bad_site",
    [
        "range:0x40200000-0x401A0000",  # 逆序区间
        "range:0x401A0000-0x401A0000",  # 空区间
        "range:0x40150000-0x401A0000",  # 起点低于 VA_BASE
        "range:0x401A0000",  # 缺少上界
        "range:0x401A0000-0x401B0000-0x401C0000",  # 多于两段
        "va:0x40150000",  # 低于 VA_BASE
    ],
)
def test_parse_site_rejects_invalid_bounds(bad_site):
    with pytest.raises(ValueError):
        parse_site(bad_site)


def test_parse_site_accepts_valid_boundaries():
    assert parse_site("va:0x40160000") == (0, 4)
    assert parse_site("range:0x401680E8-0x401680F0") == (0x80E8, 0x80F0)
    assert parse_site("id:3137") == "id:3137"


def test_conflict_spans_and_assert_coverage_parties():
    a = Write(0x10, b"\x00" * 4, b"\x11" * 4, "fenestra", "t")
    b = Write(0x12, b"\x00" * 4, b"\x22" * 4, "z8aio/chain", "t")
    spans = conflict_spans({("fenestra", "z8aio/chain"): [(a, b)]})
    assert spans == [(0x12, 0x14, "fenestra", "z8aio/chain")]

    ok_entry = [_entry("range:0x40160010-0x40160018", parties=("fenestra", "z8aio/chain"))]
    assert_coverage(ok_entry, spans)

    missing_party = [_entry("range:0x40160010-0x40160018", parties=("fenestra", "spaf"))]
    with pytest.raises(UncoveredConflict, match="parties"):
        assert_coverage(missing_party, spans)
