# Nikon Z8 ModFusion 全面代码、架构、注释与文档审查报告

审查日期：2026-12-12。
评审仓库：`https://github.com/GoldJohnKing/z8-modfusion`（本地路径 `/home/gjk/git-repos/Nikon_Z8_AIO_Firmware`）。
评审范围：`9de31778f2eb1c25269784a06e54e291f75e905f..d3744fa6eed4f5590c7d18b5ad1349d98e6a300d`（共 65 个提交，55 个变更文件，12,969 行新增，55 行删除）。
评审模型：GLM-5.4 max。
审查模式：全只读审计，不修改既有代码与仓库历史。

## 1. 审查摘要

- 审查项目：Nikon Z8 ModFusion。
- 提交范围验证：起始提交 `9de31778f2eb1c25269784a06e54e291f75e905f` 与结束提交 `d3744fa6eed4f5590c7d18b5ad1349d98e6a300d` 均存在于本地仓库，且起始提交是结束提交的祖先。当前 `HEAD` 位于 `d3744fa6eed4f5590c7d18b5ad1349d98e6a300d`，其中后 38 个提交仅存在于本地 `main` 分支，尚未推送到 `origin/main`（停留在 `e445cda3`）。
- 本次改动整体情况：本轮提交按时间线完成了三项工作。第一，实现补丁式发布工具与 CLI 套件（`src/z8aio/release.py`、`scripts/release_firmware.py`、`scripts/build_release_patch.py`、`scripts/build_release_kit.py`、`release-manifest.json`）。第二，整合 `YCX81/expeed7-models` 的五个 IPU 主体识别优化模型权重并重冻结为 `04.06.p1`（`src/z8aio/pcnnp.py`、`src/z8aio/compose.py`、`refs/expeed7-models`）。第三，开发基于 PySide6 与 Nuitka 单文件打包的 Windows 图形界面工具（`src/z8aio_gui/`、`scripts/build_gui_data.py`、`scripts/build_gui_exe.ps1`、`tools-src/gui-build/`）。
- 优化对焦模型整合结论：底层二进制整合准确可靠。五个模型文件与上游提交 `a42d184` 逐字节一致，偏移与长度同原厂 C 3.11 资源登记表完全匹配，PCNN 命令流结构完整无截断，记录头与零填充尾未受破坏，合入 `compose()` 与预编译补丁后通过全部自动化测试。主要遗留是发布侧合规与文档落地问题（GUI 帮助页遗漏署名与未上机声明），以及真机检测效果尚未在真实相机上验证。
- 独立 GUI 结论：已生成的 Windows 单文件程序 `build/gui/z8-modfusion-gui-v0.0.1-win64.exe` 在脱离仓库、无 Python/uv/MSVC 的干净 Windows 环境下实测可通过全部四项自检，能够从原厂 `Z_8_0311.bin` 生成哈希完全一致的 `Z_8_AIO_0406p1.bin`。但在打包范围控制、数据目录防过期校验、异常半成品清理、内存与执行效率、输入大文件前置校验、用户文档完整度与许可合规方面仍存在需要修复的缺陷。
- 架构与可维护性评价：核心固件合成与校验链路设计严谨，自动化测试覆盖度高；但发布工具与 GUI 之间存在若干跨文件配置重复、全局标准流劫持耦合、未清理的冗余解包与高内存占用（实测峰值 1.75 GB），以及构建脚本未复用既有模块白名单的问题。
- 发现问题统计：Critical 0 项，High 4 项，Medium 9 项，Low 5 项，Info 4 项，合计 22 项。
- 合并与发布判断：存在阻碍对外发布与合并的实质性问题（4 项 High 与多项 Medium），结论为 Request Changes。

## 2. Git 范围与变更覆盖情况

- 起始基准 Commit（不包含）：`9de31778f2eb1c25269784a06e54e291f75e905f`（2026-12-10，`docs: real-device verification complete`）。
- 结束 Commit（包含）：`d3744fa6eed4f5590c7d18b5ad1349d98e6a300d`（2026-12-12，`docs: record final exe hash after resolving remaining minor items`）。
- 工作区状态：审查开始时 `git status -uall --short` 为空，无未提交改动与未跟踪文件。`build/` 为 `.gitignore` 忽略目录，内含本地已构建的 `04.06.p1` 产物、`z8-modfusion-gui-v0.0.1-win64.exe` 以及历史 `04.06.p0` 备份；这些本地产物仅作为验证参考，未混同为 Git 提交内容。子模块 `refs/fenestra-z8`、`refs/z8-card-wav` 在 `git submodule status` 中显示为未注册状态，但工作区目录与文件完整存在；`refs/expeed7-models` 已检出并位于 `a42d18480b2ddc098610d267b046e715d3601661`。

实际审查的提交演进分为四个阶段（共 65 个提交）：

1. 补丁式发布工具与许可确立（`117f691` 到 `7c66746`，共 19 个提交）：先实现预编译 `main.main` 方案，随后重构为不含原厂内容的 copy/data 预编译补丁方案，新增 `LICENSE`（AGPL-3.0）与全套发布文档。
2. PCNNP 模型层整合与 `04.06.p1` 重冻结（`2234548` 到 `e445cda`，共 8 个提交）：新增 `refs/expeed7-models` 子模块与 `src/z8aio/pcnnp.py`，接入 `compose.py`，重冻结为 `04.06.p1` 并完成两轮评审修复。
3. LUT 页面露边分析（`1b0e31d`，1 个提交）：新增 `docs/analysis/lut-page-frame.md` 并在 `README.md` 加链接。
4. Windows 独立 GUI 工具（`8686ca5` 到 `d3744fa`，共 37 个提交）：先实现 tkinter + sv_ttk 原型，随后整体重写为 PySide6-Essentials + Nuitka 单文件方案，并经历多轮布局调整与两轮独立评审修复。

本次改动涉及的全部 55 个文件（均已覆盖检查）：

- 配置与清单（6）：`.gitmodules`、`pyproject.toml`、`release-manifest.json`、`rules/reconciliation.json`、`tools-src/gui-build/pyproject.toml`、`tools-src/gui-build/uv.lock`。
- 许可与静态资源（7）：`LICENSE`、`assets/LICENSE-GPL-3.0.txt`、`assets/LICENSE-LGPL-3.0.txt`、`assets/README.md`、`assets/app.ico`、`assets/github.svg`、`assets/help.svg`。
- 子模块引用（1）：`refs/expeed7-models`。
- 核心与发布代码（6）：`src/z8aio/__init__.py`、`src/z8aio/compose.py`、`src/z8aio/envelope.py`、`src/z8aio/identity.py`、`src/z8aio/pcnnp.py`、`src/z8aio/release.py`。
- GUI 代码（7）：`src/z8aio_gui/__init__.py`、`src/z8aio_gui/__main__.py`、`src/z8aio_gui/app.py`、`src/z8aio_gui/controller.py`、`src/z8aio_gui/resources.py`、`src/z8aio_gui/theme.py`、`src/z8aio_gui/widgets.py`。
- 脚本（5）：`scripts/build_gui_data.py`、`scripts/build_gui_exe.ps1`、`scripts/build_release_kit.py`、`scripts/build_release_patch.py`、`scripts/release_firmware.py`。
- 测试（7）：`tests/test_compose.py`、`tests/test_gui_app.py`、`tests/test_gui_controller.py`、`tests/test_gui_data.py`、`tests/test_identity.py`、`tests/test_pcnnp.py`、`tests/test_release_tool.py`。
- 文档（16）：`BASELINE.md`、`README.md`、`docs/plan-device-stages.md`、`docs/release-assets.md`、`docs/release-notes-v04.06.p1-draft.md`、`docs/release-user-guide.md`、`docs/analysis/gui-exe-build.md`、`docs/analysis/lut-page-frame.md`、`docs/analysis/pcnnp-r17.md`、`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`、`docs/superpowers/specs/2026-12-11-pcnnp-models-design.md`、`docs/superpowers/plans/2026-12-10-release-preparation.md`、`docs/superpowers/plans/2026-12-11-patch-based-release.md`、`docs/superpowers/plans/2026-12-11-pcnnp-models.md`、`docs/superpowers/plans/2026-12-11-gui-toolkit.md`、`docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md`。

未检查或受限无法检查的内容：

- 真实 Nikon Z8 相机刷写与主体识别实际表现（无真机条件，且 `z8-qemu` 无 IPU 硬件模型）。
- `tests/test_smoke.py`（未在本次审查中重新启动 QEMU 完整冒烟）。
- Windows 真实桌面窗口交互、高 DPI 文本渲染与 SmartScreen 提示（仅在 Windows offscreen 平台跑通自动化测试，并在无窗口模式下跑通独立 exe 自检）。
- 从零重新执行 `scripts/build_gui_exe.ps1` 编译 exe（因只读审查不改动本地构建缓存，改为检查已有构建目录与独立运行最终 exe）。
- macOS 平台的 CLI 实测（本机为 WSL2 Ubuntu + Windows 11）。

## 3. 详细问题清单

### [High] 1. 仓库首页 README 与发布说明草稿完全遗漏独立 GUI 工具，且用户指南指引 GUI 用户跳过原厂包获取与校验步骤

- 涉及文件：`README.md:57-94, 112-155`、`docs/release-notes-v04.06.p1-draft.md:1-40`、`docs/release-user-guide.md:37, 52-75, 91-126`。
- 问题类型：文档 / 一致性 / GUI。
- 问题描述：仓库核心入口文档 `README.md` 与 `docs/release-notes-v04.06.p1-draft.md` 完全没有提及 Windows 独立图形界面程序 `z8-modfusion-gui-v0.0.1-win64.exe`、`src/z8aio_gui` 或 Qt/PySide6 LGPLv3 与 Octicons MIT 许可。同时 `docs/release-user-guide.md` 告诉 GUI 用户可以跳过第二节到第四节，而第三节正是说明原厂 C 3.11 官方下线渠道要求与核对 Release 资产 `SHA256SUMS.txt` 的唯一位置。
- 实际实现：`README.md:57-82` 只告诉普通用户下载命令行套件并运行 `python scripts/release_firmware.py build` 与 `verify`；`README.md:114-121` 的许可证段仅列出 `src/z8aio`；`README.md:125-135` 文档导航缺失 `docs/analysis/gui-exe-build.md`；`README.md:137-155` 英文摘要也仅写明命令行 Python 工具。`docs/release-user-guide.md:55` 写着「第二节到第四节的命令行步骤都可以跳过」，但第 37 行写着 `Z_8_0311.bin` 获取途径「见第三节」，且第 58 到 70 行的 GUI 步骤未提醒用户先用 `SHA256SUMS.txt` 核对下载的 exe 本身。
- 问题原因：GUI 规格文档 `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md:157-162` 只安排更新用户指南和资产清单，遗漏了 `README.md` 与发布说明草稿；用户指南插入 GUI 小节时未拆分「所有用户通用」与「仅命令行用户」的内容。
- 影响范围：访问项目首页的 Windows 普通用户不知道存在免安装 GUI，仍被迫安装 Python 执行命令；按用户指南跳过第三节的 GUI 用户会错过 C 3.11 下线提示以及 exe 本体的完整性核对。
- 复现方式：直接阅读 `README.md:57-155`、`docs/release-notes-v04.06.p1-draft.md` 和 `docs/release-user-guide.md:37, 55, 91-125`。
- 修复建议：在 `README.md` 的「普通用户从这里开始」「用户流程与开发流程」「许可证」「文档导航」「English summary」以及 `docs/release-notes-v04.06.p1-draft.md` 中补齐 Windows 独立 GUI 入口、产物说明、许可与构建记录链接。调整 `docs/release-user-guide.md` 结构，将「获取原厂 C 3.11 与核对 `SHA256SUMS.txt`」前置为 GUI 和命令行共同必读步骤，再分叉两条路径。

