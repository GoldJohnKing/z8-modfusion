"""发布工具：基于预编译补丁与自备原厂包生成并验证 Nikon Z8 升级包。

与开发者流水线 z8aio.compose.compose() 的边界（严格区分，不得混用）：

- 输入：用户自备原厂 Z_8_0311.bin + 预编译补丁（copy/data 记录，
  不携带原厂固件内容）；
- 流程：校验原厂包 → 提取 stock MAIN → 应用补丁（结果哈希钉死为
  冻结合成 MAIN）→ 封包复用 z8aio.envelope.repack（与 compose() 第 7
  步完全相同的代码路径，内部 import refs/z8-card-wav 的 z8cardwav，
  纯 Python 标准库）→ 读回验证（z8cardwav.stack.unpack 独立解析）；
- 校验：输入哈希与身份、补丁记录结构、补丁结果冻结哈希、输出冻结
  哈希；产物升级包 + verification.json（PASS/FAIL/NOT_RUN）。

本模块不重新编译补丁、不整合功能、不改变固件内容。发布套件镜像仓库
目录布局（src/z8aio 子集 + refs/z8-card-wav 子集），因此同一代码在
仓库与用户套件中均可运行。补丁生成（render_patch/diff_records）是
开发侧功能，需要 numpy；用户侧流程不触碰。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import sys
import tempfile
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .identity import module_name

TOOL_VERSION = "1.2.0"
MANIFEST_SCHEMA = "z8-modfusion-release/v4"
COMBINATIONS_SCHEMA = "z8-modfusion-model-combinations/v2"
REPO_ROOT = Path(__file__).resolve().parents[2]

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
class HashRef:
    """仅哈希与长度的参照（无独立文件形态，如提取自原厂包的 stock MAIN）。"""

    size: int
    sha256: str


@dataclass(frozen=True)
class CombinationExpectation:
    """单个对焦优化模型组合的预置期望（来自 model-combinations.json）。"""

    key: str
    build_id: int
    target_main_sha256: str
    output_size: int
    output_sha256: str


@dataclass(frozen=True)
class Manifest:
    version: str
    build_id: int
    base_build_id: int
    device_verified: bool
    patch: FileSpec
    combinations: FileSpec
    stock: FileSpec
    stock_main: HashRef
    base_main: HashRef
    target_main: HashRef
    output: FileSpec
    path: Path

    @property
    def module_name(self) -> str:
        """版本身份派生的包容器模块名（如 eg2070_0501p1.bi）。"""
        return module_name(self.version).rstrip(b"\x00").decode("ascii")


def _require_file_section(
    payload: dict, key: str, manifest_path: Path, *, require_source: bool = True
) -> FileSpec:
    section = payload.get(key)
    if not isinstance(section, dict):
        raise ManifestError(f"{manifest_path}: missing section '{key}'")
    required_fields = (
        ("filename", "size", "sha256", "role", "source")
        if require_source
        else ("filename", "size", "sha256", "role")
    )
    for field in required_fields:
        if field not in section:
            raise ManifestError(
                f"{manifest_path}: section '{key}' missing field '{field}'"
            )
    filename = section["filename"]
    if (
        not isinstance(filename, str)
        or not filename
        or "/" in filename
        or "\\" in filename
        or filename in (".", "..")
    ):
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
        source=str(section.get("source", "")),
    )


def _require_hash_ref(payload: dict, key: str, manifest_path: Path) -> HashRef:
    section = payload.get(key)
    if not isinstance(section, dict) or "size" not in section or "sha256" not in section:
        raise ManifestError(f"{manifest_path}: missing or invalid section '{key}'")
    size = section["size"]
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise ManifestError(f"{manifest_path}: section '{key}' has invalid size")
    sha256 = section["sha256"]
    if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256):
        raise ManifestError(f"{manifest_path}: section '{key}' has invalid sha256")
    return HashRef(size=size, sha256=sha256.lower())


def load_manifest(path: Path) -> Manifest:
    """加载并校验版本 manifest（发布输入的唯一哈希权威源）。"""
    path = Path(path)
    try:
        is_file = path.is_file()
    except OSError as exc:
        raise ManifestError(f"cannot access manifest {path}: {exc}") from exc
    if not is_file:
        raise ManifestError(f"manifest file not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ManifestError(f"cannot read manifest {path}: {exc}") from exc
    try:
        payload = json.loads(text)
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
    base_build_id = payload.get("base_build_id")
    if not isinstance(base_build_id, str) or not _BUILD_ID_RE.fullmatch(base_build_id):
        raise ManifestError(
            f"{path}: invalid base_build_id {base_build_id!r}, expected 0xXXXXXXXX"
        )
    # schema v3 起必填：真机验证状态只接受 JSON 的 true 或 false（bool），
    # 缺失、字符串、数字或 null 一律拒绝，避免把「未验证」静默当成已验证。
    if "device_verified" not in payload:
        raise ManifestError(f"{path}: missing required field 'device_verified'")
    device_verified = payload["device_verified"]
    if not isinstance(device_verified, bool):
        raise ManifestError(
            f"{path}: invalid device_verified {device_verified!r}, expected true or false"
        )
    patch = _require_file_section(payload, "patch", path)
    combinations = _require_file_section(
        payload, "combinations", path, require_source=False
    )
    stock = _require_file_section(payload, "stock_package", path)
    stock_main = _require_hash_ref(payload, "stock_main", path)
    base_main = _require_hash_ref(payload, "base_main", path)
    target_main = _require_hash_ref(payload, "target_main", path)
    output = _require_file_section(payload, "output", path)
    try:
        module_name(version)
    except ValueError as exc:
        raise ManifestError(f"{path}: version {version!r} derives no module name: {exc}") from exc
    return Manifest(
        version=version,
        build_id=int(build_id, 16),
        base_build_id=int(base_build_id, 16),
        device_verified=device_verified,
        patch=patch,
        combinations=combinations,
        stock=stock,
        stock_main=stock_main,
        base_main=base_main,
        target_main=target_main,
        output=output,
        path=path,
    )


def load_combinations(
    path: Path,
    expected: FileSpec,
    *,
    log: CheckLog | None = None,
) -> dict[str, CombinationExpectation]:
    """加载并校验全部 7 类模型组合的预置哈希映射表。"""
    path = Path(path)

    def fail(check_id: str, detail: str) -> None:
        if log is not None:
            log.fail(check_id, detail)
        raise ReleaseError(check_id)

    try:
        is_file = path.is_file()
    except OSError as exc:
        fail("input.combinations.read", f"cannot access {path}: {exc}")
    if not is_file:
        fail("input.combinations.exists", f"file not found: {path}")
    if log is not None:
        log.ok("input.combinations.exists", str(path))

    try:
        raw = path.read_bytes()
    except OSError as exc:
        fail("input.combinations.read", f"cannot read {path}: {exc}")
    if len(raw) != expected.size:
        fail("input.combinations.size", f"{len(raw)} != expected {expected.size}")
    if log is not None:
        log.ok("input.combinations.size", str(len(raw)))

    sha = hashlib.sha256(raw).hexdigest()
    if sha != expected.sha256:
        fail("input.combinations.sha256", f"{sha} != expected {expected.sha256}")
    if log is not None:
        log.ok("input.combinations.sha256", sha)

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail("input.combinations.parse", f"cannot parse {path}: {exc}")
    if not isinstance(payload, dict) or payload.get("schema") != COMBINATIONS_SCHEMA:
        fail(
            "input.combinations.schema",
            f"unsupported combinations schema {payload.get('schema') if isinstance(payload, dict) else None!r}",
        )
    entries = payload.get("combinations")
    if not isinstance(entries, dict) or not entries:
        fail("input.combinations.entries", "missing or empty 'combinations' mapping")

    result: dict[str, CombinationExpectation] = {}
    for key, entry in entries.items():
        if not isinstance(key, str) or not isinstance(entry, dict):
            fail("input.combinations.entries", f"invalid combination entry: {key!r}")
        bid = entry.get("build_id")
        if not isinstance(bid, str) or not _BUILD_ID_RE.fullmatch(bid):
            fail("input.combinations.entries", f"invalid build_id for {key!r}: {bid!r}")
        main_sha = entry.get("target_main_sha256")
        if not isinstance(main_sha, str) or not _SHA256_RE.fullmatch(main_sha):
            fail("input.combinations.entries", f"invalid target_main_sha256 for {key!r}")
        out_size = entry.get("output_size")
        if not isinstance(out_size, int) or isinstance(out_size, bool) or out_size <= 0:
            fail("input.combinations.entries", f"invalid output_size for {key!r}")
        out_sha = entry.get("output_sha256")
        if not isinstance(out_sha, str) or not _SHA256_RE.fullmatch(out_sha):
            fail("input.combinations.entries", f"invalid output_sha256 for {key!r}")
        result[key] = CombinationExpectation(
            key=key,
            build_id=int(bid, 16),
            target_main_sha256=main_sha.lower(),
            output_size=out_size,
            output_sha256=out_sha.lower(),
        )
    return result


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


def verify_main_identity(
    main: bytes,
    manifest: Manifest,
    log: CheckLog,
    *,
    expected_build_id: int | None = None,
) -> None:
    """对合成 MAIN 做六处身份读校验（结果侧；公式来自 z8aio.identity）。

    不写入任何字节；任一 FAIL 即抛 ReleaseError（log 已含该条记录）。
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

    data = main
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

    target_bid = manifest.build_id if expected_build_id is None else expected_build_id
    stored_bid = struct.unpack_from("<I", data, BUILD_ID_OFF)[0]
    computed_bid = compute_build_id(data)
    if stored_bid != computed_bid or stored_bid != target_bid:
        log.fail(
            "main.identity.build_id",
            f"stored 0x{stored_bid:08X} != computed 0x{computed_bid:08X}"
            f" or expected 0x{target_bid:08X}",
        )
        raise ReleaseError("main.identity.build_id")
    log.ok("main.identity.build_id", f"0x{stored_bid:08X}")


