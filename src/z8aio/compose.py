"""合成器全流水线：z8-extended 底座 → spaf 变换 → 链与跳板 → card-wav → 尾部四页与审计 → 身份 → 重封。

底座来自 z8ext_base。自有单元和跳板都在镜像末尾的尾部四页
0x44F71000..0x44F75000，地址和长度取自 tail.py。合成 MAIN 长 81,874,944 字节。

写序（每步带前像断言与 owner 登记，与 compose() 函数体编号一一对应）：
1. spaf 变换：harvest → 3137 id 迁移 → 换窗到尾部页 A 到 C → 32 钩直通桩剔除
   → carrier 重定向剔除 + 保存桩事务作废（extbank 修复，见 z8aio/extbank.py：
   spaf 的 4 条 carrier 数据字改指了原厂 DS 条目 0x0200054B（扩展拍摄菜单库
   开关）与 0x02001D76 的条目表 storage 字段，令开关只能写进每次开机被模板
   覆盖的初始化段影子位，真存储恒 0、重启回 OFF；剔除重定向并作废保存桩里
   借用这两条 id 的设置事务，开关与照片侧条目恢复原厂持久化）。
2. 底座与 spaf 落地：image = base.main（z8ext 层全部在内），补零到合成长度；
   spaf 层写入按对账表裁决落地（预像匹配即写；失配位点由对账条目裁决，
   R4/R2 跳过、R7 无条件写；任何失配字节无条目覆盖或无归因即构建失败）。
3. 链：derive_chain + apply_chain（链首 0x4032E130 一个字、解栈跳板
   32 字节在尾部页 A +0x800、两级落空重编码与 card-wav id 迁移在层数据内）。
3b. N-RAW 快照重映射恢复（z8aio/nraw）：spaf blob 等价存储点 0x40F3D814 挂跳板，
   跳板在尾部页 A +0x840（40 字节）。
3c. spaf 默认全开跳板（z8aio/spaf_defaults）：AF 门控与菜单绘制/切换三处挂钩至
   尾部页 D +0x000（192 字节，延迟初始化 0xA03D49D04..0C）。
4. card-wav 层：in_main 同规则落地（链位幂等、身份跳过、BSS 直写）。
5. 单元与追加区落位：spaf core/arena 落在尾部页 A 到 C；card-wav 追加区（表 + 单元）
   去掉末尾 13 字节横幅后落在底座之后，之后零填充到页边界（tail.padding）。
5a. 延长可执行映射的终点（extend_exec_map）：card-wav 写入的记录（文件 VA
   0x44F16050）终点从 0x44F71000 延到 0x44F75000，尾部四页由此获得执行权限。
5b. 新 id 审计（H1）：复核 choose_free_id 与 assert_new_ids（含 21 个 card-wav id）。
5c. Live 录音保护（H2）：card-wav 单元 m2_api 的一条指令换成跳板入口，跳板在
   尾部页 A +0x880（z8aio/liveguard）。
5c2. card-wav 连拍修复（z8aio/cwburst）：m2_api 的两道 kind 门（只认 kind 6）
   扩展为原厂分派的循环连拍 kind 集合 {6,13,17,21,25}（位掩码 0x2222040，
   按快门音类型 A-E 索引），槽 kind 恢复实际值；尾段释放点从帘级 stop
   0x40F9D00C 迁到拍摄序列收尾 0x40F9D06C（唯一清 0xA03BC7014 的函数入口）。
   跳板在尾部页 D +0x200 起（详见 docs/analysis/cardwav-burst.md）。
   合成不写模型：模型由卡上文件提供。
6. 身份：stamp_identity 终写（Build ID 最后盖；横幅在镜像末尾 13 字节）。
6b. 构建期对账：分支距离、启动拷贝终点等于底座值、单写者与对账覆盖（L3）；底座完整性
   （合成镜像里与底座不同的字节都在登记写入或对账区间内，audit/base_integrity）、NFP 窗口完整性
   （NFP 的应用窗口和回退窗口里等于底座，对账位点除外，audit/nfp_windows）与自有单元只读
   （单元不写自己、不持有指向自己的 64 位字面量，指向自己的 adrp、adr 只在被剔除的直通桩组和
   逐字节钉定的位置，audit/units_readonly）、没有分支进入被剔除的直通桩组
   （assert_no_branch_into_stubs）。
6c. RAM 别名普查（M5）：自有代码与跳板不落入初始化数据段别名窗口，记录交叉引用；
   落在对账条目区间内、且写入一方是该条目当事方的写入单列为放行。
7. 重封与落盘：envelope.repack（变长模块、模块名 eg2070_0501p1.bi），全部校验通过
   后再清理并写出 out_dir。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import fixtures, tail, z8ext_base
from .audit.base_integrity import assert_base_integrity, reconciled_ranges
from .audit.intersect import pairwise_conflicts
from .audit.nfp_windows import assert_nfp_windows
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
from .audit.units_readonly import (
    PINNED_SELF_REFERENCES,
    assert_no_branch_into_stubs,
    assert_units_readonly,
    dropped_stub_offsets,
    dropped_stub_ranges,
)
from .chain import CARDWAV_ID_FIRST, CARDWAV_ID_LAST_EXCL, apply_chain, derive_chain
from .cwburst import (
    FRAME_STOP_HOOK_VA as CWBURST_FRAME_STOP_VA,
)
from .cwburst import (
    GATE1_VA as CWBURST_GATE1_VA,
)
from .cwburst import (
    GATE2_VA as CWBURST_GATE2_VA,
)
from .cwburst import (
    KIND_CONST_VA as CWBURST_KIND_CONST_VA,
)
from .cwburst import (
    SEQ_END_VA as CWBURST_SEQ_END_VA,
)
from .cwburst import apply_cwburst, assert_cwburst, derive_cwburst
from .envelope import repack
from .extbank import (
    assert_extbank_integrity,
    drop_carrier_repoints,
    neutralize_toggle_stub,
)
from .harvest.cardwav import class_table_copy_offset, harvest_cardwav
from .harvest.spaf import SpafLayer, harvest_spaf
from .identity import DEFAULT_VERSION, stamp_identity
from .liveguard import PATCH_ORIG, PATCH_VA, apply_liveguard, derive_liveguard
from .menus import (
    PASSTHROUGH_STUB_SIGNATURES,
    derive_menu_dispositions,
    drop_passthrough_hooks,
)
from .bird_spaf import BIRD_SPAF_OVERRIDE_SITES, apply_bird_spaf, derive_bird_spaf
from .nraw import apply_nraw, derive_nraw
from .relocate import RelocationPlan, relocate
from .rules import (
    Entry,
    UncoveredConflict,
    assert_coverage,
    assert_single_writer,
    conflict_spans,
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
# spaf 标题 id（沿用 r17 历史规则作保守兼容）。
# r31 起（No-Fenestra Pure EL1，r32 与 z8-extended 沿用）已移除全部 5 个 EL0 .wlm 模块页，此处仍保守保留 0xFAD
# （原 r17 模块页第 9 页序号 75，不超过 0xFFF），既避开 NFP v0.5.2 的区间 [0xC41, 0xCC0) 与 z8-extended
# 的保留区间（D24，见 audit/stringids.py），也避开 r17 固定串与模块控件区间（旧值 0xCB7）。构建期由
# choose_free_id 与 assert_new_ids 复核（见 compose 的「新 id 审计」）。
SPAF_NEW_ID = 0xFAD
MAIN_STOCK_LEN = 81_807_709
# 默认输出目录：build/aio-z8ext，与 docs/manual-verification.md 记的目录相同。
# 这里也是发布产物目录：scripts/build_release_patch.py 把补丁 Z_8_AIO_0501p1.patch 和 card-models.json
# 写在这里，tests/test_release_tool.py 与 tests/test_gui_controller.py 从这里读补丁。compose() 每次构建
# 先删掉输出目录，所以单独调用 compose() 之后要重新运行 scripts/build_release_patch.py，发布测试
# 才有补丁可读。build/aio 是 r32 底座时期的合成产物，没有测试读它。
DEFAULT_OUT = REPO_ROOT / "build" / "aio-z8ext"

# 启动拷贝终点位点（原厂 0x41184D8C）：mov x8,<终点>，之后把 ROM 的 0x40200000 起拷进 RAM 并改指。
# 原厂值 0x408BF8F0（零区起点），z8-extended 底座值 0x40C00000。整合项目的单元与跳板都在拷贝终点
# 以上原地执行，叠加层不得改动这个位点。
COPY_END_SITE = 0x41184D8C

# 有依据的多写者字节（VA，字节数，依据）。单写者断言对它们放行，其余字节恰一个终写者。
SANCTIONED_MULTI_WRITERS = [
    (0x4032E130, 4, "链首：z8ext 的钩字被链首字替换（与 card-wav 钩字同值）"),
    (0x40F3E78C, 4, "z8ext 的 N-RAW 钩字落在 spaf AF blob 内（R7），行为经 z8aio/nraw 跳板恢复"),
    (0x40F3D814, 4, "spaf blob 的存储指令被 z8aio/nraw 钩替换（R2）"),
    (0x40F39FE8, 4, "z8ext 的 bird-af VR 钩字落在 spaf AF blob 内（R7），调用迁至 0x40F39E80"),
    (0x40F39E80, 4, "spaf blob 的 VR 调用被 z8aio/bird_spaf 替换为 bl z8_bird_vr（R2）"),
    (0x40F3EDAC, 4, "z8ext 的 bird-af FTZ 限位器钩字落在 spaf AF blob 内（R7），调用迁至 0x40F3DC84"),
    (0x40F3DC84, 4, "spaf blob 的 FTZ 限位器调用被 z8aio/bird_spaf 替换为 bl z8_bird_limiter_there（R2）"),
    *(
        (va, 4, "spaf 的 AF 区域掩码已同时含单点 AF 与动态区域 S/M/L，覆盖 bird-af 钩子（R7）")
        for va in BIRD_SPAF_OVERRIDE_SITES
    ),
    (0x40F411E8, 4, "spaf blob 的 AF 门控读指令被 z8aio/spaf_defaults 钩替换（R2）"),
    (0x40F413B0, 4, "spaf blob 的菜单绘制比较指令被 z8aio/spaf_defaults 钩替换（R2）"),
    (0x40F41468, 4, "spaf blob 的菜单切换比较指令被 z8aio/spaf_defaults 钩替换（R2）"),
    (0x44F6C330, 4, "card-wav 单元指令被 z8aio/liveguard 钩替换（R2）"),
    (0x44F6C3D8, 4, "card-wav 单元 m2_api 的 cxx_pending kind 门被 z8aio/cwburst 换成集合测试跳板入口（R2）"),
    (0x44F6C44C, 4, "card-wav 单元 m2_api 的 bootstrap kind 门被 z8aio/cwburst 换成集合测试跳板入口（R2）"),
    (0x44F6C454, 4, "card-wav 单元 m2_api 的槽 kind 常量传播字被 z8aio/cwburst 恢复为 ldr w11,[x0]（R2）"),
    (0x40F9D00C, 4, "card-wav 的帘级 stop 钩字被 z8aio/cwburst 还原为原厂指令（R2，尾段释放点迁至 0x40F9D06C）"),
    (0x44F16060, 4, "可执行映射记录的终点字段：card-wav 写入 0x44F71000，z8aio/tail 把它延到 0x44F75000（R3，尾部层延长可执行映射）"),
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


def assert_copy_end(copy_end: int) -> None:
    """拷贝终点只能等于 z8-extended 底座的值 0x40C00000（z8ext_base.COPY_END_EXPECTED）。

    自有单元都在拷贝终点以上原地执行，不要求终点高于它们；叠加层改动这个位点
    （改小或改大）都让构建失败。
    """
    if copy_end != z8ext_base.COPY_END_EXPECTED:
        raise RuntimeError(
            f"boot copy end {copy_end:#x} differs from the base value "
            f"{z8ext_base.COPY_END_EXPECTED:#x}: overlays must not change the copy end site"
        )


def compose_whitelist() -> list[tuple[int, int]]:
    """单写者断言的白名单：身份位与有依据的多写者字节。

    镜像末尾 13 字节的横幅不在名单里：只有 identity 写它，它不是多写者区间，
    别的层写进去由单写者断言拒绝。"""
    wl = identity_whitelist()
    wl.extend((va - VA_BASE, va - VA_BASE + n) for va, n, _ in SANCTIONED_MULTI_WRITERS)
    return wl


def audit_applied(
    main_len: int,
    z8ext_ws,
    applied: dict[str, list[Write]],
    entries,
    whitelist: list[tuple[int, int]] | None = None,
) -> None:
    """构建期对账：单写者（每字节恰一个终写者，白名单除外）与交点全覆盖（每处交点恰一条处置）。

    z8ext_ws 是底座对原厂的差异，当事方名是 z8ext。"""
    import numpy as np

    if whitelist is None:
        whitelist = compose_whitelist()
    # 逐字节终写者。z8ext 的差异用掩码表示（不逐字节建 set）；叠加层写入用
    # owner-id 面板（int16，-1 表示未写）记账，只把出现第二个写者的字节展开成
    # owners 字典——语义与逐字节 set 记账等价（单写者字节入不入字典都不触发
    # 断言），大块的层写入不再逐字节建 set。
    base_diff = np.zeros(main_len, dtype=bool)
    for w in z8ext_ws:
        base_diff[w.offset : min(w.end, main_len)] = True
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
            base_seg = base_diff[w.offset:end]
            for arr_i in np.nonzero(conflict | base_seg)[0]:
                off = w.offset + int(arr_i)
                parties = owners.setdefault(off, set())
                parties.add(owner)
                other = int(seg[arr_i])
                if other >= 0 and other != oid:
                    parties.add(names[other])
                if base_seg[arr_i]:
                    parties.add("z8ext")
    assert_single_writer(owners, whitelist=whitelist)
    sets = {"z8ext": list(z8ext_ws)}
    for owner, writes in applied.items():
        sets[owner] = writes
    assert_coverage(entries, conflict_spans(pairwise_conflicts(sets)))


class _Reconciler:
    """对账表驱动的逐字节裁决：失配字节的覆盖条目决定写入的命运。

    归因核验（终审补全）：失配字节必须能归因到已知写者（底座写集
    或已落地的先序写入），否则即「前像漂移无主」——大范围 range: 条目
    罩不住的错误错配在此拦截。
    """

    def __init__(self, entries, base_ws: list) -> None:
        # base_ws 是底座写集（owner z8ext），只用于冲突归因。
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
            (w.offset, w.offset + len(w.new)) for w in base_ws
        ]

    def note_applied(self, w: Write) -> None:
        self._attributable.append((w.offset, w.offset + len(w.new)))

    def _attributed(self, off: int) -> bool:
        return any(lo <= off < hi for lo, hi in self._attributable)

    @staticmethod
    def _is_r4_identity(e: Entry | None) -> bool:
        return e is not None and e.rule == "R4" and "z8aio/identity" in e.parties

    def decide(self, image: bytearray, w: Write, owner: str) -> str:
        """applied / idempotent / skip；失配无覆盖或无归因即抛错。"""
        cur = bytes(image[w.offset : w.offset + len(w.new)])
        if cur == w.new:
            return "idempotent"
        if cur == w.old:
            # R4 身份区非 identity 写者：整写入落入身份区且 owner 属于覆盖条目 parties
            # 时跳过（防止 0xEB2A01 命中前像落入 applied，同时保留 cur == w.new 优先分支
            # 以保全 CardWAV 的 3 个幂等身份字节）；非 party 或部分跨边界交叠则抛错。
            if owner != "z8aio/identity" and w.new:
                offs = range(w.offset, w.offset + len(w.new))
                entries_hit = [self.byte_entry.get(off) for off in offs]
                id_hits = [self._is_r4_identity(e) for e in entries_hit]
                if all(id_hits):
                    for off, e in zip(offs, entries_hit, strict=True):
                        assert e is not None
                        if owner not in e.parties:
                            raise UncoveredConflict(
                                f"{owner} write ({w.tag}) in R4 identity region at "
                                f"{hex(VA_BASE + off)} ruled by entry without {owner} "
                                f"in parties ({e.site})"
                            )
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
                    "is not attributable to any known writer (z8ext or "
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
            if owner != "z8aio/identity":
                for off in range(w.offset, w.offset + len(w.new)):
                    if self._is_r4_identity(self.byte_entry.get(off)):
                        raise UncoveredConflict(
                            f"{owner} write ({w.tag}) with R7 conflict overlaps R4 identity "
                            f"region at {hex(VA_BASE + off)}"
                        )
            return "applied"  # 语义取舍：本层无条件获胜
        if rules <= {"R4", "R2"}:
            return "skip"  # 单写者保底座 / 链管辖
        raise UncoveredConflict(
            f"{owner} write ({w.tag}) has mixed rulings {sorted(rules)}"
        )


def _register(bucket: dict[str, list[Write]], owner: str, w: Write) -> None:
    bucket.setdefault(owner, []).append(w)


def extend_exec_map(image: bytearray) -> None:
    """步骤 5a：把 card-wav 可执行映射记录的终点从 0x44F71000 延到 0x44F75000。

    记录在文件 VA 0x44F16050（RAM 0xA02AAB050），32 字节，格式 <IIQQQ。写入前逐字节核对前像
    等于 tail.EXEC_MAP_PREIMAGE（card-wav 写入的记录），不等就抛 RuntimeError，消息带记录地址，
    一个字节都不写。镜像比记录短时读到的字节不等，同样拒绝。然后写入 tail.EXEC_MAP_POSTIMAGE，
    并核对写入结果。RAM 0xA02AAB120 处的只读资源区终点不在本函数的处理范围，这里不动它。
    """
    off = tail.EXEC_MAP_VA - VA_BASE
    end = off + len(tail.EXEC_MAP_PREIMAGE)
    found = bytes(image[off:end])
    if found != tail.EXEC_MAP_PREIMAGE:
        raise RuntimeError(
            f"executable map record at {tail.EXEC_MAP_VA:#x} is not the card-wav record "
            f"that ends at 0x44F71000: found {len(found)} bytes {found.hex()}, expected "
            f"{len(tail.EXEC_MAP_PREIMAGE)} bytes {tail.EXEC_MAP_PREIMAGE.hex()}"
        )
    image[off:end] = tail.EXEC_MAP_POSTIMAGE
    if bytes(image[off:end]) != tail.EXEC_MAP_POSTIMAGE:
        raise RuntimeError(
            f"executable map record at {tail.EXEC_MAP_VA:#x} does not hold the extended "
            f"record after the write"
        )


def _branch_target(word: int, pc: int) -> int | None:
    """b、bl 的目标地址（字的位 26 到 31 是 0x05 或 0x25）；其他字返回 None。"""
    if (word >> 26) & 0x3F not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def assert_branches_in_range(hooks: list[tuple[int, int]], units: list[tuple[int, bytes]]) -> None:
    """构建期断言：自有单元相关的每条 b、bl 距离都小于 128 MiB。

    hooks 是 (挂钩点 VA, 挂钩字)：各层写进镜像的跳转，每处必须是一条 b 或 bl，从挂钩点到它的
    目标要可达。units 是 (单元 VA, 单元字节)：单元里每条 4 字节对齐的 b、bl 从它自己的地址到
    目标要可达。tail.assert_branch_range 在距离达到 128 MiB 时抛 ValueError，消息带两个地址。
    """
    for hook_va, hook_word in hooks:
        target = _branch_target(hook_word, hook_va)
        if target is None:
            raise RuntimeError(f"hook word {hook_word:#010x} at {hook_va:#x} is not a b or bl")
        tail.assert_branch_range(hook_va, target)
    for unit_va, body in units:
        for off in range(0, len(body) - 3, 4):
            word = struct.unpack_from("<I", body, off)[0]
            target = _branch_target(word, unit_va + off)
            if target is not None:
                tail.assert_branch_range(unit_va + off, target)


def _shim_write(
    image: bytearray, owner: str, unit: str, va: int, body: bytes, tag: str
) -> Write:
    """核对一段自有跳板落在尾部布局给它安排的单元里，返回登记用的写入。

    va 必须等于 tail.UNITS[unit] 的地址，body 不得长于该单元。写入之后镜像在 [va, va+len(body))
    上的字节必须等于 body：镜像短于跳板地址时，apply_* 的切片写入会把跳板追加到镜像末尾，
    这里能发现。前像记零：尾部四页来自零填充，落位之前各 derive_* 已核对落位区是零。
    """
    unit_va, unit_len = tail.UNITS[unit]
    if va != unit_va:
        raise RuntimeError(
            f"{tag} is placed at {va:#x}; the tail layout puts unit {unit} at {unit_va:#x}"
        )
    if len(body) > unit_len:
        raise RuntimeError(
            f"{tag} is {len(body)} bytes; tail unit {unit} holds {unit_len} bytes"
        )
    off = va - VA_BASE
    if bytes(image[off : off + len(body)]) != body:
        raise RuntimeError(f"{tag} is not in the image at {va:#x} after apply")
    return Write(off, b"\x00" * len(body), body, owner, tag)


def compose(
    out_dir: Path = DEFAULT_OUT,
    version: str = DEFAULT_VERSION,
) -> ComposeResult:
    """全流水线合成；任何前像/裁决不变式不符即抛错（不产半成品包）。

    合成不写模型：模型由卡上文件提供。
    """
    out_dir = Path(out_dir)

    # ---------- 0) 尾部布局 ----------
    tail.assert_layout()

    # ---------- 输入 ----------
    stock = fixtures.ensure_stock_main().read_bytes()
    base_res = z8ext_base.reproduce_z8ext_base()
    base = base_res.main.read_bytes()
    z8ext_base.assert_base_shape(base)
    # 两个 live 符号的地址每次构建从底座产物核对：runtime 0x4019F020、wanted 0x4019FB0C
    z8ext_base.assert_live_symbols(z8ext_base.payload_symbols(base_res.payload_elf))
    if len(base) != tail.IMAGE_LEN - tail.GROWTH:
        raise RuntimeError(
            f"base MAIN is {len(base)} bytes; the tail layout expects "
            f"{tail.IMAGE_LEN - tail.GROWTH} bytes ({tail.IMAGE_LEN} - {tail.GROWTH})"
        )
    banks = json.loads(base_res.manifest.read_text(encoding="utf-8"))["plan"]["banks"]
    stock_pkg = fixtures.STOCK_PACKAGE.read_bytes()
    z8ext_ws = diff_images(stock, base, "z8ext")

    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")
    reconciler = _Reconciler(entries, z8ext_ws)

    # ---------- 1) spaf 变换：harvest → id 迁移 → 换窗 → 菜单剔钩 ----------
    spaf = harvest_spaf()
    tps = enumerate_id_touchpoints(spaf, target_id=3137)
    spaf = migrate_id(spaf, old=3137, new=SPAF_NEW_ID, touchpoints=tps)
    # 换窗：窗口是尾部四页，core 在页 A 起，arena 在页 B 起。地址取自 tail.UNITS。
    core_va, arena_va = tail.UNITS["spaf-core"][0], tail.UNITS["spaf-arena"][0]
    window = tail.spaf_window()
    plan = RelocationPlan(
        core=(core_va - VA_BASE, core_va),
        arena=(arena_va - VA_BASE, arena_va),
        window=(window[0] - VA_BASE, window[1] - VA_BASE),
    )
    for name in ("core", "arena"):
        got, want = len(spaf.units[name].data), tail.UNITS[f"spaf-{name}"][1]
        if got != want:
            raise RuntimeError(
                f"spaf {name} unit is {got} bytes; tail unit spaf-{name} holds {want} bytes"
            )
    spaf: SpafLayer = relocate(spaf, plan)

    menu_disp = derive_menu_dispositions(base, stock, spaf, banks)
    spaf, dropped_hooks = drop_passthrough_hooks(spaf, menu_disp)

    # ---------- 1b) extbank 修复：carrier 重定向剔除 + 保存桩事务作废 ----------
    # 先剔除 4 条 carrier 数据字（两个原厂 DS 条目的 storage/模板字段回归原厂），
    # 再把保存桩内「借用 id 记录掩码值」的事务三连作废（acquire 恒 NULL）。
    # 顺序不可对调：作废发生在换窗重编码之后的 arena 单元上。
    spaf, dropped_carriers = drop_carrier_repoints(spaf)
    spaf, stub_neutralized = neutralize_toggle_stub(spaf)

    # ---------- 2) 镜像 = 底座，补零到合成长度；spaf 层按对账落地 ----------
    # 短镜像的问题：各 derive_* 从镜像读跳板落位区做零检查，镜像短于跳板地址时读到的是
    # 空切片，检查空过，apply_* 的切片写入会把跳板追加到镜像末尾。所以读完底座立刻补零到
    # tail.IMAGE_LEN：尾部四页此刻全是零，之后的读写都在镜像内。
    image = bytearray(base)
    image.extend(bytes(tail.IMAGE_LEN - len(image)))
    if len(image) != tail.IMAGE_LEN or VA_BASE + len(image) != tail.TAIL_END:
        raise RuntimeError(f"image length {len(image)} does not end at {tail.TAIL_END:#x}")
    applied: dict[str, list[Write]] = {}
    skipped: dict[str, list[Write]] = {}
    idempotent: dict[str, list[Write]] = {}
    # 32 条直通桩钩剔除全部入 skipped 登记；extbank 剔除的 4 条 carrier 补丁同登记
    for h in dropped_hooks:
        _register(skipped, "spaf", h)
    for w in dropped_carriers:
        _register(skipped, "spaf", w)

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

    # ---------- 3) 链 ----------
    cardwav = harvest_cardwav()
    shim_va = tail.UNITS["chain-shim"][0]
    # H1（底座字断言）在 derive_chain 内执行：此时 spaf 的写入已落到内存镜像，尚未写盘。
    # spaf 不触碰 0x4032E134（文件偏移 0x1CE134），所以这条断言等价于核对底座本身。
    spec = derive_chain(bytes(image), spaf, cardwav, shim_va)
    apply_chain(image, spaf, cardwav, spec)
    shim_w = _shim_write(
        image, "z8aio/chain", "chain-shim", spec.shim_va, spec.shim, "chain-shim"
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
    nraw_hook_w = Write(
        nraw_hook_off,
        nraw_hook_pre,
        struct.pack("<I", nraw_spec.hook_word),
        "z8aio/nraw",
        "nraw-hook",
    )
    nraw_shim_w = _shim_write(
        image, "z8aio/nraw", "nraw-shim", nraw_spec.shim_va, nraw_spec.shim, "nraw-shim"
    )
    for w in (nraw_hook_w, nraw_shim_w):
        _register(applied, "z8aio/nraw", w)
        reconciler.note_applied(w)

    # ---------- 3b2) bird-af-menu × spaf 调用重定位与门控校验 ----------
    bird_spaf_spec = derive_bird_spaf(stock, base, bytes(image))
    bird_spaf_pres = [
        bytes(image[h.moved_va - VA_BASE : h.moved_va - VA_BASE + 4])
        for h in bird_spaf_spec.hooks
    ]
    apply_bird_spaf(image, bird_spaf_spec)
    for h, pre in zip(bird_spaf_spec.hooks, bird_spaf_pres, strict=True):
        bw = Write(
            h.moved_va - VA_BASE,
            pre,
            struct.pack("<I", h.hook_word),
            "z8aio/bird_spaf",
            h.tag,
        )
        _register(applied, "z8aio/bird_spaf", bw)
        reconciler.note_applied(bw)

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
    sd_shim_w = _shim_write(
        image,
        "z8aio/spaf_defaults",
        "spaf-defaults-shim",
        spaf_defaults_spec.shim_va,
        spaf_defaults_spec.shim,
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
    # 镜像已在步 2 补零到合成长度。这里先核对落位区是零，再写入。
    for name in ("core", "arena"):
        u = spaf.units[name]
        region = bytes(image[u.file_offset : u.file_offset + len(u.data)])
        if any(region):
            raise RuntimeError(
                f"spaf {name} window not zero before placement at {hex(u.file_offset)}"
            )
        image[u.file_offset : u.file_offset + len(u.data)] = u.data
        unit_w = Write(u.file_offset, b"\x00" * len(u.data), u.data, "spaf", f"unit:{name}")
        _register(applied, "spaf", unit_w)
        reconciler.note_applied(unit_w)
    # card-wav 追加区：表区与代码单元照写，末尾的 13 字节横幅不写（横幅改在镜像
    # 末尾，由身份层终写）。card-wav 追加区的末尾必须正好是 tail.CARDWAV_APPEND_END。
    appended: list[Write] = []
    for w in cardwav.appended:
        new = w.new
        if w is cardwav.appended[-1]:
            banner, new = new[-tail.BANNER_LEN :], new[: -tail.BANNER_LEN]
            if not banner.startswith(b"Ver.") or not banner.endswith(b"\x00"):
                raise RuntimeError(
                    f"card-wav appended area does not end with a {tail.BANNER_LEN}-byte "
                    f"banner: {banner!r}"
                )
        appended.append(Write(w.offset, b"", new, "cardwav", w.tag))
    for w in appended:
        region = bytes(image[w.offset : w.offset + len(w.new)])
        if any(region):
            raise RuntimeError(
                f"card-wav appended region not zero at {hex(w.offset)} ({w.tag})"
            )
        image[w.offset : w.offset + len(w.new)] = w.new
        _register(applied, "cardwav", w)
        reconciler.note_applied(w)
    appended_end = max(w.end for w in appended)
    if appended_end != tail.CARDWAV_APPEND_END - VA_BASE:
        raise RuntimeError(
            f"card-wav appended area ends at {VA_BASE + appended_end:#x}; the tail layout "
            f"expects {tail.CARDWAV_APPEND_END:#x}"
        )
    # 镜像增长的算术：底座 + card-wav 追加区 + 零填充 + 四页 = 合成长度
    grown_to = appended_end + len(tail.padding(appended_end)) + (tail.TAIL_END - tail.PAGE_A)
    if grown_to != len(image):
        raise RuntimeError(
            f"image growth gives {grown_to} bytes, the image holds {len(image)}"
        )

    # ---------- 5a) 延长可执行映射的终点 ----------
    extend_exec_map(image)
    exec_map_w = Write(
        tail.EXEC_MAP_VA - VA_BASE + 0x10,
        tail.EXEC_MAP_PREIMAGE[0x10:0x14],
        tail.EXEC_MAP_POSTIMAGE[0x10:0x14],
        "z8aio/tail",
        "exec-map-end",
    )
    _register(applied, "z8aio/tail", exec_map_w)
    reconciler.note_applied(exec_map_w)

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
    assert_new_ids(
        image,
        SPAF_NEW_ID,
        range(cw_lo, cw_hi),
        class_table_copy_offset(cardwav, stock),
        expected_cardwav_count=CARDWAV_ID_LAST_EXCL - CARDWAV_ID_FIRST,
    )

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
    lg_shim = _shim_write(
        image, "z8aio/liveguard", "liveguard-shim", liveguard.shim_va, liveguard.shim, "liveguard-shim"
    )
    for w in (lg_hook, lg_shim):
        _register(applied, "z8aio/liveguard", w)
        reconciler.note_applied(w)

    # ---------- 5c2) card-wav 连拍修复（kind 集合 + 尾段释放点） ----------
    # 两道 kind 门（cmp x8,#6）换成集合测试跳板、槽 kind 常量恢复源码语义；
    # 帘级 stop 钩位还原为原厂指令，序列收尾位点（唯一清 0xA03BC7014 的函数入口）
    # 挂释放跳板。见 z8aio/cwburst.py 与 docs/analysis/cardwav-burst.md。
    cwburst_spec = derive_cwburst(bytes(image), stock)
    apply_cwburst(image, cwburst_spec)
    for va, pre, word, tag in (
        (CWBURST_GATE1_VA, cwburst_spec.gate1_pre, cwburst_spec.gate1_word, "cwburst-gate1"),
        (CWBURST_GATE2_VA, cwburst_spec.gate2_pre, cwburst_spec.gate2_word, "cwburst-gate2"),
        (CWBURST_KIND_CONST_VA, cwburst_spec.kind_const_pre, cwburst_spec.kind_const_word, "cwburst-slot-kind"),
        (CWBURST_FRAME_STOP_VA, cwburst_spec.frame_stop_pre, cwburst_spec.frame_stop_stock_word, "cwburst-frame-stop-revert"),
        (CWBURST_SEQ_END_VA, cwburst_spec.seq_end_pre, cwburst_spec.seq_end_word, "cwburst-seq-end"),
    ):
        cw_w = Write(va - VA_BASE, struct.pack("<I", pre), struct.pack("<I", word), "z8aio/cwburst", tag)
        _register(applied, "z8aio/cwburst", cw_w)
        reconciler.note_applied(cw_w)
    cw_shims: list[tuple[int, bytes]] = []
    for shim_va, shim, unit, tag in (
        (cwburst_spec.shim_a_va, cwburst_spec.shim_a, "cwburst-shim-a", "cwburst-shim-a"),
        (cwburst_spec.shim_b_va, cwburst_spec.shim_b, "cwburst-shim-b", "cwburst-shim-b"),
        (cwburst_spec.shim_c_va, cwburst_spec.shim_c, "cwburst-shim-c", "cwburst-shim-c"),
    ):
        cw_shim_w = _shim_write(image, "z8aio/cwburst", unit, shim_va, shim, tag)
        _register(applied, "z8aio/cwburst", cw_shim_w)
        reconciler.note_applied(cw_shim_w)
        cw_shims.append((shim_va, shim))

    # ---------- 5d) 模型 ----------
    # 合成不写模型：模型由卡上文件提供。

    # ---------- 6) 身份终写（Build ID 最后盖）----------
    # 横幅在镜像末尾 13 字节，也就是尾部页 D 的末尾（tail.BANNER_VA）。
    tail_lo = len(image) - tail.BANNER_LEN
    if tail_lo != tail.BANNER_VA - VA_BASE:
        raise RuntimeError(f"image end {VA_BASE + len(image):#x} does not end with the tail banner")
    pre_tail = bytes(image[tail_lo:])
    build_id = stamp_identity(image, version=version)
    for off, n, tag, old_bytes in (
        (0xEB29FC, 12, "identity:pub_ver", base[0xEB29FC : 0xEB29FC + 12]),
        (0x14EAA90, 9, "identity:runtime", base[0x14EAA90 : 0x14EAA90 + 9]),
        (0x4E04954, 9, "identity:trailer", base[0x4E04954 : 0x4E04954 + 9]),
        (0x9E060, 4, "identity:build_id", base[0x9E060 : 0x9E060 + 4]),
        (tail_lo, tail.BANNER_LEN, "identity:tail_banner", pre_tail),
    ):
        _register(
            applied,
            "z8aio/identity",
            Write(
                off, old_bytes, bytes(image[off : off + n]),
                "z8aio/identity", tag,
            ),
        )

    # ---------- 6b) 构建期对账 ----------
    # 分支距离：各层的挂钩点到跳板、自有单元里的每条 b、bl 到目标，都小于 128 MiB。
    cw_unit_w = cardwav.appended[1]
    assert_branches_in_range(
        [
            (0x4032E130, spec.head_word),
            (VA_BASE + cw_unit_w.offset + spec.cardwav_miss[0], spec.cardwav_miss[1]),
            (spaf.units["core"].va + spec.spaf_miss[0], spec.spaf_miss[1]),
            (nraw_spec.hook_va, nraw_spec.hook_word),
            *((h.moved_va, h.hook_word) for h in bird_spaf_spec.hooks),
            (liveguard.hook_va, liveguard.hook_word),
            *((hook_va, hook_word) for hook_va, _orig, hook_word, _tag in spaf_defaults_spec.hooks),
            (CWBURST_GATE1_VA, cwburst_spec.gate1_word),
            (CWBURST_GATE2_VA, cwburst_spec.gate2_word),
            (CWBURST_SEQ_END_VA, cwburst_spec.seq_end_word),
        ],
        [
            (spaf.units["core"].va, spaf.units["core"].data),
            (spec.shim_va, spec.shim),
            (nraw_spec.shim_va, nraw_spec.shim),
            (spaf_defaults_spec.shim_va, spaf_defaults_spec.shim),
            (liveguard.shim_va, liveguard.shim),
            *cw_shims,
        ],
    )
    # 启动拷贝终点：叠加层不改底座的值。
    assert_copy_end(copy_end_unchanged(base, image))
    audit_applied(len(image), z8ext_ws, applied, entries)
    # 底座完整性与 NFP 窗口完整性：对账区间放行的条件是区间里与底座不同的字节都在登记
    # 写入内。登记写入与 audit_applied 看到的是同一份（applied）。
    registered = [w for writes in applied.values() for w in writes]
    reconciled = reconciled_ranges(image, base, entries, registered)
    base_integrity = assert_base_integrity(image, base, registered, reconciled)
    nfp_report = assert_nfp_windows(image, base, reconciled)
    # 自有单元只读：换窗之后的 spaf core 与 arena。指向单元内部的 adrp、adr
    # 只在被剔除的直通桩组里放行（偏移从 menus.PASSTHROUGH_STUB_SIGNATURES 推出），另有逐字节钉定的一条。
    units_report = assert_units_readonly(
        spaf.units,
        {"core": dropped_stub_offsets(PASSTHROUGH_STUB_SIGNATURES)},
        PINNED_SELF_REFERENCES,
    )
    # 分支不进桩：直通桩随钩子剔除后不可达，合成镜像里不得还有分支以它们为目标。
    # 桩组的地址是 core 的合成地址（页 A 起）加各组的偏移。
    assert_no_branch_into_stubs(
        image, dropped_stub_ranges(PASSTHROUGH_STUB_SIGNATURES, spaf.units["core"].va)
    )
    # extbank 终检：两个条目表字段与原厂逐字节一致、保存桩 acquire 位已作废
    assert_extbank_integrity(bytes(image), stock, spaf)
    # cwburst 终检：五处补丁字与三段跳板就位、帘级 stop 位点已还原原厂
    cwburst_report = assert_cwburst(bytes(image), stock)

    # ---------- 6c) RAM 别名普查（M5）----------
    # 自有代码与跳板不得落在初始化数据段的别名窗口 [0x4B13000, 0x4DC0000) 内；
    # 普查各层落在窗口内的写入与指向窗口内单元的交叉引用，结果写进 report.json。
    # 落在对账条目区间内的写入（可执行映射记录）按 audit/ramalias 的放行规则单列为放行写入。
    own_ranges = [(u.file_offset, u.file_offset + len(u.data)) for u in spaf.units.values()]
    for shim_va, shim in (
        (spec.shim_va, spec.shim),
        (nraw_spec.shim_va, nraw_spec.shim),
        (spaf_defaults_spec.shim_va, spaf_defaults_spec.shim),
        (liveguard.shim_va, liveguard.shim),
        *cw_shims,
    ):
        own_ranges.append((shim_va - VA_BASE, shim_va - VA_BASE + len(shim)))
    own_ranges += [(w.offset, w.offset + len(w.new)) for w in appended]
    assert_no_alias_placement(own_ranges)
    alias: AliasCensus = ram_alias_census(bytes(image), {**applied, "z8ext": z8ext_ws}, entries)

    # ---------- 7) 重封 ----------
    main_bytes = bytes(image)
    pkg_bytes = repack(main_bytes, stock_pkg, version=version)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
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
        "schema": "z8aio-compose/v2",
        "version": version,
        "build_id": hex(build_id),
        "main_sha256": result.main_sha256,
        "package_sha256": result.package_sha256,
        "main_len": len(main_bytes),
        "package_len": len(pkg_bytes),
        "base": {
            "identity": z8ext_base.BASE_IDENTITY,
            "main_sha256": base_res.main_sha256,
            "build_id": hex(base_res.build_id),
        },
        "tail": {
            "pages": [hex(tail.PAGE_A), hex(tail.TAIL_END)],
            "cardwav_append_end": hex(tail.CARDWAV_APPEND_END),
            "banner": hex(tail.BANNER_VA),
        },
        "exec_map": {
            "va": hex(tail.EXEC_MAP_VA),
            "preimage": tail.EXEC_MAP_PREIMAGE.hex(),
            "postimage": tail.EXEC_MAP_POSTIMAGE.hex(),
        },
        "windows": {
            "core": [hex(plan.core[0]), hex(plan.core[1])],
            "arena": [hex(plan.arena[0]), hex(plan.arena[1])],
            "shim": hex(spec.shim_va),
        },
        "chain": {
            "site": hex(0x4032E130),
            "cardwav_entry": hex(spec.cardwav_entry),
            "spaf_entry": hex(spec.spaf_entry),
            "z8ext_handler": hex(spec.base_handler),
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
        "models": "card-file scheme",
        "extbank": {
            "dropped_carriers": [
                {"offset": hex(w.offset), "len": len(w.new), "tag": w.tag}
                for w in dropped_carriers
            ],
            "toggle_stub_neutralized": stub_neutralized,
        },
        "cwburst": cwburst_report,
        "base_integrity": base_integrity,
        "nfp_windows": nfp_report,
        "units_readonly": units_report,
        "ram_alias": {
            "window": [hex(INIT_DATA_OFF), hex(INIT_DATA_END), hex(INIT_DATA_VA)],
            "window_bytes": alias.window_bytes,
            "references": alias.references,
            "sanctioned": {
                owner: [[hex(s), hex(e)] for s, e in ranges]
                for owner, ranges in sorted(alias.sanctioned.items())
            },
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
