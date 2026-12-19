"""Low-level audited Write records, WriteProvenance, PreimageError, and image diffing."""

from __future__ import annotations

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


def diff_images(old: bytes, new: bytes, owner: str, max_block: int = 64) -> list[Write]:
    """Compute sorted non-overlapping Writes representing byte differences between equal-length images."""
    if len(old) != len(new):
        raise ValueError("diff_images requires equal-length images")
    import numpy as np

    a = np.frombuffer(old, dtype=np.uint8)
    b = np.frombuffer(new, dtype=np.uint8)
    neq = a != b
    if not neq.any():
        return []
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
    return writes
