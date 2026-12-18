# ModFusion Next 架构重构与上游迁移设计方案

日期：2026-12-18。状态：已通过独立设计评审，待用户审阅确认。

工作区：`.worktrees/modfusion-next`（分支 `feat/modfusion-next`，起点为 `dx1937400251-netizen/z8-modfusion-next/main` 提交 `f60756c329eebe0db6d43550fe9538a4cfb8b297`，保留原作者提交历史与署名）。主检出目录 `/home/gjk/git-repos/Nikon_Z8_AIO_Firmware` 与全部 10 个上游子模块在本次实施中保持只读，不作任何修改。

规范依据：`/mnt/e/0.下载/ModFusion Next Final Master Prompt.md`（下文简称「Master Prompt」）。

约定：VA 指 EL1 虚拟地址，在 MAIN 镜像内等于文件偏移加 `0x40160000`。RAM 地址指 40 位 DRAM 运行时地址。钩子（hook）指改写原厂指令使其跳往补丁代码的位点。跳板（trampoline）指放在零区里用于衔接钩子与原厂代码的小段指令。底座指由 `fenestra-z8` 构建出的中间 MAIN 镜像。

---

## 1. 目标与已确认范围决策

本次实施把 `z8-modfusion` 从旧版过程式合成流水线一次性迁移到完整的 ModFusion Next 分层架构，使最终交付完全满足 Master Prompt 第 1 章到第 13 章的要求与第 12 章 A 到 H 全部验收条目。用户只需要提供身份可信的原厂 Nikon Z8 C 3.11 升级包 `Z_8_0311.bin`，通过统一配置 `modfusion.yaml` 和统一命令 `modfusion` 就能完成上游完整性核验、依赖与产物图解析、兼容性判断、上游隔离构建、嵌入能力识别去重、跨上游整合、冲突裁决、资源分配、统一补丁写入、来源审计、静态与仿真验证，以及受发布门禁控制的产物输出。

实施严格遵循用户已确认的三项范围决策：

1. Phase 8 旧架构清理采用方案一，并记录方案二作为后续计划。方案一彻底删除开发者侧旧固件合成引擎（`src/z8aio/compose.py`、`base.py`、`harvest/`、`audit/`、`chain.py`、`relocate.py`、`rules/reconciliation.json`、`adapters/legacy/` 等），把 `scripts/build_release_patch.py` 切换到 ModFusion Next，并把自动化 QEMU 冒烟迁入 Next 验证层。普通用户侧预编译补丁分发工具与 Windows GUI 所需的 8 个纯标准库轻量模块（`src/z8aio/{__init__,release,envelope,identity,models,pcnnp,qdata,writeset}.py`）和 `src/z8aio_gui/` 保持轻量独立，不引入 Next 冲突分析框架。方案二的完整迁移步骤记入本文第 8.2 节与 `docs/migration/legacy-removal.md`，留待后续独立推进。
2. 兼容性矩阵和上游版本模型只覆盖当前固定的组合：原厂 `Nikon Z8 C 3.11`（`Z_8_0311.bin`）、`fenestra-z8 V71.7-r32`（`c027a6b6`）、内嵌 `NikonFirmwarePatch v0.5.1`（`25fefa1e`）、`z8-single-point-subject-detection v36-lite`（`f1f6ac97`）、`z8-card-wav v0.1.1`（`2e3fdebc`）和 `expeed7-models`（`ba7270a6`）。本轮不纳入历史 `r31` 与 `NFP v0.5.0`/`v0.5.2`。同时，架构保留独立的原厂 `nikon-z8-c3.11-stock` Profile，并具备识别、评估并拦截任意未知或未验证版本组合的能力。
3. 最终回归阶段接入并实跑非 UI 交互的自动化 `z8-qemu` 冒烟测试，对应 Next 验证体系的 `V3` 层级（包含 5 项非 UI 探针：`QEMU-S1` 无卡引导、`QEMU-S2` 文本链与处理器命中、`QEMU-S3` 空 `FENESTRA` 激活态、`QEMU-S3b` `SAFE.FLAG` 旁路、`QEMU-S3c` 旧卡兼容），验证 ModFusion Next 最终产物。涉及 UI 交互的 `V4` 与真实 Nikon Z8 设备刷机的 `V5` 不执行，在报告与清单中如实标记为 `NOT_TESTED`。

六条不可违反的架构约束贯穿全程：上游项目不可变；所有固件修改上游通过独立 Native Adapter 接入且优先调用上游原始构建工具；所有最终写入必须经过唯一 Unified Patch Engine；不保留永久 Legacy 合成通道；既有全部功能、隐藏检查与资源不得静默丢失；验证状态诚实可追溯且绝不在真机执行刷写。

---

## 2. 现有分支 `f60756c3` 的处置与优先修复

提交 `f60756c3` 新增了 98 个文件并修改了 `pyproject.toml` 与 `uv.lock`（共 100 个文件、约 12,861 行），但它依据的是另一份旧草案（v0.1.0），且真实固件路径只通过 `adapters/legacy/real_z8_bridge.py` 回放旧版 `compose()` 的结果。我们将它定位为 Phase 3 内核骨架起点，对其做四类处置。

### 2.1 保留并扩展的 15 个底层模块

以下模块的底层机制有效，保留并在其上补齐规范模型与接口：

- `framework/core/{artifacts,context,ids}.py`
- `framework/knowledge/{profile,symbols,structures,locator}.py`
- `framework/modification/{models,operations}.py`
- `framework/planner/dependencies.py`
- `framework/resources/{registry,code_allocator}.py`
- `framework/engine/{linker,transaction}.py`
- `framework/provenance/graph.py`

### 2.2 必须优先修复的 6 项高危安全与验证诚信缺陷

在开展 Adapter 迁移之前，必须先封堵会产出错误固件或虚假标签的 6 类缺陷：

1. V0 验证造假：`framework/validation/engine.py` 原本不做任何检查直接写入 `PASS`。改为真实校验输入包与 MAIN 的 SHA-256、Profile 匹配、全部 10 个上游提交与工作树完整性、资产哈希、Adapter 输入输出契约和修改前镜像。
2. 发布门禁不拦截与状态标签失实：`framework/release/gates.py` 忽略策略字段，`manifest.py` 不检查门禁结果就直接写盘，且在 `V3` 到 `V5` 为 `NOT_TESTED` 时仍输出 `status: VERIFIED`，`allow_unverified_release` 从未被读取。改为强制门禁拦截，任一必需门禁失败即抛 `ReleaseGateError` 且不提交最终固件。在 `release` 档位下强制拒绝 `allow_unverified_release=true`（Master Prompt §3.19）；在 `dev` 档位下 `allow_unverified_release=true` 仅允许写出内部测试产物，但绝不把 `PARTIALLY_VERIFIED` 或 `NOT_TESTED` 改写成 `VERIFIED`。
3. 前镜像检查 5 处绕过：`OperationExecutor._apply_replace` 存在盲目 `cur == new_bytes` 捷径；`HookInstall` 省略 `old_instruction_hex` 时信任当前字节；`DataReplace` 省略 `old_hex`/`old_sha256` 时放行；`IdentityUpdate` 写入前不校验边界与预期前镜像；`StructureTransform`（`transform_action="add_delta"`）直接读取当前字节而不核对预期前镜像。改为在 `_apply_replace` 中默认严格要求 `cur == old_bytes`，移除盲目 `cur == new_bytes` 捷径。跨层完全相同的修改改由 `ConflictResolver` 按 `IDENTICAL` 在规划期去重；确有幂等契约的写入必须显式声明 `allow_idempotent=True` 并携带非空 `old_bytes` 与基线镜像核对。其余 4 处全部强制要求并校验预期前镜像（`old_hex` 或 `old_sha256`），仅允许对新增追加零区豁免。
4. 可执行的 NOP 占位修改：离线模式在 `features/nfp/generator.py` 和 `features/card-wav/generator.py` 生成 10 到 14 条 `nop` 跳板，且引擎不区分占位与真实修改。改为给 `Modification` 增加显式 `executable: bool` 标记；离线规划模式只允许产出 `executable=False` 的符号占位记录，Unified Patch Engine 遇到任何 `executable=False` 步骤必须拒绝执行。
5. CLI 正式构建路径错误与输出目录误删：`modfusion.yaml` 指向 `Z_8_0311.bin`，而 `context.py` 把 99 MB 加密升级包直接当成 MAIN 镜像；`--repo-root` 被 `plan`/`build` 忽略；`BuildTransaction.commit()` 直接 `shutil.rmtree(out_dir)` 删除整个输出目录。改为通过 Artifact Transformation Graph 自动完成 `.bin` 解包、底座构建或已验证缓存复用、修改应用和容器重封；`commit()` 仅原子替换本构建声明的产物文件，不删除无关目录内容；正确传递 `--repo-root`。
6. 未验证组合与冲突处置放行：`extbank` 被做成可单独关闭的开关，关闭后产生旧架构从未验证过的损坏固件；`ConflictResolver` 对 `CHAIN`/`RELOCATE`/`REBUILD`/`COMPOSE` 查到策略后直接放行，自动 `IDENTICAL` 去重只比对新字节和起始偏移，同 Feature 内有依赖关系的修改免检重叠。改为把 `extbank` 持久化修复纳入 Integration Layer 的强制整合规则（当 SPAF 启用时自动生效），所有冲突策略必须对应真实执行器或整合处理器，禁止查表后直接放行。

