# z8-extended C 4.71 × NFP v0.5.2 整合设计方案

日期：2026-12-20。状态：草稿，等待构建者检查和用户批准。改动基线：worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/z8-extended-integration`，分支 `feat/z8-extended-integration`，从 `main` 的提交 `7b2b76d` 拉出。

事实依据是三份只读调查报告和一轮试构建，路径见附录 A。本文引用 z8-extended 的文件与行号以提交 `98047ab` 为准，NikonFirmwarePatch（下称 NFP）以 `b01d1a6`（tag `v0.5.2`）为准，ModFusion 以 `7b2b76d` 为准。

本设计覆盖开发侧的构建、审计、发布物、图形界面数据和文档，并给出模拟器与真机验证的方案。它不修改任何上游项目的源码。

## 1. 目标与边界

### 1.1 目标

把 Z8 ModFusion 的底座从 fenestra-z8 V71.7-r32 换成 YCX81/z8-extended 的 C 4.71（内部身份 `04.71.p2`，提交 `98047ab`），把 NFP 从 v0.5.1 升到 v0.5.2，并让 ModFusion 自己的三层在新底座上继续工作。

- `compose()` 产出合成镜像，全部构建期审计通过。
- 三层功能保持：7 类对焦优化模型（5 类主体识别加 2 类自动模式对象分类，1920 种组合）、单点主体侦测（含默认全开）、存储卡自定义快门音（含 Live 录音保护与连拍修复）。
- 发布侧产物重新生成：预编译补丁、组合表、图形界面数据目录。
- 通过 z8-qemu 自动化冒烟。交互核验与真机验证由用户执行。

### 1.2 非目标

- 不升级 z8-qemu 仿真器。仿真器引导不了新底座时单独立项（见 7.2 的 U1）。
- 不移植在途分支 `feat/nfp-v0.5.2-migration` 的语义扫描引擎和版本目录（见 3.5）。
- 不恢复 NFP v0.5.2 的 About NFP 页面（见 1.5 的 C2）。
- 不实施 C40/C140。那份设计等的底座由本设计交付，它的实施另行安排。
- 本设计不包含向上游反馈。是否反馈由用户决定。

### 1.3 失败条件

- 为了让构建通过而放宽任何审计、测试或验收规则。
- 修改 `refs/` 下任何上游检出，或修改 `build/inputs/` 里的上游工具包。
- 新底座在本机两次构建的结果不一致，却继续往下做。
- 把 z8-extended 声明占用的区用于 ModFusion 自己的单元。这些区包括 `compat/nfp/apply_nfp.py:102-122` 的禁改表（例如 `0x40A06000..0x40A10000` 的保留区）、9 个 `reserve_*` 扩展区和各模块的 bank。
- 把 NFP 的私有状态页用于 ModFusion 自己的单元。
- 组合表里任何一个非原厂 QData 组合没有带上对应的 CRC 修正。
- 未经用户确认就要求刷入真机，或把没有验证的功能写成已验证。

### 1.4 用户已决定的事项（2026-12-20）

| 编号 | 决定 |
|---|---|
| D1 | 新 worktree 从 `main` 拉分支 |
| D2 | QData 与副路高清加速的冲突按组合修正 CRC 解决（见 4.6） |
| D3 | NFP v0.5.2 以先产出并固定的重定位 bundle 进入底座，底座用 z8-extended 的 `--with-nfp-bundle` 参数构建（见 4.2、4.3） |
| D4 | 中文字体用联网下载的 TrueType 轮廓字体，不用微软雅黑（见 4.3） |

### 1.5 设计者的主张（用户可以改）

| 编号 | 主张 | 理由 |
|---|---|---|
| C1 | 固件身份改为 `05.02.p1`。第一回退包的身份是 `05.02.p0` | 底座换了项目，NFP 升了版本，与 r32 那次只换小版本不同 |
| C2 | About NFP 页面第一版不恢复。NFP 的署名请求改由图形界面的「组件与许可」页和发布说明满足 | z8-extended 把设定菜单第 0 行给了自己的扩展菜单，并剔除了 About 的 6 个窗口。恢复它要重做页面数据、语言表和两处钩子的串链，是独立的一项工作 |
| C3 | 图形界面继续创建 `FENESTRA` 目录。用户指南说明 `FWEXT` 是上游的新目录名 | 内嵌的 Nikon Slot Manager 只认 `FENESTRA`（上游最新版仍无 `FWEXT`）。z8-extended 对只有 `FENESTRA` 的卡把全部路径改写到该目录（`core/runtime/cardslot/paths.h:52-83`） |
| C4 | 子模块 `refs/fenestra-z8` 和 `refs/z8-qemu-ycx81` 从仓库移除，新增 `refs/z8-extended` | 后者只是 fenestra 构建器的伴生仓。BASELINE.md 保留历史记录 |
| C5 | ModFusion 自己的单元和跳板全部放进 MAIN 尾部追加区的扩展页（见 4.4） | 新底座在引导拷贝终点以下没有一页无主的零区（见 2.2） |
| C6 | 底座按上游默认身份 `04.71.p2` 构建，`05.02.p1` 由身份层在底座之后写入 | 与 r32 的做法一致，底座保持与上游默认构建可比 |
| C7 | NFP 等价审计改为 NFP 窗口完整性审计（见 4.7） | z8-extended 重定位了 NFP 的地址，参照包的逐字节对照不再成立 |
| C8 | 实施按第 8 章的九个关卡推进，每个关卡有书面的通过标准 | 与 r32 整合的先例一致 |
| C9 | 图形界面版本改为 `v1.2.0`，命令行套件版本改为 `1.3.0` | 功能清单、许可和固件都变了 |
| C10 | 语义扫描引擎和版本目录不在本次移植 | 它们的参考数据按 r32 写死，换底座后要全部重建，单独安排更清楚 |

## 2. 现状与差距

### 2.1 现在怎么工作

`compose()`（`src/z8aio/compose.py:473-792`）先调 `reproduce_base()`，用 fenestra-z8 的 from-stock 构建器生成 r32 底座（内含 NFP v0.5.1），再把底座与原厂 MAIN 的差异登记为 `fenestra` 写入集。之后的步骤依次是：spaf 收取与换窗、extbank 修复、card-wav 收取、三方文本链、N-RAW 跳板、默认全开跳板、镜像增长、新 id 审计、Live 录音保护、连拍修复、7 类模型、身份终写、对账审计、重封。

自有单元和跳板放在底座的空闲窗口 `0x40A32000..0x40A40F00`。MAIN 在原厂长度之后追加 48,568 字节，内容来自 card-wav 构建器。

### 2.2 新底座的事实

来源与状态。z8-extended 是全新的代码库，共 51 个提交，GPL-3.0-only，部分模块是按洁净室方式重写的。它没有 GitHub Release，没有 tag。仓库里没有 C 4.71 经真机验证的陈述，回执里的 `physical_camera_verified` 都是 false（`core/font-cjk/patch_v68.py:201`）。

构建。入口是 `build.py`，核心函数是 `core.pipeline.builder.run_build()`。它从原厂 `Z_8_0311.bin` 构建，产物与原厂等长：MAIN 81,807,709 字节，升级包 99,051,117 字节。`--version` 和 `--tag` 只受正则约束。工具链要求 clang 21（只查主版本）和 ld.lld、llvm-nm、llvm-objcopy、llvm-objdump、llvm-readelf，Python 依赖 keystone-engine，NFP 重定位需要 capstone，可变字体需要 fonttools。仓库里没有写死的最终产物哈希。代码里没有时间戳、随机数或路径写入产物。

NFP 兼容层。`--with-nfp` 接受 NFP 的源码检出，用 `git archive` 导出 tag `v0.5.2`，用 PATH 上的 `clang` 把 29 个单元逐个重新汇编并要求与上游 `compiled.json` 逐字节一致，再重定位 17 个区、串联 6 个共享位点、剔除 About NFP，产出 bundle 目录（`manifest.json` 加 `v050_bundle.bin`）。`--with-nfp-bundle` 直接使用这个目录，不再编译上游。NFP 的内容全部在 `0x40B50000` 以下。

本机构建的事实（试构建，2026-12-20）：

- `--with-nfp` 原样运行会失败。本机是 Ubuntu clang 21.1.8，上游单元是 Apple clang 21.0.0 编的，C 单元 `pixelshift` 多出 32 字节（`compat/nfp/relocate_nfp.py:321` 断言）。汇编单元逐个通过。
- 3 个 C 单元（`precapture`、`pixelshift`、`pixelshift-af`）不被重定位。给它们改用上游 Release 工具包里的预编译字节后，重定位全程通过：29 个单元核对通过，未重定位合成与上游 1592 条补丁逐条一致，四路审计 PASS，上游契约 PASS（加载器终点 `0x40B50000`，每语言 3264 项）。
- 完整构建两遍都成功，每遍约 38 秒，两遍逐字节一致。MAIN SHA-256 `6e842be40127a05a5b51b7dce873226a3a0c2e4343d97c82dc5583e07e467067`，升级包 SHA-256 `78764f24af9a6360d3defecc9bec1c37510dcf7080d5589f9e4a5d83d40575c7`，Build ID `0x99ad0473`。这些值来自带导入钩子的 `--with-nfp` 路径，只作参照。正式值以实施时用 `--with-nfp-bundle` 路径的双跑为准。
- 字体。z8-extended 的字体解析器只认 TrueType 轮廓（需要 `loca` 表，`core/font-cjk/build_cjk_hif.py:215`）。它自动选中的 `NotoSansCJK-Regular.ttc` 是 CFF 轮廓，构建失败。按 D4 下载 `NotoSansSC[wght].ttf`（17,772,300 字节，SHA-256 `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`，OFL 1.1），它是 z8-extended 文档推荐的来源（`build_cjk_hif.py:7-8`），构建时实例化到 wght=380。

底座镜像的实像核对（附录 B 的脚本）：

- 底座与原厂相差 2,822,758 字节（3.45%），分布在 344 段里。
- ModFusion 依赖的原厂位点在新底座上仍是原厂字节：card-wav 的 10 个位点、连拍修复的 `0x40F9D06C`、BSS 尺寸字段 `0x401680E8`、标签分类表、spaf 自身的数据位点、extbank 的 4 个位点、默认全开用的两个开关位表。
- 7 段模型体和 PCNNP 描述表与原厂逐字节相同。
- MAIN 尾部 48,568 字节里，除尾部身份 8 字节外与原厂相同。
- 文本链首 `0x4032E130` 由 z8-extended 钩到 `live_ui_menu_text`（`0x401EE070`），落空出口在 `0x401FDD84` 跳回原厂续行 `0x4032E134`。它处理的 id 区间是 `0x1F40..0x1F4A` 和 `0x1F50..0x1F6F`，与 r32 相同。
- NFP 的 Q3 重映射处理器仍在 `0x40951510`，10 条指令与 r32 逐条相同，位点 `0x40F3E78C` 仍是 `b 0x40951510`。
- Live 运行时的两个函数在符号表里：`runtime` 在 `0x4019F020`（与 r32 相同），`wanted` 在 `0x4019FB0C`（r32 是 `0x4019FB10`）。它们是局部符号，地址由 `stage1/payload.elf` 给出。
- 引导拷贝终点是 `0x40C00000`。
- 拷贝终点以下按页对齐的零区共 164 KiB，每一页都有主：各 bank 内部的空余、NFP 的 6 个私有状态页、NFP 语言表内部的空项、z8-extended 的 `0x40A06000..0x40A10000` 保留区和 `reserve_slot_a`。没有一页可以给 ModFusion 用。

NFP v0.5.2 的变化。功能组仍是四个。编译单元从 20 个增到 29 个。`precapture` 写入函数移到 `0x409F32AC`。新增 About NFP 页面，钩在 `0x403AF654` 和 `0x403DB694`。不裁切 RAW 钩在 `0x404CC4C8` 和 `0x404D3128`。NFP 自身没有重定位表。NFP 的 NOTICE 新增一条请求：再分发修改版时保留机内的 About NFP 页面。

### 2.3 差距清单

| 项 | r32 上的现状 | 新底座上的事实 | 影响 |
|---|---|---|---|
| 底座来源 | fenestra 的 from-stock 构建器，带写死的期望哈希 | z8-extended 的 `build.py`，没有上游参照哈希，`--with-nfp` 在本机不能原样运行 | 底座生产重写，复现门禁改为本机双跑一致 |
| 自有单元的窗口 | `0x40A32000..0x40A40F00` 空闲 | 该区被 z8-extended 的 `af_r113` 占用，别处无无主零区 | 落位改为尾部追加区（C5） |
| Live 录音保护 | 调 `0x4019F020` 与 `0x4019FB10` | `wanted` 移到 `0x4019FB0C` | 改一个常量，加符号表核对 |
| N-RAW 跳板 | 处理器 `0x40951510`，跳板 `0x40A36000` | 处理器与位点不变 | 只换跳板地址 |
| 文本链 | 处理器 `0x401EC618`，落空出口 `0x401FDD80` | 处理器 `0x401EE070`，落空出口 `0x401FDD84` | 现有从底座字节推导的代码不变，只改核对常量 |
| 菜单窗口核对 | 要求底座在 `0x403DB694` 起 64 字节等于原厂 | z8-extended 钩住了 `0x403DB694` | 规则改为 4.7 的说法 |
| 字符串 id 申报 | NFP 为 3137 到 3249 | NFP v0.5.2 去掉 About 后的区间待盘点，z8-extended 的区间待盘点 | 更新申报并盘点 |
| NFP 等价审计 | 对 v0.5.1 参照包逐位点 | NFP 地址已被重定位 | 改为窗口完整性审计（C7） |
| QData 模型层 | 直接覆盖原厂载荷 | z8-extended 的副路高清加速恢复原厂 QData 时核对写死的 CRC | 按组合修正 CRC（D2） |
| 子模块 | fenestra-z8、z8-qemu-ycx81 | 不再需要 | 替换（C4） |
| 许可 | fenestra-z8 为 CC BY-NC-SA 4.0 | z8-extended 为 GPL-3.0-only，带署名条款 | 文档与图形界面的许可清单更新 |
| 卡目录 | `FENESTRA` | 上游首选 `FWEXT`，兼容 `FENESTRA` | 图形界面保持 `FENESTRA`（C3） |
| 中文字体 | 宿主机微软雅黑 | 不用微软雅黑，改用 Noto Sans SC 可变字体 | 记录字体哈希，加入 fonttools 依赖核对 |

## 3. 方案比较

### 3.1 NFP 进入底座的方式

- 做法 A：`reproduce_base()` 在同一进程里运行 z8-extended 的 `build.py --with-nfp`，带 C 单元的导入钩子。代码最少。钩子混在每次底座构建里，没有可以单独审查的中间产物。
- 做法 B（选定，D3）：一个独立的步骤产出重定位后的 bundle 目录并固定哈希，钩子只出现在这一步。底座用上游文档里的 `--with-nfp-bundle` 参数构建。bundle 是明确的中间物，带有上游自己的回执。上游改动时只需重做这一步。

### 3.2 自有单元的落位

- 做法 A：沿用底座空闲窗口机制，在 `free_windows()` 里另选一窗。新底座没有无主的零区。`0x40A06000..0x40A10000` 在 z8-extended 的禁改表里登记为保留区，各 `reserve_*` 是上游的扩展区。排除。
- 做法 B（选定，C5）：把自有单元和跳板放进 MAIN 尾部追加区的扩展页。追加区由 card-wav 层独占，ModFusion 对它有全部决定权。card-wav 的代码单元已经在追加区里原地执行，并在真机上验证过（04.06.p0 起）。
- 做法 C：放进原厂镜像里拷贝终点以上的其他零区（例如 `0x412A4000..0x41601000`）。这些区在原厂里的用途不明，没有证据说明运行时没有人往那里装载东西。排除。

做法 B 成立的前提是自有单元运行时不写自身。spaf 的 `core_lite.bin`（1,552 字节）和 `arena_v35.bin`（7,600 字节）反汇编后没有任何以自身地址为目标的存储指令，也没有指向自身的绝对字面量。上游把它们放在 `0x401A0000` 和 `0x401E4000`，这两处不在引导拷贝的范围内（拷贝从 `0x40200000` 起）。五组跳板都只含代码。实施时把这项核对写成审计（见 4.7）。

### 3.3 QData 冲突的处理

- 做法 A（选定，D2）：非原厂 QData 的组合同时改写底座里的 4 条指令。
- 做法 B：新底座上两类 QData 默认选原厂。默认用户失去 05.01 起默认启用的优化，选了优化版又放 `M1U480.BIN` 的用户仍会遇到问题。
- 做法 C：去掉两类 QData。少一项已真机验证的功能。

### 3.4 NFP 等价审计

- 做法 A（选定，C7）：NFP 窗口完整性审计。底座构建时 z8-extended 已经证明 bundle 里的 NFP 与上游一致（未重定位合成逐条一致、四路审计、上游契约）。ModFusion 只需证明自己的层没有改动 NFP 的窗口，除非对账表里有处置。
- 做法 B：继续对 NFP 参照包逐位点比较。地址已经被重定位，比较没有意义。排除。

### 3.5 在途分支的取舍

在途分支 `feat/nfp-v0.5.2-migration` 的 18 个任务只有第 2 个有代码。它的语义扫描引擎（`src/z8aio/semantic/` 的引擎部分）和版本目录（`upstreams.py`、`inventory.py`）不依赖 fenestra。围绕 fenestra 构建器的模块（`fenestra_runner.py`、`nfp_stage0.py`、`nfp_profile.py`、`base_build_entry.py`）换底座后失效。参考数据按 r32 写死。

决定（D1、C10）：从 `main` 起分支。语义扫描引擎和版本目录以后单独移植，移植时按新底座重建参考数据。

### 3.6 被排除的做法

- 修改 z8-extended 的源码，让它直接使用预编译的 C 单元。违反不改上游源码的原则。
- 等上游修复 `--with-nfp` 的工具链问题。没有时间表。
- 把在途分支的 NFP 重定位方案搬过来。它的重定位表按 fenestra 的布局写，对 z8-extended 的 62 个区不适用。
- 在 `feat/modfusion-next` 的架构上重做合成。那是实验分支，现有流水线仍然可用。

## 4. 总体方案

### 4.1 仓库与子模块

| 子模块 | 变化 | 固定到 |
|---|---|---|
| `refs/z8-extended` | 新增，`https://github.com/YCX81/z8-extended.git` | `98047ab59787527a43d4fdf0adfa7e3c8e32aec8` |
| `refs/NikonFirmwarePatch` | 从 v0.5.1 升级 | `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf`（tag `v0.5.2`） |
| `refs/fenestra-z8` | 移除 | 无 |
| `refs/z8-qemu-ycx81` | 移除 | 无 |
| 其余六个 | 不变 | 见 BASELINE.md |

