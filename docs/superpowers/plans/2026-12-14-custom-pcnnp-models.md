# 自定义主体识别模型实现计划

2026-12-15 更正：问号按钮弹出的模型说明卡片只显示文字，不包含图片；`benchmarks/` 对比图已从 GUI 数据目录移除。下文是当时的实现计划，涉及图片展示和对比图打包的描述已失效。

> 致执行者：按任务顺序逐项实现，每步以测试先行、最小实现、验证通过、独立提交的节奏推进。

目标：将 `refs/expeed7-models` 升级到 `ba7270a`，把预编译补丁拆分为「基础补丁 + 9 个独立 IPU 模型 + 120 组合预置哈希表」，并在 PySide6 GUI 第一步页面新增默认折叠的方案 A「自定义主体识别模型」卡片与问号悬浮评测卡片（含上游中文对比图）。

架构：在 `z8aio/pcnnp.py` 中维护 5 类共 9 个优化版与 `stock` 的注册表；`compose.py` 支持跳过 PCNNP 层产出基础 MAIN，由 `build_release_patch.py` 生成约 740 KB 基础补丁与 120 组合哈希映射表 `pcnnp-combinations.json`；`release.py` 升级为 `v4` 清单与 7 步构建流程；`build_gui_data.py` 与 `z8aio_gui` 打包模型与评测资源并渲染折叠卡片与悬浮评测卡片。

技术栈：Python 3.12（`uv` 管理）、PySide6、pytest、ruff。

设计文档：`docs/superpowers/specs/2026-12-14-custom-pcnnp-models-design.md`

## 全局约束

- Python 依赖与测试一律使用 `uv run` 执行，禁用 pip / venv / conda。
- 子模块 `refs/expeed7-models` 固定到提交 `ba7270a`（完整 40 位 SHA 在 Task 1 升级后写入 `SUBMODULE_PIN`）。
- Build ID 统一调用 `z8aio.identity.compute_build_id()`（`0x9E060` 处清零后取 SHA-256 前 4 字节小端序并与 `0x01000000` 按位或）。
- 禁止把模型二进制或 Nikon 派生文件提交进本仓库 git 历史。
- 所有 120 种模型组合（2 × 2 × 5 × 3 × 2）必须通过 `pcnnp-combinations.json` 强校验；用户不展开高级区时使用默认推荐组合（`700:opt|740:opt|744:v4|750:cal|754:opt`）。
- 界面文案与文档遵循平实中文，无破折号，无装饰性加粗。

## 重点审查风险（Review Focus）

1. 用户把全部 5 类都选为「原厂（`stock`）」时，模型写入步必须跳过全部写入但仍重算 Build ID 并命中映射表中的全原厂组合哈希。
2. 用户切换下拉框选项后，同一行「?」图标触发的悬浮卡片必须立即反映新选中的版本（含切到「原厂」时显示原厂说明且不加载对比图）。
3. 鼠标在问号图标与悬浮卡片之间移动时卡片不能闪退，点击锁定时按 Esc 或点击窗口空白处必须关闭，且窗口靠屏幕右/下边缘时悬浮卡片不能被截断。
4. 传入未知类别键、未知版本键或损坏的模型文件哈希时，`release.py` 必须在写盘前明确报错并终止，不产出半成品。
5. `run_verify` 校验任意自定义组合生成的升级包时，无需用户手工指定组合即可通过 `output_sha256` 反查 `pcnnp-combinations.json` 并报告对应组合键。

---

### Task 1：升级子模块与 `pcnnp.py` 多版本注册表

文件：
- 修改：`refs/expeed7-models`（子模块指针到 `ba7270a`）
- 修改：`src/z8aio/pcnnp.py`
- 测试：`tests/test_pcnnp.py`

接口：
- 产出：
  - `ModelVariant(variant: str, label: str, file: str | None, file_sha256: str | None, body_sha256: str | None)`
  - `ModelCategory(key: str, label: str, offset: int, header: int, body: int, total: int, header_sha256: str, default_variant: str, variants: dict[str, ModelVariant])`
  - `CATEGORIES: dict[str, ModelCategory]`
  - `DEFAULT_SELECTION: dict[str, str]`（`{"700": "opt", "740": "opt", "744": "v4", "750": "cal", "754": "opt"}`）
  - `combination_key(selection: dict[str, str] | None = None) -> str`
  - `iter_all_selections() -> Iterator[dict[str, str]]`（共 120 项）
  - `normalize_selection(selection: dict[str, str] | None = None) -> dict[str, str]`
  - `derive_pcnnp(stock: bytes, image: bytes, selection: dict[str, str] | None = None) -> list[Write]`（选 `stock` 的类别跳过，全 `stock` 返回空列表）

- [ ] Step 1：将 `refs/expeed7-models` 更新到上游提交 `ba7270a` 并读取 9 个 IPU 模型的精确文件哈希与 body 哈希。
  运行：`git -C refs/expeed7-models fetch origin && git -C refs/expeed7-models checkout ba7270a`
