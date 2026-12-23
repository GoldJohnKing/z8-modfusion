"""配套工具注册表、缓存目录解析与安全同步测试（z8aio_gui.companion_tools）。"""

from __future__ import annotations

import ast
import os
import stat
import sys
from pathlib import Path

import pytest

# 这份测试在构建环境里跑，那个环境没有安装仓库本身，所以把 src 加进搜索路径。
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from z8aio.release import sha256_file
from z8aio_gui.companion_tools import (
    COMPANION_TOOLS,
    EMBEDDED_TOOL_FILES,
    EMBEDDED_TOOL_PATHS,
    EMBEDDED_TOOL_SPECS,
    MANUAL_KEYS,
    MANUAL_SECTION_TITLE,
    MANUALS_DIRNAME,
    TOOLS_DIRNAME,
    CompanionToolError,
    CompanionToolSpec,
    default_tools_cache_dir,
    default_tools_cache_root,
    get_tool_spec,
    staged_rel_path,
    sync_tool_file,
)

# 三张原有的内嵌卡片（两份网页和一个压缩包），使用手册的两份 PDF 排在它们之后。
TOOL_KEYS = ("slot_manager", "lut_to_np3", "nfp_f_lut", "chroma_atlas", "shutter_clipper")
# 两份使用手册（设计 D19）：源文件在本地 manuals/ 下，不入 Git，暂存时改用 ASCII 文件名。
MANUALS_DIR = REPO_ROOT / "manuals"
MANUAL_BEGINNER = CompanionToolSpec(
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
)
MANUAL_FULL = CompanionToolSpec(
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
)
needs_manuals = pytest.mark.skipif(
    not MANUALS_DIR.is_dir(),
    reason="manuals/ 只在本地保留，不入 Git",
)

_POSIX_CHMOD_GUARD = pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="POSIX chmod 权限测试需要非 root POSIX 环境",
)
SLOT_MANAGER_LICENSE_SIZE = 1062
SLOT_MANAGER_LICENSE_SHA256 = (
    "e8266762d2086fede045ec781dd827f4d9f0ff7c7cd3e819613a8bb673275518"
)
# 滤镜槽管理工具的源文件（子模块 c4753af）和它的改写结果：数据构建把大写 FENESTRA 换成 FWEXT
# （设计 D7），登记表里记的是改写结果的大小和 SHA-256。
SLOT_MANAGER_SOURCE_REL = "refs/nikon-slot-manager/Nikon-Slot-Manager.html"
SLOT_MANAGER_SOURCE_SHA256 = (
    "5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07"
)
SLOT_MANAGER_REWRITTEN_SIZE = 507080
SLOT_MANAGER_REWRITTEN_SHA256 = (
    "90d8612c9ffdcee3c3c6b8cd9b38b2fa7ade5c035a71805d1e4938c9e49fc53b"
)
# 后期 F LUT 包 v0.5.2（NikonFirmwarePatch v0.5.2 发布的资产）。
NFP_F_LUT_ZIP = "NikonFirmwarePatch-v0.5.2-F-LUT.zip"
NFP_F_LUT_URL = (
    "https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/"
    "v0.5.2/NikonFirmwarePatch-v0.5.2-F-LUT.zip"
)
NFP_F_LUT_SHA256 = (
    "ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53"
)
NFP_F_LUT_SIZE = 1588621


