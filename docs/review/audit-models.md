# 模型系统审计报告（D 组）

目标提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
基准提交：0e6bec1d602964cb2bbe11b15273f7b5775fd5b4
审计时间：2026-12-15
审计组：D 组（模型系统审计：PCNNP 五类主体识别模型、QData 两类自动模式模型、七类 1920 组合）
审计范围：src/z8aio/pcnnp.py、qdata.py、models.py、identity.py、release.py 的模型相关路径，scripts/build_release_patch.py，scripts/build_gui_data.py，src/z8aio_gui/model_catalog.py，model-combinations.json，release-manifest.json，refs/expeed7-models 从 a42d1848 到 ba7270a6 的提交与文档。

本报告的结论来自三份镜像的字节、原厂 MAIN 的机器指令和本组的实验输出。项目注释、设计文档和上游 README 只作为线索。
实验脚本与输出在 build/audit-exp-d/，副本在 docs/review/audit-evidence/，文件名带 .d 后缀。地址登记表是 docs/review/audit-evidence/registry.d.tsv。

## 1 结论摘要

1. 15 个修改版模型文件的路径、长度、SHA-256 与注册表全部一致。PCNNP 文件的 body 偏移等于 offset 加 header，Z8M1 头里声明的 body 长度与记录头长度等于原厂记录头里的值。QData 文件的前 16 字节与原厂载荷一致。
2. 原厂 MAIN 里一共有 9 条 PCNNP 记录，各自独占一个 64 KiB 对齐的区间。被替换的 5 条记录在区间里只有记录本身和零填充。.data 段的 ID 表与区间表按同一顺序列出这 9 个区间。没有其它记录落在被替换的 body 范围内。
3. QData 的两个区间有直接的指令证据。原厂装载函数 0x40C91F3C 用硬编码的源地址和长度把两段载荷从 ROM 拷进 DSP 工作内存。源地址 0x41D10E30 与 0x41E0F7E0、长度 0xFE9B0 与 0x108770 和注册表完全一致。两个载荷是自描述的 XM6NeuPro 文件，头部的两个长度字段相加正好等于区间长度。
4. 7 类 body 区间两两不相交，与 B 组写入表的其它 527 行、C 组底座差异区间的 775 行都没有交叉。qdata_veh 的终点等于 qdata_ani 的起点，两段相邻。
5. 1920 种组合独立枚举后逐项比较，Build ID、合成 MAIN 哈希、升级包大小、升级包哈希四项的不一致数是 0。基础 MAIN 用两种方法得到，逐字节相同。
6. 用户侧 run_build 对 7 种组合实测，产物的 MAIN 哈希、Build ID、升级包哈希都等于组合表。选 stock 的类别确实不写入。非法选择被拒绝，不产出文件。
7. GUI 目录、model-info.json、数据目录里的 15 个模型文件与注册表一致。
8. 模型文件缺失、损坏、长度错误、被调包、子模块提交不符时，compose 与 release build 都拒绝，并且不留下输出。scripts/build_release_patch.py 在子模块提交不符时不写任何文件，在模型文件损坏时已经写出新补丁，组合表与清单保持旧值。
9. 发现 P2 问题 1 个、P3 问题 5 个、P4 问题 3 个。没有 P0 与 P1 问题。所有 P2 与 P3 问题在当前仓库状态下都没有触发。

## 2 核查 1：15 个模型文件

证据：model-files.d.log、z8m1-header.d.log、layout.d.log。脚本是 01_models.d.py、01b_z8m1.d.py、10_layout.d.py。

子模块 refs/expeed7-models 的 HEAD 是 ba7270a658793eb3cb0d1136e5aa2241d54ccb0c，工作区干净。15 个文件都在 refs/expeed7-models/optimized_models/ 的 ipu 或 neupro_s 子目录下。

PCNNP 文件（9 个）：

| 类别 | 变体 | 文件 | 长度 | 与原厂 body 不同的字节数 |
|---|---|---|---|---|
| 700 | opt | PCNNP700.BIN | 1301036 | 790811 |
| 740 | opt | PCNNP740.BIN | 1165700 | 768759 |
| 744 | v2 | PCNNP744_V2.BIN | 1543790 | 1131771 |
| 744 | v3 | PCNNP744_V3.BIN | 1543790 | 1140391 |
| 744 | v3_cal | PCNNP744_V3_CAL.BIN | 1543790 | 1140394 |
| 744 | v4 | PCNNP744_V4.BIN | 1543790 | 1140663 |
| 750 | opt | PCNNP750.BIN | 1130174 | 757021 |
| 750 | cal | PCNNP750_CAL.BIN | 1130174 | 757023 |
| 754 | opt | PCNNP754.BIN | 1540614 | 1036807 |

每个文件的长度等于 body 加 0x40，整文件 SHA-256 等于注册表的 file_sha256，去掉前 0x40 字节后的 SHA-256 等于 body_sha256。前 0x40 字节是 Z8M1 私有头。头的魔数是 Z8M1，+0x10 的 body 长度等于注册表的 body，+0x1C 等于原厂记录头长度 0xF0 或 0xB0，+0x14 的 body CRC32 与 +0x3C 的头 CRC32 都与实算值一致。

任务说明里要求核对“文件头 64 字节与原厂一致”。实测这 64 字节与原厂记录头不相同，也不应该相同。原厂记录头以 PCNNP 开头，长 0xF0 或 0xB0 字节，留在固件里不写。Z8M1 头是上游工具加的包装，项目只读取它的长度和 CRC，不写入固件。能对照原厂的是三个长度字段，9 个文件全部一致。body 的前 0x3A 字节与原厂相同，差异从 +0x3A 开始，是浮点权重。

Z8M1 头的 +0x20 字段在 700、740、750、754 的文件里是资源 ID（0x2BC、0x2E4、0x2EE、0x2F2），在 4 个鸟类文件里是版本号 2、3、3、4，不是 0x2E8。项目不解析这个字段，对固件没有影响。记录为 AUDIT-D-07。

QData 文件（6 个）：

| 类别 | 变体 | 文件 | 长度 | 与原厂载荷不同的字节数 |
|---|---|---|---|---|
| qdata_ani | v1 | QDATA_ANI.BIN | 1083248 | 556027 |
| qdata_ani | cal | QDATA_ANI_CAL.BIN | 1083248 | 556029 |
| qdata_ani | v2 | QDATA_ANI_V2.BIN | 1083248 | 559916 |
| qdata_veh | v1 | QDATA_VEH.BIN | 1042864 | 539547 |
| qdata_veh | cal | QDATA_VEH_CAL.BIN | 1042864 | 539549 |
| qdata_veh | v2 | QDATA_VEH_V2.BIN | 1042864 | 551477 |

