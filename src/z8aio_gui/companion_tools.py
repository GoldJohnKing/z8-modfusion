"""配套工具注册表、本机缓存目录解析与安全原子同步。

本模块仅依赖 Python 标准库与 z8aio.release.sha256_file，不依赖 Qt，
供构建脚本 scripts/build_gui_data.py、资源装载器 z8aio_gui.resources
以及图形界面主窗口共用。注册表里的七项是五个配套工具和两份使用手册
（MANUAL_KEYS，设计 D19）。

内嵌文件在数据目录里分两处：配套工具在 tools/ 下，使用手册在 manuals/ 下，
每个文件用自己的暂存名（staged_rel_path()）。expected_size 和 expected_sha256
是数据目录里那个文件的大小和 SHA-256，冻结程序的自检按它们严格核对。
滤镜槽管理工具例外：数据构建先把源文件里的大写 FENESTRA 改成 FWEXT（设计 D7），
这里登记的是改写结果的大小和哈希，源文件的哈希记在 scripts/build_gui_data.py。
"""

from __future__ import annotations

import os
import secrets
import shutil
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from z8aio.release import sha256_file

APP_CACHE_DIR_NAME = "Z8ModFusion"
TOOLS_CACHE_SUBDIR = "tools"


class CompanionToolError(RuntimeError):
    """配套工具校验或缓存同步失败。"""


@dataclass(frozen=True)
class CompanionToolSpec:
    """单个配套工具的元数据与分发校验信息。"""

    key: str
    title: str
    kind: Literal["html", "file", "link", "native"]
    badges: tuple[tuple[str, str], ...]
    description: str
    note: str
    action_label: str
    source_rel: str | None = None
    staged_name: str | None = None
    expected_size: int | None = None
    expected_sha256: str | None = None
    url: str | None = None


