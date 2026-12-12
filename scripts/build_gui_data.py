#!/usr/bin/env python3
"""组装图形界面工具的内嵌数据目录，并为 Nuitka 构建准备最小白名单暂存目录。

    python scripts/build_gui_data.py [--repo-root .] [--out build/gui-data]
                                     [--patch build/aio/<清单里的补丁文件名>]
    python scripts/build_gui_data.py --repo-root . --data-dir build/gui-data \
                                     --prepare-stage <TEMP>/z8modfusion-gui-build

逐项校验补丁、六个 FENESTRA 卡文件、两份内嵌字体、十二份许可文本和两个界面图标；
使用 --prepare-stage 时额外核验数据目录与仓库根目录一致及 refs/z8-card-wav 上游哈希，
按白名单复制到暂存目录并在标准输出打印单行 JSON 元数据。
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.release import (
    KIT_CARDWAV_FILES,
    KIT_SRC_MODULES,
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
    FENESTRA_FILES,
    FONT_FILES,
    ICON_FILES,
)
from z8aio_gui import LICENSE_SOURCES as _LICENSE_SOURCES

FENESTRA_REL = Path(
    "refs/fenestra-z8/research/z8-live/nfp-builder/z8livefilmsim/FENESTRA"
)
# 上游 fenestra-z8（提交 fe56c7e）钉住的六个卡文件哈希，
# 与 docs/release-user-guide.md 的表一致。
FENESTRA_EXPECTED = {
    "STARTUP-Z8.0": "2ec2832aba51a344eda779c13c4bbab56dde6ac82e270df276de7990cd477636",
    "filmsim.wlm": "259f58db7f859e808829214675a76a37320e43b0b91706202abfe0eb1dd3817e",
    "livephoto.wlm": "65a92348b4a963641c21e6674f42347646595ee294007e05d2160f670ba855f8",
    "lut.wlm": "596e37ccfd957b595500206dd3a22a278c50210bdfd5d6493ac6c4e65eaecee2",
    "portrait.wlm": "857a234dcafeec087bdcd01d6020f52e8638121e7513ee2b2cc6b78ec52d26b0",
    "slotcard.wlm": "299a90e8706495d2bb47ba2431de980e93cdc9fa84f7c51d992f3b9176bc5d9f",
}
FONT_REL = Path("build/inputs/fonts")
# 上游 be5invis/Sarasa-Gothic v1.0.44（SarasaUiSC-TTF-1.0.44.7z）中的常规与粗体哈希。
FONT_EXPECTED = {
    "SarasaUiSC-Regular.ttf": "d353d39e948f6f826a9db6cf86ee93a68c435fc7133c33fbf29ff9d0e2edd2c0",
    "SarasaUiSC-Bold.ttf": "c147f2e5b512ea864b3b011e2e97c35d38e084c5800a48428340327bbd7f55fc",
}
# 十二份许可文本的来源与暂存名，与 resources.py 共用 z8aio_gui 里的同一份清单。
LICENSE_SOURCES = dict(_LICENSE_SOURCES)


def build_data(
    repo_root: Path,
    out_dir: Path,
    patch: Path,
    *,
    fonts_dir: Path | None = None,
) -> Path:
    """校验并组装数据目录，返回 out_dir。"""
    repo_root = Path(repo_root)
    out_dir = Path(out_dir)
    patch = Path(patch)
    font_src = Path(fonts_dir) if fonts_dir is not None else repo_root / FONT_REL
    manifest = load_manifest(repo_root / "release-manifest.json")

    if out_dir.exists():
        shutil.rmtree(out_dir)

    if not patch.is_file():
        raise RuntimeError(f"补丁文件不存在：{patch}")
    if (
        patch.stat().st_size != manifest.patch.size
        or sha256_file(patch) != manifest.patch.sha256
    ):
        raise RuntimeError(f"补丁与清单不符：{patch}")

    fen_src = repo_root / FENESTRA_REL
    for name in FENESTRA_FILES:
        src = fen_src / name
        if not src.is_file():
            raise RuntimeError(f"卡文件不存在：{src}")
        if sha256_file(src) != FENESTRA_EXPECTED[name]:
            raise RuntimeError(f"卡文件与期望哈希不符：{name}")

    for name in FONT_FILES:
        src = font_src / name
        if not src.is_file():
            raise RuntimeError(
                f"内嵌字体不存在：{src}（请从 SarasaUiSC-TTF-1.0.44.7z 提取后放入 {FONT_REL}）"
            )
        if sha256_file(src) != FONT_EXPECTED[name]:
            raise RuntimeError(f"内嵌字体与期望哈希不符：{name}")

    for rel in LICENSE_SOURCES:
        if not (repo_root / rel).is_file():
            raise RuntimeError(f"许可文本不存在：{rel}")

    for name in ICON_FILES:
        if not (repo_root / "assets" / name).is_file():
            raise RuntimeError(f"界面图标不存在：assets/{name}")

    out_dir.mkdir(parents=True)
    shutil.copy2(
        repo_root / "release-manifest.json", out_dir / "release-manifest.json"
    )
    shutil.copy2(patch, out_dir / manifest.patch.filename)
    fen_dst = out_dir / "FENESTRA"
    fen_dst.mkdir()
    for name in FENESTRA_FILES:
        shutil.copy2(fen_src / name, fen_dst / name)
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

    for name in FENESTRA_FILES:
        card_path = data_dir / "FENESTRA" / name
        if not card_path.is_file():
            raise RuntimeError(f"数据目录缺少卡文件：{card_path}")
        if sha256_file(card_path) != FENESTRA_EXPECTED[name]:
            raise RuntimeError(f"数据目录卡文件与期望哈希不符：{name}")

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

    for name in KIT_SRC_MODULES:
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
    for name in KIT_SRC_MODULES:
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

    staged_data_files = (
        Path("release-manifest.json"),
        Path(manifest.patch.filename),
        *(Path("FENESTRA") / name for name in FENESTRA_FILES),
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
        help="预编译补丁路径（默认 build/aio/<清单里的补丁文件名>）",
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
            patch = args.repo_root / "build" / "aio" / manifest.patch.filename
        out = build_data(args.repo_root, args.out, patch, fonts_dir=args.fonts_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
