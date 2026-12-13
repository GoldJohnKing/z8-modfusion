# 自定义主体识别模型功能设计

日期：2026-12-14。状态：已批准（采纳方案 A 独立折叠卡片与可交互预览样式）。

## 1 意图与动机

让用户在固件生成工具（GUI）中按需选择打包进固件的主体识别模型版本，并在不展开高级设置时保持零额外操作。

上游仓库 YCX81/expeed7-models 针对鸟类（PCNNP 744）和车辆（PCNNP 750）提供了多个取向不同的优化版本，不同拍摄场景有切换需求。为全部 5 类模型提供「原厂」选项，也能让用户在遇到不适应的优化模型时单独回退该类别，同时保留其他全部修改。通过内嵌上游评测说明与对比图，用户可以在工具内直接了解各版本差异，不必反复翻查上游文档。

## 2 目标、非目标与反目标

目标：

1. 将子模块 `refs/expeed7-models` 升级到上游提交 `ba7270a`（引入 `PCNNP744_V4.BIN` 与最新评测图表）。
2. 将预编译补丁拆分为「基础功能补丁（不修改 5 个原厂 PCNNP 模型，约 740 KB）」与「9 个独立 IPU 优化模型文件」，用户选「原厂」时直接跳过该类模型的写入。
3. 预计算全部 120 种模型组合的 Build ID、合成 MAIN 哈希与最终升级包 SHA-256，生成映射表并随 GUI 数据目录分发，实现全组合端到端强校验。
4. 在 GUI 第一步页面底部新增默认折叠的「自定义主体识别模型」高级区域，提供 5 类模型下拉选择、恢复默认按钮与「问号」悬浮评测卡片（含文字指标与上游中文对比图）。
5. 同步更新帮助窗口、受影响的单元测试、清单文档与用户指南，保持默认组合的行为与发布校验流程清晰一致。

非目标：

1. 不纳入 NeuPro-S 自动模式模型（`QDATA_ANI`、`QDATA_VEH`）。这两类模型在 Z8 C 3.11 固件中的偏移与封装格式尚未逆向验证，留待后续独立任务。
2. 不纳入 5 个新增专用模型（`BIRDNP`、`FACENP`、`FACENP_V2`、`LAND5MDL`、`FACEMDL_A1A`）。原厂固件不包含它们的推理管线，无法通过打包权重生效。
3. 本设计不包含发布 tag、推送或对外打包动作，以及实机刷机流程变更。

反目标：

1. 破坏默认使用体验：未点击展开高级区域的普通用户，不应看到复杂的模型选项或增加任何操作步骤。
2. 放弃哈希强校验：任何自定义模型组合都必须对照预置映射表完成哈希校验，不允许跳过输出校验。
3. 将模型二进制或 Nikon 派生数据提交进本仓库 git 历史（模型文件只保留在子模块与构建产物目录）。

## 3 方案选择与权衡

针对如何支持 5 类模型（共 120 种组合）的固件生成与校验，对比了三种方案：

1. 方案 A（采纳）：基础补丁与模型分离 + 120 组合预置哈希映射表。
   基础补丁不包含 5 个 PCNNP 模型（移出 6,680,994 字节后剩余约 740 KB），9 个优化模型作为独立文件打包进 GUI 数据目录；选「原厂」直接跳过写入，选优化版按偏移等长覆盖并重算 Build ID；开发侧一次性预计算全部 120 种组合的哈希映射表（约 15 KB JSON）。
   优点：选原厂零冗余拷贝；GUI 总安装包净增仅约 5.7 MB；全部 120 种组合均有确定性预期哈希强校验（`envelope.py` 封包无时间戳或随机项，120 种组合输出大小均为 99,099,685 字节）。
   代价：需要升级 `release-manifest.json` 到 `v4` 并扩展 `release.py` 校验链路。

2. 方案 B（未采纳）：保留现有含默认模型的补丁 + 选原厂时从原厂 MAIN 拷回 + 自定义组合不查固定哈希。
   缺点：5 个默认模型在补丁里重复存储，增加体积；自定义组合无法做端到端预期哈希核对。

3. 方案 C（未采纳）：预生成 120 份独立补丁。
   缺点：体积过大且维护成本高。

用户已确认采纳方案 A。

## 4 架构与数据设计

### 4.1 模型版本清单与默认推荐

子模块 `refs/expeed7-models` 升级并固定到提交 `ba7270a`。5 类 IPU 主体检测模型共 120 种组合（2 × 2 × 5 × 3 × 2）：

