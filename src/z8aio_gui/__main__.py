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
        from tkinter import messagebox

        messagebox.showerror("程序无法启动", text)
    except Exception:  # noqa: BLE001, S110 - 连错误框都弹不出来时没有别的去处
        pass


try:
    import tkinter as tk
    from tkinter import messagebox

    import sv_ttk

    from z8aio import release

    # 用绝对导入：Nuitka 把本文件当顶层脚本编译，没有父包，相对导入会失败。
    from z8aio_gui import app, theme
    from z8aio_gui.resources import ResourceError, exe_dir, load_resources
except BaseException as exc:
    _startup_failed(exc)
    raise


class _TkDnd:
    """把界面统一的登记调用翻成 tkinterdnd2 0.7.0 的接口。

    0.7.0 没有 root.dnd：tkdnd 启用后，每个控件自己 drop_target_register 并 dnd_bind。
    """

    def __init__(self, root: tk.Tk) -> None:
        self._root = root

    def bindtarget(self, widget, sequence, handler) -> None:
        widget.drop_target_register(sequence)
        widget.dnd_bind("<<Drop>>", handler)


def _make_root():
    """建根窗口并挂上拖拽。返回 (root, dnd, error)；error 是拖拽加载失败的原因。

    这里不弹框：自检模式要把原因写进报告，只有正常启动才由 main() 弹提示。
    """
    error = None
    if sys.platform == "win32":
        try:
            from tkinterdnd2 import TkinterDnD

            root = TkinterDnD.Tk()
            return root, _TkDnd(root), None
        except Exception as exc:  # noqa: BLE001
            error = exc
    return tk.Tk(), None, error


def _verify_bundle(report_path: Path) -> int:
    """不开窗口，检查打包后的四项内容并写报告。"""
    if not report_path.parent.is_dir():
        print(f"ERROR: 报告目录不存在：{report_path.parent}", file=sys.stderr)
        return 2

    lines = []
    failed = False
    resources = None
    try:
        resources = load_resources()
        lines.append(f"资源: PASS ({resources.root})")
    except ResourceError as exc:
        lines.append(f"资源: FAIL ({exc})")
        failed = True

    root, dnd, dnd_error = _make_root()
    root.withdraw()
    try:
        try:
            sv_ttk.set_theme(theme.system_theme())
            lines.append("主题: PASS")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"主题: FAIL ({exc})")
            failed = True

        if resources is None:
            lines.append("拖拽: SKIP (资源缺失)")
        elif sys.platform != "win32":
            lines.append("拖拽: SKIP (当前平台没有 tkdnd)")
        elif dnd is None:
            lines.append(f"拖拽: FAIL ({dnd_error})")
            failed = True
        else:
            try:
                app.App(root, resources, exe_dir() / "out", dnd)
                lines.append("拖拽: PASS")
            except Exception as exc:  # noqa: BLE001
                lines.append(f"拖拽: FAIL ({exc})")
                failed = True

        try:
            release._z8cardwav()
            lines.append("z8cardwav: PASS")
        except Exception as exc:  # noqa: BLE001
            lines.append(f"z8cardwav: FAIL ({exc})")
            failed = True
    finally:
        root.destroy()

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
        messagebox.showerror("程序数据缺失", f"程序数据缺失：{exc}")
        return 2
    root, dnd, dnd_error = _make_root()
    if dnd_error is not None:
        messagebox.showwarning(
            "拖拽不可用",
            f"拖拽功能加载失败：{dnd_error}\n请用「选择原厂固件…」按钮。",
        )
    app.App(root, resources, exe_dir() / "out", dnd)
    root.mainloop()
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit:
        raise
    except BaseException as exc:
        _startup_failed(exc)
        raise
    raise SystemExit(code)