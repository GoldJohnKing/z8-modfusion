# fenestra-z8 V71.7-r31 整合设计方案

日期：2026-12-13。状态：已按三轮独立评审结论定稿（2026-12-13；审阅记录见 `docs/review/2026-12-13-fenestra-r31-integration-independent-audit.md`、`docs/review/2026-12-13-fenestra-r31-integration-round2-adversarial-review.md` 与 `docs/review/2026-12-13-fenestra-r31-integration-round3-release-gate-review.md`；已保留用户 2026-12-13 确认的 Q1 到 Q4 决定）。改动基线：`z8-modfusion` 提交 `f2c4ef92cf60deddad3f2601495a8ad658457e2c`（`main`，工作区无已跟踪文件改动）。

本文件只做调查、风险评估和设计。它没有改动任何源代码、补丁、配置或构建脚本，没有提交，没有生成刷机用的升级包。文中地址约定：VA 是 EL1 虚拟地址，在 `.text` 与 `.rodata` 段等于 MAIN 文件偏移加 `0x40160000`。RAM 指 40 位 DRAM 地址。XM6 指 CEVA DSP，只在底座内部，本项目的各层不与它交换地址。

## 1. 项目概述与升级目标

### 1.1 目标

把 `z8-modfusion` 的底座从 fenestra-z8 V71.7-r17 换成 V71.7-r31（No-Fenestra Pure EL1，内部身份 `04.16.p0`），同时保持四个叠加层的行为不变：主体检测（spaf v36-lite）、卡上快门音（z8-card-wav v0.1.1）、N-RAW 画质重映射、五类主体识别模型（PCNNP）、Live 录音保护。

### 1.2 用户已确认的决定

- 接受失去相机内逐槽 NP3 配方编辑器。
- 接受失去 Fenestra 插件管理器。
- Q3：接受风险 RA1（r31 上游未经真机验证，由本项目真机流程承担验证）。
- Q1：新整合固件版本号定为 `05.01.p1`。
- Q2：工具与 GUI 版本号同步升至 `v1.1.0`（`TOOL_VERSION = "1.1.0"`、`APP_VERSION = "v1.1.0"`、`APP_FILE_VERSION = "1.1.0.0"`）。
- Q4：同意给 `src/z8aio/smoke.py` 增加可选 `--card` 参数，用于带卡激活态自动化冒烟（V3、V3b、V3c、V4）。

### 1.3 版本基线（已证实）

| 项 | 值 | 证据 |
|---|---|---|
| 本仓改动基线 | `f2c4ef92cf60deddad3f2601495a8ad658457e2c` | `git rev-parse HEAD` |
| 当前底座 | fenestra-z8 tag `v71.7-r17`，提交 `fe56c7e55abd7ed984de2c0b06b97d91ec2465e4` | `git submodule status`、`BASELINE.md` |
| 任务书写的 r7 | tag `v71.7-r7`，提交 `fd5c1dc7ddd1e4180c57bd6dd57c88343a6a6965` | 上游 `git show-ref` |
| 目标 r31 | 提交 `a2bd99b4fb63e370a127e4b5fc690d20d4239420`（代码与文档终点），其后的 `ee81d1801940205261907556d4a2089361e65a97` 只换截图 | 上游 `git log` |
| r31 的 Git 标签 | 没有。上游只打了 `v71.7-r7` 与 `v71.7-r17` 两个标签 | 上游 `git tag -l` |
| 当前冻结产物 | 05.00.p1，Build ID `0xD5E590E5`，内容同 04.06.p1 | `release-manifest.json`、`BASELINE.md` |

基线更正：任务书写「当前已整合 V71.7-r7」，实际是 V71.7-r17。r17 是 r7 之后 5 个提交的产物，两者都是 Fenestra 5 插件版，内部身份都是 `04.06.p0`。

子模块 `refs/fenestra-z8` 与 `refs/z8-qemu-ycx81` 的工作区都干净，本仓没有对它们做本地修改（`git status --porcelain` 为空）。

### 1.4 当前本仓产物与上游真机的差距（待验证）

上游 `PUBLICATION.json` 把 r25 和 r29 标为真机验证通过，把 r30 和 r31 标为 `physical_camera_verified: false`。本仓现有的 05.00.p1 已经过用户真机验证，但它的底座是 r17。换底座后，真机验证要从头做。

## 2. 现状分析

### 2.1 代码结构

`src/z8aio/` 是合成流水线，按固定写序把各层叠到底座上（`compose.py` 第 309 行起）。`rules/reconciliation.json` 有 48 条对账记录，每一处多层交叠必须有且只有一条记录处置，否则构建失败。`src/z8aio_gui/` 是 Windows 图形界面，调用同一套流水线。`tests/` 有 24 个 `test_*.py` 测试文件。

### 2.2 底座的生成方式

`base.py` 第 77 到 97 行在 `refs/fenestra-z8` 目录下调用 `research/z8-live/from-stock-v71r7/build.py`，产物是 `build/base-r17/main.main`（81,807,709 B，SHA-256 `9be010ef…`）和 `Z_8_0406.bin`（`e9f84e16…`）。它按三个固定哈希判断产物能否复用。

### 2.3 当前合成写序（`compose.py`）

| 步 | 内容 |
|---|---|
| 1 | spaf 采集、字符串 id 迁移 3137 到 `0xFAD`、换窗重定位、剔除 2 个菜单钩 |
| 2 | 以底座为镜像，spaf 写入逐条经对账落地 |
| 3 | 文本链（链首 `0x4032E130` 一个字，解栈跳板 32 B） |
| 3b | N-RAW 等价点钩（`0x40F3D814`）加 40 B 跳板 |
| 4 | card-wav 在 MAIN 内的写入 |
| 5 | 扩展镜像尾部 48,568 B，spaf 单元与 card-wav 单元落位 |
| 5b | 新字符串 id 审计 |
| 5c | Live 录音保护（`0x44F6C330` 钩字加 36 B 跳板） |
| 5d | 五个主体识别模型的 body 覆盖 |
| 6 | 身份终写（版本三处、尾部横幅、Build ID） |
| 6b | 对账审计与启动拷贝终点断言 |
| 6c | RAM 别名普查 |
| 7 | 重封为变长升级包 |

### 2.4 GUI 对 Fenestra 的依赖

`src/z8aio_gui/__init__.py` 第 14 到 21 行列出 6 个卡文件（`STARTUP-Z8.0` 与 5 个 `.wlm`）。`scripts/build_gui_data.py` 按上游固定的哈希校验并复制，`controller.py` 第 244 行的 `write_fenestra` 在生成成功后把它们写到输出目录。帮助页（`help_window.py` 第 91 到 140 行）按 r17 的菜单结构描述功能。

## 3. 上游版本差异

### 3.1 提交历史（r7 到 r31 共 17 个提交）

| 提交 | 日期 | 内容 |
|---|---|---|
| `fd5c1dc` | 2026-11-26 | tag v71.7-r7，Fenestra 5 插件版，Build ID `0x8394568f` |
| `4f9ddc3` | 2026-11-29 | r17 运行时：EVF 节奏、融合 XM6、连续实况、待机修复 |
| `df48c98` `fc6977e` `e8e5870` | 2026-11-29 | r17 构建脚本、from-stock 构建器、NFP 构建器 |
| `fe56c7e` | 2026-11-29 | tag v71.7-r17，Build ID `0x03492697` |
| `4880604` | 2026-12-02 | 引入 `v71r7-nofenestra/` 目录（656 个文件，约 14 万行） |
| `425d324` `91cebf6` `294eb79` | 2026-12-02 | r25 构建脚本、NFP 构建器 overlay、截图 |
| `10f7f0c` | 2026-12-02 | r25 文档，内部身份 `04.10.p0`，Build ID `0xd5be0a7a` |
| `75c68bd` | 2026-12-04 | r26 到 r31：三风格 HDF、动态颗粒、AF-S 门控、双管线 S&Q、原生菜单 |
| `ba43b4c` `9ffa52d` `6beddc2` | 2026-12-04 | r31 构建脚本与回执、NFP 构建器、截图 |
| `a2bd99b` | 2026-12-04 | r31 文档，内部身份 `04.16.p0`，Build ID `0xb99c5ff2` |
| `ee81d18` | 2026-12-08 | 英文截图，无代码变化 |

### 3.2 r31 是否移除了 Fenestra 框架（已证实：是）

三条独立证据：

1. 提交历史：`4880604` 新建独立的 `v71r7-nofenestra/` 源码树。旧源码树 `v71r7-lut-preview/` 仍保留在仓库里，`build.py` 用 `--variant {nofenestra,fenestra}` 二选一，两个变体互斥。
2. 上游回执 `r31_receipts/final-binary-audit.json`：`fenestra_signatures_found: 0`，`fenestra_free: true`。
3. 本次二进制比对：r17 独有的文本处理器 `0x401FF134`（VA）在 r31 中全零。上游 nfp-builder 的 `nofenestra_overlay.json` 里 `fenestra` 资产表为空。

### 3.3 r31 的新布局

r31 的 MAIN 长度仍是 81,807,709 B，与原厂相同。全部代码放在原厂零区里。

| VA 区间 | 大小 | 内容 |
|---|---|---|
| `0x40196000..0x4019F020` | 36,896 B | 实况照片回放界面 |
| `0x4019F020..0x4019FF40` | 3,872 B | 快门音适配器（已满） |
| `0x401A0000..0x401B0000` | 65,536 B | 显示库（用 11,856 B） |
| `0x401B0000..0x401E2000` | 204,800 B | 扩展菜单、C64 槽位、只读 USB 诊断、S&Q（用 171,416 B） |
| `0x401E2000..0x401FCD00` | 109,824 B | 实况照片运行时（用 108,896 B） |
| `0x40981000..0x40990000` | 61,440 B | 照片菜单 LUT 页（用 53,256 B） |
| `0x409B0000..0x409D8000` | 163,840 B | 胶片模拟（用 160,256 B） |
| `0x409DB000..0x409EC000` | 69,632 B | 3D LUT 引擎（用 55,180 B） |
| `0x40A31164..0x40A40F00` | 64,924 B | 全零，未用 |

r31 的 Stage 1 装了 82 个钩子加 12 条菜单 RAM 初始化补丁。上游回执 `stage1-build.json`：`unexplained_bytes: 0`。

## 4. 新旧架构对照

| 职责 | r17 的做法 | r31 的做法 | 对本仓的影响 |
|---|---|---|---|
| 插件运行方式 | Fenestra Core 把 `.wlm` 载入 EL0 沙箱执行 | 取消。没有 EL0 执行，没有 TTBR0 切换 | 6 个卡文件不再需要，GUI 要改 |
| 菜单入口 | 钩住 `0x403DB694` 与 `0x403AF53C` 两个菜单派发器 | 直接改 12 处菜单 RAM 初始化指针，用原厂菜单机制 | `menus.py` 的断言失效，要重写 |
| 菜单文本 | `0x4032E130` 挂 `0x401FF134` | `0x4032E130` 挂 `0x401EC470`，只拦 `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F` | 链尾地址变，`chain.py` 动态解码，不用改逻辑 |
| 字体 | 19 个字体调用点被钩住 | 全部还原为原厂调用，字库改为挂 `0x40880D74` 一处 | spaf 的 19 个字体钩子失去对账依据 |
| 界面线程等待 | 10 个 wait/poll 调用点被钩住 | 8 处还原，2 处（`0x40618B84`、`0x40618BE0`）改挂回放界面 | spaf 的 10 个钩子中 8 个失去对账依据 |
| 系统事件 | `0x40D60EC8` 挂 `0x401EC5E0` | `0x40D60EC8` 挂 `0x401EC514` | 地址变，语义同类 |
| 快门音接管 | `runtime()` 在 `0x4019F020`（内部调用 `live_ui_engine_get()` `0x401EC1BC`），`wanted()` 在 `0x4019FB08` | `runtime()` 仍在 `0x4019F020`，但其内部调用的 `live_ui_engine_get()` 从 `0x401EC1BC` 平移到 `0x401EC150`；`wanted()` 从 `0x4019FB08` 平移到 `0x4019FB10` | `liveguard.py` 与 `tests/test_liveguard.py:29` 均须同步更新 |
| 配置保存 | 写卡由插件做 | 全部由 CPU2 的低优先级工作线程做 | 无直接影响 |
| 安全旁路 | 卡上 `BOOT-Z8.FLAG` | 卡上 `SAFE.FLAG`，或两张卡都没有 `FENESTRA/` 目录 | 见 6.5 节风险 |
| 竖拍开关 | 易失，重启丢失 | 持久化到 `PORTRAIT0/1.CFG` | 功能改善 |
| 逐槽配方编辑 | `filmsim.wlm` 提供 | 取消，只读已有的 `FLMREC*.CFG` | 用户已接受 |
| 新增 | 无 | S&Q、三风格 HDF、动态颗粒、12 Mbps HEVC（`live_w5enc.c:43` 的 `W5_KBPS = 12000u`，是 r26 引入的 Live Photo 编码码率参数，属于实况照片改进，不单列为独立菜单功能）、AF-S 门控 | 新功能，新增 18 个 S&Q 钩子 |

