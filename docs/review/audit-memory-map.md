# B 组审计报告：内存布局与写入地址总表

目标提交 SHA：bb910332ce3c1de07455ee95c7489e95f5c188aa（基准提交 0e6bec1d602964cb2bbe11b15273f7b5775fd5b4）
审计时间：2026-12-15
审计组：B 组（补丁整合与内存布局，固件补丁开发工程师角色）
审计范围：build/aio/main.main（最终合成 MAIN）、build/base-r32/main.main（FENESTRA r32 底座）、build/inputs/stock_main.bi（原厂 MAIN）三份字节的两两差异；全部写入点的地址、长度、用途、依赖与冲突；启动拷贝、RAM 别名与原厂全零区的用途证明。

## 1. 结论摘要

1. 最终 MAIN 长 81,856,277 字节，等于原厂 81,807,709 字节加 48,568 字节。相对原厂共有 7,978,104 个字节被改动，其中 2,302,821 个只来自 FENESTRA 底座，5,658,989 个只来自叠加层，15 个同时被底座和叠加层改动，另有 16,279 个在追加区。
2. 叠加层一共登记 169 条写入（applied 108、skipped 51、idempotent 10），加上底座的 365 个归并差异区间，构成完整的写入地址表。每个被改动的字节都落在底座差异区间或某条 applied 写入的范围内，未覆盖字节数是 0。
3. 本项目的全部自有代码落在原厂全零区内的 [0x40A32000, 0x40A382C0)，最高地址 0x40A382C0。原厂镜像里没有任何指向 [0x40A30000, 0x40A3A000) 的代码引用或指针，该区间在原厂里是代码段末尾与 0x40C00000 之间的全零空洞的一部分。底座只用了 [0x40A30000, 0x40A31168)，与本项目落位没有交叠。
4. 启动拷贝终点在合成镜像里仍是底座的 0x40C00000，正好等于目的缓冲区的 10 MiB 上限。本项目没有改动这个位点，也不需要改动。
5. 发现 1 个 P3 问题（AUDIT-B-02，换窗候选窗的名义上界越过了 NFP quality 的运行时状态块 [0x40A40000, 0x40A40F00)），当前落位没有触及。本报告范围内没有 P0 到 P2 问题。

## 2. 输入产物与方法

| 产物 | 长度（字节） | SHA-256 |
|---|---|---|
| build/inputs/stock_main.bi（原厂 MAIN） | 81,807,709 | 2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853 |
| build/base-r32/main.main（底座 MAIN） | 81,807,709 | 4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d |
| build/aio/main.main（合成 MAIN） | 81,856,277 | 8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6 |
| build/aio/Z_8_AIO_0501p1.bin（合成升级包） | 99,099,685 | 1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e |
| z8-qemu/.local/firmware/Z_8_0311.bin（原厂升级包） | 99,051,117 | d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96 |

方法说明如下。

- 写入区域表从三份字节直接差分得到（实验 01b、02），不使用合成器的 Write 列表。合成器的登记结果（build/audit-compose/applied.tsv、skipped.tsv、idempotent.tsv 与 compose_result.pkl）只在覆盖比对时作为对照（实验 03、20）。
- 实验脚本在 build/audit-exp-b/，编号 01 到 20。日志已复制到 docs/review/audit-evidence/，文件名带 .b 后缀。
- 反汇编用 llvm-objdump 19.1.7。裸 MAIN 先包成最小 ELF64（mkelf.py），再按虚拟地址反汇编。
- MAIN 的虚拟地址基址是 0x40160000，文件偏移等于虚拟地址减 0x40160000。下文的区间一律写成左闭右开 [a, b)。

## 3. 地址空间总图

下表按虚拟地址从低到高列出合成 MAIN 的各个区域。"来源"一列说明该区间的非零内容由谁写入。

