"""合成器全流水线：底座 → spaf 变换 → 菜单处置 → 链 → card-wav → 身份 → 重封。

写序（每步带前像断言与 owner 登记）：
1. 底座：image = base.main（fenestra 层全部在内）。
2. spaf 变换：harvest → 3137 id 迁移 → 换窗（Task 10）→ 菜单双钩剔除
   （Task 13）。层写入按对账表裁决落地：预像匹配即写；失配位点的字节
   由对账表条目裁决（R4/R2 → 跳过该写入，R7 → 无条件写）；任何失配
   字节无条目覆盖即构建失败。
3. 链（Task 12）：derive_chain + apply_chain（链首 0x4032E130 一个字、
   解栈跳板 32 字节、两级落空重编码与 card-wav id 迁移在层数据内）。
4. card-wav 层：in_main 同规则落地（链位幂等、身份跳过、BSS 直写）；
   追加区（表 + 单元）落位并增长镜像。
5. 身份（Task 14）：stamp_identity 终写（Build ID 最后盖）。
6. 重封：envelope.repack（变长模块、模块名 eg2070_0406p0.bi）。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import fixtures
from .audit.intersect import occupancy_map
from .audit.stringids import enumerate_id_touchpoints, migrate_id
from .audit.windows import free_windows
from .base import reproduce_base
from .chain import apply_chain, derive_chain
from .envelope import repack
from .harvest.cardwav import harvest_cardwav
from .harvest.spaf import SpafLayer, harvest_spaf
from .identity import DEFAULT_VERSION, stamp_identity
from .menus import derive_menu_dispositions, drop_menu_hooks
from .relocate import plan_relocation, relocate
from .rules import UncoveredConflict, load_rules, parse_site
from .writeset import Write, diff_images

REPO_ROOT = Path(__file__).resolve().parents[2]
VA_BASE = 0x40160000
SPAF_NEW_ID = 0xCB7  # Task 9 裁决（r31 的 0xCB3 落 fenestra 声明区间内，改选）
MAIN_STOCK_LEN = 81_807_709
DEFAULT_OUT = REPO_ROOT / "build" / "aio"


@dataclass
class ComposeResult:
    out_dir: Path
    main: Path
    package: Path
    report: Path
    main_sha256: str
    package_sha256: str
    build_id: int
    applied: dict[str, list[Write]] = field(default_factory=dict)
    skipped: dict[str, list[Write]] = field(default_factory=dict)


class _Reconciler:
    """对账表驱动的逐字节裁决：失配字节的覆盖条目决定写入的命运。"""

    def __init__(self, entries) -> None:
        self.byte_entry: dict[int, object] = {}
        for e in entries:
            parsed = parse_site(e.site)
            if isinstance(parsed, tuple):
                lo, hi = parsed
                for off in range(lo, hi):
                    if off in self.byte_entry:
                        raise UncoveredConflict(
                            f"overlapping reconciliation entries at {hex(VA_BASE + off)}"
                        )
                    self.byte_entry[off] = e

    def decide(self, image: bytearray, w: Write, owner: str) -> str:
        """applied / idempotent / skip；失配无覆盖即抛错。"""
        cur = bytes(image[w.offset : w.offset + len(w.new)])
        if cur == w.new:
            return "idempotent"
        if cur == w.old:
            return "applied"
        conflict_offs = [
            w.offset + i for i in range(len(cur)) if cur[i] != w.old[i]
        ]
        rules = set()
        for off in conflict_offs:
            e = self.byte_entry.get(off)
            if e is None:
                raise UncoveredConflict(
                    f"{owner} write ({w.tag}) conflict at "
                    f"{hex(VA_BASE + off)} has no reconciliation entry"
                )
            if owner not in e.parties:
                raise UncoveredConflict(
                    f"{owner} write ({w.tag}) conflict at {hex(VA_BASE + off)} "
                    f"ruled by entry without {owner} in parties ({e.site})"
                )
            rules.add(e.rule)
        if rules == {"R7"}:
            return "applied"  # 语义取舍：本层无条件获胜
        if rules <= {"R4", "R2"}:
            return "skip"  # 单写者保底座 / 链管辖
        raise UncoveredConflict(
            f"{owner} write ({w.tag}) has mixed rulings {sorted(rules)}"
        )


def _register(bucket: dict[str, list[Write]], owner: str, w: Write) -> None:
    bucket.setdefault(owner, []).append(w)


def compose(
    out_dir: Path = DEFAULT_OUT, version: str = DEFAULT_VERSION
) -> ComposeResult:
    """全流水线合成；任何前像/裁决不变式不符即抛错（不产半成品包）。"""
    out_dir = Path(out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    # ---------- 输入 ----------
    stock = fixtures.ensure_stock_main().read_bytes()
    base_res = reproduce_base()
    base = base_res.main.read_bytes()
    stock_pkg = fixtures.STOCK_PACKAGE.read_bytes()
    fen_ws = diff_images(stock, base, "fenestra")

    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")
    reconciler = _Reconciler(entries)

    # ---------- 1) spaf 变换：harvest → id 迁移 → 换窗 → 菜单剔钩 ----------
    spaf = harvest_spaf()
    tps = enumerate_id_touchpoints(spaf, target_id=3137)
    spaf = migrate_id(spaf, old=3137, new=SPAF_NEW_ID, touchpoints=tps)
    scratch = bytearray(stock)
    spaf.apply_to(scratch)
    spaf_ws = diff_images(stock, bytes(scratch), "spaf")
    occ = occupancy_map({"fenestra": fen_ws, "spaf": spaf_ws})
    hook_sites = [h.offset for h in spaf.hooks]
    need = len(spaf.units["core"].data) + len(spaf.units["arena"].data) + 0x100
    wins = free_windows(occ, need=need, hook_sites=hook_sites, base=base)
    plan = plan_relocation(spaf, wins, stock=stock, base=base)
    spaf: SpafLayer = relocate(spaf, plan)

    menu_disp = derive_menu_dispositions(base, stock, spaf)
    spaf = drop_menu_hooks(spaf, menu_disp)

    # ---------- 2) 镜像 = 底座；spaf 层按对账落地 ----------
    image = bytearray(base)
    applied: dict[str, list[Write]] = {}
    skipped: dict[str, list[Write]] = {}

    for w in spaf.spans + spaf.patches + spaf.hooks:
        verdict = reconciler.decide(image, w, "spaf")
        if verdict == "skip":
            _register(skipped, "spaf", w)
            continue
        image[w.offset : w.offset + len(w.new)] = w.new
        _register(applied, "spaf", w)

    # ---------- 3) 链（Task 12）----------
    cardwav = harvest_cardwav()
    shim_va = plan.arena[1] + 0x2000
    spec = derive_chain(bytes(image), spaf, cardwav, shim_va)
    apply_chain(image, spaf, cardwav, spec)
    _register(applied, "z8aio/chain", Write(spec.shim_va - VA_BASE, b"\x00" * 0, spec.shim, "z8aio/chain", "chain-shim"))
    head_w = Write(0x4032E130 - VA_BASE, b"\x00" * 4, struct.pack("<I", spec.head_word), "z8aio/chain", "chain-head")
    _register(applied, "z8aio/chain", head_w)

    # ---------- 4) card-wav 层 ----------
    for w in cardwav.in_main:
        verdict = reconciler.decide(image, w, "cardwav")
        if verdict == "skip":
            _register(skipped, "cardwav", w)
            continue
        image[w.offset : w.offset + len(w.new)] = w.new
        _register(applied, "cardwav", w)

    # ---------- 5) 单元与追加区落位（先链后落位：链已改写层数据）----------
    grown = max(
        len(image),
        *(u.file_offset + len(u.data) for u in spaf.units.values()),
        *(w.offset + len(w.new) for w in cardwav.appended),
    )
    image.extend(b"\x00" * (grown - len(image)))
    for name in ("core", "arena"):
        u = spaf.units[name]
        region = bytes(image[u.file_offset : u.file_offset + len(u.data)])
        if any(region):
            raise RuntimeError(
                f"spaf {name} window not zero before placement at {hex(u.file_offset)}"
            )
        image[u.file_offset : u.file_offset + len(u.data)] = u.data
        _register(
            applied,
            "spaf",
            Write(u.file_offset, b"\x00" * len(u.data), u.data, "spaf", f"unit:{name}"),
        )
    for w in cardwav.appended:
        region = bytes(image[w.offset : w.offset + len(w.new)])
        if any(region):
            raise RuntimeError(
                f"card-wav appended region not zero at {hex(w.offset)} ({w.tag})"
            )
        image[w.offset : w.offset + len(w.new)] = w.new
        _register(applied, "cardwav", w)

    # ---------- 6) 身份终写（Build ID 最后盖）----------
    build_id = stamp_identity(image, version=version)
    for off, n, tag in (
        (0xEB29FC, 12, "identity:pub_ver"),
        (0x14EAA90, 9, "identity:runtime"),
        (0x4E04954, 9, "identity:trailer"),
        (0x9E060, 4, "identity:build_id"),
    ):
        _register(
            applied,
            "z8aio/identity",
            Write(off, stock[off : off + n], bytes(image[off : off + n]), "z8aio/identity", tag),
        )

    # ---------- 7) 重封 ----------
    main_bytes = bytes(image)
    pkg_bytes = repack(main_bytes, stock_pkg, version=version)
    main_path = out_dir / "main.main"
    pkg_path = out_dir / "Z_8_AIO_0406p0.bin"
    main_path.write_bytes(main_bytes)
    pkg_path.write_bytes(pkg_bytes)

    result = ComposeResult(
        out_dir=out_dir,
        main=main_path,
        package=pkg_path,
        report=out_dir / "report.json",
        main_sha256=hashlib.sha256(main_bytes).hexdigest(),
        package_sha256=hashlib.sha256(pkg_bytes).hexdigest(),
        build_id=build_id,
        applied=applied,
        skipped=skipped,
    )
    report = {
        "schema": "z8aio-compose/v1",
        "version": version,
        "build_id": hex(build_id),
        "main_sha256": result.main_sha256,
        "package_sha256": result.package_sha256,
        "main_len": len(main_bytes),
        "package_len": len(pkg_bytes),
        "windows": {
            "core": [hex(plan.core[0]), hex(plan.core[1])],
            "arena": [hex(plan.arena[0]), hex(plan.arena[1])],
            "shim": hex(spec.shim_va),
        },
        "chain": {
            "site": hex(0x4032E130),
            "cardwav_entry": hex(spec.cardwav_entry),
            "spaf_entry": hex(spec.spaf_entry),
            "fenestra_handler": hex(spec.fenestra_handler),
        },
        "applied": {
            owner: [
                {"offset": hex(w.offset), "len": len(w.new), "tag": w.tag}
                for w in writes
            ]
            for owner, writes in sorted(applied.items())
        },
        "skipped": {
            owner: [
                {"offset": hex(w.offset), "len": len(w.new), "tag": w.tag}
                for w in writes
            ]
            for owner, writes in sorted(skipped.items())
        },
    }
    result.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return result
