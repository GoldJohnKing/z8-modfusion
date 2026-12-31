"""menu 位点与 32 钩直通桩处置测试（z8-extended 底座实测 + 合成镜像 + unicorn 执行断言）。

z8-extended 底座不挂钩 0x403AF53C（menu_navigate），这一处起 0x2000 字节与原厂逐字节一致。
底座在 0x403DB694（menu_page 的首指令）挂了一个 b，指向它自己的页面查找函数
ext_menu_page_lookup（0x401B7484），这一处起的后 60 字节与原厂一致。spaf 的 33 个钩子里仅
0x4032E130 承担功能，其余 32 个都是 Fenestra-lite 残留的直通桩，drop_passthrough_hooks
精确剔除它们。32 个被剔除的位点里 4 个由底座自己的钩子占用（menus.PASSTHROUGH_BASE_HOOKS），
spaf 不写这 4 处，底座的钩子保留。

合成镜像只写菜单位点、32 个钩位和 4 个底座钩子，其余字节全零，用在快速用例里。真实底座的
用例由 pipeline 夹具提供 z8-extended 底座和原厂。
"""

import dataclasses
import json
import struct

import pytest

from z8aio import menus, z8ext_facts
from z8aio.audit.stringids import enumerate_id_touchpoints, migrate_id
from z8aio.compose import SPAF_NEW_ID
from z8aio.harvest.spaf import UnitPlacement, harvest_spaf
from z8aio.menus import (
    ASSET_RANGES,
    EXPECTED_PASSTHROUGH_COUNT,
    KEEP_HOOK_SITE,
    MENU_NAV_SITE,
    PASSTHROUGH_STUB_SIGNATURES,
    STOCK_BODY_WINDOW,
    derive_menu_dispositions,
    drop_passthrough_hooks,
)
from z8aio.relocate import plan_relocation, relocate
from z8aio.writeset import Write, diff_images
from z8aio.z8ext_base import branch_target

VA_BASE = 0x40160000
PAGE_TABLE = 0xA032B50C8
NAV_STOCK_CONT = 0x403AF54C  # stock navigate 本体首指令（序言后）

# z8-extended 底座上的事实（来源审计文档已删，结论由下列断言承载）。
LOOKUP_HOOK_VA = 0x403DB694  # 原厂 menu_page 的入口，底座在这里挂页面查找钩子
LOOKUP_HANDLER_VA = menus.LOOKUP_HANDLER_VA  # 权威值在 z8ext_base.LOOKUP_HANDLER_VA
PAGE_WINDOW = 64  # 0x403DB694 起的 16 条原厂指令
BASE_HOOK_SITES = frozenset({0x403DB694, 0x40D60EC8, 0x40618B84, 0x40618BE0})
STOCK_PAGE_WORD = 0x7100181F  # 原厂 0x403DB694：cmp w0, #6
BASE_PAGE_WORD = (0x05 << 26) | (((LOOKUP_HANDLER_VA - LOOKUP_HOOK_VA) >> 2) & 0x03FFFFFF)
BASE_PAGE_BYTES = BASE_PAGE_WORD.to_bytes(4, "little")
# 4 个底座钩子的 VA 到 (原厂字节, 底座字节)。
BASE_HOOK_BYTES = {
    0x403DB694: ("1f180071", BASE_PAGE_BYTES.hex()),  # 页面查找钩子，b lut_dial 页面查找入口
    0x40D60EC8: ("f963bca9", "a8fe1714"),  # 系统分派钩
    0x40618B84: ("f3f9f697", "26faed97"),  # pb_ui_wait_wrap
    0x40618BE0: ("7df9f697", "12f8ed97"),  # pb_ui_poll_wrap
}


def _b(va: int, target: int, link: bool = False) -> bytes:
    """VA 处指向 target 的 b（link 为真时是 bl）指令字，4 个小端字节。"""
    opcode = 0x25 if link else 0x05
    imm = (target - va) >> 2
    assert -0x02000000 <= imm < 0x02000000
    return ((opcode << 26) | (imm & 0x03FFFFFF)).to_bytes(4, "little")


