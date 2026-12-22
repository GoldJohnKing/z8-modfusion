"""GUI 数据目录与资源定位测试（scripts/build_gui_data.py、z8aio_gui.resources）。"""

import dataclasses
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

import z8aio_gui
from z8aio.catalog import CATEGORIES
from z8aio.release import (
    KIT_CARDWAV_FILES,
    KIT_SRC_MODULES,
    ReleaseError,
)
from z8aio_gui import APP_AUTHOR, APP_NAME, APP_VERSION, EXE_NAME, model_catalog
from z8aio_gui.companion_tools import EMBEDDED_TOOL_FILES, EMBEDDED_TOOL_SPECS

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "build_gui_data.py"
FONT_NAMES = (
    "SarasaUiSC-Regular.ttf",
    "SarasaUiSC-Bold.ttf",
    "CascadiaMono-Regular.ttf",
)
LICENSE_SOURCES = {
    "LICENSE": "project license",
    "refs/z8-card-wav/LICENSE": "cardwav license",
    "refs/z8-card-wav/NOTICE.md": "cardwav notice",
    "refs/z8-extended/LICENSE": "z8-extended license",
    "refs/z8-extended/NOTICE.md": "z8-extended notice",
    "refs/NikonFirmwarePatch/NOTICE.md": "nfp notice",
    "assets/LICENSE-LGPL-3.0.txt": "lgpl text",
    "assets/LICENSE-GPL-3.0.txt": "gpl text",
    "assets/LICENSE-Octicons-MIT.txt": "octicons mit text",
    "assets/LICENSE-Sarasa-OFL-1.1.txt": "sarasa ofl text",
    "assets/LICENSE-CascadiaMono-OFL-1.1.txt": "cascadia mono ofl text",
    "refs/nikon-slot-manager/LICENSE": "nikon slot manager mit license",
    "assets/FFmpeg-NOTICE.md": "ffmpeg notice",
    "assets/LICENSE-LGPL-2.1.txt": "lgpl 2.1 text",
}
STAGED_LICENSES = [
    "CascadiaMono-OFL-1.1.txt",
    "FFmpeg-NOTICE.md",
    "GPL-3.0.txt",
    "LGPL-2.1.txt",
    "LGPL-3.0.txt",
    "LICENSE",
    "Octicons-MIT.txt",
    "Sarasa-OFL-1.1.txt",
    "nfp-NOTICE.md",
    "nikon-slot-manager-LICENSE",
    "z8-card-wav-LICENSE",
    "z8-card-wav-NOTICE",
    "z8-extended-LICENSE",
    "z8-extended-NOTICE.md",
]


NFP_F_LUT_ZIP = "NikonFirmwarePatch-v0.5.1-F-LUT.zip"
NFP_F_LUT_URL = (
    "https://github.com/XinmiaoZhao/NikonFirmwarePatch/releases/download/"
    "v0.5.1/NikonFirmwarePatch-v0.5.1-F-LUT.zip"
)
NFP_F_LUT_SHA256 = (
    "a88ecb13365f6c16b777d755e80a4ce7e1dcd8ee0de2351329a5afdb005eed92"
)


