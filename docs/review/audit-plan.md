# Z8 ModFusion 独立审计执行计划

目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（main，origin/main）
基准提交：`0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`（tag `v1.0.0/05.00p1`）
工作区：`/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332`，分支 `audit/bb910332-bb910332ce3c1de07455ee95c7489e95f5c188aa`
计划编写时间：2026-12-15

## 目标

对基准到目标之间的 109 个提交、117 个文件、4 个变化的子模块做独立审计。
审计对象是最终合成的固件、生成它的全部工具、测试和文档。
结论只建立在主审计组或审计组亲自复核过的证据上。

## 全局约束

- 不修改任何被跟踪文件。审计产物只写到 `docs/review/` 和 `build/audit-*/`。
- 不改动主检出 `/home/gjk/git-repos/Nikon_Z8_AIO_Firmware`。它的 `tools/`、`build/inputs/`、`z8-qemu/.local/` 只读使用。
- 不刷写真机。不在 z8-qemu 里做界面交互，除非用户先确认步骤。
- 不为了让测试通过而改测试、改断言或改期望值。
- 所有固件分析使用同一份产物：`build/base-r32/main.main`（SHA-256 `4fea9a02…`）、`build/aio/` 下的合成 MAIN、`build/inputs/stock_main.bi`（SHA-256 `2b43a31c…`）。
- 每个结论写明来源：文件路径、行号或提交 SHA、固件虚拟地址、文件偏移、原始字节、修改后字节、实验命令和输出。
- 无法验证的项目写「未验证」，并写明缺少的条件。

## 证据目录约定

- `docs/review/audit-evidence/`：原始证据。提交清单、写入表、反汇编输出、测试日志、哈希记录。
- `docs/review/audit-evidence/registry.<组名>.tsv`：各审计组的固件地址登记表。列固定为：
  `owner\tva\tfile_off\tkind\torig_bytes\tnew_bytes\tpurpose\tdepends_on\tconflicts\tverified_by\tsource_ref`。
  组名取 a、b、c、d 之一。主审计组负责合并。
- `docs/review/audit-*.md`：15 份正式报告。每份报告开头写目标提交 SHA 和审计时间。

## 问题格式

每个问题使用统一格式：编号 `AUDIT-XXX`，严重程度 P0 到 P4，所属模块，受影响文件，受影响提交，
涉及固件版本和 Build ID，涉及固件地址，问题描述，独立核验过程，代码或机器指令证据，
根本原因，触发条件，实际影响，是否影响刷机安全，现有测试能否发现，修复建议，
修复后需要增加的测试，验证状态，结论置信度。

## 工作包

### WP-A ARM64 与 Hook（src/z8aio 自有补丁）

范围：`spaf_defaults.py`、`cwburst.py`、`liveguard.py`、`extbank.py`、`nraw.py`、`menus.py`、
`chain.py`、`relocate.py`、`identity.py`、`audit/stringids.py`。
步骤：
1. 对每个模块列出全部 Hook 点、跳板、被替换指令、重放指令和返回地址。
2. 用 llvm-objdump 反汇编合成 MAIN 的对应区域，逐条对照。
3. 检查分支范围、PC 相对寻址、寄存器保存、NZCV、栈对齐、字面量池。
4. 写 `audit-hooks.md` 和 `registry.a.tsv`。
验证：反汇编输出保存到 `audit-evidence/disasm.<模块>.txt`。

### WP-B 补丁整合与内存布局

范围：`compose.py`、`writeset.py`、`rules.py`、`rules/reconciliation.json`、`audit/`。
步骤：
1. 从 stock MAIN、base MAIN、合成 MAIN 三份字节独立推导写入区域表。
2. 与 `compose` 产生的 Write 列表比对，找出未登记的写入。
3. 检查重叠、单写者约束、被跳过或判为幂等的写入。
4. 写 `audit-memory-map.md`、`audit-conflicts.md`、`audit-firmware.md` 和 `registry.b.tsv`。

### WP-C 上游 FENESTRA r17、r31、r32

范围：`refs/fenestra-z8` 从 `fe56c7e5` 到 `c027a6b6` 的全部提交和源码。
步骤：
1. 列出提交和文件差异。
2. 审查 `research/z8-live/from-stock-v71r7/build.py` 的全部写入点。
3. 审查新增 Hook、内存区域、菜单、事件处理和与本项目补丁的交叉。
4. 写 `audit-upstream.md` 和 `registry.c.tsv`。

### WP-D 模型系统

范围：`pcnnp.py`、`qdata.py`、`models.py`、`refs/expeed7-models` 从 `a42d1848` 到 `ba7270a6`、
`model-combinations.json`、`scripts/build_release_patch.py`。
步骤：
1. 独立核对 15 个修改版模型的偏移、长度、哈希和原厂区域。
2. 独立枚举 1920 种组合，与 `model-combinations.json` 逐项比较。
3. 检查重叠、Build ID 碰撞、GUI 选择值与构建值的一致性。
4. 写 `audit-models.md` 和 `registry.d.tsv`。