### 2.3 同步清理与规范统一项

- 词表统一：证据状态统一采用 Master Prompt §1.6 的 8 种标准值（`VERIFIED`、`PARTIALLY_VERIFIED`、`INFERRED`、`UNKNOWN`、`UNSUPPORTED`、`BLOCKED`、`NOT_TESTED`、`INVALID`），兼容状态统一采用 §3.10 的 6 种标准值（`VERIFIED`、`PARTIALLY_VERIFIED`、`INCOMPATIBLE`、`UNSUPPORTED`、`BLOCKED`、`NOT_TESTED`），冲突分类统一采用 §3.14 的 5 种标准值（`IDENTICAL`、`COMPOSABLE`、`MUTUALLY_EXCLUSIVE`、`INCOMPATIBLE`、`UNRESOLVED`）。符号表默认证据等级改为 `UNKNOWN`，严禁将 `UNKNOWN`/`INVALID`/`INFERRED` 送入正式执行。
- 消除 `framework/` 内全部机型、功能与符号名硬编码（包括 `identity` 5 个符号名、`0x9E060`、`81_807_709`、保留字符串区间、尾横幅长度和 `z8aio.envelope` 直接导入），全部迁入 `firmware/nikon-z8/` 知识库或 Provider 接口。
- 删除历史 `r31` 冗余文件（`firmware/nikon-z8/profiles/c3.11-fenestra-r31.yaml`、`firmware/nikon-z8/diffs/r31-to-r32.json`）及符号表中的 `r31` 条目。
- 替换并清理 `f60756c3` 的全部 v0.1.0 过渡目录与无用代码：旧 `features/{fenestra,nfp,spaf,card-wav,extbank,models,identity}/`（改为 `adapters/`、`integration/` 与 `features/native/`）、`adapters/binary_patch/`、`adapters/upstream/`、`docs/architecture-migration.md`、`tests/next/`、不生成代码的旧 `ChainBuilder`、`load_legacy_reconciliation_json`、旧 `CompatibilityMatrix`、`select_tests_for_plan`、`FirmwareDiff`、重复 `WriteSet` 无用接口、内嵌默认门禁策略与占位 Artifact 路径。`adapters/legacy/` 仅在 Phase 7 回归对照期间保留，Phase 8 彻底删除。
- 修复 `f60756c3` 遗留的全部 100 个文件权限 `100755 -> 100644`。ModFusion 内部 `MODFUSION_NATIVE` 与 `INTEGRATION_DERIVED` 模块的修订号改为在运行时从当前 ModFusion Git HEAD 或包版本动态解析，不再把 `revision: "main"` 写死在 YAML 中。更新 `pyproject.toml` 的 `[tool.ruff.lint.isort] known-first-party` 加入 `"integration"`，统一执行 `ruff check` 与 `ruff format`。

---

## 3. 总体架构与 17 个核心组件设计

ModFusion Next 按 Master Prompt §3.1 划分为 17 个职责单一的组件，模块之间只通过显式不可变数据模型通信，不允许跨层共享可变全局状态。

### 3.1 目录结构与职责边界

```text
upstreams/
  upstreams.lock.yaml          # 10 个子模块与 Release 资产的锁定提交、哈希与许可
  registry.yaml                # 上游元数据、角色分类、源码依赖与工具链声明
  manifests/                   # 各上游独立清单（10 份）

adapters/
  common/                      # 隔离工作区、子进程无字节码运行器、二进制差分提取工具
  fenestra_z8/                 # Build Adapter：调用 from-stock-v71r7/build.py 产 r32 底座
  nikon_firmware_patch/        # Source/Binary Adapter：解析 NFP v0.5.1 与嵌入覆盖审计
  spaf/                        # Binary/Source Adapter：解析 spaf v36-lite 5 份原始数据
  card_wav/                    # Build Adapter：隔离调用 z8cardwav 编译提取修改
  providers/                   # 非补丁依赖提供者（expeed7_models、nikon_fw_key_tool、
                               # z8_card_wav_envelope、companion_tools）

integration/
  registry/                    # Integration Feature 声明清单
  policies/                    # 跨上游整合规则
  composers/                   # 7 个真实整合处理器（真正计算并回写指令与字节）
  modifications/               # 整合产生的 INTEGRATION_DERIVED 修改工厂

features/
  native/
    identity/                  # ModFusion 原生：5 处身份位点与 Build ID 终写
    spaf_defaults/             # ModFusion 原生：照片 10 项 + 视频 7 项默认全开跳板

firmware/
  nikon-z8/
    profiles/                  # c3.11-stock.yaml、c3.11-fenestra-r32.yaml
    symbols/                   # functions.json、globals.json、hooks.json（含完整证据）
    structures/                # settings.yaml、capture.yaml、audio.yaml、identity.yaml
    regions/                   # main.yaml、ram.yaml、reserved.yaml（含保留字符串 ID 段）
    evidence/                  # 静态/仿真/真机验证证据索引

framework/
  config.py                    # modfusion.yaml v2 配置加载、Schema 校验与序列化
  core/                        # Address、FirmwareArtifact、BuildConfig、BuildContext、标准枚举
  upstream/                    # Upstream Dependency Manager 与完整性校验器
  dependency/                  # Source Dependency Graph 与 10 种依赖类型模型
  artifact/                    # Artifact Transformation Graph、Build Graph Resolver、中间产物库
  knowledge/                   # FirmwareProfile、KnowledgeBase、SymbolRegistry、TargetLocator
  capability/                  # Capability Registry 与语义等价去重器
  compatibility/               # Compatibility Resolver 与机器可读兼容矩阵
  adapter/                     # Adapter 抽象基类、输入输出契约校验、Adapter Registry
  modification/                # 18 种 OperationSpec、Modification IR、Unified Registry
  integration/                 # Integration Layer 12 步编排引擎与复规划接口
  planner/                     # Global Modification Planner、DAG 调度、BuildPlan
  conflict/                    # 16 类冲突检测器、5 类冲突分类、策略执行器（自 planner/ 迁出）
  resources/                   # OccupancyMap、CodeAllocator、HookRegistry、IdAllocator
  engine/                      # ARM64 Linker、OperationExecutor、BuildTransaction、PatchEngine
  audit/                       # AuditEngine（含全部旧构建期审计）
  provenance/                  # ProvenanceGraph（独立保留，支持字节级反查与内嵌 NFP 追溯）
  validation/                  # ValidationEngine（V0 到 V5）与 qemu_runner（V3 非 UI 冒烟）
  release/                     # ReleaseGateEvaluator、BuildManifest、ReleaseManager
  orchestrator.py              # 无功能名硬编码的主编排器
  cli.py                       # 统一 modfusion CLI（覆盖 §6.2 全部 15 类职责）

policies/
  compatibility.yaml           # 机器可读组合兼容矩阵
  conflicts.yaml               # 覆盖全部 24 条原对账规则及语义冲突的裁决表
  resource-allocation.yaml     # 代码区、跳板、字符串 ID 与 RAM 别名分配策略
  release-gates.yaml           # dev 与 release 发布门禁规则
```

