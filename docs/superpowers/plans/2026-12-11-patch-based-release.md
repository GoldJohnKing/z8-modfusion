# 补丁式发布重构（Patch-Based Release）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 取消分发携带原厂内容的合成 MAIN（main.main），改为发布独立预编译补丁；用户端对自备的官方 C 3.11 原厂包提取 stock MAIN、打补丁、重封为冻结版 Z_8_AIO_0406p0.bin。

**Architecture:** 补丁文件 = 一组有序记录：`data`（新字节，十六进制）与 `copy`（从用户原厂 MAIN 的指定偏移复制 N 字节）。未覆盖区域隐式等于原厂字节；追加区（stock 之后 48,568 B）必须被记录全覆盖。stock MAIN 从用户原厂包经 z8cardwav Package 直接提取（eg 模块去 2 字节 CRC 尾），无需 nikon-fw-key-tool 与四机型密钥。生成侧（开发机）从 build/inputs/stock_main.bi 与 build/aio/main.main 做字节级 diff，凡能在原厂中找到 ≥16 字节匹配的新字节一律转为 copy 记录，使补丁不携带原厂固件内容。封包仍走 `z8aio.envelope.repack`（不变），读回验证仍走 `z8cardwav.stack.unpack`（不变），产物哈希钉死冻结值。

**Tech Stack:** Python 3.12+ 纯标准库；补丁为 JSON（schema `z8-modfusion-patch/v1`）；manifest 升级 `z8-modfusion-release/v2`；验证报告升级 `z8-modfusion-verification/v2`。

**Spec:** 用户指令（2026-12-11：main.main 携带原厂内容不可接受，改为预编译补丁在用户端打）+ 原任务书 + BASELINE.md。

## Global Constraints

- 冻结值不变：目标 MAIN 81,856,277 B / `727d82e8…`；输出包 99,099,685 B / `c38e4127…`；Build ID `0xBD0FEC37`；版本身份 04.06.p0。补丁流程必须逐字节复现这些值（哈希钉死）。
- 补丁不得携带原厂固件内容：凡 ≥16 字节的原厂子串一律编码为 copy 记录；<16 字节的残留如实测量并记录在文档。
- stock MAIN 提取只用 vendored z8cardwav（Package 已验 eg 模块 CRC），不得引入 nikon-fw-key-tool、numpy 或网络。
- 封包与读回复用现有验证过的实现，不重写。
- 退出码语义不变：0 全过；1 校验失败；2 用法/环境错误。
- 补丁生成是开发侧动作，产物放 build/（gitignored）；manifest 是其哈希的权威源。
- 不修改冻结产物、.gitmodules、envelope/identity/compose 逻辑。
- 补丁文件确定性：相同输入生成逐字节一致的补丁文件（JSON 定序序列化）。

## Review Focus

1. 伪造 manifest+补丁（哈希自洽但身份错）——结果身份读校验拦截（Task 4 测试）。
2. 补丁记录越界/重叠/追加区留空/copy 源越界——应用层校验拦截（Task 2 测试）。
3. 提取的 stock MAIN 与基线不符（原厂包被换）——包级哈希 + 提取哈希双层拦截（Task 3/4 测试）。
4. 补丁生成把原厂内容漏编进 data 记录——生成侧自检 + 残留测量（Task 1/5）。
5. 补丁应用产物流转进 repack 前未被哈希确认——apply 后立即验结果哈希（Task 2/4）。

---

### Task 1: 补丁记录模型与生成算法（开发侧 build_patch）

**Files:**
- Modify: `src/z8aio/release.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Produces: `PATCH_SCHEMA = "z8-modfusion-patch/v1"`；`MIN_STOCK_MATCH = 16`；`diff_records(stock: bytes, target: bytes) -> list[dict]`（内部：`_changed_regions`、`_greedy_stock_split`）；`render_patch(stock: bytes, target: bytes, *, version: str, build_id: int, stock_sha: str, target_sha: str) -> dict`（含 schema/version/build_id/stock_main/target_main/records，自检 apply == target）；`serialize_patch(patch: dict) -> bytes`（定序 JSON）；`build_patch_file(stock: bytes, target: bytes, ...) -> bytes`。

- [ ] **Step 1: 失败测试** —— 合成小样本（数百字节的 stock/target，含改写、重定位复制、追加区混排）：`test_diff_records_basic`（改写区→data、原厂子串→copy、追加区全覆盖、同位还原不产生记录）、`test_render_patch_selfcheck`（render 内部自检通过）、`test_serialize_patch_deterministic`（两次序列化逐字节一致）、`test_render_patch_rejects_mismatch`（target sha 声明与实际不符→报错）。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— 字节游程 diff（分块加速）；贪心拆分：每个区域先整体 `stock.find`，失败后对每个匹配点用前缀存在性二分（`find` 为判据，存在性随长度单调）找最长匹配，≥MIN_STOCK_MATCH 记 copy，否则并入 data；自检：对生成的记录跑 apply（Task 2 前先用内部等价逻辑）并断言 == target。
- [ ] **Step 4: 运行通过**
- [ ] **Step 5: Commit** —— `feat: patch record model and generation (dev-side)`

### Task 2: 补丁加载与应用（用户侧 load_patch/apply_patch）

**Files:**
- Modify: `src/z8aio/release.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Produces: `class PatchError(ValueError)`；`load_patch(path: Path, manifest: Manifest, log: CheckLog) -> dict`（exists/size/sha256 + JSON 解析 + schema/version/build_id/stock_main/target_main 与 manifest 交叉核对）；`apply_patch(patch: dict, stock_main: bytes, manifest: Manifest, log: CheckLog) -> bytes`（记录校验：dst 有序、不重叠、界内；copy 源界内；追加区全覆盖无间隙；应用后大小与 SHA-256 == manifest.target_main；记录 `patch.apply`、`main.result.size/sha256`）。
- Consumes: Task 1 的 patch dict 结构。