### WP-E 构建与发布

范围：`base.py`、`envelope.py`、`release.py`、`identity.py`、`fixtures.py`、`release-manifest.json`。
步骤：
1. 审查输入校验、补丁格式、原子写、缓存和失败路径。
2. 在独立目录运行 `release build` 和 `release verify`，构造异常输入观察行为。
3. 核对升级包多出的 48568 字节的来源。
4. 写 `audit-build.md`。

### WP-F GUI 与附加工具

范围：`src/z8aio_gui/`、`scripts/build_gui_data.py`、`scripts/build_gui_exe.ps1`、
`scripts/build_ffmpeg_slim.py`、`assets/`。
步骤：
1. 审查线程、信号槽、关闭流程、路径处理、模型选择值传递。
2. 用边界输入运行快门声导出，解析输出 WAV 的 RIFF 结构。
3. 审查配套工具同步的路径安全和哈希校验。
4. 写 `audit-gui.md`。

### WP-G 测试系统

范围：`tests/` 全部 31 个文件。
步骤：
1. 对每个测试文件写一行评估：验证什么、能否发现真实错误、去留建议。
2. 在 `build/audit-mutants/` 的源码副本上做变异实验，观察测试是否失败。
3. 列出缺失的高价值测试。
4. 写 `audit-tests.md`。

### WP-H 文档、注释与界面文案

范围：`README.md`、`BASELINE.md`、`docs/` 全部文件、源码注释和 docstring、GUI 文案。
步骤：
1. 用脚本抽取文档里的哈希、Build ID、地址、字节数，与 manifest、代码和固件核对。
2. 找出互相矛盾的陈述和过时结论。
3. 按用户文档标准检查 README、用户指南和 GUI 帮助。
4. 写 `audit-docs.md`。

### WP-I 许可证与供应链

范围：`LICENSE`、`assets/`、全部子模块的许可证、FFmpeg、PySide6、Nuitka、字体、模型文件。
步骤：
1. 读原始许可证文件，不只读汇总。
2. 核对随 EXE 分发的法律文本。
3. 核对 FFmpeg 构建配置和 notice。
4. 写 `audit-licenses.md`。

### WP-J 实际运行验证（主审计组）

步骤：
1. `ruff check`。
2. `pytest -m "not slow"`，再跑 slow 测试。
3. 底座构建（已完成，哈希一致）。
4. 冻结流水线复现，与被跟踪文件比较。
5. z8-qemu 冒烟。界面交互部分先向用户确认。
6. GUI 数据构建。
7. 写 `audit-verification.md`。

### 主审计组

汇总各组的发现，复核全部 P0 和 P1，做跨模块冲突分析，写
`audit-summary.md`、`audit-scope.md`、`audit-commits.md`、`audit-findings.md`。

## 子任务派发规则

- 同时运行的子任务不超过 3 个。
- 检索和代码阅读类子任务使用 `opencode-go/deepseek-v4.1-flash#max`。
- 深度逆向和高复杂度评审使用 `zhipuai-coding-plan/glm-5.4#max`。
- 每个子任务把完整报告写入文件，只向主审计组返回不超过 40 行的摘要。
- 子任务遇到跨模块依赖写进报告的「跨模块依赖」一节，不自行下结论。

## 重点关注

1. 同一区域被两个补丁写入，最终字节相同但执行语义冲突。
2. 跳板重放的指令改变了调用方依赖的寄存器或标志位。
3. 模型载荷区域与其它补丁的写入区域交叉。
4. GUI 显示的模型与实际写入固件的模型不一致。
5. 发布清单的验证状态与实际证据不一致。

# 第二轮工作包（2026-12-16）

范围是 bb910332 到 47ae8cc 的 29 个提交。固件合成链路没有改动，所以第二轮没有 A、B、C、D、I 组的工作包。

| 工作包 | 内容 | 产物 |
|---|---|---|
| F2 | GUI 代码和测试改动、变异实验、第一轮 GUI 问题状态 | audit-gui.md 第二轮章，audit-tests.md 第二轮章 F2 小节 |
| H2 | 文档与发布记录、签收记录一致性、exe 记录核对、第一轮文档问题状态 | audit-docs.md 第二轮章 |
| E2（主审计组） | device_verified 改动、test_release_tool 改动、用户侧套件复现 | audit-build.md 第二轮章，audit-tests.md 第二轮章 E2 小节 |
| 主审计组 | 基线测试、合成复现、GUI 数据构建、更正第一轮数字、汇总和裁决 | audit-verification.md 第 19 到 21 节，audit-findings.md，audit-summary.md 第 9 节 |
