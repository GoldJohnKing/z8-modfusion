# 测试系统完整性与质量审计（G 组）

目标提交 SHA：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（基准 `0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`）
审计时间：2026-12-15
审计组：G 组（测试系统完整性与质量审计，软件测试工程师角色）
审计范围：`tests/` 全部 31 个文件（项目环境下的 `pytest --collect-only` 收集 496 个用例，带 PySide6 时 678 个，约 2 万行）、它们覆盖的 `src/z8aio/` 与 `src/z8aio_gui/`、`scripts/` 里的发布脚本，以及 `rules/reconciliation.json`。QEMU 交互冒烟只引用主审计组的日志，本组不重跑。

## 1. 结论摘要

本组在源码副本上做了 53 个变异，每个变异都跑除 QEMU 以外的 672 个用例（G-C06 在导入阶段就被拦下，432 个用例未能收集）。结果是 37 个检出、16 个未检出。未检出的 16 个里，3 个是等价变异（G-B02、G-B04、G-C05），3 个是被其它校验遮蔽的冗余校验（G-D01、G-D02、G-D07），其余 10 个是真实的覆盖缺口。

- 716 个「变异到用例」的检出对里，526 个是被测代码在夹具阶段自己抛错（合成器调用失败），124 个是测试自己的断言失败。合成器的构建期自检很有效，但很多文件「检出」变异只是因为它们调用了 `compose()`。
- 固件补丁里最薄弱的是 cwburst：三段跳板没有任何执行用例，两个语义变异（G-A13 条件反转、G-A14 不置 x8）都没有检出。链跳板对 x19 到 x23 的恢复没有用例核对，对调两组 `ldp` 偏移的变异 G-X03 没有检出，本组补充实验证明这时 x19 到 x22 在进入 fenestra 处理器时已经被调换。
- 合成器的输出在仓库里没有一个期望哈希。`test_compose_deterministic` 只证明两次合成相同和长度不变，冻结哈希只用在「补丁应用到原厂包」这条路径上。合成结果与已发布补丁之间的等价关系靠一个没有任何测试的脚本 `scripts/build_release_patch.py` 维持。
- 模型层最稳：7 个变异里 6 个被检出，表里的错值都在合成期或发布工具里被自检拦下。漏掉的是枚举顺序这个等价变异。
- 发布工具的冻结常量设计有效，但身份读校验（Build ID、尾横幅）和 `models.main.sha256` 校验没有用例让它们成为唯一防线，步骤进度的时序和补丁生成脚本也没有用例。
- GUI 里选择字典转发、WAV 采样率、配套工具期望哈希都有独立用例。配套工具同步后的哈希复核去掉后没有用例发现。
- 冒烟工具的两个变异都没有检出，原因是用例的期望值直接取自被测模块。本组没有跑 QEMU 用例，它们能否检出属于未验证。

问题条目共 15 条：P2 3 条，P3 11 条，P4 1 条，没有 P0 和 P1。

## 2. 审计方法

### 2.1 镜像工作区

源码用 `Path(__file__).resolve().parents[2]` 推出仓库根目录，所以只把 `src/` 复制到别处再设 `PYTHONPATH` 是不够的：副本会去自己的目录下找 `tools/`、`refs/`、`build/inputs`，找不到就报错。`tests/test_gui_app.py`、`tests/test_gui_shutter_sound.py`、`tests/test_gui_shutter_audio.py` 在导入时执行 `sys.path.insert(0, REPO_ROOT / "src")`，会把真实 `src/` 放到搜索路径最前面，`PYTHONPATH` 压不过它。`scripts/build_release_patch.py` 等脚本也把 `ROOT / "src"` 插到搜索路径最前面。

本组的做法是建一份镜像工作区 `build/audit-mutants/work/<名字>/`：

- `src/`、`tests/`、`scripts/` 是真实副本，变异只改副本里的 `src/`。
- 其余顶层条目（`tools`、`refs`、`z8-qemu`、`nikon-fw-key-tool`、`release-manifest.json`、`model-combinations.json`、`pyproject.toml` 等）是指向真实工作区的符号链接。
- `build/` 是真实目录，里面的条目逐个链接到真实 `build/` 的子目录，不含 `audit-*` 目录。
- 测试进程的工作目录是镜像根目录，所以 `Path("rules/reconciliation.json")` 这类相对路径也落在镜像里。

镜像由 `build/audit-mutants/mirror.py` 生成，变异定义在 `build/audit-mutants/mutants_g.py`，驱动脚本是 `build/audit-mutants/mutrun.py`。被跟踪文件一个都没有改动，实验结束后 `git status` 里只有本报告和证据文件。

### 2.2 导入位置的核对

每个 pytest 进程加载插件 `build/audit-mutants/hook/gcheck.py`，它在会话结束时把 `z8aio.__file__` 以及 `z8aio.compose`、`z8aio.release`、`z8aio_gui.controller` 等模块的实际路径写进 `logs/<镜像>/all/<作业>.origin`。驱动脚本逐个作业核对 origin 文件里有镜像路径，不含的记进 `bad_origin`。53 个变异体的全部作业 `bad_origin` 最终都为空（进程崩溃的作业重跑后），可以确认测试导入的是变异副本。

### 2.3 基线

变异是否被检出，以同一镜像环境下的未变异基线为准。基线在镜像 `work/base` 上跑了三轮，第一轮分两次：

| 轮次 | 范围 | 结果 | 用时（10 到 16 个并行作业） |
| --- | --- | --- | --- |
| 第一轮 | 非慢速 616 个用例 | 全部通过 | 142.8 秒 |
| 第一轮 | 慢速且不含 QEMU 的 56 个用例 | 全部通过 | 118.2 秒 |
| 第二轮 | 上面两项一起跑，机器满载 | 672 个全部通过 | 128.9 秒 |
| 第三轮 | 同上，改用镜像根目录做工作目录 | 672 个全部通过 | 123.1 秒 |

用例总数：`pytest --collect-only` 不带 PySide6 时收集 496 个，带 PySide6 时 GUI 文件收集 327 个，合计 678 个。其中非慢速 616 个（含 GUI 326 个通过、1 个只在 Windows 运行的跳过），慢速 62 个。慢速用例里 6 个在 `tests/test_smoke.py`，要启动 QEMU，本组不跑（见 2.5）。主审计组在真实工作区的结果（非慢速 359、慢速 62、GUI 326 通过）与基线一致。

基线第三轮是在两个变异体驱动同时运行的负载下跑的，GUI 的时间相关断言没有出现失败。

### 2.4 变异实验

每个变异体的步骤：

1. 新建镜像，对副本做精确文本替换。`mutrun.py` 要求旧文本恰好出现指定的次数，出现次数不对就中止，不做模糊替换。
2. 对改过的 Python 文件做 `py_compile`，语法错误直接中止。
3. 把变异相对真实源码的差异写到 `patches/<编号>.diff`。
4. 以 10 个并行作业跑完 672 个用例（两个变异体驱动同时运行，合计约 20 个 pytest 进程），逐用例记录状态和失败信息（`results/m-<编号>.all.json`，日志在 `logs/m-<编号>/all/`）。
5. 与基线逐用例比较：基线通过、变异下失败或出错的用例记为检出用例（`results/m-<编号>.compare.json`）。

检出用例的失败形态分两类，报告里分开写：

- 自检抛错：合成器或发布工具自己的校验抛出异常，用例在夹具阶段就失败（例如 `composed` 夹具调用 `compose()` 时抛 `RuntimeError`）。这类检出说明被测代码的构建期自检有效，但不能说明测试本身有独立的判断。
- 断言失败：用例自己的断言不成立。这类检出说明测试有独立于实现的期望值。

### 2.5 本组不运行的测试

`tests/test_smoke.py` 的 6 个慢速用例要启动 QEMU，其中 `test_v5_extensions_menu_walk` 会做界面按键。按任务约束本组没有运行它们，也没有用它们做变异检出。涉及 `src/z8aio/smoke.py` 的两个变异（G-F01、G-F02）只跑了其余 672 个用例，QEMU 用例能否检出它们属于未验证事项。

### 2.6 实验期间的环境异常

两个驱动并行运行时机器负载在 18 到 24 之间（20 个线程）。这段时间里出现了两类与本组变异无关的失败：

- 5 个 pytest 进程段错误（退出码 139，内核日志 `pytest: potentially unexpected fatal signal 11` 共 5 条）。其中 3 次发生在 `test_compose_audit_single_writer_and_coverage` 建逐字节字典时，崩溃点的栈顶都是 `Garbage-collecting`；另 2 次发生在调用 `compose()` 的夹具里。
- 14 个变异体的 20 个作业里出现了确定性校验失败：原厂包解析报 `Package body CRC mismatch` 或 `Package SHA1 mismatch`、`input.stock.structure`、`input.stock_main.sha256`，合成两次结果不逐字节相同，独立解封报 CRC 不符，套件组装报 `models.build_id`，`test_spaf_recompose_matches_upstream` 的哈希不相等，以及一次 `'bytes' object has no attribute 'offset'`。这些检查的输入都是固定文件，结果本应确定。

处置：这 25 个作业在机器空闲时全部重跑，全部通过。重跑结果覆盖了原结果，矩阵里不含这些失败。判定为环境异常的依据是失败与变异内容无关、同一作业重跑即通过。

排查：单独重跑原厂包解析 66 次和 `transform()` 120 次、全核负载下重复计算 SHA-256 和大整数异或，都没有复现。原因没有查明，可能与并行负载下的内存压力有关。本组所有结论都建立在重跑之后的结果上；主审计组和其它组若在满载时得到过哈希或 CRC 不符的结果，建议在空闲时复核。

## 3. 逐文件评估

### 3.1 总表

「对象」一栏写测试断言盯的是什么：行为指最终用户能观察到的结果（固件字节、升级包、界面流程、输出文件），细节指函数返回值、内部结构或文案。「自检」指被测代码在构建期自己抛错。

| 文件（行数，用例数） | 验证什么 | 对象 | Mock 与假数据 | 机器与路径依赖 | 稳定性 | 建议 |
| --- | --- | --- | --- | --- | --- | --- |
| test_audit.py（140，7） | 交叉分析引擎：占用图、成对冲突、指针普查、空闲窗口，加一份真实对账报告 | 细节（审计引擎） | 合成写入集，无 Mock | 慢速用例读真实底座与收取缓存 | 稳定 | 保留 |
| test_base.py（138，8） | 底座常量等于 r32 固定哈希；预检缺工具链或字体时立即失败；缓存命中时不调工具链 | 行为加细节 | 假工具链文件、`fake-main-bytes` 加改写过的哈希常量，`env.run_tool` 被替换 | 真实构建要两套 clang 和 `/mnt/c/Windows/Fonts/msyh.ttc` | 稳定 | 保留；`test_base_reproduces_r32` 在缓存存在时只核对缓存哈希，建议改名或在干净目录下运行 |
| test_cardwav_harvest.py（81，5） | 上游 card-wav 构建的收取结果：包长、10 个钩位、BSS 加 8192、追加区布局、上游自检 | 行为（结构常量） | 无 | 依赖 `build/cardwav-ref` 缓存和 LLVM 19 | 稳定 | 保留，补一条显式断言 |
| test_chain.py（326，11） | 三方链：链首、两级落空重编码、card-wav id 迁移只改 imm12、跳板反汇编、两条 unicorn 执行用例 | 行为（机器指令） | 合成指令字，真实数据管线 | 需要真实原厂包与底座 | 稳定 | 保留，公共助手外移 |
| test_compose.py（1065，27） | 合成器全流程：双跑一致、长度、差异分解、单写者、对账覆盖、id 残留、身份位点、独立解封、封包回读、拷贝终点、RAM 别名、对账裁决单元测试 | 行为（最终字节） | 对账裁决用合成写入集；其余真实数据 | 需要原厂包、底座、`nikon-fw-key-tool`；`rules/reconciliation.json` 按当前目录找 | 基本稳定；单写者用例峰值内存 3.6 GB，本组实验中它所在的进程两次段错误（见 2.6） | 保留并重构 |
| test_cwburst.py（140，8） | 连拍修复：前像漂移即失败、五处补丁与三段跳板往返、字段偏移、掩码常量 | 细节为主 | 全部是合成镜像；没有执行跳板 | 无 | 稳定 | 保留并加强 |
| test_extbank.py（120，5） | carrier 重定向恰好剔除 4 条、上游字节漂移即失败、保存桩作废、终检 | 行为加细节 | 真实收取的 spaf 补丁，合成层 | 需要收取缓存 | 稳定 | 保留 |
| test_fixtures.py（45，3） | 原厂包存在且哈希相符；工具环境含两套 LLVM 目录；解密幂等 | 环境前提 | 无 | 依赖用户自备固件和本机工具链 | 稳定 | 保留 |
| test_gui_app.py（5943，161） | 主题与控件绘制、帮助窗口文案、生成流程、生成期间关闭的竞态、配套工具同步、页面切换与高度 | 行为为主，约三分之一是绘制与文案细节 | 假数据目录（假清单、假补丁、假模型、假字体、假许可），`run_build` 几乎全部被替换，真实线程与定时器 | 无 | 三轮基线稳定；两条用例有 500 毫秒上限 | 拆分 |
| test_gui_companion_tools.py（485，11） | 配套工具注册表与真实文件的大小和 SHA-256 相符；缓存目录解析；同步、覆盖、只读目标、重解析点、错误包装 | 行为 | 真实临时文件；平台分支用环境变量替换 | 无 | 稳定 | 保留 |
| test_gui_controller.py（934，39） | 输入校验、输出目录检查与清理、FENESTRA 目录、生成结果与失败原因、选择字典转发；一条真实端到端 | 行为 | `run_build` 被替换；慢速用例用真实输入并对冻结包哈希 | 依赖 `build/aio/Z_8_AIO_0501p1.patch` 与原厂包 | 稳定 | 保留 |
| test_gui_data.py（1456，69） | 数据目录打包、资源定位、Nuitka 暂存白名单、许可清单、文档与构建脚本的文字 | 行为加文案细节 | 合成仓库树（假字体、假模型、假补丁） | 无 | 稳定 | 保留，文档文字用例外移 |
| test_gui_shutter_audio.py（642，26） | 音频解码、重采样、淡入淡出、归一化、WAV 结构、文件名规则、原子写出、取消 | 行为（输出文件字节） | 无；测试自己写 WAV 和 RIFF 解析 | 部分用例依赖系统 FFmpeg，没有时跳过；1 个用例只在 Windows 运行 | 稳定 | 保留 |
| test_gui_shutter_sound.py（1192，21） | 剪辑窗口：波形选择、拖动、滚轮缩放、异步加载、取消、预览后端、导出弹窗 | 行为 | 预览后端与文件对话框被替换；采样率期望值取自被测模块 | 无 | 稳定 | 保留，常量改字面量 |
| test_identity.py（163，10） | Build ID 公式对真实底座成立；五套版本编码；盖章覆盖上游残留；幂等；只改允许的位点 | 行为 | 真实底座加真实 spaf 补丁 | 需要底座 | 稳定 | 保留 |
| test_liveguard.py（681，23） | 跳板结构逐条反汇编；补丁前后差分执行（最坏情况的被调方桩）；命中与落空路径；首次请求导入路径 | 行为（机器指令） | 真实合成镜像；fenestra 两个函数用桩替换 | 需要完整流水线 | 稳定 | 保留，可作模板 |
| test_menus.py（279，7） | 两个菜单位点等于原厂；资产区间不交叠；32 个直通桩的计数与签名；两条 unicorn 执行用例 | 行为加细节 | 复用 `test_chain._build_pipeline` | 需要完整流水线 | 稳定 | 保留，公共助手外移 |
| test_models.py（205，5） | 类别表、真实模型文件哈希、组合键与 1920 项枚举、QData 拒绝分支、真实原厂推导 | 行为加细节 | 合成类别表；真实模型文件 | 需要原厂包与模型子模块 | 稳定 | 保留 |
| test_nfp_parity.py（72，4） | NFP 层收取：参考包哈希、已知位点、配方归属、与底座等价 | 行为（结构常量） | 无 | 依赖 `build/nfp-ref` 缓存 | 稳定 | 保留 |
| test_nraw.py（103，2） | 钩字指向跳板、跳板等于底座处理器拷贝；执行级映射等于 `{0:0,1:1,2:1,3:0}` | 行为（机器指令） | 真实合成镜像；期望映射是测试里的字面量 | 需要完整流水线 | 稳定 | 保留，标 slow |
| test_pcnnp.py（582，29） | 模型表的格式完整性；合成模型下全部拒绝分支；Write 生成与报告；合成镜像里 body 等于模型文件；默认选择的差异字节数 | 行为加细节 | 合成 PCNNP 记录与 Z8M1 头；真实模型文件 | 需要原厂包与模型子模块 | 稳定 | 保留 |
| test_ramalias.py（103，4） | RAM 别名映射往返、普查列出窗口内写入与交叉引用、放置守卫 | 细节 | 合成写入集 | 无 | 稳定 | 保留 |
| test_release_tool.py（2295，94） | 清单拒绝矩阵、补丁格式与流式应用、真实补丁对冻结 MAIN、金样构建与校验、失败路径、命令行、套件组装、文档哈希、原子写、1920 组合表 | 行为（升级包与校验报告） | 大量错误注入；冻结常量写在测试里，不取自清单 | 依赖 `build/aio/Z_8_AIO_0501p1.patch`（开发机产物）与原厂包 | 稳定；实验期间的环境异常见 2.6 | 保留，补丁依赖要说明 |
| test_relocate.py（323，6） | 分支重编码、合成单元换窗的精确期望、绝对引用分类、真实换窗静态完整性、执行等价、逐字结构等价 | 行为加细节 | 合成单元；真实 spaf 层 | 需要底座与收取缓存 | 稳定 | 保留 |
| test_rules.py（134，14） | 对账规则引擎的拒绝分支；真实对账表能加载且含关键条目 | 细节 | 合成条目 | `rules/reconciliation.json` 按当前目录找 | 稳定 | 保留，路径改绝对 |
| test_smoke.py（1358，28） | 22 个冒烟工具自身的用例（卡校验、exFAT 构建、进程组停止、503 重试）；6 个 QEMU 用例 | 工具加行为 | 大量假 QEMU 对象与假结果文件 | QEMU 用例依赖 `build/cards` 模板卡（仓库外的符号链接）和 z8-qemu | 本组未跑 QEMU 用例 | 拆分并加强 |
| test_spaf_defaults.py（541，5） | 三处前像与零区校验；跳板逐条反汇编；unicorn 六个场景乘三入口并核对寄存器；合成镜像上跑完整 AF 门控 | 行为（机器指令） | 单元部分用合成三镜像；集成部分真实 | 需要完整流水线 | 稳定 | 保留 |
| test_spaf_harvest.py（75，4） | spaf 层计数、单元放置、身份位点子集、重组结果等于上游 | 行为（结构常量） | 无 | 依赖收取缓存 | 稳定 | 保留 |
| test_stringids.py（281，33） | 触点枚举集合、固定串区间、模块页布局、新 id 的 15 条拒绝分支 | 细节 | 合成字节 | 两个慢速用例读真实收取结果 | 稳定 | 保留 |
| test_windows.py（37，4） | 空闲窗口搜索的上界、越界、默认值 | 细节 | 合成数据 | 无 | 稳定 | 并入 test_audit.py |
| test_writeset.py（65，5） | 图像差分、区间交集、前像不符即失败、`sites` 排序 | 细节 | 合成数据 | 无 | 稳定 | 保留，两条用例测的是无人调用的代码 |

