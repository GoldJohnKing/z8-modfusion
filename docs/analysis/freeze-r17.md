# r17 合成产物冻结（P2 Task 15；2026-12-10 独立评审修复重冻结版）

日期：2026-12-10（首版与终审修订版都在 2026-12-09）。本文件固定 compose
全流水线的产物哈希。产物由 `z8aio.compose.compose()` 生成（构建细节
见其模块文档与 `rules/reconciliation.json`）；双跑逐字节一致由
`tests/test_compose.py::test_compose_deterministic` 门禁。

## 独立评审修复内容（本版相对 2026-12-09 终审修订版）

依据 `docs/review/2026-12-09-independent-review.md`，逐项复核结论见
`docs/review/2026-12-10-fix-verification.md`。改动固件字节的只有两项：

1. 字符串 id 换位（H1）。spaf 标题 id 0xCB7 改 0xFAD（fenestra 模块页第 9 页
   序号 75）；card-wav 的 21 个标签 id 由 0xEBA..0xECE 改 0xFAE..0xFC2（第 10 页
   序号 0 到 20）。共 18 处 spaf 触点、5 条 card-wav 单元内指令加表区 1 处。
2. Live 录音保护（H2）。card-wav 单元 m2_api 的 0x44F6C330 由 `ldur w8,[x19,#-0xc]`
   换成 `b 0x40A37000`；0x40A37000 起 36 字节是新跳板（调用 fenestra 的
   runtime 与 wanted，成立则从 m2_api 的返回 0 出口出去）。

其余改动不改固件字节：构建期新增对账覆盖与单写者断言（L3）、启动拷贝终点断言
（L12）、新 id 审计、RAM 别名普查与自有代码落位检查（M5）；空闲窗口上界更正
（L2）；探针未命中清单更正（L1）；DS 审计改区域比对并更正 RAM 指针窗口（L8）；
card-wav id 迁移只改 cmp、add、sub（M3 其一）。

## 终审修订内容（2026-12-09 版相对首版，历史记录）

1. 3137 id 迁移触点 8 → 18（AF blob 内 10 条 cmp 补全，3137-touchpoints.md）。
2. 变长模块尾部横幅 `Ver.04.23.w0` → `Ver.04.06.p0`（identity 终写，
   第六身份位）。
3. N-RAW 快照重映射经等价点跳板恢复（z8aio/nraw，0x40F3D814 →
   0x40A36000，menus-r17.md 第 7 条修订）。
4. 对账表 47 条（身份三处放宽为 range:、新增 Build ID/尾部横幅/
   0x40F3D814 条目、字体族 19 位点与 UI 族 10 位点按位点拆分）。

## 冻结哈希

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN（build/aio/main.main） | 81,856,277 B | `727d82e880c97f449208f1409858944620bbd3f5db9ac520c9807afe6d4f463b` |
| 合成升级包（build/aio/Z_8_AIO_0406p0.bin） | 99,099,685 B | `c38e412710b43bf71504a84a15c18a8c0b19f99b500ad5c16f8f1296e0d9bca2` |
| 报告（build/aio/report.json = build/freeze.json） | — | 随产物生成，含全部落地/幂等/跳过写入清单 |

- Build ID：`0xBD0FEC37`（Task 14 公式终写）。
- 上一版（提交 50dd1db）：MAIN `f4db37c6…`、包 `aeaca267…`、Build ID `0xB1BB1860`。
- 包长 = 99,051,117（原厂包）+ 48,568（card-wav 追加量，Task 6 实测）。
- 版本身份：04.06.p0（三处 + 尾部横幅；Build ID 为新值）。

## 构成摘要（对账表驱动）

