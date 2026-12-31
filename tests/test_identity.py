"""身份盖章测试：Build ID 公式对底座自验证 + 六处终写与上游残留清零。"""

import struct

import pytest

from z8aio.harvest.spaf import harvest_spaf
from z8aio.identity import (
    DEFAULT_VERSION,
    compute_build_id,
    module_name,
    pub_ver_words,
    stamp_identity,
)
from z8aio.z8ext_base import BASE_BUILD_ID, BASE_IDENTITY, reproduce_z8ext_base

VA_BASE = 0x40160000
PUB_VER_OFF = 0xEB29FC  # VA 0x410129FC
RUNTIME_ID_OFF = 0x14EAA90  # VA 0x4164AA90
TRAILER_ID_OFF = 0x4E04954  # VA 0x44F64954
BUILD_ID_OFF = 0x9E060  # VA 0x401FE060
CRC16_HOOD_OFF = 0xEB29D0  # VA 0x410129D0（重封器管辖，identity 只守不变）


@pytest.fixture(scope="module")
def base_main():
    return reproduce_z8ext_base().main.read_bytes()


def test_compute_build_id_matches_base(base_main):
    """公式重实现自验证：对 z8-extended 底座算出的 Build ID 等于 BASE_BUILD_ID。"""
    assert compute_build_id(base_main) == BASE_BUILD_ID
    # 镜像内字段与计算值一致（读的是 base 实际字节）
    in_img = struct.unpack_from("<I", base_main, BUILD_ID_OFF)[0]
    assert in_img == BASE_BUILD_ID


def test_compute_build_id_does_not_mutate(base_main):
    img = bytearray(base_main)
    compute_build_id(img)
    assert bytes(img) == base_main


def test_pub_ver_encoding_formula():
    """三字指令族的编码公式对实测编码全成立（stock 03.11 / r17 04.06 / r31 04.16 / z8-extended 底座 04.71 / spaf 04.47）。"""

    assert pub_ver_words("03.11") == bytes.fromhex("08668652c825a67229068052")
    assert pub_ver_words("04.06") == bytes.fromhex("08868652c805a672c9068052")
    assert pub_ver_words("04.16") == bytes.fromhex("08868652c825a672c9068052")
    assert pub_ver_words("04.17") == bytes.fromhex("08868652c825a672e9068052")
    assert pub_ver_words("04.47") == bytes.fromhex("08868652c885a672e9068052")
    assert pub_ver_words("04.71") == bytes.fromhex("08868652c8e5a67229068052")


def test_stamp_identity_reproduces_base_values(base_main):
    """以 base 为前像（上游层身份全被覆盖）盖章 BASE_IDENTITY（底座自己的身份）：三处等于 base 值。"""
    base_version = BASE_IDENTITY.rsplit(".", 1)[0]
    assert bytes(base_main[PUB_VER_OFF : PUB_VER_OFF + 12]) == pub_ver_words(base_version)
    assert bytes(base_main[RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9]) == (
        BASE_IDENTITY.encode("ascii") + b"\x00"
    )
    img = bytearray(base_main)
    stamp_identity(img, version=BASE_IDENTITY)
    assert bytes(img[PUB_VER_OFF : PUB_VER_OFF + 12]) == base_main[
        PUB_VER_OFF : PUB_VER_OFF + 12
    ]
    assert bytes(img[RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9]) == base_main[
        RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9
    ]
    assert bytes(img[TRAILER_ID_OFF : TRAILER_ID_OFF + 9]) == base_main[
        TRAILER_ID_OFF : TRAILER_ID_OFF + 9
    ]
    # CRC16 邻域不变（重封器管辖，identity 只守恒）
    assert bytes(img[CRC16_HOOD_OFF : CRC16_HOOD_OFF + 4]) == base_main[
        CRC16_HOOD_OFF : CRC16_HOOD_OFF + 4
    ] == bytes.fromhex("d2ffff17")


