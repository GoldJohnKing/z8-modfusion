"""指针普查与 DS 审计。

指针普查：对本方（叠加层）每条写入的新值做 4/8 字节滑窗，值落在
固件 VA 域的解为文件映射指针，命中他方占用区间则报告（交互点线索
与陈旧指针风险）。数值扫描用 numpy 向量化，区间定位用二分。
DS 审计（区域比对）：spaf 掩码字所在的 stock 单元（RAM 0xA03D49D04 起，实测
0x20 字节）及其两侧 0x20 字节内，不得出现其他层写入数据里的 RAM 指针
（0xA0xxxxxxx），预期零交。只比对精确地址值会漏掉「指向单元下方某个结构基址、
再按偏移访问进来」的引用。
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

import numpy as np

from .. import tail
from ..writeset import Write, WriteSet
from .intersect import Region, occupancy_map

VA_BASE = 0x40160000
# 固件的 RAM 地址是 40 位的（例如 DS 0xA03D49D08、card-wav 状态结构 0xA04B89000）。
# fenestra display_profile.c：ram_begin 0xa00000000、ram_end 0xa40000000。
# 2026-12-10 更正：此前写成 [0xA0000000, 0xA1000000)，比实际低 8 位，任何真实指针都落不进去。
RAM_LO = 0xA00000000
RAM_HI = 0xA40000000


@dataclass(frozen=True)
class PointerHit:
    src_offset: int
    value: int
    width: int
    owner: str
    target_owner: str


@dataclass(frozen=True)
class DsConflict:
    kind: str
    detail: str


def _u32_candidates(data: bytes, lo: int, hi: int) -> np.ndarray:
    """返回 4 字节滑窗值中落在 [lo, hi) 的（位置, 值）。"""
    if len(data) < 4:
        return np.empty((0, 2), dtype=np.uint64)
    arr = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 3
    v = (
        arr[0:n].astype(np.uint32)
        | (arr[1 : n + 1].astype(np.uint32) << 8)
        | (arr[2 : n + 2].astype(np.uint32) << 16)
        | (arr[3 : n + 3].astype(np.uint32) << 24)
    )
    mask = (v >= lo) & (v < hi)
    pos = np.nonzero(mask)[0].astype(np.uint64)
    return np.stack([pos, v[mask].astype(np.uint64)], axis=1)


def _u64_candidates(data: bytes, lo: int, hi: int) -> np.ndarray:
    if len(data) < 8:
        return np.empty((0, 2), dtype=np.uint64)
    arr = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 7
    parts = arr[0:n].astype(np.uint64)
    for shift in range(1, 8):
        parts = parts | (arr[shift : n + shift].astype(np.uint64) << (8 * shift))
    mask = (parts >= lo) & (parts < hi)
    pos = np.nonzero(mask)[0].astype(np.uint64)
    return np.stack([pos, parts[mask]], axis=1)


class _RegionIndex:
    def __init__(self, occ: list[Region]):
        self.regions = occ
        self.starts = [r.start for r in occ]

    def find(self, off: int) -> Region | None:
        i = bisect.bisect_right(self.starts, off) - 1
        if i < 0:
            return None
        r = self.regions[i]
        return r if r.start <= off < r.end else None


def pointer_census(
    layer: WriteSet | list[Write],
    others: dict[str, WriteSet | list[Write]],
    image_len: int | None = None,
) -> list[PointerHit]:
    """扫描本层新值中的文件映射指针，命中他方区间者报 PointerHit。

    image_len 省略时取 tail.IMAGE_LEN（合成 MAIN 的长度）：文件映射指针的值域是
    [VA_BASE, VA_BASE + image_len)，尾部四页里的单元也在其中。"""
    if image_len is None:
        image_len = tail.IMAGE_LEN
    writes = layer.writes if isinstance(layer, WriteSet) else layer
    index = _RegionIndex(occupancy_map(others))
    hits: list[PointerHit] = []
    seen: set[tuple[int, int]] = set()
    lo, hi = VA_BASE, VA_BASE + image_len
    for w in writes:
        for width, cand in ((4, _u32_candidates(w.new, lo, hi)), (8, _u64_candidates(w.new, lo, hi))):
            for pos, value in cand.tolist():
                key = (w.start + int(pos), int(value))
                if key in seen:
                    continue
                region = index.find(int(value) - VA_BASE)
                if region is not None and w.owner not in region.owners:
                    seen.add(key)
                    hits.append(
                        PointerHit(
                            src_offset=w.start + int(pos),
                            value=int(value),
                            width=width,
                            owner=w.owner,
                            target_owner="|".join(sorted(region.owners)),
                        )
                    )
    return hits


def _movz_movk_values(data: bytes, lo: int, hi: int) -> set[int]:
    """把字节串当作 4 字节对齐的指令序列，取 movz/movk 组出的 64 位常数里落在 [lo, hi) 的。

    普查用的近似规则：movz xN（位移 0）之后的 6 条指令内，同寄存器的 movk 依次填入
    位移 16、32 的半字；填到位移 32 时若高 16 位还没填，按 0 计。中间夹着别的指令
    不使跟踪失效（编译器组常数时这几条总是连在一起）。
    """
    if len(data) < 8:
        return set()
    import numpy as np

    words = np.frombuffer(data[: len(data) // 4 * 4], dtype="<u4")
    is_mm = (words >> 31) & 1 == 1
    opc = (words >> 23) & 0x1FF
    cand = np.nonzero(is_mm & ((opc == 0x1A5) | (opc == 0x1E5)) & ((words & 31) != 31))[0]
    tracked: dict[int, tuple[int, int, int]] = {}  # reg -> (value, filled shift mask, word index)
    out: set[int] = set()
    for k in cand.tolist():
        w = int(words[k])
        reg = w & 31
        imm = (w >> 5) & 0xFFFF
        hw = (w >> 21) & 3
        if (w >> 23) & 0x1FF == 0x1A5:  # movz
            if hw == 0:
                tracked[reg] = (imm, 1, k)
            else:
                tracked.pop(reg, None)
            continue
        cur = tracked.get(reg)
        if cur is None or k - cur[2] > 6 or (cur[1] >> hw) & 1:
            continue
        value = (cur[0] & ~(0xFFFF << (hw * 16))) | (imm << (hw * 16))
        filled = cur[1] | (1 << hw)
        tracked[reg] = (value, filled, cur[2])
        if filled & 4 and lo <= value < hi:  # 位移 32 的半字已填：40 位地址已完整
            out.add(value)
    return out


def merged_runs(writes: list[Write], max_gap: int = 0) -> list[tuple[int, int, list[Write]]]:
    """把相邻写入并成段：段起点 4 字节对齐，相邻写入的间隔不超过 max_gap。

    max_gap 为 0 时只拼严格相邻的写入（同一次差分切出的块）；给出正的 max_gap
    可以跨过差分里「未改动」的间隙。返回 (起点, 终点, 段内写入)。
    """
    runs: list[list] = []  # [start, end, [writes]]
    for w in sorted(writes, key=lambda x: x.offset):
        if (
            runs
            and runs[-1][0] % 4 == 0
            and w.start % 4 == 0
            and 0 <= w.start - runs[-1][1] <= max_gap
        ):
            runs[-1][1] = max(runs[-1][1], w.end)
            runs[-1][2].append(w)
        else:
            runs.append([w.start, w.end, [w]])
    return [(s, e, ws) for s, e, ws in runs]


def ram_pointer_values(writes: list[Write]) -> set[int]:
    """写入数据里的 RAM 域指针候选：8 字节字面量，以及代码里 movz/movk 组出的常数。"""
    out: set[int] = set()
    for _, _, run in merged_runs(writes):
        data = b"".join(w.new for w in run)
        out.update(int(v) for _, v in _u64_candidates(data, RAM_LO, RAM_HI).tolist())
        out.update(_movz_movk_values(data, RAM_LO, RAM_HI))
    return out


DS_UNIT_MARGIN = 0x20  # 单元两侧的报出距离
_DS_UNIT_DEFAULT = 0x20  # 拿不到原厂镜像时的单元长度（实测即 0x20）


def ds_mask_unit(spaf_gaps: list[int], stock: bytes | None = None) -> tuple[int, int]:
    """spaf 掩码字所在的 stock 单元 [lo, hi)。

    掩码基址是最小掩码字减 4（spaf docs/01-mechanism.md：引擎+开关字在
    0xA03D49D04，photo/video 掩码在 +4/+8）。单元长度取原厂单元表：8 字节对齐的
    三元组（地址、长度、0），0x44DC3150 起的表对 0xA03D49CE4、D04、D24 各记 0x20。
    """
    lo = min(spaf_gaps) - 4
    if stock is None:
        return lo, lo + _DS_UNIT_DEFAULT
    a8 = np.frombuffer(stock[: len(stock) // 8 * 8], dtype="<u8")
    sizes = set()
    for i in np.nonzero(a8 == np.uint64(lo))[0]:
        i = int(i)
        if i + 2 < len(a8) and 0 < int(a8[i + 1]) <= 0x10000 and int(a8[i + 2]) == 0:
            sizes.add(int(a8[i + 1]))
    if len(sizes) != 1:
        raise RuntimeError(
            f"stock DS unit table record for {hex(lo)} not found or ambiguous: {sorted(sizes)}"
        )
    return lo, lo + sizes.pop()


def ds_audit(
    spaf_gaps: list[int],
    layers: dict[str, WriteSet | list[Write]],
    own_layer: str = "spaf",
    stock: bytes | None = None,
    margin: int = DS_UNIT_MARGIN,
) -> list[DsConflict]:
    """spaf 掩码单元及其两侧 margin 字节内不得出现其他层的 RAM 指针。"""
    lo, hi = ds_mask_unit(spaf_gaps, stock)
    conflicts: list[DsConflict] = []
    for owner, ws in layers.items():
        if owner == own_layer:
            continue
        writes = ws.writes if isinstance(ws, WriteSet) else ws
        for v in sorted(ram_pointer_values(writes)):
            if lo - margin < v < hi + margin:
                conflicts.append(
                    DsConflict(
                        kind="ds-gap-collision",
                        detail=(
                            f"{owner} references {hex(v)}, within {margin:#x} of the spaf DS "
                            f"unit [{lo:#x},{hi:#x})"
                        ),
                    )
                )
    return conflicts
