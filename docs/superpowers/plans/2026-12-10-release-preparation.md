# 发布准备（用户侧固件生成工具 + 文档 + 资产清单）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让普通用户不配开发环境，用预编译 MAIN + 自备原厂包生成并验证冻结版 Z8 升级包 Z_8_AIO_0406p0.bin，并提供 README、用户说明、测试与 Release 资产清单。

**Architecture:** 新增 `src/z8aio/release.py`（manifest 加载、输入校验、封包、读回验证、verification.json、CLI）与零安装入口 `scripts/release_firmware.py`。封包复用 `z8aio.envelope.repack`（与 compose() 第 7 步同一代码路径，内部 import refs/z8-card-wav 的 z8cardwav，纯标准库）。发布套件镜像仓库目录布局（src/z8aio 子集 + refs/z8-card-wav vendor 子集 + scripts + manifest），同一脚本在仓库与套件中均可运行。

**Tech Stack:** Python 3.12+ 纯标准库（hashlib/struct/binascii/json/argparse/pathlib）；无第三方运行时依赖。

**Spec:** 用户任务书（2026-12-10，z8-modfusion 发布准备）+ `BASELINE.md` + `docs/analysis/freeze-r17.md`。

## Global Constraints

- 冻结版本身份：version `04.06.p0`，Build ID `0xBD0FEC37`，模块名 `eg2070_0406p0.bi`（identity.module_name 派生）。
- 冻结产物：main.main 81,856,277 B，SHA-256 `727d82e880c97f449208f1409858944620bbd3f5db9ac520c9807afe6d4f463b`；输出 Z_8_AIO_0406p0.bin 99,099,685 B，SHA-256 `c38e412710b43bf71504a84a15c18a8c0b19f99b500ad5c16f8f1296e0d9bca2`。
- 原厂基准：Z_8_0311.bin 99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`，用户从 Nikon 官方自行取得，不得随项目分发。
- 封包必须经 `z8aio.envelope.repack(main, stock_package, version)`，不得另写封包逻辑；读回验证用 `z8cardwav.stack.unpack`。
- 哈希权威源是根目录 `release-manifest.json`（单一副本），测试/文档引用它或 BASELINE.md，不再各存一份。
- 新代码只进 Git 跟踪目录（scripts/、src/、tests/、docs/、根 manifest）；默认输出目录 `out/`（.gitignore 已含）。
- 不修改：固件内容、冻结二进制、.gitmodules、子模块钉版、历史审计/冻结文档（例外：plan-device-stages.md 的旧「产物仅限自用」约束按任务书第九节更新，保留历史）。
- 不创建 GitHub Release、不上传资产、不刷机、不 push。
- z8cardwav vendor 子集按 GPL-3.0-only 原样复制并带 LICENSE/NOTICE；项目自身许可证由维护者决定，本任务不新增 LICENSE。
- 退出码：0 全部通过；1 校验失败；2 用法/环境错误。失败不得留下看似有效的最终固件文件。
- 相同输入必须逐字节一致输出（pack 无时间戳，天然满足，测试钉死）。

## Review Focus

1. 另一版本 MAIN 配上按它重算的 manifest（哈希自洽但身份错）——身份读校验必须拦截（Task 3 测试 test_build_rejects_foreign_version_main）。
2. 原厂包单字节损坏——manifest 哈希 + z8cardwav Package()/require_official_input 双层拦截（Task 3 测试 test_build_rejects_wrong_stock）。
3. 生成中途失败留下半个最终文件——原子替换 + 失败清理（Task 4 测试 test_failure_leaves_no_partial_output）。
4. 输出目录已有错误文件被静默覆盖——无 --force 必须失败（Task 4 测试 test_output_exists_wrong_fails）。
5. 套件脱离仓库/子模块/venv 无法运行——kit 布局自包含（Task 8 测试 test_kit_builds_package）。

---

### Task 1: 版本 manifest 与加载校验

**Files:**
- Create: `release-manifest.json`（仓库根）
- Create: `src/z8aio/release.py`（本任务只实现 manifest 部分）
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Produces: `load_manifest(path: Path) -> Manifest`；`Manifest` 数据类字段 `version: str`、`build_id: int`、`main: FileSpec`、`stock: FileSpec`、`output: FileSpec`、`path: Path`；`FileSpec(filename: str, size: int, sha256: str, role: str, source: str)`；常量 `MANIFEST_SCHEMA = "z8-modfusion-release/v1"`、`TOOL_VERSION`。

- [ ] **Step 1: 写失败测试** —— `test_manifest_loads_and_matches_baseline`（加载仓库根 manifest，断言 version=="04.06.p0"、build_id==0xBD0FEC37、main/stock/output 的 size 与 sha256 等于 BASELINE.md 冻结值，测试内直书冻结常量做独立对照）；`test_manifest_rejects_*`（损坏 JSON、缺字段、坏 version 格式、坏 sha256 格式，用 tmp_path 合成 manifest，断言 ValueError 带明确信息）。
- [ ] **Step 2: 运行确认失败** —— `uv run pytest tests/test_release_tool.py -q`，预期 import 错误/FAIL。
- [ ] **Step 3: 实现** —— 写 `release-manifest.json`（schema、firmware_version、build_id "0xBD0FEC37"、main/stock/output 三段 filename+size+sha256+role+source）；release.py 实现数据类与 `load_manifest`：校验 schema 字符串、version 8 字符且第 3 位为 "."、build_id 匹配 `0x[0-9A-F]{8}`、sha256 匹配 64 位十六进制、size>0、`identity.module_name(version)` 无异常。
- [ ] **Step 4: 运行测试通过**
- [ ] **Step 5: Commit** —— `feat: release manifest + loader`

### Task 2: 输入校验（MAIN 身份 + 原厂包结构）

**Files:**
- Modify: `src/z8aio/release.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Consumes: Task 1 的 `Manifest`；`z8aio.identity` 公共常量与 `compute_build_id`/`pub_ver_words`；`z8aio.envelope.CARDWAV`。
- Produces: `Check` 数据类（`id: str, status: str, detail: str`，status ∈ PASS/FAIL/NOT_RUN）；`CheckLog`（`ok()`/`fail()`/`not_run()`/`checks` 列表/`passed` 属性）；`sha256_file(path) -> str`（流式）；`verify_main(path, manifest, log) -> bytes`；`load_stock(path, manifest, log) -> tuple[bytes, Package]`。