## 5. 补丁体系分析

### 5.1 地址与资源总表（在 r31 上实测）

| 资源 | 地址 | 属主 | r31 上的状态 |
|---|---|---|---|
| spaf core | `0x40A32000`，1,552 B | spaf | 底座全零 |
| spaf arena | `0x40A33000`，7,600 B | spaf | 底座全零 |
| 文本链跳板 | `0x40A35000`，32 B | chain | 底座全零 |
| N-RAW 跳板 | `0x40A36000`，40 B | nraw | 底座全零 |
| Live 保护跳板 | `0x40A37000`，36 B | liveguard | 底座全零 |
| card-wav 代码单元 | `0x44F6C000` 起 | card-wav | 超出 r31 的 MAIN 末尾，由尾部扩展提供 |
| 文本链首 | `0x4032E130` | fenestra、card-wav、spaf | r31 值 `b 0x401EC470` |
| N-RAW 原钩 | `0x40F3E78C` | fenestra、spaf | r31 值 `b 0x40951510`，与 r17 相同 |
| N-RAW 处理器 | `0x40951510`，40 B | fenestra | 与 r17 逐字节相同 |
| N-RAW 等价点 | `0x40F3D814` | spaf、nraw | 在 spaf 的 AF 数据块内 |
| Live 保护钩位 | `0x44F6C330` | card-wav、liveguard | 在 card-wav 追加区内 |
| 快门音 `runtime()` | `0x4019F020` | fenestra | 头尾形态与 r17 相同；内部 `live_ui_engine_get()` 平移到 `0x401EC150` |
| 快门音 `wanted()` | `0x4019FB10` | fenestra | 从 `0x4019FB08` 平移 8 B |
| 启动拷贝终点 | `0x41184D8C` | fenestra | `0x40C00000`，与 r17 相同 |
| card-wav 的 BSS 字段 | `0x401680E8` | card-wav | r31 未改，仍是原厂值 |
| 五个主体识别模型记录 | MAIN 偏移 `0x1ED0000` 到 `0x25C8280` | pcnnp | 与原厂 0 差异 |
| 身份六处 | `0x410129FC`、`0x4164AA90`、`0x44F64954`、`0x401FE060`、`0x410129D0`、MAIN 末尾 | identity | 偏移全部不变 |

### 5.2 文本链（r31 上的形态）

```
0x4032E130  链首，b 0x44F6D0F8
  0x44F6D0F8  card-wav 桩，id 在 [0xFAE, 0xFC3) 内则处理，否则到 spaf
    0x40A32040  spaf 入口，id 是 0xFAD 则处理，否则到跳板
      0x40A35000  解栈跳板，恢复 w0..x3，弹出 0x30 栈帧，b 0x401EC470
        0x401EC470  r31 文本处理器（压 0x30 栈帧，匹配 0x1F40..0x1F4A 与 0x1F50..0x1F6F）
          0x401FDE38  r31 落空解帧后跳入的原指令重放：mov x9,#0xac48，b 0x4032E134
            0x4032E134  原厂续行（0x4032E130 是无序言叶子函数入口）
```

与 r17 相比，只有链尾变了（`0x401FF134` 换成 `0x401EC470` 与 `0x401FDE38`）。栈约定一致：spaf 入口压 0x30 栈帧，跳板逆序恢复 `w0..x3` 并弹出栈帧，进入 `0x401EC470` 时栈顶与原始调用方一致。`0x401EC470` 自身压 0x30 栈帧保存 `x19..x22, x29, x30`，未命中区间时恢复 `w0..x3` 并解帧，再尾跳 `0x401FDE38` 重放原厂指令 `mov x9,#0xac48` 回到 `0x4032E134`。本仓 `src/z8aio/chain.py` 的 `derive_chain` 从底座镜像动态解码链尾地址，逻辑不用改。

### 5.3 字符串 id 空间（已证实两两不相交）

| 使用方 | id 区间 | 来源 |
|---|---|---|
| spaf 占位拦截 | `0xC40` | `core_lite.bin` 重定位后 `0x40A324E0` 处未迁移的 `cmp w1, #0xC40`，返回空串 |
| NFP v0.5.1 | `0xC41..0xCB1`（3137 到 3249，共 113 个 id） | 走原厂语言表 |
| spaf 标题 | `0xFAD` | 由 `0xC41` 迁移 |
| card-wav 标签 | `0xFAE..0xFC2` | 由 `0xC54..0xC68` 迁移 |
| r31 照片 LUT 菜单 | `0x1F40..0x1F4A` | `photo_menu.h` 第 92 行 |
| r31 扩展菜单 | `0x1F50..0x1F5F` | `ext_menu.h` 第 36 行 |
| r31 S&Q 菜单 | `0x1F60..0x1F6D`（处理器保留至 `0x1F6F`） | `sq_engine.h` 第 57 行 |

在 r31 镜像上，`0xFAD` 的 4 字节出现次数是 2，与原厂相同，所以 id 选择结果不变。原厂与 NFP 中 `0xC40` 均为占位哨兵，spaf 在 `0x40A324E0` 的拦截当前无害且可遮蔽 NFP 负长度，建档记录用于防止后续误用。

`src/z8aio/audit/stringids.py` 必须同步修正规则，不能只改注释。具体改动为把 `NFP_ID_CLAIMS` 从 `[(0xC41, 0xC52)]` 更正为 `[(0xC41, 0xCB2)]`，新增 `R31_ID_CLAIMS = [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]`，并断言 CardWAV 标签分类表 `[class_off + 0x1F40 : class_off + 0x1F70]` 全为零且终点低于 `0x4E0C000`（见第 9.4b 节）。

既有越界读行为记录：原厂伴随字符串函数 `0x4032E258`（调用者 `0x4032B79C`，索引 `0x439F6978[lang][id]`，每语言仅宽 `0xC40` 字节）由于 `[0xA0281CD5C] == 0xFFFF` 不做小值钳位。除 spaf 桩 `0x40F412A8` 保护的 `0xFAD`（映射到 `0x70F -> 0`）之外，该函数对全部扩展 id 都存在既有越界读：NFP（`0xC41..0xCB1`，74 处非零）、CardWAV（`0xFAE..0xFC2`，35 处非零）和 r31（`0x1F40..0x1F4A` 87 处非零、`0x1F50..0x1F6F` 179 处非零），其中阿拉伯语 `lang=34` 与 `lang=35` 会读出正值 ASCII 字节。其余 8 个原厂伴随字符串函数经反汇编与全语种核对均干净。这一越界行为在裸 r31、裸 NFP 与裸 CardWAV 中原本就存在，并非本次整合引入。本轮保持与上游一致并记录在案；若后续需要彻底消除，可在已被 spaf 钩住的 `0x40F412A8` 把等值判断扩展为 `id >= 0xC40 -> 0x70F`。

### 5.4 共享挂载点

| 挂载点 | 共用方 | 处置 |
|---|---|---|
| `0x4032E130` | fenestra、card-wav、spaf | 三方链，见 5.2 |
| `0x40F3E78C` | fenestra、spaf | spaf 的 AF 数据块覆盖了 fenestra 的钩位，由 nraw 在等价点 `0x40F3D814` 恢复 |
| `0x44F6C330` | card-wav、liveguard | liveguard 改写 card-wav 单元内的一条指令 |
| 身份六处 | fenestra、spaf、card-wav、identity | identity 终写 |
| `0x401680E8` | card-wav | 数值加法，单方 |

### 5.5 功能依赖

- liveguard 依赖底座的 `runtime()` 与 `wanted()` 两个函数的地址与 ABI。
- nraw 依赖底座 `0x40951510` 处 10 条指令的形态与 `0x40F3E78C` 的钩字。
- chain 依赖底座 `0x4032E130` 的钩字与 spaf 入口序言。
- card-wav 依赖 `0x4032E130` 链位与 `0x403EE460` 的分类表引用点。
- CardWAV 标签分类表（`0x44F64B40`，显式长度 `0xC69`）由原厂 `0x4032E244` 按 id 直接索引，靠尾部零区 `0x44F657A9..0x44F6BFFF` 隐式服务 NFP、spaf、CardWAV 以及 r31 的 `0x1F40..0x1F6F`。这项跨层零区依赖由 `stringids.py` 与 `compose.py` 的构建期断言守恒。
- 全部自有代码依赖启动拷贝终点 `0x40C00000`。
- pcnnp 只依赖原厂记录区的布局。

没有发现初始化顺序依赖：各层的代码都在底座初始化之后才被调用，事件驱动的跳板不参与启动序列。

## 6. 冲突分析

本节的每条结论都在 r31 镜像上用本仓的审计模块跑过，并经过第二轮独立复核。r31 镜像的来源见 15.1 节。

### 6.1 汇总

| 检查项 | r17 | r31 |
|---|---|---|
| spaf 重定位窗口 | `0x40A32000`、`0x40A33000` | 相同 |
| 三个跳板位置 | 全零 | 全零 |
| NFP v0.5.1 等价审计（1,323 个位点） | 覆盖 1,312，缺口 0 | 覆盖 1,312，缺口 0（275 处 `diverging` 中相对 r17 仅 `0x40EA3638` 的 `live_writer_wrap` 地址移动 `+0x2C` 到 `0x401E3D40`，反汇编证实仍调用 `bl #0x409f262c` 即 `precapture_write_file`） |
| 五个主体识别模型记录区对原厂 | 0 差异 | 0 差异 |
| 存储设置区审计 | 0 冲突 | 0 冲突 |
| RAM 别名跨层交叉引用 | 0 | 0 |
| 启动拷贝终点 | `0x40C00000` | `0x40C00000` |
| card-wav 钩子对 r31 新钩子 | 无 | 无交叠 |

第二轮独立复核还通过了四项深度实测与全量扫描：

- 34 组文本链 Unicorn 实测：覆盖原厂、NFP、spaf、CardWAV、r31 全部子区间与边界值，零 `x19..x29`、`SP`、`x30` 破坏。
- 9 组真实 r31 代码 `liveguard` Unicorn 实测：不打桩直接运行 r31 `0x4019F020 -> 0x401EC150` 及全部下级函数，零活跃寄存器破坏。
- 228 个 ROM 被调函数扫描（spaf 192 个加 CardWAV 36 个对照 r31 写集）：仅 `0x403F645C` 与 `0x403EC398` 两处精确命中，反汇编证实参数不重叠。
- 1,451 个 RAM 引用交集扫描（spaf 113 个、CardWAV 81 个对照 r31 1,257 个）：交集仅限双侧只读的原厂音频全局，零写冲突。

