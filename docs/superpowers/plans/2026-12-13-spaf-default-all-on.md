# 单点主体识别默认全开实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在不修改 `refs/z8-single-point-subject-detection` 子模块的前提下，通过合成期跳板把照片（10 项，`0x5FF`）和视频（7 项，`0x6F1`）主体识别开关的首次默认值改为全开，并完成测试、冒烟验证、产物重冻结与文档登记。

**Architecture:** 新增 `src/z8aio/spaf_defaults.py` 模块（结构对齐 `nraw.py` 与 `liveguard.py`），在 `spaf` 新窗口零区 `0x40A38000` 放置 192 字节三入口跳板，并接管 `spaf` 压缩块内的三处读取/切换位点（`0x40F411E8`、`0x40F413B0`、`0x40F41468`）。跳板使用同一 32 字节 DS 设置块未用的 `0xA03D49D04` 存放 `ZAF2`（`0x3246415A`）标记，借助 `ldar`/`stlr` 实现多核安全的延迟初始化，保留旧版已有非 0 配置。

**Tech Stack:** Python 3.12 (`uv` + `.venv`), `capstone`, `unicorn`, `pytest`, `z8-qemu`.

**Spec:** `docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md`

## Global Constraints

- 禁止改动 `refs/z8-single-point-subject-detection` 子模块内的任何文件，完工前必须检查其 `git status` 为空。
- 照片（10 项，`0x5FF`）与视频（7 项，`0x6F1`）默认全开，仅在 `0xA03D49D04 != 0x3246415A` 且 `(photo_mask | video_mask) == 0` 时写入。
- 跳板位置固定为 `0x40A38000`（长度 `0xC0`），不得落入初始化数据别名窗口，且低于启动拷贝终点 `0x40C00000`。
- 三处挂钩仅使用 `b` 跳转，不得修改 `x30`、`sp` 或各自位点的活跃寄存器，跳板不得包含 RAM 绝对地址字面量。
- 固件身份沿用 `05.01.p1`（`device_verified: false`）。
- 必须在 `docs/feature-catalog.md` 登记本修复，在 `README.md` 已知限制中列出上游默认全关问题并指向 `docs/feature-catalog.md`。
- 冒烟验证遵循 `AGENTS.md`：生成待刷固件后必须跑通 `z8-qemu` 冒烟，请用户刷入真机前必须询问是否先在 `z8-qemu` 拍摄就绪模式下人工核验。

## Review Focus

- 寄存器保护：三处挂钩在冷路径（写入默认值）和热路径（直接放行）下都不能破坏活跃寄存器（如 `x30`、`sp`、`w8`、`w10`、`w13`、`x14`、`x19`、`w20`、`x21`、`w24`），由 Task 1 的 Unicorn 寄存器前后比对测试覆盖。
- 仅照片非 0 或仅视频非 0 的旧版升级场景：`photo != 0, video == 0` 或 `photo == 0, video != 0` 且 `magic == 0` 时，不能覆写任何掩码，只补写 `ZAF2`，由 Task 1 的升级兼容测试覆盖。
- 手动全关持久化后重启：`magic == ZAF2` 且 `photo == 0, video == 0` 时，三处入口都必须保持全 0，绝不重新置为全开，由 Task 1 的全关持久测试覆盖。
- 不支持对焦模式防误开：AF 门控 `w8 == 0`（例如微点 AF）在首次初始化全开后，输出 `w11` 必须仍为 0，由 Task 1 的不支持模式测试覆盖。
- 脏基址或受损前像防静默：任一挂钩位指令、前一条基址加载指令、字面量池地址、位表按位或结果或 `0x40A38000` 零区被改动时，`derive_spaf_defaults` 必须抛 `RuntimeError`，由 Task 1 的负向测试覆盖。

---

### Task 1: 实现 `src/z8aio/spaf_defaults.py` 与单元测试

**Files:**
- Create: `src/z8aio/spaf_defaults.py`
- Create: `tests/test_spaf_defaults.py`

