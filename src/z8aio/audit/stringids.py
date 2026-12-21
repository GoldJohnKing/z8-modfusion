"""3137 撞车处理：全触点枚举、空闲 id 判定、id 迁移、新 id 的构建期审计。

背景（设计文档决策 7 硬要求）：spaf 标题消息 id 0xC41（=3137）与
NFP v0.5.1 首个新增字符串 id 3137 相撞（r31 整合实机翻车同款）。
本模块枚举 3137 在 spaf 数据里的全部触点（cmp 立即数、字面量、
span 数据字），判定空闲目标 id，做编码感知的迁移，并在合成镜像上
审计新 id。
"""

from __future__ import annotations

from dataclasses import dataclass

import capstone
import numpy as np

from ..harvest.spaf import SpafLayer, UnitPlacement
from ..writeset import Write

VA_BASE = 0x40160000

# id 区间声明（语义级，非值出现）。每个区间都是半开的 [起, 止)。
# 历史来源与保守约束（r17 底座时期 core-overlay menu.c L946/L950，当时编译地址为
# 0x401CD49C/0x401CD4DC 的 sub+cmp；r31 起底座已移除全部 EL0 .wlm 模块页，z8-extended 底座相同）：
# 固定串 [0xC52,0xC6C)（26 个 id，源码 TEXT 到 TEXT+25），管理页 [0xC6C,0xCB6)。
#   r17 0x401CD414：subs w23,w21,#0xcb6 → 其上是模块页，每页 76 个 id，页号 = 模块槽位
#                    （r17 0x401CD43C 起的 umull 除以 76；0x401CD474 的 msub 求页内序号）。
#   r17 0x401CD578：序号 > 0x49(73) 的分支里只有 0x4a(74) 取模块名，序号 75 直接走
#                    空串出口。界面侧会请求的最大序号是 74（Apps 条目），无表达式请求 75。
# 决策 D24（设计 v11）：字符串 id 保留模块页规则和 spaf 的 0xFAD。规则的来历是 r17 时期卡上模块的
# 结构，在 z8-extended 底座上只作保守约束。
# z8-extended 底座在 0x4032E130 改挂它自己的文本处理器 live_ui_menu_text（0x401EE070），处理
# 0x1F40..0x1F4A 与 0x1F50..0x1F6F 两个区间。区间从 0x401EE08C、0x401EE098、0x401EE0B0、
# 0x401EE0B8 四个指令字的立即数解码（z8ext_facts.text_handler_ranges）；未命中时跳 0x401FDD80
# 重放首指令，回到原厂 0x4032E134。Z8EXT_ID_CLAIMS 声明这两个区间，与 r31 起、r32 沿用的
# R31_ID_CLAIMS 相同。两个常量分开：底座升级后 z8-extended 的区间变了，r31 的保守约束仍然有效。
# SPAF core_lite.bin 重定位后在 0x44F714E0（尾部页 A 起始 + 0x4E0）仍保留对 0xC40 的空串拦截
# （原厂与 NFP 中 0xC40 均为占位哨兵，建档记录用于防止后续误用）。
# NFP v0.5.2 去掉 About 之后，字符串 id 是 3137..3262（0xC41..0xCBE），3263（0xCBF）是结束项
# （refs/z8-extended/compat/nfp/apply_nfp.py 里定义 STRING_ENTRIES 的一行，见
# z8ext_facts.nfp_string_range）。NFP_ID_CLAIMS 是 [0xC41, 0xCC0)，结束项也算在内。
FENESTRA_FIXED_ID_CLAIMS = [(0xC52, 0xC6C), (0xC6C, 0xCB6)]
FENESTRA_MODULE_TEXT_BASE = 0xCB6
FENESTRA_MODULE_TEXT_STRIDE = 76
NFP_ID_CLAIMS = [(0xC41, 0xCC0)]
Z8EXT_ID_CLAIMS = ((0x1F40, 0x1F4B), (0x1F50, 0x1F70))
R31_ID_CLAIMS = [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]
FIXED_ID_CLAIMS = NFP_ID_CLAIMS + FENESTRA_FIXED_ID_CLAIMS  # 任何新 id 都不得落入
ID_MAX = 0xFFF  # spaf 分类器与 card-wav 桩的比较指令只用 12 位立即数
CARDWAV_UNIT_OFF = 0x4E0C000  # CardWAV 代码单元文件偏移起点（VA 0x44F6C000）
R31_CLASS_TABLE_LO = 0x1F40
R31_CLASS_TABLE_HI = 0x1F70
MODULE_SLOT_NEVER_REQUESTED = 75
CARDWAV_MIN_MODULE_PAGE = 10  # card-wav 的 21 个 id 须整段落在第 10 页或以上

IMM12_MASK = 0x003FFC00  # bits [21:10]