### [High] 2. 独立 GUI 发布物遗漏 expeed7-models 署名与未上机声明，且未携带 Primer Octicons 的 MIT 许可正文

- 涉及文件：`src/z8aio_gui/app.py:76-82, 85-135`、`src/z8aio_gui/resources.py:17-26`、`scripts/build_gui_data.py:37-47`、`assets/README.md:7-8`、`docs/superpowers/specs/2026-12-11-pcnnp-models-design.md:35`。
- 问题类型：模型整合 / 安全性 / 文档 / 一致性。
- 问题描述：独立 GUI exe 直接内嵌了包含 `expeed7-models` 优化权重的 `Z_8_AIO_0406p1.patch`，但 GUI 帮助页的上游清单只写了 `("主体识别模型优化", "expeed7-models", "上游仓库没有 LICENSE 文件")`，缺失 YCX81 与 RdWing 署名、上游仓库地址、权重派生自厂方固件数据的事实、检测效果与 `04.06.p1` 尚未真机验证的状态、第三方固件风险提示，也未随程序分发 Primer Octicons（`github.svg`、`help.svg`）的 MIT 许可声明。
- 实际实现：对比 CLI 套件 `src/z8aio/release.py:1403-1419`（且有专门测试 `tests/test_release_tool.py:1234-1242` 检查五项必备文案），GUI 的 `src/z8aio_gui/app.py:76-135` 完全未包含上述模型来源与未验证信息，也未包含第三方固件风险告知。另外 `scripts/build_gui_data.py:37-47` 和 `src/z8aio_gui/resources.py:17-26` 仅打包了 8 份许可文件，不含 Primer Octicons 的 MIT 版权与许可文本。
- 问题原因：GUI 帮助页内容直接沿用早期草稿表格，未与 `docs/superpowers/specs/2026-12-11-pcnnp-models-design.md:35` 的明确约束（「在任何发布物或文档中遗漏 YCX81 署名、权重派生自厂方固件数据的事实、未上机验证状态三者之一即算失败」）保持一致，也遗漏了 MIT 许可证随二进制副本附带版权声明的条款。
- 影响范围：只下载独立 exe 的 Windows 普通用户无法从程序内部获知 `04.06.p1` 尚未真机验证、刷机有风险以及模型权重的完整归属，同时存在开源许可随附声明不完整问题。
- 复现方式：检查 `src/z8aio_gui/app.py:76-135` 的 `UPSTREAM_ROWS` 与 `help_html()`，以及 `z8aio_gui_data/licenses/` 实际打包文件列表。
- 修复建议：在 `src/z8aio_gui/app.py` 的帮助页补齐 `expeed7-models` 上游链接、YCX81 与 RdWing 署名、派生自厂方固件数据说明、检测效果与 `04.06.p1` 尚未真机验证状态以及简明第三方固件风险告知（不影响完成弹窗按维护者决策保持简洁）；新增 `assets/LICENSE-Octicons-MIT.txt` 并纳入 `build_gui_data.py` 与 `resources.py` 打包展示；补充回归测试校验帮助页 HTML 文本。

### [High] 3. GUI 打包脚本将全部 24 个开发专用逆向模块编进用户 exe，且缺少数据目录一致性与上游 vendor 哈希校验

- 涉及文件：`scripts/build_gui_exe.ps1:29-45, 61-64, 90-92`、`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md:120`、`docs/release-assets.md:38`、`src/z8aio/release.py:1366-1384`。
- 问题类型：打包发布 / 架构设计 / SSOT。
- 问题描述：`scripts/build_gui_exe.ps1` 复制了整个 `src/` 与整个 `refs/z8-card-wav/` 到编译目录，并以 `--include-package=z8aio` 将 `src/z8aio/` 下的 24 个开发专用逆向、仿真和审计模块全部编译进了最终用户 exe。同时脚本在打包前未校验 `build/gui-data/` 中的清单、补丁和卡文件是否与当前仓库最新状态一致，也未对照 `refs/z8-card-wav/source-manifest.json` 核验 vendor 代码哈希。
- 实际实现：实测检查上次 Nuitka 编译产物目录 `%TEMP%\z8modfusion-gui-build\dist\z8aio_gui.build`，可见 `module.z8aio.audit.*.c`、`module.z8aio.base.c`、`module.z8aio.chain.c`、`module.z8aio.compose.c`、`module.z8aio.env.c`、`module.z8aio.fixtures.c`、`module.z8aio.harvest.*.c`、`module.z8aio.liveguard.c`、`module.z8aio.menus.c`、`module.z8aio.nraw.c`、`module.z8aio.pcnnp.c`、`module.z8aio.relocate.c`、`module.z8aio.rules.c`、`module.z8aio.smoke.c`、`module.z8aio.writeset.c` 全部被编译进 `z8aio_gui.dll`（8,275,456 字节）。同时 `build_gui_exe.ps1:30-44` 只检查文件是否存在，不检查 `DataDir\release-manifest.json` 是否等于仓库根目录的 `release-manifest.json`，不检查补丁 SHA-256、6 个卡文件或 8 份许可文件是否齐全，也不校验 `z8cardwav` 文件哈希。
- 问题原因：构建脚本未复用 `src/z8aio/release.py:1366-1384` 已定义的 `KIT_SRC_MODULES`（仅 4 个模块）和 `KIT_CARDWAV_FILES` 白名单，而是整目录复制后直接对整个 `z8aio` 包启用 `--include-package`。
- 影响范围：一是直接违背设计规格第 120 行（「`src/z8aio` 的四个模块编译进程序」）和资产清单描述，无谓增加编译时间与最终 exe 体积；二是若维护者更新了 `release-manifest.json` 或补丁但忘记重跑 `scripts/build_gui_data.py`，脚本会静默把旧版本补丁打进新版 exe。
- 复现方式：在 Windows 侧查看 `%TEMP%\z8modfusion-gui-build\dist\z8aio_gui.build\module.z8aio*.c` 文件列表，并核对 `scripts/build_gui_exe.ps1:30-44, 61-63, 90`。
- 修复建议：在 `scripts/build_gui_exe.ps1` 暂存阶段只按 `KIT_SRC_MODULES` 复制 `src/z8aio` 的 4 个用户侧模块（`__init__.py`、`identity.py`、`envelope.py`、`release.py`）以及 `KIT_CARDWAV_FILES` 指定的 `z8cardwav` 文件；打包前核对 `DataDir\release-manifest.json` 与仓库根目录清单一致，校验补丁哈希、6 个卡文件与 `licenses/` 齐全，并复用 `source-manifest.json` 校验 `z8cardwav` 文件哈希。

### [High] 4. GUI 生成流程中 `write_fenestra()` 失败时不处理异常，会在 `out/` 残留已标记 `PASS` 的固件和校验报告

- 涉及文件：`src/z8aio_gui/controller.py:130-151, 253-287`、`src/z8aio_gui/app.py:747-751, 812`。
- 问题类型：可靠性 / 数据及文件处理 / GUI。
- 问题描述：`controller.generate()` 在 `run_build()` 写出 99 MB 升级包和 `"result": "PASS"` 的 `verification.json` 之后调用 `write_fenestra()`。如果写入 `FENESTRA` 失败（例如写入 99 MB 包后磁盘满、杀软占用或直接调用 `controller.generate()` 时目标 `FENESTRA` 目录已存在），`write_fenestra()` 直接抛出未捕获异常，导致 `out/` 中遗留完整的 `.bin` 和显示 `PASS` 的 `verification.json`，却缺少 `FENESTRA/` 文件夹。
- 实际实现：`src/z8aio_gui/controller.py:277` 直接执行 `write_fenestra(out_dir / "FENESTRA", resources.fenestra_dir)` 无异常捕获；`write_fenestra()` 第 147 行执行 `staging.rename(dest)`，在目标目录已存在时实测抛出 `OSError: [Errno 39] Directory not empty`。随后 `src/z8aio_gui/app.py:747-750` 捕获工作线程异常并调用 `_show_failure()`，但 `_fill_card()` 第 812 行因为 `self._out_dir.is_dir()` 为真，仍然启用了「打开输出文件夹」按钮。
- 问题原因：`run_build()` 失败通过 `GenerationResult` 统一返回，而后续 `write_fenestra()` 未纳入同一事务与错误处理路径，也没有在失败时回滚或清理半成品。
- 影响范围：用户在出错后点击「打开输出文件夹」，看到 `Z_8_AIO_0406p1.bin` 和内容为 `PASS` 的 `verification.json`，容易误以为已生成完毕并直接拷卡刷机，导致 FENESTRA 扩展因缺卡文件无法工作。
- 复现方式：在 `out/FENESTRA` 已存在的目录直接调用 `controller.generate()`，或在 `write_fenestra()` 中模拟 `OSError(28, "No space left on device")`，观察 `out/` 目录下残留 `Z_8_AIO_0406p1.bin` 与 `"result": "PASS"` 的 `verification.json`。
- 修复建议：在 `controller.generate()` 中捕获 `write_fenestra()` 的 `OSError`，在失败时返回明确的 `GenerationResult(result="ERROR", ...)`，并清理 `out/` 中不完整的产物（或先准备 `FENESTRA` 再原子落位）；同时若 `write_fenestra` 目标已存在应先明确报错或安全替换。

### [Medium] 5. `parse_patch()` 的解压体积上限被 `decompressor.flush()` 绕过，且 `_decode_varuint()` 无位宽限制