| 类别 | 键 | 可选版本（下拉项） | 默认值 |
|---|---|---|---|
| 人物 | 700 | 原厂（`stock`）、`PCNNP700.BIN`（`opt`） | `opt` |
| 动物 | 740 | 原厂（`stock`）、`PCNNP740.BIN`（`opt`） | `opt` |
| 鸟类 | 744 | 原厂（`stock`）、`PCNNP744_V4.BIN`（`v4`，推荐）、`PCNNP744_V3_CAL.BIN`（`v3_cal`）、`PCNNP744_V3.BIN`（`v3`）、`PCNNP744_V2.BIN`（`v2`） | `v4` |
| 车辆 | 750 | 原厂（`stock`）、`PCNNP750_CAL.BIN`（`cal`，推荐）、`PCNNP750.BIN`（`opt`） | `cal` |
| 飞机 | 754 | 原厂（`stock`）、`PCNNP754.BIN`（`opt`） | `opt` |

`src/z8aio/pcnnp.py` 扩展为支持每个类别注册多个候选版本（含各自版本键、文件名、文件 SHA-256、body SHA-256），同时保留每个类别的固定偏移（`offset`）、记录头长度（`header`）、body 长度（`body`）和原厂记录头 SHA-256 断言。

### 4.2 基础补丁、清单 v4 与 120 组合哈希映射表

1. 基础 MAIN 与基础补丁生成（设计决策）：
   `src/z8aio/compose.py` 的合成入口支持可选参数 `include_pcnnp: bool = True`；`scripts/build_release_patch.py` 以 `include_pcnnp=False` 生成不含 5 段 PCNNP body 的基础 MAIN（5 段保持原厂字节，且已有断言保证先序层不重叠），并用 `z8aio.identity.compute_build_id()` 写入基础 Build ID，再调用 `render_patch()` 生成约 740 KB 的基础补丁。
2. Build ID 计算规则：
   所有 Build ID 计算统一调用 `z8aio.identity.compute_build_id()`（将 `0x9E060` 处 4 字节清零后计算整镜像 SHA-256，取前 4 字节小端序无符号整数并与 `0x01000000` 按位或）。
3. 120 组合映射表（`pcnnp-combinations.json`）：
   在开发侧基于基础 MAIN 遍历 120 种组合：对选优化版的类别按偏移写入 body，选原厂则跳过，调用 `compute_build_id()` 写入 `0x9E060`，再调用 `envelope.py` 重封升级包并计算哈希。
   映射表以规范化组合键索引（例如 `700:opt|740:opt|744:v4|750:cal|754:opt`），每条记录保存 `build_id`、`target_main_sha256`、`output_size`、`output_sha256`。
4. 清单升级（设计决策）：
   `release-manifest.json` 升级 schema 为 `z8-modfusion-release/v4`。新增 `base_build_id` 与 `base_main` 字段供基础补丁头校验和 `apply_patch` 后校验；顶层 `build_id`、`target_main`、`output` 继续保留为默认推荐组合的摘要；新增 `combinations` 字段记录 `pcnnp-combinations.json` 的文件名、大小与 SHA-256。

### 4.3 固件生成与校验流程扩展（`src/z8aio/release.py`）

`run_build` 增加可选参数 `model_selection: dict[str, str] | None = None`（为 `None` 时使用默认组合），步骤总数由 6 步调整为 7 步（`on_step(index, 7, key)`，新增 `models` 步「写入主体识别模型」）：

1. `manifest`：读取 `release-manifest.json` 与 `pcnnp-combinations.json`，校验基础补丁与映射表哈希，按组合键查出期望的 `build_id`、`target_main_sha256`、`output_size`、`output_sha256`。
2. `stock`：校验原厂包。
3. `extract`：提取原厂 MAIN。
4. `patch`：校验补丁头匹配 `manifest.base_build_id` 与 `manifest.base_main`，应用基础补丁并校验结果等于 `manifest.base_main.sha256`。
5. `models`：遍历 5 类模型；选「原厂」跳过，选优化版先校验模型文件哈希与原厂记录头哈希再等长写入 body；最后调用 `compute_build_id()` 更新 `0x9E060`，校验合成 MAIN 等于映射表的 `target_main_sha256` 且身份校验通过。
6. `repack`：重封升级包，按映射表的 `output_size` 与 `output_sha256` 校验并原子落盘。
7. `verify`：读回校验，在 `verification.json` 中记录本次选用的 5 类模型版本、组合键、Build ID 与最终哈希。

