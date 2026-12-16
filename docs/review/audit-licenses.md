# 许可证、外部资源与软件供应链审计报告（I 组）

目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（main，109 个提交，基准提交 `0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`）
审计时间：2026-12-15（报告落盘于 2026-12-16）
审计组：I 组（许可证、外部资源和软件供应链审计，安全审计工程师角色）
审计范围：项目自身许可证与分发义务。全部子模块的原始许可证文件。原厂固件内容与 Nikon 商标。PySide6、Qt、Nuitka、Python 运行时。FFmpeg 构建配置与声明。字体和图标。配套工具资源。下载来源与哈希固定。`build/gui-data/` 的 16 份许可文本。

本组不是法律认定方。报告里凡是涉及「是否侵权」「条款是否适用」的判断，只写事实和证据，不下法律结论。证据不足的地方写「证据不足」。

## 一、结论

本次审计没有发现 P0 和 P1 问题。许可证与供应链方面共 17 个问题：P2 5 个，P3 8 个，P4 4 个。

最重要的五个结论如下。

1. 项目根目录的 `LICENSE` 不是 FSF 的 AGPL-3.0 原文，是一份混入 GPLv2、GPLv3 措辞的改写文本，其中至少一句的意思与原文相反。这份文件随源码、命令行套件和 EXE 三种形式分发（AUDIT-I-01）。
2. 预编译补丁带有两段由 Microsoft YaHei（`msyh.ttc`）字形轮廓转换而来的中文字体数据，共 3,603 个字形，占补丁 data 记录字节的 35.9%。项目的许可清单和文档没有提到这项内容（AUDIT-I-03）。
3. 15 个优化模型文件和 `LUT-to-NP3.html` 在上游没有许可授予的情况下随 EXE 和套件分发。模型文件里还有 Z8 C 3.11 原厂固件的连续字节段，最长一段 3,131 字节（AUDIT-I-02、AUDIT-I-05）。
4. EXE 带有 Python 运行时、OpenSSL 3、zstandard 以及 Qt 内置的 PCRE2 和 FreeType，随 EXE 分发的 16 份许可文本里没有这些组件的许可证和版权声明（AUDIT-I-04）。
5. 命令行套件不带 fenestra-z8、NikonFirmwarePatch 和 spaf 的许可文本，而套件携带的补丁里有这三个组件的机器码。EXE 带了其中大部分，两种分发形式不一致（AUDIT-I-06）。

已经核对并且没有问题的部分：FFmpeg 的许可类型与构建配置（实际运行 configure 得到 `LGPL version 2.1 or later`，没有 GPL、nonfree、version3 组件）、FFmpeg 源码包、uv.lock 的 11 个包、三份字体、F-LUT 压缩包、两个 HTML 工具、15 个模型和预编译补丁都按 SHA-256 固定。Sarasa Gothic 和 Octicons 的许可文本与上游逐字节一致（Cascadia Mono 的上游原文没有取到）。`build/gui-data/licenses` 的 16 份文件与仓库源文件逐字节相同。EXE 和套件里没有 Nikon 的商标图形、机型图片或原厂固件文件。`msyh.ttc` 本身没有进入分发包。

## 二、结论表

「义务是否满足」一栏的取值：满足、部分、不满足、不适用。「部分」表示主要义务已满足但有缺口，缺口写在最后一栏并指向问题条目。

| 组件 | 来源 | 许可证 | 本项目的使用方式 | 随 EXE 分发的文本 | 义务是否满足 | 缺口 |
|---|---|---|---|---|---|---|
| 项目自有代码（`src/z8aio`、`src/z8aio_gui`、`scripts`、`tests`） | GoldJohnKing | 声明为 AGPL-3.0-or-later | 源码分发，Nuitka 编译进 EXE | `LICENSE` | 部分 | 随附的 LICENSE 是改写文本，源码指引不具体，界面没有版权与无担保声明（AUDIT-I-01、I-07、I-08、I-16） |
| 预编译补丁中的 fenestra-z8 r32 片段 | YCX81/fenestra-z8 `c027a6b`（上游 WonderLantern/Fenestra） | CC BY-NC-SA 4.0，加商业摄影例外 | 调用上游构建器生成底座，差分写入补丁 | `fenestra-LICENSE`、`fenestra-LICENSE-Z8.md`、`fenestra-EXCEPTIONS.md`、`fenestra-NOTICE` | EXE 部分满足，套件不满足 | 套件不带这四份文件，AGPL 声明与 NC 条款的适用范围没有说明（AUDIT-I-06、I-07） |
| 预编译补丁中的 NikonFirmwarePatch v0.5.1 片段 | XinmiaoZhao/NikonFirmwarePatch `25fefa1` | GPL-3.0-only | 经底座带入补丁 | `GPL-3.0.txt`、`nfp-NOTICE.md` | EXE 部分满足，套件不满足 | 套件不带许可证，帮助窗口只链接仓库主页（AUDIT-I-06、I-08） |
| 预编译补丁中的 z8-card-wav v0.1.1 固件单元 | PIPA12344/z8-card-wav `2e3fdeb`，部分文件源自 s3lemming/z9-firmware-patch | GPL-3.0-only，继承文件 GPL-3.0-or-later | 运行上游构建器收取写入集 | `z8-card-wav-LICENSE`、`z8-card-wav-NOTICE` | 部分 | EXE 不带 `z8cardwav/NOTICE`（AUDIT-I-14） |
| 预编译补丁中的 spaf v36-lite | South-Bridge/z8-single-point-subject-detection `f1f6ac9` | GPL-3.0（README 没写 only 或 or-later） | 收取上游 `data/` 写入补丁 | `GPL-3.0.txt`（共享文本） | 部分 | EXE 不带 spaf 的 NOTICE，arena 含上游声明的 Z9 5.30 片段，文档没有披露（AUDIT-I-13、I-14） |
| 预编译补丁中的中文字体数据 CJK_EXT_1、CJK_EXT_2 | Microsoft YaHei（Windows 的 `msyh.ttc`），经 fenestra-z8 的 `build_cjk_hif.py` 转换 | 没有记录的再分发依据 | 底座构建第 3 阶段生成，随补丁分发 | 无 | 不满足 | 没有披露，没有授权依据（AUDIT-I-03） |
| 对焦优化模型（15 个文件） | YCX81/expeed7-models `ba7270a`（CAL 文件由 RdWing 提交） | 无许可授予 | 作为独立文件内嵌 | 无（帮助窗口标「上游无 LICENSE」） | 不满足 | 无授权，文件含原厂固件字节（AUDIT-I-02） |
| z8cardwav Python 代码 | 同 z8-card-wav | GPL-3.0-only | 原样复制，编译进 EXE，源码进套件 | `z8-card-wav-LICENSE`、`z8-card-wav-NOTICE` | 满足 | 无 |
| NikonFirmwarePatch-v0.5.1-F-LUT.zip | 上游 Release v0.5.1 资产 | GPL-3.0-only | 原样内嵌，哈希与上游 SHA256SUMS.txt 一致 | 压缩包内自带 LICENSE、NOTICE.md，另有 `GPL-3.0.txt`、`nfp-NOTICE.md` | 满足 | 无 |
| Nikon-Slot-Manager.html | YCX81/nikon-slot-manager `c4753af` | MIT，内含 6 个第三方 MIT 组件的声明 | 原样内嵌 | `nikon-slot-manager-LICENSE`、HTML 内嵌第三方声明 | 满足 | 无 |
| LUT-to-NP3.html | YCX81/lut-to-np3 `1c9efdc` | 无许可授予（同一作者在另一个仓库把它列为 MIT 项目） | 原样内嵌 | 无 | 不满足 | 无许可声明（AUDIT-I-05） |
| 色彩图鉴（Chroma Atlas） | 第三方在线服务，trycloudflare 临时域名 | 不适用 | 只内嵌网址 | 无 | 不适用 | 没有标注第三方与照片上传（AUDIT-I-11） |
| Qt 6.12.1、PySide6-Essentials 6.12.1 | PyPI wheel，uv.lock 固定哈希 | METADATA 写 `LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only` | Qt 动态库随 onefile 负载分发 | `LGPL-3.0.txt`、`GPL-3.0.txt`，帮助窗口有源码链接 | 部分 | 缺 Qt 内置第三方组件的声明，源码链接不是具体版本地址（AUDIT-I-04、I-08） |
| Nuitka 4.4.2 运行库与 onefile 引导程序 | PyPI sdist，uv.lock 固定哈希 | AGPLv3 加 Nuitka Runtime Library Exception，引导程序里的 zstandard 是 BSD-3-Clause | 静态链接进 EXE | 无 | 部分 | 例外条款不要求署名，zstandard 的声明缺失，构建期下载 depends.exe 不校验哈希（AUDIT-I-04、I-12） |
| Python 3.13.9 运行时、OpenSSL 3 | uv 管理的 CPython，python.org 构建捆绑 | PSF-2.0，Apache-2.0 | DLL 随 EXE 分发 | 无 | 不满足 | 没有许可证与版权声明（AUDIT-I-04） |
| FFmpeg 9.0.2 精简构建 | ffmpeg.org 源码包，LLVM-MinGW 20261202 | LGPL-2.1-or-later | 独立 `ffmpeg.exe`，子进程调用 | `LGPL-2.1.txt`、`FFmpeg-NOTICE.md` | 部分 | 源码提供方式不落入 LGPL-2.1 第 6 节的四种方式，NOTICE 与实际配置有出入（AUDIT-I-09、I-10） |
| Sarasa UI SC Regular、Bold（1.0.44） | be5invis/Sarasa-Gothic v1.0.44 | OFL-1.1 | 内嵌数据文件 | `Sarasa-OFL-1.1.txt` | 满足 | 无 |
| Cascadia Mono Regular（2407.024） | microsoft/cascadia-code v2407.24 | OFL-1.1 | 内嵌数据文件 | `CascadiaMono-OFL-1.1.txt` | 满足 | 上游 OFL 原文没有取到，未做逐字节比对（AUDIT-I-17） |
| `github.svg`、`help.svg` | Primer Octicons | MIT | EXE 界面资源 | `Octicons-MIT.txt` | 满足 | `github.svg` 是旧版图形，没有记录版本（AUDIT-I-17） |
| `app.ico` | 本项目生成 | 随项目 | EXE 图标 | 不适用 | 不适用 | 无 |
| z8-qemu、z8-qemu-ycx81、nikon-fw-key-tool | GoldJohnKing、YCX81、mkx173 | GPL-2.0-or-later、GPL-2.0、GPL-3.0 | 只在开发侧使用 | 无 | 不适用 | 不随套件或 EXE 分发 |

## 三、问题索引

| 编号 | 严重程度 | 摘要 | 验证状态 |
|---|---|---|---|
| AUDIT-I-01 | P2 | 根目录 LICENSE 不是 AGPL-3.0 原文，是混入 GPLv2、GPLv3 措辞的改写文本 | 已验证 |
| AUDIT-I-02 | P2 | 15 个模型文件无许可授予即分发，且含 Z8 C 3.11 原厂固件字节段 | 已验证（法律定性证据不足） |
| AUDIT-I-03 | P2 | 预编译补丁带有 3,603 个由 Microsoft YaHei 轮廓转换来的字形，没有披露 | 已验证（法律定性证据不足） |
| AUDIT-I-04 | P2 | EXE 里的 Python、OpenSSL、zstandard、Qt 内置第三方组件没有随附许可文本 | 部分验证 |
| AUDIT-I-05 | P2 | LUT-to-NP3.html 在上游无许可声明的情况下内嵌分发 | 已验证（法律定性证据不足） |
| AUDIT-I-06 | P3 | 命令行套件不带 fenestra-z8、NikonFirmwarePatch、spaf 的许可文本 | 已验证 |
| AUDIT-I-07 | P3 | AGPL 声明与内嵌的 NC 材料、专有字体数据范围不一致，补丁本身没有许可声明 | 已验证 |
| AUDIT-I-08 | P3 | 对应源码指引不具体，字体、工具链等构建输入不在仓库且没有下载地址，GUI 构建的 Python 未固定 | 已验证 |
| AUDIT-I-09 | P3 | FFmpeg-NOTICE.md 与实际构建配置有四处出入，`webm` 是无效的解复用器名 | 已验证 |
| AUDIT-I-10 | P3 | FFmpeg 源码的提供方式不满足 LGPL-2.1 第 6 节列出的四种方式 | 已验证（法律定性不下结论） |
| AUDIT-I-11 | P3 | Chroma Atlas 外链没有标注第三方服务和照片上传，域名是临时域名 | 已验证 |
| AUDIT-I-12 | P3 | 构建期 Nuitka 下载 depends.exe 不校验哈希，工具链校验不含链接期库，msyh.ttc 无来源地址 | 部分验证 |
| AUDIT-I-13 | P3 | spaf 的 arena 含上游声明的 Z9 5.30 固件片段，泄漏检查范围不覆盖，文档未披露 | 部分验证 |
| AUDIT-I-14 | P4 | EXE 不带 spaf 的 NOTICE 和 z8cardwav/NOTICE | 已验证 |
| AUDIT-I-15 | P4 | 已知漏洞跟踪：FFmpeg 9.0.2 有公开 CVE 记录，未穷举 | 部分验证 |
| AUDIT-I-16 | P4 | GUI 没有版权声明、无担保声明和再分发说明 | 已验证 |
| AUDIT-I-17 | P4 | 文档与资产的小问题：AGPL 版本写法、Octicons 版本、Cascadia 内嵌许可描述 | 已验证 |

