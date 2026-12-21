# z8-extended C 4.71 × NFP v0.5.2 整合设计方案

日期：2026-12-20，2026-12-21 修订。状态：第十版，已批准。用户于 2026-12-20 定案全部待决事项（D1 到 D19），第八版补入作者的两份使用手册（D19）。第九版按用户 2026-12-21 的变更，把鸟类 744 类的默认版本从 TRUNK1 改为 FIELD1，并在 FIELD1 的说明里写明它在 TRUNK1 的基础上减少了误报（D16、D17）。这项变更只涉及计划丙（卡上模型文件方案与图形界面），计划甲和计划乙不受影响。

事实依据是三份只读调查报告和一轮试构建，路径见附录 A。本文引用 z8-extended 的文件与行号以提交 `98047ab` 为准，NikonFirmwarePatch（下称 NFP）以 `b01d1a6`（tag `v0.5.2`）为准，ModFusion 以 `7b2b76d` 为准。

本设计覆盖开发侧的构建、审计、发布物、图形界面数据和文档，并给出模拟器与真机验证的方案。它不修改任何上游项目的源码。

## 1. 目标与边界

### 1.1 目标

把 Z8 ModFusion 的底座从 fenestra-z8 V71.7-r32 换成 YCX81/z8-extended 的 C 4.71（内部身份 `04.71.p2`，已由 D20 改为 `04.71.p3`；提交 `98047ab`，已由 D20 改为 `80f3a63`），把 NFP 从 v0.5.1 升到 v0.5.2，并让 ModFusion 自己的三层在新底座上继续工作。

- `compose()` 产出合成镜像，全部构建期审计通过。
- 三层功能保持：7 类对焦优化模型（5 类主体识别加 2 类自动模式对象分类，改为卡上文件提供，见 4.6）、单点主体侦测（含默认全开）、存储卡自定义快门音（含 Live 录音保护与连拍修复）。
- 发布侧产物重新生成：预编译补丁（只有一份）、卡上模型文件清单、图形界面数据目录。
- 通过 z8-qemu 自动化冒烟。交互核验与真机验证由用户执行。

### 1.2 非目标

- 不升级也不更换 z8-qemu 仿真器。向 YCX81 的 z8-qemu 迁移另行安排（D12）。
- 不移植在途分支 `feat/nfp-v0.5.2-migration` 的语义扫描引擎和版本目录（见 3.5）。
- 不恢复 NFP v0.5.2 的 About NFP 页面（见 1.5 的 C2）。
- 不实施 C40/C140。那份设计等的底座由本设计交付，它的实施另行安排。
- 不向上游反馈（D8）。

### 1.3 失败条件

- 为了让构建通过而放宽任何审计、测试或验收规则。
- 修改 `refs/` 下任何上游检出，或修改 `build/inputs/` 里的上游工具包。
- 新底座在本机两次构建的结果不一致，却继续往下做。
- 把 z8-extended 声明占用的区用于 ModFusion 自己的单元。这些区包括 `compat/nfp/apply_nfp.py:102-122` 的禁改表（例如 `0x40A06000..0x40A10000` 的保留区）、9 个 `reserve_*` 扩展区和各模块的 bank。
- 把 NFP 的私有状态页用于 ModFusion 自己的单元。
- 图形界面放进 `FWEXT` 的模型文件与 expeed7-models 固定提交里的源文件不是逐字节相同，或者文件名不符合 z8-extended 的固定文件名。
- 未经用户确认就要求刷入真机，或把没有验证的功能写成已验证。
- `card-assets/` 里的任何文件进入 Git。

### 1.4 用户已决定的事项（2026-12-20）

| 编号 | 决定 |
|---|---|
| D1 | 新 worktree 从 `main` 拉分支 |
| D2 | （已由 D10 取代）QData 与副路高清加速的冲突原定按组合修正 CRC 解决。模型改到卡上之后 ROM 保持原厂，冲突不再存在 |
| D3 | NFP v0.5.2 以先产出并固定的重定位 bundle 进入底座，底座用 z8-extended 的 `--with-nfp-bundle` 参数构建（见 4.2、4.3） |
| D4 | 中文字体用联网下载的 TrueType 轮廓字体，不用微软雅黑（见 4.3） |
| D5 | About NFP 页面第一版不恢复（见 1.5 的 C2） |
| D6 | 固件身份保持 `05.01.p1`，图形界面保持 `v1.1.0`，命令行套件保持 `1.2.0`。新旧固件靠 Build ID 和 SHA-256 区分 |
| D7 | 图形界面改为创建 `FWEXT` 目录。打包时把内嵌的滤镜槽管理工具里对 `FENESTRA` 的引用改到 `FWEXT`，改动不进上游仓库（见 4.8） |
| D8 | 本次不向上游反馈 |
| D9 | 在途的 `feat/nfp-v0.5.2-migration` 会话已由用户手动暂停，本设计不处理它 |
| D10 | 7 类对焦优化模型迁移到卡上文件方案。固件不再写模型体，图形界面把所选版本的文件放进 `FWEXT`（见 4.6） |
| D11 | 卡上模型靠「对焦策略 → 策略开关」触发加载，不用 REQ 文件（见 4.6） |
| D12 | `z8-qemu` 与 `refs/z8-qemu-ycx81` 两个子模块都保留。后续迁移到 YCX81 的 z8-qemu，另行安排 |
| D13 | 鸟类 744 类新增两个卡上版本：`PCNNP744_TRUNK1.BIN`（清单版本 8）和 `PCNNP744_FIELD1.BIN`（清单版本 9）。来源项目未公开，文件由用户提供 |
| D14 | `ZF_GRAIN.BIN` 纳入打包，默认存入卡上的 `FWEXT` |
| D15 | 本轮打包涉及的全部卡上资源文件复制到 worktree 的 `card-assets/` 下。不用 Git 跟踪，不提交，只在本地保留，编译 exe 时打包进去 |
| D16 | 鸟类 744 类的默认版本是 `PCNNP744_FIELD1.BIN`。2026-12-20 定为 TRUNK1，2026-12-21 按用户的变更改为 FIELD1 |
| D17 | 图形界面的模型说明：TRUNK1 写「来自贴吧用户 残念ながら. 的鸟类对焦模型，据测试是目前效果最好的模型」，FIELD1 写「来自贴吧用户 残念ながら. 的另一款鸟类对焦模型，在 TRUNK1 的基础上减少了误报」（后半句是用户 2026-12-21 的变更） |
| D18 | 两个新增模型的来源是百度贴吧尼康吧吧友「残念ながら.」，项目名「E7.5-preview」，地址 https://tieba.baidu.com/p/11307392932。图形界面和文档发布时署名 |
| D19 | z8-extended 作者的两份使用手册复制到 worktree 的 `manuals/` 下，与卡上资源一样不入 Git、编译 exe 时打包。图形界面「配套工具」页加「使用手册」区，两个条目各有一个「打开」按钮，用系统默认程序打开 PDF |
| D20 | 2026-12-21：z8-extended 的 main 有更新，底座升级到 `80f3a63bf7f56cbee4738c138c46f388f0c49529`（main 头，无 tag、无 Release 资产）。底座身份跟随上游默认，改为 `04.71.p3`。评估与调整按第 9 章执行 |
| D21 | 2026-12-21：取消关卡五与关卡六之间的真机停点。真机验证直接基于完整的 05.01.p1（计划丙的产物） |

### 1.5 设计者的主张（用户可以改）

