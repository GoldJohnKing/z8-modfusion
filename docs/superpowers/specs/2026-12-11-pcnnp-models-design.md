# PCNNP 主体检测模型层设计（expeed7-models 主线整合）

日期：2026-12-11。状态：待用户批准。构建者检查已完成：事实自查全部通过；三个遗留问题（交付边界、p0 留存、探针口径）已由用户 2026-12-11 拍板，答案并入第 2、8、9、10、12 节。

> 2026-12-11 晚间现状：本文为时间点设计记录。实现已完成并冻结 04.06.p1；正式 z8-qemu 冒烟与执行探针已随全量测试通过（文中「暂缓/待补/不执行」的冒烟表述为当日早间状态）；对外发布与真机验证仍延后。文内个别实现细节（校验链条目数、登记总数 150 等）为设计时点值，以代码与 docs/analysis/pcnnp-r17.md 为准。

## 1 意图与动机

把 YCX81/expeed7-models 的五个 EXPEED 7 IPU 主体检测器优化权重整合进本项目的合成主线。固件内的五条 PCNNP 资源记录（700 人、740 动物、744 鸟、750 车辆、754 飞机）的 body 被上游优化权重等长覆盖；记录头、资源登记表、区间表与一切索引不动。整合后产物成为新的冻结版 04.06.p1。

动机：上游权重声明了低光、小目标与误报控制上的检测改进（数据摘录见 docs/analysis/pcnnp-r17.md，随实现补齐）；等长覆盖机制的可构建性与 QEMU 可引导性已由换权探针实测（第 6 节第 3 条）。本项目把它作为第五个自有功能层并入主线。

## 2 目标 / 非目标 / 反目标

目标：

1. 新模块 src/z8aio/pcnnp.py：模型常量表、写前校验、等长写入、登记与报告，全部独立重写。
2. compose() 写序新增 5d 步（Live 录音保护之后、身份终写之前），无条件执行五模型覆盖。
3. 重冻结为 04.06.p1：版本身份、输出文件名、release-manifest.json、测试冻结常量、BASELINE.md、Release tag 全套更新。
4. 新增 tests/test_pcnnp.py；更新 tests/test_compose.py 与 tests/test_release_tool.py 的冻结常量。
5. 文档补齐：BASELINE.md 第八子模块行与新冻结表、docs/analysis/pcnnp-r17.md、docs/release-assets.md 权利条目、README.md 功能表。

非目标：

1. 不做按模型子集选择：常量表结构天然支持子集，compose 固定全五。
2. 不整合 NeuPro-S QDATA、BIRDNP、FACENP、arm64 模型：其固件定位未经分析，不在本轮范围。
3. 本轮不跑 z8-qemu 冒烟与真机验证（用户 2026-12-11 指示暂缓；刷机前的正式冒烟门禁见第 12 节待办）。
4. 本轮不执行任何发布动作：不打 tag、不推送、不创建 GitHub Release、不组装对外套件。用户 2026-12-11 拍板「冻结为止」：发布说明文本备好待用，发布动作等正式冒烟与真机验证通过后另行执行。
5. 不改用户侧工具接口与流程：patch 生成与验证自动继承模型字节，用户流程零改动。

反目标（做到了也算失败）：

1. 移植或改写自任何第三方工具的代码。替换表常量（偏移、长度、哈希）作为功能数据采用；校验与写入逻辑独立实现。
2. 绕过 WriteSet 等长强制、前像断言、登记审计或对账纪律直接改镜像字节。
3. 在任何发布物或文档中遗漏 YCX81 署名、权重派生自厂方固件数据的事实、未上机验证状态三者之一。
4. 把模型权重或任何 Nikon 派生二进制提交进本仓库 git（权重只存在于子模块工作区）。

## 3 硬约束