worktree 的环境按在途分支计划的第 1 任务做：`tools/` 只放 `env.sh` 和指向主检出三个 LLVM 目录的软链接，`build/inputs/` 的原厂固件解包产物、NFP 工具包、字体和 LUT 包从主检出复制，`.venv` 用 `uv sync` 新建。z8-qemu 的 `.local/` 怎么提供给 worktree，在实施时只读查看在途 worktree 的实际布局后照做。

### 4.2 NFP bundle 步骤

新模块 `src/z8aio/z8ext_nfp.py`，函数 `build_nfp_bundle()`。

输入：

- NFP 的 git 检出 `refs/NikonFirmwarePatch`，必须有 tag `v0.5.2` 和 `v0.4.0`。z8-extended 用 `git archive` 导出，不检出任何分支。
- 上游 Release 工具包 `build/inputs/NikonFirmwarePatch-v0.5.2-toolkit.zip`（1,108,747 字节，SHA-256 `07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5`），解压在 `build/inputs/nfp-v0.5.2/NikonFirmwarePatch-v0.5.2/`。只有它的 3 个 C 单元预编译文件被读取。
- 原厂 MAIN（`fixtures.ensure_stock_main()`）。

做法：

1. 核对工具包的 SHA-256 与 Release 的 `SHA256SUMS.txt`。
2. 在子进程里装入 C 单元导入钩子（新模块 `src/z8aio/z8ext_c_units.py`），钩子只拦截 `patches.z8patch.compiled` 的 `compile_unit`。对 3 个 C 单元，钩子返回工具包里的预编译字节，条件是三件事都成立：工具包的 `compiled.json` 与 git 导出的一致，源码哈希与配方一致，字节数和 SHA-256 与 `compiled.json` 一致。汇编单元仍由上游代码编译和核对。上游文件一个不改。
3. 按 z8-extended 加载 `relocate_nfp.py` 的方式加载它，调用 `build_relocated_bundle(upstream_repo, stock_main, out_dir)`。
4. 把输出目录保存到 `build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2/`，连同上游回执（未重定位合成一致的条数、四路审计的结果、契约结果、三个串链钩子）。

