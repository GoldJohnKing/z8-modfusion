"""0x4032E130 三方链合成（实测派生，禁止照抄旧链字）。

实测链形态（z8-extended 底座，全部由 derive_chain 从镜像字节推导；地址常量在 z8ext_base）：
- 0x4032E130 是 stock 无序言小函数 F（文本解析器）的入口；
  原厂字 d2958909（movz x9）。z8-extended 底座在此挂 b 0x4136CFB8（底座字 1440fba2），
  指向 lut_dial_text（地址常量是 z8ext_base.CHAIN_HANDLER_VA），未命中时再调
  live_ui_menu_text（0x401ED61C，地址常量是 z8ext_base.LIVE_UI_MENU_TEXT_VA）。
- 链：head（b card-wav 桩入口）→ card-wav 桩（imm12 区间比较 + 重放被换指令，
  落空分支重编码指向 spaf 新入口）→ spaf 入口（分类器命中则吸收+ret；
  落空路径首指令改写为跳解栈跳板）→ 跳板（恢复 spaf 栈帧与原参数，
  跳 z8-extended 处理器 0x4136CFB8）→ lut_dial_text（命中 0x1F4B..0x1F4F 返回，
  否则调 live_ui_menu_text 0x401ED61C，命中 0x1F40..0x1F4A 或 0x1F50..0x1F6F 返回；
  未命中时在 0x401FDD80 重放原厂首指令 mov x9,#0xac48，经落空出口 0x401FDD84 跳回
  原厂续行 0x4032E134，该字保持原厂。落空出口的地址常量是 z8ext_base.CHAIN_MISS_EXIT_VA，
  z8ext_base.assert_base_shape 核对它是一条指向 0x4032E134 的 b）→ ret 回 F 的调用者。
- card-wav 的 id 区间 [0xC54,0xC69) 在 r31 起直接与 NFP 区间 [0xC41,0xCB2) 冲突，
  同时保守兼容 r17 时期 fenestra 固定串声明 [0xC52,0xC6C) 与模块页规则，迁移到
  [0xFAE,0xFC3)（δ=0x35A）。新区间按保守兼容规则落在原模块页第 10 页的序号 0 到 20，
  且避开 NFP 与 r31 起保留的区间 R31_ID_CLAIMS（r32 沿用）。
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass

import capstone

from .harvest.cardwav import CardwavLayer
from .harvest.spaf import SpafLayer
from .relocate import reencode_branch
from .writeset import Write

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130
CHAIN_OFF = CHAIN_VA - VA_BASE
STOCK_134_WORD = 0xD299AB88  # 原厂 0x4032E134 的 movz（spaf 落空块首指令应等于它）

MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)

# card-wav id 迁移（r31 起直接冲突方为 NFP [0xC41,0xCB2)，r32 沿用；同时保守兼容 r17 固定串 [0xC52,0xC6C) 规则）
CARDWAV_ID_FIRST = 0xC54  # mark2_discovery_label：cmp w1,#0xc54（Load WAV from card）
CARDWAV_ID_LAST_EXCL = 0xC69  # mark2_discovery_label：cmp w1,#0xc69（上界，不含）
CARDWAV_ID_DELTA = 0x35A  # [0xC54,0xC69) -> [0xFAE,0xFC3)
# 旧区间邻域内的全部立即数命中（v0.1.1 单元与表区，单元内偏移；2026-12-10 实测）
_OLD_LO, _OLD_HI = 0xC4F, 0xC69
_MIGRATE_FAMILY = ("cmp", "add", "sub")  # 32 位加减立即数类：imm12 在位 [21:10]
_CARDWAV_UNIT_ID_HITS = [
    (0x10F8, "cmp", 0xC54),
    (0x1100, "cmp", 0xC69),
    (0x2758, "add", 0xC4F),
    (0x2AA4, "cmp", 0xC54),
    (0x2BAC, "sub", 0xC55),
]
_CARDWAV_TABLE_ID_HITS = [(0xDC, "word32", 0xC54)]
_IMM = re.compile(r"#(-?(?:0x[0-9a-fA-F]+|\d+))")  # 反汇编文本里的第一个立即数


@dataclass
class ChainSpec:
    head_word: int
    base_handler: int
    cardwav_entry: int
    spaf_entry: int
    cardwav_miss: tuple[int, int]  # (单元内偏移, 新指令字)
    spaf_miss: tuple[int, int]  # (core 内偏移, 新指令字)
    shim: bytes
    shim_va: int
    cardwav_id_delta: int = CARDWAV_ID_DELTA
    base_hook_word: int = 0


def _word_at_off(img: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", img, off)[0]


def _branch_target(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def _mov(reg: str, src: str) -> int:
    """mov w/x dst, src（32 位寄存器族）。"""
    num = lambda r: int(r[1:])
    is_w = reg.startswith("w")
    base = 0x2A0003E0 if is_w else 0xAA0003E0
    return base | (num(src) << 16) | num(reg)


def _ldp(rt1: str, rt2: str, sp_off: int, writeback: bool = False) -> int:
    """ldp rt1, rt2, [sp, #imm]（signed offset）或 [sp], #imm（后索引写回）。"""
    num = lambda r: int(r[1:])
    imm7 = sp_off // 8
    assert -64 <= imm7 < 64
    base = 0xA8C00000 if writeback else 0xA9400000
    return base | ((imm7 & 0x7F) << 15) | (num(rt2) << 10) | (31 << 5) | num(rt1)


def derive_chain(
    base_main: bytes, spaf: SpafLayer, cardwav: CardwavLayer, shim_va: int
) -> ChainSpec:
    """从实测字节推导链参数。任何一步与实测不变式不符即抛错（不猜）。"""
    # 1) 底座钩字 → 底座处理器入口
    base_word = _word_at_off(base_main, CHAIN_OFF)
    base_handler = _branch_target(base_word, CHAIN_VA)
    if base_handler is None:
        raise RuntimeError(f"base hook at {hex(CHAIN_VA)} is not a branch: {base_word:08x}")
    # H1 加固：链落空路径最终经底座处理器尾跳重放
    # 原厂首指令、回到 0x4032E134，底座在此必须仍是原厂字。此前 STOCK_134_WORD
    # 只核对 spaf 落空块数据，不核对底座本身。
    if _word_at_off(base_main, CHAIN_OFF + 4) != STOCK_134_WORD:
        raise RuntimeError(
            f"base word at {hex(CHAIN_VA + 4)} is "
            f"{_word_at_off(base_main, CHAIN_OFF + 4):08x}, expected stock "
            f"{STOCK_134_WORD:08x}"
        )

    # 2) card-wav 钩字（in_main 写入的 0x4032E130）→ 桩入口
    cw_hook = [w for w in cardwav.in_main if w.offset == CHAIN_OFF]
    if len(cw_hook) != 1:
        raise RuntimeError("card-wav hook write at chain site not found")
    cw_entry = _branch_target(_word_at_off(cw_hook[0].new, 0), CHAIN_VA)
    if cw_entry is None:
        raise RuntimeError("card-wav hook is not a branch")

    # 3) card-wav 桩结构推导：入口两条 cmp（区间下/上界）+ 落空分支（唯一指向
    #    0x4032E134 的分支）
    unit = cardwav.appended[1].new
    unit_off = cardwav.appended[1].offset
    unit_va = VA_BASE + unit_off
    entry_rel = cw_entry - unit_va
    cmp_lo = _word_at_off(unit, entry_rel)
    cmp_hi = _word_at_off(unit, entry_rel + 8)
    for w, name in ((cmp_lo, "lo"), (cmp_hi, "hi")):
        if (w >> 24) != 0x71:  # cmp (subs) 形态
            raise RuntimeError(f"card-wav stub {name}-bound is not cmp: {w:08x}")
    miss_targets = []
    for off in range(0, len(unit) - 3, 4):
        w = _word_at_off(unit, off)
        tgt = _branch_target(w, unit_va + off)
        if tgt == CHAIN_VA + 4:
            miss_targets.append(off)
    if len(miss_targets) != 1:
        raise RuntimeError(
            f"expected exactly 1 branch to 0x4032E134 in card-wav unit, got {len(miss_targets)}"
        )
    cw_miss_off = miss_targets[0]

    # 4) spaf 入口与落空点推导：入口 = core+0x40；结构不变式：
    #    +0x20 为 bl（内部分类器），+0x24 为 cbnz，+0x28（落空块首指令）
    #    等于原厂 0x4032E134 的字。
    core = spaf.units["core"].data
    core_va = spaf.units["core"].va
    spaf_entry = core_va + 0x40
    rel = spaf_entry - core_va
    w20, w24, w28 = (
        _word_at_off(core, rel + 0x20),
        _word_at_off(core, rel + 0x24),
        _word_at_off(core, rel + 0x28),
    )
    if (w20 >> 26) != 0x25:
        raise RuntimeError(f"spaf entry+0x20 is not bl: {w20:08x}")
    if (w24 >> 24) != 0x35:
        raise RuntimeError(f"spaf entry+0x24 is not cbnz: {w24:08x}")
    if w28 != STOCK_134_WORD:
        raise RuntimeError(
            f"spaf miss-block head {w28:08x} != stock 0x4032E134 word {STOCK_134_WORD:08x}"
        )

    # 5) 解栈跳板（从 spaf 序言实测布局合成）：
    #    +0x00 stp x29,x30,[sp,#-0x30]!   +0x04 stp x22,x21,[sp,#0x10]
    #    +0x08 mov x29,sp                 +0x0c mov w22,w1
    #    +0x10 stp x20,x19,[sp,#0x20]     +0x14 mov x19,x3
    #    +0x18 mov x20,x2                 +0x1c mov w21,w0
    prologue = [_word_at_off(core, rel + i) for i in range(0x00, 0x20, 4)]
    expected = [
        0xA9BD7BFD,  # stp x29,x30,[sp,#-0x30]!
        0xA90157F6,  # stp x22,x21,[sp,#0x10]
        0x910003FD,  # mov x29,sp
        0x2A0103F6,  # mov w22,w1
        0xA9024FF4,  # stp x20,x19,[sp,#0x20]
        0xAA0303F3,  # mov x19,x3
        0xAA0203F4,  # mov x20,x2
        0x2A0003F5,  # mov w21,w0
    ]
    if prologue != expected:
        raise RuntimeError(
            f"spaf prologue pattern mismatch: {[f'{w:08x}' for w in prologue]}"
        )
    shim_words = [
        _mov("w0", "w21"),
        _mov("w1", "w22"),
        _mov("x2", "x20"),
        _mov("x3", "x19"),
        _ldp("x20", "x19", 0x20),
        _ldp("x22", "x21", 0x10),
        _ldp("x29", "x30", 0x30, writeback=True),
        reencode_branch(0x14000000, shim_va + 7 * 4, base_handler),
    ]
    shim = b"".join(struct.pack("<I", w) for w in shim_words)

    # 6) 链首与两级落空重编码（spaf 已换窗：spaf_entry/core_va 即新地址）
    head_word = reencode_branch(0x14000000, CHAIN_VA, cw_entry)
    cw_miss_word = reencode_branch(
        _word_at_off(unit, cw_miss_off), unit_va + cw_miss_off, spaf_entry
    )
    spaf_miss_word = reencode_branch(0x14000000, core_va + rel + 0x28, shim_va)

    return ChainSpec(
        head_word=head_word,
        base_handler=base_handler,
        cardwav_entry=cw_entry,
        spaf_entry=spaf_entry,
        cardwav_miss=(cw_miss_off, cw_miss_word),
        spaf_miss=(rel + 0x28, spaf_miss_word),
        shim=shim,
        shim_va=shim_va,
        base_hook_word=base_word,
    )


@dataclass(frozen=True)
class IdHit:
    offset: int  # 单元或表区内偏移
    mnemonic: str  # cmp / add / sub / word32
    imm: int  # 旧立即数或旧整字值


def migrate_unit_ids(unit: bytes, unit_va: int, delta: int) -> tuple[bytes, list[IdHit]]:
    """迁移单元内的 id 立即数：只改 cmp、add、sub 三类指令的 imm12 位域。

    旧区间邻域 [_OLD_LO, _OLD_HI] 内的立即数才迁移。同一个数若出现在别的编码里
    （movz 的 imm16、访存偏移、其它加减变体），说明单元的形态变了，构建失败，
    不静默跳过。单元里 4 字节对齐的整字落在旧区间（数据形态的 id）同样报错。
    """
    out = bytearray(unit)
    hits: list[IdHit] = []
    for off in range(0, len(unit) - 3, 4):
        if _OLD_LO <= _word_at_off(unit, off) <= _OLD_HI:
            raise RuntimeError(
                f"card-wav unit word32 {hex(_word_at_off(unit, off))} in the old id range at {hex(unit_va + off)}"
            )
    for off, ins in _iter_unit_instructions(unit, unit_va):
        m = _IMM.search(ins.op_str)
        if m is None:
            continue
        imm = int(m.group(1), 0)
        if not (_OLD_LO <= imm <= _OLD_HI):
            continue
        w = _word_at_off(unit, off)
        if ins.mnemonic not in _MIGRATE_FAMILY:
            raise RuntimeError(
                f"card-wav unit id immediate in unexpected encoding at {hex(unit_va + off)}: "
                f"{ins.mnemonic} {ins.op_str}"
            )
        if (w >> 22) & 1:
            raise RuntimeError(f"shifted immediate at {hex(unit_va + off)}: {ins.mnemonic} {ins.op_str}")
        struct.pack_into("<I", out, off, (w & ~0x003FFC00) | ((imm + delta) << 10))
        hits.append(IdHit(off, ins.mnemonic, imm))
    return bytes(out), hits


def migrate_table_ids(tables: bytes, delta: int) -> tuple[bytes, list[IdHit]]:
    """迁移表区里值落在旧区间的 4 字节对齐整字。"""
    out = bytearray(tables)
    hits: list[IdHit] = []
    for i in range(0, len(tables) - 3, 4):
        v = _word_at_off(tables, i)
        if _OLD_LO <= v <= _OLD_HI:
            struct.pack_into("<I", out, i, v + delta)
            hits.append(IdHit(i, "word32", v))
    return bytes(out), hits


def _migrate_cardwav_ids(cardwav: CardwavLayer, delta: int) -> None:
    """card-wav id 迁移：单元内 cmp/add/sub 的 imm12、表区 word32 全部 +delta。

    改写前核对命中清单恰为 v0.1.1 的 5 条单元内指令加表区 1 处；任何多出
    （上游单元变了）或少掉（形态不符）都让构建失败。
    """
    unit_w = cardwav.appended[1]
    tables_w = cardwav.appended[0]

    unit, hits = migrate_unit_ids(unit_w.new, VA_BASE + unit_w.offset, delta)
    got = [(h.offset, h.mnemonic, h.imm) for h in hits]
    if got != _CARDWAV_UNIT_ID_HITS:
        raise RuntimeError(
            f"card-wav unit id touchpoints changed: got {[(hex(o), m, hex(i)) for o, m, i in got]}"
        )
    tables, thits = migrate_table_ids(tables_w.new, delta)
    tgot = [(h.offset, h.mnemonic, h.imm) for h in thits]
    if tgot != _CARDWAV_TABLE_ID_HITS:
        raise RuntimeError(
            f"card-wav table id touchpoints changed: got {[(hex(o), m, hex(i)) for o, m, i in tgot]}"
        )

    cardwav.appended[1] = Write(
        unit_w.offset, unit_w.old, unit, unit_w.owner, unit_w.tag
    )
    cardwav.appended[0] = Write(
        tables_w.offset, tables_w.old, tables, tables_w.owner, tables_w.tag
    )


def _iter_unit_instructions(data: bytes, base_va: int):
    for off in range(0, len(data) - 3, 4):
        for ins in MD.disasm(data[off : off + 4], base_va + off):
            if ins.address == base_va + off and ins.size == 4:
                yield off, ins
            break


def apply_chain(
    base_img: bytearray, spaf: SpafLayer, cardwav: CardwavLayer, spec: ChainSpec
) -> None:
    """应用链：底座只改 0x4032E130 一个字；两级落空重编码；跳板就位；
    card-wav id 迁移。spaf/cardwav 的单元数据就地修改。"""
    # 1) 链首（底座唯一改动）
    struct.pack_into("<I", base_img, CHAIN_OFF, spec.head_word)

    # 2) spaf 落空重编码（core 数据）
    core = spaf.units["core"]
    data = bytearray(core.data)
    off, word = spec.spaf_miss
    struct.pack_into("<I", data, off, word)
    spaf.units["core"] = type(core)(core.name, core.file_offset, core.va, bytes(data))

    # 3) card-wav 落空重编码 + id 迁移（单元数据）
    _migrate_cardwav_ids(cardwav, spec.cardwav_id_delta)
    unit_w = cardwav.appended[1]
    unit = bytearray(unit_w.new)
    off, word = spec.cardwav_miss
    struct.pack_into("<I", unit, off, word)
    cardwav.appended[1] = Write(unit_w.offset, unit_w.old, bytes(unit), unit_w.owner, unit_w.tag)

    # 4) 跳板就位（底座零区，shim_va 由调用方选自空闲窗）
    shim_off = spec.shim_va - VA_BASE
    region = bytes(base_img[shim_off : shim_off + len(spec.shim)])
    if any(region):
        raise RuntimeError(f"shim region not zero at {hex(spec.shim_va)}")
    base_img[shim_off : shim_off + len(spec.shim)] = spec.shim