def extract_stock_main(package: object, manifest: Manifest, log: CheckLog) -> bytes:
    """从已解析原厂包提取 stock MAIN（EG 模块去掉 2 字节 CRC 尾）。

    Package 已校验 EG 模块 CRC（含尾余零）；此处按 manifest 钉住提取
    结果（BASELINE 的 stock MAIN 基准 2b43a31c…）。
    """
    eg = package.eg
    if len(eg) != manifest.stock_main.size + 2:
        log.fail(
            "input.stock_main.size",
            f"EG module {len(eg)} != expected {manifest.stock_main.size + 2}",
        )
        raise ReleaseError("input.stock_main.size")
    main = bytes(eg[:-2])
    sha = hashlib.sha256(main).hexdigest()
    if sha != manifest.stock_main.sha256:
        log.fail(
            "input.stock_main.sha256",
            f"{sha} != expected {manifest.stock_main.sha256}",
        )
        raise ReleaseError("input.stock_main.sha256")
    log.ok("input.stock_main.sha256", sha)
    return main


def _load_patch_blob(path: Path, manifest: Manifest, log: CheckLog) -> bytes:
    """补丁文件的存在、大小与 SHA-256 校验（load_patch / load_patch_stream 共用）。"""
    path = Path(path)
    spec = manifest.patch
    try:
        is_file = path.is_file()
    except OSError as exc:
        log.fail("input.patch.read", f"cannot access {path}: {exc}")
        raise ReleaseError("input.patch.read") from exc
    if not is_file:
        log.fail("input.patch.exists", f"file not found: {path}")
        raise ReleaseError("input.patch.exists")
    log.ok("input.patch.exists", str(path))

    try:
        size = path.stat().st_size
    except OSError as exc:
        log.fail("input.patch.read", f"cannot stat {path}: {exc}")
        raise ReleaseError("input.patch.read") from exc
    if size != spec.size:
        log.fail("input.patch.size", f"{size} != expected {spec.size}")
        raise ReleaseError("input.patch.size")
    log.ok("input.patch.size", str(size))

    try:
        blob = path.read_bytes()
    except OSError as exc:
        log.fail("input.patch.read", f"cannot read {path}: {exc}")
        raise ReleaseError("input.patch.read") from exc
    sha = hashlib.sha256(blob).hexdigest()
    if sha != spec.sha256:
        log.fail("input.patch.sha256", f"{sha} != expected {spec.sha256}")
        raise ReleaseError("input.patch.sha256")
    log.ok("input.patch.sha256", sha)
    return blob


def _validate_patch_header(header: dict, manifest: Manifest, log: CheckLog) -> None:
    """补丁头与 manifest 的交叉核对（load_patch / load_patch_stream 共用）。

    schema、版本、Build ID 与 stock/target MAIN 参照任一不符即记录对应
    FAIL 检查项并抛 ReleaseError。
    """
    if header.get("schema") != PATCH_SCHEMA:
        log.fail("patch.schema", f"unsupported patch schema {header.get('schema')!r}")
        raise ReleaseError("patch.schema")
    log.ok("patch.schema", PATCH_SCHEMA)
    if header.get("firmware_version") != manifest.version:
        log.fail(
            "patch.version",
            f"{header.get('firmware_version')!r} != {manifest.version!r}",
        )
        raise ReleaseError("patch.version")
    log.ok("patch.version", manifest.version)
    bid = header.get("build_id")
    if bid != f"0x{manifest.base_build_id:08X}":
        log.fail("patch.build_id", f"{bid!r} != 0x{manifest.base_build_id:08X}")
        raise ReleaseError("patch.build_id")
    log.ok("patch.build_id", bid)
    for key, ref in (
        ("stock_main", manifest.stock_main),
        ("target_main", manifest.base_main),
    ):
        section = header.get(key)
        if (
            not isinstance(section, dict)
            or section.get("size") != ref.size
            or section.get("sha256") != ref.sha256
        ):
            log.fail(f"patch.{key}", f"patch {key} reference differs from manifest")
            raise ReleaseError(f"patch.{key}")
        log.ok(f"patch.{key}", ref.sha256)


def load_patch(path: Path, manifest: Manifest, log: CheckLog) -> dict:
    """校验补丁文件（存在/大小/SHA-256），解析并与 manifest 交叉核对。"""
    blob = _load_patch_blob(path, manifest, log)

    try:
        patch = parse_patch(blob)
    except PatchError as exc:
        log.fail("patch.parse", str(exc))
        raise ReleaseError("patch.parse") from exc
    _validate_patch_header(patch, manifest, log)
    if not isinstance(patch.get("records"), list):
        log.fail("patch.records", "records must be a list")
        raise ReleaseError("patch.records")
    log.ok("patch.records", f"{len(patch['records'])} records loaded")
    return patch


def load_patch_stream(path: Path, manifest: Manifest, log: CheckLog) -> PatchStream:
    """校验补丁文件与头交叉核对，返回未展开的二进制记录流。

    与 load_patch 相同的存在/大小/SHA-256 与头交叉核对，但不把记录
    展开为字典列表（数百万条记录的双份内存展开是旧路径的峰值来源）；
    记录级校验由 apply_patch_stream 在单遍扫描中完成。
    """
    blob = _load_patch_blob(path, manifest, log)
    try:
        header, stream, record_count = _parse_patch_raw(blob)
    except PatchError as exc:
        log.fail("patch.parse", str(exc))
        raise ReleaseError("patch.parse") from exc
    _validate_patch_header(header, manifest, log)
    log.ok("patch.records", f"{record_count} records loaded")
    return PatchStream(header=header, stream=stream, record_count=record_count)


def apply_patch(patch: dict, stock_main: bytes, manifest: Manifest, log: CheckLog) -> bytes:
    """按记录应用补丁并全量校验，返回合成 MAIN。

    校验：记录字段类型与范围、dst 升序不重叠、copy 源界内、不跨越
    stock/target 边界、追加区（stock 之后）被记录全覆盖无间隙；应用后
    结果大小与 SHA-256 必须等于 manifest.target_main。
    """

    def bad(message: str) -> None:
        log.fail("patch.apply", message)
        raise ReleaseError("patch.apply")

    records = patch["records"]
    stock_len = len(stock_main)
    target_len = manifest.base_main.size
    if stock_len != manifest.stock_main.size:
        bad(f"stock main length {stock_len} != manifest {manifest.stock_main.size}")
    validated = []
    prev_end = -1
    for rec in records:
        if not isinstance(rec, dict) or rec.get("op") not in ("copy", "data"):
            bad(f"invalid record: {str(rec)[:80]}")
        op = rec["op"]
        dst = rec.get("dst")
        if not isinstance(dst, int) or isinstance(dst, bool) or dst < 0:
            bad(f"invalid dst in record: {str(rec)[:80]}")
        if op == "copy":
            src = rec.get("src")
            length = rec.get("len")
            if (
                not isinstance(src, int)
                or isinstance(src, bool)
                or not isinstance(length, int)
                or isinstance(length, bool)
            ):
                bad(f"invalid copy record fields: {str(rec)[:80]}")
            if src < 0 or src + length > stock_len:
                bad(f"copy source out of bounds: src {src} len {length}")
            data = None
        else:
            hexdata = rec.get("hex")
            if not isinstance(hexdata, str):
                bad(f"invalid data record fields: {str(rec)[:80]}")
            try:
                data = bytes.fromhex(hexdata)
            except ValueError:
                bad(f"data record hex decode failed at dst {dst}")
            length = len(data)
            src = None
        if length <= 0:
            bad(f"non-positive record length at dst {dst}")
        if dst < prev_end:
            bad(f"records not sorted or overlapping at dst {dst}")
        if dst + length > target_len:
            bad(f"record out of target bounds at dst {dst}")
        if dst < stock_len and dst + length > stock_len:
            bad(f"record straddles stock/append boundary at dst {dst}")
        validated.append((op, dst, src, length, data))
        prev_end = dst + length

    covered = stock_len
    for _op, dst, _src, length, _data in validated:
        if dst < stock_len:
            continue
        if dst != covered:
            bad(f"append region gap or disorder at dst {dst}")
        covered = dst + length
    if covered != target_len:
        bad("append region not fully covered")

    out = bytearray(stock_main) + bytearray(target_len - stock_len)
    for op, dst, src, length, data in validated:
        if op == "copy":
            out[dst : dst + length] = stock_main[src : src + length]
        else:
            out[dst : dst + length] = data
    result = bytes(out)
    sha = hashlib.sha256(result).hexdigest()
    if sha != manifest.base_main.sha256:
        log.fail(
            "main.result.sha256",
            f"{sha} != expected {manifest.base_main.sha256}",
        )
        raise ReleaseError("main.result.sha256")
    log.ok("main.result.sha256", sha)
    copies = sum(1 for op, *_ in validated if op == "copy")
    log.ok(
        "patch.apply",
        f"{len(validated)} records applied ({copies} copy /"
        f" {len(validated) - copies} data), result main verified",
    )
    return result


