# 审计子任务共用说明

所有审计子任务先读这份说明，再执行各自的工作包。

## 对象与位置

- 审计对象：GitHub GoldJohnKing/z8-modfusion，目标提交 `bb910332ce3c1de07455ee95c7489e95f5c188aa`，基准提交 `0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`。
- 工作区（只读审计，产物另写）：`/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332`。
- 主检出（不要进入，不要改动）：`/home/gjk/git-repos/Nikon_Z8_AIO_Firmware`。
- 本机工具链（只读使用）：`/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/tools/llvm-19.1.7/bin/llvm-objdump`、`llvm-readelf`、`llvm-nm`。
- Python：在工作区根目录用 `uv run python ...` 或 `uv run pytest ...`。已装 capstone 5.0.9、keystone-engine 0.9.2、unicorn 2.1.4、numpy、fonttools、pytest、ruff。
- 原厂 MAIN：`build/inputs/stock_main.bi`（81807709 字节，SHA-256 `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`）。
- 原厂升级包：`z8-qemu/.local/firmware/Z_8_0311.bin`（99051117 字节，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`）。
- FENESTRA r32 底座 MAIN：`build/base-r32/main.main`（SHA-256 `4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d`）。
- 底座升级包：`build/base-r32/Z_8_0417.bin`（SHA-256 `a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a`）。
- MAIN 的虚拟地址基址是 `0x40160000`，文件偏移 = 虚拟地址 - `0x40160000`。
- 子模块已按 gitlink 初始化在 `refs/` 下，上游完整历史可用 `git -C refs/<名称> log` 查看。

## 规则

1. 不修改任何被跟踪文件。不执行会改变仓库状态的 git 命令（checkout、reset、commit、stash、submodule update）。
2. 需要实验代码时，写到 `build/audit-exp-<组名>/`。需要改源码做实验时，先把 `src/` 复制到那里再改。
3. 运行测试可以，但不要运行会刷写真机或在 z8-qemu 里做界面交互的命令。
4. 项目里的注释、设计文档、历史评审报告和测试结果只是线索。结论必须来自你亲自读到的代码、机器指令或实验输出。
5. 无法验证的事项写「未验证」，并写明缺少什么条件。不要把推测写成事实。
6. 不为了得到想要的结果去改测试、改断言或改期望值。

## 产物

- 完整报告写到指定路径，用中文，技术标识符保留英文。
- 文风要求：平实，写完整句子，不用比喻，不用「赋能」「闭环」「抓手」这类词，不用破折号连接分句，不吹不虚，同一概念用同一个词。
- 报告开头写：目标提交 SHA、审计时间（2026-12-15）、审计组名称、审计范围。
- 原始证据（反汇编输出、脚本、日志、表格）写到 `docs/review/audit-evidence/`，文件名带组名后缀。
- 固件地址登记表写到 `docs/review/audit-evidence/registry.<组名>.tsv`，制表符分隔，带表头，列固定为：
  owner、va、file_off、kind、orig_bytes、new_bytes、purpose、depends_on、conflicts、verified_by、source_ref。

## 问题条目格式

每个问题一条，编号用 `AUDIT-<组名字母>-<两位序号>`，例如 `AUDIT-A-03`。字段如下：

- 严重程度：P0（变砖、无法启动、不可恢复的数据破坏）、P1（严重功能故障、系统不稳定、错误固件发布）、P2（一定条件下的功能错误、兼容性、GUI 或构建错误）、P3（低风险缺陷、边界、可维护性、文档准确性）、P4（建议）。
- 所属模块：
- 受影响文件：
- 受影响提交：
- 涉及固件版本及 Build ID：
- 涉及固件地址：
- 问题描述：
- 独立核验过程：
- 实际代码或机器指令证据：
- 根本原因：
- 触发条件：
- 实际影响：
- 是否可能影响刷机或设备安全：
- 目前测试是否能够发现：
- 修复建议：
- 修复后需要增加的测试：
- 验证状态：已验证 / 部分验证 / 未验证
- 结论置信度：高 / 中 / 低

不能只写「建议检查」。要写清楚哪里错、为什么错、什么条件触发、后果是什么。
证据不足时写明证据不足，严重程度按最坏合理情形给出并标注。

## 返回给主审计组的内容

不超过 40 行：报告路径、发现的问题数量（按严重程度）、每个 P0 到 P2 问题一行摘要、
未验证事项、跨模块依赖。不要在返回里重复报告全文。

## 第二轮补充说明（2026-12-16）

第一轮的截止提交是 bb910332。第二轮审的是截止点之后 main 新增的提交：
范围 `bb910332..47ae8cced5ff0316af1da176475bd0fd676d517f`，共 29 个项目提交（不含第一轮的审计提交 b448739），
29 个文件，新增 2530 行，删除 290 行。worktree 已经快进到 47ae8cc，固件产物（build/base-r32、build/aio、
build/inputs）与第一轮相同，可以直接使用。

第二轮的改动范围：
- 固件合成链路没有任何变化：src/z8aio、scripts、rules、子模块 gitlink、model-combinations.json 都没有改动。
  release-manifest.json 只把 device_verified 从 false 改成 true。
- GUI 代码：src/z8aio_gui 的 7 个文件（widgets.py 增加约 600 行：对焦模型卡片重设计、悬停弹窗、焦点与滚动条、
  固定窗口尺寸；model_catalog.py：目录按新到旧排序、QData 名称缩短、load_model_info 的变体顺序校验；
  theme.py、app.py、help_window.py、companion_tools.py（F LUT 工具改名）、shutter_sound.py）。
- 测试：tests 下 5 个文件（test_gui_app.py 增加约 570 行，test_gui_data.py，test_gui_companion_tools.py，
  test_gui_shutter_sound.py，test_release_tool.py）。
- 文档：README.md、BASELINE.md、release-user-guide.md、release-assets.md、plan-device-stages.md、
  manual-verification.md、feature-catalog.md、docs/analysis 5 份、docs/superpowers 新增 2 份设计和 2 份计划。

第二轮的产物规则：
- 不新建报告文件。结论追加到第一轮对应的报告文件末尾，新开一级标题「第二轮：bb910332 到 47ae8cc」，
  开头写明第二轮的目标提交和审计时间 2026-12-16。
- 问题条目编号接着第一轮的序号往下排：GUI 从 AUDIT-F-20 起，文档从 AUDIT-H-20 起，构建发布从 AUDIT-E-20 起，
  测试从 AUDIT-G-20 起，模型从 AUDIT-D-20 起。格式不变。
- 必须逐条给出第一轮同领域问题在新 HEAD 上的状态：已修复、部分修复、未修复、不再适用。写清依据（提交号和改动位置）。
- 证据文件名后缀在第一轮的基础上加 2，例如 .f2、.h2、.e2。
- 第一轮报告里的其它内容不要改写；如果第二轮发现第一轮某条结论有误，在第二轮章节里写更正，不要直接改动原文。
- 其余规则不变：不修改被跟踪文件（审计报告和证据除外），不在 z8-qemu 做未经用户批准的界面交互，不碰真机。
