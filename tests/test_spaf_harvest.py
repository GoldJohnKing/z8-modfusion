"""spaf v36-lite 层收取测试。

重组对拍需要真实 stock MAIN 与上游参考构建（分钟级以内，标 slow）。
"""

import hashlib

import pytest

from z8aio.harvest.spaf import SPAF_TARGET_SHA, UnitPlacement, harvest_spaf

VA_BASE = 0x40160000


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def test_spaf_counts_and_shared_site_value():
    layer = harvest_spaf()
    assert len(layer.patches) == 26
    assert len(layer.spans) == 39
    assert len(layer.hooks) == 33
    span130 = [w for w in layer.spans if w.offset == 0x4032E130 - VA_BASE]
    hook130 = [w for w in layer.hooks if w.offset == 0x4032E130 - VA_BASE]
    assert span130 and hook130
    assert span130[0].new.hex() == "c4c7f917"
    assert hook130[0].new.hex() == "c4c7f917"


def test_spaf_units_placements():
    layer = harvest_spaf()
    core: UnitPlacement = layer.units["core"]
    arena: UnitPlacement = layer.units["arena"]
    assert (core.file_offset, core.va, len(core.data)) == (0x40000, 0x401A0000, 1552)
    assert _sha(core.data) == "bddb329f746446e61e3641ee7162b5a212a568dddd4689164915db937c4f247a"
    assert (arena.file_offset, arena.va, len(arena.data)) == (0x84000, 0x401E4000, 7600)


def test_spaf_identity_sites_subset():
    layer = harvest_spaf()
    names = {w.tag for w in layer.identity_sites}
    assert names == {"public_version", "identity_runtime", "identity_trailer"}
    assert all(w in layer.patches for w in layer.identity_sites)
    # 已知运行时身份位点（VA 0x4164AA90 → 文件偏移 0x14EAA90）
    rt = [w for w in layer.identity_sites if w.tag == "identity_runtime"]
    assert rt[0].offset == 0x14EAA90


@pytest.mark.slow
def test_spaf_recompose_matches_upstream(tmp_path):
    from z8aio import env, fixtures

    layer = harvest_spaf()
    stock = fixtures.ensure_stock_main().read_bytes()
    img = bytearray(stock)
    layer.apply_to(img)
    ours = bytes(img)
    assert _sha(ours) == SPAF_TARGET_SHA
    # 上游参考构建对拍
    out = tmp_path / "z8-af0447-fenestra-v36lite.main"
    env.run_tool(
        [
            "python3",
            "tools/build_v36lite.py",
            "--stock-main",
            str(fixtures.ensure_stock_main()),
            "--out",
            str(out),
        ],
        cwd=env.REPO_ROOT / "refs" / "z8-single-point-subject-detection",
    )
    ref = out.read_bytes()
    assert ours == ref
