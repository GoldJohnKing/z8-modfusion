# 固件构建与发布系统审计（E 组）

- 目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（main，origin/main）
- 基准提交：`0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`（tag `v1.0.0/05.00p1`）
- 审计时间：2026-12-15
- 审计组：E 组（固件构建与发布系统：底座构建、补丁格式、用户侧生成工具、发布清单、身份字段）
- 工作区：`/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332`

## 审计范围

开发侧：`src/z8aio/base.py`、`fixtures.py`、`identity.py`、`release.py` 里的 `render_patch`、`serialize_patch`、`parse_patch`，以及 `scripts/build_release_patch.py`、`scripts/build_release_kit.py`。
用户侧：`src/z8aio/release.py` 的 `run_build`、`run_verify`、`cli` 及其调用的 `envelope.py`、`models.py`、`pcnnp.py`、`qdata.py`、`writeset.py`，vendor 代码 `refs/z8-card-wav/z8cardwav/envelope.py` 与 `stack.py`，入口 `scripts/release_firmware.py`，清单 `release-manifest.json` 和组合表 `model-combinations.json`。
GUI 只核对 `src/z8aio_gui/controller.py` 调用 `run_build` 的接口契约，界面行为由 F 组负责。

实验沙箱在 `build/audit-exp-e/`，证据文件在 `docs/review/audit-evidence/`，文件名带 `.e`。

## 0. 结论摘要

本组审查了用户侧生成工具的全部校验步骤，并用 250 个对抗用例逐一构造异常输入，另外用 30 个场景检查了开发侧的 `fixtures.py`、`base.py` 和 `build_kit`。所有会让升级包内容偏离固定值的输入都被拦下，失败时输出目录里没有升级包，或者只有原样保留的旧文件。用户侧工具的失败路径是可靠的。

本组没有发现 P0、P1、P2 问题，发现 8 个 P3 问题和 4 个 P4 问题。P3 问题分成四类。第一，`run_verify` 的反查和组合键解析不检查唯一性和格式，畸形输入下以回溯退出，没有 `verification.json`。第二，清单和组合表里的冗余字段不做交叉核对，不一致时构建照常通过；输出文件名与报告文件名相同时没有保护。第三，开发侧的 `fixtures.py`、`build_kit` 和 `build_release_patch.py` 对损坏的缓存、半成品和写入顺序处理不完整，底座构建的字体没有按哈希固定。第四，用户指南有三处表述与命令行工具的实际行为不一致。P4 问题是 `run_build` 的一条没有现实入口的未捕获异常，以及三处不影响结果的顺序、清理和权限问题。这些问题都不会让错误固件通过校验。

对 D 组的 AUDIT-D-01，本组独立判断为 P2，与 D 组一致。对 AUDIT-D-08，本组确认反查字典不检查唯一性，当前组合表的 1920 个包哈希没有重复，所以它是潜在缺陷，严重程度 P3，并入 AUDIT-E-01。

有一条环境事项需要主审计组注意。本工作区 `build/inputs/` 下的文件全部是指向主检出的有效符号链接，包括 `stock_main.bi`、`Z_8_0311.dec`、`key.json` 和目录 `key-firmware/`。`ensure_stock_main` 在当前状态下命中快路径，不做任何写入。`fixtures.py` 的两个写入点会跟随符号链接：重写 `stock_main.bi` 和重新解密 `.dec`。这两个分支分别在 `stock_main.bi` 哈希不符和 `.dec` 缺失时才会到达，到达时写入会落到主检出的 `build/inputs/`。本组只做了只读检查，没有触发这两个分支。

本组用独立实现重算了 19 个带 Build ID 的 MAIN，结果与镜像里的值全部一致。当前清单里 `build_id`、`base_build_id`、组合表默认项、全 stock 项和基础合成产物六处指向一致。


## 1. 用户侧流程逐步分析

本节按代码执行顺序列出每一步。行号指 `src/z8aio/release.py` 在目标提交下的行号。

### 1.1 命令行入口 `cli`

| 步骤 | 通过条件 | 失败时的动作 | 半成品 | 沿用旧文件 |
| --- | --- | --- | --- | --- |
| argparse 解析参数 | 参数合法 | argparse 打印用法，退出码 2 | 无 | 否 |
| `load_manifest` | 清单是 JSON 对象，schema 等于 `z8-modfusion-release/v4`，全部必填字段存在且类型正确（`device_verified` 必须是布尔值） | 打印 `ERROR: <原因>`，返回 2 | 不创建输出目录，不写报告 | 否 |
| `resolve_input` 解析 `--patch` 与 `--stock` | 显式参数优先。没有参数时依次找 `<input-dir>/<清单文件名>` 和 `<套件根>/<清单文件名>` | 全部不存在时返回第一个候选路径，并在 stderr 打印 `note: input not found ...`。这一步本身不失败 | 无 | 否 |
| 分派 | `build` 调 `run_build`，`verify` 调 `run_verify` | 见下两节 | | |

`build` 子命令没有模型选择参数，命令行只能生成默认组合。模型选择只能通过 `run_build` 的 `model_selection` 参数传入，GUI 走这条路。

### 1.2 `run_build`

| 步骤 | 通过条件 | 失败时的动作与检查项 | 半成品 | 沿用旧文件 |
| --- | --- | --- | --- | --- |
| 0 创建输出目录 | `mkdir(parents=True, exist_ok=True)` 成功 | 打印 `ERROR: cannot create output directory`，返回 2 | 可能已建出部分上级目录 | 否 |
| 1 `load_manifest` | 同 1.1 | 返回 2 | 无 | 否 |
| 1 `normalize_selection` | 类别名和变体名都在表里 | `ValueError` 记为 `models.selection`。其它类型的异常没有捕获（AUDIT-E-02） | 无 | 否 |
| 1 `load_combinations` | 文件存在，大小与 SHA-256 等于清单，JSON 可解析，schema 等于 `v2`，每一项的 `build_id`、`target_main_sha256`、`output_size`、`output_sha256` 格式合法 | 记为 `input.combinations.exists/size/sha256/parse/schema/entries`，抛 `ReleaseError` | 无 | 否。不核对项数、键格式和顶层字段（AUDIT-E-03） |
| 1 `combinations.lookup` | 选择对应的组合键在表里存在 | `combinations.lookup` | 无 | 否 |
| 2 `load_stock` | 文件存在。大小等于清单。SHA-256 等于清单。`require_official_input` 用 vendor 自带的 `resources/input.json` 再比一次全长 SHA-256。`Package` 解析通过：长度、外层字段、XOR 表恢复、模块目录、包体 CRC16、SHA1、模块名、各模块 CRC16、四个非 EG 模块的 SHA-256 | 依次记为 `input.stock.exists/size/sha256/official/structure`。读文件时的系统错误记为 `input.stock.read` | 无 | 否 |
| 3 `extract_stock_main` | EG 模块长度等于清单的 `stock_main.size` 加 2。去掉 2 字节 CRC 后的 SHA-256 等于清单 | `input.stock_main.size` 或 `input.stock_main.sha256` | 无 | 否 |
| 4 `load_patch_stream` | 文件存在，大小与 SHA-256 等于清单。`_parse_patch_raw` 通过：魔数 `Z8MODPT1`，头长在范围内，头是 JSON 对象，`record_count` 是非负整数，zlib 解压不超过 256 MB，流完整且没有尾随字节。`_validate_patch_header` 通过：schema、`firmware_version`、`build_id` 等于清单的 `base_build_id`，`stock_main` 与 `target_main` 的大小和哈希等于清单 | 记为 `input.patch.*`、`patch.parse`、`patch.schema/version/build_id/stock_main/target_main` | 无 | 否 |
| 4 `apply_patch_stream` | 每条记录长度为正，`dst` 不倒退，终点不超过目标长度，不跨原厂区与追加区的边界，copy 源在原厂 MAIN 内，追加区无间隙且全覆盖，记录总数等于 `record_count`。结果的 SHA-256 等于清单的 `base_main` | 记为 `patch.apply` 或 `main.result.sha256` | 无 | 否 |
| 5 `_apply_models` | `derive_models` 对每个选中的模型文件校验存在、长度、整文件 SHA-256、Z8M1 头的魔数和两个 CRC32、区域不越界、原厂记录头、当前镜像该区域与原厂一致、body 的 SHA-256，写入集等长且不重叠。覆盖后重算的 Build ID 等于组合表项，结果 SHA-256 等于组合表项 | 记为 `models.apply`、`models.build_id`、`models.main.sha256` | 无 | 否 |
| 5 `verify_main_identity` | 公共版本指令、运行时身份串、尾身份串、末尾横幅、CRC16 邻域、Build ID 六处读校验 | 记为 `main.identity.*` | 无 | 否 |
| 6 输出路径检查 | 输出路径的已解析路径不等于原厂包、补丁、清单的路径。已存在时必须是普通文件。已存在且不带 `--force` 时，SHA-256 必须等于组合表项，相等则复用 | 记为 `output.collision` 或 `output.exists` | 无 | 复用路径仍执行完整读回校验 |
| 6 `build_package` 与 `verify_package_bytes` | 包的大小与 SHA-256 等于组合表项。EG 的 CRC16 尾巴使模块 CRC 为 0。`z8stack.unpack` 独立读回通过。读回的 EG 等于合成 MAIN 加 CRC16 | 记为 `output.size`、`output.sha256`、`container.eg_crc16`、`container.readback`、`container.eg_matches_main`、`build.package` | 无 | 否 |
| 6 `_atomic_write_bytes` | 临时文件写入、`fsync`、盘上哈希复核、`os.replace` 成功。`os.replace` 失败时重试 3 次，间隔 0.2 秒 | 记为 `output.write`。`finally` 删除临时文件 | 进程被硬杀时留下 `.Z_8_AIO_0501p1.bin.<随机串>.tmp`（AUDIT-E-10） | 旧文件在失败时原样保留 |
| 7 盘上复核 | 输出文件的 SHA-256 等于组合表项 | `output.ondisk`，并删除输出文件 | 无 | 否 |
| 7 `write_report` | 报告原子写入成功 | 失败时等 0.2 秒重试一次。仍失败打印 `ERROR: cannot write verification report`，返回 2 | 升级包已写出，没有报告 | 否 |

失败分支统一这样处理：打印 `ERROR: release check failed: <检查项>`，写一份 `result` 为 `FAIL`、`output` 为 `null` 的报告，返回 1。报告写不出来时返回 2。

工具没有内存缓存，也没有磁盘缓存。唯一复用已有文件的路径是输出目录里已有文件的 SHA-256 恰好等于当前组合的期望值。

### 1.3 `run_verify`

| 步骤 | 通过条件 | 失败时的动作与检查项 | 半成品 |
| --- | --- | --- | --- |
| 0 `load_manifest`，创建报告目录 | 同 1.1 | 返回 2 | 无 |
| 1 `load_combinations`，建反查字典 | 同 1.2。反查字典是 `output_sha256` 到表项的映射，不检查唯一性 | 同 1.2 | 无 |
| 2 `load_stock` | 同 1.2 | 同 1.2 | 无 |
| 3 提取原厂 MAIN，校验并应用补丁 | 同 1.2 的第 3、4 步 | 同 1.2 | 无 |
| 4 读包并反查 | 包文件存在且可读。包的 SHA-256 在反查字典里 | `output.exists`、`output.read`，或 `output.sha256`（文字是 `does not match any of the N expected combinations`） | 无 |
| 4 还原模型选择并叠加 | `_selection_from_combination_key` 把键拆成字典。`_apply_models` 的期望值取自反查到的表项。`verify_main_identity` | `derive_models` 的异常记为 `models.apply`。畸形键抛出未捕获的 `ValueError`（AUDIT-E-01） | 无 |
| 5 `verify_package_bytes`，写报告 | 同 1.2 | 同 1.2。报告目录是 `--output-dir`，没有这个参数时是包所在目录 | 无 |

`verify` 的期望值来自反查到的表项。它回答的问题是：这个包是否恰好是表里 1920 种组合之一，并且内容与该项自洽。


## 2. 对抗实验

### 2.1 实验方法

每个用例把套件复制到 `build/audit-exp-e/cases/<用例>/`，原厂包用硬链接放进 `inputs/`，按用例改动一个输入，然后在套件根目录运行 `.venv/bin/python scripts/release_firmware.py build` 或 `verify`，解释器与 `uv run python` 相同。需要模型选择或 `force` 的用例通过 `build/audit-exp-e/run_sel.py` 直接调用 `run_build`，参数形式与 GUI 相同。每个用例记录退出码、标准输出与标准错误、输出目录的全部条目（含隐藏文件，带 inode、修改时间、大小、SHA-256）和 `verification.json` 的摘要。完整记录在 `docs/review/audit-evidence/exp-e.*.log`。

基线：未改动的套件构建返回 0，报告 37 项检查，34 项 PASS，1 项 NOT_RUN，输出包 SHA-256 等于 `1abff5b6…`。本机一次构建约 4 秒，峰值内存约 783 MB。

用户侧共 250 个用例，分布如下。

