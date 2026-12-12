# 图形界面程序构建记录（v0.0.1，PySide6 版）

日期：2026-12-11，2026-12-12 帮助窗口改版后两次重编（第二次是整分支
评审后的最终修复波）。被测产物：`z8-modfusion-gui-v0.0.1-win64.exe`，
28,040,704 字节，SHA-256
`83f883c12b252f16d01e3b00ed8e9c15b0aa6f8725d1a6318301e0540b33c0ae`。
同日首次改版产物为 28,039,680 字节，SHA-256
`7d51685223d92204739df481bc5ea967329a314e44e7201e8bbda9e4331c8d40`。
2026-12-11 的旧产物为 27,961,344 字节，SHA-256
`140d1596d400c5846d0d60aaeb6efa77419a51121bdc14f891e9e1e19488f63d`。
程序内嵌的固件数据以 `release-manifest.json` 为准（04.06.p1，Build ID
`0x7F71DFF6`），包括预编译补丁 `46bf5add…`、六个 FENESTRA 卡文件和十一份
许可与声明文本：项目 LICENSE（AGPL-3.0）、fenestra-z8 的 LICENSE、
LICENSE-Z8.md、EXCEPTIONS.md 和 NOTICE，z8-card-wav 的 LICENSE 与 NOTICE，
NikonFirmwarePatch 的 nfp-NOTICE.md，界面图标 Primer Octicons 的
Octicons-MIT.txt，以及 Qt 与 PySide6 对应的 LGPL-3.0.txt 和 GPL-3.0.txt。
相比 2026-12-11 的八份，新增三份：fenestra 的 EXCEPTIONS.md（商业摄影
豁免）、NikonFirmwarePatch 的声明、Octicons 的 MIT 许可，都是帮助窗口
许可弹窗要展示的原文。本文只记录构建和验证，不创建 Release。

2026-12-12 当前状态补充：当前源码 `src/z8aio_gui/__init__.py` 的
`LICENSE_SOURCES` 已扩为十一份许可与声明文本，新增
`fenestra-EXCEPTIONS.md`、`nfp-NOTICE.md` 和 `Octicons-MIT.txt`。本文记录的
`140d1596…` 产物是八份许可文本的历史构建，不再代表当前源码的发布候选。
发布前须按当前源码重新构建 exe，重跑自检与人工验收，并更新产物哈希和本记录。
本文后续的八份许可文本与验证结论均指这个历史产物。

## 一、构建环境

| 项 | 版本 |
|---|---|
| 系统 | Windows 11（内部版本 26300） |
| 编译器 | MSVC 14.52（`vswhere` 定位，构建日志显示 `cl 14.5`） |
| Python | uv 管理的 CPython 3.13.9 |
| Nuitka | 4.4.2（`nuitka[onefile]`，带 zstandard 0.26.0） |
| 界面库 | PySide6-Essentials 6.12.1（Qt 6.12.1） |
| 构建环境 | `tools-src/gui-build/`（`pyproject.toml` 加 `uv.lock`，不含 numpy） |

## 二、构建命令

```sh
uv run python scripts/build_gui_data.py
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile
```

脚本先把 `src/`、`assets/`、`refs/z8-card-wav/`、数据目录和构建环境
定义复制到 Windows 临时目录，再在那里编译，产物复制到 `build/gui/`。
`-Mode standalone` 生成一个目录，用来核对程序里带了哪些文件。

## 三、Nuitka 参数

| 参数 | 作用 |
|---|---|
| `--enable-plugin=pyside6` | 让 Nuitka 处理 Qt 的 DLL 和插件 |
| `--include-package=z8aio`、`z8aio_gui`、`z8cardwav` | 把三个包编译进程序 |
| `--nofollow-import-to=numpy` | `release.py` 里开发侧才用的 numpy 不进程序 |
| `--include-data-dir=<数据目录>=z8aio_gui_data` | 清单、补丁、卡文件、许可文本、GitHub 图标、帮助图标 |
| `--include-data-files=<input.json>=resources/input.json` | `z8cardwav` 按 `__file__` 的上一级找这个文件 |
| `--noinclude-qt-plugins=tls` | 不带 tls 插件和它依赖的联网支持 |
| `--noinclude-dlls=...` | 去掉软件 OpenGL 渲染器、三个多余的平台插件、八个用不到的图片格式插件 |
| `--windows-icon-from-ico=assets/app.ico` | 程序图标 |
| `--windows-console-mode=disable` | 不显示控制台窗口 |

两个要知道的行为：

- Nuitka 的 `--include-qt-plugins` 只会在默认集合上往上加，往下减要用
  `--noinclude-qt-plugins`（按类）和 `--noinclude-dlls`（按文件，匹配发布
  目录里的路径）。