def _tmp_leftovers(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return [entry for entry in directory.iterdir() if entry.name.endswith(".tmp")]


def test_companion_tools_catalog_and_sources_match_expected_hashes():
    assert len(COMPANION_TOOLS) == 7
    assert tuple(spec.key for spec in COMPANION_TOOLS) == (*TOOL_KEYS, *MANUAL_KEYS)
    # 内嵌文件是五张卡片：两份网页、一个压缩包和两份使用手册。在线工具不在其中。
    assert len(EMBEDDED_TOOL_SPECS) == 5
    assert EMBEDDED_TOOL_SPECS == COMPANION_TOOLS[:3] + COMPANION_TOOLS[5:]
    assert tuple(spec.kind for spec in EMBEDDED_TOOL_SPECS) == (
        "html",
        "html",
        "file",
        "file",
        "file",
    )
    assert len(EMBEDDED_TOOL_FILES) == 5
    assert EMBEDDED_TOOL_FILES == (
        "Nikon-Slot-Manager.html",
        "LUT-to-NP3.html",
        NFP_F_LUT_ZIP,
        "Z8-Beginner-Guide.pdf",
        "YCXz8-firmware-manual.pdf",
    )

    assert all(spec.action_label == "打开" for spec in COMPANION_TOOLS)

    slot_spec = get_tool_spec("slot_manager")
    assert slot_spec.kind == "html"
    assert slot_spec.action_label == "打开"
    assert slot_spec.badges == (("离线", "accent"), ("滤镜槽扩展", "neutral"))
    # 扩展功能的目录改名了：说明文字写 FWEXT
    assert "FWEXT" in slot_spec.description
    assert "FENESTRA" not in slot_spec.description

    lut_spec = get_tool_spec("lut_to_np3")
    assert lut_spec.kind == "html"
    assert lut_spec.action_label == "打开"
    assert lut_spec.badges == (("离线", "accent"), ("导出 .NP3", "neutral"))
    # 卡片不带提示行
    assert lut_spec.note == ""

    with pytest.raises(KeyError):
        get_tool_spec("unknown_tool")

    for spec in EMBEDDED_TOOL_SPECS:
        assert spec.source_rel is not None
        assert spec.staged_name is not None
        assert spec.expected_size is not None
        assert spec.expected_sha256 is not None
        if spec.key in MANUAL_KEYS:
            continue  # 使用手册的源文件只在本地，另有测试核对
        if spec.key == "slot_manager":
            continue  # 滤镜槽管理工具登记的是改写结果，下面单独核对
        real_path = REPO_ROOT / spec.source_rel
        assert real_path.is_file(), f"缺少内嵌工具源文件：{real_path}"
        assert real_path.stat().st_size == spec.expected_size
        assert sha256_file(real_path) == spec.expected_sha256
    # 滤镜槽管理工具：源文件的哈希固定在子模块的版本上，登记表记的是改写结果
    slot_source = REPO_ROOT / SLOT_MANAGER_SOURCE_REL
    assert slot_source.is_file(), f"缺少内嵌工具源文件：{slot_source}"
    assert sha256_file(slot_source) == SLOT_MANAGER_SOURCE_SHA256
    assert slot_source.stat().st_size == 507419
    assert slot_spec.expected_size == SLOT_MANAGER_REWRITTEN_SIZE
    assert slot_spec.expected_sha256 == SLOT_MANAGER_REWRITTEN_SHA256
    assert slot_spec.source_rel == SLOT_MANAGER_SOURCE_REL

    license_path = REPO_ROOT / "refs" / "nikon-slot-manager" / "LICENSE"
    assert license_path.is_file()
    assert license_path.stat().st_size == SLOT_MANAGER_LICENSE_SIZE
    assert sha256_file(license_path) == SLOT_MANAGER_LICENSE_SHA256


def test_companion_tools_link_spec_opens_online_tool_without_embedded_file():
    """在线工具只登记网址，不进入内嵌文件清单。"""
    chroma_spec = get_tool_spec("chroma_atlas")
    assert chroma_spec.kind == "link"
    # 卡片不带提示行
    assert chroma_spec.note == ""
    assert chroma_spec.title == "色彩图鉴（Chroma Atlas）"
    assert chroma_spec.url == (
        "https://legend-authentication-phoenix-assess.trycloudflare.com"
    )
    assert chroma_spec.badges == (("在线", "accent"), ("LUT 图鉴", "neutral"))
    assert chroma_spec.source_rel is None
    assert chroma_spec.staged_name is None
    assert chroma_spec not in EMBEDDED_TOOL_SPECS


def test_companion_tools_native_shutter_clipper_spec_is_built_in():
    spec = get_tool_spec("shutter_clipper")
    assert spec.kind == "native"
    assert spec.title == "快门声剪辑工具"
    assert spec.action_label == "打开"
    assert spec.badges == (("内置", "accent"), ("自定义快门声", "neutral"))
    assert "48 kHz" in spec.description and "CUSTOM_SOUND" in spec.description
    assert "视频" in spec.description
    assert "1.5 秒" in spec.note and "MP4" in spec.note
    assert "安装 ffmpeg" not in spec.note
    assert spec.source_rel is None
    assert spec.staged_name is None
    assert spec.expected_size is None
    assert spec.expected_sha256 is None
    assert spec.url is None
    assert spec not in EMBEDDED_TOOL_SPECS


def test_companion_tool_titles_use_the_video_post_name():
    pytest.importorskip("PySide6.QtCore", reason="需要 PySide6（构建环境依赖）")
    from z8aio_gui import help_window as gui_help
    titles = [spec.title for spec in COMPANION_TOOLS]
    assert "视频后期 F LUT 包（NikonFirmwarePatch）" in titles
    assert not any("后期 F LUT" in title and "视频后期 F LUT" not in title for title in titles)
    assert "65 阶视频后期 LUT 压缩包" in get_tool_spec("nfp_f_lut").description
    descriptions = " ".join(entry.description for entry in gui_help.COMPONENTS)
    assert "视频后期 F LUT 包" in descriptions
    assert "另附后期 F LUT 包" not in descriptions


def test_companion_tools_file_spec_is_the_nfp_f_lut_zip():
    """第三张卡片是内嵌压缩包：登记下载地址、期望大小与 SHA-256，不带提示行。"""
    spec = get_tool_spec("nfp_f_lut")
    assert spec == CompanionToolSpec(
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
        source_rel=f"build/inputs/lut/{NFP_F_LUT_ZIP}",
        staged_name=NFP_F_LUT_ZIP,
        expected_size=NFP_F_LUT_SIZE,
        expected_sha256=NFP_F_LUT_SHA256,
        url=NFP_F_LUT_URL,
    )
    assert spec in EMBEDDED_TOOL_SPECS
    assert spec.source_rel is not None
    assert NFP_F_LUT_ZIP in EMBEDDED_TOOL_FILES
    # v0.5.2 的压缩包在本地，与登记的大小和 SHA-256 一致
    zip_path = REPO_ROOT / "build" / "inputs" / "lut" / NFP_F_LUT_ZIP
    assert zip_path.is_file(), f"缺少后期 F LUT 包：{zip_path}（请从 {NFP_F_LUT_URL} 下载）"
    assert zip_path.stat().st_size == NFP_F_LUT_SIZE
    assert sha256_file(zip_path) == NFP_F_LUT_SHA256


def test_embedded_files_are_staged_under_tools_and_manuals():
    """内嵌文件在数据目录里的位置：配套工具在 tools/ 下，两份使用手册在 manuals/ 下，都用自己的暂存名。"""
    assert TOOLS_DIRNAME == "tools"
    assert MANUALS_DIRNAME == "manuals"
    paths = {spec.key: staged_rel_path(spec).as_posix() for spec in EMBEDDED_TOOL_SPECS}
    assert paths == {
        "slot_manager": "tools/Nikon-Slot-Manager.html",
        "lut_to_np3": "tools/LUT-to-NP3.html",
        "nfp_f_lut": f"tools/{NFP_F_LUT_ZIP}",
        "manual_beginner": "manuals/Z8-Beginner-Guide.pdf",
        "manual_full": "manuals/YCXz8-firmware-manual.pdf",
    }
    assert tuple(path.name for path in EMBEDDED_TOOL_PATHS) == EMBEDDED_TOOL_FILES
    for path in EMBEDDED_TOOL_PATHS:
        spec = next(s for s in EMBEDDED_TOOL_SPECS if s.staged_name == path.name)
        assert path.parent.name == (MANUALS_DIRNAME if spec.key in MANUAL_KEYS else TOOLS_DIRNAME)
        assert len(path.parts) == 2


def test_manual_entries_carry_the_recorded_sizes_and_hashes():
    """两份使用手册沿用 F LUT 包的做法：登记源路径、暂存名、大小和 SHA-256，类型是 file。"""
    assert get_tool_spec("manual_beginner") == MANUAL_BEGINNER
    assert get_tool_spec("manual_full") == MANUAL_FULL
    for spec, staged in (
        (MANUAL_BEGINNER, "Z8-Beginner-Guide.pdf"),
        (MANUAL_FULL, "YCXz8-firmware-manual.pdf"),
    ):
        assert spec in COMPANION_TOOLS
        assert spec in EMBEDDED_TOOL_SPECS
        assert staged in EMBEDDED_TOOL_FILES
        assert spec.kind == "file"
        assert spec.staged_name == staged
        assert staged.isascii()  # 数据目录里用 ASCII 文件名
        assert spec.source_rel is not None and spec.source_rel.startswith("manuals/")
        # 说明文字写明作者
        assert "YCX81" in spec.description
        assert spec.note == ""


def test_manual_keys_form_the_manual_section_at_the_end_of_the_page():
    """MANUAL_KEYS 把两份手册归成「使用手册」一组，排在配套工具页的最后。"""
    assert MANUAL_SECTION_TITLE == "使用手册"
    assert MANUAL_KEYS == ("manual_beginner", "manual_full")
    keys = tuple(spec.key for spec in COMPANION_TOOLS)
    assert keys[-len(MANUAL_KEYS):] == MANUAL_KEYS
    assert set(MANUAL_KEYS).isdisjoint(TOOL_KEYS)
    for key in MANUAL_KEYS:
        spec = get_tool_spec(key)
        assert spec.kind == "file"
        assert spec.action_label == "打开"
        assert spec.expected_size is not None and spec.expected_sha256 is not None


@needs_manuals
def test_manual_files_on_disk_match_the_recorded_sizes_and_hashes():
    """本地 manuals/ 下的两份 PDF 与登记的大小和 SHA-256 一致。"""
    for spec in (MANUAL_BEGINNER, MANUAL_FULL):
        path = REPO_ROOT / spec.source_rel
        assert path.is_file(), f"缺少使用手册：{path}"
        assert path.stat().st_size == spec.expected_size
        assert sha256_file(path) == spec.expected_sha256


def _help_window_string_constants() -> list[str]:
    """help_window.py 源码里的全部字符串常量。

    图形界面的帮助窗口模块导入时要 PySide6，这里不导入它，用 ast 读源码。
    相邻的字符串字面量在语法分析时已经合并成一个常量。
    """
    source = (REPO_ROOT / "src" / "z8aio_gui" / "help_window.py").read_text(
        encoding="utf-8"
    )
    return [
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def test_help_window_bird_texts_tie_to_the_catalog_by_ast():
    """帮助窗口里的模型说明与 z8aio.catalog 相连：上游署名的四项（D18）、TRUNK1 与
    E7.5-preview 的对应关系和贴吧地址都取自目录。"""
    from z8aio.catalog import CATEGORIES

    bird = CATEGORIES["744"].variants
    assert "trunk1" in bird
    constants = _help_window_string_constants()
    joined = "\n".join(constants)
    # TRUNK1 的说明取自上游：与贴吧 E7.5-preview 发布的同名文件相同
    assert "TRUNK1" in joined
    assert "E7.5-preview" in joined
    assert "https://tieba.baidu.com/p/11307392932" in joined
    attribution = bird["trunk1"].attribution
    assert attribution is not None and attribution == CATEGORIES["74r"].variants["radar1"].attribution
    for field in ("author", "community", "project", "url"):
        value = getattr(attribution, field)
        assert any(value in text for text in constants), field


def test_default_tools_cache_dir_windows_and_posix(monkeypatch, tmp_path):
    fake_home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    # Windows：有 LOCALAPPDATA
    monkeypatch.setattr(sys, "platform", "win32")
    win_local = tmp_path / "win_local"
    monkeypatch.setenv("LOCALAPPDATA", str(win_local))
    assert default_tools_cache_root() == win_local
    assert default_tools_cache_dir() == win_local / "Z8ModFusion" / "tools"

    # Windows：无 LOCALAPPDATA，回落到 home/AppData/Local
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    assert default_tools_cache_root() == fake_home / "AppData" / "Local"
    assert (
        default_tools_cache_dir()
        == fake_home / "AppData" / "Local" / "Z8ModFusion" / "tools"
    )

    # Linux：有 XDG_CACHE_HOME
    monkeypatch.setattr(sys, "platform", "linux")
    xdg_cache = tmp_path / "xdg_cache"
    monkeypatch.setenv("XDG_CACHE_HOME", str(xdg_cache))
    assert default_tools_cache_root() == xdg_cache
    assert default_tools_cache_dir() == xdg_cache / "Z8ModFusion" / "tools"

    # Linux：无 XDG_CACHE_HOME，回落到 home/.cache
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    assert default_tools_cache_root() == fake_home / ".cache"
    assert default_tools_cache_dir() == fake_home / ".cache" / "Z8ModFusion" / "tools"


def test_sync_tool_file_copies_and_skips_unchanged(tmp_path):
    src = tmp_path / "src" / "Nikon-Slot-Manager.html"
    src.parent.mkdir()
    payload = b"<!doctype html><title>v1</title>"
    src.write_bytes(payload)

    boundary = tmp_path / "cache_root"
    cache_dir = boundary / "Z8ModFusion" / "tools"

    dst = sync_tool_file(
        src, cache_dir, "Nikon-Slot-Manager.html", boundary_root=boundary
    )
    assert dst == cache_dir / "Nikon-Slot-Manager.html"
    assert dst.read_bytes() == payload
    assert _tmp_leftovers(cache_dir) == []

    old_ts = 1_600_000_000.0
    os.utime(dst, (old_ts, old_ts))
    assert dst.stat().st_mtime == pytest.approx(old_ts)

    dst_again = sync_tool_file(
        src, cache_dir, "Nikon-Slot-Manager.html", boundary_root=boundary
    )
    assert dst_again == dst
    assert dst.stat().st_mtime == pytest.approx(old_ts)
    assert _tmp_leftovers(cache_dir) == []


def test_sync_tool_file_replaces_outdated_corrupt_and_readonly_target(
    monkeypatch, tmp_path
):
    src = tmp_path / "src" / "LUT-to-NP3.html"
    src.parent.mkdir()
    new_payload = b"<!doctype html><title>new-version-payload</title>"
    src.write_bytes(new_payload)

    boundary = tmp_path / "cache_root"
    cache_dir = boundary / "Z8ModFusion" / "tools"
    cache_dir.mkdir(parents=True)
    dst = cache_dir / "LUT-to-NP3.html"

    # 先验证同长度篡改内容（只靠大小无法区分，必须走哈希比对替换）
    corrupt_same_size = b"X" * len(new_payload)
    dst.write_bytes(corrupt_same_size)
    out = sync_tool_file(src, cache_dir, "LUT-to-NP3.html", boundary_root=boundary)
    assert out == dst
    assert dst.read_bytes() == new_payload
    assert _tmp_leftovers(cache_dir) == []

    # 再验证旧版且设为只读 0o444 的目标文件：必须显式调用 os.chmod 清除只读属性再替换
    old_payload = b"<!doctype html><title>old</title>"
    dst.write_bytes(old_payload)
    os.chmod(dst, 0o444)

    real_chmod = os.chmod
    chmod_calls: list[tuple[Path, int]] = []

    def spy_chmod(path, mode, *args, **kwargs):
        chmod_calls.append((Path(path), mode))
        return real_chmod(path, mode, *args, **kwargs)

    monkeypatch.setattr(os, "chmod", spy_chmod)

    try:
        out = sync_tool_file(src, cache_dir, "LUT-to-NP3.html", boundary_root=boundary)
    finally:
        if dst.exists():
            real_chmod(dst, 0o644)

    assert out == dst
    assert dst.read_bytes() == new_payload
    assert any(
        called_path == dst and bool(mode & stat.S_IWRITE)
        for called_path, mode in chmod_calls
    ), f"预期对只读目标调用 os.chmod 清除只读位，实际调用记录：{chmod_calls}"
    assert _tmp_leftovers(cache_dir) == []


def test_sync_tool_file_rejects_reparse_links_within_boundary_only(
    monkeypatch, tmp_path
):
    src = tmp_path / "src" / "tool.html"
    src.parent.mkdir()
    src.write_bytes(b"<html>fresh</html>")

    # 1) dst_path 为符号链接时拒绝覆盖，且不改动链接目标
    boundary1 = tmp_path / "case_dst_symlink"
    cache1 = boundary1 / "Z8ModFusion" / "tools"
    cache1.mkdir(parents=True)
    external_target = tmp_path / "outside.txt"
    external_target.write_bytes(b"do-not-touch")
    (cache1 / "tool.html").symlink_to(external_target)

    with pytest.raises(CompanionToolError):
        sync_tool_file(src, cache1, "tool.html", boundary_root=boundary1)
    assert external_target.read_bytes() == b"do-not-touch"

    # 2) cache_dir 为符号链接时拒绝写入
    boundary2 = tmp_path / "case_cache_symlink"
    (boundary2 / "Z8ModFusion").mkdir(parents=True)
    real_dir2 = tmp_path / "real_dir2"
    real_dir2.mkdir()
    cache2 = boundary2 / "Z8ModFusion" / "tools"
    cache2.symlink_to(real_dir2)

    with pytest.raises(CompanionToolError):
        sync_tool_file(src, cache2, "tool.html", boundary_root=boundary2)
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, cache2, "tool.html")
    assert not (real_dir2 / "tool.html").exists()

    # 3) 中间自有层级 boundary_root / "Z8ModFusion" 为符号链接时拒绝写入
    boundary3 = tmp_path / "case_mid_symlink"
    boundary3.mkdir()
    real_mid3 = tmp_path / "real_mid3"
    real_mid3.mkdir()
    (boundary3 / "Z8ModFusion").symlink_to(real_mid3)
    cache3 = boundary3 / "Z8ModFusion" / "tools"

    with pytest.raises(CompanionToolError):
        sync_tool_file(src, cache3, "tool.html", boundary_root=boundary3)
    assert not (real_mid3 / "tools").exists()

    # 4) cache_dir 模拟为 NTFS 目录联接（Path.is_junction 返回 True）时拒绝写入
    boundary4 = tmp_path / "case_junction"
    cache4 = boundary4 / "Z8ModFusion" / "tools"
    cache4.mkdir(parents=True)
    orig_is_junction = getattr(Path, "is_junction", lambda self: False)
    monkeypatch.setattr(
        Path,
        "is_junction",
        lambda self: True if self == cache4 else orig_is_junction(self),
    )

    with pytest.raises(CompanionToolError):
        sync_tool_file(src, cache4, "tool.html", boundary_root=boundary4)
    assert not (cache4 / "tool.html").exists()

    # 5) cache_dir 不在 boundary_root 之下（含 .. 越界）时拒绝写入
    boundary5 = tmp_path / "case_outside_boundary"
    outside_cache = tmp_path / "elsewhere" / "tools"
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, outside_cache, "tool.html", boundary_root=boundary5)
    with pytest.raises(CompanionToolError):
        sync_tool_file(
            src,
            boundary5 / ".." / "elsewhere" / "tools",
            "tool.html",
            boundary_root=boundary5,
        )

    # 5b) 边界内 symlink/.. 逃逸路径必须被拒绝，不能通过 normpath 绕过符号链接检查
    boundary5b = tmp_path / "case_symlink_dotdot"
    (boundary5b / "Z8ModFusion").mkdir(parents=True)
    escape_root = tmp_path / "escape_root"
    escape_child = escape_root / "nested"
    escape_child.mkdir(parents=True)
    (boundary5b / "Z8ModFusion" / "sneaky").symlink_to(escape_child)
    sneaky_cache = boundary5b / "Z8ModFusion" / "sneaky" / ".." / "tools"
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, sneaky_cache, "tool.html", boundary_root=boundary5b)
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, sneaky_cache, "tool.html")
    assert not (escape_root / "tools").exists()
    assert not (boundary5b / "Z8ModFusion" / "tools").exists()

    # 6) boundary_root 位于符号链接目录之下，而自有子目录为普通目录时不应误报
    real_parent = tmp_path / "real_parent"
    (real_parent / "base").mkdir(parents=True)
    link_parent = tmp_path / "link_parent"
    link_parent.symlink_to(real_parent)
    boundary6 = link_parent / "base"
    cache6 = boundary6 / "Z8ModFusion" / "tools"

    dst6 = sync_tool_file(src, cache6, "tool.html", boundary_root=boundary6)
    assert dst6 == cache6 / "tool.html"
    assert dst6.read_bytes() == b"<html>fresh</html>"
    # 二次命中跳过路径也不应误报
    assert sync_tool_file(src, cache6, "tool.html", boundary_root=boundary6) == dst6