def apply_patch_stream(
    patch: PatchStream, stock_main: bytes, manifest: Manifest, log: CheckLog
) -> bytes:
    """流式单遍校验并应用补丁记录流，返回合成 MAIN。

    与 apply_patch 拒绝同一组非法记录：长度为正、dst 升序不重叠（二
    进制流的 dst 增量编码使乱序与重叠无法表达，仍保留防御检查）、copy
    源界内、不越 target 边界、不跨 stock/append 边界、追加区无间隙全
    覆盖、流结构完整（截断/未知 tag/超长 varuint）、记录总数等于
    record_count；应用后结果 SHA-256 必须等于 manifest.target_main。
    单遍扫描中直接写入本地 out bytearray，任一失败即抛 ReleaseError，
    不产出半成品。
    """

    def bad(message: str) -> None:
        log.fail("patch.apply", message)
        raise ReleaseError("patch.apply")

    stock_len = len(stock_main)
    target_len = manifest.base_main.size
    if stock_len != manifest.stock_main.size:
        bad(f"stock main length {stock_len} != manifest {manifest.stock_main.size}")
    if target_len < stock_len:
        bad(f"target main shorter than stock main: {target_len} < {stock_len}")
    out = bytearray(target_len)
    out[:stock_len] = stock_main
    covered = stock_len
    prev_end = -1
    count = 0
    copies = 0
    try:
        with memoryview(stock_main) as stock_view:
            for op, dst, src, length, data in _iter_record_stream(patch.stream):
                count += 1
                if length <= 0:
                    bad(f"non-positive record length at dst {dst}")
                if dst < prev_end:
                    bad(f"records not sorted or overlapping at dst {dst}")
                if dst + length > target_len:
                    bad(f"record out of target bounds at dst {dst}")
                if dst < stock_len and dst + length > stock_len:
                    bad(f"record straddles stock/append boundary at dst {dst}")
                if op == "copy":
                    if src + length > stock_len:
                        bad(f"copy source out of bounds: src {src} len {length}")
                    out[dst : dst + length] = stock_view[src : src + length]
                    copies += 1
                else:
                    out[dst : dst + length] = data
                if dst >= stock_len:
                    if dst != covered:
                        bad(f"append region gap or disorder at dst {dst}")
                    covered = dst + length
                prev_end = dst + length
    except PatchError as exc:
        bad(f"malformed record stream: {exc}")
    if count != patch.record_count:
        bad(f"record count mismatch: stream {count} != header {patch.record_count}")
    if covered != target_len:
        bad("append region not fully covered")
    result = bytes(out)
    del out
    sha = hashlib.sha256(result).hexdigest()
    if sha != manifest.base_main.sha256:
        log.fail(
            "main.result.sha256",
            f"{sha} != expected {manifest.base_main.sha256}",
        )
        raise ReleaseError("main.result.sha256")
    log.ok("main.result.sha256", sha)
    log.ok(
        "patch.apply",
        f"{count} records applied ({copies} copy /"
        f" {count - copies} data), result main verified",
    )
    return result


def load_stock(path: Path, manifest: Manifest, log: CheckLog) -> tuple[bytes, object]:
    """校验并解析原厂包：存在、大小、SHA-256、官方输入、容器结构。

    返回 (原始字节, z8cardwav.envelope.Package)。Package 自身完成
    XOR 表恢复与全结构校验；require_official_input 额外钉死官方哈希。
    """
    path = Path(path)
    spec = manifest.stock
    try:
        is_file = path.is_file()
    except OSError as exc:
        log.fail("input.stock.read", f"cannot access {path}: {exc}")
        raise ReleaseError("input.stock.read") from exc
    if not is_file:
        log.fail("input.stock.exists", f"file not found: {path}")
        raise ReleaseError("input.stock.exists")
    log.ok("input.stock.exists", str(path))

    try:
        size = path.stat().st_size
    except OSError as exc:
        log.fail("input.stock.read", f"cannot stat {path}: {exc}")
        raise ReleaseError("input.stock.read") from exc
    if size != spec.size:
        log.fail("input.stock.size", f"{size} != expected {spec.size}")
        raise ReleaseError("input.stock.size")
    log.ok("input.stock.size", str(size))

    try:
        raw = path.read_bytes()
    except OSError as exc:
        log.fail("input.stock.read", f"cannot read {path}: {exc}")
        raise ReleaseError("input.stock.read") from exc
    sha = hashlib.sha256(raw).hexdigest()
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


def verify_package_bytes(
    pkg: bytes,
    main: bytes,
    stock_package: object,
    manifest: Manifest,
    log: CheckLog,
    *,
    expected_output_size: int | None = None,
    expected_output_sha256: str | None = None,
) -> None:
    """对生成包做结构读回与冻结参考比对。

    读回用 z8cardwav.stack.unpack（独立解析：SHA1、包 CRC16、模块目录、
    逐模块 CRC、模块名、未选模块与原厂逐字节一致、总长），再比对读回
    EG 与「补丁结果 MAIN + CRC16 尾巴」逐字节一致。
    """
    import binascii

    exp_size = (
        manifest.output.size if expected_output_size is None else expected_output_size
    )
    exp_sha = (
        manifest.output.sha256
        if expected_output_sha256 is None
        else expected_output_sha256
    )
    if len(pkg) != exp_size:
        log.fail("output.size", f"{len(pkg)} != expected {exp_size}")
        raise ReleaseError("output.size")
    log.ok("output.size", str(len(pkg)))

    sha = hashlib.sha256(pkg).hexdigest()
    if sha != exp_sha:
        log.fail("output.sha256", f"{sha} != expected {exp_sha}")
        raise ReleaseError("output.sha256")
    log.ok("output.sha256", sha)

    crc_val = binascii.crc_hqx(main, 0)
    crc_bytes = crc_val.to_bytes(2, "big")
    if binascii.crc_hqx(crc_bytes, crc_val) != 0:
        log.fail("container.eg_crc16", "EG CRC16 trailer does not zero the module CRC")
        raise ReleaseError("container.eg_crc16")

    _, z8stack, _ = _z8cardwav()
    try:
        eg_read = z8stack.unpack(stock_package, pkg, manifest.module_name)
    except ValueError as exc:
        log.fail("container.readback", str(exc))
        raise ReleaseError("container.readback") from exc
    log.ok(
        "container.readback",
        "package decoded: SHA1, body CRC16, module directory, module CRC16,"
        " module names, unselected modules unchanged",
    )

    with memoryview(eg_read) as eg_view, memoryview(main) as main_view:
        eg_matches = (
            len(eg_view) == len(main_view) + 2
            and eg_view[:-2] == main_view
            and eg_view[-2:] == crc_bytes
        )
    if not eg_matches:
        log.fail(
            "container.eg_matches_main",
            "readback EG differs from patched main + CRC16 trailer",
        )
        raise ReleaseError("container.eg_matches_main")
    log.ok(
        "container.eg_matches_main",
        f"{len(eg_read)} bytes identical to patched main + CRC16 trailer",
    )

    log.not_run(
        "independent.alternate_decoder",
        "开发者发布前验证项（nikon-fw-key-tool 另一套解封实现，需四机型原厂"
        "固件与 numpy）；用户侧不执行",
    )


def build_package(
    main: bytes,
    stock: bytes,
    manifest: Manifest,
    log: CheckLog,
    *,
    stock_pkg: object | None = None,
    expected_output_size: int | None = None,
    expected_output_sha256: str | None = None,
) -> bytes:
    """封包：复用 z8aio.envelope.repack_package（与 compose() 第 7 步同源）。

    调用方已持有解包后的 stock_pkg（如 load_stock 返回值）时直接复用，
    重封与读回共享同一实例；未传入时仅构造一次 z8cardwav.envelope.Package。
    """
    from .envelope import repack_package

    if stock_pkg is None:
        z8env, _, _ = _z8cardwav()
        stock_pkg = z8env.Package(stock)
    pkg = repack_package(main, stock_pkg, version=manifest.version)
    verify_package_bytes(
        pkg,
        main,
        stock_pkg,
        manifest,
        log,
        expected_output_size=expected_output_size,
        expected_output_sha256=expected_output_sha256,
    )
    return pkg


def _atomic_write_bytes(
    path: Path,
    data: bytes,
    *,
    attempts: int = 3,
    expected_sha256: str | None = None,
) -> None:
    """临时文件写盘、盘上哈希复核、原子替换；失败不留残迹。

    磁盘满、目录只读、Windows 上目标被占用等系统错误统一转为
    ReleaseError（附原因），不向用户抛裸 traceback。
    """
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ReleaseError(
            f"cannot create output directory {path.parent}: {exc}"
        ) from exc
    tmp: Path | None = None
    try:
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                tmp = Path(handle.name)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            target = tmp if tmp is not None else path.parent
            raise ReleaseError(
                f"cannot write temporary file {target}: {exc}"
            ) from exc
        target_sha = (
            expected_sha256
            if expected_sha256 is not None
            else hashlib.sha256(data).hexdigest()
        )
        try:
            actual_sha = sha256_file(tmp)
        except OSError as exc:
            raise ReleaseError(
                f"cannot verify temporary file {tmp}: {exc}"
            ) from exc
        if actual_sha != target_sha:
            raise ReleaseError(f"on-disk verification of temporary file failed: {tmp}")
        for attempt in range(attempts):
            try:
                os.replace(tmp, path)
                return
            except OSError as exc:
                if attempt == attempts - 1:
                    raise ReleaseError(f"cannot replace {path}: {exc}") from exc
                time.sleep(0.2)  # Windows 目标文件被占用时短暂重试
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def write_report(
    path: Path,
    *,
    mode: str,
    manifest: Manifest,
    inputs: dict,
    checks: list,
    output: dict | None,
    result: str,
    build_id: int | None = None,
    model_selection: dict[str, str] | None = None,
    combination_key: str | None = None,
) -> None:
    """写 verification.json（同样走原子替换；瞬时失败重试一次）。"""
    effective_bid = manifest.build_id if build_id is None else build_id
    report: dict[str, object] = {
        "schema": "z8-modfusion-verification/v2",
        "tool": "z8aio-release",
        "tool_version": TOOL_VERSION,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "mode": mode,
        "firmware_version": manifest.version,
        "build_id": f"0x{effective_bid:08X}",
        "manifest": str(manifest.path),
        "inputs": inputs,
        "checks": [
            {"id": check.id, "status": check.status, "detail": check.detail}
            for check in checks
        ],
        "output": output,
        "result": result,
    }
    if combination_key is not None:
        report["combination_key"] = combination_key
    if model_selection is not None:
        report["model_selection"] = dict(model_selection)
    blob = json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    try:
        _atomic_write_bytes(path, blob)
    except (ReleaseError, OSError):
        time.sleep(0.2)  # 瞬时写盘失败重试一次
        _atomic_write_bytes(path, blob)


