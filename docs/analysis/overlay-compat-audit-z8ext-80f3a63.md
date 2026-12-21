# 叠加层兼容性审计：z8-card-wav 与 z8-single-point-subject-detection 在 z8-extended 80f3a63 底座上

日期：2026-12-21。对象：分支 `feat/z8-extended-integration`，HEAD `369c115`。底座：`build/base-z8ext-c471-80f3a63/main.main`（SHA-256 `fbed84c9…`，Build ID `0xABB06030`，身份 `04.71.p3`）。NFP：`build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2/`（`v050_bundle.bin` SHA-256 `792436d1…`）。

本文只读。没有改代码，没有构建，没有跑测试套件，没有启动 z8-qemu。用到的手段有四种：字节比对，capstone 反汇编，在内存里按设计 4.4 的布局重放一遍合成步骤（不写任何文件），以及 Unicorn 对几段跳板做几十条指令的局部执行。重放和局部执行在 HEAD `5c09d3d` 的输入上做过一遍；`369c115` 只改了文档、回退包脚本和盘点脚本，底座、NFP 包、四个子模块和叠加层模块的字节都没有变，所以结果沿用。静态比对、重放和局部执行在 `369c115` 上都重做了一遍，数字相同。

名词：

- 底座：z8-extended 构建出的 MAIN，里面含重定位后的 NFP v0.5.2。
- 叠加层：ModFusion 在底座之上写入的部分，即 spaf 层、card-wav 层和 `z8aio/` 里各段代码。
- 钩子：把原厂的一条指令换成一条跳转，让执行先进入新增的代码。
- 跳板（shim）：一小段中转代码。它先做新增的事，再重放被换掉的原指令并跳回。
- 前像：写入之前该位置原有的字节。
- bank：z8-extended 给自己每个模块预留的地址区间。
- 对账表：`rules/reconciliation.json`，规定每个冲突位点谁写、谁让。

状态有四种：成立（不改也对），需要调整（要改常量、规则或表），冲突（与底座或 NFP 的字节或区间相撞），未验证（静态分析回答不了）。

## 1. 结论摘要

1. 现有的冲突处理和集成方式在新底座上仍然正确。r32 时期叠加层的 162 条写入里，前像不等于新底座的只有四类：身份位、链首 `0x4032E130`、NFP 的两个窗口（`0x40F3E78C`、`0x4327C6B8`）、r32 的单元窗口。前三类都已有对账处置。
2. 只有一处真正的冲突：r32 的单元窗口 `0x40A32000..0x40A40F00` 现在是 z8-extended 的 bank `af_r113`。设计 4.4 把单元和跳板改放到 MAIN 尾部的四页，这个解法成立。
3. 按设计 4.4 的布局在内存里重放合成：spaf 与 card-wav 的前像核对、五个跳板的形态推导、id 审计、extbank 终检全部通过。文本链、N-RAW、默认全开、连拍修复、Live 保护的跳板经局部执行，结果都符合设计。
4. 不需要新的固件钩子补丁。要改的是 4 个模块里的 9 个地址常量、`menus.py` 的一条校验规则、NFP 的 id 区间和对账表。
5. 对账表草案有两处缺口：少了 `0x4327C6B8` 这一行，身份条目的当事方漏列 spaf 与 card-wav。照草案重建会让构建失败。单写者白名单还要加上可执行映射记录。
6. z8-extended 与 NFP v0.5.2 没有改动 spaf 掩码存储、card-wav 状态区、DS 条目表、序列化表和设置事务函数，也没有在 card-wav 与连拍修复依赖的函数里新增钩子。
7. 未验证三项：尾部四页能否执行（映射记录的消费方没有定位到）；spaf 菜单页与 z8-extended 菜单同时存在时的界面；spaf 的 AF 改写与 z8-extended 对焦策略同时生效。
8. 决策点 6 个，见第 5 节。最要紧的一条是先在真机验证尾部页的执行权限。

## 2. 机制清单与现状

| 节 | 机制 | 状态 |
|---|---|---|
| 2.1 | 三方文本链（`0x4032E130` 与处理器） | 成立 |
| 2.2 | spaf core 与 arena 的换窗 | 冲突 |
| 2.3 | 32 个直通钩子的剔除 | 需要调整 |
| 2.4 | 默认全开跳板 | 需要调整 |
| 2.5 | 扩展拍摄菜单库持久化修复（extbank） | 成立 |
| 2.6 | N-RAW 画质菜单重映射 | 需要调整 |
| 2.7 | Live 录音保护 | 需要调整 |
| 2.8 | 自定义快门声（card-wav 层） | 成立 |
| 2.9 | 可执行映射记录与尾部页 | 未验证 |
| 2.10 | 连拍修复（`0x40F9D06C`） | 需要调整 |
| 2.11 | 字符串 id | 需要调整 |
| 2.12 | 对账表与审计 | 需要调整 |
| 2.13 | 身份层 | 成立 |
| 2.14 | 启动拷贝终点 | 成立 |
| 2.15 | spaf 的 AF 改写与 z8-extended 的对焦功能 | 未验证 |
| 2.16 | 菜单共存 | 未验证 |

合计：成立 5，需要调整 7，冲突 1，未验证 3。

### 2.1 三方文本链（`0x4032E130` 与处理器）

作用与位置。`src/z8aio/chain.py:101` 的 `derive_chain` 从底座字节推导整条链。链首 `0x4032E130` 改成跳往 card-wav 桩 `0x44F6D0F8`。card-wav 桩认 id `0xFAE..0xFC2`，认不出就转 spaf 入口（core+0x40）。spaf 的分类器认迁移后的 `0xFAD` 和 `0xC40`，认不出经解栈跳板进底座的文本处理器。

r32 的假设：底座在 `0x4032E130` 挂一条 b；`0x4032E134` 等于原厂字 `0xD299AB88`（`chain.py:34`）；处理器入口压 0x30 字节的栈帧。

新底座的现状：

- `0x4032E130` 原厂 `d2958909`，底座 `17faffd0`（b `0x401EE070`）。`0x4032E134` 底座 `d299ab88`，等于原厂。
- 处理器 `0x401EE070` 的序言是 `stp x29, x30, [sp, #-0x30]!`。它认 `0x1F40..0x1F4A`（`0x401EE08C`、`0x401EE098`）和 `0x1F50..0x1F6F`（`0x401EE0B0`、`0x401EE0B8`）。落空时在 `0x401EE0E4` 跳到 `0x401FDD80`，那里是 `d2958909`（重放原厂首指令），`0x401FDD84` 是 `1404c0ec`（跳回 `0x4032E134`）。
- 处理器地址由 `derive_chain` 从底座字解出，推导代码不用改。

局部执行（Unicorn，内存里的合成镜像，spaf core 在 `0x44F71000`，跳板在 `0x44F71800`）：

- id `0xC00` 走 35 条指令到达 `0x401EE070`。此时 SP、x0 到 x5、x16、x17、x30、NZCV 与链入口逐一相同。再走 30 条到达 `0x4032E134`，参数和 SP 不变，x30 是调用者的返回地址。
- NFP 的 id `0xC41` 结果相同（35 条、65 条）。
- spaf 的 id `0xFAD` 走 39 条指令回到调用者，SP 复原，w0 为 1。
- z8-extended 自己的 id `0x1F40` 走 37 条指令到达处理器入口，寄存器与链入口相同。随后被处理器接管，再走 107 条回到调用者，SP 复原，x0 是处理器自己的返回值。

字节冲突与处置：`0x4032E130` 上底座、spaf（两段 span）和 card-wav 各有一写。`rules/reconciliation.json:6` 的 R2 条目让 spaf 与 card-wav 的写入跳过，终写者是 `z8aio/chain`。card-wav 的钩字与链首字同值，按幂等登记。这条处置在新底座上不变。

状态：成立。

### 2.2 spaf core 与 arena 的换窗

作用与位置。`src/z8aio/relocate.py:134` 的 `plan_relocation` 选窗，`:238` 的 `relocate` 重编码。

r32 的假设：窗口 `0x40A32000..0x40A40F00` 全零可用（`reconciliation.json:122`）。

