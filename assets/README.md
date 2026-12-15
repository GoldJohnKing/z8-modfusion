# assets

图形界面工具用到的图像资源和随程序分发的第三方许可正文。

| 文件 | 来源 | 用途 |
|---|---|---|
| `github.svg` | GitHub 标志的矢量图，图形来自 Primer Octicons 的 `mark-github-16`（MIT 许可） | 界面右上角的按钮图标，点击打开本项目仓库 |
| `help.svg` | 带外圈的问号，图形来自 Primer Octicons 的 `question-16`（MIT 许可） | 界面右上角的帮助按钮图标 |
| `app.ico` | 本项目生成：蓝色圆角方块加白色 `Z8`，含 16、32、48、64、256 五个尺寸 | 程序图标 |
| `LICENSE-LGPL-3.0.txt`、`LICENSE-GPL-3.0.txt` | GNU 官方的 LGPLv3 和 GPLv3 正文 | 程序用到 Qt 和 PySide6，随程序带上这两份正文 |
| `LICENSE-Octicons-MIT.txt` | Primer Octicons 仓库的 MIT 许可正文（原样复制） | 两个 SVG 图标的图形来自 Octicons，随程序带上来源许可 |
| `LICENSE-Sarasa-OFL-1.1.txt` | Sarasa Gothic（`be5invis/Sarasa-Gothic` v1.0.44）的 SIL OFL 1.1 许可正文（原样复制） | 内嵌正文界面字体 `SarasaUiSC-Regular.ttf` 与 `SarasaUiSC-Bold.ttf` 的许可原文（字体二进制存放在 gitignored 的 `build/inputs/fonts/`） |
| `LICENSE-CascadiaMono-OFL-1.1.txt` | Cascadia Code（`microsoft/cascadia-code` v2407.24）的 SIL OFL 1.1 许可正文（原样复制） | 内嵌等宽字体 `CascadiaMono-Regular.ttf` 的许可原文（字体二进制存放在 gitignored 的 `build/inputs/fonts/`） |
| `LICENSE-LGPL-2.1.txt` | GNU 官方的 LGPLv2.1 正文（原样复制） | 内嵌精简 FFmpeg 的许可原文，随程序暂存为 `LGPL-2.1.txt` |
| `FFmpeg-NOTICE.md` | 本项目编写 | 内嵌精简 FFmpeg 的来源、工具链、配置摘要和许可说明 |

两个 SVG 的根节点带 `fill="#000000"`。程序运行时把第一个 `fill` 换成当前主题的文字颜色，所以浅色主题下是深色，深色主题下是浅色。

GitHub 标志是 GitHub 的商标。这里只按原样使用它来链接到本项目在 GitHub 上的仓库，
不改形，也不用于其它用途。

`app.ico` 是一次性生成的产物，已提交，平时不用重新生成。
