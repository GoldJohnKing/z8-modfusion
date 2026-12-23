#!/usr/bin/env python3
"""组装图形界面工具的内嵌数据目录，并为 Nuitka 构建准备最小白名单暂存目录。

    python scripts/build_gui_data.py [--repo-root .] [--out build/gui-data]
                                     [--patch build/aio-z8ext/<清单里的补丁文件名>]
    python scripts/build_gui_data.py --repo-root . --data-dir build/gui-data \
                                     --prepare-stage <TEMP>/z8modfusion-gui-build

逐项校验下面的文件，全部通过才写数据目录：
- 发布清单 release-manifest.json 和补丁（大小、SHA-256 与清单相同）；
- 卡上模型文件清单 card-models.json（与清单相同）；
- 卡上资源清单 rules/card-assets.json（与清单的 card_assets 一段相同）和 card-assets/ 下的
  33 个文件（大小、SHA-256 和按魔数分派的文件头校验，card_assets.verify_card_assets，S7）；
- 两份配套工具网页、一个后期 LUT 压缩包和两份使用手册（大小和 SHA-256 与登记表相同）；
  滤镜槽管理工具的网页先把里面的大写 FENESTRA 全部改成 FWEXT 再放进数据目录（设计 D7）；
- 三份内嵌字体（SHA-256）、十七份许可文本和两个界面图标。

数据目录一共 65 个文件（Nuitka 暂存目录的 z8aio_gui_data/ 与它相同）：
- release-manifest.json、Z_8_AIO_0501p1.patch、card-models.json、card-assets.json、
  model-info.json 在根下；
- models/ 是 card-assets/ 的副本：33 个文件，相对路径相同（filmsim/、ipu/、
  neupro_s/、core2_hd/、arm64/）；
- tools/ 是 Nikon-Slot-Manager.html（改写后）、LUT-to-NP3.html 和
  NikonFirmwarePatch-v0.5.2-F-LUT.zip；
- manuals/ 是 Z8-Beginner-Guide.pdf 和 YCXz8-firmware-manual.pdf（ASCII 文件名）；
- fonts/ 三份、licenses/ 十七份，以及 github.svg 和 help.svg。

数据目录里没有存储卡上的目录。程序把选定的模型文件投放到目标文件夹的 FWEXT
（card_assets.place_selection 在临时构建目录里放好，card_io 再同步到目标）。

使用 --prepare-stage 时额外核验数据目录与仓库根目录一致及 refs/z8-card-wav 上游哈希，
按白名单复制到暂存目录并在标准输出打印单行 JSON 元数据。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio import card_assets
from z8aio.release import (
    KIT_CARDWAV_FILES,
    KIT_SRC_MODULES,
    RELEASE_PRODUCTS_DIR,
    check_file_against_spec,
    load_manifest,
    sha256_file,
    verify_cardwav_vendor,
)
from z8aio_gui import (
    APP_AUTHOR,
    APP_FILE_VERSION,
    APP_NAME,
    APP_VERSION,
    EXE_NAME,
    FONT_FILES,
    ICON_FILES,
)
from z8aio_gui import LICENSE_SOURCES as _LICENSE_SOURCES
from z8aio_gui.companion_tools import (
    EMBEDDED_TOOL_PATHS,
    EMBEDDED_TOOL_SPECS,
    CompanionToolSpec,
    staged_rel_path,
)
from z8aio_gui.model_catalog import MODEL_INFO_FILENAME, render_model_info_json

FONT_REL = Path("build/inputs/fonts")
# 卡上资源文件来自 card-assets/（本地目录，不入 Git），相对路径取自清单。
ASSETS_REL = card_assets.CARD_ASSETS_DIRNAME
# 数据目录里的名字与冻结布局一致（z8aio.card_assets）：清单在根下，33 个文件在 models/ 下。
CARD_MANIFEST_NAME = card_assets.DATA_MANIFEST_NAME
MODELS_DIRNAME = card_assets.DATA_ASSETS_DIRNAME
# 上游 be5invis/Sarasa-Gothic v1.0.44（SarasaUiSC-TTF-1.0.44.7z）和
# microsoft/cascadia-code v2407.24 的字体哈希。
FONT_EXPECTED = {
    "SarasaUiSC-Regular.ttf": "d353d39e948f6f826a9db6cf86ee93a68c435fc7133c33fbf29ff9d0e2edd2c0",
    "SarasaUiSC-Bold.ttf": "c147f2e5b512ea864b3b011e2e97c35d38e084c5800a48428340327bbd7f55fc",
    "CascadiaMono-Regular.ttf": "06520d032ec274fa5040b22c6f4a1d829081b24ba40b2da56dae89bf10c7b481",
}
FONT_HINTS = {
    "SarasaUiSC-Regular.ttf": "请从 SarasaUiSC-TTF-1.0.44.7z 提取后放入 build/inputs/fonts",
    "SarasaUiSC-Bold.ttf": "请从 SarasaUiSC-TTF-1.0.44.7z 提取后放入 build/inputs/fonts",
    "CascadiaMono-Regular.ttf": "请从 microsoft/cascadia-code v2407.24 的 ttf/static/CascadiaMono-Regular.ttf 复制到 build/inputs/fonts",
}
# Nuitka 暂存目录里 src/z8aio 的文件：用户侧套件的模块，加上图形界面用到的模型目录
# 和它的清单模块。
GUI_SRC_MODULES = (*KIT_SRC_MODULES, "catalog.py", "card_assets.py")
# 十七份许可文本的来源与暂存名，与 resources.py 共用 z8aio_gui 里的同一份清单。
LICENSE_SOURCES = dict(_LICENSE_SOURCES)

# 滤镜槽管理工具（设计 D7）：源文件是子模块 refs/nikon-slot-manager（c4753af）的网页，固件的
# 卡上目录从 FENESTRA 改名为 FWEXT，所以放进数据目录之前把大写 FENESTRA 全部换成 FWEXT。
# 源文件 507,419 字节，113 处；改写结果 507,080 字节，它的大小和哈希记在
# companion_tools.py 的登记表里（expected_size、expected_sha256）。
SLOT_MANAGER_KEY = "slot_manager"
SLOT_MANAGER_SOURCE_SHA256 = (
    "5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07"
)
SLOT_MANAGER_TOKEN = b"FENESTRA"
SLOT_MANAGER_REPLACEMENT = b"FWEXT"
# 进数据目录之前要改写的内嵌工具，按登记表里的 key。
REWRITTEN_TOOL_KEYS = frozenset({SLOT_MANAGER_KEY})

TOOL_EXPECTED = {
    spec.staged_name: (spec.expected_size, spec.expected_sha256)
    for spec in EMBEDDED_TOOL_SPECS
}


class _EmbeddedTool(NamedTuple):
    spec: CompanionToolSpec
    source: Path  # 仓库里的源文件
    data: bytes | None  # 改写后的内容；None 表示源文件原样复制


def rewrite_slot_manager(src: Path) -> bytes:
    """读入滤镜槽管理工具的网页，把大写 FENESTRA 全部换成 FWEXT，返回结果的字节。

    先核对源文件的 SHA-256（固定在子模块的版本上）。源文件缺失或哈希不同时抛
    RuntimeError，不返回任何内容。Fenestra 和 fenestra（变量名、界面文字的键）不动，
    换名的三处都在 resolveFenestraDir 里，另外两个导入正则和导出的压缩包文件名也换。
    结果只由源文件决定：同一个源文件改写两次得到相同的字节。
    """
    src = Path(src)
    try:
        data = src.read_bytes()
    except FileNotFoundError:
        raise RuntimeError(
            f"滤镜槽管理工具源文件不存在：{src}（请初始化 git 子模块 refs/nikon-slot-manager）"
        ) from None
    found = hashlib.sha256(data).hexdigest()
    if found != SLOT_MANAGER_SOURCE_SHA256:
        raise RuntimeError(
            f"滤镜槽管理工具源文件与期望哈希不符：{src}"
            f"（期望 {SLOT_MANAGER_SOURCE_SHA256}，实际 {found}）"
        )
    return data.replace(SLOT_MANAGER_TOKEN, SLOT_MANAGER_REPLACEMENT)


def _tool_content(src: Path, spec: CompanionToolSpec) -> bytes | None:
    """内嵌文件进数据目录时的内容：要改写的工具返回改写后的字节，其余返回 None（源文件原样复制）。"""
    if spec.key in REWRITTEN_TOOL_KEYS:
        return rewrite_slot_manager(src)
    return None


def _check_tool_against_registry(spec: CompanionToolSpec, size: int, digest: str) -> None:
    """大小和 SHA-256 必须等于登记表里的值（companion_tools.py 的 expected_size 和 expected_sha256）。"""
    expected_size, expected_sha256 = TOOL_EXPECTED[spec.staged_name]
    if size != expected_size:
        raise RuntimeError(f"配套工具文件大小与期望不符：{spec.staged_name}")
    if digest != expected_sha256:
        raise RuntimeError(f"配套工具文件与期望哈希不符：{spec.staged_name}")


def _embedded_tool(src: Path, spec: CompanionToolSpec) -> _EmbeddedTool:
    """核对仓库里的一个内嵌文件，并给出它进数据目录时的内容。"""
    data = _tool_content(src, spec)
    if data is None:
        size = src.stat().st_size
        digest = sha256_file(src)
    else:
        size = len(data)
        digest = hashlib.sha256(data).hexdigest()
    _check_tool_against_registry(spec, size, digest)
    return _EmbeddedTool(spec, src, data)


def _missing_tool_message(src: Path, spec) -> str:
    """配套工具源文件缺失时的报错：写明期望路径，压缩包和手册再给来源地址，网页再给所在子模块。"""
    if spec.url:
        return f"配套工具文件不存在：{src}（请从 {spec.url} 下载后放入该路径）"
    submodule = Path(*Path(spec.source_rel or "").parts[:2])
    return f"配套工具文件不存在：{src}（请初始化 git 子模块 {submodule}）"


def _checked_embedded_tools(repo_root: Path) -> list[_EmbeddedTool]:
    """仓库里的五个内嵌文件（两份网页、一个压缩包、两份使用手册），逐个核对后返回。"""
    embedded: list[_EmbeddedTool] = []
    for spec in EMBEDDED_TOOL_SPECS:
        if spec.source_rel is None or spec.staged_name is None:
            raise RuntimeError(f"配套工具配置缺少文件路径：{spec.key}")
        src = repo_root / spec.source_rel
        if not src.is_file():
            raise RuntimeError(_missing_tool_message(src, spec))
        embedded.append(_embedded_tool(src, spec))
    return embedded


def _card_manifest_source(repo_root: Path, manifest) -> Path:
    """卡上资源清单在仓库里的位置（发布清单的 card_assets 一段记的是仓库内相对路径）。"""
    return repo_root / Path(*PurePosixPath(manifest.card_assets.filename).parts)


def _verified_card_manifest(repo_root: Path, manifest) -> tuple[dict, Path]:
    """卡上资源清单与发布清单记录的大小和 SHA-256 相同，返回 (清单, 仓库里的路径)。"""
    source = _card_manifest_source(repo_root, manifest)
    check_file_against_spec(source, manifest.card_assets, label="card_assets")
    return card_assets.load_manifest(source), source


def build_data(
    repo_root: Path,
    out_dir: Path,
    patch: Path,
    *,
    fonts_dir: Path | None = None,
    card_models: Path | None = None,
    assets_dir: Path | None = None,
) -> Path:
    """校验并组装数据目录，返回 out_dir。assets_dir 是 card-assets/ 的位置（默认仓库里的那一份）。"""
    repo_root = Path(repo_root)
    out_dir = Path(out_dir)
    patch = Path(patch)
    font_src = Path(fonts_dir) if fonts_dir is not None else repo_root / FONT_REL
    asset_src = Path(assets_dir) if assets_dir is not None else repo_root / ASSETS_REL
    manifest = load_manifest(repo_root / "release-manifest.json")
    # 卡上模型文件清单跟补丁放在一起；补丁指到别处时从发布产物目录和仓库根目录找。
    if card_models is not None:
        card_models_src = Path(card_models)
    else:
        candidates = (
            patch.parent / manifest.card_models.filename,
            RELEASE_PRODUCTS_DIR / manifest.card_models.filename,
            repo_root / manifest.card_models.filename,
        )
        card_models_src = next((c for c in candidates if c.is_file()), candidates[0])

    if not patch.is_file():
        raise RuntimeError(f"补丁文件不存在：{patch}")
    if (
        patch.stat().st_size != manifest.patch.size
        or sha256_file(patch) != manifest.patch.sha256
    ):
        raise RuntimeError(f"补丁与清单不符：{patch}")

    check_file_against_spec(card_models_src, manifest.card_models, label="card_models")
    card_manifest, card_manifest_src = _verified_card_manifest(repo_root, manifest)
    # 33 个文件：存在、大小、SHA-256 和按魔数分派的文件头，任何一项不符都停下。
    card_assets.verify_card_assets(card_manifest, asset_src)

    embedded = _checked_embedded_tools(repo_root)

    for name in FONT_FILES:
        src = font_src / name
        if not src.is_file():
            raise RuntimeError(f"内嵌字体不存在：{src}（{FONT_HINTS.get(name, '')}）")
        if sha256_file(src) != FONT_EXPECTED[name]:
            raise RuntimeError(f"内嵌字体与期望哈希不符：{name}")

    for rel in LICENSE_SOURCES:
        if not (repo_root / rel).is_file():
            raise RuntimeError(f"许可文本不存在：{rel}")

    for name in ICON_FILES:
        if not (repo_root / "assets" / name).is_file():
            raise RuntimeError(f"界面图标不存在：assets/{name}")

    if out_dir.exists():
        shutil.rmtree(out_dir)

    out_dir.mkdir(parents=True)
    shutil.copy2(
        repo_root / "release-manifest.json", out_dir / "release-manifest.json"
    )
    shutil.copy2(patch, out_dir / manifest.patch.filename)
    shutil.copy2(card_models_src, out_dir / manifest.card_models.filename)
    shutil.copy2(card_manifest_src, out_dir / CARD_MANIFEST_NAME)
    (out_dir / MODEL_INFO_FILENAME).write_text(
        render_model_info_json(), encoding="utf-8"
    )
    models_dst = out_dir / MODELS_DIRNAME
    for entry in card_manifest["files"]:
        dst = models_dst / entry["path"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(asset_src / entry["path"], dst)
    for tool in embedded:
        dst = out_dir / staged_rel_path(tool.spec)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if tool.data is None:
            shutil.copy2(tool.source, dst)
        else:
            dst.write_bytes(tool.data)
    font_dst = out_dir / "fonts"
    font_dst.mkdir()
    for name in FONT_FILES:
        shutil.copy2(font_src / name, font_dst / name)
    lic_dst = out_dir / "licenses"
    lic_dst.mkdir()
    for rel, staged in LICENSE_SOURCES.items():
        shutil.copy2(repo_root / rel, lic_dst / staged)
    for name in ICON_FILES:
        shutil.copy2(repo_root / "assets" / name, out_dir / name)
    return out_dir


def _replace_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)


def _paths_overlap(a: Path, b: Path) -> bool:
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def prepare_nuitka_stage(
    repo_root: Path, data_dir: Path, stage_dir: Path
) -> dict[str, str]:
    """校验数据目录与上游源码一致性，按白名单准备 Nuitka 暂存目录并返回元数据。

    只清理并重建 stage_dir 内的 src、refs/z8-card-wav、assets、z8aio_gui_data，
    保留构建脚本预先准备好的环境目录（如 tools-src/gui-build）。
    """
    repo_root = Path(repo_root)
    data_dir = Path(data_dir)
    stage_dir = Path(stage_dir)

    repo_resolved = repo_root.resolve()
    stage_resolved = stage_dir.resolve()
    if stage_resolved == repo_resolved:
        raise RuntimeError(f"暂存目录不能与仓库根目录重合：{stage_dir}")

    cardwav_dir = repo_root / "refs" / "z8-card-wav"
    aio_src = repo_root / "src" / "z8aio"
    gui_src = repo_root / "src" / "z8aio_gui"
    app_ico = repo_root / "assets" / "app.ico"

    dst_src = stage_dir / "src"
    dst_cardwav = stage_dir / "refs" / "z8-card-wav"
    dst_assets = stage_dir / "assets"
    dst_data = stage_dir / "z8aio_gui_data"
    managed_targets = (dst_src, dst_cardwav, dst_assets, dst_data)
    protected_sources = tuple(
        src.resolve()
        for src in (
            repo_root / "src",
            aio_src,
            gui_src,
            repo_root / "refs",
            cardwav_dir,
            app_ico.parent,
            data_dir,
        )
    )
    for target in managed_targets:
        target_resolved = target.resolve()
        if repo_resolved.is_relative_to(target_resolved):
            raise RuntimeError(f"暂存目标目录包含仓库根目录：{target}")
        for src_resolved in protected_sources:
            if _paths_overlap(target_resolved, src_resolved):
                raise RuntimeError(
                    f"暂存目标目录与源目录重合或存在包含关系：{target} <-> {src_resolved}"
                )

    repo_manifest_path = repo_root / "release-manifest.json"
    manifest = load_manifest(repo_manifest_path)

    data_manifest_path = data_dir / "release-manifest.json"
    if not data_manifest_path.is_file():
        raise RuntimeError(f"数据目录缺少清单：{data_manifest_path}")
    if data_manifest_path.read_bytes() != repo_manifest_path.read_bytes():
        raise RuntimeError(
            "数据目录清单与仓库根目录不一致，请重新运行 build_gui_data.py："
            f"{data_manifest_path}"
        )

    patch_path = data_dir / manifest.patch.filename
    if not patch_path.is_file():
        raise RuntimeError(f"数据目录缺少补丁：{patch_path}")
    if (
        patch_path.stat().st_size != manifest.patch.size
        or sha256_file(patch_path) != manifest.patch.sha256
    ):
        raise RuntimeError(f"数据目录补丁与清单不符：{patch_path}")

    card_models_path = data_dir / manifest.card_models.filename
    check_file_against_spec(card_models_path, manifest.card_models, label="card_models")

    # 卡上资源：仓库里的清单与发布清单一致，数据目录里的清单与仓库的相同，33 个文件按清单核对。
    card_manifest, card_manifest_repo = _verified_card_manifest(repo_root, manifest)
    card_manifest_data = data_dir / CARD_MANIFEST_NAME
    if not card_manifest_data.is_file():
        raise RuntimeError(f"数据目录缺少卡上资源清单：{card_manifest_data}")
    if card_manifest_data.read_bytes() != card_manifest_repo.read_bytes():
        raise RuntimeError(
            f"数据目录卡上资源清单与仓库不一致，请重新运行 build_gui_data.py：{card_manifest_data}"
        )
    try:
        card_assets.verify_card_assets(card_manifest, data_dir / MODELS_DIRNAME)
    except RuntimeError as exc:
        raise RuntimeError(f"数据目录卡上资源文件与清单不符：{exc}") from exc

    model_info_path = data_dir / MODEL_INFO_FILENAME
    if not model_info_path.is_file():
        raise RuntimeError(f"数据目录缺少模型说明：{model_info_path}")
    if model_info_path.read_bytes() != render_model_info_json().encode("utf-8"):
        raise RuntimeError(f"数据目录模型说明与当前源码不一致：{model_info_path}")

    for spec in EMBEDDED_TOOL_SPECS:
        if spec.source_rel is None or spec.staged_name is None:
            raise RuntimeError(f"配套工具配置缺少文件路径：{spec.key}")
        repo_tool = repo_root / spec.source_rel
        if not repo_tool.is_file():
            raise RuntimeError(_missing_tool_message(repo_tool, spec))
        staged_tool = data_dir / staged_rel_path(spec)
        if not staged_tool.is_file():
            raise RuntimeError(f"数据目录缺少配套工具文件：{staged_tool}")
        _check_tool_against_registry(
            spec, staged_tool.stat().st_size, sha256_file(staged_tool)
        )
        # 再与仓库里的源文件比对该写进去的内容：改写的工具按源文件重新改写后比对
        expected = _tool_content(repo_tool, spec)
        if expected is None:
            expected = repo_tool.read_bytes()
        if staged_tool.read_bytes() != expected:
            raise RuntimeError(
                f"数据目录配套工具文件与仓库源文件不一致：{spec.staged_name}"
            )

    for name in FONT_FILES:
        font_path = data_dir / "fonts" / name
        if not font_path.is_file():
            raise RuntimeError(f"数据目录缺少内嵌字体：{font_path}")
        if sha256_file(font_path) != FONT_EXPECTED[name]:
            raise RuntimeError(f"数据目录内嵌字体与期望哈希不符：{name}")

    for rel, staged in LICENSE_SOURCES.items():
        repo_lic = repo_root / rel
        if not repo_lic.is_file():
            raise RuntimeError(f"许可文本不存在：{rel}")
        staged_lic = data_dir / "licenses" / staged
        if not staged_lic.is_file():
            raise RuntimeError(f"数据目录缺少许可文本：{staged_lic}")
        if staged_lic.read_bytes() != repo_lic.read_bytes():
            raise RuntimeError(f"数据目录许可文本与仓库源文件不一致：{staged}")

    for name in ICON_FILES:
        repo_icon = repo_root / "assets" / name
        if not repo_icon.is_file():
            raise RuntimeError(f"界面图标不存在：assets/{name}")
        staged_icon = data_dir / name
        if not staged_icon.is_file():
            raise RuntimeError(f"数据目录缺少界面图标：{staged_icon}")
        if staged_icon.read_bytes() != repo_icon.read_bytes():
            raise RuntimeError(f"数据目录界面图标与仓库源文件不一致：{name}")

    if not app_ico.is_file():
        raise RuntimeError(f"缺少程序图标：{app_ico}")

    verify_cardwav_vendor(cardwav_dir)

    for name in GUI_SRC_MODULES:
        if not (aio_src / name).is_file():
            raise RuntimeError(f"用户侧模块缺失：src/z8aio/{name}")

    if not gui_src.is_dir():
        raise RuntimeError(f"图形界面源码目录不存在：{gui_src}")
    gui_py_files = sorted(
        p for p in gui_src.iterdir() if p.is_file() and p.suffix == ".py"
    )
    if not gui_py_files:
        raise RuntimeError(f"图形界面源码目录缺少 Python 文件：{gui_src}")

    stage_dir.mkdir(parents=True, exist_ok=True)
    for target in managed_targets:
        _replace_dir(target)

    dst_aio = dst_src / "z8aio"
    dst_aio.mkdir(parents=True)
    for name in GUI_SRC_MODULES:
        shutil.copy2(aio_src / name, dst_aio / name)

    dst_gui = dst_src / "z8aio_gui"
    dst_gui.mkdir(parents=True)
    for py_file in gui_py_files:
        shutil.copy2(py_file, dst_gui / py_file.name)

    for rel in KIT_CARDWAV_FILES:
        dst_file = dst_cardwav / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(cardwav_dir / rel, dst_file)

    dst_assets.mkdir(parents=True)
    shutil.copy2(app_ico, dst_assets / "app.ico")

    # 白名单一共 65 个文件：清单 1 个、补丁 1 个、卡上模型文件清单 1 个、卡上资源清单 1 个、
    # 模型说明 1 个、卡上资源文件 33 个（models/ 下按 card-assets/ 的相对路径）、
    # 配套工具 3 个（两份网页和一个压缩包）、使用手册 2 个、字体 3 个、许可文本 17 个、
    # 图标 2 个。问号说明卡片只显示文字，不打包对比图。
    # 数据目录里没有存储卡上的 FWEXT 目录：程序把选定的模型文件先放进临时构建目录的
    # FWEXT，再同步到用户选择的目标文件夹。
    staged_data_files = (
        Path("release-manifest.json"),
        Path(manifest.patch.filename),
        Path(manifest.card_models.filename),
        Path(CARD_MANIFEST_NAME),
        Path(MODEL_INFO_FILENAME),
        *(Path(MODELS_DIRNAME) / entry["path"] for entry in card_manifest["files"]),
        *EMBEDDED_TOOL_PATHS,
        *(Path("fonts") / name for name in FONT_FILES),
        *(Path("licenses") / staged for staged in LICENSE_SOURCES.values()),
        *(Path(name) for name in ICON_FILES),
    )
    for rel in staged_data_files:
        dst_file = dst_data / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(data_dir / rel, dst_file)

    return {
        "app_name": APP_NAME,
        "app_author": APP_AUTHOR,
        "app_version": APP_VERSION,
        "file_version": APP_FILE_VERSION,
        "exe_name": EXE_NAME,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="组装图形界面工具的内嵌数据目录")
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "gui-data")
    parser.add_argument(
        "--patch",
        type=Path,
        default=None,
        help="预编译补丁路径（默认 build/aio-z8ext/<清单里的补丁文件名>）",
    )
    parser.add_argument(
        "--fonts-dir",
        type=Path,
        default=None,
        help="内嵌字体目录（默认 build/inputs/fonts）",
    )
    parser.add_argument(
        "--prepare-stage",
        type=Path,
        default=None,
        help="校验数据目录并按白名单准备 Nuitka 暂存目录，成功时输出单行 JSON 元数据",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="与 --prepare-stage 配合使用的数据目录（默认 <repo-root>/build/gui-data）",
    )
    args = parser.parse_args(argv)
    try:
        if args.prepare_stage is not None:
            data_dir = (
                args.data_dir
                if args.data_dir is not None
                else args.repo_root / "build" / "gui-data"
            )
            meta = prepare_nuitka_stage(args.repo_root, data_dir, args.prepare_stage)
            print(json.dumps(meta))
            return 0
        patch = args.patch
        if patch is None:
            manifest = load_manifest(args.repo_root / "release-manifest.json")
            patch = args.repo_root / "build" / "aio-z8ext" / manifest.patch.filename
        out = build_data(args.repo_root, args.out, patch, fonts_dir=args.fonts_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