## 四、逐项证据

### 4.1 项目自身的许可证和分发义务

事实如下。

- 根目录 `LICENSE` 的标题是「GNU AFFERO GENERAL PUBLIC LICENSE Version 3, 19 November 2007」，末尾的样板声明写「either version 3 of the License, or (at your option) any later version」，版权行是「Copyright (C) 2026 GoldJohnKing」。所以项目的许可声明是 AGPL-3.0-or-later。
- README 的写法是「本项目自有代码采用 AGPL-3.0 许可证」，没有写 or-later。`pyproject.toml` 没有 license 字段。源码文件没有逐文件的许可证头（AGPL 不强制要求）。
- `LICENSE` 的正文不是 FSF 的原文，差异见 AUDIT-I-01。这份文件同时出现在三个地方：源码仓库根目录、命令行套件根目录（`_build_kit_inner` 复制）、EXE 的数据目录（`LICENSE_SOURCES` 第一项，帮助窗口把它标为「AGPL-3.0」）。
- AGPLv3 第 13 节（网络交互）不触发。GUI 是本机桌面程序，源码里没有网络调用，只有 `QDesktopServices.openUrl` 把网址交给系统浏览器。
- AGPLv3 第 6 节（目标码分发）要求随目标码提供对应源码，或者在目标码旁边给出「clear directions」指向对应源码。EXE 和套件里的指引只有仓库主页 `https://github.com/GoldJohnKing/z8-modfusion`（main 分支），见 AUDIT-I-08。
- AGPLv3 第 0 节定义的「Appropriate Legal Notices」要求界面显示版权声明、无担保声明和查看许可证的方式。GUI 只做到了最后一项，见 AUDIT-I-16。作者分发自己的作品不受许可证义务约束，这一项主要影响再分发修改版的下游。
- README、`docs/release-assets.md`、套件 README 对许可的说法一致，都写 AGPL-3.0，与 LICENSE 的 or-later 声明只有写法上的差别。

### 4.2 子模块逐一核对

#### fenestra-z8（YCX81，`c027a6b`，tag v71.7-r32）

原始许可证文件有四个，本组逐条读过。

- `LICENSE`：CC BY-NC-SA 4.0 的完整法律文本，20,850 字节。
- `LICENSE-Z8.md`：说明这是 WonderLantern/Fenestra（提交 `6777484`）的改编版，改编贡献按 CC BY-NC-SA 4.0 分发。对再分发者的要求是「Retain that permission, this scope notice, and the upstream notices when redistributing this adaptation」。它写明商业摄影许可「does not grant permission to sell the covered software or modules, or provide paid flashing, activation or update services」，并写明「This is a source-available license with a NonCommercial restriction, not an OSI-approved open-source software license」。固件、密钥和原始固件分析输出不在许可授予范围内。
- `EXCEPTIONS.md`（商业摄影许可）：逐条是（1）为操作相机和制作照片、视频、音频而安装、运行、复制、修改时，放弃 NonCommercial 限制，包括有偿拍摄、雇佣、商业影视制作。（2）产出的照片、视频、音频不因使用该软件而受许可证约束，输出里不要求署名。（3）不允许出售、出租、收费提供访问、商业分发该软件、模块及其改编，不允许向第三方提供有偿安装、刷机、激活、更新服务。（4）只放弃 NonCommercial 一项，CC BY-NC-SA 的其它条款继续有效，不授予第三方固件和依赖的权利。（5）按范围使用时许可不可撤销，分享时要保留这份说明。
- `NOTICE`：署名 YCX81（2026），要求「Existing copyright and attribution notices must be retained」，声明不授予 Nikon 或 RED 的固件、商标权利，项目与 Nikon、RED 无关联。说明其中打包的 NikonFirmwarePatch 部分保持 GPL-3.0-only，QEMU 衍生部分保持 GPL-2.0-or-later。

本项目怎样使用：`src/z8aio/base.py` 以子进程方式调用 `refs/fenestra-z8/research/z8-live/from-stock-v71r7/build.py`（参数 `--variant nofenestra`），从原厂包构建 r32 底座，再在底座上叠加其它层，最后与 stock 做差分得到预编译补丁。本项目的 Python 源码没有复制 fenestra-z8 的源码。补丁的 data 记录里有 fenestra-z8 构建器生成的机器码。

当前分发方式是否被允许：非商业分发满足 NC 条款（GitHub Release 免费）。CC BY-NC-SA 第 3(a)(1) 条的署名和许可证文本，EXE 满足（四份文件都在，哈希与子模块相同，帮助窗口署名 YCX81 并写明「仅限非商业使用」），套件不满足（四份文件都不在）。第 3(a)(1)(B) 条要求说明是否修改了原作品，EXE 的功能页有「ModFusion 兼容适配」一组，但没有任何一份分发文本明确写出「本补丁是 fenestra-z8 材料的修改版」。相同方式共享条款要求改编材料按 CC BY-NC-SA 或兼容许可发布，本项目没有为补丁文件本身声明许可（AUDIT-I-07）。

#### NikonFirmwarePatch（XinmiaoZhao，`25fefa1`，v0.5.1）

- `LICENSE` 是 GPLv3 标准文本（35,149 字节，与 gnu.org 的 gpl-3.0.txt 逐字节相同）。
- 仓库里的 `NOTICE.md`（6,362 字节）就是随 EXE 分发的 `nfp-NOTICE.md`，两者哈希相同（`70bb659f…`）。F-LUT 压缩包里的 `NOTICE.md` 也是 6,362 字节。
- NOTICE 对再分发、署名、免责的要求逐条如下。（1）「The original tool source and the precompiled patch built from it are licensed under GPL-3.0-only」：预编译补丁单元按 GPL-3.0-only 分发，再分发要遵守 GPLv3。（2）「This license does not grant rights to user-supplied Nikon firmware」：不授予用户固件的权利，输出许可以其内容而定。（3）署名「Copyright (C) 2026 Xinmiao Zhao and contributors」。（4）「The F LUT is a project-generated post-production colour transform; it contains neither firmware nor camera media」，压缩包内 README 写「许可 | 本项目 GPL-3.0-only；生成源码随仓库提供」：F-LUT 再分发按 GPLv3 进行。（5）色彩报告里的图是 CC BY-SA 4.0：本项目不分发这些图。（6）「Experimental use and responsibility」：无担保、不承担责任，这段话补充 LICENSE 的免责条款。
- 本项目怎样使用：NFP v0.5.1 的单元经 fenestra-z8 底座进入补丁（`src/z8aio/harvest/nfp.py` 另外用 toolkit 做参照构建）、F-LUT 压缩包原样内嵌。
- 是否允许：NOTICE 没有禁止再分发，GPL-3.0-only 允许按 GPLv3 再分发。EXE 带 `GPL-3.0.txt` 和 `nfp-NOTICE.md`，帮助窗口署名「Xinmiao Zhao 等」并链接仓库。套件不带任何 NFP 文本。F-LUT 压缩包自带 LICENSE 和 NOTICE，哈希 `a88ecb13…` 与上游 `SHA256SUMS.txt` 的条目一致，属于原样再分发。

#### expeed7-models（YCX81，`ba7270a`）

- 仓库里没有 LICENSE 文件。`README.md`、`README.zh-CN.md`、`MANIFEST.json`、`SHA256SUMS.txt` 四个文件里都没有 license、许可、版权、copyright、permission、redistribut 这些词（grep 结果为空）。
- 上游 README 把 `e7_weights/` 下的 7 个文件称为「原厂基准权重」，`optimized_models/` 是「全系优化与新增模型权重」。CAL 文件是对优化版再做偏置校准。README 没有就「优化权重派生自原厂权重」给出任何许可说明。
- 本项目分发 `optimized_models/ipu/` 的 9 个文件和 `optimized_models/neupro_s/` 的 6 个文件，不分发 `e7_weights/`。
- 原厂字节的测量结果见 AUDIT-I-02。

#### z8-card-wav（PIPA12344，`2e3fdeb`，v0.1.1）

- `LICENSE` 和 `z8cardwav/LICENSE` 都是 GPLv3 标准文本。`NOTICE.md` 写明「整体采用 GPL-3.0-only，与继承文件中的 GPL-3.0-or-later 授权兼容」。`z8cardwav/NOTICE` 是 s3lemming 的 Z9 上游署名（GPL-3.0-or-later）。`source-manifest.json` 和 `z8cardwav/source-provenance.json` 记录逐文件来源和哈希。
- 对随套件分发源码文件的要求：保留署名和许可，保留 `z8cardwav/NOTICE`、`z8cardwav/LICENSE` 和逐文件来源声明。不要提交固件、音频素材、卡镜像。README 还写构建输出「仅供用户本地使用，不属于开源发布内容」，本项目不分发固件输出。
- 本项目怎样使用：`KIT_CARDWAV_FILES` 的 11 个文件原样复制进套件和 Nuitka 暂存目录，`verify_cardwav_vendor` 逐文件对照上游 `source-manifest.json` 核对哈希。EXE 编译了 `__init__.py`、`builder.py`、`envelope.py`、`stack.py` 四个 Python 文件并带上 `resources/input.json`。固件单元由上游构建器现场生成后进入补丁。
- 是否允许：GPLv3 允许。源码形式分发满足第 4 节（套件带全部许可文件）。EXE 是目标码形式，带 `z8-card-wav-LICENSE` 和 `z8-card-wav-NOTICE`，源码在套件和仓库里。缺口是 EXE 没有 `z8cardwav/NOTICE`（AUDIT-I-14）。

#### z8-single-point-subject-detection（South-Bridge，`f1f6ac9`，v36-lite，项目内称 spaf）

- `LICENSE` 是 GPLv3 文本（文件头多了 UTF-8 BOM）。README 只写「GPL-3.0. See LICENSE」，没有写 only 或 or-later。
- `NOTICE` 写明这是一个「unofficial, non-commercial research project」。`data/` 下的文件是互操作补丁数据，「Some of these files contain short byte sequences or code fragments derived from Nikon firmware. Whether redistribution of such fragments is permitted depends on your jurisdiction」。`data/arena_v35.bin` 是「7,600-byte arena, including a producer slice derived from Nikon Z9 5.30 firmware for interoperability」。
- 本项目怎样使用：`src/z8aio/harvest/spaf.py` 读取 `data/` 的文件，按上游 `build_v36lite.py` 的顺序写入，再由 `chain.py` 换地址、重编码分支。
- 是否允许：GPLv3 允许。EXE 的帮助窗口把 spaf 映射到共享的 `GPL-3.0.txt` 并署名 South-Bridge。spaf 的 NOTICE 没有随 EXE 或套件分发（AUDIT-I-14）。arena 在补丁中的位置和内容见 AUDIT-I-13。

#### nikon-slot-manager（YCX81，`c4753af`）

- `LICENSE` 是 MIT，版权归 YCX81（2026）。README 写明项目基于 MIT，并列出 6 个 MIT 第三方项目。完整的第三方许可文本内嵌在 `Nikon-Slot-Manager.html` 的 `#third-party-license` 区块。
- 本项目原样内嵌这个 HTML（507,419 字节，哈希 `5101b1be…`），EXE 带 `nikon-slot-manager-LICENSE`。MIT 要求的声明完整，满足。

#### lut-to-np3（YCX81，`1c9efdc`）

- 仓库只有 HTML、两个 README 和图片，没有 LICENSE 文件。README 只列出它使用的第三方 MIT 项目，没有对本项目代码的许可声明。
- 同一作者的 nikon-slot-manager README 第 61 到 63 行把 `lut-to-np3` 列在「使用了以下 MIT 许可开源项目」里。这是关于许可意图的一条证据，但不在本仓库里，见 AUDIT-I-05。

#### z8-qemu（GoldJohnKing 分支）、z8-qemu-ycx81、nikon-fw-key-tool

- `z8-qemu` 的 `NOTICE.md` 写「The overlay and tools use GPL-2.0-or-later」，`COPYING` 是 GPL-2.0。`z8-qemu-ycx81` 的 `COPYING` 是 GPL-2.0，`NOTICE.md` 是研究声明。`nikon-fw-key-tool` 的 `LICENSE` 是 GPLv3。
- 这三个子模块只在开发侧使用，不进套件和 EXE，没有分发义务。README 把 z8-qemu 写成 GPL-2.0-or-later，与 NOTICE 一致。

### 4.3 原厂固件内容和 Nikon 商标

