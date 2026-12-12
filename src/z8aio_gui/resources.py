"""内嵌资源定位：开发布局与冻结布局指向同一个数据目录结构。"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from z8aio.release import Manifest, load_manifest

from . import FENESTRA_FILES

DATA_ENV = "Z8AIO_GUI_DATA"
DATA_DIR_NAME = "z8aio_gui_data"

LICENSE_NAMES = (
    "LICENSE",
    "z8-card-wav-LICENSE",
    "z8-card-wav-NOTICE",
    "fenestra-LICENSE",
    "fenestra-LICENSE-Z8.md",
    "fenestra-NOTICE",
    "GPL-3.0.txt",
    "LGPL-3.0.txt",
)


class ResourceError(RuntimeError):
    """内嵌数据缺失或无法读取。"""


@dataclass(frozen=True)
class Resources:
    root: Path
    manifest: Manifest
    patch: Path
    fenestra_dir: Path
    licenses: dict[str, Path]


def data_root() -> Path:
    """数据根目录：环境变量 > 冻结布局 > 开发布局。

    环境变量入口只在源码运行时有效。编译进 exe 的程序只认内嵌的数据目录，
    否则外部改一个环境变量就能换掉清单和补丁，绕过程序自带的冻结哈希。
    """
    compiled = "__compiled__" in globals()
    if not compiled:
        env = os.environ.get(DATA_ENV)
        if env:
            return Path(env)
    here = Path(__file__).resolve()
    frozen = here.parent.parent / DATA_DIR_NAME
    if compiled or frozen.is_dir():
        return frozen
    return here.parents[2] / "build" / "gui-data"


def exe_dir(argv0: str | None = None) -> Path:
    """原始程序所在目录。冻结程序里 sys.argv[0] 是原始 exe，__file__ 不是。"""
    raw = argv0 if argv0 is not None else sys.argv[0]
    return Path(raw).resolve().parent


def load_resources(root: Path | None = None) -> Resources:
    """加载数据目录并校验必需文件齐全。"""
    root = Path(root) if root is not None else data_root()
    manifest_path = root / "release-manifest.json"
    if not manifest_path.is_file():
        raise ResourceError(f"清单文件不存在：{manifest_path}")
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, ValueError) as exc:
        raise ResourceError(f"清单无法读取：{exc}") from exc

    patch = root / manifest.patch.filename
    fenestra_dir = root / "FENESTRA"
    licenses = {name: root / "licenses" / name for name in LICENSE_NAMES}
    required = [patch, *(fenestra_dir / name for name in FENESTRA_FILES)]
    required.extend(licenses.values())
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise ResourceError("内嵌数据缺失：" + "、".join(str(p) for p in missing))
    return Resources(
        root=root,
        manifest=manifest,
        patch=patch,
        fenestra_dir=fenestra_dir,
        licenses=licenses,
    )