### 3.2 建议删除或合并的测试

下面每一项写明原测试的价值、原本覆盖什么、由谁继续覆盖、删除后为什么不会引入回归。

1. `tests/test_cwburst.py::test_kind_gate_semantics`，建议合并进 `test_mask_matches_native_dispatch`。
   - 价值低的原因：它在 Python 里按掩码重新写了一遍跳板的逻辑，再和 `CXX_KINDS` 比较，从头到尾不执行跳板的任何一条指令。跳板编码错了它照样通过。
   - 原本覆盖什么：`CXX_KIND_MASK` 与 `CXX_KINDS` 两个常量互相一致。
   - 谁继续覆盖：`test_mask_matches_native_dispatch` 已经逐个 kind 核对掩码位。
   - 为什么没有回归：两个用例断言的是同一个常量关系，变异 G-A02 两边都能检出（见第 4 节）。腾出的位置用来补一条在合成镜像上执行跳板的用例（见第 6 节）。

2. `tests/test_cwburst.py::test_shim_disasm_roundtrip`，建议改写。
   - 价值低的原因：文档字符串写「篡改一条指令即失败」，用例体只有两句长度断言（44 字节和 56 字节），没有篡改任何东西。
   - 原本覆盖什么：`_kind_gate_shim` 和 `_seq_end_shim` 各返回一条固定长度的字节串。
   - 谁继续覆盖：`test_derive_apply_assert_roundtrip` 调用 `derive_cwburst`，内部已经生成这两段跳板。
   - 为什么没有回归：长度是代码里的 `assert len(words) == 11` 和 `== 14` 保证的，删掉这两句断言不丢信息。改写成真正的篡改用例（替换一条指令常量后 `derive` 必须抛 `RuntimeError`）才有价值。

3. `tests/test_release_tool.py::test_real_patch_applies_to_frozen_main`，建议删除，长度断言挪进夹具。
   - 价值低的原因：它的两句断言（`FROZEN_MAIN_SHA`、`FROZEN_MAIN_SIZE`）里前一句已经写在 `derived_main` 夹具体内，夹具每轮都执行。
   - 原本覆盖什么：真实补丁应用到原厂 MAIN 并叠加默认模型后得到冻结 MAIN。
   - 谁继续覆盖：`test_golden_package_matches_frozen` 和 `test_repack_package_reuses_parsed_package` 都消费同一个 `derived_main`，夹具的断言先于它们执行。
   - 为什么没有回归：把 `len(derived_main) == FROZEN_MAIN_SIZE` 写进夹具后，覆盖集合完全不变，少跑一个空用例。

4. `tests/test_windows.py` 整个文件，建议并入 `tests/test_audit.py`。
   - 价值低的原因：37 行 4 个用例，只测 `free_windows` 一个函数的边界，而 `test_audit.py` 已经有 `test_free_windows_avoids_occupancy_and_meets_range`。
   - 原本覆盖什么：上界等于原厂 MAIN 长度、越过镜像末尾报错、窗口返回、默认上界。
   - 谁继续覆盖：四个用例原样搬过去，一个不少。
   - 为什么没有回归：只是换文件，断言不动。

5. `tests/test_writeset.py::test_apply_roundtrip_restores_original` 和 `::test_apply_raises_preimage_error_with_site_on_mismatch`，建议连同 `WriteSet.apply` 一起处理。
   - 价值低的原因：`src/` 和 `scripts/` 里没有任何代码调用 `WriteSet.apply`（本组用 `grep "\.apply("` 核对，零命中）。这两条用例测的是生产路径走不到的函数。
   - 原本覆盖什么：`WriteSet.apply` 的前像校验。
   - 谁继续覆盖：合成器不经过 `apply`，它用 `_Reconciler.decide` 做前像裁决，对应测试是 `test_compose.py::test_reconciler_decide_r4_identity_probes_abc` 等用例和 `test_pcnnp.py::test_decide_flags_body_drift`。
   - 为什么没有回归：要么删掉这段死代码和两条用例，要么在 `writeset.py` 注明它只供测试使用。保留现状会让人误以为前像防线在 `apply` 里。

6. 五个文件里各有一份模块级 `composed` 夹具（`test_compose.py`、`test_liveguard.py`、`test_nraw.py`、`test_pcnnp.py`、`test_spaf_defaults.py`），`test_smoke.py` 还有一份 `composed_main`，建议合并成一个会话级夹具。
   - 价值低的原因：六份夹具做的是同一件事（`compose(out_dir=tmp)`），每份 17 到 42 秒，内存峰值各 2 GB。
   - 原本覆盖什么：只是取合成结果，没有断言。
   - 谁继续覆盖：会话级夹具返回同一个结果对象，各文件的用例不改。
   - 为什么没有回归：合成是确定性的（`test_compose_deterministic` 已证），共用一次结果不改变任何断言的输入。慢速套件可以少跑四次合成。

## 4. 变异矩阵

### 4.1 总数

| 类别 | 变异数 | 检出 | 未检出 |
| --- | --- | --- | --- |
| 固件补丁（a） | 14 | 12 | 2 |
| 合成器（b） | 11 | 8 | 3 |
| 模型（c） | 7 | 6 | 1 |
| 发布工具（d） | 8 | 3 | 5 |
| GUI（e） | 5 | 4 | 1 |
| 冒烟（f） | 2 | 0 | 2 |
| 其它模块（x） | 6 | 4 | 2 |
| 合计 | 53 | 37 | 16 |

任务要求的每一类至少 3 个变异：固件补丁 7 项全部做了，另加 7 个；合成器 5 项全部做了，另加 6 个；模型 5 项全部做了，另加 2 个；发布工具 4 项全部做了，另加 4 个；GUI 4 项全部做了，另加 1 个；冒烟 2 项全部做了。

完整的逐用例矩阵在 `docs/review/audit-evidence/mutation-matrix.g.tsv`（一行一个「变异到检出用例」，未检出的变异各占一行），按测试文件汇总的宽表在 `mutation-matrix.g.files.tsv`，每个变异的补丁、作业表和失败信息在 `mutation.g.<编号>.log`（53 个文件）。下表是浓缩版，检出它的测试按失败形态分组，只列出前三个用例名，完整名单看 TSV。

### 4.2 逐变异结果

