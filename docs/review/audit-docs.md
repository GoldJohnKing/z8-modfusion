# 文档、代码注释与用户界面文案审计报告（H 组）

目标提交 SHA：bb910332ce3c1de07455ee95c7489e95f5c188aa（基准 0e6bec1d602964cb2bbe11b15273f7b5775fd5b4）
审计时间：2026-12-15（工作延续到 2026-12-16 凌晨）
审计组：H 组（文档、代码注释和用户界面文案，技术文档审查角色）
审计范围：README.md、BASELINE.md、docs/ 全部被跟踪文件（analysis 17 份、review 历史评审 9 份、superpowers/plans 17 份、superpowers/specs 13 份、release-user-guide.md、release-assets.md、manual-verification.md、plan-device-stages.md、feature-catalog.md）、src/z8aio/ 与 src/z8aio_gui/ 的模块说明、docstring 和注释、GUI 用户可见文字。
事实来源：release-manifest.json、model-combinations.json、BASELINE.md 冻结表、build/aio/report.json、build/base-r32/main.main、build/inputs/stock_main.bi、z8-qemu/.local/firmware/MAIN_vanilla31.bi（r31 底座，哈希 34ab1a4d…）、磁盘上的发布输入文件、git 提交历史，以及 A1、A2、B、C、D、E、F 组已核对的证据表和报告。项目自己的注释、设计文档和历史评审只作线索。

## 1. 结论和统计

1. 文档里的事实陈述大部分与事实来源一致。脚本抽取并逐项比对了 8261 条陈述（哈希、Build ID、地址、文件偏移、字节数、提交 SHA，加上 113 条人工语义核对）：一致 6097 条，部分核对 1061 条，无法核对 1062 条，过时 4 条，不一致 37 条。全表在 docs/review/audit-evidence/doc-facts.h.tsv。
2. 不一致的 37 条集中在两类。第一类是版本归属：真机刷写方案和人工核验清单整份停在上一冻结 0x81EF5A99，README 英文摘要把两类自动模式模型写进了 0x35236C7C 的真机验证范围。第二类是文档没有跟上代码：命令行套件的版本号、模块清单和目录树还是旧的，BASELINE.md 开头和三处源码注释还写着旧值。
3. 项目自己的文档核验报告（docs/review/2026-12-15-fenestra-z8-V71.7-r32-docs-verification.md 第 8.4 节）在提交 6b58867 列出 24 条问题。6b58867 之后到目标提交只有 3 个提交改动文档，都是追加记录，24 条一条都没有处理。本组逐条复核了全部 24 条，目标提交上原样存在。
4. 用户文档（README、用户指南、功能清单、GUI 帮助）里有 31 处内部技术细节和实现过程描述，另有 15 张模型说明卡片全部使用评测术语。这些内容用户不需要，部分还会误导。
5. 用户文档没有写全已知限制：从旧版本升级时全关的单点主体侦测会被重新全开（AUDIT-A-01）、异步 HDF 会在拍照后改写卡上的 JPG（AUDIT-C-02）、S&Q 快动作下编码错误不上报（AUDIT-C-03）、生成中关窗后台仍会写文件（AUDIT-F-01）、Live Photo 期间听到的是原厂快门音（AUDIT-A-15）。
6. 「Nikon Z8 允许任意升级和回退，不受版本号影响」在 4 份文档里写成事实，仓库里没有任何一次降级刷写的真机记录。

问题数量：P0 0 条，P1 0 条，P2 5 条，P3 10 条，P4 3 条，合计 18 条（AUDIT-H-01 到 AUDIT-H-18）。

## 2. 事实核对

### 2.1 核对方法

- 抽取脚本 build/audit-exp-h/01_pools.py 建立事实来源池：manifest 与组合表里的全部哈希、Build ID 和大小（3968 个哈希、1953 个 Build ID、92 个字节数），BASELINE.md 冻结表的历史值，E 组 build-id-table.e.tsv，本组亲自计算的 60 多个磁盘文件哈希（build/aio、build/base-r32、build/gui-data、build/inputs/lut、build/inputs/fonts、build/ffmpeg-slim/win64、refs/expeed7-models 的 15 个模型、原厂包、msyh.ttc、qemu 二进制），源码里的 64 位哈希常量，主仓库和 10 个子模块的全部提交前缀，登记表、合成报告、规则表和各组审计报告里的 7483 个地址。
- 02_extract.py 从 61 份文档和 44 个源码文件的注释、docstring 里抽取陈述，05_refine.py 做二次核对：8 位十六进制的字节值到三份镜像（原厂、r32 底座、r31 底座）和合成 MAIN 的同行地址处比对，diff[0x..0x..) 的文件偏移与同行虚拟地址比对，未登记的地址在合成 MAIN 和原厂 MAIN 里找分支和字面量引用。
- 20_make_table.py 归并结果并追加 95 条人工语义核对（版本归属、文件名、GUI 版本、套件版本、目录树、上游功能数字等）。

### 2.2 跨文档关键值对照

| 项目 | README | 用户指南 | 功能清单 | release-assets | BASELINE | manual-verification | plan-device-stages | 事实来源 | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| 当前 Build ID | 0xF9CAEA98 | 0xF9CAEA98 | 0xF9CAEA98 | 0xF9CAEA98 | 第 72 行 0xF9CAEA98，第 11 行 0x81EF5A99 | 0x81EF5A99（第 5、299 行） | 0x81EF5A99（第 3、23、180 行） | manifest 0xF9CAEA98 | 三份文件的「当前」仍是旧值 |
| 当前升级包 SHA-256 | 1abff5b6 | 1abff5b6… | 无 | 1abff5b6… | 1abff5b6… | 71d5a6f1… | 71d5a6f1… | 本组 sha256sum 1abff5b6… | 同上 |
| 固件身份与显示版本 | 05.01.p1 / 05.01 | 同 | 同 | 同 | 同 | 同 | 同 | identity.py、report.json | 一致 |
| 底座版本 | V71.7-r32 | V71.7-r32 | V71.7-r32，提交 c027a6b | V71.7-r32 | V71.7-r32，提交 c027a6b6 | V71.7-r32 | V71.7-r32 | base.py、git submodule status | 一致 |
| 补丁文件名与哈希 | 未写文件哈希 | Z_8_AIO_0501p1.patch f17853cd… 1,951,745 | 无 | 同 | 同 | f17853cd… 1,951,745 | 无 | 本组 sha256sum | 一致 |
| 组合表 | model-combinations.json 1920 | 647,495 字节 69f42cb3… | 无 | 同 | 同 | pcnnp-combinations.json 37,389 字节 ab53e295… | 无 | model-combinations.json 647,495 字节 | manual-verification 列的是已不存在的文件 |
| 原厂包 | 未写哈希 | d67413c2… 99,051,117 | 无 | 同 | 同 | 无 | 同 | 本组 sha256sum | 一致 |
| 升级包长度 | 多 48,568 字节 | 99,099,685 | 无 | 99,099,685 | 99,099,685 | 99,099,685 | 99,099,685 | manifest | 一致 |
| GUI 程序文件名 | z8-modfusion-gui-v1.1.0-win64.exe | 同 | 无 | 同 | GUI v1.1.0 | v1.1.0 | v1.1.0 | APP_VERSION v1.1.0 | 一致，但本版 exe 未构建 |
| 命令行套件名 | 未写 | z8-modfusion-kit-v1.1.0.zip | 无 | z8-modfusion-kit-v1.1.0.zip | 套件 1.2.0 | 无 | build/z8-modfusion-kit-v1.1.0（12-14 记录） | release.py TOOL_VERSION 1.2.0 | 不一致 |
| 最近真机验证的 Build ID | 0x35236C7C | 0x35236C7C | 0x35236C7C | 0x35236C7C | 第 155、159 行 0x35236C7C，第 144 行标题 0x97FB20DB | 0x35236C7C | 0x35236C7C | E 组表有该产物 | BASELINE 标题与正文不对应 |
| 当前版本验证状态 | 未做 z8-qemu 冒烟与真机验证 | 同 | 同 | 同 | 第 85 行同 | 第六节把 0x81EF5A99 的冒烟结果写成「本版」 | 同 | manifest device_verified=false | manual-verification 与 README 矛盾 |

### 2.3 不一致清单（37 条，按类别归并）

| 类别 | 位置 | 陈述 | 正确值 | 依据 |
|---|---|---|---|---|
| 旧冻结写成当前 | docs/plan-device-stages.md 第 3、23、180 行 | 待刷整合包 Build ID 0x81EF5A99，SHA-256 71d5a6f1… | 0xF9CAEA98，1abff5b6… | manifest |
| 旧冻结写成当前 | docs/manual-verification.md 第 5、215 行 | 当前冻结的 Build ID 是 0x81EF5A99；第六节「本版自动化结果」 | 0xF9CAEA98；第六节是上一冻结的结果 | manifest、README 第 7 行 |
| 旧冻结写成当前 | docs/manual-verification.md 第 317 行 | 组合表 pcnnp-combinations.json 37,389 字节 ab53e295… | model-combinations.json 647,495 字节 69f42cb3… | 仓库文件、manifest |
| 旧冻结写成当前 | BASELINE.md 第 11 行 | 新冻结的默认推荐组合 Build ID 是 0x81EF5A99 | 0xF9CAEA98 | manifest、同文件第 72 行 |
| 真机验证范围 | README.md 第 118 行（英文摘要） | 0x35236C7C 的真机验证包含两类自动模式模型 | 该版本 qdata_ani:stock、qdata_veh:stock | E 组 build-id-table.e.tsv |
| 真机验证范围（潜在） | src/z8aio/release.py 第 2137 到 2138 行 | device_verified 为 true 时套件说明写两类自动模式模型也完成真机验证 | D4 阶段没有自动模式模型核对项 | plan-device-stages.md 第 80 到 88 行 |
| 版本识别 | README.md 第 29 行、docs/release-user-guide.md 第 18 行 | 71d5a6f1… 是「纯 r32 底座构建」 | 0x81EF5A99 含四个叠加层和五类模型；纯 r32 底座是 05.01.p0 回退包 | BASELINE.md 第 93 行、plan-device-stages.md 第 29 行 |
| 版本识别 | README.md 第 35 行、用户指南第 117 行 | 诊断页显示 C 4.17 Pure EL1 +USB 是本版 | 两个 r32 版本都显示 C 4.17，相机上分不出 | 上游固定文字；0x81EF5A99 也是 r32 底座 |
| 可下载性 | README.md 第 29 行 | 从 Releases 下载 z8-modfusion-gui-v1.1.0-win64.exe 得到本版 | 截止点没有内嵌本版补丁的 exe | release-assets.md 第 22 行、manual-verification.md 第 179 行 |
| 套件版本 | docs/release-assets.md 第 9、23、186 到 202 行，用户指南第 200、208 行 | z8-modfusion-kit-v1.1.0.zip | 工具版本 1.2.0 | release.py 第 40 行、BASELINE.md 第 89 行 |
| 套件内容 | 用户指南第 207 到 217 行，release-assets.md 第 37 行 | 套件只有 4 个模块，目录树没有模型文件和组合表 | 8 个模块、15 个模型、model-combinations.json、LICENSE、docs/ | release.py 第 2108 到 2117 行，audit-build.md 第 6 节 |
| 鸟类默认模型 | 用户指南第 152 行，plan-device-stages.md 第 84 行 | 鸟类采用阈值校准版本 PCNNP744_V3_CAL | PCNNP744_V4 | manifest 默认组合 744:v4（AUDIT-D-06） |
| 权重位置 | BASELINE.md 第 22 行 | 权重字节随预编译补丁携带 | 补丁不含 7 类模型，权重是独立文件 | manifest patch.role |
| 跳板数量 | BASELINE.md 第 89 行，compose.py 第 33、426 行，audit/ramalias.py 第 11 行 | 四个跳板 | 五个跳板区段 0x40A35000、0x40A36000、0x40A37000、0x40A38000、0x40A38200 | r32 设计第 376 行，audit-memory-map.md 第 8 节，assert_shim_window 循环 |
| 直通桩 | src/z8aio/menus.py 第 7 到 9 行 | 32 个钩子均为直通桩 | 纯跳板 12 个；19 个字体桩和 1 个行度量桩是替代实现，菜单页桩是原厂函数拷贝加空指针检查 | audit-hooks-partA2.md 8.1 节 |
| 身份写入 | src/z8aio/identity.py 第 23 到 24 行 | 上游 spaf 与 card-wav 的身份全部跳过 | card-wav 的 3 个身份字节判为幂等并执行了写入 | AUDIT-B-04(a) |
| 界面显示 | src/z8aio_gui/resources.py 第 88 到 90 行 | 主窗口和帮助窗口共用真机验证状态这一句 | 全仓没有调用 device_verified_status | AUDIT-F-04 |
| 模型卡片取向 | src/z8aio_gui/model_catalog.py 第 294 到 295 行 | QDATA_ANI_CAL 改善无目标画面误报 | 同卡片第 297 行：纯净帧 95.8%，V1 为 97.0%，误报比 V1 多 | 上游 README 表（文档核验报告 D1-04） |
| 底座 NFP 版本 | docs/analysis/nfp-parity-r32.md 第 7 行 | 底座内嵌的就是 NFP v0.5.1，不是另一个版本 | 底座先铺 rc.2 四组补丁再覆盖 v0.5.1，两代共存 | AUDIT-C-10 |
| diff 范围 | docs/analysis/conflicts-r17.md 第 196 行、r31 第 195 行、r32 第 195 行 | 0x40f3e780 的 diff 范围从 0xdde75c 起 | 0x40f3e780 减 0x40160000 等于 0xdde780，相差 0x24 | 本组计算 |
| 耗时 | docs/release-assets.md 第 174 行 | 生成预编译补丁本机约 40 秒 | 脚本现在还算 1920 种组合，本审计实测 5 分 47 秒 | audit-verification.md 第 2 节 |
| SAFE.FLAG | docs/manual-verification.md 第 19 行 | 放置非空文件 SAFE.FLAG | 上游只判断文件存在，空文件也生效 | ext_cfg.c 第 1178 行 file_exists_raw |
| 命令行行为 | 用户指南第 245、267 行 | 自定义组合可查组合表；退出码 1 表示写盘失败 | 命令行只生成默认组合；报告写不出时返回 2 | AUDIT-E-09 |