**Interfaces:**
- Consumes: `z8aio.relocate.reencode_branch(instr_word: int, pc: int, new_target: int) -> int`
- Produces:
  - Constants: `VA_BASE = 0x40160000`, `SHIM_VA = 0x40A38000`, `SHIM_LEN = 0xC0`, `MASK_BASE_VA = 0x0A03D49D04`, `INIT_MAGIC = 0x3246415A`, `DEFAULT_PHOTO_MASK = 0x5FF`, `DEFAULT_VIDEO_MASK = 0x6F1`, `HOOK_SITES` (tuple of 3 hook descriptors for `0x40F411E8`, `0x40F413B0`, `0x40F41468`)
  - Dataclass: `SpafDefaultsSpec(shim: bytes, shim_va: int, hooks: tuple[tuple[int, int, int, str], ...])` where each hook tuple is `(hook_va, orig_word, hook_word, tag)`
  - Functions: `derive_spaf_defaults(base_main: bytes, image: bytes | bytearray, stock: bytes) -> SpafDefaultsSpec` and `apply_spaf_defaults(image: bytearray, spec: SpafDefaultsSpec) -> None`

- [ ] **Step 1: 编写失败测试 `tests/test_spaf_defaults.py`**

覆盖以下测试：
1. `test_derive_rejects_nonzero_shim_and_bad_preimage`：构造最小测试镜像，验证零区非零、任一挂钩前像不符、字面量池不是 `0x0A03D49D04`、照片/视频位表 OR 不等于 `0x5FF`/`0x6F1` 时均抛 `RuntimeError`。
2. `test_shim_disassembly_and_zero_ram_literals`：用 Capstone 逐条反汇编三段 64 字节入口，断言包含 `ldar`、`mov`/`movk`（`0x3246415A`）、`cmp`、`b.eq`、`ldr`、`orr`、`cbnz`、`str`（`0x5FF`/`0x6F1`）、`stlr`、重放原指令和返回 `b`；断言 192 字节内不出现 `0x0A03D49D04` 字面量。
3. `test_unicorn_all_six_scenarios_and_register_preservation`：用 Unicorn 对三处入口分别执行以下场景并断言全部非临时寄存器（含 `x30`、`sp`）不变：
   - 首次全 0 `{0, 0, 0}` -> 变为 `{0x3246415A, 0x5FF, 0x6F1}`，AF 门控单点模式（`w0=1`）输出 `w11 == w10`。
   - 热路径 `{0x3246415A, 0x123, 0x456}` -> 保持 `{0x3246415A, 0x123, 0x456}`。
   - 旧版部分配置 `{0, 0x5F1, 0}` 和 `{0, 0, 0x6F0}` -> 掩码原样保留，仅补写 `0x3246415A`。
   - 手动全关 `{0x3246415A, 0, 0}` -> 保持 `{0x3246415A, 0, 0}`，AF 门控输出 `w11 == 0`。
   - 恢复出厂全 0 `{0, 0, 0}` -> 重新写回 `{0x3246415A, 0x5FF, 0x6F1}`。
   - 不支持模式（`w8 == 0`，如微点 AF）在首次初始化后 `w11 == 0`。

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_spaf_defaults.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'z8aio.spaf_defaults'`

- [ ] **Step 3: 实现 `src/z8aio/spaf_defaults.py`**

实现纯 AArch64 指令编码辅助（`ldar`、`stlr`、`movz`、`movk`、`cmp`、`b.eq`、`ldr`、`str`、`orr`、`cbnz` 与 `reencode_branch`）、`SpafDefaultsSpec`、`derive_spaf_defaults` 和 `apply_spaf_defaults`。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/test_spaf_defaults.py -v`
Expected: PASS

- [ ] **Step 5: 提交 Task 1**

```bash
git add src/z8aio/spaf_defaults.py tests/test_spaf_defaults.py
git commit -m "feat(spaf): add default-all-on lazy-init shim module and unit tests"
```

---

### Task 2: 接入 `compose.py`、`rules/reconciliation.json` 与 `smoke.py`

