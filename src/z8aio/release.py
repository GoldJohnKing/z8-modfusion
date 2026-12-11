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

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import struct
import sys
import time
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


def verify_package_bytes(
    pkg: bytes, main: bytes, stock_package: object, manifest: Manifest, log: CheckLog
) -> None:
    """对生成包做结构读回与冻结参考比对。

    读回用 z8cardwav.stack.unpack（独立解析：SHA1、包 CRC16、模块目录、
    逐模块 CRC、模块名、未选模块与原厂逐字节一致、总长），再比对读回
    EG 与「预编译 MAIN + CRC16 尾巴」逐字节一致。
    """
    import binascii

    spec = manifest.output
    if len(pkg) != spec.size:
        log.fail("output.size", f"{len(pkg)} != expected {spec.size}")
        raise ReleaseError("output.size")
    log.ok("output.size", str(len(pkg)))

    sha = hashlib.sha256(pkg).hexdigest()
    if sha != spec.sha256:
        log.fail("output.sha256", f"{sha} != expected {spec.sha256}")
        raise ReleaseError("output.sha256")
    log.ok("output.sha256", sha)

    eg_expected = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    if binascii.crc_hqx(eg_expected, 0) != 0:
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

    if bytes(eg_read) != eg_expected:
        log.fail(
            "container.eg_matches_main",
            "readback EG differs from pre-compiled main + CRC16 trailer",
        )
        raise ReleaseError("container.eg_matches_main")
    log.ok(
        "container.eg_matches_main",
        f"{len(eg_read)} bytes identical to manifest main + CRC16 trailer",
    )

    log.not_run(
        "independent.alternate_decoder",
        "开发者发布前验证项（nikon-fw-key-tool 另一套解封实现，需四机型原厂"
        "固件与 numpy）；用户侧不执行",
    )


def build_package(main: bytes, stock: bytes, manifest: Manifest, log: CheckLog) -> bytes:
    """封包：复用 z8aio.envelope.repack（与 compose() 第 7 步同一代码路径）。

    repack 内部以原厂包为骨架重封变长模块；随后立即做读回验证。
    """
    from .envelope import repack

    z8env, _, _ = _z8cardwav()
    pkg = repack(main, stock, version=manifest.version)
    stock_pkg = z8env.Package(stock)  # 读回验证的原厂参照（输入已在 load_stock 验过）
    verify_package_bytes(pkg, main, stock_pkg, manifest, log)
    return pkg




def _atomic_write_bytes(path: Path, data: bytes, *, attempts: int = 3) -> None:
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
    tmp = path.parent / f".{path.name}.tmp"
    try:
        try:
            tmp.write_bytes(data)
        except OSError as exc:
            raise ReleaseError(f"cannot write temporary file {tmp}: {exc}") from exc
        if sha256_file(tmp) != hashlib.sha256(data).hexdigest():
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
        tmp.unlink(missing_ok=True)


def write_report(
    path: Path,
    *,
    mode: str,
    manifest: Manifest,
    inputs: dict,
    checks: list,
    output: dict | None,
    result: str,
) -> None:
    """写 verification.json（同样走原子替换）。"""
    report = {
        "schema": "z8-modfusion-verification/v1",
        "tool": "z8aio-release",
        "tool_version": TOOL_VERSION,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "mode": mode,
        "firmware_version": manifest.version,
        "build_id": f"0x{manifest.build_id:08X}",
        "manifest": str(manifest.path),
        "inputs": inputs,
        "checks": [
            {"id": check.id, "status": check.status, "detail": check.detail}
            for check in checks
        ],
        "output": output,
        "result": result,
    }
    _atomic_write_bytes(
        path, json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    )