### 2.4 无法核对的 1062 条分几类

- 层中间值（约 230 条）：conflicts-r17/r31/r32.md 的明细表里 spaf 层换窗前坐标（0x401A0000 一带）的字节值和被跳过的写入，最终镜像里不存在。
- 历史产物（约 90 条）：Windows EXE 历史构建的哈希（gui-exe-build.md）、04.06.p1 补丁 46bf5add…、0x1F84ADA1 的 43c2385d…、2d596688…、6c090afc…、r31 时期合并补丁 53cd67e5…、r17 底座升级包 e9f84e16…、探针镜像 1ba35278…、模板卡哈希 30fee271…。工作区没有这些文件。
- RAM 地址（58 条）：运行时才填充，本组没有做运行时核对。
- 常量与区间终点（约 370 条）：diff 范围终点、DS 编号、常量低位，不是虚拟地址。
- 数据表地址（部分核对 1061 条的大多数）：地址在镜像内非零，但没有分支或字面量指向它，多为原厂数据表项。地址本身存在，文档对它的用途描述本组没有逐条逆向。
- 其它：模板卡里 WarmFilm.cube 19,768 B 与 test_shutter.wav 48,044 B（本组没有解析 exFAT 镜像）、色彩图鉴「905 款 LUT」与滤镜槽管理「39 套预设」（在线工具和内嵌网页，本组没有核对）。

## 3. 技术文档与注释

### 3.1 源码模块说明与 docstring 抽查（32 处）

| 位置 | 陈述 | 核对结果 | 依据 |
|---|---|---|---|
| chain.py 第 1 到 16 行 | 原厂字 d2958909；r32 底座挂 b 0x401EC618；落空 0x401FDD80 回 0x4032E134；命中区间 0x1F40 到 0x1F4A、0x1F50 到 0x1F6F；card-wav id 迁到 [0xFAE,0xFC3)，差 0x35A | 一致 | 本组读原厂与底座 0x4032E130 的字；A1 4.5 节 |
| cwburst.py 第 8 到 18 行 | 三个包装 0x40E312D8、0x40E31494、0x40E314D0，返回 0x40E31308、0x40E314A8、0x40E31514；分派器 0x40F9CE60 用掩码 0x2222040 | 一致 | 本组 xref：bl 0x40E3133C 位于 0x40E31304、0x40E314A4、0x40E31510；A1 4.2 节 |
| cwburst.py 第 33 到 37 行 | 帧级 stop 0x40F9D00C 由 0x40F801F4 调用；0x40F9D06C 只被两个收尾函数调用 | 一致 | 本组 xref：0x40f801f4、0x40f74710、0x40f782ac |
| cwburst.py 第 26 到 29 行 | 两处 cmp 换跳板即完成 B 到 E 的修复 | 部分核对：预算路径仍只认 kind 0 | AUDIT-A-03 |
| liveguard.py 第 7 到 16 行 | 分派钩 0x40E30E3C；wanted() 0x4019FB10 的 7 项条件；照片模式标志 0xA03BD062C | 一致 | A1 4.3 节逐项相同 |
| liveguard.py 第 18 到 26 行 | 返回 0 出口 0x44F6C654；补丁点 0x44F6C330；Live 期间听到原厂音色 | 一致 | A1 4.3 节；AUDIT-A-15 指用户文档没写这一点 |
| liveguard.py 第 4 行 | 源码路径 research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/work/src-fix37/audio/live_shutter_z8.c | 未核对路径存在性 | A1 引用同一文件名 |
| nraw.py 第 6 到 20 行 | 底座在 0x40F3E78C 挂 b 0x40951510；映射 {0:0,1:1,2:1,3:0}；等价点 0x40F3D814；出口 0x40F4101C；批量路径 0x40F38EA8 在块外 | 一致 | A1 4.4 节、A2 9a 节 |
| nraw.py 第 16 行与第 39 行 | 「0x40951510..+0x24」与「+0x28」 | 记法不一：10 条指令是 0x28 字节 | 本组 |
| spaf_defaults.py 第 5 到 8 行 | 掩码在 DS 组 0x0A 条目 0 银行 1 存储 [0xA03D49D04, 0xA03D49D24)，+4 照片 0x5FF，+8 视频 0x6F1 | 一致 | A1 4.1 节、A2 7.1 节（条目 491） |
| spaf_defaults.py 第 15 到 17 行 | 三处钩位与基址装载地址 0x40F411E4、0x40F413AC、0x40F41464 | 一致 | A1 4.1 节 |
| spaf_defaults.py 第 22 到 23 行 | 用户手动全关的状态不会被重新打开 | 部分核对：只对已带 ZAF2 标记的版本成立 | AUDIT-A-01 |
| identity.py 第 6 到 20 行 | Build ID 公式；r32 底座重算 0xB5D0BEF5；五处地址；CRC16 邻域 0x410129D0 守恒 | 一致；漏记第三处版本串 0x44E8CB6F | A1 4.6 节；本组读 0x410129D0 三份镜像都是 d2ffff17；AUDIT-A-07 |
| identity.py 第 23 到 24 行 | 对账表 R4：上游身份全部跳过 | 不一致 | AUDIT-B-04(a) |
| extbank.py 第 5 到 9 行 | 条目 0x0200054B 是条目表第 197 条，位于 0x4400B838，存储 0xA03D481C8；序列化表 0x44DC2E68 起 218 条 | 一致 | A2 7.1 节；本组读原厂 0x44DC2E68、0x44DC3150、0x44DC3160 三条 16 字节记录 |
| extbank.py 第 26 到 35 行 | 保存桩 arena+0x3E0；acquire 0x41014524 换成 mov x0, xzr | 一致 | A2 7.3 节；report.json 0x40a33424 |
| menus.py 第 4 到 5 行、第 10 到 11 行 | 0x403DB694 起 64 字节与 0x403AF53C 起保持原厂字节；29 处原厂、3 处底座钩子 | 一致 | A2 8.3 节、9b 节 |
| menus.py 第 7 到 9 行 | 32 个均为直通桩 | 不一致 | A2 8.1 节 |
| pcnnp.py 第 10 到 11 行 | 9 个模型各 64 字节 Z8M1 头加等长 body；登记表 0x4B1E330 与 0x4B1E258 不动 | 一致 | PCNNP700.BIN 1301036 字节等于 64 加 1300972；原厂记录头是 PCNNP |
| base.py 第 24 到 26 行 | 底座 MAIN 4fea9a02…、包 a14cd17b…、Build ID 0xB5D0BEF5 | 一致 | audit-verification.md 第 2 节 |
| fixtures.py 第 30 到 32 行 | 模块表 off 0x8E0D4，MAIN 载荷起于 off 加 0x20 | 一致 | 本组：Z_8_0311.dec 在 0x8E0F4 起的 81807709 字节等于 stock_main.bi |
| smoke.py 第 50 行 | 控制块 0xA1171B090，112 字节 | 一致 | 上游 z8_nf_shared.h 第 10、115 行 |
| audit/ramalias.py 第 26 到 28 行 | 初始化数据段文件偏移 0x4B13000 到 0x4DC0000，RAM 0xA02808000 | 一致 | audit-memory-map.md 第 3 节 |
| audit/ramalias.py 第 11 行、compose.py 第 33、426 行 | 四个跳板 | 不一致：五个 | 见 2.3 节 |
| audit/pointers.py 第 23 到 27 行 | RAM 域 0xA00000000 到 0xA40000000 | 一致 | B 组 RAM 别名 0xA0F80000 一带、card-wav 状态 0xA04B89000 都在域内 |
| audit/pointers.py 第 199 行 | 0x44DC3150 起对 0xA03D49CE4、D04、D24 各记 0x20 | 一致 | 本组读原厂两条记录 |
| audit/stringids.py 第 23 到 30 行 | r17 0x401CDxxx 判定地址、序号 75 规则 | 部分核对：地址在 r17 架构里，当前镜像里该位置是别的代码 | r17 底座不在工作区 |
| audit/report.py 第 19 行 | 交叉分析报告写到 conflicts-r32.md | 一致 | 文件存在 |
| rules.py 第 24 到 30 行 | 身份六处（R4 白名单）：版本指令族 12 字节、运行时身份 9 字节、尾身份 9 字节 | 一致 | A1 4.6 节 |
| release.py 第 40 行 | TOOL_VERSION 1.2.0 | 一致 | 与 BASELINE 第 89 行一致，与两份发布文档不一致 |
| release.py 第 2134 到 2139 行 | device_verified 为 true 时的套件说明 | 不一致（潜在） | 见 2.3 节 |
| models.py 第 1 到 4 行 | 「主体模型统一注册表：5 类 PCNNP 与 2 类 QData」；默认选择键 | 一致；用词与界面「对焦优化模型」不同 | 文档核验报告 D3-02 |
| envelope.py 第 5 到 8、30 行 | CRC16 大端 2 字节；模块名 eg2070_0501p1.bi；99,051,117 加追加量 | 一致 | E 组表 EG 名；manifest |
| qdata.py 第 1 到 9 行 | 两个偏移 0x1CAF7E0、0x1BB0E30 没有依据出处 | 无法核对 | AUDIT-D-09 |

