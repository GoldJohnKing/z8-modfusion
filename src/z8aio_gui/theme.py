"""系统主题读取与窗口标题栏配色。"""

from __future__ import annotations

import sys
import tkinter as tk
from dataclasses import dataclass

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

@dataclass(frozen=True)
class Palette:
    """一套配色。浅色和深色各一份，自绘控件和 tk 控件都按它着色。"""

    window: str
    panel: str
    border: str
    text: str
    secondary: str
    hint: str
    accent: str
    accent_text: str
    drop: str
    drop_border: str
    track: str
    ok: str
    bad: str
    link: str
    separator: str
    idle: str
    idle_text: str


LIGHT = Palette(
    window="#f3f3f3",
    panel="#ffffff",
    border="#e2e2e2",
    text="#1b1b1b",
    secondary="#5d5d5d",
    hint="#6b6b6b",
    accent="#0067c0",
    accent_text="#ffffff",
    drop="#fafafa",
    drop_border="#bdbdbd",
    track="#dedede",
    ok="#0f7b0f",
    bad="#c42b1c",
    link="#0067c0",
    separator="#d6d6d6",
    idle="#d6d6d6",
    idle_text="#6a6a6a",
)
DARK = Palette(
    window="#1f1f1f",
    panel="#2b2b2b",
    border="#3f3f3f",
    text="#f4f4f4",
    secondary="#b9b9b9",
    hint="#a6a6a6",
    accent="#4cc2ff",
    accent_text="#0a0a0a",
    drop="#252525",
    drop_border="#585858",
    track="#3a3a3a",
    ok="#6ccb5f",
    bad="#ff6b5e",
    link="#4cc2ff",
    separator="#3d3d3d",
    idle="#3d3d3d",
    idle_text="#9a9a9a",
)


def palette_for(mode: str) -> Palette:
    return DARK if mode == "dark" else LIGHT
