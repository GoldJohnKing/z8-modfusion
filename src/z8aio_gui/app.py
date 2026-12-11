"""两步向导界面：选择固件、生成并校验。"""

from __future__ import annotations

import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, ttk

import sv_ttk
from tkinterdnd2 import DND_FILES

from . import APP_AUTHOR, APP_NAME, APP_VERSION, REPO_URL, controller, theme
from .resources import Resources

STEP_ONE = "选择固件"
STEP_TWO = "生成并校验"
SELECT_LABEL = "选择原厂固件…"
DROP_HINT = "或把 Z_8_0311.bin 拖进窗口"
GENERATE_LABEL = "生成并校验"
HELP_LABEL = "帮助"
GITHUB_FALLBACK_LABEL = "GitHub"
ICON_TARGET_PX = 30
POLL_MS = 50

UPSTREAM_LINES = (
    "FENESTRA 扩展（胶片模拟等，存储卡加载六个组件文件）：fenestra-z8，CC BY-NC-SA 4.0",
    "单点被摄体侦测：z8-single-point-subject-detection，GPL-3.0",
    "存储卡自定义快门音：z8-card-wav，GPL-3.0-only",
    "主体识别模型优化：expeed7-models，上游仓库没有 LICENSE 文件",
    "N-RAW 画质行为修复、Live 录音保护：本项目，AGPL-3.0",
)


class App:
    """主窗口。拖拽登记用外部传入的 dnd 对象，Windows 上是 tkinterdnd2。"""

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
        self._build()
        self._apply_theme()
        self._register_drop_targets()
        root.bind("<FocusIn>", lambda _event: self._apply_theme())
        self._poll()

    # ---------- 界面搭建 ----------

    def _build(self) -> None:
        root = self._root
        root.title(APP_NAME)
        container = ttk.Frame(root, padding=16)
        container.pack(fill="both", expand=True)

        header = ttk.Frame(container)
        header.pack(fill="x")
        title_box = ttk.Frame(header)
        title_box.pack(side="left")
        ttk.Label(title_box, text=APP_NAME).pack(anchor="w")
        ttk.Label(title_box, text=f"{APP_AUTHOR} · {APP_VERSION}").pack(anchor="w")
        buttons = ttk.Frame(header)
        buttons.pack(side="right")
        self._github_button = self._make_github_button(buttons)
        self._github_button.pack(side="right")
        ttk.Button(buttons, text=HELP_LABEL, command=self._on_help).pack(
            side="right", padx=(0, 6)
        )

        stepper = ttk.Frame(container)
        stepper.pack(fill="x", pady=(14, 0))
        ttk.Label(stepper, text=STEP_ONE).pack(side="left")
        ttk.Separator(stepper, orient="horizontal").pack(
            side="left", fill="x", expand=True, padx=8
        )
        ttk.Label(stepper, text=STEP_TWO).pack(side="left")

        step_one = ttk.Frame(container)
        step_one.pack(fill="both", expand=True, pady=(12, 0))
        drop = ttk.Frame(step_one, padding=14)
        drop.pack(fill="x")
        ttk.Button(drop, text=SELECT_LABEL, command=self._on_select).pack()
        ttk.Label(drop, text=DROP_HINT).pack(pady=(6, 0))
        self._status = ttk.Label(step_one, text="")
        self._status.pack(anchor="w", pady=(10, 0))
        self._generate_button = ttk.Button(step_one, text=GENERATE_LABEL)
        self._generate_button.pack(anchor="e", pady=(14, 0))
        self._generate_button.state(["disabled"])

    def _make_github_button(self, parent: ttk.Frame) -> ttk.Button:
        icon_path = self._resources.root / "github.png"
        if icon_path.is_file():
            image = tk.PhotoImage(file=str(icon_path))
            factor = max(1, round(image.width() / ICON_TARGET_PX))
            if factor > 1:
                image = image.subsample(factor)
            self._icons.append(image)
            return ttk.Button(parent, image=image, command=self._on_github)
        return ttk.Button(parent, text=GITHUB_FALLBACK_LABEL, command=self._on_github)

    def _apply_theme(self) -> None:
        mode = theme.system_theme()
        if mode == self._theme:
            return
        sv_ttk.set_theme(mode)
        theme.apply_titlebar(self._root, mode == "dark")
        self._theme = mode

    def _register_drop_targets(self) -> None:
        if self._dnd is None:
            return
        stack = [self._root]
        while stack:
            widget = stack.pop()
            self._dnd.bindtarget(widget, DND_FILES)
            stack.extend(widget.winfo_children())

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
        self._status.configure(text="正在校验…")
        threading.Thread(target=self._check_worker, args=(path,), daemon=True).start()

    def _check_worker(self, path: Path) -> None:
        status = controller.check_input(path, self._resources.manifest)
        self._queue.put(("input", status))

    def _poll(self) -> None:
        while True:
            try:
                kind, payload = self._queue.get_nowait()
            except queue.Empty:
                break
            if kind == "input":
                self._status.configure(text=f"{payload.name} · {payload.message}")
        self._root.after(POLL_MS, self._poll)

    # ---------- 右上角按钮 ----------

    def _on_github(self) -> None:
        webbrowser.open(REPO_URL)

    def _on_help(self) -> tk.Toplevel:
        window = tk.Toplevel(self._root)
        window.title(f"{APP_NAME} 帮助")
        window.transient(self._root)
        text = tk.Text(window, wrap="word", width=72, height=24)
        scrollbar = ttk.Scrollbar(window, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        text.insert("1.0", self._help_text())
        text.configure(state="disabled")
        return window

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