"""menu 双派发器位点处置（实测派生：无需链，spaf 钩剔除，R4 保 fenestra）。

实测依据（docs/analysis/menus-r17.md 第 8 条，2026-12-09 修订）：

- 0x403DB694（fx_z8_menu_page，stock 叶子函数入口，前一条指令即上一函数
  的 ret）：fenestra 处理器是吸收型重实现——page 2 的 w1 低 16 位
  ∈ [0x7000,0x9500) 特殊 id 族（上界 = FX_NATIVE_EXTENSION_PAGE_LIMIT）
  + 其余输入的忠实表派发（页表 0xA032B50C8、
  空检查、w0>6 → 0）。spaf v36-lite 处理器（core+0x0）是 v35（内含
  Fenestra 菜单）去 Fenestra 化后的 stock 等价重实现：同表派发、同空
  检查、w0>6 → 0，无任何 spaf 专属行为。spaf 处理器行为被 fenestra
  处理器严格包含。
- 0x403AF53C（fx_z8_menu_navigate，stock 函数入口，序言 4 指令）：
  fenestra 处理器只对 w0 ∈ [0x7000,0x9500) 走特殊路径（br 0x403AD6A4），
  其余经 0x401D6020 的序言重放 veneer 跳回 stock 本体 0x403AF54C；
  spaf 处理器（core+0xC8 → core 尾部）是同构的序言重放 veneer，同样
  跳 0x403AF54C。两条回退路径的序言重放逐字相等、落点相同。
- spaf 勾选页不依赖两位点上的任何 spaf 专属代码：行数据经 custom96
  行表 span（0x43A99DD8）直落、行选择经事件指针表（0x43A9AE58）→
  stock 事件记录（{key, handler}）→ 行事件处理器 0x403B1BB0 以
  ``mov w0,#0x68D; b 0x403AF53C`` 尾调用（0x68D 是进入焦点行子项的
  通用命令，不是状态号）→ stock 本体经 0x403DBCA8 从运行期页链表
  解析目标状态（spaf 勾选页为 0x1AB）→ custom state 记录
  （0x44D69D08/D30/F48/F70，spaf 已改指向勾选页数据）。全部菜单资产
  区间 fenestra 零写入。
- 处置：两位点跳过 spaf 钩、保 fenestra 钩（底座零改动）。对账表
  原「R2 待深链」两条据此改为 R4。

本模块是这两条对账处置的机械防线：derive_menu_dispositions 从镜像
字节推导并断言上述全部结构不变式（任何一条不符即构建失败），
drop_menu_hooks 输出剔除两钩后的层。全量对账合成（含写序）归 compose
（Task 15）。
"""

from __future__ import annotations

import dataclasses
import struct
from dataclasses import dataclass, field

import capstone

from .harvest.spaf import SpafLayer
from .writeset import diff_images

VA_BASE = 0x40160000

MENU_PAGE_SITE = 0x403DB694
MENU_NAV_SITE = 0x403AF53C
MENU_SITES = (MENU_PAGE_SITE, MENU_NAV_SITE)

# fenestra 侧结构（全部由 derive 从 base 字节推导后与这些实测锚点比对）
FEN_PAGE_VENEER = 0x401EC564  # menu_page 处理器 veneer 链头
FEN_NAV_HANDLER = 0x401CC7CC  # menu_navigate 处理器入口
NAV_FALLBACK_VENEER = 0x401D6020  # fenestra 回退序言重放 veneer
NAV_STOCK_CONT = 0x403AF54C  # stock navigate 本体首指令（序言后第一条）
NAV_SPECIAL_TARGET = 0x403AD6A4  # fenestra 特殊导航目标（stock 函数）
PAGE_TABLE = 0xA032B50C8
PAGE_BOUND = 6
SPECIAL_LO, SPECIAL_HI = 0x7000, 0x9500  # sub #7,lsl#12 + lsr #8 + cmp #0x24；上界 = FX_NATIVE_EXTENSION_PAGE_LIMIT
STOCK_BODY_WINDOW = 0x2000  # 已验证的 stock 本体纯净窗口