### 3.2 17 个核心组件的精确职责

1. Upstream Dependency Manager (`framework/upstream/`)：加载 `upstreams/upstreams.lock.yaml` 与 `registry.yaml`，逐一核对全部 10 个子模块的 `git rev-parse HEAD`、工作树是否干净（无未提交改动与污染文件）、以及 Release 资产（`NikonFirmwarePatch-v0.5.1-toolkit.zip`，另将 `NikonFirmwarePatch-v0.5.1-F-LUT.zip` 作为 GUI 配套资产校验）和宿主机字体 `/mnt/c/Windows/Fonts/msyh.ttc` 的 SHA-256。所有上游子进程强制在 `build/work/<adapter>/<run-id>/` 隔离目录执行，并注入 `PYTHONDONTWRITEBYTECODE=1`、`-B`、`LC_ALL=C` 与 `TZ=UTC`，同时记录工具链版本（`llvm-18.1.8-noble`、`llvm-21.1.8-ubuntu`、`llvm-19.1.7`、`z8-qemu` 二进制哈希 `0d388fde...`）。
2. Source Dependency Graph (`framework/dependency/`)：建模上游之间的源码、工具、功能、资源与嵌入继承关系，完整定义 Master Prompt §3.4 的 10 种依赖类型：`SOURCE_DEPENDENCY`、`BUILD_TOOL_DEPENDENCY`、`FEATURE_DEPENDENCY`、`CAPABILITY_DEPENDENCY`、`ARTIFACT_DEPENDENCY`、`VERSION_CONSTRAINT`、`EMBEDDED_CAPABILITY_DEPENDENCY`、`RUNTIME_DEPENDENCY`、`RESOURCE_DEPENDENCY`、`MUTUAL_EXCLUSION`。在本项目中，它显式记录 `Nikon Stock C 3.11 -> NikonFirmwarePatch v0.5.1 -> fenestra-z8 V71.7-r32 -> ModFusion`，以及 `fenestra-z8` 对 `z8-qemu-ycx81` 的 `BUILD_TOOL_DEPENDENCY`。
3. Artifact Transformation Graph & Build Graph Resolver (`framework/artifact/`)：把真实的二进制输入输出转换与源码继承分离。实际转换图如下：
   ```text
   Z_8_0311.bin (stock_package, profile=nikon-z8-c3.11-stock, 99,051,117 B, d67413c2...)
     |--[nikon_fw_key_tool / envelope unpack]--> stock_main.bi (81,807,709 B, 2b43a31c...)
     |--[fenestra_z8 Build Adapter + z8-qemu-ycx81 + msyh.ttc]--> fenestra_base_main
     |     (profile=nikon-z8-c3.11-fenestra-r32, 81,807,709 B, 4fea9a02..., 0xB5D0BEF5,
     |      已内嵌 NFP v0.5.1 4 组能力，作为不可变中间产物，可按完整哈希与元数据命中本地缓存)
     |--[spaf Adapter (输入 stock_main.bi + data/*)]------------> SPAF Modifications
     |--[card_wav Build Adapter (输入 Z_8_0311.bin)]------------> card-wav Modifications
     |--[nfp Adapter (输入 Z_8_0311.bin + toolkit.zip)]---------> NFP Capabilities + 嵌入覆盖审计
     |--[expeed7_models Provider (输入 stock_main.bi + .BIN)]---> Model DataReplacement Modifications
     v
   Unified Modification Registry -> Integration Layer -> Global Planner -> Conflict Resolver -> Resource Allocator
     v
   Unified Patch Engine (以 fenestra_base_main 为基线，执行全部已规划 Modification)
     v
   final_main (81,856,277 B) --[z8_card_wav_envelope repack]--> Z_8_AIO_0501p1.bin (99,099,685 B)
   ```
   Build Graph Resolver 按各 Adapter 声明的输入输出契约拓扑排序，生成可执行阶段图，禁止根据源码继承链强行构造 `Stock -> NFP Binary -> Fenestra Binary`。每个中间产物记录独立 Artifact ID、输入/输出 SHA-256、上游提交、资产哈希、工具链版本、已含修改集、已嵌入能力与图位置；若本地缓存目录存在同名中间产物，必须核验全部哈希与元数据完全一致才允许复用。
