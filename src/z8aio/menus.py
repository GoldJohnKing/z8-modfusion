"""z8-extended 底座的菜单位点校验与 spaf 32 个直通桩钩子剔除。

在 z8-extended C 4.71（含 NFP v0.5.2）底座上：
- 0x403AF53C（menu_navigate）起 0x2000 B 与原厂逐字节一致，底座不挂钩菜单导航；
- 0x403DB694（原厂 menu_page 的首指令）是底座自己的钩子：一个指向 ext_menu_page_lookup
  （0x401B7C2C）的 b，其后 60 B 与原厂逐字节一致。该函数只在表号 2、项号 0x6F01 时走自己的
  分支，其余情况执行原厂的页面查找（表 0xA032B50C8，每项 0x60 B）；
- spaf 的 8 处菜单资产区间（ASSET_RANGES）与底座零交叠，全部直落；
- spaf 的 33 个钩子里仅 0x4032E130（文本解析链位）承担功能，其余 32 个均为 Fenestra-lite 残留
  直通桩（19 个字体、10 个 UI 主循环、1 个系统派发、2 个菜单），在合成第 1 步（换窗重定位之后）
  统一剔除并记入 skipped；
- 32 个被剔除的位点在底座上 28 处等于原厂，4 处由底座自己的钩子占用（PASSTHROUGH_BASE_HOOKS）。
  spaf 不写这 4 处，底座的钩子保留。

本模块是上述规则的机械防线：derive_menu_dispositions 逐项校验，任何一条偏离即构建失败；
drop_passthrough_hooks 精确剔除 32 钩并仅留 0x4032E130。
"""

from __future__ import annotations

import dataclasses
import struct
from dataclasses import dataclass, field

from . import z8ext_base
from .harvest.spaf import SpafLayer
from .writeset import Write, diff_images

VA_BASE = 0x40160000

MENU_PAGE_SITE = 0x403DB694  # 原厂 menu_page 的入口（首指令 cmp w0, #6，原厂字 7100181f）
MENU_PAGE_WINDOW = 64  # 16 条原厂指令
MENU_NAV_SITE = 0x403AF53C
STOCK_BODY_WINDOW = 0x2000  # 已验证的原厂 menu_navigate 纯净窗口

# z8-extended 底座挂在 menu_page 入口的页面查找钩子：0x403DB694 处是一条指向 LOOKUP_HANDLER_VA 的 b
# （底座字 17f76f7c），窗口其余 60 B 等于原厂。处理器是 z8-extended 的 ext_menu_page_lookup
# （挂钩表在 refs/z8-extended/core/pipeline/builder.py:2562）。
LOOKUP_HOOK_VA = 0x403DB694
LOOKUP_HANDLER_VA = z8ext_base.LOOKUP_HANDLER_VA

# 32 个被剔除的 spaf 钩位里由 z8-extended 底座自己的钩子占用的 4 处（原厂字 | 底座字）：
#   0x403DB694  7100181f | 17f76f7c  b   ext_menu_page_lookup，即 LOOKUP_HOOK_VA
#   0x40D60EC8  a9bc63f9 | 17d231f3  b   live_ui_system_dispatch（盘点表位点 z8ext-dispatch）
#   0x40618B84  97f6f9f3 | 97edfa26  bl  pb_ui_wait_wrap
#   0x40618BE0  97f6f97d | 97edf812  bl  pb_ui_poll_wrap
# 这 4 处的规则是「底座的钩子保留，spaf 不写」；其余 28 处必须等于原厂。
PASSTHROUGH_BASE_HOOKS: frozenset[int] = frozenset(
    {0x403DB694, 0x40D60EC8, 0x40618B84, 0x40618BE0}
)

KEEP_HOOK_SITE = 0x4032E130
EXPECTED_PASSTHROUGH_COUNT = 32

# core_lite.bin 中 8 组直通桩相对偏移到首指令字签名（小端 u32，合计 32 钩）
PASSTHROUGH_STUB_SIGNATURES: dict[int, tuple[int, ...]] = {
    0x000: (0x7100181F, 0x54000069, 0xAA1F03E0, 0xD65F03C0),  # fx_z8_menu_page (1)
    0x0C8: (0x14000124,),  # fx_z8_menu_navigate (1)
    0x0CC: (0x1400011B,),  # fx_z8_system_dispatch (1)
    0x0D0: (0x90000008, 0xF942F101, 0xD61F0020),  # fx_native_ui_poll_native (5)
    0x0DC: (0x90000008, 0xF942F500, 0xD61F0000),  # fx_native_ui_wait_native (5)
    0x0E8: (0xD503201F, 0x10002461, 0xAA1F03E0, 0xAA1F03E2),  # fx_z8_font_enter (9)
    0x100: (0xD503201F, 0x100023A1, 0xAA1F03E0, 0x14000041),  # fx_z8_font_leave (9)
    0x110: (0xAA0203E4, 0xAA0103E3, 0xD503201F, 0x100022E1),  # fx_z8_font_line_metrics (1)
}

