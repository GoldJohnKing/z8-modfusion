"""自绘控件：步骤条、拖放区、进度条、状态点、卡片。

tk 和 ttk 画不出演示稿里的编号圆点、虚线框和细进度条，这些用 Canvas 画。
每个控件都有 set_palette()，主题切换时由 App 统一调用。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont

from .theme import Palette

SANS_PREFERENCE = ("Segoe UI Variable Text", "Segoe UI")
MONO_PREFERENCE = ("Cascadia Mono", "Consolas")


def pick_family(root: tk.Misc, preference: tuple[str, ...]) -> str | None:
    """返回系统上确实有的第一个字体名；都没有时返回 None（用 Tk 的默认字体）。

    不能把候选写成一个元组交给 Tk：这个版本的 Tk 不会逐个回退，而是落到宋体，
    中文和英文都会变成点阵字。
    """
    available = set(tkfont.families(root))
    for name in preference:
        if name in available:
            return name
    return None


def pixel_font(pixels: int, family: str | None, weight: str = "normal") -> tkfont.Font:
    """按像素定字号，和演示稿里的像素值一一对应。"""
    options: dict[str, object] = {"size": -pixels, "weight": weight}
    if family is not None:
        options["family"] = family
    return tkfont.Font(**options)


def rounded_points(width: float, height: float, radius: float) -> list[float]:
    """平滑多边形用的顶点：配合 smooth=True 画出圆角矩形。"""
    w, h, r = width, height, radius
    return [r, 1, w - r, 1, w - 1, r, w - 1, h - r, w - r, h - 1, r, h - 1, 1, h - r, 1, r]


class Dot(tk.Canvas):
    """状态点。"""

    def __init__(self, parent: tk.Misc, size: int) -> None:
        super().__init__(parent, width=size, height=size, highlightthickness=0, bd=0)
        self._oval = self.create_oval(1, 1, size - 1, size - 1, width=0, fill="")
        self._color: str | None = None

    def set_color(self, color: str | None) -> None:
        if color != self._color:
            self._color = color
            self.itemconfigure(self._oval, fill=color or "")

    def set_palette(self, palette: Palette, bg: str) -> None:
        self.configure(background=bg)


class StepIndicator(tk.Canvas):
    """两步的步骤条：编号圆点、步骤名、中间一条分隔线。"""

    RADIUS = 9
    HEIGHT = 28
    GAP = 6
    LINE_GAP = 10

    def __init__(self, parent: tk.Misc, titles: tuple[str, str], fonts: dict) -> None:
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, bd=0)
        self._titles = titles
        self._fonts = fonts
        self._current = 1
        self._first_done = False
        self._palette: Palette | None = None
        self.bind("<Configure>", lambda _event: self._redraw())

    @property
    def current(self) -> int:
        return self._current

    @property
    def first_done(self) -> bool:
        return self._first_done

    def set_state(self, current: int, first_done: bool) -> None:
        self._current = current
        self._first_done = first_done
        self._redraw()

    def set_palette(self, palette: Palette, bg: str) -> None:
        self._palette = palette
        self.configure(background=bg)
        self._redraw()

    def _circle(self, x: float, y: float, fill: str) -> None:
        r = self.RADIUS
        self.create_oval(x - r, y - r, x + r, y + r, fill=fill, width=0)

    def _check(self, x: float, y: float, color: str) -> None:
        self.create_line(x - 4, y, x - 1, y + 3.5, x + 4.5, y - 3.5, fill=color, width=2)

    def _redraw(self) -> None:
        palette = self._palette
        if palette is None:
            return
        self.delete("all")
        r, y = self.RADIUS, self.HEIGHT // 2
        width = self.winfo_width()
        num_font, text_font = self._fonts["step_num"], self._fonts["step"]
        first, second = self._titles

        if self._current == 1:
            circles = [(palette.accent, palette.accent_text, "1"), (palette.idle, palette.idle_text, "2")]
            colors = [palette.text, palette.idle_text]
        else:
            circles = [(palette.ok, "#ffffff", "✓"), (palette.accent, palette.accent_text, "2")]
            colors = [palette.secondary, palette.text]

        x1 = r
        self._circle(x1, y, circles[0][0])
        if circles[0][2] == "✓":
            self._check(x1, y, circles[0][1])
        else:
            self.create_text(x1, y, text=circles[0][2], fill=circles[0][1], font=num_font)
        first_x = 2 * r + self.GAP
        self.create_text(first_x, y, text=first, fill=colors[0], font=text_font, anchor="w")
        first_end = first_x + text_font.measure(first)

        second_width = text_font.measure(second)
        x2 = max(
            width - second_width - self.GAP - r,
            first_end + self.LINE_GAP + 2 * r + self.GAP,
        )
        self.create_text(
            x2 + r + self.GAP, y, text=second, fill=colors[1], font=text_font, anchor="w"
        )
        self._circle(x2, y, circles[1][0])
        self.create_text(x2, y, text=circles[1][2], fill=circles[1][1], font=num_font)

        line_start = first_end + self.LINE_GAP
        line_end = x2 - r - self.LINE_GAP
        if line_end > line_start:
            self.create_line(line_start, y, line_end, y, fill=palette.separator, width=1)


class DropZone(tk.Canvas):
    """虚线圆角框，内容放在正中。"""

    RADIUS = 8

    def __init__(self, parent: tk.Misc, height: int) -> None:
        super().__init__(parent, height=height, highlightthickness=0, bd=0)
        self._inner = tk.Frame(self, bd=0, highlightthickness=0)
        self._slot = self.create_window(0, 0, window=self._inner, anchor="center")
        self._palette: Palette | None = None
        self.bind("<Configure>", lambda _event: self._redraw())

    @property
    def inner(self) -> tk.Frame:
        return self._inner

    def set_palette(self, palette: Palette, bg: str) -> None:
        self._palette = palette
        self.configure(background=bg)
        self._inner.configure(background=palette.drop)
        self._redraw()

    def _redraw(self) -> None:
        palette = self._palette
        if palette is None:
            return
        width, height = self.winfo_width(), self.winfo_height()
        if width < 4 * self.RADIUS or height < 4 * self.RADIUS:
            return
        self.delete("zone")
        points = rounded_points(width, height, self.RADIUS)
        self.create_polygon(points, smooth=True, fill=palette.drop, outline="", tags="zone")
        self.create_polygon(
            points, smooth=True, fill="", outline=palette.drop_border, width=2, dash=(4, 3), tags="zone"
        )
        self.coords(self._slot, width // 2, height // 2)
        self.tag_raise(self._slot)


class ProgressBar(tk.Canvas):
    """细进度条，两端圆头。"""

    HEIGHT = 6

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0, bd=0)
        self._fraction = 0.0
        self._palette: Palette | None = None
        self._track = self.create_line(0, 0, 1, 0, width=4, capstyle="round")
        self._fill = self.create_line(0, 0, 1, 0, width=4, capstyle="round")
        self.bind("<Configure>", lambda _event: self._redraw())

    @property
    def fraction(self) -> float:
        return self._fraction

    def set_fraction(self, value: float) -> None:
        self._fraction = max(0.0, min(1.0, float(value)))
        self._redraw()

    def set_palette(self, palette: Palette, bg: str) -> None:
        self._palette = palette
        self.configure(background=bg)
        self._redraw()

    def _redraw(self) -> None:
        palette = self._palette
        if palette is None:
            return
        width, y = self.winfo_width(), self.HEIGHT // 2
        self.coords(self._track, 3, y, max(4, width - 3), y)
        self.itemconfigure(self._track, fill=palette.track)
        end = 3 + (width - 6) * self._fraction
        self.coords(self._fill, 3, y, end, y)
        self.itemconfigure(
            self._fill, fill=palette.accent, state="normal" if self._fraction > 0 else "hidden"
        )


class Card(tk.Frame):
    """1 像素边框的卡片：外层是边框色，内层 body 是面板色。"""

    def __init__(self, parent: tk.Misc, padding: int) -> None:
        super().__init__(parent, bd=0, highlightthickness=1)
        self.body = tk.Frame(self, bd=0, highlightthickness=0)
        self.body.pack(fill="both", expand=True, padx=padding, pady=padding)

    def set_palette(self, palette: Palette, _bg: str) -> None:
        self.configure(
            background=palette.border,
            highlightbackground=palette.border,
            highlightcolor=palette.border,
        )
        self.body.configure(background=palette.panel)