**Files:**
- Modify: `src/z8aio/compose.py`
- Modify: `rules/reconciliation.json`
- Modify: `src/z8aio/smoke.py`
- Modify: `tests/test_compose.py`
- Modify: `tests/test_spaf_defaults.py`

**Interfaces:**
- Consumes: `z8aio.spaf_defaults.derive_spaf_defaults`, `apply_spaf_defaults`, `HOOK_SITES`, `SHIM_VA`, `SHIM_LEN`, `INIT_MAGIC`, `DEFAULT_PHOTO_MASK`, `DEFAULT_VIDEO_MASK`
- Produces:
  - `compose()` 中新增 `z8aio/spaf_defaults` 所有者登记（3 条挂钩 + 1 条跳板）及 `report.json["spaf_defaults"]`
  - `rules/reconciliation.json` 中 3 条 `R2` 对账记录（`va:0x40F411E8`、`va:0x40F413B0`、`va:0x40F41468`）与 `range:0x40A32000-0x40A40F00` 参与方更新
  - `smoke.py` 中 `PROBE_SITES[0x40A38000] = "spaf-defaults-shim"` 及 `EVENT_DRIVEN` 更新

- [ ] **Step 1: 在 `tests/test_spaf_defaults.py` 与 `tests/test_compose.py` 中补充合成集成断言**

- 在 `tests/test_spaf_defaults.py` 新增 `test_spaf_defaults_composed_integration`（`@pytest.mark.slow`）：调用 `compose()`，断言 `main` 中三处挂钩指令均跳转到 `0x40A38000` / `0x40A38040` / `0x40A38080`，`applied["z8aio/spaf_defaults"]` 恰有 4 条写入，`report.json["spaf_defaults"]` 字段完整，并用 Unicorn 对合成镜像真实执行 `0x40F41100`、`0x40F41394`、`0x40F4143C` 全路径。
- 在 `tests/test_compose.py` 更新 `owner_order`、`wl`（加入三处 `0x40F411E8`/`0x40F413B0`/`0x40F41468`）、`sets` 与 `owners` 断言集合，纳入 `z8aio/spaf_defaults`。

- [ ] **Step 2: 运行定向测试确认未接入前失败**

Run: `uv run pytest tests/test_spaf_defaults.py -v`
Expected: FAIL（`z8aio/spaf_defaults` 尚未接入 `compose()`）

- [ ] **Step 3: 接入 `src/z8aio/compose.py`、`rules/reconciliation.json`、`src/z8aio/smoke.py`**

1. `src/z8aio/compose.py`：
   - 在 `SANCTIONED_MULTI_WRITERS` 增加三处 `spaf` 挂钩（`0x40F411E8`、`0x40F413B0`、`0x40F41468`）。
   - 在 `3b) nraw` 之后新增 `3c) spaf_defaults`：调用 `derive_spaf_defaults(base, bytes(image), stock)` 与 `apply_spaf_defaults(image, spaf_defaults_spec)`，登记 3 条 hook 写入与 1 条 shim 写入到 `applied["z8aio/spaf_defaults"]` 和 `reconciler.note_applied`。
   - 将 `spaf_defaults_spec.shim_va + len(spaf_defaults_spec.shim)` 加入 `tops`，将跳板偏移区间加入 `own_ranges`，并在 `report.json` 中记录 `spaf_defaults`。
2. `rules/reconciliation.json`：
   - 在 `range:0x40A32000-0x40A40F00` 的 `parties` 加入 `"z8aio/spaf_defaults"`，更新 `action` 描述。
   - 新增 `va:0x40F411E8`、`va:0x40F413B0`、`va:0x40F41468` 三条 `R2` 条目（`parties: ["spaf", "z8aio/spaf_defaults"]`）。
3. `src/z8aio/smoke.py`：
   - `PROBE_SITES` 新增 `0x40A38000: "spaf-defaults-shim"`，并加入 `EVENT_DRIVEN`。

- [ ] **Step 4: 运行单元测试、对账测试和合成集成测试**

Run: `uv run pytest tests/test_spaf_defaults.py tests/test_rules.py tests/test_compose.py tests/test_audit.py -v`
Expected: PASS