| 编号 | 主张 | 理由 |
|---|---|---|
| C1 | （已由 D6 取代）固件身份保持 `05.01.p1`。第一回退包的身份是 `05.01.p0` | 用户决定 |
| C2 | About NFP 页面第一版不恢复。NFP 的署名请求改由图形界面的「组件与许可」页和发布说明满足 | z8-extended 把设定菜单第 0 行给了自己的扩展菜单，并剔除了 About 的 6 个窗口。恢复它要重做页面数据、语言表和两处钩子的串链，是独立的一项工作 |
| C3 | （已由 D7 取代）图形界面创建 `FWEXT` 目录，滤镜槽管理工具在打包时改写 | 用户决定 |
| C4 | （已由 D12 修正）移除 `refs/fenestra-z8`，新增 `refs/z8-extended`。两个 z8-qemu 子模块都保留 | 后者只是 fenestra 构建器的伴生仓。BASELINE.md 保留历史记录 |
| C5 | ModFusion 自己的单元和跳板全部放进 MAIN 尾部追加区的扩展页（见 4.4） | 新底座在引导拷贝终点以下没有一页无主的零区（见 2.2） |
| C6 | 底座按上游默认身份 `04.71.p2` 构建（已由 D20 修正：`80f3a63`，`04.71.p3`），`05.01.p1` 由身份层在底座之后写入 | 与 r32 的做法一致，底座保持与上游默认构建可比 |
| C7 | NFP 等价审计改为 NFP 窗口完整性审计（见 4.7） | z8-extended 重定位了 NFP 的地址，参照包的逐字节对照不再成立 |
| C8 | 实施按第 8 章的九个关卡推进，每个关卡有书面的通过标准 | 与 r32 整合的先例一致 |
| C9 | （已由 D6 取代）图形界面和命令行套件的版本号不变 | 用户决定 |
| C10 | 语义扫描引擎和版本目录不在本次移植 | 它们的参考数据按 r32 写死，换底座后要全部重建，单独安排更清楚 |
| C11 | （已由 D10、D11 取代）模型层改为卡上文件方案 | 用户决定 |
| C12 | 图形界面只拥有 7 个固定模型文件名：非原厂写入或覆盖，原厂删除，其他文件不动并列进报告。S7 只核对这 7 个名字（见 4.6） | 用户选「原厂」时卡上不能留下旧文件。用户自备的配套模型不能被删 |
| C13 | 用户指南把 REQ 文件写成「只换权重」的高级做法。D4 用 REQ 文件做一组只看权重的对照 | 打开「策略开关」会连带打开整套对焦策略，场景预设选「自定义 CFG」也不能关掉 Hook B1。不给只换权重的做法，就没有对照基线 |
| C14 | （已由 D16 取代）鸟类默认版本原主张保持 V4 | 用户 2026-12-20 决定改为 TRUNK1，2026-12-21 改为 FIELD1 |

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

仿真器引导试验（2026-12-20，只做脚本化采集）。现有的 z8-qemu 不经改动就能引导这份底座。无卡和带空 `FENESTRA` 目录卡两次运行都是 208 项检查全过、零 panic、零 `Z8_UNKNOWN`，到达原厂拍摄画面。带卡时控制块（`0xA1171B090`）的读数是 `magic` `0x31464E5A`、`boot_phase` 2、`safe_bypass` 0、`enabled_mask` `0x1FF`，固件在卡上写了 `FENESTRA/SCSEL1.CFG`。无卡时 `boot_phase` 3、`safe_bypass` 1、`bypass_reason` 1。

