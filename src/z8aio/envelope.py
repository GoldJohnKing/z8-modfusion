"""封包层：纯 Python Z8 3.11 升级包解包、重封（定长与变长模块）与独立读回。

不依赖外部仓库，仅用 Python 标准库：
- XOR 流参数从调用方传入的原厂 Z_8_0311.bin 恢复（不内置原厂表）；
- Package 解析 5 个模块并校验外层 SHA-1、主体 CRC-16 及固定模块哈希；
- pack / repack / repack_package 以原厂包为骨架替换模块 2（EG），支持定长与变长；
- unpack 对重封后的升级包做独立读回校验。
"""

from __future__ import annotations

import binascii
import hashlib
import re
import struct

from .identity import DEFAULT_VERSION, module_name

PACKAGE_BYTES = 99_051_117
STOCK_MAIN_BYTES = 81_807_709
STOCK_EG_BYTES = 81_807_711
OFFICIAL_STOCK_SHA256 = "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96"

OUTER_FIELD = bytes.fromhex("5866cd124269c27e621da226")
AUTH_APPEND = bytes.fromhex("6c12037e6fcec19a")

MODULES = (
    (
        "ex2070_030000.bi",
        208,
        524_290,
        "4b7ea2ea40360717ceffd3d8db6fe48f5fae9d5c13b69632dc750bdc41b571c2",
    ),
    (
        "_tpj01_0210.bin",
        524_498,
        57_346,
        "689f80feb0d271d73ac719e0c5872cfc0dac643097e528b6a1b156d4c55efe1a",
    ),
    (None, 581_844, STOCK_EG_BYTES, None),
    (
        "vr2070_010100.bi",
        82_389_555,
        838_664,
        "30e363077655f9936894fdc00104263eac4a33892e621199f84bf8f4cecea3bb",
    ),
    (
        "li2070_0311b0.bi",
        83_228_219,
        15_822_850,
        "804a55508cd6b323336fbba14034810e4b22fcc5fd1030d3a7dc08d62767cc55",
    ),
)

_EG_NAME_RE = re.compile(r"eg2070_\d{4}(?:[a-z]\d)?\.bi")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def require_official_input(raw: bytes) -> None:
    _require(
        len(raw) == PACKAGE_BYTES and _sha(raw) == OFFICIAL_STOCK_SHA256,
        "Input must match the official Nikon Z8 C 3.11 SHA-256; modified inputs are not supported",
    )


def recover_tables(encoded: bytes) -> tuple[bytes, bytes, bytes]:
    zero = 0xB10000
    embedded_c = 0x3FF1F84
    _require(len(encoded) > embedded_c + 256, "Input too short for format recovery")
    a = bytes(encoded[zero + x] ^ encoded[zero] for x in range(256))
    b = bytes(encoded[zero + 256 * y] ^ encoded[zero] for y in range(256))
    partial = bytes(
        encoded[embedded_c + x]
        ^ a[(embedded_c + x) & 255]
        ^ b[((embedded_c + x) >> 8) & 255]
        for x in range(256)
    )
    shift = partial[(zero >> 16) & 255] ^ encoded[zero]
    return a, b, bytes(value ^ shift for value in partial)


def transform(body: bytes | bytearray, tables: tuple[bytes, bytes, bytes]) -> bytes:
    a, b, c = tables
    masks = [bytes(x ^ k for x in a) for k in range(256)]
    stream = b"".join(masks[y ^ z] for z in c for y in b)
    out = bytearray()
    for first in range(0, len(body), len(stream)):
        block = body[first : first + len(stream)]
        value = int.from_bytes(block, "little") ^ int.from_bytes(stream[: len(block)], "little")
        out.extend(value.to_bytes(len(block), "little"))
    out[:32] = body[:32]
    return bytes(out)


class Package:
    """已校验的 Nikon Z8 3.11 升级包容器。"""

    def __init__(self, raw: bytes) -> None:
        _require(len(raw) == PACKAGE_BYTES, "Unsupported package length; expected Z8 3.11 layout")
        _require(raw[20:32] == OUTER_FIELD, "Unsupported outer package context")
        self.tables = recover_tables(raw[32:])
        self.body = transform(raw[32:], self.tables)
        body = self.body
        _require(body[:32] == b" " * 32, "Invalid body header")
        _require(struct.unpack_from(">4I", body, 32) == (5, 208, 0, 0), "Unsupported module directory")
        _require(body[-14:] == bytes(14), "Invalid trailer")
        _require(binascii.crc_hqx(body[:-14], 0) == 0, "Package body CRC mismatch")
        _require(hashlib.sha1(body + AUTH_APPEND).digest() == raw[:20], "Package SHA1 mismatch")
        self.modules: list[dict[str, object]] = []
        for i, (expected_name, start, size, expected_sha) in enumerate(MODULES):
            name_bytes, a, n, r0, r1 = struct.unpack_from(">16s4I", body, 48 + i * 32)
            name = name_bytes.rstrip(b"\0").decode("ascii")
            _require(name_bytes == name.encode().ljust(16, b"\0"), "Noncanonical module name")
            _require((a, n, r0, r1) == (start, size, 0, 0), f"Module {i} layout mismatch")
            if i == 2:
                _require(bool(_EG_NAME_RE.fullmatch(name)), "Unsupported EG module identity")
            else:
                _require(name == expected_name, f"Unsupported module {i}")
            data = body[a : a + n]
            _require(binascii.crc_hqx(data, 0) == 0, f"{name}: module CRC mismatch")
            _require(
                expected_sha is None or _sha(data) == expected_sha,
                f"{name}: not a supported 3.11 module",
            )
            self.modules.append({"name": name, "start": a, "bytes": n, "sha256": _sha(data)})
        self.eg = body[581_844 : 581_844 + STOCK_EG_BYTES]
        self.sha256 = _sha(raw)


