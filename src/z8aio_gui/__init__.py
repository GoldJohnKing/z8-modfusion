"""Z8 ModFusion 图形界面工具（Windows 单文件程序）。

这个包不进用户套件，只随 Nuitka 构建的 exe 分发。
"""

APP_NAME = "Z8 ModFusion"
APP_AUTHOR = "GoldJohnKing"
APP_VERSION = "v0.0.1"
EXE_NAME = "z8-modfusion-gui-v0.0.1-win64.exe"
REPO_URL = "https://github.com/GoldJohnKing/z8-modfusion"

# FENESTRA 存储卡文件（上游 fenestra-z8 钉住的六个文件）。
FENESTRA_FILES = (
    "STARTUP-Z8.0",
    "filmsim.wlm",
    "livephoto.wlm",
    "lut.wlm",
    "portrait.wlm",
    "slotcard.wlm",
)