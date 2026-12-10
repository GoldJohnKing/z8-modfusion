"""发布工具：基于预编译输入生成并验证 Nikon Z8 升级包。

与开发者流水线 z8aio.compose.compose() 的边界（严格区分，不得混用）：

- 输入：冻结版预编译 MAIN（Release 资产）+ 用户自备原厂 Z_8_0311.bin；
- 封包：复用 z8aio.envelope.repack——与 compose() 第 7 步完全相同的代码
  路径（内部 import refs/z8-card-wav 的 z8cardwav，纯 Python 标准库）；
- 校验：输入哈希与版本身份（z8aio.identity 公式作为只读对照）、封包
  结构读回（z8cardwav.stack.unpack 独立解析）、输出与冻结参考逐字节比对；
- 产物：升级包 + verification.json（PASS/FAIL/NOT_RUN）。

本模块不重新编译补丁、不整合功能、不改变固件内容。发布套件镜像仓库
目录布局（src/z8aio 子集 + refs/z8-card-wav 子集），因此同一代码在
仓库与用户套件中均可运行。
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from .identity import module_name

TOOL_VERSION = "1.0.0"
MANIFEST_SCHEMA = "z8-modfusion-release/v1"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_BUILD_ID_RE = re.compile(r"^0x[0-9A-F]{8}$")
_VERSION_RE = re.compile(r"^\d{2}\.\d{2}\.\w{2}$")


class ManifestError(ValueError):
    """manifest 缺失、损坏或字段不合法。"""


class ReleaseError(RuntimeError):
    """发布流程中的校验失败（对应 verification.json 的 FAIL 项）。"""


@dataclass(frozen=True)
class FileSpec:
    filename: str
    size: int
    sha256: str
    role: str
    source: str


@dataclass(frozen=True)
class Manifest:
    version: str
    build_id: int
    main: FileSpec
    stock: FileSpec
    output: FileSpec
    path: Path

    @property
    def module_name(self) -> str:
        """版本身份派生的包容器模块名（如 eg2070_0406p0.bi）。"""
        return module_name(self.version).rstrip(b"\x00").decode("ascii")


def _require_file_section(payload: dict, key: str, manifest_path: Path) -> FileSpec:
    section = payload.get(key)
    if not isinstance(section, dict):
        raise ManifestError(f"{manifest_path}: missing section '{key}'")
    for field in ("filename", "size", "sha256", "role", "source"):
        if field not in section:
            raise ManifestError(
                f"{manifest_path}: section '{key}' missing field '{field}'"
            )
    filename = section["filename"]
    if not isinstance(filename, str) or not filename or "/" in filename or "\\" in filename:
        raise ManifestError(f"{manifest_path}: section '{key}' has invalid filename")
    size = section["size"]
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise ManifestError(f"{manifest_path}: section '{key}' has invalid size")
    sha256 = section["sha256"]
    if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256):
        raise ManifestError(f"{manifest_path}: section '{key}' has invalid sha256")
    return FileSpec(
        filename=filename,
        size=size,
        sha256=sha256.lower(),
        role=str(section["role"]),
        source=str(section["source"]),
    )


def load_manifest(path: Path) -> Manifest:
    """加载并校验版本 manifest（发布输入的唯一哈希权威源）。"""
    path = Path(path)
    if not path.is_file():
        raise ManifestError(f"manifest file not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifest JSON parse error in {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ManifestError(f"{path}: manifest must be a JSON object")
    if payload.get("schema") != MANIFEST_SCHEMA:
        raise ManifestError(
            f"{path}: unsupported manifest schema {payload.get('schema')!r},"
            f" expected {MANIFEST_SCHEMA!r}"
        )
    version = payload.get("firmware_version")
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        raise ManifestError(
            f"{path}: invalid firmware_version {version!r},"
            " expected NN.NN.xx (8 chars)"
        )
    build_id = payload.get("build_id")
    if not isinstance(build_id, str) or not _BUILD_ID_RE.fullmatch(build_id):
        raise ManifestError(f"{path}: invalid build_id {build_id!r}, expected 0xXXXXXXXX")
    main = _require_file_section(payload, "main", path)
    stock = _require_file_section(payload, "stock_package", path)
    output = _require_file_section(payload, "output", path)
    try:
        module_name(version)
    except ValueError as exc:
        raise ManifestError(f"{path}: version {version!r} derives no module name: {exc}") from exc
    return Manifest(
        version=version,
        build_id=int(build_id, 16),
        main=main,
        stock=stock,
        output=output,
        path=path,
    )


@dataclass(frozen=True)
class Check:
    """单条校验结果（verification.json 的最小单元）。"""

    id: str
    status: str  # "PASS" | "FAIL" | "NOT_RUN"
    detail: str = ""


class CheckLog:
    """校验记录收集器：PASS/FAIL/NOT_RUN，结果判定只看 FAIL。"""

    def __init__(self) -> None:
        self.checks: list[Check] = []

    def ok(self, check_id: str, detail: str = "") -> None:
        self.checks.append(Check(check_id, "PASS", detail))

    def fail(self, check_id: str, detail: str = "") -> None:
        self.checks.append(Check(check_id, "FAIL", detail))

    def not_run(self, check_id: str, detail: str = "") -> None:
        self.checks.append(Check(check_id, "NOT_RUN", detail))

    @property
    def passed(self) -> bool:
        return not any(check.status == "FAIL" for check in self.checks)


def sha256_file(path: Path) -> str:
    """流式计算文件 SHA-256（不整读入内存）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _z8cardwav() -> tuple:
    """按 envelope.repack 同样的方式注入 refs/z8-card-wav 并 import。"""
    from .envelope import CARDWAV

    sys.path.insert(0, str(CARDWAV))
    try:
        from z8cardwav import envelope as z8env
        from z8cardwav import stack as z8stack
        from z8cardwav.envelope import require_official_input
    finally:
        if sys.path and sys.path[0] == str(CARDWAV):
            sys.path.remove(str(CARDWAV))
    return z8env, z8stack, require_official_input