验收：

- bundle 的 `v050_bundle.bin` 和 `manifest.json` 的 SHA-256 写进模块常量，测试核对。试构建的值是 `792436d1b83aade12d89abcc772a91dc45c50f67625b649923885392c4ea5d26` 和 `0048cd7cb0233654911747c6ff6271094b102f32fcc5788ca39a62c720159a3e`，正式值以实施时的产出为准。
- 两次产出逐字节相同。`manifest.json` 记录编译器版本字符串，所以工具链必须固定（见 4.3）。
- bundle 目录已存在且哈希相符时直接复用，不相符就停止，不覆盖。

不提交到 git。它能在约 20 秒内从固定的输入重建，内容含 NFP 的代码字节。

### 4.3 底座构建步骤

`src/z8aio/base.py` 改写，函数名 `reproduce_base()` 不变。

命令行固定如下（路径相对仓库根）：

```text
<.venv 的 python> -B refs/z8-extended/build.py
  --stock <原厂 Z_8_0311.bin> --output-dir build/base-z8ext-c471
  --profile full --with-nfp-bundle build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2
  --version 04.71 --tag p2
  --live-clang tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin/clang-21
  --movie-clang tools/llvm-18.1.8-noble/usr/lib/llvm-18/bin/clang-18
  --llvm-bin tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin
  --font build/inputs/fonts/NotoSansSC[wght].ttf
```