### 3.2 分析文档抽查（docs/analysis 实际有 17 份，每份至少 5 条）

| 文档 | 核对的陈述与结果 |
|---|---|
| 3137-touchpoints.md | 迁移目标 0xFAD 一致（stringids.py、A2 第 10 节）；18 处触点一致（A2 2.3 节）；NFP 区间 [0xC41,0xCB2) 一致（A1 4.5 节）；r17 判定地址 0x401CDxxx 无法核对；第 4 行「当前 V71.7-r31 底座」过时 |
| cardwav-burst.md | 三个包装与返回地址一致（本组 xref）；0x40F801F4 调用 0x40F9D00C 一致；0x40F9D06C 的两个调用者一致；8 条写入一致（B 组第 7 节）；掩码 0x2222040 在 0x40F9CEAC 一致；两张 RAM 表的取值无法核对（A1 也没有重跑 QEMU） |
| chain-0x4032e130.md | 原厂字 d2958909 与第二指令 d299ab88 一致（本组读原厂）；r32 处理器 0x401EC618 与落空 0x401FDD80 一致（A1）；第 3 行写 r32、第 5 行写「当前 r31 的 0x401EC470」，互相矛盾；0x401FF134（r17 处理器）无法核对；id 迁移差 0x35A 一致 |
| conflicts-r17.md | 原厂 0x4032E130 字 d2958909 一致；0x4032E134 字一致；本方新值 f2fb3015 等于合成 MAIN 的链字；他方 spaf 值是换窗前坐标，无法核对；第 196 行 diff 范围起点与虚拟地址相差 0x24，不一致；交点对数 246747 无法核对 |
| conflicts-r31.md | 本组读 r31 底座（MAIN_vanilla31.bi）0x4032E130 的字是 d0f8fa17，与 r31 文档的处理器 0x401EC470 对应；原厂字一致；第 195 行 diff 范围不一致；其余同 r17 一份 |
| conflicts-r32.md | 底座字 3af9fa17、合成字 f2fb3015 一致（本组读镜像，A1 同）；明细表 57 条字节值与镜像一致；交点对数 9、9、10、246746、1636、11 无法核对（本组没有重跑 report.py）；第 195 行 diff 范围不一致；明细表里 spaf 的地址仍是换窗前的 0x401A0000 一带，文档没有说明 |
| extbank-persistence.md | 条目 197 与 1555 的字段一致（A2 7.1 节）；序列化表起点一致；保存桩 0x40A333E0 一致；0x410E959C、0x410DD84C、0x41013A14 在镜像里有分支引用；0x97FB20DB 的产物无法核对（E 组也没有） |
| freeze-r17.md | 04.06.p0 的 MAIN、包、Build ID 0xBD0FEC37 一致（E 组表）；终审修订版 f4db37c6…、aeaca267…、0xB1BB1860 一致；liveguard 36 字节、nraw 40 字节、chain 32 字节与 report.json 一致；拷贝终点 0x40C00000 一致（B 组） |
| gui-exe-build.md | 生成哈希 e58a94fc… 一致（BASELINE 第 117 行）；「本次构建」的 Build ID 0x3F36A3C0 过时；exe 哈希与大小无法核对；0x1F84ADA1 的包哈希 2d596688… 无法核对；白名单 43 与 44 个文件的变化与 release-assets.md 一致 |
| hif-filmsim-and-auto-review.md | 分析对象 r17 底座 9be010ef… 与 05.00.p1 9df464f8… 一致（E 组表、BASELINE 第 165 行）；上游 ee81d18 是 r31 一致；文中地址多数已登记；README 把它当作「r31 底座上」结论的出处，但分析对象是 r17，归属不准 |
| lut-page-frame.md | 被测 r17 底座 9be010ef… 一致；原厂 2b43a31c… 一致；0x5D6 页是照片菜单第 47 行，与 manual-verification 一致；0x40981000、0x40990000 已登记；文件偏移 0x4BDF810 无法核对 |
| menus-r17.md | 33 个钩子加 39 个 span 加 26 条补丁与 A2 2.1 节一致；5,564 B、4,224 B、41,680 B 与 report.json 一致；0x4032E130、0x40F3E78C 等地址已登记；第 3 行「当前 V71.7-r31 底座」过时 |
| nfp-parity-r17.md | 1323、1312、11、0、275 与 r31、r32 两份及 manual-verification 一致；25fefa1 一致；「底座内嵌的就是 v0.5.1」对 r17 无法核对 |
| nfp-parity-r31.md | 数字一致；25fefa1 一致；「不是另一个版本」未验证 |
| nfp-parity-r32.md | 数字一致；25fefa1 一致；「不是另一个版本」与 AUDIT-C-10 不一致 |
| pcnnp-r17.md | 原厂 2b43a31c… 一致；700 记录 VA 0x42030000 等于 0x1ED0000 加 0x40160000，一致；登记表 0x4B1E258 与 0x4B1E330 与 pcnnp.py 一致；差异字节数 790811、768759 与 report.json 一致（744 的 1140394 是 V3_CAL 的值，当前 V4 是 1140663）；04.06.p1 的 MAIN、包、Build ID 一致；上游钉版 a42d1848 已被 ba7270a6 取代 |
| smoke-r17.md | 81,856,277 B 一致；f4db37c6… 一致；六级链位点与 A1 一致；模板卡哈希 30fee271… 与 29,337,088 B 无法核对 |

### 3.3 设计文档和实施计划与最终实现的差异

| 位置 | 计划或设计的写法 | 实际实现 |
|---|---|---|
| BASELINE.md 第 89 行、r32 整合设计的断言说明 | 四个跳板落在换窗窗口内 | 五个跳板区段，cwburst 的三段在 2026-12-14 已加入 |
| docs/superpowers/plans/2026-12-15-auto-mode-model-support.md 第 7 项 | 更新 README、功能清单、发布说明、用户指南和旧设计文档 | plan-device-stages.md 与 manual-verification.md 不在列表里，也没有更新（文档核验报告 8.5 节已指出） |
| 同上第 7 项 | 更新用户指南 | 用户指南第 152 行鸟类版本、第 207 到 217 行目录树没有更新 |
| 2026-12-14-custom-pcnnp-models-design.md 第 5 行、第 98 到 101 行 | 更正说明只交代图片描述失效；列表第 1、2 项仍是 9 个模型、pcnnp-combinations.json、120 组合 | 现在是 15 个模型、model-combinations.json、1920 组合（文档核验报告 D4-01） |
| 2026-12-12-gui-help-redesign-design.md 第 120 行 | 分组「主体识别模型优化」共 5 项 | 现在是「对焦优化模型」7 项（文档核验报告 D3-06） |
| release.py build_kit docstring（第 2195 到 2202 行）、scripts/release_firmware.py 第 4 到 5 行 | 套件布局是 scripts 加 src/z8aio 子集加 refs/z8-card-wav 加 manifest | 还复制 model-combinations.json、15 个模型、LICENSE、docs/release-user-guide.md（文档核验报告 D3-04、D3-07） |
| scripts/build_release_patch.py 第 135 行 --jobs 的 help | 没有写只在 Linux 并行 | 第 219 行条件是 jobs 大于 1 且平台以 linux 开头（文档核验报告 D3-01） |
| compose.py 第 274 行注释 | 只算 pcnnp 层 6.68 MB 的写入 | 模型层还包括 qdata 的 2,126,112 字节（文档核验报告 D3-03） |
| docs/analysis/gui-exe-build.md 第 47 行 | 15 个模型与仓库源文件逐字节相同（暂存阶段） | 暂存阶段只比对 MODEL_EXPECTED 表，不读子模块（文档核验报告 D2-08） |

## 4. 验证状态问题

### 4.1 当前版本的验证表述

| 文档 | 表述 | 结论 |
|---|---|---|
| README.md 第 7、29、65、66 行；用户指南第 5、121、163 行；功能清单第 7 行；release-assets.md 第 14、158 行；BASELINE.md 第 85 行 | 本版没有做 z8-qemu 冒烟与真机验证，device_verified 为 false | 与 manifest 一致，表述如实 |
| docs/manual-verification.md 第 5、215、299 行 | 「当前冻结的 Build ID 是 0x81EF5A99」「本版自动化结果」「本版的自动化工作已经完成」 | 把上一冻结的冒烟结果写成「本版」，与 README 矛盾 |
| docs/plan-device-stages.md 第 3、23、174 到 180 行 | 待刷整合包与记录表都是 0x81EF5A99 | 按第 0 步第 3 条核对哈希会通过，随后刷入的是没有自动模式模型的版本 |
| README.md 第 118 行 | 0x35236C7C 的真机验证包含两类自动模式模型 | 与 E 组表相反 |
| README.md 第 7 行 | 0x35236C7C 覆盖五类主体识别模型 | 该版本鸟类模型是 744:v3_cal；本版默认的 744:v4 在截止点前没有真机记录 |
| BASELINE.md 第 144 到 159 行 | 标题「0x97FB20DB，已真机验证」 | 正文记录的是 0x1F84ADA1 与 0x35236C7C，正文还写「本版在 0x97FB20DB 之上合入」；E 组没有找到 0x97FB20DB 的产物 |
| release.py 第 2137 到 2138 行 | device_verified 为 true 时写「两类自动模式对象分类模型的检测效果也完成了真机验证」 | D4 阶段没有自动模式模型核对项；字段改 true 后套件说明会超出实际验证范围 |
| feature-catalog.md 第 87 行、README.md 第 50 行 | 默认全开已在真机验证 | 只对 r31 底座的 0x35236C7C 成立，表述没有写明版本 |

### 4.2 没有证据支撑的表述

- 「Nikon Z8 允许任意升级和回退，不受版本号影响」出现在 README.md 第 37 行、用户指南第 119 行与第 174 行、plan-device-stages.md 第 35 行。仓库里的真机记录（D1 到 D7、2026-12-13 与 2026-12-14）都是从 05.00.p1 或 04.06.p1 升级到 05.01.p1，没有一次降级刷写。同一批文档又写「从本版回退的四条路径都还没有在真机上测试过」（README 第 66 行、用户指南第 181 行）。前一句应改为「按 Nikon Z8 的一般行为可以刷回旧版本，本项目没有在真机上测试过降级」。
- manual-verification.md 第 274 到 277 行的测试数字（398 通过、491 通过、490 通过 1 失败）是 0x81EF5A99 时期的记录，与目标提交不可比。本审计在目标提交的结果是 747 通过、1 跳过（audit-verification.md 第 14 节）。数字本身没有错，但第 276 行引用的提交 d6b15cf 不在任何分支的历史里（git log --all 找不到，git cat-file 能找到对象）。
- release-assets.md 第 174 行「本机约 40 秒」是 2026-12-11 的数字，脚本现在还算 1920 种组合。

### 4.3 历史评审报告里停在旧版本或被推翻的结论