- 涉及文件：`src/z8aio/release.py:1180-1200, 1212-1224`。
- 问题类型：安全性 / 数据及文件处理。
- 问题描述：`parse_patch()` 注释声明其校验针对「manifest 与补丁同时被替换」的不可信输入场景，并设置了 `_MAX_PATCH_STREAM = 256 * 1024 * 1024` 限制解压大小。但实现中在 `decompress(..., _MAX_PATCH_STREAM)` 后立即调用无上限的 `decompressor.flush()`，会一次性把 `unconsumed_tail` 全部解压进内存，彻底绕过大小限制。此外 `_decode_varuint()` 未限制 `shift` 上限，且头字段缺失 `record_count` 时会静默跳过条数核验。
- 实际实现：`src/z8aio/release.py:1185-1194` 先调用 `stream = decompressor.decompress(blob[12 + header_len :], _MAX_PATCH_STREAM)`，紧接着执行 `stream += decompressor.flush()`。实测将 `_MAX_PATCH_STREAM` 设为 1024 字节并输入解压后 4096 字节的 zlib 流，`flush()` 把全部 4096 字节解出并置 `eof = True`，随后才触发 `len(stream) > _MAX_PATCH_STREAM`。对 `_decode_varuint` 输入 10,000 个 `0x80` 加 `0x01`，实测成功解出 70,001 位大整数。对缺 `record_count` 的补丁头，第 1180 与 1196 行判断 `expected is not None` 后直接放行。
- 问题原因：误以为 Python 的 `zlib.decompressobj().flush()` 只刷新内部缓冲区，实际上不带限制调用 `flush()` 会继续解压 `unconsumed_tail` 的全部剩余输入。
- 影响范围：在 manifest 与补丁同时被篡改或直接调用 `parse_patch()` 解析不可信补丁时，数百 KB 的压缩炸弹即可耗尽用户内存；正常受可信 manifest 哈希保护的流程不会触发。
- 复现方式：将 `release._MAX_PATCH_STREAM` 临时调小为 1024，构造解压后为 4096 字节的合法 zlib 补丁传入 `release.parse_patch()`，观察 `stream` 长度突破 1024 后才报错；向 `release._decode_varuint(b"\x80" * 10000 + b"\x01", 0)` 传参即可复现超大整数解码。
- 修复建议：改用 `stream = decompressor.decompress(payload, _MAX_PATCH_STREAM + 1)`，紧接着检查 `if len(stream) > _MAX_PATCH_STREAM or decompressor.unconsumed_tail: raise PatchError("patch payload exceeds size limit")`，仅在未超限且流未结束时调用 `flush()`；在 `_decode_varuint` 中限制最大位移（如 `shift > 63` 即抛 `PatchError`）；将 `record_count` 设为必填非负整数。

### [Medium] 6. `run_build()` 与 `run_verify()` 在成功路径写报告失败时会误入 `FAIL` 分支，且读取输入和清单未捕获 `OSError`

- 涉及文件：`src/z8aio/release.py:129-138, 332, 491, 659-668, 697-794, 823-875`。
- 问题类型：可靠性 / 异常处理。
- 问题描述：两类异常处理缺陷并存。第一，`run_build()`（第 760 行）与 `run_verify()`（第 846 行）把成功路径的 `write_report()` 放在 `try ... except ReleaseError:` 块内；一旦写 `verification.json` 失败抛出 `ReleaseError`，控制流会落入 `except ReleaseError:` 打印校验失败，并再次尝试写入一份 `"result": "FAIL"` 且 `"output": null` 的报告。第二，`load_manifest()`、`_observed()`、`load_stock()`、`load_patch()` 与 `run_verify()` 读文件时未捕获 `OSError`（如权限不足或磁盘断开），会向用户抛出裸 Python 堆栈。
- 实际实现：实测对无读权限的原厂包（`chmod 000`）调用 `release.run_build()`，在第 700 行 `_observed(stock)` 即抛出未捕获的 `PermissionError`；对无读权限的清单调用 `release.load_manifest()`，在第 135 行抛出未捕获的 `PermissionError` 而非 `ManifestError`，导致 `cli()`、`run_build()`、`run_verify()` 均未按约定返回退出码 2。
- 问题原因：写报告与校验逻辑共用同一 `try/except ReleaseError` 块；文件存在性只检查 `is_file()` 后直接调用 `read_bytes()` / `read_text()` / `sha256_file()`。
- 影响范围：瞬时文件锁（如 Windows 杀毒软件扫描）导致成功后的报告首次写入失败、第二次重试成功时，可能出现磁盘上已存在有效固件但 `verification.json` 写着 `"result": "FAIL"` 的自相矛盾状态；输入文件或清单权限异常时 CLI 直接崩溃。
- 复现方式：创建 `chmod 000` 的 `stock` 文件传给 `release.run_build()`，或创建 `chmod 000` 的 manifest 传给 `release.cli(["build", "--manifest", ...])`，观察未捕获 `PermissionError` 堆栈。
- 修复建议：将成功路径的 `write_report()` 移出 `try ... except ReleaseError:` 之外单独捕获 `(OSError, ReleaseError)` 并返回退出码 2；在 `load_manifest()` 中捕获 `OSError` 转为 `ManifestError`；在 `_observed()`、`load_stock()`、`load_patch()` 与 `run_verify()` 读文件处捕获 `OSError` 转为 `ReleaseError` 或记录失败检查项。

### [Medium] 7. 用户侧生成峰值内存高达 1.75 GB，且存在三倍解包、多次重复哈希与 204 万条记录双份展开的流程冗余

- 涉及文件：`src/z8aio/release.py:380-471, 573-585, 697-759, 1246-1276`、`src/z8aio/envelope.py:36`。
- 问题类型：流程冗余 / 健壮性 / 数据及文件处理。
- 问题描述：合入 `expeed7-models` 后，`04.06.p1` 预编译补丁增至 2,038,504 条记录。用户侧 `run_build()` 在解析、应用和封包全链路存在严重内存放大与重复计算，实测峰值常驻内存（RSS）达到 1,748.0 MB，耗时 7.26 秒（单次封包占 56%）。
- 实际实现：实测分阶段数据如下：`load_stock` 耗时 1.07 秒、RSS 514.0 MB；`load_patch` 将 12 MB 二进制流展开为 204 万个 Python `dict` 并全部编码为 hex 字符串，RSS 涨至 944.6 MB（增加 430.6 MB）；`apply_patch` 再次把 204 万个 hex 字符串解码回 `bytes` 存入第二个 204 万元素元组列表 `validated`，RSS 涨至 1,305.3 MB（再增 360.7 MB），且 `patch_dict` 在 `run_build()` 整个生命周期内未释放；`build_package` 中先调 `repack()` 内部第二次构造 99 MB 的 `z8env.Package(stock)`，紧接着第 582 行又第三次构造 `z8env.Package(stock)` 供 `verify_package_bytes` 使用，耗时 4.04 秒、RSS 涨至 1,748.0 MB（再增 442.7 MB）。此外 99 MB 的原厂包在一次 `run_build` 中被完整计算了 4 次 SHA-256（`_observed`、`load_stock`、`require_official_input`、`Package.__init__`），99 MB 输出包被完整计算了 3 次 SHA-256。
- 问题原因：二进制记录流沿用了早期 JSON 补丁期的 `dict + hex` 内存表示，与 `apply_patch` 形成无意义的二进制转 hex 再转二进制往返；`build_package` 未复用 `load_stock` 已解码的 `stock_pkg`。
- 影响范围：面向普通用户的 Windows 桌面程序在 8 GB 内存笔记本或多任务场景下存在较高内存压力甚至 OOM 风险，并明显拖慢生成速度。
- 复现方式：在仓库根目录运行分阶段测量脚本依次调用 `load_stock`、`extract_stock_main`、`load_patch`、`apply_patch`、`verify_main_identity`、`build_package` 并打印 `resource.getrusage(RUSAGE_SELF).ru_maxrss`，即可复现 1,748 MB 峰值。
- 修复建议：第一，将 `build_package` 和 `envelope.repack`（或其内部辅助函数）支持直接复用已解析的 `stock_pkg`，把三次 99 MB `Package` 解包降为一次，并复用已算好的文件哈希减少重复读盘。第二，在用户侧直接按紧凑二进制记录流校验并应用补丁，不再在 204 万条记录上做 `bytes -> hex -> bytes` 转换，并在应用后释放补丁对象，可将内存峰值从约 1.75 GB 降至约 500 MB。

### [Medium] 8. GUI 校验输入前未先按文件大小快速拒绝，拖入大文件会长时间阻塞校验与退出进程

- 涉及文件：`src/z8aio_gui/controller.py:52-88`、`src/z8aio_gui/app.py:603-625, 876-897`。
- 问题类型：GUI / 健壮性 / 流程冗余。
- 问题描述：`controller.check_input()` 仅判断文件存在与非目录后，直接对整个文件执行 `sha256_file(path)`，没有先核对 `size == manifest.stock.size`（99,051,117 字节）。如果用户误选或误拖一个数 GB 的视频或压缩包，界面会长时间停留在「正在校验…」，且此时用户关闭窗口没有确认提示，进程会转为不可见的后台线程一直算完整个文件的哈希才退出。此外直接调用 `controller.check_input()` 遇到无权限文件时会抛出未捕获的 `PermissionError`，与缺失文件和目录返回 `InputStatus` 的约定不一致。
- 实际实现：`src/z8aio_gui/controller.py:76-78` 无条件调用 `sha = sha256_file(path)`；实测传入 5 字节错误文件返回 `sha256_computed=True`，传入无权限文件直接抛出 `PermissionError`。`app.py:877-894` 在 `self._checking` 为真、`_generating` 为假时关闭窗口会设置 `setQuitOnLastWindowClosed(False)` 等待工作线程自然结束，且无取消机制。
- 问题原因：校验逻辑没有把 `size != manifest.stock.size` 作为常数时间前置短路条件（GUI 界面本身不展示不匹配文件的 SHA-256，只显示状态文案）。
- 影响范围：用户误拖大文件到 GUI 窗口时体验卡死，关闭窗口后进程长期滞留后台。
- 复现方式：向 `controller.check_input()` 传入任意大小不等于 99,051,117 字节的文件观察其仍计算完整 SHA-256；传入 `chmod 000` 文件观察抛出 `PermissionError`。
- 修复建议：在 `check_input()` 中先比较 `size != manifest.stock.size`，不匹配时立即返回失败的 `InputStatus` 并跳过磁盘全量哈希；同时捕获 `stat()` 与 `sha256_file()` 的 `OSError` 并返回明确的失败 `InputStatus`。

### [Medium] 9. GUI 通过劫持全局 `sys.stdout/stderr` 并解析英文 `[n/6]` 文本前缀与底层耦合，且失败时隐藏具体原因

