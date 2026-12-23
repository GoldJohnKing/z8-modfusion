"""图形界面的流程逻辑，不依赖任何界面库。

两个流程都把中间产物放进临时构建目录（card_io.new_build_dir），校验通过后再写
用户选择的目标文件夹（一般是存储卡根目录）：

- generate()：run_build 在临时目录里生成不含模型的固件并校验；通过后按模型选择
  把文件放进临时目录的 FWEXT，写出 card-models.json，再由 card_io.commit_generate
  删目标里的确认过的 .bin、原子写入固件、同步 FWEXT、读回校验全量。
- update_models()：不生成固件，把所选模型放进临时目录的 FWEXT，再由
  card_io.commit_update 同步到目标并只读回校验模型。

两份报告（verification.json、card-models.json）只写临时目录，不进目标文件夹。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from z8aio import card_assets
from z8aio.catalog import CATEGORIES, normalize_selection
from z8aio.release import Manifest, atomic_write_bytes, run_build, sha256_file

from . import card_io
from .card_io import CardReport
from .resources import Resources

FWEXT_DIR_NAME = card_io.FWEXT_DIR_NAME
CARD_MODELS_FILENAME = card_assets.CARD_MODELS_FILENAME
CARD_MODELS_SCHEMA = "z8-modfusion-placed-card-models/v2"
# 报告里 ZF_GRAIN.BIN 文件名后面的说明。
ZF_GRAIN_CARD_LABEL = "胶片颗粒"

# 流程报的步骤；固件不写模型，模型在升级包生成之后按选择放进 FWEXT。
STEP_LABELS: dict[str, str] = {
    "manifest": "读取清单",
    "stock": "校验原厂包",
    "extract": "提取原厂 MAIN",
    "patch": "应用预编译补丁",
    "repack": "重封升级包",
    "verify": "读回校验",
    "models": "选择卡上的对焦优化模型",
    "fenestra": "准备 FWEXT 目录并放入模型文件",
    "card": "写入目标文件夹并读回校验",
}

# 更新模型流程报的步骤数（models、fenestra、card），进度条的分母用它。
UPDATE_STEP_TOTAL = 3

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
class GenerationResult:
    """两个流程共用的结果。更新模型流程没有固件字段（output_* 全是 None）。"""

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
    # 写目标文件夹的结果（读回校验的结论在里面）；没有走到落卡时是 None。
    card_report: CardReport | None = None
    # 临时构建目录（留档，两份报告在里面）；没有开建时是 None。
    build_dir: str | None = None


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


def _read_report(build_dir: Path) -> dict | None:
    try:
        payload = json.loads(
            (build_dir / "verification.json").read_text(encoding="utf-8")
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


def _format_failure_message(reason: str, build_dir: Path | None) -> str:
    archive = f"，构建留档在 {build_dir}" if build_dir is not None else ""
    if reason:
        return f"生成失败（{reason}）{archive}"
    return f"生成失败{archive}"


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


def placement_report_lines(placement: dict) -> tuple[str, ...]:
    """把投放结果写成给用户看的几行话：每次写入、覆盖和删除各一行，最后是不属于本程序的文件。

    这里说的是临时构建目录里的 FWEXT（按选择放好的内容）；目标文件夹里的实际变化
    在 CardReport 里，见 card_report_lines()。
    """
    lines: list[str] = []
    for entry in placement.get("written", ()):
        action = "覆盖" if entry.get("overwritten") else "写入"
        described = _describe_version(entry["card_name"], entry["source_version"])
        lines.append(f"{action} {entry['card_name']}（{described}）")
    for entry in placement.get("deleted", ()):
        if entry.get("reason") == card_assets.SUPERSEDED_REASON:
            cause = "换了版本或规格，不再投放这个文件名"
        else:
            cause = "选了原厂，不放这个文件"
        lines.append(f"删除 {entry['card_name']}（{cause}）")
    unowned = placement.get("unowned") or ()
    if unowned:
        lines.append("不是本程序管理的文件，没有改动：" + "、".join(unowned))
    return tuple(lines)


def card_report_lines(report: CardReport) -> tuple[str, ...]:
    """把写目标文件夹的结果写成给用户看的几行话。"""
    lines: list[str] = [f"目标文件夹：{report.target}"]
    if report.fenestra.action == "renamed":
        lines.append(report.fenestra.detail)
    elif report.fenestra.action in ("warn-both", "warn-file"):
        lines.append("注意：" + report.fenestra.detail)
    if report.deleted_bins:
        lines.append("删除了目标文件夹里的固件文件：" + "、".join(report.deleted_bins))
    lines.append(f"写入 {len(report.written)} 个文件，校验通过 {len(report.verified)} 个")
    for entry in report.deleted:
        if entry.get("reason") == card_assets.SUPERSEDED_REASON:
            cause = "换了版本或规格"
        else:
            cause = "选了原厂"
        lines.append(f"删除 {entry['card_name']}（{cause}）")
    if report.unowned:
        lines.append("不是本程序管理的文件，没有改动：" + "、".join(report.unowned))
    if report.safe_flag:
        lines.append(
            "注意：目标文件夹里检测到 SAFE.FLAG，Z8 扩展会进入安全旁路；"
            "需要扩展功能时请删除它并重启相机。"
        )
    if report.leftover_failures:
        lines.append(
            "警告：有上次残留的临时文件没有删掉：" + "、".join(report.leftover_failures)
        )
    for problem in report.verify_errors:
        lines.append(f"错误：{problem}")
    return tuple(lines)


def card_models_payload(placement: dict) -> dict:
    """临时构建目录里 card-models.json 的内容：投放的文件、删除的文件和不是本程序管理的文件。"""
    return {
        "schema": CARD_MODELS_SCHEMA,
        "directory": FWEXT_DIR_NAME,
        "files": [dict(entry) for entry in placement["written"]],
        "deleted": [dict(entry) for entry in placement["deleted"]],
        "unowned": list(placement["unowned"]),
    }


def render_card_models(placement: dict) -> bytes:
    """临时构建目录里 card-models.json 的字节内容（缩进 2，UTF-8，末尾换行）。"""
    text = json.dumps(card_models_payload(placement), ensure_ascii=False, indent=2)
    return text.encode("utf-8") + b"\n"


def check_fwext(build_dir: Path) -> tuple[bool, str]:
    """自检用：核对临时构建目录里的 FWEXT 与 card-models.json 是否一致，返回 (是否通过, 说明)。

    通过的条件：FWEXT 是目录；card-models.json 能读出文件清单；清单里的每个文件在
    FWEXT 里存在且 SHA-256 相同；清单里没有列出的固定文件名在 FWEXT 里不存在。不是
    本程序管理的文件不核对。
    """
    build_dir = Path(build_dir)
    fwext_dir = build_dir / FWEXT_DIR_NAME
    models_path = build_dir / CARD_MODELS_FILENAME
    if not fwext_dir.is_dir():
        return False, "构建目录里没有 FWEXT 目录"
    if not models_path.is_file():
        return False, f"构建目录里没有 {CARD_MODELS_FILENAME}"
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
        import os

        on_disk = os.listdir(fwext_dir)
    except OSError as exc:
        return False, f"无法读取 FWEXT 目录：{exc}"
    for name in on_disk:
        card_name = name.upper() if name.isascii() else name
        if card_name in card_assets.OWNED_NAMES and card_name not in listed:
            return False, f"FWEXT 里有这次没有投放的 {name}"
    return True, ""


def _place_into_build(
    build_dir: Path, resources: Resources, normalized: dict[str, str]
) -> dict:
    """把所选模型放进临时构建目录的 FWEXT，并写出 card-models.json，返回投放结果。"""
    fwext_dir = build_dir / FWEXT_DIR_NAME
    placement = card_assets.place_selection(
        fwext_dir,
        _load_card_manifest(resources),
        normalized,
        assets_dir=_card_assets_dir(resources),
    )
    # 与 release.py 写 verification.json 的做法相同：临时文件写盘、核对哈希、
    # os.replace 到固定文件名，失败不留残迹。写入失败抛 ReleaseError（RuntimeError）。
    atomic_write_bytes(build_dir / CARD_MODELS_FILENAME, render_card_models(placement))
    return placement


def generate(
    stock: Path,
    resources: Resources,
    target: Path,
    on_step: Callable[[str], None] | None = None,
    model_selection: dict[str, str] | None = None,
    bin_names: list[str] | None = None,
) -> GenerationResult:
    """跑一次生成：临时目录里构建固件并校验，通过后连同模型写进目标文件夹。

    固件通过 release.run_build 生成（不带模型），输出到临时构建目录。升级包通过
    校验后，按模型选择把 16 个类别的文件和 ZF_GRAIN.BIN（总是写入，设计 D35）放进
    临时目录的 FWEXT 并写出 card-models.json，然后 commit 到目标：删除确认过的
    .bin 清单、原子写入固件、按合并语义同步 FWEXT、读回校验全量。目标里的 .bin
    由界面先扫描并经用户确认，这里只删确认过的清单。生成失败（构建或校验不过）
    时不碰目标文件夹。
    """
    target = Path(target)
    manifest = resources.manifest
    expected = manifest.output.sha256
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
            expected_sha256=expected,
            message=f"模型选择无效：{exc}",
        )
    if not target.is_dir():
        return GenerationResult(
            exit_code=2,
            steps=(),
            result="ERROR",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message=f"目标文件夹不存在或不是文件夹：{target}",
        )
    build_dir = card_io.new_build_dir()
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
            card_report=fields.get("card_report"),
            build_dir=str(build_dir),
        )

    exit_code = run_build(
        stock=Path(stock),
        patch=resources.patch,
        output_dir=build_dir,
        manifest=manifest.path,
        on_step=_forward_step,
    )

    if exit_code == 1:
        reason = _failure_summary(_read_report(build_dir))
        return _result(exit_code, "FAIL", _format_failure_message(reason, build_dir))
    if exit_code != 0:
        return _result(
            exit_code,
            "ERROR",
            f"临时构建目录不可用，请检查磁盘空间后重试（{build_dir}）",
        )

    report = _read_report(build_dir)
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
            _format_failure_message(reason, build_dir),
            output_size=size if valid_size else None,
            output_sha256=sha if isinstance(sha, str) else None,
        )

    _record_step("models")
    _record_step("fenestra")
    try:
        placement = _place_into_build(build_dir, resources, normalized)
    except (OSError, RuntimeError, ValueError) as exc:
        return _result(
            2,
            "ERROR",
            f"放入模型文件失败：{exc}（构建留档在 {build_dir}）",
        )

    _record_step("card")
    try:
        card_report = card_io.commit_generate(
            build_dir,
            target,
            normalized,
            manifest.output.filename,
            sha,
            list(bin_names or ()),
            placement=placement,
        )
    except card_io.CardIoError as exc:
        return _result(
            2,
            "ERROR",
            f"写入目标文件夹失败：{exc}\n目标文件夹里可能有部分文件已经写入，"
            f"请重试或检查目标（构建留档在 {build_dir}）",
            placement=placement,
            report_lines=placement_report_lines(placement),
        )
    if card_report.verify_errors:
        return _result(
            2,
            "FAIL",
            "读回校验失败：\n" + "\n".join(card_report.verify_errors)
            + f"\n目标文件夹里可能有部分文件已经写入，请重试或换一张卡"
            f"（构建留档在 {build_dir}）",
            output_name=manifest.output.filename,
            output_size=size,
            output_sha256=sha,
            placement=placement,
            report_lines=placement_report_lines(placement),
            card_report=card_report,
        )
    return _result(
        exit_code,
        "PASS",
        "生成完成，全部校验通过",
        output_name=manifest.output.filename,
        output_size=size,
        output_sha256=sha,
        placement=placement,
        report_lines=placement_report_lines(placement) + card_report_lines(card_report),
        card_report=card_report,
    )


def update_models(
    resources: Resources,
    target: Path,
    model_selection: dict[str, str] | None = None,
) -> GenerationResult:
    """只更新模型：把所选模型按合并语义写进目标文件夹的 FWEXT，不生成固件。

    独立可用，不需要先生成过固件。不扫不删目标文件夹里的 .bin（模型更新与卡根
    的固件文件无关）。读回校验只覆盖模型文件。
    """
    target = Path(target)
    expected = resources.manifest.output.sha256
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
            expected_sha256=expected,
            message=f"模型选择无效：{exc}",
        )
    if not target.is_dir():
        return GenerationResult(
            exit_code=2,
            steps=(),
            result="ERROR",
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message=f"目标文件夹不存在或不是文件夹：{target}",
        )
    build_dir = card_io.new_build_dir()
    steps = [STEP_LABELS["models"], STEP_LABELS["fenestra"]]

    def _result(code: int, outcome: str, message: str, **fields) -> GenerationResult:
        return GenerationResult(
            exit_code=code,
            steps=tuple(steps),
            result=outcome,
            output_name=None,
            output_size=None,
            output_sha256=None,
            expected_sha256=expected,
            message=message,
            model_selection=normalized,
            placement=fields.get("placement"),
            report_lines=fields.get("report_lines", ()),
            card_report=fields.get("card_report"),
            build_dir=str(build_dir),
        )

    try:
        placement = _place_into_build(build_dir, resources, normalized)
    except (OSError, RuntimeError, ValueError) as exc:
        return _result(
            2,
            "ERROR",
            f"放入模型文件失败：{exc}（构建留档在 {build_dir}）",
        )
    steps.append(STEP_LABELS["card"])
    try:
        card_report = card_io.commit_update(
            build_dir, target, normalized, placement=placement
        )
    except card_io.CardIoError as exc:
        return _result(
            2,
            "ERROR",
            f"写入目标文件夹失败：{exc}\n目标文件夹里可能有部分文件已经写入，"
            f"请重试或检查目标（构建留档在 {build_dir}）",
            placement=placement,
            report_lines=placement_report_lines(placement),
        )
    if card_report.verify_errors:
        return _result(
            2,
            "FAIL",
            "读回校验失败：\n" + "\n".join(card_report.verify_errors)
            + "\n目标文件夹里可能有部分文件已经写入，请重试或换一张卡"
            f"（构建留档在 {build_dir}）",
            placement=placement,
            report_lines=placement_report_lines(placement),
            card_report=card_report,
        )
    return _result(
        0,
        "PASS",
        "模型更新完成，读回校验通过",
        placement=placement,
        report_lines=placement_report_lines(placement) + card_report_lines(card_report),
        card_report=card_report,
    )
