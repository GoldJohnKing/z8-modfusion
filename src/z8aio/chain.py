"""0x4032E130 三方链合成（实测派生，禁止照抄 r31 链字）。

实测链形态（r17 底座，全部由 derive_chain 从镜像字节推导）：
- 0x4032E130 是 stock 无序言小函数 F（文本解析器）的入口；
  原厂字 d2958909（movz x9）。fenestra 在此挂 b 0x401FF134（吸收型处理器）。
- 链：head（b card-wav 桩入口）→ card-wav 桩（imm12 区间比较 + 重放被换指令，
  落空分支重编码指向 spaf 新入口）→ spaf 入口（分类器命中则吸收+ret；
  落空路径首指令改写为跳解栈跳板）→ 跳板（恢复 spaf 栈帧与原参数，
  跳 fenestra 处理器）→ fenestra（其 id 命中则处理，否则调内部重定位的
  原厂解析器）→ ret 回 F 的调用者。
- card-wav 的 id 区间 [0xC54,0xC69) 与 fenestra 声明区间相撞，迁移到
  [0xEBA,0xECF)（δ=0x266）。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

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

# card-wav id 迁移（实测冲突：其区间落在 fenestra 声明 [0xC52,0xCB6) 内）
CARDWAV_ID_DELTA = 0x266  # [0xC54,0xC69) -> [0xEBA,0xECF)


@dataclass
class ChainSpec:
    head_word: int
    fenestra_handler: int
    cardwav_entry: int
    spaf_entry: int
    cardwav_miss: tuple[int, int]  # (单元内偏移, 新指令字)
    spaf_miss: tuple[int, int]  # (core 内偏移, 新指令字)
    shim: bytes
    shim_va: int
    cardwav_id_delta: int = CARDWAV_ID_DELTA
    fenestra_hook_word: int = 0


def _word(img: bytes | bytearray, off: int) -> int:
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
    num = lambda r: int(r[1:])  # noqa: E731
    is_w = reg.startswith("w")
    base = 0x2A0003E0 if is_w else 0xAA0003E0
    return base | (num(src) << 16) | num(reg)


def _ldp(rt1: str, rt2: str, sp_off: int, writeback: bool = False) -> int:
    """ldp rt1, rt2, [sp, #imm]（signed offset）或 [sp], #imm（后索引写回）。"""
    num = lambda r: int(r[1:])  # noqa: E731
    imm7 = sp_off // 8
    assert -64 <= imm7 < 64
    base = 0xA8C00000 if writeback else 0xA9400000
    return base | ((imm7 & 0x7F) << 15) | (num(rt2) << 10) | (31 << 5) | num(rt1)


def derive_chain(
    base_main: bytes, spaf: SpafLayer, cardwav: CardwavLayer, shim_va: int
) -> ChainSpec:
    """从实测字节推导链参数。任何一步与实测不变式不符即抛错（不猜）。"""
    # 1) fenestra 钩字 → 处理器入口
    fen_word = _word(base_main, CHAIN_OFF)
    fen_handler = _branch_target(fen_word, CHAIN_VA)
    if fen_handler is None:
        raise RuntimeError(f"base hook at {hex(CHAIN_VA)} is not a branch: {fen_word:08x}")

    # 2) card-wav 钩字（in_main 写入的 0x4032E130）→ 桩入口
    cw_hook = [w for w in cardwav.in_main if w.offset == CHAIN_OFF]
    if len(cw_hook) != 1:
        raise RuntimeError("card-wav hook write at chain site not found")
    cw_entry = _branch_target(_word(cw_hook[0].new, 0), CHAIN_VA)
    if cw_entry is None:
        raise RuntimeError("card-wav hook is not a branch")

    # 3) card-wav 桩结构推导：入口两条 cmp（区间下/上界）+ 落空分支（唯一指向
    #    0x4032E134 的分支）
    unit = cardwav.appended[1].new
    unit_off = cardwav.appended[1].offset
    unit_va = VA_BASE + unit_off
    entry_rel = cw_entry - unit_va
    cmp_lo = _word(unit, entry_rel)
    cmp_hi = _word(unit, entry_rel + 8)
    for w, name in ((cmp_lo, "lo"), (cmp_hi, "hi")):
        if (w >> 24) != 0x71:  # cmp (subs) 形态
            raise RuntimeError(f"card-wav stub {name}-bound is not cmp: {w:08x}")
    miss_targets = []
    for off in range(0, len(unit) - 3, 4):
        w = _word(unit, off)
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
    w20, w24, w28 = _word(core, rel + 0x20), _word(core, rel + 0x24), _word(core, rel + 0x28)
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
    prologue = [_word(core, rel + i) for i in range(0x00, 0x20, 4)]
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
        reencode_branch(0x14000000, shim_va + 7 * 4, fen_handler),
    ]
    shim = b"".join(struct.pack("<I", w) for w in shim_words)

    # 6) 链首与两级落空重编码
    spaf_new = spaf  # 已换窗：spaf_entry/core_va 即新地址
    head_word = reencode_branch(0x14000000, CHAIN_VA, cw_entry)
    cw_miss_word = reencode_branch(_word(unit, cw_miss_off), unit_va + cw_miss_off, spaf_entry)
    spaf_miss_word = reencode_branch(0x14000000, core_va + rel + 0x28, shim_va)

    return ChainSpec(
        head_word=head_word,
        fenestra_handler=fen_handler,
        cardwav_entry=cw_entry,
        spaf_entry=spaf_entry,
        cardwav_miss=(cw_miss_off, cw_miss_word),
        spaf_miss=(rel + 0x28, spaf_miss_word),
        shim=shim,
        shim_va=shim_va,
        fenestra_hook_word=fen_word,
    )


def _migrate_cardwav_ids(cardwav: CardwavLayer, delta: int) -> None:
    """card-wav id 迁移：区间比较立即数、基址立即数、表区 word32 全部 +delta。"""
    from .audit.stringids import _imm12_positions, _word32_positions

    unit_w = cardwav.appended[1]
    tables_w = cardwav.appended[0]

    # 单元：imm12 立即数落在旧区间邻域 [0xC4F, 0xC69] 的全部迁移
    unit = bytearray(unit_w.new)
    unit_va = VA_BASE + unit_w.offset
    imm_hits: list[tuple[int, int, int]] = []  # (offset, old_imm, width)
    for off, ins in _iter_unit_instructions(unit, unit_va):
        for token in ins.op_str.split(","):
            token = token.strip()
            if token.startswith("#"):
                try:
                    imm = int(token[1:], 0)
                except ValueError:
                    continue
                if 0xC4F <= imm <= 0xC69:
                    imm_hits.append((off, imm, 12))
    for off, imm, _ in imm_hits:
        w = _word(unit, off)
        new_w = (w & ~0x003FFC00) | ((imm + delta) << 10)
        struct.pack_into("<I", unit, off, new_w)

    # 表区：word32 值在旧区间的迁移（4 对齐逐字过滤）
    tables = bytearray(tables_w.new)
    for i in range(0, len(tables) - 3, 4):
        v = _word(tables, i)
        if 0xC4F <= v <= 0xC69:
            struct.pack_into("<I", tables, i, v + delta)

    cardwav.appended[1] = Write(
        unit_w.offset, unit_w.old, bytes(unit), unit_w.owner, unit_w.tag
    )
    cardwav.appended[0] = Write(
        tables_w.offset, tables_w.old, bytes(tables), tables_w.owner, tables_w.tag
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