- [ ] **Step 1: 写失败测试** —— 真实输入（`build/aio/main.main`、`fixtures.STOCK_PACKAGE`，仓库约定缺文件即 fail）：`test_verify_main_passes`（返回字节长度 81,856,277，log 全 PASS）、`test_load_stock_passes`（Package 解析成功、require_official_input 通过）。合成失败：小假文件触发 size/sha FAIL；main 截断；stock 篡改单字节。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— `verify_main`：exists→size→sha256（manifest）→身份读校验（pub_ver_words(version[:5]) 对 0xEB29FC 12 字节；version+"\0" 9 字节对 0x14EAA90 与 0x4E04954；尾 13 字节 "Ver."+version+"\0"；0xEB29D0 处 4 字节 == identity.CRC16_HOOD_WORD；0x9E060 存值 == compute_build_id(main) == manifest.build_id）。任一 FAIL 即抛 `ReleaseError`（带 check id）。`load_stock`：exists→size→sha256→sys.path 注入 CARDWAV 后 `require_official_input` + `Package(raw)`。
- [ ] **Step 4: 运行测试通过**
- [ ] **Step 5: Commit** —— `feat: release input verification`

### Task 3: build 流（封包 + 读回验证 + 原子输出）

**Files:**
- Modify: `src/z8aio/release.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Consumes: Task 1/2 全部；`z8aio.envelope.repack`；`z8cardwav.stack.unpack`。
- Produces: `verify_package_bytes(pkg: bytes, main: bytes, stock_pkg: Package, manifest, log) -> None`（输出 size/sha 对 manifest；`unpack(stock_pkg, pkg, name)` 读回；eg == main + crc_hqx(main,0) 大端 2 字节且 crc_hqx(eg,0)==0）；`build_package(main_bytes, stock_bytes, manifest, log) -> bytes`（调 repack 后立即 verify_package_bytes，含 NOT_RUN 记录 independent.alternate_decoder）；`run_build(opts) -> int`（opts 含 main/stock/output_dir/manifest/force）。

- [ ] **Step 1: 写失败测试** —— `test_build_golden`（真实输入，tmp 输出目录：包 size/sha 等于冻结值；verification.json result=="PASS"；`independent.alternate_decoder` 状态 == "NOT_RUN"）；`test_build_deterministic`（两次构建逐字节一致）；`test_build_rejects_wrong_main`（篡改副本→sha FAIL→无输出文件）；`test_build_rejects_wrong_size_main`；`test_build_rejects_wrong_stock`；`test_build_rejects_foreign_version_main`（真实 main 改 runtime id 一处字节 + manifest 副本 sha 重算→身份校验 FAIL）。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— `build_package` 调 `repack(main, stock, version=manifest.version)`，随后 `verify_package_bytes`（`unpack` 的全部 require 断言 + 显式 eg 比对 + 未选模块等价性由 unpack 内部保证，拆记录为 container.readback 与 container.eg_matches_main 两条）。输出原子写：`out_dir/.<filename>.tmp` 写盘→盘上重读哈希→`os.replace`→写 verification.json（同样临时+替换）。已存在正确产物→跳过重封、log 标 reused；错误产物→FAIL 提示删或 --force。
- [ ] **Step 4: 运行测试通过**（记录耗时，决定 slow 标记）
- [ ] **Step 5: Commit** —— `feat: release build flow with atomic output`

### Task 4: verify 流 + verification.json 报告

**Files:**
- Modify: `src/z8aio/release.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Consumes: Task 2/3。
- Produces: `run_verify(opts) -> int`（重验输入 + 校验既有包文件）；报告 schema `z8-modfusion-verification/v1`（tool/tool_version/python/platform、firmware_version、build_id、mode、inputs、checks、output、result）。

