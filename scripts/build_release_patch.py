#!/usr/bin/env python3
"""开发侧：生成发布资产。一份固件，一个预编译补丁，一份卡上模型文件清单。

用法：
    uv run python scripts/build_release_patch.py [--root PATH] [--out PATH]

流程：
0. 归档：写任何输出之前，把 r32 底座时期的旧产物复制进
   build/archive-0xF9CAEA98/。build/aio/ 的四个产物（compose() 的输出，不写模型，
   Build ID 0xCB2B4F19）进 compose-r32-0xCB2B4F19/ 子目录；入库的
   release-manifest.json 和 model-combinations.json（重写和删除之前的版本）进顶层。
   顶层已有的真机验证过的 0xF9CAEA98 那一包不动。归档目录里已有同名文件而哈希
   不同时，打印两个哈希，退出码 1，不写任何输出。目录里另有一份 README.txt，
   说明三组文件和它们的 Build ID。
1. compose() 到 build/aio-z8ext/：main.main、升级包、report.json。
2. render_patch(stock_main, 合成 MAIN)：build/aio-z8ext/Z_8_AIO_0501p1.patch。
   16 字节原厂子串规则和补丁格式不变。
3. card-models.json：与补丁放在同一目录，内容是 card_assets.render_card_models()
   按 rules/card-assets.json 渲染的结果。
4. S11：用 nikon-fw-key-tool 独立解封升级包，核对 5 个模块和两级 CRC。
5. release-manifest.json v4（没有组合表一段）。

图形界面写进临时构建目录的 card-models.json（schema z8-modfusion-placed-card-models/v2）
记的是一次投放放了什么，与本脚本写的发布侧清单同名，内容不同。
"""

from __future__ import annotations

import argparse
import binascii
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import card_assets, fallback, fixtures, z8ext_base, z8ext_nfp
from z8aio.compose import compose
from z8aio.identity import DEFAULT_VERSION
from z8aio.release import MANIFEST_SCHEMA, PatchError, render_patch, serialize_patch

MANIFEST_NAME = "release-manifest.json"
PATCH_FILENAME = f"Z_8_AIO_{DEFAULT_VERSION.replace('.', '')}.patch"
OUTPUT_FILENAME = f"Z_8_AIO_{DEFAULT_VERSION.replace('.', '')}.bin"
# compose() 的默认输出目录（z8aio.compose.DEFAULT_OUT）。
PRODUCTS_DIRNAME = Path("build") / "aio-z8ext"
CARD_ASSETS_REL = Path("rules") / "card-assets.json"

# 归档步骤只针对 r32 底座这一冻结，下面几个名字都是它的常量。
ARCHIVE_DIRNAME = Path("build") / "archive-0xF9CAEA98"
ARCHIVED_BUILD_ID = "0xF9CAEA98"  # r32 底座的 05.01.p1：入库记录和顶层升级包的 Build ID
# build/aio/ 里合成产物的 Build ID。子目录名按 build/aio/report.json 的 build_id 取，
# report.json 读不出时用这个值。
ARCHIVED_COMPOSE_BUILD_ID = "0xCB2B4F19"
PREVIOUS_PRODUCTS_DIRNAME = Path("build") / "aio"
PREVIOUS_COMPOSE_DIRNAME_PREFIX = "compose-r32-"
_BUILD_ID_RE = re.compile(r"0x[0-9A-Fa-f]{8}")
PREVIOUS_PRODUCTS = ("Z_8_AIO_0501p1.bin", "Z_8_AIO_0501p1.patch", "main.main", "report.json")
PREVIOUS_RECORDS = (MANIFEST_NAME, "model-combinations.json")
ARCHIVE_README = "README.txt"

