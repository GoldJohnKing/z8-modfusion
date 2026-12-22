"""N-RAW 画质快照单项更新的值重映射恢复（终审 R7 修正，实测派生）。

实测依据（refs/NikonFirmwarePatch/z8opengate/quality.py 的 DERIVED +
底座/合成镜像反汇编）：

- 底座在 0x40F3E78C 挂 b 0x40951510（z8ext_base.NRAW_SITE_VA；z8-extended 底座与 r32 底座相同）：NFP opengate-nraw 的 Q3
  ``derived_update`` 位点——捕获能力快照 0x05001261 的单项更新值归一化
  （映射 {0:0, 1:1, 2:1, 3:0}，拍摄端把 Fine 当 High、Basic 当 Normal），
  处理器为 `mov w8,w0; cmp #2→1 / cmp #3→0; str w8,[x19,#0x378];
  b 0x40F3E790`。批量路径 0x40F38EA8（bl 0x409514d8）在 spaf blob
  之外，AIO 原样保留。
- spaf 的 41,680 B AF blob（R7 直落获胜）重写了该区域：原厂落点
  0x40F3E78C 不复存在（处于 blob 内部），blob 内等价存储点唯一：
  0x40F3D814 `str w0,[x19,#0x378]`，续行 `b 0x40F4101C`（blob 函数
  收尾）。终版处置：等价点接管——0x40F3D814 改写为跳板入口，
  跳板为底座 0x40951510..+0x24 的 10 条指令原样拷贝（末条分支重编码
  到 blob 续行 0x40F4101C），置于尾部页 A 的 N-RAW 跳板单元（z8aio/tail，0x44F71840）。
- 对账表：原 va:0x40F3E78C 条目的 R7 处置更新为「spaf blob 直落 +
  等价点跳板恢复重映射」；新增 va:0x40F3D814 条目（R2：spaf 与
  z8aio/nraw 共用挂载点）。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from . import tail
from .relocate import reencode_branch

VA_BASE = 0x40160000

NRAW_HANDLER = 0x40951510  # 底座的值重映射处理器（z8ext_base.NRAW_HANDLER_VA，底座实测）
NRAW_HANDLER_LEN = 0x28  # 10 条指令；跳板是处理器的原样拷贝，长度须等于 tail.UNITS["nraw-shim"][1]
NRAW_HANDLER_TAIL_B = 0x40F3E790  # 处理器末条分支的原目标（stock 续行）
NRAW_HOOK_VA = 0x40F3D814  # blob 内等价存储点（接管位）
BLOB_CONT_VA = 0x40F4101C  # blob 函数收尾（跳板出口）
NRAW_SHIM_VA = tail.UNITS["nraw-shim"][0]  # 尾部页 A +0x840（z8aio/tail）

# 处理器形态锚点（底座 0x40951510..+0x28，逐指令）
_HANDLER_SHAPE = [
    ("mov", "w8, w0"),  # +0x00
    ("cmp", "w8, #2"),  # +0x04
    ("b.eq", None),  # +0x08 → +0x1C
    ("cmp", "w8, #3"),  # +0x0C
    ("b.ne", None),  # +0x10 → +0x20
    ("mov", "w8, #0"),  # +0x14
    ("b", None),  # +0x18 → +0x20
    ("mov", "w8, #1"),  # +0x1C
    ("str", "w8, [x19, #0x378]"),  # +0x20
    ("b", None),  # +0x24 → 0x40F3E790（重编码目标）
]

# blob 等价存储点形态（合成镜像实测）
_STORE_MNEMONIC, _STORE_OPERANDS = "str", "w0, [x19, #0x378]"


@dataclass
class NrawSpec:
    shim: bytes
    shim_va: int
    hook_word: int
    hook_va: int


def _word_at_va(img: bytes, va: int) -> int:
    return struct.unpack_from("<I", img, va - VA_BASE)[0]


def _bt(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def _one(img: bytes, va: int):
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    for ins in md.disasm(img[va - VA_BASE : va - VA_BASE + 4], va):
        return ins
    return None


def derive_nraw(base_main: bytes, image: bytes) -> NrawSpec:
    """从实测字节推导跳板参数；任何不变式不符即抛错。"""
    # 1) 底座处理器形态（10 条指令逐条）
    body = base_main[
        NRAW_HANDLER - VA_BASE : NRAW_HANDLER - VA_BASE + NRAW_HANDLER_LEN
    ]
    for i, (mn, ops) in enumerate(_HANDLER_SHAPE):
        ins = _one(base_main, NRAW_HANDLER + i * 4)
        if ins is None or ins.mnemonic != mn:
            raise RuntimeError(
                f"nraw handler shape mismatch at +{hex(i * 4)}: "
                f"expected {mn}, got {ins.mnemonic if ins else 'undecodable'}"
            )
        if ops is not None and ins.op_str != ops:
            raise RuntimeError(
                f"nraw handler operand mismatch at +{hex(i * 4)}: "
                f"expected {ops}, got {ins.op_str}"
            )
    # 2) 处理器末条分支原目标 = stock 续行 0x40F3E790
    tail_va = NRAW_HANDLER + NRAW_HANDLER_LEN - 4
    tail_tgt = _bt(_word_at_va(base_main, tail_va), tail_va)
    if tail_tgt != NRAW_HANDLER_TAIL_B:
        raise RuntimeError(
            f"nraw handler tail branch target {hex(tail_tgt or 0)} != {hex(NRAW_HANDLER_TAIL_B)}"
        )
    # 3) 合成镜像：blob 等价存储点 + 续行形态
    ins = _one(image, NRAW_HOOK_VA)
    if ins is None or ins.mnemonic != _STORE_MNEMONIC or ins.op_str != _STORE_OPERANDS:
        raise RuntimeError(
            "blob equivalent store site mismatch at 0x40F3D814: "
            f"{ins.mnemonic + ' ' + ins.op_str if ins else 'undecodable'}"
        )
    cont_tgt = _bt(_word_at_va(image, NRAW_HOOK_VA + 4), NRAW_HOOK_VA + 4)
    if cont_tgt != BLOB_CONT_VA:
        raise RuntimeError(
            f"blob continuation mismatch: {hex(cont_tgt or 0)} != {hex(BLOB_CONT_VA)}"
        )
    # 4) 跳板落位区为零
    region = image[NRAW_SHIM_VA - VA_BASE : NRAW_SHIM_VA - VA_BASE + NRAW_HANDLER_LEN]
    if any(region):
        raise RuntimeError(f"nraw shim region not zero at {hex(NRAW_SHIM_VA)}")

    # 5) 跳板 = 处理器 10 条指令，末条分支以「跳板自身地址」为 pc 重编码到 blob 续行
    shim = bytearray(body)
    shim_tail_va = NRAW_SHIM_VA + NRAW_HANDLER_LEN - 4
    new_tail = reencode_branch(_word_at_va(base_main, tail_va), shim_tail_va, BLOB_CONT_VA)
    struct.pack_into("<I", shim, NRAW_HANDLER_LEN - 4, new_tail)
    unit_len = tail.UNITS["nraw-shim"][1]
    if len(shim) != unit_len:
        raise RuntimeError(
            f"nraw shim length {len(shim)} != tail unit nraw-shim length {unit_len}"
        )
    # 6) 钩字：b → 跳板
    hook_word = reencode_branch(0x14000000, NRAW_HOOK_VA, NRAW_SHIM_VA)
    return NrawSpec(
        shim=bytes(shim), shim_va=NRAW_SHIM_VA, hook_word=hook_word, hook_va=NRAW_HOOK_VA
    )


def apply_nraw(image: bytearray, spec: NrawSpec) -> None:
    """应用：blob 等价存储点改写为跳板入口；跳板就位。"""
    struct.pack_into("<I", image, spec.hook_va - VA_BASE, spec.hook_word)
    off = spec.shim_va - VA_BASE
    image[off : off + len(spec.shim)] = spec.shim