COMPANION_TOOLS: tuple[CompanionToolSpec, ...] = (
    CompanionToolSpec(
        key="slot_manager",
        title="滤镜槽管理（Nikon Slot Manager）",
        kind="html",
        badges=(("离线", "accent"), ("滤镜槽扩展", "neutral")),
        description=(
            "直接读写存储卡 FWEXT 目录中的 C-10 到 C-64 扩展优化校准槽，"
            "内置 39 套胶片预设，支持批量导入 .NP3 与 .cube。"
        ),
        note="直写存储卡建议使用 Edge 或 Chrome，Firefox 下自动转为导出 ZIP。",
        action_label="打开",
        source_rel="refs/nikon-slot-manager/Nikon-Slot-Manager.html",
        staged_name="Nikon-Slot-Manager.html",
        # 改写结果的值（源文件 507,419 字节，SHA-256 5101b1be…bf07，113 处 FENESTRA 换成
        # FWEXT 后少 339 字节）。不是源文件的值。
        expected_size=507080,
        expected_sha256=(
            "90d8612c9ffdcee3c3c6b8cd9b38b2fa7ade5c035a71805d1e4938c9e49fc53b"
        ),
    ),
    CompanionToolSpec(
        key="lut_to_np3",
        title="LUT 转 NP3 工具（LUT → NP3）",
        kind="html",
        badges=(("离线", "accent"), ("导出 .NP3", "neutral")),
        description=(
            "将 .cube 3D LUT 转换为尼康云创 .NP3 配方，"
            "支持照片与 RAW 实时效果对比、双 LUT 混调和机内参数微调。"
        ),
        note="",
        action_label="打开",
        source_rel="refs/lut-to-np3/LUT-to-NP3.html",
        staged_name="LUT-to-NP3.html",
        expected_size=11938038,
        expected_sha256=(
            "09366200cd875f633b4f447ce10196eb3838c644c093adef179a53723c74822b"
        ),
    ),
    CompanionToolSpec(
        key="nfp_f_lut",
        title="视频后期 F LUT 包（NikonFirmwarePatch）",
        kind="file",
        badges=(("离线", "accent"), ("Log3G10 调色", "neutral")),
        description=(
            "NikonFirmwarePatch 发布的 65 阶视频后期 LUT 压缩包，内含 .cube 文件和使用说明。"
            "它给未带 F 映射的 Log3G10 素材在后期补上饱和度映射，"
            "输入和输出都是 RWG／Log3G10，之后还要接显示变换。"
        ),
        note="",
        action_label="打开",
        source_rel="build/inputs/lut/NikonFirmwarePatch-v0.5.2-F-LUT.zip",
        staged_name="NikonFirmwarePatch-v0.5.2-F-LUT.zip",
        expected_size=1588621,
        expected_sha256=(
            "ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53"
        ),
        url=(
            "https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/"
            "v0.5.2/NikonFirmwarePatch-v0.5.2-F-LUT.zip"
        ),
    ),
    CompanionToolSpec(
        key="chroma_atlas",
        title="色彩图鉴（Chroma Atlas）",
        kind="link",
        badges=(("在线", "accent"), ("LUT 图鉴", "neutral")),
        description=(
            "收录 905 款照片 LUT，每款配一张专属实拍样片。"
            "可以用自己的照片对照风格，收藏后一次打包下载，提供 .CUBE 与 .NP3 两种格式。"
        ),
        note="",
        action_label="打开",
        url="https://legend-authentication-phoenix-assess.trycloudflare.com",
    ),
    CompanionToolSpec(
        key="shutter_clipper",
        title="快门声剪辑工具",
        kind="native",
        badges=(("内置", "accent"), ("自定义快门声", "neutral")),
        description=(
            "裁剪音频或从视频提取音轨，添加淡入淡出并统一音量，按 z8-card-wav 要求"
            "转码为 48 kHz 立体声 16-bit PCM WAV，导出到程序目录的 CUSTOM_SOUND 文件夹。"
        ),
        note=(
            "支持拖放或打开 WAV、MP3、FLAC、M4A 等音频和 MP4、MOV、MKV 等视频，"
            "裁剪范围最长 1.5 秒；已内置 FFmpeg。"
        ),
        action_label="打开",
    ),
    # 使用手册（设计 D19）：z8-extended 作者的两份 PDF。源文件在本地 manuals/ 下，
    # 不入 Git；数据构建核对大小和 SHA-256 后改用 ASCII 文件名放进数据目录。
    CompanionToolSpec(
        key="manual_beginner",
        title="入门指南（初级用户）",
        kind="file",
        badges=(("离线", "accent"), ("PDF · 初级用户", "neutral")),
        description=(
            "z8-extended 作者 YCX81 编写的入门指南，面向初级用户，"
            "讲本固件的安装步骤和常用功能。"
        ),
        note="",
        action_label="打开",
        source_rel="manuals/Z8-Beginner-Guide.pdf",
        staged_name="Z8-Beginner-Guide.pdf",
        expected_size=4214057,
        expected_sha256="76ead8275089f133a7580dd66807313757d48e49f6be1134d7dbb137ddf67d11",
        url="https://github.com/YCX81/z8-extended",
    ),
    CompanionToolSpec(
        key="manual_full",
        title="固件功能及使用说明（详细）",
        kind="file",
        badges=(("离线", "accent"), ("PDF · 详细", "neutral")),
        description=(
            "z8-extended 作者 YCX81 编写的固件功能及使用说明，"
            "逐项说明固件的扩展功能和用法。"
        ),
        note="",
        action_label="打开",
        source_rel="manuals/YCXz8固件功能及使用说明.pdf",
        staged_name="YCXz8-firmware-manual.pdf",
        expected_size=4900649,
        expected_sha256="2b67bd3260a509f6804daef07522968ddb2b03fa12b5df18f79ab59de695aa9e",
        url="https://github.com/YCX81/z8-extended",
    ),
)

# 配套工具页上「使用手册」一组的条目，排在页面最后。打开方式和 F LUT 包相同：
# 释放到工具缓存目录后交给系统默认程序。
MANUAL_SECTION_TITLE = "使用手册"
MANUAL_KEYS: tuple[str, ...] = ("manual_beginner", "manual_full")

# 内嵌文件的两种类型：网页、压缩包和 PDF 都先同步到缓存目录，再交给系统默认程序打开。
EMBEDDED_TOOL_KINDS = ("html", "file")

EMBEDDED_TOOL_SPECS: tuple[CompanionToolSpec, ...] = tuple(
    spec for spec in COMPANION_TOOLS if spec.kind in EMBEDDED_TOOL_KINDS
)
EMBEDDED_TOOL_FILES: tuple[str, ...] = tuple(
    spec.staged_name for spec in EMBEDDED_TOOL_SPECS if spec.staged_name is not None
)

