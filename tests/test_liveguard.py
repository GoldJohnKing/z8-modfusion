"""Live 录音保护（H2）：结构断言 + unicorn 执行级验证。

被测对象：card-wav 单元 m2_api 内 0x44F6C330 的一条指令被换成跳到 0x44F71880 的
跳板（尾部页 A）；跳板调用 fenestra 的 runtime（0x4019F020）与 wanted（0x4019FB0C），
wanted 成立就从 m2_api 的「返回 0」出口（0x44F6C654）出去，参数与状态都不动。
"""

import struct

import pytest

from z8aio import liveguard, tail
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
ARGS = (1, 1, 0, STOCK_CALLBACK) + (0,) * 4 + (CALLER_STILL,) + (0,) * 7
# z8-extended 底座里 fenestra 的 live_ui_engine_get 与控制页读取函数（r32 底座：0x401EC2F8、0x401EC394）
ENGINE_GET_VA = 0x401EDD50
ENGINE_PAGE_READER_VA = 0x401EDDF0


@pytest.fixture(scope="module")
def composed(tmp_path_factory):
    out = tmp_path_factory.mktemp("aio-liveguard")
    r = compose(out_dir=out)
    return {"result": r, "main": r.main.read_bytes()}


@pytest.fixture(scope="module")
def liveguard_inputs():
    """z8-extended 底座 + card-wav 追加区，再补零到尾部四页的末尾（跳板在页 A）。"""
    from z8aio import fixtures, z8ext_base
    from z8aio.harvest.cardwav import harvest_cardwav

    base = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    stock = fixtures.ensure_stock_main().read_bytes()
    cw = harvest_cardwav()
    image = bytearray(base) + bytearray(cw.grown_main[len(base) :])
    image.extend(bytes(tail.IMAGE_LEN - len(image)))
    return {"base": base, "stock": stock, "image": bytes(image)}


def _bt(word, pc):
    if (word >> 26) & 0x3F not in (0x05, 0x25):
        return None
    imm = word & 0x3FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def _decode_engine_get_va(base_main: bytes | bytearray) -> int:
    """从 base_main[FEN_RUNTIME_VA + 8]（0x4019F028）的 bl 指令动态解码 live_ui_engine_get。"""
    bl_pc = FEN_RUNTIME_VA + 8
    word = struct.unpack_from("<I", base_main, bl_pc - VA_BASE)[0]
    assert (word >> 26) == 0x25, f"expected bl at {hex(bl_pc)}, got {word:#010x}"
    target = _bt(word, bl_pc)
    assert target == ENGINE_GET_VA, f"expected live_ui_engine_get at {hex(ENGINE_GET_VA)}, got {hex(target)}"
    return target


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
        engine_get_va = _decode_engine_get_va(main)
        uc.mem_write(engine_get_va, struct.pack("<IIQ", 0x58000040, 0xD65F03C0, 0xA0FF8000))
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

    wanted（0x4019FB0C 反汇编）成立的条件：[r+0x6CC]==0、[r+0x6C0]!=0、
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
        uc.mem_write(FEN_RUNTIME_VA, _clobber_stub(FEN_RUNTIME_VA, 0xD2800000 | (0x800 << 5), FEN_WANTED_VA - FEN_RUNTIME_VA))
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


# ---------------------------------------------------------------------------
# R5（第三方裁决 2026-12-10）：「开机后首次快门请求触发导入」路径。
# 现有测试都预置 selected=1，没有覆盖 m2_api 在补丁点之前先调用导入函数
# 0x44F6D110 的那条路径（回调为原厂值且 selected 为 0 时）。修复报告
# 「wanted 成立时 card-wav 状态不动、状态结构与入口时相同」对这条路径
# 不成立：导入在补丁点之前就写入了 selected/pcm/pcm_bytes。
# ---------------------------------------------------------------------------

IMPORT_VA = 0x44F6D110  # card-wav 导入函数（m2_restore_for_audio）
PCM_VA = 0xA0F00000
PCM_BYTES = 288000