| 虚拟地址区间 | 文件偏移区间 | 内容 | 写入者 |
|---|---|---|---|
| [0x40160000, 0x40196000) | [0x0, 0x36000) | 原厂头部、BSS 尺寸字段、启动代码 | cardwav 改 0x401680E9 起 2 字节；identity 改 0x401FE060 起 4 字节 |
| [0x40196000, 0x40200000) | [0x36000, 0xA0000) | 底座载荷（pb、display、live、cardslot、字体覆盖层） | fenestra，3 个归并区间 |
| [0x40200000, 0x408BF8F0) | [0xA0000, 0x75F8F0) | 原厂代码第一段（启动时拷进 RAM） | fenestra 122 个散点区间；spaf、cardwav、cwburst、chain 的钩子与补丁 |
| [0x408BF8F0, 0x40C00000) | [0x75F8F0, 0xAA0000) | 原厂全零空洞，长 3,409,680 字节 | fenestra 37 个区间；本项目 spaf core、arena 与五个跳板 |
| [0x40C00000, 0x412A31F4) | [0xAA0000, 0x11431F4) | 原厂代码与资源第二段 | fenestra 84 个区间（含 0x410129FC 身份位） |
| [0x412A31F4, 0x44C73000) | [0x11431F4, 0x4B13000) | 原厂数据、资源、模型 | qdata 2 段、pcnnp 5 段；spaf 菜单资源 3 段；cardwav 处理器指针 3 处 |
| [0x44C73000, 0x44F73000) | [0x4B13000, 0x4DC0000) | 初始化数据段（RAM 0xA02808000 的初值镜像） | spaf 表与指针；cardwav 的 RAM 初值补丁与内存权限记录；identity 尾身份 |
| 0x44F6495D | 0x4E0495D | 原厂 MAIN 末尾 | 无 |
| [0x44F64960, 0x44F6C000) | [0x4E04960, 0x4E0C000) | 追加表区 30,368 字节（非零 446 字节） | cardwav |
| [0x44F6C000, 0x44F70715) | [0x4E0C000, 0x4E10715) | card-wav 代码单元 18,184 字节加尾横幅 13 字节 | cardwav；liveguard、cwburst、identity 改写其中 33 字节 |

合成 MAIN 在 0x44F70715 结束。EG 模块在其后带 2 字节 CRC16。

## 4. 原厂 MAIN 的段结构