# 数据目录里放内嵌文件的两个子目录：配套工具在 tools/ 下，使用手册在 manuals/ 下。
TOOLS_DIRNAME = "tools"
MANUALS_DIRNAME = "manuals"


def staged_rel_path(spec: CompanionToolSpec) -> Path:
    """内嵌文件在数据目录里的相对路径：manuals/<暂存名> 或 tools/<暂存名>。

    spec 必须是内嵌文件（staged_name 不为空），否则抛 ValueError。
    构建脚本、资源装载器、打包自检和主窗口打开文件时都按这里的位置找。
    """
    if spec.staged_name is None:
        raise ValueError(f"companion tool {spec.key!r} has no staged file")
    directory = MANUALS_DIRNAME if spec.key in MANUAL_KEYS else TOOLS_DIRNAME
    return Path(directory) / spec.staged_name


EMBEDDED_TOOL_PATHS: tuple[Path, ...] = tuple(
    staged_rel_path(spec) for spec in EMBEDDED_TOOL_SPECS
)

_TOOLS_BY_KEY: dict[str, CompanionToolSpec] = {
    spec.key: spec for spec in COMPANION_TOOLS
}


def get_tool_spec(key: str) -> CompanionToolSpec:
    """按唯一标识返回配套工具配置，不存在时抛出 KeyError。"""
    return _TOOLS_BY_KEY[key]


def default_tools_cache_root() -> Path:
    """返回应用缓存根目录所在的系统基准路径。"""
    if sys.platform == "win32":
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            return Path(local_app_data)
        return Path.home() / "AppData" / "Local"
    xdg_cache = os.environ.get("XDG_CACHE_HOME", "").strip()
    if xdg_cache:
        return Path(xdg_cache)
    return Path.home() / ".cache"


def default_tools_cache_dir() -> Path:
    """返回配套工具文件的默认本机缓存目录。"""
    return default_tools_cache_root() / APP_CACHE_DIR_NAME / TOOLS_CACHE_SUBDIR


def _is_reparse_link(path: Path) -> bool:
    """判断路径是否为符号链接或 NTFS 目录联接。"""
    try:
        if path.is_symlink():
            return True
        return bool(getattr(path, "is_junction", lambda: False)())
    except OSError as exc:
        raise CompanionToolError(f"无法检查路径属性：{path}（{exc}）") from exc


def _lstat_or_none(path: Path, label: str) -> os.stat_result | None:
    """读取路径自身元数据（不跟随符号链接），不存在时返回 None。"""
    try:
        return path.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CompanionToolError(f"无法访问{label}：{path}（{exc}）") from exc


def _check_cache_dir_node(node: Path) -> None:
    """检查单个缓存目录层级节点，禁止符号链接、目录联接与普通文件占位。"""
    if _is_reparse_link(node):
        raise CompanionToolError(
            f"缓存目录层级包含符号链接或目录联接，已拒绝写入：{node}"
        )
    node_stat = _lstat_or_none(node, "缓存目录")
    if node_stat is None:
        return
    if stat.S_ISLNK(node_stat.st_mode):
        raise CompanionToolError(f"缓存目录层级包含符号链接，已拒绝写入：{node}")
    if not stat.S_ISDIR(node_stat.st_mode):
        raise CompanionToolError(f"缓存目录路径已被普通文件占用，无法创建目录：{node}")


def _validate_cache_dir(cache_dir: Path, boundary_root: Path | None) -> None:
    """按基准目录边界校验缓存目录及其应用自有层级节点。"""
    if ".." in cache_dir.parts:
        raise CompanionToolError(
            f"缓存目录路径包含上级目录引用，已拒绝写入：{cache_dir}"
        )
    if boundary_root is not None:
        base = Path(boundary_root)
        if ".." in base.parts:
            raise CompanionToolError(
                f"基准目录路径包含上级目录引用，已拒绝写入：{boundary_root}"
            )
        try:
            rel = cache_dir.relative_to(base)
        except ValueError as exc:
            raise CompanionToolError(
                f"缓存目录不在允许的基准目录之下：{cache_dir}"
            ) from exc
        if rel.parts:
            current = base
            for part in rel.parts:
                current = current / part
                _check_cache_dir_node(current)
        else:
            try:
                base_stat = cache_dir.stat()
            except FileNotFoundError:
                pass
            except OSError as exc:
                raise CompanionToolError(
                    f"无法访问缓存目录：{cache_dir}（{exc}）"
                ) from exc
            else:
                if not stat.S_ISDIR(base_stat.st_mode):
                    raise CompanionToolError(
                        f"缓存目录路径已被普通文件占用，无法创建目录：{cache_dir}"
                    )
    else:
        _check_cache_dir_node(cache_dir)


