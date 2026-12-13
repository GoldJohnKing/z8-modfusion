# 独立技术审计报告第二轮对抗性复核报告

审查日期：2026-12-13。
审查模式：全只读对抗性复核，未修改任何代码与仓库历史。
复核对象：第一轮独立审计报告 `docs/review/2026-12-13-fenestra-r31-integration-independent-audit.md`，以及两份待审文档 `docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 与 `docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`。
最终结论：维持状态 B（有条件通过，修正后可以实施）。

文档约定：下文中的「第一轮」指上述第一轮独立审计报告，「原设计方案」与「原实施计划」分别指上述两条待审文档路径。第一轮问题编号以 `AUD-` 开头，本轮新增问题编号以 `RT2-` 开头。本报告第 6 节和第 7 节取代第一轮报告中被推翻的三条旧建议（`AUD-P1-06`、`AUD-P1-03`、`AUD-P2-01`），作为最终修订依据。

## 0. 复核概述与第一轮独立性评估

本次第二轮复核把第一轮独立技术审计报告本身作为待审查对象，在不改动任何仓库文件、不执行任何会改变工作区状态命令的前提下，针对 16 项最关键技术结论重新回到原始代码、原厂与 r31 二进制镜像和 Unicorn 仿真器建立独立第二证据路径，并主动构造反例。

对第一轮审计独立性的总体评估：第一轮在「代码基线重建」「原厂基础指令反汇编」「r31 写集交叠扫描」和「内存全流水线仿真」四个环节做到了先独立取证再对照原方案，但复核暴露出第一轮在以下四个维度仍受到原方案视野限制，未能彻底跳出原方案框架：

1. 对外围间接调用链和共享 RAM 仅止于写集区间扫描，没有提取 SPAF 与 CardWAV 全部被调 ROM 函数和全部 40 位 RAM 引用做反向碰撞核验，也没有对 `0x4032E130` 三方链和 `liveguard` 做真实 r31 代码的 Unicorn 执行验证。
2. 对原厂字符串伴随函数只查了 `0x4032E244`（分类表 `0x4320A3CC -> 0x44F64B40`），漏查了其余 8 个伴随函数，因而遗漏了 `0x4032E258`（`0x439F6978`）对全部扩展 ID 的越界读取。
3. 对 `cardslot.c` 读到第 225 行即停止，未逐指令验证 `hook_read`/`hook_write` 在 `FILESRV` 上的栈深和 `dc ivac` 缓存一致性；对 SoundTask 未检查 `m2_api` 入口在 `liveguard` 钩位之前的冷启动 `m2_restore_for_audio()` 路径，也未检查 CardWAV Cxx 尾音切换竞态。
4. 对自己提出的修复建议缺少反例验证，导致第一轮有三项核心修复建议（`AUD-P1-06` 推荐 `repack_firmware.py`、`AUD-P1-03` 推荐继续用 GDB `g.rsp` 读 RAM、`AUD-P2-01` 未指定 `_Reconciler.decide` 拦截顺序）存在直接错误或实测反例，同时漏检了多份测试与文档中的必败点。

### 第一轮 16 项关键结论二次核验总表

| 编号 | 第一轮关键结论 | 第二轮独立证据路径与反例尝试 | 核验结果 |
|---|---|---|---|
| V01 | `0x4032E130` 三方链在 r31 合成镜像上栈帧、寄存器和返回路径闭合 | 在内存合成镜像上对 34 组用例（原厂、NFP、SPAF、CardWAV、r31 LUT/Ext/S&Q、r31 落空 `0x1F6E/1F6F`、`0xC40`、`0xFFFF`、`0xFFFFFFFF`）运行 Unicorn 实测 | 确认正确（34/34 零 `x19..x29`/`SP`/`x30` 破坏；补充发现 `0x1F6E/1F6F` 与 `0xFFFFFFFF` 在原厂上界 `0xFFFF` 下落入原厂已有越界查表） |
| V02 | `0x4032DB6C..0x4032E618` 等 9 个 SPAF 伴随字符串桩在 r31 上互不干扰且安全 | 逐一反汇编全部 9 个原厂函数与 `0x40F4123C..0x40F41330` 桩，对 36 语言全量索引测试 | 发现反例（8 个干净，但第 3 个 `0x4032E258` 查 `0x439F6978[lang][id]` 每语言仅 `0xC40` 字节，对 r31/CardWAV/NFP 全部非 `0xFAD` 扩展 ID 越界读出非零及 ASCII 字节） |
| V03 | `liveguard` 更新 `wanted()` 为 `0x4019FB10` 后在 r31 上 ABI 安全且行为等价 | 反汇编 `m2_api` 全函数做寄存器活跃性分析，反汇编 r31 `0x401EC150` 及全部下级函数，并在 Unicorn 中运行未打桩的真实 r31 代码（9 种运行态） | 确认核心 ABI 安全，但发现第一轮遗漏的 2 个真实运行时行为交互（冷启动 `m2_restore_for_audio` 在钩前同步执行；Cxx 尾音 `cxx_enabled` 锁死边缘竞态） |
| V04 | SPAF 与 CardWAV 对 r31 无间接被调函数与共享 RAM 冲突 | 提取 SPAF 192 个 ROM 目标与 113 个 RAM 引用、CardWAV 36 个 ROM 目标与 81 个 RAM 引用，全量对照 r31 写集与 1,257 个 RAM 引用 | 确认正确（仅 2 处精确函数入口命中 `0x403F645C` 与 `0x403EC398`，均已反汇编证明参数不重叠；共享 RAM 仅限双侧只读的原厂音频状态全局） |
| V05 | `cardslot.c` 的 `hook_read`/`hook_write` 缓存维护与 CardWAV 兼容 | 通读 `cardslot.c:203-294`、反汇编 `0x401FE5CC`/`0x401FE934`、追踪 `0x40863B38 -> FILESRV (Task 0x6C)` 与 `0x408BA610 -> 0x402E2B74 (dc civac)` | 确认正确（从第一轮的合理推断提升为静态与缓存一致性已证实，峰值增栈 320 B 仅占 `FILESRV` 8 KiB 栈的 3.9%） |
| V06 | `live_dcf_dir_filter` (`0x4086BD9C`) 不影响 CardWAV `CUSTOM_SOUND` | 读取 `runtime.c:86-93`、反汇编原厂 `0x4086BD5C..0x4086BE08` 并扫描全 ROM 调用者 | 确认正确（仅 `0x4085EF1C` 与 `0x408630A8` 两处 DCF 扫描调用，进入钩前已排除非 `NNNXXXXX` 目录名） |
| V07 | r31 `g1`/`g2`/视频菜单/按键钩子与 SPAF `custom96`/NFP/CardWAV 无交叠 | 核对全部 11 个相关原厂函数边界、菜单项 ID、状态 ID、12 条 RAM 初始化补丁和全部 NVRAM DSID 集合 | 确认正确（所属函数、项 ID、页 ID、DSID 集合两两交集均为空） |
| V08 | 剔除 SPAF 19 个字体钩子后，r31 Stage 3 FontCJK 仍正常渲染 SPAF 与 CardWAV 文本 | 扫描原厂 `Font[2]`/`Font[0]`/`Font[18]` 与 r31 `CJK_EXT_1`/`CJK_EXT_2` 字符映射表，核对 `v68_patch_code.c` 与 SPAF 字体桩 | 确认正确（SPAF 简体中文 10 字全在 `Font[2]`；Slot 1 绑定 `Font[18]` 覆盖英文 `'j'` 及 CardWAV 全部 95 个 ASCII 字符；19 个 SPAF 钩均为传 `x0=xzr` 的空转桩） |
| V09 | r31 `0x409514D8..0x40951538` 与 SPAF 尾收尾 `0x40F4101C` 寄存器安全 | 逐字节比对 r17 与 r31 的 96 字节并反汇编 `0x40F4101C` 及其全部 3 个调用者 | 确认正确（96 字节全等，`w8` 与 `NZCV` 在 `0x40F4101C` 及全部调用者处均为死寄存器） |
| V10 | `AUD-P1-06`：可用 `nikon-fw-key-tool/repack_firmware.py` 或 `z8cardwav.stack.pack` 生成原厂长度 `05.01.p0` 第一回退包 | 逐行读 `repack_firmware.py`、`z8cardwav/envelope.py`、`z8cardwav/stack.py`、`build.py` Stage 4，并在内存中实测封包与 `decrypt_firmware.py` 验包 | 发现错误（`repack_firmware.py` 无法重命名模块 2 且缺 `sig.json`；`Package.replace_eg` 因 `CJK_EXT_2` 破坏 `0xB10000` 零窗而报错；唯有 `z8cardwav.stack.pack` 可用并实测通过） |
| V11 | `AUD-P1-03`：将 `smoke.py` 的 `g.rsp("ma1171b090,18")` 补上 `expect_ok=False` 即可 | 核对 `nikon-z8-lab.c:20520, 22771`、`stream.py`、`virtual_card.py`、`run_native.py` 及上游 r31 实测脚本 `run_nofenestra_qemu.py` | 发现不严谨与重大遗漏（应改用 qtest 直读 `g.read_bytes(0xA1171B090, 24)` 避开 GDB 卡死；另查出 `stream.run` 墙钟重置、读写挂卡污染模板卡、`_validate_card` 顺序与无 MBR 分区绕过 3 项新缺陷） |
| V12 | `AUD-P1-04`：`exfat-inject` 创建空目录的 `fsck.exfat` 合规性为「待验证」 | 在 `/tmp/opencode` 实际运行 `tools/exfat-inject/exfat-inject` 注入空目录并用 `fsck.exfat -n` 与 `inspect_virtual_exfat.py` 检测 | 升级为已证实必败（`exfat-inject` 写 `DataLength=32`，`fsck.exfat` 退出码 4 报错；`embed_fen_card.py` 根本不含修正逻辑；`catalog` 能列出空目录但不报错） |
| V13 | `AUD-P2-01`：在 `_Reconciler.decide` 中对 R4 身份区非 `identity` 写者强制返回 `"skip"` | 在内存 r31 仿真中分别把该判断放在 `cur == w.new` 前后并核对 `test_idempotent_bucket_contents` | 发现反例（若放在 `cur == w.new` 之前会破坏 CardWAV 3 条幂等记录导致 `test_compose.py` 失败；必须放在 `cur == w.new` 之后、`cur == w.old` 之前） |
| V14 | `scripts/build_gui_exe.ps1`、`build_release_kit.py`、`release_firmware.py` 与 `release.py` 核心逻辑无隐藏 r17 耦合 | 通读全部 4 个文件源码 | 确认正确（`build_gui_exe.ps1` 确实全委托 `build_gui_data.py`，仅需注意它自身不执行 `--verify-bundle`；`release.py::_kit_readme` 需同时改第 1818 与 1819 两行） |
| V15 | 第一轮已完整列出原方案与原计划遗漏的全部必败测试 | 全量扫描 `tests/` 全部 25 个文件并在内存 r31 镜像上实测 13 份非 GUI 测试 | 发现明显遗漏（漏掉 `tests/test_identity.py:48-55` 必败、`test_gui_data.py:397-406, 696, 715`、`test_gui_app.py:1072-1077` 禁用词、及计划误指 `test_compose.py` 中不存在的 `0x401FF134`；同时证实其余 13 份测试在 r31 上全部安全） |
| V16 | `rules/reconciliation.json` 与发布文档改动范围清晰 | 逐条核对 `reconciliation.json` 保留项与 `README.md`、`docs/*`、`release-manifest.json` | 发现遗漏（`reconciliation.json` 第 0 条说明文字与 `fenestra_word` 在 r31 下失实，第 1 到 4 及 16 条仍残留 `r17`/`05.00.p1`；`README.md` 英文区、`release-user-guide.md:113`、`release-manifest.json:37`、`manual-verification.md` 均遗漏） |

## 1. 第一轮审计确认正确的关键结论

经独立第二证据路径（Unicorn 实际指令执行、全量被调函数与共享 RAM 扫描、完整源码和反汇编核查）验证，第一轮报告中以下关键结论完全成立（结论等级：已证实）：

1. 架构可行性与无 P0 底层冲突：以 `fenestra-z8` V71.7-r31（`ee81d180`，内部 `04.16.p0`，MAIN `34ab1a4d...`，Build ID `0xB99C5FF2`）为底座，与 SPAF v36-lite、CardWAV v0.1.1、NFP v0.5.1 和 PCNNP 5 模型在代码区、初始化 RAM 别名区、私有 BSS、存储设置间隙、NVRAM DSID、菜单项 ID 与菜单状态 ID 上不存在不可解冲突。
2. `0x4032E130` 三方链 ABI 闭合：34 组 Unicorn 实测覆盖全部 6 个 ID 提供方及边界值，证明 `0x4032E130 -> 0x44F6D0F8 -> 0x40A32040 -> 0x40A35000 -> 0x401EC470 -> 0x401FDE38 -> 0x4032E134` 完整保留 `x19..x29`、`SP` 和 `x30`。
3. `liveguard` 实测 ABI 安全与 `wanted()` 漂移：Unicorn 直接运行未打桩的 r31 `0x4019F020 -> 0x401EC150 -> 0x401EEBB0 -> 0x401EC16C -> 0x401EC1EC -> 0x4019FB10` 通过全部 9 种运行态（含启动前 `[0xA1171B080] == 0`、安全旁路、实况关闭、实况开启且 `wanted == 1`、四种 `wanted == 0` 情况），零活跃寄存器破坏；同时再次确认 `src/z8aio/liveguard.py:41` 的 `0x4019FB08` 与 `tests/test_liveguard.py:29` 的 `0x401EC1BC` 在 r31 均会必败。
4. SPAF 32 处直通桩剔除与 r31 字体和菜单隔离：全量核查证实 19 个字体钩子和 10 个界面循环钩子均为无副作用直通桩，剔除后不改变 SPAF 中文（10/10 位于 `Font[2]`）与 CardWAV 英文及 ASCII（95/95 位于 Slot 1 `Font[18]`）字形渲染；r31 的 `g1`/`g2`/视频菜单/按键钩子与 SPAF `custom96` 在函数和状态层面完全隔离。
5. `nraw` 跳板与 `0x409514D8..0x40951538` 寄存器安全：r31 中 96 字节与 r17 全等，`0x40F4101C` 及全部 3 个调用者均不读取 `w8` 或 `NZCV`。
6. `cardslot` 读写缓存一致性与 `live_dcf_dir_filter` 隔离性：已从第一轮的合理推断补齐完整证明（`FILESRV` 8 KiB 栈仅增 320 B；原厂 `0x408BA610` 在 `o_read` 返回前调用 `0x402E2B74` 做 `dc civac + dsb sy`，确保 `read_bounce` 的 `dc ivac` 零数据丢失；`0x4086BD9C` 仅服务于 2 处 DCF 扫描调用）。
7. r31 `live_shutter_dispatch` 的 `exp_signal_epoch` 交互（`AUD-P2-02`）与 `0xEB2A01` 身份落地异常（`AUD-P2-01` 现象本身）、`tests/test_compose.py:285`、`tests/test_release_tool.py:1424-1444` 及 Task 6 与 Task 7 之间的 `schema v3` 断裂，均经第二路径再次复核属实。
8. 其余 13 份非 GUI 单元测试（`test_nfp_parity`、`test_stringids`、`test_relocate`、`test_chain`、`test_nraw`、`test_ramalias`、`test_rules`、`test_audit`、`test_cardwav_harvest`、`test_spaf_harvest`、`test_fixtures`、`test_windows`、`test_writeset`）及 `scripts/build_gui_exe.ps1`、`build_release_kit.py`、`release_firmware.py` 经第二轮核实可在 r31 上保持兼容。

## 2. 第一轮审计存在证据不足的结论

第一轮报告中，以下 4 项结论当时缺乏直接二进制或运行证据，第二轮复核已完成补证或界定边界：

1. `cardslot.c` 读写钩子与 CardWAV 兼容性：第一轮只读到 `cardslot.c` 第 225 行，将「缓存维护无害」列为合理推断。第二轮通读第 203 到 294 行并反汇编 `0x401FE5CC`/`0x401FE934`/`0x408BA610`/`0x402E2B74`，补齐了栈深与 `dc civac -> dc ivac` 缓存一致性静态证明（结论升格为已证实；硬件 DMA 时序仍归真机 D5）。
2. `exfat-inject` 创建空目录的 exFAT 合规性：第一轮标记为「待验证」。第二轮在 `/tmp/opencode` 实跑 `exfat-inject` 与 `fsck.exfat -n`，证实必然失败（退出码 4，`directory size 32 is not divisible by 131072`），由证据缺口升级为已证实的 P1 缺陷。
3. 非 native `execution_probe` 带卡挂载是否触发 `boot_probe_step`：第一轮笼统标记为「待验证」。第二轮查明底层硬件建模（`nikon-z8-lab.c:20443-20451` 与 `20076-20078`）确实正确设置 `0x17A00044 bit1 = 1`（CFexpress A 在位）和 `0x17A0000C bit0 = 1`（SD B 空槽），但暴露出 `execution_probe` 使用 `stream.run(g, 10, None)` 墙钟切片反复重置 `phase = 0` 且无 `boot_phase` 轮询循环的设计缺陷。
4. 原厂长度 `05.01.p0` 回退包实际可封包性：第一轮未验证任何封包工具代码便给出替代建议。第二轮在内存中实测 `z8cardwav.stack.pack` 并通过 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 独立验包，证实只有 `z8cardwav.stack.pack` 一条路径可行且产出精确 99,051,117 B（SHA-256 `1ce37e6db920ab4dafdfeb7286676c84f7a330e3baa5f0cf289061ac14c40b5d`）。

## 3. 第一轮审计存在错误或不严谨的结论

第二轮复核直接推翻或纠正了第一轮审计报告自身的 5 处错误或不严谨之处：

1. 第一轮 `AUD-P1-06` 修正建议错误：第一轮建议调用 `nikon-fw-key-tool/repack_firmware.py`（或 `z8cardwav.stack.pack`）封装原厂长度 `05.01.p0` 第一回退包。第二轮逐行核对 `nikon-fw-key-tool/repack_firmware.py:176-254` 证实该工具不支持修改模块目录 `body[112:128]` 中的模块名（会保留 `eg2070_0311b0.bi` 或 `eg2070_0416p0.bi`），且强依赖 `build/inputs/` 中不存在的 `--sig sig.json`。此外，`z8cardwav.envelope.Package.replace_eg()`（`envelope.py:93-105`）在 r17 和 r31 上同样必败（`ValueError: Unsupported module directory`），因为 `recover_tables` 假设 `0xB10000..0xB1FFFF` 全零，而 FontCJK `CJK_EXT_2` 填充了其中 52,304 字节。唯一经内存实测可用的方法是直接复用原厂包解码表调用 `z8cardwav.stack.pack(stock_pkg, fb_eg, "eg2070_0501p0.bi")`（或给 `src/z8aio/envelope.py::repack_package` 新增显式开关 `allow_stock_length=True`）。
2. 第一轮 `AUD-P2-01` 修正建议存在反例：第一轮建议在 `_Reconciler.decide` 中对落入 R4 身份区的非 `z8aio/identity` 写者强制返回 `"skip"`，未限定该逻辑与 `if cur == w.new: return "idempotent"` 的先后顺序。第二轮实测反例：若写在 `cur == w.new` 之前，CardWAV 的 3 个幂等身份字节（`0xEB29FD`、`0x14EAA91`、`0x4E04955`）会被改判为 `skipped`，直接打崩 `tests/test_compose.py::test_idempotent_bucket_contents`（`cardwav` 幂等数由 4 降为 1）。正确位置必须在 `if cur == w.new: return "idempotent"` 之后、`if cur == w.old: return "applied"` 之前。
3. 第一轮 `AUD-P1-03` 修正建议不够严谨：第一轮只要求把 `g.rsp("ma1171b090,18")` 改为 `g.rsp("ma1171b090,18", expect_ok=False)`。第二轮核对 `z8-qemu/qemu/nikon-z8-lab.c:20520, 22771` 及上游 r31 测试脚本发现：Z8 全部 1024 MiB DRAM 在物理地址 `0xA00000000` 一对一映射，且 QEMU 源码明确提示 `"the gdbstub wedges in qmp-heavy phases"`。正确做法是统一采用 qtest 直读 `g.read_bytes(0xA1171B090, 24)`（与 `stream.py`、`run_native.py` 及上游 `run_nofenestra_qemu.py:296` 一致），不要再走 GDB `m` 命令。
4. 第一轮对 9 个 SPAF 伴随字符串函数的判断过度乐观：第一轮只检查了 `0x4032E244`（分类表 `0x44F64B40`），据此默认全部 9 个伴随函数对扩展 ID 均干净无误。第二轮逐一拆解全部 9 个函数后发现反例：第 3 个函数 `0x4032E258`（索引 `0x439F6978[lang][id]`）存在真实越界读（详见第 4 节）。
5. 第一轮高估了原计划在 `tests/` 与文档层面的定位完整度：第一轮虽补出了多处必败测试，但自身同样漏掉了 `tests/test_identity.py:48-55`（必败）以及 `test_gui_data.py`、`test_gui_app.py`、`rules/reconciliation.json` 和多份文档中的具体冲突点（详见第 4 节）。

## 4. 第一轮审计遗漏的重要问题

以下 8 项问题均由第二轮对抗性复核首次发现，按严重等级逐一登记。

### 新增 P1 问题（实施前必须修正）

#### 新问题 `RT2-P1-01`：`smoke.py` 带卡测试存在三项未识别的实现级缺陷（墙钟截断重置、模板卡被就地污染、校验顺序与无 MBR 绕过）
- 涉及文件与位置：`src/z8aio/smoke.py:55-68, 217-237`；`z8-qemu/tools/stream.py:28-79`；`z8-qemu/tools/virtual_card.py:8-31`；原实施计划 Task 5 Step 3、Step 4。
- 事实依据（已证实）：
  1. `stream.run(g, 10, None)` 按 10 秒墙钟计时（实测 `-icount shift=0,sleep=on` 墙钟与虚拟时间比约 10:1，每次仅推进约 1 秒虚拟时间），且每次调用都会重置 `phase = 0` 并重建 `service_z8_mcu.Peer` 重发 IRQ 25；`stream.py:73-77` 需要单次调用内推进大于等于 2 秒虚拟时间才能切入菜单态，而 `execution_probe` 没有任何等待 `Z8NfControlState.boot_phase in (2, 3)` 的轮询逻辑（`ext_cfg.c:1216` 卡探测窗口最长可达 3.0 秒虚拟时间）。
  2. `virtual_card.attach` 以可写方式挂载虚拟卡（`guest_writable=True`）。原计划 Task 5 Step 4 用同一份 `build/cards/fen-empty-r31.raw` 依次跑 `boot_smoke`、`execution_probe`（V3）和 `preadlog.so`（V4），第一次启动就会往卡里写出 `NIKON001.DSC`、`DCIM/`、`NIKON/` 和 r31 配置文件，直接破坏后续测试「空 `FENESTRA/`」前置条件。
  3. `smoke.py:55-68` 先检查 `VENV_PY`/`QEMU_BIN` 并执行 `shutil.rmtree(out_dir)`；若 `_validate_card` 不放在函数最前面，非法卡路径测试会在无 QEMU 环境误报或清空已有 `out_dir`。此外 `virtual_card.validate` 允许 MBR 首分区起始 LBA 为 0，会误放行无 MBR 的裸 exFAT 分区镜像。
- 可能后果：V3 冒烟极易因未完成卡挂载而间歇性失败，V4 读卡证据被前一次写入污染，非法卡单测行为与预期不符。
- 修正建议：在 `smoke.py` 中，第一，入口首行先执行 `_validate_card` 并校验 `start_lba >= 1`；第二，用 `g.read_bytes(0xA1171B090, 24)` 读取控制块，并在 6 个链断点全部命中后，以足够长的单次 `stream_run` 或按 `boot_phase in (2, 3)` 轮询循环等待卡探测完成；第三，在测试和 `smoke.py` 中对模板卡复制到 `tmp_path` 后再挂载，严禁直接挂载只读基准卡。

#### 新问题 `RT2-P1-02`：空 `FENESTRA/` 卡制作链已证实必然失败（`exfat-inject` 触发 `fsck.exfat` 退出码 4 且 `embed_fen_card.py` 无修正代码）
- 涉及文件与位置：`tools/exfat-inject/exfat-inject`；`tools-src/exfat-inject/embed_fen_card.py:14-88`；`z8-qemu/tools/inspect_virtual_exfat.py:68-73`；原设计方案 13.3 节；原实施计划 Task 5 Step 4、Task 8 Step 3。
- 事实依据（已证实）：在 `/tmp/opencode` 实跑 `exfat-inject` 注入空目录后，目录项 `ValidDataLength` 与 `DataLength` 均为 `32`（簇大小 `131072`），`fsck.exfat -n` 报 `ERROR: /FENESTRA: directory size 32 is not divisible by 131072` 并返回退出码 4。`embed_fen_card.py` 不含任何修正代码（r17 当时是一次性手工脚本），且写死了 r17 六文件断言。`inspect_virtual_exfat.py::catalog` 虽能列出空目录但不会检出此错误。
- 可能后果：Task 5 Step 4 与 Task 8 Step 3 无法产出合法虚拟卡，阻塞 V3 到 V10。
- 修正建议：直接复用或移植上游 r31 已实现的纯 Python `exfat_put_tree`（`refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/run_nofenestra_qemu.py:101-214`，直接写出 `DataLength = ValidDataLength = cluster_size` 的合规范 exFAT 目录），或给 `embed_fen_card.py` 补全 `DataLength` 与 16 位条目集校验和自动修正并参数化路径与文件断言，且保留 `fsck.exfat -v` 返回 0 作为硬验收。

#### 新问题 `RT2-P1-03`：第一轮遗漏 `tests/test_identity.py:48-55` 及多处 GUI 与发布测试必败点
- 涉及文件与位置：
  - `tests/test_identity.py:48-55, 84-86, 141-146`
  - `tests/test_gui_data.py:29-35, 102, 138, 214, 324-325, 397-406, 442, 696, 715`
  - `tests/test_gui_app.py:56, 505, 517, 523, 625, 939, 975, 991, 1060, 1072-1077, 2019-2023, 2043, 2590`
  - `tests/test_compose.py`（计划 Task 4 误指不存在的 `0x401FF134`）
  - 原实施计划 Task 4、Task 6、Task 7。
- 事实依据（已证实）：
  1. `tests/test_identity.py:48-55` 对 r31 `base_main`（实际 `04.16.p0`）盖章 `"04.06.p0"` 并断言等于 `base_main`，在 r31 上必败；第 84 到 86、141 到 146 行写死 `"05.00"` / `"05.00.p1"`。
  2. `tests/test_gui_data.py:397-406`（`test_build_data_rejects_fenestra_mismatch`）与第 696、715 行参数化用例 `("fenestra", "lut.wlm")` 未在原计划或第一轮列出，删除 `FENESTRA_EXPECTED` 后必败。
  3. `tests/test_gui_app.py:1072-1077` 在 `usage` 与 `flash` 两页显式禁用 `"未实测"`、`"已知限制"`、`"如实说明"`，第 975 行禁用 `"尚未在真机上验证"`，第 991 行断言搜 `"lut"` 恰好命中 2 条，第 2019 到 2023、2043 行假生成往 `FENESTRA` 写 6 个文件与「空目录」自检冲突。
- 可能后果：Task 4、Task 7 按修订前清单执行仍会连续失败。
- 修正建议：将上述精确行号全部纳入 Task 4、Task 6、Task 7 的改动范围与测试验收清单，并删去 Task 4 中对 `tests/test_compose.py` 替换不存在的 `0x401FF134` 的无效指令。

### 新增 P2 问题（需局部设计修正、建档或针对性验证）

#### 新问题 `RT2-P2-01`：原厂伴随字符串函数 `0x4032E258`（表 `0x439F6978`）对全部非 `0xFAD` 扩展 ID 存在真实越界读
- 涉及文件与位置：原厂 `0x4032E258`（调用者 `0x4032B79C` 写入控件字段 `[x20, #0x6C]`）；表 `0x439F6978`（36 语言数组，每语言仅 `0xC40` B）；SPAF 桩 `0x40F412A8`。
- 事实依据（已证实）：`[0xA0281CD5C] == 0xFFFF` 不会钳位小于 `0xFFFF` 的 ID。除 SPAF 桩保护的 `0xFAD`（映射到 `0x70F -> 0`）外，全部扩展 ID 在 `0x4032E258` 均越界读出非零字节：r31 LUT `0x1F40..0x1F4A` 命中 87 处非零（含日、英、繁中，及阿拉伯语 `lang=34` 与 `lang=35` 20 处非法正值 ASCII 字节 `0x2D..0x4D`）；r31 ExtMenu 与 S&Q `0x1F50..0x1F6F` 命中 179 处非零（含日、英、简中、繁中及 `lang=34,35` 56 处 ASCII 字节）；CardWAV `0xFAE..0xFC2` 命中 35 处非零（德语等 10 语种及 `lang=35` 18 处 ASCII 字节）；NFP `0xC41..0xCB1` 命中 74 处非零（含 `lang=35` 52 处指针字节）。
- 产生原因与归属：这是原厂表宽 `0xC40` 与所有上游（NFP、CardWAV、r31）共用扩展 ID 时共同存在的既有问题，并非本次整合新引入。
- 可能后果：正常合法值在 `0` 或 `-16..-1`（微调像素偏移），简中与英文在 r31 上可能产生个别菜单项数像素的轻微排版偏移，阿拉伯语（`lang=34`）与 `lang=35` 读出正值 ASCII（`+45` 到 `+77`）存在明显排版错位风险。
- 修正建议：在设计方案 5.3 与 6.4 节如实建档该既有越界行为；若希望彻底消除，后续可在 `0x40F412A8`（已由 SPAF 钩住）将 `cmp w1, #0xfad` 扩展为 `cmp w1, #0xc40; b.hs -> 0x70f`（单点 2 条指令即可拦截全部 4 方的 375 处越界读），或在当前整合轮次中保持与上游一致并记录已知风险。

#### 新问题 `RT2-P2-02`：冷启动首张实况照片触发 `m2_restore_for_audio()` 在 `liveguard` 之前同步执行（4 KiB 栈与最高约 868 KiB 堆分配及双卡读盘）
- 涉及文件与位置：`refs/z8-card-wav/z8cardwav/firmware/adapter.c:81`（`0x44F6C314..0x44F6C330`）；`src/z8aio/liveguard.py:37-42`。
- 事实依据（已证实）：反汇编 `m2_api` 证实 `0x44F6C320: bl #0x44f6d110`（`m2_restore_for_audio()`，帧长 `0x160` B）位于 `liveguard` 钩位 `0x44F6C330` 之前。当相机冷启动、实况照片已开启且卡上保存了 `M2SND0/1.CFG` 时，第一张实况照片快门会在 `SHTSND`（`Task 0xF6`，4 KiB 栈）上同步完成双卡扫描、配置读盘、两次 WAV 导入和最多约 868 KiB 堆分配，然后才跳到 `0x40A37000` 被 `liveguard` 立刻丢弃。
- 产生原因：该现象从 r17 延续而来，因 `liveguard` 挂在 `p->selected != 0` 判断之后。
- 可能后果：冷启动首张实况照片出现可感知的快门延迟和瞬时堆与读卡尖峰；不会直接崩溃，但在真机 D3 需重点观测。
- 修正建议：在设计方案 6.4 与 11 节记录此冷启动首拍行为，纳入真机 D3 测试项；若真机实测首拍延迟或内存压力不可接受，可把 `liveguard` 钩位前移至 `0x44F6C314`（`m2_restore_for_audio` 之前，仅多一条 `args[3] == 0x40F9D194` 判断）。

#### 新问题 `RT2-P2-03`：CardWAV Cxx 连拍尾音切换窗口下与 `liveguard` 存在低概率 `M2_BUSY` 锁死竞态
- 涉及文件与位置：`refs/z8-card-wav/z8cardwav/firmware/adapter.c:62, 170-197`；`refs/fenestra-z8@ee81d180:.../live_audio_z8.c:87`。
- 事实依据（已证实）：若一次 CardWAV Cxx 连拍在 `wanted(r) == 0` 时启动（`p->cxx_enabled = 1`），结束时 `m2_notice_slot` 置 `p->cxx_tail_pending = 1` 并投递 `cxx_tail_request()`，恰在 SoundTask 调 `m2_api` 前 `wanted(r)` 由 0 变为 1，`liveguard` 会丢弃该尾音请求，导致 `p->cxx_enabled` 与 `p->cxx_tail_pending` 持续保持为 1，此后 `m2_bind_file()` 与 `m2_native_selection()` 均返回 `M2_BUSY`（`m2_composite` 也不清除 `cxx_tail_pending`）。因 `live_audio_z8.c:87` 在 `*0xA02D4CB48 != 1` 时阻止音频 RX 启动，触发窗口极窄。
- 修正建议：记入设计方案已知边缘风险，在真机 D3 与 D5 增加「自定义 WAV 连拍后立刻开启或切换实况照片再进快门音菜单换音」的回归检查。

#### 新问题 `RT2-P2-04`：`rules/reconciliation.json` 保留条目内容失实与多份发布文档遗漏同步点
- 涉及文件与位置：`rules/reconciliation.json` 第 0、1、2、3、4、16 条；`release-manifest.json:37`；`README.md:87, 89`（英文区）；`docs/release-user-guide.md:113, 132`；`docs/manual-verification.md`；`docs/feature-catalog.md`。
- 事实依据（已证实）：
  1. `rules/reconciliation.json` 第 0 条仍写 `"fenestra_word": "17fb4401"`（r31 为 `17faf8d0`）且叙述 `"吸收型...链上没有一方跳到 0x4032E134"`（r31 实际经 `0x401FDE38` 跳 `0x4032E134`，原文字在 r31 上直接错误）；第 1 条残留 `"r17 底座"`，第 2、3、4、16 条残留 `"05.00.p1"`。
  2. `README.md:87, 89` 英文区仍写 `05.00.p1`、`real-device verified`、`z8-modfusion-gui-v1.0.0-win64.exe` 和 `FENESTRA card files`；`docs/release-user-guide.md:113` 仍断言 `"真机验证已经确认这个升级包可以按常规流程刷入"`，第 132 行仍写旧回退包 `Z_8_0406.bin`；`release-manifest.json:37` 仍引用 `docs/analysis/freeze-r17.md`。
  3. 原计划把 `docs/manual-verification.md` 更新推迟到 Task 8 Step 5（真机完成后），但该文档本身是 V5 到 V10 和 D1 到 D7 执行前就要依据的核验清单。
- 修正建议：全部纳入 Task 3、Task 6、Task 8 Step 3 前的同步清单，严禁在 `device_verified = false` 阶段在任何中英文文档残留「已通过真机验证」声明。

#### 新问题 `RT2-P3-01`（信息级）：上游 `refs/fenestra-z8` 存在两份不一致的 `cardslot.c` 副本
- 涉及文件与位置：`refs/fenestra-z8@ee81d180:.../v71r7-nofenestra/work/cardslot_v71r4/cardslot.c`（含 `DRIVE_OVERRIDE @ 0xA1171B068`）对比 `build/cardslot_v71r4/cardslot.c`（无此字段）。
- 事实依据（已证实）：`from-stock-v71r7/build.py` 与 r31 二进制（`0x401FEB60`）均使用 `work/` 版本；不阻碍整合，仅在 Task 1 关卡一复现失败排查时留意。

## 5. 新发现的技术风险汇总

| 编号 | 风险描述 | 等级 | 来源与验证状态 | 控制措施 |
|---|---|---|---|---|
| `NR-1` | `smoke.py` 沿用 GDB `m`、墙钟 10s 反复重置 `stream_run` 且直接读写同一张虚拟卡，导致 V3/V4 误报或状态污染 | P1 | 第二轮代码与日志实测（已证实） | 改用 `g.read_bytes(0xA1171B090, 24)`、增加 `boot_phase` 终态轮询、测试前复制到 `tmp_path`、校验 MBR `start_lba >= 1` |
| `NR-2` | `exfat-inject` 创建空 `FENESTRA/` 目录产出非法 `DataLength=32`（`fsck.exfat` 退出码 4），`embed_fen_card.py` 无修复代码且硬编码 r17 六文件 | P1 | 第二轮 `/tmp/opencode` 实跑（已证实） | 改用纯 Python 规范建卡（参照上游 `exfat_put_tree`）或补齐 `DataLength` 与校验和修正脚本，以 `fsck.exfat -v` 归零为门禁 |
| `NR-3` | 错用 `nikon-fw-key-tool/repack_firmware.py` 或 `z8cardwav.envelope.Package.replace_eg` 封装原厂长度 `05.01.p0` 第一回退包会导致模块名不符或报错失败 | P1 | 第二轮代码与内存实测（已证实） | 锁定使用 `z8cardwav.stack.pack`（或 `envelope.repack_package(..., allow_stock_length=True)`）并用 `decrypt_firmware.py::validate_firmware` 独立验包 |
| `NR-4` | 原厂 `0x4032E258`（`0x439F6978`）对 r31、CardWAV、NFP 全部非 `0xFAD` 扩展 ID 越界读出 375 处非零字节（含阿语与 `lang=35` 非法正值 ASCII） | P2 | 第二轮反汇编与全表扫描（已证实，上游既有） | 写入设计方案已知行为；若需根治可扩展 SPAF `0x40F412A8` 钳位 `id >= 0xC40 -> 0x70F` |
| `NR-5` | 冷启动首张实况照片在 `liveguard` 前同步执行 `m2_restore_for_audio()`（4 KiB 栈与最多约 868 KiB 堆及双卡读盘），以及 Cxx 连拍尾音切实况时的极窄 `M2_BUSY` 竞态 | P2 | 第二轮反汇编与源码追踪（已证实，r17 既有） | 纳入真机 D3/D5 专项观测；若首拍延迟明显可评估将 `liveguard` 钩位前移至 `0x44F6C314` |
| `NR-6` | 在 `_Reconciler.decide` 修复 `0xEB2A01` 时若将 R4 跳过置于 `cur == w.new` 之前，会破坏 3 条 CardWAV 幂等记录 | P2 | 第二轮内存仿真反例（已证实） | 严格限定新逻辑位于 `cur == w.new` 之后、`cur == w.old` 之前 |

## 6. 需要修订的设计方案内容

综合第一轮与第二轮全部已证实证据，在实施前需对 `docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 完成以下修订：

1. 第 5.3 与 6.4 节：
   - 将 NFP v0.5.1 字符串区间更正为 `0xC41..0xCB1`，补记 SPAF `0xC40` 拦截，更新 `stringids.py` 规则（`NFP_ID_CLAIMS = [(0xC41, 0xCB2)]`、新增 `R31_ID_CLAIMS`、增加 CardWAV 分类表 `0x44F64B40` 对 `0x1F40..0x1F6F` 的零区上界断言）。
   - 补记原厂 `0x4032E258`（`0x439F6978`）对全部非 `0xFAD` 扩展 ID 的既有越界读事实及可选根治方案。
   - 补记 SoundTask 三项功能交互：r29 `exp_signal_epoch` 在 `wanted()==0` 时的抑制、`m2_restore_for_audio()` 冷启动首拍同步执行、以及 Cxx 尾音 `cxx_tail_pending` 极窄竞态。
2. 第 6.3 节：如实记录 `0xEB2A01` 在 r31 下落入 `applied["cardwav"]` 的现象，并规定在 `_Reconciler.decide` 中将 R4 身份区非 `identity` 写者跳过逻辑放在 `cur == w.new` 之后、`cur == w.old` 之前。
3. 第 9.1、9.2、9.5、9.6、9.7、9.8 节：
   - 9.1 节补记 Windows 宿主机 `/mnt/c/Windows/Fonts/msyh.ttc` 字体依赖。
   - 9.2 节与 9.8 节补入 `tests/test_liveguard.py:29` 的 `ENGINE_GET_VA` 动态解码（`0x401EC1BC -> 0x401EC150`）。
   - 9.5 节同步更新 `rules/reconciliation.json` 第 0 条 `fenestra_word`（`17faf8d0`）及落空回 `0x4032E134` 的正确描述，并清理第 1、2、3、4、16 条的 `r17`/`05.00.p1` 过时字样。
   - 9.6 节与 9.7 节补充老卡（`05.00.p1`）升级迁移与 `BOOT-Z8.FLAG -> SAFE.FLAG` 变更说明，定稿 GUI 帮助页新功能总数、分组结构与 `device_verified` 状态展示契约（注意避开 `test_gui_app.py:1072-1077` 禁用词或同步更新其断言）。
   - 9.8 节补全 `tests/test_identity.py:48-55, 84-86, 141-146`、`tests/test_compose.py:285-292`、`tests/test_release_tool.py:60-92, 1424-1444` 及 3 份 GUI 测试全部必改行号。
4. 第 13.3、13.4、14 节：
   - 13.3 节将 `Z8NfControlState` 读取改为 qtest `g.read_bytes(0xA1171B090, 24)` 加 `boot_phase` 终态轮询；明确模板卡复制到临时路径后再挂载；废除直接调用旧 `embed_fen_card.py` 的描述，改为采用合规范的空目录建卡工具加 `fsck.exfat -v` 门禁。
   - 13.4 节与 14 节明确原厂长度 `05.01.p0` 第一回退包使用 `z8cardwav.stack.pack`（或带显式标志的 `envelope.repack_package`）生成，并把同步更新 `docs/plan-device-stages.md` 与 `docs/manual-verification.md` 列为刷机前置项。

## 7. 需要修订的实施计划内容

对 `docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` 需按以下 8 项逐任务修订：

1. Task 1：记录宿主机 `/mnt/c/Windows/Fonts/msyh.ttc` 大小与 SHA-256；复现失败排查项注明上游存在 `work/` 与 `build/` 两份 `cardslot.c`（应确认编译 `work/` 版）。
2. Task 2：把 `tests/test_liveguard.py:29` 的 `ENGINE_GET_VA` 改为从 `base_main[FEN_RUNTIME_VA + 8]` 动态解码并断言等于 `0x401EC150`；补一条不打桩直接用真实 r31 `0x401EC150` 与 `0xA1171B080 == 0` 路径的 Unicorn 测试。
3. Task 3：
   - `_Reconciler.decide` 在 `if cur == w.new` 之后、`if cur == w.old` 之前增加 R4 身份区非 `identity` 写者强制跳过，并加单测验证 `0xEB2A01` 进 `skipped` 且 3 个幂等身份字节留在 `idempotent`。
   - `rules/reconciliation.json` 一并修正第 0 条 `fenestra_word` 与非吸收型回原厂说明，以及第 1 到 4、16 条过时版本字样。
   - `src/z8aio/audit/stringids.py` 升级为实质代码修改（`NFP_ID_CLAIMS = [(0xC41, 0xCB2)]`、新增 `R31_ID_CLAIMS`、校验 `0x44F64B40 + 0x1F40..0x1F6F` 全零且低于 `0x44F6C000`）并补单测。
4. Task 4：
   - 补改 `tests/test_identity.py:48-55`（`04.06.p0 -> 04.16.p0`）及第 84 到 86、141 到 146 行。
   - 补改 `tests/test_compose.py:285-292`（断言 `0x403DB694` 与 `0x403AF53C` 为原厂字节），删去计划中对 `test_compose.py` 替换不存在的 `0x401FF134` 的错误说明，新增断言 `applied["cardwav"]` 与 `IDENTITY_SITES` 零交叠。
5. Task 5：
   - `_validate_card` 置于 `boot_smoke` 与 `execution_probe` 首行（早于 `VENV_PY`/`QEMU_BIN` 与 `shutil.rmtree`），增加 `start_lba >= 1`（`start >= 512`）校验。
   - 用 `g.read_bytes(0xA1171B090, 24)` 替代 `g.rsp("ma1171b090,18")`；增加 6 链断点命中后等待 `boot_phase in (2, 3)` 的流式推进循环，避免 10 秒墙钟反复重置导致误判。
   - 拆出独立制卡子步骤：改造 `embed_fen_card.py`（补全 `DataLength` 与校验和修正并参数化）或直接采用纯 Python 规范建卡工具，确保 `fsck.exfat -v` 退出码为 0；所有带卡测试与 V3/V4 均先复制模板卡到临时路径再挂载，避免就地污染。
6. Task 6：
   - 同步修改 `src/z8aio/release.py::_kit_readme` 第 1818 与 1819 两行。
   - 补全 `tests/test_release_tool.py` 的 `_manifest_dict`（第 60 到 92 行）、`test_doc_release_assets_align_kit_dir_and_p1_residuals`（第 1424 到 1444 行，同步 `v1.1.0` 与 r31 12/8 B 新残留数）及全部 `05.00.p1` 硬编码测试。
   - 同步将 `tests/test_gui_data.py:109`、`tests/test_gui_controller.py:38`、`tests/test_gui_app.py:90` 的假清单升至 `v3` 并加入 `device_verified`，消除 Task 6 与 Task 7 之间的测试断裂。
   - 同步更新 `release-manifest.json:37`（`freeze_analysis`）、`README.md:87, 89` 英文区、`docs/release-user-guide.md:113, 132` 及老卡升级指引。
7. Task 7：
   - 逐行覆盖 `tests/test_gui_data.py`（第 29 到 35、102、138、214、297、324 到 325、331、397 到 406、442、696、715、782 到 826 行）、`tests/test_gui_controller.py`（第 19、38 到 39、58、73 到 80、389 到 404、444 到 445、450、690 到 699 行）与 `tests/test_gui_app.py`（第 56、78 到 120、504 到 523、625、939、966 到 1023、1060 到 1077、1368、2019 到 2058、2306 到 2344、2589 到 2590 行）。
   - 明确 `help_window.py` 的 r31 功能总数、分组及 `device_verified=False/True` 双向测试。
8. Task 8：
   - 将 `docs/manual-verification.md` 与 `docs/plan-device-stages.md` 更新提前至 Step 3/Step 4（交互核验与真机刷写之前），并在 D3/D5 中加入 `Live 静音 + CardWAV`、冷启动首张实况照片、以及 `WAV 连拍后切实况` 三项实测。
   - Step 4 明确用 `z8cardwav.stack.pack`（或 `envelope.repack_package(..., allow_stock_length=True)`）封装盖章 `05.01.p0` 后的 `build/base-r31/main.main` 为精确 `99,051,117` B 回退包，经 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 独立验包并跑通 `boot_smoke`。
   - Step 5 注明 `scripts/build_gui_exe.ps1` 自身不调用 `--verify-bundle`，须在打包后单独执行 `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <report> --stock <Z_8_0311.bin>`。

## 8. 对第一轮最终审计结论的评估与最终判断

对第一轮结论的调整：最终审批关卡状态维持状态 B（有条件通过，修正后可以实施），不做降级（无需回到状态 C 重新设计，也不属于缺少核心架构依据的状态 D），也不升级为状态 A。

做出该判断的双重理由：

1. 不降级为 C 或 D 的理由：第二轮用 34 组文本链 Unicorn 执行、9 组真实 r31 代码 `liveguard` Unicorn 执行、全量 228 个 ROM 被调函数扫描、1,451 个 RAM 地址交集扫描、`cardslot` 缓存一致性证明、`g1`/`g2` 与 FontCJK 隔离证明，从独立第二路径进一步夯实了架构可行性，未发现任何足以推翻方案 A 的 P0 架构阻断。
2. 维持状态 B 且提高准入门槛的理由：第二轮不仅全部复现了第一轮的 7 项 P1 问题，还发现了 3 项新的 P1 级实施阻断（`smoke.py` 墙钟截断重置与模板卡污染、`exfat-inject` 空目录实测 `fsck.exfat` 退出码 4 必败、`tests/test_identity.py:48-55` 等大批量必败测试），并纠正了第一轮自身 3 条会直接踩坑的错误或不严谨修复建议（`repack_firmware.py` 不可用、GDB `m` 应换 qtest `g.read_bytes`、`_Reconciler.decide` 放置位置反例）。

最终准入判断：当前仍不建议立即进入代码实施阶段。请先依据本第二轮复核报告的第 6 节和第 7 节（取代第一轮中已被纠正的 3 条旧建议）修订《整合设计方案》和《整合实施计划》，完成一轮快速的修订稿核对并获明确批准后，再按关卡一启动实施。