1. 写序位置：模型步必须在 stamp_identity 之前。Build ID 公式哈希整镜像（0x9E060 处，清零取 SHA-256 前 4 字节 LE 或 0x01000000），其后任何字节改动都造成 Build ID 失配。
2. 等长替换：五段 body 区间逐字节等长覆盖，WriteSet 的等长强制与前像断言是唯一写入通道。
3. 输入钉版：refs/expeed7-models 钉在提交 a42d18480b2ddc098610d267b046e715d3601661（2026-12-11 已加入 .gitmodules，暂存未提交，随本层实现一起提交）。构建时断言子模块 HEAD 等于该值。
4. 写前校验（任一不符即构建失败，不产出半成品）：
   a. 子模块 HEAD 等于钉版提交；
   b. 模型文件存在，长度等于 body+0x40（64 字节 Z8M1 私有头加 body），整文件 SHA-256 等于表值；
   c. 当前镜像五处记录头：魔数为 PCNNP，+0x18/+0x20/+0x28 三个 LE32 长度字段逐项等于表值，记录头 SHA-256 等于表值（防基底被改）；
   d. Write 前像断言：当前 body 必须等于 stock body（PreimageError 兜底，防其它层先动过）。
5. 校验和零手工：EG 尾 CRC16、包体 CRC16、头部 SHA-1、Build ID 由既有 stamp_identity 与 envelope.repack 流程自动完成，模型层不做任何手工重算。
6. 0xEB29D0 的 CRC16 邻域守恒字（d2ffff17）不在任何写入区间。五段区间与其相距甚远，此条为显式排除声明。

## 4 输入与角色

| 输入 | 角色 |
|---|---|
| refs/expeed7-models @ a42d18480b2ddc098610d267b046e715d3601661 | 五个模型文件来源：optimized_models/ipu/PCNNP700.BIN、PCNNP740.BIN、PCNNP744_V3_CAL.BIN、PCNNP750_CAL.BIN、PCNNP754.BIN |
| build/inputs/stock_main.bi（SHA-256 2b43a31c…，BASELINE 钉值） | 记录头校验基准与前像基准（合成 MAIN 五区域已实测与其逐字节一致） |

## 5 方案选择（2026-12-11 用户拍板）

采纳方案二「主线烘焙」：模型层无条件进入 compose 主线，五模型全换，产出新冻结版 04.06.p1，单一产物，不引入选项机制。

- 方案一「变体管线」（否决）：compose 增加可选参数，产出与主线并行的第二条冻结线（04.06.m0）。主线不动、许可风险隔离、回退路径清晰，但引入项目第一个可选项，两条冻结线都要过门禁。
- 方案二「主线烘焙」（采纳）：实现最省，单一冻结产物。代价用户已知悉：p0 主线内容变更；发布物嵌入无许可授予的第三方派生权重（第 10 节）；需要原厂检测行为时回退到 p0（跨版本）。
- 方案三「后置转换工具」（弃）：独立脚本对已冻结产物二次替换。绕过单写者审计与冻结门禁，验证链变弱，与本项目「一切经 compose」的结构相抵触。

## 6 证据基础（2026-12-11 实测，全只读）

1. 五条 PCNNP 记录整段（含前后各 32 字节）、资源 ID 表（0x4B1E330）、区间表（0x4B1E258）在合成 MAIN（build/aio/main.main）对 stock_main.bi 零差异：现有全部层未写过模型区。
2. 记录头 SHA-256 两源一致：refs/z8-qemu-ycx81 分支 codex/e7-neural-research 的 research/e7/docs/resource-identities.json 与本仓 stock MAIN 实测重算同值。偏移体系：PCNNP 资源区间在 MAIN 文件偏移坐标系内（VA 减 0x40160000 即文件偏移）。
3. 换权探针实测：对合成 MAIN 应用五段等长覆盖（区间外零字节差异）后，用本项目 boot_smoke 跑 z8-qemu 引导冒烟，208 项检查全过、干净退出、无 panic，与 r17 冻结参照系同数。探针镜像 SHA-256 1ba352787dc06546867e427062ee9806f1001b134b5872f4a6047330ff5f83f2，存于 /tmp/opencode/pcnnp-verify/。
4. z8-qemu 无 IPU 设备模型（源码 grep 无命中）：冒烟只覆盖 A53 启动路径，不覆盖模型推理路径；运行时懒校验与检测效果只能真机排除（第 12 节）。
5. 全镜像 VA 引用扫描：u64 引用集中于资源登记表；离群命中约十处，取证为巧合（内嵌 PNG 数据、字符串表）或原厂未识别结构，其邻域均未被本项目层改动。等长原地替换不改变任何地址，指向该区域的引用保持有效。指令级引用（ADR/movk 材料化）未枚举，属方法局限，同样受等长替换的地址不变性保护。
6. 记录头无 body 校验字段；固件侧对这块数据的完整性约束是容器层 CRC 与 SHA-1，全部由既有管线自动重算。

