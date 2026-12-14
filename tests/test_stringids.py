"""3137 全触点枚举与 id 迁移测试（真实数据）。"""

import struct

import pytest

from z8aio.audit.stringids import (
    FENESTRA_FIXED_ID_CLAIMS,
    FENESTRA_MODULE_TEXT_BASE,
    FENESTRA_MODULE_TEXT_STRIDE,
    MODULE_SLOT_NEVER_REQUESTED,
    NFP_ID_CLAIMS,
    R31_ID_CLAIMS,
    assert_new_ids,
    choose_free_id,
    enumerate_id_touchpoints,
    migrate_id,
    module_slot_id,
)
from z8aio.base import reproduce_base
from z8aio.chain import CARDWAV_ID_DELTA, CARDWAV_ID_LAST_EXCL
from z8aio.compose import SPAF_NEW_ID
from z8aio.harvest.nfp import harvest_nfp
from z8aio.harvest.spaf import harvest_spaf

VA_BASE = 0x40160000

# 探索扫描钉死的事实（2026-12-08 初版 8 处 → 2026-12-09 终审补全 18 处）：
# core: cmp w1,#0xc41 @0x401A04D8（imm12）+ 字面量 @0x401A05CC（word32）
# spans: #27 两处、#29 四处（word32，菜单行/页表标题 id 引用）
# AF blob（终审发现）：10 条 cmp（8 条 id==0xC41→0x70F 换串桩 +
# 0x40F41240 计数桩 + 0x40F41254 区间检查旁路桩），imm12 编码
# 已知非触点：blob 内 add w0,w8,#0xc41 @0x40F3F6C4 = 常量 0x06001100+0xC41
# 低位拼装（邻位 0xC3F..0xC42 连续族），cmp 族过滤天然排除
EXPECTED_TOUCHPOINTS = {
    ("core", 0x401A04D8 - VA_BASE, "cmp-imm12"),
    ("core", 0x401A05CC - VA_BASE, "word32"),
    ("spans", 0x311A15C, "word32"),
    ("spans", 0x311A60C, "word32"),
    ("spans", 0x393A0C4, "word32"),
    ("spans", 0x393A0CC, "word32"),
    ("spans", 0x393AE2C, "word32"),
    ("spans", 0x393AE34, "word32"),
    ("spans", 0xDE1240, "cmp-imm12"),
    ("spans", 0xDE1254, "cmp-imm12"),
    ("spans", 0xDE1294, "cmp-imm12"),
    ("spans", 0xDE12A8, "cmp-imm12"),
    ("spans", 0xDE12BC, "cmp-imm12"),
    ("spans", 0xDE12D0, "cmp-imm12"),
    ("spans", 0xDE12E4, "cmp-imm12"),
    ("spans", 0xDE12F8, "cmp-imm12"),
    ("spans", 0xDE130C, "cmp-imm12"),
    ("spans", 0xDE1320, "cmp-imm12"),
}


@pytest.fixture(scope="module")
def spaf_layer():
    return harvest_spaf()


def test_enumerate_touchpoints_exact_set(spaf_layer):
    tps = enumerate_id_touchpoints(spaf_layer, target_id=3137)
    got = {(tp.where, tp.offset, tp.encoding) for tp in tps}
    assert got == EXPECTED_TOUCHPOINTS


def test_fixed_string_range_is_26_ids():
    """fenestra 固定串是 26 个 id：0xC52 到 0xC6B（源码 TEXT 到 TEXT+25）。
    该规则源自 r17 底座历史地址 0x401FF140 起的 `sub w8,w1,#0xc52; ccmp w8,#0x19; b.hi`
    判定（0xC6B 在内），r31 底座保守保留此约束。"""
    assert FENESTRA_FIXED_ID_CLAIMS == [(0xC52, 0xC6C), (0xC6C, 0xCB6)]
    class_off = 0x4E04B40
    img = bytearray(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="fixed/management"):
        assert_new_ids(img, 0xC6B, range(0xFAE, 0xFC3), class_off)


def test_module_slot_layout():
    """fenestra 模块页：基址 0xCB6，每页 76 个 id；序号 75 界面从不请求。"""
    assert FENESTRA_MODULE_TEXT_BASE == 0xCB6
    assert FENESTRA_MODULE_TEXT_STRIDE == 76
    assert MODULE_SLOT_NEVER_REQUESTED == 75
    assert module_slot_id(0, 1) == 0xCB7  # 旧取值：第 0 页第 2 个控件的标签，界面会请求
    assert module_slot_id(9, 75) == 0xFAD
    assert module_slot_id(10, 0) == 0xFAE
    assert module_slot_id(10, 20) == 0xFC2 == CARDWAV_ID_LAST_EXCL - 1 + CARDWAV_ID_DELTA


