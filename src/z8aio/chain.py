"""0x4032E130 文本链合成（实测派生，禁止照抄旧链字）。

实测链形态（z8-extended 底座，内置 card-wav，全部由 derive_chain 从镜像字节推导）：
- 0x4032E130 是 stock 无序言小函数 F（文本解析器）的入口；原厂字 d2958909（movz x9）。
- z8-extended 底座在此挂钩指向 lut_dial_text（z8ext_base.CHAIN_HANDLER_VA），未命中时
  串联内置的 card_wav_text（处理 0xFAE..0xFC2，地址常量 z8ext_base.CARD_WAV_TEXT_VA），
  再串联 live_ui_menu_text（z8ext_base.LIVE_UI_MENU_TEXT_VA），未命中时重放原厂首指令
  并经落空出口 0x401FDD84 跳回原厂续行 0x4032E134。
- 合成后的链：head（b spaf 入口）→ spaf 入口（分类器命中 0xFAD 则吸收+ret；落空路径首指令
  改写为跳解栈跳板）→ 跳板（恢复 spaf 栈帧与原参数，跳 z8-extended 处理器
  z8ext_base.CHAIN_HANDLER_VA）→ lut_dial_text → card_wav_text → live_ui_menu_text
  → 0x4032E134 → ret 回 F 的调用者。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .harvest.spaf import SpafLayer
from .relocate import reencode_branch

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130
CHAIN_OFF = CHAIN_VA - VA_BASE
STOCK_134_WORD = 0xD299AB88  # 原厂 0x4032E134 的 movz（spaf 落空块首指令应等于它）

# 内建于 z8-extended 的 card-wav 菜单标签区间 [0xFAE, 0xFC3)（21 个 id）
CARDWAV_NEW_ID_FIRST = 0xFAE
CARDWAV_NEW_ID_LAST_EXCL = 0xFC3


@dataclass
class ChainSpec:
    base_handler: int  # 底座 0x4032E130 指向的处理器 VA（lut_dial_text）
    spaf_entry: int  # spaf 入口 VA（core+0x40）
    shim_va: int  # 解栈跳板 VA（32 字节）
    head_word: int  # 0x4032E130 链首字（b spaf_entry）
    spaf_miss: tuple[int, int]  # (core 内偏移, b shim_va 编码字)
    shim: bytes  # 32 字节解栈跳板


def _word_at_off(data: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", data, off)[0]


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


def derive_chain(base_main: bytes, spaf: SpafLayer, shim_va: int) -> ChainSpec:
    """从实测字节推导链参数。任何一步与实测不变式不符即抛错（不猜）。"""
    # 1) 底座钩字 → 底座处理器入口
    base_word = _word_at_off(base_main, CHAIN_OFF)
    base_handler = _branch_target(base_word, CHAIN_VA)
    if base_handler is None:
        raise RuntimeError(f"base hook at {hex(CHAIN_VA)} is not a branch: {base_word:08x}")
    if _word_at_off(base_main, CHAIN_OFF + 4) != STOCK_134_WORD:
        raise RuntimeError(
            f"base word at {hex(CHAIN_VA + 4)} is "
            f"{_word_at_off(base_main, CHAIN_OFF + 4):08x}, expected stock "
            f"{STOCK_134_WORD:08x}"
        )

    # 2) spaf 入口与落空点推导：入口 = core+0x40；结构不变式：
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

    # 3) 解栈跳板（从 spaf 序言实测布局合成）：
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

    # 4) 链首与 spaf 落空重编码
    head_word = reencode_branch(0x14000000, CHAIN_VA, spaf_entry)
    spaf_miss_word = reencode_branch(0x14000000, spaf_entry + 0x28, shim_va)
    return ChainSpec(
        base_handler=base_handler,
        spaf_entry=spaf_entry,
        shim_va=shim_va,
        head_word=head_word,
        spaf_miss=(rel + 0x28, spaf_miss_word),
        shim=shim,
    )


def apply_chain(image: bytearray, spaf: SpafLayer, spec: ChainSpec) -> None:
    """把推导出的链应用到镜像与 spaf 层数据（就地修改）。"""
    shim_off = spec.shim_va - VA_BASE
    if any(image[shim_off : shim_off + len(spec.shim)]):
        raise RuntimeError(f"shim destination {hex(spec.shim_va)} is not zero")
    image[shim_off : shim_off + len(spec.shim)] = spec.shim
    struct.pack_into("<I", image, CHAIN_OFF, spec.head_word)

    core = bytearray(spaf.units["core"].data)
    struct.pack_into("<I", core, spec.spaf_miss[0], spec.spaf_miss[1])
    spaf.units["core"].data = bytes(core)
