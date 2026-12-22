"""图形界面的流程逻辑，不依赖任何界面库。"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from z8aio.catalog import combination_key, normalize_selection
from z8aio.release import (
    Manifest,
    ReleaseError,
    load_combinations,
    run_build,
    sha256_file,
)

from .resources import Resources

STEP_LABELS: dict[str, str] = {
    "manifest": "读取清单",
    "stock": "校验原厂包",
    "extract": "提取原厂 MAIN",
    "patch": "应用预编译补丁",
    "models": "写入对焦优化模型",
    "repack": "重封升级包",
    "verify": "读回校验",
    "fenestra": "创建 FENESTRA 目录",
}

_FAILURE_REASONS: dict[str, str] = {
    "input.stock.exists": "原厂固件文件不存在",
    "input.stock.read": "无法读取原厂固件文件",
    "input.stock.size": "原厂固件文件大小不匹配",
    "input.stock.sha256": "原厂固件 SHA-256 不匹配",
    "input.stock.official": "原厂固件不是官方 C 3.11 固件包",
    "input.stock.structure": "原厂固件包结构损坏或无法解析",
    "input.stock_main.size": "提取的原厂 MAIN 大小不匹配",
    "input.stock_main.sha256": "提取的原厂 MAIN 校验不匹配",
    "input.patch.exists": "内嵌补丁文件不存在",
    "input.patch.read": "无法读取内嵌补丁文件",
    "input.patch.size": "内嵌补丁文件大小不匹配",
    "input.patch.sha256": "内嵌补丁 SHA-256 不匹配",
    "patch.schema": "补丁格式不受支持",
    "patch.version": "补丁版本与清单不一致",
    "patch.build_id": "补丁 Build ID 与清单不一致",
    "patch.stock_main": "补丁原厂基准与清单不一致",
    "patch.target_main": "补丁目标校验与清单不一致",
    "patch.parse": "补丁文件损坏或无法解析",
    "patch.records": "补丁记录格式无效",
    "patch.apply": "应用补丁失败",
    "main.result.sha256": "合成固件 SHA-256 与清单不一致",
    "output.collision": "输出路径与输入文件冲突",
    "output.exists": "输出文件已存在且内容不匹配",
    "output.read": "无法读取已有输出文件",
    "output.write": "写入输出文件失败（请检查磁盘空间或文件占用）",
    "output.size": "生成升级包大小与清单不一致",
    "output.sha256": "生成升级包 SHA-256 与清单不一致",
    "output.ondisk": "升级包写盘后校验不一致",
    "build.package": "重封升级包失败",
    "container.eg_crc16": "升级包模块校验码异常",
    "container.readback": "升级包读回校验失败",
    "container.eg_matches_main": "升级包读回内容与合成固件不一致",
}

_FAILURE_PREFIX_REASONS: tuple[tuple[str, str], ...] = (
    ("main.identity.", "合成固件身份校验失败"),
    ("input.stock.", "原厂固件校验失败"),
    ("input.stock_main.", "原厂 MAIN 提取校验失败"),
    ("input.patch.", "补丁文件校验失败"),
    ("input.combinations.", "模型组合映射表校验失败"),
    ("combinations.", "模型组合映射表校验失败"),
    ("models.", "对焦优化模型校验或写入失败"),
    ("patch.", "补丁校验或应用失败"),
    ("output.", "输出文件写入或校验失败"),
    ("container.", "升级包容器校验失败"),
)


class OutError(RuntimeError):
    """out 路径不是文件夹，或者删不掉。"""


@dataclass(frozen=True)
class InputStatus:
    path: Path
    name: str
    size: int
    sha256: str
    expected_sha256: str
    matches: bool
    message: str


@dataclass(frozen=True)
class OutState:
    path: Path
    exists: bool
    is_dir: bool
    file_count: int
    unreadable_dirs: int = 0


def check_input(path: Path, manifest: Manifest) -> InputStatus:
    """先按文件大小快速校验，大小一致再算 SHA-256 并与清单里原厂包的期望值比对。"""
    path = Path(path)
    expected = manifest.stock.sha256
    try:
        if path.is_dir():
            return InputStatus(
                path=path,
                name=path.name,
                size=0,
                sha256="",
                expected_sha256=expected,
                matches=False,
                message="请选择文件，不是文件夹",
            )
        if not path.is_file():
            return InputStatus(
                path=path,
                name=path.name,
                size=0,
                sha256="",
                expected_sha256=expected,
                matches=False,
                message="文件不存在",
            )
        size = path.stat().st_size
    except OSError as exc:
        return InputStatus(
            path=path,
            name=path.name,
            size=0,
            sha256="",
            expected_sha256=expected,
            matches=False,
            message=f"无法读取文件：{exc}",
        )
    if size != manifest.stock.size:
        return InputStatus(
            path=path,
            name=path.name,
            size=size,
            sha256="",
            expected_sha256=expected,
            matches=False,
            message=f"文件大小不匹配（应为 {manifest.stock.size:,} 字节）",
        )
    try:
        sha = sha256_file(path)
    except OSError as exc:
        return InputStatus(
            path=path,
            name=path.name,
            size=size,
            sha256="",
            expected_sha256=expected,
            matches=False,
            message=f"无法读取文件：{exc}",
        )
    matches = sha == expected
    return InputStatus(
        path=path,
        name=path.name,
        size=size,
        sha256=sha,
        expected_sha256=expected,
        matches=matches,
        message="SHA-256 与期望值一致" if matches else "SHA-256 不匹配",
    )


def inspect_out(out_dir: Path) -> OutState:
    """看 out 路径的状态；文件数量按递归统计，只数文件，并记录不可读子目录数。"""
    out_dir = Path(out_dir)
    if out_dir.is_symlink():
        return OutState(path=out_dir, exists=True, is_dir=False, file_count=0)
    if not out_dir.exists():
        return OutState(path=out_dir, exists=False, is_dir=False, file_count=0)
    if not out_dir.is_dir():
        return OutState(path=out_dir, exists=True, is_dir=False, file_count=0)
    count = 0
    unreadable = 0

    def _on_walk_error(_exc: OSError) -> None:
        nonlocal unreadable
        unreadable += 1

    for root, _dirs, filenames in os.walk(out_dir, onerror=_on_walk_error):
        root_path = Path(root)
        for name in filenames:
            if os.path.isfile(root_path / name):
                count += 1
    return OutState(
        path=out_dir,
        exists=True,
        is_dir=True,
        file_count=count,
        unreadable_dirs=unreadable,
    )


def _make_force_remove(out_dir: Path):
    """构造 rmtree 的 onexc 回调：只修改 out_dir 自身及内部权限，不碰父目录。"""
    out_resolved = out_dir.resolve()
    out_parent_resolved = out_resolved.parent

    def _force_remove(func, path, exc):
        if func is os.path.islink:
            raise OutError(f"无法删除符号链接 {path}：{exc}") from exc
        target = Path(path)
        for candidate in (target.parent, target):
            try:
                if candidate.is_symlink():
                    continue
                resolved = candidate.resolve()
                if resolved == out_parent_resolved or not resolved.is_relative_to(
                    out_resolved
                ):
                    continue
                os.chmod(candidate, 0o700)
            except OSError:
                pass
        try:
            func(path)
        except OSError as retry_exc:
            raise OutError(f"无法删除 {path}：{retry_exc}") from retry_exc

    return _force_remove


def delete_out(out_dir: Path) -> None:
    """整个删除 out 文件夹。路径是普通文件或符号链接时不动它并报错。"""
    out_dir = Path(out_dir)
    if out_dir.is_symlink():
        raise OutError(f"{out_dir} 是符号链接，不是普通文件夹")
    if not out_dir.exists():
        return
    if not out_dir.is_dir():
        raise OutError(f"{out_dir} 是文件，不是文件夹")
    try:
        shutil.rmtree(out_dir, onexc=_make_force_remove(out_dir))
    except OutError:
        raise
    except OSError as exc:
        raise OutError(f"无法删除 {out_dir}：{exc}") from exc


def write_fenestra(dest: Path) -> Path:
    """在 dest 建一个空的 FENESTRA 目录并返回它；dest 已经存在时先报错。

    r32 只要求存储卡上有这个目录，卡上的配置文件由固件第一次运行时自己写，
    所以这里不复制任何文件。目录用一次 mkdir 建出来，失败时不会留下建到一半的状态。
    目标位置上已经有目录、普通文件或符号链接时都不覆盖，交给调用方处理。
    """
    dest = Path(dest)
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"目标已存在：{dest}")
    dest.mkdir(parents=True, exist_ok=False)
    return dest


@dataclass(frozen=True)
class GenerationResult:
    exit_code: int
    steps: tuple[str, ...]
    result: str
    output_name: str | None
    output_size: int | None
    output_sha256: str | None
    expected_sha256: str
    message: str
    model_selection: dict[str, str] | None = None
    combination_key: str | None = None


def _read_report(out_dir: Path) -> dict | None:
    try:
        payload = json.loads(
            (out_dir / "verification.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _failure_summary(report: dict | None) -> str:
    """从 verification.json 提取首个 FAIL 检查项的中文原因；无记录时返回空串。"""
    if not isinstance(report, dict):
        return ""
    checks = report.get("checks")
    if not isinstance(checks, list):
        return ""
    for item in checks:
        if not isinstance(item, dict) or item.get("status") != "FAIL":
            continue
        check_id = item.get("id")
        if not isinstance(check_id, str) or not check_id:
            continue
        reason = _FAILURE_REASONS.get(check_id)
        if reason is not None:
            return reason
        for prefix, fallback in _FAILURE_PREFIX_REASONS:
            if check_id.startswith(prefix):
                return fallback
        return f"校验项 {check_id} 未通过"
    return ""


def _format_failure_message(reason: str) -> str:
    if reason:
        return f"生成失败（{reason}），请查看 out/verification.json"
    return "生成失败，请查看 out/verification.json"


def _cleanup_partial_out(out_dir: Path, output_filename: str) -> None:
    """write_fenestra 失败时清理已写出的升级包与报告；若 out_dir 已空则一并删除。"""
    for artifact in (out_dir / output_filename, out_dir / "verification.json"):
        try:
            artifact.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        out_dir.rmdir()
    except OSError:
        pass


def _expected_output_sha256(
    resources: Resources,
    selection: dict[str, str] | None,
) -> tuple[str, str | None]:
    """根据当前模型组合查出期望输出 SHA-256；无法查表时回落到清单默认值。"""
    manifest = resources.manifest
    combo_key: str | None = None
    if selection is not None:
        try:
            combo_key = combination_key(selection)
            combos = load_combinations(
                resources.combinations_path, manifest.combinations
            )
            entry = combos.get(combo_key)
            if entry is not None:
                return entry.output_sha256, combo_key
        except (OSError, ValueError, ReleaseError):
            pass
    return manifest.output.sha256, combo_key


def generate(
    stock: Path,
    resources: Resources,
    out_dir: Path,
    on_step: Callable[[str], None] | None = None,
    model_selection: dict[str, str] | None = None,
) -> GenerationResult:
    """跑一次生成：调用 run_build，转发进度回调，成功后建 FENESTRA 目录，失败时清理半成品并给出提示。"""
    out_dir = Path(out_dir)
    manifest = resources.manifest
    normalized: dict[str, str] | None = None
    try:
        normalized = normalize_selection(model_selection)
    except ValueError:
        normalized = None
    expected, combo_key = _expected_output_sha256(resources, normalized)
    steps: list[str] = []

    def _record_step(key: str) -> None:
        label = STEP_LABELS.get(key)
        if label is None:
            return
        steps.append(label)
        if on_step is not None:
            on_step(label)

    def _forward_step(_index: int, _total: int, key: str) -> None:
        _record_step(key)

    exit_code = run_build(
        stock=Path(stock),
        patch=resources.patch,
        output_dir=out_dir,
        manifest=manifest.path,
        on_step=_forward_step,
        model_selection=model_selection,
        models_dir=resources.models_dir,
        combinations_path=resources.combinations_path,
    )

    if exit_code == 1:
        reason = _failure_summary(_read_report(out_dir))
        return GenerationResult(
            exit_code=exit_code,
            steps=tuple(steps),
            result="FAIL",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message=_format_failure_message(reason),
            model_selection=normalized,
            combination_key=combo_key,
        )
    if exit_code != 0:
        return GenerationResult(
            exit_code=exit_code,
            steps=tuple(steps),
            result="ERROR",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message="输出目录不可用或清单无法读取，请把程序放到可写位置后重试",
            model_selection=normalized,
            combination_key=combo_key,
        )

    report = _read_report(out_dir)
    output = report.get("output") if isinstance(report, dict) else None
    sha = output.get("sha256") if isinstance(output, dict) else None
    size = output.get("size") if isinstance(output, dict) else None
    valid_size = isinstance(size, int) and not isinstance(size, bool)
    if (
        not isinstance(report, dict)
        or not isinstance(sha, str)
        or not valid_size
        or sha != expected
        or report.get("result") != "PASS"
    ):
        reason = _failure_summary(report)
        return GenerationResult(
            exit_code=exit_code,
            steps=tuple(steps),
            result="FAIL",
            output_name=None,
            output_size=size if valid_size else None,
            output_sha256=sha if isinstance(sha, str) else None,
            expected_sha256=expected,
            message=_format_failure_message(reason),
            model_selection=normalized,
            combination_key=combo_key,
        )

    _record_step("fenestra")
    try:
        write_fenestra(out_dir / "FENESTRA")
    except OSError as exc:
        _cleanup_partial_out(out_dir, manifest.output.filename)
        return GenerationResult(
            exit_code=2,
            steps=tuple(steps),
            result="ERROR",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message=f"创建 FENESTRA 目录失败：{exc}",
            model_selection=normalized,
            combination_key=combo_key,
        )
    return GenerationResult(
        exit_code=exit_code,
        steps=tuple(steps),
        result="PASS",
        output_name=manifest.output.filename,
        output_size=size,
        output_sha256=sha,
        expected_sha256=expected,
        message="生成完成，全部校验通过",
        model_selection=normalized,
        combination_key=combo_key,
    )
