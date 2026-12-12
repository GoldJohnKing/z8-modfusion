# README 与当前文档同步实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按普通用户优先的顺序重写 README，并在所有当前状态文档中同步真机验证、GUI 主流程和已知限制。

**Architecture:** 只修改 Markdown 文档。README 和用户指南承担用户入口，BASELINE 与模型分析承担当前技术结论，发布说明和资产清单承担发布状态。

**Tech Stack:** Markdown、Git、ripgrep、Python 标准库

**Spec:** `docs/superpowers/specs/2026-12-12-readme-user-first-design.md`

## Global Constraints

- 当前版本是 `04.06.p1`，适用机型是 Nikon Z8，原厂基准是 C 3.11。
- `04.06.p1` 和五类主体识别模型均已通过真机验证。
- 普通用户使用 Windows GUI，不需要安装 Python 或执行 Python 命令行。
- README 的功能概览位于使用说明之前，使用说明的标题必须是“使用说明”。
- README 不设置单独的验证状态小节。
- README 和用户指南的已知限制必须链接 `docs/analysis/lut-page-frame.md`。
- 不虚构真机验证日期、场景、样本数量或性能数据。
- 不修改历史评审、设计、计划和 p0 验证记录。
- 不修改代码、测试、冻结数据和其他发布未决事项。

## Review Focus

- 用户顺序：README 的功能概览必须在使用说明之前，由 Task 1 检查。
- 普通用户路径：README 和用户指南主流程必须使用 GUI，由 Task 1 和 Task 2 检查。
- 旧验证结论：当前文档不得把 p1 或模型真机验证列为待办，由 Task 3、Task 4 和 Task 5 检查。
- 历史事实：上游离线测量和 p0 验证记录必须保留原有时点，由 Task 3 和 Task 5 检查。
- 发布边界：权重许可和其他未决事项不得随真机验证自动关闭，由 Task 4 检查。
- 文档入口：修改后的相对链接必须存在，由 Task 5 检查。

---

### Task 1: 重写 README

**Files:**
- Modify: `README.md`
- Reference: `docs/feature-catalog.md`
- Reference: `docs/release-user-guide.md`
- Reference: `docs/analysis/lut-page-frame.md`
- Reference: `release-manifest.json`

**Interfaces:**
- Consumes: 当前 README 的功能、版本、风险和许可证事实。
- Produces: 面向普通用户的新版项目首页。

- [ ] **Step 1: 按设计重写 README**

按以下顺序组织二级标题：项目简介、功能概览、使用说明、已知限制、风险与免责声明、开发者信息、发布方式与许可证、文档导航、English summary。

项目简介直接说明 p1 和五类模型均已通过真机验证。使用说明只写 GUI 主流程。已知限制加入上游 LUT 浏览器页黑色露边问题。开发者信息保持简短。英文摘要同步最新结论。

- [ ] **Step 2: 检查标题、旧表述和 GUI 入口**

Run: `rg -n '^## ' README.md`

Expected: 功能概览位于使用说明之前，没有验证状态二级标题，开发者信息位于用户内容之后。

Run: `rg -n '真机验证未执行|尚未上机|检测效果未上机|zero-dependency Python|python scripts/release_firmware.py' README.md`

Expected: 无匹配。

Run: `rg -n 'z8-modfusion-gui-v0\\.0\\.1-win64\\.exe|不需要安装 Python|lut-page-frame\\.md' README.md`

Expected: GUI 文件名、无需 Python 的说明和 LUT 分析链接均存在。

- [ ] **Step 3: 检查格式并提交**

Run: `git diff --check -- README.md`

Expected: 无输出，退出码为 0。

```bash
git add -- README.md
git commit -m "docs: reorganize README for GUI users" -- README.md
```

### Task 2: 将用户指南改为 GUI 主流程

**Files:**
- Modify: `docs/release-user-guide.md`
- Reference: `docs/analysis/gui-exe-build.md`
- Reference: `docs/analysis/lut-page-frame.md`

**Interfaces:**
- Consumes: README 的 GUI 主流程和当前发布资产名称。
- Produces: 普通用户无需阅读命令行内容即可完成操作的完整指南。

- [ ] **Step 1: 重组用户指南**

普通用户主流程依次说明文件准备、下载完整性核对、官方 C 3.11 获取、GUI 生成并校验、复制 `out` 全部内容、相机升级、已知限制和回退。GUI 用户不能再被指示跳过包含官方固件获取或完整性核对的章节。

把 Python 环境、命令行套件、build/verify 命令和参数表移到“高级用户：命令行备用方式”附录。保留现有命令行为，不新增功能。

- [ ] **Step 2: 同步验证结论和已知限制**

把 p1 和五类模型改为已通过真机验证。删除 p1 变长包尚未上机的旧表述，保留 Nikon 未确认变长包格式的风险。已知限制加入 LUT 黑色露边上游 BUG 和相对链接。

- [ ] **Step 3: 检查主流程和格式**

Run: `rg -n '^## |^### ' docs/release-user-guide.md`

Expected: GUI 主流程位于命令行附录之前，必要准备步骤没有被标记为可跳过。

Run: `rg -n '真机验证未执行|尚未上机|检测效果未在相机上验证' docs/release-user-guide.md`

