"""指针普查与 DS 审计。

指针普查：对本方（叠加层）每条写入的新值做 4/8 字节滑窗，值落在
固件 VA 域的解为文件映射指针，命中他方占用区间则报告（交互点线索
与陈旧指针风险）。数值扫描用 numpy 向量化，区间定位用二分。
DS 审计：spaf 掩码载体间隙（RAM 0xA03D49D08/0C）与各层写入数据里
出现的 RAM 指针族（0xA0xxxxxxx）求交，预期零交。
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass

import numpy as np

from ..writeset import Write, WriteSet
from .intersect import Region, occupancy_map

VA_BASE = 0x40160000
RAM_LO = 0xA0000000
RAM_HI = 0xA1000000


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
    image_len: int = 81_807_709 + 48_568,
) -> list[PointerHit]:
    """扫描本层新值中的文件映射指针，命中他方区间者报 PointerHit。"""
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


def ram_pointer_values(writes: list[Write]) -> set[int]:
    """写入数据里的 RAM 域指针候选（0xA0xxxxxxx）。"""
    out: set[int] = set()
    for w in writes:
        for _, cand in (
            (4, _u32_candidates(w.new, RAM_LO, RAM_HI)),
            (8, _u64_candidates(w.new, RAM_LO, RAM_HI)),
        ):
            out.update(int(v) for _, v in cand.tolist())
    return out


def ds_audit(
    spaf_gaps: list[int],
    layers: dict[str, WriteSet | list[Write]],
    own_layer: str = "spaf",
) -> list[DsConflict]:
    """spaf 的 DS 载体间隙不得被其他层的 RAM 指针族命中。"""
    conflicts: list[DsConflict] = []
    gaps = set(spaf_gaps)
    for owner, ws in layers.items():
        if owner == own_layer:
            continue
        writes = ws.writes if isinstance(ws, WriteSet) else ws
        for v in ram_pointer_values(writes):
            if v in gaps:
                conflicts.append(
                    DsConflict(
                        kind="ds-gap-collision",
                        detail=f"{owner} references spaf DS gap {hex(v)}",
                    )
                )
    return conflicts
