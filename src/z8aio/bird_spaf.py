"""bird-af-menu 与 spaf 叠加层的挂钩重定位与门控校验（实测派生）。

z8-extended 的 bird-af-menu 新增的 14 处与 spaf 重叠的位点按上游 compat/spaf/relocate_spaf.py 处置：
- 2 处位于 spaf 41,680 B AF blob 内部（0x40F39FE8 的 z8_bird_vr、0x40F3EDAC 的 z8_bird_limiter_there）：
  blob 直落（R7）后，原厂调用已迁到 blob 内的 0x40F39E80 与 0x40F3DC84。本模块从底座解码
  两条 bl 目标，核对 blob 迁入点原目标与原厂一致，再重编码 bl 写回迁入点（R2，owner z8aio/bird_spaf）。
- 2 处主体识别门控位点（0x40E3E698、0x40F18DE8）：对账表 R4 跳过 spaf 写入，保留底座的
  bird_areas 钩子；同时校验底座跳板已用 --bird-spaf-gates（-DZ8_SPAF）把门控基值编为 0x305a
  （即含单点 AF 位 1）。
- 其余 10 处 AF 区域掩码位点：spaf 自身掩码已同时包含单点 AF 与动态区域 S/M/L，按 R7 直接覆盖。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from .relocate import reencode_branch

VA_BASE = 0x40160000

# (原厂/底座调用点 VA, spaf blob 内等价调用点 VA, 标签)
BIRD_MOVED_CALLS: tuple[tuple[int, int, str], ...] = (
    (0x40F39FE8, 0x40F39E80, "bird-vr"),
    (0x40F3EDAC, 0x40F3DC84, "bird-limiter"),
)

# spaf 门控位点：对账表按 R4 保底座钩子，底座跳板必须包含 add wN, wN, #0x5a（0x305a 低位）
BIRD_GATE_SITES: tuple[int, ...] = (
    0x40E3E698,
    0x40F18DE8,
)

# 10 处由 spaf 掩码直接覆盖的 AF 区域列表位点（R7）
BIRD_SPAF_OVERRIDE_SITES: tuple[int, ...] = (
    0x4042C044,
    0x40DB64B4,
    0x40DFC6B8,
    0x40E2CC14,
    0x40F2CC68,
    0x40F2D450,
    0x40F2D7CC,
    0x40F2ED7C,
    0x40FDBC7C,
    0x4102FEE4,
)

# add wN, wN, #0x5a 的固定掩码与编码（32-bit ADD immediate, sh=0, imm12=0x5a, Rn==Rd）
_ADD_W_IMM_MASK = 0xFFFFFC00
_ADD_W_IMM_0X5A = 0x11016800  # 0x11000000 | (0x5a << 10)


@dataclass(frozen=True)
class BirdMovedHook:
    orig_va: int
    moved_va: int
    target_va: int
    hook_word: int
    tag: str


@dataclass(frozen=True)
class BirdSpafSpec:
    hooks: tuple[BirdMovedHook, ...]


def _word_at(img: bytes, va: int) -> int:
    return struct.unpack_from("<I", img, va - VA_BASE)[0]


def _branch_target(word: int, pc: int, *, expect_link: bool) -> int:
    op = (word >> 26) & 0x3F
    want = 0x25 if expect_link else 0x05
    if op != want:
        kind = "bl" if expect_link else "b"
        raise RuntimeError(f"{pc:#x}: expected {kind}, found word {word:#010x}")
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def _assert_gate_has_spaf_bit(base: bytes, composed: bytes, gate_va: int) -> None:
    base_w = _word_at(base, gate_va)
    comp_w = _word_at(composed, gate_va)
    if comp_w != base_w:
        raise RuntimeError(
            f"{gate_va:#x}: gate hook drifted after spaf (base={base_w:#010x}, composed={comp_w:#010x})"
        )
    target_va = _branch_target(base_w, gate_va, expect_link=False)
    add_va = target_va + 0x10
    add_w = _word_at(base, add_va)
    rd = add_w & 0x1F
    rn = (add_w >> 5) & 0x1F
    if (add_w & _ADD_W_IMM_MASK) != _ADD_W_IMM_0X5A or rd != rn:
        raise RuntimeError(
            f"{gate_va:#x} -> {add_va:#x}: expected add wN, wN, #0x5a (GATE_AREAS=0x305a from --bird-spaf-gates), "
            f"found word {add_w:#010x}"
        )


def derive_bird_spaf(stock: bytes, base: bytes, composed: bytes) -> BirdSpafSpec:
    """从原厂、底座与 spaf 落位后的镜像推导 bird-af 重定位钩子并核对门控位点。"""
    hooks: list[BirdMovedHook] = []
    for orig_va, moved_va, tag in BIRD_MOVED_CALLS:
        stock_tgt = _branch_target(_word_at(stock, orig_va), orig_va, expect_link=True)
        bird_tgt = _branch_target(_word_at(base, orig_va), orig_va, expect_link=True)
        if bird_tgt == stock_tgt:
            raise RuntimeError(
                f"{orig_va:#x} ({tag}): base does not hook this call (still targets {stock_tgt:#x})"
            )
        moved_tgt = _branch_target(_word_at(composed, moved_va), moved_va, expect_link=True)
        if moved_tgt != stock_tgt:
            raise RuntimeError(
                f"{moved_va:#x} ({tag}): spaf blob call targets {moved_tgt:#x}, expected stock target {stock_tgt:#x}"
            )
        hook_word = reencode_branch(0x94000000, moved_va, bird_tgt)
        hooks.append(
            BirdMovedHook(
                orig_va=orig_va,
                moved_va=moved_va,
                target_va=bird_tgt,
                hook_word=hook_word,
                tag=tag,
            )
        )
    for gate_va in BIRD_GATE_SITES:
        _assert_gate_has_spaf_bit(base, composed, gate_va)
    return BirdSpafSpec(hooks=tuple(hooks))


def apply_bird_spaf(image: bytearray, spec: BirdSpafSpec) -> None:
    """把重定位后的 bird-af 调用钩子写入 spaf AF blob 内的等价位点。"""
    for h in spec.hooks:
        struct.pack_into("<I", image, h.moved_va - VA_BASE, h.hook_word)