def _observed(path: Path) -> dict:
    path = Path(path)
    if path.is_file():
        return {
            "path": str(path),
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
    return {"path": str(path), "size": None, "sha256": None}


def _report_path(output_dir: Path) -> Path:
    return Path(output_dir) / "verification.json"


def run_build(
    *,
    main: Path,
    stock: Path,
    output_dir: Path,
    manifest: Path,
    force: bool = False,
) -> int:
    """build 子命令主体：校验输入 → 重封 → 读回验证 → 原子落盘 → 报告。"""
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
    print(f"z8aio-release {TOOL_VERSION} — firmware {m.version} (0x{m.build_id:08X})")
    print(f"[1/5] load manifest: {m.path}")
    out_path = output_dir / m.output.filename
    inputs = {
        "manifest": str(m.path),
        "main": _observed(main),
        "stock_package": _observed(stock),
    }
    try:
        print(f"[2/5] verify main: {Path(main)}")
        main_bytes = verify_main(Path(main), m, log)
        print(f"[3/5] verify stock package: {Path(stock)}")
        stock_raw, stock_pkg = load_stock(Path(stock), m, log)
        if out_path.exists() and not out_path.is_file():
            log.fail("output.exists", f"{out_path} exists and is not a regular file")
            raise ReleaseError("output.exists")
        reused = False
        if out_path.is_file():
            existing_sha = sha256_file(out_path)
            if existing_sha == m.output.sha256 and not force:
                reused = True
                log.ok(
                    "output.reused",
                    f"existing {out_path} matches manifest; not rebuilt",
                )
            elif existing_sha != m.output.sha256 and not force:
                log.fail(
                    "output.exists",
                    f"{out_path} exists with sha256 {existing_sha},"
                    f" expected {m.output.sha256}; remove it or pass --force",
                )
                raise ReleaseError("output.exists")
        if reused:
            print(f"[4/5] existing output matches manifest, reuse: {out_path}")
            # 复用同样执行完整读回校验，报告的检查集与新生成一致
            verify_package_bytes(out_path.read_bytes(), main_bytes, stock_pkg, m, log)
            print(f"[5/5] readback verification: {'PASS' if log.passed else 'FAIL'}")
        else:
            print("[4/5] repack upgrade package from pre-compiled main")
            try:
                pkg = build_package(main_bytes, stock_raw, m, log)
            except ReleaseError:
                raise
            except (ValueError, RuntimeError) as exc:
                log.fail("build.package", f"{type(exc).__name__}: {exc}")
                raise ReleaseError("build.package") from exc
            try:
                _atomic_write_bytes(out_path, pkg)
            except ReleaseError as exc:
                log.fail("output.write", f"atomic write of {out_path} failed: {exc}")
                raise
            print(f"[5/5] readback verification: {'PASS' if log.passed else 'FAIL'}")
        observed = _observed(out_path)
        if observed["sha256"] != m.output.sha256:
            log.fail(
                "output.ondisk",
                f"{out_path} on-disk sha256 {observed['sha256']}"
                f" != expected {m.output.sha256}",
            )
            out_path.unlink(missing_ok=True)  # 不留下看似有效实则错误的产物
        result = "PASS" if log.passed else "FAIL"
        write_report(
            _report_path(output_dir),
            mode="build",
            manifest=m,
            inputs=inputs,
            checks=log.checks,
            output=observed,
            result=result,
        )
        print(f"wrote {out_path}")
        print(f"wrote {_report_path(output_dir)} — result: {result}")
        if result != "PASS":
            print("ERROR: verification failed, see verification.json", file=sys.stderr)
            return 1
        return 0
    except ReleaseError as exc:
        print(f"ERROR: release check failed: {exc}", file=sys.stderr)
        try:
            write_report(
                _report_path(output_dir),
                mode="build",
                manifest=m,
                inputs=inputs,
                checks=log.checks,
                output=None,
                result="FAIL",
            )
        except (OSError, ReleaseError) as report_exc:
            print(f"ERROR: cannot write verification report: {report_exc}", file=sys.stderr)
            return 2
        return 1


def run_verify(
    *,
    package: Path,
    main: Path,
    stock: Path,
    manifest: Path,
    output_dir: Path | None = None,
) -> int:
    """verify 子命令主体：重验输入 + 校验既有升级包文件。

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
    print(f"[1/4] load manifest: {m.path}")
    inputs = {
        "manifest": str(m.path),
        "main": _observed(main),
        "stock_package": _observed(stock),
    }
    try:
        print(f"[2/4] verify main: {Path(main)}")
        main_bytes = verify_main(Path(main), m, log)
        print(f"[3/4] verify stock package: {Path(stock)}")
        _stock_raw, stock_pkg = load_stock(Path(stock), m, log)
        print(f"[4/4] verify package: {package}")
        if not package.is_file():
            log.fail("output.exists", f"package not found: {package}")
            raise ReleaseError("output.exists")
        log.ok("output.exists", str(package))
        pkg = package.read_bytes()
        verify_package_bytes(pkg, main_bytes, stock_pkg, m, log)
        observed = _observed(package)
        result = "PASS" if log.passed else "FAIL"
        write_report(
            _report_path(report_dir),
            mode="verify",
            manifest=m,
            inputs=inputs,
            checks=log.checks,
            output=observed,
            result=result,
        )
        print(f"wrote {_report_path(report_dir)} — result: {result}")
        if result != "PASS":
            print("ERROR: verification failed, see verification.json", file=sys.stderr)
            return 1
        return 0
    except ReleaseError as exc:
        print(f"ERROR: release check failed: {exc}", file=sys.stderr)
        try:
            write_report(
                _report_path(report_dir),
                mode="verify",
                manifest=m,
                inputs=inputs,
                checks=log.checks,
                output=_observed(package) if package.is_file() else None,
                result="FAIL",
            )
        except (OSError, ReleaseError) as report_exc:
            print(f"ERROR: cannot write verification report: {report_exc}", file=sys.stderr)
            return 2
        return 1


REPO_ROOT = Path(__file__).resolve().parents[2]



PATCH_SCHEMA = "z8-modfusion-patch/v1"
MIN_STOCK_MATCH = 16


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
    """stock 的 8 字节 gram 排序索引（numpy；开发侧专用，用户侧不导入）。

    返回 (sorted_grams, order)：order[k] 是 sorted_grams[k] 的 stock 偏移。
    """
    import numpy as np

    b = np.frombuffer(stock, dtype=np.uint8)
    n = len(b)
    grams = np.empty(n - 7, dtype="<u8")
    for off in range(8):
        cnt = (n - 8 - off) // 8 + 1
        if cnt <= 0:
            continue
        slot = grams[off : n - 7 : 8]
        assert len(slot) == cnt, f"gram slot mismatch at offset {off}"
        slot[:] = b[off : off + cnt * 8].view("<u8")
    order = np.argsort(grams, kind="stable")
    return grams[order], order


def _record_len(rec: dict) -> int:
    return rec["len"] if rec["op"] == "copy" else len(bytes.fromhex(rec["hex"]))


def diff_records(stock: bytes, target: bytes) -> list:
    """生成补丁记录：变更区 + 追加区拆成 data/copy 段。

    data 段携带新字节；copy 段表示「从原厂 MAIN 的 src 偏移复制 len 字节到
    dst」，使补丁不携带原厂固件内容。未覆盖区域隐式等于原厂字节。
    匹配策略：8 字节 gram 排序索引找种子（步长 1），验证 16 字节后向右
    扩展到区域边界。区域末端不足 16 字节或候选验证失败的部分留在 data。
    """
    import numpy as np

    if len(target) < len(stock):
        raise PatchError(f"target shorter than stock: {len(target)} < {len(stock)}")
    regions = _changed_regions(stock, target)
    regions.append((len(stock), len(target)))  # 追加区
    regions = [(s, e) for s, e in regions if e > s]
    if not regions:
        return []

    positions = np.concatenate([np.arange(s, e) for s, e in regions])
    positions = positions[positions <= len(target) - 8]  # 末尾 7 字节无 gram，留给 data
    sorted_grams, order = _gram_index(stock)
    t = np.frombuffer(target, dtype=np.uint8)
    windows = np.lib.stride_tricks.sliding_window_view(t, 8)
    qgrams = windows[positions].view("<u8").reshape(-1)
    idx = np.searchsorted(sorted_grams, qgrams)
    inside = idx < len(sorted_grams)
    idx_safe = np.where(inside, idx, 0)
    member = inside & (sorted_grams[idx_safe] == qgrams)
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
    """按记录语义应用（无校验版本，供生成侧自检与 apply_patch 复用）。"""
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
    records = diff_records(stock, target)
    patch = {
        "schema": PATCH_SCHEMA,
        "firmware_version": version,
        "build_id": f"0x{build_id:08X}",
        "stock_main": {"size": len(stock), "sha256": stock_sha},
        "target_main": {"size": len(target), "sha256": target_sha},
        "records": records,
    }
    if _apply_records(stock, records, len(target)) != target:
        raise PatchError("self-check failed: records do not reproduce target")
    return patch


def serialize_patch(patch: dict) -> bytes:
    """确定性序列化（定序紧凑 JSON + 尾换行）。"""
    return (
        json.dumps(patch, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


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
            "Z8 ModFusion 发布工具：用预编译 MAIN 与原厂 Z_8_0311.bin 生成并"
            "校验 Nikon Z8 升级包（详见 docs/release-user-guide.md）"
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build_p = sub.add_parser("build", help="生成升级包并校验")
    build_p.add_argument("--input-dir", type=Path, default=None, help="输入目录（默认 <根>/inputs）")
    build_p.add_argument("--main", type=Path, default=None, help="预编译 MAIN 路径（默认在 input-dir 与根目录搜索）")
    build_p.add_argument("--stock", type=Path, default=None, help="原厂 Z_8_0311.bin 路径（默认在 input-dir 与根目录搜索）")
    build_p.add_argument("--output-dir", type=Path, default=REPO_ROOT / "out", help="输出目录（默认 <根>/out）")
    build_p.add_argument("--manifest", type=Path, default=REPO_ROOT / "release-manifest.json", help="版本 manifest 路径")
    build_p.add_argument("--force", action="store_true", help="输出目录已有不匹配文件时强制重建")

    verify_p = sub.add_parser("verify", help="校验既有升级包")
    verify_p.add_argument("--input-dir", type=Path, default=None, help="输入目录（默认 <根>/inputs）")
    verify_p.add_argument("--main", type=Path, default=None, help="预编译 MAIN 路径")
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
    main_path = resolve_input(
        args.main, [input_dir / m.main.filename, REPO_ROOT / m.main.filename]
    )
    stock_path = resolve_input(
        args.stock, [input_dir / m.stock.filename, REPO_ROOT / m.stock.filename]
    )
    for role, path in (("main", main_path), ("stock package", stock_path)):
        if not path.is_file():
            print(
                f"note: {role} not found at {path}; put it there or pass"
                f" --{'main' if role == 'main' else 'stock'}",
                file=sys.stderr,
            )

    if args.command == "build":
        return run_build(
            main=main_path,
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
        main=main_path,
        stock=stock_path,
        manifest=args.manifest,
        output_dir=args.output_dir,
    )


KIT_SRC_MODULES = (
    "__init__.py",
    "identity.py",
    "envelope.py",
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
    return (
        "Z8 ModFusion 固件生成套件\n"
        f"固件版本：{m.version}（Build ID 0x{m.build_id:08X}）\n"
        "\n"
        "用法（详见 docs/release-user-guide.md）：\n"
        "    python scripts/release_firmware.py build\n"
        "    python scripts/release_firmware.py verify\n"
        "\n"
        "需要的输入（放入 inputs 文件夹）：\n"
        f"    {m.main.filename}    从 Release 页面下载（部分发布形态已附在套件内）\n"
        f"    {m.stock.filename}    从 Nikon 官方下载中心自行取得（必须恰好是 C 3.11 版本）\n"
        "\n"
        "输出（out 文件夹）：\n"
        f"    {m.output.filename}    Nikon Z8 升级包\n"
        "    verification.json    验证报告\n"
        "\n"
        "风险提示：这是第三方修改固件，不是 Nikon 官方产品。刷写有风险，\n"
        "详见 docs/release-user-guide.md 第五、六节。\n"
        "项目仓库与完整文档：https://github.com/GoldJohnKing/z8-modfusion\n"
        "封包代码来自 z8-card-wav v0.1.1（GPL-3.0-only，\n"
        "https://github.com/PIPA12344/z8-card-wav），原样复制并保留其\n"
        "LICENSE/NOTICE 与逐文件来源声明（refs/z8-card-wav/）。\n"
    )


def build_kit(out_dir: Path, *, main_source: Path | None = None) -> Path:
    """组装用户侧固件生成套件目录（发布维护者用）。

    布局镜像仓库：scripts/ + src/z8aio 子集 + refs/z8-card-wav vendor 子集
    （GPL-3.0-only，原样复制并保留许可文件，逐文件对照上游
    source-manifest.json 核对哈希）+ release-manifest.json +
    docs/release-user-guide.md + README.txt，末尾生成覆盖全部文件的
    SHA256SUMS.txt。

    预编译 MAIN 默认不附带（二进制分发决定未做，见
    docs/release-assets.md 人工确认 1）；确认分发后经 main_source
    显式附带并按 manifest 校验。
    """
    out_dir = Path(out_dir)
    if out_dir.exists():
        if any(out_dir.iterdir()):
            raise ReleaseError(f"kit output directory not empty: {out_dir}")
    else:
        out_dir.mkdir(parents=True)
    m = load_manifest(REPO_ROOT / "release-manifest.json")

    from .envelope import CARDWAV

    upstream = json.loads(
        (CARDWAV / "source-manifest.json").read_text(encoding="utf-8")
    )
    for name in KIT_CARDWAV_FILES:
        if name == "source-manifest.json":
            continue  # 清单文件自身不在清单内
        expected = upstream["files"].get(name)
        if expected is None:
            raise ReleaseError(f"vendor file not listed upstream: refs/z8-card-wav/{name}")
        if sha256_file(CARDWAV / name) != expected:
            raise ReleaseError(
                f"vendor file diverges from upstream source-manifest.json:"
                f" refs/z8-card-wav/{name}"
            )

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
        (REPO_ROOT / "release-manifest.json", out_dir / "release-manifest.json"),
        (
            REPO_ROOT / "docs" / "release-user-guide.md",
            out_dir / "docs" / "release-user-guide.md",
        ),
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
        "把以下两个文件放到本目录（文件名保持原样）：\n"
        f"- {m.main.filename}：从 Release 页面下载（若发布说明注明套件已附带，则跳过）\n"
        f"- {m.stock.filename}：从 Nikon 官方下载中心自行取得（必须恰好 C 3.11 版本）\n",
        encoding="utf-8",
    )

    if main_source is not None:
        src_main = Path(main_source)
        if not src_main.is_file():
            raise ReleaseError(f"main source not found: {main_source}")
        if sha256_file(src_main) != m.main.sha256:
            raise ReleaseError(
                f"frozen main hash mismatch: {src_main} != {m.main.sha256}"
            )
        dst_main = out_dir / "inputs" / m.main.filename
        dst_main.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_main, dst_main)
        if sha256_file(dst_main) != m.main.sha256:
            raise ReleaseError(f"kit copy of frozen main diverged: {dst_main}")
        print(f"kit: included frozen main {m.main.filename} ({m.main.size} bytes)")
    else:
        print(
            "note: pre-compiled main NOT bundled (distribution decision pending,"
            " see docs/release-assets.md); pass --main to bundle it"
        )

    files = sorted(
        (p for p in out_dir.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt"),
        key=lambda p: p.relative_to(out_dir).as_posix(),
    )
    lines = [f"{sha256_file(p)}  {p.relative_to(out_dir).as_posix()}" for p in files]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"kit: wrote {out_dir} ({len(files)} files + SHA256SUMS.txt)")
    return out_dir