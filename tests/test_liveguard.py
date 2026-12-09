"""Live 录音保护（H2）：结构断言 + unicorn 执行级验证。

被测对象：card-wav 单元 m2_api 内 0x44F6C330 的一条指令被换成跳到 0x40A37000 的
跳板；跳板调用 fenestra 的 runtime（0x4019F020）与 wanted（0x4019FB08），
wanted 成立就从 m2_api 的「返回 0」出口（0x44F6C654）出去，参数与状态都不动。
"""

import struct

import pytest

from z8aio.compose import compose
from z8aio.liveguard import (
    CARDWAV_API_VA,
    FEN_RUNTIME_VA,
    FEN_WANTED_VA,
    PATCH_ORIG,
    PATCH_VA,
    RETURN0_VA,
    SHIM_LEN,
    SHIM_VA,
)
from z8aio.relocate import reencode_branch

VA_BASE = 0x40160000
STATE_VA = 0xA04B89000  # card-wav 状态结构（adapter.c：P = 0xa04b89000）
STOCK_CALLBACK = 0x40F9D194
CALLER_STILL = 0x40E31308  # 单拍快门请求的返回地址（m2_api 读 args[8]）
ENGINE_GET_VA = 0x401EC1BC  # live_ui_engine_get：runtime() 的唯一数据来源
ARGS = (1, 1, 0, STOCK_CALLBACK) + (0,) * 4 + (CALLER_STILL,) + (0,) * 7


@pytest.fixture(scope="module")
def composed(tmp_path_factory):
    out = tmp_path_factory.mktemp("aio-liveguard")
    r = compose(out_dir=out)
    return {"result": r, "main": r.main.read_bytes()}


def _bt(word, pc):
    if (word >> 26) & 0x3F not in (0x05, 0x25):
        return None
    imm = word & 0x3FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def test_liveguard_structure(composed):
    main = composed["main"]
    # 补丁位：b → 跳板
    w = struct.unpack_from("<I", main, PATCH_VA - VA_BASE)[0]
    assert _bt(w, PATCH_VA) == SHIM_VA and (w >> 26) == 0x05
    # 补丁位前两条保持原样：读 selected、判零跳返回 0 出口
    assert struct.unpack_from("<I", main, PATCH_VA - 8 - VA_BASE)[0] == 0xB9455E68  # ldr w8,[x19,#0x55c]
    wc = struct.unpack_from("<I", main, PATCH_VA - 4 - VA_BASE)[0]
    assert (wc >> 24) == 0x34 and (wc >> 5) & 0x7FFFF and (wc & 31) == 8  # cbz w8
    assert (PATCH_VA - 4) + ((wc >> 5) & 0x7FFFF) * 4 == RETURN0_VA
    # 跳板反汇编
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    shim = main[SHIM_VA - VA_BASE : SHIM_VA - VA_BASE + SHIM_LEN]
    ins = list(md.disasm(shim, SHIM_VA))
    got = [f"{i.mnemonic} {i.op_str}" for i in ins]
    assert got == [
        "str x0, [sp, #-0x10]!",
        f"bl #{hex(FEN_RUNTIME_VA)}",
        f"bl #{hex(FEN_WANTED_VA)}",
        f"cbz w0, #{hex(SHIM_VA + 0x18)}",
        "ldr x0, [sp], #0x10",
        f"b #{hex(RETURN0_VA)}",
        "ldr x0, [sp], #0x10",
        "ldur w8, [x19, #-0xc]",
        f"b #{hex(PATCH_VA + 4)}",
    ]
    assert len(ins) == 9 and SHIM_LEN == 36
    # 被替换的指令在跳板里原样重放；跳板两条 b 的编码由 reencode_branch 复算
    assert struct.unpack_from("<I", shim, 0x1C)[0] == PATCH_ORIG
    assert struct.unpack_from("<I", shim, 0x14)[0] == reencode_branch(0x14000000, SHIM_VA + 0x14, RETURN0_VA)
    assert struct.unpack_from("<I", shim, 0x20)[0] == reencode_branch(0x14000000, SHIM_VA + 0x20, PATCH_VA + 4)
    # 登记入 applied（owner z8aio/liveguard，2 条：钩 + 跳板）
    writes = composed["result"].applied.get("z8aio/liveguard", [])
    assert {w.tag for w in writes} == {"liveguard-hook", "liveguard-shim"}
    # m2_api 入口到补丁位之前的指令不变
    assert struct.unpack_from("<I", main, CARDWAV_API_VA - VA_BASE)[0] == 0xA9BD7BFD