def test_sync_tool_file_rejects_bad_source_dir_target_and_cleans_tmp_on_replace_error(
    monkeypatch, tmp_path
):
    boundary = tmp_path / "cache_root"
    cache_dir = boundary / "Z8ModFusion" / "tools"

    # 1) 源文件不存在
    with pytest.raises(CompanionToolError):
        sync_tool_file(
            tmp_path / "missing.html", cache_dir, "tool.html", boundary_root=boundary
        )

    # 2) 源路径是目录
    src_dir = tmp_path / "src_dir"
    src_dir.mkdir()
    with pytest.raises(CompanionToolError):
        sync_tool_file(src_dir, cache_dir, "tool.html", boundary_root=boundary)

    src = tmp_path / "ok.html"
    src.write_bytes(b"<html>ok</html>")

    # 3) cache_dir 是普通文件
    file_cache_boundary = tmp_path / "file_cache_root"
    file_cache_boundary.mkdir()
    file_cache = file_cache_boundary / "Z8ModFusion"
    file_cache.write_bytes(b"not-a-dir")
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, file_cache, "tool.html", boundary_root=file_cache_boundary)

    # 4) dst_path 是目录
    dir_target_cache = boundary / "dir_target" / "tools"
    (dir_target_cache / "tool.html").mkdir(parents=True)
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, dir_target_cache, "tool.html", boundary_root=boundary)

    # 5) os.replace 抛 PermissionError 时抛出 CompanionToolError 且不残留 .tmp 文件
    replace_cache = boundary / "replace_err" / "tools"
    replace_cache.mkdir(parents=True)

    def boom_replace(src_tmp, dst_target):
        raise PermissionError("target file locked")

    monkeypatch.setattr(os, "replace", boom_replace)

    with pytest.raises(CompanionToolError, match="target file locked"):
        sync_tool_file(src, replace_cache, "tool.html", boundary_root=boundary)
    assert _tmp_leftovers(replace_cache) == []
    assert not (replace_cache / "tool.html").exists()

    # 6) 非法 staged_name（路径穿越或空名）时拒绝写入
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, replace_cache, "../escape.html", boundary_root=boundary)
    with pytest.raises(CompanionToolError):
        sync_tool_file(src, replace_cache, "", boundary_root=boundary)


