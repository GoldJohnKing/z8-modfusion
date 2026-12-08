"""3137 撞车处理：全触点枚举、空闲 id 判定、id 迁移。

背景（设计文档决策 7 硬要求）：spaf 标题消息 id 0xC41（=3137）与
NFP v0.5.1 首个新增字符串 id 3137 相撞（r31 整合实机翻车同款）。
本模块枚举 3137 在 spaf 数据里的全部触点（cmp 立即数、字面量、
span 数据字），判定空闲目标 id，并做编码感知的迁移。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import capstone
import numpy as np

from ..harvest.spaf import SpafLayer, UnitPlacement
from ..writeset import Write

VA_BASE = 0x40160000
DOC_PATH = Path(__file__).resolve().parents[3] / "docs" / "analysis" / "3137-touchpoints.md"

# id 区间声明（语义级，非值出现）：fenestra r17 处理器 0x401FF134 的指令立即数实测。
#   sub w8,w1,#0xc52 + ccmp w8,#0x19 → [0xC52,0xC6B)
#   cmp w24,#0xc52(b.lt 出口) + sub w8,w24,#0xc6c + cmp w8,#0x4a → [0xC6C,0xCB6)
# NFP v0.5.1 首个字符串 id 为 0xC41（3137），内嵌层占 [0xC41,0xC52)。
FENESTRA_ID_CLAIMS = [(0xC52, 0xC6B), (0xC6C, 0xCB6)]
NFP_ID_CLAIMS = [(0xC41, 0xC52)]
ALL_ID_CLAIMS = NFP_ID_CLAIMS + FENESTRA_ID_CLAIMS

IMM12_MASK = 0x003FFC00  # bits [21:10]


@dataclass(frozen=True)
class TouchPoint:
    where: str  # core/arena/spans/hooks/patches
    offset: int  # 绝对文件偏移
    va: int
    encoding: str  # cmp-imm12 | word32
    context: bytes  # 前 4 后 8 字节


def _word32_positions(data: bytes, value: int) -> list[int]:
    if len(data) < 4:
        return []
    a = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 3
    v = (
        a[0:n].astype(np.uint32)
        | (a[1 : n + 1].astype(np.uint32) << 8)
        | (a[2 : n + 2].astype(np.uint32) << 16)
        | (a[3 : n + 3].astype(np.uint32) << 24)
    )
    return [int(i) for i in np.nonzero(v == value)[0]]


_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)

# id 触点的 imm12 编码族：比较类指令（cmp = subs rd,zr）。id 门以比较
# 形态出现；add/mov 族立即数是常量拼装（实测 0x40F3F6C4 的
# add w0,w8,#0xc41 = 0x06001100+0xC41 低位，邻位 0xC3F..0xC42 连续），
# 不属触点。
_CMP_FAMILY = ("cmp", "subs", "cmn")


def _imm12_positions(data: bytes, base_va: int, value: int) -> list[int]:
    """cmp 族指令的 imm12 立即数等于 value 的（数据内偏移）。

    逐 4 字节尝试解码并跳过不可解字（线性反汇编遇字面量池即中止，
    会漏掉后面的比较——Task 10 已修过同款毛病，此处同修）。
    """
    out: list[int] = []
    for i in range(0, len(data) - 3, 4):
        for ins in _MD.disasm(data[i : i + 4], base_va + i):
            if ins.address == base_va + i and ins.size == 4:
                if ins.mnemonic in _CMP_FAMILY and "#" in ins.op_str:
                    for token in ins.op_str.split(","):
                        token = token.strip()
                        if token.startswith("#"):
                            try:
                                imm = int(token[1:], 0)
                            except ValueError:
                                continue
                            if imm == value:
                                out.append(i)
                            break
            break
    return out


def enumerate_id_touchpoints(spaf: SpafLayer, target_id: int = 3137) -> list[TouchPoint]:
    """枚举 target_id 在 spaf 数据里的全部触点。"""
    tps: list[TouchPoint] = []

    for unit_name in ("core", "arena"):
        unit: UnitPlacement = spaf.units[unit_name]
        data = unit.data
        ctx = lambda i: data[max(0, i - 4) : i + 12]  # noqa: E731
        for off in _word32_positions(data, target_id):
            tps.append(
                TouchPoint(
                    where=unit_name,
                    offset=unit.file_offset + off,
                    va=unit.va + off,
                    encoding="word32",
                    context=ctx(off),
                )
            )
        for off in _imm12_positions(data, unit.va, target_id):
            tps.append(
                TouchPoint(
                    where=unit_name,
                    offset=unit.file_offset + off,
                    va=unit.va + off,
                    encoding="cmp-imm12",
                    context=ctx(off),
                )
            )

    for group in ("spans", "hooks", "patches"):
        for w in getattr(spaf, group):
            for off in _word32_positions(w.new, target_id):
                tps.append(
                    TouchPoint(
                        where=group,
                        offset=w.offset + off,
                        va=VA_BASE + w.offset + off,
                        encoding="word32",
                        context=w.new[max(0, off - 4) : off + 12],
                    )
                )
            # AF blob 等 span 内嵌代码：cmp 族 imm12 触点（终审补全：
            # 换串桩/区间检查旁路桩落在 41,680 B 的 blob 里）
            for off in _imm12_positions(w.new, VA_BASE + w.offset, target_id):
                tps.append(
                    TouchPoint(
                        where=group,
                        offset=w.offset + off,
                        va=VA_BASE + w.offset + off,
                        encoding="cmp-imm12",
                        context=w.new[max(0, off - 4) : off + 12],
                    )
                )

    return sorted(set(tps), key=lambda t: (t.where, t.offset))


def choose_free_id(
    base_main: bytes,
    others: dict[str, bytes],
    lo: int = 3200,
    hi: int = 3400,
    preferred: int = 3255,
    claimed: list[tuple[int, int]] | None = None,
) -> int:
    """选空闲 id，两重判据：
    1. 语义区间：候选不得落入任何已声明区间（fenestra/NFP 的指令立即数声明，
       值出现检查看不见这类声明）；
    2. 值出现位置：候选的 4 字节出现位置在 base 与各参照镜像中与原厂完全一致
       （零新增、零改动）。
    """
    stock = others.get("stock")
    if stock is None:
        raise ValueError("others must contain 'stock' for position comparison")
    if claimed is None:
        claimed = ALL_ID_CLAIMS

    def qualifies(val: int) -> bool:
        if any(clo <= val < chi for clo, chi in claimed):
            return False
        p_stock = set(_word32_positions(stock, val))
        if not _same_positions(base_main, val, p_stock):
            return False
        for img in others.values():
            if not _same_positions(img, val, p_stock):
                return False
        return True

    if qualifies(preferred):
        return preferred
    for cand in range(lo, hi + 1):
        if qualifies(cand):
            return cand
    raise RuntimeError(f"no free id in [{lo},{hi}]")


def _same_positions(data: bytes, val: int, expected: set[int]) -> bool:
    return set(_word32_positions(data, val)) == expected


def migrate_id(
    spaf: SpafLayer, old: int, new: int, touchpoints: list[TouchPoint]
) -> SpafLayer:
    """编码感知的 id 迁移：word32 整字替换；cmp-imm12 重写指令 imm12 位域。"""
    import copy

    if not (0 <= new <= 0xFFF):
        raise ValueError("new id must fit 12-bit imm12")

    layer = copy.deepcopy(spaf)

    def rewrite_bytes(data: bytearray, unit_off: int, tp: TouchPoint) -> None:
        i = tp.offset - unit_off
        if tp.encoding == "word32":
            cur = int.from_bytes(data[i : i + 4], "little")
            if cur != old:
                raise RuntimeError(f"word32 touchpoint value mismatch @ {hex(tp.offset)}")
            data[i : i + 4] = new.to_bytes(4, "little")
        else:
            word = int.from_bytes(data[i : i + 4], "little")
            imm = (word >> 10) & 0xFFF
            if imm != old:
                raise RuntimeError(f"imm12 touchpoint mismatch @ {hex(tp.offset)}")
            word = (word & ~IMM12_MASK) | (new << 10)
            data[i : i + 4] = word.to_bytes(4, "little")

    def rewrite_write(w: Write, tp: TouchPoint) -> Write:
        i = tp.offset - w.offset
        blob = bytearray(w.new)
        cur = int.from_bytes(blob[i : i + 4], "little")
        if tp.encoding == "cmp-imm12":
            # span 内嵌代码的 cmp 族触点：重写 imm12 位域
            imm = (cur >> 10) & 0xFFF
            if imm != old:
                raise RuntimeError(f"span cmp-imm12 mismatch @ {hex(tp.offset)}")
            cur = (cur & ~IMM12_MASK) | (new << 10)
        else:
            if cur != old:
                raise RuntimeError(f"span touchpoint mismatch @ {hex(tp.offset)}")
            cur = new
        blob[i : i + 4] = cur.to_bytes(4, "little")
        return Write(w.offset, w.old, bytes(blob), w.owner, w.tag)

    # 单元
    for unit_name in ("core", "arena"):
        unit = layer.units[unit_name]
        data = bytearray(unit.data)
        for tp in touchpoints:
            if tp.where == unit_name:
                rewrite_bytes(data, unit.file_offset, tp)
        layer.units[unit_name] = UnitPlacement(unit.name, unit.file_offset, unit.va, bytes(data))

    # spans / hooks / patches
    for group in ("spans", "hooks", "patches"):
        writes = getattr(layer, group)
        for idx, w in enumerate(writes):
            hits = [tp for tp in touchpoints if tp.where == group and w.offset <= tp.offset < w.end]
            if not hits:
                continue
            ww = w
            for tp in hits:
                ww = rewrite_write(ww, tp)
            writes[idx] = ww

    return layer
