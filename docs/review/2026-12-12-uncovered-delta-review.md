# Nikon Z8 ModFusion 未覆盖增量变更独立评审报告（d3744fa..e6971a4）

审查日期：2026-12-12。
评审模型：GLM-5.4 max。
评审基线与对象：针对第一轮审查结束后（`d3744fa6eed4f5590c7d18b5ad1349d98e6a300d` 之后）落入主分支的 19 个提交（`d3744fa6eed4f5590c7d18b5ad1349d98e6a300d..e6971a465632788d99b676bbd85a0c8107f08185`，涉及 25 个文件），结合本轮修复合入后的最新代码状态（`82561eb` / `f853ed3`）进行只读全面评审。

## 1. 审查范围与总体结论

本次评审覆盖以下四部分内容：

1. 新版四页帮助窗口与独立许可弹窗：`src/z8aio_gui/help_window.py`（1,440 行）、`src/z8aio_gui/app.py` 接线与 `tests/test_gui_app.py`。
2. 主题配色与内嵌字体：`src/z8aio_gui/theme.py`、`src/z8aio_gui/__init__.py`、`src/z8aio_gui/__main__.py`、`src/z8aio_gui/resources.py`、`scripts/build_gui_data.py`、`assets/LICENSE-Sarasa-OFL-1.1.txt`、`assets/LICENSE-Octicons-MIT.txt`、`assets/README.md` 及 `tests/test_gui_data.py`。
3. 用户优先文档体系与真机验证记录：`README.md`、`docs/release-user-guide.md`、`docs/feature-catalog.md`、`BASELINE.md`、`docs/analysis/pcnnp-r17.md`、`docs/release-assets.md`、`docs/release-notes-v04.06.p1-draft.md`、`docs/analysis/gui-exe-build.md` 及配套设计规格与实施计划。
4. 跨模块与许可一致性：`src/z8aio/release.py`（`_kit_readme` 与套件组装）、12 份随包许可原文与上游子模块声明文件。

问题统计与评审结论：

- Critical：0 项
- High：1 项
- Medium：6 项
- Low：4 项
- Info：3 项
- 评审结论：Request Changes

新版帮助窗口、独立许可弹窗、12 份内嵌许可集中管理与内嵌字体机制整体实现扎实，代码风格清晰，测试覆盖核心交互。当前存在 1 项 High 级跨产物状态冲突（命令行套件 `README.txt` 与同包用户指南直接矛盾且章节号失效）以及 6 项 Medium 级问题，建议在下一轮修复后合并或发布。

## 2. 详细问题清单

### [High] H1. 命令行套件 README 模板仍声明 04.06.p1 与模型未上机验证，且风险提示章节号已失效

- 涉及文件：`src/z8aio/release.py:1804, 1815-1826, 1927-1928, 1938`、`tests/test_release_tool.py:1438-1446`、`docs/release-user-guide.md:5, 103-134`、`docs/release-assets.md:160-163`
- 问题类型：跨文档一致性 / 发布产物准确性
- 问题描述：`build_kit()` 会把 `_kit_readme()` 生成的 `README.txt` 与仓库内的 `docs/release-user-guide.md` 一同放进 `z8-modfusion-kit-v04.06.p1.zip`。当前 `README.txt` 仍写着 04.06.p1 和模型未在相机上验证，与同包里的 `docs/release-user-guide.md` 直接矛盾；同时 `README.txt` 把刷写风险指引到「第五、六节」，但指南改版后对应内容已移到第六、七节，命令行用法已移到第八节。
- 实际实现：`src/z8aio/release.py:1818-1819` 写出「检测效果未在相机上验证；本版本（04.06.p1）尚未做真机验证」，第 1826 行写「详见 docs/release-user-guide.md 第五、六节」；同包 `docs/release-user-guide.md:5` 写着 04.06.p1 与五类主体识别模型均已通过真机验证。`tests/test_release_tool.py:1446` 仍断言 `"未在相机上验证" in text`。
- 问题原因：文档同步批次重写了 `docs/release-user-guide.md` 但未改动代码文件，只在 `docs/release-assets.md:160-163` 登记待办，且遗漏了章节号漂移。
- 影响范围：使用命令行套件的用户在同一压缩包内会看到互相矛盾的验证结论并找错风险章节。
- 修复建议：更新 `src/z8aio/release.py:_kit_readme`，同步真机验证结论（保留 YCX81 / RdWing 署名及权重派生自厂方固件数据的说明），将风险指引改为第六、七节，用法指引明确指向第八节，并同步更新 `tests/test_release_tool.py::test_kit_readme_attributes_model_weights` 与 `docs/release-assets.md:160-163`。

### [Medium] M1. `docs/feature-catalog.md` 第 46 行上游提交哈希截断损坏，链接 404

- 涉及文件：`docs/feature-catalog.md:45-47`、`BASELINE.md:11`
- 问题类型：文档准确性 / 死链
- 问题描述：`docs/feature-catalog.md:46`「单点 AF 双框显示」来源链接使用了错误的 30 位哈希 `f1f6ac97fc7eff3b04b04f1b6c1f5f6`（GitHub 返回 404），正确 40 位哈希应为 `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0`。
- 修复建议：修正第 46 行哈希，并在测试中校验 `docs/feature-catalog.md` 引用的上游提交哈希与 `BASELINE.md` 一致。