- 涉及文件：`src/z8aio_gui/controller.py:19-26, 165-276`、`src/z8aio/release.py:674-794`。
- 问题类型：架构设计 / GUI / 可测试性。
- 问题描述：`controller.generate()` 运行在后台 `QThread` 中，却直接改写进程全局的 `sys.stdout` 和 `sys.stderr`，通过解析 `release.run_build()` 打印的 `[1/6]` 到 `[6/6]` 字符串前缀来驱动进度条，然后再重新从磁盘读取 `verification.json` 拿输出结果。同时所有失败细节（失败检查项 id、磁盘满或文件占用原因）均被丢弃，用户只能看到笼统的「生成失败，请查看 out/verification.json」或「输出目录不可用或清单无法读取」。另外第 6 步「读回校验」完成后进度条已满 100%，但复制 `FENESTRA` 6 个文件仍在其后执行。
- 实际实现：`src/z8aio_gui/controller.py:216-227` 在工作线程中执行 `sys.stdout = sys.stderr = collector`；第 230 到 251 行对 `exit_code == 1` 和 `!= 0` 仅返回固定中文提示，不读取 `verification.json` 中 `status == "FAIL"` 的检查项说明；当写入 99 MB 固件因磁盘满导致 `run_build` 写报告也失败并返回 2 时，界面给出的提示与真实原因偏差较大。
- 问题原因：设计文档限定不改动 `release.py` 签名，于是 GUI 侧采用全局流重定向与文本抓取的绕路方式接入。但 `release.py` 与 `z8aio_gui` 同属本仓库且在同一轮提交内开发，向 `run_build()` 增加可选的向后兼容回调参数成本极低。
- 影响范围：一是线程不安全（主线程或其他库在生成期间写标准流会被劫持）；二是 `release.py` 日志格式微调就会静默破坏 GUI 进度条；三是普通用户生成失败后被迫自行翻看英文 JSON 文件排查。
- 复现方式：查看 `src/z8aio_gui/controller.py:215-277`，以及 `tests/test_gui_controller.py:243-278`。
- 修复建议：为 `z8aio.release.run_build()` 增加可选关键字参数 `on_step`（保留原 CLI 行为完全不变），避免工作线程修改全局 `sys.stdout/stderr`；在失败分支从 `verification.json` 提取首个 `FAIL` 项的中文可读原因展示在失败卡片中；将复制 `FENESTRA` 计入最后一步进度展示。

### [Medium] 10. GUI 关闭确认弹窗存在竞态与行为表述偏差，且 PySide6 加载失败时缺少无控制台兜底提示

- 涉及文件：`src/z8aio_gui/app.py:61, 742-765, 876-897`、`src/z8aio_gui/__main__.py:15-32`。
- 问题类型：GUI / 可靠性 / 注释。
- 问题描述：存在三处用户交互与启动健壮性问题。第一，`CLOSE_CONFIRM_TEXT` 写着「退出后未完成的产物会在下次生成时删除」，容易让用户以为点「是」会中止生成；实际上后台线程不会被取消，窗口关闭后进程仍在后台把完整升级包和 `FENESTRA` 写完才退出。第二，在 `closeEvent` 弹出模态确认框等待用户点击期间，Qt 事件循环继续运行；如果后台生成恰好在此时结束，`_on_generated()` 看到 `self._closing` 仍为 `False`，会在关闭确认框之上再弹出「生成完成」模态弹窗。第三，`__main__.py` 的 `_startup_failed()` 在 `--windows-console-mode=disable` 下依赖 `PySide6.QtWidgets.QMessageBox` 报启动错误；如果用户系统因缺少运行库或 DLL 损坏导致 PySide6 本身无法导入，异常处理静默吞掉错误，双击 exe 后无任何提示直接消失。
- 实际实现：`src/z8aio_gui/app.py:878-894` 在弹出 `QMessageBox.question` 之后才置 `self._closing = True`；`src/z8aio_gui/__main__.py:25-31` 中 `from PySide6.QtWidgets import QApplication, QMessageBox` 失败时直接 `except Exception: pass`。
- 问题原因：关闭状态标记设置过晚，且关闭确认文案沿用了早期设想而未如实反映后台继续跑完的行为；启动兜底未考虑 Qt 自身加载失败的场景。
- 影响范围：普通用户在极少数目标环境无法加载 Qt DLL 时完全看不到故障原因；在生成接近尾声时尝试关闭窗口可能遭遇双模态弹窗叠加。
- 复现方式：审查 `src/z8aio_gui/app.py:876-897` 与 `src/z8aio_gui/__main__.py:15-32`；在无 PySide6 环境下直接运行 `__main__.py`（非自检模式）可见进程无任何弹窗提示退出。
- 修复建议：在 `closeEvent` 弹出确认框前设置「确认关闭中」标志（在 `_on_generated` 检查该标志避免叠加弹窗），并把提示文案改准确；在 `_startup_failed()` 的 `except` 分支里对 Windows 增加 `ctypes.windll.user32.MessageBoxW` 原生错误框兜底。

### [Medium] 11. CLI `run_build()` 未阻止 `--force` 覆盖原厂输入文件，且 `_atomic_write_bytes()` 使用固定临时文件名且未做 `fsync`

- 涉及文件：`src/z8aio/release.py:589-619, 697-759`。
- 问题类型：安全性 / 数据及文件处理。
- 问题描述：第一，GUI 侧 `app.py:665-672` 检查了原厂文件不能位于 `out` 目录内，但底层 `release.run_build()` 没有检查输出路径 `out_path` 是否指向输入的 `stock` 或 `patch` 文件。如果用户把原厂 C 3.11 改名放在输出目录并带 `--force` 执行，工具会覆盖掉用户的原厂固件原件。第二，`_atomic_write_bytes()` 固定使用 `.{path.name}.tmp` 作为临时文件名，并发执行时会互相覆盖并被 `finally` 删除；同时写完后未调用 `flush()` 和 `os.fsync()` 就直接 `os.replace()`。
- 实际实现：`src/z8aio/release.py:602` 写死 `tmp = path.parent / f".{path.name}.tmp"`；第 605 行用 `tmp.write_bytes(data)` 后未 `fsync`。`run_build()` 第 697 行计算 `out_path = output_dir / m.output.filename`，未与 `Path(stock).resolve()`、`Path(patch).resolve()`、`m.path.resolve()` 比对。
- 问题原因：防误删输入保护只做在 GUI 层，未下沉到核心发布模块；临时文件未采用随机唯一命名。
- 影响范围：用户误用 CLI 参数时可能不可逆覆盖已难重新从官网下载的 C 3.11 原厂包；并发写入或直接输出到移动存储卡并意外拔卡时存在落盘不完整风险。
- 复现方式：将 `Z_8_0311.bin` 复制到临时目录并命名为 `Z_8_AIO_0406p1.bin`，执行 `release.run_build(stock=tmp/"Z_8_AIO_0406p1.bin", patch=..., output_dir=tmp, manifest=..., force=True)`，输入文件将被覆盖。
- 修复建议：在 `run_build()` 写盘前断言 `out_path.resolve()` 不等于 `stock`、`patch` 或 `manifest` 的真实路径（相等时记录 `FAIL` 并报错）；在 `_atomic_write_bytes()` 中改用 `tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False)`，并在关闭前执行 `handle.flush()` 与 `os.fsync(handle.fileno())`。

### [Medium] 12. 单一事实原则（SSOT）在模块清单、版本命名、许可列表与输出文件名等多处存在重复维护

- 涉及文件：`src/z8aio/compose.py:560`、`src/z8aio/release.py:1366-1384, 1406`、`src/z8aio_gui/__init__.py:6-9`、`src/z8aio_gui/resources.py:17-26`、`src/z8aio_gui/app.py:46, 121, 125`、`scripts/build_gui_data.py:29-47`、`scripts/build_gui_exe.ps1:24, 118-122`。
- 问题类型：SSOT / 架构设计 / 可维护性。
- 问题描述：同一批关键事实在多个脚本、模块与测试中被分别硬编码，后续升级版本时极易漏改并产生行为漂移。
- 实际实现：具体重复点如下：
  1. 输出升级包文件名：`src/z8aio/compose.py:560` 写死 `"Z_8_AIO_0406p1.bin"`，忽略函数入参 `version`。
  2. 套件自述版本号：`src/z8aio/release.py:1390` 动态取 `m.version`，但第 1406 行却写死「本版本（04.06.p1）」。
  3. GUI 名称与版本：`src/z8aio_gui/__init__.py:6-9` 定义 `APP_NAME`、`APP_AUTHOR`、`APP_VERSION`、`EXE_NAME`，`scripts/build_gui_exe.ps1:24, 118-122` 再次独立硬编码相同字段。
  4. 内嵌许可清单：`scripts/build_gui_data.py:37-47`（`LICENSE_SOURCES`）、`src/z8aio_gui/resources.py:17-26`（`LICENSE_NAMES`）与 `tests/test_gui_data.py:35-54` 三处各自维护许可文件名映射。
  5. 原厂包文件名：`src/z8aio_gui/app.py:46, 121, 125` 写死 `Z_8_0311.bin`，未取自 `resources.manifest.stock.filename`。
  6. 用户侧打包模块列表：`src/z8aio/release.py:1366-1384` 已定义 `KIT_SRC_MODULES` 与 `KIT_CARDWAV_FILES`，但 `scripts/build_gui_exe.ps1` 未引用，直接酿成问题 3。
- 问题原因：随迭代快速新增脚本与模块时未提取共享元数据入口。
- 影响范围：维护者在后续换版或增补许可文件时需手工同步 5 到 8 处硬编码值，维护成本高且容易失配。
- 复现方式：检索上述文件对应行号即可确认。
- 修复建议：`compose.py:560` 改为由 `version` 派生 `f"Z_8_AIO_{version.replace('.', '')}.bin"`；`release.py:1406` 改用 `{m.version}`；将 `LICENSE_NAMES` 统一从 `z8aio_gui` 常量派生供 `build_gui_data.py` 与 `resources.py` 共用；`app.py` 从 `resources.manifest.stock.filename` 动态取原厂文件名；`build_gui_exe.ps1` 通过一行 Python 从 `z8aio_gui` 和 `z8aio.release` 读取 `EXE_NAME`、版本号、`KIT_SRC_MODULES` 与 `KIT_CARDWAV_FILES`。

### [Medium] 13. 用户指南与资产清单存在多处与实际构建脚本和署名规范不一致的细节

