# ModFusion Next 分阶段实施计划

> For agentic workers: follow Subagent-Driven Development (max 3 concurrent subagents; retrieval and simple code on `flash`, medium code on `pro`, high-complexity code and all reviews on `inherit` / Gemini 4 Neon XHigh). Check off every stage with real tests and staged reviews.

目标：在 `.worktrees/modfusion-next`（分支 `feat/modfusion-next`，父提交 `f60756c3`）内完成 ModFusion Next 架构重构、10 个上游子模块接入、7 项整合处理器、2 项 Native Feature、统一配置与 15 类 CLI、完整回归与自动化 `V3` QEMU 冒烟、方案一旧架构清理，以及 Master Prompt §11 要求的全部交付文档。

设计文档：`docs/superpowers/specs/2026-12-18-modfusion-next-design.md`（已通过独立评审并获用户批准）。

## 全局约束

- 主检出目录 `/home/gjk/git-repos/Nikon_Z8_AIO_Firmware` 与全部 10 个上游子模块严禁修改。
- 所有 Python 命令经 `uv run` 在 `.worktrees/modfusion-next` 下执行，上游子进程必须传 `-B` 并设 `PYTHONDONTWRITEBYTECODE=1`、`LC_ALL=C`、`TZ=UTC`，输出隔离到 `build/work/`。
- 仅建模原厂 `nikon-z8-c3.11-stock` 与当前固定组合 `fenestra-z8 V71.7-r32`（内嵌 `NFP v0.5.1`），删除 `r31` 残留，同时保证未知或未验证组合全部拒止。
- 所有提交信息使用英文 Conventional Commits，不包含中文，保留 `f60756c3` 作为历史祖先。
- 严禁在真机刷写，严禁自动做 UI 交互；`V4` 和 `V5` 恒标 `NOT_TESTED`。
- 所有中文文档与回复遵守 `shuo-ren-hua` 与 `simple-english` 规则（无装饰性加粗、无破折号、无黑话）。

---

### Stage 0: 提交设计与实施计划

Files:
- Add: `docs/superpowers/specs/2026-12-18-modfusion-next-design.md`
- Add: `docs/superpowers/plans/2026-12-18-modfusion-next.md`

Steps:
- [ ] 提交设计与实施计划文档（`docs: add ModFusion Next architecture design spec and implementation plan`）。

---

### Stage 1 (Phase 0 & Phase 1): 基线保护、权限清理与完整盘点文档

Files:
- Modify: 修复 `f60756c3` 全部 100 个文件权限 `100755 -> 100644`；更新 `pyproject.toml`（`known-first-party` 加入 `"integration"`）。
- Add: `upstreams/upstreams.lock.yaml`, `upstreams/registry.yaml`, `upstreams/manifests/*.yaml`（10 份上游清单）。
- Add: `docs/migration/golden-baseline.md`, `docs/migration/upstream-inventory.md`, `docs/migration/modification-inventory.md`, `docs/migration/feature-migration-matrix.md`, `docs/migration/feature-mapping.md`。

Verification:
- [ ] 在临时隔离目录运行未改动的旧版 `compose(include_models=True)` 与 `compose(include_models=False)`（复用只读验证过的 `build/base-r32` 副本避免无字体阻断，并在基线文档如实记录复用哈希 `4fea9a02...`），确认产出逐字节匹配 `0xF9CAEA98`（`8bfb5523...` / `1abff5b6...`）与 `0x97D1176C`（`6a49ac51...`），保存只读基线哈希与修改清单。
- [ ] 核对全部 10 个子模块提交哈希与工作树干净。
- [ ] 提交：`chore: fix file modes, lock upstreams, and record Phase 1 inventories`。

---

### Stage 2 (Phase 2 Pre & Phase 3 Core Hardening): 词表统一、消除硬编码与 6 项高危修复基础

