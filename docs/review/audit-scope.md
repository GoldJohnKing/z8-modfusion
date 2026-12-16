# 审计范围与版本基准

目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`
审计时间：2026-12-15
主审计组：独立审计（OpenCode 会话，工作区为独立 worktree）

## 版本确认

审计开始时重新核对了版本，结果如下。

| 项目 | 记录值 | 来源 |
|---|---|---|
| 基准 tag | `v1.0.0/05.00p1` | `git tag -l` |
| 基准提交 | `0e6bec1d602964cb2bbe11b15273f7b5775fd5b4` | `git rev-parse v1.0.0/05.00p1^{commit}` |
| 远端 main | `bb910332ce3c1de07455ee95c7489e95f5c188aa` | `git fetch origin` 后 `git rev-parse origin/main` |
| 本地 main（审计开始时） | `d0699a7059ab54ec2d5d48c5ddb0981aad5592cd`，随后推进到 `f664a6b6` | `git rev-parse main` |
| 审计截止提交 | `bb910332ce3c1de07455ee95c7489e95f5c188aa` | 本文件 |
| 提交数（基准到目标） | 109，无合并提交，0 个回退 | `git rev-list` |
| 文件数 | 117，新增 50，修改 67，无删除和重命名 | `git diff --name-status` |
| 行数 | 新增 43179，删除 3092 | `git diff --shortstat` |

本地 main 在目标提交之后还有 6 个提交（`a1b4d60` 到 `d0699a7`），内容是焦距模型卡片重设计的设计文档、计划、
GUI 模型目录排序和 `load_model_info` 的变体顺序校验。这 6 个提交和主检出里的未提交改动不在本次审计范围内。
主检出在审计期间被其它会话继续推进到 `f664a6b`，同样不在范围内。

## 工作区

审计在独立 worktree 进行：`/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332`，
分支 `audit/bb910332-bb910332ce3c1de07455ee95c7489e95f5c188aa`。
全部子模块按目标提交的 gitlink 初始化。主检出的 `tools/`、`build/inputs/`、`z8-qemu/.local/` 以符号链接只读使用。

## 子模块版本

| 子模块 | 基准 | 目标 | 处理 |
|---|---|---|---|
| refs/fenestra-z8 | `fe56c7e5` V71.7-r17 | `c027a6b6` V71.7-r32，中途 `ee81d180` r31 | C 组完整审查 |
| refs/expeed7-models | `a42d1848` | `ba7270a6` | D 组审查 |
| refs/lut-to-np3 | 无 | `1c9efdca` v1.5.5-2 | F 组和 I 组审查 |
| refs/nikon-slot-manager | 无 | `c4753afa` v1.3.0-3 | F 组和 I 组审查 |
| refs/NikonFirmwarePatch | `25fefa1e` v0.5.1 | 相同 | 作为依赖审查 |
| refs/z8-card-wav | `2e3fdebc` v0.1.1 | 相同 | A1 组和 B 组审查 |
| refs/z8-single-point-subject-detection | `f1f6ac97` v36-lite | 相同 | A2 组审查 |
| refs/z8-qemu-ycx81 | `d371ead7` | 相同 | 冒烟验证使用 |
| z8-qemu | `ac940900` | 相同 | 冒烟验证使用 |
| nikon-fw-key-tool | `33426e89` | 相同 | 解密使用 |

## 输入固件

| 文件 | 大小 | SHA-256 | 核对结果 |
|---|---|---|---|
| 原厂升级包 `Z_8_0311.bin` | 99051117 | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` | 与 manifest 一致 |
| 原厂 MAIN | 81807709 | `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853` | 与 manifest 一致 |
| r32 底座 MAIN | 81807709 | `4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d` | 在 worktree 重新构建，一致 |
| r32 底座升级包 | 99051117 | `a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a` | 在 worktree 重新构建，一致 |
| 合成 MAIN（默认组合） | 81856277 | `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6` | 在 worktree 重新合成，一致 |
| 合成升级包（默认组合） | 99099685 | `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e` | 在 worktree 重新合成，一致 |
| 基础补丁 | 1951745 | `f17853cdc46d1523f9318b3e477b743bb4d0b1d712618399bb80f0ce9ae7035e` | 在 worktree 重新生成，一致 |
| 组合表 `model-combinations.json` | 647495 | `69f42cb32f3d86cd877ca179a61685616d0af0ecd689b29cd2f5ea69351a6e60` | 在 worktree 重新生成，逐字节一致 |

