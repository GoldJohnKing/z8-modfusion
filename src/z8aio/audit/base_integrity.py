"""底座完整性审计（设计 4.7）。

合成镜像由底座加上 ModFusion 各层的写入得到。本审计证明叠加层没有改它不该改的字节：合成镜像里每个
与底座不同的字节，都必须落在一条登记写入的区间内，或者落在对账表里合成镜像真正写过的条目区间内。
其余任何一个不同的字节都让构建失败，消息带它的 VA。

底座之外的字节（card-wav 追加区和尾部四页）与零填充比较。它们由登记写入落地，所以不算越界；写入
区间之外的非零字节与填充不同，同样算越界。

- reconciled_ranges(image, base, entries)：对账表里合成镜像真正写过的条目区间。条目区间内合成镜像
  与底座逐字节相同，说明叠加层没有在那里落地（例如按 R4 跳过的写入），这个区间不算。
- assert_base_integrity(image, base, writes, reconciled)：writes 是登记为 applied 的写入，与
  compose.audit_applied 看到的是同一份。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

from ..rules import VA_BASE, Entry, parse_site
from ..writeset import Write


def _reference(base: bytes | bytearray, lo: int, hi: int) -> bytes:
    """底座在 [lo, hi) 上的字节。越过底座末尾的部分取零，也就是合成镜像的零填充。"""
    end = len(base)
    if hi <= end:
        return bytes(base[lo:hi])
    if lo >= end:
        return bytes(hi - lo)
    return bytes(base[lo:end]) + bytes(hi - end)


def reconciled_ranges(
    image: bytes | bytearray, base: bytes | bytearray, entries: Sequence[Entry]
) -> set[range]:
    """对账表里合成镜像真正写过的条目区间（va:、range: 键），以文件偏移的 range 表示。

    id: 键没有字节区间，跳过。条目区间伸出合成镜像末尾时对账表与镜像不符，抛 RuntimeError。
    """
    found: set[range] = set()
    for entry in entries:
        parsed = parse_site(entry.site)
        if not isinstance(parsed, tuple):
            continue
        lo, hi = parsed
        if hi > len(image):
            raise RuntimeError(
                f"reconciliation entry {entry.site} extends past the end of the image "
                f"({VA_BASE + len(image):#x})"
            )
        if bytes(image[lo:hi]) != _reference(base, lo, hi):
            found.add(range(lo, hi))
    return found


def assert_base_integrity(
    image: bytes | bytearray,
    base: bytes | bytearray,
    writes: Iterable[Write],
    reconciled: set[range],
) -> dict:
    """合成镜像里每个与底座不同的字节都在一条登记写入或一个对账区间内，否则抛 RuntimeError。

    消息带第一个越界字节的 VA、两边的值和越界字节的个数。合成镜像比底座短时同样失败。
    通过时返回计数：比较的字节数、底座长度、底座之外的字节数、不同的字节数（底座内、底座外）、
    登记写入数、对账区间数。
    """
    composite = np.frombuffer(bytes(image), dtype=np.uint8)
    size = len(composite)
    if size < len(base):
        raise RuntimeError(
            f"composite is shorter than the base: {size} bytes against {len(base)}"
        )
    reference = np.zeros(size, dtype=np.uint8)
    reference[: len(base)] = np.frombuffer(bytes(base), dtype=np.uint8)
    differing = composite != reference
    covered = np.zeros(size, dtype=bool)
    count = 0
    for write in writes:
        lo, hi = max(write.start, 0), min(write.end, size)
        if lo < hi:
            covered[lo:hi] = True
        count += 1
    for span in reconciled:
        lo, hi = max(span.start, 0), min(span.stop, size)
        if lo < hi:
            covered[lo:hi] = True
    stray = np.flatnonzero(differing & ~covered)
    if len(stray):
        first = int(stray[0])
        raise RuntimeError(
            f"composite differs from the base at {VA_BASE + first:#x} outside every registered "
            f"write and reconciled range: composite {int(composite[first]):#04x}, base "
            f"{int(reference[first]):#04x}; {len(stray)} stray byte(s), from "
            f"{VA_BASE + first:#x} to {VA_BASE + int(stray[-1]):#x}"
        )
    return {
        "bytes_compared": size,
        "base_len": len(base),
        "bytes_beyond_base": size - len(base),
        "bytes_differing": int(differing.sum()),
        "bytes_differing_in_base": int(differing[: len(base)].sum()),
        "bytes_differing_beyond_base": int(differing[len(base) :].sum()),
        "writes": count,
        "reconciled_ranges": len(reconciled),
        "stray_bytes": 0,
        "first_stray_va": None,
    }