| 编号 | 变异内容 | 结果 | 检出用例数 | 检出它的测试 | 备注 |
| --- | --- | --- | --- | --- | --- |
| G-A01 | spaf 默认照片掩码 0x5FF 改 0x5DF | 检出 | 35 | 用例体内自检抛错 5（compose、spaf_defaults：5 个不同用例，如 test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation、test_derive_rejects_nonzero_shim_and_bad_preimage）；夹具阶段自检抛错 30（compose、liveguard、nraw、pcnnp、spaf_defaults：26 个不同用例，如 test_applied_contains_no_idempotent_writes、test_compose_audit_diff_decomposition、test_compose_audit_id3137_residue） |  |
| G-A02 | cwburst kind 掩码改一位，指令常量、反汇编期望、报告常量一起改 | 检出 | 2 | 断言失败 2（cwburst：test_kind_gate_semantics、test_mask_matches_native_dispatch） |  |
| G-A03 | cwburst kind 掩码改一位，只改指令常量 | 检出 | 34 | 用例体内自检抛错 4（compose、cwburst：4 个不同用例，如 test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation、test_derive_apply_assert_roundtrip）；夹具阶段自检抛错 30（compose、liveguard、nraw、pcnnp、spaf_defaults：26 个不同用例，如 test_applied_contains_no_idempotent_writes、test_compose_audit_diff_decomposition、test_compose_audit_id3137_residue） |  |
| G-A04 | spaf 跳板入口地址偏移 4 字节 | 检出 | 3 | 断言失败 3（spaf_defaults：test_shim_disassembly_and_zero_ram_literals、test_spaf_defaults_composed_integration、test_unicorn_all_six_scenarios_and_register_preservation） |  |
| G-A05 | nraw 钩字目标偏移 4 字节 | 检出 | 2 | 断言失败 2（nraw：test_nraw_execution_mapping、test_nraw_structural_invariants） |  |
| G-A06 | liveguard 钩字目标偏移 4 字节 | 检出 | 11 | 断言失败 1（liveguard：test_liveguard_structure）；其它异常 10（liveguard：6 个不同用例，如 test_liveguard_execution_patched_stubs、test_liveguard_execution_real_wanted、test_liveguard_execution_unpatched_r32_preinit） |  |
| G-A07 | nraw 跳板映射 2 到 1、3 到 0 对调 | 检出 | 2 | 断言失败 2（nraw：test_nraw_execution_mapping、test_nraw_structural_invariants） |  |
| G-A08 | identity 默认版本串 05.01.p1 改 05.01.p2 | 检出 | 8 | 断言失败 7（compose、identity、pcnnp、release_tool：7 个不同用例，如 test_compose_identity_and_chain_sites、test_compose_independent_envelope_decode、test_compose_pcnnp_identity）；用例体内自检抛错 1（compose：test_compose_envelope_roundtrip） |  |
| G-A09 | Build ID 摘要前 4 字节改按大端解读 | 检出 | 21 | 断言失败 10（gui_controller、identity、release_tool：10 个不同用例，如 test_cli_build_and_verify、test_compute_build_id_matches_base、test_generate_with_real_inputs）；用例体内自检抛错 1（release_tool：test_all_1920_combinations_table_complete_and_samples_verify）；夹具阶段自检抛错 10（release_tool：10 个不同用例，如 test_build_package_accepts_stock_pkg_without_reconstructing、test_failure_report_contains_fail_entry、test_golden_package_matches_frozen） |  |
| G-A10 | liveguard 跳板 cbz 反转成 cbnz | 检出 | 11 | 断言失败 11（liveguard：7 个不同用例，如 test_liveguard_execution_patched_stubs、test_liveguard_execution_real_wanted、test_liveguard_execution_unpatched_r32_preinit） |  |
| G-A11 | spaf 跳板三处入口都重放 AF 门控的原指令 | 检出 | 3 | 断言失败 1（spaf_defaults：test_shim_disassembly_and_zero_ram_literals）；其它异常 2（spaf_defaults：test_spaf_defaults_composed_integration、test_unicorn_all_six_scenarios_and_register_preservation） |  |
| G-A12 | extbank 的 carrier 重定向只剔除 3 条 | 检出 | 33 | 断言失败 1（extbank：test_drop_carrier_repoints_removes_exactly_four）；用例体内自检抛错 2（compose：test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation）；夹具阶段自检抛错 30（compose、liveguard、nraw、pcnnp、spaf_defaults：26 个不同用例，如 test_applied_contains_no_idempotent_writes、test_compose_audit_diff_decomposition、test_compose_audit_id3137_residue） | 合成器终检抛 DS item entry diverges from stock |
| G-A13 | cwburst 尾段释放跳板的 cbnz 反转成 cbz | 未检出 | 0 | 无 | 真实缺口：cwburst 尾段释放跳板没有执行用例 |
| G-A14 | cwburst kind 门跳板命中集合后不把 x8 置 6 | 未检出 | 0 | 无 | 真实缺口：cwburst kind 门跳板没有执行用例；合成结果没有冻结哈希可比 |
| G-B01 | 对账表删除 va:0x4032E130 条目 | 检出 | 33 | 断言失败 1（rules：test_load_real_rules_table）；用例体内自检抛错 2（compose：test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation）；夹具阶段自检抛错 30（compose、liveguard、nraw、pcnnp、spaf_defaults：26 个不同用例，如 test_applied_contains_no_idempotent_writes、test_compose_audit_diff_decomposition、test_compose_audit_id3137_residue） |  |
| G-B02 | 单写者白名单加宽一个区间 | 未检出 | 0 | 无 | 等价变异：加宽的区间里没有多写者，行为不变 |
| G-B03 | spaf_defaults 跳板登记为 spaf 的第二份写入，并在 SANCTIONED_MULTI_WRITERS 加一项放行 | 检出 | 2 | 断言失败 1（compose：test_idempotent_bucket_contents）；用例体内自检抛错 1（compose：test_compose_audit_single_writer_and_coverage） |  |
| G-B04 | SANCTIONED_MULTI_WRITERS 只加一项 | 未检出 | 0 | 无 | 等价变异：只加白名单项，没有真实双写者，行为不变 |
| G-B05 | assert_copy_end 的 < 改成 <= | 未检出 | 0 | 无 | 真实缺口：assert_copy_end 的相等边界没有用例 |
| G-B06 | identity 终写挪到模型写入之前 | 检出 | 1 | 断言失败 1（compose：test_compose_identity_and_chain_sites） |  |
| G-B07 | audit_applied 不再调用 assert_single_writer | 检出 | 1 | 用例体内自检抛错 1（compose：test_audit_applied_rejects_unsanctioned_multi_writer_and_uncovered_conflict） |  |
| G-B08 | 只引入真实双写者，不动白名单和单写者检查（对照组） | 检出 | 32 | 用例体内自检抛错 2（compose：test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation）；夹具阶段自检抛错 30（compose、liveguard、nraw、pcnnp、spaf_defaults：26 个不同用例，如 test_applied_contains_no_idempotent_writes、test_compose_audit_diff_decomposition、test_compose_audit_id3137_residue） |  |
| G-B09 | 真实双写者加去掉 assert_single_writer | 检出 | 3 | 断言失败 1（compose：test_idempotent_bucket_contents）；用例体内自检抛错 2（compose：test_audit_applied_rejects_unsanctioned_multi_writer_and_uncovered_conflict、test_compose_audit_single_writer_and_coverage） |  |
| G-B10 | R4、R2 裁决由 skip 改成 applied | 检出 | 34 | 断言失败 2（compose：test_reconciler_decide_r4_identity_skip_preserves_idempotent_order、test_reconciler_nraw_shim_attribution）；用例体内自检抛错 2（compose：test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation）；夹具阶段自检抛错 30（compose、liveguard、nraw、pcnnp、spaf_defaults：26 个不同用例，如 test_applied_contains_no_idempotent_writes、test_compose_audit_diff_decomposition、test_compose_audit_id3137_residue） |  |
| G-B11 | 失配字节的归因检查去掉 | 检出 | 2 | 其它异常 2（compose：test_reconciler_decide_r4_identity_skip_preserves_idempotent_order、test_reconciler_nraw_shim_attribution） |  |
| G-C01 | pcnnp 744 类 body 写入起点和前像整体加 4 | 检出 | 23 | 断言失败 12（gui_controller、pcnnp、release_tool：12 个不同用例，如 test_cli_build_and_verify、test_compose_pcnnp_applied、test_compose_pcnnp_report）；用例体内自检抛错 1（release_tool：test_all_1920_combinations_table_complete_and_samples_verify）；夹具阶段自检抛错 10（release_tool：10 个不同用例，如 test_build_package_accepts_stock_pkg_without_reconstructing、test_failure_report_contains_fail_entry、test_golden_package_matches_frozen） |  |
| G-C02 | pcnnp 744 类 body 长度减 1 | 检出 | 53 | 断言失败 9（gui_controller、release_tool：9 个不同用例，如 test_cli_build_and_verify、test_generate_with_real_inputs、test_kit_builds_package）；用例体内自检抛错 4（compose、models、release_tool：4 个不同用例，如 test_all_1920_combinations_table_complete_and_samples_verify、test_compose_passes_real_write_sets_to_reconciliation、test_models_derive_models_with_real_stock_and_reports）；夹具阶段自检抛错 40（compose、liveguard、nraw、pcnnp、release_tool、spaf_defaults：36 个不同用例，如 test_applied_contains_no_idempotent_writes、test_build_package_accepts_stock_pkg_without_reconstructing、test_compose_audit_diff_decomposition） |  |
| G-C03 | qdata qdata_veh 的 stock_sha256 改一位 | 检出 | 52 | 断言失败 8（gui_controller、release_tool：8 个不同用例，如 test_cli_build_and_verify、test_generate_with_real_inputs、test_kit_builds_package）；用例体内自检抛错 4（compose、models、release_tool：4 个不同用例，如 test_all_1920_combinations_table_complete_and_samples_verify、test_compose_passes_real_write_sets_to_reconciliation、test_models_derive_models_with_real_stock_and_reports）；夹具阶段自检抛错 40（compose、liveguard、nraw、pcnnp、release_tool、spaf_defaults：36 个不同用例，如 test_applied_contains_no_idempotent_writes、test_build_package_accepts_stock_pkg_without_reconstructing、test_compose_audit_diff_decomposition） |  |
| G-C04 | models.DEFAULT_SELECTION 的 744 改成 stock | 检出 | 1 | 断言失败 1（gui_app：test_generation_result_shows_model_summary） |  |
| G-C05 | iter_all_selections 类别键顺序反向 | 未检出 | 0 | 无 | 等价变异：枚举顺序对任何输出都不可见 |
| G-C06 | pcnnp 744 类 default_variant 由 v4 改成 stock | 检出 | 30 | 断言失败 22（release_tool：22 个不同用例，如 test_all_1920_combinations_table_complete_and_samples_verify、test_cli_build_and_verify、test_cli_environment_error_returns_clean_code）；夹具阶段自检抛错 8（release_tool：8 个不同用例，如 test_build_package_accepts_stock_pkg_without_reconstructing、test_golden_package_matches_frozen、test_readback_catches_structural_corruption） | 导入 z8aio.pcnnp 时模块级表格断言失败，432 个用例无法收集；记为导入期自检检出 |
| G-C07 | pcnnp 744 类 offset 加 4 | 检出 | 53 | 断言失败 9（gui_controller、release_tool：9 个不同用例，如 test_cli_build_and_verify、test_generate_with_real_inputs、test_kit_builds_package）；用例体内自检抛错 4（compose、models、release_tool：4 个不同用例，如 test_all_1920_combinations_table_complete_and_samples_verify、test_compose_passes_real_write_sets_to_reconciliation、test_models_derive_models_with_real_stock_and_reports）；夹具阶段自检抛错 40（compose、liveguard、nraw、pcnnp、release_tool、spaf_defaults：36 个不同用例，如 test_applied_contains_no_idempotent_writes、test_build_package_accepts_stock_pkg_without_reconstructing、test_compose_audit_diff_decomposition） |  |
| G-D01 | verify_main_identity 的 Build ID 读校验失效 | 未检出 | 0 | 无 | 冗余校验：Build ID 读校验被整镜像 SHA-256 校验遮蔽，没有用例让它成为唯一防线 |
| G-D02 | verify_main_identity 的尾横幅读校验失效 | 未检出 | 0 | 无 | 冗余校验：尾横幅读校验被整镜像 SHA-256 校验遮蔽，没有用例让它成为唯一防线 |
| G-D03 | build_release_patch.py 第 263 行 device_verified 缺省值 True 改 False | 未检出 | 0 | 无 | 真实缺口：build_release_patch.py 的清单生成步骤没有用例 |
| G-D04 | run_build 第 5 步的进度提前到补丁应用之前 | 未检出 | 0 | 无 | 真实缺口：步骤进度只在成功路径核对顺序，失败路径不核对 |
| G-D05 | _atomic_write_bytes 改成直接写目标文件 | 检出 | 3 | 断言失败 3（release_tool：test_atomic_write_bytes_uses_unique_temp_and_fsync、test_cli_environment_error_returns_clean_code、test_failure_report_contains_fail_entry） |  |
| G-D06 | run_build 的 output.collision 校验失效 | 检出 | 1 | 夹具阶段自检抛错 1（release_tool：test_run_build_refuses_output_colliding_with_stock_even_with_force） |  |
| G-D07 | _apply_models 的 models.main.sha256 校验失效 | 未检出 | 0 | 无 | 冗余校验：被 models.build_id 校验遮蔽，没有用例让它成为唯一防线 |
| G-D08 | MIN_STOCK_MATCH 由 16 改成 8 | 检出 | 12 | 断言失败 1（release_tool：test_gram_index_rejects_short_stock）；其它异常 11（release_tool：11 个不同用例，如 test_apply_patch_rejects_record_faults、test_apply_patch_stream_rejects_record_faults、test_load_and_apply_patch_stream_synthetic_and_faults） |  |
| G-E01 | model_catalog 里 744 类变体字典键 v3_cal 改成 v3cal | 检出 | 162 | 夹具阶段自检抛错 162（gui_app、gui_controller、gui_data：143 个不同用例，如 test_all_dialog_pushbuttons_have_no_enter_default、test_app_generation_in_background_auto_returns_from_tools_mode_on_completion、test_app_mode_switcher_toggles_pages_relayouts_and_blocks_drop_in_tools_mode） |  |
| G-E02 | controller.generate 传给 run_build 的选择字典删掉 744 类 | 检出 | 1 | 断言失败 1（gui_controller：test_generate_forwards_model_selection_and_paths） |  |
| G-E03 | shutter_audio 导出 WAV 的采样率写成 44100 | 检出 | 3 | 断言失败 3（gui_shutter_audio、gui_shutter_sound：test_dialog_loads_audio_export_popup_and_theme、test_dialog_preview_uses_backend_stops_and_cleans_temp、test_render_clip_transcodes_mono_44k_to_48k_stereo_canonical_wav） |  |
| G-E04 | companion_tools.sync_tool_file 去掉同步后的哈希校验 | 未检出 | 0 | 无 | 真实缺口：同步后的哈希复核没有用例 |
| G-E05 | COMPANION_TOOLS 里 F LUT 包的 expected_sha256 改一位 | 检出 | 3 | 断言失败 2（gui_companion_tools：test_companion_tools_catalog_and_sources_match_expected_hashes、test_companion_tools_file_spec_is_the_nfp_f_lut_zip）；用例体内自检抛错 1（gui_controller：test_generate_with_real_inputs） |  |
| G-F01 | smoke.MIN_CHECKS 由 200 改成 50 | 未检出 | 0 | 无 | 真实缺口：MIN_CHECKS 下限没有单元测试；本组未跑 QEMU 用例 |
| G-F02 | smoke.CHAIN_GATES 去掉 chain-base-handler | 未检出 | 0 | 无 | 真实缺口：CHAIN_GATES 的期望值取自被测模块；本组未跑 QEMU 用例 |
| G-X01 | base.BASE_BUILD_ID 改一位 | 检出 | 2 | 断言失败 2（base、identity：test_base_constants_match_r32、test_compute_build_id_matches_base） |  |
| G-X02 | menus.EXPECTED_PASSTHROUGH_COUNT 由 32 改成 31 | 检出 | 39 | 断言失败 1（menus：test_derive_rejects_corrupted_passthrough_stub）；用例体内自检抛错 2（compose：test_compose_include_models_false、test_compose_passes_real_write_sets_to_reconciliation）；夹具阶段自检抛错 35（compose、liveguard、menus、nraw、pcnnp、spaf_defaults：31 个不同用例，如 test_applied_contains_no_idempotent_writes、test_base_menu_sites_match_stock、test_compose_audit_diff_decomposition）；其它异常 1（menus：test_drop_passthrough_hooks_rejects_missing_keep_site） |  |
| G-X03 | chain 解栈跳板两组 ldp 的栈偏移对调 | 未检出 | 0 | 无 | 真实缺口：链跳板恢复的被调方保存寄存器没有用例核对 |
| G-X04 | reencode_branch 去掉分支范围检查 | 未检出 | 0 | 无 | 真实缺口：reencode_branch 的 26 位范围检查没有反例 |
| G-X05 | WriteSet.apply 去掉前像校验 | 检出 | 1 | 其它异常 1（writeset：test_apply_raises_preimage_error_with_site_on_mismatch） |  |
| G-X06 | assert_new_ids 不再拒绝超过 ID_MAX 的 id | 检出 | 4 | 断言失败 4（stringids：test_assert_new_ids_gap_outside_r31_hits_12bit、test_assert_new_ids_rejects） |  |


### 4.3 每个测试文件检出多少个变异

「含夹具阶段自检抛错」一栏只要文件里有一个用例失败就计 1，失败原因可以是被测代码在夹具里自己抛错。「本文件用例的断言」一栏只算用例体内的断言失败或异常。两个数差得多的文件，它们的「检出」其实来自 `compose()` 抛错，不是自己的判断。

| 测试文件 | 含夹具阶段自检抛错 | 本文件用例的断言或用例体内抛错 |
| --- | --- | --- |
| test_compose.py | 16 | 16 |
| test_liveguard.py | 12 | 2 |
| test_nraw.py | 12 | 2 |
| test_pcnnp.py | 12 | 2 |
| test_spaf_defaults.py | 12 | 3 |
| test_release_tool.py | 10 | 9 |
| test_gui_controller.py | 8 | 7 |
| test_identity.py | 3 | 3 |
| test_models.py | 3 | 3 |
| test_cwburst.py | 2 | 2 |
| test_gui_app.py | 2 | 1 |
| test_base.py、test_extbank.py、test_rules.py、test_gui_shutter_audio.py、test_gui_shutter_sound.py、test_gui_companion_tools.py、test_menus.py、test_writeset.py、test_stringids.py（9 个文件） | 各 1 | 各 1 |
| test_gui_data.py | 1 | 0（G-E01 下 38 个用例在夹具阶段抛错） |
| test_audit.py、test_cardwav_harvest.py、test_chain.py、test_fixtures.py、test_nfp_parity.py、test_ramalias.py、test_relocate.py、test_smoke.py、test_spaf_harvest.py、test_windows.py | 0 | 0 |

后 10 个文件一个变异都没有检出。test_chain.py、test_relocate.py、test_smoke.py 所测的模块有本组的变异（G-X03、G-X04、G-F01、G-F02），这些文件的用例对相应变异全部通过。

只靠被测代码自检抛错检出、没有任何断言失败的变异有 8 个：G-A01、G-A03、G-B07、G-B08、G-B11、G-D06、G-E01、G-X05。它们说明自检有效，同时说明测试没有为这些规则准备独立的期望值。

## 5. 未被检出的变异与覆盖缺口

### 5.1 真实缺口（10 个）

| 编号 | 变异 | 没有检出的原因 | 现实中对应的问题 |
| --- | --- | --- | --- |
| G-A13 | cwburst 尾段释放跳板的 `cbnz w10` 改成 `cbz w10`，反汇编期望同步改 | 没有任何用例执行这段跳板。`test_cwburst.py` 只核对前像、补丁字和长度，`test_compose_cwburst_patches` 只核对镜像里字节就位 | 已释放的反而再释放一次，没释放的不释放。连拍结束后的尾段播放行为反转 |
| G-A14 | cwburst kind 门跳板命中集合后不再把 x8 置 6 | 同上。另外合成结果没有期望哈希，镜像变了也无处可比 | 类型 B 到 E 的循环连拍重新落回「返回 0」，也就是回到 card-wav v0.1.1 只认 kind 6 的原缺陷（`cwburst.py` 模块字符串描述的那一个） |
| G-B05 | `assert_copy_end` 的 `<` 改成 `<=` | `test_copy_end_assertion_rejects_short_extent` 只测了高于和低于，没有「正好等于最高单元地址时必须通过」 | 拷贝终点正好等于单元最高地址的合法布局被构建期拒绝 |
| G-D03 | `build_release_patch.py` 第 263 行 `device_verified` 缺省值 True 改 False | 没有用例运行这个脚本的清单生成步骤。`test_load_manifest_rejects_v2_or_missing_device_verified` 只测读取端 | D 组 AUDIT-D-01 的另一半：缺省值取 True 时清单会宣称「已真机验证」，测试对两个方向都没有约束 |
| G-D04 | `run_build` 第 5 步的进度提前到补丁应用之前发出 | `test_run_build_reuses_single_package_and_emits_on_step` 只在成功路径核对 1 到 7 的顺序，提前发出不改变顺序 | 补丁校验失败时界面已经显示「写入对焦优化模型」这一步开始了，失败提示与实际进度不符 |
| G-E04 | `sync_tool_file` 去掉同步后的哈希复核 | 没有用例让拷贝过程出错 | 缓存目录里的工具文件写到一半（磁盘满、进程被杀）时照样被替换进去并打开 |
| G-F01 | `MIN_CHECKS` 由 200 改成 50 | 没有单元测试驱动检查项下限的报错分支。QEMU 用例只断言 `owned_qemu_stopped`。本组未跑 QEMU 用例 | 引导变慢或卡死时只有几十项检查通过，冒烟照样放行。提交 `80b27584e1` 记录的「57 项」那次失败靠的就是这个下限 |
| G-F02 | `CHAIN_GATES` 去掉 `chain-base-handler` | 三个带卡和无卡的探针用例都 `for name in CHAIN_GATES` 遍历模块自己的常量 | 六级链门禁少了一级，链尾没有执行也通过冒烟 |
| G-X03 | chain 解栈跳板两组 `ldp` 的栈偏移对调 | `test_chain_shim_decoding` 只比助记符。`test_chain_execution_miss_path_state_at_fenestra` 只核对 x0 到 x3 和 sp | 落空路径上调用方的 x19 到 x22 被调换后返回，每次非 spaf 的文本查询都会破坏调用方的被调方保存寄存器 |
| G-X04 | `reencode_branch` 去掉 26 位范围检查 | `test_reencode_branch_roundtrip` 没有越界输入 | 跳板地址落出正负 128 MB 范围时静默截断成错误地址，审计计划重点关注第 2 项「分支范围」少一道构建期防线 |

G-X03 的补充实验：本组用 `test_chain._build_pipeline` 的镜像，给 x19 到 x23 设不同的哨兵值，从 0x4032E130 起跑到 fenestra 处理器入口。基线镜像里五个寄存器都等于入口值；变异镜像里 sp 和 x0 到 x3 仍正确，x19 得到原 x21，x20 得到原 x22，x21 得到原 x19，x22 得到原 x20。实验脚本是 `build/audit-mutants/exp_x03.py`，输出在 `exp-x03.mutant.txt`。当前实现是正确的，缺的是能发现回归的用例。

G-A13 和 G-A14 另有一层含义：`cwburst.py` 用 `_disasm_assert` 把跳板反汇编结果和同模块里的期望列表比较。开发者改错逻辑时只要顺手改了期望列表，这道防线就失效，而仓库里没有第二道防线。`test_liveguard.py` 的做法是把 9 条指令的完整反汇编写在测试里，并在合成镜像上做补丁前后的差分执行。

### 5.2 冗余校验（3 个）

| 编号 | 变异 | 说明 |
| --- | --- | --- |
| G-D01 | `verify_main_identity` 的 Build ID 读校验失效 | `run_build` 里它排在 `models.build_id` 和 `models.main.sha256` 之后，主镜像整体被 SHA-256 钉住，Build ID 不可能单独出错。校验本身是纵深防御，问题是没有用例让它成为唯一防线 |
| G-D02 | `verify_main_identity` 的尾横幅读校验失效 | 同上 |
| G-D07 | `_apply_models` 的 `models.main.sha256` 校验失效 | 排在 `models.build_id` 之后，Build ID 先拦。同上 |

三者对应的现实场景是开发侧的错：补丁、清单、组合表三者互相自洽，但版本串、横幅或 Build ID 字段不对。用户侧工具的这些读校验是最后一道防线，而现有用例（例如 `test_run_build_rejects_foreign_version_patch`）只覆盖公共版本一处。

