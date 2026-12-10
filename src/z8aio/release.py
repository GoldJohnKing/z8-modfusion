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

import json
import re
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