Files:
- Modify: `framework/core/{artifacts,context,ids}.py`, `framework/config.py`, `framework/knowledge/{profile,symbols,structures,locator}.py`, `firmware/nikon-z8/profiles/c3.11-{stock,fenestra-r32}.yaml`, `firmware/nikon-z8/regions/{main,ram,reserved}.yaml`, `firmware/nikon-z8/structures/*.yaml`, `firmware/nikon-z8/symbols/*.json`。
- Add: `firmware/nikon-z8/structures/identity.yaml`, `firmware/nikon-z8/evidence/index.yaml`, `policies/resource-allocation.yaml`。
- Delete: `firmware/nikon-z8/profiles/c3.11-fenestra-r31.yaml`, `firmware/nikon-z8/diffs/r31-to-r32.json`。
- Tests: `tests/unit/test_core_and_knowledge.py`。

Key Contracts:
- 证据状态枚举 `EvidenceStatus` 8 值（`VERIFIED`, `PARTIALLY_VERIFIED`, `INFERRED`, `UNKNOWN`, `UNSUPPORTED`, `BLOCKED`, `NOT_TESTED`, `INVALID`），符号默认 `UNKNOWN`，拒止非 `VERIFIED` 送入正式执行。
- 兼容状态枚举 `CompatibilityStatus` 6 值（`VERIFIED`, `PARTIALLY_VERIFIED`, `INCOMPATIBLE`, `UNSUPPORTED`, `BLOCKED`, `NOT_TESTED`）。
- 冲突分类枚举 `ConflictClassification` 5 值（`IDENTICAL`, `COMPOSABLE`, `MUTUALLY_EXCLUSIVE`, `INCOMPATIBLE`, `UNRESOLVED`）。
- Z8 常量（5 个 identity 符号绑定、尾横幅、build_id 偏移与标志、保留字符串 ID 区间、boot copy range、RAM alias window、class_table 边界）全部移入 `firmware/nikon-z8/` FKB。
- `TargetLocator` 6 种定位方式全部可用且严格校验前镜像。

Verification:
- [ ] `uv run pytest tests/unit/test_core_and_knowledge.py -q` 全过。
- [ ] 提交：`refactor(core): unify canonical vocabularies and move Z8 constants to FKB`。

---

### Stage 3 (Phase 2 Upper): Upstream Dependency Manager、Source & Artifact Graphs、Build Graph Resolver

Files:
- Add: `framework/upstream/{__init__,manager,integrity}.py`
- Add: `framework/dependency/{__init__,types,source_graph}.py`
- Add: `framework/artifact/{__init__,graph,store,resolver}.py`
- Tests: `tests/unit/test_upstream_manager.py`, `tests/dependency/test_dependency_and_artifact_graphs.py`。

Key Contracts:
- `UpstreamManager` 加载 `upstreams/upstreams.lock.yaml` 与 `registry.yaml`，检查全部 10 个子模块 HEAD、工作树干净（检测未跟踪/修改文件）、Release 资产（`NikonFirmwarePatch-v0.5.1-toolkit.zip`、`NikonFirmwarePatch-v0.5.1-F-LUT.zip`）哈希与许可证状态。
- `DependencyType` 完整定义 10 种标准依赖类型（含 `EMBEDDED_CAPABILITY_DEPENDENCY`）。
- `SourceDependencyGraph` 建模源码与功能继承链，`ArtifactTransformationGraph` + `BuildGraphResolver` 按输入输出契约拓扑排序阶段（明确支持并行从 `Z_8_0311.bin` 分支构建），禁止由源码链推断二进制顺序。
- `IntermediateArtifactStore` 记录并严格校验每个中间产物 ID、输入/输出 SHA-256、上游提交、工具链版本、已含修改与已嵌入能力。

Verification:
- [ ] `uv run pytest tests/unit/test_upstream_manager.py tests/dependency/ -q` 全过（含脏工作树、哈希失配、循环依赖负向测试）。
- [ ] 提交：`feat(graph): add upstream manager, source graph, and artifact transformation graph`。

---

### Stage 4 (Phase 2 Lower): Capability Registry 与 Compatibility Resolver

Files:
- Add: `framework/capability/{__init__,models,registry}.py`
- Add: `framework/compatibility/{__init__,matrix,resolver}.py`
- Modify: `policies/compatibility.yaml`
- Tests: `tests/compatibility/test_capability_and_compatibility.py`。

