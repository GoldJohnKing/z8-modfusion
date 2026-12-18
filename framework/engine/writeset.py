"""Low-level WriteSet execution layer with full WriteProvenance (Spec 4.7 & 9.4)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class WriteProvenance:
    """Structured provenance binding a byte write to Feature, Modification, and Operation."""

    feature_id: str
    modification_id: str
    operation_id: str
    source_revision: str | None = None
    evidence_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature_id": self.feature_id,
            "modification_id": self.modification_id,
            "operation_id": self.operation_id,
            "source_revision": self.source_revision,
            "evidence_ids": list(self.evidence_ids),
        }


@dataclass(frozen=True)
class Write:
    """Low-level byte write produced by executing a resolved Modification Operation."""

    offset: int
    old: bytes
    new: bytes
    owner: str
    tag: str
    provenance: WriteProvenance | None = None

    @property
    def end(self) -> int:
        return self.offset + max(len(self.old), len(self.new))

    @property
    def start(self) -> int:
        return self.offset

    def to_dict(self) -> dict[str, Any]:
        return {
            "offset": hex(self.offset),
            "length": len(self.new),
            "old_hex": self.old.hex()[:64],
            "new_hex": self.new.hex()[:64],
            "owner": self.owner,
            "tag": self.tag,
            "provenance": self.provenance.to_dict() if self.provenance else None,
        }


class PreimageError(RuntimeError):
    """Raised when actual bytes at a write site do not match the declared preimage."""


@dataclass
class WriteSet:
    """Non-overlapping set of equal-length (or append-only) Writes with preimage checks."""

    writes: list[Write]

    def __post_init__(self) -> None:
        ws = sorted(self.writes, key=lambda w: (w.offset, w.end))
        prev: Write | None = None
        for w in ws:
            if w.old and len(w.old) != len(w.new):
                raise ValueError(
                    f"non-append write must be equal-length: {w.owner}/{w.tag} @ {hex(w.offset)}"
                )
            if prev is not None and w.start < prev.end:
                raise ValueError(
                    f"overlapping writes in one WriteSet: "
                    f"{prev.owner}/{prev.tag} @{hex(prev.start)} vs "
                    f"{w.owner}/{w.tag} @{hex(w.start)}"
                )
            prev = w
        self.writes = ws

    def __len__(self) -> int:
        return len(self.writes)

    def __iter__(self) -> Iterator[Write]:
        return iter(self.writes)

    def sites(self) -> list[tuple[int, int]]:
        return [(w.start, w.end) for w in self.writes]

    def apply(self, img: bytearray) -> None:
        for w in self.writes:
            if not w.old:
                if w.offset < len(img):
                    raise PreimageError(
                        f"append-only write inside image: {w.owner}/{w.tag} @ {hex(w.offset)}"
                    )
                if w.offset > len(img):
                    img.extend(b"\x00" * (w.offset - len(img)))
                img[w.offset : w.offset] = w.new
                continue
            cur = bytes(img[w.offset : w.offset + len(w.old)])
            if cur != w.old:
                raise PreimageError(
                    f"preimage mismatch at {hex(w.offset)} "
                    f"({w.owner}/{w.tag}): expected {w.old.hex()[:32]} got {cur.hex()[:32]}"
                )
            img[w.offset : w.offset + len(w.new)] = w.new


def diff_images(old: bytes, new: bytes, owner: str, max_block: int = 64) -> WriteSet:
    """Compute a WriteSet representing byte differences between equal-length images."""
    if len(old) != len(new):
        raise ValueError("diff_images requires equal-length images")
    import numpy as np

    a = np.frombuffer(old, dtype=np.uint8)
    b = np.frombuffer(new, dtype=np.uint8)
    neq = a != b
    if not neq.any():
        return WriteSet([])
    delta = np.diff(neq.astype(np.int8), prepend=np.zeros(1, dtype=np.int8))
    starts = np.nonzero(delta == 1)[0].tolist()
    ends = np.nonzero(delta == -1)[0].tolist()
    if neq[-1]:
        ends.append(len(old))

    writes: list[Write] = []
    for s, e in zip(starts, ends, strict=True):
        pos = int(s)
        end = int(e)
        idx = 0
        while pos < end:
            cut = min(((pos // max_block) + 1) * max_block, end, pos + max_block)
            writes.append(
                Write(
                    offset=pos,
                    old=old[pos:cut],
                    new=new[pos:cut],
                    owner=owner,
                    tag=f"diff[{hex(int(s))}..{hex(end)})#{idx}",
                )
            )
            pos = cut
            idx += 1
    return WriteSet(writes)


def intersect(a: WriteSet, b: WriteSet) -> list[tuple[Write, Write]]:
    """Return all overlapping write pairs between WriteSets `a` and `b`."""
    pairs: list[tuple[Write, Write]] = []
    for wa in a.writes:
        for wb in b.writes:
            if wa.start < wb.end and wb.start < wa.end:
                pairs.append((wa, wb))
    return pairs