def _fake_tool_bytes(staged_name: str) -> bytes:
    """配套工具的假内容：网页给一小段 HTML，压缩包给一段带 PK 头的二进制。"""
    if staged_name.endswith(".zip"):
        return b"PK\x03\x04fake zip payload: " + staged_name.encode() + b"\x00\xff"
    return f"<!doctype html><title>{staged_name}</title>".encode()


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def script():
    spec = importlib.util.spec_from_file_location("build_gui_data", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_gui_data"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def resources_mod():
    import z8aio_gui.resources as module

    return module


MODEL_NAMES = tuple(
    var.file
    for key in sorted(CATEGORIES)
    for var in CATEGORIES[key].variants.values()
    if var.file is not None
)
# 每个模型文件在 card-assets/ 下的相对路径，取自模型目录。
MODEL_SOURCE_PATHS = {
    var.file: Path(var.path)
    for key in sorted(CATEGORIES)
    for var in CATEGORIES[key].variants.values()
    if var.file is not None
}


def _fake_repo(tmp_path: Path, *, manifest_patch_sha: str | None = None):
    """假仓库：合法 v4 清单、补丁、卡上模型文件清单、17 个模型文件、5 个内嵌配套工具文件（两份网页、一个压缩包和两份使用手册）、十四份许可文本和两个 SVG 图标。"""
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    patch_bytes = b"fake patch bytes"
    patch = tmp_path / "fake.patch"
    patch.write_bytes(patch_bytes)

    card_models_bytes = json.dumps(
        {"schema": "z8-modfusion-card-models/v1", "owned_names": ["PCNNP744.BIN"]}
    ).encode("utf-8")
    card_models_path = tmp_path / "card-models.json"
    card_models_path.write_bytes(card_models_bytes)

    manifest = {
        "schema": "z8-modfusion-release/v4",
        "firmware_version": "05.01.p1",
        "build_id": "0x35236C7C",
        "base_build_id": "0x12345678",
        "device_verified": False,
        "patch": {
            "filename": "fake.patch",
            "size": len(patch_bytes),
            "sha256": manifest_patch_sha or _sha(patch_bytes),
            "records": 1,
            "data_bytes": 1,
            "role": "precompiled patch",
            "source": "release asset",
        },
        "card_models": {
            "filename": "card-models.json",
            "size": len(card_models_bytes),
            "sha256": _sha(card_models_bytes),
            "role": "card model list",
        },
        "card_assets": {
            "filename": "rules/card-assets.json",
            "size": 4,
            "sha256": "9" * 64,
            "role": "card asset manifest",
        },
        "stock_package": {
            "filename": "Z_8_0311.bin",
            "size": 10,
            "sha256": "a" * 64,
            "role": "official package",
            "source": "user provided",
        },
        "stock_main": {"size": 10, "sha256": "b" * 64},
        "base_main": {"size": 10, "sha256": "e" * 64},
        "target_main": {"size": 10, "sha256": "c" * 64},
        "output": {
            "filename": "Z_8_AIO_0501p1.bin",
            "size": 20,
            "sha256": "d" * 64,
            "role": "generated package",
            "source": "generated by this tool",
        },
    }
    (repo / "release-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for rel, text in LICENSE_SOURCES.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    font_dir = repo / "build" / "inputs" / "fonts"
    font_dir.mkdir(parents=True)
    for name in FONT_NAMES:
        (font_dir / name).write_bytes(f"font {name}".encode())
    for icon in ("github.svg", "help.svg"):
        path = repo / "assets" / icon
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<svg/>", encoding="utf-8")
    models_root = repo / "card-assets"
    for name in MODEL_NAMES:
        target = models_root / MODEL_SOURCE_PATHS[name]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(f"model {name}".encode())
    for spec in EMBEDDED_TOOL_SPECS:
        assert spec.source_rel is not None and spec.staged_name is not None
        path = repo / spec.source_rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_fake_tool_bytes(spec.staged_name))
    return repo, patch


def _fake_stage_repo(tmp_path: Path):
    """带源码、z8-card-wav vendor、app.ico 与开发期额外模块的假仓库。"""
    repo, patch = _fake_repo(tmp_path)
    (repo / "assets" / "app.ico").write_bytes(b"fake ico bytes")

    aio_dir = repo / "src" / "z8aio"
    aio_dir.mkdir(parents=True)
    # 套件的模块，加上图形界面用到的模型目录和它的清单模块（脚本的 GUI_SRC_MODULES）
    for name in (*KIT_SRC_MODULES, "catalog.py", "card_assets.py"):
        (aio_dir / name).write_text(f"# {name}\n", encoding="utf-8")
    # 故意放入开发侧模块与缓存，验证白名单暂存不会带进去
    (aio_dir / "compose.py").write_text("# dev only\n", encoding="utf-8")
    (aio_dir / "audit").mkdir()
    (aio_dir / "audit" / "report.py").write_text("# dev only\n", encoding="utf-8")
    (aio_dir / "__pycache__").mkdir()
    (aio_dir / "__pycache__" / "release.cpython-312.pyc").write_bytes(b"pyc")

    gui_dir = repo / "src" / "z8aio_gui"
    gui_dir.mkdir(parents=True)
    for name in (
        "__init__.py",
        "__main__.py",
        "app.py",
        "companion_tools.py",
        "controller.py",
        "help_window.py",
        "resources.py",
        "theme.py",
        "widgets.py",
    ):
        (gui_dir / name).write_text(f"# {name}\n", encoding="utf-8")
    (gui_dir / "__pycache__").mkdir()
    (gui_dir / "__pycache__" / "app.cpython-312.pyc").write_bytes(b"pyc")

    cw_dir = repo / "refs" / "z8-card-wav"
    upstream_files: dict[str, str] = {}
    for rel in KIT_CARDWAV_FILES:
        if rel == "source-manifest.json":
            continue
        target = cw_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_text(f"# {rel}\n", encoding="utf-8")
        upstream_files[rel] = _sha(target.read_bytes())
    (cw_dir / "source-manifest.json").write_text(
        json.dumps({"files": upstream_files}), encoding="utf-8"
    )
    # 故意放入不在 KIT_CARDWAV_FILES 中的文件与缓存
    (cw_dir / "tools").mkdir()
    (cw_dir / "tools" / "extra.py").write_text("# extra\n", encoding="utf-8")
    (cw_dir / "z8cardwav" / "__pycache__").mkdir(parents=True, exist_ok=True)
    (cw_dir / "z8cardwav" / "__pycache__" / "stack.cpython-312.pyc").write_bytes(b"pyc")

    return repo, patch


def _expected_for(script, monkeypatch):
    monkeypatch.setattr(
        script,
        "FONT_EXPECTED",
        {n: _sha(f"font {n}".encode()) for n in FONT_NAMES},
    )
    if hasattr(script, "MODEL_EXPECTED"):
        monkeypatch.setattr(
            script,
            "MODEL_EXPECTED",
            {n: _sha(f"model {n}".encode()) for n in MODEL_NAMES},
        )
    if hasattr(script, "TOOL_EXPECTED"):
        monkeypatch.setattr(
            script,
            "TOOL_EXPECTED",
            {
                spec.staged_name: (
                    len(_fake_tool_bytes(spec.staged_name)),
                    _sha(_fake_tool_bytes(spec.staged_name)),
                )
                for spec in EMBEDDED_TOOL_SPECS
                if spec.staged_name is not None
            },
        )


# ---------- 数据目录组装 ----------


def test_docs_describe_the_gui_exe():
    """发布说明、README 和用户指南要写到图形界面程序与打包清单。"""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    guide = (REPO_ROOT / "docs" / "release-user-guide.md").read_text(encoding="utf-8")
    assets = (REPO_ROOT / "docs" / "release-assets.md").read_text(encoding="utf-8")
    script_ps1 = (REPO_ROOT / "scripts" / "build_gui_exe.ps1").read_text(
        encoding="utf-8-sig"
    )

    assert EXE_NAME in readme
    assert "docs/analysis/gui-exe-build.md" in readme
    assert "LGPL" in readme and "PySide6" in readme
    assert EXE_NAME in guide and EXE_NAME in assets
    assert "--prepare-stage" in script_ps1
    assert "[switch]$KeepStage" in script_ps1
    assert EXE_NAME not in script_ps1
    assert "--company-name=GoldJohnKing" not in script_ps1
    assert "--product-name=Z8 ModFusion" not in script_ps1
    assert "--file-version=0.0.1.0" not in script_ps1
    assert "--product-version=0.0.1.0" not in script_ps1
    assert "必须改名" not in guide
    assert "只保留这一个" in guide
    assert "LGPL" in assets and "PySide6" in assets

    gui_rows = [
        line for line in assets.splitlines() if line.startswith("| 图形界面程序自带 |")
    ]
    assert len(gui_rows) == 1
    gui_row = gui_rows[0]
    assert "src/z8aio/{__init__,identity,envelope,release}.py" in gui_row
    assert "refs/z8-card-wav" in gui_row
    assert "z8cardwav" in gui_row
    assert "resources/input.json" in gui_row


def test_docs_describe_the_f_lut_package():
    """README、用户指南和资产清单都要写到后期 F LUT 压缩包。"""
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    guide = (REPO_ROOT / "docs" / "release-user-guide.md").read_text(encoding="utf-8")
    assets = (REPO_ROOT / "docs" / "release-assets.md").read_text(encoding="utf-8")

    # README：配套工具那一段写到压缩包内嵌在程序里，用系统默认程序打开
    readme_para = next(
        line
        for line in readme.splitlines()
        if line.startswith("图形界面程序顶部还可以切换到“配套工具”")
    )
    assert "后期 F LUT 包" in readme_para
    assert "内嵌" in readme_para
    assert "系统默认程序" in readme_para

    # 用户指南：配套工具一节有五条，F LUT 包排在色彩图鉴前面，最后是快门声剪辑工具
    tools_block = guide.split("### 配套工具", 1)[1].split("## 六、", 1)[0]
    bullets = [line for line in tools_block.splitlines() if line.startswith("   - ")]
    assert len(bullets) == 5
    assert "滤镜槽管理（Nikon Slot Manager）" in bullets[0]
    assert "LUT 转 NP3 工具（LUT → NP3）" in bullets[1]
    assert "后期 F LUT 包（NikonFirmwarePatch）" in bullets[2]
    assert "65 阶" in bullets[2]
    assert "系统默认程序" in bullets[2]
    assert "解压" in bullets[2]
    assert "色彩图鉴（Chroma Atlas）" in bullets[3]
    assert "快门声剪辑工具" in bullets[4]
    assert "CUSTOM_SOUND" in bullets[4]
    assert "复制" in bullets[4]
    assert "2 ms" in bullets[4]
    assert "选中固件" in tools_block
    assert "2. 点击对应卡片右侧的“打开”按钮：" in tools_block
    assert "点击对应卡片右侧的“打开工具”" not in tools_block
    assert "选中固件" in readme_para

    # 资产清单：图形界面一行列出压缩包、字体和 FFmpeg。文档里的白名单总数（43）还没有
    # 随两个新增鸟类模型改成 45。
    gui_rows = [
        line for line in assets.splitlines() if line.startswith("| 图形界面程序自带 |")
    ]
    assert len(gui_rows) == 1
    assert "tools/NikonFirmwarePatch-v0.5.1-F-LUT.zip" in gui_rows[0]
    assert "数据目录白名单总数为 43 个文件" in gui_rows[0]
    assert "imageio-ffmpeg" not in gui_rows[0].replace("移除 imageio-ffmpeg 封装", "")
    assert "CascadiaMono-Regular.ttf" in gui_rows[0]
    assert "FFmpeg 9.0.2" in gui_rows[0]
    assert "总数为 42 个文件" not in gui_rows[0]
    license_rows = [
        line
        for line in assets.splitlines()
        if line.startswith("|") and "GPL-3.0-only" in line and NFP_F_LUT_ZIP in line
    ]
    assert len(license_rows) == 1
    row = license_rows[0]
    assert "v0.5.1" in row
    assert NFP_F_LUT_SHA256 in row
    assert "原样" in row
    assert "LICENSE" in row and "NOTICE.md" in row

    # 新写的几行用平实的中文：没有分号、破折号和加粗
    for text in (readme_para, bullets[2], "2. 点击对应卡片右侧的按钮：", row):
        assert ";" not in text
        assert "；" not in text
        assert "—" not in text
        assert "**" not in text


def test_build_env_can_compress_the_onefile():
    """Nuitka 的单文件模式没有 zstandard 就不压缩，产物会大一倍多。"""
    pyproject = (REPO_ROOT / "tools-src" / "gui-build" / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    lock = (REPO_ROOT / "tools-src" / "gui-build" / "uv.lock").read_text(encoding="utf-8")

    assert "nuitka[onefile]" in pyproject
    assert 'name = "zstandard"' in lock
    assert "imageio-ffmpeg" not in pyproject
    assert "imageio-ffmpeg" not in lock


def test_bundled_license_texts_are_the_real_ones():
    """程序用到 Qt 和 PySide6（LGPLv3），随程序带的许可里要有 LGPLv3 和 GPLv3 的正文。"""
    lgpl = (REPO_ROOT / "assets" / "LICENSE-LGPL-3.0.txt").read_text(encoding="utf-8")
    gpl = (REPO_ROOT / "assets" / "LICENSE-GPL-3.0.txt").read_text(encoding="utf-8")

    assert lgpl.lstrip().startswith("GNU LESSER GENERAL PUBLIC LICENSE")
    assert "Version 3, 29 June 2007" in lgpl
    assert gpl.lstrip().startswith("GNU GENERAL PUBLIC LICENSE")
    assert "Version 3, 29 June 2007" in gpl
    octicons = (REPO_ROOT / "assets" / "LICENSE-Octicons-MIT.txt").read_text(encoding="utf-8")
    assert "MIT License" in octicons and "GitHub" in octicons
    sarasa = (REPO_ROOT / "assets" / "LICENSE-Sarasa-OFL-1.1.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License" in sarasa and "Belleve Invis" in sarasa
    # 扩展功能的来源是 z8-extended（GPL-3.0-only，YCX81）：许可正文和 NOTICE 都随程序分发
    z8ext_license = (REPO_ROOT / "refs" / "z8-extended" / "LICENSE").read_text(encoding="utf-8")
    assert z8ext_license.lstrip().startswith("GNU GENERAL PUBLIC LICENSE")
    assert "Version 3, 29 June 2007" in z8ext_license
    z8ext_notice = (REPO_ROOT / "refs" / "z8-extended" / "NOTICE.md").read_text(encoding="utf-8")
    assert "GPL-3.0-only" in z8ext_notice and "YCX81" in z8ext_notice
    assert (REPO_ROOT / "refs" / "NikonFirmwarePatch" / "NOTICE.md").is_file()
    slot_lic = (REPO_ROOT / "refs" / "nikon-slot-manager" / "LICENSE").read_text(
        encoding="utf-8"
    )
    assert "MIT License" in slot_lic and "YCX81" in slot_lic
    cascadia_lic = (
        REPO_ROOT / "assets" / "LICENSE-CascadiaMono-OFL-1.1.txt"
    ).read_text(encoding="utf-8")
    assert "SIL Open Font License" in cascadia_lic
    assert "Microsoft" in cascadia_lic and "Cascadia Code" in cascadia_lic
    lgpl21 = (REPO_ROOT / "assets" / "LICENSE-LGPL-2.1.txt").read_text(
        encoding="utf-8"
    )
    assert lgpl21.lstrip().startswith("GNU LESSER GENERAL PUBLIC LICENSE")
    assert "Version 2.1, February 1999" in lgpl21
    ffmpeg_notice = (REPO_ROOT / "assets" / "FFmpeg-NOTICE.md").read_text(
        encoding="utf-8"
    )
    assert "FFmpeg 9.0.2" in ffmpeg_notice
    assert "LGPL-2.1-or-later" in ffmpeg_notice
    assert "8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e" in ffmpeg_notice
    assert "build_ffmpeg_slim.py" in ffmpeg_notice
    assert "LLVM-MinGW 20261202" in ffmpeg_notice
    assert "imageio-ffmpeg" not in ffmpeg_notice
    assert "build/ffmpeg-slim/manifest.json" in ffmpeg_notice


def test_license_manifest_is_single_sourced(script, resources_mod):
    assert len(z8aio_gui.LICENSE_SOURCES) == 14
    assert z8aio_gui.LICENSE_NAMES == tuple(
        staged for _rel, staged in z8aio_gui.LICENSE_SOURCES
    )
    assert resources_mod.LICENSE_NAMES == z8aio_gui.LICENSE_NAMES
    assert dict(z8aio_gui.LICENSE_SOURCES) == script.LICENSE_SOURCES
    assert z8aio_gui.FONT_FILES == FONT_NAMES
    assert z8aio_gui.APP_VERSION == "v1.1.0"
    assert z8aio_gui.APP_FILE_VERSION == "1.1.0.0"
    assert z8aio_gui.EXE_NAME == "z8-modfusion-gui-v1.1.0-win64.exe"
    assert z8aio_gui.ICON_FILES == ("github.svg", "help.svg")
    assert resources_mod.ICON_FILES == z8aio_gui.ICON_FILES
    assert script.ICON_FILES == z8aio_gui.ICON_FILES
    assert resources_mod.EMBEDDED_TOOL_FILES == EMBEDDED_TOOL_FILES
    assert script.EMBEDDED_TOOL_FILES == EMBEDDED_TOOL_FILES
    assert script.TOOL_EXPECTED == {
        spec.staged_name: (spec.expected_size, spec.expected_sha256)
        for spec in EMBEDDED_TOOL_SPECS
    }
    for name in (
        "nfp-NOTICE.md",
        "z8-extended-LICENSE",
        "z8-extended-NOTICE.md",
        "nikon-slot-manager-LICENSE",
        "Octicons-MIT.txt",
        "Sarasa-OFL-1.1.txt",
        "FFmpeg-NOTICE.md",
        "CascadiaMono-OFL-1.1.txt",
        "LGPL-2.1.txt",
    ):
        assert name in z8aio_gui.LICENSE_NAMES


def test_build_data_stages_manifest_patch_and_licenses(tmp_path, script, monkeypatch):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"

    assert script.build_data(repo, out, patch) == out

    assert (out / "release-manifest.json").read_bytes() == (
        repo / "release-manifest.json"
    ).read_bytes()
    assert (out / "fake.patch").read_bytes() == patch.read_bytes()
    # r32 不再需要卡文件：数据目录里不建 FENESTRA 目录
    assert not (out / "FENESTRA").exists()
    assert sorted(p.name for p in (out / "licenses").iterdir()) == STAGED_LICENSES
    assert sorted(p.name for p in (out / "fonts").iterdir()) == sorted(FONT_NAMES)
    assert sorted(p.name for p in (out / "tools").iterdir()) == sorted(EMBEDDED_TOOL_FILES)
    for name in EMBEDDED_TOOL_FILES:
        assert (out / "tools" / name).read_bytes() == _fake_tool_bytes(name)
    # 后期 F LUT 压缩包原样进入数据目录，二进制内容逐字节一致
    assert NFP_F_LUT_ZIP in EMBEDDED_TOOL_FILES
    assert (out / "tools" / NFP_F_LUT_ZIP).read_bytes() == _fake_tool_bytes(NFP_F_LUT_ZIP)
    assert (out / "licenses" / "LICENSE").read_text(encoding="utf-8") == (
        "project license"
    )
    assert (out / "licenses" / "nikon-slot-manager-LICENSE").read_text(
        encoding="utf-8"
    ) == "nikon slot manager mit license"


def test_gui_no_longer_bundles_fenestra_card_files(script, resources_mod):
    """r32 只要求存储卡上有一个空的 FENESTRA 目录，程序不再携带六个卡文件。"""
    assert not hasattr(z8aio_gui, "FENESTRA_FILES")
    assert not hasattr(script, "FENESTRA_FILES")
    assert not hasattr(script, "FENESTRA_REL")
    assert not hasattr(script, "FENESTRA_EXPECTED")
    fields = {field.name for field in dataclasses.fields(resources_mod.Resources)}
    assert "fenestra_dir" not in fields


def test_build_data_rejects_missing_icon(tmp_path, script, monkeypatch):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    (repo / "assets" / "help.svg").unlink()
    out = tmp_path / "data"

    with pytest.raises(RuntimeError, match="help.svg"):
        script.build_data(repo, out, patch)

    assert not out.exists()


def test_build_script_uses_qt_not_tk():
    """构建脚本的 Nuitka 参数跟着界面技术走：带 Qt 的，去掉 Tcl/Tk 的，且只走白名单暂存。"""
    ps1_path = REPO_ROOT / "scripts" / "build_gui_exe.ps1"
    assert ps1_path.read_bytes().startswith(b"\xef\xbb\xbf")
    script = ps1_path.read_text(encoding="utf-8-sig")

    assert "--enable-plugin=pyside6" in script
    assert "--noinclude-dlls=PySide6/opengl32sw" in script
    assert "--include-qt-plugins=" in script
    # Nuitka 的 include-qt-plugins 只会在默认集合上往上加，往下减要靠下面两个参数
    assert "--noinclude-qt-plugins=tls" in script
    assert "--prepare-stage" in script
    assert "[switch]$KeepStage" in script
    assert 'Copy-Item (Join-Path $RepoRoot "src")' not in script
    assert 'Copy-Item (Join-Path $RepoRoot "refs\\z8-card-wav")' not in script
    assert 'Copy-Item (Join-Path $RepoRoot "assets")' not in script
    for plugin in ("qpdf.dll", "qjpeg.dll", "qdirect2d.dll", "qminimal.dll", "qoffscreen.dll"):
        assert plugin in script, plugin
    for leftover in ("tk-inter", "sv_ttk", "sv-ttk", "tkdnd", "tkinterdnd2"):
        assert leftover not in script, leftover


def test_build_data_rejects_patch_mismatch(tmp_path, script, monkeypatch):
    repo, patch = _fake_repo(tmp_path, manifest_patch_sha="0" * 64)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"

    with pytest.raises(RuntimeError, match="补丁"):
        script.build_data(repo, out, patch)

    assert not out.exists()


def test_build_data_keeps_existing_output_when_validation_fails(
    tmp_path, script, monkeypatch
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"

    assert script.build_data(repo, out, patch) == out
    sentinel = out / "sentinel.txt"
    sentinel.write_text("keep-me", encoding="utf-8")

    patch.write_bytes(b"tampered patch bytes")
    with pytest.raises(RuntimeError, match="补丁"):
        script.build_data(repo, out, patch)

    assert out.is_dir()
    assert sentinel.is_file()
    assert sentinel.read_text(encoding="utf-8") == "keep-me"


def test_build_data_rejects_missing_or_mismatched_font(tmp_path, script, monkeypatch):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    script.FONT_EXPECTED["SarasaUiSC-Bold.ttf"] = "0" * 64
    out = tmp_path / "data"

    with pytest.raises(RuntimeError, match="SarasaUiSC-Bold.ttf"):
        script.build_data(repo, out, patch)

    assert not out.exists()

    (repo / "build" / "inputs" / "fonts" / "SarasaUiSC-Regular.ttf").unlink()
    with pytest.raises(RuntimeError, match="SarasaUiSC-Regular.ttf"):
        script.build_data(repo, out, patch)

    assert not out.exists()


# ---------- 资源定位 ----------


def test_load_resources_resolves_patch_from_manifest(tmp_path, script, resources_mod, monkeypatch):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)

    res = resources_mod.load_resources(out)

    assert res.root == out
    assert res.patch == out / "fake.patch"
    assert res.manifest.device_verified is False
    assert res.manifest.patch.filename == "fake.patch"
    assert sorted(res.licenses) == STAGED_LICENSES
    assert all(p.is_file() for p in res.licenses.values())
    assert res.tools_dir == out / "tools"
    for name in EMBEDDED_TOOL_FILES:
        assert (res.tools_dir / name).is_file()
    assert (res.tools_dir / NFP_F_LUT_ZIP).read_bytes() == _fake_tool_bytes(NFP_F_LUT_ZIP)
    assert tuple(p.name for p in res.fonts) == FONT_NAMES
    assert all(p.is_file() for p in res.fonts)


def test_load_resources_reports_missing_file(tmp_path, script, resources_mod, monkeypatch):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)
    (out / "fonts" / "SarasaUiSC-Regular.ttf").unlink()

    with pytest.raises(resources_mod.ResourceError) as excinfo:
        resources_mod.load_resources(out)

    assert "SarasaUiSC-Regular.ttf" in str(excinfo.value)

    (out / "fonts" / "SarasaUiSC-Regular.ttf").write_bytes(b"font")
    (out / "fake.patch").unlink()
    with pytest.raises(resources_mod.ResourceError) as excinfo:
        resources_mod.load_resources(out)

    assert "fake.patch" in str(excinfo.value)


def test_data_root_prefers_env_then_frozen_then_dev(tmp_path, monkeypatch, resources_mod):
    env_dir = tmp_path / "env-data"
    env_dir.mkdir()
    monkeypatch.setenv(resources_mod.DATA_ENV, str(env_dir))
    assert resources_mod.data_root() == env_dir

    monkeypatch.delenv(resources_mod.DATA_ENV)
    dist = tmp_path / "dist"
    (dist / resources_mod.DATA_DIR_NAME).mkdir(parents=True)
    frozen_file = dist / "z8aio_gui" / "resources.py"
    frozen_file.parent.mkdir(parents=True)
    frozen_file.write_text("", encoding="utf-8")
    monkeypatch.setattr(resources_mod, "__file__", str(frozen_file))
    assert resources_mod.data_root() == dist / resources_mod.DATA_DIR_NAME

    monkeypatch.setattr(
        resources_mod, "__file__", str(REPO_ROOT / "src" / "z8aio_gui" / "resources.py")
    )
    assert resources_mod.data_root() == REPO_ROOT / "build" / "gui-data"


def test_exe_dir_uses_argv0(monkeypatch, resources_mod):
    assert (
        resources_mod.exe_dir("/tmp/x/app.exe") == Path("/tmp/x/app.exe").resolve().parent
    )
    monkeypatch.setattr(sys, "argv", ["/tmp/y/app.exe"])
    assert resources_mod.exe_dir() == Path("/tmp/y/app.exe").resolve().parent


def test_help_icon_is_staged_with_the_data():
    svg = (REPO_ROOT / "assets" / "help.svg").read_text(encoding="utf-8")

    assert "<svg" in svg
    assert "help.svg" in z8aio_gui.ICON_FILES
    script = (REPO_ROOT / "scripts" / "build_gui_exe.ps1").read_text(encoding="utf-8-sig")
    assert "--prepare-stage" in script, "构建脚本通过 --prepare-stage 校验数据目录图标"


def test_build_data_stages_svg_icons(tmp_path, script, monkeypatch):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"

    script.build_data(repo, out, patch)

    assert (out / "github.svg").read_text(encoding="utf-8") == "<svg/>"
    assert (out / "help.svg").read_text(encoding="utf-8") == "<svg/>"


def test_load_resources_rejects_missing_svg_icon(
    tmp_path, script, resources_mod, monkeypatch
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)

    (out / "help.svg").unlink()
    with pytest.raises(resources_mod.ResourceError, match="help.svg"):
        resources_mod.load_resources(out)

    (out / "help.svg").write_text("<svg/>", encoding="utf-8")
    (out / "github.svg").unlink()
    with pytest.raises(resources_mod.ResourceError, match="github.svg"):
        resources_mod.load_resources(out)


def test_exe_dir_in_source_mode_avoids_src_package_dir(monkeypatch, resources_mod):
    pkg_main = REPO_ROOT / "src" / "z8aio_gui" / "__main__.py"
    monkeypatch.setattr(sys, "argv", [str(pkg_main)])

    assert resources_mod.exe_dir() == REPO_ROOT
    assert resources_mod.exe_dir(str(pkg_main)) == pkg_main.resolve().parent

    monkeypatch.setitem(resources_mod.__dict__, "__compiled__", object())
    assert resources_mod.exe_dir() == pkg_main.resolve().parent


def test_load_resources_wraps_manifest_oserror_as_resource_error(
    tmp_path, script, resources_mod, monkeypatch
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)

    def unreadable(_path):
        raise PermissionError("permission denied")

    monkeypatch.setattr(resources_mod, "load_manifest", unreadable)

    with pytest.raises(resources_mod.ResourceError, match="无法读取"):
        resources_mod.load_resources(out)


# ---------- Nuitka 白名单暂存与一致性校验 ----------


def test_prepare_nuitka_stage_copies_only_whitelist_and_returns_metadata(
    tmp_path, script, monkeypatch
):
    repo, patch = _fake_stage_repo(tmp_path)
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "data"
    script.build_data(repo, data_dir, patch)

    stage_dir = tmp_path / "stage"
    # 模拟 build_gui_exe.ps1 预先放好的 tools-src/gui-build，暂存不得清空它
    preset_lock = stage_dir / "tools-src" / "gui-build" / "uv.lock"
    preset_lock.parent.mkdir(parents=True)
    preset_lock.write_text("keep-me", encoding="utf-8")
    # 模拟遗留的旧模块，暂存时应清理掉
    stale = stage_dir / "src" / "z8aio" / "stale.py"
    stale.parent.mkdir(parents=True)
    stale.write_text("# stale", encoding="utf-8")

    meta = script.prepare_nuitka_stage(repo, data_dir, stage_dir)

    assert meta == {
        "app_name": APP_NAME,
        "app_author": APP_AUTHOR,
        "app_version": APP_VERSION,
        "file_version": z8aio_gui.APP_FILE_VERSION,
        "exe_name": EXE_NAME,
    }
    assert preset_lock.read_text(encoding="utf-8") == "keep-me"

    staged_aio = sorted(
        p.relative_to(stage_dir / "src" / "z8aio").as_posix()
        for p in (stage_dir / "src" / "z8aio").rglob("*")
        if p.is_file()
    )
    # src/z8aio：套件的模块，加上图形界面用到的模型目录和它的清单模块；没有写模型的模块
    assert staged_aio == sorted(script.GUI_SRC_MODULES)
    assert not (stage_dir / "src" / "z8aio" / "compose.py").exists()
    assert (stage_dir / "src" / "z8aio" / "catalog.py").is_file()
    assert not (stage_dir / "src" / "z8aio" / "models.py").exists()
    assert not (stage_dir / "src" / "z8aio" / "audit").exists()
    assert not stale.exists()

    staged_gui = sorted(
        p.relative_to(stage_dir / "src" / "z8aio_gui").as_posix()
        for p in (stage_dir / "src" / "z8aio_gui").rglob("*")
        if p.is_file()
    )
    assert "help_window.py" in staged_gui
    assert all(name.endswith(".py") for name in staged_gui)
    assert not (stage_dir / "src" / "z8aio_gui" / "__pycache__").exists()

    staged_cw = sorted(
        p.relative_to(stage_dir / "refs" / "z8-card-wav").as_posix()
        for p in (stage_dir / "refs" / "z8-card-wav").rglob("*")
        if p.is_file()
    )
    assert staged_cw == sorted(KIT_CARDWAV_FILES)
    assert not (stage_dir / "refs" / "z8-card-wav" / "tools").exists()

    staged_assets = sorted(p.name for p in (stage_dir / "assets").rglob("*") if p.is_file())
    assert staged_assets == ["app.ico"]
    assert (stage_dir / "z8aio_gui_data" / "release-manifest.json").is_file()
    assert sorted(p.name for p in (stage_dir / "z8aio_gui_data" / "tools").iterdir()) == (
        sorted(EMBEDDED_TOOL_FILES)
    )
    assert sorted(p.name for p in (stage_dir / "z8aio_gui_data" / "licenses").iterdir()) == (
        STAGED_LICENSES
    )
    assert sorted(p.name for p in (stage_dir / "z8aio_gui_data" / "fonts").iterdir()) == sorted(
        FONT_NAMES
    )
    assert sorted(
        p.name for p in (stage_dir / "z8aio_gui_data" / "tools").iterdir()
    ) == sorted(EMBEDDED_TOOL_FILES)


def test_prepare_nuitka_stage_cli_prints_single_line_json(
    tmp_path, script, monkeypatch, capsys
):
    repo, patch = _fake_stage_repo(tmp_path)
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "data"
    script.build_data(repo, data_dir, patch)
    stage_dir = tmp_path / "stage"

    rc = script.main(
        [
            "--repo-root",
            str(repo),
            "--data-dir",
            str(data_dir),
            "--prepare-stage",
            str(stage_dir),
        ]
    )

    assert rc == 0
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert len(lines) == 1
    meta = json.loads(lines[0])
    assert meta["exe_name"] == EXE_NAME
    assert meta["app_name"] == APP_NAME
    assert meta["app_author"] == APP_AUTHOR
    assert meta["app_version"] == APP_VERSION
    assert meta["file_version"] == z8aio_gui.APP_FILE_VERSION


def test_prepare_nuitka_stage_rejects_stale_manifest_or_tampered_cardwav(
    tmp_path, script, monkeypatch
):
    # 1. data_dir/release-manifest.json 与仓库根目录不一致（过期）
    repo, patch = _fake_stage_repo(tmp_path / "case1")
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "case1" / "data"
    script.build_data(repo, data_dir, patch)
    (data_dir / "release-manifest.json").write_text(
        (data_dir / "release-manifest.json").read_text(encoding="utf-8") + "\n",
        encoding="utf-8",
    )
    stage_dir = tmp_path / "case1" / "stage"
    with pytest.raises(RuntimeError, match="清单"):
        script.prepare_nuitka_stage(repo, data_dir, stage_dir)
    assert not stage_dir.exists()

    # 2. refs/z8-card-wav/z8cardwav/stack.py 被篡改
    repo2, patch2 = _fake_stage_repo(tmp_path / "case2")
    _expected_for(script, monkeypatch)
    data_dir2 = tmp_path / "case2" / "data"
    script.build_data(repo2, data_dir2, patch2)
    (repo2 / "refs" / "z8-card-wav" / "z8cardwav" / "stack.py").write_text(
        "# tampered\n", encoding="utf-8"
    )
    stage_dir2 = tmp_path / "case2" / "stage"
    with pytest.raises(ReleaseError, match="stack.py"):
        script.prepare_nuitka_stage(repo2, data_dir2, stage_dir2)
    assert not stage_dir2.exists()


@pytest.mark.parametrize(
    ("mutator", "match"),
    [
        ("patch", "补丁"),
        ("font", "SarasaUiSC-Bold.ttf"),
        ("license", "LICENSE"),
        ("icon", "help.svg"),
        ("app_ico", "app.ico"),
    ],
)
def test_prepare_nuitka_stage_rejects_stale_or_missing_assets(
    tmp_path, script, monkeypatch, mutator, match
):
    repo, patch = _fake_stage_repo(tmp_path)
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "data"
    script.build_data(repo, data_dir, patch)
    stage_dir = tmp_path / "stage"

    if mutator == "patch":
        (data_dir / "fake.patch").write_bytes(b"corrupted patch")
    elif mutator == "font":
        (data_dir / "fonts" / "SarasaUiSC-Bold.ttf").write_bytes(b"tampered font")
    elif mutator == "license":
        (data_dir / "licenses" / "LICENSE").write_text("stale license", encoding="utf-8")
    elif mutator == "icon":
        (data_dir / "help.svg").write_text("<svg>stale</svg>", encoding="utf-8")
    elif mutator == "app_ico":
        (repo / "assets" / "app.ico").unlink()

    with pytest.raises(RuntimeError, match=match):
        script.prepare_nuitka_stage(repo, data_dir, stage_dir)
    assert not stage_dir.exists()


def test_prepare_nuitka_stage_rejects_overlapping_repo_or_source_paths(
    tmp_path, script, monkeypatch
):
    repo, patch = _fake_stage_repo(tmp_path / "normal")
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "normal" / "data"
    script.build_data(repo, data_dir, patch)

    # 1. --prepare-stage .（与仓库根目录重合）不得删除仓库源码和资源
    with pytest.raises(RuntimeError, match="仓库根目录"):
        script.prepare_nuitka_stage(repo, data_dir, repo)
    assert (repo / "src" / "z8aio" / "release.py").is_file()
    assert (repo / "src" / "z8aio_gui" / "app.py").is_file()
    assert (repo / "refs" / "z8-card-wav" / "z8cardwav" / "stack.py").is_file()
    assert (repo / "assets" / "app.ico").is_file()

    # 2. stage_dir 与 data_dir 重合或在其内部
    for bad_stage in (data_dir, data_dir / "sub", repo / "src" / "stage"):
        with pytest.raises(RuntimeError, match="重合|包含"):
            script.prepare_nuitka_stage(repo, data_dir, bad_stage)
    assert (data_dir / "release-manifest.json").is_file()
    assert (repo / "src" / "z8aio" / "release.py").is_file()

    # 3. 待清理目标目录 dst_data 是 data_dir 的祖先目录
    parent_stage = tmp_path / "ancestor_case"
    nested_data = parent_stage / "z8aio_gui_data" / "nested"
    script.build_data(repo, nested_data, patch)
    with pytest.raises(RuntimeError, match="重合|包含"):
        script.prepare_nuitka_stage(repo, nested_data, parent_stage)
    assert (nested_data / "release-manifest.json").is_file()

    # 4. 待清理目标目录 dst_assets 与 repo_root 重合（repo 恰好名为 assets）
    wrapper = tmp_path / "wrapper"
    assets_named_repo = wrapper / "assets"
    repo_src, patch2 = _fake_stage_repo(tmp_path / "src_for_rename")
    _expected_for(script, monkeypatch)
    wrapper.mkdir()
    repo_src.rename(assets_named_repo)
    data_dir2 = tmp_path / "data2"
    script.build_data(assets_named_repo, data_dir2, patch2)
    with pytest.raises(RuntimeError, match="包含仓库根目录|重合"):
        script.prepare_nuitka_stage(assets_named_repo, data_dir2, wrapper)
    assert (assets_named_repo / "release-manifest.json").is_file()
    assert (assets_named_repo / "src" / "z8aio" / "release.py").is_file()

    # 5. 合法子目录（如 repo/build/stage，不与任何源目录或 data_dir 重合）允许暂存
    safe_stage = repo / "build" / "stage"
    _expected_for(script, monkeypatch)
    meta = script.prepare_nuitka_stage(repo, data_dir, safe_stage)
    assert meta["exe_name"] == EXE_NAME


def test_prepare_nuitka_stage_copies_only_whitelisted_data_files(
    tmp_path, script, monkeypatch
):
    repo, patch = _fake_stage_repo(tmp_path)
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "data"
    script.build_data(repo, data_dir, patch)
    assert not (data_dir / "FENESTRA").exists()

    # 在 data_dir 中混入旧补丁、系统缓存、多余卡文件/字体/许可和调试目录。
    # build_data 不再创建 FENESTRA 目录，多余卡文件要先自己建目录才写得进去。
    (data_dir / "Z_8_AIO_old.patch").write_bytes(b"stale patch")
    (data_dir / "Thumbs.db").write_bytes(b"thumb")
    (data_dir / "FENESTRA").mkdir()
    (data_dir / "FENESTRA" / "extra.wlm").write_bytes(b"extra card")
    (data_dir / "fonts" / "extra.ttf").write_bytes(b"extra font")
    (data_dir / "licenses" / "EXTRA.txt").write_text("extra lic", encoding="utf-8")
    (data_dir / "tools" / "extra.html").write_text("<html/>", encoding="utf-8")
    (data_dir / "debug").mkdir()
    (data_dir / "debug" / "notes.txt").write_text("debug", encoding="utf-8")

    stage_dir = tmp_path / "stage"
    script.prepare_nuitka_stage(repo, data_dir, stage_dir)

    staged_data = sorted(
        p.relative_to(stage_dir / "z8aio_gui_data").as_posix()
        for p in (stage_dir / "z8aio_gui_data").rglob("*")
        if p.is_file()
    )
    expected_data = sorted(
        [
            "release-manifest.json",
            "fake.patch",
            "card-models.json",
            "model-info.json",
            *(f"models/{name}" for name in MODEL_NAMES),
            *(f"tools/{name}" for name in EMBEDDED_TOOL_FILES),
            *(f"fonts/{name}" for name in FONT_NAMES),
            *(f"licenses/{name}" for name in STAGED_LICENSES),
            "github.svg",
            "help.svg",
        ]
    )
    # 清单 1、补丁 1、卡上模型文件清单 1、模型说明 1、模型 17、
    # 配套工具 5（两份网页、一个压缩包和两份使用手册）、字体 3、许可文本 14、图标 2
    assert len(staged_data) == 45
    assert staged_data == expected_data
    assert "tools/Nikon-Slot-Manager.html" in staged_data
    assert "tools/LUT-to-NP3.html" in staged_data
    assert f"tools/{NFP_F_LUT_ZIP}" in staged_data
    assert (
        stage_dir / "z8aio_gui_data" / "tools" / NFP_F_LUT_ZIP
    ).read_bytes() == _fake_tool_bytes(NFP_F_LUT_ZIP)
    assert not (stage_dir / "z8aio_gui_data" / "Z_8_AIO_old.patch").exists()
    assert not (stage_dir / "z8aio_gui_data" / "Thumbs.db").exists()
    assert not (stage_dir / "z8aio_gui_data" / "FENESTRA").exists()
    assert not (stage_dir / "z8aio_gui_data" / "fonts" / "extra.ttf").exists()
    assert not (stage_dir / "z8aio_gui_data" / "licenses" / "EXTRA.txt").exists()
    assert not (stage_dir / "z8aio_gui_data" / "tools" / "extra.html").exists()
    assert not (stage_dir / "z8aio_gui_data" / "debug").exists()


def test_prepare_stage_cli_returns_nonzero_and_prints_error_on_failure(
    tmp_path, script, capsys
):
    rc = script.main(
        [
            "--repo-root",
            str(tmp_path / "missing-repo"),
            "--data-dir",
            str(tmp_path / "missing-data"),
            "--prepare-stage",
            str(tmp_path / "stage"),
        ]
    )
    captured = capsys.readouterr()
    assert rc == 1
    assert captured.out == ""
    assert captured.err.startswith("ERROR:")


def test_firmware_short_version_derivation(resources_mod):
    """固件身份串（NN.NN.xx）转对外短版本的派生规则（GUI 版本行的数据源）。"""
    assert resources_mod.firmware_short_version("05.00.p1") == "5.00"
    assert resources_mod.firmware_short_version("10.02.p1") == "10.02"
    assert resources_mod.firmware_short_version("05.00.p0") == "5.00"
    assert resources_mod.firmware_short_version("00.01.a0") == "0.01"
    with pytest.raises(ValueError):
        resources_mod.firmware_short_version("05")
    with pytest.raises(ValueError):
        resources_mod.firmware_short_version("5.00.p1")
    with pytest.raises(ValueError):
        resources_mod.firmware_short_version("05.00.p01")


def test_device_verified_status_label(resources_mod):
    """真机验证状态行的数据源：清单里是 false 还是 true，界面文字只跟着它变，非布尔值必须报错。"""
    assert (
        resources_mod.device_verified_status(False)
        == "真机验证状态：尚未完成真机验证"
    )
    assert resources_mod.device_verified_status(True) == "真机验证状态：已完成真机验证"
    for bad in ("false", "true", 0, 1, None):
        with pytest.raises(TypeError, match="bool"):
            resources_mod.device_verified_status(bad)

# ---------- 模型、映射表与文字说明打包 ----------


def test_build_data_stages_models_card_models_and_model_info(
    tmp_path, script, resources_mod, monkeypatch
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"

    script.build_data(repo, out, patch)

    assert sorted(p.name for p in (out / "models").iterdir()) == sorted(MODEL_NAMES)
    assert len(MODEL_NAMES) == 17
    assert (out / "card-models.json").is_file()
    # 清单原样进入数据目录：与补丁旁边的那一份逐字节相同
    assert (out / "card-models.json").read_bytes() == (patch.parent / "card-models.json").read_bytes()
    assert (out / "model-info.json").is_file()
    # 问号说明卡片只显示文字，数据目录不再打包对比图
    assert not (out / "benchmarks").exists()

    info = json.loads((out / "model-info.json").read_text(encoding="utf-8"))
    assert set(info["categories"].keys()) == set(CATEGORIES.keys())
    assert [g["title"] for g in info["groups"]] == ["对象分类模型", "主体识别模型"]
    assert info["groups"][0]["categories"] == ["qdata_ani", "qdata_veh"]
    assert info["groups"][1]["categories"] == ["700", "740", "744", "750", "754"]
    assert "overview_image" not in info
    # model-info.json 来自 model_catalog 的文字目录，与 z8aio.catalog 的目录逐类交叉比对：
    # 类别、版本集合、默认版本和显示顺序都一致（鸟类 744 含 TRUNK1 和 FIELD1，默认 FIELD1）。
    for cat_key, cat in CATEGORIES.items():
        cat_info = info["categories"][cat_key]
        assert set(cat_info["variants"].keys()) == set(cat.variants.keys())
        assert cat_info["default_variant"] == cat.default_variant
        assert list(cat_info["variants"]) == list(cat.variants)
        for var_key, var in cat.variants.items():
            var_info = cat_info["variants"][var_key]
            if var.attribution is None:
                assert "attribution" not in var_info or var_info["attribution"] is None
            else:
                assert var_info["attribution"] == {
                    "author": var.attribution.author,
                    "community": var.attribution.community,
                    "project": var.attribution.project,
                    "url": var.attribution.url,
                }
            if var.description is not None:
                assert var_info["summary"] == var.description
        for var_info in cat_info["variants"].values():
            assert "image" not in var_info
            for field in ("name", "summary", "scenarios"):
                assert isinstance(var_info[field], str) and var_info[field]
                assert "—" not in var_info[field]
                assert "**" not in var_info[field]
            assert isinstance(var_info["metrics"], list) and var_info["metrics"]
            for metric in var_info["metrics"]:
                assert "—" not in metric
                assert "**" not in metric

    from z8aio_gui.model_catalog import ordered_variants

    assert info["groups"][0]["description"] == "自动模式下的对象类型检测模型"
    assert info["groups"][1]["description"] == "各类对焦主体的识别模型"
    assert info["categories"]["qdata_ani"]["label"] == "动物"
    assert info["categories"]["qdata_veh"]["label"] == "车辆"
    qdata = info["categories"]["qdata_ani"]["variants"]
    assert [qdata[k]["name"] for k in qdata] == [
        "动物 V2 (QDATA_ANI_V2，推荐)",
        "动物 CAL (QDATA_ANI_CAL)",
        "动物 V1 (QDATA_ANI)",
        "原厂动物模型",
    ]
    veh = info["categories"]["qdata_veh"]["variants"]
    assert [veh[k]["name"] for k in veh] == [
        "车辆 V2 (QDATA_VEH_V2，推荐)",
        "车辆 CAL (QDATA_VEH_CAL)",
        "车辆 V1 (QDATA_VEH)",
        "原厂车辆模型",
    ]
    for cat_key in model_catalog.CATALOG:
        assert list(info["categories"][cat_key]["variants"]) == list(ordered_variants(cat_key))

    res = resources_mod.load_resources(out)
    assert res.models_dir == out / "models"
    assert res.card_models_path == out / "card-models.json"
    assert res.model_info_path == out / "model-info.json"
    assert not hasattr(res, "benchmarks_dir")


@pytest.mark.parametrize(
    ("mutator", "match"),
    [
        ("missing_model", "PCNNP744_V4.BIN"),
        ("bad_model_hash", "PCNNP744_V4.BIN"),
        ("missing_qdata_model", "QDATA_ANI_V2.BIN"),
        ("missing_card_models", "card-models.json"),
        ("bad_card_models_hash", "card-models.json"),
        ("same_size_card_models", "card-models.json"),
    ],
)
def test_build_data_rejects_missing_or_mismatched_model_assets(
    tmp_path, script, monkeypatch, mutator, match
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    models_root = repo / "card-assets"
    card_models_file = patch.parent / "card-models.json"

    if mutator == "missing_model":
        (models_root / "ipu" / "PCNNP744_V4.BIN").unlink()
    elif mutator == "bad_model_hash":
        (models_root / "ipu" / "PCNNP744_V4.BIN").write_bytes(b"corrupted model")
    elif mutator == "missing_qdata_model":
        (models_root / "neupro_s" / "QDATA_ANI_V2.BIN").unlink()
    elif mutator == "missing_card_models":
        card_models_file.unlink()
    elif mutator == "bad_card_models_hash":
        card_models_file.write_bytes(b"{}")
    elif mutator == "same_size_card_models":
        # 大小相同、内容不同：只有哈希核对能发现
        raw = bytearray(card_models_file.read_bytes())
        raw[-2] ^= 0x01
        card_models_file.write_bytes(bytes(raw))

    out = tmp_path / "data"
    with pytest.raises((RuntimeError, ReleaseError), match=match):
        script.build_data(repo, out, patch)
    assert not out.exists()


@pytest.mark.parametrize(
    ("rel_path", "match"),
    [
        ("models/PCNNP744_V4.BIN", "PCNNP744_V4.BIN"),
        ("models/QDATA_ANI_V2.BIN", "QDATA_ANI_V2.BIN"),
        ("card-models.json", "card-models.json"),
        ("model-info.json", "model-info.json"),
    ],
)
def test_load_resources_rejects_missing_model_assets(
    tmp_path, script, resources_mod, monkeypatch, rel_path, match
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)

    (out / rel_path).unlink()
    with pytest.raises(resources_mod.ResourceError, match=match):
        resources_mod.load_resources(out)


@pytest.mark.parametrize(
    ("mutator", "match"),
    [
        ("missing", r"不存在.*Nikon-Slot-Manager\.html"),
        ("size_mismatch", r"大小.*LUT-to-NP3\.html"),
        ("hash_mismatch", r"哈希.*LUT-to-NP3\.html"),
        ("missing_zip", r"不存在.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
        ("size_mismatch_zip", r"大小.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
        ("hash_mismatch_zip", r"哈希.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
    ],
)
def test_build_data_rejects_missing_or_corrupt_companion_tool(
    tmp_path, script, monkeypatch, mutator, match
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    slot_src = repo / "refs" / "nikon-slot-manager" / "Nikon-Slot-Manager.html"
    lut_src = repo / "refs" / "lut-to-np3" / "LUT-to-NP3.html"
    zip_src = repo / "build" / "inputs" / "lut" / NFP_F_LUT_ZIP

    if mutator == "missing":
        slot_src.unlink()
    elif mutator == "size_mismatch":
        lut_src.write_bytes(b"short")
    elif mutator == "hash_mismatch":
        lut_src.write_bytes(_same_size_tampered(lut_src.read_bytes()))
    elif mutator == "missing_zip":
        zip_src.unlink()
    elif mutator == "size_mismatch_zip":
        zip_src.write_bytes(zip_src.read_bytes()[:-3])
    elif mutator == "hash_mismatch_zip":
        zip_src.write_bytes(_same_size_tampered(zip_src.read_bytes()))

    out = tmp_path / "data"
    with pytest.raises(RuntimeError, match=match):
        script.build_data(repo, out, patch)
    assert not out.exists()


def _same_size_tampered(data: bytes) -> bytes:
    """长度不变、内容变一个字节：只有哈希比对才能发现。"""
    tampered = bytes([data[0] ^ 0x01]) + data[1:]
    assert len(tampered) == len(data)
    return tampered


def test_build_data_names_the_source_when_a_tool_file_is_missing(
    tmp_path, script, monkeypatch
):
    """源文件缺失时报错要写明期望路径，压缩包给下载地址，网页给所在子模块。"""
    repo, patch = _fake_stage_repo(tmp_path)
    _expected_for(script, monkeypatch)
    slot_src = repo / "refs" / "nikon-slot-manager" / "Nikon-Slot-Manager.html"
    zip_src = repo / "build" / "inputs" / "lut" / NFP_F_LUT_ZIP

    slot_src.unlink()
    with pytest.raises(RuntimeError) as excinfo:
        script.build_data(repo, tmp_path / "data", patch)
    message = str(excinfo.value)
    assert "refs/nikon-slot-manager/Nikon-Slot-Manager.html" in message
    assert "refs/nikon-slot-manager" in message
    assert NFP_F_LUT_URL not in message
    assert not (tmp_path / "data").exists()

    _fake_repo_file(slot_src)
    zip_src.unlink()
    with pytest.raises(RuntimeError) as excinfo:
        script.build_data(repo, tmp_path / "data", patch)
    message = str(excinfo.value)
    assert "build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip" in message
    assert NFP_F_LUT_URL in message
    assert not (tmp_path / "data").exists()

    # 数据目录齐全、仓库里的压缩包被删掉时，暂存校验给出同样的提示
    _fake_repo_file(zip_src)
    data_dir = tmp_path / "data"
    script.build_data(repo, data_dir, patch)
    zip_src.unlink()
    with pytest.raises(RuntimeError) as excinfo:
        script.prepare_nuitka_stage(repo, data_dir, tmp_path / "stage")
    assert "build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip" in str(excinfo.value)
    assert NFP_F_LUT_URL in str(excinfo.value)
    assert not (tmp_path / "stage").exists()


def _fake_repo_file(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_fake_tool_bytes(path.name))


@pytest.mark.parametrize(
    ("mutator", "match"),
    [
        ("missing_staged", r"缺少.*Nikon-Slot-Manager\.html"),
        ("bad_staged_size", r"大小.*LUT-to-NP3\.html"),
        ("bad_staged_hash", r"哈希.*LUT-to-NP3\.html"),
        ("repo_mismatch", r"不一致.*Nikon-Slot-Manager\.html"),
        ("repo_mismatch_same_size", r"不一致.*Nikon-Slot-Manager\.html"),
        ("missing_repo", r"不存在.*Nikon-Slot-Manager\.html"),
        ("missing_staged_zip", r"缺少.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
        ("bad_staged_size_zip", r"大小.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
        ("bad_staged_hash_zip", r"哈希.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
        ("repo_mismatch_zip", r"不一致.*NikonFirmwarePatch-v0\.5\.1-F-LUT\.zip"),
    ],
)
def test_prepare_stage_rejects_stale_or_missing_companion_tool(
    tmp_path, script, monkeypatch, mutator, match
):
    repo, patch = _fake_stage_repo(tmp_path)
    _expected_for(script, monkeypatch)
    data_dir = tmp_path / "data"
    script.build_data(repo, data_dir, patch)
    stage_dir = tmp_path / "stage"

    staged_slot = data_dir / "tools" / "Nikon-Slot-Manager.html"
    staged_lut = data_dir / "tools" / "LUT-to-NP3.html"
    staged_zip = data_dir / "tools" / NFP_F_LUT_ZIP
    repo_slot = repo / "refs" / "nikon-slot-manager" / "Nikon-Slot-Manager.html"
    repo_zip = repo / "build" / "inputs" / "lut" / NFP_F_LUT_ZIP

    if mutator == "missing_staged":
        staged_slot.unlink()
    elif mutator == "bad_staged_size":
        staged_lut.write_bytes(b"short")
    elif mutator == "bad_staged_hash":
        staged_lut.write_bytes(_same_size_tampered(staged_lut.read_bytes()))
    elif mutator == "repo_mismatch":
        repo_slot.write_bytes(b"<!doctype html><title>drifted</title>")
    elif mutator == "repo_mismatch_same_size":
        repo_slot.write_bytes(_same_size_tampered(repo_slot.read_bytes()))
    elif mutator == "missing_repo":
        repo_slot.unlink()
    elif mutator == "missing_staged_zip":
        staged_zip.unlink()
    elif mutator == "bad_staged_size_zip":
        staged_zip.write_bytes(staged_zip.read_bytes()[:-3])
    elif mutator == "bad_staged_hash_zip":
        staged_zip.write_bytes(_same_size_tampered(staged_zip.read_bytes()))
    elif mutator == "repo_mismatch_zip":
        repo_zip.write_bytes(repo_zip.read_bytes() + b"drifted")

    with pytest.raises(RuntimeError, match=match):
        script.prepare_nuitka_stage(repo, data_dir, stage_dir)
    assert not stage_dir.exists()


@pytest.mark.parametrize("tool_name", EMBEDDED_TOOL_FILES)
def test_load_resources_fails_when_companion_tool_missing(
    tmp_path, script, resources_mod, monkeypatch, tool_name
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)

    (out / "tools" / tool_name).unlink()
    with pytest.raises(resources_mod.ResourceError, match=tool_name):
        resources_mod.load_resources(out)


def test_load_resources_fails_when_the_f_lut_zip_is_missing(
    tmp_path, script, resources_mod, monkeypatch
):
    """压缩包是必需的内嵌文件：数据目录里没有它，资源装载就失败。"""
    assert NFP_F_LUT_ZIP in EMBEDDED_TOOL_FILES
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)

    resources_mod.load_resources(out)
    (out / "tools" / NFP_F_LUT_ZIP).unlink()
    with pytest.raises(resources_mod.ResourceError, match=NFP_F_LUT_ZIP):
        resources_mod.load_resources(out)


def test_build_gui_exe_ps1_includes_model_bins_and_verifies_packed_data():
    """防止 Nuitka --include-data-dir 静默忽略 .BIN 或 .html 文件的回归测试。"""
    ps1_path = REPO_ROOT / "scripts" / "build_gui_exe.ps1"
    assert ps1_path.read_bytes().startswith(b"\xef\xbb\xbf")
    ps1 = ps1_path.read_text("utf-8-sig")
    assert "z8aio_gui_data\\models\\*.BIN=z8aio_gui_data/models/" in ps1
    # tools 目录里既有网页也有 .zip 压缩包，通配整个目录，不能只带 .html
    assert (
        "--include-data-files=$stage\\z8aio_gui_data\\tools\\*=z8aio_gui_data/tools/"
        in ps1
    )
    assert "z8aio_gui_data\\tools\\*.html" not in ps1
    assert "Nuitka 打包漏掉了数据文件" in ps1
    assert "imageio_ffmpeg" not in ps1
    assert "--include-data-files=$slimFfmpeg=z8aio_gui_data/ffmpeg.exe" in ps1
    assert "build_ffmpeg_slim.py" in ps1
    assert "缺少内嵌 FFmpeg 可执行文件" in ps1
    # WSL UNC 回退用字符串 Replace，不能用单反斜杠正则。
    assert ".Replace('\\', '/')" in ps1
    assert "-replace '\\', '/'" not in ps1


def test_build_ffmpeg_slim_script_pins_source_toolchain_and_minimal_lgpl_build():
    script = (REPO_ROOT / "scripts" / "build_ffmpeg_slim.py").read_text(
        encoding="utf-8"
    )
    assert "8c3850283eb25fa026482078a04051e0be17347b09ef81a0849bec15a96e002e" in script
    assert "a6e2251b0e80035795726afe6b8f5be7c095826ff28434188ce18c4b82f0802b" in script
    assert "tools/mingw-w64" in script
    assert "--disable-everything" in script
    assert "--enable-filter=aresample" in script
    assert "--enable-muxer=pcm_f32le" in script
    assert "mov,matroska,webm,avi,mpegts" in script
    assert "aac,aac_fixed,aac_latm" in script
    for decoder in ("ape", "wavpack", "tak", "pcm_s8", "adpcm_ima_wav", "adpcm_ms"):
        assert decoder in script
    assert "--enable-gpl" not in script
    assert "LGPL-2.1-or-later" in script
    assert "TOOLCHAIN_KEY_FILES" in script
    assert '"binary_name": "ffmpeg.exe"' in script
    ps1 = (REPO_ROOT / "scripts" / "build_gui_exe.ps1").read_text(
        encoding="utf-8-sig"
    )
    assert "scripts/build_ffmpeg_slim.py" in ps1
    assert "打包的精简 FFmpeg" in ps1


def _load_slim_script():
    import importlib.util

    path = REPO_ROOT / "scripts" / "build_ffmpeg_slim.py"
    spec = importlib.util.spec_from_file_location("build_ffmpeg_slim", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_ffmpeg_slim"] = module
    spec.loader.exec_module(module)
    return module


def test_ffmpeg_slim_toolchain_key_files_are_verified(tmp_path, monkeypatch):
    script = _load_slim_script()
    repo = tmp_path / "repo"
    clang = repo / "tools" / "mingw-w64" / "bin" / "clang-23"
    clang.parent.mkdir(parents=True)
    clang.write_bytes(b"fixed compiler")
    monkeypatch.setattr(script, "TOOLCHAIN_REL", Path("tools/mingw-w64"))
    monkeypatch.setattr(
        script,
        "TOOLCHAIN_KEY_FILES",
        {"bin/clang-23": _sha(b"fixed compiler")},
    )
    script._verify_toolchain(repo)

    clang.write_bytes(b"tampered compiler")
    with pytest.raises(RuntimeError, match="LLVM-MinGW 工具链与固定版本"):
        script._verify_toolchain(repo)


def test_load_resources_requires_ffmpeg_only_when_compiled(
    tmp_path, script, resources_mod, monkeypatch
):
    repo, patch = _fake_repo(tmp_path)
    _expected_for(script, monkeypatch)
    out = tmp_path / "data"
    script.build_data(repo, out, patch)
    resources_mod.load_resources(out)
    assert not (out / "ffmpeg.exe").exists()

    monkeypatch.setitem(resources_mod.__dict__, "__compiled__", True)
    with pytest.raises(resources_mod.ResourceError, match="ffmpeg.exe"):
        resources_mod.load_resources(out)

    (out / "ffmpeg.exe").write_bytes(b"MZ fake ffmpeg")
    resources = resources_mod.load_resources(out)
    assert resources.root == out


def test_model_catalog_variant_order_is_newest_first_with_default_on_top():
    from z8aio_gui.model_catalog import VARIANT_ORDER, ordered_variants

    assert VARIANT_ORDER["744"] == ("field1", "trunk1", "v4", "v3_cal", "v3", "v2", "stock")
    assert VARIANT_ORDER["750"] == ("cal", "opt", "stock")
    assert VARIANT_ORDER["qdata_ani"] == ("v2", "cal", "v1", "stock")
    assert VARIANT_ORDER["qdata_veh"] == ("v2", "cal", "v1", "stock")
    assert VARIANT_ORDER["700"] == ("opt", "stock")
    # 显示顺序、默认版本和文字目录都与 z8aio.catalog 对齐：顺序就是目录里的显示顺序。
    for key, cat in CATEGORIES.items():
        assert set(ordered_variants(key)) == set(cat.variants)
        assert ordered_variants(key) == tuple(cat.variants)
        assert ordered_variants(key)[0] == cat.default_variant
        text_cat = model_catalog.CATALOG[key]
        assert text_cat.default_variant == cat.default_variant
        assert set(text_cat.variants) == set(cat.variants)
    # 两个社区版本的说明文字（D17）和署名（D18）取自目录，不另写一遍
    bird_text = model_catalog.CATALOG["744"].variants
    for var_key in ("field1", "trunk1"):
        assert bird_text[var_key].summary == CATEGORIES["744"].variants[var_key].description
        assert bird_text[var_key].attribution == CATEGORIES["744"].variants[var_key].attribution


def test_model_catalog_rejects_a_duplicate_in_the_variant_order(tmp_path, monkeypatch):
    import z8aio_gui.model_catalog as catalog

    path = tmp_path / "model-info.json"
    path.write_text(catalog.render_model_info_json(), encoding="utf-8")
    monkeypatch.setitem(catalog.VARIANT_ORDER, "qdata_ani", ("v2", "cal", "v1", "stock", "v2"))
    with pytest.raises(ValueError):
        catalog.build_model_info_payload()
    with pytest.raises(ValueError):
        catalog.load_model_info(path)


def test_model_catalog_rejects_a_broken_variant_order(monkeypatch):
    import z8aio_gui.model_catalog as catalog

    monkeypatch.setitem(catalog.VARIANT_ORDER, "744", ("stock", "v4"))
    with pytest.raises(ValueError):
        catalog.build_model_info_payload()


def test_model_catalog_rejects_a_wrong_default_on_top_in_payload_and_loader(
    tmp_path, monkeypatch
):
    import z8aio_gui.model_catalog as catalog

    path = tmp_path / "model-info.json"
    path.write_text(catalog.render_model_info_json(), encoding="utf-8")
    # 集合相同，但第一项不是默认版本
    monkeypatch.setitem(catalog.VARIANT_ORDER, "qdata_ani", ("v1", "v2", "cal", "stock"))
    with pytest.raises(ValueError):
        catalog.build_model_info_payload()
    with pytest.raises(ValueError):
        catalog.load_model_info(path)