## 7 架构

### 7.1 常量表（MODELS）

模块内单表五条。字段：key、label、file（相对子模块 optimized_models/ipu/）、offset（MAIN 文件偏移）、header（记录头长，亦为 body 相对记录起点的偏移）、body、total（记录整段长，含零填充尾）、header_sha256、file_sha256、body_sha256（换后 body 的冻结参考值）。完整哈希见附录 A。

| key | label | file | offset | header | body | total | body 区间（MAIN 偏移） |
|---|---|---|---|---|---|---|---|
| 700 | 人 People | PCNNP700.BIN | 0x1ED0000 | 0xF0 | 1300972 | 1301216 | 0x1ED00F0 至 0x200DADC |
| 740 | 动物 Animal | PCNNP740.BIN | 0x2090000 | 0xB0 | 1165636 | 1165824 | 0x20900B0 至 0x21AC9F4 |
| 744 | 鸟 Bird (V3_CAL) | PCNNP744_V3_CAL.BIN | 0x21B0000 | 0xB0 | 1543726 | 1543904 | 0x21B00B0 至 0x2328EDE |
| 750 | 车辆 Vehicle (CAL) | PCNNP750_CAL.BIN | 0x2330000 | 0xB0 | 1130110 | 1130288 | 0x23300B0 至 0x2443F2E |
| 754 | 飞机 Airplane | PCNNP754.BIN | 0x2450000 | 0xB0 | 1540550 | 1540736 | 0x24500B0 至 0x25C8276 |

区间性质：五段互不相交；不触及 710/720/760/770 四条不动用记录；total 减 header 减 body 的零填充尾（700 为 4 字节、740 为 12、744 为 2、750 为 2、754 为 10）不写入。模型文件的 64 字节 Z8M1 头不解析，只作 0x40 偏移跳过。

### 7.2 写入流程（compose 写序新增 5d 步）

1. 断言子模块 HEAD 等于钉版提交（git -C refs/expeed7-models rev-parse HEAD）。
2. 逐模型过第 3.4 节 b、c 两道校验。
3. 读当前镜像五处 body 作为 Write 前像（已实测等于 stock body）。
4. 生成五条 Write(offset+header, 前像, 新 body, "z8aio/pcnnp", tag)，等长落图。
5. _register(applied, "z8aio/pcnnp", w) 加 reconciler.note_applied(w) 登记（2026-12-11 实测零重叠，预计无需新增 rules/reconciliation.json 条目；若未来某层先改模型区，前像断言或记录头校验在构建期拦截）。
6. report.json 写入 pcnnp 段（7.4）。
7. 后续步骤不变：6 身份终写自动重算 Build ID，7 重封自动收 EG CRC、包体 CRC、头部 SHA-1。

模块入口的函数形状（derive/apply 还是单一 apply）与 liveguard.py、nraw.py 的既有模式对齐，由实现者定。

### 7.3 独立实现声明

本层校验与写入逻辑全部在本仓库独立实现，不复用任何第三方工具代码；替换表常量（偏移、长度、哈希）作为功能数据采用。实现要点：写入走 WriteSet 等长 Write 加前像断言；登记进 _register 与 note_applied 的 6b 构建期对账；EG CRC 由 envelope.repack 统一管辖（本层零手工重算）；模型文件取自 refs/expeed7-models 子模块钉版；写前校验为模型文件三道加记录头两道加子模块 HEAD 钉版；报告并入 report.json 的 pcnnp 段。

### 7.4 report.json 的 pcnnp 段

字段语义固定，JSON 形状可微调：

- source：https://github.com/YCX81/expeed7-models
- pinned_commit：a42d18480b2ddc098610d267b046e715d3601661
- models：数组，每项含 key、label、file、record_offset、body_offset、body_bytes、body_sha256、diff_bytes
- applied：true

### 7.5 身份与版本

identity.DEFAULT_VERSION 改为 04.06.p1；module_name 派生 eg2070_0406p1.bi；compose 输出文件名 Z_8_AIO_0406p1.bin；Release tag v04.06.p1。Build ID 随内容自动变化，不手工指定。

## 8 测试

新增 tests/test_pcnnp.py：