新底座的现状：

- 这个区间是 z8-extended 的 bank `module:ai-af/af_r113`（`0x40A32000..0x40A40000`，与原厂有 51,270 字节不同）。r32 的 9 条单元与跳板写入全部落在它里面。按现码 `compose.py:492-493` 的零区约束，这里选不出窗。
- 设计 4.4 的替代布局：core 在 `0x44F71000`（1,552 字节），arena 在 `0x44F72000`（7,600 字节）。跳板分别在 `0x44F71800`、`0x44F71840`、`0x44F71880`、`0x44F74000` 和 `0x44F74200` 起。
- 重放结果：两个单元的落位区全零。自有代码里的分支最远 `0x4DD2864`（77.8 MiB）。外部钩位到跳板最远 76.2 MiB（`0x4032E130` 到 `0x44F6D0F8`）。两者都在 b/bl 的 128 MiB 以内。extbank 要改写的 arena 内 `bl 0x41014524` 换窗后目标不变（`0x44F72424` 处原字 `97028840`）。

一处现有的缺口：`relocate.py` 只重编码 b/bl、movz/movk 和 32 位字面量（`relocate.py:99`、`:179`）。`core_lite.bin` 里有两处 adrp（core+0xD0、+0xDC）和一处 adr（core+0xEC），换窗后它们指向错位。这三处都在被剔除的直通桩里（`menus.py:50` 签名表的 0x0D0、0x0DC、0x0E8 三组），钩子剔除后不可达，r32 也是这样。设计的「自有单元只读审计」不查这一类指令，建议补一条（见第 4 节）。

状态：冲突（r32 窗口被 bank 占用；设计 4.4 已给出解法）。

更正（2026-12-22）：上面说 `core_lite.bin` 里指向单元自身的 adrp、adr 是两处 adrp 加一处 adr，共三条，这个数不对，实际是六条。五条在被剔除的直通桩组里，是 core+0xD0 与 core+0xDC 两条 adrp，以及 core+0xEC、core+0x104、core+0x11C 三条 adr。第六条 core+0x4EC 是 `adr x9`（字节 `49 07 00 10`），在可达代码里。它所在的函数对 id 0xC40 把单元内一张表（core+0x5D4）的地址经 `[x2]` 交给调用方，不向单元里写。adrp 和 adr 按 PC 相对寻址，换窗时指令和目标一起搬到尾部页，重定位之后指向不变，所以「换窗后它们指向错位」这句也不对。这一类指令以计划乙的构建期审计为准（`src/z8aio/audit/units_readonly.py`，裁定 R50）。审计的规则是指向单元内部的 adrp、adr 只允许出现在被剔除的直通桩组里，或者出现在逐字节钉定的位置（core+0x4EC）。第 4 节表格的「单元里的 adrp 与 adr」一行和第 5 节第 5 点沿用了三条这个数，按本段更正。

### 2.3 32 个直通钩子的剔除

作用与位置。`src/z8aio/menus.py:81` 的 `derive_menu_dispositions` 做三项校验，`:189` 的 `drop_passthrough_hooks` 剔除 32 条钩子，只留 `0x4032E130`。

r32 的假设：底座在 `0x403DB694` 起 64 字节、`0x403AF53C` 起 0x2000 字节等于原厂。

新底座的现状：

- `0x403AF53C` 起 0x2000 字节与原厂 0 个字节不同，这一条成立。
- `0x403DB694` 原厂 `7100181f`，底座 `17f77166`（b `0x401B7C2C`）。这是 z8-extended 的 `ext_menu_page_lookup`（`refs/z8-extended/core/pipeline/builder.py:2235`）。现码 `menus.py:96` 的断言会失败。
- 32 个被剔除的位点里 28 个等于原厂，4 个由 z8-extended 占用：`0x403DB694`、`0x40D60EC8`（底座 `17d23488`）、`0x40618B84`（`97edfa01`）、`0x40618BE0`（`97edf7ef`）。spaf 不写它们，没有字节冲突。task-2 报告里目标变了的三处钩位，只有 `0x403DB694` 与 spaf 有关。
- `ext_menu_page_lookup` 只在表号等于 2、项号等于 `0x6F01` 时返回自己的状态块（`0x401B7C2C` 到 `0x401B7C68`），其余情况走原厂逻辑（表 `0xA032B50C8`，每项 0x60 字节）。spaf 的新分组号是 `0x3E7D`，spaf 的数据里没有 `0x6F01`。两把钥匙不同。

状态：需要调整（`menus.py` 的校验规则，设计 4.7 已列）。

### 2.4 默认全开跳板

作用与位置。`src/z8aio/spaf_defaults.py:43`、`:50`、`:57` 的三处钩位是 `0x40F411E8`、`0x40F413B0`、`0x40F41468`，都在 spaf 的 AF 压缩块里。跳板在首次发现两个掩码全 0 时，把照片 `0x5FF`、视频 `0x6F1` 写进 `0xA03D49D08`、`0xA03D49D0C`，最后写标记 `ZAF2`（`spaf_defaults.py:38-39`）。

r32 的假设：钩位、两个字面量（`0x40F41208`、`0x40F414F8`）和两个开关位表（`0x4327A528`、`0x4327A92C`）都是 spaf 自己写入的数据，与底座无关。跳板地址写死为 `0x40A38000`（`:35`）。

新底座的现状：

- 重放里 `derive_spaf_defaults` 通过。
- 局部执行：三个入口首次运行后存储是 `3246415A 000005FF 000006F1`。返回地址正确，SP 与 x30 不变，只改了各自的三个临时寄存器。标记已在时掩码不被改写。
- 底座里对 `0xA03D49CF0..0xA03D49D40` 的引用只有 6 处 64 位字面量，全在原厂代码和表里。z8-extended 与 NFP 没有引用。

状态：需要调整（只改 `SHIM_VA`，设计 4.4 定为 `0x44F74000`）。

### 2.5 扩展拍摄菜单库持久化修复（extbank）

作用与位置。`src/z8aio/extbank.py:56` 起剔除 spaf 的 4 条 carrier 补丁。`:82` 起把保存桩里的 acquire 调用换成 `mov x0, xzr`。

r32 的假设：两条 DS 条目（`0x4400B838`、`0x44013788`，各 0x18 字节）、序列化表和设置事务函数在底座上等于原厂。

新底座的现状：

- `0x4400B838` 与 `0x44013788` 各 0x18 字节等于原厂。序列化表 `0x44DC2E68` 起 3,488 字节、设置事务函数区 `0x410141F0..0x41014600`、条目表 `0x4400A5C0`、组表 `0x440244C8` 都等于原厂。
- 底座里构造 DS 号 `0x0200054B` 的位置与原厂一样是 12 处，`0x02001D76` 是 21 处，z8-extended 与 NFP 没有新增。存储 `0xA03D481C8` 与 `0xA03D702F4` 的引用只在原厂的表里。
- z8-extended 的设置保存在卡上的文件里。对焦选项存 `AFOPT0/1.CFG`（魔数 `ZAF1`，64 字节，`refs/z8-extended/core/include/z8_ai_ui_abi.h:387-392`）。C64 槽位选择由 `c64_save_choice` 交给 `save_sc_sel_cfg` 写卡（`core/runtime/ext_menu/ext_cfg.c:1188-1195`）。提交 `6a54e6d` 的关机前刷新只把待写的槽位选择交给 CPU2 的写卡任务（`ext_cfg.c:2215` 起）。它的 bank 和 NFP 的单元里没有构造这两条 DS 号的指令，也不引用它们的存储。
- 重放里 4 条 carrier 补丁进了 skipped；arena+0x424 的 acquire 位换成 `aa1f03e0`；`assert_extbank_integrity` 通过。

状态：成立。

### 2.6 N-RAW 画质菜单重映射（Q3 处理器 `0x40951510` 与位点 `0x40F3E78C`）

作用与位置。`src/z8aio/nraw.py:32-37`。spaf 的 AF 压缩块（`0x40F3911C` 起 41,680 字节）盖掉了 NFP 的钩位 `0x40F3E78C`。ModFusion 在块内的等价存储点 `0x40F3D814` 挂跳板。跳板是底座处理器的 10 条指令，末条改跳 `0x40F4101C`。

