"""底座完整性审计（设计 4.7）。

合成镜像由底座加上 ModFusion 各层的写入得到。本审计证明叠加层没有改它不该改的字节，分三道检查：

1. reconciled_ranges 只放行这样的对账条目区间：合成镜像在区间里与底座至少有一个字节不同，并且每个
   不同的字节都在一条登记写入的区间内。区间里只要有一个不同的字节不在登记写入里，整个区间不放行。
2. assert_base_integrity 的越界检查：合成镜像里每个与底座不同的字节，都必须落在一条登记写入的区间内，
   或者落在一个放行的对账区间内。
3. assert_base_integrity 的写入核对：登记写入区间之内的每个字节，必须等于盖住它的某一条写入的 new
   字节（多写者位点上等于后写的那一条）。

任何一道检查不成立都让构建失败，消息带第一个这样的字节的 VA。底座之外的字节（card-wav 追加区和尾部
四页）与零填充比较，它们由登记写入落地。

writes 是登记为 applied 的写入，与 compose.audit_applied 看到的是同一份。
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


def _differing(
    image: bytes | bytearray, base: bytes | bytearray, lo: int, hi: int
) -> np.ndarray:
    """[lo, hi) 上合成镜像与底座不同的字节（布尔掩码），越过底座末尾的部分与零比较。"""
    segment = np.frombuffer(bytes(image[lo:hi]), dtype=np.uint8)
    return segment != np.frombuffer(_reference(base, lo, hi), dtype=np.uint8)


def _write_mask(writes: Iterable[Write], size: int) -> tuple[list[Write], np.ndarray]:
    """登记写入的列表，以及它们盖住的字节（布尔掩码）。伸出合成镜像的部分不计。"""
    ordered = list(writes)
    covered = np.zeros(size, dtype=bool)
    for write in ordered:
        lo, hi = max(write.start, 0), min(write.end, size)
        if lo < hi:
            covered[lo:hi] = True
    return ordered, covered


def reconciled_ranges(
    image: bytes | bytearray,
    base: bytes | bytearray,
    entries: Sequence[Entry],
    writes: Iterable[Write],
) -> set[range]:
    """对账表里放行的条目区间（va:、range: 键），以文件偏移的 range 表示。

    一个条目区间放行，要同时满足两件事：合成镜像在区间里与底座至少有一个字节不同，并且每个不同的
    字节都在一条登记写入的区间内。区间里只要有一个不同的字节不在登记写入里，整个区间不放行，那个
    字节由 assert_base_integrity 报出。合成镜像与底座逐字节相同的区间不算（例如按 R4 跳过的写入）。
    id: 键没有字节区间，跳过。条目区间伸出合成镜像末尾时对账表与镜像不符，抛 RuntimeError。
    """
    size = len(image)
    _ordered, covered = _write_mask(writes, size)
    found: set[range] = set()
    for entry in entries:
        parsed = parse_site(entry.site)
        if not isinstance(parsed, tuple):
            continue
        lo, hi = parsed
        if hi > size:
            raise RuntimeError(
                f"reconciliation entry {entry.site} extends past the end of the image "
                f"({VA_BASE + size:#x})"
            )
        differing = _differing(image, base, lo, hi)
        if differing.any() and not (differing & ~covered[lo:hi]).any():
            found.add(range(lo, hi))
    return found


def assert_base_integrity(
    image: bytes | bytearray,
    base: bytes | bytearray,
    writes: Iterable[Write],
    reconciled: set[range],
) -> dict:
    """两道检查，任何一道不成立都抛 RuntimeError：越界检查和写入核对（见模块说明）。

    越界的消息带第一个越界字节的 VA、两边的值和越界字节的个数。写入核对的消息带第一个出错的字节的
    VA、盖住它的写入（owner/tag）、两边的值。合成镜像比底座短时同样失败。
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
    ordered, in_write = _write_mask(writes, size)
    count = len(ordered)
    covered = in_write.copy()
    # 写入核对：登记写入区间之内的字节等于盖住它的某一条写入的 new 字节。
    expected = np.zeros(size, dtype=bool)
    for write in ordered:
        lo, hi = max(write.start, 0), min(write.start + len(write.new), size)
        if lo < hi:
            expected[lo:hi] |= composite[lo:hi] == np.frombuffer(
                bytes(write.new[: hi - lo]), dtype=np.uint8
            )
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
    wrong = np.flatnonzero(in_write & ~expected)
    if len(wrong):
        first = int(wrong[0])
        writers = [write for write in ordered if write.start <= first < write.end]
        wanted = ", ".join(
            f"{write.owner}/{write.tag} {write.new[first - write.start]:#04x}" for write in writers
        )
        raise RuntimeError(
            f"composite byte at {VA_BASE + first:#x} lies inside the registered write(s) "
            f"{[f'{write.owner}/{write.tag}' for write in writers]} and equals the new byte of "
            f"none of them: composite {int(composite[first]):#04x}, write {wanted}; "
            f"{len(wrong)} such byte(s)"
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
