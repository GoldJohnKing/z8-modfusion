"""两步向导界面：选择固件、生成并校验。视图按批准的演示稿搭建。"""

from __future__ import annotations

import gc
import os
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import sv_ttk
from tkinterdnd2 import DND_FILES

from . import APP_AUTHOR, APP_NAME, APP_VERSION, REPO_URL, controller, theme
from .resources import Resources
from .widgets import (
    MONO_PREFERENCE,
    SANS_PREFERENCE,
    Card,
    Dot,
    DropZone,
    ProgressBar,
    StepIndicator,
    pick_family,
    pixel_font,
)

STEP_ONE = "选择固件"
STEP_TWO = "生成并校验"
STEP_TITLES = (STEP_ONE, STEP_TWO)
SELECT_LABEL = "选择原厂固件…"
DROP_HINT = "或把 Z_8_0311.bin 拖进窗口"
GENERATE_LABEL = "生成并校验"
HELP_LABEL = "帮助"
GITHUB_FALLBACK_LABEL = "GitHub"
OPEN_LABEL = "打开输出文件夹"
COPY_LABEL = "复制哈希"
RESELECT_LABEL = "重新选择固件"
CHECKING_TEXT = "正在校验…"
PREPARING_TEXT = "准备生成…"
COMPARE_HINT = "请与发布页公布的 SHA-256 核对。"
COMPLETION_TEXT = (
    "把 out 文件夹里的所有文件拷贝到存储卡根目录。\n"
    "卡上只保留这一个 .bin 文件，其它 .bin 文件先删掉。\n"
    "然后在相机上执行固件升级。"
)
CLOSE_CONFIRM_TEXT = "正在生成，确定退出？\n退出后未完成的产物会在下次生成时删除。"
WINDOW_WIDTH = 432
ICON_TARGET_PX = 16
POLL_MS = 50
STEP_TOTAL = len(controller.STEP_LABELS)

UPSTREAM_LINES = (
    "FENESTRA 扩展（胶片模拟等，存储卡加载六个组件文件）：fenestra-z8，CC BY-NC-SA 4.0",
    "单点被摄体侦测：z8-single-point-subject-detection，GPL-3.0",
    "存储卡自定义快门音：z8-card-wav，GPL-3.0-only",
    "主体识别模型优化：expeed7-models，上游仓库没有 LICENSE 文件",
    "N-RAW 画质行为修复、Live 录音保护：本项目，AGPL-3.0",
)


