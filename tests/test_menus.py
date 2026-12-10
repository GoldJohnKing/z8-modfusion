"""menu 双派发器位点处置测试（真实数据 + unicorn 执行断言）。

实测结论（docs/analysis/menus-r17.md 第 8 条，2026-12-09 修订）推翻了
「待深链」判断：两位点均无需链。spaf v36-lite 的两个菜单处理器分别是
stock 等价重实现与序言重放 veneer，行为均被 fenestra 处理器完全包含；
处置 = R4 跳过 spaf 钩保 fenestra（底座零改动）。
"""

import struct

import pytest

from test_chain import _build_pipeline
from z8aio.menus import (
    MENU_NAV_SITE,
    MENU_PAGE_SITE,
    derive_menu_dispositions,
    drop_menu_hooks,
)
from z8aio.writeset import diff_images

VA_BASE = 0x40160000
PAGE_TABLE = 0xA032B50C8
NAV_STOCK_CONT = 0x403AF54C  # stock navigate 本体首指令（序言后）
NAV_SPECIAL_TARGET = 0x403AD6A4  # fenestra 特殊导航目标（stock 函数）
ASSET_SPANS = [
    (0x43279498, 5564),  # 勾选页数据
    (0x43A99DD8, 4224),  # custom96 行表
    (0x43A9AE58, 768),  # custom96 事件指针表
    (0x44D69D08, 8),  # photo custom state callbacks 指针
    (0x44D69D30, 8),  # photo custom state page 指针
    (0x44D69F48, 8),  # video custom state callbacks 指针
    (0x44D69F70, 8),  # video custom state page 指针
]
EVENT_RECORDS = (0x43ACDAF0, 0x43AD5770)  # 行事件记录区（stock，双方未触碰）


@pytest.fixture(scope="module")
def pipeline():
    return _build_pipeline()


@pytest.fixture(scope="module")
def disposed(pipeline):
    disp = derive_menu_dispositions(
        pipeline["base"], pipeline["stock"], pipeline["spaf"]
    )
    layer = drop_menu_hooks(pipeline["spaf"])
    return {"disp": disp, "layer": layer}


def _partial_compose(pipeline, layer):
    """菜单视角部分合成：base + spaf 直落写入（前像匹配过滤）+ 单元落位。

    只验证菜单处置的效果：两位点保持 fenestra 钩字、菜单资产落位、
    stock 本体不变。链位（0x4032E130）、字体族、身份等其余冲突位点的
    写序归 Task 15 对账合成管辖，本函数不试图复刻。
    """
    image = bytearray(pipeline["base"])
    for w in layer.spans:
        if bytes(image[w.offset : w.offset + len(w.new)]) == w.old:
            image[w.offset : w.offset + len(w.new)] = w.new
    for w in layer.hooks:
        if bytes(image[w.offset : w.offset + len(w.new)]) == w.old:
            image[w.offset : w.offset + len(w.new)] = w.new
    for w in layer.patches:
        if w.tag in ("public_version", "identity_runtime", "identity_trailer"):
            continue  # R4 身份：identity.py 终写（Task 14）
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


def test_menu_page_fenestra_handler_structure(disposed):
    """fenestra menu_page 处理器：veneer 链、页界 6、表派发 + 空检查。"""
    ev = disposed["disp"].evidence["menu_page"]
    assert ev["fenestra_entry"] == 0x401EC564
    assert ev["page_bound"] == 6
    assert ev["page_table"] == PAGE_TABLE
    assert ev["has_null_check"] is True
    # 特殊 id 族：page 2 + w1 低 16 位 ∈ [0x7000, 0x9500)
    assert ev["special_page"] == 2
    assert (ev["special_lo"], ev["special_hi"]) == (0x7000, 0x9500)


def test_menu_page_spaf_handler_subsumed(disposed):
    """spaf menu_page 处理器：同页界、同表、同空检查、w0>6 → 0（无 spaf 专属行为）。"""
    ev = disposed["disp"].evidence["menu_page"]
    assert ev["spaf_handler_off"] == 0x0  # core+0x0
    assert ev["spaf_page_bound"] == 6
    assert ev["spaf_page_table"] == PAGE_TABLE
    assert ev["spaf_has_null_check"] is True
    # 行为包含：页界、表、空检查全部一致 → spaf 处理器无独立行为
    assert ev["subsumed"] is True