def _word(image, va: int) -> int:
    return struct.unpack_from("<I", image, va - VA_BASE)[0]


def _put(image: bytearray, va: int, data: bytes) -> None:
    image[va - VA_BASE : va - VA_BASE + len(data)] = data


def _assert_lookup_hook(image) -> None:
    """image 在 0x403DB694 的字是指向 LOOKUP_HANDLER_VA 的 b（不是 bl）。"""
    va = LOOKUP_HOOK_VA
    word = bytes(image[va - VA_BASE : va - VA_BASE + 4])
    assert word == BASE_PAGE_BYTES
    assert _word(image, va) >> 26 == 0x05
    assert branch_target(word, va) == LOOKUP_HANDLER_VA


def _synthetic_images(spaf):
    """合成的原厂与底座镜像，长度盖住 ASSET_RANGES 的末尾。

    原厂镜像：0x403DB694 起是一个像原厂的页面函数（首字 cmp w0, #6，后面 15 条互不相同的
    非零字），32 个被剔除的钩位各放一个互不相同的非零字。
    底座镜像：等于原厂，只在 PASSTHROUGH_BASE_HOOKS 的 4 处放上底座的分支，其中 0x403DB694
    是指向 LOOKUP_HANDLER_VA 的 b，0x40618B84 与 0x40618BE0 是 bl（与真实底座的指令形式一致）。
    """
    end = max(va + n for va, n, _ in ASSET_RANGES)
    stock = bytearray(end - VA_BASE)
    _, dropped = drop_passthrough_hooks(spaf)
    for i, hook in enumerate(dropped):
        _put(stock, VA_BASE + hook.offset, (0x14000000 + i).to_bytes(4, "little"))
    _put(stock, LOOKUP_HOOK_VA, STOCK_PAGE_WORD.to_bytes(4, "little"))
    for i in range(1, 16):
        _put(stock, LOOKUP_HOOK_VA + 4 * i, (0xD503201F + i).to_bytes(4, "little"))
    base = bytearray(stock)
    for i, va in enumerate(sorted(BASE_HOOK_SITES)):
        _put(base, va, _b(va, 0x401B7000 + 0x10 * i, link=va in (0x40618B84, 0x40618BE0)))
    _put(base, LOOKUP_HOOK_VA, _b(LOOKUP_HOOK_VA, LOOKUP_HANDLER_VA))
    return stock, base


def _assert_accepts_the_base_hooks(base, stock, spaf, banks=None, changed=None):
    """被剔除位点里只有 changed（默认是 PASSTHROUGH_BASE_HOOKS 的 4 处）在底座上被改的底座通过校验，
    并且恰好剔除 32 钩。"""
    changed = sorted(BASE_HOOK_SITES) if changed is None else sorted(changed)
    disp = derive_menu_dispositions(base, stock, spaf, banks)
    assert len(disp.dropped_sites) == EXPECTED_PASSTHROUGH_COUNT == 32
    assert len(set(disp.dropped_sites)) == 32
    assert KEEP_HOOK_SITE not in disp.dropped_sites
    assert disp.keep_site == KEEP_HOOK_SITE == 0x4032E130
    layer, dropped = drop_passthrough_hooks(spaf, disp)
    assert len(dropped) == 32
    assert [VA_BASE + hook.offset for hook in layer.hooks] == [KEEP_HOOK_SITE]
    rows = disp.evidence["dropped_hooks"]
    assert sorted(row["va"] for row in rows) == sorted(disp.dropped_sites)
    assert sum(row["status"] == "STOCK" for row in rows) == 32 - len(changed)
    assert sorted(row["va"] for row in rows if row["status"] == "CHANGED") == changed
    assert disp.evidence["passthrough_hooks"]["base_hook_sites"] == changed
    return disp