追加区的执行权限。card-wav 的代码单元能在追加区原地执行，靠的是它改写的两处内存权限记录（`refs/z8-card-wav/z8cardwav/builder.py:117-119`）。RAM `0xA02AAB050`（文件 VA `0x44F16050`）处原厂是 `{1, 15, 0xA02AB5000, 0xA02AB5000, 0}`，card-wav 改成 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}`。这是一条显式的可读可执行映射，终点是单元末尾按页取整。RAM `0xA02AAB120` 处把原厂只读资源区的终点从 `0x44F64950` 改到 `0x44F6C000`。这条记录的消费方代码没有定位到，运行时语义没有从代码上验证，但 card-wav 的单元靠它在真机上执行（04.06.p0 起）。`0x44F71000` 以上没有显式的可执行映射。

对焦优化模型的卡上加载。z8-extended 的 IPU 热加载器在卡上 `FWEXT` 里有 `PCNNP700.BIN`、`PCNNP740.BIN`、`PCNNP744.BIN`（或 `PCNNP74R.BIN`）、`PCNNP750.BIN`、`PCNNP754.BIN` 时，把它们写进 IPU 各槽的内存副本。放开的条件是「策略开关」打开、「飞鸟主路模型」选了雷达、卡上有 `SNAP*.REQ`、卡上有 `PCNNP_FORCE.REQ` 四者之一（`modules/ai-af/z8_allinone_probe.c:986-1000`）。Route B 对 `QDATA_VEH.BIN` 和 `QDATA_ANI.BIN` 做同样的事，由卡上保存的 `AFOPT` 配置里的开关状态或 `ROUTEB_FORCE.REQ` 放开（`z8_route_b_loader.c:592-630`）。PCNNP 是开机后异步加载。我们内置用的 15 个模型文件与 expeed7-models 公开仓库（提交 `ba7270a`，也是上游当前最新）里的文件哈希一一对应。9 个 IPU 文件带 64 字节的清单头，头里的槽号与固定文件名对应。文件大小等于 64 加模型体，与加载器的规格一致。

参考包 `Nikon_Z8_04.71.k5_Complete`。它是身份 `04.71.k5`、Build ID `0x3dcf9c27`、开启 usb-diag 的构建，带 11 个 `FWEXT` 模型文件和一份自述通过的真机验证回执。它的 11 个文件里只有 `PCNNP744.BIN` 在公开的 expeed7-models 里（与 `PCNNP744_V4.BIN` 相同），其余 10 个来源是包自己，本项目不分发。用它的 `verification/rom_reference.csv` 对比试构建的底座：NFP 的 6 个语言表区逐字节相同，64 个 bank 里 26 个相同，其余差异来自 usb-diag、k5 身份、多出的 `hil_lab` bank 和字体或编译器。

新增的两个鸟类模型版本（D13、D18）。`PCNNP744_TRUNK1.BIN` 和 `PCNNP744_FIELD1.BIN` 来自百度贴吧尼康吧吧友「残念ながら.」的项目「E7.5-preview」（https://tieba.baidu.com/p/11307392932）。两个文件都是 1,543,790 字节，带 64 字节的 `Z8M1` 清单头。逐项核对的结果：魔数、版本、槽号（0，与 `PCNNP744_V4.BIN` 相同）、载荷字节数（1,543,726）、目标偏移（0xB0）、保留字段、清单头 CRC、载荷 CRC 全部正确，格式与 z8-extended 的 IPU 热加载器要求一致（`z8_ai_hub_abi.h:425`，`z8_ai_async_loader.c:260-272`）。清单里的模型版本号分别是 8 和 9，V4 是 4。载荷与 V4 只有 11.4% 的字节相同，是不同的权重。它们替换的是鸟类主体识别模型（PCNNP 744，检测鸟的身体、头、眼），也就是菜单里「飞鸟主路模型 → 稳健单路」用的那一个。投放时改名为 `PCNNP744.BIN`，同一时间只能放一个。

`ZF_GRAIN.BIN`（D14）。文件 27,588 字节。按 z8-extended 的校验函数 `z8_zf_grain_validate_bin`（`modules/filmsim-hdf/src/zf_grain/z8_zf_grain.c:229-279`）逐项核对：魔数 `ZFG1`、版本、头长 32、映射维度 83、映射数 2、载荷 27,556 字节、平铺周期与步长、两个拐点值、保留字节、清单头 CRC、映射 CRC 全部通过。固件内置了洁净室合成的默认颗粒，卡上的这个文件优先覆盖。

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
| QData 模型层 | 直接覆盖原厂载荷 | z8-extended 的副路高清加速恢复原厂 QData 时核对写死的 CRC | 模型改到卡上文件，ROM 保持原厂（D10） |
| 子模块 | fenestra-z8、z8-qemu-ycx81 | fenestra-z8 不再需要。`z8-qemu-ycx81` 是 YCX81 的全功能模拟器，有 USB 设备模式、PTP 客户端和 Bayer 热注入，但本机没有构建，冒烟代码也没有为它适配 | 移除 fenestra-z8。两个 z8-qemu 都保留，后续迁移（D12） |
| 许可 | fenestra-z8 为 CC BY-NC-SA 4.0 | z8-extended 为 GPL-3.0-only，带署名条款 | 文档与图形界面的许可清单更新 |
| 卡目录 | `FENESTRA` | 上游首选 `FWEXT`，兼容 `FENESTRA` | 图形界面改为创建 `FWEXT`，滤镜槽管理工具在打包时改写（D7） |
| 发布物文件名 | `Z_8_AIO_0501p1.*`、GUI `v1.1.0` | 身份与版本号不变（D6） | 文件名不变，靠 Build ID 和 SHA-256 区分，分发前把旧文件移入带 Build ID 的存档目录 |
| 中文字体 | 宿主机微软雅黑 | 不用微软雅黑，改用 Noto Sans SC 可变字体 | 记录字体哈希，加入 fonttools 依赖核对 |
| 追加区的执行权限 | card-wav 的可执行映射止于 `0x44F71000` | 扩展页在它之外 | 延长映射的终点（见 4.4） |
| 模型层的提供方式 | 构建时写入 MAIN，1920 种组合 | z8-extended 有 IPU 热加载器和 Route B，从 `FWEXT` 读同一个 expeed7-models 仓库的模型文件，受「策略开关」门控 | 改为卡上文件（D10、D11） |

## 3. 方案比较

### 3.1 NFP 进入底座的方式

- 做法 A：`reproduce_base()` 在同一进程里运行 z8-extended 的 `build.py --with-nfp`，带 C 单元的导入钩子。代码最少。钩子混在每次底座构建里，没有可以单独审查的中间产物。
- 做法 B（选定，D3）：一个独立的步骤产出重定位后的 bundle 目录并固定哈希，钩子只出现在这一步。底座用上游文档里的 `--with-nfp-bundle` 参数构建。bundle 是明确的中间物，带有上游自己的回执。上游改动时只需重做这一步。

### 3.2 自有单元的落位

- 做法 A：沿用底座空闲窗口机制，在 `free_windows()` 里另选一窗。新底座没有无主的零区。`0x40A06000..0x40A10000` 在 z8-extended 的禁改表里登记为保留区，各 `reserve_*` 是上游的扩展区。排除。
- 做法 B（选定，C5）：把自有单元和跳板放进 MAIN 尾部追加区的扩展页。追加区由 card-wav 层独占，ModFusion 对它有全部决定权。card-wav 的代码单元已经在追加区里原地执行，并在真机上验证过（04.06.p0 起）。扩展页在 card-wav 的可执行映射之外，所以要把这条映射的终点延到扩展页的末尾（见 4.4）。
- 做法 C：放进原厂镜像里拷贝终点以上的其他零区（例如 `0x412A4000..0x41601000`）。这些区在原厂里的用途不明，没有证据说明运行时没有人往那里装载东西。排除。

做法 B 成立的前提是自有单元运行时不写自身。spaf 的 `core_lite.bin`（1,552 字节）和 `arena_v35.bin`（7,600 字节）反汇编后没有任何以自身地址为目标的存储指令，也没有指向自身的绝对字面量。上游把它们放在 `0x401A0000` 和 `0x401E4000`，这两处不在引导拷贝的范围内（拷贝从 `0x40200000` 起）。五组跳板都只含代码。实施时把这项核对写成审计（见 4.7）。第二个前提是扩展页取得可执行权限，由 4.4 的映射延长保证。

### 3.3 对焦优化模型的提供方式

- 做法 A（选定，D10）：迁移到卡上文件。z8-extended 的 IPU 热加载器和 Route B 从 `FWEXT` 读取 expeed7-models 的模型文件（上游手册 `docs/features-and-usage.zh-CN.md:265-268`），覆盖的正好是我们内置的 7 类。固件不再写模型体，ROM 保持原厂，副路高清加速恢复 QData 时的 CRC 核对自然通过，原 D2 的 CRC 修正不再需要。固件只有一份。
- 做法 B：保持内置。从第一帧起生效，已真机验证。代价是与 z8-extended 的恢复检查冲突，要维护 1920 组合表和逐组合的 CRC 修正，并且与上游的卡上文件机制并存。
- 做法 C：内置加卡上覆盖。两套机制并存，CRC 修正仍需要。
- 做法 D：靠 REQ 文件（`PCNNP_FORCE.REQ`、`ROUTEB_FORCE.REQ`）无条件加载，只换权重，不动对焦策略。用户选择靠「策略开关」（D11）。代价是打开开关会同时打开 z8-extended 的整套对焦策略（见 4.6）。


### 3.4 NFP 等价审计

- 做法 A（选定，C7）：NFP 窗口完整性审计。底座构建时 z8-extended 已经证明 bundle 里的 NFP 与上游一致（未重定位合成逐条一致、四路审计、上游契约）。ModFusion 只需证明自己的层没有改动 NFP 的窗口，除非对账表里有处置。
- 做法 B：继续对 NFP 参照包逐位点比较。地址已经被重定位，比较没有意义。排除。

### 3.5 在途分支的取舍

在途分支 `feat/nfp-v0.5.2-migration` 的 18 个任务只有第 2 个有代码。它的语义扫描引擎（`src/z8aio/semantic/` 的引擎部分）和版本目录（`upstreams.py`、`inventory.py`）不依赖 fenestra。围绕 fenestra 构建器的模块（`fenestra_runner.py`、`nfp_stage0.py`、`nfp_profile.py`、`base_build_entry.py`）换底座后失效。参考数据按 r32 写死。

决定（D1、C10）：从 `main` 起分支。语义扫描引擎和版本目录以后单独移植，移植时按新底座重建参考数据。在途会话已由用户手动暂停（D9）。

### 3.6 被排除的做法

- 修改 z8-extended 的源码，让它直接使用预编译的 C 单元。违反不改上游源码的原则。
- 等上游修复 `--with-nfp` 的工具链问题。没有时间表。
- 把在途分支的 NFP 重定位方案搬过来。它的重定位表按 fenestra 的布局写，对 z8-extended 的 62 个区不适用。
- 在 `feat/modfusion-next` 的架构上重做合成。那是实验分支，现有流水线仍然可用。

## 4. 总体方案

### 4.1 仓库与子模块

| 子模块 | 变化 | 固定到 |
|---|---|---|
| `refs/z8-extended` | 新增，`https://github.com/YCX81/z8-extended.git` | `80f3a63bf7f56cbee4738c138c46f388f0c49529`（2026-12-20 首次固定 `98047ab59787527a43d4fdf0adfa7e3c8e32aec8`，2026-12-21 升级，D20） |
| `refs/NikonFirmwarePatch` | 从 v0.5.1 升级 | `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf`（tag `v0.5.2`） |
| `refs/fenestra-z8` | 移除 | 无 |
| `refs/z8-qemu-ycx81` | 保留，不再进构建路径。它是后续迁移的目标（D12） | 实施时定，候选是上游 `1c630ca4fbc23a677b835e8f625df7dc9ff43f1a` |
| `z8-qemu` | 不变。冒烟用的模拟器，分支 `feature/experimental-grown-main` 已推送到 origin | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` |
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
4. 把输出目录保存到 `build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2/`，连同上游回执（未重定位合成一致的条数、四路审计的结果、契约结果、三个串链钩子）。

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
  --stock <原厂 Z_8_0311.bin> --output-dir build/base-z8ext-c471-80f3a63
  --profile full --with-nfp-bundle build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2
  --version 04.71 --tag p3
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

合成 MAIN 的尾部如下。card-wav 追加区去掉它末尾的 13 字节横幅，补零到页边界，接 4 页自有单元，横幅写在页 D 的末尾 13 字节。

| VA | 内容 | 大小 |
|---|---|---|
| `0x44F6495D..0x44F70708` | card-wav 追加区（表区和代码单元），与现在相同 | 48,555 字节 |
| `0x44F70708..0x44F71000` | 零填充 | 2,296 字节 |
| `0x44F71000..0x44F72000` | 页 A：spaf core 在 +0x000（1,552 字节），链跳板在 +0x800（32 字节），N-RAW 跳板在 +0x840（40 字节），Live 录音保护跳板在 +0x880（36 字节） | 4,096 字节 |
| `0x44F72000..0x44F74000` | 页 B、C：spaf arena（7,600 字节） | 8,192 字节 |
| `0x44F74000..0x44F75000` | 页 D：默认全开跳板在 +0x000（192 字节），连拍修复跳板在 +0x200、+0x240、+0x280（止于 +0x2C0），13 字节横幅在 +0xFF3 | 4,096 字节 |

合成 MAIN 长 81,874,944 字节，升级包长 99,118,352 字节，比原厂包多 67,235 字节。镜像的末 VA 是 `0x44F75000`。

布局常量放在新模块 `src/z8aio/tail.py`，其他模块从它取地址，不再各自写死。构建期断言四件事：每个单元在自己的页内且互不重叠，所有单元都在 card-wav 代码单元的末尾之后，横幅在镜像末尾 13 字节，从任一自有单元到任一被调用地址的 `b`、`bl` 距离小于 128 MiB（最远约 82 MiB）。

`relocate.py` 的换窗编码逻辑不变，目标窗口改由 `tail.py` 给出。`compose.py:492-493` 的 `free_windows`、`plan_relocation` 和 `compose.py:421` 的 `assert_shim_window` 不再用于选窗。保留还是删除这几个函数由构建者定，测试同步。

可执行映射。合成在镜像增长之后新增一步：把 RAM `0xA02AAB050`（文件 VA `0x44F16050`）处的记录从 card-wav 写入的 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}` 改成 `{2, 15, 0x44F6C000, 0x44F75000, 0x44F6C000}`，只延长终点，格式和属性不变。前像必须逐字节等于 card-wav 的记录，否则停止。RAM `0xA02AAB120` 处的只读资源区终点不改。这一步的真机验证排在最前面（见 5.3 的 D3）。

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
| 5 | 镜像增长 48,568 字节 | 镜像增长 67,235 字节，按 4.4 |
| 5a | 无 | 把 card-wav 的可执行映射终点从 `0x44F71000` 延到 `0x44F75000`（见 4.4） |
| 5b | 新 id 审计 | NFP 申报区间按 v0.5.2 更新，加入 z8-extended 的区间（见 4.7） |
| 5c | Live 录音保护跳板，调 `runtime()` 和 `wanted()` | 跳板地址取 `tail.py`。`runtime` 仍是 `0x4019F020`，`wanted` 改为 `0x4019FB0C`。两个地址每次构建从底座产物核对 |
| 5c2 | 连拍修复跳板 | 位点不变。跳板地址取 `tail.py` |
| 5d | 7 类模型写入 MAIN | 取消。模型由卡上文件提供（见 4.6），模型体和 PCNNP 描述表在合成镜像里保持原厂 |
| 6 | 身份 `05.01.p1` | 不变（D6）。Build ID 重算 |
| 6b、6c | 对账审计、RAM 别名普查、拷贝终点 | 规则不变。对账表重建，长度常量更新 |
| 7 | 重封 | 不变 |

