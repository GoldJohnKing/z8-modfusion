"""spaf 默认全开跳板（z8aio/spaf_defaults）单元测试：结构校验、反汇编与 Unicorn 执行验证。"""

from __future__ import annotations

import json
import struct

import capstone
import pytest
import unicorn
from unicorn import arm64_const

from z8aio import tail
from z8aio.compose import compose
from z8aio.spaf_defaults import (
    DEFAULT_PHOTO_MASK,
    DEFAULT_VIDEO_MASK,
    HOOK_SITES,
    INIT_MAGIC,
    MASK_BASE_VA,
    PHOTO_BITS_VA,
    SHIM_LEN,
    SHIM_VA,
    VA_BASE,
    VIDEO_BITS_COUNT,
    VIDEO_BITS_VA,
    apply_spaf_defaults,
    derive_spaf_defaults,
)

# 与 spaf span[23] / span[27] 实测一致的指令与位表
_AF_GATE_BASE_LOAD_VA = 0x40F411E4
_AF_GATE_BASE_LOAD_WORD = 0x5800012E  # ldr x14, #0x40f41208
_AF_GATE_TAIL_WORDS = (
    0xB94005C9,  # 0x40F411E8: ldr w9, [x14, #4]
    0xB94009CC,  # 0x40F411EC: ldr w12, [x14, #8]
    0x7100031F,  # 0x40F411F0: cmp w24, #0
    0x1A8C0129,  # 0x40F411F4: csel w9, w9, w12, eq
    0x6A09011F,  # 0x40F411F8: tst w8, w9
    0x1A9F114B,  # 0x40F411FC: csel w11, w10, wzr, ne
)
_MENU_POP_BASE_LOAD_VA = 0x40F413AC
_MENU_POP_BASE_LOAD_WORD = 0x58000A69  # ldr x9, #0x40f414f8
_MENU_POP_ORIG_WORD = 0x7106AD1F  # 0x40F413B0: cmp w8, #0x1ab

_MENU_TOG_BASE_LOAD_VA = 0x40F41464
_MENU_TOG_BASE_LOAD_WORD = 0x580004B5  # ldr x21, #0x40f414f8
_MENU_TOG_ORIG_WORD = 0x7106AD1F  # 0x40F41468: cmp w8, #0x1ab

_LIT_A_VA = 0x40F41208
_LIT_B_VA = 0x40F414F8

_PHOTO_BITS = (0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x400)
_VIDEO_BITS = (0x1, 0x10, 0x20, 0x40, 0x80, 0x200, 0x400)

_SYNTH_LEN = max(
    (VIDEO_BITS_VA - VA_BASE) + VIDEO_BITS_COUNT * 4 + 0x100,  # 前像所在位置与位表
    tail.IMAGE_LEN,  # 尾部四页（跳板在页 D）
)
_SHIM_PAGE = SHIM_VA & ~0xFFF  # 跳板所在的页：页 D 0x44F74000


def _make_synthetic_images() -> tuple[bytearray, bytearray, bytearray]:
    """构造仅包含 spaf_defaults 前像锚点与零区的最小合成三镜像。"""
    stock = bytearray(_SYNTH_LEN)
    base = bytearray(_SYNTH_LEN)
    image = bytearray(_SYNTH_LEN)

    struct.pack_into("<I", image, _AF_GATE_BASE_LOAD_VA - VA_BASE, _AF_GATE_BASE_LOAD_WORD)
    for i, w in enumerate(_AF_GATE_TAIL_WORDS):
        struct.pack_into("<I", image, 0x40F411E8 - VA_BASE + i * 4, w)
    struct.pack_into("<Q", image, _LIT_A_VA - VA_BASE, MASK_BASE_VA)

    struct.pack_into("<I", image, _MENU_POP_BASE_LOAD_VA - VA_BASE, _MENU_POP_BASE_LOAD_WORD)
    struct.pack_into("<I", image, 0x40F413B0 - VA_BASE, _MENU_POP_ORIG_WORD)

    struct.pack_into("<I", image, _MENU_TOG_BASE_LOAD_VA - VA_BASE, _MENU_TOG_BASE_LOAD_WORD)
    struct.pack_into("<I", image, 0x40F41468 - VA_BASE, _MENU_TOG_ORIG_WORD)
    struct.pack_into("<Q", image, _LIT_B_VA - VA_BASE, MASK_BASE_VA)

    for i, bit in enumerate(_PHOTO_BITS):
        struct.pack_into("<I", image, PHOTO_BITS_VA - VA_BASE + i * 4, bit)
    for i, bit in enumerate(_VIDEO_BITS):
        struct.pack_into("<I", image, VIDEO_BITS_VA - VA_BASE + i * 4, bit)

    return stock, base, image


