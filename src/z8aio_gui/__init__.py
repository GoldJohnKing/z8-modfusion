"""Z8 ModFusion 图形界面工具（Windows 单文件程序）。

这个包不进用户套件，只随 Nuitka 构建的 exe 分发。
"""

APP_NAME = "Z8 ModFusion"
APP_AUTHOR = "GoldJohnKing"
APP_VERSION = "v1.1.0"
APP_FILE_VERSION = "1.1.0.0"
EXE_NAME = f"z8-modfusion-gui-{APP_VERSION}-win64.exe"
REPO_URL = "https://github.com/GoldJohnKing/z8-modfusion"

# 随程序分发的两个界面 SVG 图标（位于 assets/，暂存到数据目录根）。
ICON_FILES = (
    "github.svg",
    "help.svg",
)

# 十四份随程序分发的许可与声明文本：(仓库相对路径, 暂存文件名)。
# resources.py 与 scripts/build_gui_data.py 都从这里取，不再各自维护清单。
# 其中 z8-extended-LICENSE 与 z8-extended-NOTICE.md 是扩展功能来源 z8-extended
# （GPL-3.0-only，YCX81）的许可正文和声明，NOTICE 要求再分发时保留署名；
# LGPLv3 与 GPLv3 正文是因为程序用到 Qt 和 PySide6（LGPLv3）；
# Octicons MIT 是两个界面图标的来源许可；
# Sarasa OFL 1.1 与 Cascadia Mono OFL 1.1 是内嵌字体的来源许可；
# LGPL-2.1 与 FFmpeg-NOTICE 对应内嵌的精简 FFmpeg；
# nikon-slot-manager-LICENSE 是内嵌滤镜槽管理工具的 MIT 许可。
LICENSE_SOURCES = (
    ("LICENSE", "LICENSE"),
    ("refs/z8-card-wav/LICENSE", "z8-card-wav-LICENSE"),
    ("refs/z8-card-wav/NOTICE.md", "z8-card-wav-NOTICE"),
    ("refs/z8-extended/LICENSE", "z8-extended-LICENSE"),
    ("refs/z8-extended/NOTICE.md", "z8-extended-NOTICE.md"),
    ("refs/NikonFirmwarePatch/NOTICE.md", "nfp-NOTICE.md"),
    ("assets/LICENSE-LGPL-3.0.txt", "LGPL-3.0.txt"),
    ("assets/LICENSE-GPL-3.0.txt", "GPL-3.0.txt"),
    ("assets/LICENSE-Octicons-MIT.txt", "Octicons-MIT.txt"),
    ("assets/LICENSE-Sarasa-OFL-1.1.txt", "Sarasa-OFL-1.1.txt"),
    ("assets/LICENSE-CascadiaMono-OFL-1.1.txt", "CascadiaMono-OFL-1.1.txt"),
    ("refs/nikon-slot-manager/LICENSE", "nikon-slot-manager-LICENSE"),
    ("assets/FFmpeg-NOTICE.md", "FFmpeg-NOTICE.md"),
    ("assets/LICENSE-LGPL-2.1.txt", "LGPL-2.1.txt"),
    # expeed7-models 的三份许可文件（CC BY-NC-SA 4.0 加摄影商用例外），
    # 随图形界面数据目录分发，帮助窗口「组件与许可」页展示。
    ("refs/expeed7-models/LICENSE", "expeed7-models-LICENSE.txt"),
    ("refs/expeed7-models/EXCEPTIONS.md", "expeed7-models-EXCEPTIONS.md"),
    ("refs/expeed7-models/NOTICE.md", "expeed7-models-NOTICE.md"),
)
LICENSE_NAMES = tuple(staged for _rel, staged in LICENSE_SOURCES)

# 内嵌字体：Sarasa UI SC 作为正文，Cascadia Mono 作为等宽字体。
# 三个文件都从 build/inputs/fonts/ 校验后打进数据目录。
FONT_FILES = (
    "SarasaUiSC-Regular.ttf",
    "SarasaUiSC-Bold.ttf",
    "CascadiaMono-Regular.ttf",
)
