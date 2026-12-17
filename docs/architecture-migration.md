# ModFusion Next Architecture & Migration Guide

本文档说明 `z8-modfusion` 按照 `ModFusion Next Architecture Specification (v0.1.0)` 重构后的架构布局、组件职责、CLI 使用方式与新增功能接入方法。

## 1. 架构总览

新架构将旧版 `src/z8aio/compose.py` 中耦合在一起的固件基线识别、地址换算、功能编排、冲突裁决、空洞分配、直接写入与审计发布彻底解耦为六层：

1. **Firmware Knowledge Base (`firmware/nikon-z8/`, `framework/knowledge/`)**
   - 不可变版本化的 `FirmwareProfile`（`c3.11-stock`、`c3.11-fenestra-r31`、`c3.11-fenestra-r32`），按 SHA-256 + 长度识别输入固件（Fail-Closed，不按文件名猜版本）。
   - 统一地址空间映射（`FILE_OFFSET` / `MAIN_VA` / `RAM_VA`），消除散落在业务模块中的 `VA_BASE` 硬编码。
   - 语义符号库 `symbols/{functions,globals,hooks}.json`、结构定义 `structures/{settings,capture,audio}.yaml`、区域定义 `regions/{main,ram,reserved}.yaml` 与跨版本差异 `diffs/r31-to-r32.json`。
   - 6 种定位方式的 `TargetLocator`（`EXACT_ADDRESS`、`SEMANTIC_SYMBOL`、`BYTE_SIGNATURE`、`INSTRUCTION_PATTERN`、`CONTROL_FLOW`、`STRUCTURE_FIELD`），零匹配或多匹配均 Fail-Closed。
2. **Modification & Feature Layer (`framework/modification/`, `features/`)**
   - 11 种标准化、可序列化 `OperationSpec`（`ByteReplace`、`InstructionPatch`、`HookInstall`、`CodeInjection`、`BranchRelocation`、`DataReplace`、`StructureTransform`、`TableTransform`、`ResourceAppend`、`IdentityUpdate`、`CompositeOperation`）。
   - 7 个独立功能模块目录：`features/{fenestra,spaf,extbank,nfp,card-wav,models,identity}/`，各自维护 `feature.yaml`、`compatibility.yaml` 与 `generator.py`。
   - 编排入口 `framework/orchestrator.py` 不包含任何具体功能名硬编码（满足规范 15.1 节约束）。
3. **Resource & Hook Management (`framework/resources/`)**
   - `OccupancyMap` + `CodeAllocator`：只从知识库明确登记的 `AVAILABLE` 可执行零区分配，校验零字节、对齐、ARM64 分支可达性（±128 MiB）、启动拷贝范围（`0x40C00000`）与 RAM 别名窗口排斥（`[0x4B13000, 0x4DC0000)`）。
   - `HookRegistry` + `ChainBuilder`：统一注册钩子、校验调用约定/栈帧契约与 `REPLACE` 互斥，自动按优先级合成多方调用链（例如 `card-wav -> spaf -> fenestra -> stock`）。
   - `IdAllocator`：集中分配字符串/菜单/模块 ID，硬性避开 NFP/Fenestra/r31 保留区间与 12 位立即数上限 `0xFFF`。
4. **Global Planner & Conflict Engine (`framework/planner/`, `policies/`)**
   - 完整实现规范 7.2 节的 11 阶段规划流水线，在写入任何字节前产出确定性 `BuildPlan`（带 `plan_sha256`）。
   - 支持 C1–C8 冲突检测，包括**零字节重叠的语义/持久化冲突检测**（例如 `spaf` 的 DS carrier 重定向破坏 `extbank` 的 `settings.persistence` 不变量，自动匹配 `policies/conflicts.yaml` 的 `conflict.settings.persistence.001` 并剔除重定向）。
   - 完整兼容旧 R1–R7 规则并严格区分“规则已登记”与“执行器已实现”（如未实现的 R3 加法合成默认 Fail-Closed）。
5. **Unified Patch Engine, Audit, Validation & Release (`framework/{engine,audit,validation,provenance,release}/`)**
   - `BuildTransaction` 保证不可变基线、支持 `--dry-run`、失败自动丢弃工作镜像（不留半成品）。
   - `AuditEngine` 强门禁：零未声明写入、完整 `WriteProvenance`、单写者断言、RAM 别名排斥。
   - `ValidationEngine` 分级运行 V0/V1/V2 静态/完整性门禁，未实际执行的 V3/V4/V5 明确标记 `NOT_TESTED`，并支持增量测试选取。
   - `ProvenanceGraph` 支持按任意字节偏移反查所属 Feature、Modification、Operation 与证据链。
   - `ReleaseGateEvaluator` 独立维护技术构建状态、验证状态、许可证状态与分发授权状态（`UNKNOWN` 永不自动放行）。