def _branch_target(word: int, pc: int) -> int | None:
    if (word >> 26) & 0x3F not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def test_derive_rejects_nonzero_shim_and_bad_preimage():
    """零区非零、任一挂钩/前驱指令失配、字面量池失配或位表 OR 失配都必须抛 RuntimeError。"""
    stock, base, image = _make_synthetic_images()
    spec = derive_spaf_defaults(bytes(base), bytes(image), bytes(stock))
    assert spec.shim_va == SHIM_VA
    assert len(spec.shim) == SHIM_LEN
    assert len(spec.hooks) == 3

    # 1) 零区非零（分别污染 stock / base / image）
    for which in ("stock", "base", "image"):
        s, b, im = _make_synthetic_images()
        target = {"stock": s, "base": b, "image": im}[which]
        target[SHIM_VA - VA_BASE + 0x40] = 0x01
        with pytest.raises(RuntimeError, match="not zero"):
            derive_spaf_defaults(bytes(b), bytes(im), bytes(s))

    # 2) 三处挂钩位指令或前一条基址加载指令篡改
    for va in (
        _AF_GATE_BASE_LOAD_VA,
        0x40F411E8,
        _MENU_POP_BASE_LOAD_VA,
        0x40F413B0,
        _MENU_TOG_BASE_LOAD_VA,
        0x40F41468,
    ):
        s, b, im = _make_synthetic_images()
        struct.pack_into("<I", im, va - VA_BASE, 0xD503201F)  # nop
        with pytest.raises(RuntimeError):
            derive_spaf_defaults(bytes(b), bytes(im), bytes(s))

    # 3) 两个字面量池篡改
    for lit_va in (_LIT_A_VA, _LIT_B_VA):
        s, b, im = _make_synthetic_images()
        struct.pack_into("<Q", im, lit_va - VA_BASE, 0x0A02A60668)
        with pytest.raises(RuntimeError, match="literal|mask base"):
            derive_spaf_defaults(bytes(b), bytes(im), bytes(s))

    # 4) 照片/视频位表 OR 失配
    s, b, im = _make_synthetic_images()
    struct.pack_into("<I", im, PHOTO_BITS_VA - VA_BASE, 0)
    with pytest.raises(RuntimeError, match="photo"):
        derive_spaf_defaults(bytes(b), bytes(im), bytes(s))

    s, b, im = _make_synthetic_images()
    struct.pack_into("<I", im, VIDEO_BITS_VA - VA_BASE, 0)
    with pytest.raises(RuntimeError, match="video"):
        derive_spaf_defaults(bytes(b), bytes(im), bytes(s))


