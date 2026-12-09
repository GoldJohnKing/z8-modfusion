"""空闲窗口搜索：为单元换窗找候选区。"""

from __future__ import annotations

from ..fixtures import MAIN_LEN
from .intersect import Region

VA_BASE = 0x40160000
ALIGN = 0x1000
BR_RANGE = 1 << 27  # b/bl ±128 MB


def _merged_spans(occ: list[Region]) -> list[tuple[int, int]]:
    """把占用区间归并为互不重叠的跨度（O(n log n)）。"""
    rs = sorted(occ, key=lambda r: r.start)
    spans: list[list[int]] = []
    for r in rs:
        if spans and r.start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], r.end)
        else:
            spans.append([r.start, r.end])
    return [(a, b) for a, b in spans]


def free_windows(
    occ: list[Region],
    need: int,
    hook_sites: list[int],
    floor: int = 0x40000,
    ceil: int | None = None,
    align: int = ALIGN,
    range_limit: int = BR_RANGE,
    max_out: int = 24,
    base: bytes | None = None,
) -> list[tuple[int, int]]:
    """在占用图之外找 ≥need 的对齐空闲窗，且全部钩子位在 b/bl 量程内。

    返回 (start, end)，start 对齐 align，窗长至少 need。按窗长降序给出
    前 max_out 个。空隙由归并后的占用跨度走步求得，无二次复杂度。
    传入 base（底座镜像）时追加零区约束：窗内底座字节必须全零
    （非零意味着活代码/活数据，不得放置单元）。
    """
    if ceil is None:
        ceil = MAIN_LEN  # 原厂 MAIN 尾（文件偏移 0x4E0495D，VA 0x44F6495D）
    spans = _merged_spans(occ)
    gaps: list[tuple[int, int]] = []
    prev_end = floor
    for a, b in spans:
        if b <= floor:
            continue
        if a >= ceil:
            break
        a = max(a, floor)
        if a > prev_end:
            gaps.append((prev_end, a))
        prev_end = max(prev_end, b)
    if ceil > prev_end:
        gaps.append((prev_end, ceil))

    candidates: list[tuple[int, int]] = []
    import numpy as np

    base_arr = np.frombuffer(base, dtype=np.uint8) if base is not None else None
    for a, b in gaps:
        start = -(-a // align) * align  # 向上取整对齐
        end = b
        if end - start < need:
            continue
        if not all(abs(h - start) <= range_limit and abs(h - end) <= range_limit for h in hook_sites):
            continue
        if base_arr is not None:
            if end > len(base_arr):
                # 越过镜像尾的切片会被截短，零检查因此恒通过；这里直接报错。
                raise RuntimeError(
                    f"free window [{hex(VA_BASE + start)}, {hex(VA_BASE + end)}) "
                    f"extends past the image end {hex(VA_BASE + len(base_arr))}"
                )
            if base_arr[start:end].any():
                continue  # 底座该区非零：活内容，不得放置
        candidates.append((start, end))
    candidates.sort(key=lambda w: -(w[1] - w[0]))
    return candidates[:max_out]
