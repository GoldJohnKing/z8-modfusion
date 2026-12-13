# z8-modfusion 集成 fenestra-z8 V71.7-r31 设计方案与实施计划独立审计报告

审查日期：2026-12-13。
审查模式：全只读独立审计，未修改任何代码与仓库历史。
审查对象：`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`（原设计方案）与 `docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`（原实施计划）。
最终结论：状态 B（有条件通过，修正后可以实施）。

## 1. 审计概述

本次审计的结论是：状态 B（有条件通过，修正后可以实施）。原设计方案的总体技术方向成立，但设计方案与实施计划存在 7 项重大问题（P1）、7 项一般问题（P2）和 4 项改进事项（P3），其中多项会直接导致实施阶段测试失败、自动化冒烟报错或真机第一回退包无法生成，必须在动工前修订方案与计划并通过复核。

审计目标与范围：独立核验主项目 `z8-modfusion` 将上游底座升级到 `fenestra-z8` V71.7-r31（No-Fenestra Pure EL1）的技术可行性，以及两份待审文档的准确性与可执行性。

审计方法与独立性保障：在阅读原设计方案和原实施计划之前，本轮审计先完成四项完全独立的只读取证工作。第一步，直接检查主仓库与 8 个子模块的 Git 状态、提交历史和清单。第二步，通读 `src/z8aio/`、`src/z8aio_gui/`、`scripts/`、`rules/reconciliation.json` 与全部测试文件，重建代码依赖图。第三步，使用 Capstone 反汇编原厂 C 3.11 镜像 `build/inputs/stock_main.bi`、r17 底座 `build/base-r17/main.main`、现行合成镜像 `build/aio/main.main` 及四个非 fenestra 上游仓库产物。第四步，通过 `git show` 读取上游 `nofenestra_overlay.zlib` 在内存中无落盘重建 r31 镜像（逐字节匹配上游公布的 SHA-256 `34ab1a4d...` 与 Build ID `0xB99C5FF2`），运行全量写集交叠、自由窗口、NFP 等价、RAM 别名、存储设置区与完整合成仿真，然后才对照审查原设计方案和原实施计划。

执行边界核对：本次审计全程只读，未修改、新增或删除工作区任何文件，未更改任何 Git 分支、子模块指向或历史，未运行会改变工作区状态的构建或刷机操作。

文档约定：下文的「原设计方案」指 `docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`，「原实施计划」指 `docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md`。

## 2. 审计基线

经只读 Git 命令与文件哈希核验，当前工作区真实基线如下（结论等级：已证实）：

| 仓库或组件 | 远程地址或路径 | 分支或标签 | 实际 Commit SHA | 工作区状态 |
|---|---|---|---|---|
| `z8-modfusion`（主仓库） | `https://github.com/GoldJohnKing/z8-modfusion.git` | `main`（tag `v1.0.0/05.00p1`） | `f2c4ef92cf60deddad3f2601495a8ad658457e2c` | 已跟踪文件干净；仅 3 个未跟踪文档 |
| `refs/fenestra-z8`（当前检出） | `https://github.com/YCX81/fenestra-z8.git` | detached HEAD（tag `v71.7-r17`） | `fe56c7e55abd7ed984de2c0b06b97d91ec2465e4` | 干净，无本地修改 |
| `refs/fenestra-z8`（r7 参照） | 同上 | tag `v71.7-r7` | `fd5c1dc7ddd1e4180c57bd6dd57c88343a6a6965` | 本地 Git 对象库可只读访问 |
| `refs/fenestra-z8`（r31 目标） | 同上 | `z8-c311` / `origin/z8-c311`（无 `v71.7-r31` 标签） | 代码文档终点 `a2bd99b4fb63e370a127e4b5fc690d20d4239420`；分支尖端 `ee81d1801940205261907556d4a2089361e65a97` | 尖端相对 `a2bd99b4` 仅替换英文文档截图，零代码与零固件字节变化 |
| `refs/NikonFirmwarePatch` | `https://github.com/XinmiaoZhao/NikonFirmwarePatch.git` | tag `v0.5.1` | `25fefa1e17f321ee285bea77b3c54427f9912e4b` | 干净，与 `build/inputs/nfp-v0.5.1` 源码完全一致 |
| `refs/z8-single-point-subject-detection` | `https://github.com/South-Bridge/z8-single-point-subject-detection.git` | tag `v36-lite` | `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0` | 干净 |
| `refs/z8-card-wav` | `https://github.com/PIPA12344/z8-card-wav.git` | tag `v0.1.1` | `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6` | 干净 |
| `refs/expeed7-models` | `https://github.com/YCX81/expeed7-models.git` | `main` | `a42d18480b2ddc098610d267b046e715d3601661` | 干净 |
| `refs/z8-qemu-ycx81` | `https://github.com/YCX81/z8-qemu.git` | `main` | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | 干净；r31 构建器引用的全部 12 个直接与传递文件均存在 |
| `z8-qemu` | `https://github.com/GoldJohnKing/z8-qemu.git` | `feature/experimental-grown-main` | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` | 干净 |
| `nikon-fw-key-tool` | `https://github.com/mkx173/nikon-fw-key-tool.git` | `main` | `33426e892afd329a3b366b73776bcf53b9ac4ee8` | 干净 |

版本基线重要核正（已证实）：本次任务背景写明「当前已整合版本：fenestra-z8 V71.7-r7」，实际核验结果是主项目当前整合的是 `v71.7-r17`（提交 `fe56c7e5`，Build ID `0x03492697`，比 `v71.7-r7` 多 5 个提交）。原设计方案 1.3 节已正确识别并纠正了这一点。原设计方案与原实施计划所依据的主仓库提交 `f2c4ef92` 及上游提交 `ee81d180` 与本次审计基线一致。

现行冻结固件与输入基准（已证实）：