def test_menu_navigate_fallback_structure(disposed):
    """fenestra menu_navigate：特殊区间走 0x403AD6A4，其余序言重放跳回 stock 本体。"""
    ev = disposed["disp"].evidence["menu_navigate"]
    assert ev["fenestra_handler"] == 0x401CC7CC
    assert (ev["special_lo"], ev["special_hi"]) == (0x7000, 0x9500)
    assert ev["special_target"] == NAV_SPECIAL_TARGET
    assert ev["fallback_veneer"] == 0x401D6020
    assert ev["fallback_literal"] == NAV_STOCK_CONT


def test_menu_navigate_spaf_handler_subsumed(disposed):
    """spaf menu_navigate 处理器：与 fenestra 回退同构（同序言重放、同落点）。"""
    ev = disposed["disp"].evidence["menu_navigate"]
    assert ev["spaf_handler_off"] == 0xC8  # core+0xC8
    assert ev["spaf_literal"] == NAV_STOCK_CONT
    assert ev["subsumed"] is True


def test_stock_bodies_pristine(pipeline, disposed):
    """两位点的 stock 本体在 base 中未被 fenestra 改写（回退路径跑的是原厂代码）。"""
    base, stock = pipeline["base"], pipeline["stock"]
    ev_nav = disposed["disp"].evidence["menu_navigate"]
    assert ev_nav["stock_body_window"] == 0x2000
    lo = NAV_STOCK_CONT - VA_BASE
    assert base[lo : lo + 0x2000] == stock[lo : lo + 0x2000]
    lo = MENU_PAGE_SITE + 4 - VA_BASE
    assert base[lo : lo + 0x38] == stock[lo : lo + 0x38]


def test_spaf_menu_assets_no_fenestra_overlap(pipeline, disposed):
    """菜单资产区间（勾选页数据、行表、事件指针、custom state 指针）fenestra 零写入。"""
    fen_ws = diff_images(pipeline["stock"], pipeline["base"], "fenestra")
    for va, n in ASSET_SPANS:
        lo, hi = va - VA_BASE, va - VA_BASE + n
        hits = [w for w in fen_ws if lo <= w.offset < hi]
        assert hits == [], f"fenestra writes inside asset {hex(va)}: {hits}"
    lo, hi = EVENT_RECORDS[0] - VA_BASE, EVENT_RECORDS[1] - VA_BASE
    hits = [w for w in fen_ws if lo <= w.offset < hi]
    assert hits == []
    ev = disposed["disp"].evidence["assets"]
    assert ev["checked_ranges"] == len(ASSET_SPANS) + 1


def test_drop_menu_hooks(pipeline, disposed):
    """剔钩：33 → 31，两位点不在剩余钩集，其余写入原样保留。"""
    before, layer = pipeline["spaf"], disposed["layer"]
    assert len(before.hooks) == 33
    assert len(layer.hooks) == 31
    for site in (MENU_PAGE_SITE, MENU_NAV_SITE):
        off = site - VA_BASE
        assert [h for h in before.hooks if h.offset == off]
        assert [h for h in layer.hooks if h.offset == off] == []
    # 其余结构不变
    assert len(layer.spans) == len(before.spans)
    assert len(layer.patches) == len(before.patches)
    assert layer.units == before.units


def test_composed_sites_and_assets(pipeline, disposed, composed):
    """部分合成：两位点 = fenestra 钩字；菜单资产 = spaf 值；本体 = base 值。"""
    base = pipeline["base"]
    # 两位点保持 fenestra 分支（底座零改动）
    for site, expect_handler in (
        (MENU_PAGE_SITE, 0x401EC564),
        (MENU_NAV_SITE, 0x401CC7CC),
    ):
        w = struct.unpack_from("<I", composed, site - VA_BASE)[0]
        assert w == struct.unpack_from("<I", base, site - VA_BASE)[0]
        assert _bt(w, site) == expect_handler
    # 菜单资产落位：custom state 指针指向 spaf 勾选页数据区内
    for va, want in (
        (0x44D69D08, 0x4327A550),
        (0x44D69D30, 0x4327A578),
        (0x44D69F48, 0x4327A948),
        (0x44D69F70, 0x4327A970),
    ):
        got = struct.unpack_from("<Q", composed, va - VA_BASE)[0]
        assert got == want, f"custom state ptr {hex(va)}: {hex(got)} != {hex(want)}"
        lo, hi = 0x43279498, 0x43279498 + 5564
        assert lo <= got < hi
    # custom96 行表 = spaf 版（行 17 的事件指针指向 0x43AD2AF0 记录）
    ev17 = struct.unpack_from("<Q", composed, 0x43A9AE58 + 17 * 8 - VA_BASE)[0]
    assert ev17 == 0x43AD2AF0
    # stock 本体在合成镜像中与 base 逐字节一致
    lo = NAV_STOCK_CONT - VA_BASE
    assert composed[lo : lo + 0x2000] == base[lo : lo + 0x2000]
    lo = MENU_PAGE_SITE + 4 - VA_BASE
    assert composed[lo : lo + 0x38] == base[lo : lo + 0x38]


