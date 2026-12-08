# r17 合成产物冻结（P2 Task 15）

日期：2026-12-09。本文件钉死 compose 全流水线的首版产物哈希。
产物由 `z8aio.compose.compose()` 生成（构建细节见其模块文档与
`rules/reconciliation.json`）；双跑逐字节一致已由
`tests/test_compose.py::test_compose_deterministic` 门禁。

## 冻结哈希

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN（build/aio/main.main） | 81,856,277 B | `3674d0141eb4d9ba96e3913912ebad537f3b185cbbd522003bb891a9336949ec` |
| 合成升级包（build/aio/Z_8_AIO_0406p0.bin） | 99,099,685 B | `55de7b7aa74ec320ffad627879691b91613a2d627e8d330a15d9496653a88e63` |
| 报告（build/aio/report.json） | — | 随产物生成，含全部落地/跳过写入清单 |

- Build ID：`0xDB16B036`（Task 14 公式终写）。
- 包长 = 99,051,117（原厂包）+ 48,568（card-wav 追加量，Task 6 实测）。
- 版本身份：04.06.p0（三处 = 底座值幂等；Build ID 为新值）。

## 构成摘要（对账表驱动）

| owner | 落地写入 | 跳过写入 | 说明 |
|---|---|---|---|
| fenestra | 底座（diff 1,3xx 万字节级） | — | reproduce_base 的 P0 固定哈希产物 |
| spaf | 59 | 39 | 落地 = 34 spans + 23 patches + 2 单元；跳过 = 31 钩（字体/UI/system_dispatch/链位）+ 3 身份补丁 + 3 身份 span + Language35 + 链位 span |
| z8aio/chain | 2 | — | 链首 0x4032E130 一个字 + 解栈跳板 32 字节（Task 12） |
| cardwav | 33 | 6 | in_main 31（含 BSS 字段、幂等链首）+ 追加 2；跳过 = 6 条身份字节差 |
| z8aio/identity | 4 | — | 版本三处 + Build ID（Task 14） |

## 已知语义取舍（人工核验清单关联项）

- spaf 字形降级风险（字体族 R4 保 fenestra，menus-r17.md 第 4 条）。
- fenestra AF 单字值重映射不携带（R7，menus-r17.md 第 7 条）。
- 菜单双派发器与勾选页路由（R4 保 fenestra，menus-r17.md 第 8 条）。

## 复现

`uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio'))"`
（依赖：P0 底座产物缓存、card-wav 参考构建缓存、七个钉版子模块。）
