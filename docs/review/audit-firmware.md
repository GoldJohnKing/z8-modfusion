# B 组审计报告：最终合成镜像的完整性与不变式检查

目标提交 SHA：bb910332ce3c1de07455ee95c7489e95f5c188aa（基准提交 0e6bec1d602964cb2bbe11b15273f7b5775fd5b4）
审计时间：2026-12-15
审计组：B 组（补丁整合与内存布局，固件补丁开发工程师角色）
审计范围：build/aio/main.main 与 build/aio/Z_8_AIO_0501p1.bin 的字节级完整性、覆盖比对、启动拷贝终点、原厂长度常量残留、追加单元对齐与重定位、升级包封装、身份字段、合成器构建期断言的独立复核。

## 1. 结论摘要

1. 最终合成 MAIN 相对原厂的 7,978,104 个改动字节全部能归因：2,302,821 个属于 FENESTRA 底座差异区间，其余全部落在合成器登记的 applied 写入范围内。既不在底座区间也不在 applied 写入范围内的改动字节数是 0。追加区 48,568 字节里 16,279 个非零字节全部在 cardwav 的两条 appended 写入范围内。
2. MAIN 增长 48,568 字节是 3 字节对齐衬、30,368 字节表区（含零填充）和 18,197 字节单元（含 13 字节尾横幅）之和。启动拷贝终点保持底座的 0x40C00000，等于目的缓冲区 10 MiB 的上限；本项目没有改它，也不需要改。合成 MAIN、追加区和其它四个模块里都没有等于原厂长度的常量。
3. card-wav 单元放在 0x44F6C000，按 4 KiB 对齐，链接地址等于落位地址，ELF 没有重定位项，不需要运行时重定位。合成镜像里的单元与链接产物 adapter.bin 只差 10 处预期补丁（28 字节），cwburst 与 liveguard 改写的 4 个位置都在 m2_api 函数的代码里。
4. 升级包在 MAIN 载荷之外有 12 个字节不同：模块名 4 字节、EG 模块长度 3 字节、模块 3 起点 2 字节、模块 4 起点 3 字节。其余四个模块与原厂逐字节相同。包体 CRC16、EG 模块 CRC16、外层 SHA-1 都按格式复算一致。
5. 合成器的构建期断言逐项独立复核都成立。发现 4 个问题：P3 两个（AUDIT-B-01、AUDIT-B-02），P4 两个（AUDIT-B-03、AUDIT-B-04），没有 P0 到 P2。

## 2. 产物身份

| 项目 | 值 |
|---|---|
| build/aio/main.main | 81,856,277 字节，SHA-256 8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6 |
| build/aio/Z_8_AIO_0501p1.bin | 99,099,685 字节，SHA-256 1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e |
| build/aio/report.json | main_sha256 与上表一致，build_id 0xf9caea98，main_len 81856277，package_len 99099685 |
| build/audit-compose/compose_result.pkl | main_sha256、package_sha256、build_id 与 report.json 一致；applied 108、skipped 51、idempotent 10 条，与三份 tsv 的集合相同 |
| 子模块 | refs/fenestra-z8 c027a6b6、refs/z8-card-wav 2e3fdebc、refs/z8-single-point-subject-detection f1f6ac97、refs/expeed7-models ba7270a6 |

## 3. 字节级完整性

把合成 MAIN 截到原厂长度 81,807,709 后，每个字节按"原厂、底座、合成"三方的值分成五类（实验 01b、20）。

| 类别 | 字节数 | 含义 |
|---|---|---|
| 未改动 | 73,845,881 | 三方相同 |
| 仅底座改动 | 2,302,821 | 底座不同于原厂，合成等于底座 |
| 底座改动被还原 | 3 | 底座不同于原厂，合成等于原厂 |
| 仅叠加层改动 | 5,658,989 | 底座等于原厂，合成不同 |
| 叠加层改在底座改动之上 | 15 | 三方互不相同 |
| 追加区非零 | 16,279 | 原厂长度之外 |

"底座改动被还原"的 3 个字节是 0x41012A04、0x4164AA94、0x44F64958，都是身份字符串里 05.01.p1 恰好与原厂 03.11.b0 同位置的字符相同，不是真的还原。"叠加层改在底座改动之上"的 15 个字节是 Build ID 4 个、链首 4 个、AF blob 覆盖底座 N-RAW 钩 4 个、身份位 3 个，全部有对账条目。