def test_lookup_hook_constants():
    """钩子位点、处理器地址和 4 个底座钩位是固定值，与盘点模块的固定位点一致。"""
    assert menus.LOOKUP_HOOK_VA == menus.MENU_PAGE_SITE == LOOKUP_HOOK_VA == 0x403DB694
    assert menus.LOOKUP_HANDLER_VA == LOOKUP_HANDLER_VA
    assert menus.MENU_PAGE_WINDOW == PAGE_WINDOW == 64
    assert type(menus.PASSTHROUGH_BASE_HOOKS) is frozenset
    assert menus.PASSTHROUGH_BASE_HOOKS == BASE_HOOK_SITES == frozenset(BASE_HOOK_BYTES)
    assert BASE_HOOK_SITES == frozenset({0x403DB694, 0x40D60EC8, 0x40618B84, 0x40618BE0})
    assert z8ext_facts.SITES["about-lookup"] == (LOOKUP_HOOK_VA, 4, "CHANGED")
    assert z8ext_facts.SITES["z8ext-dispatch"] == (0x40D60EC8, 4, "CHANGED")
    assert {z8ext_facts.SITES["about-lookup"][0], z8ext_facts.SITES["z8ext-dispatch"][0]} < BASE_HOOK_SITES


def test_derive_menu_dispositions_accepts_the_four_base_hooks():
    """合成底座上校验通过并恰好剔除 32 钩：28 个位点等于原厂，4 个在 PASSTHROUGH_BASE_HOOKS。"""
    spaf = harvest_spaf()
    stock, base = _synthetic_images(spaf)
    disp = _assert_accepts_the_base_hooks(bytes(base), bytes(stock), spaf)
    # 没给 bank 表时，被底座改动的位点归属记作 z8ext
    for row in disp.evidence["dropped_hooks"]:
        assert row["owner"] == ("z8ext" if row["status"] == "CHANGED" else None)


def test_derive_menu_dispositions_accepts_a_stock_word_at_a_base_hook_site():
    """PASSTHROUGH_BASE_HOOKS 的位点等于原厂时同样通过：规则只拒绝既不等于原厂、又不是底座钩位的位点。"""
    spaf = harvest_spaf()
    stock, base = _synthetic_images(spaf)
    for va in sorted(BASE_HOOK_SITES)[1:]:  # 除 0x403DB694 外的三处回到原厂字
        _put(base, va, stock[va - VA_BASE : va - VA_BASE + 4])
    banks = [{"owner": "x", "name": "y", "lo": hex(VA_BASE), "hi": hex(VA_BASE + 0x1000), "bytes": 0x1000}]
    disp = _assert_accepts_the_base_hooks(bytes(base), bytes(stock), spaf, banks, [LOOKUP_HOOK_VA])
    rows = {row["va"]: row for row in disp.evidence["dropped_hooks"]}
    assert [va for va, row in rows.items() if row["status"] == "CHANGED"] == [LOOKUP_HOOK_VA]
    assert rows[LOOKUP_HOOK_VA]["owner"] == "z8ext"


@pytest.mark.parametrize(
    "bad_word",
    [
        _b(0x403DB694, 0x401B7C30),  # 指向另一个地址的 b
        _b(0x403DB694, LOOKUP_HANDLER_VA, link=True),  # 指向处理器的 bl（底座用的是 b）
        _b(0x403DB694, 0x401B7CA4),  # 处理器里原厂逻辑的入口
        STOCK_PAGE_WORD.to_bytes(4, "little"),  # 原厂字，也就是 r32 底座的形态
    ],
    ids=["b-to-another-address", "bl-to-the-handler", "b-into-the-handler", "stock-word"],
)
def test_derive_menu_dispositions_rejects_a_foreign_hook_in_the_lookup_window(bad_word):
    """底座在 0x403DB694 的字不是指向 LOOKUP_HANDLER_VA 的 b 时报错，错误带位点和处理器的地址。"""
    spaf = harvest_spaf()
    stock, base = _synthetic_images(spaf)
    _put(base, LOOKUP_HOOK_VA, bad_word)
    with pytest.raises(RuntimeError, match=rf"0x403db694.*{LOOKUP_HANDLER_VA:#x}") as excinfo:
        derive_menu_dispositions(bytes(base), bytes(stock), spaf)
    assert "diverges from stock" not in str(excinfo.value)