def module_slot_id(page: int, slot: int) -> int:
    return FENESTRA_MODULE_TEXT_BASE + page * FENESTRA_MODULE_TEXT_STRIDE + slot


@dataclass(frozen=True)
class TouchPoint:
    where: str  # core/arena/spans/hooks/patches
    offset: int  # 绝对文件偏移
    va: int
    encoding: str  # cmp-imm12 | word32
    context: bytes  # 前 4 后 8 字节


def _word32_positions(data: bytes, value: int) -> list[int]:
    if len(data) < 4:
        return []
    a = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 3
    v = (
        a[0:n].astype(np.uint32)
        | (a[1 : n + 1].astype(np.uint32) << 8)
        | (a[2 : n + 2].astype(np.uint32) << 16)
        | (a[3 : n + 3].astype(np.uint32) << 24)
    )
    return [int(i) for i in np.nonzero(v == value)[0]]


_MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)

# id 触点的 imm12 编码族：比较类指令（cmp = subs rd,zr）。id 门以比较
# 形态出现；add/mov 族立即数是常量拼装（实测 0x40F3F6C4 的
# add w0,w8,#0xc41 = 0x06001100+0xC41 低位，邻位 0xC3F..0xC42 连续），
# 不属触点。
_CMP_FAMILY = ("cmp", "subs", "cmn")


def _imm12_positions(data: bytes, base_va: int, value: int) -> list[int]:
    """cmp 族指令的 imm12 立即数等于 value 的（数据内偏移）。

    逐 4 字节尝试解码并跳过不可解字（线性反汇编遇字面量池即中止，
    会漏掉后面的比较——Task 10 已修过同款毛病，此处同修）。
    """
    out: list[int] = []
    for i in range(0, len(data) - 3, 4):
        for ins in _MD.disasm(data[i : i + 4], base_va + i):
            if (
                ins.address == base_va + i
                and ins.size == 4
                and ins.mnemonic in _CMP_FAMILY
                and "#" in ins.op_str
            ):
                for token in ins.op_str.split(","):
                    token = token.strip()
                    if token.startswith("#"):
                        try:
                            imm = int(token[1:], 0)
                        except ValueError:
                            continue
                        if imm == value:
                            out.append(i)
                        break
            break
    return out


def enumerate_id_touchpoints(spaf: SpafLayer, target_id: int = 3137) -> list[TouchPoint]:
    """枚举 target_id 在 spaf 数据里的全部触点。"""
    tps: list[TouchPoint] = []

    for unit_name in ("core", "arena"):
        unit: UnitPlacement = spaf.units[unit_name]
        data = unit.data
        for off in _word32_positions(data, target_id):
            tps.append(
                TouchPoint(
                    where=unit_name,
                    offset=unit.file_offset + off,
                    va=unit.va + off,
                    encoding="word32",
                    context=data[max(0, off - 4) : off + 12],
                )
            )
        for off in _imm12_positions(data, unit.va, target_id):
            tps.append(
                TouchPoint(
                    where=unit_name,
                    offset=unit.file_offset + off,
                    va=unit.va + off,
                    encoding="cmp-imm12",
                    context=data[max(0, off - 4) : off + 12],
                )
            )

    for group in ("spans", "hooks", "patches"):
        for w in getattr(spaf, group):
            for off in _word32_positions(w.new, target_id):
                tps.append(
                    TouchPoint(
                        where=group,
                        offset=w.offset + off,
                        va=VA_BASE + w.offset + off,
                        encoding="word32",
                        context=w.new[max(0, off - 4) : off + 12],
                    )
                )
            # AF blob 等 span 内嵌代码：cmp 族 imm12 触点（终审补全：
            # 换串桩/区间检查旁路桩落在 41,680 B 的 blob 里）
            for off in _imm12_positions(w.new, VA_BASE + w.offset, target_id):
                tps.append(
                    TouchPoint(
                        where=group,
                        offset=w.offset + off,
                        va=VA_BASE + w.offset + off,
                        encoding="cmp-imm12",
                        context=w.new[max(0, off - 4) : off + 12],
                    )
                )

    return sorted(set(tps), key=lambda t: (t.where, t.offset))