@pytest.mark.slow
def test_choose_free_id_is_unrequested_module_slot():
    """spaf 标题 id：模块页序号 75 里不超过 0xFFF、值出现位置与原厂全等的最高 id。"""
    from z8aio import fixtures
    from z8aio.audit.stringids import _word32_positions
    from z8aio.harvest.cardwav import harvest_cardwav

    stock = fixtures.ensure_stock_main().read_bytes()
    base = reproduce_base().main.read_bytes()
    nfp = harvest_nfp().nfp_main
    cw = harvest_cardwav().grown_main[: len(stock)]
    others = {"stock": stock, "nfp": nfp, "cardwav": cw}
    chosen = choose_free_id(base, others)
    assert chosen == SPAF_NEW_ID == 0xFAD
    assert chosen <= 0xFFF
    assert (chosen - FENESTRA_MODULE_TEXT_BASE) % FENESTRA_MODULE_TEXT_STRIDE == 75
    # 更高的序号 75 候选是第 10 页的 0xFF9：4 字节出现位置在各镜像间不一致，不可用
    higher = module_slot_id(10, 75)
    assert higher == 0xFF9
    ref = set(_word32_positions(stock, higher))
    assert any(set(_word32_positions(img, higher)) != ref for img in (base, nfp, cw))
    # 选定值的 4 字节出现位置在四个参照镜像与底座里完全一致
    ref = set(_word32_positions(stock, chosen))
    assert set(_word32_positions(base, chosen)) == ref
    for img in others.values():
        assert set(_word32_positions(img, chosen)) == ref


class _FakeImage:
    """合成镜像的最小替身：只有分类表副本区需要可读。"""

    def __init__(self, size, nonzero_at=()):
        self.data = bytearray(size)
        for off in nonzero_at:
            self.data[off] = 1


def test_assert_new_ids_accepts_the_chosen_ids():
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    ids = range(CARDWAV_ID_DELTA + 0xC54, CARDWAV_ID_DELTA + CARDWAV_ID_LAST_EXCL)
    assert_new_ids(img.data, SPAF_NEW_ID, ids, class_off)


@pytest.mark.parametrize(
    "spaf_id,cw_ids,nonzero,reason",
    [
        (0xCB7, range(0xFAE, 0xFC3), (), "slot"),  # 第 0 页序号 1：界面会请求
        (0x1000, range(0xFAE, 0xFC3), (), "12-bit"),  # 超过 12 位立即数
        (0xFAD, range(0xF57, 0xF6C), (), "page"),  # 21 个 id 跨第 8、9 页
        (0xFAD, range(0xFA0, 0xFB5), (), "spaf id"),  # 区间把 spaf 的 id 也包了进去
        (0xFAD, range(0xF62, 0xF77), (), "page"),  # 全在第 9 页（序号须不小于 10 页）
        (0xFAD, range(0xFAE, 0xFC3), (0x4E04B40 + 0xFAD,), "class"),  # 分类字节非零
    ],
)
def test_assert_new_ids_rejects(spaf_id, cw_ids, nonzero, reason):
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000, nonzero)
    with pytest.raises(RuntimeError, match=reason):
        assert_new_ids(img.data, spaf_id, cw_ids, class_off)


@pytest.mark.slow
def test_migrate_id_invariants(spaf_layer):
    tps = enumerate_id_touchpoints(spaf_layer, target_id=3137)
    migrated = migrate_id(spaf_layer, old=3137, new=SPAF_NEW_ID, touchpoints=tps)
    # 重扫：旧 id 零命中，新 id 命中数与触点数相等
    assert enumerate_id_touchpoints(migrated, target_id=3137) == []
    assert len(enumerate_id_touchpoints(migrated, target_id=SPAF_NEW_ID)) == len(tps)
    # 重组对比：除触点 4 字节窗外逐字节一致
    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    before = bytearray(stock)
    after = bytearray(stock)
    spaf_layer.apply_to(before)
    migrated.apply_to(after)
    diff = [
        i
        for i in range(len(before))
        if before[i] != after[i]
    ]
    # 每个差异字节必须落在某触点的 4 字节窗内
    for i in diff:
        assert any(tp.offset <= i < tp.offset + 4 for tp in tps), hex(i)
    # 每个触点窗内必须有差异
    for tp in tps:
        assert before[tp.offset : tp.offset + 4] != after[tp.offset : tp.offset + 4]
    assert diff  # 非空
    # 分类器的比较指令与字面量池都是新 id
    core = migrated.units["core"].data
    cmp_word = struct.unpack_from("<I", core, 0x4D8)[0]
    assert (cmp_word >> 10) & 0xFFF == SPAF_NEW_ID and cmp_word >> 24 == 0x71
    assert struct.unpack_from("<I", core, 0x5CC)[0] == SPAF_NEW_ID


def test_nfp_and_r31_id_claims_constants():
    """NFP_ID_CLAIMS 覆盖全部 113 个 id（0xC41..0xCB1）；R31_ID_CLAIMS 声明 r31 保留区间。"""
    assert NFP_ID_CLAIMS == [(0xC41, 0xCB2)]
    assert R31_ID_CLAIMS == [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]