| 组 | 内容 | 用例数 | 日志 |
| --- | --- | --- | --- |
| a | 补丁改动、截断、头部字段改动、记录流损坏 | 38（日志 37，misc 1） | `exp-e.a-patch.log` |
| b | 原厂包改动、换版本、容器被重签 | 15 | `exp-e.b-stock.log` |
| c | 清单哈希不符、缺字段、schema、冗余字段不一致 | 60（日志 59，misc 1） | `exp-e.c-manifest.log` |
| d | 组合表被改、少一项、多一项、键格式非法、反查重复 | 25 | `exp-e.d-combos.log` |
| e | 输出目录已有文件、切换模型后重建、符号链接 | 30 | `exp-e.e-outdir.log` |
| f | 模型文件缺失、损坏、调包、目录布局 | 17 | `exp-e.fg-models-selection.log` |
| g | 选择字符串非法的各种形式、组合键字符串解析 | 22（fg 日志 21，misc 1） | `exp-e.fg-models-selection.log` |
| h | 路径含空格、中文、符号链接、超长路径 | 19 | `exp-e.h-paths-j-syspython.log` |
| i | 写入中途失败、只读目录、进程被杀 | 16 | `exp-e.i-write-failures.log` |
| 合计 | | 250 | |
| j | 系统解释器、隔离模式、去断言、导入追踪 | 8（h/j 日志 6，misc 2） | `exp-e.h-paths-j-syspython.log`、`exp-e.misc.log` |

### 2.2 组 a：补丁异常

全部 38 例返回 1，报告 `result` 为 `FAIL`，输出目录只有 `verification.json`。拦截位置分三层。

| 畸形输入 | 拦截位置 | 报告里的失败文字 |
| --- | --- | --- |
| 压缩流或头部翻转 1 字节，清单不变 | `input.patch.sha256` | 实际哈希与期望哈希 |
| 截断 1 字节、一半、空文件，清单不变 | `input.patch.size` | 实际大小与期望大小 |
| 截断 1 字节或 1024 字节，清单的补丁大小与哈希已同步 | `patch.parse` | `patch payload truncated (zlib stream incomplete)` |
| 截到 11 字节 | `patch.parse` | `patch file too short` |
| 截到 12 字节，或头长字段为 0、为 0xFFFFFFFF | `patch.parse` | `patch header length out of range` |
| 魔数改动 | `patch.parse` | `bad patch file magic` |
| 末尾追加 1 字节，或 zlib 流之后有尾随数据 | `patch.parse` | `patch payload has trailing bytes after zlib stream` |
| 记录流解压后超过 256 MB | `patch.parse` | `patch payload exceeds size limit` |
| 头部 `firmware_version`、`build_id`（含大小写不同）、`stock_main` 的哈希或大小、`stock_main` 段删除、`target_main` 哈希、schema | `patch.version`、`patch.build_id`、`patch.stock_main`、`patch.target_main`、`patch.schema` | 逐项给出两侧的值 |
| 头部缺 `record_count`，或它的值是 `true` | `patch.parse` | `patch record_count must be a non-negative integer` |
| `record_count` 改成 0 | `patch.apply` | `record count mismatch: stream 495667 != header 0` |
| 记录流截掉末尾 20 字节 | `patch.apply` | `malformed record stream: truncated data record` |
| 删除最后一条记录并同步 `record_count` | `patch.apply` | `append region not fully covered` |
| 未知 tag、11 个连续 0x80、截断的 varuint | `patch.apply` | `unknown record tag 2`、`varuint overflow`、`truncated varuint` |
| copy 记录的源越过原厂 MAIN 末尾 | `patch.apply` | `copy source out of bounds: src 81807701 len 57` |
| 最后一条记录的 `dst` 加 1 | `patch.apply` | `record out of target bounds at dst 81856167` |
| 追加一条零长度记录 | `patch.apply` | `non-positive record length` |
| copy 记录的源改到原厂 MAIN 内的另一个位置 | `main.result.sha256` | 实际哈希与期望哈希 |
| 翻转第一条 data 记录里的 1 个数据字节，结构保持合法 | `main.result.sha256` | 实际哈希与期望哈希 |

最后两行说明：补丁记录在结构上完全合法时，由结果 MAIN 的 SHA-256 拦下。

### 2.3 组 b：原厂包异常

15 例全部返回 1。原厂包的固定值分四层，每层各拦下一类改动。

| 畸形输入 | 拦截位置 |
| --- | --- |
| 正中、首字节、末字节各翻转 1 字节；换成 `Z_8_0416.bin`（大小相同）；重签容器（EG 偏移 0x1000 翻转 1 字节并重算模块 CRC、包 CRC、SHA1） | `input.stock.sha256`，固定值来自清单 |
| 上一行任一情形，再把清单的 `stock_package.sha256` 同步 | `input.stock.official`，固定值来自 vendor 的 `resources/input.json` |
| 再把 `input.json` 也同步 | `input.stock_main.sha256`，固定值来自清单的 `stock_main` |
| 再把清单的 `stock_main` 也同步 | `patch.stock_main`，固定值来自补丁头部 |
| 截断 1 字节、追加 1 字节、空文件 | `input.stock.size` |
| 文件缺失，路径是同名目录 | `input.stock.exists` |
| 权限 000 | `input.stock.read`，文字带 `[Errno 13] Permission denied` |

四层的固定值互不依赖来源。要让一个被改动的原厂包通过全部检查，需要同时改清单、vendor 的 `input.json`、补丁头部和组合表。

### 2.4 组 c：清单异常

| 畸形输入 | 退出码 | 结果 |
| --- | --- | --- |
| 清单里补丁、原厂包、组合表的哈希或大小与文件不符 | 1 | 对应的 `input.*.sha256` 或 `input.*.size` |
| 清单的 `stock_main` 大小或哈希错，`base_build_id` 错，`base_main` 哈希或大小错 | 1 | `input.stock_main.*`、`patch.build_id`、`patch.target_main` |
| 删除 13 个顶层字段中的 12 个（`references` 除外），删除各段必填字段 8 个 | 2 | `ManifestError`，文字指出缺哪个字段，没有输出目录，没有报告 |
| `device_verified` 为字符串、`null`、数字 0、数字 1、空串 | 2 | `ManifestError` |
| schema 为 v3 或 v5，JSON 非法，JSON 数组，空文件，带 BOM，文件不存在，版本串格式错，Build ID 小写，文件名含斜杠或为空，size 为负数或布尔值 | 2 | `ManifestError` |
| `device_verified` 为 `true` | 0 | PASS，对校验流程没有影响 |
| 删除 `references` 段 | 0 | PASS。`load_manifest` 不要求这个字段，但 `scripts/build_release_patch.py` 第 298 行直接读它（AUDIT-E-08） |
| `build_id` 改成 0x00000001 | 0 | PASS。标题行打印 `0x00000001`，报告里的 `build_id` 仍是组合表项的 0xF9CAEA98（AUDIT-E-03） |
| `target_main.sha256`、`output.sha256`、`output.size`、`combinations.default`、`combinations.count` 改错 | 0 | PASS。这五个字段不参与校验（AUDIT-E-03） |
| `output.filename` 改成 `verification.json` | 0 | PASS。升级包先写出，随后被报告覆盖，最后目录里只有一个 6678 字节的 JSON 文件（AUDIT-E-04） |
| `output.filename` 改成 `model-combinations.json`，`--output-dir .`，不带 `--force` | 1 | `output.exists` |
| 同上，带 `--force` | 0 | PASS。套件里的组合表被 99 MB 的升级包覆盖（AUDIT-E-04） |

### 2.5 组 d：组合表异常

清单没有同步时，任何一处改动都在 `input.combinations.sha256` 被拦下。下表是清单已同步后的结果。

| 畸形输入 | 退出码 | 结果 |
| --- | --- | --- |
| 默认组合的 `build_id` 改错 | 1 | `models.build_id` |
| 非默认组合（744:v3）的 `build_id` 改错，构建默认组合 | 0 | PASS。错误的表项不被读取 |
| 同上，构建 744:v3 | 1 | `models.build_id`，文字是 `computed 0xE98B886E != expected 0x11111111` |
| 默认组合的 `target_main_sha256`、`output_sha256`、`output_size` 改错 | 1 | `models.main.sha256`、`output.sha256`、`output.size`，都在写盘之前失败 |
| 删掉默认组合，或删掉正在构建的组合 | 1 | `combinations.lookup` |
| 删掉一个未被选择的组合，或删掉 960 项 | 0 | PASS。`combinations.count` 不核对（AUDIT-E-03） |
| 追加一项格式合法的条目，或追加一项键为 `garbage` 的条目 | 0 | PASS。`load_combinations` 不校验键的格式（AUDIT-E-01） |
| 表项的 `build_id` 小写，表项缺字段，schema 为 v1，`combinations` 为空对象，JSON 非法，文件不存在 | 1 | `input.combinations.entries`、`schema`、`parse`、`exists` |
| 顶层 `base_build_id`、`base_main_sha256`、`default_combination`、`firmware_version` 改错 | 0 | PASS。顶层字段不校验（AUDIT-E-03） |
| verify：追加键为 `garbage` 的条目，它的 `output_sha256` 指向默认包 | 1 | 未捕获的 `ValueError: not enough values to unpack`，Python 回溯，没有报告（AUDIT-E-01） |
| verify：追加键为 `700:opt` 的条目，值照抄默认组合 | 0 | PASS。报告里的 `combination_key` 是 `700:opt`，与包的实际内容不符（AUDIT-E-01） |
| verify：744:v3 条目的 `output_sha256` 改成默认包的哈希，该条目排在默认条目之前 | 0 | PASS。反查时默认条目后出现，覆盖前者 |
| 同上，把 744:v3 条目移到末尾 | 1 | `container.eg_matches_main`。反查选中了 744:v3 条目，读回的 EG 与 744:v3 的 MAIN 不符，被拦下 |

### 2.6 组 e：输出目录已有文件

每个用例在运行前后比较输出文件的 inode、修改时间、大小和 SHA-256。

| 输出目录的初始状态 | 参数 | 退出码 | 结果 | 旧文件 |
| --- | --- | --- | --- | --- |
| 同名文件内容是随机字节 | 无 | 1 | `output.exists` | 原样保留 |
| 同名文件内容是随机字节 | `--force` | 0 | PASS | 被替换，inode 变化 |
| 默认组合的合法包 | 无 | 0 | PASS，走复用路径，仍做读回校验 | 未改写，inode 不变 |
| 默认组合的合法包 | `--force` | 0 | PASS | 被替换 |
| 744:v3 组合的合法包，构建默认组合 | 无 | 1 | `output.exists`，文字给出实际哈希与期望哈希，并提示 `remove it or pass --force` | 原样保留 |
| 744:v3 组合的合法包，构建默认组合 | `--force` | 0 | PASS | 被替换 |
| 默认组合的合法包，切换到 744:v3 重建（GUI 路径，不带 force） | 无 | 1 | `output.exists` | 原样保留 |
| 默认组合的合法包，切换到 744:v3 重建 | force | 0 | PASS | 被替换 |
| 744:v3 的合法包，切回默认组合重建 | 无 | 1 | `output.exists` | 原样保留 |
| 同名目录 | 无或 `--force` | 1 | `output.exists`，文字是 `exists and is not a regular file` | 目录未被删除 |
| 指向原厂包的符号链接 | `--force` | 1 | `output.collision` | 原厂包未变 |
| 指向另一个合法包的符号链接 | 无 | 1 | `output.exists` | 符号链接的目标未变 |
| 指向另一个合法包的符号链接 | `--force` | 0 | PASS | 符号链接本身被普通文件替换，目标未变 |
| 合法包加一份旧的 FAIL 报告 | 无 | 0 | PASS，报告被更新 | 包未改写 |
| 被改动 1 字节的包加一份旧的 PASS 报告 | 无 | 1 | `output.exists`，旧报告被 FAIL 报告替换 | 包未改写 |
| 被截断 1 字节的包 | 无 | 1 | `output.exists` | 原样保留 |
| 合法包，`verification.json` 是一个目录 | 无 | 2 | `ERROR: cannot write verification report: cannot replace ... Is a directory` | 包未改写 |
| `--output-dir` 是一个普通文件 | 无 | 2 | `ERROR: cannot create output directory` | |
| `--output-dir` 是指向目录的符号链接，或指向 `inputs`，或指向套件根目录，或指向多级新目录 | 无 | 0 | PASS，产物出现在指定目录 | |
| 744:v3 的合法包，`--force` 重建，模型文件缺失 | `--force` | 1 | `models.apply` | 原样保留 |
| 合法包加 PASS 报告，原厂包损坏后再次 build | 无 | 1 | `input.stock.sha256`。旧报告被 FAIL 报告替换 | 包未改写 |
| verify：744:v3 的合法包 | 无 | 0 | PASS，报告的 `combination_key` 是 744:v3 | |
| verify：包不存在，包路径是目录 | 无 | 1 | `output.exists` | |
| verify：包被改动 1 字节，或把原厂包当成待验证包 | 无 | 1 | `output.sha256`，`does not match any of the 1920 expected combinations` | |

切换模型后重建不会静默复用旧包。已有文件的哈希与当前组合的期望值比较，不相等就失败，旧文件原样保留。GUI 在调用 `run_build` 之前先删除整个 out 目录，所以 GUI 路径不会走到这一步。

### 2.7 组 f：模型文件异常

| 畸形输入 | 退出码 | 结果 |
| --- | --- | --- |
| `PCNNP700.BIN` 缺失，路径是目录，权限 000 | 1 | `models.apply` |
| `PCNNP700.BIN` 或 `QDATA_VEH_V2.BIN` 翻转 1 字节 | 1 | `models.apply`，`model file ... sha256 mismatch` |
| `PCNNP744_V3.BIN` 改名成 `PCNNP744_V4.BIN` | 1 | `models.apply`，哈希与期望值不符 |
| 被选中的 `PCNNP750_CAL.BIN` 被 `PCNNP750.BIN` 的内容覆盖 | 1 | `models.apply`，哈希与期望值不符 |
| 被选中的 `QDATA_ANI_V2.BIN` 被 `QDATA_ANI_CAL.BIN` 的内容覆盖 | 1 | `models.apply`，哈希与期望值不符 |
| `PCNNP740.BIN` 截掉 1 字节 | 1 | `models.apply`，`is 1165699 bytes, expected 1165700` |
| `PCNNP700.BIN` 被 `PCNNP740.BIN` 的内容覆盖 | 1 | `models.apply`，长度不符 |
| 15 个模型文件全部删除，选择全部 stock | 0 | PASS，Build ID 是 0x97D1176C |
| 删除未被选中的 7 个变体文件，构建默认组合 | 0 | PASS。只有被选中的文件会被读取 |
| 15 个文件平铺在一个目录，`models_dir` 用绝对路径传入 | 0 | PASS |
| 平铺目录缺 `PCNNP700.BIN`，或 `models_dir` 指向模型在子目录里的层级 | 1 | `models.apply`，`missing model file` |
| 模型目录换成符号链接 | 0 | PASS |
| 已有合法包，`--force` 重建时 `QDATA_ANI_V2.BIN` 损坏 | 1 | `models.apply`，旧包原样保留 |