r32 的假设：底座在 `0x40F3E78C` 是 b `0x40951510`，处理器 10 条指令的形态固定。

新底座的现状：

- `0x40F3E78C` 原厂 `b9037a60`，底座 `17e84b61`（b `0x40951510`）。处理器首字 `2a0003e8`，末字 `1417b497`（b `0x40F3E790`），与 r32 相同。
- 压缩块区间里底座与原厂只差 4 个字节，就是 `0x40F3E78C..0x40F3E790`。
- 局部执行：跳板对 w0 等于 0、1、2、3 写回 0、1、1、0；w0 等于 4 时原样写回；出口都是 `0x40F4101C`。

状态：需要调整（只改 `NRAW_SHIM_VA`，设计 4.4 定为 `0x44F71840`）。

### 2.7 Live 录音保护

作用与位置。`src/z8aio/liveguard.py:39`、`:42-44`。card-wav 的 m2_api 在 `0x44F6C330` 先调底座的 `runtime()` 和 `wanted()`。成立就从返回 0 的出口 `0x44F6C654` 出去，让原厂请求带着原厂回调 `0x40F9D194` 入队。

r32 的假设：`runtime()` 在 `0x4019F020`，`wanted()` 在 `0x4019FB10`。

新底座的现状：

- `runtime()` 仍在 `0x4019F020`。`wanted()` 在 `0x4019FB0C`（`src/z8aio/z8ext_base.py:72`，`llvm-nm` 也是这个地址）。
- 源码 `refs/z8-extended/modules/live-photo/src/audio/live_shutter_z8.c:29-32` 的 7 个条件与 r32 相同：r 非空、未关闭、已请求、crumb_pad 为 0、照片模式（`0xA03BD062C` 为 0）、audio.active、未取消。分派函数（`:252-283`）先用 `photo()`（`:156-162`）认请求，要求请求 +24 处是 `0x40F9D194`、+8 不大于 1，再以 `wanted()` 为前提接管。保护的成立条件与底座的接管条件是同一个函数。
- 重放里把 `FEN_WANTED_VA` 改成 `0x4019FB0C` 后 `derive_liveguard` 通过。
- 局部执行：`wanted()` 返回 0 时回到 `0x44F6C334`，x0 复原，SP 不变。强制返回 1 时到达 `0x44F6C654`，SP 不变。跳板里的两个 bl 会改 x30。m2_api 在入口已把 x30 存进栈帧，出口从栈帧取回（`refs/z8-card-wav/z8cardwav/firmware/adapter.c:79` 起），r32 也是这样。
- 分派钩位 `0x40E30E3C` 的底座字是 `17cdba57`（b `0x4019F798`），r32 底座是 `0x4019F790`。这个地址只出现在 `liveguard.py:8` 的注释里。

状态：需要调整（`FEN_WANTED_VA` 与 `SHIM_VA` 两个常量，加注释）。

### 2.8 自定义快门声（card-wav 层）

作用与位置。构建器是 `refs/z8-card-wav/z8cardwav/builder.py`，收取在 `src/z8aio/harvest/cardwav.py`。就地写入的要点：10 个钩位（`harvest/cardwav.py:37`）、3 个菜单指针（`builder.py:123`）、快门音行表与事件表（`:47-50`）、刷新指针（`:127`）、标签分类表的改指（`:51` 起）、外层类型文字（`:130`）、链位（`:129`）、BSS 尺寸字段（`:122`）、两条内存映射记录（`:118-119`）。追加区是表区和代码单元 `0x44F6C000`。

r32 的假设：这些位点在底座上等于原厂；`0x44F16050` 处的映射记录等于原厂；BSS 字段等于原厂。

新底座的现状：

- 37 条就地写入分三类。28 条的前像等于底座，其中有 `0x401680E8` 的 `00e0080200000000`、`0x43D9EE68` 起三个指针 `78585a40`、声音任务区的 5 个钩位。4 条与底座同值：链位 `0x4032E130` 和身份位的 3 个字节。5 条是身份位的字节冲突（`0x41012A01`、`0x4164AA93`、`0x4164AA96`、`0x44F64957`、`0x44F6495A`），按 R4 跳过。
- 依赖的函数等于原厂。三个播放包装 `0x40E312D8..0x40E31520` 有 0 个字节不同。声音任务函数 `0x40F9C5CC..0x40F9D200` 只有 `0x40F9CB64` 一处不同（见 3.3）。两个拍摄收尾函数 `0x40F746F8`、`0x40F78294` 有 0 个字节不同。
- `0x44F10000..0x44F58BA5` 底座与原厂 0 个字节不同，映射记录的前像成立（见 2.9）。
- card-wav 读卡的目录是 `\CUSTOM_SOUND\`（`firmware/picker.c:62-71`、`:120`）。z8-extended 的卡路径路由只拦 `A:\FWEXT`、`B:\FWEXT` 开头的路径（`core/runtime/cardslot/paths.h:11-16`）。两者互不相干。
- 重放里 37 条就地写入与两段追加区都写入成功，单元末尾的横幅在 `0x44F70708`。

状态：成立。

### 2.9 可执行映射记录与尾部页

作用。card-wav 把 RAM `0xA02AAB050`（文件 VA `0x44F16050`）的记录从 `{1, 15, 0xA02AB5000, 0xA02AB5000, 0}` 改成 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}`（`builder.py:118`），并把只读资源区的终点从 `0x44F64950` 改到 `0x44F6C000`（`:119`）。设计 4.4 再把第一条记录的终点从 `0x44F71000` 延到 `0x44F75000`。

新底座的现状：

- 记录在底座里等于原厂：`01000000 0f000000 0050ab020a000000 0050ab020a000000 0000000000000000`。只读资源区记录是 `0000f244 00000000 | 5049f644 00000000 | 0000f244 00000000 | 02000000 0d000000`。
- 记录的消费方代码没有定位到，设计 U7 也是这个结论。原厂代码的前 `0x1400000` 字节里没有 movz/movk 装出 `0xA02AAB050`，整个镜像里也没有等于它的 64 位字面量。
- z8-extended 的 bank 都在拷贝终点 `0x40C00000` 以下，由启动拷贝进入 RAM，不依赖这类记录。
- 尾部页在 card-wav 的映射之外，在拷贝终点以上。单元能否在那里执行，静态分析回答不了。

状态：未验证（要由真机的执行结果或模拟器的页权限来回答）。

### 2.10 连拍修复（`0x40F9D06C`）

作用与位置。`src/z8aio/cwburst.py:57`、`:77-84`。两道 kind 门换成集合测试跳板，`0x40F9D00C` 还原原厂指令，`0x40F9D06C` 挂释放跳板。

r32 的假设：`0x40F9D00C` 是跳进 card-wav 单元的 b；`0x40F9D06C` 是 `d28e0288`，后面三条不变；状态基址 `0xA04B89594`。

新底座的现状：

- `0x40F9D00C` 与 `0x40F9D06C` 在底座上都等于原厂（`d28e0129`、`d28e0288`）。
- 底座里对 `0xA04B89000..0xA04B8C000` 没有任何引用。z8-extended 读 `0xA03BC7008` 的三处（`0x4019FBBC`、`0x401E7304` 附近、`0x40A15BEC`）都是读取，不写。
- 重放里 `derive_cwburst` 与 `assert_cwburst` 通过。
- 局部执行：kind 取 0 到 39、63、100 和 -1 时，跳板产回的标志位与 `cmp x8, #6` 在成员 6、13、17、21、25 上逐一相同。两道门分别回到 `0x44F6C3DC` 和 `0x44F6C450`。收尾跳板重放 `mov x8, #0x7014` 后回到 `0x40F9D070`。

状态：需要调整（5 个 `SHIM` 常量，设计 4.4 定为 `0x44F74200` 起）。

### 2.11 字符串 id（card-wav 的 `0xFAE..0xFC2` 与 spaf 的 `0xFAD`）

作用与位置。`src/z8aio/audit/stringids.py:38-48`。

新底座的现状：