- 构建环境里没有 `zstandard` 时，单文件不压缩。第一次构建因此得到
  78,576,128 字节的产物；加上 `nuitka[onefile]` 后不到 28 MB。

## 四、发布目录内容（standalone 构建实测）

未压缩 75 MB（78,457,621 字节），60 个文件。和界面有关的部分：

- Qt 的 DLL：`qt6core`、`qt6gui`、`qt6widgets`、`qt6svg`，以及
  `qt6network`。`qt6network` 是 PySide6 的 QtGui 绑定模块自己依赖的，
  程序不联网。
- Qt 插件五个：`platforms/qwindows`、`styles/qmodernwindowsstyle`、
  `imageformats/qsvg`、`imageformats/qico`、`iconengines/qsvgicon`。
- Python 运行时：`python313.dll`、`libcrypto-3-x64.dll`（算 SHA-256 要用）、
  几个标准库扩展模块。
- 数据目录 `z8aio_gui_data/` 和 `resources/input.json`。

没有带进去的：`opengl32sw.dll`、tls 插件、QML、翻译文件、Tcl/Tk。

## 五、自检结果

把 exe 复制到本地临时目录后运行
`z8-modfusion-gui-v0.0.1-win64.exe --verify-bundle <报告路径> --stock <Z_8_031.bin 的路径>`，
11 秒完成（包含单文件的解压和一次真实的生成），退出码 0：

```text
资源: PASS (<解压目录>\z8aio_gui_data)
界面: PASS
z8cardwav: PASS
生成: PASS (2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511)
argv0: <exe 的实际路径>
out: <exe 所在目录>\out
```

各项的含义：

- 资源：清单能正常解析，补丁、六个 FENESTRA 卡文件和十一份许可文本都在。
  补丁和六个卡文件的 SHA-256 在 `scripts/build_gui_data.py` 组装数据目录时
  逐项校验；带 `--stock` 运行生成时，`run_build` 会再次校验补丁和输出包哈希。
- 界面：构造主窗口并加载 SVG 图标，不开窗口。
- z8cardwav：封包代码能导入，并且真的读到它运行时要用的 `input.json`。
- 生成：用这个 exe 把生成流程跑了一遍，输出包的 SHA-256 等于清单里的
  冻结值。自检用的临时输出目录用完即删，exe 旁边不留 `out`。

不带 `--stock` 时只做前三项，3 秒左右。编译之前先在 Windows 上用 Python
直接跑过同样的自检。

2026-12-12 重编后在干净的隔离目录里又跑一遍：Windows 临时目录里只放新
exe 和一份原厂 `Z_8_0311.bin`，运行同样的命令，退出码 0，资源、界面、
z8cardwav、生成四项都是 PASS，生成的输出包 SHA-256 仍等于冻结值
`2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`。
隔离目录里没有留下 `out`，验收完整个目录删除。最终修复波重编后的产物
（`83f883c1…`）重复同样的隔离自检，结果相同：退出码 0，四项全 PASS，
输出包 SHA-256 等于冻结值，隔离目录删除。

## 六、界面核对

在 Windows 上用 Python 构造主窗口的十个状态（浅色和深色各有空状态、
已选文件、生成中、完成、失败）以及帮助窗口，不显示窗口，直接存成图片，
和批准的演示稿逐项对比。核对中发现并修掉的问题：

- 所有文字都是 13 磅。样式表里的全局字号规则会盖掉逐个控件设置的
  字体，改成把字号写进样式表。
- 第一步下面多了一截空白。默认的页面栈按最高的一页定高度，换成跟着
  当前页定高度。
- 哈希行最后一个字符被裁掉，卡片里的按钮被拉到整行宽。
- 帮助窗口的滚动条是系统默认的浅色，表格第一列太窄。

整分支的独立评审（glm-5.4 high）又找出四个严重问题和九个重要问题，都已
修复并各有测试：生成期间关窗口会让进程挂在后台，校验期间关窗口会让 Qt
中止进程；编译后的程序可以被环境变量指到别的清单和补丁；生成期间
「重新选择固件」没有锁住；另外九项是状态行切主题后的颜色、校验失败后
残留的选中文件、自检没有真读 `input.json`、FENESTRA 复制中途失败留半截
文件夹、窗口被拉回屏幕中央、结果页接受拖放和多个文件没有提示、缺
LGPLv3 正文、原厂固件放在 `out` 里会被连着删掉、后台线程对象泄漏。
第二轮独立评审（glm-5.4 high）发现的四参数自检启动异常未落盘、多文件拖放
报错后状态残留、文件夹提示文案、`DropZone.layout` 覆盖基类方法、死代码
以及文档与注释偏差也已全部修复并补充回归测试。