def test_stamp_identity_clears_upstream_versions(base_main):
    """上游三方盖章残留清零：spaf 04.47.l1 与 card-wav 04.23.w0 零残留。"""
    spaf = harvest_spaf()
    img = bytearray(base_main)
    # 模拟「上游层先写」的最坏前像：spaf 身份补丁 + card-wav 运行时/尾身份
    for tag, off, n in (
        ("public_version", PUB_VER_OFF, 12),
        ("identity_runtime", RUNTIME_ID_OFF, 8),
        ("identity_trailer", TRAILER_ID_OFF, 8),
    ):
        patch = next(p for p in spaf.patches if p.tag == tag)
        img[off : off + len(patch.new)] = patch.new
    img[RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9] = b"04.23.w0\x00"
    img[TRAILER_ID_OFF : TRAILER_ID_OFF + 9] = b"04.23.w0\x00"
    stamp_identity(img)
    # 终写 = 当前默认版本的公共版本指令族编码
    assert bytes(img[PUB_VER_OFF : PUB_VER_OFF + 12]) == pub_ver_words(
        DEFAULT_VERSION.rsplit(".", 1)[0]
    )
    stamped = DEFAULT_VERSION.encode("ascii") + b"\x00"
    assert bytes(img[RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9]) == stamped
    assert bytes(img[TRAILER_ID_OFF : TRAILER_ID_OFF + 9]) == stamped
    # 残留扫描：三处邻域内不得再出现 04.47 / 04.23 / l1 / w0 字样
    for off, n in (
        (PUB_VER_OFF, 12),
        (RUNTIME_ID_OFF, 9),
        (TRAILER_ID_OFF, 9),
    ):
        blob = bytes(img[off - 16 : off + n + 16])
        assert b"04.47" not in blob and b"04.23" not in blob
        assert b"l1" not in blob and b"w0" not in blob


def test_stamp_identity_idempotent(base_main):
    img1 = bytearray(base_main)
    stamp_identity(img1)
    img2 = bytearray(img1)
    stamp_identity(img2)
    assert bytes(img1) == bytes(img2)


def test_stamp_identity_build_id_self_consistent(base_main):
    """盖章后的 Build ID 自洽：镜像内值 == 重算值，且 stamp 不碰 0x9E060 之外的哈希面。"""
    img = bytearray(base_main)
    stamp_identity(img)
    stamped = struct.unpack_from("<I", img, BUILD_ID_OFF)[0]
    assert stamped == compute_build_id(bytes(img))
    assert stamped & 0x01000000  # 公式固定位
    # 盖章只改三处 + Build ID：与 base 的差集恰为这些区间（或零差，若 base 已同值）
    diff = [
        i for i in range(len(img)) if img[i] != base_main[i]
    ]
    allowed = set()
    for off, n in (
        (PUB_VER_OFF, 12),
        (RUNTIME_ID_OFF, 9),
        (TRAILER_ID_OFF, 9),
        (BUILD_ID_OFF, 4),
    ):
        allowed.update(range(off, off + n))
    assert set(diff) <= allowed


def test_stamp_identity_writes_tail_banner(base_main):
    """变长模块尾部横幅（末 13 字节）由 identity 终写：Ver. 加 DEFAULT_VERSION 加 NUL。

    底座在同一位置写的是它自己的身份（z8ext_base.BASE_IDENTITY），盖章后被覆盖。
    """
    from z8aio.identity import TAIL_BANNER_LEN

    img = bytearray(base_main)
    # 模拟最坏前像：尾部是上游模块的横幅
    img[-TAIL_BANNER_LEN:] = b"Ver.04.23.w0\x00"
    stamp_identity(img)
    banner = b"Ver." + DEFAULT_VERSION.encode("ascii") + b"\x00"
    assert bytes(img[-TAIL_BANNER_LEN:]) == banner
    assert len(banner) == TAIL_BANNER_LEN == 13
    # 底座自己的横幅是 BASE_IDENTITY，默认盖章后不再是它
    assert bytes(base_main[-TAIL_BANNER_LEN:]) == (
        b"Ver." + BASE_IDENTITY.encode("ascii") + b"\x00"
    )
    img2 = bytearray(base_main)
    stamp_identity(img2)
    assert bytes(img2[-TAIL_BANNER_LEN:]) == banner


def test_module_name():
    compact = DEFAULT_VERSION.replace(".", "").encode("ascii")
    assert module_name() == b"eg2070_" + compact + b".bi"
    assert module_name("04.17.p0") == b"eg2070_0417p0.bi"
    assert len(module_name()) == 16


def test_version_validation(base_main):
    img = bytearray(base_main)
    with pytest.raises(ValueError):
        stamp_identity(img, version="4.06.p0")  # 公共版本须 VV.VV 前缀（5 字符）
    with pytest.raises(ValueError):
        stamp_identity(img, version="04.06.p01")  # 全长须 8 字符