Key Contracts:
- `CapabilityRegistry` 登记全部上游、Native 与 Integration 提供的能力与嵌入能力；基于上游提交 + 补丁语义证据（如 Fenestra `assets/nfp_v050/manifest.json` 锁定 `25fefa1e` + 1,323 位点零缺口审计）做去重，严禁仅按名称去重。
- `CompatibilityResolver` 评估任意固件 Profile、上游版本与功能组合，返回 6 种标准状态与具体原因；验证通过仅限当前固定组合（`nikon-z8-c3.11-stock` -> `fenestra-z8 c027a6b6` + embedded `NFP 25fefa1e` + `spaf f1f6ac97` + `card_wav 2e3fdebc` + `expeed7_models ba7270a6`），拒绝 `c3.11-stock` 无 Fenestra 叠加层、拒绝非 v0.5.1 NFP、拒绝未知提交、拒绝关闭 extbank。
- 包含 Pairwise 探索性功能与模型选项组合评估测试。

Verification:
- [ ] `uv run pytest tests/compatibility/ -q` 全过。
- [ ] 提交：`feat(compat): implement capability registry and compatibility resolver`。

---

### Stage 5 (Phase 3): 18 种 Modification IR、16 类 Conflict Resolver、Resource Allocator 与 Global Planner

Files:
- Modify: `framework/modification/{__init__,models,operations,manifest}.py`（新增 `registry.py` 统一管理三类来源与 `supersedes`/`executable` 字段）
- Add: `framework/conflict/{__init__,models,detector,resolver}.py`（迁出旧 `framework/planner/{conflicts,resolver}.py`）
- Modify: `framework/resources/{registry,code_allocator,hook_registry,id_allocator}.py`
- Modify: `framework/planner/{__init__,dependencies,build_plan}.py`
- Modify: `policies/conflicts.yaml`（完整迁移原 `rules/reconciliation.json` 全部 24 条规则）
- Tests: `tests/unit/test_modifications.py`, `tests/unit/test_conflict_resolver.py`, `tests/unit/test_resource_allocator.py`, `tests/unit/test_planner.py`。

Key Contracts:
- 补齐 §3.7 全部 18 种操作模型；区分 `UPSTREAM_DERIVED`、`MODFUSION_NATIVE`、`INTEGRATION_DERIVED`；支持 `supersedes` 与 `executable` 标志。
- `ConflictDetector` 覆盖全部 16 类检测（含底座写入集冲突、同 Feature 重叠、Hook/Trampoline/ID/Code Cave/语义/结构/顺序/跳转范围/前置条件冲突）；`ConflictResolver` 归入 5 类分类，消除全部透传放行与弱 `IDENTICAL` 去重。
- `CodeAllocator` 与 `IdAllocator` 从 FKB 与 `policies/resource-allocation.yaml` 加载区域和保留区间，支持分配结果直接回写（确定性对齐：`0x1000` 给前 6 槽，`0x200` 给 `cwburst`）。
- 清除 `framework/planner/` 内全部硬编码功能名。

Verification:
- [ ] `uv run pytest tests/unit/test_modifications.py tests/unit/test_conflict_resolver.py tests/unit/test_resource_allocator.py tests/unit/test_planner.py -q` 全过。
- [ ] 提交：`feat(core): complete 18-op IR, 16-check conflict resolver, and FKB-driven allocator`。

---

### Stage 6 (Phase 4): Adapter Framework、4 个真实上游 Adapter 与 4 个 Provider

Files:
- Add: `framework/adapter/{__init__,base,contract,registry}.py`
- Add: `adapters/common/{__init__,isolation,diff_extract}.py`
- Add: `adapters/fenestra_z8/{__init__,adapter.py,adapter.yaml,capabilities.yaml}`
- Add: `adapters/nikon_firmware_patch/{__init__,adapter.py,adapter.yaml,capabilities.yaml,parity.py}`
- Add: `adapters/spaf/{__init__,adapter.py,adapter.yaml,capabilities.yaml}`
- Add: `adapters/card_wav/{__init__,adapter.py,adapter.yaml,capabilities.yaml}`
- Add: `adapters/providers/{__init__,expeed7_models.py,nikon_fw_key_tool.py,envelope.py,companion_tools.py}`
- Tests: `tests/adapters/test_fenestra_adapter.py`, `tests/adapters/test_nfp_adapter.py`, `tests/adapters/test_spaf_adapter.py`, `tests/adapters/test_cardwav_adapter.py`, `tests/adapters/test_providers.py`。

