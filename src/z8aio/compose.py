"""合成器全流水线：底座 → spaf 变换 → 菜单处置 → 链 → card-wav → 身份 → 重封。

写序（每步带前像断言与 owner 登记）：
1. 底座：image = base.main（fenestra 层全部在内）。
2. spaf 变换：harvest → 3137 id 迁移 → 换窗（Task 10）→ 32 钩直通桩剔除
   （Task 3）。层写入按对账表裁决落地：预像匹配即写；失配位点的字节
   由对账表条目裁决（R4/R2 → 跳过该写入，R7 → 无条件写）；任何失配
   字节无条目覆盖即构建失败。
3. 链（Task 12）：derive_chain + apply_chain（链首 0x4032E130 一个字、
   解栈跳板 32 字节、两级落空重编码与 card-wav id 迁移在层数据内）。
4. card-wav 层：in_main 同规则落地（链位幂等、身份跳过、BSS 直写）；
   追加区（表 + 单元）落位并增长镜像。随后做新 id 审计（H1）。
5. Live 录音保护（H2）：card-wav 单元 m2_api 的一条指令换成跳板入口，跳板
   放在 spaf 窗内零区 0x40A37000（z8aio/liveguard）。
5d. PCNNP 主体检测模型权重（z8aio/pcnnp）：五条 PCNNP 记录 body 等长覆盖，
   走对账 decide 落地（写于身份终写之前）。
6. 身份（Task 14）：stamp_identity 终写（Build ID 最后盖）。
7. 构建期对账：单写者与对账覆盖（L3），启动拷贝终点不低于零区内的单元与
   跳板（L12），RAM 别名普查与自有代码落位检查（M5）。
8. 重封：envelope.repack（变长模块、模块名 eg2070_0501p1.bi）。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import fixtures
from .audit.intersect import occupancy_map, pairwise_conflicts
from .audit.ramalias import (
    INIT_DATA_END,
    INIT_DATA_OFF,
    INIT_DATA_VA,
    AliasCensus,
    assert_no_alias_placement,
    ram_alias_census,
)
from .audit.stringids import (
    assert_new_ids,
    choose_free_id,
    enumerate_id_touchpoints,
    migrate_id,
)
from .audit.windows import free_windows
from .base import reproduce_base
from .chain import apply_chain, derive_chain
from .envelope import repack
from .harvest.cardwav import class_table_copy_offset, harvest_cardwav
from .harvest.spaf import SpafLayer, harvest_spaf
from .identity import DEFAULT_VERSION, stamp_identity
from .liveguard import PATCH_ORIG, PATCH_VA, apply_liveguard, derive_liveguard
from .menus import derive_menu_dispositions, drop_passthrough_hooks
from .nraw import apply_nraw, derive_nraw
from .pcnnp import assert_all_applied, assert_submodule_pin, derive_pcnnp, pcnnp_report
from .relocate import plan_relocation, relocate
from .rules import (
    Entry,
    UncoveredConflict,
    assert_coverage,
    assert_single_writer,
    conflict_intervals,
    identity_whitelist,
    load_rules,
    parse_site,
)
from .spaf_defaults import (
    DEFAULT_PHOTO_MASK,
    DEFAULT_VIDEO_MASK,
    apply_spaf_defaults,
    derive_spaf_defaults,
)
from .spaf_defaults import (
    HOOK_SITES as SPAF_DEFAULTS_HOOKS,
)
from .spaf_defaults import (
    INIT_MAGIC as SPAF_DEFAULTS_MAGIC,
)
from .spaf_defaults import (
    MASK_BASE_VA as SPAF_DEFAULTS_MASK_BASE,
)
from .writeset import Write, diff_images

REPO_ROOT = Path(__file__).resolve().parents[2]
VA_BASE = 0x40160000
# spaf 标题 id（Task 9 裁决，2026-12-10 独立评审后改定）。0xCB7 是 fenestra 模块页第 0 页
# 序号 1（第 2 个控件的标签），交付的 5 个模块里 4 个会请求它。0xFAD 是第 9 页序号 75：
# fenestra 只给序号 74 取模块名，序号 75 没有任何界面表达式会请求。构建期由
# choose_free_id 复核（见 compose 的「新 id 审计」）。
SPAF_NEW_ID = 0xFAD
MAIN_STOCK_LEN = 81_807_709
DEFAULT_OUT = REPO_ROOT / "build" / "aio"

# 启动拷贝终点位点（原厂 0x41184D8C）：mov x8,<终点>，之后把 ROM 的 0x40200000 起拷进 RAM 并改指。
# 原厂值 0x408BF8F0（零区起点），底座值 0x40C00000。整合项目的单元与跳板都在零区里，
# 终点低于它们的最高地址就不会进 RAM（NFP 的 loader() 与 fenestra 的 z8_slots_image.py 同理）。
COPY_END_SITE = 0x41184D8C

# 有依据的多写者字节（VA，字节数，依据）。单写者断言对它们放行，其余字节恰一个终写者。
SANCTIONED_MULTI_WRITERS = [
    (0x4032E130, 4, "链首：fenestra 钩字被链首字替换（与 card-wav 钩字同值）"),
    (0x40F3E78C, 4, "fenestra 的 N-RAW 钩字落在 spaf AF blob 内（R7），行为经 z8aio/nraw 跳板恢复"),
    (0x40F3D814, 4, "spaf blob 的存储指令被 z8aio/nraw 钩替换（R2）"),
    (0x40F411E8, 4, "spaf blob 的 AF 门控读指令被 z8aio/spaf_defaults 钩替换（R2）"),
    (0x40F413B0, 4, "spaf blob 的菜单绘制比较指令被 z8aio/spaf_defaults 钩替换（R2）"),
    (0x40F41468, 4, "spaf blob 的菜单切换比较指令被 z8aio/spaf_defaults 钩替换（R2）"),
    (0x44F6C330, 4, "card-wav 单元指令被 z8aio/liveguard 钩替换（R2）"),
]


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
    # 幂等写入（判定时当前镜像已是同值）：字节不变，单列一类，不计入 applied
    idempotent: dict[str, list[Write]] = field(default_factory=dict)


def decode_copy_end(img: bytes | bytearray) -> int:
    """解码 0x41184D8C 处组装进 x8 的启动拷贝终点（movz + 三个 movk）。

    实测形态（原厂与底座相同）：movz x8,#lo16；movk x8,#hi16,lsl#16；movz x21,#0；
    movk x8,#0,lsl#32；movk x21,#0x4020,lsl#16；movk x8,#0,lsl#48（x21 的装入穿插在
    中间，只跟踪 x8）。四个半字到齐且高 32 位为 0 才算解码成功。
    """
    off = COPY_END_SITE - VA_BASE
    if len(img) < off + 32:
        raise RuntimeError(f"image too short for copy-end site {hex(COPY_END_SITE)}")
    words = struct.unpack_from("<8I", img, off)
    value = 0
    got = set()
    for w in words:
        sf = (w >> 31) & 1
        opc = (w >> 23) & 0x1FF
        rd = w & 31
        if sf != 1 or rd != 8 or opc not in (0x1A5, 0x1E5):
            continue  # 装 x21 的指令穿插在中间，跳过
        imm16 = (w >> 5) & 0xFFFF
        hw = (w >> 21) & 3
        if opc == 0x1A5:  # movz
            if hw != 0:
                raise RuntimeError(f"copy-end site {hex(COPY_END_SITE)}: movz with shift")
            value = imm16
            got = {0}
        else:  # movk
            if 0 not in got:
                raise RuntimeError(f"copy-end site {hex(COPY_END_SITE)}: movk without movz")
            value = (value & ~(0xFFFF << (hw * 16))) | (imm16 << (hw * 16))
            got.add(hw)
    if got != {0, 1, 2, 3}:
        raise RuntimeError(
            f"copy-end site {hex(COPY_END_SITE)}: expected movz + movk lsl 16/32/48, got shifts {sorted(got)}"
        )
    if value >> 32:
        raise RuntimeError(f"copy end {value:#x} exceeds 32 bits")
    return value


def copy_end_unchanged(base_main: bytes, image: bytes | bytearray) -> int:
    """解码底座的启动拷贝终点，并断言叠加层没有改写这个位点。"""
    copy_end = decode_copy_end(base_main)
    now = decode_copy_end(bytes(image))
    if now != copy_end:
        raise RuntimeError(
            f"boot copy end site {hex(COPY_END_SITE)} changed by an overlay: "
            f"base {copy_end:#x}, image {now:#x}"
        )
    return copy_end


def assert_copy_end(copy_end: int, tops: list[int]) -> None:
    """拷贝终点不得低于整合项目放进零区的单元与跳板的最高地址。"""
    top = max(tops)
    if copy_end < top:
        raise RuntimeError(
            f"boot copy end {copy_end:#x} is below {top:#x}: "
            "integration units or shims above it would never be copied into RAM"
        )


def compose_whitelist(main_len: int) -> list[tuple[int, int]]:
    """单写者断言的白名单：身份位、有依据的多写者字节、模块末尾横幅。"""
    wl = identity_whitelist()
    wl.extend((va - VA_BASE, va - VA_BASE + n) for va, n, _ in SANCTIONED_MULTI_WRITERS)
    wl.append((main_len - 13, main_len))  # 模块末尾横幅：card-wav 带入、identity 终写覆盖
    return wl


def audit_applied(
    main_len: int,
    fen_ws,
    applied: dict[str, list[Write]],
    entries,
    whitelist: list[tuple[int, int]] | None = None,
) -> None:
    """构建期对账：单写者（每字节恰一个终写者，白名单除外）与交点全覆盖（每处交点恰一条处置）。"""
    import numpy as np

    if whitelist is None:
        whitelist = compose_whitelist(main_len)
    # 逐字节终写者。fenestra 的差异以百万字节计，用掩码表示；叠加层写入用
    # owner-id 面板（int16，-1 表示未写）记账，只把出现第二个写者的字节展开成
    # owners 字典——语义与逐字节 set 记账等价（单写者字节入不入字典都不触发
    # 断言），而 pcnnp 层 6.68 MB 的写入不再逐字节建 set（内存约 2 GB → 面板）。
    fen = np.zeros(main_len, dtype=bool)
    for w in fen_ws:
        fen[w.offset : min(w.end, main_len)] = True
    names = sorted(applied)
    ids = {name: i for i, name in enumerate(names)}
    board = np.full(main_len, -1, dtype=np.int16)
    for owner, writes in applied.items():
        oid = ids[owner]
        for w in writes:
            end = min(w.offset + len(w.new), main_len)
            if w.offset < end:
                board[w.offset:end] = oid
    owners: dict[int, set[str]] = {}
    for owner, writes in applied.items():
        oid = ids[owner]
        for w in writes:
            end = min(w.offset + len(w.new), main_len)
            if w.offset >= end:
                continue
            seg = board[w.offset:end]
            conflict = (seg != oid) & (seg >= 0)
            fen_seg = fen[w.offset:end]
            for arr_i in np.nonzero(conflict | fen_seg)[0]:
                off = w.offset + int(arr_i)
                parties = owners.setdefault(off, set())
                parties.add(owner)
                other = int(seg[arr_i])
                if other >= 0 and other != oid:
                    parties.add(names[other])
                if fen_seg[arr_i]:
                    parties.add("fenestra")
    assert_single_writer(owners, whitelist=whitelist)
    fenestra = "fenestra"
    sets = {fenestra: list(fen_ws)}
    for owner, writes in applied.items():
        sets[owner] = writes
    assert_coverage(entries, conflict_intervals(pairwise_conflicts(sets)))


class _Reconciler:
    """对账表驱动的逐字节裁决：失配字节的覆盖条目决定写入的命运。

    归因核验（终审补全）：失配字节必须能归因到已知写者（fenestra 写集
    或已落地的先序写入），否则即「前像漂移无主」——大范围 range: 条目
    罩不住的错误错配在此拦截。
    """

    def __init__(self, entries, fen_ws: list) -> None:
        self.byte_entry: dict[int, Entry] = {}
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
        # 已知写者区间（冲突归因用；随落地写入增长）
        self._attributable: list[tuple[int, int]] = [
            (w.offset, w.offset + len(w.new)) for w in fen_ws
        ]

    def note_applied(self, w: Write) -> None:
        self._attributable.append((w.offset, w.offset + len(w.new)))

    def _attributed(self, off: int) -> bool:
        return any(lo <= off < hi for lo, hi in self._attributable)

    def decide(self, image: bytearray, w: Write, owner: str) -> str:
        """applied / idempotent / skip；失配无覆盖或无归因即抛错。"""
        cur = bytes(image[w.offset : w.offset + len(w.new)])
        if cur == w.new:
            return "idempotent"
        if cur == w.old:
            # R4 身份区非 identity 写者：整写入落入身份区则跳过（防止 0xEB2A01 命中
            # 前像落入 applied，同时保留 cur == w.new 优先分支以保全 CardWAV 的 3 个
            # 幂等身份字节）；仅部分跨边界交叠则抛错，避免静默污染身份区。
            if owner != "z8aio/identity" and w.new:
                id_hits = [
                    (
                        e is not None
                        and e.rule == "R4"
                        and "z8aio/identity" in e.parties
                    )
                    for off in range(w.offset, w.offset + len(w.new))
                    for e in (self.byte_entry.get(off),)
                ]
                if all(id_hits):
                    return "skip"
                if any(id_hits):
                    raise UncoveredConflict(
                        f"{owner} write ({w.tag}) partially overlaps R4 identity region "
                        f"at {hex(VA_BASE + w.offset)}..{hex(VA_BASE + w.offset + len(w.new))}"
                    )
            return "applied"
        conflict_offs = [
            w.offset + i for i in range(len(cur)) if cur[i] != w.old[i]
        ]
        rules = set()
        for off in conflict_offs:
            if not self._attributed(off):
                raise UncoveredConflict(
                    f"{owner} write ({w.tag}) conflict at {hex(VA_BASE + off)} "
                    "is not attributable to any known writer (fenestra or "
                    "earlier applied layer)"
                )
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
    reconciler = _Reconciler(entries, fen_ws)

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
    spaf, dropped_hooks = drop_passthrough_hooks(spaf, menu_disp)

    # ---------- 2) 镜像 = 底座；spaf 层按对账落地 ----------
    image = bytearray(base)
    applied: dict[str, list[Write]] = {}
    skipped: dict[str, list[Write]] = {}
    idempotent: dict[str, list[Write]] = {}
    # 32 条直通桩钩剔除全部入 skipped 登记
    for h in dropped_hooks:
        _register(skipped, "spaf", h)

    for w in spaf.spans + spaf.patches + spaf.hooks:
        verdict = reconciler.decide(image, w, "spaf")
        if verdict == "skip":
            _register(skipped, "spaf", w)
            continue
        image[w.offset : w.offset + len(w.new)] = w.new
        reconciler.note_applied(w)
        if verdict == "idempotent":
            _register(idempotent, "spaf", w)
        else:
            _register(applied, "spaf", w)

    # ---------- 3) 链（Task 12）----------
    cardwav = harvest_cardwav()
    shim_va = plan.arena[1] + 0x2000
    spec = derive_chain(bytes(image), spaf, cardwav, shim_va)
    apply_chain(image, spaf, cardwav, spec)
    shim_w = Write(
        spec.shim_va - VA_BASE, b"\x00" * len(spec.shim), spec.shim,
        "z8aio/chain", "chain-shim",
    )
    _register(applied, "z8aio/chain", shim_w)
    reconciler.note_applied(shim_w)
    head_w = Write(
        0x4032E130 - VA_BASE,
        base[0x4032E130 - VA_BASE : 0x4032E130 - VA_BASE + 4],  # 前像 = 底座链位字
        struct.pack("<I", spec.head_word),
        "z8aio/chain",
        "chain-head",
    )
    _register(applied, "z8aio/chain", head_w)
    reconciler.note_applied(head_w)

    # ---------- 3b) N-RAW 快照重映射恢复（终审 R7 修正：等价点跳板）----------
    nraw_spec = derive_nraw(base, bytes(image))
    nraw_hook_off = nraw_spec.hook_va - VA_BASE
    nraw_hook_pre = bytes(image[nraw_hook_off : nraw_hook_off + 4])  # blob 的 str 字
    apply_nraw(image, nraw_spec)
    _register(
        applied,
        "z8aio/nraw",
        Write(
            nraw_hook_off,
            nraw_hook_pre,
            struct.pack("<I", nraw_spec.hook_word),
            "z8aio/nraw",
            "nraw-hook",
        ),
    )
    _register(
        applied,
        "z8aio/nraw",
        Write(
            nraw_spec.shim_va - VA_BASE,
            b"\x00" * len(nraw_spec.shim),
            nraw_spec.shim,
            "z8aio/nraw",
            "nraw-shim",
        ),
    )
    reconciler.note_applied(
        Write(nraw_hook_off, nraw_hook_pre, struct.pack("<I", nraw_spec.hook_word), "z8aio/nraw", "nraw-hook")
    )

    # ---------- 3c) spaf 默认全开跳板（延迟初始化 0xA03D49D04..0C）----------
    spaf_defaults_spec = derive_spaf_defaults(base, bytes(image), stock)
    apply_spaf_defaults(image, spaf_defaults_spec)
    for hook_va, orig_word, hook_word, tag in spaf_defaults_spec.hooks:
        hw = Write(
            hook_va - VA_BASE,
            struct.pack("<I", orig_word),
            struct.pack("<I", hook_word),
            "z8aio/spaf_defaults",
            tag,
        )
        _register(applied, "z8aio/spaf_defaults", hw)
        reconciler.note_applied(hw)
    sd_shim_w = Write(
        spaf_defaults_spec.shim_va - VA_BASE,
        b"\x00" * len(spaf_defaults_spec.shim),
        spaf_defaults_spec.shim,
        "z8aio/spaf_defaults",
        "spaf-defaults-shim",
    )
    _register(applied, "z8aio/spaf_defaults", sd_shim_w)
    reconciler.note_applied(sd_shim_w)

    # ---------- 4) card-wav 层 ----------
    for w in cardwav.in_main:
        verdict = reconciler.decide(image, w, "cardwav")
        if verdict == "skip":
            _register(skipped, "cardwav", w)
            continue
        image[w.offset : w.offset + len(w.new)] = w.new
        reconciler.note_applied(w)
        if verdict == "idempotent":
            _register(idempotent, "cardwav", w)
        else:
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

    # ---------- 5b) 新 id 审计（H1）----------
    # 选 id 规则复核：序号 75、不超过 0xFFF、4 字节出现位置与原厂一致的最高 id。
    chosen = choose_free_id(base, {"stock": stock, "cardwav": cardwav.grown_main[: len(stock)]})
    if chosen != SPAF_NEW_ID:
        raise RuntimeError(
            f"SPAF_NEW_ID {SPAF_NEW_ID:#x} != choose_free_id result {chosen:#x}"
        )
    # card-wav 桩入口两条 cmp 的立即数就是迁移后的标签 id 区间
    entry = spec.cardwav_entry - VA_BASE
    cw_lo = (struct.unpack_from("<I", image, entry)[0] >> 10) & 0xFFF
    cw_hi = (struct.unpack_from("<I", image, entry + 8)[0] >> 10) & 0xFFF
    assert_new_ids(image, SPAF_NEW_ID, range(cw_lo, cw_hi), class_table_copy_offset(cardwav, stock))

    # ---------- 5c) Live 录音保护（H2）：card-wav 单元落位之后、身份之前 ----------
    liveguard = derive_liveguard(base, bytes(image), stock)
    apply_liveguard(image, liveguard)
    lg_hook = Write(
        PATCH_VA - VA_BASE,
        struct.pack("<I", PATCH_ORIG),
        struct.pack("<I", liveguard.hook_word),
        "z8aio/liveguard",
        "liveguard-hook",
    )
    lg_shim = Write(
        liveguard.shim_va - VA_BASE,
        b"\x00" * len(liveguard.shim),
        liveguard.shim,
        "z8aio/liveguard",
        "liveguard-shim",
    )
    for w in (lg_hook, lg_shim):
        _register(applied, "z8aio/liveguard", w)
        reconciler.note_applied(w)

    # ---------- 5d) PCNNP 主体检测模型权重（等长 body 覆盖；身份终写之前）----------
    assert_submodule_pin()
    pcnnp_writes = derive_pcnnp(stock, bytes(image))
    for w in pcnnp_writes:
        verdict = reconciler.decide(image, w, "z8aio/pcnnp")
        if verdict == "skip":
            _register(skipped, "z8aio/pcnnp", w)
            continue
        image[w.offset : w.offset + len(w.new)] = w.new
        reconciler.note_applied(w)
        if verdict == "idempotent":
            _register(idempotent, "z8aio/pcnnp", w)
        else:
            _register(applied, "z8aio/pcnnp", w)
    assert_all_applied(applied, idempotent, skipped, pcnnp_writes)

    # ---------- 6) 身份终写（Build ID 最后盖）----------
    build_id = stamp_identity(image, version=version)
    tail_lo = len(image) - 13
    for off, n, tag, old_src in (
        (0xEB29FC, 12, "identity:pub_ver", base),
        (0x14EAA90, 9, "identity:runtime", base),
        (0x4E04954, 9, "identity:trailer", base),
        (0x9E060, 4, "identity:build_id", base),
        (tail_lo, 13, "identity:tail_banner", bytes(image)),  # 前像 = 盖章前尾部
    ):
        _register(
            applied,
            "z8aio/identity",
            Write(
                off, old_src[off : off + n], bytes(image[off : off + n]),
                "z8aio/identity", tag,
            ),
        )

    # ---------- 6b) 构建期对账与启动拷贝范围 ----------
    tops = [VA_BASE + u.file_offset + len(u.data) for u in spaf.units.values()]
    tops += [
        spec.shim_va + len(spec.shim),
        nraw_spec.shim_va + len(nraw_spec.shim),
        spaf_defaults_spec.shim_va + len(spaf_defaults_spec.shim),
        liveguard.shim_va + len(liveguard.shim),
    ]
    assert_copy_end(copy_end_unchanged(base, image), tops)
    audit_applied(len(image), fen_ws, applied, entries)

    # ---------- 6c) RAM 别名普查（M5）----------
    # 自有代码与跳板不得落在初始化数据段的别名窗口 [0x4B13000, 0x4DC0000) 内；
    # 普查各层落在窗口内的写入与指向窗口内单元的交叉引用，结果写进 report.json。
    own_ranges = [(u.file_offset, u.file_offset + len(u.data)) for u in spaf.units.values()]
    for shim_va, shim in (
        (spec.shim_va, spec.shim),
        (nraw_spec.shim_va, nraw_spec.shim),
        (spaf_defaults_spec.shim_va, spaf_defaults_spec.shim),
        (liveguard.shim_va, liveguard.shim),
    ):
        own_ranges.append((shim_va - VA_BASE, shim_va - VA_BASE + len(shim)))
    own_ranges += [(w.offset, w.offset + len(w.new)) for w in cardwav.appended]
    assert_no_alias_placement(own_ranges)
    alias: AliasCensus = ram_alias_census(bytes(image), {**applied, "fenestra": fen_ws})

    # ---------- 7) 重封 ----------
    main_bytes = bytes(image)
    pkg_bytes = repack(main_bytes, stock_pkg, version=version)
    main_path = out_dir / "main.main"
    pkg_path = out_dir / f"Z_8_AIO_{version.replace('.', '')}.bin"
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
        idempotent=idempotent,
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
        "string_ids": {"spaf_title": hex(SPAF_NEW_ID), "cardwav_first": hex(cw_lo), "cardwav_last_excl": hex(cw_hi)},
        "liveguard": {
            "hook": hex(liveguard.hook_va),
            "shim": hex(liveguard.shim_va),
        },
        "spaf_defaults": {
            "shim_va": hex(spaf_defaults_spec.shim_va),
            "shim_len": len(spaf_defaults_spec.shim),
            "init_magic": hex(SPAF_DEFAULTS_MAGIC),
            "mask_base": hex(SPAF_DEFAULTS_MASK_BASE),
            "default_photo_mask": DEFAULT_PHOTO_MASK,
            "default_video_mask": DEFAULT_VIDEO_MASK,
            "hooks": [
                {"va": hex(site.hook_va), "target": hex(site.entry_va), "tag": site.tag}
                for site in SPAF_DEFAULTS_HOOKS
            ],
        },
        "pcnnp": pcnnp_report(pcnnp_writes),
        "ram_alias": {
            "window": [hex(INIT_DATA_OFF), hex(INIT_DATA_END), hex(INIT_DATA_VA)],
            "window_bytes": alias.window_bytes,
            "references": alias.references,
            "cross_refs": [
                {"owner": x.owner, "ram_va": hex(x.ram_va), "file_off": hex(x.file_off), "writers": list(x.writers)}
                for x in alias.cross_refs
            ],
        },
        "copy_end": hex(decode_copy_end(base)),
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
        "idempotent": {
            owner: [
                {"offset": hex(w.offset), "len": len(w.new), "tag": w.tag}
                for w in writes
            ]
            for owner, writes in sorted(idempotent.items())
        },
    }
    result.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return result