@_POSIX_CHMOD_GUARD
def test_sync_tool_file_wraps_permission_error_on_unreadable_dirs(tmp_path):
    src = tmp_path / "src.html"
    src.write_bytes(b"<html>ok</html>")

    # 1) 上级自有目录 Z8ModFusion 无权限（0o000），校验阶段应包装为 CompanionToolError
    boundary1 = tmp_path / "perm_parent"
    mid1 = boundary1 / "Z8ModFusion"
    cache1 = mid1 / "tools"
    cache1.mkdir(parents=True)
    os.chmod(mid1, 0o000)
    try:
        with pytest.raises(CompanionToolError):
            sync_tool_file(src, cache1, "tool.html", boundary_root=boundary1)
    finally:
        os.chmod(mid1, 0o755)

    # 2) 缓存目录 tools 无权限（0o000），校验目标文件阶段应包装为 CompanionToolError
    boundary2 = tmp_path / "perm_tools"
    cache2 = boundary2 / "Z8ModFusion" / "tools"
    cache2.mkdir(parents=True)
    os.chmod(cache2, 0o000)
    try:
        with pytest.raises(CompanionToolError):
            sync_tool_file(src, cache2, "tool.html", boundary_root=boundary2)
        with pytest.raises(CompanionToolError):
            sync_tool_file(src, cache2, "tool.html")
    finally:
        os.chmod(cache2, 0o755)


def test_sync_tool_file_does_not_unlink_preexisting_tmp_on_excl_collision(
    monkeypatch, tmp_path
):
    import z8aio_gui.companion_tools as companion_tools_mod

    src = tmp_path / "src.html"
    src.write_bytes(b"<html>fresh</html>")
    boundary = tmp_path / "cache_root"
    cache_dir = boundary / "Z8ModFusion" / "tools"
    cache_dir.mkdir(parents=True)

    fixed_token = "deadbeef"
    monkeypatch.setattr(companion_tools_mod.secrets, "token_hex", lambda _n=4: fixed_token)

    colliding_tmp = cache_dir / f".tool.html.{os.getpid()}.{fixed_token}.tmp"
    colliding_tmp.write_bytes(b"other-process-tmp")

    with pytest.raises(CompanionToolError):
        sync_tool_file(src, cache_dir, "tool.html", boundary_root=boundary)

    assert colliding_tmp.is_file()
    assert colliding_tmp.read_bytes() == b"other-process-tmp"