- 涉及文件：`docs/release-user-guide.md:18, 67, 127-133, 285-295`、`docs/release-assets.md:38, 181, 187`、`docs/analysis/gui-exe-build.md:3`。
- 问题类型：文档 / 一致性。
- 问题描述：除问题 1 外，发布文档内部还存在 5 处具体事实冲突或遗漏。
- 实际实现：
  1. `docs/release-user-guide.md:127-133` 称解压 `z8-modfusion-kit-v04.06.p1.zip` 会得到顶层目录 `z8-modfusion-kit-v04.06.p1/`，但 `docs/release-assets.md:181, 187` 给出的打包命令是 `zip -qr z8-modfusion-kit-v04.06.p1.zip kit` 与 `Compress-Archive -Path kit ...`，实际产出顶层目录名为 `kit/`（与本地 p0 压缩包实际顶层目录 `z8-modfusion-kit-v04.06.p0/` 也不一致）。
  2. `docs/release-user-guide.md:18` 仅写「来自 YCX81 的 expeed7-models」，遗漏了两个 CAL 模型作者 RdWing 的署名（与 `README.md:21`、`docs/release-assets.md:90`、`release.py:1405` 不一致）。
  3. `docs/release-user-guide.md:67` 与 `src/z8aio_gui/app.py:57, 124` 让用户把 `out` 里的「所有文件」拷到存储卡根目录（会把 `verification.json` 一并拷上卡），而 `docs/release-user-guide.md:285-295` 的卡根目录示例只列出 `.bin` 与 `FENESTRA/`，未说明 `verification.json` 不必拷贝（或拷上去无害）。
  4. `docs/release-assets.md:38` 列出「图形界面程序自带」文件时，遗漏了实际打包进去的 `src/z8aio` 与 `refs/z8-card-wav`（含 `resources/input.json`）。
  5. `docs/analysis/gui-exe-build.md:3` 日期仍停在 `2026-12-11`，但第 4 到 5 行记录的最终产物 `140d1596…` 实际构建于 `2026-12-12`。
- 问题原因：多份文档手工同步更新时漏改局部细节。
- 影响范围：按资产清单命令打包的维护者会打出与用户指南目录结构不符的 zip；用户对照卡根目录示意图时会困惑是否应拷贝 `verification.json`；模型贡献者署名不完整。
- 复现方式：直接对照上述文件行号与命令。
- 修复建议：统一 `docs/release-assets.md:171-188` 的组装命令，把套件目录命名为 `build/z8-modfusion-kit-v04.06.p1` 后再压缩，使解压顶层目录与用户指南完全一致；补齐用户指南第 18 行的 RdWing 署名；在用户指南与 GUI 提示中统一说明 `verification.json` 可选保留在电脑上（或拷卡无害）；补齐 `docs/release-assets.md:38` 的实际内置组件清单并更新 `docs/analysis/gui-exe-build.md` 日期。

### [Low] 14. `src/z8aio/release.py` 存在死代码、未复用的辅助函数、v1 遗留命名和短输入崩溃

- 涉及文件：`src/z8aio/release.py:154, 450-456, 522, 558, 563, 914-938, 1000-1001, 1083-1094`。
- 问题类型：死代码 / 重复代码 / 注释 / 健壮性。
- 问题描述：补丁式发布重构后留有几处未清理干净的痕迹。
- 实际实现：
  1. 第 1000 到 1001 行 `def _record_len(rec: dict) -> int` 全仓无任何调用（经 `grep` 核验 `src/`、`scripts/`、`tests/` 均无引用）。
  2. 第 1083 行 `_apply_records()` 文档注释声明「供生成侧自检与 `apply_patch` 复用」，但 `apply_patch()` 第 450 到 456 行并未调用它，而是重复写了应用循环。
  3. 第 154 行局部变量仍叫 `main = _require_file_section(payload, "patch", path)`；第 522、558、563 行注释与错误信息仍写着 v1 时代的「预编译 MAIN」「pre-compiled main」「manifest main」（现为打补丁后的目标 MAIN）。
  4. 第 914 行 `_gram_index(stock)` 对长度小于 16 字节的输入未做守卫，实测 `release._gram_index(b"short")` 抛出 `ValueError: negative dimensions are not allowed`（而 `stock_leak_stats` 第 959 行做了 `len(stock) < 16` 检查）。
- 问题原因：从 v1 预编译 MAIN 方案重构为 v2 补丁方案时残留。
- 影响范围：不影响正常固件构建，但降低代码清晰度并误导后续维护者。
- 复现方式：`grep -rn _record_len src scripts tests` 仅命中定义行；运行 `release._gram_index(b"short")` 复现 `ValueError`。
- 修复建议：删除死函数 `_record_len`；明确 `_apply_records` 定位或与 `apply_patch` 合并实现；将第 154 行变量改名为 `patch`，更新第 522、558、563 行表述为「补丁结果 MAIN」；在 `_gram_index` 入口对 `len(stock) < MIN_STOCK_MATCH` 抛出 `PatchError`。

### [Low] 15. GUI 资源加载校验与构建脚本校验不对称，且源码模式运行会在 `src/` 目录内写出 `out/`，启动时重复套用主题

- 涉及文件：`src/z8aio_gui/resources.py:60-91`、`src/z8aio_gui/__main__.py:148-149`、`src/z8aio_gui/app.py:233`、`scripts/build_gui_exe.ps1:58-60, 129-149`。
- 问题类型：GUI / 打包发布 / 流程冗余 / 可维护性。
- 问题描述：第一，`resources.load_resources()` 校验了补丁、6 个卡文件和 8 份许可存在，但未校验 `github.svg` 与 `help.svg`（虽然 `app.py` 有文本回退，但 `build_gui_data.py` 与 `build_gui_exe.ps1` 将其视为必备资源）。第二，`__main__.py:148` 调用 `theme.apply_palette()` 后，第 149 行 `app.App(...)` 构造函数第 233 行立刻再调一次 `self._apply_theme()` 重复设置调色板和完整样式表。第三，源码方式运行 `python -m z8aio_gui` 时，`exe_dir() / "out"` 会落到 `src/z8aio_gui/out`，直接污染源码目录。第四，`scripts/build_gui_exe.ps1` 构建完成后从未清理 `%TEMP%\z8modfusion-gui-build`（本地残留数百 MB 临时目录和编译产物）。
- 实际实现：检查上述行号可确认；本地 `%TEMP%\z8modfusion-gui-build` 仍残留完整 `dist/`、`.venv/` 与中间 `.c`/`.obj` 文件。
- 问题原因：边界细节未统一收敛。
- 影响范围：仅影响开发调试体验、磁盘临时空间与轻微启动耗时，不影响已打包 exe 的正常固件生成。
- 复现方式：阅读上述 4 个文件对应行号，查看 `%TEMP%\z8modfusion-gui-build`。
- 修复建议：在 `load_resources()` 中也校验两张 SVG 图标或明确其可选约定；去掉 `__main__.py:148` 重复的 `apply_palette()` 调用；`exe_dir()` 在非编译（源码）模式下回落到仓库根或当前工作目录而非 `src/z8aio_gui`；为 `build_gui_exe.ps1` 增加默认清理 `$stage`（可提供 `-KeepStage` 开关供排错）。

### [Low] 16. `src/z8aio/pcnnp.py` 记录头长度字段注释与解包宽度为 32 位而非实际 64 位，且未显式校验 `Z8M1` 头结构

- 涉及文件：`src/z8aio/pcnnp.py:129, 144-175`、`docs/analysis/pcnnp-r17.md:10`、`docs/superpowers/specs/2026-12-11-pcnnp-models-design.md:46`。
- 问题类型：模型整合 / 注释 / 数据及文件处理。
- 问题描述：第一，原厂 PCNNP 记录头偏移 `+0x18`、`+0x20`、`+0x28` 处的三个长度字段实际为 64 位小端整数（`<Q`，与上游 `refs/expeed7-models/measurement/pcnn.py:11-12` 及原厂二进制实测一致），而 `pcnnp.py` 注释写作 `LE32` 并以 `<I` 解包（高 32 位当前为 0，且被后续整头 `header_sha256` 覆盖）。第二，`derive_pcnnp()` 直接切片 `raw[0x40:]` 跳过 64 字节 `Z8M1` 包装头，未显式校验魔数 `b"Z8M1"`、头内 body 长度字段（`+0x10`）以及双 CRC-32（`+0x14` 与 `+0x3C`）。第三，第 155 行边界检查对 `stock` 检查 `offset + total`，对 `image` 只检查 `offset + header + body`，未涵盖尾部零填充区。
- 实际实现：实测验证五个原厂记录头的高 32 位均为 0，且五个上游优化文件的 `Z8M1` 魔数与两处 CRC-32 全部合法；当前有 `header_sha256`、`file_sha256`、`body_sha256` 三重哈希保护，不会导致当前版本出错。
- 问题原因：实现时按 32 位长度建模，依靠全文件哈希覆盖 `Z8M1` 头。
- 影响范围：当前固定版本无风险；未来更新上游模型并重算哈希表时，若误放未带 `Z8M1` 头的原始文件或错误格式文件，显式 `Z8M1` 校验能更早给出清晰错误。
- 复现方式：对照 `src/z8aio/pcnnp.py:144-175` 与 `refs/expeed7-models/measurement/pcnn.py:10-25`、`wrap.py:8-13`。
- 修复建议：将 `struct.unpack_from("<I", ...)` 改为 `<Q` 并修正注释；在 `derive_pcnnp()` 中补充 `raw[:4] == b"Z8M1"`、头内长度与双 CRC-32 校验；第 155 行两侧统一按 `spec.offset + spec.total` 检查越界。

### [Low] 17. `controller.py` 的 `_force_remove()` 可能改动父目录权限，`inspect_out()` 忽略不可读子目录，且 `isinstance(size, int)` 未排除布尔值

- 涉及文件：`src/z8aio_gui/controller.py:97, 104-108, 263`。
- 问题类型：健壮性 / 安全性 / GUI。
- 问题描述：第一，`_force_remove()` 对 `(target, target.parent)` 执行 `os.chmod(candidate, 0o700)`；当删除失败的目标正好是 `out_dir` 自身时，会尝试修改 `out_dir` 的父目录（即用户放 exe 的桌面或下载目录）的权限。第二，`inspect_out()` 用 `out_dir.rglob("*")` 统计文件数，Python 3.12 下对不可读子目录静默跳过，实测含不可读子目录的目录返回 `file_count=0`。第三，`controller.py:263` 用 `not isinstance(size, int)` 校验报告字段，未像 `release.py:102` 那样排除 `bool`（Python 中 `isinstance(True, int)` 为真）。
- 实际实现：实测 `edge12_inspect_out_unreadable_sub` 返回 `OutState(..., exists=True, is_dir=True, file_count=0)`。
- 问题原因：边界防御实现细节略显粗放。
- 影响范围：影响面小（Windows 上 `os.chmod` 仅影响只读属性位；`verification.json` 正常由 `run_build` 生成），但代码健壮性仍有提升空间。
- 复现方式：运行权限为 `0o000` 的子目录测试 `controller.inspect_out()`；检查 `src/z8aio_gui/controller.py:104-108, 263`。
- 修复建议：`_force_remove()` 仅在 `target.resolve() != out_dir.resolve()` 时修改 `target.parent` 权限；第 263 行改为 `not isinstance(size, int) or isinstance(size, bool)`；若需更准确统计非空目录，可在 `inspect_out()` 中结合 `os.walk(..., onerror=...)` 感知不可读子目录并提示用户。

### [Low] 18. 计划文档残留已删除函数名，且修改过的既有代码文件遗留少量 Ruff 静态告警