- [ ] Step 2：在 `tests/test_pcnnp.py` 中编写失败测试，覆盖：
  - `len(list(iter_all_selections())) == 120`
  - `combination_key(None) == "700:opt|740:opt|744:v4|750:cal|754:opt"`
  - `normalize_selection({"744": "bad"})` 抛出 `ValueError`
  - 全 `stock` 调用 `derive_pcnnp` 返回空列表，单选 `744=v4` 返回 1 条等长 `Write`
- [ ] Step 3：运行 `uv run pytest tests/test_pcnnp.py -v` 确认新测试失败。
- [ ] Step 4：在 `src/z8aio/pcnnp.py` 中实现 `ModelVariant`、`ModelCategory`、`CATEGORIES`、`DEFAULT_SELECTION`、`normalize_selection`、`combination_key`、`iter_all_selections` 和支持 `selection` 的 `derive_pcnnp`，并更新 `SUBMODULE_PIN` 为 `ba7270a` 的完整 40 位 SHA。
- [ ] Step 5：运行 `uv run pytest tests/test_pcnnp.py -v` 确认全部通过。
- [ ] Step 6：提交 `refs/expeed7-models`、`src/z8aio/pcnnp.py`、`tests/test_pcnnp.py`。

---

### Task 2：基础补丁拆分、清单 v4 与 120 组合映射表生成

文件：
- 修改：`src/z8aio/compose.py`
- 修改：`scripts/build_release_patch.py`
- 生成：`release-manifest.json`、`pcnnp-combinations.json`（与补丁一起在构建产物目录生成，清单与映射表元信息写入仓库）
- 测试：`tests/test_compose.py`

接口：
- 消费：Task 1 的 `CATEGORIES`、`DEFAULT_SELECTION`、`combination_key`、`iter_all_selections`、`derive_pcnnp`
- 产出：
  - `compose(..., include_pcnnp: bool = True)`（为 `False` 时跳过 5d 步，产出不含 5 段 PCNNP 的基础 MAIN 并正常写入基础 Build ID）
  - `scripts/build_release_patch.py` 产出基础补丁（约 740 KB）、`pcnnp-combinations.json`（120 条记录，每条含 `build_id`、`target_main_sha256`、`output_size`、`output_sha256`）并更新 `release-manifest.json`（`schema: "z8-modfusion-release/v4"`，含 `base_build_id`、`base_main`、`combinations`）

- [ ] Step 1：在 `tests/test_compose.py` 中编写测试验证 `include_pcnnp=False` 时 5 段 PCNNP body 与原厂逐字节一致且 Build ID 由 `compute_build_id` 合法生成。
- [ ] Step 2：运行 `uv run pytest tests/test_compose.py -v -k include_pcnnp` 确认失败。
- [ ] Step 3：修改 `src/z8aio/compose.py` 支持 `include_pcnnp: bool = True`；修改 `scripts/build_release_patch.py` 生成基础补丁、遍历 120 组合计算 `pcnnp-combinations.json` 并写出 `v4` 版 `release-manifest.json`。
- [ ] Step 4：运行构建脚本产出新基础补丁、`pcnnp-combinations.json` 与 `release-manifest.json`，核对 120 条记录完整且基础补丁约 740 KB。
- [ ] Step 5：运行 `uv run pytest tests/test_compose.py -v` 确认通过并提交。

---

### Task 3：`release.py` 支持清单 v4、模型叠加与 120 组合校验

文件：
- 修改：`src/z8aio/release.py`
- 测试：`tests/test_release_tool.py`

接口：
- 消费：Task 1 的 `CATEGORIES`、`normalize_selection`、`combination_key`、`derive_pcnnp`；Task 2 的 `v4` `release-manifest.json` 与 `pcnnp-combinations.json`
- 产出：
  - `Manifest` 新增 `base_build_id: int`、`base_main: FileExpectation`、`combinations: FileExpectation`
  - `load_combinations(path: Path, expected: FileExpectation) -> dict[str, CombinationExpectation]`
  - `run_build(..., model_selection: dict[str, str] | None = None, models_dir: Path | None = None, combinations_path: Path | None = None)`（7 步：`manifest` / `stock` / `extract` / `patch` / `models` / `repack` / `verify`）
  - `run_verify(..., combinations_path: Path | None = None)`（按 `output_sha256` 自动反查 120 组合映射表）

- [ ] Step 1：在 `tests/test_release_tool.py` 中更新冻结常量并新增测试用例：
  - 默认组合构建通过 7 步回调与哈希校验；
  - 自定义组合（如 `744=v3_cal, 750=stock`）与全原厂组合（全部 `stock`）构建均命中映射表校验；
  - 篡改模型文件或传入未知版本键在写盘前报错；
  - `run_verify` 对自定义组合生成的 `.bin` 自动反查出组合键并校验通过。
