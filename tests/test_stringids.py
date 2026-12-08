"""3137 全触点枚举与 id 迁移测试（真实数据）。"""

import pytest

from z8aio.audit.stringids import (
    choose_free_id,
    enumerate_id_touchpoints,
    migrate_id,
)
from z8aio.base import reproduce_base
from z8aio.harvest.nfp import harvest_nfp
from z8aio.harvest.spaf import harvest_spaf

VA_BASE = 0x40160000

# 探索扫描钉死的事实（2026-12-08）：
# core: cmp w1,#0xc41 @0x401A04D8（imm12）+ 字面量 @0x401A05CC（word32）
# spans: #27 两处、#29 四处（word32，菜单行/页表标题 id 引用）
EXPECTED_TOUCHPOINTS = {
    ("core", 0x401A04D8 - VA_BASE, "cmp-imm12"),
    ("core", 0x401A05CC - VA_BASE, "word32"),
    ("spans", 0x311A15C, "word32"),
    ("spans", 0x311A60C, "word32"),
    ("spans", 0x393A0C4, "word32"),
    ("spans", 0x393A0CC, "word32"),
    ("spans", 0x393AE2C, "word32"),
    ("spans", 0x393AE34, "word32"),
}


@pytest.fixture(scope="module")
def spaf_layer():
    return harvest_spaf()


def test_enumerate_touchpoints_exact_set(spaf_layer):
    tps = enumerate_id_touchpoints(spaf_layer, target_id=3137)
    got = {(tp.where, tp.offset, tp.encoding) for tp in tps}
    assert got == EXPECTED_TOUCHPOINTS


@pytest.mark.slow
def test_choose_free_id_avoids_semantic_claims_and_matches_positions():
    """3255（0xCB7）：fenestra 区间声明之外，且值出现位置与原厂全等。"""
    from z8aio import fixtures
    from z8aio.harvest.cardwav import harvest_cardwav

    stock = fixtures.ensure_stock_main().read_bytes()
    base = reproduce_base().main.read_bytes()
    nfp = harvest_nfp().nfp_main
    cw = harvest_cardwav().grown_main[: len(stock)]
    assert choose_free_id(base, {"stock": stock, "nfp": nfp, "cardwav": cw}) == 3255


@pytest.mark.slow
def test_migrate_id_invariants(spaf_layer):
    tps = enumerate_id_touchpoints(spaf_layer, target_id=3137)
    migrated = migrate_id(spaf_layer, old=3137, new=3255, touchpoints=tps)
    # 重扫：旧 id 零命中，新 id 命中数与触点数相等
    assert enumerate_id_touchpoints(migrated, target_id=3137) == []
    assert len(enumerate_id_touchpoints(migrated, target_id=3255)) == len(tps)
    # 重组对比：除触点 4 字节窗外逐字节一致
    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    before = bytearray(stock)
    after = bytearray(stock)
    spaf_layer.apply_to(before)
    migrated.apply_to(after)
    tp_offsets = {tp.offset for tp in tps}
    diff = [
        i
        for i in range(len(before))
        if before[i] != after[i]
    ]
    diff_windows = {i - (i % 4) if False else i for i in diff}
    # 每个差异字节必须落在某触点的 4 字节窗内
    for i in diff:
        assert any(tp.offset <= i < tp.offset + 4 for tp in tps), hex(i)
    # 每个触点窗内必须有差异
    for tp in tps:
        assert before[tp.offset : tp.offset + 4] != after[tp.offset : tp.offset + 4]
    assert diff  # 非空