@pytest.mark.parametrize("nfp_id", [0xC52, 0xC80, 0xCB1])
def test_assert_new_ids_rejects_nfp_upper_range(nfp_id, monkeypatch):
    """落入 0xC52..0xCB1 的 ID 即使不含 Fenestra 固定串区间，也按 NFP 区间拒绝。"""
    import z8aio.audit.stringids as sids

    monkeypatch.setattr(sids, "FENESTRA_FIXED_ID_CLAIMS", [])
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="NFP"):
        assert_new_ids(img.data, nfp_id, range(0xFAE, 0xFC3), class_off)


@pytest.mark.parametrize("r31_id", [0x1F40, 0x1F4A, 0x1F50, 0x1F6F])
def test_assert_new_ids_rejects_r31_reserved_before_12bit(r31_id):
    """R31_ID_CLAIMS 冲突检查必须先于 v > ID_MAX 执行，不被 12-bit 报错抢先截走。"""
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="r31") as ei:
        assert_new_ids(img.data, r31_id, range(0xFAE, 0xFC3), class_off)
    assert "12-bit" not in str(ei.value)

    # 放在 cardwav_ids 中同样先命中 r31 保留区间报错
    with pytest.raises(RuntimeError, match="r31") as ei2:
        assert_new_ids(img.data, 0xFAD, range(r31_id, r31_id + 1), class_off)
    assert "12-bit" not in str(ei2.value)


@pytest.mark.parametrize("outside_r31_id", [0x1F4B, 0x1F4F, 0x1F70])
def test_assert_new_ids_gap_outside_r31_hits_12bit(outside_r31_id):
    """不在 R31_ID_CLAIMS 内且大于 0xFFF 的值走 12-bit 报错。"""
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="12-bit"):
        assert_new_ids(img.data, outside_r31_id, range(0xFAE, 0xFC3), class_off)


def test_assert_new_ids_rejects_r31_class_table_overflow():
    """class_table_off + 0x1F70 > 0x4E0C000 时抛 RuntimeError；正好等于边界允许通过。"""
    bad_class_off = 0x4E0C000 - 0x1F70 + 1
    img_bad = _FakeImage(bad_class_off + 0x2000)
    with pytest.raises(RuntimeError, match="0x4e0c000"):
        assert_new_ids(img_bad.data, SPAF_NEW_ID, range(0xFAE, 0xFC3), bad_class_off)

    exact_class_off = 0x4E0C000 - 0x1F70
    img_ok = _FakeImage(exact_class_off + 0x2000)
    assert_new_ids(img_ok.data, SPAF_NEW_ID, range(0xFAE, 0xFC3), exact_class_off)


@pytest.mark.parametrize("bad_id", [0x1F40, 0x1F55, 0x1F6F])
def test_assert_new_ids_rejects_nonzero_r31_class_table_zone(bad_id):
    """[class_table_off + 0x1F40 : class_table_off + 0x1F70] 任一字节非零即抛 RuntimeError。"""
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000, nonzero_at=(class_off + bad_id,))
    with pytest.raises(RuntimeError, match="r31"):
        assert_new_ids(img.data, SPAF_NEW_ID, range(0xFAE, 0xFC3), class_off)


@pytest.mark.parametrize("bad_spaf_id", [-15, -1])
def test_assert_new_ids_rejects_negative_ids(bad_spaf_id):
    """负数 spaf_id 或负数 card-wav id 必须立即拒绝，不得回绕下标。"""
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="non-negative"):
        assert_new_ids(img.data, bad_spaf_id, range(0xFAE, 0xFC3), class_off)


@pytest.mark.parametrize("stock_slot75_id", [0x3D, 0xC1D])
def test_assert_new_ids_rejects_negative_module_page(stock_slot75_id):
    """落于原厂区间（page < 0）即使满足 slot == 75 也必须拒绝。"""
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="module page"):
        assert_new_ids(img.data, stock_slot75_id, range(0xFAE, 0xFC3), class_off)


def test_assert_new_ids_rejects_negative_class_table_off():
    """负 class_table_off 必须拒绝。"""
    img = _FakeImage(0x4000)
    with pytest.raises(RuntimeError, match="non-negative"):
        assert_new_ids(img.data, SPAF_NEW_ID, range(0xFAE, 0xFC3), -0x10)


def test_assert_new_ids_expected_cardwav_count():
    """传入 expected_cardwav_count=21 时拒绝单元素区间并接受 21 元素区间。"""
    class_off = 0x4E04B40
    img = _FakeImage(class_off + 0x2000)
    with pytest.raises(RuntimeError, match="expected 21"):
        assert_new_ids(img.data, SPAF_NEW_ID, range(0xFAE, 0xFAF), class_off, expected_cardwav_count=21)
    assert_new_ids(img.data, SPAF_NEW_ID, range(0xFAE, 0xFC3), class_off, expected_cardwav_count=21)