### 6.2 必须处理的冲突（已证实）

| 编号 | 位置 | 现象 | 原因 | 影响 | 可否修复 |
|---|---|---|---|---|---|
| C1 | `src/z8aio/liveguard.py` 第 41 行、`tests/test_liveguard.py` 第 29 行 | `wanted()` 地址 `0x4019FB08` 在 r31 处是另一条指令；测试里的 `ENGINE_GET_VA = 0x401EC1BC` 在 r31 已失效 | r31 快门音段重排，`wanted()` 平移到 `0x4019FB10`，`live_ui_engine_get()` 平移到 `0x401EC150` | 构建报 `wanted() head changed`，Unicorn 测试崩溃 | 能，改常量并动态解码 `ENGINE_GET_VA` |
| C2 | `src/z8aio/menus.py` 第 53 到 55 行 | 断言 `0x403DB694` 是分支，r31 是原厂 `cmp w0,#6` | r31 不再钩菜单派发器 | 构建报 menu_page 断言失败 | 能，重写该函数 |
| C3 | `compose.py` 第 342 到 346 行 | 只剔除 2 个菜单钩，其余 30 个 spaf 钩子按原逻辑落地 | r31 把其中 27 个位点还原成原厂字节，spaf 钩子的前像正是原厂字节，所以会匹配成功并被写入 | 构建成功但固件里多出 27 个死桩跳转 | 能，改为剔除 32 个 |
| C4 | `rules/reconciliation.json` 第 10、13、14、17 到 45 条 | 32 条 R4 记录中 29 条冲突在 r31 已消失，另 3 条随第 1 步剔钩不再触发 | 同 C2、C3 | 留着会描述不存在的处置 | 能，删除全部 32 条 |
| C5 | `src/z8aio_gui/`、`scripts/build_gui_data.py` | 强制校验并写出 6 个卡文件 | r31 没有 `.wlm` | GUI 无法生成 | 能，见 9.6 |
| C6 | `src/z8aio/base.py` 第 23 到 27、54、105 行 | 固定 r17 的哈希、Build ID、目录名、包名 | 底座更换 | 复用判断永远失败 | 能 |
| C7 | `src/z8aio/compose.py` 第 266 到 272 行 | `0xEB2A01` 身份字节误入 `applied["cardwav"]` | 原厂 `03.11` 与 r31 `04.16` 在 `0xEB2A01` 同为 `0x25`，CardWAV 写入 `0x25 -> 0x45` 命中前像 | 违背 R4「上游全部跳过」语义，污染 `report.json` | 能，在 `_Reconciler.decide` 精准跳过，见 6.3 与 9.4 |
| C8 | `src/z8aio/audit/stringids.py` 第 43 到 53、214 到 254 行 | `NFP_ID_CLAIMS` 截断为 `[(0xC41, 0xC52)]`，缺失 r31 区间且未校验分类表零区 | 沿用已删 Fenestra 页模型，未覆盖 NFP 上界 `0xCB1` 与 r31 `0x1F40..0x1F6F` | 审计覆盖不全，后续调整存在碰撞风险 | 能，修正规则与构建期断言，见 9.4b |
| C9 | `tools-src/exfat-inject/embed_fen_card.py`、`tools/exfat-inject/exfat-inject` | `embed_fen_card.py` 硬编码 r17 六文件且无修正代码；`exfat-inject` 注入空目录经 `fsck.exfat -n` 实测退出码 4 必败 | `exfat-inject` 把空目录 `DataLength` 写成 32 字节（非簇大小 131,072 字节整数倍），脚本未自动修复 | 无法产出合规空 `FENESTRA/` 虚拟卡，阻塞 V3 到 V10 | 能，移植并修补 0 字节文件缺陷的纯 Python 建卡工具 `build_r31_card.py`，见 13.3 |
| C10 | `src/z8aio/envelope.py` 第 44 到 45 行 | 拒绝原厂长度 `81,807,709` B 的镜像，无法直接产出 `05.01.p0` 第一回退包 | `envelope.py` 强判 `len(main) > 81,807,709`；且 `nikon-fw-key-tool/repack_firmware.py`（无法改模块名且缺 `sig.json`）与 `z8cardwav.envelope.Package.replace_eg`（被 `CJK_EXT_2` 触发 `ValueError`）均不可用 | 真机前缺少同版本原厂长度第一回退包 | 能，唯一可用路径为 `z8cardwav.stack.pack`（或加 `allow_stock_length=True`），见 13.4 |

C3 需要展开。spaf 的 33 个钩子里，只有 `0x4032E130` 承担 spaf 的功能。其余 32 个是 Fenestra-lite 的残留直通桩：19 个字体钩子、10 个界面等待钩子、1 个系统事件钩子、2 个菜单钩子。反汇编 `core_lite.bin` 的结论是这 32 个入口要么直接跳到原厂函数，要么先重放原厂序言再跳回原厂。spaf 的勾选页链路走原厂的行表、事件指针表和 `0x403AF53C` 尾调用，不经过 `core+0x0` 与 `core+0xC8`。

在 r17 上，这些位点挂着 Fenestra 的钩子，spaf 钩子的前像（原厂字节）对不上，于是被跳过，对账记录 R4 把这个跳过登记下来。在 r31 上有 27 个位点变回原厂字节，前像对上了，钩子会被写进去。写进去的后果是这些位点跳到 spaf 的直通桩再回原厂，功能不变，但多一次跳转，而且其中有 8 个界面等待位点在 r31 没有别的钩子，r17 上这些位点同样被跳过。

另外 3 个位点（`0x40D60EC8`、`0x40618B84`、`0x40618BE0`）在 r31 上挂着 r31 自己的钩子，spaf 钩子的前像对不上，仍然会被跳过。

处置决定：32 个直通桩钩子在第 1 步全部剔除，包括那 3 个在 r31 上仍有钩子的位点。原因是它们都不承担 spaf 的功能，统一在第 1 步剔除比拆成两处处理更清晰。剔除后 spaf 的 `hooks` 只剩 `0x4032E130` 一个。

### 6.3 身份位点的差异（已证实，需在 `_Reconciler.decide` 中精准修正）

card-wav 参考构建的身份是 `04.23.w0`，r31 底座的身份是 `04.16.p0`，r17 是 `04.06.p0`，原厂是 `03.11`。偏移 `0xEB2A01` 在原厂 `03.11` 与 r31 `04.16` 同为 `0x25`。因此 CardWAV 写入 `0x25 -> 0x45` 在 r31 上会匹配前像，误入 `applied["cardwav"]`，之后再被第 6 步 `z8aio/identity` 写回 `0x25`。最终镜像字节虽不受影响，但这一过程违背了 R4「上游全部跳过」的对账语义。

修复位置：在 `src/z8aio/compose.py` 的 `_Reconciler.decide` 中，对落入 R4 身份区间的非 `z8aio/identity` 写者强制返回 `"skip"`。该判断必须放在 `if cur == w.new: return "idempotent"` 之后、`if cur == w.old: return "applied"` 之前。反例已经证实，如果放在 `cur == w.new` 之前，CardWAV 的 3 个幂等身份字节（`0xEB29FD`、`0x14EAA91`、`0x4E04955`）会被改判为跳过，导致 `cardwav` 幂等数从 4 降为 1，打崩 `tests/test_compose.py::test_idempotent_bucket_contents`。

### 6.4 行为交互（已证实无地址冲突，部分运行时序待真机验证）

- r31 新增的 18 个 S&Q 钩子与 3 个 USB 诊断钩子，和 spaf、card-wav、nraw 的全部地址零交叠。
- r31 的 11 个快门音双工钩子与 card-wav 的 9 个音频钩子零交叠，位点集合与 r17 相同。
- r31 的 `g1`、`g2`、视频菜单、按键钩子与 12 条菜单 RAM 初始化补丁，经第二轮逐项核对全部 11 个原厂函数边界、菜单项 ID、页 ID 与 NVRAM DSID 集合，证实与 spaf `custom96`、NFP 和 CardWAV 零交叠。
- r31 的 `cardslot` 读写钩子与缓存维护：路径过滤只改写以 `A:\FENESTRA` 开头的路径，不影响 CardWAV 的 `A:\CUSTOM_SOUND` 与 `B:\CUSTOM_SOUND`。反汇编证实 `hook_read` 与 `hook_write` 运行于 `FILESRV`（`Task 0x6C`，8 KiB 栈），峰值增栈 320 B；原厂 `0x408BA610` 在返回前先调用 `0x402E2B74` 做 `dc civac + dsb sy`，因此 `read_bounce` 的 `dc ivac` 经静态证明零数据丢失（硬件 DMA 并发时序仍归真机 D5）。另外 `live_dcf_dir_filter`（`0x4086BD9C`）仅由 `0x4085EF1C` 与 `0x408630A8` 两处 DCF 扫描调用，不可能过滤 `CUSTOM_SOUND`。
- SoundTask 与 `liveguard` 的三项实测代码交互：
  1. r29/r31 新增的 `exp_signal_epoch` 交互：`live_shutter_dispatch` 在调用 `wanted(r)` 之前按 `photo(m)`（要求 `*(p+24) == 0x40F9D194`）递增 `cs->exp_signal_epoch`。当 Live 开启但 `wanted(r) == 0`（音频未就绪、静音出错或取消）且 CardWAV 选中自定义音时，`liveguard` 放行 CardWAV 替换 `*(p+24)`，会抑制快门时刻这一路确认。此时仍有 `EV_C0` IRQ 和 `photo_hooks.c` 缩放两路兜底，纳入真机 D3 观测。
  2. 冷启动首拍同步恢复开销（自 r17 延续）：`m2_api` 在 `0x44F6C320` 调用 `m2_restore_for_audio()`，位于 `liveguard` 钩位 `0x44F6C330` 之前。冷启动且开启实况并存有 `M2SND0/1.CFG` 时，首张实况照片会在 `SHTSND`（4 KiB 栈）上同步完成双卡扫描、双次 WAV 导入与最多约 868 KiB 堆分配，再由 `liveguard` 丢弃。该行为纳入真机 D3 观测，必要时后续可把钩位前移到 `0x44F6C314`。
  3. Cxx 连拍尾音切换极窄竞态：如果 Cxx 连拍在 `wanted() == 0` 时启动，在投递 `cxx_tail_request()` 到 `m2_api` 之间 `wanted()` 翻为 `1`，`liveguard` 丢弃尾音请求会导致 `cxx_enabled` 与 `cxx_tail_pending` 锁死，使快门音选单报 `M2_BUSY`。由于 `live_audio_z8.c:87` 受 `*0xA02D4CB48 == 1` 限制，触发窗口极窄，纳入真机 D3 与 D5 观测。
- CardWAV 标签分类表零区依赖与 `0x4032E258` 既有越界读：CardWAV 分类表 `0x44F64B40`（显式长 `0xC69`）靠尾部零区 `0x44F657A9..0x44F6BFFF` 隐式服务 r31 的 `0x1F40..0x1F6F`，由构建期断言守恒；原厂 `0x4032E258`（`0x439F6978[lang][id]`）对非 `0xFAD` 扩展 id 存在 375 处上游既有越界读（见 5.3 节），本轮保持与上游一致并记录。
- card-wav 把 MAIN 加长 48,568 B。r31 的运行时代码没有校验 MAIN 总长度的逻辑，上游构建脚本里的长度常量在合成前已经用完。

### 6.5 风险点（待验证）

