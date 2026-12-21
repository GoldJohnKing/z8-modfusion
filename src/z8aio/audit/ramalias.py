"""RAM 别名普查（设计文档 P2 第 3 项）。

事实：原厂 MAIN 里文件偏移 [INIT_DATA_OFF, INIT_DATA_END) 的初始化数据段在启动时拷进
RAM [INIT_DATA_VA, ...)，之后固件只访问 RAM 那一份。同一个单元因此有两种写法：按
ROM 偏移改它的初值，或按 RAM 地址在运行期引用它。三个上游工具用的是同一组常量
（NFP z8patch/image.py 的 DATA_OFF/DATA_END/DATA_VA、card-wav builder 的 off()、
fenestra 伴生仓 z8_c10_image.py）。本仓库收取的写入集一律是文件偏移，字节级求交已经
按偏移做过；本模块补的是三件事：

1. 列出各层落在别名窗口内的写入，并给出对应的 RAM 地址；
2. 整合项目自有的代码（spaf 单元、各层跳板、card-wav 追加单元）不得落在窗口内：
   落进去就只是「启动时被拷进 RAM 的数据」，不会留在代码映射里；
3. 终版镜像里指向窗口内单元的引用（8 字节字面量与 movz/movk 组出的常数），按引用方
   归属；报出「一方引用、另一方改写了该单元初值」的交叉项，供人工判断；
4. 放行写入（裁定 R40）：整条写入落在一条对账条目（va: 或 range:）的区间内，而且写入的一方
   是该条目的当事方时，它是对账表登记过的设计内写入（例如可执行映射记录）。普查把它单列在
   sanctioned 里，不计入窗口字节，也不把它当作改写单元初值的写者，所以不产生交叉项。写入的一方
   不在条目的当事方里时不放行，照常计入窗口字节。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from ..rules import Entry, parse_site
from ..writeset import Write, WriteSet
from .pointers import _movz_movk_values, _u64_candidates, merged_runs

DIFF_BLOCK = 64  # diff_images 的切块上限：同一次差分切出的相邻写入间隔不超过它

INIT_DATA_OFF = 0x4B13000
INIT_DATA_END = 0x4DC0000
INIT_DATA_VA = 0xA02808000


def ram_va(file_off: int) -> int:
    if not INIT_DATA_OFF <= file_off < INIT_DATA_END:
        raise ValueError(f"file offset {file_off:#x} is outside the init-data alias window")
    return INIT_DATA_VA + file_off - INIT_DATA_OFF


def file_off(ram_va_: int) -> int:
    if not INIT_DATA_VA <= ram_va_ < INIT_DATA_VA + INIT_DATA_END - INIT_DATA_OFF:
        raise ValueError(f"RAM address {ram_va_:#x} is outside the init-data alias window")
    return INIT_DATA_OFF + ram_va_ - INIT_DATA_VA


def _window_ranges(writes: list[Write]) -> list[tuple[int, int]]:
    """写入与别名窗口相交的部分，归并成互不相邻的区间。"""
    clipped = sorted((max(w.start, INIT_DATA_OFF), min(w.end, INIT_DATA_END)) for w in writes if w.start < INIT_DATA_END and w.end > INIT_DATA_OFF)
    out: list[list[int]] = []
    for s, e in clipped:
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [(s, e) for s, e in out]


def _window_refs(image: bytes | bytearray, writes: list[Write]) -> set[int]:
    """写入方在镜像里指向别名窗口内单元的 RAM 地址（字面量与 movz/movk）。

    差分只含改动的字节：一个 8 字节指针若只变了几字节，其余字节留在段内的
    「未改动」位置上，所以引用要从镜像里按段取字节来认，不能只看写入的新值。
    段由 merged_runs 按 DIFF_BLOCK 的间隔拼出。
    """
    lo, hi = INIT_DATA_VA, INIT_DATA_VA + INIT_DATA_END - INIT_DATA_OFF
    out: set[int] = set()
    for start, end, _ in merged_runs(writes, DIFF_BLOCK):
        data = bytes(image[start:end])
        out.update(int(v) for _, v in _u64_candidates(data, lo, hi).tolist())
        if start % 4 == 0:  # 指令解码要求 4 字节对齐
            out.update(_movz_movk_values(data, lo, hi))
    return out


@dataclass(frozen=True)
class AliasCrossRef:
    owner: str  # 引用方
    ram_va: int  # 被引用的 RAM 地址
    file_off: int  # 对应的文件偏移（该单元的初值所在）
    writers: tuple[str, ...]  # 改写了该单元初值的其他层


def entry_ranges(entries: Sequence[Entry] | None) -> list[tuple[int, int, list[str]]]:
    """对账表里有字节区间的条目（va:、range:）转成 (文件偏移下界, 上界, 当事方)；id: 条目没有区间。"""
    out: list[tuple[int, int, list[str]]] = []
    for e in entries or ():
        parsed = parse_site(e.site)
        if isinstance(parsed, tuple):
            out.append((parsed[0], parsed[1], list(e.parties)))
    return out


def _sanctioned(w: Write, owner: str, ranges: list[tuple[int, int, list[str]]]) -> bool:
    """整条写入 [w.start, w.end) 落在某一个区间的内部（含边界），且 owner 是该条目的当事方时为真。"""
    return any(
        lo <= w.start and w.end <= hi and owner in parties for lo, hi, parties in ranges
    )


@dataclass
class AliasCensus:
    window_writes: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    references: dict[str, int] = field(default_factory=dict)  # 各层指向窗口内单元的引用个数
    cross_refs: list[AliasCrossRef] = field(default_factory=list)
    sanctioned: dict[str, list[tuple[int, int]]] = field(default_factory=dict)  # 放行写入与窗口相交的部分

    @property
    def window_bytes(self) -> dict[str, int]:
        return {o: sum(e - s for s, e in rs) for o, rs in self.window_writes.items()}


def ram_alias_census(
    image: bytes | bytearray,
    layers: dict[str, WriteSet | list[Write]],
    entries: Sequence[Entry] | None = None,
) -> AliasCensus:
    """对终版镜像做别名普查。layers 是各层实际落地的写入（owner → 写入集）。

    entries 是对账表的条目。整条写入落在一条条目区间内、且 owner 是该条目当事方的写入是放行
    写入（裁定 R40）：它与窗口相交的部分记进 census.sanctioned，不记进 window_writes，也不算
    改写单元初值的写者。不给 entries 时没有写入被放行。"""
    if len(image) < INIT_DATA_END:
        raise RuntimeError(
            f"image is shorter ({len(image):#x}) than the init-data alias window end {INIT_DATA_END:#x}"
        )
    ranges = entry_ranges(entries)
    writes_of = {o: (ws.writes if isinstance(ws, WriteSet) else list(ws)) for o, ws in layers.items()}
    census = AliasCensus()
    cell_writers: dict[int, set[str]] = {}
    for owner, ws in writes_of.items():
        allowed: list[Write] = []
        plain: list[Write] = []
        for w in ws:
            (allowed if _sanctioned(w, owner, ranges) else plain).append(w)
        census.window_writes[owner] = _window_ranges(plain)
        in_window = _window_ranges(allowed)
        if in_window:
            census.sanctioned[owner] = in_window
        for s, e in census.window_writes[owner]:
            for off in range(s, e):
                cell_writers.setdefault(off, set()).add(owner)
    for owner, ws in writes_of.items():
        refs = _window_refs(image, ws)
        census.references[owner] = len(refs)
        for v in sorted(refs):
            off = file_off(v)
            others: set[str] = set()
            for d in range(8):
                others |= cell_writers.get(off + d, set())
            others.discard(owner)
            if others:
                census.cross_refs.append(AliasCrossRef(owner, v, off, tuple(sorted(others))))
    return census


def assert_no_alias_placement(ranges: list[tuple[int, int]]) -> None:
    """整合项目自有的代码与跳板不得落在别名窗口内。"""
    for s, e in ranges:
        if s < INIT_DATA_END and e > INIT_DATA_OFF:
            raise RuntimeError(
                f"integration code range [{s:#x},{e:#x}) lies inside the init-data alias window "
                f"[{INIT_DATA_OFF:#x},{INIT_DATA_END:#x}) (RAM {INIT_DATA_VA:#x}): it would be "
                "copied into RAM as data instead of staying executable code"
            )