def _import_stub() -> bytes:
    """导入函数的桩：模拟绑定函数 0x44F6CA48 末尾（0x44F6CAB4..CAC8）的写入。

    写 selected(+0x5C4)=1、pcm_bytes(+0x5C8)、pcm(+0x48)、route(+4)=0 后返回。
    只用 x8/x9/x10（调用者保存），字面量池跟在指令后面。"""
    words = [
        0x58000148,  # ldr x8, [pc+40]   -> STATE_VA
        0x5800016A,  # ldr x10, [pc+44]  -> PCM_VA
        0x52800029,  # mov w9, #1
        0xB905C509,  # str w9, [x8, #0x5C4]   selected = 1
        0x528CA009,  # movz w9, #0x6500
        0x72A00089,  # movk w9, #4, lsl #16   w9 = 288000
        0xB905C909,  # str w9, [x8, #0x5C8]   pcm_bytes = 288000
        0xF900250A,  # str x10, [x8, #0x48]   pcm = PCM_VA
        0xB900051F,  # str wzr, [x8, #4]      route = 0
        0xD65F03C0,  # ret
    ]
    blob = struct.pack("<10I", *words) + struct.pack("<QQ", STATE_VA, PCM_VA)
    assert len(blob) == 56
    return blob


def _run_first_request(main, *, patch=True, stub_wanted, import_succeeds=True):
    """m2_api 的「开机后首次快门请求」：状态结构从全零开始（selected 为 0）。

    导入函数 0x44F6D110 用桩代替（导入会读卡，unicorn 里跑不了真实路径）。
    import_succeeds=False 时桩只做 ret，模拟卡上没有 M2SND 配置。"""
    import unicorn
    from unicorn import arm64_const as R

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA03BD0000, 0x1000)
    uc.mem_map(STATE_VA, 0x1000)
    uc.mem_map(0xA0FF0000, 0x10000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(VA_BASE, main)
    if not patch:
        uc.mem_write(PATCH_VA, struct.pack("<I", PATCH_ORIG))
    if import_succeeds:
        uc.mem_write(IMPORT_VA, _import_stub())
    else:
        uc.mem_write(IMPORT_VA, struct.pack("<I", 0xD65F03C0))
    uc.mem_write(FEN_RUNTIME_VA, struct.pack("<II", 0xD2800000 | (0x800 << 5), 0xD65F03C0))
    uc.mem_write(FEN_WANTED_VA, struct.pack("<II", 0x52800000 | (stub_wanted << 5), 0xD65F03C0))
    args_va = 0xA0FF0000
    uc.mem_write(args_va, struct.pack("<16Q", *ARGS))
    sp0 = 0xA0FFFF00
    uc.reg_write(R.UC_ARM64_REG_SP, sp0)
    uc.reg_write(R.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(R.UC_ARM64_REG_X0, args_va)
    for reg in range(23, 29):
        uc.reg_write(getattr(R, f"UC_ARM64_REG_X{reg}"), 0x1111_0000 + reg)
    uc.emu_start(CARDWAV_API_VA, 0x50000000, count=6000)
    return {
        "pc": uc.reg_read(R.UC_ARM64_REG_PC),
        "sp": uc.reg_read(R.UC_ARM64_REG_SP),
        "w0": uc.reg_read(R.UC_ARM64_REG_X0) & 0xFFFFFFFF,
        "args": struct.unpack("<16Q", uc.mem_read(args_va, 128)),
        "selected": struct.unpack("<I", uc.mem_read(STATE_VA + 0x5C4, 4))[0],
        "pcm": struct.unpack("<Q", uc.mem_read(STATE_VA + 0x48, 8))[0],
        "pcm_bytes": struct.unpack("<I", uc.mem_read(STATE_VA + 0x5C8, 4))[0],
        "active": struct.unpack("<I", uc.mem_read(STATE_VA + 8, 4))[0],
        "route": struct.unpack("<I", uc.mem_read(STATE_VA + 4, 4))[0],
        "x23_28": [uc.reg_read(getattr(R, f"UC_ARM64_REG_X{reg}")) for reg in range(23, 29)],
    }


@pytest.mark.slow
def test_liveguard_first_request_import_path(composed):
    """首次请求（selected=0）先触发导入再落入补丁点：三种情形。

    - 未打补丁：导入写入生效后照常替换回调（真实首次请求行为）。
    - 打补丁且 wanted 不成立：与未打补丁逐项相同（回放路径不可见）。
    - 打补丁且 wanted 成立：请求原样放行（args 不动、不替换），但导入在
      补丁点之前写入的 selected/pcm/pcm_bytes 保留——「状态结构与入口时
      相同」对这条路径不成立，导入结果已持久化，下一次请求按已选中处理。
    """
    main = composed["main"]
    base = _run_first_request(main, patch=False, stub_wanted=0)
    _ok_common(base)
    _assert_substituted(base)
    assert base["selected"] == 1  # 导入写入经替换路径保留

    miss = _run_first_request(main, patch=True, stub_wanted=0)
    _ok_common(miss)
    assert miss["args"] == base["args"]
    assert (miss["selected"], miss["pcm"], miss["pcm_bytes"], miss["active"], miss["route"]) == (
        base["selected"], base["pcm"], base["pcm_bytes"], base["active"], base["route"]
    ), "回放路径与未打补丁在导入路径上也应不可区分"

    hit = _run_first_request(main, patch=True, stub_wanted=1)
    _ok_common(hit)
    assert hit["args"] == ARGS, "args were modified"
    assert hit["active"] == 0 and hit["route"] == 0
    # 关键断言：导入的写入发生在补丁点之前，放行时仍然保留
    assert hit["selected"] == 1, "import persisted before the patch point"
    assert hit["pcm"] == PCM_VA and hit["pcm_bytes"] == PCM_BYTES


@pytest.mark.slow
def test_liveguard_first_request_import_empty(composed):
    """导入无结果（卡上没有 M2SND 配置）：m2_api 在补丁点之前提前返回。

    wanted 的桩取 0：如果请求其实到了补丁点，不成立路径会替换回调，args 就会变。
    args 原样才能证明请求没有走到补丁点。
    """
    main = composed["main"]
    res = _run_first_request(main, patch=True, stub_wanted=0, import_succeeds=False)
    _ok_common(res)
    assert res["args"] == ARGS
    assert res["selected"] == 0 and res["active"] == 0 and res["route"] == 0


def test_derive_liveguard_shim_bytes_at_the_tail(liveguard_inputs):
    """跳板在尾部页 A 的 0x44F71880，9 条指令 36 字节；地址与派生字节都按固定值逐项核对。

    五条分支（两条 bl、两条 b、钩字）由跳板地址算出，其余四条指令字与地址无关。
    """
    assert liveguard.SHIM_VA == 0x44F71880 == tail.UNITS["liveguard-shim"][0]
    assert liveguard.SHIM_LEN == 0x24 == tail.UNITS["liveguard-shim"][1]
    assert liveguard.FEN_WANTED_VA == 0x4019FB0C
    image = bytearray(liveguard_inputs["image"])
    spec = liveguard.derive_liveguard(liveguard_inputs["base"], image, liveguard_inputs["stock"])
    liveguard.apply_liveguard(image, spec)
    assert spec.shim_va == liveguard.SHIM_VA and spec.hook_va == liveguard.PATCH_VA
    assert spec.shim == struct.pack(
        "<9I",
        0xF81F0FE0,  # str x0, [sp, #-0x10]!
        0x96C8B5E7,  # bl 0x44F71884 → 0x4019F020（runtime）
        0x96C8B8A1,  # bl 0x44F71888 → 0x4019FB0C（wanted）
        0x34000060,  # cbz w0, +0x18
        0xF84107E0,  # ldr x0, [sp], #0x10
        0x17FFEB70,  # b 0x44F71894 → 0x44F6C654（m2_api 的返回 0 出口）
        0xF84107E0,  # ldr x0, [sp], #0x10
        liveguard.PATCH_ORIG,  # ldur w8, [x19, #-0xc]（重放被换指令）
        0x17FFEAA5,  # b 0x44F718A0 → 0x44F6C334
    )
    assert spec.hook_word == 0x14001554  # b 0x44F6C330 → 0x44F71880
    assert struct.unpack_from("<I", image, liveguard.PATCH_VA - VA_BASE)[0] == 0x14001554
    off = liveguard.SHIM_VA - VA_BASE
    assert image[off : off + liveguard.SHIM_LEN] == spec.shim
    # 页 A 里跳板两侧的字节不动
    assert not any(image[off - 0x80 : off])
    assert not any(image[off + liveguard.SHIM_LEN : off + 0x80])


def test_derive_liveguard_rejects_a_shim_length_that_differs_from_the_tail_unit(
    liveguard_inputs, monkeypatch
):
    """跳板长度与 tail.UNITS 里 liveguard-shim 的长度不符：构建失败。"""
    units = dict(tail.UNITS)
    units["liveguard-shim"] = (units["liveguard-shim"][0], liveguard.SHIM_LEN - 1)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(RuntimeError, match="tail unit liveguard-shim length"):
        liveguard.derive_liveguard(
            liveguard_inputs["base"], liveguard_inputs["image"], liveguard_inputs["stock"]
        )


def test_derive_liveguard_rejects_missing_photo_mode_load(liveguard_inputs, monkeypatch):
    # 1) 破坏 wanted() 内加载 0xA03BD062C（照片模式标志）的指令区间（保留首条 cbz 与尾部 ret）
    base_bytes = bytearray(liveguard_inputs["base"])
    off = liveguard.FEN_WANTED_VA - liveguard.VA_BASE
    for i in range(1, 24):
        struct.pack_into("<I", base_bytes, off + i * 4, 0xD503201F)  # nop
    with pytest.raises(RuntimeError, match="photo-mode"):
        liveguard.derive_liveguard(
            bytes(base_bytes), liveguard_inputs["image"], liveguard_inputs["stock"]
        )

    # 2) 仅将照片模式全局地址常数偏移 4 字节（0xA03BD062C -> 0xA03BD0630），应立即报错
    drifted_const = bytearray(liveguard_inputs["base"])
    movz_off = (liveguard.FEN_WANTED_VA + 0x34) - liveguard.VA_BASE
    orig_movz = struct.unpack_from("<I", drifted_const, movz_off)[0]
    assert orig_movz == 0xD280C589  # movz x9, #0x62c
    struct.pack_into("<I", drifted_const, movz_off, 0xD280C609)  # movz x9, #0x630
    with pytest.raises(RuntimeError, match="photo-mode"):
        liveguard.derive_liveguard(
            bytes(drifted_const), liveguard_inputs["image"], liveguard_inputs["stock"]
        )

    # 3) wanted() 入口地址漂移 ±4 字节时应立即报错
    orig_va = liveguard.FEN_WANTED_VA
    for delta in (-4, 4):
        monkeypatch.setattr(liveguard, "FEN_WANTED_VA", orig_va + delta)
        with pytest.raises(RuntimeError, match=r"wanted\(\) head changed"):
            liveguard.derive_liveguard(
                liveguard_inputs["base"], liveguard_inputs["image"], liveguard_inputs["stock"]
            )
    monkeypatch.setattr(liveguard, "FEN_WANTED_VA", orig_va)

    # 4) wanted() 首条 cbz 跳距超过 0x200 字节上限时必须拒绝，防漂移扩大扫描范围
    far_cbz = bytearray(liveguard_inputs["base"])
    far_delta = 0x204
    struct.pack_into("<I", far_cbz, off, 0xB4000000 | ((far_delta // 4) << 5) | 0)
    struct.pack_into("<I", far_cbz, off + far_delta, 0xD65F03C0)  # ret
    with pytest.raises(RuntimeError, match=r"wanted\(\) head changed"):
        liveguard.derive_liveguard(
            bytes(far_cbz), liveguard_inputs["image"], liveguard_inputs["stock"]
        )


def test_has_const_load_clears_clobbered_register():
    """movz/movk 之间有非 movz/movk 指令改写目标寄存器时，不得拼出伪常数。"""
    target = 0xA03BD062C
    start_va = liveguard.VA_BASE + 0x100
    # 合法连续序列：movz x9,#0x62c; movk x9,#0x3bd,lsl#16; movk x9,#0xa,lsl#32
    clean = bytearray(0x200)
    struct.pack_into("<3I", clean, 0x100, 0xD280C589, 0xF2A077A9, 0xF2C00149)
    assert liveguard._has_const_load(clean, start_va, start_va + 12, target) is True

    # 中间插入改写 x9 的 ALU 指令（add x9, x9, #1 = 0x91000529）必须清掉跟踪值
    clobbered_alu = bytearray(0x200)
    struct.pack_into("<4I", clobbered_alu, 0x100, 0xD280C589, 0xF2A077A9, 0x91000529, 0xF2C00149)
    assert liveguard._has_const_load(clobbered_alu, start_va, start_va + 16, target) is False

    # 中间插入改写 w9 的加载指令（ldr w9, [x9] = 0xB9400129）同样必须清掉跟踪值
    clobbered_ldr = bytearray(0x200)
    struct.pack_into("<4I", clobbered_ldr, 0x100, 0xD280C589, 0xF2A077A9, 0xB9400129, 0xF2C00149)
    assert liveguard._has_const_load(clobbered_ldr, start_va, start_va + 16, target) is False


def test_cbz_signed_19bit_boundaries():
    """_cbz 19 位有符号分支偏移编码与越界/非法寄存器校验。"""
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    pc = 0x40200000
    for delta in (0x0C, 0, -4, -0x100000, 0xFFFFC):
        word = liveguard._cbz(0, delta)
        ins = list(md.disasm(struct.pack("<I", word), pc))
        assert len(ins) == 1
        assert ins[0].mnemonic == "cbz"
        assert ins[0].op_str == f"w0, #{hex(pc + delta)}"
        assert liveguard._cbz_target(word, pc) == pc + delta
    assert liveguard._cbz(0, 0x0C) == 0x34000060

    for bad_delta in (0x100000, -0x100004, 2, -2):
        with pytest.raises(ValueError):
            liveguard._cbz(0, bad_delta)
    for bad_reg in (-1, 32):
        with pytest.raises(ValueError):
            liveguard._cbz(bad_reg, 0x0C)


@pytest.mark.parametrize(
    "terminator,expected_mnemonic",
    [
        pytest.param(0x14000002, "b", id="b"),
        pytest.param(0xD61F0200, "br", id="br"),
        pytest.param(0xD65F03C0, "ret", id="ret"),
        pytest.param(0xD69F03E0, "eret", id="eret"),
        pytest.param(0x00000000, "udf", id="udf"),
        pytest.param(0xD4000001, "svc", id="svc"),
        pytest.param(0xD4200000, "brk", id="brk"),
        pytest.param(0xD65F0BFF, "retaa", id="retaa"),
    ],
)
def test_has_const_load_rejects_split_across_unconditional_terminator(terminator, expected_mnemonic):
    """movz 与 movk 被无条件控制流或异常终结符隔开时属于不同基本块，不得拼出伪常数。"""
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    ins = next(md.disasm(struct.pack("<I", terminator), liveguard.VA_BASE + 0x104), None)
    assert ins is not None and ins.mnemonic == expected_mnemonic
    target = 0xA03BD062C
    start_va = liveguard.VA_BASE + 0x100

    # movz x9,#0x62c; <终结符>; movk x9,#0x3bd,lsl#16; movk x9,#0xa,lsl#32
    # 终结符之后的 movk 不在 movz 的顺序执行路径上，x9 不会得到 target。
    split = bytearray(0x200)
    struct.pack_into("<4I", split, 0x100, 0xD280C589, terminator, 0xF2A077A9, 0xF2C00149)
    assert liveguard._has_const_load(split, start_va, start_va + 16, target) is False

    # 对照：条件分支（b.ne .+8）不结束基本块，顺序执行路径上 x9 保持 movz 的值，
    # 后两条 movk 仍然拼出 target。
    conditional = bytearray(0x200)
    struct.pack_into("<4I", conditional, 0x100, 0xD280C589, 0x54000041, 0xF2A077A9, 0xF2C00149)
    assert liveguard._has_const_load(conditional, start_va, start_va + 16, target) is True


def test_liveguard_execution_unpatched_z8ext_preinit(liveguard_inputs):
    """在最小 z8-extended 镜像上直接运行未打桩的真实 runtime -> 0x401EDD50 -> wanted 路径。

    映射 0xA1171B000（4 KiB，清零）模拟启动前 [0xA1171B080] == 0 状态，断言：
    - 动态解码得到的 live_ui_engine_get == 0x401EDD50 且真实执行到 0x401EDDF0；
    - runtime() 返回 0，wanted(0) 返回 0；
    - 自定义快门音路径继续执行，且不破坏任何被调者保存寄存器（x19..x29、SP、x30）。
    """
    import unicorn
    from unicorn import arm64_const as R

    engine_get_va = _decode_engine_get_va(liveguard_inputs["base"])
    assert engine_get_va == ENGINE_GET_VA

    image = bytearray(liveguard_inputs["image"])
    spec = liveguard.derive_liveguard(liveguard_inputs["base"], image, liveguard_inputs["stock"])
    liveguard.apply_liveguard(image, spec)

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA03BD0000, 0x1000)  # 照片/短片模式字 0xA03BD062C
    uc.mem_map(0xA1171B000, 0x1000)  # fenestra 控制页（清零，供 0x401EDDF0 读 [0xA1171B080]）
    uc.mem_map(STATE_VA, 0x1000)  # card-wav 状态结构
    uc.mem_map(0xA0FF0000, 0x10000)  # 参数数组与栈
    uc.mem_map(0x50000000, 0x1000)  # LR 魔法页
    uc.mem_write(VA_BASE, bytes(image))

    # card-wav 状态：已绑定自定义 WAV（selected=1、pcm 与 pcm_bytes 非零），其余为 0
    uc.mem_write(STATE_VA + 0x5C4, struct.pack("<I", 1))
    uc.mem_write(STATE_VA + 0x48, struct.pack("<Q", 0xA0F00000))
    uc.mem_write(STATE_VA + 0x5C8, struct.pack("<I", 288000))
    args_va = 0xA0FF0000
    uc.mem_write(args_va, struct.pack("<16Q", *ARGS))

    sp0 = 0xA0FFFF00
    lr0 = 0x50000000
    callee_init = [0x1111_0000 + reg for reg in range(19, 30)]
    uc.reg_write(R.UC_ARM64_REG_SP, sp0)
    uc.reg_write(R.UC_ARM64_REG_LR, lr0)
    uc.reg_write(R.UC_ARM64_REG_X0, args_va)
    for reg, val in zip(range(19, 30), callee_init, strict=True):
        uc.reg_write(getattr(R, f"UC_ARM64_REG_X{reg}"), val)

    def _read_callee_and_sp():
        return (
            [uc.reg_read(getattr(R, f"UC_ARM64_REG_X{reg}")) for reg in range(19, 30)],
            uc.reg_read(R.UC_ARM64_REG_SP),
        )

    obs = {
        "visited_engine_get": False,
        "visited_engine_read": False,
        "shim_before": None,
        "shim_after": None,
        "runtime_ret": None,
        "wanted_ret": None,
    }

    def _hook_code(_uc, address, _size, _user_data):
        if address == engine_get_va:
            obs["visited_engine_get"] = True
        elif address == ENGINE_PAGE_READER_VA:
            obs["visited_engine_read"] = True
        elif address == SHIM_VA + 0x04:
            obs["shim_before"] = _read_callee_and_sp()
        elif address == SHIM_VA + 0x08:
            obs["runtime_ret"] = uc.reg_read(R.UC_ARM64_REG_X0)
        elif address == SHIM_VA + 0x0C:
            obs["wanted_ret"] = uc.reg_read(R.UC_ARM64_REG_X0) & 0xFFFFFFFF
            obs["shim_after"] = _read_callee_and_sp()

    uc.hook_add(unicorn.UC_HOOK_CODE, _hook_code)
    uc.emu_start(CARDWAV_API_VA, lr0, count=8000)

    assert obs["visited_engine_get"] is True, "real z8-extended 0x401EDD50 was not executed"
    assert obs["visited_engine_read"] is True, (
        "real z8-extended 0x401EDDF0 ([0xA1171B080] reader) was not executed"
    )
    assert obs["runtime_ret"] == 0, f"expected runtime() == 0 pre-init, got {obs['runtime_ret']:#x}"
    assert obs["wanted_ret"] == 0, f"expected wanted(0) == 0, got {obs['wanted_ret']:#x}"
    assert obs["shim_before"] is not None
    assert obs["shim_after"] == obs["shim_before"], "runtime()/wanted() clobbered callee-saved registers or SP"

    callee_end, sp_end = _read_callee_and_sp()
    assert uc.reg_read(R.UC_ARM64_REG_PC) == lr0, "m2_api did not return to the caller"
    assert sp_end == sp0, "stack not balanced"
    assert uc.reg_read(R.UC_ARM64_REG_X30) == lr0, "x30 (LR) clobbered"
    assert (uc.reg_read(R.UC_ARM64_REG_X0) & 0xFFFFFFFF) == 0
    assert callee_end == callee_init, "callee-saved registers x19..x29 clobbered"

    args_out = struct.unpack("<16Q", uc.mem_read(args_va, 128))
    active = struct.unpack("<I", uc.mem_read(STATE_VA + 8, 4))[0]
    assert 0x44F6CCD0 <= args_out[3] < 0x44F6D0D0, "callback slot not substituted"
    assert args_out[1] == 2
    assert active == 1