def _validate_dst_path(dst_path: Path) -> os.stat_result | None:
    """校验目标缓存文件路径不是符号链接、目录联接、目录或特殊文件。"""
    if _is_reparse_link(dst_path):
        raise CompanionToolError(
            f"目标缓存文件是符号链接或目录联接，已拒绝覆盖：{dst_path}"
        )
    dst_lstat = _lstat_or_none(dst_path, "目标缓存文件")
    if dst_lstat is None:
        return None
    if stat.S_ISLNK(dst_lstat.st_mode):
        raise CompanionToolError(f"目标缓存文件是符号链接，已拒绝覆盖：{dst_path}")
    if stat.S_ISDIR(dst_lstat.st_mode):
        raise CompanionToolError(f"目标缓存路径是目录，无法覆盖为文件：{dst_path}")
    if not stat.S_ISREG(dst_lstat.st_mode):
        raise CompanionToolError(f"目标缓存路径不是普通文件，无法覆盖：{dst_path}")
    return dst_lstat


def sync_tool_file(
    src_path: Path,
    cache_dir: Path,
    staged_name: str,
    *,
    boundary_root: Path | None = None,
) -> Path:
    """将内嵌工具文件按 SHA-256 原子同步到本机缓存目录并返回目标路径。"""
    if (
        not staged_name
        or staged_name in (".", "..")
        or "/" in staged_name
        or "\\" in staged_name
        or Path(staged_name).name != staged_name
    ):
        raise CompanionToolError(f"工具缓存文件名无效：{staged_name!r}")

    src = Path(src_path)
    cache = Path(cache_dir)

    try:
        src_stat = src.stat()
    except OSError as exc:
        raise CompanionToolError(f"内嵌工具源文件无法访问：{src}（{exc}）") from exc
    if not stat.S_ISREG(src_stat.st_mode):
        raise CompanionToolError(f"内嵌工具源文件不是普通文件：{src}")

    try:
        src_size = src_stat.st_size
        src_sha256 = sha256_file(src)
    except OSError as exc:
        raise CompanionToolError(f"读取内嵌工具源文件失败：{src}（{exc}）") from exc

    _validate_cache_dir(cache, boundary_root)
    dst_path = cache / staged_name
    dst_lstat = _validate_dst_path(dst_path)

    if dst_lstat is not None and dst_lstat.st_size == src_size:
        try:
            if sha256_file(dst_path) == src_sha256:
                return dst_path
        except OSError as exc:
            raise CompanionToolError(
                f"校验现有缓存文件失败：{dst_path}（{exc}）"
            ) from exc

    try:
        cache.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CompanionToolError(f"创建工具缓存目录失败：{cache}（{exc}）") from exc

    _validate_cache_dir(cache, boundary_root)
    _validate_dst_path(dst_path)

    tmp_path = cache / f".{staged_name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    tmp_created = False
    replaced = False
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = os.open(tmp_path, flags, 0o644)
        tmp_created = True
        try:
            dst_handle = os.fdopen(fd, "wb")
        except BaseException:
            os.close(fd)
            raise
        with dst_handle, open(src, "rb") as src_handle:
            shutil.copyfileobj(src_handle, dst_handle, length=1 << 20)

        tmp_sha256 = sha256_file(tmp_path)
        if tmp_sha256 != src_sha256:
            raise CompanionToolError(
                f"同步工具文件后校验不一致，已放弃写入：{dst_path}"
            )

        dst_lstat = _validate_dst_path(dst_path)
        if dst_lstat is not None and not (dst_lstat.st_mode & stat.S_IWRITE):
            os.chmod(dst_path, stat.S_IWRITE | stat.S_IREAD)

        os.replace(tmp_path, dst_path)
        replaced = True
        return dst_path
    except CompanionToolError:
        raise
    except OSError as exc:
        raise CompanionToolError(f"写入工具缓存文件失败：{dst_path}（{exc}）") from exc
    finally:
        if tmp_created and not replaced:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