### 5.3 等价变异（3 个）

| 编号 | 变异 | 说明 |
| --- | --- | --- |
| G-B02 | 单写者白名单加宽 0x40F9CEAC 起 8 字节 | 该区间没有多写者，白名单放宽不改变任何判断 |
| G-B04 | `SANCTIONED_MULTI_WRITERS` 只加一项 | 同上 |
| G-C05 | `iter_all_selections` 类别键顺序反向 | 组合键按类别排序生成，表按键存储，顺序对输出不可见 |

### 5.4 只有一个文件检出的变异

下面这些变异合成器都不拦，只靠各自文件里的用例检出。文件一旦被拆分、跳过或改坏，这层保护就没了。

| 编号 | 检出文件 | 检出用例数 | 合成器为何不拦 |
| --- | --- | --- | --- |
| G-A04 | test_spaf_defaults.py | 3 | 合成器不核对挂钩目标是否等于跳板入口 |
| G-A05 | test_nraw.py | 2 | 同上 |
| G-A06 | test_liveguard.py | 11 | 同上 |
| G-A07 | test_nraw.py | 2 | 跳板是底座处理器的逐字拷贝，合成器只查处理器形态，不查映射语义 |
| G-A10 | test_liveguard.py | 11 | 跳板由代码生成，合成器没有期望值 |
| G-A11 | test_spaf_defaults.py | 3 | 同上 |
| G-B06 | test_compose.py | 1 | 写序改变后 Build ID 与重算值不符，只有 `test_compose_identity_and_chain_sites` 比了这两个值，且它是慢速用例 |
| G-B07 | test_compose.py | 1 | 真实流水线上没有违规双写者，只有合成数据的单元用例能发现检查被删 |
| G-C04 | test_gui_app.py | 1 | 发布工具不读 `DEFAULT_SELECTION`，只有一个界面用例核对模型摘要文字 |

B 组在 AUDIT-B-03 里写「身份终写挪到模型写入之前只有慢速测试能发现」，本组确认：检出它的正是 `tests/test_compose.py::test_compose_identity_and_chain_sites`（`@pytest.mark.slow`），非慢速用例对它全部通过。发布工具的 93 个非慢速用例不跑合成，用的是冻结补丁，所以不检出。

## 6. 高价值缺失测试

每一项写它能发现什么现实问题、现在有哪些相近的测试、缺的是什么。「依据」一栏指向变异编号或其它组的条目。

### 6.1 固件补丁

| 缺失的测试 | 能发现的现实问题 | 现在已有的 | 缺的是什么 | 依据 |
| --- | --- | --- | --- | --- |
| 合成结果的冻结哈希 | 合成器任何一处改动让最终 MAIN 或升级包变了，而自检和逐项断言都没覆盖到 | `test_compose_deterministic` 只比两次合成是否相同和长度。`test_release_tool.py` 的 `FROZEN_MAIN_SHA`、`FROZEN_PACKAGE_SHA` 只用来核对「补丁应用到原厂包」的结果 | `compose()` 的输出没有和冻结值比过。补丁由没有测试的 `scripts/build_release_patch.py` 从合成结果生成，两者相等这件事在仓库里没有用例 | G-A14（见第 4 节）。D 组 AUDIT-D-03 |
| cwburst 跳板的执行用例 | kind 门跳板对集合内外的 kind 产生错误的标志位；命中集合后没有把 x8 置 6；尾段释放跳板的条件写反 | `test_cwburst.py` 只用合成镜像核对前像和补丁字；`test_compose_cwburst_patches` 核对五处补丁与三段跳板在镜像里就位 | 没有 unicorn 用例从两道 kind 门起跑，对 0 到 40 的 kind 核对标志位和 x8。也没有用例验证释放体在 `cxx_enabled`、`cxx_release` 四种组合下的写入。`test_liveguard.py` 的差分执行写法可以直接照搬 | G-A13、G-A14。A 组 AUDIT-A-03（测试只验证循环包装路径） |
| 跳板后继代码不读被跳板弄脏的寄存器 | 跳板用了调用方后面还要读的寄存器（`cwburst.py` 的文档字符串说 x8、x9、x10 在两个位点之后都是死寄存器，这是假设不是结论） | liveguard 用「最坏情况桩」证明了落空路径看不见；spaf_defaults 核对了 12 到 16 个寄存器不变 | cwburst 和 chain 没有同类用例 | 重点关注第 2 项。G-X03 |
| 掩码与原厂分派器的逐位比较 | 跳板里写死的掩码指令与固件里原厂分派器的不一致 | `test_mask_matches_native_dispatch` 只比 Python 常量和字面量 | 没有用例解码合成镜像 0x40F9CEAC 和 0x40F9CEB0 两条指令去比跳板 | G-A02 |
| 全部自有跳板的「入口对、出口对」总表 | 任一处挂钩跳偏 4 字节，或跳板末条分支回错地址 | spaf_defaults、nraw、liveguard、chain 各自在自己的文件里有结构用例 | 合成器不核对这层接线。变异 G-A04、G-A05 各只被自己文件里的 2 到 3 个用例检出，`test_compose.py` 的 27 个用例对它们全部通过 | G-A04、G-A05、G-A06 |
| `assert_copy_end` 的相等边界 | 把「低于」误写成「不高于」后，拷贝终点正好等于最高单元地址的合法布局被拒绝 | `test_copy_end_assertion_rejects_short_extent` 测了高于和低于两种 | 没有「等于时必须通过」的用例 | G-B05 |
| `reencode_branch` 的越界反例 | 分支目标超出正负 128 MB 时静默截断成错误地址 | spaf_defaults 和 liveguard 的 19 位编码辅助函数有边界用例 | 26 位的 `reencode_branch` 只有往返用例，没有越界反例 | G-X04 |
| 跳板重放指令的标志位 | 重放的 `cmp` 或 `ldr` 之后，调用方依赖的 NZCV 被跳板改掉 | spaf_defaults 核对了 z 标志；liveguard 记录了 NZCV 但按调用约定不比较 | nraw、chain、cwburst 的用例不核对标志位 | 重点关注第 2 项 |
| 首次初始化的「全关且无标记」场景 | 旧版固件把掩码留成 0 且没有标记时，新跳板会重新打开全部开关，覆盖用户「全关」的设置 | `test_unicorn_all_six_scenarios_and_register_preservation` 有「手动全关且带标记」 | 没有「全 0 且无标记」对应旧版升级的用例。按现在的实现这个场景会被初始化成全开，是否合预期要维护者确认 | A 组 AUDIT-A-01 |

### 6.2 模型

| 缺失的测试 | 能发现的现实问题 | 现在已有的 | 缺的是什么 | 依据 |
| --- | --- | --- | --- | --- |
| 1920 个组合的全量核对 | 映射表里某些组合的 Build ID 或 MAIN 哈希填错（表由没有测试的脚本生成） | `test_all_1920_combinations_table_complete_and_samples_verify` 核对键齐全唯一，3 个组合端到端 | 其余 1917 个组合的表值没有独立重算。重算 Build ID 和 MAIN 哈希每个约 0.15 秒，全量约 5 分钟 | D 组 AUDIT-D-01、AUDIT-D-03 |
| 非默认选择的落地核对 | 选了非默认模型时，载荷写错位置或写错文件，只有输出哈希兜底 | `test_compose_pcnnp_applied` 只核对默认选择下 PCNNP 五类；`test_run_build_custom_and_all_stock_combinations` 核对一个自定义组合的输出哈希 | 没有用例对至少一个自定义组合逐类核对「记录头等于原厂、body 等于所选模型文件」，QData 两类在任何选择下都没有这类核对 | 任务要求第 3 项。D 组 AUDIT-D-02 |
| GUI 默认选择与发布默认选择一致 | 界面的「默认」和 `run_build(model_selection=None)` 的默认不是同一个组合，用户点「恢复默认」得到的不是默认固件 | `test_models_selection_key_and_enumerate_1920` 核对 `combination_key(None)` 的字面值，只查了 QData 两项的 `DEFAULT_SELECTION` | 没有一句 `DEFAULT_SELECTION == {k: c.default_variant}` 和 `combination_key(DEFAULT_SELECTION) == 清单里的 default`。变异 G-C04 只被 `test_gui_app.py` 的一个用例检出 | G-C04 |
| 错位写入 | 写入起点比表里的偏移多 4 字节，载荷整体后移并越过记录尾 | `test_compose_pcnnp_applied` 按表里的偏移取 body 比哈希 | 已覆盖，但只在 `test_pcnnp.py` 一个文件里。`test_compose.py` 的差异分解用例对它通过，因为登记的写入和镜像一致 | G-C01 |

### 6.3 状态与调用链

这一类全部依赖真机的拍照、对焦、录音和存储卡流程。QEMU 冒烟不触发拍照和编码路径（C 组 AUDIT-C-01、C-02、C-03），unicorn 用例只覆盖单个跳板。仓库里没有下面任何一项的自动化用例，各组报告里相应的问题都写着「真机阶段才能发现」。

| 场景 | 现在离它最近的自动化用例 | 缺的是什么 | 依据 |
| --- | --- | --- | --- |
| 主体侦测首次初始化 | `test_spaf_defaults.py` 的六个 unicorn 场景 | 真实 DS 引擎下的首次开机、恢复出厂、旧版升级 | A 组 AUDIT-A-01、A-02 |
| 设置持久化 | `test_extbank.py` 和 `test_compose_extbank_item_entries_restored` 核对字节 | 关机再开机后开关和掩码是否保留 | A 组 AUDIT-A-02 |
| A/B 银行切换 | 无 | 两个银行都刷过之后的启动 | 任务要求第 3 项 |
| 快门音各类型连拍 | 无执行用例 | 类型 B 到 E 的循环连拍走自定义音 | A 组 AUDIT-A-03 |
| 连拍结束释放 | 无执行用例 | 连拍中途不释放、序列终点释放一次 | A 组 AUDIT-A-03。G-A13 |
| Live Photo 切换 | `test_v5_extensions_menu_walk` 只走到菜单 | Live 开启时快门声由 fenestra 接管 | A 组 AUDIT-A-05、A-06 |
| 异常退出 | 无 | 录音期间异常结束后的状态 | 任务要求第 3 项 |
| 存储卡缺失 | `test_boot_smoke_final_package` 和 `test_execution_probe_chain_sites` 是无卡引导 | 已有无卡引导。缺的是拍摄中途拔卡 | 任务要求第 3 项 |

### 6.4 GUI 与音频

| 缺失的测试 | 能发现的现实问题 | 现在已有的 | 缺的是什么 | 依据 |
| --- | --- | --- | --- | --- |
| 界面到构建的非默认选择端到端 | 界面选了 V3，传到 `run_build` 的字典里少了这一类，构建静默用了默认值 | `test_generate_forwards_model_selection_and_paths` 用假的 `run_build` 核对控制器转发的字典；`test_model_selector_*` 核对界面交给控制器的字典；`test_generate_with_real_inputs` 只跑默认选择 | 两段各自用 Mock 测过，中间没有一条真实链路对非默认选择从头跑到包哈希 | 任务要求第 1 项。G-E02 |
| FFmpeg 异常退出 | FFmpeg 中途崩溃、输出截断或返回非零时留下半截临时文件，或把垃圾当成解码结果 | `test_export_errors_do_not_leak_output_directory`；没有 FFmpeg 时的报错用例；`test_compressed_wav_falls_back_to_ffmpeg` 用的是假解码函数 | 没有用例让真的 FFmpeg 进程失败（喂一个损坏文件、或在中途杀掉它）并核对报错和清理 | 任务要求第 6 项 |
| 取消 FFmpeg 解码后的回收 | 用户点取消后 FFmpeg 子进程还在跑，临时文件没删 | `test_closing_dialog_cancels_async_worker`、`test_cancel_button_stops_loading_and_restores_previous_view`、`test_decode_wav_checks_cancellation_while_reading` | 取消路径只在纯 Python 的 WAV 读取上测过，没有覆盖 FFmpeg 子进程 | 任务要求第 7 项 |
| 音频格式的退化输入 | NaN 或无穷的浮点采样、零长度文件、空 data 块、RF64 大文件让归一化或重采样出错 | 位深、浮点、extensible 头、奇数块、压缩和多声道回退都有用例 | 上面列的退化输入没有用例 | 任务要求第 5 项 |
| 编译后 EXE 的自检 | Nuitka 编译后冻结检测、内嵌目录定位、内嵌 FFmpeg 调用与源码态不一致 | `test_verify_bundle_*` 12 个用例在源码态用 offscreen 窗口跑；暂存目录只测文件清单 | 没有用例运行编译产物。`test_windows_bundled_slim_ffmpeg_decodes_mp3_smoke` 是唯一碰内嵌 FFmpeg 的用例，Linux 上跳过 | 任务要求第 8 项。F 组 |
| 发布脚本的输出 | `build_release_patch.py` 把 `device_verified` 缺省写成 True，或写出的清单与预期不符 | `test_load_manifest_rejects_v2_or_missing_device_verified` 只测读取端拒绝缺字段 | 没有用例运行脚本的清单生成步骤并核对 `device_verified` 的缺省值 | D 组 AUDIT-D-01。G-D03 |
| 哈希自洽但身份错误的输入 | 补丁、清单、组合表三者互相自洽，但版本串、尾横幅或 Build ID 字段不对，用户侧工具照样生成 | `test_run_build_rejects_foreign_version_patch` 覆盖公共版本一处 | 没有用例单独伪造运行时身份、尾横幅、Build ID 字段。变异 G-D01、G-D02 都没有被检出 | G-D01、G-D02 |

## 7. 测试分层

下表每一类写现在有哪些测试、能证明什么、不能证明什么。「不能证明」一栏只写本组有证据的项。

| 类别 | 现在有哪些 | 能证明什么 | 不能证明什么 |
| --- | --- | --- | --- |
| 单元测试 | `test_rules.py`、`test_writeset.py`、`test_windows.py`、`test_ramalias.py`、`test_audit.py` 的合成部分、`test_cwburst.py`、`test_extbank.py`、`test_pcnnp.py` 的合成部分、`test_models.py` 的合成部分、`test_stringids.py`、`test_chain.py` 的 id 迁移部分、`test_relocate.py` 的合成部分、`test_spaf_defaults.py` 的合成部分、`test_release_tool.py` 的清单与补丁格式部分、GUI 的控制器、音频、配套工具、数据打包 | 函数逻辑和拒绝分支。编码辅助函数的边界（19 位分支范围、movk 位移）。补丁格式、流式解析的大小上限 | 常量与真实固件是否相符。合成数据由测试自己按被测代码的规则造出来，规则本身错了两边一起错 |
| 属性及边界测试 | 没有属性测试框架。不变量以例子形式出现：合成两次逐字节一致（`test_compose_deterministic`）、盖章两次不变（`test_stamp_identity_idempotent`）、封包回读等于输入（`test_compose_envelope_roundtrip`）、补丁序列化往返（`test_serialize_patch_deterministic_and_roundtrip`）、换窗前后逐字结构等价（`test_real_relocation_structural_word_equivalence`）。边界：跳板窗口的右端点不含（`test_assert_shim_window_boundary_is_exclusive`）、类表地址上限（`test_assert_new_ids_rejects_r31_class_table_overflow`）、exFAT 文件名与 UTF-16 码元、PCNNP 记录越界 | 列出的这些不变量在当前真实输入上成立 | 输入空间没有系统覆盖。`assert_copy_end` 的相等边界没有用例（变异 G-B05）。`reencode_branch` 的 26 位范围检查没有反例（G-X04）。模型类别之间的区间不交叠只在表层面核对，合成器不查（D 组 AUDIT-D-02） |
| 固件补丁集成测试 | 真实合成镜像上的断言：`test_compose.py` 17 个慢速用例、`test_nraw.py`、`test_liveguard.py`（结构加 10 个执行用例）、`test_menus.py`、`test_chain.py` 的 2 个执行用例、`test_spaf_defaults.py` 的集成用例、`test_pcnnp.py` 的 3 个合成用例、`test_relocate.py` 的 2 个慢速用例 | 合成镜像在指定位地址有指定字节。单核 unicorn 里，被调方用桩替换时，跳板的寄存器、栈、参数和内存写入符合预期（liveguard、nraw、chain、spaf_defaults 四处） | 合成器自己的输出没有冻结哈希可比（见第 5 节 G-A14）。cwburst 的三段跳板没有执行用例。链跳板对 x19 到 x23 的恢复没有用例核对（G-X03）。多核、缓存、内存属性、中断下的行为。原厂 DS 引擎、对焦流程、拍照流程的真实行为 |
| 最终镜像检查 | 合成器末尾的自检：`audit_applied`（单写者与对账覆盖）、`assert_copy_end`、`assert_extbank_integrity`、`assert_cwburst`、RAM 别名普查。测试侧的独立检查：`test_compose_audit_diff_decomposition`（差异恰等于登记写入）、`test_compose_audit_single_writer_and_coverage`（测试自带白名单）、`test_compose_independent_envelope_decode`（另一套解封实现） | 每个差异字节都有归属。没有登记外的双写者。升级包能被独立实现解开且内容等于合成 MAIN | 整个镜像没有一个期望哈希。主审计组在审计中人工核对过合成结果等于 `8bfb5523…`（`audit-verification.md` 第 2 节），仓库里没有对应的用例 |
| QEMU 自动化冒烟 | `test_smoke.py` 的 V1（无卡引导）、V2（无卡执行探针）、V3（空 FENESTRA 卡）、V3b（SAFE.FLAG 旁路）、V3c（r17 老卡）共 5 个慢速用例 | 引导完成、检查项不少于 200 项全过、零 panic、六级链在整机流里执行到、控制态字段的取值 | 拍照、对焦、快门声播放、连拍、存储卡写入、Live Photo。这些路径的探针位点属于 `EVENT_DRIVEN`，明确不作为门禁。本组没有重跑这 5 个用例 |
| QEMU 交互测试 | `test_smoke.py::test_v5_extensions_menu_walk`：12 步固定按键进入 Z8 Extensions、Live Photo、FilmSim/HDF | 按键序列走完、零卡死零 panic、`final.png` 存在 | 菜单项改了之后的实际效果。主审计组的日志 `qemu-menu-walk-nocard.log` 显示无卡调用直接抛 `TypeError`，说明这条路径只能在带卡时运行 |
| 真机专项测试 | 仓库里没有自动化用例。只有清单字段 `device_verified` 和文档里的真机阶段清单 | 无 | 一切依赖真机的行为：主体侦测首次初始化、A/B 银行切换、快门音各类型连拍、连拍结束释放、Live Photo、异常退出、存储卡缺失。各组报告里标「真机阶段才能发现」的问题都属于这一层 |
| GUI 自动化测试 | 6 个文件 327 个用例，offscreen 平台。控制器与音频部分用真实文件字节和真实的 `z8aio.release`。窗口部分用假数据目录，`run_build` 被替换。一条慢速用例走真实输入 | 状态机、线程与定时器的交互、关闭流程、失败提示、输出目录处理、WAV 输出格式、配套工具同步的文件系统安全检查 | 真实窗口管理器、DPI、系统字体、真实 FFmpeg 进程（源码态测试只用到系统 FFmpeg 时才跑）、Windows 专有路径（消息框回退被替换）、资源管理器拖放（用合成的 `QDropEvent`） |
| 发布 EXE 端到端验证 | 没有运行 EXE 的用例。`test_gui_app.py` 的 `test_entry_runs_as_top_level_script` 把 `__main__.py` 当脚本跑。`--verify-bundle` 自检在源码态用 offscreen 窗口测过（`test_verify_bundle_*` 共 12 个用例）。`test_gui_data.py` 测 Nuitka 暂存目录只拷白名单文件 | 入口脚本能启动并处理参数。自检流程在源码态能生成一次固件并写报告。打包时的文件清单 | Nuitka 编译后的二进制的行为：冻结检测、内嵌数据目录定位、内嵌 FFmpeg 调用、单文件解包。这些路径在源码态靠改写 `sys.frozen` 和 `__file__` 模拟，Windows 上内嵌 FFmpeg 的用例在 Linux 上跳过 |