def test_shim_disassembly_and_zero_ram_literals():
    """Capstone 逐条核对 3×64 B 跳板形态，且跳板中不含 RAM 绝对地址字面量。"""
    stock, base, image = _make_synthetic_images()
    spec = derive_spaf_defaults(bytes(base), bytes(image), bytes(stock))
    apply_spaf_defaults(image, spec)

    # 三处挂钩为无条件 b → 对应 64 字节入口
    assert len(HOOK_SITES) == 3
    for idx, (hook_va, _orig, hook_word, _tag) in enumerate(spec.hooks):
        disk_word = struct.unpack_from("<I", image, hook_va - VA_BASE)[0]
        assert disk_word == hook_word
        assert (disk_word >> 26) == 0x05
        assert _branch_target(disk_word, hook_va) == SHIM_VA + idx * 0x40

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    expected_replays = [
        ("ldr", "w9, [x14, #4]", 0x40F411EC),
        ("cmp", "w8, #0x1ab", 0x40F413B4),
        ("cmp", "w8, #0x1ab", 0x40F4146C),
    ]
    for idx, (rep_mn, rep_ops, ret_va) in enumerate(expected_replays):
        entry_va = SHIM_VA + idx * 0x40
        chunk = spec.shim[idx * 0x40 : (idx + 1) * 0x40]
        insns = list(md.disasm(chunk, entry_va))
        assert len(insns) == 16, f"entry {idx} decoded {len(insns)} insns"
        mnemonics = [ins.mnemonic for ins in insns]
        assert mnemonics == [
            "ldar",
            "mov",
            "movk",
            "cmp",
            "b.eq",
            "ldr",
            "ldr",
            "orr",
            "cbnz",
            "mov",
            "str",
            "mov",
            "str",
            "stlr",
            rep_mn,
            "b",
        ]
        # 校验魔数与默认掩码立即数
        assert f"#{hex(INIT_MAGIC & 0xFFFF)}" in insns[1].op_str
        assert f"#{hex((INIT_MAGIC >> 16) & 0xFFFF)}" in insns[2].op_str
        assert f"#{hex(DEFAULT_PHOTO_MASK)}" in insns[9].op_str
        assert f"#{hex(DEFAULT_VIDEO_MASK)}" in insns[11].op_str
        assert insns[14].op_str == rep_ops
        assert _branch_target(struct.unpack_from("<I", chunk, 15 * 4)[0], entry_va + 15 * 4) == ret_va

    # 跳板内部绝不携带 0x0A03D49D04 或其低 32 位 0x03D49D04
    assert struct.pack("<I", MASK_BASE_VA & 0xFFFFFFFF) not in spec.shim
    assert struct.pack("<Q", MASK_BASE_VA) not in spec.shim


def test_shim_address_and_branch_words_follow_the_tail_layout():
    """跳板在尾部页 D 的起始 0x44F74000，三个入口各 64 字节；挂钩与回跳的 b 由地址算出。

    下面按固定值逐项核对。
    """
    assert SHIM_VA == 0x44F74000 == tail.UNITS["spaf-defaults-shim"][0]
    assert SHIM_LEN == 0xC0 == tail.UNITS["spaf-defaults-shim"][1]
    stock, base, image = _make_synthetic_images()
    spec = derive_spaf_defaults(bytes(base), bytes(image), bytes(stock))
    apply_spaf_defaults(image, spec)
    assert [hook_word for _hook_va, _orig, hook_word, _tag in spec.hooks] == [
        0x1500CB86,  # b 0x40F411E8 → 0x44F74000
        0x1500CB24,  # b 0x40F413B0 → 0x44F74040
        0x1500CB06,  # b 0x40F41468 → 0x44F74080
    ]
    assert [struct.unpack_from("<I", spec.shim, idx * 0x40 + 0x3C)[0] for idx in range(3)] == [
        0x16FF346C,  # b 0x44F7403C → 0x40F411EC
        0x16FF34CE,  # b 0x44F7407C → 0x40F413B4
        0x16FF34EC,  # b 0x44F740BC → 0x40F4146C
    ]
    # 跳板体落在页 D 的 [0x44F74000, 0x44F740C0)，页 D 其余字节不写
    off = SHIM_VA - VA_BASE
    assert image[off : off + SHIM_LEN] == spec.shim
    assert not any(image[off + SHIM_LEN : _SHIM_PAGE - VA_BASE + 0x1000])


def test_derive_rejects_a_shim_length_that_differs_from_the_tail_unit(monkeypatch):
    """跳板长度与 tail.UNITS 里 spaf-defaults-shim 的长度不符：构建失败。"""
    units = dict(tail.UNITS)
    units["spaf-defaults-shim"] = (units["spaf-defaults-shim"][0], SHIM_LEN - 1)
    monkeypatch.setattr(tail, "UNITS", units)
    stock, base, image = _make_synthetic_images()
    with pytest.raises(RuntimeError, match="tail unit spaf-defaults-shim length"):
        derive_spaf_defaults(bytes(base), bytes(image), bytes(stock))


