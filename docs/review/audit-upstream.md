
# 上游 FENESTRA r17、r31、r32 审计报告（C 组）

目标提交 SHA：bb910332ce3c1de07455ee95c7489e95f5c188aa（基准 0e6bec1d602964cb2bbe11b15273f7b5775fd5b4）
审计时间：2026-12-15
审计组：C 组（上游 FENESTRA 审计）
审计范围：子模块 refs/fenestra-z8 从 fe56c7e55abd7ed984de2c0b06b97d91ec2465e4（r17）到 c027a6b64e8c37a64be4e6976674aace52ad90f4（r32，当前检出）的 15 个提交。r32 的 research/z8-live/from-stock-v71r7/build.py 及其导入模块。底座产物 build/base-r32/main.main（SHA-256 4fea9a02…）和 build/base-r32/Z_8_0417.bin（SHA-256 a14cd17b…）。底座与本项目叠加层在 build/aio/main.main 中的交叉点。

术语：

- 底座指上游 r32 构建器从原厂 Z_8_0311.bin 重建出的 MAIN 镜像，本项目以它为叠加起点。
- 写入点指构建过程在 MAIN 镜像里改写的字节位置，包括 Hook、代码段、数据表和标识字符串。
- Hook 指把原厂某地址的一条指令换成跳转到新增代码的分支指令。被替换的指令在新增代码里重放，随后跳回原地址之后继续执行。
- EL1 指 ARM64 的特权级 1。r32 的新增代码全部以 EL1 运行，不再装载存储卡上的插件。
- Fenestra Core 指 r17 底座里的插件宿主内核，它从存储卡 FENESTRA 目录装载 .wlm 插件。
- NFP 指 NikonFirmwarePatch，底座里内嵌了它的 rc.2 四组补丁和 v0.5.1 补丁包。
- XM6 指 EXPEED 7 内置的 CEVA-XM6 DSP，HDF 和颗粒处理跑在它上面。
- HDF 指高光柔焦（High Density Filter）效果。
- S&Q 指慢动作与快动作（Slow & Quick Motion）。

## 0. 结论摘要

底座层没有发现 P0 或 P1 问题。上游 r32 构建器从原厂包重建的产物与它自己固定的哈希逐字节一致，本项目也复现了同一哈希，这一点本组用带快照的重新构建再次确认。底座相对原厂共有 2302839 个字节不同，本组把每一个字节都归因到了构建的第几步，没有发现构建器没有解释的差异区间。

需要主审计组注意的问题有四类。第一，上游把 r32 独立包标为 physical_camera_verified = false，本项目整个固件建立在这个未经上游真机验证的底座上，本项目文档已经披露这一点并把 release-manifest.json 的 device_verified 置回 false。第二，r32 的异步 HDF 会在拍照之后由后台改写存储卡上已经保存的 JPG 文件，数据安全依赖 .HBK 备份和两步改名。第三，S&Q 快动作模式下，构建器挂在 0x402F66F4 的钩子会按模式屏蔽原厂编码器错误路径上的三个事件上报，判断条件里没有错误原因。第四，本项目叠加层的 spaf 41680 字节块整体覆盖了 0x40F3911C 到 0x40F433EC，底座在 0x40F3E78C 的 NFP 钩子随之丢失，这一条要由 B 组结合 conflicts 规则定性。

本组共提出 16 条问题：P2 四条，P3 八条，P4 四条。问题条目见第 9 节。

B 组转来的线索已经核实，见第 5.4 节。NFP video-quality 的状态区 [0x40A40000, 0x40A40F00) 确实存在，镜像里全零，运行时通过 RAM 别名 0xA10040000 使用，实际只用到第一个字节。本项目 spaf 换窗候选表的 21 个候选里有 11 个与 NFP 的零状态区或各单元的预留容量重叠，其中 4 个直接压在已确认的零状态区上，1 个压在 NFP 源码声明的 pixel shift 状态区上。当前选中的窗只用到 0x40A382C0，没有触及。

## 1. 上游提交清单（核查项 1）

命令：git -C refs/fenestra-z8 log --stat fe56c7e5..c027a6b6。结果：15 个提交，857 个文件变化，235026 行新增，1703 行删除。完整清单在 docs/review/audit-evidence/upstream-commits.c.tsv（1029 行，按提交逐文件列出，带主题归类和「是否进入底座二进制」列）。

按阶段的提交：

| 阶段 | 提交 | 主题 |
|---|---|---|
| r17 到 r25 | 4880604 | 同步 pure-EL1 运行时源码（656 个文件，142637 行新增） |
| r17 到 r25 | 425d324 | 新增 Stage 0 到 Stage 4 脚本、r25 验证回执，build.py 新增 --variant nofenestra |
| r17 到 r25 | 91cebf6 | nfp-builder 增加 r25 覆盖层 |
| r17 到 r25 | 294eb79、10f7f0c | 文档和截图 |
| r25 到 r31 | 75c68bd | 同步 r26 到 r31 运行时源码：3 风格 HDF、动态 Zf 颗粒、AF-S EV_C0 门控、双管线 S&Q、原生视频菜单和 g1 g2 界面 |
| r25 到 r31 | ba43b4c | Stage 脚本、XM6 DSP 资产、r30 r31 验证回执，build.py 改 161 行 |
| r25 到 r31 | 9ffa52d | nfp-builder 升级到 r31 |
| r25 到 r31 | 6beddc2、a2bd99b、ee81d18 | 文档和截图 |
| r31 到 r32 | c5f3f87 | 回移修复：HIF10 SIMD、HDA1 异步 HDF、RAW 预览、自动回看、Page 0x5D6 LUT 菜单、实况照片、S&Q（50 个文件，8328 行新增） |
| r31 到 r32 | a4785da | Stage 1 到 4 脚本、HIF10 XM6 DSP 资产、r32 验证回执，build.py 改 95 行 |
| r31 到 r32 | 6dfa577 | nfp-builder 升级到 r32 |
| r31 到 r32 | c027a6b | README 和 PUBLICATION.json |

文件归类结果（upstream-commits.c.tsv 的 topic 列）：构建器 15 个文件，nfp-builder 83 个，运行时源码 562 个，验证回执 72 个，构建脚本 59 个，文档 65 个。其中真正被 build.py 编译进 MAIN 的源文件 126 个，作为构建期工具的 24 个，作为二进制资产并经清单核对哈希的 9 个。其余 658 个文件（测试、头文件副本、宿主脚本、回执、文档）不进入底座。

两点说明。第一，4880604 一次性提交了 656 个文件，其中约 130 个是 fenestra 头文件的重复副本（pb-fix37/core-include、src-fix37/ui/core/include、z8_display_lib/include 各一份），三份内容相同，维护时容易改漏。第二，c5f3f87 的源码注释里保留了「C 4.67」的版本标记（例如 z8_hdf_async.h 第 2 行、src-fix37/runtime.c 第 296 行），而发布版本号是 C 4.17，说明这批修复来自一个更晚的内部版本再回移，见 AUDIT-C-15。

## 2. build.py 对 MAIN 的全部写入点（核查项 2）

### 2.1 复现方法

本组没有直接采信 build/base-r32 下的中间产物，而是做了两件事。第一，读 build.py 全文（2720 行）。第二，写驱动脚本 build/audit-exp-c/repro_stage0.py，它在内存里给 build_stage0_nofenestra 的 20 个子步骤插入快照调用，然后在 build/audit-exp-c/repro 下重新执行 Stage 0。重新执行得到的 stage0-base.main SHA-256 是 32a10140b19978c52299375459222c8bd7eccc50d5f1fada224f19299633f08f，与 build.py 第 90 行固定的 EXPECTED_NF_STAGE0_SHA 相同。之后用 numpy 把原厂、20 个快照、stage1.main、stage2.main、main.main 共 24 个镜像逐步比较，记录每个字节第一次被哪一步改动。

证据文件：

- docs/review/audit-evidence/base-diff-per-step.c.tsv：每一步改动的字节数、连续段数、首尾地址、该步之后整镜像的 SHA-256。
- docs/review/audit-evidence/base-diff-ranges.c.tsv：原厂到底座的 775 个差异区间（间隔不超过 255 字节的相邻差异合并为一段），每段标注第一次写入它的步骤和全部写过的步骤。
- docs/review/audit-evidence/registry.c.tsv：1245 行写入点登记表，格式按 BRIEFING.md。每个 Hook 行的新字节都由本组从 main.main 或各阶段镜像重新解码，与上游 JSON 记录逐项相等。34 个非调用型钩子行带恢复点地址，61 行带跳板源码位置，65 行带 build.py 行号。
- docs/review/audit-evidence/nfp-v050-records.c.tsv：底座里 NFP v0.5.1 补丁包的 1320 条写入记录（地址、长度、用途、期望字节、新字节哈希），来自 assets/nfp_v050/manifest.json。

登记表的覆盖范围：原厂到底座的 775 个差异区间全部有登记行，没有未覆盖的区间。其中 152 个区间由逐点登记的钩子行或离散写入行覆盖。第 04 步 C64 搬迁的 599 个补丁由 z8_slots_image.compose 的输出逐个登记，每行都核对了原厂字节等于期望字节、快照 04 等于替换字节。其余 444 个区间按区间登记（owner 为 fenestra-r32/layer-range），它们来自 NFP rc.2 预编译补丁（150 个）、NFP v0.5.1 补丁包（245 个）、patch_c64_imenu_ui（36 个）、竖拍解锁（1 个）、portrait52（8 个）和 portrait53（4 个）。这些层由导入模块或二进制资产产生，改动分散在几十万个字节里，NFP rc.2 在仓库里没有逐点清单，所以登记到区间一级，逐字节归属在 base-diff-ranges.c.tsv 和 base-diff-per-step.c.tsv。

### 2.2 差异总量与逐步归因

原厂到底座共 2302839 个字节不同。各步改动如下（字节数指该步相对上一步改动的字节数）：

| 步骤 | 内容 | 字节数 | 地址范围 |
|---|---|---|---|
| 01 | NFP rc.2 四组补丁（prebuilt） | 602695 | 0x402CE18C 到 0x44F6495B |
| 02 | 竖拍解锁 z8_orientation_unlock | 2481 | 0x4038E3F0 到 0x43A2C52D |
| 03 | legacy movie_hook 和 GUI 对象池 | 11678 | 0x4034974C 到 0x44C971B4 |
| 04 | C64 代码搬到 0x40B50000（599 个补丁）、标签 0x21F 改 0x229、启动上限 0x40 改 9、启动拷贝终点改成 0x40B8A000 | 43400 | 0x4016E6A8 到 0x44DEECDC |
| 05 | portrait_gate 的 tkhd 和 policy 两个桩 | 73 | 0x401FE264 到 0x40CF3BF0 |
| 06 | osd_tableb_fix 两张表 | 2152 | 0x43A2AB54 到 0x43A4794D |
| 07 到 12 | V50 竖拍版面、HIST_CODE_V50、liveplan livefbh meta 三个代码区、portrait52 portrait53、crop_fix aspect_fix | 约 6300 | 见 registry |
| 13 | EVF Pool #6 两条指令 | 3 | 0x40CF4620、0x40CF4630 |
| 14 | patch_c64_imenu_ui | 9610 | 0x4032DC80 到 0x43A18E6A |
| 15 | NFP v0.5.1 补丁包 | 569687 | 0x4032DC64 到 0x44F027EC |
| 16 | CEVA-XM6 DSP 覆盖层 | 148459 | 0x4167CABC 到 0x41725BBD |
| 17、18 | pb-fix37 代码段、z8_display_lib 代码段、12 个 pb 钩子 | 38355 | 0x40196000 到 0x401A2E50 |
| 19 | cardslot 代码区和 7 个钩子 | 2696 | 0x401FE300 到 0x402DDC70 |
| Stage 1 | 7 个代码段、95 个钩子、12 个 RAM 初始化表补丁、Build ID | 510115 | 0x4019F020 到 0x44D82D54 |
| Stage 2 | PortraitPB 代码区 396 字节和 8 个钩子、Build ID | 379 | 0x401FCD00 到 0x407CADF8 |
| Stage 3 | 字体覆盖层、两个 CJK 扩展字库、字体钩子 0x40880D74、启动拷贝终点改成 0x40C00000、3 处身份字符串、Build ID | 845131 | 0x401FE060 到 0x44F64959 |

没有被解释的差异区间：无。24 个镜像逐步比较后，最终镜像里每个不等于原厂的字节都能对应到上表某一步。

有一类字节需要单独说明：有 45879 个字节在第 01 步被 NFP rc.2 改动，后来在第 15 步又被 NFP v0.5.1 补丁包改回原厂值（例如 0x408C0050 到 0x408C00EE、0x40991EA2 到 0x4099A5CB、0x40A50233 到 0x40A5037C）。这说明底座里叠了两代 NFP：先铺 v0.4.0-rc.2 四组，再用 v0.5.1 覆盖。第 01 步改动的 602695 个字节里约 556800 个留到了最终镜像。上游文档把底座描述为「内嵌 NFP v0.5.1」，没有提到残留的 rc.2 改动，见 AUDIT-C-10。

### 2.3 新增代码段

所有代码段在原厂镜像里都是全零区域。这一点由 Stage 0 第 9 步的断言保证（build.py 第 1691 行起），本组重新执行时这些断言全部通过。

| 代码段 | 起止地址 | 上限 | r32 已用 | 剩余 |
|---|---|---|---|---|
| pb-fix37 | 0x40196000 | 0x4019F020 | 33084 | 3812 |
| .live_shutter | 0x4019F020 | 0x4019FF40 | 3872 | 0 |
| crop_fix、aspect_fix 代码区 | 0x4019FF40、0x4019FFC0 | 各 128、64 字节 | 小 | |
| z8_display_lib | 0x401A0000 | 0x401B0000 | 11856 | 53680 |
| .ext_menu | 0x401B0000 | 0x401E2000 | 196492 | 8308 |
| .text 主代码 | 0x401E2000 | 0x401FCD00 | 107189 | 2635 |
| PortraitPB 代码区 | 0x401FCD00 | 0x401FCF40 | 396 | 180 |
| .live_extra | 0x401FD218 | 0x401FE000 | 3300 | 260 |
| portrait_gate 桩 | 0x401FE264 | 0x401FE2A8 | 68 | 0 |
| cardslot 代码区 | 0x401FE300 | 0x401FEF00 | 3020 | 52 |
| 字体覆盖层 | 0x401FEF00 | 0x401FFF80 | 500 | 3724 |
| CJK 扩展字库 1 | 0x408C6000 | 0x40951000 | 569095 | 249 |
| .v71r7_lut_menu | 0x40981000 | 0x40990000 | 53385 | 8055 |
| .filmsim | 0x409B0000 | 0x409D8000 | 163552 | 288 |
| .v71r7_lut_core | 0x409DB000 | 0x409EC000 | 62233 | 7399 |
| CJK 扩展字库 2 | 0x40B8A000 | 0x40C00000 | 483182 | 146 |
| legacy movie_hook | 0x40A02000 | 约 0x40A0520B | 12870 | 不设断言 |

