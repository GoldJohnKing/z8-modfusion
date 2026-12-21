"""自有单元只读审计（设计 4.7，决策 D26）。

换窗之后，spaf 的 core 和 arena 在合成镜像的尾部四页里原地执行。本审计用 capstone 逐字反汇编每个单元，
核对四条规则。任何一条不成立都抛 RuntimeError，消息列出每一条违规指令、它的 VA、单元内偏移和字节：

1. 没有以单元自身地址为存储地址的指令。审计在单元内按控制流跟踪每个通用寄存器。寄存器的值可以是
   一个已知的常数：来自 adrp、adr 的目标，来自单元内字面量池的一次 ldr 装入，由 movz/movk 拼出，或者
   由这些值经寄存器传送（mov）、add、sub 得到。值也可以是"单元地址加一个未知的数"。
   寄存器被改写才停止跟踪。跟踪没有条数上限，跨过单元内的无条件 b（向前和向后都跟），在合流处取
   各条路径的并。
   写内存的指令都算存储：助记符以 STORE_PREFIXES 里的前缀开头。存储的地址是基址寄存器的值加位移，
   有变址寄存器且它的值已知时再加上变址。地址区间 [地址, 地址 + 存储字节数) 与任何一个单元的区间
   相交就是违规，不限于当前单元。地址是"单元地址加一个未知的数"时，只要那个单元地址离单元不到
   NEAR 字节，就按可能写进单元报出。所以 adr 指向单元起点下方、位移把地址带回单元的写法也查得出来。
   没有跟的东西：经寄存器从内存装入的值（ldr x8, [x9]），两条路径上两个不同的常数合流后的值。
   br 的目标寄存器值未知时，保守地认为它跳到单元里的任何一条指令。
2. 存储指令自带一个落在单元内的绝对地址。AArch64 没有这样的编码，按操作数判定。
3. 单元内没有指向单元内部的 64 位字面量（4 字节对齐的 8 字节小端值）。
4. 目标落在单元内的 adrp、adr 只允许出现在被剔除的直通桩组里（allowed_offsets），或者出现在逐字节
   钉定的位置（pinned，裁定 R50）。直通桩在合成第 1 步随 32 个钩子一起剔除，之后不可达，桩里的
   自指指令不进入规则 1 的跟踪。钉定的指令在可达代码里，它的寄存器照常进入规则 1 的跟踪。

dropped_stub_offsets(stub_signatures) 从 menus.PASSTHROUGH_STUB_SIGNATURES 推出直通桩组覆盖的全部指令
偏移。assert_units_readonly 的第二个参数可以是一个偏移集合，对每个单元生效；也可以是单元名到偏移
集合的映射，只对点名的单元生效。第三个参数 pinned 是 PinnedSelfReference 的序列（单元名、偏移、四个
字节），默认为空。合成镜像在钉定位置上的字节与钉定不同，或者没有那个单元，审计失败。
全部通过时返回计数，以及每条被允许的自指指令（单元名、偏移、指令、目标、放行依据）。

分支不进桩（裁定 R54）：直通桩在合成第 1 步随钩子剔除，之后不可达。合成镜像里不得还有分支
从桩组之外进入任何一个桩组。dropped_stub_ranges(stub_signatures, va) 给出桩组放在地址 va 时的
地址区间；assert_no_branch_into_stubs(image, stub_ranges) 用 numpy 解码整个镜像，发现这样的分支
就抛 RuntimeError。
"""

from __future__ import annotations

import struct
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import capstone
import numpy as np
from capstone import arm64

if TYPE_CHECKING:
    from ..harvest.spaf import UnitPlacement

# 一个已知的单元地址离单元不到这么多字节时，"它加一个未知的数"按可能写进单元报出。
NEAR = 0x1000

VA_BASE = 0x40160000  # 镜像首字节的地址：文件偏移加它就是 VA

