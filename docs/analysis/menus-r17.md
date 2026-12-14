# r17 菜单/钩族交叉分析与处置（P2 实测续篇）

> 历史归档说明：本文是 fenestra-z8 `V71.7-r17` 底座时期的菜单与钩族分析记录。
> 当前 `V71.7-r31` 底座的现行菜单整合与冲突处理实现以 `src/z8aio/menus.py` 为准。
> 文中提及的「r31 整合」「r31 先例」「r31 同款」「r31 实证」指更早期的旧分支整合先例，与当前现行的 `V71.7-r31` 底座无关。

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
`chain-0x4032e130.md`。card-wav 的 id 迁移（δ=+0x35A，迁到 fenestra 模块页第 10 页
序号 0 到 20，2026-12-10 修订）随链完成；spaf 标题 id 同时从 0xCB7 改到 0xFAD，见第 9 条。

### 3. UI 主循环 wait/poll 直通桩族（10 位点）——R4 跳过 spaf（终审核实计数）

0x403FE284/2DC、0x40401264/2B0、0x40507274/2B8、0x40616888/94C、
0x40618B84/BE0（fx_native_ui_wait/poll_native）。r31 整合同族位点的
先例：spaf 侧为纯直通桩（重做原厂序言后跳原厂续行），无功能逻辑，跳过
无损失；成链反而触发双重压栈（r31 二轮评审实证）。保 fenestra 值。

### 4. 字体 enter/leave 族（19 位点，含 line_metrics）——R4 跳过 spaf

0x402EDxxx..0x402EFxxx。这些是 bl 调用点，原厂调的是字体引擎互斥量的上锁
（0x402E5550）、解锁（0x402E5564）和行度量函数（0x4088C620）。spaf 的三个桩入口
（换窗后 0x40A320E8、0x40A32100、0x40A32110）都把上下文指针置 0，然后直接调用或
尾跳同一个原厂函数；改写字体对象的分支因为指针为 0 不执行。所以 spaf 的桩是直通，
跳过它没有功能损失，保 fenestra 的 FontCJK 包装器即可。（2026-12-10 更正：本条原先
写的「spaf 勾选页可能用不上其自选字形，渲染降级风险」没有依据，已删。）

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

### 7. N-RAW 画质快照重映射（0x40F3E78C）——R7 blob 直落 + 等价点跳板恢复（2026-12-09 终审修订）

初判把该位点记为「AF 缓存派发大 span」是功能误标。实测（NFP
v0.5.1 `z8opengate/quality.py` 的 DERIVED + 底座反汇编）：0x40F3E78C
是 NFP opengate-nraw 的 Q3 `derived_update` 位点——捕获能力快照
0x05001261 单项更新的值归一化，映射 {0:0, 1:1, 2:1, 3:0}（拍摄端把
Fine 当 High、Basic 当 Normal）。fenestra 底座在此挂 b 0x40951510
（mov w8,w0; cmp#2→1 / cmp#3→0; str w8,[x19,#0x378]; b 续行）；
批量路径 0x40F38EA8（bl 0x409514d8）是同语义的另一路。