| 报告 | 结论 | 现状 |
|---|---|---|
| 2026-12-10-third-party-adjudication.md 第 556 行 | NFP 用的间隙是 0xA03D5C029 和 0xA03D5C02B | 同报告第 361 行已更正上游文档的掩码地址说法；AUDIT-A-08 再次确认上游文档不正确 |
| 2026-12-12-comprehensive-review.md | 五个模型与上游 a42d184 逐字节一致；GUI 帮助页遗漏署名与未上机声明 | 子模块已固定到 ba7270a6（9 个 PCNNP 加 6 个 QData） |
| 2026-12-13 三份 r31 评审 | 状态 B，有条件通过；处理器 0x401EC470、落空 0x401FDE38 等 r31 地址 | 底座已换 r32（0x401EC618、0x401FDD80），结论只对 r31 有效 |
| 2026-12-15-fenestra-z8-V71.7-r32-docs-verification.md 第 1 到 7 节 | 对 8b46831 到 da4f206 的核验，「冻结值一致」 | 被测对象是 0x81EF5A99；第 8 节对 6b58867 的 24 条发现到目标提交一条未修 |

## 5. 用户文档问题

### 5.1 不该出现的内部技术细节（31 处）

| 位置 | 原文片段 | 问题 | 建议 |
|---|---|---|---|
| README.md 第 41 行 | 配套工具页的最大高度与固件生成页选中固件并展开「自定义对焦优化模型」区域时一致 | 界面布局的实现细节 | 删除 |
| README.md 第 50 行、用户指南第 147 行 | 在设置块初始全零时默认关闭 | 内部存储状态 | 改为「首次刷机或恢复出厂设置后」 |
| README.md 第 92 行（文档导航） | 开关跨重启回 OFF 的根因（spaf 层劫持 DS 条目表字段） | Hook 机制 | 改为「开关关机后回 OFF 的原因与修复」 |
| README.md 第 93 行（文档导航） | 连拍 kind 集合与尾段释放点的独立验证 | 内部术语 | 改为「连拍时自定义快门声不播放的原因与修复」 |
| README.md 第 95 行（文档导航） | XM6 工具链调研 | 内部工具链 | 改为「HIF 照片效果的分析」 |
| feature-catalog.md 第 11 行 | 页面 0x5D5 | 内存页编号 | 删除编号 |
| feature-catalog.md 第 19 行 | H.264 和 H.265 走一条录制管线，ProRes 和 N-RAW 走另一条 | 内部实现；用户只需知道两种编码都支持 | 改为「H.264、H.265、ProRes、N-RAW 都支持」 |
| feature-catalog.md 第 13 行 | r32 把连拍与回放期间的 HDF 改为在后台分步处理 | 内部机制，且没有写它会改写卡上文件 | 改为「连拍时 HDF 在拍照后处理，照片文件会在保存后再被改写（见已知限制）」 |
| help_window.py 第 103 到 104 行 | 所有扩展功能都直接做在固件里（上游称为 Pure EL1） | 内部架构术语 | 删除括号与这句 |
| help_window.py 第 131 到 133 行 | 连拍与回放期间的 HDF 改为在后台分步处理（上游称 HDF 异步处理） | 同功能清单第 13 行 | 同上 |
| help_window.py 第 143 到 148 行 | 实况指示要等传感器确认真实曝光后才开始转动；配对文件在后台拷贝，下次开机补上；从第 9 张起 8 个槽位永久卡死 | 内部修复描述与数据结构 | 只保留用户可见行为：「实况照片关闭时连拍 9 张以上不再卡死」 |
| help_window.py 第 404 行 | 恢复整合后 N-RAW 画质选择的快照归一化行为 | 内部术语 | 改为「N-RAW 画质选 Fine 时按 High 录制，选 Basic 时按 Normal 录制」 |
| help_window.py 第 411 行 | 由 FENESTRA 接管快门声音请求 | 内部机制 | 改为「Live Photo 拍摄时播放原厂快门音」 |
| help_window.py 第 419 行 | 存储块初始全零 | 同 README 第 50 行 | 同上 |
| help_window.py 第 474 行 | 存储卡自定义快门音与升级包处理 | 升级包处理是内部用途 | 删除「与升级包处理」 |
| help_window.py 第 374 行 | 鸟类检测权重 | 「权重」是机器学习术语 | 改为「鸟类识别模型」 |
| companion_tools.py 第 126 行、shutter_audio.py 第 134 行 | 按 z8-card-wav 要求转码；超出 z8-card-wav 的限制 | 上游项目名 | 改为「按相机要求」 |
| controller.py 第 41、42、49、55、70 行 | 提取的原厂 MAIN…、补丁 Build ID 与清单不一致、合成固件 SHA-256… | MAIN、Build ID 是内部术语，用户无法据此处理 | 改为「内置数据校验失败，请重新下载程序」 |
| shutter_audio.py 第 143 行 | 处理后的 WAV 文件超过 524,288 字节 | 内部上限 | 改为「处理后的声音文件超过相机支持的大小，请缩短片段」 |
| shutter_audio.py 第 459 行 | 多声道 WAV 交给 FFmpeg 下混为双声道 | 实现细节 | 改为「多声道文件会自动转为双声道」 |
| app.py 第 92 行、help_window.py 第 1209 行 | 请与发布页公布的 SHA-256 核对 | 发布页的 SHA256SUMS.txt 不含升级包哈希 | 改为「请与使用说明里的升级包哈希核对」 |
| model_catalog.py 第 86 到 361 行（15 张卡片） | mAP、AP、pp、Eye30、CUB Body AP、AF-ON 零框净帧、INT16 溢出回绕、950 阈值、存在性偏置、起锁 | 评测术语，普通用户读不懂；数字来自上游离线测量（AUDIT-D-05） | 每张卡片只保留三句：适合什么场景、相对原厂的变化方向、数字来自上游离线测量且本版没有真机验证 |

### 5.2 用词、操作顺序和版本识别

- 同一功能三个名字：HDF 在 README、功能清单、用户指南叫「高光柔焦 HDF」，在 manual-verification 第 96、104、186 行和 plan-device-stages 第 59 行叫「光学柔焦 HDF」，在功能清单第 13 行和帮助窗口叫「高光扩散效果」。上游叫 Optical HDF。建议统一为「高光柔焦 HDF」。
- 单点主体侦测在功能清单第 46 行叫「拍摄对象侦测引擎」，在 A2 第 10.4 节原厂菜单文本是「拍摄对象侦测」，在其它地方叫「主体侦测」或「单点主体侦测」。建议统一，并在第一次出现时写明相机菜单里的原文。
- 「对象分类模型」（界面、用户指南）与「自动模式动物模型」「QData」（功能清单、帮助窗口）指同一组模型。models.py 第 1 行又叫「主体模型」。
- 升级包哈希前缀写法不一：旧版写「e58a94fc…」，本版写「1abff5b6」不带省略号，7 处（文档核验报告 D1-08）。
- 操作顺序：用户指南第三节的 5 步与程序实际输出一致（out 目录、verification.json、空的 FENESTRA 目录、out 已存在时询问删除）。帮助窗口「刷机步骤」第 3 步只写「可在固件版本中确认升级结果」，没有说 05.01 与 r31 版本相同、要看诊断页字样或核对包哈希；也没有说升级时不要打开存储卡仓门。
- 回退说明：用户指南第七节的四档回退与 plan-device-stages 第 0 步一致。第 171 行「刷回 05.00.p1，这个版本的内容做过真机验证，与 04.06.p1 相同」与 BASELINE 第 161 到 170 行一致。第 167 行推荐刷回 0x3F36A3C0（没有做完真机复验），而最近真机验证过的 r31 版本是 0x35236C7C；文档应说明为什么推荐前者（文件名与补丁形态相同），或者两者都列。
- 免责声明与风险说明在 README「风险与免责声明」、用户指南第七节、帮助窗口「刷机步骤」各写一遍，内容一致，不算重复过度。「目前没有公开的 ZF_GRAIN.BIN 获取方法和途径」一句在 6 份文档里出现 12 次（plan-device-stages 4 次），建议只在功能清单和用户指南各写一次。

### 5.3 已知限制是否写全

| 已知限制 | README | 用户指南 | 帮助窗口 | 结论 |
|---|---|---|---|---|
| AUDIT-A-01：从没有 ZAF2 标记的旧版本升级且此前全关时，17 项会重新全开 | 第 50 行只写「保留旧版已有配置」 | 第 147 行只写「至少勾选一项的配置升级后保留」 | 第 421 到 422 行写了 | README 与用户指南缺 |
| AUDIT-C-02：异步 HDF 在原厂写完 JPG 后改写卡上文件，断电或拔卡依赖 .HBK 备份 | 第 58 行只列「HDF 异步处理」待验证 | 第 156 行同 | 第 131 到 133 行只说后台处理 | 三处都缺风险说明 |
| AUDIT-C-03：S&Q 快动作下编码错误不上报 | 无 | 无 | 无 | 缺 |
| AUDIT-A-15：Live Photo 期间听到的是原厂快门音 | 第 53 行写「不播放自定义 WAV 快门音」 | 第 150 行同 | 第 411 到 413 行同 | 三处都没写播放的是什么 |
| AUDIT-F-01：生成中关窗，后台仍会写文件 | 无 | 第 62 行只写「不要在生成期间关闭程序」 | 无 | 缺 |
| AUDIT-A-03：快门音类型 B 到 E 在预算路径（DS 0x00002126 等于 6）仍不接管 | 无 | 无 | 无 | 缺（条件罕见，P4 级） |
| 截止点之后的两个真机问题（颗粒与 HDF 对 HIF 不生效或时有时无；JPEG 连拍里 HDF 只作用于部分照片） | 第 56 行写「待真机确认」 | 第 154 行同 | 第 120 到 122 行同 | 截止点前如实；主检出 83c9ed6 已记录 |

## 6. GUI 文案问题

用户可见文字共抽取 517 条（gui-strings-h.tsv）。需要修改的条目如下。

