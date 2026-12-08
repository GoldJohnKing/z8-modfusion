"""写入集模型：位点 + 前像 + 后像 + 归属，以及图像差分与区间求交。

约定：
- Write 一律等长替换（old/new 同长，MAIN 内就地编辑）；唯一例外是 old 为空的
  追加型写入（MAIN 之后的追加区），只允许出现在镜像尾部（append-only）。
- owner 是层归属字符串（fenestra/spaf/cardwav/nfp/z8aio/*），tag 是上游数据里
  的名字或用途，供审计与对账表引用。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator


@dataclass(frozen=True)
class Write:
    offset: int
    old: bytes
    new: bytes
    owner: str
    tag: str

    @property
    def end(self) -> int:
        return self.offset + max(len(self.old), len(self.new))

    @property
    def start(self) -> int:
        return self.offset


class PreimageError(RuntimeError):
    """apply 时前像不符。消息含位点（十六进制）。"""


@dataclass
class WriteSet:
    writes: list[Write]

    def __post_init__(self) -> None:
        ws = sorted(self.writes, key=lambda w: (w.offset, w.end))
        prev: Write | None = None
        for w in ws:
            if w.old and len(w.old) != len(w.new):
                raise ValueError(
                    f"non-append write must be equal-length: {w.owner} {w.tag} @ {hex(w.offset)}"
                )
            if prev is not None and w.start < prev.end:
                raise ValueError(
                    f"overlapping writes in one set: "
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
                img[w.offset : w.offset] = w.new
                continue
            cur = bytes(img[w.offset : w.offset + len(w.old)])
            if cur != w.old:
                raise PreimageError(
                    f"preimage mismatch at {hex(w.offset)} "
                    f"({w.owner}/{w.tag}): expected {w.old.hex()[:32]}… got {cur.hex()[:32]}…"
                )
            img[w.offset : w.offset + len(w.new)] = w.new


def diff_images(old: bytes, new: bytes, owner: str, max_block: int = 64) -> WriteSet:
    """把 old→new 的差异切成写入集。

    差异按连续区间归并；长区间在 64 字节整数倍边界切块（每块最大 64 B）。
    old/new 取实值，tag 记区间与序号。边界检测用 numpy（81 MB 图像秒级）。
    """
    if len(old) != len(new):
        raise ValueError("diff_images requires equal-length images")
    import numpy as np

    a = np.frombuffer(old, dtype=np.uint8)
    b = np.frombuffer(new, dtype=np.uint8)
    neq = a != b
    if not neq.any():
        return WriteSet([])
    # delta[i] = neq[i] - neq[i-1]（虚设 neq[-1]=0）：
    # delta==1 的 i 即 run 起点；delta==-1 的 i 即 run 终点（开区间）。
    delta = np.diff(neq.astype(np.int8), prepend=np.zeros(1, dtype=np.int8))
    starts = np.nonzero(delta == 1)[0].tolist()
    ends = np.nonzero(delta == -1)[0].tolist()
    if neq[-1]:
        ends.append(len(old))

    writes: list[Write] = []
    for s, e in zip(starts, ends):
        _emit_run(old, new, int(s), int(e), owner, writes, max_block)
    return WriteSet(writes)


def _emit_run(
    old: bytes, new: bytes, start: int, end: int, owner: str, out: list[Write], max_block: int
) -> None:
    pos = start
    idx = 0
    while pos < end:
        cut = min(((pos // max_block) + 1) * max_block, end)
        cut = min(cut, pos + max_block)
        out.append(
            Write(
                offset=pos,
                old=old[pos:cut],
                new=new[pos:cut],
                owner=owner,
                tag=f"diff[{hex(start)}..{hex(end)})#{idx}",
            )
        )
        pos = cut
        idx += 1


def intersect(a: WriteSet, b: WriteSet) -> list[tuple[Write, Write]]:
    """返回区间相交的写入对（a × b）。"""
    pairs: list[tuple[Write, Write]] = []
    for wa in a.writes:
        for wb in b.writes:
            if wa.start < wb.end and wb.start < wa.end:
                pairs.append((wa, wb))
    return pairs
