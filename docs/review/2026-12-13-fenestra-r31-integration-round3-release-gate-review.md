# z8-modfusion 集成 fenestra-z8 V71.7-r31 最终实施放行审查报告（第三轮独立评审）

审查日期：2026-12-13。
审查模式：全只读验证加文档定稿核对，严禁修改任何源代码、配置、构建脚本、固件或 Git 历史。
审查依据：
- 最终设计方案：`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`（742 行）
- 最终实施计划：`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`（737 行）
- 第一轮独立审计报告：`docs/review/2026-12-13-fenestra-r31-integration-independent-audit.md`（546 行）
- 第二轮对抗性复核报告：`docs/review/2026-12-13-fenestra-r31-integration-round2-adversarial-review.md`（211 行）
- 仓库原始基线：`z8-modfusion` 提交 `f2c4ef92cf60deddad3f2601495a8ad658457e2c`、`refs/fenestra-z8` 目标提交 `ee81d1801940205261907556d4a2089361e65a97`、原厂 C 3.11 镜像 `build/inputs/stock_main.bi` 及内存中重建的 r31 镜像（`34ab1a4d...`）。
最终放行结论：结论 B（满足明确列出的前置条件后，可以实施）。

## 审查概述与交付索引

本轮为第三轮独立放行审查。在按前两轮评审结论完成首次修订后，本轮派出两个零信任独立子审查流程，逐行对照仓库真实源码、测试夹具和内存仿真结果复核修订稿。这次零信任复核额外查出了 8 项会在实施期触发失败或造成文档失配的遗留缺陷（包含 3 项 P0、3 项 P1 和 2 项 P2，编号为 `RT3-P0-01` 到 `RT3-P2-02`），均已同步修补到最终设计方案和最终实施计划中，并完成全量交叉一致性和文风核验。

本轮全部五项交付物如下：

1. 最终设计方案：`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`。
2. 最终实施计划：`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`。
3. 问题闭环清单：见本文第 1 节（覆盖第一轮 18 项、第二轮 8 项和第三轮新增 8 项，共 34 项完整追踪）。
4. 剩余风险清单：见本文第 4 节（完整保留所有无法仅靠静态分析证明或尚待实测验证的运行与真机风险）。
5. 最终实施放行审查报告：本文 `docs/review/2026-12-13-fenestra-r31-integration-round3-release-gate-review.md`。

---

## 一、问题闭环清单（全部 34 项逐条核查）

下表对第一轮（`AUD-` 18 项）、第二轮（`RT2-` 8 项）以及第三轮零信任审查新查出（`RT3-` 8 项）的全部问题逐条核查。表中「方案位置」指 `docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`，「计划位置」指 `docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`。