2026-12-12 帮助窗口改版的核对：在 Windows 上用 Python 以真实 `windows`
平台构造 `HelpWindow`（860x620）和 `LicenseDialog`（700x520），不调用
`show()`，手动刷新布局后 `widget.grab()` 存图，浅色和深色各五张（四个
导航页加一张 fenestra-z8 多文档许可弹窗），共 10 张，存于
`/tmp/opencode/help-screens/`。核对方式是几何断言加像素统计：四页和许可
正文都没有横向滚动条；折行标签的高度不小于排版需要的高度；功能列表 30 项
分六组、竖向可滚动；分类筛选胶囊折成两行、不出内容区；步骤徽章 24x24；
「上游无 LICENSE」虚线框按文字大小排到 146x30；许可弹窗四个文档胶囊排成
一行、正文约两万字符、等宽字体 Cascadia Mono 9.5 磅（行高 15 像素）、
正文只在竖向滚动；卡片圆角、导航栏底色、警示框底色都按样式表渲染；浅深
两套配色的正文、次要、提示、链接、代码、警示文字对比度都大于等于 4.8:1；
浅色与深色截图的平均亮度差大于 100。执行核对的会话读不了图片（模型不支持
图片输入），以上结论来自对截图的像素统计和对界面的几何断言，截图保留作
人工复核证据。鼠标悬停样式在无桌面的截图流程里模拟不了（悬停状态需要
真实鼠标事件），外链按钮下划线用的样式表 `text-decoration` 属性本身用
探针验证过会渲染。悬停效果与浅深色实际观感随真实桌面双击交互核验一起
待用户人工确认。

2026-12-12 最终修复波的核对：整分支评审发现两个 QDialog 的回车默认按钮
会被搜索框回车误触发，以及许可弹窗在 520x380 最小尺寸下裁切。修复后用
同样的真实平台流程重取截图并加最小尺寸几何断言：`HelpWindow` 收到
740x520，`LicenseDialog` 收到 700x520 和 520x380 两种尺寸，许可弹窗带上
「没有找到匹配的关键词」状态。隐藏控件的 resizeEvent 会被 Qt 挂起，截图
脚本在构造后手动全树重排（invalidate 后自顶向下 activate，再补发
LayoutRequest）。结果：520x380 下布局最小宽 411 像素，四个文档胶囊经
FlowLayout 折成两行且不出内容区，状态提示折行后高度足够、右边不越界；
700x520 下胶囊单行；740x520 下四页都没有横向滚动条。浅深两色全过，截图
更新为 740x520 的 `help-{light,dark}-features.png`、700x520 与 520x380
两种的 `license-{light,dark}-fenestra*.png`（共 6 张，含新增的
`-min520` 后缀文件）。

## 七、已知限制

- 程序没有数字签名。第一次运行会出现「Windows 已保护你的电脑」，
  点「更多信息」，再点「仍要运行」。
- 单文件每次启动都把内容解压到 `%TEMP%\onefile_*`，约 3 秒。
- Windows 的 offscreen 平台没有字体数据库，「哈希行不被裁切」这项
  只有截图证据，没有自动化测试。
- 编译进 exe 的程序不读环境变量 `Z8AIO_GUI_DATA`，只认内嵌的数据目录。
  这个环境变量只在用源码运行时有效，是给测试和开发用的。

## 八、人工验收

维护者已在 Windows 上完成双击验证（被测产物 `556b201a…`）；两轮独立评审及余下
次要项修复后重编的最终产物 `140d1596…` 保持相同的界面布局，并再次通过全部自动化
测试与四项 `--verify-bundle --stock` 自检。
验收过程中提出的界面调整均已落实并重编：右上角两个按钮统一为 40 像素见方
的图标按钮，帮助按钮换成带外圈的问号矢量图；固件生成期间去掉空白占位并同步
刷新布局，窗口高度紧贴进度条与当前步骤文字；「重新选择固件」在生成期间
隐藏，生成结束后以和「生成并校验」一致的主按钮样式显示。

2026-12-12 帮助窗口改版重编后的产物（`7d516852…`）通过全部自动化测试
（WSL 32 项、Windows 85 项加 1 项跳过，跳过项是 offscreen 平台无字体
数据库的已知跳过）和四项 `--verify-bundle --stock` 隔离自检。帮助窗口
改版后的真实桌面双击交互核验待用户人工确认。

整分支评审最终修复波重编后的产物（`83f883c1…`）再次通过全部自动化测试
（WSL 32 项数据与控制器测试加 93 项界面测试，Windows 92 项加 1 项已知
跳过）和四项 `--verify-bundle --stock` 隔离自检。界面回归以真实 Windows
字体在最小尺寸上重核过几何，没有裁切。真实桌面双击交互核验仍待用户
人工确认。