# 分支的五种形式：(名称, 识别掩码, 掩码后的值, 立即数最低位在字里的位置, 立即数位数)。
#   b、bl        op 位 [31:26] 是 000101 或 100101，imm26
#   b.cond       位 [31:24] 是 01011000 且位 [4] 是 0，imm19
#   cbz、cbnz    位 [30:25] 是 011010，imm19
#   tbz、tbnz    位 [30:25] 是 011011，imm14
_BRANCH_FORMS = (
    ("b/bl", 0x7C000000, 0x14000000, 0, 26),
    ("b.cond", 0xFF000010, 0x54000000, 5, 19),
    ("cbz/cbnz", 0x7E000000, 0x34000000, 5, 19),
    ("tbz/tbnz", 0x7E000000, 0x36000000, 5, 14),
)

# 写内存的指令的助记符前缀：全部 st*（str、stur、stp、strb、stxr、st1 等），CAS 交换，SWP 交换，
# LSE 的原子读改写（ldadd、ldclr、ldeor、ldset、ldsmax、ldsmin、ldumax、ldumin 及带 a、l 后缀的变体）
# 和它们不带返回值的别名（stadd、stclr、steor、stset、stsmax、stsmin、stumax、stumin）。
STORE_PREFIXES = (
    "st",
    "cas",
    "swp",
    "ldadd",
    "ldclr",
    "ldeor",
    "ldset",
    "ldsmax",
    "ldsmin",
    "ldumax",
    "ldumin",
)

# 调用：之后 x0 到 x17 不再是原来的值。_EXITS：执行不再沿着直线往下走。
_CALLS = frozenset({"bl", "blr", "svc", "hvc", "smc"})
_EXITS = frozenset({"ret", "retaa", "retab", "eret", "brk", "hlt", "dcps1", "dcps2", "dcps3"})
_WIDTH = {"w": 4, "x": 8, "q": 16, "d": 8, "s": 4, "h": 2, "b": 1}

_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
_MD.detail = True
_REG = arm64.ARM64_OP_REG
_IMM = arm64.ARM64_OP_IMM
_MEM = arm64.ARM64_OP_MEM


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


@dataclass(frozen=True)
class _Fact:
    """一个寄存器当前的值。

    value 是已知的常数。value 为 None 而 unit 为真时，它是单元地址加一个未知的数。value 为 None 而
    unit 为假时，它是一个值未知的普通常数（两条路径上两个不同的常数合流）。source 是这个值来自哪条
    指令，source_va 是那条指令的 VA。
    """

    value: int | None
    unit: bool
    source: str
    source_va: int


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


def dropped_stub_ranges(stub_signatures: Mapping[int, Sequence[int]], va: int) -> list[range]:
    """被剔除的直通桩组放在地址 va 时覆盖的地址区间，每个区间是一个 range [起点, 终点)。

    stub_signatures 的含义同 dropped_stub_offsets。相邻的组（前一组的终点是后一组的起点）并成
    一个区间。compose 用它给出 assert_no_branch_into_stubs 的第二个参数。
    """
    ranges: list[range] = []
    for offset in sorted(dropped_stub_offsets(stub_signatures)):
        start, end = va + offset, va + offset + 4
        if ranges and ranges[-1].stop == start:
            ranges[-1] = range(ranges[-1].start, end)
        else:
            ranges.append(range(start, end))
    return ranges