| 问题编号 | 原始问题描述 | 严重等级 | 文档是否已修复 | 方案修订位置 | 实施计划修订位置 | 修正依据及证据 | 是否需要进一步测试 | 最终状态 |
|---|---|---|---|---|---|---|---|---|
| AUD-P1-01 | `tests/test_liveguard.py:29` 遗漏 `ENGINE_GET_VA` 由 `0x401EC1BC` 平移到 `0x401EC150` | P1 | 是 | 第 4 节、5.1、6.2 C1、9.2、9.8、11 节 | 关注点 #1、Task 2 Step 1 与 Step 4 | 反汇编 r31 `0x4019F028` 实测为 `bl 0x401EC150`；计划改为动态解码并断言等于 `0x401EC150` | 是（Task 2 独立单测与 Task 3/4 全量 Unicorn） | 文档已闭环，待实施验证 |
| AUD-P1-02 | `tests/test_compose.py:285-292` 仍断言 `0x403DB694` 与 `0x403AF53C` 为 Fenestra 分支 | P1 | 是 | 第 9.8 节 | Task 4 Step 1 与 Step 2 | r31 两处已还原为原厂 `0x7100181F` 与 `0xF81D0FF6`；计划改为断言与原厂逐字节相等 | 是（Task 4 `test_compose.py`） | 文档已闭环，待实施验证 |
| AUD-P1-03 | `smoke.py` 计划代码 `g.rsp("ma1171b090,18")` 缺 `expect_ok=False` 且易致 GDB 卡死，挂卡时序未证（第二轮更正为 qtest `g.read_bytes`） | P1 | 是 | 第 13.3 节 | 关注点 #6、Task 5 接口、Step 1、Step 3、Step 4 | `nikon-z8-lab.c:20520, 22771` 证实 DRAM 一对一映射且 gdbstub 会卡死；全面改用 `g.read_bytes(0xA1171B090, 24)` 加 `boot_phase` 轮询 | 是（Task 5 mock 单测与 V3/V3b/V3c 实跑） | 文档已闭环，待实测验证 |
| AUD-P1-04 | `embed_fen_card.py` 硬编码 r17 六文件与固定路径，且 `exfat-inject` 空目录不合规 | P1 | 是 | 第 6.2 C9、7.3、9.9、13.3 节 | 关注点 #7、文件表、Task 5 Step 4、Task 8 Step 3 | 停用 `exfat-inject` 与旧 `embed_fen_card.py`，新建纯 Python `tools-src/exfat-inject/build_r31_card.py` 并以 `fsck.exfat -v` 退出码 0 验收 | 是（Task 5 `fsck.exfat -v` 与 V3 到 V4） | 文档已闭环，待实测验证 |
| AUD-P1-05 | Task 6 升 `schema v3` 导致与 Task 7 之间测试断裂，且遗漏多处发布与 GUI 测试断言 | P1 | 是 | 第 9.8、9.9 节步骤 7c | 关注点 #4、Task 6 Step 1 与 Step 5、Task 7 Step 1 | Task 6 同步更新 3 份 GUI 测试假清单至 `v3` 并补 `device_verified`，补齐 `test_release_tool.py` 与三份 GUI 测试全量行号 | 是（Task 6 与 Task 7 全量 pytest） | 文档已闭环，待实施验证 |
| AUD-P1-06 | `envelope.py` 拒绝原厂长度导致无法产出 `05.01.p0` 第一回退包（第二轮更正：禁用 `repack_firmware.py` 与 `Package.replace_eg`，锁定 `z8cardwav.stack.pack`） | P1 | 是 | 第 6.2 C10、7.3、9.9、13.4、14 节 | 关注点 #8、文件表、Task 8 Step 3 完整脚本 | 第二轮内存实测 `z8cardwav.stack.pack` 产出精确 99,051,117 B 且通过 `decrypt_firmware.py::validate_firmware` | 是（Task 8 独立解封与 `boot_smoke`） | 文档已闭环，待实施验证 |
| AUD-P1-07 | 上游 r31 未经真机验证、本机源码尚未实跑复现，且 `docs/plan-device-stages.md` 仍停留在 r17 | P1 | 文档层已修，实测风险保留 | 第 1.4、8、9.7、9.9、12 RA1/RA2、13.4、15.1、16 节 | 全局约束、Task 1 硬止损、Task 8 Step 3 与 Step 4 | 保留 Task 1 硬止损门禁与真机前更新 `docs/plan-device-stages.md`；真机未过保持 `device_verified = false` | 是（Task 1 关卡一与真机 D1 到 D7） | 留作剩余风险（R-01、R-02） |
| AUD-P2-01 | `0xEB2A01` 在 r31 碰巧等于原厂导致 CardWAV 身份写入误入 `applied["cardwav"]`（第二轮更正：须放 `cur == w.new` 之后） | P2 | 是 | 第 6.2 C7、6.3、9.4、13.1 节 | 关注点 #3、Task 3 接口、Step 1、Step 4、Step 5 | 内存仿真验证放在 `cur == w.new` 之后与 `cur == w.old` 之前可把 `0xEB2A01` 移入 `skipped` 且保住 3 条幂等记录 | 是（Task 3 单测与 Task 4 `test_compose.py`） | 文档已闭环，待实施验证 |
| AUD-P2-02 | CardWAV + `liveguard` 与 r28/r29 `exp_signal_epoch` 存在 `wanted()==0` 时的边缘交互 | P2 | 是 | 第 6.4、6.5 R7、11、12 RA8、13.4 D3 节 | Task 8 Step 3（D3 专项观察） | 反汇编与源码确认另有 `EV_C0` IRQ 和 `photo_hooks.c` 两路兜底，已写入设计说明与真机 D3 观察项 | 是（真机 D3） | 留作剩余风险（R-05） |
| AUD-P2-03 | 原方案 5.3 NFP 上界误写 `0xCB0`（实为 `0xCB1`），且 `stringids.py` 沿用旧页模型与截断区间 | P2 | 是 | 第 5.3、6.2 C8、9.4b、9.8、13.1 节 | 关注点 #3、文件表、Task 3 Step 1、Step 4、Step 5 | 实查 `z8patch/shared.py` 为 `3137..3249`；更新 `NFP_ID_CLAIMS = [(0xC41, 0xCB2)]` 与 `R31_ID_CLAIMS` | 是（Task 3 `test_stringids.py`） | 文档已闭环，待实施验证 |
| AUD-P2-04 | CardWAV 标签分类表 `0x44F64B40` 靠尾部零区隐式服务 r31 字符串 ID `0x1F40..0x1F6F` | P2 | 是 | 第 5.3、5.5、6.4、9.4b、9.8、11、13.1 节 | 关注点 #3、Task 3 Step 1、Step 4 | 反汇编 `0x4032E244` 证实索引落于 `0x44F66A80..0x44F66AAF`；在 `assert_new_ids` 增加全零与上界断言 | 是（Task 3 与 Task 4） | 文档已闭环，待实施验证 |
| AUD-P2-05 | 缺少 `05.00.p1 -> 05.01.p1` 老卡迁移说明与 `BOOT-Z8.FLAG -> SAFE.FLAG` 警示 | P2 | 是 | 第 9.6、9.7、12 RA5、13.3 V3c 节 | 关注点 #5、Task 5 V3c、Task 6、Task 7、Task 8 | 核对 `ext_cfg.c` 证实配置魔数 v1 向后兼容；补入用户指南、套件 README、帮助页与 V3c 老卡测试 | 是（Task 5 V3c 与 Task 7 GUI 测试） | 文档已闭环，待实施验证 |
| AUD-P2-06 | GUI 按 `manifest.device_verified` 显示真机状态缺少界面与测试契约 | P2 | 是 | 第 9.6、9.8、15.3 节 | 关注点 #5、Task 7 接口、Step 1、Step 3、Step 4 | 定稿 6 组 31 项 `[9, 10, 3, 2, 5, 2]` 目录、主窗口与帮助页左侧栏双向状态标签且规避禁用词 | 是（Task 7 `test_gui_app.py`） | 文档已闭环，待实施验证 |
| AUD-P2-07 | SPAF `core_lite.bin` 保留未迁移的 `0xC40` 拦截及设置间隙不随 A/B 银行拷贝未建档 | P2 | 是 | 第 5.3 节（`0xC40`）与第 12 节（A/B 银行拷贝限制） | Task 3 Step 4（`stringids.py` 注释） | 反汇编 `0x40A324E0` 确认 `0xC40` 返回空串；第 12 节补记 SPAF 设置间隙不随 A/B 银行拷贝限制 | 否（既有行为建档） | 文档已闭环，已知限制保留（R-07） |
| AUD-P3-01 | `report.py`、`nfp.py`、`pcnnp.py`、`identity.py` 残留 r17 文档路径与 `05.00.p1` 注释 | P3 | 是 | 第 7.3、9.8 节 | 文件表、Task 4 文件、Step 1、Step 4 `git add` | 第三轮查出前次遗漏后，已统一纳入 Task 4 清理并加入 `git add` | 是（Task 4 pytest） | 文档已闭环，待实施验证 |
| AUD-P3-02 | 设计方案 3.1 `fd5c1dc` 日期笔误及 6.1 `0x40EA3638` 差异未解释 | P3 | 是 | 第 3.1、6.1 节 | 无需代码改动 | 已更正日期为 `2026-11-26` 并记录 `0x40EA3638 -> 0x401E3D40` 仍调 `0x409F262C` | 否 | 文档已闭环 |
| AUD-P3-03 | 未记录 Stage 3 对宿主机 `/mnt/c/Windows/Fonts/msyh.ttc` 的外部字体依赖 | P3 | 是 | 第 6.5 R8、9.1、9.9、12 RA2、15.2 U1 节 | 文件表、Task 1 Step 5、Task 6 Step 4 | `build/base-r17/build.log` 证实依赖宿主机 `msyh.ttc`；已在 Task 1 记录大小与 SHA-256 并写入 `BASELINE.md` | 是（Task 1 关卡一） | 留作剩余风险（R-06） |
| AUD-P3-04 | 采纳 `AUD-P2-01` 后须核对 `tests/test_compose.py` 计数断言 | P3 | 是 | 第 9.4、9.8、13.1 节 | Task 4 Step 1 与 Step 2 | 结合 `RT3-P0-02` 修正为 `applied["cardwav"] == 29`（`in_main` 27 加 `appended` 2）、`skipped 6`、`idempotent 4`、`total == 155` | 是（Task 4 `test_compose.py`） | 文档已闭环，待实施验证 |
| RT2-P1-01 | `smoke.py` 三项缺陷：墙钟截断重置、可写挂卡污染模板卡、校验顺序与无 MBR 分区绕过 | P1 | 是 | 第 13.3 节三项硬约束 | 关注点 #6、Task 5 Step 1、Step 3、Step 4 | 首行前置 `_validate_card` 并验 `start_lba >= 1`（同时测 `boot_smoke` 与 `execution_probe`）、用 `boot_phase` 有界轮询、挂载前复制到临时路径 | 是（Task 5 单元与 V1 到 V4） | 文档已闭环，待实测验证 |
| RT2-P1-02 | `exfat-inject` 空目录经实测 `fsck.exfat` 退出码 4 必败，且 `embed_fen_card.py` 无修复代码 | P1 | 是 | 第 6.2 C9、13.3 节 | 关注点 #7、Task 5 Step 4 | 改用独立纯 Python `tools-src/exfat-inject/build_r31_card.py`（移植 `exfat_put_tree` 并修补 0 字节文件条目），以 `fsck.exfat -v` 退出码 0 验收 | 是（Task 5 `fsck.exfat -v`） | 文档已闭环，待实测验证 |
| RT2-P1-03 | 第一轮遗漏 `test_identity.py:48-55` 及多处 GUI 与发布测试必败点 | P1 | 是 | 第 9.8 节 | Task 4、Task 6、Task 7 全部精确行号 | 全部漏项连同第三轮补查的 `test_gui_controller.py:40, 412, 559, 715`、`test_gui_data.py:18-27, 111, 793`、`test_compose.py:323, 328, 374, 380` 均已补全 | 是（Task 4、6、7 pytest） | 文档已闭环，待实施验证 |
| RT2-P2-01 | 原厂伴随字符串函数 `0x4032E258`（`0x439F6978`）对非 `0xFAD` 扩展 ID 存在 375 处既有越界读 | P2 | 是 | 第 5.3、6.4 节 | 保持与上游一致，无需本轮代码改动 | 反汇编证实上游既有行为，已完整建档并注明后续在 `0x40F412A8` 钳位的可选方案 | 否（交互 V5 到 V10 顺带观察排版） | 留作剩余风险（R-04） |
| RT2-P2-02 | 冷启动首张实况照片触发 `m2_restore_for_audio()` 在 `liveguard` 之前同步执行（4 KiB 栈与最高约 868 KiB 堆） | P2 | 是 | 第 6.4、6.5 R7、11、12 RA8、13.4 D3 节 | Task 8 Step 3（D3 专项观察） | 反汇编 `0x44F6C320` 证实自 r17 延续；已写入真机 D3 专项观察并备前移钩位方案 | 是（真机 D3） | 留作剩余风险（R-05） |
| RT2-P2-03 | CardWAV Cxx 连拍尾音切换窗口下与 `liveguard` 存在极窄 `M2_BUSY` 锁死竞态 | P2 | 是 | 第 6.4、6.5 R7、11、12 RA8、13.4 D3/D5 节 | Task 8 Step 3（D3/D5 专项观察） | 源码 `adapter.c:62` 与 `live_audio_z8.c:87` 证实窗口极窄；已纳入真机 D3/D5 回归 | 是（真机 D3/D5） | 留作剩余风险（R-05） |
| RT2-P2-04 | `reconciliation.json` 第 0 条失实与多份发布文档遗漏同步点及核验清单更新过晚 | P2 | 是 | 第 9.5、9.7、9.9、13.3、13.4 节 | Task 3 Step 4、Task 5 Step 5、Task 6 Step 4、Task 8 Step 3 | 第 0 条已改为 `17faf8d0` 与回落 `0x4032E134`；修正 `README.md:101, 103`、`release-manifest.json:38`、`release-user-guide.md:5, 113, 132, 148, 185`；规程文档更新全部前移 | 是（Task 6 `test_release_tool.py` 与交互/真机前核对） | 文档已闭环，待实施验证 |
| RT2-P3-01 | 上游存在 `work/` 与 `build/` 两份不一致的 `cardslot.c` 副本 | P3 | 是 | 第 9.1 节 | Task 1 Step 5 排查项 | 证实 `build.py` 与 r31 二进制使用 `work/` 版本，已写入 Gate 1 排查指引 | 是（Task 1 关卡一） | 文档已闭环 |
| RT3-P0-01 | 第三轮查出：Task 2 跑全量 `test_liveguard.py` 依赖 `compose()`（在 Task 3 之前必撞 `menus.py`），且示例代码引用不存在的 `liveguard_inputs` 与未映射 `0xA1171B000` | P0（文档/计划） | 是 | 第 9.2、9.8 节 | Task 2 Step 1、Step 2、Step 4、Task 3 Step 5、Task 4 Step 2 | Task 2 显式定义不依赖 `compose()` 的 `liveguard_inputs` 并映射 `0xA1171B000` 4 KiB，仅跑独立单测；全量 `composed` 用例放在 Task 3 Step 5 与 Task 4 Step 2 | 是（Task 2 与 Task 3/4） | 文档已闭环，待实施验证 |
| RT3-P0-02 | 第三轮查出：Spec 与 Plan 均把 `len(result.applied["cardwav"])` 误写为 27（实际为 29，含 2 条 `appended`） | P0（文档/计划） | 是 | 第 9.4、9.8、13.1 节 | Task 4 Step 1 与 Step 2 | 内存 r31 仿真与 `compose.py:454-461` 证实为 `27 + 2 = 29`（`29 + 6 + 4 = 39`，总计 `155`） | 是（Task 4 `test_compose.py`） | 文档已闭环，待实施验证 |
| RT3-P0-03 | 第三轮查出：Task 5 `execution_probe` 写死 `card is not None` 一律断言 `safe_bypass == 0`，直接打崩 V3b（`SAFE.FLAG` 旁路用例） | P0（文档/计划） | 是 | 第 13.3 节 | Task 5 Step 1 与 Step 3 | `execution_probe` 改为仅轮询至 `boot_phase in (2, 3)` 并校验 `magic == 0x31464E5A` 后返回 `nf_ctrl`，激活与旁路断言交由 V3、V3b、V3c 各自执行 | 是（Task 5 V3、V3b、V3c） | 文档已闭环，待实测验证 |
| RT3-P1-01 | 第三轮查出：`stringids.py:229` 先判 `v > ID_MAX`（`0xFFF`），导致 `R31_ID_CLAIMS`（`0x1F40..0x1F70`）成为不可达死代码 | P1 | 是 | 第 9.4b、9.8 节 | Task 3 Step 1 与 Step 4 | 明确将 `R31_ID_CLAIMS` 冲突检查置于 `v > ID_MAX` 之前，确保传入 `0x1F40` 命中保留区拒绝路径 | 是（Task 3 `test_stringids.py`） | 文档已闭环，待实施验证 |
| RT3-P1-02 | 第三轮查出：上游 `exfat_put_tree` 对 0 字节文件仍分配 1 簇且写非零 `FirstCluster`，违反 exFAT 规范；同时 Plan 漏列 V3c 且 V5 到 V10 位于冻结之后 | P1 | 是 | 第 1.2、9.9、13.3 节 | Task 5 Step 1、Step 4、Step 5 | 修补 `build_r31_card.py` 中 `len(val) == 0` 逻辑（`cluster=0, flags=0x01`）；V3b 与 V3c 均升为必填项；V5 到 V10 与 `docs/manual-verification.md` 前移至 Task 5 Step 5（Task 6 冻结之前） | 是（Task 5 `fsck.exfat -v` 与 V3b/V3c/V5 到 V10） | 文档已闭环，待实测验证 |
| RT3-P1-03 | 第三轮查出：漏列 `test_gui_controller.py:559, 412, 715` 双参调用与 `test_gui_data.py:793` `FileNotFoundError` 崩溃点 | P1 | 是 | 第 9.8 节 | Task 7 Step 1 | 全部补入精确行号与联动修改（含 `_fake_repo` 18 处解包与 `test_gui_data.py:793` 先建目录） | 是（Task 7 GUI pytest） | 文档已闭环，待实施验证 |
| RT3-P2-01 | 第三轮查出：多处精确行号与数字偏差（`README.md:101, 103`、`release-manifest.json:38`、`envelope.py:44-45`、24 个测试文件、`PROBE_SITES` 原 8 位点、链 6 位点、`test_rules.py` 8 个键、`test_smoke.py:53-60`） | P2 | 是 | 第 2.1、6.2、9.5 到 9.8、13.1、13.3、14 节 | Task 4、5、6、7、8 | 逐一对照实际源码修正全部行号、计数与回滚表述 | 否（静态核对已完成） | 文档已闭环 |
| RT3-P2-02 | 第三轮查出：Task 8 Step 4 `res.result.get("summary")` 键不存在返回 `None`，且 Step 4/5 缺显式 `git add` 与 `git commit` 代码块 | P2 | 是 | 无需改动 | Task 8 Step 3 与 Step 4 | 改为打印 `len(res.result["checks"])` 与 `res.result["error"]`，并补齐显式 `git add` / `git commit` 命令 | 是（Task 8 实跑） | 文档已闭环，待实施验证 |