规则：

- 工作目录是 `refs/z8-extended`，环境由 `env.py` 提供。PATH 的第一位是 LLVM 21 的 bin 目录，NFP 的汇编单元用它的 `clang`。
- 字体文件和它的 `OFL.txt` 放在 `build/inputs/fonts/`，哈希记入 BASELINE.md。它是 SIL OFL 1.1 许可的字体，光栅化后的字形随固件分发时保留许可声明。
- 产物是 `main.main`、`Z_8_0471.bin`、`manifest.json` 和各阶段文件。输出目录已有产物且哈希相符时复用。
- 复现门禁：连续构建两次，MAIN、升级包和三个阶段文件的哈希都相同，才把 MAIN 哈希、升级包哈希和 Build ID 写进 `base.py` 的常量和 BASELINE.md。BASELINE.md 写明上游没有发布参照哈希，这些值是本机双跑一致的记录。
- 从 `stage1/payload.elf` 用 `llvm-nm` 读出 `runtime` 和 `wanted` 的地址，与常量表核对（`0x4019F020`、`0x4019FB0C`）。不相符就停止，要求先重新核对语义（见 4.5 的 5c）。
- 对底座做形态断言，任何一条不成立就停止：`0x4032E130` 是指向 `0x401EE070` 的 `b`，`0x401FDD84` 是指向 `0x4032E134` 的 `b`，`0x40F3E78C` 是指向 `0x40951510` 的 `b`，`0x40951510` 起的 10 条指令与 `nraw.py` 的形态表一致，4.6 的 4 条指令等于原厂常量的编码。