def _run(main, *, patch=True, stub_wanted=None, rt=None, mode_word=0):
    """在 unicorn 里从 m2_api 入口执行一次「已选自定义 WAV 的单拍快门请求」。

    stub_wanted：None 表示保留镜像里 fenestra 的真实 runtime 与 wanted，runtime 的
    指针来源 live_ui_engine_get 改为返回 rt（合成运行时结构，可带坏 magic）；
    0 或 1 表示把 runtime 改成返回非零指针、wanted 改成返回该值。
    """
    import unicorn
    from unicorn import arm64_const as R

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA03BD0000, 0x1000)  # 照片/短片模式字 0xA03BD062C
    uc.mem_map(STATE_VA, 0x1000)  # card-wav 状态结构
    uc.mem_map(0xA0FF0000, 0x10000)  # 参数数组、合成运行时结构、栈
    uc.mem_map(0x50000000, 0x1000)  # LR 魔法页
    uc.mem_write(VA_BASE, main)
    if not patch:
        uc.mem_write(PATCH_VA, struct.pack("<I", PATCH_ORIG))
    if stub_wanted is not None:
        uc.mem_write(FEN_RUNTIME_VA, struct.pack("<II", 0xD2800000 | (0x800 << 5), 0xD65F03C0))
        uc.mem_write(FEN_WANTED_VA, struct.pack("<II", 0x52800000 | (stub_wanted << 5), 0xD65F03C0))
    else:
        uc.mem_write(ENGINE_GET_VA, struct.pack("<IIQ", 0x58000040, 0xD65F03C0, 0xA0FF8000))
        uc.mem_write(0xA0FF8000, bytes(rt))
        uc.mem_write(0xA03BD062C, struct.pack("<I", mode_word))
    # card-wav 状态：已绑定自定义 WAV（selected=1、pcm 与 pcm_bytes 非零），其余为 0
    uc.mem_write(STATE_VA + 0x5C4, struct.pack("<I", 1))
    uc.mem_write(STATE_VA + 0x48, struct.pack("<Q", 0xA0F00000))
    uc.mem_write(STATE_VA + 0x5C8, struct.pack("<I", 288000))
    args_va = 0xA0FF0000
    uc.mem_write(args_va, struct.pack("<16Q", *ARGS))
    sp0 = 0xA0FFFF00
    uc.reg_write(R.UC_ARM64_REG_SP, sp0)
    uc.reg_write(R.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(R.UC_ARM64_REG_X0, args_va)
    for reg in range(23, 29):
        uc.reg_write(getattr(R, f"UC_ARM64_REG_X{reg}"), 0x1111_0000 + reg)
    uc.emu_start(CARDWAV_API_VA, 0x50000000, count=4000)
    return {
        "pc": uc.reg_read(R.UC_ARM64_REG_PC),
        "sp": uc.reg_read(R.UC_ARM64_REG_SP),
        "w0": uc.reg_read(R.UC_ARM64_REG_X0) & 0xFFFFFFFF,
        "args": struct.unpack("<16Q", uc.mem_read(args_va, 128)),
        "active": struct.unpack("<I", uc.mem_read(STATE_VA + 8, 4))[0],
        "route": struct.unpack("<I", uc.mem_read(STATE_VA + 4, 4))[0],
        "x23_28": [uc.reg_read(getattr(R, f"UC_ARM64_REG_X{reg}")) for reg in range(23, 29)],
    }


def _ok_common(res):
    assert res["pc"] == 0x50000000, "m2_api did not return to the caller"
    assert res["sp"] == 0xA0FFFF00, "stack not balanced"
    assert res["w0"] == 0
    assert res["x23_28"] == [0x1111_0000 + reg for reg in range(23, 29)], "callee-saved registers clobbered"


def _assert_substituted(res):
    assert 0x44F6CCD0 <= res["args"][3] < 0x44F6D0D0, "callback slot not substituted"
    assert res["args"][1] == 2  # 288000/4 > 65535 → 两段
    assert res["active"] == 1


@pytest.mark.slow
def test_liveguard_execution_patched_stubs(composed):
    """审计 9.8 表里的三种情形（runtime 与 wanted 用桩代替）。"""
    main = composed["main"]
    base = _run(main, patch=False, stub_wanted=0)
    _ok_common(base)
    _assert_substituted(base)

    miss = _run(main, patch=True, stub_wanted=0)
    _ok_common(miss)
    _assert_substituted(miss)
    assert miss["args"][3] == base["args"][3]

    hit = _run(main, patch=True, stub_wanted=1)
    _ok_common(hit)
    assert hit["args"] == ARGS, "args were modified"
    assert hit["active"] == 0 and hit["route"] == 0


def _rt(**words):
    """合成 live_runtime：magic、size 正确，其余字段按关键字写入。"""
    buf = bytearray(0x5D60)
    struct.pack_into("<II", buf, 0, 0x4C415231, 0x5D60)
    for name, val in words.items():
        struct.pack_into("<I", buf, int(name[1:], 16), val)
    return buf


LIVE = {"_6C0": 1, "_46A8": 1}  # wanted 的六个条件全部成立


@pytest.mark.slow
def test_liveguard_execution_real_wanted(composed):
    """保留 fenestra 真实的 runtime 与 wanted，用合成运行时状态驱动。

    wanted（0x4019FB08 反汇编）成立的条件：[r+0x6CC]==0、[r+0x6C0]!=0、
    [r+0x4E6C]==0、word(0xA03BD062C)==0、[r+0x46A8]!=0、[r+0x46B4]==0；
    runtime（0x4019F020）校验 [r]==0x4C415231、[r+4]==0x5D60，否则返回 0。
    """
    main = composed["main"]
    hit = _run(main, rt=_rt(**LIVE))
    _ok_common(hit)
    assert hit["args"] == ARGS and hit["active"] == 0

    for off, val in (("_6CC", 1), ("_6C0", 0), ("_46A8", 0), ("_46B4", 1), ("_4E6C", 1)):
        words = dict(LIVE)
        words[off] = val
        res = _run(main, rt=_rt(**words))
        _ok_common(res)
        _assert_substituted(res)
    res = _run(main, rt=_rt(**LIVE), mode_word=1)  # 非照片模式
    _ok_common(res)
    _assert_substituted(res)
    bad = bytearray(_rt(**LIVE))
    struct.pack_into("<I", bad, 0, 0xDEADBEEF)  # runtime() 校验失败 → wanted(0) → 0
    res = _run(main, rt=bad)
    _ok_common(res)
    _assert_substituted(res)


# 三种请求形态：(返回地址, args[0], args[1])。依次是单拍快门、C15 一类开机首段、其它 Cxx 首段。
SHAPES = [(0x40E31308, 1, 1), (0x40E314A8, 6, 0), (0x40E31514, 0, 0)]


def _clobber_stub(addr: int, result_word: int, room: int) -> bytes:
    """一段最坏情况的被调方：弄脏 x1 到 x17 与标志位，只按约定返回结果并 ret。

    result_word 是最后一条设置 x0 或 w0 的指令字。
    """
    words = [0xD2800000 | ((0x1100 + n) << 5) | n for n in range(1, 18)]
    words += [result_word, 0x7100001F, 0xD65F03C0]  # cmp wzr,#0 置标志位；ret
    blob = struct.pack(f"<{len(words)}I", *words)
    assert len(blob) <= room
    return blob


def _run_full(main, shape, *, patch, wanted):
    """从 m2_api 入口跑完一次请求，返回可见状态（寄存器、参数、状态结构）。"""
    import unicorn
    from unicorn import arm64_const as R

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA03BC7000, 0x2000)  # 0xA03BC7009（m2_api 的 bootstrap 检查）与 0xA03BD062C
    uc.mem_map(STATE_VA, 0x1000)
    uc.mem_map(0xA0FF0000, 0x10000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(VA_BASE, main)
    if not patch:
        uc.mem_write(PATCH_VA, struct.pack("<I", PATCH_ORIG))
    if wanted is not None:
        uc.mem_write(FEN_RUNTIME_VA, _clobber_stub(FEN_RUNTIME_VA, 0xD2800000 | (0x800 << 5), 0x4019FB08 - FEN_RUNTIME_VA))
        uc.mem_write(FEN_WANTED_VA, _clobber_stub(FEN_WANTED_VA, 0x52800000 | (wanted << 5), 0x64))
    uc.mem_write(STATE_VA + 0x5C4, struct.pack("<I", 1))
    uc.mem_write(STATE_VA + 0x48, struct.pack("<Q", 0xA0F00000))
    uc.mem_write(STATE_VA + 0x5C8, struct.pack("<I", 288000))
    caller, a0, a1 = shape
    args = [a0, a1, 0, STOCK_CALLBACK] + [0] * 4 + [caller] + [0] * 7
    args_va = 0xA0FF0000
    uc.mem_write(args_va, struct.pack("<16Q", *args))
    uc.reg_write(R.UC_ARM64_REG_SP, 0xA0FFFF00)
    uc.reg_write(R.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(R.UC_ARM64_REG_X0, args_va)
    for reg in list(range(1, 19)) + list(range(23, 29)):
        uc.reg_write(getattr(R, f"UC_ARM64_REG_X{reg}"), 0xABC0 + reg)
    uc.mem_write(0xA0FFFF00, b"\x5A" * 0x40)  # 调用方帧区：返回时必须原样
    uc.emu_start(CARDWAV_API_VA, 0x50000000, count=6000)
    regs = [uc.reg_read(getattr(R, f"UC_ARM64_REG_X{r}")) for r in range(31)]
    return {
        "pc": uc.reg_read(R.UC_ARM64_REG_PC),
        "sp": uc.reg_read(R.UC_ARM64_REG_SP),
        "nzcv": uc.reg_read(R.UC_ARM64_REG_NZCV),
        "x": regs,
        "args": bytes(uc.mem_read(args_va, 128)),
        "state": bytes(uc.mem_read(STATE_VA, 0x5F0)),
        "caller_frame": bytes(uc.mem_read(0xA0FFFF00, 0x40)),
    }


@pytest.mark.slow
@pytest.mark.parametrize("shape", SHAPES)
def test_liveguard_miss_path_is_invisible(composed, shape):
    """wanted 不成立时，打了补丁的 m2_api 与未打补丁时在外部看不出区别。

    fenestra 的两个函数用「最坏情况」的桩代替：它们把 x1 到 x17 和标志位全部弄脏。
    比较的范围是按调用约定应当保持的部分：返回值、被调方保存寄存器（x18 到 x30）、
    栈指针与最终 SP 之上的调用方帧区、参数内存、card-wav 状态结构。最终 SP 以下的
    栈区在返回后是死内存（跳板保存 x0 的 16 字节留在那里），不比较。x1 到 x17 与
    标志位是调用者保存的，调用方
    hook_api 自己保存并恢复 x0 到 x7，不在比较之内。m2_api 在补丁点之后若依赖了
    被弄脏的寄存器或标志位，上面的内存与返回值就会不一致。
    """
    main = composed["main"]
    base = _run_full(main, shape, patch=False, wanted=None)
    miss = _run_full(main, shape, patch=True, wanted=0)
    assert base["pc"] == miss["pc"] == 0x50000000
    assert miss["x"][1] == 0x1101, "clobber stub was not executed"  # 桩确实弄脏了寄存器
    for key in ("sp", "args", "state", "caller_frame"):
        assert miss[key] == base[key], f"{key} differs between unpatched and patched miss path"
    assert miss["caller_frame"] == b"\x5A" * 0x40
    assert miss["x"][0] == base["x"][0] == 0
    assert miss["x"][18:31] == base["x"][18:31]
    assert 0x44F6CCD0 <= struct.unpack_from("<Q", miss["args"], 24)[0] < 0x44F6D0D0
    assert struct.unpack_from("<I", miss["state"], 8)[0] == 1


@pytest.mark.slow
@pytest.mark.parametrize("shape", SHAPES)
def test_liveguard_hit_path_leaves_args_and_state(composed, shape):
    """wanted 成立时三种形态都直接返回 0：参数与 card-wav 状态结构与入口时相同。"""
    main = composed["main"]
    hit = _run_full(main, shape, patch=True, wanted=1)
    caller, a0, a1 = shape
    args = [a0, a1, 0, STOCK_CALLBACK] + [0] * 4 + [caller] + [0] * 7
    assert hit["pc"] == 0x50000000 and hit["sp"] == 0xA0FFFF00 and hit["x"][0] == 0
    assert struct.unpack("<16Q", hit["args"]) == tuple(args)
    state = bytearray(0x5F0)
    struct.pack_into("<I", state, 0x5C4, 1)
    struct.pack_into("<Q", state, 0x48, 0xA0F00000)
    struct.pack_into("<I", state, 0x5C8, 288000)
    assert hit["state"] == bytes(state)