每个文件的长度等于注册表的 body，SHA-256 等于 file_sha256，前 16 字节与原厂载荷的前 16 字节相同。原厂两段载荷的 SHA-256 等于注册表的 stock_sha256，也等于上游 e7_weights/neupro_s/ 里两个原厂文件的 SHA-256。

## 3 核查 2：PCNNP 五类记录的独立定位

证据：pcnnp-records.d.log、tables.d.log、tables-raw.d.log、movz-refs.d.log、disasm.d.loader.txt、disasm.d.elfloader.txt、boundaries.d.log。

### 3.1 记录枚举

在原厂 MAIN 里搜索魔数 PCNNP，只有 9 处，全部在 64 KiB 对齐的地址上：

| ID | 文件偏移 | VA | 记录头长 | body 长 | +0x28 | 记录后的零填充 | 记录之后到 64 KiB 边界 |
|---|---|---|---|---|---|---|---|
| 700 | 0x1ED0000 | 0x42030000 | 0xF0 | 1300972 | 1301216 | 4 | 9504 字节全零 |
| 710 | 0x2010000 | 0x42170000 | 0x90 | 132470 | 132624 | 10 | 63984 字节全零 |
| 720 | 0x2040000 | 0x421A0000 | 0x90 | 249124 | 249280 | 12 | 12864 字节里有数据 |
| 740 | 0x2090000 | 0x421F0000 | 0xB0 | 1165636 | 1165824 | 12 | 13824 字节全零 |
| 744 | 0x21B0000 | 0x42310000 | 0xB0 | 1543726 | 1543904 | 2 | 28960 字节全零 |
| 750 | 0x2330000 | 0x42490000 | 0xB0 | 1130110 | 1130288 | 2 | 49360 字节全零 |
| 754 | 0x2450000 | 0x425B0000 | 0xB0 | 1540550 | 1540736 | 10 | 32128 字节全零 |
| 760 | 0x25D0000 | 0x42730000 | 0x90 | 810554 | 810704 | 6 | 41264 字节里有数据 |
| 770 | 0x26D0000 | 0x42830000 | 0xB0 | 1842602 | 1842784 | 6 | 57760 字节全零 |

记录头的三个 LE64 字段在 +0x18、+0x20、+0x28。+0x28 等于记录头加 body 之后向上对齐到 16 字节的值，对 9 条记录都成立。720 和 760 在 +0x28 之后还有非零数据，其它 7 条之后全是零。所以 +0x28 对前 5 条被替换的记录就是记录的终点。

被替换的 5 条记录，注册表的 offset、header、body、total 与上表逐项一致。每条记录头长度的 SHA-256 等于注册表的 header_sha256。

### 3.2 .data 段里的 ID 表与区间表

初始化数据段在文件 0x4B13000 处，启动时拷到 RAM 0xA02808000。文件偏移换算成 RAM 地址的公式是 RAM 等于文件偏移减 0x4B13000 再加 0xA02808000。

ID 表在文件 0x4B1E330（RAM 0xA02813330），是 9 条 20 字节记录，格式是 u64 id、u32 3、u32 序号、u32 0：

| 序号 | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|---|
| ID | 700 | 710 | 720 | 740 | 750 | 760 | 744 | 754 | 770 |

ID 表后面还有 8 条记录，ID 是 910 和 900，各 4 条。

区间表在文件 0x4B1E258（RAM 0xA02813258），是 9 条 24 字节记录，格式是 u64 起点、u64 终点、u32 0、u32 0。顺序与 ID 表的序号一致：

| 序号 | ID | 起点 VA | 终点 VA |
|---|---|---|---|
| 0 | 700 | 0x42030000 | 0x42170000 |
| 1 | 710 | 0x42170000 | 0x421A0000 |
| 2 | 720 | 0x421A0000 | 0x421F0000 |
| 3 | 740 | 0x421F0000 | 0x42310000 |
| 4 | 750 | 0x42490000 | 0x425B0000 |
| 5 | 760 | 0x42730000 | 0x42830000 |
| 6 | 744 | 0x42310000 | 0x42490000 |
| 7 | 754 | 0x425B0000 | 0x42730000 |
| 8 | 770 | 0x42830000 | 0x42A00000 |

每个起点正是上表里对应记录的起点。再往前还有三张同类的表：0x4B1E168 的 A 表列出 [0x41FB0000, 0x41FF0000) 的四段，0x4B1E218 的 B 表列出 [0x41FF0000, 0x42030000)，0x4B1E244 的 C 表用 20 字节记录再列一遍 9 个 PCNNP 区间。

### 3.3 读取这些表的代码

原厂代码用 movz 加 movk 指令装入 RAM 地址，不用 ADRP，所以主审计组的 xref.py 与 ADRP 扫描找不到引用。本组写了 movz 与 movk 的扫描脚本 movz.d.py，找到：

- 取 ID 表地址 0xA02813330 的指令在 0x40C9AB9C、0x40C9AEEC、0x40C9B330、0x40C9B434。
- 取区间表 D 地址 0xA02813258 的指令在 0x40C9AA34、0x40C9ACFC。
- 取 A 表与 B 表地址的指令在 0x40C9AC54、0x40C9AC98、0x40C9B138。

装载循环在 0x40C9A8CC。它按 ROM 0x41F20080 处的装载计划逐条执行。装载计划是 14 条 8 字节记录，每条是 u32 类型加 u32 序号，依次是 (3,0)、(0,0)、(0,1)、(0,2)、(0,3)、(1,0)、(3,2)、(3,1)、(3,3)、(3,4)、(3,5)、(3,6)、(3,7)、(3,8)。类型 0 的 4 条对应 A 表的四段，类型 1 的 1 条对应 B 表的一段，类型 3 的 9 条对应区间表 D 的全部 9 段，顺序是 700、720、710、740、750、760、744、754、770。对类型 3 的每条记录，代码取区间表 D 里该序号的起点作为源地址，取 +0x10 处的 u32 作为长度，目的地址由几个 RAM 基址相加得到，然后调用 0x40CA9AA0 做 memcpy，再调用 0x40D2B9C8。也就是说固件在启动时按 64 KiB 区间的起点整段拷贝全部 9 条 PCNNP 记录，从不引用 body 的起点。

没有定位到的部分：区间表 D 的 +0x10 长度字段在 ROM 初值里全是 0，由运行时的另一段代码填入。那段代码以及解析 PCNNP 记录头三个长度字段的代码没有找到。这项记为未验证。

### 3.4 一类一条记录的核对

ID 表里每个 PCNNP ID 只出现一次。9 个区间各自只含一条 PCNNP 记录。落在被替换的 5 个 body 范围内的其它资源记录是 0 条。全镜像没有任何 64 位字等于 body 的起点或终点。等于记录起点（也就是区间起点）的 64 位字只在 .data 的区间表里，另有 2 个指向 740 起点的字在 0x41C37978 与 0x41CB5D28。