- 预编译补丁对 Z8 C 3.11 原厂 MAIN 的 16 字节以上子串为零。本组把补丁应用到 `build/inputs/stock_main.bi` 复核：3,122 条 copy 记录共 95,034 字节，492,545 条 data 记录共 2,309,903 字节，结果 SHA-256 等于清单里的 `6a49ac51…`，补丁头的 `stock_leak_check` 是 0 段 0 字节。12 字节和 8 字节级的残留本组没有重测，引用项目文档的数字。
- 这个检查的对照物只有 Z8 C 3.11。补丁里有两类内容不在检查范围内：由 Microsoft YaHei 轮廓转换来的字体数据（AUDIT-I-03），以及上游声明含 Z9 5.30 片段的 spaf arena（AUDIT-I-13）。15 个模型文件作为独立文件分发，含原厂字节段（AUDIT-I-02）。
- `build/gui-data/` 的 43 个文件里图像只有 `github.svg` 和 `help.svg`，另有 `assets/app.ico` 经 Nuitka 作为 EXE 图标。仓库跟踪的图片文件只有 `assets/app.ico`。`app.ico` 是蓝色圆角方块加白色「Z8」（本组提取 256×256 层查看），五个尺寸 16、32、48、64、256，与 `assets/README.md` 的描述一致，没有 Nikon 标志或机型图片。被跟踪文件里没有原厂固件文件、卡镜像或 `ZF_GRAIN.BIN`。
-「Nikon」、「尼康」、「Z8」在文档和界面里都是指示兼容对象的用法（例如「Nikon Z8」、工具名「Nikon Slot Manager」、「尼康云创 .NP3」）。没有使用 Nikon 的图形商标。
- 免责声明：README 写「本项目与 Nikon 没有任何关联，也未获得 Nikon 的认可或支持。这不是官方固件」和「本项目不提供保修、官方支持或任何形式的安全承诺」。套件 README 写「这是第三方修改固件，不是 Nikon 官方产品」。EXE 的帮助窗口只有「本固件为第三方修改固件，刷写存在风险，后果由使用者自行承担」，没有写与 Nikon 无关联、不获得 Nikon 支持或保修（并入 AUDIT-I-16）。
### 4.4 PySide6、Qt 和 Nuitka

许可证类型的依据来自锁定的 wheel 本身。本组下载了 `tools-src/gui-build/uv.lock` 锁定的 `pyside6_essentials-6.12.1-cp310-abi3-win_amd64.whl`（81,906,382 字节，哈希与 uv.lock 一致）并读了它的元数据。

- `METADATA` 的 License-Expression 是「LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only」。项目选 LGPLv3，随 EXE 分发 `LGPL-3.0.txt` 和 `GPL-3.0.txt`，两份文本与 gnu.org 的原文逐字节相同（7,652 字节和 35,149 字节）。LGPLv3 第 4(a)、4(b) 条（给许可证副本、告诉用户如何查看）满足：帮助窗口有「组件与许可」页。
- wheel 的 `dist-info/licenses/` 目录里只有 `LicenseRef-Qt-Commercial.txt`，没有 LGPLv3 正文，也没有 Qt 源码树里的 `LICENSES/` 目录。所以 Qt 的许可文本和第三方声明都必须由分发者自己准备，项目准备了前一部分，没有准备后一部分。
- Qt DLL 里内置的第三方库：本组用 `strings` 检查 wheel 里的 `Qt6Core.dll` 和 `Qt6Gui.dll`，`Qt6Core.dll` 含 PCRE2 的错误信息字符串，`Qt6Gui.dll` 含 `QFreeTypeFontDatabase` 和 `FT_*` 类型名，说明两者被静态编入。wheel 自带的 SBOM（SPDX 2.3，38 个包）只列了 Qt 模块、CPython、CMake、Ninja 和 MSVC，没有列这些第三方库。完整清单本组没有枚举。
- 可替换要求。onefile 模式下，Qt 的 DLL（`qt6core`、`qt6gui`、`qt6widgets`、`qt6svg`、`qt6network`）在负载里是独立的 DLL 文件，启动时解压到 `%TEMP%\onefile_*`，由 Windows 加载器动态加载，没有静态链接进 EXE 的主程序。用户要替换 Qt 库，需要解开负载、替换 DLL、重新打包。Nuitka 没有给最终用户提供这样的工具。项目的做法是公开完整源码和构建脚本，并提供 `-Mode standalone` 目录形态，让用户用自己编译的 Qt 重新构建（`docs/release-assets.md` 第三节有这段说明）。LGPLv3 第 4(d)(1) 条针对「运行时使用用户系统里已有的库副本」，本项目随负载分发 Qt，不属于这种情况。能依据的是第 4(d)(0) 条，要求提供「Minimal Corresponding Source」（帮助窗口给了 `https://download.qt.io` 和 pyside-setup 的仓库地址，都是站点或默认分支，不是 6.12.1 的具体源码位置）和「Corresponding Application Code」（源码和构建脚本公开，满足）。EXE 里没有反逆向的条款。
- Nuitka。任务说明里写 Nuitka 是「Apache 2.0 加例外」，锁定的 4.4.2 不是这样。sdist 里的 `LICENSE.txt` 与 gnu.org 的 agpl-3.0.txt 逐字节相同，`PKG-INFO` 的 License 字段是「GNU Affero General Public License v3」。另有 `LICENSE-RUNTIME.txt`（Nuitka Runtime Library Exception 1.0）：它是 AGPLv3 第 7 节的附加许可，允许把 Nuitka 运行库与独立模块经编译过程组合后的「Target Code」「under terms of your choice」分发。例外全文没有署名要求。`NOTICE.txt` 写「Other individuals contributed to the development of Nuitka under Apache License 2.0, but this has since been relicensed under AGPLv3 and proprietary licenses」。对 EXE 的影响：Nuitka 运行库部分不需要署名。Nuitka 编译器本身是 AGPLv3，本项目不分发编译器。
- Python 运行时和 OpenSSL。`docs/analysis/gui-exe-build.md` 第四节记录的 standalone 目录里有 `python313.dll` 和 `libcrypto-3-x64.dll`。Nuitka 4.4.2 的源码里，除了安装器的许可页选项，没有任何把许可文件复制进发布目录的逻辑。所以这两项的许可文本只能来自项目，项目没有准备。
- zstandard。onefile 引导程序用它压缩负载（uv.lock 锁定 zstandard 0.26.0）。它的许可要求本组没有读原文，列为未验证。

### 4.5 FFmpeg

- 源码包。`build/ffmpeg-slim/cache/ffmpeg-9.0.2.tar.xz` 的 SHA-256 是 `8c385028…`，与 `build_ffmpeg_slim.py` 的常量、`assets/FFmpeg-NOTICE.md`、`build/ffmpeg-slim/manifest.json` 三处记录相同。构建脚本用 HTTPS 下载并校验 SHA-256 后才解压，解压用 `tarfile.extractall(filter="data")`。
- 配置。本组在本组目录 `build/audit-exp-i/ff/build` 按脚本原样的 31 个参数实际运行了 configure（退出码 0），结果：`FFMPEG_LICENSE` 是「LGPL version 2.1 or later」，`CONFIG_GPL`、`CONFIG_NONFREE`、`CONFIG_VERSION3`、`CONFIG_GPLV3`、`CONFIG_LGPLV3` 都是 0。启用解码器 45 个，与请求的 45 个相同。解析器 10 个。解复用器请求 24 个、启用 23 个（缺 `webm`）。滤镜 12 个（`aresample` 加命令行程序自动引入的 11 个）。编码器和封装器各 1 个。bsf 2 个。协议 2 个。硬件加速 0 个。本组另外静态遍历了 configure 的依赖图：这 45 个解码器等组件的依赖闭包共 110 项，没有任何一项带 gpl、version3、nonfree 或外部库依赖。FFmpeg 的 `LICENSE.md` 列出的 GPL 部分全部是视频滤镜、x86 汇编和测试工具，这个构建都没有触及。要求「credit the IJG」的三个 DCT 文件（`jfdctfst.c`、`jfdctint_template.c`、`jrevdct.c`）对应的 `CONFIG_JFDCT`、`CONFIG_JREVCT` 没有启用。
- 二进制。`build/ffmpeg-slim/win64/ffmpeg.exe` 的 SHA-256 是 `4759d609…`，与 manifest 一致。二进制里内嵌的 configuration 字符串与 manifest 的 `configure_flags` 按 token 比较相同。六个库的 license 字符串都是「LGPL version 2.1 or later」。有「 Copyright (c) %d-%d the FFmpeg developers」这一行，运行 `-version` 时会显示。有「Mingw-w64 runtime failure:」字符串，说明 mingw-w64 运行库被静态链接。
- 与 NOTICE 的一致性和 LGPL-2.1 第 6 节的分析见 AUDIT-I-09 和 AUDIT-I-10。源码没有被修改（脚本只解压、configure、make、strip）。
- 与 ffmpeg.exe 的关系是子进程调用（通过 pipe），不是链接，所以 GUI 的 AGPL 不影响 ffmpeg.exe，反过来也一样。

### 4.6 字体和图标