def _observed(path: Path) -> dict:
    path = Path(path)
    try:
        if not path.is_file():
            return {"path": str(path), "size": None, "sha256": None}
        return {
            "path": str(path),
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
    except OSError as exc:
        return {
            "path": str(path),
            "size": None,
            "sha256": None,
            "error": str(exc),
        }


def _logged_pass_detail(log: CheckLog, check_id: str) -> str | None:
    for check in reversed(log.checks):
        if check.id == check_id and check.status == "PASS":
            return check.detail
    return None


def _report_path(output_dir: Path) -> Path:
    return Path(output_dir) / "verification.json"


def _apply_models(
    stock_main: bytes,
    base_main: bytes,
    selection: dict[str, str],
    combo: CombinationExpectation,
    models_dir: Path | None,
    log: CheckLog,
) -> bytes:
    """将选中的 7 类模型叠加到 base_main，重算 Build ID 并按组合表校验。

    全部类别均选 stock 时跳过所有模型写入，但仍重算 Build ID 并校验组合哈希。
    """
    from .identity import BUILD_ID_OFF, compute_build_id
    from .models import derive_models

    try:
        writes = derive_models(
            stock_main, base_main, models_dir=models_dir, selection=selection
        )
    except (RuntimeError, ValueError, OSError) as exc:
        log.fail("models.apply", str(exc))
        raise ReleaseError("models.apply") from exc

    buf = bytearray(base_main)
    for w in writes:
        buf[w.offset : w.offset + len(w.new)] = w.new
    bid = compute_build_id(buf)
    struct.pack_into("<I", buf, BUILD_ID_OFF, bid)
    result = bytes(buf)
    del buf

    if bid != combo.build_id:
        log.fail(
            "models.build_id",
            f"computed 0x{bid:08X} != expected 0x{combo.build_id:08X} ({combo.key})",
        )
        raise ReleaseError("models.build_id")
    log.ok("models.build_id", f"0x{bid:08X}")

    sha = hashlib.sha256(result).hexdigest()
    if sha != combo.target_main_sha256:
        log.fail(
            "models.main.sha256",
            f"{sha} != expected {combo.target_main_sha256} ({combo.key})",
        )
        raise ReleaseError("models.main.sha256")
    log.ok("models.main.sha256", sha)
    log.ok(
        "models.apply",
        f"{len(writes)} model(s) applied for combination {combo.key}",
    )
    return result


def _selection_from_combination_key(key: str) -> dict[str, str]:
    """将形如 '700:opt|740:opt|...' 的组合键解析为 selection 字典。"""
    selection: dict[str, str] = {}
    for part in key.split("|"):
        cat, variant = part.split(":", 1)
        selection[cat] = variant
    return selection


def run_build(
    *,
    stock: Path,
    patch: Path,
    output_dir: Path,
    manifest: Path,
    force: bool = False,
    on_step: Callable[[int, int, str], None] | None = None,
    model_selection: dict[str, str] | None = None,
    models_dir: Path | None = None,
    combinations_path: Path | None = None,
) -> int:
    """build 子命令主体：验原厂包 → 提取 stock MAIN → 基础补丁 → 叠加模型 → 重封 → 报告。"""
    from .models import combination_key, normalize_selection

    output_dir = Path(output_dir)
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"ERROR: cannot create output directory {output_dir}: {exc}", file=sys.stderr)
        return 2
    log = CheckLog()
    try:
        m = load_manifest(Path(manifest))
    except ManifestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    def _emit_step(index: int, key: str) -> None:
        if on_step is not None:
            on_step(index, 7, key)

    print(f"z8aio-release {TOOL_VERSION} — firmware {m.version} (0x{m.build_id:08X})")
    print(f"[1/7] load manifest: {m.path}", flush=True)
    _emit_step(1, "manifest")
    stock_path = Path(stock)
    patch_path = Path(patch)
    resolved_models_dir = Path(models_dir) if models_dir is not None else None
    resolved_comb_path = (
        Path(combinations_path)
        if combinations_path is not None
        else m.path.parent / m.combinations.filename
    )
    out_path = output_dir / m.output.filename
    inputs: dict[str, object] = {
        "manifest": str(m.path),
        "stock_package": None,
        "patch": None,
    }
    selection: dict[str, str] | None = None
    combo_key: str | None = None
    combo: CombinationExpectation | None = None
    try:
        try:
            selection = normalize_selection(model_selection)
        except ValueError as exc:
            log.fail("models.selection", str(exc))
            raise ReleaseError("models.selection") from exc
        combo_key = combination_key(selection)
        combos = load_combinations(resolved_comb_path, m.combinations, log=log)
        combo = combos.get(combo_key)
        if combo is None:
            log.fail(
                "combinations.lookup",
                f"combination {combo_key!r} not found in {resolved_comb_path}",
            )
            raise ReleaseError("combinations.lookup")
        log.ok("combinations.lookup", combo_key)

        print(f"[2/7] verify stock package: {stock_path}", flush=True)
        _emit_step(2, "stock")
        stock_raw, stock_pkg = load_stock(stock_path, m, log)
        stock_sha = _logged_pass_detail(log, "input.stock.sha256")
        if stock_sha is None:
            pkg_sha = getattr(stock_pkg, "sha256", None)
            stock_sha = (
                pkg_sha
                if isinstance(pkg_sha, str)
                else hashlib.sha256(stock_raw).hexdigest()
            )
        inputs["stock_package"] = {
            "path": str(stock_path),
            "size": len(stock_raw),
            "sha256": stock_sha,
        }
        del stock_raw

        print("[3/7] extract stock main from stock package", flush=True)
        _emit_step(3, "extract")
        stock_main = extract_stock_main(stock_pkg, m, log)

        print(f"[4/7] apply precompiled patch: {patch_path}", flush=True)
        _emit_step(4, "patch")
        patch_stream = load_patch_stream(patch_path, m, log)
        patch_sha = _logged_pass_detail(log, "input.patch.sha256")
        patch_size = _logged_pass_detail(log, "input.patch.size")
        if patch_sha is not None and patch_size is not None and patch_size.isdigit():
            inputs["patch"] = {
                "path": str(patch_path),
                "size": int(patch_size),
                "sha256": patch_sha,
            }
        else:
            inputs["patch"] = _observed(patch_path)
        base_main = apply_patch_stream(patch_stream, stock_main, m, log)
        del patch_stream

        print(f"[5/7] apply subject-detection models: {combo_key}", flush=True)
        _emit_step(5, "models")
        main_bytes = _apply_models(
            stock_main, base_main, selection, combo, resolved_models_dir, log
        )
        del base_main, stock_main
        verify_main_identity(main_bytes, m, log, expected_build_id=combo.build_id)

        try:
            resolved_out = out_path.resolve()
            protected = (
                ("stock", stock_path.resolve()),
                ("patch", patch_path.resolve()),
                ("manifest", m.path.resolve()),
            )
        except OSError as exc:
            log.fail("output.collision", f"cannot resolve output path: {exc}")
            raise ReleaseError("output.collision") from exc
        for label, protected_path in protected:
            if resolved_out == protected_path:
                log.fail(
                    "output.collision",
                    f"output path {out_path} collides with {label} input {protected_path}",
                )
                raise ReleaseError("output.collision")

        try:
            out_exists = out_path.exists()
            out_is_file = out_path.is_file()
        except OSError as exc:
            log.fail("output.exists", f"cannot inspect {out_path}: {exc}")
            raise ReleaseError("output.exists") from exc
        if out_exists and not out_is_file:
            log.fail("output.exists", f"{out_path} exists and is not a regular file")
            raise ReleaseError("output.exists")
        reused = False
        if out_is_file and not force:
            try:
                existing_sha = sha256_file(out_path)
            except OSError as exc:
                log.fail("output.exists", f"cannot read existing {out_path}: {exc}")
                raise ReleaseError("output.exists") from exc
            if existing_sha == combo.output_sha256:
                reused = True
                log.ok(
                    "output.reused",
                    f"existing {out_path} matches combination {combo_key}; not rebuilt",
                )
            else:
                log.fail(
                    "output.exists",
                    f"{out_path} exists with sha256 {existing_sha},"
                    f" expected {combo.output_sha256}; remove it or pass --force",
                )
                raise ReleaseError("output.exists")
        if reused:
            print(f"[6/7] existing output matches combination, reuse: {out_path}")
            _emit_step(6, "repack")
            # 复用同样执行完整读回校验，报告的检查集与新生成一致
            try:
                existing_pkg = out_path.read_bytes()
            except OSError as exc:
                log.fail("output.read", f"cannot read {out_path}: {exc}")
                raise ReleaseError("output.read") from exc
            verify_package_bytes(
                existing_pkg,
                main_bytes,
                stock_pkg,
                m,
                log,
                expected_output_size=combo.output_size,
                expected_output_sha256=combo.output_sha256,
            )
            del existing_pkg, main_bytes, stock_pkg
            print(f"[7/7] readback verification: {'PASS' if log.passed else 'FAIL'}")
            _emit_step(7, "verify")
        else:
            print("[6/7] repack upgrade package from patched main", flush=True)
            _emit_step(6, "repack")
            try:
                pkg = build_package(
                    main_bytes,
                    b"",
                    m,
                    log,
                    stock_pkg=stock_pkg,
                    expected_output_size=combo.output_size,
                    expected_output_sha256=combo.output_sha256,
                )
            except ReleaseError:
                raise
            except (ValueError, RuntimeError) as exc:
                log.fail("build.package", f"{type(exc).__name__}: {exc}")
                raise ReleaseError("build.package") from exc
            del main_bytes, stock_pkg
            try:
                _atomic_write_bytes(
                    out_path, pkg, expected_sha256=combo.output_sha256
                )
            except ReleaseError as exc:
                log.fail("output.write", f"atomic write of {out_path} failed: {exc}")
                raise
            del pkg
            print(f"[7/7] readback verification: {'PASS' if log.passed else 'FAIL'}")
            _emit_step(7, "verify")
        observed = _observed(out_path)
        if observed["sha256"] != combo.output_sha256:
            log.fail(
                "output.ondisk",
                f"{out_path} on-disk sha256 {observed['sha256']}"
                f" != expected {combo.output_sha256}",
            )
            try:
                out_path.unlink(missing_ok=True)  # 不留下看似有效实则错误的产物
            except OSError:
                pass
    except ReleaseError as exc:
        print(f"ERROR: release check failed: {exc}", file=sys.stderr)
        if inputs["stock_package"] is None:
            inputs["stock_package"] = _observed(stock_path)
        if inputs["patch"] is None:
            inputs["patch"] = _observed(patch_path)
        try:
            write_report(
                _report_path(output_dir),
                mode="build",
                manifest=m,
                inputs=inputs,
                checks=log.checks,
                output=None,
                result="FAIL",
                build_id=combo.build_id if combo is not None else m.build_id,
                model_selection=selection,
                combination_key=combo_key,
            )
        except (OSError, ReleaseError) as report_exc:
            print(f"ERROR: cannot write verification report: {report_exc}", file=sys.stderr)
            return 2
        return 1

    result = "PASS" if log.passed else "FAIL"
    try:
        write_report(
            _report_path(output_dir),
            mode="build",
            manifest=m,
            inputs=inputs,
            checks=log.checks,
            output=observed,
            result=result,
            build_id=combo.build_id,
            model_selection=selection,
            combination_key=combo_key,
        )
    except (OSError, ReleaseError) as report_exc:
        print(f"ERROR: cannot write verification report: {report_exc}", file=sys.stderr)
        return 2
    if result == "PASS" and observed["sha256"] == combo.output_sha256:
        print(f"wrote {out_path}")
    else:
        print(f"output NOT written or removed: {out_path} (see verification.json)")
    print(f"wrote {_report_path(output_dir)} — result: {result}", flush=True)
    if result != "PASS":
        print("ERROR: verification failed, see verification.json", file=sys.stderr)
        return 1
    return 0