### 4.6 对焦优化模型：卡上文件方案

事实。z8-extended 自带两条加载通路，文件都来自 `refs/expeed7-models`（固定在 `ba7270a`，也是上游当前最新）：

| 类别 | `FWEXT` 里的文件名 | 加载通路 | 可选版本 |
|---|---|---|---|
| 人物 700 | `PCNNP700.BIN` | IPU 热加载器 | 一个版本 |
| 动物 740 | `PCNNP740.BIN` | IPU 热加载器 | 一个版本 |
| 鸟类 744 | `PCNNP744.BIN` | IPU 热加载器 | V2、V3、V3_CAL、V4、TRUNK1、FIELD1 |
| 车辆 750 | `PCNNP750.BIN` | IPU 热加载器 | 原版、CAL |
| 飞机 754 | `PCNNP754.BIN` | IPU 热加载器 | 一个版本 |
| 自动模式动物 | `QDATA_ANI.BIN` | Route B | V1、CAL、V2 |
| 自动模式车辆 | `QDATA_VEH.BIN` | Route B | V1、CAL、V2 |

两个新增版本的默认与说明（D16、D17）。鸟类 744 类的默认版本是 FIELD1（2026-12-20 定为 TRUNK1，2026-12-21 按用户的变更改为 FIELD1）。图形界面里 TRUNK1 的说明是「来自贴吧用户 残念ながら. 的鸟类对焦模型，据测试是目前效果最好的模型」，FIELD1 的说明是「来自贴吧用户 残念ながら. 的另一款鸟类对焦模型，在 TRUNK1 的基础上减少了误报」。FIELD1 没有本项目的真机验证记录，D4 把它与 V4 的对比列为必做项（见 RA19）。

卡上资源的本地目录（D15）。`card-assets/` 在 worktree 根目录，已加入 `.gitignore`。现有 18 个文件，分三个子目录：`ipu/` 11 个（expeed7-models 的 9 个加 TRUNK1、FIELD1），`neupro_s/` 6 个 QData，`filmsim/` 1 个 `ZF_GRAIN.BIN`，合计 24,195,434 字节。每个文件的路径、大小、SHA-256 和来源写进入库的清单 `rules/card-assets.json`，清单入库，文件不入库。图形界面数据构建只从这个目录读取，并按清单核对。

门控与时机（D11）。IPU 通路在四个条件里任一成立时放开：「策略开关」打开，「飞鸟主路模型」选了「高召回雷达」，卡上有 `SNAP*.REQ`，卡上有 `PCNNP_FORCE.REQ`。放开后卡上存在的 5 个 PCNNP 文件全部排队加载。Route B 由「策略开关」或 `ROUTEB_FORCE.REQ` 放开，它读的是卡上保存的 `AFOPT0/1.CFG`，不是菜单的即时状态。「策略开关」默认关闭。

菜单里打开开关时，菜单线程只写请求字并置待保存位。CPU 2 的后台线程看到这个位后把 `af_master_on` 置 1 并重新扫卡排队（`ext_cfg.c:1980-1984`），PCNNP 文件随后由加载器每次读 64 KiB 分步加载，开机或打开后过一小段时间才生效。

Route B 在每次 Core 2 重新初始化前都会被调用，只有正在录像或人脸模型（Slot 3 的 `FACENP.BIN`）已提交时才跳过（`z8_route_b_loader.c:541-556`）。上游注释说只在开机第一次执行，比代码严。它要求那一刻卡上保存的 `AFOPT` 配置里开关是打开的，所以打开开关后重启一次是稳妥的做法。第一次 Core 2 初始化时存储卡是否已经可读，从代码看不出来，归 D4 实测。

两条通路都是先在缓冲区完成校验再提交，校验不过就不碰生效中的权重，没有「失败后再恢复」的动作。IPU 通路提交后遇到 `SAFE.FLAG` 或待机，用 ROM 备份回滚（`z8_ai_async_loader.c:2229-2248`）。Route B 遇到 `SAFE.FLAG` 直接跳过。副路高清加速（`M1U480.BIN`）运行并退出后原厂 QData 被恢复，卡上的 QData 替换要在下一次 Route B 执行时才重新套用，这是上游的行为。

打开「策略开关」不只换权重。它同时打开 z8-extended 的整套对焦策略：场景预设默认「飞鸟生态」、对焦风格「标准」、遮挡续追开、部位稳定开、防背景抢焦开、Wave 2 眼部精修开，副路高清加速默认开启（`modules/face-priority/ui/z8_ai_bluebox.c:396-406`）。其中 Wave 2 和副路高清加速依赖 `BIRDNP.BIN`、`M1U480.BIN` 这些本项目不分发的文件，没有文件时它们只是设置上开着。ModFusion 05.01.p1 的模型层是只换权重，这一点变了。场景预设选「自定义 CFG」只让主体选择回到原厂档，Hook B1 的 5 个功能仍按默认掩码生效，SubjectPolicy 仍启用，所以它分不开权重的效果和对焦策略的效果。能看到的加载证据只有一处：「对焦策略」页第 8 行「飞鸟主路模型」选雷达时的 `(RD)` 角标。

做法。固件不再写任何模型体，模型体和 PCNNP 描述表在合成镜像里保持原厂。

- 图形界面的「自定义对焦优化模型」卡片保留，类别与版本目录不变（`model_catalog.py`）。选择结果改为决定投放到 `FWEXT` 的文件：选「原厂」的类别不放文件，选某个版本就把 expeed7-models 里对应的文件按上表的固定文件名放进 `FWEXT`。V2、CAL 这类带后缀的文件要改名。
- 图形界面对 `FWEXT` 的管理规则（C12）：它只拥有 8 个固定文件名，即 7 个模型文件名加 `ZF_GRAIN.BIN`。生成时，输出目录里已有 `FWEXT` 不再报错。现在的 `write_fenestra` 遇到已存在的目录就报错，并且只建空目录（`controller.py:253-265`）。对这 8 个名字，选了非原厂版本的类别写入或覆盖对应文件，选「原厂」的类别删除对应文件。`ZF_GRAIN.BIN` 默认写入（D14），界面上有一个复选框可以不放，不放时删除它。其他文件一律不动，报告里列为「不是本程序管理的文件」。每次写入、覆盖和删除都列进报告。用户把输出目录直接选在存储卡根目录时，这套规则同样适用。
- 图形界面的帮助页和用户指南写明：模型要生效必须在相机上打开「策略开关」，QData 要在打开后重启一次。帮助页如实写明打开开关会带来整套对焦策略，并说明其中哪些项可以在菜单里单独关掉、哪些不能。用户指南另给一个高级做法（C13）：只想换权重、不动对焦策略的用户，可以关闭「策略开关」，在 `FWEXT` 里放两个空文件 `PCNNP_FORCE.REQ` 和 `ROUTEB_FORCE.REQ`。这是上游的机制，只写进文档，图形界面不代放。
- 报告里新增卡上资源文件清单 `card-models.json`：每个投放文件的固定文件名、来源版本、SHA-256，含 `ZF_GRAIN.BIN`。
- `pcnnp.py`、`qdata.py`、`models.py` 里向 MAIN 写模型体的逻辑退役，`CATEGORIES` 目录保留给图形界面。`release.py` 的用户侧流程简化为应用补丁和重封，不再逐组合写模型。`model-combinations.json` 和 1920 组合表不再生成。原来的 QData CRC 修正取消。
- z8-extended 自己的配套模型（`BIRD_C2.BIN`、`M1U480.BIN`、`FACE_C2.BIN`、`FACEMDL_A1A.BIN`、`BODYNP.BIN`、`PCNNP74R.BIN`、手册推荐的 `FACENP_V3_PCS16.BIN` 等）不在公开的 expeed7-models 仓库里，本项目不分发。公开仓库里有旧版的 `FACENP.BIN`、`FACENP_V2.BIN` 和 `BIRDNP.BIN`。用户指南说明这些是可选项，由用户自备。
- 编译 exe 时，`card-assets/` 的 18 个文件照现在的做法打包进图形界面可执行文件（`build_gui_data.py` 核对哈希后复制，Nuitka `--include-data-files` 打包）。可执行文件因此增大约 24 MB，其中约 19 MB 现在就已经内嵌。
- 使用手册（D19）。`manuals/` 下两份 PDF：`Z8-Beginner-Guide.pdf`（4,214,057 字节，SHA-256 `76ead8275089f133a7580dd66807313757d48e49f6be1134d7dbb137ddf67d11`，面向初级用户）和 `YCXz8固件功能及使用说明.pdf`（4,900,649 字节，SHA-256 `2b67bd3260a509f6804daef07522968ddb2b03fa12b5df18f79ab59de695aa9e`，详细功能说明）。数据构建时核对哈希，并改用 ASCII 文件名 `Z8-Beginner-Guide.pdf` 和 `YCXz8-firmware-manual.pdf` 放进数据目录。`companion_tools.py` 的清单加两项，显示标题分别是「入门指南（初级用户）」和「固件功能及使用说明（详细）」，说明文字写明作者是 YCX81。打开方式沿用 F LUT 包的做法：释放到工具缓存目录后交给系统默认程序。`manuals/` 已加入 `.gitignore`。