| 编号 | 风险 | 说明 |
|---|---|---|
| R1 | r31 未经上游真机验证 | 见 1.4 |
| R2 | 安全旁路的触发条件 | r31 在两张卡都没有 `FENESTRA/` 目录时进入旁路。此时 `enabled_mask` 为 0。spaf、card-wav、nraw 的跳板不读 `enabled_mask`，静态上不受影响，但没有运行验证 |
| R3 | spaf 勾选页在 r31 上的运行 | 静态链路完整，r31 上没有跑过 |
| R4 | card-wav 与 `cardslot` 读写钩子叠加 | 静态栈深（`FILESRV` 8 KiB 栈增 320 B）与缓存一致性（`0x402E2B74` 先 `dc civac` 再 `read_bounce` `dc ivac`）已证实，保留硬件 DMA 并发时序待真机 D5 验证 |
| R5 | S&Q 与主体检测在录像时同时启用 | 两者都作用于视频通路，没有一起跑过 |
| R6 | 本机工具链能否逐字节复现 r31 | 只验证了 `--check-paths`，没有跑完整构建 |
| R7 | SoundTask 三项边缘交互与冷启动首拍延迟 | 包含 `wanted()==0` 抑制 `exp_signal_epoch`、冷启动首拍同步触发 `m2_restore_for_audio()`、以及 Cxx 尾音切换极窄 `M2_BUSY` 竞态（见 6.4 节），纳入真机 D3 与 D5 观测 |
| R8 | 宿主机 `/mnt/c/Windows/Fonts/msyh.ttc` 字体版本外部依赖 | r31 Stage 3 自动读取宿主机字体文件，换机或系统更新可能导致复现哈希漂移，归入第 12 节 RA2 控制并在关卡一后建档 |

## 7. 可行性评估

### 7.1 结论

整合可行。四个叠加层依赖的全部底座位点在 r31 上要么不变，要么有明确的替代地址。需要改的是合成流水线里的常量、规则和审计逻辑，虚拟卡与回退包辅助路径，以及 GUI 的卡目录与文案逻辑。没有发现无法解决的架构冲突。

### 7.2 方案比较

| 方案 | 做法 | 可行性 | 改动范围 | 风险 | 结论 |
|---|---|---|---|---|---|
| A 直接迁移 | 以 r31 为底座，把各层重新适配 | 可行 | 流水线文件、审计、冒烟与建卡、GUI、测试 | 中：r31 自身未经真机验证 | 推荐 |
| B 适配层 | 保留 r31，加一层兼容 Fenestra 接口 | 不必要 | 多一层代码 | 高：适配层要模拟已删除的框架 | 不选 |
| C 选择性移植 | 只把 S&Q、HDF 移植到 r17 | 可行但代价大 | 要把 r31 的纯 EL1 代码搬回 Fenestra 沙箱 | 高：r25 到 r31 的菜单与配置机制全部重写 | 不选 |
| D 不升级 | 保持 r17 | 可行 | 无 | 无 | 备选，R1 无法消除时采用 |

推荐 A。B 没有要兼容的调用方，本仓的四个叠加层不调用 Fenestra 框架的任何接口，只依赖几个固定地址。C 要逆向上游的架构切换，工作量大于 A，而且之后每次上游更新都要重做。

### 7.3 直接迁移、必须重构、不可接受三类

- 直接迁移（逻辑零改动）：`chain.py`、`nraw.py`、`pcnnp.py`（逻辑零改动，仅清理第 12、117 行过时注释）、`identity.py` 的偏移（仅更新默认版本号与第 4 到 20、84 行过时注释）。
- 必须改：`base.py`、`liveguard.py`、`menus.py`、`compose.py`（剔钩步骤与 `_Reconciler.decide` 的 R4 身份区跳过逻辑）、`src/z8aio/audit/stringids.py`（规则更新与分类表零区断言）、`rules/reconciliation.json`、`smoke.py`（可选 `--card`、qtest 直读与 `boot_phase` 轮询）、`src/z8aio/envelope.py`（若增加 `allow_stock_length=True` 用于原厂长度回退包）、虚拟卡建卡工具（`tools-src/exfat-inject/build_r31_card.py`，替代旧 `embed_fen_card.py` 并满足 `fsck.exfat -v`）、GUI 卡目录与帮助页逻辑、辅助审计与采集模块的 r17 文档路径常量与注释（`src/z8aio/audit/report.py`、`src/z8aio/harvest/nfp.py`）、相关测试与发布文档。
- 不可接受的风险：没有发现。

## 8. 推荐整合方案

采用方案 A，分两个关卡。关卡一是底座复现门禁：在改动任何整合代码之前，先在本机把 r31 底座逐字节复现出来，哈希对不上就停。关卡二是整合适配：底座通过后，按第 9 节改流水线。

这样安排的原因是 r31 的 MAIN 哈希（`34ab1a4d…`）和包哈希（`f3805d44…`）是上游声明并且我能用另一条路径独立复现的，可以作为整条流水线的固定参照。底座对不上时，后面所有比对都没有意义。

## 9. 具体修改设计

行号以 `f2c4ef92` 为准。

### 9.1 `src/z8aio/base.py`

| 行 | 现在 | 改为 | 原因 |
|---|---|---|---|
| 23 | `BASE_MAIN_SHA = "9be010ef…"` | `"34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"` | 底座更换 |
| 24 | `BASE_PACKAGE_SHA = "e9f84e16…"` | `"f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5"` | 底座更换 |
| 25 | `BASE_BUILD_ID = 0x03492697` | `0xB99C5FF2` | 底座更换 |
| 27 | `DEFAULT_OUT = … "base-r17"` | `"base-r31"` | 不覆盖旧产物 |
| 54、105 | `Z_8_0406.bin` | `Z_8_0416.bin` | 上游产物改名 |
| 77 到 94 | 构建参数 | 加 `"--variant", "nofenestra"` | 上游默认值已是它，显式写出来防止默认值变化 |

`--core-clang` 保留 clang-18。上游说明里它是 `nofenestra` 变体的可选项，用来复现 `movie_hook` 的精确哈希。本机 `tools/llvm-18.1.8-noble` 与 `tools/llvm-21.1.8-ubuntu` 都在，经 `source tools/env.sh` 后版本分别是 18.1.8 与 21.1.8，与上游回执一致。

Stage 3 外部字体依赖：`base.py` 不传 `--font` 时，r31 构建器 Stage 3 自动读取 Windows 宿主机字体 `/mnt/c/Windows/Fonts/msyh.ttc`（本机已确认存在）。关卡一通过后，须在 `BASELINE.md` 记录该字体文件的大小与 SHA-256。

上游双副本说明：`refs/fenestra-z8` 中存在 `work/cardslot_v71r4/cardslot.c`（含 `DRIVE_OVERRIDE @ 0xA1171B068`）与 `build/cardslot_v71r4/cardslot.c`（无该字段）两份不一致的副本。`from-stock-v71r7/build.py` 与 r31 二进制均使用 `work/` 版本，关卡一排查复现偏差时需以此为准。

### 9.2 `src/z8aio/liveguard.py`

第 41 行 `FEN_WANTED_VA` 从 `0x4019FB08` 改为 `0x4019FB10`。同步改 `tests/test_liveguard.py` 第 4、187、243 行和 `rules/reconciliation.json` 第 47 条（现第 646 行）的 `expected.fen_wanted` 与 `action` 文本。

同步修复 `tests/test_liveguard.py` 第 29 行的 `ENGINE_GET_VA` 漂移：r31 中 `runtime()`（`0x4019F020`）内部调用的 `live_ui_engine_get()` 从 `0x401EC1BC` 平移到 `0x401EC150`。测试不再硬编码该地址，改为从 `base_main[FEN_RUNTIME_VA + 8]` 动态解码并断言等于 `0x401EC150`。另补充一条不打桩的 Unicorn 用例，在 Unicorn 中额外映射 `0xA1171B000` 页（4 KiB），直接运行真实 r31 `0x401EC150` 覆盖开机早期 `[0xA1171B080] == 0` 路径。

保持不变的断言：`runtime()` 头 `0xA9BF7BFD`、尾 `0x4019F05C`、`wanted()` 首指令是 `cbz x0` 且目标是 `ret`、card-wav 侧的 `m2_api` 形态、跳板区全零。这些在 r31 上都成立。

跳板的 9 条指令不用改：`runtime()` 与 `wanted()` 的 ABI 不变。`wanted()` 仍是纯叶子函数，只破坏 `x0`、`x8`、`x9` 与标志位。`runtime()` 按 AAPCS64 保存 `x19` 到 `x29`。

建议加一条新断言：`wanted()` 的第 7 条指令之后能找到对 `0xA03BD062C`（照片模式标志）的读取。原因是 `wanted()` 地址是硬编码的，下次上游再重排时，只有形态断言不够。

### 9.3 `src/z8aio/menus.py`

`derive_menu_dispositions` 现在验证的是「`0x403DB694` 与 `0x403AF53C` 上是 Fenestra 的钩子，spaf 的处理器行为包含原厂」。r31 上这两处是原厂字节，Fenestra 的处理器不存在。

改为以下三条断言：

1. 底座在 `0x403DB694` 起 16 条指令、`0x403AF53C` 起到 `+0x2000` 与原厂逐字节相同。
2. 保留现有的 `ASSET_RANGES` 检查（`menus.py` 第 68 到 77 行、第 435 到 444 行）：底座对 spaf 的 8 处菜单资产区间零写入。这项检查在 r31 上实测通过，防止上游以后改菜单表时漏检。
3. spaf 的 33 个钩子里，除 `0x4032E130` 外的 32 个，其目标地址都在 spaf core 的直通桩区间内，并且这些桩的形态与一份固定的清单相符。

`drop_menu_hooks` 改名为 `drop_passthrough_hooks`，剔除数量从 2 改为 32，仍然要求数量精确相等。剔除保持在 `relocate` 之后，与现在的位置相同。`relocate.py`、`audit/windows.py`、`harvest/spaf.py` 不用改，因为换窗与钩位距离检查在剔除之前完成，仍使用完整的 33 个钩子。

第 3 条断言的 32 个直通桩签名清单已在实施计划 Task 3 定稿，由对 `core_lite.bin` 的 32 个入口逐个反汇编生成，见 15.3 节。

### 9.4 `src/z8aio/compose.py`

第 342 到 346 行改为调用新的 `drop_passthrough_hooks`，剔除 32 个钩子，全部登记到 `skipped`。

跳过计数不变。r17 上 spaf 的 33 个钩子本来就全部在跳过清单里（2 个在第 1 步剔除，31 个在第 2 步被对账引擎跳过）。改后有 32 个在第 1 步剔除，1 个（`0x4032E130`）在第 2 步跳过并由第 3 步链逻辑写入。spaf 的跳过总数仍是 41 条（33 个钩子加 3 个身份补丁、3 个身份跨度、1 个 Language35、1 个链位跨度）。验收标准见 13.1。

在 `_Reconciler.decide`（第 266 到 302 行）中补充 R4 身份区跳过逻辑：若写入落入 R4 身份区间且 `owner != "z8aio/identity"`，强制返回 `"skip"`。该判断必须放在 `if cur == w.new: return "idempotent"` 之后、`if cur == w.old: return "applied"` 之前。按此位置修改后，`0xEB2A01` 不再落入 `applied["cardwav"]`。`cardwav.in_main`（37 条）分桶为落地 27 条、跳过 6 条、幂等 4 条（CardWAV 的 3 个幂等身份字节 `0xEB29FD`、`0x14EAA91`、`0x4E04955` 与链首 `0x1CE130` 继续保留在 `idempotent` 桶中），加上 `compose.py` 第 454 到 461 行登记入 `applied["cardwav"]` 的 2 条 `appended` 单元写入，最终 `len(result.applied["cardwav"]) == 29`（`29 + 6 + 4 = 39`，加 spaf 100、自有 11、pcnnp 5，总登记数 155 条保持不变）。

`SANCTIONED_MULTI_WRITERS`（第 87 行起）不用改：四个位点 `0x4032E130`、`0x40F3E78C`、`0x40F3D814`、`0x44F6C330` 在 r31 上不变。

### 9.4b `src/z8aio/audit/stringids.py`

本模块必须做实质代码修改，不能只改注释：