def run_verify(
    *,
    package: Path,
    stock: Path,
    patch: Path,
    manifest: Path,
    output_dir: Path | None = None,
    combinations_path: Path | None = None,
    models_dir: Path | None = None,
) -> int:
    """verify 子命令主体：按 output_sha256 自动反查全部模型组合映射表并全量读回校验。

    报告默认写在被验证包所在目录（可用 output_dir 覆盖）。
    """
    log = CheckLog()
    try:
        m = load_manifest(Path(manifest))
    except ManifestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    package = Path(package)
    report_dir = Path(output_dir) if output_dir is not None else package.parent
    try:
        report_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"ERROR: cannot create report directory {report_dir}: {exc}", file=sys.stderr)
        return 2
    print(f"z8aio-release {TOOL_VERSION} — firmware {m.version} (0x{m.build_id:08X})")
    print(f"[1/5] load manifest: {m.path}", flush=True)
    stock_path = Path(stock)
    patch_path = Path(patch)
    resolved_models_dir = Path(models_dir) if models_dir is not None else None
    resolved_comb_path = (
        Path(combinations_path)
        if combinations_path is not None
        else m.path.parent / m.combinations.filename
    )
    inputs: dict[str, object] = {
        "manifest": str(m.path),
        "stock_package": None,
        "patch": None,
    }
    combo: CombinationExpectation | None = None
    selection: dict[str, str] | None = None
    try:
        combos = load_combinations(resolved_comb_path, m.combinations, log=log)
        by_output_sha = {c.output_sha256: c for c in combos.values()}

        print(f"[2/5] verify stock package: {stock_path}", flush=True)
        stock_raw, stock_pkg = load_stock(stock_path, m, log)
        stock_sha = _logged_pass_detail(log, "input.stock.sha256")
        if stock_sha is None:
            pkg_sha = getattr(stock_pkg, "sha256", None)
            stock_sha = (
                pkg_sha
                if isinstance(pkg_sha, str)
                else hashlib.sha256(stock_raw).hexdigest()
            )
        inputs["stock_package"] = {
            "path": str(stock_path),
            "size": len(stock_raw),
            "sha256": stock_sha,
        }
        del stock_raw

        print(f"[3/5] extract stock main and apply patch: {patch_path}", flush=True)
        stock_main = extract_stock_main(stock_pkg, m, log)
        patch_stream = load_patch_stream(patch_path, m, log)
        patch_sha = _logged_pass_detail(log, "input.patch.sha256")
        patch_size = _logged_pass_detail(log, "input.patch.size")
        if patch_sha is not None and patch_size is not None and patch_size.isdigit():
            inputs["patch"] = {
                "path": str(patch_path),
                "size": int(patch_size),
                "sha256": patch_sha,
            }
        else:
            inputs["patch"] = _observed(patch_path)
        base_main = apply_patch_stream(patch_stream, stock_main, m, log)
        del patch_stream

        print(f"[4/5] verify package: {package}", flush=True)
        try:
            pkg_is_file = package.is_file()
        except OSError as exc:
            log.fail("output.read", f"cannot access {package}: {exc}")
            raise ReleaseError("output.read") from exc
        if not pkg_is_file:
            log.fail("output.exists", f"package not found: {package}")
            raise ReleaseError("output.exists")
        log.ok("output.exists", str(package))
        try:
            pkg = package.read_bytes()
        except OSError as exc:
            log.fail("output.read", f"cannot read {package}: {exc}")
            raise ReleaseError("output.read") from exc

        pkg_sha = hashlib.sha256(pkg).hexdigest()
        combo = by_output_sha.get(pkg_sha)
        if combo is None:
            log.fail(
                "output.sha256",
                f"{pkg_sha} does not match any of the {len(combos)} expected combinations",
            )
            raise ReleaseError("output.sha256")
        log.ok("combinations.match", combo.key)
        selection = _selection_from_combination_key(combo.key)
        main_bytes = _apply_models(
            stock_main, base_main, selection, combo, resolved_models_dir, log
        )
        del base_main, stock_main
        verify_main_identity(main_bytes, m, log, expected_build_id=combo.build_id)

        print("[5/5] readback verification", flush=True)
        verify_package_bytes(
            pkg,
            main_bytes,
            stock_pkg,
            m,
            log,
            expected_output_size=combo.output_size,
            expected_output_sha256=combo.output_sha256,
        )
        observed = {
            "path": str(package),
            "size": len(pkg),
            "sha256": pkg_sha,
        }
        del pkg, main_bytes, stock_pkg
    except ReleaseError as exc:
        print(f"ERROR: release check failed: {exc}", file=sys.stderr)
        if inputs["stock_package"] is None:
            inputs["stock_package"] = _observed(stock_path)
        if inputs["patch"] is None:
            inputs["patch"] = _observed(patch_path)
        obs_pkg = _observed(package)
        fail_output = (
            obs_pkg if (obs_pkg["size"] is not None or "error" in obs_pkg) else None
        )
        try:
            write_report(
                _report_path(report_dir),
                mode="verify",
                manifest=m,
                inputs=inputs,
                checks=log.checks,
                output=fail_output,
                result="FAIL",
                build_id=combo.build_id if combo is not None else m.build_id,
                model_selection=selection,
                combination_key=combo.key if combo is not None else None,
            )
        except (OSError, ReleaseError) as report_exc:
            print(f"ERROR: cannot write verification report: {report_exc}", file=sys.stderr)
            return 2
        return 1

    result = "PASS" if log.passed else "FAIL"
    try:
        write_report(
            _report_path(report_dir),
            mode="verify",
            manifest=m,
            inputs=inputs,
            checks=log.checks,
            output=observed,
            result=result,
            build_id=combo.build_id,
            model_selection=selection,
            combination_key=combo.key,
        )
    except (OSError, ReleaseError) as report_exc:
        print(f"ERROR: cannot write verification report: {report_exc}", file=sys.stderr)
        return 2
    print(f"wrote {_report_path(report_dir)} — result: {result}")
    if result != "PASS":
        print("ERROR: verification failed, see verification.json", file=sys.stderr)
        return 1
    return 0
PATCH_SCHEMA = "z8-modfusion-patch/v1"
MIN_STOCK_MATCH = 16
_MAX_PATCH_STREAM = 256 * 1024 * 1024  # 解压上限：真实记录流约 12MB，超限即异常


class PatchError(ValueError):
    """补丁文件损坏、与 manifest 不符或记录非法。"""


def _changed_regions(stock: bytes, target: bytes) -> list:
    """[0, len(stock)) 内 target 与 stock 不同的字节游程（块扫描加速）。"""
    regions: list = []
    n = len(stock)
    chunk = 4096
    base = 0
    while base < n:
        step = min(chunk, n - base)
        if stock[base : base + step] == target[base : base + step]:
            base += step
            continue
        j = base
        end = base + step
        while j < end:
            if stock[j] != target[j]:
                k = j + 1
                while k < end and stock[k] != target[k]:
                    k += 1
                if regions and regions[-1][1] == j:
                    regions[-1] = (regions[-1][0], k)
                else:
                    regions.append((j, k))
                j = k
            else:
                j += 1
        base = end
    return regions


def _gram_index(stock: bytes) -> tuple:
    """stock 的 16 字节 gram 精确索引（numpy；开发侧专用，用户侧不导入）。

    16 字节 gram 在位置 i 表示为 8 字节 gram 对 (g[i], g[i+8])。返回
    (sorted_pairs, order)：order[k] 是 sorted_pairs[k] 的 stock 偏移。
    结构化字段序 (a, b) 与 lexsort 主次键一致，searchsorted 可用。
    stock 短于 MIN_STOCK_MATCH 时无法建索引，抛 PatchError。
    """
    if len(stock) < MIN_STOCK_MATCH:
        raise PatchError(
            f"stock too short for gram index: {len(stock)} < {MIN_STOCK_MATCH}"
        )
    import numpy as np

    b = np.frombuffer(stock, dtype=np.uint8)
    n = len(b)
    g8 = np.empty(n - 7, dtype="<u8")
    for off in range(8):
        cnt = (n - 8 - off) // 8 + 1
        if cnt <= 0:
            continue
        slot = g8[off : n - 7 : 8]
        assert len(slot) == cnt, f"gram slot mismatch at offset {off}"
        slot[:] = b[off : off + cnt * 8].view("<u8")
    pair_count = n - 15  # 位置 0..n-16
    pairs = np.empty(pair_count, dtype=[("a", "<u8"), ("b", "<u8")])
    pairs["a"] = g8[:pair_count]
    pairs["b"] = g8[8 : 8 + pair_count]
    order = np.lexsort((pairs["b"], pairs["a"]))
    return pairs[order], order