6. **Adapters (`adapters/`)**
   - `LegacyWriteSetAdapter`：无缝包装旧版 `z8aio.writeset.Write` 写入集并保留 Phase 0 新旧镜像差分比对器 `compare_binary_images`。
   - `BinaryPatchAdapter`：实现规范 11.4 节的全部 7 条外部二进制补丁接入防线。
   - `FirmwareProfileAdapter`：统一封装上游底座构建产物。

## 2. 常用 CLI 命令

```bash
# 列出所有功能模块
uv run modfusion feature list

# 检查 Nikon Z8 r32 固件知识库
uv run modfusion firmware inspect nikon-z8-c3.11-fenestra-r32

# 识别输入固件（按 SHA-256，不按文件名）
uv run modfusion firmware identify ./z8-qemu/.local/firmware/Z_8_0311.bin

# 查询功能兼容性矩阵
uv run modfusion compatibility card-wav

# 生成确定性构建计划、查看冲突裁决与资源分配
uv run modfusion plan --config modfusion.yaml
uv run modfusion plan conflicts --config modfusion.yaml
uv run modfusion plan resources --config modfusion.yaml

# Dry-run 演练与正式构建
uv run modfusion build --dry-run --config modfusion.yaml
uv run modfusion build --config modfusion.yaml

# 查看审计、验证报告与字节级来源追溯
uv run modfusion audit ./build/next
uv run modfusion verify ./build/next --profile release
uv run modfusion provenance ./build/next --offset 0x1ce130
```

## 3. 接入新功能的标准步骤

新增独立补丁项目不再需要修改 `compose.py` 或 `framework/orchestrator.py`，只需：

1. 在 `features/<your-feature>/` 下创建 `feature.yaml`（声明 ID、上游提交、许可证、兼容 Profile、依赖、能力要求与资源需求）。
2. 编写 `generator.py`（实现 `generate(context) -> list[Modification]`，优先引用 `firmware/nikon-z8/symbols/` 中的语义符号，声明 `effects` 与 `invariants`）。
3. 如涉及与其他功能的已知交点，在 `policies/conflicts.yaml` 中添加带评审状态与分析依据的 `ConflictResolutionRecord`。
4. 在 `modfusion.yaml` 中启用该功能并执行 `uv run modfusion plan --config modfusion.yaml` 验证规划与冲突裁决。

## 4. 旧版兼容性

原有 `src/z8aio/` 模块与 `z8aio` CLI 完整保留，保障已有发布工具、GUI 与历史测试零破坏。

## 5. Phase 0–6 实机基线一致性与验证记录

在具备真实 Nikon Z8 C 3.11 固件输入（`Z_8_0311.bin`）、全部上游固定提交子模块与精确 LLVM 18.1.8 / 19.1.7 / 21.1.8 工具链的本地验证环境中，新旧架构的端到端对照与分级验证结果如下：

| 验证层级 / 阶段 | 状态 | 关键证据与哈希绑定 |
|---|---|---|
| **Phase 0 旧版基线复现** | `PASS` | `fenestra-z8 V71.7-r32` 底座 `4fea9a028425...`；旧版 `z8aio.compose.compose()` 输出 `Build ID = 0xf9caea98`，`main.main` (`81,856,277` B) SHA-256 `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6`，`Z_8_AIO_0501p1.bin` (`99,099,685` B) SHA-256 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e` |
| **Phase 5/6 ModFusion Next 完整构建与 0 字节差分** | `PASS` | `framework.orchestrator.build_firmware()` 在真实 81MB 基线上完成 109 条落地写入、4 条 C5 语义冲突自动剔除（`conflict.settings.persistence.001`）、1 条幂等写入与 13 条冲突裁决；产出 `main.main` 与 `Z_8_AIO_0501p1.bin` 均与旧版 **0 字节差异（bit-for-bit identical）** |
| **独立解封与双重 CRC 校验** | `PASS` | 使用 `nikon-fw-key-tool/decrypt_firmware.py` 独立解密 `build/next-real/Z_8_AIO_0501p1.bin`：全部 5 个模块 CRC + 包级 CRC 校验通过，解出的 `eg2070_0501p1.bi`（容器偏移 `0x8e0f4`）与 `main.main` 逐字节一致 |
| **V0 / V1 / V2 静态、完整性与语义门禁** | `PASS` | `AuditEngine`（零未声明写入、完整来源、单写者、RAM 别名排斥）与 `ValidationEngine`（V0/V1/V2）全部通过；治理四轴如实标定 `models` 为 `PERMISSION_REQUIRED` / `INTERNAL_ONLY` |
| **V3 QEMU 仿真引导与 LiveView / 菜单冒烟** | `PASS` | `qemu-system-aarch64`（`nikon-z8-full-lab`）实跑 `build/next-real/main.main`：**504 / 504 checks 通过**，捕获 50 帧 LiveView/Menu 画面，零 panic、零 `Z8_UNKNOWN`，GDB 实时回读确认 guest 运行 `Build ID = 0xf9caea98` 与 `Ver.05.01.p1` 尾横幅 |
| **V5 真机实测** | `NOT_TESTED` | 未在物理 Z8 相机刷机验证；对外发布或刷机前仍须由维护者按规范执行真机验证 |
