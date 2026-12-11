#!/usr/bin/env python3
"""组装图形界面工具的内嵌数据目录（开发目录与冻结目录布局相同）。

    python scripts/build_gui_data.py [--repo-root .] [--out build/gui-data]
                                     [--patch build/aio/<清单里的补丁文件名>]

逐项校验补丁和六个 FENESTRA 卡文件的 SHA-256，再复制清单、补丁、卡文件、
许可文本和界面图标。任一项缺失或不符就报错，不留输出目录。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.release import load_manifest, sha256_file
from z8aio_gui import FENESTRA_FILES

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
LICENSE_SOURCES = {
    "LICENSE": "LICENSE",
    "refs/z8-card-wav/LICENSE": "z8-card-wav-LICENSE",
    "refs/z8-card-wav/NOTICE.md": "z8-card-wav-NOTICE",
    "refs/fenestra-z8/LICENSE": "fenestra-LICENSE",
    "refs/fenestra-z8/LICENSE-Z8.md": "fenestra-LICENSE-Z8.md",
    "refs/fenestra-z8/NOTICE": "fenestra-NOTICE",
    # 程序用到 Qt 和 PySide6（LGPLv3），随程序带 LGPLv3 和它引用的 GPLv3 正文。
    "assets/LICENSE-LGPL-3.0.txt": "LGPL-3.0.txt",
    "assets/LICENSE-GPL-3.0.txt": "GPL-3.0.txt",
}


def build_data(repo_root: Path, out_dir: Path, patch: Path) -> Path:
    """校验并组装数据目录，返回 out_dir。"""
    repo_root = Path(repo_root)
    out_dir = Path(out_dir)
    patch = Path(patch)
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

    for rel in LICENSE_SOURCES:
        if not (repo_root / rel).is_file():
            raise RuntimeError(f"许可文本不存在：{rel}")

    icons = ("github.svg", "help.svg")
    for name in icons:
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
    lic_dst = out_dir / "licenses"
    lic_dst.mkdir()
    for rel, staged in LICENSE_SOURCES.items():
        shutil.copy2(repo_root / rel, lic_dst / staged)
    for name in icons:
        shutil.copy2(repo_root / "assets" / name, out_dir / name)
    return out_dir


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
    args = parser.parse_args(argv)
    try:
        patch = args.patch
        if patch is None:
            manifest = load_manifest(args.repo_root / "release-manifest.json")
            patch = args.repo_root / "build" / "aio" / manifest.patch.filename
        out = build_data(args.repo_root, args.out, patch)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())