底座 build/base-r32/main.main 与合成 build/aio/main.main 在这 5 条记录的整段范围里，除了 body 以外与原厂逐字节相同。记录头、零填充尾、区间之后的零区都没有被改动。

### 3.5 指向模型内部的指针

固件 ROM 里有大量 64 位字指向模型 body 内部的固定偏移。700 有 5495 个，集中在 0x41C4D138、0x41C9E568 等描述符表里，指向 body 的 +0x190 到 +0xF435C。740 有 234 个。744 是 0 个。750 与 754 各 2 个，看上下文是浮点数据的巧合。qdata_ani 有 6551 个，qdata_veh 有 10207 个，其中一部分是 DSP 符号表与描述符，一部分是巧合。这说明固件按固定偏移引用模型内部的块。替换模型必须保持块布局。项目的校验只有总长度与哈希，不能证明这一点。本组用两种办法给出部分证据，记为 AUDIT-D-04：

1. 长度不小于 16 字节的零游程。700 原厂与替换版各有 5509 段，起点与长度都相同的有 5475 段。744 的 4 个版本都是 2896 段全部相同。750 是 2896 段里 2876 段相同。
2. QData 的图段（前 0x40 加 gsize 字节）在原厂与全部 6 个替换版之间逐字节相同。三个数据子表里的每层 11 个 u32 偏移全部相同。标记 5A A5 A5 5A 的位置相同。

## 4 核查 3：QData 两个区间的真实含义

证据：disasm.d.loader.txt、disasm.d.elfloader.txt、qdata-layers.d.log、boundaries.d.log、layout.d.log。

### 4.1 原厂代码

函数 0x40C91F3C 有两个参数，w0 是资源种类，w1 是强制标志。它先保证 RAM 0xA02E803E0 处的基址指针已初始化为 0xA01800000，再用 ROM 0x4167CA68 的 6 项跳转表分派：

| 种类 | 代码位置 | 源 | 长度 | 目的 |
|---|---|---|---|---|
| 0 | 0x40C91F6C | ELF 文件 0x4167CAA0 | 由 ELF 头决定 | 装载函数收到的两个参数是基址与基址加 0x10000 |
| 1 | 0x40C91F98 | ELF 文件 0x41725BD0 | 由 ELF 头决定 | [基址加 0x250000, 基址加 0x260000) |
| 2 | 0x40C91FC8 | ELF 文件 0x41795120 | 由 ELF 头决定 | [基址加 0x4A0000, 基址加 0x4B0000) |
| 3 | 0x40C91FFC | 0x41D10E30 | 0 | 基址加 0xAF0000 |
| 4 | 0x40C9206C | 0x41D10E30 | 0xFE9B0 | 基址加 0xC70000 |
| 5 | 0x40C920DC | 0x41E0F7E0 | 0x108770 | 基址加 0xDF0000 |

种类 4 的关键指令：

    0x40c9209c: mov x2, #0xe9b0
    0x40c920a0: movk x2, #0xf, lsl #16          ; x2 = 0xFE9B0
    0x40c920b8: add x9, x0, w2, uxtw            ; 越界检查
    0x40c920c8: mov x1, #0xe30
    0x40c920cc: movk x1, #0x41d1, lsl #16       ; x1 = 0x41D10E30
    0x40c92148: bl 0x40ca95fc                   ; memcpy(dst, src, len)

种类 5 的关键指令：

    0x40c9210c: mov x2, #0x8770
    0x40c92110: movk x2, #0x10, lsl #16         ; x2 = 0x108770
    0x40c92138: mov x1, #0xf7e0
    0x40c9213c: movk x1, #0x41e0, lsl #16       ; x1 = 0x41E0F7E0

源地址换成文件偏移是 0x1BB0E30 与 0x1CAF7E0，长度换成十进制是 1042864 与 1083248，与注册表 qdata.py 的 offset 和 body 完全一致。长度是代码里的立即数，不读文件头。目的地址在 [0xA01800000, 0xA02800000) 这 16 MiB 的工作内存里，代码在 memcpy 之前检查越界。

调用方在 0x40CC71F8、0x40CC721C、0x40CC7248、0x40CC7308，属于同一个启动状态机。状态机先装三个 DSP ELF，再装 PCNNP 记录，最后在两个状态里分别装种类 4 与种类 5。装载完成后在 RAM 0xA02E803E8 加种类处写入已装载标志。

### 4.2 载荷本身的格式

两段载荷都是 XM6NeuPro 文件。开头是 u32 9 加字符串 XM6NeuPro，+0x40 是 u32 图段长度，+0x44 是 u32 数据段长度。

| 载荷 | 文件偏移 | 图段长度 | 数据段长度 | 0x40 加两段 | 注册表长度 |
|---|---|---|---|---|---|
| 0x41D10E30 | 0x1BB0E30 | 0x30C0 | 0xFB8B0 | 0xFE9B0 | 1042864 |
| 0x41E0F7E0 | 0x1CAF7E0 | 0x3380 | 0x1053B0 | 0x108770 | 1083248 |

两个长度都由载荷自己的头决定，与装载代码里的立即数一致。替换版的这两个字段与原厂相同。

按图段里的层记录读出输出通道数。0x1CAF7E0 的两个输出层是 30 通道，中间有一层 96 通道。0x1BB0E30 的两个输出层是 26 通道。这与上游标注的动物 30 通道、车辆 26 通道一致。DSP 固件的断言字符串里同时有 AnimalDetection 与 VehicleDetection 两类。哪个地址对应哪个名字沿用上游的命名，本组没有在 DSP 代码里逐个绑定。

### 4.3 区间首尾与相邻数据

qdata_veh 的起点 0x1BB0E30 前面是 DSP 的段表和节名表（.data.internal.cdnn.memory 等字符串在 0x1BB0A40 附近）。段表与收尾字段占 0x1BB0B30 到 0x1BB0E30。载荷开头 0x40 字节是 09 00 00 00 加 XM6NeuPro 加零。载荷最后 16 字节是 00 01 02 到 0F 的顺序表。

qdata_ani 的起点 0x1CAF7E0 等于 qdata_veh 的终点，前面 0x40 字节就是 qdata_veh 的最后 0x40 字节。开头同样是 09 00 00 00 加 XM6NeuPro。终点 0x1DB7F50 之后是 0xDEADBEEF 标记、u32 0、字节 0x10 加字符串 DSPRMFL，再往后是带函数指针 0x40C938EC 等的结构。这些都不是 XM6NeuPro 数据。

合成 MAIN 在两段载荷之外的这些相邻数据与原厂逐字节相同。

### 4.4 上游提交里这两个地址的来源