def stock_leak_stats(stock: bytes, records: list, index: tuple | None = None) -> dict:
    """独立测量 data 记录中与 stock 存在 ≥16 字节连续重合的段。

    与生成路径相互独立的结果侧检查：对每条 data 记录的每个 16 字节窗口
    做 stock 精确成员查询，命中位置合并为连续段。返回
    {"leak_segments", "leak_bytes", "data_bytes"}；leak_bytes 为 0 即
    「data 记录不含 ≥16 字节的原厂子串」。
    """
    import numpy as np

    spans = [
        (rec["dst"], bytes.fromhex(rec["hex"]))
        for rec in records
        if rec["op"] == "data"
    ]
    data_bytes = sum(len(data) for _dst, data in spans)
    if not spans or len(stock) < 16:
        return {"leak_segments": 0, "leak_bytes": 0, "data_bytes": data_bytes}
    if index is None:
        index = _gram_index(stock)
    sorted_pairs, _order = index

    blob = np.frombuffer(b"".join(data for _dst, data in spans), dtype=np.uint8)
    lengths = np.array([len(data) for _dst, data in spans], dtype=np.int64)
    starts = np.concatenate([[0], np.cumsum(lengths)[:-1]])
    seg_id = np.repeat(np.arange(len(spans)), lengths)
    blob_pos = np.arange(len(blob), dtype=np.int64)
    seg_start = starts[seg_id]
    seg_len = lengths[seg_id]
    valid = (blob_pos >= seg_start) & (blob_pos + MIN_STOCK_MATCH <= seg_start + seg_len)
    valid_pos = blob_pos[valid]
    if len(valid_pos) == 0:
        return {"leak_segments": 0, "leak_bytes": 0, "data_bytes": data_bytes}
    windows = np.lib.stride_tricks.sliding_window_view(blob, 8)
    qpairs = np.empty(len(valid_pos), dtype=sorted_pairs.dtype)
    qpairs["a"] = windows[valid_pos].view("<u8").reshape(-1)
    qpairs["b"] = windows[valid_pos + 8].view("<u8").reshape(-1)
    idx = np.searchsorted(sorted_pairs, qpairs)
    inside = idx < len(sorted_pairs)
    idx_safe = np.where(inside, idx, 0)
    member = inside & (sorted_pairs[idx_safe] == qpairs)
    leak_pos = valid_pos[member]
    if len(leak_pos) == 0:
        return {"leak_segments": 0, "leak_bytes": 0, "data_bytes": data_bytes}
    # 连续段：相邻泄漏位置差 1 且同属一条记录
    same_seg = seg_id[leak_pos][1:] == seg_id[leak_pos][:-1]
    contiguous = same_seg & (np.diff(leak_pos) == 1)
    breaks = np.concatenate([[True], ~contiguous])
    run_ids = np.cumsum(breaks) - 1
    run_lengths = np.bincount(run_ids)
    seg_lengths = run_lengths + (MIN_STOCK_MATCH - 1)
    return {
        "leak_segments": len(run_lengths),
        "leak_bytes": int(seg_lengths.sum()),
        "data_bytes": data_bytes,
    }


def diff_records(stock: bytes, target: bytes, index: tuple | None = None) -> list:
    """生成补丁记录：变更区 + 追加区拆成 data/copy 段。

    data 段携带新字节；copy 段表示「从原厂 MAIN 的 src 偏移复制 len 字节到
    dst」，使补丁不携带原厂固件内容。未覆盖区域隐式等于原厂字节。
    匹配策略：16 字节 gram 对的精确成员索引（步长 1）——某位置的 16 字节
    在 stock 中存在即必然成为 copy 种子（候选位置按构造满足 16 字节相等），
    随后向右扩展到区域边界。这构成「≥MIN_STOCK_MATCH 的原厂子串全部
    转为复制指令」的构造保证；不足 16 字节的短片段留在 data（残留）。
    """
    import numpy as np

    if len(target) < len(stock):
        raise PatchError(f"target shorter than stock: {len(target)} < {len(stock)}")
    if index is None:
        index = _gram_index(stock)
    regions = _changed_regions(stock, target)
    regions.append((len(stock), len(target)))  # 追加区
    regions = [(s, e) for s, e in regions if e > s]
    if not regions:
        return []

    positions = np.concatenate([np.arange(s, e) for s, e in regions])
    positions = positions[positions <= len(target) - 16]  # 尾部不足 16 字节处无法成种子，留给 data
    sorted_pairs, order = index
    t = np.frombuffer(target, dtype=np.uint8)
    windows = np.lib.stride_tricks.sliding_window_view(t, 8)
    qpairs = np.empty(len(positions), dtype=sorted_pairs.dtype)
    qpairs["a"] = windows[positions].view("<u8").reshape(-1)
    qpairs["b"] = windows[positions + 8].view("<u8").reshape(-1)
    idx = np.searchsorted(sorted_pairs, qpairs)
    inside = idx < len(sorted_pairs)
    idx_safe = np.where(inside, idx, 0)
    member = inside & (sorted_pairs[idx_safe] == qpairs)
    members = positions[member]
    candidates = order[idx_safe][member]
    stock_len = len(stock)

    records: list = []
    mi = 0
    member_count = len(members)
    for start, end in regions:
        pos = start
        while pos < end:
            while mi < member_count and members[mi] < pos:
                mi += 1
            if mi >= member_count or members[mi] >= end:
                if pos < end:
                    records.append(
                        {"op": "data", "dst": pos, "hex": target[pos:end].hex()}
                    )
                break
            p = int(members[mi])
            c = int(candidates[mi])
            if (
                p + MIN_STOCK_MATCH <= end
                and c + MIN_STOCK_MATCH <= stock_len
                and target[p : p + MIN_STOCK_MATCH] == stock[c : c + MIN_STOCK_MATCH]
            ):
                length = MIN_STOCK_MATCH
                while (
                    p + length < end
                    and c + length < stock_len
                    and target[p + length] == stock[c + length]
                ):
                    length += 1
                if pos < p:
                    records.append(
                        {"op": "data", "dst": pos, "hex": target[pos:p].hex()}
                    )
                records.append({"op": "copy", "src": c, "dst": p, "len": length})
                pos = p + length
                while mi < member_count and members[mi] < pos:
                    mi += 1
            else:
                mi += 1
    return records


def _apply_records(stock: bytes, records: list, target_len: int) -> bytes:
    """按记录语义应用（无校验版本，仅供 render_patch 生成侧自检使用）。"""
    out = bytearray(stock) + bytearray(target_len - len(stock))
    for rec in records:
        if rec["op"] == "copy":
            out[rec["dst"] : rec["dst"] + rec["len"]] = stock[
                rec["src"] : rec["src"] + rec["len"]
            ]
        else:
            data = bytes.fromhex(rec["hex"])
            out[rec["dst"] : rec["dst"] + len(data)] = data
    return bytes(out)


def render_patch(
    stock: bytes,
    target: bytes,
    *,
    version: str,
    build_id: int,
    stock_sha: str,
    target_sha: str,
) -> dict:
    """生成补丁 dict 并自检（记录应用 == target）。"""
    if hashlib.sha256(stock).hexdigest() != stock_sha:
        raise PatchError("stock sha256 does not match declared value")
    if hashlib.sha256(target).hexdigest() != target_sha:
        raise PatchError("target sha256 does not match declared value")
    index = _gram_index(stock)
    records = diff_records(stock, target, index=index)
    leak = stock_leak_stats(stock, records, index=index)
    if leak["leak_bytes"] > 0:
        raise PatchError(
            f"stock leak in data records: {leak['leak_bytes']} bytes in"
            f" {leak['leak_segments']} segments (>= {MIN_STOCK_MATCH}B matches)"
        )
    patch = {
        "schema": PATCH_SCHEMA,
        "firmware_version": version,
        "build_id": f"0x{build_id:08X}",
        "stock_main": {"size": len(stock), "sha256": stock_sha},
        "target_main": {"size": len(target), "sha256": target_sha},
        "stock_leak_check": {
            "min_match": MIN_STOCK_MATCH,
            "leak_segments": leak["leak_segments"],
            "leak_bytes": leak["leak_bytes"],
            "data_bytes": leak["data_bytes"],
        },
        "records": records,
    }
    if _apply_records(stock, records, len(target)) != target:
        raise PatchError("self-check failed: records do not reproduce target")
    return patch