每个变体文件的 SHA-256 单独固定在 `pcnnp.py` 和 `qdata.py` 的表里，同尺寸的另一个合法模型调包也会被拦下。

### 2.8 组 g：选择字符串非法

| `model_selection` | 退出码 | 结果 |
| --- | --- | --- |
| `{"700": "OPT"}`，`{"744": "V4"}` | 1 | `models.selection`，`unknown variant` |
| `{"700": "opt2"}`，`{"700": ""}`，`{"700": " opt"}`，`{"700": "opt "}`，`{"700": "opt\|740:opt"}` | 1 | `models.selection` |
| `{"XYZ": "opt"}`，`{"": "opt"}`，`{"700 ": "opt"}`，`{"QDATA_ANI": "v2"}`，`{"7440": "v4"}` | 1 | `models.selection`，`unknown subject model category` |
| `{"700": 1}`，`{"700": null}` | 1 | `models.selection` |
| `{700: "opt"}`，类别名是整数 | 1 | `models.selection` |
| `{"700": ["opt"]}` | 1 | 未捕获的 `TypeError: unhashable type: 'list'`，Python 回溯，没有报告（AUDIT-E-02） |
| `{}` | 0 | PASS，补全为默认组合 |
| `{"744": "stock"}` | 0 | PASS，Build ID 0x9F3D5FF2，其余类别取默认值 |
| `{"700": "stock", "qdata_veh": "v1"}` | 0 | PASS，Build ID 0x05191267 |
| 七类全部 stock | 0 | PASS，Build ID 0x97D1176C，等于 `base_build_id` |

大小写、空格、空串、多余分隔符都被拒绝，没有自动纠错。缺省的类别按默认值补全，报告的 `combination_key` 记录补全后的组合。

`_selection_from_combination_key` 只在 `verify` 里使用，它把表里的键拆回字典。直接调用它得到的结果如下。

| 键字符串 | 结果 |
| --- | --- |
| `700:opt\|\|740:opt`，`700:opt\|`，`\|700:opt`，`700-opt`，`700`，空串 | `ValueError: not enough values to unpack` |
| `700:` | 字典 `{"700": ""}`，随后 `normalize_selection` 报未知变体 |
| `700:opt:extra` | 字典 `{"700": "opt:extra"}`，随后报未知变体 |
| `700:opt\|700:opt` | 字典 `{"700": "opt"}`，重复的类别被合并，补全后等于默认组合 |
| `700:OPT` | 字典 `{"700": "OPT"}`，随后报未知变体 |

第一种情况在 `run_verify` 里没有被捕获（AUDIT-E-01）。后四种在 `_apply_models` 里由 `derive_models` 捕获，记为 `models.apply`。

### 2.9 组 h：路径

| 情形 | 退出码 | 结果 |
| --- | --- | --- |
| 套件目录路径含空格，或含中文 | 0 | PASS |
| 原厂包放在含空格、中文、括号、加号的目录，`--stock` 用相对路径，`--output-dir` 用带 `..` 的相对路径 | 0 | PASS |
| 从另一个工作目录用 `../kit/scripts/release_firmware.py` 调用 | 0 | PASS |
| 套件根目录通过符号链接访问，输出目录也是符号链接 | 0 | PASS |
| `inputs/Z_8_0311.bin` 是相对符号链接 | 0 | PASS |
| `inputs/Z_8_0311.bin` 是悬空符号链接 | 1 | `input.stock.exists`，之前有一行 `note: input not found` |
| `--stock` 带 `./` 与冗余的 `././`，或末尾多一个斜杠 | 0 | PASS |
| 原厂包文件名大小写不同，不给 `--stock` | 1 | `input.stock.exists` |
| 原厂包放在套件根目录，不在 `inputs/` | 0 | PASS。这是 `resolve_input` 的第二候选 |
| `--input-dir` 指向只放了原厂包的目录，不给 `--patch` | 1 | `input.patch.exists`。给了 `--input-dir` 后不再回退到套件的 `inputs/` |
| `--input-dir` 指向同时放了原厂包和补丁的目录，或另给 `--patch` | 0 | PASS |
| 套件放在 3574 字符深的路径下 | 0 | PASS |
| 输出目录 3823 字符深，或 4006 字符深（临时文件路径 4039 字符） | 0 | PASS |
| 输出目录 4068 字符深（临时文件路径 4101 字符，超过 Linux 的 4096 上限） | 2 | `ERROR: release check failed: cannot write temporary file`，随后 `ERROR: cannot write verification report`。没有升级包，没有临时文件残留 |
| 输出目录路径 4297 字符 | 2 | `ERROR: cannot create output directory` |

### 2.10 组 i：写入中途失败

写入中途的失败用进程内替换函数的方式模拟，只替换当前进程里 `z8aio.release` 模块的属性。

| 情形 | 退出码 | 升级包 | 临时文件 | 旧文件 |
| --- | --- | --- | --- | --- |
| 输出目录只读，目录为空 | 2 | 无 | 无 | |
| 输出目录只读，已有默认组合的合法包，不带 `--force` | 2 | 复用，读回校验通过。报告写不出来 | 无 | 未改写 |
| 输出目录只读，已有 744:v3 的合法包，`--force` | 2 | 无 | 无 | 原样保留 |
| 写临时文件时先写入 30 MB 再收到 `ENOSPC`，已有 744:v3 的合法包，`--force` | 2 | 无 | 已删除 | 原样保留 |
| 同上，已有默认组合的合法包和 PASS 报告 | 2 | 无 | 已删除 | 包和报告都未改写 |
| `fsync` 返回 `EIO` | 2 | 无 | 已删除 | |
| 写完 99 MB、`fsync` 之前进程被硬杀（`os._exit`） | 3 | 无 | 残留 `.Z_8_AIO_0501p1.bin.bhl8n3nc.tmp`，大小 99099685 字节 | |
| 同上，随后在同一目录正常运行一次 | 0 | 有 | 残留的临时文件仍在 | |
| 同上，但目录里先放 744:v3 的合法包并带 `--force` | 3 | 无 | 残留 | 原样保留 |
| `fsync` 处收到 `KeyboardInterrupt`（模拟 Ctrl+C） | 被 SIGINT 终止，回溯是 `KeyboardInterrupt` | 无 | 无，`finally` 已清理 | |
| 封包完成后、写盘前输出目录被删 | 0 | 有。`_atomic_write_bytes` 重建了目录 | 无 | |
| 临时文件通过盘上复核后、`os.replace` 前输出目录被删 | 1 | 无。报告写盘时重建了目录 | 无 | |
| `os.replace` 前两次抛 `PermissionError`，第三次成功 | 0 | 有 | 无 | |
| `os.replace` 始终抛 `PermissionError` | 2 | 无。报告也写不出来 | 已删除 | 原样保留 |
| 临时文件的盘上哈希与期望不符 | 2 | 无 | 已删除 | 原样保留 |
| `os.replace` 成功后，最终文件的盘上哈希与期望不符 | 1 | 工具删除了刚写出的文件，报告 `output.ondisk` | 无 | |
| `--output-dir` 是只读目录下的新子目录 | 2 | 无 | | |

结论有四条。第一，除了进程被硬杀，所有写入失败都不留下临时文件，也不覆盖旧文件。第二，硬杀留下的临时文件不会被后续运行清理（AUDIT-E-10）。第三，Ctrl+C 走 `finally` 清理。第四，退出码 2 出现在报告也写不出来的情形，与用户指南对退出码的说明不完全一致（AUDIT-E-09）。

### 2.11 组 j：零安装与只用标准库

| 运行方式 | 结果 |
| --- | --- |
| `/usr/bin/python3`（3.14.4），环境变量清空（没有 `VIRTUAL_ENV`、`PYTHONPATH`，`HOME` 指向不存在的目录） | 返回 0，输出包 SHA-256 等于 `1abff5b6…` |
| 同上，加 `-I -O -B`（隔离模式，去断言，不写字节码），运行 `build` 与 `verify` | 返回 0，哈希相同 |
| 同上，加 `-S -E`（不导入 `site`，没有 site-packages） | 返回 0 |
| 从套件外用绝对路径调用脚本，`PATH` 只有 `/usr/bin:/bin` | 返回 0 |
| uv 管理的 Python 3.12.13，环境变量清空 | 返回 0，哈希相同 |
| uv 管理的 Python 3.11.17，环境变量清空 | 返回 0，哈希相同。项目声明要求 3.12 或更高，工具没有版本检查，3.11 上也能运行 |

导入追踪：运行 `build` 时新增的顶层模块里，不在 `sys.stdlib_module_names` 的只有 `z8aio` 和 `z8cardwav`。`numpy` 和 `capstone` 没有被导入。`z8aio.release` 里的三处 `import numpy` 和 `z8aio.writeset` 里的一处都在函数内部，用户侧路径不调用这些函数。`pcnnp.py` 和 `z8cardwav/builder.py` 在模块顶层导入 `subprocess`，但用户侧路径不调用 `git` 或外部程序。

`-O` 模式下校验不受影响。用户侧代码不依赖 `assert` 做输入校验，vendor 代码用显式的 `require` 函数。


## 3. 补丁格式

### 3.1 文件布局

补丁文件由四段组成：8 字节魔数 `Z8MODPT1`，4 字节大端的头长度，头 JSON，zlib 压缩的记录流。头 JSON 的键按字典序排列，键之间用 `,` 分隔，键和值之间用 `:`，没有空格。头里不含记录列表，另有一个 `record_count`。实际文件的头部 415 字节，内容如下。

| 键 | 值 | 用户侧是否校验 |
| --- | --- | --- |
| `schema` | `z8-modfusion-patch/v1` | 是，`patch.schema` |
| `firmware_version` | `05.01.p1` | 是，等于清单的 `firmware_version`，`patch.version` |
| `build_id` | `0x97D1176C`，基础合成 MAIN 的 Build ID | 是，等于清单的 `base_build_id`，`patch.build_id` |
| `stock_main` | 大小 81807709，SHA-256 `2b43a31c…` | 是，等于清单的 `stock_main`，`patch.stock_main` |
| `target_main` | 大小 81856277，SHA-256 `6a49ac51…` | 是，等于清单的 `base_main`，`patch.target_main` |
| `record_count` | 495667 | 是，必须是非负整数，并且等于流内的记录数 |
| `stock_leak_check` | `min_match` 16，`leak_segments` 0，`leak_bytes` 0，`data_bytes` 2309903 | 否。用户侧没有原厂 MAIN 的索引，这项是开发侧的生成记录 |

### 3.2 记录编码

记录按 `dst` 升序排列。每条记录的 `dst` 用相对前一条记录终点的增量表示，第一条记录的增量相对 0。这个编码让乱序和重叠在二进制流里无法表达。

| 记录类型 | tag | 字段顺序 | 含义 |
| --- | --- | --- | --- |
| copy | 1 | varuint 长度，varuint `dst` 增量，varuint `src` | 从原厂 MAIN 的 `src` 复制 `长度` 个字节到 `dst`。`src` 是绝对偏移 |
| data | 0 | varuint 长度，varuint `dst` 增量，原始字节 | 把携带的字节写到 `dst` |

varuint 是小端的 7 位分组编码，每个字节的最高位表示后面还有字节。解码时每读一个续位字节就把移位量加 7，移位量超过 63 就抛 `PatchError`，所以一个 varuint 最多 10 字节。解码接受非规范编码，例如 `0x80 0x00` 表示 0。

实际文件的统计数字如下，由本组的独立解码器得出，没有调用 `release.py` 的解码函数。

| 项目 | 数值 |
| --- | --- |
| 记录总数 | 495667，与头部一致 |
| copy 记录 | 3122 条，共 95034 字节 |
| data 记录 | 492545 条，共 2309903 字节 |
| 记录长度 | 最小 1，最大 15636（追加区里的一条 copy 记录） |
| varuint 编码长度 | 1 字节 989887 个，2 字节 1623 个，3 字节 637 个，4 字节 2309 个，没有 5 字节及以上的 |
| 与前一条相邻的记录（增量为 0） | 3878 条 |
| 跨原厂区与追加区边界的记录 | 0 条 |
| 追加区 | 48568 字节，从 81807709 起，由 389 条记录无间隙覆盖到 81856277 |
| 记录流 | 解压后 3809850 字节，压缩后 1951318 字节，解压后流末位置等于流长 |

### 3.3 流式解析的越界防护

