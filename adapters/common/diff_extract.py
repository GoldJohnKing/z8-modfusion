"""Fast numpy-backed contiguous byte diff extraction."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class RawDiffSpan:
    """Contiguous byte difference between a base buffer and a target buffer."""

    offset: int
    old: bytes
    new: bytes
    tag: str = ""

    def __post_init__(self) -> None:
        if self.offset < 0:
            raise ValueError(f"offset must be non-negative, got {self.offset}")
        if not isinstance(self.old, bytes):
            object.__setattr__(self, "old", bytes(self.old))
        if not isinstance(self.new, bytes):
            object.__setattr__(self, "new", bytes(self.new))


def diff_bytes(
    base: bytes,
    target: bytes,
    *,
    tag_prefix: str = "diff",
    include_append: bool = False,
) -> list[RawDiffSpan]:
    """Extract contiguous byte diff spans over `min(len(base), len(target))`.

    When `include_append=True` and `len(target) > len(base)`, a trailing span
    with `old=b""` and `new=target[len(base):]` is appended.
    """
    common = min(len(base), len(target))
    spans: list[RawDiffSpan] = []

    if common > 0:
        base_arr = np.frombuffer(base, dtype=np.uint8, count=common)
        target_arr = np.frombuffer(target, dtype=np.uint8, count=common)
        changed = np.flatnonzero(base_arr != target_arr)
        if changed.size:
            breaks = np.flatnonzero(np.diff(changed) > 1)
            starts = np.concatenate(([changed[0]], changed[breaks + 1]))
            ends = np.concatenate((changed[breaks] + 1, [changed[-1] + 1]))
            for idx, (start_np, end_np) in enumerate(zip(starts, ends, strict=True)):
                start = int(start_np)
                end = int(end_np)
                spans.append(
                    RawDiffSpan(
                        offset=start,
                        old=bytes(base[start:end]),
                        new=bytes(target[start:end]),
                        tag=f"{tag_prefix}_{idx}",
                    )
                )

    if include_append and len(target) > len(base):
        spans.append(
            RawDiffSpan(
                offset=common,
                old=b"",
                new=bytes(target[common:]),
                tag=f"{tag_prefix}_append",
            )
        )

    return spans
