"""图形界面入口：python -m z8aio_gui。"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

VERIFY_FLAG = "--verify-bundle"


def __getattr__(name: str):
    """按需提供自检与测试用到的子模块，正常启动不提前加载。"""
    if name in ("help_window", "shutter_audio"):
        import importlib

        return importlib.import_module(f"z8aio_gui.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _startup_failed(exc: BaseException) -> None:
    """启动阶段的异常没有控制台可看：自检模式写进报告，普通模式弹错误框。"""
    text = "启动失败:\n" + "".join(traceback.format_exception(exc))
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == VERIFY_FLAG:
        try:
            Path(args[1]).write_text(text, encoding="utf-8")
        except OSError:
            pass
        return
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        (QApplication.instance() or QApplication([]))
        QMessageBox.critical(None, "程序无法启动", text)
    except Exception:  # noqa: BLE001
        if sys.platform == "win32":
            try:
                import ctypes

                ctypes.windll.user32.MessageBoxW(0, text, "程序无法启动", 0x10)
            except Exception:  # noqa: BLE001, S110 - 连原生错误框都弹不出来时没有别的去处
                pass


try:
    from PySide6.QtWidgets import QApplication, QMessageBox, QStyleFactory

    from z8aio import release

    # 保留绝对导入：直接运行 __main__.py 时没有父包，相对导入会失败；Nuitka 构建以包目录为入口。
    from z8aio_gui import (
        app,
        companion_tools,
        controller,
        theme,
    )
    from z8aio_gui.resources import ResourceError, Resources, exe_dir, load_resources
except BaseException as exc:
    _startup_failed(exc)
    raise


def _make_application() -> QApplication:
    application = QApplication.instance() or QApplication(sys.argv[:1])
    styles = QStyleFactory.keys()
    if sys.platform == "win32" and "windows11" in styles:
        application.setStyle("windows11")
    return application


def _verify_companion_tools(resources: Resources, *, strict_hashes: bool) -> None:
    """校验内嵌配套工具文件（含两份使用手册），并在独立临时目录试跑一次缓存同步。"""
    if not companion_tools.EMBEDDED_TOOL_SPECS:
        raise RuntimeError("配套工具清单为空")
    scratch = Path(tempfile.mkdtemp(prefix="z8modfusion-tools-verify-"))
    try:
        cache_dir = scratch / "Z8ModFusion" / "tools"
        for spec in companion_tools.EMBEDDED_TOOL_SPECS:
            if spec.staged_name is None:
                raise RuntimeError(f"配套工具缺少内嵌文件名：{spec.key}")
            # 配套工具在数据目录的 tools/ 下，使用手册在 manuals/ 下
            src_path = resources.root / companion_tools.staged_rel_path(spec)
            if not src_path.is_file():
                raise RuntimeError(f"配套工具文件缺失：{src_path}")
            size = src_path.stat().st_size
            if size <= 0:
                raise RuntimeError(f"配套工具文件为空：{src_path.name}")
            src_sha = release.sha256_file(src_path)
            if strict_hashes:
                if spec.expected_size is None or size != spec.expected_size:
                    raise RuntimeError(
                        f"配套工具文件大小不符：{src_path.name}"
                        f"（实际 {size}，期望 {spec.expected_size}）"
                    )
                if spec.expected_sha256 is None or src_sha != spec.expected_sha256:
                    raise RuntimeError(
                        f"配套工具文件 SHA-256 不符：{src_path.name}"
                        f"（实际 {src_sha}，期望 {spec.expected_sha256}）"
                    )
            synced = companion_tools.sync_tool_file(
                src_path,
                cache_dir,
                spec.staged_name,
                boundary_root=scratch,
            )
            if release.sha256_file(synced) != src_sha:
                raise RuntimeError(
                    f"配套工具缓存同步后 SHA-256 不一致：{synced.name}"
                )
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _verify_ffmpeg(resources: Resources | None) -> str:
    """校验 FFmpeg。冻结程序只认数据目录内的 9.0.2，源码环境检查系统 PATH。"""
    from z8aio_gui import shutter_audio

    if "__compiled__" in globals():
        if resources is None:
            raise RuntimeError("资源缺失，无法校验内嵌 FFmpeg")
        executable = resources.root / "ffmpeg.exe"
        if not executable.is_file():
            raise RuntimeError("缺少内嵌 FFmpeg 可执行文件")
        version = shutter_audio.ffmpeg_version(str(executable))
        if not version:
            raise RuntimeError("内嵌 FFmpeg 无法运行")
        if not version.startswith("9.0.2"):
            raise RuntimeError(f"内嵌 FFmpeg 版本不符：{version}")
        return version
    executable = shutter_audio.find_ffmpeg_executable()
    if not executable:
        raise RuntimeError("未找到可用的系统 FFmpeg")
    version = shutter_audio.ffmpeg_version(executable)
    if not version:
        raise RuntimeError("系统 FFmpeg 无法运行")
    return version


def _verify_bundle(report_path: Path, stock: Path | None = None) -> int:
    """不开窗口，检查打包后的内容并写报告。给了原厂包就把生成流程真跑一遍。"""
    from z8aio_gui import help_window

    if not report_path.parent.is_dir():
        print(f"ERROR: 报告目录不存在：{report_path.parent}", file=sys.stderr)
        return 2

    lines: list[str] = []
    failed = False
    resources = None
    try:
        resources = load_resources()
        lines.append(f"资源: PASS ({resources.root})")
    except ResourceError as exc:
        lines.append(f"资源: FAIL ({exc})")
        failed = True

    expected_features = sum(len(g.items) for g in help_window.FEATURE_GROUPS)
    _make_application()
    if resources is None:
        lines.append("界面: SKIP (资源缺失)")
    else:
        window = None
        hw = None
        try:
            # 字体文件完整性已在 build_gui_data.py 按 SHA-256 校验，
            # 且 Windows offscreen 平台无字体数据库，此处只通过 App 初始化验证界面装配。
            window = app.App(resources, exe_dir() / "out")
            if window.github_button_icon().isNull():
                raise RuntimeError("GitHub 图标没有加载")
            if window.help_button_icon().isNull():
                raise RuntimeError("帮助图标没有加载")
            expected_tools = tuple(spec.key for spec in companion_tools.COMPANION_TOOLS)
            actual_tools = window.companion_tool_keys()
            if actual_tools != expected_tools:
                raise RuntimeError(
                    f"配套工具卡片不符：期望 {expected_tools}，实际 {actual_tools}"
                )
            hw = help_window.HelpWindow(resources, window.palette)
            feature_count = len(hw.visible_feature_titles())
            if feature_count != expected_features:
                raise RuntimeError(
                    f"帮助功能条目数不符：期望 {expected_features}，实际 {feature_count}"
                )
            for lic_path in resources.licenses.values():
                if not lic_path.read_text(encoding="utf-8").strip():
                    raise RuntimeError(f"许可文本为空：{lic_path.name}")
            lines.append("界面: PASS")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"界面: FAIL ({exc})")
            failed = True
        finally:
            if hw is not None:
                hw.close()
                hw.deleteLater()
            if window is not None:
                window.close()
                window.deleteLater()

    if resources is None:
        lines.append("配套工具: SKIP (资源缺失)")
    else:
        try:
            _verify_companion_tools(
                resources, strict_hashes=("__compiled__" in globals())
            )
            lines.append("配套工具: PASS")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"配套工具: FAIL ({exc})")
            failed = True

    try:
        envelope, _stack, _require = release._z8cardwav()
        # 封包代码到用的时候才读 input.json，光导入说明不了文件在，所以在这里读一次。
        profile = json.loads((envelope.RESOURCES / "input.json").read_text(encoding="utf-8"))
        if "bytes" not in profile or "sha256" not in profile:
            raise RuntimeError("input.json 里没有 bytes 和 sha256")
        lines.append("z8cardwav: PASS")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"z8cardwav: FAIL ({exc})")
        failed = True

    try:
        version = _verify_ffmpeg(resources)
        lines.append(f"ffmpeg: PASS ({version})")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"ffmpeg: FAIL ({exc})")
        failed = True

    if stock is not None and resources is None:
        lines.append("生成: SKIP (资源缺失)")
    elif stock is not None and resources is not None:
        scratch = Path(tempfile.mkdtemp(prefix="z8modfusion-verify-"))
        try:
            result = controller.generate(stock, resources, scratch)
            # 输出目录里要有 FWEXT 目录，里面投放的模型文件与 card-models.json 一致
            # （固定文件名和 SHA-256）。
            fwext_ok, fwext_detail = controller.check_fwext(scratch)
            package_ok = (
                result.result == "PASS"
                and result.output_sha256 == resources.manifest.output.sha256
            )
            if package_ok and fwext_ok:
                lines.append(f"生成: PASS ({result.output_sha256})")
            elif package_ok:
                lines.append(f"生成: FAIL ({fwext_detail})")
                failed = True
            else:
                lines.append(f"生成: FAIL ({result.message})")
                failed = True
        except Exception as exc:  # noqa: BLE001
            lines.append(f"生成: FAIL ({exc})")
            failed = True
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    lines.append(f"argv0: {sys.argv[0]}")
    lines.append(f"out: {exe_dir() / 'out'}")
    if resources is not None:
        lines.append(f"build_id: 0x{resources.manifest.build_id:08X}")
        lines.append(f"device_verified: {resources.manifest.device_verified}")
        lines.append(f"features: {expected_features}")
    try:
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"ERROR: 无法写报告：{exc}", file=sys.stderr)
        return 2
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    """启动界面；带 --verify-bundle 时改为打包自检。资源缺失时返回 2。"""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == VERIFY_FLAG:
        stock = None
        if len(args) == 4 and args[2] == "--stock":
            stock = Path(args[3])
        elif len(args) != 2:
            print(f"用法：{VERIFY_FLAG} <报告路径> [--stock <原厂包路径>]", file=sys.stderr)
            return 2
        return _verify_bundle(Path(args[1]), stock)
    try:
        resources = load_resources()
    except ResourceError as exc:
        _make_application()
        QMessageBox.critical(None, "程序数据缺失", f"程序数据缺失：{exc}")
        return 2
    application = _make_application()
    theme.load_embedded_fonts(resources.fonts)
    window = app.App(resources, exe_dir() / "out")
    window.show()
    return application.exec()


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit:
        raise
    except BaseException as exc:
        _startup_failed(exc)
        raise
    raise SystemExit(code)