1. 将 `NFP_ID_CLAIMS` 从 `[(0xC41, 0xC52)]` 更正为 `[(0xC41, 0xCB2)]`，完整覆盖 NFP v0.5.1 的 `0xC41..0xCB1`（3137 到 3249）。
2. 新增 `R31_ID_CLAIMS = [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]`，并纳入新 id 冲突检查集合。由于 `src/z8aio/audit/stringids.py` 第 229 行原本先检查 `v > ID_MAX`（`0xFFF`），新增 `R31_ID_CLAIMS`（`0x1F40..0x1F4B`、`0x1F50..0x1F70`）的拒绝判定必须置于 `v > ID_MAX` 之前，避免成为不可达分支。
3. 在 `assert_new_ids` 中新增构建期断言：验证 `class_table_off + 0x1F70 <= 0x4E0C000`（不越过 CardWAV 代码单元文件偏移起点 `0x4E0C000`），且合成镜像中 `[class_table_off + 0x1F40 : class_table_off + 0x1F70]` 全为零。
4. 同步补充 `tests/test_stringids.py`，验证上述保留区间与分类表零区边界断言均能按预期拦截冲突。

### 9.5 `rules/reconciliation.json`

条目按 0 起始编号，共 48 条（编号 0 到 47）。

| 操作 | 条目（0 起始编号） | 数量 |
|---|---|---|
| 删除 | 第 13、14 条（`va:0x403DB694`、`va:0x403AF53C`） | 2 |
| 删除 | 第 17 到 43 条（19 个字体位点加 8 个界面等待位点） | 27 |
| 删除 | 第 10 条（`va:0x40D60EC8`）、第 44、45 条（`va:0x40618B84`、`va:0x40618BE0`） | 3 |
| 保留并改值与说明 | 第 0 条（`va:0x4032E130`）：`fenestra_handler` 改 `"0x401EC470"`，`fenestra_word` 改 `"17faf8d0"`，并将失实的 r17 描述（原称吸收型处理器且链上没有一方跳到 `0x4032E134`）改写为 r31 真实回落链（未命中时经 `0x401FDE38` 重放 `mov x9,#0xac48` 回到 `0x4032E134`） | 1 |
| 保留并清旧字样 | 第 1 条（`va:0x401680E8`）：清理「r17 底座」字样，改为 r31 底座 | 1 |
| 保留并清旧字样 | 第 2、3、4、16 条（4 处身份与尾部横幅区间）：同步清理过时的 `05.00.p1` 字样，更新为 `05.01.p1` | 4 |
| 保留并改说明 | 第 7 条（`range:0x401A0000-0x401E6000`）：说明改为 r31 的显示库与扩展菜单占用该区间 | 1 |
| 保留并改值与说明 | 第 15 条（`range:0x401FE060-0x401FE064`，现第 222 行）：`expected.base_build_id` 改 `0xB99C5FF2`，同时将 `action` 文本中的旧底座值 `0x03492697` 更新为 `0xB99C5FF2` | 1 |
| 保留并改值与说明 | 第 47 条（`va:0x44F6C330`，现第 646 行）：`expected.fen_wanted` 改 `0x4019FB10`，同时将 `action` 文本中的旧地址 `0x4019FB08` 更新为 `0x4019FB10` | 1 |
| 保留并清旧说明 | 第 6、9、11、12 条：清理过时的 `menus-r17.md` 引用与 Fenestra `0xCB6` 旧模型说明（第 6 条去掉 Fenestra `0xCB6` 模块页旧描述并改为 r31 规则，第 9、11、12 条去掉对 `menus-r17.md` 的过时引用） | 4 |
| 保留不变 | 其余 3 条（第 5、8、46 条） | 3 |

删除 32 条后，对账记录从 48 条减到 16 条。

第 10、44、45 条一并删除。这 3 个位点在 r31 上仍有钩子，但 spaf 的钩子已经在第 1 步被 `drop_passthrough_hooks` 剔除，不会进入第 2 步对账引擎，也不会出现在 `applied` 里。留着它们只会描述一条不会被执行的处置。

`tests/test_rules.py` 不检查记录总条数。它检查的 8 个键（`va:0x4032E130`、`va:0x401680E8`、`id:3137`、`range:0x401A0000-0x401E6000` 和 4 个身份区间）全部在保留的 16 条之内，不会失败。

### 9.6 GUI 与发布脚本

r31 仍然需要卡上有 `FENESTRA/` 目录，否则进入安全旁路（见 `ext_cfg.c` 的 `boot_probe_step`）。但卡文件不再由本仓提供：r31 第一次运行时自己建目录和配置。

| 文件 | 改动 |
|---|---|
| `src/z8aio_gui/__init__.py` 第 14 到 21 行 | 删除 `FENESTRA_FILES` |
| `scripts/build_gui_data.py` 第 38、44 到 56、92 到 98、122 到 125、218 到 223、294 行 | 删除卡文件的校验与复制 |
| `src/z8aio_gui/resources.py` 第 13、28、90、95、107 行 | 删除 `fenestra_dir` 字段与卡文件的存在性检查 |
| `src/z8aio_gui/controller.py` 第 244 到 270、322、415 到 426 行 | `write_fenestra` 改为只建一个空的 `FENESTRA` 目录 |
| `src/z8aio_gui/__main__.py` 第 46、113 到 133 行 | 同上 |
| `src/z8aio_gui/app.py` 第 55、232 行、`src/z8aio_gui/help_window.py` 第 91 到 159、350 到 375、495 到 496、934、1062 到 1159 行 | 文案改为 r31 功能目录、卡目录与老卡迁移说明，并新增真机验证状态标签 |

`help_window.py` 的 r31 功能目录定稿契约：总计 6 组 31 项，各组项数为 `[9, 10, 3, 2, 5, 2]`，`FEATURES_SUBTITLE` 同步改为「基于 Nikon Z8 官方固件 C 3.11，整合以下六类共 31 项功能。」。第 0 组（`key="fenestra"`，`source_label="fenestra-z8 V71.7-r31"`）定稿为以下 9 项：

1. `Z8 扩展菜单与只读诊断`：设置菜单第 0 行 `Z8 Extensions`，含 6 个子视图（实况照片、胶片模拟、LUT、C64、诊断、S&Q）；空 `FENESTRA/` 激活，`SAFE.FLAG` 或两张卡均无该目录进入安全旁路；含只读 USB 诊断，并说明诊断页写死 `C 4.16 Pure EL1 +USB`。
2. `Nikon Zf 动态胶片颗粒模拟`：动态无缝颗粒，仍需用户自备 `ZF_GRAIN.BIN`。
3. `三风格高光柔焦 HDF（Highlight Diffusion Filter）`：Standard、Black Mist、White Mist 三风格 × 4 档强度。
4. `连续实况照片（Live Photo）`：12 Mbps 1280×852 HEVC 编码、AF-S 真实曝光门控、PAIRQ 断电续传。
5. `Live Photo 状态显示与快捷回放`。
6. `实时 3D LUT 调色`。
7. `C64 Picture Control 滤镜槽`：支持手动卡槽选择。
8. `竖屏录像（Portrait Video）`：持久化保存到 `PORTRAIT0/1.CFG`，重启不丢失。
9. `原生慢与快动作（S&Q）`：5 档慢动作 24p/25p/30p/50p/60p 加 6 档快动作 2x/4x/8x/12x/24x/30x，双管线支持 H.264/H.265 及 ProRes/N-RAW，入口涵盖视频菜单第 45 行页 `0x551`、`g1` 第 39 行、`g2` 第 94 行与视频 i 菜单。

按上述 9 项命名与文案，在帮助页搜索 `"lut"` 恰好命中 2 条（`Z8 扩展菜单与只读诊断`、`实时 3D LUT 调色`），与原有搜索用例结构衔接。

GUI 真机验证状态展示契约：主窗口（`app.py:232` 固件补丁版本行下方）与 `HelpWindow` 左侧栏（`help_window.py:934` 固件补丁版本行下方）各增加一行只读状态标签，由 `self._resources.manifest.device_verified` 派生。为 `False` 时显示 `真机验证状态：尚未完成真机验证`，为 `True` 时显示 `真机验证状态：已完成真机验证`。`usage` 与 `flash` 两页正文不引入 `tests/test_gui_app.py:1062-1077` 的禁用词（`"未实测"`、`"已知限制"`、`"如实说明"`）。

老用户从 `05.00.p1`（r17）升级到 `05.01.p1`（r31）的存储卡迁移指引（写入 `docs/release-user-guide.md` 与 `help_window.py` 刷机步骤页）：

- 保留存储卡上的 `FENESTRA/` 目录以及原有 `*.CFG` 配置文件（`FLP1`、`ZFS1`、`ZLT1`、`ZFR1`、`ZSC1`、`SCS1` 均向后兼容）、`LUTS/` 目录与 `ZF_GRAIN.BIN`。
- 旧的 `STARTUP-Z8.0` 与 5 个 `.wlm` 文件不再加载，可以安全删除，不删也无害。
- 醒目提示安全旁路标志文件已由 `BOOT-Z8.FLAG` 改为 `SAFE.FLAG`。旧 `BOOT-Z8.FLAG` 已失效，4 个有效检测位置为 `A:\SAFE.FLAG`、`A:\FENESTRA\SAFE.FLAG`、`B:\SAFE.FLAG`、`B:\FENESTRA\SAFE.FLAG`。

上游的四个许可文件（`LICENSE`、`LICENSE-Z8.md`、`EXCEPTIONS.md`、`NOTICE`）在 `fe56c7e` 到 `ee81d18` 之间没有改动，许可清单不用改。

卡目录与旧资产的明确分工：

| 事项 | 决定 |
|---|---|
| 谁建空的 `FENESTRA` 目录 | 只有 GUI 建。`controller.py` 第 415 行在 `run_build` 成功后调用，目标已存在时抛 `FileExistsError`，所以命令行构建不能重复建目录 |
| 命令行构建（`release.py` 的 `run_build`） | 不建目录。套件 `README.txt` 与 `docs/release-user-guide.md` 写明：用户在存储卡根目录手动建一个空的 `FENESTRA` 目录，或在相机设置菜单第 0 行里点初始化 |
| `Resources.fenestra_dir` 与 `write_fenestra` 接口 | 删除 `Resources.fenestra_dir` 字段，把 `write_fenestra(dest: Path)` 改为单参数函数，只原子创建空目录 `dest`（`mkdir`），不再接收 `src`。`build/gui-data/` 与 Nuitka 暂存目录不再含 `FENESTRA`，`scripts/build_gui_data.py` 的 `staged_data_files` 去掉 6 个卡文件，白名单总数从 24 减到 18 |
| `--verify-bundle` 自检 | `src/z8aio_gui/__main__.py` 第 113 到 133 行不再检查 6 个文件，改为断言输出目录下存在空目录 `scratch / "FENESTRA"`（`fenestra_dir.is_dir()` 且目录内容为空） |
| `fenestra-card-files.zip` | 直接废弃。`docs/release-assets.md` 的资产表与组装步骤删除该资产 |
| GUI 打包脚本 `scripts/build_gui_exe.ps1` | 该脚本本身没有卡文件检查，全部委托给 `build_gui_data.py`，不用改；但它自身不调用 `--verify-bundle`，打包完成后须单独执行一次 `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <report> --stock <Z_8_0311.bin>` |

空的 `FENESTRA` 目录足够让 r31 退出安全旁路。`ext_cfg.c` 第 1190 到 1274 行的 `boot_probe_step` 只检查 `dir_exists_raw("A:\\FENESTRA")` 或 `B:\\FENESTRA` 且不存在 `SAFE.FLAG`，不要求目录内有文件。r31 激活后会自己写出配置文件。

### 9.7 版本号与文档同步