def pack(package: Package, eg: bytes, name: str) -> bytes:
    """以原厂包为骨架替换模块 2（支持定长与变长 EG），其余模块逐字节平移。"""
    _require(binascii.crc_hqx(eg, 0) == 0, "Invalid replacement EG")
    body = bytearray(package.body[:208])
    for i, module in enumerate(package.modules):
        start = int(module["start"])
        size = int(module["bytes"])
        data = eg if i == 2 else package.body[start : start + size]
        label = name if i == 2 else str(module["name"])
        struct.pack_into(
            ">16s4I",
            body,
            48 + i * 32,
            label.encode().ljust(16, b"\0"),
            len(body),
            len(data),
            0,
            0,
        )
        body.extend(data)
    body.extend(binascii.crc_hqx(body, 0).to_bytes(2, "big"))
    body.extend(bytes(14))
    return hashlib.sha1(body + AUTH_APPEND).digest() + OUTER_FIELD + transform(body, package.tables)


def unpack(package: Package, packet: bytes, name: str) -> bytes:
    """独立读回校验容器，返回模块 2（EG，含 2 字节 CRC16）。"""
    _require(packet[20:32] == OUTER_FIELD, "Outer package context differs")
    body = transform(packet[32:], package.tables)
    _require(hashlib.sha1(body + AUTH_APPEND).digest() == packet[:20], "Package SHA1 mismatch")
    _require(
        body[-14:] == bytes(14) and binascii.crc_hqx(body[:-14], 0) == 0,
        "Package CRC mismatch",
    )
    _require(struct.unpack_from(">4I", body, 32) == (5, 208, 0, 0), "Module directory differs")
    _require(body[:48] == package.body[:48], "Package header changed")
    at = 208
    result: bytes | None = None
    for i, module in enumerate(package.modules):
        label, start, size, r0, r1 = struct.unpack_from(">16s4I", body, 48 + i * 32)
        _require((start, r0, r1) == (at, 0, 0), "Module layout differs")
        data = body[start : start + size]
        _require(binascii.crc_hqx(data, 0) == 0, "Module CRC mismatch")
        expected_label = name if i == 2 else str(module["name"])
        _require(label.rstrip(b"\0").decode() == expected_label, "Module name differs")
        if i == 2:
            result = data
        else:
            orig_start = int(module["start"])
            orig_size = int(module["bytes"])
            _require(
                data == package.body[orig_start : orig_start + orig_size],
                "Unselected module changed",
            )
        at = start + size
    _require(at + 16 == len(body), "Package length differs")
    assert result is not None
    return result


def pack_main(
    main: bytes,
    stock_package: bytes,
    version: str = DEFAULT_VERSION,
) -> bytes:
    """任意合法长度 MAIN（定长或变长）→ 完整升级包。"""
    name = module_name(version).rstrip(b"\x00").decode("ascii")
    eg = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    if binascii.crc_hqx(eg, 0) != 0:
        raise RuntimeError("CRC16 trailer does not zero the EG CRC")
    return pack(Package(stock_package), eg, name)


def repack(
    main: bytes, stock_package: bytes, version: str = DEFAULT_VERSION
) -> bytes:
    """合成 MAIN → 完整升级包（原厂长度的合成 MAIN 得到原厂长度的升级包）。"""
    return repack_package(main, Package(stock_package), version=version)


def repack_package(
    main: bytes, package: Package, version: str = DEFAULT_VERSION
) -> bytes:
    """合成 MAIN + 已解析原厂 Package → 完整升级包（复用解包结果）。"""
    if len(main) < STOCK_MAIN_BYTES:
        raise ValueError(f"main too short for composed image: {len(main)}")
    name = module_name(version).rstrip(b"\x00").decode("ascii")
    eg = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    if binascii.crc_hqx(eg, 0) != 0:
        raise RuntimeError("CRC16 trailer does not zero the EG CRC")
    return pack(package, eg, name)