闭环统计：34 项问题中，27 项已在最终设计方案和实施计划中完成精确文档修复（待实施期代码落地与测试验证），7 项属于无法由静态分析消除或必须经实机/本机实跑验证的客观事项，全部无降级、无隐藏地转入第 4 节剩余风险清单。当前文档与计划中不存在未解决的 P0 或 P1 文本缺陷。

---

## 二、设计方案一致性检查

对照全部已证实技术事实对 `docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`（742 行）完成最终八维核查：

1. 架构描述正确（通过）：准确区分当前已整合底座为 `v71.7-r17`（`fe56c7e5`），目标为 `v71.7-r31` No-Fenestra Pure EL1（`a2bd99b4` / `ee81d180`，`04.16.p0`，Build ID `0xB99C5FF2`，MAIN `34ab1a4d...`），完整记录去框架后的纯 EL1 布局、12 条原生菜单 RAM 初始化补丁、6 个子视图扩展菜单与安全旁路机制。
2. 原版固件行为理解正确（通过）：准确描述三套地址映射（ROM `.text`/`.rodata`、初始化 `.data` RAM 副本、`.bss` 与启动拷贝终点 `0x40C00000`），准确反映 `0x4032E130`、`0x403DB694`、`0x403AF53C`、`0x40D60EC8`、`0x40F3E78C`/`0x40F3D814`、`0x4032E244` 分类表与 `0x4032E258` 既有越界行为。
3. 地址及 Hook 设计正确（通过）：全部关键地址（`0x401EC470`、`0x401FDE38`、`0x4019F020`、`0x401EC150`、`0x4019FB10`、`0x40A32000..0x40A37024`、`0x40951510`、`0x44F6C330`、`0xA1171B090`）、32 个 SPAF 直通桩剔除及三处多 Hook 链均经反汇编与 Unicorn 实测印证。
4. 补丁实现关系完整（通过）：全量两两字节冲突、228 个 ROM 被调函数间接扫描、1,451 个 RAM 引用交集扫描、`0xEB2A01` 身份归类边界以及 `0x44F64B40` 分类表零区依赖均已纳入方案。
5. 功能依赖及功能关联完整（通过）：涵盖 `cardslot` 读写栈深与 `dc civac -> dc ivac` 缓存一致性证明、`live_dcf_dir_filter` 隔离性、`g1`/`g2` 菜单与 NVRAM DSID 隔离、FontCJK 字形覆盖，以及 SoundTask 三项边缘交互（`exp_signal_epoch`、`m2_restore_for_audio()`、Cxx 尾音 `M2_BUSY` 竞态）。
6. 冲突解决方式明确（通过）：C1 到 C10 全部给出唯一可执行解法，且采纳第二轮与第三轮全部纠偏（`z8cardwav.stack.pack`、`g.read_bytes`、`_Reconciler.decide` 精确位置、`build_r31_card.py`、`R31_ID_CLAIMS` 判定顺序）。
7. 不存在前后矛盾的设计（通过）：第 1 到 16 节在版本号、计数（24 份测试、`PROBE_SITES` 原 8 后 9、链 6 位点、`applied["cardwav"] == 29`、31 项 GUI 功能、`test_rules.py` 8 个键）、测试项（V1 到 V4 含 V3b/V3c、V5 到 V10、D1 到 D7）与步骤顺序上全部一致；只读样式检查确认全文无加粗标记、无破折号且无禁用词。
8. 不存在隐瞒未验证关键假设（通过）：第 1.4、6.5、8、12、15 节均显式列出本机源码复现（U1）与上游 r31 未经真机验证（RA1）等未证实前提，无任何静默假设。