def verify_main(path: Path, manifest: Manifest, log: CheckLog) -> bytes:
    """校验预编译 MAIN：存在、大小、SHA-256、六处身份读校验。

    身份校验以 z8aio.identity 的公式为只读对照，不写入任何字节。
    任一 FAIL 即抛 ReleaseError（log 已含该条记录）。
    """
    from .identity import (
        BUILD_ID_OFF,
        CRC16_HOOD_OFF,
        CRC16_HOOD_WORD,
        PUB_VER_OFF,
        RUNTIME_ID_OFF,
        TAIL_BANNER_LEN,
        TRAILER_ID_OFF,
        compute_build_id,
        pub_ver_words,
    )

    path = Path(path)
    spec = manifest.main
    if not path.is_file():
        log.fail("input.main.exists", f"file not found: {path}")
        raise ReleaseError("input.main.exists")
    log.ok("input.main.exists", str(path))

    size = path.stat().st_size
    if size != spec.size:
        log.fail("input.main.size", f"{size} != expected {spec.size}")
        raise ReleaseError("input.main.size")
    log.ok("input.main.size", str(size))

    digest = hashlib.sha256()
    data = path.read_bytes()
    digest.update(data)
    sha = digest.hexdigest()
    if sha != spec.sha256:
        log.fail("input.main.sha256", f"{sha} != expected {spec.sha256}")
        raise ReleaseError("input.main.sha256")
    log.ok("input.main.sha256", sha)

    version = manifest.version
    expect_pub = pub_ver_words(version[:5])
    if bytes(data[PUB_VER_OFF : PUB_VER_OFF + 12]) != expect_pub:
        log.fail(
            "main.identity.pub_ver",
            f"public-version instructions at 0x{PUB_VER_OFF:X} do not encode {version[:5]}",
        )
        raise ReleaseError("main.identity.pub_ver")
    log.ok("main.identity.pub_ver", version[:5])

    ident = version.encode("ascii") + b"\x00"
    for check_id, offset in (
        ("main.identity.runtime_id", RUNTIME_ID_OFF),
        ("main.identity.trailer_id", TRAILER_ID_OFF),
    ):
        if bytes(data[offset : offset + 9]) != ident:
            log.fail(check_id, f"identity at 0x{offset:X} is not {version!r}")
            raise ReleaseError(check_id)
        log.ok(check_id, version)

    banner = b"Ver." + version.encode("ascii") + b"\x00"
    if len(banner) != TAIL_BANNER_LEN or bytes(data[-TAIL_BANNER_LEN:]) != banner:
        log.fail("main.identity.tail_banner", "tail banner does not match version")
        raise ReleaseError("main.identity.tail_banner")
    log.ok("main.identity.tail_banner", banner.decode("ascii").rstrip("\x00"))

    if bytes(data[CRC16_HOOD_OFF : CRC16_HOOD_OFF + 4]) != CRC16_HOOD_WORD:
        log.fail(
            "main.identity.crc16_hood",
            f"CRC16 neighborhood at 0x{CRC16_HOOD_OFF:X} drifted",
        )
        raise ReleaseError("main.identity.crc16_hood")
    log.ok("main.identity.crc16_hood", CRC16_HOOD_WORD.hex())

    stored_bid = struct.unpack_from("<I", data, BUILD_ID_OFF)[0]
    computed_bid = compute_build_id(data)
    if stored_bid != computed_bid or stored_bid != manifest.build_id:
        log.fail(
            "main.identity.build_id",
            f"stored 0x{stored_bid:08X} != computed 0x{computed_bid:08X}"
            f" or manifest 0x{manifest.build_id:08X}",
        )
        raise ReleaseError("main.identity.build_id")
    log.ok("main.identity.build_id", f"0x{stored_bid:08X}")

    return data


def load_stock(path: Path, manifest: Manifest, log: CheckLog) -> tuple[bytes, object]:
    """校验并解析原厂包：存在、大小、SHA-256、官方输入、容器结构。

    返回 (原始字节, z8cardwav.envelope.Package)。Package 自身完成
    XOR 表恢复与全结构校验；require_official_input 额外钉死官方哈希。
    """
    path = Path(path)
    spec = manifest.stock
    if not path.is_file():
        log.fail("input.stock.exists", f"file not found: {path}")
        raise ReleaseError("input.stock.exists")
    log.ok("input.stock.exists", str(path))

    size = path.stat().st_size
    if size != spec.size:
        log.fail("input.stock.size", f"{size} != expected {spec.size}")
        raise ReleaseError("input.stock.size")
    log.ok("input.stock.size", str(size))

    raw = path.read_bytes()
    sha = sha256_file(path)
    if sha != spec.sha256:
        log.fail("input.stock.sha256", f"{sha} != expected {spec.sha256}")
        raise ReleaseError("input.stock.sha256")
    log.ok("input.stock.sha256", sha)

    z8env, _z8stack, require_official_input = _z8cardwav()
    try:
        require_official_input(raw)
    except ValueError as exc:
        log.fail("input.stock.official", str(exc))
        raise ReleaseError("input.stock.official") from exc
    log.ok("input.stock.official", "matches official Nikon Z8 C 3.11 input profile")

    try:
        package = z8env.Package(raw)
    except ValueError as exc:
        log.fail("input.stock.structure", str(exc))
        raise ReleaseError("input.stock.structure") from exc
    log.ok("input.stock.structure", "package decoded, 5 modules verified")
    return raw, package