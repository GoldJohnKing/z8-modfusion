"""两步向导的主窗口和流程接线。视图按批准的演示稿搭建，流程在 controller 里。

后台任务跑在 QThread 里，结果用信号送回主线程；Qt 对象只在主线程碰。
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from . import APP_AUTHOR, APP_NAME, APP_VERSION, REPO_URL, controller, theme
from .resources import Resources
from .theme import Palette
from .widgets import (
    Card,
    Dot,
    DropZone,
    Pages,
    ProgressBar,
    StepIndicator,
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
QT_SOURCE_URL = "https://download.qt.io"
PYSIDE_SOURCE_URL = "https://code.qt.io/cgit/pyside/pyside-setup.git"
QT_NOTICE = (
    "本程序动态链接 Qt for Python（PySide6），Qt 和 PySide6 采用 LGPLv3。"
    "单文件 exe 启动时会把 Qt 动态库解压到临时目录。"
    "本项目公开完整源码和构建脚本（含 standalone 目录形态），"
    "你可以用自己编译的 Qt 或 PySide6 替换后重新构建，也可以直接从源码运行。"
)
WINDOW_WIDTH = 648
ICON_PX = 16
# 右上角两个图标按钮一样大，都是正方形。
HEADER_BUTTON_PX = 40
STEP_TOTAL = len(controller.STEP_LABELS)

UPSTREAM_ROWS = (
    ("FENESTRA 扩展（胶片模拟等，存储卡加载六个组件文件）", "fenestra-z8", "CC BY-NC-SA 4.0"),
    ("单点被摄体侦测", "z8-single-point-subject-detection", "GPL-3.0"),
    ("存储卡自定义快门音", "z8-card-wav", "GPL-3.0-only"),
    ("主体识别模型优化", "expeed7-models", "上游仓库没有 LICENSE 文件"),
    ("N-RAW 画质行为修复、Live 录音保护", "本项目", "AGPL-3.0"),
)


def help_html(resources: Resources, palette: Palette) -> str:
    """帮助窗口的内容：使用方法、上游项目和功能、许可全文，带排版。"""
    esc = html.escape
    rows = "".join(
        f"<tr><td>{esc(feature)}</td><td>{esc(source)}</td><td>{esc(license)}</td></tr>"
        for feature, source, license in UPSTREAM_ROWS
    )
    licenses = ""
    for name in sorted(resources.licenses):
        text = resources.licenses[name].read_text(encoding="utf-8")
        licenses += f"<h3>{esc(name)}</h3><pre>{esc(text)}</pre>"
    css = f"""
body {{ font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 14pt;
       color: {palette.text}; }}
h1 {{ font-size: 22pt; margin: 0 0 2pt 0; }}
p.sub {{ color: {palette.secondary}; font-size: 11pt; margin: 0 0 18pt 0; }}
h2 {{ font-size: 15pt; margin: 20pt 0 8pt 0; }}
h3 {{ font-size: 12pt; margin: 14pt 0 4pt 0; }}
ol {{ margin: 0 0 0 20pt; padding: 0; }}
li {{ margin: 0 0 6pt 0; }}
table {{ border-collapse: collapse; margin-top: 4pt; }}
th, td {{ border: 1px solid {palette.border}; }}
th {{ background: {palette.panel}; }}
p.note {{ background: {palette.panel}; border: 1px solid {palette.border};
          padding: 8pt 10pt; margin: 12pt 0 0 0; }}
a {{ color: {palette.link}; }}
pre {{ font-family: "Cascadia Mono", "Consolas"; font-size: 10pt;
       background: {palette.panel}; border: 1px solid {palette.border};
       padding: 8pt 10pt; margin: 2pt 0 10pt 0; white-space: pre-wrap; }}
"""
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>{css}</style></head><body>
<h1>{esc(APP_NAME)}</h1>
<p class="sub">{esc(APP_VERSION)} · 帮助</p>
<h2>使用方法</h2>
<ol>
<li>点「{esc(SELECT_LABEL)}」，选中 Nikon 官方 Z8 原厂升级包 Z_8_0311.bin；
也可以把它拖进窗口。</li>
<li>状态行显示「SHA-256 与期望值一致」后，点「{esc(GENERATE_LABEL)}」。</li>
<li>生成完成后，把 out 文件夹里的所有文件拷贝到存储卡根目录。
卡上只保留这一个 <code>.bin</code> 文件：回退用的 <code>Z_8_0311.bin</code>
等其它 <code>.bin</code> 文件先移走或删掉，否则相机可能识别到其中任意
一个。然后在相机上执行固件升级。</li>
</ol>
<h2>包含的上游项目和功能</h2>
<table cellspacing="0" cellpadding="6"><tr><th width="42%">功能</th><th width="32%">来源</th><th>许可证</th></tr>{rows}</table>
<p class="note">FENESTRA 卡文件仅限非商业使用。{esc(QT_NOTICE)}获取 Qt 源码：<a href="{esc(QT_SOURCE_URL)}">{esc(QT_SOURCE_URL)}</a>；获取 PySide6 源码：<a href="{esc(PYSIDE_SOURCE_URL)}">{esc(PYSIDE_SOURCE_URL)}</a>。</p>
<p>项目仓库：<a href="{esc(REPO_URL)}">{esc(REPO_URL)}</a></p>
<h2>许可全文</h2>
{licenses}
</body></html>"""