@pytest.mark.parametrize("offset", [4, 36, 60])
def test_derive_menu_dispositions_rejects_a_window_byte_that_differs_from_stock(offset):
    """0x403DB694 起的 64 字节里，钩子之后的任何一个字节偏离原厂都报错。"""
    spaf = harvest_spaf()
    stock, base = _synthetic_images(spaf)
    base[LOOKUP_HOOK_VA - VA_BASE + offset] ^= 0x01
    with pytest.raises(RuntimeError, match=r"0x403db694.*diverges from stock"):
        derive_menu_dispositions(bytes(base), bytes(stock), spaf)


def test_derive_menu_dispositions_rejects_a_changed_site_outside_the_base_hooks():
    """被剔除位点在底座上既不等于原厂、又不在 PASSTHROUGH_BASE_HOOKS 里：报错带位点 VA 和归属。"""
    spaf = harvest_spaf()
    stock, base = _synthetic_images(spaf)
    va = 0x402EDE28  # fx_z8_font_enter 的钩位，按地址排序是 32 个里的第一个，不在两个菜单窗口里
    assert va not in BASE_HOOK_SITES
    _put(base, va, _b(va, 0x401B7000))
    banks = [
        {"owner": "module:menus", "name": "demo", "lo": hex(va - 0x10), "hi": hex(va + 0x10), "bytes": 0x20}
    ]
    with pytest.raises(RuntimeError, match=r"0x402ede28.*z8ext/module:menus/demo"):
        derive_menu_dispositions(bytes(base), bytes(stock), spaf, banks)
    # 不给 bank 表时归属记作 z8ext
    with pytest.raises(RuntimeError, match=r"0x402ede28.*owner z8ext,") as excinfo:
        derive_menu_dispositions(bytes(base), bytes(stock), spaf)
    assert "diverges from stock" not in str(excinfo.value)


def test_derive_menu_dispositions_rejects_a_layer_whose_dropped_sites_differ_from_the_hook_file():
    """spaf 层里一个直通钩子挪到别的位点（分支目标不变）：与 core-lite-hooks.json 的 32 个位点对不上，报错。"""
    spaf = harvest_spaf()
    stock, base = _synthetic_images(spaf)
    moved = 0x4032E140 - VA_BASE  # 空位点：既不是钩位，也不在两个菜单窗口里
    assert base[moved : moved + 4] == b"\x00\x00\x00\x00"
    hooks = []
    for hook in spaf.hooks:
        if hook.tag == "fx_z8_menu_navigate":
            target = branch_target(hook.new, VA_BASE + hook.offset)
            hooks.append(Write(moved, hook.old, _b(VA_BASE + moved, target), "spaf", hook.tag))
        else:
            hooks.append(hook)
    moved_layer = dataclasses.replace(spaf, hooks=hooks)
    with pytest.raises(RuntimeError, match=r"0x4032e140.*0x403af53c"):
        derive_menu_dispositions(bytes(base), bytes(stock), moved_layer)


def _build_menu_pipeline():
    """z8-extended 底座、原厂、底座 manifest 的 bank 表，以及换窗到尾部四页之后的 spaf 层。

    菜单校验不需要三方链，所以这里不调用 derive_chain 和 apply_chain。
    """
    from z8aio import fixtures, tail, z8ext_base

    stock = fixtures.ensure_stock_main().read_bytes()
    result = z8ext_base.reproduce_z8ext_base()
    base = result.main.read_bytes()
    banks = json.loads(result.manifest.read_text(encoding="utf-8"))["plan"]["banks"]
    spaf = harvest_spaf()
    touchpoints = enumerate_id_touchpoints(spaf, 3137)
    spaf = migrate_id(spaf, 3137, SPAF_NEW_ID, touchpoints)
    plan = plan_relocation(
        spaf,
        [(tail.PAGE_A - VA_BASE, tail.TAIL_END - VA_BASE)],
        stock=stock,
        base=base,
    )
    return {"stock": stock, "base": base, "banks": banks, "spaf": relocate(spaf, plan), "plan": plan}


@pytest.fixture(scope="module")
def pipeline():
    return _build_menu_pipeline()