旧的 `build/base-r17`、`base-r31`、`base-r32` 目录保持原样。

### 4.4 尾部追加区的布局

合成 MAIN 的尾部如下。card-wav 追加区去掉它末尾的 13 字节横幅，补零到页边界，接 4 页自有单元，最后写 13 字节横幅。

| VA | 内容 | 大小 |
|---|---|---|
| `0x44F6495D..0x44F70708` | card-wav 追加区（表区和代码单元），与现在相同 | 48,555 字节 |
| `0x44F70708..0x44F71000` | 零填充 | 2,296 字节 |
| `0x44F71000..0x44F72000` | 页 A：spaf core 在 +0x000（1,552 字节），链跳板在 +0x800（32 字节），N-RAW 跳板在 +0x840（40 字节），Live 录音保护跳板在 +0x880（36 字节） | 4,096 字节 |
| `0x44F72000..0x44F74000` | 页 B、C：spaf arena（7,600 字节） | 8,192 字节 |
| `0x44F74000..0x44F75000` | 页 D：默认全开跳板在 +0x000（192 字节），连拍修复跳板在 +0x200、+0x240、+0x280（止于 +0x2C0） | 4,096 字节 |
| `0x44F75000..0x44F7500D` | 13 字节横幅 | 13 字节 |

合成 MAIN 长 81,874,957 字节，升级包长 99,118,365 字节，比原厂包多 67,248 字节。

布局常量放在新模块 `src/z8aio/tail.py`，其他模块从它取地址，不再各自写死。构建期断言四件事：每个单元在自己的页内且互不重叠，所有单元都在 card-wav 代码单元的末尾之后，横幅在镜像末尾 13 字节，从任一自有单元到任一被调用地址的 `b`、`bl` 距离小于 128 MiB（最远约 82 MiB）。

`relocate.py` 的换窗编码逻辑不变，目标窗口改由 `tail.py` 给出。`compose.py:492-493` 的 `free_windows`、`plan_relocation` 和 `compose.py:421` 的 `assert_shim_window` 不再用于选窗。保留还是删除这几个函数由构建者定，测试同步。

`assert_copy_end` 的语义改变：自有单元都在拷贝终点以上原地执行，不再要求拷贝终点高于它们。`copy_end_unchanged` 保留，叠加层不得改动底座在 `0x41184D8C` 的值。

### 4.5 合成流程逐步的变化

| 步 | r32 的做法 | 新做法 |
|---|---|---|
| 输入 | 底座来自 fenestra 构建器，写入集名 `fenestra` | 底座来自 4.3，写入集名改为 `z8ext` |
| 1 | spaf 收取，id 3137 迁到 `0xFAD`，选窗换窗，剔除 32 个直通钩 | 收取与 id 迁移不变。core 与 arena 换到 4.4 的页 A 到 C。剔除 32 个直通钩不变，`menus.py` 的底座核对按 4.7 改 |
| 1b | extbank 修复 | 不变 |
| 2 | spaf 层落地 | 不变 |
| 3 | card-wav 收取，三方链，链跳板取 `arena + 0x2000` | 收取与链的推导不变。链跳板地址取 `tail.py` |
| 3b | N-RAW 跳板 | 处理器、位点不变。跳板地址取 `tail.py` |
| 3c | 默认全开跳板 | 钩位不变。跳板地址取 `tail.py` |
| 4 | card-wav 在 MAIN 内的写入 | 不变 |
| 5 | 镜像增长 48,568 字节 | 镜像增长 67,248 字节，按 4.4 |
| 5b | 新 id 审计 | NFP 申报区间按 v0.5.2 更新，加入 z8-extended 的区间（见 4.7） |
| 5c | Live 录音保护跳板，调 `runtime()` 和 `wanted()` | 跳板地址取 `tail.py`。`runtime` 仍是 `0x4019F020`，`wanted` 改为 `0x4019FB0C`。两个地址每次构建从底座产物核对 |
| 5c2 | 连拍修复跳板 | 位点不变。跳板地址取 `tail.py` |
| 5d | 7 类模型 | 不变，另加 4.6 的 CRC 修正 |
| 6 | 身份 `05.01.p1` | 身份 `05.02.p1`（C1） |
| 6b、6c | 对账审计、RAM 别名普查、拷贝终点 | 规则不变。对账表重建，长度常量更新 |
| 7 | 重封 | 不变 |

### 4.6 QData 的 CRC 修正

事实。z8-extended 的副路高清加速（`modules/ai-af/m1/z8_m1_u384_arm64.c`）把卡上的 `M1U480.BIN` 装进 DSP 池里原厂 QData 所在的位置。它退出时从 ROM 复制原厂 QData 回去，用写死的 CRC32 核对（`z8_m1_u384_arm64.h:71-72`）。ModFusion 换掉了 ROM 里的 QData，核对必然失败，结果是副路高清停止工作，原厂的动物和车辆分类被回答为 0 个目标。卡上没有 `M1U480.BIN` 时不触发。

期望值在底座里只有一处，是 `m1_restore_rom_qdata_copy`（`0x401922a0`）里的 4 条指令，存的是 CRC32 的按位取反：

| 地址 | 原厂编码 | 含义 |
|---|---|---|
| `0x401923BC` | `mov w8, #0x94dc` | 车辆期望值的低 16 位 |
| `0x401923C4` | `movk w8, #0x26a, lsl #16` | 车辆期望值的高 16 位，合成 `0x026A94DC`，即 `~0xFD956B23` |
| `0x401923D8` | `mov w8, #0x11de` | 动物期望值的低 16 位 |
| `0x401923DC` | `movk w8, #0x6a9, lsl #16` | 动物期望值的高 16 位，合成 `0x06A911DE`，即 `~0xF956EE21` |