| 检查 | 位置 | 结果 |
| --- | --- | --- |
| 文件不足 12 字节 | `_parse_patch_raw` | `patch file too short` |
| 头长不大于 0，或头尾超出文件 | `_parse_patch_raw` | `patch header length out of range` |
| 解压输出超过 256 MB | `_parse_patch_raw` | 请求解压时上限设为 256 MB 加 1 字节。输出超限或还有未消费的输入就拒绝，之后才调用 `flush()`，`flush()` 后再比一次 |
| zlib 流不完整 | `_parse_patch_raw` | `patch payload truncated` |
| zlib 流之后还有字节 | `_parse_patch_raw` | `patch payload has trailing bytes` |
| varuint 读到流末 | `_decode_varuint` | `truncated varuint` |
| varuint 超过 10 字节 | `_decode_varuint` | `varuint overflow` |
| data 记录的长度超过流的剩余长度 | `_iter_record_stream` | 先比较再切片，`truncated data record` |
| 未知 tag | `_iter_record_stream` | `unknown record tag` |
| 记录长度不为正，`dst` 倒退，终点超过目标长度，跨边界，copy 源越界，追加区有间隙或未盖满，记录总数不符 | `apply_patch_stream` | `patch.apply`，逐项有文字 |

`dst`、`src`、长度都是 Python 的任意精度整数，`dst + length` 的比较不会溢出。2.2 节的 38 个补丁用例逐项命中了上表的检查。

### 3.4 生成侧的自检与确定性

`render_patch` 先核对原厂 MAIN 和目标 MAIN 的 SHA-256 与声明值一致。`diff_records` 把变更区和追加区拆成 data 与 copy 段，凡是在原厂 MAIN 里能找到的 16 字节窗口都改成 copy 指令。生成后 `stock_leak_stats` 对 data 记录再做一次独立测量，有 16 字节以上的原厂子串就抛 `PatchError`。最后 `_apply_records` 把记录应用一遍，结果必须与目标 MAIN 逐字节相同。

`serialize_patch` 的输出是确定的。本组验证了两点：`serialize_patch(parse_patch(文件))` 与原文件逐字节相同；对非规范的 varuint 输入，往返会把它规范化，这是无害的差异。

`apply_patch`（字典路径）和 `apply_patch_stream`（流式路径）拒绝同一组非法记录，本组确认两条路径对真实补丁的结果相同。用户侧只使用流式路径。字典路径在仓库里只有 `parse_patch`、测试和开发侧使用。

### 3.5 独立复现

本组用自己的解码器和应用逻辑处理补丁文件。得到的 MAIN 的 SHA-256 是 `6a49ac51…`，与清单的 `base_main` 相同，与 `build/verify-0xF9CAEA98/aio-base/main.main` 逐字节相同。在这个结果上按 `pcnnp.py` 和 `qdata.py` 的表叠加默认组合的 7 个模型文件，用 4.1 节的公式重算 Build ID，得到 0xF9CAEA98，MAIN 的 SHA-256 是 `8bfb5523…`，与 `build/aio/main.main` 逐字节相同。


## 4. 身份字段与 Build ID 对照表

### 4.1 公式与常量

`identity.py` 的 `compute_build_id` 这样计算：把 MAIN 在文件偏移 `0x9E060`（虚拟地址 `0x401FE060`）的 4 个字节当作零，对其余字节不变地取整个镜像的 SHA-256，把摘要的前 4 个字节按小端读成 32 位整数，再与 `0x01000000` 按位或。`stamp_identity` 把结果写回 `0x9E060`。`compute_build_id` 不修改输入。

用户侧 `verify_main_identity` 读取六处身份位点，全部是只读校验，结果见 `docs/review/audit-evidence/registry.e.tsv`。

| 位点 | 文件偏移 | 合成 MAIN 里的内容 | 校验方式 |
| --- | --- | --- | --- |
| Build ID | `0x9E060` | 4 字节小端 | 存储值等于公式重算值，并且等于组合表项 |
| 公共版本指令 | `0xEB29FC` | `08 a6 86 52 c8 05 a6 72 29 06 80 52` | 等于 `pub_ver_words("05.01")`，解码为 `05`、`.0`、`1` |
| 运行时身份串 | `0x14EAA90` | `05.01.p1` 加 NUL，9 字节 | 等于版本串 |
| 尾身份串 | `0x4E04954` | `05.01.p1` 加 NUL，9 字节 | 等于版本串 |
| 末尾横幅 | MAIN 最后 13 字节 | `Ver.05.01.p1` 加 NUL | 等于 `Ver.` 加版本串加 NUL |
| CRC16 邻域 | `0xEB29D0` | `d2ffff17` | 等于常量。原厂、三版底座和全部合成产物在这里都是 `d2ffff17` |

`pub_ver_words` 把公共版本的前 5 个字符编成三条指令：`movz w8, #LE16(c0,c1)`，`movk w8, #LE16(c2,c3), lsl #16`，`movz w9, #c4`。本组用独立解码从合成 MAIN 的 12 个字节还原出 `05`、`.0`、`1`。

`module_name("05.01.p1")` 返回 `eg2070_0501p1.bi`，正好 16 字节，没有 NUL 填充。封包时它写进包容器 body 的第 112 到 127 字节。

### 4.2 对照表

本组收集了主检出和工作区里能找到的全部 MAIN 产物，对每个产物做三件事：读出存储的 Build ID，用 4.1 节的公式独立重算，从字节里识别模型组合。底座版本按差异字节数判定：先把七个模型载荷区和身份位点屏蔽，再数合成 MAIN 与三版底座的差异字节数，同版底座约 10.2 万字节，异版底座 71 万到 90 万字节。完整表格在 `docs/review/audit-evidence/build-id-table.e.tsv`。

| Build ID | 产物 | 底座（按字节判定） | 模型组合 | 重算 | 当前组合表 |
| --- | --- | --- | --- | --- | --- |
| 0xB5D0BEF5 | `base-r32/main.main`，主检出与工作区逐字节相同 | 上游 r32 底座，身份 `04.17.p0` | 底座，不含模型 | 一致 | 不适用 |
| 0xB99C5FF2 | `base-r31/main.main`，与 `MAIN_vanilla31.bi` 相同 | r31 底座，身份 `04.16.p0` | 底座 | 一致 | 不适用 |
| 0x03492697 | `base-r17/main.main` | r17 底座，身份 `04.06.p0` | 底座 | 一致 | 不适用 |
| 0x97D1176C | `build/verify-0xF9CAEA98/aio-base/main.main` | r32 | 七类全部 stock | 一致 | 一致。等于 `manifest.base_build_id`，MAIN 哈希等于 `manifest.base_main` |
| 0xF9CAEA98 | `build/aio/main.main` | r32 | 默认组合 | 一致 | 一致。等于 `manifest.build_id` |
| 0xE98B886E | 本组用 744:v3 选择生成的包 | r32 | 默认组合把 744 改成 v3 | 一致 | 一致 |
| 0x81EF5A99 | `archive-0x81EF5A99/main.main`，同目录的包与 `release-verify` 包相同 | r32 | 五类主体识别模型 opt、opt、v4、cal、opt，两类自动模式模型为 stock | 一致 | 一致 |
| 0x3F36A3C0 | `archive-0x3F36A3C0` 的包。目录里没有 `main.main`，MAIN 从包里提取 | r31 | 与上一行相同 | 一致 | 表里同组合是 0x81EF5A99。底座不同，Build ID 不同 |
| 0x35236C7C | `archive-0x35236C7C/main.main` | r31 | opt、opt、v3_cal、cal、opt，自动模式为 stock | 一致 | 表里同组合是 0xD73D0D55 |
| 0xCB2B4F19 | 主检出 `build/aio/main.main` | r31 | 默认组合 | 一致 | 表里同组合是 0xF9CAEA98 |
| 0x7F71DFF6 | `aio-0406p1-backup-20261212/main.main` | r17 | opt、opt、v3_cal、cal、opt，自动模式为 stock | 一致 | 不同底座 |
| 0xBD0FEC37 | `aio-p0-backup-20261211` 的包与 MAIN | r17 | 七类全部 stock，固件版本 04.06.p0 | 一致 | 不同底座 |
| 0xB1BB1860 | `aio-frozen-50dd1db` 的包与 MAIN | r17 | 七类全部 stock | 一致 | 不同底座 |
| 0xC584B79F，0xA764D2CD | 两个 `fallback-0501p0` 回退包 | MAIN 长度 81807709 | 不适用 | 一致 | 不适用 |
| 0x6BBE681E | 没有找到产物 | 文档记载为 r31 底座、2026-12-14 的 extbank 冻结版 | | 未重算 | |
| 0x1F84ADA1 | 没有找到产物 | 文档记载为 r31 底座、2026-12-13 完成真机验证的版本 | | 未重算 | |
| 0xD5E590E5 | 只出现在主检出 `z8-modfusion-kit-v1.0.0/release-manifest.json` | | | 未重算 | |

19 个带 `0x01000000` 位的 MAIN，存储值与重算值全部一致。三份没有盖 Build ID 的 MAIN（`MAIN.bi`、`MAIN_0448p0.bi`、`MAIN_0447n1.bi`）的这个字段是 0，公式重算的值与字段不同属正常。

主检出 `z8-modfusion-kit-v1.1.0/release-manifest.json` 是 v3 清单，Build ID 0x35236C7C，`device_verified` 为 `true`。它是 r31 底座时期的套件，与当前发布无关。

### 4.3 清单、组合表与产物的指向

本组逐项比较了当前发布里的六处指向，全部一致。

| 项目 | 值 | 与之比较的对象 | 结果 |
| --- | --- | --- | --- |
| `manifest.build_id` | 0xF9CAEA98 | 组合表默认项的 `build_id` | 相同 |
| `manifest.base_build_id` | 0x97D1176C | 组合表顶层 `base_build_id`，补丁头部 `build_id`，全 stock 项的 `build_id` | 相同 |
| `manifest.target_main` | `8bfb5523…` | 组合表默认项的 `target_main_sha256`，`build/aio/main.main` | 相同 |
| `manifest.output` | `1abff5b6…`，99099685 字节 | 组合表默认项的 `output_sha256` 与 `output_size`，`build/aio/Z_8_AIO_0501p1.bin` | 相同 |
| `manifest.combinations.default` | 默认组合键 | 组合表顶层 `default_combination` | 相同 |
| `manifest.base_main` | `6a49ac51…` | 全 stock 项的 `target_main_sha256`，基础合成产物 | 相同 |

组合表 1920 项的 `build_id`、`target_main_sha256`、`output_sha256` 三列各自没有重复值。`manifest.combinations.count` 等于 1920。

这些一致性靠开发侧的测试文件里的冻结常量保证。用户侧工具运行时不做这些比较，见 AUDIT-E-03。


## 5. base.py 与 fixtures.py

### 5.1 `fixtures.py`

`ensure_stock_main` 的流程是：`stock_main.bi` 存在且哈希正确就返回。否则调用 `ensure_key`，`.dec` 不存在时调用 `decrypt_firmware.py` 解密，然后从 `.dec` 的固定偏移切出 MAIN，核对哈希。哈希不符时删除 `stock_main.bi` 并抛 `RuntimeError`。

`MAIN_OFF = 0x8E0F4` 的核对结果如下，证据是本机 `z8-qemu/.local/firmware/Z_8_0311.dec`。

| 项目 | 实测 |
| --- | --- |
| 解密文件布局 | 0x20 字节明文头，之后是解密后的 body，模块表在 body 偏移 0x20 |
| 模块 2 | 名字 `eg2070_0311b0.bi`，off 为 0x8E0D4（相对 body），长度 81807711，CRC16 正确 |
| 文件偏移 | 0x8E0D4 加 0x20 等于 0x8E0F4，与常量相同 |
| 切片哈希 | `dec[0x8E0F4 : 0x8E0F4+81807709]` 的 SHA-256 是 `2b43a31c…`，与 `EXPECTED_STOCK_MAIN_SHA` 相同 |
| 模块尾部 | MAIN 之后 2 字节是模块的 CRC16 |

代码注释里的「载荷起于 off+0x20」指的就是这个 0x20 字节明文头。切片不解析模块表，正确性由随后的哈希比对决定。

`ensure_key` 的流程是：`key.json` 存在就返回。否则建 `key-firmware/` 目录，给四个机型的原厂包建符号链接，调用 `extract_key.py`。

实验在进程内把模块常量指向沙箱目录，解密和密钥提取调用的是真实工具。日志在 `docs/review/audit-evidence/fixtures-base.e.log`。

| 场景 | 结果 |
| --- | --- |
| F1 `stock_main.bi` 正确，`.dec` 不存在 | 立即返回，没有调用任何工具。两次调用结果相同 |
| F2 `stock_main.bi` 内容错误，`.dec` 有效 | 重新切出 MAIN，哈希正确 |
| F3 `stock_main.bi` 内容错误，`.dec` 被截断到 60 MB | 第 1 次抛 `stock MAIN hash mismatch`，`stock_main.bi` 被删除，`.dec` 保留。第 2 次、第 3 次结果相同 |
| F4 两者都不存在，`key.json` 有效 | 真实解密 0.8 秒。新 `.dec` 与已有 `.dec` 逐字节相同。MAIN 哈希正确 |
| F5 `.dec` 路径是一个目录 | `decrypt_firmware.py` 拒绝覆盖已有路径，退出码 2，`run_tool` 转成 `RuntimeError` |
| F6 `.dec` 是悬空符号链接，目标在沙箱的另一个目录 | 解密成功。文件出现在符号链接的目标位置，不在 `inputs/` 里 |
| F7 `key.json` 内容损坏，`.dec` 有效 | `ensure_key` 不校验内容，直接返回。流程不需要解密，所以成功 |
| F7b `key.json` 内容损坏，`.dec` 缺失 | 解密工具退出码 3，`RuntimeError`。损坏的 `key.json` 不会被删除 |
| F8 `key.json` 缺失，`key-firmware/Z_8_0311.bin` 是悬空符号链接 | 第 1 次和第 2 次都抛未捕获的 `FileExistsError` |
| F9 `key.json` 缺失，四个原厂包齐全 | 真实提取 2.3 秒。三张密钥表与已有 `key.json` 相同，只有 `generated_at` 不同 |
| F10 `key.json` 缺失，固件目录缺 `Z_50_0260.bin` | 第 1 次静默建出悬空符号链接，提取失败，`RuntimeError`。第 2 次抛 `FileExistsError` |