---

## 三、实施计划一致性检查

对 `docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`（737 行）完成最终七维核查：

1. 覆盖全部必要修改（通过）：覆盖主流程代码、辅助脚本路径清理（`AUD-P3-01`）、纯 Python 建卡工具 `build_r31_card.py`、对账表 48 减至 16 条与保留项文案修复、GUI 与打包脚本、中英文发布文档、`docs/manual-verification.md`、`docs/plan-device-stages.md` 以及全部受影响的测试文件与精确行号。
2. 与设计方案完全一致（通过）：Task 1 到 Task 8 与设计方案 9.9 节的阶段顺序（关卡一 -> `liveguard` / `menus` / `compose` / `stringids` -> `05.01.p1` 合成 -> `smoke` 与 V1 到 V4 含 V3b/V3c -> `docs/manual-verification.md` 与 V5 到 V10 交互门禁 -> 两轮冻结与同步 `v3` 假清单 -> GUI 改造 -> 全量回归、套件自验、`docs/plan-device-stages.md`、原厂长度第一回退包与真机交接）逐一对齐，无顺序分歧。
3. 修改顺序符合依赖关系（通过）：Task 2 独立单测不再依赖未就绪的 `compose()`，依赖 `composed` 的 `test_liveguard.py` 与 `test_nraw.py` 安排在 Task 3 完成后执行；Task 6 同步 3 份 GUI 测试假清单至 `v3`，消除 Task 6 到 Task 7 的跨任务测试断裂；V5 到 V10 交互核验位于冻结与 GUI 打包之前，避免固件缺陷造成返工。
4. 每个关键步骤具有明确完成标准（通过）：全部 8 个任务均有可执行的测试命令、精确断言数值（SHA-256、Build ID、计数、`fsck.exfat -v` 退出码 0、`boot_phase`、独立解封校验）以及匹配的 `git add` / `git commit` 代码块。
5. 高风险修改具备对应验证手段（通过）：底座复现设 Task 1 硬止损门禁；`liveguard` 设 `0xA03BD062C` 防漂移与不打桩 Unicorn 测试；32 钩剔除设 8 组 24 字签名精确计数测试；`_Reconciler.decide` 设 `0xEB2A01` 与幂等桶共存单测；`build_r31_card.py` 设 0 字节文件边界与 `fsck.exfat -v` 校验；第一回退包设 `validate_firmware` 与 `boot_smoke` 双重验证。
6. 具备完整回归与组合测试（通过）：覆盖静态审计、全量单元测试、双跑逐字节一致、无卡旁路 V1/V2、带空目录卡激活 V3/V4、`SAFE.FLAG` 旁路 V3b、老卡兼容 V3c、交互菜单 V5 到 V10、CLI 套件自验、Windows exe 独立 `--verify-bundle` 自检以及真机 D1 到 D7（含 D3/D5 三项 SoundTask 专项观察）。
7. 失败处理与回滚机制明确（通过）：独立分支或 worktree 隔离、保留 `f2c4ef92` 回退点与 `build/base-r17/`、Task 1 失败即停规则、先刷同版本原厂长度 `05.01.p0` 纯 r31 第一回退包再按需降级回已验证 `05.00.p1` 或原厂 `Z_8_0311.bin` 的真机双级回退机制均清晰可执行。