Key Contracts:
- 所有 Adapter 零引用 `src/z8aio/` 旧合成模块，严格遵守隔离目录与 `PYTHONDONTWRITEBYTECODE=1` + `-B`。
- `fenestra_z8` Adapter：优先校验复用可信缓存中间产物（验证 `main_sha256`、`package_sha256`、`build_id`、上游提交 `c027a6b6`），缺失时隔离调用 `refs/fenestra-z8/research/z8-live/from-stock-v71r7/build.py --variant nofenestra`，产出不可变 `fenestra_base_main` Artifact、底座 diff 写入集与 4 条 NFP v0.5.1 `EMBEDDED_CAPABILITY_DEPENDENCY`。
- `nikon_firmware_patch` Adapter：核验 `refs/NikonFirmwarePatch`（`25fefa1e`）与 `NikonFirmwarePatch-v0.5.1-toolkit.zip`，解析 `compiled.json` 与 `combinations.json`，提供 1,323 位点等价审计，被嵌入时标为 `SKIPPED_EMBEDDED` 并保留来源。
- `spaf` Adapter：直接解析 `refs/z8-single-point-subject-detection/data/` 5 份原始文件，核验 `core_lite.bin`/`arena_v35.bin` 哈希，输出标准 `Modification`。
- `card_wav` Adapter：隔离调用 `python -B -m z8cardwav build`，拆出 `in_main`、`bss_site`、`appended-tables`、`appended-unit` 输出标准 `Modification`，并校验 `refs/z8-card-wav` 零污染。
- `expeed7_models` Provider：校验子模块 `ba7270a6`，验证 7 类 15 个模型 Z8M1/CRC32/SHA-256，产出 `DataReplacement` 修改并标明 `PERMISSION_REQUIRED`。
- `nikon_fw_key_tool` 与 `envelope` Provider：提供 `.bin -> stock_main.bi` 解包、独立解封校验与变长包重封。

Verification:
- [ ] `uv run pytest tests/adapters/ -q` 全过，且全部 10 个子模块 `git status --porcelain` 为空。
- [ ] 提交：`feat(adapters): implement isolated native adapters and resource providers`。

---

### Stage 7 (Phase 5): Integration Layer（7 个真实整合处理器）与 2 个 Native Feature

Files:
- Add: `framework/integration/{__init__,engine,base}.py`
- Add: `integration/registry/integrations.yaml`
- Add: `integration/composers/{__init__,spaf_relocation.py,spaf_menu_filter.py,extbank_persistence.py,text_chain.py,nraw_hook.py,liveguard.py,cwburst.py}`
- Add: `features/native/spaf_defaults/{feature.yaml,generator.py}`
- Add: `features/native/identity/{feature.yaml,generator.py}`
- Tests: `tests/integration/test_integration_composers.py`, `tests/integration/test_native_features.py`, `tests/integration/test_unicorn_execution.py`。

Key Contracts:
- 所有 7 个 Composer 与 2 个 Native Feature 全部自包含在 Next 架构中，零调用 `src/z8aio/` 旧合成模块，动态从 `CodeAllocator`/`IdAllocator` 获取分配地址与 ID 并真正编码 ARM64 指令回写到字节。
- `IntegrationEngine` 按 Master Prompt §3.12 12 步流程运行，对载荷改写产出带 `supersedes` 的 `INTEGRATION_DERIVED` 修改，对落位后挂钩声明 DAG 依赖与严格前镜像，并触发复规划确认零新冲突。
- Unicorn 仿真测试覆盖：三方文本链命中与落空栈平衡、SPAF 重定位等价、N-RAW 映射、spaf 默认全开 6 场景、Liveguard 命中与未命中、cwburst 5 类 kind 门掩码与序列收尾释放。