@pytest.fixture(scope="module")
def disposed(pipeline):
    disp = derive_menu_dispositions(
        pipeline["base"], pipeline["stock"], pipeline["spaf"], pipeline["banks"]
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


def test_base_menu_sites_match_stock_except_the_lookup_hook(pipeline, disposed):
    """z8-extended 底座：0x403DB694 的字是指向 LOOKUP_HANDLER_VA 的 b，后 60 字节与原厂逐字节一致；
    0x403AF53C 起 0x2000 字节与原厂逐字节一致。"""
    base, stock = pipeline["base"], pipeline["stock"]
    page_lo = LOOKUP_HOOK_VA - VA_BASE
    assert _word(stock, LOOKUP_HOOK_VA) == STOCK_PAGE_WORD
    _assert_lookup_hook(base)
    assert base[page_lo + 4 : page_lo + PAGE_WINDOW] == stock[
        page_lo + 4 : page_lo + PAGE_WINDOW
    ]
    assert len(base[page_lo + 4 : page_lo + PAGE_WINDOW]) == 60
    nav_lo = MENU_NAV_SITE - VA_BASE
    assert base[nav_lo : nav_lo + STOCK_BODY_WINDOW] == stock[nav_lo : nav_lo + STOCK_BODY_WINDOW]
    ev = disposed["disp"].evidence["menu_sites"]
    assert ev == {
        "menu_page_len": 64,
        "menu_nav_len": STOCK_BODY_WINDOW,
        "lookup_hook_va": LOOKUP_HOOK_VA,
        "lookup_handler_va": LOOKUP_HANDLER_VA,
        "page_rest_match_stock": True,
        "nav_match_stock": True,
    }


@pytest.mark.slow
def test_derive_menu_dispositions_accepts_the_four_base_hooks_on_the_real_base(pipeline):
    """z8-extended 底座上校验通过并恰好剔除 32 钩：28 处等于原厂，4 处是底座钩子，字和归属见 BASE_HOOK_BYTES。"""
    stock, base, spaf, banks = pipeline["stock"], pipeline["base"], pipeline["spaf"], pipeline["banks"]
    disp = _assert_accepts_the_base_hooks(base, stock, spaf, banks)
    rows = disp.evidence["dropped_hooks"]
    assert rows == z8ext_facts.spaf_dropped_hooks_status(stock, base, banks)
    by_va = {row["va"]: row for row in rows}
    for va, (stock_hex, base_hex) in BASE_HOOK_BYTES.items():
        assert base[va - VA_BASE : va - VA_BASE + 4] == bytes.fromhex(base_hex)
        assert stock[va - VA_BASE : va - VA_BASE + 4] == bytes.fromhex(stock_hex)
        assert by_va[va]["status"] == "CHANGED"
        assert (by_va[va]["stock_hex"], by_va[va]["base_hex"]) == (stock_hex, base_hex)
        assert by_va[va]["owner"] == "z8ext"  # 底座的 bank 表里没有 bank 覆盖这 4 处
    assert all(row["owner"] is None for row in rows if row["status"] == "STOCK")


def test_spaf_menu_assets_no_base_overlap(pipeline, disposed):
    """ASSET_RANGES 8 处菜单资产区间与 z8-extended 底座零交叠。"""
    assert len(ASSET_RANGES) == 8
    base_ws = diff_images(pipeline["stock"], pipeline["base"], "z8ext")
    for va, n, name in ASSET_RANGES:
        lo, hi = va - VA_BASE, va - VA_BASE + n
        hits = [w for w in base_ws if w.start < hi and lo < w.end]
        assert hits == [], f"base writes inside spaf asset {name} ({hex(va)}): {hits}"
    ev = disposed["disp"].evidence["assets"]
    assert ev["checked_ranges"] == 8
    assert ev["base_overlaps"] == 0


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

    # 部分合成结果：底座的页面查找钩子留在 0x403DB694（spaf 不写它），窗口后 60 字节与原厂一致；
    # menu_navigate 窗口与原厂逐字节一致；4 个底座钩子的字保持底座原样；spaf 菜单资产正确落位
    stock, base = pipeline["stock"], pipeline["base"]
    page_lo = LOOKUP_HOOK_VA - VA_BASE
    _assert_lookup_hook(composed)
    assert composed[page_lo + 4 : page_lo + PAGE_WINDOW] == stock[
        page_lo + 4 : page_lo + PAGE_WINDOW
    ]
    for va in sorted(BASE_HOOK_SITES):
        assert composed[va - VA_BASE : va - VA_BASE + 4] == base[va - VA_BASE : va - VA_BASE + 4]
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


def test_derive_rejects_a_corrupted_stub_or_a_bad_base(pipeline):
    """篡改 core 任一直通桩入口字，或让底座偏离三条菜单规则中的任何一条，derive_menu_dispositions 都抛错。"""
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

    # 规则 1：menu_navigate 窗口偏离原厂
    bad_base = bytearray(base)
    bad_base[MENU_NAV_SITE - VA_BASE] ^= 0x01
    with pytest.raises(RuntimeError, match=r"0x403af53c.*diverges from stock"):
        derive_menu_dispositions(bytes(bad_base), stock, spaf)

    # 规则 1：0x403DB694 的字不是指向 LOOKUP_HANDLER_VA 的 b（指向别处、bl、换回原厂字）
    page_lo = LOOKUP_HOOK_VA - VA_BASE
    for bad_word in (
        _b(LOOKUP_HOOK_VA, LOOKUP_HANDLER_VA + 4),
        _b(LOOKUP_HOOK_VA, LOOKUP_HANDLER_VA, link=True),
        stock[page_lo : page_lo + 4],
    ):
        bad_base = bytearray(base)
        _put(bad_base, LOOKUP_HOOK_VA, bad_word)
        with pytest.raises(RuntimeError, match=rf"0x403db694.*{LOOKUP_HANDLER_VA:#x}"):
            derive_menu_dispositions(bytes(bad_base), stock, spaf)

    # 规则 1：0x403DB694 之后的 60 字节里任何一处偏离原厂
    for offset in (4, 36, 60):
        bad_base = bytearray(base)
        bad_base[page_lo + offset] ^= 0x01
        with pytest.raises(RuntimeError, match=r"0x403db694.*diverges from stock"):
            derive_menu_dispositions(bytes(bad_base), stock, spaf)

    # 规则 3：28 个原厂位点里的任何一个在底座上被改，都报错并点名气位和归属 z8ext
    for va in (0x402EDE28, 0x403FE284, 0x40616888):
        assert va not in BASE_HOOK_SITES
        bad_base = bytearray(base)
        _put(bad_base, va, _b(va, 0x401B7000))
        with pytest.raises(RuntimeError, match=rf"{va:#x}.*owner z8ext,"):
            derive_menu_dispositions(bytes(bad_base), stock, spaf, pipeline["banks"])

    # 规则 3：把一个底座钩子（0x40D60EC8）换成别的字仍然通过，因为它在 PASSTHROUGH_BASE_HOOKS 里
    bad_base = bytearray(base)
    _put(bad_base, 0x40D60EC8, _b(0x40D60EC8, 0x401B7000))
    disp = derive_menu_dispositions(bytes(bad_base), stock, spaf, pipeline["banks"])
    assert 0x40D60EC8 in disp.evidence["passthrough_hooks"]["base_hook_sites"]


def test_drop_passthrough_hooks_rejects_missing_keep_site(pipeline):
    """缺少 0x4032E130 或钩子总数不为 33 时，drop_passthrough_hooks 抛错。"""
    spaf = pipeline["spaf"]
    keep_off = KEEP_HOOK_SITE - VA_BASE

    # 缺失 0x4032E130（只剩 32 个直通桩钩子）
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


def _map_composed(uc, composed):
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)
    uc.mem_map(0xA032B0000, 0x10000)  # 原厂派发器表 PAGE_TABLE 所在的页
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, composed[:81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, composed[0x4E04960:])
    uc.mem_write(PAGE_TABLE + 2 * 8, struct.pack("<Q", 0x43A99DD8))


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
    """menu_page(2, 17)：先经底座在 0x403DB694 的页面查找钩子，再走原厂派发器表算术
    （table[w0] + w1 低 16 位×96，栈平衡），返回 spaf 的行。"""
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    _map_composed(uc, composed)
    sp_init = 0xA1000800
    row = 17
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, 2)
    uc.reg_write(arm64_const.UC_ARM64_REG_X1, row)
    seen = set()

    def hook(uc_, address, size, user_data):
        seen.add(address)

    uc.hook_add(unicorn.UC_HOOK_CODE, hook)
    uc.emu_start(LOOKUP_HOOK_VA, 0x50000000, count=256)
    assert LOOKUP_HANDLER_VA in seen  # 钩子把 menu_page 的入口交给了底座的查找函数
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x50000000
    assert uc.reg_read(arm64_const.UC_ARM64_REG_SP) == sp_init
    got = uc.reg_read(arm64_const.UC_ARM64_REG_X0)
    assert got == 0x43A99DD8 + row * 96


