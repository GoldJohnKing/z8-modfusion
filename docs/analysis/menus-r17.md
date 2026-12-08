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

### 8. menu_page（0x403DB694）与 menu_navigate（0x403AF53C）——R4 跳过 spaf（2026-12-09 修订，推翻「待深链」）

初判（2026-12-08）认为两位点需按 Task 12 规格做「双派发器成链」并列为
「待深链」。续作逐指令实测推翻该判断：两位点均无需链，处置为 R4 跳过
spaf 钩保 fenestra，底座零改动。证据链如下。

**8.1 位点形态勘误**。两位点都是 stock 函数入口（非「函数中段指令」）：
0x403DB694 前一条指令（0x403DB690）是上一函数的 ret，0x403DB694 起是
无序言叶子函数 `fx_z8_menu_page`（行数据访问器：cmp w0,#6；页表
0xA032B50C8 按 w0 取 8 字节条目，返回 条目 + (w1&0xffff)×96，w0>6
返回 0）；0x403AF53C 起是 `fx_z8_menu_navigate` 的序言首指令
（str x22,[sp,#-0x30]! 等 4 指令，此前误读为 fmsub）。上游
core-hooks.json 亦标注两钩 kind 均为 function-entry。

**8.2 spaf v36-lite 的两个处理器无 spaf 专属行为**。v36-lite 是 v35
（内含完整 Fenestra 菜单运行时）剥离 Fenestra 的产物（上游 README：
「no Fenestra menu」），因此：

- core+0x0（menu_page）：stock 等价重实现——重放 cmp w0,#6、
  w0>6 → mov x0,xzr; ret（压栈前、栈干净）、w0≤6 经同一页表
  0xA032B50C8 派发并新增空检查（csel）后 ret。与 v35 处理器
  （0x401D2AFC，含 page 2 + w1∈[0x7000,0x7400) 特殊族）相比，
  lite 版把特殊族全部剥除，只剩忠实派发。
- core+0xC8（menu_navigate）→ core+0x558：序言重放 veneer——
  逐字重放 stock 序言 4 指令后 ldr x16/br x16 跳回 stock 本体
  0x403AF54C。除 x16（IP1 暂存）外零副作用。

**8.3 fenestra 处理器完全包含上述行为**：

- menu_page（0x401EC564 → 三跳 veneer → 0x401961F0 序言 + 体
  0x401CCE88）：吸收型重实现。w0==2 且 w1 低 16 位 ∈ [0x7000,0x7400)
  走 fenestra 特殊族（0x705C/0x705D、[0x704A,0x705B]、[0x7100,0x7300)
  等分发）；其余输入忠实表派发（同一页表、同一 96 字节行距、csel 空检查
  与 spaf 同款）；w0>6 返回 0。spaf 行（行号 17，远小于 0x7000）由
  忠实派发服务，与 spaf 自己的处理器输出逐位一致。
- menu_navigate（0x401CC7CC）：仅 w0 ∈ [0x7000,0x7400)（fenestra
  照片菜单行导航目标）走特殊路径 br 0x403AD6A4（stock 函数，传
  (w0=2, w1=原目标)）；其余经 0x401D6020 的序言重放 veneer——
  重放指令字与 stock 入口 16 字节逐字相等，ldr x16 字面量即
  0x403AF54C——跳回 stock 本体。该回退 veneer 与 spaf 的
  core+0x558 veneer 同构（同重放、同落点）。

**8.4 spaf 勾选页不依赖两位点上的任何 spaf 代码**。勾选页数据流：
custom96 行表 span（0x43A99DD8，4,224 B = 44 行，spaf 行插在行 17、
事件指针复用 stock 隐藏 Disable 行的处理器与记录）→ 事件指针表
（0x43A9AE58）→ stock 事件记录（{key, handler, tag} 32 字节条目，
tag 即 custom state id，例如 0x1AB）→ stock 处理器以
`mov w0,#tag; b 0x403AF53C` 尾调用 menu_navigate（实测 0x403B1BB0
形态，tag=0x68D）→ stock 本体 → 按 tag 查 0x44D69xxx 记录表
（0x60 步长：tag +0x00、callbacks +0x28、page +0x50）→ spaf 已把
photo/video 两对 callbacks/page 指针改指向勾选页数据区
（0x44D69D08→0x4327A550、0x44D69D30→0x4327A578、0x44D69F48→
0x4327A948、0x44D69F70→0x4327A970，均在 0x43279498..0x4327AA64
span 内）。全程 stock 代码 + spaf 数据，两位点上的 spaf 处理器
（8.2）换成 fenestra 处理器（8.3）后行为不变。

**8.5 边界实测**（derive_menu_dispositions 机械断言，构建期复验）：
- stock 本体纯净：base 与 stock 在 0x403AF54C..+0x2000、
  0x403DB698..+0x38 逐字节相等（fenestra 回退路径跑的是原厂代码）；
  0x403AD6A4 特殊目标函数与 0x43ACDAF0..0x43AD5770 事件记录区
  fenestra 亦零写入。
- 菜单资产零交叠：fenestra 写集与 8.4 全部资产区间（勾选页数据、
  行表、事件指针表、四条 custom state 指针、事件记录区）零交点。
- spaf 层在两位点各恰一条钩写入（fx_z8_menu_page /
  fx_z8_menu_navigate），剔除后 33 → 31 钩。

**8.6 处置**：两位点跳过 spaf 钩、保 fenestra 钩（R4，同字族形态）。
`src/z8aio/menus.py` 的 derive_menu_dispositions 持有全部结构不变式，
drop_menu_hooks 输出剔钩层；对账表原两条「R2 待深链」改为 R4。
执行级验证（tests/test_menus.py，unicorn）：小 id 导航目标经 fenestra
回退进入 stock 本体时刻的栈与寄存器状态与 stock 直执行序言后逐项
相等；fenestra 特殊目标（0x7050）走特殊路径不进本体；menu_page(2,17)
表派发返回 0x43A99DD8+17×96 且栈平衡；(2,0x705C) 特殊 id 短路返回 0
（不产出表派发垃圾指针）。

**8.7 残留风险与已知差异**。fenestra 回退路径会把 w1 覆写为 w0
（0x401CC7D0 的 mov w1,w0），spaf 独立版不覆写。stock menu_navigate
为单参数函数（事件处理器调用形态 `mov w0,#tag; b 0x403AF53C` 不设
w1，且 fenestra r17 底座真机菜单全部经此回退路径工作），w1 覆写无害。
勾选页完整功能（渲染、勾选、持久化）超出 unicorn 单测能力，列入
P4 冒烟与人工核验清单（「spaf A a17 行可进勾选页」专项）。

## 三、对账表增量

上述 1-7 类处置已写入 `rules/reconciliation.json`（R4 六族 + R7 一条）；
第 8 类两位点经 2026-12-09 修订定为 R4 跳过 spaf（见 8.6），已回填。