核对（S7）：图形界面产出的 `FWEXT` 目录里，8 个固定文件名中出现的每个文件与 `rules/card-assets.json` 记录的源文件逐字节相同，选了「原厂」的类别或取消勾选的 `ZF_GRAIN.BIN` 不存在。`card-assets/` 里的每个文件与清单一致，`git status` 里不出现这个目录。不是本程序管理的文件不核对，只列进报告。改名只能在同一类别内进行，IPU 文件的 64 字节清单头里的 `slot_id` 必须与文件名对应的槽一致。

验证（D4、D10）：卡上文件方式的模型功能要在真机上重新验证，见 5.3。仿真器不模拟 IPU 和 Core 2，热加载在仿真器里是否完成不作为证据。


### 4.7 审计与对账

对账表 `rules/reconciliation.json` 按新底座重建。需要的条目：

| 位点或区间 | 各方 | 处置 |
|---|---|---|
| `0x4032E130` | `z8ext`（链首）、card-wav（桩）、spaf（经链） | 三方链，终写者是链 |
| 身份位点（`0x410129FC` 起 12 字节、`0x4164AA90` 起 9 字节、`0x44F64954` 起 9 字节、`0x401FE060` 起 4 字节、横幅） | `z8ext`、身份层 | 身份层终写 |
| `0x41184D8C` | `z8ext` | 叠加层不改 |
| `0x40F3E78C` | NFP、spaf blob | 等价点跳板，规则不变 |
| `0x44F16050` 起 32 字节（RAM `0xA02AAB050`） | card-wav、尾部层 | 尾部层延长可执行映射的终点。前像是 card-wav 的记录 |
| 镜像末 13 字节 | 身份层 | 身份层终写，区间 `0x44F74FF3..0x44F75000` |
| `0x401680E8` | card-wav | 单写者 |
| spaf 被剔除的 32 个钩子 | spaf、`z8ext`（其中 `0x403DB694`、`0x40D60EC8` 等由底座钩住） | spaf 不写，底座的钩子保留 |

其他审计的调整：

- 底座完整性审计（新增）：合成镜像里，除了 ModFusion 各层的写入集和对账表里登记的位点，其余字节等于底座。
- NFP 窗口完整性审计（新增，`audit/nfp_windows.py`，C7）：bundle 的 `manifest.json` 列出 1576 个应用窗口和 451 个回退窗口。合成镜像在这些窗口里等于底座，对账表里有处置的位点除外。`harvest/nfp.py` 和 `tests/test_nfp_parity.py` 由它取代。
- 自有单元只读审计（新增）：spaf 的 core 和 arena 在换窗之后，没有以自身地址为目标的存储指令和指向自身的绝对字面量。
- 字符串 id 审计：NFP 的申报区间按 v0.5.2 去掉 About 之后的情况盘点确定（预计 3137 到 3262，以盘点为准）。z8-extended 的区间盘点它的文本处理器和帮助页文本后加入，已知的有 `0x1F40..0x1F4A` 和 `0x1F50..0x1F6F`。spaf 的 `0xFAD` 和 card-wav 的 `0xFAE..0xFC2` 与两个区间都不冲突，保持不变。
- 菜单窗口核对（`menus.py:29-32, 90-104`）：`0x403AF53C` 起 0x2000 字节的窗口仍要求底座等于原厂（实像核对通过）。`0x403DB694` 起的窗口改为：底座在这一处只有 z8-extended 的页面查找钩子（指向 `ext_menu_page_lookup` 的一个 `b`），窗口其余字节等于原厂。spaf 剔除的 32 个钩子逐个列出位点和底座上的现状，每一处要么等于原厂，要么由底座的钩子占用并注明归属。
- RAM 别名普查和指针审计：规则不变。默认镜像长度改为 81,874,944 字节。`0x44F16050` 处记录里的两个文件映射指针进入指针审计。
- 审计报告改写到 `docs/analysis/conflicts-z8ext-c471.md`。

### 4.8 发布侧与图形界面

- `scripts/build_release_patch.py` 重新生成补丁和 v4 清单。只有一份固件，组合表不再生成。清单里去掉组合表一段，改记卡上模型文件清单 `card-models.json`。文件名不变，仍是 `Z_8_AIO_0501p1.patch`（D6）。`device_verified` 先置为 false。新产物落盘前，把同名的旧文件移入带 Build ID 的存档目录（r32 换底座时的先例）。发布说明写明新的 Build ID 和 SHA-256。
- 16 字节原厂子串规则和补丁格式不变。
- 图形界面数据（`scripts/build_gui_data.py`）：模型文件和 `ZF_GRAIN.BIN` 改从 `card-assets/` 读取并按 `rules/card-assets.json` 核对（D15）。许可文件改为 `refs/z8-extended/` 的 `LICENSE` 和 `NOTICE.md`，NFP 的 `NOTICE.md` 取 v0.5.2，F-LUT 包改为 v0.5.2（1,588,621 字节，SHA-256 `ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53`，LUT 数据与 v0.5.1 相同）。
- 图形界面（`src/z8aio_gui/`）：版本号不变（D6）。帮助窗口的来源标签、功能分组和组件表按新底座重写。`controller.py` 改为创建 `FWEXT` 目录并按 4.6 投放模型文件，`__main__.py` 的自检和 `app.py` 的帮助文案同步（D7、D10）。`model_catalog.py` 的类别与版本目录不变，选择结果改为决定投放哪些文件。
- 模型说明与署名（D17、D18）：`model_catalog.py` 里两个新增版本的说明按 D17 的原文。来源写「百度贴吧尼康吧 吧友 残念ながら.，项目 E7.5-preview」，附链接 https://tieba.baidu.com/p/11307392932。README 的致谢和 `docs/release-assets.md` 同样署名。`rules/card-assets.json` 里这两个文件的来源字段写同样的内容。
- 滤镜槽管理工具的改写（D7）：`scripts/build_gui_data.py` 读入 `refs/nikon-slot-manager/Nikon-Slot-Manager.html`（固定在 `c4753af`），先核对源文件的 SHA-256，再把全部大写的 `FENESTRA` 记号替换成 `FWEXT`（源文件里共 113 处）。其中有一处按目录名查找并创建目录的逻辑（`resolveFenestraDir`，第 6695 到 6707 行）、两处匹配目录名的正则（第 6787、6790 行）和一处导出文件名（第 6903 行），它们都是大写字面量，整体替换能覆盖到。`Fenestra` 和 `fenestra` 两种写法只出现在变量名和界面文字的键里，不动。改写后的文件写进数据目录，哈希记入 `companion_tools.py`。测试覆盖三件事：改写结果里没有 `FENESTRA`，两次改写结果相同，目录查找逻辑改写后按 `FWEXT` 工作。改写后工具不再认旧的 `FENESTRA` 目录，与「改名、不并存」的升级说明一致。这个工具在浏览器里的实际行为由用户在关卡九之前人工确认一次。LUT 转 NP3 工具不含目录名，不改。
- 升级说明（D7）：z8-extended 在卡上同时有 `FWEXT` 和 `FENESTRA` 两个目录时，配置从 `FWEXT` 读。只有一个例外：4 个人脸模型文件在 `FWEXT` 里凑不齐、`FENESTRA` 里齐全时，这 4 个文件转到 `FENESTRA` 读（`core/runtime/cardslot/paths.h:52-85`）。从 05.01.p1（r32 底座）升级的用户，用户指南要求把卡上的 `FENESTRA` 文件夹改名为 `FWEXT`，不要两个并存。
- z8-extended 的署名条款（`NOTICE.md:14-24`）要求再分发时保留版权声明、标明修改和以 GPL-3.0-only 公开源码。README 和发布说明按条款写。本项目自有代码是 AGPL-3.0，GPL-3.0-only 的代码可以并入。