## 审计的文件

全部 117 个变更文件都在范围内，按工作包分配如下。

| 工作包 | 文件 |
|---|---|
| A1 自有跳板 | `src/z8aio/spaf_defaults.py`、`cwburst.py`、`liveguard.py`、`nraw.py`、`chain.py`、`relocate.py`、`identity.py` |
| A2 spaf 叠加层 | `src/z8aio/extbank.py`、`menus.py`、`audit/` |
| B 补丁整合 | `src/z8aio/compose.py`、`writeset.py`、`rules.py`、`rules/reconciliation.json`、`envelope.py` |
| C 上游 FENESTRA | `refs/fenestra-z8` 从 `fe56c7e5` 到 `c027a6b6` |
| D 模型 | `src/z8aio/pcnnp.py`、`qdata.py`、`models.py`、`refs/expeed7-models`、`model-combinations.json` |
| E 构建与发布 | `src/z8aio/base.py`、`release.py`、`fixtures.py`、`scripts/build_release_patch.py`、`release-manifest.json`、`BASELINE.md` |
| F GUI 与工具 | `src/z8aio_gui/` 全部、`scripts/build_gui_data.py`、`build_gui_exe.ps1`、`build_ffmpeg_slim.py`、`tools-src/`、`assets/` |
| G 测试 | `tests/` 全部 31 个文件 |
| H 文档 | `README.md`、`docs/` 全部 61 个文件、源码注释、GUI 文案 |
| I 许可证 | `LICENSE`、`assets/`、全部子模块许可证 |

未修改但影响本轮功能的文件也在范围内，包括 `src/z8aio/smoke.py`、`tests/test_nfp_parity.py`、
`tests/test_cardwav_harvest.py`、`tests/test_spaf_harvest.py`、`tests/test_fixtures.py` 和子模块里未变化的代码。

## 不在范围或没有执行的项目

| 项目 | 状态 | 原因和替代验证 |
|---|---|---|
| 真机刷写和真机验证 | 本审计不执行 | 未获得设备所有者对刷机的授权。维护者在截止点之后自行完成并记录在主检出提交 fdbd9b8，本审计只读取记录 |（历史改写前是 83c9ed6，见第二轮更正）
| z8-qemu 界面交互 | 已执行 | 用户在审计中途批准了固定 12 步按键序列，带卡巡检通过 |
| Windows 侧 GUI EXE 构建和运行 | 没有执行 | 构建脚本使用 Windows TEMP 下的固定暂存目录，审计期间另一会话在重建 exe，同时运行会互相破坏。WSL 侧前置（GUI 数据目录、精简 FFmpeg）已构建并比较 |
| r17 底座产物的复核 | 没有执行 | 工作区只有 r32 底座产物。r17 相关的文档陈述按无法核对处理 |
| 截止点之后主检出的提交 | 不在范围 | 审计截止提交是 bb910332。之后的提交只用于识别哪些陈述已过时 |
| 磁盘写满、断电、真实硬件时序 | 没有执行 | 需要故障注入环境或真机 |

# 第二轮范围

第一轮截止之后 main 新增的提交：`bb910332ce3c` 到 `47ae8cced5ff0316af1da176475bd0fd676d517f`，29 个项目提交，29 个文件。审计时间 2026-12-16，仍在同一个 worktree 和审计分支上进行，分支已快进到 47ae8cced5ff。

## 第二轮输入与产物的身份

| 项目 | 结果 |
|---|---|
| 固件合成链路输入 | 与第一轮逐字节相同（git diff 为空） |
| release-manifest.json | 只有 device_verified 一行变化 |
| 子模块 | 与第一轮相同，无 gitlink 变化 |
| 测试基线 | 见 audit-verification.md 第二轮章 |

## 第二轮没有执行的项目

| 项目 | 状态 | 原因 |
|---|---|---|
| Windows EXE 的构建和运行 | 没有执行 | 原因与第一轮相同。只核对了主检出已有 exe 文件的哈希与记录 |
| 真机 | 不执行 | 维护者自行完成并记录，第二轮只审记录的一致性 |