Expected: 无匹配。

Run: `git diff --check -- docs/release-user-guide.md`

Expected: 无输出，退出码为 0。

- [ ] **Step 4: 提交用户指南**

```bash
git add -- docs/release-user-guide.md
git commit -m "docs: make GUI the primary user workflow" -- docs/release-user-guide.md
```

### Task 3: 同步基线和模型验证记录

**Files:**
- Modify: `BASELINE.md`
- Modify: `docs/analysis/pcnnp-r17.md`
- Reference: `docs/manual-verification.md`
- Reference: `docs/plan-device-stages.md`

**Interfaces:**
- Consumes: 维护者确认的 p1 和五类模型真机验证结论。
- Produces: 当前技术记录中的统一验证状态。

- [ ] **Step 1: 更新 BASELINE**

把 p1 写成已通过 z8-qemu 和真机验证的当前版本，明确五类模型也已通过真机验证。保留 p0 的哈希和历史验证结论，把 p0 描述为需要原厂主体检测行为时的回退选择。

- [ ] **Step 2: 更新模型分析**

保留上游模型在整合时只有离线测量的历史事实。把本仓当前结论改为 p1 和五类模型已通过真机验证，删除真机验证待办。不得添加未提供的测试场景、样本数量或性能数据。

- [ ] **Step 3: 检查时点和格式**

Run: `rg -n '真机验证未执行|检测效果未上机|检测效果未在相机上确认|未上机状态' BASELINE.md docs/analysis/pcnnp-r17.md`

Expected: 无匹配。上游历史声明可以保留“从未测试”的明确归因和时点。

Run: `git diff --check -- BASELINE.md docs/analysis/pcnnp-r17.md`

Expected: 无输出，退出码为 0。

- [ ] **Step 4: 提交技术记录**

```bash
git add -- BASELINE.md docs/analysis/pcnnp-r17.md
git commit -m "docs: record p1 real-device verification" -- BASELINE.md docs/analysis/pcnnp-r17.md
```

### Task 4: 同步发布说明和资产清单

**Files:**
- Modify: `docs/release-notes-v04.06.p1-draft.md`
- Modify: `docs/release-assets.md`

**Interfaces:**
- Consumes: 当前验证结论、GUI 资产和既有发布决定。
- Produces: 不再包含旧验证待办的发布材料。

- [ ] **Step 1: 更新发布说明草稿**

说明 p1 和五类模型已通过真机验证，用户通过 GUI 在本地生成升级包。删除真机验证待办，保留发布说明的草稿状态和其他未决事项。补充 LUT 黑色露边已知问题。

- [ ] **Step 2: 更新资产清单**

把 GUI 列为普通用户推荐资产，把命令行套件标为高级用户备用资产。把真机验证检查项改为已完成，并把发布说明与 README 的声明要求改为最新结论。保留权重许可、分发决定和其他独立前置事项。

- [ ] **Step 3: 检查发布边界和格式**

Run: `rg -n '发布前待补.*真机|检测效果未在相机上验证|04\\.06\\.p1 未做真机验证|发布执行前仍须完成分阶段真机验证' docs/release-notes-v04.06.p1-draft.md docs/release-assets.md`

Expected: 无匹配。

通读两份文档，确认权重许可和其他未决事项仍存在，没有被改成已完成。

Run: `git diff --check -- docs/release-notes-v04.06.p1-draft.md docs/release-assets.md`

Expected: 无输出，退出码为 0。

- [ ] **Step 4: 提交发布文档**

```bash
git add -- docs/release-notes-v04.06.p1-draft.md docs/release-assets.md
git commit -m "docs: sync release documents with verified p1" -- docs/release-notes-v04.06.p1-draft.md docs/release-assets.md
```

### Task 5: 检查全部当前文档

**Files:**
- Review: `README.md`
- Review: `BASELINE.md`
- Review: `docs/release-user-guide.md`
- Review: `docs/analysis/pcnnp-r17.md`
- Review: `docs/release-notes-v04.06.p1-draft.md`
- Review: `docs/release-assets.md`

**Interfaces:**
- Consumes: Task 1 到 Task 4 的全部文档改动。
- Produces: 一致性和链接检查证据。

- [ ] **Step 1: 扫描当前文档的旧结论**

Run: `rg -n '真机验证未执行|04\\.06\\.p1 尚未上机|检测效果未上机|检测效果未在相机上验证|发布执行前仍须完成分阶段真机验证' README.md BASELINE.md docs/release-user-guide.md docs/analysis/pcnnp-r17.md docs/release-notes-v04.06.p1-draft.md docs/release-assets.md`

Expected: 无匹配。若保留带明确日期的历史决策，逐处确认它不会被读成当前状态。

- [ ] **Step 2: 检查本地 Markdown 链接**

用 Python 标准库提取六份文档中的相对链接，跳过 `http://`、`https://` 和纯页内锚点，按各文档所在目录检查目标存在。

Expected: 所有相对链接目标存在。外部 URL 不需要联网检查。

- [ ] **Step 3: 检查完整差异**

Run: `git diff --check HEAD~4..HEAD`

Expected: 无输出，退出码为 0。

通读完整差异，确认只修改批准的六份当前文档，历史文档和代码没有变化，中文与英文结论一致。