这些结果指向 AUDIT-E-05。

本工作区 `build/inputs/` 下的 `stock_main.bi`、`Z_8_0311.dec`、`key.json` 和目录 `key-firmware/` 都是指向主检出的有效符号链接。本组用只读方式确认了 `STOCK_DEC.is_file()`、`STOCK_MAIN.is_file()` 都为真，`stock_main.bi` 的哈希正确，所以当前走快路径。`open(STOCK_MAIN, "wb")` 和 `decrypt_firmware.py --out STOCK_DEC` 两个写入点会跟随符号链接，只在哈希不符或 `.dec` 缺失的分支里到达。本组没有在本工作区触发这两个分支，因为它们会写入主检出。`STOCK_MAIN.unlink()` 删除的是工作区里的链接本身。

### 5.2 `base.py`

`reproduce_base` 的流程是：输出目录里 `main.main` 和 `Z_8_0417.bin` 都在且哈希正确就返回。只有其中一个或哈希不符，抛 `RuntimeError` 并要求手动删除目录。两者都不在时，先检查两个 clang 和字体文件存在，再调用上游 `build.py`，保存 `build.log`，最后核对两个哈希。

三个常量与产物一致：`build/base-r32/main.main` 的 SHA-256 是 `4fea9a02…`，用 4.1 节公式重算的 Build ID 是 0xB5D0BEF5，与 `BASE_BUILD_ID` 相同。

实验结果如下。构建器本身用桩函数替换，只检查 `reproduce_base` 自己的逻辑。

| 场景 | 结果 |
| --- | --- |
| B1 两个产物哈希正确 | 返回 `BaseResult`，没有调用构建器 |
| B2 `main.main` 内容错误 | `stale base artifacts ... (hash mismatch); remove the dir and retry`。文件保留 |
| B3 只有 `main.main` | `incomplete base artifacts ...; remove the dir and retry` |
| B4 输出目录存在但是空的 | 同上。空目录也要先删除 |
| B5 工具链缺失 | `FileNotFoundError: missing required core clang-18`。输出目录没有被创建 |
| B6 工具链齐全，字体文件不存在，环境变量未设 | `FileNotFoundError: missing required base build font`，文字带路径 |
| B7 环境变量 `Z8AIO_BASE_FONT` 指向存在的文件，构建器返回 1 | 输出目录和 `build.log` 保留，`fenestra from-stock build failed (1); see .../build.log`。再次调用报 `incomplete base artifacts` |
| B8 构建器返回 0 但没有产出 | `expected outputs missing` |
| B9 构建器有产出但哈希不符 | `base hash mismatch`，文字列出实际值和期望值。产物保留 |

缺失工具的检查发生在创建目录和启动子进程之前。构建失败、产出缺失、哈希不符三种情况都保留现场，不会静默重建。

字体没有按哈希固定。`DEFAULT_FONT` 是 `/mnt/c/Windows/Fonts/msyh.ttc`，可以用参数或环境变量 `Z8AIO_BASE_FONT` 覆盖。检查只有 `is_file()` 一项。上游 `build.py` 用这个字体生成中文字形位图并写进 MAIN，`build/base-r32/build.log` 第 97 行到第 100 行记录了拟合过程，回执里的 `source_font` 是 `msyh.ttc`。本机这个文件是 19704352 字节，SHA-256 是 `d79c55e6…`，修改时间是 2025-08-28。Windows 更新可能更换这个文件，那时底座字节会变，`reproduce_base` 会在最后的哈希核对处失败，错误文字不会提到字体。这是 AUDIT-E-07。

### 5.3 小结

这两个模块是开发侧代码，不随套件分发。它们出错时不会产出错误固件：`ensure_stock_main` 和 `reproduce_base` 都以哈希为最终判据。问题集中在损坏缓存不能自愈，以及符号链接处理不完整。


## 6. 发布套件 build_kit

### 6.1 套件内容

`build_kit` 组装出的套件有 42 个文件，加一份 `SHA256SUMS.txt`。

| 类别 | 文件 |
| --- | --- |
| 入口 | `scripts/release_firmware.py` |
| 自有代码 | `src/z8aio/` 下的 `__init__.py`、`identity.py`、`envelope.py`、`writeset.py`、`pcnnp.py`、`qdata.py`、`models.py`、`release.py`，共 8 个 |
| vendor 代码 | `refs/z8-card-wav/` 下的 `LICENSE`、`NOTICE.md`、`resources/input.json`、`source-manifest.json`，以及 `z8cardwav/` 下的 `__init__.py`、`builder.py`、`envelope.py`、`stack.py`、`LICENSE`、`NOTICE`、`source-provenance.json`，共 11 个 |
| 清单与组合表 | `release-manifest.json`，`model-combinations.json` |
| 文档与许可 | `LICENSE`，`docs/release-user-guide.md`，`README.txt`，`inputs/README.txt` |
| 补丁 | `inputs/Z_8_AIO_0501p1.patch`，1951745 字节，哈希与清单核对 |
| 模型 | `refs/expeed7-models/optimized_models/ipu/` 下 9 个，`neupro_s/` 下 6 个 |

套件里没有原厂包、解密包、`key.json`、`stock_main.bi`、字体、存储卡文件、可执行文件和 Python 缓存。开发侧模块 `base.py`、`fixtures.py`、`compose.py` 等不在套件里。补丁的 data 记录不含 16 字节以上的原厂子串，这一点由主审计组独立扫描确认。

`KIT_SRC_MODULES` 的 8 个文件在运行时都会被导入，其中 `writeset.py` 只提供数据结构。套件里没有多余的模块。

### 6.2 `verify_cardwav_vendor`

这个函数读取上游的 `source-manifest.json`，对 `KIT_CARDWAV_FILES` 里的 10 个文件逐个比对 SHA-256，缺文件或哈希不符都抛 `ReleaseError`。清单文件自身不在清单里。上游清单有 35 个文件条目，套件只取其中 11 个。

### 6.3 `_kit_readme`

README 的 Build ID 和真机验证文字都取自清单。`device_verified` 为 `false` 时，文字是「尚未完成真机验证」，与当前清单一致。README 列出的两条命令、两个输入文件名、两个输出文件名、FENESTRA 目录的做法都与套件内容和工具行为一致。

README 的 Build ID 行直接打印 `manifest.build_id`。实验 K10 把它改成 0x00000001 后，套件照常组装，README 显示错误的 Build ID，套件里的工具构建返回 0。

### 6.4 实验结果

日志在 `docs/review/audit-evidence/buildkit.e.log`。K6 到 K10 用一个伪仓库：脚本、源码、清单、文档、补丁用符号链接指向真实仓库，只替换要改动的部分。

| 场景 | 结果 |
| --- | --- |
| K1 同一份源码连续组装两次 | `SHA256SUMS.txt` 与 `README.txt` 逐字节相同 |
| K2 输出目录非空 | `kit output directory not empty`。目录内容保留 |
| K3 输出目录事先存在且为空，补丁源缺失 | `patch source not found`。目录里留下 10 个条目，没有补丁，没有 `SHA256SUMS.txt` |
| K4 输出目录不存在，补丁源缺失 | 同样的错误。目录被删除 |
| K5 补丁源哈希与清单不符 | `patch hash mismatch`。目录被删除 |
| K6 伪仓库不改动 | 组装成功，套件构建返回 0 |
| K7 来源目录里的 `PCNNP744_V4.BIN` 被改动 1 字节 | 组装成功。套件里这个文件的哈希与表里的期望值不同。套件构建返回 1，失败项是 `models.apply` |
| K8 vendor 文件 `z8cardwav/stack.py` 被改动 1 字节 | `vendor file diverges from upstream source-manifest.json`。目录被删除 |
| K9 vendor 文件被改动，同时把 `source-manifest.json` 里对应的哈希改掉 | 组装成功，套件里是被改动的文件，套件构建返回 0 |
| K10 清单的 `build_id` 与组合表不一致 | 组装成功。README 显示错误的 Build ID。套件构建返回 0 |

K3 和 K7 指向 AUDIT-E-06。K9 说明 vendor 校验的依据是上游清单文件，清单文件自身没有更高一层的固定值，信任的起点是子模块的提交。

### 6.5 `SHA256SUMS.txt`

清单覆盖套件里的全部 42 个文件，本组逐行核对通过。`release_firmware.py` 运行时不读取它。用户指南要求用户在下载后用它核对文件。


## 7. GUI 调用接口契约

本节只核对 `controller.py` 调用 `release.run_build` 的接口，界面行为由 F 组负责。

### 7.1 调用方式

`App.generate` 先检查 out 目录。目录存在时弹窗确认，然后调用 `controller.delete_out` 删除整个目录。随后在 `QThread` 里调用 `controller.generate`，后者调用 `run_build`，参数如下。

| 参数 | 取值 | 说明 |
| --- | --- | --- |
| `stock` | 用户选择的原厂包路径 | `controller.check_input` 已预先核对大小和 SHA-256 |
| `patch` | `resources.patch` | 数据目录里的补丁 |
| `output_dir` | exe 旁边的 `out` | 调用前已删除 |
| `manifest` | `resources.manifest.path` | `load_resources` 已用 `load_manifest` 加载 |
| `on_step` | 把 `(index, total, key)` 转成中文标签的回调 | 只用 `key`，不用 `index` 和 `total` |
| `model_selection` | 界面上当前的选择，类型是字典或 `None` | `controller.generate` 先用它调用 `normalize_selection`，只捕获 `ValueError` |
| `models_dir` | `resources.models_dir` | 平铺目录，15 个模型文件都在同一层 |
| `combinations_path` | `resources.combinations_path` | 数据目录里的组合表 |
| `force` | 不传，取默认值 `False` | GUI 不走覆盖已有文件的路径 |

`run_build` 返回整数退出码，没有其它返回值。`controller.generate` 的映射是：返回 1 时结果为 `FAIL`，原因取报告里第一条 `FAIL` 的编号，经 `_FAILURE_REASONS` 转成中文。返回 0 时读取 `verification.json`，要求 `output.sha256` 等于期望值且 `result` 等于 `PASS`，否则结果为 `FAIL`。返回其它值时结果为 `ERROR`，文字是「输出目录不可用或清单无法读取，请把程序放到可写位置后重试」。

期望哈希由 `_expected_output_sha256` 给出。它先按选择算出组合键，查组合表。查不到时回落到 `manifest.output.sha256`。

### 7.2 异常传递

`_Worker.run` 捕获 `Exception` 的子类，包装成 `_Failed` 对象送回主线程，界面显示「生成过程中出错」对话框。`run_build` 里没有被转换成 `ReleaseError` 的异常走这条路，输出目录里不会有 `verification.json`。本组找到的这类路径是 `normalize_selection` 对列表类型的变体抛 `TypeError`（AUDIT-E-02）。数据目录损坏导致的导入错误也走这条路。`load_resources` 在启动时只检查文件是否存在，不核对内容，内容校验由 `run_build` 完成。

### 7.3 取消

`run_build` 没有取消参数，也不检查任何中断标志。关闭窗口时 `app.py` 对工作线程调用 `wait(5000)`，最多等 5 秒。本组没有验证线程超时后的行为，这一项交给 F 组。

### 7.4 契约上的四个注意点

第一，GUI 不传 `force`，契约成立的前提是 GUI 先删除 out 目录。`app.py` 第 841 行到第 877 行做了这件事，并且拒绝原厂包位于 out 目录内的情形。

第二，`on_step` 的第 7 步在 `output.ondisk` 检查和报告写入之前发出。这两个步骤失败时，界面进度已经走完。

第三，复用路径的第 6 步发出的键是 `repack`，但那条路径没有重封。GUI 路径不会复用，命令行只有文字输出。

第四，`_FAILURE_REASONS` 与前缀表覆盖了 `release.py` 里全部 44 个字面量检查项编号，以及由变量拼出的 `patch.stock_main` 和 `patch.target_main`，没有遗漏的编号，也没有多余的键。本组用脚本逐个比对。


## 8. 失败时的用户可见结果

### 8.1 失败类别与用户看到的结果

| 失败类别 | stderr 上的文字 | 退出码 | `verification.json` | 输出目录 |
| --- | --- | --- | --- | --- |
| 用法错误 | argparse 的用法说明 | 2 | 没有 | 不变 |
| 清单缺失、损坏、缺字段、schema 不符 | `ERROR: <路径与原因>` | 2 | 没有 | 不变 |
| 输入文件不存在 | 一行 `note: input not found at ...; put it there or pass --patch`，随后 `ERROR: release check failed: input.<名>.exists` | 1 | `result` 为 `FAIL` | 不变 |
| 任一校验项失败 | `ERROR: release check failed: <检查项编号>` | 1 | `result` 为 `FAIL`，`checks` 里有对应的 `FAIL` 条目，`output` 为 `null` | 没有升级包。已有的旧文件原样保留 |
| 输出目录无法创建 | `ERROR: cannot create output directory <路径>: <系统错误>` | 2 | 没有 | 不变 |
| 升级包写盘失败，报告可写 | `ERROR: release check failed: cannot write temporary file <路径>: <系统错误>`，或 `cannot replace <路径>: <系统错误>` | 1 | `FAIL`，条目是 `output.write`，详情是 `atomic write of <路径> failed: ...` | 没有新文件。临时文件已删除 |
| 写盘后的盘上复核失败 | 标准输出 `output NOT written or removed: <路径> (see verification.json)`，stderr `ERROR: verification failed, see verification.json` | 1 | `FAIL`，条目是 `output.ondisk` | 升级包被工具删除 |
| 升级包写盘失败，报告也不可写 | 先是上一行的文字，再是 `ERROR: cannot write verification report: <原因>` | 2 | 没有，或保留上一次的报告 | 没有新文件 |
| 报告写盘失败，升级包已写出或已复用 | `ERROR: cannot write verification report: <原因>` | 2 | 没有 | 升级包在 |
| 进程被硬杀 | 没有 | 由信号决定 | 没有 | 残留一个 `.Z_8_AIO_0501p1.bin.<随机串>.tmp` |
| 未捕获异常 | Python 回溯 | 1 | 没有 | 不变 |