4. Firmware Profile & Knowledge Base (`framework/knowledge/`, `firmware/nikon-z8/`)：仅保留 `nikon-z8-c3.11-stock` 与 `nikon-z8-c3.11-fenestra-r32` 两个 Profile。原厂输入包固定识别为 `nikon-z8-c3.11-stock`；经 `fenestra_z8` 阶段产出的中间底座镜像具有 `nikon-z8-c3.11-fenestra-r32` Profile。把原来散落在 `framework/` 中的 Z8 专有定义全部迁入 FKB：`identity` 5 个符号角色绑定、尾横幅格式与长度、`build_id` 偏移与高位标志、`boot.copy_end` 区域、保留字符串 ID 区间（NFP `[0xC41, 0xCB2)`、Fenestra `[0xC52, 0xCB6)`、r31/r32 `[0x1F40, 0x1F4B)` 与 `[0x1F50, 0x1F70)`、最大 12 位 ID `0xFFF`、卡上快门音最小模块页 `10`）、RAM 别名窗口 `[0x4B13000, 0x4DC0000)` -> `0xA02808000`、`class_table` 边界。`TargetLocator` 全部 6 种定位方式（`EXACT_ADDRESS`、`SEMANTIC_SYMBOL`、`BYTE_SIGNATURE`、`INSTRUCTION_PATTERN`、`CONTROL_FLOW`、`STRUCTURE_FIELD`）全部接入 `GlobalPlanner` 且严格核对前镜像。
5. Capability Registry (`framework/capability/`)：统一登记每个上游 Adapter、Native Feature 与 Integration Feature 提供、依赖和嵌入的 `Capability`。每个条目包含 `capability_id`、提供者、来源类别、上游/实现版本、依赖能力、已嵌入能力、是否可独立开关、实现身份与等价证据、验证状态和固件约束。Fenestra r32 底座显式声明嵌入 `nfp.video_recording`、`nfp.log_colour`、`nfp.still_photo_tools`、`nfp.raw_precapture` 四项能力，等价性判定联合依据 Fenestra 内部 `assets/nfp_v050/manifest.json` 对 NFP v0.5.1（`25fefa1e`）的锁定记录与 1,323 位点零缺口覆盖审计（而非仅凭位点覆盖或功能名相同）。当用户启用 NFP v0.5.1 能力时，Registry 判定已嵌入并阻止重复应用，同时把 NFP 原始来源保留在来源图和清单中；若用户要求其他版本 NFP 或不能证明语义等价，则阻止去重并交由 Compatibility Resolver 拒绝。
6. Compatibility Resolver & Matrix (`framework/compatibility/`, `policies/compatibility.yaml`)：评估输入原厂固件 Profile、选定上游提交与资产、Adapter 版本、启用的 Feature/Capability 与整合策略的整体兼容性。状态词表严格采用 `VERIFIED`、`PARTIALLY_VERIFIED`、`INCOMPATIBLE`、`UNSUPPORTED`、`BLOCKED`、`NOT_TESTED`。支持对任意组合进行评估并输出结构化原因；只有已验证组合允许进入正式发布，未验证组合一律拒绝并给出具体失败原因。例如在 `nikon-z8-c3.11-stock` 上省略 `fenestra.pure_el1` 而启用需要 `boot-copy-extended-40c00000` 的叠加层（`spaf`、`card_wav`、`spaf_defaults`、`cwburst`），或者指定非 `v0.5.1` 的 NFP 版本，或者指定未知的 Fenestra 提交，均被明确拒止。
7. Adapter Layer (`framework/adapter/`, `adapters/`)：所有 Adapter 声明机器可读 `adapter.yaml` 输入输出契约（输入 Artifact 类型、接受的 Profile 与基线状态、上游依赖、能力声明、工具链约束、输出产物类型、前置/后置条件）。Adapter 只产出不可变中间产物、Capability 与标准 `Modification`，绝不直接写最终固件。
8. Unified Modification Model / Registry (`framework/modification/`)：在原有 11 种操作基础上补齐 Master Prompt §3.7 要求的全部 18 种操作类型：`ByteWrite`（兼容 `ByteReplace`）、`InstructionPatch`、`Hook`（兼容 `HookInstall`）、`HookChain`、`HookDispatcher`、`Trampoline`、`CodeInjection`、`FunctionReplacement`、`FunctionWrapper`、`StructureFieldModification`（兼容 `StructureTransform`）、`DataReplacement`（兼容 `DataReplace`）、`ResourceReplacement`、`ResourceReferenceModification`、`RelativeBranchModification`（兼容 `BranchRelocation`）、`CodeRelocation`、`CompositeModification`（兼容 `CompositeOperation`）、`ConditionalModification`、`FirmwareIdentityModification`（兼容 `IdentityUpdate`），保留 `TableTransform` 与 `ResourceAppend`。每条 `Modification` 强制声明来源类别 `source_type`（`UPSTREAM_DERIVED` | `MODFUSION_NATIVE` | `INTEGRATION_DERIVED`）、可选 `supersedes`（替代的原始 `modification_id` 列表）、前置/后置条件、依赖、冲突、资源请求、兼容约束、证据、验证要求和 `executable` 标志。
9. Integration Layer (`framework/integration/`, `integration/`)：严格实现 Master Prompt §3.12 的 12 步流程。先收集全部 Adapter 输出与 Native Feature 输出，查 Capability Registry、分析目标、依赖、资源与冲突；能通过依赖排序、资源分配和组合策略解决的问题不改固件行为；确实需要跨上游桥接或行为保护的 7 项整合由专用 Composer 真正算出 ARM64 指令和字节，生成 `INTEGRATION_DERIVED` 修改重新注册入 Unified Modification Registry，触发复规划并确认最终零新冲突。
10. Global Modification Planner & Build Plan (`framework/planner/`)：对全部修改（含底座已含修改记录、Adapter 输出、Native Feature、Integration Modification）建立 Feature 级与 Modification 级有向无环图，拒绝任何循环依赖。确定性排序不依赖集合遍历顺序或模块导入顺序。产出机器可读 `BuildPlan`（含 `plan_sha256`、选定上游及资产哈希、产物转换图、已包含/已执行/已替代/已跳过修改及原因、兼容性结果、冲突及处置、整合修改、资源分配、前后置条件、验证要求与预期输出身份）。
11. Conflict Resolver (`framework/conflict/`, `policies/conflicts.yaml`)：覆盖 Master Prompt §3.14 全部 16 类检测：
    1. 同地址重复修改；2. 部分重叠及不等长写入交叠；3. 同指令修改冲突；4. 同函数或入口 Hook 占用；5. Hook 跳转与调用链冲突；6. Trampoline 重叠；7. Code Cave 与注入代码区重叠；8. 资源槽位、菜单 ID、字符串 ID 重叠；9. 函数行为矛盾（语义效果/不变量冲突）；10. 数据结构不兼容（含 `StructureFieldModification` 同字段冲突）；11. 同一功能不同实现或重复提供；12. 执行顺序导致前置条件失效；13. 上游中间产物与后续修改不兼容（把 Fenestra 底座 diff 写入集完整纳入检测）；14. 固件语义目标不一致；15. 代码空间不足或 ARM64 跳转距离超 `±128 MiB`；16. 多上游对原厂行为假设冲突。
    每条冲突归入 5 种标准分类之一：`IDENTICAL`、`COMPOSABLE`、`MUTUALLY_EXCLUSIVE`、`INCOMPATIBLE`、`UNRESOLVED`。自动 `IDENTICAL` 去重必须同时满足偏移、长度、操作类型、前镜像与新字节全部一致且无语义/依赖矛盾，并受冲突策略审批约束。`UNRESOLVED` 与 `INCOMPATIBLE` 强制阻断构建；`policies/conflicts.yaml` 完整涵盖原 `rules/reconciliation.json` 的全部 24 条规则，无一遗漏。
12. Resource Allocator (`framework/resources/`)：统一确定性分配 Code Cave、Trampoline、注入代码空间、数据区、字符串 ID、资源槽位与模型位点。分配结果直接返回给调用方（Integration Composers 与 Planner）并回写到最终指令编码和字节中，不再由旧代码预先定死地址再事后登记。校验对齐、零字节、ARM64 `±128 MiB` 跳转范围、启动拷贝终点 `0x40C00000` 以及 RAM 别名排斥区 `[0x4B13000, 0x4DC0000)`。
13. Unified Patch Engine (`framework/engine/`)：唯一最终写入引擎。始终从经哈希认证的不可变中间产物（`fenestra_base_main`）或 `stock_main.bi` 开始事务化执行；拒绝任何 `executable=False` 修改；逐条核验前镜像、执行写入、核验后置条件和写入边界；在事务内完成容器重封与 CRC16 验证；任一步失败立即回滚并丢弃临时暂存目录，不改动既有输出目录。
14. Audit & Provenance (`framework/audit/`, `framework/provenance/`)：执行全部安全与对账审计，涵盖旧架构所有构建期检查：
    - 零未声明写入（`numpy` 全镜像逐字节比对）。
    - 单写者断言与 24 条对账规则全覆盖（含底座写入集与全部叠加层）。
    - 新字符串 ID 审计（验证 `spaf` `0xFAD` 在槽位 75、`card-wav` 21 个连续 ID `0xFAE..0xFC2` 在模块页 `>= 10`、零区 `[class_table+0x1F40 : +0x1F70]` 全零、ID 3137 无残留）。
    - 启动拷贝终点检查（解码 `0x41184D8C` 确认 `0x40C00000` 未被改写且覆盖全部注入与跳板上界）。
    - `extbank` 终检（确认 DS `0x0200054B` 与 `0x02001D76` 回归原厂字节，且 `arena+0x424` 为 `mov x0, xzr`）。
    - `cwburst` 终检（Capstone 反汇编验证 3 段跳板与 5 处补丁字，确认 `0x40F9D00C` 回归原厂）。
    - `models` 写入确认（零跳过，7 类模型体字节与期望哈希一致）。
    - RAM 别名排斥与普查（禁止注入区落入 `[0x4B13000, 0x4DC0000)`，记录窗口写入与交叉引用）。
    - 指针与 DS 审计（记录跨层 VA 指针和 `0xA03D49D04` 邻域引用）。
    - 完整 `ProvenanceGraph`（`framework/provenance/graph.py`）：任意字节偏移可反查到最终 Modification、Integration 替代或关联的原始 Modification、Adapter、上游提交、资产哈希，以及 Fenestra 内嵌 NFP v0.5.1 的原始来源。
15. Validation Engine (`framework/validation/`)：按 `V0` 到 `V5` 六个层级真实执行验证并汇总证据：
    - `V0`：输入原厂包与 MAIN 哈希、Profile 身份、全部 10 个上游提交与工作树干净检查、资产与字体哈希、Adapter 契约与修改前镜像门禁。
    - `V1`：最终镜像结构、容器解包独立验证（验证全部 5 个模块 CRC 与包级 CRC）、Build ID 自洽、Build Manifest 与落盘产物一致性。
    - `V2`：Capstone 指令合法性检查、关键跳板（三方文本链、N-RAW、Liveguard、spaf 默认全开、cwburst 连拍）Unicorn 仿真单元测试与 NFP v0.5.1 1,323 位点覆盖审计。
    - `V3`：集成 `framework/validation/qemu_runner.py`（迁自 `src/z8aio/smoke.py` 的自动化非 UI 探针），运行 `z8-qemu` 的 5 项非 UI 冒烟探针：`QEMU-S1`（无卡引导 208 项检查）、`QEMU-S2`（文本链与 `0x401EC618` 处理器命中）、`QEMU-S3`（空 `FENESTRA` 激活态）、`QEMU-S3b`（`SAFE.FLAG` 旁路）、`QEMU-S3c`（旧卡兼容）。挂载虚拟卡一律先稀疏复制到临时路径，绝不修改 `build/cards/` 模板卡。
    - `V4`（模拟器交互 UI）与 `V5`（真机刷写）：不自动执行，恒标 `NOT_TESTED` 并附说明。