- [ ] **Step 1: 写失败测试** —— `test_verify_golden`（对 Task 3 产物 verify→全 PASS）；`test_verify_rejects_corrupted_package`（翻转包内 1 字节→FAIL）；`test_output_exists_correct_reused`、`test_output_exists_wrong_fails`（含 --force 重建成功）；`test_failure_leaves_no_partial_output`（monkeypatch repack 返回错误长度→失败后无最终文件、无 .tmp 残留）。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— `run_verify` 复用输入校验 + `verify_package_bytes`（对磁盘上的包字节）；报告写出统一走 `write_report`。
- [ ] **Step 4: 运行测试通过**
- [ ] **Step 5: Commit** —— `feat: verify command + machine-readable report`

### Task 5: CLI 与两个入口

**Files:**
- Modify: `src/z8aio/release.py`（argparse）、`src/z8aio/__init__.py`
- Create: `scripts/release_firmware.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Produces: `cli(argv: list[str] | None = None) -> int`；子命令 `build`/`verify`，选项 `--input-dir`（默认 ROOT/inputs）、`--main`、`--stock`、`--package`、`--output-dir`（默认 ROOT/out）、`--manifest`（默认 ROOT/release-manifest.json）、`--force`；`scripts/release_firmware.py` 把 ROOT/src 插 sys.path 后调 `cli`；`z8aio.main()` 转发 `cli`。

- [ ] **Step 1: 写失败测试** —— `test_cli_build_and_verify`（subprocess 真跑，目录名带空格；退出 0；产物与报告齐）；`test_cli_missing_input_fails`（退出码非 0，stderr 提到缺失文件名，无输出文件）；`test_cli_help`；`test_z8aio_entry_dispatch`（monkeypatch sys.argv，`z8aio.main()` 触发 SystemExit 0）；`test_input_search_locations`（tmp 布局 inputs/ 与根目录两处放置均能找到）。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— ROOT=`Path(__file__).resolve().parents[2]`（release.py）与 parents[1]（脚本）一致指向仓库/套件根；搜索顺序：--main 显式 > input_dir > ROOT；错误信息列出已搜索路径。
- [ ] **Step 4: 运行测试通过**
- [ ] **Step 5: Commit** —— `feat: release CLI entry points`

### Task 6: 用户使用说明 docs/release-user-guide.md

**Files:**
- Create: `docs/release-user-guide.md`

**Interfaces:**
- Consumes: Task 5 的真实 CLI 参数与输出（示例必须逐字一致）；FENESTRA 卡文件哈希表（`docs/manual-verification.md` 附录）；刷写事实（`docs/plan-device-stages.md`）。

- [ ] **Step 1: 起草** —— 章节：发布文件说明（表）、环境准备（Python 3.12+、纯标准库、无网络、无管理员）、下载与文件准备（PowerShell Get-FileHash 与 Linux sha256sum 示例）、生成（完整命令+预期输出+失败处理）、验证（逐项含义+成功报告示例+NOT_RUN 说明）、刷写（改 Z_8_0406.bin、FENESTRA/ 卡目录、电量备份回退、04.06.p0 确认、变长包如实表述）。
- [ ] **Step 2: 命令逐条照跑验证** —— 新目录按文档复现 build+verify，对照示例输出。
- [ ] **Step 3: Commit** —— `docs: release user guide`

### Task 7: README、资产清单、旧约束更新

**Files:**
- Modify: `README.md`（空文件正式编写）、`docs/plan-device-stages.md`（安全边界第 2 条）、`pyproject.toml`（description 占位符）
- Create: `docs/release-assets.md`

**Interfaces:**
- Consumes: BASELINE.md（权威哈希，链接不复制）、release-manifest.json、各子模块许可证事实（z8-card-wav GPL-3.0-only、fenestra-z8 CC BY-NC-SA 4.0、NFP GPL-3.0-only）。

- [ ] **Step 1: README** —— 项目介绍、当前版本信息、用户快速入口、用户/开发双流程分离、风险免责、文档导航、简短英文摘要。文档一致性测试：`test_readme_links_exist`（提取 README/docs 的相对链接断言文件存在）。
- [ ] **Step 2: release-assets.md** —— 资产表（名称/格式/大小/SHA-256/用途/是否公开分发/许可）、四类文件归类（套件/预编译输入/官方自取/不分发）、分发前人工确认清单（固件二进制含原厂代码的版权风险、项目 LICENSE 待定、z8-qemu 子模块钉版提交未推送）。
- [ ] **Step 3: plan-device-stages.md 最小更新** —— 安全边界第 2 条改为：发布准备启动后旧自用约束不再适用，指向 docs/release-assets.md 的许可评审与待确认项，注明原决策出处保留在设计文档。
- [ ] **Step 4: pyproject description** —— `"Add your description here"` 改为一句话真实描述。
- [ ] **Step 5: 运行文档一致性测试 + ruff check 新文件**
- [ ] **Step 6: Commit** —— `docs: README + release assets plan + supersede self-use constraint`

### Task 8: 套件组装脚本 scripts/build_release_kit.py

**Files:**
- Create: `scripts/build_release_kit.py`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Consumes: refs/z8-card-wav vendor 子集（LICENSE、NOTICE.md、resources/input.json、z8cardwav/{`__init__.py`,builder.py,envelope.py,stack.py,LICENSE,NOTICE,source-provenance.json}）、src/z8aio/{`__init__.py`,identity.py,envelope.py,release.py}、scripts/release_firmware.py、release-manifest.json、build/aio/main.main（存在时）。
- Produces: `build_kit(out_dir) -> Path`（组装目录 + SHA256SUMS.txt，逐文件哈希；不打包 zip，zip 由发布时命令生成）。

- [ ] **Step 1: 写失败测试** —— `test_kit_builder`（组装到 tmp：文件清单与关键哈希断言；套件内 `scripts/release_firmware.py --help` 可跑）；`test_kit_builds_package`（套件目录里用 --main 指真实 main 跑 build，产物 sha == 冻结值——证明自包含）。
- [ ] **Step 2: 运行确认失败**
- [ ] **Step 3: 实现** —— 纯复制 + 哈希清单；main.main 不存在时跳过并提示（发布时人工放入）。
- [ ] **Step 4: 运行测试通过**
- [ ] **Step 5: Commit** —— `feat: release kit assembly script`

### Task 9: 总验收

- [ ] `uv run pytest -q` 全套（含既有测试，确认无回归；记录用时与通过数）。
- [ ] `uv run ruff check src/z8aio/release.py scripts/ tests/test_release_tool.py` 零告警（既有 62 处历史告警不属本任务）。
- [ ] 文档命令在全新目录逐条照跑（README + user guide）。
- [ ] Windows 侧尝试（powershell.exe，按 AGENTS.md 用 .ps1 -File）；无 Python 则如实报告未测。
- [ ] 交付最终报告：变更清单、测试证据、资产准备情况、未验证事项。