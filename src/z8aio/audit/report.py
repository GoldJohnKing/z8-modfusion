"""真实数据的交叉分析报告生成器（P2 产物）。"""

from __future__ import annotations

import struct
from pathlib import Path

from .. import fixtures, tail, z8ext_base
from ..harvest.cardwav import harvest_cardwav
from ..harvest.nfp import harvest_nfp
from ..harvest.spaf import harvest_spaf
from ..writeset import diff_images
from .intersect import occupancy_map, pairwise_conflicts
from .pointers import ds_audit, ds_mask_unit, pointer_census
from .windows import free_windows

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFLICT_DOC = REPO_ROOT / "docs" / "analysis" / "conflicts-z8ext-c471.md"
VA_BASE = 0x40160000
CHAIN_OFF = 0x4032E130 - VA_BASE


def decode_branch(word: int, pc: int) -> tuple[str, int] | None:
    """解码 b/bl 指令，返回 (mnemonic, 目标 VA)。非分支返回 None。"""
    op = (word >> 26) & 0x3F
    if op in (0x05, 0x25):  # b / bl
        imm = word & 0x03FFFFFF
        if imm & 0x02000000:
            imm -= 0x04000000
        return ("b" if op == 0x05 else "bl"), pc + imm * 4
    return None


def _spaf_flattened() -> tuple:
    layer = harvest_spaf()
    stock = fixtures.ensure_stock_main().read_bytes()
    img = bytearray(stock)
    layer.apply_to(img)
    ws = diff_images(stock, bytes(img), owner="spaf")
    return layer, ws


def _cardwav_writes() -> tuple:
    layer = harvest_cardwav()
    return layer, layer.in_main + layer.appended


