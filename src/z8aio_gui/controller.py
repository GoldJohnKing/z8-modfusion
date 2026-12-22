"""图形界面的流程逻辑，不依赖任何界面库。"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from z8aio import card_assets
from z8aio.catalog import CATEGORIES, normalize_selection
from z8aio.release import Manifest, atomic_write_bytes, run_build, sha256_file

from .resources import Resources

FWEXT_DIR_NAME = "FWEXT"
CARD_MODELS_FILENAME = "card-models.json"
CARD_MODELS_SCHEMA = "z8-modfusion-placed-card-models/v1"
# 第一步「自定义对焦优化模型」卡片上的复选框文字。报告里删除 ZF_GRAIN.BIN 的原因也引用它。
ZF_GRAIN_CHECK_LABEL = "写入 ZF_GRAIN.BIN"
ZF_GRAIN_CARD_LABEL = "胶片颗粒"

# 前 6 项是 run_build 报的步骤；固件不写模型，模型在升级包生成之后按选择放进 FWEXT。
STEP_LABELS: dict[str, str] = {
    "manifest": "读取清单",
    "stock": "校验原厂包",
    "extract": "提取原厂 MAIN",
    "patch": "应用预编译补丁",
    "repack": "重封升级包",
    "verify": "读回校验",
    "models": "选择卡上的对焦优化模型",
    "fenestra": "创建 FWEXT 目录并放入模型文件",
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
    "main.target.sha256": "合成固件与清单的目标校验不一致",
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


def write_fwext(dest: Path) -> Path:
    """让 dest 这个 FWEXT 目录存在并返回它；目录已经存在时不报错。

    目录缺失就用一次 mkdir 建出来，失败时不会留下建到一半的状态。已有的目录原样返回，
    里面放什么文件由 card_assets.place_selection() 决定，它拒绝符号链接的目录。
    目标位置上是普通文件时抛 OSError（FileExistsError），不覆盖它。
    """
    dest = Path(dest)
    if dest.is_dir():
        return dest
    dest.mkdir(parents=True, exist_ok=True)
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
    # card_assets.place_selection() 的返回值：written、deleted、unowned。没有走到这一步时是 None。
    placement: dict | None = None
    # 给用户看的报告：每次写入、覆盖和删除各一行，最后是 FWEXT 里不是本程序管理的文件。
    report_lines: tuple[str, ...] = ()
    # 这次生成有没有放 ZF_GRAIN.BIN（复选框的状态）。
    zf_grain: bool = True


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


def _remove_created_fwext(fwext_dir: Path) -> None:
    """删掉这次生成建出来的 FWEXT 目录：只删 8 个固定文件名，目录空了才删目录。

    目录是这次生成建的，里面的固定文件名只能是这次投放中途写出的。别的名字不动，
    所以目录里还有别的文件时目录留下。
    """
    if fwext_dir.is_symlink() or not fwext_dir.is_dir():
        return
    try:
        names = os.listdir(fwext_dir)
    except OSError:
        return
    for name in names:
        card_name = name.upper() if name.isascii() else name
        path = fwext_dir / name
        if card_name in card_assets.OWNED_NAMES and path.is_file() and not path.is_symlink():
            try:
                path.unlink()
            except OSError:
                pass
    try:
        fwext_dir.rmdir()
    except OSError:
        pass


def _cleanup_partial_out(
    out_dir: Path, output_filename: str, *, created_fwext: bool = False
) -> None:
    """FWEXT 这一步失败时清理半成品；若 out_dir 已空则一并删除。

    只删程序自己写出的三个文件。created_fwext 为真表示 FWEXT 目录是这次生成建出来的，
    它也一并清掉；原来就有的 FWEXT 目录和里面不是本程序管理的文件不动，输出目录直接是
    存储卡根目录时也是这样。
    """
    for artifact in (
        out_dir / output_filename,
        out_dir / "verification.json",
        out_dir / CARD_MODELS_FILENAME,
    ):
        try:
            artifact.unlink(missing_ok=True)
        except OSError:
            pass
    if created_fwext:
        _remove_created_fwext(out_dir / FWEXT_DIR_NAME)
    try:
        out_dir.rmdir()
    except OSError:
        pass


def _load_card_manifest(resources: Resources) -> dict:
    path = resources.card_manifest_path
    return card_assets.load_manifest() if path is None else card_assets.load_manifest(path)


def _card_assets_dir(resources: Resources) -> Path:
    if resources.card_assets_dir is not None:
        return resources.card_assets_dir
    return card_assets.CARD_ASSETS_DIR


def _describe_version(card_name: str, source_version: str) -> str:
    """报告里文件名后面的说明：模型写「类别=版本标签」，ZF_GRAIN.BIN 写「胶片颗粒」。"""
    category = card_assets.CATEGORY_BY_CARD_NAME.get(card_name)
    cat = CATEGORIES.get(category) if category is not None else None
    if cat is None:
        return ZF_GRAIN_CARD_LABEL
    variant = cat.variants.get(source_version)
    label = variant.label if variant is not None else source_version
    return f"{cat.label}={label}"


def placement_failure_detail(progress: dict[str, list] | None, *, created_fwext: bool) -> str:
    """投放中途失败时，说明输出目录的 FWEXT 里已经改动了哪些文件。

    程序的删除和覆盖只到输出目录的 FWEXT。目录是这次生成建出来的时，半成品已经清掉；
    目录原来就有时，已经删掉和已经写入的文件留在原地，这里按名字列出来。没有改动时
    也明说。
    """
    if created_fwext:
        return f"输出目录的 {FWEXT_DIR_NAME} 是这次生成建出来的，里面的半成品已经清掉"
    progress = progress or {}
    deleted = [entry["card_name"] for entry in progress.get("deleted", ())]
    written = [entry["card_name"] for entry in progress.get("written", ())]
    parts: list[str] = []
    if deleted:
        parts.append("删除了 " + "、".join(deleted))
    if written:
        parts.append("写入了 " + "、".join(written))
    if not parts:
        return f"输出目录的 {FWEXT_DIR_NAME} 里没有改动任何文件"
    return f"输出目录的 {FWEXT_DIR_NAME} 里已经" + "，".join(parts)


def placement_report_lines(placement: dict) -> tuple[str, ...]:
    """把投放结果写成给用户看的几行话：每次写入、覆盖和删除各一行，最后是不属于本程序的文件。

    这里说的都是输出目录的 FWEXT：程序只在那里写入、覆盖和删除文件，存储卡上早先
    拷过去的文件不在这里的任何一行里。
    """
    lines: list[str] = []
    for entry in placement.get("written", ()):
        action = "覆盖" if entry.get("overwritten") else "写入"
        described = _describe_version(entry["card_name"], entry["source_version"])
        lines.append(f"{action} {entry['card_name']}（{described}）")
    for entry in placement.get("deleted", ()):
        if entry.get("reason") == card_assets.ZF_GRAIN_UNCHECKED_REASON:
            cause = f"没有勾选「{ZF_GRAIN_CHECK_LABEL}」"
        else:
            cause = f"选了原厂，输出目录的 {FWEXT_DIR_NAME} 里不放这个文件"
        lines.append(f"删除 {entry['card_name']}（{cause}）")
    unowned = placement.get("unowned") or ()
    if unowned:
        lines.append("不是本程序管理的文件，没有改动：" + "、".join(unowned))
    return tuple(lines)


def card_models_payload(placement: dict) -> dict:
    """输出目录里 card-models.json 的内容：投放的文件、删除的文件和不是本程序管理的文件。"""
    return {
        "schema": CARD_MODELS_SCHEMA,
        "directory": FWEXT_DIR_NAME,
        "files": [dict(entry) for entry in placement["written"]],
        "deleted": [dict(entry) for entry in placement["deleted"]],
        "unowned": list(placement["unowned"]),
    }


def render_card_models(placement: dict) -> bytes:
    """输出目录里 card-models.json 的字节内容（缩进 2，UTF-8，末尾换行）。"""
    text = json.dumps(card_models_payload(placement), ensure_ascii=False, indent=2)
    return text.encode("utf-8") + b"\n"


def check_fwext(out_dir: Path) -> tuple[bool, str]:
    """自检用：核对输出目录里的 FWEXT 与 card-models.json 是否一致，返回 (是否通过, 说明)。

    通过的条件：FWEXT 是目录；card-models.json 能读出文件清单；清单里的每个文件在 FWEXT
    里存在且 SHA-256 相同；清单里没有列出的固定文件名在 FWEXT 里不存在。不是本程序管理
    的文件不核对。
    """
    out_dir = Path(out_dir)
    fwext_dir = out_dir / FWEXT_DIR_NAME
    models_path = out_dir / CARD_MODELS_FILENAME
    if not fwext_dir.is_dir():
        return False, "输出目录里没有 FWEXT 目录"
    if not models_path.is_file():
        return False, f"输出目录里没有 {CARD_MODELS_FILENAME}"
    try:
        payload = json.loads(models_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, f"{CARD_MODELS_FILENAME} 无法读取：{exc}"
    files = payload.get("files") if isinstance(payload, dict) else None
    if not isinstance(files, list):
        return False, f"{CARD_MODELS_FILENAME} 里没有文件清单"
    listed: set[str] = set()
    for entry in files:
        name = entry.get("card_name") if isinstance(entry, dict) else None
        digest = entry.get("sha256") if isinstance(entry, dict) else None
        if name not in card_assets.OWNED_NAMES or not isinstance(digest, str):
            return False, f"{CARD_MODELS_FILENAME} 里有无效的条目：{entry!r}"
        path = fwext_dir / name
        if not path.is_file():
            return False, f"FWEXT 里缺少 {name}"
        try:
            if sha256_file(path) != digest:
                return (
                    False,
                    f"FWEXT 里的 {name} 与 {CARD_MODELS_FILENAME} 的 SHA-256 不一致",
                )
        except OSError as exc:
            return False, f"无法读取 FWEXT 里的 {name}：{exc}"
        listed.add(name)
    try:
        on_disk = os.listdir(fwext_dir)
    except OSError as exc:
        return False, f"无法读取 FWEXT 目录：{exc}"
    for name in on_disk:
        card_name = name.upper() if name.isascii() else name
        if card_name in card_assets.OWNED_NAMES and card_name not in listed:
            return False, f"FWEXT 里有这次没有投放的 {name}"
    return True, ""


def generate(
    stock: Path,
    resources: Resources,
    out_dir: Path,
    on_step: Callable[[str], None] | None = None,
    model_selection: dict[str, str] | None = None,
    zf_grain: bool = True,
) -> GenerationResult:
    """跑一次生成：run_build 生成不含模型的固件，再把所选的模型文件放进 FWEXT。

    固件通过 release.run_build 生成，不带模型。升级包通过校验后，按模型选择把 7 个
    类别的文件和 ZF_GRAIN.BIN（zf_grain 为真时）放进输出目录的 FWEXT，规则见
    card_assets.place_selection()，并写出 card-models.json（用 release.atomic_write_bytes()
    原子写入，与 verification.json 的写法相同）。模型选择无效时不调用 run_build，直接
    返回 ERROR。FWEXT 这一步出错时清理半成品并给出提示。
    """
    out_dir = Path(out_dir)
    manifest = resources.manifest
    try:
        normalized = normalize_selection(model_selection)
    except ValueError as exc:
        return GenerationResult(
            exit_code=2,
            steps=(),
            result="ERROR",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=manifest.output.sha256,
            message=f"模型选择无效：{exc}",
            zf_grain=zf_grain,
        )
    expected = manifest.output.sha256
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
    )

    def _result(code: int, outcome: str, message: str, **fields) -> GenerationResult:
        return GenerationResult(
            exit_code=code,
            steps=tuple(steps),
            result=outcome,
            output_name=fields.get("output_name"),
            output_size=fields.get("output_size"),
            output_sha256=fields.get("output_sha256"),
            expected_sha256=expected,
            message=message,
            model_selection=normalized,
            placement=fields.get("placement"),
            report_lines=fields.get("report_lines", ()),
            zf_grain=zf_grain,
        )

    if exit_code == 1:
        reason = _failure_summary(_read_report(out_dir))
        return _result(exit_code, "FAIL", _format_failure_message(reason))
    if exit_code != 0:
        return _result(
            exit_code,
            "ERROR",
            "输出目录不可用或清单无法读取，请把程序放到可写位置后重试",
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
        return _result(
            exit_code,
            "FAIL",
            _format_failure_message(reason),
            output_size=size if valid_size else None,
            output_sha256=sha if isinstance(sha, str) else None,
        )

    _record_step("models")
    _record_step("fenestra")
    fwext_path = out_dir / FWEXT_DIR_NAME
    fwext_existed = fwext_path.exists()
    # place_selection() 中途出错时，这里能读到它已经删掉和已经写入的文件。
    progress: dict[str, list] = {}
    try:
        fwext_dir = write_fwext(fwext_path)
        placement = card_assets.place_selection(
            fwext_dir,
            _load_card_manifest(resources),
            normalized,
            zf_grain=zf_grain,
            assets_dir=_card_assets_dir(resources),
            progress=progress,
        )
        # 与 release.py 写 verification.json 的做法相同：临时文件写盘、核对哈希、
        # os.replace 到固定文件名，失败不留残迹。写入失败抛 ReleaseError（RuntimeError）。
        atomic_write_bytes(out_dir / CARD_MODELS_FILENAME, render_card_models(placement))
    except (OSError, RuntimeError, ValueError) as exc:
        detail = placement_failure_detail(progress, created_fwext=not fwext_existed)
        _cleanup_partial_out(
            out_dir, manifest.output.filename, created_fwext=not fwext_existed
        )
        return _result(
            2, "ERROR", f"创建 FWEXT 目录或放入模型文件失败：{exc}。{detail}"
        )
    return _result(
        exit_code,
        "PASS",
        "生成完成，全部校验通过",
        output_name=manifest.output.filename,
        output_size=size,
        output_sha256=sha,
        placement=placement,
        report_lines=placement_report_lines(placement),
    )