- 原厂更新包 `z8-qemu/.local/firmware/Z_8_0311.bin`：99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`。
- 原厂 `build/inputs/stock_main.bi`：81,807,709 B（`0x4E0495D`），SHA-256 `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`。
- 现行 r17 底座 `build/base-r17/main.main`：81,807,709 B，SHA-256 `9be010efd0c1db2026857287717d5586577c23e5809f7c37c53ca949a562678b`，Build ID `0x03492697`。
- 现行整合产物 `05.00.p1`（`release-manifest.json` schema `v2`）：MAIN 81,856,277 B（`9df464f8...`），升级包 `Z_8_AIO_0500p1.bin` 99,099,685 B（`12290f9f...`），Build ID `0xD5E590E5`。
- 宿主机工具链已就位：`tools/llvm-18.1.8-noble/usr/lib/llvm-18/bin/clang-18`、`tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin/clang-21` 与 `/mnt/c/Windows/Fonts/msyh.ttc` 均存在（已证实）。

## 3. 独立技术认知

`z8-modfusion` 是一个多来源静态字节合成系统，以 `fenestra-z8` 从原厂 C 3.11 重建出的完整 `main.main` 为底座，再按固定顺序叠加四个外部层和六个自研协调模块，最后由 `z8-card-wav` 封包库打包为变长 Nikon 更新包（比原厂包长 48,568 B）。

### 3.1 完整补丁与模块清单（已证实）

| 层或模块 | 来源与代码位置 | 核心职责 | 修改或占用的关键地址与资源 | 初始化与执行时机 |
|---|---|---|---|---|
| 底座 `fenestra-z8` | `src/z8aio/base.py` 调用 `refs/fenestra-z8/research/z8-live/from-stock-v71r7/build.py` | 重建含内嵌 NFP v0.5.1、3D LUT、胶片模拟、实况照片、竖拍、C64、XM6 DSP、FontCJK 的 81,807,709 B MAIN | r17：占 `0x40196000..0x401FFFFF`、`0x408C0000..0x40BFFF70`、XM6 ELF0、启动拷贝终点 `0x41184D8C -> 0x40C00000`；r31 见第 5 节 | 随早启钩子及 `0x40D60EC8` 事件 19 启动 |
| NFP v0.5.1 | `refs/NikonFirmwarePatch`（由底座预内嵌；`src/z8aio/harvest/nfp.py` 仅做等价审计） | 视频/开放片门/N-RAW 画质/ProRes/H.265/Log/SDR HEIF/像素位移/RAW 预拍/裁切区（1,323 处编辑） | `0x408C0000..0x40B488D0`、语言表 `0x40A7C000..0x40AEE4B0`、字符串 `0xC41..0xCB1` | 底座内置，随原厂各功能钩子触发 |
| SPAF（单点主体侦测） | `refs/z8-single-point-subject-detection` (`v36-lite`)；`src/z8aio/harvest/spaf.py`、`relocate.py`、`menus.py` | 开放单点 AF 主体侦测与 a/g 自定义勾选页 | 26 条补丁、39 条跨度（含 41,680 B AF 压缩块 `0x40F3911C..0x40F433EC`）、33 条钩子、`core_lite.bin`（1,552 B，原 `0x401A0000` 迁至 `0x40A32000`）、`arena_v35.bin`（7,600 B，原 `0x401E4000` 迁至 `0x40A33000`）、持久化掩码 `0xA03D49D08/0C`、标题 ID `0xC41` 迁至 `0xFAD` | 由原厂 AF 流程与自定义菜单事件触发 |
| CardWAV（卡内 WAV 快门音） | `refs/z8-card-wav` (`v0.1.1`)；`src/z8aio/harvest/cardwav.py` | 在相机快门音菜单增加读取 `A/B:\CUSTOM_SOUND\` 下 WAV 文件 | BSS `0x401680E8` 加 8,192 B、MMU 表 `0xA02AAB050` 与 `0xA02AAB120`、9 个音频钩子、1 个文本钩子 `0x4032E130`、分类表指针 `0x403EE460 -> 0x44F64B40`、尾部追加 48,568 B、标签 ID `0xC54..0xC68` 迁至 `0xFAE..0xFC2` | 由原厂音频任务与快门音菜单触发 |
| PCNNP 主体识别模型 | `refs/expeed7-models` (`a42d1848`)；`src/z8aio/pcnnp.py` | 覆盖 5 个 IPU 主体识别模型权重正文 | `.rodata` 五段等长正文覆盖（偏移 `0x1ED0000` 到 `0x25C8280`） | IPU 加载主体模型时直接读取 `.rodata` |
| 三方文本链 `z8aio/chain` | `src/z8aio/chain.py` | 在 `0x4032E130` 串联 CardWAV、SPAF 与底座文本处理器 | 链首 `0x4032E130` 改 `b 0x44F6D0F8`；解栈跳板 32 B 放 `0x40A35000` | 每次查菜单文本时触发 |
| N-RAW 恢复 `z8aio/nraw` | `src/z8aio/nraw.py` | 恢复被 SPAF AF 数据块覆盖的 NFP Q3 单项更新钩子 `0x40F3E78C` | 改 SPAF 块内等价存储位点 `0x40F3D814` 跳 40 B 跳板 `0x40A36000` | 拍摄能力快照单项更新时触发 |
| Live 录音保护 `z8aio/liveguard` | `src/z8aio/liveguard.py` | Live Photo 预滚录音期间让 CardWAV 自动退让 | 改 CardWAV `m2_api` 内 `0x44F6C330` 跳 36 B 跳板 `0x40A37000` | CardWAV 已选自定义音且发起快门音请求时触发 |
| 身份与封包 `z8aio/identity`、`envelope` | `src/z8aio/identity.py`、`envelope.py` | 统一终写 5 处身份与 Build ID，重封变长更新包 | `0x410129FC`、`0x4164AA90`、`0x44F64954`、`main[-13:]`、Build ID `0x401FE060`、守恒检查 `0x410129D0` | 编译期静态终写；仅支持 `len(main) > 81,807,709` |
| 对账与审计引擎 | `src/z8aio/compose.py`、`rules.py`、`audit/*`、`rules/reconciliation.json` | 强制单写者（白名单外）、全交点规则覆盖、自由窗口零区校验、启动拷贝终点校验、RAM 别名普查、字符串 ID 审计 | 现行规则表 48 条；`compose()` 末尾自动执行 `audit_applied` 与 `ram_alias_census` | 每次合成自动执行 |
| 发布与 GUI 工具链 | `src/z8aio/release.py`、`scripts/*`、`src/z8aio_gui/*` | 零原厂泄漏预编译补丁、CLI 套件与 Windows GUI | 现行 `release-manifest.json`（schema `v2`）、`build/gui-data/` 24 个白名单文件（含 6 个 r17 卡文件） | 构建发布件与用户侧离线生成时执行 |

### 3.2 合成流水线写序与约束（已证实）

`src/z8aio/compose.py:309-634` 严格按以下顺序执行：加载原厂与底座并计算 `fen_ws` -> SPAF ID 迁移（`3137 -> 0xFAD`）-> 自由窗口查找与 SPAF 换窗重定位 -> 菜单钩子核验与剔除 -> SPAF 主镜像写入经 `_Reconciler` 裁决 -> 三方文本链推导与写入 -> N-RAW 等价点跳板推导与写入 -> CardWAV 主镜像写入经 `_Reconciler` 裁决 -> 扩展尾部至 81,856,277 B 并写入 SPAF 两单元与 CardWAV 两追加段 -> 新字符串 ID 审计 -> LiveGuard 跳板推导与写入 -> PCNNP 5 模型写入 -> 身份与 Build ID 终写 -> 启动拷贝终点 `0x41184D8C` 守恒与上界断言 -> `audit_applied` 单写者与交点全覆盖审计 -> RAM 别名禁区检查与普查 -> 重封升级包与输出 `report.json`。

## 4. 原版固件行为核验

以下所有结论均通过对 `build/inputs/stock_main.bi`（81,807,709 B）直接反汇编与全 `.text` 调用者扫描独立得出（结论等级：已证实）。

### 4.1 内存段与地址映射关系

原厂 C 3.11 镜像并非全局适用 `VA = 0x40160000 + 文件偏移`。反汇编启动拷贝循环 `0x40161328..0x401613AC`、段描述符表 `0x40168098..0x40168158`、二级代码装载器 `0x41184D50..0x41184DDC` 和 MMU 表 `0xA02AAAFD0..0xA02AAB18F` 证实存在三套映射：

| 地址区域 | 虚拟地址范围 | 文件偏移换算 | 实测说明 |
|---|---|---|---|
| 启动与 `.text`（RX） | `0x40160000..0x41646FE4` | `VA - 0x40160000` | 描述符表 `0x40168098`：偏移 `0x8000`，长度 `0x014DEFE4` |
| `.rodata`（RO） | `0x41647000..0x44C722E0` | `VA - 0x40160000` | 描述符表 `0x401680B0`：偏移 `0x14E7000`，长度 `0x0362B2E0` |
| 初始化 `.data`（RW RAM 副本） | `0xA02808000..0xA02AB5000` | `VA - 0xA02808000 + 0x4B13000` | 启动循环将文件 `0x4B13000..0x4DC0000`（`0x2AD000` B）拷入 RAM `0xA02808000` |
| `.bss`（启动清零 RAM） | `0xA02AFB000..0xA04B89000` | 无文件实体 | `0x40161378` 从 `0x401680E8` 读长度 `0x0208E000`；CardWAV 加 8,192 B 到 `0x02090000` |
| 尾部只读资源与追加 RX | `0x44F20000..0x44F64950`（原厂） | `VA - 0x40160000` | CardWAV 把 MMU 表项 `0xA02AAB120` 终点扩到 `0x44F6C000`，把空槽 `0xA02AAB050` 设为 RX `[0x44F6C000, 0x44F71000)` |
| `.text` 运行期 DRAM 别名 | `0xA0F800000 + (VA - 0x40200000)` | 同 `.text` | `0x41184D8C` 拷贝终点：原厂 `0x408BF8F0`（原厂该区 3,409,680 B 全零）；r17 与 r31 均抬至 `0x40C00000` |

### 4.2 关键受影响函数与执行路径核验

1. 字符串查表 `0x4032E130`（直接调用者 2 处）：无序言叶子函数，签名为 `(w0=lang, w1=id, x2=out_ptr, x3=out_bytes)`。首指令 `mov x9, #0xac48`，次指令 `0x4032E134: mov x8, #0xcd5c`。配套 9 个字符串元数据访问器中，`0x4032E244` 执行 `ldrb w8, [x9, w8, sxtw]`，其中 `x9 = [0xA02F2AC40]`（由 `0x403EE460 -> 0x4032E074` 设置，原厂为 `0x4320A3CC`，CardWAV 改为 `0x44F64B40`）。调用者影响：任何挂在 `0x4032E130` 的链上处理器在未命中时，必须以原厂寄存器 `(w0, w1, x2, x3)`、原厂栈顶和 `x9 = 0xAC48` 返回 `0x4032E134`，或完整实现原厂查表后 `ret`。
2. 菜单页查找 `0x403DB694`（直接调用者 341 处）：无序言叶子函数。判断 `w0 <= 6`，查表 `[0xA032B50C8 + w0 * 8] + (w1 & 0xFFFF) * 0x60`，越界返回 0。r31 已将其完全还原为原厂指令。
3. 菜单导航 `0x403AF53C`（直接调用者 463 处）：序言占 16 字节，保存 `x19..x22, x30`。r31 已将其完全还原为原厂指令。SPAF 自定义行点击后走原厂行事件处理器 `0x403B1BB0` 以 `w0 = 0x68D` 尾调 `0x403AF53C`，直接由原厂主体进入页 `0x1AB`。
4. 系统派发 `0x40D60EC8`（直接调用者 5 处）：序言占 16 字节，读取 `[x0 + 0x20]` 索引 `0x43F907F8` 表项。r31 在 `0x40D60EC8` 挂 `b 0x401EC514`，并在 `0x40D60ECC` 挂 `b 0x40196144`，事件 19 完成纯 EL1 初始化后经 `0x401FDE40` 重放首条指令再跳回 `0x40D60ECC`。
5. 拍摄能力快照更新 `0x40F38E58`（批量）与 `0x40F3911C`（单项派发，3 处调用者）：全范围扫描证实，写快照结构体 `[x19, #0x378]`（属性 `0x05001261` N-RAW 画质）在原厂中仅有唯一指令 `0x40F3E78C`。对 SPAF 41,680 B 数据块做全量指令比对证实：块内 763 处 `bl #0x41012c84` 与 97 处 `bl #0x40f23244` 语义与原厂 100% 等价，1,443 条未迁移跳转表项 0 差异；块内唯一变化是将 4 条 `mov/movk x1` 压缩为 1 条 `ldr x1`，从而把该存储指令从 `0x40F3E78C` 前移到 `0x40F3D814`，收尾从 `0x40F433E0` 前移到 `0x40F4101C`。SPAF 块未修改任何 AF-S 或 `EV_C0` 逻辑。
6. 快门音提交与回调 `0x40E3133C`、`0x40F9D194`、`0x40E30E3C`：`0x40F9D194` 无直接调用者，作为完成回调指针经 4 处触发点传入。CardWAV 钩住入队入口 `0x40E3133C` 并钩住通知结束返回点 `0x40E35420` 与 `0x40E35590`。底座钩住出队派发点 `0x40E30E3C`，并在同一组通知函数内部钩住双工快门逻辑。
7. 字体与界面循环原厂调用点（19 + 10 处）：r31 全部恢复原厂字体调用，改在 `0x40880D74` 单点挂接 `v68_set_primary_font`；5 对界面等待/轮询位点中仅保留第 5 对（`0x40618B84`、`0x40618BE0`）挂接回放包装器。
8. 图标资源查找 `0x4032DC64` 与 `0x4032DD34`：反汇编 r31 证实两处已构成稳定的四级内部链（NFP `z8area` -> NFP `opengate` -> r31 S&Q -> C64 -> 原厂主体），未与 SPAF 或 CardWAV 交叉。

## 5. 新旧版本架构核验

独立梳理 `refs/fenestra-z8` 从 `v71.7-r7` 到 `v71.7-r31` 的全部 17 个提交，核心核验结果如下（结论等级：已证实）：

1. 是否真正移除了 Fenestra 框架：是。对 r31 完整镜像核验证实：Fenestra Core、EL0 `.wlm` 加载器、`STARTUP-Z8.0`、`BOOT-Z8.FLAG`、`0xCB6` 模块字符串页、启动保护和全部自定义代码区中的 `tlbi`/`ttbr`/`eret` 指令均已归零删除，原 37 个 Fenestra ROM 钩子中 30 个还原为原厂指令。
2. 原框架职责替代情况：
   - 插件执行与配置：原 5 个 `.wlm` 插件合并为纯 EL1 静态代码，全部写入 `.ext_menu`（`0x401B0000..0x401D9D98`，171,416 B）。逐槽 NP3 配方编辑器被取消，只保留读取既有 `FLMREC*.CFG`。
   - 菜单系统：放弃钩住 `0x403DB694` 与 `0x403AF53C`，改为 12 处初始化 RAM 补丁。逐行比对证实：r31 的 46 行视频菜单完整保留了 NFP v0.5.1 的全部前 45 行，仅在末尾追加第 45 行 S&Q；48 行照片菜单完整保留 NFP 像素位移第 45 行并追加第 47 行 LUT。
   - 字符串查找 `0x4032E130`：从 r17 的吸收型处理器 `0x401FF134` 改为纯 EL1 处理器 `live_ui_menu_text`（`0x401EC470`），仅拦截 `0x1F40..0x1F4A` 和 `0x1F50..0x1F6F`；未命中时弹出 48 B 栈帧恢复 `w0..x3`，尾跳 `live_old_menu_text`（`0x401FDE38`）直接回到原厂。
   - 快门音与实况照片运行时：`runtime()` 保持在 `0x4019F020`，但其内部调用的 `live_ui_engine_get()` 从 `0x401EC1BC` 移至 `0x401EC150`；`wanted()` 入口由 `0x4019FB08` 后移 8 字节至 `0x4019FB10`，`.live_shutter` 空间已满。
   - 内存与状态布局：ROM 中 `.data` 与 `.bss` 严格为 0 B；新增固定 DRAM 控制区 `0xA1171B000..0xA1171B8CF`（含 `Z8NfControlState` 位于 `0xA1171B090`，112 B，魔数 `0x31464E5A`）。
   - 安全旁路与卡目录：`BOOT-Z8.FLAG` 已废止，改为检测 `SAFE.FLAG` 或双卡均无 `FENESTRA/` 目录时进入安全旁路；只要卡根目录存在空 `FENESTRA/` 目录且无 `SAFE.FLAG`，即可退出旁路并置 `enabled_mask = 0x3F`。
   - 新增功能与钩子：r25 到 r31 新增 18 个 S&Q 钩子、3 个只读 USB PTP 诊断钩子、1 个 `100LIVE_` DCF 过滤钩子、3 风格 HDF、动态 Zf 颗粒、AF-S `EV_C0` 曝光确认门控（零新增 ROM 钩子），以及 XM6 Core 0 ELF0 更新。
   - 构建机制与外部依赖：`from-stock-v71r7/build.py --variant nofenestra` 全部 53 个仓内路径齐全，`refs/z8-qemu-ycx81@d371ead7` 全部 12 个依赖脚本齐全；依赖 3 项预编译二进制输入以及宿主机 `clang-21` 和 `/mnt/c/Windows/Fonts/msyh.ttc`。

## 6. 补丁实现关系审计

### 6.1 补丁实现关系图

```text
原厂 C 3.11 MAIN (81,807,709 B)
  └── r31 底座 (04.16.p0, 3,359 spans, 内嵌重定位 NFP v0.5.1)
        ├── [重定位冲突] 0x401A0000..0x401A0604 & 0x401E4000..0x401E5DB0 ──> SPAF core/arena 迁入 0x40A32000 / 0x40A33000
        ├── [三方链 R2] 0x4032E130 (r31: b 0x401EC470) ──> CardWAV 0x44F6D0F8 ──> SPAF 0x40A32040 ──> 跳板 0x40A35000 ──> r31 0x401EC470 ──> 0x401FDE38 ──> 原厂 0x4032E134
        ├── [R7 + R2]  0x40F3E78C (NFP Q3 钩) 被 SPAF AF 块覆盖 ──> nraw 钩 0x40F3D814 ──> 跳板 0x40A36000 ──> 0x40F4101C
        ├── [R4 语言表] 0x4327C6B8 (Language35) 保留底座 NFP 表，跳过 SPAF 指针
        ├── [剔钩 32]   SPAF core-lite-hooks.json 其余 32 钩在步骤 1 全部剔除
        ├── [R2 录音保护] CardWAV 0x44F6C330 ──> liveguard 跳板 0x40A37000 ──> 调 r31 runtime(0x4019F020) & wanted(0x4019FB10)
        ├── [BSS +8192] 0x401680E8 仅 CardWAV 单方修改
        ├── [无冲突正文] PCNNP 5 模型与各层零交叠
        └── [统一身份]   身份位点由 identity 终写
```

### 6.2 补丁地址及 Hook 冲突矩阵（在 r31 上全量实测）

| 冲突对 | 实测字节交叠总数 | 冲突位点明细 | 处置方式与状态 |
|---|---|---|---|
| `r31` vs `SPAF`（原始） | 10 组区域（1,496 子跨度） | 1. `0x401A0000..0x401A0604`（core）；2. `0x401E4000..0x401E5DB0`（arena）；3. `0x4032E130`（4 B）；4. `0x40618B84` 与 `0x40618BE0`（6 B）；5. `0x40D60EC8`（4 B）；6. `0x40F3E78C`（4 B）；7. `0x4327C6B8..BB`（3 B）；8 到 10. 身份三处 | 1、2 换窗；3 入三方链；4、5 随 32 处直通桩一起剔除；6 由 `nraw` 在 `0x40F3D814` 恢复；7 跳过 SPAF；8 到 10 由 `identity` 终写。其余 29 处 SPAF 钩位在 r31 已还原为原厂，必须显式剔除 |
| `r31` vs `CardWAV` | 4 组区域（9 子跨度） | 1. `0x4032E130`（4 B）；2 到 4. 身份三处 | 1 入三方链；2 到 4 由 `identity` 终写。r31 全部新增钩子与 CardWAV 零字节交叠 |
| `r31` vs `PCNNP` | 0 | 无 | 5 模型头校验与正文覆盖零冲突 |
| `r31` vs `NFP v0.5.1`（1,323 项） | 等价覆盖 1,312，无操作 11，缺口 0 | 275 处因重定位与包装器字节不同；相对 r17 仅 `0x40EA3638` 一处目标变化 | 完全兼容 |
| `SPAF` vs `CardWAV` | 1 处（`0x4032E130`）+ 身份三处 | `0x4032E130` 与身份位点 | 三方链 + `identity` 终写 |

### 6.3 共享资源、自由窗口与多 Hook 挂载点推导

1. 自由窗口与启动拷贝终点（已证实）：在 r31 上运行 `free_windows` 得到的最大零区仍为 `0x40A32000..0x40A40F00`（61,184 B，逐字节全零）。`plan_relocation` 自动选中 `0x40A32000`（core）与 `0x40A33000`（arena），三个跳板落于 `0x40A35000`、`0x40A36000`、`0x40A37000`，全部位于 `COPY_END = 0x40C00000` 之下且远离初始化 RAM 别名窗口 `[0x4B13000, 0x4DC0000)`。
2. DRAM 与存储设置区（已证实）：CardWAV 私有 BSS 在 `0xA04B89000..0xA04B8B000`；r31 固定 DRAM 在 `0xA0FF52000..0xA1171B8CF`；SPAF 设置间隙在 `0xA03D49D04..0xA03D49D0F`；NFP 设置间隙在 `0xA03D5C029..0xA03D5C269` 和 `0xA03D482BA`。四方互不相交，`ds_audit` 返回空，`ram_alias_census` 跨层引用为 0。
3. 三处多 Hook 挂载点执行链独立推导（已证实）：
   - `0x4032E130`：执行顺序为 `0x4032E130 (b)` -> CardWAV `0x44F6D0F8` -> SPAF `0x40A32040` -> 解栈跳板 `0x40A35000` -> r31 `0x401EC470` -> r31 `0x401FDE38` -> 原厂主体。栈深度、调用者保存寄存器和返回路径完全闭合。
   - `0x40F3E78C` / `0x40F3D814`：`nraw` 将 `0x40F3D814` 改为 `b 0x40A36000`，执行拷贝自 r31 `0x40951510` 的 10 条归一化指令并跳回 `0x40F4101C`。批量路径 `0x40F38EA8 -> bl 0x409514D8` 在块外保持原样。
   - `0x44F6C330`：覆盖 `ldur w8, [x19, #-0xc]`，跳 `0x40A37000` 调用 `runtime()` 与 `wanted()`；若非零则跳 `0x44F6C654`（保留 `0x40F9D194` 交由 r31 出队接管）；若为零则重放原指令回 `0x44F6C334`。

## 7. 补丁功能关系审计

### 7.1 功能依赖关系图

```text
[r31 底座] ──> [r31 文本处理器 0x401EC470] <── 依赖 ── [chain] <── [CardWAV / SPAF 菜单显示]
           ──> [r31 runtime 0x4019F020 / wanted 0x4019FB10] <── 依赖 ── [liveguard] <── 保护 ── [r31 Live Photo 预滚音频]
           ──> [r31 NFP Q3 0x40951510] <── 依赖 ── [nraw]
           ──> [r31 COPY_END 0x40C00000 & 零区 0x40A32000] <── 依赖 ── [SPAF 全部代码与三个跳板]
           ──> [r31 FENESTRA/ 安全旁路门控] ──> 仅控制 r31 六模块，不关停 SPAF / CardWAV / NFP / PCNNP

[CardWAV 分类表 0x44F64B40] ── 隐式依赖尾部零区 ──> 服务 NFP、SPAF、CardWAV、r31 的字符串分类
[CardWAV m2_api 替换 args[3]] ── 当 wanted()==0 但 Live 开启时 ──> 抑制 r31 live_shutter_dispatch 的 exp_signal_epoch 增量
```

### 7.2 功能影响矩阵

| 交互组合 | 关联机制 | 证据来源与结论等级 | 运行影响评估 |
|---|---|---|---|
| CardWAV + r31 Live Photo（常规开启） | `liveguard` 拦截 `m2_api`，`wanted() == 1` 时保持 `0x40F9D194` | 反汇编（已证实架构；时序待真机验证） | Live 录音期间强制退回原厂快门，保护音频流；Live 关闭时恢复自定义 WAV |
| CardWAV + r31 Live Photo（Live 开启但 `wanted() == 0`） | `live_shutter_z8.c:258-262` 在 `wanted(r)` 之前按 `photo(m)` 递增 `exp_signal_epoch` | 源码（已证实代码路径；实拍影响合理推断为低） | 抑制 3 路曝光确认信号中的 1 路（`EV_C0` IRQ 和 `photo_hooks.c` 仍有效），属原方案未识别的隐性功能交互 |
| CardWAV `m2_notice_retired` + r31 双工快门 | 双方钩在同一组通知函数不同指令上 | 反汇编（已证实代码逻辑） | `m2_notice_retired` 仅操作 CardWAV 已占槽位，静态上与 r31 合成回调隔离 |
| CardWAV 分类表 `0x44F64B40` + r31 `0x1F40..0x1F6F` 文本 ID | 原厂 `0x4032E244` 按 ID 直接索引 | 反汇编（已证实） | `0x44F64B40 + 0x1F6F` 落在全零间隙内，当前读回 `0x00` 与原厂一致，但属隐式零区依赖 |
| r31 `cardslot_v71r4` + CardWAV 文件读写 | `fenestra(p)` 严格匹配前缀 `"A:\\FENESTRA"` | 源码（已证实路径过滤；缓存维护共存待验证） | 路径重写不影响 `A/B:\CUSTOM_SOUND\` |
| r31 12 处原生菜单补丁 + SPAF `custom96` + NFP 菜单 | 逐项核对 | 镜像比对（已证实数据无交叠） | 视频菜单保留 NFP 全部 45 行并追加 S&Q；与 SPAF 的 8 处菜单表零交叠 |
| r31 S&Q + SPAF + PCNNP 录像并发 | 无代码交叠 | 待验证 | 静态无冲突，但缺乏真机并发验证 |
| r31 安全旁路 + 四个叠加层 | 叠加层不读 `enabled_mask` | 源码（已证实静态逻辑） | 旁路态下叠加层照常工作，但老用户沿用 `BOOT-Z8.FLAG` 将无法触发旁路 |
| r17 现有卡内 `FENESTRA/*.CFG` 升级到 r31 | 比对配置头魔数与版本 | 源码（已证实兼容） | `FLP1`、`ZFS1`、`ZLT1`、`ZFR1`、`ZSC1`、`SCS1` 均为 v1 兼容；旧 `.wlm` 与 `STARTUP-Z8.0` 被忽略 |

### 7.3 关键执行路径图（快门拍摄与音频并发路径）

```text
按下快门
 ├── AF 与主体识别: 0x40DFF688 ──> SPAF arena 0x40A33000 ──> IPU 读取 PCNNP 权重
 ├── 快门音入队:    0x40E3133C ──> CardWAV m2_api (0x44F6C2E0)
 │                                  └── selected!=0 且 args[3]==0x40F9D194 ──> 0x44F6C330 ──> liveguard (0x40A37000)
 │                                       ├── wanted() == 1 ──> 返回 0x44F6C654 ──> 出队 0x40E30E3C ──> r31 live_shutter_dispatch
 │                                       └── wanted() == 0 ──> 重放原指令 ──> CardWAV 播放自定义 WAV ──> 结束时调 m2_notice_retired
 └── 能力快照更新:  0x40F3911C (SPAF 压缩块) ──> 0x40F3D814 ──> nraw 跳板 (0x40A36000) ──> 写归一化值 ──> 0x40F4101C
```

## 8. 设计方案逐项核验

| 编号 | 原方案结论 | 独立核验结果 | 一致性 | 问题说明 | 实际影响 | 修正建议 |
|---|---|---|---|---|---|---|
| S1 | 实际已整合版本为 `v71.7-r17`，目标为 r31（无 git 标签） | 完全相符 | 一致 | 3.1 节把 `fd5c1dc` 日期写成 11-25，实际为 11-26 | 仅文档细节 | 修正日期 |
| S2 | r31 彻底移除 Fenestra Core 与 `.wlm` | 完全相符；37 钩精确分布为 30 原厂 + 2 回放 + 2 Stage 1 + 3 只读 PTP | 一致 | 无 | 无 | 保持 |
| S3 | `0x4032E130` 文本链尾变为 `0x401EC470 -> 0x401FDE38 -> 0x4032E134` | 完全相符，栈帧与寄存器 ABI 闭合 | 一致 | 无 | 无 | 保持 |
| S4 | 字符串 ID 空间两两不相交；NFP 为 `0xC41..0xCB0` | 两两不相交且 `0xFAD` 不变，但 NFP 上界是 `0xCB1`；`stringids.py` 仍沿用已删 Fenestra `0xCB6` 页模型 | 部分一致 | 少算 1 个 NFP ID；未更新规则模型，也未校验分类表零区依赖 | 埋下后续 ID 分配冲突隐患 | 修正上界并更新审计断言 |
| S5 | `liveguard.py` 仅需改 `FEN_WANTED_VA` 与测试第 4、187、243 行 | `liveguard.py` 部分正确，但遗漏 `tests/test_liveguard.py:29` 的 `ENGINE_GET_VA = 0x401EC1BC`（r31 已迁至 `0x401EC150`） | 部分一致 | 漏改 Unicorn 测试桩地址 | Task 2 测试必然崩溃失败 | 动态解码并断言 |
| S6 | 剔除 32 个直通桩钩子并删除 32 条 R4 记录 | 完全相符，内存全流程仿真通过 | 一致 | 遗漏 `tests/test_compose.py:285` 仍断言两菜单位点是 r17 钩子 | Task 4 必败 | 补入修改 |
| S7 | 身份位点差异「不受影响」 | 最终字节不受影响，但 `0xEB2A01` 由 `skipped` 变为 `applied["cardwav"]` | 部分一致 | 违背 R4 规则语义 | 降低 `report.json` 审计语义严密性 | 见 AUD-P2-01 |
| S8 | NFP 等价审计、自由窗口、拷贝终点均不变 | 全部数值完全相符 | 一致 | 未提 `0x40EA3638` 的地址移动 | 仅文档完备性 | 补一句说明 |
| S9 | r31 新增钩子与各层零地址交叠 | 地址零交叠属实；但遗漏 CardWAV + `liveguard` 在 `wanted()==0` 时抑制 `exp_signal_epoch` 的功能交互 | 部分一致 | 忽略了 r28/r29 新增逻辑的交互 | 边缘状态下的实况确认时序差异 | 补入功能关系矩阵 |
| S10 | GUI 只建空 `FENESTRA` 目录，白名单 24 减到 18 | 计数、许可零差异、空目录退出旁路均已证实；但未规定老用户升级旧卡的迁移指引 | 部分一致 | 缺少老卡迁移与 `BOOT-Z8.FLAG -> SAFE.FLAG` 提示；缺少 GUI 状态展示契约 | 用户误操作触发旁路 | 补齐迁移说明 |
| S11 | 清单升至 schema `v3` 并新增 `device_verified` | 两轮流程可行；但未识别 `v3` 强拒 `v2` 会立刻破坏 3 个 GUI 测试文件中的假清单 | 部分一致 | 未处理跨任务测试依赖 | Task 6 实施时测试中断 | 补齐受影响测试清单 |
| S12 | 保留 `from-stock-v71r7/build.py --variant nofenestra` 与关卡一门禁 | 关卡设计合理，工具链均存在；但未记录对宿主机字体 `msyh.ttc` 的隐式依赖 | 一致 | 未记录外部字体依赖 | 换机时可能触发复现失败 | 记录字体来源 |
| S13 | 给 `smoke.py` 加可选 `--card`，用 `embed_fen_card.py` 做空 `FENESTRA` 虚拟卡 | `virtual_card` 支持属实；但 `embed_fen_card.py` 写死 r17 六文件断言 | 不一致 | 把专用脚本当作通用制卡工具 | V3 到 V10 全部制卡步骤阻塞 | 见 AUD-P1-04 |
| S14 | 真机优先准备同版本原厂长度 `05.01.p0` 回退包 | 回退策略理念正确，但 `envelope.py:42` 拒绝原厂长度；真机规程文档仍停留在 r17 | 部分一致 | 缺少原厂长度重封方案 | 无法产出第一回退包 | 见 AUD-P1-06、AUD-P1-07 |
| S15 | 综合评估推荐方案 A，无不可接受的架构阻断 | 架构方向成立；但当前版本需修订后再启动 | 部分一致 | 方案高估了直接进入实施的就绪度 | 盲目按现版计划开工会在多个任务受阻 | 先修齐 P1 与高影响 P2 |

## 9. 实施计划逐项核验

### 9.1 修改范围完整性（存在明显遗漏）

原实施计划遗漏了以下必须修改的文件或代码位置：

1. `tests/test_liveguard.py:29`：`ENGINE_GET_VA` 未改为 `0x401EC150`（Task 2 必败）。
2. `tests/test_compose.py:285-292`：对 `0x403DB694` 与 `0x403AF53C` 仍断言为 r17 分支指令（Task 4 必败）。
3. `tools-src/exfat-inject/embed_fen_card.py`：硬编码固定路径与 r17 六文件断言，未列入修改清单（Task 5 Step 4 与 Task 8 Step 3 必败）。
4. `tests/test_release_tool.py:61, 1428-1443, 1765`：假清单 `schema: v2`、套件名 `v1.0.0` 及旧版残留数字未列入修改（Task 6 Step 5 必败）。
5. 三个 GUI 测试文件中大量遗漏的 `v2` 假清单、30 项功能计数、`FENESTRA_FILES`、`fenestra_dir`、旧标题及禁用断言。
6. `docs/plan-device-stages.md`：Task 8 Step 4 要求按该规程执行，但未安排更新。
7. 原厂长度 `05.01.p0` 第一回退包的封包脚本或命令：现有 `envelope.repack` 会直接报错拒绝。
8. `src/z8aio/audit/stringids.py`：计划仅写改注释，未修正 `NFP_ID_CLAIMS`、未增补 r31 ID 区间与分类表零区断言。

### 9.2 修改顺序正确性

Task 1 -> Task 2/3 -> Task 4 -> Task 5 的依赖链顺序正确。顺序缺陷在 Task 6 与 Task 7 之间：Task 6 将 `MANIFEST_SCHEMA` 切至 `v3` 并拒绝 `v2`，却把依赖 `load_manifest` 的三套 GUI 测试更新推迟到了 Task 7，导致 Task 6 提交后整仓 `pytest` 不可通过。

### 9.3 修改粒度合理性

Task 1 到 Task 4 粒度清晰。Task 5 将「改造 `smoke.py`」「自制虚拟卡」「运行冒烟」合并，建议把制卡脚本改造拆为独立前置步骤。Task 7 覆盖 7 个源码文件加 3 个大型 GUI 测试文件，建议分成两个可独立验证的检查点。

### 9.4 风险控制检查

已覆盖项：隔离分支、回退点、Task 1 硬止损规则、人工交互暂停关卡、真机前 `device_verified = false`。不足项：第一回退包无法由现有 `envelope.repack` 生成；Task 6 第一轮改清单中途报错时未说明恢复方式。

### 9.5 验收标准审查

Task 1 到 Task 4、Task 6 的核心验收标准量化明确。缺陷：Task 5 指定调用 `g.rsp("ma1171b090,18")` 会报错；未约定 `boot_phase` 仍为探测中时的等待逻辑；Task 7 未明确新功能总项数与分组结构。

### 9.6 实施可行性审查

以下三项尚未验证或缺少工具支持：本机源码逐字节复现 r31（受 Task 1 门禁控制）；`exfat-inject` 创建空目录后能否通过 `fsck.exfat`；`execution_probe` 非 native 模式挂载虚拟卡后能否完成 `boot_probe_step`。

## 10. 新增问题与遗漏分析

按对抗性审查清单的 15 个反向问题逐一排查，原设计方案与实施计划共遗漏了 8 类问题：CardWAV + `liveguard` 在 `wanted()==0` 时的隐性交互；CardWAV 分类表对 r31 新增 ID 的隐式零区依赖；SPAF `core_lite.bin` 仍在拦截未迁移的 `0xC40`；老卡迁移与 `BOOT-Z8.FLAG` 失效；`0xEB2A01` 身份写入绕过 R4 跳过逻辑；多处测试地址耦合与断言遗漏；`stringids.py` 保留已删除的 Fenestra 页模型；宿主机字体隐式依赖未建档。

对其余反向问题的核查结论：经反汇编关键位点及全流水线内存仿真，未发现额外地址冲突、调用约定破坏或修复引发的新冲突；但硬件实拍并发组合无法通过静态分析证明安全，必须归入真机门禁。

## 11. 风险分级与处理建议

本次审计共识别 18 项问题：P0 0 项，P1 7 项，P2 7 项，P3 4 项。

### P0：阻断性问题

未发现 P0 架构阻断问题。

本报告记录的是第一轮结论。本报告的 P1 与 P2 问题编号在后续的 `docs/review/2026-12-13-fenestra-r31-integration-round2-adversarial-review.md` 中被引用并补充，阅读时以第二轮报告第 6、7 节为最终修订清单。

### P1：重大问题（实施前必须修正方案与计划并复核）

#### 问题 `AUD-P1-01`
- 严重等级：P1
- 问题标题：`tests/test_liveguard.py` 遗漏 `ENGINE_GET_VA` 漂移（`0x401EC1BC` 迁至 `0x401EC150`）
- 涉及文件与位置：`tests/test_liveguard.py:29, 112`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 9.2、9.8 节；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 2 Step 1
- 事实依据：反汇编 r31 镜像 `0x4019F020`（`runtime()`）证实 `0x4019F028` 为 `bl #0x401ec150`（r17 为 `bl #0x401ec1bc`）；`tests/test_liveguard.py:29` 写死 `ENGINE_GET_VA = 0x401EC1BC` 并在第 112 行写入 Unicorn 桩
- 产生原因：原调研只检查了 `runtime()` 和 `wanted()` 入口地址，未核对 `runtime()` 内部调用目标在测试中的打桩地址
- 可能后果：Task 2 Step 4 运行 Unicorn 测试时跳转到未打桩的 `0x401EC150`，7 组测试全部崩溃
- 对设计方案的影响：需补充对 `live_ui_engine_get` 地址变更的说明
- 对实施计划的影响：需修改 Task 2 Step 1 同步更新 `ENGINE_GET_VA`
- 修正建议：在 `tests/test_liveguard.py` 从 `base_main[FEN_RUNTIME_VA + 8]` 解码 `ENGINE_GET_VA` 并断言等于 `0x401EC150`
- 修正后的验收标准：Task 2 明确列出修改第 29 行，运行 `uv run pytest tests/test_liveguard.py -v` 全部通过
- 当前是否已经解决：未解决

#### 问题 `AUD-P1-02`
- 严重等级：P1
- 问题标题：`tests/test_compose.py` 遗漏第 285 行双菜单钩子断言
- 涉及文件与位置：`tests/test_compose.py:285-292`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 9.8 节；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 4 Step 1
- 事实依据：`tests/test_compose.py:285` 硬断言 `0x403DB694 -> 0x401EC564` 与 `0x403AF53C -> 0x401CC7CC` 均为 `b` 指令；r31 镜像这两处已还原为原厂指令
- 产生原因：只更新了 `tests/test_menus.py`，遗漏了 `tests/test_compose.py` 中的二次断言
- 可能后果：Task 4 运行 `test_compose_identity_and_chain_sites` 必然失败
- 对设计方案的影响：需在 9.8 节补列
- 对实施计划的影响：需在 Task 4 Step 1 明确修改
- 修正建议：改为断言合成镜像在两处等于原厂 `stock` 字节
- 修正后的验收标准：计划 Task 4 包含该修改，测试在 r31 上通过
- 当前是否已经解决：未解决

#### 问题 `AUD-P1-03`
- 严重等级：P1
- 问题标题：`smoke.py` 读取 `Z8NfControlState` 缺 `expect_ok=False` 且非 native 带卡挂载时序未证实
- 涉及文件与位置：`z8-qemu/tools/guest_transport.py:84-116`；`src/z8aio/smoke.py:198-265`；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 5 Step 3
- 事实依据：`guest_transport.py:84, 114` 默认 `expect_ok=True`，非 `b'OK'` 响应一律抛 `RuntimeError`；计划写 `g.rsp("ma1171b090,18")` 未传 `expect_ok=False`。非 native 模式下 `boot_probe_step` 能否在循环内完成卡挂载并置 `safe_bypass == 0` 尚无实测证据
- 产生原因：未核对 `Transport.rsp()` 函数签名，并假设非 native 流与 `run_native.py` 具有相同的挂卡时序
- 可能后果：V3 必然先因 `expect_ok=True` 报错；修正后若 `boot_phase` 仍停留在探测中，探针也会误报失败
- 对设计方案的影响：需明确读取条件与 `boot_phase` 终态判定
- 对实施计划的影响：需修订代码设计并增加 mock 单元测试与等待条件
- 修正建议：改为 `g.rsp("ma1171b090,18", expect_ok=False)`；解析后先核对 `boot_phase in (2, 3)`

> 第二轮复核更正：上面的修正建议只补 `expect_ok=False`，做法不对。应改用 qtest 直读 `g.read_bytes(0xA1171B090, 24)`，不要再走 GDB `m` 命令。原因是 `z8-qemu/qemu/nikon-z8-lab.c` 明确标注 gdbstub 在 qmp 密集阶段会卡住。上游 r31 自己的验证脚本 `run_nofenestra_qemu.py`（`refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/run_nofenestra_qemu.py`）也是用 `read_bytes`。

- 修正后的验收标准：新增 mock 测试；带空 `FENESTRA/` 卡实跑 V3 通过
- 当前是否已经解决：未解决

#### 问题 `AUD-P1-04`
- 严重等级：P1
- 问题标题：`embed_fen_card.py` 硬编码 r17 六文件与固定路径，且 `exfat-inject` 注入空目录的合规性未证实
- 涉及文件与位置：`tools-src/exfat-inject/embed_fen_card.py:14-15, 65-70`；`tools-src/exfat-inject/Program.cs:26-30`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 13.3 节；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 5 Step 4、Task 8 Step 3
- 事实依据：`embed_fen_card.py` 写死输入输出路径与源目录，并断言 `FENESTRA/` 下恰好存在 r17 六文件。`exfat-inject` 已知存在目录 `DataLength` 缺陷
- 产生原因：直接复用了 r17 专用制卡脚本名称，未检查其源码实现
- 可能后果：执行 Task 5 Step 4 时直接覆写既有 r17 卡并崩溃，阻塞 V3 到 V10
- 对设计方案的影响：需增补虚拟卡制作脚本改造要求
- 对实施计划的影响：需增加改造与验证步骤
- 修正建议：改造 `embed_fen_card.py` 支持参数化与空目录模式，并把修正脚本固化
- 修正后的验收标准：生成三张虚拟卡均通过 `fsck.exfat -v` 与目录核验
- 当前是否已经解决：未解决

#### 问题 `AUD-P1-05`
- 严重等级：P1
- 问题标题：Task 6 升 `schema v3` 导致与 Task 7 之间测试断裂，且遗漏多处必败断言
- 涉及文件与位置：`tests/test_release_tool.py:61, 1428-1443, 1765`；`tests/test_gui_app.py`、`tests/test_gui_controller.py`、`tests/test_gui_data.py` 多处；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 6、Task 7
- 事实依据：上述测试文件分别硬编码了 `z8-modfusion-release/v2`、`z8-modfusion-kit-v1.0.0`、旧残留统计、`APP_FILE_VERSION == "1.0.0.0"`、`FENESTRA_FILES`、`fenestra_dir`、30 项功能数量与禁用词
- 产生原因：未对受 schema、版本号、功能数与真机状态变动影响的全部测试做全量检索
- 可能后果：Task 6 提交后 GUI 测试立即全红
- 对设计方案的影响：需补全受影响测试位置清单
- 对实施计划的影响：需同步更新假清单并逐条列明改动
- 修正建议：Task 6 同步把三份 GUI 测试的假清单升到 `v3`；Task 7 逐条列明遗漏用例
- 修正后的验收标准：Task 6 提交后发布测试通过；Task 7 提交后 `pytest -m "not slow"` 全绿
- 当前是否已经解决：未解决

#### 问题 `AUD-P1-06`
- 严重等级：P1
- 问题标题：Task 8 Step 4 生成原厂长度 `05.01.p0` 真机第一回退包无可用封包路径
- 涉及文件与位置：`src/z8aio/envelope.py:42-43`；`src/z8aio/identity.py:117-120`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 13.4、14 节；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 8 Step 4
- 事实依据：`src/z8aio/envelope.py:42` 写死拒绝任何原厂长度 `main.main`，而计划要求产出原厂长度回退包但未提供替代工具
- 产生原因：假设现有 `identity.py` + `envelope.py` 可直接用于原厂长度的纯底座包
- 可能后果：真机刷写前无法产出同版本原厂长度第一回退包
- 对设计方案的影响：需明确第一回退包的生成工具链与校验方式
- 对实施计划的影响：需写明具体封包命令与独立解封校验步骤
- 修正建议：采用 `nikon-fw-key-tool/repack_firmware.py`（或给 `envelope.repack_package` 新增显式标志）封装

> 第二轮复核更正：上面的修正建议中，`nikon-fw-key-tool/repack_firmware.py` 这条路径不可用。该脚本不支持修改模块目录中的模块名，并且强依赖仓库中不存在的 `--sig sig.json`。`z8cardwav.envelope.Package.replace_eg` 在 r17 与 r31 上同样会报 `ValueError: Unsupported module directory`。唯一经内存实测可用的路径是 `z8cardwav.stack.pack(stock_pkg, eg, "eg2070_0501p0.bi")`。

- 修正后的验收标准：包含可执行命令与三项验证断言
- 当前是否已经解决：未解决

#### 问题 `AUD-P1-07`
- 严重等级：P1
- 问题标题：上游 r31 未经真机验证、本机源码逐字节复现尚未执行，且真机规程文档仍停留在 r17
- 涉及文件与位置：`refs/fenestra-z8@ee81d180:PUBLICATION.json`；`docs/plan-device-stages.md`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 1.4、12、13.4、15.1 节；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` Task 1、Task 8
- 事实依据：`PUBLICATION.json` 写明 r31 `physical_camera_verified: false`；设计方案所用 r31 镜像来自 `nofenestra_overlay.zlib`，未实跑完整构建；`docs/plan-device-stages.md` 仍按 r17 编写
- 产生原因：上游尚未完成 r31 真机验证；设计阶段未运行完整构建，同时漏掉了把真机规程纳入修订范围
- 可能后果：若复现哈希不符则必须停工；若沿用过期规程，会漏测 r31 的新特性
- 对设计方案的影响：需把更新真机规程纳入前置项
- 对实施计划的影响：在真机前先更新规程
- 修正建议：严格保留 Task 1 硬止损门禁；新增规程更新步骤
- 修正后的验收标准：Task 1 实跑产出精确哈希；真机前规程已同步并获用户确认
- 当前是否已经解决：未解决

### P2：一般问题（需局部修正或针对性验证控制）

#### 问题 `AUD-P2-01`
- 严重等级：P2
- 问题标题：`0xEB2A01` 在 r31 上导致 CardWAV 身份字节误入 `applied["cardwav"]`，违背 R4 规则语义
- 涉及文件与位置：`src/z8aio/compose.py:255-302`；`rules/reconciliation.json` 第 2 条；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 6.3 节
- 事实依据：原厂 `03.11` 与 r31 `04.16` 在 `0xEB2A01` 同为 `0x25`；全流水线内存仿真证实 CardWAV 的 `Write(0xEB2A01, 0x25 -> 0x45)` 命中前像并被登记入 `applied["cardwav"]`，随后被 `z8aio/identity` 覆盖回 `0x25`
- 产生原因：`_Reconciler.decide` 先判断 `cur == w.old` 返回 `"applied"`，未对 R4 身份区间内的非最终写者做前置拦截
- 可能后果：最终字节正确，但 `report.json` 记录了被覆盖的无效写入
- 对设计方案的影响：修正 6.3 节描述
- 对实施计划的影响：需同步加单测并复核计数
- 修正建议：在 `_Reconciler.decide` 中，若写入落入 R4 规则且 `owner` 不是最终拥有者，直接返回 `"skip"`

> 第二轮复核更正：上面的修正建议没有限定拦截逻辑在 `_Reconciler.decide` 中的位置，实施时必须按下述位置放置。拦截逻辑必须放在 `if cur == w.new: return "idempotent"` 之后，并且放在 `if cur == w.old: return "applied"` 之前。若放在最前面，会把 CardWAV 的 3 条幂等身份字节改判为 skipped，导致 `tests/test_compose.py::test_idempotent_bucket_contents` 失败。

- 修正后的验收标准：`applied["cardwav"]` 中不包含身份区偏移
- 当前是否已经解决：未解决

#### 问题 `AUD-P2-02`
- 严重等级：P2
- 问题标题：CardWAV + `liveguard` 与 r28/r29 AF-S `EV_C0` 门控（`exp_signal_epoch`）存在未建档的功能交互
- 涉及文件与位置：`refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/work/src-fix37/audio/live_shutter_z8.c:258-263`；`src/z8aio/liveguard.py`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 6.4、11 节
- 事实依据：`live_shutter_dispatch` 在 `wanted(r)` 判断之前通过 `photo(m)` 递增 `cs->exp_signal_epoch`；当 Live 已开但 `wanted(r) == 0` 且自定义 WAV 开启时，`args[3]` 被替换导致该路确认信号被抑制
- 产生原因：未审查 r28/r29 中于 `wanted()` 之前新增的逻辑
- 可能后果：仅在边缘场景下可能延迟实况忙碌确认（仍有两路兜底）
- 对设计方案的影响：需补记该交互关系与风险边界
- 对实施计划的影响：在真机 D3 用例中增加对应场景
- 修正建议：如实记录，无需改动跳板逻辑
- 修正后的验收标准：方案与真机清单均记录该场景
- 当前是否已经解决：未解决

#### 问题 `AUD-P2-03`
- 严重等级：P2
- 问题标题：原方案 5.3 节 NFP 字符串 ID 上界少算 1 个，且 `stringids.py` 沿用已删 Fenestra 页模型
- 涉及文件与位置：`src/z8aio/audit/stringids.py:43-53, 176-253`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 5.3 节；`docs/superpowers/plans/2026-12-13-fenestra-r31-integration.md` 文件表
- 事实依据：NFP 分配 `3137..3249`（`0xC41..0xCB1`），原方案写成 `0xC41..0xCB0`；`stringids.py:49` 将 `NFP_ID_CLAIMS` 截断为 `[(0xC41, 0xC52)]`，且未登记 r31 新增的 ID 区间
- 产生原因：未核对 NFP 全部功能组字符串分配
- 可能后果：当前选出的 ID 仍安全，但将来清理旧常量或新增 ID 时容易误撞
- 对设计方案的影响：修正表格并补充审计更新设计
- 对实施计划的影响：把 `stringids.py` 从「仅改注释」升级为代码与单测同步修正
- 修正建议：`NFP_ID_CLAIMS` 改为 `[(0xC41, 0xCB2)]`，新增 `R31_ID_CLAIMS` 并纳入禁止冲突集合
- 修正后的验收标准：`tests/test_stringids.py` 验证拒绝各保留区间
- 当前是否已经解决：未解决

#### 问题 `AUD-P2-04`
- 严重等级：P2
- 问题标题：CardWAV 标签分类表靠尾部零区隐式服务 r31 字符串 ID
- 涉及文件与位置：`0x403EE460`、`0x4032E244`、`tests/test_compose.py:246`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 5.3、6.4 节
- 事实依据：反汇编 `0x4032E244` 证实按 `[0xA02F2AC40][id]` 字节寻址；CardWAV 表长仅 `0xC69`，r31 的 ID 落在全零间隙内
- 产生原因：CardWAV 原设计未预期超过 `0xC68` 的大号字符串 ID
- 可能后果：当前安全，但若后续布局变化将读取代码字节
- 对设计方案的影响：补充隐式跨层依赖
- 对实施计划的影响：增加边界断言
- 修正建议：构建期断言该区间全零且不越过代码单元
- 修正后的验收标准：`compose()` 与测试均包含该断言
- 当前是否已经解决：未解决

#### 问题 `AUD-P2-05`
- 严重等级：P2
- 问题标题：缺少从 `05.00.p1` 升级到 `05.01.p1` 的老存储卡迁移指引与 `BOOT-Z8.FLAG` 失效警示
- 涉及文件与位置：`docs/release-user-guide.md`、`src/z8aio_gui/help_window.py`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 9.6 节
- 事实依据：r31 已废止 `BOOT-Z8.FLAG`（改用 `SAFE.FLAG`），忽略旧 `STARTUP-Z8.0` 与 5 个 `.wlm`，并保持各配置 v1 兼容
- 产生原因：仅关注全新空卡流程
- 可能后果：老用户可能误删整个 `FENESTRA/` 导致配置丢失，或仍以为 `BOOT-Z8.FLAG` 能触发安全旁路
- 对设计方案的影响：增加老卡升级说明
- 对实施计划的影响：补入迁移条目
- 修正建议：明确告知保留 `FENESTRA/` 目录及其中的配置，旧插件文件可安全删除，并提示旁路文件名变更
- 修正后的验收标准：用户指南与帮助页均包含该说明
- 当前是否已经解决：未解决

#### 问题 `AUD-P2-06`
- 严重等级：P2
- 问题标题：GUI 按 `manifest.device_verified` 显示真机验证状态缺少具体界面与测试契约
- 涉及文件与位置：`src/z8aio_gui/help_window.py`、`src/z8aio_gui/app.py`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 9.6、9.7 节
- 事实依据：原方案仅定义了套件 README 的文案切换，未规定 GUI 的显示位置与文案，也未说明如何与测试中的禁用词协调
- 产生原因：计划阶段临时补充了 GUI 要求，未回写到设计方案
- 可能后果：实施时 GUI 文案与测试断言冲突
- 对设计方案的影响：补充 GUI 展示规则与功能分组清单
- 对实施计划的影响：写明展示控件、文案及单测
- 修正建议：定稿功能总数、分组及提示条位置，并双向测试
- 修正后的验收标准：两种状态均有单测，且与套件 README 一致
- 当前是否已经解决：未解决

#### 问题 `AUD-P2-07`
- 严重等级：P2
- 问题标题：SPAF `core_lite.bin` 保留未迁移的 `0xC40` 拦截及设置银行拷贝限制未建档
- 涉及文件与位置：`refs/z8-single-point-subject-detection/data/core_lite.bin`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 5.3、12 节
- 事实依据：`core_lite.bin` 在 `0x40A324E0` 仍检查 `cmp w1, #0xC40` 并返回空串；SPAF 设置间隙不随 A/B 银行拷贝
- 产生原因：沿用 r17 的已知限制，但在 r31 字符串表中漏记了 `0xC40`
- 可能后果：当前无害，仅影响后续扩展防冲突
- 对设计方案的影响：增补 `0xC40` 占用行
- 对实施计划的影响：无须代码改动
- 修正建议：补充 `0xC40` 由 SPAF 拦截返回空串
- 修正后的验收标准：方案与注释完整记录 `0xC40`
- 当前是否已经解决：未解决

### P3：改进事项

#### 问题 `AUD-P3-01`
- 严重等级：P3
- 问题标题：辅助审计与注释中残留多处 r17 与 `05.00.p1` 硬编码
- 涉及文件与位置：`src/z8aio/audit/report.py:19, 92`、`src/z8aio/harvest/nfp.py:24, 61`、`src/z8aio/pcnnp.py:12, 117`、`src/z8aio/identity.py:4-20, 84`
- 事实依据：上述位置仍写死 r17 文档名与旧版本号
- 产生原因：计划只关注主流水线执行路径
- 可能后果：生成分析报告会覆写旧 r17 分析文档
- 对设计方案的影响：无架构影响
- 对实施计划的影响：建议在收尾阶段一并更新
- 修正建议：更新默认输出文件名或改为参数传入
- 修正后的验收标准：不再误覆盖 `*-r17.md`
- 当前是否已经解决：未解决

#### 问题 `AUD-P3-02`
- 严重等级：P3
- 问题标题：设计方案个别细节笔误及 NFP `0x40EA3638` 差异位点未解释
- 涉及文件与位置：`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 3.1 节、第 6.1 节
- 事实依据：`fd5c1dc` 真实日期为 `2026-11-26`；r31 相对 r17 在 NFP 差异中唯一变化的字节位于 `0x40EA3638`
- 产生原因：摘要整理时的细节疏漏
- 可能后果：不影响功能，略微降低文档可追溯性
- 修正建议：更正日期并补记验证结果
- 当前是否已经解决：未解决

#### 问题 `AUD-P3-03`
- 严重等级：P3
- 问题标题：未记录底座 Stage 3 对 Windows 宿主机字体的外部隐式依赖
- 涉及文件与位置：`src/z8aio/base.py:72-97`；`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md` 第 9.1、12 节
- 事实依据：`base.py` 未传 `--font`，r31 构建器自动读取宿主机 `/mnt/c/Windows/Fonts/msyh.ttc`
- 产生原因：仅列出了 clang 工具链，忽略了 Stage 3 字体输入
- 可能后果：更换构建机器或字体版本更新后哈希可能漂移且难以归因
- 修正建议：在 `BASELINE.md` 记录该字体的大小与 SHA-256
- 当前是否已经解决：未解决

#### 问题 `AUD-P3-04`
- 严重等级：P3
- 问题标题：采纳 `AUD-P2-01` 修正后须同步核对 `tests/test_compose.py` 计数断言
- 涉及文件与位置：`tests/test_compose.py:554-585`
- 事实依据：强制跳过 `0xEB2A01` 后总登记数仍为 155，仅 `cardwav` 的分桶由 `(28, 5)` 恢复为 `(27, 6)`
- 修正建议：新增断言检查 `applied["cardwav"]` 不与身份位点相交
- 当前是否已经解决：未解决

## 12. 修正建议

在批准进入实施阶段之前，按以下清单同步修订原设计方案与原实施计划：

1. 修订原设计方案：
   - 第 5.3 节：将 NFP v0.5.1 ID 区间更正为 `0xC41..0xCB1`，补记 SPAF `0xC40` 拦截，并说明 `stringids.py` 的更新。
   - 第 6.3 与 6.4 节：如实记录 `0xEB2A01` 落地异常；补记 `exp_signal_epoch` 边缘交互与分类表零区依赖。
   - 第 9.1、9.2、9.6、9.7、9.8 节：补记宿主机字体依赖；补入 `ENGINE_GET_VA` 更新；补入老卡升级指引、GUI 真机状态展示契约；补齐全部测试改动范围。
   - 第 13.3、13.4、14 节：补入改造 `embed_fen_card.py`、空目录 `fsck.exfat` 验证、原厂长度回退包封包方法以及更新真机规程。
2. 修订原实施计划：按各 Task 逐项补齐上述内容。

## 13. 测试方案审查

原方案第 13 节分层合理，但存在以下缺口：V3 探针实现有缺陷；缺少空目录 `fsck.exfat` 专项校验；缺少 `stringids.py` 对 r31 新 ID 区间的自动化断言；缺少老卡兼容性与 `SAFE.FLAG` 负向验证；真机 D3 未覆盖「Live 开启但静音 + 自定义 WAV 开启」组合；第一回退包缺少独立解封与预冒烟步骤。

## 14. 未解决问题及证据缺口

| 编号 | 待验证事项 | 当前状态与缺失证据 | 建议补齐时机 |
|---|---|---|---|
| G1 | 本机工具链从源码逐字节复现 r31 | 待验证（合理推断可行性高） | 关卡一 |
| G2 | `exfat-inject` 创建空目录后的 exFAT 合规性 | 待验证 | Task 5 制卡前 |
| G3 | 非 native `execution_probe` 带卡能否进入激活态 | 待验证 | Task 5 V3 验证时 |
| G4 | 上游 r31 自身在真机上的稳定性 | 待验证 | 真机 D1 到 D7 |
| G5 | 跨层硬件并发交互 | 待验证 | 带卡交互与真机 |

## 15. 最终审计结论

最终审批关卡状态：状态 B（有条件通过，修正后可以实施）。

理由：以 r31 为底座整合四个叠加层的总体架构成立，不存在未识别的地址冲突、不可解的 Hook 链冲突或 RAM/设置区重叠。但原设计方案与原实施计划存在 7 项 P1 重大问题与 7 项 P2 一般问题，直接开工必然在多处受阻。须按第 11、12 节清单修订原设计方案与原实施计划，完成针对性复核后再进入实施阶段。

### 必答问题汇总

1. 原设计方案的整体正确性：总体架构方向和主要底层判断正确，但在若干测试耦合点、工具脚本前提、字符串 ID 上界与身份区 R4 语义上存在具体错误或遗漏。
2. 是否完整理解原版固件行为：对主要钩位的理解准确；但未分析标签分类表在大号 ID 下的索引边界，也未深查 `live_shutter_dispatch` 新增的 `exp_signal_epoch` 路径。
3. 是否充分理解实现关系：对主要字节冲突和三大挂载点理解准确，但遗漏了测试对内部地址的耦合、身份写入归类偏移与两个工具脚本的实现限制。
4. 是否充分理解功能关系：不完全充分。
5. 是否存在尚未识别的冲突：固件二进制层面未发现漏报；发现了测试地址耦合、分类表零区共享依赖与身份写入归类偏移。
6. 是否存在遗漏的功能依赖或组合运行风险：存在。
7. 新旧版本架构变化理解是否准确：核心变化理解准确，仅漏查三处细节。
8. 实施计划是否覆盖全部必要修改：未完全覆盖。
9. 实施顺序是否正确：前半段正确，Task 6 与 Task 7 之间存在跨任务断裂。
10. 测试及验收计划是否充分：框架完整但具体执行项存在漏洞。
11. 是否存在需要先补充证据才能解决的问题：存在。
12. 是否建议开始实际实现：不建议立刻开始，先修齐并复核。