16. Release Manager (`framework/release/`)：评估技术构建、验证完备度、许可证与分发四轴门禁，严格执行 `policies/release-gates.yaml`。`release` 档要求审计通过、`V0` 到 `V2` 通过、无未解决冲突、无 `UNKNOWN` 许可、符合分发许可，并且禁止 `allow_unverified_release=true`；当包含 `expeed7-models`（无许可授予、`PERMISSION_REQUIRED`）时，`redistribution_status` 如实标为 `INTERNAL_ONLY` 或 `BLOCKED`（因此默认含模型的 `modfusion.yaml` 使用 `validation.profile: dev`，而无模型基础构建可通过 `release` 档校验）。门禁未通过时阻止落盘并抛 `ReleaseGateError`。输出的 `build-manifest.json` 覆盖 Master Prompt §3.17 全部字段（含 ModFusion 提交、时间与受控构建环境、原厂固件、全部上游提交与资产哈希、Adapter 与工具链版本、Artifact Graph、Build Plan、Feature/Capability/Modification/Integration 列表、跳过与替代项、冲突与资源分配、验证结果与门禁状态、最终产物 SHA-256 与 Build ID），并校验清单与磁盘文件一致。
17. Orchestrator 与统一 CLI (`framework/orchestrator.py`, `framework/cli.py`)：Orchestrator 保持零功能名硬编码，所有上游、Adapter、整合处理器、Native Feature 与策略均按注册表和配置文件动态加载。

---

## 4. 全部上游项目接入与 NFP / Fenestra 真实依赖模型

### 4.1 10 个子模块的角色分类与接入方式

全部 10 个子模块统一登记在 `upstreams/upstreams.lock.yaml` 与 `upstreams/registry.yaml`，严格按真实职责选择接入形态，不把工具或模型强行包装成固件修改 Adapter：

