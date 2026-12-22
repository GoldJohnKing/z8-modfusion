"""身份盖章：Build ID 公式（r32 时期按上游构建脚本重实现）+ 五处终写加一处 CRC16 邻域守恒断言。

公式与形态依据：r32 时期从当时上游底座仓库的 from-stock-v71r7/build.py 与 r32 底座镜像实测提取。
那个上游仓库在 2026-12-22 离开本仓库（计划丙）。同日在 z8-extended 80f3a63 底座上复核：偏移、
公式和 CRC16 邻域值都相同，重算的 Build ID 等于底座 manifest 里的值 0xABB06030。

- Build ID（fenestra stamp_build_id）：把文件偏移 0x9E060（VA 0x401FE060）
  的 4 字节清零后取整镜像 SHA-256，取摘要前 4 字节按小端解读为 u32，
  与 0x01000000 相或，写回 0x9E060。对 r32 底座重算得 0xB5D0BEF5，对 z8-extended 底座
  重算得 0xABB06030，都与镜像实际值全等（公式重实现的对照基准）。
- 公共版本指令族（0xEB29FC，VA 0x410129FC，12 字节 = 3 条指令）：
  ``movz w8,#LE16(c0,c1)`` ``movk w8,#LE16(c2,c3),lsl#16``
  ``movz w9,#c4``。四套实测编码（stock 03.11 / r32 base 04.17 / z8-extended base 04.71 / spaf 04.47）
  全部由此公式复现。
- 运行时身份（0x14EAA90，VA 0x4164AA90）与尾身份（0x4E04954，VA
  0x44F64954）：各 9 字节 ASCII「版本 + NUL」。
- CRC16 邻域（0xEB29D0，VA 0x410129D0）：重封器管辖，本模块只守恒
  （断言不变，不写）。
- 模块名（包容器 body[112:128]）与 CRC16（包尾）在封包层，由
  envelope（Task 15）落笔；module_name() 在此提供派生
  （"05.01.p1" → "eg2070_0501p1.bi"）供其调用。

写序约束：Build ID 必须最后盖（它哈希的是含前面版本位的整镜像）；
五处终写只此模块落笔，加一处 CRC16 邻域守恒断言（对账表 R4：上游 spaf 04.47.l1 /
card-wav 04.23.w0 全部跳过）。
"""

from __future__ import annotations

import hashlib
import struct

VA_BASE = 0x40160000

PUB_VER_OFF = 0xEB29FC  # VA 0x410129FC（公共版本指令族 12 字节）
RUNTIME_ID_OFF = 0x14EAA90  # VA 0x4164AA90（运行时身份 9 字节）
TRAILER_ID_OFF = 0x4E04954  # VA 0x44F64954（尾身份 9 字节）
CRC16_HOOD_OFF = 0xEB29D0  # VA 0x410129D0（CRC16 邻域，重封器管辖）
CRC16_HOOD_WORD = bytes.fromhex("d2ffff17")  # stock/base 实测恒等值

BUILD_ID_OFF = 0x9E060  # VA 0x401FE060
BUILD_ID_FLAG = 0x01000000  # 公式固定位（r32 时期上游脚本的值，z8-extended 底座沿用）
TAIL_BANNER_LEN = 13  # "Ver." + 8 字符身份 + NUL（模块末尾、CRC 之前）

DEFAULT_VERSION = "05.01.p1"


def _tail_banner(version: str) -> bytes:
    banner = b"Ver." + version.encode("ascii") + b"\x00"
    if len(banner) != TAIL_BANNER_LEN:
        raise ValueError(f"tail banner must be {TAIL_BANNER_LEN} bytes: {banner!r}")
    return banner


def compute_build_id(main: bytes | bytearray) -> int:
    """Build ID 公式（r32 时期按上游脚本重实现，z8-extended 底座沿用；不修改输入）。"""
    if len(main) < BUILD_ID_OFF + 4:
        raise ValueError("main too short for build-id field")
    zeroed = bytes(main[:BUILD_ID_OFF]) + b"\x00\x00\x00\x00" + bytes(
        main[BUILD_ID_OFF + 4 :]
    )
    digest = hashlib.sha256(zeroed).digest()
    return struct.unpack("<I", digest[:4])[0] | BUILD_ID_FLAG


def pub_ver_words(public_version: str) -> bytes:
    """公共版本（VV.VV，5 字符）→ 3 条指令字（12 字节）。

    公式（对 stock/base/spaf 三套实测编码全部成立）：
    w1 = movz w8, #LE16(c0,c1)；w2 = movk w8, #LE16(c2,c3), lsl #16；
    w3 = movz w9, #c4。
    """
    if len(public_version) != 5 or public_version[2] != ".":
        raise ValueError(f"public version must be VV.VV (5 chars): {public_version!r}")
    c = public_version.encode("ascii")
    w1 = 0x52800000 | (struct.unpack("<H", c[0:2])[0] << 5) | 8
    w2 = 0x72A00000 | (struct.unpack("<H", c[2:4])[0] << 5) | 8
    w3 = 0x52800000 | (c[4] << 5) | 9
    return struct.pack("<III", w1, w2, w3)


def module_name(version: str = DEFAULT_VERSION) -> bytes:
    """版本 → 包容器模块名（body[112:128]，16 字节）。

    形态："05.01.p1" → "eg2070_0501p1.bi"（去点拼接）。
    """
    compact = version.replace(".", "")
    name = f"eg2070_{compact}.bi".encode("ascii")
    if len(name) > 16:
        raise ValueError(f"module name too long: {name!r}")
    return name.ljust(16, b"\x00")


def stamp_identity(
    main: bytearray, version: str = DEFAULT_VERSION
) -> int:
    """五处终写加一处 CRC16 邻域守恒断言（版本四处 + Build ID；CRC16 邻域只断言不写入）。

    只此函数写这些位点（对账表 R4：上游版本号全部跳过覆盖）。
    Build ID 最后盖（哈希面含前面四处版本位）；返回所盖 Build ID。
    """
    if len(version) != 8:
        raise ValueError(f"version must be 8 chars (e.g. {DEFAULT_VERSION!r}): {version!r}")
    if len(main) < TRAILER_ID_OFF + 9:
        raise ValueError("main too short for identity sites")
    if version[:5][2] != "." or len(version[:5]) != 5:
        raise ValueError(f"version prefix must be VV.VV: {version!r}")

    # CRC16 邻域守恒（重封器管辖；任何上游改动在此拦截）
    if bytes(main[CRC16_HOOD_OFF : CRC16_HOOD_OFF + 4]) != CRC16_HOOD_WORD:
        raise RuntimeError("CRC16 neighborhood drifted (repacker jurisdiction)")

    # 1) 公共版本指令族
    main[PUB_VER_OFF : PUB_VER_OFF + 12] = pub_ver_words(version[:5])
    # 2) 运行时身份 + 3) 尾身份
    ident = version.encode("ascii") + b"\x00"
    main[RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9] = ident
    main[TRAILER_ID_OFF : TRAILER_ID_OFF + 9] = ident
    # 4) 变长模块尾部横幅（第四处版本终写；终审补全——card-wav 收取会把上游
    #    Ver.04.23.w0 横幅随追加单元带入，此处终写覆盖）
    main[-TAIL_BANNER_LEN:] = _tail_banner(version)
    # 5) Build ID（最后盖：哈希面含上述全部身份位）
    bid = compute_build_id(bytes(main))
    struct.pack_into("<I", main, BUILD_ID_OFF, bid)
    return bid