def _decode_lookup_own_key_and_entry(main: bytes) -> tuple[int, int]:
    """从页面查找处理器（若外层有包装则沿尾跳进入内层）解码底座自己的项号（cmp w8, #imm）与分支入口。"""
    handler = LOOKUP_HANDLER_VA
    for _depth in range(2):
        off = handler - VA_BASE
        for i in range(12):
            va = handler + i * 4
            word = struct.unpack_from("<I", main, off + i * 4)[0]
            if (word & 0xFFC003FF) == 0x7100011F and not (word & (1 << 22)):
                own_key = (word >> 10) & 0xFFF
                next_word = struct.unpack_from("<I", main, off + (i + 1) * 4)[0]
                assert (next_word & 0xFF00001F) == 0x54000001, f"expected b.ne after cmp at {hex(va)}"
                return own_key, va + 8
        # 未直接命中时，沿当前函数末尾的无条件尾跳 b 进入下一级处理器（例如 lut-dial -> ext_menu_page_lookup）
        next_handler = None
        for i in range(64):
            va = handler + i * 4
            word = struct.unpack_from("<I", main, off + i * 4)[0]
            if word >> 26 == 0x05:
                tgt = branch_target(word.to_bytes(4, "little"), va)
                if tgt < handler or tgt >= handler + 0x100:
                    next_handler = tgt
                    break
        if next_handler is None:
            break
        handler = next_handler
    raise AssertionError(f"could not decode own key from {hex(LOOKUP_HANDLER_VA)}")