| 上游仓库 | 锁定提交 | 角色类别 | Next 接入组件 | 许可证与分发状态 |
|---|---|---|---|---|
| `refs/fenestra-z8` | `c027a6b64e8c37a64be4e6976674aace52ad90f4` (`v71.7-r32`) | 固件修改上游（底座提供者） | `adapters/fenestra_z8/` (Build Adapter) | CC BY-NC-SA 4.0 + 内嵌 GPL-3.0-only NFP (`REDISTRIBUTABLE_WITH_CONDITIONS`) |
| `refs/NikonFirmwarePatch` | `25fefa1e17f321ee285bea77b3c54427f9912e4b` (`v0.5.1`) | 固件修改上游（内嵌于 Fenestra，兼作等价审计源） | `adapters/nikon_firmware_patch/` (Source/Binary Adapter) | GPL-3.0-only (`REDISTRIBUTABLE_WITH_CONDITIONS`) |
| `refs/z8-single-point-subject-detection` | `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0` (`v36-lite`) | 固件修改上游（单点主体侦测叠加层） | `adapters/spaf/` (Binary/Source Adapter) | GPL-3.0，含原厂切片，不原样分发 `data/` (`REDISTRIBUTABLE_WITH_CONDITIONS`) |
| `refs/z8-card-wav` | `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6` (`v0.1.1`) | 固件修改上游（自定义快门音叠加层）+ 封包工具提供者 | `adapters/card_wav/` (Build Adapter) + `adapters/providers/envelope.py` | GPL-3.0-only (`REDISTRIBUTABLE_WITH_CONDITIONS`) |
| `refs/expeed7-models` | `ba7270a658793eb3cb0d1136e5aa2241d54ccb0c` | 模型资源提供者 | `adapters/providers/expeed7_models.py` (Model Provider) | 无许可授予，派生自厂方固件数据 (`PERMISSION_REQUIRED` / `INTERNAL_ONLY`) |
| `refs/z8-qemu-ycx81` | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | 构建辅助依赖（Fenestra `--qemu-root`） | `adapters/providers/companion_tools.py` + `fenestra_z8` `BUILD_TOOL_DEPENDENCY` | GPL-2.0-or-later，仅开发构建用 (`INTERNAL_ONLY`) |
| `nikon-fw-key-tool` | `33426e892afd329a3b366b73776bcf53b9ac4ee8` | 加密与解包工具提供者 | `adapters/providers/nikon_fw_key_tool.py` | GPL-3.0，仅开发与校验用 (`INTERNAL_ONLY`) |
| `z8-qemu` | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` | 仿真测试工具 | `framework/validation/qemu_runner.py` | GPL-2.0-or-later，仅开发测试用 (`INTERNAL_ONLY`) |
| `refs/nikon-slot-manager` | `c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b` | GUI 离线配套工具 | `adapters/providers/companion_tools.py` | MIT (`REDISTRIBUTABLE`) |
| `refs/lut-to-np3` | `1c9efdca1eb596d38611e7e1428cc2de9b9905ba` | GUI 离线配套工具 | `adapters/providers/companion_tools.py` | 无仓库许可证 (`PERMISSION_REQUIRED`) |

### 4.2 NFP 与 Fenestra 的真实依赖建模

调研已从源码与资产核实 `fenestra-z8 V71.7-r32` 与 `NikonFirmwarePatch v0.5.1` 的真实关系：

1. Fenestra r32 从原厂未修改 `Z_8_0311.bin` 直接构建（`--variant nofenestra`），不接收 NFP 输出的完整固件包。
2. Fenestra 在 Stage 0 先跑内嵌的 NFP v0.4.0-rc.2，叠加 C64/竖屏/Pool #6 后，再由 `patch_nfp_v050.py` 把 451 处旧窗口恢复原厂并写入重定位后的 NFP v0.5.1 `v050_bundle.bin`（10 个单元原样复制，10 个单元重定位到 A/B/C/D 四个区域以避开 C64 与 FontCJK-ZhUI），完整包含 NFP v0.5.1 的全部 4 组功能（`video-recording`、`log-colour`、`still-photo-tools`、`raw-precapture`）。
3. Fenestra 在 3 处特殊位点保留了自己的超集实现：`0x407138D0`（`aspect_fix` 替代 `evf_fit_hook`）、`0x40CF4620..0x40CF4634`（Pool #6 `0x1C2000` 超集）、`0x41184D8C..0x41184D94`（`loader_copy_end = 0x40C00000`），并在 Stage 1 增加了 `0x4032DC80` 和 `0x4032DD60` 两处 `sq_motion` 包装钩子。
4. 在 Next 架构中，`fenestra_z8` Adapter 产出中间产物 `fenestra_base_main` 并声明对 NFP v0.5.1 的 4 条 `EMBEDDED_CAPABILITY_DEPENDENCY`；`nikon_firmware_patch` Adapter 声明同名的 4 项 NFP Capability、核验 `NikonFirmwarePatch-v0.5.1-toolkit.zip` 完整性并提供 1,323 位点覆盖审计（预期 1,312 覆盖、11 NFP 自身无操作、0 缺口、275 重定位分叉）。Capability Registry 联合核对 Fenestra `assets/nfp_v050/manifest.json` 的 v0.5.1（`25fefa1e`）版本绑定与 1,323 位点零缺口审计结论后，标记 NFP 独立写入步骤为 `SKIPPED_EMBEDDED`，把 NFP v0.5.1 原始提交和单元来源写入 `ProvenanceGraph` 和 `BuildManifest`。若用户把配置中的 NFP 版本改成非 `25fefa1e`（v0.5.1），Compatibility Resolver 判定无法安全替换并直接返回 `INCOMPATIBLE` 阻断构建。

---

## 5. Native Features、Integration Layer 与分配契约

### 5.1 归属划分

严格按 Master Prompt §3.12、§5.1 与 §5.2 纠正 `f60756c3` 中的归属错标，所有跨上游适配全部迁入 `integration/`，所有 ModFusion 原生独立功能全部迁入 `features/native/`：

| 模块 | 来源类别 | 所在层 | 依赖与解决的问题 |
|---|---|---|---|
| `spaf_relocation` | `INTEGRATION_DERIVED` | `integration/composers/spaf_relocation.py` | 依赖 `fenestra.pure_el1`（`boot-copy-extended-40c00000`）与 `spaf`；解决 SPAF 原窗口 `0x401A0000`/`0x401E4000` 与 Fenestra 重叠，向 `CodeAllocator` 申请可执行零区并重编码 `core_lite`/`arena_v35` 内外部 `b`/`bl`、`movz`/`movk` 与 `word32` |
| `spaf_menu_filter` | `INTEGRATION_DERIVED` | `integration/composers/spaf_menu_filter.py` | 依赖 `fenestra.pure_el1` 与 `spaf`；核验菜单派发点与 8 段资产无交叠，剔除 SPAF 的 32 个 Fenestra-lite 直通桩钩子，并在 `0x4327C6B8` 保留 Fenestra `Language35` 目录指针 |
| `extbank_persistence` | `INTEGRATION_DERIVED` | `integration/composers/extbank_persistence.py` | 依赖 `spaf` 与 `spaf_relocation`；解决 SPAF 劫持 DS `0x0200054B`/`0x02001D76` 导致扩展拍摄菜单库重启回 OFF，强制剔除 4 条 `carrier_*` 重定向并把重定位后 `arena+0x424` 的 `bl 0x41014524` 改为 `mov x0, xzr` |
| `text_resolver_chain` | `INTEGRATION_DERIVED` | `integration/composers/text_chain.py` | 依赖 `fenestra.pure_el1`、`spaf` 与 `card_wav`；解决三方共享 `0x4032E130` 与字符串 ID 冲突，由 `IdAllocator` 分配 `spaf` ID `0xFAD`（18 处触点迁移）与 `card-wav` 21 个标签 ID `0xFAE..0xFC2`（5 处指令 + 1 处表项迁移），经 `CodeAllocator` 分配 32B 解栈跳板，串联 `card-wav -> spaf -> shim -> Fenestra (0x401EC618)` |
| `nraw_equivalent_hook` | `INTEGRATION_DERIVED` | `integration/composers/nraw_hook.py` | 依赖 `fenestra.pure_el1`（内嵌 NFP）与 `spaf`；解决 SPAF 41,680 B AF blob 覆盖 Fenestra/NFP 的 `0x40F3E78C` N-RAW 钩子，复制 `0x40951510` 40B 处理器到分配地址重编码尾跳到 `0x40F4101C`，并挂接等价存储点 `0x40F3D814` |
| `liveguard` | `INTEGRATION_DERIVED` | `integration/composers/liveguard.py` | 依赖 `fenestra.pure_el1` 与 `card_wav`；解决 Live Photo 录音与自定义快门音通道冲突，生成 36B 保护跳板挂接 `card-wav` `m2_api` `0x44F6C330`，调用 Fenestra `runtime()`/`wanted()`，需要时返回 `0x44F6C654` |
| `cwburst` | `INTEGRATION_DERIVED` | `integration/composers/cwburst.py` | 依赖 `card_wav` 与 `fenestra.pure_el1`（`boot-copy-extended-40c00000`）；修复 `z8-card-wav v0.1.1` 连拍与尾段释放缺陷而不改上游源码，生成 3 段 Capstone 校验跳板扩展 `0x44F6C3D8`/`0x44F6C44C` 到原厂位掩码 `0x2222040`，恢复 `0x44F6C454` 与 `0x40F9D00C`，把释放点迁到 `0x40F9D06C` |
| `spaf_defaults` | `MODFUSION_NATIVE` | `features/native/spaf_defaults/` | 依赖 `spaf.single_point_subject_detection` 与 `boot-copy-extended-40c00000`；解决首次刷机单点主体侦测默认全关的问题，生成 3×64B 懒初始化跳板挂接 `0x40F411E8`/`0x40F413B0`/`0x40F41468`，检查 `'ZAF2'` 并默认开启照片 `0x5FF` 与视频 `0x6F1` |
| `identity` | `MODFUSION_NATIVE` | `features/native/identity/` | 核对 CRC16 邻域 `0x410129D0`，按目标版本号（默认 `05.01.p1`）写入公版指令三元组、运行时身份、尾身份、变长尾横幅，并在所有写入完成后最后计算写入 Build ID |

### 5.2 Integration Layer、Resource Allocator 与严格前镜像的协作契约

为保证严格前镜像校验（§2.2 #3）与无绕过冲突检查（§2.2 #6）在多方整合场景下自洽，Integration -> Re-plan 循环遵循两条规则：

1. 上游载荷改写（`spaf_relocation`、`spaf_menu_filter`、`extbank_persistence`、`text_resolver_chain` 对 `spaf`/`card-wav` 单元与表区的 ID 和分支改写）：Composer 在复规划前把转换后的载荷封装为新的 `INTEGRATION_DERIVED` `Modification`，并通过 `supersedes=[orig_mod_id]` 声明替代关系。Planner 将被替代的原始上游 `Modification` 标为 `SUPERSEDED_BY_INTEGRATION`，不重复写入同一载荷，但在 `ProvenanceGraph` 中保留从最终字节回溯到原始上游提交的完整边。
2. 落位后挂钩（11 处 `SANCTIONED_MULTI_WRITERS` 位点以及 5 处 `identity` 位点，包括 `0x4032E130` 链首、`0x40F3D814` N-RAW、`0x40F411E8`/`0x40F413B0`/`0x40F41468` spaf 默认全开、`0x44F6C330` Liveguard、`0x44F6C3D8`/`0x44F6C44C`/`0x44F6C454`/`0x40F9D00C` cwburst、尾横幅与 Build ID）：后置修改必须显式声明对前置修改的 `dependencies`，命中 `policies/conflicts.yaml` 中经审批的 `COMPOSABLE` 规则，且其 `expected_preimage` 必须严格等于前置修改落地后的指令字或字节。执行引擎按 DAG 顺序逐条核对当前工作镜像的前镜像后落盘，绝不跳过前镜像校验。
3. 确定性资源分配策略（写入 `policies/resource-allocation.yaml`）：`CodeAllocator` 接管 `[0x40A32000, 0x40A40F00)` 可执行零区，按声明顺序与对齐要求分配地址并回写到各 Composer 与 `spaf_defaults`。具体对齐如下：`core_lite`（1,552 B，对齐 `0x1000` -> `0x40A32000`）、`arena_v35`（7,600 B，对齐 `0x1000` -> `0x40A33000..0x40A34DB0`）、`text_chain`（32 B，对齐 `0x1000` -> `0x40A35000`）、`nraw`（40 B，对齐 `0x1000` -> `0x40A36000`）、`liveguard`（36 B，对齐 `0x1000` -> `0x40A37000`）、`spaf_defaults`（192 B，对齐 `0x1000` -> `0x40A38000..0x40A380C0`）、`cwburst`（192 B，对齐 `0x200` -> `0x40A38200..0x40A382C0`）。全部地址由 `CodeAllocator` 动态算出并回写，自然得出与 Golden Baseline `0xF9CAEA98` 完全一致的布局，不靠硬编码固定地址。

---

## 6. 统一配置与 CLI 接口（§6.1 与 §6.2）

### 6.1 统一配置 `modfusion.yaml`（`schema: modfusion-config/v2`）

```yaml
schema: modfusion-config/v2

firmware:
  profile: nikon-z8-c3.11-stock
  input: ./z8-qemu/.local/firmware/Z_8_0311.bin

upstreams:
  fenestra_z8:
    revision: c027a6b64e8c37a64be4e6976674aace52ad90f4
    release: v71.7-r32
  nikon_firmware_patch:
    revision: 25fefa1e17f321ee285bea77b3c54427f9912e4b
    release: v0.5.1
  z8_single_point_subject_detection:
    revision: f1f6ac97fc7eff3b04bfbce72c23597a351f88f0
    release: v36-lite
  z8_card_wav:
    revision: 2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6
    release: v0.1.1
  expeed7_models:
    revision: ba7270a658793eb3cb0d1136e5aa2241d54ccb0c

