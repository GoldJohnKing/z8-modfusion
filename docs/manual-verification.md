# 人工核验清单（z8-qemu 与真机通用）

日期：2026-12-09。被测产物：`build/aio/main.main` 与
`build/aio/Z_8_AIO_0406p0.bin`（SHA-256 见 `docs/analysis/freeze-r17.md`，
Build ID `0xDB16B036`）。

按本仓 AGENTS.md 规则：以下凡涉及菜单导航、按键、快门的验证，先由
用户在 z8-qemu Web 控制端口人工操作，或确认固定按键序列后由代理
执行。逐项记录「通过 / 异常（附现象）」。

## A. 机器侧前置（已自动完成，列作背景）

| 项 | 结果 | 出处 |
|---|---|---|
| 引导冒烟 208 项检查全过、零 panic、零 Z8_UNKNOWN、干净退出、拍摄就绪 | ✅ | smoke-r17.md 第一节 |
| 链上五级执行证据（断点计数：span 桩/链首/card-wav 桩/spaf 入口/解栈跳板在整机流中全部命中） | ✅ | smoke-r17.md 第二节之甲 |
| 双跑冻结、对账覆盖、单写者、3137 零残留、封包独立解包 | ✅ | freeze-r17.md、test_compose.py |
| 0x4032E130 三方链执行级验证（命中/落空路径栈平衡） | ✅ | chain-0x4032e130.md |
| N-RAW 快照重映射恢复（等价点跳板，五值映射执行级验证） | ✅ | menus-r17.md 第 7 条修订 |
| 菜单双派发器回退等价（0x403AF53C 序言重放逐项相等）与行派发 | ✅ | menus-r17.md 第 8 条 |

## B. z8-qemu 交互核验（用户操作或确认序列后代跑）

1. **fenestra 主菜单可达**：MENU 键进主菜单，中文菜单完整显示、
   可导航、可退出（防我方编辑误伤底座功能）。
2. **照片菜单行表共存**：照片菜单出现 spaf 行（「Active subject
   detection options」类条目，custom96 表第 17 行）；行间无空行、无乱码
   标题（行表直落的直接观察）。注意（终审核实）：spaf 修改的是
   custom96 表（96 行 × 44 字节），fenestra 的照片菜单行 47 在其自建
   的另一张表——两表分属不同消费方，「共存」按实际显示行为核验。
3. **spaf 勾选页标题正常（3137 迁移点）**：选中 spaf 行进入勾选页，
   页标题显示 spaf 自带标题文本（id 0xCB7 迁移后的解析）。标题若
   显示为错误字符串或空白，即为 id 残留/迁移回归（构建期断言已挡
   静态面，此处为运行期确认）。
4. **spaf 勾选页字形**：勾选页文字用 fenestra 字形渲染。已知风险：
   字体族 R4 保 fenestra 后 spaf 自选字形/度量不参与（menus-r17.md
   第 4 条）。观察：文字是否可读、有无重叠或截断；异常则按预案升级
   为调用点成链。
5. **勾选即刷新**：切换任一侦测选项，页面立即反映（无需移动光标）。
6. **断电保持**：勾选状态在关机/待机恢复后保持（spaf 的 DS 间隙
   持久化）。
7. **单点 AF 框与侦测框共存**：单点 AF 模式下取景器出现 AF 点框 +
   侦测列表框共存、无闪烁、无纯红框（spaf 核心功能）。
8. **N-RAW 画质快照行为观察（终审修正：原「AF 模式行为观察」为功能误标）**：
   N-RAW 画质选择行为正常——Fine 应显示/记录为 High、Basic 为 Normal
   （快照归一化，已由 z8aio/nraw 等价点跳板恢复，见 menus-r17.md
   第 7 条修订）。若 N-RAW 画质标签/记录异常，检查 0x40F3D814 跳板
   与批量路径 0x40F38EA8。AF 行为另作常规观察（spaf blob 的 AF
   重实现为上游自带功能）。
9. **card-wav 快门音类型行**：设定菜单快门音类型行出现 Load WAV
   项；选中后 CUS 标签正常显示（0x4032E130 链的 card-wav 分支，
   含 id 迁移 0xEBA..0xECF 的运行期确认）。
10. **A–E 恢复**：快门音 A–E 各类型可选中且发声正常（card-wav 基线）。
11. **卡上 M2SND 读写**：自定义快门音写入卡（M2SND0/1.CFG）并在
    重启后可读回（card-wav 持久化）。
12. **实况照片双工快门音与 CUS 共存**：实况照片拍摄时 fenestra 的
    双工快门音与 card-wav 自定义声互不干扰（设计文档第 7 节交互项）。
13. **FENESTRA 卡文件落盘**：卡上 `FENESTRA/` 目录六个文件正常
    读取（哈希见附录）；对应功能（胶片模拟/实况照片/LUT/人像/插槽卡）
    可用。
14. **HE 拍照与短录像（机器侧功能冒烟）**：确认
    `docs/analysis/smoke-r17.md` 第二节的方案与按键序列后执行：
    /capture 路线拍一张 + 原生 Movie 模式短录一段 + 回放正常。

## C. 真机核验（分阶段，先过第 0 步问询）

见 `docs/plan-device-stages.md`。B 部全部通过前不启动真机阶段。

## 附录：FENESTRA 卡文件哈希（部署校验用）

| 文件 | 大小 | SHA-256 |
|---|---|---|
| STARTUP-Z8.0 | 64 B | `2ec2832aba51a344eda779c13c4bbab56dde6ac82e270df276de7990cd477636` |
| filmsim.wlm | 32,540 B | `259f58db7f859e808829214675a76a37320e43b0b91706202abfe0eb1dd3817e` |
| livephoto.wlm | 15,860 B | `65a92348b4a963641c21e6674f42347646595ee294007e05d2160f670ba855f8` |
| lut.wlm | 15,624 B | `596e37ccfd957b595500206dd3a22a278c50210bdfd5d6493ac6c4e65eaecee2` |
| portrait.wlm | 7,348 B | `857a234dcafeec087bdcd01d6020f52e8638121e7513ee2b2cc6b78ec52d26b0` |
| slotcard.wlm | 56,552 B | `299a90e8706495d2bb47ba2431de980e93cdc9fa84f7c51d992f3b9176bc5d9f` |

来源：`refs/fenestra-z8/research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/`
（钉版 tag v71.7-r17，提交 fe56c7e）。部署步骤：将六文件原样拷入卡上
`FENESTRA/` 目录。`ZF_GRAIN.BIN` 不在范围（设计文档第 12 节第 8 条）。