## 8. 只验证表面值的测试

判断标准：用例只断言函数返回值、数量、哈希字符串、固定文本或 Mock 的调用序列，没有核对机器指令、最终固件字节、文件数据或执行行为。逐个判断见下表。「结论」一栏写保留、加强或合并。

| 测试 | 现在断言的是什么 | 问题 | 结论 |
| --- | --- | --- | --- |
| `test_cwburst.py::test_kind_gate_semantics` | 在 Python 里按掩码重写的门逻辑与 `CXX_KINDS` 一致 | 不执行跳板。掩码常量改了它能发现，指令编码错了发现不了 | 合并（见 3.2） |
| `test_cwburst.py::test_shim_disasm_roundtrip` | 两段跳板的字节长度 | 文档字符串承诺的「篡改即失败」没有做 | 改写成篡改用例 |
| `test_cwburst.py::test_mask_matches_native_dispatch` | `CXX_KIND_MASK` 等于字面量 0x2222040，且与 `CXX_KINDS` 逐位一致 | 文档字符串说「与原厂分派逐位一致」，实际没有读固件里 0x40F9CEAC 的两条指令。变异 G-A02 把掩码、字面量和反汇编期望一起改掉后，全仓库只有这两条用例检出（因为它们各自和字面量比较），没有任何用例拿跳板里的指令去比原厂分派器 | 加强：从合成镜像解码 0x40F9CEAC 和 0x40F9CEB0，与跳板第 5、6 条指令逐位比较 |
| `test_chain.py::test_chain_shim_decoding` | 跳板 8 条指令的助记符序列，末条目标地址 | 不核对 `ldp` 的寄存器与偏移。变异 G-X03 对调两组 `ldp` 的栈偏移后它仍然通过。慢速用例 `test_chain_execution_miss_path_state_at_fenestra` 也通过，因为它只核对 x0 到 x3 和 sp。全仓库没有用例检出这个变异（见 5.1） | 加强：逐条比较操作数，并在进入 fenestra 处理器时核对 x19 到 x23 |
| `test_compose.py::test_compose_deterministic` | 两次合成逐字节相同，MAIN 与包的长度等于固定值 | 没有任何内容期望。合成结果整体变了它不知道 | 加强：加三句断言，对 `test_release_tool.py` 里的 `FROZEN_MAIN_SHA`、`FROZEN_PACKAGE_SHA` 和 Build ID 0xF9CAEA98 |
| `test_compose.py::test_compose_identity_and_chain_sites` | 镜像里的 Build ID 等于 `compute_build_id(main)` 的返回值 | 期望值来自被测函数自己。变异 G-A09 把公式改成大端后，`test_compose.py` 的 17 个慢速用例全部通过，检出它的是 `test_identity.py::test_compute_build_id_matches_base`（拿真实底座的 Build ID 当期望值）和发布工具用例（拿冻结补丁里的 Build ID 当期望值） | 保留，补一句与冻结 Build ID 的直接比较 |
| `test_pcnnp.py::test_compose_pcnnp_identity` | 三处版本字符串等于 05.01.p1 | 与 `test_compose_identity_and_chain_sites` 重复，且不涉及模型 | 合并到后者 |
| `test_pcnnp.py::test_models_table_integrity` | 三个哈希字段长度是 64 且只含十六进制字符，区间不越界 | 只查格式。表值是否正确靠 `test_models_derive_models_with_real_stock_and_reports` 和合成用例兜底 | 保留 |
| `test_rules.py::test_load_real_rules_table` | 真实对账表含 8 个指定的键，链首条目的一个期望值 | 不核对各条目的 `parties` 和 `rule`。删掉链首条目的变异 G-B01 先被合成器的覆盖检查拦下，本用例也因缺键失败 | 保留 |
| `test_release_tool.py::test_all_1920_combinations_table_complete_and_samples_verify` | 1920 个键齐全且唯一，输出哈希两两不同；3 个组合端到端对上表值 | 键集合的期望值来自生成这张表的同一个枚举函数。其余 1917 个组合的 Build ID 和 MAIN 哈希没有独立核对 | 加强：对全部 1920 个组合重算 Build ID 和 MAIN 哈希（每个约 0.15 秒） |
| `test_smoke.py::test_boot_smoke_final_package` | `owned_qemu_stopped` 为真 | 其余判断全靠 `boot_smoke()` 自己抛错。检查项下限（`MIN_CHECKS`）的逻辑没有单元测试，见 G-F01 | 加强：给 `boot_smoke` 补一个用假结果文件驱动、检查项数在 50 到 199 之间必须抛错的用例 |
| `test_smoke.py::test_execution_probe_chain_sites` 等三个带卡用例 | 循环遍历模块里的 `CHAIN_GATES`，每个名字命中不少于 1 次 | 期望值取自被测模块。把 `chain-base-handler` 从门禁里去掉（G-F02），循环跟着变短，用例照常通过 | 加强：在测试里写死六个名字 |
| `test_smoke.py` 的 22 个冒烟工具用例 | 假 QEMU 对象收到的调用序列、假结果文件的解析 | 对驱动器这类代码是合适的做法。它们证明的是冒烟工具自己可靠，不是固件可靠 | 保留，拆到单独文件 |
| `test_gui_shutter_sound.py`（第 440、543 行） | WAV 的采样率和帧数等于从被测模块导入的 `TARGET_SAMPLE_RATE` | 期望值取自被测模块。`test_gui_shutter_audio.py` 第 108 行有字面量 48000，所以变异 G-E03 仍被检出 | 加强：改用字面量 |
| `test_gui_app.py` 的帮助文案用例（`test_help_features_page_filter_and_search`、`test_help_usage_and_flash_pages_use_manifest_names_and_omit_excluded_jargon` 等） | 指定文字在帮助页里出现或不出现 | 这是文案回归，对象就是文字本身，属于有意为之。`test_gui_text_never_claims_a_fixed_device_verification_result` 扫描全部界面文字，约束「不写固定的真机验证结论」，有价值 | 保留 |
| `test_gui_app.py` 的绘制用例（`test_step_indicator_paints_antialiased_circles`、`test_zone_and_card_have_rounded_antialiased_borders`、`test_header_icons_are_drawn_in_the_text_color`、`test_disabled_primary_button_has_readable_contrast` 等） | 抓图后取样像素的颜色或圆角 | 对象是外观，与固件和构建无关。Qt 版本或字体一变就可能失败 | 保留，拆到单独文件 |
| `test_relocate.py::test_reencode_branch_roundtrip` | 往返编码后分支目标不变 | 没有越界输入的反例。变异 G-X04 去掉 26 位范围检查后没有用例检出 | 加强：补超出正负 128 MB 的反例 |
| `test_gui_companion_tools.py::test_sync_tool_file_copies_and_skips_unchanged` 等同步用例 | 同步后目标文件与源文件逐字节相同、只读目标被替换、临时文件被清理 | 没有用例让拷贝中途出错。变异 G-E04 去掉同步后的哈希复核后没有用例检出 | 加强：替换 `shutil.copyfileobj` 为写一半的假函数，核对报错和清理 |
| `test_release_tool.py::test_run_build_reuses_single_package_and_emits_on_step` | 成功路径上 7 步回调的顺序和内容 | 变异 G-D04 把第 5 步的进度提前到补丁应用之前，顺序仍是 1 到 7，没有用例检出。失败路径上界面会多显示一步 | 加强：在补丁校验失败的路径上核对回调序列止于第 4 步 |
| `test_cardwav_harvest.py::test_cardwav_upstream_verify_passes` | 没有断言，只靠 `run_tool` 在退出码非零时抛错 | 另有一个未使用的变量 `layer_pkg` | 加强：断言校验输出 |
| `test_nfp_parity.py::test_nfp_reference_build_sha` | 参考包的 SHA-256 等于固定值 | 是必要的固定值检查 | 保留 |
| `test_stringids.py::test_assert_new_ids_accepts_the_chosen_ids` | 没有断言，只要求不抛错 | 作为「合法输入不被误拒」的反向对照可以接受 | 保留 |
| `test_fixtures.py::test_tool_env_paths_contain_both_llvm_dirs` | `source tools/env.sh` 后 PATH 含两个 LLVM 目录 | 是环境前提检查 | 保留 |

## 9. 可维护性问题

### 9.1 重复的辅助代码

- 分支目标解码函数写了四遍：`test_chain.py` 第 318 行的 `_bt`、`test_liveguard.py` 第 53 行的 `_bt`、`test_spaf_defaults.py` 第 84 行的 `_branch_target`、`test_relocate.py` 第 276 行的 `_bt`。`test_nraw.py`、`test_compose.py`、`test_menus.py` 里还有内联的同样计算。
- `VA_BASE = 0x40160000` 作为字面量出现在 14 个测试文件里。`src/z8aio/` 里同一个常量也分散在多个模块。
- 取合成结果的夹具写了六份（见 3.2 第 6 项）。`base_main` 夹具写了三份（`test_identity.py`、`test_nraw.py`、`test_nfp_parity.py`）。`test_menus.py` 直接 `from test_chain import _build_pipeline`，两个文件因此耦合，`test_chain.py` 不能单独改名或拆分。
- unicorn 的初始化（映射 0x40000000 起 256 MB、写镜像、设栈和 LR）在 `test_chain.py`（2 处）、`test_nraw.py`、`test_spaf_defaults.py`（3 处）、`test_liveguard.py`（2 处）、`test_menus.py` 里各写一遍。
- SHA-256 辅助函数写了三遍（`test_base.py` 的 `_sha256`、`test_smoke.py` 的 `_sha256_file`、`test_pcnnp.py` 的 `_sha`）。
- 单写者白名单有两份：`src/z8aio/compose.py` 的 `SANCTIONED_MULTI_WRITERS`（11 项）和 `tests/test_compose.py` 第 148 行起手工列的同一条地址清单。两份之间没有一致性用例。新增一条合法的双写者必须同时改两处，漏一处表现为测试失败，错误信息不会指向另一处。
- 冻结常量有两份：`tests/test_release_tool.py` 第 38 行起和 `tests/test_gui_controller.py` 各自定义 `FROZEN_PACKAGE_SHA` 等。

建议把上面这些放进 `tests/` 下的一个助手模块（例如 `tests/support/firmware.py`、`tests/support/emu.py`），合成结果改成会话级夹具。

### 9.2 过长的测试文件

| 文件 | 行数 | 用例数 | 混在一起的内容 |
| --- | --- | --- | --- |
| `test_gui_app.py` | 5942 | 161 | 主题与调色板、7 类控件的绘制、主窗口状态机、生成流程、关闭竞态、帮助窗口与许可对话框、配套工具视图与同步、`__main__` 入口、`--verify-bundle` 自检、页面栈尺寸策略 |
| `test_release_tool.py` | 2295 | 94 | 清单解析、补丁编码与解码、流式应用、构建与校验流程、命令行、套件组装、文档哈希、原子写、组合表 |
| `test_gui_data.py` | 1456 | 69 | 数据目录打包、资源定位、Nuitka 暂存、许可清单、README 与用户指南的文字、`build_gui_exe.ps1` 与 `build_ffmpeg_slim.py` 的文字 |
| `test_smoke.py` | 1358 | 28 | 冒烟工具自身的 22 个用例和 6 个 QEMU 用例 |

过长的直接代价是定位困难，以及单进程用时拉长：`test_release_tool.py` 一个进程 154 秒，`test_compose.py` 118 秒，并行只能在文件之间进行。本组实验按用例耗时把文件切成多块并行，才把一轮压到 2 分钟；仓库自带的 `pyproject.toml` 没有装 xdist，也没有任何分片设置。

建议按模块拆分：`test_gui_app.py` 至少拆成主题、控件、主窗口、帮助窗口、配套工具、入口与自检六个文件；`test_release_tool.py` 拆成清单、补丁编码、流程、命令行与套件、文档五个文件；`test_smoke.py` 拆成冒烟工具单元测试和 QEMU 用例两个文件。

### 9.3 依赖开发机产物和特定路径

| 依赖 | 谁用到 | 新克隆上的表现 |
| --- | --- | --- |
| `build/aio/Z_8_AIO_0501p1.patch`（gitignored，由 `scripts/build_release_patch.py` 生成） | `test_release_tool.py` 里 24 个非慢速用例（主审计组给的数字，本组核对其 `PATCH_PATH` 引用）、`test_gui_controller.py::test_generate_with_real_inputs`、套件组装用例 | `FileNotFoundError`，24 个失败加 8 个夹具错误，与主审计组日志 `pytest-nonslow.log` 一致 |
| `build/inputs/stock_main.bi` | `test_release_tool.py` 第 438 行直接读 | 文件不存在时失败，不走 `ensure_stock_main()` |
| `build/inputs/key.json` | `test_compose.py::test_compose_independent_envelope_decode` | 缺失时现场重新生成，需要四机型原厂包 |
| `build/base-r32/`、`build/cardwav-ref/`、`build/nfp-ref/` | 几乎所有合成类测试 | 缺失时重新构建，需要两套 clang、LLVM 19 和 Windows 字体；全新构建的时间不在慢速标记的约定里（`test_base.py` 的模块字符串写约半分钟） |
| `build/cards/*.raw`（符号链接指向 `/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/build/cards`，在仓库外） | `test_smoke.py` 的 V3、V3b、V3c、V5 | `missing template card` |
| `z8-qemu/.local/firmware/*.bin` | 全部真实数据测试 | 用户自备，缺失即失败 |
| 当前工作目录 | `test_rules.py` 第 71 行 `Path("rules/reconciliation.json")` | 不在仓库根目录运行 pytest 时失败 |

`test_release_tool.py` 的模块字符串写明「缺文件即失败，不跳过」是仓库约定。本组不建议改成跳过，但建议夹具在文件缺失时给出一句生成命令，并把补丁生成纳入一条慢速用例，否则「补丁等于合成结果」这一环没有任何测试。