features:
  enabled:
    - fenestra.pure_el1
    - nfp.video_recording
    - nfp.log_colour
    - nfp.still_photo_tools
    - nfp.raw_precapture
    - spaf.single_point_subject_detection
    - card_wav.custom_shutter_sound
    - models.subject_detection
    - native.spaf_defaults
    - native.identity
  options:
    models.subject_detection:
      700: opt
      740: opt
      744: v4
      750: cal
      754: opt
      qdata_ani: v2
      qdata_veh: v2
    native.identity:
      firmware_version: "05.01.p1"

integration:
  mode: auto

conflicts:
  overrides: {}

validation:
  level: strict
  profile: dev
  run_qemu_smoke: false

output:
  directory: ./build/next
  include_report: true
  allow_unverified_release: false
```

`firmware.profile` 始终表示输入的原厂固件 Profile（`nikon-z8-c3.11-stock`），`fenestra_z8` 阶段将其转换为中间底座 Profile（`nikon-z8-c3.11-fenestra-r32`）。`conflicts.overrides` 仅允许对策略中标记为可由用户选择的冲突做显式选择，绝不允许绕过 `INCOMPATIBLE` 或 `UNRESOLVED`。配置加载器实施严格类型与 Schema 校验，且配置绝不指定补丁地址。默认配置使用 `validation.profile: dev`，因为 `expeed7-models` 的许可证状态为 `PERMISSION_REQUIRED` / `INTERNAL_ONLY`；关闭 `models.subject_detection` 的基础构建可通过 `validation.profile: release` 门禁。

### 6.2 统一命令入口 `modfusion`

`modfusion` 命令提供 Master Prompt §6.2 要求的全部 15 类职责，且全局 `--repo-root` 对所有子命令生效：

| 命令 | 职责 |
|---|---|
| `modfusion inspect-firmware <path>`（别名 `firmware identify` / `firmware inspect`） | 按 SHA-256 与结构识别输入升级包或 MAIN，查看 Firmware Profile 与知识库 |
| `modfusion upstream list` | 列出全部 10 个上游项目、角色、锁定提交与许可证 |
| `modfusion upstream versions` | 列出已注册可用的上游版本与 Release 资产 |
| `modfusion upstream verify` | 检查全部上游提交一致性、工作树干净状态与资产哈希 |
| `modfusion compatibility check [--config ...]` | 校验选定固件、上游版本与功能组合的兼容性并说明原因 |
| `modfusion graph [--config ...]` | 输出 Source Dependency Graph 与 Artifact Transformation Graph |
| `modfusion capabilities list [--config ...]` | 列出全部已注册、已提供和已嵌入的 Capability |
| `modfusion feature list` | 列出全部上游功能、Native Feature 与 Integration Feature |
| `modfusion plan [--config ...]` | 生成并输出完整确定性 `BuildPlan` |
| `modfusion conflicts [--config ...]` | 输出全部冲突检测结果、分类与裁决规则 |
| `modfusion resources [--config ...]` | 输出代码区、跳板、Hook 链与字符串 ID 分配结果 |
| `modfusion build [--config ...] [--dry-run]` | 从可信原厂包或已验证中间产物执行完整构建、审计、验证与门禁发布 |
| `modfusion validate <result_dir> [--profile ...]` | 对产物执行或核验 `V0` 到 `V3` 真实校验并输出结果 |
| `modfusion audit <result_dir>` | 执行或检查完整审计报告与对账覆盖 |
| `modfusion manifest show <result_dir>` / `provenance <result_dir> [--offset ...]` | 查看 Build Manifest 与任意字节偏移的完整来源追踪链 |
| `modfusion test [--suite unit|adapter|integration|regression|e2e|all]` | 运行对应的自动化测试套件 |

---

## 7. Golden Baseline、测试体系与自动化验证

### 7.1 Golden Baseline 冻结与保护

在修改任何构建逻辑前，以当前未改动旧版 `compose()` 产出并验证两份参照基线，记录入 `docs/migration/golden-baseline.md` 与只读测试夹具索引：

1. 默认推荐组合（含 7 类模型）：`main.main` `81,856,277 B`，SHA-256 `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6`，升级包 `Z_8_AIO_0501p1.bin` `99,099,685 B`，SHA-256 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`，Build ID `0xF9CAEA98`。
2. 无模型基础版（`include_models=False`）：`main.main` `81,856,277 B`，SHA-256 `6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b`，Build ID `0x97D1176C`。

两份基线均用于验证 Next 架构端到端输出（预期 0 字节差异，且同时执行功能级差分分析器按 Master Prompt §7.4 输出分类报告）。

### 7.2 分层测试与自动化 QEMU 冒烟

测试目录按 Master Prompt §7 组织并全部实际运行：

- `tests/unit/`：覆盖 17 个核心模块的单元测试与负向测试（循环依赖、前镜像篡改、未解决冲突、越界跳转、NOP 占位拒执行、门禁拦截、未知上游版本拦截、上游工作树脏检测、确定性双跑一致）。
- `tests/adapters/`：每个 Adapter（`fenestra_z8`、`nikon_firmware_patch`、`spaf`、`card_wav`）与 Provider（`expeed7_models`、`nikon_fw_key_tool`、`envelope`、`companion_tools`）的独立测试，验证隔离工作目录无污染、契约校验与失败处理。
- `tests/dependency/` & `tests/compatibility/`：Source/Artifact 两张图解析、10 种依赖类型、`EMBEDDED_CAPABILITY_DEPENDENCY` 防重复应用、Pairwise 探索性功能与模型选项组合覆盖测试（补充而不替代正式发布配置的端到端测试），以及负向兼容测试（拒绝 `c3.11-stock` 误用、拒绝非 v0.5.1 NFP、拒绝无 extbank 的损坏组合）。
- `tests/integration/`：7 项整合处理器逐项校验、Unicorn 指令级执行等价测试（文本链、N-RAW、Liveguard、spaf 默认全开、cwburst 连拍、SPAF 重定位）与跨上游冲突阻断测试。
- `tests/regression/`：Golden Baseline 差分回归（默认 7 类模型 `0xF9CAEA98` 与无模型基础版 `0x97D1176C`），以及 NFP v0.5.1 1,323 位点覆盖审计。
- `tests/end_to_end/`：从 `Z_8_0311.bin` 出发经 `modfusion build` 端到端产出固件、独立解包校验全部 5 个模块 CRC 与包级 CRC、双跑逐字节一致、实跑 `V3` 自动化非 UI `z8-qemu` 冒烟（`QEMU-S1` 到 `QEMU-S3c`），并验证 `scripts/build_release_patch.py` 经 Next 生成的基础补丁与 1,920 组合表哈希匹配 `release-manifest.json`。
- 既有用户发布工具与 GUI 测试（`tests/test_release_tool.py`、`tests/test_models.py`、`tests/test_gui_*.py`，共 400 余项测试）全部保持绿灯通过。

硬件与交互边界：绝不刷写物理 Nikon Z8 设备；绝不自主执行 `z8-qemu` UI 界面交互；清单与报告严格区分静态验证、二进制差分、离线构建、Unicorn 仿真、自动化 QEMU 冒烟（`V3`）、历史真机签收记录与本次未执行的 `V4`/`V5` 验证。

---

## 8. Phase 8 旧架构清理（方案一）与方案二后续规划

### 8.1 本次执行：方案一清理清单

完成 Phase 7 全部回归与冒烟后，执行以下清理，确保仓库中只保留 ModFusion Next 一套固件构建与整合引擎：

