# r17 合成产物冻结（P2 Task 15；2026-12-09 终审修订版）

日期：2026-12-09（首版同日，终审修复后重冻结）。本文件钉死 compose
全流水线的产物哈希。产物由 `z8aio.compose.compose()` 生成（构建细节
见其模块文档与 `rules/reconciliation.json`）；双跑逐字节一致由
`tests/test_compose.py::test_compose_deterministic` 门禁。

## 终审修订内容（本版相对首版）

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
| 合成 MAIN（build/aio/main.main） | 81,856,277 B | `f4db37c61a0e7af202f4a00643a11a2e74b86ee06777b94468f9180dccdcd2c0` |
| 合成升级包（build/aio/Z_8_AIO_0406p0.bin） | 99,099,685 B | `aeaca267bd73c72c1cfd2fc0e42ff8ce18601c32b8432fd0db17029744f67d9a` |
| 报告（build/aio/report.json = build/freeze.json） | — | 随产物生成，含全部落地/跳过写入清单 |

- Build ID：`0xB1BB1860`（Task 14 公式终写）。
- 包长 = 99,051,117（原厂包）+ 48,568（card-wav 追加量，Task 6 实测）。
- 版本身份：04.06.p0（三处 + 尾部横幅；Build ID 为新值）。

## 构成摘要（对账表驱动）

| owner | 落地写入 | 跳过写入 | 说明 |
|---|---|---|---|
| fenestra | 底座（约 1.3 千万字节级差异，以 P0 哈希钉死） | — | reproduce_base 的 P0 固定哈希产物 |
| spaf | 59 | 41 | 落地 = 34 spans + 23 patches + 2 单元；跳过 = 31 钩（字体 19/UI 10/system_dispatch 1/链位 1）+ 2 菜单钩（Task 13 剔除，含 R4 裁决登记）+ 3 身份补丁 + 3 身份 span + Language35 + 链位 span |
| z8aio/chain | 2 | — | 链首 0x4032E130 一个字 + 解栈跳板 32 字节（Task 12） |
| z8aio/nraw | 2 | — | N-RAW 等价点接管钩 + 十条指令跳板（终审 R7 修正） |
| cardwav | 33 | 6 | in_main 31（含 BSS 字段、幂等链首）+ 追加 2；跳过 = 6 条身份字节差 |
| z8aio/identity | 5 | — | 版本三处 + Build ID + 尾部横幅（Task 14 + 终审 C2） |

## 机器侧验证状态（终审修订后的诚实口径）

- 双跑逐字节一致 ✅（test_compose_deterministic）。
- 差分分解（登记重放 == 合成镜像）、单写者（身份/链/R7/横幅/接管位
  白名单）、对账覆盖（落地写入两两交点 47 条全覆盖）✅。
- 3137 零残留（cmp 族 imm12 + word32，全 spaf 落地区）✅。
- 独立解封（nikon-fw-key-tool，另一套 XOR/CRC 实现）：5 模块 CRC +
  包 CRC + eg == main+CRC16 + 未选模块与原厂逐字节一致 ✅
  （test_compose_independent_envelope_decode）。
- 引导冒烟（run_native 头 less）：208/208 检查、干净退出、零 panic、
  零 Z8_UNKNOWN、拍摄就绪 ✅（smoke-r17.md）。
- 执行证据（断点计数）：链上五级（span 桩/链首/card-wav 桩/spaf 入口/
  解栈跳板）在整机 boot+菜单流中全部命中 ✅（smoke-r17.md 第二节）。
  nraw 跳板与 arena 为事件驱动位，静置流不命中（unicorn 执行级测试
  与人工核验覆盖）。
- 未覆盖（真机专项）：真机升级程序对变长包的接受度（第 1 阶段专项）；
  拍照/录像功能冒烟（待用户确认按键序列，manual-verification B14）。

## 已知语义取舍（人工核验清单关联项）

- spaf 字形降级风险（字体族 R4 保 fenestra，menus-r17.md 第 4 条）。
- N-RAW 快照重映射已由等价点跳板恢复（menus-r17.md 第 7 条修订；
  仍列人工核验 B8 观察项）。
- 菜单双派发器与勾选页路由（R4 保 fenestra，menus-r17.md 第 8 条）。

## 复现

`uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio'))"`
（依赖：P0 底座产物缓存、card-wav 参考构建缓存、七个钉版子模块。）