@pytest.mark.slow
@pytest.mark.parametrize(
    "case",
    ["spaf-row", "ext-key", "other-table", "below-ext-key"],
)
def test_base_lookup_hook_takes_only_its_own_key(composed, case):
    """底座的页面查找钩子只在表号 2 且项号等于自身钥匙时进自有分支。

    spaf 的行（表 2，项 17）和别的组合都走它里面的原厂逻辑。spaf 的分组号是 0x3E7D，
    与这把钥匙不同，两边的菜单页互不截获。
    """
    import unicorn
    from unicorn import arm64_const

    own_key, own_entry = _decode_lookup_own_key_and_entry(composed)
    assert own_key != 0x3E7D and own_key != 17
    table, row, own_branch = {
        "spaf-row": (2, 17, False),
        "ext-key": (2, own_key, True),
        "other-table": (3, own_key, False),
        "below-ext-key": (2, own_key - 1, False),
    }[case]

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    _map_composed(uc, composed)
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0xA1000800)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, table)
    uc.reg_write(arm64_const.UC_ARM64_REG_X1, row)
    seen = {"own_entry": False}

    def hook(uc_, address, size, user_data):
        if address == own_entry:
            seen["own_entry"] = True
            uc_.emu_stop()

    uc.hook_add(unicorn.UC_HOOK_CODE, hook)
    uc.emu_start(LOOKUP_HOOK_VA, 0x50000000, count=128)
    pc = uc.reg_read(arm64_const.UC_ARM64_REG_PC)
    assert seen["own_entry"] is own_branch
    assert (pc == own_entry) is own_branch  # 进自己分支的用例停在分支入口
    assert (pc == 0x50000000) is (not own_branch)  # 其余用例执行到 ret，回到调用者
    if not own_branch:
        assert uc.reg_read(arm64_const.UC_ARM64_REG_SP) == 0xA1000800