原厂镜像里，代码在 0x408BF8F0 处结束。0x408BF8F0 之前 64 字节是 ARM64 函数序言与返回指令（例如 stp x20, x19, [sp, #-0x10]! 和 ret）。从 0x408BF8F0 到 0x40C00000 共 3,409,680 字节全部为零。起点 0x408BF8F0 不按页对齐，终点 0x40C00000 按 4 KiB 对齐。0x40C00000 起又是代码（开头是 stp x20, x19, [sp, #-0x20]! 等序言）。因此这段全零区是两段代码之间的页对齐空洞，不是数据段，也不是 BSS 的镜像。

原厂启动代码只把 [0x40200000, 0x408BF8F0) 拷进 RAM（见第 5 节）。全零区在原厂里既不被执行也不被拷贝。原厂里指向 [0x40A30000, 0x40A3A000) 的引用普查结果如下，范围比本项目实际使用的 [0x40A32000, 0x40A382C0) 大。

| 引用形式 | 原厂命中数 | 分类 |
|---|---|---|
| ADRP（页目标在区间内或相邻页） | 0 | 无 |
| ADR | 0 | 无 |
| 8 字节对齐的 64 位字面量 | 0 | 无 |
| movz 与 movk 组出的 64 位常量 | 0 | 无 |
| 32 位对齐的字，值落在区间内 | 52 | 全部是数据，见下 |

52 个 32 位命中逐个核对过（实验 05c）。20 个在 PCNNP 744 模型记录内（0x423103F8 起，每 0x2628 字节重复一次，值 0x40A34393，替换后的 v4 模型在同一位置也是这个值）。9 个在 0x44B4A95C 起，是 64 位 double 常量 2500.0 的高 32 位。其余 23 个值的低两位不为零，且高 32 位字非零，位于压缩数据或资源数据流中，不是指针。

RAM 层面的普查也做了（实验 15、15b）。启动拷贝把 ROM [0x40200000, 0x40C00000) 映射到 RAM [0xA0F80000, 0xA1980000)，本项目窗口的 RAM 别名是 [0xA17B2000, 0xA17BA000)。原厂、底座、合成镜像三份里都没有 64 位字面量或 movz/movk 常量指向这段 RAM 别名，也没有指向拷贝尾段 [0xA163F8F0, 0xA1980000) 的真实指针。原厂在尾段的 23 个 64 位命中里，22 个不在 8 字节边界上且位于模型或资源数据内，剩下 1 个在 0x44E45778，它是一张递增数值表的一项（相邻项是 0x9A9B6910、0x9BBA3818 等），不是指针。

## 5. 启动拷贝、重映射与 RAM 别名

函数 0x41184CF0 按 w0 的值分两种模式。模式 1 走 0x41184D8C 处的位点，执行三步。

1. 组装 x8 等于拷贝终点。原厂是 0x408BF8F0，底座与合成镜像都是 0x40C00000。底座为此改了 0x41184D8C 与 0x41184D90 两条指令。
2. 调用 0x41186718 取目的地址。该函数查 RAM 0xA0497D030 处的表，返回 x0 或 x0 加 16 GiB。
3. 调用 0x40CA9AA0 把 [0x40200000, 终点) 拷到目的地址，再调用 0x41184E48 做重映射，长度参数 w2 在 0x41184DD8 处装入，值是 0xA00000（10 MiB）。

目的缓冲区的上限有两处证据，都来自原厂未改动的代码。

- 0x41184DD8 的重映射长度在原厂里就是 0xA00000，与拷贝终点无关。也就是说原厂本来就把 10 MiB 的虚拟区间 [0x40200000, 0x40C00000) 指向这块缓冲区。
- 模式 0 在 0x41184D68 处计算第二个目的地址，方法是目的地址加 0xA00000（add x23, x0, #0xa00, lsl #12）。第二块缓冲区紧跟在第一块之后 10 MiB 处。

所以拷贝终点的硬上限是 0x40200000 加 0xA00000 等于 0x40C00000。底座把终点设成 0x40C00000 之后，拷贝恰好填满缓冲区，没有余量。本项目没有改终点，合成器在每次构建时断言终点没有被叠加层改动，并且不低于窗口内最高地址 0x40A382C0。

RAM 别名的对应关系是 RAM 地址等于 0xA0F80000 加 (ROM 地址减 0x40200000)。依据是 FENESTRA 自带 NFP 清单里的两对别名（refs/fenestra-z8/research/z8-live/from-stock-v71r7/assets/nfp_v050/manifest.json 的 relocations 段，以及 nfp-builder/z8quality/patcher.py 的 force_rom 与 force_ram）：0x40950000 对应 0xA0FF50000，0x40A40000 对应 0xA10040000。按这个关系，窗口内各单位执行时实际运行在 RAM [0xA17B2000, 0xA17B82C0)。附录的 z8aio/audit/ramalias.py 只普查了初始化数据段的别名，没有覆盖这条别名，见 AUDIT-B-02。

## 6. FENESTRA 底座的占用

底座相对原厂有 2,302,839 个改动字节，按不超过 4 KiB 的间隔归并成 365 个区间。按地址带汇总如下，完整清单见 docs/review/audit-evidence/02_regions.b.log 与 writetable.b.tsv 的 fenestra 行。

| 地址带 | 区间数 | 跨度合计（字节） |
|---|---|---|
| [0x40160000, 0x40196000) | 1 | 4 |
| [0x40196000, 0x40200000) | 3 | 368,336 |
| [0x40200000, 0x408C0000) | 122 | 249,809 |
| [0x408C0000, 0x40C00000) 全零空洞 | 37 | 2,658,626 |
| [0x40C00000, 0x41600000) | 84 | 135,974 |
| [0x41600000, 0x43200000) | 19 | 165,883 |
| [0x43200000, 0x43B00000) | 48 | 95,600 |
| [0x43B00000, 0x44C70000) | 13 | 4,559 |
| [0x44C70000, 0x44F74000) 初始化数据段 | 38 | 74,986 |

与本项目窗口直接相关的底座区间只有两个：[0x40A30000, 0x40A31164) 和 [0x40A40F00, 0x40A4168C)。按 NFP 清单，前者是两个单元，[0x40A30000, 0x40A307BC) 是"shared final video menu rows"，[0x40A31000, 0x40A31168) 是"shared final video menu transition pointers"；后者是 quality 模块的 CONFIG 与 CODE。底座在 [0x40A31168, 0x40A32000) 和 [0x40A32000, 0x40A40F00) 的改动字节数是 0（实验 05）。

底座在 0x44D2C2C0 处的资源记录表里有一项改成了指向 0x40A30000 与 0x40A31001，这是底座对自己单元的引用，与本项目无关。

## 7. 叠加层写入总表

总表写在 docs/review/audit-evidence/writetable.b.tsv，列是 owner、va、file_off、orig_len、new_len、disposition、purpose、depends_on、conflicts、verified_by、tag、orig_bytes_head、new_bytes_head。共 534 行，其中叠加层 169 行，底座归并区间 365 行。地址登记表 registry.b.tsv 的列按 BRIEFING.md 固定。

按 owner 汇总如下。

| owner | applied | skipped | idempotent | applied 字节数 | 主要位置 |
|---|---|---|---|---|---|
| spaf | 49 | 45 | 6 | 73,188 | 原厂代码散点、AF blob [0x40F3911C, 0x40F433EC)、菜单资源、core 与 arena 单元 |
| cardwav | 29 | 6 | 4 | 48,652 | 9 个原厂钩位、RAM 初值补丁、内存权限记录、追加区 |
| z8aio/chain | 2 | 0 | 0 | 36 | 链首 0x4032E130、跳板 0x40A35000 |
| z8aio/nraw | 2 | 0 | 0 | 44 | 钩 0x40F3D814、跳板 0x40A36000 |
| z8aio/spaf_defaults | 4 | 0 | 0 | 204 | 钩 0x40F411E8、0x40F413B0、0x40F41468，跳板 0x40A38000 |
| z8aio/liveguard | 2 | 0 | 0 | 40 | 钩 0x44F6C330、跳板 0x40A37000 |
| z8aio/cwburst | 8 | 0 | 0 | 164 | 钩 0x44F6C3D8、0x44F6C44C、0x44F6C454、0x40F9D06C，还原 0x40F9D00C，跳板 0x40A38200 起 |
| z8aio/qdata | 2 | 0 | 0 | 2,126,112 | [0x41D10E30, 0x41E0F7E0)、[0x41E0F7E0, 0x41F17F50) |
| z8aio/pcnnp | 5 | 0 | 0 | 6,680,994 | 5 个 PCNNP 记录的 body |
| z8aio/identity | 5 | 0 | 0 | 47 | 0x410129FC、0x4164AA90、0x44F64954、0x401FE060、末尾 13 字节横幅 |

底座改动字节与叠加层 applied 写入范围的交集共 20 个字节，分 11 段，全部是有对账条目的位点（实验 20）：0x401FE060（4 字节，Build ID）、0x4032E130（4 字节，链首）、0x40F3E78C（4 字节，AF blob 覆盖底座 N-RAW 钩）、三处身份位共 8 个字节。

## 8. spaf 新窗与五个跳板

合成器为 spaf 选的窗是 [0x40A32000, 0x40A40F00)。实际落位如下，单元之间的空隙在合成镜像里全部为零（实验 13）。

~~~
0x40A31164                        底座 NFP 单元末尾（底座改动到此为止）
[0x40A31164, 0x40A32000)          零，3,740 字节
[0x40A32000, 0x40A32610)          spaf core，1,552 字节（换窗前在 0x401A0000）
[0x40A32610, 0x40A33000)          零
[0x40A33000, 0x40A34DB0)          spaf arena，7,600 字节（换窗前在 0x401E4000）
[0x40A34DB0, 0x40A35000)          零
[0x40A35000, 0x40A35020)          z8aio/chain 解栈跳板，32 字节
[0x40A35020, 0x40A36000)          零
[0x40A36000, 0x40A36028)          z8aio/nraw 跳板，40 字节
[0x40A36028, 0x40A37000)          零
[0x40A37000, 0x40A37024)          z8aio/liveguard 跳板，36 字节
[0x40A37024, 0x40A38000)          零
[0x40A38000, 0x40A380C0)          z8aio/spaf_defaults 跳板，192 字节（三个 64 字节入口）
[0x40A380C0, 0x40A38200)          零
[0x40A38200, 0x40A3822C)          z8aio/cwburst 跳板 A，44 字节，回到 0x44F6C3DC
[0x40A3822C, 0x40A38240)          零
[0x40A38240, 0x40A3826C)          z8aio/cwburst 跳板 B，44 字节，回到 0x44F6C450
[0x40A3826C, 0x40A38280)          零
[0x40A38280, 0x40A382B8)          z8aio/cwburst 跳板 C，56 字节，回到 0x40F9D070
[0x40A382B8, 0x40A40000)          零
[0x40A40000, 0x40A40F00)          NFP quality 的运行时状态块 FORCE，镜像里全零，RAM 别名 0xA10040000
[0x40A40F00, 0x40A4168C)          NFP quality 的 CONFIG 与 CODE（底座改动）
~~~

窗口名义上延伸到 0x40A40F00，但 [0x40A40000, 0x40A40F00) 不是空闲区，见第 12 节和 AUDIT-B-02。当前最高落位 0x40A382C0 与 0x40A40000 之间还有 32,064 字节余量。

五个跳板的反汇编保存在 docs/review/audit-evidence/disasm.b.shims-and-sites.txt。逐条核对的结果与各模块 docstring 一致：解栈跳板恢复 w0 到 x3 后弹出 0x30 字节栈帧并跳到 0x401EC618；nraw 跳板是 0x40951510 起 10 条指令的拷贝，末条分支重编码到 0x40F4101C；liveguard 跳板调用 0x4019F020 与 0x4019FB10，成立时跳 0x44F6C654，否则重放 ldur w8, [x19, #-0xc] 后回 0x44F6C334；spaf_defaults 三个入口各 64 字节，基址寄存器分别是 x14、x9、x21；cwburst 三个跳板的返回地址是 0x44F6C3DC、0x44F6C450、0x40F9D070。

## 9. 追加区布局

追加区从原厂 MAIN 末尾 0x44F6495D 开始，长 48,568 字节。布局如下（实验 08）。

~~~
0x44F6495D                         原厂 MAIN 末尾
[0x44F6495D, 0x44F64960)           3 字节对齐衬
[0x44F64960, 0x44F64A68)           声音行表，6 行乘 44 字节；RAM 0xA028CB040 的指针改指此处
[0x44F64A68, 0x44F64A70)           8 字节对齐衬
[0x44F64A70, 0x44F64B40)           事件绑定表，40 加 21 乘 8 字节；RAM 0xA028CB048 的指针改指此处
[0x44F64B40, 0x44F65779)           标签分类表副本，0xC40 加 41 字节；0x403EE460 的 movz/movk 改指此处
[0x44F65779, 0x44F6C000)           零填充
[0x44F6C000, 0x44F7031C)           card-wav .text，17,180 字节
[0x44F7031C, 0x44F70320)           4 字节对齐衬
[0x44F70320, 0x44F70708)           card-wav .rodata，1,000 字节（含 64 项 callback_slots）
[0x44F70708, 0x44F70715)           尾横幅 "Ver.05.01.p1\0"，13 字节
0x44F70715                         合成 MAIN 末尾
0x44F71000                         内存权限记录里 RX 区的终点（单元末尾按 4 KiB 向上取整）
~~~

48,568 的来源是 3（对齐衬）加 30,368（表区连同零填充）加 18,197（单元 18,184 加横幅 13）。

指向新单元的原厂钩字共 11 处，解码后都落在单元内的链接符号上：0x4032E130 到 0x44F6D0F8（mark2_discovery_label）、0x40E3133C 到 0x44F6CB48（hook_api）、0x40D23C4C 到 0x44F6CB9C（hook_pcm）、0x40F9C5CC 到 0x44F6CBDC、0x40F9CDA0 到 0x44F6CBFC、0x40F9CC64 到 0x44F6CC20、0x40F9CFA4 到 0x44F6CC40、0x40E35420 到 0x44F6D0D0、0x40E35590 到 0x44F6D0E4、0x40F9D06C 到 0x40A38280（cwburst 跳板 C）；0x40F9D00C 已被 cwburst 还原为原厂指令。四个 64 位处理器指针（0x43D9EE68、0x43D9EE88、0x43D9EF28、0x44D58100）指向 0x44F6DC84 与 0x44F6E914，都是单元内符号。

原厂里指向标签分类表 0x4320A3CC 的引用只有一处（0x403EE460 的 movz/movk 序列），已改指副本。原厂里没有 64 位字面量指向 0x4320A3CC。

## 10. 换窗与 id 迁移复核

把上游原始文件 core_lite.bin 与 arena_v35.bin 同合成镜像里的单元逐字比较（实验 12）。

- core 共 1,552 字节，只有 3 个字不同。+0x68 由 mov x8, #0xcd5c 变成 b 0x40A35000（链的落空重编码）；+0x4D8 的 cmp w1, #0xc41 变成 cmp w1, #0xfad；+0x5CC 的字面量 0xC41 变成 0xFAD。core 内部没有指向原厂代码的分支，直通桩通过字面量池里的原厂地址返回。
- arena 共 7,600 字节，40 个字不同。39 个是 b 或 bl 的重编码，目标地址不变（例如 0x40E236B0、0x4050A5F8）；1 个是 +0x424 的 bl 0x41014524 变成 mov x0, xzr（extbank 修复）。
- 两份单元里没有指向旧窗 [0x401A0000, 0x401A0610) 或 [0x401E4000, 0x401E5DB0) 的残留分支或字面量。core 内的 2 条 ADRP 和 4 条 ADR 都指向 core 自身页面，arena 内没有 ADRP 或 ADR。换窗引擎只处理 b、bl、movz/movk 和 32 位字面量，这次没有需要它处理的 PC 相对跨单元引用。
- id 3137 在 spaf 原始层里有 18 个触点（span 内 cmp-imm12 10 处、span 内 word32 6 处、core 内各 1 处），与对账表记载一致。合成镜像里 spaf 写入区残留的 0xC41 是 0 处。
- AF blob 内指向旧 arena 的唯一分支（+0x83C0，原目标 0x401E43E0）已重编码到 0x40A333E0。

残留引用检查（实验 16、16b）：合成镜像里指向新窗 [0x40A32000, 0x40A38300) 的 b 与 bl 都来自 spaf 自身的写入、五个跳板的挂钩位或单元内部；指向新窗的 64 位字面量只有 PCNNP 744 模型数据里的 20 个巧合值，底座里也有同样的值。叠加层写入区里"指向旧窗"的 2 个命中都在 PCNNP 754 模型的 body 内，是数据。

## 11. 未验证事项（布局相关）

- 追加区 [0x44F64960, 0x44F70715) 在运行时由闪存直接映射还是由第二段拷贝提供，没有从代码上定论。原厂启动函数的模式 0 拷贝源区间止于 0x412A31F4，不覆盖追加区。两种情况都要求刷写器把 EG 模块完整写入闪存，本审计没有刷机条件。
- 内存权限记录（RAM 0xA02AAB050 处被 card-wav 改成 {2, 0xF, 0x44F6C000, 0x44F71000, 0x44F6C000}）的消费方代码没有定位到。记录格式与原厂同表的两条 n=2 记录同形，但运行时语义未验证。

## 12. 全零区用途证明结论

针对 [0x40A30000, 0x40A3A000) 的结论如下，证据见第 4 节和第 5 节。

1. 原厂镜像里该区间全部为零，属于代码段末尾与 0x40C00000 之间的空洞。原厂没有 ADRP、ADR、64 位字面量或 movz/movk 常量指向它，52 个 32 位命中全是数据。
2. 原厂启动拷贝的终点是 0x408BF8F0，原厂不把这段拷进 RAM，也没有代码引用它的 RAM 别名。
3. 底座在 [0x40A30000, 0x40A31164) 与 [0x40A40F00, 0x40A4168C) 有改动，在 [0x40A31168, 0x40A40F00) 改动字节数是 0。本项目落位 [0x40A32000, 0x40A382C0) 与底座改动没有交叠。
4. 区间内有一块镜像里全零但运行时使用的区域：NFP quality 的状态块 [0x40A40000, 0x40A40F00)。它不在本项目落位范围内，但在合成器选出的候选窗范围内，见 AUDIT-B-02。

## 13. 问题条目

### AUDIT-B-02

- 严重程度：P3
- 所属模块：src/z8aio/compose.py（free_windows 选窗、reconciler 窗口条目）、src/z8aio/audit/windows.py、src/z8aio/audit/ramalias.py
- 受影响文件：src/z8aio/compose.py、src/z8aio/audit/windows.py、src/z8aio/audit/ramalias.py、rules/reconciliation.json
- 受影响提交：14cccfb（free_windows 进入 compose.py）、de4eadf（对账表写入窗口条目 range:0x40A32000-0x40A40F00）、8a6b9b3（ramalias.py 未覆盖启动拷贝别名）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98；底座 04.17.p0，Build ID 0xB5D0BEF5
- 涉及固件地址：候选窗 [0x40A32000, 0x40A40F00)；NFP quality 状态块 [0x40A40000, 0x40A40F00)（RAM 别名 0xA10040000）；当前落位上界 0x40A382C0
- 问题描述：合成器为 spaf 选出的换窗候选窗是 [0x40A32000, 0x40A40F00)。这个窗的上界越过了 NFP quality 模块的状态块 [0x40A40000, 0x40A40F00)。该块在镜像里全零，所以按字节差分画的占用图看不到它；但它在运行时是可写状态，NFP 的构建脚本把它当作 FORCE 区（z8quality/patcher.py 的 CODE, CONFIG, FORCE 常量，force_ram 为 0xA10040000），并自检该块在镜像里为零。free_windows 与 plan_relocation 只检查原厂和底座在该区间是否为零，没有检查这类"零但运行时占用"的块。对账表条目 range:0x40A32000-0x40A40F00 把整窗写成可用区。当前落位最高到 0x40A382C0，离 0x40A40000 还有 32,064 字节，所以现在没有实际冲突。
- 独立核验过程：读 refs/fenestra-z8/research/z8-live/nfp-builder/z8quality/patcher.py 第 10 行与第 48 行、第 61 行；读 assets/nfp_v050/manifest.json 的 units 与 relocations；在原厂、底座、合成镜像里核对 [0x40A40000, 0x40A40F00) 的非零字节数；按 compose.py 的 assert_shim_window 与 plan_relocation 的逻辑确认它们只做零检查（实验 05、12、13）。
- 实际代码或机器指令证据：patcher.py 第 10 行 CODE, CONFIG, FORCE, PNG=0x40A41000, 0x40A40F00, 0x40A40000, 0x40A20000；第 48 行 require(len(code)<=0xF000 and not any(eg[FORCE-BASE:CONFIG-BASE]),'Star code or state allocation')；第 61 行 force_rom=hex(FORCE), force_ram='0xa10040000'。合成镜像 [0x40A40000, 0x40A40F00) 非零字节数是 0（实验 05）；[0x40A382C0, 0x40A40F00) 非零字节数是 0（实验 13）。
- 根本原因：占用图只由字节差分构成，镜像里为零的运行时状态区对它不可见；窗口上界取的是底座下一处非零改动的起点 0x40A40F00，而不是 NFP 状态块的起点 0x40A40000。
- 触发条件：spaf 的 core 与 arena 合计增长超过 32,064 字节，或有人把新的跳板放在 0x40A40000 之后。此时构建仍会成功，代码会落进 NFP 的可写状态区，运行时被 NFP 覆盖。
- 实际影响：当前版本无影响。属于边界与可维护性缺陷。
- 是否可能影响刷机或设备安全：当前不会。触发后会造成运行时崩溃，不会损坏刷写过程。
- 目前测试是否能够发现：不能。tests/test_windows.py、tests/test_relocate.py 与 test_assert_shim_window 系列只验证零检查与窗口边界。
- 修复建议：在 plan_relocation 或 assert_shim_window 里把 [0x40A40000, 0x40A40F00) 声明为禁区（例如在 windows.py 加一个禁用区间表，并把 NFP 的两个已知运行时状态区 0x40950000 原址与 0x40A40000 列入）；把对账条目的窗口上界改为 0x40A40000；在 ramalias.py 的普查里加入启动拷贝缓冲区别名（RAM 等于 0xA0F80000 加 ROM 减 0x40200000）。
- 修复后需要增加的测试：构造一个占用图，使唯一候选窗覆盖 0x40A40000，断言 plan_relocation 报错；断言 compose 报告里的窗口上界不大于 0x40A40000。
- 验证状态：已验证（当前无冲突）；触发条件下的后果未实机验证。
- 结论置信度：高

## 14. 未验证事项

见第 11 节。另有一条与布局无关的说明：本报告的 RAM 别名基址 0xA0F80000 由 NFP 清单的两对别名推出，没有在反汇编里直接找到拷贝目的地址的来源表（RAM 0xA0497D030 在运行时才填充）。

## 15. 证据文件清单

| 文件 | 内容 |
|---|---|
| audit-evidence/01b_diff_summary.b.log | 三份镜像的字节分类计数与 15 个双写者字节明细 |
| audit-evidence/01_diff.truncated.b.log | 实验 01 的原始输出，被 head 截断，只到 overlay-only 游程列表的前 300 行 |
| audit-evidence/02_regions.b.log、regions.b.json | 底座 365 个归并区间、叠加层 51 个归并区间 |
| audit-evidence/04_adrp.b.log | 单元与 span 内 ADRP、ADR 普查 |
| audit-evidence/05b_refs.b.log、05c_classify.b.log | 指向 [0x40A30000, 0x40A3A000) 的字面量与 32 位字分类 |
| audit-evidence/11_copyend_consts.b.log | 0x41184D8C 拷贝终点解码与常量搜索（其中 (c) 段 Build ID 与模块 3、4 两行是脚本 bug 产生的错误值，以 11b 为准） |
| audit-evidence/12_relocate_check.b.log | core 与 arena 换窗前后的逐字差异 |
| audit-evidence/13_semantic_cross.b.log | 窗口内各单位之间空隙的全零检查、钩位附近的底座改动 |
| audit-evidence/15_ram_alias.b.log、15b_ram_mm.b.log | RAM 别名尾段与窗口别名的引用普查 |
| audit-evidence/16b_literals.b.log | 指向新窗与追加区的 64 位字面量 |
| audit-evidence/08_appended.b.log、08b_classtable.b.log | 追加区与 adapter.bin 的逐字差异、钩字目标解码、分类表引用 |
| audit-evidence/disasm.b.shims-and-sites.txt、disasm.b.hook-sites.txt | 跳板与钩位反汇编 |
| audit-evidence/writetable.b.tsv、registry.b.tsv | 写入地址总表与登记表 |