### [Medium] M2. `LicenseDialog` 头部组件名未开启自动换行，最小宽度 520px 下长组件名溢出

- 涉及文件：`src/z8aio_gui/help_window.py:523, 535-553, 1231`、`tests/test_gui_app.py:2609-2648`
- 问题类型：GUI 布局 / 边界鲁棒性
- 问题描述：`help_window.py:538-546` 的 `self._header_name` 未开启 `setWordWrap(True)` 且子布局无弹性分配。按实有内嵌字体 `SarasaUiSC-Bold.ttf` 96 DPI 实测，最长组件名 `z8-single-point-subject-detection` 使头部最小总宽达 529.7 像素，超过 520 像素下限（现有测试只测了 `fenestra-z8`）。
- 修复建议：为 `self._header_name` 和 `self._header_doc` 开启 `setWordWrap(True)`，将 `header.addLayout(header_text, 1)` 设为弹性拉伸并去掉冗余 `addStretch(1)`，补充 `spaf` 组件最小宽度测试。

### [Medium] M3. `docs/release-assets.md` 中 `fenestra-card-files.zip` 打包清单与步骤遗漏 `EXCEPTIONS.md`

- 涉及文件：`docs/release-assets.md:89, 208-210`、`refs/fenestra-z8/LICENSE-Z8.md`、`refs/fenestra-z8/EXCEPTIONS.md`
- 问题类型：许可合规 / 跨文档一致性
- 问题描述：GUI exe 已按上游 `LICENSE-Z8.md` 要求内嵌 `fenestra-EXCEPTIONS.md`，但 `docs/release-assets.md:89` 和第 208 到 210 行对独立 `fenestra-card-files.zip` 仍只列出 `LICENSE`、`LICENSE-Z8.md` 和 `NOTICE`。
- 修复建议：在 `docs/release-assets.md:89` 与第 208 到 210 行将 `EXCEPTIONS.md` 加入 `fenestra-card-files.zip` 必附清单。

### [Medium] M4. 拷卡步骤在「复制 `out` 全部内容」与「只复制 `.bin` 和 `FENESTRA/`」之间前后矛盾

- 涉及文件：`README.md:32`、`docs/release-user-guide.md:61-74, 83, 87-99`、`src/z8aio_gui/app.py:55-57`、`src/z8aio_gui/help_window.py:1124-1129`
- 问题类型：用户操作说明一致性
- 问题描述：`README.md:32` 与 `docs/release-user-guide.md:83` 让用户复制 `out` 文件夹的「全部内容」（会带入 `verification.json`），而同文档第 87 到 99 行卡目录树、GUI 完成弹窗和帮助页刷机步骤均只写 `.bin` 和 `FENESTRA/`。
- 修复建议：将 `README.md:32` 和 `docs/release-user-guide.md:83` 统一为复制升级包 `.bin` 和 `FENESTRA` 文件夹，`verification.json` 留在电脑核查即可。

### [Medium] M5. 两处跨文档指引指向的目标文档不包含所称内容（CAL 离线数字与 `04.06.p0` 回退说明）

- 涉及文件：`docs/release-user-guide.md:119, 122-132`、`README.md:43`、`docs/feature-catalog.md:68-72`、`docs/analysis/pcnnp-r17.md:42-55`、`docs/release-notes-v04.06.p1-draft.md:11, 17, 38`
- 问题类型：文档导航准确性 / 跨文档一致性
- 问题描述：`docs/release-user-guide.md:119` 与 `README.md:43` 把 CAL 离线测量取舍指向 `docs/feature-catalog.md`，但该文件不含离线测量数字（实际在 `docs/analysis/pcnnp-r17.md` 第五节）；`docs/release-notes-v04.06.p1-draft.md:38` 称 `04.06.p0` 回退方式以用户指南为准，但新版 `docs/release-user-guide.md` 全文未提及 `04.06.p0`。
- 修复建议：将 CAL 取舍链接指向 `docs/analysis/pcnnp-r17.md`，并在 `docs/release-user-guide.md` 第七节补入 `04.06.p0` 回退说明或同步修正发布说明草稿指向。

### [Medium] M6. `--verify-bundle` 打包自检未构造 `HelpWindow` / `LicenseDialog`，也未校验内嵌字体实际注册成功

- 涉及文件：`src/z8aio_gui/__main__.py:61-95`、`src/z8aio_gui/app.py:127`、`src/z8aio_gui/theme.py:183-196`、`docs/analysis/gui-exe-build.md:133-137`
- 问题类型：打包验收覆盖 / 运行期健壮性
- 问题描述：`_verify_bundle` 只检查主窗口和两个图标，不构造 `HelpWindow` / `LicenseDialog`，也不验证 12 份许可读取和内嵌 Sarasa UI SC 字体实际注册成功。
- 修复建议：在 `_verify_bundle` 中不开窗口构造并关闭一次 `HelpWindow` 与 `LicenseDialog`，核验 12 份许可均可正常按 UTF-8 读出；在非 offscreen 平台额外断言 `Sarasa UI SC` 已出现在 `theme.body_families()` 中。