- `0xFAD` 作为 4 字节整字在原厂和底座里各出现 2 次，位置相同。`choose_free_id` 在新底座上仍选 `0xFAD`。
- NFP v0.5.2 的字符串 id 是 3137 到 3262（`refs/z8-extended/compat/nfp/apply_nfp.py:56`），即 `0xC41` 到 `0xCBE`，3263 是结束项。现码 `stringids.py:41` 的 `NFP_ID_CLAIMS` 还是 v0.5.1 的 `(0xC41, 0xCB2)`。
- z8-extended 的区间 `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F`（盘点表「文本处理器区间」）与 `stringids.py:42` 的 `R31_ID_CLAIMS` 相同，不用新增。
- 底座里新增 5 处「比较立即数不小于 `0xCB6`」的位置：`0x40A4B718` 是 `fp_enroll_copy_roi_slot` 里槽号的循环上界，`0x409C0850` 是字节长度，`0x401F7720` 是像素宽度，`0x40198260` 在 pb_fix37 里和一个 4 字符标记一起比较，`0x41714700` 是数据。没有一处接收文本 id。
- `0xC40`、`0xFAE`、`0xFC2` 与 NFP、z8-extended 的区间两两不相交。

状态：需要调整（`NFP_ID_CLAIMS` 改成 `(0xC41, 0xCC0)`，把结束项也算进去；模块页规则的来历见决策点 3）。

### 2.12 对账表与审计

现表在新底座上仍然需要的条目：`va:0x4032E130`（`reconciliation.json:6`）、`va:0x40F3E78C`（`:162`）、`va:0x40F3D814`（`:208`）、身份三段（`:35`、`:49`、`:63`）、`range:0x4327C6B8-0x4327C6C0`（`:152`）。

必须改的部分：

- `range:0x40A32000-0x40A40F00`（`:122`）换成尾部页的区间。
- `range:0x44F70708-0x44F70715`（`:194`）换成 `0x44F74FF3..0x44F75000`。
- 新增 `0x44F16050` 起 32 字节的条目。设计 4.7 已列。
- 单写者白名单 `SANCTIONED_MULTI_WRITERS`（`src/z8aio/compose.py:159`）要加上这条记录的终点字段。card-wav 写一遍，尾部层再写一遍，两个写入方都在 applied 里。设计 4.5 和 4.7 没有提这一条。

草案 `docs/analysis/reconciliation-z8ext-c471-draft.md` 的两处缺口：

- spaf 的 Language35 目录项补丁（`0x4327C6B8`，8 字节）在新底座上与 NFP 的窗口「shared language directory 35」相交。底座是 `0x40A80000`，spaf 要写 `0x43279498`。按现表是 R4 跳过。草案没有这一行。没有它，`_Reconciler.decide`（`compose.py:349`）会报「has no reconciliation entry」，构建失败。
- 身份三段的条目，草案的各方只写了 z8ext 与身份层。`decide` 要求写入方在条目的当事方名单里，否则报错。spaf 与 card-wav 的身份写入都落到这三段，名单必须保留它们。

状态：需要调整。

### 2.13 身份层

新底座的现状：

- `0x410129FC` 的 12 字节是 `08868652 c8e5a672 29068052`，即 04.71 的编码，公式与 `src/z8aio/identity.py` 相同。`0x4164AA90` 与 `0x44F64954` 是 `04.71.p3\0`。
- `0x410129D0` 的 CRC16 邻域字是 `d2ffff17`，与原厂相同。
- 按 `identity.py` 的公式重算底座的 Build ID 得 `0xABB06030`，等于实际值。
- 重放里 `stamp_identity` 在长 `0x4E15000` 的合成镜像上通过，尾部横幅是 `Ver.05.01.p1\0`。
- card-wav 单元里没有指令引用它自带的横幅 `0x44F70708`。单元里 11 处 adrp+add 指向 `0x44F70000` 页，偏移是 0x538、0x545、0x55F、0x570、0x5B2、0x5E2、0x610、0x638、0x65C、0x686、0x6E0，不含横幅的 0x708。设计 4.4 去掉这段横幅不影响 card-wav。

状态：成立。

### 2.14 启动拷贝终点

新底座的现状：`0x41184D8C` 的两条指令是 `d2800008`、`f2a81808`，把 `0x40C00000` 装进 x8，与 r32 相同（原厂是 `d29f1e08`、`f2a81168`，装 `0x408BF8F0`）。尾部页在拷贝终点以上原地执行。`assert_copy_end`（`compose.py:241`）的语义要按设计 4.4 改，`copy_end_unchanged`（`:229`）保留。

状态：成立（语义调整已在设计里）。

### 2.15 spaf 的 AF 改写与 z8-extended 的对焦功能

静态结果：

- z8-extended 的 bank 和 NFP 的单元里，没有一条 b/bl 进入 spaf 改写的区间。进入 AF 压缩块的分支共 28 条，27 条来自原厂代码，1 条是 `menu_aux` 里字节表 `help_for_row.ids`（`0x40A7937C`）被误判成指令。也没有 movz/movk 或 64 位字面量指向这些区间。
- z8-extended 的 AI-AF 与人脸优先钩位（`builder.py:2235-2313`）都不在 card-wav、连拍修复和 Live 保护依赖的位点与函数里（见 2.8、2.10、3.3）。
- z8-extended 和 NFP 改动的 AF 显示数据在别处：对焦点点位表 `0x43A21A70` 起（`modules/portrait-video/tools/z8_video_layout.py:12`），NFP 的 focus-point grid 记录 `0x44EB74A8` 起。spaf 重定向的 39 张跳转表 `0x44EC94B0` 起 11,584 字节在底座上等于原厂。

静态回答不了的：spaf 改了 AF 区域类型的分派（`0x40F18DDC`、`0x40FDBC7C` 等 20 多处掩码补丁），z8-extended 的 Hook B1、SubjectPolicy、飞鸟雷达和人脸优先在同一套 AF 流程上做选择。两者同时生效时的行为要看真机（设计 D8 已列这个场景）。

状态：未验证。

### 2.16 菜单共存

静态结果：

- spaf 的菜单写入位点在底座上都等于原厂：`0x40518500..0x4051AC00`、`0x44D69D00..0x44D69F80`、`0x44D54FE8`、`0x43279498` 起 5,564 字节、`0x43A99DD8` 起 4,992 字节、行事件记录区 `0x43ACDAF0` 起 31,872 字节。
- z8-extended 的菜单写入在别处：照片菜单父指针 `0x44D60670`，f2 页的三个指针 `0x43D66B58`、`0x43D66BD0`、`0x43D63810`，新页 0x5D5 与 0x5D6。它给 g1、g2、f2 页改文字的钩位是 `0x40523ED8`、`0x4053C728`、`0x405352FC`（`modules/sq-video/src/sq_hooks.S:26-27`、`:21`）。没有字节重叠。

静态回答不了的：spaf 把自定义设定菜单的分组从 95 扩到 96（`0x405187C4` 由 `52800be1` 改成 `52800c01`），并把元数据表搬到 `0x43279778`。z8-extended 在同一个菜单模块里改 f2、g1、g2 页的文字。两边同时存在时各页是否正常，要看界面。

状态：未验证。
## 3. 与 NFP v0.5.2 和 z8-extended 的交互

### 3.1 每个写入位点对 NFP 窗口、bank 与钩子表

方法。取 r32 合成报告 `build/aio/report.json` 里 spaf、card-wav 和 `z8aio/*` 的 162 条写入，applied、skipped、idempotent 三桶都算，模型层不算。逐条与新底座、NFP 的窗口、z8-extended 的 bank 比对。再用重放把 spaf 的 100 条和 card-wav 的 39 条在新底座上实际走一遍前像核对。

