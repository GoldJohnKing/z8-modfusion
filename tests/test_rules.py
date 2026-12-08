"""对账表与规则引擎测试。"""

import json
from pathlib import Path

import pytest

from z8aio.rules import (
    R2_CHAIN,
    R4_SINGLE_WRITER,
    Entry,
    UncoveredConflict,
    SingleWriterError,
    assert_coverage,
    assert_single_writer,
    conflict_intervals,
    identity_whitelist,
    load_rules,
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
        assert_coverage(entries + [_entry("va:0x4032E130")], conflicts)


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
    assert "va:0x401680E8" in sites
    assert "id:3137" in sites
    assert any(e.site.startswith("range:0x401A0000") for e in entries)
    # 身份三处（0xEB29FC 12 字节族 / 0x14EAA90 / 0x44F64954，compose 审计放宽为
    # range: 键以覆盖整族）+ Build ID 位点
    for site in (
        "range:0x410129FC-0x41012A08",
        "range:0x4164AA90-0x4164AA99",
        "range:0x44F64954-0x44F6495D",
        "range:0x401FE060-0x401FE064",
    ):
        assert site in sites
    # 每条的 rule 合法
    from z8aio.rules import VALID_RULES

    assert all(e.rule in VALID_RULES for e in entries)
    # JSON 可序列化回写（round-trip）
    data = json.loads(path.read_text())
    assert data["schema"].startswith("z8aio-reconciliation/")