### 2.4 Hook 清单

完整的 95 个 Stage 1 钩子、12 个 pb 钩子、7 个 cardslot 钩子、8 个 PortraitPB 钩子、5 个 movie_hook 钩子和 2 个 portrait_gate 钩子在 registry.c.tsv 里，每行有地址、原始字节、新字节、目标地址和验证方式。这里只列任务指定的重点地址。

| 地址 | 原始字节 | 底座新字节 | 作用 | build.py 行 |
|---|---|---|---|---|
| 0x4032E130 | 098995d2（mov x9, #0xac48） | 3af9fa17（b 0x401EC618） | live_ui_menu_text，字符串 id 0x1F40 到 0x1F4A 交给 0x40982674，0x1F50 到 0x1F6F 交给 0x401B36A0，其余经 0x401FDD80 重放 mov x9, #0xac48 后回 0x4032E134 | 2131 |
| 0x4032DC80 | 6b000054（b.lt 0x4032DC8C），第 14 步改成 34ed2014（b 0x40B69150），Stage 1 再改写 | 1941fa17（b 0x401BE0E4，sq_bmp_desc_entry） | 0x8100 到 0x810C 的位图描述符，其余 id 转 0x40B69150 | 2214 |
| 0x4032DD60 | 290140f9（ldr x9, [x9]），第 14 步改成 14ed2014（b 0x40B691B0），Stage 1 再改写 | f240fa17（b 0x401BE128，sq_bmp_ptr_entry） | 位图指针，其余 id 转 0x40B691B0 | 2214 |
| 0x4032E19C 到 0x4032E618 共 9 处 | 88ab99d2 | 底座不改 | 底座不改这些地址，本项目 spaf 层在这里挂 9 个桩 | 无 |
| 0x40D60EC8 | f963bca9（stp x25, x24, [sp, #-0x40]!） | fd2dd217（b 0x401EC6BC） | live_ui_system_dispatch | 2131 |
| 0x40D60ECC | f75b01a9（stp x23, x22, [sp, #0x10]） | 9ed4d017（b 0x40196144） | pb_system_entry，第 18 步写入，无前像断言 | 1657 |
| 0x403DB694 | 1f180071（cmp w0, #6） | 不改 | r17 在这里有 Fenestra 菜单页钩子，r32 保持原厂（第 2129 行断言） | 2129 |
| 0x40F3911C 起 41680 字节 | 原厂非零代码 | 底座只改了 0x40F3E78C 这 4 字节 | b 0x40951510（NFP rc.2） | 第 01 步 |
| 0x40A32000 到 0x40A39000 | 全零 | 全零 | 底座不使用，本项目 spaf 单元放在这里 | 无 |
| 0x410129FC 起 12 字节 | movz w8,#0x3330; movk w8,#0x312e,lsl#16; mov w9,#0x31（「03.11」） | movz w8,#0x3430; movk w8,#0x312e,lsl#16; mov w9,#0x37（「04.17」） | 版本号构造指令，第 01 步先改成 04.06，Stage 3 改成 04.17 | 2337 |
| 0x4164AA90 起 8 字节 | 「03.11.b0」 | 「04.17.p0」 | 运行时身份文本 | 2337 |
| 0x44F64954 起 9 字节 | 「03.11.b0」加结尾 0 | 「04.17.p0」加结尾 0 | MAIN 末尾身份文本 | 2337 |
| 0x401FE060 | 00000000 | f5bed0b5 | Build ID，每个 Stage 重算 | 145 |
| 0x41184D8C 起 8 字节 | mov x8, #0xf8f0 加 movk x8, #0x408b, lsl #16（拷贝终点 0x408BF8F0） | mov w8, #0 加 movk w8, #0x40c0, lsl #16（拷贝终点 0x40C00000） | 开机时 MAIN 从 ROM 拷到 RAM 的终点常量。第 01 步改成 0x40B00000，第 04 步 0x40B8A000，Stage 3 0x40C00000。详见第 5.4 节 | 1338、2337 |

本组额外核对了 0x40D60EC8 这条两级链的机器指令。0x401EC6BC 的 live_ui_system_dispatch 保存 x29 x30 x19 到 x24 后处理，落空时重放 stp x25, x24, [sp, #-0x40]! 并跳到 0x40D60ECC，0x40196144 的 pb_system_entry 用 256 字节帧保存全部通用寄存器和 NZCV，调用 pb_system_notify，恢复后重放 stp x23, x22, [sp, #0x10] 并跳到 0x40D60ED0。两条被替换的指令各重放一次，寄存器和标志位在两个处理器里都被保留。

### 2.5 数据表、字符串、字体和字面量池

- RAM 初始化表补丁 12 处（build.py 第 2258 行起，由 gen_photo_menu_tables.py、gen_ext_menu_tables.py、gen_sq_native_tables.py 生成）：把原厂 RAM 初始化数据里 9 个菜单描述符指针从原厂地址改指向 ROM 代码段，另有 3 个 96 字节的空白页状态块被填充。地址在文件偏移 0x4C00670 到 0x4C22D00 之间，运行时对应 RAM 0xA028F5670 到 0xA02917D00。
- 菜单页：设定菜单第 0 行进 Page 0x5D5（Z8 扩展设置），照片拍摄菜单第 47 行进 Page 0x5D6（Select LUT），视频拍摄菜单第 45 行进 Page 0x551（S&Q），g2 自定义控制第 94 行，g1 视频 i 菜单第 39 行。
- 字符串 id：S&Q 用 0x1F60 到 0x1F6D，ext_menu 段用 0x1F50 到 0x1F6F，LUT 页用 0x1F40 到 0x1F4A。这些 id 与 r17 的模块页区间（0xCB6 起）不同。
- 字体：Stage 3 用 Windows 的 msyh.ttc 生成两个 CJK 扩展字库，共 3603 个字形，GB2312 一级 3755 字全覆盖（build/base-r32/build.log）。
- 字面量池：各代码段的 .rodata 由链接脚本放在代码之后，ASSERT 禁止任何可写段（SIZEOF(.data) == 0 且 SIZEOF(.bss) == 0）。运行状态放在 DRAM 0xA1171B000 到 0xA1172B000（z8_nf_shared.h 第 3 行到第 13 行）和内核堆。

## 3. 从 r17 到 r32 的机制变化（核查项 3）

### 3.1 r17 到 r31：从插件宿主到纯 EL1

r17 的 build.py（fe56c7e5 版本，1200 行）只有 --variant fenestra 一条路径。r31 的 build.py（2720 行）默认走 --variant nofenestra，Fenestra 路径保留但不再是默认。两条路径的差别如下，源码位置都相对 refs/fenestra-z8。

| 方面 | r17（Fenestra Core 加 .wlm 插件） | r31 到 r32（No-Fenestra 纯 EL1） |
|---|---|---|
| 功能入口 | Fenestra Core 编译在 0x401A0000（268776 字节，r32 文件里 Fenestra 路径的 build.py 第 513 行起），从存储卡 FENESTRA 目录发现并装载 .wlm 模块（docs/module-development.md「Distribution」一节） | 功能代码直接编进 MAIN 的 ROM 代码段，没有装载器。build.py 第 1259 行注释写明「Compiles ZERO Fenestra Core code and installs ZERO Fenestra ROM hooks」 |
| 初始化 | 启动日志机制：卡上 FXBOOT1 标志文件和 FXCONF1 配置记录，src/startup.c 第 13 行到 58 行。上次没有正常关机就不自动装载（docs/architecture.md「Startup and activation」） | boot_probe_step()（ext_menu/ext_cfg.c 第 1168 行到 1276 行）在 CPU2 优先级 30 的 photo_worker_task_entry 里协作执行（同文件第 1286 行 v71nf_ext_cfg_worker_step），不新建线程 |
| 退出流程 | 正常关机时 fx_startup_clean_shutdown() 删除卡上标志（src/startup.c 第 97 行） | 没有退出流程。关机前由 z8_hdf_async_hard_suspend() 等函数排空在途任务（z8_hdf_async.h 第 402 行） |
| 菜单入口 | 钩子 0x403DB694（live_ui_menu_page）等 24 个 Fenestra 钩子（r32 文件里 Fenestra 路径的 hooks 列表，build.py 第 587 行），Fenestra 管理页加 WonderLantern 承载的模块页，模块页字符串 id 从 0xCB6 起 | 0x403DB694 保持原厂（r32 build.py 第 2129 行断言）。改用原厂菜单的 12 处 RAM 初始化表补丁：设定菜单 Page 0x5D5、照片拍摄菜单 Page 0x5D6、视频拍摄菜单 Page 0x551、g2 第 94 行、g1 第 39 行（build.py 第 2258 行起） |
| 页面和回调 | 模块提交 FxUiControl 对象，事件经消息队列异步取回，一次只能挂起一个请求（docs/module-development.md「Entry contract」） | 页面描述符是 ROM 里的静态表（ext_menu_ro_tables.c、sq_native_ro_tables.c、photo_menu_ro_tables.c），按键在 0x41020F80 的 sq_key_hook_entry 里同步处理（sq_hooks.S 第 147 行起） |
| 事件处理 | 模块事件队列，控制版本号和焦点纪元区分过期输入 | 直接钩在原厂事件路径：0x40E90838（中断）、0x40C26804、0x40C26818、0x40C26828（开始、停止、保持）、0x40D60EC8（系统分发） |
| 存储卡文件系统访问 | Core 的文件服务（src/file_card.c）加 cardslot 路由 | cardslot.c 编译到 0x401FE300（build.py 第 236 行 build_cardslot_cave_local），钩住 open、remove、rename、opendir、mkdir、read、write 七个入口（0x402DD4F8 到 0x402DDC6C），加上 live_open_wrap 0x406CD468、pb_open_wrap 0x402D9BA0、pb_stat_wrap 0x4085FCC0 |
| FENESTRA 目录和 SAFE.FLAG | SAFE.FLAG 由 r17 的 src-fix37/runtime.c 处理。启动标志 FXBOOT1 决定是否自动装载 | boot_probe_step() 先查 4 个路径（A:\SAFE.FLAG、A:\FENESTRA\SAFE.FLAG、B:\SAFE.FLAG、B:\FENESTRA\SAFE.FLAG，ext_cfg.c 第 1178 行），再查 A:\FENESTRA 和 B:\FENESTRA 是否存在，等卡挂载最多 3 秒（第 1219 行） |
| 安全旁路 | 启动标志残留时进入 FX_STARTUP_ABNORMAL，不自动装载 | safe_bypass 置 1、enabled_mask 置 0、C64 上限回 9、竖拍门回 0（ext_cfg.c 第 1180 行到 1187 行）。所有钩子用 z8_nf_mod_enabled() 和 z8_nf_is_safe_bypass() 无锁判断（include/z8_nf_shared.h 第 135 行到 148 行） |
| 旧存储卡和配置文件 | 配置在 A:\FENESTRA 下：FLMSIM0.CFG、FLMSIM1.CFG、live-z8.0、live-z8.1、FXLUT0.CFG、FXLUT1.CFG、SCSEL0.CFG、SCSEL1.CFG、SLTCARD0.CFG、SLTCARD1.CFG | 文件名和路径相同。区别有两点：r17 的路径写死 A: 盘（wlm-zh/livephoto/livephoto_core.h 第 290 行），r32 用 make_fen_path() 按 A 盘或 B 盘生成（ext_cfg.c 第 852 行起）。r32 新增 SQ0.CFG 和 SQ1.CFG，带 v1 到 v2 的迁移（sq_engine.c 第 170 行 ext_sq_cfg_decode_compat） |
| 卡上遗留文件 | 无 | r17 留下的 .wlm 文件和 STARTUP-Z8.0 标志，r32 不读也不删。r32 的最终审计断言 MAIN 里不含「STARTUP-Z8.0」「BOOT-Z8.FLAG」「LIVEPHOTO.WLM」等 10 个签名字符串（build.py 第 2361 行到 2366 行） |

r17 一侧的源码位置补充：模块发现只认 .wlm 扩展名（src/module_manager.c 第 47 行），初始化在第 179 行 fx_module_manager_init()，扫描在第 250 行 fx_module_manager_scan()，启用和停用靠改文件名后缀 .wlm 或 .wlm.disabled（第 277 行）。模块装载在 src/loader.c：fx_loader_prepare() 第 10 行，fx_loader_activate() 第 78 行，调用模块入口的 fx_loader_invoke() 第 117 行。退出在 fx_module_manager_shutdown()（module_manager.c 第 356 行）和 fx_loader_confirm_quiesced()（loader.c 第 99 行）。管理页的设置读写用消息超时（src/settings.c 第 40 行 fx_settings_choose() 带 timeout 参数）。r32 没有这些文件里的任何机制，对应功能都在 ROM 代码里直接执行。

配置文件兼容这一项，本组用 grep 在两棵源码树里核对了文件名：r17 树的 filmsim_abi.h 第 26 行、livephoto_core.h 第 290 行、lut_core.h 第 302 行、slotcard_cfg.h 第 305 行，与 r32 树的 ext_cfg.c 第 14 行到 19 行、z8_filmsim_abi.h 第 26 行一致。FilmSim 配置在 r32 里新增了 raw_apply 等字段，位置在原保留字节里（z8_filmsim_abi.h 第 257 行、第 283 行断言偏移 31），旧文件读入时这些字段为 0，也就是默认关闭。

没有验证的一点：r32 的运行状态块放在 DRAM 0xA1171B000 到 0xA1172B000，代码假定这段内存在每次开机时是零。热重启（不断电的重启或崩溃后的重启）后这段内存是否仍为零，本组没有条件验证，见 AUDIT-C-11。

### 3.2 r31 到 r32

build.py 的变化（git diff ee81d18 c027a6b6，95 行）：

- 固定哈希全部换成 r32 的值（第 90 行到 94 行）。
- Stage 1 钩子从 82 个增加到 95 个（第 2252 行断言），静照补丁从 14 个增加到 25 个（第 2207 行断言），编译单元从 65 个增加到 66 个（第 2040 行断言，新增 z8_hdf_async.c）。
- 链接脚本把 z8_hdf_async.c 的代码和 .r463_ext、.af_r113、.ai_core 三个段并进 .ext_menu（第 1972 行到 1981 行）。
- 新增 13 个钩子：9 个 HEVC 钩子（0x40EAF0B0、0x40EAF0F4、0x40EB0618、0x40EB06B4、0x40EB0AA8、0x40EB0B2C、0x40EB0F2C、0x40EB0FDC、0x40EB3704），2 个回看缩放钩子（0x40EAE0E4、0x40EAE7BC），NCTG Tag 0x0017 钩子（0x406D29D4）和回放配置钩子（0x4071AFF0）。
- 身份字符串从 04.16.p0 改为 04.17.p0，升级包名改为 Z_8_0417.bin。

运行时源码的变化（提交 c5f3f87，50 个文件）按链路列在第 4 节。二进制资产的变化在提交 a4785da：XM6 DSP 的 text 段从 154624 字节增到 156832 字节（上限 158336 字节，patch_xm6_elf0_stage0.py 第 87 行），rodata 从 1952 字节增到 1984 字节，coexist_manifest.json 相应更新。

r32 没有改变 Stage 0 的任何写入点：本组重新执行 Stage 0 得到的哈希与 r32 固定值一致，而 r31 的固定值是 8a7339ed…，两者的差异全部来自 Stage 0 之后的步骤和 XM6 资产。这句话只对 r32 的 Stage 0 流程成立，r31 的 Stage 0 产物本组没有重建。

## 4. 专项链路（核查项 4）

### 4.1 实况照片的开始、录制、结束和回放

Hook 点：

| 地址 | 作用 | 源码 |
|---|---|---|
| 0x40C26804、0x40C26818、0x40C26828 | live_start_entry、live_stop_entry、live_hold_entry，重放 ldr w8, [x0, #4] 后回 0x40C26808、0x40C2681C、0x40C2682C | src-fix37/hooks.S 第 59 行到 69 行 |
| 0x40E90838 | live_irq_entry，保存全部寄存器后调用 live_irq_notify，再重放 stp x19, x30, [sp, #-0x10]! | hooks.S 第 45 行到 49 行 |
| 0x40FDC9C8 | live_press_entry，处理完跳到 0x40A020C4 的 legacy movie_hook live_press_entry | hooks.S 第 52 行到 55 行 |
| 0x40E8B328、0x406CD6A0、0x406CD75C、0x40EA3638、0x406CD468、0x4086BD9C | 内存池、收尾、事件、写入器、打开、目录过滤的包装 | hooks.S 和 src-fix37/runtime.c |
| 0x408B7C1C | live_closed_entry，文件关闭时登记票号 | hooks.S 第 76 行到 81 行 |

状态机：票号表（live_ticket）在 live_ticket_open() 里分配，8 个槽（src-fix37/runtime.c 第 1106 行起）。连续拍摄时另有 LIVE_PAIR_Q 的 8 槽后台配对队列（z8_nf_shared.h 第 11 行）。r32 的修复在 ticket_evict_floor()（runtime.c 第 1070 行到 1081 行）：没有连续拍摄状态且实况照片没有请求，或者没有在途任务时，返回当前 ticket_generation，让所有已关闭的票号都可以被淘汰。r31 及之前的版本在这种情况下返回 press_ticket_floor，值可能停在 0，导致 8 个槽位用满后永久无法复用。本组在 r32 源码里确认了这段逻辑，在最终合成固件里这段代码所在的 0x401E2000 代码段没有任何叠加层写入。

并发和计时风险：票号表用 ticket_lock() 自旋锁保护（runtime.c 第 1127 行）。0x40E90838 的中断入口在原厂栈上多压 256 字节，原厂中断栈的余量本组没有核对，列为未验证。

缓冲区（src-fix37/capture/live_stream.h 和 live_capture.h 的常量，build.py 第 1816 行起的编译宏覆盖了其中几个）：

- 单张采集环：96 帧，每帧 1024×680 NV12 共 1043800 字节，合计约 100.2 MB。采样间隔 25 毫秒，时间窗 1.5 秒（LA_WINDOW_US）。
- 连续拍摄环：24 MiB（Tier 2 回退 19 MiB），新按下快门要求至少 3.5 MiB 余量，另有 512 KiB 的封装 I/O 区和 384 KiB 的预编码缓存。任务上限 4 个，票号上限 32 个。
- 码流缓冲 8 MiB，码率 12 Mbps，IDR 间隔 500 毫秒。
- 预览：50 槽，每槽 1024×682 NV12，15 fps 约 3.3 秒，约 52 MB。
- 卡上日志：<盘>:\LIVEDATA\PAIRQ.BIN 加 PAIRQ.BAK，最多 64 条配对记录（codec/pair_journal.h 第 7 行到第 9 行）。

计时参数：按下防抖 150 毫秒，AF-S 幻影按下修剪 350 毫秒，单独一次未合焦的 AF-S 静默丢弃窗 500 毫秒，READY_TO_MUX 状态等 JPG 的超时 6 秒，恢复间隙 1 秒。缓冲区生命周期由 live_cont_state 的任务状态管理，并且通过与原厂内存池分配器的钩子（live_pool_wrap、live_movs_alloc_wrap、live_subpool_carve_wrap、live_layout_switch_wrap）协同，本组没有逐条核对分配和释放路径。

### 4.2 胶片模拟和 HDF 处理

Hook 点：静照 25 个补丁（patch_photo_v69.py 安装 14 个，r32 新增 11 个），列表在 registry.c.tsv。主 JPEG 编码调用点 0x40EAEB8C、Job 2 NEF 预览 0x40EAF554、缩放 0x40EAAFC0、清理 0x40EA44D0。实时取景的 Layer 0 钩子在 0x40E9A540、0x40CD862C、0x40CD72A4、0x40CD72D4、0x40D67328、0x40D67340。

r32 新增的异步处理（z8_hdf_async.h 第 1 行到 43 行的设计说明）：

- 内存：3 个图像槽，每槽 0x57 60000 字节（87.375 MiB），外加一个 0x0369C000 字节（54.61 MiB）的共享工作区。全部从 Class 0x24 分配，分配前先用原厂函数 0x40CDAD30 确认还剩至少 768 MiB 连续空间给回放用（第 62 行到 72 行）。
- 队列：8 个任务的先进先出队列，按拍摄序号排队。槽位状态从 UNALLOC、FREE、CAPTURING、QUEUED、XM6_RUNNING、GRADED、COMMITTING 到 QUARANTINED（第 74 行到 84 行）。
- 背压：槽位或队列满时，新照片直接走原厂路径，不做处理（第 34 行到 36 行）。
- 提交：处理完成后用原厂硬件 JPEG 引擎 0x40E82090 重新编码，保留 EXIF、MakerNotes、ICC，更新 APP2 MPF 偏移，经两次 FAT 改名替换存储卡上的 JPG（第 37 行到 40 行）。失败时保留 .HBK 备份并停止后续提交。
- 缓冲区生命周期：正在被 XM6 DMA 或硬件 JPEG 使用的槽位不释放不复用。DMA 挂起时槽位永久隔离（第 32 行到 33 行）。

风险：这条链路在拍照之后由后台改写用户已经保存的 JPG 文件，属于 r32 新引入的数据路径，见 AUDIT-C-02。超时方面，photo_hooks.c 第 21 行到 22 行把 FILMSIM_PHOTO_TIMEOUT_US 定义为 4000000 微秒，也就是 4000 毫秒，与上游 README 一致。这个超时属于同步的 NFSP 路径（RAW 内嵌预览、HIF 10 位、RAW 加 JPEG 且 raw_apply 不为关闭），不属于异步的 HDA1 路径。异步路径自己的超时在 z8_hdf_async.c 第 21 行到 22 行：等 DCF 文件关闭最多 15 秒，等元数据最多 5 秒。

### 4.3 RAW 内嵌预览

r32 新增配置项 raw_apply（z8_filmsim_abi.h 第 203 行到 206 行）：0 关闭，1 只对 RAW(.NEF) 施加 HDF，2 施加 HDF 和颗粒。处理逻辑在 z8_native_filmsim_photo.c 第 2172 行到 2180 行。

分发策略（photo_hooks.c 第 5 行到 13 行的说明）：

| 拍摄条件 | 走哪条路径 |
|---|---|
| 只拍 8 位 JPEG | 异步 HDA1，NFSP 不介入 |
| 8 位 RAW 加 JPEG，raw_apply 关闭 | 异步 HDA1 只处理 JPG，NEF 不动 |
| 只拍 RAW，raw_apply 关闭且 LUT 关闭 | 两条路径都不介入 |
| 只拍 RAW，raw_apply 不为关闭，或 LUT 打开 | 同步 NFSP，处理 NEF 的 Job 2 预览 |
| 8 位 RAW 加 JPEG，raw_apply 不为关闭 | 同步 NFSP，一趟处理 Job 1 的 JPG 和 Job 2 的 NEF，HDA1 不介入 |
| 10 位 HEIF 或 HIF | 同步 NFSP，在缩放入口直接处理 HIF10，HDA1 不认领 .HIF |

Hook 点：Job 2 NEF 预览 0x40EAF554（z8_np_engine19_job2_stub）、主 JPEG 0x40EAEB8C 和其他编码调用点（z8_np_engine19_stub、z8_np_engine21_stub），入口都是 z8_np_hook_engine_ex()（photo_hooks.c 第 358 行起）。

状态机：NFSP 在调用硬件 JPEG 引擎之前用自己的描述符换掉调用方的参数（swapped），调用结束后把结果写回调用方。Job 2 的重试逻辑在 photo_hooks.c 第 382 行到 416 行：引擎槽位等于 NEF_PREVIEW 且结果不等于 1 时，把调用方的结果缓冲（0x60 字节）、返回码（0x20 字节）和输出长度恢复成调用前的值，再用原始参数重调一次引擎，然后给 job2_grain_bypasses 计数加一。注释给出的原因是 EXPEED 7 的 Job 2 预览固定 7.04 MiB，带颗粒的画面会报 err 85 输出溢出。上游 README 的「Job 2 err 85 单张安全重试」在源码里成立。

并发和计时风险：NFSP 是同步路径，拍照线程最多等 FILMSIM_PHOTO_TIMEOUT_US（4 秒）。重试只在 Job 2 做一次，重试后的 NEF 预览没有颗粒。HDA1 和 NFSP 用同一组钩子入口，靠上表的互斥条件避免重复处理。本组没有验证这些条件在连拍、RAW 加 JPEG、HIF 切换时的时序。

缓冲区：NFSP 的影子缓冲在 Class 0x24 里按张分配（z8_native_photo_platform.c），大小随图像尺寸变化，本组没有逐项核对。

### 4.4 S&Q 慢动作和快动作

Hook 点共 21 个（sq_hooks.S 文件头注释列了 19 个，r32 增加 16b 和 19 两个），全部在 registry.c.tsv。链路分两条管线：管线 A（H.264 和 H.265）在 0x40D09094 改 muxer 帧率，管线 B（ProRes 422 HQ、ProRes RAW、N-RAW）在 0x40D212A4 改。两条管线各有一个 ISP 抽帧门（0x40D08514、0x40D201DC）。

状态机：sq_on_muxer_open()（sq_engine.c 第 717 行到 777 行）在录像开始时把当前模式锁定为 active_mode 和 active_stride。慢动作时直接改写 mux_param 的分子分母。快动作时抽帧步长为 2 到 30。sq_on_isp_frame()（第 879 行到 893 行）按步长丢弃 ISP 帧。

与视频制式和帧率的联动（r32 新增，上游称 r104）：z8_sq_valid_mask_for_cap_fps()（sq_engine.c 第 96 行到 107 行）按当前视频帧率给出合法模式掩码：120p 允许慢 24、30、60p，100p 允许慢 25、50p，60p 允许慢 24、30p，50p 允许慢 25p，30p 允许慢 24p，25p 和 24p 只允许关闭。z8_sq_sync_native_state()（第 448 行到 512 行）在每次同步时读当前帧率并按掩码收敛当前模式。sq_on_muxer_open() 里另有一道 sq_slow_ratio_valid() 检查，要求输出帧率低于采集帧率。

风险两处。第一，0x402F66F4 的钩子（sq_w5_tail_pad_entry，sq_hooks.S 第 129 行到 139 行）：sq_on_w5_tail_pad() 只要在影片模式、S&Q 已启用且步长不小于 2 就返回 1（sq_engine.c 第 947 行到 952 行），钩子随即跳过原厂 0x402F66F8 到 0x402F6724 的三个事件上报调用，直接到 0x402F675C。原厂这段代码位于一个错误路径（第一个调用是 0x40CA1990，参数 0x3F），见 AUDIT-C-03。第二，0x4038D510 的 REC 界面方向锁不检查 S&Q 是否开启，见 AUDIT-C-04。

### 4.5 LUT 浏览器页面和 LUT 应用

页面：照片拍摄菜单第 47 行进 Page 0x5D6。RAM 初始化表补丁把父描述符指针从 0xA028CC480 改成 0x4098D6D8（registry.c.tsv 的 photo_shooting_menu_parent_desc_ptr 行）。页面代码在 lut_menu/photo_ui.c（1039 行）和 photo_worker.c（1733 行），LUT 运行时在 lut_core/lut_runtime.c，实时取景预览在 lut_preview/layer0_provider.c（5369 行）。Layer 0 的显示钩子在 0x40CD862C，垂直同步钩子在 0x40CD72A4 和 0x40CD72D4。

状态机和并发（lut_menu/photo_worker.c 第 2 行到 14 行的说明）：LUT 工作任务在 live_ui_system_dispatch 收到事件 19 时由 v71r7_photo_menu_boot_once() 启动一次。它用原厂堆分配 0x40D2C408 申请 PhotoMenuCtx 和 32 KiB 的工作栈，锚点放在 DRAM 0xA11640000，再用原厂 cre_tsk 和 sta_tsk 起一个 CPU2 优先级 30 的常驻任务。任务读卡走 cardslot 钩过的 0x402DD4F8 等入口，.cube 文件上限 2 MiB，在 FxZ8LutIoGate 保护下流式读入，每 100 毫秒左右轮询一次看门狗。

缓冲区：.cube 文件缓冲上限 2 MiB。Layer 0 的预览缓冲由 layer0_provider.c 管理，缓存一致性见下一段。LUT 的 IPC 头 16 字节，魔数 "LTI1"（lut_core/v71r7_lut_abi.h 第 522 行到 524 行）。

上游说修复了 Page 0x5D6 的黑色露边（Issue #2）。本组在 r32 的 photo_ui.c、photo_worker.c 里没有搜到与边框或露边直接对应的代码，改动在提交 c5f3f87 的 gen_photo_menu_tables.py（27 行）、photo_menu.h（2 行）、photo_menu_ro_tables.c（8 行）里，属于表数据调整。页面实际显示效果本组无法验证。

缓存：layer0_provider.c 第 3308 行在把缓冲区交给显示引擎 0x40CD862C 之前按不超过 512 KiB 分块做 dc civac 和 dsb sy。

### 4.6 HEIF 和 HIF 处理

r32 的新增钩子：9 个 HEVC 钩子（4 个 start、4 个 finish、1 个 sync），目标是让 10 位 4:2:0 的 HIF 也经过 HDF 和颗粒处理。格式常量 Z8_XM6_FMT_HIF10_420 在 z8_xm6_bridge.h 第 56 行。实况照片侧，pair_journal.c 的 pj_collect_cands() 现在按 JPG 和 HIF 两种扩展名在两个盘上找源文件，候选上限 5 个（r32 新增）。底层票据识别 ticket_ext_kind() 同时认 JPG、HIF、NEF 三种扩展名（runtime.c 第 1063 行到 1069 行）。

静照 HIF 的处理路径（photo_hooks.c 第 453 行到 512 行）：z8_np_hook_hevc_start() 先看 params 加 0x40 处的完成标志指针是否为空，为空就原样调用原厂 0x40E81C08。不为空时用 z8_nfsp_hevc_begin() 得到 NFSP 私有描述符，把 params 开头的描述符指针临时换成私有描述符，调用原厂启动函数，再换回来。注释说明原厂函数同步拷走 40 字节描述符并保留 params 加 0x10 的栈指针，所以只能在调用期间替换。z8_np_hook_hevc_finish() 在原厂完成后读完成字节，通知 NFSP 结束。这是同步路径，没有额外的超时和缓冲区生命周期，使用的就是 NFSP 的影子缓冲。

实况照片侧的 HEIF（codec/live_jpeg.c 的 LIVE_HEIF_SEC 段）：r32 让 Exif 项目替换逻辑同时认 JPEG 的 APP1 和 ISO-BMFF HEIF 的 Exif 项目（live_jpeg.c 第 3 行到 8 行），即往实况短片的封面文件里写 Apple 配对用的 Content Identifier。

缓冲区：HIF 10 位的处理走 XM6 DSP，DSP 镜像在 0x4167CABC 到 0x41725BBD（148459 字节）。外部工作区要求不小于 524288 字节（z8_xm6_bridge.h 第 112 行、第 280 行）。


## 5. 与其它补丁的关系（核查项 5）

### 5.1 底座与 NikonFirmwarePatch 的视频和照片功能

底座里内嵌两代 NFP：rc.2 四组（framing、video-quality、log-colour、photo-tools，第 01 步铺入）和 v0.5.1 补丁包（第 15 步覆盖）。本项目文档把 NFP v0.5.1 标为「仅参考，不参与叠加」（docs/analysis/conflicts-r32.md 开头），也就是说最终固件里 NFP 的功能全部来自底座，叠加层不再写任何 NFP 位点。本组核对的结果与这个说法一致，只有下面两处例外，两处都是 spaf 层改写了底座里由 NFP 写入的字节：

| 地址 | 底座字节（来源） | 合成固件字节 | 说明 |
|---|---|---|---|
| 0x40F3E78C | b 0x40951510（NFP rc.2） | mov w2, #0x8d7 | spaf 的 41680 字节块从 0x40F3911C 起整体覆盖，块内容以原厂代码为底。NFP 函数 0x40951510 的作用是把 w0 是否为 2 或 3 的布尔值写到 [x19+0x378]，再回 0x40F3E790。这个钩子在合成固件里丢失 |
| 0x4327C6B8 | 指针 0x40AEB1E4（NFP） | 指针 0x4320E10C（spaf） | spaf 把 Language35 目录指针改指向自己的表，spaf 标注两张表内容逐字节相同 |

第一处是功能性的，见 AUDIT-C-13。本项目在 conflicts-r32.md「nfp(参考) × spaf」表里列出了这个交点，但只按位点计数，没有写明底座的 NFP 钩子会被覆盖掉。

除这两处外，底座的全部代码段在合成固件里逐字节不变。本组用 numpy 对比了 12 个区间（pb、shutter、crop、display、ext_menu、primary、PortraitPB、extra、cardslot、字体、两个字库、lut_menu、filmsim、lut_core、XM6、movie_hook），差异字节都是 0。

### 5.2 底座与 card-wav、Live Photo 的快门音接管

底座在快门音路径上有 4 个写入点：

| 地址 | 底座的处理 | 源码 |
|---|---|---|
| 0x40F9CB64 | 原厂 ldrb w8, [x8] 换成 bl 0x401E7150（live_shutter_entry）。返回 w8 等于原厂静音字节，或者返回 1 表示静音。原厂随后的 cbnz w8 跳到 0x40F9CC08，走静音路径并在 0x40F9CC2C 返回 | src-fix37/hooks.S 第 103 行到 114 行 |
| 0x40F6CFF0 | 原厂 bl 0x40F9CCCC 换成 bl 0x401FDC40，保存全部寄存器、记录诊断后尾调原厂 0x40F9CCCC | hooks.S 第 119 行到 125 行 |
| 0x40F6E174 | 原厂 bl 0x40F9CD54 换成 bl 0x401FDCE0，同上，尾调原厂 0x40F9CD54 | hooks.S 第 126 行到 132 行 |
| 0x40E30E3C | 原厂 b 0x40E34B2C 换成 b 0x4019F790（live_shutter_dispatch） | hooks.S 和 build.py 第 2131 行 |

本项目 card-wav 层的写入点（build/audit-compose/applied.tsv）：0x40F9C5CC、0x40F9CC64、0x40F9CDA0、0x40F9CFA4 四处改成跳到追加区 0x44F6CBDC、0x44F6CC20、0x44F6CBFC、0x44F6CC40。另有 0x40E3133C、0x40E35420、0x40E35590、0x40D23C4C 四处。cwburst 模块把 card-wav 在 0x40F9D00C 的写入改回原厂值 29018ed2，并在追加区内部挂 3 个门控。

两层的关系有两条已经核实的结论。

第一，底座的入口门控和 card-wav 的函数内钩子在同一个原厂函数里串联。原厂函数从 0x40F9CB64 往下执行，0x40F9CC64 是函数中段的指令。底座让 w8 返回 1 时，原厂代码在 0x40F9CB68 跳到 0x40F9CC08 并在 0x40F9CC2C 返回，不会执行到 0x40F9CC64，所以底座判定静音时 card-wav 的自定义快门音也不会响。底座不静音时，card-wav 的钩子照常生效。

第二，card-wav 还接管了 0x40F9CDA0 和 0x40F9CFA4 两个原厂函数的入口，底座的门控不在这两个函数里。实况照片拍摄时，底座用自己的通路发声（src-fix37/audio/live_shutter_z8.c 第 66 行 codec() 直接向 0x40C7E658 投递消息），不经过 0x40F9CB64 这个函数，也不经过 card-wav 钩住的三个地址。由此可得：实况照片落拍时的快门音由底座播放原厂采样，不是用户在 card-wav 里选的 WAV。这是两层设计的自然结果，本组没有在真机或模拟器里听音验证，列为跨模块依赖交 A 组和 B 组定性。

### 5.3 底座与本项目叠加层的交叉点

按 registry.c.tsv 的「conflicts」列统计，叠加层在底座写入点上的改动只有 5 处：0x4032E130（chain-head 接管）、0x410129FC、0x4164AA90、0x44F64954（三处身份字符串改成 05.01p1）、0x401FE060（Build ID 重算为 0xF9CAEA98）。

0x4032E130 的三方链，本组在合成固件里逐条反汇编核对：

1. 0x4032E130 是 b 0x44F6D0F8（card-wav 桩）。
2. 0x44F6D0F8 比较 w1 是否在 0xFAE 到 0xFC3 之间，在则进处理主体，否则重放 mov x9, #0xac48 并 b 0x40A32040（spaf 入口）。
3. 0x40A32040 是 spaf 入口，压 0x30 字节栈帧保存参数，调用分类器 0x40A324CC。命中则恢复栈帧后 ret。落空则 b 0x40A35000。
4. 0x40A35000 是跳板，恢复 w0、w1、x2、x3，弹出栈帧，b 0x401EC618（底座 live_ui_menu_text）。
5. 0x401EC618 保存寄存器后按 id 区间分派，落空时 b 0x401FDD80，后者重放 mov x9, #0xac48 并回 0x4032E134。

落空路径上 mov x9, #0xac48 被重放两次（第 2 步一次，第 5 步一次），两次写入同一个值，x9 在原厂函数里本来就是入口处才赋值的临时寄存器，所以没有副作用。id 空间上，spaf 用 0xFAD，card-wav 用 0xFAE 到 0xFC2，底座用 0x1F40 到 0x1F4A 和 0x1F50 到 0x1F6F，三者互不重叠。

叠加层跳过的 spaf 写入共 45 处（build/audit-compose/skipped.tsv），其中 19 处是字体钩子，10 处是界面等待和轮询钩子。有三组值得主审计组知道：

| 被跳过的 spaf 写入 | 合成固件该地址的实际情况 | 后果 |
|---|---|---|
| 0x403DB694（fx_z8_menu_page，想改成 b 0x40A32000） | 原厂 cmp w0, #6。r17 底座在这里有 Fenestra 钩子，r32 底座不改 | spaf 菜单页入口不经过这个位点 |
| 0x40D60EC8（fx_z8_system_dispatch） | 底座的 b 0x401EC6BC 保留 | spaf 的系统分发处理不生效 |
| 0x402EDE28 等 19 处字体钩子、0x403FE284 等 10 处界面等待和轮询钩子 | 前者是原厂字节，后者里 0x40618B84 和 0x40618BE0 两处是底座 pb-fix37 的钩子，其余 8 处是原厂字节 | spaf 的 v36 字体机制由底座 Stage 3 的字体覆盖层取代。界面等待钩子由底座 pb_ui_wait_wrap 保留 |

这三组取舍是本项目 r32 整合设计的一部分（docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md），本组只核对字节，不评价取舍。

### 5.4 NFP 在 ROM 里的零状态区和启动拷贝（B 组线索的核实）

B 组的线索是：FENESTRA r32 内嵌的 NFP video-quality 有一块运行时状态区位于 [0x40A40000, 0x40A40F00)，镜像里全零，本项目 spaf 换窗候选窗的名义上界 0x40A40F00 越过了它，当前落位最高到 0x40A382C0，没有触及。本组的核实结果如下。

机制有四点。

1. 原厂在开机时把 MAIN 的一段从 ROM 拷贝到 RAM。0x41184D8C 处的常量是拷贝终点，原厂值 0x408BF8F0，起点是 0x40200000（原厂 0x41184D8C 到 0x41184DAC 的指令）。原厂代码用终点减起点得到长度，调用 0x41186718（本组推断它是内存分配，它的返回值随后被当作拷贝目的地址），再以 x1 等于这个目的地址、x2 等于 0x40200000、x3 等于长度调用 0x40CA9AA0（0x41184DB0 到 0x41184DD0）。
2. NFP 把这个终点提高，让自己放在这段零区里的内容进入 RAM，并且把镜像里全零的页当作可写状态使用。NFP 源码称这块 RAM 为「RAM 别名」，数值等于 ROM 地址加 0x9CF600000。出处是 refs/NikonFirmwarePatch 的 z8log/patcher.py 第 18 行（ALIAS = 0xA0F800000 - 0x40200000，注释写明「blank area (zero in the stock payload, copied to RAM once the copy end is raised)」），z8anamorphic/src/hooks.S 第 11 行到 12 行，z8quality/src/hooks.S 第 8 行。原厂自己的数据表里也有这种地址，0x44F160A0 处的 64 位字面量是 0xA0D200000，等于 0x40200000 加 0x9CF600000，说明这个对应关系来自原厂的分配顺序。目的地址恰好等于 ROM 加 0x9CF600000 这一点，本组没有在真机或模拟器里验证。
3. 拷贝终点在底座里改了三次：第 01 步 NFP rc.2 改成 0x40B00000，第 04 步 C64 搬迁改成 0x40B8A000，Stage 3 字体改成 0x40C00000。所以镜像里 [0x408BF8F0, 0x40C00000) 的每个字节开机后在 RAM 里都有一份副本，底座比原厂多拷 3410704 字节。
4. 本组用 build/audit-exp-c/alias_scan.py 在底座镜像里扫描了全部落在 [0x40160000+0x9CF600000, 0x40C00000+0x9CF600000) 范围内的 64 位字面量，按它们对应的 ROM 地址归类。这种扫描看不到用 MOVZ 和 MOVK 拼出来的地址，本组另外扫了高半字为 0xA0D1 到 0xA0DB 的 MOVK 指令，结果是 0 处。

底座里经 RAM 别名访问的 ROM 区域：

| ROM 地址 | 长度 | 镜像 | RAM 别名 | 字面量引用 | 用途 |
|---|---|---|---|---|---|
| 0x40952000 | 0x1000 | 全零 | 0xA0FF20000 | 1 处，来自 0x409628F0 | 用途未逐一核对。v0.5.1 的 opengate 模块有一个 Q3 暂存页按同样方式使用（z8opengate/patcher.py 第 155 行），v0.5.1 里地址是 0x40950000，底座里 0x40950000 页有 3069 个非零字节 |
| 0x4096F000 | 0x1000 | 全零 | 0xA0FF6F000 | 92 处，来自 0x40960480 到 0x40970BC0 的 NFP 代码和 0x44CF5110 到 0x44D11FD0 的 RAM 初始化数据。偏移 +0、+4、+8、+0x14、+0x20、+0x120、+0x1F8、+0x1F9、+0x200、+0x210、+0x770、+0x7C0、+0x988、+0xB50 | open-gate 私有状态（z8patch/contract.py 第 88 行要求全零，z8opengate/fixes/hooks.S 第 407 行） |
| 0x4097F000 | 0x1000 | 全零 | 0xA0FF7F000 | 2 处，来自 0x40970BA8 和 0x40970BB8 | anamorphic 的 AP_STATE（+0）和 AP_LATCH（+8） |
| 0x409ED000 | 0x3000 | 全零 | 0xA0F4D000 | 0 处 | v0.5.1 的 pixel shift 工作状态（z8patch/contract.py 第 83 行要求全零），底座里没有找到引用 |
| 0x40A40000 | 0xF00 | 全零 | 0xA10040000 | 1 处，来自 0x40A413C0，偏移 +0 | video-quality 的 force 标志，只用 1 个字节（z8quality/src/hooks.S 第 131 行到 133 行写入 1，第 165 行到 168 行读出后清零） |
| 0x40B0E000 | 0x1100 | 全零 | 0xA1010E000 | 4 处，来自 0x40B00A10 到 0x40B00A68。偏移 +0、+0x20、+0x21、+0x100 | Log 的 KEYS_G、VA_LAST、PB_TYPE 和 0x1000 字节的 KEYS_BUF（z8log/patcher.py 第 241 行） |
| 0x40A00000 | 0x1000 | 1011 个非零字节 | 0xA10000000 | 2 处，来自 0x44C7D5D0 和 0x44C7D650 | NFP 的数据表，这两处数据表经 RAM 副本引用它 |
| 0x40200000 | 0x1000 | 原厂数据 | 0xA0D200000 | 1 处，来自 0x44F160A0 | 原厂自己对这段拷贝的引用 |

0x40A30000 到 0x40A42000 的分配（来源是 NFP v0.5.1 源码，地址与底座镜像里 NFP rc.2 的实际字节相符）：

| 起止 | 长度 | 用途 | 底座镜像里已用 |
|---|---|---|---|
| 0x40A30000 到 0x40A31000 | 0x1000 | 共享视频菜单行记录 VIDEO_ROWS（z8patch/shared.py 第 13 行），带 video-quality 时 45 行，不带时 44 行（z8patch/contract.py 第 19 行） | 1977 字节，到 0x40A307B9 |
| 0x40A31000 到 0x40A40000 | 0xF000 | 共享视频菜单转移指针 VIDEO_EVENTS，每行 8 字节。NFP 的容量检查允许它增长到 0x40A40000（shared.py 第 104 行） | 360 字节，到 0x40A31164。0x40A32000 到 0x40A382C0 是本项目 spaf 的单元和跳板 |
| 0x40A40000 到 0x40A40F00 | 0xF00 | video-quality 的 FORCE 零状态区。构建器要求打补丁前这一段全零（z8quality/patcher.py 第 52 行），契约检查要求 0x40A40000 这一个字节为 0（z8patch/contract.py 第 85 行） | 0 |
| 0x40A40F00 到 0x40A40F10 | 16 | video-quality 的 CONFIG，两个 64 位动作指针，分别是 H.265 原生 OK 动作和 ProRes 原生 OK 动作（patcher.py 第 56 行） | 0x40A102A0 和 0x40A0005C |
| 0x40A41000 到 0x40A50000 | 0xF000 | video-quality 的代码和图标映射表，上限 0xF000（patcher.py 第 45 行）。入口 0x40A41000（tier_star_set，钩子 0x40325D48）、0x40A412E0（tier_star_force，钩子 0x406AAD0C）、0x40A41300（tier_star_nctg）、0x40A41380（tier_hq_nctg） | 1676 字节，到 0x40A4168C |
| 0x40A42000 到 0x40A50000 | 0xE000 | 上述代码区的未用部分 | 0 |

对 B 组线索的回答：状态区是 [0x40A40000, 0x40A40F00)，镜像全零，运行时经 RAM 别名 0xA10040000 使用，实际只用偏移 0 的一个字节。名义上界为 0x40A40F00 的 spaf 候选窗，最后 0xF00 字节就是这块状态区。如果将来有代码或数据落到 0x40A40000 或之后，开机拷贝会把这些字节带进 RAM 别名，force 标志就不是 0。第一个走到 0x406AA7A0 回调的 0x406AAD0C 钩子会读出非零的 force，走一次「已变化」分支，然后把字节清零。影响是一次性的，但违反了 NFP 的契约检查。当前落位最高到 0x40A382C0，距离 0x40A40000 还有 32064 字节，没有触及。

对候选窗表的影响（docs/analysis/conflicts-r32.md 第三节的 21 个候选，本组逐个对照上面的表）：

| 候选窗 | 重叠情况 |
|---|---|
| 0x40A32000 到 0x40A40F00（当前选用） | 末尾 0xF00 是 FORCE 状态区（字面量扫描确认）。整窗在 VIDEO_EVENTS 的预留增长范围内 |
| 0x40A42000 到 0x40A50000 | 在 video-quality 代码区的未用部分内 |
| 0x40A24000 到 0x40A30000 | 在 video-quality 的 PNG 区 [0x40A20000, 0x40A30000) 的未用部分内 |
| 0x40976000 到 0x40980000 | 末尾 0x1000 是 anamorphic 的 AP 状态区（字面量扫描确认） |
| 0x40971000 到 0x40974004 | 在 anamorphic 单元 [0x40970000, 0x40980000) 的代码区未用部分内 |
| 0x40969000 到 0x40970000 | 末尾 0x1000 是 open-gate 私有状态区（字面量扫描确认） |
| 0x409ED000 到 0x409F0000 | 整窗是 pixel shift 工作状态区（NFP 源码声明） |
| 0x40B0B000 到 0x40B10000 | 包含 Log 私有状态区 [0x40B0E000, 0x40B0F100)（字面量扫描确认） |
| 0x40B01000 到 0x40B08000 | 在 Log 代码区 [0x40B00000, 0x40B08000) 的未用部分内 |
| 0x40B45000 到 0x40B48000、0x40B49000 到 0x40B50000 | 在 Log 图标区和 PNG 区的未用部分内 |

其余候选（0x401A3000 到 0x401B0000、0x40A14000 到 0x40A20000、0x40A06000 到 0x40A10000、0x40958000 到 0x40960000、0x409FA000 到 0x40A00000、0x40AFA000 到 0x40B00000、0x40B1B000 到 0x40B20001、0x40B6B000 到 0x40B70000、0x40B5E000 到 0x40B62000、0x40B55000 到 0x40B58000）本组没有逐一核对归属。候选窗的挑选规则只看镜像里是否为零，没有排除 NFP 的零状态区和各单元的预留容量。见 AUDIT-C-16。

## 6. 上游「已修复」声明的核对（核查项 6）

声明来源：上游 README.md 在 c027a6b 的改动、提交 c5f3f87 的说明、PUBLICATION.json 的 qualification 字段。

| 上游声明 | 源码证据 | 合成固件里是否仍成立 |
|---|---|---|
| 10 位 HLG .HIF 和 HLG+RAW 的 XM6 SIMD 加速 | 新增 9 个 HEVC 钩子（photo_hooks.c 第 465 行 z8_np_hook_hevc_start、第 495 行 z8_np_hook_hevc_finish 等，提交 c5f3f87），格式 Z8_XM6_FMT_HIF10_420，DSP 镜像 text 段 156832 字节 | 成立。相关代码段和钩子在合成固件里未被改动 |
| HDA1 工作区 54.61 MiB，硬件 JPEG 上限 48 MiB | z8_hdf_async.h 第 70 行、第 71 行的常量 | 成立。数据安全风险另见 AUDIT-C-02 |
| .HBK 恢复、行跨度、首帧处理、连拍到回放冻结 | z8_hdf_async.h 第 37 行到 40 行的设计说明。runtime.c 第 371 行 live_handoff_photo_pb() 改为零等待 | 代码存在。回放不冻结这一点没有验证 |
| 实况照片 HEIF 和 HIF 支持 | pair_journal.c 的 pj_collect_cands()、pj_sync_dst_ext()，runtime.c 的 ticket_ext_kind() | 成立 |
| 第 8 张之后 8 槽位永久卡死 | runtime.c 第 1070 行到 1081 行 ticket_evict_floor() | 成立 |
| RAW(NEF) 预览（关闭、只 HDF、HDF 加颗粒） | z8_filmsim_abi.h 第 203 行到 206 行。z8_native_filmsim_photo.c 第 2172 行到 2180 行。钩子 0x40EAF554。Job 2 重试在 photo_hooks.c 第 382 行到 416 行 | 成立 |
| FILMSIM_PHOTO_TIMEOUT_US 放宽到 4000 毫秒 | photo_hooks.c 第 21 行到 22 行，4000000 微秒 | 成立 |
| Picture Review=On 时 0 毫秒自动回看（Issue #3） | 回看缩放钩子 0x40EAE0E4、0x40EAE7BC（z8_np_hook_review_scaler，photo_hooks.c 第 437 行） | 代码存在。显示效果没有验证 |
| Page 0x5D6 LUT 菜单黑色露边（Issue #2） | gen_photo_menu_tables.py、photo_menu.h、photo_menu_ro_tables.c 的表数据改动 | 代码存在。页面画面没有验证 |
| S&Q 制式和帧率联动，NCTG Tag 0x0017，MoviePlayCfg | sq_engine.c 第 96 行到 107 行。钩子 0x406D29D4、0x4071AFF0，sq_engine.c 第 928 行到 945 行 sq_on_pb_cfg_fix() | 成立 |
| 即时 0 字节安全旁路 | ext_cfg.c 第 1177 行到 1189 行。z8_nf_shared.h 第 135 行到 148 行 | 成立 |
| r32 通过 81.8 MB 静态审计、宿主测试、QEMU 三阶段 | 上游回执在 verify_nf/r32_receipts/，本组没有重跑这些测试 | 未验证 |
| physical_camera_verified = false（r32 独立包） | PUBLICATION.json qualification 字段。build/base-r32/stage3/main.json 里 physical_camera_verified 也是 false | 本项目文档已披露，release-manifest.json 的 device_verified 为 false |

合成固件是否改掉相关字节：第 5.1 节已经核对，底座 12 个代码段区间在合成固件里差异为 0，底座 133 个钩子位点里只有 0x4032E130 被叠加层改写。所以上表各条修复在合成固件里的代码与底座相同，叠加层没有破坏它们。叠加层自己另挂的钩子（liveguard 0x44F6C330、nraw 0x40F3D814、spaf_defaults 0x40F411E8、0x40F413B0、0x40F41468、cwburst 0x40F9D06C）会不会改变这些链路的时序，属于 A 组范围。

## 7. 上游 build.py 的构建可靠性（核查项 7）

| 检查项 | 结果 | 证据 |
|---|---|---|
| 网络依赖 | 无 | build.py 及其导入模块里没有 urllib、requests、http、socket |
| 时间戳和区域设置 | 无 | 没有 time、datetime、locale 的使用。构建日志里没有时间戳进入产物 |
| 原厂包哈希校验 | 有 | build.py 第 2479 行校验大小 99051117 和 SHA-256 d67413c2…，不符时报错退出 |
| 工具包哈希校验 | 有 | extract_toolkit() 校验 zip 的大小和 SHA-256（第 174 行到 187 行） |
| 二进制资产哈希校验 | 有 | NFP 补丁包按 manifest 的 zlib_sha256 和逐条记录校验（patch_nfp_v050.py 第 317 行、第 394 行）。XM6 按 coexist_manifest 的 sha256 校验（patch_xm6_elf0_stage0.py 第 275 行、第 294 行） |
| 字体输入 | 未固定 | find_default_font() 在系统路径里找 msyh.ttc 或 NotoSansCJK（第 198 行到 210 行），不校验字体哈希。产物哈希依赖字体文件。本机 msyh.ttc 的 SHA-256 是 d79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f |
| 编译器版本 | 只校验大版本 | find_compiler() 只检查「clang version 21.」前缀（第 152 行到 160 行）。ld.lld、llvm-objcopy、llvm-nm 只检查存在 |
| 伴随仓库 | 未固定 | --qemu-root 指向 z8-qemu 仓库，build.py 只检查一个文件是否存在（第 2481 行），不固定提交或哈希。z8_slots_image.py 等模块直接决定写入内容。本项目通过 refs/z8-qemu-ycx81 子模块固定在 d371ead7，弥补了这个缺口 |
| 最终哈希断言 | 没有 | main() 只把 exact_match_v71r7r32_main 和 exact_match_v71r7r32_package 两个布尔值写进 JSON（第 2619 行到 2620 行），不断言，退出码恒为 0。Stage 0、1、2 的「[EXACT MATCH]」也只是打印（第 1740 行、第 2332 行、第 2546 行） |
| 静默跳过校验的路径 | 有 | 上一行就是。另外 --no-xm6 和 --skip-fontzh 会产出与固定哈希不同的镜像，流程同样正常结束。本项目的 src/z8aio/base.py 第 137 行到 146 行对最终哈希做了断言，弥补了这个缺口 |
| 输出目录 | 文档与实现不符 | 文档字符串写「must not exist or be empty」，实现只做 mkdir(exist_ok=True)（第 2507 行）。在同一目录重跑时 nfp_backend.py 的 decode 以 xb 模式打开 stock.main，抛 FileExistsError |
| 原厂内容保护 | 构建器只校验输入 | 构建器不产出原厂片段以外的内容。产物是完整 MAIN，是否对外分发不在本组范围 |

哈希复核：本组对 build/base-r32/main.main 和 build/base-r32/Z_8_0417.bin 重新计算 SHA-256，分别是 4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d 和 a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a，与 build.py 第 93 行、第 94 行一致。Build ID 由本组用「把 0x401FE060 清零后取 SHA-256 前四字节再或上 0x01000000」重算，得 0xB5D0BEF5，与镜像里的值一致。

## 8. 新增代码段的可执行性（核查项 8）

- 位置：全部新增代码都在 MAIN 镜像内原厂全零的区域（第 2.3 节），虚拟地址 0x40196000 到 0x40C00000 之间。r17 的 Fenestra Core 也放在同一类零区（port-z8/PORT-STATUS.md 第 30 行：「放在零区 0x401a0000 起」），说明这段区域在原厂映射下可以执行。r32 的最终审计断言所有自定义段里没有 TLBI、AT S1E1R 或 S1E1W、TTBR 写和 ERET 指令（build.py 第 2369 行起的 custom_banks 循环），也就是新增代码完全沿用原厂的页表，不自己改映射。
- 对齐：各段起始地址都是 4 字节对齐，段边界是 0x1000 的倍数（.live_extra 的 0x401FD218 和 .live_shutter 的 0x4019F020 例外，它们位于同一 4 KiB 页内）。跳板里的栈操作都是 16 字节对齐（save_all 的 sub sp, sp, #256，SQ_SAVE_CALLER 的 sub sp, sp, #176）。
- 缓存维护：代码在 ROM 里就地执行，没有自修改代码，不需要指令缓存维护。数据方面，CPU 写给 DMA 或 DSP 的缓冲都做了 D-cache 清理：layer0_provider.c 第 3308 行按 512 KiB 分块 dc civac 加 dsb sy，z8_native_filmsim_photo.c 第 1886 行按 0x88000 分块。cardslot.c 第 205 行对 DMA 读入的整缓存行做 dc ivac。
- 是否覆盖原厂仍在使用的数据：没有。Stage 0 第 9 步断言 10 个保留段在原厂里全零，本组重新执行时断言通过。RAM 初始化表补丁改的 12 处是原厂菜单描述符指针和 3 个全零的 96 字节块，旧指针值都有断言核对（build.py 第 2274 行到 2277 行）。
- RAM 副本：0x408BF8F0 之后的代码段和字库落在开机拷贝范围 [0x40200000, 0x40C00000) 内，开机后在 RAM 里各有一份副本（第 5.4 节）。副本只是占内存，不影响执行。本组的新增代码全部从 ROM 地址执行，没有代码依赖 RAM 副本。
- 余量：.live_shutter 段已经用满（3872 字节里剩 0），.filmsim 段剩 288 字节，cardslot 代码区剩 52 字节，.live_extra 剩 260 字节，CJK 扩展字库 1 剩 249 字节、字库 2 剩 146 字节。这些段任何一点增长都会让链接断言失败，是安全失败，但说明上游接近容量上限，见 AUDIT-C-12。
- 与本项目叠加层的关系：叠加层把代码放在 0x40A32000（原厂和底座都是全零，本组核对 base_nonzero 为 0）和 MAIN 末尾之后的追加区 0x44F64960 起（48568 字节）。追加区是否会被原厂引导程序搬进内存，不在上游构建器范围内。上游的 pack_update_container() 把 MAIN 长度写死为 81807711（build.py 第 351 行），所以本项目无法用上游打包函数处理加长后的 MAIN，本项目用自己的 envelope.py。


## 9. 问题条目

标注约定：「上游自身」指问题存在于 refs/fenestra-z8 的代码或产物里，换成任何项目使用这个底座都会遇到。「本项目适配引入」指问题由 ModFusion 的叠加层与底座交叉产生。固件版本一栏里，底座指 r32 的 04.17.p0（Build ID 0xB5D0BEF5，MAIN SHA-256 4fea9a02…），合成固件指 05.01p1（Build ID 0xF9CAEA98）。

### AUDIT-C-01

- 严重程度：P2
- 归属：上游自身（发布状态），本项目继承
- 所属模块：上游 FENESTRA r32 底座 / 发布验证
- 受影响文件：refs/fenestra-z8 的 PUBLICATION.json、README.md，build/base-r32/stage3/main.json。本项目的 release-manifest.json、docs/plan-device-stages.md
- 受影响提交：上游 c027a6b。本项目 bb910332
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：无（流程问题）
- 问题描述：上游把 r32 独立升级包标为 physical_camera_verified = false。本项目整个固件以 r32 为底座，r32 新引入的异步 HDF 改写、HIF 10 位 DSP 内核、RAW 预览、自动回看修复都没有经过上游真机验证。本项目文档披露了这一点（设计文档 RA1、plan-device-stages.md），release-manifest.json 的 device_verified 是 false。
- 独立核验过程：读上游 PUBLICATION.json 的 qualification 字段和 README.md 的说明。读 build/base-r32/stage3/main.json 的 physical_camera_verified 字段。grep 本项目文档和 release-manifest.json。
- 实际代码或机器指令证据：上游 README.md：「V71.7-r32 … is marked physical_camera_verified = false for this standalone package (its underlying … fixes were verified on physical Z8 hardware prior to backporting)」。stage3/main.json：\"physical_camera_verified\": false。
- 根本原因：上游先在一个更晚的内部版本（源码注释里的 C 4.67）上验证，再把修复回移到 r32，回移后的组合没有重新上机。
- 触发条件：把 device_verified 仍为 false 的构建当作已验证固件发布。
- 实际影响：真机上可能出现 QEMU 和宿主测试覆盖不到的问题，集中在拍照后的异步处理、DSP 和回放路径。
- 是否可能影响刷机或设备安全：不影响刷机本身。影响的是功能稳定性。
- 目前测试是否能够发现：本项目的 z8-qemu 检查覆盖引导、文本链和读卡，不触发拍照和编码路径。真机阶段 D1 到 D8 能发现。
- 修复建议：在真机阶段 D8 通过之前不发布。备好只含 r32 底座、原厂长度的回退包（设计文档已有）。
- 修复后需要增加的测试：真机 D8 清单里加入连续拍摄后立即回放、HIF 加颗粒加 HDF、RAW 预览三项。
- 验证状态：已验证（上游标注与本项目披露一致）
- 结论置信度：高

### AUDIT-C-02

- 严重程度：P2
- 归属：上游自身（r32 新引入）
- 所属模块：filmsim 异步 HDF（HDA1）
- 受影响文件：refs/fenestra-z8/research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/work/filmsim/src/photo/z8_hdf_async.c、z8_hdf_async.h
- 受影响提交：上游 c5f3f87
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：.ext_menu 段内的 z8_hdf_async 代码（0x401B0000 到 0x401E2000），运行时内存 Class 0x24 的 3 个 87.375 MiB 图像槽和 54.61 MiB 工作区
- 问题描述：r32 的异步 HDF 在原厂把 DSC_xxxx.JPG 写完之后，由 CPU2 后台任务用处理后的图像重新编码硬件 JPEG，再经两次 FAT 改名替换存储卡上的这个文件。用户照片在保存之后会被固件改写，断电、拔卡或改名中途出错时的恢复依赖每张照片的 .HBK 备份。r31 及之前的版本是同步处理，不存在这条事后改写路径。
- 独立核验过程：读 z8_hdf_async.h 第 1 行到 43 行的设计说明和第 37 行到 40 行。读 z8_hdf_async.c 的提交统计（2464 行新增，r32 全新文件）。
- 实际代码或机器指令证据：z8_hdf_async.h 第 37 行到 40 行：「Completed shots re-encode graded Main JPEG + optional 160x120 Thumbnail via stock mutex-protected HW JPEG engine 0x40e82090, splice preserving 100% EXIF/APP1/MakerNotes/ICC and updating APP2 MPF offsets + in-place IFD1 thumbnail length, and commit via two FAT renames. Recovery failure retains a per-photo .HBK and halts commits.」
- 根本原因：设计选择。为了让拍照不阻塞（原方案要等 30 秒缩略图），把处理挪到后台，代价是必须替换已经落盘的文件。
- 触发条件：胶片模拟的 HDF 或颗粒作用于 JPEG 照片，并且在后台提交完成之前断电、取出存储卡，或者硬件 JPEG 编码、EXIF 拼接、改名任何一步失败。
- 实际影响：最坏情况是一张照片的 JPG 损坏或停留在半改名状态，留下 .HBK。之后所有提交停止，直到重启。NEF 文件不受影响。正常情况下照片显示带效果。
- 是否可能影响刷机或设备安全：不影响刷机。影响用户数据。
- 目前测试是否能够发现：上游有宿主测试 test_xm6_bridge_hda 和 QEMU 三阶段。本项目的自动化检查不触发拍照。没有针对「提交中途断电」的测试。
- 修复建议：由主审计组评估是否接受「固件在后台改写用户照片」这个行为，并在用户指南里写明。建议上游提供关闭异步提交、只保留实时取景预览的开关。
- 修复后需要增加的测试：宿主测试里模拟改名第二步失败和断电，验证 .HBK 能恢复原文件。真机测试连续拍摄中拔卡。
- 验证状态：部分验证（设计说明和代码存在已核实。恢复逻辑的每条分支没有逐行核对）
- 结论置信度：中

### AUDIT-C-03

- 严重程度：P2
- 归属：上游自身（r25 起存在，r32 未改）
- 所属模块：S&Q 引擎，Wave5 编码器收尾补帧钩子
- 受影响文件：work/ext_menu/sq_hooks.S、work/ext_menu/sq_engine.c
- 受影响提交：上游 4880604（引入）
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：钩子 0x402F66F4（原厂 ldr x29, [x25, #8]，底座 3b0740f9 改成 2b25fc97 即 b sq_w5_tail_pad_entry）。被跳过的原厂代码 0x402F66F8 到 0x402F6724
- 问题描述：sq_w5_tail_pad_entry 在 sq_on_w5_tail_pad() 返回非零时，跳过原厂 0x402F66F8 到 0x402F6724 的三个调用（0x40CA1990 参数 0x3F、0x40CA1A40 参数 0x4000、0x40C002A0），直接到 0x402F675C。sq_on_w5_tail_pad() 的判断条件只有三个：S&Q 已启用、影片模式、抽帧步长不小于 2。它不检查错误原因。原厂 0x402F66F4 位于一个错误路径上。
- 独立核验过程：读 sq_hooks.S 第 129 行到 139 行和 sq_engine.c 第 947 行到 952 行。用 capstone 反汇编原厂 0x402F66F4 起 28 条指令。核对底座在 0x402F66F4 的字节。
- 实际代码或机器指令证据：原厂 0x402F66F8：mov w0, #0x3f，0x402F670C：bl 0x40ca1990，0x402F6710：mov w0, #0x4000，0x402F6714：bl 0x40ca1a40，0x402F6720：bl 0x40c002a0，0x402F6724：b 0x402f675c。sq_engine.c 第 947 行到 952 行：if (!z8_sq_is_enabled() || !sq_is_movie_mode()) return 0u; … if (stride < 2u) return 0u; … return 1u;
- 根本原因：钩子按「模式」而不是按「错误类型」决定是否屏蔽上报。
- 触发条件：S&Q 快动作模式录像期间，Wave5 编码器函数 0x402F6C10 走到 0x402F66F4 这个出口。正常收尾补帧会走到这里。真正的编码错误也会走到这里。
- 实际影响：真正的编码错误不经过 0x40CA1990 和 0x40CA1A40 上报，用户看不到错误提示，可能得到一个内容不完整或损坏的短片。0x402F675C 之后的收尾仍然执行。
- 是否可能影响刷机或设备安全：不影响刷机。影响录像文件。
- 目前测试是否能够发现：上游 test_sq_r30_host.c 和 test_sq_r31_host.c 测的是模式表和抽帧计数，没有覆盖错误路径。
- 修复建议：在 sq_on_w5_tail_pad() 里加入对触发条件的判断（例如该次 flush 的错误码或待编码帧数），只在确认是收尾帧数不足时返回 1。其它情况走原厂路径。
- 修复后需要增加的测试：构造 Wave5 返回真实错误的宿主用例，断言钩子返回 0 并走原厂上报。
- 验证状态：部分验证（钩子逻辑和原厂指令已核实。0x402F6C10 在什么条件下到达 0x402F66F4 没有逆向）
- 结论置信度：中

### AUDIT-C-04

- 严重程度：P3
- 归属：上游自身（r31 引入，r32 未改）
- 所属模块：S&Q 引擎，REC 界面方向锁
- 受影响文件：work/ext_menu/sq_hooks.S、work/ext_menu/sq_engine.c、sq_engine.h
- 受影响提交：上游 75c68bd
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：钩子 0x4038D510（原厂 stp x23, x22, [sp, #-0x30]!，底座 bc31ea17 即 b sq_rec_orient_lock_entry）
- 问题描述：sq_on_ui_pose_update_block() 的判断顺序是：安全旁路则不拦。不是影片模式或没在录像则清标志不拦。其余情况一律拦截。它不检查 S&Q 模块是否开启，也不检查 S&Q 模式是否为关闭。结果是只要底座不在安全旁路状态，影片模式下的所有录像都会锁定界面方向，包括普通录像。
- 独立核验过程：读 sq_engine.c 第 1324 行到 1338 行。反汇编原厂 0x4038D510 起的函数，确认它唯一的副作用是把新的方向值写到 [0xA03228244] 并返回是否变化。
- 实际代码或机器指令证据：sq_engine.c 第 1324 行起：if (z8_nf_ctrl()->safe_bypass) return 0u; … if (!sq_is_movie_mode() || sq_read_rec_state() == 0u) { … return 0u; } … return 1u; 整个函数没有调用 z8_sq_is_enabled()。
- 根本原因：方向锁作为 S&Q 的附属功能实现，但生效范围写成了「影片模式录像」。
- 触发条件：存储卡上有 FENESTRA 目录且没有 SAFE.FLAG，影片模式录像中转动相机。
- 实际影响：录像期间取景和显示界面的方向不随相机转动而变化。这是对原厂行为的改变，上游 README 把它列为功能，但没有说明对非 S&Q 录像同样生效。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：不能。没有测试覆盖这个钩子的生效范围。
- 修复建议：如果只想在 S&Q 生效时锁定，在函数开头加 z8_sq_is_enabled() 判断并在上游文档里写明范围。如果是有意对所有录像生效，在 README 和本项目的用户指南里写明。
- 修复后需要增加的测试：宿主用例覆盖「S&Q 关闭加录像」应返回 0、「S&Q 开启加录像」返回 1。
- 验证状态：已验证（源码）。原厂录像时界面方向的原行为未在真机核对
- 结论置信度：中

### AUDIT-C-05

- 严重程度：P3
- 归属：上游自身。本项目已用 base.py 弥补
- 所属模块：上游 from-stock 构建器
- 受影响文件：refs/fenestra-z8/research/z8-live/from-stock-v71r7/build.py
- 受影响提交：上游 425d324、ba43b4c、a4785da
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）
- 涉及固件地址：无
- 问题描述：build.py 把各阶段的固定哈希写在了源码里，但从不据此报错。Stage 0、Stage 1、Stage 2 的哈希相符时打印「[EXACT MATCH]」，不相符时什么都不打印。最终 MAIN 和升级包的哈希只写进回执 JSON 的两个布尔字段。构建结束时退出码是 0。编译器小版本不同、字体文件不同、伴随仓库更新都会产出不同的镜像，而使用者只能自己去读 JSON。
- 独立核验过程：读 build.py 第 1740 行、第 2332 行、第 2546 行、第 2619 行到 2620 行。读本项目 src/z8aio/base.py 第 137 行到 146 行。
- 实际代码或机器指令证据：build.py 第 2619 行：'exact_match_v71r7r32_main': final_main_sha == EXPECTED_NF_MAIN_SHA，之后没有 assert。
- 根本原因：构建器同时服务于「必须逐字节复现」和「--no-xm6、--skip-fontzh 自定义构建」两种用途，没有区分。
- 触发条件：任何人在默认参数下运行 build.py 而产物与固定值不符。
- 实际影响：上游使用者可能把哈希不符的镜像当成已验证版本。本项目因为 base.py 做了断言，不受影响。
- 是否可能影响刷机或设备安全：间接影响，刷入未经核对的镜像有风险。
- 目前测试是否能够发现：本项目的测试能（base.py 断言）。上游没有。
- 修复建议：默认参数下 assert final_main_sha == EXPECTED_NF_MAIN_SHA，自定义参数下在回执里写明「非固定构建」。
- 修复后需要增加的测试：上游加一个「故意改一个字节后构建必须失败」的测试。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-06

- 严重程度：P3
- 归属：上游自身
- 所属模块：上游 from-stock 构建器
- 受影响文件：build.py 第 152 行到 210 行、第 2481 行
- 受影响提交：上游 425d324
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）
- 涉及固件地址：0x408C6000 到 0x40951000 和 0x40B8A000 到 0x40C00000（两个字库，内容由字体决定）
- 问题描述：三个输入没有固定。字体从系统路径取（Windows 的 msyh.ttc 或 Noto Sans CJK），不校验哈希。编译器只检查大版本号。伴随仓库 z8-qemu 只检查一个文件存在，不固定提交。这三样任何一个变了，产物哈希就会变。
- 独立核验过程：读 find_compiler()、find_default_font()、main() 的相关行。计算本机 msyh.ttc 的 SHA-256。查看 refs/z8-qemu-ycx81 的当前提交。
- 实际代码或机器指令证据：build.py 第 198 行到 210 行的候选路径列表。第 2481 行 if not (qemu_root / 'experiments/20261111/v36/from-stock/z8_slots_image.py').is_file()。
- 根本原因：构建器假定运行环境与作者的环境一致。
- 触发条件：Windows 更新了字体文件，或者换了 clang 21 的小版本，或者伴随仓库有新提交。
- 实际影响：构建器产出与固定哈希不符的镜像，再叠加 AUDIT-C-05 就是静默的。本项目把字体路径写死为 /mnt/c/Windows/Fonts/msyh.ttc，同样不校验字体哈希，字体更新后 base.py 会因为哈希不符报错，不会静默。
- 是否可能影响刷机或设备安全：不直接影响。
- 目前测试是否能够发现：本项目能（base.py 的哈希断言），但报错信息不指向字体。
- 修复建议：本项目在 fixtures.py 里记录 msyh.ttc 的 SHA-256 并在构建前校验，报错时说明字体版本不对。
- 修复后需要增加的测试：base 构建前校验字体哈希的单元测试。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-07

- 严重程度：P3
- 归属：上游自身（文档准确性）
- 所属模块：上游 from-stock 构建器文档
- 受影响文件：build.py 的文档字符串和帮助文本、research/z8-live/from-stock-v71r7/README.md
- 受影响提交：上游 a4785da、c027a6b
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：r32 的 build.py 和 README 里有多处 r31 甚至 r25 时期的文字没有更新：帮助文本写「nofenestra = V71.7-r31 Pure EL1 C 4.16」。--main-only 的说明写「skip Z_8_0416.bin」。分段注释写「Variant B: No-Fenestra Pure EL1 V71.7-r25 (04.10.p0 / Z_8_0410.bin)」。运行时打印「Compiling 65 V71.7-r31 EL1 units」而断言要求 66 个。Stage 0 和 Stage 1 的「[EXACT MATCH]」提示写「pinned V71.7-r31」。from-stock 的 README 第 46 行写默认是 r31，stage1-build.json 的 live_free 按 0x401FD000 计算得 3376，而实际边界是 PortraitPB 代码区的 0x401FCD00，实际余量 2635。
- 独立核验过程：读 build.py 全文和 README。实测各段最后一个非零字节的位置。
- 实际代码或机器指令证据：build.py 第 1752 行 print('… Compiling 65 V71.7-r31 EL1 units …') 与第 2040 行 assert len(all_objs) == 66。
- 根本原因：连续多个版本在同一文件上追加，旧文字没有清理。
- 触发条件：阅读文档或解析回执时。
- 实际影响：误导读者。live_free 字段高估 741 字节。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：不能。
- 修复建议：向上游提 Issue。本项目 BASELINE.md 里不要引用这些旧文字。
- 修复后需要增加的测试：上游加一个测试断言帮助文本里的版本号等于 EXPECTED 常量对应的版本。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-08

- 严重程度：P4
- 归属：上游自身（防御深度）
- 所属模块：上游 from-stock 构建器 Stage 0
- 受影响文件：build.py 第 1309 行（5 个 movie_hook 钩子）、第 1657 行到 1672 行（12 个 pb_sites 钩子）
- 受影响提交：上游 425d324
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）
- 涉及固件地址：0x4034974C、0x40FDC9C8、0x40C59D18、0x40D09710、0x40D09764、0x41020844、0x40D60ECC、0x4085C424、0x4085BCB0、0x4061A724、0x40619DE4、0x40618BE0、0x4063B958、0x402D9BA0、0x4085FCC0、0x40711334、0x40618B84
- 问题描述：No-Fenestra 路径的 Stage 0 直接写入这 17 个钩子，写入前不核对该地址的原有字节。同文件的 Fenestra 路径和 Stage 1 都有前像断言。
- 独立核验过程：读 build.py 相关行。本组在 registry.c.tsv 里对这 17 个地址补做了核对，原厂字节与 Stage 0 的重放指令一致。
- 实际代码或机器指令证据：build.py 第 1671 行 for va, sname, is_call in pb_sites: img[va - BASE:va - BASE + 4] = enc_branch(va, syms[sname], link=is_call)，前面没有 assert。
- 根本原因：代码从 Stage 1 复制时去掉了断言。
- 触发条件：原厂包不同（会被入口哈希拦下）或者其它步骤先改了这些地址（目前没有）。
- 实际影响：目前没有，因为原厂包哈希已经固定。这是一个缺少防线的问题。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：不能。
- 修复建议：补上前像断言。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-09

- 严重程度：P4
- 归属：上游自身
- 所属模块：上游 from-stock 构建器
- 受影响文件：build.py 第 2507 行。from-stock/nfp_backend.py 第 54 行
- 受影响提交：上游 425d324
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：文档字符串要求输出目录「must not exist or be empty」，实现只做 mkdir(exist_ok=True)。在同一目录第二次运行时，nfp_backend.py 的 decode 命令用 xb 模式打开 stock.main，抛出 FileExistsError，构建以 traceback 结束。本组第一次运行复现脚本时遇到了这个错误。
- 独立核验过程：实际运行复现脚本两次，第一次在已有 stock.main 的目录里失败，删除目录后成功。
- 实际代码或机器指令证据：错误信息 FileExistsError: [Errno 17] File exists: '…/stage0/stock.main'。
- 根本原因：文档和实现不一致。
- 触发条件：重复使用同一个输出目录。
- 实际影响：报错信息不友好，没有数据风险。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：本项目的 base.py 在目录不空时提前报错，可以规避。
- 修复建议：上游在 main() 里检查目录是否为空。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-10

- 严重程度：P3
- 归属：上游自身（来源说明）
- 所属模块：底座里的 NikonFirmwarePatch 层
- 受影响文件：build.py 第 315 行 build_nfp_rc2_4group()，from-stock-v71r7/assets/nfp_v050/
- 受影响提交：上游 425d324
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：0x402CE18C 到 0x44F6495B 里分散的约 556800 个字节
- 问题描述：底座先铺 NikonFirmwarePatch v0.4.0-rc.2 的四组补丁（602695 字节），再用 v0.5.1 补丁包覆盖（569687 字节），其中 45879 个字节被 v0.5.1 改回原厂值。最终镜像里同时存在两代 NFP 的改动。上游文档只说底座内嵌 NFP v0.5.1。
- 独立核验过程：带快照重新执行 Stage 0，逐步统计每个字节被哪一步改动，统计「第 01 步改动且后续某步改回原厂值」的字节数。
- 实际代码或机器指令证据：base-diff-per-step.c.tsv 第 2 行和第 16 行。base-diff-ranges.c.tsv 的 all_writer_steps 列里标为「01_nfp_rc2_4group+15_nfp_v050」的区间。
- 根本原因：v0.5.1 补丁包的设计是在 rc.2 之上叠加，不是替换。
- 触发条件：将来升级 NFP 或排查 NFP 功能时。
- 实际影响：功能上目前没有发现问题（本项目 nfp-parity-r32.md 做过位点级核对，1312 个位点全覆盖）。风险在维护：只看 v0.5.1 的配方会漏掉 rc.2 残留的改动。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：位点级能，功能级不能。
- 修复建议：本项目 BASELINE.md 写明底座含两代 NFP。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证（字节统计）。两代补丁并存是否引起功能冲突未验证
- 结论置信度：中

### AUDIT-C-11

- 严重程度：P3（按最坏合理情形给出）
- 归属：上游自身（r17 起沿用）
- 所属模块：运行状态存储
- 受影响文件：work/include/z8_nf_shared.h、work/ext_menu/ext_cfg.c、work/cardslot_v71r4/cardslot.c、work/src-fix37/runtime.c
- 受影响提交：上游 4880604
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：DRAM 0xA1171B000 到 0xA1172B000
- 问题描述：控制块、S&Q 状态、cardslot 状态、实况照片的 LIVE_TWIN 和 LIVE_PAIR_Q 都放在 DRAM 0xA1171B000 起的 64 KiB 里，代码只在 magic 不符时初始化。如果热重启（不断电）后这段内存保留上一次的值，magic 仍然相符，开机到重新探测完成之间，钩子会按上一次的状态工作，例如 enabled_mask 是全开而 safe_bypass 是 0。
- 独立核验过程：读 z8_nf_shared.h 的地址表和 z8_nf_mod_enabled()。读 sq_ensure_init()、cardslot.c 的三态初始化、runtime.c 对 LIVE_TWIN 和 LIVE_PAIR_Q 的 magic 判断。
- 实际代码或机器指令证据：z8_nf_shared.h 第 1 行：「Lives strictly inside boot-cleared DRAM tail 0xA1171B000..0xA1172B000」。sq_engine.c 第 208 行 if (magic != EXT_SQ_CFG_MAGIC) 才清零。
- 根本原因：依赖引导程序清零这段内存的假设。
- 触发条件：热重启，并且原厂引导程序不清这段内存。两个条件是否同时成立，本组没有条件验证。
- 实际影响：最坏情况是开机后头几秒钩子带着旧状态执行，例如 S&Q 的 active_mode 是上次的快动作。探测完成后状态被重新写入。
- 是否可能影响刷机或设备安全：不影响刷机。
- 目前测试是否能够发现：QEMU 里内存总是从零开始，发现不了。
- 修复建议：在探测完成前，让 z8_nf_mod_enabled() 同时要求 boot_phase 等于 BOOT_ACTIVE。或者加一个每次开机都变化的启动计数校验。
- 修复后需要增加的测试：真机做「录像中直接重启」的测试，观察重启后第一段录像是否正常。
- 验证状态：未验证（缺少真机热重启后的内存状态）
- 结论置信度：低

### AUDIT-C-12

- 严重程度：P4
- 归属：上游自身（可维护性）
- 所属模块：链接布局
- 受影响文件：build.py 第 1964 行到 1984 行的 .ext_menu 链接脚本和 .live_shutter 断言、filmsim_section.ld.inc
- 受影响提交：上游 c5f3f87、a4785da
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）
- 涉及固件地址：0x4019F020 到 0x4019FF40、0x409B0000 到 0x409D8000、0x401FE300 到 0x401FEF00、0x401FD218 到 0x401FE000
- 问题描述：四个段接近或已经写满：.live_shutter 剩 0 字节，.filmsim 剩 288 字节，cardslot 代码区剩 52 字节，.live_extra 剩 260 字节。本项目将来升到上游新版本时，任何一段增长都会让链接断言失败。
- 独立核验过程：统计 stage1.main 和 stage0-base.main 里各段最后一个非零字节的位置。
- 实际代码或机器指令证据：第 2.3 节的表。
- 根本原因：上游按当时大小划段，没有留余量。
- 触发条件：升级上游版本或本项目往这些段加代码。
- 实际影响：链接失败，属于安全失败，不会产出坏镜像。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：能（链接断言）。
- 修复建议：升级时先看各段余量，必要时向上游提 Issue 调整段边界。
- 修复后需要增加的测试：本项目加一个测试，构建后把各段余量写进 report.json。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-13

- 严重程度：P2
- 归属：本项目适配引入
- 所属模块：spaf 叠加层与底座 NFP 层的交叉
- 受影响文件：src/z8aio/spaf_defaults.py 及生成 build/audit-compose/applied.tsv 的规则（rules/、rules/reconciliation.json）。docs/analysis/conflicts-r32.md
- 受影响提交：本项目 bb910332
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）。合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：0x40F3911C 到 0x40F433EC（spaf 块），其中 0x40F3E78C
- 问题描述：spaf 层把一块 41680 字节的代码从 0x40F3911C 起整体写入。这块代码以原厂代码为底，而底座在这一块里有一处 NFP rc.2 钩子：0x40F3E78C 的原厂指令 str w0, [x19, #0x378] 被底座改成 b 0x40951510。spaf 块写入后，0x40F3E78C 变成 mov w2, #0x8d7，0x40F3E790 变成 bl 0x41012C84，底座的 NFP 钩子不存在了。
- 独立核验过程：对比原厂、底座、合成固件在 0x40F3E78C 和 0x40F3E790 的字。反汇编底座 0x40951510。读 conflicts-r32.md 的「nfp(参考) × spaf」表。
- 实际代码或机器指令证据：原厂 0x40F3E78C：b9037a60（str w0, [x19, #0x378]）。底座：17e84b61（b 0x40951510）。合成：52811ae2（mov w2, #0x8d7）。底座 0x40951510：mov w8, w0; cmp w8, #2; b.eq +; cmp w8, #3; b.ne +; mov w8, #0; b +; mov w8, #1; str w8, [x19, #0x378]; b 0x40f3e790。
- 根本原因：spaf 层来自一个以原厂为底的参考构建，整块覆盖时没有保留底座在同一区域的改动。
- 触发条件：使用合成固件，执行到 0x40F3E78C 所在的原厂分发函数。
- 实际影响：NFP 在这个位点的行为（把 [x19+0x378] 从原始值改成布尔值）在合成固件里不再发生。这一位点属于 NFP 哪一组功能、对用户可见的影响是什么，本组没有查清。
- 是否可能影响刷机或设备安全：不影响刷机。
- 目前测试是否能够发现：compose 的对账只按位点计数，不比较被覆盖的底座字节来源。
- 修复建议：由 B 组对照 NFP rc.2 的配方确定这一位点的功能。如果是本项目要保留的 NFP 功能，在 spaf 块里补上等价逻辑或者把这一句排除在 spaf 块之外。
- 修复后需要增加的测试：compose 加一条规则：叠加层写入覆盖了底座非原厂字节时，必须在对账表里逐条列出来源。
- 验证状态：部分验证（字节已核实。功能影响未验证）
- 结论置信度：中

### AUDIT-C-14

- 严重程度：P3
- 归属：本项目适配引入（设计取舍，供 A 组和 B 组定性）
- 所属模块：spaf 层跳过的写入
- 受影响文件：rules/、rules/reconciliation.json、src/z8aio/compose.py，build/audit-compose/skipped.tsv
- 受影响提交：本项目 bb910332
- 涉及固件版本及 Build ID：合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：0x403DB694、0x403AF53C、0x40D60EC8、0x402EDE28 起 19 处、0x403FE284 起 10 处
- 问题描述：spaf 层有 45 处写入被 compose 跳过。其中 0x403DB694 和 0x403AF53C 在合成固件里是原厂字节，spaf 的菜单页和菜单导航入口不经过这两个位点。0x40D60EC8 是底座的 live_ui_system_dispatch，0x4032E130 由 chain-head 接管。0x4327C6B8 由 spaf 的另一条写入接管。3 处身份字符串由本项目的 identity 层接管。0x40618B84 和 0x40618BE0 是底座 pb-fix37 的钩子。其余 8 处界面等待轮询钩子、19 处字体钩子和 4 处载体指针是原厂字节。r17 底座在 0x403DB694 有 Fenestra 钩子，spaf 的这些写入在 r17 时代是与底座钩子串联的。r32 底座不再钩这个地址，跳过的结果与 r17 时代不同。
- 独立核验过程：读 skipped.tsv 并按 tag 分类计数。对比三份镜像在这些地址的字。
- 实际代码或机器指令证据：合成固件 0x403DB694：7100181f（cmp w0, #6，原厂）。spaf 想写入 5b5a1914（b 0x40A32000）。
- 根本原因：跳过规则按「该地址底座已有写入」判定，没有区分「底座钩子与 spaf 钩子串联」和「底座保持原厂、spaf 功能丢失」两种情况。
- 触发条件：用户进入 spaf 菜单页或者触发系统分发事件。
- 实际影响：取决于 spaf 在 r17 时代通过这两个入口实现的功能是否还有其它入口（例如 0x4032E130 的三方链和 0x4051852C 的自定义菜单入口已应用）。本组没有核对功能层面。
- 是否可能影响刷机或设备安全：不影响刷机。
- 目前测试是否能够发现：tests/test_chain.py 覆盖 0x4032E130 链，不覆盖 0x403DB694 和 0x403AF53C。
- 修复建议：A 组在 hooks 审计里确认 spaf 菜单页的全部入口。如果功能确实缺失，需要把这两处改成与底座或原厂串联的链。
- 修复后需要增加的测试：针对 0x403DB694 和 0x403AF53C 的链测试或者明确的「功能已放弃」记录。
- 验证状态：部分验证（字节已核实。功能影响未验证）
- 结论置信度：中

### AUDIT-C-15

- 严重程度：P4
- 归属：上游自身（文档准确性）
- 所属模块：r32 回移代码的注释
- 受影响文件：work/filmsim/src/photo/z8_hdf_async.h、work/src-fix37/runtime.c、work/filmsim/src/photo/photo_hooks.c
- 受影响提交：上游 c5f3f87
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）
- 涉及固件地址：无
- 问题描述：r32 发布为 C 4.17，但回移进来的代码注释里写的是别的版本号：C 4.67（z8_hdf_async.h 第 2 行、runtime.c 第 296 行、第 390 行、第 406 行）和 C 4.71（photo_hooks.c 第 2 行）。这表明修复来自另一个版本线。
- 独立核验过程：grep 源码里的「C 4.67」。
- 实际代码或机器指令证据：z8_hdf_async.h 第 2 行：「Nikon Z8 C 4.67 Live-Like True Asynchronous Background HDF/Grain Engine ('HDA1')」。
- 根本原因：回移时没有改注释。
- 触发条件：阅读源码时。
- 实际影响：版本线索混乱，和 AUDIT-C-01 一起说明 r32 是拼接版本。
- 是否可能影响刷机或设备安全：不影响。
- 目前测试是否能够发现：不能。
- 修复建议：向上游提 Issue 说明注释版本号。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-16

- 严重程度：P3
- 归属：本项目适配引入（潜在问题，当前没有触发）
- 所属模块：spaf 换窗候选表与底座 NFP 层的交叉
- 受影响文件：docs/analysis/conflicts-r32.md 第三节、rules/reconciliation.json 第 122 行起的 range:0x40A32000-0x40A40F00 条目
- 受影响提交：本项目 bb910332
- 涉及固件版本及 Build ID：合成固件 05.01.p1（0xF9CAEA98）
- 涉及固件地址：0x40A40000 到 0x40A40F00（video-quality 的 force 状态区）、0x4096F000 到 0x40970000（open-gate 私有状态）、0x4097F000 到 0x40980000（anamorphic 状态）、0x409ED000 到 0x409F0000（pixel shift 状态）、0x40B0E000 到 0x40B0F100（Log 私有状态）
- 问题描述：底座里 NFP 有 5 块镜像全零的状态区，运行时经 RAM 别名读写（第 5.4 节）。本项目 spaf 换窗候选表按「镜像里为零」判定空闲，当前选用的窗 [0x40A32000, 0x40A40F00) 的名义上界越过了第一块状态区，候选表里另有 4 个窗压在其它状态区上，6 个窗落在 NFP 各单元的预留容量内。当前落位最高到 0x40A382C0，没有进入任何状态区。
- 独立核验过程：读 refs/NikonFirmwarePatch 的 z8quality、z8log、z8anamorphic、z8patch 的源码，确定状态区地址、别名常量和契约检查。用 alias_scan.py 扫描底座镜像里全部落在别名范围内的 64 位字面量，确认每块状态区的引用者和使用偏移。核对原厂 0x41184D8C 处拷贝终点的指令和三次修改。把 conflicts-r32.md 的 21 个候选逐个与状态区和预留区对照。
- 实际代码或机器指令证据：refs/NikonFirmwarePatch/z8quality/patcher.py 第 10 行 CODE, CONFIG, FORCE, PNG=0x40A41000,0x40A40F00,0x40A40000,0x40A20000，第 52 行 require(len(code)<=0xF000 and not any(eg[FORCE-BASE:CONFIG-BASE]),'Star code or state allocation')。z8patch/contract.py 第 85 行 need(new[0x40A40000-base]==0,'star force initially clear')。底座 0x40A413C0 处的字面量是 0xA10040000。rules/reconciliation.json 的 site 是 range:0x40A32000-0x40A40F00。
- 根本原因：候选窗的判定只看镜像里是否为零，而 NFP 的零状态区在镜像里就是零。
- 触发条件：spaf 的单元、arena 或跳板增长到 0x40A40000 之后，或者换窗时选到与状态区重叠的其它候选。
- 实际影响：当前没有。占用 0x40A40000 时，video-quality 的 force 标志开机非零，第一段短片会被强制重发一次星级。占用其它状态区时，对应功能的状态开机就是代码字节。
- 是否可能影响刷机或设备安全：不影响刷机。
- 目前测试是否能够发现：不能。compose 有「拷贝终点不低于单元最高地址」的断言，没有「单元不进入 NFP 状态区」的断言。
- 修复建议：把当前窗的上界改成 0x40A40000。候选窗规则排除上面 5 个状态区和 NFP 各单元的预留区。
- 修复后需要增加的测试：compose 构建期断言 5 个状态区在合成镜像里全零。
- 验证状态：已验证（状态区位置、引用方式、候选窗重叠都已核实）
- 结论置信度：高

## 10. 未验证事项

1. r32 底座在真机上的全部功能（上游自己也标为未验证）。缺少真机。
2. AUDIT-C-02 的 .HBK 恢复逻辑每条分支的正确性。本组只读了设计说明，没有逐行核对 z8_hdf_async.c 的 2464 行。
3. AUDIT-C-03 里原厂函数 0x402F6C10 到达 0x402F66F4 的全部条件。需要逆向该函数。
4. AUDIT-C-11 的热重启后 DRAM 0xA1171B000 是否为零。需要真机。
5. NFSP 和 HDA1 两条路径的互斥条件在连拍、RAW 加 JPEG、HIF 切换时的时序。需要真机或完整的 QEMU 拍照流程。
6. 实况照片的缓冲区释放路径和 0x40E90838 中断入口的栈余量。需要逆向原厂中断栈布局。
7. S&Q 快动作丢弃 ISP 帧之后，输出文件的时间戳是否连续、音频是否同步。需要真机拍摄的文件。
8. 上游的测试回执（verify_nf/r32_receipts/）本组没有重跑。
9. r31 的 Stage 0 产物本组没有重建，只确认了 r32 的。
10. NFP 钩子 0x40F3E78C 属于哪一组 NFP 功能。需要对照 NikonFirmwarePatch rc.2 的配方。
11. 启动拷贝的目的地址是否恒等于 ROM 地址加 0x9CF600000。这个对应关系来自 NFP 源码和原厂的一处字面量，本组没有在真机或模拟器里验证。
12. ROM 0x40952000 页的用途。底座里有一处字面量引用它，NFP v0.5.1 源码里对应的暂存页在 0x40950000。
13. 候选窗表里另外 10 个候选的归属，本组没有逐一核对。
14. 底座里 NFP rc.2 与 v0.5.1 补丁包的具体功能差异。rc.2 在仓库里只有预编译二进制。

## 11. 跨模块依赖

- 交 B 组：AUDIT-C-13（spaf 块覆盖底座 NFP 钩子）需要对照 NFP 配方定性。建议 compose 的对账规则列出被覆盖字节的来源层。
- 交 A 组：AUDIT-C-14（0x403DB694、0x403AF53C 被跳过后 spaf 菜单页入口）需要确认 spaf 功能是否完整。第 5.2 节 card-wav 与底座快门音的关系需要定性「实况照片落拍使用原厂快门音」是否可接受。
- 交 B 组：AUDIT-C-16，spaf 候选窗表与 NFP 零状态区的重叠。5 个状态区的地址在第 5.4 节，可以直接写进候选窗的排除规则。
- 交 B 组：叠加层代码放在 MAIN 末尾之后的追加区（0x44F64960 起 48568 字节），依赖原厂引导程序搬运加长的镜像，本组没有验证搬运长度。
- 交主审计组：AUDIT-C-01 的发布关卡。AUDIT-C-02 是否接受「后台改写用户照片」的设计。
- 交 E 组：AUDIT-C-05 和 AUDIT-C-06 的缓解措施在 src/z8aio/base.py，字体哈希校验建议落在 fixtures.py。

## 12. 证据文件

- docs/review/audit-evidence/upstream-commits.c.tsv：15 个提交、1029 个文件的清单和归类。
- docs/review/audit-evidence/registry.c.tsv：底座层 1245 行写入点登记，覆盖全部 775 个差异区间。
- docs/review/audit-evidence/nfp-v050-records.c.tsv：NFP v0.5.1 补丁包的 1320 条写入记录。
- docs/review/audit-evidence/base-diff-per-step.c.tsv：Stage 0 的 20 个快照和 Stage 1 到 3 的逐步统计。
- docs/review/audit-evidence/base-diff-ranges.c.tsv：原厂到底座 775 个差异区间的归因。
- build/audit-exp-c/：复现脚本 repro_stage0.py、归因脚本 attribute.py 和 evidence_tables.py、登记表生成脚本 gen_registry.py、查询工具 fw.py 和 disasm_c.py、提交归类脚本 classify_commits.py。
- build/audit-exp-c/gen_registry_appendix.py：登记表补全脚本（599 个 C64 搬迁补丁、区间行、钩子恢复点和源码行、NFP 状态区）。
- build/audit-exp-c/alias_scan.py、alias_scan2.py、nfp_region.py、nfp_refs.py、nfp_refs2.py、nfp_dump.py：NFP 状态区和 RAM 别名的扫描脚本，nfp_40a41000.dis 是 0x40A41000 起的反汇编。
- build/audit-exp-c/repro/snap/：Stage 0 的 20 个快照镜像（每个 81.8 MB，可删除）。

