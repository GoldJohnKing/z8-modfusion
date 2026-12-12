"""帮助窗口的内容数据目录与独立许可查看弹窗。

功能分组与组件许可映射集中在本模块，内容对照
docs/superpowers/specs/2026-12-12-gui-help-redesign-design.md 的 5.2 节，
供四页帮助窗口（随后在同一模块补齐）与 LicenseDialog 共用。
LicenseDialog 一次显示一个组件的内嵌许可原文，支持多文档切换、
纯文本关键词查找与复制全文，随主题换色。
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QTimer
from PySide6.QtGui import QCloseEvent, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import REPO_URL
from .resources import Resources
from .theme import Palette, stylesheet

QT_SOURCE_URL = "https://download.qt.io"
PYSIDE_SOURCE_URL = "https://code.qt.io/cgit/pyside/pyside-setup.git"

# 「功能列表」页分类筛选的「全部」键；各分组键见 FEATURE_GROUPS。
ALL_FILTER_KEY = "all"


@dataclass(frozen=True)
class FeatureItem:
    """一项功能：标题加一句面向相机用户的说明。"""

    title: str
    description: str


@dataclass(frozen=True)
class FeatureGroup:
    """「功能列表」页的一个分组：标题、来源、外链与一组功能卡片。"""

    key: str
    filter_label: str
    title: str
    source_label: str
    url: str
    items: tuple[FeatureItem, ...]
    note: str = ""


@dataclass(frozen=True)
class LicenseDoc:
    """组件的一份内嵌许可：界面可读标签与内嵌文件键。"""

    label: str
    resource_key: str


@dataclass(frozen=True)
class ComponentEntry:
    """「组件与许可」页的一行组件及其许可按钮。"""

    key: str
    name: str
    description: str
    links: tuple[tuple[str, str], ...]
    licenses: tuple[LicenseDoc, ...]


FEATURE_GROUPS: tuple[FeatureGroup, ...] = (
    FeatureGroup(
        key="fenestra",
        filter_label="FENESTRA",
        title="FENESTRA 扩展",
        source_label="fenestra-z8 V71.7-r17",
        url="https://github.com/YCX81/fenestra-z8",
        items=(
            FeatureItem(
                title="FENESTRA 扩展菜单与插件管理器",
                description=(
                    "在相机中提供 FENESTRA 扩展入口和插件管理界面，集成胶片模拟、"
                    "实况照片、3D LUT 调色、C64 滤镜槽和竖屏录像五个功能模块。"
                ),
            ),
            FeatureItem(
                title="Nikon Zf 胶片颗粒模拟",
                description=(
                    "引入 Zf 风格的银盐颗粒效果，提供 6 档颗粒强度、3 档颗粒尺寸，"
                    "以及柔和（Zf）和清晰两种颗粒质感选择。颗粒参数可以关联不同的"
                    " Picture Control 配方。需要用户自行准备 ZF_GRAIN.BIN 颗粒数据"
                    "文件，本项目不提供该文件。"
                ),
            ),
            FeatureItem(
                title="高光柔焦 HDF（Highlight Diffusion Filter）",
                description=(
                    "提供理光光学风格的高光扩散效果，可选择关闭、弱（1/8）、"
                    "中（1/4）、强（1/2）四档，并可与胶片颗粒效果组合使用。"
                ),
            ),
            FeatureItem(
                title="连续实况照片（Live Photo）",
                description=(
                    "拍摄照片时同步记录配对的短视频，采用约 3 秒的 1280×852 HEVC "
                    "视频，支持连续拍摄及最多 4 路重叠实况照片记录。照片与短片可以"
                    "关联回放。"
                ),
            ),
            FeatureItem(
                title="Live Photo 状态显示与快捷回放",
                description=(
                    "在取景及照片回放界面显示 Live 状态标识，并可通过 REC 按键作为"
                    " Live Photo 的快捷回放入口。"
                ),
            ),
            FeatureItem(
                title="实时 3D LUT 调色",
                description=(
                    "从存储卡加载标准 .cube LUT 文件，支持按分类浏览、分页选择和"
                    "载入状态显示，通过照片拍摄菜单第 47 项（选择 LUT）调用，并提供"
                    " EVF / LCD 实时取景预览。还可分别控制静态 JPEG 和 Live Photo 的"
                    " LUT 应用。14-bit NEF RAW 不应用该 LUT。"
                ),
            ),
            FeatureItem(
                title="C64 Picture Control 滤镜槽",
                description=(
                    "扩展 Picture Control 配置槽位管理，支持 C32 / C64 槽位容量选择、"
                    "双卡存储卡选择，并提供 [FC]C-10 至 [FC]C-64 原生图标和 Fn 拨盘、"
                    "i 菜单快速调用方式。"
                ),
            ),
            FeatureItem(
                title="竖屏录像（Portrait Video）",
                description=(
                    "提供竖屏视频录制的运行期开关，并在视频文件及回放元数据中保留"
                    "正确的竖屏方向信息，使竖屏视频能够按正确方向识别和播放。"
                ),
            ),
        ),
    ),
    FeatureGroup(
        key="nfp",
        filter_label="NikonFirmwarePatch",
        title="NikonFirmwarePatch 扩展",
        source_label="NikonFirmwarePatch v0.5.1",
        url="https://github.com/XinmiaoZhao/NikonFirmwarePatch",
        items=(
            FeatureItem(
                title="N-RAW 12-bit 3:2 / Open Gate",
                description=(
                    "新增独立的 N-RAW 12-bit 3:2（NEV）视频文件类型，支持 8.3K"
                    "（8256×5504）30p / 25p / 24p，以及 4.1K（4128×2752）120p / "
                    "100p / 60p / 50p / 30p / 25p / 24p。取景、对焦区域和回放均按照"
                    " 3:2 画幅显示。"
                ),
            ),
            FeatureItem(
                title="N-RAW 四档画质选择",
                description=(
                    "提供 High、Fine、Normal、Basic 四种 N-RAW 画质选项，供用户根据"
                    "画面细节、文件体积和录制需求选择。"
                ),
            ),
            FeatureItem(
                title="变形宽银幕反挤压显示（Anamorphic Desqueeze）",
                description=(
                    "支持关闭、1.25×、1.30×、1.33×、1.50×、1.60×、1.80×、2.00× "
                    "等倍率，按照镜头的压缩倍率校正取景、对焦辅助显示和影片回放画面。"
                    "录像文件保留原始像素比例，后期仍需按对应倍率处理。"
                ),
            ),
            FeatureItem(
                title="ProRes 画质选择",
                description=(
                    "提供 ProRes HQ、422（Standard）、LT、Proxy 四档画质，并为 HQ 档"
                    "提供原生星标显示。各视频拍摄菜单库可以分别保存画质选择。"
                ),
            ),
            FeatureItem(
                title="H.265 视频码率选择",
                description=(
                    "提供原厂标称码率的 100%、60%、45%、30%、20% 五档目标码率，"
                    "方便根据视频细节、运动量和存储需求选择录制质量。"
                ),
            ),
            FeatureItem(
                title="Log 色彩模式扩展",
                description=(
                    "提供 N-Log / BT.2020、S-Log3 / S-Gamut3.Cine、Log3G10 / "
                    "REDWideGamutRGB 三种 Log 曲线与色域组合，并包含对应的菜单标签、"
                    "图标和机内显示辅助（View Assist）。显示辅助仅用于监看，"
                    "不会烘焙进录像文件。"
                ),
            ),
            FeatureItem(
                title="SDR HEIF 照片格式",
                description=(
                    "允许在 SDR 色调模式下选择 HEIF 格式，拍摄 10-bit HEIF（.HIF）"
                    "照片，无需切换到 HLG。支持 sRGB 和 Adobe RGB 色彩空间。"
                ),
            ),
            FeatureItem(
                title="新增照片画幅比例",
                description=(
                    "增加 4:3、2.39:1 和 65:24（XPan）三种图像区域，可通过照片拍摄"
                    "菜单、i 菜单或指定 Fn 按键选择。JPEG、HEIF 和 NEF 均按照所选"
                    "画幅实际裁切输出。"
                ),
            ),
            FeatureItem(
                title="机内 Pixel Shift 像素位移合成",
                description=(
                    "在相机内浏览两张存储卡中的像素位移拍摄组，选择一组或多组进行"
                    "合成，生成 NEFX 文件。支持完整的 4 / 8 / 16 / 32 张 FX、L、"
                    "14-bit 无损压缩 NEF 组。"
                ),
            ),
            FeatureItem(
                title="C15 / C30 RAW 预拍（RAW Pre-Capture）",
                description=(
                    "支持在 C15 / C30 高速连拍模式下缓存快门释放前的历史画面，"
                    "并与正式拍摄帧一起输出 RAW、RAW+JPEG 或 JPEG。支持 FX / DX "
                    "画幅以及 HE / HE★ RAW 画质选择。"
                ),
            ),
        ),
    ),
    FeatureGroup(
        key="spaf",
        filter_label="单点主体侦测",
        title="单点主体侦测",
        source_label="z8-single-point-subject-detection v36-lite",
        url="https://github.com/South-Bridge/z8-single-point-subject-detection",
        items=(
            FeatureItem(
                title="单点 AF 主体侦测",
                description=(
                    "使 Nikon Z8 在照片拍摄单点 AF 模式下也能使用现有的拍摄对象"
                    "侦测引擎，在单点 AF 区域内识别拍摄对象。"
                ),
            ),
            FeatureItem(
                title="单点 AF 双框显示",
                description="同时显示单点 AF 对焦框和主体识别框，两个框可以共存。",
            ),
            FeatureItem(
                title="主体侦测选项与状态持久化",
                description=(
                    "增加活动拍摄对象侦测选项菜单，切换选项后立即刷新显示，"
                    "并在关机、重新开机及待机恢复后保留设置。"
                ),
            ),
        ),
    ),
    FeatureGroup(
        key="wav",
        filter_label="自定义快门音",
        title="存储卡自定义 WAV 快门音",
        source_label="z8-card-wav v0.1.1",
        url="https://github.com/PIPA12344/z8-card-wav",
        items=(
            FeatureItem(
                title="自定义 WAV 快门音",
                description=(
                    "允许从存储卡加载用户自己的 WAV 文件作为快门声音。可在存储卡"
                    " CUSTOM_SOUND 文件夹中存放多个声音文件，在相机「设定菜单 → "
                    "照相机声音 → 快门音类型」中选择 Load WAV from card 并选取需要的"
                    "声音。"
                ),
            ),
            FeatureItem(
                title="自定义快门音管理",
                description=(
                    "支持最多 20 个不同内容的 WAV 文件，选中后显示 CUS 并保存所选"
                    "项目，原厂 A–E 快门音仍然可以正常选择和使用。"
                ),
            ),
        ),
        note="WAV 格式要求为 48 kHz、双声道、16-bit PCM，时长不超过 1.5 秒。",
    ),
    FeatureGroup(
        key="models",
        filter_label="主体识别模型",
        title="主体识别模型优化",
        source_label="expeed7-models · YCX81 / RdWing",
        url="https://github.com/YCX81/expeed7-models",
        items=(
            FeatureItem(
                title="人物识别模型优化（PCNNP700）",
                description="优化人物主体检测模型，针对人物身体、头部和面部识别。",
            ),
            FeatureItem(
                title="动物识别模型优化（PCNNP740）",
                description="优化动物主体检测模型，覆盖动物身体、头部和眼部识别。",
            ),
            FeatureItem(
                title="鸟类识别模型优化（PCNNP744_V3_CAL）",
                description=(
                    "采用经过阈值校准的鸟类检测权重，优化鸟类身体、头部及眼部识别，"
                    "在鸟类检出与无鸟画面误报控制之间进行平衡。"
                ),
            ),
            FeatureItem(
                title="车辆识别模型优化（PCNNP750_CAL）",
                description=(
                    "采用经过阈值校准的车辆检测权重，优化车辆及相关目标识别。"
                ),
            ),
            FeatureItem(
                title="飞机识别模型优化（PCNNP754）",
                description="优化飞机主体检测模型，覆盖机身、机头及驾驶舱等目标区域。",
            ),
        ),
        note="以上五个模型的优化权重由 YCX81 与 RdWing 提供。",
    ),
    FeatureGroup(
        key="compat",
        filter_label="兼容适配",
        title="ModFusion 兼容适配",
        source_label="本项目",
        url=REPO_URL,
        items=(
            FeatureItem(
                title="N-RAW 画质行为恢复",
                description=(
                    "恢复整合后 N-RAW 画质选择的快照归一化行为，使 Fine 对应 High、"
                    "Basic 对应 Normal，避免与原有拍摄设置的画质记录行为不一致。"
                ),
            ),
            FeatureItem(
                title="Live Photo 与自定义快门音协调",
                description=(
                    "Live Photo 录制期间由 FENESTRA 接管快门声音请求，自定义 WAV "
                    "在 Live Photo 录制期间不播放。Live Photo 关闭时，自定义 WAV "
                    "快门音恢复正常。"
                ),
            ),
        ),
    ),
)

COMPONENTS: tuple[ComponentEntry, ...] = (
    ComponentEntry(
        key="z8modfusion",
        name="Z8 ModFusion",
        description="本项目自有代码（兼容适配与本工具）",
        links=(("仓库", REPO_URL),),
        licenses=(LicenseDoc(label="AGPL-3.0", resource_key="LICENSE"),),
    ),
    ComponentEntry(
        key="fenestra",
        name="fenestra-z8",
        description=(
            "FENESTRA 扩展与存储卡文件（权利人 YCX81，仅限非商业使用，"
            "含商业摄影豁免）"
        ),
        links=(("仓库", "https://github.com/YCX81/fenestra-z8"),),
        licenses=(
            LicenseDoc(label="CC BY-NC-SA 4.0", resource_key="fenestra-LICENSE"),
            LicenseDoc(label="LICENSE-Z8", resource_key="fenestra-LICENSE-Z8.md"),
            LicenseDoc(label="商业摄影豁免", resource_key="fenestra-EXCEPTIONS.md"),
            LicenseDoc(label="NOTICE", resource_key="fenestra-NOTICE"),
        ),
    ),
    ComponentEntry(
        key="nfp",
        name="NikonFirmwarePatch",
        description=(
            "N-RAW Open Gate、反挤压、ProRes、Log、HEIF、Pixel Shift、RAW 预拍等"
            "扩展（Xinmiao Zhao 等）"
        ),
        links=(("仓库", "https://github.com/XinmiaoZhao/NikonFirmwarePatch"),),
        licenses=(
            LicenseDoc(label="GPL-3.0-only", resource_key="GPL-3.0.txt"),
            LicenseDoc(label="NOTICE", resource_key="nfp-NOTICE.md"),
        ),
    ),
    ComponentEntry(
        key="spaf",
        name="z8-single-point-subject-detection",
        description="单点主体侦测（South-Bridge）",
        links=(
            ("仓库", "https://github.com/South-Bridge/z8-single-point-subject-detection"),
        ),
        licenses=(LicenseDoc(label="GPL-3.0", resource_key="GPL-3.0.txt"),),
    ),
    ComponentEntry(
        key="cardwav",
        name="z8-card-wav",
        description="存储卡自定义快门音与升级包处理（PIPA12344）",
        links=(("仓库", "https://github.com/PIPA12344/z8-card-wav"),),
        licenses=(
            LicenseDoc(label="GPL-3.0-only", resource_key="z8-card-wav-LICENSE"),
            LicenseDoc(label="NOTICE", resource_key="z8-card-wav-NOTICE"),
        ),
    ),
    ComponentEntry(
        key="models",
        name="expeed7-models",
        description="主体识别模型优化（YCX81 / RdWing）",
        links=(("仓库", "https://github.com/YCX81/expeed7-models"),),
        licenses=(),
    ),
    ComponentEntry(
        key="qt",
        name="Qt / PySide6",
        description=(
            "图形界面运行库（动态链接，单文件程序启动时解压至临时目录，"
            "公开完整源码与构建脚本，支持自行替换后重新构建或从源码运行）"
        ),
        links=(
            ("Qt 源码", QT_SOURCE_URL),
            ("PySide6 源码", PYSIDE_SOURCE_URL),
        ),
        licenses=(
            LicenseDoc(label="LGPL-3.0", resource_key="LGPL-3.0.txt"),
            LicenseDoc(label="GPL-3.0", resource_key="GPL-3.0.txt"),
        ),
    ),
    ComponentEntry(
        key="octicons",
        name="Primer Octicons",
        description="界面右上角图标",
        links=(("仓库", "https://github.com/primer/octicons"),),
        licenses=(LicenseDoc(label="MIT", resource_key="Octicons-MIT.txt"),),
    ),
)

COPY_LABEL = "复制全文"
COPIED_LABEL = "已复制"
CLOSE_LABEL = "关闭"
PREV_LABEL = "上一个"
NEXT_LABEL = "下一个"
SEARCH_PLACEHOLDER = "在当前许可中搜索关键词…"
SEARCH_MISS_TEXT = "没有找到匹配的关键词"
NO_LICENSE_TEXT = "该组件没有随程序内嵌的许可原文。"
COPY_RESTORE_MS = 1200
_READ_ERROR_TEXT = (
    "读取许可原文失败：{error}\n\n可关闭后重试，或到组件仓库页查看许可原文。"
)


class LicenseDialog(QDialog):
    """独立许可查看弹窗：一个组件的多份内嵌许可、查找与复制。

    头部是组件名与当前文档的可读标签；多文档组件在工具栏显示切换胶囊，
    单文档组件显示简洁标签。正文只读，等宽字体。界面不暴露内部暂存文件名。
    """

    def __init__(
        self,
        resources: Resources,
        palette: Palette,
        component: ComponentEntry,
        doc_index: int = 0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._resources = resources
        self.palette = palette
        self._component = component
        self._doc_index = 0
        self._doc_buttons: list[QPushButton] = []
        self.resize(700, 520)
        self.setMinimumSize(520, 380)
        self._build()
        self.load_component(component, doc_index)
        self.set_palette(palette)

    # ---------- 结构 ----------

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(10)

        header = QHBoxLayout()
        header_text = QVBoxLayout()
        header_text.setSpacing(2)
        self._header_name = QLabel(self._component.name)
        self._header_name.setProperty("role", "group_title")
        self._header_doc = QLabel("")
        self._header_doc.setProperty("role", "help_note")
        self._header_doc.setProperty("tone", "secondary")
        header_text.addWidget(self._header_name)
        header_text.addWidget(self._header_doc)
        header.addLayout(header_text)
        header.addStretch(1)
        self._copy_button = QPushButton(COPY_LABEL)
        self._copy_button.clicked.connect(self.copy_text)
        self._close_button = QPushButton(CLOSE_LABEL)
        self._close_button.clicked.connect(self.close)
        header.addWidget(self._copy_button)
        header.addWidget(self._close_button)
        outer.addLayout(header)

        self._doc_row = QWidget()
        doc_bar = QHBoxLayout(self._doc_row)
        doc_bar.setContentsMargins(0, 0, 0, 0)
        doc_bar.setSpacing(6)
        outer.addWidget(self._doc_row)

        find_bar = QHBoxLayout()
        find_bar.setSpacing(6)
        self._search_edit = QLineEdit()
        self._search_edit.setObjectName("helpSearch")
        self._search_edit.setPlaceholderText(SEARCH_PLACEHOLDER)
        self._search_edit.setFixedWidth(220)
        self._search_edit.returnPressed.connect(self._find_forward)
        self._prev_button = QPushButton(PREV_LABEL)
        self._prev_button.clicked.connect(self._find_backward)
        self._next_button = QPushButton(NEXT_LABEL)
        self._next_button.clicked.connect(self._find_forward)
        self._search_status = QLabel("")
        self._search_status.setProperty("role", "help_note")
        self._search_status.setProperty("tone", "hint")
        find_bar.addWidget(self._search_edit)
        find_bar.addWidget(self._prev_button)
        find_bar.addWidget(self._next_button)
        find_bar.addWidget(self._search_status)
        outer.addLayout(find_bar)

        self._body = QPlainTextEdit()
        self._body.setObjectName("licenseText")
        self._body.setReadOnly(True)
        self._body.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        outer.addWidget(self._body, 1)

        self._doc_group = QButtonGroup(self)
        self._doc_group.setExclusive(True)
        self._doc_group.idClicked.connect(self.select_doc)
        self._copy_timer = QTimer(self)
        self._copy_timer.setSingleShot(True)
        self._copy_timer.setInterval(COPY_RESTORE_MS)
        self._copy_timer.timeout.connect(self._restore_copy_label)

    def _rebuild_doc_bar(self) -> None:
        for button in self._doc_group.buttons():
            self._doc_group.removeButton(button)
        self._doc_buttons = []
        bar = self._doc_row.layout()
        while (item := bar.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None:
                # 立刻脱离控件树，旧胶囊不留到下一次事件循环
                widget.setParent(None)
                widget.deleteLater()
        licenses = self._component.licenses
        if not licenses:
            self._doc_row.hide()
            return
        self._doc_row.show()
        if len(licenses) == 1:
            label = QLabel(f"{licenses[0].label} 原文")
            label.setProperty("role", "small")
            label.setProperty("tone", "hint")
            bar.addWidget(label)
            return
        for index, doc in enumerate(licenses):
            button = QPushButton(doc.label)
            button.setObjectName("licenseBtn")
            button.setCheckable(True)
            self._doc_group.addButton(button, index)
            bar.addWidget(button)
            self._doc_buttons.append(button)
        bar.addStretch(1)

    # ---------- 内容 ----------

    def load_component(self, component: ComponentEntry, doc_index: int = 0) -> None:
        """切换弹窗显示的组件（支持单实例复用），并定位到指定文档。"""
        self._component = component
        self._doc_index = 0
        self._header_name.setText(component.name)
        self._rebuild_doc_bar()
        self.select_doc(doc_index)

    def select_doc(self, index: int) -> None:
        """切换当前显示的内嵌文档并重读正文。"""
        licenses = self._component.licenses
        if not licenses:
            self._doc_index = 0
            self._header_doc.setText("")
            self.setWindowTitle(self._component.name)
            self._body.setPlainText(NO_LICENSE_TEXT)
            self._copy_button.setEnabled(False)
            self._reset_after_doc_change()
            return
        self._doc_index = max(0, min(index, len(licenses) - 1))
        doc = licenses[self._doc_index]
        for number, button in enumerate(self._doc_buttons):
            button.setChecked(number == self._doc_index)
        self._header_doc.setText(doc.label)
        self.setWindowTitle(f"{self._component.name} · {doc.label}")
        self._load_body()
        self._reset_after_doc_change()

    def _load_body(self) -> None:
        doc = self._component.licenses[self._doc_index]
        path = self._resources.licenses.get(doc.resource_key)
        if path is None:
            self._body.setPlainText(_READ_ERROR_TEXT.format(error="内嵌许可文件缺失"))
            self._copy_button.setEnabled(False)
            return
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            cause = "文件编码损坏，无法按 UTF-8 解析"
        except OSError as exc:
            # 只取不含路径的简明原因；strerror 为 None 时用固定文案。
            # 绝不把文件名或目录路径带进界面。
            cause = exc.strerror or "文件读取失败"
        else:
            self._body.setPlainText(text)
            self._copy_button.setEnabled(True)
            return
        self._body.setPlainText(_READ_ERROR_TEXT.format(error=cause))
        self._copy_button.setEnabled(False)

    def _reset_after_doc_change(self) -> None:
        self._search_status.setText("")
        self._copy_timer.stop()
        self._copy_button.setText(COPY_LABEL)

    # ---------- 查找与复制 ----------

    def search_text(self, query: str, *, backwards: bool = False) -> bool:
        """纯文本、大小写不敏感地查找关键词，找到则选中并返回 True。

        从光标处向前或向后找，找不到时回绕到另一端再找一次；仍无匹配时
        在状态标签给出温和提示。空串只清除状态。
        """
        if not query:
            self._search_status.setText("")
            return False
        document = self._body.document()
        flags = (
            QTextDocument.FindFlag.FindBackward
            if backwards
            else QTextDocument.FindFlag(0)
        )
        found = document.find(query, self._body.textCursor(), flags)
        if found.isNull():
            wrap = QTextCursor(document)
            wrap.movePosition(
                QTextCursor.MoveOperation.End
                if backwards
                else QTextCursor.MoveOperation.Start
            )
            found = document.find(query, wrap, flags)
        if found.isNull():
            self._search_status.setText(SEARCH_MISS_TEXT)
            return False
        self._search_status.setText("")
        self._body.setTextCursor(found)
        return True

    def copy_text(self) -> None:
        """把当前正文复制到剪贴板，按钮短暂变为「已复制」后还原。"""
        if not self._copy_button.isEnabled():
            return
        QApplication.clipboard().setText(self._body.toPlainText())
        self._copy_button.setText(COPIED_LABEL)
        self._copy_timer.start()

    def _find_forward(self) -> None:
        self.search_text(self._search_edit.text())

    def _find_backward(self) -> None:
        self.search_text(self._search_edit.text(), backwards=True)

    def _restore_copy_label(self) -> None:
        self._copy_button.setText(COPY_LABEL)

    # ---------- 主题与关闭 ----------

    def set_palette(self, palette: Palette) -> None:
        """换一套配色并重刷弹窗样式。"""
        self.palette = palette
        self.setStyleSheet(stylesheet(palette))

    def closeEvent(self, event: QCloseEvent) -> None:
        # 关窗时停掉「已复制」还原定时器，避免回调摸到已销毁控件。
        self._copy_timer.stop()
        super().closeEvent(event)

    # ---------- 只读信息（供测试与 HelpWindow 使用） ----------

    @property
    def current_component_key(self) -> str:
        return self._component.key

    @property
    def current_doc_label(self) -> str:
        doc = self._current_doc()
        return doc.label if doc is not None else ""

    @property
    def current_resource_key(self) -> str:
        doc = self._current_doc()
        return doc.resource_key if doc is not None else ""

    def body_text(self) -> str:
        return self._body.toPlainText()

    def search_status_text(self) -> str:
        return self._search_status.text()

    def header_texts(self) -> str:
        return f"{self._header_name.text()}\n{self._header_doc.text()}"

    def _current_doc(self) -> LicenseDoc | None:
        licenses = self._component.licenses
        if 0 <= self._doc_index < len(licenses):
            return licenses[self._doc_index]
        return None