| 比对对象 | 结果 |
|---|---|
| 底座上与原厂不同的叠加层位点 | 身份位 4 段；链首 `0x4032E130`；4 个被剔除的 spaf 钩位；AF 压缩块内的 `0x40F3E78C`；`0x4327C6B8`；r32 单元窗口内的 9 条 |
| NFP 窗口（应用 1,576 条，回退 451 条） | 只有两处相交。`0x40F3E78C`（应用与回退）在 spaf 的压缩块里。`0x4327C6B8`（应用与回退）是 spaf 的 Language35 目录项补丁 |
| z8-extended 的 63 个 bank | 只有 `af_r113` 与 r32 单元窗口相交 |
| z8-extended 与 NFP 的钩子 | z8-extended 的钩子落在叠加层写入位点上的只有 `0x4032E130` 和 4 个被剔除的 spaf 钩位。NFP 的钩子只有上一行的两处。其余都没有 |

- NFP 应用窗口的前像都成立：带 `expect_hex` 的窗口在原厂里逐条相符，回退窗口的 `stock_hex` 也逐条相符。
- z8-extended 的钩子表共四份：主表 70 项（`builder.py:2234` 起），`pb_sites` 20 项，回执 15 项（stage0 的 7 项与 stage2 的 8 项），hangfix 9 项（`builder.py:2327`）。另有两类不在表里的改动：START 脚本内的 8 处包装（3.3），C64 的钩位 `0x410AABC0` 与 `0x410DB2B0`。
- 盘点表 37 个位点没有覆盖、重放补上的位点：spaf 的 20 多处掩码补丁（如 `0x403852C4`、`0x40DFF688`、`0x4102FEE4`），8 个文本函数入口（`0x4032E19C` 到 `0x4032E618`），`0x4032DB6C`，菜单表 `0x43A99DD8`，跳转表 `0x44EC94B0`，`0x44E96070`，card-wav 在 RAM 初始化段里的写入（`0xA028CB040` 起的行表、`0xA028ED100` 的刷新指针），以及标签分类表的改指。它们的前像在新底座上都等于原厂。
- 重放的前像核对：spaf 名下的 100 条里，前像不等于底座的有 16 条。进入对账的是 10 条：链位 2 条 span、身份 6 条、Language35 目录项 1 条、AF 压缩块 1 条（块内只差 4 个字节）。另外 6 条是 4 个被剔除的钩位和 2 个单元的旧落位。另有 4 条补丁（`0x40F41208`、`0x40F414DC`、`0x40F414F8`、`0x40FDBC7C`）与压缩块已写入的字节同值，按幂等处理。card-wav 39 条里的情况见 2.8。

### 3.2 NFP 的串链钩子与 About 的去除

- 串链钩子三处。`0x40EA3638` 底座 `680bcd97`，进 z8-extended 的 `live_writer_wrap`（`0x401E63D8`），再调 NFP 的 `0x409F32AC`。`0x404CC4C8` 底座 `92d7f317`，进 `0x401C2310`，再串到 NFP 的 `0x409D92EC`。`0x404D3128` 底座 `a7bcf317`，进 `0x401C23C4`，再串到 `0x409D9448`（NFP 包 `manifest.json` 的 `chained_hooks`）。三处都不是叠加层的写入位点，也不在文本链和菜单窗口里。r32 合成镜像在这三处也有钩子（`c201cd97`、`0cc6f317`、`20abf317`），叠加层与它们无关。
- About。NFP 包的 about 单元被省去（`manifest.json` 的 `upstream.about_nfp_omitted: true`）。About 的分派位点 `0x403AF654` 在底座上等于原厂（`6b1402df`），它在菜单窗口 `0x403AF53C..0x403B153C` 之内。About 的查找位点 `0x403DB694` 现在是 z8-extended 的页面查找钩子，也是 spaf 被剔除的钩位之一。叠加层不写这两处。
- 文本链。NFP 的 id `0xC41..0xCC6` 在 card-wav 桩和 spaf 分类器都不命中，交给 z8-extended 的处理器。处理器不认，回到原厂续行（2.1 的局部执行验证了 `0xC41`）。NFP 的语言表在 `0x40A80000..0x40AF2C00`，每种语言 3,264 项（`manifest.json` 的 `relocations.tables_photo_tight`）。原厂函数对超过表长的 id 的越界读，r32 已有分析，结论不变。
- card-wav 的选音器直接调 `0x403EC398` 取 DS 号 `0x02006101`（`firmware/picker.c:332`）。`0x403EC398` 是 NFP 的应用窗口（Q3 的 gui_get 钩子）。v0.5.1 也钩这里，r32 已在真机验证。

### 3.3 Live Photo、S&Q、胶片模拟、C64、AI-AF 与人脸优先

对 Live 录音保护、快门声音门和连拍修复逐项核对的结果：

- 快门声音门。z8-extended 在 `0x40F9CB64` 把原厂的 `ldrb w8, [x8]`（x8 指向静音字节 `0xA03BC7008`）换成 bl `0x401E9590`（底座字 `97c9328b`；`builder.py:2250`；`modules/live-photo/src/hooks.S:104-117`）。它的 `live_shutter_gate`（`modules/live-photo/src/ui/live_ui.c:136-146`）在四个条件同时成立时返回 1：Live Photo 模块已加载，照片模式，用户选了静音 Live 快门音，Live 已请求。返回 1 时随后的 `cbnz w8, 0x40F9CC08` 走静音出口，不再调分派器 `0x40F9CE60`，m2_api 不会被调用，Live 保护也就不参与。用户没有选静音时它返回 0，请求照常到 m2_api。r32 底座在同一位置也挂了这个门（r32 合成镜像的字 `1129c997`）。
- 另外三处快门相关钩位是 `0x40F6CFF0`、`0x40F6E174`、`0x40E30E3C`。r32 合成镜像在这三处也有钩子（`4243ca97`、`093fca97`、`55bacd17`；新底座 `97ca4314`、`97ca3edb`、`17cdba57`）。
- START 脚本里的 8 处包装：`0x40E34EB0`、`0x40E34FF4`、`0x40E35060`、`0x40E35138`、`0x40E351FC`、`0x40E3527C`、`0x40E3535C`、`0x40E3539C`（`modules/live-photo/hooks/callsite-guards-r5.json`）。它们对不是自己接管的请求原样转给原函数。card-wav 的两处通知钩位 `0x40E35420`、`0x40E35590` 等于原厂。
- S&Q。Live 保护的 `wanted()` 要求照片模式，短片模式下不成立，card-wav 按原路径工作。S&Q 的 24 处钩位（`modules/sq-video/src/sq_hooks.S:5-29` 的清单）在录像管线和菜单里，不在快门声路径上。
- 胶片模拟。钩位在 `0x40EAxxxx` 和 `0x40D2653C` 等处。card-wav 的 pcm 宿主 `0x40D23C4C` 起 180 字节等于原厂。
- C64。钩位是 `0x410AABC0`（bank `c64_moved`）和新增的 `0x410DB2B0`（底座 `97e9fad4`，bl `0x40B59E00`），用的是 DS 号 `0x01001E28`。叠加层没有位点在这里。
- AI-AF 与人脸优先。`builder.py:2235-2313` 里 `0x40FE7508` 到 `0x40FF1194` 的钩位都在 Core 2 通信、IPU 加载和对焦显示里。声音任务函数、三个播放包装、两个拍摄收尾函数在底座上只差 `0x40F9CB64` 一处（2.8）。
- 通知与标志。z8-extended 接管时把请求 +24 处的回调换成自己的 `shutter_done`（`live_shutter_z8.c:276`），并在三处引用 `0xA038FEB98` 与 `0xA038FEB74`（`0x4019F560`、`0x4019F778`、`0x4019F7D8`，前两处是读取后比较）。card-wav 的 `m2_notice_retired` 只读 `0xA038FEB74`、`0xA038FEB78`、`0xA038FEBB4`（`adapter.c:74-75`）。这与 r32 相同。

### 3.4 extbank 修复对 z8-extended 的扩展菜单与 C64 持久化

没有冲突，证据见 2.5。补充一点：z8-extended 的新钩子 `0x410DB2B0` 调 `0x410DF0B4` 时用的 DS 号是 `0x01001E28`，与 extbank 修复保护的两条 DS 号（`0x0200054B`、`0x02001D76`）无关。z8-extended 的设置保存在卡上的文件里，DS 条目表、组表和序列化表在底座上等于原厂。

### 3.5 可执行映射延长与拷贝终点

