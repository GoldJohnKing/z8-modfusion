"""NFP v0.5.1 层收取与底座等价审计测试（真实构建，标 slow）。"""

import pytest

from z8aio.base import reproduce_base
from z8aio.harvest.nfp import NFP_PARITY_DOC, NFP_REF_PACKAGE_SHA, harvest_nfp, parity_audit
from z8aio.writeset import diff_images

VA_BASE = 0x40160000


@pytest.fixture(scope="module")
def nfp_layer():
    return harvest_nfp()


@pytest.fixture(scope="module")
def base_main():
    return reproduce_base().main.read_bytes()


@pytest.fixture(scope="module")
def stock_main():
    from z8aio import fixtures

    return fixtures.ensure_stock_main().read_bytes()


@pytest.mark.slow
def test_nfp_reference_build_sha(nfp_layer):
    assert nfp_layer.output_package_sha == NFP_REF_PACKAGE_SHA


@pytest.mark.slow
def test_nfp_writes_contain_known_sites(nfp_layer):
    offsets = {w.offset for w in nfp_layer.writes}
    # 位点取自 v0.5.1 冻结配方本体（resources/combinations.json）：
    # pre-capture hook/data 0xd43638 与 log: 402CE18C bl lg_va_cmp_a
    assert (0x40EA3638 - VA_BASE) in offsets
    assert (0x402CE18C - VA_BASE) in offsets


@pytest.mark.slow
def test_nfp_recipe_attributed(nfp_layer):
    assert len(nfp_layer.recipe_patches) > 1000
    assert nfp_layer.feature_groups  # 组映射非空
    all_tags = {t for tags in nfp_layer.feature_groups.values() for t in tags}
    assert {"photo-areas", "opengate-nraw", "pre-capture hook/data 0x704938"} <= all_tags or {
        "photo-areas", "opengate-nraw"
    } <= all_tags


@pytest.mark.slow
def test_nfp_parity_against_base(nfp_layer, base_main, stock_main, tmp_path):
    base_ws = diff_images(stock_main, base_main, owner="fenestra")
    report = parity_audit(nfp_layer, base_main, base_ws)
    # 真缺口必须逐条有判定记录（写入临时文档复核；不覆盖版本化文档）
    doc = report.write_doc(tmp_path / "nfp-parity.md")
    assert doc.is_file()
    text = doc.read_text()
    for entry in report.uncovered:
        assert entry["offset"] in text, f"uncovered site lacks judgment: {entry}"
    assert report.total > 1000
    assert report.covered_count == 1312
    assert len(report.nfp_noop) == 11
    assert report.uncovered == []
    # 覆盖内的字节分歧如实计数；底座内嵌的是 v0.5.1 的重定位包（README assets/nfp_v050）
    assert report.diverging_count == 275
    assert "重定位" in text
    assert "不是 v0.5.1" not in text
    assert "位覆盖≠字节等价" in text