Verification:
- [ ] `uv run pytest tests/integration/ -q` 全过。
- [ ] 提交：`feat(integration): implement integration layer, 7 composers, and native features`。

---

### Stage 8 (Phase 6): Unified Patch Engine、全部构建期审计、V0 到 V3 验证与强制 Release Gate

Files:
- Modify: `framework/engine/{linker,executor,transaction,writeset}.py`
- Modify: `framework/audit/{__init__,engine.py}`（并加 `checks.py` 承载新 ID、启动拷贝终点、extbank 终检、cwburst 终检、models 确认、RAM 别名普查与指针/DS 审计）
- Modify: `framework/provenance/graph.py`
- Modify: `framework/validation/{__init__,models,engine.py}` + Add: `framework/validation/qemu_runner.py`
- Modify: `framework/release/{__init__,gates,manifest}.py`, `policies/release-gates.yaml`
- Modify: `framework/orchestrator.py`
- Tests: `tests/unit/test_patch_engine_and_gates.py`, `tests/unit/test_audit_and_provenance.py`。

Key Contracts:
- `OperationExecutor` 封堵全部 5 处前镜像绕过，拒绝任何 `executable=False` 步骤，移除全部硬编码符号名（全部从 FKB 读取）。
- `BuildTransaction.commit()` 改为仅原子替换本构建产物文件，绝不 `rmtree` 无关输出目录，并把容器重封与 CRC 校验纳入事务。
- `AuditEngine` 完整覆盖零未声明写入、单写者与 24 条对账覆盖、新字符串 ID、启动拷贝终点 `0x40C00000`、extbank、cwburst、models、RAM 别名排斥与普查、指针与 DS 审计。
- `ValidationEngine` 实现真实 `V0`、`V1`、`V2`、`V3`（调用 `qemu_runner` 跑 `QEMU-S1` 到 `QEMU-S3c`），`V4`/`V5` 恒标 `NOT_TESTED`。
- `ReleaseManager` 强制执行四轴门禁，失败抛 `ReleaseGateError` 且不落盘，绝不将 `NOT_TESTED`/`PARTIALLY_VERIFIED` 伪装为 `VERIFIED`，输出完整 §3.17 `build-manifest.json`。

Verification:
- [ ] `uv run pytest tests/unit/test_patch_engine_and_gates.py tests/unit/test_audit_and_provenance.py -q` 全过。
- [ ] 提交：`feat(engine): harden patch engine, full audits, V0-V3 validation, and release gates`。

---

### Stage 9 (§6): 统一配置 v2 与 15 类职责 `modfusion` CLI

Files:
- Modify: `modfusion.yaml`, `framework/config.py`, `framework/cli.py`, `src/z8aio/next_cli.py`。
- Tests: `tests/unit/test_config_and_cli.py`。

Key Contracts:
- `modfusion.yaml` 升级为 `modfusion-config/v2`（`firmware.profile: nikon-z8-c3.11-stock`、`upstreams`、`features`、`integration`、`conflicts`、`validation`、`output`），严格 Schema 校验。
- `modfusion` CLI 完整覆盖 §6.2 15 类命令，全局 `--repo-root` 对全部子命令生效，`modfusion build --config modfusion.yaml` 从原厂 `Z_8_0311.bin` 直接跑通端到端构建。

Verification:
- [ ] `uv run pytest tests/unit/test_config_and_cli.py -q` 与真实 CLI 冒烟命令全部通过。
- [ ] 提交：`feat(cli): upgrade modfusion.yaml v2 schema and 15-command unified CLI`。

---

### Stage 10 (Phase 7): 全量回归、Golden Baseline 差分与自动化 `V3` QEMU 冒烟

Files:
- Add: `tests/regression/test_golden_baseline_regression.py`
- Add: `tests/end_to_end/test_e2e_build_and_qemu.py`
- Add: `docs/testing/regression-report.md`, `docs/testing/build-validation.md`。