def _run_entry(
    image: bytes,
    entry_index: int,
    initial_words: tuple[int, int, int],
    *,
    af_mode_bit: int = 0x1,
    is_video: int = 0,
    w10_type: int = 7,
    page_id: int = 0x1AB,
) -> dict:
    """用 Unicorn 执行指定入口并返回内存三字、输出寄存器与非临时寄存器快照。"""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    # 映射跳板所在的页 D 和挂钩页 0x40F41000
    uc.mem_map(_SHIM_PAGE, 0x1000)
    uc.mem_map(0x40F41000, 0x2000)
    uc.mem_map(0x0A03D49000, 0x2000)
    uc.mem_map(0x0A04000000, 0x2000)  # 栈

    uc.mem_write(_SHIM_PAGE, bytes(image[_SHIM_PAGE - VA_BASE : _SHIM_PAGE - VA_BASE + 0x1000]))
    uc.mem_write(0x40F41000, bytes(image[0x40F41000 - VA_BASE : 0x40F41000 - VA_BASE + 0x1000]))
    uc.mem_write(MASK_BASE_VA, struct.pack("<3I", *initial_words))

    sentinel_sp = 0x0A04001000
    sentinel_lr = 0x40F41FFC
    base_regs = {
        arm64_const.UC_ARM64_REG_SP: sentinel_sp,
        arm64_const.UC_ARM64_REG_X30: sentinel_lr,
        arm64_const.UC_ARM64_REG_X0: 0x11110000,
        arm64_const.UC_ARM64_REG_X1: 0x11110001,
        arm64_const.UC_ARM64_REG_X2: 0x11110002,
        arm64_const.UC_ARM64_REG_X3: 0x11110003,
        arm64_const.UC_ARM64_REG_X13: 0x11110013,
        arm64_const.UC_ARM64_REG_X15: 0x11110015,
        arm64_const.UC_ARM64_REG_X19: 0x11110019,
        arm64_const.UC_ARM64_REG_X20: 0x11110020,
        arm64_const.UC_ARM64_REG_X22: 0x11110022,
        arm64_const.UC_ARM64_REG_X23: 0x11110023,
        arm64_const.UC_ARM64_REG_X24: is_video,
        arm64_const.UC_ARM64_REG_X25: 0x11110025,
        arm64_const.UC_ARM64_REG_X26: 0x11110026,
        arm64_const.UC_ARM64_REG_X29: 0x11110029,
    }
    if entry_index == 0:
        # AF 门控：0x40F411E8 -> 0x40F41200（含 tst + csel w11）
        start_va, stop_va = 0x40F411E8, 0x40F41200
        base_regs[arm64_const.UC_ARM64_REG_X8] = af_mode_bit
        base_regs[arm64_const.UC_ARM64_REG_X10] = w10_type
        base_regs[arm64_const.UC_ARM64_REG_X14] = MASK_BASE_VA
        base_regs[arm64_const.UC_ARM64_REG_X21] = 0x11110021
        preserved = [
            arm64_const.UC_ARM64_REG_SP,
            arm64_const.UC_ARM64_REG_X30,
            arm64_const.UC_ARM64_REG_X0,
            arm64_const.UC_ARM64_REG_X1,
            arm64_const.UC_ARM64_REG_X2,
            arm64_const.UC_ARM64_REG_X3,
            arm64_const.UC_ARM64_REG_X8,
            arm64_const.UC_ARM64_REG_X10,
            arm64_const.UC_ARM64_REG_X13,
            arm64_const.UC_ARM64_REG_X14,
            arm64_const.UC_ARM64_REG_X15,
            arm64_const.UC_ARM64_REG_X19,
            arm64_const.UC_ARM64_REG_X20,
            arm64_const.UC_ARM64_REG_X21,
            arm64_const.UC_ARM64_REG_X24,
            arm64_const.UC_ARM64_REG_X29,
        ]
    elif entry_index == 1:
        # 菜单绘制：0x40F413B0 -> 0x40F413B4（重放 cmp w8, #0x1ab）
        start_va, stop_va = 0x40F413B0, 0x40F413B4
        base_regs[arm64_const.UC_ARM64_REG_X8] = page_id
        base_regs[arm64_const.UC_ARM64_REG_X9] = MASK_BASE_VA
        base_regs[arm64_const.UC_ARM64_REG_X21] = 0x11110021
        preserved = [
            arm64_const.UC_ARM64_REG_SP,
            arm64_const.UC_ARM64_REG_X30,
            arm64_const.UC_ARM64_REG_X0,
            arm64_const.UC_ARM64_REG_X8,
            arm64_const.UC_ARM64_REG_X9,
            arm64_const.UC_ARM64_REG_X13,
            arm64_const.UC_ARM64_REG_X15,
            arm64_const.UC_ARM64_REG_X19,
            arm64_const.UC_ARM64_REG_X20,
            arm64_const.UC_ARM64_REG_X21,
            arm64_const.UC_ARM64_REG_X22,
            arm64_const.UC_ARM64_REG_X23,
            arm64_const.UC_ARM64_REG_X29,
        ]
    else:
        # 菜单切换：0x40F41468 -> 0x40F4146C（重放 cmp w8, #0x1ab）
        start_va, stop_va = 0x40F41468, 0x40F4146C
        base_regs[arm64_const.UC_ARM64_REG_X8] = page_id
        base_regs[arm64_const.UC_ARM64_REG_X21] = MASK_BASE_VA
        preserved = [
            arm64_const.UC_ARM64_REG_SP,
            arm64_const.UC_ARM64_REG_X30,
            arm64_const.UC_ARM64_REG_X0,
            arm64_const.UC_ARM64_REG_X8,
            arm64_const.UC_ARM64_REG_X13,
            arm64_const.UC_ARM64_REG_X15,
            arm64_const.UC_ARM64_REG_X19,
            arm64_const.UC_ARM64_REG_X20,
            arm64_const.UC_ARM64_REG_X21,
            arm64_const.UC_ARM64_REG_X22,
            arm64_const.UC_ARM64_REG_X23,
            arm64_const.UC_ARM64_REG_X29,
        ]

    for reg, val in base_regs.items():
        uc.reg_write(reg, val)

    uc.emu_start(start_va, stop_va, count=64)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == stop_va

    for reg in preserved:
        assert uc.reg_read(reg) == base_regs[reg], (
            f"entry {entry_index} clobbered reg {reg}: got {hex(uc.reg_read(reg))}, expected {hex(base_regs[reg])}"
        )

    words = struct.unpack("<3I", uc.mem_read(MASK_BASE_VA, 12))
    nzcv = uc.reg_read(arm64_const.UC_ARM64_REG_NZCV)
    w11 = uc.reg_read(arm64_const.UC_ARM64_REG_W11) & 0xFFFFFFFF
    return {"words": words, "z_flag": (nzcv >> 30) & 1, "w11": w11}


