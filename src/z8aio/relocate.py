"""二进制单元换窗重编码引擎。

重编码三类内容：
1. 外部钩子/span/补丁里指向旧单元的 b/bl（重算立即数到新单元）；
2. 单元内部字面量与 movz/movk 构造的旧单元 VA 绝对引用（自引/交叉引用改写）；
3. 单元内部指向 stock 的 b/bl（源移动后位移重算；指向 stock 的字面量不动）。

单元内部的单元间 PC 相对分支按目标映射重算；纯单元内分支（同单元同位移）
不动。完备性由 scan_absolute_refs 保证：VA 域内候选全部有分类。
"""

from __future__ import annotations

import copy
import struct
from dataclasses import dataclass

import capstone

from .audit.intersect import Region
from .harvest.spaf import SpafLayer, UnitPlacement
from .writeset import Write

VA_BASE = 0x40160000
IMAGE_HI_DEFAULT = VA_BASE + 81_807_709 + 0x60000  # MAIN + card-wav 追加裕量
IMM16_MASK = 0x001FFFE0  # 指令 bits [20:5]（16 位 imm16）

_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
_MD.detail = False


@dataclass(frozen=True)
class AbsRef:
    kind: str  # branch | word32 | movzmovk
    offset: int  # 单元内偏移（movzmovk 记对首条指令）
    value: int  # 引用目标 VA
    note: str = ""


@dataclass(frozen=True)
class RelocationPlan:
    core: tuple[int, int]  # (file_offset, va)
    arena: tuple[int, int]
    window: tuple[int, int]  # (file_start, file_end)


