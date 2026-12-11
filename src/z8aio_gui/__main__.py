"""图形界面入口：python -m z8aio_gui。"""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import messagebox

from . import app
from .resources import ResourceError, exe_dir, load_resources


def _make_root():
    """建根窗口并挂上拖拽；非 Windows 或加载失败时退回普通窗口。"""
    if sys.platform == "win32":
        try:
            from tkinterdnd2 import TkinterDnD

            root = TkinterDnD.Tk()
            return root, root.dnd
        except Exception as exc:  # noqa: BLE001
            messagebox.showwarning(
                "拖拽不可用",
                f"拖拽功能加载失败：{exc}\n请用「选择原厂固件…」按钮。",
            )
    return tk.Tk(), None


def main(argv: list[str] | None = None) -> int:
    """启动界面。资源缺失时弹错误框并返回 2。"""
    try:
        resources = load_resources()
    except ResourceError as exc:
        messagebox.showerror("程序数据缺失", f"程序数据缺失：{exc}")
        return 2
    root, dnd = _make_root()
    app.App(root, resources, exe_dir() / "out", dnd)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())