- 三份内嵌字体的 SHA-256 与 `scripts/build_gui_data.py` 的 `FONT_EXPECTED` 一致。`fontTools` 读到的版本串是「Version 1.0.44; ttfautohint (v1.8.4)」（Sarasa 两份）和「Version 2407.024; ttfautohint (v1.8.4)」（Cascadia Mono），与文档声称的上游版本 1.0.44 和 v2407.24 相符。字体的 `fsType` 是 0（允许安装式嵌入）。
- Sarasa UI SC：name 表的版权字符串与 `LICENSE-Sarasa-OFL-1.1.txt` 的第一行相同。name 表没有许可描述字段（ID 13、ID 14 为空）。`LICENSE-Sarasa-OFL-1.1.txt` 与 `be5invis/Sarasa-Gothic` 标签 v1.0.44 的 `LICENSE` 逐字节相同（4,702 字节）。保留字体名「Source」来自 Source Han 部分，字体没有改动，不触发第 3 条。
- Cascadia Mono：name 表版权是「© 2021 Microsoft Corporation. All Rights Reserved.」。许可描述（ID 13）同时含两段话，开头是「Microsoft supplied font. You may use this font to create, display, and print content as permitted by the license terms ... Any other use is prohibited.」，随后是「The following license, based on the SIL Open Font license (https://scripts.sil.org/OFL), applies to this font. Additional license terms may be found on the GitHub repository for this font」，许可地址字段是 `https://scripts.sil.org/OFL`。保留字体名是「Cascadia Code」，内嵌字体的主名是「Cascadia Mono」，字体没有改动。`LICENSE-CascadiaMono-OFL-1.1.txt` 开头是「Copyright (c) 2019 - Present, Microsoft Corporation, with Reserved Font Name Cascadia Code.」。上游标签 v2407.24 路径和 main 分支路径的 `OFL.txt` 本组都没有取到（HTTP 404），逐字节比对列为未验证。
- OFL 的五条要求逐条：（1）不单独售卖字体，满足。（2）每份副本带版权声明和许可证，靠随附的两份 OFL 文本和帮助窗口满足，Sarasa 字体本身的元数据不含许可文本。（3）不使用保留字体名，满足。（4）不用作者名宣传修改版，不适用。（5）字体保持在 OFL 下，满足，README 和帮助窗口都写明字体是 OFL。
- `msyh.ttc`。它只在 `src/z8aio/base.py` 第 29 行作为底座构建输入出现（`DEFAULT_FONT = Path("/mnt/c/Windows/Fonts/msyh.ttc")`），`BASELINE.md` 记录了它的大小 19,704,352 字节和 SHA-256 `d79c55e6…`（本组核对一致）。GUI 的 `theme.py` 第 150 到 151 行只把「Microsoft YaHei UI」、「Microsoft YaHei」列为运行时回退字体名。`build/gui-data/` 和被跟踪文件里没有 `msyh.ttc`。它没有随 EXE 分发。由它派生的数据进入了预编译补丁，见 AUDIT-I-03。
- `app.ico`：五个 PNG 层，尺寸 16、32、48、64、256，内容是蓝色圆角方块加白色「Z8」，由本项目生成。
- `github.svg`：单个路径，路径数据与 primer/octicons 当前 main 分支的 `mark-github-16.svg` 不同，是旧版图形。`help.svg`：单个路径，与当前 `question-16.svg` 的路径数据完全相同。`LICENSE-Octicons-MIT.txt`（「Copyright (c) 2026 GitHub Inc.」）与 primer/octicons main 分支的 `LICENSE` 逐字节相同。GitHub 标志是 GitHub 的商标，项目只把它用作链接到本项目仓库的按钮，`assets/README.md` 有说明。
### 4.7 配套工具资源

- `Nikon-Slot-Manager.html`（MIT）：本组扫描的结果是没有外部 URL 字符串、没有 `fetch`、`XMLHttpRequest`、`WebSocket`、`sendBeacon`，没有外部 `<script src>` 和 `<link href>`。HTML 内嵌 `#third-party-license` 区块，列出 6 个第三方 MIT 组件的完整许可文本（TOMIKAWA Sotaro 2025、ahonn 2026、Jan Lohse 2026、João Almeida 2017、Yahia 2024、Derby contributors 2026）。原样内嵌符合 MIT。
- `LUT-to-NP3.html`：没有网络调用，没有外部 script 或 link。文中的 38 个 URL 字符串是预设来源的说明链接和嵌入 JPEG 的 XMP 命名空间（`http://ns.adobe.com/xap/1.0/`）。HTML 内嵌了第三方 MIT 组件的声明（「MIT-only built-in film presets (39 looks). See #third-party-license for full MIT notices」），但它自身的代码没有许可声明（AUDIT-I-05）。
- `NikonFirmwarePatch-v0.5.1-F-LUT.zip`：1,586,899 字节，哈希 `a88ecb13…`，与上游 Release 的 `SHA256SUMS.txt` 条目一致，是原样再分发。压缩包里有 `LICENSE`（GPLv3，35,149 字节）、`NOTICE.md`（6,362 字节）、`README.md`（写明「许可 | 本项目 GPL-3.0-only；生成源码随仓库提供」）、`RWG_Log3G10_F_v1_65.cube`（7,415,148 字节）和两个 JSON。上游 NOTICE 写明 F LUT 按 GPL-3.0-only 许可，再分发被允许。
- 色彩图鉴（Chroma Atlas）：见 AUDIT-I-11。

### 4.8 供应链

| 输入 | 取得方式 | 是否按哈希固定 | 本组核对 |
|---|---|---|---|
| FFmpeg 9.0.2 源码包 | `build_ffmpeg_slim.py` 用 HTTPS 下载 | 是，SHA-256 `8c385028…` | 核对一致 |
| LLVM-MinGW 20261202 工具链 | 手动放到 `tools/mingw-w64`，没有下载地址 | 只校验 9 个关键文件，压缩包哈希只记录不验证 | 链接期库不在清单里（AUDIT-I-12） |
| PySide6-Essentials、shiboken6 6.12.1，Nuitka 4.4.2，zstandard 0.26.0 等 11 个包 | `uv sync --locked` | 是，uv.lock 的每个 wheel 和 sdist 都有哈希 | 本组下载了其中 4 个，哈希与 uv.lock 一致 |
| Sarasa 两份字体、Cascadia Mono | 手动放入 `build/inputs/fonts/`，只有一句提示文字 | 是，`FONT_EXPECTED` | 核对一致 |
| F-LUT 压缩包 | GitHub Release v0.5.1，有 URL | 是，大小和 SHA-256 | 与上游清单一致 |
| NFP v0.5.1 toolkit | GitHub Release v0.5.1 | toolkit 压缩包的哈希只写在 `BASELINE.md` 的叙述里，底座产物由哈希 `4fea9a02…` 固定 | 未单独核对 toolkit 压缩包 |
| 两个 HTML 工具 | git 子模块 | 是，大小和 SHA-256 | 核对一致 |
| 15 个模型 | git 子模块 | 是，`pcnnp.py`、`qdata.py` 的哈希表 | 核对一致 |
| `msyh.ttc` | Windows 系统字体 | 是，`BASELINE.md` 记录哈希 | 核对一致，没有来源地址 |
| GUI 构建用的 Python | uv 自动选择 | 否，只要求 `>=3.12` | 文档记录实际为 3.13.9（AUDIT-I-08） |
| MSVC、uv、Nuitka 的 `depends.exe` | 本机或构建时下载 | 否 | 见 AUDIT-I-12 |

- 运行时下载：GUI 源码里没有下载代码。EXE 的内嵌工具都先从数据目录同步到 `%LOCALAPPDATA%\Z8ModFusion\tools\` 再打开。
- 构建脚本阻止了 Nuitka 下载 MinGW（先检查 MSVC，找不到就终止）。Nuitka 在 Windows 上还必须使用 Dependency Walker，这一项没有被阻止或固定（AUDIT-I-12）。
- 已知安全问题见 AUDIT-I-15。

### 4.9 `build/gui-data/` 的 16 份许可文本

本组对每一份计算了 SHA-256，与 `LICENSE_SOURCES` 指向的仓库文件比较，全部逐字节相同。`build_gui_data.py` 的 `--prepare-stage` 也会做同样的比较。

| 暂存名 | 来源路径 | 字节数 | 与仓库源文件 | 与权威文本比对 |
|---|---|---|---|---|
| `LICENSE` | `LICENSE` | 29,431 | 相同 | 不是 AGPLv3 原文（AUDIT-I-01） |
| `z8-card-wav-LICENSE` | `refs/z8-card-wav/LICENSE` | 35,149 | 相同 | 与 gnu.org GPLv3 逐字节相同 |
| `z8-card-wav-NOTICE` | `refs/z8-card-wav/NOTICE.md` | 2,181 | 相同 | 上游文件，未改动 |
| `fenestra-LICENSE` | `refs/fenestra-z8/LICENSE` | 20,850 | 相同 | 与 creativecommons.org 的 legalcode.txt 逐字节相同 |
| `fenestra-LICENSE-Z8.md` | `refs/fenestra-z8/LICENSE-Z8.md` | 2,146 | 相同 | 上游文件 |
| `fenestra-EXCEPTIONS.md` | `refs/fenestra-z8/EXCEPTIONS.md` | 2,464 | 相同 | 上游文件 |
| `fenestra-NOTICE` | `refs/fenestra-z8/NOTICE` | 2,000 | 相同 | 上游文件 |
| `nfp-NOTICE.md` | `refs/NikonFirmwarePatch/NOTICE.md` | 6,362 | 相同 | 上游文件 |
| `LGPL-3.0.txt` | `assets/LICENSE-LGPL-3.0.txt` | 7,652 | 相同 | 与 gnu.org 逐字节相同 |
| `GPL-3.0.txt` | `assets/LICENSE-GPL-3.0.txt` | 35,149 | 相同 | 与 gnu.org 逐字节相同 |
| `Octicons-MIT.txt` | `assets/LICENSE-Octicons-MIT.txt` | 1,068 | 相同 | 与 primer/octicons main 逐字节相同 |
| `Sarasa-OFL-1.1.txt` | `assets/LICENSE-Sarasa-OFL-1.1.txt` | 4,702 | 相同 | 与上游标签 v1.0.44 逐字节相同 |
| `CascadiaMono-OFL-1.1.txt` | `assets/LICENSE-CascadiaMono-OFL-1.1.txt` | 4,489 | 相同 | 上游原文未取到，未验证 |
| `nikon-slot-manager-LICENSE` | `refs/nikon-slot-manager/LICENSE` | 1,062 | 相同 | 上游文件 |
| `FFmpeg-NOTICE.md` | `assets/FFmpeg-NOTICE.md` | 1,700 | 相同 | 与实际配置有出入（AUDIT-I-09） |
| `LGPL-2.1.txt` | `assets/LICENSE-LGPL-2.1.txt` | 26,517 | 相同 | 与 FFmpeg 源码树的 `COPYING.LGPLv2.1` 逐字节相同，与 gnu.org 当前版本只差 FSF 地址行和行尾，正文相同 |

- 没有截断的节选：15 份文本是完整文件或完整许可证。`LICENSE` 虽然完整成文，但内容不是原文。
- 该有而没有的文本：Python 的 PSF 许可、OpenSSL 的 Apache-2.0、zstandard 的许可、Qt 内置第三方组件的声明（AUDIT-I-04）、spaf 的 NOTICE、`z8cardwav/NOTICE`（AUDIT-I-14）。
- 不该随 EXE 分发的文件：`build/gui-data/` 的 43 个文件都在白名单内（清单 1、补丁 1、组合表 1、模型说明 1、模型 15、配套工具 3、字体 3、许可文本 16、图标 2）。没有原厂固件文件、卡镜像、`msyh.ttc`、对比图或 `FENESTRA` 卡文件。`ffmpeg.exe` 不在这个目录里，由 Nuitka 参数 `--include-data-files` 从 `build/ffmpeg-slim/win64/` 直接加入。

## 五、问题条目

### AUDIT-I-01 根目录 LICENSE 不是 AGPL-3.0 原文

- 严重程度：P2
- 所属模块：许可证（项目自身 LICENSE）
- 受影响文件：`LICENSE`、`src/z8aio/release.py`（套件复制 LICENSE，README.txt 写「见 LICENSE」）、`src/z8aio_gui/__init__.py`（`LICENSE_SOURCES` 第一项）、`src/z8aio_gui/help_window.py`（组件表把它标为「AGPL-3.0」）、`build/gui-data/licenses/LICENSE`
- 受影响提交：7c66746（LICENSE 最后修改，早于基准提交，审计范围内没有改动）、目标提交 `bb910332` 仍按现状分发
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：根目录 `LICENSE` 不是 FSF 的 AGPL-3.0 原文。它比权威文本少 5,092 字节，前言缺 3 段，第 0 到 11 节和第 13、14、17 节都有改动。部分措辞来自 GPLv2 或 GPLv3，至少一句的意思与原文相反。这份文件随源码仓库、命令行套件和 EXE 三种形式分发。
- 独立核验过程：从 gnu.org 下载 `agpl-3.0.txt`（34,523 字节）和 `gpl-3.0.txt`，与项目 `LICENSE`（29,431 字节）逐行比较（`build/audit-exp-i/exp_i9c_license_agpl.py`）。完整差异保存为 `docs/review/audit-evidence/license-agpl-diff.i.txt`（489 行）。
- 实际代码或机器指令证据：项目文本 466 个非空行里，336 行（72.1%）能在权威 AGPLv3 里逐行找到，130 行（27.9%）在 AGPLv3 和 GPLv3 里都找不到。权威文本 544 个非空行里，208 行不在项目文本中。具体例子有六个。（1）第 6 节 Installation Information 的定义，原文是「The information must suffice to ensure that the continued functioning of the modified object code is in no case prevented or interfered with solely because modification has been made.」，项目文本是「...to ensure that the continued functioning of modified or unmodified versions of the work is prohibited solely because modifications have been made.」。（2）第 7 节 a) 项写「terms of sections 7 and 8 of this License」，AGPLv3 原文是 sections 15 and 16，「7 and 8」是 GPL-2.0 第 7 节的措辞。（3）第 2 节「Sublicensing is not allowed; section 10 makes it unnecessary」整段缺失。（4）第 11 节关于在网络服务器提供源码的段落、第 13 节第一段「This Corresponding Source shall include the Corresponding Source for any work covered by version 3 of the GNU General Public License that is incorporated pursuant to the following paragraph」被换成了 GPLv3 的段落。（5）第 6 节 User Product 的定义有重复和错接，「(3) anything designed or sold for incorporation into a dwelling」出现了两次。（6）样板声明里有拼写重复「that it it will be useful」。
- 根本原因：`LICENSE` 不是从 gnu.org 复制的原文，是凭记忆重写的文本。
- 触发条件：任何人读取随程序分发的许可证文本，或者依赖它判断权利义务。
- 实际影响：接收者拿到的许可证副本不是文件里声明引用的那一份（声明写的是「GNU Affero General Public License as published by the Free Software Foundation」）。AGPLv3 文件自身写明「changing it is not allowed」。按改写文本和按原文执行，在专利条款、网络源码、安装信息等处的义务不一样。项目的真实许可意图只能从 README 和文件末尾的声明推断。这个问题不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。`tests/` 里没有任何检查 `LICENSE` 内容或哈希的测试（`tests/test_gui_app.py` 用占位文本）。
- 修复建议：用 gnu.org 的 `agpl-3.0.txt` 原文替换根目录 `LICENSE`，不改动正文。重新组装命令行套件并重建 EXE。在构建脚本或测试里固定 `LICENSE` 的 SHA-256。
- 修复后需要增加的测试：断言 `LICENSE` 的 SHA-256 等于 gnu.org 原文的 SHA-256，套件和 EXE 数据目录里的副本与根目录文件相同。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-02 15 个模型文件无许可授予即分发，且含原厂固件字节段

- 严重程度：P2
- 所属模块：外部资源（expeed7-models 模型文件）
- 受影响文件：`refs/expeed7-models`（`optimized_models/ipu/` 9 个文件，`optimized_models/neupro_s/` 6 个文件）、`src/z8aio/pcnnp.py`、`src/z8aio/qdata.py`、`src/z8aio/models.py`、`scripts/build_gui_data.py`、`src/z8aio/release.py`（`_build_kit_inner`）、`src/z8aio_gui/model_catalog.py`、`build/gui-data/models/`
- 受影响提交：505be07（范围内把子模块指针从 `a42d184` 更新为 `ba7270a`）、6b58867（加入 6 个 QData 模型，模型总数变为 15 个）、模型随套件和 EXE 分发的做法早于基准提交
- 涉及固件版本及 Build ID：05.01.p1，基础补丁 0x97D1176C，默认组合 0xF9CAEA98
- 涉及固件地址：模型作为独立文件分发，不在基础补丁内。合成 MAIN 中的写入位置见 `BASELINE.md`（QData Animal 偏移 `0x1CAF7E0`，Vehicle 偏移 `0x1BB0E30`）
- 问题描述：套件和 EXE 分发 15 个 expeed7-models 优化模型文件，合计 18,821,194 字节。上游仓库没有任何许可证声明。模型文件里含有 Z8 C 3.11 原厂固件的连续字节段，QData 模型的前 64 字节文件头与原厂固件完全相同。项目文档已经把这件事列为发布前待办（`docs/release-assets.md` 第四节第 6 项），目标提交下的分发物仍然带有这些文件。
- 独立核验过程：在上游的 `README.md`、`README.zh-CN.md`、`MANIFEST.json`、`SHA256SUMS.txt` 里检索 license、许可、版权、copyright、permission、redistribut，结果为空。用项目自己的 16 字节 gram 索引（`z8aio.release._gram_index`）把每个模型文件当作一条 data 记录对照 `build/inputs/stock_main.bi`。再把模型与上游 `e7_weights/` 里的原厂权重按位置对齐比较（`build/audit-exp-i/exp_i2_models.py`，输出 `exp_i2.out`）。
- 实际代码或机器指令证据：`PCNNP700.BIN` 有 76,551 个 16 字节窗口命中，覆盖 156,819 字节（12.05%），5,899 段，最长 1,437 字节。`PCNNP744_V4.BIN` 覆盖 103,490 字节（6.70%），最长 3,130 字节。`QDATA_ANI_V2.BIN` 覆盖 116,839 字节（10.79%），最长 1,830 字节。上游 `e7_weights` 的 7 个原厂权重在 `stock_main.bi` 中整体存在，例如 `pcnnp_700_people.bin` 在偏移 32,309,248。对齐比较：IPU 模型在偏移 +112 或 +176 时有 26.1% 到 39.2% 的字节与原厂权重相同。QData 模型长度相同、偏移 0，有 47.1% 到 48.7% 的字节相同（含共同的零填充区），前 48 字节全部相同。模型文件里没有 Nikon、EXPEED 之类的可打印字符串。
- 根本原因：上游没有许可证。「原厂内容零泄漏」的复制指令机制只作用于预编译补丁，模型作为独立文件分发，不经过这个机制。
- 触发条件：分发套件 zip、EXE，或者 Release 上的单独模型文件。
- 实际影响：没有许可授予意味着权利人默认保留所有权利，再分发这些文件缺少授权。文件里还有原厂固件字节。本组不做法律认定，是否构成侵权证据不足。最坏合理情形是权利人提出异议，仓库和 Release 被要求下架，用户无法取得工具和源码。这个问题不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。测试只校验模型哈希等于期望值。
- 修复建议：发布前取得 YCX81 与 RdWing 的书面许可，并在 Release 说明和帮助窗口里记录许可来源。拿不到许可时，从套件和 EXE 里移除模型文件，只保留原厂模型选项。文档里如实写出模型文件含原厂固件字节段。
- 修复后需要增加的测试：在 `build_gui_data.py` 和 `build_kit` 里增加一个显式开关，模型许可未确认时构建失败。增加一个测试，报告每个模型文件中 16 字节以上原厂子串的段数和字节数。
- 验证状态：已验证（事实部分），许可定性证据不足
- 结论置信度：事实高，不下法律结论

### AUDIT-I-03 预编译补丁带有由 Microsoft YaHei 轮廓转换来的字形数据，没有披露

- 严重程度：P2
- 所属模块：外部资源（字体，底座构建输入）
- 受影响文件：`src/z8aio/base.py`（第 29 行 `DEFAULT_FONT = Path("/mnt/c/Windows/Fonts/msyh.ttc")`）、`refs/fenestra-z8/research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/work/font-zh/build_cjk_hif.py`、`BASELINE.md`（第 52、66、70 行）、`docs/release-assets.md`（没有对应条目）、`build/aio/Z_8_AIO_0501p1.patch`、`build/gui-data/Z_8_AIO_0501p1.patch`
- 受影响提交：d9396bc（范围内把 fenestra-z8 指针更新到 r32 `c027a6b`）、64e1881（`base.py` 最后修改）
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）、05.01.p1 基础补丁 0x97D1176C，默认组合 0xF9CAEA98
- 涉及固件地址：VA `0x408C6000`（文件偏移 `0x766000`），长 569,095 字节。VA `0x40B8A000`（文件偏移 `0xA2A000`），长 483,182 字节
- 问题描述：预编译补丁 `Z_8_AIO_0501p1.patch` 携带两段补充中文字体数据。底座构建的第 3 阶段（FontCJK-ZhUI）用 fenestra-z8 的 `build_cjk_hif.py` 读取 Windows 的 Microsoft YaHei（`msyh.ttc`）的 TrueType 字形轮廓，转换成固件的原生字体格式（hif）。这是矢量轮廓数据的格式转换，不是光栅化。补丁以 data 记录携带其中 828,629 字节，占补丁全部 data 记录字节的 35.9%。项目的许可清单和发布说明没有提到这项内容，也没有给出这个字体的再分发依据。
- 独立核验过程：把补丁应用到 `stock_main.bi`，比较两个窗口与主审计组构建目录 `build/base-r32/stage3/fonts/` 里的 `cjk_ext_1.hif`、`cjk_ext_2.hif`。再在本组目录 `build/audit-exp-i/fonts/` 用同一个上游脚本加 `/mnt/c/Windows/Fonts/msyh.ttc` 重新生成，比较哈希（`build/audit-exp-i/exp_i6a_font_in_patch.py`，输出 `exp_i6a.out`）。
- 实际代码或机器指令证据：`target[0x766000:+569095]` 与 `cjk_ext_1.hif` 相同，`target[0xA2A000:+483182]` 与 `cjk_ext_2.hif` 相同。stock 在这两个窗口全零。补丁在这两个窗口的记录是 data 447,652 加 380,977 字节，copy 8,764 加 7,264 字节。`build/aio/main.main` 带有相同数据。`build/gui-data/` 里的补丁与 `build/aio/` 的补丁逐字节相同。`msyh.ttc` 大小 19,704,352 字节，SHA-256 `d79c55e6…`，与 `BASELINE.md` 的记录一致。重新生成的两份 hif 与构建目录里的逐字节相同（SHA-256 `efca043d…`、`d3f624c6…`），脚本输出 `total_new_glyphs = 3603`。`build_cjk_hif.py` 的文件头写明「Uses Microsoft YaHei Regular (msyh.ttc, 2048 UPM ...) least-squares fitted against Nikon Z8 stock Font[2]」，`TtfSource` 类是「Pure-Python TrueType (.ttf / .ttc) simple-outline & composite-decomposing reader」。
- 根本原因：为了逐字节复现上游 r32 底座的哈希，项目把 `msyh.ttc` 固定为构建输入，这个输入产生的数据进入了分发物。许可清单按组件的源码仓库来列，没有按分发物里实际带着的数据来源来列。
- 触发条件：分发套件、EXE，或者 Release 上的补丁文件。
- 实际影响：分发物里带有从 Microsoft 专有字体派生的字形轮廓数据。Microsoft 随 Windows 提供的字体的许可条款，本次审计没有取得原文，是否存在许可问题证据不足，本组不下侵权结论。可以确定的是：这项内容没有披露，没有记录的授权依据。上游构建器支持改用 Noto Sans CJK（OFL），项目为了复现哈希没有用它。最坏合理情形是需要换字体重建底座、重新冻结并重新验证，或者补丁被要求撤回。这个问题不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。`tests/test_base.py` 只要求字体文件哈希等于 `msyh.ttc`。
- 修复建议：两条路。(a) 用 Noto Sans CJK 重建底座并重新冻结，底座哈希会变，冻结验证要重做。(b) 短期在 `docs/release-assets.md`、帮助窗口和 Release 说明里如实披露补丁含 Microsoft YaHei 派生字形数据，把许可问题列入人工确认清单并记录决定。
- 修复后需要增加的测试：增加一个测试，列出补丁 data 记录中来自各外部输入的字节区间和来源（字体、spaf arena、card-wav 单元等），来源清单变化时测试失败。
- 验证状态：已验证（数据流），许可定性证据不足
- 结论置信度：事实高，不下法律结论

### AUDIT-I-04 EXE 里的运行时组件没有随附许可文本

- 严重程度：P2
- 所属模块：供应链与随 EXE 分发的许可文本（运行时组件）
- 受影响文件：`src/z8aio_gui/__init__.py`（`LICENSE_SOURCES`）、`assets/`（没有 Python、OpenSSL、zstandard、Qt 第三方组件的许可文本）、`scripts/build_gui_exe.ps1`、`src/z8aio_gui/help_window.py`（`COMPONENTS` 表）、`docs/release-assets.md`
- 受影响提交：8b46831（`LICENSE_SOURCES` 和构建脚本在范围内的最后修改）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：Nuitka 单文件 EXE 里除了 PySide6 和 Qt，还带有 Python 运行时（`python313.dll`）、OpenSSL 3（`libcrypto-3-x64.dll`）、onefile 引导程序里的 zstandard，以及 Qt DLL 内置的 PCRE2 和 FreeType。这些组件的许可证（PSF-2.0、Apache-2.0、BSD-3-Clause、FTL）要求二进制再分发时保留版权声明和许可证文本。随 EXE 分发的 16 份文本里没有这些内容，帮助窗口的组件表也没有列出这些组件。
- 独立核验过程：读 `docs/analysis/gui-exe-build.md` 第四节的发布目录清单。下载 uv.lock 锁定的 PySide6-Essentials 6.12.1 wheel 和 Nuitka 4.4.2 sdist（哈希与 uv.lock 一致），检查 wheel 的许可目录、`METADATA` 和 SBOM。用 `strings` 在 `Qt6Core.dll`、`Qt6Gui.dll` 里找第三方库标识。在 Nuitka 4.4.2 源码里检索把许可文件复制进发布目录的代码（`build/audit-exp-i/exp_i10a_download_locked.py`、`exp_i10b_sbom.py`）。
- 实际代码或机器指令证据：`gui-exe-build.md` 第四节写「Python 运行时：`python313.dll`、`libcrypto-3-x64.dll`（算 SHA-256 要用）」。PySide6 wheel 的 `dist-info/licenses/` 只有 `LicenseRef-Qt-Commercial.txt`，`METADATA` 的 License-Expression 是「LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only」，wheel 里没有 LGPLv3 正文，也没有 Qt 的 `LICENSES/` 目录。`Qt6Core.dll` 含 PCRE2 的错误信息字符串，`Qt6Gui.dll` 含 `QFreeTypeFontDatabase` 和 `FT_*` 类型名。Nuitka 4.4.2 源码里与 LICENSE 有关的代码只有安装器的许可页选项（`nuitka/options/OptionParsing.py` 第 2431、2611 行）和 `nuitka/installer/backends/NsisBackend.py`）。`LICENSE_SOURCES` 的 16 项里没有 PSF、Apache-2.0、BSD-3 的文本。
- 根本原因：许可清单按「有源码仓库的上游组件」建立，没有按「EXE 负载里实际有哪些二进制」建立。
- 触发条件：分发 EXE。
- 实际影响：Apache-2.0 第 4 节要求随二进制分发给接收者一份许可证副本并保留全部声明。PSF 许可要求在 Python 的衍生版本里保留许可协议和版权声明。BSD-3-Clause 和 FTL 要求在二进制分发中复制版权声明和免责声明。这些形式义务目前没有满足。实际风险低，修复成本低。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。`scripts/build_gui_data.py` 只检查 16 个文件存在。
- 修复建议：向 `LICENSE_SOURCES` 增加 Python 的 PSF 许可、OpenSSL 的 Apache-2.0 文本、zstandard 的许可文本、Qt 内置第三方组件的声明清单（从 Qt 源码的 `qtbase/LICENSES` 等目录汇总）。在帮助窗口组件表里列出 Python、OpenSSL、zstandard、Qt 第三方组件和 Nuitka（AGPLv3 加 Nuitka Runtime Library Exception）。
- 修复后需要增加的测试：对 standalone 构建目录里的每个 DLL 和 EXE 做清单比对，负载里的第三方二进制都必须在许可清单里有对应条目。
- 验证状态：部分验证。工作区没有实际构建出的 EXE（没有 `build/gui/`），Python 和 OpenSSL 两个 DLL 的存在依据是项目文档记录的 standalone 目录清单。Qt DLL 内置第三方库的完整清单没有枚举，只确认了 PCRE2 和 FreeType。zstandard 的许可原文没有读。
- 结论置信度：中

### AUDIT-I-05 LUT-to-NP3.html 在上游无许可声明的情况下内嵌分发

- 严重程度：P2
- 所属模块：配套工具（LUT → NP3）
- 受影响文件：`src/z8aio_gui/companion_tools.py`（`lut_to_np3` 条目）、`refs/lut-to-np3`（`1c9efdc`）、`build/gui-data/tools/LUT-to-NP3.html`、`src/z8aio_gui/help_window.py`（组件表标注「上游无 LICENSE」）、`docs/release-assets.md`
- 受影响提交：9b0f31f（新增配套工具子模块和目录）、69aef66（`companion_tools.py` 最后修改）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：EXE 内嵌 `LUT-to-NP3.html`（11,938,038 字节）并随程序分发。上游仓库 YCX81/lut-to-np3 没有 LICENSE 文件，两个 README 只列出它使用的第三方 MIT 项目，没有对本项目代码的许可声明。帮助窗口显示「上游无 LICENSE」，`docs/release-assets.md` 写明风险，分发继续进行。
- 独立核验过程：用 `git ls-files` 列出上游文件。在两个 README 里检索许可字样。读同一作者的 nikon-slot-manager README。扫描 HTML 的网络调用和外部资源（`build/audit-exp-i/exp_i7_assets_tools.py`，输出 `exp_i7.out`）。
- 实际代码或机器指令证据：上游仓库只有 `LUT-to-NP3.html`、`README.md`、`README.zh-CN.md` 和二十余张图片。`README.zh-CN.md` 第 74 行是「本项目使用并遵守以下 MIT 许可开源项目」，描述的是第三方。`nikon-slot-manager/README.zh-CN.md` 第 61 到 63 行把 `lut-to-np3` 列在「本项目基于 MIT License 开源，并使用了以下 MIT 许可开源项目」之下。HTML 没有 `fetch`、`XMLHttpRequest`、`WebSocket`，没有外部 script 或 link。
- 根本原因：上游没有许可文件。本项目按「无许可嵌入」处理，把决定留到发布前。
- 触发条件：分发 EXE。
- 实际影响：在没有明示许可的情况下再分发他人的作品。同一作者在另一个仓库把它称为 MIT 项目，这是关于许可意图的一条证据，但不构成本仓库里的许可声明。是否侵权证据不足。最坏合理情形是权利人提出异议，EXE 需要重新构建并撤回旧版本。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。构建只校验 HTML 的大小和哈希。
- 修复建议：请上游补充 LICENSE 或出具书面许可并归档到 `docs/`。拿不到时移除内嵌，改为链接上游的 GitHub Pages 在线版。
- 修复后需要增加的测试：与 AUDIT-I-02 相同的构建开关。
- 验证状态：已验证（事实），许可定性证据不足
- 结论置信度：事实高，不下法律结论
### AUDIT-I-06 命令行套件不带 fenestra-z8、NikonFirmwarePatch、spaf 的许可文本

- 严重程度：P3
- 所属模块：许可证（命令行套件）
- 受影响文件：`src/z8aio/release.py`（`KIT_SRC_MODULES`、`KIT_CARDWAV_FILES`，第 2108 到 2131 行、`_kit_readme`，第 2133 到 2193 行、`_build_kit_inner`，第 2257 到 2350 行）、`scripts/build_release_kit.py`、`docs/release-assets.md` 第二节
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：05.01.p1 基础补丁 0x97D1176C
- 涉及固件地址：不适用（关系到整个补丁）
- 问题描述：命令行套件 `z8-modfusion-kit-v1.1.0.zip` 携带预编译补丁。补丁的 data 记录是 fenestra-z8（CC BY-NC-SA 4.0）、NikonFirmwarePatch（GPL-3.0-only）、z8-card-wav（GPL-3.0-only，含 GPL-3.0-or-later 文件）、spaf（GPL-3.0）和本项目自有代码的机器码。套件只带本项目的 `LICENSE` 和 z8-card-wav 的 11 个文件（其中 4 个是许可文件），不带 fenestra-z8 的 `LICENSE`、`LICENSE-Z8.md`、`EXCEPTIONS.md`、`NOTICE`，也不带 NikonFirmwarePatch 的 `LICENSE` 与 `NOTICE.md`、spaf 的 `LICENSE` 与 `NOTICE`。套件的 `README.txt` 只说明了 card-wav 的许可。EXE 带了其中大部分文本，两种分发形式不一致。
- 独立核验过程：读 `release.py` 里套件的文件清单和 README 模板，与 EXE 的 `LICENSE_SOURCES`（16 项）对照。
- 实际代码或机器指令证据：`_build_kit_inner` 的 `copies` 列表是 `scripts/release_firmware.py`、8 个 `z8aio` 模块、`KIT_CARDWAV_FILES` 的 11 个文件、`release-manifest.json`、`model-combinations.json`、本项目的 `LICENSE`、`docs/release-user-guide.md`、15 个模型。`README.txt` 里关于许可的只有两句：「本项目自有代码采用 AGPL-3.0 许可证（见 LICENSE）」和「封包代码来自 z8-card-wav v0.1.1（GPL-3.0-only，...）」。`LICENSE_SOURCES` 的第 4 到 8 项（fenestra 四份文件和 `nfp-NOTICE.md`）以及第 10 项 `GPL-3.0.txt` 都不在套件里。
- 根本原因：套件的文件清单是 2026-12-11 按 r17 时期的组件列的。之后换了 r31、r32 底座，EXE 的许可清单跟着扩充，套件的清单没有改。
- 触发条件：分发套件 zip。
- 实际影响：对套件的接收者，CC BY-NC-SA 4.0 第 3(a)(1) 条要求的署名和许可证文本没有提供，GPLv3 第 4、6 节要求的许可证副本和声明对 NikonFirmwarePatch、spaf 的片段也没有提供。套件 `README.txt` 还写着「补丁不携带原厂固件内容」，没有写补丁里各项内容的来源和许可。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。没有测试检查套件里的许可文件清单。
- 修复建议：让套件复用 `LICENSE_SOURCES` 里与补丁相关的条目（fenestra 四份、`nfp-NOTICE.md`、`GPL-3.0.txt`，再加上 spaf 的 `LICENSE` 和 `NOTICE`）。在 `README.txt` 里写明补丁各片段的来源和许可。
- 修复后需要增加的测试：组装套件后断言许可文件集合等于期望集合。
- 验证状态：已验证（代码阅读）。套件 zip 没有组装，产物没有检查。
- 结论置信度：高

### AUDIT-I-07 许可声明的范围与分发内容不一致

- 严重程度：P3
- 所属模块：许可证（分发声明）
- 受影响文件：`README.md`（「发布方式与许可证」和「致谢」两节）、`LICENSE`（样板声明）、`src/z8aio/release.py`（`_kit_readme`）、`src/z8aio_gui/help_window.py`（`COMPONENTS`）、`docs/release-assets.md` 第三节
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：05.01.p1（基础 0x97D1176C，默认组合 0xF9CAEA98）
- 涉及固件地址：不适用
- 问题描述：三处陈述互不一致。（1）EXE 和套件被声明为 AGPL-3.0，AGPL 允许商业再分发。内嵌的补丁却含 CC BY-NC-SA 4.0 的材料（禁止商业再分发）和由 Microsoft YaHei 派生的数据。（2）没有任何地方为补丁文件 `Z_8_AIO_0501p1.patch` 本身声明许可，README 的 AGPL 只覆盖「自有代码」。（3）README 的致谢把 fenestra-z8 的成果称为「开源成果」，把全部上游统称「开源社区项目」，而 fenestra-z8 的 `LICENSE-Z8.md` 写明它是「a source-available license with a NonCommercial restriction, not an OSI-approved open-source software license」。
- 独立核验过程：读 README、LICENSE、fenestra-z8 的四份许可文件、`docs/release-assets.md`。对照 AGPLv3 第 5(c) 节和 aggregate 的定义。
- 实际代码或机器指令证据：README 写「本项目自有代码采用 AGPL-3.0 许可证...各子模块保留原许可证，包括 fenestra-z8 的 CC BY-NC-SA 4.0...」。`docs/release-assets.md` 写「补丁内 GPL 与 CC BY-NC-SA 片段共存于同一文件...严格意义上两者无法同时满足于「同一组合作品」的定性」，项目已经把这个定性问题列为人工确认项。EXE 帮助窗口的 fenestra 条目写「仅限非商业使用」，但 `LICENSE` 文件和套件 `README.txt` 里没有任何提示说明 AGPL 声明不覆盖内嵌的第三方数据。
- 根本原因：许可声明按「代码仓库」组织，没有为「二进制分发物及其内嵌数据」写一份覆盖全部内容的 NOTICE。
- 触发条件：下游再分发 EXE、套件或补丁，尤其是商业再分发。
- 实际影响：声明与内容不符。下游如果按 AGPL 声明商业再分发整个 EXE，就会同时再分发受 NC 条款限制的材料。CC BY-NC-SA 的相同方式共享条款和 GPL-3.0-only 在同一个二进制里怎样共存，项目已经列为人工确认项，本组只指出义务上的缺口，不下法律结论。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用（文档）。
- 修复建议：新增一份覆盖分发物的 NOTICE，随套件和 EXE 分发，逐项写明：本项目自有代码 AGPL-3.0-or-later。补丁中的 fenestra 片段及其改编是 CC BY-NC-SA 4.0，署名 YCX81，说明本项目做了修改。NikonFirmwarePatch、spaf、z8-card-wav 的片段是 GPL-3.0-only 或 GPL-3.0-or-later。字体数据的来源。模型文件的情况。并明确写出「EXE 与套件是多个独立作品的汇总，AGPL 声明不覆盖这些第三方内容，商业再分发受 NC 条款限制」。README 里的「开源」改成准确的说法。
- 修复后需要增加的测试：不需要自动化测试，列入发布前人工确认清单。
- 验证状态：已验证（文档阅读），法律定性不下结论
- 结论置信度：事实高

### AUDIT-I-08 对应源码的指引不具体，构建输入不在仓库里

- 严重程度：P3
- 所属模块：供应链与文档（对应源码指引、构建输入）
- 受影响文件：`src/z8aio_gui/__init__.py`（`REPO_URL`）、`src/z8aio_gui/help_window.py`（`QT_SOURCE_URL`、`PYSIDE_SOURCE_URL`、FFmpeg 的源码链接）、`src/z8aio/release.py`（`_kit_readme` 里的仓库地址）、`scripts/build_gui_data.py`（`FONT_HINTS`）、`scripts/build_ffmpeg_slim.py`（`TOOLCHAIN_REL`，没有下载地址）、`tools-src/gui-build/pyproject.toml`（`requires-python = ">=3.12"`）、`.python-version`（3.12，对仓库外的暂存目录不生效）
- 受影响提交：8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：三件事。（1）EXE 和套件里指向源码的链接只有仓库主页 `https://github.com/GoldJohnKing/z8-modfusion`（main 分支），没有提交号或标签。EXE 不记录自己的源码提交和子模块提交。（2）构建输入不在仓库里：三份字体（gitignored）、F-LUT 压缩包、NFP toolkit、`msyh.ttc`、LLVM-MinGW 工具链。字体只有一句提示文字，没有下载 URL。工具链只有版本名和哈希，没有下载 URL。Qt 的源码链接是 `https://download.qt.io`（站点根目录），PySide6 的链接是 pyside-setup 的默认分支，都不是 6.12.1 的具体位置。（3）GUI 构建用的 Python 解释器没有固定：`pyproject.toml` 只写 `>=3.12`，暂存目录在 `%TEMP%` 下读不到仓库的 `.python-version`，`docs/analysis/gui-exe-build.md` 记录实际用的是 CPython 3.13.9。
- 独立核验过程：读上述文件里的常量。读 `docs/analysis/gui-exe-build.md` 的构建环境表和第二节。
- 实际代码或机器指令证据：`QT_SOURCE_URL = "https://download.qt.io"`、`PYSIDE_SOURCE_URL = "https://code.qt.io/cgit/pyside/pyside-setup.git"`、`FONT_HINTS` 是「请从 SarasaUiSC-TTF-1.0.44.7z 提取后放入 build/inputs/fonts」。`build_ffmpeg_slim.py` 的报错信息是「安装 {TOOLCHAIN_RELEASE} 到 {TOOLCHAIN_REL}」，没有地址。`gui-exe-build.md` 的「Python | uv 管理的 CPython 3.13.9」与 `pyproject.toml` 的「>=3.12」不是同一个约束。
- 根本原因：构建脚本按「本机已经准备好这些文件」的前提编写。
- 触发条件：第三方要从源码重建 EXE 或补丁，或者要确认某个 EXE 对应哪一份源码。
- 实际影响：AGPLv3 第 6(d) 节要求在目标码旁边给出指向对应源码的清楚指引，并保证源码可用。指向 main 分支的链接在仓库继续提交之后就不再对应这份二进制。重建者找不到字体和工具链的官方下载位置。Python 版本不同时，EXE 内嵌的运行时不同。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：构建时把提交号、子模块提交表、Python 版本写进一个随 EXE 和套件分发的 `SOURCE.json`。帮助窗口和套件 README 链接到固定的发布标签。为字体和工具链写明下载 URL 与哈希。在 `tools-src/gui-build` 放 `.python-version` 固定 3.13.9。Qt 和 PySide6 的链接改成具体版本的地址。
- 修复后需要增加的测试：`build_gui_data.py` 校验 `SOURCE.json` 存在，并且里面的提交号等于当前 `HEAD`。
- 验证状态：已验证（代码阅读）
- 结论置信度：高

### AUDIT-I-09 FFmpeg-NOTICE.md 与实际构建配置有出入

- 严重程度：P3
- 所属模块：构建与文档（FFmpeg NOTICE 与实际配置）
- 受影响文件：`assets/FFmpeg-NOTICE.md`、`scripts/build_ffmpeg_slim.py`（`DEMUXERS`、`DECODERS`、`PARSERS`、`CONFIGURE_FLAGS`）、`build/ffmpeg-slim/manifest.json`、`docs/release-assets.md`
- 受影响提交：69aef66（构建脚本新增）、6e04df1（NOTICE 新增）、8b46831（两者最后修改）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：NOTICE 的许可类型、源码地址与哈希、工具链、configure 参数都与实际构建一致，有四处出入。（1）`DEMUXERS` 里的 `webm` 在 FFmpeg 9.0.2 的 configure 里不是组件名，`--enable-demuxer` 的这一项被静默忽略，WebM 实际由 matroska 解复用器处理。（2）NOTICE 只写了 aresample 滤镜。ffmpeg 命令行程序会自动再启用 11 个滤镜（aformat、anull、atrim、crop、format、hflip、null、rotate、transpose、trim、vflip），脚本还显式启用了 2 个 bitstream 滤镜（null、aac_adtstoasc），这些 NOTICE 都没有列。（3）NOTICE 的解码器清单没有写 mp1、mp2。（4）NOTICE 没有提到静态链接进 `ffmpeg.exe` 的 mingw-w64 运行库。
- 独立核验过程：在本组目录 `build/audit-exp-i/ff/build` 按脚本原样的 31 个参数实际运行 configure，读 `config.h` 和 `config_components.h`（`exp_i3b_configure_run.sh`，输出 `exp_i3b.out`）。静态遍历 configure 的依赖图（`exp_i3a_configure_deps.py`，输出 `exp_i3a.out`）。从 `ffmpeg.exe` 提取内嵌的 configuration 字符串与 manifest 比较（`exp_i1b_ffmpeg_arena.py`）。
- 实际代码或机器指令证据：`FFMPEG_LICENSE` 是「LGPL version 2.1 or later」。`CONFIG_GPL`、`CONFIG_NONFREE`、`CONFIG_VERSION3` 都是 0。启用解码器 45 个，与请求的 45 个相同。请求解复用器 24 个，启用 23 个，缺 `webm`。滤镜 12 个。二进制内嵌的 configuration 与 manifest 的 `configure_flags` 按 token 比较相同。二进制里有「Mingw-w64 runtime failure:」字符串。
- 根本原因：NOTICE 是按脚本常量手写的，没有从 configure 的实际输出生成。
- 触发条件：读者按 NOTICE 理解构建内容。
- 实际影响：功能上没有问题，WebM 文件可以由 matroska 解复用器处理。NOTICE 作为许可文档，与实际的组件清单有出入。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。manifest 的 `signature` 只保证脚本参数不变，不验证实际启用的组件集合。
- 修复建议：构建时保存 configure 的输出或 `config_components.h`，用它生成 NOTICE 的组件清单。从 `DEMUXERS` 里删掉 `webm`，或者在 NOTICE 里说明。
- 修复后需要增加的测试：构建后断言 `config_components.h` 里启用的解码器集合等于 `DECODERS`。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-10 FFmpeg 源码的提供方式不满足 LGPL-2.1 第 6 节列出的方式

- 严重程度：P3
- 所属模块：许可证（FFmpeg 源码提供方式）
- 受影响文件：`assets/FFmpeg-NOTICE.md`、`src/z8aio_gui/help_window.py`（FFmpeg 条目的链接）、`docs/release-assets.md`
- 受影响提交：6e04df1、8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：`ffmpeg.exe` 是把 libavcodec 等库和 mingw-w64 运行库静态链接进一个可执行文件的形式分发的。LGPL-2.1 第 6 节要求随可执行文件给出显著声明和许可证副本（已满足：NOTICE 和 `LGPL-2.1.txt`），并且满足四种方式之一：附完整源码、三年有效的书面报价、转达上游的书面报价、或者在同一个提供地点给出同等的获取途径。项目在 NOTICE 里给了 ffmpeg.org 的源码包 URL、SHA-256、构建脚本和工具链信息。Release 页面不提供源码包，NOTICE 里没有书面报价。
- 独立核验过程：读 NOTICE 和 LGPL-2.1 第 6 节原文。项目自带的 `LGPL-2.1.txt` 与 FFmpeg 源码树的 `COPYING.LGPLv2.1` 逐字节相同。
- 实际代码或机器指令证据：NOTICE 写「FFmpeg 源码：https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz」，全文没有书面报价的字样。帮助窗口 FFmpeg 条目的两个链接指向 ffmpeg.org 和 main 分支上的构建脚本。
- 根本原因：按常见的「链接到上游源码」做法处理，没有对照第 6 节的四种方式。
- 触发条件：分发 EXE。
- 实际影响：按第 6 节的字面要求，现有做法不落入四种方式里的任何一种。链接也可能失效（ffmpeg.org 只保留一段时间的旧版本）。构建本身是可复现的（主审计组已经复现）。本组不下法律结论。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在 `FFmpeg-NOTICE.md` 里加一段书面报价（三年内有效，按成本价提供 ffmpeg-9.0.2 源码包与构建脚本），或者把源码包和构建脚本作为 Release 资产放在同一个页面。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证（文本比对），法律定性不下结论
- 结论置信度：中

### AUDIT-I-11 Chroma Atlas 外链的标注不完整

- 严重程度：P3
- 所属模块：GUI（配套工具外链）
- 受影响文件：`src/z8aio_gui/companion_tools.py`（`chroma_atlas` 条目，第 78 到 95 行）、`src/z8aio_gui/app.py`（第 1198 到 1212 行的 link 分支，第 1128 行的 `openUrl`）
- 受影响提交：9b0f31f、69aef66
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：色彩图鉴（Chroma Atlas）的地址是 `https://legend-authentication-phoenix-assess.trycloudflare.com`，一个 Cloudflare 临时隧道域名。工具卡片只有一个「在线」标签，没有说明这是第三方服务、用户上传的照片会发送到该服务器、域名是临时的。点击后直接用系统默认浏览器打开，没有确认步骤，完整 URL 只在打开失败时显示。README 写了「这个工具需要联网」。
- 独立核验过程：读 `companion_tools.py` 和 `app.py` 的 link 分支。
- 实际代码或机器指令证据：`CompanionToolSpec(key="chroma_atlas", ..., badges=(("在线", "accent"), ...), note="", url="https://legend-authentication-phoenix-assess.trycloudflare.com")`。`app.py` 第 1198 行 `if spec.kind == "link":` 之后调用第 1128 行的 `QDesktopServices.openUrl(QUrl(url))`。
- 根本原因：外链条目只定义了「在线」一个属性。
- 触发条件：用户在配套工具页点击「打开」。
- 实际影响：临时域名随时会失效。该服务不受本项目控制，内容可以变化。用户不知道照片会离开本机。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：在 `note` 字段写明「第三方在线服务，需要联网，上传的照片会发送到该服务。地址是临时域名，可能失效」。考虑打开前弹出确认并显示完整 URL。
- 修复后需要增加的测试：GUI 测试断言 link 类型的条目带有第三方和联网说明。
- 验证状态：已验证（代码阅读）
- 结论置信度：高

### AUDIT-I-12 构建期下载和固定不完整

- 严重程度：P3
- 所属模块：供应链（构建期下载与固定）
- 受影响文件：`scripts/build_gui_exe.ps1`、`scripts/build_ffmpeg_slim.py`（`TOOLCHAIN_KEY_FILES`）、`tools-src/gui-build/pyproject.toml`、`src/z8aio/base.py`（`DEFAULT_FONT`）
- 受影响提交：69aef66、8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：四处没有按哈希固定，或者没有固定。（1）Nuitka 在 Windows 上做 onefile 构建必须使用 Dependency Walker，首次构建时从 `https://dependencywalker.com/depends22_x64.zip` 下载 `depends.exe` 并在构建机上执行。Nuitka 4.4.2 的下载代码不校验内容哈希。项目脚本没有预置或固定这个文件。（2）LLVM-MinGW 工具链只校验 9 个文件，实际链接进 `ffmpeg.exe` 的 mingw-w64 CRT 库和 compiler-rt 不在清单里。（3）GUI 构建的 Python 解释器没有固定（见 AUDIT-I-08）。（4）`msyh.ttc` 有哈希，没有来源地址。
- 独立核验过程：读 `tools-src/gui-build/uv.lock`（`exp_i8_uvlock.py`）。下载锁定的 wheel 和 sdist 并比对哈希。在 Nuitka 4.4.2 的源码里读 `nuitka/freezer/DllDependenciesWin32DependsExe.py` 和 `nuitka/utils/Download.py`。
- 实际代码或机器指令证据：`getDependsExePath()` 里是 `getCachedDownload(name="dependency walker", url="https://dependencywalker.com/depends22_x64.zip", binary="depends.exe", unzip=True, flatten=True, ...)`，拒绝信息是「Nuitka does not work in '--mode=standalone' or '--mode=onefile' on Windows without dependency walker.」。`Download.py` 里 `sha256` 只出现在第 227 行 `cache_key = hashlib.sha256(url.encode("utf8")).hexdigest()`，是用来命名缓存目录的。`TOOLCHAIN_KEY_FILES` 的 9 项是 `bin/` 下的 7 个工具和 `lib/` 下的 2 个 LLVM 库，没有 `x86_64-w64-mingw32/lib` 下的 CRT 文件。
- 根本原因：构建脚本把 Nuitka 和工具链当成可信的本机环境。
- 触发条件：在 Windows 上执行 `scripts/build_gui_exe.ps1`。
- 实际影响：构建机上会执行一个没有经过哈希校验的第三方可执行文件。被篡改的 CRT 不会被发现。已经按哈希固定并经本组核对的有：FFmpeg 源码包、uv.lock 的 11 个包、三份字体、F-LUT 压缩包、两个 HTML 工具、15 个模型、预编译补丁。程序运行时没有下载行为。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：把 `depends.exe` 放进项目工具目录并按哈希校验（Nuitka 会从缓存目录读取）、`TOOLCHAIN_KEY_FILES` 增加 `crt2.o`、`libucrt.a`、`libmingwex.a`、`libclang_rt.builtins-*.a` 等链接期文件。为工具链写明下载 URL 和压缩包哈希，并在脚本里验证压缩包。
- 修复后需要增加的测试：构建前断言全部固定文件的哈希。
- 验证状态：部分验证。Nuitka 的行为来自源码阅读，没有在 Windows 上实际构建并观察下载，也没有取得构建日志确认 `depends.exe` 是否被下载过。
- 结论置信度：中

### AUDIT-I-13 spaf 的 arena 含上游声明的 Z9 5.30 固件片段，泄漏检查不覆盖，文档没有披露

- 严重程度：P3
- 所属模块：外部资源（spaf 数据来源披露）
- 受影响文件：`refs/z8-single-point-subject-detection/NOTICE`、`data/README.md`、`src/z8aio/harvest/spaf.py`、`src/z8aio/chain.py`、`src/z8aio/release.py`（`_kit_readme` 的「补丁不携带原厂固件内容」）、`release-manifest.json`（`patch.role`）、`docs/release-assets.md`
- 受影响提交：子模块在审计范围内没有变化（基准和目标都是 `f1f6ac9`）、`release.py` 最后修改 6b58867
- 涉及固件版本及 Build ID：05.01.p1 基础补丁 0x97D1176C
- 涉及固件地址：core_lite 在文件偏移 `0x8D2000`（VA `0x40A32000`），长 1,552 字节。arena 在文件偏移 `0x8D3000`（VA `0x40A33000`），长 7,600 字节
- 问题描述：项目在清单、套件 README 和文档里声明预编译补丁「不携带原厂固件内容」，依据是对 Z8 C 3.11 stock MAIN 的 16 字节窗口检查（本组复核为 0 段）。这个检查的对照物只有 Z8 C 3.11。补丁携带 spaf v36-lite 的 arena，它与上游 `arena_v35.bin` 的 7,600 字节里有 7,516 字节相同。上游 NOTICE 写明这个 arena 含「a producer slice derived from Nikon Z9 5.30 firmware for interoperability」。这部分内容不会被现有检查发现，文档也没有向用户披露。
- 独立核验过程：把补丁应用到 `stock_main.bi`，在结果里定位 `arena_v35.bin` 和 `core_lite.bin`（`exp_i1c_spaf_locate.py`，输出 `exp_i1c.out`）。读上游 NOTICE 和 `data/README.md`。读 `build_v36lite.py` 确认 lite 版也写入 arena。
- 实际代码或机器指令证据：arena 的对齐位置是 `0x8D3000`，相同字节 7,516/7,600（98.9%），最长相同段 2,110 字节。补丁在这个窗口的记录是 data 5,614 字节、copy 994 字节。stock 在这个窗口全零。core_lite 的对齐位置是 `0x8D2000`，相同 1,544/1,552（99.5%），补丁记录是 data 1,235 字节。`src/z8aio/harvest/spaf.py` 的文件头写「4) arena 放 0x84000（断言 stock 全零）」，实际合成后 arena 在 `0x8D3000`，是 `chain.py` 换窗后的位置。
- 根本原因：泄漏检查的对照物只有 Z8 C 3.11 一份固件。
- 触发条件：分发补丁。
- 实际影响：「不携带原厂固件内容」的声明对 Z8 C 3.11 成立，对 Z9 5.30 没有验证，也见不到披露。哪一段字节来自 Z9 5.30，本组无法确定（没有 Z9 固件可以对照），证据不足，不下结论。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。测试只对照 Z8 C 3.11。
- 修复建议：文档改成「对 Z8 C 3.11 原厂固件的 16 字节以上子串为零。spaf 的 arena 含上游声明的 Z9 5.30 互操作片段」。向上游确认片段的范围。在人工确认清单里加一项。
- 修复后需要增加的测试：不需要自动化测试。
- 验证状态：部分验证（arena 在补丁中已验证，Z9 来源依赖上游陈述）
- 结论置信度：中
### AUDIT-I-14 EXE 不带 spaf 的 NOTICE 和 z8cardwav/NOTICE