- [ ] Step 2：运行 `uv run pytest tests/test_release_tool.py -v` 确认新测试失败。
- [ ] Step 3：在 `src/z8aio/release.py` 中实现 `v4` 清单加载、映射表加载、`models` 步骤（跳过 `stock`、校验并等长写入优化版 body、调用 `compute_build_id()` 写入 `0x9E060`）、`verification.json` 扩展及 `run_verify` 反查。
- [ ] Step 4：运行 `uv run pytest tests/test_release_tool.py -v` 确认全部通过并提交。

---

### Task 4：评测说明数据与 GUI 数据目录打包

文件：
- 新增：`src/z8aio_gui/model_catalog.py`（从上游评测数据整理 5 类各版本与原厂的中文说明、核心指标与关联对比图文件名）
- 修改：`scripts/build_gui_data.py`
- 修改：`src/z8aio_gui/resources.py`
- 测试：`tests/test_gui_data.py`

接口：
- 消费：Task 1 的 `CATEGORIES`；`refs/expeed7-models/optimized_models/ipu/*.BIN` 与 `benchmarks/visuals/cmp_*.png`、`benchmarks/charts/ipu_5models_benchmark.png`
- 产出：
  - `build_gui_data.py` 额外校验并复制 `models/`（9 个 `.BIN`）、`pcnnp-combinations.json`、`model-info.json`、`benchmarks/`（7 张中文 PNG）
  - `Resources` 新增 `models_dir: Path`、`combinations_path: Path`、`model_info_path: Path`、`benchmarks_dir: Path`

- [ ] Step 1：在 `tests/test_gui_data.py` 中新增测试，断言组装后的数据目录包含 9 个模型、映射表、`model-info.json`（覆盖全部 5 类及每个版本与原厂）和 7 张 PNG，且任意文件缺失或哈希不符时报错。
- [ ] Step 2：运行 `uv run pytest tests/test_gui_data.py -v` 确认新测试失败。
- [ ] Step 3：编写 `src/z8aio_gui/model_catalog.py`，更新 `scripts/build_gui_data.py` 和 `src/z8aio_gui/resources.py`。
- [ ] Step 4：运行 `uv run pytest tests/test_gui_data.py -v` 确认通过并提交。

---

### Task 5：GUI 方案 A 折叠卡片、问号悬浮评测卡片与流程接线

文件：
- 修改：`src/z8aio_gui/controller.py`
- 修改：`src/z8aio_gui/widgets.py`
- 修改：`src/z8aio_gui/app.py`
- 修改：`src/z8aio_gui/help_window.py`
- 测试：`tests/test_gui_controller.py`、`tests/test_gui_app.py`

接口：
- 消费：Task 3 的 `run_build(..., model_selection=...)`；Task 4 的 `Resources` 与 `model-info.json`
- 产出：
  - `controller.STEP_LABELS` 更新为 7 步（含 `models: "写入主体识别模型"`）
  - `widgets.py` 新增 `ModelSelectorCard`（默认折叠的方案 A 独立卡片，含「已自定义」标记、恢复默认按钮、5 行下拉框与 `?` 按钮）和 `BenchmarkPopover`（悬停 250 ms 显示、移入卡片保持、点击锁定、Esc/点外部关闭、屏幕边界自适应、点击缩略图弹出大图窗口）
  - `app.py` 接线 `ModelSelectorCard` 到第一步卡片下方，传递 `model_selection` 给后台线程，结果页显示模型组合摘要
  - `help_window.py` 将写死的 `PCNNP744_V3_CAL` 更新为默认 `PCNNP744_V4` 并注明支持自定义

- [ ] Step 1：在 `tests/test_gui_controller.py` 与 `tests/test_gui_app.py` 中编写失败测试：
  - 启动时折叠卡片默认收起，不修改时传递默认组合；
  - 展开后修改任意下拉框显示「已自定义」标记，点「恢复默认」恢复全部默认并隐藏标记；
  - 切换下拉框后点击 `?` 弹出悬浮卡片并显示对应版本文字与图片路径（选「原厂」时显示原厂说明且不显示对比图），按 Esc 关闭；
  - 控制器 7 步进度与自定义组合构建结果摘要正确。
- [ ] Step 2：运行 `uv run pytest tests/test_gui_controller.py tests/test_gui_app.py -v` 确认新测试失败。
- [ ] Step 3：依次实现 `controller.py`、`widgets.py`、`app.py` 与 `help_window.py`。
- [ ] Step 4：运行 `uv run pytest tests/test_gui_controller.py tests/test_gui_app.py -v` 确认全部通过并提交。

---

### Task 6：文档同步与全量回归验证

文件：
- 修改：`README.md`、`BASELINE.md`、`docs/release-assets.md`、`docs/release-user-guide.md`

- [ ] Step 1：更新上述 4 份文档中的默认推荐组合哈希（含 `PCNNP744_V4`）、基础补丁大小与 `pcnnp-combinations.json` 说明。
- [ ] Step 2：运行全量测试与代码检查：`uv run pytest -v` 与 `uv run ruff check src tests scripts`。
- [ ] Step 3：提交文档更新。