- 涉及文件：`docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md:15`、`src/z8aio/envelope.py:32`、`tests/test_compose.py:12, 69, 316, 339, 366, 379`。
- 问题类型：文档 / 注释 / 代码逻辑。
- 问题描述：第一，`docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md:15` 写着 `controller.py` 保留 `first_dropped_path` 接口，但该函数已在后续清理中移除。第二，对本轮修改过的全部 `.py` 文件执行 `ruff check`：所有新增文件零告警，但修改过的 `src/z8aio/envelope.py`（2 处）和 `tests/test_compose.py`（7 处）存在未使用导入（`DEFAULT_VERSION`、`fixtures`）、无效 `noqa: PLC0415`、未排序导入及 `subprocess.run` 缺少显式 `check=` 参数等 9 项告警（均为既有行遗留）。
- 实际实现：运行 `git diff --name-only 9de31778..d3744fa6 -- '*.py' | xargs .venv/bin/ruff check` 报 9 errors；`grep -rn first_dropped_path src scripts tests docs` 仅命中两份计划文档。
- 问题原因：计划文档为历史执行记录未同步微调；改动既有测试与模块时未顺手运行 `ruff`。
- 影响范围：不影响任何运行时行为。
- 复现方式：执行上述 `ruff check` 与 `grep` 命令即可复现。
- 修复建议：在 `2026-12-11-gui-toolkit-pyside6.md` 标注 `first_dropped_path` 已在评审后清理；顺手修复 `src/z8aio/envelope.py` 与 `tests/test_compose.py` 的 9 项 Ruff 告警。

### [Info] 19. 上游 `YCX81/expeed7-models` 已合并 3 个新提交（含 `PCNNP744_V4`），后续版本可评估跟进

- 涉及文件：`refs/expeed7-models`、`src/z8aio/pcnnp.py:29`、`BASELINE.md:14`。
- 问题类型：模型整合。
- 问题描述：本仓库当前将 `refs/expeed7-models` 固定在 `a42d18480b2ddc098610d267b046e715d3601661`（2026-12-10）。查询 GitHub API 可见上游 `main` 已有 3 个更新提交至 `ba7270a`（2026-12-11），包括 `3b058e7`（新增 `PCNNP744_V4`、`QDATA_VEH_V2/QDATA_ANI_V2` 并修订 `PCNNP 760` 说明）与五方阈值对照表。
- 实际实现：子模块固定策略本身合理且必要，未造成当前版本缺陷。
- 问题原因：上游仓库处于活跃迭代期且未打 tag/Release。
- 影响范围：仅涉及后续版本选型参考。
- 复现方式：请求 `https://api.github.com/repos/YCX81/expeed7-models/commits?per_page=5`。
- 修复建议：当前无需仓促升级；待 `04.06.p1` 完成真机基线验证后，再评估是否切到 `PCNNP744_V4`。

### [Info] 20. 对外正式发布前仍存在四项已登记但未完成的前置门禁

- 涉及文件：`BASELINE.md:14-15, 38`、`docs/release-assets.md:50-51, 134-151`、`docs/release-notes-v04.06.p1-draft.md:33-35`。
- 问题类型：其他 / 打包发布 / 模型整合。
- 问题描述：文档已诚实记录以下四项未完成前置条件，在公开发布前必须逐项落实：第一，`04.06.p1` 尚未在真实 Nikon Z8 相机上执行分阶段验证，五个模型检测效果未上机确认；第二，`expeed7-models` 仓库没有顶级 LICENSE 文件，模型权重再分发许可决策仍待权利人确认或维护者正式拍板；第三，7.5 MB 的 `04.06.p1` 补丁尚未重测 12/8 字节级 gram 残留；第四，`z8-qemu` 子模块提交 `ac940900` 尚未推送到 GitHub，新克隆仓库的开发者无法完整复现仿真验证。
- 实际实现：上述四项均已有文档记录，未虚报为已完成。
- 问题原因：维护者本轮阶段目标限定为「冻结与工具就绪，对外发布暂缓」。
- 影响范围：直接决定能否公开创建 GitHub Release。
- 复现方式：核对 `BASELINE.md` 与 `docs/release-assets.md` 第四节。
- 修复建议：按 `docs/plan-device-stages.md` 完成真机验证、补跑 `p1` 补丁 12/8 字节残留测量、明确权重分发授权状态，并在推送本仓库前同步推送 `z8-qemu` 分支。

### [Info] 21. GUI 文件名与主窗口未区分内嵌的固件版本，多版本发布时容易混淆

- 涉及文件：`src/z8aio_gui/__init__.py:8-9`、`src/z8aio_gui/app.py:326-327`、`docs/release-assets.md:7-9, 23`、`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md:85, 169`。
- 问题类型：GUI / 打包发布 / 一致性。
- 问题描述：GUI exe 内部固化了特定版本的固件补丁（当前为 `04.06.p1`，7.5 MB），但文件名固定为 `z8-modfusion-gui-v0.0.1-win64.exe`，且启动后在生成完成前界面任何位置都不显示目标固件版本号。
- 实际实现：这与 GUI 设计规格第 85 行和第 169 行一致（属维护者当前刻意决策），但与 `docs/release-assets.md:7-9`「产物文件名必须同源于冻结值」的整体发布约束略有张力。
- 问题原因：工具版本号与固件版本号解耦设计。
- 影响范围：用户电脑里同时存放多个 Release 下载的 exe 时无法凭文件名或打开后的界面一眼辨认对应哪一版固件。
- 复现方式：查看 `src/z8aio_gui/__init__.py:8-9` 与主窗口第一步界面。
- 修复建议：建议在正式发布版本中将固件版本体现在发布文件名或至少显示在帮助页中（例如 `z8-modfusion-gui-v04.06.p1-win64.exe` 或在帮助页副标题标注内嵌固件版本）。

### [Info] 22. `App` 关闭时未显式断开系统配色信号，且可补充底层运行时第三方许可说明

- 涉及文件：`src/z8aio_gui/app.py:234-236`、`scripts/build_gui_data.py:37-47`。
- 问题类型：GUI / 可维护性。
- 问题描述：`App.__init__` 将 `QApplication.styleHints().colorSchemeChanged` 连接到 `self.on_color_scheme_changed`，但 `closeEvent` 未显式 `disconnect`（在单窗口主程序退出时无害，在反复构造窗口的测试或自检场景中依赖 GC 回收才断开）。此外 Nuitka 打包产物内包含 `python313.dll`（PSF-2.0）、`libcrypto-3-x64.dll`（OpenSSL Apache-2.0）和 `zstandard`（BSD-3-Clause），若希望合规更完备可在帮助页或文档中附带说明。
- 实际实现：查看 `src/z8aio_gui/app.py:234-236, 876-897` 及 `z8aio_gui.dist` 实测文件列表。
- 问题原因：单窗口生命周期默认随进程结束释放；运行时基础依赖未全部列进许可文本目录。
- 影响范围：极低，属完善性建议。
- 复现方式：检查 `src/z8aio_gui/app.py:234-236` 与 `z8aio_gui.dist` 文件列表。
- 修复建议：在 `closeEvent` 接受关闭前安全断开 `colorSchemeChanged` 连接；按需在帮助页增加 Python/OpenSSL/zstandard 运行时归属简注。

## 4. 优化对焦模型整合审查结论

经对 `refs/expeed7-models` 子模块、`src/z8aio/pcnnp.py`、`src/z8aio/compose.py`、`build/inputs/stock_main.bi`、`build/base-r17/main.main`、`build/aio/main.main`、`build/aio/Z_8_AIO_0406p1.patch` 及 GitHub 上游仓库进行源码级与逐字节二进制核验，结论如下：

- 上游来源确认：`.gitmodules` 指向 `https://github.com/YCX81/expeed7-models.git`，本地子模块位于提交 `a42d18480b2ddc098610d267b046e715d3601661`，与 GitHub 仓库该提交完全一致。五个优化文件（`PCNNP700.BIN`、`PCNNP740.BIN`、`PCNNP744_V3_CAL.BIN`、`PCNNP750_CAL.BIN`、`PCNNP754.BIN`）的字节长度与 SHA-256 与上游 `MANIFEST.json`、`SHA256SUMS.txt` 及 `src/z8aio/pcnnp.py` 的 `MODELS` 表 100% 一致。
- 模型数据与固件定位核验：
  - 上游 `e7_weights/ipu/pcnnp_*.bin` 五个原厂参照文件经实测与本仓 `build/inputs/stock_main.bi` 在 `0x1ED0000`、`0x2090000`、`0x21B0000`、`0x2330000`、`0x2450000` 处的完整记录逐字节相同。
  - 直接解析 `stock_main.bi` 的资源 ID 表（`0x4B1E330`，按 20 字节条目依次映射 `700/710/720/740/750/760/744/754/770` 到索引 `0` 到 `8`）与区间表（`0x4B1E258`，24 字节条目给出每条记录的起始和结束 VA），证实五个文件偏移（`VA - 0x40160000`）与模型编号完全对应，无错位。
  - 五个优化文件均具有合法的 64 字节 `Z8M1` 头（魔数、body 长度、body CRC-32 与 header CRC-32 全部实测通过），去除前 64 字节后长度与原厂记录 body 逐字节相等（`1,300,972`、`1,165,636`、`1,543,726`、`1,130,110`、`1,540,550` 字节）。
  - 使用上游 `measurement/pcnn.py` 的 PCNN 命令流解析器实测解析 `build/aio/main.main` 中替换后的五段 body，全部解析至 body 末尾（无截断、无未知操作码），事件条数、事件偏移结构与输出张量描述均与原厂记录一致（`same_event_structure=True`，`same_outputs=True`）。
  - 五处记录头、尾部零填充字节（4、12、2、2、10 字节）、未替换的四条辅助模型记录（710、720、760、770）以及资源登记表（`0x4B1E258`、`0x4B1E330`）在 `stock`、`base-r17` 与 `aio` 三个镜像中完全一致，未受破坏。
