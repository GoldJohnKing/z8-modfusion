# Nikon Z8 AIO 固件整合设计（方案甲：fenestra 底座，非侵入式）

日期：2026-12-08。状态：待用户批准。

## 1 意图与动机

产出一份可刷入 Nikon Z8 的固件，包含下列四个项目最新 GitHub Release 的全部功能：

| 项目 | 子模块路径 | 锚定 | 形态 |
|---|---|---|---|
| XinmiaoZhao/NikonFirmwarePatch | `refs/NikonFirmwarePatch` | tag v0.5.1 | 原厂 MAIN 特征补丁构建器 |
| YCX81/fenestra-z8 | `refs/fenestra-z8` | tag v71.7-r17（提交 fe56c7e） | 全 Fenestra 运行时固件，含 from-stock 逐位复现流水线 |
| South-Bridge/z8-single-point-subject-detection | `refs/z8-single-point-subject-detection` | tag v36-lite | 原厂 MAIN 就地补丁数据集（单元二进制 + 钩子/span/补丁 JSON） |
| PIPA12344/z8-card-wav | `refs/z8-card-wav` | tag v0.1.1 | 原厂 MAIN 就地补丁源码构建器（卡内 WAV 快门声） |

动机：Nikon_Z8_RE 项目的整合是侵入式的（改 fenestra 源码加 bundle 层、给 fork 加生成模式），上游一演进就要重新适配。本项目反其道而行：四个上游仓库一行不改、永远钉在 Release tag 上，全部整合与适配代码只写在本仓库，上游升级走「重新收取、重新审计、再冻结」协议。

## 2 目标 / 非目标 / 反目标

目标：

1. 单一固件包含四家全部功能，身份 04.06.p0（同版本重刷）。包体为变长容器（原厂长度加 card-wav 追加区，用户拍板）。
2. 整合代码全部在本仓库；四个子模块与上游 Release 逐字节一致。
3. 六维交叉核查全部机械化：地址冲突、Hook 冲突、链式 Hook 顺序、功能依赖、功能交互、整体完整性。每个共享位点有显式处置记录，构建时逐条断言。
4. 产物可复现：连续两次构建逐字节一致，冻结哈希入档。
5. 上游升级协议成文，含 NFP 层替换配方（应对 fenestra 停留旧版 NFP 的场景）。

非目标：

1. 不移植、不原生化任何上游功能（不做 Nikon_Z8_RE 那种 WLM 移植）。
2. 不新增本项目自有的相机功能。
3. 不支持 Z8 以外的机型。

反目标（做到了也算失败）：

1. 修改任何子模块的工作区内容或其构建产物输入。
2. 对未确认的地址或执行逻辑凭猜测写入。
3. 把尼康版权物（原厂固件、解包密钥）或整合产物提交进 git。
4. 在未经 z8-qemu 冒烟与用户确认前请用户刷真机。

## 3 硬约束

