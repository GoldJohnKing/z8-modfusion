"""自有单元只读审计（设计 4.7，决策 D26）。

换窗之后，spaf 的 core 和 arena 在合成镜像的尾部四页里原地执行。本审计用 capstone 逐字反汇编每个单元，
核对四条规则。任何一条不成立都抛 RuntimeError，消息列出每一条违规指令、它的 VA、单元内偏移和字节：

1. 没有以单元自身地址为存储地址的指令。地址可以来自 adrp、adr，来自单元内字面量池的一次 ldr 装入，
   或者由 movz/movk 拼出。之后 STORE_WINDOW 条指令内，一条存储指令（str、stur、stp、strb 等以 st
   开头的指令）用这个寄存器做基址或变址，存储地址（寄存器的值加位移，没有变址寄存器时才算得出）落在
   单元区间内。adrp 之后紧跟的 add、sub 带立即数时继续跟踪。寄存器被改写就不再跟踪；b、br、ret 等
   转移指令清掉全部跟踪；bl、blr 只清 x0 到 x17。
2. 存储指令自带一个落在单元内的绝对地址。AArch64 没有这样的编码，按操作数判定。
3. 单元内没有指向单元内部的 64 位字面量（4 字节对齐的 8 字节小端值）。
4. 目标落在单元内的 adrp、adr 只允许出现在被剔除的直通桩组里（dropped_stub_offsets），或者出现在
   逐字节钉定的位置（pinned，裁定 R50）。直通桩在合成第 1 步随 32 个钩子一起剔除，之后不可达，桩里的
   自指指令不进入规则 1 的跟踪。钉定的指令在可达代码里，它的寄存器照常进入规则 1 的跟踪。

dropped_stub_offsets(stub_signatures) 从 menus.PASSTHROUGH_STUB_SIGNATURES 推出直通桩组覆盖的全部指令
偏移。assert_units_readonly 的第二个参数可以是一个偏移集合，对每个单元生效；也可以是单元名到偏移
集合的映射，只对点名的单元生效。第三个参数 pinned 是 PinnedSelfReference 的序列（单元名、偏移、四个
字节），默认为空。合成镜像在钉定位置上的字节与钉定不同，或者没有那个单元，审计失败。
全部通过时返回计数，以及每条被允许的自指指令（单元名、偏移、指令、目标、放行依据）。
"""

from __future__ import annotations

import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import capstone
from capstone import arm64

if TYPE_CHECKING:
    from ..harvest.spaf import UnitPlacement

# 一个寄存器拿到单元地址之后，多少条指令以内的存储指令算以它为地址。
STORE_WINDOW = 8


@dataclass(frozen=True)
class PinnedSelfReference:
    """一条逐字节钉定的自指指令：单元名、单元内偏移、四个字节。"""

    unit: str
    offset: int
    word: bytes


# 逐字节钉定的自指指令（裁定 R50，2026-12-21 评审）：可达代码里唯一一条指向单元内部的 adrp、adr。
# core+0x4EC 是 adr x9, #0x44f715d4（49 07 00 10）。入口 core+0x40（保留钩子 0x4032E130 的目标）在
# core+0x60 用 bl 调 core+0x4CC；这个函数对 id 0xC40 把单元内一张表（core+0x5D4，内容是原厂函数地址
# 和长度）的地址经 [x2] 交给调用方，不向单元内写。同一偏移换成任何别的字节，审计都失败。
PINNED_SELF_REFERENCES: tuple[PinnedSelfReference, ...] = (
    PinnedSelfReference("core", 0x4EC, bytes.fromhex("49 07 00 10")),
)


