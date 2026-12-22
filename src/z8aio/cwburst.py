"""card-wav 连拍修复：循环连拍 kind 集合扩展 + 尾段释放点迁移。

独立逆向依据（Z8 C 3.11 原厂 MAIN 反汇编 + z8-qemu 运行时取证，全链路不依赖
外部结论；详见 docs/analysis/cardwav-burst.md）：

原厂快门声请求链路（声音服务 AudApMu3 区）：

- 播放 worker 0x40E3133C 有三个调用包装：0x40E312D8（单张，返回 0x40E31308）、
  0x40E31494（循环，返回 0x40E314A8，args[1] 透传、args[2]=0）、0x40E314D0
  （带预算循环，返回 0x40E31514，查表 0x43FB7990、args[2]=预算）。
- kind 生产者 0x40F9CDA0：读快门音类型 DS 0x02006101（0..4 = A..E）与
  DS 0x00002126（值==6 时走 66ms 预算路径）。正常路径 kind =
  0xA029CAC20[type]，预算路径 kind = 0xA029CAC40[type]。两张表开机初始化，
  z8-qemu 引导后实测为 {6,13,17,21,25} 与 {0,10,14,18,22}。
- 分派器 0x40F9CE60：预算非零走 0x40E314D0；预算为零时按位掩码 0x2222040
  （= kinds {6,13,17,21,25}，movz #0x2040 + movk #0x222 构造于 0x40F9CEAC）
  命中走 0x40E31494 → m2_api（caller=0x40E314A8、args[1]=0、args[2]=0），
  kind==0 也走同包装；未命中走单张包装。

card-wav v0.1.1 缺陷：m2_api 对 caller==0x40E314A8 只认 kind 6（两处
`args[0]==6`，编译为 0x44F6C3D8/0x44F6C44C 的 `cmp x8,#6`）。快门音类型
B/C/D/E 的循环连拍请求（kinds 13/17/21/25）落在 `return 0`，自定义声不接管。
另 0x44F6C454 的 `mov w11,#6` 是该分支上的常量传播产物（slot 与 p->kind 的
取值），只改比较不改它会令槽 kind 与原生通知携带的实际 kind 失配。

修复一（kind 集合扩展）：两处 `cmp x8,#6` 换成跳往本层跳板的 b；跳板做与
原厂分派一致的位掩码成员测试，产回与 `cmp x8,#6` 等价的标志位后回到原
b.ne；`mov w11,#6` 换回 `ldr w11,[x0]`（源码 `s->kind=(uint32_t)args[0]`
的本义）。

修复二（尾段释放点迁移）：v0.1.1 把「连拍结束、补播尾段」的信号
（cxx_release）挂在帧级 stop 0x40F9D00C（m2_cxx_stop 钩位）。该点在逐帧
拍摄状态机里（0x40F801F4 调用，[x20+0x44]!=2 时触发），连拍中途也会走到，
不是序列终点。0xA03BC7014（序列活动标志）的置 1 在连拍开始
（0x40F9C658），清 0 全固件仅 0x40F9D07C 一处，而 0x40F9D06C 只被两个
拍摄收尾函数（0x40F746F8/0x40F78294，清 0xA03BC2264 → 调它 → 清
0xA03BC2265）调用——是确定的序列终点。处置：把 0x40F9D00C 的 card-wav
钩字还原为原厂指令（帧级 stop 不再触发释放），在 0x40F9D06C 挂新跳板执行
原 m2_cxx_stop 的释放体（cxx_enabled && !cxx_release 时置 cxx_release=1、
cxx_stops++），重放被换指令后回到原函数继续清 0xA03BC7014。

本实现按仓库既有「指令级补丁层」架构（z8aio/liveguard 先例）独立编写，
不改动钉住的 refs/z8-card-wav 子模块源码。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from . import tail
from .relocate import reencode_branch

VA_BASE = 0x40160000

# ---- 原厂分派的循环连拍 kind 集合（位掩码 0x2222040，见 0x40F9CEAC） ----
CXX_KINDS = (6, 13, 17, 21, 25)
CXX_KIND_MASK = 0x2222040

# ---- card-wav 单元（0x44F6C000）内 m2_api 的三个补丁位点 ----
UNIT_VA = 0x44F6C000
M2_API_VA = 0x44F6C2E0

KIND_LOAD_VA = 0x44F6C3D4  # ldr x8,[x0]（cxx_pending 触发路径的 kind 装载）
GATE1_VA = 0x44F6C3D8  # cmp x8,#6（cxx_pending 触发）
GATE1_NEXT_VA = 0x44F6C3DC  # b.ne（重放 cmp 后回到这里）
KIND_LOAD2_VA = 0x44F6C448  # ldr x8,[x0]（bootstrap 判定的 kind 装载）
GATE2_VA = 0x44F6C44C  # cmp x8,#6（bootstrap 判定）
GATE2_NEXT_VA = 0x44F6C450  # b.ne
KIND_CONST_VA = 0x44F6C454  # mov w11,#6（slot/p->kind 的常量传播值）

CMP_KIND6 = 0xF100191F  # cmp x8,#6
LDR_KIND = 0xF9400008  # ldr x8,[x0]
MOV_W11_6 = 0x528000CB  # mov w11,#6
LDR_W11_ARGS0 = 0xB940000B  # ldr w11,[x0]（恢复 s->kind=args[0] 的源码语义）

# ---- 原厂侧两个位点 ----
FRAME_STOP_HOOK_VA = 0x40F9D00C  # v0.1.1 的 m2_cxx_stop 钩位（帧级 stop）
FRAME_STOP_STOCK = 0xD28E0129  # 原厂指令 movz x9,#0x7009
SEQ_END_VA = 0x40F9D06C  # 拍摄序列收尾（唯一清 0xA03BC7014 的函数入口）
SEQ_END_NEXT_VA = 0x40F9D070  # 收尾函数第二条指令（movk x8,#0x3bc）
SEQ_END_ORIG = 0xD28E0288  # movz x8,#0x7014（被换指令）

# ---- 状态结构（record-layouts.txt：slots@0x78，cxx_stops@0x594 基准） ----
STATE_BASE = 0xA04B89594  # &cxx_stops = P + 0x594（与编译后的 m2_cxx_stop 同基准）
CXX_ENABLED_OFF = -0x18  # cxx_enabled @ 0x57C
CXX_RELEASE_OFF = 0x3C  # cxx_release @ 0x5D0
CXX_STOPS_OFF = 0  # cxx_stops @ 0x594

# ---- 跳板：尾部页 D 的三个连拍修复单元（z8aio/tail），各 64 字节，前后相接 ----
SHIM_BASE = tail.UNITS["cwburst-shim-a"][0]  # 页 D +0x200
SHIM_A_VA = SHIM_BASE  # kind 集合测试（cxx_pending 触发位）
SHIM_B_VA = tail.UNITS["cwburst-shim-b"][0]  # 页 D +0x240：kind 集合测试（bootstrap 判定位）
SHIM_C_VA = tail.UNITS["cwburst-shim-c"][0]  # 页 D +0x280：尾段释放 + 重放原指令
SHIM_END = SHIM_C_VA + tail.UNITS["cwburst-shim-c"][1]  # 页 D +0x2C0

# 指令编码（模板取自原厂/编译产物，逐条核对见模块测试）
_CMP_X8_31 = 0xF1007D1F  # cmp x8,#31
_MOV_X9_1 = 0xD2800029  # mov x9,#1
_LSL_X9_X9_X8 = 0x9AC82129  # lsl x9,x9,x8
_MOVZ_X10_MASK_LO = 0xD284080A  # movz x10,#0x2040
_MOVK_X10_MASK_HI = 0xF2A0444A  # movk x10,#0x222,lsl#16
_TST_X9_X10 = 0xEA0A013F  # tst x9,x10
_MOV_X8_6 = 0xD28000C8  # mov x8,#6
_MOVZ_X9_STATE = 0xD292B289  # movz x9,#0x9594
_MOVK_X9_4B8 = 0xF2A09709  # movk x9,#0x4b8,lsl#16
_MOVK_X9_A = 0xF2C00149  # movk x9,#0xa,lsl#32
_LDUR_W10_EN = 0xB85E812A  # ldur w10,[x9,#-0x18]
_LDR_W10_REL = 0xB9403D2A  # ldr w10,[x9,#0x3c]
_MOV_W10_1 = 0x5280002A  # mov w10,#1
_STR_W10_REL = 0xB9003D2A  # str w10,[x9,#0x3c]
_LDR_W10_STOPS = 0xB940012A  # ldr w10,[x9]
_ADD_W10_1 = 0x1100054A  # add w10,w10,#1
_STR_W10_STOPS = 0xB900012A  # str w10,[x9]


def _word_at_va(img: bytes | bytearray, va: int) -> int:
    return struct.unpack_from("<I", img, va - VA_BASE)[0]


def _b_cond(cond: int, delta: int) -> int:
    """b.cond pc+delta（cond：0x0=eq，0x8=hi）。"""
    if delta % 4:
        raise ValueError(f"b.cond delta not multiple of 4: {delta}")
    off = delta // 4
    if not (-0x40000 <= off < 0x40000):
        raise ValueError(f"b.cond delta out of range: {delta}")
    return 0x54000000 | ((off & 0x7FFFF) << 5) | cond


def _cbz_w(rt: int, delta: int) -> int:
    """cbz Wt, pc+delta。"""
    off = delta // 4
    return 0x34000000 | ((off & 0x7FFFF) << 5) | rt


def _cbnz_w(rt: int, delta: int) -> int:
    """cbnz Wt, pc+delta。"""
    off = delta // 4
    return 0x35000000 | ((off & 0x7FFFF) << 5) | rt


def _b(pc: int, target: int) -> int:
    return reencode_branch(0x14000000, pc, target)


def _disasm_assert(shim: bytes, va: int, expected: list[tuple[str, str]]) -> None:
    """capstone 逐条反汇编并与预期指令序列比对（手写编码的最后防线）。"""
    import capstone

    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    got = [(i.mnemonic, i.op_str) for i in cs.disasm(shim, va)]
    if [f"{m} {o}" for m, o in got] != [f"{m} {o}" for m, o in expected]:
        raise RuntimeError(
            f"shim at {hex(va)} disassembly mismatch:\n  got      {got}\n  expected {expected}"
        )


def _kind_gate_shim(shim_va: int, return_va: int) -> bytes:
    """kind 集合成员测试跳板：产回与 cmp x8,#6 等价的标志位。

    x8 = kind（来自被换 cmp 前的 ldr x8,[x0]；x8/x9/x10 在两个位点后都是
    死寄存器——所有后继路径都会先覆写它们）。kind ∈ CXX_KINDS 时标志位
    呈「等于 6」，否则呈「不等于」；回到原 b.ne 时语义与扩展后的
    `args[0] ∈ CXX_KINDS` 完全一致。
    """
    words = [
        _CMP_X8_31,  # 0: kind > 31 → 不在集合
        _b_cond(0x8, 8 * 4),  # 1: b.hi → 9（final cmp，x8 原样 ≠6）
        _MOV_X9_1,  # 2: x9 = 1
        _LSL_X9_X9_X8,  # 3: x9 = 1 << kind
        _MOVZ_X10_MASK_LO,  # 4: x10 = 0x2040
        _MOVK_X10_MASK_HI,  # 5: x10 = 0x2222040
        _TST_X9_X10,  # 6: (1<<kind) & mask
        _b_cond(0x0, 2 * 4),  # 7: b.eq → 9（不在集合，x8 原样 ≠6）
        _MOV_X8_6,  # 8: 在集合 → x8 = 6
        CMP_KIND6,  # 9: cmp x8,#6（与被换指令同字）
        _b(shim_va + 10 * 4, return_va),  # 10: 回原 b.ne
    ]
    if len(words) != 11:
        raise RuntimeError(f"kind gate shim must be 11 words, built {len(words)}")
    _disasm_assert(
        b"".join(struct.pack("<I", w) for w in words),
        shim_va,
        [
            ("cmp", "x8, #0x1f"),
            ("b.hi", f"#{hex(shim_va + 9 * 4)}"),
            ("mov", "x9, #1"),
            ("lsl", "x9, x9, x8"),
            ("mov", "x10, #0x2040"),
            ("movk", "x10, #0x222, lsl #16"),
            ("tst", "x9, x10"),
            ("b.eq", f"#{hex(shim_va + 9 * 4)}"),
            ("mov", "x8, #6"),
            ("cmp", "x8, #6"),
            ("b", f"#{hex(return_va)}"),
        ],
    )
    return b"".join(struct.pack("<I", w) for w in words)


def _seq_end_shim(shim_va: int) -> bytes:
    """序列收尾跳板：原 m2_cxx_stop 释放体 + 重放被换指令。

    if(cxx_enabled && !cxx_release){cxx_release=1;cxx_stops++;}
    重放 movz x8,#0x7014 后回到 0x40F9D070（movk x8,#0x3bc 继续拼地址，
    收尾函数随后把 0xA03BC7014 清零）。x9/x10 为调用者保存寄存器，
    收尾路径不跨调用持有。
    """
    words = [
        _MOVZ_X9_STATE,  # 0: x9 = 0xA04B9594（&cxx_stops）
        _MOVK_X9_4B8,  # 1:
        _MOVK_X9_A,  # 2:
        _LDUR_W10_EN,  # 3: cxx_enabled
        _cbz_w(10, 8 * 4),  # 4: cbz w10 → 12（重放）
        _LDR_W10_REL,  # 5: cxx_release
        _cbnz_w(10, 6 * 4),  # 6: cbnz w10 → 12（重放）
        _MOV_W10_1,  # 7:
        _STR_W10_REL,  # 8: cxx_release = 1
        _LDR_W10_STOPS,  # 9: cxx_stops
        _ADD_W10_1,  # 10:
        _STR_W10_STOPS,  # 11: cxx_stops++
        SEQ_END_ORIG,  # 12: 重放 movz x8,#0x7014
        _b(shim_va + 13 * 4, SEQ_END_NEXT_VA),  # 13: 回收尾函数
    ]
    if len(words) != 14:
        raise RuntimeError(f"seq-end shim must be 14 words, built {len(words)}")
    _disasm_assert(
        b"".join(struct.pack("<I", w) for w in words),
        shim_va,
        [
            ("mov", "x9, #0x9594"),
            ("movk", "x9, #0x4b8, lsl #16"),
            ("movk", "x9, #0xa, lsl #32"),
            ("ldur", "w10, [x9, #-0x18]"),
            ("cbz", f"w10, #{hex(shim_va + 12 * 4)}"),
            ("ldr", "w10, [x9, #0x3c]"),
            ("cbnz", f"w10, #{hex(shim_va + 12 * 4)}"),
            ("mov", "w10, #1"),
            ("str", "w10, [x9, #0x3c]"),
            ("ldr", "w10, [x9]"),
            ("add", "w10, w10, #1"),
            ("str", "w10, [x9]"),
            ("mov", "x8, #0x7014"),
            ("b", f"#{hex(SEQ_END_NEXT_VA)}"),
        ],
    )
    return b"".join(struct.pack("<I", w) for w in words)


@dataclass
class CwburstSpec:
    """五处补丁字 + 三段跳板。"""

    gate1_word: int
    gate2_word: int
    kind_const_word: int
    frame_stop_stock_word: int
    seq_end_word: int
    shim_a: bytes
    shim_b: bytes
    shim_c: bytes
    shim_a_va: int
    shim_b_va: int
    shim_c_va: int
    # 各补丁位的前像（image 补丁时的当前值，登记用）
    gate1_pre: int
    gate2_pre: int
    kind_const_pre: int
    frame_stop_pre: int
    seq_end_pre: int


def derive_cwburst(image: bytes, stock: bytes) -> CwburstSpec:
    """校验全部前像并生成补丁字与跳板；任何一条不符即构建失败。"""
    # 单元内三处：m2_api 的两道 kind 门与常量传播的槽 kind
    for load_va in (KIND_LOAD_VA, KIND_LOAD2_VA):
        w = _word_at_va(image, load_va)
        if w != LDR_KIND:
            raise RuntimeError(
                f"kind load at {hex(load_va)} is not ldr x8,[x0]: {w:#010x}"
            )
    gate1_pre = _word_at_va(image, GATE1_VA)
    gate2_pre = _word_at_va(image, GATE2_VA)
    if gate1_pre != CMP_KIND6 or gate2_pre != CMP_KIND6:
        raise RuntimeError(
            f"kind gates drifted: gate1={gate1_pre:#010x} gate2={gate2_pre:#010x} "
            f"(expected {CMP_KIND6:#010x})"
        )
    kind_const_pre = _word_at_va(image, KIND_CONST_VA)
    if kind_const_pre != MOV_W11_6:
        raise RuntimeError(
            f"slot-kind constant at {hex(KIND_CONST_VA)} is not mov w11,#6: "
            f"{kind_const_pre:#010x}"
        )
    # 帧级 stop 钩位：当前值必须是跳进 card-wav 单元的 b（还原为原厂指令）
    frame_stop_pre = _word_at_va(image, FRAME_STOP_HOOK_VA)
    hook_target = _branch_target(frame_stop_pre, FRAME_STOP_HOOK_VA)
    if hook_target is None or not (UNIT_VA <= hook_target < UNIT_VA + 0x8000):
        raise RuntimeError(
            f"frame-stop site {hex(FRAME_STOP_HOOK_VA)} does not branch into the "
            f"card-wav unit: {frame_stop_pre:#010x}"
        )
    stock_word = _word_at_va(stock, FRAME_STOP_HOOK_VA)
    if stock_word != FRAME_STOP_STOCK:
        raise RuntimeError(
            f"stock word at {hex(FRAME_STOP_HOOK_VA)} is not movz x9,#0x7009: "
            f"{stock_word:#010x}"
        )
    # 序列收尾位点：原厂指令未被任何层改动
    seq_end_pre = _word_at_va(image, SEQ_END_VA)
    if seq_end_pre != SEQ_END_ORIG:
        raise RuntimeError(
            f"seq-end site {hex(SEQ_END_VA)} is not movz x8,#0x7014: "
            f"{seq_end_pre:#010x}"
        )
    # 跳板目标区必须全零（尾部页 D 的三个单元）
    region = image[SHIM_BASE - VA_BASE : SHIM_END - VA_BASE]
    if any(region):
        raise RuntimeError(f"shim region {hex(SHIM_BASE)}..{hex(SHIM_END)} not zero")
    # 与原厂一致性自检：序列收尾函数清 0xA03BC7014 的后续指令不得漂移
    for va, expect in ((0x40F9D070, 0xF2A07788), (0x40F9D074, 0xF2C00148), (0x40F9D07C, 0x3900011F)):
        w = _word_at_va(image, va)
        if w != expect:
            raise RuntimeError(
                f"seq-end function tail drifted at {hex(va)}: {w:#010x} != {expect:#010x}"
            )

    shim_a = _kind_gate_shim(SHIM_A_VA, GATE1_NEXT_VA)
    shim_b = _kind_gate_shim(SHIM_B_VA, GATE2_NEXT_VA)
    shim_c = _seq_end_shim(SHIM_C_VA)
    # 写入范围 [SHIM_BASE, SHIM_END) 是三个等长、前后相接的尾部单元；每段跳板体放得进一个单元
    unit_len = tail.UNITS["cwburst-shim-a"][1]
    # 三条尾部单元规则用 RuntimeError 报错，不用 assert（python -O 会去掉 assert）
    if SHIM_END - SHIM_BASE != unit_len * 3:
        raise RuntimeError("cwburst shims must fill three equal tail units")
    if not (
        tail.UNITS["cwburst-shim-b"][0] == SHIM_A_VA + unit_len
        and tail.UNITS["cwburst-shim-c"][0] == SHIM_B_VA + unit_len
    ):
        raise RuntimeError("cwburst tail units must follow each other without a gap")
    if not (len(shim_a) <= unit_len and len(shim_b) <= unit_len and len(shim_c) <= unit_len):
        raise RuntimeError("cwburst shim body longer than its tail unit")
    return CwburstSpec(
        gate1_word=_b(GATE1_VA, SHIM_A_VA),
        gate2_word=_b(GATE2_VA, SHIM_B_VA),
        kind_const_word=LDR_W11_ARGS0,
        frame_stop_stock_word=FRAME_STOP_STOCK,
        seq_end_word=_b(SEQ_END_VA, SHIM_C_VA),
        shim_a=shim_a,
        shim_b=shim_b,
        shim_c=shim_c,
        shim_a_va=SHIM_A_VA,
        shim_b_va=SHIM_B_VA,
        shim_c_va=SHIM_C_VA,
        gate1_pre=gate1_pre,
        gate2_pre=gate2_pre,
        kind_const_pre=kind_const_pre,
        frame_stop_pre=frame_stop_pre,
        seq_end_pre=seq_end_pre,
    )


def apply_cwburst(image: bytearray, spec: CwburstSpec) -> None:
    """按位点写入补丁字与跳板。"""

    def put(va: int, word: int) -> None:
        struct.pack_into("<I", image, va - VA_BASE, word)

    put(GATE1_VA, spec.gate1_word)
    put(GATE2_VA, spec.gate2_word)
    put(KIND_CONST_VA, spec.kind_const_word)
    put(FRAME_STOP_HOOK_VA, spec.frame_stop_stock_word)
    put(SEQ_END_VA, spec.seq_end_word)
    image[SHIM_A_VA - VA_BASE : SHIM_A_VA - VA_BASE + len(spec.shim_a)] = spec.shim_a
    image[SHIM_B_VA - VA_BASE : SHIM_B_VA - VA_BASE + len(spec.shim_b)] = spec.shim_b
    image[SHIM_C_VA - VA_BASE : SHIM_C_VA - VA_BASE + len(spec.shim_c)] = spec.shim_c


def assert_cwburst(image: bytes, stock: bytes) -> dict:
    """终检：五处补丁与三段跳板就位；帧级 stop 位点等于原厂。"""
    checks = {
        "gate1": _word_at_va(image, GATE1_VA),
        "gate2": _word_at_va(image, GATE2_VA),
        "kind_const": _word_at_va(image, KIND_CONST_VA),
        "frame_stop": _word_at_va(image, FRAME_STOP_HOOK_VA),
        "seq_end": _word_at_va(image, SEQ_END_VA),
    }
    if checks["gate1"] != _b(GATE1_VA, SHIM_A_VA):
        raise RuntimeError(f"gate1 patch missing: {checks['gate1']:#010x}")
    if checks["gate2"] != _b(GATE2_VA, SHIM_B_VA):
        raise RuntimeError(f"gate2 patch missing: {checks['gate2']:#010x}")
    if checks["kind_const"] != LDR_W11_ARGS0:
        raise RuntimeError(f"slot-kind patch missing: {checks['kind_const']:#010x}")
    if checks["frame_stop"] != FRAME_STOP_STOCK or checks["frame_stop"] != _word_at_va(
        stock, FRAME_STOP_HOOK_VA
    ):
        raise RuntimeError(f"frame-stop revert missing: {checks['frame_stop']:#010x}")
    if checks["seq_end"] != _b(SEQ_END_VA, SHIM_C_VA):
        raise RuntimeError(f"seq-end patch missing: {checks['seq_end']:#010x}")
    for name, va, shim in (
        ("shim_a", SHIM_A_VA, _kind_gate_shim(SHIM_A_VA, GATE1_NEXT_VA)),
        ("shim_b", SHIM_B_VA, _kind_gate_shim(SHIM_B_VA, GATE2_NEXT_VA)),
        ("shim_c", SHIM_C_VA, _seq_end_shim(SHIM_C_VA)),
    ):
        actual = bytes(image[va - VA_BASE : va - VA_BASE + len(shim)])
        if actual != shim:
            raise RuntimeError(f"{name} at {hex(va)} drifted")
    report = {k: hex(w) for k, w in checks.items()}
    report.update(
        {
            "shim_a": hex(SHIM_A_VA),
            "shim_b": hex(SHIM_B_VA),
            "shim_c": hex(SHIM_C_VA),
            "cxx_kinds": [hex(k) for k in CXX_KINDS],
            "cxx_kind_mask": hex(CXX_KIND_MASK),
        }
    )
    return report


def _branch_target(word: int, pc: int) -> int | None:
    """b/bl 的目标；非 b/bl 返回 None。"""
    if (word & 0x7C000000) != 0x14000000:
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4
