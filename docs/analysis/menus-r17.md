# r17 菜单/钩族交叉分析与处置（P2 实测续篇）

日期：2026-12-08。本文件记录 Task 8 冲突报告之后对全部剩余冲突位点的逐项
实测与处置判定。写入 `rules/reconciliation.json` 的条目以此为据。

## 一、总体图景

spaf 写入 98 处（33 hooks + 39 spans + 26 patches，去重后）：直落 56、
与底座冲突 42。card-wav 冲突仅链位与身份（全部已有处置）。
**spaf 的两张大菜单表（0x43279498 勾选页数据 5,564 B、0x43A99DD8
custom96 行表 4,224 B）与行表相关 span 均不在冲突列表里——fenestra 未
触碰，直落即可。**「菜单行表重建合成」（R5）的实际需求因此远小于计划
预期；真正的待决项是下述钩族与两个特殊位点。

## 二、逐项处置

### 1. 身份三处（0x410129FC / 0x4164AA90 / 0x44F64954）——R4

spaf 的 span+patch 双写与 card-wav 的逐字节写全部跳过，identity.py 终写
04.06.p0（Task 14）。

### 2. 0x4032E130 链位 ——R2（已完成，Task 12）

hook 与 span 双条目同指一位。三方链已合成并过执行级验证，见
`chain-0x4032e130.md`。card-wav 的 id 迁移（δ=+0x266）随链完成。

### 3. UI 主循环 wait/poll 直通桩族（8 位点）——R4 跳过 spaf

0x403FE284/2DC、0x40401264/2B0、0x40507274/2B8、0x40616888/94C、
0x40618B84/BE0（fx_native_ui_wait/poll_native）。r31 整合同族位点的
先例：spaf 侧为纯直通桩（重做原厂序言后跳原厂续行），无功能逻辑，跳过
无损失；成链反而触发双重压栈（r31 二轮评审实证）。保 fenestra 值。

### 4. 字体 enter/leave 族（16 位点 + line_metrics 1）——R4 跳过 spaf

0x402EDxxx..0x402EFxxx。实测：这些是 **bl 调用点**（stock 为 bl 原厂
字体函数），spaf 改 bl 指向其核心内 stub（nop/adr/zero-args/b 公共
worker 形态），fenestra 改 bl 指向其 FontCJK 包装器（0x401CC314 系，
带 prologue 的完整函数）。处置：保 fenestra（CJK 菜单是底座核心功能，
不可失）；spaf 的字体钩跳过。代价：spaf 勾选页可能用不上其自选字形/
度量——渲染降级风险，列入人工核验清单（「spaf 勾选页文字渲染正常」）。
若核验发现异常，升级为调用点成链（bl 位点成链机制：改写 spaf stub 的
内部调用目标指向 fenestra 包装器，工作量中等）。

### 5. system_dispatch（0x40D60EC8）——R4 跳过 spaf

stock 首指令即函数序言（stp x29,x30,[sp,#-0x60]!）；spaf 钩为「重做
序言后跳 0x40D60ED8」的直通桩（r31 同款），fenestra 为完整吸收型处理
器。r31 实证此类位点成链必双重压栈。跳过 spaf 无功能损失。

### 6. Language35 目录项（0x4327C6B8，8 B）——R4 跳过 spaf

三方指针：stock 0x43279498（原数组原址）、spaf 0x4320E10C（其自称
「byte-identical canonical array」的副本）、fenestra 0x40AEB1E4（其
重建数组）。判定：spaf 的字符串经链式处理器解析（不走该目录），
stock id 在 fenestra 数组与 spaf 副本中内容一致，保 fenestra 指针
零损失。spaf 的 0x43279498 大 span（勾选页数据，覆盖原数组原址）
照常直落——fenestra 的目录已指向自己的副本，不受影响。

### 7. AF 缓存派发大 span（0x40F3911C，41,680 B）——R7 保 spaf

spaf 对 stock 的重复派发器做了等价压缩重实现（数百个
`bl 0x41012C84 + str` 块的紧凑化），唯一 fenestra 重叠在 0x40F3E78C：
fenestra 把该处 stock 的 `str w0,[x19,#0x378]` 换成 b 0x40951510
（值重映射 2→1、3→0 后再存）。spaf 的重实现里调用参数与存储偏移均
不同（w0=0x21c8、str [x19,#0x3E4]），fenestra 的钩无处安放。处置：
spaf blob 原样直落（保其完整性），fenestra 的单字值重映射不携带，
列为已知交互：人工核验加「AF 模式行为观察」项。真机若发现 AF 异常，
按 spaf blob 内等价存储点（0x40F3D814 的 str w?,[x19,#0x378]）重做
该重映射。

### 8. menu_page（0x403DB694）与 menu_navigate（0x403AF53C）——待深链（唯一未决）

实测：
- 0x403DB694 的 stock 字为函数中段指令 `cmp w0,#6`；spaf 处理器
  （core+0x0）以重放 cmp 开头、按 stock RAM 页表（0xA032B50C8）派发
  ——全量重实现；fenestra 处理器（b 0x401EC564 → 0x401CCE84）同为
  全量重实现。spaf 的勾选页依赖此派发器（其 A a16 行选中后经此路由），
  跳过即功能失效；保 fenestra 则 spaf 页不可达。
- 0x403AF53C 的 stock 字为 fmsub；spaf 处理器（core+0xC8，b 进核心
  尾部）、fenestra 处理器（0x401CC7CC，范围检查 + br x2 间接派发）。
  两者的合成同样需要「双全量实现共存」的链设计。

处置方向（下一步实施）：以 Task 12 的机制为模板做「双派发器成链」——
链首指 spaf 处理器；spaf 的「非本方页面」出口（实测 menu_page 的
w0>6 出口在压栈之前，栈干净）重编码为跳 fenestra 处理器；fenestra
的兜底路径原样。需逐出口实测与 unicorn 栈断言，与 0x4032E130 链同规格。

## 三、对账表增量

上述 1-7 类处置已写入 `rules/reconciliation.json`（R4 六族 + R7 一条）；
第 8 类两位点在对账表保留「待深链」占位，合成完成后回填。