refs/expeed7-models 从 a42d1848 到 ba7270a6 有 3 个提交：3b058e7 新增 PCNNP744_V4.BIN、QDATA_VEH_V2.BIN、QDATA_ANI_V2.BIN，9450be4 改一张图的标题，ba7270a 加 744 的场景说明与基准表。上游的 README、MANIFEST.json、SHA256SUMS.txt 和 measurement/cdnn/NOTES.md 都没有写固件偏移。上游只给出两个原厂文件 e7_weights/neupro_s/qdata_animal.bin 与 qdata_vehicle.bin 的长度和 SHA-256。本组把这两个文件与原厂 MAIN 的两段区间逐字节比较，完全相同。本项目的 qdata.py、BASELINE.md 第 74 行和设计文档第 9 到 10 行写了偏移，没有写来源。偏移正确的直接证据是本报告 4.1 节的装载指令。

### 4.5 DSP 侧

0x41795120 的 ELF 是 CEVA DSP 程序。它的程序头里有一个数据段，链接地址 0x41CF0000，长 0x434480，数值上覆盖两段 QData 载荷的 ROM 地址，还覆盖到 PCNNP 700 区间的前 0x4480 字节。这个段的内容与 ROM 同地址的数据完全不同。ARM 侧的 ELF 装载函数 0x40C92194 对链接地址大于 0x40000000 的段调用 0x40CB6AF0 做地址换算，换算表在 RAM 0xA02814340，每条 24 字节。种类 0x60 那一条在 ROM 初值里全是 0，运行时才填。所以 DSP 实际从哪个 RAM 地址读取 QData 载荷没有追到。这项记为未验证。

## 5 核查 4：区间交叉

证据：intersections.d.log。脚本是 04_intersect.d.py。

7 个 body 区间（文件偏移）：

| 类别 | 区间 | 长度 |
|---|---|---|
| qdata_veh | [0x1BB0E30, 0x1CAF7E0) | 1042864 |
| qdata_ani | [0x1CAF7E0, 0x1DB7F50) | 1083248 |
| 700 | [0x1ED00F0, 0x200DADC) | 1300972 |
| 740 | [0x20900B0, 0x21AC9F4) | 1165636 |
| 744 | [0x21B00B0, 0x2328EDE) | 1543726 |
| 750 | [0x23300B0, 0x2443F2E) | 1130110 |
| 754 | [0x24500B0, 0x25C8276) | 1540550 |

两两相交是 0 对。把 PCNNP 的区间放大到整条记录（含记录头与零填充尾）后两两相交仍是 0 对。

与其它写入的交叉：

- docs/review/audit-evidence/writetable.b.tsv 共 534 行。去掉 owner 为 z8aio/pcnnp 与 z8aio/qdata 的 7 行后，其余 527 行与 7 个区间的交叉是 0。7 行模型行的 va、长度与注册表一致，disposition 都是 applied。
- build/audit-compose/applied.tsv 共 108 行，pcnnp 5 行、qdata 2 行，其余 101 行与 7 个区间的交叉是 0。
- docs/review/audit-evidence/base-diff-ranges.c.tsv 共 775 行，与 7 个区间的交叉是 0。最近的底座差异区间离 qdata 两段有 6206067 字节以上，离 PCNNP 五段有 3780408 字节以上。

## 6 核查 5：1920 组合的独立枚举

证据：enum-1920.d.log、enum-1920.d.tsv。脚本是 05_enum.d.py。脚本不调用 scripts/build_release_patch.py 的任何函数。

键与枚举：

- 注册表的类别按键升序是 700、740、744、750、754、qdata_ani、qdata_veh。
- 变体集合是 700 {opt, stock}，740 {opt, stock}，744 {stock, v2, v3, v3_cal, v4}，750 {cal, opt, stock}，754 {opt, stock}，qdata_ani {cal, stock, v1, v2}，qdata_veh {cal, stock, v1, v2}。乘积是 1920。
- 本组的 1920 个键与组合表的 1920 个键集合相等，没有重复。表里的键按码点升序排列。每个键的 7 个类别顺序都正确，没有非法变体值。
- 默认组合是 700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2，与表的 default_combination 相同。
- schema 是 z8-modfusion-model-combinations/v2，firmware_version 是 05.01.p1。

基础 MAIN 用两种方法得到：

1. compose(include_models=False) 输出到 build/audit-exp-d/compose-base/。SHA-256 是 6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b，Build ID 是 0x97D1176C。
2. 把 build/aio/main.main 的 7 个区间还原成原厂字节，再重算 Build ID 并写回。SHA-256 与 Build ID 同上。

两种结果逐字节相同。它们等于组合表的 base_main_sha256 与 base_build_id，等于清单的 base_main.sha256 与 base_build_id。

1920 项逐项比较：

| 字段 | 比较数 | 不一致 |
|---|---|---|
| build_id | 1920 | 0 |
| target_main_sha256 | 1920 | 0 |
| output_size | 1920 | 0 |
| output_sha256 | 1920 | 0 |

Build ID 由本组自己实现：把文件偏移 0x9E060 处 4 字节清零，取整镜像 SHA-256 的前 4 字节按小端解读，再或上 0x01000000。升级包由本组直接调用 refs/z8-card-wav 的 z8cardwav.envelope 与 z8cardwav.stack.pack 重封，模块名由版本号 05.01.p1 派生成 eg2070_0501p1.bi。

1920 个 Build ID、1920 个合成 MAIN 哈希、1920 个升级包哈希都互不相同。升级包大小只有一种，是 99099685 字节。全 stock 组合的 Build ID 是 0x97D1176C，MAIN 与升级包哈希等于基础 MAIN 与基础升级包。默认组合的 Build ID 是 0xF9CAEA98，MAIN 哈希 8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6，升级包哈希 1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e，等于 release-manifest.json，也等于 build/aio/ 下的两个产物文件。

## 7 核查 6：scripts/build_release_patch.py 的三个问题

证据：build-release-patch.d.log。脚本是 14_check6.d.py、13_failpaths.d.py。

### 7.1 _compute_combination 写入时不查越界与类别间重叠（AUDIT-D-02，P3）

第 92 行是 buf[start : start + cat.body] = body。写入循环本身没有检查。越界由上游间接拦住：第 52 到 65 行的 _load_verified_bodies 对 15 个变体逐个调用 derive_models，derive_pcnnp 与 derive_qdata 都有记录越界检查。实验把一个类别的 offset 改到镜像末尾，derive_models 抛出 RuntimeError。

类别之间的重叠没有人拦。_load_verified_bodies 每次只让一个类别取非 stock 值，WriteSet 里只有一个写入，互斥检查不起作用。compose 的调用是 include_models=False，也不经过模型写入。实验在注册表里加入一个与 744 区间完全相同的类别 744x：

- derive_models(selection 含 744 与 744x) 抛出 ValueError，信息是 overlapping writes in one set。
- _load_verified_bodies 不报错，返回 19 个载荷。
- 按 sorted 键顺序写入时 744 后写 744x，最终字节是 744x 的。