def test_unicorn_all_six_scenarios_and_register_preservation():
    """Unicorn 验证三入口在 6 个场景下的行为与寄存器保护。"""
    stock, base, image = _make_synthetic_images()
    spec = derive_spaf_defaults(bytes(base), bytes(image), bytes(stock))
    apply_spaf_defaults(image, spec)
    img_bytes = bytes(image)

    for entry_idx in (0, 1, 2):
        # 1) 首次刷机全 0 -> 写入 {ZAF2, 0x5FF, 0x6F1}
        r = _run_entry(img_bytes, entry_idx, (0, 0, 0), af_mode_bit=0x1, is_video=0, w10_type=7, page_id=0x1AB)
        assert r["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
        if entry_idx == 0:
            assert r["w11"] == 7
        else:
            assert r["z_flag"] == 1  # cmp w8, #0x1ab 成立

        # 2) 热路径（已带 ZAF2）-> 原样保持
        r = _run_entry(img_bytes, entry_idx, (INIT_MAGIC, 0x123, 0x456), af_mode_bit=0x1, is_video=0, w10_type=5, page_id=0x1B1)
        assert r["words"] == (INIT_MAGIC, 0x123, 0x456)
        if entry_idx == 0:
            assert r["w11"] == 5
        else:
            assert r["z_flag"] == 0  # cmp w8, #0x1ab 不等

        # 3a) 旧版仅照片非 0 -> 保留原掩码，仅补写 ZAF2
        r = _run_entry(img_bytes, entry_idx, (0, 0x5F1, 0), af_mode_bit=0x1, is_video=1, w10_type=7)
        assert r["words"] == (INIT_MAGIC, 0x5F1, 0)
        if entry_idx == 0:
            assert r["w11"] == 0  # 视频掩码原为 0，保持关闭

        # 3b) 旧版仅视频非 0 -> 保留原掩码，仅补写 ZAF2
        r = _run_entry(img_bytes, entry_idx, (0, 0, 0x6F0), af_mode_bit=0x10, is_video=1, w10_type=7)
        assert r["words"] == (INIT_MAGIC, 0, 0x6F0)
        if entry_idx == 0:
            assert r["w11"] == 7

        # 4) 用户手动全关且带 ZAF2 -> 保持全 0，绝不重置为全开
        r = _run_entry(img_bytes, entry_idx, (INIT_MAGIC, 0, 0), af_mode_bit=0x1, is_video=0, w10_type=7)
        assert r["words"] == (INIT_MAGIC, 0, 0)
        if entry_idx == 0:
            assert r["w11"] == 0

        # 5) 恢复出厂后清零 -> 重新初始化为全开（视频模式也全开）
        r = _run_entry(img_bytes, entry_idx, (0, 0, 0), af_mode_bit=0x200, is_video=1, w10_type=3)
        assert r["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
        if entry_idx == 0:
            assert r["w11"] == 3

    # 6) 不支持对焦模式（w8 == 0，例如微点 AF）：首次初始化写入全开掩码，但本帧仍输出 w11 == 0
    r = _run_entry(img_bytes, 0, (0, 0, 0), af_mode_bit=0, is_video=0, w10_type=7)
    assert r["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert r["w11"] == 0

# ---- 合成集成（compose 真实流水线）----


@pytest.fixture(scope="module")
def composed(tmp_path_factory):
    out = tmp_path_factory.mktemp("aio-spaf-defaults")
    r = compose(out_dir=out)
    return {"result": r, "main": r.main.read_bytes(), "report": json.loads(r.report.read_text())}


def _emulate_composed_gate(main: bytes, *, mode: int, is_video: int, w10: int, words: tuple[int, int, int]):
    """在合成镜像上从 0x40F41100 起跑完整 AF 门控，返回 (内存三字, w11)。"""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0x0A03D49000, 0x2000)
    uc.mem_map(0x0A04000000, 0x2000)
    uc.mem_write(0x40160000, main)  # 跳板在尾部四页（81,807,709 字节之后），写整镜像
    uc.mem_write(MASK_BASE_VA, struct.pack("<3I", *words))
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0x0A04001000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X24, is_video)
    uc.reg_write(arm64_const.UC_ARM64_REG_W0, mode)
    uc.reg_write(arm64_const.UC_ARM64_REG_W10, w10)
    # 0x40F41200 是 b 0x40F18DFC（离开 AF 门控）
    uc.emu_start(0x40F41100, 0x40F41200, count=200)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x40F41200
    got = struct.unpack("<3I", uc.mem_read(MASK_BASE_VA, 12))
    return got, uc.reg_read(arm64_const.UC_ARM64_REG_W11) & 0xFFFFFFFF


def _emulate_composed_menu_populate(main: bytes, *, page_id: int, words: tuple[int, int, int]):
    """在合成镜像上从 0x40F413AC（ldr x9, #0x40f414f8）起跑至 0x40F413E4，返回 (内存三字, w20)。"""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0x0A03D49000, 0x2000)
    uc.mem_map(0x0A04000000, 0x2000)
    uc.mem_write(0x40160000, main)  # 跳板在尾部四页（81,807,709 字节之后），写整镜像
    uc.mem_write(MASK_BASE_VA, struct.pack("<3I", *words))
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0x0A04001000)
    uc.reg_write(arm64_const.UC_ARM64_REG_W8, page_id)
    uc.emu_start(0x40F413AC, 0x40F413E4, count=200)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x40F413E4
    got = struct.unpack("<3I", uc.mem_read(MASK_BASE_VA, 12))
    return got, uc.reg_read(arm64_const.UC_ARM64_REG_W20) & 0xFFFFFFFF