- [ ] **Step 1: 失败测试** —— 合成 patch 的合法应用；非法：坏 JSON、错 schema、错 version、dst 越界、记录重叠、追加区留隙、copy 源越界、结果哈希不符。全部 PatchError/ReleaseError 且日志有对应 FAIL。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现**
- [ ] **Step 4: 运行通过**
- [ ] **Step 5: Commit** —— `feat: patch loading and application with full validation`

### Task 3: manifest v2 + stock MAIN 提取

**Files:**
- Modify: `release-manifest.json`（schema v2：patch/stock_package/stock_main/target_main/output）、`src/z8aio/release.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Produces: `Manifest` 增 `patch: FileSpec`、`stock_main: FileSpec`（仅 size/sha256 语义）、`target_main: FileSpec`；`extract_stock_main(package, manifest, log) -> bytes`（eg[:-2]，Package 已验 CRC；sha == manifest.stock_main）。
- Consumes: `z8cardwav.envelope.Package.eg`。

- [ ] **Step 1: 失败测试** —— manifest v2 加载与 BASELINE 独立常量对照（含 stock_main 2b43a31c…、target 727d82e8…）；旧 v1 manifest 被拒；真实包提取 stock MAIN 哈希吻合；篡改原厂包→包级拦截（已有）+提取哈希拦截（伪造 manifest 场景）。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— 暂以占位 patch 哈希（真实值 Task 5 落定）。
- [ ] **Step 4: 运行通过**
- [ ] **Step 5: Commit** —— `feat: manifest v2 with patch spec and stock-main extraction`

### Task 4: run_build/run_verify 重接 + 报告 v2 + CLI

**Files:**
- Modify: `src/z8aio/release.py`、`scripts/release_firmware.py`（--patch 取代 --main）、`src/z8aio/__init__.py`（不变）
- Test: `tests/test_release_tool.py`（大量改写）

**Interfaces:**
- Produces: `run_build(*, stock, patch, output_dir, manifest, force)`；`run_verify(*, package, stock, patch, manifest, output_dir)`；检查项：`input.stock.*`（不变）+ `input.stock_main.sha256` + `input.patch.*` + `patch.schema/version` + `patch.apply` + `main.result.size/sha256` + `main.identity.*`（六处，结果侧）+ 输出与读回项（不变）；报告 schema v2。
- Consumes: Task 1-3 全部。

- [ ] **Step 1: 失败测试** —— 金样（真实输入：真实补丁由 module fixture 用本地 build/ 输入生成并缓存到 build/aio/Z_8_AIO_0406p0.patch）：build→冻结包；verify→全 PASS；确定性双跑；错误补丁（sha/尺寸）；伪造 manifest+补丁（改 runtime id 一字节，manifest 补丁与目标哈希按它重算）→身份校验 FAIL；输出复用/冲突/--force；环境错误退出码 2；路径空格；CLI --help。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— 移除 input.main 文件校验路径；身份校验改为结果侧复用。
- [ ] **Step 4: 运行通过**
- [ ] **Step 5: Commit** —— `feat: patch-based build/verify flow (no firmware binary distribution)`

### Task 5: 真实补丁生成 + manifest 落定 + 套件调整

**Files:**
- Create: `scripts/build_release_patch.py`（开发侧 CLI）
- Modify: `release-manifest.json`（真实 patch size/sha256）、`src/z8aio/release.py`（build_kit 默认附带补丁、移除 main 逻辑、README.txt/inputs 提示更新）
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Produces: `build/aio/Z_8_AIO_0406p0.patch`（gitignored 产物）；`build_kit(out_dir, *, patch_source=None)` 默认从 build/aio 附带补丁；kit README/inputs 提示只需 Z_8_0311.bin。

- [ ] **Step 1: 失败测试** —— kit 文件清单（含补丁、无 main）；无补丁时的提示；补丁哈希不符拒绝附带；kit 内自包含 build 金样；组装脚本 CLI。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— 生成真实补丁（记录耗时与补丁尺寸、data 记录中原厂残留字节的测量值）；写入 manifest。
- [ ] **Step 4: 运行通过**
- [ ] **Step 5: Commit** —— `feat: real patch generation, manifest pinning, kit bundles patch`

### Task 6: 文档重写（指南/README/资产）

**Files:**
- Modify: `docs/release-user-guide.md`、`README.md`、`docs/release-assets.md`
- Test: `tests/test_release_tool.py`（文档一致性测试更新）

- [ ] **Step 1: 重写** —— 用户流程：下载套件（含补丁）→ 自备 Z_8_0311.bin → 放入 inputs → 一条命令生成+验证 → 刷写。资产表：移除 main.main，新增补丁。许可姿态：原厂固件内容零分发（copy 记录设计）；补丁片段携带上游许可（GPL-3.0 系 + fenestra CC BY-NC-SA）与 <16 字节残留的如实测量；人工确认 1 相应改写。
- [ ] **Step 2: 命令照跑** —— 新流程在新目录逐条复现。
- [ ] **Step 3: 文档测试通过 + Commit** —— `docs: patch-based release flow and license posture`

### Task 7: 总验收

- [ ] `uv run pytest -q` 全量（含既有）无回归。
- [ ] ruff 新文件零告警。
- [ ] 金样：补丁应用结果 == 冻结 MAIN（727d82e8…）；输出包 == c38e4127…；Build ID 0xBD0FEC37。
- [ ] 最终报告（含补丁尺寸/记录统计/残留测量/许可姿态变化）。