本仓现在的固件身份是 `05.00.p1`，这是本仓自己的编号，与上游的 `04.16.p0` 无关。换底座后定为 `05.01.p1`，表示在 05.00.p1 基础上换了一次底座。`identity.py` 第 44 行的 `DEFAULT_VERSION` 改一处。

工具版本号同步升级：`src/z8aio/release.py` 第 40 行的 `TOOL_VERSION`、`src/z8aio_gui/__init__.py` 第 8 到 10 行的 `APP_VERSION` 与 `APP_FILE_VERSION`，以及发布套件名 `z8-modfusion-kit-v<工具版本>.zip`。原因是底层固件底座、补丁和 GUI 输出行为（不再写卡文件）都发生了变化，沿用 `1.0.0` 会让两代不同结构的发布件同名，现已确定升至 `v1.1.0`（见 15.4 节 Q2）。

真机验证状态的诚实声明：`src/z8aio/release.py` 第 1818 与 1819 行写死的真机结论与「随 04.06.p1 验证」，以及 `tests/test_release_tool.py` 第 1446 到 1456 行硬断言「已通过真机验证」在 r31 上都不再成立。本方案在 `release-manifest.json` 新增顶层布尔字段 `device_verified`（schema 从 `z8-modfusion-release/v2` 升到 `v3`），实施初期设为 `false`。`src/z8aio/release.py::_kit_readme` 必须同时切换第 1818 与 1819 两行，确保 `device_verified=False` 时不残留「已通过真机验证」，明确声明「基于 r31 的整合产物尚未完成真机验证」；等第 13.4 节 D1 到 D7 全部真机通过后，再把 `device_verified` 改为 `true` 并同步文档。

同步清理旧版本与旧真机声明的文档位置如下，在 `device_verified=False` 阶段严禁残留旧结论：

- `release-manifest.json` 第 38 行（`references.freeze_analysis`）
- `README.md` 中文区第 7、15、29、32、33、37、67、89 行（旧版本号与真机描述）及英文区第 101、103 行（旧版本号、`real-device verified`、`v1.0.0` 与卡文件描述）
- `docs/release-user-guide.md` 第 5 行（旧真机验证声明）、第 113、132 行（旧真机刷入声明、旧回退包名 `Z_8_0406.bin`）以及第 148、185 行（删除废弃的 `fenestra-card-files.zip` 描述），并补入老卡迁移指引
- `docs/feature-catalog.md`
- `docs/manual-verification.md`
- `docs/plan-device-stages.md`

r31 的扩展菜单诊断页写死了字符串 `C 4.16 Pure EL1 +USB`，不读本仓盖的版本号。USB 诊断会回报 `0x401FE060` 的 Build ID，那个是本仓盖的值。这不是冲突，但用户在诊断页看到的版本号与相机固件版本页不同，帮助页要说明。

### 9.8 测试

| 文件 | 改动 |
|---|---|
| `tests/test_base.py` 第 19 行 | 函数名与哈希改为 r31 |
| `tests/test_identity.py` 第 26、43、48 到 55、84 到 86、141 到 146 行 | 更新基准 Build ID 与版本字样；第 48 到 55 行对 `base_main` 盖章从 `04.06.p0` 改为 `04.16.p0`；第 84 到 86、141 到 146 行从 `05.00` / `05.00.p1` 改为 `05.01` / `05.01.p1` |
| `tests/test_menus.py` | 原 12 个用例中 4 个是 Unicorn 执行级测试。删除走 Fenestra 专属路径的 `test_nav_fenestra_special_target` 与 `test_menu_page_fenestra_special_id_short_circuits`；保留走原厂路径的 `test_nav_stock_target_enters_stock_body` 与 `test_menu_page_serves_spaf_row`，直接验证原厂 `0x403AF53C` 与 `0x403DB694` 能到达 spaf 的行。其余 8 个静态用例按新的三条断言与 32 钩剔除重写 |
| `tests/test_liveguard.py` 第 4、29、187、243 行 | `wanted()` 地址改为 `0x4019FB10`；第 29 行 `ENGINE_GET_VA` 改为从 `base_main[FEN_RUNTIME_VA + 8]` 动态解码并断言等于 `0x401EC150`；新增不打桩直接运行真实 r31 `0x401EC150` 覆盖 `[0xA1171B080] == 0` 的 Unicorn 用例，须在 Unicorn 中额外映射 `0xA1171B000` 页（4 KiB）；Task 2 独立单测不得依赖触发整条 `compose()` 的 `composed` fixture（全量 `composed` 用例待 `menus.py` 与 `compose.py` 就位后在 Task 4 运行） |
| `tests/test_stringids.py` | 新增用例验证 `NFP_ID_CLAIMS`（`0xC41..0xCB1`）、`R31_ID_CLAIMS`（`0x1F40..0x1F4A`、`0x1F50..0x1F6F`，且拒绝判定先于 `v > ID_MAX`）以及 `assert_new_ids` 的分类表零区与 `0x4E0C000` 上界断言 |
| `tests/test_rules.py` | 无需修改断言（该文件不检查总条数，所查 8 个键全部保留） |
| `tests/test_compose.py` 第 259 到 275、283、285 到 292、323、328、374、380、554 到 585 行 | 更新版本字样与底座 Build ID 断言；第 285 到 292 行将 `0x403DB694` 与 `0x403AF53C` 改为断言原厂字节；第 323、328、374、380 行将 `eg2070_0500p1.bi` 改为 `eg2070_0501p1.bi`；第 554 到 585 行断言 `len(result.applied["cardwav"]) == 29`（`in_main` 27 加 `appended` 2）、`cardwav` 跳过 6 条、幂等 4 条、总登记数 `total == 155`，且 `applied["cardwav"]` 与 `IDENTITY_SITES` 零交叠 |
| `tests/test_pcnnp.py` 第 276 到 285 行 | 版本身份断言中的 `05.00.p1` 改为 `05.01.p1` |
| `tests/test_smoke.py` 第 53 到 60 行及新增用例 | 第 53 到 60 行同步加入 `"chain-r31-handler"`（覆盖 6 个链门禁位点）；新增非法虚拟卡（无 MBR 的裸 exFAT 分区镜像）拦截单测与 qtest 读取 `Z8NfControlState` 轮询单测 |
| `tests/test_release_tool.py` 第 29、33 到 54、60 到 92、1424 到 1444、1446 到 1456、1765 行及全部 `05.00.p1` | 更新第 29 行 `PATCH_PATH` 与冻结常量、`_manifest_dict` 升至 schema `v3` 加 `device_verified`、套件名 `v1.1.0`、12 字节与 8 字节新残留统计、`device_verified` 双向文案开关测试 |
| `tests/test_gui_data.py` 第 18 到 27、29 到 35、102、109 到 111、129、138、214、297、324 到 325、331、397 到 406、409 到 426、442、450 到 460、696、715、782 到 826 行 | 更新第 18 到 27 行 `UPSTREAM_PIN`、第 111 行 `build_id`，假清单升 `v3` 加 `device_verified`，版本号升 `v1.1.0`；删除 `FENESTRA_FILES` 及卡文件篡改、缺失、参数化用例（含 `("fenestra", "lut.wlm")`）与上游六文件校验，白名单总数从 24 改为 18；`_fake_repo` 与 `_fake_stage_repo` 返回元组移除 `card_bytes` 并联动修改全部调用点；第 793 行所在的用例因 `build_data` 不再创建 `FENESTRA` 目录，须先手动 `mkdir` 再写 `extra.wlm` 来测试白名单过滤 |
| `tests/test_gui_controller.py` 第 19、38 到 40、58、73 到 80、389 到 404、412、444 到 445、450、559、690 到 699、715 行 | 更新第 40 行 `build_id` 与版本号，假清单升 `v3` 加 `device_verified`；删除 `fenestra_dir` 与六文件断言，改为验证只创建空 `FENESTRA` 目录；联动调整第 412 行调用，将第 559 行 `def fail_fenestra(_dest, _src):` 与第 715 行双参 `write_fenestra` 改为单参 |
| `tests/test_gui_app.py` 第 56、78 到 138、504 到 523、625、939、966 到 1023、1060、1072 到 1077、1366 到 1375、2008 到 2058、2306 到 2344、2589 到 2590 行 | 假清单升 `v3` 加 `device_verified`、31 项功能目录与搜 `"lut"` 命中 2 条、主窗口与帮助页 `device_verified` 双向状态标签测试、保持 `usage`/`flash` 不触发禁用词、删除六文件断言改为验证输出目录里存在空 `FENESTRA` 目录 |

同期清理过时路径与注释（AUD-P3-01）：`src/z8aio/audit/report.py` 第 19、92 行、`src/z8aio/harvest/nfp.py` 第 24、61 行、`src/z8aio/pcnnp.py` 第 12、117 行与 `src/z8aio/identity.py` 第 4 到 20、84 行的 r17 与 `05.00.p1` 过时路径和注释同步更新为 r31 与 `05.01.p1`（其中 `pcnnp.py` 逻辑零改动）。

### 9.9 执行顺序与依赖

冻结、补丁生成与测试之间存在先后依赖：`scripts/build_release_patch.py` 第 69 到 74 行会先读 `release-manifest.json` 比对目标 MAIN 哈希，不一致就拒绝生成；`scripts/build_gui_data.py` 又依赖新生成的补丁与清单；`tests/test_release_tool.py` 与 GUI 测试则依赖前两者全部就位。因此必须按两轮更新清单的顺序执行：

```
步骤 1  底座复现门禁（先不改整合代码，只跑 r31 底座构建并验哈希；通过后记录宿主机 msyh.ttc 大小与 SHA-256）
          │ 哈希对不上则停，向用户报告
步骤 2  base.py 常量 ──┐
步骤 3  liveguard.py  ─┤  三者互不依赖，可以并行
步骤 4  menus.py + compose.py（含 _Reconciler.decide）+ stringids.py + reconciliation.json + identity.py ─┘
          │
步骤 5  compose() 跑通，运行第 13.1 节全部静态分析与核心单测
          │
步骤 6  z8-qemu 验证与交互前置：
          6a 先移植并修补建卡工具 tools-src/exfat-inject/build_r31_card.py，
              确保每张模板卡通过 fsck.exfat -v（退出码 0），同步更新 docs/manual-verification.md
          6b 完成 smoke.py 改造后，以同一版 smoke.py（9 个探针位点、6 个链门禁）
              跑无卡自动化 V1、V2 与带卡自动化 V3、V3b、V3c、V4（先复制模板卡到临时路径）
          6c 向用户提交 V5 到 V10 按键步骤并等待确认
          │
步骤 7  冻结产物与两轮清单更新（device_verified = false）：
          7a 第一轮写 release-manifest.json（version、build_id、target_main、output、schema v3、device_verified=false）
          7b 运行 scripts/build_release_patch.py 生成补丁，重测 12 字节与 8 字节原厂残留统计
          7c 第二轮回写补丁大小与哈希进 release-manifest.json，同步 BASELINE.md 与发布文档，
             并同步将 3 份 GUI 测试假清单（test_gui_data.py:109、test_gui_controller.py:38、test_gui_app.py:90）
             升至 v3 并加 device_verified（消除步骤 7 到步骤 8 之间的测试断裂）
          │
步骤 8  更新 GUI、scripts/build_gui_data.py、运行数据组装并让全部测试通过；
        同步更新 docs/plan-device-stages.md 至 05.01.p1 / r31，并产出且独立验包第一回退包 05.01.p0
          │
步骤 9  真机分阶段验证 D1 到 D7（需用户已确认 Q3 / RA1；通过后由用户确认再把 device_verified 改为 true 并同步文档与 exe）
```

暂停关卡汇总：