def choose_free_id(base_main: bytes, others: dict[str, bytes]) -> int:
    """选 spaf 标题 id。

    规则（2026-12-10 独立评审后改定）：
    1. 落在 fenestra 模块页里界面从不请求的页内序号 75；
    2. 不超过 0xFFF（spaf 分类器与 card-wav 桩用 12 位立即数）；
    3. 4 字节出现位置在底座与各参照镜像中与原厂完全一致（零新增、零改动）；
    4. 取满足前三条的最高 id。
    """
    stock = others.get("stock")
    if stock is None:
        raise ValueError("others must contain 'stock' for position comparison")

    def qualifies(val: int) -> bool:
        if (
            any(clo <= val < chi for clo, chi in R31_ID_CLAIMS)
            or val > ID_MAX
            or any(clo <= val < chi for clo, chi in FIXED_ID_CLAIMS)
        ):
            return False
        return same_positions(base_main, val, stock) and all(
            same_positions(img, val, stock) for img in others.values()
        )

    for page in range((ID_MAX - FENESTRA_MODULE_TEXT_BASE) // FENESTRA_MODULE_TEXT_STRIDE, -1, -1):
        cand = module_slot_id(page, MODULE_SLOT_NEVER_REQUESTED)
        if cand > ID_MAX:
            continue
        if qualifies(cand):
            return cand
    raise RuntimeError("no free id on module slot 75")


def _word32_positions_in(img: bytes, val: int) -> set[int]:
    return set(_word32_positions(img, val))


def same_positions(img: bytes, val: int, stock: bytes) -> bool:
    """img 里 val 的 4 字节出现位置与原厂完全一致。"""
    return _word32_positions_in(img, val) == _word32_positions_in(stock, val)


def assert_new_ids(
    image: bytes | bytearray,
    spaf_id: int,
    cardwav_ids: range,
    class_table_off: int,
    expected_cardwav_count: int | None = None,
) -> None:
    """合成镜像上的新 id 审计（构建期强制；任何一条不符即构建失败）。

    - 每个 id 非负、不落在 z8-extended 与 r31 的保留区间（Z8EXT_ID_CLAIMS、R31_ID_CLAIMS）、
      不超过 0xFFF，且不落在 NFP 与 fenestra 固定串、管理页区间内；
    - 合成镜像在分类表副本（card-wav 追加区，class_table_off 起）加 id 处的字节是 0；
    - 分类表零区边界：class_table_off 非负且 class_table_off + 0x1F70 不越入 CardWAV
      代码单元（0x4E0C000），且 [class_table_off + 0x1F40 : class_table_off + 0x1F70] 全零；
    - spaf 的 id 落在非负模块页的序号 75，且不在 card-wav 的区间内；
    - card-wav 的 id 连续、整段落在同一模块页且页号不小于 CARDWAV_MIN_MODULE_PAGE；
      传入 expected_cardwav_count 时同时要求数量精确相等。
    """
    if class_table_off < 0:
        raise RuntimeError(f"class_table_off {class_table_off:#x} must be non-negative")
    ids = list(cardwav_ids)
    if not ids or ids != list(range(ids[0], ids[0] + len(ids))):
        raise RuntimeError(f"card-wav ids are not a contiguous range: {[hex(i) for i in ids]}")
    if class_table_off + R31_CLASS_TABLE_HI > CARDWAV_UNIT_OFF:
        raise RuntimeError(
            f"r31 class table end {hex(class_table_off + R31_CLASS_TABLE_HI)} "
            f"exceeds card-wav unit start {hex(CARDWAV_UNIT_OFF)}"
        )
    if len(image) < class_table_off + R31_CLASS_TABLE_HI:
        raise RuntimeError(
            f"image length {hex(len(image))} is shorter than r31 class table end "
            f"{hex(class_table_off + R31_CLASS_TABLE_HI)}"
        )
    for v in [spaf_id, *ids]:
        if v < 0:
            raise RuntimeError(f"id {v:#x} must be non-negative")
        # 必须在 v > ID_MAX（0xFFF）之前检查两个保留区间，避免不可达分支
        if any(clo <= v < chi for clo, chi in R31_ID_CLAIMS):
            raise RuntimeError(f"id {v:#x} falls inside an r31 reserved string ID range")
        if any(clo <= v < chi for clo, chi in Z8EXT_ID_CLAIMS):
            raise RuntimeError(
                f"id {v:#x} falls inside a z8-extended reserved string ID range"
            )
        if v > ID_MAX:
            raise RuntimeError(f"id {v:#x} exceeds the 12-bit immediate limit (12-bit compare)")
        in_nfp = any(clo <= v < chi for clo, chi in NFP_ID_CLAIMS)
        in_fen = any(clo <= v < chi for clo, chi in FENESTRA_FIXED_ID_CLAIMS)
        if in_nfp and in_fen:
            raise RuntimeError(
                f"id {v:#x} falls inside an NFP and fenestra fixed/management range"
            )
        if in_nfp:
            raise RuntimeError(f"id {v:#x} falls inside an NFP string ID range")
        if in_fen:
            raise RuntimeError(f"id {v:#x} falls inside a fenestra fixed/management range")
        if image[class_table_off + v] != 0:
            raise RuntimeError(
                f"class byte for id {v:#x} is {image[class_table_off + v]:#x}, not 0 "
                f"(class table copy at {hex(class_table_off)})"
            )
    r31_slice = image[
        class_table_off + R31_CLASS_TABLE_LO : class_table_off + R31_CLASS_TABLE_HI
    ]
    if any(r31_slice):
        bad_idx = next(i for i, b in enumerate(r31_slice) if b != 0)
        bad_id = R31_CLASS_TABLE_LO + bad_idx
        raise RuntimeError(
            f"r31 class table zero-zone polluted at id {bad_id:#x} "
            f"(offset {hex(class_table_off + bad_id)}, byte {r31_slice[bad_idx]:#x})"
        )
    page, slot = divmod(spaf_id - FENESTRA_MODULE_TEXT_BASE, FENESTRA_MODULE_TEXT_STRIDE)
    if page < 0 or slot != MODULE_SLOT_NEVER_REQUESTED:
        raise RuntimeError(
            f"spaf id {spaf_id:#x} is module page {page} slot {slot}; "
            f"only non-negative module page slot {MODULE_SLOT_NEVER_REQUESTED} is never requested by the UI"
        )
    if spaf_id in ids:
        raise RuntimeError(f"spaf id {spaf_id:#x} lies inside the card-wav id range")
    cw_pages = {(v - FENESTRA_MODULE_TEXT_BASE) // FENESTRA_MODULE_TEXT_STRIDE for v in ids}
    if len(cw_pages) != 1:
        raise RuntimeError(f"card-wav ids {ids[0]:#x}..{ids[-1]:#x} span module pages {sorted(cw_pages)}")
    (cw_page,) = cw_pages
    if cw_page < CARDWAV_MIN_MODULE_PAGE:
        raise RuntimeError(
            f"card-wav ids sit on module page {cw_page}; page must be >= {CARDWAV_MIN_MODULE_PAGE}"
        )
    if expected_cardwav_count is not None and len(ids) != expected_cardwav_count:
        raise RuntimeError(
            f"expected {expected_cardwav_count} card-wav ids, got {len(ids)}"
        )


def migrate_id(
    spaf: SpafLayer, old: int, new: int, touchpoints: list[TouchPoint]
) -> SpafLayer:
    """编码感知的 id 迁移：word32 整字替换；cmp-imm12 重写指令 imm12 位域。"""
    import copy

    if not (0 <= new <= 0xFFF):
        raise ValueError("new id must fit 12-bit imm12")

    layer = copy.deepcopy(spaf)

    def rewrite_bytes(data: bytearray, unit_off: int, tp: TouchPoint) -> None:
        i = tp.offset - unit_off
        if tp.encoding == "word32":
            cur = int.from_bytes(data[i : i + 4], "little")
            if cur != old:
                raise RuntimeError(f"word32 touchpoint value mismatch @ {hex(tp.offset)}")
            data[i : i + 4] = new.to_bytes(4, "little")
        else:
            word = int.from_bytes(data[i : i + 4], "little")
            imm = (word >> 10) & 0xFFF
            if imm != old:
                raise RuntimeError(f"imm12 touchpoint mismatch @ {hex(tp.offset)}")
            word = (word & ~IMM12_MASK) | (new << 10)
            data[i : i + 4] = word.to_bytes(4, "little")

    def rewrite_write(w: Write, tp: TouchPoint) -> Write:
        i = tp.offset - w.offset
        blob = bytearray(w.new)
        cur = int.from_bytes(blob[i : i + 4], "little")
        if tp.encoding == "cmp-imm12":
            # span 内嵌代码的 cmp 族触点：重写 imm12 位域
            imm = (cur >> 10) & 0xFFF
            if imm != old:
                raise RuntimeError(f"span cmp-imm12 mismatch @ {hex(tp.offset)}")
            cur = (cur & ~IMM12_MASK) | (new << 10)
        else:
            if cur != old:
                raise RuntimeError(f"span touchpoint mismatch @ {hex(tp.offset)}")
            cur = new
        blob[i : i + 4] = cur.to_bytes(4, "little")
        return Write(w.offset, w.old, bytes(blob), w.owner, w.tag)

    # 单元
    for unit_name in ("core", "arena"):
        unit = layer.units[unit_name]
        data = bytearray(unit.data)
        for tp in touchpoints:
            if tp.where == unit_name:
                rewrite_bytes(data, unit.file_offset, tp)
        layer.units[unit_name] = UnitPlacement(unit.name, unit.file_offset, unit.va, bytes(data))

    # spans / hooks / patches
    for group in ("spans", "hooks", "patches"):
        writes = getattr(layer, group)
        for idx, w in enumerate(writes):
            hits = [tp for tp in touchpoints if tp.where == group and w.offset <= tp.offset < w.end]
            if not hits:
                continue
            ww = w
            for tp in hits:
                ww = rewrite_write(ww, tp)
            writes[idx] = ww

    return layer