| 位置 | 原文 | 问题 | 建议改法 |
|---|---|---|---|
| help_window.py 第 374 行 | 默认采用 PCNNP744_V4 鸟类检测权重，全面提升鸟类身体、头部及眼部识别表现 | 「全面提升」没有依据；本版没有真机验证 | 「默认采用 PCNNP744_V4 鸟类识别模型。上游离线测量显示难姿态和暗光下的鸟眼检出更好，本版没有真机验证。」 |
| model_catalog.py 第 152 行 | 默认全能首选 | 程度词 | 「默认版本」 |
| model_catalog.py 第 123、254 行 | 大幅增强…；显著增强… | 程度词，没有本版数据 | 写上游给出的变化方向，并注明来源 |
| model_catalog.py 第 294 到 295 行 | QDATA_ANI_CAL：改善无目标画面误报；希望减少无动物画面误触发时选用 | 与同卡片第 297 行数字相反（纯净帧 95.8%，V1 为 97.0%） | 「检出比 V1 高，空画面误报比 V1 略多；离线测量，尚未在相机上实测」 |
| model_catalog.py 第 86 到 88、115 到 117 等原厂卡片 | 常规 Clean mAP 0.288，高难四项均值 0.128… | 评测术语；原厂卡片也列数字 | 只写「保留原厂模型，不做替换」和适用场景 |
| resources.py 第 88 到 90 行 docstring | 主窗口和帮助窗口共用这一句 | 没有调用方（AUDIT-F-04） | 要么在主窗口显示「真机验证状态」，要么删掉这句说明 |
| app.py 第 92 行、help_window.py 第 1209 行 | 请与发布页公布的 SHA-256 核对 | 发布页清单不含升级包哈希 | 「请与使用说明第一节的升级包哈希核对」 |
| help_window.py 第 1266 行 | 完成后相机自动重启，可在「固件版本」中确认升级结果 | 05.01 与 r31 版本相同，确认不了是本版 | 加一句：「进入 Z8 扩展设置的诊断页，固件字样是 C 4.17 表示 r32 底座；要确认是本版，核对刷入前升级包的 SHA-256 前缀是 1abff5b6」 |
| help_window.py 第 1265 行 | 升级过程中屏幕可能黑屏较久，切勿断电 | 漏了卡仓门 | 「切勿断电，不要打开存储卡仓门」 |
| help_window.py 第 1273 到 1274 行 | 可按相同拷卡流程刷回官方 Z_8_0311.bin 恢复原厂固件 | 没有说降级刷写没有在真机测试过 | 加一句：「回退到旧版本的做法本项目没有在真机上测试过」 |
| help_window.py 第 1279 行 | 5. 从 05.00.p1 升级的存储卡 | 没有从 r31 版 05.01.p1 升级的卡片；回退到 r31 版前要把「RAW 预览应用」设回关闭 | 加一张卡片 |
| companion_tools.py 第 126 行、shutter_audio.py 第 134 行 | 按 z8-card-wav 要求；超出 z8-card-wav 的限制 | 上游项目名 | 「按相机要求」「超出相机支持的范围」 |
| shutter_audio.py 第 143 行 | 处理后的 WAV 文件超过 524,288 字节 | 内部上限 | 「处理后的声音超过相机支持的大小，请缩短片段」 |
| shutter_audio.py 第 459 行 | 多声道 WAV 交给 FFmpeg 下混为双声道 | 实现细节 | 「多声道文件会自动转为双声道」 |
| controller.py 第 41 到 66 行的错误文案 | 提取的原厂 MAIN 大小不匹配；补丁 Build ID 与清单不一致；合成固件 SHA-256 与清单不一致… | MAIN、Build ID、SHA-256 清单是内部术语，用户无法处理 | 这些是程序内部数据校验失败，统一提示「程序内置数据校验失败，请重新下载程序」，详细信息写进 verification.json |
| controller.py 第 316 到 317 行 | 生成失败（…），请查看 out/verification.json | 一致，保留 | 无 |
| __main__.py 第 26、38、44 行 | 启动失败加完整 traceback | AUDIT-F-09 | 弹窗只写「程序无法启动，请重新下载。错误代码已写入…」，traceback 写日志 |
| app.py 第 1137 行 | 意外错误：{exc} | 异常对象直接上屏 | 同上 |
| app.py 第 332 行 | 内嵌 05.01 版本固件补丁 | 没有显示 Build ID 或补丁哈希前缀，多个同名 exe 并存时用户分不出 | 加 Build ID 0xF9CAEA98 |
| app.py 第 965 到 962 行 | 生成完成；实际 … 期望 … | 没有显示 device_verified 状态（AUDIT-F-04） | 结果卡片加「真机验证状态」一行 |
| app.py 第 94 行 | 卡上只保留这一个 .bin 文件，其它 .bin 文件先删掉 | 与用户指南一致 | 无 |
| shutter_sound.py 第 99 行 | 导出完成。请把 CUSTOM_SOUND 文件夹复制到存储卡根目录…修改同名 WAV 后，需要在相机里重新选择一次 | 清楚，保留 | 无 |
| shutter_sound.py 第 1396 行 | 支持常见音频和视频文件，内置 FFmpeg 自动提取音轨 | 清楚，保留 | 无 |
| help_window.py 第 440 行 | 仅限非商业使用，含商业摄影豁免 | 清楚 | 无 |
| help_window.py 第 577 行 | 该组件没有随程序内嵌的许可原文 | expeed7-models 与 LUT → NP3 没有许可授予（release-assets 第 95、99 行） | 应写「上游没有提供许可声明」 |

## 7. 文风问题

机械规则扫描（style-hits.h.tsv）：用户文档里没有破折号，没有「10~20」式范围，没有半角逗号夹在中文之间。明显的句子里有以下几类。

| 位置 | 原文 | 问题 | 建议 |
|---|---|---|---|
| README.md 第 114 行 | 特别感谢各位开发者公开发布自己的研究成果、技术方案和相关工具，让更多 Nikon Z8 用户能够探索和体验相机固件的更多可能性。开源社区的分享与协作，是本项目得以实现的重要基础。 | 空话，两个「更多」 | 「感谢上述项目的作者公开源码和研究记录。」 |
| README.md 第 100 行 | 谨向所有原作者及贡献者致以诚挚感谢 | 书面套话 | 「感谢所有原作者和贡献者」 |
| README.md 第 106 行 | 为 Z8 的对焦与主体识别能力带来了进一步的改进 | 没有事实的「改进」 | 「提供替换用的模型文件」 |
| feature-catalog.md 第 28、31 行 | 供用户根据画面细节、运动量和存储需求选择录制质量；方便根据视频细节…选择录制质量 | 填充 | 删除后半句 |
| release-assets.md 第 41 行、manifest patch.role | 封包骨架 | 比喻 | 「升级包的目录结构」 |
| manual-verification.md 第 257 行、nfp-parity 三份 | NFP 自身未落地 11 | 「落地」在这里指配方没有写入字节 | 「NFP 配方本身不含改动 11 处」 |
| model_catalog.py 第 152 行 | 默认全能首选 | 程度词 | 见第 6 节 |
| help_window.py 第 374 行 | 全面提升 | 程度词 | 见第 6 节 |
| plan-device-stages.md 第 64 行 | 验证 0xA03D49D04 标记与掩码一同持久化 | 操作文档里出现 RAM 地址 | 「验证勾选状态在断电后保留」 |
| plan-device-stages.md 第 74 到 76 行 | wanted() 返回 0、exp_signal_epoch、m2_restore_for_audio()、liveguard 钩位、cxx_tail_pending、M2_BUSY | 真机操作步骤里出现函数名和变量名 | 改成用户可见现象：「从待机唤醒后立刻拍实况照片」「连拍后立刻切换实况再换音」 |
| BASELINE.md 第 54 行 | 钩子从 82 处增到 95 处…另有 3 处落在本仓依赖区间内 | 维护者文档，可以保留 | 无 |

## 8. 过时和矛盾

| 类别 | 位置 | 说明 |
|---|---|---|
| 旧 Build ID 写成当前 | plan-device-stages.md 第 3、23、174 到 180 行；manual-verification.md 第 5、196、215、299 行；BASELINE.md 第 11 行 | 见第 4.1 节 |
| 旧文件名 | manual-verification.md 第 317 行 pcnnp-combinations.json；BASELINE.md 第 97、105、119、139、152 行（历史小节，可以保留） | 仓库里只有 model-combinations.json |
| 旧套件版本 | release-assets.md 第 9、23、186 到 202 行；用户指南第 200、208 行 | 代码是 1.2.0 |
| 旧底座 | 3137-touchpoints.md 第 4 行、menus-r17.md 第 3 行、chain-0x4032e130.md 第 4 到 5 行写「当前 V71.7-r31 底座」 | 当前是 r32；chain 一份第 3 行已写 r32，与第 5 行矛盾 |
| 旧测试数量 | BASELINE.md 第 125 行「tests/test_smoke.py 全部 28 项」、第 103 行「208 项检查」、manual-verification 第 221 行「6 项通过，22 项未选」 | 都是当时记录；目标提交的慢速测试是 62 项（audit-verification 第 14 节）。记录本身可以保留，但 manual-verification 第 5 行把它当作「本版」的结果 |
| 旧文件大小 | release-assets.md 第 174 行「约 40 秒」；gui-exe-build.md 第 4 行「本次构建」是 0x3F36A3C0 时期、67,437,568 字节 | 当前没有本版 exe |
| 已删除的功能或改名的工具 | 用户指南目录树没有 model-combinations.json；release-assets.md 第 37 行 4 个模块 | 见 2.3 节 |
| 互相矛盾的文档对 | README 第 7 行（本版没有做 z8-qemu 冒烟）与 manual-verification.md 第 215、299 行（本版自动化工作已完成） | 见 H-01 |
| 互相矛盾的文档对 | README 第 35 行（C 4.17 是本版）与 README 第 29 行（存在另一个 r32 版本 71d5a6f1…） | 见 H-03 |
| 互相矛盾的文档对 | BASELINE.md 第 22 行（权重随补丁携带）与 release-assets.md 第 88 行、manifest（补丁不含模型） | 见 H-06 |
| 互相矛盾的文档对 | BASELINE.md 第 89 行（套件 1.2.0）与 release-assets.md 第 9 行（kit-v1.1.0） | 见 H-04 |
| 互相矛盾的文档对 | 用户指南第 152 行（鸟类阈值校准）与 README 第 54 行、功能清单第 73 行、帮助窗口第 372 行（V4 姿态均衡） | 见 H-07 |
| 互相矛盾的文档对 | 用户指南第 152 行（问号卡片只显示文字，放在「已知限制」里）与功能清单第 65 行（放在使用说明里） | 它不是限制（文档核验报告 D1-06） |

## 9. 问题条目

### AUDIT-H-01

- 严重程度：P2
- 所属模块：文档（真机刷写方案与人工核验清单）
- 受影响文件：docs/plan-device-stages.md、docs/manual-verification.md
- 受影响提交：6b58867（产生新冻结但没有更新这两份文件）；之后 80b2758 只追加一条测试记录
- 涉及固件版本及 Build ID：05.01.p1，当前 0xF9CAEA98；文档写的是 0x81EF5A99
- 涉及固件地址：无
- 问题描述：两份文件把上一冻结 0x81EF5A99 写成「被测产物」「待刷整合包」「当前冻结」「本版」。plan-device-stages.md 第 3 行与第 23 行给出升级包 SHA-256 71d5a6f1…，第 180 行要求每阶段注明 Build ID 0x81EF5A99。manual-verification.md 第 5 行写当前冻结是 0x81EF5A99，第六节标题写「本版自动化结果」，第 299 行写「本版的自动化工作已经完成」，第 313 到 317 行列的哈希都是旧值，第 317 行还列了已不在仓库里的 pcnnp-combinations.json。README 第 7 行说本版没有做 z8-qemu 冒烟，两份文件与它矛盾。
- 独立核验过程：读两份文件全文；对照 release-manifest.json；对照本组 sha256sum 的 build/aio 产物；git log 6b58867..HEAD 确认只有 3 个 docs 提交。
- 实际代码或机器指令证据：manifest build_id 0xF9CAEA98、output sha256 1abff5b6…；plan-device-stages.md 第 3 行「Build ID 0x81EF5A99，SHA-256 71d5a6f1…」；manual-verification.md 第 5 行「当前冻结的 Build ID 是 0x81EF5A99」；项目自己的文档核验报告 8.5 节「整份停在旧冻结」。
- 根本原因：重冻结时按实施计划第 7 项的清单更新文档，清单漏了这两份。
- 触发条件：维护者或用户按 plan-device-stages.md 第 0 步第 3 条核对哈希并刷写。
- 实际影响：按表核对的哈希会通过，刷入的是没有自动模式模型的旧版，结果会被记成「本版」的验证记录。
- 是否可能影响刷机或设备安全：间接影响。旧版本身没有安全差异，但验证记录会张冠李戴，后续把旧版结论当作新版签收。
- 目前测试是否能够发现：不能。没有文档测试覆盖这两份文件。
- 修复建议：两份文件的「当前」「本版」「待刷」全部改为 0xF9CAEA98 与 1abff5b6…；第六节与第五节里 0x81EF5A99 的结果改标「上一冻结」；第 317 行改为 model-combinations.json 647,495 字节 69f42cb3…；补一节说明 0xF9CAEA98 的 z8-qemu 冒烟与真机验证待做。
- 修复后需要增加的测试：一个只读测试，断言 plan-device-stages.md 第 3 行与 manual-verification.md 第 5 行里的 Build ID 等于 manifest 的 build_id。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-02