当前注册表没有重叠（第 5 节），问题没有触发。

### 7.2 第 263 行 device_verified 取默认值 True（AUDIT-D-01，P2）

第 263 行是 "device_verified": raw_manifest.get("device_verified", True)。脚本直接读 JSON，不经过 release.load_manifest。输入清单缺这个字段时，输出的新清单写成 true。同一个文件交给 release.load_manifest 会被拒绝，错误是 missing required field 'device_verified'。两个读取方的规则不一致。

另一个风险是沿用旧值。脚本每次都把输入清单里的旧值原样写进新清单，不看模型、底座或组合表是否变了。当前清单的值是 false，所以现在没有影响。

### 7.3 重复键被静默覆盖（不构成风险）

第 231 行 combinations[key] = entry 在键重复时后者覆盖前者。键来自 itertools.product 的笛卡尔积，每个类别的变体键在一个 dict 里天然唯一。实验枚举得到 1920 个键，全部唯一。只有注册表本身被改成两个类别同名时才可能出现重复，而那时 normalize_selection 已经先出错。并入 AUDIT-D-02 记录，不单独立项。

### 7.4 补充发现：分三步落盘（AUDIT-D-03，P3）

脚本第 197 行先写补丁，第 253 行写组合表，第 301 行写清单。用 runpy 执行原脚本并改掉模型目录后：

- 子模块提交不符：在第 150 行 assert_submodule_pin 处抛出 RuntimeError，三个输出文件都没有写。
- 模型损坏或缺失：在第 3 步 _load_verified_bodies 处抛出 RuntimeError。此时补丁文件已经写出，1951745 字节。组合表没有写。清单是实验预先放进去的旧副本，没有被改写。

## 8 核查 7：用户侧路径

证据：runbuild.d.log。脚本是 12_run_build.d.py。

release.py 的路径是：run_build 用 normalize_selection 补全选择，用 combination_key 得到键，用 load_combinations 读表并按键取期望值，_apply_models 调用 derive_models 得到写入并落到 base MAIN 上，重算 Build ID，与期望的 Build ID 与 MAIN 哈希比对。GUI 传给 run_build 的是 ModelSelectorCard.selection()，内容是 {类别键: 下拉框的 currentData}，currentData 就是注册表的变体键。

实测 7 种组合，models_dir 交替使用子模块路径（None）与 GUI 数据目录 build/gui-data/models：

| 组合 | 写入数 | exit | 升级包哈希等于表 | MAIN 哈希等于表 | Build ID |
|---|---|---|---|---|---|
| 全 stock | 0 | 0 | 是 | 是 | 0x97D1176C |
| 默认 | 7 | 0 | 是 | 是 | 0xF9CAEA98 |
| 只改 744 为 v2 | 7 | 0 | 是 | 是 | 0x1B67A41D |
| 只把 qdata_veh 改为 stock | 6 | 0 | 是 | 是 | 0x3FF9094E |
| 全部非默认（700:stock 740:stock 744:v3 750:opt 754:stock qdata_ani:cal qdata_veh:v1） | 4 | 0 | 是 | 是 | 0xD97609C5 |
| 表里码点最大的键（700:stock 740:stock 744:v4 750:stock 754:stock qdata_ani:v2 qdata_veh:v2） | 3 | 0 | 是 | 是 | 0x75745882 |
| 只给一个键 {"qdata_ani": "v1"} | 7 | 0 | 是 | 是 | 0x4D2BF25A |

对每个产物，本组用自己的解析器从升级包取回 MAIN，再与基础 MAIN 比较 7 个区间：与基础 MAIN 不同的区间正好是选了非 stock 的类别，等于原厂的区间正好是选了 stock 的类别。全 stock 组合的 MAIN 与基础 MAIN 逐字节相同。所以 stock 选项确实跳过写入。

三种非法或空选择：

- {"744": "v9"}：exit 1，检查项 models.selection 失败，没有输出文件。
- {"999": "opt"}：exit 1，同样失败，没有输出文件。
- {}：按默认组合处理，exit 0，产物等于默认组合。

run_verify 对默认、只改 744、只改 qdata_veh 三个产物实测：按升级包哈希反查到正确的组合键，再按 _selection_from_combination_key 还原选择并重算，exit 0，报告的 combination_key 与生成时一致。

## 9 核查 8：GUI 一致性

证据：gui-consistency.d.log。脚本是 11_gui.d.py。

- model_catalog.CATALOG 的 7 个类别键与 z8aio.models.CATEGORIES 相同。每类的标签相同，default_variant 相同，变体键集合相同。
- 每个变体的界面名称里括号内的文件名与注册表的 file 相同。名称里带“推荐”的变体正好是该类的默认变体。
- MODEL_GROUPS 分两组，对象分类模型（qdata_ani、qdata_veh）在前，主体识别模型（700 到 754）在后，7 个类别各出现一次。
- MODEL_FILES 与 MODEL_EXPECTED 由注册表派生，15 个文件，哈希全部等于注册表。
- build/gui-data/ 里的 model-info.json 与 render_model_info_json() 的输出逐字节相同。release-manifest.json、model-combinations.json 与仓库文件相同。补丁与 build/aio 的补丁相同。
- build/gui-data/models/ 的 15 个文件与子模块 optimized_models 里的对应文件逐字节相同。

## 10 核查 9：失败路径

证据：failpaths.d.log、failpaths-extra.d.log。脚本是 13_failpaths.d.py、13b_failpaths_extra.py 的副本 13b_failpaths_extra.d.py。全部在 build/audit-exp-d/fail/ 的副本上做，没有动子模块。

九种破坏方式：缺文件、改 body 一个字节、加长 16 字节、减短 1 字节、用长度不同的 740 文件冒充 744_V4、用长度相同的 744_V3 冒充 744_V4、改 Z8M1 魔数、改 QData 第一个字节，以及改 Z8M1 头的 body 长度并修正头 CRC（对默认会用到的 PCNNP750_CAL.BIN）。

| 入口 | 结果 |
|---|---|
| derive_models 直接调用 | 9 种都抛 RuntimeError，信息指明文件与原因。全 stock 选择时读 0 个文件，返回 0 个写入 |
| compose(include_models=True) | 都抛异常。事先放在输出目录里的标记文件原样保留，没有 main.main、升级包或 report.json |
| compose，子模块提交不符（改 SUBMODULE_PIN） | 抛 RuntimeError，输出目录原样保留 |
| release.run_build | 都 exit 1，报告 result 为 FAIL，失败项是 models.apply，目录里只有 verification.json，没有升级包 |
| run_build，缺的文件对应的类别选 stock | exit 0，正常产出 |
| 不可读文件（chmod 000） | derive_models 抛 PermissionError。run_build 把它归到 models.apply 失败，exit 1，没有输出。compose 抛 PermissionError，输出目录保留 |
| 用目录冒充文件 | 按缺文件处理 |
| scripts/build_release_patch.py，提交不符 | 不写任何输出 |
| scripts/build_release_patch.py，模型损坏或缺失 | 补丁已写出，组合表与清单未写（见 7.4） |