- 严重程度：P4
- 所属模块：随 EXE 分发的声明
- 受影响文件：`src/z8aio_gui/__init__.py`（`LICENSE_SOURCES`）、`src/z8aio_gui/help_window.py`（`COMPONENTS` 的 spaf 条目）
- 受影响提交：8b46831、6b58867
- 涉及固件版本及 Build ID：05.01.p1 基础补丁 0x97D1176C
- 涉及固件地址：不适用
- 问题描述：EXE 带了 spaf 对应的 `GPL-3.0.txt`（帮助窗口把 spaf 映射到这份共享文本），没有带 spaf 的 `NOTICE`。那份 NOTICE 含 Nikon 衍生片段的说明和上游的免责声明。EXE 也没有带 `refs/z8-card-wav/z8cardwav/NOTICE`（s3lemming 的 Z9 上游署名，GPL-3.0-or-later）和 `source-provenance.json`，而补丁里的 card-wav 固件单元改编自这些文件。套件带了 `z8cardwav/NOTICE`。
- 独立核验过程：读 `LICENSE_SOURCES` 的 16 项和帮助窗口的组件表。读 `z8-card-wav/NOTICE.md` 和 `z8cardwav/source-provenance.json`。
- 实际代码或机器指令证据：`LICENSE_SOURCES` 里 z8-card-wav 只有两项（`LICENSE`、`NOTICE.md`）。`source-provenance.json` 显示 `adapter.c`、`mark2_import.c`、`picker.c` 等 9 个固件源文件来自 s3lemming/z9-firmware-patch 的提交 `88a6f3e`，其中 5 个被修改。套件的 `KIT_CARDWAV_FILES` 含 `z8cardwav/NOTICE` 和 `z8cardwav/source-provenance.json`。
- 根本原因：EXE 的许可清单没有随套件的 vendor 文件清单同步。
- 触发条件：分发 EXE。
- 实际影响：对补丁字节的署名信息不完整。GPLv3 不强制附带 NOTICE，这是完整性上的缺口。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：`LICENSE_SOURCES` 增加这两份 NOTICE。
- 修复后需要增加的测试：断言 EXE 的许可清单包含套件 vendor 清单里的全部许可文件。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-15 已知漏洞跟踪