1. 删除全部旧固件合成与整合模块：`src/z8aio/compose.py`、`base.py`、`chain.py`、`cwburst.py`、`extbank.py`、`liveguard.py`、`menus.py`、`nraw.py`、`relocate.py`、`rules.py`、`spaf_defaults.py`、`fixtures.py`、`env.py`、`smoke.py`、`src/z8aio/harvest/`、`src/z8aio/audit/`。
2. 删除旧对账表与全部过渡代码：`rules/reconciliation.json`（已被 `policies/conflicts.yaml` 完全替代）、`adapters/legacy/`、`adapters/binary_patch/`、`adapters/upstream/`、`docs/architecture-migration.md`、旧 `features/{fenestra,nfp,spaf,card-wav,extbank,models,identity}/` 与旧 `tests/next/`。
3. 删除已经被新分层测试完全替代的旧内部模块测试（依赖已删 `compose`/`harvest`/`audit`/`fixtures` 的旧测试，其有效断言已完整迁入 `tests/{unit,adapters,dependency,compatibility,integration,regression,end_to_end}/`）。
4. 迁移残留调用方对 `z8aio.fixtures` 和 `z8aio.compose` 的依赖：`scripts/build_release_patch.py` 改由 ModFusion Next `build_firmware()` 生成无模型基础 MAIN（`0x97D1176C`）并通过 Next Provider 读取原厂包与 `stock_main`；`tests/test_models.py` 改由 Next Provider 读取 `stock_main`，确保删除 `src/z8aio/fixtures.py` 后 `tests/test_models.py` 保持绿灯。
5. 保留用户侧轻量化补丁运行时（8 个无 Next 框架依赖的小模块，构成 `KIT_SRC_MODULES`）：`src/z8aio/{__init__,release,envelope,identity,models,pcnnp,qdata,writeset}.py`，以及 `src/z8aio_gui/`、`scripts/release_firmware.py`、`scripts/build_release_kit.py`、`scripts/build_gui_data.py`、`scripts/build_gui_exe.ps1`、`scripts/build_ffmpeg_slim.py`。另外在仓库开发态保留薄包装文件 `src/z8aio/next_cli.py`（仅 15 行，专供 `pyproject.toml` 在 `uv_build` 下注册 `modfusion = "z8aio.next_cli:main"`），该文件不在 `KIT_SRC_MODULES` 内，不会打入 Windows GUI 或用户套件。`z8aio` 命令入口明确仅用于普通用户套用预编译 `.patch`，不具备上游构建或补丁整合功能。
6. 保留历史文档、逆向分析记录（`docs/analysis/`）、`BASELINE.md`、`release-manifest.json`、`model-combinations.json`，这些历史与发布数据不再作为开发者合成路径的隐式输入。

### 8.2 后续计划记录：方案二（移除 `src/z8aio/` 目录与 `z8aio` 命名）

根据用户要求，把方案二的完整改动范围记录在此，并同步写入 `docs/migration/legacy-removal.md`，留待后续具备 Windows Nuitka 构建与验证窗口时单独实施：

1. 新建独立轻量用户补丁包：创建 `src/z8modfusion_patcher/`（或等价轻量目录），仅迁入上述 8 个纯标准库模块，保持对 `framework/`、Capstone、Keystone、Unicorn、PyYAML 的零依赖，确保 Windows GUI 可执行文件体积和用户侧零依赖特性不变。
2. 迁移 GUI 与发布脚本导入：更新 `src/z8aio_gui/{__main__,app,companion_tools,controller,model_catalog,resources,widgets}.py` 及 `scripts/{release_firmware,build_release_kit,build_gui_data,build_release_patch}.py` 的导入路径。
3. 更新打包与命令入口：修改 `pyproject.toml` 删除 `z8aio` 脚本入口和 `src/z8aio/next_cli.py`，调整构建后端使 `modfusion = "framework.cli:main"` 直接生效（并在 `modfusion` 下增加轻量补丁应用子命令或独立轻量入口），同时更新 `scripts/build_gui_exe.ps1` 的 Nuitka `--include-package` 参数与 `KIT_SRC_MODULES` 目录结构。
4. 更新测试与用户文档：同步迁移 `tests/test_release_tool.py`、`tests/test_models.py`、`tests/test_gui_*.py` 共 400 余项测试中的导入与 `KIT_SRC_MODULES` 路径断言，并更新 `docs/release-user-guide.md`、`docs/release-assets.md` 与 `README.md` 的命令行附录。
5. 验收前提：必须在 Windows 宿主机实际运行 `scripts/build_gui_exe.ps1` 产出新 `.exe`，运行 `--verify-bundle` 与端到端补丁生成验证，再切换发布套件。

---

## 9. 文档交付清单与分阶段实施顺序

本次交付按 Master Prompt §11.2 到 §11.6 生成全部真实、与代码一致的文档（全部遵循 plain 中文与 STE 简化技术文档规范）：

- 架构文档：`docs/architecture/{overview,components,dependency-graphs,modification-model,integration-layer,build-engine,audit-and-validation,adr,adapter-interface,knowledge-base,conflict-resolution,resource-allocation}.md`（其中 `components.md` 涵盖 Module Responsibility Specification，`build-engine.md` 涵盖 Build Pipeline Specification）
- 迁移文档：`docs/migration/{upstream-inventory,modification-inventory,feature-migration-matrix,feature-mapping,golden-baseline,upstream-integrity,adapter-migration,compatibility-migration,migration-report,legacy-removal}.md`
- 兼容性文档：`docs/compatibility/{matrix,nikon-firmware,nikon-firmware-patch,fenestra-z8,upstream-combinations}.md`
- 测试文档：`docs/testing/{test-plan,regression-report,build-validation,known-limitations}.md`
- 发布文档：`docs/release/{build-manifest-format,release-readiness}.md`

实施按 12 个清晰阶段推进，每阶段映射到 Master Prompt §10 的 Phase 0 到 Phase 9，完成后形成独立英文 Conventional Commit 并通过对应测试与阶段评审：

1. 阶段 1（对应 Phase 0 & Phase 1）：基线保护、100 个文件权限与修订号清理、完整上游/修改/功能迁移清单与 Golden Baseline 文档。
2. 阶段 2（对应 Phase 2 前置与 Phase 3 安全加固）：修复 6 项高危缺陷、统一 8/6/5 标准词表、移除 `framework/` 硬编码与历史 `r31` 残留。
3. 阶段 3（对应 Phase 2 上半）：实现 Upstream Dependency Manager、Source Dependency Graph（10 种依赖类型）、Artifact Transformation Graph 与 Build Graph Resolver。
4. 阶段 4（对应 Phase 2 下半）：完善 FKB、Capability Registry（支持 `EMBEDDED_CAPABILITY_DEPENDENCY`）与 Compatibility Resolver。
5. 阶段 5（对应 Phase 3）：补齐 18 种操作模型、16 类冲突检测与 5 类分类、确定性资源分配回写与统一 Planner。
6. 阶段 6（对应 Phase 4）：实现 `fenestra_z8`、`nikon_firmware_patch`、`spaf`、`card_wav` 四个真实上游 Adapter 与四个 Provider，零修改上游源码。
7. 阶段 7（对应 Phase 5）：实现 7 个真实整合处理器与 2 个 Native Feature，脱离 `real_z8_bridge.py` 独立算出完整字节。
8. 阶段 8（对应 Phase 6）：完善事务引擎、全部旧构建期审计、`V0` 到 `V3` 真实校验（含 `qemu_runner`）、强制 Release Gate 与完整 Build Manifest。
9. 阶段 9（对应 Master Prompt §6 统一接口）：升级 `modfusion.yaml` v2 Schema 与覆盖 §6.2 全部 15 类职责的 `modfusion` CLI。
10. 阶段 10（对应 Phase 7）：运行全部单测、Adapter 测试、集成与 Unicorn 测试、Pairwise 与负向兼容测试、Golden Baseline 双基线差分回归、NFP 1,323 位点审计，以及真实自动化 `V3` `z8-qemu` 冒烟（`QEMU-S1` 到 `QEMU-S3c`）。
11. 阶段 11（对应 Phase 8，方案一）：删除旧合成引擎与全部过渡桥接，迁移 `scripts/build_release_patch.py` 与 `tests/test_models.py`，验证 1,920 组合表、发布工具和 400 余项 GUI 与发布测试全绿。
12. 阶段 12（对应 Phase 9）：补齐全部 §11 文档，执行最终上游完整性检查、最终架构与代码评审、最终全部测试，输出 §11.7 18 项实施总结与 §12 验收核对结果。
