"""合成器流水线：z8-extended 底座 → 身份盖章 → 构建期对账 → 重封。

合成的 MAIN 就是底座 MAIN 加身份章，长度等于原厂 MAIN。固件里没有本项目自己的代码单元，
功能全部来自底座（含内建的 card-wav 和叠在底座里的 NikonFirmwarePatch 重定位包）。
合成不写模型：模型由卡上文件提供。

写序（每步与 compose() 函数体的编号一一对应）：
0. 输入：原厂 stock MAIN、底座（z8ext_base.reproduce_z8ext_base，再经 assert_base_shape 与
   assert_live_symbols 核对，长度必须等于原厂 MAIN）与对账表（rules/reconciliation.json）。
1. 镜像 = 底座。identity.stamp_identity 终写五处身份：公共版本指令族、运行时身份、尾身份、
   末尾横幅、Build ID。每处登记为一条写入，owner 是 z8aio/identity。
2. 构建期对账。任何一项不成立都抛错，不产半成品包：
   - 单写者：身份位在白名单内，其余每个字节恰有一个写者（audit_applied）。现在只有身份
     一层写入，这道检查防的是以后再往合成里加写入；
   - 交点全覆盖：每处交点恰有一条对账条目（audit_applied）；
   - 启动拷贝终点等于底座值（copy_end_unchanged）；
   - 底座完整性：合成镜像里与底座不同的字节都在登记写入内（audit/base_integrity）；
   - NFP 窗口完整性：NFP 重定位包的窗口里合成镜像等于底座（audit/nfp_windows）。
3. 重封与落盘：envelope.repack（原厂长度的升级包，模块名由 identity.module_name 从版本派生），
   全部校验通过后再清理并写出 out_dir，最后写 report.json。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import fixtures, identity, z8ext_base
from .audit.base_integrity import assert_base_integrity, reconciled_ranges
from .audit.intersect import pairwise_conflicts
from .audit.nfp_windows import assert_nfp_windows
from .envelope import repack
from .identity import DEFAULT_VERSION, stamp_identity
from .rules import (
    assert_coverage,
    assert_single_writer,
    conflict_spans,
    identity_whitelist,
    load_rules,
)
from .writeset import Write, diff_images

REPO_ROOT = Path(__file__).resolve().parents[2]
VA_BASE = 0x40160000
MAIN_STOCK_LEN = 81_807_709
# 默认输出目录：build/aio-z8ext，与 docs/manual-verification.md 记的目录相同。
# 这里也是发布产物目录：scripts/build_release_patch.py 把补丁和 card-models.json 写在这里，
# tests/test_release_tool.py 从这里读补丁。compose() 每次构建先删掉输出目录，所以单独调用
# compose() 之后要重新运行 scripts/build_release_patch.py，发布测试才有补丁可读。
DEFAULT_OUT = REPO_ROOT / "build" / "aio-z8ext"

# 启动拷贝终点位点（原厂 0x41184D8C）：mov x8,<终点>，之后把 ROM 的 0x40200000 起拷进 RAM 并改指。
# 原厂值 0x408BF8F0（零区起点），z8-extended 底座值 0x40C00000。合成不改这个位点。
COPY_END_SITE = 0x41184D8C

# 身份终写的五处（文件偏移，字节数，标签）。横幅在镜像末尾。
IDENTITY_WRITES: tuple[tuple[int, int, str], ...] = (
    (identity.PUB_VER_OFF, 12, "identity:pub_ver"),
    (identity.RUNTIME_ID_OFF, 9, "identity:runtime"),
    (identity.TRAILER_ID_OFF, 9, "identity:trailer"),
    (identity.BUILD_ID_OFF, 4, "identity:build_id"),
    (MAIN_STOCK_LEN - identity.TAIL_BANNER_LEN, identity.TAIL_BANNER_LEN, "identity:tail_banner"),
)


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
    """解码底座的启动拷贝终点，并断言合成没有改写这个位点。"""
    copy_end = decode_copy_end(base_main)
    now = decode_copy_end(bytes(image))
    if now != copy_end:
        raise RuntimeError(
            f"boot copy end site {hex(COPY_END_SITE)} changed: "
            f"base {copy_end:#x}, image {now:#x}"
        )
    return copy_end


def assert_copy_end(copy_end: int) -> None:
    """拷贝终点只能等于 z8-extended 底座的值 0x40C00000（z8ext_base.COPY_END_EXPECTED）。"""
    if copy_end != z8ext_base.COPY_END_EXPECTED:
        raise RuntimeError(
            f"boot copy end {copy_end:#x} differs from the base value "
            f"{z8ext_base.COPY_END_EXPECTED:#x}: compose must not change the copy end site"
        )


def compose_whitelist() -> list[tuple[int, int]]:
    """单写者断言的白名单：就是身份白名单（rules.IDENTITY_SITES）。

    底座在自己的身份位写过它的身份，identity.py 终写覆盖，所以这些字节有两个写者。
    横幅也在名单里：底座末尾是它自己的横幅。"""
    return identity_whitelist()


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
    # 逐字节终写者。z8ext 的差异用掩码表示（不逐字节建 set）；合成层的写入用
    # owner-id 面板（int16，-1 表示未写）记账，只把出现第二个写者的字节展开成
    # owners 字典——语义与逐字节 set 记账等价（单写者字节入不入字典都不触发
    # 断言）。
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


def compose(
    out_dir: Path = DEFAULT_OUT,
    version: str = DEFAULT_VERSION,
) -> ComposeResult:
    """全流水线合成；任何一项对账或审计不成立都抛错（不产半成品包）。

    合成不写模型：模型由卡上文件提供。
    """
    out_dir = Path(out_dir)

    # ---------- 0) 输入 ----------
    stock = fixtures.ensure_stock_main().read_bytes()
    base_res = z8ext_base.reproduce_z8ext_base()
    base = base_res.main.read_bytes()
    z8ext_base.assert_base_shape(base)
    # 两个 live 符号的地址每次构建从底座产物核对：runtime 0x4019F020、wanted 0x4019FB0C
    z8ext_base.assert_live_symbols(z8ext_base.payload_symbols(base_res.payload_elf))
    for name, image in (("stock MAIN", stock), ("base MAIN", base)):
        if len(image) != MAIN_STOCK_LEN:
            raise RuntimeError(
                f"the {name} is {len(image)} bytes; compose expects {MAIN_STOCK_LEN}"
            )
    stock_pkg = fixtures.STOCK_PACKAGE.read_bytes()
    z8ext_ws = diff_images(stock, base, "z8ext")
    entries = load_rules(REPO_ROOT / "rules" / "reconciliation.json")

    # ---------- 1) 镜像 = 底座，身份终写 ----------
    image = bytearray(base)
    before = {tag: bytes(image[off : off + n]) for off, n, tag in IDENTITY_WRITES}
    build_id = stamp_identity(image, version=version)
    applied: dict[str, list[Write]] = {
        "z8aio/identity": [
            Write(off, before[tag], bytes(image[off : off + n]), "z8aio/identity", tag)
            for off, n, tag in IDENTITY_WRITES
        ]
    }

    # ---------- 2) 构建期对账 ----------
    # 启动拷贝终点：合成不改底座的值。
    assert_copy_end(copy_end_unchanged(base, image))
    # 单写者与交点全覆盖：登记写入与审计看到的是同一份（applied）。
    audit_applied(len(image), z8ext_ws, applied, entries)
    # 底座完整性与 NFP 窗口完整性：对账区间放行的条件是区间里与底座不同的字节都在登记
    # 写入内。
    registered = applied["z8aio/identity"]
    reconciled = reconciled_ranges(image, base, entries, registered)
    base_integrity = assert_base_integrity(image, base, registered, reconciled)
    nfp_report = assert_nfp_windows(image, base, reconciled)

    # ---------- 3) 重封与落盘 ----------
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
    )
    report = {
        "schema": "z8aio-compose/v3",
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
        "models": "card-file scheme",
        "base_integrity": base_integrity,
        "nfp_windows": nfp_report,
        "copy_end": hex(decode_copy_end(base)),
        "applied": {
            owner: [
                {"offset": hex(w.offset), "len": len(w.new), "tag": w.tag}
                for w in writes
            ]
            for owner, writes in sorted(applied.items())
        },
    }
    result.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return result