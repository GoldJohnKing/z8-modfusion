"""spaf 默认全开：主体识别开关掩码的延迟初始化跳板。

实测依据（refs/z8-single-point-subject-detection @ v36-lite 的 data/ 与合成镜像反汇编）：

- 上游把照片/视频主体识别开关掩码从原厂的 0xA02A60668（每次开机被模板覆盖）搬到
  DS 组 0x0A 条目 0 的银行 1 存储 [0xA03D49D04, 0xA03D49D24)（32 字节，随设置块
  保存与恢复）：+4 照片掩码（10 个位，全开 0x5FF）、+8 视频掩码（7 个位，全开
  0x6F1）。+0 上游不用。
- 原厂不初始化这块存储（条目默认模板全零），所以首次刷机或恢复出厂后掩码全 0，
  菜单显示全部未勾选，所有对焦模式都没有主体识别。上游文档
  docs/05-known-issues.md 第 2 节记为「No default-value fallback」。
- 上游代码里直接从字面量池加载基址并访问掩码的入口共三处，都在 AF 压缩块（span[23]）内；
  arena 保存桩仅在菜单切换入口之后经寄存器读取并比较地址。上述三处入口的前一条
  指令都把基址 0xA03D49D04 装进了寄存器：
    AF 门控   0x40F411E8  ldr w9, [x14, #4]   （x14 来自 0x40F411E4；临时 w9/w11/w12）
    菜单绘制  0x40F413B0  cmp w8, #0x1ab      （x9  来自 0x40F413AC；临时 w10/w11/w12）
    菜单切换  0x40F41468  cmp w8, #0x1ab      （x21 来自 0x40F41464；临时 w9/w10/w11）

做法：三处各换成一条 b，跳到尾部页 D 0x44F74000 起的三个 64 字节入口。入口先读 +0 的标记字：
  - 标记已是 ZAF2：直接重放原指令并返回；
  - 否则读 +4/+8，两者都为 0 就写入默认全开值；随后写入 ZAF2，重放原指令并返回。
旧版固件已经存下的非 0 掩码原样保留（只补标记），用户手动全关的状态因为标记还在
而不会被重新打开。入口只用基址寄存器和三个调用方随后立即覆写的临时寄存器，
不改 x30、sp 和 sp 所指内存；读标记用 ldar、写标记用 stlr，标记最后写入。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from . import tail
from .relocate import reencode_branch

VA_BASE = 0x40160000
SHIM_VA = tail.UNITS["spaf-defaults-shim"][0]  # 尾部页 D +0x000（z8aio/tail）
SHIM_LEN = 0xC0  # 三个入口各 64 字节，须等于 tail.UNITS["spaf-defaults-shim"][1]
ENTRY_LEN = 0x40
MASK_BASE_VA = 0x0A03D49D04  # DS 组 0x0A 条目 0 银行 1 存储首字
INIT_MAGIC = 0x3246415A  # 'ZAF2'
DEFAULT_PHOTO_MASK = 0x5FF
DEFAULT_VIDEO_MASK = 0x6F1

GATE_HOOK_VA = 0x40F411E8
GATE_BASE_LOAD_VA = 0x40F411E4
GATE_BASE_LOAD_WORD = 0x5800012E  # ldr x14, #0x40f41208
GATE_ORIG_WORD = 0xB94005C9  # ldr w9, [x14, #4]
GATE_BASE_REG = 14
GATE_RETURN_VA = 0x40F411EC

POP_HOOK_VA = 0x40F413B0
POP_BASE_LOAD_VA = 0x40F413AC
POP_BASE_LOAD_WORD = 0x58000A69  # ldr x9, #0x40f414f8
POP_ORIG_WORD = 0x7106AD1F  # cmp w8, #0x1ab
POP_BASE_REG = 9
POP_RETURN_VA = 0x40F413B4

TOGGLE_HOOK_VA = 0x40F41468
TOGGLE_BASE_LOAD_VA = 0x40F41464
TOGGLE_BASE_LOAD_WORD = 0x580004B5  # ldr x21, #0x40f414f8
TOGGLE_ORIG_WORD = 0x7106AD1F  # cmp w8, #0x1ab
TOGGLE_BASE_REG = 21
TOGGLE_RETURN_VA = 0x40F4146C

# 两个 64 位字面量池（指向 MASK_BASE_VA），分别供 AF 门控与菜单两处使用
LITERAL_A_VA = 0x40F41208
LITERAL_B_VA = 0x40F414F8

# 开关位表（span[27] 内）：照片 10 项、视频 7 项，按位或即全开掩码
PHOTO_BITS_VA = 0x4327A528
PHOTO_BITS_COUNT = 10
VIDEO_BITS_VA = 0x4327A92C
VIDEO_BITS_COUNT = 7


@dataclass(frozen=True)
class HookSite:
    """一处挂钩：hook_va 处的 orig_word 换成跳往 entry_va 的 b。"""

    tag: str
    hook_va: int
    orig_word: int
    base_load_va: int
    base_load_word: int
    base_reg: int
    scratch_regs: tuple[int, int, int]
    return_va: int

    @property
    def entry_va(self) -> int:
        return SHIM_VA + HOOK_SITES.index(self) * ENTRY_LEN


HOOK_SITES: tuple[HookSite, ...] = (
    HookSite(
        "spaf-defaults-gate",
        GATE_HOOK_VA,
        GATE_ORIG_WORD,
        GATE_BASE_LOAD_VA,
        GATE_BASE_LOAD_WORD,
        GATE_BASE_REG,
        (9, 11, 12),
        GATE_RETURN_VA,
    ),
    HookSite(
        "spaf-defaults-menu-populate",
        POP_HOOK_VA,
        POP_ORIG_WORD,
        POP_BASE_LOAD_VA,
        POP_BASE_LOAD_WORD,
        POP_BASE_REG,
        (10, 11, 12),
        POP_RETURN_VA,
    ),
    HookSite(
        "spaf-defaults-menu-toggle",
        TOGGLE_HOOK_VA,
        TOGGLE_ORIG_WORD,
        TOGGLE_BASE_LOAD_VA,
        TOGGLE_BASE_LOAD_WORD,
        TOGGLE_BASE_REG,
        (9, 10, 11),
        TOGGLE_RETURN_VA,
    ),
)


@dataclass(frozen=True)
class SpafDefaultsSpec:
    shim: bytes
    shim_va: int
    # 每项 (hook_va, orig_word, hook_word, tag)
    hooks: tuple[tuple[int, int, int, str], ...]


def _word_at_va(img: bytes | bytearray, va: int) -> int:
    return struct.unpack_from("<I", img, va - VA_BASE)[0]


# ---- AArch64 指令编码 ----


def _ldar_w(rt: int, rn: int) -> int:
    """ldar Wt, [Xn]（32 位，size=10）"""
    return 0x88DFFC00 | (rn << 5) | rt


def _stlr_w(rt: int, rn: int) -> int:
    """stlr Wt, [Xn]（32 位，size=10）"""
    return 0x889FFC00 | (rn << 5) | rt


def _ldr_w_imm(rt: int, rn: int, imm12: int) -> int:
    """ldr Wt, [Xn, #imm12]（无符号偏移，单位 4 字节）"""
    return 0xB9400000 | ((imm12 // 4) << 10) | (rn << 5) | rt


def _str_w_imm(rt: int, rn: int, imm12: int) -> int:
    """str Wt, [Xn, #imm12]"""
    return 0xB9000000 | ((imm12 // 4) << 10) | (rn << 5) | rt


def _movz_w(rd: int, imm16: int) -> int:
    return 0x52800000 | ((imm16 & 0xFFFF) << 5) | rd


def _movk_w(rd: int, imm16: int, lsl: int) -> int:
    if lsl not in (0, 16):
        raise ValueError(f"movk w-register shift must be 0 or 16, got {lsl}")
    return 0x72800000 | ((lsl // 16) << 21) | ((imm16 & 0xFFFF) << 5) | rd


def _cmp_w_reg(rn: int, rm: int) -> int:
    """cmp Wn, Wm（即 subs wzr, Wn, Wm）"""
    return 0x6B00001F | (rm << 16) | (rn << 5)


def _orr_w_reg(rd: int, rn: int, rm: int) -> int:
    return 0x2A000000 | (rm << 16) | (rn << 5) | rd


def _imm19(delta: int, what: str) -> int:
    if delta % 4:
        raise ValueError(f"{what} delta not multiple of 4: {delta}")
    off = delta // 4
    if not (-0x40000 <= off < 0x40000):
        raise ValueError(f"{what} delta out of signed 19-bit range: {delta}")
    return off & 0x7FFFF


def _b_cond(cond: int, delta: int) -> int:
    """b.cond pc+delta"""
    return 0x54000000 | (_imm19(delta, "b.cond") << 5) | cond


def _cbnz_w(rt: int, delta: int) -> int:
    return 0x35000000 | (_imm19(delta, "cbnz") << 5) | rt


def _b(pc: int, target: int) -> int:
    return reencode_branch(0x14000000, pc, target)


def _entry(site: HookSite) -> bytes:
    """合成一个 64 字节入口（16 条指令）。"""
    b = site.base_reg
    t0, t1, t2 = site.scratch_regs
    words = [
        _ldar_w(t0, b),                       # +0x00 wT0 = [xB]
        _movz_w(t1, INIT_MAGIC & 0xFFFF),     # +0x04
        _movk_w(t1, INIT_MAGIC >> 16, 16),    # +0x08 wT1 = ZAF2
        _cmp_w_reg(t0, t1),                   # +0x0C
        _b_cond(0, 0x28),                     # +0x10 b.eq +0x38（已初始化，重放原指令）
        _ldr_w_imm(t0, b, 4),                 # +0x14 wT0 = photo
        _ldr_w_imm(t2, b, 8),                 # +0x18 wT2 = video
        _orr_w_reg(t0, t0, t2),               # +0x1C wT0 = photo | video
        _cbnz_w(t0, 0x14),                    # +0x20 cbnz wT0 → +0x34（已有配置，跳过写默认）
        _movz_w(t0, DEFAULT_PHOTO_MASK),      # +0x24
        _str_w_imm(t0, b, 4),                 # +0x28 [xB+4] = 0x5FF
        _movz_w(t0, DEFAULT_VIDEO_MASK),      # +0x2C
        _str_w_imm(t0, b, 8),                 # +0x30 [xB+8] = 0x6F1
        _stlr_w(t1, b),                       # +0x34 [xB] = ZAF2
        site.orig_word,                       # +0x38 重放原指令
        _b(site.entry_va + 0x3C, site.return_va),  # +0x3C b 回挂钩点下一条
    ]
    out = b"".join(struct.pack("<I", w) for w in words)
    if len(out) != ENTRY_LEN:
        raise RuntimeError(f"entry length {len(out)} != {ENTRY_LEN}")
    return out


def _check_word(img: bytes | bytearray, va: int, want: int, what: str) -> None:
    got = _word_at_va(img, va)
    if got != want:
        raise RuntimeError(
            f"spaf_defaults: {what} at {hex(va)} changed: {got:08x} != {want:08x}"
        )


def _check_mask_literals(image: bytes | bytearray) -> None:
    for lit_va in (LITERAL_A_VA, LITERAL_B_VA):
        val = struct.unpack_from("<Q", image, lit_va - VA_BASE)[0]
        if val != MASK_BASE_VA:
            raise RuntimeError(
                f"spaf_defaults: mask base literal at {hex(lit_va)} is {val:#x}, expected {MASK_BASE_VA:#x}"
            )


def _bits_or(image: bytes | bytearray, va: int, count: int) -> int:
    acc = 0
    for i in range(count):
        acc |= _word_at_va(image, va + 4 * i)
    return acc


def derive_spaf_defaults(base_main: bytes, image: bytes | bytearray, stock: bytes) -> SpafDefaultsSpec:
    """从镜像字节推导跳板与挂钩；任何不变式不符即抛错。"""
    # 1) 跳板落位区在原厂、底座、当前镜像里都是零
    off = SHIM_VA - VA_BASE
    for name, img in (("stock", stock), ("base", base_main), ("image", image)):
        if any(img[off : off + SHIM_LEN]):
            raise RuntimeError(f"spaf_defaults shim region not zero in {name} at {hex(SHIM_VA)}")

    # 2) 三处挂钩位与各自的基址加载指令形态
    for site in HOOK_SITES:
        _check_word(image, site.hook_va, site.orig_word, f"hook site word ({site.tag})")
        _check_word(image, site.base_load_va, site.base_load_word, f"base load word ({site.tag})")

    # 3) 基址寄存器装的确实是掩码基址（两个字面量池）
    _check_mask_literals(image)

    # 4) 位表按位或必须等于默认全开掩码
    photo_or = _bits_or(image, PHOTO_BITS_VA, PHOTO_BITS_COUNT)
    if photo_or != DEFAULT_PHOTO_MASK:
        raise RuntimeError(
            f"spaf_defaults: photo bit table OR is {photo_or:#x}, expected {DEFAULT_PHOTO_MASK:#x}"
        )
    video_or = _bits_or(image, VIDEO_BITS_VA, VIDEO_BITS_COUNT)
    if video_or != DEFAULT_VIDEO_MASK:
        raise RuntimeError(
            f"spaf_defaults: video bit table OR is {video_or:#x}, expected {DEFAULT_VIDEO_MASK:#x}"
        )

    shim = b"".join(_entry(site) for site in HOOK_SITES)
    unit_len = tail.UNITS["spaf-defaults-shim"][1]
    if len(shim) != SHIM_LEN or SHIM_LEN != unit_len:
        raise RuntimeError(
            f"spaf_defaults: shim length {len(shim)} (SHIM_LEN {SHIM_LEN}) != tail unit "
            f"spaf-defaults-shim length {unit_len}"
        )
    hooks = tuple(
        (site.hook_va, site.orig_word, _b(site.hook_va, site.entry_va), site.tag)
        for site in HOOK_SITES
    )
    return SpafDefaultsSpec(shim=shim, shim_va=SHIM_VA, hooks=hooks)


def apply_spaf_defaults(image: bytearray, spec: SpafDefaultsSpec) -> None:
    """应用：三处挂钩改写为 b → 入口；跳板就位。"""
    for hook_va, orig_word, hook_word, _tag in spec.hooks:
        off = hook_va - VA_BASE
        cur = struct.unpack_from("<I", image, off)[0]
        if cur != orig_word:
            raise RuntimeError(
                f"spaf_defaults: hook site {hex(hook_va)} holds {cur:08x}, expected {orig_word:08x}"
            )
        struct.pack_into("<I", image, off, hook_word)
    off = spec.shim_va - VA_BASE
    if any(image[off : off + len(spec.shim)]):
        raise RuntimeError(f"spaf_defaults: shim region not zero at {hex(spec.shim_va)}")
    image[off : off + len(spec.shim)] = spec.shim