def assert_no_branch_into_stubs(image: bytes | bytearray, stub_ranges: list[range]) -> None:
    """合成镜像里没有分支从桩组之外进入被剔除的直通桩组（裁定 R54）。否则抛 RuntimeError。

    直通桩随钩子剔除之后不可达。镜像里若还有分支以它们为目标，那段代码执行的是没有对应钩子的
    残留逻辑。本函数把整个镜像按 4 字节对齐的小端字解码，每个字的地址是 VA_BASE 加它的文件偏移，
    认 _BRANCH_FORMS 里的五种形式：b 与 bl、b.cond、cbz 与 cbnz、tbz 与 tbnz。立即数按符号扩展，
    目标是指令的地址加立即数的 4 倍。目标落在 stub_ranges 的任何一个区间里就是一条违规。
    源字自己就在某个桩区间里的不报：桩组内部的代码同样不可达。

    stub_ranges 是地址区间（VA），由 dropped_stub_ranges 给出。镜像末尾不足 4 字节的部分不解码。
    通过时返回 None；失败时消息列出每条违规的形式（b 与 bl 分开写）、源地址、指令字、目标地址
    和桩区间。
    """
    count = len(image) // 4
    words = np.frombuffer(image, dtype="<u4", count=count)
    violations: list[str] = []
    for name, mask, value, shift, bits in _BRANCH_FORMS:
        selected = (words & np.uint32(mask)) == np.uint32(value)
        index = np.flatnonzero(selected)
        source_words = words[index]
        source = VA_BASE + 4 * index
        inside_source = np.zeros(len(index), dtype=bool)
        for stub in stub_ranges:
            inside_source |= (source >= stub.start) & (source < stub.stop)
        immediate = (source_words.astype(np.int64) >> shift) & ((1 << bits) - 1)
        immediate = np.where(immediate & (1 << (bits - 1)), immediate - (1 << bits), immediate)
        target = source + immediate * 4
        # b 与 bl 共用一个识别掩码，报出时按位 31 分开写
        labels = (
            np.where(source_words >= np.uint32(0x80000000), "bl", "b")
            if name == "b/bl"
            else np.full(len(index), name)
        )
        outside = ~inside_source
        for stub in stub_ranges:
            hit = outside & (target >= stub.start) & (target < stub.stop)
            for label, address, word, destination in zip(
                labels[hit], source[hit], source_words[hit], target[hit]
            ):
                violations.append(
                    f"{label} at {int(address):#x} (word {int(word):08x}) targets "
                    f"{int(destination):#x} inside the dropped stub range "
                    f"[{stub.start:#x}, {stub.stop:#x})"
                )
    if violations:
        raise RuntimeError(
            f"{len(violations)} branch(es) in the image enter a dropped stub range: "
            + "; ".join(violations)
        )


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
    """操作数里的移位量或扩展量（lsl #n、sxtx #n 这类），没有写就是 0。"""
    for part in op_str.split(","):
        part = part.strip()
        if part[:2] in ("ls", "ms", "ux", "sx") and "#" in part:
            return int(part.split("#")[1], 0)
    return 0


def _instructions(data: bytes, va: int):
    """逐 4 字节解码：每个字按它自己的地址反汇编，解出一条 4 字节指令才算。"""
    for offset in range(0, len(data) - 3, 4):
        for ins in _MD.disasm(data[offset : offset + 4], va + offset):
            if ins.size == 4:
                yield offset, ins
            break


def _is_store(mnemonic: str) -> bool:
    return mnemonic.startswith(STORE_PREFIXES)


def _store_size(ins) -> int:
    """一条存储指令写多少字节。按向量安排、助记符后缀和数据寄存器的宽度判断，判不出时取 8。"""
    text = ins.op_str
    if "{" in text:  # 向量结构存储：寄存器个数乘每个寄存器的字节数
        if ".b]" in text:
            per = 1
        elif ".h]" in text:
            per = 2
        elif ".s]" in text:
            per = 4
        elif ".d]" in text:
            per = 8
        else:
            per = 16 if any(tag in text for tag in (".16b", ".2d", ".4s", ".8h")) else 8
        inner = text[text.index("{") + 1 : text.index("}")]
        count = 0
        for item in inner.split(","):
            bounds = item.strip().split("-")
            if len(bounds) == 2:
                count += int(bounds[1].split(".")[0][1:]) - int(bounds[0].split(".")[0][1:]) + 1
            else:
                count += 1
        return count * per
    if ins.mnemonic.startswith(("stg", "st2g", "stzg", "stz2g")):  # 内存标记：一个 16 字节粒度
        return 16
    if ins.mnemonic.endswith("b"):
        return 1
    if ins.mnemonic.endswith("h"):
        return 2
    width = 8
    memory = next((i for i, op in enumerate(ins.operands) if op.type == _MEM), len(ins.operands))
    for op in reversed(ins.operands[:memory]):
        if op.type == _REG:
            width = _WIDTH.get(ins.reg_name(op.reg)[0], 8)
            break
    if ins.mnemonic in ("stp", "stnp", "stxp"):
        width *= 2
    return width