# spaf 侧结构（层内偏移）
SPAF_PAGE_HANDLER_OFF = 0x0
SPAF_NAV_HANDLER_OFF = 0xC8

# spaf 菜单资产（与 fenestra 零交叠已实测；derive 内再验一次）
ASSET_RANGES = [
    (0x43279498, 5564, "checkbox 页数据"),
    (0x43A99DD8, 4224, "custom96 行表"),
    (0x43A9AE58, 768, "custom96 事件指针表"),
    (0x44D69D08, 8, "photo custom state callbacks"),
    (0x44D69D30, 8, "photo custom state page"),
    (0x44D69F48, 8, "video custom state callbacks"),
    (0x44D69F70, 8, "video custom state page"),
    (0x43ACDAF0, 0x43AD5770 - 0x43ACDAF0, "行事件记录区（stock 双方未触碰）"),
]

MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)


@dataclass
class MenuDispositions:
    """两位点的处置判定与推导证据。"""

    sites: tuple[int, ...] = MENU_SITES
    fenestra_words: dict[int, int] = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)


def _word(img: bytes | bytearray, va: int) -> int:
    return struct.unpack_from("<I", img, va - VA_BASE)[0]


def _bt(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def _disasm_one(img: bytes, va: int):
    for ins in MD.disasm(img[va - VA_BASE : va - VA_BASE + 4], va):
        return ins
    return None


def _movz_const(
    img: bytes, va: int, window_words: int, reg: str
) -> int | None:
    """从窗口内的 movz/movk 序列重建常量（允许中间穿插其它指令）。

    只收集写 ``reg`` 的 mov/movz（shift 0）与 movk（shift>0）各档一次；
    重建值错误由调用方的锚点断言拦截。
    """
    value = 0
    got = 0
    seen_shifts: set[int] = set()
    for i in range(window_words):
        ins = _disasm_one(img, va + i * 4)
        if ins is None or ins.mnemonic not in ("mov", "movz", "movk"):
            continue
        if not ins.op_str.startswith(reg + ","):
            continue
        body = ins.op_str[len(reg) + 1 :]
        parts = [p.strip() for p in body.split(",")]
        try:
            imm = int(parts[0].lstrip("#"), 0)
        except (ValueError, IndexError):
            continue
        shift = 0
        if len(parts) == 2 and parts[1].startswith("lsl #"):
            shift = int(parts[1][5:], 0)
        elif len(parts) != 1:
            continue
        if shift in seen_shifts:
            continue
        if shift == 0:
            if ins.mnemonic not in ("mov", "movz"):
                continue
            seen_shifts.add(0)
            value |= imm
            got += 1
        else:
            if ins.mnemonic != "movk":
                continue
            seen_shifts.add(shift)
            value |= imm << shift
            got += 1
    return value if got else None


def _follow_veneers(img: bytes, va: int, max_hops: int = 4) -> tuple[int, int]:
    """沿纯 b veneer 链走到第一个非 b 指令；返回 (终点, 跳数)。"""
    cur = va
    for hops in range(max_hops + 1):
        w = _word(img, cur)
        tgt = _bt(w, cur)
        if tgt is None:
            return cur, hops
        cur = tgt
    raise RuntimeError(f"veneer chain too long from {hex(va)}")


def derive_menu_dispositions(
    base_main: bytes, stock_main: bytes, spaf: SpafLayer
) -> MenuDispositions:
    """从实测字节推导两位点处置；任何结构不变式不符即抛错。

    全部证据写入 evidence 供测试与文档比对；本函数不修改任何层。
    """
    disp = MenuDispositions()
    ev_page: dict = {}
    ev_nav: dict = {}
    disp.evidence["menu_page"] = ev_page
    disp.evidence["menu_navigate"] = ev_nav

    # ---------- menu_page：fenestra 处理器 ----------
    fen_word = _word(base_main, MENU_PAGE_SITE)
    if _bt(fen_word, MENU_PAGE_SITE) is None:
        raise RuntimeError(
            f"base {hex(MENU_PAGE_SITE)} is not a branch: {fen_word:08x}"
        )
    disp.fenestra_words[MENU_PAGE_SITE] = fen_word
    fen_entry = _bt(fen_word, MENU_PAGE_SITE)
    if fen_entry != FEN_PAGE_VENEER:
        raise RuntimeError(
            f"menu_page fenestra entry {hex(fen_entry)} != {hex(FEN_PAGE_VENEER)}"
        )
    ev_page["fenestra_entry"] = fen_entry

    handler, hops = _follow_veneers(base_main, fen_entry)
    ins0 = _disasm_one(base_main, handler)
    if ins0 is None or ins0.mnemonic != "stp" or "x29, x30" not in ins0.op_str:
        raise RuntimeError(
            f"menu_page handler head is not stp x29,x30 at {hex(handler)}: "
            f"{ins0.mnemonic if ins0 else 'undecodable'}"
        )
    body_word = _word(base_main, handler + 4)
    body = _bt(body_word, handler + 4)
    if body is None:
        raise RuntimeError(f"menu_page handler lacks body jump at {hex(handler + 4)}")
    ev_page["handler"] = handler
    ev_page["veneer_hops"] = hops
    ev_page["body"] = body

    # 体首：str x21,[sp,#0x10]（帧布局锚点）
    ins = _disasm_one(base_main, body)
    if ins is None or ins.mnemonic != "str" or "x21, [sp, #0x10]" != ins.op_str:
        raise RuntimeError(f"menu_page body head mismatch at {hex(body)}")

    # 页界：body+0x9C = cmp w20,#6
    ins = _disasm_one(base_main, body + 0x9C)
    if (
        ins is None
        or ins.mnemonic != "cmp"
        or ins.op_str != f"w20, #{PAGE_BOUND}"
    ):
        raise RuntimeError(
            f"menu_page page bound mismatch: {ins.op_str if ins else 'undecodable'}"
        )
    ev_page["page_bound"] = PAGE_BOUND

    # 表派发：movz/movk x9 → 0xA032B50C8（窗口内穿插重建）
    table = _movz_const(base_main, body + 0xA4, 6, "x9")
    if table != PAGE_TABLE:
        raise RuntimeError(f"menu_page table const mismatch: {hex(table or 0)}")
    ev_page["page_table"] = PAGE_TABLE
    # 空检查：扫描 body..body+0x100 找 ldr x9,[x9, w20, uxtw #3] 与 csel
    found_ldr = found_csel = False
    for off in range(0, 0x100, 4):
        i = _disasm_one(base_main, body + off)
        if i is None:
            continue
        if i.mnemonic == "ldr" and "w20, uxtw #3]" in i.op_str:
            found_ldr = True
        if i.mnemonic == "csel" and "xzr" in i.op_str:
            found_csel = True
    if not (found_ldr and found_csel):
        raise RuntimeError("menu_page fenestra dispatch lacks ldr/csel null-check")
    ev_page["has_null_check"] = True

    # 特殊 id 族：体首 bl 上下文后 cmp w20,#2；w19 - #0x7000 的区间判断
    ins = _disasm_one(base_main, body + 0x1C)
    if ins is None or ins.mnemonic != "cmp" or ins.op_str != "w20, #2":
        raise RuntimeError("menu_page special-page check (cmp w20,#2) missing")
    ins = _disasm_one(base_main, body + 0x20)
    if ins is None or ins.mnemonic != "sub" or ins.op_str != "w8, w19, #7, lsl #12":
        raise RuntimeError("menu_page special range base (sub w8,w19,#0x7000) missing")
    ins = _disasm_one(base_main, body + 0x28)
    if ins is None or ins.mnemonic != "lsr" or ins.op_str != "w9, w8, #8":
        raise RuntimeError("menu_page special range shift (lsr w9,w8,#8) missing")
    ins = _disasm_one(base_main, body + 0x2C)
    if ins is None or ins.mnemonic != "cmp" or ins.op_str != "w9, #0x24":
        raise RuntimeError("menu_page special range width (cmp #0x24) missing")
    ev_page["special_page"] = 2
    ev_page["special_lo"], ev_page["special_hi"] = SPECIAL_LO, SPECIAL_HI

    # ---------- menu_page：spaf 处理器（core+0x0）与行为包含 ----------
    page_hook = [h for h in spaf.hooks if h.offset == MENU_PAGE_SITE - VA_BASE]
    if len(page_hook) != 1:
        raise RuntimeError(f"spaf menu_page hook writes: {len(page_hook)}")
    core = spaf.units["core"].data
    core_va = spaf.units["core"].va
    # 单元数据 → 虚拟镜像（前缀补零到 VA_BASE 基准），统一用 VA 寻址
    core_img = b"\x00" * (core_va - VA_BASE) + bytes(core)
    spaf_entry = _bt(struct.unpack("<I", page_hook[0].new)[0], MENU_PAGE_SITE)
    if spaf_entry is None or spaf_entry != core_va + SPAF_PAGE_HANDLER_OFF:
        raise RuntimeError(
            f"spaf menu_page hook target {hex(spaf_entry or 0)} != core+0"
        )
    ev_page["spaf_handler_off"] = SPAF_PAGE_HANDLER_OFF
    ins = _disasm_one(core_img, core_va)
    if ins is None or ins.mnemonic != "cmp" or ins.op_str != f"w0, #{PAGE_BOUND}":
        raise RuntimeError("spaf menu_page head is not cmp w0,#6")
    ins = _disasm_one(core_img, core_va + 4)
    if ins is None or ins.mnemonic != "b.ls":
        raise RuntimeError("spaf menu_page lacks b.ls dispatch gate")
    ins = _disasm_one(core_img, core_va + 8)
    if ins is None or ins.mnemonic != "mov" or ins.op_str != "x0, xzr":
        raise RuntimeError("spaf menu_page w0>6 miss is not mov x0,xzr")
    ins = _disasm_one(core_img, core_va + 0xC)
    if ins is None or ins.mnemonic != "ret":
        raise RuntimeError("spaf menu_page miss does not ret")
    # spaf 表常量与空检查（movz/movk 穿插重建）
    spaf_table = _movz_const(core_img, core_va + 0x14, 6, "x9")
    if spaf_table != PAGE_TABLE:
        raise RuntimeError(f"spaf menu_page table const mismatch: {hex(spaf_table or 0)}")
    found_csel_spaf = any(
        (i := _disasm_one(core_img, core_va + off))
        and i.mnemonic == "csel"
        and "xzr" in i.op_str
        for off in range(0, 0x40, 4)
    )
    if not found_csel_spaf:
        raise RuntimeError("spaf menu_page lacks csel null-check")
    ev_page["spaf_page_bound"] = PAGE_BOUND
    ev_page["spaf_page_table"] = PAGE_TABLE
    ev_page["spaf_has_null_check"] = True
    # 行为包含：页界、表、空检查全部一致；spaf 无 0x7000 特殊族（无专属行为）
    has_special = any(
        (i := _disasm_one(core_img, core_va + off)) and i.mnemonic == "sub"
        and i.op_str.endswith("#7, lsl #12")
        for off in range(0, 0x40, 4)
    )
    if has_special:
        raise RuntimeError("spaf lite menu_page unexpectedly has special id family")
    ev_page["subsumed"] = (
        ev_page["spaf_page_bound"] == ev_page["page_bound"]
        and ev_page["spaf_page_table"] == ev_page["page_table"]
        and ev_page["spaf_has_null_check"]
    )

    # ---------- menu_navigate：fenestra 处理器 ----------
    fen_word = _word(base_main, MENU_NAV_SITE)
    if _bt(fen_word, MENU_NAV_SITE) is None:
        raise RuntimeError(
            f"base {hex(MENU_NAV_SITE)} is not a branch: {fen_word:08x}"
        )
    disp.fenestra_words[MENU_NAV_SITE] = fen_word
    fen_handler = _bt(fen_word, MENU_NAV_SITE)
    if fen_handler != FEN_NAV_HANDLER:
        raise RuntimeError(
            f"menu_navigate fenestra handler {hex(fen_handler)} != {hex(FEN_NAV_HANDLER)}"
        )
    ev_nav["fenestra_handler"] = fen_handler

    # 特殊区间：sub w8,w0,#0x7000；lsr #8；cmp #0x24（→ [0x7000,0x9500)）
    ins = _disasm_one(base_main, fen_handler)
    if ins is None or ins.mnemonic != "sub" or ins.op_str != "w8, w0, #7, lsl #12":
        raise RuntimeError("menu_navigate special range base missing")
    ins = _disasm_one(base_main, fen_handler + 0x8)
    if ins is None or ins.mnemonic != "lsr" or ins.op_str != "w8, w8, #8":
        raise RuntimeError("menu_navigate special range shift (lsr w8,w8,#8) missing")
    ins = _disasm_one(base_main, fen_handler + 0xC)
    if ins is None or ins.mnemonic != "cmp" or ins.op_str != "w8, #0x24":
        raise RuntimeError("menu_navigate special range width missing")
    ev_nav["special_lo"], ev_nav["special_hi"] = SPECIAL_LO, SPECIAL_HI

    # 特殊路径目标：mov w2,#0xd6a4; movk w2,#0x403a,lsl#16 → 0x403AD6A4
    special = _movz_const(base_main, fen_handler + 0x14, 4, "w2")
    if special != NAV_SPECIAL_TARGET:
        raise RuntimeError(
            f"menu_navigate special target {hex(special or 0)} != {hex(NAV_SPECIAL_TARGET)}"
        )
    ev_nav["special_target"] = NAV_SPECIAL_TARGET
    ins = _disasm_one(base_main, fen_handler + 0x20)
    if ins is None or ins.mnemonic != "br" or ins.op_str != "x2":
        raise RuntimeError("menu_navigate special path is not br x2")

    # 回退 veneer：b 0x401D6020；序言重放 4 指令 == stock 入口 16 字节；
    # ldr x16 + br x16；字面量 = 0x403AF54C
    ins = _disasm_one(base_main, fen_handler + 0x28)
    if ins is None or ins.mnemonic != "b":
        raise RuntimeError("menu_navigate lacks fallback branch")
    fallback = _bt(_word(base_main, fen_handler + 0x28), fen_handler + 0x28)
    if fallback != NAV_FALLBACK_VENEER:
        raise RuntimeError(
            f"menu_navigate fallback {hex(fallback or 0)} != {hex(NAV_FALLBACK_VENEER)}"
        )
    ev_nav["fallback_veneer"] = fallback
    if base_main[fallback - VA_BASE : fallback - VA_BASE + 0x10] != stock_main[
        MENU_NAV_SITE - VA_BASE : MENU_NAV_SITE - VA_BASE + 0x10
    ]:
        raise RuntimeError("fenestra fallback prologue replay != stock entry bytes")
    ins = _disasm_one(base_main, fallback + 0x10)
    if ins is None or ins.mnemonic != "ldr" or not ins.op_str.startswith("x16, #"):
        raise RuntimeError("fallback veneer lacks ldr x16 literal")
    ins = _disasm_one(base_main, fallback + 0x14)
    if ins is None or ins.mnemonic != "br" or ins.op_str != "x16":
        raise RuntimeError("fallback veneer lacks br x16")
    literal_va = fallback + 0x18
    literal = struct.unpack_from("<Q", base_main, literal_va - VA_BASE)[0]
    if literal != NAV_STOCK_CONT:
        raise RuntimeError(
            f"fallback literal {hex(literal)} != stock continuation {hex(NAV_STOCK_CONT)}"
        )
    ev_nav["fallback_literal"] = literal
    ev_nav["stock_body_window"] = STOCK_BODY_WINDOW

    # ---------- menu_navigate：spaf 处理器（core+0xC8 → 尾部 veneer）----------
    nav_hook = [h for h in spaf.hooks if h.offset == MENU_NAV_SITE - VA_BASE]
    if len(nav_hook) != 1:
        raise RuntimeError(f"spaf menu_navigate hook writes: {len(nav_hook)}")
    spaf_nav = _bt(struct.unpack("<I", nav_hook[0].new)[0], MENU_NAV_SITE)
    if spaf_nav is None or spaf_nav != core_va + SPAF_NAV_HANDLER_OFF:
        raise RuntimeError(
            f"spaf menu_navigate hook target {hex(spaf_nav or 0)} != core+0xC8"
        )
    ev_nav["spaf_handler_off"] = SPAF_NAV_HANDLER_OFF
    tail_rel = _bt(struct.unpack_from("<I", core, SPAF_NAV_HANDLER_OFF)[0], spaf_nav)
    if tail_rel is None:
        raise RuntimeError("spaf menu_navigate head is not a branch")
    if not (core_va <= tail_rel < core_va + len(core)):
        raise RuntimeError(f"spaf nav branch escapes core: {hex(tail_rel)}")
    ev_nav["spaf_tail_off"] = tail_rel - core_va
    # 尾部：序言重放 4 指令 == stock 入口 16 字节；ldr x16 + br；字面量
    if core[tail_rel - core_va : tail_rel - core_va + 0x10] != stock_main[
        MENU_NAV_SITE - VA_BASE : MENU_NAV_SITE - VA_BASE + 0x10
    ]:
        raise RuntimeError("spaf nav prologue replay != stock entry bytes")
    ins = _disasm_one(core_img, tail_rel + 0x10)
    if ins is None or ins.mnemonic != "ldr" or not ins.op_str.startswith("x16, #"):
        raise RuntimeError("spaf nav veneer lacks ldr x16 literal")
    ins = _disasm_one(core_img, tail_rel + 0x14)
    if ins is None or ins.mnemonic != "br" or ins.op_str != "x16":
        raise RuntimeError("spaf nav veneer lacks br x16")
    spaf_literal = struct.unpack_from(
        "<Q", core, tail_rel - core_va + 0x18
    )[0]
    if spaf_literal != NAV_STOCK_CONT:
        raise RuntimeError(
            f"spaf nav literal {hex(spaf_literal)} != {hex(NAV_STOCK_CONT)}"
        )
    ev_nav["spaf_literal"] = spaf_literal
    # 同构包含：两条回退 veneer 序言重放逐字相等且落点相同
    ev_nav["subsumed"] = (
        base_main[fallback - VA_BASE : fallback - VA_BASE + 0x10]
        == core[tail_rel - core_va : tail_rel - core_va + 0x10]
        and spaf_literal == ev_nav["fallback_literal"]
    )

    # ---------- 本体纯净 ----------
    lo = NAV_STOCK_CONT - VA_BASE
    if base_main[lo : lo + STOCK_BODY_WINDOW] != stock_main[lo : lo + STOCK_BODY_WINDOW]:
        raise RuntimeError("stock navigate body modified in base")
    lo = MENU_PAGE_SITE + 4 - VA_BASE
    if base_main[lo : lo + 0x38] != stock_main[lo : lo + 0x38]:
        raise RuntimeError("stock menu_page body modified in base")

    # ---------- 菜单资产零交叠 ----------
    fen_ws = diff_images(stock_main, base_main, "fenestra")
    for va, n, name in ASSET_RANGES:
        lo = va - VA_BASE
        hits = [w for w in fen_ws if lo <= w.offset < lo + n]
        if hits:
            raise RuntimeError(
                f"fenestra writes inside spaf asset {name} at {hex(va)}: {len(hits)}"
            )
    disp.evidence["assets"] = {
        "checked_ranges": len(ASSET_RANGES),
        "fenestra_overlaps": 0,
    }
    return disp


def drop_menu_hooks(spaf: SpafLayer, dispositions: MenuDispositions | None = None) -> SpafLayer:
    """剔除两位点的 spaf 钩写入，返回新层（原层不变）。

    必须先经 derive_menu_dispositions 验证（或显式传入其结果）；
    剔除数量恰为 2，任何多余/缺失即抛错。
    """
    if dispositions is not None and dispositions.sites != MENU_SITES:
        raise RuntimeError("disposition sites mismatch")
    offs = {site - VA_BASE for site in MENU_SITES}
    hits = [h for h in spaf.hooks if h.offset in offs]
    if len(hits) != 2:
        raise RuntimeError(f"expected exactly 2 menu hooks, found {len(hits)}")
    kept = [h for h in spaf.hooks if h.offset not in offs]
    return dataclasses.replace(spaf, hooks=kept)