- 严重程度：P2
- 所属模块：文档（真机验证范围的表述）
- 受影响文件：README.md、src/z8aio/release.py
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：0x35236C7C（r31 底座）、0xF9CAEA98
- 涉及固件地址：无
- 问题描述：README 第 118 行英文摘要写 0x35236C7C 的真机验证「including the five subject-detection models, the two Auto-mode object classification models」。E 组从归档产物解出的模型键是 700:opt|740:opt|744:v3_cal|750:cal|754:opt|qdata_ani:stock|qdata_veh:stock，两类自动模式模型不存在于该版本。同一文件第 7 行中文摘要没有这一句。release.py 第 2137 到 2138 行的套件说明模板在 device_verified 为 true 时固定写「两类自动模式对象分类模型的检测效果也完成了真机验证」，而 plan-device-stages.md 的 D4 阶段没有自动模式模型的核对项。
- 独立核验过程：读 README 中英文摘要；读 E 组 build-id-table.e.tsv 第 3 行；读 release.py 模板；读 D4 阶段。
- 实际代码或机器指令证据：build-id-table.e.tsv「M:archive-0x35236C7C/main.main … 700:opt|740:opt|744:v3_cal|750:cal|754:opt|qdata_ani:stock|qdata_veh:stock」；README 第 118 行原文；release.py 第 2137 行原文。
- 根本原因：改写摘要时把新加入的功能直接并入旧句；模板按计划「全部通过后置 true」的流程写了超出 D4 范围的结论。
- 触发条件：用户读英文摘要；或 device_verified 改为 true 后组装套件。
- 实际影响：用户以为自动模式模型的检测效果经过真机验证。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：英文摘要改为与中文第 7 行一致，并加一句「That build did not include the two Auto-mode object classification models」；模板的 true 分支只写「本版本已通过真机验证」，验证范围由清单新增字段决定，或者在 D4 阶段加入两类自动模式模型的核对项。
- 修复后需要增加的测试：一个测试在 device_verified 为 true 时渲染 _kit_readme，断言不含「自动模式」除非清单里有对应字段。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-03

- 严重程度：P2
- 所属模块：用户文档（下载与版本识别）
- 受影响文件：README.md、docs/release-user-guide.md
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：0xF9CAEA98、0x81EF5A99
- 涉及固件地址：无
- 问题描述：三处。第一，README 第 29 行和用户指南第 11 到 18 行让用户从 Releases 下载 z8-modfusion-gui-v1.1.0-win64.exe，并用它生成本版。截止点没有内嵌本版补丁的 exe：release-assets.md 第 22 行写大小与哈希「待 Windows 侧随新清单重建后填入」，manual-verification.md 第 179 行写重建「待做」，plan-device-stages.md 第 179 行同。第二，README 第 29 行与用户指南第 18 行把 71d5a6f1… 叫「纯 r32 底座构建」，而 plan-device-stages.md 第 24、29 行的「纯 r32 底座」专指不含叠加层的 05.01.p0 回退包；0x81EF5A99 含四个叠加层和五类模型。第三，README 第 35 行和用户指南第 117 行写诊断页显示 C 4.17 Pure EL1 +USB「是本版」，但 0x81EF5A99 也是 r32 底座，也显示 C 4.17，相机上分不出两者。
- 独立核验过程：读三份文件；对照 release-assets.md、manual-verification.md 的待办；对照 BASELINE.md 第 87 到 98 行（0x81EF5A99 的内容）。
- 实际代码或机器指令证据：release-assets.md 第 22 行「待 Windows 侧随新清单重建后填入」；manual-verification.md 第 179 行「待做」；BASELINE.md 第 93 到 94 行「默认推荐组合合成 MAIN（含 PCNNP744_V4）」属于 0x81EF5A99。
- 根本原因：文档按「发布后」的状态写，没有按截止点的状态写；新旧版本的叫法没有统一。
- 触发条件：用户按 README 下载现有 exe（内嵌 r31 底座补丁）。
- 实际影响：用户以为拿到了本版程序，实际生成的是旧版固件；README 第 29 行后半句的提示要求用户先知道哪个哈希才是对的，而正确的 exe 哈希在截止点并不存在。
- 是否可能影响刷机或设备安全：间接。刷入的是没有真机问题的 r31 版，但与用户预期不符。
- 目前测试是否能够发现：不能。
- 修复建议：README 与用户指南写明「内嵌本版补丁的程序在 X 日发布，SHA256SUMS.txt 里的哈希是 …」，发布前不要写「下载即得」；「纯 r32 底座构建」改为「加入自动模式模型之前的 r32 版本（Build ID 0x81EF5A99）」；第 35 行改为「显示 C 4.16 是 r31 版本。显示 C 4.17 是 r32 版本，加入自动模式模型之前的版本也显示这个字样。要确认是本版，核对刷入前升级包的 SHA-256 前缀是 1abff5b6」。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-04

- 严重程度：P2
- 所属模块：用户文档与发布清单（命令行套件）
- 受影响文件：docs/release-assets.md、docs/release-user-guide.md
- 受影响提交：82b626b（TOOL_VERSION 改为 1.2.0，2026-12-14）；6b58867（模型与组合表改名，未改文档）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：release-assets.md 第 9、23、186、191、193、196、202 行和用户指南第 200、208 行写套件名 z8-modfusion-kit-v1.1.0.zip，release.py 第 40 行与 build_release_kit.py 第 40 行的 TOOL_VERSION 都是 1.2.0，BASELINE.md 第 89 行也写套件 1.2.0。release-assets.md 第 37 行写套件只带 src/z8aio/{__init__,identity,envelope,release}.py，KIT_SRC_MODULES 有 8 个模块。用户指南第 207 到 217 行的目录树没有 15 个模型文件、model-combinations.json、README.txt、LICENSE、docs/，缺了这些 release_firmware.py build 不能生成升级包。第 219 行「不要混用不同版本的补丁、脚本和 manifest」没有提模型文件与组合表。
- 独立核验过程：读两份文档；读 release.py 的 TOOL_VERSION 与 KIT_SRC_MODULES；读 audit-build.md 第 6 节（42 个文件）；读 BASELINE.md 第 89 行。
- 实际代码或机器指令证据：release.py 第 40 行 TOOL_VERSION = "1.2.0"；第 2108 到 2117 行 8 个模块；audit-build.md 第 545 行「套件有 42 个文件」。
- 根本原因：套件从 2026-12-14 起携带模型，2026-12-15 改为 15 个模型和新组合表，文档两次都没有同步。
- 触发条件：用户按用户指南第八节使用命令行套件。
- 实际影响：用户找不到名为 v1.1.0 的 zip，或解压后目录与文档对不上；不知道模型文件和组合表是必需文件，混用后会校验失败。
- 是否可能影响刷机或设备安全：否（校验会拦住不一致的输入）。
- 目前测试是否能够发现：不能。test_doc_* 只核对哈希和链接。
- 修复建议：统一套件名为 z8-modfusion-kit-v1.2.0.zip（或把 TOOL_VERSION 改回并说明）；第 37 行写 8 个模块；目录树加入 model-combinations.json、refs/expeed7-models/optimized_models/…、docs/、README.txt、LICENSE；第 219 行加上模型文件与组合表。
- 修复后需要增加的测试：一个测试断言 release-assets.md 与用户指南里的套件名包含 TOOL_VERSION；一个测试断言用户指南目录树包含 KIT_SRC_MODULES 之外的必需文件名。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-05

- 严重程度：P2
- 所属模块：文档流程
- 受影响文件：docs/review/2026-12-15-fenestra-z8-V71.7-r32-docs-verification.md 第 8.4 节列出的全部文件
- 受影响提交：bb910332（目标）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：项目在提交 954dd9c 和 bb91033 加入了自己的文档核验报告。第 8.4 节对 da4f206..6b58867 列出 24 条发现（D1-01 到 D1-08、D2-01 到 D2-08、D3-01 到 D3-07、D4-01），其中 2 条影响为「高」、8 条「中」。目标提交没有处理任何一条。本组逐条复核了全部 24 条，全部原样存在：D1-01、D1-07（见 H-02），D1-02、D1-03（见 H-03），D1-04（见 H-08），D1-05（见 H-04），D1-06、D1-08（见 H-14、H-17），D2-01、D2-02（见 H-01），D2-03、D2-04（见 H-06），D2-05（见 H-04），D2-06（见 H-17），D2-07（见 H-15），D2-08、D3-01、D3-03、D3-04、D3-07、D4-01（见 3.3 节），D3-02（见 H-14），D3-05（即 AUDIT-D-09），D3-06（help_window.py 第 4 到 8 行的出处清单没有列自动模式模型设计）。
- 独立核验过程：git log 6b58867..HEAD -- README.md docs/ BASELINE.md src/，只有 3 个提交，都是追加 review 或 verify 记录；逐条打开被指出的行核对原文。
- 实际代码或机器指令证据：git log 输出「bb91033 docs(review): append the docs verification of the 6b58867 delta」「80b2758 docs(verify): record the final full-suite run…」「954dd9c docs(review): add the r32 docs verification report」；各条原文见第 2.3 节与第 5、6 节。
- 根本原因：核验报告以「追加记录」的方式入库，没有对应的修复提交。
- 触发条件：无。
- 实际影响：已知的高影响文档错误随目标提交一起进入发布候选。
- 是否可能影响刷机或设备安全：间接（H-01、H-03 的后果）。
- 目前测试是否能够发现：不能。
- 修复建议：按该报告 8.4 节逐条修复，并在提交说明里引用编号；修复后重跑该报告的核验。
- 修复后需要增加的测试：见 H-01、H-02、H-04。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-06

- 严重程度：P3
- 所属模块：BASELINE.md
- 受影响文件：BASELINE.md
- 受影响提交：6b58867（未更新开头）；更早的拆分补丁提交（第 22 行）
- 涉及固件版本及 Build ID：0xF9CAEA98、0x81EF5A99、0x97FB20DB
- 涉及固件地址：无
- 问题描述：四处。第一，第 11 行仍写「新冻结的默认推荐组合 Build ID 是 0x81EF5A99」，文件开头的按日期叙述止于换底座那一段，读者会认为当前冻结是 0x81EF5A99；同文件第 72 到 83 行是 0xF9CAEA98。第二，第 22 行写「权重字节随预编译补丁携带」，manifest 的 patch.role 写补丁「不含 7 类对焦优化模型」，release-assets.md 第 88 行写权重作为独立文件分发。第三，第 89 行写「四个跳板落在换窗窗口内」，实际是五个跳板区段。第四，第 144 行标题「前一冻结版本：05.01.p1（Build ID 0x97FB20DB，spaf 默认全开，已真机验证）」，正文第 155 行写「本版在 0x97FB20DB 之上合入…相对 0x97FB20DB 差异 6 处 22 字节」（自指），第 157 到 159 行的验证记录是 0x1F84ADA1 与 0x35236C7C 的，E 组没有找到 0x97FB20DB 的产物。
- 独立核验过程：读 BASELINE.md 全文；对照 manifest、release-assets.md、r32 设计第 376 行、E 组表。
- 实际代码或机器指令证据：BASELINE.md 第 11、22、89、144、155 行原文；manifest patch.role；r32 设计第 376 行「五个跳板」。
- 根本原因：多轮重冻结只在文件末尾追加小节，没有回头改开头；0x97FB20DB 小节从上一小节复制后没有改写。
- 触发条件：读者以 BASELINE.md 为事实来源。
- 实际影响：BASELINE.md 是 manifest 引用的基线文件，开头与子模块表会误导维护者和审计者。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：第 11 行改为 0xF9CAEA98 并补一段自动模式模型重冻结的叙述；第 22 行改为「权重作为独立文件随套件和 GUI 数据目录分发，补丁不含权重」；第 89 行改「五个跳板」；0x97FB20DB 小节改正标题与正文，找不到产物就写「没有找到该版本的产物，真机验证记录不适用于此 Build ID」。
- 修复后需要增加的测试：一个测试断言 BASELINE.md 前 15 行里的 Build ID 等于 manifest 的 build_id。
- 验证状态：已验证（0x97FB20DB 部分为无法核对）
- 结论置信度：高