| owner | 落地写入 | 幂等写入 | 跳过写入 | 说明 |
|---|---|---|---|---|
| fenestra | 底座（约 1.3 千万字节级差异，以 P0 哈希钉死） | — | — | reproduce_base 的 P0 固定哈希产物 |
| spaf | 53 | 6 | 41 | 落地 = 32 spans + 19 patches + 2 单元；幂等 = 2 条字节等于原厂的 span（group table pointer lane 2/3）+ 4 条补丁（mask_40FDBC7C 与同偏移 span 重复，toggle_hook、mask_literal_A/B 落在 AF blob 内且 blob 已先写同值）；跳过 = 31 钩（字体 19/UI 10/system_dispatch 1/链位 1）+ 2 菜单钩（Task 13 剔除，含 R4 裁决登记）+ 3 身份补丁 + 3 身份 span + Language35 + 链位 span |
| z8aio/chain | 2 | — | — | 链首 0x4032E130 一个字 + 解栈跳板 32 字节（Task 12） |
| z8aio/nraw | 2 | — | — | N-RAW 等价点接管钩 + 十条指令跳板（终审 R7 修正） |
| z8aio/liveguard | 2 | — | — | Live 录音保护：m2_api 钩一个字 + 跳板 36 字节（H2） |
| cardwav | 29 | 4 | 6 | 落地 = in_main 27（含 BSS 字段）+ 追加 2；幂等 = 链首字 1 条（z8aio/chain 已先写同值）+ 身份字节 3 条（fenestra 已写同值）；跳过 = 6 条身份字节差 |
| z8aio/identity | 5 | — | — | 版本三处 + Build ID + 尾部横幅（Task 14 + 终审 C2） |

幂等写入指判定时当前镜像已是同值的写入，字节不变。2026-12-10 起它们从「落地写入」里单列，
`report.json` 按此再生成了一次，固件字节与 Build ID 不变。

## 机器侧验证状态（终审修订后的诚实口径）

- 双跑逐字节一致 ✅（test_compose_deterministic）。
- 差分分解（登记重放 == 合成镜像）✅；单写者与对账覆盖由 compose 每次构建
  执行（48 条对账记录全覆盖落地写入的两两交点）✅。
- 3137 零残留（cmp 族 imm12 + word32，全部 spaf 落地区）✅；旧 id 0xCB7 与
  0xEBA..0xECE 在 spaf、card-wav 落地区零残留 ✅；新 id 审计 ✅。
- Live 录音保护跳板执行级验证（unicorn：桩情形三种，fenestra 真实谓词配合成
  运行时状态七种）✅。
- 启动拷贝终点 0x40C00000 不低于零区内单元与跳板的最高地址 0x40A37024 ✅；
  RAM 别名普查：自有代码不落窗口，跨层交叉引用 0 ✅。
- 独立解封（nikon-fw-key-tool，另一套 XOR/CRC 实现）：5 模块 CRC +
  包 CRC + eg == main+CRC16 + 未选模块与原厂逐字节一致 ✅
  （test_compose_independent_envelope_decode）。
- 引导冒烟（run_native 头 less）：208/208 检查、干净退出、零 panic、
  零 Z8_UNKNOWN、拍摄就绪 ✅（2026-12-10 对本版镜像重跑，smoke-r17.md）。
- 执行证据（断点计数）：链上五级（span 桩/链首/card-wav 桩/spaf 入口/
  解栈跳板）在整机 boot+菜单流中全部命中 ✅（2026-12-10 重跑，smoke-r17.md）。
  nraw 跳板、liveguard 跳板与 arena 为事件驱动位，静置流不命中（unicorn
  执行级测试与人工核验覆盖）。
- 未覆盖（真机专项）：真机升级程序对变长包的接受度（第 1 阶段专项）；
  拍照/录像功能冒烟（待用户确认按键序列，manual-verification B14）。

## 已知语义取舍（人工核验清单关联项）

- 字体族 R4 保 fenestra（menus-r17.md 第 4 条）。spaf 的字体桩是直通，跳过
  无损失；原记的「字形降级风险」没有依据，已撤。
- N-RAW 快照重映射已由等价点跳板恢复（menus-r17.md 第 7 条修订；
  仍列人工核验 B8 观察项）。
- 菜单双派发器与勾选页路由（R4 保 fenestra，menus-r17.md 第 8 条）。
- Live 开启期间自定义 WAV 不发声，由 fenestra 接管（原厂音色或无声；
  menus-r17.md 第 9 条）。
- card-wav 的标签 id 落在 fenestra 模块页第 10 页：卡上带界面的模块达到 11 个
  时会被请求（交付的模块只有 5 个）。

## 复现

`uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio'))"`
（依赖：P0 底座产物缓存、card-wav 参考构建缓存、七个钉版子模块。）

## 真机验证（2026-12-10，用户执行）

真机验证全部通过（变长包刷入 + 全部核验项，见
docs/manual-verification.md 的「验证结果（终）」与
docs/plan-device-stages.md 的「执行结果（终）」）。至此本冻结产物
完成仿真与真机的双重验收。