def _written(ins) -> set[str]:
    """指令改写的通用寄存器。capstone 报不出来时返回 None，调用方按全部改写处理。"""
    try:
        return {_xname(register) for register in ins.regs_access()[1]} - {None}
    except capstone.CsError:
        return None


def _merge(a: _Fact | None, b: _Fact | None) -> _Fact | None:
    """两条路径合流时一个寄存器的值：相同就保留，否则只要有一条路径上是单元地址就按它算。"""
    if a is None:
        return b
    if b is None:
        return a
    if a.value is not None and a.value == b.value:
        return a
    if a.unit or b.unit:
        keep = a if a.unit else b
        return _Fact(None, True, keep.source, keep.source_va)
    return _Fact(None, False, a.source, a.source_va)


def _merge_states(a: Mapping[str, _Fact], b: Mapping[str, _Fact]) -> dict[str, _Fact]:
    return {reg: _merge(a.get(reg), b.get(reg)) for reg in set(a) | set(b)}


def _branch_target(ins, insns, lo: int) -> list[int]:
    """b、b.cond、cbz、tbz 这类指令的目标（单元内的指令偏移），目标在单元外时为空。"""
    target = ins.operands[-1].imm - lo
    return [target] if target in insns else []


def _successors(ins, offset: int, out: Mapping[str, _Fact], insns, lo: int) -> list[int]:
    """一条指令之后执行到哪里去（指令偏移）。"""
    mnemonic = ins.mnemonic
    fallthrough = offset + 4
    falls = [fallthrough] if fallthrough in insns else []
    if mnemonic == "b":
        return _branch_target(ins, insns, lo)
    if mnemonic.startswith(("b.", "bc.")) or mnemonic in ("cbz", "cbnz", "tbz", "tbnz"):
        return falls + _branch_target(ins, insns, lo)
    if mnemonic == "br":
        fact = out.get(_xname(ins.operands[0].reg) or "")
        if fact is not None and fact.value is not None:
            target = fact.value - lo
            return [target] if target in insns else []
        return [other for other in insns if other != offset]
    if mnemonic in _EXITS:
        return []
    return falls