spaf 的 41,680 B AF blob（R7 直落获胜）重写了该区域：fenestra 钩的
原落点 0x40F3E78C 处于 blob 内部不复存在，blob 内写 [x19,#0x378] 的
等价存储点唯一（0x40F3D814，实测扫描确认）。处置（终审修正）：
blob 原样直落 + 等价点接管——0x40F3D814 改写为 b → 0x40A36000 跳板
（spaf 窗空闲区），跳板为底座 0x40951510 十条指令原样拷贝（末条
分支重编码到 blob 续行 0x40F4101C），恢复底座的快照归一化行为
（z8aio/nraw 模块，执行级验证五值映射与 NFP DERIVED 全等）。
批量路径在 blob 外原样保留。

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
  （0x401D2AFC，含 page 2 + w1∈[0x7000,0x9500) 特殊族）相比，
  lite 版把特殊族全部剥除，只剩忠实派发。
- core+0xC8（menu_navigate）→ core+0x558：序言重放 veneer——
  逐字重放 stock 序言 4 指令后 ldr x16/br x16 跳回 stock 本体
  0x403AF54C。除 x16（IP1 暂存）外零副作用。

**8.3 fenestra 处理器完全包含上述行为**：

- menu_page（0x401EC564 → 三跳 veneer → 0x401961F0 序言 + 体
  0x401CCE88）：吸收型重实现。w0==2 且 w1 低 16 位 ∈ [0x7000,0x9500)
  走 fenestra 特殊族（0x705C/0x705D、[0x704A,0x705B]、[0x7100,0x7300)
  等分发）；其余输入忠实表派发（同一页表、同一 96 字节页槽记录、csel 空检查
  与 spaf 同款）；w0>6 返回 0。spaf 用到的页 id 都远小于 0x7000，走
  忠实派发，在这类输入上 fenestra 处理器与 spaf 自己的处理器输出逐位一致。
  menu_page 服务的是页槽记录，不是菜单行表，行表的链路见 8.4。
- menu_navigate（0x401CC7CC）：仅 w0 ∈ [0x7000,0x9500)（判定是
  (w0 减 0x7000) 右移 8 位后不大于 0x24，上界等于
  FX_NATIVE_EXTENSION_PAGE_LIMIT；2026-12-10 第三方复核更正，原记
  [0x7000,0x7400) 是解码错误。fenestra
  照片菜单行导航目标）走特殊路径 br 0x403AD6A4（stock 函数，传
  (w0=2, w1=原目标)）；其余经 0x401D6020 的序言重放 veneer——
  重放指令字与 stock 入口 16 字节逐字相等，ldr x16 字面量即
  0x403AF54C——跳回 stock 本体。该回退 veneer 与 spaf 的
  core+0x558 veneer 同构（同重放、同落点）。

**8.4 spaf 勾选页不依赖两位点上的任何 spaf 代码**（2026-12-09 终审修订：
原文把 custom96 表与 menu_page 访问器的 96 字节步长混为一谈，勘误如下）。
勾选页数据流：custom96 行表 span（0x43A99DD8，实测 **96 行 × 44 字节**
= 4,224 B；spaf 插入行在第 17 行 = 字节偏移 748 = 0x43A9A0C4，其行首
字即标题 id 触点）→ 事件指针表（0x43A9AE58，96 项 × 8 字节）→ stock
事件记录（{key, handler}；spaf 行指向原厂已有的 0x43AD2AF0）→ 行事件
处理器 0x403B1BB0 以 `mov w0,#0x68D; b 0x403AF53C` 尾调用
menu_navigate（0x68D 是「进入焦点行子项」的通用命令，不是状态号。
原厂另有 `mov w0,#状态号` 直传的形态，但没有一处传 0x1AB。2026-12-10
第三方复核更正了本句）→ stock 本体经 0x403DBCA8 从运行期页链表
解析目标状态（spaf 勾选页为 0x1AB）→ 按状态号查
0x44D69xxx 记录表（0x60 步长：tag +0x00、callbacks +0x28、page +0x50）
→ spaf 已把 photo/video 两对 callbacks/page 指针改指向勾选页数据区
（0x44D69D08→0x4327A550、0x44D69D30→0x4327A578、0x44D69F48→
0x4327A948、0x44D69F70→0x4327A970，均在 0x43279498..0x4327AA64
span 内）。焦点行的项号 0x33A5 怎样映射到状态 0x1AB 要经运行期填充的
页链表，静态没有追到，列入人工核验。

行表归属（终审核实，2026-12-10 第三方复核更正）：menu_page 访问器
（0x403DB694）返回 `页表[w0] + w1低16位×96`，w1 是页 id，不是行号。页表在
RAM 0xA032B50C8，entry[2] 到 entry[5] 由初始化代码统一装成 0xA028F4CC0
（PAGE_ROOT，96 字节页槽记录表的 RAM 别名，VA 0x44D5FCC0 起，id 自 1
递增）。访问器服务的是页槽记录，不是任何菜单的行表。菜单行表另走一条链路：
页槽记录 +0x50 指向菜单描述符，描述符 +0x10 指向行表，行按 44 字节编址
（原厂消费方代码 0x40508CF4 起：行 = 行表 + 行号×44，读行 +0x18 的项号和 +0x11
的标志）。fenestra 的照片菜单（0x80001003）行 47 在它自建的克隆表
0x4098E074 里。原厂在 [0x40981000,0x40990000) 整段是零。底座把页槽 25 的
+0x50（0xA028F5670）从原描述符 0xA028CC480 改指克隆描述符 0x4098F5D8，
克隆表因此生效；0x4098F5E8 是克隆描述符里的行表字段。spaf 修改的 custom96
表是另一张表：菜单 0x80001200，96 行 × 44 字节，页槽 382 的 +0x50 指向
描述符 0x44D23520，描述符 +0x10 是行表 0x43A99DD8。两张表与四条 custom
state 指针全部与 fenestra 写集零交叠，逐字节直落成立；行号引用错位类风险
（计划重点 4）由「spaf 行数据/事件指针/记录 tag 三者同源直落 + 原厂代码
消费」的结构承担，行为级验证归人工核验 B2/B3 专项。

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
在合成页表条目下返回 0x43A99DD8+17×96 且栈平衡（测试自己把页表
entry[2] 写成 0x43A99DD8，只验证访问器算术在 fenestra 处理器下的忠实性。
真机的 entry[2] 由初始化代码装成 0xA028F4CC0，即 96 字节页槽记录表
PAGE_ROOT，menu_page(2,17) 实际返回页槽 17 的记录）；(2,0x705C) 特殊 id
短路返回 0（不产出表派发垃圾指针）。

**8.7 残留风险与已知差异**。fenestra 回退路径会把 w1 覆写为 w0
（0x401CC7D0 的 mov w1,w0），spaf 独立版不覆写。stock menu_navigate
为单参数函数（事件处理器调用形态 `mov w0,#目标; b 0x403AF53C`，目标可以是
状态号或 0x68D 一类的通用命令，不设
w1，且 fenestra r17 底座真机菜单全部经此回退路径工作），w1 覆写无害。
勾选页完整功能（渲染、勾选、持久化）超出 unicorn 单测能力，列入
P4 冒烟与人工核验清单（「spaf A a17 行可进勾选页」专项）。

## 三、对账表增量

上述 1-7 类处置已写入 `rules/reconciliation.json`（R4 六族 + R7 一条）；
第 8 类两位点经 2026-12-09 修订定为 R4 跳过 spaf（见 8.6），已回填。

## 四、2026-12-10 独立评审后的两项修正

### 9. 字符串 id 相撞（H1）与 Live 录音保护（H2）

**H1**。fenestra 从 0xCB6 起给每个带界面的卡上模块一页 76 个字符串 id。spaf 标题 id
原取 0xCB7，是第 0 页序号 1，即第一个模块第 2 个控件的标签；交付的 5 个模块里 4 个的
第 2 个控件是选项类，打开它的选项页时 fenestra 请求 0xCB7 作页标题，被 spaf 分类器
截走。card-wav 的 [0xEBA,0xECF) 落在第 6、7 页，7 到 8 个模块时同样会被请求。
处置：spaf 改用 0xFAD（第 9 页序号 75，界面从不请求）；card-wav 改用 0xFAE 到 0xFC2
（第 10 页序号 0 到 20，11 个以上带界面模块时才会被请求）。构建期由
`assert_new_ids` 与 `choose_free_id` 复核。依据与证据见 `chain-0x4032e130.md` 第二节、
`3137-touchpoints.md`「目标 id」一节。

**H2**。fenestra 在音频任务分发快门请求的分支（0x40E30E3C）挂了 live_shutter_dispatch
（0x4019F7D0）：请求对象 +0x18 等于原厂回调 0x40F9D194、+8 不大于 1，且 wanted()
（0x4019FB08：Live 开启、照片模式、预滚音频在跑）成立时接管快门声，不跑原厂
prepare/route 脚本。card-wav 的 m2_api 在选中自定义 WAV 时把回调换成自己的回调槽，
fenestra 认不出请求，原厂 START 脚本在录音期间完整执行。
处置（做法一，`src/z8aio/liveguard.py`）：m2_api 在 selected 判非零之后的一条指令
（0x44F6C330）换成跳到 0x40A37000 的跳板。跳板调用 fenestra 的 runtime 与 wanted，
成立就从 m2_api 的返回 0 出口（0x44F6C654）出去，参数与 card-wav 状态都不动，原厂
请求带原厂回调入队，fenestra 照常接管；不成立则重放被换指令回原路径。fenestra 的
字节不动。效果：Live 开启期间听到的是原厂音色（关了 Live 快门音则无声），Live 关闭后
自定义 WAV 照常，与不装 card-wav 时 fenestra 的行为一致。两种做法都不能让自定义 WAV
在 Live 录音期间发声；做法二（让 fenestra 认 card-wav 的回调槽）要改 fenestra 字节，
且只放宽识别会让 card-wav 停在「请求进行中」，之后快门无声，已否决。
执行级验证：`tests/test_liveguard.py`（桩情形三种，加 fenestra 真实谓词配合成运行时
状态的七种）。真机验收见 `plan-device-stages.md`。