1. 表完整性：哈希格式合法、五段区间互不相交、区间落在 MAIN 长度内、key 唯一、total 减 header 减 body 的填充尾非负。
2. 校验逻辑（合成 fixture，不依赖真实输入）：构造小型伪镜像与伪模型文件，逐一断言错文件长度、错文件哈希、错魔数、错长度字段、错记录头哈希各报对应错误。
3. 真实输入（slow，缺输入即失败不跳过，沿用金样测试惯例）：子模块文件哈希全过；对 build/inputs/stock_main.bi 五处记录头校验全过；apply 后断言五处记录头字节不变、body SHA-256 等于表值、镜像长度不变。
4. 钉版断言：子模块 HEAD 不符时报错（可用临时改 HEAD 的方式做阴性对照，或以常量比对逻辑的单元测试代替）。

更新：

- tests/test_compose.py：冻结常量更新为 p1 产物哈希；owner 集合、重放顺序、登记总数（现为 150）等硬编码断言随新层同步更新，由测试失败自然暴露；双跑一致性门禁保持。
- tests/test_release_tool.py：FROZEN_ 常量更新。
- tests/test_smoke.py：本轮不执行（用户指示暂缓），不改其断言。

## 9 文档与重冻结清单

文档：

1. BASELINE.md：子模块表新增第八行（URL https://github.com/YCX81/expeed7-models.git、钉版提交 a42d18480b2ddc098610d267b046e715d3601661、备注：权重无许可授予、派生自厂方固件数据、权重字节随 p1 补丁携带，分发约束见第 10 节）；合成产物冻结表更新为 04.06.p1 三行（MAIN、升级包、Build ID），并保留 p0 行作回退锚点记录。
2. docs/analysis/pcnnp-r17.md（新建，命名沿用 r17 谱系）：两源交叉的定位依据、区间表、第 6 节证据基础的完整记录（含换权探针冒烟 208/208）、独立实现声明、上游性能声明摘录与未上机验证声明。
3. docs/release-assets.md：YCX81 权利条目（来源、提交、五个文件哈希、无许可状态、再分发约束）。
4. README.md：功能表加一行（主体识别模型优化，作者 YCX81）；当前版本信息表更新为 04.06.p1 与新哈希；「验证状态」行改写为保守口径（整包未过正式冒烟与真机验证），沿用 p0 的「均已完成并通过」表述属于事实错误。

冻结件清单（重冻结时逐项更新）：

- src/z8aio/identity.py 的 DEFAULT_VERSION；
- src/z8aio/compose.py 输出文件名硬编码；
- release-manifest.json 全部哈希与版本身份；
- scripts/build_release_patch.py 版本常量；
- tests/test_release_tool.py 的 FROZEN_ 常量；
- docs/analysis/ 冻结记录（freeze 文档新段或独立文档，由实现者按既有格式定）；
- 发布说明文本（备好待用）。Release tag v04.06.p1 的打 tag 与 GitHub Release 不在本轮执行，见非目标 4 与第 12 节。

重冻结流程：第一步，把 build/aio/ 全目录备份到 compose 不会清理的位置（目录内有未入 git 的手写文档与真机物料，compose 会整目录删除重建）。第二步，跑 compose 得到 p1 产物，记录三组哈希。第三步，回填上述清单。第四步，全量跑测试确认双跑一致。p0 与 p1 的对外发布统一延后（用户 2026-12-11 拍板）：p0 留在 git 历史与备份中，回退可得性与发布顺序随发布决策一并解决。

## 10 许可与发布决策记录

用户 2026-12-11 拍板主线烘焙时已知悉并接受：04.06.p1 的发布物将包含 YCX81 的模型权重。该权重无任何许可授予（上游仓库无 LICENSE，权重不在其 measurement 代码的 AGPL-3.0 声明范围内），且派生自 Nikon 固件数据。

约束与义务：

1. release-assets.md 的 YCX81 条目与分发风险声明是发布 p1 的强制前置项。
2. 所有对外文档（README、发布说明、用户指南）必须声明检测效果未上机验证，并且不引用换权探针的 208/208 冒烟结果作佐证（用户 2026-12-11 拍板：探针结果仅记录于 docs/analysis/pcnnp-r17.md）。
3. p0 仍是已真机验证的版本；需要原厂检测行为的用户回退到 p0。p0 与 p1 的对外发布统一延后（用户 2026-12-11 拍板），回退的可得性随发布决策一并解决。
4. 后续如 YCX81 作出明确许可声明（授予或禁止再分发），以新声明为准更新本节。