### AUDIT-H-07

- 严重程度：P3
- 所属模块：用户文档与真机方案（鸟类默认模型）
- 受影响文件：docs/release-user-guide.md 第 152 行、docs/plan-device-stages.md 第 84 行
- 受影响提交：分支前已有（文档核验报告复查 1-03）
- 涉及固件版本及 Build ID：0xF9CAEA98
- 涉及固件地址：无
- 问题描述：用户指南第 152 行写「鸟类和车辆主体识别模型采用阈值校准版本」。默认组合是 744:v4，README 第 54 行、功能清单第 73 行、帮助窗口第 372 行都写鸟类默认 PCNNP744_V4（姿态均衡）。plan-device-stages.md 第 84 行 D4 阶段写「鸟类（PCNNP744_V3_CAL）」，与同文件其它处的「7 类模型」和当前默认不一致。本条与 AUDIT-D-06 是同一问题，补一处位置。
- 独立核验过程：读三处原文；读 model-combinations.json 的 default_combination。
- 实际代码或机器指令证据：model-combinations.json "default_combination": "700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2"。
- 根本原因：鸟类默认从 V3_CAL 换成 V4 时（0x3F36A3C0 之前），用户指南和真机方案的 D4 阶段没有改。
- 触发条件：用户读已知限制，或维护者按 D4 阶段核对模型。
- 实际影响：用户对默认鸟类的版本理解错误；D4 阶段按错误的模型文件核对。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：两处改为「鸟类默认 PCNNP744_V4，车辆默认 PCNNP750_CAL」。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-08

- 严重程度：P3
- 所属模块：GUI 文案（模型说明卡片）
- 受影响文件：src/z8aio_gui/model_catalog.py 第 294 到 295 行
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：QDATA_ANI_CAL 的 summary 写「改善无目标画面误报」，scenarios 写「希望减少无动物画面误触发时选用」。同一卡片的指标行写「正常光照检出 42.8% / 纯净帧 95.8%（V1 为 39.7% / 97.0%）」：校准版检出更高，纯净帧更低，也就是空画面误报比 V1 多。车辆类别的 CAL 卡片（第 345 到 348 行）没有这个问题。
- 独立核验过程：读 model_catalog.py 第 282 到 310 行；对照项目文档核验报告 D1-04 引用的上游 README 表。
- 实际代码或机器指令证据：model_catalog.py 第 294、295、297 行原文。
- 根本原因：抄写上游说明时把「检出更高」写成了「误报更少」。
- 触发条件：用户按卡片选 QDATA_ANI_CAL 想减少空画面误报。
- 实际影响：选择结果与用户目的相反。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：第 294 行改为「基于 V1 按机身阈值校准，动物检出比 V1 高，空画面误报比 V1 略多」，第 295 行改为「Auto 模式对动物反应偏慢时选用；离线测量，尚未在相机上实测」。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-09

- 严重程度：P3
- 所属模块：用户文档（已知限制）
- 受影响文件：README.md 第 47 到 59 行、docs/release-user-guide.md 第 144 到 157 行、src/z8aio_gui/help_window.py 第 125 到 137、408 到 424 行
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：五项已知限制没有写进用户文档。(1) AUDIT-A-01：从没有 ZAF2 标记的旧版本升级时，如果用户此前把 17 项全部关闭，升级后第一次执行任一 Hook 就会全部重新打开。README 第 50 行只写「保留旧版已有配置」，用户指南第 147 行只写「至少勾选一项的配置升级后保留」；只有帮助窗口第 421 到 422 行写了。(2) AUDIT-C-02：r32 的异步 HDF 在原厂写完 JPG 之后由后台任务改写卡上的文件，断电、拔卡或改名中途出错依赖每张照片的 .HBK 备份。三处文档只说「HDF 异步处理待真机确认」。(3) AUDIT-C-03：S&Q 快动作模式下编码器错误路径上的三个事件上报被屏蔽。三处都没有。(4) AUDIT-F-01：生成过程中关闭窗口，后台线程仍会继续写文件。用户指南第 62 行只写「不要在生成期间关闭程序」。(5) AUDIT-A-15：Live Photo 拍摄期间听到的是原厂快门音（用户关了 Live 快门音则无声），三处都只写「不播放自定义 WAV 快门音」。
- 独立核验过程：读三处已知限制；对照 A1、A2、C、F 组的问题条目。
- 实际代码或机器指令证据：见各组条目（AUDIT-A-01、A-15、C-02、C-03、F-01）。liveguard.py 第 25 行自己写明「听到的是原厂音色」。
- 根本原因：各组发现的问题产生于本轮审计，文档早于审计；A-01 与 A-15 在 spaf_defaults.py 与 liveguard.py 的说明里有，但没有转到用户文档。
- 触发条件：用户升级、连拍、用 S&Q 快动作、生成中关窗、拍 Live Photo。
- 实际影响：用户遇到这些现象时没有预期，也没有处理办法。
- 是否可能影响刷机或设备安全：C-02 涉及照片文件的事后改写，建议在已知限制里写明「连拍后不要立即断电或拔卡，重要照片保留 .HBK 备份直到确认文件完整」。
- 目前测试是否能够发现：不适用。
- 修复建议：README 与用户指南的「已知限制」各补五条，用用户可见的现象描述，不带机制；帮助窗口的 HDF 与 Live Photo 卡片各补一句。
- 修复后需要增加的测试：无。
- 验证状态：已验证（文档缺项）；各项限制本身见对应组的验证状态
- 结论置信度：高

### AUDIT-H-10

- 严重程度：P3
- 所属模块：用户文档与 GUI 帮助（内部技术细节）
- 受影响文件：README.md、docs/feature-catalog.md、src/z8aio_gui/help_window.py、companion_tools.py、shutter_audio.py、controller.py、model_catalog.py
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：用户文档与帮助文字里出现 31 处内部技术细节（清单见第 5.1 节），包括界面布局实现、存储块状态、Hook 机制、数据结构（8 个槽位）、内存页编号、上游项目名、内部上限、MAIN 与 Build ID 等术语；15 张模型说明卡片全部使用 mAP、pp、Eye30、CUB、INT16 溢出、阈值偏置等评测术语，且没有说明数字来自上游离线测量（AUDIT-D-05）。功能清单第 81 行自己声明「不列出内部补丁合并、Hook、地址、字符串 ID」，但第 11 行仍有页面 0x5D5。
- 独立核验过程：通读四份用户文档与 517 条 GUI 文字，逐句判断。
- 实际代码或机器指令证据：第 5.1 节与第 6 节的逐条原文。
- 根本原因：面向用户的内容从维护者文档和设计文档改写而来，改写时保留了实现描述。
- 触发条件：无。
- 实际影响：用户读不懂，或者被内部细节误导。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：按第 5.1 节逐条删除或改写；模型卡片统一为三句式。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-11

- 严重程度：P3
- 所属模块：用户文档（回退说明）
- 受影响文件：README.md 第 37 行、docs/release-user-guide.md 第 119、174 行、docs/plan-device-stages.md 第 35 行
- 受影响提交：分支前已有
- 涉及固件版本及 Build ID：05.01.p1
- 涉及固件地址：无
- 问题描述：「Nikon Z8 允许任意升级和回退，不受版本号影响」在四处写成事实。仓库里的真机记录只有从 05.00.p1、04.06.p1 升级到 05.01.p1 的 D1 到 D7，没有一次降级刷写（刷回 05.00.p1 或 C 3.11）。同一批文档又写「从本版本回退的路径还没有经过真机测试」。回退说明建立在一个本项目没有验证过的前提上。
- 独立核验过程：grep 全部文档里的「降级」「刷回」「回退」与真机记录；读 plan-device-stages.md D1 阶段。
- 实际代码或机器指令证据：plan-device-stages.md 第 192 行 D1「真机升级程序接受 05.01.p1 变长包」是从 05.00.p1 升级；第 35 行与 README 第 66 行写回退路径没有真机测试。
- 根本原因：把相机的一般行为当成已验证事实。
- 触发条件：用户按回退说明降级刷写。
- 实际影响：如果某次回退失败，用户没有准备。
- 是否可能影响刷机或设备安全：可能。回退是异常处置的最后手段，前提未验证时应在文档里写明。
- 目前测试是否能够发现：不适用。
- 修复建议：四处改为「Nikon Z8 一般可以刷回旧版本，本项目没有在真机上测试过降级刷写。回退前准备好官方 Z_8_0311.bin，并先在 D1 阶段做一次 05.01.p1 刷回 05.00.p1 的验证」。
- 修复后需要增加的测试：在 plan-device-stages.md 加一个降级刷写的验证项。
- 验证状态：已验证（文档缺证据）；降级行为本身未验证
- 结论置信度：中

### AUDIT-H-12

- 严重程度：P3
- 所属模块：源码注释与 docstring
- 受影响文件：src/z8aio/menus.py、identity.py、compose.py、audit/ramalias.py、nraw.py、cwburst.py、spaf_defaults.py、release.py，src/z8aio_gui/resources.py
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：0xF9CAEA98
- 涉及固件地址：0x40A35000 到 0x40A382C0（五个跳板区段）
- 问题描述：八处注释与实际不符或不完整。menus.py 第 7 到 9 行把 32 个被剔除钩子都叫直通桩，A2 8.1 节核实纯跳板只有 12 个。identity.py 第 23 到 24 行写上游身份「全部跳过」，AUDIT-B-04(a) 指出 card-wav 的 3 个字节是幂等写入。compose.py 第 33、426 行与 audit/ramalias.py 第 11 行写「四个跳板」，实际五个。nraw.py 第 16 行写「..+0x24」，第 39 行写「+0x28」。cwburst.py 的模块说明没有写预算路径的限制（AUDIT-A-03）。spaf_defaults.py 第 22 行「用户手动全关的状态不会被重新打开」没有写「已带标记」这个前提（AUDIT-A-01）。release.py 第 2134 行注释说不写固定结论，下面却固定写了自动模式模型的验证结论。resources.py 第 88 到 90 行说主窗口和帮助窗口共用真机验证状态文字，没有调用方（AUDIT-F-04）。
- 独立核验过程：逐处读注释；对照 A1、A2、B、F 组报告与 compose.py 的 assert_shim_window。
- 实际代码或机器指令证据：assert_shim_window 第 435 到 439 行循环有 nraw、liveguard、spaf_defaults、cwburst 加 chain；grep device_verified_status 没有调用。
- 根本原因：代码改动后注释没有同步；「四个跳板」是 cwburst 加入前的说法。
- 触发条件：无。
- 实际影响：误导后续维护者。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：逐处改写，见第 3.1 节。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-13

