"""系统主题读取与窗口标题栏配色。"""

from __future__ import annotations

import sys
import tkinter as tk

_PERSONALIZE_KEY = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
_VALUE_NAME = "AppsUseLightTheme"
_DWM_DARK_MODE = 20
_DWM_DARK_MODE_LEGACY = 19


def system_theme() -> str:
    """读系统的应用主题：浅色返回 "light"，深色返回 "dark"。

    读不到（没有 winreg、键或值不存在）时返回 "light"。
    """
    try:
        import winreg
    except ImportError:
        return "light"
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PERSONALIZE_KEY)
    except OSError:
        return "light"
    try:
        value, _kind = winreg.QueryValueEx(key, _VALUE_NAME)
    except OSError:
        return "light"
    finally:
        winreg.CloseKey(key)
    return "dark" if value == 0 else "light"


def apply_titlebar(window: tk.Misc, dark: bool) -> None:
    """把窗口标题栏设成深色或浅色；非 Windows 时什么也不做。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = window.winfo_id()
        parent = ctypes.windll.user32.GetParent(ctypes.c_void_p(hwnd))
        target = ctypes.c_void_p(parent or hwnd)
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (_DWM_DARK_MODE, _DWM_DARK_MODE_LEGACY):
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                target,
                ctypes.c_int(attribute),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
            if result == 0:
                return
    except (AttributeError, OSError, tk.TclError):
        return