def reencode_branch(instr_word: int, pc: int, new_target: int) -> int:
    """重算 b/bl 的 imm26。返回新指令字。"""
    op = (instr_word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        raise ValueError(f"not a b/bl instruction: {instr_word:08x}")
    delta = new_target - pc
    if delta % 4 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError(f"branch out of range: {hex(pc)} -> {hex(new_target)}")
    return (instr_word & 0xFC000000) | ((delta >> 2) & 0x3FFFFFF)


def _branch_target(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def _parse_mov(op_str: str) -> tuple[str, int, int]:
    """解析 movz/movk 的 (寄存器, imm16, 位移)。"""
    parts = [p.strip() for p in op_str.split(",")]
    reg = parts[0]
    imm = int(parts[1].lstrip("#"), 0)
    shift = 0
    for p in parts[2:]:
        if p.startswith("lsl"):
            shift = int(p.split("#")[1], 0)
    return reg, imm, shift


def _is_mov_imm(ins) -> str | None:
    """mov/movz/movk 带立即数时返回规范类型（'movz'|'movk'），否则 None。"""
    m = ins.mnemonic
    if m == "movk":
        return "movk" if "#" in ins.op_str else None
    if m in ("mov", "movz"):
        return "movz" if "#" in ins.op_str else None
    return None


def _iter_instructions(data: bytes, base_va: int):
    """逐 4 字节解码（内嵌数据会中断线性反汇编，故逐字尝试）。"""
    for off in range(0, len(data) - 3, 4):
        chunk = data[off : off + 4]
        for ins in _MD.disasm(chunk, base_va + off):
            if ins.address == base_va + off and ins.size == 4:
                yield off, ins
            break


def scan_absolute_refs(data: bytes, base_va: int, image_hi: int = IMAGE_HI_DEFAULT) -> list[AbsRef]:
    """枚举单元里的 VA 域绝对引用（指令立即数 + 4 对齐 32 位字）。"""
    refs: list[AbsRef] = []
    tracked: dict[str, tuple[int, int]] = {}  # reg -> (value, movz_offset)
    for off, ins in _iter_instructions(data, base_va):
        word = struct.unpack_from("<I", data, off)[0]
        if ins.mnemonic in ("b", "bl") and "," not in ins.op_str:
            tgt = _branch_target(word, base_va + off)
            if tgt is not None and VA_BASE <= tgt < image_hi:
                refs.append(AbsRef("branch", off, tgt))
        elif _is_mov_imm(ins):
            reg, imm, shift = _parse_mov(ins.op_str)
            if _is_mov_imm(ins) == "movz":
                tracked[reg] = (imm << shift, off)
            else:
                base_val, base_off = tracked.get(reg, (0, off))
                val = (base_val & ~(0xFFFF << shift)) | (imm << shift)
                tracked[reg] = (val, base_off)
                if VA_BASE <= val < image_hi:
                    refs.append(AbsRef("movzmovk", base_off, val, note=f"movk@{hex(off)}"))
            continue
        # 其他指令：失效目的寄存器跟踪
        tokens = [t.strip() for t in ins.op_str.split(",")]
        if tokens and tokens[0] and tokens[0][0] in "wx":
            reg = tokens[0]
            if reg in tracked:
                tracked.pop(reg, None)
    # 4 对齐 32 位字（字面量池；与指令字天然同域，一并分类保证完备）
    for off in range(0, len(data) - 3, 4):
        val = struct.unpack_from("<I", data, off)[0]
        if VA_BASE <= val < image_hi:
            refs.append(AbsRef("word32", off, val))
    return sorted(refs, key=lambda r: (r.offset, r.kind))


def plan_relocation(
    spaf: SpafLayer,
    windows: list[tuple[int, int]],
    stock: bytes | None = None,
    base: bytes | None = None,
) -> RelocationPlan:
    """从候选窗选目标：core 在窗起，arena 在其后的 0x1000 边界。"""
    core_len = len(spaf.units["core"].data)
    arena_len = len(spaf.units["arena"].data)
    need = core_len + 0x1000 + arena_len
    for start, end in windows:
        if end - start < need:
            continue
        core_off, core_va = start, VA_BASE + start
        arena_off = (start + core_len + 0xFFF) & ~0xFFF
        arena_va = VA_BASE + arena_off
        if stock is not None and (
            any(stock[core_off : core_off + core_len]) or any(stock[arena_off : arena_off + arena_len])
        ):
            continue
        if base is not None and (
            any(base[core_off : core_off + core_len]) or any(base[arena_off : arena_off + arena_len])
        ):
            continue
        return RelocationPlan(
            core=(core_off, core_va), arena=(arena_off, arena_va), window=(start, end)
        )
    raise RuntimeError(f"no viable relocation window for need={hex(need)}")


def _unit_range(spaf: SpafLayer) -> list[tuple[int, int]]:
    out = []
    for name in ("core", "arena"):
        u = spaf.units[name]
        out.append((u.va, u.va + len(u.data)))
    return out


def _map_addr(va: int, old_ranges: list[tuple[int, int]], plan: RelocationPlan) -> int | None:
    for (lo, hi), new_va in zip(old_ranges, (plan.core[1], plan.arena[1])):
        if lo <= va < hi:
            return new_va + (va - lo)
    return None


def _rewrite_unit(data: bytes, base_va: int, old_ranges: list[tuple[int, int]], plan: RelocationPlan) -> bytes:
    out = bytearray(data)
    new_va = _map_addr(base_va, old_ranges, plan)
    assert new_va is not None
    tracked: dict[str, tuple[int, int]] = {}
    for off, ins in _iter_instructions(data, base_va):
        word = struct.unpack_from("<I", data, off)[0]
        if ins.mnemonic in ("b", "bl") and "," not in ins.op_str:
            tgt = _branch_target(word, base_va + off)
            if tgt is None:
                continue
            mapped = _map_addr(tgt, old_ranges, plan)
            if mapped is not None:
                if mapped != tgt:
                    struct.pack_into("<I", out, off, reencode_branch(word, new_va + off, mapped))
            elif VA_BASE <= tgt < IMAGE_HI_DEFAULT:
                # 指向 stock：目标不变，源已移动，重算位移
                struct.pack_into("<I", out, off, reencode_branch(word, new_va + off, tgt))
            continue
        if _is_mov_imm(ins):
            reg, imm, shift = _parse_mov(ins.op_str)
            if _is_mov_imm(ins) == "movz":
                tracked[reg] = (imm << shift, off)
            else:
                base_val, base_off = tracked.get(reg, (0, off))
                val = (base_val & ~(0xFFFF << shift)) | (imm << shift)
                tracked[reg] = (val, base_off)
                mapped = _map_addr(val, old_ranges, plan)
                if mapped is not None and mapped != val:
                    # 按新值重写两条指令的 imm16
                    for off_i, shift_i in _pair_shifts(data, base_off, off):
                        w = struct.unpack_from("<I", out, off_i)[0]
                        new_imm = (mapped >> shift_i) & 0xFFFF
                        w = (w & ~IMM16_MASK) | (new_imm << 5)
                        struct.pack_into("<I", out, off_i, w)
            continue
        # 其他指令：失效目的寄存器跟踪
        tokens = [t.strip() for t in ins.op_str.split(",")]
        if tokens and tokens[0] and tokens[0][0] in "wx":
            tracked.pop(tokens[0], None)
    # 4 对齐 32 位字面量
    for off in range(0, len(data) - 3, 4):
        val = struct.unpack_from("<I", data, off)[0]
        mapped = _map_addr(val, old_ranges, plan)
        if mapped is not None and mapped != val:
            struct.pack_into("<I", out, off, mapped)
    return bytes(out)


def _pair_shifts(data: bytes, movz_off: int, movk_off: int) -> list[tuple[int, int]]:
    """取 movz/movk 对各自的（偏移，位移）。"""
    out = []
    for off in (movz_off, movk_off):
        ins = next(_MD.disasm(data[off : off + 4], VA_BASE + off))
        _, _, shift = _parse_mov(ins.op_str)
        out.append((off, shift))
    return out


def relocate(spaf: SpafLayer, plan: RelocationPlan) -> SpafLayer:
    """执行换窗：单元重编码 + 外部钩子/span/补丁重定向。"""
    layer = copy.deepcopy(spaf)
    old_ranges = _unit_range(spaf)

    # 1) 单元
    for name in ("core", "arena"):
        unit: UnitPlacement = spaf.units[name]
        data = _rewrite_unit(unit.data, unit.va, old_ranges, plan)
        new_off, new_va = (plan.core if name == "core" else plan.arena)
        layer.units[name] = UnitPlacement(unit.name, new_off, new_va, data)

    # 2) 外部写入（hooks/spans/patches）：b/bl 指向旧单元 → 重定向；
    #    数据字（4 对齐）指向旧单元 → 同样重映射（完备性）。
    for group in ("hooks", "spans", "patches"):
        writes: list[Write] = getattr(layer, group)
        for idx, w in enumerate(writes):
            blob = bytearray(w.new)
            changed = False
            for i in range(0, len(blob) - 3, 4):
                if (w.offset + i) % 4:
                    continue
                word = struct.unpack_from("<I", blob, i)[0]
                pc = VA_BASE + w.offset + i
                tgt = _branch_target(word, pc)
                if tgt is not None and VA_BASE <= tgt < IMAGE_HI_DEFAULT:
                    mapped = _map_addr(tgt, old_ranges, plan)
                    if mapped is not None and mapped != tgt:
                        struct.pack_into("<I", blob, i, reencode_branch(word, pc, mapped))
                        changed = True
                        continue
                val = word
                mapped = _map_addr(val, old_ranges, plan)
                if mapped is not None and mapped != val:
                    struct.pack_into("<I", blob, i, mapped)
                    changed = True
            if changed:
                writes[idx] = Write(w.offset, w.old, bytes(blob), w.owner, w.tag)
    return layer
