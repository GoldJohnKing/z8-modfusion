"""图形界面的流程逻辑，不依赖任何界面库。"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from z8aio.release import Manifest, run_build, sha256_file

from . import FENESTRA_FILES
from .resources import Resources

STEP_LABELS = {
    "[1/6]": "读取清单",
    "[2/6]": "校验原厂包",
    "[3/6]": "提取原厂 MAIN",
    "[4/6]": "应用预编译补丁",
    "[5/6]": "重封升级包",
    "[6/6]": "读回校验",
}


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


def check_input(path: Path, manifest: Manifest) -> InputStatus:
    """算输入文件的 SHA-256 并与清单里原厂包的期望值比对。"""
    path = Path(path)
    expected = manifest.stock.sha256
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
    sha = sha256_file(path)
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
    """看 out 路径的状态；文件数量按递归统计，只数文件。"""
    out_dir = Path(out_dir)
    if not out_dir.exists():
        return OutState(path=out_dir, exists=False, is_dir=False, file_count=0)
    if not out_dir.is_dir():
        return OutState(path=out_dir, exists=True, is_dir=False, file_count=0)
    count = sum(1 for path in out_dir.rglob("*") if path.is_file())
    return OutState(path=out_dir, exists=True, is_dir=True, file_count=count)


def _force_remove(func, path, _exc):
    """rmtree 失败时清掉只读位再试一次；仍失败就报 OutError。"""
    target = Path(path)
    for candidate in (target, target.parent):
        try:
            os.chmod(candidate, 0o700)
        except OSError:
            pass
    try:
        func(path)
    except OSError as retry_exc:
        raise OutError(f"无法删除 {path}：{retry_exc}") from retry_exc


def delete_out(out_dir: Path) -> None:
    """整个删除 out 文件夹。路径是普通文件时不动它并报错。"""
    out_dir = Path(out_dir)
    if not out_dir.exists():
        return
    if not out_dir.is_dir():
        raise OutError(f"{out_dir} 是文件，不是文件夹")
    try:
        shutil.rmtree(out_dir, onexc=_force_remove)
    except OutError:
        raise
    except OSError as exc:
        raise OutError(f"无法删除 {out_dir}：{exc}") from exc


def write_fenestra(dest: Path, src: Path) -> list[Path]:
    """把六个卡文件复制到 dest；缺任何一个都先报错，复制中途失败也不留半成品。"""
    dest = Path(dest)
    src = Path(src)
    sources = [src / name for name in FENESTRA_FILES]
    missing = [path for path in sources if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "卡文件不存在：" + "、".join(str(path) for path in missing)
        )
    # 先复制到同级的临时目录，六个都复制完才改名成 FENESTRA。
    # 这一步在升级包和报告之后，中途失败不能在 out 里留一个缺文件的文件夹。
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{dest.name}.", dir=dest.parent))
    try:
        for source in sources:
            shutil.copy2(source, staging / source.name)
        staging.rename(dest)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return [dest / source.name for source in sources]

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


def _step_label(line: str) -> str | None:
    text = line.lstrip()
    for prefix, label in STEP_LABELS.items():
        if text.startswith(prefix):
            return label
    return None


class _StreamCollector:
    """同时接管 stdout 和 stderr，只把 [n/6] 步骤行翻成中文标签。

    原始输出不保留：首行带固件版本和 Build ID，步骤行带完整路径。
    """

    def __init__(self, on_step: Callable[[str], None] | None) -> None:
        self._on_step = on_step
        self._buffer = ""
        self.steps: list[str] = []

    def write(self, text: str) -> int:
        self._buffer += text
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            self._handle(line)
        return len(text)

    def flush(self) -> None:
        if self._buffer:
            line, self._buffer = self._buffer, ""
            self._handle(line)

    def _handle(self, line: str) -> None:
        label = _step_label(line)
        if label is None:
            return
        self.steps.append(label)
        if self._on_step is not None:
            self._on_step(label)


def generate(
    stock: Path,
    resources: Resources,
    out_dir: Path,
    on_step: Callable[[str], None] | None = None,
) -> GenerationResult:
    """跑一次生成：调用 run_build，映射进度，按结果写 FENESTRA 或给出提示。"""
    out_dir = Path(out_dir)
    manifest = resources.manifest
    expected = manifest.output.sha256
    collector = _StreamCollector(on_step)
    saved_out, saved_err = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = collector
    try:
        exit_code = run_build(
            stock=Path(stock),
            patch=resources.patch,
            output_dir=out_dir,
            manifest=manifest.path,
        )
    finally:
        collector.flush()
        sys.stdout, sys.stderr = saved_out, saved_err

    steps = tuple(collector.steps)
    if exit_code == 1:
        return GenerationResult(
            exit_code=exit_code,
            steps=steps,
            result="FAIL",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message="生成失败，请查看 out/verification.json",
        )
    if exit_code != 0:
        return GenerationResult(
            exit_code=exit_code,
            steps=steps,
            result="ERROR",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message="输出目录不可用或清单无法读取，请把程序放到可写位置后重试",
        )

    try:
        report = json.loads((out_dir / "verification.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        report = None
    output = report.get("output") if isinstance(report, dict) else None
    sha = output.get("sha256") if isinstance(output, dict) else None
    size = output.get("size") if isinstance(output, dict) else None
    if (
        not isinstance(report, dict)
        or not isinstance(sha, str)
        or not isinstance(size, int)
        or sha != expected
        or report.get("result") != "PASS"
    ):
        return GenerationResult(
            exit_code=exit_code,
            steps=steps,
            result="FAIL",
            output_name=None,
            output_size=size if isinstance(size, int) else None,
            output_sha256=sha if isinstance(sha, str) else None,
            expected_sha256=expected,
            message="生成失败，请查看 out/verification.json",
        )
    write_fenestra(out_dir / "FENESTRA", resources.fenestra_dir)
    return GenerationResult(
        exit_code=exit_code,
        steps=steps,
        result="PASS",
        output_name=manifest.output.filename,
        output_size=size,
        output_sha256=sha,
        expected_sha256=expected,
        message="生成完成，全部校验通过",
    )