失败后不留下半成品这一点，对 compose 与 release build 成立。对 scripts/build_release_patch.py 只成立一半，见 AUDIT-D-03。

## 11 核查 10：模型性能指标的来源

以下数字只记录来源，不当作真机结论。

上游 refs/expeed7-models（ba7270a6）：

- README.md 与 README.zh-CN.md 第二部分的 16 行表格，例如 PCNNP 700 “暗光 mAP +6.0 pp、小目标 2.6×、误报降 17.3%”，QData Animal Opt v2 “Clean F1 55.0%、非目标净帧 97.3%”，推理延迟“增加 0.0 ms”。
- README 第 156 到 157 行的 CAL 版本对照表。
- benchmarks/ 目录的 JSON 与 PNG。
- measurement/cdnn/NOTES.md 写明这些是离线仿真，并标出哪些结论是 E（字节或行为证实）、A（假设）、I（推断）。斜率 0.125 是推断值。

本项目：

- src/z8aio_gui/model_catalog.py 的 metrics 元组，共 21 个变体各 3 条，文字来自上游 README.zh-CN.md。
- docs/analysis/pcnnp-r17.md 第五节摘录上游数字，并写明是离线测量。
- docs/release-user-guide.md 第 152 行写明“这些数字不是 ModFusion 的真机测量结果”。
- BASELINE.md 第 85 行与 README.md 第 7 行写明本版没有做 z8-qemu 冒烟与真机验证。release-manifest.json 的 device_verified 是 false。

没有真机结论的模型：PCNNP744 的 v2、v3、v4 三个版本，全部 6 个 QData 版本，在本项目里都没有真机记录。04.06.p1 时期的真机验证覆盖的是 700、740、754 的 opt，744 的 v3_cal 与 750 的 cal，结论由维护者提供，本组无法复核。

## 12 问题条目

### AUDIT-D-01

- 严重程度：P2
- 所属模块：scripts/build_release_patch.py（发布清单生成）
- 受影响文件：scripts/build_release_patch.py、release-manifest.json
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：所有由该脚本生成的清单。当前是 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：无（构建脚本）
- 问题描述：第 263 行用 raw_manifest.get("device_verified", True) 生成新清单的真机验证字段。输入清单缺这个字段时输出 true。输入清单有这个字段时原样沿用，不检查模型、底座或组合表是否已经更换。
- 独立核验过程：读代码。用 14_check6.d.py 做两个实验：把清单的 device_verified 删掉后求值 get 的默认值，结果是 True。把同一份清单交给 release.load_manifest，抛出 ManifestError。
- 实际代码或机器指令证据：scripts/build_release_patch.py 第 263 行。src/z8aio/release.py 第 200 到 206 行对缺失或非布尔值一律拒绝。
- 根本原因：脚本绕过 load_manifest 直接读 JSON，并且把上一版的状态字段当成与内容无关的常量传递。
- 触发条件：开发者的输入清单缺字段，或者上一版清单是 true 之后换了模型或底座而没有手动改回 false，然后运行脚本并发布。
- 实际影响：新清单与命令行套件 README 会写“已完成真机验证”，而产物没有验证过。当前清单是 false，没有触发。
- 是否可能影响刷机或设备安全：不影响刷写过程。影响的是用户对验证状态的判断。
- 目前测试是否能够发现：tests/test_release_tool.py 第 153 行只测 load_manifest 拒绝缺字段，没有测试脚本的输出。
- 修复建议：脚本改为调用 load_manifest 校验输入，或者字段缺失时直接报错退出。模型、底座或组合表变化时把字段重置为 false，并在脚本输出里提示。
- 修复后需要增加的测试：输入清单缺 device_verified 时脚本必须失败且不写文件。输入 true 且模型哈希变化时输出必须是 false。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-02

- 严重程度：P3
- 所属模块：scripts/build_release_patch.py（组合表生成）
- 受影响文件：scripts/build_release_patch.py
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：无（当前注册表无重叠、无越界）
- 涉及固件地址：无
- 问题描述：_compute_combination 第 92 行直接切片写入 body，不检查越界，也不检查类别之间是否重叠。越界由 _load_verified_bodies 里的 derive_models 间接拦住。类别之间的重叠在脚本的流程里没有任何一处检查。
- 独立核验过程：14_check6.d.py 在注册表里加入与 744 同区间的类别 744x，分别调用 derive_models、_load_verified_bodies 和写入循环。另把一个类别的 offset 改到镜像末尾。另演示 Python 切片在起点等于长度时追加、在起点大于长度时不写。
- 实际代码或机器指令证据：derive_models 抛出 ValueError（overlapping writes in one set）。_load_verified_bodies 返回 19 个载荷，不报错。按 sorted 键写入后 744x 覆盖 744。越界类别被 derive_models 的记录越界检查拒绝。
- 根本原因：校验与写入分散在两处。写入循环假定载荷和区间已经一一对应，但只校验了单个类别。
- 触发条件：有人改 CATEGORIES 时让两个类别的区间相交。当前注册表没有这种情况（第 5 节）。
- 实际影响：组合表会按“后写的类别为准”算出哈希。release 侧 _apply_models 按偏移排序写入，写入顺序可能不同，run_build 会在 Build ID 比对处失败。完整 compose 会在 WriteSet 处失败。所以后果是构建失败，不是错误固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：tests/test_models.py 的表完整性测试会检查注册表两两不相交，能发现注册表层面的重叠。脚本自身没有防御。
- 修复建议：在 _compute_combination 或 _load_verified_bodies 里对全部非 stock 类别调用一次 derive_models，让 WriteSet 做互斥检查。写入前断言 start 加 body 长度不超过镜像长度。
- 修复后需要增加的测试：注册表出现重叠类别时脚本必须失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-03

- 严重程度：P3
- 所属模块：scripts/build_release_patch.py（输出落盘）
- 受影响文件：scripts/build_release_patch.py、build/aio/Z_8_AIO_0501p1.patch、model-combinations.json、release-manifest.json
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：脚本分三次写文件：第 197 行写补丁，第 253 行写组合表，第 301 行写清单。第 3 步失败时补丁已经是新的，组合表与清单还是旧的。三次写入都不是原子写。
- 独立核验过程：13_failpaths.d.py 第 4 节用 runpy 执行原脚本，在进程内把模型目录指向损坏或缺失的副本，然后检查三个输出路径。
- 实际代码或机器指令证据：模型损坏与模型缺失两种情况下，补丁文件存在且是 1951745 字节，组合表不存在，清单是旧副本。子模块提交不符时三个文件都不存在。
- 根本原因：输出没有先写到临时文件再统一改名，失败时也没有回滚。
- 触发条件：第 3 步的 1920 次计算开始后出错，例如模型文件损坏、子模块文件被改、工作进程异常。
- 实际影响：build/aio 下留下与清单不一致的新补丁。scripts/build_gui_data.py 与 release.load_patch 都按清单哈希校验补丁，不一致时会拒绝，所以不会带着错误状态发布。开发者在重新运行之前会看到一个半新的目录。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：没有测试覆盖脚本中途失败。
- 修复建议：三个文件都先写临时文件，全部成功后依次改名。任一步失败时删除本轮已写的文件。
- 修复后需要增加的测试：在第 3 步注入异常，断言三个输出文件都保持原状。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-04