被后写者部分覆盖的 applied 写入有 4 条，共 40 字节，都与设计一致：spaf 的 AF blob 写入被 z8aio/nraw 改 4 字节、被 z8aio/spaf_defaults 改 12 字节；cardwav 的 0x40F9D00C 钩字被 z8aio/cwburst 还原 4 字节；cardwav 的 appended-unit 被 liveguard 改 4 字节、被 cwburst 改 11 字节、被 identity 改横幅 5 字节；cardwav 的 3 条幂等身份字节随后被 identity 覆盖。

## 4. 覆盖比对

这是本组最重要的一项。口径一：合成 MAIN 相对原厂的每个改动字节，必须落在某条 applied 或 idempotent 写入的范围内，或者落在底座差异区间内。结果未覆盖字节数是 0（实验 03）。口径二：只用 applied 写入加底座差异区间，不含 idempotent。结果未覆盖字节数也是 0（实验 20）。追加区按"非零字节必须在 appended 写入范围内"核对，未覆盖数是 0。

反向核对也做了。每条 applied 写入的新值与最终镜像逐字节比较，不同的只有上面第 3 节列出的 4 条被后写者覆盖的写入，没有来历不明的差异。

## 5. 启动拷贝终点与缓冲区上限

0x41184D8C 处的 movz 加三个 movk 序列独立解码（实验 11）：原厂得到 x8 等于 0x408BF8F0，底座与合成镜像得到 0x40C00000。合成器自带的 decode_copy_end 对三份镜像给出相同结果。合成镜像在 [0x41184D40, 0x41184E48) 与底座逐字节相同，相对原厂只差 0x41184D8D、0x41184D8E、0x41184D90、0x41184D91 四个字节（另有 0x41184DE8 起四个字节是底座的 fenestra 改动，在同一区间内）。

缓冲区上限的证据有两条，都在原厂未改动的代码里：0x41184DD8 装入的重映射长度是 0xA00000；模式 0 在 0x41184D68 用目的地址加 0xA00000 计算第二块缓冲区。拷贝长度 0xA00000 恰好填满第一块缓冲区。本项目在窗口内的最高地址 0x40A382C0 低于 0x40C00000，compose 的 assert_copy_end 每次构建都核对这一点。详见内存布局报告第 5 节。

## 6. 原厂长度的残留常量

在合成 MAIN（截到原厂长度）、追加区、最终升级包的其余四个模块里搜索下列常量的 64 位字面量与 32 位对齐字（实验 11、11b）：原厂 MAIN 长度 81807709、原厂 EG 模块长度 81807711、原厂末尾虚拟地址 0x44F6495D 与 0x44F6495F、0x44F64950、0x44F64954、按 4 KiB 取整的 0x4E04000 与 0x4E05000、原厂长度减 2 与减 9。

| 常量 | 合成 MAIN | 追加区 | 其余四个模块 | 判断 |
|---|---|---|---|---|
| 81807709、81807711 | 0 | 0 | 0 | 没有任何模块用原厂长度限定 MAIN 范围 |
| 0x44F6495D、0x44F6495F | 0 | 0 | 0 | 同上 |
| 0x44F64950 | 0 | 0 | 0 | 原厂唯一的命中在内存权限记录 0x44F16120，已由 card-wav 改成 0x44F6C000 |
| 0x44F64960、0x44F71000 | 各 1 | 0 | 0 | 都是 card-wav 自己写入的指针与记录 |
| 0x44F20000 | 3 | 0 | 0 | 两处是内存权限记录的起点，一处是 0x43CEE82E 的非对齐数据 |
| 0x45980000 | 5 | 0 | 0 | 内存区域描述里的上界（0x44F15E10、0x44F15E30、0x44D88B30、0x44D88B58，另 1 处非对齐），追加单元终点 0x44F71000 远低于它 |

包体里 MAIN 之外的长度字段只有模块目录：EG 模块长度由 81807711 变为 81856279，模块 3 与模块 4 的起始偏移各加 48568。包体其余位置没有等于新旧 MAIN 长度或包长的常量。

## 7. 追加单元的对齐、重定位与补丁位

