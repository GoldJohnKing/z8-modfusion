"""两步向导的主窗口和流程接线。视图按批准的演示稿搭建，流程在 controller 里。

后台任务跑在 QThread 里，结果用信号送回主线程；Qt 对象只在主线程碰。
"""

from __future__ import annotations

import math
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from z8aio.catalog import CATEGORIES, DEFAULT_SELECTION

from . import APP_AUTHOR, APP_NAME, APP_VERSION, REPO_URL, card_io, controller, theme
from .companion_tools import (
    COMPANION_TOOLS,
    EMBEDDED_TOOL_KINDS,
    MANUAL_KEYS,
    MANUAL_SECTION_TITLE,
    CompanionToolError,
    default_tools_cache_dir,
    default_tools_cache_root,
    get_tool_spec,
    staged_rel_path,
    sync_tool_file,
)
from .model_catalog import load_model_info
from .resources import Resources, exe_dir, firmware_short_version
from .widgets import (
    Card,
    CompanionToolsView,
    Dot,
    DropZone,
    ModelSelectorCard,
    ModeSwitcher,
    Pages,
    ProgressBar,
    StepIndicator,
)

if TYPE_CHECKING:
    from .help_window import HelpWindow


def __getattr__(name: str):
    """按需解析帮助窗口类，避免正常启动时加载整套帮助内容。"""
    if name == "HelpWindow":
        from .help_window import HelpWindow

        return HelpWindow
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


MODE_FIRMWARE = "firmware"
MODE_TOOLS = "tools"
MODE_FIRMWARE_LABEL = "固件生成"
MODE_TOOLS_LABEL = "配套工具"
GOTO_TOOLS_LABEL = "前往配套工具"

STEP_ONE = "选择固件"
STEP_TWO = "生成并校验"
STEP_TITLES = (STEP_ONE, STEP_TWO)
SELECT_LABEL = "选择原厂固件…"
DROP_HINT_TEMPLATE = "或把 {filename} 拖进窗口"
GENERATE_LABEL = "生成并校验"
UPDATE_MODELS_LABEL = "更新对焦优化模型"
HELP_LABEL = "帮助"
GITHUB_FALLBACK_LABEL = "GitHub"
OPEN_LABEL = "打开目标文件夹"
COPY_LABEL = "复制哈希"
RESELECT_LABEL = "重新选择固件"
CHECKING_TEXT = "正在校验…"
PREPARING_TEXT = "准备生成…"
PREPARING_UPDATE_TEXT = "准备更新模型…"
COMPARE_HINT = "请与发布页公布的 SHA-256 核对。"
SELECT_TARGET_TITLE = "选择存储卡根目录"
SELECT_TARGET_HINT = "请选择存储卡根目录（不要选 DCIM 或 FWEXT 子目录）。"
BIN_CONFIRM_TITLE = "确认删除固件文件"
BIN_CONFIRM_TEMPLATE = (
    "下列文件将从存储卡上删除，请确认：\n\n{names}\n\n"
    "如果你把回退用的固件放在卡上，它也会被删除，请先备份。"
)
COMPLETION_TEXT_TEMPLATE = (
    "固件和模型文件已经写入存储卡。\n"
    "之后在相机上执行固件升级，升级完成后删除卡根的 {output_name}，保留 FWEXT 文件夹。\n"
    "卡上只保留这一个 .bin 文件。\n"
    "FWEXT 里是这次选定的对焦优化模型文件，固件从卡上读取它们；"
    "扩展功能的启停在相机的 Z8 扩展设置里。\n"
    "这次写入的明细见结果区，构建留档在 {build_dir}。"
)
UPDATE_COMPLETION_TEXT_TEMPLATE = (
    "模型文件已经写入存储卡的 FWEXT 文件夹，固件没有改动，不需要刷机。\n"
    "在相机上重启后生效；扩展功能的启停在相机的 Z8 扩展设置里。\n"
    "这次写入的明细见结果区，构建留档在 {build_dir}。"
)
CLOSE_CONFIRM_TEXT = "正在生成，确定现在关闭窗口？"
# 目标文件夹选择记住上次路径用的键。
_LAST_TARGET_KEY = "last_target"


def completion_text(output_name: str | None, build_dir: str | None) -> str:
    """生成完成框的文字：写入卡里的说明加构建留档路径。"""
    return COMPLETION_TEXT_TEMPLATE.format(
        output_name=output_name or "升级包", build_dir=build_dir or "临时目录"
    )


def update_completion_text(build_dir: str | None) -> str:
    """更新模型完成框的文字。"""
    return UPDATE_COMPLETION_TEXT_TEMPLATE.format(build_dir=build_dir or "临时目录")
# 配套工具按钮忙碌状态的最短显示时间。同步比它快结束时，按钮再转一会儿才恢复。
TOOL_BUSY_MIN_MS = 300
WINDOW_WIDTH = 648
# Qt 的 QWIDGETSIZE_MAX，setMaximumSize 的无限制上限。
_QT_MAX_SIZE = 16777215
ICON_PX = 16
# 右上角两个图标按钮一样大，都是正方形。
HEADER_BUTTON_PX = 40
STEP_TOTAL = len(controller.STEP_LABELS)

class _ToolsScrollArea(QScrollArea):
    """配套工具页滚动容器。固定高度时让页面栈按固定高度计算窗口尺寸。"""

    def sizeHint(self) -> QSize:
        hint = super().sizeHint()
        if self.minimumHeight() == self.maximumHeight() and self.minimumHeight() > 0:
            return QSize(hint.width(), self.minimumHeight())
        return hint


class _Failed:
    """把后台任务抛出的异常带回主线程。"""

    __slots__ = ("exc",)

    def __init__(self, exc: BaseException) -> None:
        self.exc = exc


class _Worker(QThread):
    """在独立线程里跑一个纯 Python 函数，结果用信号送回主线程。"""

    progressed = Signal(str)
    delivered = Signal(object)

    def __init__(self, function, with_progress: bool) -> None:
        super().__init__()
        self._function = function
        self._with_progress = with_progress

    def run(self) -> None:
        try:
            if self._with_progress:
                result = self._function(self.progressed.emit)
            else:
                result = self._function()
        except Exception as exc:  # noqa: BLE001
            self.delivered.emit(_Failed(exc))
        else:
            self.delivered.emit(result)


