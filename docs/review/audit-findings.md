# 问题清单

第一轮目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`。第二轮目标提交：`47ae8cced5ff0316af1da176475bd0fd676d517f`（范围 bb910332 到 47ae8cc）。汇总时间：2026-12-16。

来源：十个审计组在两轮里的报告和主审计组的发现。主审计组的裁决写在「裁决」一节。第一轮的条目编号小于 20，第二轮的条目编号从 20 起。

## 统计

| 严重程度 | 第一轮 | 第二轮 | 含义 |
|---|---|---|---|
| P0 | 0 | 0 | 可能变砖、无法启动、不可恢复的数据或内存破坏 |
| P1 | 0 | 0 | 严重功能故障、系统不稳定、错误固件发布 |
| P2 | 18 | 1 | 一定条件下的功能错误、兼容性问题、GUI 或构建错误、文档把验证状态写大、分发物缺少权利依据 |
| P3 | 63 | 8 | 低风险缺陷、边界、可维护性、文档准确性 |
| P4 | 43 | 11 | 建议 |

第一轮 124 条计入统计，第二轮新增 20 条，另有 1 条经裁决不计入（AUDIT-A-13，审计工具自身的问题）。重复编号：无

## 主审计组裁决

- AUDIT-C-13：原 P2，裁决后 P4。A2 组已证明：底座在 0x40F3E78C 的钩子（2 到 1、3 到 0 的归一化）由 z8aio/nraw 在 spaf 压缩后的等价点 0x40F3D814 完整恢复，块内没有第二个被覆盖位点。不构成缺陷，降为文档补充建议：在 conflicts-r32.md 写明这一对应关系。
- AUDIT-A-13：原 P4，裁决后 P4。这是审计工具自身的缺陷，不是项目问题。不计入项目问题统计，保留编号以便追溯。工具已修正，见 audit-verification.md 第 15、16 节。（不计入统计）
- AUDIT-B-02：原 P3，裁决后 P3。与 AUDIT-C-16 是同一件事的两个角度（B 组看合成器候选表，C 组看底座状态区），合并处理。
- AUDIT-F-05：原 P3，裁决后 P3。与 AUDIT-D-05 相同，合并处理。
- AUDIT-D-08：原 P4，裁决后 P4。E 组复核属实并并入 AUDIT-E-01。
- AUDIT-H-07：原 P3，裁决后 P3。包含 AUDIT-D-06 指出的位置，合并处理。
- AUDIT-H-12：原 P3，裁决后 P3。包含 AUDIT-B-04、A-07、F-04 提到的注释位置，合并处理。

## 第一轮问题在第二轮目标提交（47ae8cc）上的状态

| 领域 | 编号 | 状态 | 依据 |
|---|---|---|---|
| A1、A2 固件跳板与 spaf 叠加层 | A-01 到 A-15 | 全部未修复 | src/z8aio 在两轮之间没有改动 |
| B 补丁整合 | B-01 到 B-04 | 全部未修复 | 同上 |
| C 上游 FENESTRA | C-01 到 C-16 | 全部未修复 | 子模块 gitlink 没有变化。C-01（底座未经上游真机验证）的情况有变化：本项目已在 0xF9CAEA98 上完成维护者签收的真机验证，但上游标记没有变 |
| D 模型 | D-01 到 D-09 | D-06 已修复（提交 b674822），其余未修复 | src/z8aio、模型子模块没有变化；D-06 是文档问题 |
| E 构建与发布 | E-01 到 E-12、D-01、D-03 | 全部未修复 | src/z8aio/release.py 和 scripts 在两轮之间没有改动 |
| F GUI | F-01 到 F-13、D-05 | 全部未修复 | F2 组逐条核对，涉及文件没有改动。F-04 的情况有变化：清单已是 true，界面仍不显示 |
| H 文档 | H-01 到 H-18 | 已修复 0，部分修复 6（H-01、H-02、H-05、H-06、H-07、H-13），未修复 12 | H2 组逐条核对。五条 P2：H-01、H-02、H-05 部分修复，H-03、H-04 未修复 |
| G 测试 | G-01 到 G-03 等 | 未修复 | 新增的 GUI 测试没有补上第一轮指出的缺口 |

逐条状态见各组报告的第二轮章节（audit-gui.md 第 9 节、audit-docs.md 的 R1 到 R3）。

## 一览（按严重程度）

| 编号 | 轮次 | 严重程度 | 来源报告 | 问题描述（首句） |
|---|---|---|---|---|
| AUDIT-C-01 | 1 | P2 | audit-upstream.md | 上游把 r32 独立升级包标为 physical_camera_verified = false。本项目整个固件以 r32 为底座，r32 新引入的异步 HDF 改写、HIF 10 位 DSP 内核、RAW 预览、自动回看修复都没有经过上游真机验证。本项目文档披露了这一点（设计文档 RA1、plan-device-stages.md），r |
| AUDIT-C-02 | 1 | P2 | audit-upstream.md | r32 的异步 HDF 在原厂把 DSC_xxxx.JPG 写完之后，由 CPU2 后台任务用处理后的图像重新编码硬件 JPEG，再经两次 FAT 改名替换存储卡上的这个文件。用户照片在保存之后会被固件改写，断电、拔卡或改名中途出错时的恢复依赖每张照片的 .HBK 备份。r31 及之前的版本是同步处理，不存在这条事后改写路径。 |
| AUDIT-C-03 | 1 | P2 | audit-upstream.md | sq_w5_tail_pad_entry 在 sq_on_w5_tail_pad() 返回非零时，跳过原厂 0x402F66F8 到 0x402F6724 的三个调用（0x40CA1990 参数 0x3F、0x40CA1A40 参数 0x4000、0x40C002A0），直接到 0x402F675C。sq_on_w5_tail_pad() |
| AUDIT-D-01 | 1 | P2 | audit-models.md | 第 263 行用 raw_manifest.get("device_verified", True) 生成新清单的真机验证字段。输入清单缺这个字段时输出 true。输入清单有这个字段时原样沿用，不检查模型、底座或组合表是否已经更换。 |
| AUDIT-F-20 | 2 | P2 | audit-gui.md | 主窗口的高度只由内容决定，不与屏幕比较。配套工具页恒为 916 像素高，不需要选文件，也不需要展开卡片；固件页在「已选文件且展开模型卡片」时也是 916 像素。32d7ef3 之后窗口不能缩小。配套工具页的内部滚动区域最高只能到展开态固件页的高度，滚动范围 95 像素，滚到底以后最后一张卡片（快门声剪辑工具）仍在窗口的 696 到 894 |
| AUDIT-G-01 | 1 | P2 | audit-tests.md | 合成器的输出在仓库里没有一个期望哈希。`compose()` 的 MAIN 和升级包只与「自己再跑一次」比较，冻结哈希 `FROZEN_MAIN_SHA`、`FROZEN_PACKAGE_SHA` 只用在「冻结补丁应用到原厂包」这条路径上。两者相等靠 `scripts/build_release_patch.py` 从合成结果生成补丁，而 |
| AUDIT-G-02 | 1 | P2 | audit-tests.md | 链的解栈跳板负责恢复调用方的被调方保存寄存器 x19 到 x23 和 x29、x30。现有用例只核对进入 fenestra 处理器时的 x0 到 x3 和 sp，以及跳板的助记符序列。对调两组 `ldp` 的栈偏移后没有任何用例失败。 |
| AUDIT-G-03 | 1 | P2 | audit-tests.md | cwburst 的三段跳板没有任何执行用例。`test_cwburst.py` 的 8 个用例全部用合成镜像核对前像、补丁字和字节长度。`test_kind_gate_semantics` 在 Python 里重写门逻辑，不执行跳板。两个语义变异都未检出：尾段释放跳板的 `cbnz` 改成 `cbz`（G-A13），kind 门命中集合后 |
| AUDIT-H-01 | 1 | P2 | audit-docs.md | 两份文件把上一冻结 0x81EF5A99 写成「被测产物」「待刷整合包」「当前冻结」「本版」。plan-device-stages.md 第 3 行与第 23 行给出升级包 SHA-256 71d5a6f1…，第 180 行要求每阶段注明 Build ID 0x81EF5A99。manual-verification.md 第 5 行写当 |
| AUDIT-H-02 | 1 | P2 | audit-docs.md | README 第 118 行英文摘要写 0x35236C7C 的真机验证「including the five subject-detection models, the two Auto-mode object classification models」。E 组从归档产物解出的模型键是 700:opt\|740:opt\|744:v3_c |
| AUDIT-H-03 | 1 | P2 | audit-docs.md | 三处。第一，README 第 29 行和用户指南第 11 到 18 行让用户从 Releases 下载 z8-modfusion-gui-v1.1.0-win64.exe，并用它生成本版。截止点没有内嵌本版补丁的 exe：release-assets.md 第 22 行写大小与哈希「待 Windows 侧随新清单重建后填入」，manual |
| AUDIT-H-04 | 1 | P2 | audit-docs.md | release-assets.md 第 9、23、186、191、193、196、202 行和用户指南第 200、208 行写套件名 z8-modfusion-kit-v1.1.0.zip，release.py 第 40 行与 build_release_kit.py 第 40 行的 TOOL_VERSION 都是 1.2.0，BASEL |
| AUDIT-H-05 | 1 | P2 | audit-docs.md | 项目在提交 954dd9c 和 bb91033 加入了自己的文档核验报告。第 8.4 节对 da4f206..6b58867 列出 24 条发现（D1-01 到 D1-08、D2-01 到 D2-08、D3-01 到 D3-07、D4-01），其中 2 条影响为「高」、8 条「中」。目标提交没有处理任何一条。本组逐条复核了全部 24 条， |
| AUDIT-I-01 | 1 | P2 | audit-licenses.md | 根目录 `LICENSE` 不是 FSF 的 AGPL-3.0 原文。它比权威文本少 5,092 字节，前言缺 3 段，第 0 到 11 节和第 13、14、17 节都有改动。部分措辞来自 GPLv2 或 GPLv3，至少一句的意思与原文相反。这份文件随源码仓库、命令行套件和 EXE 三种形式分发。 |
| AUDIT-I-02 | 1 | P2 | audit-licenses.md | 套件和 EXE 分发 15 个 expeed7-models 优化模型文件，合计 18,821,194 字节。上游仓库没有任何许可证声明。模型文件里含有 Z8 C 3.11 原厂固件的连续字节段，QData 模型的前 64 字节文件头与原厂固件完全相同。项目文档已经把这件事列为发布前待办（`docs/release-assets.md`  |
| AUDIT-I-03 | 1 | P2 | audit-licenses.md | 预编译补丁 `Z_8_AIO_0501p1.patch` 携带两段补充中文字体数据。底座构建的第 3 阶段（FontCJK-ZhUI）用 fenestra-z8 的 `build_cjk_hif.py` 读取 Windows 的 Microsoft YaHei（`msyh.ttc`）的 TrueType 字形轮廓，转换成固件的原生字体格式 |
| AUDIT-I-04 | 1 | P2 | audit-licenses.md | Nuitka 单文件 EXE 里除了 PySide6 和 Qt，还带有 Python 运行时（`python313.dll`）、OpenSSL 3（`libcrypto-3-x64.dll`）、onefile 引导程序里的 zstandard，以及 Qt DLL 内置的 PCRE2 和 FreeType。这些组件的许可证（PSF-2.0、 |
| AUDIT-I-05 | 1 | P2 | audit-licenses.md | EXE 内嵌 `LUT-to-NP3.html`（11,938,038 字节）并随程序分发。上游仓库 YCX81/lut-to-np3 没有 LICENSE 文件，两个 README 只列出它使用的第三方 MIT 项目，没有对本项目代码的许可声明。帮助窗口显示「上游无 LICENSE」，`docs/release-assets.md` 写 |
| AUDIT-M-01 | 1 | P2 | 主审计组 | Build ID 0xF9CAEA98 的真机核验里，D8 场景 4（10-bit HIF 的颗粒与 HDF）未通过：颗粒与 HDF 对原厂 HLG 照片和 NFP 的 SDR HEIF 照片不生效，或时生效时不生效。另一条：一组 JPEG 连拍里只有部分照片带 HDF，原因未确认。 |
| AUDIT-A-01 | 1 | P3 | audit-hooks-partA1.md | 从没有 ZAF2 标记的旧固件（上游 spaf v36-lite，或加入本功能之前的 AIO 版本）升级时，如果用户此前已把照片 10 项和视频 7 项全部手动关闭，升级后第一次执行任一 Hook 就会把 17 项全部重新打开。 |
| AUDIT-A-02 | 1 | P3 | audit-hooks-partA1.md | 标记字放在原厂 DS 条目 491 的银行 1 存储里。本组只追到逐条目重置函数写银行 0，没有追全哪些原厂代码会在运行期以银行 1 为目标写这块存储（整块载入设置、银行相关操作、固件升级后的首次启动）。如果某个操作在用户已经全关之后把整块恢复成全 0 的模板，标记丢失，跳板会把用户已经全关的设置重新全开。 |
| AUDIT-A-03 | 1 | P3 | audit-hooks-partA1.md | 修复只把循环包装路径（调用者 0x40E314A8）的 kind 门扩展到 {6,13,17,21,25}。预算路径（调用者 0x40E31514，DS 0x00002126 等于 6 时生效）仍然只接受 args[0] 等于 0，也就是快门音类型 A；类型 B 到 E 在预算路径上的 kind 没有被接管。 |
| AUDIT-A-10 | 1 | P3 | audit-hooks-partA2.md | 生产者垫片用一组固定 RAM 地址做前置检查，全部满足才走 Z9 切片，否则尾调原厂生产者。这些地址与切片逻辑来自上游在原厂 3.11 上的测试，底座换成 r32 之后没有再验证。前置条件在 r32 上不成立时，单点检测请求不会发出，功能静默失效，没有报错，也不影响安全。 |
| AUDIT-A-11 | 1 | P3 | audit-hooks-partA2.md | id 0xFAD 在原厂和底座里没有被使用，但它也超出字符串目录的定义范围（原厂目录 0 到 0xC40，NFP 扩到 0xCB1）。合成镜像的正确性依赖 spaf 在全部 10 个带 id 的查表函数入口做拦截。本组核实这 10 个函数就是全部读取「最大 id」指针的查表函数，第 11 处是设置函数，所以当前没有触发路径。风险在两处：第 |
| AUDIT-B-01 | 1 | P3 | audit-conflicts.md | spaf 的 3 个直通桩钩子（fx_z8_system_dispatch、fx_native_ui_wait_native、fx_native_ui_poll_native）与 fenestra 底座的改动相交，对账表没有这 3 处的条目。合成器末尾的覆盖检查只把 applied 写入与 fenestra 放进冲突集，skipped 写 |
| AUDIT-B-02 | 1 | P3 | audit-memory-map.md | 合成器为 spaf 选出的换窗候选窗是 [0x40A32000, 0x40A40F00)。这个窗的上界越过了 NFP quality 模块的状态块 [0x40A40000, 0x40A40F00)。该块在镜像里全零，所以按字节差分画的占用图看不到它；但它在运行时是可写状态，NFP 的构建脚本把它当作 FORCE 区（z8quality/p |
| AUDIT-C-04 | 1 | P3 | audit-upstream.md | sq_on_ui_pose_update_block() 的判断顺序是：安全旁路则不拦。不是影片模式或没在录像则清标志不拦。其余情况一律拦截。它不检查 S&Q 模块是否开启，也不检查 S&Q 模式是否为关闭。结果是只要底座不在安全旁路状态，影片模式下的所有录像都会锁定界面方向，包括普通录像。 |
| AUDIT-C-05 | 1 | P3 | audit-upstream.md | build.py 把各阶段的固定哈希写在了源码里，但从不据此报错。Stage 0、Stage 1、Stage 2 的哈希相符时打印「[EXACT MATCH]」，不相符时什么都不打印。最终 MAIN 和升级包的哈希只写进回执 JSON 的两个布尔字段。构建结束时退出码是 0。编译器小版本不同、字体文件不同、伴随仓库更新都会产出不同的镜像， |
| AUDIT-C-06 | 1 | P3 | audit-upstream.md | 三个输入没有固定。字体从系统路径取（Windows 的 msyh.ttc 或 Noto Sans CJK），不校验哈希。编译器只检查大版本号。伴随仓库 z8-qemu 只检查一个文件存在，不固定提交。这三样任何一个变了，产物哈希就会变。 |
| AUDIT-C-07 | 1 | P3 | audit-upstream.md | r32 的 build.py 和 README 里有多处 r31 甚至 r25 时期的文字没有更新：帮助文本写「nofenestra = V71.7-r31 Pure EL1 C 4.16」。--main-only 的说明写「skip Z_8_0416.bin」。分段注释写「Variant B: No-Fenestra Pure EL1  |
| AUDIT-C-10 | 1 | P3 | audit-upstream.md | 底座先铺 NikonFirmwarePatch v0.4.0-rc.2 的四组补丁（602695 字节），再用 v0.5.1 补丁包覆盖（569687 字节），其中 45879 个字节被 v0.5.1 改回原厂值。最终镜像里同时存在两代 NFP 的改动。上游文档只说底座内嵌 NFP v0.5.1。 |
| AUDIT-C-11 | 1 | P3 | audit-upstream.md | 控制块、S&Q 状态、cardslot 状态、实况照片的 LIVE_TWIN 和 LIVE_PAIR_Q 都放在 DRAM 0xA1171B000 起的 64 KiB 里，代码只在 magic 不符时初始化。如果热重启（不断电）后这段内存保留上一次的值，magic 仍然相符，开机到重新探测完成之间，钩子会按上一次的状态工作，例如 enab |
| AUDIT-C-14 | 1 | P3 | audit-upstream.md | spaf 层有 45 处写入被 compose 跳过。其中 0x403DB694 和 0x403AF53C 在合成固件里是原厂字节，spaf 的菜单页和菜单导航入口不经过这两个位点。0x40D60EC8 是底座的 live_ui_system_dispatch，0x4032E130 由 chain-head 接管。0x4327C6B8 由 |
| AUDIT-C-16 | 1 | P3 | audit-upstream.md | 底座里 NFP 有 5 块镜像全零的状态区，运行时经 RAM 别名读写（第 5.4 节）。本项目 spaf 换窗候选表按「镜像里为零」判定空闲，当前选用的窗 [0x40A32000, 0x40A40F00) 的名义上界越过了第一块状态区，候选表里另有 4 个窗压在其它状态区上，6 个窗落在 NFP 各单元的预留容量内。当前落位最高到 0x |
| AUDIT-D-02 | 1 | P3 | audit-models.md | _compute_combination 第 92 行直接切片写入 body，不检查越界，也不检查类别之间是否重叠。越界由 _load_verified_bodies 里的 derive_models 间接拦住。类别之间的重叠在脚本的流程里没有任何一处检查。 |
| AUDIT-D-03 | 1 | P3 | audit-models.md | 脚本分三次写文件：第 197 行写补丁，第 253 行写组合表，第 301 行写清单。第 3 步失败时补丁已经是新的，组合表与清单还是旧的。三次写入都不是原子写。 |
| AUDIT-D-04 | 1 | P3 | audit-models.md | 固件 ROM 里有成千上万个 64 位指针指向模型内部固定偏移。替换模型只有保持内部块布局，这些指针才继续指向同类数据。项目只校验总长度与哈希，没有校验布局的手段。这是替换机制的固有风险，不是代码错误。 |
| AUDIT-D-05 | 1 | P3 | audit-models.md | 问号弹出的模型说明卡片直接显示上游的指标文字，例如“暗光高 ISO mAP 提升 +6.0 pp”。卡片没有说明这些数字来自上游离线测量，也没有说明本版没有真机验证。只有两个 QData CAL 变体的“适用场景”里写了“离线测量，尚未在相机上实测”。 |
| AUDIT-D-06 | 1 | P3 | audit-models.md | docs/release-user-guide.md 第 152 行写“鸟类和车辆主体识别模型采用阈值校准版本”。当前鸟类默认是 744 的 v4（PCNNP744_V4.BIN，上游称姿态均衡档），不是阈值校准的 v3_cal。车辆默认是 cal，这一半正确。 |
| AUDIT-E-01 | 1 | P3 | audit-build.md | `run_verify` 用 `{c.output_sha256: c}` 建反查字典，不检查值是否唯一，后出现的条目覆盖先出现的。`_selection_from_combination_key` 对不含冒号的键抛 `ValueError`，调用处没有捕获。`load_combinations` 不校验键的格式。 |
| AUDIT-E-03 | 1 | P3 | audit-build.md | 清单的 `build_id`、`target_main`、`output` 的大小和哈希、`combinations.count`、`combinations.default` 六处，以及组合表顶层的 `base_build_id`、`base_main_sha256`、`default_combination`、`firmware_ve |
| AUDIT-E-04 | 1 | P3 | audit-build.md | 输出路径的冲突检查只比较原厂包、补丁、清单三个路径。`output.filename` 与报告文件名 `verification.json` 相同时，升级包写出后被报告覆盖，工具返回 0。`output.filename` 与组合表文件名相同并带 `--force` 时，组合表被升级包覆盖。`load_manifest` 对文件名只拒绝含 |
| AUDIT-E-05 | 1 | P3 | audit-build.md | 四个缺陷。第一，`.dec` 被截断或损坏时不会失效，之后每次调用都以 `stock MAIN hash mismatch` 失败。第二，`key-firmware/` 里有悬空符号链接时，`ensure_key` 每次抛未捕获的 `FileExistsError`。第三，`.dec` 是悬空符号链接时，解密结果写到符号链接的目标位置，不 |
| AUDIT-E-06 | 1 | P3 | audit-build.md | 三个缺陷。第一，输出目录事先存在时，失败后不清理，目录里留下没有补丁和 `SHA256SUMS.txt` 的半成品。第二，补丁是核心交付物，却在全部文件复制完之后才校验。第三，组装时不核对模型文件的哈希，也不调用 `assert_submodule_pin`。 |
| AUDIT-E-07 | 1 | P3 | audit-build.md | 底座构建的字体只检查文件存在，不检查哈希和大小。上游 `build.py` 用这个字体生成中文字形位图并写进 MAIN，字体的内容会影响底座的字节。 |
| AUDIT-E-08 | 1 | P3 | audit-build.md | 脚本就地改写三个文件，顺序是补丁、组合表、清单，没有临时文件，清单在最后。构造 v4 清单时才读取输入清单的 `patch.source`、`output.role`、`output.source`、`references` 四个键。输入清单没有经过 `load_manifest` 校验，`load_manifest` 也不要求 `ref |
| AUDIT-E-09 | 1 | P3 | audit-build.md | 三处表述与工具行为不一致。第一，第 245 行写「自定义模型组合时可查阅 `model-combinations.json` 中对应组合的预期值」，命令行的 `build` 子命令没有模型选择参数，只能生成默认组合。第二，第 267 行写「失败时请查看 `verification.json`」，清单错误、输出目录不可写、未捕获异常三类失败 |
| AUDIT-E-20 | 2 | P3 | audit-build.md | device_verified 是清单里一个独立的布尔值，没有任何字段把它和被验证的产物身份（Build ID 或升级包哈希）绑定。测试把它写死成 `is True` 和「已通过真机验证」，注释写明重冻结时要人工改回 false。将来重冻结时如果只换了补丁和组合表、忘了改标记和测试，套件说明会继续写「已通过真机验证」。这与 AUDIT-D |
| AUDIT-F-01 | 1 | P3 | audit-gui.md | 生成进行中关闭窗口并确认后，后台线程继续把升级包、verification.json 和 FENESTRA 目录写进 out，确认框文字「正在生成，确定现在关闭窗口？」没有说明这一点。程序没有单实例保护，两个实例共用同一个 out 时会互相破坏输出。 |
| AUDIT-F-02 | 1 | P3 | audit-gui.md | `_decode_with_ffmpeg` 的 `finally` 里先 `process.kill()`、`process.wait(timeout=2)`，再 `process.stdout.close()`，最后才 `reader.join(timeout=1.0)`。读取线程正阻塞在 `stream.read()` 里并持有缓冲区 |
| AUDIT-F-03 | 1 | P3 | audit-gui.md | ffmpeg 失败时取 stderr 最后一行当原因。ffmpeg 的输出里最后一行常常是概括性的「Error opening output files: Invalid argument」或「Nothing was written into output file」，真正的原因在前面几行；有的行还带 `[aist#0:0/mp3] [d |
| AUDIT-F-04 | 1 | P3 | audit-gui.md | 清单的 `device_verified` 在正常界面上任何地方都不显示。提交 bcdb9a4487 删掉了主窗口标题区和帮助窗口左栏的两行文字，`resources.device_verified_status()` 现在没有界面调用方，只剩单元测试。唯一的输出点是 `--verify-bundle` 的自检报告（`__main__.p |
| AUDIT-F-05 | 1 | P3 | audit-gui.md | 与 AUDIT-D-05 相同。问号卡片显示的指标没有写明来自上游离线测量，也没有写明本版没有真机验证，只有两个 QData CAL 变体写了。 |
| AUDIT-F-21 | 2 | P3 | audit-gui.md | fdbd9b8 把清单的 `device_verified` 改成 true，并在 `docs/manual-verification.md` 第九节记下真机结果：S&Q 影片在机内回放卡住的问题没有再出现；HEIF（HIF）实况照片、实况照片关闭时连拍 9 张以上、HDF 异步处理都已有真机结论；HDF 在 JPEG 连拍里只有部分照片 |
| AUDIT-G-04 | 1 | P3 | audit-tests.md | `assert_copy_end` 只在拷贝终点低于最高单元地址时报错，等于时允许。`test_copy_end_assertion_rejects_short_extent` 测了高于和低于，没有测等于。把 `<` 改成 `<=` 的变异 G-B05 没有用例检出。 |
| AUDIT-G-05 | 1 | P3 | audit-tests.md | `reencode_branch` 对 26 位偏移的范围和对齐检查没有反例用例。`test_reencode_branch_roundtrip` 只做往返。去掉检查的变异 G-X04 没有用例检出。spaf_defaults 和 liveguard 里 19 位编码辅助函数的同类检查是有边界用例的。 |
| AUDIT-G-06 | 1 | P3 | audit-tests.md | `verify_main_identity` 的 Build ID 读校验、尾横幅读校验，以及 `_apply_models` 的 `models.main.sha256` 校验，去掉后没有任何用例失败（G-D01、G-D02、G-D07）。它们在流程里排在整镜像哈希或 Build ID 校验之后，只有「补丁、清单、组合表互相自洽但身份字 |
| AUDIT-G-07 | 1 | P3 | audit-tests.md | `build_release_patch.py` 没有任何用例。第 263 行 `device_verified` 的缺省值 True 改成 False 没有用例发现（G-D03）。它生成的 `build/aio/Z_8_AIO_0501p1.patch` 是 `tests/test_release_tool.py` 里 24 个非慢速用 |
| AUDIT-G-08 | 1 | P3 | audit-tests.md | `run_build` 的 `on_step` 回调只在成功路径上被核对顺序。把第 5 步的进度提前到补丁应用之前发出（G-D04）没有用例发现。界面的步骤文字完全依赖这个回调。 |
| AUDIT-G-09 | 1 | P3 | audit-tests.md | 冒烟用例的期望值取自被测模块。`MIN_CHECKS` 由 200 改成 50（G-F01）、`CHAIN_GATES` 去掉一级（G-F02）后，22 个冒烟工具单元用例全部通过。`test_boot_smoke_final_package` 只断言 `owned_qemu_stopped`，其余靠 `boot_smoke()` 自己抛 |
| AUDIT-G-10 | 1 | P3 | audit-tests.md | `sync_tool_file` 在拷贝完成后对比临时文件与源文件的 SHA-256。去掉这一步（G-E04）没有任何用例发现。 |
| AUDIT-G-11 | 1 | P3 | audit-tests.md | 两个最大的 GUI 测试文件开头是 `pytest.importorskip("PySide6.QtWidgets")`。项目依赖里没有 PySide6，所以默认的 `uv run pytest` 整体跳过 182 个用例（161 加 21）。提交 `80b27584e1` 记录的全量运行是「490 通过、3 跳过」，跳过的就是它们。 |
| AUDIT-G-12 | 1 | P3 | audit-tests.md | `test_compose_audit_single_writer_and_coverage` 用 Python 字典给 fenestra 差异的每个字节建一个集合，进程峰值内存 3.6 GB，基线里 60.6 秒（16 个并行作业下），本组重跑时作业用时 184 秒。本组实验中它所在的进程两次段错误，栈顶都是垃圾回收。合成器自己早已改用 |
| AUDIT-G-13 | 1 | P3 | audit-tests.md | 几条用例的文档字符串或名称承诺的检查比实际做的多：`test_shim_disasm_roundtrip` 只查长度；`test_mask_matches_native_dispatch` 没有读固件；`test_kind_gate_semantics` 不执行跳板；`test_chain_shim_decoding` 不比操作数；`te |
| AUDIT-G-14 | 1 | P3 | audit-tests.md | 1920 个组合只有 3 个做了端到端核对，键集合的期望值来自生成这张表的同一个枚举函数。非默认选择下没有用例逐类核对载荷位置。`models.DEFAULT_SELECTION`（GUI 的「默认」）与发布默认之间只有一句 `combination_key(None)` 的字面值比较，改掉 744 一项的变异 G-C04 只被 `tes |
| AUDIT-G-20 | 2 | P3 | audit-tests.md | 本轮新增的 GUI 代码里有 4 处用户可见的行为没有测试保护，对应的变异在 203 项测试全部通过的情况下改变了界面行为：点击说明卡片外部不再关闭它；右侧放不下时不再翻到问号左侧；折叠箭头的方向对调；快门声窗口的固定高度比内容少 100 像素（波形区和按钮行重叠）。另有两处只在特定环境下有区别的行为也没有保护：限高用屏幕总高度而不扣任务 |
| AUDIT-G-21 | 2 | P3 | audit-tests.md | 测试名说「悬停显示的说明卡片没有焦点」，断言写的是 `assert qapp.focusWidget() is not popover`。实测悬停显示之后卡片是活动窗口，键盘焦点在卡片里面的 `QScrollArea` 上，不是卡片框架自己，所以断言照样通过。这个测试对「悬停显示不抢键盘焦点」给出的是不成立的保证，对应的行为问题记在 AU |
| AUDIT-H-06 | 1 | P3 | audit-docs.md | 四处。第一，第 11 行仍写「新冻结的默认推荐组合 Build ID 是 0x81EF5A99」，文件开头的按日期叙述止于换底座那一段，读者会认为当前冻结是 0x81EF5A99；同文件第 72 到 83 行是 0xF9CAEA98。第二，第 22 行写「权重字节随预编译补丁携带」，manifest 的 patch.role 写补丁「不含 |
| AUDIT-H-07 | 1 | P3 | audit-docs.md | 用户指南第 152 行写「鸟类和车辆主体识别模型采用阈值校准版本」。默认组合是 744:v4，README 第 54 行、功能清单第 73 行、帮助窗口第 372 行都写鸟类默认 PCNNP744_V4（姿态均衡）。plan-device-stages.md 第 84 行 D4 阶段写「鸟类（PCNNP744_V3_CAL）」，与同文件其 |
| AUDIT-H-08 | 1 | P3 | audit-docs.md | QDATA_ANI_CAL 的 summary 写「改善无目标画面误报」，scenarios 写「希望减少无动物画面误触发时选用」。同一卡片的指标行写「正常光照检出 42.8% / 纯净帧 95.8%（V1 为 39.7% / 97.0%）」：校准版检出更高，纯净帧更低，也就是空画面误报比 V1 多。车辆类别的 CAL 卡片（第 345  |
| AUDIT-H-09 | 1 | P3 | audit-docs.md | 五项已知限制没有写进用户文档。(1) AUDIT-A-01：从没有 ZAF2 标记的旧版本升级时，如果用户此前把 17 项全部关闭，升级后第一次执行任一 Hook 就会全部重新打开。README 第 50 行只写「保留旧版已有配置」，用户指南第 147 行只写「至少勾选一项的配置升级后保留」；只有帮助窗口第 421 到 422 行写了。( |
| AUDIT-H-10 | 1 | P3 | audit-docs.md | 用户文档与帮助文字里出现 31 处内部技术细节（清单见第 5.1 节），包括界面布局实现、存储块状态、Hook 机制、数据结构（8 个槽位）、内存页编号、上游项目名、内部上限、MAIN 与 Build ID 等术语；15 张模型说明卡片全部使用 mAP、pp、Eye30、CUB、INT16 溢出、阈值偏置等评测术语，且没有说明数字来自上游 |
| AUDIT-H-11 | 1 | P3 | audit-docs.md | 「Nikon Z8 允许任意升级和回退，不受版本号影响」在四处写成事实。仓库里的真机记录只有从 05.00.p1、04.06.p1 升级到 05.01.p1 的 D1 到 D7，没有一次降级刷写（刷回 05.00.p1 或 C 3.11）。同一批文档又写「从本版本回退的路径还没有经过真机测试」。回退说明建立在一个本项目没有验证过的前提上。 |
| AUDIT-H-12 | 1 | P3 | audit-docs.md | 八处注释与实际不符或不完整。menus.py 第 7 到 9 行把 32 个被剔除钩子都叫直通桩，A2 8.1 节核实纯跳板只有 12 个。identity.py 第 23 到 24 行写上游身份「全部跳过」，AUDIT-B-04(a) 指出 card-wav 的 3 个字节是幂等写入。compose.py 第 33、426 行与 aud |
| AUDIT-H-13 | 1 | P3 | audit-docs.md | 三份历史分析文档的归档说明写「当前 V71.7-r31 底座」，当前是 r32；chain-0x4032e130.md 第 3 行已写 r32 的处理器 0x401EC618，第 5 行又写「当前 V71.7-r31 底座…0x401EC470」，互相矛盾。nfp-parity-r32.md 第 7 行写「底座内嵌的就是 NFP v0.5 |
| AUDIT-H-14 | 1 | P3 | audit-docs.md | 同一功能多个叫法。HDF：「高光柔焦 HDF」（README、用户指南、功能清单、帮助窗口）、「光学柔焦 HDF」（manual-verification 第 96、104、186 行，plan-device-stages 第 59 行）、「高光扩散效果」（功能清单第 13 行、帮助窗口第 128 行）。单点主体侦测：「单点主体侦测」「主 |
| AUDIT-H-15 | 1 | P3 | audit-docs.md | release-assets.md 第 174 行写生成预编译补丁「本机约 40 秒」，脚本现在还算 1920 种组合，本审计实测 5 分 47 秒；第 180 到 181 行「先更新 manifest 再继续」也与脚本自动写回 manifest 的做法不符。manual-verification.md 第 19 行写「放置非空文件 SA |
| AUDIT-H-20 | 2 | P3 | audit-docs.md | exe 已经重建四次，最近一次是 9e372fd 记录的 63,137,792 字节、acf59a25…，内嵌 device_verified 为 true 的清单。五处文档仍写它没有重建。release-assets.md 第 22 行的大小和哈希两列仍是「待 Windows 侧随新清单重建后填入」，括号里写「现有的 v1.1.0 构建 |
| AUDIT-H-21 | 2 | P3 | audit-docs.md | 清单的 device_verified 为 true 时，套件说明写「本版本 05.01.p1 已通过真机验证，五类主体识别模型与两类自动模式对象分类模型的检测效果也完成了真机验证」。签收记录（docs/manual-verification.md 第 376 到 390 行）写的是：用户按阶段整体确认，没有逐项记录；D8 场景 4 未通 |
| AUDIT-H-22 | 2 | P3 | audit-docs.md | 帮助窗口有 7 处写「本整合版本待真机确认」（第 122、133、134、147、148、166、196 行），涉及胶片颗粒与 HDF 对 .HIF 的效果、HDF 异步处理、拍后自动回看、实况照片关闭时连拍 9 张以上。现在构建出来的 exe 内嵌的清单是 device_verified 为 true。其中三项已经有了真机结论：颗粒与  |
| AUDIT-H-23 | 2 | P3 | audit-docs.md | 同一份文档里有两组数字互相矛盾。第 68 行写「暂存目录的 z8aio 仅含 4 个用户侧模块」，第 54 到 55 行写「KIT_SRC_MODULES 的八个用户侧模块」；release.py 第 2108 行起的 KIT_SRC_MODULES 有 8 个模块。第 70 行写「共 44 个白名单文件」，第 49 行和第 136 行写 |
| AUDIT-I-06 | 1 | P3 | audit-licenses.md | 命令行套件 `z8-modfusion-kit-v1.1.0.zip` 携带预编译补丁。补丁的 data 记录是 fenestra-z8（CC BY-NC-SA 4.0）、NikonFirmwarePatch（GPL-3.0-only）、z8-card-wav（GPL-3.0-only，含 GPL-3.0-or-later 文件）、spa |
| AUDIT-I-07 | 1 | P3 | audit-licenses.md | 三处陈述互不一致。（1）EXE 和套件被声明为 AGPL-3.0，AGPL 允许商业再分发。内嵌的补丁却含 CC BY-NC-SA 4.0 的材料（禁止商业再分发）和由 Microsoft YaHei 派生的数据。（2）没有任何地方为补丁文件 `Z_8_AIO_0501p1.patch` 本身声明许可，README 的 AGPL 只覆盖「 |
| AUDIT-I-08 | 1 | P3 | audit-licenses.md | 三件事。（1）EXE 和套件里指向源码的链接只有仓库主页 `https://github.com/GoldJohnKing/z8-modfusion`（main 分支），没有提交号或标签。EXE 不记录自己的源码提交和子模块提交。（2）构建输入不在仓库里：三份字体（gitignored）、F-LUT 压缩包、NFP toolkit、`ms |
| AUDIT-I-09 | 1 | P3 | audit-licenses.md | NOTICE 的许可类型、源码地址与哈希、工具链、configure 参数都与实际构建一致，有四处出入。（1）`DEMUXERS` 里的 `webm` 在 FFmpeg 9.0.2 的 configure 里不是组件名，`--enable-demuxer` 的这一项被静默忽略，WebM 实际由 matroska 解复用器处理。（2）NOT |
| AUDIT-I-10 | 1 | P3 | audit-licenses.md | `ffmpeg.exe` 是把 libavcodec 等库和 mingw-w64 运行库静态链接进一个可执行文件的形式分发的。LGPL-2.1 第 6 节要求随可执行文件给出显著声明和许可证副本（已满足：NOTICE 和 `LGPL-2.1.txt`），并且满足四种方式之一：附完整源码、三年有效的书面报价、转达上游的书面报价、或者在同一个 |
| AUDIT-I-11 | 1 | P3 | audit-licenses.md | 色彩图鉴（Chroma Atlas）的地址是 `https://legend-authentication-phoenix-assess.trycloudflare.com`，一个 Cloudflare 临时隧道域名。工具卡片只有一个「在线」标签，没有说明这是第三方服务、用户上传的照片会发送到该服务器、域名是临时的。点击后直接用系统默认浏 |
| AUDIT-I-12 | 1 | P3 | audit-licenses.md | 四处没有按哈希固定，或者没有固定。（1）Nuitka 在 Windows 上做 onefile 构建必须使用 Dependency Walker，首次构建时从 `https://dependencywalker.com/depends22_x64.zip` 下载 `depends.exe` 并在构建机上执行。Nuitka 4.4.2 的下 |
| AUDIT-I-13 | 1 | P3 | audit-licenses.md | 项目在清单、套件 README 和文档里声明预编译补丁「不携带原厂固件内容」，依据是对 Z8 C 3.11 stock MAIN 的 16 字节窗口检查（本组复核为 0 段）。这个检查的对照物只有 Z8 C 3.11。补丁携带 spaf v36-lite 的 arena，它与上游 `arena_v35.bin` 的 7,600 字节里有  |
| AUDIT-M-02 | 1 | P3 | 主审计组 | 启动拷贝窗口 [0x40200000, 0x40C00000) 的长度 0xA00000 恰好等于固定复制长度和第二块缓冲区的偏移，没有余量。底座已经把窗口开到上限，本项目叠加层在窗口内的最高地址是 0x40A382C0。 |
| AUDIT-A-04 | 1 | P4 | audit-hooks-partA1.md | 序列收尾函数的「后续指令不得漂移」自检只核对 0x40F9D070、0x40F9D074、0x40F9D07C 三个字，漏掉 0x40F9D078 的 `movk x8,#0,lsl#48` 和 0x40F9D080 的 `ret`。 |
| AUDIT-A-05 | 1 | P4 | audit-hooks-partA1.md | wanted() 在 m2_api 被调用时求值一次，fenestra 的 live_shutter_dispatch 在消息出队时再求值一次。两次之间 Live 录音状态从不接管变为接管时，card-wav 已经替换了回调，fenestra 出队时看到非原厂回调而不接管，自定义快门声会在 Live 录音刚开始时播放一次。 |
| AUDIT-A-06 | 1 | P4 | audit-hooks-partA1.md | 三处 Hook 可能在不同任务里执行，首次初始化没有互斥。设计文档 4.2 节已经分析：两个核同时进入冷路径时，读到「照片已写、视频未写」的那个核会提前写标记，第三个核可能短暂读到视频掩码为 0，随后自愈。 |
| AUDIT-A-07 | 1 | P4 | audit-hooks-partA1.md | 原厂有第三处版本串 "Ver.03.11.b0\0"（VA 0x44E8CB6F），r32 底座和合成 MAIN 都没有更新它。identity.py 的说明只记了两处身份串和尾部横幅。 |
| AUDIT-A-08 | 1 | P4 | audit-hooks-partA1.md | 上游文档把掩码所在的块说成「0x12 组、0xA03D5BFFC 起的设置块里条目之间的对齐空隙，默认填充不会碰」，并把 4 条 carrier 补丁说成无害遗留。实测掩码在 DS 组 0x0A 条目 0（条目表第 491 条）的银行 1 存储里，不是空隙；carrier 补丁劫持了两条真实原厂设置（本项目 extbank.py 已处理） |
| AUDIT-A-09 | 1 | P4 | audit-hooks-partA1.md | 合成 MAIN 里残留三处死代码：spaf 落空块里的原厂函数体拷贝、spaf 为链头写的处理器、r32 底座的 N-RAW 单项处理器。全镜像分支扫描都没有找到引用。 |
| AUDIT-A-12 | 1 | P4 | audit-hooks-partA2.md | 补丁把 cmp w27, #2 之后的 b.hi 改成无条件分支，受影响的是 w27 等于 0、1、2 三个值，不只是单点模式 1。上游补丁说明与本仓文档都只写「条件分支改成无条件分支」，没有写影响范围。模式 2 的改变与门控对模式 2 的放行配套；模式 0 的改变没有配套说明。 |
| AUDIT-A-13 | 1 | P4 | audit-hooks-partA2.md | 主审计组提供的交叉引用工具 xref.py 判定 b 与 bl 的掩码写成 ((w >> 26) & 0x3F) == 0b00101。bl 的 bits[31:26] 是 100101，与 0x3F 相与后等于 0b100101，永远不等于 0b00101，所以这个工具找不到任何 bl。用它查函数入口的调用者，只能看到尾调的 b，看不到 |
| AUDIT-A-14 | 1 | P4 | audit-hooks-partA2.md | skipped 里 0x4327C6B8 一条的说明是「Language35 offset directory shares byte-identical canonical array」。本组核对：0x4327C6B8 是语言指针表（0x4327C5A0 起 36 项）的第 35 项；它指向的 0x43279498 处的数据按字符串目录 |
| AUDIT-A-15 | 1 | P4 | audit-hooks-partA2.md | 用户文档写「Live Photo 录制期间不播放自定义 WAV 快门音」，没有说明这期间播放的是什么。按 src/z8aio/liveguard.py 的说明，这期间由底座接管，听到的是原厂音色，用户关了 Live 快门音则无声。用户选了自定义 WAV 之后拍实况照片，会听到与设置不符的原厂快门音，文档没有预先说明。 |
| AUDIT-B-03 | 1 | P4 | audit-conflicts.md | compose() 没有"身份必须最后写"的构建期不变式。变异实验 V3 把步骤 6 移到步骤 5 之前，构建成功，产出的镜像 Build ID 是 0xC9D831FD（对最终镜像复算应得别的值），末尾 13 字节仍是 card-wav 的 Ver.04.23.w0，而 compose 内部的全部断言都通过。当前代码的顺序是对的，所以现 |
| AUDIT-B-04 | 1 | P4 | audit-conflicts.md | 四处记录与实际不符，都不影响字节。(a) 三条 R4 身份条目的 action 写"上游全部跳过"，但 card-wav 的 3 个身份字节（0x410129FD、0x4164AA91、0x44F64955）是对账器判为 idempotent 并执行了写入，不是跳过；compose.py 的注释说明了这是有意保留的分支，对账表没有同步。( |
| AUDIT-C-08 | 1 | P4 | audit-upstream.md | No-Fenestra 路径的 Stage 0 直接写入这 17 个钩子，写入前不核对该地址的原有字节。同文件的 Fenestra 路径和 Stage 1 都有前像断言。 |
| AUDIT-C-09 | 1 | P4 | audit-upstream.md | 文档字符串要求输出目录「must not exist or be empty」，实现只做 mkdir(exist_ok=True)。在同一目录第二次运行时，nfp_backend.py 的 decode 命令用 xb 模式打开 stock.main，抛出 FileExistsError，构建以 traceback 结束。本组第一次运行复现 |
| AUDIT-C-12 | 1 | P4 | audit-upstream.md | 四个段接近或已经写满：.live_shutter 剩 0 字节，.filmsim 剩 288 字节，cardslot 代码区剩 52 字节，.live_extra 剩 260 字节。本项目将来升到上游新版本时，任何一段增长都会让链接断言失败。 |
| AUDIT-C-13 | 1 | P4 | audit-upstream.md | spaf 层把一块 41680 字节的代码从 0x40F3911C 起整体写入。这块代码以原厂代码为底，而底座在这一块里有一处 NFP rc.2 钩子：0x40F3E78C 的原厂指令 str w0, [x19, #0x378] 被底座改成 b 0x40951510。spaf 块写入后，0x40F3E78C 变成 mov w2, #0x8 |
| AUDIT-C-15 | 1 | P4 | audit-upstream.md | r32 发布为 C 4.17，但回移进来的代码注释里写的是别的版本号：C 4.67（z8_hdf_async.h 第 2 行、runtime.c 第 296 行、第 390 行、第 406 行）和 C 4.71（photo_hooks.c 第 2 行）。这表明修复来自另一个版本线。 |
| AUDIT-D-07 | 1 | P4 | audit-models.md | Z8M1 头 +0x20 字段在 700、740、750、754 的文件里是资源 ID，在 4 个鸟类文件里是版本号 2、3、3、4。 |
| AUDIT-D-08 | 1 | P4 | audit-models.md | run_verify 第 1437 行用字典推导按 output_sha256 反查组合，两个组合的升级包哈希相同时后者覆盖前者，没有检查唯一性。 |
| AUDIT-D-09 | 1 | P4 | audit-models.md | qdata.py 的模块说明与 BASELINE.md 第 74 行写了两个 QData 偏移，没有写它们怎么得到。仓库里没有任何文档记录 0x1CAF7E0 与 0x1BB0E30 的依据。 |
| AUDIT-E-02 | 1 | P4 | audit-build.md | `normalize_selection` 用 `variant not in CATEGORIES[key].variants` 判断变体，变体值是列表或字典这类不可哈希的对象时抛 `TypeError`。`run_build` 只捕获 `ValueError`。 |
| AUDIT-E-10 | 1 | P4 | audit-build.md | 进程在写临时文件时被硬杀，临时文件 `.Z_8_AIO_0501p1.bin.<随机串>.tmp` 留在输出目录里。下一次运行不清理它。 |
| AUDIT-E-11 | 1 | P4 | audit-build.md | 升级包和报告的权限是 `0600`。`NamedTemporaryFile` 以这个权限创建文件，`os.replace` 保留了它。 |
| AUDIT-E-12 | 1 | P4 | audit-build.md | 第 7 步的进度事件在盘上复核和报告写入之前发出。这两步失败时，界面进度已经显示 7/7。复用路径的第 6 步发出的键是 `repack`，但那条路径没有重封。 |
| AUDIT-F-06 | 1 | P4 | audit-gui.md | Python 的 WAV 解析器对「RIFF 块之后还有字节」「data 大小字段写 0 或 0xFFFFFFFF」的文件一律报「WAV 文件不完整」，不回落到 ffmpeg。前者是文件尾部多了内容，说它「不完整」不准确；后者是一些流式录音和下载工具留下的形态，ffmpeg 能正常读。 |
| AUDIT-F-07 | 1 | P4 | audit-gui.md | 选区全静音，或者输入只有 1 到 2 帧时，导出的 WAV 内容全零，界面照样显示「导出完成」。1 帧的输入导出只有 4 字节 PCM 的文件，时间框显示 0.000 到 0.000 秒，「总时长 0.000 秒」。 |
| AUDIT-F-08 | 1 | P4 | audit-gui.md | 创建 FENESTRA 目录失败时，进度条是 100%，步骤文字是「创建 FENESTRA 目录」，卡片是红色失败文字，里面带 out 目录的完整路径。三种状态互相矛盾。 |
| AUDIT-F-09 | 1 | P4 | audit-gui.md | 启动阶段的异常弹窗直接显示完整的 Python traceback。`model-info.json` 内容损坏时 `load_resources` 不检查，`App()` 构造时抛 `JSONDecodeError`，程序无法启动，用户看到的是堆栈。 |
| AUDIT-F-10 | 1 | P4 | audit-gui.md | 正常运行时不核对配套工具、字体、许可文本的固定哈希，只检查文件存在。固定哈希只在构建数据目录时和编译模式的 `--verify-bundle` 里核对。 |
| AUDIT-F-11 | 1 | P4 | audit-gui.md | 导出时同名文件直接覆盖，没有确认。中文文件名的默认导出名会丢掉全部中文，不同的中文源文件常常得到同一个默认名 `shutter_sound.wav`，第二次导出会静默覆盖第一次。 |
| AUDIT-F-12 | 1 | P4 | audit-gui.md | 「色彩图鉴」的在线地址写死为 `https://legend-authentication-phoenix-assess.trycloudflare.com`。`trycloudflare.com` 是 Cloudflare 的临时隧道域名，隧道重启后域名会变。 |
| AUDIT-F-13 | 1 | P4 | audit-gui.md | 后期 F LUT 压缩包里的 `README.md` 有四个链接指向 `../docs/…`，压缩包里没有这些文件。 |
| AUDIT-F-14 | 1 | P4 | audit-gui.md | 进程在写盘途中被强制结束时，out 里会留下一个 `.Z_8_AIO_0501p1.bin.<随机名>.tmp`，或者一个没有 verification.json 和 FENESTRA 目录的升级包。启动时不清理。 |
| AUDIT-F-22 | 2 | P4 | audit-gui.md | 只用鼠标悬停显示说明卡片时，卡片窗口被激活，键盘焦点进入卡片，落在卡片里的 `QScrollArea` 上。鼠标移开、卡片关闭后，`dismiss()` 把焦点设到问号按钮。用户原来的键盘焦点位置（例如「生成并校验」按钮或某个下拉框）丢失。设计里只有点击显示才交焦点，悬停显示得到的是同样的结果。 |
| AUDIT-F-23 | 2 | P4 | audit-gui.md | 说明卡片显示期间，问号按钮所在的页面被切走（例如用键盘触发生成，界面进入第二步），卡片不会关闭，留在第二步页面上面。悬停定时器触发时如果问号按钮已经被隐藏，卡片照样按按钮原来的位置弹出。 |
| AUDIT-F-24 | 2 | P4 | audit-gui.md | 说明卡片的「默认」标签标在 `category_info["default_variant"]` 对应的版本后面，这个值取自 `model-info.json`。下拉框的默认项取自注册表（`DEFAULT_SELECTION`）。`load_model_info()` 校验类别键集合、变体键集合、分组和代码里的顺序表，不校验 JSON 的 |
| AUDIT-F-25 | 2 | P4 | audit-gui.md | 窗口宽度固定 760 像素。文件名标签没有自动换行，也没有省略号，文件名超过约 40 个汉字时文字被直接切掉，只能把鼠标停在标签上看悬停提示。第一轮窗口可以拖宽，现在不能。 |
| AUDIT-F-26 | 2 | P4 | audit-gui.md | 440d5c8 把「后期 F LUT 包」改成「视频后期 F LUT 包」，界面和三份文档改了，有三处没有跟上。用户指南第 131 行的标题改了，同一行里的「65 阶后期 LUT 压缩包」没有改。`scripts/build_gui_data.py` 的模块说明仍写「一个后期 LUT 压缩包」（用户看不到）。`BASELINE.md` 第 |
| AUDIT-G-15 | 1 | P4 | audit-tests.md | 见第 9 节：辅助代码重复、四个过长的文件、依赖开发机产物、默认运行跳过 GUI 用例、时间敏感断言、ruff 8 条告警、`WriteSet.apply` 是没有调用方的代码却被两条用例测试（变异 G-X05 只被它们检出）。 |
| AUDIT-G-22 | 2 | P4 | audit-tests.md | 几处断言比对的是代码自己的文字或常量，不是用户看到的结果。`test_model_card_rules_live_in_the_theme_stylesheet` 把样式表的规则整段逐字比对；主题切换测试的后半断言 `popover.styleSheet()` 里有深色的颜色值、每个标签的 `styleSheet()` 是空串；固定尺寸的 |
| AUDIT-H-16 | 1 | P4 | audit-docs.md | 明显违反平实要求的句子 10 处，见第 7 节。主要是没有事实的程度词（「全面提升」「大幅增强」「显著增强」「全能首选」「进一步的改进」）、空话（README 第 114 行）、比喻（「封包骨架」）、真机操作步骤里的函数名与变量名（plan-device-stages.md 第 64、74 到 76 行）。 |
| AUDIT-H-17 | 1 | P4 | audit-docs.md | 「目前没有公开的 ZF_GRAIN.BIN 获取方法和途径，所以这项功能没有在真机上验证」在 6 份文档里出现 12 次。「问号说明卡片只显示文字」在 5 份文件里出现 8 处、4 种写法，其中用户指南把它放在「已知限制」里，它不是限制。release-assets.md 第 40 行一个单元格里记了白名单数量的 6 次变化。 |
| AUDIT-H-18 | 1 | P4 | audit-docs.md | 历史评审里停在旧版本或被推翻的结论见第 4.3 节。2026-12-12 全面评审的「五个模型与 a42d184 一致」已被 ba7270a6 取代；2026-12-13 三份 r31 评审的地址与放行结论只对 r31 有效；2026-12-15 文档核验报告第 1 到 7 节核验的是 0x81EF5A99 时期的文档，第 8 节的 24 |
| AUDIT-H-24 | 2 | P4 | audit-docs.md | 三点。第一，912cbec 把「本次构建」那一行直接换成新的哈希 2a0f2afb…，299e8da 记录的 exe（63,135,744 字节，934691e5…）在当前文档里没有留下记录，只能在 git 历史里找到。设计 1 的 4.4 要求原来的「本次构建」改称「前一版构建」。第二，主检出还有两个 exe 没有记录：build/gu |
| AUDIT-H-25 | 2 | P4 | audit-docs.md | 两份设计与实现一致，计划文档有四处没有跟上实现。第一，计划 2 Task 2 步骤 3.1 写主窗口先 setMinimumSize(0, 0) 和 setMaximumSize(16777215, 16777215) 再 setFixedSize；实现是 setMinimumSize(648, 0) 和 setMaximumSize(6 |
| AUDIT-H-26 | 2 | P4 | audit-docs.md | 四点。第一，四份文档写「V5 固定 12 步按键巡检没有在这个冻结上执行」。第一轮 audit-verification.md 第 13 节记录这项巡检在 2026-12-16 04:30 执行并通过。这句话在 fdbd9b8 写入时（00:44）属实，58f0894 更正时（09:54）已经过时。第二，README.md 第 59 行和 |
| AUDIT-H-27 | 2 | P4 | audit-docs.md | 第二回退包的位置写的是一个 worktree 的本机路径 /home/gjk/.local/share/opencode/worktree/d0ebfd/r32-integration-design/build/archive-0x3F36A3C0/，文档接着写「这个目录只在 worktree 里，不在 git 里，删除 worktree |
| AUDIT-H-28 | 2 | P4 | audit-docs.md | 范围内的用户文档新增文字里有三处内部细节。「z8-qemu 自动化冒烟（V1 到 V3c）」出现在 README.md 第 7 行、用户指南第 5 行和功能清单第 7 行，V1 到 V3c 是项目内部的核验编号。README.md 第 119 行的英文摘要写「one D8 scene did not pass」，D8 是内部的真机阶段编号 |
| AUDIT-I-14 | 1 | P4 | audit-licenses.md | EXE 带了 spaf 对应的 `GPL-3.0.txt`（帮助窗口把 spaf 映射到这份共享文本），没有带 spaf 的 `NOTICE`。那份 NOTICE 含 Nikon 衍生片段的说明和上游的免责声明。EXE 也没有带 `refs/z8-card-wav/z8cardwav/NOTICE`（s3lemming 的 Z9 上游署名 |
| AUDIT-I-15 | 1 | P4 | audit-licenses.md | 记录三点可以确认的信息。（1）锁定的 PySide6-Essentials 6.12.1（Qt 6.12.1）是 Qt 两条安全公告 CVE-2026-116337（Qt Network 的 HTTP 响应处理）和 CVE-2026-114369（Qt WebSockets 握手）的修复版本，两条公告都写「update to Qt 6.8 |
| AUDIT-I-16 | 1 | P4 | audit-licenses.md | GUI 没有显示版权声明、无担保声明和「可以依本许可证再分发」的文字，只有查看许可证的入口。AGPLv3 第 0 节对 Appropriate Legal Notices 的定义要求这三样。帮助窗口也没有写本项目与 Nikon 没有关联、不获得 Nikon 的支持或保修（README 和套件 README 有）。 |
| AUDIT-I-17 | 1 | P4 | audit-licenses.md | （1）README 写「AGPL-3.0」，`LICENSE` 的样板声明写的是 or-later，`pyproject.toml` 没有 license 字段，建议统一写成 AGPL-3.0-or-later 并补上 SPDX 标识。（2）`assets/github.svg` 的路径数据与 primer/octicons 当前 mai |
| AUDIT-M-03 | 1 | P4 | 主审计组 | 仓库没有 ruff 配置。全仓运行 ruff check 得到 14134 条，因为子模块目录也被扫描。src/z8aio 有 3 条、tests 有 8 条告警，与文档「零告警」的说法只在「改动的文件」这个口径下成立。 |
| AUDIT-M-04 | 1 | P4 | 主审计组 | 精简 FFmpeg 的两次构建只差 PE 头时间戳的 3 个字节，功能可复现但不是逐位可复现。manifest 的 binary_sha256 只用于本机缓存一致性，不能作为发布二进制的固定身份。 |
| AUDIT-M-05 | 1 | P4 | 主审计组 | G 组在机器满载时运行变异实验，观察到 5 次 pytest 进程段错误和 20 个作业的确定性校验失败（CRC、SHA-1、哈希不符），空闲时重跑全部通过，根因没有查明。主审计组在满载时运行的冻结流水线（12 个并行进程）结果逐字节稳定。 |

## 全部条目

### AUDIT-C-01

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-D-01

来源：audit-models.md（第 1 轮）

- 严重程度：P2
- 所属模块：scripts/build_release_patch.py（发布清单生成）
- 受影响文件：scripts/build_release_patch.py、release-manifest.json
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：所有由该脚本生成的清单。当前是 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：无（构建脚本）
- 问题描述：第 263 行用 raw_manifest.get("device_verified", True) 生成新清单的真机验证字段。输入清单缺这个字段时输出 true。输入清单有这个字段时原样沿用，不检查模型、底座或组合表是否已经更换。
- 独立核验过程：读代码。用 14_check6.d.py 做两个实验：把清单的 device_verified 删掉后求值 get 的默认值，结果是 True。把同一份清单交给 release.load_manifest，抛出 ManifestError。
- 实际代码或机器指令证据：scripts/build_release_patch.py 第 263 行。src/z8aio/release.py 第 200 到 206 行对缺失或非布尔值一律拒绝。
- 根本原因：脚本绕过 load_manifest 直接读 JSON，并且把上一版的状态字段当成与内容无关的常量传递。
- 触发条件：开发者的输入清单缺字段，或者上一版清单是 true 之后换了模型或底座而没有手动改回 false，然后运行脚本并发布。
- 实际影响：新清单与命令行套件 README 会写“已完成真机验证”，而产物没有验证过。当前清单是 false，没有触发。
- 是否可能影响刷机或设备安全：不影响刷写过程。影响的是用户对验证状态的判断。
- 目前测试是否能够发现：tests/test_release_tool.py 第 153 行只测 load_manifest 拒绝缺字段，没有测试脚本的输出。
- 修复建议：脚本改为调用 load_manifest 校验输入，或者字段缺失时直接报错退出。模型、底座或组合表变化时把字段重置为 false，并在脚本输出里提示。
- 修复后需要增加的测试：输入清单缺 device_verified 时脚本必须失败且不写文件。输入 true 且模型哈希变化时输出必须是 false。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-20

来源：audit-gui.md（第 2 轮）

- 严重程度：P2
- 所属模块：主窗口尺寸与布局（固件页第一步、配套工具页）
- 受影响文件：src/z8aio_gui/app.py（`_apply_size_hint()` 第 699 到 714 行、`_relayout()` 第 670 到 697 行、`_compute_firmware_expanded_max_height()` 第 487 行起）
- 受影响提交：32d7ef3（窗口尺寸固定）；6e04df1（配套工具页高度取展开态固件页的高度，第一轮范围内的提交）；f664a6b（卡片重设计后增高 15 像素）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：主窗口的高度只由内容决定，不与屏幕比较。配套工具页恒为 916 像素高，不需要选文件，也不需要展开卡片；固件页在「已选文件且展开模型卡片」时也是 916 像素。32d7ef3 之后窗口不能缩小。配套工具页的内部滚动区域最高只能到展开态固件页的高度，滚动范围 95 像素，滚到底以后最后一张卡片（快门声剪辑工具）仍在窗口的 696 到 894 像素处，按钮在 717 到 758 像素处。固件页不在滚动区域里，「生成并校验」按钮在 853 到 894 像素处。屏幕矮的时候这些控件落在任务栏以下，鼠标点不到。
- 独立核验过程：`08_main_window_rows.f2.py` 在真实数据目录的主窗口里量折叠按钮、7 个下拉、「恢复默认」和「生成并校验」的纵向位置；`f2_11_tools_page.py` 量配套工具页滚动到底后 5 张卡片和按钮的位置；`f2_12_tools_resize.py` 在 bb910332 和 47ae8cc 的副本上各跑一次，比较窗口能不能缩小、缩小后滚动范围变不变。
- 实际代码或机器指令证据：`main-window-rows.f2.json`、`tools-page.f2.json`、`tools-resize-r1.f2.json`、`tools-resize-r2.f2.json`。按工作区高度减标题栏 31 像素估算可见的客户区高度：1366 乘 768 是 697，1920 乘 1080 的 125% 是 785，150% 是 641。配套工具页滚到底后，「快门声剪辑工具」的按钮在 717 到 758：1366 乘 768 下在工作区以下 20 像素，1080p 150% 下整张卡片都在工作区以下。固件页展开且已选文件时，「生成并校验」在 853 到 894：1080p 的 125% 和 150% 下都在工作区以下。折叠且已选文件时窗口高 517，上表所有屏幕都放得下。`_apply_size_hint()` 里没有任何读取屏幕的代码。
- 根本原因：`_apply_size_hint()` 把高度设成 `heightForWidth` 的结果，没有上限；固件页没有滚动区域；配套工具页滚动区域的高度在构造时就按展开态固件页的高度固定下来（`_tools_scroll.setFixedHeight(...)`），窗口变矮或屏幕变矮都不会重新计算。
- 触发条件：屏幕工作区减去标题栏后不到约 900 像素：1366 乘 768（任何缩放）、1920 乘 1080 的 125% 和 150%、2560 乘 1600 的 200%。
- 实际影响：这些屏幕上，配套工具页的快门声剪辑工具入口按钮鼠标点不到；展开模型卡片后「生成并校验」鼠标点不到。程序启动时窗口在居中偏上 40 像素处，把窗口拖到屏幕最上沿能多露出约 80 像素，但不足以解决。键盘 Tab 可以移到这些按钮再按空格或回车；固件页可以先折叠卡片再生成，选过的变体保留。这个条件在 bb910332 已经存在（当时窗口高 901，按钮在 702 到 743 和 838 到 879 像素处，同样落在这些屏幕的工作区以外），本轮增高 15 像素并明确固定。
- 是否可能影响刷机或设备安全：否。生成的固件不受影响。
- 目前测试是否能够发现：不能。`test_main_window_size_is_fixed_and_follows_content` 只验证最小尺寸等于最大尺寸，`test_tools_page_is_capped_to_expanded_firmware_height_and_scrolls_by_wheel` 验证的是工具页高度等于展开态固件页高度。没有任何测试在矮屏幕条件下检查控件是否可达。
- 修复建议：`_apply_size_hint()` 里把高度上限设成 `screen.availableGeometry().height()` 减去标题栏的高度；固件页的内容放进滚动区域，或者展开卡片时限制卡片区域的高度并让它内部滚动；配套工具页的滚动区域高度按窗口的实际高度算，不按展开态固件页的高度固定。
- 修复后需要增加的测试：把屏幕高度做成可替换的入口（现在只有说明卡片的 `_max_height()` 是），在客户区 600 像素高的模拟屏幕上断言：主窗口高度不超过屏幕；配套工具页滚到底后最后一张卡片的按钮在窗口内；固件页展开且已选文件时「生成并校验」可以滚动到窗口内。
- 验证状态：部分验证。几何数值来自 Linux offscreen 平台，字体是程序内嵌的 Sarasa Ui SC 和 Cascadia Mono；屏幕工作区高度和标题栏高度是估算；Windows 上没有实测。
- 结论置信度：中。问题存在是确定的；具体在哪些屏幕配置下出现取决于 Windows 上标题栏和任务栏的实际高度。严重程度按最坏合理情形给出：常见笔记本分辨率下有一个功能入口鼠标点不到。

### AUDIT-G-01

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

### AUDIT-H-01

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

### AUDIT-I-01

来源：audit-licenses.md（第 1 轮）

- 严重程度：P2
- 所属模块：许可证（项目自身 LICENSE）
- 受影响文件：`LICENSE`、`src/z8aio/release.py`（套件复制 LICENSE，README.txt 写「见 LICENSE」）、`src/z8aio_gui/__init__.py`（`LICENSE_SOURCES` 第一项）、`src/z8aio_gui/help_window.py`（组件表把它标为「AGPL-3.0」）、`build/gui-data/licenses/LICENSE`
- 受影响提交：7c66746（LICENSE 最后修改，早于基准提交，审计范围内没有改动）、目标提交 `bb910332` 仍按现状分发
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：根目录 `LICENSE` 不是 FSF 的 AGPL-3.0 原文。它比权威文本少 5,092 字节，前言缺 3 段，第 0 到 11 节和第 13、14、17 节都有改动。部分措辞来自 GPLv2 或 GPLv3，至少一句的意思与原文相反。这份文件随源码仓库、命令行套件和 EXE 三种形式分发。
- 独立核验过程：从 gnu.org 下载 `agpl-3.0.txt`（34,523 字节）和 `gpl-3.0.txt`，与项目 `LICENSE`（29,431 字节）逐行比较（`build/audit-exp-i/exp_i9c_license_agpl.py`）。完整差异保存为 `docs/review/audit-evidence/license-agpl-diff.i.txt`（489 行）。
- 实际代码或机器指令证据：项目文本 466 个非空行里，336 行（72.1%）能在权威 AGPLv3 里逐行找到，130 行（27.9%）在 AGPLv3 和 GPLv3 里都找不到。权威文本 544 个非空行里，208 行不在项目文本中。具体例子有六个。（1）第 6 节 Installation Information 的定义，原文是「The information must suffice to ensure that the continued functioning of the modified object code is in no case prevented or interfered with solely because modification has been made.」，项目文本是「...to ensure that the continued functioning of modified or unmodified versions of the work is prohibited solely because modifications have been made.」。（2）第 7 节 a) 项写「terms of sections 7 and 8 of this License」，AGPLv3 原文是 sections 15 and 16，「7 and 8」是 GPL-2.0 第 7 节的措辞。（3）第 2 节「Sublicensing is not allowed; section 10 makes it unnecessary」整段缺失。（4）第 11 节关于在网络服务器提供源码的段落、第 13 节第一段「This Corresponding Source shall include the Corresponding Source for any work covered by version 3 of the GNU General Public License that is incorporated pursuant to the following paragraph」被换成了 GPLv3 的段落。（5）第 6 节 User Product 的定义有重复和错接，「(3) anything designed or sold for incorporation into a dwelling」出现了两次。（6）样板声明里有拼写重复「that it it will be useful」。
- 根本原因：`LICENSE` 不是从 gnu.org 复制的原文，是凭记忆重写的文本。
- 触发条件：任何人读取随程序分发的许可证文本，或者依赖它判断权利义务。
- 实际影响：接收者拿到的许可证副本不是文件里声明引用的那一份（声明写的是「GNU Affero General Public License as published by the Free Software Foundation」）。AGPLv3 文件自身写明「changing it is not allowed」。按改写文本和按原文执行，在专利条款、网络源码、安装信息等处的义务不一样。项目的真实许可意图只能从 README 和文件末尾的声明推断。这个问题不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。`tests/` 里没有任何检查 `LICENSE` 内容或哈希的测试（`tests/test_gui_app.py` 用占位文本）。
- 修复建议：用 gnu.org 的 `agpl-3.0.txt` 原文替换根目录 `LICENSE`，不改动正文。重新组装命令行套件并重建 EXE。在构建脚本或测试里固定 `LICENSE` 的 SHA-256。
- 修复后需要增加的测试：断言 `LICENSE` 的 SHA-256 等于 gnu.org 原文的 SHA-256，套件和 EXE 数据目录里的副本与根目录文件相同。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-02

来源：audit-licenses.md（第 1 轮）

- 严重程度：P2
- 所属模块：外部资源（expeed7-models 模型文件）
- 受影响文件：`refs/expeed7-models`（`optimized_models/ipu/` 9 个文件，`optimized_models/neupro_s/` 6 个文件）、`src/z8aio/pcnnp.py`、`src/z8aio/qdata.py`、`src/z8aio/models.py`、`scripts/build_gui_data.py`、`src/z8aio/release.py`（`_build_kit_inner`）、`src/z8aio_gui/model_catalog.py`、`build/gui-data/models/`
- 受影响提交：505be07（范围内把子模块指针从 `a42d184` 更新为 `ba7270a`）、6b58867（加入 6 个 QData 模型，模型总数变为 15 个）、模型随套件和 EXE 分发的做法早于基准提交
- 涉及固件版本及 Build ID：05.01.p1，基础补丁 0x97D1176C，默认组合 0xF9CAEA98
- 涉及固件地址：模型作为独立文件分发，不在基础补丁内。合成 MAIN 中的写入位置见 `BASELINE.md`（QData Animal 偏移 `0x1CAF7E0`，Vehicle 偏移 `0x1BB0E30`）
- 问题描述：套件和 EXE 分发 15 个 expeed7-models 优化模型文件，合计 18,821,194 字节。上游仓库没有任何许可证声明。模型文件里含有 Z8 C 3.11 原厂固件的连续字节段，QData 模型的前 64 字节文件头与原厂固件完全相同。项目文档已经把这件事列为发布前待办（`docs/release-assets.md` 第四节第 6 项），目标提交下的分发物仍然带有这些文件。
- 独立核验过程：在上游的 `README.md`、`README.zh-CN.md`、`MANIFEST.json`、`SHA256SUMS.txt` 里检索 license、许可、版权、copyright、permission、redistribut，结果为空。用项目自己的 16 字节 gram 索引（`z8aio.release._gram_index`）把每个模型文件当作一条 data 记录对照 `build/inputs/stock_main.bi`。再把模型与上游 `e7_weights/` 里的原厂权重按位置对齐比较（`build/audit-exp-i/exp_i2_models.py`，输出 `exp_i2.out`）。
- 实际代码或机器指令证据：`PCNNP700.BIN` 有 76,551 个 16 字节窗口命中，覆盖 156,819 字节（12.05%），5,899 段，最长 1,437 字节。`PCNNP744_V4.BIN` 覆盖 103,490 字节（6.70%），最长 3,130 字节。`QDATA_ANI_V2.BIN` 覆盖 116,839 字节（10.79%），最长 1,830 字节。上游 `e7_weights` 的 7 个原厂权重在 `stock_main.bi` 中整体存在，例如 `pcnnp_700_people.bin` 在偏移 32,309,248。对齐比较：IPU 模型在偏移 +112 或 +176 时有 26.1% 到 39.2% 的字节与原厂权重相同。QData 模型长度相同、偏移 0，有 47.1% 到 48.7% 的字节相同（含共同的零填充区），前 48 字节全部相同。模型文件里没有 Nikon、EXPEED 之类的可打印字符串。
- 根本原因：上游没有许可证。「原厂内容零泄漏」的复制指令机制只作用于预编译补丁，模型作为独立文件分发，不经过这个机制。
- 触发条件：分发套件 zip、EXE，或者 Release 上的单独模型文件。
- 实际影响：没有许可授予意味着权利人默认保留所有权利，再分发这些文件缺少授权。文件里还有原厂固件字节。本组不做法律认定，是否构成侵权证据不足。最坏合理情形是权利人提出异议，仓库和 Release 被要求下架，用户无法取得工具和源码。这个问题不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。测试只校验模型哈希等于期望值。
- 修复建议：发布前取得 YCX81 与 RdWing 的书面许可，并在 Release 说明和帮助窗口里记录许可来源。拿不到许可时，从套件和 EXE 里移除模型文件，只保留原厂模型选项。文档里如实写出模型文件含原厂固件字节段。
- 修复后需要增加的测试：在 `build_gui_data.py` 和 `build_kit` 里增加一个显式开关，模型许可未确认时构建失败。增加一个测试，报告每个模型文件中 16 字节以上原厂子串的段数和字节数。
- 验证状态：已验证（事实部分），许可定性证据不足
- 结论置信度：事实高，不下法律结论

### AUDIT-I-03

来源：audit-licenses.md（第 1 轮）

- 严重程度：P2
- 所属模块：外部资源（字体，底座构建输入）
- 受影响文件：`src/z8aio/base.py`（第 29 行 `DEFAULT_FONT = Path("/mnt/c/Windows/Fonts/msyh.ttc")`）、`refs/fenestra-z8/research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/work/font-zh/build_cjk_hif.py`、`BASELINE.md`（第 52、66、70 行）、`docs/release-assets.md`（没有对应条目）、`build/aio/Z_8_AIO_0501p1.patch`、`build/gui-data/Z_8_AIO_0501p1.patch`
- 受影响提交：d9396bc（范围内把 fenestra-z8 指针更新到 r32 `c027a6b`）、64e1881（`base.py` 最后修改）
- 涉及固件版本及 Build ID：底座 04.17.p0（0xB5D0BEF5）、05.01.p1 基础补丁 0x97D1176C，默认组合 0xF9CAEA98
- 涉及固件地址：VA `0x408C6000`（文件偏移 `0x766000`），长 569,095 字节。VA `0x40B8A000`（文件偏移 `0xA2A000`），长 483,182 字节
- 问题描述：预编译补丁 `Z_8_AIO_0501p1.patch` 携带两段补充中文字体数据。底座构建的第 3 阶段（FontCJK-ZhUI）用 fenestra-z8 的 `build_cjk_hif.py` 读取 Windows 的 Microsoft YaHei（`msyh.ttc`）的 TrueType 字形轮廓，转换成固件的原生字体格式（hif）。这是矢量轮廓数据的格式转换，不是光栅化。补丁以 data 记录携带其中 828,629 字节，占补丁全部 data 记录字节的 35.9%。项目的许可清单和发布说明没有提到这项内容，也没有给出这个字体的再分发依据。
- 独立核验过程：把补丁应用到 `stock_main.bi`，比较两个窗口与主审计组构建目录 `build/base-r32/stage3/fonts/` 里的 `cjk_ext_1.hif`、`cjk_ext_2.hif`。再在本组目录 `build/audit-exp-i/fonts/` 用同一个上游脚本加 `/mnt/c/Windows/Fonts/msyh.ttc` 重新生成，比较哈希（`build/audit-exp-i/exp_i6a_font_in_patch.py`，输出 `exp_i6a.out`）。
- 实际代码或机器指令证据：`target[0x766000:+569095]` 与 `cjk_ext_1.hif` 相同，`target[0xA2A000:+483182]` 与 `cjk_ext_2.hif` 相同。stock 在这两个窗口全零。补丁在这两个窗口的记录是 data 447,652 加 380,977 字节，copy 8,764 加 7,264 字节。`build/aio/main.main` 带有相同数据。`build/gui-data/` 里的补丁与 `build/aio/` 的补丁逐字节相同。`msyh.ttc` 大小 19,704,352 字节，SHA-256 `d79c55e6…`，与 `BASELINE.md` 的记录一致。重新生成的两份 hif 与构建目录里的逐字节相同（SHA-256 `efca043d…`、`d3f624c6…`），脚本输出 `total_new_glyphs = 3603`。`build_cjk_hif.py` 的文件头写明「Uses Microsoft YaHei Regular (msyh.ttc, 2048 UPM ...) least-squares fitted against Nikon Z8 stock Font[2]」，`TtfSource` 类是「Pure-Python TrueType (.ttf / .ttc) simple-outline & composite-decomposing reader」。
- 根本原因：为了逐字节复现上游 r32 底座的哈希，项目把 `msyh.ttc` 固定为构建输入，这个输入产生的数据进入了分发物。许可清单按组件的源码仓库来列，没有按分发物里实际带着的数据来源来列。
- 触发条件：分发套件、EXE，或者 Release 上的补丁文件。
- 实际影响：分发物里带有从 Microsoft 专有字体派生的字形轮廓数据。Microsoft 随 Windows 提供的字体的许可条款，本次审计没有取得原文，是否存在许可问题证据不足，本组不下侵权结论。可以确定的是：这项内容没有披露，没有记录的授权依据。上游构建器支持改用 Noto Sans CJK（OFL），项目为了复现哈希没有用它。最坏合理情形是需要换字体重建底座、重新冻结并重新验证，或者补丁被要求撤回。这个问题不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。`tests/test_base.py` 只要求字体文件哈希等于 `msyh.ttc`。
- 修复建议：两条路。(a) 用 Noto Sans CJK 重建底座并重新冻结，底座哈希会变，冻结验证要重做。(b) 短期在 `docs/release-assets.md`、帮助窗口和 Release 说明里如实披露补丁含 Microsoft YaHei 派生字形数据，把许可问题列入人工确认清单并记录决定。
- 修复后需要增加的测试：增加一个测试，列出补丁 data 记录中来自各外部输入的字节区间和来源（字体、spaf arena、card-wav 单元等），来源清单变化时测试失败。
- 验证状态：已验证（数据流），许可定性证据不足
- 结论置信度：事实高，不下法律结论

### AUDIT-I-04

来源：audit-licenses.md（第 1 轮）

- 严重程度：P2
- 所属模块：供应链与随 EXE 分发的许可文本（运行时组件）
- 受影响文件：`src/z8aio_gui/__init__.py`（`LICENSE_SOURCES`）、`assets/`（没有 Python、OpenSSL、zstandard、Qt 第三方组件的许可文本）、`scripts/build_gui_exe.ps1`、`src/z8aio_gui/help_window.py`（`COMPONENTS` 表）、`docs/release-assets.md`
- 受影响提交：8b46831（`LICENSE_SOURCES` 和构建脚本在范围内的最后修改）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：Nuitka 单文件 EXE 里除了 PySide6 和 Qt，还带有 Python 运行时（`python313.dll`）、OpenSSL 3（`libcrypto-3-x64.dll`）、onefile 引导程序里的 zstandard，以及 Qt DLL 内置的 PCRE2 和 FreeType。这些组件的许可证（PSF-2.0、Apache-2.0、BSD-3-Clause、FTL）要求二进制再分发时保留版权声明和许可证文本。随 EXE 分发的 16 份文本里没有这些内容，帮助窗口的组件表也没有列出这些组件。
- 独立核验过程：读 `docs/analysis/gui-exe-build.md` 第四节的发布目录清单。下载 uv.lock 锁定的 PySide6-Essentials 6.12.1 wheel 和 Nuitka 4.4.2 sdist（哈希与 uv.lock 一致），检查 wheel 的许可目录、`METADATA` 和 SBOM。用 `strings` 在 `Qt6Core.dll`、`Qt6Gui.dll` 里找第三方库标识。在 Nuitka 4.4.2 源码里检索把许可文件复制进发布目录的代码（`build/audit-exp-i/exp_i10a_download_locked.py`、`exp_i10b_sbom.py`）。
- 实际代码或机器指令证据：`gui-exe-build.md` 第四节写「Python 运行时：`python313.dll`、`libcrypto-3-x64.dll`（算 SHA-256 要用）」。PySide6 wheel 的 `dist-info/licenses/` 只有 `LicenseRef-Qt-Commercial.txt`，`METADATA` 的 License-Expression 是「LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only」，wheel 里没有 LGPLv3 正文，也没有 Qt 的 `LICENSES/` 目录。`Qt6Core.dll` 含 PCRE2 的错误信息字符串，`Qt6Gui.dll` 含 `QFreeTypeFontDatabase` 和 `FT_*` 类型名。Nuitka 4.4.2 源码里与 LICENSE 有关的代码只有安装器的许可页选项（`nuitka/options/OptionParsing.py` 第 2431、2611 行）和 `nuitka/installer/backends/NsisBackend.py`）。`LICENSE_SOURCES` 的 16 项里没有 PSF、Apache-2.0、BSD-3 的文本。
- 根本原因：许可清单按「有源码仓库的上游组件」建立，没有按「EXE 负载里实际有哪些二进制」建立。
- 触发条件：分发 EXE。
- 实际影响：Apache-2.0 第 4 节要求随二进制分发给接收者一份许可证副本并保留全部声明。PSF 许可要求在 Python 的衍生版本里保留许可协议和版权声明。BSD-3-Clause 和 FTL 要求在二进制分发中复制版权声明和免责声明。这些形式义务目前没有满足。实际风险低，修复成本低。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。`scripts/build_gui_data.py` 只检查 16 个文件存在。
- 修复建议：向 `LICENSE_SOURCES` 增加 Python 的 PSF 许可、OpenSSL 的 Apache-2.0 文本、zstandard 的许可文本、Qt 内置第三方组件的声明清单（从 Qt 源码的 `qtbase/LICENSES` 等目录汇总）。在帮助窗口组件表里列出 Python、OpenSSL、zstandard、Qt 第三方组件和 Nuitka（AGPLv3 加 Nuitka Runtime Library Exception）。
- 修复后需要增加的测试：对 standalone 构建目录里的每个 DLL 和 EXE 做清单比对，负载里的第三方二进制都必须在许可清单里有对应条目。
- 验证状态：部分验证。工作区没有实际构建出的 EXE（没有 `build/gui/`），Python 和 OpenSSL 两个 DLL 的存在依据是项目文档记录的 standalone 目录清单。Qt DLL 内置第三方库的完整清单没有枚举，只确认了 PCRE2 和 FreeType。zstandard 的许可原文没有读。
- 结论置信度：中

### AUDIT-I-05

来源：audit-licenses.md（第 1 轮）

- 严重程度：P2
- 所属模块：配套工具（LUT → NP3）
- 受影响文件：`src/z8aio_gui/companion_tools.py`（`lut_to_np3` 条目）、`refs/lut-to-np3`（`1c9efdc`）、`build/gui-data/tools/LUT-to-NP3.html`、`src/z8aio_gui/help_window.py`（组件表标注「上游无 LICENSE」）、`docs/release-assets.md`
- 受影响提交：9b0f31f（新增配套工具子模块和目录）、69aef66（`companion_tools.py` 最后修改）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：EXE 内嵌 `LUT-to-NP3.html`（11,938,038 字节）并随程序分发。上游仓库 YCX81/lut-to-np3 没有 LICENSE 文件，两个 README 只列出它使用的第三方 MIT 项目，没有对本项目代码的许可声明。帮助窗口显示「上游无 LICENSE」，`docs/release-assets.md` 写明风险，分发继续进行。
- 独立核验过程：用 `git ls-files` 列出上游文件。在两个 README 里检索许可字样。读同一作者的 nikon-slot-manager README。扫描 HTML 的网络调用和外部资源（`build/audit-exp-i/exp_i7_assets_tools.py`，输出 `exp_i7.out`）。
- 实际代码或机器指令证据：上游仓库只有 `LUT-to-NP3.html`、`README.md`、`README.zh-CN.md` 和二十余张图片。`README.zh-CN.md` 第 74 行是「本项目使用并遵守以下 MIT 许可开源项目」，描述的是第三方。`nikon-slot-manager/README.zh-CN.md` 第 61 到 63 行把 `lut-to-np3` 列在「本项目基于 MIT License 开源，并使用了以下 MIT 许可开源项目」之下。HTML 没有 `fetch`、`XMLHttpRequest`、`WebSocket`，没有外部 script 或 link。
- 根本原因：上游没有许可文件。本项目按「无许可嵌入」处理，把决定留到发布前。
- 触发条件：分发 EXE。
- 实际影响：在没有明示许可的情况下再分发他人的作品。同一作者在另一个仓库把它称为 MIT 项目，这是关于许可意图的一条证据，但不构成本仓库里的许可声明。是否侵权证据不足。最坏合理情形是权利人提出异议，EXE 需要重新构建并撤回旧版本。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。构建只校验 HTML 的大小和哈希。
- 修复建议：请上游补充 LICENSE 或出具书面许可并归档到 `docs/`。拿不到时移除内嵌，改为链接上游的 GitHub Pages 在线版。
- 修复后需要增加的测试：与 AUDIT-I-02 相同的构建开关。
- 验证状态：已验证（事实），许可定性证据不足
- 结论置信度：事实高，不下法律结论

### AUDIT-M-01

来源：主审计组（第 1 轮）

- 严重程度：P2
- 所属模块：固件功能（来源：维护者真机报告，本审计未复现）
- 受影响文件：docs/manual-verification.md 第九节（主检出提交 fdbd9b8，历史改写前是 83c9ed6）
- 受影响提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：见描述
- 问题描述：Build ID 0xF9CAEA98 的真机核验里，D8 场景 4（10-bit HIF 的颗粒与 HDF）未通过：颗粒与 HDF 对原厂 HLG 照片和 NFP 的 SDR HEIF 照片不生效，或时生效时不生效。另一条：一组 JPEG 连拍里只有部分照片带 HDF，原因未确认。
- 独立核验过程：见 audit-verification.md 对应小节
- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/
- 根本原因：见描述
- 触发条件：见描述
- 实际影响：见描述
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不能
- 修复建议：把这两条写进用户文档的已知问题和功能清单，并在修复或确认原因之前不把 HIF 颗粒与 HDF 列为可用功能。连拍 HDF 的问题与 AUDIT-C-02 的异步提交队列有关，建议在上游确认队列满时的行为。
- 修复后需要增加的测试：不需要新增自动化测试。真机 D8 场景 4 和场景 1 要有逐项记录。
- 验证状态：已验证（来源已标明）
- 结论置信度：中到高

### AUDIT-A-01

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P3
- 所属模块：z8aio/spaf_defaults
- 受影响文件：src/z8aio/spaf_defaults.py、docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md
- 受影响提交：b702f40（引入），8a6b9b3（后续修改）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40A38000、0x40A38040、0x40A38080（跳板），0xA03D49D04（数据块）
- 问题描述：从没有 ZAF2 标记的旧固件（上游 spaf v36-lite，或加入本功能之前的 AIO 版本）升级时，如果用户此前已把照片 10 项和视频 7 项全部手动关闭，升级后第一次执行任一 Hook 就会把 17 项全部重新打开。
- 独立核验过程：读三段跳板的判定逻辑；用 unicorn 差分仿真「标记为 0、两个掩码都为 0」的数据块（e10 的 zero 状态，门控 64 个种子、菜单绘制 3 种页 id 各 48 个、菜单切换 4 种行号各 16 个），全部进入写默认值的分支；对照设计文档第 1 节和第 3 节的承诺。
- 实际代码或机器指令证据：跳板 +0x14 到 +0x20 读两个掩码、`orr`、`cbnz`，全 0 时落到 +0x24 写 0x5FF 和 0x6F1。旧固件不写 +0 的标记，所以「用户全关」与「从未初始化」在数据上完全相同。
- 根本原因：初始化判定只用「标记不等于 ZAF2 且两个掩码都为 0」，没有别的信息区分旧固件留下的全关状态。
- 触发条件：升级前用户把 17 项全部关闭，且升级前的固件从未写过 ZAF2。
- 实际影响：升级后主体识别对所有对焦模式重新开启，用户要再手动关闭一次。只发生一次，之后标记已写入。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。tests/test_spaf_defaults.py 的仿真场景有「手动全关且带标记后保持全关」，没有「全关且无标记」的旧版升级场景。
- 修复建议：在设计文档和发布说明里写明这一升级行为。如果要保留旧版的全关状态，需要另找在旧固件下「只有用户操作过才会非 0」的判别信息；找不到就按现状说明。
- 修复后需要增加的测试：增加「标记为 0、掩码全 0、模拟旧版升级」的仿真场景，断言行为与文档描述一致。
- 验证状态：已验证（仿真）；真机未验证。
- 结论置信度：高

### AUDIT-A-02

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P3（按最坏合理情形给出，证据不足处已标明）
- 所属模块：z8aio/spaf_defaults（与 z8aio/extbank 相关）
- 受影响文件：src/z8aio/spaf_defaults.py、src/z8aio/extbank.py
- 受影响提交：b702f40、351f90a
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0xA03D49D04 到 0xA03D49D24；DS 条目表 0x4400D3C8；银行指针数组 0x44DB7F38、0x44DB7F68；序列化表 0x44DC3160；逐条目重置函数 0x41016760
- 问题描述：标记字放在原厂 DS 条目 491 的银行 1 存储里。本组只追到逐条目重置函数写银行 0，没有追全哪些原厂代码会在运行期以银行 1 为目标写这块存储（整块载入设置、银行相关操作、固件升级后的首次启动）。如果某个操作在用户已经全关之后把整块恢复成全 0 的模板，标记丢失，跳板会把用户已经全关的设置重新全开。
- 独立核验过程：扫描全镜像对该地址的引用（64 位字面量只有 3 处原厂表项，原厂代码里没有 movz/movk 拼装）；读条目表第 491 条和银行指针数组；反汇编 0x41016760；核对序列化表记录；查阅 docs/review/2026-12-10-third-party-adjudication.md 的 L11 未决项。
- 实际代码或机器指令证据：条目 0x4400D3C8 = {类型 0xA，长度 0x20，存储 0xA03D49CE4，模板 0x4402EA14}，模板 32 字节全 0；0x44DB7F38 起是 {0xA03D49CE4, 0xA03D49D04, 0xA03D49D24, 0xA03D49D44, 0xA03D49D64, 0xA03D49D84}，0x44DB7F68 重复一组；0x44DC3160 = {0, 0xA03D49D04, 0x20}；0x41016760 从条目表取 storage 字段（银行 0）做重置，不读银行数组。
- 根本原因：选用的存储位置是原厂带银行的 DS 条目的一个银行，原厂 DS 引擎对银行 1 的全部写路径没有逆向完整。
- 触发条件：某个原厂操作在用户已经全关（标记 ZAF2、掩码 0）之后把整块写成 0。本组没有找到这样的操作，也没有排除。
- 实际影响：该操作之后主体识别被重新全部打开，用户要再手动关闭。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。现有测试用仿真的数据块，不经过原厂 DS 引擎。
- 修复建议：在 z8-qemu 里对「用户全关、设置保存到卡、载入设置、两个按钮重设、拍摄菜单银行切换」逐项观察 0xA03D49D04 起的 32 字节；在结果出来之前，把这一条写进 manual-verification.md 的真机验证项。
- 修复后需要增加的测试：z8-qemu 冒烟里增加对该数据块的观测点，至少验证一次完整的「全关、关机、开机」循环。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-A-03

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P3
- 所属模块：z8aio/cwburst
- 受影响文件：src/z8aio/cwburst.py、docs/analysis/cardwav-burst.md
- 受影响提交：afe6c23
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x44F6C404、0x44F6C45C（m2_api 预算路径的 args[0] 等于 0 判断），0x40F9CDA0（原厂 kind 生产者）
- 问题描述：修复只把循环包装路径（调用者 0x40E314A8）的 kind 门扩展到 {6,13,17,21,25}。预算路径（调用者 0x40E31514，DS 0x00002126 等于 6 时生效）仍然只接受 args[0] 等于 0，也就是快门音类型 A；类型 B 到 E 在预算路径上的 kind 没有被接管。
- 独立核验过程：读 m2_api 里预算路径的两处判断；差分仿真里调用者为 0x40E31514、kind 为 10、14、18、22 的场景，Hook 路径与原路径结果一致，说明没有接管；反汇编原厂 kind 生产者 0x40F9CDA0。
- 实际代码或机器指令证据：0x44F6C404 `ldr x8,[x0]; cbnz x8,0x44F6C340`；0x44F6C45C `ldr x8,[x0]; cbnz x8,0x44F6C654`；原厂 0x40F9CDE0 `cmp w0,#6; b.ne 0x40F9CE08`，预算分支用表 0xA029CAC40。type 到 kind 的表值 {0,10,14,18,22} 来自项目文档的 QEMU 取证，本组没有重跑。
- 根本原因：上游 adapter.c 第 82 行和第 86 行的预算路径条件写死 `args[0]==0`；cwburst 按项目分析只扩展了循环包装路径。项目文档第七节已把它列为遗留观察。
- 触发条件：预算路径生效（DS 0x00002126 等于 6），并且选了类型 B 到 E 的自定义快门声时连拍。
- 实际影响：这种组合下连拍声音走原生资源，自定义声不接管。与上游 v0.1.1 的行为相同，不是回归。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。tests/test_cwburst.py 只验证循环包装路径。
- 修复建议：先用 z8-qemu 核实预算路径的 kind 表取值；如果预算路径的类型 B 到 E 也应接管，把 0x44F6C404 和 0x44F6C45C 的 `cbnz` 换成对 {0,10,14,18,22} 的集合测试跳板，并同步处理槽 kind。
- 修复后需要增加的测试：增加预算路径各 kind 的 m2_api 仿真场景。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-A-10

来源：audit-hooks-partA2.md（第 1 轮）

- 严重程度：P3
- 所属模块：spaf 叠加层（arena 生产者垫片、双框桩）
- 受影响文件：refs/z8-single-point-subject-detection/data/arena_v35.bin（经 src/z8aio/harvest/spaf.py 收取）；docs/analysis 里对单点检测的说明
- 受影响提交：上游子模块 f1f6ac97；本仓 bb910332
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40A33000 到 0x40A33398（垫片前置检查）、0x40A33500 起（Z9 切片）、0x40A34D50 到 0x40A34DB0（双框桩）；RAM 0xA037D68B8、0xA037D9420、0xA038FD9B0、0xA034F7998、0xA03227884、0xA0382E890
- 问题描述：生产者垫片用一组固定 RAM 地址做前置检查，全部满足才走 Z9 切片，否则尾调原厂生产者。这些地址与切片逻辑来自上游在原厂 3.11 上的测试，底座换成 r32 之后没有再验证。前置条件在 r32 上不成立时，单点检测请求不会发出，功能静默失效，没有报错，也不影响安全。
- 独立核验过程：反汇编 arena 加 0x00 到 0x39C 与 0x1D50 到 0x1DB0；用 a2scan 在原厂与底座里找这些常量的全部 movz/movk 引用；核对底座与原厂在这些引用位点的字节。
- 实际代码或机器指令证据：垫片开头 cmp x0, 0xA037D68B8（b.lo 回退）、cmp x0, 0xA037D9420（b.hs 回退）、cmp x1, 0xA038FD9B0（b.ne 回退）、x2 的范围与对齐检查、[0xA034F7998] 非空且小于 0x100000000、其 [加 0x9E0] 处的指针、该对象的 [加 0x58] 必须是 1 或 0xC；四个回退点都是 b 0x40E236B0，x0、x1、x2 未改。原厂代码在 0x40DFEB1C、0x40DFF8C8、0x40DAB0D4、0x40384D50、0x40E24C60 等处也用 movz/movk 组出同样的地址，底座在这些位点的字节与原厂相同，说明这些对象在 r32 底座里没有搬家。
- 根本原因：垫片把运行时对象的位置与布局写死，没有从镜像数据派生；上游只在原厂 3.11 加 NFP 的组合上做过真机测试。
- 触发条件：r32 底座（或今后的版本）改变了这些对象的内容布局，例如 [x23+0x48]、[x23+0xA0] 的含义，或者传入垫片的 x1 不再等于 0xA038FD9B0。
- 实际影响：最坏情形是单点检测的检测框不出现，菜单与勾选仍可操作；双框桩在条件不满足时不写任何东西，回到原厂路径。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。现有测试只核对指令字节与跳板，z8-qemu 冒烟不走对焦流程。
- 修复建议：在 plan-device-stages.md 的真机阶段加入「a 菜单进入、勾选单点、半按快门出现检测框、C1 与动态区域不受影响」的核对项，并把垫片的前置条件写进 docs/analysis；如要构建期防线，可在 compose 里断言原厂代码对这组常量的引用位点在底座里仍等于原厂。
- 修复后需要增加的测试：一条构建期测试，扫描底座里组出这组常量的 movz/movk 位点，与固定清单比较。
- 验证状态：部分验证（地址在底座里稳定已验证；切片在 r32 上的行为未验证）
- 结论置信度：中

### AUDIT-A-11

来源：audit-hooks-partA2.md（第 1 轮）

- 严重程度：P3（按最坏合理情形给出）
- 所属模块：spaf 叠加层（字符串 id）/ src/z8aio/audit/stringids.py
- 受影响文件：src/z8aio/audit/stringids.py（assert_new_ids）、refs/z8-single-point-subject-detection/data/af0447-spans-lite.json（span[0]、span[2] 到 span[9]）
- 受影响提交：本仓引入 id 迁移的提交（设计决策 7），bb910332
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x4032E130、0x4032DB6C、0x4032E19C、0x4032E258、0x4032E2A0、0x4032E364、0x4032E458、0x4032E4B0、0x4032E554、0x4032E618（10 个拦截点）；0x40F4123C 到 0x40F41330（桩）；0x40A324CC（分类器）；0x4320A3CC（分类表原址）、0x44F64B40（card-wav 副本）
- 问题描述：id 0xFAD 在原厂和底座里没有被使用，但它也超出字符串目录的定义范围（原厂目录 0 到 0xC40，NFP 扩到 0xCB1）。合成镜像的正确性依赖 spaf 在全部 10 个带 id 的查表函数入口做拦截。本组核实这 10 个函数就是全部读取「最大 id」指针的查表函数，第 11 处是设置函数，所以当前没有触发路径。风险在两处：第一，今后任何新增的、不经过这 10 个函数而直接按 id 查目录的代码，遇到 0xFAD 会读到目录末尾之后的数据；第二，assert_new_ids 里「分类表副本加 id 处的字节是 0」的检查对 0xFAD 是空检查，副本没有覆盖到那个下标，读到的是零填充。
- 独立核验过程：按 NFP 源码给出的目录指针表解码三份镜像的字符串 id（e23）；全镜像扫描 0xFAD 的立即数与 4 字节出现位置（e21）；列出全部读取 0xA0281CD5C 的代码位置并逐个确认性质（e22 之前的扫描与 e22）；核对分类表字节。
- 实际代码或机器指令证据：原厂目录 3137 个 i32；base 解码 id 0xFAD 得到 ']の[連動レリー'（邻接数据）；cmp #0xFAD 在原厂与底座里 0 处；0x4032DAD0 是写入 0xA0281CD58 与 0xA0281CD5C 的设置函数；stock 0x4320A3CC 加 0xFAD 处字节为 0，aio 副本 0x44F64B40 加 0xFAD 处字节为 0。
- 根本原因：选 id 时以「不被占用」为标准，没有以「在目录范围内」为标准；NFP 区间与 r17 模块页规则都只覆盖 0xCB2 以下的讨论。
- 触发条件：新增代码对 0xFAD 直接查目录，或者某个拦截点因上游换版而失效（例如上游把变体函数的入口指令改掉，桩的 cmp 就对不上）。
- 实际影响：最坏情形是界面显示乱码或读到未映射地址。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：部分能。compose 每次构建核对 9 个分支的桩内 cmp 立即数；不能发现新增的未拦截路径。
- 修复建议：在 stringids.py 里把「id 必须在目录范围内」写成一条明确的取舍说明；把 assert_new_ids 的分类表检查改成对原址 0x4320A3CC 加 id 处的字节（原厂与合成都检查），或者删除这条对高位 id 无意义的检查。
- 修复后需要增加的测试：一条测试，在底座与合成镜像里扫描所有读取 0xA0281CD5C 与 0xA02F2AC38、0xA02F2AC48、0xA02F2AC50 的函数入口，断言每个入口都被 spaf 或 chain 挂钩或在白名单里。
- 验证状态：已验证（当前无触发路径）；触发后的后果未验证
- 结论置信度：中

### AUDIT-B-01

来源：audit-conflicts.md（第 1 轮）

- 严重程度：P3
- 所属模块：rules/reconciliation.json、src/z8aio/compose.py（audit_applied 的覆盖口径）、src/z8aio/menus.py
- 受影响文件：rules/reconciliation.json、src/z8aio/compose.py、tests/test_compose.py
- 受影响提交：46744a5（refactor(menus,compose,stringids): drop 32 passthrough hooks）、de4eadf（feat: reconciliation table engine with coverage and single-writer assertions）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40D60EC8 到 0x40D60ECC、0x40618B84 到 0x40618B87、0x40618BE0 到 0x40618BE3
- 问题描述：spaf 的 3 个直通桩钩子（fx_z8_system_dispatch、fx_native_ui_wait_native、fx_native_ui_poll_native）与 fenestra 底座的改动相交，对账表没有这 3 处的条目。合成器末尾的覆盖检查只把 applied 写入与 fenestra 放进冲突集，skipped 写入不参与，所以这 3 个交集永远不会被 assert_coverage 看到。menus.py 的签名核对保证了这 3 条的处置（剔除 spaf 钩子）是对的，但对账表作为"每个交点有且仅有一条处置"的记录是不完整的，而且如果将来某条 skipped 写入其实需要另一种处置，覆盖检查发现不了。
- 独立核验过程：对全部层的 applied、skipped、idempotent 写入与 fenestra 字节差分两两求交（实验 09）；把 skipped 写入并入 assert_coverage 的冲突集重跑（实验 18 的变体 E）。
- 实际代码或机器指令证据：实验 09 输出三行 entry=NO-ENTRY，位点如上；实验 18 变体 E 输出 UncoveredConflict: no reconciliation entry for conflict at 0x40618b84..0x40618b87；compose.py 的 audit_applied 里 sets 只含 fenestra 与 applied（"sets = {fenestra: list(fen_ws)}; for owner, writes in applied.items(): sets[owner] = writes"）。
- 根本原因：剔除直通桩发生在对账器之前，被剔除的写入直接进入 skipped 桶；覆盖检查的设计口径是"落地写入集"，没有把"声明过但被跳过"的写入当作冲突方。
- 触发条件：当前字节下没有功能影响。使用对账表做人工评审、或换钉上游后某条 skipped 写入需要不同处置时，缺口才会显现。
- 实际影响：对账表缺 3 条；覆盖检查存在盲区。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。tests/test_rules.py 的 test_coverage_exactly_one_entry_per_conflict 用合成数据；tests/test_compose.py 的 test_compose_audit_single_writer_and_coverage 与合成器同口径。
- 修复建议：在对账表补 3 条 va 条目（R4，parties 为 fenestra 与 spaf，action 写明"spaf 直通桩钩剔除，保留底座钩字"）；在 audit_applied 里把 skipped 写入并入覆盖检查的冲突集，并增加一条一致性检查，要求被 R4 或 R2 跳过的写入确实没有落地。
- 修复后需要增加的测试：用真实的 applied 加 skipped 写入集调用 assert_coverage 并通过；删掉新增 3 条中的任意一条后断言失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-B-02

来源：audit-memory-map.md（第 1 轮）。主审计组裁决：与 AUDIT-C-16 是同一件事的两个角度（B 组看合成器候选表，C 组看底座状态区），合并处理。

- 严重程度：P3
- 所属模块：src/z8aio/compose.py（free_windows 选窗、reconciler 窗口条目）、src/z8aio/audit/windows.py、src/z8aio/audit/ramalias.py
- 受影响文件：src/z8aio/compose.py、src/z8aio/audit/windows.py、src/z8aio/audit/ramalias.py、rules/reconciliation.json
- 受影响提交：14cccfb（free_windows 进入 compose.py）、de4eadf（对账表写入窗口条目 range:0x40A32000-0x40A40F00）、8a6b9b3（ramalias.py 未覆盖启动拷贝别名）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98；底座 04.17.p0，Build ID 0xB5D0BEF5
- 涉及固件地址：候选窗 [0x40A32000, 0x40A40F00)；NFP quality 状态块 [0x40A40000, 0x40A40F00)（RAM 别名 0xA10040000）；当前落位上界 0x40A382C0
- 问题描述：合成器为 spaf 选出的换窗候选窗是 [0x40A32000, 0x40A40F00)。这个窗的上界越过了 NFP quality 模块的状态块 [0x40A40000, 0x40A40F00)。该块在镜像里全零，所以按字节差分画的占用图看不到它；但它在运行时是可写状态，NFP 的构建脚本把它当作 FORCE 区（z8quality/patcher.py 的 CODE, CONFIG, FORCE 常量，force_ram 为 0xA10040000），并自检该块在镜像里为零。free_windows 与 plan_relocation 只检查原厂和底座在该区间是否为零，没有检查这类"零但运行时占用"的块。对账表条目 range:0x40A32000-0x40A40F00 把整窗写成可用区。当前落位最高到 0x40A382C0，离 0x40A40000 还有 32,064 字节，所以现在没有实际冲突。
- 独立核验过程：读 refs/fenestra-z8/research/z8-live/nfp-builder/z8quality/patcher.py 第 10 行与第 48 行、第 61 行；读 assets/nfp_v050/manifest.json 的 units 与 relocations；在原厂、底座、合成镜像里核对 [0x40A40000, 0x40A40F00) 的非零字节数；按 compose.py 的 assert_shim_window 与 plan_relocation 的逻辑确认它们只做零检查（实验 05、12、13）。
- 实际代码或机器指令证据：patcher.py 第 10 行 CODE, CONFIG, FORCE, PNG=0x40A41000, 0x40A40F00, 0x40A40000, 0x40A20000；第 48 行 require(len(code)<=0xF000 and not any(eg[FORCE-BASE:CONFIG-BASE]),'Star code or state allocation')；第 61 行 force_rom=hex(FORCE), force_ram='0xa10040000'。合成镜像 [0x40A40000, 0x40A40F00) 非零字节数是 0（实验 05）；[0x40A382C0, 0x40A40F00) 非零字节数是 0（实验 13）。
- 根本原因：占用图只由字节差分构成，镜像里为零的运行时状态区对它不可见；窗口上界取的是底座下一处非零改动的起点 0x40A40F00，而不是 NFP 状态块的起点 0x40A40000。
- 触发条件：spaf 的 core 与 arena 合计增长超过 32,064 字节，或有人把新的跳板放在 0x40A40000 之后。此时构建仍会成功，代码会落进 NFP 的可写状态区，运行时被 NFP 覆盖。
- 实际影响：当前版本无影响。属于边界与可维护性缺陷。
- 是否可能影响刷机或设备安全：当前不会。触发后会造成运行时崩溃，不会损坏刷写过程。
- 目前测试是否能够发现：不能。tests/test_windows.py、tests/test_relocate.py 与 test_assert_shim_window 系列只验证零检查与窗口边界。
- 修复建议：在 plan_relocation 或 assert_shim_window 里把 [0x40A40000, 0x40A40F00) 声明为禁区（例如在 windows.py 加一个禁用区间表，并把 NFP 的两个已知运行时状态区 0x40950000 原址与 0x40A40000 列入）；把对账条目的窗口上界改为 0x40A40000；在 ramalias.py 的普查里加入启动拷贝缓冲区别名（RAM 等于 0xA0F80000 加 ROM 减 0x40200000）。
- 修复后需要增加的测试：构造一个占用图，使唯一候选窗覆盖 0x40A40000，断言 plan_relocation 报错；断言 compose 报告里的窗口上界不大于 0x40A40000。
- 验证状态：已验证（当前无冲突）；触发条件下的后果未实机验证。
- 结论置信度：高

### AUDIT-C-04

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-C-10

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-C-14

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-C-16

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-D-02

来源：audit-models.md（第 1 轮）

- 严重程度：P3
- 所属模块：scripts/build_release_patch.py（组合表生成）
- 受影响文件：scripts/build_release_patch.py
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：无（当前注册表无重叠、无越界）
- 涉及固件地址：无
- 问题描述：_compute_combination 第 92 行直接切片写入 body，不检查越界，也不检查类别之间是否重叠。越界由 _load_verified_bodies 里的 derive_models 间接拦住。类别之间的重叠在脚本的流程里没有任何一处检查。
- 独立核验过程：14_check6.d.py 在注册表里加入与 744 同区间的类别 744x，分别调用 derive_models、_load_verified_bodies 和写入循环。另把一个类别的 offset 改到镜像末尾。另演示 Python 切片在起点等于长度时追加、在起点大于长度时不写。
- 实际代码或机器指令证据：derive_models 抛出 ValueError（overlapping writes in one set）。_load_verified_bodies 返回 19 个载荷，不报错。按 sorted 键写入后 744x 覆盖 744。越界类别被 derive_models 的记录越界检查拒绝。
- 根本原因：校验与写入分散在两处。写入循环假定载荷和区间已经一一对应，但只校验了单个类别。
- 触发条件：有人改 CATEGORIES 时让两个类别的区间相交。当前注册表没有这种情况（第 5 节）。
- 实际影响：组合表会按“后写的类别为准”算出哈希。release 侧 _apply_models 按偏移排序写入，写入顺序可能不同，run_build 会在 Build ID 比对处失败。完整 compose 会在 WriteSet 处失败。所以后果是构建失败，不是错误固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：tests/test_models.py 的表完整性测试会检查注册表两两不相交，能发现注册表层面的重叠。脚本自身没有防御。
- 修复建议：在 _compute_combination 或 _load_verified_bodies 里对全部非 stock 类别调用一次 derive_models，让 WriteSet 做互斥检查。写入前断言 start 加 body 长度不超过镜像长度。
- 修复后需要增加的测试：注册表出现重叠类别时脚本必须失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-03

来源：audit-models.md（第 1 轮）

- 严重程度：P3
- 所属模块：scripts/build_release_patch.py（输出落盘）
- 受影响文件：scripts/build_release_patch.py、build/aio/Z_8_AIO_0501p1.patch、model-combinations.json、release-manifest.json
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：脚本分三次写文件：第 197 行写补丁，第 253 行写组合表，第 301 行写清单。第 3 步失败时补丁已经是新的，组合表与清单还是旧的。三次写入都不是原子写。
- 独立核验过程：13_failpaths.d.py 第 4 节用 runpy 执行原脚本，在进程内把模型目录指向损坏或缺失的副本，然后检查三个输出路径。
- 实际代码或机器指令证据：模型损坏与模型缺失两种情况下，补丁文件存在且是 1951745 字节，组合表不存在，清单是旧副本。子模块提交不符时三个文件都不存在。
- 根本原因：输出没有先写到临时文件再统一改名，失败时也没有回滚。
- 触发条件：第 3 步的 1920 次计算开始后出错，例如模型文件损坏、子模块文件被改、工作进程异常。
- 实际影响：build/aio 下留下与清单不一致的新补丁。scripts/build_gui_data.py 与 release.load_patch 都按清单哈希校验补丁，不一致时会拒绝，所以不会带着错误状态发布。开发者在重新运行之前会看到一个半新的目录。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：没有测试覆盖脚本中途失败。
- 修复建议：三个文件都先写临时文件，全部成功后依次改名。任一步失败时删除本轮已写的文件。
- 修复后需要增加的测试：在第 3 步注入异常，断言三个输出文件都保持原状。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-04

来源：audit-models.md（第 1 轮）

- 严重程度：P3
- 所属模块：模型层（PCNNP 与 QData）
- 受影响文件：src/z8aio/pcnnp.py、src/z8aio/qdata.py
- 受影响提交：2234548（2026-12-11）、6b58867（2026-12-15）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98 及其它 1919 个组合
- 涉及固件地址：PCNNP 700 body [0x420300F0, 0x4216DADC)，740 body [0x421F00B0, 0x4230C9F4)，QData 两段 [0x41D10E30, 0x41E0F7E0) 与 [0x41E0F7E0, 0x41F17F50)。引用方在 ROM 0x41C4D138、0x41C9E568、0x41795280、0x41C3C3F8 等表
- 问题描述：固件 ROM 里有成千上万个 64 位指针指向模型内部固定偏移。替换模型只有保持内部块布局，这些指针才继续指向同类数据。项目只校验总长度与哈希，没有校验布局的手段。这是替换机制的固有风险，不是代码错误。
- 独立核验过程：08_interior_refs.d.py 与 09_ptr_tables.d.py 普查指向 body 内部的 64 位字。10_layout.d.py 比较原厂与替换版的零游程布局、图段、子表偏移。
- 实际代码或机器指令证据：700 有 5495 个内部指针，qdata_veh 有 10207 个，qdata_ani 有 6551 个，740 有 234 个。零游程（不小于 16 字节）起点与长度相同的比例：700 是 5475/5509，740 是 2854/2894，744 四个版本是 2896/2896，750 是 2876/2896，754 是 2854/2894，qdata_ani 是 1383/1383，qdata_veh 是 1343 到 1345/1357。QData 图段逐字节相同，子表偏移全部相同。
- 根本原因：模型文件格式没有公开规范，块布局只能靠“同一工具产出、同一长度”来推断。
- 触发条件：上游某天发布同长度但块布局不同的模型，而注册表的长度与哈希照常更新。
- 实际影响：IPU 或 DSP 读到类型不对的数据，表现为识别异常或报错。本版默认组合与各变体的布局证据是部分一致，没有发现异常。
- 是否可能影响刷机或设备安全：不影响刷写。最坏情况是主体识别或自动模式检测失效。
- 目前测试是否能够发现：不能。现有测试只比对长度与哈希。
- 修复建议：在 pcnnp.py 与 qdata.py 的说明里写明这个前提。换新版模型时增加布局比对（零游程、图段、子表偏移），并先做真机验证。
- 修复后需要增加的测试：对新模型文件做零游程与图段比对的测试，差异超过阈值时构建失败。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-D-05

来源：audit-models.md（第 1 轮）

- 严重程度：P3
- 所属模块：GUI 模型说明
- 受影响文件：src/z8aio_gui/model_catalog.py、src/z8aio_gui/widgets.py、build/gui-data/model-info.json
- 受影响提交：01fe569（2026-12-14）、6b58867（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：问号弹出的模型说明卡片直接显示上游的指标文字，例如“暗光高 ISO mAP 提升 +6.0 pp”。卡片没有说明这些数字来自上游离线测量，也没有说明本版没有真机验证。只有两个 QData CAL 变体的“适用场景”里写了“离线测量，尚未在相机上实测”。
- 独立核验过程：读 model_catalog.py 第 70 到 360 行与 widgets.py 第 452 到 540 行的弹出卡片代码。对照设计规格 docs/superpowers/specs/2026-12-11-pcnnp-models-design.md 第 10 节第 2 条，它要求对外文档声明检测效果未上机验证。
- 实际代码或机器指令证据：widgets.py 的弹出卡片只拼接 name、summary、scenarios、metrics 四段文字，没有固定的来源说明。model_catalog.py 里含“离线测量”字样的只有第 295 行与第 346 行。
- 根本原因：指标文字从上游 README 原样搬入，来源说明留在了用户指南里，没有进入界面。
- 触发条件：用户打开问号卡片阅读指标。
- 实际影响：用户可能把离线指标当成本版固件在相机上的表现。默认的 744 V4 与 QData V2 在本项目里没有真机记录。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：tests/test_gui_app.py 只检查卡片有文字、无图片，不检查来源说明。
- 修复建议：在卡片标题下加一行固定文字，例如“以下数字来自上游离线测量，本版未做真机验证”。
- 修复后需要增加的测试：断言弹出卡片包含来源说明文字。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-06

来源：audit-models.md（第 1 轮）

- 严重程度：P3
- 所属模块：文档（模型默认值表述）
- 受影响文件：docs/release-user-guide.md
- 受影响提交：6b58867（2026-12-15）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：无
- 问题描述：docs/release-user-guide.md 第 152 行写“鸟类和车辆主体识别模型采用阈值校准版本”。当前鸟类默认是 744 的 v4（PCNNP744_V4.BIN，上游称姿态均衡档），不是阈值校准的 v3_cal。车辆默认是 cal，这一半正确。
- 独立核验过程：读 src/z8aio/pcnnp.py 的 CATEGORIES，744 的 default_variant 是 v4，750 的 default_variant 是 cal。读用户指南第 152 行。
- 实际代码或机器指令证据：pcnnp.py 中 key="744" 的条目 default_variant="v4"。release-manifest.json 的 combinations.default 是 700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2。
- 根本原因：6b58867 把默认值从 v3_cal 换成 v4 时没有同步这一句。
- 触发条件：阅读用户指南。
- 实际影响：用户对默认鸟类版本的类型理解错误。功能不受影响。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：文档测试只核对哈希与 Build ID。
- 修复建议：把该句改为“车辆主体识别模型采用阈值校准版本，鸟类采用 V4，自动模式两类默认采用 V2”。
- 修复后需要增加的测试：无（文档）。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-01

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：release（`run_verify` 的反查与组合键解析，`load_combinations`）
- 受影响文件：`src/z8aio/release.py` 第 1111 行、第 1437 行、第 1497 行，`load_combinations` 函数
- 受影响提交：`82b626b3`（2026-12-14）
- 涉及固件版本及 Build ID：05.01.p1，任意组合
- 涉及固件地址：无
- 问题描述：`run_verify` 用 `{c.output_sha256: c}` 建反查字典，不检查值是否唯一，后出现的条目覆盖先出现的。`_selection_from_combination_key` 对不含冒号的键抛 `ValueError`，调用处没有捕获。`load_combinations` 不校验键的格式。
- 独立核验过程：组 d 的 25 个用例，见 `exp-e.d-combos.log`。另核对了当前组合表三列哈希没有重复值。
- 实际代码或机器指令证据：`d_add_extra_badkey_valueerror` 的回溯是 `ValueError: not enough values to unpack (expected 2, got 1)`，位置 `release.py:1111`，退出码 1，没有报告。`d_add_partial_key_verify` 返回 0，报告的 `combination_key` 是 `700:opt`。`d_dup_output_sha_verify_rev` 返回 1，失败项 `container.eg_matches_main`。
- 根本原因：把组合表当作已经格式正确的数据，加载时不验证键，解析错误也没有转换成 `ReleaseError`。
- 触发条件：组合表和清单同时被改动。清单固定了组合表的哈希，只改组合表会在 `input.combinations.sha256` 失败。
- 实际影响：`verify` 以 Python 回溯退出并且没有报告，或者报告里的组合键与包不符。包内容仍经过完整的读回校验。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_run_verify_reverse_lookups_custom_combination` 只覆盖正常路径。
- 修复建议：`load_combinations` 对每个键检查 `combination_key(_selection_from_combination_key(key)) == key`。建反查字典时遇到重复的 `output_sha256` 记为 `input.combinations.entries` 失败。把 `_selection_from_combination_key` 的调用放进 `try`，`ValueError` 记为 `combinations.lookup` 失败。
- 修复后需要增加的测试：含重复 `output_sha256` 的表。键为 `garbage` 的表。键为 `700:opt` 的表。三种表都应当返回 1 并写出报告。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-03

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：release（清单与组合表的交叉核对），build_kit
- 受影响文件：`src/z8aio/release.py` 的 `load_manifest`、`load_combinations`、`run_build` 的标题行、`_kit_readme`
- 受影响提交：`82b626b3`，`3d6dd44`
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：清单的 `build_id`、`target_main`、`output` 的大小和哈希、`combinations.count`、`combinations.default` 六处，以及组合表顶层的 `base_build_id`、`base_main_sha256`、`default_combination`、`firmware_version` 四处，运行时都不与对方核对。用户侧流程实际使用的期望值只有补丁哈希、原厂包哈希、`base_build_id`、`base_main`、`stock_main`，以及组合表里被选中的那一项。
- 独立核验过程：组 c 的 `c_build_id_inconsistent` 等六例，组 d 的 `d_drop_half`、`d_top_fields_wrong`、`d_add_extra_valid`，组 6 的 K10。
- 实际代码或机器指令证据：把 `manifest.build_id` 改成 0x00000001 后，构建返回 0，标题行打印 `0x00000001`，报告的 `build_id` 是 0xF9CAEA98。把 `target_main.sha256` 和 `output.sha256` 改成全 0 后，构建返回 0。K10 里套件 README 的第 2 行显示 0x00000001。
- 根本原因：清单和组合表各自保存了一份相同的值，没有单一来源，也没有一致性检查。
- 触发条件：维护者改错或部分重新生成清单、组合表。开发侧测试文件用冻结常量固定了这些值，仓库内的错误会在测试阶段暴露。用户侧没有这层保护。
- 实际影响：用户看到的 Build ID 可以与实际固件不符。冗余的哈希字段失去意义。
- 是否可能影响刷机或设备安全：否。固件内容由参与校验的字段决定。
- 目前测试是否能够发现：开发侧能，`test_release_tool.py` 的冻结常量。用户侧工具不能。
- 修复建议：`run_build` 和 `run_verify` 在加载组合表后核对：`manifest.build_id` 等于默认项的 `build_id`，`manifest.output` 与 `manifest.target_main` 等于默认项，`manifest.combinations.count` 等于项数，`manifest.combinations.default` 等于表顶层的 `default_combination`，`manifest.base_build_id` 与 `manifest.base_main` 等于表顶层的两个字段。另一种做法是从清单里删掉冗余字段。
- 修复后需要增加的测试：六个清单字段和四个组合表顶层字段各改一处，构建都应返回 1。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-04

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：release（输出路径检查）
- 受影响文件：`src/z8aio/release.py` 第 1233 行附近的 `protected` 元组，`_report_path`，`load_manifest` 的文件名检查
- 受影响提交：`18f2a5a8`（基准之前），`82b626b3`
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：输出路径的冲突检查只比较原厂包、补丁、清单三个路径。`output.filename` 与报告文件名 `verification.json` 相同时，升级包写出后被报告覆盖，工具返回 0。`output.filename` 与组合表文件名相同并带 `--force` 时，组合表被升级包覆盖。`load_manifest` 对文件名只拒绝含斜杠、反斜杠、`.`、`..` 和空串的值。
- 独立核验过程：组 c 的 `c_output_filename_is_report`、`c_output_filename_is_combos`，补充用例 `c_output_filename_is_combos_force`。
- 实际代码或机器指令证据：`c_output_filename_is_report` 返回 0，两行 `wrote .../verification.json`，目录里只有一个 6678 字节的 JSON 文件，报告的 `output.size` 是 99099685。`c_output_filename_is_combos_force` 返回 0，`model-combinations.json` 的哈希变成升级包的哈希 `1abff5b6…`。
- 根本原因：冲突检查的名单不完整，没有把报告文件名和组合表文件名算进去。
- 触发条件：清单的 `output.filename` 被改错。
- 实际影响：用户被告知成功，但没有升级包。GUI 会按报告显示「生成完成」。或者套件里的组合表被破坏，下一次构建失败。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_run_build_refuses_output_colliding_with_stock_even_with_force` 只覆盖原厂包。
- 修复建议：`load_manifest` 拒绝 `output.filename` 等于 `verification.json` 或等于 `combinations.filename`。`run_build` 把组合表路径加入冲突检查。
- 修复后需要增加的测试：`output.filename` 为 `verification.json` 和为组合表文件名两种清单，`load_manifest` 应抛 `ManifestError`。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-05

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：fixtures（开发侧）
- 受影响文件：`src/z8aio/fixtures.py` 第 51 行到第 105 行
- 受影响提交：`7b54f7cf`（2026-12-08，基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：四个缺陷。第一，`.dec` 被截断或损坏时不会失效，之后每次调用都以 `stock MAIN hash mismatch` 失败。第二，`key-firmware/` 里有悬空符号链接时，`ensure_key` 每次抛未捕获的 `FileExistsError`。第三，`.dec` 是悬空符号链接时，解密结果写到符号链接的目标位置，不在 `inputs/` 里。第四，`key.json` 的内容不校验，`.dec` 已存在时仍然无条件调用 `ensure_key`。
- 独立核验过程：F1 到 F10 共 11 个场景，见 `fixtures-base.e.log`。解密和密钥提取调用真实工具。
- 实际代码或机器指令证据：F3 连续三次 `RuntimeError: stock MAIN hash mismatch`，60 MB 的 `.dec` 一直保留。F8 两次 `FileExistsError: [Errno 17] File exists`。F6 的文件出现在 `fx/F6/elsewhere/Z_8_0311.dec`。F10 第一次 `RuntimeError`，第二次 `FileExistsError`。F2 在 `.dec` 有效时仍然调用了 `extract_key.py`。
- 根本原因：缓存失效只处理了 `stock_main.bi` 一个文件。符号链接用 `exists()` 判断，悬空链接的 `exists()` 是 `False`。解密输出路径没有检查是否为符号链接。
- 触发条件：开发侧的缓存文件损坏，或者固件目录在某一刻缺少某个机型原厂包。
- 实际影响：开发侧构建持续失败，错误信息不指向缓存。本工作区 `build/inputs/` 下是指向主检出的符号链接，写入点会跟随链接，所以在哈希不符或 `.dec` 缺失的分支里会写进主检出。当前状态不走这些分支。
- 是否可能影响刷机或设备安全：否。这个模块不随套件分发，产出以哈希为最终判据。
- 目前测试是否能够发现：不能。`test_fixtures.py` 只有正常路径的幂等测试。
- 修复建议：MAIN 哈希不符时同时删除 `.dec`。用 `link.is_symlink() or link.exists()` 判断链接是否已存在，已存在的悬空链接先删除。解密前检查 `STOCK_DEC` 不是符号链接，或者先解析到真实路径。把 `ensure_key()` 移到 `if not STOCK_DEC.is_file():` 分支内。`ensure_key` 对 `key.json` 核对三张表的自检哈希。
- 修复后需要增加的测试：截断的 `.dec` 在第二次调用后恢复。悬空链接场景返回明确错误。`.dec` 已存在时不调用 `extract_key.py`。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-06

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：build_kit（发布维护者侧）
- 受影响文件：`src/z8aio/release.py` 第 2208 行到第 2340 行的 `build_kit` 与 `_build_kit_inner`
- 受影响提交：`87359598`（基准之前，清理逻辑），`bc629049`（基准之前，补丁步骤），`6b58867f`（模型文件）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：三个缺陷。第一，输出目录事先存在时，失败后不清理，目录里留下没有补丁和 `SHA256SUMS.txt` 的半成品。第二，补丁是核心交付物，却在全部文件复制完之后才校验。第三，组装时不核对模型文件的哈希，也不调用 `assert_submodule_pin`。
- 独立核验过程：K1 到 K10 共 10 个场景，见 `buildkit.e.log`。
- 实际代码或机器指令证据：K3 失败后目录里有 `LICENSE`、`README.txt`、`docs`、`inputs`、`model-combinations.json`、`refs`、`release-manifest.json`、`scripts`、`src`。K7 组装成功，套件里 `PCNNP744_V4.BIN` 的哈希是 `0bfa0e71…`，表里的期望值是 `e8bdffbb…`，套件构建返回 1。
- 根本原因：`created = not out_dir.exists()` 只对本次创建的目录做清理。补丁校验在复制顺序的末尾。模型文件只核对了复制前后的哈希相同，没有核对与表里的值相同。
- 触发条件：维护者把输出目录指向一个已经存在的空目录，或者子模块检出了错误的提交，或者模型文件被改动。
- 实际影响：维护者拿到半成品套件目录，或者拿到模型文件错误的套件。后者要到用户侧构建时才在 `models.apply` 失败。
- 是否可能影响刷机或设备安全：否。用户侧构建会拦下错误的模型文件。
- 目前测试是否能够发现：不能。`test_kit_builder_rejects_wrong_patch` 用的是新建目录。
- 修复建议：把补丁源的存在性和哈希检查移到复制任何文件之前。失败时删除本次写入的全部文件，不论目录是否本次创建。对每个模型文件比对 `var.file_sha256`，并调用 `assert_submodule_pin()`。
- 修复后需要增加的测试：输出目录事先存在且补丁缺失时，失败后目录为空。模型文件被改动时组装失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-07

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：base（底座构建的可复现性）
- 受影响文件：`src/z8aio/base.py` 的 `DEFAULT_FONT` 与字体检查。`fixtures.py` 在目标提交下没有字体相关代码。
- 受影响提交：`0a9f21ef`（2026-12-08，基准之前），`e19030bc`
- 涉及固件版本及 Build ID：底座 04.17.p0，0xB5D0BEF5
- 涉及固件地址：字体覆盖层在 0x401FEF00 附近，来自上游 `build.py` 的地址表
- 问题描述：底座构建的字体只检查文件存在，不检查哈希和大小。上游 `build.py` 用这个字体生成中文字形位图并写进 MAIN，字体的内容会影响底座的字节。
- 独立核验过程：读 `build/base-r32/build.log` 第 97 行到第 113 行，读上游 `build.py` 的 `--font` 处理，读本机字体文件的大小、哈希和修改时间。
- 实际代码或机器指令证据：`build.log` 第 97 行 `Building FontCJK-ZhUI + 04.17.p0 from msyh.ttc`，第 100 行记录了对 796 个共享汉字的拟合比例，回执里 `"source_font": "msyh.ttc"`。`base.py` 的检查只有 `path.is_file()`。本机 `/mnt/c/Windows/Fonts/msyh.ttc` 是 19704352 字节，SHA-256 `d79c55e6…`，修改时间 2025-08-28。
- 根本原因：可复现构建的输入清单里没有字体这一项。
- 触发条件：另一台机器上的 `msyh.ttc` 版本不同，或者 Windows 更新更换了这个文件。
- 实际影响：底座哈希不符，`reproduce_base` 抛 `base hash mismatch`，错误文字不指向字体。不会产出错误的底座，`BASE_MAIN_SHA` 是最终判据。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_base_constants_match_r32` 只检查字体文件名。
- 修复建议：在 `base.py` 里固定字体的 SHA-256 和大小，`reproduce_base` 的预检查里比对。把字体副本的来源和哈希写进 BASELINE.md。
- 修复后需要增加的测试：用哈希不符的文件作为字体，预检查应抛 `FileNotFoundError` 或 `RuntimeError`。
- 验证状态：部分验证。没有用另一个版本的字体实际重建底座。
- 结论置信度：中

### AUDIT-E-08

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：build_release_patch（开发侧）
- 受影响文件：`scripts/build_release_patch.py` 第 197 行、第 253 行、第 263 行、第 269 行、第 295 行、第 296 行、第 298 行、第 301 行
- 受影响提交：`3d6dd44`（2026-12-14）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：脚本就地改写三个文件，顺序是补丁、组合表、清单，没有临时文件，清单在最后。构造 v4 清单时才读取输入清单的 `patch.source`、`output.role`、`output.source`、`references` 四个键。输入清单没有经过 `load_manifest` 校验，`load_manifest` 也不要求 `references`。缺键时在组合表已经改写之后崩溃，清单保持旧值。
- 独立核验过程：读代码确认写入顺序和取键位置。没有运行脚本。
- 实际代码或机器指令证据：第 197 行 `patch_out.write_bytes(patch_blob)`，第 253 行 `args.combinations.write_bytes(combos_bytes)`，第 298 行 `"references": raw_manifest["references"]`，第 301 行 `args.manifest.write_text(manifest_text, encoding="utf-8")`。组 c 的 `c_missing_references` 显示用户侧对缺这个字段的清单返回 0。
- 根本原因：输出没有先写临时文件再替换，输入清单的校验不完整。
- 触发条件：输入清单缺上述四个键之一，或者脚本在三个写入之间被中断。
- 实际影响：工作区处于不一致状态，组合表是新值，清单是旧值。开发侧的冻结常量测试会发现，需要手工用 git 还原。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：部分。冻结常量测试能发现不一致的产物，不能发现脚本本身的写入顺序问题。
- 修复建议：脚本开头用 `load_manifest` 加四个键的检查来校验输入清单。三个输出先写到临时文件，全部成功后再依次替换。
- 修复后需要增加的测试：缺 `references` 的输入清单应在任何文件被改写之前失败。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-E-09

来源：audit-build.md（第 1 轮）

- 严重程度：P3
- 所属模块：文档（用户指南与命令行工具的一致性）
- 受影响文件：`docs/release-user-guide.md` 第 245 行、第 267 行
- 受影响提交：`6b58867f`（第 245 行），`d7b84524`（第 267 行，基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：三处表述与工具行为不一致。第一，第 245 行写「自定义模型组合时可查阅 `model-combinations.json` 中对应组合的预期值」，命令行的 `build` 子命令没有模型选择参数，只能生成默认组合。第二，第 267 行写「失败时请查看 `verification.json`」，清单错误、输出目录不可写、未捕获异常三类失败没有报告。第三，第 267 行写退出码 1 表示校验或写盘失败、2 表示用法、清单或环境错误，写盘失败在报告也写不出来时返回的是 2。
- 独立核验过程：读 `_build_parser` 的参数表。组 c 的 21 个缺字段用例、组 i 的写盘失败用例。
- 实际代码或机器指令证据：`_build_parser` 里 `build` 子命令只有 `--input-dir`、`--patch`、`--stock`、`--output-dir`、`--manifest`、`--force`。`c_missing_device_verified` 等返回 2 且 `verification.json: ABSENT`。`i_dir_readonly_existing_other_force` 返回 2，两行错误分别是 `cannot write temporary file` 和 `cannot write verification report`。
- 根本原因：文档没有跟上工具的参数和退出码的实际行为。
- 触发条件：用户按文档使用命令行工具。
- 实际影响：用户找不到选择模型组合的方法，或者在失败后找不到报告。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_doc_*` 系列只核对哈希和链接。
- 修复建议：第 245 行注明命令行只生成默认组合，自定义组合由图形界面程序生成。第 267 行补充「清单错误、输出目录不可写、程序异常时没有报告，此时看命令行输出」，并把「写盘失败」从退出码 1 的说明里移到「1 或 2」。
- 修复后需要增加的测试：无。文档由 H 组统一处理。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-20

来源：audit-build.md（第 2 轮）

- 严重程度：P3
- 所属模块：发布清单与测试（真机验证标记）
- 受影响文件：release-manifest.json、tests/test_release_tool.py、src/z8aio/release.py 的 `_kit_readme`、scripts/build_release_patch.py 第 263 行
- 受影响提交：fdbd9b8（第二轮）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：不适用
- 问题描述：device_verified 是清单里一个独立的布尔值，没有任何字段把它和被验证的产物身份（Build ID 或升级包哈希）绑定。测试把它写死成 `is True` 和「已通过真机验证」，注释写明重冻结时要人工改回 false。将来重冻结时如果只换了补丁和组合表、忘了改标记和测试，套件说明会继续写「已通过真机验证」。这与 AUDIT-D-01 是同一个根因的测试侧表现。
- 独立核验过程：读 tests/test_release_tool.py 在 bb910332 到 47ae8cc 的 diff；读 release.py 的 `load_manifest` 和 `_kit_readme`；读 build_release_patch.py 第 263 行；在新 HEAD 组装套件并运行。
- 实际代码或机器指令证据：diff 里的 `+    assert m.device_verified is True` 和注释「2026-12-15 用户真机验证签收后改回 true」；`_kit_readme` 里由 `m.device_verified` 决定的两句固定文字。
- 根本原因：验证状态是人工维护的布尔值，不是从产物身份推导出来的。
- 触发条件：重冻结（补丁、底座或组合表变化）时漏改 device_verified 和对应测试。
- 实际影响：未经真机验证的新固件在套件说明里被写成已验证。当前标记为 true 与维护者的签收记录一致，没有实际错误。
- 是否可能影响刷机或设备安全：不直接影响。影响用户对验证状态的认知。
- 目前测试是否能够发现：不能，测试本身写死了期望值。G 组的变异 G-D03（把第 263 行的缺省值改动）没有被任何测试检出。
- 修复建议：在清单里增加 device_verified_build_id（或被验证的升级包哈希），load_manifest 在 device_verified 为 true 而该值不等于清单 build_id 时报错；build_release_patch.py 发现补丁或组合表的哈希变化时把 device_verified 置回 false 并要求显式确认。
- 修复后需要增加的测试：构造 device_verified 为 true 但 device_verified_build_id 与 build_id 不符的清单，断言 load_manifest 拒绝；构造重冻结后标记未复位的输入，断言 build_release_patch.py 报错。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-01

来源：audit-gui.md（第 1 轮）

- 严重程度：P3
- 所属模块：主窗口关闭流程、输出目录
- 受影响文件：src/z8aio_gui/app.py、src/z8aio_gui/controller.py
- 受影响提交：b3666dc（2026-12-11，关窗后等任务结束再退出）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：生成进行中关闭窗口并确认后，后台线程继续把升级包、verification.json 和 FENESTRA 目录写进 out，确认框文字「正在生成，确定现在关闭窗口？」没有说明这一点。程序没有单实例保护，两个实例共用同一个 out 时会互相破坏输出。
- 独立核验过程：f20 的 `close_yes_during_generation` 用真实数据目录和原厂包复现关窗后写文件。f21 启动两个独立进程，A 用默认组合先生成，偏移 1.5 到 3.8 秒后 B 像界面那样先删 out 再用 744=v2 生成。
- 实际代码或机器指令证据：app.py 第 1340 到 1393 行，确认后 `_closing = True`、`setQuitOnLastWindowClosed(False)`、`event.accept()`，线程没有中断；第 938 行 `_on_generated` 在 `_closing` 时直接返回。`two-instance-race.f.json`：偏移 1.5 秒时 A 报 PASS，B 报「创建 FENESTRA 目录失败：目标已存在」，B 的失败清理把 A 写好的升级包和报告删掉，out 里没有 .bin；偏移 2.5 到 3.8 秒时 A 报 PASS，B 报「输出文件已存在且内容不匹配」，out 里留下 A 的默认组合升级包和 B 的失败报告。
- 根本原因：关闭流程选择「等任务写完再退出」，但没有把这一点告诉用户；输出目录是程序旁固定的 `out`，没有锁，也没有检查另一个实例是否在写。
- 触发条件：生成中关窗并确认，然后在几秒内再开一个实例并生成。
- 实际影响：可见实例显示失败，需要重试。偏移 2.5 秒以后，out 里有一个与用户所选组合不同的升级包（默认组合）和一份失败报告，用户如果不看提示直接拷卡，刷进去的是默认组合而不是所选组合。两个组合都是合法固件。
- 是否可能影响刷机或设备安全：可能刷入与所选不同的模型组合，不会变砖。
- 目前测试是否能够发现：`test_confirmed_close_during_generation_quits_once_the_worker_ends` 固定了「继续写」的行为；没有测试覆盖两个实例。
- 修复建议：确认框写明「关闭后生成会在后台继续完成并写入 out」；或者关窗时中断生成并清理半成品。加一个 `QLockFile` 或互斥量做单实例保护，或者把 out 按实例隔离。
- 修复后需要增加的测试：两个进程同时向同一个 out 生成时，后启动的实例必须拒绝或等待；关窗后 out 的最终状态与提示一致。
- 验证状态：已验证（Linux，源码模式）
- 结论置信度：高

### AUDIT-F-02

来源：audit-gui.md（第 1 轮）

- 严重程度：P3
- 所属模块：快门声工具的 ffmpeg 调用
- 受影响文件：src/z8aio_gui/shutter_audio.py
- 受影响提交：8b46831（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：`_decode_with_ffmpeg` 的 `finally` 里先 `process.kill()`、`process.wait(timeout=2)`，再 `process.stdout.close()`，最后才 `reader.join(timeout=1.0)`。读取线程正阻塞在 `stream.read()` 里并持有缓冲区对象的锁时，`close()` 会一直等这把锁。只要 ffmpeg 被杀后还有别的进程握着管道写端（包装脚本派生的子进程、无法被杀死的 ffmpeg），`close()` 永远不返回。
- 独立核验过程：f11b 把 `DECODE_TIMEOUT_SECONDS` 在实验进程内改成 3 秒，用两种包装脚本调用未改动的 `decode_audio`，15 秒后导出全部线程的 Python 栈。
- 实际代码或机器指令证据：`ffmpeg-cleanup-deadlock.f.log`。有子进程的那一组：15 秒后调用没有返回，解码线程停在 `shutter_audio.py` 第 765 行 `process.stdout.close()`，读取线程停在第 572 行 `stream.read()`。对照组（单个进程，用 exec 启动）3.01 秒返回「调用 ffmpeg 解码超时」。
- 根本原因：清理顺序错了，关闭缓冲对象发生在读取线程退出之前。
- 触发条件：超时或取消时，被杀的 ffmpeg 进程之外还有进程持有它的标准输出。冻结程序的内嵌 `ffmpeg.exe` 是单个进程，正常情况下不触发；源码模式下 PATH 里的 `ffmpeg` 如果是会派生子进程的包装脚本或 shim（例如 Chocolatey、Scoop 的 shim）且子进程挂住，就会触发；ffmpeg 卡在不可中断的 I/O 里时也会触发。
- 实际影响：解码线程永久挂起。界面上取消和关闭窗口都只能等 5 秒，线程对象留在 `_ACTIVE_LOAD_WORKERS` 里，主窗口关闭后 `_quit_when_ready` 永远等不到，进程不退出。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。现有测试的假 ffmpeg 都是单个进程。
- 修复建议：先 `reader.join(timeout)`，读取线程退出后再关闭 `process.stdout`；或者直接关闭底层的文件描述符，不经过带锁的缓冲对象；或者给 ffmpeg 的子进程用进程组一起结束。
- 修复后需要增加的测试：用一个派生子进程并挂住的假 ffmpeg，断言 `decode_audio` 在超时后返回 `AudioError`。
- 验证状态：已验证（Linux，源码模式）；Windows 冻结程序上不触发的判断来自代码阅读，未验证。
- 结论置信度：高（缺陷存在），中（实际触发概率）

### AUDIT-F-03

来源：audit-gui.md（第 1 轮）

- 严重程度：P3
- 所属模块：快门声工具的错误提示
- 受影响文件：src/z8aio_gui/shutter_audio.py
- 受影响提交：376f12d（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：ffmpeg 失败时取 stderr 最后一行当原因。ffmpeg 的输出里最后一行常常是概括性的「Error opening output files: Invalid argument」或「Nothing was written into output file」，真正的原因在前面几行；有的行还带 `[aist#0:0/mp3] [dec:mp3float @ 0x…]` 这样的内部前缀和内存地址。
- 独立核验过程：f10b 记录每个输入的报错文字；`ffmpeg-stderr-full.f.log` 用同样的命令行直接运行 ffmpeg，保存完整 stderr。
- 实际代码或机器指令证据：shutter_audio.py 第 732 行 `reason = detail[-1]`。没有音轨的视频：用户看到「无法解码音频：Error opening output files: Invalid argument」，完整 stderr 的第一行是「Output file does not contain any stream」。32 声道 WAV：用户看到「Nothing was written into output file…」，第一行是「Rematrix is needed between 32 channels and stereo but there is not enough information to do it」。内容是乱码的 MP3-in-WAV：用户看到带 `0x5e28ff3c9ec0` 地址的「Terminating thread with return code -1145393733」。
- 根本原因：用「最后一行」代替「原因」。
- 触发条件：任何 ffmpeg 解码失败。
- 实际影响：用户看到的是内部日志片段，不知道原因是没有音轨、声道太多还是文件损坏。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。测试只断言消息里含有假 ffmpeg 写的那一行。
- 修复建议：界面按情况给固定文字（没有音轨、不支持的编码、文件损坏），ffmpeg 的 stderr 只在「查看详情」里完整显示。
- 修复后需要增加的测试：没有音轨的视频要得到「没有音轨」的提示；消息里不含 `0x` 地址。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-04

来源：audit-gui.md（第 1 轮）

- 严重程度：P3
- 所属模块：主窗口、帮助窗口
- 受影响文件：src/z8aio_gui/app.py、src/z8aio_gui/help_window.py、src/z8aio_gui/resources.py、tests/test_gui_app.py
- 受影响提交：bcdb9a4487（2026-12-14，移除真机验证状态行）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98（清单 `device_verified` 为 false）
- 涉及固件地址：无
- 问题描述：清单的 `device_verified` 在正常界面上任何地方都不显示。提交 bcdb9a4487 删掉了主窗口标题区和帮助窗口左栏的两行文字，`resources.device_verified_status()` 现在没有界面调用方，只剩单元测试。唯一的输出点是 `--verify-bundle` 的自检报告（`__main__.py` 第 263 行），普通用户不会运行它。刷机页只有通用的「第三方修改固件，刷写存在风险」，没有说明本版没有做过真机验证；完成提示写「生成完成，全部校验通过」，容易被理解成固件经过验证。
- 独立核验过程：`git show bcdb9a4487` 看删除的代码；grep `device_verified` 的全部引用；f23 检查帮助窗口全部 QLabel 的文字。
- 实际代码或机器指令证据：删除的两处分别调用 `device_verified_status(self._resources.manifest.device_verified)`；`tests/test_gui_app.py` 第 599 行的测试名是 `test_device_verified_status_label_removed_from_main_window_and_help_rail`，断言界面不含「真机验证状态」。f23：`device_verified_label_anywhere_in_help = false`。帮助页只有 8 条功能说明里各有一句「本整合版本待真机确认」。
- 根本原因：有意移除，没有在别处补上。
- 触发条件：用户只看界面。
- 实际影响：只用图形界面的用户不知道这个版本没有真机验证结论。
- 是否可能影响刷机或设备安全：不直接。
- 目前测试是否能够发现：测试固定的是「不显示」。
- 修复建议：在刷机步骤页的提示框里加一句由清单 `device_verified` 决定的说明；完成提示改成「全部哈希校验通过」，避免与真机验证混淆。
- 修复后需要增加的测试：`device_verified` 为 true 和 false 时刷机页的文字不同，且只由清单决定。
- 验证状态：已验证
- 结论置信度：高。严重程度请主审计组结合文档组的结论复核。

### AUDIT-F-05

来源：audit-gui.md（第 1 轮）。主审计组裁决：与 AUDIT-D-05 相同，合并处理。

- 严重程度：P3
- 所属模块：模型说明卡片
- 受影响文件：src/z8aio_gui/model_catalog.py、src/z8aio_gui/widgets.py
- 受影响提交：01fe569、6b58867
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：与 AUDIT-D-05 相同。问号卡片显示的指标没有写明来自上游离线测量，也没有写明本版没有真机验证，只有两个 QData CAL 变体写了。
- 独立核验过程：读 `widgets.py` 第 454 到 540 行和 `model_catalog.py`；grep「离线测量」只有第 295 行和第 346 行。
- 实际代码或机器指令证据：`widgets.py` 第 523 行只把 `metrics` 逐条加上「• 」拼成文字，没有固定的来源说明。`model_catalog.py` 里有「推理延迟增加 0.0 ms」「零额外推理延迟」这类没有在本版真机上确认的说法。
- 根本原因：指标文字照搬上游，来源说明只写在用户指南里。
- 触发条件：用户打开问号卡片。
- 实际影响：用户可能把离线指标当成本版在相机上的表现，据此选模型。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：卡片标题下加一行固定文字，例如「以下数字来自上游离线测量，本版未做真机验证」。
- 修复后需要增加的测试：断言弹出卡片包含来源说明。
- 验证状态：已验证
- 结论置信度：高。本组同意 D 组的 P3。

### AUDIT-F-21

来源：audit-gui.md（第 2 轮）

- 严重程度：P3
- 所属模块：帮助窗口的功能说明、真机验证状态的显示
- 受影响文件：src/z8aio_gui/help_window.py（第 112 到 200 行的 5 条 `FeatureItem`）、src/z8aio_gui/resources.py（`device_verified_status()`）、src/z8aio_gui/app.py
- 受影响提交：fdbd9b8（清单 `device_verified` 改成 true，文档同步，没有改帮助窗口）；bcdb9a4487（删除界面上的验证状态显示，第一轮已记为 AUDIT-F-04）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：fdbd9b8 把清单的 `device_verified` 改成 true，并在 `docs/manual-verification.md` 第九节记下真机结果：S&Q 影片在机内回放卡住的问题没有再出现；HEIF（HIF）实况照片、实况照片关闭时连拍 9 张以上、HDF 异步处理都已有真机结论；HDF 在 JPEG 连拍里只有部分照片生效是新问题；10-bit HIF 的颗粒与 HDF 未通过。图形界面没有同步，有两点。第一，界面仍然不显示验证状态，清单是 true 还是 false 用户都看不到（第一轮 AUDIT-F-04 没有修复）。第二，帮助窗口「功能」页的 5 条说明里还有 7 行写「本整合版本待真机确认」，其中第 196 行（S&Q 回放）、第 147 行（HEIF 实况照片）、第 148 行（连拍卡死）、第 133 行（HDF 异步处理）、第 122 行（10-bit HIF 的颗粒与 HDF）都已经有真机结果；HDF 连拍只对部分照片生效这个已知问题，帮助窗口没有提。
- 独立核验过程：`grep` 帮助窗口里的「待真机确认」「真机」；读 `git show fdbd9b8` 的说明和 `docs/manual-verification.md` 第九节第 5 小节的表；对照 README 第 58、59 行。
- 实际代码或机器指令证据：`round1-status-grep.f2.txt` 的 AUDIT-F-04 一节：`device_verified_status()` 的调用方只有 `--verify-bundle`；`help_window.py` 第 122、133、134、147、148、166、196 行。`release-manifest.json` 第 7 行 `"device_verified": true`。`docs/manual-verification.md` 第九节：「D8 场景 8：S&Q 回放 | 旧问题没有再出现」「D8 其余场景（2、3、5、6、7）| 用户确认已验证，没有逐项结论 | 实况照片关闭时连拍 9 张以上、HEIF（HIF）实况照片、RAW 预览应用、拍后自动回看、LUT 页黑边」。
- 根本原因：帮助文字是写在代码里的常量，不随清单和核验记录变；fdbd9b8 只改了清单、测试和文档，没有改 `help_window.py`。
- 触发条件：用户打开帮助窗口的「功能」页。
- 实际影响：用户看到的验证状态比实际旧。已经验证过的功能还写着待确认，已经有已知问题的功能没有提醒。不影响固件功能。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_gui_text_never_claims_a_fixed_device_verification_result` 只禁止界面出现「已通过真机验证」；第 2647 到 2663 行的测试要求上游声称的修复一律写成「待真机确认」。没有测试检查帮助文字与核验记录是否一致。
- 修复建议：按第九节的结果改写这 5 条说明：已有结论的改成结论，HDF 连拍的问题写明；第 134、166 行「拍后自动回看不显示预览」在核验记录里没有单独结论，可以继续写待确认；10-bit HIF 的颗粒与 HDF 改成「已知问题」。另外按第一轮 AUDIT-F-04 的建议，在刷机页加一句由清单 `device_verified` 决定的状态文字。
- 修复后需要增加的测试：把允许出现「待真机确认」的条目列成一份明确的清单，断言帮助文字里这个词只出现在这些条目里；清单 `device_verified` 为 true 和 false 时界面文字不同。
- 验证状态：已验证（文字比对）。每一条应当怎么写以维护者的核验记录为准，本组只指出不一致的地方。
- 结论置信度：高（不一致存在）。

### AUDIT-G-04

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

来源：audit-tests.md（第 1 轮）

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

### AUDIT-G-20

来源：audit-tests.md（第 2 轮）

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

### AUDIT-G-21

来源：audit-tests.md（第 2 轮）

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

### AUDIT-H-06

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）。主审计组裁决：包含 AUDIT-D-06 指出的位置，合并处理。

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）。主审计组裁决：包含 AUDIT-B-04、A-07、F-04 提到的注释位置，合并处理。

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

### AUDIT-H-20

来源：audit-docs.md（第 2 轮）

- 严重程度：P3
- 所属模块：发布清单与验证状态文档（exe 重建之后没有更新）
- 受影响文件：docs/release-assets.md 第 22、23、167 到 168 行；docs/manual-verification.md 第 397 到 401 行；docs/plan-device-stages.md 第 187、191 行；docs/analysis/extbank-persistence.md 第 78 行；主检出 build/gui/SHA256SUMS.txt（不在 git 里）
- 受影响提交：87738eb、9e372fd（记录了 exe 重建，上述文档没有一起更新）；fdbd9b8、58f0894（写下「待重建」的说法，当时属实）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：exe 已经重建四次，最近一次是 9e372fd 记录的 63,137,792 字节、acf59a25…，内嵌 device_verified 为 true 的清单。五处文档仍写它没有重建。release-assets.md 第 22 行的大小和哈希两列仍是「待 Windows 侧随新清单重建后填入」，括号里写「现有的 v1.1.0 构建都内嵌旧版补丁与 9 个模型」，这句在 HEAD 上不成立；第 167 到 168 行的人工确认第 10 条仍写「需重新构建并完成 --verify-bundle --stock 自检」。manual-verification.md 第九节第 6 小节待做的第 2 项、plan-device-stages.md 执行记录表的「前置：Windows 侧图形界面程序重建与界面核验」与「收尾」两行、extbank-persistence.md 第 78 行，都仍写图形界面程序待重建或待重新组装。另外，主检出 build/gui/SHA256SUMS.txt 只有一行，是 2026-12-13 旧 exe 的哈希 516f4af8…；README.md 第 29 行和用户指南第 18 行让用户靠 SHA256SUMS.txt 里的程序哈希识别本版。
- 独立核验过程：计算主检出 build/gui 下 exe 的大小和 sha256；读 build/gui/selfcheck-report.txt 与 build/gui-data；在 HEAD 运行 scripts/build_gui_data.py，与主检出 build/gui-data 逐文件比较；读 build/gui/SHA256SUMS.txt 和它的修改时间；用 git diff 确认上述文档行在 87738eb、9e372fd 之后没有改动。
- 实际代码或机器指令证据：exe 是 63,137,792 字节，sha256 是 acf59a25088e2e2fe330a727ef049de5d5a0f302fd118bc13c4c5649b4ee0bd6，PE 时间戳是 2026-12-16 03:37:16 UTC；selfcheck-report.txt 有六项 PASS，device_verified: True，生成哈希 1abff5b6…；build/gui-data 的 43 个文件与 HEAD 生成的结果逐个相同；SHA256SUMS.txt 的内容是「516f4af8…  z8-modfusion-gui-v1.1.0-win64.exe」，修改时间是 2026-12-13 23:37:16；release-assets.md 第 22 行原文「待 Windows 侧随新清单重建后填入（现有的 v1.1.0 构建都内嵌旧版补丁与 9 个模型，程序哈希见 gui-exe-build.md）」。
- 根本原因：构建记录按「新增一条」的方式写进 gui-exe-build.md，引用构建状态的其它文档没有一起更新。
- 触发条件：维护者按 release-assets.md 第一节的表准备发布资产；或者用户按 README.md 第 29 行用 SHA256SUMS.txt 核对程序。
- 实际影响：发布资产表里 exe 的大小和哈希是空的，括号里的说明与事实相反。如果 SHA256SUMS.txt 直接取 build/gui 下的现有文件，它与 exe 不匹配，用户核对会失败。界面核验确实还没有做，这一项的表述是对的。
- 是否可能影响刷机或设备安全：否。哈希不匹配的结果是核对失败，不会让用户刷入错误的固件。
- 目前测试是否能够发现：不能。tests/test_release_tool.py 里读文档的测试只核对哈希和链接。
- 修复建议：release-assets.md 第 22 行填入 63,137,792 字节和 acf59a25…，删去「现有的 v1.1.0 构建都内嵌旧版补丁与 9 个模型」；第 167 到 168 行改成「已重新构建并完成自检，桌面双击人工验收待做」；manual-verification.md 第九节第 6 小节、plan-device-stages.md 执行记录表、extbank-persistence.md 第 78 行同步修改；重新生成 build/gui/SHA256SUMS.txt。Release 创建之前，README 和用户指南不要用 SHA256SUMS.txt 作为识别本版的依据（见第一轮 AUDIT-H-03）。
- 修复后需要增加的测试：一个只读测试，断言 release-assets.md 里 exe 条目的大小和哈希等于 gui-exe-build.md 里「本次构建」的大小和哈希。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-21

来源：audit-docs.md（第 2 轮）

- 严重程度：P3（按最坏合理情形给出：用户读到套件说明，选择非默认的模型版本，以为检测效果经过真机验证）
- 所属模块：命令行套件说明（src/z8aio/release.py 的 _kit_readme）
- 受影响文件：src/z8aio/release.py 第 2134 到 2138 行；tests/test_release_tool.py 第 1645 到 1664 行
- 受影响提交：6b58867（写入这段固定文字，第一轮 AUDIT-H-02 和项目核验报告 D1-07 已指出是潜在问题）；fdbd9b8（清单改为 true，测试断言同步改为「已通过真机验证」，潜在问题变成现实）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：清单的 device_verified 为 true 时，套件说明写「本版本 05.01.p1 已通过真机验证，五类主体识别模型与两类自动模式对象分类模型的检测效果也完成了真机验证」。签收记录（docs/manual-verification.md 第 376 到 390 行）写的是：用户按阶段整体确认，没有逐项记录；D8 场景 4 未通过，场景 1 有新问题；刷入的是默认推荐组合。V1、CAL、V3 等非默认的模型版本没有真机记录。套件说明没有带这些限定，读起来像七类模型的所有版本都经过完整的真机验证。七份项目文档也没有一处说明只有默认推荐组合有真机记录。
- 独立核验过程：读 release.py 第 2133 到 2146 行；读 tests/test_release_tool.py 里与 _kit_readme 有关的断言和 fdbd9b8 对它们的改动；读 docs/manual-verification.md 第 376 到 390 行；读 model-combinations.json 的默认组合。
- 实际代码或机器指令证据：release.py 第 2135 到 2138 行「if m.device_verified: verification = (f"本版本 {m.version} 已通过真机验证，五类主体识别模型与两类自动模式\n" "对象分类模型的检测效果也完成了真机验证。\n")」；tests/test_release_tool.py 第 1649 到 1651 行「assert m.device_verified is True」「assert "已通过真机验证" in real_text」；docs/manual-verification.md 第 376 行「这次签收不等于 D1 到 D8 的每个场景都通过：D8 场景 4 未通过，场景 1 有新问题」。
- 根本原因：模板把验证范围写成固定文字，范围不来自清单；清单只有一个布尔值。
- 触发条件：用当前清单组装命令行套件。release-assets.md 人工确认第 9 条把这项列为待办。
- 实际影响：套件的 README.txt 对验证范围的说法比签收记录强。命令行套件还没有组装，这句话目前只在源码和测试里。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。test_kit_readme_honest_when_unverified_and_verified 断言了这句话存在。
- 修复建议：模板只写有依据的内容，例如「本版本 05.01.p1（默认推荐组合，Build ID 0xF9CAEA98）已于 2026-12-15 由用户按阶段确认真机验证后签收。这次验证不是全覆盖测试，D8 的一个场景未通过，两个已知问题见项目 README。其它模型组合没有真机记录。」范围和限定由清单的新字段决定，或者写成常量并在每次冻结时更新。同步修改测试断言。README 和用户指南各加一句「只有默认推荐组合有真机记录」。
- 修复后需要增加的测试：一个测试在 device_verified 为 true 时渲染 _kit_readme，断言文字包含「默认推荐组合」和「不是全覆盖」，并且不包含「检测效果也完成了真机验证」。
- 验证状态：已验证（文字与清单状态）；真机范围以用户签收为准，本组无法独立复核
- 结论置信度：高

### AUDIT-H-22

来源：audit-docs.md（第 2 轮）

- 严重程度：P3
- 所属模块：GUI 帮助文案与功能清单
- 受影响文件：src/z8aio_gui/help_window.py 第 114 到 134、147 到 148、166、196 行；tests/test_gui_app.py 第 2661 到 2663 行；docs/feature-catalog.md 第 7、13 行
- 受影响提交：fdbd9b8（清单改为 true，帮助文案没有跟着改）；299e8da、912cbec、87738eb、9e372fd（带着这些文案重建了 exe）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：帮助窗口有 7 处写「本整合版本待真机确认」（第 122、133、134、147、148、166、196 行），涉及胶片颗粒与 HDF 对 .HIF 的效果、HDF 异步处理、拍后自动回看、实况照片关闭时连拍 9 张以上。现在构建出来的 exe 内嵌的清单是 device_verified 为 true。其中三项已经有了真机结论：颗粒与 HDF 对 HIF 照片不生效或不稳定生效（D8 场景 4 未通过）；JPEG 连拍里 HDF 只作用于部分照片（场景 1 的新问题）；实况照片关闭时连拍 9 张以上的卡死没有再出现。帮助文案没有写前两个问题。docs/feature-catalog.md 只写了 HIF 一项，没有写 JPEG 连拍一项。
- 独立核验过程：在 help_window.py 里找「待真机确认」；读第 110 到 200 行；读 tests/test_gui_app.py 第 599 到 612 行和第 2645 到 2663 行；读 build/gui/selfcheck-report.txt 确认 exe 内嵌清单的状态；对照 README.md 第 56、57 行和功能清单第 7、13 行。
- 实际代码或机器指令证据：help_window.py 第 133 行「这是上游 r32 的新改动，本整合版本待真机确认」；tests/test_gui_app.py 第 2663 行「assert "待真机确认" in text」；第 599 到 612 行的测试要求主窗口和帮助页都不出现「真机验证状态」。
- 根本原因：帮助文字按「上游声称已修复，待真机确认」写死，并有测试固定；签收之后没有回头改帮助文字。界面又不显示清单里的验证状态，清单改为 true 对用户不可见。
- 触发条件：用户打开当前 exe 的帮助窗口，读这几个条目。
- 实际影响：用户在帮助里看到与当前状态不符的「待真机确认」，也不知道连拍时 HDF 可能只有部分照片生效。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。第 2661 到 2663 行的测试要求「待真机确认」出现在文字里，修改文案会让它失败。
- 修复建议：按签收结果改写这几个条目。HIF 的颗粒与 HDF 写成已知问题；HDF 异步处理写明连拍里可能只有部分照片带 HDF；实况照片关闭时连拍写成已验证但不是全覆盖；自动回看保留「没有真机结论」。同步修改测试。功能清单第 13 行补一句 JPEG 连拍的限制。
- 修复后需要增加的测试：把第 2661 到 2663 行的断言改成检查每个条目带有明确的状态词（「已知问题」或「没有真机结论」），不再要求出现「待真机确认」。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-23

来源：audit-docs.md（第 2 轮）

- 严重程度：P3
- 所属模块：构建记录文档
- 受影响文件：docs/analysis/gui-exe-build.md 第 68、70、126 到 131 行；docs/release-assets.md 第 40、219 行
- 受影响提交：分支前已有，这些行在范围内没有改动；本轮的 exe 重建使这份文档成为发布核对的依据
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：同一份文档里有两组数字互相矛盾。第 68 行写「暂存目录的 z8aio 仅含 4 个用户侧模块」，第 54 到 55 行写「KIT_SRC_MODULES 的八个用户侧模块」；release.py 第 2108 行起的 KIT_SRC_MODULES 有 8 个模块。第 70 行写「共 44 个白名单文件」，第 49 行和第 136 行写 43 个；build_gui_data.py 实际复制 43 个。第 126 到 131 行的自检输出样例是早期的四项（资源、界面、z8cardwav、生成），现在的 selfcheck-report.txt 是六项，另有 build_id、device_verified、features 三行。release-assets.md 第 40 行同样写 4 个模块，第 219 行写「四项都是 PASS」。
- 独立核验过程：读文档的相关行；读 release.py 的 KIT_SRC_MODULES；在 HEAD 运行 build_gui_data.py 并数文件；读 build/gui/selfcheck-report.txt。
- 实际代码或机器指令证据：KIT_SRC_MODULES 从 __init__.py 到 release.py 共 8 个文件；主检出 build/gui-data 与 HEAD 生成的数据目录都是 43 个文件；selfcheck-report.txt 有 6 行 PASS。
- 根本原因：套件模块从 4 个增加到 8 个、白名单从 44 调整为 43、自检从四项增加到六项时，只改了文档开头的构建记录，参数说明和输出样例没有改。
- 触发条件：维护者按第三节的参数说明和第五节的输出样例核对构建。
- 实际影响：核对时数字对不上，风险低。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：第 68 行改 8 个模块；第 70 行改 43 个文件；第 126 到 131 行换成当前自检报告的格式；release-assets.md 第 40 行改 8 个模块（第一轮 AUDIT-H-04 已列），第 219 行改六项。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-06

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：许可证（命令行套件）
- 受影响文件：`src/z8aio/release.py`（`KIT_SRC_MODULES`、`KIT_CARDWAV_FILES`，第 2108 到 2131 行、`_kit_readme`，第 2133 到 2193 行、`_build_kit_inner`，第 2257 到 2350 行）、`scripts/build_release_kit.py`、`docs/release-assets.md` 第二节
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：05.01.p1 基础补丁 0x97D1176C
- 涉及固件地址：不适用（关系到整个补丁）
- 问题描述：命令行套件 `z8-modfusion-kit-v1.1.0.zip` 携带预编译补丁。补丁的 data 记录是 fenestra-z8（CC BY-NC-SA 4.0）、NikonFirmwarePatch（GPL-3.0-only）、z8-card-wav（GPL-3.0-only，含 GPL-3.0-or-later 文件）、spaf（GPL-3.0）和本项目自有代码的机器码。套件只带本项目的 `LICENSE` 和 z8-card-wav 的 11 个文件（其中 4 个是许可文件），不带 fenestra-z8 的 `LICENSE`、`LICENSE-Z8.md`、`EXCEPTIONS.md`、`NOTICE`，也不带 NikonFirmwarePatch 的 `LICENSE` 与 `NOTICE.md`、spaf 的 `LICENSE` 与 `NOTICE`。套件的 `README.txt` 只说明了 card-wav 的许可。EXE 带了其中大部分文本，两种分发形式不一致。
- 独立核验过程：读 `release.py` 里套件的文件清单和 README 模板，与 EXE 的 `LICENSE_SOURCES`（16 项）对照。
- 实际代码或机器指令证据：`_build_kit_inner` 的 `copies` 列表是 `scripts/release_firmware.py`、8 个 `z8aio` 模块、`KIT_CARDWAV_FILES` 的 11 个文件、`release-manifest.json`、`model-combinations.json`、本项目的 `LICENSE`、`docs/release-user-guide.md`、15 个模型。`README.txt` 里关于许可的只有两句：「本项目自有代码采用 AGPL-3.0 许可证（见 LICENSE）」和「封包代码来自 z8-card-wav v0.1.1（GPL-3.0-only，...）」。`LICENSE_SOURCES` 的第 4 到 8 项（fenestra 四份文件和 `nfp-NOTICE.md`）以及第 10 项 `GPL-3.0.txt` 都不在套件里。
- 根本原因：套件的文件清单是 2026-12-11 按 r17 时期的组件列的。之后换了 r31、r32 底座，EXE 的许可清单跟着扩充，套件的清单没有改。
- 触发条件：分发套件 zip。
- 实际影响：对套件的接收者，CC BY-NC-SA 4.0 第 3(a)(1) 条要求的署名和许可证文本没有提供，GPLv3 第 4、6 节要求的许可证副本和声明对 NikonFirmwarePatch、spaf 的片段也没有提供。套件 `README.txt` 还写着「补丁不携带原厂固件内容」，没有写补丁里各项内容的来源和许可。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。没有测试检查套件里的许可文件清单。
- 修复建议：让套件复用 `LICENSE_SOURCES` 里与补丁相关的条目（fenestra 四份、`nfp-NOTICE.md`、`GPL-3.0.txt`，再加上 spaf 的 `LICENSE` 和 `NOTICE`）。在 `README.txt` 里写明补丁各片段的来源和许可。
- 修复后需要增加的测试：组装套件后断言许可文件集合等于期望集合。
- 验证状态：已验证（代码阅读）。套件 zip 没有组装，产物没有检查。
- 结论置信度：高

### AUDIT-I-07

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：许可证（分发声明）
- 受影响文件：`README.md`（「发布方式与许可证」和「致谢」两节）、`LICENSE`（样板声明）、`src/z8aio/release.py`（`_kit_readme`）、`src/z8aio_gui/help_window.py`（`COMPONENTS`）、`docs/release-assets.md` 第三节
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：05.01.p1（基础 0x97D1176C，默认组合 0xF9CAEA98）
- 涉及固件地址：不适用
- 问题描述：三处陈述互不一致。（1）EXE 和套件被声明为 AGPL-3.0，AGPL 允许商业再分发。内嵌的补丁却含 CC BY-NC-SA 4.0 的材料（禁止商业再分发）和由 Microsoft YaHei 派生的数据。（2）没有任何地方为补丁文件 `Z_8_AIO_0501p1.patch` 本身声明许可，README 的 AGPL 只覆盖「自有代码」。（3）README 的致谢把 fenestra-z8 的成果称为「开源成果」，把全部上游统称「开源社区项目」，而 fenestra-z8 的 `LICENSE-Z8.md` 写明它是「a source-available license with a NonCommercial restriction, not an OSI-approved open-source software license」。
- 独立核验过程：读 README、LICENSE、fenestra-z8 的四份许可文件、`docs/release-assets.md`。对照 AGPLv3 第 5(c) 节和 aggregate 的定义。
- 实际代码或机器指令证据：README 写「本项目自有代码采用 AGPL-3.0 许可证...各子模块保留原许可证，包括 fenestra-z8 的 CC BY-NC-SA 4.0...」。`docs/release-assets.md` 写「补丁内 GPL 与 CC BY-NC-SA 片段共存于同一文件...严格意义上两者无法同时满足于「同一组合作品」的定性」，项目已经把这个定性问题列为人工确认项。EXE 帮助窗口的 fenestra 条目写「仅限非商业使用」，但 `LICENSE` 文件和套件 `README.txt` 里没有任何提示说明 AGPL 声明不覆盖内嵌的第三方数据。
- 根本原因：许可声明按「代码仓库」组织，没有为「二进制分发物及其内嵌数据」写一份覆盖全部内容的 NOTICE。
- 触发条件：下游再分发 EXE、套件或补丁，尤其是商业再分发。
- 实际影响：声明与内容不符。下游如果按 AGPL 声明商业再分发整个 EXE，就会同时再分发受 NC 条款限制的材料。CC BY-NC-SA 的相同方式共享条款和 GPL-3.0-only 在同一个二进制里怎样共存，项目已经列为人工确认项，本组只指出义务上的缺口，不下法律结论。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用（文档）。
- 修复建议：新增一份覆盖分发物的 NOTICE，随套件和 EXE 分发，逐项写明：本项目自有代码 AGPL-3.0-or-later。补丁中的 fenestra 片段及其改编是 CC BY-NC-SA 4.0，署名 YCX81，说明本项目做了修改。NikonFirmwarePatch、spaf、z8-card-wav 的片段是 GPL-3.0-only 或 GPL-3.0-or-later。字体数据的来源。模型文件的情况。并明确写出「EXE 与套件是多个独立作品的汇总，AGPL 声明不覆盖这些第三方内容，商业再分发受 NC 条款限制」。README 里的「开源」改成准确的说法。
- 修复后需要增加的测试：不需要自动化测试，列入发布前人工确认清单。
- 验证状态：已验证（文档阅读），法律定性不下结论
- 结论置信度：事实高

### AUDIT-I-08

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：供应链与文档（对应源码指引、构建输入）
- 受影响文件：`src/z8aio_gui/__init__.py`（`REPO_URL`）、`src/z8aio_gui/help_window.py`（`QT_SOURCE_URL`、`PYSIDE_SOURCE_URL`、FFmpeg 的源码链接）、`src/z8aio/release.py`（`_kit_readme` 里的仓库地址）、`scripts/build_gui_data.py`（`FONT_HINTS`）、`scripts/build_ffmpeg_slim.py`（`TOOLCHAIN_REL`，没有下载地址）、`tools-src/gui-build/pyproject.toml`（`requires-python = ">=3.12"`）、`.python-version`（3.12，对仓库外的暂存目录不生效）
- 受影响提交：8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：三件事。（1）EXE 和套件里指向源码的链接只有仓库主页 `https://github.com/GoldJohnKing/z8-modfusion`（main 分支），没有提交号或标签。EXE 不记录自己的源码提交和子模块提交。（2）构建输入不在仓库里：三份字体（gitignored）、F-LUT 压缩包、NFP toolkit、`msyh.ttc`、LLVM-MinGW 工具链。字体只有一句提示文字，没有下载 URL。工具链只有版本名和哈希，没有下载 URL。Qt 的源码链接是 `https://download.qt.io`（站点根目录），PySide6 的链接是 pyside-setup 的默认分支，都不是 6.12.1 的具体位置。（3）GUI 构建用的 Python 解释器没有固定：`pyproject.toml` 只写 `>=3.12`，暂存目录在 `%TEMP%` 下读不到仓库的 `.python-version`，`docs/analysis/gui-exe-build.md` 记录实际用的是 CPython 3.13.9。
- 独立核验过程：读上述文件里的常量。读 `docs/analysis/gui-exe-build.md` 的构建环境表和第二节。
- 实际代码或机器指令证据：`QT_SOURCE_URL = "https://download.qt.io"`、`PYSIDE_SOURCE_URL = "https://code.qt.io/cgit/pyside/pyside-setup.git"`、`FONT_HINTS` 是「请从 SarasaUiSC-TTF-1.0.44.7z 提取后放入 build/inputs/fonts」。`build_ffmpeg_slim.py` 的报错信息是「安装 {TOOLCHAIN_RELEASE} 到 {TOOLCHAIN_REL}」，没有地址。`gui-exe-build.md` 的「Python | uv 管理的 CPython 3.13.9」与 `pyproject.toml` 的「>=3.12」不是同一个约束。
- 根本原因：构建脚本按「本机已经准备好这些文件」的前提编写。
- 触发条件：第三方要从源码重建 EXE 或补丁，或者要确认某个 EXE 对应哪一份源码。
- 实际影响：AGPLv3 第 6(d) 节要求在目标码旁边给出指向对应源码的清楚指引，并保证源码可用。指向 main 分支的链接在仓库继续提交之后就不再对应这份二进制。重建者找不到字体和工具链的官方下载位置。Python 版本不同时，EXE 内嵌的运行时不同。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：构建时把提交号、子模块提交表、Python 版本写进一个随 EXE 和套件分发的 `SOURCE.json`。帮助窗口和套件 README 链接到固定的发布标签。为字体和工具链写明下载 URL 与哈希。在 `tools-src/gui-build` 放 `.python-version` 固定 3.13.9。Qt 和 PySide6 的链接改成具体版本的地址。
- 修复后需要增加的测试：`build_gui_data.py` 校验 `SOURCE.json` 存在，并且里面的提交号等于当前 `HEAD`。
- 验证状态：已验证（代码阅读）
- 结论置信度：高

### AUDIT-I-09

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：构建与文档（FFmpeg NOTICE 与实际配置）
- 受影响文件：`assets/FFmpeg-NOTICE.md`、`scripts/build_ffmpeg_slim.py`（`DEMUXERS`、`DECODERS`、`PARSERS`、`CONFIGURE_FLAGS`）、`build/ffmpeg-slim/manifest.json`、`docs/release-assets.md`
- 受影响提交：69aef66（构建脚本新增）、6e04df1（NOTICE 新增）、8b46831（两者最后修改）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：NOTICE 的许可类型、源码地址与哈希、工具链、configure 参数都与实际构建一致，有四处出入。（1）`DEMUXERS` 里的 `webm` 在 FFmpeg 9.0.2 的 configure 里不是组件名，`--enable-demuxer` 的这一项被静默忽略，WebM 实际由 matroska 解复用器处理。（2）NOTICE 只写了 aresample 滤镜。ffmpeg 命令行程序会自动再启用 11 个滤镜（aformat、anull、atrim、crop、format、hflip、null、rotate、transpose、trim、vflip），脚本还显式启用了 2 个 bitstream 滤镜（null、aac_adtstoasc），这些 NOTICE 都没有列。（3）NOTICE 的解码器清单没有写 mp1、mp2。（4）NOTICE 没有提到静态链接进 `ffmpeg.exe` 的 mingw-w64 运行库。
- 独立核验过程：在本组目录 `build/audit-exp-i/ff/build` 按脚本原样的 31 个参数实际运行 configure，读 `config.h` 和 `config_components.h`（`exp_i3b_configure_run.sh`，输出 `exp_i3b.out`）。静态遍历 configure 的依赖图（`exp_i3a_configure_deps.py`，输出 `exp_i3a.out`）。从 `ffmpeg.exe` 提取内嵌的 configuration 字符串与 manifest 比较（`exp_i1b_ffmpeg_arena.py`）。
- 实际代码或机器指令证据：`FFMPEG_LICENSE` 是「LGPL version 2.1 or later」。`CONFIG_GPL`、`CONFIG_NONFREE`、`CONFIG_VERSION3` 都是 0。启用解码器 45 个，与请求的 45 个相同。请求解复用器 24 个，启用 23 个，缺 `webm`。滤镜 12 个。二进制内嵌的 configuration 与 manifest 的 `configure_flags` 按 token 比较相同。二进制里有「Mingw-w64 runtime failure:」字符串。
- 根本原因：NOTICE 是按脚本常量手写的，没有从 configure 的实际输出生成。
- 触发条件：读者按 NOTICE 理解构建内容。
- 实际影响：功能上没有问题，WebM 文件可以由 matroska 解复用器处理。NOTICE 作为许可文档，与实际的组件清单有出入。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。manifest 的 `signature` 只保证脚本参数不变，不验证实际启用的组件集合。
- 修复建议：构建时保存 configure 的输出或 `config_components.h`，用它生成 NOTICE 的组件清单。从 `DEMUXERS` 里删掉 `webm`，或者在 NOTICE 里说明。
- 修复后需要增加的测试：构建后断言 `config_components.h` 里启用的解码器集合等于 `DECODERS`。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-10

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：许可证（FFmpeg 源码提供方式）
- 受影响文件：`assets/FFmpeg-NOTICE.md`、`src/z8aio_gui/help_window.py`（FFmpeg 条目的链接）、`docs/release-assets.md`
- 受影响提交：6e04df1、8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：`ffmpeg.exe` 是把 libavcodec 等库和 mingw-w64 运行库静态链接进一个可执行文件的形式分发的。LGPL-2.1 第 6 节要求随可执行文件给出显著声明和许可证副本（已满足：NOTICE 和 `LGPL-2.1.txt`），并且满足四种方式之一：附完整源码、三年有效的书面报价、转达上游的书面报价、或者在同一个提供地点给出同等的获取途径。项目在 NOTICE 里给了 ffmpeg.org 的源码包 URL、SHA-256、构建脚本和工具链信息。Release 页面不提供源码包，NOTICE 里没有书面报价。
- 独立核验过程：读 NOTICE 和 LGPL-2.1 第 6 节原文。项目自带的 `LGPL-2.1.txt` 与 FFmpeg 源码树的 `COPYING.LGPLv2.1` 逐字节相同。
- 实际代码或机器指令证据：NOTICE 写「FFmpeg 源码：https://ffmpeg.org/releases/ffmpeg-9.0.2.tar.xz」，全文没有书面报价的字样。帮助窗口 FFmpeg 条目的两个链接指向 ffmpeg.org 和 main 分支上的构建脚本。
- 根本原因：按常见的「链接到上游源码」做法处理，没有对照第 6 节的四种方式。
- 触发条件：分发 EXE。
- 实际影响：按第 6 节的字面要求，现有做法不落入四种方式里的任何一种。链接也可能失效（ffmpeg.org 只保留一段时间的旧版本）。构建本身是可复现的（主审计组已经复现）。本组不下法律结论。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在 `FFmpeg-NOTICE.md` 里加一段书面报价（三年内有效，按成本价提供 ffmpeg-9.0.2 源码包与构建脚本），或者把源码包和构建脚本作为 Release 资产放在同一个页面。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证（文本比对），法律定性不下结论
- 结论置信度：中

### AUDIT-I-11

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：GUI（配套工具外链）
- 受影响文件：`src/z8aio_gui/companion_tools.py`（`chroma_atlas` 条目，第 78 到 95 行）、`src/z8aio_gui/app.py`（第 1198 到 1212 行的 link 分支，第 1128 行的 `openUrl`）
- 受影响提交：9b0f31f、69aef66
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：色彩图鉴（Chroma Atlas）的地址是 `https://legend-authentication-phoenix-assess.trycloudflare.com`，一个 Cloudflare 临时隧道域名。工具卡片只有一个「在线」标签，没有说明这是第三方服务、用户上传的照片会发送到该服务器、域名是临时的。点击后直接用系统默认浏览器打开，没有确认步骤，完整 URL 只在打开失败时显示。README 写了「这个工具需要联网」。
- 独立核验过程：读 `companion_tools.py` 和 `app.py` 的 link 分支。
- 实际代码或机器指令证据：`CompanionToolSpec(key="chroma_atlas", ..., badges=(("在线", "accent"), ...), note="", url="https://legend-authentication-phoenix-assess.trycloudflare.com")`。`app.py` 第 1198 行 `if spec.kind == "link":` 之后调用第 1128 行的 `QDesktopServices.openUrl(QUrl(url))`。
- 根本原因：外链条目只定义了「在线」一个属性。
- 触发条件：用户在配套工具页点击「打开」。
- 实际影响：临时域名随时会失效。该服务不受本项目控制，内容可以变化。用户不知道照片会离开本机。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：在 `note` 字段写明「第三方在线服务，需要联网，上传的照片会发送到该服务。地址是临时域名，可能失效」。考虑打开前弹出确认并显示完整 URL。
- 修复后需要增加的测试：GUI 测试断言 link 类型的条目带有第三方和联网说明。
- 验证状态：已验证（代码阅读）
- 结论置信度：高

### AUDIT-I-12

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：供应链（构建期下载与固定）
- 受影响文件：`scripts/build_gui_exe.ps1`、`scripts/build_ffmpeg_slim.py`（`TOOLCHAIN_KEY_FILES`）、`tools-src/gui-build/pyproject.toml`、`src/z8aio/base.py`（`DEFAULT_FONT`）
- 受影响提交：69aef66、8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：四处没有按哈希固定，或者没有固定。（1）Nuitka 在 Windows 上做 onefile 构建必须使用 Dependency Walker，首次构建时从 `https://dependencywalker.com/depends22_x64.zip` 下载 `depends.exe` 并在构建机上执行。Nuitka 4.4.2 的下载代码不校验内容哈希。项目脚本没有预置或固定这个文件。（2）LLVM-MinGW 工具链只校验 9 个文件，实际链接进 `ffmpeg.exe` 的 mingw-w64 CRT 库和 compiler-rt 不在清单里。（3）GUI 构建的 Python 解释器没有固定（见 AUDIT-I-08）。（4）`msyh.ttc` 有哈希，没有来源地址。
- 独立核验过程：读 `tools-src/gui-build/uv.lock`（`exp_i8_uvlock.py`）。下载锁定的 wheel 和 sdist 并比对哈希。在 Nuitka 4.4.2 的源码里读 `nuitka/freezer/DllDependenciesWin32DependsExe.py` 和 `nuitka/utils/Download.py`。
- 实际代码或机器指令证据：`getDependsExePath()` 里是 `getCachedDownload(name="dependency walker", url="https://dependencywalker.com/depends22_x64.zip", binary="depends.exe", unzip=True, flatten=True, ...)`，拒绝信息是「Nuitka does not work in '--mode=standalone' or '--mode=onefile' on Windows without dependency walker.」。`Download.py` 里 `sha256` 只出现在第 227 行 `cache_key = hashlib.sha256(url.encode("utf8")).hexdigest()`，是用来命名缓存目录的。`TOOLCHAIN_KEY_FILES` 的 9 项是 `bin/` 下的 7 个工具和 `lib/` 下的 2 个 LLVM 库，没有 `x86_64-w64-mingw32/lib` 下的 CRT 文件。
- 根本原因：构建脚本把 Nuitka 和工具链当成可信的本机环境。
- 触发条件：在 Windows 上执行 `scripts/build_gui_exe.ps1`。
- 实际影响：构建机上会执行一个没有经过哈希校验的第三方可执行文件。被篡改的 CRT 不会被发现。已经按哈希固定并经本组核对的有：FFmpeg 源码包、uv.lock 的 11 个包、三份字体、F-LUT 压缩包、两个 HTML 工具、15 个模型、预编译补丁。程序运行时没有下载行为。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：把 `depends.exe` 放进项目工具目录并按哈希校验（Nuitka 会从缓存目录读取）、`TOOLCHAIN_KEY_FILES` 增加 `crt2.o`、`libucrt.a`、`libmingwex.a`、`libclang_rt.builtins-*.a` 等链接期文件。为工具链写明下载 URL 和压缩包哈希，并在脚本里验证压缩包。
- 修复后需要增加的测试：构建前断言全部固定文件的哈希。
- 验证状态：部分验证。Nuitka 的行为来自源码阅读，没有在 Windows 上实际构建并观察下载，也没有取得构建日志确认 `depends.exe` 是否被下载过。
- 结论置信度：中

### AUDIT-I-13

来源：audit-licenses.md（第 1 轮）

- 严重程度：P3
- 所属模块：外部资源（spaf 数据来源披露）
- 受影响文件：`refs/z8-single-point-subject-detection/NOTICE`、`data/README.md`、`src/z8aio/harvest/spaf.py`、`src/z8aio/chain.py`、`src/z8aio/release.py`（`_kit_readme` 的「补丁不携带原厂固件内容」）、`release-manifest.json`（`patch.role`）、`docs/release-assets.md`
- 受影响提交：子模块在审计范围内没有变化（基准和目标都是 `f1f6ac9`）、`release.py` 最后修改 6b58867
- 涉及固件版本及 Build ID：05.01.p1 基础补丁 0x97D1176C
- 涉及固件地址：core_lite 在文件偏移 `0x8D2000`（VA `0x40A32000`），长 1,552 字节。arena 在文件偏移 `0x8D3000`（VA `0x40A33000`），长 7,600 字节
- 问题描述：项目在清单、套件 README 和文档里声明预编译补丁「不携带原厂固件内容」，依据是对 Z8 C 3.11 stock MAIN 的 16 字节窗口检查（本组复核为 0 段）。这个检查的对照物只有 Z8 C 3.11。补丁携带 spaf v36-lite 的 arena，它与上游 `arena_v35.bin` 的 7,600 字节里有 7,516 字节相同。上游 NOTICE 写明这个 arena 含「a producer slice derived from Nikon Z9 5.30 firmware for interoperability」。这部分内容不会被现有检查发现，文档也没有向用户披露。
- 独立核验过程：把补丁应用到 `stock_main.bi`，在结果里定位 `arena_v35.bin` 和 `core_lite.bin`（`exp_i1c_spaf_locate.py`，输出 `exp_i1c.out`）。读上游 NOTICE 和 `data/README.md`。读 `build_v36lite.py` 确认 lite 版也写入 arena。
- 实际代码或机器指令证据：arena 的对齐位置是 `0x8D3000`，相同字节 7,516/7,600（98.9%），最长相同段 2,110 字节。补丁在这个窗口的记录是 data 5,614 字节、copy 994 字节。stock 在这个窗口全零。core_lite 的对齐位置是 `0x8D2000`，相同 1,544/1,552（99.5%），补丁记录是 data 1,235 字节。`src/z8aio/harvest/spaf.py` 的文件头写「4) arena 放 0x84000（断言 stock 全零）」，实际合成后 arena 在 `0x8D3000`，是 `chain.py` 换窗后的位置。
- 根本原因：泄漏检查的对照物只有 Z8 C 3.11 一份固件。
- 触发条件：分发补丁。
- 实际影响：「不携带原厂固件内容」的声明对 Z8 C 3.11 成立，对 Z9 5.30 没有验证，也见不到披露。哪一段字节来自 Z9 5.30，本组无法确定（没有 Z9 固件可以对照），证据不足，不下结论。不影响固件功能。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。测试只对照 Z8 C 3.11。
- 修复建议：文档改成「对 Z8 C 3.11 原厂固件的 16 字节以上子串为零。spaf 的 arena 含上游声明的 Z9 5.30 互操作片段」。向上游确认片段的范围。在人工确认清单里加一项。
- 修复后需要增加的测试：不需要自动化测试。
- 验证状态：部分验证（arena 在补丁中已验证，Z9 来源依赖上游陈述）
- 结论置信度：中

### AUDIT-M-02

来源：主审计组（第 1 轮）

- 严重程度：P3
- 所属模块：合成流水线
- 受影响文件：src/z8aio/compose.py 的 assert_copy_end 和 decode_copy_end
- 受影响提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：见描述
- 问题描述：启动拷贝窗口 [0x40200000, 0x40C00000) 的长度 0xA00000 恰好等于固定复制长度和第二块缓冲区的偏移，没有余量。底座已经把窗口开到上限，本项目叠加层在窗口内的最高地址是 0x40A382C0。
- 独立核验过程：见 audit-verification.md 对应小节
- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/
- 根本原因：见描述
- 触发条件：见描述
- 实际影响：见描述
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不能
- 修复建议：窗口本身没有越界（主审计组独立反汇编核实）。风险在将来：底座再增大窗口会越界，而本项目只在叠加层一侧有 assert_copy_end。建议在 compose 里加一条断言：解码出的拷贝终点不超过 0x40C00000。
- 修复后需要增加的测试：加一个单元测试：把底座拷贝终点改成 0x40C00004，断言 compose 拒绝。
- 验证状态：已验证（来源已标明）
- 结论置信度：中到高

### AUDIT-A-04

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P4
- 所属模块：z8aio/cwburst
- 受影响文件：src/z8aio/cwburst.py（derive_cwburst 的漂移自检）
- 受影响提交：afe6c23
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40F9D06C 到 0x40F9D080
- 问题描述：序列收尾函数的「后续指令不得漂移」自检只核对 0x40F9D070、0x40F9D074、0x40F9D07C 三个字，漏掉 0x40F9D078 的 `movk x8,#0,lsl#48` 和 0x40F9D080 的 `ret`。
- 独立核验过程：反汇编原厂 0x40F9D06C 起的 6 条指令；对照 derive_cwburst 的检查列表。
- 实际代码或机器指令证据：原厂 0x40F9D078 = `f2e00008`（movk x8,#0,lsl#48），AIO 同位相同；检查列表三项。
- 根本原因：检查列表手写时少列了一条。
- 触发条件：其它层将来改动了 0x40F9D078 或 0x40F9D080。
- 实际影响：固件字节本身正确；只是构建期的防线少一条，漂移时要到冒烟阶段才暴露。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：把 0x40F9D078（0xF2E00008）和 0x40F9D080（0xD65F03C0）加进检查列表。
- 修复后需要增加的测试：在 tests/test_cwburst.py 里构造 0x40F9D078 漂移的镜像，断言 derive_cwburst 抛错。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-A-05

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P4
- 所属模块：z8aio/liveguard
- 受影响文件：src/z8aio/liveguard.py
- 受影响提交：c069076（引入），1cbb728（后续修改）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x44F6C330、0x40A37000、0x4019FB10、0x40E30E3C
- 问题描述：wanted() 在 m2_api 被调用时求值一次，fenestra 的 live_shutter_dispatch 在消息出队时再求值一次。两次之间 Live 录音状态从不接管变为接管时，card-wav 已经替换了回调，fenestra 出队时看到非原厂回调而不接管，自定义快门声会在 Live 录音刚开始时播放一次。
- 独立核验过程：读 card-wav 包装体 0x44F6CB48 对返回值的处理、m2_api 的 args[3] 替换逻辑、fenestra 的 photo() 和 wanted() 源码与反汇编。没有可复现的时序证据。
- 实际代码或机器指令证据：m2_api 第 121 行 `args[3]=(uintptr_t)callback_slots[slot]`；live_shutter_z8.c 第 155 到 162 行 photo() 要求回调等于 0x40F9D194；第 263 行 `if(p&&wanted(r))`。
- 根本原因：两个判定点之间没有原子性。
- 触发条件：声音请求建立到消息出队之间，Live 状态恰好变为满足接管条件。
- 实际影响：可能偶发一次自定义快门声混入 Live 录音的开头。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。tests/test_liveguard.py 只验证单次求值。
- 修复建议：记为已知限制。如果要消除，需要让 fenestra 的分派也识别 card-wav 的回调槽，或者在 Live 状态切换时同步清 card-wav 的 route 和 active。
- 修复后需要增加的测试：单元测试覆盖不了，列入真机验证项。
- 验证状态：未验证（需要真机或全系统仿真的时序）
- 结论置信度：中

### AUDIT-A-06

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P4
- 所属模块：z8aio/spaf_defaults
- 受影响文件：src/z8aio/spaf_defaults.py、docs/superpowers/specs/2026-12-13-spaf-default-all-on-design.md
- 受影响提交：b702f40
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40A38000、0x40A38040、0x40A38080
- 问题描述：三处 Hook 可能在不同任务里执行，首次初始化没有互斥。设计文档 4.2 节已经分析：两个核同时进入冷路径时，读到「照片已写、视频未写」的那个核会提前写标记，第三个核可能短暂读到视频掩码为 0，随后自愈。
- 独立核验过程：读跳板指令顺序；对照设计文档的说明。没有做双核仿真。
- 实际代码或机器指令证据：跳板 +0x14 到 +0x34 的顺序是读照片、读视频、写照片、写视频、写标记；「已有配置」分支在 +0x20 判断后直接到 +0x34 写标记。
- 根本原因：初始化分两步写掩码，标记只有一个状态。
- 触发条件：首次冷启动时两个核在同一瞬间进入不同 Hook 的冷路径。
- 实际影响：极窄窗口内可能有一帧读到视频掩码为 0，内存最终收敛为 {ZAF2, 0x5FF, 0x6F1}。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能（单核 unicorn）。
- 修复建议：维持现状并保留文档说明。如需收紧，可增加一个「正在初始化」的中间标记，冷路径先写中间标记再写掩码。
- 修复后需要增加的测试：如改了跳板，增加「已有配置」分支不提前写标记的仿真场景。
- 验证状态：已验证（逻辑分析），未做多核仿真
- 结论置信度：中

### AUDIT-A-07

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P4
- 所属模块：z8aio/identity
- 受影响文件：src/z8aio/identity.py
- 受影响提交：a19f7d7（引入），1cbb728（后续修改）
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x44E8CB6F
- 问题描述：原厂有第三处版本串 "Ver.03.11.b0\0"（VA 0x44E8CB6F），r32 底座和合成 MAIN 都没有更新它。identity.py 的说明只记了两处身份串和尾部横幅。
- 独立核验过程：对三份镜像做字符串扫描（e17）：AIO 里 "03.11" 出现 1 处，"05.01" 出现 3 处。
- 实际代码或机器指令证据：AIO 文件偏移 0x4D1CB6F 起 `56 65 72 2e 30 33 2e 31 31 2e 62 30 00`。
- 根本原因：identity 的位点清单沿用了 fenestra 的三处，没有做全镜像的旧版本串扫描。
- 触发条件：该字符串被某个界面显示。本组没有追它的引用。
- 实际影响：如果被显示，会显示 03.11.b0，与 05.01.p1 不一致。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：查该串的引用；如果会显示，纳入 stamp_identity；如果不显示，在 identity.py 的说明里写明。
- 修复后需要增加的测试：增加「镜像内不出现未被说明的旧版本串」的扫描测试。
- 验证状态：部分验证（存在性已验证，是否显示未验证）
- 结论置信度：中

### AUDIT-A-08

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P4
- 所属模块：上游文档（refs/z8-single-point-subject-detection），本仓 spaf_defaults 的说明已正确
- 受影响文件：refs/z8-single-point-subject-detection/docs/01-mechanism.md 第 3 节
- 受影响提交：子模块 f1f6ac97
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0xA03D49D04、0x4400D3C8、0x44DB7F38
- 问题描述：上游文档把掩码所在的块说成「0x12 组、0xA03D5BFFC 起的设置块里条目之间的对齐空隙，默认填充不会碰」，并把 4 条 carrier 补丁说成无害遗留。实测掩码在 DS 组 0x0A 条目 0（条目表第 491 条）的银行 1 存储里，不是空隙；carrier 补丁劫持了两条真实原厂设置（本项目 extbank.py 已处理）。
- 独立核验过程：读条目表、银行数组、序列化表；读上游文档原文；读 extbank.py 的说明。
- 实际代码或机器指令证据：条目 0x4400D3C8 = {0xA, 0x20, 0xA03D49CE4, 0x4402EA14}；银行数组 0x44DB7F38；序列化记录 0x44DC3160。
- 根本原因：上游对 DS 存储结构的理解有误。
- 触发条件：无（文档问题）。
- 实际影响：不影响固件。会误导后续维护者对「原厂会不会写这块存储」的判断，与 AUDIT-A-02 直接相关。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：保持本仓文档里的已更正描述；上游问题在跨模块依赖里登记，不要求改上游。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-A-09

来源：audit-hooks-partA1.md（第 1 轮）

- 严重程度：P4
- 所属模块：z8aio/chain、z8aio/nraw
- 受影响文件：rules/reconciliation.json（如需标注）、build/aio/report.json
- 受影响提交：1770bc9、50dd1db
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40A3206C 到 0x40A320B7、0x40F41254 到 0x40F41290、0x40951510 到 0x40951537
- 问题描述：合成 MAIN 里残留三处死代码：spaf 落空块里的原厂函数体拷贝、spaf 为链头写的处理器、r32 底座的 N-RAW 单项处理器。全镜像分支扫描都没有找到引用。
- 独立核验过程：numpy 全镜像扫描 b 和 bl 的目标（e12、e18）。
- 实际代码或机器指令证据：分支到 0x40F41254、0x40A3206C、0x40951510 的位置列表为空；指向 0x40A32040 的只有 0x44F6D10C，指向 0x40A35000 的只有 0x40A32068。
- 根本原因：链合成和等价点跳板都改为「在原位加跳转」，没有删除被替代的代码。
- 触发条件：无。
- 实际影响：没有功能影响，占用约 200 字节；反汇编阅读时容易把它们当成活代码。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：不改字节。可在 reconciliation.json 或 report.json 里标注为死代码。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证
- 结论置信度：高

问题数量：P0 0 条，P1 0 条，P2 0 条，P3 3 条（A-01、A-02、A-03），P4 6 条（A-04 到 A-09）。

### AUDIT-A-12

来源：audit-hooks-partA2.md（第 1 轮）

- 严重程度：P4
- 所属模块：spaf 叠加层（条件改写）
- 受影响文件：refs/z8-single-point-subject-detection/data/patches-lite.json（cond_branch_40f2cb70）
- 受影响提交：上游 f1f6ac97；本仓 bb910332
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40F2CB6C、0x40F2CB70、0x40F2CB74、0x40F2CBD0、0x40F2CBE0
- 问题描述：补丁把 cmp w27, #2 之后的 b.hi 改成无条件分支，受影响的是 w27 等于 0、1、2 三个值，不只是单点模式 1。上游补丁说明与本仓文档都只写「条件分支改成无条件分支」，没有写影响范围。模式 2 的改变与门控对模式 2 的放行配套；模式 0 的改变没有配套说明。
- 独立核验过程：反汇编 0x40F2CB58 到 0x40F2CBF0（e18 上下文）；对照原厂两条路径上 w10、w11 的取值。
- 实际代码或机器指令证据：原厂 0x40F2CB6C cmp w27, #2；0x40F2CB70 b.hi 0x40F2CBD0；0x40F2CB74 and w11, w3, #4；0x40F2CB78 b 0x40F2CBE0。合成镜像 0x40F2CB70 是 b 0x40F2CBD0。0x40F2CBD0 起三条指令把 w3 的位 4、位 2、位 1 都并进 w10。
- 根本原因：补丁为了只放行模式 1 选了无条件分支，没有写成「b.hi 或 w27 等于 1」。
- 触发条件：w27 等于 0 或 2 时进入这段代码。
- 实际影响：模式 2 是有意的；模式 0 在门控处恒得 0，预计没有可见影响，未证明。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：在 docs/analysis 的补丁清单里写明这条影响模式 0、1、2。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证（指令与取值）；模式 0 的可见效果未验证
- 结论置信度：中

### AUDIT-A-13

来源：audit-hooks-partA2.md（第 1 轮）。主审计组裁决：这是审计工具自身的缺陷，不是项目问题。不计入项目问题统计，保留编号以便追溯。工具已修正，见 audit-verification.md 第 15、16 节。

- 严重程度：P4
- 所属模块：审计工具（build/audit-exp-main/xref.py）
- 受影响文件：build/audit-exp-main/xref.py
- 受影响提交：无（未被跟踪的审计工具）
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：主审计组提供的交叉引用工具 xref.py 判定 b 与 bl 的掩码写成 ((w >> 26) & 0x3F) == 0b00101。bl 的 bits[31:26] 是 100101，与 0x3F 相与后等于 0b100101，永远不等于 0b00101，所以这个工具找不到任何 bl。用它查函数入口的调用者，只能看到尾调的 b，看不到 bl。
- 独立核验过程：对 0x40F3911C 与 0x41012C84 两个目标分别用 xref.py 与本组的 a2xref.py 扫描合成镜像，比较结果。
- 实际代码或机器指令证据：xref.py 对 0x41012C84 报 16 处，a2xref.py 报 1862 处 bl；xref.py 对 0x40F3911C 只报 0x40ED3B90 的 b，a2xref.py 另报 0x40ED3C4C 与 0x40F43420 两处 bl。
- 根本原因：掩码把 bit31 也纳入比较。
- 触发条件：任何用 xref.py 判断「没有调用者」的场合。
- 实际影响：不影响固件。影响的是其它审计组如果用这个工具得出「某函数没有调用者」或「某入口只被尾调」的结论，那些结论不可靠。本组没有核对其它报告里哪些结论依赖它。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：把掩码改成 ((w >> 26) & 0x3F) in (0b000101, 0b100101)，或者 (w >> 26) in (0x05, 0x25)。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-A-14

来源：audit-hooks-partA2.md（第 1 轮）

- 严重程度：P4
- 所属模块：上游文档与本仓对 skipped 条目 0x4327C6B8 的命名
- 受影响文件：refs/z8-single-point-subject-detection/data/af0447-spans-lite.json（span[28] 的 purpose）；build/audit-compose/skipped.tsv 的 tag
- 受影响提交：上游 f1f6ac97
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：0x43279498、0x4327C6B8、0x4320E10C、0x40AEB1E4
- 问题描述：skipped 里 0x4327C6B8 一条的说明是「Language35 offset directory shares byte-identical canonical array」。本组核对：0x4327C6B8 是语言指针表（0x4327C5A0 起 36 项）的第 35 项；它指向的 0x43279498 处的数据按字符串目录规则解码不出文本，内容形如 {id, 处理函数指针, 0, 1} 的记录，与自定义菜单事件记录区的数据同构。把它叫「目录」不准确。处置（跳过 spaf 的改写，保留底座改指 0x40AEB1E4）是正确的。
- 独立核验过程：按 NFP 源码的语言指针表解码（e23）；比较 0x43279498、0x4320E10C、0x40AEB1E4 三处的 5564 字节；对照 0x43ACDAF0 起事件记录区的记录格式（e16、e17）。
- 实际代码或机器指令证据：stock 0x43279498 起：{0x27E, 0x403B1BAC, 0, 1, 0x27F, 0x403B1BB0, 0x403B1C7C, 0x68C, …}；stock 0x4320E10C 起 5564 字节与之相同；aio 0x40AEB1E4 起 5564 字节与之相同。
- 根本原因：上游按指针表的位置起名，没有按内容判断。
- 触发条件：无。
- 实际影响：没有功能影响。读 skipped 清单的人会误以为这里涉及语言资源。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：在本仓的对账条目或 harvest 的说明里把这条改写成「语言指针表第 35 项所指数据的改写，底座已另存副本」。
- 修复后需要增加的测试：不适用。
- 验证状态：已验证
- 结论置信度：中（内容的真实用途没有逆向）

### AUDIT-A-15

来源：audit-hooks-partA2.md（第 1 轮）

- 严重程度：P4
- 所属模块：文档（实况照片与快门音）
- 受影响文件：README.md 第 53 行、docs/release-user-guide.md 第 150 行
- 受影响提交：本仓 bb910332
- 涉及固件版本及 Build ID：05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x44F6C330、0x40A37000（liveguard）
- 问题描述：用户文档写「Live Photo 录制期间不播放自定义 WAV 快门音」，没有说明这期间播放的是什么。按 src/z8aio/liveguard.py 的说明，这期间由底座接管，听到的是原厂音色，用户关了 Live 快门音则无声。用户选了自定义 WAV 之后拍实况照片，会听到与设置不符的原厂快门音，文档没有预先说明。
- 独立核验过程：读 liveguard.py 模块说明与 docs/plan-device-stages.md 的 D3 阶段，对照 README 与用户指南的句子。听音没有验证。
- 实际代码或机器指令证据：liveguard.py 模块说明「Live 开启期间由 fenestra 接管，听到的是原厂音色（用户关了 Live 快门音则无声）」；README.md「Live Photo 录制期间不播放自定义 WAV 快门音，关闭 Live Photo 后恢复」。
- 根本原因：用户文档压缩了设计文档的表述。
- 触发条件：用户阅读文档并预期实况照片时没有快门音。
- 实际影响：预期不符，没有功能错误。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：两处改成「Live Photo 录制期间快门音由底座接管，播放原厂音色（关闭 Live 快门音时无声），不播放自定义 WAV」。
- 修复后需要增加的测试：不适用。
- 验证状态：部分验证（文档与源码说明已核；真机声音未验证）
- 结论置信度：中

问题数量：P0 0 条，P1 0 条，P2 0 条，P3 2 条（A-10、A-11），P4 4 条（A-12 到 A-15）。

### AUDIT-B-03

来源：audit-conflicts.md（第 1 轮）

- 严重程度：P4
- 所属模块：src/z8aio/compose.py、src/z8aio/identity.py
- 受影响文件：src/z8aio/compose.py
- 受影响提交：14cccfb（feat: full compose pipeline, variable-length envelope, freeze hashes）、50dd1db（尾部横幅终写）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x401FE060（Build ID）、0x44F70708（尾横幅）
- 问题描述：compose() 没有"身份必须最后写"的构建期不变式。变异实验 V3 把步骤 6 移到步骤 5 之前，构建成功，产出的镜像 Build ID 是 0xC9D831FD（对最终镜像复算应得别的值），末尾 13 字节仍是 card-wav 的 Ver.04.23.w0，而 compose 内部的全部断言都通过。当前代码的顺序是对的，所以现有产物没有这个问题；缺口在于顺序一旦被改动，合成器自己发现不了。
- 独立核验过程：复制 src/z8aio 到 build/audit-exp-b/src-mut-v3_identity_before_growth，改步骤顺序后运行 compose()（实验 19）。
- 实际代码或机器指令证据：实验 19 输出 v3_identity_before_growth 的 sha 为 08c0bd0853e96f1cc5eda611f90ce3c74d89c1c0a5a1b9f222b7b4137f0392ad，build_id 为 0xc9d831fd，ok 为 true。compose.py 在 stamp_identity 之后只有 copy end、audit_applied、extbank、cwburst、RAM 别名四类检查，没有 compute_build_id(image) 与已写入值的比较，也没有尾横幅与版本字符串的比较。
- 根本原因：Build ID 的正确性依赖"最后写"这一顺序约定，没有在末尾用公式反算校验。
- 触发条件：有人调整 compose() 的步骤顺序，或在身份终写之后新增写入步骤。
- 实际影响：当前无。触发后会产出版本与校验都不自洽的镜像，只有 slow 测试 test_compose_identity_and_chain_sites 和 release.verify 能发现。
- 是否可能影响刷机或设备安全：触发后 release.verify 会拒绝发布，刷到设备上的后果未验证。
- 目前测试是否能够发现：能，tests/test_compose.py::test_compose_identity_and_chain_sites 断言 bid == compute_build_id(main) 与 main[-13:] == Ver.05.01.p1；src/z8aio/release.py 第 410 行到第 426 行的校验也能发现。合成器自身不能。
- 修复建议：在 compose() 的步骤 6b 增加两条断言：compute_build_id(image) 等于 0x9E060 处已写入的值；image[-13:] 等于 _tail_banner(version)。
- 修复后需要增加的测试：把变异 V3 作为回归用例，断言 compose() 抛错。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-B-04

来源：audit-conflicts.md（第 1 轮）

- 严重程度：P4
- 所属模块：rules/reconciliation.json、tests/test_compose.py
- 受影响文件：rules/reconciliation.json、tests/test_compose.py、src/z8aio/rules.py
- 受影响提交：33c8252（idempotent 分桶）、afe6c23（test_compose 加入 cwburst 位点但未加入冲突集）、6b58867（注释"总登记数 161"）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x410129FD、0x4164AA91、0x44F64955
- 问题描述：四处记录与实际不符，都不影响字节。(a) 三条 R4 身份条目的 action 写"上游全部跳过"，但 card-wav 的 3 个身份字节（0x410129FD、0x4164AA91、0x44F64955）是对账器判为 idempotent 并执行了写入，不是跳过；compose.py 的注释说明了这是有意保留的分支，对账表没有同步。(b) identity_whitelist 里的 0x410129D0 区间没有任何写者。(c) tests/test_compose.py 的 test_compose_audit_single_writer_and_coverage 在白名单里列了 cwburst 的 4 个位点，但覆盖检查的 sets 字典没有 z8aio/cwburst，cardwav 与 cwburst 的 4 个交集在该测试里不被检查（合成器自身的 audit_applied 检查了）。(d) test_idempotent_bucket_contents 的注释写"总登记数 161（spaf 100 + card-wav 39 + 自有 15 + pcnnp 5 + qdata 2）"，断言值是 169，自有层实际是 23 条。
- 独立核验过程：读对账表与 compose.py 的 decide；按合成器口径重算白名单（实验 10）；阅读测试代码；运行 pytest tests/test_rules.py tests/test_compose.py -m "not slow"（33 通过）。
- 实际代码或机器指令证据：reconciliation.json 的 range:0x410129FC-0x41012A08 条目 action 为"上游全部跳过"；build/audit-compose/idempotent.tsv 有 cardwav 的 0xeb29fd、0x14eaa91、0x4e04955 三行；tests/test_compose.py 第 165 行到第 176 行的 sets 没有 z8aio/cwburst 键；同文件 test_idempotent_bucket_contents 的注释与 assert total == 169。
- 根本原因：对账表与注释没有随分桶逻辑和 cwburst 的加入同步更新。
- 触发条件：无功能触发条件。
- 实际影响：文档准确性；测试覆盖比合成器自检略窄。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：改对账表三条 action 为"上游跳过，card-wav 与底座同值的 3 个字节按幂等写入，最终由 identity 覆盖"；删除或说明 0x410129D0 的白名单项；测试的 sets 加入 z8aio/cwburst；改注释为 169 与自有 23 条。
- 修复后需要增加的测试：无新测试，修正现有测试的覆盖集。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-C-08

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-C-12

来源：audit-upstream.md（第 1 轮）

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

来源：audit-upstream.md（第 1 轮）。主审计组裁决：A2 组已证明：底座在 0x40F3E78C 的钩子（2 到 1、3 到 0 的归一化）由 z8aio/nraw 在 spaf 压缩后的等价点 0x40F3D814 完整恢复，块内没有第二个被覆盖位点。不构成缺陷，降为文档补充建议：在 conflicts-r32.md 写明这一对应关系。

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

### AUDIT-C-15

来源：audit-upstream.md（第 1 轮）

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

### AUDIT-D-07

来源：audit-models.md（第 1 轮）

- 严重程度：P4
- 所属模块：模型文件格式（上游）
- 受影响文件：refs/expeed7-models/optimized_models/ipu/PCNNP744_V2.BIN、PCNNP744_V3.BIN、PCNNP744_V3_CAL.BIN、PCNNP744_V4.BIN
- 受影响提交：505be07（2026-12-14，子模块换到 ba7270a6）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无（Z8M1 头不写入固件）
- 问题描述：Z8M1 头 +0x20 字段在 700、740、750、754 的文件里是资源 ID，在 4 个鸟类文件里是版本号 2、3、3、4。
- 独立核验过程：01b_z8m1.d.py 逐字段解码 9 个文件的头。
- 实际代码或机器指令证据：z8m1-header.d.log。例如 PCNNP744_V4.BIN 的 f20 是 0x4，PCNNP700.BIN 的 f20 是 0x2bc。
- 根本原因：上游打包工具对不同模型用了不同字段含义。
- 触发条件：只有当本项目开始解析 +0x20 来识别模型时才有影响。现在不解析。
- 实际影响：无。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在 pcnnp.py 的注释里写明 Z8M1 头只有 +0x10 与两个 CRC 可靠，不要依赖 +0x20。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-08

来源：audit-models.md（第 1 轮）。主审计组裁决：E 组复核属实并并入 AUDIT-E-01。

- 严重程度：P4
- 所属模块：src/z8aio/release.py（run_verify）
- 受影响文件：src/z8aio/release.py
- 受影响提交：3d6dd44（2026-12-14）
- 涉及固件版本及 Build ID：无（当前 1920 个升级包哈希互不相同）
- 涉及固件地址：无
- 问题描述：run_verify 第 1437 行用字典推导按 output_sha256 反查组合，两个组合的升级包哈希相同时后者覆盖前者，没有检查唯一性。
- 独立核验过程：读代码。05_enum.d.py 统计 1920 个升级包哈希的唯一性。
- 实际代码或机器指令证据：1920 个 output_sha256 互不相同。
- 根本原因：反查表建立时没有断言。
- 触发条件：组合表里出现重复的升级包哈希。
- 实际影响：当前无。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：tests/test_models.py 的 1920 组合测试会检查唯一性。
- 修复建议：load_combinations 里断言 output_sha256 互不相同。
- 修复后需要增加的测试：构造两条相同 output_sha256 的组合表，断言加载失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-D-09

来源：audit-models.md（第 1 轮）

- 严重程度：P4
- 所属模块：模型层文档
- 受影响文件：src/z8aio/qdata.py、BASELINE.md
- 受影响提交：6b58867（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：qdata.py 的模块说明与 BASELINE.md 第 74 行写了两个 QData 偏移，没有写它们怎么得到。仓库里没有任何文档记录 0x1CAF7E0 与 0x1BB0E30 的依据。
- 独立核验过程：全仓搜索这两个偏移与长度。本组从原厂装载函数 0x40C91F3C 的 movz 与 movk 指令找到同样的地址与长度（第 4 节）。
- 实际代码或机器指令证据：disasm.d.loader.txt 里 0x40C92058 到 0x40C92144。
- 根本原因：实现时只有测试断言，没有留下定位依据。
- 触发条件：维护者以后核对或更换 QData 模型。
- 实际影响：审计与维护时需要重新逆向。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在 BASELINE.md 或 docs/analysis/ 下写一节 QData 定位依据，引用 0x40C91F3C 的两条 memcpy 与载荷自描述头。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-02

来源：audit-build.md（第 1 轮）

- 严重程度：P4
- 所属模块：release（`run_build` 的模型选择校验），models
- 受影响文件：`src/z8aio/release.py` 第 1170 行，`src/z8aio/models.py` 第 29 行到第 33 行
- 受影响提交：`82b626b3`，`6b58867f`
- 涉及固件版本及 Build ID：不涉及固件
- 涉及固件地址：无
- 问题描述：`normalize_selection` 用 `variant not in CATEGORIES[key].variants` 判断变体，变体值是列表或字典这类不可哈希的对象时抛 `TypeError`。`run_build` 只捕获 `ValueError`。
- 独立核验过程：组 g 的 `g_value_list`，见 `exp-e.fg-models-selection.log`。
- 实际代码或机器指令证据：`TypeError: unhashable type: 'list'`，位置 `models.py:31`，退出码 1，没有报告。
- 根本原因：没有检查值的类型，异常类型也没有列全。
- 触发条件：`model_selection` 的值不是字符串。命令行不传选择，GUI 的选择值来自固定目录，当前没有入口能产生这种输入。
- 实际影响：接口缺少防护。出现时 GUI 显示「生成过程中出错」对话框，没有报告。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：本组没有逐个核对 `test_run_build_rejects_bad_model_selection_and_tampered_model_before_write` 的参数，未确认。
- 修复建议：`normalize_selection` 先检查 `isinstance(variant, str)`，不是就抛 `ValueError`。
- 修复后需要增加的测试：变体值是列表、字典、整数三种情况，都应返回 1 并写出报告。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-10

来源：audit-build.md（第 1 轮）

- 严重程度：P4
- 所属模块：release（原子写）
- 受影响文件：`src/z8aio/release.py` 的 `_atomic_write_bytes`，第 911 行起
- 受影响提交：`18f2a5a8`（基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：进程在写临时文件时被硬杀，临时文件 `.Z_8_AIO_0501p1.bin.<随机串>.tmp` 留在输出目录里。下一次运行不清理它。
- 独立核验过程：组 i 的 `i_kill_during_write`、`i_kill_during_write_existing_other`。
- 实际代码或机器指令证据：硬杀后目录里有 `.Z_8_AIO_0501p1.bin.bhl8n3nc.tmp`，大小 99099685 字节。随后正常运行返回 0，这个文件仍在。
- 根本原因：清理只在 `finally` 里做，进程被杀时 `finally` 不执行，启动时没有扫描残留文件。
- 触发条件：写入过程中断电、任务管理器结束进程、系统崩溃。
- 实际影响：输出目录里多一个 99 MB 的文件。Windows 资源管理器默认显示点开头的文件。用户把整个 out 目录复制到存储卡时会多占空间。文件扩展名是 `.tmp`，相机不会把它当固件。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：`run_build` 开始时删除输出目录里匹配 `.<输出文件名>.*.tmp` 的文件。
- 修复后需要增加的测试：预先放一个残留临时文件，构建成功后它应被删除。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-11

来源：audit-build.md（第 1 轮）

- 严重程度：P4
- 所属模块：release（原子写）
- 受影响文件：`src/z8aio/release.py` 的 `_atomic_write_bytes`
- 受影响提交：`18f2a5a8`（基准之前）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：升级包和报告的权限是 `0600`。`NamedTemporaryFile` 以这个权限创建文件，`os.replace` 保留了它。
- 独立核验过程：基线构建后用 `stat` 查看，全部实验的目录清单都记录了权限。
- 实际代码或机器指令证据：`600 out/Z_8_AIO_0501p1.bin`，`600 out/verification.json`。
- 根本原因：没有按 umask 设置权限。
- 触发条件：在 Linux 或 WSL 上运行。
- 实际影响：其它用户读不到这两个文件。Windows 不使用这种权限位。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：替换前对临时文件执行 `os.chmod(tmp, 0o666 & ~umask)`。
- 修复后需要增加的测试：在 Linux 上检查输出文件的权限不低于 umask 允许的值。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-E-12

来源：audit-build.md（第 1 轮）

- 严重程度：P4
- 所属模块：release（进度回调）
- 受影响文件：`src/z8aio/release.py` 第 1298 行、第 1327 行，以及复用路径里的 `_emit_step(6, "repack")`
- 受影响提交：`82b626b3`
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：第 7 步的进度事件在盘上复核和报告写入之前发出。这两步失败时，界面进度已经显示 7/7。复用路径的第 6 步发出的键是 `repack`，但那条路径没有重封。
- 独立核验过程：读 `run_build` 的事件顺序。组 i 的 `i_ondisk_mismatch_after_replace`。
- 实际代码或机器指令证据：`_emit_step(7, "verify")` 之后才是 `_observed(out_path)` 和 `write_report`。
- 根本原因：进度事件按阶段文字的位置发出，没有覆盖最后两项检查。
- 触发条件：盘上复核失败或报告写入失败。
- 实际影响：界面先到 100% 再报错。命令行的 `[7/7] readback verification: PASS` 之后可能接着 `output NOT written or removed`。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：把第 7 步移到盘上复核之后。复用路径发出新的键，例如 `reuse`，GUI 的 `STEP_LABELS` 加对应标签。
- 修复后需要增加的测试：`on_step` 收到的最后一个事件在 `output.ondisk` 之后。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-06

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：快门声工具的 WAV 读取
- 受影响文件：src/z8aio_gui/shutter_audio.py
- 受影响提交：376f12d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：Python 的 WAV 解析器对「RIFF 块之后还有字节」「data 大小字段写 0 或 0xFFFFFFFF」的文件一律报「WAV 文件不完整」，不回落到 ffmpeg。前者是文件尾部多了内容，说它「不完整」不准确；后者是一些流式录音和下载工具留下的形态，ffmpeg 能正常读。
- 独立核验过程：f10b 的 `w_trailing_junk.wav`、`w_datasize_zero.wav`、`w_datasize_ffffffff.wav`。
- 实际代码或机器指令证据：shutter_audio.py 第 426 行，条件是 `payload_start + chunk_size > file_size`。三个文件在 host 和 slim 下都是「WAV 文件不完整」。
- 根本原因：解析器按严格 RIFF 规则拒绝，没有为可恢复的情况设计回落。
- 触发条件：用户拖入这类 WAV。
- 实际影响：文件打不开，提示文字误导。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：遇到这两种情况时交给 ffmpeg；或者把文字改成「WAV 文件头部声明的大小与文件不符」。
- 修复后需要增加的测试：带尾部字节的 WAV 能加载；data 大小为 0 的 WAV 能加载。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-07

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：快门声工具的导出
- 受影响文件：src/z8aio_gui/shutter_audio.py、src/z8aio_gui/shutter_sound.py
- 受影响提交：376f12d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：选区全静音，或者输入只有 1 到 2 帧时，导出的 WAV 内容全零，界面照样显示「导出完成」。1 帧的输入导出只有 4 字节 PCM 的文件，时间框显示 0.000 到 0.000 秒，「总时长 0.000 秒」。
- 独立核验过程：f12 的 `exports.silence`、`silent_default_selection`、`one_frame_input`；f10b 的 `w_1frames`、`w_2frames`。
- 实际代码或机器指令证据：`render-math.f.json`：1 帧和 2 帧时 `fade_frames = 1`，增益只有一项 0，整段变零；`peak ≤ 1e-7` 时增益为 1。f12：三种情况的提示都是「导出完成」，文件全部 `all_zero: true`。
- 根本原因：没有对输出做「是否有声音」的检查。
- 触发条件：静音选区或极短输入。
- 实际影响：用户把一个没有声音的文件拷到卡上。相机端解析接受这种文件，实际播放行为本组无法验证。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：导出的最大采样为 0 时提示「选区没有声音，仍然导出？」；选区不到一定长度时提示。
- 修复后需要增加的测试：全零输出触发提示。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-08

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：生成流程的进度与失败提示
- 受影响文件：src/z8aio_gui/controller.py
- 受影响提交：5bc4ec3（2026-12-12）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：创建 FENESTRA 目录失败时，进度条是 100%，步骤文字是「创建 FENESTRA 目录」，卡片是红色失败文字，里面带 out 目录的完整路径。三种状态互相矛盾。
- 独立核验过程：f20 的 `progress_full_but_failed`，一次是真实失败（构建途中在 out 里放一个名为 FENESTRA 的文件），一次是替换 `write_fenestra` 让它抛 `OSError`。
- 实际代码或机器指令证据：controller.py 第 448 行先 `_record_step("fenestra")` 再调用 `write_fenestra`。两次实验进度都是 1.0，卡片文字分别是「创建 FENESTRA 目录失败：目标已存在：<路径>」和「创建 FENESTRA 目录失败：[Errno 13] Permission denied」。升级包和报告都被清理，out 目录在后一种情况被删除。
- 根本原因：步骤在动作之前计数。
- 触发条件：out 不可写，或者 out 里被别的进程放入了同名文件。
- 实际影响：界面看起来像已完成又像失败，需要读卡片文字才知道结果。
- 是否可能影响刷机或设备安全：否。失败时不留下升级包。
- 目前测试是否能够发现：不能。
- 修复建议：目录创建成功后再记这一步；失败文字去掉路径，或者只保留「目标已存在」。
- 修复后需要增加的测试：`write_fenestra` 失败时进度小于 1。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-09

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：启动失败处理、资源加载
- 受影响文件：src/z8aio_gui/__main__.py、src/z8aio_gui/resources.py
- 受影响提交：8e63d89（2026-12-11）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：启动阶段的异常弹窗直接显示完整的 Python traceback。`model-info.json` 内容损坏时 `load_resources` 不检查，`App()` 构造时抛 `JSONDecodeError`，程序无法启动，用户看到的是堆栈。
- 独立核验过程：f20 的 `startup_failure` 和 `bad_data_dir.model_info_garbage`。
- 实际代码或机器指令证据：`__main__.py` 第 26 行 `text = "启动失败:\n" + "".join(traceback.format_exception(exc))`。实验弹窗文字以「启动失败:」开头，后面是 `Traceback (most recent call last):` 和源码行。`model_info_garbage`：`start_exception` 是 `JSONDecodeError: Expecting property name enclosed in double quotes`。
- 根本原因：没有把启动异常翻译成用户能懂的文字，也没有把 traceback 只写进日志。
- 触发条件：数据目录里的 `model-info.json` 被改坏，或者任何启动异常。
- 实际影响：用户看到堆栈，不知道该怎么办。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：弹窗只显示一句说明和「请重新下载完整程序」，堆栈写到日志文件；`load_resources` 顺便校验 `model-info.json` 能否解析。
- 修复后需要增加的测试：`model-info.json` 损坏时得到「程序数据缺失」而不是堆栈。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-10

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：资源与配套工具的运行时校验
- 受影响文件：src/z8aio_gui/companion_tools.py、src/z8aio_gui/resources.py、src/z8aio_gui/__main__.py
- 受影响提交：1947cfc（2026-12-14，`strict_hashes` 只在自检里生效）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：正常运行时不核对配套工具、字体、许可文本的固定哈希，只检查文件存在。固定哈希只在构建数据目录时和编译模式的 `--verify-bundle` 里核对。
- 独立核验过程：f20 的 `companion.sync_tampered_source_accepted`；f20_bad 的 `font_truncated`、`license_empty`、`tool_html_truncated`。
- 实际代码或机器指令证据：`sync_tool_file` 第 296 到 309 行只算源文件哈希并与缓存比较；`__main__.py` 第 207 行 `strict_hashes=("__compiled__" in globals())`。实验：17 字节的源文件被同步到缓存；字体截断、许可为空、HTML 截断时程序都正常启动。
- 根本原因：固定哈希没有接进正常启动路径。
- 触发条件：数据目录里的这些文件被改动（源码模式或 standalone 模式）。
- 实际影响：损坏的网页或空许可文本会被打开。这些文件不影响生成的固件。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：`test_companion_tools_catalog_and_sources_match_expected_hashes` 只核对仓库源文件。
- 修复建议：`load_resources` 对字体、工具、许可文本核对固定哈希，缺失或不符时走「程序数据缺失」。
- 修复后需要增加的测试：篡改工具文件后启动要报「程序数据缺失」。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-11

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：快门声工具的导出文件名
- 受影响文件：src/z8aio_gui/shutter_audio.py、src/z8aio_gui/shutter_sound.py
- 受影响提交：376f12d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：导出时同名文件直接覆盖，没有确认。中文文件名的默认导出名会丢掉全部中文，不同的中文源文件常常得到同一个默认名 `shutter_sound.wav`，第二次导出会静默覆盖第一次。
- 独立核验过程：f12 的 `same_name_again`，f13 的 `suggest_filename`。
- 实际代码或机器指令证据：`export_clip` 第 1044 行 `os.replace(temp_path, target)`；f12 `any_confirmation: false`。f13：`快门.mp3`、`日本語 テスト.wav`、`é.wav` 的默认名都是 `shutter_sound.wav`。
- 根本原因：文件名建议只保留 ASCII；导出没有检查目标是否存在。
- 触发条件：连续导出两个中文文件名的音频，没有改文件名。
- 实际影响：上一次导出的文件丢失，可以重新导出。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：`test_export_clip_writes_valid_file_atomically_and_overwrites` 固定了覆盖行为。
- 修复建议：目标已存在时弹确认；默认名加序号或保留原文件名的 ASCII 转写。
- 修复后需要增加的测试：同名导出触发确认。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-12

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：配套工具页
- 受影响文件：src/z8aio_gui/companion_tools.py
- 受影响提交：33d1c21（2026-12-15）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：「色彩图鉴」的在线地址写死为 `https://legend-authentication-phoenix-assess.trycloudflare.com`。`trycloudflare.com` 是 Cloudflare 的临时隧道域名，隧道重启后域名会变。
- 独立核验过程：2026-12-16 05:07 用 curl 访问，HTTP 200，标题「Chroma Atlas · Fenestra 色彩图鉴」，页面描述与卡片文字一致（905 款 LUT）。
- 实际代码或机器指令证据：companion_tools.py 第 118 行。
- 根本原因：用了临时域名做长期链接。
- 触发条件：上游隧道重启。
- 实际影响：在线工具打不开。界面在打不开时会显示网址，用户也无法自行找到新地址。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：改用固定域名，或者链接到上游仓库页面。
- 修复后需要增加的测试：无。
- 验证状态：已验证（审计时可访问）
- 结论置信度：中（域名何时失效无法验证）

### AUDIT-F-13

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：配套工具页
- 受影响文件：src/z8aio_gui/companion_tools.py（内嵌的上游压缩包）
- 受影响提交：9b0f31f
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：后期 F LUT 压缩包里的 `README.md` 有四个链接指向 `../docs/…`，压缩包里没有这些文件。
- 独立核验过程：解压后逐个检查相对链接。
- 实际代码或机器指令证据：`../docs/log-colour-report.en.md`、`../docs/log-colour-report.md`、`../docs/log-colour.md`、`../docs/log-colour.md#english` 都不存在。
- 根本原因：上游打包时直接带了仓库里的 README。
- 触发条件：用户点击这些链接。
- 实际影响：点击无效。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：向上游反馈；卡片说明里给出仓库地址。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-14

来源：audit-gui.md（第 1 轮）

- 严重程度：P4
- 所属模块：输出目录
- 受影响文件：src/z8aio_gui/app.py、src/z8aio_gui/controller.py
- 受影响提交：b3666dc
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：进程在写盘途中被强制结束时，out 里会留下一个 `.Z_8_AIO_0501p1.bin.<随机名>.tmp`，或者一个没有 verification.json 和 FENESTRA 目录的升级包。启动时不清理。
- 独立核验过程：f23 的 `kill_during_write`。
- 实际代码或机器指令证据：3.95 秒杀时留下 99,099,685 字节的 `.tmp`；4.05 秒杀时留下 `Z_8_AIO_0501p1.bin`。
- 根本原因：写盘不是在一个可以整体丢弃的位置完成。
- 触发条件：生成最后 0.2 秒内断电、被杀。
- 实际影响：out 里有一个没有报告的文件。下一次生成时界面会报文件数并要求确认删除。
- 是否可能影响刷机或设备安全：用户若直接拷走这个没有报告的升级包，它可能是完整的（4.05 秒时数据已写完，只差报告），也可能不完整；界面上没有任何成功提示。
- 目前测试是否能够发现：不能。
- 修复建议：启动时清理 out 里的 `.tmp` 文件，并提示有一个未完成的生成。
- 修复后需要增加的测试：存在 `.tmp` 时启动后消失。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-F-22

来源：audit-gui.md（第 2 轮）

- 严重程度：P4
- 所属模块：模型说明卡片（`ModelInfoPopover`）的悬停显示与键盘焦点
- 受影响文件：src/z8aio_gui/widgets.py（`show_category()` 末尾的 `self.show()`、`dismiss()`、第 439 到 444 行的窗口标志）
- 受影响提交：46c2e8d（说明卡片改为只跟随鼠标）、7edb323（点击交焦点）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：只用鼠标悬停显示说明卡片时，卡片窗口被激活，键盘焦点进入卡片，落在卡片里的 `QScrollArea` 上。鼠标移开、卡片关闭后，`dismiss()` 把焦点设到问号按钮。用户原来的键盘焦点位置（例如「生成并校验」按钮或某个下拉框）丢失。设计里只有点击显示才交焦点，悬停显示得到的是同样的结果。
- 独立核验过程：`11_popover_focus.f2.py`：先把焦点放在「生成并校验」按钮上，鼠标进入问号按钮，320 毫秒后记录活动窗口和焦点控件；鼠标离开，卡片关闭后再记录。把焦点放在下拉框上重复一遍。
- 实际代码或机器指令证据：`popover-focus.f2.log`。第 1 步「第一次悬停显示：popover active True，app active False，focus QScrollArea」；第 2 步「鼠标离开后关闭：app active True，focus _ModelHelpButton (744 问号)」；第 10 到 12 步焦点从下拉框变成问号按钮。
- 根本原因：显示顶层窗口时没有设置 `Qt.WA_ShowWithoutActivating`，Qt 在显示窗口时激活它；`dismiss()` 只看卡片是不是活动窗口，不区分这次显示来自点击还是悬停。
- 触发条件：鼠标在问号按钮上停留 250 毫秒以上，同时用户在用键盘操作主窗口。
- 实际影响：键盘用户下一次按空格或回车触发的是问号按钮（卡片再次弹出）；Tab 键从问号按钮开始走。没有数据影响。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。`test_popover_esc_closes_hovered_popover_without_focus` 只断言 `qapp.focusWidget() is not popover`，实际焦点在卡片的滚动区上，断言照样通过（见 AUDIT-G-21）。
- 修复建议：悬停显示时给卡片设 `Qt.WA_ShowWithoutActivating`，点击显示时再 `activateWindow()` 和 `setFocus()`；`dismiss()` 只在卡片是活动窗口、而且这次显示来自点击时才把焦点交还问号按钮。
- 修复后需要增加的测试：悬停显示后断言 `QApplication.focusWindow()` 仍是主窗口、`focusWidget()` 不是卡片的子孙控件；卡片关闭后焦点与显示前相同。
- 验证状态：已验证（Linux offscreen）。Windows 上 `Qt.Tool` 窗口显示时是否激活没有实测。
- 结论置信度：中。

### AUDIT-F-23

来源：audit-gui.md（第 2 轮）

- 严重程度：P4
- 所属模块：模型说明卡片与问号按钮的生命周期
- 受影响文件：src/z8aio_gui/widgets.py（`_on_hover_timeout()`、`eventFilter()`）
- 受影响提交：46c2e8d
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：说明卡片显示期间，问号按钮所在的页面被切走（例如用键盘触发生成，界面进入第二步），卡片不会关闭，留在第二步页面上面。悬停定时器触发时如果问号按钮已经被隐藏，卡片照样按按钮原来的位置弹出。
- 独立核验过程：`10_popover.f2.py` 的 `anchor_hidden` 一段：卡片显示后把页面栈切到第二步，300 毫秒后看卡片；鼠标进入问号按钮后立刻切页，400 毫秒后看卡片。
- 实际代码或机器指令证据：`popover.f2.json`：`popover_stays_visible_when_page_hidden: true`，`hover_timer_shows_for_hidden_anchor: true`，`anchor_visible: false`。
- 根本原因：卡片的关闭只由鼠标离开、Esc、点击卡片外部和卡片折叠触发，没有监听问号按钮的隐藏；`_on_hover_timeout()` 不检查问号按钮是否可见。
- 触发条件：鼠标停在问号按钮上的同时用键盘触发页面切换（焦点在「生成并校验」上按空格或回车）。
- 实际影响：第二步页面上多出一张说明卡片。鼠标移开 180 毫秒后关闭，点击任意位置或按 Esc 也关闭。没有数据影响。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：在已有的应用级事件过滤器里判断 `watched is self._anchor` 且事件是 `QEvent.Hide` 时 `dismiss()`；`_on_hover_timeout()` 里问号按钮不可见时直接返回。
- 修复后需要增加的测试：卡片显示后把页面切到第二步，断言卡片不可见；悬停定时器触发之前隐藏问号按钮，断言卡片没有出现。
- 验证状态：已验证（Linux offscreen）。
- 结论置信度：高（现象存在）。

### AUDIT-F-24

来源：audit-gui.md（第 2 轮）

- 严重程度：P4
- 所属模块：模型说明卡片的「默认」标签、`load_model_info()` 的校验范围
- 受影响文件：src/z8aio_gui/widgets.py（第 573 到 575 行）、src/z8aio_gui/model_catalog.py（`load_model_info()`）
- 受影响提交：f664a6b（加「默认」标签）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：说明卡片的「默认」标签标在 `category_info["default_variant"]` 对应的版本后面，这个值取自 `model-info.json`。下拉框的默认项取自注册表（`DEFAULT_SELECTION`）。`load_model_info()` 校验类别键集合、变体键集合、分组和代码里的顺序表，不校验 JSON 的 `default_variant`。数据目录里的 JSON 被改动或者与程序版本不配时，下拉框默认选一个版本，卡片把「默认」标在另一个版本上。
- 独立核验过程：`13_order_check.f2.py` 把数据目录复制一份，把 qdata_ani 的 `default_variant` 改成 `v1`，正常启动后看下拉的当前项和卡片的标签位置。
- 实际代码或机器指令证据：`order-check.f2.json` 的 `json_wrong_default_variant`：`combo_default_items` 的 qdata_ani 仍是「动物 V2 (QDATA_ANI_V2，推荐)」，`popover_default_tag_after_first_name: false`（标签在「动物 V1」后面）。`catalog-consistency.f2.json`：正常构建的数据目录里两者一致。
- 根本原因：标签和下拉框用了两个不同的默认版本来源，其中 JSON 的那个不受校验。
- 触发条件：数据目录里的 `model-info.json` 被改动，或者数据目录与程序不是同一个版本。正常构建不会出现。
- 实际影响：只影响说明卡片上的标记，不影响选择值和生成的固件。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。没有测试改动 JSON 的 `default_variant`。
- 修复建议：标签改用 `DEFAULT_SELECTION[cat_key]`，与下拉框同一个来源；或者在 `load_model_info()` 里校验 JSON 的 `default_variant` 等于注册表。
- 修复后需要增加的测试：改动 JSON 的 `default_variant` 之后，要么 `load_model_info()` 报错，要么标签仍然标在下拉框的默认项上。
- 验证状态：已验证。
- 结论置信度：高。

### AUDIT-F-25

来源：audit-gui.md（第 2 轮）

- 严重程度：P4
- 所属模块：快门声剪辑窗口的文件名显示
- 受影响文件：src/z8aio_gui/shutter_sound.py（第 1251 行、第 1372 到 1373 行、第 1600 到 1603 行）
- 受影响提交：32d7ef3（窗口尺寸固定）、d90ee05（加悬停提示）
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：窗口宽度固定 760 像素。文件名标签没有自动换行，也没有省略号，文件名超过约 40 个汉字时文字被直接切掉，只能把鼠标停在标签上看悬停提示。第一轮窗口可以拖宽，现在不能。
- 独立核验过程：`06_window_sizes.f2.py` 载入一个 76 个汉字文件名的 WAV，量标签宽度和布局最小宽度。
- 实际代码或机器指令证据：`window-sizes.f2.json` 的 `shutter_dialog.long_name`：`minHint` 宽 1393 大于窗口宽 760，文件名标签宽 555（文字需要 1188），「总时长」标签仍在窗口内，`tooltip_equals_text: true`。
- 根本原因：固定宽度之后没有给可能超长的文字留显示办法，悬停提示是事后的补救。
- 触发条件：打开文件名很长的音频或视频。
- 实际影响：看不到完整的文件名。导出用的文件名在下面的输入框里，可以看也可以改。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能发现显示效果的问题。`test_async_load_shows_animated_spinner_and_blocks_second_import` 只断言悬停提示等于标签文字。
- 修复建议：文件名标签用 `QFontMetrics.elidedText()` 显示中间省略号，并保持悬停提示。
- 修复后需要增加的测试：长文件名时标签高度不超过一行、「总时长」标签仍在窗口内、悬停提示是完整文件名。
- 验证状态：已验证（Linux offscreen）。
- 结论置信度：高。

### AUDIT-F-26

来源：audit-gui.md（第 2 轮）

- 严重程度：P4
- 所属模块：配套工具的名称、相关测试断言
- 受影响文件：scripts/build_gui_data.py（第 10 行）、docs/release-user-guide.md（第 131 行）、tests/test_gui_app.py（第 2710、2713 行）、tests/test_gui_data.py（第 346、356 行）
- 受影响提交：440d5c8
- 涉及固件版本及 Build ID：无
- 涉及固件地址：无
- 问题描述：440d5c8 把「后期 F LUT 包」改成「视频后期 F LUT 包」，界面和三份文档改了，有三处没有跟上。用户指南第 131 行的标题改了，同一行里的「65 阶后期 LUT 压缩包」没有改。`scripts/build_gui_data.py` 的模块说明仍写「一个后期 LUT 压缩包」（用户看不到）。`BASELINE.md` 第 9 行是 2026-12-15 的记录，设计文档规定历史条目不改，这一处是有意的。另外两处测试断言是子串判断（`"后期 F LUT 包" in ...`），改名后照样通过，不再能约束名称。
- 独立核验过程：`tool-rename-grep.f2.txt`。
- 实际代码或机器指令证据：`docs/release-user-guide.md:131:   - 视频后期 F LUT 包（NikonFirmwarePatch）：NikonFirmwarePatch 发布的 65 阶后期 LUT 压缩包，…`；`scripts/build_gui_data.py:10: 一个后期 LUT 压缩包和两个界面图标；`；`tests/test_gui_app.py:2713:    assert "后期 F LUT 包" in nfp.description`。
- 根本原因：改名按字面「后期 F LUT 包」搜索替换，漏掉了「后期 LUT 压缩包」的说法；旧断言用的是子串。
- 触发条件：阅读用户指南或模块说明。
- 实际影响：文档里同一个工具两种叫法。界面上的名称是一致的。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：`test_companion_tool_titles_use_the_video_post_name` 约束界面和组件说明；没有测试约束用户指南第 131 行。
- 修复建议：用户指南第 131 行改成「65 阶视频后期 LUT 压缩包」；`build_gui_data.py` 的说明一并改；两处子串断言改成新名的完整字符串。
- 修复后需要增加的测试：文档测试断言「视频后期 F LUT 包」和「视频后期 LUT 压缩包」，并断言不出现不带「视频」的「后期 F LUT 包」。
- 验证状态：已验证。
- 结论置信度：高。

### AUDIT-G-15

来源：audit-tests.md（第 1 轮）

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

### AUDIT-G-22

来源：audit-tests.md（第 2 轮）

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

### AUDIT-H-16

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

来源：audit-docs.md（第 1 轮）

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

### AUDIT-H-24

来源：audit-docs.md（第 2 轮）

- 严重程度：P4
- 所属模块：构建记录文档
- 受影响文件：docs/analysis/gui-exe-build.md 第 4 到 6 行
- 受影响提交：912cbec（覆盖了 299e8da 的记录）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：三点。第一，912cbec 把「本次构建」那一行直接换成新的哈希 2a0f2afb…，299e8da 记录的 exe（63,135,744 字节，934691e5…）在当前文档里没有留下记录，只能在 git 历史里找到。设计 1 的 4.4 要求原来的「本次构建」改称「前一版构建」。第二，主检出还有两个 exe 没有记录：build/gui-verify 下 63,120,896 字节的一个（2026-12-15 19:29，内嵌 device_verified 为 false 的 0xF9CAEA98 清单），build/gui/prev 下 56,916,992 字节的一个（2026-12-14）。第三，本范围的记录都没有写 Nuitka 负载大小和构建时长，构建日志不在仓库里，前几版的数字无法复核。
- 独立核验过程：git show 299e8da 与 912cbec 对 gui-exe-build.md 的改动；计算两个未记录的 exe 的大小和哈希；读 build/gui-verify/selfcheck-report.txt；读 scripts/build_gui_exe.ps1 确认它不保存日志。
- 实际代码或机器指令证据：912cbec 的改动是一行减、一行加，减去的一行含 934691e5…；build/gui-verify 的 exe 是 63,120,896 字节，4cee22fd…，自检报告 device_verified: False；build_gui_exe.ps1 只把结果打印到控制台。
- 根本原因：写记录时没有按文档自己的体例保留上一条；构建脚本不保存日志。
- 触发条件：无。
- 实际影响：低。同名 exe 多次覆盖，文档是区分它们的唯一记录。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：补一条 299e8da 那次构建的记录，数字取自提交 299e8da；构建脚本把控制台输出保存到 build/gui/build.log，并记录负载大小和构建时长。
- 修复后需要增加的测试：无。
- 验证状态：已验证（934691e5… 这个 exe 本身无法核对）
- 结论置信度：高

### AUDIT-H-25

来源：audit-docs.md（第 2 轮）

- 严重程度：P4
- 所属模块：设计与计划文档
- 受影响文件：docs/superpowers/plans/2026-12-15-model-card-redesign.md；docs/superpowers/plans/2026-12-16-popover-hover-layout-and-fixed-windows.md；docs/superpowers/specs/2026-12-16-popover-hover-layout-and-fixed-windows-design.md
- 受影响提交：e3ce476、47ae8cc、7edb323、d0699a7、a1d498e（改了实现，计划没有对应条目）；440d5c8（改名）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：两份设计与实现一致，计划文档有四处没有跟上实现。第一，计划 2 Task 2 步骤 3.1 写主窗口先 setMinimumSize(0, 0) 和 setMaximumSize(16777215, 16777215) 再 setFixedSize；实现是 setMinimumSize(648, 0) 和 setMaximumSize(648, 16777215)，另外多了一个处理量不出高度的分支。第二，计划 2 Task 2 步骤 1 的测试名 test_help_window_and_license_dialog_have_fixed_sizes 在实现里叫 test_help_window_has_a_fixed_size。第三，e3ce476 把配套工具的说明文字改成「65 阶视频后期 LUT 压缩包」，又把 theme.py 的字号改成从 LABEL_FONT_PT 读取，两份计划都没有这两项。第四，两份计划的 52 个复选框全部没有勾选。另外，设计 2 的改名清单没有列 BASELINE.md，这个文件的第 9 行仍是旧名称；范围内 10 个评审后修复和记录修订的提交在计划里没有任务条目。
- 独立核验过程：逐项比对两份设计的数值规格与 src/z8aio_gui 的常量和样式；把计划里的提交信息与 git log 比对；统计复选框。
- 实际代码或机器指令证据：src/z8aio_gui/app.py 第 702 到 714 行；tests/test_gui_app.py 第 2493 行；docs/review/audit-evidence/plans-vs-impl.h2.tsv。
- 根本原因：评审后的修复直接改实现，计划文档只在 Task 1 里加了两句说明。
- 触发条件：读者按计划文档理解实现。
- 实际影响：低。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：更新计划 2 的三处文字；BASELINE.md 第 9 行改成「视频后期 F LUT 压缩包」；计划文档在任务完成时勾选复选框，或者去掉复选框。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-26

来源：audit-docs.md（第 2 轮）

- 严重程度：P4
- 所属模块：签收记录与状态表述
- 受影响文件：docs/manual-verification.md 第 199、203、362、364、367、395 行；README.md 第 59 行；docs/release-user-guide.md 第 157 行；docs/plan-device-stages.md 第 166、184 行；docs/release-assets.md 第 116 行；BASELINE.md 第 87 行
- 受影响提交：fdbd9b8（写入）、58f0894（更正了其中一部分）
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：无
- 问题描述：四点。第一，四份文档写「V5 固定 12 步按键巡检没有在这个冻结上执行」。第一轮 audit-verification.md 第 13 节记录这项巡检在 2026-12-16 04:30 执行并通过。这句话在 fdbd9b8 写入时（00:44）属实，58f0894 更正时（09:54）已经过时。第二，README.md 第 59 行和用户指南第 157 行写「用户在 Build ID 0xF9CAEA98 上验证了 D8 的八个场景，没有出现卡顿或死机」，plan-device-stages.md 第 166 行写「已于 2026-12-15 由用户在真机上验证并签收」。58f0894 把 manual-verification.md 和 plan-device-stages.md 的同类说法改成「按阶段确认」，并在同一段写明场景 4 未通过，这三处没有同步。第三，第九节第 4 小节没有写明交互会话产物的位置（/tmp/opencode/v5-ui-out-0xF9CAEA98，不在仓库里，也不在 build/audit-logs/）。第四，有四个数字没有留存文件：虚拟时间 149.3 秒关电待机、会话最长 3600 秒、23:26 进入拍摄就绪、主检出快速测试的 437 通过 3 跳过 206 秒。
- 独立核验过程：读 audit-verification.md 第 13 节和 build/audit-logs/qemu-menu-walk.log；比对 58f0894 对四份文档的改动；读 /tmp/opencode/v5-ui-out-0xF9CAEA98 下的 result.json、stderr.log、control-endpoint.json。
- 实际代码或机器指令证据：qemu-menu-walk.log「1 passed in 240.31s」；control-endpoint.json 的地址是 127.0.0.1:8778，文件建于 23:24:16；result.json 的样本没有时间戳字段，stderr.log 里没有关电记录。
- 根本原因：签收记录写入时引用的是当时的审计状态，审计随后又执行了一项巡检；更正时没有逐份同步。
- 触发条件：无。
- 实际影响：低。表述比签收记录强，不改变结论。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：四份文档里 V5 那一句改成「自动化固定巡检没有在签收前执行；签收后主审计组于 2026-12-16 04:30 执行并通过」；三处说法改成与 manual-verification.md 第 376 行相同；第 4 小节写明会话产物的位置，并把 result.json 的关键数字抄进记录；无法核对的四个数字注明来源。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-27

来源：audit-docs.md（第 2 轮）

- 严重程度：P4
- 所属模块：维护者操作文档
- 受影响文件：docs/plan-device-stages.md 第 27、35 行；docs/manual-verification.md 第 325、332、333 行
- 受影响提交：分支前已有（2026-12-15 的 r32 整合 worktree 里写的）
- 涉及固件版本及 Build ID：05.01.p1，回退包 0x3F36A3C0
- 涉及固件地址：无
- 问题描述：第二回退包的位置写的是一个 worktree 的本机路径 /home/gjk/.local/share/opencode/worktree/d0ebfd/r32-integration-design/build/archive-0x3F36A3C0/，文档接着写「这个目录只在 worktree 里，不在 git 里，删除 worktree 时会一起消失」，并要求删除 worktree 之前先复制出去。这个 worktree 现在已经不存在，目录 /home/gjk/.local/share/opencode/worktree/d0ebfd/r32-integration-design/ 在本机也没有了。主检出的 build/archive-0x3F36A3C0/ 现在有这个包，本组核对了哈希是 e58a94fc…。同一张表第 25 行已经把当前整合包的角色名改掉，第 27、35 行仍用「待刷整合包」。
- 独立核验过程：计算主检出 build/archive-0x3F36A3C0/Z_8_AIO_0501p1.bin 的大小和 sha256；git worktree list；ls 那个 worktree 路径；读文档的相关行。
- 实际代码或机器指令证据：主检出 build/archive-0x3F36A3C0/Z_8_AIO_0501p1.bin 是 99,099,685 字节，sha256 是 e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00；git worktree list 里没有 r32-integration-design 这个 worktree；ls 这个路径返回「No such file or directory」；主检出 build/archive-0x3F36A3C0/ 下有 SHA256SUMS.txt、Z_8_AIO_0501p1.bin、Z_8_AIO_0501p1.patch 三个文件。
- 根本原因：文档在 worktree 里写成，路径按当时的环境写。
- 触发条件：读者按文档找第二回退包。
- 实际影响：低。文档指向的路径已经失效，包在主检出另有一份。
- 是否可能影响刷机或设备安全：间接。回退包是异常处置用的文件，位置写错会耽误准备。
- 目前测试是否能够发现：不适用。
- 修复建议：路径改成相对仓库根目录的 build/archive-0x3F36A3C0/，并注明这个目录不在 git 里；「待刷整合包」统一成第 25 行的角色名。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-H-28

来源：audit-docs.md（第 2 轮）

- 严重程度：P4
- 所属模块：用户文档
- 受影响文件：README.md 第 7、56、119 行；docs/release-user-guide.md 第 5、154 行；docs/feature-catalog.md 第 7 行
- 受影响提交：58f0894（「V1 到 V3c」、英文的 D8）；fdbd9b8（引用的用户原话）
- 涉及固件版本及 Build ID：不涉及固件内容
- 涉及固件地址：无
- 问题描述：范围内的用户文档新增文字里有三处内部细节。「z8-qemu 自动化冒烟（V1 到 V3c）」出现在 README.md 第 7 行、用户指南第 5 行和功能清单第 7 行，V1 到 V3c 是项目内部的核验编号。README.md 第 119 行的英文摘要写「one D8 scene did not pass」，D8 是内部的真机阶段编号。README.md 第 56 行和用户指南第 154 行引用的用户原话里有「NFP」「HLG」两个缩写，前面的叙述句没有写 NikonFirmwarePatch 的全名。
- 独立核验过程：通读范围内的用户文档改动；在文档里找这两个缩写和编号的解释。
- 实际代码或机器指令证据：README.md 第 7 行「本版已通过 z8-qemu 自动化冒烟（V1 到 V3c）与交互核验」；fdbd9b8 的原文是「本版已通过 z8-qemu 自动化冒烟与人工核验」。
- 根本原因：把维护者记录里的范围说明直接抄进用户文档。
- 触发条件：无。
- 实际影响：低。用户不知道这些编号指什么。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。
- 修复建议：用户文档写成「已通过模拟器自动化冒烟和人工核验」，编号留在 manual-verification.md；英文摘要把 D8 换成「one real-camera test scene did not pass」；引用原话之前写全 NikonFirmwarePatch。
- 修复后需要增加的测试：无。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-14

来源：audit-licenses.md（第 1 轮）

- 严重程度：P4
- 所属模块：随 EXE 分发的声明
- 受影响文件：`src/z8aio_gui/__init__.py`（`LICENSE_SOURCES`）、`src/z8aio_gui/help_window.py`（`COMPONENTS` 的 spaf 条目）
- 受影响提交：8b46831、6b58867
- 涉及固件版本及 Build ID：05.01.p1 基础补丁 0x97D1176C
- 涉及固件地址：不适用
- 问题描述：EXE 带了 spaf 对应的 `GPL-3.0.txt`（帮助窗口把 spaf 映射到这份共享文本），没有带 spaf 的 `NOTICE`。那份 NOTICE 含 Nikon 衍生片段的说明和上游的免责声明。EXE 也没有带 `refs/z8-card-wav/z8cardwav/NOTICE`（s3lemming 的 Z9 上游署名，GPL-3.0-or-later）和 `source-provenance.json`，而补丁里的 card-wav 固件单元改编自这些文件。套件带了 `z8cardwav/NOTICE`。
- 独立核验过程：读 `LICENSE_SOURCES` 的 16 项和帮助窗口的组件表。读 `z8-card-wav/NOTICE.md` 和 `z8cardwav/source-provenance.json`。
- 实际代码或机器指令证据：`LICENSE_SOURCES` 里 z8-card-wav 只有两项（`LICENSE`、`NOTICE.md`）。`source-provenance.json` 显示 `adapter.c`、`mark2_import.c`、`picker.c` 等 9 个固件源文件来自 s3lemming/z9-firmware-patch 的提交 `88a6f3e`，其中 5 个被修改。套件的 `KIT_CARDWAV_FILES` 含 `z8cardwav/NOTICE` 和 `z8cardwav/source-provenance.json`。
- 根本原因：EXE 的许可清单没有随套件的 vendor 文件清单同步。
- 触发条件：分发 EXE。
- 实际影响：对补丁字节的署名信息不完整。GPLv3 不强制附带 NOTICE，这是完整性上的缺口。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：否。
- 修复建议：`LICENSE_SOURCES` 增加这两份 NOTICE。
- 修复后需要增加的测试：断言 EXE 的许可清单包含套件 vendor 清单里的全部许可文件。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-15

来源：audit-licenses.md（第 1 轮）

- 严重程度：P4
- 所属模块：供应链（已知漏洞）
- 受影响文件：`tools-src/gui-build/uv.lock`、`scripts/build_ffmpeg_slim.py`（`FFMPEG_VERSION`）
- 受影响提交：69aef66、8b46831
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：记录三点可以确认的信息。（1）锁定的 PySide6-Essentials 6.12.1（Qt 6.12.1）是 Qt 两条安全公告 CVE-2026-116337（Qt Network 的 HTTP 响应处理）和 CVE-2026-114369（Qt WebSockets 握手）的修复版本，两条公告都写「update to Qt 6.8.10, Qt 6.12.1 or later」。（2）FFmpeg 9.0.2 有标注为「through 9.0.2」的公开 CVE 记录。本组检索到的几条里，CVE-2026-133519 在 dvdvideo 解复用器，CVE-2026-125259 在 ProRes 编码器，CVE-2026-125196 在 OAPV 编码器，另两条在 PSD 和 Targa 解码器，都是这个构建没有启用的组件。本组没有穷举全部记录。（3）EXE 内嵌 Python 3.13.9，其 changelog 记录捆绑的 OpenSSL 是 3.0.18。
- 独立核验过程：联网检索 Qt 安全公告页、NVD 和 Snyk 的条目，阅读检索摘要。没有逐条阅读公告原文。
- 实际代码或机器指令证据：来源有 `https://qt.io/blog/security-issue-cve-2026-116337`、`https://qt.io/blog/security-advisory-cve-2026-114369`、`https://nvd.nist.gov/vuln/detail/CVE-2026-133519`、`https://docs.python.org/release/3.13.9/whatsnew/changelog.html`、`https://security.snyk.io/package/pip/PySide6/6.12.1`（显示没有直接漏洞）、`https://security.snyk.io/package/pip/nuitka/4.4`（显示没有直接漏洞）。
- 根本原因：不适用。
- 触发条件：不适用。
- 实际影响：本组没有确认任何一条可以被这个精简 FFmpeg 配置触发的漏洞。FFmpeg 负责解析用户提供的音视频文件，是 EXE 里处理外部输入的组件，版本需要持续跟踪。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：跟踪 FFmpeg 9.0 分支的后续版本和 Qt 的安全公告页，更新固定版本时同步更新 NOTICE。
- 修复后需要增加的测试：不需要。
- 验证状态：部分验证
- 结论置信度：中

### AUDIT-I-16

来源：audit-licenses.md（第 1 轮）

- 严重程度：P4
- 所属模块：GUI（界面声明）
- 受影响文件：`src/z8aio_gui/help_window.py`、`src/z8aio_gui/app.py`
- 受影响提交：6b58867
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：GUI 没有显示版权声明、无担保声明和「可以依本许可证再分发」的文字，只有查看许可证的入口。AGPLv3 第 0 节对 Appropriate Legal Notices 的定义要求这三样。帮助窗口也没有写本项目与 Nikon 没有关联、不获得 Nikon 的支持或保修（README 和套件 README 有）。
- 独立核验过程：在 `src/z8aio_gui/*.py` 里检索担保、版权、copyright、warranty、关联、认可。
- 实际代码或机器指令证据：检索这些词没有命中。帮助窗口刷机页只有「本固件为第三方修改固件，刷写存在风险，后果由使用者自行承担」。
- 根本原因：帮助窗口按功能文档设计，没有「关于」页。
- 触发条件：不适用。
- 实际影响：作者分发自己的作品不受许可证义务约束，这一项主要影响再分发修改版的下游。界面上自带这些声明，下游可以直接合规。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：在帮助窗口加一个「关于」卡片，写版权行、无担保声明、许可证类型和查看方式、与 Nikon 无关联的说明。
- 修复后需要增加的测试：GUI 测试断言「关于」卡片包含这三类文字。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-I-17

来源：audit-licenses.md（第 1 轮）

- 严重程度：P4
- 所属模块：文档与资产
- 受影响文件：`README.md`、`pyproject.toml`、`assets/README.md`、`assets/github.svg`、`assets/LICENSE-CascadiaMono-OFL-1.1.txt`、`LICENSE`
- 受影响提交：8b46831、7c66746
- 涉及固件版本及 Build ID：不适用
- 涉及固件地址：不适用
- 问题描述：（1）README 写「AGPL-3.0」，`LICENSE` 的样板声明写的是 or-later，`pyproject.toml` 没有 license 字段，建议统一写成 AGPL-3.0-or-later 并补上 SPDX 标识。（2）`assets/github.svg` 的路径数据与 primer/octicons 当前 main 分支的 `mark-github-16.svg` 不同，是旧版图形。`assets/README.md` 没有记录取自哪个版本。`help.svg` 与当前版本相同。（3）`CascadiaMono-Regular.ttf` 内嵌的许可描述同时含「Microsoft supplied font ... Any other use is prohibited」和「The following license, based on the SIL Open Font license ... applies to this font」两段话。项目随附的 `LICENSE-CascadiaMono-OFL-1.1.txt` 开头是标准的 Cascadia OFL 声明，与上游的逐字节比对没有做成（上游 `OFL.txt` 两个路径都返回 404）。（4）`LICENSE` 样板声明里的项目名用了破折号。
- 独立核验过程：读 README、`pyproject.toml`、`assets/README.md`。比对两个 SVG 的路径数据。用 `fontTools` 读 name 表。
- 实际代码或机器指令证据：见 4.6 节。
- 根本原因：不适用。
- 触发条件：不适用。
- 实际影响：不影响功能和分发义务。不影响固件。
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不适用。
- 修复建议：统一许可写法。在 `assets/README.md` 记录 Octicons 的版本或提交。向上游确认 Cascadia Mono 的 OFL 原文。
- 修复后需要增加的测试：不需要。
- 验证状态：已验证（第 3 点的逐字节比对未验证）
- 结论置信度：高

### AUDIT-M-03

来源：主审计组（第 1 轮）

- 严重程度：P4
- 所属模块：工程配置
- 受影响文件：pyproject.toml
- 受影响提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：见描述
- 问题描述：仓库没有 ruff 配置。全仓运行 ruff check 得到 14134 条，因为子模块目录也被扫描。src/z8aio 有 3 条、tests 有 8 条告警，与文档「零告警」的说法只在「改动的文件」这个口径下成立。
- 独立核验过程：见 audit-verification.md 对应小节
- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/
- 根本原因：见描述
- 触发条件：见描述
- 实际影响：见描述
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不能
- 修复建议：在 pyproject.toml 加 [tool.ruff] 的 extend-exclude，排除 refs/ 和 build/。修掉 11 条现存告警。
- 修复后需要增加的测试：不需要新增测试。
- 验证状态：已验证（来源已标明）
- 结论置信度：中到高

### AUDIT-M-04

来源：主审计组（第 1 轮）

- 严重程度：P4
- 所属模块：GUI 构建
- 受影响文件：scripts/build_ffmpeg_slim.py
- 受影响提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：见描述
- 问题描述：精简 FFmpeg 的两次构建只差 PE 头时间戳的 3 个字节，功能可复现但不是逐位可复现。manifest 的 binary_sha256 只用于本机缓存一致性，不能作为发布二进制的固定身份。
- 独立核验过程：见 audit-verification.md 对应小节
- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/
- 根本原因：见描述
- 触发条件：见描述
- 实际影响：见描述
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不能
- 修复建议：在构建脚本里给链接器加可复现选项（lld 的 --reproducible），或在文档里写明发布 EXE 里的 ffmpeg.exe 哈希以当次构建记录为准。
- 修复后需要增加的测试：不需要新增测试。
- 验证状态：已验证（来源已标明）
- 结论置信度：中到高

### AUDIT-M-05

来源：主审计组（第 1 轮）

- 严重程度：P4
- 所属模块：测试基础设施
- 受影响文件：tests/（运行环境）
- 受影响提交：bb910332ce3c1de07455ee95c7489e95f5c188aa
- 涉及固件版本及 Build ID：05.01.p1，0xF9CAEA98
- 涉及固件地址：见描述
- 问题描述：G 组在机器满载时运行变异实验，观察到 5 次 pytest 进程段错误和 20 个作业的确定性校验失败（CRC、SHA-1、哈希不符），空闲时重跑全部通过，根因没有查明。主审计组在满载时运行的冻结流水线（12 个并行进程）结果逐字节稳定。
- 独立核验过程：见 audit-verification.md 对应小节
- 实际代码或机器指令证据：见 audit-verification.md 对应小节和 docs/review/audit-evidence/
- 根本原因：见描述
- 触发条件：见描述
- 实际影响：见描述
- 是否可能影响刷机或设备安全：否
- 目前测试是否能够发现：不能
- 修复建议：在空闲机器上单独重跑一次全套慢速测试和冻结流水线，确认结果稳定。如果段错误复现，用 faulthandler 定位到具体用例和原生库（keystone-engine、unicorn）。在根因查明之前，满载时得到的哈希或 CRC 不符结果不能当作结论。
- 修复后需要增加的测试：不需要新增测试。记录在案，等根因查明后决定是否补充。
- 验证状态：已验证（来源已标明）
- 结论置信度：中到高
