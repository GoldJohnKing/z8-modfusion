"""图形界面入口：python -m z8aio_gui。"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

VERIFY_FLAG = "--verify-bundle"


def _startup_failed(exc: BaseException) -> None:
    """启动阶段的异常没有控制台可看：自检模式写进报告，普通模式弹错误框。"""
    text = "启动失败:\n" + "".join(traceback.format_exception(exc))
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == VERIFY_FLAG:
        try:
            Path(args[1]).write_text(text, encoding="utf-8")
        except OSError:
            pass
        return
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox

        (QApplication.instance() or QApplication([]))
        QMessageBox.critical(None, "程序无法启动", text)
    except Exception:  # noqa: BLE001, S110 - 连错误框都弹不出来时没有别的去处
        pass


try:
    from PySide6.QtWidgets import QApplication, QMessageBox, QStyleFactory

    from z8aio import release

    # 用绝对导入：Nuitka 把本文件当顶层脚本编译，没有父包，相对导入会失败。
    from z8aio_gui import app, theme
    from z8aio_gui.resources import ResourceError, exe_dir, load_resources
except BaseException as exc:
    _startup_failed(exc)
    raise


def _make_application() -> QApplication:
    application = QApplication.instance() or QApplication(sys.argv[:1])
    styles = QStyleFactory.keys()
    if sys.platform == "win32" and "windows11" in styles:
        application.setStyle("windows11")
    return application


def _verify_bundle(report_path: Path) -> int:
    """不开窗口，检查打包后的三项内容并写报告。"""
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

    _make_application()
    if resources is None:
        lines.append("界面: SKIP (资源缺失)")
    else:
        try:
            window = app.App(resources, exe_dir() / "out")
            if window.github_button_icon().isNull():
                raise RuntimeError("GitHub 图标没有加载")
            lines.append("界面: PASS")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"界面: FAIL ({exc})")
            failed = True

    try:
        release._z8cardwav()
        lines.append("z8cardwav: PASS")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"z8cardwav: FAIL ({exc})")
        failed = True

    lines.append(f"argv0: {sys.argv[0]}")
    lines.append(f"out: {exe_dir() / 'out'}")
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
        if len(args) != 2:
            print(f"用法：{VERIFY_FLAG} <报告路径>", file=sys.stderr)
            return 2
        return _verify_bundle(Path(args[1]))
    try:
        resources = load_resources()
    except ResourceError as exc:
        _make_application()
        QMessageBox.critical(None, "程序数据缺失", f"程序数据缺失：{exc}")
        return 2
    application = _make_application()
    theme.apply_palette(application, theme.system_theme())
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