class App(QWidget):
    """主窗口。两步向导；流程在 controller 里，这里只负责显示和转发命令。"""

    def __init__(
        self,
        resources: Resources,
        parent: QWidget | None = None,
        *,
        tools_cache_dir: Path | None = None,
        tools_cache_root: Path | None = None,
        tool_busy_min_ms: int | None = None,
    ) -> None:
        super().__init__(parent)
        self._resources = resources
        self._result_target: Path | None = None
        self._last_target: Path | None = None
        self._step_total = STEP_TOTAL
        if tools_cache_dir is None:
            self._tools_cache_dir = default_tools_cache_dir()
            self._tools_cache_root = (
                default_tools_cache_root()
                if tools_cache_root is None
                else Path(tools_cache_root)
            )
        else:
            self._tools_cache_dir = Path(tools_cache_dir)
            self._tools_cache_root = (
                Path(tools_cache_root) if tools_cache_root is not None else None
            )
        self._selected_path: Path | None = None
        self._result_sha256: str | None = None
        self._generating = False
        self._checking = False
        self._closing = False
        self._confirming_close = False
        self._pending_generated: object | None = None
        self._pending_tool_results: list[tuple[str, object]] = []
        self._color_scheme_connected = False
        self._step_count = 0
        self._status_kind: str | None = None
        self._card_kind: str | None = None
        self._workers: list[_Worker] = []
        self._syncing_tools: set[str] = set()
        # 每个工具的忙碌状态从什么时候开始（单调时钟），以及等最短忙碌时间过去的单次定时器。
        self._tool_busy_min_ms = (
            TOOL_BUSY_MIN_MS if tool_busy_min_ms is None else tool_busy_min_ms
        )
        self._tool_busy_since: dict[str, float] = {}
        self._tool_hold_timers: dict[str, QTimer] = {}
        self._native_tool_handlers: dict[str, Callable[[], QWidget | None]] = {}
        self._native_tool_windows: dict[str, QWidget] = {}
        self._help_window: HelpWindow | None = None
        self._relayout_timer = QTimer(self)
        self._relayout_timer.setSingleShot(True)
        self._relayout_timer.timeout.connect(self._apply_size_hint)
        theme.load_embedded_fonts(resources.fonts)
        mode = theme.system_theme()
        self.palette = theme.palette_for(mode)
        # 先套全局调色板与样式，避免控件先用默认字体构建后再整棵树重刷。
        application = QApplication.instance()
        if application is not None:
            theme.apply_palette(application, mode)
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.setFixedWidth(WINDOW_WIDTH)
        self._build()
        self._apply_theme(mode, apply_palette=False)
        self._firmware_expanded_max_height = (
            self._compute_firmware_expanded_max_height()
        )
        self._tools_scroll.setMaximumHeight(self._firmware_expanded_max_height)
        QApplication.styleHints().colorSchemeChanged.connect(
            self.on_color_scheme_changed
        )
        self._color_scheme_connected = True
        self._relayout()
        self._center()

    # ---------- 只读信息 ----------

    @property
    def current_mode(self) -> str:
        return self._mode_switcher.current_mode

    def companion_tool_keys(self) -> tuple[str, ...]:
        return self._companion_view.card_keys()

    @property
    def current_step(self) -> int:
        return self._stepper.current

    @property
    def step_one_done(self) -> bool:
        return self._stepper.first_done

    @property
    def progress_fraction(self) -> float:
        return self._progress.fraction

    @property
    def is_generating(self) -> bool:
        return self._generating

    @property
    def is_checking(self) -> bool:
        return self._checking

    @property
    def model_selector(self) -> ModelSelectorCard:
        return self._model_selector

    def model_selection(self) -> dict[str, str]:
        return self._model_selector.selection()

    def step_titles(self) -> tuple[str, str]:
        return self._stepper.titles

    def status_text(self) -> str:
        name = self._status_name.text()
        message = self._status_message.text()
        if name and message:
            return f"{name} · {message}"
        return name or message

    def status_message_color(self) -> str | None:
        """按当前配色取状态提示的颜色；记的是状态类别，切主题后颜色跟着变。"""
        return {
            "ok": self.palette.ok,
            "bad": self.palette.bad,
            "hint": self.palette.hint,
        }.get(self._status_kind or "")

    def step_text(self) -> str:
        return self._step_label.text()

    def result_text(self) -> str:
        return "\n".join(
            label.text() for label in self._result_labels() if label.text()
        )

    def github_button_icon(self) -> QIcon:
        return self._github_button.icon()

    def help_button_icon(self) -> QIcon:
        return self._help_button.icon()

    def header_buttons(self) -> tuple[QPushButton, QPushButton]:
        """右上角的两个按钮：GitHub 和帮助。"""
        return self._github_button, self._help_button

    # ---------- 搭建 ----------

    def _label(self, text: str, role: str, tone: str = "") -> QLabel:
        """字号和颜色都交给样式表：样式表里的字体规则会盖掉 setFont，所以不逐个设字体。"""
        label = QLabel(text)
        label.setProperty("role", role)
        if tone:
            label.setProperty("tone", tone)
        return label

    @staticmethod
    def _row() -> QWidget:
        widget = QWidget()
        widget.setObjectName("row")
        return widget

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(0)

        header = self._row()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        title_box = self._row()
        title_layout = QVBoxLayout(title_box)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(2)
        title_layout.addWidget(self._label(APP_NAME, "title"))
        title_layout.addWidget(self._label(f"{APP_AUTHOR} · {APP_VERSION}", "author", "secondary"))
        # 内嵌固件补丁的版本行：从数据目录的 manifest 派生，不硬编码，
        # 多个版本的 exe 并存时，界面能对上各自内嵌的补丁。
        fw_line = f"内嵌 {firmware_short_version(self._resources.manifest.version)} 版本固件补丁"
        title_layout.addWidget(self._label(fw_line, "author", "secondary"))

        header_layout.addWidget(title_box)
        header_layout.addStretch(1)
        self._github_button = self._make_header_button(REPO_URL, self.open_github)
        header_layout.addWidget(self._github_button)
        self._help_button = self._make_header_button(HELP_LABEL, self.show_help)
        header_layout.addWidget(self._help_button)
        root.addWidget(header)

        root.addSpacing(16)
        self._mode_switcher = ModeSwitcher(
            [
                (MODE_FIRMWARE, MODE_FIRMWARE_LABEL, None),
                (MODE_TOOLS, MODE_TOOLS_LABEL, len(COMPANION_TOOLS)),
            ],
            self.palette,
        )
        self._mode_switcher.mode_changed.connect(self.set_mode)
        root.addWidget(self._mode_switcher)
        root.addSpacing(18)

        self._mode_pages = Pages()
        self._mode_pages.setObjectName("row")
        root.addWidget(self._mode_pages)

        firmware_page = self._row()
        firmware_layout = QVBoxLayout(firmware_page)
        firmware_layout.setContentsMargins(0, 0, 0, 0)
        firmware_layout.setSpacing(0)

        self._stepper = StepIndicator(STEP_TITLES, self.palette)
        firmware_layout.addWidget(self._stepper)
        firmware_layout.addSpacing(18)

        self._pages = Pages()
        self._pages.setObjectName("row")
        firmware_layout.addWidget(self._pages)

        page_one = self._row()
        one = QVBoxLayout(page_one)
        one.setContentsMargins(0, 0, 0, 0)
        one.setSpacing(0)
        zone = DropZone()
        select_button = QPushButton(SELECT_LABEL)
        select_button.clicked.connect(self.select_firmware)
        self._select_button = select_button
        zone.body.addWidget(select_button, 0, Qt.AlignmentFlag.AlignCenter)
        zone.body.addSpacing(8)
        drop_hint = DROP_HINT_TEMPLATE.format(
            filename=self._resources.manifest.stock.filename
        )
        zone.body.addWidget(
            self._label(drop_hint, "small", "hint"), 0, Qt.AlignmentFlag.AlignCenter
        )
        one.addWidget(zone)
        self._status_row = self._row()
        status_layout = QHBoxLayout(self._status_row)
        status_layout.setContentsMargins(0, 14, 0, 0)
        status_layout.setSpacing(9)
        self._status_dot = Dot(self.palette.window)
        status_layout.addWidget(self._status_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._status_name = self._label("", "status")
        status_layout.addWidget(self._status_name)
        self._status_message = self._label("", "status")
        status_layout.addWidget(self._status_message)
        status_layout.addStretch(1)
        one.addWidget(self._status_row)
        self._status_row.hide()
        model_info = load_model_info(self._resources.model_info_path)
        model_row = self._row()
        model_row_layout = QVBoxLayout(model_row)
        model_row_layout.setContentsMargins(0, 14, 0, 0)
        model_row_layout.setSpacing(0)
        self._model_selector = ModelSelectorCard(
            model_info,
            palette=self.palette,
            help_svg_path=self._resources.root / "help.svg",
        )
        self._model_selector.toggled.connect(lambda _exp: self._relayout())
        model_row_layout.addWidget(self._model_selector)
        one.addWidget(model_row)
        footer = self._row()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 18, 0, 0)
        self._update_models_button = QPushButton(UPDATE_MODELS_LABEL)
        self._update_models_button.clicked.connect(self.update_models)
        footer_layout.addWidget(self._update_models_button)
        footer_layout.addStretch(1)
        self._generate_button = QPushButton(GENERATE_LABEL)
        self._generate_button.setObjectName("primary")
        self._generate_button.clicked.connect(self.generate)
        self._generate_button.setEnabled(False)
        footer_layout.addWidget(self._generate_button)
        one.addWidget(footer)
        self._page_one = page_one
        self._pages.addWidget(page_one)

        page_two = self._row()
        two = QVBoxLayout(page_two)
        two.setContentsMargins(0, 0, 0, 0)
        two.setSpacing(0)
        self._progress = ProgressBar()
        two.addWidget(self._progress)
        self._step_label = self._label("", "small", "secondary")
        self._step_label.setContentsMargins(0, 10, 0, 0)
        two.addWidget(self._step_label)
        # 卡片和底栏的顶部间距各自挂在外层容器的边距上，隐藏时不留空白。
        self._card_row = self._row()
        card_row_layout = QVBoxLayout(self._card_row)
        card_row_layout.setContentsMargins(0, 16, 0, 0)
        card_row_layout.setSpacing(0)
        self._card = Card()
        card_row_layout.addWidget(self._card)
        self._card.hide()
        self._card_row.hide()
        two.addWidget(self._card_row)
        self._build_card()
        bottom = self._row()
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(0, 14, 0, 0)
        bottom_layout.addStretch(1)
        reselect_button = QPushButton(RESELECT_LABEL)
        # 和「生成并校验」同一个 objectName，走样式表里同一条主按钮规则。
        reselect_button.setObjectName("primary")
        reselect_button.clicked.connect(self.reselect)
        self._reselect_button = reselect_button
        self._reselect_row = bottom
        bottom_layout.addWidget(reselect_button)
        two.addWidget(bottom)
        self._page_two = page_two
        self._pages.addWidget(page_two)
        self._pages.setCurrentIndex(0)

        self._firmware_page = firmware_page
        self._mode_pages.addWidget(firmware_page)

        self._companion_view = CompanionToolsView(COMPANION_TOOLS, self.palette)
        self._companion_view.tool_requested.connect(self.open_companion_tool)
        # 两份使用手册排在配套工具之后，前面加一行「使用手册」分组标题（设计 D19）。
        # 注册表里每一份手册的卡片都在时才加，缺任何一份都不加。
        card_keys = self._companion_view.card_keys()
        if MANUAL_KEYS and all(key in card_keys for key in MANUAL_KEYS):
            self._companion_view.add_section_title(MANUAL_SECTION_TITLE, MANUAL_KEYS[0])
        self._tools_scroll = _ToolsScrollArea(self)
        self._tools_scroll.setObjectName("toolsScroll")
        self._tools_scroll.setWidgetResizable(True)
        self._tools_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._tools_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._tools_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._tools_scroll.setWidget(self._companion_view)
        self._mode_pages.addWidget(self._tools_scroll)
        self._mode_pages.setCurrentIndex(0)
        self.register_native_tool("shutter_clipper", self._create_shutter_sound_tool)

    def _compute_firmware_expanded_max_height(self) -> int:
        """量出固件页在选中文件、展开自定义模型区域时的最大页面高度。"""
        was_expanded = self._model_selector.is_expanded()
        status_hidden = self._status_row.isHidden()
        old_name = self._status_name.text()
        old_message = self._status_message.text()
        with QSignalBlocker(self._model_selector):
            try:
                self._model_selector.set_expanded(True)
                if not old_name:
                    self._status_name.setText("示例固件.bin")
                if not old_message:
                    self._status_message.setText("SHA-256 与期望值一致")
                self._status_row.setVisible(True)
                self._activate_firmware_layouts()
                self._firmware_page.updateGeometry()
                height = self._firmware_page.sizeHint().height()
            finally:
                self._model_selector.set_expanded(was_expanded)
                self._status_name.setText(old_name)
                self._status_message.setText(old_message)
                self._status_row.setVisible(not status_hidden)
                self._activate_firmware_layouts()
                self._firmware_page.updateGeometry()
        return max(1, height)

    def _activate_firmware_layouts(self) -> None:
        """展开或收起模型区域后，从内到外激活整页布局并刷新尺寸缓存。"""
        self._pages.updateGeometry()

        def visit(widget: QWidget) -> None:
            for child in widget.children():
                if isinstance(child, QWidget):
                    visit(child)
            widget.updateGeometry()
            layout = widget.layout()
            if layout is not None:
                layout.invalidate()
                layout.activate()

        visit(self._firmware_page)

    def _build_card(self) -> None:
        title_row = self._row()
        title_layout = QHBoxLayout(title_row)
        title_layout.setContentsMargins(0, 0, 0, 0)
        title_layout.setSpacing(9)
        self._result_dot = Dot(self.palette.panel)
        title_layout.addWidget(self._result_dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._result_title = self._label("", "card_title")
        title_layout.addWidget(self._result_title)
        title_layout.addStretch(1)
        self._card.body.addWidget(title_row)

        # 明细行一直留在布局里，有内容才显示；间距挂在各自的边距上，隐藏时不占位。
        gaps = (8, 4, 5, 2, 7)
        labels = [
            self._label("", "card_body"),
            self._label("", "small", "secondary"),
            self._label("", "mono"),
            self._label("", "mono"),
            self._label("", "small", "secondary"),
        ]
        (
            _result_file,
            _result_models,
            self._result_actual,
            self._result_expected,
            _result_hint,
        ) = labels
        self._result_details = list(labels)
        for label, gap in zip(labels, gaps, strict=True):
            label.setContentsMargins(0, gap, 0, 0)
            label.hide()
            self._card.body.addWidget(label)
        for label in (self._result_actual, self._result_expected):
            label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )

        buttons = self._row()
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 14, 0, 0)
        buttons_layout.setSpacing(8)
        self._open_button = QPushButton(OPEN_LABEL)
        self._open_button.clicked.connect(self.open_out_dir)
        self._open_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        buttons_layout.addWidget(self._open_button)
        self._copy_button = QPushButton(COPY_LABEL)
        self._copy_button.clicked.connect(self.copy_hash)
        self._copy_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        buttons_layout.addWidget(self._copy_button)
        self._goto_tools_button = QPushButton(GOTO_TOOLS_LABEL)
        self._goto_tools_button.setAutoDefault(False)
        self._goto_tools_button.clicked.connect(lambda: self.set_mode(MODE_TOOLS))
        self._goto_tools_button.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self._goto_tools_button.setEnabled(False)
        self._goto_tools_button.hide()
        buttons_layout.addWidget(self._goto_tools_button)
        buttons_layout.addStretch(1)
        self._card.body.addWidget(buttons)

    def page_widgets(self) -> tuple[QWidget, QWidget]:
        return self._page_one, self._page_two

    def _result_labels(self) -> list[QLabel]:
        return [self._result_title, *self._result_details]

    # ---------- 主题 ----------

    def _apply_theme(self, mode: str, *, apply_palette: bool = True) -> None:
        self.palette = theme.palette_for(mode)
        if apply_palette:
            theme.apply_palette(QApplication.instance(), mode)
        palette = self.palette
        self._mode_switcher.set_palette(palette)
        self._companion_view.set_palette(palette)
        self._stepper.set_palette(palette)
        self._status_dot.set_background(palette.window)
        self._result_dot.set_background(palette.panel)
        self._recolor_status()
        self._recolor_card()
        self._apply_header_icon(self._github_button, "github.svg", GITHUB_FALLBACK_LABEL)
        self._apply_header_icon(self._help_button, "help.svg", "?")
        self._model_selector.set_palette(palette)
        if self._help_window is not None:
            self._help_window.set_palette(palette)
        for key, tool_window in list(self._native_tool_windows.items()):
            try:
                setter = getattr(tool_window, "set_palette", None)
                if callable(setter):
                    setter(palette)
            except RuntimeError:
                self._native_tool_windows.pop(key, None)

    def on_color_scheme_changed(self, scheme: Qt.ColorScheme) -> None:
        mode = "dark" if scheme == Qt.ColorScheme.Dark else "light"
        self._apply_theme(mode)

    def _make_header_button(self, tooltip: str, slot) -> QPushButton:
        button = QPushButton()
        button.setObjectName("icon")
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(HEADER_BUTTON_PX, HEADER_BUTTON_PX)
        button.setIconSize(QSize(ICON_PX, ICON_PX))
        button.clicked.connect(slot)
        return button

    def _apply_header_icon(self, button: QPushButton, filename: str, fallback: str) -> None:
        icon = self._svg_icon(filename)
        button.setIcon(icon or QIcon())
        button.setText("" if icon is not None else fallback)

    def _svg_icon(self, filename: str) -> QIcon | None:
        """把数据目录里的 SVG 按当前配色的文字颜色填色，渲染成图标。"""
        svg_path = self._resources.root / filename
        if not svg_path.is_file():
            return None
        try:
            source = svg_path.read_text(encoding="utf-8")
            source = re.sub(r'fill="[^"]*"', f'fill="{self.palette.text}"', source, count=1)
            renderer = QSvgRenderer(source.encode("utf-8"))
            if not renderer.isValid():
                return None
            icon = QIcon()
            for scale in (1, 2):
                side = ICON_PX * scale
                pixmap = QPixmap(side, side)
                pixmap.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pixmap)
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                renderer.render(painter)
                painter.end()
                pixmap.setDevicePixelRatio(scale)
                icon.addPixmap(pixmap)
            return icon
        except (OSError, ValueError):
            return None

    # ---------- 布局 ----------

    def _relayout(self) -> None:
        """内容变了就按内容调整窗口大小。不挪位置：用户把窗口拖到哪就留在哪。"""
        max_height = getattr(self, "_firmware_expanded_max_height", 0)
        if max_height > 0:
            content_width = max(1, self.width() - 48 - 12)
            if self._companion_view.hasHeightForWidth():
                content_height = self._companion_view.heightForWidth(content_width)
            else:
                content_height = self._companion_view.sizeHint().height()
            self._tools_scroll.setFixedHeight(
                max(1, min(content_height, max_height))
            )
        # 隐藏或显示子控件后，内层布局的缓存要等下一次事件循环才刷新；
        # 同步失效并重算一遍，同时在事件循环下一拍再对齐一次 sizeHint，确保一定缩回。
        for child_layout in self.findChildren(QLayout):
            child_layout.invalidate()
        self._page_one.updateGeometry()
        self._page_two.updateGeometry()
        self._pages.updateGeometry()
        self._firmware_page.updateGeometry()
        self._companion_view.updateGeometry()
        self._tools_scroll.updateGeometry()
        self._mode_pages.updateGeometry()
        self.updateGeometry()
        self._apply_size_hint()
        self._relayout_timer.start(0)

    def _apply_size_hint(self) -> None:
        root = self.layout()
        if root is not None:
            root.invalidate()
            root.activate()
        self.setMinimumSize(WINDOW_WIDTH, 0)
        self.setMaximumSize(WINDOW_WIDTH, _QT_MAX_SIZE)
        self.adjustSize()
        if root is not None:
            root.activate()
        if root is not None and root.hasHeightForWidth():
            target_h = root.heightForWidth(self.width())
        else:
            target_h = self.sizeHint().height()
        if target_h > 0:
            self.setFixedSize(self.width(), target_h)
        else:
            self.setFixedSize(self.width(), self.height())

    def _center(self) -> None:
        screen = self.screen()
        if screen is not None:
            center = screen.availableGeometry().center()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2 - 40)

    # ---------- 第一步：选文件 ----------

    def select_firmware(self) -> None:
        path, _chosen_filter = QFileDialog.getOpenFileName(
            self, SELECT_LABEL, "", "固件包 (*.bin)"
        )
        if path:
            self._start_check(Path(path))

    def handle_drop(self, urls) -> bool:
        """拖进来时取第一个本地文件去校验，返回「有没有接下这次拖放」。

        多个本地文件时只用第一个，并在状态行里说明还有几个没有用。
        不是本地文件的（比如链接）忽略。只有第一步、空闲时才接。
        """
        local = [url for url in urls if url.isLocalFile()]
        if not local or not self._accepts_drop():
            return False
        self._start_check(Path(local[0].toLocalFile()), extra=len(local) - 1)
        return True

    def dragEnterEvent(self, event) -> None:
        if (
            self._accepts_drop()
            and event.mimeData().hasUrls()
            and any(url.isLocalFile() for url in event.mimeData().urls())
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if self.handle_drop(event.mimeData().urls()):
            event.acceptProposedAction()
        else:
            event.ignore()

    def _accepts_drop(self) -> bool:
        return (
            self.current_mode == MODE_FIRMWARE
            and not (self._generating or self._checking)
            and self.current_step == 1
        )

    def _update_busy_controls(self) -> None:
        """后台任务运行期间，选文件和重新选择都不响应。"""
        idle = not (self._generating or self._checking)
        self._select_button.setEnabled(idle)
        self._model_selector.set_controls_enabled(idle)
        # 「重新选择固件」生成结束后才出现，生成期间连同外层行一起隐藏，不留空白。
        self._reselect_button.setEnabled(idle)
        self._reselect_button.setVisible(idle)
        self._reselect_row.setVisible(idle)
        # 「更新对焦优化模型」不依赖固件选择，空闲即可用，忙碌时禁用。
        self._update_models_button.setEnabled(idle)

    def _start_check(self, path: Path, extra: int = 0) -> None:
        if self._generating or self._checking:
            return
        self._checking = True
        self._update_busy_controls()
        # 上一次选中的文件作废：新文件校验不过时，不能还能拿旧文件去生成。
        self._selected_path = None
        self._generate_button.setEnabled(False)
        self._set_status(CHECKING_TEXT, "", "hint")
        manifest = self._resources.manifest

        def done(payload) -> None:
            self._checking = False
            self._update_busy_controls()
            if self._closing:
                return
            if isinstance(payload, _Failed):
                QMessageBox.critical(self, "无法校验", f"读取文件时出错：{payload.exc}")
                self._set_status("", "", None)
                return
            self._show_input(payload, extra=extra)

        self._start_worker(lambda: controller.check_input(path, manifest), False, done)

    def _set_status(self, name: str, message: str, kind: str | None) -> None:
        self._status_name.setText(name)
        self._status_message.setText(message)
        self._status_kind = kind
        self._recolor_status()
        if name or message:
            self._status_row.show()
        else:
            self._status_row.hide()
        self._relayout()

    def _recolor_status(self) -> None:
        color = self.status_message_color()
        self._status_dot.set_color(color)
        self._status_message.setStyleSheet(
            f"color: {color or self.palette.text}; background: transparent;"
        )
        if self._status_name.text() == CHECKING_TEXT:
            self._status_name.setStyleSheet(
                f"color: {self.palette.secondary}; background: transparent;"
            )
        else:
            self._status_name.setStyleSheet("background: transparent;")

    def _show_input(self, status, extra: int = 0) -> None:
        kind = "ok" if status.matches else "bad"
        message = status.message
        if extra:
            message += f"（另外 {extra} 个文件没有用）"
        self._set_status(status.name, message, kind)
        self._selected_path = status.path if status.matches else None
        self._generate_button.setEnabled(status.matches)

    # ---------- 第二步：生成 ----------

    def generate(self) -> None:
        if self._generating or self._checking or self._selected_path is None:
            return
        target = self._select_target()
        if target is None:
            return
        bin_names = card_io.scan_bin_files(target)
        if bin_names:
            listed = "\n".join(bin_names)
            answer = QMessageBox.question(
                self,
                BIN_CONFIRM_TITLE,
                BIN_CONFIRM_TEMPLATE.format(names=listed),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self._generating = True
        self._step_total = STEP_TOTAL
        self._result_target = target
        self._enter_step_two()
        stock, resources = self._selected_path, self._resources
        selection = self.model_selection()
        self._start_worker(
            lambda on_step: controller.generate(
                stock=stock,
                resources=resources,
                target=target,
                on_step=on_step,
                model_selection=selection,
                bin_names=bin_names,
            ),
            True,
            self._on_generated,
        )

    def update_models(self) -> None:
        """只更新模型，不重新生成固件；与生成共用忙碌状态和结果页。"""
        if self._generating or self._checking:
            return
        target = self._select_target()
        if target is None:
            return
        self._generating = True
        self._step_total = controller.UPDATE_STEP_TOTAL
        self._result_target = target
        self._enter_step_two(PREPARING_UPDATE_TEXT)
        resources = self._resources
        selection = self.model_selection()
        self._start_worker(
            lambda on_step: controller.update_models(
                resources=resources,
                target=target,
                model_selection=selection,
            ),
            True,
            self._on_generated,
        )

    def _select_target(self) -> Path | None:
        """选目标文件夹（存储卡根目录），记住上次的选择。取消返回 None。"""
        from PySide6.QtCore import QSettings

        settings = QSettings("Z8ModFusion", "Z8ModFusion")
        last = self._last_target
        if last is None:
            stored = settings.value(_LAST_TARGET_KEY, "")
            if isinstance(stored, str) and stored:
                candidate = Path(stored)
                if candidate.is_dir():
                    last = candidate
        start = str(last) if last is not None else ""
        chosen = QFileDialog.getExistingDirectory(
            self, f"{SELECT_TARGET_TITLE}\n{SELECT_TARGET_HINT}", start
        )
        if not chosen:
            return None
        target = Path(chosen)
        self._last_target = target
        settings.setValue(_LAST_TARGET_KEY, str(target))
        settings.sync()
        return target

    def _start_worker(self, function, with_progress: bool, on_done) -> None:
        worker = _Worker(function, with_progress)
        worker.on_done = on_done
        worker.delivered.connect(self._on_worker_delivered)
        if with_progress:
            worker.progressed.connect(self._show_step)
        self._workers.append(worker)
        worker.start()

    def _on_worker_delivered(self, payload) -> None:
        """后台任务送回结果。用 sender() 找到是哪个线程，不让闭包抓住它，用完就能回收。"""
        sender = self.sender()
        for worker in list(self._workers):
            if worker == sender:
                self._retire(worker)
                worker.on_done(payload)
                return

    def _retire(self, worker: _Worker) -> None:
        worker.wait(5000)
        if worker in self._workers:
            self._workers.remove(worker)
        worker.deleteLater()
        if self._closing and not self._workers:
            self._quit_when_ready()

    def _quit_when_ready(self) -> None:
        """等主窗口后台任务和快门声加载线程都结束后再退出进程。"""
        module = sys.modules.get("z8aio_gui.shutter_sound")
        if module is not None and not module.shutdown_load_workers(0):
            QTimer.singleShot(50, self._quit_when_ready)
            return
        if not self._workers:
            self._quit_now()

    def _quit_now(self) -> None:
        """后台任务都结束了，进程可以退出。把退出方式还原，免得影响别处。"""
        app = QApplication.instance()
        app.setQuitOnLastWindowClosed(True)
        app.quit()

    def _on_generated(self, payload) -> None:
        self._generating = False
        if self._closing:
            return  # 窗口已经关了：不更新界面，也不弹完成框或错误框
        if self._confirming_close:
            self._pending_generated = payload
            return
        if self.current_mode != MODE_FIRMWARE:
            self.set_mode(MODE_FIRMWARE)
        self._update_busy_controls()
        if isinstance(payload, _Failed):
            message = f"生成过程中出错：{payload.exc}"
            self._show_failure(message)
            QMessageBox.critical(self, "生成出错", message)
            return
        if payload.result == "PASS":
            self._result_sha256 = payload.output_sha256
            self._copy_button.setEnabled(payload.output_sha256 is not None)
            self._fill_card(
                payload.message,
                "ok",
                file_line=(
                    f"{payload.output_name} · {payload.output_size} 字节"
                    if payload.output_name
                    else ""
                ),
                model_line=self._format_model_summary(payload.model_selection),
                actual=f"实际 {payload.output_sha256}" if payload.output_sha256 else "",
                expected=(
                    f"期望 {payload.expected_sha256}" if payload.output_sha256 else ""
                ),
                hint=COMPARE_HINT if payload.output_sha256 else "",
            )
            if payload.output_name:
                QMessageBox.information(
                    self,
                    "生成完成",
                    completion_text(payload.output_name, payload.build_dir),
                )
            else:
                QMessageBox.information(
                    self, "模型更新完成", update_completion_text(payload.build_dir)
                )
            return
        self._show_failure(payload.message)

    @staticmethod
    def _format_model_summary(selection: dict[str, str] | None) -> str:
        if not selection or selection == dict(DEFAULT_SELECTION):
            return "对焦优化模型：默认推荐组合"
        parts = []
        for key in sorted(CATEGORIES):
            var = selection.get(key, DEFAULT_SELECTION[key])
            if var != DEFAULT_SELECTION[key]:
                cat = CATEGORIES[key]
                var_label = cat.variants[var].label if var in cat.variants else var
                parts.append(f"{cat.label}={var_label}")
        if not parts:
            return "对焦优化模型：默认推荐组合"
        return "对焦优化模型：" + "、".join(parts)

    def _show_step(self, label: str) -> None:
        self._step_count += 1
        self._step_label.setText(label)
        self._progress.set_fraction(self._step_count / self._step_total)

    def _enter_step_two(self, preparing: str = PREPARING_TEXT) -> None:
        self._model_selector.popover.dismiss()
        self._step_count = 0
        self._result_sha256 = None
        self._pending_generated = None
        self._update_busy_controls()
        self._progress.set_fraction(0.0)
        self._step_label.setText(preparing)
        self._clear_card()
        self._generate_button.setEnabled(False)
        self._update_models_button.setEnabled(False)
        self._stepper.set_state(2, True)
        self._pages.setCurrentIndex(1)
        self._relayout()

    def _clear_card(self) -> None:
        self._card_kind = None
        self._card.hide()
        self._card_row.hide()
        self._result_title.setText("")
        for label in self._result_details:
            label.setText("")
            label.hide()
        self._result_dot.set_color(None)
        self._open_button.setEnabled(False)
        self._copy_button.setEnabled(False)
        self._goto_tools_button.setEnabled(False)
        self._goto_tools_button.hide()

    def _fill_card(
        self,
        title: str,
        kind: str,
        file_line: str = "",
        model_line: str = "",
        actual: str = "",
        expected: str = "",
        hint: str = "",
    ) -> None:
        self._card_kind = kind
        self._result_title.setText(title)
        lines = (file_line, model_line, actual, expected, hint)
        for label, text in zip(self._result_details, lines, strict=True):
            label.setText(text)
            label.setVisible(bool(text))
        self._recolor_card()
        self._open_button.setEnabled(
            self._result_target is not None and self._result_target.is_dir()
        )
        show_tools = kind == "ok"
        self._goto_tools_button.setEnabled(show_tools)
        self._goto_tools_button.setVisible(show_tools)
        self._card.show()
        self._card_row.show()
        self._relayout()

    def _recolor_card(self) -> None:
        color = {
            "ok": self.palette.ok,
            "bad": self.palette.bad,
        }.get(self._card_kind or "")
        self._result_dot.set_color(color)
        self._result_title.setStyleSheet(
            f"color: {color or self.palette.text}; background: transparent;"
        )

    def _show_failure(self, message: str) -> None:
        self._result_sha256 = None
        self._fill_card(message, "bad")

    # ---------- 结果页的按钮 ----------

    def reselect(self) -> None:
        if self._generating or self._checking:
            return
        self._selected_path = None
        self._result_sha256 = None
        self._generate_button.setEnabled(False)
        self._set_status("", "", None)
        self._stepper.set_state(1, False)
        self._progress.set_fraction(0.0)
        self._step_label.setText("")
        self._clear_card()
        self._pages.setCurrentIndex(0)
        self._relayout()

    def open_out_dir(self) -> None:
        """打开这次流程写入的目标文件夹（存储卡根目录）。"""
        if self._result_target is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._result_target)))

    def copy_hash(self) -> None:
        if self._result_sha256:
            QApplication.clipboard().setText(self._result_sha256)

    # ---------- 模式切换与配套工具 ----------

    def set_mode(self, mode: str) -> None:
        if mode not in (MODE_FIRMWARE, MODE_TOOLS):
            raise ValueError(f"unsupported mode: {mode!r}")
        if self._mode_switcher.current_mode != mode:
            with QSignalBlocker(self._mode_switcher):
                self._mode_switcher.set_mode(mode)
        if mode != MODE_FIRMWARE:
            self._model_selector.popover.dismiss()
        target_index = 0 if mode == MODE_FIRMWARE else 1
        if self._mode_pages.currentIndex() != target_index:
            self._mode_pages.setCurrentIndex(target_index)
            self._relayout()

    def register_native_tool(
        self,
        key: str,
        handler: Callable[[], QWidget | None],
    ) -> None:
        if not key:
            raise ValueError("native tool key must not be empty")
        self._native_tool_handlers[key] = handler

    def _create_shutter_sound_tool(self) -> QWidget:
        from .shutter_audio import CUSTOM_SOUND_DIR_NAME
        from .shutter_sound import ShutterSoundDialog

        tool = ShutterSoundDialog(
            self,
            export_dir=exe_dir() / CUSTOM_SOUND_DIR_NAME,
            palette=self.palette,
        )
        tool.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        return tool

    def _forget_native_tool(self, key: str, expected_id: int) -> None:
        current = self._native_tool_windows.get(key)
        if current is not None and id(current) == expected_id:
            self._native_tool_windows.pop(key, None)

    def _open_local_url(self, path: Path) -> bool:
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(str(resolved))))

    def _open_url(self, url: str) -> bool:
        return bool(QDesktopServices.openUrl(QUrl(url)))

    def _finish_companion_tool_sync(self, title: str, payload: object) -> None:
        if self._closing:
            return
        if isinstance(payload, _Failed):
            detail = (
                str(payload.exc)
                if isinstance(payload.exc, CompanionToolError)
                else f"意外错误：{payload.exc}"
            )
            QMessageBox.warning(
                self,
                "无法打开工具",
                f"准备{title}失败：{detail}",
            )
            return
        synced_path = Path(payload)
        if not self._open_local_url(synced_path):
            QMessageBox.warning(
                self,
                "无法打开工具",
                f"未能用系统默认程序打开{title}。\n"
                f"文件已同步到以下位置，请手动打开：\n{synced_path}",
            )

    def _replay_pending_tool_results(
        self, items: list[tuple[str, object]]
    ) -> None:
        for idx, (tool_title, tool_payload) in enumerate(items):
            if self._closing:
                return
            if self._confirming_close:
                self._pending_tool_results.extend(items[idx:])
                return
            self._finish_companion_tool_sync(tool_title, tool_payload)

    def open_companion_tool(self, key: str) -> None:
        if self._closing or self._confirming_close:
            return
        existing = self._native_tool_windows.get(key)
        if existing is not None:
            try:
                existing.show()
                existing.raise_()
                existing.activateWindow()
                return
            except RuntimeError:
                self._native_tool_windows.pop(key, None)

        handler = self._native_tool_handlers.get(key)
        if handler is not None:
            tool_window = handler()
            if tool_window is not None:
                self._native_tool_windows[key] = tool_window
                win_id = id(tool_window)
                tool_window.destroyed.connect(
                    lambda _obj=None, k=key, wid=win_id: self._forget_native_tool(
                        k, wid
                    )
                )
                setter = getattr(tool_window, "set_palette", None)
                if callable(setter):
                    setter(self.palette)
                tool_window.show()
                tool_window.raise_()
                tool_window.activateWindow()
            return

        spec = get_tool_spec(key)
        if spec.kind == "link":
            # 在线工具只把网址交给浏览器，不经过缓存目录、同步集合与忙碌状态。
            if not spec.url:
                QMessageBox.warning(
                    self,
                    "无法打开工具",
                    f"{spec.title}缺少在线地址配置。",
                )
                return
            if not self._open_url(spec.url):
                QMessageBox.warning(
                    self,
                    "无法打开工具",
                    f"未能启动系统默认浏览器打开{spec.title}。\n"
                    f"请手动用浏览器访问：\n{spec.url}",
                )
            return
        if spec.kind not in EMBEDDED_TOOL_KINDS:
            QMessageBox.warning(
                self,
                "工具暂不可用",
                f"{spec.title}尚未注册窗口入口。",
            )
            return
        if spec.staged_name is None:
            QMessageBox.warning(
                self,
                "无法打开工具",
                f"{spec.title}缺少内嵌文件名配置。",
            )
            return
        # 同步还在跑，或者同步刚结束、按钮还在最短忙碌时间里，都不再开一次。
        if key in self._syncing_tools or key in self._tool_busy_since:
            return

        self._syncing_tools.add(key)
        self._tool_busy_since[key] = time.monotonic()
        self._companion_view.set_tool_busy(key, True)
        # 配套工具在数据目录的 tools/ 下，使用手册在 manuals/ 下
        src_path = self._resources.root / staged_rel_path(spec)
        cache_dir = self._tools_cache_dir
        cache_root = self._tools_cache_root
        staged_name = spec.staged_name
        title = spec.title

        def done(payload) -> None:
            self._syncing_tools.discard(key)
            if self._closing:
                self._restore_tool(key)
                return
            if self._confirming_close:
                self._pending_tool_results.append((title, payload))
                self._restore_tool(key)
                return
            # 浏览器不等按钮：同步一结束就打开，按钮忙够最短时间才恢复。
            try:
                self._finish_companion_tool_sync(title, payload)
            finally:
                self._schedule_tool_restore(key)

        self._start_worker(
            lambda: sync_tool_file(
                src_path,
                cache_dir,
                staged_name,
                boundary_root=cache_root,
            ),
            False,
            done,
        )

    def _schedule_tool_restore(self, key: str) -> None:
        """同步结束时调用：已经忙够最短时间就立刻恢复，否则等剩下的时间过了再恢复。"""
        started = self._tool_busy_since.get(key)
        if started is None:
            return
        remaining_ms = self._tool_busy_min_ms - (time.monotonic() - started) * 1000
        if remaining_ms <= 0:
            self._restore_tool(key)
            return
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setTimerType(Qt.TimerType.PreciseTimer)
        timer.timeout.connect(
            lambda held=timer, k=key: self._on_tool_hold_elapsed(held, k)
        )
        self._tool_hold_timers[key] = timer
        timer.start(math.ceil(remaining_ms))

    def _on_tool_hold_elapsed(self, timer: QTimer, key: str) -> None:
        """只有这一轮的定时器才能恢复按钮。旧定时器迟到了，不能把新一轮的忙碌状态恢复掉。"""
        if self._tool_hold_timers.get(key) is not timer:
            return
        self._restore_tool(key)

    def _restore_tool(self, key: str) -> None:
        timer = self._tool_hold_timers.pop(key, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()
        self._tool_busy_since.pop(key, None)
        self._companion_view.set_tool_busy(key, False)

    def _restore_all_tools(self) -> None:
        for key in list(self._tool_busy_since):
            self._restore_tool(key)

    # ---------- 右上角按钮 ----------

    def open_github(self) -> None:
        QDesktopServices.openUrl(QUrl(REPO_URL))

    def show_help(self) -> HelpWindow:
        if self._help_window is not None:
            self._help_window.show()
            self._help_window.raise_()
            self._help_window.activateWindow()
            return self._help_window
        from .help_window import HelpWindow

        self._help_window = HelpWindow(self._resources, self.palette, self)
        self._help_window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._help_window.finished.connect(self._forget_help)
        self._help_window.show()
        return self._help_window

    def _forget_help(self, _result: int) -> None:
        self._help_window = None

    # ---------- 关闭 ----------

    def _disconnect_color_scheme(self) -> None:
        if not self._color_scheme_connected:
            return
        self._color_scheme_connected = False
        hints = QApplication.styleHints()
        if hints is None:
            return
        try:
            hints.colorSchemeChanged.disconnect(self.on_color_scheme_changed)
        except RuntimeError:
            pass

    def closeEvent(self, event) -> None:
        if self._confirming_close:
            event.ignore()
            return
        if self._workers and self._generating:
            self._confirming_close = True
            try:
                answer = QMessageBox.question(
                    self,
                    "正在生成",
                    CLOSE_CONFIRM_TEXT,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
            finally:
                self._confirming_close = False
            pending = self._pending_generated
            self._pending_generated = None
            pending_tools = self._pending_tool_results
            self._pending_tool_results = []
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                if pending is not None:
                    self._on_generated(pending)
                if pending_tools:
                    self._replay_pending_tool_results(pending_tools)
                return
        # 窗口马上关。后台任务还在跑，Qt 不允许在线程运行时销毁它，
        # 所以先关掉「最后一个窗口关了就退出」，等任务结束后再退出进程。
        # 弹确认框的那段时间里任务可能已经结束，所以要再看一次。
        self._closing = True
        self._pending_tool_results.clear()
        # 窗口要关了：忙碌的工具按钮不等最短时间，立刻恢复，保持定时器一并停掉。
        self._restore_all_tools()
        self._relayout_timer.stop()
        self._disconnect_color_scheme()
        if self._help_window is not None:
            self._help_window.close()
        for key, tool_window in list(self._native_tool_windows.items()):
            self._native_tool_windows.pop(key, None)
            try:
                tool_window.close()
            except RuntimeError:
                pass
        load_module = sys.modules.get("z8aio_gui.shutter_sound")
        loads_running = (
            load_module is not None
            and not load_module.shutdown_load_workers(5000)
        )
        if self._workers or loads_running:
            QApplication.instance().setQuitOnLastWindowClosed(False)
        if loads_running:
            QTimer.singleShot(50, self._quit_when_ready)
        event.accept()
