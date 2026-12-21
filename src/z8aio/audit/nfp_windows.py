"""NFP 窗口完整性审计（设计 4.7，C7）。

z8-extended 底座编进了 NFP v0.5.2。它的重定位包在 manifest.json 里列出改写的两族窗口：apply_v050
（1,576 个应用窗口）和 revert_v040（451 个回退窗口），z8ext_facts.nfp_windows 把它们读成
{va, size, purpose, group}。叠加层不得改动这些窗口：合成镜像在每个窗口里必须等于底座，只有落在
对账区间里的字节例外。对账区间是 base_integrity.reconciled_ranges 放行的条目区间：区间里与底座不同
的字节都在登记写入里。manifest 里一个窗口也没有时审计失败，因为没有东西可查。

窗口里任何一个与底座不同、又不在对账区间内的字节都让构建失败。消息带窗口的 VA、用途和第一个这样的
字节的 VA。全部通过时返回计数：核对过的窗口数、比较过的字节数、两族各多少个，以及与对账区间交叠
并且被它处置的窗口（每条带不同的字节数和盖住它们的对账区间）。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .. import z8ext_facts, z8ext_nfp
from ..rules import VA_BASE


def assert_nfp_windows(
    image: bytes | bytearray,
    base: bytes | bytearray,
    reconciled: set[range],
    bundle_dir: Path = z8ext_nfp.BUNDLE_DIR,
) -> dict:
    """NFP 重定位包的每个窗口里，合成镜像等于底座，对账区间盖住的字节例外。

    bundle_dir 是重定位包的目录（manifest.json 所在处），默认用 z8ext_nfp.BUNDLE_DIR。窗口伸出底座
    或合成镜像的末尾时无法比较，抛 RuntimeError。
    """
    windows = z8ext_facts.nfp_windows(bundle_dir)
    if not windows:
        raise RuntimeError(
            f"the NFP bundle manifest {Path(bundle_dir) / z8ext_nfp.MANIFEST_FILE} holds no windows"
        )
    composite = np.frombuffer(bytes(image), dtype=np.uint8)
    reference = np.frombuffer(bytes(base), dtype=np.uint8)
    size = len(composite)
    groups = {"apply": 0, "revert": 0}
    sanctioned: list[dict] = []
    flagged: list[tuple[dict, int, int, int]] = []
    for window in windows:
        lo = window["va"] - VA_BASE
        hi = lo + window["size"]
        groups[window["group"]] += 1
        if lo < 0 or hi > size or hi > len(reference):
            raise RuntimeError(
                f"NFP window {window['va']:#x}+{window['size']} ({window['group']}: "
                f"{window['purpose']}) extends past the end of the image "
                f"({VA_BASE + size:#x}) or of the base ({VA_BASE + len(reference):#x})"
            )
        differing = composite[lo:hi] != reference[lo:hi]
        if not differing.any():
            continue
        allowed = np.zeros(hi - lo, dtype=bool)
        spans: list[list[str]] = []
        for span in reconciled:
            a, b = max(span.start, lo), min(span.stop, hi)
            if a < b:
                allowed[a - lo : b - lo] = True
                spans.append([hex(VA_BASE + a), hex(VA_BASE + b)])
        stray = np.flatnonzero(differing & ~allowed)
        row = {
            "va": hex(window["va"]),
            "size": window["size"],
            "group": window["group"],
            "purpose": window["purpose"],
            "differing_bytes": int(differing.sum()),
        }
        if len(stray):
            first = lo + int(stray[0])
            flagged.append((row, VA_BASE + first, int(composite[first]), int(reference[first])))
        else:
            row["reconciled_ranges"] = spans
            sanctioned.append(row)
    if flagged:
        row, byte_va, got, want = flagged[0]
        others = "".join(
            f"; also {other['va']}+{other['size']} ({other['group']}) at {va:#x}"
            for other, va, _g, _w in flagged[1:6]
        )
        raise RuntimeError(
            f"NFP window {row['va']}+{row['size']} ({row['group']}: {row['purpose']}) differs "
            f"from the base at {byte_va:#x}: composite {got:#04x}, base {want:#04x}, and no "
            f"reconciled range covers the byte; {len(flagged)} window(s) flagged{others}"
        )
    return {
        "windows_checked": len(windows),
        "bytes_compared": sum(window["size"] for window in windows),
        "apply_windows": groups["apply"],
        "revert_windows": groups["revert"],
        "sanctioned_overlap_windows": len(sanctioned),
        "sanctioned": sanctioned,
        "flagged_windows": 0,
    }