失败报告的条目有检查项编号和两侧的值。多数失败在 stderr 上打印的是检查项编号，写盘失败打印的是系统错误的文字。中文原因由 GUI 的 `_FAILURE_REASONS` 表提供，命令行用户看到的是英文编号。

### 8.2 三个专项问题

有没有「校验失败但显示成功」的路径：没有。`result` 由 `log.passed` 决定，任何一条 `FAIL` 都使它为 `FAIL`。返回 0 的条件是 `result` 为 `PASS` 并且输出文件的盘上哈希等于期望值。唯一的例外是清单的 `output.filename` 与报告文件名相同时（AUDIT-E-04），这时所有校验都通过，升级包随后被报告覆盖，工具不知道。

有没有「进度到 100% 但任务失败」的路径：有两条。第 7 步的进度在盘上复核和报告写入之前发出，这两步失败时进度已显示 7/7。命令行文字 `[7/7] readback verification: PASS` 同样打印在这两步之前，之后仍可能打印 `output NOT written or removed`。这是顺序问题，不影响结果，记为 AUDIT-E-12。

有没有「异常退出后留下不完整文件」的路径：只有进程被硬杀这一种。其它写入失败都由 `finally` 删除临时文件，临时文件名带随机串和 `.tmp` 后缀，不会与升级包同名。硬杀留下的临时文件不会被下一次运行清理，记为 AUDIT-E-10。

### 8.3 输出文件权限

升级包和报告的权限是 `0600`，来自 `tempfile.NamedTemporaryFile` 的默认权限，`os.replace` 保留了它。工具不按 umask 设置权限。在 Linux 和 WSL 上，其它用户读不到这两个文件。Windows 不使用这种权限位。记为 AUDIT-E-11。


## 9. 对 D 组两项发现的独立判断

### 9.1 AUDIT-D-01：`build_release_patch.py` 第 263 行的缺省值

D 组的发现属实。本组补充了三点证据。

第一，两处规则的原文。`scripts/build_release_patch.py` 第 263 行是 `"device_verified": raw_manifest.get("device_verified", True)`。`release.load_manifest` 对缺这个字段的清单抛 `ManifestError`，错误文字是 `missing required field 'device_verified'`，代码注释写明「缺失、字符串、数字或 null 一律拒绝，避免把『未验证』静默当成已验证」。生成侧缺省为已验证，加载侧拒绝缺字段，两处方向相反。

第二，引入时间和可触发的输入。git 历史显示这一行来自提交 `3d6dd44`（2026-12-14）。提交 `117f691` 和 `bc62904` 的清单是 v1 和 v2，没有 `device_verified` 字段。`a794c7b`（2026-12-13）把清单升到 v3 并加入这个字段。把 v1 或 v2 的清单作为 `--manifest` 传给这个脚本，生成的 v4 清单就会带 `device_verified: true`。

第三，后果的传播路径。`_kit_readme` 按这个字段生成套件 README 的验证状态文字。字段为 `true` 时，README 写「本版本 05.01.p1 已通过真机验证」。GUI 的 `device_verified_status` 也读这个字段。固件字节、补丁、组合表和全部哈希不受影响。

本组的严重程度判断是 P2，与 D 组一致。理由有四条。默认值的方向错了，与加载器的策略相反，这是发布流程里的功能错误。后果是在用户可见的材料里做出没有证据的真机验证声明，这比文档措辞问题重。触发需要旧格式的清单，当前被跟踪的清单是 v4 且字段为 `false`，所以不是 P1。固件内容不受影响，也支持不到 P1。

同一函数还有一处相关的问题：输入清单没有经过 `load_manifest` 校验，末尾直接读取四个键。这是 AUDIT-E-08。

本组没有实际运行这个脚本，它需要分钟级的构建。判断基于代码和 git 历史。

### 9.2 AUDIT-D-08：`run_verify` 的反查字典

D 组的发现属实。`release.py` 第 1437 行是 `by_output_sha = {c.output_sha256: c for c in combos.values()}`，没有检查值是否唯一。

本组用三种改动的组合表验证了后果。

| 组合表的改动 | verify 结果 |
| --- | --- |
| 744:v3 条目的 `output_sha256` 改成默认包的哈希，该条目排在默认条目之前 | 返回 0。反查选中默认条目，结果正确 |
| 同上，把 744:v3 条目移到末尾 | 返回 1，`container.eg_matches_main`。反查选中了 744:v3 条目，读回的 EG 与 744:v3 的 MAIN 不符，被拦下 |
| 追加一项键为 `700:opt` 的条目，值照抄默认项，排在末尾 | 返回 0。报告里的 `combination_key` 是 `700:opt`，与包的实际内容不符 |

第三种情况是这个问题最坏的合理结果：verify 通过，报告写错了组合。包的内容仍然经过完整的读回校验，不会让错误的固件通过。

本组另外核对了当前组合表：1920 项的 `output_sha256` 没有重复值。所以要触发这个问题，组合表和清单必须同时被改动。

本组的严重程度判断是 P3。理由是触发条件苛刻，并且不影响刷机安全。这个问题与键解析的未捕获异常同属一个函数，并入 AUDIT-E-01。


## 10. 问题条目

本组共 12 条问题：P3 八条，P4 四条，没有 P0、P1、P2。提交栏里注明「基准之前」的，表示代码来自基准提交 `0e6bec1d` 之前。

### AUDIT-E-01

- 严重程度：P3
- 所属模块：release（`run_verify` 的反查与组合键解析，`load_combinations`）
- 受影响文件：`src/z8aio/release.py` 第 1111 行、第 1437 行、第 1497 行，`load_combinations` 函数
- 受影响提交：`82b626b3`（2026-12-14）
- 涉及固件版本及 Build ID：05.01.p1，任意组合
- 涉及固件地址：无
- 问题描述：`run_verify` 用 `{c.output_sha256: c}` 建反查字典，不检查值是否唯一，后出现的条目覆盖先出现的。`_selection_from_combination_key` 对不含冒号的键抛 `ValueError`，调用处没有捕获。`load_combinations` 不校验键的格式。
- 独立核验过程：组 d 的 25 个用例，见 `exp-e.d-combos.log`。另核对了当前组合表三列哈希没有重复值。
- 实际代码或机器指令证据：`d_add_extra_badkey_valueerror` 的回溯是 `ValueError: not enough values to unpack (expected 2, got 1)`，位置 `release.py:1111`，退出码 1，没有报告。`d_add_partial_key_verify` 返回 0，报告的 `combination_key` 是 `700:opt`。`d_dup_output_sha_verify_rev` 返回 1，失败项 `container.eg_matches_main`。
- 根本原因：把组合表当作已经格式正确的数据，加载时不验证键，解析错误也没有转换成 `ReleaseError`。
- 触发条件：组合表和清单同时被改动。清单固定了组合表的哈希，只改组合表会在 `input.combinations.sha256` 失败。
- 实际影响：`verify` 以 Python 回溯退出并且没有报告，或者报告里的组合键与包不符。包内容仍经过完整的读回校验。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_run_verify_reverse_lookups_custom_combination` 只覆盖正常路径。
- 修复建议：`load_combinations` 对每个键检查 `combination_key(_selection_from_combination_key(key)) == key`。建反查字典时遇到重复的 `output_sha256` 记为 `input.combinations.entries` 失败。把 `_selection_from_combination_key` 的调用放进 `try`，`ValueError` 记为 `combinations.lookup` 失败。
- 修复后需要增加的测试：含重复 `output_sha256` 的表。键为 `garbage` 的表。键为 `700:opt` 的表。三种表都应当返回 1 并写出报告。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-02

- 严重程度：P4
- 所属模块：release（`run_build` 的模型选择校验），models
- 受影响文件：`src/z8aio/release.py` 第 1170 行，`src/z8aio/models.py` 第 29 行到第 33 行
- 受影响提交：`82b626b3`，`6b58867f`
- 涉及固件版本及 Build ID：不涉及固件
- 涉及固件地址：无
- 问题描述：`normalize_selection` 用 `variant not in CATEGORIES[key].variants` 判断变体，变体值是列表或字典这类不可哈希的对象时抛 `TypeError`。`run_build` 只捕获 `ValueError`。
- 独立核验过程：组 g 的 `g_value_list`，见 `exp-e.fg-models-selection.log`。
- 实际代码或机器指令证据：`TypeError: unhashable type: 'list'`，位置 `models.py:31`，退出码 1，没有报告。
- 根本原因：没有检查值的类型，异常类型也没有列全。
- 触发条件：`model_selection` 的值不是字符串。命令行不传选择，GUI 的选择值来自固定目录，当前没有入口能产生这种输入。
- 实际影响：接口缺少防护。出现时 GUI 显示「生成过程中出错」对话框，没有报告。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：本组没有逐个核对 `test_run_build_rejects_bad_model_selection_and_tampered_model_before_write` 的参数，未确认。
- 修复建议：`normalize_selection` 先检查 `isinstance(variant, str)`，不是就抛 `ValueError`。
- 修复后需要增加的测试：变体值是列表、字典、整数三种情况，都应返回 1 并写出报告。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-03

- 严重程度：P3
- 所属模块：release（清单与组合表的交叉核对），build_kit
- 受影响文件：`src/z8aio/release.py` 的 `load_manifest`、`load_combinations`、`run_build` 的标题行、`_kit_readme`
- 受影响提交：`82b626b3`，`3d6dd44`
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：清单的 `build_id`、`target_main`、`output` 的大小和哈希、`combinations.count`、`combinations.default` 六处，以及组合表顶层的 `base_build_id`、`base_main_sha256`、`default_combination`、`firmware_version` 四处，运行时都不与对方核对。用户侧流程实际使用的期望值只有补丁哈希、原厂包哈希、`base_build_id`、`base_main`、`stock_main`，以及组合表里被选中的那一项。
- 独立核验过程：组 c 的 `c_build_id_inconsistent` 等六例，组 d 的 `d_drop_half`、`d_top_fields_wrong`、`d_add_extra_valid`，组 6 的 K10。
- 实际代码或机器指令证据：把 `manifest.build_id` 改成 0x00000001 后，构建返回 0，标题行打印 `0x00000001`，报告的 `build_id` 是 0xF9CAEA98。把 `target_main.sha256` 和 `output.sha256` 改成全 0 后，构建返回 0。K10 里套件 README 的第 2 行显示 0x00000001。
- 根本原因：清单和组合表各自保存了一份相同的值，没有单一来源，也没有一致性检查。
- 触发条件：维护者改错或部分重新生成清单、组合表。开发侧测试文件用冻结常量固定了这些值，仓库内的错误会在测试阶段暴露。用户侧没有这层保护。
- 实际影响：用户看到的 Build ID 可以与实际固件不符。冗余的哈希字段失去意义。
- 是否可能影响刷机或设备安全：否。固件内容由参与校验的字段决定。
- 目前测试是否能够发现：开发侧能，`test_release_tool.py` 的冻结常量。用户侧工具不能。
- 修复建议：`run_build` 和 `run_verify` 在加载组合表后核对：`manifest.build_id` 等于默认项的 `build_id`，`manifest.output` 与 `manifest.target_main` 等于默认项，`manifest.combinations.count` 等于项数，`manifest.combinations.default` 等于表顶层的 `default_combination`，`manifest.base_build_id` 与 `manifest.base_main` 等于表顶层的两个字段。另一种做法是从清单里删掉冗余字段。
- 修复后需要增加的测试：六个清单字段和四个组合表顶层字段各改一处，构建都应返回 1。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-04

- 严重程度：P3
- 所属模块：release（输出路径检查）
- 受影响文件：`src/z8aio/release.py` 第 1233 行附近的 `protected` 元组，`_report_path`，`load_manifest` 的文件名检查
- 受影响提交：`18f2a5a8`（基准之前），`82b626b3`
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：输出路径的冲突检查只比较原厂包、补丁、清单三个路径。`output.filename` 与报告文件名 `verification.json` 相同时，升级包写出后被报告覆盖，工具返回 0。`output.filename` 与组合表文件名相同并带 `--force` 时，组合表被升级包覆盖。`load_manifest` 对文件名只拒绝含斜杠、反斜杠、`.`、`..` 和空串的值。
- 独立核验过程：组 c 的 `c_output_filename_is_report`、`c_output_filename_is_combos`，补充用例 `c_output_filename_is_combos_force`。
- 实际代码或机器指令证据：`c_output_filename_is_report` 返回 0，两行 `wrote .../verification.json`，目录里只有一个 6678 字节的 JSON 文件，报告的 `output.size` 是 99099685。`c_output_filename_is_combos_force` 返回 0，`model-combinations.json` 的哈希变成升级包的哈希 `1abff5b6…`。
- 根本原因：冲突检查的名单不完整，没有把报告文件名和组合表文件名算进去。
- 触发条件：清单的 `output.filename` 被改错。
- 实际影响：用户被告知成功，但没有升级包。GUI 会按报告显示「生成完成」。或者套件里的组合表被破坏，下一次构建失败。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_run_build_refuses_output_colliding_with_stock_even_with_force` 只覆盖原厂包。
- 修复建议：`load_manifest` 拒绝 `output.filename` 等于 `verification.json` 或等于 `combinations.filename`。`run_build` 把组合表路径加入冲突检查。
- 修复后需要增加的测试：`output.filename` 为 `verification.json` 和为组合表文件名两种清单，`load_manifest` 应抛 `ManifestError`。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-05