def dropped_stub_offsets(stub_signatures: Mapping[int, Sequence[int]]) -> frozenset[int]:
    """被剔除的直通桩组覆盖的全部指令偏移（裁定 R50）。

    stub_signatures 是 menus.PASSTHROUGH_STUB_SIGNATURES：core_lite.bin 里 8 组直通桩的相对偏移到
    首指令字签名。每组从它的相对偏移起，占签名里那么多条指令。drop_passthrough_hooks 剔除指向这些桩的
    全部钩子，derive_menu_dispositions 每次构建按签名核对它们。
    """
    return frozenset(
        offset + 4 * index
        for offset, signature in stub_signatures.items()
        for index in range(len(signature))
    )

# 执行离开当前直线代码的指令：寄存器里的地址不再沿着直线往后传。
_LEAVES = frozenset(
    {"b", "br", "ret", "retaa", "retab", "eret", "brk", "hlt", "dcps1", "dcps2", "dcps3"}
)

_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
_MD.detail = True
_REG = arm64.ARM64_OP_REG
_IMM = arm64.ARM64_OP_IMM
_MEM = arm64.ARM64_OP_MEM


@dataclass(frozen=True)
class _Tracked:
    """一个寄存器当前持有的单元内地址，以及它来自哪条指令。"""

    index: int
    value: int
    source: str
    source_va: int


@dataclass(frozen=True)
class _Violation:
    unit: str
    offset: int
    text: str


def _xname(register: int) -> str | None:
    """寄存器 id 到 64 位寄存器名：w8 与 x8 同为 x8，fp、lr 记作 x29、x30。

    零寄存器、sp、向量寄存器和标志位不是通用地址寄存器，返回 None。
    """
    if not register:
        return None
    name = _MD.reg_name(register)
    if name in ("fp", "lr"):
        return "x29" if name == "fp" else "x30"
    if name[0] in "wx" and name[1:].isdigit():
        return "x" + name[1:]
    return None


def _text(ins) -> str:
    return " ".join(part for part in (ins.mnemonic, ins.op_str) if part)


def _cite(name: str, offset: int, ins) -> str:
    return f"{_text(ins)} at {ins.address:#x} ({name}+{offset:#x}, bytes {ins.bytes.hex(' ')})"


def _shift(op_str: str) -> int:
    """movz/movk 的移位量（op_str 里的 lsl #n），没有写就是 0。"""
    for part in op_str.split(","):
        part = part.strip()
        if part.startswith("lsl"):
            return int(part.split("#")[1], 0)
    return 0


def _instructions(data: bytes, va: int):
    """逐 4 字节解码：每个字按它自己的地址反汇编，解出一条 4 字节指令才算。"""
    for offset in range(0, len(data) - 3, 4):
        for ins in _MD.disasm(data[offset : offset + 4], va + offset):
            if ins.size == 4:
                yield offset, ins
            break