class App:
    """主窗口。视图分两步；流程在 controller 里，这里只负责显示和转发命令。"""

    def __init__(
        self,
        root: tk.Tk,
        resources: Resources,
        out_dir: Path,
        dnd: object | None = None,
    ) -> None:
        self._root = root
        self._resources = resources
        self._out_dir = Path(out_dir)
        self._dnd = dnd
        self._queue: queue.Queue = queue.Queue()
        self._icons: list[tk.PhotoImage] = []
        self._theme: str | None = None
        self._selected_path: Path | None = None
        self._result_sha256: str | None = None
        self._generating = False
        self._step_count = 0
        self._after_id: str | None = None
        self._workers = 0
        self._gc_was_enabled: bool | None = None
        self._status_kind: str | None = None
        self._help_window: tk.Toplevel | None = None
        self._help_text_widget: tk.Text | None = None
        self._colored: list[tuple[tk.Widget, str]] = []
        self._custom: list[tuple[tk.Widget, str]] = []
        self._scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        self._fonts = self._make_fonts()
        self.palette = theme.palette_for(theme.system_theme())
        self._build()
        # sv_ttk 换主题时会在类绑定里用 tk_setPalette 改所有控件的底色，而实例绑定排在
        # 类绑定前面，所以推到空闲时再把自己的配色涂一遍。必须在第一次套主题之前登记。
        root.bind(
            "<<ThemeChanged>>",
            lambda _event: root.after_idle(self._apply_palette),
            add="+",
        )
        self._apply_theme()
        self._register_drop_targets()
        self._center()
        root.bind("<FocusIn>", lambda _event: self._apply_theme())
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.bind("<Destroy>", self._on_destroy)
        self._poll()

    # ---------- 给测试和自检看的只读信息 ----------

    @property
    def current_step(self) -> int:
        return self._stepper.current

    @property
    def step_one_done(self) -> bool:
        return self._stepper.first_done

    @property
    def progress_fraction(self) -> float:
        return self._progress.fraction

    def step_titles(self) -> tuple[str, str]:
        return self._stepper._titles

    def step_text(self) -> str:
        return str(self._step_label.cget("text"))

    def status_text(self) -> str:
        name = str(self._status_name.cget("text"))
        message = str(self._status_message.cget("text"))
        if name and message:
            return f"{name} · {message}"
        return name or message

    def result_text(self) -> str:
        labels = (
            self._result_title,
            self._result_file,
            self._result_actual,
            self._result_expected,
            self._result_hint,
        )
        return "\n".join(
            str(label.cget("text")) for label in labels if str(label.cget("text"))
        )

    # ---------- 界面搭建 ----------

    def _px(self, value: float) -> int:
        return max(1, round(value * self._scale))

    def _make_fonts(self) -> dict[str, tkfont.Font]:
        px = self._px
        sans = pick_family(self._root, SANS_PREFERENCE)
        mono = pick_family(self._root, MONO_PREFERENCE)
        return {
            "title": pixel_font(px(14), sans, "bold"),
            "author": pixel_font(px(10), sans),
            "body": pixel_font(px(12), sans),
            "body_bold": pixel_font(px(12), sans, "bold"),
            "small": pixel_font(px(10), sans),
            "status": pixel_font(px(11), sans),
            "step": pixel_font(px(10), sans),
            "step_num": pixel_font(px(10), sans),
            "card_title": pixel_font(px(12), sans, "bold"),
            "card_body": pixel_font(px(11), sans),
            "mono": pixel_font(px(9), mono),
            "link": pixel_font(px(10), sans),
        }

    def _frame(self, parent: tk.Misc, role: str = "window") -> tk.Frame:
        frame = tk.Frame(parent, bd=0, highlightthickness=0)
        self._colored.append((frame, role))
        return frame

    def _label(self, parent: tk.Misc, text: str, font: str, role: str, **kw) -> tk.Label:
        label = tk.Label(parent, text=text, font=self._fonts[font], bd=0, padx=0, pady=0, **kw)
        self._colored.append((label, role))
        return label

    def _build(self) -> None:
        root = self._root
        px = self._px
        root.title(APP_NAME)
        root.resizable(False, False)
        self._colored.append((root, "window"))

        style = ttk.Style(root)
        style.configure("TButton", padding=(px(12), px(4)), font=self._fonts["body"])
        style.configure(
            "Accent.TButton", padding=(px(14), px(5)), font=self._fonts["body_bold"]
        )
        style.configure("Icon.TButton", padding=px(5))

        outer = self._frame(root)
        outer.pack(fill="both", expand=True, padx=px(16), pady=px(14))

        header = self._frame(outer)
        header.pack(fill="x")
        title_box = self._frame(header)
        title_box.pack(side="left")
        self._label(title_box, APP_NAME, "title", "text").pack(anchor="w")
        self._label(
            title_box, f"{APP_AUTHOR} · {APP_VERSION}", "author", "secondary"
        ).pack(anchor="w")
        buttons = self._frame(header)
        buttons.pack(side="right")
        self._github_button = self._make_github_button(buttons)
        self._github_button.pack(side="right")
        ttk.Button(buttons, text=HELP_LABEL, command=self._on_help).pack(
            side="right", padx=(0, px(6))
        )

        self._stepper = StepIndicator(outer, STEP_TITLES, self._fonts)
        self._custom.append((self._stepper, "window"))
        self._stepper.pack(fill="x", pady=(px(12), 0))

        self._step_one = self._frame(outer)
        self._step_one.pack(fill="x", pady=(px(12), 0))
        self._drop = DropZone(self._step_one, px(92))
        self._custom.append((self._drop, "window"))
        self._drop.pack(fill="x")
        ttk.Button(self._drop.inner, text=SELECT_LABEL, command=self._on_select).pack()
        self._label(self._drop.inner, DROP_HINT, "small", "drop_hint").pack(
            pady=(px(6), 0)
        )

        self._status_row = self._frame(self._step_one)
        self._status_dot = Dot(self._status_row, px(10))
        self._custom.append((self._status_dot, "window"))
        self._status_dot.pack(side="left", padx=(0, px(6)))
        self._status_name = self._label(
            self._status_row, "", "status", "text", wraplength=px(250)
        )
        self._status_name.pack(side="left")
        self._status_message = self._label(self._status_row, "", "status", "text")
        self._status_message.pack(side="left", padx=(px(8), 0))

        self._footer = self._frame(self._step_one)
        self._footer.pack(fill="x", pady=(px(14), 0))
        self._generate_button = ttk.Button(
            self._footer, text=GENERATE_LABEL, style="Accent.TButton", command=self._on_generate
        )
        self._generate_button.pack(side="right")
        self._generate_button.state(["disabled"])

        self._step_two = self._frame(outer)
        self._progress = ProgressBar(self._step_two)
        self._custom.append((self._progress, "window"))
        self._progress.pack(fill="x", pady=(px(4), 0))
        self._step_label = self._label(self._step_two, "", "small", "secondary")
        self._step_label.pack(anchor="w", pady=(px(6), 0))
        # 生成期间先占住卡片的位置，窗口高度不会先缩后涨。
        self._spacer = self._frame(self._step_two)
        self._spacer.configure(height=px(120), width=1)
        self._spacer.pack(fill="x", pady=(px(12), 0))

        self._card = Card(self._step_two, px(10))
        self._custom.append((self._card, "panel"))
        title_row = self._frame(self._card.body, "card")
        self._result_dot = Dot(title_row, px(10))
        self._custom.append((self._result_dot, "panel"))
        self._result_dot.pack(side="left", padx=(0, px(6)))
        self._result_title = self._label(title_row, "", "card_title", "card_text")
        self._result_title.pack(side="left")
        title_row.pack(fill="x")
        self._result_file = self._label(self._card.body, "", "card_body", "card_secondary")
        hash_width = px(352)
        self._result_actual = self._label(
            self._card.body, "", "mono", "card_secondary", wraplength=hash_width, justify="left"
        )
        self._result_expected = self._label(
            self._card.body, "", "mono", "card_secondary", wraplength=hash_width, justify="left"
        )
        self._result_hint = self._label(self._card.body, "", "small", "card_secondary")
        # 明细行有内容才排进去；失败时卡片里不留空行。
        self._result_details = [
            (self._result_file, px(4)),
            (self._result_actual, px(3)),
            (self._result_expected, px(3)),
            (self._result_hint, px(4)),
        ]
        result_buttons = self._frame(self._card.body, "card")
        ttk.Button(result_buttons, text=OPEN_LABEL, command=self._on_open_out).pack(
            side="left"
        )
        self._copy_button = ttk.Button(
            result_buttons, text=COPY_LABEL, command=self._on_copy_hash
        )
        self._copy_button.pack(side="left", padx=(px(6), 0))
        self._result_buttons = result_buttons
        result_buttons.pack(fill="x", pady=(px(8), 0))

        self._more = self._label(
            self._step_two, f"{RESELECT_LABEL} ›", "link", "link", cursor="hand2"
        )
        self._more.bind("<Button-1>", lambda _event: self._on_reselect())
        self._more.pack(anchor="e", pady=(px(8), 0))

    def _make_github_button(self, parent: tk.Misc) -> ttk.Button:
        icon_path = self._resources.root / "github.png"
        if icon_path.is_file():
            image = tk.PhotoImage(file=str(icon_path))
            factor = max(1, round(image.width() / self._px(ICON_TARGET_PX)))
            if factor > 1:
                image = image.subsample(factor)
            self._icons.append(image)
            return ttk.Button(parent, image=image, style="Icon.TButton", command=self._on_github)
        return ttk.Button(parent, text=GITHUB_FALLBACK_LABEL, command=self._on_github)

    def _apply_theme(self) -> None:
        mode = theme.system_theme()
        if mode == self._theme:
            return
        self._theme = mode
        sv_ttk.set_theme(mode)
        theme.apply_titlebar(self._root, mode == "dark")
        self.palette = theme.palette_for(mode)
        self._apply_palette()

    def _apply_palette(self) -> None:
        palette = self.palette
        backgrounds = {
            "window": palette.window,
            "panel": palette.panel,
            "card": palette.panel,
            "drop": palette.drop,
            "drop_hint": palette.drop,
        }
        foregrounds = {
            "text": palette.text,
            "secondary": palette.secondary,
            "hint": palette.hint,
            "link": palette.link,
            "card_text": palette.text,
            "card_secondary": palette.secondary,
            "drop_hint": palette.hint,
        }
        for widget, role in self._colored:
            options = {"background": backgrounds.get(role, palette.window)}
            if role in foregrounds:
                options["foreground"] = foregrounds[role]
            widget.configure(**options)
        for widget, where in self._custom:
            widget.set_palette(palette, backgrounds[where])
        self._recolor_status()
        self._recolor_help()

    def _recolor_status(self) -> None:
        palette = self.palette
        color = {"ok": palette.ok, "bad": palette.bad, "hint": palette.hint}.get(
            self._status_kind
        )
        self._status_dot.set_color(color)
        if color is not None:
            self._status_message.configure(foreground=color)

    def _register_drop_targets(self) -> None:
        if self._dnd is None:
            return
        stack = [self._root]
        while stack:
            widget = stack.pop()
            self._dnd.bindtarget(widget, DND_FILES, self._on_drop)
            stack.extend(widget.winfo_children())

    def _center(self) -> None:
        root = self._root
        root.update_idletasks()
        width = self._px(WINDOW_WIDTH)
        height = max(1, root.winfo_reqheight())
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2 - 40)
        root.geometry(f"{width}x{height}+{x}+{y}")

    def _show_step_one(self) -> None:
        self._step_two.pack_forget()
        self._step_one.pack(fill="x", pady=(self._px(12), 0))
        self._center()

    def _show_step_two(self) -> None:
        self._step_one.pack_forget()
        self._step_two.pack(fill="x", pady=(self._px(12), 0))
        self._center()

    # ---------- 第一步 ----------

    def _on_select(self) -> None:
        chosen = filedialog.askopenfilename(
            title=SELECT_LABEL, filetypes=[("固件包", "*.bin")]
        )
        if chosen:
            self._start_check(Path(chosen))

    def _on_drop(self, event) -> None:
        path = controller.first_dropped_path(self._root.tk.splitlist(event.data))
        if path is not None:
            self._start_check(path)

    def _start_check(self, path: Path) -> None:
        self._set_status(CHECKING_TEXT, "", "hint")
        self._start_worker(self._check_worker, path)

    def _check_worker(self, path: Path) -> None:
        status = controller.check_input(path, self._resources.manifest)
        self._queue.put(("input", status))

    def _set_status(self, name: str, message: str, kind: str | None) -> None:
        self._status_kind = kind
        self._status_name.configure(text=name)
        self._status_message.configure(text=message)
        self._recolor_status()
        if name or message:
            if not self._status_row.winfo_manager():
                self._status_row.pack(
                    fill="x", pady=(self._px(10), 0), before=self._footer
                )
        else:
            self._status_row.pack_forget()
        self._center()

    def _poll(self) -> None:
        while True:
            try:
                kind, payload = self._queue.get_nowait()
            except queue.Empty:
                break
            if kind == "input":
                self._show_input(payload)
            elif kind == "step":
                self._show_step(payload)
            elif kind == "done":
                self._show_result(payload)
            elif kind == "error":
                self._show_error(payload)
            elif kind == "worker-done":
                self._workers -= 1
                if self._workers <= 0:
                    self._finish_workers()
        self._after_id = self._root.after(POLL_MS, self._poll)

    def _start_worker(self, target, *args) -> None:
        """在工作线程里跑纯 Python 的活。

        tkinter 不允许别的线程碰 Tk 对象，连垃圾回收都不行：工作线程里触发的回收
        可能把主线程丢下的 Tk 对象析构掉。所以开工前先在主线程回收一次并暂停自动
        回收，等结果回到主线程、工作线程都结束后再回收并恢复。
        """
        gc.collect()
        if self._workers == 0:
            self._gc_was_enabled = gc.isenabled()
            gc.disable()
        self._workers += 1
        threading.Thread(
            target=self._worker_wrapper, args=(target, *args), daemon=True
        ).start()

    def _worker_wrapper(self, target, *args) -> None:
        try:
            target(*args)
        finally:
            self._queue.put(("worker-done", None))

    def _finish_workers(self) -> None:
        gc.collect()
        if self._gc_was_enabled:
            gc.enable()
        self._workers = 0
        self._gc_was_enabled = None

    def _on_destroy(self, event) -> None:
        if event.widget is not self._root:
            return
        if self._after_id is not None:
            self._root.after_cancel(self._after_id)
            self._after_id = None
        self._finish_workers()

    def _show_input(self, status) -> None:
        kind = "ok" if status.matches else "bad"
        self._set_status(status.name, status.message, kind)
        self._selected_path = status.path if status.matches else None
        if status.matches:
            self._generate_button.state(["!disabled"])
        else:
            self._generate_button.state(["disabled"])

    # ---------- 第二步 ----------

    def _on_generate(self) -> None:
        if self._generating or self._selected_path is None:
            return
        state = controller.inspect_out(self._out_dir)
        if state.exists and not state.is_dir:
            messagebox.showerror("无法生成", f"{self._out_dir} 是文件，不是文件夹。")
            return
        if state.exists:
            confirmed = messagebox.askyesno(
                "确认删除 out 文件夹",
                f"{self._out_dir} 已存在，里面有 {state.file_count} 个文件。\n"
                "开始生成会删除整个文件夹。",
            )
            if not confirmed:
                return
            try:
                controller.delete_out(self._out_dir)
            except controller.OutError as exc:
                messagebox.showerror("无法删除 out 文件夹", str(exc))
                return
        self._start_generation()

    def _start_generation(self) -> None:
        self._generating = True
        self._enter_step_two()
        self._start_worker(self._generate_worker)

    def _enter_step_two(self) -> None:
        self._step_count = 0
        self._result_sha256 = None
        self._progress.set_fraction(0.0)
        self._step_label.configure(text=PREPARING_TEXT)
        self._clear_card()
        self._generate_button.state(["disabled"])
        self._stepper.set_state(2, True)
        self._show_step_two()

    def _generate_worker(self) -> None:
        try:
            result = controller.generate(
                stock=self._selected_path,
                resources=self._resources,
                out_dir=self._out_dir,
                on_step=self._queue_step,
            )
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("error", exc))
        else:
            self._queue.put(("done", result))

    def _queue_step(self, label: str) -> None:
        self._queue.put(("step", label))

    def _show_step(self, label: str) -> None:
        self._step_count += 1
        self._step_label.configure(text=label)
        self._progress.set_fraction(self._step_count / STEP_TOTAL)

    def _clear_card(self) -> None:
        self._card.pack_forget()
        for label, _pad in self._result_details:
            label.pack_forget()
            label.configure(text="")
        self._result_title.configure(text="")
        self._result_dot.set_color(None)
        if not self._spacer.winfo_manager():
            self._spacer.pack(fill="x", pady=(self._px(12), 0), before=self._more)

    def _fill_card(
        self,
        title: str,
        kind: str,
        file_line: str = "",
        actual: str = "",
        expected: str = "",
        hint: str = "",
    ) -> None:
        self._result_title.configure(text=title)
        self._result_dot.set_color(self.palette.ok if kind == "ok" else self.palette.bad)
        lines = (file_line, actual, expected, hint)
        for (label, pad), text in zip(self._result_details, lines, strict=True):
            label.configure(text=text)
            if text:
                if not label.winfo_manager():
                    label.pack(anchor="w", pady=(pad, 0), before=self._result_buttons)
            else:
                label.pack_forget()
        self._spacer.pack_forget()
        if not self._card.winfo_manager():
            self._card.pack(fill="x", pady=(self._px(12), 0), before=self._more)
        self._center()

    def _show_result(self, result) -> None:
        self._generating = False
        if result.result != "PASS":
            self._show_failure(result.message)
            return
        self._result_sha256 = result.output_sha256
        self._copy_button.state(["!disabled"])
        self._fill_card(
            result.message,
            "ok",
            file_line=f"{result.output_name} · {result.output_size} 字节",
            actual=f"实际 {result.output_sha256}",
            expected=f"期望 {result.expected_sha256}",
            hint=COMPARE_HINT,
        )
        messagebox.showinfo("生成完成", COMPLETION_TEXT)

    def _show_failure(self, message: str) -> None:
        self._result_sha256 = None
        self._copy_button.state(["disabled"])
        self._fill_card(message, "bad")

    def _show_error(self, exc: Exception) -> None:
        self._generating = False
        message = f"生成过程中出错：{exc}"
        self._show_failure(message)
        messagebox.showerror("生成出错", message)

    def _on_reselect(self) -> None:
        self._selected_path = None
        self._result_sha256 = None
        self._generate_button.state(["disabled"])
        self._set_status("", "", None)
        self._stepper.set_state(1, False)
        self._progress.set_fraction(0.0)
        self._step_label.configure(text="")
        self._clear_card()
        self._show_step_one()

    def _on_open_out(self) -> None:
        opener = getattr(os, "startfile", None)
        if opener is None:
            return
        try:
            opener(str(self._out_dir))
        except OSError as exc:
            messagebox.showerror("无法打开文件夹", str(exc))

    def _on_copy_hash(self) -> None:
        if self._result_sha256:
            self._root.clipboard_append(self._result_sha256)

    def _on_close(self) -> None:
        if self._generating and not messagebox.askyesno("正在生成", CLOSE_CONFIRM_TEXT):
            return
        self._root.destroy()

    # ---------- 右上角按钮 ----------

    def _on_github(self) -> None:
        webbrowser.open(REPO_URL)

    def _on_help(self) -> tk.Toplevel:
        window = self._help_window
        if window is not None and window.winfo_exists():
            window.lift()
            return window
        window = tk.Toplevel(self._root)
        window.title(f"{APP_NAME} 帮助")
        window.transient(self._root)
        text = tk.Text(
            window,
            wrap="word",
            width=76,
            height=26,
            bd=0,
            padx=14,
            pady=14,
            font=self._fonts["body"],
            spacing1=2,
            spacing3=4,
        )
        scrollbar = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        text.insert("1.0", self._help_text())
        text.configure(state="disabled")
        self._help_window = window
        self._help_text_widget = text
        self._recolor_help()
        return window

    def _recolor_help(self) -> None:
        window = self._help_window
        if window is None or not window.winfo_exists():
            return
        palette = self.palette
        window.configure(background=palette.window)
        self._help_text_widget.configure(
            background=palette.panel,
            foreground=palette.text,
            highlightthickness=1,
            highlightbackground=palette.border,
        )

    def _help_text(self) -> str:
        lines = [
            f"{APP_NAME} {APP_VERSION}",
            "",
            "使用方法",
            (
                "1. 点「选择原厂固件…」，选中 Nikon 官方 Z8 原厂升级包 Z_8_0311.bin；"
                "也可以把它拖进窗口。"
            ),
            "2. 状态行显示「SHA-256 与期望值一致」后，点「生成并校验」。",
            (
                "3. 生成完成后，把 out 文件夹里的所有文件拷贝到存储卡根目录，"
                "然后在相机上执行固件升级。"
            ),
            "",
            "包含的上游项目和功能",
            *UPSTREAM_LINES,
            "",
            "FENESTRA 卡文件仅限非商业使用。",
            f"项目仓库：{REPO_URL}",
            "",
            "许可全文",
        ]
        for name in sorted(self._resources.licenses):
            lines.append(f"===== {name} =====")
            lines.append(self._resources.licenses[name].read_text(encoding="utf-8"))
        return "\n".join(lines)