对齐：单元起点 0x44F6C000 是 4 KiB 的整数倍。单元末尾 0x44F70715 按 4 KiB 向上取整是 0x44F71000，card-wav 把它写进内存权限记录作为 RX 区终点。

重定位：build/cardwav-ref/native/adapter.elf 的程序头显示 .text 段的虚拟地址就是 0x44F6C000（LOAD，R E，0x431C 字节），.rodata 在 0x44F70320（0x3E8 字节），文件没有重定位项（llvm-readelf -r 输出 There are no relocations in this file）。链接地址等于落位地址，单元内部的 PC 相对分支和字面量按链接结果就是最终位置的结果，不需要运行时重定位。单元离开单元的分支（例如回原厂续行 0x40E35424）在链接时就按原厂地址解析，原厂代码没有搬动，所以仍然正确。

单元内容与链接产物 adapter.bin 逐字节比较（实验 08）：18,184 字节里只有 10 处共 28 个字节不同，全部是预期补丁。

| 单元内偏移 | 虚拟地址 | 链接值 | 最终值 | 来源 |
|---|---|---|---|---|
| 0x330 | 0x44F6C330 | 68425fb8（ldur w8, [x19, #-0xc]） | 342beb16（b 0x40A37000） | liveguard |
| 0x3D8 | 0x44F6C3D8 | 1f1900f1（cmp x8, #6） | 8a2feb16（b 0x40A38200） | cwburst |
| 0x44C | 0x44F6C44C | 1f1900f1（cmp x8, #6） | 7d2feb16（b 0x40A38240） | cwburst |
| 0x454 | 0x44F6C454 | cb008052（mov w11, #6） | 0b0040b9（ldr w11, [x0]） | cwburst |
| 0x10F8、0x1100 | 0x44F6D0F8、0x44F6D100 | cmp w1, #0xc54、#0xc69 | #0xfae、#0xfc3 | chain 的 card-wav id 迁移 |
| 0x110C | 0x44F6D10C | 0a04cf17 即 b 0x4032E134 | cd13eb16 即 b 0x40A32040 | chain 的落空分支重编码 |
| 0x2758、0x2AA4、0x2BAC | 0x44F6E758、0x44F6EAA4、0x44F6EBAC | add 或 cmp、sub 的立即数 0xc4f、0xc54、0xc55 | 0xfa9、0xfae、0xfaf | chain 的 card-wav id 迁移 |

四个被改写的位置都是代码而不是数据：按 symbols.txt，m2_api 的入口是 0x44F6C2E0，下一个符号 m2_api_result 在 0x44F6C668，四个偏移 0x330、0x3D8、0x44C、0x454 都在这个函数的 .text 范围内；反汇编见 docs/review/audit-evidence/disasm.b.hook-sites.txt。单元末尾 0x44F70708 起的 13 字节是尾横幅 Ver.05.01.p1，位于 .rodata 之后的链接预留位置。

## 8. 升级包封装逐项核对

用 refs/z8-card-wav 的 z8cardwav.envelope 与 z8cardwav.stack 按原厂包恢复的 XOR 表解开最终包，再与原厂包逐字节比较（实验 07）。

| 项目 | 原厂包 | 最终包 | 判断 |
|---|---|---|---|
| 文件长度 | 99,051,117 | 99,099,685 | 差 48,568，等于 MAIN 增量 |
| 外层 [0, 20) SHA-1 | 61060072… | 6ba6be46… | 等于 SHA1(body 加 AUTH_APPEND)，复算一致 |
| 外层 [20, 32) | 5866cd12… | 相同 | 外场字段不变 |
| 包体 [0, 32) | 32 个空格 | 相同 | |
| 包体 [32, 48) 模块目录头 | (5, 208, 0, 0) | 相同 | |
| 模块 0 ex2070_030000.bi | 起点 208，长度 524,290 | 相同 | 内容逐字节相同，CRC16 余数为 0 |
| 模块 1 _tpj01_0210.bin | 起点 524,498，长度 57,346 | 相同 | 同上 |
| 模块 2 名字 | eg2070_0311b0.bi | eg2070_0501p1.bi | 4 个字节不同，匹配 envelope.py 的正则 |
| 模块 2 起点 | 581,844 | 581,844 | 相同 |
| 模块 2 长度 | 81,807,711 | 81,856,279 | 差 48,568，等于 MAIN 加 2 字节 CRC |
| 模块 3 vr2070_010100.bi | 起点 82,389,555 | 起点 82,438,123 | 平移 48,568，内容逐字节相同 |
| 模块 4 li2070_0311b0.bi | 起点 83,228,219 | 起点 83,276,787 | 平移 48,568，内容逐字节相同 |
| 模块连续性 | 208 起首尾相接 | 首尾相接，末模块止于 99,099,637 | 之后是 2 字节 CRC 加 14 个零 |
| 包体 CRC16 | c811 | 0218 | 等于 crc_hqx(body[:-16])，crc_hqx(body[:-14]) 等于 0 |
| 包体尾 14 字节 | 全零 | 全零 | |
| EG 模块 | main 加 CRC 201b | main 加 CRC 2cce | EG 等于 main.main 加 crc_hqx(main)，crc_hqx(eg) 等于 0 |
| 密文与明文差异 | | | 公共长度内密文异或等于明文异或，XOR 流同步 |

48568 的来源已核对：原厂 MAIN 末尾 0x44F6495D 之后 3 字节对齐衬到 16 字节边界，表区写到 0x44F65779 后零填充到 0x44F6C000，单元 18,184 字节加横幅 13 字节。即 3 加 30,368 加 18,197。

逐项读过的封包代码：src/z8aio/envelope.py 的 repack 与 repack_package 只做 EG 加 CRC16 并调用 z8stack.pack；z8stack.pack 以原厂包体前 208 字节为骨架，按原厂模块顺序重写目录（名字、起点、长度、两个保留零）并顺序拼接，再追加 CRC16 与 14 个零，最后计算 SHA-1 并用原厂表做 XOR。最终包的每一处差异都能对上这段代码。

## 9. 身份字段

| 字段 | 位置 | 合成镜像的值 | 核对方式 |
|---|---|---|---|
| 公共版本指令族 | 0x410129FC 起 12 字节 | 08a68652 c805a672 29068052 | 按 identity.py 的公式解码为 05.01 |
| 运行时身份 | 0x4164AA90 起 9 字节 | 05.01.p1 加 NUL | 字节 |
| 尾身份 | 0x44F64954 起 9 字节 | 05.01.p1 加 NUL | 字节 |
| 模块尾横幅 | 0x44F70708 起 13 字节 | Ver.05.01.p1 加 NUL | 字节 |
| Build ID | 0x401FE060 起 4 字节 | 0xF9CAEA98 | 清零后整镜像 SHA-256 的前 4 字节小端或上 0x01000000，复算一致（实验 11b）；底座同法复算得 0xB5D0BEF5 |
| CRC16 邻域 | 0x410129D0 起 4 字节 | d2ffff17 | 与原厂、底座相同 |
| 模块名 | 包体 [112, 128) | eg2070_0501p1.bi | 由版本 05.01.p1 派生 |

## 10. 构建期不变式独立复核

下表列出 compose() 在构建末尾执行的断言，以及本审计不依赖合成器得到的对应结果。

| compose() 的断言 | 本审计的独立结果 |
|---|---|
| copy_end_unchanged 与 assert_copy_end | 终点 0x40C00000 独立解码一致；窗口最高地址 0x40A382C0 低于终点（实验 11、13） |
| assert_single_writer（白名单外无多写者） | 按同口径重算 69 个多写者字节全部在白名单内（实验 10） |
| assert_coverage（每个交点恰有一条目） | 合成器口径通过；把 skipped 写入纳入后有 3 处无条目（实验 18），见 AUDIT-B-01 |
| assert_extbank_integrity | 两条 DS 条目 0x4400B838 与 0x44013788 的字段与原厂相同；arena+0x424 是 mov x0, xzr（实验 12） |
| assert_cwburst | 五处补丁字与三段跳板在最终镜像里与模块常量一致，0x40F9D00C 等于原厂（实验 08、反汇编） |
| assert_no_alias_placement | 自有代码都在 [0x40A32000, 0x40A382C0)，不在初始化数据段 [0x4B13000, 0x4DC0000) 内 |
| assert_shim_window | 四个硬编码跳板的起点都在窗内且高于 arena 末端与链跳板末端 |
| assert_new_ids | 0xFAD 不在 NFP 区间、不在 r31 保留区间、不超过 0xFFF；分类表副本加 0xFAD 处的字节是 0；spaf 写入区无 0xC41 残留 |
| 模型层必须全部落地 | pcnnp 5 条、qdata 2 条都在 applied，无 skipped |
| 身份最后写 | 没有对应的构建期断言，见 AUDIT-B-03 |

## 11. 问题索引

| 编号 | 严重程度 | 一句话 |
|---|---|---|
| AUDIT-B-01 | P3 | 对账表缺 fenestra 与 spaf 在 0x40D60EC8、0x40618B84、0x40618BE0 的 3 条条目，覆盖检查对 skipped 写入是盲区 |
| AUDIT-B-02 | P3 | spaf 换窗候选窗的名义上界 0x40A40F00 越过 NFP 运行时状态块 [0x40A40000, 0x40A40F00)，当前落位未触及 |
| AUDIT-B-03 | P4 | compose() 没有 Build ID 反算与尾横幅的终检，身份终写提前时产出错误镜像而不报错 |
| AUDIT-B-04 | P4 | 对账表文字、白名单空项、测试覆盖集与注释四处与实际不符 |

各条目的完整字段在 audit-conflicts.md（AUDIT-B-01、03、04）与 audit-memory-map.md（AUDIT-B-02）。

## 12. 未验证事项

- 刷写器是否把 EG 模块新增的 48,568 字节完整写入闪存并映射到 0x44F64960 之后。没有刷机条件。
- 内存权限记录 {2, 0xF, 0x44F6C000, 0x44F71000, 0x44F6C000} 的消费方代码没有定位，运行时是否按它给追加单元可执行权限未验证。
- 启动拷贝目的地址来自运行时才填充的表（RAM 0xA0497D030），10 MiB 上限是从重映射长度与第二块缓冲区偏移推出的，没有从目的表直接读到。
- 合成镜像没有在 z8-qemu 或真机上运行，本报告的结论都来自静态字节与反汇编。

## 13. 跨模块依赖

- card-wav 单元的可执行性依赖它自己改写的内存权限记录（RAM 0xA02AAB050 与 0xA02AAB120），该记录的语义属于原厂内存管理，建议 A 组或 C 组在运行时验证。
- cwburst 与 liveguard 改写 card-wav 单元内的指令，card-wav 上游换版后这些位点由 derive_cwburst 与 derive_liveguard 的形态核对保护。
- chain 改写 spaf core 与 card-wav 单元的数据，spaf 或 card-wav 换版后由 derive_chain 与 _migrate_cardwav_ids 的固定命中清单保护。
- nraw 与 spaf_defaults 依赖 spaf AF blob 内的指令与字面量形态。
- identity 依赖 fenestra 的 Build ID 公式与全部先序写入；release.verify 与 slow 测试承担了 compose() 缺少的终检。
- 窗口上界问题（AUDIT-B-02）涉及 FENESTRA 内嵌 NFP 的状态区声明，需要 C 组确认 NFP 在 r32 里的全部运行时状态区。

## 14. 证据文件清单

| 文件 | 内容 |
|---|---|
| audit-evidence/01b_diff_summary.b.log、20_coverage_applied_only.b.log | 五类字节计数、双写者字节、两种口径的覆盖比对 |
| audit-evidence/03_coverage.b.log | applied 加 idempotent 的覆盖比对、被后写者覆盖的写入 |
| audit-evidence/11_copyend_consts.b.log | 拷贝终点解码与常量搜索（(c) 段 Build ID 与模块 3、4 两行是脚本 bug 的错误值，以 11b 为准） |
| audit-evidence/11b_buildid_modules.b.log | Build ID 复算、其余四个模块的常量搜索、包级长度字段 |
| audit-evidence/07_envelope.b.log | 升级包逐项比较 |
| audit-evidence/08_appended.b.log、08b_classtable.b.log | 单元与 adapter.bin 的差异、钩字目标、分类表引用 |
| audit-evidence/10_whitelist.b.log、18_mutant_coverage.b.log、order-mutants.b.json、19_order_mutants.b.log | 白名单重算、覆盖检查变异、顺序变异 |
| audit-evidence/17_pytest_nonslow.b.log | tests/test_rules.py、test_compose.py、test_relocate.py、test_writeset.py 的非 slow 用例 33 个通过 |
