"""menu 位点与 32 钩直通桩处置测试（r31 底座实测 + unicorn 执行断言）。

r31（No-Fenestra Pure EL1）不再挂钩 0x403DB694（menu_page）与 0x403AF53C
（menu_navigate），两处与原厂逐字节一致。spaf 的 33 个钩子里仅 0x4032E130
承担功能，其余 32 个均为 Fenestra-lite 残留直通桩，在合成第 1 步由
drop_passthrough_hooks 精确剔除。
"""

import dataclasses
import struct

import pytest
from test_chain import _build_pipeline

from z8aio.harvest.spaf import UnitPlacement
from z8aio.menus import (
    ASSET_RANGES,
    EXPECTED_PASSTHROUGH_COUNT,
    KEEP_HOOK_SITE,
    MENU_NAV_SITE,
    MENU_PAGE_SITE,
    PASSTHROUGH_STUB_SIGNATURES,
    STOCK_BODY_WINDOW,
    derive_menu_dispositions,
    drop_passthrough_hooks,
)
from z8aio.writeset import Write, diff_images

VA_BASE = 0x40160000
PAGE_TABLE = 0xA032B50C8
NAV_STOCK_CONT = 0x403AF54C  # stock navigate 本体首指令（序言后）


@pytest.fixture(scope="module")
def pipeline():
    return _build_pipeline()


@pytest.fixture(scope="module")
def disposed(pipeline):
    disp = derive_menu_dispositions(
        pipeline["base"], pipeline["stock"], pipeline["spaf"]
    )
    layer, dropped = drop_passthrough_hooks(pipeline["spaf"], disp)
    return {"disp": disp, "layer": layer, "dropped": dropped}


def _partial_compose(pipeline, layer):
    """菜单视角部分合成：base + spaf 直落写入（前像匹配过滤）+ 单元落位。"""
    image = bytearray(pipeline["base"])
    for w in layer.spans:
        if bytes(image[w.offset : w.offset + len(w.new)]) == w.old:
            image[w.offset : w.offset + len(w.new)] = w.new
    for w in layer.hooks:
        if bytes(image[w.offset : w.offset + len(w.new)]) == w.old:
            image[w.offset : w.offset + len(w.new)] = w.new
    for w in layer.patches:
        if w.tag in ("public_version", "identity_runtime", "identity_trailer"):
            continue  # R4 身份：identity.py 终写
        if bytes(image[w.offset : w.offset + len(w.new)]) == w.old:
            image[w.offset : w.offset + len(w.new)] = w.new
    grown = max(u.file_offset + len(u.data) for u in layer.units.values())
    if len(image) < grown:
        image.extend(b"\x00" * (grown - len(image)))
    for name in ("core", "arena"):
        u = layer.units[name]
        image[u.file_offset : u.file_offset + len(u.data)] = u.data
    return bytes(image)


@pytest.fixture(scope="module")
def composed(pipeline, disposed):
    return _partial_compose(pipeline, disposed["layer"])


def test_base_menu_sites_match_stock(pipeline, disposed):
    """r31 底座 0x403DB694 起 16 指令（64 B）与 0x403AF53C 起 0x2000 B 与原厂逐字节一致。"""
    base, stock = pipeline["base"], pipeline["stock"]
    page_lo = MENU_PAGE_SITE - VA_BASE
    assert base[page_lo : page_lo + 64] == stock[page_lo : page_lo + 64]
    nav_lo = MENU_NAV_SITE - VA_BASE
    assert base[nav_lo : nav_lo + STOCK_BODY_WINDOW] == stock[nav_lo : nav_lo + STOCK_BODY_WINDOW]
    ev = disposed["disp"].evidence["menu_sites"]
    assert ev["menu_page_len"] == 64
    assert ev["menu_nav_len"] == STOCK_BODY_WINDOW
    assert ev["match_stock"] is True


def test_spaf_menu_assets_no_base_overlap(pipeline, disposed):
    """ASSET_RANGES 8 处菜单资产区间与 r31 底座零交叠。"""
    assert len(ASSET_RANGES) == 8
    fen_ws = diff_images(pipeline["stock"], pipeline["base"], "fenestra")
    for va, n, name in ASSET_RANGES:
        lo, hi = va - VA_BASE, va - VA_BASE + n
        hits = [w for w in fen_ws if w.start < hi and lo < w.end]
        assert hits == [], f"base writes inside spaf asset {name} ({hex(va)}): {hits}"
    ev = disposed["disp"].evidence["assets"]
    assert ev["checked_ranges"] == 8
    assert ev["fenestra_overlaps"] == 0


