#!/usr/bin/env python3
"""S4 叠加层写入等价复核（r32 整合设计 13.1 节，一次性脚本）。

问题：换底座（r31 → r32）之后，z8-modfusion 叠加层的写入有没有变？
方法：r31 冻结合成 MAIN 与 r32 合成 MAIN 各自对各自底座求差，再对账
「合成镜像之差」与「底座之差」（参照分析阶段 compare_composites.py 的
方法，独立重写，不依赖分析草稿代码）。

通过标准（设计 6.1 节实测）：
- 两份叠加层掩码逐字节相同（写入位点一致）；
- 合成之差相对底座之差的「额外」字节只有 1 个：0x40A3501C，链跳板末条
  分支的目标（r31 指向 0x401EC470，字 0x17DEDD15；r32 指向 0x401EC618，
  字 0x17DEDD7F，只有一个字节不同）；
- 底座之差被两层同值写入盖掉的「消失」字节只有 5 个：链首 2 B（两层写入
  同一条指向 card-wav 桩的分支）与身份 3 B（两层都终写 05.01 身份）；
- 原厂 MAIN 尾之后的追加区逐字节相同。

Build ID（0x9E060）两个合成各盖各的值（fenestra 公式取自整镜像），两个底座
也各不相同，属于底座之差解释内的位点：它出现在掩码的内容差里，但不进入
「额外/消失」对账。除此之外掩码上不得有任何内容差。

任何一项不符：非零退出并给出明确信息。
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

import numpy as np

VA_BASE = 0x40160000

OLD_MAIN_SHA = "13af1af4c8f42ced740b44bc091f5ec285f4d6ea0c85ebdef868f58d4c670542"  # r31 冻结合成
OLD_BASE_SHA = "34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"  # r31 底座
NEW_BASE_SHA = "4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d"  # r32 底座

CHAIN_HEAD_OFF = 0x4032E130 - VA_BASE  # 链首（两层写入同值）
CHAIN_SHIM_WORD_OFF = 0x40A3501C - VA_BASE  # 链跳板末条分支（唯一功能性内容差）
OLD_SHIM_WORD = 0x17DEDD15  # b 0x401EC470（r31 文本处理器）
NEW_SHIM_WORD = 0x17DEDD7F  # b 0x401EC618（r32 文本处理器）
BUILD_ID_OFF = 0x9E060  # 身份层终写的 Build ID（各合成各盖各的，底座之差解释内）
IDENTITY_REGIONS = (  # 身份层版本终写区（「消失」的身份 3 B 落在其中）
    (0xEB29FC, 12),  # 公共版本指令族
    (0x14EAA90, 9),  # 运行时身份
    (0x4E04954, 9),  # 尾身份
)


def _fail(msg: str) -> None:
    print(f"S4 FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _in_regions(off: int, regions: tuple[tuple[int, int], ...]) -> bool:
    return any(lo <= off < lo + n for lo, n in regions)


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--old-main", required=True, type=Path, help="r31 冻结合成 main.main（期望 SHA 13af1af4…）"
    )
    ap.add_argument("--old-base", required=True, type=Path, help="r31 底座 main.main（34ab1a4d…）")
    ap.add_argument(
        "--new-main", required=True, type=Path, help="r32 合成 main.main（本次 Step 3 产物）"
    )
    ap.add_argument("--new-base", required=True, type=Path, help="r32 底座 main.main（4fea9a02…）")
    args = ap.parse_args()

    # 0) 输入哈希核对（旧合成不是 13af1af4… 时直接报错，不得绕过）
    for path, want, what in (
        (args.old_main, OLD_MAIN_SHA, "r31 冻结合成"),
        (args.old_base, OLD_BASE_SHA, "r31 底座"),
        (args.new_base, NEW_BASE_SHA, "r32 底座"),
    ):
        got = _sha256(path)
        if got != want:
            _fail(f"{what} {path} SHA-256 {got}，期望 {want}")
        print(f"pinned {what}: {want[:16]}…")

    rd = lambda p: np.frombuffer(Path(p).read_bytes(), dtype=np.uint8)
    b_old, b_new = rd(args.old_base), rd(args.new_base)
    c_old, c_new = rd(args.old_main), rd(args.new_main)
    n = len(b_old)

    # 1) 长度形态
    if len(b_new) != n:
        _fail(f"两个底座长度不同：{n} vs {len(b_new)}")
    if len(c_old) != len(c_new):
        _fail(f"两个合成长度不同：{len(c_old)} vs {len(c_new)}")
    appended = len(c_old) - n
    if appended <= 0:
        _fail(f"合成不比底座长（{len(c_old)} <= {n}），没有追加区可查")
    print(f"lens: base {n}, composite {len(c_old)}（追加区 {appended} B）")

    # 2) 叠加层掩码（合成对各自底座）逐字节相同
    m_old = c_old[:n] != b_old
    m_new = c_new[:n] != b_new
    if not bool((m_old == m_new).all()):
        d = np.flatnonzero(m_old != m_new)
        _fail(f"两份叠加层掩码不同，共 {d.size} B，首个文件偏移 {hex(int(d[0]))}")
    print(f"overlay mask identical: {int(m_old.sum())} bytes")

    # 3) 合成之差 vs 底座之差的对账
    d_base = b_old != b_new
    d_comp = c_old[:n] != c_new[:n]
    extra = np.flatnonzero(d_comp & ~d_base)  # 合成差而底座不差：叠加层内容漂移
    missing = np.flatnonzero(d_base & ~d_comp)  # 底座差而合成同：两层同值写入盖掉
    if extra.tolist() != [CHAIN_SHIM_WORD_OFF]:
        _fail(f"合成之差的额外字节应为 [{hex(CHAIN_SHIM_WORD_OFF)}]，实得 {[hex(int(i)) for i in extra]}")
    old_w = struct.unpack_from("<I", c_old, CHAIN_SHIM_WORD_OFF)[0]
    new_w = struct.unpack_from("<I", c_new, CHAIN_SHIM_WORD_OFF)[0]
    if (old_w, new_w) != (OLD_SHIM_WORD, NEW_SHIM_WORD):
        _fail(
            f"链跳板末条分支字 {old_w:08x}/{new_w:08x}，"
            f"期望 {OLD_SHIM_WORD:08x}/{NEW_SHIM_WORD:08x}"
        )
    print(
        f"extra: exactly 1 byte at {hex(VA_BASE + CHAIN_SHIM_WORD_OFF)} "
        f"(byte {int(c_old[CHAIN_SHIM_WORD_OFF]):02x} -> {int(c_new[CHAIN_SHIM_WORD_OFF]):02x}, "
        f"words {old_w:08x} -> {new_w:08x})"
    )

    miss = missing.tolist()
    head_miss = [o for o in miss if CHAIN_HEAD_OFF <= o < CHAIN_HEAD_OFF + 4]
    ident_miss = [o for o in miss if _in_regions(o, IDENTITY_REGIONS)]
    if len(miss) != 5 or len(head_miss) != 2 or len(ident_miss) != 3:
        _fail(f"被同值写入盖掉的底座差字节应为 链首2B+身份3B，实得 {[hex(o) for o in miss]}")
    for o in miss:
        if not m_old[o]:
            _fail(f"消失字节 {hex(o)} 不在叠加层掩码内（两层并未写入该位点）")
    if struct.unpack_from("<I", c_old, CHAIN_HEAD_OFF)[0] != struct.unpack_from(
        "<I", c_new, CHAIN_HEAD_OFF
    )[0]:
        _fail("链首字两份合成不同（应两层写入同值）")
    print(
        "missing: exactly 5 bytes overwritten by same-value layers: chain head "
        + " ".join(hex(o) for o in head_miss)
        + ", identity "
        + " ".join(hex(o) for o in ident_miss)
    )

    # 4) 掩码上的全部内容差：只允许 Build ID（各盖各的，底座之差解释内）与链跳板分支
    bid_region = range(BUILD_ID_OFF, BUILD_ID_OFF + 4)
    onmask = [int(i) for i in np.flatnonzero(m_old & d_comp)]
    unexpected = [i for i in onmask if i not in bid_region and i != CHAIN_SHIM_WORD_OFF]
    if unexpected:
        _fail(f"掩码上出现未解释的内容差: {[hex(i) for i in unexpected[:8]]}")
    bid_old = struct.unpack_from("<I", c_old, BUILD_ID_OFF)[0]
    bid_new = struct.unpack_from("<I", c_new, BUILD_ID_OFF)[0]
    print(
        f"on-mask content diff: build id word only ({bid_old:08x} vs {bid_new:08x}, "
        "base-explained) + chain shim byte"
    )

    # 5) 追加区（原厂 MAIN 尾之后）逐字节相同
    if not bool((c_old[n:] == c_new[n:]).all()):
        d = np.flatnonzero(c_old[n:] != c_new[n:])
        _fail(f"追加区（{appended} B）不相同的字节 {d.size} 个，首个 {hex(int(d[0]))}")
    print(f"tail beyond base identical: {appended} B")

    print(
        "S4 PASS: r31 与 r32 合成的叠加层写入等价（掩码相同，唯一功能差 = 链跳板"
        "末条分支目标 0x401EC470 -> 0x401EC618）；r32 合成 SHA-256 "
        + _sha256(args.new_main)
    )


if __name__ == "__main__":
    main()