做法。`qdata.py` 为每个非原厂版本给出 4 条指令的目标编码：期望值等于该版本文件全体的 IEEE CRC32 取反，编码为 `movz w8, #低16位` 和 `movk w8, #高16位, lsl #16`。用户侧的 `release.py` 在写入 QData 模型体的同一步写入这 4 条指令。选原厂的类别不写。组合表的每个组合因此都包含对应的修正，Build ID 随之计算。

各版本的 CRC32（已对 6 个文件实算）：

| 类别 | 版本 | CRC32 | 取反后 |
|---|---|---|---|
| 动物 | V1 | `0763D505` | `F89C2AFA` |
| 动物 | CAL | `EC255F1E` | `13DAA0E1` |
| 动物 | V2 | `B6F4560E` | `490BA9F1` |
| 车辆 | V1 | `6B6DC4FF` | `94923B00` |
| 车辆 | CAL | `96207A78` | `69DF8587` |
| 车辆 | V2 | `FD11E614` | `02EE19EB` |

核对：

- 构建期断言底座里这 4 条指令等于上表的原厂编码。上游改版后位置或编码变化时构建停止。
- 测试对每个版本做三件事：解码改写后的 4 条指令，复算文件全体的 CRC32，两者取反后相等。再用 z8-extended 的结构检查规则（文件头、`graph_sz + data_sz`、三个登记表的偏移、未重定位标志）核对文件。6 个文件现在都通过这项结构检查。
- 对账表把这 4 条指令登记为 `z8ext` 与 `z8aio/qdata` 共用的位点，处置是按组合修正。
- 对账表和用户指南写明：只有选了非原厂 QData 的组合才改这 4 条指令。

这一步解决的是静态核对。副路高清加速退出后在真机上是否恢复成功，归真机阶段 D10（见 5.3）。

### 4.7 审计与对账

对账表 `rules/reconciliation.json` 按新底座重建。需要的条目：

| 位点或区间 | 各方 | 处置 |
|---|---|---|
| `0x4032E130` | `z8ext`（链首）、card-wav（桩）、spaf（经链） | 三方链，终写者是链 |
| 身份位点（`0x410129FC` 起 12 字节、`0x4164AA90` 起 9 字节、`0x44F64954` 起 9 字节、`0x401FE060` 起 4 字节、横幅） | `z8ext`、身份层 | 身份层终写 |
| `0x41184D8C` | `z8ext` | 叠加层不改 |
| `0x40F3E78C` | NFP、spaf blob | 等价点跳板，规则不变 |
| 镜像末 13 字节 | card-wav 追加区的原横幅位、身份层 | 身份层终写，区间改为 `0x44F75000..0x44F7500D` |
| `0x401680E8` | card-wav | 单写者 |
| 4.6 的 4 条指令 | `z8ext`、QData 层 | 按组合修正 |
| spaf 被剔除的 32 个钩子 | spaf、`z8ext`（其中 `0x403DB694`、`0x40D60EC8` 等由底座钩住） | spaf 不写，底座的钩子保留 |

其他审计的调整：

- 底座完整性审计（新增）：合成镜像里，除了 ModFusion 各层的写入集和对账表里登记的位点，其余字节等于底座。
- NFP 窗口完整性审计（新增，`audit/nfp_windows.py`，C7）：bundle 的 `manifest.json` 列出 1576 个应用窗口和 451 个回退窗口。合成镜像在这些窗口里等于底座，对账表里有处置的位点除外。`harvest/nfp.py` 和 `tests/test_nfp_parity.py` 由它取代。
- 自有单元只读审计（新增）：spaf 的 core 和 arena 在换窗之后，没有以自身地址为目标的存储指令和指向自身的绝对字面量。
- 字符串 id 审计：NFP 的申报区间按 v0.5.2 去掉 About 之后的情况盘点确定（预计 3137 到 3262，以盘点为准）。z8-extended 的区间盘点它的文本处理器和帮助页文本后加入，已知的有 `0x1F40..0x1F4A` 和 `0x1F50..0x1F6F`。spaf 的 `0xFAD` 和 card-wav 的 `0xFAE..0xFC2` 与两个区间都不冲突，保持不变。
- 菜单窗口核对（`menus.py:29-32, 90-104`）：`0x403AF53C` 起 0x2000 字节的窗口仍要求底座等于原厂（实像核对通过）。`0x403DB694` 起的窗口改为：底座在这一处只有 z8-extended 的页面查找钩子（指向 `ext_menu_page_lookup` 的一个 `b`），窗口其余字节等于原厂。spaf 剔除的 32 个钩子逐个列出位点和底座上的现状，每一处要么等于原厂，要么由底座的钩子占用并注明归属。
- RAM 别名普查和指针审计：规则不变。默认镜像长度改为 81,874,957 字节。
- 审计报告改写到 `docs/analysis/conflicts-z8ext-c471.md`。

### 4.8 发布侧与图形界面

- `scripts/build_release_patch.py` 重新生成补丁、1920 组合表和 v4 清单。补丁文件名改为 `Z_8_AIO_0502p1.patch`。`device_verified` 先置为 false。
- 16 字节原厂子串规则、补丁格式、组合表 schema v2 都不变。
- 图形界面数据（`scripts/build_gui_data.py`）：许可文件改为 `refs/z8-extended/` 的 `LICENSE` 和 `NOTICE.md`，NFP 的 `NOTICE.md` 取 v0.5.2，F-LUT 包改为 v0.5.2（1,588,621 字节，SHA-256 `ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53`，LUT 数据与 v0.5.1 相同）。
- 图形界面（`src/z8aio_gui/`）：`APP_VERSION` 改为 `v1.2.0`（C9）。帮助窗口的来源标签、功能分组和组件表按新底座重写。继续创建 `FENESTRA` 目录（C3）。`model_catalog.py` 不变。
- z8-extended 的署名条款（`NOTICE.md:14-24`）要求再分发时保留版权声明、标明修改和以 GPL-3.0-only 公开源码。README 和发布说明按条款写。本项目自有代码是 AGPL-3.0，GPL-3.0-only 的代码可以并入。

