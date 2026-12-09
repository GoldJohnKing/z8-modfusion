"""card-wav v0.1.1 层收取：跑上游构建器收取写入集。

上游构建（只调用，不修改）：refs/z8-card-wav @ v0.1.1 的
`python -m z8cardwav build <stock 包> <out> --llvm-bin <LLVM>`。
产出拆分：in_main（MAIN 内就地编辑）与 appended（MAIN 之后的单元与表）。
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .. import env, fixtures
from ..writeset import Write, diff_images

REPO_ROOT = Path(__file__).resolve().parents[3]
CARDWAV = REPO_ROOT / "refs" / "z8-card-wav"
LLVM_BIN = REPO_ROOT / "tools" / "llvm-19.1.7" / "bin"
DEFAULT_OUT = REPO_ROOT / "build" / "cardwav-ref"

VA_BASE = 0x40160000
MAIN_LEN = 81_807_709
BSS_OFF = 0x401680E8 - VA_BASE
UNIT_VA = 0x44F6C000
UNIT_FILE_OFF = UNIT_VA - VA_BASE  # 0x4E0C000

# 标签分类表：原表在 ROM 0x4320A3CC（0xC40 字节）。上游 builder 把它逐字节拷进追加区
# 并后接 41 字节（覆盖 id 0xC40..0xC68），再把代码里指向原表的 movz/movk 全部改指副本
# （builder.py：classes=orig[0x4320a3cc-BASE:…+0xc40]; cp=append(classes+41*…,1)）。
# 副本之后到代码单元之前是零填充，所以 id ≥ 0xC69 的分类字节读到 0。
CLASS_TABLE_VA = 0x4320A3CC
CLASS_TABLE_LEN = 0xC40

# 0x40E314A4 在上游 builder 里只做断言（校验 bl 指令形态），不写入，故不在钩子集
KNOWN_HOOK_VAS = [
    0x40E3133C, 0x40D23C4C, 0x40F9C5CC, 0x40F9CDA0, 0x40F9CC64,
    0x40F9CFA4, 0x40F9D00C, 0x40E35420, 0x40E35590,
    0x4032E130,
]

# 上游默认身份 04.23.w0 → 输出名 Z_8_0423.bin / eg2070_0423w0.bi
OUTPUT_PACKAGE_NAME = "Z_8_0423.bin"
OUTPUT_EG_NAME = "eg2070_0423w0.bi"


@dataclass
class CardwavLayer:
    in_main: list[Write]
    appended: list[Write]
    bss_site: Write
    manifest: dict
    output_package: Path
    grown_main: bytes = field(repr=False, default=b"")
    appended_pad: int = 0  # MAIN 尾到首个追加内容的零填充字节数


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ensure_build(out_dir: Path) -> Path:
    """跑（或复用）上游构建，返回输出包路径。幂等：SHA256SUMS 对得上即复用。"""
    pkg = out_dir / OUTPUT_PACKAGE_NAME
    sums = out_dir / "SHA256SUMS.txt"
    if pkg.is_file() and sums.is_file():
        expected = sums.read_text().split()[0]
        if _sha(pkg) == expected:
            return pkg
    if out_dir.exists():
        import shutil

        shutil.rmtree(out_dir)
    env.run_tool(
        [
            sys.executable,
            "-m",
            "z8cardwav",
            "build",
            str(fixtures.STOCK_PACKAGE),
            str(out_dir.resolve()),
            "--llvm-bin",
            str(LLVM_BIN),
        ],
        cwd=CARDWAV,
    )
    if not pkg.is_file():
        raise RuntimeError(f"upstream build did not produce {pkg}")
    return pkg


def _unpack_grown_eg(packet: bytes) -> bytes:
    """用上游 envelope/stack（导入调用）从产物包取回增长的 eg 模块。"""
    stock_raw = fixtures.STOCK_PACKAGE.read_bytes()
    sys.path.insert(0, str(CARDWAV))
    try:
        from z8cardwav import envelope, stack  # noqa: PLC0415

        package = envelope.Package(stock_raw)
        return stack.unpack(package, packet, OUTPUT_EG_NAME)
    finally:
        sys.path.remove(str(CARDWAV))


def harvest_cardwav(out_dir: Path = DEFAULT_OUT) -> CardwavLayer:
    """收取 card-wav 层写入集。"""
    pkg = _ensure_build(out_dir)
    manifest = json.loads((out_dir / "manifest.json").read_text())
    eg = _unpack_grown_eg(pkg.read_bytes())
    grown_main = eg[:-2]  # 尾部 2 字节 CRC
    stock_main = fixtures.ensure_stock_main().read_bytes()
    if len(grown_main) < MAIN_LEN:
        raise RuntimeError(f"grown MAIN too short: {len(grown_main)}")

    in_main = list(diff_images(stock_main, grown_main[:MAIN_LEN], owner="cardwav"))
    bss_hits = [
        w for w in in_main if w.start < BSS_OFF + 8 and w.end > BSS_OFF
    ]
    if not bss_hits:
        raise RuntimeError("BSS site not covered by any in-main write")
    # 字段级合成（整 8 字节）：BSS 是数值字段，R3 加法合成需要字段语义
    bss_site = Write(
        offset=BSS_OFF,
        old=stock_main[BSS_OFF : BSS_OFF + 8],
        new=grown_main[BSS_OFF : BSS_OFF + 8],
        owner="cardwav",
        tag="bss-size-field",
    )

    tail = grown_main[MAIN_LEN:]
    nz = next((i for i, b in enumerate(tail) if b != 0), None)
    if nz is None:
        raise RuntimeError("appended tail is all zero (unexpected)")
    # 布局（实测）：对齐衬 3 字节 → 表区 → 零衬 → 代码单元（VA 0x44F6C000）。
    # 单元起点取自上游 layout.ld 的链接地址（. = 0x44f6c000）。
    unit_off = UNIT_VA - VA_BASE - MAIN_LEN
    if not (nz < unit_off < len(tail)):
        raise RuntimeError(f"unit offset {unit_off} inconsistent with tail {len(tail)}")
    appended = [
        Write(
            offset=MAIN_LEN + nz,
            old=b"",
            new=tail[nz:unit_off],
            owner="cardwav",
            tag="appended-tables",
        ),
        Write(
            offset=MAIN_LEN + unit_off,
            old=b"",
            new=tail[unit_off:],
            owner="cardwav",
            tag="appended-unit",
        ),
    ]
    return CardwavLayer(
        in_main=in_main,
        appended=appended,
        bss_site=bss_site,
        manifest=manifest,
        output_package=pkg,
        grown_main=grown_main,
        appended_pad=nz,
    )


def class_table_copy_offset(layer: CardwavLayer, stock: bytes) -> int:
    """追加区里分类表副本的文件偏移（按原表内容在表区写入里定位）。"""
    table = stock[CLASS_TABLE_VA - VA_BASE : CLASS_TABLE_VA - VA_BASE + CLASS_TABLE_LEN]
    tables = layer.appended[0]
    off = tables.new.find(table)
    if off < 0:
        raise RuntimeError("card-wav appended tables do not contain the label class table copy")
    return tables.offset + off