Verification:
- [ ] 端到端运行 `modfusion build --config modfusion.yaml`（默认 7 类模型）与无模型基础配置，对比 Golden Baseline `0xF9CAEA98` 与 `0x97D1176C`（验证 0 字节差异与双跑确定性一致）。
- [ ] 运行独立解包校验（全部 5 个模块 CRC + 包级 CRC）与 NFP v0.5.1 1,323 位点覆盖审计。
- [ ] 实际运行 `V3` 自动化非 UI `z8-qemu` 冒烟（`QEMU-S1` 无卡引导 208 项检查、`QEMU-S2` 链上 `0x401EC618` 探针、`QEMU-S3` 空卡激活、`QEMU-S3b` `SAFE.FLAG` 旁路、`QEMU-S3c` 旧卡兼容），挂载前一律稀疏复制临时卡镜像。
- [ ] 阶段评审（`inherit` 模型）：核验全部回归与 QEMU 真实日志证据。
- [ ] 提交：`test(regression): verify bit-exact golden parity and V3 automated QEMU smoke`。

---

### Stage 11 (Phase 8, 方案一): 删除旧合成架构与过渡桥接

Files:
- Delete: `src/z8aio/{compose,base,chain,cwburst,extbank,liveguard,menus,nraw,relocate,rules,spaf_defaults,fixtures,env,smoke}.py`, `src/z8aio/harvest/`, `src/z8aio/audit/`, `rules/reconciliation.json`, `adapters/legacy/`, `adapters/binary_patch/`, `adapters/upstream/`, `features/{fenestra,nfp,spaf,card-wav,extbank,models,identity}/`, `docs/architecture-migration.md`, `tests/next/`, 以及依赖已删旧合成模块的旧单测文件。
- Modify: `scripts/build_release_patch.py`（改由 ModFusion Next `build_firmware()` 与 Next Provider 生成补丁与 1,920 组合表）；`tests/test_models.py`（改由 Next Provider 读取 `stock_main`）。
- Retain: `src/z8aio/{__init__,release,envelope,identity,models,pcnnp,qdata,writeset}.py`（8 个轻量用户补丁模块）+ `src/z8aio/next_cli.py`（不在 `KIT_SRC_MODULES` 内）+ `src/z8aio_gui/` + 发布与 GUI 打包脚本。

Verification:
- [ ] 运行 `scripts/build_release_patch.py` 验证产出 `Z_8_AIO_0501p1.patch`（`f17853cd...`）与 `model-combinations.json`（`69f42cb3...`）与 `release-manifest.json` 逐字节一致。
- [ ] 运行全部保留与新增测试套件（含 400 余项 `tests/test_release_tool.py`、`tests/test_models.py`、`tests/test_gui_*.py`）全部绿灯。
- [ ] 确认全仓 grep 无残留旧合成引擎入口与 `adapters.legacy` 引用。
- [ ] 提交：`refactor(legacy): remove legacy composition engine and migrate patch builder to Next`。

---

### Stage 12 (Phase 9): 交付文档、最终评审与发布就绪

Files:
- Add: Master Prompt §11.2 到 §11.6 要求的全部文档（`docs/architecture/*.md`、`docs/migration/*.md`、`docs/compatibility/*.md`、`docs/testing/*.md`、`docs/release/*.md`），其中 `docs/migration/legacy-removal.md` 完整记录方案一清理结果与方案二后续迁移计划。

Verification:
- [ ] 运行 `uv run modfusion upstream verify` 确认 10 个子模块零修改、零污染、哈希完全匹配。
- [ ] 运行 `uv run ruff check`、`uv run ruff format --check` 与完整 `uv run pytest` 测试套件全绿。
- [ ] 派发独立最终评审子代理（`inherit` / Gemini 4 Neon XHigh），逐条核对 Master Prompt §12 A 到 H 全部验收清单、代码质量与文档事实一致性。
- [ ] 修复最终评审发现的全部问题，复跑测试确认绿灯。
- [ ] 提交：`docs: complete ModFusion Next architecture, migration, compatibility, testing, and release docs`。