- 严重程度：P3
- 所属模块：分析文档
- 受影响文件：docs/analysis/3137-touchpoints.md、menus-r17.md、chain-0x4032e130.md、nfp-parity-r32.md、conflicts-r17.md、conflicts-r31.md、conflicts-r32.md、gui-exe-build.md
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：0xF9CAEA98
- 涉及固件地址：0x40F3E780 与 0x40F3E75C
- 问题描述：三份历史分析文档的归档说明写「当前 V71.7-r31 底座」，当前是 r32；chain-0x4032e130.md 第 3 行已写 r32 的处理器 0x401EC618，第 5 行又写「当前 V71.7-r31 底座…0x401EC470」，互相矛盾。nfp-parity-r32.md 第 7 行写「底座内嵌的就是 NFP v0.5.1，不是另一个版本」，AUDIT-C-10 核实底座先铺 rc.2 再覆盖 v0.5.1，两代共存。conflicts-r17/r31/r32.md 的「nfp(参考) × spaf」表第一行，他方 diff 范围写 0xdde75c 起，同行虚拟地址 0x40f3e780 对应的偏移是 0xdde780，相差 0x24。gui-exe-build.md 第 4 行「本次构建」是 0x3F36A3C0 时期（r31 底座）的 exe，当前没有本版 exe。
- 独立核验过程：读各文档相关行；本组计算 0x40f3e780 减 0x40160000。
- 实际代码或机器指令证据：conflicts-r32.md 第 195 行原文；nfp-parity-r32.md 第 7 行原文。
- 根本原因：底座换了两次（r17 到 r31 到 r32），归档说明只改到 r31；交叉分析报告由脚本生成，范围列的偏移取的是整条记录的起点。
- 触发条件：无。
- 实际影响：维护者被过时的说明误导。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：归档说明改为「当前 V71.7-r32 底座」，删去 chain 一份的第 5 行；nfp-parity-r32.md 写明两代共存；conflicts 三份修正该行或在表头说明范围列可能大于交点；gui-exe-build.md 第 4 行标题改为「最近一次构建（r31 底座）」。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-14

- 严重程度：P3
- 所属模块：用户文档与 GUI（术语统一）
- 受影响文件：README.md、docs/release-user-guide.md、docs/feature-catalog.md、docs/manual-verification.md、docs/plan-device-stages.md、src/z8aio_gui/help_window.py、model_catalog.py、src/z8aio/models.py
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：同一功能多个叫法。HDF：「高光柔焦 HDF」（README、用户指南、功能清单、帮助窗口）、「光学柔焦 HDF」（manual-verification 第 96、104、186 行，plan-device-stages 第 59 行）、「高光扩散效果」（功能清单第 13 行、帮助窗口第 128 行）。单点主体侦测：「单点主体侦测」「主体侦测」「拍摄对象侦测引擎」（功能清单第 46 行）。两类自动模式模型：「对象分类模型」「自动模式动物模型」「QData」「主体模型」（models.py 第 1 行）。哈希前缀：「1abff5b6」不带省略号与「e58a94fc…」带省略号并存 7 处。
- 独立核验过程：grep 统计各叫法的出现位置。
- 实际代码或机器指令证据：第 5.2 节的计数。
- 根本原因：不同文档由不同会话改写。
- 触发条件：无。
- 实际影响：用户分不清是不是同一个功能。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：HDF 统一为「高光柔焦 HDF」；单点主体侦测在第一次出现时写明相机菜单原文；两类模型统一叫「对象分类模型」并在括号里注明「自动模式动物、自动模式车辆」；哈希前缀统一带省略号。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-15

- 严重程度：P3
- 所属模块：维护者操作文档
- 受影响文件：docs/release-assets.md 第 174 行、docs/manual-verification.md 第 19、274 到 277 行
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：0xF9CAEA98
- 涉及固件地址：无
- 问题描述：release-assets.md 第 174 行写生成预编译补丁「本机约 40 秒」，脚本现在还算 1920 种组合，本审计实测 5 分 47 秒；第 180 到 181 行「先更新 manifest 再继续」也与脚本自动写回 manifest 的做法不符。manual-verification.md 第 19 行写「放置非空文件 SAFE.FLAG」，上游 ext_cfg.c 第 1178 行用 file_exists_raw 只判断存在。第 274 到 277 行的测试数字是 0x81EF5A99 时期的记录，第 276 行引用的提交 d6b15cf 不在任何分支的历史里。
- 独立核验过程：读三处；对照 audit-verification.md 第 2 节、上游源码、git log --all。
- 实际代码或机器指令证据：audit-verification.md「冻结流水线 … 5 分 47 秒」；ext_cfg.c 第 1178 行；git log --all | grep d6b15cf 为 0。
- 根本原因：脚本功能扩展后文档没有更新；记录里引用了 rebase 前的提交。
- 触发条件：维护者按文档估算时间，或在核验时准备 SAFE.FLAG。
- 实际影响：低。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：第 174 行改为「约 6 分钟（含 1920 种组合）」；第 19 行删「非空」；第 276 行注明 d6b15cf 是 rebase 前的提交。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-16

- 严重程度：P4
- 所属模块：文风
- 受影响文件：README.md、docs/feature-catalog.md、docs/release-assets.md、src/z8aio_gui/model_catalog.py、help_window.py、docs/plan-device-stages.md
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：不涉及
- 涉及固件地址：无
- 问题描述：明显违反平实要求的句子 10 处，见第 7 节。主要是没有事实的程度词（「全面提升」「大幅增强」「显著增强」「全能首选」「进一步的改进」）、空话（README 第 114 行）、比喻（「封包骨架」）、真机操作步骤里的函数名与变量名（plan-device-stages.md 第 64、74 到 76 行）。
- 独立核验过程：脚本扫描加人工阅读。
- 实际代码或机器指令证据：style-hits.h.tsv。
- 根本原因：改写自上游宣传文字。
- 触发条件：无。
- 实际影响：低。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：见第 7 节。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-17

- 严重程度：P4
- 所属模块：文档冗余
- 受影响文件：README.md、docs/release-user-guide.md、docs/feature-catalog.md、docs/release-assets.md、docs/manual-verification.md、docs/plan-device-stages.md、BASELINE.md
- 受影响提交：6b58867 等
- 涉及固件版本及 Build ID：不涉及
- 涉及固件地址：无
- 问题描述：「目前没有公开的 ZF_GRAIN.BIN 获取方法和途径，所以这项功能没有在真机上验证」在 6 份文档里出现 12 次。「问号说明卡片只显示文字」在 5 份文件里出现 8 处、4 种写法，其中用户指南把它放在「已知限制」里，它不是限制。release-assets.md 第 40 行一个单元格里记了白名单数量的 6 次变化。
- 独立核验过程：grep 计数。
- 实际代码或机器指令证据：第 5.2 节的计数。
- 根本原因：同一句话复制到多份文档。
- 触发条件：无。
- 实际影响：低。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：ZF_GRAIN.BIN 一句只保留在功能清单与用户指南各一次；「只显示文字」只保留功能清单第 65 行；第 40 行只写当前值 43。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-18

- 严重程度：P4
- 所属模块：历史评审报告
- 受影响文件：docs/review/ 下 9 份 2026-12-09 到 2026-12-15 的报告
- 受影响提交：目标提交
- 涉及固件版本及 Build ID：0x35236C7C、0x1F84ADA1、0x81EF5A99
- 涉及固件地址：无
- 问题描述：历史评审里停在旧版本或被推翻的结论见第 4.3 节。2026-12-12 全面评审的「五个模型与 a42d184 一致」已被 ba7270a6 取代；2026-12-13 三份 r31 评审的地址与放行结论只对 r31 有效；2026-12-15 文档核验报告第 1 到 7 节核验的是 0x81EF5A99 时期的文档，第 8 节的 24 条发现没有处理（H-05）。这些报告都有「正文保留原话」的说明，问题在于没有一份索引告诉读者哪些结论仍然有效。
- 独立核验过程：读各报告开头的文档状态说明与结论段。
- 实际代码或机器指令证据：各报告第 1 到 14 行。
- 根本原因：报告按时间追加，没有回填状态。
- 触发条件：读者引用历史结论。
- 实际影响：低。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：在 docs/review/ 加一份索引，按报告列出「对哪个 Build ID 有效」与「被哪份文档取代」。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

## 10. 未验证事项

- r17 底座不在工作区。conflicts-r17.md、menus-r17.md、3137-touchpoints.md、hif-filmsim-and-auto-review.md、lut-page-frame.md 里 r17 专有的地址和字节值没有核对。
- 模板卡 v5-lut-r31.raw 与 v7-wav-r31.raw 里的 WarmFilm.cube（19,768 B）与 test_shutter.wav（48,044 B）没有解析。
- 色彩图鉴「905 款 LUT」与滤镜槽管理「39 套预设」来自在线工具和内嵌网页，没有核对。
- Windows EXE 的历史哈希与大小（gui-exe-build.md）无法核对，工作区没有这些文件。
- conflicts 三份文档的交点对数（9、10、246746、1636 等）没有重跑 report.py。
- 上游功能数字（Live Photo 约 3 秒、1280×852、12 Mbps；S&Q 的档位；颗粒 6 档）只与上游 README 的功能列表对照，没有逆向核对。
- 0x97FB20DB 是否做过真机验证无法核对，没有产物也没有独立记录。

## 11. 跨模块依赖

- H-01、H-03、H-05 依赖主审计组对截止点之后 83c9ed6 的处理方式：该提交把 0xF9CAEA98 标为 device_verified true 并记录真机签收，但没有更新 plan-device-stages.md 与 manual-verification.md 的旧冻结文字（本组只读到 audit-verification.md 第 12 节的转述，没有进入主检出核对）。
- H-02 的模板问题与 AUDIT-D-01（device_verified 字段原样沿用）是同一根因，建议一起修。
- H-09 的五项限制分别来自 A1、C、F 组，各组验证状态不同。
- H-12 的 identity.py、menus.py 两处分别依赖 AUDIT-B-04 与 A2 第 8 节的结论。
- 套件名与 TOOL_VERSION（H-04）涉及 E 组的 build_kit 审计；改名会让 audit-build.md 里的套件路径过时。

## 12. 证据文件

| 文件 | 内容 |
|---|---|
| docs/review/audit-evidence/doc-facts.h.tsv | 事实核对全表，8261 行 |
| docs/review/audit-evidence/doc-facts.01_pools.h.py | 事实来源池构建脚本 |
| docs/review/audit-evidence/doc-facts.02_extract.h.py | 抽取脚本 |
| docs/review/audit-evidence/doc-facts.05_refine.h.py | 二次核对脚本（字节值、文件偏移、未登记地址的引用查找） |
| docs/review/audit-evidence/doc-facts.10_spot.h.py | 抽查脚本（qemu 哈希、字体哈希、链字、序列化表、xref、模型头） |
| docs/review/audit-evidence/doc-facts.14_mainoff.h.py | 模块表偏移核对脚本 |
| docs/review/audit-evidence/doc-facts.20_make_table.h.py | 全表生成与人工语义核对 |
| docs/review/audit-evidence/gui-strings-h.tsv、gui-strings.11_extract.h.py | GUI 用户可见文字 517 条与抽取脚本 |
| docs/review/audit-evidence/style-hits.h.tsv、style.15_scan.h.py | 文风扫描结果与脚本 |
| docs/review/audit-evidence/registry.h.tsv | 固件地址登记表（只有表头，本组没有固件地址要登记） |
| build/audit-exp-h/ | 实验工作目录（pools.json、facts_raw.tsv、facts_v2.tsv、xref_unregistered.json） |
