"""第一回退包 05.01.p0：z8-extended C 4.71 底座加身份，不含叠加层，原厂长度。

真机上出问题时先刷回这个包，用来区分问题出在底座还是出在叠加层。身份与 r32 时期的同名包相同，
都是 05.01.p0，两份包靠 Build ID 区分，那一份不能复用。

做法：
1. build_fallback_package(base_main, out_dir, version, allow_unpinned_base) 是常用入口。它读底座
   MAIN，先核对 SHA-256 等于 z8ext_base.BASE_MAIN_SHA256（allow_unpinned_base 为真时跳过这一项），
   再对它跑 z8ext_base.assert_base_shape。任何一项不成立都在盖章之前报错，out_dir 不动。然后盖章、
   封包、用 nikon-fw-key-tool 独立验包，最后写三个文件：main.main、Z_8_<版本去掉点>.bin 和
   report.json。out_dir 已存在时，只有它为空，或者只含 main.main、report.json 和本次版本的
   Z_8_<版本去掉点>.bin 时，才删除后重建。里面有本模块不写的文件或子目录，或者 out_dir 就是
   base_main 所在的目录，就拒绝（check_out_dir_replaceable，RuntimeError 列出每一个外来条目），
   目录里的内容一个字节不动。
2. stamp_fallback_main(base_main, version) 要求长度等于原厂 MAIN 的 81,807,709 字节，然后调用
   identity.stamp_identity。它返回盖章后的镜像和 Build ID，输入不动。
3. pack_stock_length(stamped, stock_package, version) 给 MAIN 附 2 字节大端 CRC16，调用
   refs/z8-card-wav 的 z8cardwav.stack.pack，以原厂包为骨架替换模块 2。MAIN 是原厂长度，所以
   包也是原厂长度 99,051,117 字节。
4. validate_independently(packet, stock_dec, key_json, version) 加载 nikon-fw-key-tool 的
   decrypt_firmware.py，用它解密新包，调用 validate_firmware 核对模块目录和两级 CRC，再核对新包的
   5 个模块：模块 2 的名称等于 identity.module_name(version)，其余 4 个模块与原厂包逐字节相同。
"""

from __future__ import annotations

import binascii
import hashlib
import importlib.util
import json
import shutil
import sys
import types
from dataclasses import dataclass
from pathlib import Path

from . import fixtures, identity, z8ext_base
from .envelope import CARDWAV

REPO_ROOT = Path(__file__).resolve().parents[2]

STOCK_MAIN_LEN = 81_807_709
STOCK_PACKAGE_LEN = 99_051_117
DEFAULT_VERSION = "05.01.p0"
DEFAULT_OUT = REPO_ROOT / "build" / "fallback-0501p0"

# 输出目录里的文件名。
MAIN_FILE = "main.main"
REPORT_FILE = "report.json"

# validate_firmware 按模块目录的顺序列出模块。MAIN（eg2070_*.bi）是第 3 个，下标 2。
MODULE_COUNT = 5
MAIN_MODULE = 2

@dataclass
class FallbackResult:
    out_dir: Path
    main: Path
    package: Path
    main_sha256: str
    package_sha256: str
    build_id: int
    modules: list[tuple[str, int, int]]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_bytes(path: Path, what: str) -> bytes:
    """读一个输入文件。文件缺失或读不了时抛 RuntimeError，消息里带路径。"""
    try:
        return path.read_bytes()
    except OSError as err:
        raise RuntimeError(f"{path}: {what} is missing or unreadable") from err


def package_name(version: str = DEFAULT_VERSION) -> str:
    """版本 → 升级包文件名："05.01.p0" → "Z_8_0501p0.bin"。"""
    return f"Z_8_{version.replace('.', '')}.bin"


def _main_module_name(version: str) -> str:
    """MAIN 在模块目录里的名称，不带 NUL 填充："05.01.p0" → "eg2070_0501p0.bi"。"""
    return identity.module_name(version).rstrip(b"\x00").decode("ascii")


def stamp_fallback_main(
    base_main: bytes | bytearray, version: str = DEFAULT_VERSION
) -> tuple[bytearray, int]:
    """底座 MAIN 的副本盖上身份，返回（盖章后的镜像，Build ID）。输入不动。

    长度不是 STOCK_MAIN_LEN 时抛 ValueError。版本不合规矩时 ValueError 来自 identity.stamp_identity。
    """
    if len(base_main) != STOCK_MAIN_LEN:
        raise ValueError(
            f"the base MAIN must be {STOCK_MAIN_LEN} bytes to give a stock-length "
            f"package, got {len(base_main)}"
        )
    main = bytearray(base_main)
    return main, identity.stamp_identity(main, version)