---

## 四、剩余风险清单

以下 7 项风险无法仅通过只读静态分析与内存仿真消除，全部明确保留并绑定对应验证门禁，严禁忽略或静默跳过：

| 风险编号 | 对应问题 | 风险描述 | 严重等级 | 为何无法静态证明 | 绑定控制门禁与应对措施 |
|---|---|---|---|---|---|
| R-01 | AUD-P1-07 / U1 | 本机工具链（`clang-18`、`clang-21`、`/mnt/c/Windows/Fonts/msyh.ttc`）能否从源码逐字节复现上游 r31（MAIN `34ab1a4d...`、包 `f3805d44...`） | 高（门禁阻断） | 前三轮审查均处于只读边界，未实跑 Stage 0 到 Stage 4 编译 | Task 1 关卡一硬止损：哈希不符立刻停止实施，不进入后续任务 |
| R-02 | AUD-P1-07 / RA1 | 上游 `fenestra-z8` V71.7-r31 未经上游作者真机验证（`PUBLICATION.json` 标明 `physical_camera_verified: false`），新增 3 风格 HDF、动态 Zf 颗粒、双管线 S&Q 与 18 个 S&Q 钩子存在未知实机缺陷风险 | 高（用户 Q3 已确认承担） | QEMU 缺少真实传感器、真实 XM6 DSP、真实 IPU 和真实长时间录像写盘 | 真机前保持 `device_verified = false`；准备经双重校验的同版本原厂长度 `05.01.p0` 第一回退包与已验证 `05.00.p1` / `Z_8_0311.bin`；按更新后的 `docs/plan-device-stages.md` 分阶段执行 D1 到 D7，遇异常即停 |
| R-03 | G5 / R4 / R5 | 跨层硬件并发交互：S&Q 与 SPAF 录像并发、PCNNP 五类模型在 r31 下的 IPU 推理、CardWAV 与 `cardslot` 读卡缓存维护在真实硬件 DMA 下的并发行为、以及 `execution_probe` 带卡轮询在 QEMU 中的实际耗时 | 中到高 | 静态代码分析与单函数 Unicorn 仿真无法覆盖多核中断、硬件 DMA、音频时钟与 IPU 运行时序 | QEMU 带卡耗时与挂卡激活由 Task 5 V3/V3b/V3c/V4 实测验证；硬件并发归入 V5 到 V10 及真机 D3 到 D7 实测 |
| R-04 | RT2-P2-01 | 原厂伴随字符串函数 `0x4032E258`（表 `0x439F6978`，每语言仅 `0xC40` B）对全部非 `0xFAD` 扩展 ID 存在 375 处既有越界读（简中/英文可能出现轻微像素偏移，阿拉伯语 `lang=34` 与 `lang=35` 读出正值 ASCII 字节） | 中（上游既有） | 需实机/模拟器菜单渲染目视确认各语言实际排版影响 | V5 到 V10 目视核对中英文菜单排版；如后续需彻底根治，可在 SPAF 桩 `0x40F412A8` 将判断扩展为 `id >= 0xC40 -> 0x70F` |
| R-05 | AUD-P2-02 / RT2-P2-02 / RT2-P2-03 | SoundTask 与 `liveguard` 三项实测代码交互：（1）Live 开启且 `wanted()==0` 时 CardWAV 替换 `args[3]` 抑制快门时刻 `exp_signal_epoch` 确认；（2）冷启动首张实况照片在 `liveguard` 前同步执行 `m2_restore_for_audio()`（4 KiB 栈 + 最高约 868 KiB 堆 + 双卡读盘）；（3）Cxx 连拍尾音切换实况的极窄 `M2_BUSY` 竞态 | 中 | 高度依赖真实相机快门音任务调度与预滚音频状态切换时序 | 纳入真机 D3 与 D5 专项测试用例；若实测冷启动首拍延迟明显，后续可将 `liveguard` 钩位前移至 `0x44F6C314` |
| R-06 | AUD-P3-03 / R8 | Stage 3 FontCJK 依赖项目外的 Windows 宿主机字体 `/mnt/c/Windows/Fonts/msyh.ttc`，换机或系统字体更新可能导致逐字节复现失败 | 低到中 | 外部系统文件不受本仓库 Git 管控 | Task 1 记录该文件大小与 SHA-256 写入 `BASELINE.md`，换机复现失败时可快速归因 |
| R-07 | AUD-P2-07 | SPAF 持久化掩码 `0xA03D49D08/0C` 不随相机 A/B 设置银行拷贝（自 r17 延续） | 低（已知限制） | 属上游 SPAF v36-lite 既有设计范围 | 已在设计方案第 12 节建档，接受现状 |