def write_conflict_report(doc_path: Path = CONFLICT_DOC) -> Path:
    stock = fixtures.ensure_stock_main().read_bytes()
    base_main = z8ext_base.reproduce_z8ext_base().main.read_bytes()
    z8ext_ws = diff_images(stock, base_main, owner="z8ext")

    spaf_layer, spaf_ws = _spaf_flattened()
    _cardwav_layer, cardwav_writes = _cardwav_writes()
    nfp_layer = harvest_nfp()

    layers = {
        "z8ext": z8ext_ws.writes,
        "spaf": spaf_ws.writes,
        "cardwav": cardwav_writes,
        "nfp(参考)": nfp_layer.writes,
    }
    conflicts = pairwise_conflicts(layers)
    applied_occ = occupancy_map(
        {"z8ext": z8ext_ws, "spaf": spaf_ws, "cardwav": cardwav_writes}
    )

    # 链位点的实际字
    chain_lines = []
    for off, name in ((CHAIN_OFF, "0x4032E130"), (CHAIN_OFF + 4, "0x4032E134")):
        base_word = struct.unpack_from("<I", base_main, off)[0]
        stock_word = struct.unpack_from("<I", stock, off)[0]
        dec = decode_branch(base_word, VA_BASE + off)
        dec_str = f"{dec[0]} → {hex(dec[1])}" if dec else "非分支"
        chain_lines.append(
            f"| {name} | 原厂 `{stock_word:08x}` | z8-extended 底座 `{base_word:08x}`（{dec_str}） |"
        )

    # 占用图之外的候选窗口（钩子位取 spaf 全部钩子偏移；零区约束防砸活代码）。
    # compose() 不用它们选窗：spaf 单元的窗口是尾部四页，由 tail.spaf_window() 给出（设计 4.4）。
    spaf_hooks = [h.offset for h in spaf_layer.hooks]
    need = len(spaf_layer.units["core"].data) + len(spaf_layer.units["arena"].data) + 0x100
    wins = free_windows(applied_occ, need=need, hook_sites=spaf_hooks, base=base_main)
    window = tail.spaf_window()

    ptr_spaf = pointer_census(spaf_ws, {"z8ext": z8ext_ws})
    ptr_cw = pointer_census(cardwav_writes, {"z8ext": z8ext_ws, "spaf": spaf_ws})
    ds_conf = ds_audit(
        spaf_layer.ds_gaps, {"z8ext": z8ext_ws, "cardwav": cardwav_writes}, stock=stock
    )

    lines = [
        "# z8-extended 底座 × 三层交叉分析（设计 4.4，实测）",
        "",
        (
            "写入集：z8ext（z8-extended 底座对原厂的 diff）、spaf（v36-lite 扁平化，重组对拍上游全等）、"
            "card-wav（in_main + 追加区）、NFP v0.5.1（仅参考，不参与叠加）。"
        ),
        "",
        "## 一、成对比特级交点",
        "",
        "| 层对 | 交点写入对数 | 说明 |",
        "|---|---|---|",
    ]
    pair_notes = {
        ("cardwav", "z8ext"): "card-wav 就地编辑与底座冲突（BSS、0x4032E130 标签钩等）",
        ("cardwav", "nfp(参考)"): "参考对照，不叠加",
        ("nfp(参考)", "z8ext"): "NFP v0.5.2 已编进底座（设计 4.2）；参考层是 v0.5.1，差异只作对照",
        ("spaf", "z8ext"): "spaf 就地编辑与底座冲突（掩码族、钩子、单元区）",
        ("nfp(参考)", "spaf"): "参考对照，不叠加",
        ("cardwav", "spaf"): "两叠加层互交（0x4032E130 链等）",
    }
    for (a, b), pairs in sorted(conflicts.items()):
        note = pair_notes.get((a, b), "")
        lines.append(f"| {a} × {b} | {len(pairs)} | {note} |")
    for (a, b), note in pair_notes.items():
        if (a, b) not in conflicts:
            lines.append(f"| {a} × {b} | 0 | {note} |")

    lines += [
        "",
        "### 交点明细（各层对前 60 条）",
        "",
    ]
    for (a, b), pairs in sorted(conflicts.items()):
        lines.append(f"#### {a} × {b}（{len(pairs)} 对）")
        lines.append("")
        lines.append("| 本方 | 他方 | 本方新值 | 他方新值 |")
        lines.append("|---|---|---|---|")
        for x, y in pairs[:60]:
            lines.append(
                f"| `{hex(VA_BASE + x.start)}` {x.tag[:36]} | `{hex(VA_BASE + y.start)}` {y.tag[:36]} "
                f"| `{x.new[:8].hex()}` | `{y.new[:8].hex()}` |"
            )
        lines.append("")

    lines += [
        "## 二、0x4032E130 链位点实测",
        "",
        "| 位点 | 原厂字 | z8-extended 底座字（解码） |",
        "|---|---|---|",
        *chain_lines,
        "",
        (
            "spaf 侧 0x4032E130 钩子（前像 098995d2 → b core+0x40）与 card-wav 侧"
            " mark2_discovery_label 钩均指向本位点，三方链设计见 r32 整合设计 5.2 节。"
        ),
        "",
        "## 三、spaf 单元的窗口",
        "",
        (
            f"compose() 把 spaf core 与 arena 放在尾部四页 `{hex(window[0])}`..`{hex(window[1])}`"
            "（tail.spaf_window()，设计 4.4）：core 在页 A 起，arena 在页 B 起。"
        ),
        "",
        (
            f"下表是占用图之外、底座全零的候选窗口（free windows），仅供参考：需求 ≥ {hex(need)}"
            f"（core 1,552 B + arena 7,600 B + 余量），对齐 0x1000，"
            f"全部 {len(spaf_hooks)} 个 spaf 钩子位在 b/bl ±128 MB 量程内。"
        ),
        "",
        "| 起点 | 终点 | 长度 |",
        "|---|---|---|",
    ]
    for s, e in wins:
        lines.append(f"| `{hex(VA_BASE + s)}` | `{hex(VA_BASE + e)}` | {hex(e - s)} |")
    if not wins:
        lines.append("| （无） | | |")

    lines += [
        "",
        "## 四、指针普查（叠加层数据指向他方区间）",
        "",
        f"spaf → 他方：{len(ptr_spaf)} 处；card-wav → 他方：{len(ptr_cw)} 处。",
        "",
        "| 层 | 源偏移 | 值 | 宽 | 目标归属 |",
        "|---|---|---|---|---|",
    ]
    for h in (ptr_spaf + ptr_cw)[:80]:
        lines.append(
            f"| {h.owner} | `{hex(VA_BASE + h.src_offset)}` | `{hex(h.value)}` | {h.width} | {h.target_owner} |"
        )

    lines += [
        "",
        "## 五、DS 审计",
        "",
        (
            f"spaf 掩码单元 {list(map(hex, ds_mask_unit(spaf_layer.ds_gaps, stock)))}（掩码字 "
            f"{list(map(hex, spaf_layer.ds_gaps))} 所在的 stock 单元）及其两侧 0x20 字节内，"
            f"他层写入数据里的 RAM 指针：{'零冲突' if not ds_conf else ''}"
        ),
    ]
    for c in ds_conf:
        lines.append(f"- {c.kind}: {c.detail}")

    doc_path.parent.mkdir(parents=True, exist_ok=True)
    doc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return doc_path