- [ ] **Step 5: 提交 Task 2**

```bash
git add src/z8aio/compose.py rules/reconciliation.json src/z8aio/smoke.py tests/test_compose.py tests/test_spaf_defaults.py
git commit -m "feat(compose): wire z8aio/spaf_defaults shim and reconciliation rules"
```

---

### Task 3: 重新合成产物并运行 `z8-qemu` 冒烟与运行时探针验证

**Files:**
- Runtime outputs: `build/aio/main.main`, `build/aio/Z_8_AIO_0501p1.bin`, `build/aio/report.json`

**Interfaces:**
- Consumes: `z8aio.compose.compose`, `z8aio.smoke.boot_smoke`, `z8aio.smoke.execution_probe`
- Produces: 新的 `05.01.p1` 合成 MAIN、升级包与 `z8-qemu` 冒烟验证证据

- [ ] **Step 1: 运行全流水线合成并记录新哈希与 Build ID**

Run: `uv run python -c "from z8aio.compose import compose; r = compose(); print(r.main_sha256, r.package_sha256, hex(r.build_id))"`
Expected: 退出码 0，生成 `build/aio/main.main`、`build/aio/Z_8_AIO_0501p1.bin`、`build/aio/report.json`，且 `report.json["spaf_defaults"]` 与 `copy_end` / `ram_alias` 审计全过。

- [ ] **Step 2: 运行 `z8-qemu` 冒烟与执行探针测试**

Run: `uv run pytest tests/test_smoke.py -k "test_boot_smoke_final_package or test_execution_probe_chain_sites or test_boot_smoke_and_probe_with_empty_fenestra_card" -v`
Expected: 全部 PASS（检查数 >= 200，零 panic，拍摄就绪，6 级链全命中，无预期外未命中位点）。

- [ ] **Step 3: 检查 `z8-qemu` 中 `0xA03D49D04..0xA03D49D0F` 的启动运行时状态**

利用 `z8-qemu` 现有 qtest 接口读取 `0xA03D49D04` 起 12 字节，记录并核实 AF 门控触发后内存中是否已写入 `{0x3246415A, 0x5FF, 0x6F1}`（如静置启动流未进入 AF 门控则如实记录，并结合后续人工拍摄就绪模式核验菜单页勾选状态）。

---

### Task 4: 重冻结补丁、清单、基线文档与发布测试

**Files:**
- Modify: `release-manifest.json`
- Modify: `BASELINE.md`
- Modify: `docs/release-assets.md`
- Modify: `docs/release-user-guide.md`
- Modify: `docs/plan-device-stages.md`
- Modify: `tests/test_release_tool.py`
- Modify: `tests/test_gui_controller.py`
- Modify: `tests/test_gui_data.py`
- Modify: `tests/test_gui_app.py`

**Interfaces:**
- Consumes: Task 3 产出的新 `main_sha256`、`package_sha256`、`build_id` 与 `scripts/build_release_patch.py`
- Produces: 更新后的 `build/aio/Z_8_AIO_0501p1.patch` 与全部一致的冻结哈希记录

- [ ] **Step 1: 更新 `release-manifest.json` 的 `build_id`、`target_main.sha256`、`output.sha256` 并生成新预编译补丁**

先将 Task 3 得到的新 `build_id`、`target_main.sha256`、`output.sha256` 写入 `release-manifest.json`，再运行：

Run: `uv run python scripts/build_release_patch.py`
Expected: 生成 `build/aio/Z_8_AIO_0501p1.patch`，`stock_leak_check` 通过，打印新的 `patch.size` 和 `patch.sha256`。

- [ ] **Step 2: 将新的 `patch.size` 与 `patch.sha256` 写回 `release-manifest.json` 并用发布工具端到端验证**

Run: `uv run python scripts/release_firmware.py build --stock z8-qemu/.local/firmware/Z_8_0311.bin --patch build/aio/Z_8_AIO_0501p1.patch --output-dir /tmp/opencode/z8-rel-verify`
Expected: 退出码 0，生成升级包 SHA-256 与 `release-manifest.json` 完全一致。