---

## 五、最终放行结论

最终实施放行审查结论：结论 B（满足明确列出的前置条件后，可以实施）。

### 支持该结论的关键证据

1. 底层可行性与二进制安全性已获多路径独立验证：三轮审查在内存中重建逐字节匹配上游哈希的 r31 镜像（`34ab1a4d...`），完成全流水线合成仿真（`audit_applied` 通过、`replay == image` 为真、`total == 155`、`cross_refs == []`、`ds_audit == []`、`NFP uncovered == 0`），并经 34 组文本链 Unicorn 实测、9 组真实未打桩 r31 `liveguard` Unicorn 实测、228 个 ROM 被调函数扫描、1,451 个 RAM 地址扫描、`cardslot` 缓存一致性证明及 FontCJK 字库映射核对，确认不存在 P0 级架构冲突。
2. 全部文档与计划阻断已修补闭环：第一轮 18 项、第二轮 8 项与第三轮零信任复核新查出的 8 项问题（含 3 项文档/计划 P0 缺陷）均已按统一事实修订入最终设计方案（742 行）与最终实施计划（737 行），两份文档经自动化扫描确认内部一致、相互对齐、行号精确且无过时残留。

### 选择结论 B 而不是结论 A 的诚实边界与前置条件

本结论严格区分「文档与设计已具备开工条件」与「实施前置条件和运行安全已全部证实」。尚未发现问题不等于已经证明不存在问题，具备实施条件也不等于最终固件已经验证安全。在进入实际代码实施及后续推进前，必须依次满足以下四项刚性前置条件：

