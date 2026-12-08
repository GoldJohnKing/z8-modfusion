"""写入区间求交与占用图。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from ..writeset import Write, WriteSet


@dataclass(frozen=True)
class Region:
    start: int
    end: int
    owners: frozenset[str]


def occupancy_map(wses: dict[str, WriteSet | list[Write]]) -> list[Region]:
    """把各层写入区间归并为互不重叠的 Region（带 owner 集合）。"""
    events: list[tuple[int, int, str]] = []  # (pos, +1/-1, owner)
    for owner, ws in wses.items():
        writes = ws.writes if isinstance(ws, WriteSet) else ws
        for w in writes:
            events.append((w.start, 1, owner))
            events.append((w.end, -1, owner))
    if not events:
        return []
    positions = sorted({p for p, _, _ in events})
    active: set[str] = set()
    out: list[Region] = []
    ei = 0
    events.sort(key=lambda e: (e[0], -e[1]))
    for pos, nxt in zip(positions, positions[1:] + [positions[-1] + 1]):
        while ei < len(events) and events[ei][0] == pos:
            _, delta, owner = events[ei]
            if delta == 1:
                active.add(owner)
            else:
                active.discard(owner)
            ei += 1
        if active and nxt > pos:
            owners = frozenset(active)
            if out and out[-1].end == pos and out[-1].owners == owners:
                out[-1] = Region(out[-1].start, nxt, owners)
            else:
                out.append(Region(pos, nxt, owners))
    return out


def pairwise_conflicts(
    layers: dict[str, list[Write]],
) -> dict[tuple[str, str], list[tuple[Write, Write]]]:
    """逐对求区间相交的写入对（owner 名按字典序配对）。"""
    names = sorted(layers)
    out: dict[tuple[str, str], list[tuple[Write, Write]]] = {}
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            wa = sorted(layers[a], key=lambda w: w.start)
            wb = sorted(layers[b], key=lambda w: w.start)
            pairs: list[tuple[Write, Write]] = []
            ia = ib = 0
            while ia < len(wa) and ib < len(wb):
                x, y = wa[ia], wb[ib]
                if x.start < y.end and y.start < x.end:
                    pairs.append((x, y))
                if x.end <= y.end:
                    ia += 1
                else:
                    ib += 1
            if pairs:
                out[(a, b)] = pairs
    return out


def regions_of(regions: Iterable[Region], owner: str) -> list[Region]:
    return [r for r in regions if owner in r.owners]