见 2.9 与 2.14。补一点：映射记录在初始化数据段的别名窗口里。文件偏移 `0x4DB6050` 对应 RAM `0xA02AAB050`（`src/z8aio/audit/ramalias.py:26-28` 的映射）。RAM 别名普查会把它记成尾部层在窗口内的写入。设计 4.7 已要求记录里的两个指针进入指针审计。

### 3.6 字符串 id 区间

见 2.11。spaf 的 `0xFAD`、card-wav 的 `0xFAE..0xFC2`、NFP 的 `0xC41..0xCBE`、z8-extended 的 `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F` 两两不相交。

### 3.7 卡目录与 SAFE.FLAG

- z8-extended 查四处 SAFE.FLAG：`A:\SAFE.FLAG`、`A:\FWEXT\SAFE.FLAG`、`B:\SAFE.FLAG`、`B:\FWEXT\SAFE.FLAG`（`ext_cfg.c:2091-2092`）。它探测的目录是 `A:\FWEXT` 和 `B:\FWEXT`（`:2113-2114`）。旧的 `FENESTRA\SAFE.FLAG` 只在按 `A:\FWEXT\SAFE.FLAG` 打开失败时回退（`paths.h:103-108`）。
- 叠加层的固件部分不读这些路径。spaf 没有卡访问。card-wav 只用 `\CUSTOM_SOUND\`（2.8）。
- 目录改名与 SAFE.FLAG 只影响图形界面和冒烟模板，设计 D7 与 V3b 已列。

### 3.8 小结

没有新的冲突、依赖或耦合需要新的补丁。有三项耦合静态分析定不了，只能实测：尾部页的执行权限（2.9），spaf 的 AF 改写与 z8-extended 的对焦策略（2.15），两边的菜单（2.16）。

## 4. 新补丁

先说有没有现成的补丁。分支 `369c115` 上只有底座构建和盘点的新代码（`src/z8aio/z8ext_base.py`、`z8ext_facts.py`、`z8ext_nfp.py`、`z8ext_c_units.py`），没有改合成流程。两个叠加层仓库固定在 v0.1.1 和 v36-lite，它们的数据只对着原厂 C 3.11。设计文档里的处理是 4.4（尾部页与映射延长）、4.5（逐步的变化）和 4.7（审计）。

| 问题 | 要不要新补丁 | 做什么 | 风险 | 现有处理对不对 |
|---|---|---|---|---|
| 尾部四页的执行权限 | 要一步数据写入，不要钩子 | 把 `0x44F16050` 记录的终点字段（+0x10）从 `0x44F71000` 改成 `0x44F75000`，格式和属性字段不动。前像必须等于 card-wav 的记录 | 消费方不明。记录若被按别的方式解释，尾部页不可执行。设计 RA8 | 设计 4.4、步骤 5a、S12 写得对。前像在底座上成立（2.9）。真机 D3 最先验证 |
| `wanted()` 搬了 4 字节 | 不要，改常量 | `liveguard.py:43` 改成 `0x4019FB0C`，每次构建从 `payload.elf` 核对 | 低 | 设计 4.5 的 5c 对。`z8ext_base.py:72` 已固定这个地址 |
| 五个跳板与两个单元的地址 | 不要，改常量 | 按 `tail.py` 统一取地址：`nraw.py:37`、`spaf_defaults.py:35`、`cwburst.py:90-94`、`liveguard.py:44` | 低。跳板之间的间距不变 | 设计 4.4 的布局对（2.2 的距离核对） |
| `0x403DB694` 的菜单窗口核对 | 不要，改审计规则 | 窗口里只允许 z8-extended 的页面查找钩子，其余等于原厂；32 个剔除位点逐个列出底座现状 | 低 | 设计 4.7 对 |
| NFP 的 id 区间 | 不要，改常量 | `stringids.py:41` 改成 `(0xC41, 0xCC0)` | 低 | 设计 4.7 对，取值按盘点表 |
| 对账表 | 不要，改表与白名单 | 见 2.12 的四条改动和草案的两处缺口 | 低。漏了就构建失败，不会静默 | 草案不完整 |
| 单元里的 adrp 与 adr | 不要 | 建议把「换窗后可达代码里没有 adrp、adr」加进只读审计 | 低 | 设计 4.7 的只读审计没有这一条 |
| spaf 的 AF 改写与 z8-extended 的对焦策略 | 现在不加 | 若真机 D8 出问题，候选做法是让 spaf 的类型门在「策略开关」打开时让位。挂点在 spaf 的掩码补丁处，例如 `0x40F18DDC` | 互斥会让一个功能失效，而且挂点在 spaf 自己的压缩块里 | 无 |
| 两边的菜单 | 现在不加 | 无 | 无 | 无 |
| card-wav 的预算路径 | 与换底座无关 | 连拍修复只扩了正常路径。预算路径仍只认 kind 0（`docs/analysis/cardwav-burst.md` 第七节） | 无新增 | 无 |

结论：没有一项需要新的固件钩子。唯一的固件数据写入是映射记录的终点，设计已经写了，做法正确。


## 5. 决策点

| 编号 | 事项 | 选项 | 建议 |
|---|---|---|---|
| 1 | 尾部四页的执行权限 | A 按设计 4.4 延长映射记录的终点，真机 D3 最先验。B 不延长，把单元放回拷贝终点以下 | A |
| 2 | 对账表与单写者白名单 | A 按 2.12 补齐后再重建。B 照草案重建 | A |
| 3 | 字符串 id 的选法 | A 保留模块页规则和 `0xFAD`，把规则的来历注明为 r17 时期。B 改成只排除 NFP 与 z8-extended 的区间，再要求 4 字节出现位置与原厂相同 | A |
| 4 | spaf 的 AF 改写与 z8-extended 的对焦策略并存 | A 不加互斥，按设计 D8 实测，出了问题再定。B 现在加互斥 | A |
| 5 | 单元里 adrp 与 adr 的检查 | A 加进「自有单元只读审计」。B 不加 | A |
| 6 | card-wav 的预算路径 | A 维持现状。B 顺手扩展到 kind 10、14、18、22 | A |

各条的理由：

1. 选 B 没有可用位置。盘点表的 12 处零区都有归属（设计 2.2、C5）。card-wav 映射内只剩 `0x44F70708..0x44F71000` 的 2,296 字节，放不下 9,644 字节的单元和跳板。选 A 的风险是记录的消费方不明（2.9），只能靠真机先验来降。
2. 选 B 会在 spaf 的 Language35 写入处构建失败，因为草案缺 `0x4327C6B8` 这一行（2.12）。身份条目的当事方名单也要保留 spaf 与 card-wav。
3. 两种做法在新底座上都选 `0xFAD`（2.11）。A 改动最小。模块页规则的前提是 fenestra r17 的卡上模块结构，新底座没有这个结构，所以规则只能当保守约束来用，说明文字要改。
4. 静态上没有发现冲突（2.15、3.1）。B 的挂点在 spaf 自己的压缩块里，改动大，还会让一个功能失效。
5. 三处 adrp 与 adr 都在不可达的直通桩里（2.2），现在无害。加一条断言的成本很低，以后上游改了单元也能发现。
6. 预算路径的问题在 r32 就有，与换底座无关。B 要重新核对预算的计算：`adapter.c:86-99` 的预算补偿只按调用方区分。

## 6. 证据

### 6.1 方法与命令

脚本放在 `/tmp/opencode/overlay-audit/`，不在仓库里。运行方式都是 `uv run python -B <脚本>`，工作目录是仓库根。五个脚本都在 `369c115` 上运行。

```text
ev1.py    字节比对：关键位点的字、叠加层位点对底座、NFP 窗口相交、bank 相交、各函数区的差异数
sim.py    在内存里按设计 4.4 重放合成，只把合成镜像写到 /tmp/opencode/overlay-audit/composite.sim
uni.py    Unicorn 局部执行：文本链
uni2.py   Unicorn 局部执行：N-RAW、默认全开、连拍修复、Live 保护四个跳板
scan.py   RAM 引用（64 位字面量、movz/movk）、DS 号的构造位置、比较立即数不小于 0xC40 的位置
```

「进入压缩块的分支」和「指向 spaf 改写区间的引用」两项来自另一个扫描脚本（s9.py），它在 `5c09d3d` 的输入上运行，输入与 `369c115` 逐字节相同；脚本已随 `/tmp` 的清理丢失，6.6 引用的是它当时的输出。

`369c115` 相对 `5c09d3d` 只改了 7 个文件（`BASELINE.md`、两份验证文档、设计文档、两个脚本、`fallback.py`）。底座 MAIN 的 SHA-256 仍是 `fbed84c9…`，NFP 包仍是 `792436d1…`，四个子模块的提交不变。

### 6.2 关键位点的字（原厂 | 底座）

| VA | 原厂 | 底座 | 含义 |
|---|---|---|---|
| `0x4032E130` | `d2958909` | `17faffd0` | 链首，b `0x401EE070` |
| `0x4032E134` | `d299ab88` | `d299ab88` | 原厂续行 |
| `0x401EE08C` | 0 | `1283e7e8` | 处理器下界 `0x1F40` |
| `0x401EE098` | 0 | `7100291f` | 处理器上界比较 `#0xa` |
| `0x401EE0B0` | 0 | `1283e9e8` | 处理器下界 `0x1F50` |
| `0x401EE0B8` | 0 | `71007d1f` | 处理器上界比较 `#0x1f` |
| `0x401EE0E4` | 0 | `14003f27` | 落空跳 `0x401FDD80` |
| `0x401FDD80` | 0 | `d2958909` | 重放原厂首指令 |
| `0x401FDD84` | 0 | `1404c0ec` | 跳回 `0x4032E134` |
| `0x40E30E3C` | `14000f3c` | `17cdba57` | Live 分派钩，b `0x4019F798` |
| `0x40F3E78C` | `b9037a60` | `17e84b61` | NFP Q3 钩位，b `0x40951510` |
| `0x40951510` | 0 | `2a0003e8` | 处理器首字 `mov w8, w0` |
| `0x40951534` | 0 | `1417b497` | 处理器末字，b `0x40F3E790` |
| `0x41184D8C` | `d29f1e08` | `d2800008` | 拷贝终点，第一条 |
| `0x41184D90` | `f2a81168` | `f2a81808` | 拷贝终点，装入 `0x40C00000` |
| `0x40F9CB64` | `39400108` | `97c9328b` | 快门声音门，bl `0x401E9590` |
| `0x40F6CFF0` | `9400bf37` | `97ca4314` | 快门请求包装 |
| `0x40F6E174` | `9400baf8` | `97ca3edb` | 快门触发包装 |
| `0x403DB694` | `7100181f` | `17f77166` | 页面查找钩子，b `0x401B7C2C` |
| `0x40D60EC8` | `a9bc63f9` | `17d23488` | 系统分派钩子 |
| `0x40618B84` | `97f6f9f3` | `97edfa01` | pb_ui_wait_wrap |
| `0x40618BE0` | `97f6f97d` | `97edf7ef` | pb_ui_poll_wrap |
| `0x403AF654` | `6b1402df` | `6b1402df` | About 分派位点，等于原厂 |
| `0x410DB2B0` | `97ff3e44` | `97e9fad4` | C64 新钩子，bl `0x40B59E00` |
| `0x40F9D06C` | `d28e0288` | `d28e0288` | 连拍修复的释放点，等于原厂 |
| `0x40F9D00C` | `d28e0129` | `d28e0129` | 帘级 stop，等于原厂 |
| `0x40E3133C` | `f81c0ff8` | `f81c0ff8` | 播放 worker 入口，等于原厂 |
| `0x40F9CDA0` | `f81e0ff4` | `f81e0ff4` | kind 生产者，等于原厂 |
| `0x40E314A4` | `97ffffa6` | `97ffffa6` | 循环包装里的调用，等于原厂 |