1. 人工最终批准（开工前）：审阅本放行审查报告及最终版设计方案、实施计划，明确批准启动实施，并确认建立独立工作分支或 git worktree 保留 `f2c4ef92` 回退点。
2. 关卡一硬止损门禁（Task 1 结束、改动任何整合代码之前）：在本机实跑 `from-stock-v71r7/build.py --variant nofenestra` 产出与上游逐字节一致的 MAIN（`34ab1a4d...`）和更新包（`f3805d44...`），并记录宿主机 `msyh.ttc` 哈希；若哈希不符必须立刻停止，不得继续 Task 2 到 Task 8。
3. 仿真双态与人工交互门禁（Task 5 结束、进入 Task 6 冻结之前）：自动化跑通无卡（V1、V2）、带空目录卡激活（V3、V4）、`SAFE.FLAG` 旁路（V3b）与老卡兼容（V3c），所有虚拟卡通过 `fsck.exfat -v` 退出码 0；随后按 `AGENTS.md` 提交 V5 到 V10 按键步骤与预期画面，经用户确认完成交互核验。
4. 真机分阶段门禁（Task 8 刷机前与发布前）：按同步后的 `docs/plan-device-stages.md` 备齐经 `validate_firmware` 与 `boot_smoke` 双重验证的原厂长度 `05.01.p0` 第一回退包及已验证 `05.00.p1` / `Z_8_0311.bin` 回退件；D1 到 D7 全部通过前，`release-manifest.json` 的 `device_verified` 必须保持 `false`，任何中英文文档、套件 README 与 GUI 均严禁声称「已通过真机验证」。

本次最终实施放行审查到此结束并停止。全程未修改任何源代码、配置、构建脚本、固件或 Git 历史，等待您审阅最终方案、最终计划与本放行审查报告并作出是否启动实施的决定。