- 严重程度：P3
- 所属模块：模型层（PCNNP 与 QData）
- 受影响文件：src/z8aio/pcnnp.py、src/z8aio/qdata.py
- 受影响提交：2234548（2026-12-11）、6b58867（2026-12-15）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98 及其它 1919 个组合
- 涉及固件地址：PCNNP 700 body [0x420300F0, 0x4216DADC)，740 body [0x421F00B0, 0x4230C9F4)，QData 两段 [0x41D10E30, 0x41E0F7E0) 与 [0x41E0F7E0, 0x41F17F50)。引用方在 ROM 0x41C4D138、0x41C9E568、0x41795280、0x41C3C3F8 等表
- 问题描述：固件 ROM 里有成千上万个 64 位指针指向模型内部固定偏移。替换模型只有保持内部块布局，这些指针才继续指向同类数据。项目只校验总长度与哈希，没有校验布局的手段。这是替换机制的固有风险，不是代码错误。
- 独立核验过程：08_interior_refs.d.py 与 09_ptr_tables.d.py 普查指向 body 内部的 64 位字。10_layout.d.py 比较原厂与替换版的零游程布局、图段、子表偏移。
- 实际代码或机器指令证据：700 有 5495 个内部指针，qdata_veh 有 10207 个，qdata_ani 有 6551 个，740 有 234 个。零游程（不小于 16 字节）起点与长度相同的比例：700 是 5475/5509，740 是 2854/2894，744 四个版本是 2896/2896，750 是 2876/2896，754 是 2854/2894，qdata_ani 是 1383/1383，qdata_veh 是 1343 到 1345/1357。QData 图段逐字节相同，子表偏移全部相同。
- 根本原因：模型文件格式没有公开规范，块布局只能靠“同一工具产出、同一长度”来推断。
- 触发条件：上游某天发布同长度但块布局不同的模型，而注册表的长度与哈希照常更新。
- 实际影响：IPU 或 DSP 读到类型不对的数据，表现为识别异常或报错。本版默认组合与各变体的布局证据是部分一致，没有发现异常。
- 是否可能影响刷机或设备安全：不影响刷写。最坏情况是主体识别或自动模式检测失效。
- 目前测试是否能够发现：不能。现有测试只比对长度与哈希。
- 修复建议：在 pcnnp.py 与 qdata.py 的说明里写明这个前提。换新版模型时增加布局比对（零游程、图段、子表偏移），并先做真机验证。
- 修复后需要增加的测试：对新模型文件做零游程与图段比对的测试，差异超过阈值时构建失败。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-D-05

- 严重程度：P3
- 所属模块：GUI 模型说明
- 受影响文件：src/z8aio_gui/model_catalog.py、src/z8aio_gui/widgets.py、build/gui-data/model-info.json
- 受影响提交：01fe569（2026-12-14）、6b58867（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：问号弹出的模型说明卡片直接显示上游的指标文字，例如“暗光高 ISO mAP 提升 +6.0 pp”。卡片没有说明这些数字来自上游离线测量，也没有说明本版没有真机验证。只有两个 QData CAL 变体的“适用场景”里写了“离线测量，尚未在相机上实测”。
- 独立核验过程：读 model_catalog.py 第 70 到 360 行与 widgets.py 第 452 到 540 行的弹出卡片代码。对照设计规格 docs/superpowers/specs/2026-12-11-pcnnp-models-design.md 第 10 节第 2 条，它要求对外文档声明检测效果未上机验证。
- 实际代码或机器指令证据：widgets.py 的弹出卡片只拼接 name、summary、scenarios、metrics 四段文字，没有固定的来源说明。model_catalog.py 里含“离线测量”字样的只有第 295 行与第 346 行。
- 根本原因：指标文字从上游 README 原样搬入，来源说明留在了用户指南里，没有进入界面。
- 触发条件：用户打开问号卡片阅读指标。
- 实际影响：用户可能把离线指标当成本版固件在相机上的表现。默认的 744 V4 与 QData V2 在本项目里没有真机记录。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：tests/test_gui_app.py 只检查卡片有文字、无图片，不检查来源说明。
- 修复建议：在卡片标题下加一行固定文字，例如“以下数字来自上游离线测量，本版未做真机验证”。
- 修复后需要增加的测试：断言弹出卡片包含来源说明文字。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-06

- 严重程度：P3
- 所属模块：文档（模型默认值表述）
- 受影响文件：docs/release-user-guide.md
- 受影响提交：6b58867（2026-12-15）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：无
- 问题描述：docs/release-user-guide.md 第 152 行写“鸟类和车辆主体识别模型采用阈值校准版本”。当前鸟类默认是 744 的 v4（PCNNP744_V4.BIN，上游称姿态均衡档），不是阈值校准的 v3_cal。车辆默认是 cal，这一半正确。
- 独立核验过程：读 src/z8aio/pcnnp.py 的 CATEGORIES，744 的 default_variant 是 v4，750 的 default_variant 是 cal。读用户指南第 152 行。
- 实际代码或机器指令证据：pcnnp.py 中 key="744" 的条目 default_variant="v4"。release-manifest.json 的 combinations.default 是 700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2。
- 根本原因：6b58867 把默认值从 v3_cal 换成 v4 时没有同步这一句。
- 触发条件：阅读用户指南。
- 实际影响：用户对默认鸟类版本的类型理解错误。功能不受影响。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：文档测试只核对哈希与 Build ID。
- 修复建议：把该句改为“车辆主体识别模型采用阈值校准版本，鸟类采用 V4，自动模式两类默认采用 V2”。
- 修复后需要增加的测试：无（文档）。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-07