### [Low] L1. `README.md` 许可证段遗漏 GUI 内嵌字体 Sarasa Gothic（SIL OFL 1.1）

- 涉及文件：`README.md:65`、`src/z8aio_gui/__init__.py:45, 50-53`、`docs/release-assets.md:38, 92`
- 问题描述：`README.md:65` 列出了 Qt/PySide6 LGPLv3 与 Octicons MIT，漏记内嵌的 Sarasa Gothic（SIL OFL 1.1）。
- 修复建议：在 `README.md:65` 末尾补充 Sarasa Gothic（Sarasa UI SC）的 SIL OFL 1.1 说明。

### [Low] L2. 字体加载成功路径与 `load_resources()` 缺失许可/字体场景缺少自动化测试

- 涉及文件：`tests/test_gui_app.py:2700-2714`、`tests/test_gui_data.py:453-464, 515-531`、`src/z8aio_gui/theme.py:183-231`
- 问题描述：`test_body_font_prefers_sarasa_then_yahei_and_keeps_code_mono` 未用 mock 覆盖 `load_embedded_fonts` 成功注册、去重和 `body_families()` 排序；`tests/test_gui_data.py` 未测试 `load_resources()` 缺少许可文件或字体文件抛出 `ResourceError`。
- 修复建议：在 `tests/test_gui_app.py` 用 monkeypatch 覆盖字体注册成功与去重路径；在 `tests/test_gui_data.py` 补齐缺失许可与缺失字体单测。

### [Low] L3. `scripts/build_gui_data.py` 注释失效、校验前先清空输出目录，且构建文档缺少字体前置准备说明

- 涉及文件：`scripts/build_gui_data.py:47-48, 59-62, 81-116`、`docs/analysis/gui-exe-build.md:13-16, 33-41`、`BASELINE.md`
- 问题描述：`scripts/build_gui_data.py:48` 注释仍指向已删除表格的 `docs/release-user-guide.md`；`build_data()` 在校验输入前先执行 `shutil.rmtree(out_dir)`；构建文档与 `BASELINE.md` 未列出 `SarasaUiSC-TTF-1.0.44.7z` 下载来源与预期 SHA-256。
- 修复建议：更新注释指向 `docs/release-assets.md`，将 `shutil.rmtree(out_dir)` 移至输入校验全部通过之后，并在构建文档补齐字体前置准备步骤。

### [Low] L4. `HelpWindow` 功能检索、`LicenseDialog` 搜索栏交互与浅色导航栏对比度细节

- 涉及文件：`src/z8aio_gui/help_window.py:564-590, 951, 992, 1348-1355`、`src/z8aio_gui/theme.py:59, 74, 78, 412-416`、`docs/analysis/gui-exe-build.md:242`
- 问题描述：`filter_features()` 未搜索 `group.source_label` 和 `group.note`；`LicenseDialog._search_edit` 未开清除按钮且删空时残留未找到提示；`theme.py` 缺 `QScrollBar:horizontal` 规则；浅色导航栏 `hint` (`#6b6b6b`) 在 `rail` (`#ebebeb`) 上对比度为 4.47:1，略低于记录的 4.8:1。
- 修复建议：将 `source_label` 和 `note` 并入检索；为 `_search_edit` 开启清除按钮并在清空时重置状态提示；补齐横向滚动条规则并微调浅色 `hint` 色值（如 `#666666`）。

### [Info] I1 到 I3

- I1：内嵌完整 Sarasa UI SC TTF 使单文件 exe 增重约 18.9 MB，但免去字体子集化工具链与 SIL OFL 1.1 命名复杂度，属合理权衡。
- I2：`__main__.py:171` 与 `app.py:127` 重复调用幂等的 `load_embedded_fonts()`，`help_window.py:495` 硬编码「六类共 30 项」，`docs/superpowers/specs/2026-12-11-gui-toolkit-design.md:72, 140` 修订注记停在「11 份」。
- I3：`refs/z8-single-point-subject-detection/NOTICE` 为 `data/` 目录研究免责声明，本发布不含该目录，不纳入 12 份内嵌许可属合理取舍。

## 3. 修复优先级建议

1. 第一优先级：修复 H1（同步 `_kit_readme`、测试与 `release-assets.md`）、M3（`fenestra-card-files.zip` 补 `EXCEPTIONS.md`）、M4（统一拷卡说明）。
2. 第二优先级：修复 M1（修正 `docs/feature-catalog.md:46` 死链哈希）、M5（修正 CAL 取舍与 `04.06.p0` 回退指向）、M2（`LicenseDialog` 头部换行与 `spaf` 最小宽度测试）、M6（`--verify-bundle` 覆盖帮助窗与字体注册，并在改动 GUI 源码后重编验证 exe）。
3. 第三优先级：完成 L1 到 L4 清理与测试补强。