def _scan(
    name: str,
    unit: UnitPlacement,
    allowed: frozenset[int],
    pinned: frozenset[int],
    ranges: list[tuple[str, int, int]],
):
    """扫描一个单元。allowed 是被剔除的直通桩组的指令偏移，pinned 是钉定的偏移（字节已核对），
    ranges 是全部单元的 (名字, 起点 VA, 终点 VA)。"""
    lo = unit.va
    data = bytes(unit.data)
    hi = lo + len(data)
    refs: dict[int, dict] = {}
    violations: set[tuple[int, str]] = set()

    def near(value: int) -> bool:
        return any(rlo - NEAR <= value < rhi + NEAR for _rname, rlo, rhi in ranges)

    def overlapping(address: int, size: int) -> tuple[str, int, int] | None:
        for rname, rlo, rhi in ranges:
            if address < rhi and rlo < address + size:
                return rname, rlo, rhi
        return None

    def known(value: int, ins) -> _Fact:
        return _Fact(value, near(value), _text(ins), ins.address)

    # 规则 3：指向单元内部的 64 位字面量。
    for offset in range(0, len(data) - 7, 4):
        value = struct.unpack_from("<Q", data, offset)[0]
        if lo <= value < hi:
            raw = data[offset : offset + 8].hex(" ")
            violations.add(
                (
                    offset,
                    (f"64-bit literal {value:#x} at {lo + offset:#x} ({name}+{offset:#x}, "
                    f"bytes {raw}) is a 64-bit literal inside the unit that points into the unit"),
                )
            )

    insns = dict(_instructions(data, lo))
    order = sorted(insns)

    def check_store(ins, offset: int, state: Mapping[str, _Fact]) -> None:
        size = _store_size(ins)
        for op in ins.operands:
            hit = None
            if op.type == _IMM:
                hit = overlapping(op.imm, 1)
                if hit:
                    violations.add(
                        (
                            offset,
                            (f"{_cite(name, offset, ins)} stores to the absolute address {op.imm:#x} "
                            f"inside unit {hit[0]}"),
                        )
                    )
                continue
            if op.type != _MEM:
                continue
            base = _xname(op.mem.base)
            index = _xname(op.mem.index)
            base_fact = state.get(base) if base else None
            index_fact = state.get(index) if index else None
            unit_fact = base_fact if base_fact is not None and base_fact.unit else index_fact
            if base_fact is not None and base_fact.value is None and base_fact.unit:
                unit_fact, register = base_fact, base
            elif index_fact is not None and index_fact.value is None and index_fact.unit:
                unit_fact, register = index_fact, index
            else:
                register = None
            if register is not None:
                violations.add(
                    (
                        offset,
                        (f"{_cite(name, offset, ins)} stores through {register}, whose value is a unit "
                        f"address plus an unknown offset (from {unit_fact.source} at "
                        f"{unit_fact.source_va:#x}): the store may write into a unit"),
                    )
                )
                continue
            if unit_fact is None:
                continue
            base_known = base_fact is not None and base_fact.value is not None
            index_known = index_fact is not None and index_fact.value is not None
            if base is not None and not base_known:
                # 基址的值未知：地址算不出来，按"可能写进单元"报出（变址是单元地址时才会走到这里）。
                violations.add(
                    (
                        offset,
                        (f"{_cite(name, offset, ins)} stores with a base whose value is unknown and an "
                        f"index that holds {index_fact.value:#x} (from {index_fact.source} at "
                        f"{index_fact.source_va:#x}): the store may write into a unit"),
                    )
                )
                continue
            if index is not None and not index_known:
                violations.add(
                    (
                        offset,
                        (f"{_cite(name, offset, ins)} stores through {base}, which holds "
                        f"{base_fact.value:#x} (from {base_fact.source} at {base_fact.source_va:#x}) "
                        f"plus an unknown index: the store may write into a unit"),
                    )
                )
                continue
            address = (base_fact.value if base_known else 0) + op.mem.disp
            if index_known:
                address += index_fact.value << _shift(ins.op_str)
            hit = overlapping(address, size)
            if hit:
                register, fact = (base, base_fact) if base_fact is unit_fact else (index, index_fact)
                violations.add(
                    (
                        offset,
                        (f"{_cite(name, offset, ins)} stores through {register}, which holds "
                        f"{fact.value:#x} (from {fact.source} at {fact.source_va:#x}): the store covers "
                        f"[{address:#x}, {address + size:#x}) and overlaps unit {hit[0]} "
                        f"[{hit[1]:#x}, {hit[2]:#x})"),
                    )
                )

    def step(ins, offset: int, state: Mapping[str, _Fact]) -> dict[str, _Fact] | None:
        """一条指令之后的寄存器状态。返回 None 表示按"全部改写"处理。"""
        mnemonic, ops = ins.mnemonic, ins.operands
        written = _written(ins)
        if written is None:
            return None
        out = {reg: fact for reg, fact in state.items() if reg not in written}
        text = _text(ins)
        immediate = len(ops) == 2 and ops[0].type == _REG and ops[1].type == _IMM
        register = _xname(ops[0].reg) if immediate else None

        if mnemonic in ("adrp", "adr") and immediate and register:
            target = ops[1].imm
            if lo <= target < hi:
                # 规则 4：目标在单元内。放行的两种位置是被剔除的直通桩组和逐字节钉定的位置。
                if offset in allowed:
                    refs[offset] = _reference(name, offset, ins, target, "dropped stub")
                    return out  # 桩不可达，不进入规则 1 的跟踪。
                if offset in pinned:
                    refs[offset] = _reference(name, offset, ins, target, "pin reviewed 2026-12-21")
                else:
                    violations.add(
                        (offset, f"{_cite(name, offset, ins)} targets the unit outside the dropped stubs")
                    )
            out[register] = known(target, ins)  # 钉定的指令在可达代码里，照常跟踪。
            return out

        if _is_store(mnemonic):
            check_store(ins, offset, state)
            return out

        if mnemonic in ("ldr", "ldrsw") and immediate and register:
            # 文字装入：字面量在本单元的数据里时，值读得出来。
            address = ops[1].imm
            width = 4 if mnemonic == "ldrsw" or _MD.reg_name(ops[0].reg)[0] == "w" else 8
            if lo <= address and address + width <= hi:
                value = int.from_bytes(
                    data[address - lo : address - lo + width], "little", signed=mnemonic == "ldrsw"
                )
                out[register] = known(value, ins)
            return out

        if mnemonic in ("mov", "movz", "movk") and immediate and register:
            shift = _shift(ins.op_str)
            if mnemonic == "movk":
                before = state.get(register)
                value = (before.value if before is not None and before.value is not None else 0)
                value = (value & ~(0xFFFF << shift)) | ((ops[1].imm & 0xFFFF) << shift)
            else:
                value = ops[1].imm << shift
            out[register] = known(value, ins)
            return out

        if (
            mnemonic == "mov"
            and len(ops) == 2
            and ops[0].type == _REG
            and ops[1].type == _REG
            and _MD.reg_name(ops[0].reg)[0] in "wx"
        ):
            # 寄存器传送：值跟着走。零寄存器是已知的 0。
            destination = _xname(ops[0].reg)
            source_name = _MD.reg_name(ops[1].reg)
            if source_name in ("xzr", "wzr"):
                fact = known(0, ins)
            else:
                fact = state.get(_xname(ops[1].reg))
                if fact is not None and _MD.reg_name(ops[0].reg)[0] == "w" and fact.value is not None:
                    value = fact.value & 0xFFFFFFFF
                    fact = _Fact(value, near(value), fact.source, fact.source_va)
            if fact is not None:
                out[destination] = fact
            return out

        if (
            mnemonic in ("add", "sub")
            and len(ops) == 3
            and ops[0].type == _REG
            and ops[1].type == _REG
            and ops[2].type in (_REG, _IMM)
            and _xname(ops[0].reg)
        ):
            destination = _xname(ops[0].reg)
            a = state.get(_xname(ops[1].reg))
            shift = _shift(ins.op_str)
            if ops[2].type == _REG:
                b = state.get(_xname(ops[2].reg))
                if b is not None and b.value is not None:
                    b = _Fact(b.value << shift, near(b.value << shift), b.source, b.source_va)
            else:
                value = ops[2].imm << shift
                b = _Fact(value, near(value), text, ins.address)
            unit_side = a if a is not None and a.unit else (b if b is not None and b.unit else None)
            if a is None or b is None:
                if unit_side is not None:
                    out[destination] = _Fact(None, True, unit_side.source, unit_side.source_va)
            elif a.value is not None and b.value is not None:
                value = a.value + b.value if mnemonic == "add" else a.value - b.value
                out[destination] = known(value, ins)
            elif unit_side is not None:
                out[destination] = _Fact(None, True, unit_side.source, unit_side.source_va)
            else:
                out[destination] = _Fact(None, False, a.source, a.source_va)
            return out

        if mnemonic in _CALLS:
            return _callers_cleared(out)
        return out

    entry: dict[int, dict[str, _Fact]] = {offset: {} for offset in order}
    pending = deque(order)
    while pending:
        offset = pending.popleft()
        out = step(insns[offset], offset, entry[offset])
        if out is None:
            continue  # 不知改写了什么：这条路径的状态不往后传。
        for target in _successors(insns[offset], offset, out, insns, lo):
            merged = _merge_states(entry[target], out)
            if merged != entry[target]:
                entry[target] = merged
                pending.append(target)

    # 计数与状态无关，按指令表数一遍。
    counts = {
        "instructions": len(order),
        "stores": sum(_is_store(insns[offset].mnemonic) for offset in order),
        "outside": 0,
    }
    for offset in order:
        ins = insns[offset]
        if (
            ins.mnemonic in ("adrp", "adr")
            and ins.operands[-1].type == _IMM
            and not lo <= ins.operands[-1].imm < hi
        ):
            counts["outside"] += 1
    found = [refs[offset] for offset in sorted(refs)]
    broken = [text for offset, text in sorted(violations, key=lambda item: (item[0], item[1]))]
    return found, broken, counts