1. 统一基准：原厂 Z8 C 3.11 更新包 `Z_8_0311.bin`，99,051,117 字节，SHA256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`（三份 README 一致：fenestra from-stock-v71r7/README.md、spaf README、card-wav README）。用户自备，现存于 `tools/qemu-local-staging/firmware/Z_8_0311.bin`。
2. fenestra r17 的 from-stock 流水线要求：clang-18、clang-21、YCX81/z8-qemu 伴生仓（`--qemu-root`）、Python 3.11+ 带 fonttools、CJK 字体（WSL2 下 `/mnt/c/Windows/Fonts/msyh.ttc` 自动探测）。工具链均已拷入 `tools/` 并经哈希核验。
3. 依赖一律项目内安装（`tools/` 与 uv 虚拟环境），禁止全局安装。
4. 本机 z8-qemu 交互与冒烟规范按仓库 AGENTS.md 执行：交互验证先报方案待用户确认；产物固件先过 z8-qemu 冒烟。
5. 非侵入：上游仓库只读。可以调用其构建器、读取其数据、对产物做差分；不可以改其文件、注入其流程、在子模块里开分支。

## 4 输入与角色

| 输入 | 角色 |
|---|---|
| 原厂 `Z_8_0311.bin` | 统一基准，全部写入集的参照系 |
| `refs/fenestra-z8` @ v71.7-r17（提交 fe56c7e） | 底座生成器：`research/z8-live/from-stock-v71r7/build.py`（该路径在 r17 提交已更新到 V71.7-r17，fc6977e）从原厂包逐位复现 V71.7-r17（固定哈希以其 README 记载值为准，P0 实施时提取），内嵌上游 NFP v0.5.1（25fefa1，e8e5870 更新至 r17 形态）。注：tag 对象为 0f4abe6，指向提交 fe56c7e |
| `refs/NikonFirmwarePatch` @ v0.5.1 | NFP 等价审计基准与将来层替换的写入集来源。注意：其 git tag 不含预编译单元（`.gitignore` 排除 `*.bin`），tag 内源码构建要求与 Apple clang 21.0.0 字节一致，本机 LLVM 21.1.8 未必满足。因此 NFP 的预编译单元取自 GitHub Release 资产 `NikonFirmwarePatch-v0.5.1-toolkit.zip`（用户需求第 2 条「二进制产物」分支即指此类输入），以 Release 的 SHA256SUMS.txt 与 tag 内 `resources/compiled.json` 哈希双重校验；zip 存放于 build/（gitignored），哈希入档 |
| `refs/z8-single-point-subject-detection` @ v36-lite | spaf 层数据源：`data/` 下 patches-lite.json（26 条）、af0447-spans-lite.json（39 条）、core-lite-hooks.json（33 字）、core_lite.bin（1,552 B）、arena_v35.bin（7,600 B） |
| `refs/z8-card-wav` @ v0.1.1 | card-wav 层数据源：对原厂跑其构建器收取写入集，另有 manifest 与 native 中间产物可佐证 |
| `refs/z8-qemu-ycx81`（main 分支） | fenestra from-stock 构建器伴生仓（AGENTS.md 既定路径） |
| `z8-qemu/`（GoldJohnKing fork） | 冒烟验证仿真器，二进制已在 staging，免重编 |
| `nikon-fw-key-tool` | 包体解密（spaf 流程需要 MAIN 解包；等长重封备用）。其密钥恢复流程需要 Z6、Z7II、Z50 三机型原厂包，均已在 `tools/qemu-local-staging/firmware/`（Z_6_0380.bin、Z7_2_0170.bin、Z_50_0260.bin）。终版包变长重封不用它，用 card-wav 自带 packer |
| NFP v0.5.1 Release 资产 `NikonFirmwarePatch-v0.5.1-toolkit.zip` | NFP 预编译单元来源（见上表备注） |

子模块一律按提交哈希固定，不按 tag 名引用：本地 fenestra clone 的 `v71.7-r7` tag 指向陈旧提交 8d18ee5，上游同名 tag 实际指向 fd5c1dc，按名引用会拿错基点。

## 5 方案选择

已拍板方案甲（2026-12-08 用户确认）。备选与取舍：

- 甲（采纳）：fenestra r17 逐位复现产物为底座，NFP v0.5.1 作核对基准（等价审计，不独立叠加），spaf 与 card-wav 由本仓库适配层收取写入集叠加。
- 乙（否决）：原厂为底座四路对等合成。fenestra 产物必含其内嵌 NFP，独立再叠 NFP 同位点打架；剥除内嵌层必改 fenestra 源码。
- 丙（否决）：Nikon_Z8_RE 的改源码 bundle 方式，违反非侵入原则。

NFP 整合语义（用户已知悉）：v0.5.1 功能经 fenestra 内嵌层进入，v0.5.1 Release 作机械等价审计基准；出现版本分歧时走第 6.4 节层替换。

## 6 架构

### 6.1 仓库布局

```
Nikon_Z8_AIO_Firmware/
├── AGENTS.md                    # 用户撰写，已就位
├── .gitmodules                  # 4 项目 + z8-qemu + refs/z8-qemu-ycx81 + nikon-fw-key-tool
├── refs/                        # 4 个项目子模块（Release tag 钉死）
├── z8-qemu/                     # 冒烟仿真器子模块（.local 产物从 staging 归位）
├── nikon-fw-key-tool/           # 解密/重封工具子模块
├── tools/                       # 本地工具链（gitignored，已拷贝核验）
├── pyproject.toml + uv.lock     # 本项目 Python 环境（uv 项目模式）
├── src/z8aio/                   # 本项目全部整合代码
│   ├── base.py                  # P0 底座复现与哈希断言
│   ├── harvest/                 # P1 写入集收取（nfp.py / spaf.py / cardwav.py / fenestra.py）
│   ├── audit/                   # P2 交叉分析（交集、窗口占用、RAM/DS 普查、字符串 id 空间）
│   ├── compose/                 # P3 合成器（对账表驱动 + 规则引擎）
│   ├── relocate.py              # 二进制单元换窗重编码
│   ├── identity.py              # 终版身份盖章
│   └── envelope.py              # 包体解密编排；终版变长重封调用 refs/z8-card-wav 的 z8cardwav.stack（只调用不修改）
├── rules/                       # 对账表（每共享位点一条处置记录，机器可校验）
├── tests/                       # 单元与执行级测试（unicorn 链路测试）
├── docs/                        # 设计、计划、分析记录、验证回执
└── build/                       # 产物（gitignored）
```

### 6.2 构建流水线

P0 底座复现。原样调用 `refs/fenestra-z8` 的 `research/z8-live/from-stock-v71r7/build.py`（r17 版），参数：`--stock` 原厂包、`--qemu-root refs/z8-qemu-ycx81`、`--output-dir build/base-r17`。断言产物 main 与包哈希等于该 README 记载值。产出即底座镜像 B（含 fenestra 全部功能 + 内嵌 NFP v0.5.1），包体为原厂长度。

P0b NFP 等价审计。对原厂跑 NFP v0.5.1 构建器收取其写入集 W_nfp；在底座 B 上核对 v0.5.1 的每组功能落点（钩子位、行表、字符串表、DS 初始化）。产出等价性报告；发现缺口时在合成器加 NFP 补层（同样走规则引擎，不手改字节）。

P1 写入集收取。四份写入集统一为「位点 + 前像 + 后像 + 归属」四元组清单：

- fenestra 侧：diff(原厂 MAIN, 底座 B 的 MAIN)。
- NFP 侧：P0b 的 W_nfp。
- spaf 侧：直接读取 v36-lite 数据文件（26 补丁 + 33 钩子 + 39 span + 两个单元二进制的放置区间），并以 `build_v36lite.py` 对原厂的参考构建（期望 SHA `84c9b6f6…`）校验解析正确。
- card-wav 侧：对原厂运行 `python -m z8cardwav build`（其合法输入就是原厂包，非侵入），diff 收取写入集，交叉核对它输出的 manifest 与 native 中间文件。

P2 交叉分析。对四份写入集做：

1. 位点求交（字节级，按区间不相交扫描）。
2. 窗口占用图（谁写了哪个区域，含单元区、行表区、字符串区）。
3. RAM 别名普查（VA→RAM 镜像别名，防止写入穿透）。
4. DS 静态全像（spaf 掩码族 0xA03D49D08/0C 与各家 DS 字段求交）。
5. 字符串 id 空间求交（教训：r31 整合实机翻车于 spaf 标题 id 0xC41=3137 与 opengate 字符串 id 3137 相撞；spaf 的 span 族本身就叫 message3137，必须核对 fenestra r17 的字符串 id 分配）。
6. 菜单行表重建点清点（每家各自动了哪些菜单的行表、页记录、父描述符、RAM 初始化指针）。

每个交点生成一条待处置记录，进 `rules/` 对账表。没有处置记录的交点让构建失败。

P3 合成。合成器按序把 spaf 层、card-wav 层应用到 B 上（顺序：先 spaf 后 card-wav；两者互不重叠时顺序无关，有重叠时按对账表指定）。每条写入带断言：期望前像（原厂字节或再锚定后的值）不匹配即失败并指名位点。card-wav 的单元与追加表落在 MAIN 之外的原生位置，MAIN 模块长度相应延长。身份最后统一盖章。终版重封调用 `refs/z8-card-wav` 的 `z8cardwav.stack` packer 产变长包（只调用，不修改）。

P4 验证。见第 8 节。

P5 升级协议。见第 13 节。

### 6.3 调和规则与对账表

规则分七类，对账表每条记录引用其一：

| 规则 | 含义 | 本项目已知实例 |
|---|---|---|
| R1 幂等 | 双方写同值，写一次 | 无先例，遇到才用 |
| R2 链式 | 多方共用挂载点，钩子成链：链首写原址，逐级回跳，末级落空回原厂续行 | 0x4032E130/0x4032E134 三方链 |
| R3 合成值 | 数值类字段按语义合成（加法、超集） | card-wav 启动 BSS 0x401680E8 +8,192，若 fenestra 也改此值则叠加增量 |
| R4 单写者 | 只允许一方写，其余跳过 | 身份五处 + Build ID（我方终盖）；spaf 的 04.47.l1 与 card-wav 的编号写入全部跳过 |
| R5 重建合成 | 行表、字符串表等结构重建类，合成单一超集结构并统一接线 | 菜单行表（见 6.6） |
| R6 换窗重放置 | 单元窗口被占，二进制整体搬家并重编码外部钩子字 | spaf core_lite/arena（见 6.5） |
| R7 语义取舍 | 功能级正面重叠，人工决策保留哪侧并记录 | 目前未知实例；出现时报用户拍板 |

对账表是构建输入而非文档：`rules/reconciliation.json`，每条含位点、各方期望、规则号、处置后的字节来源。构建期断言覆盖完整性（所有交点都有记录）与唯一写者（每字节恰一个归属方，身份除外）。

### 6.4 NFP 可替换层

NFP 在架构里是可替换层模块。v0.5.1 里程碑的实现是「等价审计 + 直通」（底座已含功能，零字节改动）。将来 NFP 升版而 fenestra 未跟进时，换成「撤销 + 再应用」实现：

1. 撤销图：NFP v0.5.1 Release 配方枚举其就地编辑位点；底座 B 相对原厂的差分给出 fenestra 总写入集；两者对交归因出「属于内嵌 NFP 的部分」（fenestra 构建回执可佐证），这些位点恢复原厂字节。
2. 新版 NFP 作为外部层，走与 spaf/card-wav 相同的规则引擎叠加。

分歧场景的成本与底座选择无关（fenestra from-stock 产物永远内嵌它当时认的 NFP 版本，乙方案同样要先撤销），甲只是把成本推迟到真出现分歧那天。归因不出的字节按反目标第 2 条处理：先分析，不猜。

### 6.5 spaf 单元换窗

事实：core_lite（1,552 B）放置在 0x401A0000，arena（7,600 B）在 0x401E4000..0x401E5DB0（`data/core-lite-hooks.json` code_begin、`tools/build_v36lite.py` ARENA_AT）。0x401A0000 是 Fenestra 核心的既有位置，r17 底座必然占用该区头部，所以 spaf 的两个单元必须换窗（R6），上游又不提供放置参数。

做法：PC 相对分支随单元整体搬家自动保持有效；需要重编码的只有两类：外部 33 钩子字与 39 span 里的 b/bl 立即数（从钩子位重算目标），单元内部的绝对引用（字面量池与 movz/movk 自引用，r31 整合处理 fork 单元时确认过这类引用的存在与改法）。core_lite 仅 1,552 B、arena 7,600 B，用反汇编器（tools/llvm-19.1.7/llvm-objdump，必要时 Ghidra）定位全部绝对引用后机械改写，改写前后做可执行差分验证（unicorn 跑单元入口链）。目标窗口在 P2 占用图里选：要求在 b/bl 量程内（钩子位到窗口 ±128 MB）、不与任何一方写入集相交、优先选用 r31 评估验证过可用的区间族（0x40A31164..0x40A40F00、0x40A4168C..0x40A50000、0x40B488D0..0x40B50000，r17 占用图重测后取用）。

### 6.6 菜单行表合成

已知重建点：fenestra r17 重建照片菜单（行 47 选 LUT）与视频菜单、设定菜单（Fenestra 主页 + 插件管理）；spaf 在照片菜单 a16 后插行并新增勾选页；card-wav 在设定菜单快门音类型行上扩项。合成机制：从原厂行表出发，按各方「新增行」声明生成单一超集表，页记录、父描述符、RAM 初始化指针三处接线统一指向合成表，行内指针按各方数据重生成。每张菜单一份合成记录，行数变化入对账表断言。照片菜单是重点：spaf 的 a16 后插行会使行号移位，必须核对 fenestra 行 47 的行号引用与索引逻辑。

### 6.7 链式 Hook（0x4032E130 族）

三方共用挂载点（r17 侧实际值以 P2 实测为准）：

- fenestra：菜单文字钩，落空出口 0x4032E134（r17 具体值待实测）。
- card-wav：`mark2_discovery_label`，落空续行 `native_text_continue = 0x4032E134`（z8cardwav/builder.py layout.ld）。
- spaf：`fx_z8_menu_text`，前像 098995d2（data/core-lite-hooks.json），落空回原厂解析。

链序按 r31 已验证模式「card-wav → fenestra → spaf → 原厂」设计，但 r17 的 fenestra 侧钩值、落空路径必须重新实测后成链，禁止照抄 r31 的链字。r31 二轮评审的教训作为设计约束：链首只写一处；每一级的落空出口必须指向下一级入口而非自成环；直通桩类位点（重做原厂序言的钩子）不得成链，否则双重压栈（r31 案例 0x40D60EC8、0x40618B84/BE0，本项目的 spaf 钩子表里同样存在 0x40D60EC8 直通桩与 ui-main-loop wait/poll 桩族，逐点按此约束处置）。

### 6.8 身份与版本

终版身份 04.06.p0（与底座一致，同版本重刷）。身份五处（0xEB29FC 版本指令、0x14EAA90 运行时身份、尾身份、模块名、CRC16）与 Build ID 0x9E060 只由本项目 identity 模块写一次，Build ID 按 fenestra 公式对整合镜像重算、最后执行。spaf 的 04.47.l1 与 card-wav 的编号写入按 R4 跳过。

## 7 已知冲突面（勘察基线，P2 逐项重求）

| 位点/区域 | 各方 | 预判 | 出处 |
|---|---|---|---|
| 0x4032E130/134 | fenestra + card-wav + spaf | R2 链式，链序见 6.7 | 三方数据文件 |
| 0x401A0000 区 | fenestra 核心占用 vs spaf core_lite | R6 换窗 | core-lite-hooks.json |
| 0x401E4000..5DB0 | spaf arena vs fenestra r17 占用待测 | P2 实测后定 R6 或直接落入 | build_v36lite.py |
| 0x403DB694、0x40D60EC8、0x403AF53C、ui-main-loop 桩族（0x403FE284/2DC、0x40401264/2B0、0x40507274 等 33 钩子逐条） | spaf vs fenestra r17 | 逐条求交，直通桩不成链 | core-lite-hooks.json |
| spaf 26 补丁位（掩码族 0x4042C044 等 12+、0x40F2CB70、入口 0x403852C4/0x40DFF688、字面量 0x40F41208/0x40F414F8、身份） | spaf vs fenestra r17 | 多数预计原厂前像可直落，身份按 R4 | patches-lite.json |
| card-wav 钩子族（0x40E3133C、0x40D23C4C、0x40F9C5CC、0x40F9CDA0、0x40F9CC64、0x40F9CFA4、0x40F9D00C、0x40E35420、0x40E35590、0x40E314A4） | card-wav vs fenestra r17（fenestra 有全双工快门音钩子，具体位点 P2 实测） | 同子系统共存，逐条求交 | z8cardwav/builder.py |
| 0x401680E8 BSS | card-wav +8,192 vs fenestra | R3 加法合成 | builder.py |
| 0x44F6C000 单元区 | card-wav 单元与表，位于原厂 MAIN 之后（文件偏移 0x4E0C000，实测布局：3 字节对齐衬 + 表区 + 零衬 + 约 19.6 KB 代码单元） | **已决（用户拍板，2026-12-08）**：单元与表保持原位不动，终版包为变长容器（+48,568 B），最终重封用 card-wav 自带 `z8cardwav.stack.pack`。fenestra 底座写入全部在 MAIN 之内，该区无占用冲突，R6 换窗不适用于 card-wav。容器格式风险由第 8 节「最终整合包整体引导冒烟」作门禁 | z8cardwav/builder.py |
| 照片菜单行表 | fenestra 行 47 + spaf a16 插行 | R5 合成（6.6） | 两方文档 |
| 设定菜单快门音类型行 | card-wav 扩项 vs fenestra 设定菜单行 | R5 合成 | 两方文档 |
| 字符串 id 空间 | spaf message3137 族 vs fenestra r17 字符串分配 | **已确证冲突**：NFP v0.5.1 自身源码就把第一个新增字符串 id 定为 3137，底座内嵌 NFP 后 3137 已被占用，spaf 标题查询必撞（r31 整合实机翻车同款）。处置：我们的合成器对 spaf 数据做二进制改写，把标题 id 迁到审计确认空闲的 id（r31 先例 0xC41→0xCB3），改写属数据变换，不动上游仓库 | spaf 数据文件 + r31 验证文档 |
| DS 0xA03D49D08/0C | spaf 掩码载体 | 与各方 DS 字段求交，预期零交 | spaf 合并文档 |
| 持久化存储 | fenestra 卡文件 FENESTRA/*.CFG、card-wav M2SND0/1.CFG、spaf 掩码字（DS 组 0x0A 条目 0 的银行 1 存储） | 三种载体互不相交，验证共存 | 各方文档 |

## 8 验证策略

离线（每次构建自动跑）：

1. 对账表覆盖断言：交点全有处置，每字节唯一归属（身份除外）。
2. 前像断言：全部写入命中期望前像。
3. 窗口外字节为零：整合镜像相对底座 B 的差分必须精确等于 spaf 层 + card-wav 层 + 身份层的并集。
4. RAM 别名普查与 DS 静态全像复跑。
5. 单元测试：规则引擎、换窗重编码（搬前搬后执行等价，unicorn）、行表合成。
6. 两次独立构建逐字节一致（冻结）。

仿真（z8-qemu）：

1. 引导冒烟：208 项检查、零 panic、零未知外设、干净退出（沿用主仓既定规程）。**最终整合包（变长容器）必须整体作为引导输入**，这一步同时是容器格式的门禁：包结构或模块长度字段有错，引导当场失败。
2. 拍摄就绪 + 拍照 + 录短片的最小功能冒烟。
3. 交互核验：方案先报用户，确认后由用户经 web 控制端口操作，或用确认过的固定按键序列。覆盖：fenestra 主菜单可达、spaf 勾选页与单点框行为、card-wav 快门音类型行与 CUS 标签显示。

真机（用户决定节奏，分阶段，先过第 0 步问询：同版本重刷与降级经验、回退版本确认）。

## 9 许可与分发姿态

fenestra 为 CC BY-NC-SA 系（其 PUBLICATION.json 记载容纳 GPL 载荷的既有模式）；spaf 为 GPL-3.0；NFP 与 card-wav 以各自 NOTICE 为准（card-wav 上游为 s3lemming/z9-firmware-patch 线）。本项目自有代码不复制上游代码，只读取数据与调用构建器，许可可自选。整合固件是多方载荷的合成物：默认仅限自用，产物与中间镜像不入 git、不公开分发。将来若要分发，先做一次完整的许可合规评审。

## 10 风险与不确定项

1. fenestra r17 的实机验证状态以其 README 与 PUBLICATION.json 记载为准，P0 时核实入档（r7 为 `physical_camera_verified = false`，r17 带验证回执提交但状态待读）。整合件继承底座风险，真机验证分阶段不可省。
2. spaf v36-lite 作者自报原厂基底实机验证过，但我们的再定位应用改变了其前像语境，需仿真与真机双验。
3. card-wav v0.1.1 上游自报「本独立配方未做完整 QEMU 或实机验证」。用户判断其变长容器格式已经其上游谱系（NFP 04.23 卡内 WAV 实现）验证过、风险可控（2026-12-08 拍板）。残余风险由最终整合包整体引导冒烟兜底；真机阶段把「变长包刷入与回退」列为第一阶段专项。
4. 0x4032E130 链在 r17 上的语义必须重推（r31 二轮评审在该位点族发现过成环、双重压栈、无限递归三类隐性错误）。
5. spaf 单元内部绝对引用的枚举依赖反汇编质量，漏一处即运行期跳飞。对策：搬前搬后 unicorn 执行等价测试 + 仿真冒烟兜底。
6. 菜单行表合成是历来最容易出错的部分（r31 实机才暴露的 3137 标题撞车即此类）。对策：字符串 id 与行号引用专项审计 + 人工核验清单。
7. fenestra r17 侧钩子全集是否有现成回执待 P0 核实（r31 线有 stage1-ranges.json 先例），缺则纯靠差分归因。

## 11 留给实施者的部分

1. `rules/reconciliation.json` 的具体条目（P2 求交产出）。
2. spaf 两个单元的换窗目标地址与重编码细节（P2 占用图产出）。
3. 0x4032E130 链的最终链字（P0 底座实测后设计）。
4. 菜单行表合成的具体接线（P2 行表清点产出）。
5. NFP 等价审计的逐组核对清单执行结果。
6. z8-qemu 冒烟用例与人工核验清单（按 AGENTS.md 先报方案）。

## 12 决策记录与开放问题

已定案：

1. 方案甲：用户拍板（2026-12-08）。
2. NFP 整合语义（等价审计 + 直通，分歧时层替换）：用户知悉并认可（2026-12-08 问答）。
3. 身份 04.06.p0：设计默认（同版本重刷），用户未提出异议，可在实施前推翻。
3. NFP 预编译单元取自 v0.5.1 Release 资产 toolkit.zip（用户需求第 2 条「二进制产物」分支的适用），哈希双校验：依用户需求自答（2026-12-08）。
4. spaf 用 v36-lite（最新 Release，无 Fenestra 运行时）：设计定案。v35 内嵌 Fenestra 运行时，与底座的全 Fenestra 冲突，不用。
5. 工具子模块三个（z8-qemu、refs/z8-qemu-ycx81、nikon-fw-key-tool）：实施者定案，仅作工具用途。
6. 子模块按提交哈希固定（本地 fenestra tag 陈旧陷阱，见第 4 节）：实施者定案。
7. spaf 标题 id 3137 冲突已确证，由我们的合成器做二进制 id 迁移：实施者定案（r31 同款先例）。**硬要求（用户 2026-12-08 批准时指示）**：id 迁移前必须全面枚举该 id 的全部使用位置与影响范围，禁止漏改——r31 整合的返工先例（fork 侧修复需五触点同步才通过）证明只改显性触点必然返工。做法：对 3137 做全量交叉索引（spaf 侧 core_lite 与 arena 的字面量/立即数扫描、33 钩子与 39 span 的编码值扫描、底座字符串表与全部菜单数据对该 id 的引用扫描、行表与页数据里的 id 引用扫描），产出触点清单入档；迁移后对清单逐点回归比对，并以「旧 id 在整合镜像中零残留、新 id 唯一归属 spaf 标题」作为构建期断言。
8. 交付与验证范围（实施者默认，用户可推翻）：交付物是固件本体；fenestra 的 6 个卡上文件（5 个 `.wlm` 插件 + `STARTUP-Z8.0`，固定于子模块内 `research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/`，from-stock 构建器不产出）作为部署步骤整理与哈希入档，随文档交付；z8-qemu 冒烟覆盖引导、fenestra 主菜单可达（防我方编辑误伤底座功能）、spaf 菜单与勾选、card-wav 类型行；`ZF_GRAIN.BIN`（需用户从 Zf 固件自提）明确不在范围内，颗粒功能不列入验证清单。

9. 终版包为变长容器（甲二）：用户拍板（2026-12-08）。理由：card-wav 的变长容器格式已经其上游谱系（NFP 04.23 卡内 WAV 实现）验证过，风险可控，且此路工作量最小。实施要点：card-wav 单元与三张表保持原位（0x44F6C000 起，MAIN 之外），最终重封用其自带 `z8cardwav.stack.pack`；最终整合包整体作为 z8-qemu 引导输入作容器格式门禁；真机第一阶段把变长包刷入与回退列为专项。
10. fenestra 底座取 r17（tag v71.7-r17，提交 fe56c7e）：用户拍板（2026-12-08）。同属上游钉死的版本化 tag（非移动分支头），含 r8 到 r17 的实际修复（待机唤醒意外关机、NVRAM 设置丢失等）。GitHub Release 页面唯一 Release 为 V71.7-r7，用户知悉此差异并选择 r17。

原开放问题一（包长度）与开放问题二（底座版本）已由上述第 9、10 条决议关闭。曾考虑过的备选与取舍：甲一（原厂长度 + card-wav 换窗）因工作量更大被否决，其真机容器形态稳健性由门禁冒烟与分阶段真机验证补偿；r7 因底座较旧带已知缺陷被否决。

## 13 升级协议（P5）

任一上游出新版时，按此协议升级，全程不改动上游：

1. 钉新版：子模块移到新 Release tag / 新 tag 的提交哈希，记录进 BASELINE.md（仓、tag、哈希、日期）。
2. 重收取：重跑 P1，收取新版写入集，与旧版写入集求差，得到「上游本次改了哪些位点」。
3. 重审计：差集进 P2 交叉分析。新交点若无对账记录，构建失败并指名位点（机械防线，见 6.3）。老交点若上游行为变化，对应对账条目升级为待定，人工重审。
4. 再冻结：P3/P4 重跑，两次构建逐字节一致后更新冻结哈希与验证回执。
5. NFP 特例（层替换）：fenestra 未跟进 NFP 新版时，按 6.4 节撤销图恢复原厂字节，再把新版 NFP 作为外部层走规则引擎叠加。
6. 协议形态：以上步骤全部落在 P1/P2/P3 的既有工具里，升级即「换钉、重跑、审差集」，不另做独立工具。

## 14 实施差异（2026-12-10 补记）

本节记录实施结果与上面设计文本不一致的地方，以及独立评审后的处置决定。设计正文
保持原样不改。

| 设计条目 | 实施结果 |
|---|---|
| 6.3 R3 数值合成 | 规则引擎没有实现加法合成的代码路径。card-wav 的 BSS 字段因底座未触碰而按前像匹配直接落地；该位点若出现字节冲突，构建以 mixed rulings 失败。用户决定本轮不实现 |
| 6.5 spaf 单元换窗 | 已完成。窗口是原厂代码段末尾零区里的 0x40A32000 起；靠底座把启动拷贝终点设为 0x40C00000 进入 RAM，compose 构建期断言拷贝终点不低于单元与跳板的最高地址 |
| 6.6 菜单行表合成（R5） | 不需要合成。两张行表分属两个菜单，spaf 的菜单资产与 fenestra 零交叠，逐字节直落 |
| 6.7 链序 | 实际链序是 card-wav、spaf、fenestra（不是 6.7 设想的 card-wav、fenestra、spaf）。spaf 入口带栈帧，落空时经 8 条指令的解栈跳板恢复参数再进 fenestra |
| 6.8 身份五处 | 实际六处：多出模块末尾 13 字节横幅 `Ver.04.06.p0\0`（card-wav 追加单元带入上游横幅，identity 终写覆盖） |
| P2 第 3 项 RAM 别名普查 | 初版没有实现，2026-12-10 补成代码（`src/z8aio/audit/ramalias.py`）：列出各层落在初始化数据段别名窗口内的写入、检查自有代码不落窗口、报出跨层交叉引用。当前终版镜像的交叉引用为 0 |
| P2 第 4 项 DS 静态全像 | 2026-12-10 改成区域比对，并更正了 RAM 指针窗口（原写法比实际地址低 8 位，审计此前认不出任何真实指针） |
| P2 第 5 项 字符串 id 空间 | spaf 标题 id 最终是 0xFAD，card-wav 标签 id 是 0xFAE 到 0xFC2。原取值 0xCB7 与 0xEBA 到 0xECE 落在 fenestra 模块页里会被界面请求，见 `docs/analysis/chain-0x4032e130.md` 第二节 |
| P3 对账覆盖与单写者断言 | 初版只在测试里执行，2026-12-10 起由 compose 每次构建执行 |
| 3.4 依赖 | keystone-engine 保留。fenestra 的 from-stock-v71r7/build.py 第 348 行无条件调用伴生仓的 z8_orientation_unlock.build_plan，该函数在运行时 `from keystone import Ks` 组装补丁指令。底座重建（build/base-r17 不存在时）需要它，不能从 pyproject.toml 删除 |
| 非目标 2（不新增本项目自有的相机功能） | 新增了 3 段常驻代码，都是整合胶水，不是相机功能：链解栈跳板（32 B）、N-RAW 等价点跳板（40 B）、Live 录音保护跳板（36 B）。最后一段让 card-wav 在 fenestra 接管快门声期间不替换回调，恢复 fenestra 自身的行为 |

已知限制（接受现状）：

- 原厂 A/B 设置银行切换后 spaf 的侦测勾选可能丢失。spaf 上游没有处理银行切换，
  也没有测试（`docs/05-known-issues.md` 第 4 条，原文是 may lose the mask）。原厂的
  银行复制是按 DS 条目逐项进行的，走三张固定清单；spaf 的掩码字在 0x0A 组条目 0
  的银行 1 存储里，三张清单都不含 0x0A 组，复制不会写它。除清单复制外是否还有
  代码写这个条目的银行 1 存储，没有查清，运行期也没有验证。
- 底座的 N-RAW 处理器 0x40951510 在终版里没有入口（原挂点落在 spaf 的 AF blob 内，
  行为由拷贝到 0x40A36000 的跳板恢复）；spaf core 除链入口 0x40A32040 以外的入口
  都是不可达代码（对应的 spaf 钩子按对账表跳过）。
- 原厂「重设全部设置」是否清掉 spaf 掩码字，spaf 上游没有测试。