### 4.9 文档

| 文档 | 变化 |
|---|---|
| `BASELINE.md` | 子模块表、字体与工具链记录、新底座的哈希、新冻结。r17、r31、r32 的记录保留为历史 |
| `README.md` | 项目简介、功能概览、已知限制、许可、致谢按新底座重写 |
| `docs/feature-catalog.md` | 按新底座重写功能清单 |
| `docs/release-assets.md`、`docs/release-user-guide.md` | 发布文件、许可、刷写和回退步骤更新 |
| `docs/manual-verification.md`、`docs/plan-device-stages.md` | 按 5.2 和 5.3 重写 |
| `docs/analysis/` | 新增底座盘点（钩子、区、字符串 id）和冲突报告 |

## 5. 验证方案

### 5.1 构建期

| 编号 | 检查 | 通过标准 |
|---|---|---|
| S1 | NFP bundle | 两次产出相同，上游回执齐全，哈希入常量 |
| S2 | 底座复现 | 两次构建相同，形态断言通过，符号表核对通过 |
| S3 | 合成流水线 | `compose()` 通过，没有放宽任何审计 |
| S4 | 底座完整性、NFP 窗口完整性、自有单元只读 | 全部通过 |
| S5 | 单写者与对账 | 每字节恰一个终写者，每处交点恰有一条处置 |
| S6 | 字符串 id、RAM 别名、指针审计 | 全部通过 |
| S7 | QData CRC 修正 | 6 个版本的解码、复算和结构检查通过 |
| S8 | 单元测试 | 快速套件全过。慢速套件全过 |
| S9 | 双跑一致性 | 两次合成的 MAIN 逐字节相同 |
| S10 | 用户侧流程 | 用补丁加原厂包重建，哈希等于清单值。默认组合与 1920 组合表全部核对 |
| S11 | 独立解封 | 用 nikon-fw-key-tool 解出的各模块 CRC 与包 CRC 正确 |

### 5.2 z8-qemu

自动化项由代理执行，不涉及界面交互：

| 项 | 内容 | 变化 |
|---|---|---|
| V1 | 无卡引导冒烟 | 检查项按 z8-extended 的启动日志调整，底线是零 panic、拍摄就绪 |
| V2 | 链上六级探针 | 探针地址改为 4.4 的新地址，文本链处理器探针改为 `0x401EE070` |
| V3 | 激活态引导与探针 | 控制块仍在 `0xA1171B090`。魔数和 `enabled_mask` 的期望值按 z8-extended 的 `z8_nf_shared.h` 取 |
| V3b | `SAFE.FLAG` 旁路 | 规则不变 |
| V3c | 老卡兼容 | 用带旧配置的 `FENESTRA` 卡验证 |
| V4 | 读卡证据 | `preadlog.so` 记录到对 `FENESTRA` 目录的读取 |

交互项由用户执行。扩展菜单的巡检按键序列按 z8-extended 的菜单重新确定，由用户确认后才能作为固定序列使用。

仿真器能不能引导新底座，是本设计最大的未知数（见 7.2 的 U1）。一项只做脚本化采集的引导试验正在进行，结论出来后补进本节。

### 5.3 真机

各项必须在真机上做。本表是草案，实施时更新分阶段方案并经用户确认。

| 阶段 | 内容 |
|---|---|
| D1 | 加长后的变长升级包刷入、身份核对、`SAFE.FLAG` |
| D2 | z8-extended 的核心功能：扩展菜单、Live Photo、胶片模拟、3D LUT、C64、竖屏、S&Q |
| D3 | Live 录音保护与自定义快门音的协调 |
| D4 | 7 类模型，含非原厂 QData |
| D5 | 自定义快门音的听感、换音、连拍 |
| D6 | S&Q 与主体检测录像共存 |
| D7 | 待机唤醒、设置保持、老卡迁移 |
| D8 | z8-extended 的新功能：VIP 人脸优先、副路高清加速、飞鸟雷达、帮助页 |
| D9 | NFP v0.5.2 的新功能：C60 与 C120 RAW 预拍、RAW 不裁切、机内处理预拍 NEF |
| D10 | 非原厂 QData 加 `M1U480.BIN`：副路高清加速退出后恢复成功，原厂分类继续工作 |

### 5.4 回退

第一回退包的身份是 `05.02.p0`，内容是新底座加身份，不含 ModFusion 的三层。它用来区分问题来自底座还是来自叠加层。彻底回退的顺序是：`05.02.p0`，r32 底座的 05.01.p1（Build ID `0xF9CAEA98`），原厂 `Z_8_0311.bin`。

## 6. 风险评估

| 编号 | 风险 | 等级 | 预防与应对 |
|---|---|---|---|
| RA1 | 新底座没有经作者真机验证 | 高 | 分阶段验证 D1 到 D10。备好第一回退包 |
| RA2 | 没有上游参照哈希 | 中 | 本机双跑一致，哈希入 BASELINE。字体和工具链固定 |
| RA3 | NFP 的 C 单元用预编译字节而不是本机重编 | 低 | 这 3 个单元不被重定位。预编译字节就是上游发布的字节，核对过大小、哈希和源码配方 |
| RA4 | 仿真器对新底座的覆盖能力 | 待定 | U1 的试验结论 |
| RA5 | 升级包比现在再长 16 KiB | 低到中 | 同一套变长封包机制。D1 验证 |
| RA6 | z8-extended 的新功能与自有层的语义交互 | 中 | 快门声音门、Live 录音判定、S&Q 逐项静态分析，D3 到 D6 验证 |
| RA7 | QData 的 CRC 修正依赖 4 条指令的位置 | 低 | 构建期前像断言。上游改版时停止并重新定位 |
| RA8 | 自有单元改到尾部原地执行 | 低 | 只读审计。V2 的链上探针。D3 到 D5 验证 |
| RA9 | 许可变化 | 低 | 按 z8-extended 的署名条款更新文档和许可清单 |
| RA10 | 上游没有 tag，按提交固定 | 低 | BASELINE 记录提交。升级底座时重新走关卡二和三 |
| RA11 | 语义扫描引擎没有移植 | 中 | 本次靠现有的单写者、对账和新增的三项审计。引擎移植后补做一次全量扫描 |