### 9.4 跳过和条件执行

- `test_gui_app.py`（161 个用例）和 `test_gui_shutter_sound.py`（21 个用例）开头是 `pytest.importorskip("PySide6.QtWidgets")`。项目环境（`pyproject.toml` 的依赖）不含 PySide6，所以 `uv run pytest` 的默认运行会整体跳过这 182 个用例。提交 `80b27584e1` 记录的全量运行是「490 通过、3 跳过」，跳过的正是这两个文件和 1 个 Windows 用例。只有显式加 `--with PySide6-Essentials` 才会执行它们。
- `test_gui_shutter_audio.py` 有 8 处运行期 `pytest.skip`，条件是系统没有 FFmpeg、FFmpeg 不能编码某种格式、精简版 FFmpeg 未构建。这些用例是否真的跑了取决于机器，报告里看不出来。
- `test_gui_controller.py` 第 166 行和 `test_smoke.py` 第 836 行有「Windows 符号链接需要开发者模式」的跳过，`test_gui_companion_tools.py` 第 26 行和 `test_gui_controller.py` 第 38 行有只在 POSIX 运行的条件，`test_release_tool.py` 第 1684 行有一处平台条件跳过，`test_gui_app.py` 第 1720 行有「offscreen 平台没有字体数据库」的跳过。
- 唯一的 Windows 专用用例 `test_windows_bundled_slim_ffmpeg_decodes_mp3_smoke` 验证内嵌 FFmpeg 能解 MP3。Linux 上不跑，所以内嵌 FFmpeg 的实际行为在本次审计里没有自动化证据。

### 9.5 时间敏感的断言

- `test_gui_app.py` 第 4508 行 `assert held_ms < 80 + 500`：按钮忙碌时间的上限是 580 毫秒，主机卡顿时会超。第 4793 行只断言下限。
- `test_gui_app.py` 的 `_wait_until` 超时是 5 秒（第 513 行），`test_gui_shutter_sound.py` 的四处超时是 3 秒（第 694、711、737、818 行），转圈动画的等待是 0.6 秒（第 682 行）。
- 三轮基线（其中两轮在 20 个并行进程的负载下）这些用例都没有失败。变异实验的 53 轮里没有出现超时类失败。
- QEMU 冒烟的检查项数按墙钟计。`test_boot_smoke_final_package` 只断言 `owned_qemu_stopped`，其余全靠 `boot_smoke()` 自己抛错。提交 `80b27584e1` 记录过一次失败：主机被占用时 120 秒窗口内只记录到 57 项检查，低于下限 200。这是已知的、由负载引起的失败，文档建议对照同一轮里前后其他冒烟的项数。

### 9.6 静态检查

`uv run ruff check tests` 报 8 条：`test_cardwav_harvest.py` 第 67 行未使用变量 `layer_pkg`，`test_cwburst.py` 导入顺序和未使用的 `dataclasses`、多余的 `range` 起点参数，`test_extbank.py` 导入顺序和未使用的解包变量，`test_nfp_parity.py` 导入顺序和未使用的 `NFP_PARITY_DOC`。6 条可以用 `--fix` 自动修。

## 10. 问题条目

本组的问题都是测试缺口和可维护性问题，没有发现实现在当前提交上有错误。严重程度按「缺口放过的最坏合理情形」给：能让固件行为回归不被发现的记 P2，其余记 P3 或 P4。「涉及固件版本及 Build ID」一栏的值取自 `release-manifest.json`：固件 05.01.p1，Build ID 0xF9CAEA98，底座 Build ID 0x97D1176C。

### AUDIT-G-01

- 严重程度：P2
- 所属模块：测试系统（合成器与发布流程的衔接）
- 受影响文件：`tests/test_compose.py`、`tests/test_release_tool.py`、`scripts/build_release_patch.py`
- 受影响提交：3d6dd44、f5efb16、6b58867（补丁生成脚本的三个提交）；`tests/test_compose.py` 在范围内有 15 个提交
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无（整个 MAIN 与升级包）
- 问题描述：合成器的输出在仓库里没有一个期望哈希。`compose()` 的 MAIN 和升级包只与「自己再跑一次」比较，冻结哈希 `FROZEN_MAIN_SHA`、`FROZEN_PACKAGE_SHA` 只用在「冻结补丁应用到原厂包」这条路径上。两者相等靠 `scripts/build_release_patch.py` 从合成结果生成补丁，而这个脚本没有任何用例。
- 独立核验过程：读 `tests/test_compose.py` 第 56 行到 63 行和 `tests/test_release_tool.py` 第 859 行到 891 行；全仓库搜索 `FROZEN_MAIN_SHA` 和 `main.main` 的引用；变异 G-A14 让 cwburst 跳板的指令字变了，合成 MAIN 随之改变，672 个用例里没有一个因此失败。
- 实际代码或机器指令证据：`assert r2.main.read_bytes() == composed["main"]`，`assert len(composed["main"]) == EXPECTED_MAIN_LEN`。主审计组在 `audit-verification.md` 第 2 节人工核对过合成结果等于 `8bfb5523…` 和 `1abff5b6…`，仓库里没有对应的断言。
- 根本原因：冻结常量写在发布工具的测试里，合成器的测试没有引用它们；补丁生成被当成开发机上的手工步骤。
- 触发条件：任何人改动 `src/z8aio/` 下参与合成的代码，且改动没有触发构建期自检，也没有被逐项断言覆盖。
- 实际影响：合成结果偏离已发布补丁时测试全绿。用户拿到的冻结补丁与源码不再是同一个人工核对过的对应关系。
- 是否可能影响刷机或设备安全：间接影响。错误要进入用户手里的包，还需要维护者重新生成并发布补丁。
- 目前测试是否能够发现：不能。
- 修复建议：把冻结常量挪到一个共享的测试数据模块；`test_compose_deterministic` 加三句断言（MAIN 的 SHA-256、升级包的 SHA-256、Build ID 等于冻结值）；加一个慢速用例运行 `build_release_patch.py`，比较它写出的补丁、`model-combinations.json` 和 `release-manifest.json` 与被跟踪文件逐字节相同。
- 修复后需要增加的测试：上面三句断言；补丁生成脚本的端到端用例。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-02

- 严重程度：P2
- 所属模块：测试系统（三方链）
- 受影响文件：`tests/test_chain.py`、`src/z8aio/chain.py`
- 受影响提交：d649e3e（链与执行用例一起进入范围）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：链跳板 0x40A35000（`shim_va = plan.arena[1] + 0x2000`，本提交下为 0x40A35000），链首 0x4032E130，fenestra 处理器 0x401EC618
- 问题描述：链的解栈跳板负责恢复调用方的被调方保存寄存器 x19 到 x23 和 x29、x30。现有用例只核对进入 fenestra 处理器时的 x0 到 x3 和 sp，以及跳板的助记符序列。对调两组 `ldp` 的栈偏移后没有任何用例失败。
- 独立核验过程：变异 G-X03；补充实验 `build/audit-mutants/exp_x03.py`：给 x19 到 x23 设哨兵值，从 0x4032E130 起跑到 fenestra 处理器入口，比较寄存器。基线镜像五个寄存器都等于入口值；变异镜像里 sp 和 x0 到 x3 仍正确，x19 得到原 x21，x20 得到原 x22，x21 得到原 x19，x22 得到原 x20。
- 实际代码或机器指令证据：`chain.py` 第 197 行到 198 行 `_ldp("x20", "x19", 0x20)`、`_ldp("x22", "x21", 0x10)`；`tests/test_chain.py` 第 237 行到 248 行只比助记符，第 275 行到 315 行只取 `sp, x0, x1, x2, x3`。
- 根本原因：执行用例的作者把「栈与参数等于链入口状态」当作落空路径的全部要求，没有把被调方保存寄存器列进去。
- 触发条件：跳板的寄存器或偏移写错，助记符序列不变。
- 实际影响：落空路径是全部非 spaf 文本查询的必经之路。寄存器恢复错了，调用方在函数返回后拿到调换过的 x19 到 x22。当前实现正确，但回归不会被测试发现。
- 是否可能影响刷机或设备安全：潜在的稳定性风险（系统不稳定），当前未触发。
- 目前测试是否能够发现：不能。
- 修复建议：`test_chain_execution_miss_path_state_at_fenestra` 给 x19 到 x23 和 x29、x30 设哨兵值并在处理器入口核对；`test_chain_shim_decoding` 改为逐条比较完整操作数。
- 修复后需要增加的测试：上面两处改动；对命中路径（spaf 入口）做同样的核对。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-03

- 严重程度：P2
- 所属模块：测试系统（card-wav 连拍修复）
- 受影响文件：`tests/test_cwburst.py`、`tests/test_compose.py`、`src/z8aio/cwburst.py`
- 受影响提交：afe6c23
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：跳板 0x40A38200、0x40A38240、0x40A38280；补丁位 0x44F6C3D8、0x44F6C44C、0x44F6C454、0x40F9D00C、0x40F9D06C；原厂分派器 0x40F9CEAC
- 问题描述：cwburst 的三段跳板没有任何执行用例。`test_cwburst.py` 的 8 个用例全部用合成镜像核对前像、补丁字和字节长度。`test_kind_gate_semantics` 在 Python 里重写门逻辑，不执行跳板。两个语义变异都未检出：尾段释放跳板的 `cbnz` 改成 `cbz`（G-A13），kind 门命中集合后不把 x8 置 6（G-A14）。
- 独立核验过程：变异 G-A13、G-A14、G-A02；读 `tests/test_cwburst.py` 全文；`test_shim_disassembly_roundtrip` 的文档字符串写「篡改一条指令即失败」，用例体只有两句长度断言。`test_mask_matches_native_dispatch` 的文档字符串写「与原厂分派逐位一致」，实际没有读固件。
- 实际代码或机器指令证据：`cwburst.py` 第 175 行 `_MOV_X8_6`、第 215 行 `_cbnz_w(10, 6 * 4)`；`_disasm_assert` 的期望列表与指令常量在同一个模块里，一起改就一起通过。
- 根本原因：连拍修复进入仓库时只带了结构测试；`test_liveguard.py` 的差分执行写法没有推广到这一层。
- 触发条件：跳板的编码或逻辑写错且反汇编期望同步改动，或逻辑改动不改变指令条数。
- 实际影响：连拍修复整体失效或释放逻辑反转时，构建与全部测试照常通过。z8-qemu 冒烟不触发拍照和编码路径（C 组 AUDIT-C-01），所以连拍路径没有任何自动化手段覆盖。
- 是否可能影响刷机或设备安全：不影响刷机。影响拍摄功能（连拍时自定义快门声不接管或尾段重复播放）。
- 目前测试是否能够发现：不能。
- 修复建议：照 `test_liveguard.py` 的写法补三条执行用例：从两道 kind 门起跑，对 0 到 40 的 kind 核对标志位与 `cmp x8,#6` 等价；从 0x40F9D06C 起跑，对 `cxx_enabled` 与 `cxx_release` 的四种组合核对写入；把 `test_kind_gate_semantics` 合并进掩码用例并改成从合成镜像解码 0x40F9CEAC、0x40F9CEB0 两条指令。
- 修复后需要增加的测试：上面三条；掩码与原厂分派器的逐位比较。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-04

- 严重程度：P3
- 所属模块：测试系统（启动拷贝终点）
- 受影响文件：`tests/test_compose.py`、`src/z8aio/compose.py`
- 受影响提交：d649e3e
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：0x41184D8C（拷贝终点位点）
- 问题描述：`assert_copy_end` 只在拷贝终点低于最高单元地址时报错，等于时允许。`test_copy_end_assertion_rejects_short_extent` 测了高于和低于，没有测等于。把 `<` 改成 `<=` 的变异 G-B05 没有用例检出。
- 独立核验过程：变异 G-B05；读 `tests/test_compose.py` 第 528 行到 538 行。
- 实际代码或机器指令证据：`compose.py` 第 244 行 `if copy_end < top:`；用例里只有 `0x40C00000` 对 `0x40A380C0`（通过）和 `0x40A00000` 对 `0x40A37024`（报错）两组。
- 根本原因：边界用例漏了一侧。
- 触发条件：比较符被误改。
- 实际影响：拷贝终点正好等于单元最高地址的合法布局被构建期拒绝，或者反向的错误被放过。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：加一组「拷贝终点等于 tops 的最大值时必须通过」的断言。
- 修复后需要增加的测试：同上。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-05

- 严重程度：P3
- 所属模块：测试系统（分支重编码）
- 受影响文件：`tests/test_relocate.py`、`src/z8aio/relocate.py`
- 受影响提交：8a6b9b3
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无（所有经 `reencode_branch` 重编码的分支）
- 问题描述：`reencode_branch` 对 26 位偏移的范围和对齐检查没有反例用例。`test_reencode_branch_roundtrip` 只做往返。去掉检查的变异 G-X04 没有用例检出。spaf_defaults 和 liveguard 里 19 位编码辅助函数的同类检查是有边界用例的。
- 独立核验过程：变异 G-X04；读 `tests/test_relocate.py` 第 70 行到 73 行。
- 实际代码或机器指令证据：`relocate.py` 第 52 行到 53 行；用例体是 `assert reencode_branch(w, pc, tgt) == w` 形式的往返。
- 根本原因：范围检查是在加固时加的，测试没有跟上。
- 触发条件：检查被删或被改。
- 实际影响：跳板地址落出范围时静默截断成错误地址。审计计划重点关注第 2 项「分支范围」会少一道构建期防线。
- 是否可能影响刷机或设备安全：间接。
- 目前测试是否能够发现：不能。
- 修复建议：补三条反例：偏移不是 4 的倍数、超过正 128 MB、超过负 128 MB，以及非分支指令。
- 修复后需要增加的测试：同上。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-06

- 严重程度：P3
- 所属模块：测试系统（发布工具的身份读校验）
- 受影响文件：`tests/test_release_tool.py`、`src/z8aio/release.py`
- 受影响提交：3d6dd44、6b58867
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：0x410129FC、0x4164AA90、0x44F64954、0x401FE060、模块末尾 13 字节
- 问题描述：`verify_main_identity` 的 Build ID 读校验、尾横幅读校验，以及 `_apply_models` 的 `models.main.sha256` 校验，去掉后没有任何用例失败（G-D01、G-D02、G-D07）。它们在流程里排在整镜像哈希或 Build ID 校验之后，只有「补丁、清单、组合表互相自洽但身份字节错误」的输入才会走到它们，而现有用例只覆盖公共版本一处。
- 独立核验过程：三个变异；读 `release.py` 第 366 行到 434 行、第 1093 行；`test_run_build_rejects_foreign_version_patch` 只篡改公共版本。
- 实际代码或机器指令证据：`if stored_bid != computed_bid or stored_bid != target_bid:` 改成 `if False:` 后 672 个用例全部通过。
- 根本原因：读校验是纵深防御，写测试时没有为每一处单独构造「只有它能拦」的输入。
- 触发条件：开发侧产出的冻结文件自洽但身份错误。
- 实际影响：用户侧工具不会拒绝身份错误的固件。当前冻结文件经主审计组核对是对的。
- 是否可能影响刷机或设备安全：间接（错误固件发布链路上少一道用户侧防线）。
- 目前测试是否能够发现：不能。
- 修复建议：照 `test_readback_catches_structural_corruption` 的做法，分别伪造运行时身份、尾横幅、Build ID 字段，并把清单和组合表的哈希改成与伪造结果一致，断言 `run_build` 和 `run_verify` 以对应的检查项失败。
- 修复后需要增加的测试：上面三组。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-07

- 严重程度：P3
- 所属模块：测试系统（开发侧发布脚本）
- 受影响文件：`scripts/build_release_patch.py`、`tests/test_release_tool.py`
- 受影响提交：3d6dd44、f5efb16、6b58867
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：`build_release_patch.py` 没有任何用例。第 263 行 `device_verified` 的缺省值 True 改成 False 没有用例发现（G-D03）。它生成的 `build/aio/Z_8_AIO_0501p1.patch` 是 `tests/test_release_tool.py` 里 24 个非慢速用例、`test_generate_with_real_inputs` 和套件组装用例的输入，这个产物不入库，新克隆上这些用例直接失败，失败信息只说文件不存在。
- 独立核验过程：变异 G-D03；全仓库搜索对该脚本的引用；主审计组日志 `pytest-nonslow.log` 里 16 个失败加 8 个错误。`tests/test_gui_controller.py` 第 25 行和 `tests/test_release_tool.py` 第 29 行的 `PATCH_PATH`。
- 实际代码或机器指令证据：`"device_verified": raw_manifest.get("device_verified", True),`；测试里对 `device_verified` 的用例都是读取端或界面端。
- 根本原因：脚本被当作维护者的手工工具，没有被纳入测试对象。
- 触发条件：脚本逻辑改动；或在没有产物的机器上跑非慢速测试。
- 实际影响：D 组 AUDIT-D-01 的缺省值问题没有任何测试约束。新克隆或持续集成上 24 个用例失败。
- 是否可能影响刷机或设备安全：间接（清单的验证状态）。
- 目前测试是否能够发现：不能。
- 修复建议：夹具在补丁缺失时给出一句生成命令；加一个慢速用例运行脚本并核对输出（与 AUDIT-G-01 共用）；把 `device_verified` 的缺省值改成必须显式给出，或加用例固定缺省行为。
- 修复后需要增加的测试：脚本端到端用例；缺省值用例。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-08