- [ ] **Step 3: 同步更新 `BASELINE.md`、`docs/release-assets.md`、`docs/release-user-guide.md`、`docs/plan-device-stages.md` 与测试中的冻结常量**

把旧的 `05.01.p1` 冻结值（`0x1F84ADA1`、`43c2385d...`、`2d596688...`、`6c090afc...`、`7420618`）统一更新为新冻结值，确保无残留。

- [ ] **Step 4: 运行发布工具与 GUI 数据测试**

Run: `uv run pytest tests/test_release_tool.py tests/test_gui_data.py tests/test_gui_controller.py -v`
Expected: PASS

- [ ] **Step 5: 提交 Task 4**

```bash
git add release-manifest.json BASELINE.md docs/release-assets.md docs/release-user-guide.md docs/plan-device-stages.md tests/test_release_tool.py tests/test_gui_controller.py tests/test_gui_data.py tests/test_gui_app.py
git commit -m "chore(release): re-freeze 05.01.p1 hashes and patch after spaf default-all-on"
```

---

### Task 5: 登记 `docs/feature-catalog.md`、更新 `README.md` 与 GUI 帮助页，执行全量收尾核验

**Files:**
- Modify: `docs/feature-catalog.md`
- Modify: `README.md`
- Modify: `src/z8aio_gui/help_window.py`
- Modify: `tests/test_gui_app.py`

**Interfaces:**
- Consumes: Task 4 的新升级包 SHA-256 前缀与 `docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md`
- Produces: 更新后的 `docs/feature-catalog.md`（第 4 节新增登记）、`README.md`（已知限制登记并指向上游问题与本修复链接、更新哈希前缀）与同步的 GUI 帮助页（32 项）

- [ ] **Step 1: 更新 `docs/feature-catalog.md` 第 4 节**

在 `### 4. ModFusion 自有适配与工具` 表格中新增一行登记：
- 标题：`单点主体侦测默认全开`（或 `主体侦测开关默认全开`）
- 说明：上游单点主体侦测在首次刷机或恢复出厂设置时默认关闭全部对焦模式的主体识别。本项目在合成阶段通过设置区初始化标记（`ZAF2`）改为默认开启照片全部 10 项和视频全部 7 项，旧版已有勾选配置升级后原样保留，手动关闭后掉电重启仍保持关闭。
- 项目来源：指向 `docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md`。

- [ ] **Step 2: 更新 `README.md`**

1. 在 `## 已知限制` 中新增条目：说明上游单点主体侦测（`z8-single-point-subject-detection`）在首次刷机或重设全部设置后默认关闭所有对焦模式的主体识别开关，但 Z8 ModFusion 已做额外处理改为照片和视频默认全开，并给出指向 `[功能清单（ModFusion 自有适配与工具）](docs/feature-catalog.md#4-modfusion-自有适配与工具)` 的链接。
2. 同步 `README.md` 第 67 行当前升级包的 SHA-256 前缀为新冻结值。

- [ ] **Step 3: 同步 `src/z8aio_gui/help_window.py` 与 `tests/test_gui_app.py`**

在 `FEATURE_GROUPS` 的 `compat` 分组中增加同一条目，将 `FEATURES_SUBTITLE` 的项数从 31 更新为 32，并同步更新 `tests/test_gui_app.py` 中的条目计数断言（31 -> 32，`[9, 10, 3, 2, 5, 2]` -> `[9, 10, 3, 2, 5, 3]`）。

- [ ] **Step 4: 运行全量测试并确认子模块零改动**

Run:
- `uv run pytest -m "not slow" -v`
- `git -C refs/z8-single-point-subject-detection status -s`
- `git diff --submodule=short`

Expected: 所有非 slow 测试全绿；`refs/z8-single-point-subject-detection` 工作区和提交指针完全无改动。

- [ ] **Step 5: 提交 Task 5**

```bash
git add docs/feature-catalog.md README.md src/z8aio_gui/help_window.py tests/test_gui_app.py
git commit -m "docs: register spaf default-all-on fix in feature catalog, README and GUI help"
```