## 7. 未解决问题

### 7.1 需要用户决定的事项

| 编号 | 事项 | 相关主张 |
|---|---|---|
| Q1 | 固件身份、图形界面和套件的版本号 | C1、C9 |
| Q2 | About NFP 页面是否恢复 | C2 |
| Q3 | 图形界面创建的卡目录 | C3 |
| Q4 | 是否把三处问题反馈给 z8-extended 的作者：写死的原厂 QData CRC、`--with-nfp` 在非 Apple clang 上无法复现 C 单元、字体回退表里有解析器读不了的 CFF 字体 | 无 |
| Q5 | 在途的 `feat/nfp-v0.5.2-migration` 会话是否停掉 | D1 |
| Q6 | 真机分阶段的最终方案和执行时间 | 5.3 |

### 7.2 待验证事项

| 编号 | 事项 | 由哪一步解决 |
|---|---|---|
| U1 | 现有 z8-qemu 能否引导新底座 | 引导试验，关卡四 |
| U2 | `--with-nfp-bundle` 路径的产物与试构建的 `--with-nfp` 路径是否逐字节相同 | 关卡二 |
| U3 | z8-extended 的字符串 id 区间全集 | 关卡三的盘点 |
| U4 | spaf 剔除的 32 个钩子在底座上的现状 | 关卡三 |
| U5 | 新底座在真机上的稳定性 | D1 到 D10 |
| U6 | 非原厂 QData 下副路高清加速退出后的恢复 | D10 |

## 8. 关卡与顺序

| 关卡 | 内容 | 通过标准 |
|---|---|---|
| 一 | worktree 环境、子模块、快速测试基线 | 快速套件在改动前全过 |
| 二 | NFP bundle、底座构建、复现门禁 | S1、S2 |
| 三 | 底座盘点与冲突审计的文档 | 盘点文档提交。4.7 的对账表草案齐全 |
| 四 | 纯底座合成加身份，第一回退包 `05.02.p0` | S3 到 S6、S9。z8-qemu 的 V1 到 V4 |
| 五 | card-wav 层 | 审计通过。V2、V4 复跑 |
| 六 | spaf 层与默认全开 | 审计通过。V2、V3 复跑 |
| 七 | 模型层与 QData 的 CRC 修正 | S7、S9 |
| 八 | 发布物、图形界面数据、文档 | S8、S10、S11。文档齐 |
| 九 | 模拟器交互核验与真机分阶段 | 用户执行并签收。签收后 `device_verified` 改为 true |

关卡二不过时不要往下做。U1 的结论如果是仿真器引导不了新底座，关卡四的自动化项暂停，先单独立项升级仿真器。

## 附录 A：证据与分析产物

全部在 `/tmp/opencode/` 下，不在任何仓库内。

| 路径 | 内容 |
|---|---|
| `agent-a/report.md` | z8-extended 的构建、内存地图、NFP 兼容层、模型加载、卡目录、钩子清单、许可的调查报告 |
| `agent-b/report.md` | ModFusion 合成流水线、地址依赖分类、发布侧、图形界面、在途分支进度的调查报告 |
| `agent-c/report.md` | NFP v0.5.2 的变化、Release 资产核对、ModFusion 消费方式的调查报告 |
| `spike-z8ext/` | 试构建的脚本、日志和产物。`run.sh` 是构建脚本，`c_unit_hook.py` 是 C 单元导入钩子，`driver.py` 在同一进程里运行上游的 `build.py` |
| `spike-z8ext/fonts/` | 下载的 `NotoSansSC[wght].ttf` 和 `OFL.txt` |
| `recon-qdata-check.py` | 原厂与 6 个优化版 QData 的 CRC32 与结构检查 |
| `recon-crc-const-scan.py`、`recon-m1-restore-disasm.txt` | 期望 CRC 在底座里的定位与反汇编 |
| `recon-base-vs-sites.py` | 底座与原厂的差异、位点核对、模型体核对 |
| `recon-zero-runs.py` | 底座的零区清单与归属 |
| `recon-spaf-readonly.py` | spaf 两个单元的存储指令核对 |
| `recon-nraw-site.py` | `0x40F3E78C` 与处理器的反汇编 |
| `upstream/z8-extended`、`upstream/NikonFirmwarePatch` | 调查用的上游克隆 |

## 附录 B：新底座的关键地址

| 地址 | 含义 |
|---|---|
| `0x4032E130` | 文本链首，`b 0x401EE070` |
| `0x401EE070` | `live_ui_menu_text`，处理 id `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F` |
| `0x401FDD84` | 落空出口，`b 0x4032E134` |
| `0x4019F020` | `runtime()`，局部符号 |
| `0x4019FB0C` | `wanted()`，局部符号 |
| `0x40F3E78C` | NFP 的 Q3 单项更新位点，`b 0x40951510` |
| `0x40951510` | Q3 重映射处理器，10 条指令 |
| `0x401922A0` | `m1_restore_rom_qdata_copy` |
| `0x401923BC`、`0x401923C4`、`0x401923D8`、`0x401923DC` | 车辆与动物 QData 的期望 CRC |
| `0x41184D8C` | 引导拷贝终点，`0x40C00000` |
| `0x403DB694` | z8-extended 的页面查找钩子 |
| `0x403AF654` | About 的分派位点，底座上仍是原厂 |
| `0x404CC4C8`、`0x404D3128` | S&Q 的 i 菜单钩子，与 NFP 的构图标记串链 |
| `0x40EA3638` | `live_writer_wrap`，调用 NFP 的 `0x409F32AC` |
| `0xA1171B090` | z8-extended 的控制块 |