def _scan(name: str, unit: UnitPlacement, allowed: frozenset[int], pinned: frozenset[int]):
    """allowed 是被剔除的直通桩组的指令偏移，pinned 是钉定的偏移（字节已核对）。"""
    lo = unit.va
    data = bytes(unit.data)
    hi = lo + len(data)
    refs: list[dict] = []
    violations: list[_Violation] = []
    counts = {"instructions": 0, "stores": 0, "outside": 0}

    def fail(offset: int, ins, reason: str) -> None:
        violations.append(_Violation(name, offset, f"{_cite(name, offset, ins)} {reason}"))

    # 规则 3：指向单元内部的 64 位字面量。
    for offset in range(0, len(data) - 7, 4):
        value = struct.unpack_from("<Q", data, offset)[0]
        if lo <= value < hi:
            raw = data[offset : offset + 8].hex(" ")
            violations.append(
                _Violation(
                    name,
                    offset,
                    f"64-bit literal {value:#x} at {lo + offset:#x} ({name}+{offset:#x}, "
                    f"bytes {raw}) is a 64-bit literal inside the unit that points into the unit",
                )
            )

    tracked: dict[str, _Tracked] = {}
    consts: dict[str, tuple[int, int, str, int]] = {}  # 寄存器 -> (已拼的值, 指令序号, 来源, 来源 VA)
    for index, (offset, ins) in enumerate(_instructions(data, lo), start=1):
        counts["instructions"] += 1
        mnemonic, ops = ins.mnemonic, ins.operands
        written = {x for register in ins.regs_access()[1] if (x := _xname(register))}

        def forget(register: str) -> None:
            tracked.pop(register, None)
            consts.pop(register, None)

        immediate = (
            len(ops) == 2 and ops[0].type == _REG and ops[1].type == _IMM and _xname(ops[0].reg)
        )
        if mnemonic in ("adrp", "adr") and immediate:
            target = ops[1].imm
            forget(immediate)
            if lo <= target < hi:
                # 规则 4：目标在单元内。放行的两种位置是被剔除的直通桩组和逐字节钉定的位置。
                allowed_by = None
                if offset in allowed:
                    allowed_by = "dropped stub"
                elif offset in pinned:
                    allowed_by = "pin reviewed 2026-12-21"
                else:
                    fail(offset, ins, "targets the unit outside the dropped stubs")
                if allowed_by is not None:
                    refs.append(
                        {
                            "unit": name,
                            "offset": hex(offset),
                            "va": hex(ins.address),
                            "kind": mnemonic,
                            "instruction": _text(ins),
                            "target": hex(target),
                            "allowed_by": allowed_by,
                        }
                    )
                    if offset in allowed:
                        continue  # 桩不可达，不进入规则 1 的跟踪。钉定的指令在可达代码里，照常跟踪。
            elif not (mnemonic == "adrp" and target < hi and target + 0x1000 > lo):
                counts["outside"] += 1
                continue
            # 规则 1 的跟踪：adrp 的页与单元相交，或者 adr 的目标在单元内。
            tracked[immediate] = _Tracked(index, target, _text(ins), ins.address)
            continue

        if mnemonic.startswith("st"):
            counts["stores"] += 1
            for op in ops:
                if op.type == _IMM and lo <= op.imm < hi:
                    fail(offset, ins, f"stores to the absolute address {op.imm:#x} inside the unit")
                elif op.type == _MEM:
                    base, index_register = _xname(op.mem.base), _xname(op.mem.index)
                    if base is None and index_register is None:
                        if lo <= op.mem.disp < hi:
                            fail(
                                offset,
                                ins,
                                f"stores to the absolute address {op.mem.disp:#x} inside the unit",
                            )
                        continue
                    for register in (base, index_register):
                        hit = tracked.get(register) if register else None
                        if hit is None or index - hit.index > STORE_WINDOW:
                            continue
                        address = hit.value + op.mem.disp if register is base and index_register is None else hit.value
                        if lo <= address < hi:
                            fail(
                                offset,
                                ins,
                                f"stores through {register}, which holds the unit address "
                                f"{hit.value:#x} from {hit.source} at {hit.source_va:#x}",
                            )
            for register in written:
                forget(register)
            continue

        if mnemonic in ("ldr", "ldrsw") and immediate:
            # 文字装入（PC 相对的 8 字节或 4 字节字面量）：池在单元内时装入的值可能是单元地址。
            register, address = immediate, ops[1].imm
            forget(register)
            width = 4 if mnemonic == "ldrsw" else 8
            if lo <= address and address + width <= hi:
                value = int.from_bytes(data[address - lo : address - lo + width], "little")
                if lo <= value < hi:
                    tracked[register] = _Tracked(index, value, _text(ins), ins.address)
            continue

        if mnemonic in ("mov", "movz", "movk") and immediate:
            register, shift = immediate, _shift(ins.op_str)
            if mnemonic == "movk":
                before, _first, source, source_va = consts.get(
                    register, (0, index, _text(ins), ins.address)
                )
                value = (before & ~(0xFFFF << shift)) | ((ops[1].imm & 0xFFFF) << shift)
                consts[register] = (value, index, source, source_va)
            else:
                value = ops[1].imm << shift
                consts[register] = (value, index, _text(ins), ins.address)
            tracked.pop(register, None)
            if lo <= value < hi:
                tracked[register] = _Tracked(index, value, _text(ins), ins.address)
            continue

        if (
            mnemonic in ("add", "sub")
            and len(ops) == 3
            and ops[0].type == _REG
            and ops[1].type == _REG
            and ops[2].type == _IMM
            and _xname(ops[0].reg)
        ):
            destination, source_register = _xname(ops[0].reg), _xname(ops[1].reg)
            hit = tracked.get(source_register) if source_register else None
            forget(destination)
            if hit is not None and index - hit.index <= STORE_WINDOW:
                value = hit.value + ops[2].imm if mnemonic == "add" else hit.value - ops[2].imm
                if lo <= value < hi:
                    tracked[destination] = _Tracked(hit.index, value, _text(ins), ins.address)
            continue

        for register in written:
            forget(register)
        if mnemonic in _LEAVES:
            tracked.clear()
            consts.clear()
        elif mnemonic in ("bl", "blr"):
            for caller in range(18):
                forget(f"x{caller}")

    return refs, violations, counts