- 整合逻辑与兼容性：写入步骤安排在 `compose()` 第 5d 步（Live 录音保护之后、身份与 Build ID 终写之前），经 `WriteSet` 等长互斥检查与 `_Reconciler.decide()` 对账落地，再经 `assert_all_applied()` 与第 6b 步单写者/覆盖审计、第 6c 步 RAM 别名检查、第 6 步 Build ID 盖章、第 7 步 `envelope.repack()` 重封。`audit_applied()` 改用 `numpy` int16 面板替代逐字节 Python `set`，实测与原语义等价且解决了 6.68 MB 模型写入导致的约 2 GB 内存膨胀问题。与 FENESTRA、spaf、card-wav、nraw、liveguard 各层零重叠冲突，并已通过 `nikon-fw-key-tool` 独立解包校验。
- 重复实现与配置分散：核心模型元数据集中定义在 `src/z8aio/pcnnp.py` 的 `MODELS` 表中（设计合理，无多份核心逻辑重复）；主要分散问题是文档与 GUI 帮助页中的署名/免责信息未统一（见问题 2 与问题 13）。
- 发现的问题：技术层面仅发现轻微防御增强项（问题 16：`<I` 改 `<Q`、`Z8M1` 头显式校验、`image` 侧按 `total` 判界）；合规与发布层面发现 GUI 帮助页遗漏署名/来源/未上机状态（问题 2）及用户指南遗漏 RdWing 署名（问题 13）。
- 尚未验证与不确定项：第一，`z8-qemu` 无 IPU 硬件仿真模型，无法在模拟器中验证 IPU 加载与推理行为（包括固件是否存在未发现的运行时懒校验）；第二，两个 CAL 权重（`744_V3_CAL`、`750_CAL`）按上游说明从未在真实相机上测试，所有指标均为离线 Z6III 阈值表测量，实际 Z8 真机对焦召回与误报表现仍未验证；第三，上游 `expeed7-models` 无顶级 LICENSE，权重派生自厂方固件数据，再分发法律授权尚未落地。

## 5. GUI 及独立发布能力审查结论

- 功能实现完整性：主窗口两步向导（选文件与拖放、生成并校验、结果卡片、打开输出目录、复制哈希、重新选择、主题跟随、GitHub 与帮助图标按钮）均有完整真实实现，不存在空壳控件或占位未接线功能。Windows 下 PySide6 自动化测试 73 项通过（1 项因 offscreen 无字体库跳过）。
- GUI 与底层逻辑一致性：GUI 没有重写补丁应用、身份校验或封包逻辑，而是直接调用 `z8aio.release.run_build()` 与 `load_manifest()`，保持了与 CLI 相同的固件校验标准和冻结产物。但两者衔接方式存在明显耦合问题（工作线程修改全局 `sys.stdout/stderr` 抓取 `[n/6]` 文本、失败信息被吞掉、以及 `write_fenestra()` 失败与 `run_build()` 产物状态割裂，见问题 4 和问题 9）。
- 摆脱原始开发环境依赖与干净环境实测：已将 `build/gui/z8-modfusion-gui-v0.0.1-win64.exe`（27,961,344 字节，SHA-256 `140d1596…`）复制到隔离的 Windows 临时目录，将 `PATH` 裁剪为仅保留 `C:\Windows\System32;C:\Windows`（无 Python、无 uv、无 MSVC、无仓库路径），设置恶意 `Z8AIO_GUI_DATA` 并从其他工作目录分别以绝对路径、相对路径和 `PATH` 裸文件名运行 `--verify-bundle`。实测全部退出码 0：程序正确忽略了外部 `Z8AIO_GUI_DATA`、仅使用内嵌数据目录，正确定位到 exe 所在目录的 `out`，加载 Qt/SVG 图标与 `z8cardwav` `input.json` 成功，并在无开发环境条件下端到端生成了 SHA-256 为 `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511` 的精确冻结固件包。
- 构建与打包可靠性：Nuitka 单文件打包与 `zstandard` 压缩有效，Qt 插件裁剪清单经 `z8aio_gui.dist` 核实（60 个文件，78.46 MB 未压缩，不含 `opengl32sw.dll`、TLS 插件与多余图片格式）。但构建脚本存在实质性缺陷（问题 3）：把 `src/z8aio` 的 24 个开发专用逆向模块一并编译进了 `z8aio_gui.dll`，整目录复制了 `refs/z8-card-wav`，且未校验 `build/gui-data` 是否与仓库当前清单一致，也未校验 `source-manifest.json` 哈希，且编译后不清理 `%TEMP%\z8modfusion-gui-build`。
- 独立发布包缺陷汇总：问题 1（首页文档缺失 GUI）、问题 2（帮助页遗漏模型署名/未上机声明/Octicons MIT 许可）、问题 3（打包范围失控与防过期检查缺失）、问题 4（`write_fenestra` 失败遗留 `PASS` 半成品）、问题 7（底层生成 1.75 GB 峰值内存）、问题 8（未按大小快速拒绝大文件）、问题 9（标准流劫持与失败信息缺失）、问题 10（关闭竞态与无 Qt 兜底报错）。
- 未验证项：未在全新未安装 Visual C++ Redistributable 的纯净 Windows 10/11 虚拟机中测试 exe 启动（本机宿主已装 MSVC，但已确认 `z8aio_gui.dist` 已随带 `vcruntime140.dll`、`vcruntime140_1.dll` 与 `msvcp140*.dll`）；未做真实桌面高 DPI 视觉截屏与手工拖放验收。

## 6. 架构、健壮性与可维护性审查结论

### 发现的结构性问题（必须修复或强烈建议重构）

1. 打包边界与模块白名单失配（问题 3）：`release.py` 已明确维护 `KIT_SRC_MODULES` 与 `KIT_CARDWAV_FILES`，但 `build_gui_exe.ps1` 绕过这份白名单，导致开发期逆向代码泄漏进用户桌面程序。
2. GUI 与核心模块间缺少结构化进度与结果接口（问题 9）：双方属于同一代码库，却通过修改全局 `sys.stdout/stderr` 抓取文本再读回磁盘 JSON 通信，既影响线程安全又削弱错误表达。
3. 用户侧生成流程内存与计算冗余严重（问题 7）：三次构造 99 MB `z8cardwav.envelope.Package`、多次重复哈希 99 MB 文件、204 万条补丁记录经历 `bytes -> hex dict -> bytes tuple` 双份展开，造成 1.75 GB 峰值内存占用。
4. 失败隔离与异常边界不完整（问题 4、5、6、11）：`write_fenestra` 失败遗留 `PASS` 报告、`write_report` 在成功路径误入 `FAIL` 分支、读文件缺少 `OSError` 保护、`parse_patch` 解压上限被 `flush()` 绕过、CLI 未阻止 `--force` 覆盖输入文件。
5. 单一事实原则违反（问题 12）：输出文件名（`compose.py:560`）、GUI 名称/版本（`__init__.py` vs `.ps1`）、许可清单（`build_gui_data.py` vs `resources.py`）、原厂文件名（`app.py`）和版本号（`_kit_readme`）在多处各自硬编码。

### 整体架构正面评价与可测试性

- 职责分层清晰：`z8aio_gui` 将资源定位（`resources.py`）、无界面流程控制（`controller.py`）、配色主题（`theme.py`）、自绘控件（`widgets.py`）与窗口接线（`app.py`）拆分合理，未出现过度设计或循环依赖，核心逻辑完全可脱离 GUI 单独进行单元测试。
- 构建依赖隔离规范：GUI 构建专用依赖独立放在 `tools-src/gui-build/`（`pyproject.toml` + `uv.lock`），未污染主仓库开发依赖，且不包含 `numpy`。
- 测试基础扎实：对 `pcnnp.py`、`release.py`、`controller.py`、`resources.py` 与 `app.py` 均编写了覆盖正常路径、边界与异常分支的自动化测试，未发现虚假断言。

### 单纯改进建议（推荐或可选优化）

- 推荐重构：为 `z8aio.release.run_build()` 增加可选进度回调，取消 `controller.py` 对 `sys.stdout/stderr` 的劫持；复用已解码的 `stock_pkg` 并流式应用二进制补丁记录，将峰值内存从 1.75 GB 降至约 500 MB；让 `build_gui_exe.ps1` 直接读取 `KIT_SRC_MODULES`、`KIT_CARDWAV_FILES` 与 `z8aio_gui` 版本常量。收益高、行为兼容性风险低。
- 可选优化：清理 `release.py` 死函数 `_record_len` 与重复的 `_apply_records`（问题 14）；合并 `__main__.py` 与 `app.py` 启动时的重复主题应用（问题 15）；给 `pcnnp.py` 增加 `Z8M1` 头显式校验并改为 `<Q` 解包（问题 16）；在 `App.closeEvent` 断开 `colorSchemeChanged` 信号（问题 22）。

## 7. 注释与文档专项审查结论

本次审查逐一核对了 16 份变更文档与全部新增/修改代码中的文件头、Docstring、行内注释和用户提示文案，结论如下：

- 遗漏必要文档（必须修复）：
  - `README.md:57-94, 112-155` 完全未介绍独立 GUI 工具，未给出 Windows GUI 下载/运行入口、许可声明与文档导航链接（问题 1）。
  - `docs/release-notes-v04.06.p1-draft.md:1-40` 完全未列出 `z8-modfusion-gui-v0.0.1-win64.exe`（问题 1）。
  - `src/z8aio_gui/app.py:76-135` 帮助页遗漏 `expeed7-models` 的 YCX81/RdWing 署名、上游链接、厂方固件派生事实、未上机验证警示、第三方固件风险提示，以及 Primer Octicons MIT 许可（问题 2）。
- 流程矛盾与错误描述（必须修复）：
  - `docs/release-user-guide.md:55` 建议 GUI 用户跳过第二到第四节，与第 37 行「原厂包获取见第三节」矛盾，并导致 GUI 用户跳过 `SHA256SUMS.txt` 校验（问题 1）。
  - `docs/release-user-guide.md:127-133` 与 `docs/release-assets.md:181, 187` 对套件 zip 解压后的顶层目录名描述矛盾（`z8-modfusion-kit-v04.06.p1/` vs `kit/`）（问题 13）。
  - `docs/release-user-guide.md:18` 遗漏 RdWing 署名；第 67 行与第 285 到 295 行对 `verification.json` 是否拷入卡根表述不统一（问题 13）。
  - `docs/release-assets.md:38` 对 GUI 内置内容列举不完整，漏写 `src/z8aio` 与 `refs/z8-card-wav`（问题 13）。
  - `src/z8aio_gui/app.py:61` 关闭确认提示称「退出后未完成的产物会在下次生成时删除」，与后台线程实际继续跑完写盘的行为有偏差（问题 10）。
- 过时或失真注释（建议一并清理）：
  - `src/z8aio/release.py:522, 558, 563` 仍残留 v1 时代的「预编译 MAIN」「pre-compiled main」「manifest main」说法；第 1084 行称 `_apply_records` 供 `apply_patch` 复用但实际未复用（问题 14）。
  - `src/z8aio/pcnnp.py:129`、`docs/analysis/pcnnp-r17.md:10`、`docs/superpowers/specs/2026-12-11-pcnnp-models-design.md:46` 将 64 位长度字段描述为 `LE32`（问题 16）。
  - `docs/analysis/gui-exe-build.md:3` 构建日期停留在 `2026-12-11`，未更新为最终产物构建日期 `2026-12-12`（问题 13）。
  - `docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md:15` 仍列出已删除的 `first_dropped_path`（问题 18）。
- 重复事实维护：`release-manifest.json`、`BASELINE.md`、`README.md`、`docs/release-user-guide.md`、`docs/release-assets.md`、`docs/release-notes-v04.06.p1-draft.md`、`docs/analysis/pcnnp-r17.md` 及多个测试文件均存在哈希与版本号副本。其中用户指南与资产清单的冻结哈希已有 `tests/test_release_tool.py:1220` 自动化核对，当前各处哈希数值经核验全部一致。