def serialize_patch(patch: dict) -> bytes:
    """确定性序列化：二进制记录流（varint + zlib），头段为定序 JSON。

    文件布局：8 字节魔数 Z8MODPT1 + 4 字节大端头长 + 头 JSON（不含
    records，含 record_count）+ zlib 压缩的记录流。记录流按 dst 升序：
    tag 1=copy（varuint len、dst 增量、绝对 src）；tag 0=data
    （varuint len、dst 增量、原始字节）。
    """
    header = {key: patch[key] for key in patch if key != "records"}
    header["record_count"] = len(patch["records"])
    header_bytes = json.dumps(
        header, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    stream = _encode_records(patch["records"])
    return (
        b"Z8MODPT1"
        + len(header_bytes).to_bytes(4, "big")
        + header_bytes
        + zlib.compress(stream, 9)
    )


@dataclass(frozen=True)
class PatchStream:
    """已安全解析但未展开的补丁：头段 + 解压后的记录流 + 记录数。

    apply_patch_stream 直接在该二进制记录流上单遍校验与应用，避免把
    数百万条记录展开为字典列表（问题 7 的内存峰值来源）。
    """

    header: dict
    stream: bytes
    record_count: int


def _parse_patch_raw(blob: bytes) -> tuple[dict, bytes, int]:
    """解析补丁文件骨架，返回 (头段 dict, 解压记录流, record_count)。

    头段强制含 record_count（非负 int，排除 bool，缺失即拒绝）；zlib
    解压受 _MAX_PATCH_STREAM 硬性约束：decompress 以上限 + 1 请求，超
    限或尚有未消费输入时立即拒绝，绝不先调 flush()——无限制的 flush()
    会把 unconsumed_tail 的全部剩余输入解入内存，绕过大小上限。
    """
    if not blob.startswith(b"Z8MODPT1"):
        raise PatchError("bad patch file magic")
    if len(blob) < 12:
        raise PatchError("patch file too short")
    header_len = int.from_bytes(blob[8:12], "big")
    if header_len <= 0 or 12 + header_len > len(blob):
        raise PatchError("patch header length out of range")
    try:
        header = json.loads(blob[12 : 12 + header_len].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PatchError(f"patch header parse error: {exc}") from exc
    if not isinstance(header, dict):
        raise PatchError("patch header must be a JSON object")
    record_count = header.pop("record_count", None)
    if (
        not isinstance(record_count, int)
        or isinstance(record_count, bool)
        or record_count < 0
    ):
        raise PatchError("patch record_count must be a non-negative integer")
    try:
        decompressor = zlib.decompressobj()
        stream = decompressor.decompress(blob[12 + header_len :], _MAX_PATCH_STREAM + 1)
    except zlib.error as exc:
        raise PatchError(f"patch payload decompress error: {exc}") from exc
    if len(stream) > _MAX_PATCH_STREAM or decompressor.unconsumed_tail:
        raise PatchError("patch payload exceeds size limit")
    try:
        stream += decompressor.flush()
    except zlib.error as exc:
        raise PatchError(f"patch payload decompress error: {exc}") from exc
    if len(stream) > _MAX_PATCH_STREAM:
        raise PatchError("patch payload exceeds size limit")
    if not decompressor.eof:
        raise PatchError("patch payload truncated (zlib stream incomplete)")
    if decompressor.unused_data:
        raise PatchError("patch payload has trailing bytes after zlib stream")
    return header, stream, record_count


def _iter_record_stream(stream: bytes):
    """按序解码二进制记录流，逐条产出 (op, dst, src, length, data)。

    基于 memoryview 零拷贝切片：data 记录的字节段是流的只读视图，不
    做 hex 编解码、不分配字典；copy 记录的 data 为 None。流结构损坏
    （截断 varuint、截断数据、未知 tag、超长 varuint）抛 PatchError。
    """
    view = memoryview(stream)
    total = len(view)
    pos = 0
    prev_end = 0
    while pos < total:
        tag = view[pos]
        pos += 1
        if tag == 1:
            length, pos = _decode_varuint(view, pos)
            delta, pos = _decode_varuint(view, pos)
            src, pos = _decode_varuint(view, pos)
            dst = prev_end + delta
            prev_end = dst + length
            yield "copy", dst, src, length, None
        elif tag == 0:
            length, pos = _decode_varuint(view, pos)
            delta, pos = _decode_varuint(view, pos)
            dst = prev_end + delta
            if pos + length > total:
                raise PatchError("truncated data record")
            data = view[pos : pos + length]
            pos += length
            prev_end = dst + length
            yield "data", dst, None, length, data
        else:
            raise PatchError(f"unknown record tag {tag}")


def parse_patch(blob: bytes) -> dict:
    """解析 serialize_patch 的产物，还原为 render_patch 同构的 dict。

    头段类型、必填 record_count、zlib 流的完整性（拒绝尾随字节）与
    解压大小上限都做校验；补丁文件本体先经 SHA-256 钉死（load_patch /
    load_patch_stream），此处的健壮性针对 manifest 与补丁同时被替换
    的情形。
    """
    header, stream, record_count = _parse_patch_raw(blob)
    records = []
    for op, dst, src, length, data in _iter_record_stream(stream):
        if op == "copy":
            records.append({"op": "copy", "src": src, "dst": dst, "len": length})
        else:
            records.append({"op": "data", "dst": dst, "hex": bytes(data).hex()})
    if len(records) != record_count:
        raise PatchError(
            f"record count mismatch: header {record_count} != {len(records)}"
        )
    patch = dict(header)
    patch["records"] = records
    return patch


def _encode_varuint(value: int) -> bytes:
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _decode_varuint(data: bytes | memoryview, pos: int) -> tuple:
    result = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise PatchError("truncated varuint in record stream")
        byte = data[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if byte < 0x80:
            return result, pos
        shift += 7
        if shift > 63:
            raise PatchError("varuint overflow in record stream")


def _encode_records(records: list) -> bytes:
    out = bytearray()
    prev_end = 0
    for rec in records:
        if rec["op"] == "copy":
            out.append(1)
            out += _encode_varuint(rec["len"])
            out += _encode_varuint(rec["dst"] - prev_end)
            out += _encode_varuint(rec["src"])
            prev_end = rec["dst"] + rec["len"]
        else:
            data = bytes.fromhex(rec["hex"])
            out.append(0)
            out += _encode_varuint(len(data))
            out += _encode_varuint(rec["dst"] - prev_end)
            out += data
            prev_end = rec["dst"] + len(data)
    return bytes(out)


def resolve_input(explicit: str | Path | None, candidates: list) -> Path:
    """解析输入路径：显式参数优先，其次按候选顺序取第一个存在的文件。

    全部缺失时返回首个候选（作为错误信息中的规范路径）。
    """
    if explicit is not None:
        return Path(explicit)
    for candidate in candidates:
        if Path(candidate).is_file():
            return Path(candidate)
    return Path(candidates[0])


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Z8 ModFusion 发布工具：用预编译补丁与自备原厂 Z_8_0311.bin 生成并"
            "校验 Nikon Z8 升级包（详见 docs/release-user-guide.md）"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="生成升级包并校验")
    build_p.add_argument("--input-dir", type=Path, default=None, help="输入目录（默认 <根>/inputs）")
    build_p.add_argument("--patch", type=Path, default=None, help="预编译补丁路径（默认在 input-dir 与根目录搜索）")
    build_p.add_argument("--stock", type=Path, default=None, help="原厂 Z_8_0311.bin 路径（默认在 input-dir 与根目录搜索）")
    build_p.add_argument("--output-dir", type=Path, default=REPO_ROOT / "out", help="输出目录（默认 <根>/out）")
    build_p.add_argument("--manifest", type=Path, default=REPO_ROOT / "release-manifest.json", help="版本 manifest 路径")
    build_p.add_argument("--force", action="store_true", help="输出目录已有不匹配文件时强制重建")

    verify_p = sub.add_parser("verify", help="校验既有升级包")
    verify_p.add_argument("--input-dir", type=Path, default=None, help="输入目录（默认 <根>/inputs）")
    verify_p.add_argument("--patch", type=Path, default=None, help="预编译补丁路径")
    verify_p.add_argument("--stock", type=Path, default=None, help="原厂 Z_8_0311.bin 路径")
    verify_p.add_argument("--package", type=Path, default=None, help="待验证升级包路径（默认 <output-dir>/<输出文件名>）")
    verify_p.add_argument("--output-dir", type=Path, default=None, help="报告输出目录（默认与被验证包同目录）")
    verify_p.add_argument("--manifest", type=Path, default=REPO_ROOT / "release-manifest.json", help="版本 manifest 路径")
    return parser


def cli(argv: list | None = None) -> int:
    """命令行入口（scripts/release_firmware.py 与 z8aio 命令共用）。"""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        m = load_manifest(args.manifest)
    except ManifestError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    input_dir = Path(args.input_dir) if args.input_dir else REPO_ROOT / "inputs"
    patch_path = resolve_input(
        args.patch, [input_dir / m.patch.filename, REPO_ROOT / m.patch.filename]
    )
    stock_path = resolve_input(
        args.stock, [input_dir / m.stock.filename, REPO_ROOT / m.stock.filename]
    )
    for flag, path in (("--patch", patch_path), ("--stock", stock_path)):
        if not path.is_file():
            print(
                f"note: input not found at {path}; put it there or pass {flag}",
                file=sys.stderr,
            )

    if args.command == "build":
        return run_build(
            patch=patch_path,
            stock=stock_path,
            output_dir=args.output_dir,
            manifest=args.manifest,
            force=args.force,
        )
    if args.package is not None:
        package = Path(args.package)
    else:
        output_dir = Path(args.output_dir) if args.output_dir else REPO_ROOT / "out"
        package = output_dir / m.output.filename
    return run_verify(
        package=package,
        patch=patch_path,
        stock=stock_path,
        manifest=args.manifest,
        output_dir=args.output_dir,
    )


KIT_SRC_MODULES = (
    "__init__.py",
    "identity.py",
    "envelope.py",
    "writeset.py",
    "pcnnp.py",
    "qdata.py",
    "models.py",
    "release.py",
)
KIT_CARDWAV_FILES = (
    "LICENSE",
    "NOTICE.md",
    "resources/input.json",
    "source-manifest.json",
    "z8cardwav/__init__.py",
    "z8cardwav/builder.py",
    "z8cardwav/envelope.py",
    "z8cardwav/stack.py",
    "z8cardwav/LICENSE",
    "z8cardwav/NOTICE",
    "z8cardwav/source-provenance.json",
)


def _kit_readme(m: Manifest) -> str:
    # 真机验证表述只由清单的 device_verified 决定，这里不写任何固定结论。
    if m.device_verified:
        verification = (
            f"本版本 {m.version} 已通过真机验证，五类主体识别模型与两类自动模式\n"
            "对象分类模型的检测效果也完成了真机验证。\n"
        )
    else:
        verification = (
            f"基于 fenestra-z8 V71.7-r32 的本整合产物 {m.version} 尚未完成真机验证，\n"
            "五类主体识别模型与两类自动模式对象分类模型在本版本上的检测效果\n"
            "也没有真机验证结论。\n"
        )
    return (
        "Z8 ModFusion 固件生成套件\n"
        f"固件版本：{m.version}（Build ID 0x{m.build_id:08X}）\n"
        "\n"
        "用法（详见 docs/release-user-guide.md）：\n"
        "    python scripts/release_firmware.py build\n"
        "    python scripts/release_firmware.py verify\n"
        "\n"
        "需要的输入（放入 inputs 文件夹）：\n"
        f"    {m.patch.filename}    预编译补丁（本套件已附带）\n"
        f"    {m.stock.filename}    自行取得，必须恰好 C 3.11 版本（官方页面已下线，经可信渠道取得并核对哈希）\n"
        "\n"
        "工作方式：脚本从你自备的原厂包里提取原厂 MAIN，应用预编译补丁\n"
        "（补丁不携带原厂固件内容），再重封为升级包并逐项校验。\n"
        "\n"
        "对焦优化模型权重说明：本套件含 expeed7-models 的五类主体识别\n"
        "模型与两类自动模式对象分类模型权重（来源仓库\n"
        "https://github.com/YCX81/expeed7-models；CAL 校准文件由贡献者\n"
        "RdWing 提供），权重派生自厂方固件数据。"
        + verification
        + "\n"
        "存储卡上的 FENESTRA 目录：\n"
        "固件要求存储卡根目录有一个 FENESTRA 目录。没有这个目录时，\n"
        "扩展功能进入安全旁路。目录可以是空的。本套件不附带卡文件，\n"
        "也不需要下载 fenestra-card-files.zip。做法有两种：\n"
        "    1. 用电脑在存储卡根目录手动建一个空的 FENESTRA 目录；\n"
        "    2. 开机后进入「设定菜单」第 0 行 Z8 Extensions（Z8 扩展设置），\n"
        "       选择「在存储卡创建 FENESTRA 目录」。\n"
        "从 05.00.p1 升级的存储卡：保留卡上原有的 FENESTRA 目录和里面\n"
        "的配置文件，固件会继续读取。旧的 STARTUP-Z8.0 和 5 个 .wlm\n"
        "文件不再加载，留着不影响使用，也可以删除。\n"
        "安全旁路标志文件已经从 BOOT-Z8.FLAG 改为 SAFE.FLAG。在存储卡\n"
        "根目录或 FENESTRA 目录里放一个 SAFE.FLAG 文件，FENESTRA 扩展功能就\n"
        "全部关闭。删除这个文件并重启相机后恢复。\n"
        "\n"
        "输出（out 文件夹）：\n"
        f"    {m.output.filename}    Nikon Z8 升级包\n"
        "    verification.json    验证报告\n"
        "\n"
        "风险提示：这是第三方修改固件，不是 Nikon 官方产品。刷写有风险，\n"
        "详见 docs/release-user-guide.md 第六、七节。\n"
        "项目仓库与完整文档：https://github.com/GoldJohnKing/z8-modfusion\n"
        "本项目自有代码采用 AGPL-3.0 许可证（见 LICENSE）。\n"
        "封包代码来自 z8-card-wav v0.1.1（GPL-3.0-only，\n"
        "https://github.com/PIPA12344/z8-card-wav），原样复制并保留其\n"
        "LICENSE/NOTICE 与逐文件来源声明（refs/z8-card-wav/）。\n"
    )


def build_kit(out_dir: Path, *, patch_source: Path | None = None) -> Path:
    """组装用户侧固件生成套件目录（发布维护者用）。

    布局镜像仓库：scripts/ + src/z8aio 子集 + refs/z8-card-wav vendor 子集
    （GPL-3.0-only，原样复制并保留许可文件，逐文件对照上游
    source-manifest.json 核对哈希）+ release-manifest.json +
    docs/release-user-guide.md + README.txt + inputs/预编译补丁，末尾生成
    覆盖全部文件的 SHA256SUMS.txt。

    补丁默认从 build/aio 附带（patch_source 可覆盖）；缺失或哈希不符
    时报错——套件的核心交付物就是补丁。
    """
    out_dir = Path(out_dir)
    created = not out_dir.exists()
    if out_dir.exists():
        if any(out_dir.iterdir()):
            raise ReleaseError(f"kit output directory not empty: {out_dir}")
    else:
        out_dir.mkdir(parents=True)
    try:
        return _build_kit_inner(out_dir, patch_source)
    except BaseException:
        if created:
            shutil.rmtree(out_dir, ignore_errors=True)  # 失败不留半成品
        raise


def verify_cardwav_vendor(cardwav_dir: Path) -> None:
    """对照上游 source-manifest.json 逐文件核验 KIT_CARDWAV_FILES 哈希。"""
    cardwav_dir = Path(cardwav_dir)
    manifest_path = cardwav_dir / "source-manifest.json"
    try:
        upstream = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseError(
            f"cannot read upstream source-manifest.json at {manifest_path}: {exc}"
        ) from exc
    files = upstream.get("files") if isinstance(upstream, dict) else None
    if not isinstance(files, dict):
        raise ReleaseError(
            f"invalid upstream source-manifest.json at {manifest_path}: missing 'files'"
        )
    for name in KIT_CARDWAV_FILES:
        if name == "source-manifest.json":
            continue  # 清单文件自身不在清单内
        expected = files.get(name)
        if expected is None:
            raise ReleaseError(f"vendor file not listed upstream: refs/z8-card-wav/{name}")
        target = cardwav_dir / name
        if not target.is_file():
            raise ReleaseError(f"vendor file missing: {target}")
        try:
            actual = sha256_file(target)
        except OSError as exc:
            raise ReleaseError(f"cannot read vendor file {target}: {exc}") from exc
        if actual != expected:
            raise ReleaseError(
                f"vendor file diverges from upstream source-manifest.json:"
                f" refs/z8-card-wav/{name}"
            )


def _build_kit_inner(out_dir: Path, patch_source: Path | None) -> Path:
    """实际组装（由 build_kit 包裹失败清理）。"""
    m = load_manifest(REPO_ROOT / "release-manifest.json")

    from . import pcnnp, qdata
    from .envelope import CARDWAV
    from .models import CATEGORIES

    verify_cardwav_vendor(CARDWAV)
    model_copies: list[tuple[Path, Path]] = []
    for cat in CATEGORIES.values():
        if cat.key in pcnnp.CATEGORIES:
            source_dir = pcnnp.MODELS_DIR
            rel_dir = Path("refs") / "expeed7-models" / "optimized_models" / "ipu"
        else:
            source_dir = qdata.MODELS_DIR
            rel_dir = Path("refs") / "expeed7-models" / "optimized_models" / "neupro_s"
        for var in cat.variants.values():
            if var.file is not None:
                model_copies.append((source_dir / var.file, out_dir / rel_dir / var.file))

    copies: list[tuple[Path, Path]] = [
        (
            REPO_ROOT / "scripts" / "release_firmware.py",
            out_dir / "scripts" / "release_firmware.py",
        ),
        *[
            (REPO_ROOT / "src" / "z8aio" / name, out_dir / "src" / "z8aio" / name)
            for name in KIT_SRC_MODULES
        ],
        *[
            (
                REPO_ROOT / "refs" / "z8-card-wav" / name,
                out_dir / "refs" / "z8-card-wav" / name,
            )
            for name in KIT_CARDWAV_FILES
        ],
        (
            REPO_ROOT / "release-manifest.json",
            out_dir / "release-manifest.json",
        ),
        (
            REPO_ROOT / m.combinations.filename,
            out_dir / m.combinations.filename,
        ),
        (REPO_ROOT / "LICENSE", out_dir / "LICENSE"),
        (
            REPO_ROOT / "docs" / "release-user-guide.md",
            out_dir / "docs" / "release-user-guide.md",
        ),
        *model_copies,
    ]
    for src, dst in copies:
        if not src.is_file():
            raise ReleaseError(f"kit source file missing: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if sha256_file(dst) != sha256_file(src):
            raise ReleaseError(f"kit copy diverged from source: {src}")
    (out_dir / "README.txt").write_text(_kit_readme(m), encoding="utf-8")
    # inputs 目录总是存在（含放置说明），避免用户按指南放置文件时扑空
    inputs_dir = out_dir / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    (inputs_dir / "README.txt").write_text(
        "把以下文件放到本目录（文件名保持原样）：\n"
        f"- {m.patch.filename}：预编译补丁（本套件已附带）\n"
        f"- {m.stock.filename}：自行取得，必须恰好 C 3.11（官方页面已下线，经可信渠道取得并用哈希核对）\n",
        encoding="utf-8",
    )

    src_patch = (
        Path(patch_source)
        if patch_source is not None
        else REPO_ROOT / "build" / "aio" / m.patch.filename
    )
    if not src_patch.is_file():
        raise ReleaseError(
            f"patch source not found: {src_patch}; generate it with"
            " scripts/build_release_patch.py first"
        )
    if sha256_file(src_patch) != m.patch.sha256:
        raise ReleaseError(
            f"patch hash mismatch: {src_patch} != manifest {m.patch.sha256}"
        )
    dst_patch = out_dir / "inputs" / m.patch.filename
    shutil.copy2(src_patch, dst_patch)
    if sha256_file(dst_patch) != m.patch.sha256:
        raise ReleaseError(f"kit copy of patch diverged: {dst_patch}")
    print(f"kit: included precompiled patch {m.patch.filename} ({m.patch.size} bytes)")

    files = sorted(
        (p for p in out_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"),
        key=lambda p: p.relative_to(out_dir).as_posix(),
    )
    lines = [f"{sha256_file(p)}  {p.relative_to(out_dir).as_posix()}" for p in files]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"kit: wrote {out_dir} ({len(files)} files + SHA256SUMS.txt)")
    return out_dir