其他字节：

```text
身份：0x410129FC 起 12 字节 08868652 c8e5a672 29068052；0x4164AA90 与 0x44F64954 是 "04.71.p3\0"；
      0x410129D0 是 d2ffff17；0x401FE060 是 abb06030，按 identity.py 的公式重算相同。
BSS 字段 0x401680E8：00e0080200000000（原厂与底座相同）。
映射记录 0x44F16050：01000000 0f000000 0050ab020a000000 0050ab020a000000 0000000000000000（原厂与底座相同）。
只读资源区记录 0x44F16118：0000f244 00000000 | 5049f644 00000000 | 0000f244 00000000 | 02000000 0d000000。
0x44F10000..0x44F58BA5 底座与原厂不同的字节数：0。MAIN 尾部 0x44F58BA5 起不同的字节数：4（身份）。
```

### 6.3 叠加层位点对新底座（ev1.py，369c115）

```text
overlay writes (r32 report, without model layers): 162
in-base sites where base != stock:
  0x401fe060(4) 0x4032e130(4，底座、spaf×2、cardwav) 0x403db694 0x40618b84 0x40618be0
  0x40a32000(1552) 0x40a33000(7600) 0x40a35000(32) 0x40a36000(40) 0x40a37000(36) 0x40a38000(192) 0x40a38200(44) 0x40a38240(44) 0x40a38280(56)
  0x40d60ec8 0x40f3911c(41680，块内只差 0x40f3e78c..0x40f3e790)
  0x410129fc(12) 0x410129fd 0x41012a01 0x41012a04 0x4164aa90(9) 0x4164aa91 0x4164aa93 0x4164aa96
  0x4327c6b8(8) 0x44f64954(9) 0x44f64955 0x44f64957 0x44f6495a
NFP-window intersections:
  apply 0x40f3e78c+4  <-> spaf 0x40f3911c（AF 压缩块）
  apply 0x4327c6b8+8  <-> spaf 0x4327c6b8（Language35 目录项）
  revert 同上两处
bank intersections: module:ai-af/af_r113 <-> spaf、z8aio/chain、z8aio/cwburst、z8aio/liveguard、z8aio/nraw、z8aio/spaf_defaults
spaf blob differing bytes 4：0x40f3e78c 到 0x40f3e78f
0xFAD u32 occurrences: stock 2, base 2
DS items 0x18 bytes equal stock: True True；serialization table equal: True；settings tx 0x410141F0..0x41014600 equal: True
```

函数区的差异数（原厂对底座）：

```text
sound task 0x40F9C5CC..0x40F9D200: 4        audio wrappers 0x40E312D8..0x40E31520: 0
START script 0x40E34D00..0x40E35600: 32（8 处包装各 4 字节）
shoot end A 0x40F746F8..0x40F74760: 0       shoot end B 0x40F78294..0x40F78300: 0
custom menu 0x40518500..0x4051AC00: 0       AF jump tables 0x44EC94B0..0x44ECC1F0: 0
menus window 0x403AF53C..+0x2000: 0         live runtime 0x4019F020..0x4019FB70: 2622（z8-extended 的代码）
```

### 6.4 重放的输出（sim.py）

```text
touchpoints 18    choose_free_id(base)-> 0xfad    core_len 1552    arena_len 7600    dropped hooks 32
spaf writes 62（不含 32 个被剔除的钩子、4 条 carrier 补丁和 2 个单元）
skipped by reconciliation [0x4032e130, 0x410129fc, 0x4164aa90, 0x4327c6b8, 0x44f64954, 0x410129fc, 0x4164aa90, 0x44f64954, 0x4032e130]
preimage mismatches [0x40f3911c（压缩块）, 0x40fdbc7c, 0x40f414dc, 0x40f41208, 0x40f414f8（后四条与压缩块同值）]
cardwav in_main 37    appended [(0x4e04960, 30368), (0x4e0c000, 18197)]
cardwav in_main: applied 28  idempotent 4  conflict(identity R4) [0x41012a01, 0x4164aa93, 0x4164aa96, 0x44f64957, 0x44f6495a]
chain: handler 0x401ee070  base hook word 0x17faffd0  cw_entry 0x44f6d0f8  spaf_entry 0x44f71040  shim 0x44f71800
chain shim words: 2a1503e0 2a1603e1 aa1403e2 aa1303e3 a9424ff4 a94157f6 a8c37bfd 16c9f215
  即 mov w0,w21; mov w1,w22; mov x2,x20; mov x3,x19; ldp x20,x19,[sp,#0x20];
     ldp x22,x21,[sp,#0x10]; ldp x29,x30,[sp],#0x30; b 0x401EE070
nraw ok shim 0x44f71840 hook 0x40f3d814
spaf_defaults ok [(0x40f411e8, 0x1500cb86), (0x40f413b0, 0x1500cb24), (0x40f41468, 0x1500cb06)]
liveguard ok shim 0x44f71880 wanted 0x4019fb0c
cwburst ok gate1 14001f8a gate2 14001f7d kind_const b940000b frame_stop d28e0129 seq_end 14ff5c85
ids ok 0xfae 0xfc3    extbank integrity ok（arena+0x424：97028840 -> aa1f03e0）
core 0x44f71000..0x44f71610；arena 0x44f72000..0x44f73db0；card-wav 单元 0x44f6c000..0x44f70715，横幅 Ver.04.23.w0\0
max |branch distance| from own code: 0x4dd2864（77.8 MiB）；0x4032e130 -> 0x44f6d0f8：76.2 MiB
stamp_identity：通过，尾部 Ver.05.01.p1\0
```

