# AGENTS.md

本仓库的永久工作规则。开发环境、工具链与固定值位置等「当前事实」见
DEVELOPMENT.md；需要做固件、构建、逆向或 QEMU 相关工作前先读它。

## 测试与发布门禁

- 默认 `uv run pytest` 就是快速档（不含 slow 与 release 标记），每步改动后跑它。
- 阶段收尾跑 `uv run pytest -o addopts= -m "not release"`（约三到四分钟，真实构建与解密的集成测试）。
- 发布前或产物对账跑 `uv run pytest -o addopts=`（全量，含 release 档的产物对账与 QEMU 引导冒烟，需要先备齐 build/ 产物与原厂包）。
- `release` 标记覆盖三类测试：产物对账（比对 `release-manifest.json` 与本地产物，先跑 `scripts/build_release_patch.py`）、可复现性双跑、QEMU 引导冒烟（需要 QEMU 与底座缓存）。脚本每次运行都会把 `device_verified` 写回 `false`，签收改 `true` 要在最后一次脚本运行之后。

## 固定值与文档规则

- 固定值只有一处权威存放：`release-manifest.json`、`rules/` 下的清单、`src/` 里的常量、git 子模块索引。不要往任何 `.md` 文档里写哈希、Build ID、固件版本号、产物大小或记录条数。例外只有下面几类，新增例外先改本条：操作步骤里的字面文件名、路径和命令；DEVELOPMENT.md 里的环境、工具版本与子模块固定方式；`assets/` 下的第三方许可声明；`docs/analysis/` 下机器生成的盘点与冲突快照；`docs/superpowers/specs/` 下带冻结说明的设计文档。固定值本身仍以本条第一句列的位置为准。
- 文档只描述方法和结构，与特定版本解耦。不写验证结果：结果进发布提交的 commit message，机器可读状态用 `release-manifest.json` 的 `device_verified`。
- 不写记录类文档（逐次构建、逐次运行、逐阶段验收的记录）和记录类提交（`docs: record ...`）。过时文档直接删，靠 Git 历史找回。
- 不为 Markdown 文档的文字内容新增测试断言；文档只保留「存在非空」和「链接可解析」两类结构校验。
- 修改固件相关代码后，中途不跑发布脚本、不更新清单；阶段收尾或发布前一次性跑发布脚本更新清单，再跑 release 档对账。

## z8-qemu 行为规则

- 凡是要在 z8-qemu 界面上做交互操作的验证（菜单导航、按按钮、触发快门、确认页面元素），代理必须先把验证方案和交互步骤告诉用户，得到明确确认后才能执行。不得自己看截图理解 UI，也不得自己推测菜单流程往下推进。用户可通过 web 控制端口（`z8-qemu/tools/run_native.py --port`）代为操作。
- 代理可自主完成的只有不涉及 UI 交互的部分：启停会话、脚本化采集（`/capture` 与用户确认过的固定 `/button` 单键序列）、读取和分析日志与产物。确实需要代理逐帧识别图像时，先报告预期收益和成本，用户确认后再执行。
- 生成了要请用户刷入真机的固件后，必须先跑通 z8-qemu 的引导冒烟（release 档），不能只跑引导以外的测试。要求用户刷真机之前，先问用户要不要在 z8-qemu 里人工核验这份待刷固件。