| 位置 | 等待什么 |
|---|---|
| 步骤 1 之后 | 底座哈希与 `34ab1a4d…` / `f3805d44…` 对不上就停 |
| 步骤 6c 交互前 | 已更新 `docs/manual-verification.md`，向用户提交 V5 到 V10 的验证方案、卡内容和按键步骤，确认后才做交互 |
| 步骤 9 之前 | 用户确认 Q3（接受 RA1）、已更新 `docs/plan-device-stages.md`、确认真机分阶段清单与两个回退包齐备且第一回退包验包与预冒烟通过 |
| 步骤 9 之后 | 用户确认真机全部通过，才允许把 `device_verified` 改为 `true` |

高风险、需要专门验证的步骤：步骤 1（工具链与字体差异会让后面全部失效）、步骤 4（剔钩数量从 2 变 32，且 `_Reconciler.decide` 放置位置错误会打崩幂等桶）。

## 10. Hook 与补丁执行顺序设计

r31 上的执行顺序与 r17 相同，没有需要重新设计的链。

| 挂载点 | 执行顺序 | 前置条件 | 被覆盖指令 | 返回路径 |
|---|---|---|---|---|
| `0x4032E130` | card-wav，spaf，跳板，r31 处理器，原厂 | 无 | 原厂 `mov x9,#0xac48`，由 r31 在 `0x401FDE38` 重放 | 原厂 `0x4032E134` |
| `0x40F3E78C` | spaf 数据块内代码，到等价点 `0x40F3D814`，nraw 跳板，回 `0x40F4101C` | 无 | spaf 的 `str w0,[x19,#0x378]`，跳板内重放 | spaf 数据块收尾 |
| `0x44F6C330` | liveguard 跳板，调 `runtime()` 与 `wanted()`，成立走返回 0 出口，不成立重放原指令 | card-wav 已选中自定义音 | `ldur w8,[x19,#-0xc]` | `0x44F6C654` 或 `0x44F6C334` |

合成写序不变，见 2.3。只有第 1 步的剔钩数量变了。

## 11. 功能依赖关系设计

```
r31 底座
 ├── 文本处理器 0x401EC470  ←── chain（链尾）
 ├── runtime 0x4019F020      ←── liveguard（内部调 0x401EC150）
 ├── wanted 0x4019FB10       ←── liveguard
 ├── N-RAW 处理器 0x40951510 ←── nraw（跳板原样拷贝这 10 条指令）
 ├── 启动拷贝终点 0x40C00000 ←── 全部自有代码
 └── 零区 0x40A31164..0x40A40F00 ←── spaf 单元与三个跳板

CardWAV 标签分类表 0x44F64B40（长 0xC69）+ 尾部零区 0x44F657A9..0x44F6BFFF
 └── 隐式服务 NFP、spaf、CardWAV 与 r31 0x1F40..0x1F6F（由 stringids.py 断言守恒）
```

初始化顺序：r31 在 `0x40D60EC8` 的事件 19 上启动自己的工作线程。spaf 的 AF 功能由原厂 AF 流程调用，card-wav 由原厂音频流程调用，都不依赖 r31 的线程。没有需要调整的初始化顺序。

启用与禁用：r31 的安全旁路不影响 spaf、card-wav、nraw 的跳板，因为它们不读 `enabled_mask`。这意味着即使 r31 进入旁路，主体检测和自定义快门音仍然生效。这是预期行为，与 r17 一致。SoundTask 侧与 `liveguard` 的三项边缘交互（`exp_signal_epoch`、`m2_restore_for_audio()`、Cxx 尾音竞态）见第 6.4 节，均纳入真机 D3 与 D5 观测。

## 12. 风险评估

| 编号 | 风险 | 等级 | 发生条件 | 影响 | 预防 | 应对 |
|---|---|---|---|---|---|---|
| RA1 | r31 自身有真机问题 | 高 | r30、r31 未经上游真机验证 | 相机不稳定或功能异常 | 关卡二之前请用户决定是否接受 | 回退到 `05.01.p0` 或 `05.00.p1` |
| RA2 | 本机工具链或宿主机字体导致复现不出 r31（含 R8） | 中 | clang 版本、第三方归档或 `/mnt/c/Windows/Fonts/msyh.ttc` 字体版本不同 | 关卡一失败 | 步骤 1 先做；通过后在 `BASELINE.md` 记录字体大小与 SHA-256 | 停止，用上游 overlay 生成的参照镜像做只读比对，不进入实施 |
| RA3 | 剔钩清单有误 | 中 | 32 个钩子里有承担功能的 | 丢功能或留死桩 | 形态清单加精确计数断言 | 逐个反汇编核对 |
| RA4 | `wanted()` 平移后语义变了 | 低 | 上游改了判定条件 | Live 录音时快门音出错 | 源码已逐行比对一致，Unicorn 9 组真实代码实测通过 | 真机验证 D3 |
| RA5 | 安全旁路的触发让用户困惑 | 低 | 新卡上没有 `FENESTRA/` 目录，或老用户误继续使用已失效的 `BOOT-Z8.FLAG` | r31 的功能全部关闭或旁路未按预期生效 | GUI 建空目录，帮助页与用户指南写明 `SAFE.FLAG` 与老卡迁移 | 手动建目录或改用 `SAFE.FLAG` |
| RA6 | S&Q 与主体检测在录像时冲突 | 待定 | 两者同时启用 | 未知 | 真机验证 D6 | 关闭其中一个 |
| RA7 | 新增 18 个 S&Q 钩子与原厂录像流程的交互 | 待定 | 使用 S&Q | 未知 | 这是 r31 自身的风险 | 不用 S&Q |
| RA8 | SoundTask 三项边缘交互与冷启动首拍延迟（对应 R7） | 低到中 | Live 开启但 `wanted()==0` 且启用 CardWAV；冷启动首拍实况触发 `m2_restore_for_audio()`；Cxx 连拍尾音切换极窄竞态 | 抑制 1 路曝光确认、首拍同步读卡与堆分配延迟、极窄窗口下 `M2_BUSY` | 纳入真机 D3 与 D5 专项观测 | 若冷启动首拍延迟明显，后续可将 `liveguard` 钩位前移至 `0x44F6C314` |

RA1 是最重要的风险，而且它不是代码分析能消除的。

既有已知限制（自 r17 延续，接受现状）：SPAF 设置间隙 `0xA03D49D08/0C` 不随相机 A/B 设置银行拷贝。

## 13. 测试验证方案

### 13.1 静态分析

| 检查 | 方法 | 通过标准 |
|---|---|---|
| 底座复现 | 步骤 1 的构建产物哈希 | MAIN 与包的哈希都等于上游声明 |
| 写集交集 | `audit/intersect.py` 的两两冲突 | 交叠处都有对账记录 |
| 单写者 | `audit_applied` | 除白名单外每字节只有一个写者；`applied["cardwav"]` 不含身份字节（与 `IDENTITY_SITES` 零交叠，`0xEB2A01` 归入 `skipped`），`len(result.applied["cardwav"]) == 29`（`cardwav.in_main` 落地 27 条加 `compose.py` 第 454 到 461 行 `appended` 单元 2 条），`cardwav` 跳过 6 条、幂等 4 条（`29 + 6 + 4 = 39`，加 spaf 100、自有 11、pcnnp 5，总登记数 155 条不变） |
| 剔钩结果 | `report.json` 的 `skipped` | spaf 跳过 41 条，与 05.00.p1 相同（32 个第 1 步剔除的直通桩钩子、1 个第 2 步跳过的链位钩子，加 8 条身份、Language35 与链位跨度） |
| 链形态 | 反汇编 `0x4032E130` 起的六个位点（链首、`0x44F6D0F8`、`0x40A32040`、`0x40A35000`、`0x401EC470`、`0x401FDE38`）及原厂续行 `0x4032E134` | 与 5.2 节一致 |
| 新 id 审计 | `assert_new_ids` | `0xFAD` 与 card-wav 的 21 个 id 可用；拒绝 `NFP_ID_CLAIMS`（`0xC41..0xCB1`）与 `R31_ID_CLAIMS`（`0x1F40..0x1F4A`、`0x1F50..0x1F6F`）；分类表 `[class_table_off + 0x1F40 : class_table_off + 0x1F70]` 全零且 `class_table_off + 0x1F70 <= 0x4E0C000` |
| RAM 别名 | `ram_alias_census` | 自有代码不在窗口内，交叉引用 0 |
| 启动拷贝终点 | `assert_copy_end` | `0x40C00000` 不低于 `0x40A37024` |
| NFP 等价 | `parity_audit` | 缺口 0 |
| 对原厂的差分 | 合成镜像对 r31 参照镜像 | 差异只落在各层登记的写入范围内 |

最后一项是本次新增的检查，目的是证明合成没有改动任何未登记的字节。

### 13.2 构建验证

| 检查 | 通过标准 |
|---|---|
| 全部单元测试 | 通过 |
| 双跑一致性 | 两次合成的 MAIN 逐字节相同 |
| 独立解封 | `nikon-fw-key-tool` 解出的 5 个模块 CRC 与包 CRC 正确 |
| 补丁生成 | `stock_leak_stats` 的 16 字节重合为 0 |
| 用户侧流程 | 用补丁加原厂包重建，哈希等于冻结值 |

### 13.3 功能验证（z8-qemu）

`src/z8aio/smoke.py` 的 `boot_smoke` 与 `execution_probe` 当前不传 `--card`，挂载的是空卡，r31 开机后会进入安全旁路并关闭扩展模块。因此 z8-qemu 验证必须拆成无卡（旁路）和带卡（激活）两组。

`smoke.py` 的三项改造硬约束：

1. `_validate_card` 必须放在 `boot_smoke` 与 `execution_probe` 首行（早于 `VENV_PY`、`QEMU_BIN` 依赖检查与 `shutil.rmtree`），并要求 MBR 首分区起始 LBA >= 1（`start >= 512`），拒绝无 MBR 的裸 exFAT 分区镜像。
2. 读取 `Z8NfControlState @ 0xA1171B090` 改用 qtest `g.read_bytes(0xA1171B090, 24)`，禁止走 GDB `m` 命令（避免 gdbstub 在 QMP 密集阶段卡住）。带卡运行 `execution_probe` 时，在 6 个链断点全部命中后只做有界轮询，等待 `boot_phase in (2, 3)`（避免 10 秒墙钟反复重置 `phase = 0`）。随后校验 `magic == 0x31464E5A` 并返回 `nf_ctrl`，预期值可由可选参数控制。`execution_probe` 内部不得写死 `safe_bypass == 0`，否则 V3b 的负向旁路校验无法通过。
3. 虚拟卡默认可写挂载。所有带卡测试以及 V3、V3b、V3c、V4、V5 到 V10 均须先把模板卡复制到临时路径再挂载，严禁直接读写覆写 `build/cards/` 基准模板卡。

虚拟卡制作工具要求：废除用 `embed_fen_card.py` 加 `exfat-inject` 制作空目录卡的做法。经 `/tmp/opencode` 实测，`exfat-inject` 注入空目录会把 `DataLength` 写成 32 字节导致 `fsck.exfat -n` 退出码 4 必败，且 `embed_fen_card.py` 不含修正代码并写死了 r17 六文件。改为将上游纯 Python `exfat_put_tree`（`refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/run_nofenestra_qemu.py` 第 101 到 214 行）移植到 `tools-src/exfat-inject/build_r31_card.py`，移植时必须修补其 0 字节文件条目缺陷（当 `len(val) == 0` 时置 `cluster = 0`、`flags = 0x01` 不分配簇，同时 `SAFE.FLAG` 可写入 `b"SAFE\n"`）。硬要求每张虚拟卡（含 V3、V3b、V3c、V5 到 V10）都通过 `fsck.exfat -v` 退出码 0 校验。

`smoke.py` 改造与实施计划 Task 5 保持一致：`PROBE_SITES` 原有 8 个位点，在 `smoke.py` 改造后统一加入 `0x401EC470`（`"chain-r31-handler"`）共 9 个位点（6 个链门禁加 3 个事件驱动位），并增加可选 `--card` 参数（见 15.4 节 Q4）。无卡（V1、V2）与带卡（V3、V3b、V3c、V4）使用同一版 `smoke.py` 跑通。

