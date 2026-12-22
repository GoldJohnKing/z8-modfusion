"""内嵌资源定位：开发布局与冻结布局指向同一个数据目录结构。"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from z8aio.release import Manifest, load_manifest

from . import FONT_FILES, ICON_FILES, LICENSE_NAMES
from .companion_tools import EMBEDDED_TOOL_FILES
from .model_catalog import MODEL_FILES, MODEL_INFO_FILENAME

DATA_ENV = "Z8AIO_GUI_DATA"
DATA_DIR_NAME = "z8aio_gui_data"


class ResourceError(RuntimeError):
    """内嵌数据缺失或无法读取。"""


@dataclass(frozen=True)
class Resources:
    root: Path
    manifest: Manifest
    patch: Path
    licenses: dict[str, Path]
    models_dir: Path
    card_models_path: Path  # 发布侧的卡上模型文件清单 card-models.json
    model_info_path: Path
    tools_dir: Path
    fonts: tuple[Path, ...] = ()
    # 卡上资源：清单（rules/card-assets.json 的暂存副本）和 18 个源文件所在的目录。
    # None 表示用 card_assets 模块里的仓库路径（开发布局）。冻结布局的数据目录
    # 带上这两个目录后由 load_resources() 填上。
    card_manifest_path: Path | None = None
    card_assets_dir: Path | None = None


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
    """原始程序所在目录。冻结程序里 sys.argv[0] 是原始 exe，__file__ 不是。

    源码模式下通过 python -m z8aio_gui 运行时，sys.argv[0] 指向 src/z8aio_gui/__main__.py，
    此时回落到仓库根目录，避免在源码包目录里写出 out/。
    """
    raw = argv0 if argv0 is not None else sys.argv[0]
    resolved = Path(raw).resolve()
    if argv0 is None and "__compiled__" not in globals():
        here = Path(__file__).resolve()
        if resolved.is_relative_to(here.parent):
            return here.parents[2]
    return resolved.parent


# 与 z8aio.release._VERSION_RE 同构：清单装载时已校验，这里再拦一次，
# 避免这个公开辅助函数拿到畸形串时静默产出错值（例如 "05" → "5."）。
_FW_VERSION_RE = re.compile(r"\d{2}\.\d{2}\.\w{2}")


def firmware_short_version(version: str) -> str:
    """固件身份串（NN.NN.xx）转对外短版本：05.01.p1 → 5.01。"""
    if _FW_VERSION_RE.fullmatch(version) is None:
        raise ValueError(f"firmware version must be NN.NN.xx: {version!r}")
    return f"{int(version[:2])}.{version[3:5]}"


DEVICE_UNVERIFIED_TEXT = "真机验证状态：尚未完成真机验证"
DEVICE_VERIFIED_TEXT = "真机验证状态：已完成真机验证"


def device_verified_status(device_verified: bool) -> str:
    """把清单里的真机验证状态（device_verified）转成界面上显示的一句话。

    主窗口和帮助窗口共用这一句，两处显示的内容都只由清单决定。
    """
    if not isinstance(device_verified, bool):
        raise TypeError(
            f"device_verified must be bool, got {type(device_verified).__name__}"
        )
    return DEVICE_VERIFIED_TEXT if device_verified else DEVICE_UNVERIFIED_TEXT


def load_resources(root: Path | None = None) -> Resources:
    """加载数据目录并校验必需文件齐全。

    对焦优化模型和 ZF_GRAIN.BIN 放在存储卡的 FWEXT 目录里，由 controller 在生成成功后
    从卡上资源目录投放；数据目录里的模型文件这里照旧检查。
    """
    root = Path(root) if root is not None else data_root()
    manifest_path = root / "release-manifest.json"
    if not manifest_path.is_file():
        raise ResourceError(f"清单文件不存在：{manifest_path}")
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, ValueError) as exc:
        raise ResourceError(f"清单无法读取：{exc}") from exc

    patch = root / manifest.patch.filename
    models_dir = root / "models"
    card_models_path = root / manifest.card_models.filename
    model_info_path = root / MODEL_INFO_FILENAME
    tools_dir = root / "tools"
    licenses = {name: root / "licenses" / name for name in LICENSE_NAMES}
    fonts = tuple(root / "fonts" / name for name in FONT_FILES)
    required = [
        patch,
        card_models_path,
        model_info_path,
        *(models_dir / name for name in MODEL_FILES),
        *(tools_dir / name for name in EMBEDDED_TOOL_FILES),
        *(root / name for name in ICON_FILES),
    ]
    required.extend(licenses.values())
    required.extend(fonts)
    # 冻结程序只能使用数据目录内的精简 FFmpeg，缺失时不能回落到系统 PATH。
    if "__compiled__" in globals():
        required.append(root / "ffmpeg.exe")
    missing = [path for path in required if not path.is_file()]
    if missing:
        raise ResourceError("内嵌数据缺失：" + "、".join(str(p) for p in missing))
    return Resources(
        root=root,
        manifest=manifest,
        patch=patch,
        licenses=licenses,
        models_dir=models_dir,
        card_models_path=card_models_path,
        model_info_path=model_info_path,
        tools_dir=tools_dir,
        fonts=fonts,
    )