- 严重程度：P3
- 所属模块：fixtures（开发侧）
- 受影响文件：`src/z8aio/fixtures.py` 第 51 行到第 105 行
- 受影响提交：`7b54f7cf`（2026-12-08，基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：四个缺陷。第一，`.dec` 被截断或损坏时不会失效，之后每次调用都以 `stock MAIN hash mismatch` 失败。第二，`key-firmware/` 里有悬空符号链接时，`ensure_key` 每次抛未捕获的 `FileExistsError`。第三，`.dec` 是悬空符号链接时，解密结果写到符号链接的目标位置，不在 `inputs/` 里。第四，`key.json` 的内容不校验，`.dec` 已存在时仍然无条件调用 `ensure_key`。
- 独立核验过程：F1 到 F10 共 11 个场景，见 `fixtures-base.e.log`。解密和密钥提取调用真实工具。
- 实际代码或机器指令证据：F3 连续三次 `RuntimeError: stock MAIN hash mismatch`，60 MB 的 `.dec` 一直保留。F8 两次 `FileExistsError: [Errno 17] File exists`。F6 的文件出现在 `fx/F6/elsewhere/Z_8_0311.dec`。F10 第一次 `RuntimeError`，第二次 `FileExistsError`。F2 在 `.dec` 有效时仍然调用了 `extract_key.py`。
- 根本原因：缓存失效只处理了 `stock_main.bi` 一个文件。符号链接用 `exists()` 判断，悬空链接的 `exists()` 是 `False`。解密输出路径没有检查是否为符号链接。
- 触发条件：开发侧的缓存文件损坏，或者固件目录在某一刻缺少某个机型原厂包。
- 实际影响：开发侧构建持续失败，错误信息不指向缓存。本工作区 `build/inputs/` 下是指向主检出的符号链接，写入点会跟随链接，所以在哈希不符或 `.dec` 缺失的分支里会写进主检出。当前状态不走这些分支。
- 是否可能影响刷机或设备安全：否。这个模块不随套件分发，产出以哈希为最终判据。
- 目前测试是否能够发现：不能。`test_fixtures.py` 只有正常路径的幂等测试。
- 修复建议：MAIN 哈希不符时同时删除 `.dec`。用 `link.is_symlink() or link.exists()` 判断链接是否已存在，已存在的悬空链接先删除。解密前检查 `STOCK_DEC` 不是符号链接，或者先解析到真实路径。把 `ensure_key()` 移到 `if not STOCK_DEC.is_file():` 分支内。`ensure_key` 对 `key.json` 核对三张表的自检哈希。
- 修复后需要增加的测试：截断的 `.dec` 在第二次调用后恢复。悬空链接场景返回明确错误。`.dec` 已存在时不调用 `extract_key.py`。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-06

- 严重程度：P3
- 所属模块：build_kit（发布维护者侧）
- 受影响文件：`src/z8aio/release.py` 第 2208 行到第 2340 行的 `build_kit` 与 `_build_kit_inner`
- 受影响提交：`87359598`（基准之前，清理逻辑），`bc629049`（基准之前，补丁步骤），`6b58867f`（模型文件）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：三个缺陷。第一，输出目录事先存在时，失败后不清理，目录里留下没有补丁和 `SHA256SUMS.txt` 的半成品。第二，补丁是核心交付物，却在全部文件复制完之后才校验。第三，组装时不核对模型文件的哈希，也不调用 `assert_submodule_pin`。
- 独立核验过程：K1 到 K10 共 10 个场景，见 `buildkit.e.log`。
- 实际代码或机器指令证据：K3 失败后目录里有 `LICENSE`、`README.txt`、`docs`、`inputs`、`model-combinations.json`、`refs`、`release-manifest.json`、`scripts`、`src`。K7 组装成功，套件里 `PCNNP744_V4.BIN` 的哈希是 `0bfa0e71…`，表里的期望值是 `e8bdffbb…`，套件构建返回 1。
- 根本原因：`created = not out_dir.exists()` 只对本次创建的目录做清理。补丁校验在复制顺序的末尾。模型文件只核对了复制前后的哈希相同，没有核对与表里的值相同。
- 触发条件：维护者把输出目录指向一个已经存在的空目录，或者子模块检出了错误的提交，或者模型文件被改动。
- 实际影响：维护者拿到半成品套件目录，或者拿到模型文件错误的套件。后者要到用户侧构建时才在 `models.apply` 失败。
- 是否可能影响刷机或设备安全：否。用户侧构建会拦下错误的模型文件。
- 目前测试是否能够发现：不能。`test_kit_builder_rejects_wrong_patch` 用的是新建目录。
- 修复建议：把补丁源的存在性和哈希检查移到复制任何文件之前。失败时删除本次写入的全部文件，不论目录是否本次创建。对每个模型文件比对 `var.file_sha256`，并调用 `assert_submodule_pin()`。
- 修复后需要增加的测试：输出目录事先存在且补丁缺失时，失败后目录为空。模型文件被改动时组装失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-07

- 严重程度：P3
- 所属模块：base（底座构建的可复现性）
- 受影响文件：`src/z8aio/base.py` 的 `DEFAULT_FONT` 与字体检查。`fixtures.py` 在目标提交下没有字体相关代码。
- 受影响提交：`0a9f21ef`（2026-12-08，基准之前），`e19030bc`
- 涉及固件版本及 Build ID：底座 04.17.p0，0xB5D0BEF5
- 涉及固件地址：字体覆盖层在 0x401FEF00 附近，来自上游 `build.py` 的地址表
- 问题描述：底座构建的字体只检查文件存在，不检查哈希和大小。上游 `build.py` 用这个字体生成中文字形位图并写进 MAIN，字体的内容会影响底座的字节。
- 独立核验过程：读 `build/base-r32/build.log` 第 97 行到第 113 行，读上游 `build.py` 的 `--font` 处理，读本机字体文件的大小、哈希和修改时间。
- 实际代码或机器指令证据：`build.log` 第 97 行 `Building FontCJK-ZhUI + 04.17.p0 from msyh.ttc`，第 100 行记录了对 796 个共享汉字的拟合比例，回执里 `"source_font": "msyh.ttc"`。`base.py` 的检查只有 `path.is_file()`。本机 `/mnt/c/Windows/Fonts/msyh.ttc` 是 19704352 字节，SHA-256 `d79c55e6…`，修改时间 2025-08-28。
- 根本原因：可复现构建的输入清单里没有字体这一项。
- 触发条件：另一台机器上的 `msyh.ttc` 版本不同，或者 Windows 更新更换了这个文件。
- 实际影响：底座哈希不符，`reproduce_base` 抛 `base hash mismatch`，错误文字不指向字体。不会产出错误的底座，`BASE_MAIN_SHA` 是最终判据。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_base_constants_match_r32` 只检查字体文件名。
- 修复建议：在 `base.py` 里固定字体的 SHA-256 和大小，`reproduce_base` 的预检查里比对。把字体副本的来源和哈希写进 BASELINE.md。
- 修复后需要增加的测试：用哈希不符的文件作为字体，预检查应抛 `FileNotFoundError` 或 `RuntimeError`。
- 验证状态：部分验证。没有用另一个版本的字体实际重建底座。
- 结论置信度：中

### AUDIT-E-08

- 严重程度：P3
- 所属模块：build_release_patch（开发侧）
- 受影响文件：`scripts/build_release_patch.py` 第 197 行、第 253 行、第 263 行、第 269 行、第 295 行、第 296 行、第 298 行、第 301 行
- 受影响提交：`3d6dd44`（2026-12-14）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：脚本就地改写三个文件，顺序是补丁、组合表、清单，没有临时文件，清单在最后。构造 v4 清单时才读取输入清单的 `patch.source`、`output.role`、`output.source`、`references` 四个键。输入清单没有经过 `load_manifest` 校验，`load_manifest` 也不要求 `references`。缺键时在组合表已经改写之后崩溃，清单保持旧值。
- 独立核验过程：读代码确认写入顺序和取键位置。没有运行脚本。
- 实际代码或机器指令证据：第 197 行 `patch_out.write_bytes(patch_blob)`，第 253 行 `args.combinations.write_bytes(combos_bytes)`，第 298 行 `"references": raw_manifest["references"]`，第 301 行 `args.manifest.write_text(manifest_text, encoding="utf-8")`。组 c 的 `c_missing_references` 显示用户侧对缺这个字段的清单返回 0。
- 根本原因：输出没有先写临时文件再替换，输入清单的校验不完整。
- 触发条件：输入清单缺上述四个键之一，或者脚本在三个写入之间被中断。
- 实际影响：工作区处于不一致状态，组合表是新值，清单是旧值。开发侧的冻结常量测试会发现，需要手工用 git 还原。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：部分。冻结常量测试能发现不一致的产物，不能发现脚本本身的写入顺序问题。
- 修复建议：脚本开头用 `load_manifest` 加四个键的检查来校验输入清单。三个输出先写到临时文件，全部成功后再依次替换。
- 修复后需要增加的测试：缺 `references` 的输入清单应在任何文件被改写之前失败。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-E-09

- 严重程度：P3
- 所属模块：文档（用户指南与命令行工具的一致性）
- 受影响文件：`docs/release-user-guide.md` 第 245 行、第 267 行
- 受影响提交：`6b58867f`（第 245 行），`d7b84524`（第 267 行，基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：三处表述与工具行为不一致。第一，第 245 行写「自定义模型组合时可查阅 `model-combinations.json` 中对应组合的预期值」，命令行的 `build` 子命令没有模型选择参数，只能生成默认组合。第二，第 267 行写「失败时请查看 `verification.json`」，清单错误、输出目录不可写、未捕获异常三类失败没有报告。第三，第 267 行写退出码 1 表示校验或写盘失败、2 表示用法、清单或环境错误，写盘失败在报告也写不出来时返回的是 2。
- 独立核验过程：读 `_build_parser` 的参数表。组 c 的 21 个缺字段用例、组 i 的写盘失败用例。
- 实际代码或机器指令证据：`_build_parser` 里 `build` 子命令只有 `--input-dir`、`--patch`、`--stock`、`--output-dir`、`--manifest`、`--force`。`c_missing_device_verified` 等返回 2 且 `verification.json: ABSENT`。`i_dir_readonly_existing_other_force` 返回 2，两行错误分别是 `cannot write temporary file` 和 `cannot write verification report`。
- 根本原因：文档没有跟上工具的参数和退出码的实际行为。
- 触发条件：用户按文档使用命令行工具。
- 实际影响：用户找不到选择模型组合的方法，或者在失败后找不到报告。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_doc_*` 系列只核对哈希和链接。
- 修复建议：第 245 行注明命令行只生成默认组合，自定义组合由图形界面程序生成。第 267 行补充「清单错误、输出目录不可写、程序异常时没有报告，此时看命令行输出」，并把「写盘失败」从退出码 1 的说明里移到「1 或 2」。
- 修复后需要增加的测试：无。文档由 H 组统一处理。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-10

- 严重程度：P4
- 所属模块：release（原子写）
- 受影响文件：`src/z8aio/release.py` 的 `_atomic_write_bytes`，第 911 行起
- 受影响提交：`18f2a5a8`（基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：进程在写临时文件时被硬杀，临时文件 `.Z_8_AIO_0501p1.bin.<随机串>.tmp` 留在输出目录里。下一次运行不清理它。
- 独立核验过程：组 i 的 `i_kill_during_write`、`i_kill_during_write_existing_other`。
- 实际代码或机器指令证据：硬杀后目录里有 `.Z_8_AIO_0501p1.bin.bhl8n3nc.tmp`，大小 99099685 字节。随后正常运行返回 0，这个文件仍在。
- 根本原因：清理只在 `finally` 里做，进程被杀时 `finally` 不执行，启动时没有扫描残留文件。
- 触发条件：写入过程中断电、任务管理器结束进程、系统崩溃。
- 实际影响：输出目录里多一个 99 MB 的文件。Windows 资源管理器默认显示点开头的文件。用户把整个 out 目录复制到存储卡时会多占空间。文件扩展名是 `.tmp`，相机不会把它当固件。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：`run_build` 开始时删除输出目录里匹配 `.<输出文件名>.*.tmp` 的文件。
- 修复后需要增加的测试：预先放一个残留临时文件，构建成功后它应被删除。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-11

- 严重程度：P4
- 所属模块：release（原子写）
- 受影响文件：`src/z8aio/release.py` 的 `_atomic_write_bytes`
- 受影响提交：`18f2a5a8`（基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：升级包和报告的权限是 `0600`。`NamedTemporaryFile` 以这个权限创建文件，`os.replace` 保留了它。
- 独立核验过程：基线构建后用 `stat` 查看，全部实验的目录清单都记录了权限。
- 实际代码或机器指令证据：`600 out/Z_8_AIO_0501p1.bin`，`600 out/verification.json`。
- 根本原因：没有按 umask 设置权限。
- 触发条件：在 Linux 或 WSL 上运行。
- 实际影响：其它用户读不到这两个文件。Windows 不使用这种权限位。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：替换前对临时文件执行 `os.chmod(tmp, 0o666 & ~umask)`。
- 修复后需要增加的测试：在 Linux 上检查输出文件的权限不低于 umask 允许的值。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-12

