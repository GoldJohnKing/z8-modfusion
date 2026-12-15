#!/usr/bin/env python3
"""组装图形界面工具的内嵌数据目录，并为 Nuitka 构建准备最小白名单暂存目录。

    python scripts/build_gui_data.py [--repo-root .] [--out build/gui-data]
                                     [--patch build/aio/<清单里的补丁文件名>]
    python scripts/build_gui_data.py --repo-root . --data-dir build/gui-data \
                                     --prepare-stage <TEMP>/z8modfusion-gui-build

逐项校验补丁、三份内嵌字体、十六份许可文本、两份配套工具网页、一个后期 LUT 压缩包
和两个界面图标；
使用 --prepare-stage 时额外核验数据目录与仓库根目录一致及 refs/z8-card-wav 上游哈希，
按白名单复制到暂存目录并在标准输出打印单行 JSON 元数据。
数据目录不带 FENESTRA 卡文件：V71.7-r31 只要求存储卡上有一个空的 FENESTRA 目录，
这个目录由图形界面程序在生成成功后创建。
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
    load_combinations,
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
from z8aio_gui.companion_tools import EMBEDDED_TOOL_FILES, EMBEDDED_TOOL_SPECS
from z8aio_gui.model_catalog import (
    BENCHMARK_EXPECTED as _BENCHMARK_EXPECTED,
)
from z8aio_gui.model_catalog import (
    BENCHMARK_FILES,
    BENCHMARK_SOURCES,
    MODEL_FILES,
    MODEL_INFO_FILENAME,
    render_model_info_json,
)
from z8aio_gui.model_catalog import (
    MODEL_EXPECTED as _MODEL_EXPECTED,
)

FONT_REL = Path("build/inputs/fonts")
MODELS_REL = Path("refs/expeed7-models/optimized_models/ipu")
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
MODEL_EXPECTED = dict(_MODEL_EXPECTED)
BENCHMARK_EXPECTED = dict(_BENCHMARK_EXPECTED)
TOOL_EXPECTED = {
    spec.staged_name: (spec.expected_size, spec.expected_sha256)
    for spec in EMBEDDED_TOOL_SPECS
}
# 十六份许可文本的来源与暂存名，与 resources.py 共用 z8aio_gui 里的同一份清单。
LICENSE_SOURCES = dict(_LICENSE_SOURCES)


def _missing_tool_message(src: Path, spec) -> str:
    """配套工具源文件缺失时的报错：写明期望路径，压缩包再给下载地址，网页再给所在子模块。"""
    if spec.url:
        return f"配套工具文件不存在：{src}（请从 {spec.url} 下载后放入该路径）"
    submodule = Path(*Path(spec.source_rel or "").parts[:2])
    return f"配套工具文件不存在：{src}（请初始化 git 子模块 {submodule}）"


def build_data(
    repo_root: Path,
    out_dir: Path,
    patch: Path,
    *,
    fonts_dir: Path | None = None,
    combinations: Path | None = None,
    models_dir: Path | None = None,
) -> Path:
    """校验并组装数据目录，返回 out_dir。"""
    repo_root = Path(repo_root)
    out_dir = Path(out_dir)
    patch = Path(patch)
    font_src = Path(fonts_dir) if fonts_dir is not None else repo_root / FONT_REL
    model_src = Path(models_dir) if models_dir is not None else repo_root / MODELS_REL
    manifest = load_manifest(repo_root / "release-manifest.json")
    if combinations is not None:
        combos_src = Path(combinations)
    else:
        candidate = patch.parent / manifest.combinations.filename
        combos_src = (
            candidate
            if candidate.is_file()
            else repo_root / manifest.combinations.filename
        )

    if not patch.is_file():
        raise RuntimeError(f"补丁文件不存在：{patch}")
    if (
        patch.stat().st_size != manifest.patch.size
        or sha256_file(patch) != manifest.patch.sha256
    ):
        raise RuntimeError(f"补丁与清单不符：{patch}")

    load_combinations(combos_src, manifest.combinations)

    for name in MODEL_FILES:
        src = model_src / name
        if not src.is_file():
            raise RuntimeError(f"主体识别模型不存在：{src}")
        if sha256_file(src) != MODEL_EXPECTED[name]:
            raise RuntimeError(f"主体识别模型与期望哈希不符：{name}")

    for rel, staged in BENCHMARK_SOURCES:
        src = repo_root / rel
        if not src.is_file():
            raise RuntimeError(f"评测对比图不存在：{rel}")
        if sha256_file(src) != BENCHMARK_EXPECTED[staged]:
            raise RuntimeError(f"评测对比图与期望哈希不符：{staged}")

    for spec in EMBEDDED_TOOL_SPECS:
        if spec.source_rel is None or spec.staged_name is None:
            raise RuntimeError(f"配套工具配置缺少文件路径：{spec.key}")
        src = repo_root / spec.source_rel
        if not src.is_file():
            raise RuntimeError(_missing_tool_message(src, spec))
        expected_size, expected_sha256 = TOOL_EXPECTED[spec.staged_name]
        if src.stat().st_size != expected_size:
            raise RuntimeError(f"配套工具文件大小与期望不符：{spec.staged_name}")
        if sha256_file(src) != expected_sha256:
            raise RuntimeError(f"配套工具文件与期望哈希不符：{spec.staged_name}")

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
    shutil.copy2(combos_src, out_dir / manifest.combinations.filename)
    (out_dir / MODEL_INFO_FILENAME).write_text(
        render_model_info_json(), encoding="utf-8"
    )
    models_dst = out_dir / "models"
    models_dst.mkdir()
    for name in MODEL_FILES:
        shutil.copy2(model_src / name, models_dst / name)
    bench_dst = out_dir / "benchmarks"
    bench_dst.mkdir()
    for rel, staged in BENCHMARK_SOURCES:
        shutil.copy2(repo_root / rel, bench_dst / staged)
    tools_dst = out_dir / "tools"
    tools_dst.mkdir()
    for spec in EMBEDDED_TOOL_SPECS:
        if spec.source_rel is None or spec.staged_name is None:
            raise RuntimeError(f"配套工具配置缺少文件路径：{spec.key}")
        shutil.copy2(repo_root / spec.source_rel, tools_dst / spec.staged_name)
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

    combos_path = data_dir / manifest.combinations.filename
    load_combinations(combos_path, manifest.combinations)

    model_info_path = data_dir / MODEL_INFO_FILENAME
    if not model_info_path.is_file():
        raise RuntimeError(f"数据目录缺少模型说明：{model_info_path}")
    if model_info_path.read_bytes() != render_model_info_json().encode("utf-8"):
        raise RuntimeError(f"数据目录模型说明与当前源码不一致：{model_info_path}")

    for name in MODEL_FILES:
        model_path = data_dir / "models" / name
        if not model_path.is_file():
            raise RuntimeError(f"数据目录缺少主体识别模型：{model_path}")
        if sha256_file(model_path) != MODEL_EXPECTED[name]:
            raise RuntimeError(f"数据目录主体识别模型与期望哈希不符：{name}")

    for rel, staged in BENCHMARK_SOURCES:
        repo_png = repo_root / rel
        if not repo_png.is_file():
            raise RuntimeError(f"评测对比图不存在：{rel}")
        staged_png = data_dir / "benchmarks" / staged
        if not staged_png.is_file():
            raise RuntimeError(f"数据目录缺少评测对比图：{staged_png}")
        if sha256_file(staged_png) != BENCHMARK_EXPECTED[staged]:
            raise RuntimeError(f"数据目录评测对比图与期望哈希不符：{staged}")
        if staged_png.read_bytes() != repo_png.read_bytes():
            raise RuntimeError(f"数据目录评测对比图与仓库源文件不一致：{staged}")

    for spec in EMBEDDED_TOOL_SPECS:
        if spec.source_rel is None or spec.staged_name is None:
            raise RuntimeError(f"配套工具配置缺少文件路径：{spec.key}")
        repo_tool = repo_root / spec.source_rel
        if not repo_tool.is_file():
            raise RuntimeError(_missing_tool_message(repo_tool, spec))
        staged_tool = data_dir / "tools" / spec.staged_name
        if not staged_tool.is_file():
            raise RuntimeError(f"数据目录缺少配套工具文件：{staged_tool}")
        expected_size, expected_sha256 = TOOL_EXPECTED[spec.staged_name]
        if staged_tool.stat().st_size != expected_size:
            raise RuntimeError(
                f"数据目录配套工具文件大小与期望不符：{spec.staged_name}"
            )
        if sha256_file(staged_tool) != expected_sha256:
            raise RuntimeError(
                f"数据目录配套工具文件与期望哈希不符：{spec.staged_name}"
            )
        if (
            staged_tool.stat().st_size != repo_tool.stat().st_size
            or staged_tool.read_bytes() != repo_tool.read_bytes()
        ):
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

    # 白名单一共 44 个文件：清单 1 个、补丁 1 个、组合映射表 1 个、模型说明 1 个、
    # 优化模型 9 个、评测对比图 7 张、配套工具 3 个（两份网页和一个压缩包）、字体 3 个、
    # 许可文本 16 个、图标 2 个。
    # 不含 FENESTRA 目录：r31 只要求卡上有这个空目录，程序生成成功后自己创建。
    staged_data_files = (
        Path("release-manifest.json"),
        Path(manifest.patch.filename),
        Path(manifest.combinations.filename),
        Path(MODEL_INFO_FILENAME),
        *(Path("models") / name for name in MODEL_FILES),
        *(Path("benchmarks") / name for name in BENCHMARK_FILES),
        *(Path("tools") / name for name in EMBEDDED_TOOL_FILES),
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
