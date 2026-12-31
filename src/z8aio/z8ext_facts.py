"""z8-extended C 4.71 底座的固定事实和盘点表。

Plan A 之后的每一层都以这份底座为准。本模块把底座上必须成立的事实写成常量，给出核对它们的函数，
并把底座的现状汇总成一份可以重复生成的盘点表。本模块只读，不改任何文件。

做法：
1. SITES 是 ModFusion 各层用到的位点，每项带 VA、宽度和期望状态。STOCK 表示底座在这一处等于原厂，
   CHANGED 表示底座改过这一处。REGIONS 是必须与原厂逐字节相同的区域。
2. assert_pinned_facts(stock, base) 逐项核对 SITES 和 REGIONS，第一处不符就抛 AssertionError，消息带名字和 VA。
3. zero_runs(main, lo_va, hi_va, min_bytes) 找出一段窗口里长度够的零字节连续区。nfp_windows(bundle_dir)
   读 NFP 重定位包 manifest 里的应用窗口和回退窗口。
4. dropped_hook_status 说明一个位点在底座上等于原厂还是已改，已改时给出覆盖它的 bank。
   spaf_dropped_hooks_status 用 menus.py 剔除钩子的同一条规则取出 32 个钩子，逐个调用它。
5. text_handler_ranges 和 ext_menu_id_literals 从指令的立即数解码出 z8-extended 用的字符串 id。
   nfp_string_range 读上游源码里定义 STRING_ENTRIES 的那一行。
6. receipt_hooks 读底座构建的两份回执里的钩子。changed_bytes 和 bank_diff 统计底座与原厂的差异。
7. inventory() 汇总以上各项，render_markdown() 把结果写成中文表格。两者都不写时间戳和随机器
   变化的路径（调查报告 agent-a 的 /tmp/opencode/agent-a/report.md 是固定的本机路径，照写），
   同样的输入得到同样的输出。
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np

from . import menus, z8ext_base, z8ext_nfp
from .harvest.spaf import harvest_spaf

VA_BASE = 0x40160000

# 生成的两个文件的名字，相对输出目录。
INVENTORY_MD = "base-z8ext-c471-inventory.md"
INVENTORY_JSON = "base-z8ext-c471-inventory.json"

# 名字到 (VA, 宽度, 期望状态)。宽度是比较的字节数。
SITES: dict[str, tuple[int, int, str]] = {
    # card-wav（已内建于 z8-extended 底座）的位点：13 处已挂钩，bss-size-field 与旧 cxx-stop 保持原厂。
    "cardwav-api": (0x40E3133C, 4, "CHANGED"),
    "cardwav-pcm": (0x40D23C4C, 4, "CHANGED"),
    "cardwav-flags": (0x40F9C5CC, 4, "CHANGED"),
    "cardwav-terminal": (0x40F9CDA0, 4, "CHANGED"),
    "cardwav-fast-timer": (0x40F9CC64, 4, "CHANGED"),
    "cardwav-composite": (0x40F9CFA4, 4, "CHANGED"),
    "cardwav-cxx-stop": (0x40F9D00C, 4, "STOCK"),
    "cardwav-notice-sync": (0x40E35420, 4, "CHANGED"),
    "cardwav-notice-async": (0x40E35590, 4, "CHANGED"),
    "cwburst-release": (0x40F9D06C, 4, "CHANGED"),
    "bss-size-field": (0x401680E8, 8, "STOCK"),
    "cardwav-menu-ptr-1": (0x43D9EE68, 8, "CHANGED"),
    "cardwav-menu-ptr-2": (0x43D9EE88, 8, "CHANGED"),
    "cardwav-menu-ptr-3": (0x43D9EF28, 8, "CHANGED"),
    "cardwav-outer-text-bl": (0x405A5618, 4, "CHANGED"),
    # spaf 和 extbank 的位点。
    "spaf-eq-store": (0x40F3D814, 4, "STOCK"),
    "spaf-blob-exit": (0x40F4101C, 4, "STOCK"),
    "spaf-defaults-hook-1": (0x40F411E8, 4, "STOCK"),
    "spaf-defaults-hook-2": (0x40F413B0, 4, "STOCK"),
    "spaf-defaults-hook-3": (0x40F41468, 4, "STOCK"),
    "extbank-ds-1": (0x4400B838, 4, "STOCK"),
    "extbank-ds-2": (0x44013788, 4, "STOCK"),
    "extbank-table": (0x4400A5C0, 4, "STOCK"),
    "extbank-acquire": (0x41014524, 4, "STOCK"),
    "spaf-defaults-switch-1": (0x4327A528, 4, "STOCK"),
    "spaf-defaults-switch-2": (0x4327A92C, 4, "STOCK"),
    "chain-continuation": (0x4032E134, 4, "STOCK"),
    "about-dispatch": (0x403AF654, 4, "STOCK"),
    # 底座改过的位点。loader-copy-end 的 8 字节是两条指令（movz 加 movk）。
    "chain-head": (0x4032E130, 4, "CHANGED"),
    "nraw-site": (0x40F3E78C, 4, "CHANGED"),
    "about-lookup": (0x403DB694, 4, "CHANGED"),
    "z8ext-dispatch": (0x40D60EC8, 4, "CHANGED"),
    "liveguard-dispatch": (0x40E30E3C, 4, "CHANGED"),
    "imenu-tile": (0x404CC4C8, 4, "CHANGED"),
    "imenu-banner": (0x404D3128, 4, "CHANGED"),
    "live-writer": (0x40EA3638, 4, "CHANGED"),
    "loader-copy-end": (0x41184D8C, 8, "CHANGED"),
}

# 名字到 (VA, 长度)。每个区域都必须与原厂逐字节相同。
# main-tail-without-identity 是底座末尾 48,568 字节里去掉末尾 9 字节身份（"04.71.p3\0"）的部分，
# 所以它止于 0x44F64954。
REGIONS: dict[str, tuple[int, int]] = {
    "qdata-vehicle": (0x41D10E30, 1_042_864),
    "qdata-animal": (0x41E0F7E0, 1_083_248),
    "pcnnp-700": (0x42030000, 0x140000),
    "pcnnp-740": (0x421F0000, 0x120000),
    "pcnnp-744": (0x42310000, 0x180000),
    "pcnnp-750": (0x42490000, 0x120000),
    "pcnnp-754": (0x425B0000, 0x180000),
    "pcnnp-descriptor-table": (0x44C7E258, 216),
    "label-class-table": (0x4320A3CC, 0xC40),
    "menus-window": (0x403AF53C, 0x2000),
    "main-tail-without-identity": (0x44F58BA5, 48_559),
}

# live_ui_menu_text 的两条区间判断位于 CHAIN_HANDLER_VA 的序言内，按指令模式扫描（最多前 32 条）。
TEXT_HANDLER_PROLOGUE_WORDS = 32

# 扩展菜单 bank 的范围和要收集的字符串 id 范围。
EXT_MENU_BANK = (0x401B0000, 0x401E1000)
EXT_MENU_ID_RANGE = (0x1F00, 0x1FFF)

# 盘点零区的窗口（原厂引导拷贝终点到底座的拷贝终点）和一页的字节数。
ZERO_RUN_WINDOW = (0x408BF8F0, 0x40C00000)
PAGE = 4096

# AArch64 指令字的匹配规则，都是 32 位（w 寄存器）的形式：
#   movn w8, #imm：imm16 在位 20:5，Rd 在位 4:0。值是 -(imm + 1)，所以区间起点是 imm + 1。
#   movz wN, #imm：同上，Rd 任意。
#   add w8, wN, w8：Rm 在位 20:16，imm6 在位 15:10，Rn 在位 9:5。固定 Rm = 8、Rd = 8、不移位
#     （imm6 = 0），只有 Rn 任意。add w8, w8, wN 不匹配。底座上这四处都是 add w8, w22, w8（0x0B0802C8）。
#   cmp w8, #imm12：imm12 在位 21:10，Rn 在位 9:5。带 lsl #12 的形式不匹配。
_MOVN_W8_MASK = 0xFFE0001F
_MOVN_W8_VALUE = 0x12800008
_MOVZ_W_MASK = 0xFFE00000
_MOVZ_W_VALUE = 0x52800000
_ADD_W8_MASK = 0xFFFFFC1F
_ADD_W8_VALUE = 0x0B080008
_CMP_W8_MASK = 0xFFC003FF
_CMP_W8_VALUE = 0x7100011F

_STRING_ENTRIES_LINE = re.compile(r"^STRING_ENTRIES\s*=")
_NUMBER_PAIR = re.compile(r"(\d+)\.\.(\d+)")

# 两份回执相对底座目录的路径，以及每个钩子里位点地址的键名。
_RECEIPTS = (
    ("stage0", Path("stage0") / "cardslot" / "manifest.json", "entry"),
    ("stage2", Path("stage2") / "stage2-portrait.json", "address"),
)


def _bytes_at(image: bytes | bytearray, va: int, length: int) -> bytes:
    """返回 image 里 VA 起 length 个字节。VA 或末尾超出镜像时抛 ValueError，消息带 VA。"""
    offset = va - VA_BASE
    if length < 0 or offset < 0 or offset + length > len(image):
        raise ValueError(
            f"{hex(va)}: the image does not hold {length} bytes at this VA"
        )
    return bytes(image[offset : offset + length])


def _word_at(image: bytes | bytearray, va: int) -> int:
    """返回 image 里 VA 处的 32 位小端字。"""
    return int.from_bytes(_bytes_at(image, va, 4), "little")


def _u8(image: bytes | bytearray) -> np.ndarray:
    """image 的 uint8 数组。image 是 bytes 时不复制。"""
    return np.frombuffer(
        image if isinstance(image, bytes) else bytes(image), dtype=np.uint8
    )


def _va(value: int | str) -> int:
    """把地址变成整数：整数原样返回，字符串按十六进制解析（大小写都可以）。"""
    return value if isinstance(value, int) else int(value, 16)


def _diff_mask(stock: bytes | bytearray, base: bytes | bytearray) -> np.ndarray:
    """两张等长镜像逐字节比较，True 表示底座的这个字节不等于原厂。长度不同时抛 ValueError。"""
    if len(stock) != len(base):
        raise ValueError(
            f"the images must have the same length: stock {len(stock)}, base {len(base)}"
        )
    return _u8(stock) != _u8(base)


def site_status(
    stock: bytes | bytearray, base: bytes | bytearray, va: int, width: int = 4
) -> tuple[str, str, str]:
    """比较 stock 和 base 在 VA 起 width 个字节。

    返回 (状态, 底座十六进制, 原厂十六进制)。状态是 "STOCK"（两者相同）或 "CHANGED"。
    VA 或 VA 加 width 超出任一张镜像时抛 ValueError，消息带 VA。
    """
    stock_hex = _bytes_at(stock, va, width).hex()
    base_hex = _bytes_at(base, va, width).hex()
    status = "STOCK" if base_hex == stock_hex else "CHANGED"
    return status, base_hex, stock_hex


def region_identical(
    stock: bytes | bytearray, base: bytes | bytearray, va: int, length: int
) -> bool:
    """stock 和 base 在 VA 起 length 个字节是否逐字节相同。区域超出任一张镜像时抛 ValueError。"""
    return _bytes_at(stock, va, length) == _bytes_at(base, va, length)


def assert_pinned_facts(stock: bytes | bytearray, base: bytes | bytearray) -> dict:
    """核对 SITES 和 REGIONS。返回 {"sites": 名字到状态, "regions": 名字到 True}。

    先核对位点，再核对区域。第一处与期望不符的地方抛 AssertionError，消息带名字、VA 和两边的字节。
    位点或区域超出镜像时同样抛 AssertionError。
    """
    sites: dict[str, str] = {}
    for name, (va, width, expected) in SITES.items():
        try:
            status, base_hex, stock_hex = site_status(stock, base, va, width)
        except ValueError as err:
            raise AssertionError(f"{name} at {hex(va)}: {err}") from err
        if status != expected:
            raise AssertionError(
                f"{name} at {hex(va)} ({width} bytes) is {status}, expected {expected}: "
                f"base {base_hex}, stock {stock_hex}"
            )
        sites[name] = status
    regions: dict[str, bool] = {}
    for name, (va, length) in REGIONS.items():
        try:
            stock_bytes = _bytes_at(stock, va, length)
            base_bytes = _bytes_at(base, va, length)
        except ValueError as err:
            raise AssertionError(f"{name} at {hex(va)}: {err}") from err
        if stock_bytes != base_bytes:
            first = int(np.flatnonzero(_u8(stock_bytes) != _u8(base_bytes))[0])
            raise AssertionError(
                f"{name} at {hex(va)} ({length} bytes) differs from stock: "
                f"first differing byte at {hex(va + first)}"
            )
        regions[name] = True
    return {"sites": sites, "regions": regions}


def zero_runs(
    main: bytes | bytearray, lo_va: int, hi_va: int, min_bytes: int
) -> list[tuple[int, int]]:
    """找出 VA 窗口 [lo_va, hi_va) 里连续为零的字节段。

    返回 (起点 VA, 终点 VA) 的列表，终点不含，起点和终点都裁到窗口边界。只返回裁剪后长度
    不小于 min_bytes 的段。窗口超出镜像时抛 ValueError。
    """
    lo = lo_va - VA_BASE
    hi = hi_va - VA_BASE
    if lo < 0 or hi > len(main) or hi < lo:
        raise ValueError(
            f"the zero-run window {hex(lo_va)}..{hex(hi_va)} is not inside the image "
            f"{hex(VA_BASE)}..{hex(VA_BASE + len(main))}"
        )
    if hi == lo:
        return []
    zero = (_u8(main)[lo:hi] == 0).astype(np.int8)
    edges = np.diff(
        zero, prepend=np.zeros(1, dtype=np.int8), append=np.zeros(1, dtype=np.int8)
    )
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    return [
        (lo_va + int(start), lo_va + int(end))
        for start, end in zip(starts, ends)
        if int(end) - int(start) >= min_bytes
    ]


def _page_aligned_zero_runs(main: bytes | bytearray, banks: list[dict]) -> list[dict]:
    """ZERO_RUN_WINDOW 里每个零字节段按页对齐后的可用部分，至少一页。

    每项是 {"start", "end", "bytes", "banks"}。banks 是起点落在其范围内的 bank，写成 "归属/名称"。
    """
    rows: list[dict] = []
    for start, end in zero_runs(main, *ZERO_RUN_WINDOW, PAGE):
        usable_start = (start + PAGE - 1) // PAGE * PAGE
        usable_end = end // PAGE * PAGE
        if usable_end - usable_start < PAGE:
            continue
        owners = [
            f"{bank['owner']}/{bank['name']}"
            for bank in banks
            if _va(bank["lo"]) <= usable_start < _va(bank["hi"])
        ]
        rows.append(
            {
                "start": usable_start,
                "end": usable_end,
                "bytes": usable_end - usable_start,
                "banks": owners,
            }
        )
    return rows


def nfp_windows(bundle_dir: Path) -> list[dict]:
    """读 NFP 重定位包的 manifest.json，返回应用窗口（group "apply"）和回退窗口（group "revert"）。

    每项有 va（整数）、size、purpose、group。应用窗口在前，回退窗口在后，各组保持 manifest 的顺序。
    """
    path = Path(bundle_dir) / z8ext_nfp.MANIFEST_FILE
    manifest = json.loads(path.read_text(encoding="utf-8"))
    windows: list[dict] = []
    for group, key in (("apply", "apply_v050"), ("revert", "revert_v040")):
        for row in manifest[key]:
            windows.append(
                {
                    "va": _va(row["va"]),
                    "size": row["size"],
                    "purpose": row["purpose"],
                    "group": group,
                }
            )
    return windows


def dropped_hook_status(
    stock: bytes | bytearray,
    base: bytes | bytearray,
    va: int,
    banks: list[dict] | None = None,
    width: int = 4,
) -> dict:
    """一个位点在底座上的现状，供被剔除的 spaf 钩子使用。

    返回 {"va", "status", "stock_hex", "base_hex", "owner"}。status 是 "STOCK" 或 "CHANGED"。
    状态是 STOCK 时 owner 是 None。状态是 CHANGED 时，owner 是 "z8ext/<归属>/<名称>"，取 banks 里
    范围包含 va 的第一个 bank（lo、hi 是十六进制字符串）。没有 bank 包含 va 时 owner 是 "z8ext"。
    """
    status, base_hex, stock_hex = site_status(stock, base, va, width)
    owner = None
    if status == "CHANGED":
        owner = "z8ext"
        for bank in banks or ():
            if _va(bank["lo"]) <= va < _va(bank["hi"]):
                owner = f"z8ext/{bank['owner']}/{bank['name']}"
                break
    return {
        "va": va,
        "status": status,
        "stock_hex": stock_hex,
        "base_hex": base_hex,
        "owner": owner,
    }


def spaf_dropped_hooks_status(
    stock: bytes | bytearray,
    base: bytes | bytearray,
    banks: list[dict] | None = None,
) -> list[dict]:
    """compose() 剔除的 spaf 钩子在底座上的现状，每钩一项，见 dropped_hook_status。

    剔除的钩子就是 menus.drop_passthrough_hooks 返回的那 32 个：core-lite-hooks.json 里除 0x4032E130
    以外的全部钩子。每个钩子按它自己的字节数比较（现在是 4 字节）。
    """
    layer = harvest_spaf(stock=bytes(stock))
    _, dropped = menus.drop_passthrough_hooks(layer)
    return [
        dropped_hook_status(stock, base, VA_BASE + hook.offset, banks, len(hook.new))
        for hook in dropped
    ]


def text_handler_ranges(
    main: bytes | bytearray,
    handler_va: int | None = None,
) -> list[tuple[int, int]]:
    """live_ui_menu_text 处理的两个字符串 id 区间，每个是 (起 id, 止 id)，两端都含。

    从 handler_va（默认 z8ext_base.CHAIN_HANDLER_VA）序言开始顺序扫描最多
    TEXT_HANDLER_PROLOGUE_WORDS 条指令（遇 ret 停止），提取两对
    movn w8, #imm（起 id = imm + 1）和随后的 cmp w8, #imm12（距离）。
    如果找不到两对有效区间，抛出 ValueError。
    """
    if handler_va is None:
        handler_va = z8ext_base.LIVE_UI_MENU_TEXT_VA
    ranges: list[tuple[int, int]] = []
    pending_first: int | None = None
    for i in range(TEXT_HANDLER_PROLOGUE_WORDS):
        va = handler_va + i * 4
        if va - VA_BASE + 4 > len(main):
            break
        word = _word_at(main, va)
        if word == 0xD65F03C0:  # ret
            break
        if word & _MOVN_W8_MASK == _MOVN_W8_VALUE:
            pending_first = ((word >> 5) & 0xFFFF) + 1
            continue
        if pending_first is not None and (word & 0xFF8003FF) == 0x7100011F:
            if word & (1 << 22):
                raise ValueError(
                    f"{hex(va)}: expected cmp w8, #imm12 without a shift, found word {word:#010x}"
                )
            ranges.append((pending_first, pending_first + ((word >> 10) & 0xFFF)))
            pending_first = None
            if len(ranges) == 2:
                return ranges
    raise ValueError(
        f"{hex(handler_va)}: expected 2 movn/cmp w8 range pairs in prologue, found {len(ranges)}"
    )


def _is_range_add(word: int) -> bool:
    """word 是 add w8, wN, w8：Rm 和 Rd 都是 8，不移位（imm6 是 0），只有 Rn 任意。"""
    return word & _ADD_W8_MASK == _ADD_W8_VALUE


def ext_menu_id_literals(base: bytes | bytearray) -> dict:
    """扩展菜单 bank（EXT_MENU_BANK）里当作字符串 id 使用的立即数。

    返回 {"single": [...], "ranges": [...]}。single 是 movz wN, #imm 装入的 id 落在
    EXT_MENU_ID_RANGE 里的那些，去重后从小到大。ranges 的每项是 (VA, 起 id, 长度)：movn w8, #imm 的
    imm + 1 落在 EXT_MENU_ID_RANGE 里，并且后面紧跟 add w8, wN, w8 和 cmp w8, #len 三条一组。
    这样的 movn 后面不是这两条指令时抛 ValueError，消息带 hex() 的 movn 地址。
    """
    lo, hi = EXT_MENU_BANK
    words = np.frombuffer(_bytes_at(base, lo, hi - lo), dtype="<u4")
    imm16 = (words >> 5) & 0xFFFF
    first, last = EXT_MENU_ID_RANGE
    picked = (
        ((words & _MOVZ_W_MASK) == _MOVZ_W_VALUE) & (imm16 >= first) & (imm16 <= last)
    )
    ranges: list[tuple[int, int, int]] = []
    for index in np.flatnonzero((words & _MOVN_W8_MASK) == _MOVN_W8_VALUE).tolist():
        start = int(imm16[index]) + 1
        if not first <= start <= last:
            continue
        va = lo + 4 * index
        if (
            index + 2 >= len(words)
            or not _is_range_add(int(words[index + 1]))
            or int(words[index + 2]) & _CMP_W8_MASK != _CMP_W8_VALUE
        ):
            raise ValueError(
                f"{hex(va)}: movn w8 with the range base {hex(start)} is not followed by "
                "add w8, wN, w8 and cmp w8, #len"
            )
        ranges.append((va, start, (int(words[index + 2]) >> 10) & 0xFFF))
    return {
        "single": sorted({int(value) for value in imm16[picked].tolist()}),
        "ranges": ranges,
    }


def nfp_string_range(z8ext_repo: Path = z8ext_nfp.Z8EXT_REPO) -> tuple[int, int]:
    """NFP v0.5.2 去掉 About 后使用的字符串 id 区间 (起 id, 止 id)。

    只读 z8ext_repo 下的 compat/nfp/apply_nfp.py（默认参数是 refs/z8-extended 的根目录），不找别的
    位置。读定义 STRING_ENTRIES 的那一行，取注释里最后一对 a..b。文件读不了、找不到这一行或注释里
    没有 a..b 时抛 ValueError，消息里有 STRING_ENTRIES。
    """
    path = Path(z8ext_repo) / "compat" / "nfp" / "apply_nfp.py"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as err:
        raise ValueError(f"STRING_ENTRIES: cannot read {path}: {err}") from err
    for line in lines:
        if _STRING_ENTRIES_LINE.match(line):
            pairs = _NUMBER_PAIR.findall(line.partition("#")[2])
            if pairs:
                return int(pairs[-1][0]), int(pairs[-1][1])
            break
    raise ValueError(
        f"STRING_ENTRIES: {path} has no line that defines STRING_ENTRIES "
        "with an a..b pair in its comment"
    )


def receipt_hooks(base_dir: Path, stock: bytes | bytearray) -> list[dict]:
    """底座构建的两份回执里的钩子，对照底座目录里的 main.main 和 stock。

    每项有 stage（"stage0" 或 "stage2"）、name、va、status（"STOCK" 或 "CHANGED"）。
    stage0/cardslot/manifest.json 的 7 个钩子的位点是 entry，stage2/stage2-portrait.json 的 8 个
    钩子的位点是 address，十六进制字符串的大小写都可以。回执读不了、没有 hooks 或钩子里没有位点时
    抛 RuntimeError，消息带回执的路径。
    """
    base_dir = Path(base_dir)
    base = (base_dir / z8ext_base.MAIN_FILE).read_bytes()
    rows: list[dict] = []
    for stage, relative, key in _RECEIPTS:
        path = base_dir / relative
        try:
            hooks = json.loads(path.read_text(encoding="utf-8"))["hooks"]
            sites = [(name, _va(hook[key])) for name, hook in hooks.items()]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
            raise RuntimeError(f"{path}: cannot read its hooks: {err!r}") from err
        for name, va in sites:
            rows.append(
                {
                    "stage": stage,
                    "name": name,
                    "va": va,
                    "status": site_status(stock, base, va)[0],
                }
            )
    return rows


def changed_bytes(stock: bytes | bytearray, base: bytes | bytearray) -> int:
    """底座里不等于原厂的字节数。两张镜像长度不同时抛 ValueError。"""
    return int(np.count_nonzero(_diff_mask(stock, base)))


def bank_diff(
    stock: bytes | bytearray, base: bytes | bytearray, banks: list[dict]
) -> list[dict]:
    """每个 bank 一行：owner、name、lo、hi（整数）、bytes、zero、changed。

    zero 表示底座里这个 bank 的每个字节都是 0。changed 是这个 bank 里不等于原厂的字节数。
    banks 的形状是 base_manifest["plan"]["banks"]，lo 和 hi 是十六进制字符串。
    bank 超出镜像时抛 ValueError，消息带 bank 的名字。
    """
    differ = _diff_mask(stock, base)
    base_u8 = _u8(base)
    rows: list[dict] = []
    for bank in banks:
        lo = _va(bank["lo"])
        hi = _va(bank["hi"])
        chunk = base_u8[lo - VA_BASE : hi - VA_BASE]
        if lo < VA_BASE or hi - lo != len(chunk):
            raise ValueError(
                f"the bank {bank['owner']}/{bank['name']} at {hex(lo)} is not inside the image"
            )
        rows.append(
            {
                "owner": bank["owner"],
                "name": bank["name"],
                "lo": lo,
                "hi": hi,
                "bytes": bank["bytes"],
                "zero": not bool(chunk.any()),
                "changed": int(np.count_nonzero(differ[lo - VA_BASE : hi - VA_BASE])),
            }
        )
    return rows


def inventory(
    stock: bytes | bytearray,
    base: bytes | bytearray,
    bundle_dir: Path,
    base_manifest: dict,
    base_dir: Path,
) -> dict:
    """底座的盘点表，render_markdown() 的输入。

    返回的键：base（manifest 的 main_sha256）、build_id、banks（bank_diff）、changed_bytes、sites 和
    regions（assert_pinned_facts 的结果）、zero_runs（ZERO_RUN_WINDOW 里按页对齐后至少一页的零区，
    每处带起点所在的 bank）、nfp_windows（counts 是每组的数量，windows 是 nfp_windows() 的列表）、
    spaf_dropped_hooks、receipt_hooks、text_handler_ranges、ext_menu_id_literals、nfp_string_range。
    base 字节的 SHA-256 不等于 manifest 的 main_sha256 时抛 ValueError，消息带期望值和实际值。
    """
    expected = base_manifest["main_sha256"]
    found = hashlib.sha256(base if isinstance(base, bytes) else bytes(base)).hexdigest()
    if found != expected:
        raise ValueError(
            f"the base MAIN hash mismatch, expected {expected}, found {found}"
        )
    banks = base_manifest["plan"]["banks"]
    facts = assert_pinned_facts(stock, base)
    windows = nfp_windows(bundle_dir)
    return {
        "base": expected,
        "build_id": base_manifest["build_id"],
        "banks": bank_diff(stock, base, banks),
        "changed_bytes": changed_bytes(stock, base),
        "sites": facts["sites"],
        "regions": facts["regions"],
        "zero_runs": _page_aligned_zero_runs(base, banks),
        "nfp_windows": {
            "counts": {
                group: sum(1 for window in windows if window["group"] == group)
                for group in ("apply", "revert")
            },
            "windows": windows,
        },
        "spaf_dropped_hooks": spaf_dropped_hooks_status(stock, base, banks),
        "receipt_hooks": receipt_hooks(base_dir, stock),
        "text_handler_ranges": text_handler_ranges(base),
        "ext_menu_id_literals": ext_menu_id_literals(base),
        "nfp_string_range": list(nfp_string_range()),
    }


def _hex(value: int) -> str:
    return f"`0x{value:X}`"


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines.extend("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows)
    return "\n".join(lines)


_STATUS_TEXT = {"STOCK": "等于原厂", "CHANGED": "已改"}
_NONE_TEXT = "无"


def render_markdown(report: dict) -> str:
    """把 inventory() 的结果写成中文表格的 Markdown 文本。不含时间戳，也不含随机器变化的路径。"""
    banks = report["banks"]
    runs = report["zero_runs"]
    nfp = report["nfp_windows"]
    hooks = report["spaf_dropped_hooks"]
    literals = report["ext_menu_id_literals"]
    changed_hooks = sum(1 for hook in hooks if hook["status"] == "CHANGED")
    nfp_first, nfp_last = report["nfp_string_range"]
    menu_lo, menu_hi = EXT_MENU_BANK
    id_lo, id_hi = EXT_MENU_ID_RANGE
    zero_lo, zero_hi = ZERO_RUN_WINDOW
    out: list[str] = [
        "# 底座盘点：z8-extended C 4.71 底座（`04.71.p3`）",
        "",
        f"本文由 `scripts/z8ext_inventory.py` 生成。输入是底座的 MAIN、构建 manifest 和两份回执，NFP 重定位包的 `manifest.json`，spaf 的 `core-lite-hooks.json`，以及上游的 `compat/nfp/apply_nfp.py`。同样的输入生成同样的本文：本文不写时间戳，也不写随机器变化的路径。同目录的 `{INVENTORY_JSON}` 是同一份内容的 JSON。",
        "",
        "「底座现状」一列有两个值：等于原厂对应 JSON 里的 `STOCK`，已改对应 `CHANGED`。",
        "",
        "## 底座",
        "",
        _table(
            ["项", "值"],
            [
                ["底座 MAIN 的 SHA-256", f"`{report['base']}`"],
                ["Build ID", f"`{report['build_id']}`"],
                ["与原厂不同的字节数", f"{report['changed_bytes']:,}"],
            ],
        ),
        "",
        "## bank 与零区",
        "",
        f"bank 表来自构建 manifest 的 `plan.banks`，共 {len(banks)} 个。「底座上全零」表示这个 bank 的每个字节在底座里都是 0。",
        "",
        _table(
            [
                "归属",
                "名称",
                "起 VA",
                "止 VA（不含）",
                "字节数",
                "底座上全零",
                "与原厂不同的字节数",
            ],
            [
                [
                    row["owner"],
                    row["name"],
                    _hex(row["lo"]),
                    _hex(row["hi"]),
                    f"{row['bytes']:,}",
                    "是" if row["zero"] else "否",
                    f"{row['changed']:,}",
                ]
                for row in banks
            ],
        ),
        "",
        f"零区表只看 `0x{zero_lo:X}..0x{zero_hi:X}`。每个零字节连续区去掉头尾不足一页的部分，剩下至少 4,096 字节的才列入，共 {len(runs)} 处、{sum(row['bytes'] for row in runs):,} 字节。「起点所在的 bank」是「无」时，bank 表里没有 bank 覆盖这个起点，本文不说明它的归属。",
        "",
        "拷贝终点以下没有一段零区可以给 ModFusion 自有单元使用，没有 bank 归属的零区段同样不能用。",
        "",
        _table(
            ["起 VA", "止 VA（不含）", "字节数", "起点所在的 bank"],
            [
                [
                    _hex(row["start"]),
                    _hex(row["end"]),
                    f"{row['bytes']:,}",
                    ", ".join(row["banks"]) if row["banks"] else _NONE_TEXT,
                ]
                for row in runs
            ],
        ),
        "",
        "## 位点",
        "",
        f"位点共 {len(report['sites'])} 个，名字和顺序与 `z8ext_facts.SITES` 一致。宽度是参与比较的字节数。",
        "",
        _table(
            ["名称", "VA", "宽度（字节）", "底座现状"],
            [
                [name, _hex(SITES[name][0]), SITES[name][1], _STATUS_TEXT[status]]
                for name, status in report["sites"].items()
            ],
        ),
        "",
        "## 区域",
        "",
        f"区域共 {len(report['regions'])} 个（`z8ext_facts.REGIONS`），每一个都与原厂逐字节相同。",
        "",
        _table(
            ["名称", "起 VA", "长度（字节）", "与原厂相同"],
            [
                [name, _hex(REGIONS[name][0]), f"{REGIONS[name][1]:,}", "是"]
                for name in report["regions"]
            ],
        ),
        "",
        "## NFP 窗口",
        "",
        "窗口来自 NFP 重定位包的 `manifest.json`。`apply` 是应用窗口（`apply_v050`），`revert` 是回退窗口（`revert_v040`）。",
        "",
        _table(
            ["组", "数量"],
            [[group, f"{count:,}"] for group, count in nfp["counts"].items()],
        ),
        "",
        _table(
            ["组", "VA", "字节数", "用途"],
            [
                [window["group"], _hex(window["va"]), window["size"], window["purpose"]]
                for window in nfp["windows"]
            ],
        ),
        "",
        "## spaf 被剔除的钩子",
        "",
        f"`compose()` 按 `menus.py` 的规则剔除 spaf 的 {len(hooks)} 个直通钩子，也就是 `core-lite-hooks.json` 里除 `0x4032E130` 以外的全部钩子，并且不写入它们。其中 {len(hooks) - changed_hooks} 处在底座上等于原厂，{changed_hooks} 处已被底座改动。「归属」一列是覆盖这个位点的 bank（归属/名称），没有 bank 覆盖时是 `z8ext`。",
        "",
        _table(
            ["VA", "底座现状", "原厂字节", "底座字节", "归属"],
            [
                [
                    _hex(hook["va"]),
                    _STATUS_TEXT[hook["status"]],
                    f"`{hook['stock_hex']}`",
                    f"`{hook['base_hex']}`",
                    hook["owner"] if hook["owner"] else _NONE_TEXT,
                ]
                for hook in hooks
            ],
        ),
        "",
        "## 底座回执里的钩子",
        "",
        "回执里的钩子来自 `stage0/cardslot/manifest.json`（位点是 `entry`）和 `stage2/stage2-portrait.json`（位点是 `address`）。z8-extended 的主钩子表（70 项）和它的 20 个 pb 钩子写在 `core/pipeline/builder.py` 的源码里而不在回执里，调查报告 `agent-a` 第 6 节列出了它们。这份调查报告只在本机的 `/tmp/opencode/agent-a/report.md`（设计文档附录 A），不在任何仓库里。",
        "",
        _table(
            ["阶段", "名称", "VA", "底座现状"],
            [
                [
                    hook["stage"],
                    hook["name"],
                    _hex(hook["va"]),
                    _STATUS_TEXT[hook["status"]],
                ]
                for hook in report["receipt_hooks"]
            ],
        ),
        "",
        "## 文本处理器区间",
        "",
        "`live_ui_menu_text`（`0x401EE070`）处理下表两个 id 区间，两端都含。区间从 `0x401EE08C`、`0x401EE098`、`0x401EE0B0`、`0x401EE0B8` 四个指令字的立即数解码得到。",
        "",
        _table(
            ["起 id", "止 id"],
            [
                [_hex(first), _hex(last)]
                for first, last in report["text_handler_ranges"]
            ],
        ),
        "",
        "## 扩展菜单 bank 里的 id 字面量",
        "",
        f"bank `0x{menu_lo:X}..0x{menu_hi:X}` 里 `movz wN, #imm` 装入的 id 落在 `0x{id_lo:X}..0x{id_hi:X}` 的有下表 {len(literals['single'])} 个，去重后从小到大排列。",
        "",
        _table(["id"], [[_hex(value)] for value in literals["single"]]),
        "",
        f"同一个 bank 里，`movn w8`、`add w8, wN, w8`、`cmp w8, #len` 三条指令连在一起，判断 id 是否落在起 id 到起 id 加 len 之间（两端都含）。起 id 落在 `0x{id_lo:X}..0x{id_hi:X}` 的有下表 {len(literals['ranges'])} 组。",
        "",
        _table(
            ["VA", "起 id", "len"],
            [
                [_hex(va), _hex(first), str(length)]
                for va, first, length in literals["ranges"]
            ],
        ),
        "",
        "## NFP 字符串 id 区间",
        "",
        "上游 `compat/nfp/apply_nfp.py` 定义 `STRING_ENTRIES` 的那一行，注释里最后一对 `a..b` 是下表的区间，两端都含。",
        "",
        _table(["起 id", "止 id"], [[str(nfp_first), str(nfp_last)]]),
        "",
    ]
    return "\n".join(out)