def assert_units_readonly(units, dropped_stub_offsets, pinned: Sequence[PinnedSelfReference] = ()) -> dict:
    """每个单元满足模块说明的四条规则，否则抛 RuntimeError，消息列出每一条违规。

    units 是单元名到 UnitPlacement 的映射（换窗之后的 core 与 arena）。dropped_stub_offsets 和 pinned
    见模块说明。每个钉定先核对字节：单元不存在、单元在钉定偏移上不是钉定的四个字节，都抛 RuntimeError，
    消息带单元、偏移和两边的字节。通过时返回：units、instructions_scanned、stores_scanned、
    self_referential_count、self_referential（被允许的自指指令）、adrp_adr_outside（目标在单元之外的
    adrp、adr 条数）。
    """
    pins: dict[str, dict[int, PinnedSelfReference]] = {}
    for pin in pinned:
        if pin.unit not in units:
            raise RuntimeError(
                f"pinned self reference {pin.unit}+{pin.offset:#x}: there is no unit {pin.unit}"
            )
        found = bytes(units[pin.unit].data[pin.offset : pin.offset + 4])
        if found != pin.word:
            shown = found.hex(" ") if found else "nothing"
            raise RuntimeError(
                f"pinned self reference {pin.unit}+{pin.offset:#x} expects bytes "
                f"{pin.word.hex(' ')}, found {shown}: the instruction changed, review it again "
                "or remove the pin"
            )
        pins.setdefault(pin.unit, {})[pin.offset] = pin
    per_unit = dropped_stub_offsets if isinstance(dropped_stub_offsets, Mapping) else None
    allowed_for_all = frozenset(dropped_stub_offsets) if per_unit is None else None
    refs: list[dict] = []
    violations: list[_Violation] = []
    counts = {"instructions": 0, "stores": 0, "outside": 0}
    for name, unit in units.items():
        allowed = frozenset(per_unit.get(name, ())) if per_unit is not None else allowed_for_all
        unit_refs, unit_violations, unit_counts = _scan(name, unit, allowed, frozenset(pins.get(name, ())))
        refs.extend(unit_refs)
        violations.extend(unit_violations)
        for key in counts:
            counts[key] += unit_counts[key]
    if violations:
        first = violations[0]
        unit = units[first.unit]
        raise RuntimeError(
            f"unit {first.unit} [{unit.va:#x}, {unit.va + len(unit.data):#x}) is not read-only: "
            f"{len(violations)} violation(s): " + "; ".join(item.text for item in violations)
        )
    return {
        "units": len(units),
        "instructions_scanned": counts["instructions"],
        "stores_scanned": counts["stores"],
        "self_referential_count": len(refs),
        "self_referential": refs,
        "adrp_adr_outside": counts["outside"],
    }