class HelpWindow(QDialog):
    """帮助窗口。内容是带样式的 HTML，随主题换色。"""

    def __init__(
        self,
        resources: Resources,
        palette: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._resources = resources
        self.palette = palette
        self._html = ""
        self.setWindowTitle(f"{APP_NAME} 帮助")
        self.resize(800, 680)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._browser = QTextBrowser(self)
        self._browser.setOpenExternalLinks(True)
        self._browser.document().setDocumentMargin(36)
        outer.addWidget(self._browser)
        self.set_palette(palette)

    def set_palette(self, palette: Palette) -> None:
        self.palette = palette
        self._html = help_html(self._resources, palette)
        bar = self._browser.verticalScrollBar()
        scroll_pos = bar.value()
        self._browser.setHtml(self._html)
        bar.setValue(min(scroll_pos, bar.maximum()))

    def html(self) -> str:
        return self._html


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
        out_dir: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._resources = resources
        self._out_dir = Path(out_dir)
        self._selected_path: Path | None = None
        self._result_sha256: str | None = None
        self._generating = False
        self._checking = False
        self._closing = False
        self._step_count = 0
        self._status_kind: str | None = None
        self._card_kind: str | None = None
        self._workers: list[_Worker] = []
        self._help_window: HelpWindow | None = None
        mode = theme.system_theme()
        self.palette = theme.palette_for(mode)
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        self.setFixedWidth(WINDOW_WIDTH)
        self._build()
        self._apply_theme(mode)
        QApplication.styleHints().colorSchemeChanged.connect(
            self.on_color_scheme_changed
        )
        self._relayout()
        self._center()

    # ---------- 只读信息 ----------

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
        header_layout.addWidget(title_box)
        header_layout.addStretch(1)
        self._github_button = self._make_header_button(REPO_URL, self.open_github)
        header_layout.addWidget(self._github_button)
        self._help_button = self._make_header_button(HELP_LABEL, self.show_help)
        header_layout.addWidget(self._help_button)
        root.addWidget(header)

        self._stepper = StepIndicator(STEP_TITLES, self.palette)
        root.addWidget(self._stepper)
        root.addSpacing(18)

        self._pages = Pages()
        self._pages.setObjectName("row")
        root.addWidget(self._pages)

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
        zone.body.addWidget(self._label(DROP_HINT, "small", "hint"), 0, Qt.AlignmentFlag.AlignCenter)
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
        footer = self._row()
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(0, 18, 0, 0)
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
        gaps = (8, 5, 2, 7)
        labels = [
            self._label("", "card_body"),
            self._label("", "mono"),
            self._label("", "mono"),
            self._label("", "small", "secondary"),
        ]
        _result_file, self._result_actual, self._result_expected, _result_hint = labels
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
        buttons_layout.addStretch(1)
        self._card.body.addWidget(buttons)

    def page_widgets(self) -> tuple[QWidget, QWidget]:
        return self._page_one, self._page_two

    def _result_labels(self) -> list[QLabel]:
        return [self._result_title, *self._result_details]

    # ---------- 主题 ----------

    def _apply_theme(self, mode: str) -> None:
        self.palette = theme.palette_for(mode)
        theme.apply_palette(QApplication.instance(), mode)
        palette = self.palette
        self._stepper.set_palette(palette)
        self._status_dot.set_background(palette.window)
        self._result_dot.set_background(palette.panel)
        self._recolor_status()
        self._recolor_card()
        self._apply_header_icon(self._github_button, "github.svg", GITHUB_FALLBACK_LABEL)
        self._apply_header_icon(self._help_button, "help.svg", "?")
        if self._help_window is not None:
            self._help_window.set_palette(palette)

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
        # 隐藏或显示子控件后，内层布局的缓存要等下一次事件循环才刷新；
        # 同步失效并重算一遍，adjustSize() 才会按最新内容缩紧窗口。
        for child_layout in self.findChildren(QLayout):
            child_layout.invalidate()
        self._pages.updateGeometry()
        root = self.layout()
        if root is not None:
            root.invalidate()
            root.activate()
        self.adjustSize()
        if root is not None:
            root.activate()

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
        return not (self._generating or self._checking) and self.current_step == 1

    def _update_busy_controls(self) -> None:
        """后台任务运行期间，选文件和重新选择都不响应。"""
        idle = not (self._generating or self._checking)
        self._select_button.setEnabled(idle)
        # 「重新选择固件」生成结束后才出现，生成期间连同外层行一起隐藏，不留空白。
        self._reselect_button.setEnabled(idle)
        self._reselect_button.setVisible(idle)
        self._reselect_row.setVisible(idle)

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
        if self._is_inside_out(self._selected_path):
            QMessageBox.critical(
                self,
                "无法生成",
                f"原厂固件在 out 文件夹里：\n{self._selected_path}\n"
                "开始生成会删除整个 out 文件夹。请先把原厂固件移到别的位置。",
            )
            return
        state = controller.inspect_out(self._out_dir)
        if state.exists and not state.is_dir:
            QMessageBox.critical(self, "无法生成", f"{self._out_dir} 是文件，不是文件夹。")
            return
        if state.exists:
            answer = QMessageBox.question(
                self,
                "确认删除 out 文件夹",
                f"{self._out_dir} 已存在，里面有 {state.file_count} 个文件。\n"
                "开始生成会删除整个文件夹。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            try:
                controller.delete_out(self._out_dir)
            except controller.OutError as exc:
                QMessageBox.critical(self, "无法删除 out 文件夹", str(exc))
                return
        self._generating = True
        self._enter_step_two()
        stock, resources, out_dir = self._selected_path, self._resources, self._out_dir
        self._start_worker(
            lambda on_step: controller.generate(
                stock=stock, resources=resources, out_dir=out_dir, on_step=on_step
            ),
            True,
            self._on_generated,
        )

    def _is_inside_out(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self._out_dir.resolve())
        except OSError:
            return False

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
            self._quit_now()

    def _quit_now(self) -> None:
        """后台任务都结束了，进程可以退出。把退出方式还原，免得影响别处。"""
        app = QApplication.instance()
        app.setQuitOnLastWindowClosed(True)
        app.quit()

    def _on_generated(self, payload) -> None:
        self._generating = False
        self._update_busy_controls()
        if self._closing:
            return  # 窗口已经关了：不更新界面，也不弹完成框或错误框
        if isinstance(payload, _Failed):
            message = f"生成过程中出错：{payload.exc}"
            self._show_failure(message)
            QMessageBox.critical(self, "生成出错", message)
            return
        if payload.result == "PASS":
            self._result_sha256 = payload.output_sha256
            self._copy_button.setEnabled(True)
            self._fill_card(
                payload.message,
                "ok",
                file_line=f"{payload.output_name} · {payload.output_size} 字节",
                actual=f"实际 {payload.output_sha256}",
                expected=f"期望 {payload.expected_sha256}",
                hint=COMPARE_HINT,
            )
            QMessageBox.information(self, "生成完成", COMPLETION_TEXT)
            return
        self._show_failure(payload.message)

    def _show_step(self, label: str) -> None:
        self._step_count += 1
        self._step_label.setText(label)
        self._progress.set_fraction(self._step_count / STEP_TOTAL)

    def _enter_step_two(self) -> None:
        self._step_count = 0
        self._result_sha256 = None
        self._update_busy_controls()
        self._progress.set_fraction(0.0)
        self._step_label.setText(PREPARING_TEXT)
        self._clear_card()
        self._generate_button.setEnabled(False)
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

    def _fill_card(
        self,
        title: str,
        kind: str,
        file_line: str = "",
        actual: str = "",
        expected: str = "",
        hint: str = "",
    ) -> None:
        self._card_kind = kind
        self._result_title.setText(title)
        lines = (file_line, actual, expected, hint)
        for label, text in zip(self._result_details, lines, strict=True):
            label.setText(text)
            label.setVisible(bool(text))
        self._recolor_card()
        self._open_button.setEnabled(self._out_dir.is_dir())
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
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._out_dir)))

    def copy_hash(self) -> None:
        if self._result_sha256:
            QApplication.clipboard().setText(self._result_sha256)

    # ---------- 右上角按钮 ----------

    def open_github(self) -> None:
        QDesktopServices.openUrl(QUrl(REPO_URL))

    def show_help(self) -> HelpWindow:
        if self._help_window is not None:
            self._help_window.show()
            self._help_window.raise_()
            self._help_window.activateWindow()
            return self._help_window
        self._help_window = HelpWindow(self._resources, self.palette, self)
        self._help_window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._help_window.finished.connect(self._forget_help)
        self._help_window.show()
        return self._help_window

    def _forget_help(self, _result: int) -> None:
        self._help_window = None

    # ---------- 关闭 ----------

    def closeEvent(self, event) -> None:
        if self._workers:
            if self._generating:
                answer = QMessageBox.question(
                    self,
                    "正在生成",
                    CLOSE_CONFIRM_TEXT,
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    event.ignore()
                    return
            # 窗口马上关。后台任务还在跑，Qt 不允许在线程运行时销毁它，
            # 所以先关掉「最后一个窗口关了就退出」，等任务结束后再退出进程。
            # 弹确认框的那段时间里任务可能已经结束，所以要再看一次。
            self._closing = True
            if self._workers:
                QApplication.instance().setQuitOnLastWindowClosed(False)
        if self._help_window is not None:
            self._help_window.close()
        event.accept()