`run_verify` 扩展（设计决策）：校验已有升级包时，若未显式指定组合，按输出文件 SHA-256 反查 `pcnnp-combinations.json`；命中任意一种合法组合即校验通过并在报告中标注对应组合键与模型列表。

### 4.4 GUI 数据目录与评测资源（`scripts/build_gui_data.py`、`src/z8aio_gui/resources.py`）

GUI 数据目录新增以下内容（均在构建时做哈希校验）：

1. `models/`：9 个 IPU 优化模型 `.bin` 文件。
2. `pcnnp-combinations.json`：120 组合预置哈希映射表。
3. `model-info.json`：每个类别与每个版本（含「原厂」）的中文名称、一句话定位、适用场景、核心评测指标以及关联的对比图文件名。
4. `benchmarks/`：上游中文评测图表 PNG（总览图 `ipu_5models_benchmark.png` 与同图视觉对比图 `cmp_01_bird_744_birdnp.png`、`cmp_02_airplane_754.png`、`cmp_03_people_700.png`、`cmp_04_animal_740.png`、`cmp_05_vehicle_750.png`、`cmp_07_bird_pose_v4.png`）。

## 5 GUI 交互设计（`src/z8aio_gui/`）

### 5.1 第一步页面的折叠区域

在第一步（「选择固件」）卡片下方增加一个默认折叠的次级折叠条，标题为「自定义主体识别模型」（带展开/收起箭头；若用户改动了任意一项，折叠标题旁显示「已自定义」标记）。

点击后展开，内部包含：

- 顶部一行简短说明（提示不修改时默认使用推荐模型）和右侧的「恢复默认」按钮。
- 5 行模型选择器，每行从左到右依次为：类别标签（人物 / 动物 / 鸟类 / 车辆 / 飞机）、下拉框（`QComboBox`，列出「原厂」与该类全部优化版本，默认项带「推荐」字样）、问号图标按钮（`?`）。

### 5.2 问号图标与悬浮评测卡片

每行右侧的问号图标按钮对应当前下拉框选中的版本（切换下拉框后同步更新）：

- 鼠标悬停在问号图标上 250 毫秒后，在图标附近弹出无边框悬浮卡片；鼠标移出图标和卡片后自动关闭（移入卡片内部查看图片时保持不关闭）。
- 点击问号图标时，锁定显示该悬浮卡片；点击卡片外部、再次点击问号或按 Esc 键关闭。
- 悬浮卡片内容包括：版本名称与一句话定位、核心评测数据（例如小目标提升、暗光表现、误报控制、机身门槛对比摘要）、以及对应的上游中文对比图缩略预览（点击图片可弹出大图查看窗口，避免悬浮卡片过大遮挡主界面）。

### 5.3 第二步生成与帮助窗口同步

- 步骤列表同步更新为 7 步（含「写入主体识别模型」）。
- 生成完成后，结果区显示本次打包的模型摘要：全默认时显示「主体识别模型：默认推荐组合」；有自定义时列出改动项（例如「鸟类：V3_CAL，车辆：原厂」）。
- 无论默认还是自定义组合，均展示预置映射表强校验通过状态与实际输出的 SHA-256。
- `src/z8aio_gui/help_window.py` 中写死的 `PCNNP744_V3_CAL` 文案同步更新为默认 `PCNNP744_V4` 并说明支持在第一步自定义模型。

## 6 测试与文档同步范围

以下测试与文档随本次功能同步更新：

- 测试：`tests/test_pcnnp.py`、`tests/test_release_tool.py`、`tests/test_gui_controller.py`、`tests/test_gui_app.py`、`tests/test_gui_data.py`，并新增自定义组合生成、原厂跳过写入、120 组合映射表校验与悬浮评测卡片交互测试。
- 文档：`README.md`、`BASELINE.md`、`docs/release-assets.md`、`docs/release-user-guide.md`，更新默认推荐组合哈希并说明自定义组合由 `pcnnp-combinations.json` 强校验。

## 7 留给实现阶段的细节

1. 悬浮卡片的屏幕边界自适应定位（防止窗口靠屏幕右侧或底部时卡片被截断）。
2. 大图查看窗口的缩放与滚轮/关闭交互细节。
3. `model-info.json` 的具体指标字段排版与图片压缩尺寸（保持中文图表文字清晰可读，同时控制 exe 体积）。