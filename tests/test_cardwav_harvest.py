"""card-wav v0.1.1 层收取测试（真实上游构建，标 slow）。"""

import struct

import pytest

from z8aio.harvest.cardwav import harvest_cardwav
from z8aio.writeset import Write

VA_BASE = 0x40160000

KNOWN_HOOK_VAS = [
    0x40E3133C, 0x40D23C4C, 0x40F9C5CC, 0x40F9CDA0, 0x40F9CC64,
    0x40F9CFA4, 0x40F9D00C, 0x40E35420, 0x40E35590,
    0x4032E130,
]


@pytest.mark.slow
def test_cardwav_output_package_length():
    layer = harvest_cardwav()
    assert layer.output_package.stat().st_size == 99_099_685


@pytest.mark.slow
def test_cardwav_in_main_covers_known_hooks():
    layer = harvest_cardwav()
    offsets = {w.offset for w in layer.in_main}
    for va in KNOWN_HOOK_VAS:
        assert (va - VA_BASE) in offsets, f"missing hook write at VA {hex(va)}"


@pytest.mark.slow
def test_cardwav_bss_site_adds_8192():
    layer = harvest_cardwav()
    bss: Write = layer.bss_site
    assert bss.offset == 0x401680E8 - VA_BASE
    old_v = struct.unpack_from("<Q", bss.old, 0)[0]
    new_v = struct.unpack_from("<Q", bss.new, 0)[0]
    assert new_v - old_v == 8192


@pytest.mark.slow
def test_cardwav_appended_layout_tables_then_unit():
    layer = harvest_cardwav()
    assert len(layer.appended) == 2
    tables, unit = layer.appended
    assert all(w.old == b"" for w in layer.appended)
    # 表区紧跟 MAIN 之后（3 字节对齐衬）
    assert tables.offset == 81_807_709 + 3
    assert layer.appended_pad == 3
    assert tables.tag == "appended-tables"
    # 代码单元在 VA 0x44F6C000（文件偏移 0x4E0C000，约 19.6 KB）
    assert unit.offset == 0x44F6C000 - VA_BASE
    assert unit.tag == "appended-unit"
    assert 15_000 < len(unit.new) < 25_000
    # 单元前的衬垫为纯零
    tail_pad = layer.grown_main[tables.end : unit.offset]
    assert tail_pad == b"\x00" * len(tail_pad)
    assert layer.manifest


@pytest.mark.slow
def test_cardwav_upstream_verify_passes():
    from z8aio import env, fixtures

    out = layer_pkg = harvest_cardwav().output_package
    env.run_tool(
        [
            "python3",
            "-m",
            "z8cardwav",
            "verify",
            str(fixtures.STOCK_PACKAGE),
            str(out),
            "--llvm-bin",
            str(env.REPO_ROOT / "tools" / "llvm-19.1.7" / "bin"),
        ],
        cwd=env.REPO_ROOT / "refs" / "z8-card-wav",
    )