### 4.9 文档

| 文档 | 变化 |
|---|---|
| `BASELINE.md` | 子模块表、字体与工具链记录、新底座的哈希、新冻结。r17、r31、r32 的记录保留为历史 |
| `README.md` | 项目简介、功能概览、已知限制、许可、致谢按新底座重写。「已知限制」里关于 `ZF_GRAIN.BIN` 需要用户自备、本项目不分发的说法要改。致谢加上「残念ながら.」的 E7.5-preview |
| `docs/feature-catalog.md` | 按新底座重写功能清单 |
| `docs/release-assets.md`、`docs/release-user-guide.md` | 发布文件、许可、刷写和回退步骤更新。加 `FENESTRA` 改名为 `FWEXT` 的升级说明，加卡上模型文件和「策略开关」的说明。`ZF_GRAIN.BIN` 由不分发改为随程序分发，发布清单相应改写并写明来源。两份手册记入发布清单 |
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
| S7 | 卡上资源文件与手册 | `card-assets/` 的 18 个文件与 `rules/card-assets.json` 一致，`manuals/` 的两份 PDF 与 `companion_tools.py` 记录的大小和 SHA-256 一致，两个目录都不入 Git。图形界面产出的 `FWEXT` 里只含清单内的文件且逐字节相同 |
| S8 | 单元测试 | 快速套件全过。慢速套件全过 |
| S9 | 双跑一致性 | 两次合成的 MAIN 逐字节相同 |
| S10 | 用户侧流程 | 用补丁加原厂包重建，哈希等于清单值。只有一份固件 |
| S11 | 独立解封 | 用 nikon-fw-key-tool 解出的各模块 CRC 与包 CRC 正确 |
| S12 | 可执行映射记录 | 前像等于 card-wav 的记录，后像只延长终点 |

### 5.2 z8-qemu

自动化项由代理执行，不涉及界面交互：

| 项 | 内容 | 变化 |
|---|---|---|
| V1 | 无卡引导冒烟 | 已在纯底座上通过（208 项，零 panic）。规则不变 |
| V2 | 链上六级探针 | 自有层的探针地址改为 4.4 的新地址：spaf 入口 `0x44F71040`，arena `0x44F72000`，链跳板 `0x44F71800`，N-RAW 跳板 `0x44F71840`，Live 录音保护跳板 `0x44F71880`，默认全开跳板 `0x44F74000`、`0x44F74040`、`0x44F74080`。文本链处理器探针改为 `0x401EE070`。`0x4032DB6C` 与 `0x44F6D0F8` 两处不变 |
| V3 | 激活态引导与探针 | 已在纯底座上通过（带空 `FENESTRA` 卡）。`enabled_mask` 的期望值从 `0x3F` 改为 `0x1FF`，`boot_phase` 期望 2，魔数和字段偏移不变 |
| V3b | `SAFE.FLAG` 旁路 | 新底座查卡根和 `FWEXT` 下的 `SAFE.FLAG`。旧的 `FENESTRA/SAFE.FLAG` 由 cardslot 改写路径（`core/runtime/cardslot/paths.h:103-113`），要实测 |
| V3c | 老卡兼容 | 用带旧配置的 `FENESTRA` 卡验证（z8-extended 的兼容路径） |
| V3d | 新目录 | 用空的 `FWEXT` 卡验证激活，作为图形界面新建目录的对应项 |
| V4 | 读卡证据 | `preadlog.so` 记录到对 `FWEXT` 目录的读取。卡模板按 `FWEXT` 目录名重做 |

仿真器是否按内存权限记录设置页权限，没有确认。V2 在仿真器里通过，不能代替真机对扩展页可执行性的验证。

交互项由用户执行。扩展菜单的巡检按键序列按 z8-extended 的菜单重新确定，由用户确认后才能作为固定序列使用。根页现在是 10 行，第 0 行仍是 Live Photo。

### 5.3 真机

各项必须在真机上做。本表是草案，实施时更新分阶段方案并经用户确认。

| 阶段 | 内容 |
|---|---|
| D1 | 加长后的变长升级包刷入、身份核对、`SAFE.FLAG` |
| D2 | z8-extended 的核心功能：扩展菜单、Live Photo、胶片模拟、3D LUT、C64、竖屏、S&Q |
| D3 | Live 录音保护与自定义快门音的协调。基于完整包验证扩展页能执行（D21） |
| D4 | 卡上模型文件方案，分两组对照。第一组是用户看到的整体效果：「策略开关」关闭对比打开（卡上权重加整套对焦策略）。第二组只看权重（C13）：「策略开关」关闭，卡上临时放 `PCNNP_FORCE.REQ` 和 `ROUTEB_FORCE.REQ`，对比原厂。鸟类类做 TRUNK1、FIELD1 与 V4 的三方对比（D13）。FIELD1 是默认版本（2026-12-21 起），它与 V4 的对比是关卡九签收的必做项（D16、RA19）。两组里 QData 都要求开关或 REQ 在开机时已就绪，所以先放好文件和开关状态，再重启一次。另测「开关关闭时卡上文件不加载」，测试前把「飞鸟主路模型」留在「稳健单路」，并确认卡上没有 REQ 文件。记录打开开关后模型表现发生变化的时间。逐类对比时固定其他设置，并记录场景预设、「飞鸟主路模型」和卡上的文件 |
| D5 | 自定义快门音的听感、换音、连拍 |
| D6 | S&Q 与主体检测录像共存 |
| D7 | 待机唤醒、设置保持、老卡迁移 |
| D8 | z8-extended 的新功能：VIP 人脸优先、副路高清加速、飞鸟雷达、帮助页。加一个场景：「策略开关」打开时对焦策略与单点主体侦测同时生效 |
| D9 | NFP v0.5.2 的新功能：C60 与 C120 RAW 预拍、RAW 不裁切、机内处理预拍 NEF |
| D9b | 颗粒：卡上的 `ZF_GRAIN.BIN` 生效，对比固件内置的默认颗粒。去掉文件后回到内置默认 |
| D10 | 非原厂 QData 卡上文件加 `M1U480.BIN`：副路高清加速退出后恢复成功，原厂分类继续工作。QData 的替换在恢复后是否保持属于上游行为，记录即可 |

### 5.4 回退

第一回退包的身份是 `05.01.p0`，内容是新底座加身份，不含 ModFusion 的三层。它用来区分问题来自底座还是来自叠加层。身份与上一冻结相同，所以这份包必须从新底座新建，不能复用 r32 时期的同名包。彻底回退的顺序是：`05.01.p0`（新底座），r32 底座的 05.01.p1（Build ID `0xF9CAEA98`），原厂 `Z_8_0311.bin`。

## 6. 风险评估