def test_passthrough_hooks_signature_and_count(pipeline, disposed, composed):
    """drop_passthrough_hooks 精确剔除 32 个直通桩钩子，仅留 0x4032E130。"""
    before = pipeline["spaf"]
    layer = disposed["layer"]
    dropped = disposed["dropped"]
    assert len(before.hooks) == EXPECTED_PASSTHROUGH_COUNT + 1 == 33
    assert len(dropped) == EXPECTED_PASSTHROUGH_COUNT == 32
    assert len(layer.hooks) == 1
    assert VA_BASE + layer.hooks[0].offset == KEEP_HOOK_SITE == 0x4032E130
    assert all(VA_BASE + h.offset != KEEP_HOOK_SITE for h in dropped)
    assert len(layer.spans) == len(before.spans)
    assert len(layer.patches) == len(before.patches)
    assert layer.units == before.units

    ev = disposed["disp"].evidence["passthrough_hooks"]
    assert ev["keep_site"] == KEEP_HOOK_SITE
    assert ev["dropped_count"] == 32
    assert set(ev["by_core_off"]) == set(PASSTHROUGH_STUB_SIGNATURES)
    assert sum(ev["by_core_off"].values()) == 32

    # 部分合成结果：双菜单入口与原厂逐字节一致，spaf 菜单资产正确落位
    stock = pipeline["stock"]
    assert composed[MENU_PAGE_SITE - VA_BASE : MENU_PAGE_SITE - VA_BASE + 64] == stock[
        MENU_PAGE_SITE - VA_BASE : MENU_PAGE_SITE - VA_BASE + 64
    ]
    assert composed[MENU_NAV_SITE - VA_BASE : MENU_NAV_SITE - VA_BASE + STOCK_BODY_WINDOW] == stock[
        MENU_NAV_SITE - VA_BASE : MENU_NAV_SITE - VA_BASE + STOCK_BODY_WINDOW
    ]
    for va, want in (
        (0x44D69D08, 0x4327A550),
        (0x44D69D30, 0x4327A578),
        (0x44D69F48, 0x4327A948),
        (0x44D69F70, 0x4327A970),
    ):
        assert struct.unpack_from("<Q", composed, va - VA_BASE)[0] == want
    ev17 = struct.unpack_from("<Q", composed, 0x43A9AE58 + 17 * 8 - VA_BASE)[0]
    assert ev17 == 0x43AD2AF0


def test_derive_rejects_corrupted_passthrough_stub(pipeline):
    """篡改 core 任一直通桩入口字或修改底座双菜单位点时，derive_menu_dispositions 抛错。"""
    base, stock, spaf = pipeline["base"], pipeline["stock"], pipeline["spaf"]
    core_u = spaf.units["core"]
    for rel_off in PASSTHROUGH_STUB_SIGNATURES:
        bad_core = bytearray(core_u.data)
        bad_core[rel_off] ^= 0xFF
        bad_units = dict(spaf.units)
        bad_units["core"] = UnitPlacement(
            core_u.name, core_u.file_offset, core_u.va, bytes(bad_core)
        )
        bad_spaf = dataclasses.replace(spaf, units=bad_units)
        with pytest.raises(RuntimeError, match="passthrough stub"):
            derive_menu_dispositions(base, stock, bad_spaf)

    # 底座 menu_page 或 menu_navigate 窗口偏离原厂时同样报错
    for site in (MENU_PAGE_SITE, MENU_NAV_SITE):
        bad_base = bytearray(base)
        bad_base[site - VA_BASE] ^= 0x01
        with pytest.raises(RuntimeError):
            derive_menu_dispositions(bytes(bad_base), stock, spaf)