- 严重程度：P3
- 所属模块：测试系统（发布工具的进度回调）
- 受影响文件：`tests/test_release_tool.py`、`tests/test_gui_controller.py`、`src/z8aio/release.py`
- 受影响提交：3d6dd44
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：`run_build` 的 `on_step` 回调只在成功路径上被核对顺序。把第 5 步的进度提前到补丁应用之前发出（G-D04）没有用例发现。界面的步骤文字完全依赖这个回调。
- 独立核验过程：变异 G-D04；读 `tests/test_release_tool.py` 第 1972 行到 2019 行；`tests/test_gui_controller.py` 的生成失败用例都用假的 `run_build`。
- 实际代码或机器指令证据：`release.py` 第 1144 行到 1146 行；`expected_steps` 只在 `rc == 0` 的两次构建上比较。
- 根本原因：进度时序没有被当作需要验证的行为。
- 触发条件：步骤发出的位置被挪动。
- 实际影响：失败时界面显示的进度与实际执行不符，用户看到「写入对焦优化模型」后被告知补丁错误。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：在补丁校验失败、模型校验失败两条路径上核对回调序列分别止于第 4 步和第 5 步。
- 修复后需要增加的测试：同上。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-09

- 严重程度：P3
- 所属模块：测试系统（QEMU 冒烟工具）
- 受影响文件：`tests/test_smoke.py`、`src/z8aio/smoke.py`
- 受影响提交：934dea8 等范围内 6 个提交
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：`PROBE_SITES` 里的链位点；`CHAIN_GATES` 对应的 6 个名字
- 问题描述：冒烟用例的期望值取自被测模块。`MIN_CHECKS` 由 200 改成 50（G-F01）、`CHAIN_GATES` 去掉一级（G-F02）后，22 个冒烟工具单元用例全部通过。`test_boot_smoke_final_package` 只断言 `owned_qemu_stopped`，其余靠 `boot_smoke()` 自己抛错。
- 独立核验过程：两个变异；读 `tests/test_smoke.py` 第 1077 行到 1093 行及三个带卡用例。本组没有运行 6 个 QEMU 用例，它们能否检出属于未验证。
- 实际代码或机器指令证据：`for name in CHAIN_GATES:`（第 1091、1126、1161、1196 行，`CHAIN_GATES` 从 `z8aio.smoke` 导入）；`smoke.py` 第 215 行的下限判断没有任何单元测试。
- 根本原因：用例与实现共用常量。
- 触发条件：门禁常量被改小或删项。
- 实际影响：链上少一级没有执行、或引导只走了四分之一，冒烟照样通过。提交 `80b27584e1` 记录的「57 项检查」那次失败就是靠这个下限拦下的。
- 是否可能影响刷机或设备安全：间接（冒烟是发布前最后一道自动化检查）。
- 目前测试是否能够发现：不能（QEMU 用例未验证）。
- 修复建议：在测试里写死六个门禁名字；给 `boot_smoke` 补一个用假结果文件驱动的用例，检查项数在 50 到 199 之间必须抛 `below reference floor`。
- 修复后需要增加的测试：同上。
- 验证状态：部分验证（单元用例已验证不检出；QEMU 用例未运行）
- 结论置信度：中

### AUDIT-G-10

- 严重程度：P3
- 所属模块：测试系统（配套工具同步）
- 受影响文件：`tests/test_gui_companion_tools.py`、`src/z8aio_gui/companion_tools.py`
- 受影响提交：69aef66 等范围内 12 个提交
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：无
- 问题描述：`sync_tool_file` 在拷贝完成后对比临时文件与源文件的 SHA-256。去掉这一步（G-E04）没有任何用例发现。
- 独立核验过程：变异 G-E04；读 `tests/test_gui_companion_tools.py` 第 195 行到 373 行，现有用例覆盖正常拷贝、跳过未变文件、替换损坏或只读目标、重解析点拒绝、源目录与目标非法、替换出错时清理临时文件。
- 实际代码或机器指令证据：`companion_tools.py` 第 339 行 `if tmp_sha256 != src_sha256:` 改成 `if False:` 后 672 个用例全部通过。
- 根本原因：没有用例让拷贝过程本身产生错误的数据。
- 触发条件：磁盘写入不完整而系统调用没有报错。
- 实际影响：缓存目录里留下损坏的工具文件并被打开。期望哈希在同步前后另有核对，用户可以手动删除缓存恢复。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：用 `monkeypatch` 把 `shutil.copyfileobj` 换成只写前一半的假函数，断言抛 `CompanionToolError` 且临时文件被清理。
- 修复后需要增加的测试：同上。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-11

- 严重程度：P3
- 所属模块：测试系统（GUI 测试的运行方式）
- 受影响文件：`tests/test_gui_app.py`、`tests/test_gui_shutter_sound.py`、`pyproject.toml`
- 受影响提交：范围内引入这两个文件的提交
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：无
- 问题描述：两个最大的 GUI 测试文件开头是 `pytest.importorskip("PySide6.QtWidgets")`。项目依赖里没有 PySide6，所以默认的 `uv run pytest` 整体跳过 182 个用例（161 加 21）。提交 `80b27584e1` 记录的全量运行是「490 通过、3 跳过」，跳过的就是它们。
- 独立核验过程：读两个文件的第 28 行和第 21 行；`pyproject.toml` 的依赖列表；`pytest --collect-only` 不带 PySide6 收集 496 个，带 PySide6 的 GUI 文件收集 327 个。
- 实际代码或机器指令证据：`pytest.importorskip("PySide6.QtWidgets", reason="需要 PySide6（构建环境依赖）")`。
- 根本原因：PySide6 只装在构建环境里，测试运行说明分散在文档中。
- 触发条件：任何人按默认命令跑测试。
- 实际影响：主窗口、关闭竞态、剪辑窗口的 182 个用例在常规运行里不执行，报告里只有两个「跳过」。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：把 PySide6 加进 dev 依赖组，或在 `pyproject.toml` 里加一个 pytest 选项使默认运行报错；至少在 README 的测试命令里固定写出 `--with PySide6-Essentials`。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-12

- 严重程度：P3
- 所属模块：测试系统（单写者用例的资源占用）
- 受影响文件：`tests/test_compose.py`
- 受影响提交：范围内 15 个提交
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：无
- 问题描述：`test_compose_audit_single_writer_and_coverage` 用 Python 字典给 fenestra 差异的每个字节建一个集合，进程峰值内存 3.6 GB，基线里 60.6 秒（16 个并行作业下），本组重跑时作业用时 184 秒。本组实验中它所在的进程两次段错误，栈顶都是垃圾回收。合成器自己早已改用 numpy 面板记账。
- 独立核验过程：基线里该用例 60.6 秒；`ps` 见到该进程常驻内存 3.6 GB；变异运行中 `slow:tests/test_compose.py#2` 在 G-C01 和 G-A10 下退出码 139；`/usr/bin/time -v` 测得单次合成峰值 2.09 GB。
- 实际代码或机器指令证据：`tests/test_compose.py` 第 137 行到 150 行两层 `for` 加 `owners.setdefault(i, set()).add(...)`。
- 根本原因：合成器优化内存时测试没有同步。
- 触发条件：并行运行测试或内存紧张的机器。
- 实际影响：慢速套件的内存峰值和用时主要来自这里；内存紧张时进程崩溃，表现为无法解释的失败。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：改用与 `audit_applied` 相同的 numpy 面板方法，或直接复用其结果并只保留测试侧独立的白名单。
- 修复后需要增加的测试：不适用。
- 验证状态：部分验证（内存和用时已测；段错误的根因未查明）
- 结论置信度：中

### AUDIT-G-13

- 严重程度：P3
- 所属模块：测试系统（表面值用例）
- 受影响文件：`tests/test_cwburst.py`、`tests/test_chain.py`、`tests/test_gui_shutter_sound.py`、`tests/test_compose.py`
- 受影响提交：afe6c23、d649e3e
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：0x40A38200 起三段跳板；链跳板
- 问题描述：几条用例的文档字符串或名称承诺的检查比实际做的多：`test_shim_disasm_roundtrip` 只查长度；`test_mask_matches_native_dispatch` 没有读固件；`test_kind_gate_semantics` 不执行跳板；`test_chain_shim_decoding` 不比操作数；`test_gui_shutter_sound.py` 第 440、543 行的采样率期望取自被测模块；`test_compose_identity_and_chain_sites` 的 Build ID 期望取自被测函数（变异 G-A09 下 `test_compose.py` 17 个慢速用例全部通过）。
- 独立核验过程：逐条阅读；变异 G-A02、G-A09、G-X03。
- 实际代码或机器指令证据：见第 8 节的表。
- 根本原因：先写检查再补文档，或反之；期望值图省事从被测模块导入。
- 触发条件：读测试的人按文档字符串理解覆盖范围。
- 实际影响：覆盖范围被高估。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：按第 8 节的「结论」一栏逐条处理。
- 修复后需要增加的测试：见第 8 节。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-14

- 严重程度：P3
- 所属模块：测试系统（模型组合）
- 受影响文件：`tests/test_release_tool.py`、`tests/test_models.py`、`tests/test_pcnnp.py`
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：7 类模型的记录区间（见 `src/z8aio/pcnnp.py` 的 `CATEGORIES` 和 `src/z8aio/qdata.py` 的 `CATEGORIES`）
- 问题描述：1920 个组合只有 3 个做了端到端核对，键集合的期望值来自生成这张表的同一个枚举函数。非默认选择下没有用例逐类核对载荷位置。`models.DEFAULT_SELECTION`（GUI 的「默认」）与发布默认之间只有一句 `combination_key(None)` 的字面值比较，改掉 744 一项的变异 G-C04 只被 `test_gui_app.py` 的一个用例检出。
- 独立核验过程：读 `tests/test_release_tool.py` 第 2243 行到 2288 行；`tests/test_models.py` 第 60 行到 75 行；变异 G-C04。
- 实际代码或机器指令证据：`samples = [None, 全 stock, 一个自定义]`；`expected_keys = {combination_key(sel) for sel in iter_all_selections()}`。
- 根本原因：全量核对被认为太慢，没有评估只重算 Build ID 和 MAIN 哈希的代价。
- 触发条件：组合表生成脚本写错部分表值；GUI 默认选择与发布默认不一致。
- 实际影响：部分组合的输出与表不符时只有用户遇到才暴露；界面「恢复默认」可能生成非默认固件。
- 是否可能影响刷机或设备安全：间接。
- 目前测试是否能够发现：部分（键完整性、唯一性能；表值只有 3 个样本）。
- 修复建议：加一个慢速用例对全部 1920 个组合重算 Build ID 和 MAIN 哈希（每个约 0.15 秒）；`test_models.py` 加 `DEFAULT_SELECTION == {k: c.default_variant}` 和「默认组合键等于清单的 default」两句断言；对一个自定义选择逐类核对载荷位置。
- 修复后需要增加的测试：同上三条。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-G-15

- 严重程度：P4
- 所属模块：测试系统（可维护性）
- 受影响文件：`tests/` 全部
- 受影响提交：不逐一列出
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：无
- 问题描述：见第 9 节：辅助代码重复、四个过长的文件、依赖开发机产物、默认运行跳过 GUI 用例、时间敏感断言、ruff 8 条告警、`WriteSet.apply` 是没有调用方的代码却被两条用例测试（变异 G-X05 只被它们检出）。
- 独立核验过程：第 9 节列出的命令和行号。
- 实际代码或机器指令证据：第 9 节。
- 根本原因：测试随功能快速累加，没有回头整理。
- 触发条件：不适用。
- 实际影响：定位困难、运行慢、新机器上失败。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：第 3.2 节和第 9 节的建议。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证
- 结论置信度：高

## 11. 跨模块依赖

- A 组（ARM64 与 Hook）：本组只证明 cwburst 三段跳板和链跳板的寄存器恢复没有测试覆盖。这些跳板的实现是否正确以 A 组结论为准。`cwburst.py` 文档字符串里「x8、x9、x10 在两个位点之后都是死寄存器」是假设，本组没有做反汇编核验。
- B 组（补丁整合）：AUDIT-B-03 的检出用例已确认，是 `tests/test_compose.py::test_compose_identity_and_chain_sites`，慢速。`compose.py` 的 `SANCTIONED_MULTI_WRITERS` 与 `tests/test_compose.py` 第 148 行起的白名单是两份手工维护的清单。
- D 组（模型）：AUDIT-D-01（`device_verified` 缺省值）和 AUDIT-D-03（脚本分三步落盘）都落在没有任何测试的 `scripts/build_release_patch.py` 里。1920 组合表的表值只靠这个脚本保证，测试只核对 3 个样本。
- E 组（构建与发布）：`release.py` 的身份读校验（G-D01、G-D02）、`models.main.sha256`（G-D07）和 `output.collision`（G-D06，只有 1 个用例）的测试覆盖情况见 AUDIT-G-06。原子写去掉后的 3 个检出用例是 `test_atomic_write_bytes_uses_unique_temp_and_fsync`、`test_cli_environment_error_returns_clean_code`、`test_failure_report_contains_fail_entry`。
- F 组（GUI 与附加工具）：`sync_tool_file` 的哈希复核（AUDIT-G-10）；界面到 `run_build` 的选择字典只有两段各自的 Mock 用例（见 6.4）；编译后 EXE 的行为没有任何自动化用例，F 组若发现 EXE 专有问题，测试侧没有对应防线。
- 主审计组：
  - 实验期间的环境异常（2.6 节）：5 次 pytest 进程段错误，20 个作业出现与本组变异无关的确定性校验失败，重跑全部通过。其它组若在满载时得到过哈希或 CRC 不符的结果，建议在空闲时复核。
  - `build/aio/Z_8_AIO_0501p1.patch` 是 24 个非慢速用例的输入（AUDIT-G-07）。
  - `tests/test_smoke.py` 的 6 个 QEMU 用例本组没有运行，`smoke.py` 的两个变异能否被它们检出未知。
  - 主审计组日志 `qemu-menu-walk-nocard.log` 里把 `card` 传成 `None` 调用 `menu_walk_smoke()` 时抛的是 `TypeError`（`smoke.py` 第 399 行 `_validate_card` 里的 `Path(card)`），而 `boot_smoke` 与 `execution_probe` 对非法卡抛的是 `ValueError`。`menu_walk_smoke` 的签名要求 `card` 必填，所以这不是功能缺陷，只是报错类型不统一，`tests/test_smoke.py` 也没有覆盖 `None`。

## 12. 未验证事项

| 事项 | 现状 | 缺少的条件 |
| --- | --- | --- |
| QEMU 冒烟用例对 `smoke.py` 两个变异的检出 | 本组按约束没有运行 `tests/test_smoke.py` 的 6 个慢速用例 | 运行 QEMU 并做界面按键的许可 |
| 真机行为 | 主体侦测首次初始化、设置持久化、银行切换、连拍、Live Photo、异常退出、拔卡都没有自动化用例 | 真机 |
| 编译后 EXE | 没有运行 EXE 的用例，内嵌 FFmpeg 的用例在 Linux 上跳过 | Windows 构建环境 |
| 环境异常的根因 | 单独重跑都没有复现，原因未查明 | 在受控负载下重复并抓取崩溃现场 |
| cwburst 跳板之后的代码是否读 x8 到 x10 | 本组没有核验这个假设 | A 组的反汇编结论 |
| GUI 两个大模块的覆盖 | `app.py`（1393 行）和 `shutter_sound.py`（2005 行）没有任何变异落在它们身上，5 个 GUI 变异都在 `model_catalog.py`、`controller.py`、`shutter_audio.py`、`companion_tools.py` | 更多的 GUI 变异 |
| 变异结果的统计稳定性 | 每个变异只跑一遍（异常作业重跑除外），时间相关用例的偶发率没有统计 | 多次重复 |
| 三个等价变异的「等价」判断 | 基于当前真实数据（加宽的白名单区间没有多写者，枚举顺序不可见） | 不适用 |
| 补丁生成脚本与合成结果的一致性 | 主审计组在 `audit-verification.md` 里人工核对过；仓库里没有用例 | 不适用（属于缺口，不是未验证） |

## 附录 A 实验产物清单

全部在 `build/audit-mutants/` 下，仓库没有改动任何被跟踪文件（`git status` 里只有 `docs/review/` 下的新增文件）。