重放里为了模拟对账结果，spaf 在 `0x4032E130`、身份三段和 `0x4327C6B8` 的写入按现行规则跳过。

### 6.5 局部执行的输出（uni.py、uni2.py）

```text
文本链：
id 0xC00 -> 处理器入口：35 条指令，SP、x0..x5、x16、x17、x30、NZCV 与入口相同
            -> 原厂续行 0x4032e134：共 65 条，参数与 SP 不变，x30 是调用者的返回地址
id 0xC41 -> 同上（35、65）
id 0x1F40 -> 处理器入口：37 条，寄存器相同；处理器接管后回到调用者：共 144 条，SP 复原，x0 是处理器的返回值
id 0xFAD -> 39 条回到调用者，SP 复原，w0 = 1
N-RAW 跳板：w0 = 0,1,2,3,4 -> [x19+0x378] = 0,1,1,0,4，出口 0x40f4101c
默认全开：三个入口首次运行后 0xA03D49D04 起为 3246415A 000005FF 000006F1，
          改动的寄存器 x9,x11,x12 / x10,x11,x12 / x9,x10,x11，SP 与 x30 不变；标记已在时掩码不变
连拍修复：两道门对 kind 0..39、63、100、-1 的标志位与 cmp x8,#6 逐个相同，回到 0x44f6c3dc、0x44f6c450
          收尾跳板：回到 0x40f9d070，x8 = 0x7014
Live 保护：wanted()=0 -> 回到 0x44f6c334，x0 复原，SP 不变，改 x8、x9、x10
           wanted()=1（临时改写函数头模拟）-> 到达 0x44f6c654，SP 不变
```

### 6.6 扫描的结果（scan.py 与 s9.py）

```text
进入 spaf AF 压缩块 0x40f3911c..0x40f433ec 的 b/bl，来自块外：28 条（原厂代码 27，menu_aux 1 条是字节表 0x40a7937c 的误判）
z8-extended 与 NFP 区域指向 spaf 改写区间的 movz/movk：0；64 位字面量：0
指向 spaf 改写区间的 b/bl，来自 z8-extended 与 NFP 区域：0
RAM 0xA03D49CF0..0xA03D49D40：64 位字面量 6 处，全在原厂；movz/movk 0
RAM 0xA03D481C0..0xA03D481D0、0xA03D702F0..0xA03D702F8：只有原厂的表
RAM 0xA04B89000..0xA04B8C000：0
RAM 0xA03BC7000..0xA03BC7020：z8-extended 三处构造 0xA03BC7008（0x4019fbbc、0x401e7304、0x40a15be8），随后的使用依次是 0x4019fbc0、0x401e731c、0x40a15bec 的 ldrb，都是读取
RAM 0xA038FEB70..0xA038FEBBC：live_shutter 三处（0x4019f560、0x4019f778、0x4019f7d8）
DS 号构造位置，原厂对底座：0x0200054B 12:12，0x02001D76 21:21，0x02006101 5:5，0x01001E28 19:21（新增 0x409fceac、0x40b59e10），0x05001261 12:15（新增在 NFP 的 0x4095100c 等）
比较立即数不小于 0xCB6 的位置，底座比原厂多 5 处：0x40a4b718（cmp x8,#0xd90，fp_enroll_copy_roi_slot）、
  0x409c0850（cmp x9,#0xfa0）、0x401f7720（cmp x10,#0xffc）、0x41714700（数据）、0x4019826c（cmp x20,#0xfff）
core_lite.bin 里的 adrp：core+0xd0、+0xdc；adr：core+0xec。arena 没有。
card-wav 单元里 adrp+add 指向 0x44f70000 页的 11 处，add 的偏移 0x538 到 0x6e0，不含横幅的 0x708。
```

更正（2026-12-22）：上面 `core_lite.bin` 那一行是扫描脚本当时的输出，只列了三条。实际是 adrp 两条（core+0xD0、+0xDC）和 adr 四条（core+0xEC、+0x104、+0x11C、+0x4EC），见 2.2 的更正。

### 6.7 引用到的文件与行

- `src/z8aio/compose.py`：`:149`、`:156`、`:159`、`:229`、`:241`、`:251`、`:259`、`:314`、`:349`、`:421`、`:492-493`、`:499`、`:537`、`:556`、`:579`、`:662`、`:686`、`:756`。
- `src/z8aio/chain.py:32-41`、`:101`、`:277`；`src/z8aio/nraw.py:32-37`；`src/z8aio/liveguard.py:8`、`:13`、`:38-44`；`src/z8aio/spaf_defaults.py:35-69`；`src/z8aio/cwburst.py:57`、`:77-84`、`:90-94`。
- `src/z8aio/menus.py:29-35`、`:50`、`:81`、`:96`、`:103`、`:189`；`src/z8aio/relocate.py:24`、`:99`、`:134`、`:179`、`:238`；`src/z8aio/extbank.py:50-51`、`:56`、`:70`、`:82-84`；`src/z8aio/audit/stringids.py:38-48`；`src/z8aio/audit/ramalias.py:26-28`；`src/z8aio/harvest/cardwav.py:26-37`；`src/z8aio/z8ext_base.py:71-80`。
- `rules/reconciliation.json`：`:6`、`:35`、`:49`、`:63`、`:109`、`:122`、`:152`、`:162`、`:194`、`:208`。
- `refs/z8-extended/core/pipeline/builder.py:2234-2312`（主钩子表）、`:2320`、`:2327`、`:2342`；`compat/nfp/apply_nfp.py:56`、`:101-122`。
- `refs/z8-extended/modules/live-photo/src/audio/live_shutter_z8.c:25-35`、`:156-162`、`:252-283`；`modules/live-photo/src/hooks.S:104-117`；`modules/live-photo/src/ui/live_ui.c:136-146`；`modules/live-photo/hooks/callsite-guards-r5.json`。
- `refs/z8-extended/core/runtime/ext_menu/ext_cfg.c:1188-1195`、`:2091-2092`、`:2113-2114`、`:2215`；`core/runtime/cardslot/paths.h:11-16`、`:103-108`；`core/include/z8_ai_ui_abi.h:387-392`；`modules/sq-video/src/sq_hooks.S:5-29`；`modules/portrait-video/tools/z8_video_layout.py:12`。
- `refs/z8-card-wav/z8cardwav/builder.py:47-51`、`:118-130`；`z8cardwav/firmware/adapter.c:15`、`:74-99`；`firmware/picker.c:62-71`、`:120`、`:332`。
- `docs/analysis/base-z8ext-c471-inventory.md`（位点、bank、被剔除的钩子、文本处理器区间、NFP 字符串 id 区间各节）；`docs/analysis/reconciliation-z8ext-c471-draft.md`；`.superpowers/sdd/2026-12-21-z8-extended-base-upgrade-80f3a63/task-2-report.md`；`docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md`（2.2、2.3、4.4、4.5、4.7、5.2、5.3、第 6 节风险评估、第 9 章）。