def test_drop_passthrough_hooks_rejects_missing_keep_site(pipeline):
    """缺少 0x4032E130 或钩子总数不为 33 时，drop_passthrough_hooks 抛错。"""
    spaf = pipeline["spaf"]
    keep_off = KEEP_HOOK_SITE - VA_BASE

    # 缺失 0x4032E130（只剩 32 个直通桩钩）
    no_keep = dataclasses.replace(
        spaf, hooks=[h for h in spaf.hooks if h.offset != keep_off]
    )
    with pytest.raises(RuntimeError, match="keep"):
        drop_passthrough_hooks(no_keep)

    # 保留 0x4032E130 但直通桩数量少于 32（仅 31 个）
    keep_only = [h for h in spaf.hooks if h.offset == keep_off]
    passthru_only = [h for h in spaf.hooks if h.offset != keep_off]
    fewer = dataclasses.replace(spaf, hooks=keep_only + passthru_only[:-1])
    with pytest.raises(RuntimeError, match="32"):
        drop_passthrough_hooks(fewer)

    # 直通桩数量多于 32（33 个直通桩 + 1 个保留 = 34 个）
    extra = Write(0x2000, b"\x00\x00\x00\x00", b"\x01\x00\x00\x14", "spaf", "extra-hook")
    more = dataclasses.replace(spaf, hooks=[*spaf.hooks, extra])
    with pytest.raises(RuntimeError, match="32"):
        drop_passthrough_hooks(more)

    # 显式传入 dispositions 但 dropped_sites 为空时也必须报错，不得静默跳过比对
    from z8aio.menus import MenuDispositions

    with pytest.raises(RuntimeError, match="do not match dispositions"):
        drop_passthrough_hooks(spaf, MenuDispositions())


@pytest.mark.slow
def test_nav_stock_target_enters_stock_body(composed):
    """spaf 行导航形态（小 id 目标）直接执行原厂 menu_navigate 序言进入 stock 本体。

    行事件处理器 0x403B1BB0 的形态：mov w0,#0x68D; b 0x403AF53C（0x68D 是
    进入焦点行子项的通用命令）。以小目标 0x1AB 代表：断言到达 0x403AF54C
    时刻的栈与寄存器状态与原厂序言执行结果一致。
    """
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, composed[:81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, composed[0x4E04960:])
    sp_init = 0xA1000800
    target = 0x1AB
    saved = (0x11223344, 0x55667788, 0x99AABBCC, 0xDDEEFF00)  # x22 x21 x20 x19
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, target)
    uc.reg_write(arm64_const.UC_ARM64_REG_X22, saved[0])
    uc.reg_write(arm64_const.UC_ARM64_REG_X21, saved[1])
    uc.reg_write(arm64_const.UC_ARM64_REG_X20, saved[2])
    uc.reg_write(arm64_const.UC_ARM64_REG_X19, saved[3])
    seen = {"body": False}

    def hook(uc_, address, size, user_data):
        if address == NAV_STOCK_CONT:
            seen["body"] = True
            seen["state"] = {
                "sp": uc_.reg_read(arm64_const.UC_ARM64_REG_SP),
                "w20": uc_.reg_read(arm64_const.UC_ARM64_REG_W20) & 0xFFFFFFFF,
                "w0": uc_.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF,
                "x22": int.from_bytes(uc_.mem_read(sp_init - 0x30, 8), "little"),
                "x21": int.from_bytes(uc_.mem_read(sp_init - 0x30 + 0x10, 8), "little"),
                "x20": int.from_bytes(uc_.mem_read(sp_init - 0x30 + 0x18, 8), "little"),
                "x19": int.from_bytes(uc_.mem_read(sp_init - 0x30 + 0x20, 8), "little"),
                "x30": int.from_bytes(uc_.mem_read(sp_init - 0x30 + 0x28, 8), "little"),
            }
            uc_.emu_stop()

    uc.hook_add(unicorn.UC_HOOK_CODE, hook)
    uc.emu_start(MENU_NAV_SITE, 0x50000000, count=64)
    assert seen["body"], "stock body never reached"
    st = seen["state"]
    assert st["sp"] == sp_init - 0x30
    assert st["w20"] == target
    assert st["w0"] == target
    assert st["x22"] == saved[0]
    assert st["x21"] == saved[1]
    assert st["x20"] == saved[2]
    assert st["x19"] == saved[3]
    assert st["x30"] == 0x50000000  # 原 LR 已存入帧，ret 将回原调用者


@pytest.mark.slow
def test_menu_page_serves_spaf_row(composed):
    """menu_page(2, 17)：原厂派发器表算术验证（table[w0] + w1低16位×96，栈平衡）。"""
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)  # SP 栈区
    uc.mem_map(0xA032B0000, 0x10000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, composed[:81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, composed[0x4E04960:])
    uc.mem_write(PAGE_TABLE + 2 * 8, struct.pack("<Q", 0x43A99DD8))
    sp_init = 0xA1000800
    row = 17
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, 2)
    uc.reg_write(arm64_const.UC_ARM64_REG_X1, row)
    uc.emu_start(MENU_PAGE_SITE, 0x50000000, count=256)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x50000000
    assert uc.reg_read(arm64_const.UC_ARM64_REG_SP) == sp_init
    got = uc.reg_read(arm64_const.UC_ARM64_REG_X0)
    assert got == 0x43A99DD8 + row * 96