NOTES_TEMPLATE = (
    "发布说明：{version} 基于 z8-extended merge-20270102（提交 {commit}，full 档并启用 "
    "burst-precapture、gyroflow、card-wav 与 Z8UI/LVGL）底座，Build ID {build_id}，"
    "升级包 SHA-256 {package_sha256}。"
    "本版的变化：单点 AF 与动态区域 AF 的主体识别改由 z8-extended 的 subject-af 模块提供，"
    "不再叠加上游 spaf。开关在「Z8 扩展设置 → 主体识别开关」，照片 10 项与视频 7 项，"
    "默认都和原厂一样；要用单点或动态区域的主体识别时到这里打开。原来照片拍摄菜单 a 组里的"
    "「活动拍摄对象侦测选项」入口不再出现。CL/CH 预拍新增「CL/CH 预拍」菜单，有总开关和 "
    "CH、CL 各档速度的开关，全部默认关闭，只有 d3 预拍、总开关和当前速度都打开时才生效。"
    "鸟类对焦设置页删掉与主体识别开关重复的两行，C120 按键空闲时不再触发快门。"
    "固件不内置对焦优化模型，模型由存储卡 FWEXT 目录里的文件提供，文件名、可选版本和 "
    "SHA-256 见 card-models.json。存储卡上的目录名从 FENESTRA 改为 FWEXT：从 05.01.p1"
    "（r32 底座，Build ID 0xF9CAEA98）升级时，把卡上的 FENESTRA 文件夹整个删掉，两个文件夹"
    "不要并存；要保留里面的 .CFG 配置文件或 LUT 文件时，删掉之前先备份，之后把它们拷进"
    "新的 FWEXT 文件夹；再把新的 FWEXT 复制到存储卡根目录。r32 底座时期的同名发布文件已归档到 "
    "build/archive-0xF9CAEA98/，这个路径相对仓库根目录，只在维护者本机，不随套件分发。"
    "分发前按 Build ID 和 SHA-256 区分新旧文件。"
)


class ArchiveConflict(RuntimeError):
    """归档目录里已经有同名文件而哈希不同。消息里每一处都给出两个哈希。"""


class _Archived(NamedTuple):
    # 用 NamedTuple 而不是 dataclass：测试用 importlib 加载本脚本时不登记 sys.modules，
    # 带 __future__ annotations 的 dataclass 在那种加载方式下取不到模块字典。
    name: str  # 归档目录里的相对路径
    source: Path
    target: Path
    size: int
    sha256: str


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _read_json(path: Path) -> dict | None:
    """读一个 JSON 对象。文件缺失、读不了或不是 JSON 对象时返回 None。"""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def compose_archive_dirname(root: Path) -> str:
    """build/aio/ 的四个产物在归档目录里的子目录名 compose-r32-<Build ID>。

    Build ID 取自 build/aio/report.json 的 build_id，写成大写（与发布清单里的写法相同；
    compose() 写的 report.json 里是小写）。report.json 读不出、没有 build_id 或它不是
    0x 加 8 位十六进制时，用 ARCHIVED_COMPOSE_BUILD_ID。
    """
    report = _read_json(Path(root) / PREVIOUS_PRODUCTS_DIRNAME / "report.json") or {}
    build_id = report.get("build_id")
    if not (isinstance(build_id, str) and _BUILD_ID_RE.fullmatch(build_id)):
        build_id = ARCHIVED_COMPOSE_BUILD_ID
    return f"{PREVIOUS_COMPOSE_DIRNAME_PREFIX}0x{build_id[2:].upper()}"