无卡（安全旁路）自动化项：

| 项 | 验证内容 | 通过标准 |
|---|---|---|
| V1 | 引导冒烟 | 208 项检查全过、零 panic、到达拍摄就绪 |
| V2 | 链上六级断点命中 | 使用改造后的同一版 `smoke.py`（`PROBE_SITES` 共 9 个位点，原 8 个位点加 `0x401EC470`），6 个链门禁位点在启动加菜单流里全部命中 |

V2 通过可直接证实风险 R2 的核心部分：r31 进入安全旁路时，文本链与主体检测入口不受影响。

带卡（激活与旁路负向）自动化项，使用同一版带可选 `--card` 参数的 `smoke.py`，均基于 `build_r31_card.py` 产出的模板卡临时副本执行：

| 项 | 验证内容 | 虚拟卡内容（挂载临时副本） | 通过标准 |
|---|---|---|---|
| V3 | 激活态引导冒烟与链上探针 | 空 `FENESTRA` 目录 | 满足 V1、V2（含 r31 文本处理器 `0x401EC470` 在内的 6 个链门禁位点须全部命中）；6 断点全命中后经有界轮询用 `g.read_bytes(0xA1171B090, 24)` 确认 `magic == 0x31464E5A`、`boot_phase == 2`、`safe_bypass == 0`、`enabled_mask == 0x3F` |
| V3b | 负向安全旁路校验 | 空 `FENESTRA` 目录加 `SAFE.FLAG` | 用 `g.read_bytes(0xA1171B090, 24)` 确认 `boot_phase == 3`、`magic == 0x31464E5A`、`safe_bypass == 1`、`enabled_mask == 0`，且文本链与主体检测入口断点仍命中 |
| V3c | 老卡兼容检查 | 保留 r17 旧 `STARTUP-Z8.0`、5 个 `.wlm` 与原有 `*.CFG`（无 `SAFE.FLAG`） | 确认 r31 正常激活（`safe_bypass == 0`、`enabled_mask == 0x3F`）并忽略旧插件文件 |
| V4 | 读卡证据 | 空 `FENESTRA` 目录 | 用 `tools/preadlog.so` 记录读卡区间，证明 r31 探测到 `FENESTRA` 目录并退出旁路 |

带卡交互项，严格按 `AGENTS.md` 执行：先更新 `docs/manual-verification.md` 并向用户提交按键步骤和预期画面，用户确认后由用户操作或经 web 控制端口代为操作（每次挂载均使用模板卡临时副本）。

| 项 | 验证内容 | 虚拟卡内容（挂载临时副本） | 通过标准 |
|---|---|---|---|
| V5 | 扩展菜单 | 空 `FENESTRA` 目录 | 设置菜单第 0 行显示 Z8 Extensions，七个子页（根、实况、胶片模拟、LUT、C64、S&Q、诊断）均可进入且无死机 |
| V6 | 主体检测勾选页（覆盖 R3） | 同上 | custom96 第 17 行与原厂行共存，标题是 spaf 自己的，勾选状态可刷新 |
| V7 | 快门音与读卡叠加（覆盖 R4） | 空 `FENESTRA` 目录加 `CUSTOM_SOUND` 目录与一份 WAV 文件 | Camera sounds 的 Type 行与 A 到 E 五项、自定义标签显示正常且不是 spaf 标题；`preadlog.so` 记录显示读取了 `CUSTOM_SOUND` 下的 WAV |
| V8 | 照片 LUT 页 | 空 `FENESTRA` 目录加一份 `.cube` 文件 | 照片菜单第 47 行进入 Page `0x5D6`，页标题是 LUT 页自己的 |
| V9 | 原生 S&Q 入口 | 空 `FENESTRA` 目录 | 视频菜单第 45 行进入 Page `0x551`，`g2` 第 94 项与 `g1` 第 39 项可见且能绑定 |
| V10 | N-RAW 画质标签 | 空 `FENESTRA` 目录 | 菜单中 Fine 与 Basic 标签显示正常（实际写盘记录值因 z8-qemu 无落盘录像文件，归入真机 D2） |

风险 R5（S&Q 与主体检测在录像时同时启用）因 z8-qemu 没有完整录像落盘通路，归入真机 D6。

### 13.4 设备验证

必须上真机的项：

| 项 | 原因与专项观察内容 |
|---|---|
| D1 | 变长包刷入（已经验证过一次，换底座后要重做） |
| D2 | r31 的实况照片、HDF、颗粒、S&Q（上游自己没在 r31 上验证过） |
| D3 | Live 录音时快门音（依赖真实音频时序）。专项观察三项：Live 开启但静音或刚唤醒（`wanted()==0`）加 CardWAV 自定义音；冷启动首张实况照片（观察 `m2_restore_for_audio()` 带来的同步读卡与快门延迟）；CardWAV Cxx 连拍后立刻切入实况再进快门音选单（确认无 `M2_BUSY` 锁死） |
| D4 | 主体识别五类模型（需要 IPU，qemu 没有模型） |
| D5 | 自定义快门音听感、卡上读写与硬件 DMA 时序（覆盖 R4 硬件并发）；包含 CardWAV Cxx 连拍后切入实况再进快门音选单切换音效，确认无 `M2_BUSY` 锁死 |
| D6 | S&Q 与主体检测同时启用 |
| D7 | 待机唤醒与设置保持 |

前置条件：电池满电，备齐回退包与原厂 `Z_8_0311.bin`。在真机验证启动前，必须先将 `docs/plan-device-stages.md` 同步到 `05.01.p1` 与 r31 底座并经用户确认，再按其分阶段规程执行，每阶段遇异常即停，不带病推进。

回退规则以 `docs/plan-device-stages.md` 为准，该规程优先刷回「同版本号、原厂长度」的升级包，其次才走降级回退。需要注意版本号高低对升级流程的影响：

1. 生成同版本 `05.01.p0`、原厂长度 `99,051,117` B 第一回退包的唯一验证路径：对 `build/base-r31/main.main` 副本调用 `stamp_identity(..., version="05.01.p0")` 并附 2 字节大端 `crc_hqx` 后，复用原厂 `Z_8_0311.bin` 解码表调用 `z8cardwav.stack.pack(stock_pkg, fb_eg, "eg2070_0501p0.bi")`（或在 `src/z8aio/envelope.py::repack_package` 新增显式标志 `allow_stock_length=True`）。产出包须经 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 独立验包，并跑通 `boot_smoke` 预冒烟。明确禁止使用 `nikon-fw-key-tool/repack_firmware.py`（无法改模块名且缺 `sig.json`）与 `z8cardwav.envelope.Package.replace_eg`（被 `CJK_EXT_2` 触发 `ValueError`）。
2. 从 `05.01.p1` 回到 `Z_8_AIO_0500p1.bin`（`05.00.p1`，变长包）或原厂 `Z_8_0311.bin`（`03.11`）都属于版本号降级，刷写前须按规程第 0 步第 2 条确认用户具备降级操作经验。
3. 拷到存储卡时按规程第 0 步第 5 条把文件名改为常规厂方命名（如 `Z_8_0501.bin`），防止升级程序忽略。

未经真机验证的功能不得写成已验证。

## 14. 回滚方案

实施在新的分支上做，`f2c4ef92` 是回退点。

| 层级 | 做法 |
|---|---|
| 代码 | `git checkout f2c4ef92`，或放弃分支 |
| 子模块 | 关卡一执行时在独立分支或 worktree 上把 `refs/fenestra-z8` 工作区切到 `ee81d180` 跑通复现，主仓 `f2c4ef92` 回退点的子模块提交指针保持在 `fe56c7e`；若关卡一失败，直接用 `git submodule update` 恢复 `fe56c7e` |
| 产物 | 05.00.p1 的包在 `build/aio/`，BASELINE.md 记录了哈希 `12290f9f…` |
| 设备 | 优先刷回经 `z8cardwav.stack.pack`（或带 `allow_stock_length=True` 的 `envelope.repack_package`）产出、通过 `decrypt_firmware.py::validate_firmware` 与 `boot_smoke` 的同版本原厂长度 `05.01.p0` 纯 r31 底座包定位问题（禁止使用 `repack_firmware.py` 与 `Package.replace_eg`）；彻底撤回时降级刷回已真机验证的 `Z_8_AIO_0500p1.bin`（`05.00.p1`）或原厂 `Z_8_0311.bin`，并按规程改名 |

`build/base-r17/` 目录在新方案里不覆盖（新目录是 `base-r17` 改为 `base-r31`），所以旧底座产物保留。

## 15. 未解决问题

### 15.1 r31 参照镜像的来源（已证实但有前提）

本次分析用的 r31 镜像是这样得到的：用上游 `nfp-builder/z8livefilmsim/nofenestra_overlay.zlib` 叠加到 stock MAIN 上，再盖 `04.16.p0` 的身份与 Build ID。得到的 MAIN 的 SHA-256 是 `34ab1a4d…`，EG 模块的 SHA-256 是 `c28f34ca…`，与上游 `nofenestra_overlay.json` 的声明值相同。

这条路径绕过了上游 Stage 0 到 Stage 4 的编译。所以它证明的是「上游发布的 overlay 与上游声明的哈希一致」，不能证明「本机能从源码构建出同样的结果」。

### 15.2 待验证事项

| 编号 | 事项 | 验证方法 |
|---|---|---|
| U1 | 本机能否逐字节复现 r31（含宿主机 `/mnt/c/Windows/Fonts/msyh.ttc` 字体版本核对） | 步骤 1 |
| U2 | r31 在真机上的稳定性 | 上游没有验证，用户已在 Q3 确认接受，由 D1 到 D7 承担验证 |
| U3 | `refs/z8-qemu-ycx81` 版本兼容性 | 已证实当前子模块 `d371ead7` 就是上游 `YCX81/z8-qemu` 的最新 `main` 节点，`--check-paths` 已通过，无需更新该子模块；端到端编译结果随 U1 验证 |
| U4 | `refs/expeed7-models` 与 r31 的关系 | r31 的 MAIN 里五个模型记录区与原厂相同，所以覆盖逻辑不变。没有别的关系 |
| U5 | BASELINE.md 里「z8-qemu 提交未推送」一句 | 实测已在 `origin/feature/experimental-grown-main` 上，文档过时，与本方案无关 |

### 15.3 留给实施者决定的事项

三轮独立评审修订后，原留待决定的两项均已定稿（32 个直通桩签名清单见实施计划 Task 3；GUI 帮助页 31 项结构与 `device_verified` 契约见第 9.6 节），无悬空设计决策。

### 15.4 用户确认结果（2026-12-13 已拍板）

| 编号 | 事项 | 不定会怎样 |
|---|---|---|
| Q1 | 新固件版本号是否用 `05.01.p1` | 影响身份六处、模块名与包名，冻结后改要重冻结 |
| Q2 | 工具与 GUI 版本号是否从 `1.0.0` 升到 `1.1.0` | 影响套件目录名、exe 名与 Release 标签 |
| Q3 | 是否接受 RA1（r31 未经上游真机验证，由本项目验证流程承担风险） | 不接受则改走方案 D，暂缓升级 |
| Q4 | 是否同意给 `smoke.py` 增加可选 `--card` 参数跑激活态冒烟 V3、V3b、V3c、V4 | 不改则自动化只测安全旁路，激活态全部靠交互项覆盖 |

## 16. 最终建议

建议实施，采用方案 A，先过关卡一。

实施前必须满足的条件：

1. 用户确认 15.4 节的 Q1 到 Q4（已于 2026-12-13 确认），并对三轮评审定稿后的方案与计划完成核对。
2. 关卡一通过：本机构建出的 r31 底座与上游哈希一致。

如果条件 2 不满足，建议暂缓，不要用非逐字节复现的底座往下做。