- 严重程度：P4
- 所属模块：release（进度回调）
- 受影响文件：`src/z8aio/release.py` 第 1298 行、第 1327 行，以及复用路径里的 `_emit_step(6, "repack")`
- 受影响提交：`82b626b3`
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：第 7 步的进度事件在盘上复核和报告写入之前发出。这两步失败时，界面进度已经显示 7/7。复用路径的第 6 步发出的键是 `repack`，但那条路径没有重封。
- 独立核验过程：读 `run_build` 的事件顺序。组 i 的 `i_ondisk_mismatch_after_replace`。
- 实际代码或机器指令证据：`_emit_step(7, "verify")` 之后才是 `_observed(out_path)` 和 `write_report`。
- 根本原因：进度事件按阶段文字的位置发出，没有覆盖最后两项检查。
- 触发条件：盘上复核失败或报告写入失败。
- 实际影响：界面先到 100% 再报错。命令行的 `[7/7] readback verification: PASS` 之后可能接着 `output NOT written or removed`。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：把第 7 步移到盘上复核之后。复用路径发出新的键，例如 `reuse`，GUI 的 `STEP_LABELS` 加对应标签。
- 修复后需要增加的测试：`on_step` 收到的最后一个事件在 `output.ondisk` 之后。
- 验证状态：已验证
- 结论置信度：高


## 11. 未验证事项

本组没有验证下面这些事项。每一条写明了缺少的条件。

本工作区布局下 `ensure_stock_main` 的两个写入分支没有在本工作区触发，因为它们会通过符号链接写入主检出。对应的行为只在沙箱里验证（F1 到 F10）。

| 事项 | 缺少的条件 |
| --- | --- |
| 套件在 Windows 上的实际行为：`MAX_PATH` 的 260 字符上限、目标文件被占用时 `os.replace` 的错误、权限位、点开头文件在资源管理器里的显示 | 没有 Windows 环境。本组的结论来自代码和 Linux 上的实验 |
| 套件在 macOS 上的行为 | 没有 macOS 环境 |
| Python 3.10 及更早版本上的行为 | 本机只有 3.11、3.12、3.14 三个解释器，没有安装新的解释器 |
| 真实磁盘写满时的行为 | 用替换写入函数的方式模拟。没有在真实写满的文件系统上运行 |
| 断电后文件系统的持久性，也就是 `fsync` 加 `os.replace` 在断电后是否保持文件完整 | 需要断电实验 |
| 用另一个版本的 `msyh.ttc` 重建底座，确认字体内容影响底座字节 | 一次底座构建耗时分钟级，本组没有重跑 |
| `scripts/build_release_patch.py` 的完整运行 | 主审计组已经逐字节复现。本组对 AUDIT-E-08 的判断来自代码阅读 |
| Build ID 0x6BBE681E、0x1F84ADA1、0xD5E590E5 的重算 | 没有找到带这些 Build ID 的 MAIN 或升级包 |
| GUI 在工作线程超过 5 秒未结束时的行为 | 属于 F 组 |
| `run_verify` 在报告目录只读时的行为 | 只测了 `run_build` 的对应情形 |
| vendor 的 XOR 表恢复算法和封包算法的独立重实现 | 本组直接使用 `z8cardwav`。封装的差异由 B 组和主审计组核对 |
| `decrypt_firmware.py` 解密算法的独立重实现 | 本组直接使用它。解密结果与已有的 `.dec` 逐字节相同 |
| `build_release_patch.py` 的多进程路径 | 主审计组运行过，本组没有重跑 |
| `tests/test_release_tool.py` 中与模型选择相关的测试是否包含非字符串的变体值 | 本组没有逐个核对参数 |


## 12. 跨模块依赖

| 对方 | 依赖内容 | 相关条目 |
| --- | --- | --- |
| F 组（GUI） | 四个接口行为需要 F 组在界面上确认。第一，清单的 `output.filename` 异常时 GUI 会按报告显示生成完成。第二，进度事件先于最后两项检查。第三，未捕获异常以对话框出现。第四，`wait(5000)` 超时后的行为 | AUDIT-E-04、AUDIT-E-12、AUDIT-E-02 |
| H 组（文档） | 用户指南第 245 行和第 267 行的表述。清单字段的说明 | AUDIT-E-09 |
| D 组 | AUDIT-D-01 本组判断为 P2。AUDIT-D-08 并入 AUDIT-E-01。组合表三列哈希的唯一性本组复核一致 | 第 9 节 |
| B 组、主审计组 | 升级包与原厂包的差异。本组的封包和读回都经由 `z8cardwav`，没有独立重实现。追加区 48568 字节的来源 | 1.2 节、3.5 节 |
| C 组 | 字体线索。上游 `build.py` 的字体处理 | AUDIT-E-07 |
| I 组（许可证） | 套件分发的 15 个模型文件和 11 个 vendor 文件的许可声明 | 6.1 节 |
| G 组（测试） | 各条目里「修复后需要增加的测试」的汇总 | 第 10 节 |
| A 组 | 身份位点的登记。`registry.e.tsv` 里的六个身份位点与 A 组的登记表重合，应当由主审计组合并时去重 | 4.1 节 |
| 主审计组 | 环境事项：本工作区 `build/inputs/` 下是指向主检出的有效符号链接，`ensure_stock_main` 的两个写入分支会跟随链接写进主检出。当前状态不走这些分支 | AUDIT-E-05 |


## 13. 证据文件索引

| 文件 | 内容 |
| --- | --- |
| `docs/review/audit-evidence/exp-e.a-patch.log` | 组 a，37 个补丁异常用例 |
| `docs/review/audit-evidence/exp-e.b-stock.log` | 组 b，15 个原厂包异常用例 |
| `docs/review/audit-evidence/exp-e.c-manifest.log` | 组 c，59 个清单异常用例 |
| `docs/review/audit-evidence/exp-e.d-combos.log` | 组 d，25 个组合表异常用例 |
| `docs/review/audit-evidence/exp-e.e-outdir.log` | 组 e，30 个输出目录用例，带运行前后的 inode、修改时间、哈希 |
| `docs/review/audit-evidence/exp-e.fg-models-selection.log` | 组 f 与组 g，38 个模型文件与选择字符串用例，含组合键解析函数的直接调用结果 |
| `docs/review/audit-evidence/exp-e.h-paths-j-syspython.log` | 组 h 与组 j，25 个路径与解释器用例 |
| `docs/review/audit-evidence/exp-e.i-write-failures.log` | 组 i，16 个写入失败用例 |
| `docs/review/audit-evidence/exp-e.misc.log` | 补充用例：Python 3.11 与 3.12、整数类别名、`output.filename` 与组合表同名并带 `--force`、结构合法的补丁翻转 1 个数据字节 |
| `docs/review/audit-evidence/build-id-table.e.tsv` | Build ID 对照表，43 行，每行有存储值、重算值、模型组合、底座判定 |
| `docs/review/audit-evidence/build-id-table.e.log` | 对照表的逐产物记录 |
| `docs/review/audit-evidence/patch-format.e.log` | 补丁头部、记录统计、varuint 边界、独立复现结果 |
| `docs/review/audit-evidence/fixtures-base.e.log` | `fixtures.py` 与 `base.py` 的 20 个场景 |
| `docs/review/audit-evidence/buildkit.e.log` | `build_kit` 的 10 个场景 |
| `docs/review/audit-evidence/registry.e.tsv` | 用户侧工具读取或校验的固件地址，14 行 |

实验脚本在 `build/audit-exp-e/`，没有写进 `docs/review/`。

| 脚本 | 用途 |
| --- | --- |
| `harness_e.py` | 复制套件、运行命令、记录退出码与目录清单、渲染日志 |
| `run_sel.py` | 以 GUI 的参数形式直接调用 `run_build`，可传模型选择与 `force` |
| `run_patched.py` | 在进程内替换写盘函数，模拟写入中途失败 |
| `exp_a_patch.py`、`exp_b_stock.py`、`exp_cd_manifest.py`、`exp_d_combos.py`、`exp_e_outdir.py`、`exp_fg_models_sel.py` | 用户侧对抗实验组 a 到 g |
| `exp_h_paths.py`、`exp_h2_long_j.py`、`exp_misc.py`、`exp_misc2.py` | 路径、解释器与补充用例 |
| `exp_i_write.py`、`exp_i2_diskfull.py` | 写入失败用例 |
| `exp_fx_base.py`、`exp_buildkit.py` | 开发侧场景 |
| `buildid_table.py`、`patch_format.py`、`registry_e.py` | 对照表、补丁格式证据、地址登记表 |

# 第二轮：bb910332 到 47ae8cc

第二轮目标提交：`47ae8cced5ff0316af1da176475bd0fd676d517f`。审计时间 2026-12-16。本章由主审计组编写（第二轮的构建发布范围很小，没有单独派组）。第一轮的正文没有改动。

## R2.1 结论

这个范围内固件合成链路的代码没有任何改动，src/z8aio、scripts、rules、子模块和 model-combinations.json 与第一轮逐字节相同。release-manifest.json 只把 device_verified 从 false 改成 true（提交 fdbd9b8），全部哈希、长度和 Build ID 不变。用户侧套件在新 HEAD 上重新组装后，用系统 Python 在清空的环境里 build 和 verify 都通过，产出的升级包与 manifest 一致。没有发现 P0 到 P2 的新问题，新增一条 P3。

## R2.2 核对结果

| 项目 | 结果 |
|---|---|
| manifest 改动 | 只有 device_verified 一行，从 false 到 true。build_id、base_build_id、patch、combinations、stock_package、stock_main、base_main、target_main、output 九处的哈希和长度都不变 |
| 用户侧套件 | `build_release_kit.py build/audit-r2-kit` 组装成功。套件内 README.txt 第 18 到 19 行写「本版本 05.01.p1 已通过真机验证，五类主体识别模型与两类自动模式对象分类模型的检测效果也完成了真机验证」 |
| 零安装运行 | 在套件目录用 `/usr/bin/python3 -I -O -B scripts/release_firmware.py build`（env -i 清空环境）运行，退出码 0，7 步全部执行，产出升级包 SHA-256 `1abff5b6…`，等于 manifest 的 output.sha256 |
| verify | 同样方式运行，退出码 0，result 为 PASS，36 项检查里 1 项 NOT_RUN（independent.alternate_decoder，用户侧不执行，与第一轮相同） |
| 合成复现 | `compose()` 在新 HEAD 的输出与第一轮相同：main.main `8bfb5523…`，Build ID `0xF9CAEA98` |
| tests/test_release_tool.py 的改动 | 三处断言随 manifest 翻转：两处 `assert m.device_verified is True`，一处把「尚未完成真机验证」改成「已通过真机验证」 |

## R2.3 第一轮构建发布问题在新 HEAD 上的状态

涉及的全部代码在第二轮没有改动，所以下列问题的状态都是未修复：AUDIT-D-01（`build_release_patch.py` 第 263 行 device_verified 缺省为 True 并原样沿用旧值）、AUDIT-D-03（同一脚本三步非原子写入）、AUDIT-E-01 到 E-12（反查唯一性、畸形组合键未捕获异常、清单交叉字段不核对、输出文件名与报告同名时覆盖、fixtures 的缓存失效、build_kit 的半成品、字体未按哈希固定、用户指南与命令行行为不一致等）。AUDIT-D-08 已并入 AUDIT-E-01。

## R2.4 问题条目

### AUDIT-E-20

- 严重程度：P3
- 所属模块：发布清单与测试（真机验证标记）
- 受影响文件：release-manifest.json、tests/test_release_tool.py、src/z8aio/release.py 的 `_kit_readme`、scripts/build_release_patch.py 第 263 行
- 受影响提交：fdbd9b8（第二轮）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：不适用
- 问题描述：device_verified 是清单里一个独立的布尔值，没有任何字段把它和被验证的产物身份（Build ID 或升级包哈希）绑定。测试把它写死成 `is True` 和「已通过真机验证」，注释写明重冻结时要人工改回 false。将来重冻结时如果只换了补丁和组合表、忘了改标记和测试，套件说明会继续写「已通过真机验证」。这与 AUDIT-D-01 是同一个根因的测试侧表现。
- 独立核验过程：读 tests/test_release_tool.py 在 bb910332 到 47ae8cc 的 diff；读 release.py 的 `load_manifest` 和 `_kit_readme`；读 build_release_patch.py 第 263 行；在新 HEAD 组装套件并运行。
- 实际代码或机器指令证据：diff 里的 `+    assert m.device_verified is True` 和注释「2026-12-15 用户真机验证签收后改回 true」；`_kit_readme` 里由 `m.device_verified` 决定的两句固定文字。
- 根本原因：验证状态是人工维护的布尔值，不是从产物身份推导出来的。
- 触发条件：重冻结（补丁、底座或组合表变化）时漏改 device_verified 和对应测试。
- 实际影响：未经真机验证的新固件在套件说明里被写成已验证。当前标记为 true 与维护者的签收记录一致，没有实际错误。
- 是否可能影响刷机或设备安全：不直接影响。影响用户对验证状态的认知。
- 目前测试是否能够发现：不能，测试本身写死了期望值。G 组的变异 G-D03（把第 263 行的缺省值改动）没有被任何测试检出。
- 修复建议：在清单里增加 device_verified_build_id（或被验证的升级包哈希），load_manifest 在 device_verified 为 true 而该值不等于清单 build_id 时报错；build_release_patch.py 发现补丁或组合表的哈希变化时把 device_verified 置回 false 并要求显式确认。
- 修复后需要增加的测试：构造 device_verified 为 true 但 device_verified_build_id 与 build_id 不符的清单，断言 load_manifest 拒绝；构造重冻结后标记未复位的输入，断言 build_release_patch.py 报错。
- 验证状态：已验证
- 结论置信度：高