@pytest.mark.slow
def test_nav_stock_target_enters_stock_body(composed):
    """spaf 行导航形态（小 id 目标）经 fenestra 回退进入 stock 本体，序言重放等价。

    行事件处理器 0x403B1BB0 的形态：mov w0,#0x68D; b 0x403AF53C（0x68D 是
    进入焦点行子项的通用命令）。这里以同走回退路径的小目标 0x1AB 代表：
    断言到达 0x403AF54C 时刻的栈与寄存器状态与 stock 直接
    执行序言后的状态一致。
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
def test_nav_fenestra_special_target(composed):
    """fenestra 特殊目标（0x7050 ∈ [0x7000,0x9500)）走特殊路径，不进 stock 本体。"""
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, composed[:81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, composed[0x4E04960:])
    sp_init = 0xA1000800
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, 0x7050)
    seen = {"special": False}

    def hook(uc_, address, size, user_data):
        if address == NAV_SPECIAL_TARGET:
            seen["special"] = True
            seen["state"] = (
                uc_.reg_read(arm64_const.UC_ARM64_REG_SP),
                uc_.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF,
                uc_.reg_read(arm64_const.UC_ARM64_REG_W1) & 0xFFFFFFFF,
            )
            uc_.emu_stop()
        if address == NAV_STOCK_CONT:
            seen["body"] = True  # 不应到达

    uc.hook_add(unicorn.UC_HOOK_CODE, hook)
    uc.emu_start(MENU_NAV_SITE, 0x50000000, count=64)
    assert seen["special"], "special target never reached"
    assert not seen.get("body"), "fenestra special target must not enter stock body"
    sp, w0, w1 = seen["state"]
    assert sp == sp_init  # 处理器自身无压栈
    assert w0 == 2  # fenestra 约定：page 2
    assert w1 == 0x7050  # 原目标经 w1 传递


@pytest.mark.slow
def test_menu_page_serves_spaf_row(composed):
    """menu_page(2, 17)：fenestra 处理器忠实表派发（访问器算术验证）。

    页表 entry[2] 是运行时装载的 RAM 值：真机由初始化代码装成
    0xA028F4CC0（PAGE_ROOT，96 字节页槽记录表；w1 是页 id，不是行号，
    menu_page(2,17) 在真机返回页槽 17 的记录）。本测试以合成条目指向
    custom96 行表（0x43A99DD8，96 行 × 44 字节），只验证访问器
    「table[w0] + w1低16位×96」的派发算术在 fenestra 处理器下的忠实性，
    不是 custom96 表的实际数据消费；行表在真机走「页槽记录 +0x50 →
    菜单描述符 +0x10 → 行表」按 44 字节编址（原厂消费方代码 0x40508CF4 起），
    行为级归人工核验 B2/B3。断言返回 = 表基 + 17×96，栈平衡。
    """
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)  # SP 栈区
    # 页表与 ctx 指针在 0xA032Bxxx 段（43 GB 区），单独映射该 64 KB 页
    uc.mem_map(0xA032B0000, 0x10000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, composed[:81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, composed[0x4E04960:])
    # 页表 entry[2] → custom96 行表（RAM 装载模拟 stock 运行时初始化）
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


@pytest.mark.slow
def test_menu_page_fenestra_special_id_short_circuits(composed):
    """(2, 0x705C, ctx=0)：fenestra 特殊 id 短路返回 0，不产出表派发垃圾指针。"""
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)  # SP 栈区
    # 页表与 ctx 指针在 0xA032Bxxx 段（43 GB 区），单独映射该 64 KB 页
    uc.mem_map(0xA032B0000, 0x10000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, composed[:81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, composed[0x4E04960:])
    uc.mem_write(PAGE_TABLE + 2 * 8, struct.pack("<Q", 0x43A99DD8))
    sp_init = 0xA1000800
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, 2)
    uc.reg_write(arm64_const.UC_ARM64_REG_X1, 0x705C)
    uc.emu_start(MENU_PAGE_SITE, 0x50000000, count=256)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x50000000
    assert uc.reg_read(arm64_const.UC_ARM64_REG_SP) == sp_init
    assert uc.reg_read(arm64_const.UC_ARM64_REG_X0) == 0


def _bt(word, pc):
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4