- 严重程度：P4
- 所属模块：供应链（已知漏洞）
- 受影响文件：`tools-src/gui-build/uv.lock`、`scripts/build_ffmpeg_slim.py`（`FFMPEG_VERSION`）
- 受影响提交：69aef66、8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：记录三点可以确认的信息。（1）锁定的 PySide6-Essentials 6.12.1（Qt 6.12.1）是 Qt 两条安全公告 CVE-2026-116337（Qt Network 的 HTTP 响应处理）和 CVE-2026-114369（Qt WebSockets 握手）的修复版本，两条公告都写「update to Qt 6.8.10, Qt 6.12.1 or later」。（2）FFmpeg 9.0.2 有标注为「through 9.0.2」的公开 CVE 记录。本组检索到的几条里，CVE-2026-133519 在 dvdvideo 解复用器，CVE-2026-125259 在 ProRes 编码器，CVE-2026-125196 在 OAPV 编码器，另两条在 PSD 和 Targa 解码器，都是这个构建没有启用的组件。本组没有穷举全部记录。（3）EXE 内嵌 Python 3.13.9，其 changelog 记录捆绑的 OpenSSL 是 3.0.18。
- 独立核验过程：联网检索 Qt 安全公告页、NVD 和 Snyk 的条目，阅读检索摘要。没有逐条阅读公告原文。
- 实际代码或机器指令证据：来源有 `https://qt.io/blog/security-issue-cve-2026-116337`、`https://qt.io/blog/security-advisory-cve-2026-114369`、`https://nvd.nist.gov/vuln/detail/CVE-2026-133519`、`https://docs.python.org/release/3.13.9/whatsnew/changelog.html`、`https://security.snyk.io/package/pip/PySide6/6.12.1`（显示没有直接漏洞）、`https://security.snyk.io/package/pip/nuitka/4.4`（显示没有直接漏洞）。
- 根本原因：不适用。
- 触发条件：不适用。
- 实际影响：本组没有确认任何一条可以被这个精简 FFmpeg 配置触发的漏洞。FFmpeg 负责解析用户提供的音视频文件，是 EXE 里处理外部输入的组件，版本需要持续跟踪。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：跟踪 FFmpeg 9.0 分支的后续版本和 Qt 的安全公告页，更新固定版本时同步更新 NOTICE。
- 修复后需要增加的测试：不需要。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-I-16 GUI 没有版权声明、无担保声明和与 Nikon 无关联的说明