def _callers_cleared(out: dict[str, _Fact]) -> dict[str, _Fact]:
    return {reg: fact for reg, fact in out.items() if not (reg[1:].isdigit() and int(reg[1:]) < 18)}


def _reference(name: str, offset: int, ins, target: int, allowed_by: str) -> dict:
    return {
        "unit": name,
        "offset": hex(offset),
        "va": hex(ins.address),
        "kind": ins.mnemonic,
        "instruction": _text(ins),
        "target": hex(target),
        "allowed_by": allowed_by,
    }


def assert_units_readonly(
    units: Mapping[str, UnitPlacement],
    allowed_offsets: Mapping[str, frozenset[int]] | frozenset[int],
    pinned: Sequence[PinnedSelfReference] = (),
) -> dict:
    """每个单元满足模块说明的四条规则，否则抛 RuntimeError，消息列出每一条违规。

    units 是单元名到 UnitPlacement 的映射（换窗之后的 core 与 arena）。allowed_offsets 是被剔除的
    直通桩组的指令偏移，pinned 是钉定的自指指令，两者见模块说明。每个钉定先核对字节：单元不存在、
    单元在钉定偏移上不是钉定的四个字节，都抛 RuntimeError，消息带单元、偏移和两边的字节。
    通过时返回：units、instructions_scanned、stores_scanned、self_referential_count、
    self_referential（被允许的自指指令）、adrp_adr_outside（目标在单元之外的 adrp、adr 条数）。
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
    per_unit = allowed_offsets if isinstance(allowed_offsets, Mapping) else None
    allowed_for_all = frozenset(allowed_offsets) if per_unit is None else None
    ranges = [(name, unit.va, unit.va + len(unit.data)) for name, unit in units.items()]
    refs: list[dict] = []
    violations: list[tuple[str, str]] = []
    counts = {"instructions": 0, "stores": 0, "outside": 0}
    for name, unit in units.items():
        allowed = frozenset(per_unit.get(name, ())) if per_unit is not None else allowed_for_all
        unit_refs, unit_violations, unit_counts = _scan(
            name, unit, allowed, frozenset(pins.get(name, ())), ranges
        )
        refs.extend(unit_refs)
        violations.extend((name, text) for text in unit_violations)
        for key in counts:
            counts[key] += unit_counts[key]
    if violations:
        first_unit = violations[0][0]
        unit = units[first_unit]
        raise RuntimeError(
            f"unit {first_unit} [{unit.va:#x}, {unit.va + len(unit.data):#x}) is not read-only: "
            f"{len(violations)} violation(s): " + "; ".join(text for _name, text in violations)
        )
    return {
        "units": len(units),
        "instructions_scanned": counts["instructions"],
        "stores_scanned": counts["stores"],
        "self_referential_count": len(refs),
        "self_referential": refs,
        "adrp_adr_outside": counts["outside"],
    }