def _emulate_composed_menu_toggle(main: bytes, *, page_id: int, row_idx: int, words: tuple[int, int, int]):
    """在合成镜像上从 0x40F41464（ldr x21, #0x40f414f8）起跑至 0x40F414A4，返回 (内存三字, x21)。"""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0x0A03D49000, 0x2000)
    uc.mem_map(0x0A04000000, 0x2000)
    uc.mem_write(0x40160000, main)  # 跳板在尾部四页（81,807,709 字节之后），写整镜像
    uc.mem_write(MASK_BASE_VA, struct.pack("<3I", *words))
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0x0A04001000)
    uc.reg_write(arm64_const.UC_ARM64_REG_W8, page_id)
    uc.reg_write(arm64_const.UC_ARM64_REG_W20, row_idx)
    uc.emu_start(0x40F41464, 0x40F414A4, count=200)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x40F414A4
    got = struct.unpack("<3I", uc.mem_read(MASK_BASE_VA, 12))
    return got, uc.reg_read(arm64_const.UC_ARM64_REG_X21)


@pytest.mark.slow
def test_spaf_defaults_composed_integration(composed):
    """合成镜像里三处挂钩指向跳板、登记为 z8aio/spaf_defaults，且 AF 门控全路径按预期工作。"""
    main = composed["main"]
    r = composed["result"]

    # 1) 三处挂钩：b → 0x44F74000 / 0x44F74040 / 0x44F74080
    expected_hooks = (
        (0x40F411E8, "spaf-defaults-gate"),
        (0x40F413B0, "spaf-defaults-menu-populate"),
        (0x40F41468, "spaf-defaults-menu-toggle"),
    )
    for idx, (hook_va, _tag) in enumerate(expected_hooks):
        w = struct.unpack_from("<I", main, hook_va - VA_BASE)[0]
        assert (w >> 26) == 0x05
        assert _branch_target(w, hook_va) == SHIM_VA + idx * 0x40

    # 2) 登记恰为 3 条挂钩 + 1 条跳板
    writes = r.applied.get("z8aio/spaf_defaults", [])
    assert len(writes) == 4
    assert {w.tag for w in writes} == {
        "spaf-defaults-gate",
        "spaf-defaults-menu-populate",
        "spaf-defaults-menu-toggle",
        "spaf-defaults-shim",
    }
    shim_w = next(w for w in writes if w.tag == "spaf-defaults-shim")
    assert shim_w.offset == SHIM_VA - VA_BASE and len(shim_w.new) == SHIM_LEN
    for w in writes:
        if w.tag != "spaf-defaults-shim":
            assert len(w.new) == 4 and main[w.offset : w.offset + 4] == w.new

    # 3) report.json 字段
    sd = composed["report"]["spaf_defaults"]
    assert sd["shim_va"] == "0x44f74000"
    assert sd["shim_len"] == 0xC0
    assert sd["init_magic"] == "0x3246415a"
    assert sd["mask_base"] == "0xa03d49d04"
    assert sd["default_photo_mask"] == 0x5FF
    assert sd["default_video_mask"] == 0x6F1
    assert sd["hooks"] == [
        {"va": "0x40f411e8", "target": "0x44f74000", "tag": "spaf-defaults-gate"},
        {"va": "0x40f413b0", "target": "0x44f74040", "tag": "spaf-defaults-menu-populate"},
        {"va": "0x40f41468", "target": "0x44f74080", "tag": "spaf-defaults-menu-toggle"},
    ]

    # 4) Unicorn：合成镜像真实执行 AF 门控全路径（0x40F41100 → 0x40F41200）
    words, w11 = _emulate_composed_gate(main, mode=1, is_video=0, w10=7, words=(0, 0, 0))
    assert words == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert w11 == 7
    words, w11 = _emulate_composed_gate(main, mode=1, is_video=0, w10=7, words=(INIT_MAGIC, 0, 0))
    assert words == (INIT_MAGIC, 0, 0) and w11 == 0
    words, w11 = _emulate_composed_gate(main, mode=1, is_video=1, w10=3, words=(0, 0x5F1, 0))
    assert words == (INIT_MAGIC, 0x5F1, 0) and w11 == 0
    # 5) 菜单绘制（从 0x40F413AC 字面量加载起跑至 0x40F413E4，实测读取 0x40F414F8 与加载掩码到 w20）
    pop_words, pop_w20 = _emulate_composed_menu_populate(main, page_id=0x1AB, words=(0, 0, 0))
    assert pop_words == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert pop_w20 == DEFAULT_PHOTO_MASK
    pop_words, pop_w20 = _emulate_composed_menu_populate(main, page_id=0x1B1, words=(0, 0, 0))
    assert pop_words == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert pop_w20 == DEFAULT_VIDEO_MASK
    pop_words, pop_w20 = _emulate_composed_menu_populate(main, page_id=0x1AB, words=(INIT_MAGIC, 0, 0))
    assert pop_words == (INIT_MAGIC, 0, 0) and pop_w20 == 0

    # 6) 菜单切换（从 0x40F41464 字面量加载起跑至 0x40F414A4，实测读取 0x40F414F8 并定位目标掩码指针 x21）
    tog_words, tog_x21 = _emulate_composed_menu_toggle(main, page_id=0x1AB, row_idx=0, words=(0, 0, 0))
    assert tog_words == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert tog_x21 == MASK_BASE_VA + 4
    tog_words, tog_x21 = _emulate_composed_menu_toggle(main, page_id=0x1B1, row_idx=0, words=(0, 0, 0))
    assert tog_words == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert tog_x21 == MASK_BASE_VA + 8

