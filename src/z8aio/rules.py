"""对账表与规则引擎：构建期冲突覆盖与单写者断言的机械防线。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .writeset import Write

R1_IDEMPOTENT = "R1"  # 双方写同值，写一次
R2_CHAIN = "R2"  # 链式钩子（多方共用挂载点成链）
R3_COMPOSED = "R3"  # 数值语义合成（加法、超集）
R4_SINGLE_WRITER = "R4"  # 单写者（我方终写，上游写跳过）
R5_REBUILD = "R5"  # 结构重建合成（行表/字符串表）
R6_RELOCATE = "R6"  # 换窗/重编码/id 迁移类数据变换
R7_SEMANTIC = "R7"  # 功能级语义取舍（人工决策记录）

VALID_RULES = {R1_IDEMPOTENT, R2_CHAIN, R3_COMPOSED, R4_SINGLE_WRITER, R5_REBUILD, R6_RELOCATE, R7_SEMANTIC}

VA_BASE = 0x40160000

# 身份六处（R4 白名单）：版本指令族（12 字节 = 3 条指令）、运行时身份（9 字节）、
# 尾身份（9 字节）、Build ID（4 字节）、CRC16 邻域（4 字节）、末尾横幅（13 字节）。
# 底座在版本指令族、运行时身份、尾身份和横幅写过它自己的身份，identity.py 终写覆盖，
# 所以这些字节有两个写者。模块名与包尾 CRC16 在封包层（envelope 管辖，不在 MAIN）。
IDENTITY_SITES = [
    ("0x410129FC", 12),  # public version 指令族（VA 0x410129FC = 文件 0xEB29FC）
    ("0x4164AA90", 9),  # identity_runtime（文件 0x14EAA90）
    ("0x44F64954", 9),  # identity_trailer（文件 0x4E04954）
    ("0x401FE060", 4),  # Build ID（文件 0x9E060，identity.py 终写）
    ("0x410129D0", 4),  # CRC16 邻域（文件 0xEB29D0，重封器管辖）
    ("0x44F64950", 13),  # 末尾横幅（原厂长度 MAIN 的末 13 字节，identity.py 终写）
]


class UncoveredConflict(RuntimeError):
    """交点无处置记录或被多条记录重复处置。"""


class SingleWriterError(RuntimeError):
    """某字节出现多写者且不在 R4 白名单。"""


@dataclass(frozen=True)
class Entry:
    site: str  # "va:0x4032E130" | "range:0x401A0000-0x401E6000" | "id:3137"
    parties: list[str]
    rule: str
    action: str


def parse_site(site: str) -> tuple[int, int] | str:
    """va:/range: 键转文件偏移区间；id: 键原样返回标签。"""
    if site.startswith("va:"):
        va = int(site[3:], 16)
        if va < VA_BASE:
            raise ValueError(f"site VA below VA_BASE ({hex(VA_BASE)}): {site}")
        return (va - VA_BASE, va - VA_BASE + 4)
    if site.startswith("range:"):
        parts = site[6:].split("-")
        if len(parts) != 2:
            raise ValueError(f"bad range site key: {site}")
        lo, hi = int(parts[0], 16), int(parts[1], 16)
        if not (VA_BASE <= lo < hi):
            raise ValueError(f"invalid range site bounds (require VA_BASE <= lo < hi): {site}")
        return (lo - VA_BASE, hi - VA_BASE)
    if site.startswith("id:"):
        return site
    raise ValueError(f"bad site key: {site}")


def load_rules(path: Path) -> list[Entry]:
    data = json.loads(Path(path).read_text())
    if not data.get("schema", "").startswith("z8aio-reconciliation/"):
        raise ValueError(f"unknown reconciliation schema: {data.get('schema')}")
    out = []
    for e in data["entries"]:
        entry = Entry(
            site=e["site"],
            parties=e["parties"],
            rule=e["rule"],
            action=e["action"],
        )
        if entry.rule not in VALID_RULES:
            raise ValueError(f"invalid rule {entry.rule} at {entry.site}")
        parse_site(entry.site)  # 键格式校验
        out.append(entry)
    return out


def conflict_intervals(conflicts: dict[tuple[str, str], list[tuple[Write, Write]]]) -> list[tuple[int, int]]:
    """成对冲突 → 交叠区间清单。"""
    out: list[tuple[int, int]] = []
    for pairs in conflicts.values():
        for x, y in pairs:
            lo, hi = max(x.start, y.start), min(x.end, y.end)
            if lo < hi:
                out.append((lo, hi))
    return out


def conflict_spans(
    conflicts: dict[tuple[str, str], list[tuple[Write, Write]]]
) -> list[tuple[int, int, str, str]]:
    """成对冲突 → 携带冲突双方 owner 的交叠区间清单 (lo, hi, a, b)。"""
    out: list[tuple[int, int, str, str]] = []
    for (a, b), pairs in conflicts.items():
        for x, y in pairs:
            lo, hi = max(x.start, y.start), min(x.end, y.end)
            if lo < hi:
                out.append((lo, hi, a, b))
    return out


def assert_coverage(
    entries: list[Entry],
    conflict_intervals: Sequence[tuple[int, int] | tuple[int, int, str, str]],
) -> None:
    """每个交叠区间必须被恰好一条 Entry 覆盖（va/range 键）；4 元组同时核验 parties。"""
    spans = []
    for e in entries:
        parsed = parse_site(e.site)
        if isinstance(parsed, tuple):
            spans.append((parsed, e))
    for item in conflict_intervals:
        if len(item) == 2:
            lo, hi = item
            parties_pair: tuple[str, str] | None = None
        elif len(item) == 4:
            lo, hi, a, b = item
            parties_pair = (a, b)
        else:
            raise ValueError(f"conflict item must be 2-tuple or 4-tuple, got len={len(item)}")
        hits = [e for (s, t), e in spans if s <= lo and hi <= t]
        if len(hits) != 1:
            kind = "no" if not hits else f"{len(hits)} duplicate"
            raise UncoveredConflict(
                f"{kind} reconciliation entry for conflict at {hex(VA_BASE + lo)}..{hex(VA_BASE + hi)}"
            )
        if parties_pair is not None:
            hit = hits[0]
            a, b = parties_pair
            if a not in hit.parties or b not in hit.parties:
                raise UncoveredConflict(
                    f"reconciliation entry {hit.site} covers {hex(VA_BASE + lo)}..{hex(VA_BASE + hi)} "
                    f"with parties {hit.parties}, missing conflict pair ({a}, {b})"
                )


def identity_whitelist() -> list[tuple[int, int]]:
    out = []
    for va_s, n in IDENTITY_SITES:
        va = int(va_s, 16)
        out.append((va - VA_BASE, va - VA_BASE + n))
    return out


def assert_single_writer(
    byte_owners: dict[int, set[str]], whitelist: list[tuple[int, int]] | None = None
) -> None:
    """每字节归属唯一；R4 身份白名单内允许多写者（终写唯一）。"""
    if whitelist is None:
        whitelist = identity_whitelist()
    for off, owners in byte_owners.items():
        if len(owners) > 1:
            if any(lo <= off < hi for lo, hi in whitelist):
                continue
            raise SingleWriterError(
                f"byte {hex(off)} (VA {hex(VA_BASE + off)}) has multiple writers: {sorted(owners)}"
            )