- 严重程度：P4
- 所属模块：模型文件格式（上游）
- 受影响文件：refs/expeed7-models/optimized_models/ipu/PCNNP744_V2.BIN、PCNNP744_V3.BIN、PCNNP744_V3_CAL.BIN、PCNNP744_V4.BIN
- 受影响提交：505be07（2026-12-14，子模块换到 ba7270a6）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无（Z8M1 头不写入固件）
- 问题描述：Z8M1 头 +0x20 字段在 700、740、750、754 的文件里是资源 ID，在 4 个鸟类文件里是版本号 2、3、3、4。
- 独立核验过程：01b_z8m1.d.py 逐字段解码 9 个文件的头。
- 实际代码或机器指令证据：z8m1-header.d.log。例如 PCNNP744_V4.BIN 的 f20 是 0x4，PCNNP700.BIN 的 f20 是 0x2bc。
- 根本原因：上游打包工具对不同模型用了不同字段含义。
- 触发条件：只有当本项目开始解析 +0x20 来识别模型时才有影响。现在不解析。
- 实际影响：无。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在 pcnnp.py 的注释里写明 Z8M1 头只有 +0x10 与两个 CRC 可靠，不要依赖 +0x20。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-08

- 严重程度：P4
- 所属模块：src/z8aio/release.py（run_verify）
- 受影响文件：src/z8aio/release.py
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：无（当前 1920 个升级包哈希互不相同）
- 涉及固件地址：无
- 问题描述：run_verify 第 1437 行用字典推导按 output_sha256 反查组合，两个组合的升级包哈希相同时后者覆盖前者，没有检查唯一性。
- 独立核验过程：读代码。05_enum.d.py 统计 1920 个升级包哈希的唯一性。
- 实际代码或机器指令证据：1920 个 output_sha256 互不相同。
- 根本原因：反查表建立时没有断言。
- 触发条件：组合表里出现重复的升级包哈希。
- 实际影响：当前无。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：tests/test_models.py 的 1920 组合测试会检查唯一性。
- 修复建议：load_combinations 里断言 output_sha256 互不相同。
- 修复后需要增加的测试：构造两条相同 output_sha256 的组合表，断言加载失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-09

- 严重程度：P4
- 所属模块：模型层文档
- 受影响文件：src/z8aio/qdata.py、BASELINE.md
- 受影响提交：6b58867（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：qdata.py 的模块说明与 BASELINE.md 第 74 行写了两个 QData 偏移，没有写它们怎么得到。仓库里没有任何文档记录 0x1CAF7E0 与 0x1BB0E30 的依据。
- 独立核验过程：全仓搜索这两个偏移与长度。本组从原厂装载函数 0x40C91F3C 的 movz 与 movk 指令找到同样的地址与长度（第 4 节）。
- 实际代码或机器指令证据：disasm.d.loader.txt 里 0x40C92058 到 0x40C92144。
- 根本原因：实现时只有测试断言，没有留下定位依据。
- 触发条件：维护者以后核对或更换 QData 模型。
- 实际影响：审计与维护时需要重新逆向。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在 BASELINE.md 或 docs/analysis/ 下写一节 QData 定位依据，引用 0x40C91F3C 的两条 memcpy 与载荷自描述头。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

## 13 未验证事项

1. 解析 PCNNP 记录头并给区间表 D 填运行时长度的那段代码没有定位到。缺少的是对 9 个区间起点做间接取址的代码路径。
2. IPU 实际拷贝 PCNNP 记录的长度在 ROM 里是 0，运行时才填，无法静态得到。
3. DSP 读取 QData 载荷的 RAM 地址。换算表 RAM 0xA02814340 的 0x60 号记录在 ROM 里全零，DSP 指令集本组没有反汇编。
4. 模型内部块布局与原厂的一致性只有部分证据（AUDIT-D-04）。
5. 真机上全部 15 个模型的识别率、速度、误报与稳定性。z8-qemu 没有 IPU 与 NeuPro 的设备模型。
6. 两个 QData 载荷与“动物”“车辆”名字的绑定。本组只按通道数 30 与 26 区分了两段，名字沿用上游。
7. scripts/build_release_patch.py 的完整 1920 次计算在子模块提交不符时的行为，本组用 runpy 执行原脚本并改常量来代替，没有改动真实子模块。
8. compose 在第 7 步重封之后、写文件途中失败时的行为没有实验。
9. build/gui-data/ 是主审计组已经生成的目录，本组只做比对，没有重新运行 scripts/build_gui_data.py。

## 14 跨模块依赖

1. B 组：本组直接引用了 writetable.b.tsv 与 base-diff-ranges.c.tsv，结论是零交叉。registry.d.tsv 里 7 条模型行的 va 与长度与 writetable.b.tsv 一致。
2. C 组：FENESTRA r32 底座改写了 DSP ELF 文件 0（0x4167CAA0 起，约 148459 字节不同）。这个 ELF 是同一个装载函数 0x40C91F3C 的第 0 类资源。QData 的 DSP 侧消费代码是否在这个 ELF 里，本组没有确认。请 C 组在审计上游时留意。
3. E 组：release.py 的 _apply_models 写入循环与 scripts/build_release_patch.py 一样靠 derive_models 的越界检查间接保护。run_verify 的反查字典见 AUDIT-D-08。AUDIT-D-01 的严重程度请主审计组复核。
4. F 组：AUDIT-D-05 的界面改动归 GUI。另外 tests/test_gui_app.py 第 599 行的测试名显示真机验证状态标签已从主窗口与帮助栏移除，本组没有追到它现在显示在哪里。
5. H 组：AUDIT-D-06 的文档改动归文档。docs/review/2026-12-15-fenestra-z8-V71.7-r32-docs-verification.md 的 D3-05 已经指出 QData 偏移缺依据，本组补充了固件证据。
6. 主审计组：model-combinations.json 与 release-manifest.json 的复现结果与本组一致。

## 15 证据文件

| 文件 | 内容 |
|---|---|
| model-files.d.log、z8m1-header.d.log | 15 个文件的哈希、长度、头字段 |
| pcnnp-records.d.log | 9 条 PCNNP 记录的头、长度、填充、相邻数据 |
| tables.d.log、tables-raw.d.log、movz-refs.d.log | ID 表、区间表、movz 与 movk 引用 |
| disasm.d.loader.txt、disasm.d.elfloader.txt | 0x40C91F3C、0x40C9A8CC、0x40C92194、0x40CC71A0 的反汇编 |
| qdata-layers.d.log | 两个 QData 载荷的层记录与通道数 |
| boundaries.d.log | 7 个区间首尾 0x40 字节与相邻数据，原厂表与代码在合成 MAIN 里是否不变 |
| interior-refs.d.log、ptr-tables.d.log、layout.d.log | 内部指针普查与布局比较 |
| intersections.d.log | 区间交叉 |
| enum-1920.d.log、enum-1920.d.tsv | 1920 组合独立枚举 |
| build-release-patch.d.log | 核查 6 的实验 |
| runbuild.d.log | 核查 7 的实验 |
| gui-consistency.d.log | 核查 8 的实验 |
| failpaths.d.log、failpaths-extra.d.log | 核查 9 的实验 |
| registry.d.tsv | 7 类模型区间登记 |
| *.d.py | 以上全部脚本 |