def test_encoder_helpers_movk_and_branch_bounds():
    """私有编码辅助函数边界：_movk_w(lsl=0) 与 _b_cond/_cbnz_w 的有符号 19 位范围校验。"""
    from z8aio.spaf_defaults import _b_cond, _cbnz_w, _movk_w

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)

    # _movk_w: lsl=0 不得带 lsl #16；lsl=16 带 lsl #16；非法 lsl 报 ValueError
    w0 = _movk_w(1, 0x1234, 0)
    ins0 = next(md.disasm(struct.pack("<I", w0), 0x40000000))
    assert ins0.mnemonic == "movk" and ins0.op_str == "w1, #0x1234"
    w16 = _movk_w(1, 0x1234, 16)
    ins16 = next(md.disasm(struct.pack("<I", w16), 0x40000000))
    assert ins16.mnemonic == "movk" and ins16.op_str == "w1, #0x1234, lsl #16"
    for bad_lsl in (-16, 8, 32):
        with pytest.raises(ValueError):
            _movk_w(1, 0x1234, bad_lsl)

    # _cbnz_w 与 _b_cond：合法负偏移 -4 通过；有符号 19 位越界（±1 MiB 边界外）抛 ValueError
    cbnz_neg = _cbnz_w(9, -4)
    ins_cbnz = next(md.disasm(struct.pack("<I", cbnz_neg), 0x40000004))
    assert ins_cbnz.mnemonic == "cbnz" and ins_cbnz.op_str == "w9, #0x40000000"

    bcond_neg = _b_cond(0, -4)
    ins_bcond = next(md.disasm(struct.pack("<I", bcond_neg), 0x40000004))
    assert ins_bcond.mnemonic == "b.eq" and ins_bcond.op_str == "#0x40000000"

    for bad_delta in (0x100000, -0x100004, 2):
        with pytest.raises(ValueError):
            _cbnz_w(9, bad_delta)
        with pytest.raises(ValueError):
            _b_cond(0, bad_delta)