- 严重程度：P4
- 所属模块：GUI（界面声明）
- 受影响文件：`src/z8aio_gui/help_window.py`、`src/z8aio_gui/app.py`
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：GUI 没有显示版权声明、无担保声明和「可以依本许可证再分发」的文字，只有查看许可证的入口。AGPLv3 第 0 节对 Appropriate Legal Notices 的定义要求这三样。帮助窗口也没有写本项目与 Nikon 没有关联、不获得 Nikon 的支持或保修（README 和套件 README 有）。
- 独立核验过程：在 `src/z8aio_gui/*.py` 里检索担保、版权、copyright、warranty、关联、认可。
- 实际代码或机器指令证据：检索这些词没有命中。帮助窗口刷机页只有「本固件为第三方修改固件，刷写存在风险，后果由使用者自行承担」。
- 根本原因：帮助窗口按功能文档设计，没有「关于」页。
- 触发条件：不适用。
- 实际影响：作者分发自己的作品不受许可证义务约束，这一项主要影响再分发修改版的下游。界面上自带这些声明，下游可以直接合规。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在帮助窗口加一个「关于」卡片，写版权行、无担保声明、许可证类型和查看方式、与 Nikon 无关联的说明。
- 修复后需要增加的测试：GUI 测试断言「关于」卡片包含这三类文字。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-17 文档与资产的小问题