| 编号 | 风险 | 等级 | 预防与应对 |
|---|---|---|---|
| RA1 | 新底座没有经作者真机验证。k5 变体（`04.71.k5`，开 usb-diag）的包里有一份自述通过的真机验证回执，但与我们的构建不是同一份二进制 | 中到高 | 分阶段验证 D1 到 D10。备好第一回退包 |
| RA2 | 没有上游参照哈希 | 中 | 本机双跑一致，哈希入 BASELINE。字体和工具链固定 |
| RA3 | NFP 的 C 单元用预编译字节而不是本机重编 | 低 | 这 3 个单元不被重定位。预编译字节就是上游发布的字节，核对过大小、哈希和源码配方 |
| RA4 | 仿真器对新底座的覆盖能力 | 低 | 引导试验已通过。新功能的画面效果仍以真机为准 |
| RA5 | 升级包比现在再长 16 KiB | 低到中 | 同一套变长封包机制。D1 验证 |
| RA6 | z8-extended 的新功能与自有层的语义交互 | 中 | 快门声音门、Live 录音判定、S&Q 逐项静态分析，D3 到 D6 验证 |
| RA7 | 卡上模型依赖 z8-extended 的加载器：异步加载，门控是四个条件的「或」，Route B 的时机取决于卡上保存的配置 | 中 | 用户指南写明。D4 实测时机和「不加载」的前提条件 |
| RA8 | 自有单元改到尾部原地执行，依赖延长后的可执行映射 | 中到高 | 记录的格式与 card-wav 的相同，只延长终点。前像断言。V2 的链上探针。真机验证在完整包的 D3 做（D21） |
| RA12 | 「策略开关」同时打开 z8-extended 的整套对焦策略，不再是只换权重。场景预设选「自定义 CFG」不能关掉 Hook B1 | 中 | 用户指南和帮助页如实写明，并给出 REQ 文件的只换权重做法。D4 用两组对照分开权重与策略的效果 |
| RA13 | 滤镜槽管理工具靠字符串替换改到 `FWEXT`，没有浏览器内的自动测试 | 低到中 | 测试断言替换完整且结果确定。用户在关卡九之前人工确认一次 |
| RA14 | 发布物的文件名与上一冻结相同 | 低 | 靠 Build ID 和 SHA-256 区分。分发前把旧文件移入存档目录。发布说明写明 |
| RA15 | `z8-qemu` 的变长 MAIN 支持靠自有分支维持，YCX81 模拟器的迁移没有做 | 低 | BASELINE 记录分支状态。迁移另行安排（D12） |
| RA16 | `ZF_GRAIN.BIN` 是从尼康固件提取的资产。z8-extended 的合规声明明确不分发它，本项目 README 和 `docs/release-assets.md` 此前也把它列为不分发。按 D14 纳入后，发布说明和许可清单如实写明来源，分发风险由维护者承担 | 中 | 文档如实写明。发布前由维护者在关卡八确认 |
| RA17 | TRUNK1 与 FIELD1 来自个人发布的项目，只做过结构核对。发布条件是署名（D18），许可条款没有明文 | 中 | 图形界面和文档署名并附项目链接。`rules/card-assets.json` 记录来源 |
| RA18 | 图形界面可执行文件因内嵌卡上资源而增大约 24 MB | 低 | 沿用现有的核对机制。体积上限按新体积调整 |
| RA19 | 鸟类的默认版本 FIELD1 没有本项目的真机验证记录 | 中到高 | D4 把 FIELD1 与 V4 的对比列为必做项，并记录它与 TRUNK1 在误报上的差别。FIELD1 不过关时默认改回 V4（或用户届时指定的版本），图形界面重新构建 |
| RA20 | 两份手册的版权归 z8-extended 作者 | 低 | 帮助窗口「组件与许可」和 `docs/release-assets.md` 列出来源，不改动 PDF 内容 |
| RA9 | 许可变化 | 低 | 按 z8-extended 的署名条款更新文档和许可清单 |
| RA10 | 上游没有 tag，按提交固定 | 低 | BASELINE 记录提交。升级底座时重新走关卡二和三 |
| RA11 | 语义扫描引擎没有移植 | 中 | 本次靠现有的单写者、对账和新增的三项审计。引擎移植后补做一次全量扫描 |

## 7. 未解决问题

### 7.1 需要用户决定的事项

| 编号 | 事项 | 相关主张 |
|---|---|---|
| Q6 | 真机分阶段的最终方案和执行时间。其余五项已于 2026-12-20 定案，见 1.4 的 D5 到 D9 | 5.3 |

### 7.2 待验证事项

| 编号 | 事项 | 由哪一步解决 |
|---|---|---|
| U1 | 现有 z8-qemu 能否引导新底座 | 已解决：能（见 5.2） |
| U7 | 可执行映射记录的消费方，以及仿真器是否按它设置页权限 | 真机 D3。V2 只能证明仿真器里能执行 |
| U8 | 「策略开关」打开后模型的实际生效时间，以及飞鸟雷达角标之外还有什么可见证据 | D4。用户正在真机上做前置测试 |
| U9 | TRUNK1 与 FIELD1 在真机上的检测表现，以及它们与 V4 的差别 | D4 |
| U2 | `--with-nfp-bundle` 路径的产物与试构建的 `--with-nfp` 路径是否逐字节相同 | 已解决：相同。计划甲 Task 4 的慢速测试 `test_base_reproduces_twice_and_matches_pins`（2026-12-21）在 `98047ab` 上两次构建的五个哈希与 Build ID 等于当时的固定值，也等于试构建的值（MAIN SHA-256 `6e842be40127a05a5b51b7dce873226a3a0c2e4343d97c82dc5583e07e467067`，Build ID `0x99ad0473`，这两个值是 `98047ab` 的历史值）。底座升级到 `80f3a63` 后（底座升级计划 Task 2，2026-12-21），同一测试在 `80f3a63` 上再构建两次，两次逐字节相同，五个哈希与 Build ID 等于新固定值（MAIN SHA-256 `fbed84c95c5cbf86e5bb0ab24a51bcff08186ac69e977026b9bea0c8aac5c422`，Build ID `0xABB06030`）。`80f3a63` 没有 `--with-nfp` 的试构建，这一项在 `80f3a63` 上没有重做；bundle 的 `v050_bundle.bin` 和 `manifest.json` 与 `98047ab` 的逐字节相同 |
| U3 | z8-extended 的字符串 id 区间全集 | 已解决：盘点在 `docs/analysis/base-z8ext-c471-inventory.json`（计划甲 Task 5，2026-12-21）。文本处理器区间 `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F`。扩展菜单 bank 里有 7 个单个 id（`0x1F50`、`0x1F51`、`0x1F53`、`0x1F54`、`0x1F60`、`0x1F6C`、`0x1F6D`）和 4 个区间（`98047ab` 时按地址排序：`0x401B77FC` 处起 id `0x1F5D`、长 2，`0x401B7818` 处起 id `0x1F54`、长 6，`0x401B788C` 处起 id `0x1F52`、长 14，`0x401B78E8` 处起 id `0x1F60`、长 11；`80f3a63` 时按地址排序：`0x401B7B00` 处起 id `0x1F5D`、长 2，`0x401B7B1C` 处起 id `0x1F54`、长 6，`0x401B7B90` 处起 id `0x1F52`、长 14，`0x401B7BEC` 处起 id `0x1F60`、长 11），都落在 `0x1F50..0x1F6F` 内。NFP 字符串 id `3137..3262` |
| U4 | spaf 剔除的 32 个钩子在底座上的现状 | 已解决：同一份盘点（计划甲 Task 5，2026-12-21）。28 个等于原厂（`STOCK`，没有归属者），4 个已被改写（`CHANGED`，归属者都是 `z8ext`） |
| U5 | 新底座在真机上的稳定性 | D1 到 D10 |
| U6 | 非原厂 QData 卡上文件与 `M1U480.BIN` 共存时的恢复行为 | D10 |

## 8. 关卡与顺序

| 关卡 | 内容 | 通过标准 |
|---|---|---|
| 一 | worktree 环境、子模块、快速测试基线 | 快速套件在改动前全过 |
| 二 | NFP bundle、底座构建、复现门禁 | S1、S2 |
| 三 | 底座盘点与冲突审计的文档 | 盘点文档提交。4.7 的对账表草案齐全 |
| 四 | 纯底座合成加身份，第一回退包 `05.01.p0` | S3 到 S6、S9。z8-qemu 的 V1 到 V4 |
| 五 | card-wav 层与可执行映射的延长 | 审计通过，含 S12。V2、V4 复跑。产物先上真机（D3） |
| 六 | spaf 层与默认全开 | 审计通过。V2、V3 复跑 |
| 七 | 卡上模型文件方案：`card-assets/` 与入库清单、图形界面的文件投放（含 `ZF_GRAIN.BIN`）、文档 | S7 |
| 八 | 发布物、图形界面数据（含滤镜槽管理工具的改写）、文档 | S8、S10、S11。文档齐 |
| 九 | 模拟器交互核验与真机分阶段 | 用户执行并签收。签收后 `device_verified` 改为 true |

关卡二不过时不要往下做。关卡五和关卡六连续进行（D21），真机验证基于完整的 05.01.p1，扩展页能否执行先由 V2 在模拟器里证明。

## 9. 底座升级到 z8-extended main `80f3a63`（2026-12-21，D20、D21）

### 9.1 事实

- `origin/main` 的头是 `80f3a63bf7f56cbee4738c138c46f388f0c49529`（2026-12-21 10:44），比 `98047ab` 多 3 个提交，没有 tag，没有 Release 资产。`98047ab` 是它的祖先。
- `6a54e6d` Release C 4.71（04.71.p3）：C64 bank 与关机持久化、双徽标 HUD、鸟类与人脸修复、打包器。`e092527` 人脸优先与对焦：LAND5 眼部救援、太阳穴假眼抑制。`80f3a63` 胶片模拟：HDA1 连拍时清零 Lane 6 的临时栈指针。
- 47 个文件，增加 2324 行，删除 340 行。改动在 `modules/face-priority`、`modules/ai-af`、`modules/filmsim-hdf`、`modules/live-photo`、`modules/c64-slots`、`core/runtime/ext_menu/ext_cfg.c`、`core/runtime/pb-fix37/runtime.c`、`core/include/z8_nf_shared.h`、文档和测试。
- 没有变的部分：`core/pipeline/builder.py` 没有改。`build.py` 只把 `--tag` 的默认值从 `p2` 改成 `p3`。`compat/nfp/relocate_nfp.py` 与 `compat/nfp/apply_nfp.py` 没有改。NFP 的固定提交不变。
- 第 2.2 节里的哈希、Build ID 与地址是 `98047ab` 的值，属于历史。`80f3a63` 的值见 `BASELINE.md` 和 `docs/analysis/base-z8ext-c471-inventory.json`。7.2 的 U3 行列了 `98047ab` 和 `80f3a63` 两组地址。附录 B 已按 `80f3a63` 更新，搬动的行同时注出 `98047ab` 的旧值。
- `80f3a63` 底座（底座升级计划 Task 2，2026-12-21）：MAIN SHA-256 `fbed84c95c5cbf86e5bb0ab24a51bcff08186ac69e977026b9bea0c8aac5c422`，升级包 SHA-256 `7e23b1e1d78b3ef5fda41813c400495d260438d67a283efacded34ea69535f64`，Build ID `0xABB06030`。第一回退包 `05.01.p0`（Task 3）：MAIN SHA-256 `91a3b724924beafa660a79f15af6cef5a5909933e1bbcc9083f172bc1eeb58bf`，升级包 SHA-256 `a9079e4072478bc6ef2b55075b18f650c4d5c30df9b56a1be32b1b1b8973e9f4`，Build ID `0x8F848684`。完整记录见 `BASELINE.md` 和 `docs/analysis/base-z8ext-c471-inventory.json`。