## 11 留给实现者的

1. pcnnp.py 的函数签名与内部结构（对齐 liveguard.py 或 nraw.py 的模式）。
2. report.json pcnnp 段的确切 JSON 形状。
3. 测试 fixture 的构造方式与阴性对照的取舍。
4. 文档行文与 freeze 记录的组织方式（新文档或既有文档加节）。
5. 子模块 HEAD 断言的实现方式（git 调用或等价手段）。

## 12 风险与后续待办

1. 检测效果未上机：权重与机身阈值（鸟 800、Auto 950 等）的配合只有离线测量依据，CAL 版本从未上过相机（上游 README 原文）。04.06.p1 冻结后须按 docs/plan-device-stages.md 分阶段真机验证，含针对 CAL 取舍的场景（空场景误报、日常与远距小鸟召回）。
2. 正式冒烟门禁待补：按 AGENTS.md，请求用户刷真机前必须对 p1 正式产物跑通 z8-qemu 冒烟（本轮用户指示暂缓；换权探针已过 208/208，记录在案，不替代正式门禁）。
3. 发布待办：打 tag、套件组装、GitHub Release 等发布动作统一延后至正式冒烟与真机验证通过后执行；p0 与 p1 的发布顺序随该决策一并确定（用户 2026-12-11 拍板「冻结为止」与「统一延后」）。
4. 上游换版流程：expeed7-models 无 tag 无 Release，上游活跃（2026-12-10 刚合并校准修订）。换新版时手动更新 MODELS 表（file_sha256、body_sha256、必要时长度与 header_sha256）与钉版提交，重走重冻结。
5. 归因边界：五模型同时更换后问题定位困难。真机验证建议按主体分场景测试，必要时可用 p0 与单模型实验包对比（单模型包超出本设计范围，需要时另立设计）。
6. 字段语义备注：+0x28 的语义在 z8-qemu-ycx81 清单代码中被解释为 auxiliary_offset，本设计按记录总长校验。对这五条记录数值无分歧（auxiliary 为零，总长恰覆盖整段）；未来扩展到 720/760 等带 auxiliary 数据的记录前必须先厘清语义。

## 附录 A 完整哈希表

记录头 SHA-256（header_sha256，计算范围即记录头本身）：

- 700：448b99b1d227bad73e07b46685d3df30282aec9a1c189587de15c78dbb9ada1b
- 740：389c45dbc25b2bb129dbf40afde74b7a39916e9883daed6f0a54a892aeee89f2
- 744：5f380e8579fa7c36bf962ad3c6ab1666aaaea5a7dd4f3f935e14754a8607eb07
- 750：2ca1da3d55754cb28b5834d352f336b0a3ab28fe1023d43263d8fbb6be39b4e6
- 754：d22684025b36eb43626b2cce08b8cb07e34c19cafb792575d5a398fd4b4dcfae

模型文件 SHA-256（file_sha256，含 64 字节 Z8M1 头）：

- 700：f5b0800857bbe9aacd9e4ae0ff8da704c2f79c941d11779a7a06bc94450df556
- 740：7601c2aa6877a81c729c79a21ca12973ab5905f1f440818b9fd9cb29e3d15d1b
- 744：8b1d904215e7e967e6b18e6097d199f826082a3f5f0309a88f6617147f927205
- 750：a5f1bb540d83d3dc44338e595feca75d4634e9330ff0986d0fc70d9d7f150d0c
- 754：ebfdf5c2a568799c7ecc74f3bfd0fadc8c0f325c96d1368c0e90c8034b332682

换后 body SHA-256（body_sha256，跳过 Z8M1 头后的冻结参考值）：

- 700：719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061
- 740：89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286
- 744：d829bd0ddc0ce7e0e60a9a5ef7d0488ffc7754e2efddfbf2b131a4109bd7c2a1
- 750：aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e
- 754：cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f

换后相对 stock body 的差异字节数（diff_bytes，报告用参考值）：700 为 790811，740 为 768759，744 为 1140394，750 为 757023，754 为 1036807，合计 4493794。
