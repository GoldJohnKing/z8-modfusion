"""四页帮助窗口与独立许可查看弹窗。

功能分组与组件许可映射集中在本模块。
扩展功能的底座是 z8-extended：目录名是 FWEXT（原来的 FENESTRA 改名，不并存），对焦优化
模型文件和 ZF_GRAIN.BIN 由程序放进 FWEXT，固件从卡上读取（设计
docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md 的 4.6 节、D7、D14）。
第 0 组的功能条目正文按新底座（提交 80f3a63）的上游文档重写（计划丙 Task 7，裁定 R62）。
HelpWindow 是左侧导航加右侧滚动卡片页的四页结构（功能列表、使用步骤、
刷机步骤、组件与许可），外链统一经 QDesktopServices 在系统浏览器打开。
LicenseDialog 一次显示一个组件的内嵌许可原文，支持多文档切换、
纯文本关键词查找与复制全文，随主题换色、随 HelpWindow 关闭。
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import APP_NAME, APP_VERSION, REPO_URL
from .resources import Resources, firmware_short_version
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
        key="z8_extended",
        filter_label="z8-extended",
        title="z8-extended 扩展",
        source_label="z8-extended（YCX81，提交 80f3a63）",
        url="https://github.com/YCX81/z8-extended",
        items=(
            FeatureItem(
                title="Z8 扩展菜单与只读诊断",
                description=(
                    "在「设定菜单」第 0 行提供 Z8 Extensions 入口，中文显示为"
                    "「Z8 扩展设置」。所有扩展功能都直接做在固件里（上游称为 "
                    "Pure EL1），不加载存储卡上的插件文件。根页有 10 行：实况照片、"
                    "胶片模拟与 HDF、3D LUT 调色、C64 滤镜槽、竖屏录像、慢与快动作 "
                    "S&Q、人脸优先与注册、对焦策略、诊断与恢复默认，最后一行是返回。"
                    "每一行按 ? 键可以打开帮助页。存储卡根目录存在 FWEXT 目录时，"
                    "扩展功能启用，这个文件夹由本程序建出来并放入所选的模型文件。"
                    "卡上放有 SAFE.FLAG，或者两张卡上都没有 FWEXT 目录时，扩展功能"
                    "进入安全旁路。标题栏右侧的徽标显示当前状态，文字随相机的界面"
                    "语言变化。英文界面已激活时是 Pure EL1 (A:) 或 Pure EL1 (B:)，"
                    "旁路时是 Safe (No Card) 或 Safe (SAFE.FLAG)。简体中文界面是"
                    "「纯净模式 (A卡)」「纯净模式 (B卡)」「安全旁路 (无卡)」"
                    "「安全旁路 (SAFE)」。繁体中文和日文界面各有自己的写法。这些是"
                    "上游写进固件的文字，和相机「固件版本」页显示的版本号不同。"
                ),
            ),
            FeatureItem(
                title="Nikon Zf 动态胶片颗粒模拟",
                description=(
                    "提供 Zf 风格的银盐颗粒，有 6 档颗粒强度、3 档颗粒尺寸"
                    "（小、中、大），以及清晰和 Zf 原版两种颗粒锐度。颗粒参数可以关联"
                    "不同的 Picture Control 配方。固件自带一份默认的颗粒数据，卡上有"
                    "颗粒数据文件 ZF_GRAIN.BIN 时优先用卡上的。这个文件由本程序"
                    "放进输出目录的 FWEXT 文件夹（设计 D35）。这项功能还没有在真机上"
                    "验证过，在本整合版本上待真机确认。"
                ),
            ),
            FeatureItem(
                title="三风格高光柔焦 HDF（Highlight Diffusion Filter）",
                description=(
                    "提供高光扩散效果，有标准、黑柔和白柔三种风格。每种风格有关闭、"
                    "弱（1/8）、中（1/4）、强（1/2）四档，可以与胶片颗粒同时使用。"
                    "胶片模拟子菜单的「RAW 预览应用」决定 NEF 内嵌预览是否套用 "
                    "HDF 与颗粒，有关闭、仅 HDF、HDF 加颗粒三档，默认关闭。连拍与"
                    "回放期间的 HDF 在后台分步处理（上游称为 HDA1 异步出图），按下"
                    "回放键时后台处理让路。这些效果在本整合版本上待真机确认。"
                ),
            ),
            FeatureItem(
                title="连续实况照片（Live Photo）",
                description=(
                    "拍摄照片时同步记录一段 1280×852 的 HEVC 短视频，码率 12 Mbps，"
                    "带 48 kHz 24-bit 立体声，支持连续拍摄。拍摄画质要设为 JPEG 或"
                    " RAW + JPEG。照片与短片默认写到 DCIM/100LIVE_ 目录，iPhone 和"
                    " Mac 可以直接识别为 Live Photo。短片和配对清单先写，JPEG 在后台"
                    "补拷，中途关机的话下次开机会续传。照片存为 HEIF（.HIF 或"
                    " .HEIC）时也可以拍摄实况照片。这些行为在本整合版本上待真机确认。"
                ),
            ),
            FeatureItem(
                title="Live Photo 状态显示与快捷回放",
                description=(
                    "在取景及照片回放界面显示 Live 状态标识，并可通过 REC 按键作为"
                    " Live Photo 的快捷回放入口。实况照片子页里可以关掉这个回放入口，"
                    "也可以把实况期间的快门音静音。"
                ),
            ),
            FeatureItem(
                title="实时 3D LUT 调色",
                description=(
                    "从存储卡的 FWEXT 目录加载标准 .cube LUT 文件，可以按一级分类"
                    "目录存放，单个文件不超过 2 MiB，文件名用 ASCII 字符。通过照片"
                    "拍摄菜单第 47 项（选择 LUT）调用，浏览器每页 20 项，并提供 "
                    " EVF / LCD 实时取景预览。实时取景预览、照片直出应用和实况视频"
                    "应用可以分别开关，14-bit NEF RAW 不应用该 LUT。开启实时取景"
                    "预览时取景帧数可能在 60 和 30 之间变化，关闭预览即可恢复，这个"
                    "变化在本整合版本上待真机确认。"
                ),
            ),
            FeatureItem(
                title="C64 Picture Control 滤镜槽",
                description=(
                    "把照片与视频的自定义优化校准槽位从原厂 9 槽扩展到 64 槽，"
                    "槽位上限可选 64、32、9 三档，并可手动选择首选存储卡。提供 "
                    "[FC]C-10 至 [FC]C-64 原生图标和 Fn 拨盘切槽。切换优化校准后"
                    "立刻关机，当前选择也会在关机前写回存储卡。"
                ),
            ),
            FeatureItem(
                title="竖屏录像（Portrait Video）",
                description=(
                    "在「Z8 扩展设置」根页就地开关竖屏视频录制，录像文件及回放"
                    "元数据里保留正确的竖屏方向信息，取景画面和直方图也转成竖屏。"
                    "开关状态保存到存储卡，重启后不丢失。"
                ),
            ),
            FeatureItem(
                title="原生慢与快动作（S&Q）",
                description=(
                    "提供 5 档慢动作（24p、25p、30p、50p、60p）和 6 档快动作（2x、"
                    "4x、8x、12x、24x、30x）。H.264、H.265 和 Proxy MP4 走一条录制"
                    "管线，ProRes 和 N-RAW 走另一条，两条管线都支持。入口有三处："
                    "视频拍摄菜单第 45 行、g2 自定义控制第 94 项和 g1 视频 i 菜单第 "
                    "39 项。S&Q 子菜单共 13 行。S&Q 激活时录像固定静音，子菜单里"
                    "不再有静音开关。可用的慢动作与快动作档位随当前拍摄帧率限定。"
                    "慢动作影片的机内回放在本整合版本上待真机确认。"
                ),
            ),
        ),
        note=(
            "z8-extended 的构建回执里没有真机签收记录。本整合版本上这一组功能"
            "都待真机确认，验证阶段见真机分阶段刷写方案的 D2 和 D8。"
        ),
    ),
    FeatureGroup(
        key="nfp",
        filter_label="NikonFirmwarePatch",
        title="NikonFirmwarePatch 扩展",
        source_label="NikonFirmwarePatch v0.5.2",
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
                    "并在关机、重新开机及待机恢复后保留设置。切换 A/B 设置银行后"
                    "勾选状态可能丢失。"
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
        filter_label="对焦优化模型",
        title="对焦优化模型",
        source_label="expeed7-models（YCX81 等，CC BY-NC-SA 4.0 加摄影商用例外）",
        url="https://github.com/YCX81/expeed7-models",
        items=(
            FeatureItem(
                title="自动模式动物模型优化（QDATA_ANI_V2）",
                description=(
                    "默认采用 QDATA_ANI_V2，在 Auto 模式下与车辆模型联合运行，"
                    "提升动物与鸟类检出并降低天空小飞机误判为鸟。"
                ),
            ),
            FeatureItem(
                title="自动模式车辆模型优化（QDATA_VEH_V2）",
                description=(
                    "默认采用 QDATA_VEH_V2，在 Auto 模式下与动物模型联合运行，"
                    "增强车辆与飞机检测并减少飞机误判为汽车。"
                ),
            ),
            FeatureItem(
                title="人物识别模型优化（PCNNP700）",
                description="优化人物主体检测模型，针对人物身体、头部和面部识别。",
            ),
            FeatureItem(
                title="动物识别模型优化（PCNNP740）",
                description="优化动物主体检测模型，覆盖动物身体、头部和眼部识别。",
            ),
            FeatureItem(
                title="鸟类识别模型优化（默认 PCNNP744_V4）",
                description=(
                    "默认采用 PCNNP744_V4 姿态均衡版：兼顾难姿态鸟眼锁焦、小鸟起锁与"
                    "取景纯净度，上游选型指引的默认档。另有 V5_1 硬负样本强化、"
                    "V5_384 高清蒸馏、TRUNK1 高召回雷达骨干（与贴吧 E7.5-preview 发布"
                    "的文件相同）等版本可选，可以在第一步展开「自定义对焦优化模型」"
                    "切换或恢复原厂。"
                ),
            ),
            FeatureItem(
                title="飞鸟主路雷达（PCNNP74R_RADAR1）",
                description=(
                    "TRUNK1 的 BA2 安全校准版，小鸟召回高、枯枝误报为零。文件放在卡上"
                    "后，可在相机的「飞鸟主路模型」菜单里与稳健单路切换。"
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
            FeatureItem(
                title="副路高清与鸟眼精修模型",
                description=(
                    "BIRD_C2、M1U480、FACE_C2、BIRDNP 四组 Core 2 副路与 Wave 2 精修"
                    "模型：飞鸟与人物的高清放大复核、自动主体高清副路、鸟眼亚像素"
                    "精修与防树枝。功能启停在「对焦策略 → 副路高清加速」和"
                    "「Wave2 眼部/防树枝」。"
                ),
            ),
            FeatureItem(
                title="VIP 人脸优先模型",
                description=(
                    "FACENP、FACEMDL_A1A、LAND5MDL、BODYNP 四组人脸识别与人体续追"
                    "模型：指定人脸识别、CPU 兜底复核、关键点对齐、躯干 Re-ID。"
                    "功能启停在「人脸优先与注册 → 优先模式」（默认关闭）。"
                ),
            ),
        ),
        note=(
            "全部模型的优化权重来自 YCX81 的 expeed7-models 仓库（提交 2b7dc26，"
            "CC BY-NC-SA 4.0 加摄影商用例外；其中 TRUNK1 与贴吧 E7.5-preview 发布的"
            "同名文件相同，CAL 档含贡献者 RdWing 的校准）。模型文件由程序按选择放进"
            "存储卡的 FWEXT 文件夹，固件从卡上读取：替换权重类（主体识别、对象分类）"
            "可以选原厂，选原厂时不放文件；增强类（雷达、副路高清、人脸）没有原厂"
            "对应，总是放置所选版本，功能的启停靠相机里 Z8 扩展设置的菜单。换模型"
            "选择后用「更新对焦优化模型」按钮直接更新卡上的 FWEXT，程序会删掉不再"
            "投放的旧文件。替换权重要在相机里打开「对焦策略 → 策略开关」才生效，"
            "这个开关默认关闭，QDATA 模型在打开开关后要重启一次相机才生效。打开"
            "「策略开关」同时打开 z8-extended 的整套对焦策略。其中「遮挡续追」"
            "「部位稳定」「副路高清加速」「防背景抢焦」「景深缩窗」「Wave2 眼部/防树枝」"
            "六项可以在菜单里单独关掉。只换权重、不要对焦策略的做法见使用说明第四节。"
        ),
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
                    "Live Photo 录制期间由 z8-extended 接管快门声音请求，自定义 WAV "
                    "在 Live Photo 录制期间不播放。Live Photo 关闭时，自定义 WAV "
                    "快门音恢复正常。"
                ),
            ),
            FeatureItem(
                title="单点主体侦测默认全开",
                description=(
                    "上游单点主体侦测在存储块初始全零（例如首次刷机）时默认关闭全部"
                    "对焦模式的主体识别。本项目已额外处理，默认开启照片全部 10 项和"
                    "视频全部 7 项；旧版至少勾选一项的配置升级后原样保留，旧版全关"
                    "状态升级后会改为默认全开，之后手动关闭并重启仍保持关闭。"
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
        key="z8_extended",
        name="z8-extended",
        description="FWEXT 扩展（权利人 YCX81，GPL-3.0-only；本项目按声明标注了修改）",
        links=(("仓库", "https://github.com/YCX81/z8-extended"),),
        licenses=(
            LicenseDoc(label="GPL-3.0-only", resource_key="z8-extended-LICENSE"),
            LicenseDoc(label="NOTICE", resource_key="z8-extended-NOTICE.md"),
        ),
    ),
    ComponentEntry(
        key="z8_extended_manuals",
        name="z8-extended 使用手册",
        description=(
            "配套工具页「使用手册」区的两份 PDF：入门指南（初级用户）和固件功能及"
            "使用说明（详细）。作者是 z8-extended 的作者 YCX81，版权归作者，本项目"
            "不改动 PDF 的内容，也没有内嵌它们的许可原文"
        ),
        links=(("仓库", "https://github.com/YCX81/z8-extended"),),
        licenses=(),
    ),
    ComponentEntry(
        key="nfp",
        name="NikonFirmwarePatch",
        description=(
            "N-RAW Open Gate、反挤压、ProRes、Log、HEIF、Pixel Shift、RAW 预拍等"
            "扩展，另附视频后期 F LUT 包（Xinmiao Zhao 等）"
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
        description=(
            "对焦优化模型权重（YCX81 等，含贡献者 RdWing 的 CAL 校准档）。"
            "CC BY-NC-SA 4.0 加摄影商用例外：装进相机拍照、拍视频、交付商业作品均"
            "获许可，出售模型本身或付费固件包不获许可。其中 TRUNK1 与贴吧"
            "E7.5-preview 发布的同名文件相同"
        ),
        links=(
            ("仓库", "https://github.com/YCX81/expeed7-models"),
            ("E7.5-preview", "https://tieba.baidu.com/p/11307392932"),
        ),
        licenses=(
            LicenseDoc(label="CC BY-NC-SA 4.0", resource_key="expeed7-models-LICENSE.txt"),
            LicenseDoc(
                label="摄影商用例外", resource_key="expeed7-models-EXCEPTIONS.md"
            ),
            LicenseDoc(label="NOTICE", resource_key="expeed7-models-NOTICE.md"),
        ),
    ),
    ComponentEntry(
        key="zf_grain",
        name="ZF_GRAIN.bin",
        description=(
            "颗粒模拟功能所使用的颗粒定义文件，原作者未知。"
            "程序生成时把它放进输出目录的 FWEXT 文件夹，固件自带一份默认颗粒数据。"
        ),
        links=(),
        licenses=(),
    ),
    ComponentEntry(
        key="nikon_slot_manager",
        name="Nikon Slot Manager",
        description="存储卡 FWEXT 滤镜槽管理工具（YCX81）",
        links=(("仓库", "https://github.com/YCX81/nikon-slot-manager"),),
        licenses=(
            LicenseDoc(label="MIT", resource_key="nikon-slot-manager-LICENSE"),
        ),
    ),
    ComponentEntry(
        key="lut_to_np3",
        name="LUT → NP3",
        description="离线 .cube LUT 转尼康 .NP3 配方工具（YCX81）",
        links=(("仓库", "https://github.com/YCX81/lut-to-np3"),),
        licenses=(),
    ),
    ComponentEntry(
        key="qt",
        name="Qt / PySide6",
        description="图形界面运行库",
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
    ComponentEntry(
        key="sarasa",
        name="Sarasa Gothic",
        description="内嵌 Sarasa UI SC",
        links=(
            ("仓库", "https://github.com/be5invis/Sarasa-Gothic"),
            (
                "版本",
                "https://github.com/be5invis/Sarasa-Gothic/releases/tag/v1.0.44",
            ),
        ),
        licenses=(LicenseDoc(label="SIL OFL 1.1", resource_key="Sarasa-OFL-1.1.txt"),),
    ),
    ComponentEntry(
        key="cascadia_mono",
        name="Cascadia Mono",
        description="内嵌 Cascadia Mono Regular",
        links=(
            ("仓库", "https://github.com/microsoft/cascadia-code"),
            ("版本", "https://github.com/microsoft/cascadia-code/releases/tag/v2407.24"),
        ),
        licenses=(
            LicenseDoc(
                label="SIL OFL 1.1",
                resource_key="CascadiaMono-OFL-1.1.txt",
            ),
        ),
    ),
    ComponentEntry(
        key="ffmpeg",
        name="FFmpeg",
        description=(
            "音频与视频音轨解码（内嵌本项目精简构建的 Windows 版 FFmpeg 9.0.2，"
            "不需要另行安装 ffmpeg）"
        ),
        links=(
            ("FFmpeg 源码", "https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz"),
            ("精简构建脚本", f"{REPO_URL}/blob/main/scripts/build_ffmpeg_slim.py"),
        ),
        licenses=(
            LicenseDoc(label="LGPL-2.1", resource_key="LGPL-2.1.txt"),
            LicenseDoc(label="NOTICE", resource_key="FFmpeg-NOTICE.md"),
        ),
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


def _no_dialog_default(button: QPushButton) -> QPushButton:
    """摘掉 QDialog 中按钮的回车默认态，返回原按钮。

    QDialog 里的 QPushButton 默认 autoDefault=True，第一个加入的按钮会被
    当成默认按钮；在搜索框按回车时，returnPressed 之外还会点到这个默认
    按钮，误覆盖剪贴板或误切页面。两个对话框里的每个按钮都要过本函数。
    """
    button.setAutoDefault(False)
    button.setDefault(False)
    return button

# ---- 四页帮助窗口（规格 5.1 与 5.2）----
RAIL_WIDTH_PX = 200
PAGE_MARGIN_H_PX = 26
PAGE_MARGIN_V_PX = 22
HELP_WINDOW_SIZE = (860, 620)
FEATURES_SEARCH_PLACEHOLDER = "搜索功能关键词，例如 LUT、Open Gate、快门音…"
ALL_FILTER_LABEL = "全部"
EMPTY_FEATURES_TEXT = "没有找到匹配的功能"
DETAILS_LINK_TEXT = "查看详情"
FEATURE_CATALOG_URL = f"{REPO_URL}/blob/main/docs/feature-catalog.md"
SOURCE_LINK_TEXT = "查看来源"
HOME_LABEL_TEXT = "项目主页"
REPO_LINK_TEXT = "GitHub 仓库"
NO_LICENSE_BADGE_TEXT = "上游无 LICENSE"
FEATURES_SUBTITLE = "基于 Nikon Z8 官方固件 C 3.11，整合以下六类共 34 项功能。"
USAGE_SUBTITLE = "按以下三步生成升级包和 FWEXT 目录。"
FLASH_SUBTITLE = "操作相机前请先完整阅读以下步骤。"
LICENSES_SUBTITLE = "各组件与对应许可证如下，点击右侧按钮可查看内嵌许可原文。"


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
        self.setFixedSize(700, 520)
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
        self._copy_button = _no_dialog_default(QPushButton(COPY_LABEL))
        self._copy_button.clicked.connect(self.copy_text)
        self._close_button = _no_dialog_default(QPushButton(CLOSE_LABEL))
        self._close_button.clicked.connect(self.close)
        header.addWidget(self._copy_button)
        header.addWidget(self._close_button)
        outer.addLayout(header)

        # 胶囊行用可折行的 FlowLayout，并且直接 addLayout 进外层布局：
        # 由父布局驱动几何（与功能页筛选胶囊一致）。挂在中间 QWidget 上时，
        # Windows 平台不会随窗口缩放重排胶囊，导致折行失效、横向裁切。
        self._doc_bar = FlowLayout(spacing=6)
        self._doc_bar.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(self._doc_bar)

        find_bar = QHBoxLayout()
        find_bar.setSpacing(6)
        self._search_edit = QLineEdit()
        self._search_edit.setObjectName("helpSearch")
        self._search_edit.setPlaceholderText(SEARCH_PLACEHOLDER)
        # 搜索框不再钳死 220 像素：最窄时收小到 160，宽窗最多放宽到 260
        self._search_edit.setMinimumWidth(160)
        self._search_edit.setMaximumWidth(260)
        self._search_edit.returnPressed.connect(self._find_forward)
        self._prev_button = _no_dialog_default(QPushButton(PREV_LABEL))
        self._prev_button.setObjectName("searchNav")
        # Maximum 策略让查找按钮保持自然窄宽，把空间留给状态提示
        self._prev_button.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self._prev_button.clicked.connect(self._find_backward)
        self._next_button = _no_dialog_default(QPushButton(NEXT_LABEL))
        self._next_button.setObjectName("searchNav")
        self._next_button.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self._next_button.clicked.connect(self._find_forward)
        self._search_status = QLabel("")
        self._search_status.setProperty("role", "help_note")
        self._search_status.setProperty("tone", "hint")
        # 最窄宽度放不下整句提示时折行，而不是横向裁切
        self._search_status.setWordWrap(True)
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
        # Esc/reject 这类不走 closeEvent 的关闭路径也要立即停掉定时器
        self.finished.connect(lambda _result: self._copy_timer.stop())

    def _rebuild_doc_bar(self) -> None:
        for button in self._doc_group.buttons():
            self._doc_group.removeButton(button)
        self._doc_buttons = []
        bar = self._doc_bar
        while (item := bar.takeAt(0)) is not None:
            widget = item.widget()
            if widget is not None:
                # 立刻脱离控件树，旧胶囊不留到下一次事件循环
                widget.setParent(None)
                widget.deleteLater()
        licenses = self._component.licenses
        if not licenses:
            # 没有许可文档：清空后的布局为零项，外层布局自动收起这一行
            return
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
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            _no_dialog_default(button)
            self._doc_group.addButton(button, index)
            bar.addWidget(button)
            self._doc_buttons.append(button)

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


class FlowLayout(QLayout):
    """横向排满自动折行的布局：分类胶囊在窄窗口下折成多行，不横向溢出。"""

    def __init__(self, parent: QWidget | None = None, spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._spacing = spacing

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientations:
        return Qt.Orientations(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize(0, 0)
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        extra = QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        )
        return size + extra

    def _do_layout(self, rect: QRect, *, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(
            margins.left(), margins.top(), -margins.right(), -margins.bottom()
        )
        x, y = effective.x(), effective.y()
        line_height = 0
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self._spacing
            if next_x - self._spacing > effective.right() and line_height > 0:
                x = effective.x()
                y += line_height + self._spacing
                next_x = x + hint.width() + self._spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class HelpWindow(QDialog):
    """四页帮助窗口：左侧导航栏加右侧滚动卡片页。

    外链经 QDesktopServices 在系统浏览器打开；许可按钮弹出（并复用）
    单一 LicenseDialog。切页、切分类或改关键词时目标页滚动条回到顶部。
    """

    PAGE_KEYS = ("features", "usage", "flash", "licenses")
    NAV_TITLES = ("功能列表", "使用步骤", "刷机步骤", "组件与许可")

    def __init__(
        self,
        resources: Resources,
        palette: Palette,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._resources = resources
        self.palette = palette
        self._license_dialog: LicenseDialog | None = None
        self._current_page = self.PAGE_KEYS[0]
        self._filter_category = ALL_FILTER_KEY
        self._search_query = ""
        self._visible_feature_titles: list[str] = []
        self._external_urls: set[str] = set()
        self._nav_buttons: list[QPushButton] = []
        self._filter_buttons: dict[str, QPushButton] = {}
        # (分组, 分组容器, [(功能项, 功能卡片)])：筛选时按组整块显隐
        self._group_blocks: list[
            tuple[FeatureGroup, QWidget, list[tuple[FeatureItem, QWidget]]]
        ] = []
        self._pages: dict[str, QScrollArea] = {}

        self.setWindowTitle(f"{APP_NAME} 帮助")
        self.setFixedSize(*HELP_WINDOW_SIZE)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_rail())
        self._stack = QStackedWidget()
        outer.addWidget(self._stack, 1)
        self._build_features_page()
        self._build_usage_page()
        self._build_flash_page()
        self._build_licenses_page()

        # Esc/reject 关掉帮助窗时，许可弹窗一并收尾（closeEvent 之外的路径）
        self.finished.connect(self._close_license_dialog_on_finish)

        self.set_palette(palette)
        self.show_page(self.PAGE_KEYS[0])
        self.filter_features()

    # ---------- 结构 ----------

    def _build_rail(self) -> QFrame:
        rail = QFrame()
        rail.setObjectName("helpRail")
        rail.setFixedWidth(RAIL_WIDTH_PX)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(0)

        layout.addWidget(self._label(APP_NAME, "title"))
        layout.addSpacing(2)
        layout.addWidget(self._label(APP_VERSION, "author", "secondary"))
        layout.addSpacing(2)
        # 内嵌固件补丁版本行：与主窗口同源，派生自 manifest，不硬编码。
        fw_label = self._label(
            f"内嵌 {firmware_short_version(self._resources.manifest.version)} 版本固件补丁",
            "small",
            "hint",
        )
        fw_label.setWordWrap(True)
        layout.addWidget(fw_label)
        layout.addSpacing(2)

        layout.addSpacing(12)
        layout.addWidget(self._divider())
        layout.addSpacing(12)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for key, title in zip(self.PAGE_KEYS, self.NAV_TITLES, strict=True):
            button = QPushButton(title)
            button.setObjectName("helpNav")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            _no_dialog_default(button)
            button.clicked.connect(lambda _checked=False, k=key: self.show_page(k))
            self._nav_group.addButton(button)
            layout.addWidget(button)
            self._nav_buttons.append(button)

        layout.addStretch(1)
        layout.addWidget(self._divider())
        layout.addSpacing(10)
        layout.addWidget(self._label(HOME_LABEL_TEXT, "small", "hint"))
        layout.addSpacing(4)
        layout.addWidget(
            self._link_button(REPO_LINK_TEXT, REPO_URL),
            0,
            Qt.AlignmentFlag.AlignLeft,
        )
        return rail

    def _make_page(self, key: str) -> QVBoxLayout:
        scroll = QScrollArea()
        scroll.setObjectName("helpScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(
            PAGE_MARGIN_H_PX, PAGE_MARGIN_V_PX, PAGE_MARGIN_H_PX, PAGE_MARGIN_V_PX
        )
        layout.setSpacing(10)
        scroll.setWidget(content)
        self._pages[key] = scroll
        self._stack.addWidget(scroll)
        return layout

    def _build_features_page(self) -> None:
        layout = self._make_page("features")
        page_header = QHBoxLayout()
        page_header.addWidget(self._page_title(self.NAV_TITLES[0]))
        page_header.addSpacing(8)
        page_header.addStretch(1)
        page_header.addWidget(
            self._link_button(DETAILS_LINK_TEXT, FEATURE_CATALOG_URL)
        )
        layout.addLayout(page_header)
        layout.addWidget(self._subtitle(FEATURES_SUBTITLE))
        layout.addSpacing(4)

        self._search_edit = QLineEdit()
        self._search_edit.setObjectName("helpSearch")
        self._search_edit.setPlaceholderText(FEATURES_SEARCH_PLACEHOLDER)
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(
            lambda text: self.filter_features(query=text)
        )
        layout.addWidget(self._search_edit)

        pill_layout = FlowLayout()
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        categories: tuple[tuple[str, str], ...] = (
            (ALL_FILTER_KEY, ALL_FILTER_LABEL),
            *((group.key, group.filter_label) for group in FEATURE_GROUPS),
        )
        for key, label_text in categories:
            button = QPushButton(label_text)
            button.setObjectName("filterPill")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            _no_dialog_default(button)
            button.clicked.connect(
                lambda _checked=False, k=key: self.filter_features(category=k)
            )
            self._filter_group.addButton(button)
            pill_layout.addWidget(button)
            self._filter_buttons[key] = button
        self._filter_buttons[ALL_FILTER_KEY].setChecked(True)
        layout.addLayout(pill_layout)
        layout.addSpacing(6)

        self._empty_label = self._label(EMPTY_FEATURES_TEXT, "help_note", "hint")
        layout.addWidget(self._empty_label)

        for group in FEATURE_GROUPS:
            block = QWidget()
            block_layout = QVBoxLayout(block)
            block_layout.setContentsMargins(0, 6, 0, 6)
            block_layout.setSpacing(8)
            header = QHBoxLayout()
            title_label = self._label(group.title, "group_title")
            title_label.setWordWrap(True)
            header.addWidget(title_label)
            header.addSpacing(8)
            header.addStretch(1)
            header.addWidget(self._link_button(SOURCE_LINK_TEXT, group.url))
            block_layout.addLayout(header)
            source_label = self._label(group.source_label, "small", "secondary")
            source_label.setWordWrap(True)
            block_layout.addWidget(source_label)
            cards: list[tuple[FeatureItem, QWidget]] = []
            for item in group.items:
                card = self._feature_card(item)
                block_layout.addWidget(card)
                cards.append((item, card))
            if group.note:
                note = self._label(group.note, "help_note", "hint")
                note.setWordWrap(True)
                block_layout.addWidget(note)
            layout.addWidget(block)
            self._group_blocks.append((group, block, cards))
        layout.addStretch(1)

    def _build_usage_page(self) -> None:
        layout = self._make_page("usage")
        stock_name = self._resources.manifest.stock.filename
        layout.addWidget(self._page_title(self.NAV_TITLES[1]))
        layout.addWidget(self._subtitle(USAGE_SUBTITLE))
        layout.addSpacing(4)
        steps: tuple[tuple[str, str, str], ...] = (
            (
                "1",
                "选择官方原厂固件",
                (
                    "点击「选择原厂固件…」，或直接把官方 "
                    f"{stock_name} 拖进窗口。程序会自动校验文件，"
                    "只有官方 C 3.11 原厂包可以通过。"
                ),
            ),
            (
                "2",
                "生成并校验",
                (
                    "状态行显示「SHA-256 与期望值一致」后，点击「生成并校验」，"
                    "按提示选择存储卡根目录。目标文件夹里有 .bin 文件时，"
                    "程序列出清单，确认删除后继续。"
                ),
            ),
            (
                "3",
                "自动写入存储卡",
                (
                    "生成和全部校验通过后，固件与模型文件自动写入存储卡：删掉确认"
                    "过的 .bin 文件、写入升级包、按选择更新 FWEXT 文件夹，写完逐个"
                    "读回校验。完成弹窗和结果区列出全部明细，构建留档在临时目录里。"
                    "只想换模型不想重新生成固件时，用「更新对焦优化模型」按钮，"
                    "它只更新 FWEXT 且不需要选择原厂固件。"
                ),
            ),
        )
        for badge, title, body in steps:
            layout.addWidget(self._step_card(badge, title, body))
        layout.addStretch(1)

    def _build_flash_page(self) -> None:
        layout = self._make_page("flash")
        stock_name = self._resources.manifest.stock.filename
        output_name = self._resources.manifest.output.filename
        layout.addWidget(self._page_title(self.NAV_TITLES[2]))
        layout.addWidget(self._subtitle(FLASH_SUBTITLE))
        layout.addSpacing(4)

        warn = QFrame()
        warn.setObjectName("helpWarn")
        warn_layout = QVBoxLayout(warn)
        warn_layout.setContentsMargins(16, 12, 16, 14)
        warn_text = QLabel(
            "本固件为第三方修改固件，刷写存在风险，后果由使用者自行承担。"
            f"刷写前请确保电池满电、备份卡内数据，并保留官方 {stock_name} 备用。"
        )
        warn_text.setProperty("role", "help_body")
        warn_text.setWordWrap(True)
        warn_layout.addWidget(warn_text)
        layout.addWidget(warn)
        layout.addSpacing(2)

        steps: tuple[tuple[str, str, str], ...] = (
            (
                "1. 刷写前准备",
                (
                    "确认相机为 Nikon Z8，确保电池满电。备份存储卡上的重要资料，"
                    "记下关键自定义设置，并准备一张相机可正常读写的存储卡。"
                ),
                "",
            ),
            (
                "2. 文件已在存储卡上",
                (
                    "生成流程结束时，固件升级包和 FWEXT 文件夹已经写进存储卡根目录"
                    "（写入前逐个原子替换，写完读回校验）。FWEXT 文件夹里是这次选定"
                    "的对焦优化模型文件和 ZF_GRAIN.BIN，固件从卡上读取它们；固件还会"
                    "把一些功能的信息存成文件放在里面，程序不删这些文件。程序把卡上"
                    "确认过的 .bin 文件删掉了，卡上只保留这一个升级包 .bin 文件。"
                    "扩展功能的启停在相机的 Z8 扩展设置里。"
                ),
                f"<存储卡根目录>/\n├── {output_name}\n└── FWEXT/",
            ),
            (
                "3. 在相机上执行升级",
                (
                    "将存储卡插入相机并开机，进入「设定菜单 → 固件版本 → 升级」，"
                    "按屏幕提示确认。升级过程中屏幕可能黑屏较久，切勿断电。"
                    "完成后相机自动重启，可在「固件版本」中确认升级结果。"
                ),
                "",
            ),
            (
                "4. 如果出现异常",
                (
                    "升级出错或相机异常时请立即停止操作。可按相同拷卡流程刷回官方 "
                    f"{stock_name} 恢复原厂固件，若相机无法正常启动，请联系 Nikon 售后。"
                ),
                "",
            ),
            (
                "5. 用过旧版本的存储卡",
                (
                    "存储卡之前用过本固件的旧版本时，把卡插到电脑上直接再跑一次生成"
                    "或「更新对焦优化模型」即可：卡上还有旧版 FENESTRA 文件夹而没有"
                    "FWEXT 时，程序先把它自动改名为 FWEXT，里面的 .CFG 配置文件和 "
                    "LUTS 文件夹里的 LUT 文件都保留，固件继续读取；两者并存时程序"
                    "警告并保留 FENESTRA 不动，相机只读 FWEXT，建议自行删除闲置的"
                    " FENESTRA。换了模型选择时，程序会删掉卡上不再投放的旧模型文件"
                    "（例如换了自动主体高清的规格后删掉旧的 M1U 文件），不需要手动"
                    "清理。旧的 STARTUP-Z8.0 和 5 个 .wlm 文件不再加载，留着也不影响"
                    "使用。旧的安全旁路标志文件 BOOT-Z8.FLAG 已失效。安全旁路标志"
                    "文件是 SAFE.FLAG：在存储卡根目录或 FWEXT 文件夹里放一个名为 "
                    "SAFE.FLAG 的文件，扩展功能就全部关闭。单点主体侦测和自定义快门"
                    "音不受影响。排查问题时可以用它，用完删除这个文件并重启相机。"
                ),
                (
                    "自动改名：FENESTRA/ → FWEXT/（配置与 LUT 保留）\n"
                    "自动清理：不再投放的旧模型文件\n"
                    "可删除：STARTUP-Z8.0、*.wlm\n"
                    "已失效：BOOT-Z8.FLAG\n"
                    "安全旁路标志：\n"
                    "  A:\\SAFE.FLAG、A:\\FWEXT\\SAFE.FLAG\n"
                    "  B:\\SAFE.FLAG、B:\\FWEXT\\SAFE.FLAG"
                ),
            ),
        )
        for title, body, code in steps:
            layout.addWidget(self._text_card(title, body, code))
        layout.addStretch(1)

    def _build_licenses_page(self) -> None:
        layout = self._make_page("licenses")
        layout.addWidget(self._page_title(self.NAV_TITLES[3]))
        layout.addWidget(self._subtitle(LICENSES_SUBTITLE))
        layout.addSpacing(4)
        for comp in COMPONENTS:
            layout.addWidget(self._component_card(comp))
        layout.addStretch(1)

    def _feature_card(self, item: FeatureItem) -> QFrame:
        card = QFrame()
        card.setObjectName("helpCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 12)
        layout.setSpacing(4)
        title = QLabel(item.title)
        title.setProperty("role", "card_title")
        title.setWordWrap(True)
        description = QLabel(item.description)
        description.setProperty("role", "help_body")
        description.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(description)
        return card

    def _step_card(self, badge: str, title: str, body: str) -> QFrame:
        card = QFrame()
        card.setObjectName("helpCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(10)
        badge_label = QLabel(badge)
        badge_label.setObjectName("stepBadge")
        badge_label.setProperty("role", "step_badge")
        badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        head.addWidget(badge_label, 0, Qt.AlignmentFlag.AlignTop)
        title_label = QLabel(title)
        title_label.setProperty("role", "card_title")
        title_label.setWordWrap(True)
        head.addWidget(title_label, 1)
        layout.addLayout(head)
        body_label = QLabel(body)
        body_label.setProperty("role", "help_body")
        body_label.setWordWrap(True)
        layout.addWidget(body_label)
        return card

    def _text_card(self, title: str, body: str, code: str = "") -> QFrame:
        card = QFrame()
        card.setObjectName("helpCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(6)
        title_label = QLabel(title)
        title_label.setProperty("role", "card_title")
        title_label.setWordWrap(True)
        layout.addWidget(title_label)
        body_label = QLabel(body)
        body_label.setProperty("role", "help_body")
        body_label.setWordWrap(True)
        layout.addWidget(body_label)
        if code:
            code_label = QLabel(code)
            code_label.setObjectName("helpCode")
            code_label.setContentsMargins(10, 8, 10, 8)
            layout.addWidget(code_label)
        return card

    def _component_card(self, comp: ComponentEntry) -> QFrame:
        card = QFrame()
        card.setObjectName("helpCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 12, 16, 14)
        card_layout.setSpacing(6)

        name = QLabel(comp.name)
        name.setProperty("role", "group_title")
        name.setWordWrap(True)
        card_layout.addWidget(name)

        row = QHBoxLayout()
        row.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(4)
        # 外链用可折行的流式布局：窄窗口下多链接组件不把卡片撑出横向滚动条。
        links = FlowLayout()
        for link_label, url in comp.links:
            links.addWidget(self._link_button(link_label, url))
        left.addLayout(links)
        description = QLabel(comp.description)
        description.setProperty("role", "help_body")
        description.setWordWrap(True)
        description.setAlignment(
            Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft
        )
        left.addWidget(description)
        left.addStretch(1)
        row.addLayout(left, 1)

        if comp.licenses:
            right = QVBoxLayout()
            right.setSpacing(6)
            for doc_index, doc in enumerate(comp.licenses):
                button = QPushButton(doc.label)
                button.setObjectName("licenseBtn")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                _no_dialog_default(button)
                button.clicked.connect(
                    lambda _checked=False, k=comp.key, i=doc_index: self.open_license(
                        k, i
                    )
                )
                right.addWidget(button)
            right.addStretch(1)
            row.addLayout(right)
        else:
            badge = QLabel(NO_LICENSE_BADGE_TEXT)
            badge.setObjectName("badgeNone")
            row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        card_layout.addLayout(row)
        return card

    @staticmethod
    def _label(text: str, role: str, tone: str = "") -> QLabel:
        label = QLabel(text)
        label.setProperty("role", role)
        if tone:
            label.setProperty("tone", tone)
        return label

    def _page_title(self, text: str) -> QLabel:
        title = self._label(text, "page_title")
        title.setWordWrap(True)
        return title

    def _subtitle(self, text: str) -> QLabel:
        subtitle = self._label(text, "help_note", "secondary")
        subtitle.setWordWrap(True)
        return subtitle

    @staticmethod
    def _divider() -> QFrame:
        divider = QFrame()
        divider.setObjectName("helpDivider")
        divider.setFixedHeight(1)
        return divider

    def _link_button(self, text: str, url: str) -> QPushButton:
        button = QPushButton(f"{text} ↗")
        button.setObjectName("linkBtn")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        _no_dialog_default(button)
        button.clicked.connect(lambda _checked=False, u=url: self._open_url(u))
        self._external_urls.add(url)
        return button

    @staticmethod
    def _open_url(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    # ---------- 行为 ----------

    def show_page(self, key: str) -> None:
        """切换到指定页，目标页垂直滚动条回到顶部。"""
        index = self.PAGE_KEYS.index(key)
        self._current_page = key
        for number, button in enumerate(self._nav_buttons):
            button.setChecked(number == index)
        self._stack.setCurrentIndex(index)
        self._pages[key].verticalScrollBar().setValue(0)

    def filter_features(
        self, *, category: str | None = None, query: str | None = None
    ) -> int:
        """按分类与关键词过滤功能卡片，返回可见功能条数。

        分类与关键词同时生效（关键词忽略前后空格、大小写不敏感，
        匹配功能标题、说明与分组名）；无匹配时显示空态提示并隐藏
        空分组；切换分类或关键词变化时功能列表页滚动条回到顶部。
        """
        category_changed = category is not None and category != self._filter_category
        query_changed = query is not None and query.strip() != self._search_query
        reset_scroll = category_changed or query_changed
        if category is not None:
            self._filter_category = category
            for key, button in self._filter_buttons.items():
                button.setChecked(key == category)
        if query is not None:
            self._search_query = query.strip()
        needle = self._search_query.casefold()
        visible: list[str] = []
        for group, block, cards in self._group_blocks:
            in_category = self._filter_category in (ALL_FILTER_KEY, group.key)
            group_haystack = (group.title + " " + group.filter_label).casefold()
            shown: list[str] = []
            for item, card in cards:
                matched = in_category and (
                    not needle
                    or needle in (item.title + " " + item.description).casefold()
                    or needle in group_haystack
                )
                card.setVisible(matched)
                if matched:
                    shown.append(item.title)
            block.setVisible(bool(shown))
            visible.extend(shown)
        self._visible_feature_titles = visible
        self._empty_label.setVisible(not visible)
        if reset_scroll:
            self._pages["features"].verticalScrollBar().setValue(0)
        return len(visible)

    def open_license(self, component_key: str, doc_index: int = 0) -> LicenseDialog:
        """打开（或复用）单一许可弹窗并定位到指定组件与文档；未知组件键抛出 ValueError。"""
        component = next(
            (comp for comp in COMPONENTS if comp.key == component_key), None
        )
        if component is None:
            raise ValueError(f"未知组件：{component_key}")
        dialog = self._license_dialog
        if dialog is None:
            dialog = LicenseDialog(
                self._resources, self.palette, component, doc_index, parent=self
            )
            dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
            dialog.finished.connect(self._forget_license)
            self._license_dialog = dialog
        else:
            dialog.load_component(component, doc_index)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def _forget_license(self, _result: int) -> None:
        self._license_dialog = None

    def _close_license_dialog_on_finish(self, _result: int) -> None:
        """帮助窗被 reject（Esc 键）关掉时也把许可弹窗一并关闭。"""
        dialog = self._license_dialog
        if dialog is not None:
            dialog.close()

    def set_palette(self, palette: Palette) -> None:
        """换配色并转发给已打开的许可弹窗；当前页滚动位置保持不变。"""
        bar = self.current_scroll_bar()
        position = bar.value()
        self.palette = palette
        self.setStyleSheet(stylesheet(palette))
        if self._license_dialog is not None:
            self._license_dialog.set_palette(palette)
        bar.setValue(min(position, bar.maximum()))

    def closeEvent(self, event: QCloseEvent) -> None:
        # 帮助窗关闭时把许可弹窗一并关掉并清引用。
        dialog = self._license_dialog
        if dialog is not None:
            dialog.close()
        super().closeEvent(event)

    # ---------- 只读信息（供测试使用） ----------

    @property
    def current_page(self) -> str:
        return self._current_page

    def nav_titles(self) -> tuple[str, ...]:
        return tuple(button.text() for button in self._nav_buttons)

    def current_scroll_bar(self) -> QScrollBar:
        return self._pages[self._current_page].verticalScrollBar()

    def page_text(self, key: str) -> str:
        page = self._pages[key]
        parts = [label.text() for label in page.findChildren(QLabel)]
        parts.extend(button.text() for button in page.findChildren(QPushButton))
        return "\n".join(parts)

    def visible_feature_titles(self) -> list[str]:
        return list(self._visible_feature_titles)

    def license_dialog(self) -> LicenseDialog | None:
        return self._license_dialog

    def external_urls(self) -> set[str]:
        return set(self._external_urls)