def pack_stock_length(stamped: bytes, stock_package: bytes, version: str) -> bytes:
    """盖章后的 MAIN（原厂长度）→ 完整升级包（99,051,117 字节）。

    只调用 refs/z8-card-wav 的 z8cardwav（sys.path 注入后 import，不修改上游），做法与
    envelope.repack_package 相同：eg = main + CRC16（binascii.crc_hqx 大端 2 字节，eg 整体 CRC
    为 0），pack 以原厂包为骨架，模块 2（EG）换成 eg，模块名取 identity.module_name(version)。
    """
    name = _main_module_name(version)
    eg = stamped + binascii.crc_hqx(stamped, 0).to_bytes(2, "big")
    if binascii.crc_hqx(eg, 0) != 0:
        raise RuntimeError("the CRC16 trailer does not zero the EG CRC")
    # 不往 refs/z8-card-wav 里写字节码文件。
    sys.path.insert(0, str(CARDWAV))
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        from z8cardwav import envelope as z8env
        from z8cardwav import stack as z8stack
    finally:
        sys.dont_write_bytecode = saved
        if sys.path and sys.path[0] == str(CARDWAV):
            sys.path.remove(str(CARDWAV))
    return z8stack.pack(z8env.Package(stock_package), eg, name)


def _load_key_tool() -> types.ModuleType:
    """加载 nikon-fw-key-tool/decrypt_firmware.py。只读它的源码，不往上游目录里写字节码文件。"""
    path = fixtures.KEY_TOOL / "decrypt_firmware.py"
    spec = importlib.util.spec_from_file_location("z8aio_key_tool_decrypt", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = saved
    return module


def validate_independently(
    packet: bytes, stock_dec: bytes, key_json: Path, version: str
) -> list[tuple[str, int, int]]:
    """用 nikon-fw-key-tool 验包，返回新包的模块表 [(名称, 起点, 长度), ...]。

    packet 是新包的原始字节，stock_dec 是 decrypt_firmware.py 解密原厂包得到的文件内容，
    key_json 是密钥表。validate_firmware 抛 ValueError 时原样传出。

    核对四项。前三项任何一项不成立都抛 RuntimeError，第四项由 validate_firmware 抛 ValueError：
    1. 新包和原厂包各有 5 个模块；
    2. 新包模块 2 的名称等于 identity.module_name(version)（不带 NUL 填充）；
    3. 其余 4 个模块（下标 0、1、3、4）与原厂包同下标的模块同名且逐字节相同；
    4. 模块目录、模块 CRC 和包 CRC 由 validate_firmware 核对。
    """
    tool = _load_key_tool()
    t1, t2, t3 = tool.load_key(key_json)
    plain = tool.decrypt(packet, t1, t2, t3)
    body = memoryview(plain)[tool.HDR :]
    stock_body = memoryview(stock_dec)[tool.HDR :]
    modules = tool.validate_firmware(body)
    stock_modules = tool.validate_firmware(stock_body)
    if len(modules) != MODULE_COUNT or len(stock_modules) != MODULE_COUNT:
        raise RuntimeError(
            f"the package must hold {MODULE_COUNT} modules: the new package holds "
            f"{len(modules)}, the stock package holds {len(stock_modules)}"
        )
    expected = _main_module_name(version)
    if modules[MAIN_MODULE][0] != expected:
        raise RuntimeError(
            f"module {MAIN_MODULE} of the new package is named {modules[MAIN_MODULE][0]!r}, "
            f"expected {expected!r}"
        )
    for index in range(MODULE_COUNT):
        if index == MAIN_MODULE:
            continue
        name, start, length = modules[index]
        stock_name, stock_start, stock_length = stock_modules[index]
        same = name == stock_name and bytes(body[start : start + length]) == bytes(
            stock_body[stock_start : stock_start + stock_length]
        )
        if not same:
            raise RuntimeError(
                f"module {index} ({name}) of the new package differs from module {index} "
                f"({stock_name}) of the stock package"
            )
    return modules


def check_out_dir_replaceable(out_dir: Path, version: str = DEFAULT_VERSION) -> None:
    """核对接下来的构建能否删除并重建 out_dir。能就返回 None，不能就抛 RuntimeError。

    三种情况可以：out_dir 不存在；out_dir 是空目录；目录里只有 main.main、report.json 和本次
    版本的升级包 package_name(version) 这三个名字的普通文件，也就是本模块早先为同一个版本写出
    的文件。别的文件都不可以，包括别的版本的升级包和原厂的 Z_8_0311.bin。任何子目录，或者
    out_dir 存在但不是目录，同样不可以。RuntimeError 的消息里按名字顺序列出每一个外来条目。
    本函数只读目录，不改里面的任何东西。
    """
    out_dir = Path(out_dir)
    if not out_dir.exists():
        return
    if not out_dir.is_dir():
        raise RuntimeError(
            f"{out_dir} exists and is not a directory, so it is left untouched; "
            "pass another out_dir"
        )
    try:
        entries = sorted(out_dir.iterdir())
    except OSError as err:
        raise RuntimeError(f"{out_dir}: cannot list its entries: {err}") from err
    own = (MAIN_FILE, REPORT_FILE, package_name(version))
    foreign = [
        entry.name for entry in entries if not (entry.is_file() and entry.name in own)
    ]
    if foreign:
        raise RuntimeError(
            f"{out_dir} holds entries that this build does not write, so the directory is "
            f"left untouched: {', '.join(foreign)}. An existing output directory is replaced "
            f"only when it is empty or holds nothing but {MAIN_FILE}, {REPORT_FILE} and "
            f"{own[2]} (the package file of the version being built). Move those entries "
            "away or pass another out_dir."
        )


def build_fallback_package(
    base_main: Path,
    out_dir: Path = DEFAULT_OUT,
    version: str = DEFAULT_VERSION,
    allow_unpinned_base: bool = False,
) -> FallbackResult:
    """从底座 MAIN 构建第一回退包，返回结果。out_dir 是解析过符号链接的绝对路径。

    步骤：
    1. check_out_dir_replaceable(out_dir, version)。out_dir 已存在且含本模块不写的条目时抛
       RuntimeError，消息里列出每一个外来条目。out_dir 是 base_main 所在的目录时也抛
       RuntimeError，因为删除它就是删除本次的输入，目录里的内容一个字节不动。
    2. 读底座 MAIN，算 SHA-256。它与 z8ext_base.BASE_MAIN_SHA256 不同时抛 ValueError，消息里带
       两个哈希；allow_unpinned_base 为真时跳过这一项。
    3. 对底座跑 z8ext_base.assert_base_shape，不成立时抛 AssertionError。
    4. 盖章（stamp_fallback_main），封包（pack_stock_length），验包（validate_independently）。
    5. 写 out_dir：main.main、Z_8_<版本去掉点>.bin 和 report.json。out_dir 已存在时先删除整个
       目录，删除之前把第 1 步的核对再做一遍。前面任何一步报错，out_dir 一个字节不动。

    report.json 有五个键：version、build_id（形如 "0x8F848684"）、main_sha256、package_sha256、
    modules（[[名称, 起点, 长度], ...]）。它不含时间戳和路径，同样的输入得到同样的文件。
    """
    out_dir = Path(out_dir).resolve()
    if Path(base_main).resolve().parent == out_dir:
        raise RuntimeError(
            f"{out_dir} is the directory that holds the base MAIN {base_main}, so it is left "
            "untouched; pass another out_dir, the build never deletes its own input"
        )
    check_out_dir_replaceable(out_dir, version)
    base = _read_bytes(Path(base_main), "the base MAIN")
    found = _sha256(base)
    if not allow_unpinned_base and found != z8ext_base.BASE_MAIN_SHA256:
        raise ValueError(
            f"{base_main}: SHA-256 mismatch, expected {z8ext_base.BASE_MAIN_SHA256}, "
            f"found {found}; pass allow_unpinned_base (--allow-unpinned-base) to stamp "
            "a base that is not the pinned one"
        )
    z8ext_base.assert_base_shape(base)
    main, build_id = stamp_fallback_main(base, version)
    stock_package = _read_bytes(fixtures.STOCK_PACKAGE, "the stock package")
    packet = pack_stock_length(bytes(main), stock_package, version)
    stock_dec = _read_bytes(fixtures.STOCK_DEC, "the decrypted stock package")
    modules = validate_independently(packet, stock_dec, fixtures.ensure_key(), version)
    main_sha256 = _sha256(main)
    package_sha256 = _sha256(packet)
    report = {
        "version": version,
        "build_id": f"0x{build_id:08X}",
        "main_sha256": main_sha256,
        "package_sha256": package_sha256,
        "modules": [[name, start, length] for name, start, length in modules],
    }
    main_path = out_dir / MAIN_FILE
    package_path = out_dir / package_name(version)
    check_out_dir_replaceable(out_dir, version)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    main_path.write_bytes(main)
    package_path.write_bytes(packet)
    (out_dir / REPORT_FILE).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return FallbackResult(
        out_dir=out_dir,
        main=main_path,
        package=package_path,
        main_sha256=main_sha256,
        package_sha256=package_sha256,
        build_id=build_id,
        modules=modules,
    )