# spaf 菜单资产（与底座零交叠；derive_menu_dispositions 每次构建复核）
ASSET_RANGES = [
    (0x43279498, 5564, "checkbox 页数据"),
    (0x43A99DD8, 4224, "custom96 行表"),
    (0x43A9AE58, 768, "custom96 事件指针表"),
    (0x44D69D08, 8, "photo custom state callbacks"),
    (0x44D69D30, 8, "photo custom state page"),
    (0x44D69F48, 8, "video custom state callbacks"),
    (0x44D69F70, 8, "video custom state page"),
    (0x43ACDAF0, 0x43AD5770 - 0x43ACDAF0, "行事件记录区（原厂未触碰）"),
]


@dataclass
class MenuDispositions:
    """菜单位点规则与 32 钩直通桩剔除的推导证据。"""

    keep_site: int = KEEP_HOOK_SITE
    dropped_sites: tuple[int, ...] = ()
    evidence: dict = field(default_factory=dict)


def _bt(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def derive_menu_dispositions(
    base_main: bytes,
    stock_main: bytes,
    spaf: SpafLayer,
    banks: list[dict] | None = None,
) -> MenuDispositions:
    """校验 z8-extended 底座的菜单位点规则、8 处菜单资产零交叠及 spaf 32 钩直通桩签名。

    banks 是底座 manifest 的 plan.banks，只用来给被底座改动的钩位标注归属；不给时归属记作 z8ext。
    全部证据写入 evidence 供测试与审计比对；本函数不修改任何层。
    """
    # z8ext_facts 导入本模块（它用 drop_passthrough_hooks 取 32 个钩子），所以在这里导入它
    from . import z8ext_facts

    disp = MenuDispositions()

    # 1) 底座 0x403AF53C 起 0x2000 B 与原厂逐字节一致
    nav_lo = MENU_NAV_SITE - VA_BASE
    if base_main[nav_lo : nav_lo + STOCK_BODY_WINDOW] != stock_main[
        nav_lo : nav_lo + STOCK_BODY_WINDOW
    ]:
        raise RuntimeError(
            f"base {hex(MENU_NAV_SITE)}+{hex(STOCK_BODY_WINDOW)} diverges from stock"
        )
    # 1) 底座 0x403DB694 起 64 B：钩子之后的 60 B 与原厂逐字节一致
    page_lo = LOOKUP_HOOK_VA - VA_BASE
    page_rest = MENU_PAGE_WINDOW - 4
    if base_main[page_lo + 4 : page_lo + MENU_PAGE_WINDOW] != stock_main[
        page_lo + 4 : page_lo + MENU_PAGE_WINDOW
    ]:
        raise RuntimeError(
            f"base {hex(LOOKUP_HOOK_VA)}+4+{page_rest}B diverges from stock"
        )
    # 1) 0x403DB694 的字是指向 LOOKUP_HANDLER_VA 的 b（不是 bl）
    (page_word,) = struct.unpack_from("<I", base_main, page_lo)
    page_target = _bt(page_word, LOOKUP_HOOK_VA)
    if page_word >> 26 != 0x05 or page_target != LOOKUP_HANDLER_VA:
        found = (
            f"a branch to {hex(page_target)}"
            if page_target is not None
            else f"word {page_word:08x}"
        )
        raise RuntimeError(
            f"base {hex(LOOKUP_HOOK_VA)} is not a b to the page lookup handler "
            f"{hex(LOOKUP_HANDLER_VA)}: found {found}"
        )
    disp.evidence["menu_sites"] = {
        "menu_page_len": MENU_PAGE_WINDOW,
        "menu_nav_len": STOCK_BODY_WINDOW,
        "lookup_hook_va": LOOKUP_HOOK_VA,
        "lookup_handler_va": LOOKUP_HANDLER_VA,
        "page_rest_match_stock": True,
        "nav_match_stock": True,
    }

    # 2) ASSET_RANGES 8 处区间与底座零交叠
    base_ws = diff_images(stock_main, base_main, "z8ext")
    for va, n, name in ASSET_RANGES:
        lo = va - VA_BASE
        hi = lo + n
        hits = [w for w in base_ws if w.start < hi and lo < w.end]
        if hits:
            raise RuntimeError(
                f"base writes inside spaf asset {name} at {hex(va)}: {len(hits)}"
            )
    disp.evidence["assets"] = {
        "checked_ranges": len(ASSET_RANGES),
        "base_overlaps": 0,
    }

    # 3) spaf 33 钩：恰 1 条在 KEEP_HOOK_SITE，其余 32 条全部指向 core 直通桩且首指令字吻合签名
    keep_off = KEEP_HOOK_SITE - VA_BASE
    keep_hooks = [h for h in spaf.hooks if h.offset == keep_off]
    if len(keep_hooks) != 1:
        raise RuntimeError(
            f"expected exactly 1 keep hook at {hex(KEEP_HOOK_SITE)}, found {len(keep_hooks)}"
        )
    passthrough_hooks = [h for h in spaf.hooks if h.offset != keep_off]
    if len(passthrough_hooks) != EXPECTED_PASSTHROUGH_COUNT:
        raise RuntimeError(
            f"expected exactly {EXPECTED_PASSTHROUGH_COUNT} passthrough hooks, "
            f"found {len(passthrough_hooks)}"
        )

    core_u = spaf.units["core"]
    core_data = core_u.data
    core_va = core_u.va
    by_core_off: dict[int, int] = {}
    for h in passthrough_hooks:
        va = VA_BASE + h.offset
        if len(h.new) != 4:
            raise RuntimeError(
                f"passthrough hook at {hex(va)} has non-4-byte payload ({len(h.new)} B)"
            )
        word = struct.unpack("<I", h.new)[0]
        target = _bt(word, va)
        if target is None:
            raise RuntimeError(
                f"passthrough hook at {hex(va)} is not a b/bl branch: {word:08x}"
            )
        rel = target - core_va
        sig = PASSTHROUGH_STUB_SIGNATURES.get(rel)
        if sig is None:
            raise RuntimeError(
                f"passthrough hook at {hex(va)} targets unexpected core offset {hex(rel)}"
            )
        if rel + len(sig) * 4 > len(core_data):
            raise RuntimeError(
                f"passthrough stub at core+{hex(rel)} out of core bounds ({len(core_data)} B)"
            )
        actual = struct.unpack_from(f"<{len(sig)}I", core_data, rel)
        if actual != sig:
            raise RuntimeError(
                f"passthrough stub signature mismatch at core+{hex(rel)}: "
                f"got {[f'{w:08x}' for w in actual]}, expected {[f'{w:08x}' for w in sig]}"
            )
        by_core_off[rel] = by_core_off.get(rel, 0) + 1

    if set(by_core_off) != set(PASSTHROUGH_STUB_SIGNATURES):
        missing = sorted(set(PASSTHROUGH_STUB_SIGNATURES) - set(by_core_off))
        raise RuntimeError(
            f"passthrough stub offsets missing from hook set: {[hex(o) for o in missing]}"
        )

    disp.dropped_sites = tuple(VA_BASE + h.offset for h in passthrough_hooks)

    # 3) 32 个被剔除位点在底座上的现状（z8ext_facts.spaf_dropped_hooks_status 的盘点行）：
    #    每一处要么等于原厂，要么 VA 在 PASSTHROUGH_BASE_HOOKS 里（底座的钩子保留，spaf 不写）。
    rows = z8ext_facts.spaf_dropped_hooks_status(stock_main, base_main, banks)
    only_layer = sorted(set(disp.dropped_sites) - {row["va"] for row in rows})
    only_file = sorted({row["va"] for row in rows} - set(disp.dropped_sites))
    if only_layer or only_file:
        raise RuntimeError(
            "dropped passthrough hook sites do not match core-lite-hooks.json: "
            f"only in the spaf layer {[hex(v) for v in only_layer]}, "
            f"only in the hook file {[hex(v) for v in only_file]}"
        )
    base_hook_sites: list[int] = []
    for row in rows:
        if row["status"] == "STOCK":
            continue
        if row["va"] not in PASSTHROUGH_BASE_HOOKS:
            raise RuntimeError(
                f"dropped passthrough hook at {hex(row['va'])} is changed in the base "
                f"and is not a base hook site: owner {row['owner']}, "
                f"base {row['base_hex']}, stock {row['stock_hex']}"
            )
        base_hook_sites.append(row["va"])
    disp.evidence["dropped_hooks"] = rows
    disp.evidence["passthrough_hooks"] = {
        "keep_site": KEEP_HOOK_SITE,
        "dropped_count": len(passthrough_hooks),
        "by_core_off": by_core_off,
        "base_hook_sites": sorted(base_hook_sites),
    }
    return disp


def drop_passthrough_hooks(
    spaf: SpafLayer, dispositions: MenuDispositions | None = None
) -> tuple[SpafLayer, list[Write]]:
    """剔除 32 个直通桩钩子，仅保留 0x4032E130，返回 (新层, 被剔除的 32 条 Write)。

    原层不变；保留数必须恰为 1 且剔除数必须恰为 32，否则抛错。
    """
    keep_off = KEEP_HOOK_SITE - VA_BASE
    kept = [h for h in spaf.hooks if h.offset == keep_off]
    dropped = [h for h in spaf.hooks if h.offset != keep_off]
    if len(kept) != 1:
        raise RuntimeError(
            f"expected exactly 1 keep hook at {hex(KEEP_HOOK_SITE)}, found {len(kept)}"
        )
    if len(dropped) != EXPECTED_PASSTHROUGH_COUNT:
        raise RuntimeError(
            f"expected exactly {EXPECTED_PASSTHROUGH_COUNT} passthrough hooks, "
            f"found {len(dropped)}"
        )
    if dispositions is not None:
        if dispositions.keep_site != KEEP_HOOK_SITE:
            raise RuntimeError(
                f"disposition keep_site mismatch: {hex(dispositions.keep_site)} != {hex(KEEP_HOOK_SITE)}"
            )
        dropped_sites = tuple(VA_BASE + h.offset for h in dropped)
        if dropped_sites != dispositions.dropped_sites:
            raise RuntimeError("dropped passthrough hook sites do not match dispositions")
    return dataclasses.replace(spaf, hooks=kept), dropped