## 8. 测试与验证结果

本次审查在只读前提下于 WSL2 Ubuntu 26.04（Python 3.12.13）及 Windows 11 宿主执行了以下实测，严格区分实测通过、实测暴露问题与未执行项目：

| 验证项 | 执行命令或方法 | 环境 | 结果 | 说明 |
|---|---|---|---|---|
| 改动文件 Ruff 静态检查 | `git diff --name-only 9de31778..d3744fa6 -- '*.py' \| xargs .venv/bin/ruff check` | WSL2 | 发现 9 项告警 | 新增文件 0 告警；9 项全部位于修改过的既有文件 `envelope.py`（2）和 `test_compose.py`（7） |
| 全仓非慢速自动化测试 | `uv run pytest -m 'not slow' -v` | WSL2 | 通过（184 passed, 1 skipped） | 耗时 199.8 秒；1 项跳过为 `test_gui_app.py`（WSL 未装 PySide6） |
| 核心变更模块全量测试（含 slow） | `uv run pytest tests/test_pcnnp.py tests/test_identity.py tests/test_gui_data.py tests/test_gui_controller.py tests/test_release_tool.py -q` | WSL2 | 通过（123 passed） | 耗时 176.2 秒，覆盖真实 `compose()`、`build_kit()`、无泄露测量与真实原厂包构建 |
| 合成器全量测试（含独立解包） | `uv run pytest tests/test_compose.py -q` | WSL2 | 通过（17 passed） | 耗时 72.3 秒，含双跑确定性、单写者审计与 `nikon-fw-key-tool` 独立解包 |
| Windows PySide6 GUI 自动化测试 | `QT_QPA_PLATFORM=offscreen uv run --project <stage>/tools-src/gui-build python -m pytest tests/test_gui_app.py -rs -q` | Windows 11 | 通过（73 passed, 1 skipped） | 耗时 3.16 秒；1 项跳过为 `test_hash_lines_are_not_clipped`（offscreen 无字体库） |
| 干净环境独立 exe 运行验证 | 将 `build/gui/z8-modfusion-gui-v0.0.1-win64.exe` 复制到隔离 `%TEMP%` 目录，清空 `PATH` 仅留系统目录，注入恶意 `Z8AIO_GUI_DATA`，分别从不同 CWD 以全路径、相对路径及 `PATH` 裸名执行 `--verify-bundle` 及 `--stock` | Windows 11 | 通过（3 组均退出码 0） | 四项（资源、界面、z8cardwav、生成）全 PASS，生成包哈希为 `2d923ca9…`，外部 `Z8AIO_GUI_DATA` 被忽略，`out` 始终指向 exe 同目录 |
| PCNNP 二进制与资源表深度核验 | Python 脚本比对 `refs/expeed7-models`、`stock_main.bi`、`base-r17/main.main`、`aio/main.main`、资源表 `0x4B1E258`/`0x4B1E330`、`Z8M1` 双 CRC 及 `measurement/pcnn.py` 命令流解析 | WSL2 | 通过 | 五模型偏移、长度、表项、命令流结构、头与零填充尾、哈希 100% 匹配 |
| 静态资源与图标文件核验 | 核验 `assets/app.ico`、`assets/LICENSE-*.txt`、`build_gui_exe.ps1` UTF-8 BOM、6 个 FENESTRA 文件 SHA-256、本地构建产物 SHA-256 | WSL2 | 通过 | `app.ico` 含 5 档尺寸，`.ps1` 含 UTF-8 BOM，所有文件哈希与文档和清单一致 |
| 边界异常与性能实测 | 在 `/tmp/opencode/` 运行 13 项边界探测与 `run_build` 内存/耗时剖面 | WSL2 | 实测暴露多项问题 | 证实问题 4、5、6、7（峰值 RSS 1,748 MB）、8、14、17 |
| Nuitka 编译产物构成核验 | 检查 `%TEMP%\z8modfusion-gui-build\dist\z8aio_gui.build` 与 `z8aio_gui.dist` | Windows 11 | 实测暴露问题 3 | 证实 24 个开发专用 `z8aio` 模块被编入 `z8aio_gui.dll`（8.27 MB），`dist` 共 60 文件 |
| `tests/test_smoke.py`（z8-qemu 冒烟） | 未执行 | 无 | 未执行 | 本次只读审查未重跑 QEMU 仿真；仓库记录 2026-12-11 已过 208 项检查 |
| 从零重跑 `scripts/build_gui_exe.ps1` | 未执行 | 无 | 未执行 | 为保持环境只读未重编，已通过检查现有构建产物与干净环境运行验证 |
| 真实 Nikon Z8 相机刷写与对焦实测 | 无法验证 | 无真机 | 无法验证 | 无硬件环境，且 `z8-qemu` 无 IPU 模型 |
| 纯净未装 VC++ 运行库的 Windows 桌面交互实测 | 无法验证 | 宿主已装 MSVC | 无法验证 | 高 DPI 文本截断与 SmartScreen 提示未实测 |
| macOS CLI 实测 | 无法验证 | 无 macOS | 无法验证 | 仅验证代码为纯 Python 标准库 |

## 9. 修复优先级与建议

按风险与收益排序，建议分三个批次修复：

### 第一批次（合并与发布前必须修复）

1. 修复 GUI 帮助页与许可打包缺失（问题 2）：补齐 `expeed7-models` 上游地址、YCX81 与 RdWing 署名、厂方固件派生说明、未上机验证声明与风险提示，并将 Primer Octicons MIT 许可文本纳入内嵌许可目录。
2. 修复 `README.md`、`docs/release-notes-v04.06.p1-draft.md` 与 `docs/release-user-guide.md` 的 GUI 文档缺失及跳步矛盾（问题 1、问题 13）：让普通用户从仓库首页即可直接看到并正确使用独立 GUI，且不漏掉原厂包获取和 `SHA256SUMS.txt` 校验；同步修正套件 zip 顶层目录命令。
3. 收紧 `scripts/build_gui_exe.ps1` 打包范围与前置校验（问题 3）：只复制并编译 `KIT_SRC_MODULES` 的 4 个模块和 `KIT_CARDWAV_FILES` 指定的 `z8cardwav` 文件，增加清单一致性、补丁/卡文件/许可齐全性及 `source-manifest.json` 校验，消除静默打包旧数据的隐患并缩减 exe 体积。
4. 修复 `controller.generate()` 在 `write_fenestra()` 失败时遗留 `PASS` 半成品的缺陷（问题 4）：统一错误返回并在失败时清理不完整输出，避免用户把缺卡文件的半成品拷入存储卡。

### 第二批次（强烈建议在发布前修复）

5. 修复 `release.py` 的安全与异常处理漏洞（问题 5、6、11）：修正 `parse_patch()` 中 `decompressor.flush()` 绕过解压上限的问题与 `_decode_varuint` 位宽限制；把成功路径的 `write_report()` 移出 `try/except ReleaseError`；补齐读输入与清单的 `OSError` 处理；禁止 `run_build()` 覆盖输入文件，并将临时文件改为唯一命名加 `fsync`。
6. 消除用户侧生成的 1.75 GB 内存峰值与三重解包冗余（问题 7）：复用 `load_stock` 已解码的 `stock_pkg`（一次解包替代三次），避免对 204 万条补丁记录做无意义的 `bytes -> hex -> bytes` 双份展开，显著降低普通用户电脑的内存压力和耗时。
7. 改进 GUI 输入校验、错误展示、关闭竞态与无 Qt 启动兜底（问题 8、9、10）：`check_input()` 先按文件大小短路拒绝非 99,051,117 字节文件并捕获 `OSError`；为 `run_build()` 增加向后兼容的进度回调参数替代全局 `sys.stdout/stderr` 劫持，并向用户展示具体失败原因；修复 `closeEvent` 弹窗竞态与文案，增加 Win32 `MessageBoxW` 启动报错兜底。
8. 治理 SSOT 重复定义（问题 12）：修复 `compose.py:560`、`release.py:1406`、`app.py:46, 121, 125` 硬编码，统一 GUI 版本元数据与许可清单来源。

### 第三批次（低风险清理与发布门禁跟进）

9. 清理低优先级代码与注释瑕疵（问题 14、15、16、17、18）：删除 `_record_len`、修正过时 v1 文案、`<I` 改 `<Q` 并补充 `Z8M1` 头校验、移除重复 `apply_palette` 调用、清理 `build_gui_exe.ps1` 临时构建目录并修复 9 项 Ruff 告警。
10. 在对外公开发布前，完成已登记的四项前置门禁（问题 20）：`04.06.p1` 真机分阶段验证、权重再分发授权确认、`p1` 补丁 12/8 字节残留重测与 `z8-qemu` 子模块推送。

## 10. 最终评审结论

结论：Request Changes

依据如下：

1. 本轮改动的核心技术底座表现扎实：优化对焦模型的五段二进制替换准确无误，补丁生成与重封校验链路严密，独立 Windows GUI exe 在无开发环境的隔离实测中能够端到端生成精确冻结的升级包，全部 397 项实测自动化用例（WSL 非慢速 184 项 + 变更模块慢速与常规 123 项 + `test_compose.py` 17 项 + Windows PySide6 GUI 73 项）全部通过。
2. 但本轮改动存在 4 项 High 问题与 9 项 Medium 问题尚未解决，直接影响普通用户上手、开源与署名合规、打包产物纯净度以及异常场景下的可靠性：仓库首页与发布说明遗漏独立 GUI 入口（问题 1），独立 GUI 违背项目自身的模型署名与未上机声明要求且漏带 Octicons MIT 许可（问题 2），GUI 打包脚本将 24 个开发专用逆向模块编入用户 exe 且未防数据过期（问题 3），`write_fenestra()` 异常时残留带 `PASS` 报告的不完整输出（问题 4），同时 `release.py` 与 `controller.py` 还存在解压上限绕过（问题 5）、报告写盘与权限异常处理缺陷（问题 6）、1.75 GB 内存峰值（问题 7）和大文件阻塞（问题 8）等问题。
3. 此外，即使完成上述代码与文档修改，对外公开创建 `v04.06.p1` Release 前仍须注意以下本次未能验证的关键事项：`04.06.p1` 尚未在真实 Nikon Z8 相机上验证刷写与五模型检测表现，纯净无 MSVC 运行库环境的 Windows 桌面 GUI 交互及高 DPI 视觉尚未在真机虚拟机复核，`tests/test_smoke.py` 未在本次审查中重跑，且 `p1` 补丁 12/8 字节残留重测与 `expeed7-models` 权重再分发许可决策仍待完成。建议按第九节修复第一、二批次问题并重编自检 GUI exe 后再行复审合入。