def _write_bytes(path: Path, data: bytes) -> None:
    """先写同目录的临时文件，再 os.replace 到目标名字。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def plan_archive(root: Path) -> tuple[list[_Archived], list[_Archived], list[Path]]:
    """归档计划，只读不写。返回 (待复制的, 目录里已有同样一份的, 缺失的源文件)。

    源文件有三类：
    - build/aio/ 的四个产物，进 compose-r32-0xCB2B4F19/ 子目录；
    - 入库的 release-manifest.json，只在它还是归档的那一版记录时（build_id 等于
      0xF9CAEA98）归档。重写之后的清单是新版的记录，不在这里归档；
    - 入库的 model-combinations.json，还在时归档。

    目标位置已经有同名文件而哈希不同时抛 ArchiveConflict，这时还没有写任何文件。
    """
    root = Path(root)
    archive_dir = root / ARCHIVE_DIRNAME
    compose_dirname = compose_archive_dirname(root)
    planned = [
        (
            root / PREVIOUS_PRODUCTS_DIRNAME / name,
            archive_dir / compose_dirname / name,
        )
        for name in PREVIOUS_PRODUCTS
    ]
    manifest_source = root / MANIFEST_NAME
    manifest = _read_json(manifest_source)
    if manifest is not None and manifest.get("build_id") == ARCHIVED_BUILD_ID:
        planned.append((manifest_source, archive_dir / MANIFEST_NAME))
    combinations = root / "model-combinations.json"
    planned.append((combinations, archive_dir / combinations.name))

    copies: list[_Archived] = []
    kept: list[_Archived] = []
    absent: list[Path] = []
    conflicts: list[str] = []
    for source, target in planned:
        if not source.is_file():
            absent.append(source)
            continue
        size = source.stat().st_size
        digest = _sha256(source)
        entry = _Archived(target.relative_to(archive_dir).as_posix(), source, target, size, digest)
        if target.exists() and not target.is_file():
            conflicts.append(f"{target} exists and is not a regular file")
        elif target.is_file():
            archived = _sha256(target)
            if archived == digest:
                kept.append(entry)
                continue
            conflicts.append(f"{source}: sha256 {digest}\n{target}: sha256 {archived}")
        copies.append(entry)
    if conflicts:
        raise ArchiveConflict(
            "the archive already holds a file with the same name and a different hash;"
            " nothing was written. Move one of the two files away and run again:\n"
            + "\n".join(conflicts)
        )
    return copies, kept, absent


def _describe(path: Path) -> str:
    stat = path.stat()
    date = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d")
    return f"   {path.name}  {stat.st_size:,} 字节  sha256 {_sha256(path)}  修改日期 {date}"


def archive_readme(root: Path) -> str:
    """归档目录里 README.txt 的内容：按目录里实际有的文件写三组，每组带 Build ID。"""
    root = Path(root)
    archive_dir = root / ARCHIVE_DIRNAME
    compose_dirname = compose_archive_dirname(root)
    compose_build_id = compose_dirname[len(PREVIOUS_COMPOSE_DIRNAME_PREFIX) :]
    compose_dir = archive_dir / compose_dirname
    archived_manifest = _read_json(archive_dir / MANIFEST_NAME) or {}
    archived_report = _read_json(compose_dir / "report.json") or {}
    lines = [
        "Z8 ModFusion 发布产物存档：r32 底座时期的 05.01.p1",
        "",
        "本目录由 scripts/build_release_patch.py 的归档步骤生成，",
        "只在本地保留：build/ 在 .gitignore 里。目录里有三组文件。",
        f"第 1 组和第 3 组的 Build ID 是 {ARCHIVED_BUILD_ID}，第 2 组是 {compose_build_id}。",
        "",
        f"1. 升级包 Z_8_AIO_0501p1.bin，Build ID {ARCHIVED_BUILD_ID}",
        "   归档步骤之前它就在顶层。归档步骤不写它，也不改它。",
    ]
    top = archive_dir / "Z_8_AIO_0501p1.bin"
    recorded = archived_manifest.get("output", {}).get("sha256")
    if top.is_file():
        lines.append(_describe(top))
        if not isinstance(recorded, str):
            lines.append("   第 3 组里没有记录它的清单，这里不比对。")
        elif recorded == _sha256(top):
            lines.append("   它的 sha256 等于第 3 组清单里 output.sha256 记录的那一包。")
        else:
            lines.append("   它的 sha256 不等于第 3 组清单里 output.sha256 记录的那一包。")
    else:
        lines.append("   本目录里没有这个文件。")
    lines += [
        "",
        f"2. r32 底座的合成产物，Build ID {compose_build_id}，在 {compose_dirname}/ 里",
        "   build/aio/ 的四个文件，compose() 的输出，不写模型。它与第 1 组的升级包同名，",
        "   内容不同：这一组没有写入模型，也不是发布过的那一包。",
    ]
    if isinstance(archived_report.get("build_id"), str):
        lines.append(f"   report.json 记的 build_id 是 {archived_report['build_id']}。")
    for name in PREVIOUS_PRODUCTS:
        path = compose_dir / name
        lines.append(_describe(path) if path.is_file() else f"   {name}  本目录里没有这个文件")
    lines += [
        "",
        f"3. 入库的发布记录，Build ID {ARCHIVED_BUILD_ID}",
        "   release-manifest.json 是重写之前的版本，model-combinations.json 是从 git 删除",
        "   之前的版本（1920 个模型组合的预置哈希表）。",
    ]
    for name in PREVIOUS_RECORDS:
        path = archive_dir / name
        lines.append(_describe(path) if path.is_file() else f"   {name}  本目录里没有这个文件")
    lines += ["", "区分新旧文件看 Build ID 和 SHA-256：文件名与上一冻结相同（设计 RA14）。", ""]
    return "\n".join(lines)


def archive_previous(root: Path) -> dict:
    """归档步骤：先核对全部目标位置，再复制，最后写 README.txt。

    返回 {"archive_dir", "copied", "already_archived", "absent"}。copied 和
    already_archived 是归档目录里的相对路径，absent 是缺失的源文件。
    """
    copies, kept, absent = plan_archive(root)
    archive_dir = Path(root) / ARCHIVE_DIRNAME
    for entry in copies:
        entry.target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(entry.source, entry.target)
        if _sha256(entry.target) != entry.sha256:
            raise RuntimeError(f"archive copy diverged from its source: {entry.source}")
    readme = archive_dir / ARCHIVE_README
    # 这次复制了文件，或者归档目录里有已经在的文件（README 可能缺了或旧了），都重写 README。
    if copies or kept or readme.is_file():
        text = archive_readme(root)
        if not readme.is_file() or readme.read_text(encoding="utf-8") != text:
            readme.write_text(text, encoding="utf-8")
    return {
        "archive_dir": archive_dir,
        "copied": [entry.name for entry in copies],
        "already_archived": [entry.name for entry in kept],
        "absent": absent,
    }


def independent_unpack(packet: bytes, main: bytes, version: str) -> list[tuple[str, int, int]]:
    """S11：用 nikon-fw-key-tool 解封升级包，返回模块表 [(名称, 起点, 长度), ...]。

    fallback.validate_independently 解密新包，用 validate_firmware 核对模块目录、各模块的
    CRC 和包 CRC，并核对新包的 5 个模块：MAIN 模块的名称等于本版本的模块名，其余 4 个
    与原厂包逐字节相同。这里再解一次，核对解出的 MAIN 模块等于 main 加 2 字节 CRC16 尾。
    任何一项不成立都抛 ValueError 或 RuntimeError。
    """
    key_json = fixtures.ensure_key()
    stock_dec = fixtures.ensure_stock_dec().read_bytes()
    modules = fallback.validate_independently(packet, stock_dec, key_json, version)
    tool = fallback._load_key_tool()
    t1, t2, t3 = tool.load_key(key_json)
    body = memoryview(tool.decrypt(packet, t1, t2, t3))[tool.HDR :]
    name, start, length = modules[fallback.MAIN_MODULE]
    expected = main + binascii.crc_hqx(main, 0).to_bytes(2, "big")
    if bytes(body[start : start + length]) != expected:
        raise RuntimeError(
            f"module {fallback.MAIN_MODULE} ({name}) unpacked with nikon-fw-key-tool differs"
            " from the composed MAIN plus its CRC16 trailer"
        )
    return modules


def release_manifest(
    *,
    version: str,
    build_id: int,
    base_build_id: int,
    previous: dict,
    patch_filename: str,
    patch_blob: bytes,
    records: int,
    data_bytes: int,
    card_models_filename: str,
    card_models_blob: bytes,
    card_assets_path: Path,
    card_assets_rel: Path,
    main: bytes,
    main_sha256: str,
    package: bytes,
    package_sha256: str,
    output_filename: str,
    stock_package_size: int,
) -> dict:
    """v4 清单（没有组合表一段）。原厂包和 stock MAIN 两段沿用上一版清单，其余按本次结果写。"""
    card_assets_blob = Path(card_assets_path).read_bytes()
    card_assets_files = len(card_assets.load_manifest(card_assets_path)["files"])
    return {
        "schema": MANIFEST_SCHEMA,
        "firmware_version": version,
        "build_id": f"0x{build_id:08X}",
        "base_build_id": f"0x{base_build_id:08X}",
        "notes": NOTES_TEMPLATE.format(
            version=version,
            commit=z8ext_nfp.Z8EXT_COMMIT[:7],
            build_id=f"0x{build_id:08X}",
            package_sha256=package_sha256,
        ),
        "patch": {
            "filename": patch_filename,
            "size": len(patch_blob),
            "sha256": hashlib.sha256(patch_blob).hexdigest(),
            "records": records,
            "data_bytes": data_bytes,
            "role": "预编译基础补丁：对原厂 MAIN 的 copy/data 修改记录（固件不含对焦优化模型，≥16 字节原厂子串一律编码为复制指令，不携带原厂固件内容）",
            "source": "本仓库 Release 资产（开发侧用 scripts/build_release_patch.py 从合成产物生成，套件默认附带）",
        },
        "card_models": {
            "filename": card_models_filename,
            "size": len(card_models_blob),
            "sha256": hashlib.sha256(card_models_blob).hexdigest(),
            "schema": card_assets.CARD_MODELS_SCHEMA,
            "owned_names": list(card_assets.OWNED_NAMES),
            "role": (
                f"卡上模型文件清单：存储卡 FWEXT 目录里的 {len(card_assets.OWNED_NAMES)} 个固定文件名、"
                "每个类别的可选版本和默认选择、每个模型文件的大小和 SHA-256。固件不内置模型，模型由卡上文件提供"
            ),
            "source": "由 rules/card-assets.json 和模型目录（z8aio.catalog）生成，随命令行套件（套件根目录）和图形界面数据目录分发",
        },
        "card_assets": {
            "filename": card_assets_rel.as_posix(),
            "size": len(card_assets_blob),
            "sha256": hashlib.sha256(card_assets_blob).hexdigest(),
            "schema": card_assets.MANIFEST_SCHEMA,
            "role": (
                f"卡上资源清单：card-assets/ 下 {card_assets_files} 个源文件的路径、"
                "大小、SHA-256 和来源。源文件只在本地保留，不入库"
            ),
            "source": "rules/card-assets.json（已入库），按本地 card-assets/ 目录的磁盘事实生成（设计 D15、D28）",
        },
        "stock_package": previous["stock_package"],
        "stock_main": previous["stock_main"],
        "base_main": {
            "size": len(main),
            "sha256": main_sha256,
            "role": "基础补丁应用后的合成 MAIN（z8-extended 底座加本项目叠加层，不含对焦优化模型）",
        },
        "target_main": {
            "size": len(main),
            "sha256": main_sha256,
            "role": "最终 MAIN，与 base_main 相同：模型由存储卡上的文件提供，固件不写模型",
        },
        "output": {
            "filename": output_filename,
            "size": len(package),
            "sha256": package_sha256,
            "role": f"生成的 Nikon Z8 升级包（变长容器，比原厂包多 {len(package) - stock_package_size} 字节）",
            "source": "由本工具从上述输入生成并校验",
        },
        "references": previous.get(
            "references",
            {
                "development": "DEVELOPMENT.md",
                "assets": "docs/release-assets.md",
                "verification": "docs/manual-verification.md",
            },
        ),
    }


def write_outputs(root: Path, out: Path | None = None) -> dict:
    """归档之后的全部输出：合成、补丁、card-models.json、独立验包、清单。返回写出的清单。"""
    root = Path(root)
    previous = _read_json(root / MANIFEST_NAME)
    if previous is None:
        raise RuntimeError(f"cannot read {root / MANIFEST_NAME}: expected the previous manifest")
    missing = [key for key in ("stock_package", "stock_main", "patch", "output") if key not in previous]
    if missing:
        raise RuntimeError(f"{root / MANIFEST_NAME}: missing sections {missing}")
    version = DEFAULT_VERSION
    patch_filename = previous["patch"].get("filename", PATCH_FILENAME)
    output_filename = previous["output"].get("filename", OUTPUT_FILENAME)
    products_dir = root / PRODUCTS_DIRNAME
    patch_out = Path(out) if out is not None else products_dir / patch_filename
    if patch_filename != PATCH_FILENAME or output_filename != OUTPUT_FILENAME:
        raise RuntimeError(
            f"release file names stay (D6): expected {PATCH_FILENAME} and {OUTPUT_FILENAME},"
            f" the previous manifest names {patch_filename!r} and {output_filename!r}"
        )

    print(f"[1/6] stock inputs ({root})", flush=True)
    stock_main = fixtures.ensure_stock_main().read_bytes()
    stock_main_sha = hashlib.sha256(stock_main).hexdigest()
    if stock_main_sha != previous["stock_main"].get("sha256"):
        raise RuntimeError(
            f"stock MAIN sha256 {stock_main_sha} != manifest {previous['stock_main'].get('sha256')}"
        )
    stock_package = fixtures.STOCK_PACKAGE.read_bytes()
    stock_package_sha = hashlib.sha256(stock_package).hexdigest()
    if stock_package_sha != previous["stock_package"].get("sha256"):
        raise RuntimeError(
            f"stock package sha256 {stock_package_sha} != manifest"
            f" {previous['stock_package'].get('sha256')}"
        )

    print(f"[2/6] compose() into {products_dir}", flush=True)
    result = compose(out_dir=products_dir, version=version)
    base_build_id = z8ext_base.reproduce_z8ext_base().build_id
    main = result.main.read_bytes()
    main_sha = hashlib.sha256(main).hexdigest()
    if main_sha != result.main_sha256:
        raise RuntimeError("composed MAIN on disk differs from the compose() result")
    package = result.package.read_bytes()
    package_sha = hashlib.sha256(package).hexdigest()
    if package_sha != result.package_sha256:
        raise RuntimeError("composed package on disk differs from the compose() result")
    print(
        f"      build_id=0x{result.build_id:08X} base_build_id=0x{base_build_id:08X}"
        f" main_sha256={main_sha} package_sha256={package_sha}",
        flush=True,
    )

    print(f"[3/6] render_patch -> {patch_out}", flush=True)
    try:
        patch = render_patch(
            stock_main,
            main,
            version=version,
            build_id=base_build_id,
            stock_sha=stock_main_sha,
            target_sha=main_sha,
        )
    except PatchError as exc:
        raise RuntimeError(f"render_patch failed: {exc}") from exc
    patch_blob = serialize_patch(patch)
    records = patch["records"]
    data_bytes = patch["stock_leak_check"]["data_bytes"]
    copy_bytes = sum(r["len"] for r in records if r["op"] == "copy")
    _write_bytes(patch_out, patch_blob)
    print(
        f"      wrote {patch_out} ({len(patch_blob):,} B, sha256"
        f" {hashlib.sha256(patch_blob).hexdigest()})",
        flush=True,
    )
    print(
        f"      {len(records):,} records, data={data_bytes:,} B, copy={copy_bytes:,} B,"
        f" stock leak check (>=16B): {patch['stock_leak_check']}",
        flush=True,
    )

    print("[4/6] card model list", flush=True)
    card_assets_path = root / CARD_ASSETS_REL
    card_manifest = card_assets.load_manifest(card_assets_path)
    verified = card_assets.verify_card_assets(card_manifest, root / card_assets.CARD_ASSETS_DIR)
    card_models_blob = card_assets.render_card_models(card_manifest)
    card_models_out = patch_out.parent / card_assets.CARD_MODELS_FILENAME
    _write_bytes(card_models_out, card_models_blob)
    print(
        f"      verified {verified['files']} card asset files ({verified['bytes']:,} B,"
        f" {verified['unlisted_files']} unlisted); wrote {card_models_out} ({len(card_models_blob):,} B,"
        f" sha256 {hashlib.sha256(card_models_blob).hexdigest()})",
        flush=True,
    )

    print("[5/6] independent unpack with nikon-fw-key-tool (S11)", flush=True)
    modules = independent_unpack(package, main, version)
    for name, start, length in modules:
        print(f"      {name:<18} off=0x{start:08X} len=0x{length:08X}")
    print(f"      {len(modules)} modules: module CRCs and the package CRC verified", flush=True)

    print(f"[6/6] {root / MANIFEST_NAME}", flush=True)
    manifest = release_manifest(
        version=version,
        build_id=result.build_id,
        base_build_id=base_build_id,
        previous=previous,
        patch_filename=patch_filename,
        patch_blob=patch_blob,
        records=len(records),
        data_bytes=data_bytes,
        card_models_filename=card_assets.CARD_MODELS_FILENAME,
        card_models_blob=card_models_blob,
        card_assets_path=card_assets_path,
        card_assets_rel=CARD_ASSETS_REL,
        main=main,
        main_sha256=main_sha,
        package=package,
        package_sha256=package_sha,
        output_filename=output_filename,
        stock_package_size=len(stock_package),
    )
    manifest_blob = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
    _write_bytes(root / MANIFEST_NAME, manifest_blob)
    print(
        f"done: build_id=0x{result.build_id:08X} patch {len(patch_blob)} B,"
        f" records {len(records)}, data_bytes {data_bytes};"
        f" card-models.json {len(card_models_blob)} B",
        flush=True,
    )
    return manifest


def run(root: Path, out: Path | None = None) -> dict:
    """归档在前，写输出在后。ArchiveConflict 和其他错误原样抛出，由 main() 转成退出码。"""
    root = Path(root)
    archived = archive_previous(root)
    print(
        f"[0/6] archive {archived['archive_dir']}: copied {len(archived['copied'])},"
        f" already there {len(archived['already_archived'])}, absent {len(archived['absent'])}",
        flush=True,
    )
    for name in archived["copied"]:
        print(f"      copied {name}")
    for path in archived["absent"]:
        print(f"      absent {path}")
    return write_outputs(root, out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="build_release_patch.py",
        description="生成 Z8 ModFusion 的发布资产：一份固件、一个预编译补丁、卡上模型文件清单",
    )
    parser.add_argument(
        "--root", type=Path, default=ROOT, help="仓库根目录（默认是本脚本所在的仓库）"
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="补丁输出路径（默认 build/aio-z8ext/<清单里的补丁文件名>）；card-models.json 写在同一目录",
    )
    args = parser.parse_args(argv)
    try:
        run(args.root, args.out)
    except ArchiveConflict as exc:
        # 异常消息里已经写了 nothing was written，这里不再重复
        print(f"ERROR: archive conflict: {exc}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
