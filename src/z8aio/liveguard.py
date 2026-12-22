"""Live 录音保护（H2）：底座的 live_shutter 接管快门声期间，card-wav 不替换回调。

实测依据（z8-extended 80f3a63 底座与 card-wav v0.1.1 单元反汇编 + z8-extended 源码
refs/z8-extended/modules/live-photo/src/audio/live_shutter_z8.c；r32 时期的同名模块是它的
前身，那个上游仓库已离开本仓库）。photo() 的两个判据和下面的七项条件是 r32 时期读源码
得出的；derive_liveguard 在 z8-extended 底座上逐字核对的是钩字、runtime() 与 wanted() 的
开头和 wanted() 里照片模式地址的加载：

- 底座在音频任务分发 START 家族消息的分支（0x40E30E3C，原厂 b 0x40E34B2C）挂
  live_shutter_dispatch（z8-extended 底座 0x4019F798，r32 底座 0x4019F790）。它用 photo()
  认快门请求：请求对象 +0x18 必须等于原厂回调 0x40F9D194、+8 不大于 1。认出且 wanted()
  成立才接管，接管后改写回调、走私有通道，不跑原厂 prepare/route 脚本。
- card-wav 的 m2_api（0x44F6C2E0）在选中自定义 WAV 时把 args[3]（回调）换成自己的
  回调槽。底座因此认不出请求，原厂 START 脚本在录音期间完整执行。
- wanted()（z8-extended 底座 0x4019FB0C；函数体与 r32 的 0x4019FB10 相同，前移 4 字节）在
  全部 7 项条件同时成立时为真：
  r != NULL、!shutdown、requested、!crumb_pad、照片模式（0xA03BD062C == 0）、
  audio.active、!audio.cancelled（live_shutter_dispatch 另受 allowed(r) 约束），
  正是底座要接管的全部窗口。

做法一（改动最小）：m2_api 在 selected 判非零之后（0x44F6C330）先问底座的
wanted()。成立就直接从 m2_api 的「返回 0」出口（0x44F6C654）出去，args 与状态都
不动，原厂请求接口照常建消息、带原厂回调，底座在出队时照常接管。不成立则重放
被换指令回到 m2_api 原路径。card-wav 在补丁点之后不写任何状态（补丁点之前与未打
补丁时相同；放行时 route、active 保持 0），它其余的钩子（pcm、flags、terminal、
fast_timer）都以这些状态为门，不生效。

后果：Live 开启期间由底座接管，听到的是原厂音色（用户关了 Live 快门音则无声）；
Live 关闭后自定义 WAV 照常。这与不装 card-wav 时底座的自身行为一致。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from . import tail, z8ext_base
from .relocate import reencode_branch

VA_BASE = 0x40160000

CARDWAV_API_VA = 0x44F6C2E0  # m2_api 入口（上游 symbols.txt）
PATCH_VA = 0x44F6C330  # m2_api+0x50：selected 判非零之后的第一条指令
PATCH_ORIG = 0xB85F4268  # ldur w8,[x19,#-0xc]（x19 = 状态结构 +0x68）
RETURN0_VA = 0x44F6C654  # mov w0,wzr + m2_api 收尾
BASE_RUNTIME_VA = 0x4019F020  # .live_shutter 段首 = live_shutter_z8.c 的 runtime()
BASE_WANTED_VA = z8ext_base.WANTED_VA  # live_shutter_z8.c 的 wanted()：z8-extended 底座 0x4019FB0C
SHIM_VA = tail.UNITS["liveguard-shim"][0]  # 尾部页 A +0x880（z8aio/tail）
SHIM_LEN = 0x24  # 9 条指令 36 字节，须等于 tail.UNITS["liveguard-shim"][1]

# 预期指令字与地址（逐条）。任何一条不符即构建失败：说明底座或 card-wav 单元变了。
_PHOTO_MODE_VA = 0xA03BD062C  # 照片/短片模式全局标志地址（0 为照片模式）
_SELECTED_LOAD = 0xB9455E68  # ldr w8,[x19,#0x55c]（状态结构 +0x5C4 = selected）
_RETURN0_WORDS = [  # 0x44F6C654：mov w0,wzr; ldp x20,x19; ldp x22,x21; ldp x29,x30,#0x30; ret
    0x2A1F03E0,
    0xA9424FF4,
    0xA94157F6,
    0xA8C37BFD,
    0xD65F03C0,
]
_RUNTIME_HEAD = 0xA9BF7BFD  # stp x29,x30,[sp,#-0x10]!
_RUNTIME_TAIL = [0xA8C17BFD, 0xD65F03C0]  # ldp x29,x30,[sp],#0x10; ret


@dataclass
class LiveguardSpec:
    shim: bytes
    shim_va: int
    hook_word: int
    hook_va: int


def _word_at_va(img: bytes | bytearray, va: int) -> int:
    return struct.unpack_from("<I", img, va - VA_BASE)[0]


def _cbz_target(word: int, pc: int) -> int | None:
    """cbz w/x Rt, label 的目标；非 cbz 返回 None（0x34 = cbz w，0xB4 = cbz x）。"""
    if (word >> 24) not in (0x34, 0xB4) or word & 31 == 31:
        return None
    imm = (word >> 5) & 0x7FFFF
    if imm & 0x40000:
        imm -= 0x80000
    return pc + imm * 4


def _reg_index(name: str) -> int | None:
    if name in ("fp", "x29", "w29"):
        return 29
    if name in ("lr", "x30", "w30"):
        return 30
    if len(name) >= 2 and name[0] in ("x", "w") and name[1:].isdigit():
        idx = int(name[1:])
        if 0 <= idx <= 30:
            return idx
    return None


def _has_const_load(img: bytes | bytearray, start_va: int, end_va: int, target: int) -> bool:
    """扫描 [start_va, end_va) 的 64 位 movz/movk 序列，判断是否存在加载 target 的寄存器。

    遇到无条件控制流或异常终结符（b、br、ret、eret、retaa、retab、drps、svc、
    hvc、smc、brk、udf）清空跟踪值：线性扫描在这里越过基本块边界，movz 与 movk
    两半不得跨块拼接。
    """
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    regs: dict[int, int] = {}
    for va in range(start_va, end_va, 4):
        w = _word_at_va(img, va)
        op = w & 0xFF800000
        if op in (0xD2800000, 0xF2800000):
            rd = w & 31
            if rd == 31:
                continue
            shift = ((w >> 21) & 3) * 16
            imm = (w >> 5) & 0xFFFF
            if op == 0xD2800000:  # movz Xd, #imm16, lsl #shift
                regs[rd] = imm << shift
            elif rd in regs:  # movk Xd, #imm16, lsl #shift
                regs[rd] = (regs[rd] & ~(0xFFFF << shift)) | (imm << shift)
            else:
                continue
            if regs[rd] == target:
                return True
            continue
        ins = next(md.disasm(struct.pack("<I", w), va), None)
        if ins is None:
            regs.clear()
            continue
        if ins.mnemonic in (
            "b",
            "br",
            "ret",
            "eret",
            "retaa",
            "retab",
            "drps",
            "svc",
            "hvc",
            "smc",
            "brk",
            "udf",
        ):
            regs.clear()
            continue
        if ins.mnemonic in ("bl", "blr"):
            for r in (*range(19), 30):
                regs.pop(r, None)
            continue
        if ins.mnemonic in ("cmp", "cmn", "tst"):
            continue
        _, regs_write = ins.regs_access()
        for r in regs_write:
            rd = _reg_index(ins.reg_name(r))
            if rd is not None:
                regs.pop(rd, None)
    return False


def _str_x0_pre16() -> int:
    """str x0,[sp,#-0x10]!（前索引：位 [11:10] = 11）"""
    return 0xF8000000 | (((-0x10) & 0x1FF) << 12) | (3 << 10) | (31 << 5) | 0


def _ldr_x0_post16() -> int:
    """ldr x0,[sp],#0x10（后索引：位 [11:10] = 01）"""
    return 0xF8400000 | (0x10 << 12) | (1 << 10) | (31 << 5) | 0


def _cbz(wreg: int, delta: int) -> int:
    """cbz wreg, pc+delta（32 位寄存器形式，操作码字节 0x34）"""
    if not (0 <= wreg <= 31):
        raise ValueError(f"cbz register out of range: {wreg}")
    if delta % 4 != 0:
        raise ValueError(f"cbz delta not multiple of 4: {delta}")
    off = delta // 4
    if not (-0x40000 <= off < 0x40000):
        raise ValueError(f"cbz delta out of signed 19-bit range: {delta}")
    return 0x34000000 | ((off & 0x7FFFF) << 5) | wreg


def derive_liveguard(base_main: bytes, image: bytes | bytearray, stock: bytes) -> LiveguardSpec:
    """从镜像字节推导跳板；任何不变式不符即抛错。"""
    # 1) 跳板落位区在原厂、底座、当前镜像里都是零
    for name, img in (("stock", stock), ("base", base_main), ("image", image)):
        if any(img[SHIM_VA - VA_BASE : SHIM_VA - VA_BASE + SHIM_LEN]):
            raise RuntimeError(f"liveguard shim region not zero in {name} at {hex(SHIM_VA)}")

    # 2) base runtime()：stp x29,x30,[sp,#-0x10]! 开头，ldp;ret 收尾（非叶函数，
    #    它调用 live_ui_engine_get；被调方保存寄存器由调用约定保证）
    if _word_at_va(base_main, BASE_RUNTIME_VA) != _RUNTIME_HEAD:
        raise RuntimeError(f"base runtime() head changed at {hex(BASE_RUNTIME_VA)}")
    tail_va = BASE_RUNTIME_VA + 0x3C
    if [_word_at_va(base_main, tail_va), _word_at_va(base_main, tail_va + 4)] != _RUNTIME_TAIL:
        raise RuntimeError(f"base runtime() tail changed at {hex(tail_va)}")

    # 3) base wanted()：cbz x0,<ret> 开头，目标处是 ret，且函数体加载 0xA03BD062C
    w0 = _word_at_va(base_main, BASE_WANTED_VA)
    wt = _cbz_target(w0, BASE_WANTED_VA)
    if (
        wt is None
        or (w0 >> 24) != 0xB4
        or (w0 & 31) != 0
        or wt <= BASE_WANTED_VA
        or wt - BASE_WANTED_VA > 0x200
        or wt - VA_BASE + 4 > len(base_main)
        or _word_at_va(base_main, wt) != 0xD65F03C0
    ):
        raise RuntimeError(f"base wanted() head changed at {hex(BASE_WANTED_VA)}")
    if not _has_const_load(base_main, BASE_WANTED_VA, wt, _PHOTO_MODE_VA):
        raise RuntimeError(
            f"base wanted() missing photo-mode ({hex(_PHOTO_MODE_VA)}) load in "
            f"[{hex(BASE_WANTED_VA)}, {hex(wt)})"
        )

    # 4) 补丁位点及其前后（card-wav 单元内，m2_api）
    if _word_at_va(image, PATCH_VA - 8) != _SELECTED_LOAD:
        raise RuntimeError(f"card-wav m2_api: selected load not found at {hex(PATCH_VA - 8)}")
    if _cbz_target(_word_at_va(image, PATCH_VA - 4), PATCH_VA - 4) != RETURN0_VA:
        raise RuntimeError(f"card-wav m2_api: selected zero-branch not found at {hex(PATCH_VA - 4)}")
    if _word_at_va(image, PATCH_VA) != PATCH_ORIG:
        raise RuntimeError(
            f"card-wav m2_api: patch site word {_word_at_va(image, PATCH_VA):08x} != {PATCH_ORIG:08x}"
        )
    got = [_word_at_va(image, RETURN0_VA + 4 * i) for i in range(len(_RETURN0_WORDS))]
    if got != _RETURN0_WORDS:
        raise RuntimeError(f"card-wav m2_api: return-0 exit changed at {hex(RETURN0_VA)}: {[hex(w) for w in got]}")

    # 5) 跳板 9 条指令 36 字节
    shim_words = [
        _str_x0_pre16(),
        reencode_branch(0x94000000, SHIM_VA + 0x04, BASE_RUNTIME_VA),
        reencode_branch(0x94000000, SHIM_VA + 0x08, BASE_WANTED_VA),
        _cbz(0, 0x0C),
        _ldr_x0_post16(),
        reencode_branch(0x14000000, SHIM_VA + 0x14, RETURN0_VA),
        _ldr_x0_post16(),
        PATCH_ORIG,
        reencode_branch(0x14000000, SHIM_VA + 0x20, PATCH_VA + 4),
    ]
    shim = b"".join(struct.pack("<I", w) for w in shim_words)
    unit_len = tail.UNITS["liveguard-shim"][1]
    if len(shim) != SHIM_LEN or SHIM_LEN != unit_len:
        raise RuntimeError(
            f"liveguard shim length {len(shim)} (SHIM_LEN {SHIM_LEN}) != tail unit "
            f"liveguard-shim length {unit_len}"
        )
    hook_word = reencode_branch(0x14000000, PATCH_VA, SHIM_VA)
    return LiveguardSpec(shim=shim, shim_va=SHIM_VA, hook_word=hook_word, hook_va=PATCH_VA)


def apply_liveguard(image: bytearray, spec: LiveguardSpec) -> None:
    """应用：m2_api 补丁位改写为 b → 跳板；跳板就位。"""
    struct.pack_into("<I", image, spec.hook_va - VA_BASE, spec.hook_word)
    off = spec.shim_va - VA_BASE
    image[off : off + len(spec.shim)] = spec.shim