| 路径 | 内容 |
| --- | --- |
| `mirror.py`、`mutrun.py`、`runplan.py`、`rerun_job.py`、`hook/gcheck.py` | 镜像工作区、变异驱动、并行作业规划、作业重跑、导入位置核对插件 |
| `mutants_g.py` | 53 个变异的定义（精确文本替换） |
| `mutrun.py`（早期版本 `runner.py`） | 驱动脚本 |
| `patches/<编号>.diff` | 53 个变异相对真实源码的差异 |
| `results/base.*.json` | 基线逐用例结果（三轮） |
| `results/m-<编号>.all.json`、`results/m-<编号>.compare.json` | 每个变异的逐用例结果与同基线的比较 |
| `results/per-file.json` | 按测试文件汇总的检出数 |
| `logs/<镜像>/all/<作业>.log\|.xml\|.origin` | 每个作业的 pytest 输出、junit 结果、`z8aio.__file__` 等导入位置 |
| `summarize.py`、`brief.py`、`export.py`、`gen_sec4.py`、`anomaly.py`、`rlfails.py` | 汇总、导出、异常排查脚本 |
| `exp_x03.py`、`exp-x03.mutant.txt` | G-X03 的补充实验 |
| `registry_rows.py`、`gen_registry.py`、`registry-base.tsv` | 生成 `registry.g.tsv` |
| `stability.py`、`stability2.py`、`pkgcheck.py`、`pkgcheck2.py`、`stab/`、`stab2/`、`pkg2/` | 环境异常的排查 |
| `summarize_tests.py`、`summary.txt` | 31 个测试文件的结构摘要 |
| `work/base/` | 基线镜像；变异镜像运行后已删除 |

提交到 `docs/review/audit-evidence/` 的文件：

| 文件 | 内容 |
| --- | --- |
| `mutation-matrix.g.tsv` | 732 行：716 个「变异到检出用例」对，加 16 个未检出变异各一行 |
| `mutation-matrix.g.files.tsv` | 53 行乘 21 个测试文件的检出用例数 |
| `mutation-summary.g.tsv` | 53 个变异的汇总 |
| `mutation.g.<编号>.log` | 53 个文件：补丁、作业表、检出用例与失败信息 |
| `registry.g.tsv` | 22 行：变异涉及的固件位点、原字与变异后的字、检出用例 |

## 第二轮：bb910332 到 47ae8cc

- 第二轮目标提交：`47ae8cced5ff0316af1da176475bd0fd676d517f`（main）
- 第二轮起始提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（第一轮截止点）
- 审计时间：2026-12-16
- 本章由 F2 组和 E2 组分别撰写，每组只写自己的小节，不改对方的内容。F2 小节管 GUI 测试改动；E2 小节由 E2 组自己写。

### F2 小节：GUI 测试改动（F2 组）

- 审计组：F2 组（第二轮：GUI 代码与测试改动审计，PySide6/Qt GUI 开发和软件测试角色）
- 审计范围：`tests/test_gui_app.py`（161 项增加到 182 项，新增约 570 行）、`tests/test_gui_data.py`（新增 4 项并扩展断言）、`tests/test_gui_companion_tools.py`（新增 1 项并改 1 项）、`tests/test_gui_shutter_sound.py`（改 2 项）；被测代码是 `src/z8aio_gui` 在 `bb910332..47ae8cc` 的改动。
- 完整的逐项评价和变异矩阵在 `docs/review/audit-gui.md` 第二轮第 8 节，本小节不重复，只写结论和问题条目。证据在 `docs/review/audit-evidence/`，文件名带 `.f2`。

#### F2.1 结论

1. 本组发现 3 个测试问题：P3 两条（AUDIT-G-20、AUDIT-G-21），P4 一条（AUDIT-G-22）。没有发现用 `Mock` 对象代替真实行为的用例。新测试都在真实的 `App`、`ModelSelectorCard` 和说明卡片上运行，数据目录由 `_fake_data()` 用真实的 `render_model_info_json()` 生成。
2. 测试基线（47ae8cc）：本组运行 `test_gui_app.py`、`test_gui_shutter_sound.py`、`test_gui_companion_tools.py`、`test_gui_controller.py` 共 254 项通过（`baseline-gui.f2.log`）；在 `git archive` 的副本里四个测试文件 288 项通过（`mutation.f2.log` 末尾的基线）。主审计组的 GUI 基线是 313 通过 1 跳过，本组引用，没有重复运行。
3. 变异实验：针对本轮新代码做了 43 个变异，33 个检出，10 个没有检出。10 个没有检出的里面 4 个会改变用户看得到的行为。
4. 第一轮 G 组报告里与本轮有关的结论没有需要更正的地方。

#### F2.2 变异矩阵摘要

方法见 `docs/review/audit-gui.md` 第二轮第 8.2 节：把 `git archive 47ae8cc` 的 src 复制到 `build/audit-exp-f2/` 下的副本，在副本里做精确文本替换，用副本目录运行 pytest；F2-M00 和 `WHEREAMI` 行确认导入的是副本。每个变异跑完恢复原文，43 个都记录「恢复原文: True」。

| 没有检出的变异 | 改变了什么 | 有没有用户可见后果 | 对应问题 |
|---|---|---|---|
| F2-M15 | 点击卡片和问号以外的位置不再关闭说明卡片 | 有 | AUDIT-G-20 |
| F2-M18 | 右侧放不下时不再翻到问号左侧 | 有：卡片被夹到屏幕右沿，盖住问号按钮和同一行的下拉框 | AUDIT-G-20 |
| F2-M22 | 折叠箭头方向对调 | 有：折叠时箭头朝下，展开时朝右 | AUDIT-G-20 |
| F2-M28 | 快门声窗口固定高度比内容少 100 像素 | 有：波形区和缩放按钮行重叠 30 像素（`window-shrink.f2.json`） | AUDIT-G-20 |
| F2-M17 | 限高用 `geometry()`，不扣任务栏 | 有任务栏的真实屏幕上有，offscreen 上没有 | AUDIT-G-20 |
| F2-M20 | 说明卡片改用 JSON 里的键顺序 | 只在数据文件被改动时有 | AUDIT-G-20 |
| F2-M25、F2-M26 | 帮助窗口固定尺寸少 100 像素（高或宽） | 没有：内容靠滚动仍然完整 | AUDIT-G-22（常量和断言是同一个值） |
| F2-M33 | `_update_custom_badge()` 里折叠时隐藏「恢复默认」 | 没有：折叠和展开时不调用这个函数 | 不计 |
| F2-M48 | 限高时不减去滚动条宽度重量一次 | 现有文字下没有 | 不计 |

对照：同样的「少 100 像素」变异，主窗口（F2-M24）被 4 个页面高度测试检出，许可弹窗（F2-M27）被 2 个测试检出，只有快门声窗口没有检出。

#### F2.3 问题条目

本小节 3 条问题，格式按 BRIEFING。它们和 `docs/review/audit-gui.md` 第二轮第 8 节是同一组实验的两种写法，内容一致。

##### AUDIT-G-20

- 严重程度：P3
- 所属模块：GUI 测试对第二轮新代码的覆盖（`tests/test_gui_app.py`、`tests/test_gui_shutter_sound.py`）
- 受影响文件：tests/test_gui_app.py、tests/test_gui_shutter_sound.py；没有被测到的代码在 src/z8aio_gui/widgets.py（`eventFilter()` 的鼠标按下分支、`_position_near()` 的翻转分支、`set_palette()` 的箭头方向）和 src/z8aio_gui/shutter_sound.py（第 1251 行的固定高度）
- 受影响提交：被测代码来自 46c2e8d、7edb323、32d7ef3；测试提交在同一范围（46c2e8d、7edb323、d90ee05、47ae8cc 等）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：本轮新增的 GUI 代码里有 4 处用户可见的行为没有测试保护，对应的变异在 203 项测试全部通过的情况下改变了界面行为：点击说明卡片外部不再关闭它；右侧放不下时不再翻到问号左侧；折叠箭头的方向对调；快门声窗口的固定高度比内容少 100 像素（波形区和按钮行重叠）。另有两处只在特定环境下有区别的行为也没有保护：限高用屏幕总高度而不扣任务栏；说明卡片的版本顺序改用数据文件里的顺序。
- 独立核验过程：`30_mutate.f2.py` 逐个应用 `31_mutants_def.f2.py` 里的变异并运行测试；`07_window_shrink.f2.py` 单独看 F2-M28 的实际表现；`10_popover.f2.py` 的 `positions` 一段看原始代码下卡片不盖住问号按钮。
- 实际代码或机器指令证据：`mutation-matrix.f2.tsv` 里 F2-M15、M17、M18、M20、M22、M28 六行都是「未检出，203 passed」；`window-shrink.f2.json` 的 `shutter.minus_100_height`：第一张卡片高 242，波形区仍在 193 到 357 像素处，缩放按钮行上移到 263 到 293 像素处。
- 根本原因：四点。第一，测试里没有任何 `QTest.mousePress` 或 `QMouseEvent`，说明卡片的鼠标按下分支只靠 `.click()` 触发按钮自己的信号，没有经过应用级事件过滤器。第二，`test_popover_stays_inside_the_screen` 把主窗口移到 `screen.right() - app.width() + 200`，问号按钮已经在屏幕外，`geo.right() < 问号按钮的 x` 在翻不翻转时都成立。第三，图标只断言两种状态的 `cacheKey()` 不同。第四，快门声窗口只断言 `minimumSize() == maximumSize() == size()` 和宽度 760，没有断言内容都在窗口内。
- 触发条件：以后修改这些代码时出现回归。
- 实际影响：这些回归不会被测试发现，要靠人工界面核验。本轮的 Windows 人工界面核验在 `docs/manual-verification.md` 第九节里写着「待做」。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能，这条问题说的就是测试本身。
- 修复建议：补 5 类测试。(1) 说明卡片显示后，对主窗口里卡片以外的控件发一次鼠标按下（`QTest.mousePress`），断言卡片关闭；对卡片自己和问号按钮发按下，断言不关闭。(2) 把主窗口放在屏幕内靠右、问号按钮仍在屏幕内的位置，断言卡片整个在问号按钮左侧（`geo.right() < 按钮.mapToGlobal(QPoint(0, 0)).x()`）。(3) 折叠和展开时各 `grab()` 一次折叠按钮，断言箭头的深色像素集中在左半边（朝右）或上半边（朝下）；或者给 `_render_chevron()` 写一个直接检查两个方向位图差异的单元测试。(4) 快门声窗口在空、载入、长文件名三种状态下，断言 `minimumSizeHint().height() <= height()`，波形区的矩形不与按钮行相交。(5) 给 `_max_height()` 补一个用例：把屏幕对象换成 `geometry()` 与 `availableGeometry()` 不同的假屏幕，断言限高用后者。
- 修复后需要增加的测试：同上 5 类。
- 验证状态：已验证（Linux offscreen）。
- 结论置信度：高。

##### AUDIT-G-21

- 严重程度：P3
- 所属模块：tests/test_gui_app.py 里说明卡片悬停显示的测试
- 受影响文件：tests/test_gui_app.py（`test_popover_esc_closes_hovered_popover_without_focus`，第 3861 行起）
- 受影响提交：46c2e8d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：测试名说「悬停显示的说明卡片没有焦点」，断言写的是 `assert qapp.focusWidget() is not popover`。实测悬停显示之后卡片是活动窗口，键盘焦点在卡片里面的 `QScrollArea` 上，不是卡片框架自己，所以断言照样通过。这个测试对「悬停显示不抢键盘焦点」给出的是不成立的保证，对应的行为问题记在 AUDIT-F-22。
- 独立核验过程：`11_popover_focus.f2.py` 在与测试相同的步骤下记录 `pop.isActiveWindow()`、`app.isActiveWindow()` 和 `qapp.focusWidget()`。
- 实际代码或机器指令证据：`popover-focus.f2.log` 第 1 步：「第一次悬停显示 | popover visible True active True | app active False | focus QScrollArea」。`tests/test_gui_app.py` 第 3873 行：`assert qapp.focusWidget() is not popover`。
- 根本原因：断言只把焦点控件和卡片自己比较，没有排除卡片的子孙控件，也没有看活动窗口。
- 触发条件：读这个测试的结论时；以后有人凭这个测试认为悬停显示不影响键盘焦点。
- 实际影响：测试的保证与实际行为相反。Esc 分支确实被这个测试保护（变异 F2-M14 被它检出），这一部分是有效的。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：把断言改成 `QApplication.focusWindow() is app.windowHandle()`（或 `app.isActiveWindow()`），并且 `qapp.focusWidget()` 不在 `popover.findChildren(QWidget)` 里。注意这样改之后测试会失败，因为行为本身有问题（AUDIT-F-22）；要么先修代码，要么把测试名和断言改成反映现在的真实行为（「悬停显示后焦点进入卡片」），不要留下与名字不符的断言。
- 修复后需要增加的测试：悬停显示前后焦点控件相同的断言；点击显示后焦点在卡片里的断言。
- 验证状态：已验证（Linux offscreen）。
- 结论置信度：高。

##### AUDIT-G-22

- 严重程度：P4
- 所属模块：只验证实现细节的断言
- 受影响文件：tests/test_gui_app.py（`test_model_card_rules_live_in_the_theme_stylesheet`、`test_popover_closes_when_the_card_collapses_and_survives_theme_change` 的后半、`test_help_window_has_a_fixed_size`、`test_model_selector_combo_lists_newest_first`、`test_model_selector_new_title_and_two_groups_with_qdata_first`、第 2713 行）、tests/test_gui_data.py（第 346、356 行）、tests/test_gui_shutter_sound.py（固定尺寸断言）
- 受影响提交：7af3f82、a1d498e、32d7ef3、f664a6b、440d5c8
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：几处断言比对的是代码自己的文字或常量，不是用户看到的结果。`test_model_card_rules_live_in_the_theme_stylesheet` 把样式表的规则整段逐字比对；主题切换测试的后半断言 `popover.styleSheet()` 里有深色的颜色值、每个标签的 `styleSheet()` 是空串；固定尺寸的断言是 `window.size() == QSize(*HELP_WINDOW_SIZE)` 和 `QSize(700, 520)`，与被测常量是同一个值；下拉顺序有一半是拿 `ordered_variants()` 和 `VARIANT_ORDER` 互相比；图标只比较两个状态的 `cacheKey()` 不同；改名之后 `"后期 F LUT 包" in ...` 这类子串断言不再能区分新旧名称。
- 独立核验过程：读测试；变异矩阵里 F2-M25、M26、M28（常量写错）没有检出，F2-M30、M31（颜色值写错）只被逐字比对检出。
- 实际代码或机器指令证据：`tests/test_gui_app.py` 末尾的 `test_model_card_rules_live_in_the_theme_stylesheet` 全是 `in sheet` 的字符串断言；`mutation-matrix.f2.tsv` 里 F2-M30、M31 的检出用例只有这一个测试。
- 根本原因：测试写成了「代码等于代码」。本组用渲染后的像素颜色核对过主题切换是真的生效（`12_popover_theme_pixels.f2.py`），但没有一个测试这样做。
- 触发条件：样式表做等价改写（换空格、换写法、把颜色挪到别处）时测试失败；真正渲染错了而文字没变时测试通过；尺寸常量写错时测试通过。
- 实际影响：维护成本和漏检风险，不直接影响用户。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：颜色用渲染结果断言（对控件 `grab()` 后数接近目标颜色的像素），或者至少断言 `palette().color()` 的值；固定尺寸的测试加一句内容在窗口内的断言（`minimumSizeHint()` 不超过窗口）；下拉顺序对 7 个类别都写字面期望，或者与 `model-info.json` 的名称列表比；子串断言换成完整的新名。
- 修复后需要增加的测试：同上。
- 验证状态：已验证。
- 结论置信度：高。

### E2 小节：发布工具测试的改动（主审计组）

tests/test_release_tool.py 在 bb910332 到 47ae8cc 之间改了 12 行，只随 release-manifest.json 的 device_verified 翻转了三处断言：两处 `assert m.device_verified is True`，一处把套件说明里的「尚未完成真机验证」改成「已通过真机验证」。断言本身跟随了清单，测试通过。没有新增用例。

这两处断言把真机验证状态写死在测试里，注释写明重冻结时要人工改回 false。它保护的是「清单和测试要一起改」这个约定，不能发现「换了固件却忘了改回标记」的情形。对应的问题条目是 AUDIT-E-20（P3，写在 audit-build.md 第二轮章）。第一轮 G 组的变异 G-D03 已经证明：把 `build_release_patch.py` 第 263 行的缺省值改动，没有任何测试检出。

第一轮测试问题在新 HEAD 上的状态：AUDIT-G-01（合成结果没有冻结哈希的测试）、G-02（链跳板恢复寄存器无用例核对）、G-03（cwburst 跳板无执行用例）以及 G 组列出的 11 个真实覆盖缺口都没有变化，因为被测代码和这些测试在第二轮范围内没有改动。本轮新增的 GUI 测试对应的变异结果见上面的 F2 小节（43 个变异，检出 33 个，未检出 10 个）。