### 9.2 评估方法

用计划甲的钉定值做尺子：bundle 的三个哈希，底座的五个文件哈希和 Build ID，六项形态断言，两个符号，37 个位点，11 个区域，字符串 id 区间。每一处不符都是一个适配项，必须有证据：地址变了就给出新的反汇编或 `llvm-nm` 输出，字节变了就解码新的内容并说明归属。位点的状态从原厂变成已改，说明 z8-extended 在 ModFusion 依赖的位点上新打了钩子，这类位点单列成表，交给叠加层兼容性分析和计划乙。区域与原厂不再相同，属于设计层面的发现，停下来报告。

### 9.3 调整内容

- `refs/z8-extended` 固定到 `80f3a63bf7f56cbee4738c138c46f388f0c49529`。
- 底座身份跟随上游默认，改为 `04.71.p3`（C6 的原则）。
- bundle 目录 `build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2/`，底座目录 `build/base-z8ext-c471-80f3a63/`。`98047ab` 的两个目录原样保留，不覆盖。
- 重定位器没有改，所以 bundle 的字节应当与 `98047ab` 的相同。不相同就停下来报告。
- 底座的哈希、Build ID、形态断言的地址、符号地址、位点状态和解码地址按 9.2 的证据更新。
- 第一回退包的身份仍是 `05.01.p0`（5.4），Build ID 变化。QEMU 的 V1、V3、V3b、V3c 在新回退包上重跑（2026-12-21 已重跑，全部通过，结果见 `docs/manual-verification.md` 第十节）。
- 记录：`BASELINE.md` 加新底座的一节，`98047ab` 的一节保留为历史；盘点和对账表草案重新生成；刷机文档的回退包行；本文件附录 B 的地址和 U2。

### 9.4 路线

1. 底座升级（9.3），产出新底座、盘点、回退包和 QEMU 结果。
2. 独立子代理做叠加层兼容性分析，只读。对象是 z8-card-wav 和 z8-single-point-subject-detection 两层现有的冲突处理和集成方式，包括 Live 录音保护、N-RAW 画质菜单重映射、扩展拍摄菜单库持久化修复。内容是这些处理在 `80f3a63` 底座上是否仍然正确，是否与 NFP v0.5.2 和 z8-extended 的新功能产生新的冲突、依赖或耦合，是否需要新补丁，已有的新补丁是否正确。报告提交到 `docs/analysis/`，只给结论，不改代码，由用户决策。
3. 计划乙按用户的决策编写：`compose()` 切换，对账表，三项新审计，尾部四页布局与可执行映射延长，card-wav 层，spaf 层，V2 和 V4。
4. 计划丙：卡上模型文件，图形界面（鸟类默认 FIELD1，使用手册），滤镜槽管理工具改写，发布物与文档，移除 `refs/fenestra-z8`。计划丙的产物是完整的 05.01.p1，在它上面做完整的 QEMU 验证。
5. 关卡九由用户在完整包上执行。

### 9.5 关卡的调整（D21）

关卡五和关卡六连续进行。关卡五的产物不再单独上真机。扩展页能否执行先由 V2 的链上探针在模拟器里证明，真机验证在完整包的 D3 阶段做。5.3 的 D3 行和 RA8 已按此修改。

## 附录 A：证据与分析产物

调查与试构建期间它们都在 `/tmp/opencode/` 下，不在任何仓库内。2026-12-21 清理之后多数已不在盘上，本文引用的是当时的结论。

| 路径 | 内容 |
|---|---|
| `agent-a/report.md` | z8-extended 的构建、内存地图、NFP 兼容层、模型加载、卡目录、钩子清单、许可的调查报告 |
| `agent-b/report.md` | ModFusion 合成流水线、地址依赖分类、发布侧、图形界面、在途分支进度的调查报告 |
| `agent-c/report.md` | NFP v0.5.2 的变化、Release 资产核对、ModFusion 消费方式的调查报告 |
| `spike-z8ext/` | 试构建的脚本、日志和产物。`run.sh` 是构建脚本，`c_unit_hook.py` 是 C 单元导入钩子，`driver.py` 在同一进程里运行上游的 `build.py` |
| `spike-z8ext/fonts/` | 下载的 `NotoSansSC[wght].ttf` 和 `OFL.txt` |
| `spike-qemu/` | 仿真器引导试验的脚本、两次运行的输出目录、卡副本和逐项分析脚本 |
| `recon-qdata-check.py` | 原厂与 6 个优化版 QData 的 CRC32 与结构检查 |
| `recon-crc-const-scan.py`、`recon-m1-restore-disasm.txt` | 期望 CRC 在底座里的定位与反汇编 |
| `recon-base-vs-sites.py` | 底座与原厂的差异、位点核对、模型体核对 |
| `recon-zero-runs.py` | 底座的零区清单与归属 |
| `recon-spaf-readonly.py` | spaf 两个单元的存储指令核对 |
| `recon-nraw-site.py` | `0x40F3E78C` 与处理器的反汇编 |
| `upstream/z8-extended`、`upstream/NikonFirmwarePatch` | 调查用的上游克隆 |
| `upstream/expeed7-models` | expeed7-models 上游的克隆，HEAD 等于 ModFusion 的固定提交 |
| `card-assets-manifest-draft.json` | 复制进 worktree `card-assets/` 的文件的路径、大小、SHA-256 和来源（草稿） |
| `recon-k5-romref-compare.py`、`recon-expeed7c.py` | k5 参考包的 ROM 区与试构建底座的对比，k5 模型文件与 expeed7-models 的对应 |

## 附录 B：新底座的关键地址

表里的地址是 z8-extended `80f3a63` 底座的值。搬动过的行同时写出 `98047ab` 的旧值，逐项证据见 `BASELINE.md` 的变化对照表。

| 地址 | 含义 |
|---|---|
| `0x4032E130` | 文本链首，`b 0x401EE070` |
| `0x401EE070` | `live_ui_menu_text`，处理 id `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F` |
| `0x401FDD84` | 落空出口，`b 0x4032E134` |
| `0x4019F020` | `runtime()`，局部符号 |
| `0x4019FB0C` | `wanted()`，局部符号 |
| `0x40F3E78C` | NFP 的 Q3 单项更新位点，`b 0x40951510` |
| `0x40951510` | Q3 重映射处理器，10 条指令 |
| `0x40192C7C` | `m1_restore_rom_qdata_copy`。`98047ab` 时在 `0x401922A0`，`80f3a63` 平移 0x9DC |
| `0x40192D98`、`0x40192DA0`、`0x40192DB4`、`0x40192DB8` | 车辆与动物 QData 的期望 CRC。`98047ab` 时在 `0x401923BC`、`0x401923C4`、`0x401923D8`、`0x401923DC`，四个字本身不变 |
| `0x41184D8C` | 引导拷贝终点，`0x40C00000` |
| `0x403DB694` | z8-extended 的页面查找钩子。位点不动，`80f3a63` 上跳转目标是 `0x401B7C2C`（`98047ab` 时是 `0x401B7928`） |
| `0x403AF654` | About 的分派位点，底座上仍是原厂 |
| `0x404CC4C8`、`0x404D3128` | S&Q 的 i 菜单钩子，与 NFP 的构图标记串链。位点不动，`80f3a63` 上跳转目标是 `0x401C2310` 和 `0x401C23C4`（`98047ab` 时是 `0x401C200C` 和 `0x401C20C0`） |
| `0x40EA3638` | `live_writer_wrap`，调用 NFP 的 `0x409F32AC` |
| `0xA1171B090` | z8-extended 的控制块 |
