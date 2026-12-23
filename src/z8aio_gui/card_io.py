"""写卡模块：临时构建目录、目标文件夹的扫描与写入、读回校验。

图形界面有两个动作会写用户选择的目标文件夹（一般是存储卡根目录）：
「生成并校验」和「更新对焦优化模型」。两者的中间产物都先落在系统临时目录
<系统临时目录>/z8-modfusion/<构建标识>/ 下，校验通过后再写目标文件夹。本模块管：

- 临时目录：new_build_dir() 开新构建目录并删掉旧构建目录；start_startup_cleanup()
  在程序启动时异步删除整个 z8-modfusion 根目录，不阻塞启动，目录不存在或删除
  失败都忽略。
- 目标文件夹的扫描：scan_bin_files() 列出卡根的全部 .bin 文件（固件生成流程用，
  删除前由界面弹确认框）；clean_temp_leftovers() 删掉上次崩溃留下的本程序临时
  文件；handle_fenestra() 把旧 FENESTRA 文件夹改名为 FWEXT。
- 原子写入：atomic_write_file() 先写同目录的不带点临时名（FAT/exFAT 上点开头的
  文件会被一些系统当隐藏文件，崩溃残留时用户看不见），flush 加 fsync 后
  os.replace 成正式名，出错时删掉临时文件。
- 同步投放：sync_fwext() 把临时构建目录里放好的 FWEXT 内容同步到目标文件夹：
  所选文件逐个原子写入，不在选择里的本程序拥有文件名删除（原因 stock 或
  superseded），不是本程序管理的文件一律不动。固件文件用 atomic_write_file()
  直接写。
- 读回校验：verify_card_report() 读回目标文件夹里的文件算 SHA-256 与预置值比对。
  生成流程校验固件和全部模型，更新流程只校验模型。不符不自动回滚，把差异列进
  报告由界面报错。

模型文件的期望哈希来自 place_selection() 的投放结果（它核对过源文件），固件的
期望哈希来自构建时算出的升级包哈希。固定文件名、类别、kind 和删除原因的语义见
z8aio.card_assets。
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
import uuid
from dataclasses import dataclass, replace
from pathlib import Path

from z8aio import card_assets

FWEXT_DIR_NAME = card_assets.CARD_DIR_NAME
FENESTRA_DIR_NAME = "FENESTRA"
SAFE_FLAG_NAME = "SAFE.FLAG"
TEMP_ROOT_NAME = "z8-modfusion"
BUILD_DIR_PREFIX = "build-"
# 卡上写入的临时文件名后缀。不用点开头：FAT/exFAT 上点开头的文件会被一些系统和
# 工具当作隐藏文件，进程被杀时留下的残留用户看不见。清理残留时按这个后缀认。
CARD_TMP_SUFFIX = ".z8aio-tmp"


class CardIoError(RuntimeError):
    """写目标文件夹失败：目标不可写、FWEXT 位置是文件、写入中途出错等。"""


def temp_root() -> Path:
    """临时构建的根目录 <系统临时目录>/z8-modfusion。"""
    return Path(tempfile.gettempdir()) / TEMP_ROOT_NAME


def new_build_dir() -> Path:
    """开一个新的构建目录，先删掉旧的构建目录，返回新目录（已创建）。

    一次构建的中间产物（固件、FWEXT、两份报告）都在这个目录里。只保留最近一次
    构建：新的构建开始时把根目录下别的 build- 目录全部删掉，删除失败忽略（下次
    启动的异步清理还会再试）。目录名带进程号和随机串，两次构建不会重名。
    """
    root = temp_root()
    root.mkdir(parents=True, exist_ok=True)
    for child in _safe_iterdir(root):
        if child.name.startswith(BUILD_DIR_PREFIX):
            shutil.rmtree(child, ignore_errors=True)
    build = root / f"{BUILD_DIR_PREFIX}{os.getpid()}-{uuid.uuid4().hex[:8]}"
    build.mkdir(parents=True)
    return build


def start_startup_cleanup() -> None:
    """程序启动时异步删除整个临时根目录。不阻塞启动；任何失败都忽略。

    删除前先列一遍目录再删，只删列到的内容：用户来不及在窗口出现前点生成，
    新构建目录不会被误删。
    """

    def _wipe() -> None:
        root = temp_root()
        children = _safe_iterdir(root)
        for child in children:
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child, ignore_errors=True)
            else:
                try:
                    child.unlink()
                except OSError:
                    pass
        try:
            root.rmdir()
        except OSError:
            pass

    threading.Thread(target=_wipe, name="z8aio-temp-cleanup", daemon=True).start()


def _safe_iterdir(path: Path) -> list[Path]:
    try:
        return sorted(path.iterdir())
    except OSError:
        return []


def _safe_listdir(path: Path) -> list[str]:
    try:
        return os.listdir(path)
    except OSError:
        return []


def scan_bin_files(target: Path) -> list[str]:
    """列出目标文件夹（卡根）下的全部 .bin 文件名，不递归，按名字排序。

    机身不只认 Z_8_ 开头的固件名，所以扫描不按前缀过滤；.bin 之外的文件不动。
    目录读不了时返回空列表。
    """
    target = Path(target)
    names: list[str] = []
    for name in _safe_listdir(target):
        path = target / name
        if name.lower().endswith(".bin") and path.is_file() and not path.is_symlink():
            names.append(name)
    return sorted(names, key=str.lower)


def delete_bin_files(target: Path, names: list[str]) -> list[str]:
    """删除目标文件夹里点名的那批 .bin 文件，返回实际删掉的名字。

    界面在生成前弹过确认框，这里只删确认过的清单；中途消失的文件跳过。
    """
    target = Path(target)
    deleted: list[str] = []
    for name in names:
        path = target / name
        try:
            path.unlink(missing_ok=True)
            deleted.append(name)
        except OSError as exc:
            raise CardIoError(f"无法删除 {path}：{exc}") from exc
    return deleted


def clean_temp_leftovers(target: Path) -> list[str]:
    """删掉目标文件夹和它的 FWEXT 里上次崩溃留下的本程序临时文件。

    只删名字以 CARD_TMP_SUFFIX 结尾的普通文件；删不掉的记进返回列表，界面把它
    当警告显示，不阻塞操作。
    """
    target = Path(target)
    failures: list[str] = []
    for directory in (target, target / FWEXT_DIR_NAME):
        if not directory.is_dir():
            continue
        for name in _safe_listdir(directory):
            if not name.endswith(CARD_TMP_SUFFIX):
                continue
            path = directory / name
            if path.is_file() and not path.is_symlink():
                try:
                    path.unlink()
                except OSError:
                    failures.append(str(path))
    return failures


@dataclass(frozen=True)
class FenestraAction:
    """FENESTRA 处理的结果。action 是给报告用的标记。"""

    action: str  # "none" / "renamed" / "warn-both" / "warn-file"
    detail: str = ""


def handle_fenestra(target: Path) -> FenestraAction:
    """投放 FWEXT 之前处理旧 FENESTRA 文件夹。

    FENESTRA 存在且 FWEXT 不存在时改名为 FWEXT，旧文件夹里的状态文件随之成为
    FWEXT 里受保留的 unowned 文件；两者并存时相机本来就只读 FWEXT，警告后不动；
    FENESTRA 是文件而非文件夹时警告后不动。
    """
    target = Path(target)
    fenestra = target / FENESTRA_DIR_NAME
    fwext = target / FWEXT_DIR_NAME
    if not fenestra.exists() and not fenestra.is_symlink():
        return FenestraAction("none")
    if fenestra.is_symlink() or not fenestra.is_dir():
        return FenestraAction(
            "warn-file",
            f"{fenestra} 是文件或符号链接，不是文件夹，没有改动它。",
        )
    if fwext.exists() or fwext.is_symlink():
        return FenestraAction(
            "warn-both",
            "目标文件夹里 FENESTRA 与 FWEXT 并存，相机只读 FWEXT，"
            "FENESTRA 已闲置，请自行决定是否删除。",
        )
    try:
        os.rename(fenestra, fwext)
    except OSError as exc:
        raise CardIoError(f"无法把 {fenestra} 改名为 {fwext}：{exc}") from exc
    return FenestraAction("renamed", "已把 FENESTRA 改名为 FWEXT。")


def atomic_write_file(source: Path, destination: Path) -> None:
    """把 source 的内容原子写成 destination：先写不带点的临时名再改名替换。

    临时文件与目标同目录（同一卷上改名才是原子操作），写完 flush 加 fsync 才提交
    正式名，中途出错删掉临时文件，正式名保持原样（没有就还是没有）。
    """
    source = Path(source)
    destination = Path(destination)
    tmp = destination.parent / (destination.name + CARD_TMP_SUFFIX)
    try:
        with source.open("rb") as reader, tmp.open("wb") as writer:
            shutil.copyfileobj(reader, writer, 1024 * 1024)
            writer.flush()
            os.fsync(writer.fileno())
        os.replace(tmp, destination)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


@dataclass(frozen=True)
class CardReport:
    """写目标文件夹的报告，完成弹窗和结果区按它渲染。"""

    target: str
    fenestra: FenestraAction = FenestraAction("none")
    deleted_bins: tuple[str, ...] = ()
    written: tuple[dict, ...] = ()  # 每项 {card_name, sha256}
    deleted: tuple[dict, ...] = ()  # 每项 {card_name, reason}
    unowned: tuple[str, ...] = ()
    safe_flag: bool = False
    leftover_failures: tuple[str, ...] = ()
    # 读回校验的失败描述；空元组表示通过。固件文件也在内（生成流程）。
    verify_errors: tuple[str, ...] = ()
    # 读回校验通过的文件（含固件名，生成流程），报告用。
    verified: tuple[str, ...] = ()


def _target_fwext_dir(target: Path) -> Path:
    """目标文件夹下的 FWEXT 目录；位置上是文件或符号链接时报错。"""
    fwext = target / FWEXT_DIR_NAME
    if fwext.is_symlink():
        raise CardIoError(f"{fwext} 是符号链接，不顺着它写别的目录。")
    if fwext.exists() and not fwext.is_dir():
        raise CardIoError(f"{fwext} 是文件，不是文件夹，无法投放模型文件。")
    return fwext


def _case_insensitive_present(fwext: Path) -> dict[str, str]:
    """FWEXT 里已有的固定文件名：{大写卡名: 磁盘上的实际名字}。

    Windows 和存储卡的文件系统不区分大小写；同一个名字的大小写两种写法并存时
    报错（分不清相机读哪一个）。
    """
    present: dict[str, str] = {}
    for name in _safe_listdir(fwext):
        upper = name.upper() if name.isascii() else name
        if upper in card_assets.OWNED_NAMES:
            if upper in present:
                raise CardIoError(
                    f"{fwext} 里同时有 {present[upper]} 和 {name}，"
                    f"固定文件名 {upper} 只能有一个，请手动删掉一个。"
                )
            present[upper] = name
    return present


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sync_fwext(
    staging: Path,
    target: Path,
    selection: dict[str, str],
    placement: dict | None = None,
) -> CardReport:
    """把临时构建目录里放好的 FWEXT 内容同步到目标文件夹。

    staging 是 place_selection() 刚放好的 FWEXT 目录（里面只有这次选择的文件），
    placement 是它的返回值（written 条目里有每个卡名的 SHA-256，没有就现算）。
    逐个固定文件名处理：staging 里有的原子写入目标（目标上有大小写变体先删变
    体）；staging 里没有的，目标上有就删除，原因按选择定（replacement 选原厂是
    stock，换版本或换卡名是 superseded）。不是本程序管理的文件一律不动，名字列
    进 unowned。先处理 FENESTRA、清理临时残留，再动手。
    """
    staging = Path(staging)
    target = Path(target)
    fenestra = handle_fenestra(target)
    leftover_failures = clean_temp_leftovers(target)
    fwext = _target_fwext_dir(target)
    present = _case_insensitive_present(fwext)
    staging_names = {
        name.upper() if name.isascii() else name: name
        for name in _safe_listdir(staging)
        if (staging / name).is_file()
    }
    expected_shas = {
        entry["card_name"]: entry["sha256"]
        for entry in (placement or {}).get("written", ())
    }

    written: list[dict] = []
    deleted: list[dict] = []
    for name in card_assets.OWNED_NAMES:
        if name in staging_names:
            if name in present and present[name] != staging_names[name]:
                # 本地大小写敏感文件系统上，旧的大小写变体先删掉再写大写名。
                try:
                    (fwext / present[name]).unlink()
                except OSError as exc:
                    raise CardIoError(f"无法删除 {fwext / present[name]}：{exc}") from exc
            try:
                fwext.mkdir(parents=True, exist_ok=True)
                atomic_write_file(staging / staging_names[name], fwext / name)
            except OSError as exc:
                raise CardIoError(f"无法写入 {fwext / name}：{exc}") from exc
            written.append(
                {
                    "card_name": name,
                    "sha256": expected_shas.get(name)
                    or _sha256_file(staging / staging_names[name]),
                }
            )
            continue
        if name in present:
            category = card_assets.CATEGORY_BY_CARD_NAME[name]
            reason = (
                card_assets.STOCK_REASON
                if selection.get(category) == card_assets.STOCK_VERSION
                else card_assets.SUPERSEDED_REASON
            )
            try:
                (fwext / present[name]).unlink()
            except OSError as exc:
                raise CardIoError(f"无法删除 {fwext / present[name]}：{exc}") from exc
            deleted.append({"card_name": name, "reason": reason})

    owned_upper = set(card_assets.OWNED_NAMES)
    unowned = sorted(
        name
        for name in _safe_listdir(fwext)
        if (name.upper() if name.isascii() else name) not in owned_upper
    )
    safe_flag = _has_safe_flag(target)
    return CardReport(
        target=str(target),
        fenestra=fenestra,
        written=tuple(written),
        deleted=tuple(deleted),
        unowned=tuple(unowned),
        safe_flag=safe_flag,
        leftover_failures=tuple(leftover_failures),
    )


def _has_safe_flag(target: Path) -> bool:
    """卡根或 FWEXT 里有没有 SAFE.FLAG（有的话 Z8 扩展会进安全旁路，只警告）。"""
    return (target / SAFE_FLAG_NAME).is_file() or (
        target / FWEXT_DIR_NAME / SAFE_FLAG_NAME
    ).is_file()


def verify_card_report(report: CardReport, files: list[tuple[str, str]]) -> CardReport:
    """对写过的文件做读回校验，返回带校验结果的报告副本。

    files 是 [(目标内相对路径, 期望 SHA-256)]：模型是 FWEXT/<卡名>，固件是卡根的
    文件名。校验失败的差异放 verify_errors（不抛异常，界面据此报错），通过的名字
    放 verified。
    """
    errors: list[str] = []
    verified: list[str] = []
    base = Path(report.target)
    for relative, expected in files:
        try:
            digest = _sha256_file(base / relative)
        except OSError as exc:
            errors.append(f"无法读取 {base / relative}：{exc}")
            continue
        if digest != expected:
            errors.append(
                f"{base / relative} 读回校验失败：期望 SHA-256 {expected}，实际 {digest}"
            )
        else:
            verified.append(relative)
    return replace(report, verify_errors=tuple(errors), verified=tuple(verified))


def commit_generate(
    build_dir: Path,
    target: Path,
    selection: dict[str, str],
    firmware_name: str,
    firmware_sha256: str,
    bin_names: list[str],
    placement: dict | None = None,
) -> CardReport:
    """生成流程的落卡：删确认过的 .bin、写固件、同步 FWEXT、读回校验全量。

    校验通过的固件才走到这里。固件从临时构建目录原子写入目标；模型同步后，固件
    和全部写过的模型一起读回校验。
    """
    build_dir = Path(build_dir)
    target = Path(target)
    deleted_bins = delete_bin_files(target, bin_names)
    try:
        atomic_write_file(build_dir / firmware_name, target / firmware_name)
    except OSError as exc:
        raise CardIoError(f"无法写入 {target / firmware_name}：{exc}") from exc
    report = sync_fwext(
        build_dir / FWEXT_DIR_NAME, target, selection, placement=placement
    )
    report = replace(report, deleted_bins=tuple(deleted_bins))
    files = [
        (FWEXT_DIR_NAME + "/" + entry["card_name"], entry["sha256"])
        for entry in report.written
    ]
    files.append((firmware_name, firmware_sha256))
    return verify_card_report(report, files)


def commit_update(
    build_dir: Path,
    target: Path,
    selection: dict[str, str],
    placement: dict | None = None,
) -> CardReport:
    """更新对焦优化模型流程的落卡：同步 FWEXT、只读回校验模型。

    不扫不删目标文件夹里的 .bin（模型更新与卡根的固件文件无关），也不写固件。
    """
    build_dir = Path(build_dir)
    target = Path(target)
    report = sync_fwext(
        build_dir / FWEXT_DIR_NAME, target, selection, placement=placement
    )
    files = [
        (FWEXT_DIR_NAME + "/" + entry["card_name"], entry["sha256"])
        for entry in report.written
    ]
    return verify_card_report(report, files)
