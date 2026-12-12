"""封包层：把合成 MAIN 重封为 Z8 升级包（变长模块）。

只调用 refs/z8-card-wav 的 z8cardwav.stack packer（sys.path 注入后
import，不修改上游）：
- eg = main + CRC16（binascii.crc_hqx 大端 2 字节，eg 整体 CRC 为 0）；
- pack 以 stock 包为骨架：模块 2（EG）替换为变长 eg，后续模块平移，
  模块目录重写，包尾 CRC16 与 SHA1 重算，XOR 包封（transform）。
- 模块名 eg2070_0406p1.bi（identity.module_name 派生）。

repack 接受原始包字节并自行构造 z8cardwav.envelope.Package；已持有
解包结果（如 release.load_stock 返回值）的调用方直接用 repack_package
复用同一实例，避免对 99 MB 原厂包重复解包。
"""

from __future__ import annotations

import binascii
import sys
from pathlib import Path

from .identity import DEFAULT_VERSION, module_name

REPO_ROOT = Path(__file__).resolve().parents[2]
CARDWAV = REPO_ROOT / "refs" / "z8-card-wav"


def repack(
    main: bytes, stock_package: bytes, version: str = DEFAULT_VERSION
) -> bytes:
    """合成 MAIN → 完整升级包（99,051,117 + 追加量 字节）。"""
    sys.path.insert(0, str(CARDWAV))
    try:
        from z8cardwav import envelope as z8env
    finally:
        if sys.path and sys.path[0] == str(CARDWAV):
            sys.path.remove(str(CARDWAV))
    return repack_package(main, z8env.Package(stock_package), version=version)


def repack_package(
    main: bytes, package: object, version: str = DEFAULT_VERSION
) -> bytes:
    """合成 MAIN + 已解析原厂 Package → 完整升级包（复用解包结果）。"""
    if len(main) <= 81_807_709:
        raise ValueError(f"main too short for composed image: {len(main)}")
    name = module_name(version).rstrip(b"\x00").decode("ascii")
    sys.path.insert(0, str(CARDWAV))
    try:
        from z8cardwav import stack as z8stack
    finally:
        if sys.path and sys.path[0] == str(CARDWAV):
            sys.path.remove(str(CARDWAV))
    eg = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    if binascii.crc_hqx(eg, 0) != 0:
        raise RuntimeError("CRC16 trailer does not zero the EG CRC")
    return z8stack.pack(package, eg, name)