- 严重程度：P4
- 所属模块：文档与资产
- 受影响文件：`README.md`、`pyproject.toml`、`assets/README.md`、`assets/github.svg`、`assets/LICENSE-CascadiaMono-OFL-1.1.txt`、`LICENSE`
- 受影响提交：8b46831、7c66746
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：（1）README 写「AGPL-3.0」，`LICENSE` 的样板声明写的是 or-later，`pyproject.toml` 没有 license 字段，建议统一写成 AGPL-3.0-or-later 并补上 SPDX 标识。（2）`assets/github.svg` 的路径数据与 primer/octicons 当前 main 分支的 `mark-github-16.svg` 不同，是旧版图形。`assets/README.md` 没有记录取自哪个版本。`help.svg` 与当前版本相同。（3）`CascadiaMono-Regular.ttf` 内嵌的许可描述同时含「Microsoft supplied font ... Any other use is prohibited」和「The following license, based on the SIL Open Font license ... applies to this font」两段话。项目随附的 `LICENSE-CascadiaMono-OFL-1.1.txt` 开头是标准的 Cascadia OFL 声明，与上游的逐字节比对没有做成（上游 `OFL.txt` 两个路径都返回 404）。（4）`LICENSE` 样板声明里的项目名用了破折号。
- 独立核验过程：读 README、`pyproject.toml`、`assets/README.md`。比对两个 SVG 的路径数据。用 `fontTools` 读 name 表。
- 实际代码或机器指令证据：见 4.6 节。
- 根本原因：不适用。
- 触发条件：不适用。
- 实际影响：不影响功能和分发义务。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：统一许可写法。在 `assets/README.md` 记录 Octicons 的版本或提交。向上游确认 Cascadia Mono 的 OFL 原文。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证（第 3 点的逐字节比对未验证）
- 结论置信度：高

## 六、实验与证据索引

本组的实验代码和输出都在 `build/audit-exp-i/` 下，不修改任何被跟踪文件。输出汇总保存为 `docs/review/audit-evidence/license-exp-i.out`，脚本汇总保存为 `docs/review/audit-evidence/license-exp-i-scripts.txt`。

| 文件 | 内容 | 用在 |
|---|---|---|
| `exp_i1_patch_spaf.py`，`exp_i1.out` | 解析补丁，统计 copy 和 data 记录，复核基础 MAIN 的哈希 | 4.3 |
| `exp_i1c_spaf_locate.py`，`exp_i1c.out` | 在合成 MAIN 里定位上游 `arena_v35.bin`、`core_lite.bin` | AUDIT-I-13 |
| `exp_i2_models.py`，`exp_i2.out` | 15 个模型文件对 Z8 C 3.11 的 16 字节窗口命中，与原厂权重的对齐比较 | AUDIT-I-02 |
| `exp_i3a_configure_deps.py`，`exp_i3a.out` | 静态遍历 FFmpeg configure 的依赖图 | 4.5 |
| `exp_i3b_configure_run.sh`，`exp_i3b.out` | 按原样参数实际运行 configure，读 `config.h`、`config_components.h` | 4.5、AUDIT-I-09 |
| `exp_i1b_ffmpeg_arena.py`，`exp_i1b.out` | 二进制内嵌 configuration 与 manifest 比较，库的 license 字符串 | 4.5 |
| `exp_i6a_font_in_patch.py`，`exp_i6a.out` | 两段字体数据在补丁中的位置和记录类型，用 `msyh.ttc` 重新生成 hif 并比对 | AUDIT-I-03 |
| `exp_i6b_fontmeta_ico.py`，`app-ico-256.png` | 字体 name 表，图标 256 层 | 4.6 |
| `exp_i7_assets_tools.py`，`exp_i7.out` | 字体哈希、图标、许可文本、F-LUT 压缩包、两个 HTML 的扫描 | 4.6、4.7、4.9 |
| `exp_i8_uvlock.py` | uv.lock 的包、哈希和来源 | 4.8 |
| `exp_i9c_license_agpl.py`，`exp_i9c.out` | 项目 LICENSE 与权威 AGPLv3、GPLv3 的逐行比较，其余许可文本的比对 | AUDIT-I-01、4.9 |
| `exp_i10a_download_locked.py`，`exp_i10a.out`，`wheels/` | 下载锁定的 wheel 和 sdist，校验哈希，解包 | 4.4、4.8 |
| `exp_i10b_sbom.py` | PySide6 wheel 的 SBOM 内容 | 4.4 |
| `upstream/` | 从 gnu.org、creativecommons.org、GitHub 取到的权威文本和 SVG | 4.9 |
| `docs/review/audit-evidence/license-agpl-diff.i.txt` | 项目 LICENSE 与 AGPLv3 原文的完整差异 | AUDIT-I-01 |
| `docs/review/audit-evidence/license-matrix.i.tsv` | 许可矩阵 | 第二节 |
| `docs/review/audit-evidence/registry.i.tsv` | 本组登记的固件地址 | AUDIT-I-03、I-13 |

`exp_i3_configure_deps.py` 是 `exp_i3a` 的第一版，查询依赖时用错了键名，得到空的依赖闭包，结论不采用，保留作记录。`exp_i9b_license_compare.py` 因路径写错中途退出，结论不采用，由 `exp_i9c` 替代。`exp_i1.out` 里按上游原始偏移 `0x84000`、`0x40000` 做的比较不是 spaf 单元的实际位置，实际位置以 `exp_i1c.out` 为准。

## 七、未验证事项

1. 实际构建出的 EXE 没有检查。工作区没有 `build/gui/`，EXE 负载的文件清单依据是 `docs/analysis/gui-exe-build.md` 记录的 standalone 目录（AUDIT-I-04）。
2. Qt DLL 内置的第三方库完整清单没有枚举，只确认了 PCRE2 和 FreeType。zstandard 的许可原文没有读。
3. Microsoft 随 Windows 提供的字体的许可条款原文没有取得。Cascadia Mono 上游的 OFL 原文没有取到。
4. Z9 5.30 固件不可得，spaf arena 里哪些字节来自 Z9 无法确定。
5. FFmpeg 9.0.2 的全部 CVE 记录没有穷举。Qt 的已知漏洞清单没有逐条核对。
6. Nuitka 在本项目的历史构建里是否实际下载过 `depends.exe`，没有构建日志证据。
7. Release 页面（标签 `v1.1.0/05.01p1`）还没有创建，页面内容没有检查。AGPLv3 第 6(d) 节的源码指引和书面报价要看页面。
8. 12 字节和 8 字节级的原厂残留本组没有重测，引用项目文档的数字。
9. 命令行套件 zip 没有组装，产物没有检查。NFP toolkit 压缩包的哈希没有单独核对。
10. Sarasa 和 Cascadia 字体的哈希与上游 Release 资产的对应关系没有核对，只核对了项目内的固定值和字体里的版本串。
11. 用户生成后的固件输出（`Z_8_AIO_0501p1.bin`）的许可状态没有评估，项目不分发它。
12. 生成固件时写入的 Nikon 原厂模型（选择「原厂」选项时）来自用户自己的原厂包，不涉及分发，没有单独评估。

## 八、跨模块依赖

- 主审计组：AUDIT-I-01 和 AUDIT-I-04 的修复需要重建 EXE 和套件。AUDIT-I-03 如果走换字体重建底座的路，底座哈希会变，`release-manifest.json`、`model-combinations.json` 和全部冻结验证都要重做。这属于发布流程的决定，请主审计组列入发布前确认。
- C 组（上游 fenestra-z8）：FontCJK-ZhUI 阶段和 `build_cjk_hif.py` 在 fenestra-z8 的 `v71r7-nofenestra/work/font-zh/` 下。spaf arena 的 Z9 来源声明在上游 NOTICE。
- D 组（模型系统）：AUDIT-I-02 的原厂字节测量可以作为 D 组模型核对的补充证据。
- E 组（构建与发布）：`build_kit` 的许可文件清单（AUDIT-I-06）、`SOURCE.json`（AUDIT-I-08）。
- F 组（GUI）：Chroma Atlas 外链（AUDIT-I-11）、帮助窗口组件表（AUDIT-I-04、I-16）、`--prepare-stage` 的白名单。
- H 组（文档）：README 的「开源」措辞（AUDIT-I-07）、AGPL 版本写法（AUDIT-I-17）。
