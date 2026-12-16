# Hook 点位、跳板与调用关系总表（A 组合并报告）

目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`
审计时间：2026-12-15 到 2026-12-16
组成：A1 组（本项目自有跳板与 Hook，原文件 audit-hooks-partA1.md）和 A2 组（spaf 叠加层、菜单、扩展拍摄菜单库持久化、字符串 ID，原文件 audit-hooks-partA2.md）。
主审计组复核记录见 audit-verification.md 第 4.3 节和第 15 节。

# ARM64 指令级审计报告（A1 组：自有跳板与 Hook）

目标提交 SHA：`bb910332ce3c1de07455ee95c7489e95f5c188aa`（基准 `0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`）
审计时间：2026-12-15
审计组：A1（ARM64 指令级审计）
审计范围：`build/audit-compose/applied.tsv` 中 owner 为 `z8aio/spaf_defaults`（4 条）、`z8aio/cwburst`（8 条）、`z8aio/liveguard`（2 条）、`z8aio/nraw`（2 条）、`z8aio/chain`（2 条）、`z8aio/identity`（5 条）的全部写入，以及 `idempotent.tsv` 中 spaf 的 `mask_literal_A`、`mask_literal_B`、`toggle_hook` 三条。

被审计镜像（本组亲自计算 SHA-256）：

- 原厂 MAIN `build/inputs/stock_main.bi`：81807709 字节，`2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`
- FENESTRA r32 底座 `build/base-r32/main.main`：81807709 字节，`4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d`
- 合成 MAIN `build/aio/main.main`：81856277 字节，`8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6`，Build ID `0xF9CAEA98`

## 1. 结论

范围内共 9 个 Hook 点、9 段跳板（合计 111 条指令）、5 处身份数据写入，全部核查完毕。没有发现 P0 到 P2 的问题。

- 9 个 Hook 字都是 `b`，不是 `bl`。用自写解码算出的目标都等于跳板入口，返回地址都等于 Hook 点加 4（nraw 的返回点是原指令之后那条 `b` 的目标 `0x40F4101C`，与设计一致）。
- 111 条跳板指令：capstone 反汇编文本经 keystone 重汇编得到的字与镜像逐条相同；把源码和设计文档里的汇编文本用 keystone 独立汇编，结果与镜像逐条相同。
- 差分仿真共 6 组（spaf_defaults 3 处、cwburst 2 组、liveguard、nraw、chain），总计约 2500 个场景。除设计意图造成的差异外，寄存器、NZCV、SP、栈和内存的差异为零。
- 发现 P3 问题 3 条、P4 问题 6 条，见第 9 节。P3 都与「一定条件下的功能表现」有关，没有安全问题。

## 2. 写入总表

表中「原始字节」是合成器记录的前像（`old_hex`），「修改后字节」是后像（`new_hex`），都已与 `build/aio/main.main` 逐字节核对。card-wav 单元和追加区只在合成 MAIN 里存在，原厂和底座没有对应字节。

| owner | VA | 文件偏移 | 长度 | 原始字节 | 修改后字节 | 来源源码位置 |
|---|---|---|---|---|---|---|
| z8aio/spaf_defaults | 0x40F411E8 | 14553576 | 4 | c90540b9（ldr w9,[x14,#4]） | 86dbeb17（b 0x40A38000） | src/z8aio/spaf_defaults.py:43、286 |
| z8aio/spaf_defaults | 0x40F413B0 | 14554032 | 4 | 1fad0671（cmp w8,#0x1ab） | 24dbeb17（b 0x40A38040） | 同上:50、286 |
| z8aio/spaf_defaults | 0x40F41468 | 14554216 | 4 | 1fad0671（cmp w8,#0x1ab） | 06dbeb17（b 0x40A38080） | 同上:57、286 |
| z8aio/spaf_defaults | 0x40A38000 | 9273344 | 192 | 全零 | 三段各 64 字节的跳板 | 同上:203（_entry）、293 |
| z8aio/cwburst | 0x44F6C3D8 | 81839064 | 4 | 1f1900f1（cmp x8,#6） | 8a2feb16（b 0x40A38200） | src/z8aio/cwburst.py:64、271、349 |
| z8aio/cwburst | 0x44F6C44C | 81839180 | 4 | 1f1900f1（cmp x8,#6） | 7d2feb16（b 0x40A38240） | 同上:67 |
| z8aio/cwburst | 0x44F6C454 | 81839188 | 4 | cb008052（mov w11,#6） | 0b0040b9（ldr w11,[x0]） | 同上:69 |
| z8aio/cwburst | 0x40F9D00C | 14929932 | 4 | 1c3fff14（b 0x44F6CC7C） | 29018ed2（movz x9,#0x7009，原厂字） | 同上:77 |
| z8aio/cwburst | 0x40F9D06C | 14930028 | 4 | 88028ed2（movz x8,#0x7014） | 856cea17（b 0x40A38280） | 同上:79 |
| z8aio/cwburst | 0x40A38200 | 9273856 | 44 | 全零 | 跳板 A（11 条） | 同上:158 |
| z8aio/cwburst | 0x40A38240 | 9273920 | 44 | 全零 | 跳板 B（11 条） | 同上:158 |
| z8aio/cwburst | 0x40A38280 | 9273984 | 56 | 全零 | 跳板 C（14 条） | 同上:200 |
| z8aio/liveguard | 0x44F6C330 | 81838896 | 4 | 68425fb8（ldur w8,[x19,#-0xc]） | 342beb16（b 0x40A37000） | src/z8aio/liveguard.py:39、243 |
| z8aio/liveguard | 0x40A37000 | 9269248 | 36 | 全零 | 跳板（9 条） | 同上:229 |
| z8aio/nraw | 0x40F3D814 | 14538772 | 4 | 607a03b9（str w0,[x19,#0x378]） | fbe1eb17（b 0x40A36000） | src/z8aio/nraw.py:35、136 |
| z8aio/nraw | 0x40A36000 | 9265152 | 40 | 全零 | 跳板（10 条） | 同上:131 |
| z8aio/chain | 0x4032E130 | 1892656 | 4 | 3af9fa17（b 0x401EC618，底座钩字） | f2fb3015（b 0x44F6D0F8） | src/z8aio/chain.py:32、205、315 |
| z8aio/chain | 0x40A35000 | 9261056 | 32 | 全零 | 链跳板（8 条） | 同上:192 |
| z8aio/identity | 0x410129FC | 15411708 | 12 | 08868652c825a672e9068052（"04.17"） | 08a68652c805a67229068052（"05.01"） | src/z8aio/identity.py:113 |
| z8aio/identity | 0x4164AA90 | 21932688 | 9 | 30342e31372e703000（"04.17.p0\0"） | 30352e30312e703100（"05.01.p1\0"） | 同上:116 |
| z8aio/identity | 0x44F64954 | 81807700 | 9 | 30342e31372e703000 | 30352e30312e703100 | 同上:117 |
| z8aio/identity | 0x401FE060 | 647264 | 4 | f5bed0b5（0xB5D0BEF5） | 98eacaf9（0xF9CAEA98） | 同上:122（公式在 :54） |
| z8aio/identity | 0x44F70708 | 81856264 | 13 | 5665722e30342e32332e773000（"Ver.04.23.w0\0"） | 5665722e30352e30312e703100（"Ver.05.01.p1\0"） | 同上:120 |

另有两处写入不在 A1 的 owner 名下，但属于 chain 的实现，由 `apply_chain` 就地改写层数据后以 `spaf`、`cardwav` 的名义登记：spaf core 落空块首指令 `0x40A32068`（原为原厂 `0x4032E134` 的字 `d299ab88`，现改为 `b 0x40A35000`，包含在 owner `spaf` 的 `unit:core` 写入里）；card-wav 桩的落空分支 `0x44F6D10C`（`b 0x40A32040`，包含在 owner `cardwav` 的 `appended-unit` 写入里）。两处都在本报告 4.5 节核对。

## 3. 方法

- 分支解码：按 ARMv8-A 编码自写解码函数（`build/audit-exp-a1/common.py` 的 `decode_b`、`decode_bcond`、`decode_cb`），不依赖反汇编器的输出。
- 反汇编：capstone 5.0.9 用于分析；llvm-objdump 19.1.7 用于证据文件。llvm-objdump 19 不接受 `-b binary`，本组把镜像段包成 ELF64 aarch64 可重定位目标后再反汇编（`build/audit-exp-a1/elfwrap.py`）。
- 编码比对：keystone 0.9.2。本项目这些跳板不用 keystone 生成，而是 Python 手工编码，所以比对分两层：一是把 capstone 文本重汇编后与镜像字比较，二是把源码注释和设计文档里的汇编文本独立汇编后与镜像比较。
- 差分仿真：unicorn 2.1.4。原路径用「把钩字还原为原指令」的镜像，Hook 路径用合成镜像，两边用同一随机种子设置寄存器、栈和数据页，执行到汇合点后比较全部通用寄存器、NZCV、SP、栈内容和本场景触到的内存页。
- 引用扫描：numpy 向量化扫描全镜像的 32 位字，找分支目标、`str`/`ldr` 形态、movz/movk 序列和 64 位字面量。

实验脚本与输出都在 `build/audit-exp-a1/`（e01 到 e23），证据文件清单见第 12 节。
## 4. 各 Hook 分节

### 4.1 spaf_defaults（三处 Hook，一段 192 字节跳板）

地址表：

| 项目 | VA | 说明 |
|---|---|---|
| 跳板 | 0x40A38000 到 0x40A380BF | 三段入口各 64 字节、16 条指令 |
| Hook 1 | 0x40F411E8 | `ldr w9,[x14,#4]` 换成 `b 0x40A38000`，回 0x40F411EC |
| Hook 2 | 0x40F413B0 | `cmp w8,#0x1ab` 换成 `b 0x40A38040`，回 0x40F413B4 |
| Hook 3 | 0x40F41468 | `cmp w8,#0x1ab` 换成 `b 0x40A38080`，回 0x40F4146C |
| 字面量 A | 0x40F41208 | 值 0xA03D49D04，供 Hook 1 的前一条 `ldr x14` 使用 |
| 字面量 B | 0x40F414F8 | 值 0xA03D49D04，供 Hook 2、Hook 3 的前一条 `ldr x9`、`ldr x21` 使用 |
| 数据块 | 0xA03D49D04 | +0 标记字，+4 照片掩码，+8 视频掩码 |

原厂上下文。三个 Hook 点都落在 spaf 的 AF blob（span[23]，VA 0x40F3911C 到 0x40F433EC，41680 字节）里。原厂 MAIN 和 r32 底座在这些地址上完全是另一段代码（例如 0x40F411E8 原厂是 `str w0,[x19,#0x194]`），所以这里的「原厂上下文」指 spaf 层落地之后、z8aio 覆盖之前的 blob 代码。本组核对了 blob 在 AIO 中的字节与上游 `af0447-spans-lite.json` 的数据（只有换窗重编码的分支字不同）。

Hook 1 所在函数从 0x40F41100 到 0x40F41203，没有序言，是叶子函数，结尾用 `b 0x40F18DFC` 尾跳。它按 w0（对焦模式编号，0 到 0xD）算出一个模式位放在 w8，w24 等于 0 表示照片模式，w10 是「启用时要返回的值」。Hook 点处的活寄存器是 w8、w10、w24、x14。w9、w11、w12 在 Hook 点之后分别于 0x40F411EC、0x40F411F4、0x40F411FC 被覆写，没有任何读取。标志位在 0x40F411F0 由 `cmp w24,#0` 重新设置，之后才被 `csel` 使用。函数不改 SP，只读 x20、x24、x26 这些被调用方保存寄存器。

Hook 2 所在函数从 0x40F41394 到 0x40F41438，序言保存 x19 到 x23 和 x29、x30，栈帧 0x30 字节，被 0x40F41354 和 0x40F4137C 两处 `bl` 调用，也被 Hook 3 所在函数在 0x40F414D8 递归调用。Hook 点处的活寄存器是 x19（页对象）、w8（条目 id，0x1AB 照片页，0x1B1 视频页）、x9（数据块基址）。w10、w11、w12 在 0x40F413F4、0x40F413F8、0x40F41400 被覆写后才读。标志位由重放的 `cmp` 设置，紧接着的 `b.ne` 在 0x40F413B4 使用。

Hook 3 所在函数从 0x40F4143C 到 0x40F414F0，序言保存 x19 到 x23 和 x29、x30。Hook 点处的活寄存器是 x19、w20（被切换的行号）、w8、x21（基址，之后有 `add x21,x21,#4` 和 `add x21,x21,#8`，所以基址本身不能被改）。w9、w10、w11 在 0x40F414AC、0x40F414C4、0x40F414C8 被覆写后才读。标志位由重放的 `cmp` 设置，0x40F4146C 的 `b.ne` 使用。

三个函数都从菜单处理和 AF 模式求值的调用链到达，不是中断或异常处理函数。本组没有定位 VBAR_EL1 的运行时取值，所以「不在异常路径」这一条按调用链判断，没有按向量表排除，记为未验证。

跳板逐条判断（以 Hook 1 的入口为例，T0=w9，T1=w11，T2=w12，B=x14；另两段只是寄存器不同）：

| 偏移 | 指令 | 语义 |
|---|---|---|
| +0x00 | ldar w9,[x14] | 读标记 |
| +0x04、+0x08 | movz w11,#0x415a；movk w11,#0x3246,lsl#16 | w11 = 0x3246415A（内存字节序 "ZAF2"） |
| +0x0C、+0x10 | cmp w9,w11；b.eq +0x38 | 标记已是 ZAF2 就直接重放 |
| +0x14、+0x18、+0x1C | ldr w9,[x14,#4]；ldr w12,[x14,#8]；orr w9,w9,w12 | 读照片、视频掩码并按位或 |
| +0x20 | cbnz w9,+0x34 | 任一掩码非 0 就不写默认值 |
| +0x24 到 +0x30 | movz w9,#0x5ff；str w9,[x14,#4]；movz w9,#0x6f1；str w9,[x14,#8] | 写默认全开值 |
| +0x34 | stlr w11,[x14] | 最后写标记 |
| +0x38 | 重放原指令 | Hook 1 重放 `ldr`（不改标志），Hook 2、3 重放 `cmp`（设置标志，供后面的 `b.ne` 使用） |
| +0x3C | b 回 Hook 点加 4 | 三个入口分别回 0x40F411EC、0x40F413B4、0x40F4146C |

跳板触碰的寄存器只有 wT0、wT1、wT2 和 NZCV。三个入口选的临时寄存器正好是该 Hook 点之后立即被覆写的那三个：Hook 1 用 w9、w11、w12，Hook 2 用 w10、w11、w12，Hook 3 用 w9、w10、w11。基址寄存器、x30、SP 和栈内存都不动，所以不需要恢复。

差分仿真（`build/audit-exp-a1/e10_emu_spaf.py`，输出在 `emu.a1.spaf_defaults.txt`）。数据块设 7 种状态：全 0（首次刷机或恢复出厂）、无标记但照片非 0、无标记但视频非 0、无标记但两者非 0（旧版留下的配置）、有标记且全 0（用户手动全关）、有标记且部分开、标记是随机值。Hook 1 从 0x40F411E4 执行到尾跳 0x40F18DFC，每种状态 64 个随机种子；Hook 2 从函数入口执行到 0x40F41428 或收尾，三种页 id 各 48 个种子；Hook 3 从函数入口执行到 `str` 之后或收尾，四种行号各 16 个种子。结果 91 行全部零不一致。具体表现：

- 有标记、或无标记但掩码非 0 时，Hook 路径与原路径的寄存器、NZCV、栈完全一致，数据块只在无标记时多写一个 ZAF2。
- 全 0 时 Hook 路径写入 {ZAF2, 0x5FF, 0x6F1}，门控函数的 w9 变成 0x5FF 或 0x6F1（照片模式取照片掩码，否则取视频掩码），w11 按模式位变成 w10 或 0，复选框数组 0xA032F9C04 被写成全开。这是设计要的结果。
- Hook 3 命中时先初始化再 `eor` 一位，结果等于 0x5FF 或 0x6F1 异或该位；原路径是 0 异或该位。
- 标记是随机值且掩码全 0 时，跳板按「未初始化」处理，写默认全开。

语义专项：

- 初始状态判定和初始化标记：按上表，条件是「标记不等于 ZAF2 且两个掩码都为 0」。标记最后写，写标记用 `stlr`，读标记用 `ldar`。
- 用户手动全关后是否保持关闭：有标记时跳板不碰数据块，仿真 16 个种子全部保持 0。
- 断电重启：数据块 [0xA03D49D04, 0xA03D49D24) 在原厂序列化表 0x44DC3160 处有一条 {0, 0xA03D49D04, 0x20} 记录，会随设置块保存和恢复，所以重启后标记和掩码都在。本组只核对了表项，没有在真机或 QEMU 上验证保存和恢复。
- 存储块清零、原厂重设：整块变 0 后跳板重新写全开，与设计一致。
- A/B 设置银行切换：见 AUDIT-A-02。逐条目重置函数 0x41016760 只把模板写进条目表里的银行 0 存储，不碰银行 1。银行切换复制清单不含 0x0A 组是 2026-12-10 第三方裁决的结论，本组没有复核那三张清单。
- 三处 Hook 是否一致：三段入口的指令只差寄存器编号，初始化条件相同；三处都在读取掩码之前执行（Hook 2、3 在页面 id 判断之前就执行，仿真里未命中页面时也会初始化）。
- 是否在所有读取者之前执行：全镜像 64 位字面量扫描只找到 0x40F41208 和 0x40F414F8 两处代码引用（其余是原厂表项）；movz/movk 扫描只找到 arena 保存桩 0x40A333F8 一处，它拼出 0xA03D49D08 只用于 `cmp x21,x9` 比较，不访存，而且它在 Hook 3 之后经寄存器拿到地址。原厂代码不直接引用这块存储，只经 DS 引擎按条目表整块处理。

与上游对照（refs/z8-single-point-subject-detection，f1f6ac97，v36-lite）：

- 照片 10 项、视频 7 项：AIO 在 0x4327A528 处是 10 个互不相同的单比特 {1,2,4,8,10,20,40,80,100,400}，或为 0x5FF；0x4327A92C 处是 7 个 {1,10,20,40,80,200,400}，或为 0x6F1。两张表在 spaf span[27] 内，原厂和底座同址是另一组数据。`derive_spaf_defaults` 的两项断言成立。
- 上游没有首次初始化逻辑，三处读取点的原指令与 spaf_defaults.py 记录的字一致。
- 上游 `docs/01-mechanism.md` 把掩码所在块说成「0x12 组、0xA03D5BFFC 起的设置块里条目之间的空隙」。实测它是 DS 条目表（0x4400A5C0 起，每条 0x18 字节）第 491 条（0x4400D3C8：类型 0xA，长度 0x20，银行 0 存储 0xA03D49CE4，模板 0x4402EA14 且全 0）的银行 1 存储，不是条目之间的空隙。见 AUDIT-A-08。
- 上游 `patches-lite.json` 里 `toggle_hook`、`mask_literal_A`、`mask_literal_B` 三条补丁是 span[23] 已含字节的重复声明，见第 5 节。

本节问题：AUDIT-A-01、AUDIT-A-02、AUDIT-A-06、AUDIT-A-08。
### 4.2 cwburst（两道 kind 门、槽 kind 字、帧级 stop 还原、序列收尾释放点）

地址表：

| 项目 | VA | 说明 |
|---|---|---|
| 跳板 A | 0x40A38200 到 0x40A3822B | kind 集合测试，11 条 |
| 跳板 B | 0x40A38240 到 0x40A3826B | 同 A，只有末条返回地址不同 |
| 跳板 C | 0x40A38280 到 0x40A382B7 | 尾段释放体加重放，14 条 |
| 门 1 | 0x44F6C3D8 | `cmp x8,#6` 换成 `b 0x40A38200`，回 0x44F6C3DC（`b.ne`） |
| 门 2 | 0x44F6C44C | `cmp x8,#6` 换成 `b 0x40A38240`，回 0x44F6C450（`b.ne`） |
| 槽 kind | 0x44F6C454 | `mov w11,#6` 换成 `ldr w11,[x0]`，不是 Hook |
| 帧级 stop | 0x40F9D00C | card-wav 的 `b 0x44F6CC7C` 还原为原厂 `movz x9,#0x7009` |
| 序列收尾 | 0x40F9D06C | 原厂 `movz x8,#0x7014` 换成 `b 0x40A38280`，回 0x40F9D070 |
| 状态结构 | 0xA04B89000 起 | cxx_enabled 在 +0x57C，cxx_stops 在 +0x594，cxx_release 在 +0x5D0 |

原厂上下文。门 1、门 2 和槽 kind 字都在 card-wav v0.1.1 单元的 m2_api（0x44F6C2E0）里，这是上游自己写的代码，不是原厂函数。m2_api 的序言保存 x19 到 x22 和 x29、x30，栈帧 0x30 字节，x19 等于状态结构加 0x68，x20 等于 args[8]（调用者返回地址），w21 等于 0x40F9D194（原厂回调）。它经 card-wav 包装体 0x44F6CB48 调用，包装体顶替了原厂播放 worker 0x40E3133C 的入口。

门 1 在「cxx_enabled 等于 0 且调用者是循环包装 0x40E314A8」的路径上，对应源码第 82 行给 cxx_pending 置 1 的条件。门 2 在「args[1] 等于 0 且调用者是循环包装」的路径上，对应源码第 85 到 86 行的 bootstrap 判定。两处的活寄存器相同：x0（args，之后多处重读）、x19、x20、x21、以及会被重放路径覆写的 w8。x8、x9、x10 在两个门之后的所有出口上都被先覆写再读取：x8 在 0x44F6C340、0x44F6C40C、0x44F6C3E8、0x44F6C404、0x44F6C468，x9 在 0x44F6C3A8、0x44F6C3FC、0x44F6C4AC、0x44F6C4BC，x10 在 0x44F6C3A4、0x44F6C3F8、0x44F6C498、0x44F6C5B0。标志位的唯一使用者是紧跟的 `b.ne`。m2_api 在音频 worker 的任务上下文里执行，不在中断或异常路径上。

序列收尾函数 0x40F9D06C 是原厂叶子函数，不用栈：四条 movz/movk 拼出 0xA03BC7014，`strb wzr,[x8]` 清零，`ret`。它只被 0x40F74710 和 0x40F782AC 两处 `bl` 调用，分别位于两个同构的拍摄收尾函数 0x40F746F8 和 0x40F78294 里（清 0xA03BC2264，调用它，再清 0xA03BC2265）。两个调用者在 `bl` 之后只用重新装入的 x8 和从栈弹回的 x30，不持有 x9、x10。0xA03BC7014 的写者本组重新扫描：置 1 只在 0x40F9C658，清 0 只在 0x40F9D07C。

跳板逐条判断：

- A、B：`cmp x8,#31`；`b.hi` 到重放；`mov x9,#1`；`lsl x9,x9,x8`；`mov x10,#0x2040`；`movk x10,#0x222,lsl#16`；`tst x9,x10`；`b.eq` 到重放；`mov x8,#6`；重放 `cmp x8,#6`；`b` 回 `b.ne`。kind 不在集合里时 x8 保持原值，`cmp` 产生的标志位与原指令逐位相同；kind 在集合里时 x8 变成 6，标志位为「等于 6」。它改写 x8、x9、x10 和 NZCV，四者在门后都是死寄存器或被重放覆写。
- C：拼出 x9 = 0xA04B89594（等于 cxx_stops 的地址）；`ldur w10,[x9,#-0x18]` 读 cxx_enabled；`cbz` 到重放；`ldr w10,[x9,#0x3c]` 读 cxx_release；`cbnz` 到重放；写 1 到 cxx_release；cxx_stops 加 1；重放 `movz x8,#0x7014`；`b 0x40F9D070`。偏移与 adapter.c 的结构布局和 m2_api 的编译结果一致（m2_api 用 x19 加 0x514 访问 cxx_enabled，x19 等于状态加 0x68，0x68 加 0x514 等于 0x57C）。它改写 x9、x10，不改 x8、x30、SP、NZCV（没有带 S 的指令，也没有 cmp）。

差分仿真（`e14_emu_cwburst.py`，输出在 `emu.a1.cwburst.txt`）。原路径取 card-wav v0.1.1 原样（把三个 cwburst 字和 liveguard 钩字都还原）。

- m2_api 从入口执行到 `ret`：kind 取 0 到 26、31、32、33、0x100000006、0xFFFFFFFF、0x1000000000000006，调用者取 0x40E314A8、0x40E31308、0x40E31514 和一个无关地址，args[1] 取 0 和 1，状态取 6 种（已选自定义声且未用过、已用两个槽、cxx_enabled 为 1、原厂 0xA03BC7009 为 2、未选自定义声、cxx_pending 为 1），共 1584 个场景，零不一致。判定规则：kind 不在 {13,17,21,25} 时 Hook 路径与原路径逐位一致；kind 在集合里时 Hook 路径等于原路径用 kind 6 的结果，只有 kind 字段（状态加 0x10 的 p->kind 和槽的 kind）和调用方保存寄存器 x8、x9、x10、x11 的残值不同。kind 6 自身 36 个场景一致。
- 序列收尾函数从入口到 `ret`：cxx_enabled 取 0、1、2、0x80000000，cxx_release 取 0、1、3，cxx_stops 取 0、5、0xFFFFFFFF，共 36 个场景，零不一致。寄存器只有 x9、x10 不同，NZCV 相同，栈相同，0xA03BC7014 都被清零；只有 cxx_enabled 非 0 且 cxx_release 为 0 时写 cxx_release 为 1 和 cxx_stops 加 1（0xFFFFFFFF 回绕到 0）。

语义专项（按源码和仿真推断，真机表现未验证）：

- 连拍中途：释放点不在帧级 stop，连拍中途不会置 cxx_release。
- 连续两轮连拍：每次 bootstrap 把 cxx_release 清 0（adapter.c 第 106 行），下一轮的序列收尾再置 1。
- 不同快门音 kind：类型 A（kind 6）行为不变；类型 B 到 E（kind 13、17、21、25）现在能进入 bootstrap，槽 kind 记实际值，原生完成通知携带的 kind 与槽一致。预算路径见 AUDIT-A-03。
- Live Photo 开关：Live 录音期间 liveguard 让 m2_api 在到达 cxx 逻辑之前返回 0；连拍进行中 Live 状态改变时的状态机走向本组没有仿真，记为未验证。
- 重复释放：`!cxx_release` 条件保证只释放一次，仿真的 release 为 1 和 3 的场景都不改内存。
- 漏释放：序列没有经过 0x40F9D06C 就结束时 cxx_enabled 保持 1，之后 m2_api 不再 bootstrap，直到 m2_composite 把它清 0（adapter.c 第 172 行，经 m2_terminal 在调用者 0x40F80EB0 时调用）；这一轮的 bootstrap 槽完成时 errors 加 1、不补尾段。
- 提前释放：0x40F9D06C 是唯一清 0xA03BC7014 的地方，按定义是序列终点。
- 错误播放：尾段只在 cxx_release 已置、完成通知无错误、原厂状态空闲（0xA03BC7009 为 0 且 0xA03BC7010 为 0）时请求（adapter.c 第 61 到 64 行）。

与上游对照（refs/z8-card-wav，2e3fdebc，v0.1.1，z8cardwav/firmware/adapter.c）：

- 第 82 行和第 85 到 86 行的两个 `args[0]==6` 条件，编译成 0x44F6C3D8 和 0x44F6C44C 的两条 `cmp x8,#6`，与本模块记录的前像一致。
- 第 100 行 `s->kind=(uint32_t)args[0]` 在该分支被折叠成 `mov w11,#6`（0x44F6C454）；0x44F6C534 在槽回收路径上重新装入实际 kind，证明 6 只是常量传播值。只改比较不改这个字，`m2_notice_slot` 第 46 行的 `w[0]!=s->kind` 会拒绝通知。
- 第 175 到 179 行的 m2_cxx_stop 与跳板 C 的释放体一致。v0.1.1 把它挂在 0x40F9D00C（钩字 `1c3fff14` 跳到单元内 0x44F6CC7C）。
- 原厂分派器 0x40F9CE60 在预算为 0 时按 `mov w9,#0x2040`、`movk w9,#0x222,lsl#16` 的掩码 0x2222040 决定走循环包装 0x40E31494，即 kind 6、13、17、21、25。本组核对了这两条指令（0x40F9CEAC 和 0x40F9CEB4）和 AIO 同位未变。type 到 kind 的两张 RAM 表的取值 {6,13,17,21,25} 和 {0,10,14,18,22} 来自项目的 QEMU 取证，本组没有重跑 QEMU。
- 上游不正确之处：循环包装路径只认 kind 6，类型 B 到 E 的连拍请求落到 `return 0`，这是项目文档已经证实的缺陷，本组的仿真复现了原路径在 kind 13 时走 `return 0`。另外 adapter.c 第 178 行注释写的「displaced original 40FA0198 body」是 Z9 的地址，Z8 上被顶替的函数在 0x40F9D00C。

本节问题：AUDIT-A-03、AUDIT-A-04。

### 4.3 liveguard（card-wav 让出快门声请求）

地址表：

| 项目 | VA | 说明 |
|---|---|---|
| Hook | 0x44F6C330 | m2_api 加 0x50，`ldur w8,[x19,#-0xc]` 换成 `b 0x40A37000`，回 0x44F6C334 |
| 跳板 | 0x40A37000 到 0x40A37023 | 9 条 |
| 调用 | 0x4019F020 | fenestra 的 runtime()，返回 runtime 结构指针或 NULL |
| 调用 | 0x4019FB10 | fenestra 的 wanted()，返回 0 或 1 |
| 出口 1 | 0x44F6C654 | m2_api 的 `mov w0,wzr` 加收尾 |
| fenestra 分派钩 | 0x40E30E3C | 底座和 AIO 都是 `b 0x4019F790`（live_shutter_dispatch），原厂是 `b 0x40E34B2C` |

原厂上下文。Hook 点在 selected 判非零之后（0x44F6C328、0x44F6C32C），可能紧接着 bootstrap 调用 0x44F6D110。活寄存器是 x0（args，0x44F6C340 等处重读）、x19、x20、x21 和被重放覆写的 w8。x1 到 x7、x9 到 x18 在 Hook 点之后都先写后读（x9 在 0x44F6C3A8、0x44F6C3FC、0x44F6C4AC；x10 在 0x44F6C3A4、0x44F6C3F8、0x44F6C498；x11 在 0x44F6C3AC、0x44F6C3F4、0x44F6C4F4；x12 在 0x44F6C4A0；x13、x14 在 0x44F6C540、0x44F6C544）。差分仿真在 `ret` 处比较，也证实除这些调用方保存寄存器的残值外没有差异。标志位在 0x44F6C344 由 `cmp` 重新设置，0x44F6C344 之后才有第一个使用者 `b.ne`。

跳板逐条判断：`str x0,[sp,#-0x10]!`（保持 16 字节对齐）；`bl runtime()`；`bl wanted()`（x0 是 runtime() 的返回值）；`cbz w0` 到恢复；`ldr x0,[sp],#0x10`；`b 0x44F6C654`；恢复：`ldr x0,[sp],#0x10`；重放 `ldur w8,[x19,#-0xc]`；`b 0x44F6C334`。跳板有意改写的是 x0（调用返回值，之后恢复）和 x30（两条 `bl`）。两条出口都汇合到 m2_api 的收尾 0x44F6C658（`ldp x20,x19`、`ldp x22,x21`、`ldp x29,x30,[sp],#0x30`、`ret`），x30 从栈恢复。调用链改写的调用方保存寄存器有 x8（被重放覆写）、x9、x10 和 NZCV。栈深度：跳板 0x10，runtime() 0x10，live_ui_engine_get 0x10，ui() 0x10，fx_registry 0x30，合计 0x60 字节。

被调用方保存寄存器：runtime()、live_ui_engine_get()、ui()、fx_registry() 和 wanted() 都是 r32 底座里 clang 按 AAPCS64 编译的函数，各有完整栈帧（反汇编在 `disasm.a1.liveguard.txt`）。fx_registry 以 create 等于 0 调用时不取锁，不调用外部函数，只对 0xA1171B080 做一次 `ldar` 并校验。wanted() 是叶子函数。这段代码在底座和 AIO 中逐字节相同。

wanted() 的地址和条件（refs/fenestra-z8，c027a6b6，V71.7-r32）：0x4019FB10 的反汇编是 `cbz x0`、`ldar` r+0x6CC（shutdown）、`ldar` r+0x6C0（requested）、`ldar` r+0x4E6C（crumb_pad）、读 0xA03BD062C（照片模式标志）、读 r+0x46A8（audio.active）、`ldar` r+0x46B4（audio.cancelled），与源码 `live_shutter_z8.c` 第 28 到 31 行的 wanted() 一致。runtime()（第 24 到 27 行）校验 magic 0x4C415231 和 size 0x5D60。构建脚本把这段代码放在 .live_shutter 段 0x4019F020 起，与镜像一致。

差分仿真（`e15_emu_liveguard.py`，输出在 `emu.a1.liveguard.txt`）。仿真真跑 runtime()、live_ui_engine_get()、ui()、fx_registry() 和 wanted()，只把 m2_restore_for_audio（0x44F6D110）替换成空操作。fenestra 的三个对象放在 RAM 域内并带上正确的 magic、size 和字段。

- wanted 不成立（12 种变体：engine 为 NULL、registry 为 NULL、registry 魔数错、UI 魔数错、runtime 魔数错、长度错、shutdown、未 requested、crumb_pad、短片模式、audio 未激活、audio cancelled；乘以 5 种 card-wav 状态和 3 个种子，共 180 个场景）：Hook 路径在 `ret` 处与原路径的寄存器（含 x30 和 NZCV）、栈、args、状态结构完全一致。
- wanted 成立（15 个场景）：Hook 路径返回 0，args 和 card-wav 状态结构保持入口时的内容，SP 回到入口值，x30 等于调用者的返回地址，x19 到 x29 等于入口值，SP 以上的栈内容不变。原路径在同一场景下会改写 args[3] 和状态（route、active、槽）。

语义专项：

- Live Photo 对声音请求的接管：wanted 成立时 m2_api 返回 0。card-wav 包装体 0x44F6CB68 的 `cbnz w0` 不成立，于是恢复 args 并调用原厂 worker 的拷贝 0x44F6CCC8，消息带的是原厂回调 0x40F9D194。fenestra 的 live_shutter_dispatch 在出队时按原厂回调识别请求（photo()：+0x18 等于 0x40F9D194，+8 不大于 1），再按 wanted() 决定是否接管。
- 结束后的恢复：录音结束后 audio.active 变 0，wanted 不成立，m2_api 走原路径，自定义 WAV 照常。这条按源码推断，真机未验证。
- 两次求值的间隙见 AUDIT-A-05。

本节问题：AUDIT-A-05。
### 4.4 nraw（N-RAW 画质快照单项更新的值重映射）

地址表：

| 项目 | VA | 说明 |
|---|---|---|
| Hook | 0x40F3D814 | spaf AF blob 内的 `str w0,[x19,#0x378]` 换成 `b 0x40A36000` |
| 跳板 | 0x40A36000 到 0x40A36027 | 10 条，底座处理器 0x40951510 的拷贝 |
| 出口 | 0x40F4101C | blob 函数的收尾（`ldp x19,x30,[sp,#0x10]`、`ldr x20,[sp],#0x20`、`ret`） |
| 批量路径 | 0x40F38EA8 | `bl 0x409514D8`，在 blob 之外，AIO 未改 |

原厂上下文。原厂在 0x40F3E768 到 0x40F3E790 有一段 switch 分支：`movz x1,#0x16b0`、`movk x1,#0x2a6,lsl#16`、`movk x1,#0xa,lsl#32`、`movk x1,#0,lsl#48` 拼出 0xA02A616B0，`mov w8,#0x626`、`movk w8,#0x500,lsl#16`、`add w0,w8,#0xc3b` 得到 DS id 0x05001261，`mov w2,#0x886`，`bl 0x41012C84`（DS 读取），`str w0,[x19,#0x378]`，`b 0x40F433E0`（函数出口，出口指令与 blob 的 0x40F4101C 相同）。r32 底座在 0x40F3E78C 挂 `b 0x40951510`。spaf 的 AF blob 把这段压缩重写到 0x40F3D7FC 起：`ldr x1,=0x40F41028`（值 0xA02A616B0）、同样的 DS id、`mov w2,#0x886`、`bl 0x41012C84`、`str w0,[x19,#0x378]`、`b 0x40F4101C`。两处的 DS id、参数、第三参数和存储目标完全相同，所以 blob 的 0x40F3D814 是原厂 0x40F3E78C 的等价点。

等价点唯一性：原厂在 blob 范围内只有 0x40F3E78C 一条 `str wN,[x19,#0x378]`；全原厂镜像另有三条（0x410B58EC、0x41604530、0x41632DF4），都在 blob 之外，AIO 未改。AIO 的 blob 范围内已没有未挂钩的 `str wN,[x19,#0x378]`。

Hook 点处的活寄存器是 x19（结构基址，被调用方保存，序言压栈）、w0（DS 读回的值）和 x20（被调用方保存，序言压栈）。blob 函数的栈帧是 0x20 字节。x8 在 Hook 点之后不被读取（后面只有 `b` 和收尾），标志位也不被读取。

跳板逐条判断：`mov w8,w0`；`cmp w8,#2`；`b.eq` 到 `mov w8,#1`；`cmp w8,#3`；`b.ne` 到存储；`mov w8,#0`；`b` 到存储；`mov w8,#1`；`str w8,[x19,#0x378]`；`b 0x40F4101C`。映射是 0 到 0、1 到 1、2 到 1、3 到 0，其它值原样存入。它改写 w8、NZCV 和 [x19+0x378]，不改 w0、x19、x30、SP。w8 和 NZCV 都是调用方保存的，收尾又从栈恢复 x19、x20、x30。

差分仿真（`e13_emu_nraw.py`，输出在 `emu.a1.nraw.txt`）。起点 0x40F3D7FC，终点收尾的 `ret`，0x41012C84 用桩返回 DS 值，取 0 到 7、0x7FFFFFFF、0x80000000、0xFFFFFFFF、0x12345678，各 6 个种子，共 72 个场景，零不一致。差异只有 x8、NZCV 和 [x19+0x378]（映射后的值），其余寄存器、栈、SP 和返回地址一致。

与上游对照（refs/NikonFirmwarePatch，25fefa1e，v0.5.1，z8opengate/quality.py）：

- `SITES['derived_update']` 是 (1089726348, …, 'str w0,[x19,#0x378]: normalize the capture snapshot single-item update for 05001261h')，1089726348 就是 0x40F3E78C。`DERIVED` 的映射是 {'0': 0, '1': 1, '2': 1, '3': 0}，批量路径 '40F38EA8 -> 41012CF0'，单项路径 '40F3E78C'。
- quality.py 第 479 到 490 行的 derived_update 代码块与跳板的 10 条指令逐条对应。r32 底座把这个处理器放在 0x40951510，末条 `b 0x40F3E790`；跳板是它的逐字节拷贝，只有末条重编码到 blob 出口 0x40F4101C。
- 批量处理器 0x409514D8（对应 `derived_snapshot`）仍在 AIO 里，被 0x40F38EA8 调用，调用点和处理器都与底座相同。单项处理器 0x40951510 在 AIO 里没有分支引用，成为死代码。

本节没有独立问题；死代码记入 AUDIT-A-09。

### 4.5 chain（0x4032E130 链头与 32 字节链跳板）

地址表：

| 项目 | VA | 说明 |
|---|---|---|
| 链头 | 0x4032E130 | 原厂 `movz x9,#0xac48`，底座 `b 0x401EC618`，AIO `b 0x44F6D0F8` |
| 原厂第二条 | 0x4032E134 | `movz x8,#0xcd5c`，三份镜像相同 |
| card-wav 桩 | 0x44F6D0F8 到 0x44F6D10F | 区间判断、重放、`b 0x40A32040` |
| spaf 入口 | 0x40A32040 | 序言 0x30 字节，`bl 0x40A324CC` 分类器，命中走收尾，落空 `b 0x40A35000` |
| 链跳板 | 0x40A35000 到 0x40A3501F | 8 条，末条 `b 0x401EC618` |
| fenestra 处理器 | 0x401EC618 | r32 底座原有 |
| fenestra 落空落点 | 0x401FDD80 | `movz x9,#0xac48`、`b 0x4032E134` |

原厂上下文。0x4032E130 是一个无栈叶子函数的入口，签名是 (w0 索引，w1 id，x2 指针出参，x3 长度出参)，只用 x8、x9、x10，`ret` 结束。它属于一族开头为 `movz x9,#0xac48` 或 `mov x8,#0xcd5c` 的小函数。

链头与跳板：链头 `b` 的目标 0x44F6D0F8 已用自写解码确认。card-wav 桩先 `cmp w1,#0xfae`、`cmp w1,#0xfc3`，w1 在 [0xFAE, 0xFC3)（21 个 id）内跳 0x44F6EAA4，否则重放原厂 0x4032E130 的字 `movz x9,#0xac48` 并 `b 0x40A32040`。spaf 入口的落空分支 0x40A32068 原本是原厂 0x4032E134 的字（上游把原厂函数体复制在落空块里），现在换成 `b 0x40A35000`。链跳板做四条 `mov` 把 w21、w22、x20、x19 里保存的原参数放回 w0、w1、x2、x3，再按 spaf 序言的逆序弹出 x20/x19、x22/x21、x29/x30，SP 加 0x30，最后 `b 0x401EC618`。序言（`stp x29,x30,[sp,#-0x30]!`、`stp x22,x21,[sp,#0x10]`、`stp x20,x19,[sp,#0x20]`）与跳板的弹出逐项对应，x29 和 x30 也被恢复。fenestra 处理器落空时经 0x401FDD80 重放 0x4032E130 的原厂指令并回到 0x4032E134，原厂函数从第二条指令继续，x9 已装好 0xAC48。链跳板末条的目标与底座钩字目标相同，都是 0x401EC618。

9 条 UI message 查找分支（spaf 的 9 条 span「UI message3137 extended title lookup」）。逐条核对结果在 `chain-branches.a1.txt`：

| Hook 位 | stock 字 | AIO 分支目标 | 桩内判断 | 重放 | 回到 |
|---|---|---|---|---|---|
| 0x4032DB6C | mov x9,#0xcd5c | 0x40F4123C | `ldr w8,[x0]; cmp w8,#0xfad` | mov x9,#0xcd5c | 0x4032DB70 |
| 0x4032E19C | mov x8,#0xcd5c | 0x40F41294 | `cmp w1,#0xfad; b.ne` | mov x8,#0xcd5c | 0x4032E1A0 |
| 0x4032E258 | 同上 | 0x40F412A8 | 同上 | 同上 | 0x4032E25C |
| 0x4032E2A0 | 同上 | 0x40F412BC | 同上 | 同上 | 0x4032E2A4 |
| 0x4032E364 | 同上 | 0x40F412D0 | 同上 | 同上 | 0x4032E368 |
| 0x4032E458 | 同上 | 0x40F412E4 | 同上 | 同上 | 0x4032E45C |
| 0x4032E4B0 | 同上 | 0x40F412F8 | 同上 | 同上 | 0x4032E4B4 |
| 0x4032E554 | 同上 | 0x40F4130C | 同上 | 同上 | 0x4032E558 |
| 0x4032E618 | 同上 | 0x40F41320 | 同上 | 同上 | 0x4032E61C |

九条分支都是 `b`，偏移解码正确；每个桩重放的指令字等于该位的原厂字；返回目标都等于 Hook 位加 4。第一处（0x4032DB6C）形态不同：id 经 [x0] 读取，命中时跳到原厂叶子函数 0x4032DB54（返回 [0xA02F2AB70]），这是原厂代码里 `ret` 之后的一条函数入口。其余八处命中时把 w1 改成 0x70F 再走原厂查找。桩区的 cmp 立即数只有 0xFAD 和 0x8（后者属于 spaf 为链头写的处理器 0x40F41254），没有残留 0xC41。

三方 id 区间互斥：card-wav [0xFAE, 0xFC3)，spaf 0xFAD（恰在 card-wav 下界之下 1 个 id），fenestra 0x1F40 到 0x1F4A 和 0x1F50 到 0x1F6F，NikonFirmwarePatch 的上游区间 [0xC41, 0xCB2)，四者两两不重叠。card-wav 的 id 迁移触点（单元内 5 条指令加表区 1 个整字，都加了 0x35A）与 chain.py 的清单一致。

差分仿真（`e16_emu_chain.py`，输出在 `emu.a1.chain.txt`）：

- 全落空：17 个不属于任何区间的 id（含 0、1、0x70F、0xC41、0x1F3F、0x1F4B、0x1F6F、0xFAC、0xFAD 减 1、0xFC3、0xFFFF 之类边界），乘以 6 个索引和 3 个表长，共 306 个场景。原厂 F 用原厂镜像，合成链用 AIO 镜像，都执行到调用者的返回地址。全部通用寄存器（含 x9）、x2 和 x3 的输出、栈、SP 零不一致。经过的节点是 0x44F6D0F8、0x40A32040、0x40A324CC、0x40A32068、0x40A35000、0x401EC618、（第二区间先经 0x401B36A0）0x401FDD80、0x4032E134。
- 命中路径只核对到达节点、返回点和栈平衡：id 0xFAD 到 0x40A324CC 后返回；0xFAE、0xFB0、0xFC2 到 0x44F6EAA4 后返回；0x1F40、0x1F50 经完整链条到 0x40982674 或 0x401B36A0。六种情况 SP 都恢复到入口值。处理器的数据页是随机内容，所以命中处理的结果没有与预期比较。

与上游对照：r32 底座的钩字（`b 0x401EC618`）、fenestra 处理器的两段区间判断和落空落点 0x401FDD80 都在底座镜像里核对。spaf 入口的结构不变量（入口等于 core 加 0x40，加 0x20 是 `bl`，加 0x24 是 `cbnz`，加 0x28 原为原厂 0x4032E134 的字）在 AIO 的 core 里成立，其中加 0x28 按设计改成了跳链跳板。card-wav 桩的落空分支由指向 0x4032E134 改为指向 spaf 入口，单元内只有这一条分支指向 0x4032E134 的要求成立。

死代码：spaf 落空块里的原厂函数体拷贝 0x40A3206C 到 0x40A320B7，以及 spaf 为链头写的处理器 0x40F41254 到 0x40F41290，在 AIO 里都没有分支引用。记入 AUDIT-A-09。

本节问题：AUDIT-A-09（信息性）。

### 4.6 identity（五处身份写入）

地址与字节：

| 项目 | VA | 文件偏移 | 长度 | 原厂 | 底座 | AIO |
|---|---|---|---|---|---|---|
| 公开版本指令族 | 0x410129FC | 0xEB29FC | 12 | "03.11" | "04.17" | "05.01" |
| 运行时版本串 | 0x4164AA90 | 0x14EAA90 | 9 | "03.11.b0\0" | "04.17.p0\0" | "05.01.p1\0" |
| 尾部身份串 | 0x44F64954 | 0x4E04954 | 9 | "03.11.b0\0" | "04.17.p0\0" | "05.01.p1\0" |
| Build ID | 0x401FE060 | 0x9E060 | 4 | 0 | 0xB5D0BEF5 | 0xF9CAEA98 |
| 尾部横幅 | 0x44F70708 | 0x4E10708 | 13 | 无 | 无 | "Ver.05.01.p1\0" |

公开版本指令族：三条指令是 `mov w8,#<LE16(c0,c1)>`、`movk w8,#<LE16(c2,c3)>,lsl#16`、`mov w9,#c4`，之后的 `str w8,[sp,#0x20]` 和 `strh w9,[sp,#0x24]` 在栈上拼出 6 字节串 "VV.VV\0"（`strh` 写两个字节，高字节是 w9 的 0），传给 0x41015EC0(0x4700, 0xA, 串地址)。AIO 的三个字解码出 "05.01"，本组按公式独立拼字与镜像相同。

字符串边界：运行时版本串所在的整串是 "Ver.05.01.p1\0"（"Ver." 在 0x4164AA8C），后面紧跟另一条格式串 " %u/%u/%u %02u:%02u:%02u(UTC)\0"。尾部身份串是原厂长度镜像的最后 9 字节，"Ver." 在 0x44F64950，整串 "Ver.05.01.p1\0" 以 NUL 结束，恰好结束在原厂镜像末尾 0x44F6495D；AIO 在其后到追加表起点 0x44F64960 是 3 个 0 字节填充。尾部横幅是 AIO 镜像的最后 13 字节，以 NUL 结束。三处字符串内部没有 NUL，没有越界写入。

Build ID 独立重算：把 AIO 在文件偏移 0x9E060 的 4 字节清零后取 SHA-256，得 `98eacaf866fa2f26ba9e58db0eb6b29daae51077df0322c4ab3416b1b86d4177`；前 4 字节按小端是 0xF8CAEA98，与 0x01000000 相或得 0xF9CAEA98，等于镜像字，等于 `report.json` 的 build_id。对 r32 底座用同一公式重算得 0xB5D0BEF5，等于底座镜像字，说明公式实现在两份镜像上都成立。CRC16 邻域 0x410129D0 在原厂、底座、AIO 都是 `d2ffff17`。

残留旧版本串：原厂有第三处 "Ver.03.11.b0\0"，在文件偏移 0x4D1CB6F（VA 0x44E8CB6F），底座和 AIO 都没有改它。另外文件偏移 0x9C01A 的 "Ver.04.06" 三份镜像都有，是原厂自带。见 AUDIT-A-07。

本节问题：AUDIT-A-07。

## 5. idempotent 三条写入的字节来源

`idempotent.tsv` 里 spaf 的三条（`mask_literal_A` 0x40F41208 长 8、`mask_literal_B` 0x40F414F8 长 8、`toggle_hook` 0x40F414DC 长 4）的 old_hex 是上游补丁自己声明的原厂前像，new_hex 是上游补丁想要写入的值。合成器先写 span 再处理 patches，所以处理到这三条时，当前字节已经等于 new_hex，`decide()` 返回 idempotent，不再写入。

实际写入者是 spaf 的 span[23]（owner `spaf`，VA 0x40F3911C，长 41680，tag「Equivalent AF cache dispatcher compaction and new AF/UI support in reclaimed suffix」）。证据（`build/audit-exp-a1/e04_idempotent.py`）：

- 上游 `af0447-spans-lite.json` 的 span[23] 数据在偏移 0x80EC 和 0x83DC（对应 VA 0x40F41208 和 0x40F414F8）已经是 `049dd4030a000000`（0xA03D49D04），在偏移 0x83C0（VA 0x40F414DC）是 `c18bca17`（`b 0x401E43E0`，即换窗前 arena 加 0x3E0 的保存桩）。
- 合成器把 arena 从 0x401E4000 换窗到 0x40A33000 时，`relocate()` 把 span 数据里指向旧 arena 的分支重编码，0x40F414DC 变成 `c1c7eb17`（`b 0x40A333E0`）。AIO 该处实测就是这个字。
- 三条补丁的 old_hex（0x40F41208 的 `001d31110100e0f2` 等）是原厂同位的字节，与 AIO 当前值不同，与 new_hex 也不同；只有「当前值等于 new_hex」这一条判定成立。

结论：三条写入判为幂等是正确的，字节只由 span 写了一次，不存在双重写入或归属错误。上游 patches-lite.json 把它们保留为独立补丁是冗余声明，不影响结果。
## 6. 编码比对汇总

- 镜像里的 111 条跳板指令（spaf_defaults 48、cwburst 36、liveguard 9、nraw 10、chain 8），capstone 反汇编文本经 keystone 在同一地址重汇编，得到的指令字与镜像逐条相同，没有一条不同。逐条结果在各 `disasm.a1.*.txt` 的开头。
- 把源码和设计文档里的汇编文本用 keystone 独立汇编，再与镜像比较（`encoding.a1.txt`）：cwburst 跳板 A、B 的源码期望列表（cwburst.py 的 `_disasm_assert`）；spaf 三段入口按设计文档 4.2 节的汇编块代入寄存器；liveguard 跳板按 liveguard.py 的指令语义；nraw 末条 `b 0x40F4101C`；chain 跳板 8 条。全部相同。
- 直接调用工作区的生成函数（只读导入，`sys.dont_write_bytecode`）：cwburst 的 `_kind_gate_shim`、`_seq_end_shim` 和五个补丁字；spaf_defaults 的 `_entry` 和三个钩字；liveguard 和 nraw 在「该层应用之前」的镜像上重新 `derive_*`；identity 的 `pub_ver_words`、`compute_build_id`；chain 按 chain.py 第 5 步的构造重算。输出都与镜像字节相同。
- 不一致之处：没有。唯一的偏差是本组一次脚本调用把 identity 尾部横幅的地址参数传错，复查后（e21）确认 AIO 末 13 字节就是 `Ver.05.01.p1\0`。
- 说明：keystone 不参与这些跳板的生成。任务清单里的「keystone 汇编结果」在本项目里对应 Python 手工编码，本组按上面两层做了比对。

## 7. 寄存器、NZCV 与栈的破坏汇总

| Hook 点 | 跳板改写的寄存器 | 必须恢复的 | 是否恢复 | NZCV | Hook 点之后是否读 NZCV | 栈 |
|---|---|---|---|---|---|---|
| 0x40F411E8（spaf 门控） | w9、w11、w12 | 无（三者门后先写后读；基址 x14 不动） | 不需要 | 改写 | 否（0x40F411F0 先 `cmp`） | 不动 |
| 0x40F413B0（spaf 菜单绘制） | w10、w11、w12 | 无（基址 x9 不动） | 不需要 | 重放 `cmp` 重新设置 | 是（`b.ne`），由重放提供 | 不动 |
| 0x40F41468（spaf 菜单切换） | w9、w10、w11 | 无（基址 x21 不动） | 不需要 | 重放 `cmp` 重新设置 | 是（`b.ne`），由重放提供 | 不动 |
| 0x44F6C3D8（cwburst 门 1） | x8、x9、x10 | 无（门后五个出口都先写） | 不需要 | 改写 | 是（`b.ne`），由重放的 `cmp x8,#6` 提供 | 不动 |
| 0x44F6C44C（cwburst 门 2） | x8、x9、x10 | 无 | 不需要 | 同上 | 同上 | 不动 |
| 0x40F9D06C（cwburst 序列收尾） | x9、x10 | 无（两个调用者不持有） | 不需要 | 不改写 | 否 | 不动 |
| 0x44F6C330（liveguard） | x0、x30、x8、x9、x10 | x0（立即恢复）、x30（收尾弹栈）、x19 到 x29（被调用函数按约定保存） | 是 | 改写 | 否（0x44F6C344 先 `cmp`） | 下压 0x10 后弹回，最深再下压 0x60 |
| 0x40F3D814（nraw） | w8 | 无（收尾不读） | 不需要 | 改写 | 否 | 不动 |
| 0x4032E130（chain 链头） | 由链上各方保存和恢复 | w0 到 x3、x19 到 x23、x29、x30、SP | 是（链跳板按 spaf 序言逆序弹出） | 落空路径上原厂函数自己重新设置 | 落空路径最终回到原厂 0x4032E134，结果与原厂一致 | 落空路径 SP 回到入口值 |

九处都不在中断或异常处理路径上（按调用链判断，见 4.1 节的说明）。

## 8. 与上游对照汇总

| 上游 | 引用提交 | 对照项 | 结论 |
|---|---|---|---|
| refs/z8-card-wav | 2e3fdebc（v0.1.1） | 两道 kind 门、槽 kind 常量传播、m2_cxx_stop 释放体、帧级 stop 钩位 | 与 cwburst.py 的记录一致；上游只认 kind 6 是项目已证实的缺陷，本组仿真复现；adapter.c 第 178 行注释地址是 Z9 的 |
| refs/fenestra-z8 | c027a6b6（V71.7-r32） | wanted() 0x4019FB10 的条件和地址、runtime()、分派钩 0x40E30E3C、处理器 0x401EC618 与落空落点 | 与 liveguard.py、chain.py 的记录一致 |
| refs/NikonFirmwarePatch | 25fefa1e（v0.5.1） | quality.py 的 derived_update 处理器、DERIVED 映射、批量路径 | 与 nraw 跳板逐条一致 |
| refs/z8-single-point-subject-detection | f1f6ac97（v36-lite） | 三处掩码读取点、两个字面量、位表、存储结构 | 读取点和位表一致；上游文档对存储结构的描述不正确（AUDIT-A-08） |

## 9. 问题条目

### AUDIT-A-01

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

### AUDIT-A-04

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

## 10. 未验证事项

1. 异常路径排除：没有定位 VBAR_EL1 的运行时取值，「Hook 函数不在中断或异常路径」只按调用链判断。
2. AUDIT-A-02：原厂 DS 引擎在运行期写银行 1 存储的全部路径（设置载入、银行操作、固件升级后首次启动）；首次开机时该块的 RAM 内容按全 0 处理是沿用项目的真机观察，本组没有复核。
3. 数据块跨断电的保存和恢复：只核对了序列化表记录，没有在真机或 QEMU 上跑关机开机的循环。
4. 原厂 type 到 kind 两张 RAM 表的取值（{6,13,17,21,25} 和 {0,10,14,18,22}）：来自项目文档的 QEMU 取证，本组没有重跑 QEMU。
5. cwburst 的真机表现：尾段补播时机、异常退出下的状态机走向、连拍进行中 Live 状态改变的组合。本组只做了 m2_api 和序列收尾函数的仿真，没有仿真 m2_notice_slot、m2_composite 和原厂状态机之间的时序。
6. liveguard 的时序窗口（AUDIT-A-05）。
7. chain 命中路径（spaf、card-wav、fenestra 处理器）的执行结果：处理器数据页是随机内容，只核对了到达节点、返回点和栈平衡；只有全落空路径与原厂做了逐位比较。
8. fenestra r17 与 r31 之间 wanted() 后移 8 字节的说法：只核对了 r32 底座的 0x4019FB10。
9. 第三处版本串 "Ver.03.11.b0" 是否被显示（AUDIT-A-07）。
10. spaf 首次初始化的多核并发（AUDIT-A-06）：只做了逻辑分析。

## 11. 跨模块依赖

- compose.py（WP-B）：跳板地址写死在各模块里，换窗结果 core 0x40A32000、arena 0x40A33000、链跳板 0x40A35000 由 compose 选择；`assert_shim_window` 保证四个硬编码跳板落在窗内且高于 arena。启动拷贝终点 0x40C00000（0x41184D8C 处的 movz/movk 拼出，本组独立解码）高于最高跳板地址 0x40A382B8。
- rules/reconciliation.json（WP-B）：9 个 Hook 位里 0x44F6C3D8、0x44F6C44C、0x44F6C454、0x40F9D00C 与 card-wav 构成受制裁多写者，0x40F3D814 与 spaf blob 共用挂载点，0x4032E130 由链管辖；对账条目的正确性由 WP-B 核对。
- extbank.py：arena 保存桩 0x40A333E0 的 acquire 调用已被替换为 `mov x0,xzr`（0x40A33420），spaf_defaults 关于「掩码随设置块保存」的说法依赖这一处理。
- harvest/spaf.py 与 relocate.py：span[23] 里指向旧 arena 的分支由 relocate 重编码，idempotent 的 `toggle_hook` 一条就是这一步的结果。
- menus.py 的 id 迁移：spaf id 从 0xC41 迁到 0xFAD，涉及 4.5 节的 9 个桩和 span[27] 里的两个字（0x4327A15C、0x4327A60C）。A1 核对了 9 个桩的偏移和立即数，没有核对迁移规则的选 id 逻辑（WP-A 的 menus 部分）。
- models（pcnnp、qdata，WP-D）：写入区间 0x41D10E30 到 0x42728276，与 A1 的全部位点不重叠。
- smoke.py（WP-J）：探针位点包含 0x40A37000、0x40A38000 等跳板地址，z8-qemu 冒烟由 WP-J 执行。

## 12. 证据文件清单（docs/review/audit-evidence/）

| 文件 | 内容 |
|---|---|
| disasm.a1.spaf_defaults.txt | 跳板逐条编码比对、llvm-objdump、原厂和合成 MAIN 的上下文、arena 保存桩 |
| disasm.a1.cwburst.txt | 三段跳板、m2_api 全函数、原厂 kind 生产者和收尾函数、两个调用者 |
| disasm.a1.liveguard.txt | 跳板、runtime()、wanted()、ui 调用链、card-wav 包装体 |
| disasm.a1.nraw.txt | 跳板、原厂单项更新点、底座两个处理器、blob 等价点、批量路径调用点 |
| disasm.a1.chain.txt | 链跳板、原厂函数族、9 个分支、card-wav 桩、spaf 入口、fenestra 处理器、blob 桩区 |
| disasm.a1.identity.txt | 公开版本指令族上下文、五处字节 |
| hook-decode.a1.txt | 9 个 Hook 字的自写解码结果（目标、B 或 BL、返回地址） |
| chain-branches.a1.txt | 9 条 UI message 分支的偏移、立即数、重放字、返回点 |
| emu.a1.spaf_defaults.txt | e10 差分仿真输出（91 行） |
| emu.a1.cwburst.txt | e14 差分仿真输出（1584 加 36 个场景） |
| emu.a1.liveguard.txt | e15 差分仿真输出（195 个场景） |
| emu.a1.nraw.txt | e13 差分仿真输出（72 个场景） |
| emu.a1.chain.txt | e16 差分仿真输出（306 个落空场景加命中路径） |
| encoding.a1.txt | 位表核对、生成器输出与镜像比对、keystone 独立汇编比对 |
| identity.a1.txt | e17：五处写入、NUL 结尾、Build ID 独立重算、残留版本串 |
| ds-refs.a1.txt | 全镜像对 0xA03D49D04 起存储的引用扫描 |
| registry.a1.tsv | 地址登记表 |

实验脚本在 build/audit-exp-a1/（e01 到 e23，common.py、sim.py、elfwrap.py 为共用工具）。

---

# A2 组审计报告：spaf 叠加层、菜单、扩展拍摄菜单库持久化、字符串 ID

目标提交 SHA：bb910332ce3c1de07455ee95c7489e95f5c188aa（基准 0e6bec1d602964cb2bbe11b15273f7b5775fd5b4）
审计时间：2026-12-15（工作延续到 2026-12-16 凌晨）
审计组：A2（spaf 叠加层、菜单、扩展拍摄菜单库持久化、字符串 ID；资深固件逆向工程师角色）
审计范围：build/audit-compose/applied.tsv 中 owner 为 spaf 的 49 条写入、skipped.tsv 的 45 条、idempotent.tsv 的 6 条；src/z8aio/extbank.py、menus.py、chain.py、relocate.py、audit/stringids.py、compose.py 里 spaf 相关的换窗逻辑；上游 refs/z8-single-point-subject-detection（f1f6ac9，v36-lite）的 data/ 与 tools/；其它组移交的四条跨模块线索。

被审计镜像（本组亲自计算 SHA-256）：

- 原厂 MAIN build/inputs/stock_main.bi：81807709 字节，2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853
- FENESTRA r32 底座 build/base-r32/main.main：81807709 字节，4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d
- 合成 MAIN build/aio/main.main：81856277 字节，8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6，Build ID 0xF9CAEA98
- 参照：本组按上游 tools/build_v36lite.py 的步骤在原厂上重建的 v36-lite 镜像，81807709 字节，84c9b6f66dcd33dacfe89fe98ca61249df79e88c8d6b01cbdab727ac73df493f，与上游写死的目标哈希相同。

术语：spaf 指上游 z8-single-point-subject-detection 的 v36-lite 叠加层。AF 块指 spaf 写在 0x40F3911C 到 0x40F433EC 的 41680 字节。core 与 arena 指 spaf 的两个二进制单元。底座指 FENESTRA r32。

## 1. 结论

本组范围内没有发现 P0 到 P2 的问题。共提出 6 条问题：P3 两条（AUDIT-A-10、AUDIT-A-11），P4 四条（AUDIT-A-12 到 AUDIT-A-15）。

1. spaf 的 49 条 applied 写入全部能对应到上游数据。其中 42 条与上游 v36-lite 在同一位置的字节完全相同，其余 7 条（AF 块、span[27]、span[29]、两个入口分支、两个单元）的差异都能归到三类有意变换：id 迁移、换窗重编码（含 chain 对 core 落空分支的重编码）、extbank 保存桩的作废。没有来历不明的字节。
2. AF 块的压缩部分与原厂等价。本组用差分仿真跑了 180623 个属性 id、每个 3 组随机内存状态，共 541869 次，对外调用序列、内存写入序列、x0 到 x7 和 SP 全部一致，原厂函数的 10420 个指令字全部执行到。39 张跳转表共 1448 个表项逐项做了差分仿真，也没有差异。
3. 门控函数、掩码写入、三个条件改写、菜单数据表和回调指针都逐项核对。门控在默认掩码下只在模式 1 和模式 2 上与原厂不同，这是 spaf 要加的功能。菜单的组表从 95 条扩到 96 条，表长够用，循环上界一致。
4. extbank 的根因定位成立：上游的 4 条 carrier 补丁确实改写了两条真实原厂设置（DS 0x0200054B 与 0x02001D76）的条目表字段。剔除之后两条条目与原厂逐字节相同，保存桩的 acquire 调用已被换成 mov x0, xzr，栈保持平衡。
5. skipped 的 45 条里，32 条直通桩在合成镜像里全部不可达，剔除它们不丢功能。其中 10 条界面等待与轮询桩是到原厂被调函数的纯跳板，另外 2 处位点是底座自己的钩子，保留底座是对的。
6. 字符串 id 0xFAD 在原厂和底座里没有任何代码使用，也不在字符串目录的定义范围内。spaf 在全部 10 个带 id 的文本查表函数入口都做了拦截，迁移后 spaf 写入范围内没有 0xC41 残留。
7. 四条跨模块线索的定性：AUDIT-C-13 已由 z8aio/nraw 在等价点恢复，没有遗漏调用点；0x403DB694 与 0x403AF53C 跳过之后菜单入口完整；实况照片落拍用原厂快门音是有意设计，已有文档；AUDIT-B-01 的 3 个交集处置正确。

两条 P3 都是「当前没有触发路径，但结构上有风险」的问题：spaf 的生产者垫片用固定 RAM 地址做前置条件，在 r32 底座上是否成立没有验证；id 0xFAD 落在字符串目录之外，正确性完全依赖 10 个拦截点。

## 2. spaf 层的来源与变换链（核查项 1）

### 2.1 上游数据与本组的重建

上游 data/ 目录提供 39 个 span、33 个钩子字、26 条补丁、core_lite.bin（1552 字节）和 arena_v35.bin（7600 字节）。本组按 tools/build_v36lite.py 的步骤在原厂上重建，得到的哈希与上游写死的 84c9b6f6… 相同（e01）。这份重建镜像作为后文「上游同位字节」的参照。

### 2.2 变换链

compose.py 第 1 步对 spaf 层依次做六件事，顺序如下。

1. harvest：读入上游数据，span 的 old 字段取原厂同位字节。
2. id 迁移：3137（0xC41）改成 0xFAD，共 18 个触点。
3. 选窗与换窗：core 从 0x401A0000 搬到 0x40A32000，arena 从 0x401E4000 搬到 0x40A33000。
4. 剔除 32 条直通桩钩子。
5. 剔除 4 条 carrier 补丁。
6. 把保存桩里的 acquire 调用换成 mov x0, xzr。

之后 spaf 层按 spans、patches、hooks 的顺序经对账器落地。需要说明一点：applied.tsv 里 span 的 old_hex 是原厂字节，不是底座字节。spaf 的 applied 范围内底座与原厂不同的字节只有 4 个，在 0x40F3E78C 到 0x40F3E790（e03），由对账条目 R7 处理。

### 2.3 49 条 applied 写入与上游数据的对应

本组逐条把 49 条写入的 new_hex 与上游同位字节比较（e02、e03），结果如下。

| 类别 | 条数 | 来源 | 与上游同位字节 |
|---|---|---|---|
| UI message 查找分支 | 9 | span[0]、span[2] 到 span[9] | 相同 |
| 自定义菜单入口跳过两处隐藏块 | 2 | span[10]、span[11] | 相同 |
| 组表指针、组表条数 | 3 | span[12]、span[13]、span[16] | 相同 |
| 刷新跳过旧值块 | 1 | span[17] | 相同 |
| 元数据表指针两处、索引上界两处 | 4 | span[18] 到 span[21] | 相同 |
| 门控分支 | 1 | span[22] | 相同 |
| 下游类型过滤掩码 | 1 | span[24]，与补丁 mask_40FDBC7C 同值 | 相同 |
| 菜单数据与回调指针 | 7 | span[30] 到 span[36] | 相同 |
| 跳转表重定向 | 1 | span[37]，11584 字节 | 相同 |
| 掩码写入 | 10 | patches-lite.json 的 10 条 mask | 相同 |
| 条件与逻辑改写 | 3 | cond_branch、logical_imm、naturalize | 相同 |
| AF 块 | 1 | span[23]，41680 字节 | 差 22 字节 |
| 复选框页数据 | 1 | span[27]，5564 字节 | 差 4 字节 |
| custom96 行表 | 1 | span[29]，4224 字节 | 差 8 字节 |
| 两个入口分支 | 2 | entry_S2_dualbox_E、entry_S1_producer | 目标重编码 |
| 单元 | 2 | core_lite.bin、arena_v35.bin | 见 2.4 |

合计 49 条，其中 42 条与上游同位字节相同。每条写入的最终字节都与 build/aio/main.main 核对过。AF 块被后写者改写 16 字节（z8aio/nraw 4 字节、z8aio/spaf_defaults 12 字节），这是设计内的后写，见 3.5 节。

差异的归因如下（e03）。

- AF 块 22 字节：10 条 cmp 指令的 imm12 从 0xC41 改成 0xFAD（每条 2 字节，共 20 字节），加上 0x40F414DC 的分支因换窗重编码（2 字节，目标从 0x401E43E0 变成 0x40A333E0）。
- span[27] 4 字节：0x4327A15C 与 0x4327A60C 两个整字从 0xC41 改成 0xFAD。
- span[29] 8 字节：行表第 17 行与第 95 行各有两个整字从 0xC41 改成 0xFAD。
- entry_S2_dualbox_E：上游 b 0x401E5D50，合成镜像 b 0x40A34D50，等于 arena 新基址加 0x1D50。
- entry_S1_producer：上游 bl 0x401E4000，合成镜像 bl 0x40A33000，等于 arena 新基址。

id 迁移的 18 个触点是：AF 块内 10 条 cmp、span[27] 两个整字、span[29] 四个整字、core 内 1 条 cmp 与 1 个整字。合成 MAIN 的 spaf 写入范围内，4 字节 0xC41 的出现次数是 0，cmp #0xC41 的出现次数是 0（e21）。

### 2.4 换窗重编码的独立核对

本组把合成镜像里的两个单元与上游 core_lite.bin、arena_v35.bin 逐字比较（e11）。

core 有 3 个字不同：

- 加 0x68：原为 0x4032E134 的原厂字 mov x8, #0xcd5c，现为 b 0x40A35000（chain 的落空重编码）。
- 加 0x4D8：cmp w1, #0xc41 改成 cmp w1, #0xfad。
- 加 0x5CC：字面量 0xC41 改成 0xFAD。

core 里 2 条 ADRP 指向单元自己的页面 0x40A32000，4 条 ADR 指向单元内的 0x40A32578 与 0x40A325D4。换窗前后单元都按 0x1000 对齐，这些 PC 相对引用仍然正确。core 里唯一的字面量装载读的是原厂地址 0x40D60ED8。

arena 有 40 个字不同：39 个是 b 或 bl 的重编码，目标地址不变（例如 0x40E236B0、0x4050A5F8、0x4101438C、0x41014200、0x40F414F0）；1 个是加 0x424 的 bl 0x41014524 换成 mov x0, xzr。arena 里没有 ADRP、ADR，也没有字面量装载。

两份单元里都没有指向旧窗 [0x401A0000, 0x401A0610) 或 [0x401E4000, 0x401E5DB0) 的 movz/movk 常量或 32 位字面量。全镜像扫描：底座指向旧窗的 b 与 bl 是 615 处与 114 处，合成镜像多出 1 处，位于 0x426FAA60，在对焦模型载荷的数据里，是数据巧合。这些底座分支都在 FENESTRA 自己的代码段里（旧窗在 r32 底座里是 z8_display_lib 段与 .text 段的一部分），所以上游把单元放在 0x401A0000 与 0x401E4000 的做法在 r32 底座上不可行，换窗是必需的。

本组的结论与 B 组第 10 节一致，没有新发现。

## 3. 41680 字节 AF 块的等价性与改写上下文（核查项 2）

### 3.1 原厂函数与合成后的布局

原厂在 [0x40F3911C, 0x40F433EC) 是一个函数，共 10420 个指令字。它是属性读取分派器，入口保存 x20、x19、x30，栈帧 0x20 字节，签名是（w0 属性号，x1、x2、x3 三个状态对象）。原厂代码调用它的位置只有 3 处：0x40ED3B90 的 b、0x40ED3C4C 的 bl，以及循环包装函数 0x40F433EC 在 0x40F43420 的 bl。包装函数又被 0x40ED3BC4 和 0x40ED3CCC 两处尾调。三处调用在原厂、底座、合成镜像里相同（e10）。

合成镜像里这块区域的布局如下（newcode.dis）：

- [0x40F3911C, 0x40F41028)：压缩后的原厂函数，出口在 0x40F4101C。
- 0x40F41028：8 字节字面量，值 0xA02A616B0。
- [0x40F41100, 0x40F4164C)：spaf 新代码，含门控函数、菜单绘制与切换函数、9 个 UI message 桩、刷新包装。
- [0x40F4164C, 0x40F433EC)：全部是 nop。

入口指令逐字相同。出口的收尾指令相同（ldp x19, x30, [sp, #0x10]；ldr x20, [sp], #0x20；ret），只是地址从 0x40F433E0 搬到 0x40F4101C。合成镜像里没有任何分支指向旧出口 0x40F433E0。

### 3.2 对外调用

本组统计了块内全部对外 b 与 bl（e04）。原厂与合成镜像的对外调用多集相同：bl 0x40F23244 共 97 处，bl 0x41012C84 共 763 处，尾调 b 0x41012D68 共 1 处。合成镜像多出的对外分支全部来自新代码与后写者：bl 0x40EC4E08（新代码 0x40F41210，1 处），b 0x40F18DFC（门控尾调），9 个桩回到 0x4032E134 到 0x4032E61C 的返回分支，以及指向 0x40A333E0、0x40A36000、0x40A38000、0x40A38040、0x40A38080 的跳板分支。

新代码调用的原厂函数里，只有 0x403F645C 的入口在合成镜像里与原厂不同：底座把它改成 b 0x40B62000（FENESTRA 的 C64 代码搬迁）。其余被调函数入口的 0x60 字节都与原厂相同，包括 0x40EC4E08、0x403B0048、0x403B2210、0x40511CE8、0x40518D90、0x4050A6F0、0x403F6254、0x403F17F0、0x4050A5F8、0x403AF870、0x403B1ED0、0x403EB4D4。这一条记入跨模块依赖。

### 3.3 39 张跳转表

原厂函数里有 39 处 br 跳转表，基址都是 RAM 地址，落在初始化数据段的 RAM 别名里（e09）。本组从原厂代码提取每张表的基址与上界，结论如下。

- 38 张表在原位重定向（span[37]）。表项数等于上界加 1，共 1443 项，合成镜像里每一项都落在压缩后的代码区 [0x40F3911C, 0x40F41028) 或出口 0x40F4101C。
- 第 39 张表在 RAM 0xA02A60668，5 项。它的 ROM 初值位置 0x44ECB668 被 span[37] 改写成 {ZAF1, 0x5F0, 0x6F0, 0} 模板，所以上游把这 5 项搬到 ROM 0x4327A9C0（span[27] 内），并把 0x40F3A8D0 处的基址常量改成 0x4327A9C0。原厂代码对 RAM 0xA02A60668 的引用只有这一处，合成镜像里没有任何代码再读这个地址。
- 原厂镜像里指向这个函数的 8 字节对齐 64 位字恰好 1448 个，全部在 0x44EC94B0 到 0x44ECC1E8，就是这 39 张表。没有其它数据指针指向函数内部。按 4 字节对齐但不按 8 字节对齐的 64 位字里，指向函数区的个数是 0。9 个落在函数区的 32 位奇对齐字都在压缩数据或资源数据里，上下文是数据（e10）。
- 每张表的 RAM 基址在原厂代码里只被引用 1 次，都是本函数里的那一处，所以这些表是本函数私有的，重定向不影响别的代码。
- 原厂代码里从函数外部分支进函数区的位置就是 3.1 节列的 3 处调用。扫描到的其它 23 处「分支」都在 0x41700000 之后的资源数据里，是数据巧合。

### 3.4 差分仿真

本组写了 e05_blobdiff.py。做法是把原厂函数和合成镜像同址函数分别放进 unicorn，给相同的属性号、相同的随机寄存器、相同的随机内存，把三个外部被调函数（0x40F23244、0x41012C84、0x40EC4E08）替换成按参数散列返回定值的桩，0x41012D68 记录后停止。每次运行比较对外调用序列、内存写入序列、x0 到 x7、SP 和错误。

属性号集合的构造方法：从原厂函数提取全部比较常量（181 个）与「减基址再比上界」的区间（39 个），取常量前后各一个值、区间内全部值，加上 0x40000000 起的稠密区、各属性域的稠密区与步进采样，共 180623 个。每个属性号跑 3 组内存状态。

结果（e05_out.txt）：

- 运行 541869 次，硬差异 0 次，错误 0 次。原厂侧对外调用 2787 次，内存写入 1628187 次，尾调 207 次。
- 原厂函数 10420 个指令字全部执行到，860 个 bl 位点全部被调用过。
- 软差异只有两类寄存器残值：x8 里残留的跳转表目标或出口地址（原厂 0x40F433E0，合成 0x40F4101C），共 1917 次；x9 里残留的跳转表基址（原厂 0xA02A60668，合成 0x4327A9C0），共 12 次。两者都是 br 之前的临时值，后续代码先写后读。

脚本输出里「指令覆盖率 41680/10420 = 400%」一行是本组脚本的单位标注错误：集合里记的是字节地址，41680 等于 10420 乘 4，实际覆盖率是 100%。

另外对 39 张表的 1448 个表项做了逐项差分（e09）：原厂从表项地址起跑，合成镜像从对应表项地址起跑，相同的随机状态，各 2 组，共 2896 次运行，硬差异 0 次，软差异 2 次（寄存器残值）。

本组的结论：压缩后的代码对函数能到达的全部属性号与原厂等价。有意改变只有一处，就是 3.3 节说的那张表的基址换了位置。

### 3.5 块内被后续改写的 16 个字节

| 地址 | 原指令（spaf 落地后） | 现指令 | 所在函数与上下文 | 改写者 |
|---|---|---|---|---|
| 0x40F3D814 | str w0, [x19, #0x378] | b 0x40A36000 | 压缩后的原厂 case 块 0x40F3D7FC：读 DS 条目 0x05001261，下一条是 b 0x40F4101C | z8aio/nraw |
| 0x40F411E8 | ldr w9, [x14, #4] | b 0x40A38000 | 门控函数 0x40F41100 的末尾：前一条 ldr x14, =0xA03D49D04，之后 ldr w12, [x14, #8]、csel、tst、csel、b 0x40F18DFC | z8aio/spaf_defaults |
| 0x40F413B0 | cmp w8, #0x1ab | b 0x40A38040 | 菜单绘制 0x40F41394：前一条 ldrh w8, [x19, #2] 读页号，之后 b.ne 0x40F413CC | z8aio/spaf_defaults |
| 0x40F41468 | cmp w8, #0x1b1 | b 0x40A38080 | 菜单切换 0x40F4143C：前一条 ldrh w8, [x19, #2]，之后 b.ne 0x40F41488 | z8aio/spaf_defaults |

四处指令的替换方式、寄存器保存和标志位重放由 A1 组逐条核过（A1 报告 4.1 与 4.4 节）。本组补充核对了两点。第一，0x40F3D814 是原厂 0x40F3E78C 的等价点：原厂在该处读 DS 0x05001261 后执行 str w0, [x19, #0x378]，压缩后同一序列（同样的 DS 号、x1 等于 0xA02A616B0、w2 等于 0x886）落在 0x40F3D7FC 到 0x40F3D818。差分仿真里到达这个 case 块的属性号结果与原厂一致。第二，nraw 跳板的出口 0x40F4101C 就是这个 case 块原来的出口，跳过的一条指令只是 b 0x40F4101C。

### 3.6 新代码引用的数据

本组把新代码 [0x40F41100, 0x40F4164C) 的全部数据引用列出来，逐个在合成镜像里核对。

| 引用 | 位置 | 合成镜像里的值 | 说明 |
|---|---|---|---|
| 字面量 | 0x40F41028 | 0xA02A616B0 | 压缩代码和新代码共用，原厂同位是两条指令，值与原厂代码里的常量一致 |
| 字面量 | 0x40F41208 | 0xA03D49D04 | 掩码块基址，A1 已核对 |
| 字面量 | 0x40F414F8 | 0xA03D49D04 | 同上 |
| 字面量 | 0x40F41500 | 0x4327A528 | 照片 10 个开关位 {1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x400} |
| 字面量 | 0x40F41508 | 0x4327A500 | 照片 10 个行名 id {0x350E, 0x350A, 0x350B, 0x350C, 0x3507, 0x3508, 0x35B1, 0x35B2, 0x350D, 0x3509} |
| 字面量 | 0x40F41510 | 0x4327A92C | 视频 7 个开关位 {1, 0x10, 0x20, 0x40, 0x80, 0x200, 0x400} |
| 字面量 | 0x40F41518 | 0x4327A910 | 视频 7 个行名 id {0x3510, 0x3511, 0x3512, 0x35B3, 0x35B4, 0x3513, 0x3514} |
| ADRP+ADD | 0x40F41264、0x40F41274 | 0x4327AA00、0x4327AA40 | 标题串，英文 0x40 字节、中文 0x14 字节，在不可达的处理器 0x40F41254 里 |
| movz/movk | 0x40F413E4 | 0xA032F9B70，再加 0x94 | 复选框数组 0xA032F9C04，运行时 RAM |
| 调用 | 0x40F41230 | bl 0x40EC4E08 | 参数 w0 等于 1、x1 指向 {0x400021F6}、w2 等于 0；被调函数与原厂相同 |
| 调用 | 0x40F4134C、0x40F41374 | blr 0x403B0048 | 参数 w1 等于 0x350E 与 0x3510；被调函数与原厂相同 |
| 调用 | 0x40F41428 | blr 0x40511CE8 | 绘制函数；被调函数与原厂相同 |
| 调用 | 0x40F41534 | blr 0x40518D90 | 刷新包装先调原厂；被调函数与原厂相同 |
| 调用 | 0x40F41560、0x40F415A8、0x40F415D8、0x40F41620 | blr 0x4050A6F0 | 按行 id 找对象；被调函数与原厂相同 |
| 调用 | 0x40F41578、0x40F415F0 | blr 0x403F645C | 设字形；底座已把入口改指 0x40B62000 |
| 调用 | 0x40F41590、0x40F41608 | blr 0x403F6254 | 设数值；被调函数与原厂相同 |
| 调用 | 0x40F415C0、0x40F41638 | blr 0x403F17F0 | 清数值；被调函数与原厂相同 |
| 跳转 | 0x40F414DC | b 0x40A333E0 | 切换保存桩，在 arena 内 |

这些被调函数的原厂版本就是 spaf 上游在原厂 3.11 上测试时调用的版本。合成镜像里它们的入口除了 0x403F645C 之外都没有变。

### 3.7 门控函数与原厂的对照

0x40F18DDC 原来是 cmp w8, #0x13，spaf 把它换成 b 0x40F41100。原厂从 0x40F18DDC 到 0x40F18DFC 这段代码按 w0（对焦模式号）和掩码 0x3058 决定 w11（有效类型），模式 5 只在照片模式放行，模式 0xB 只在视频模式放行，其余按位掩码。本组做了差分仿真（e12）：原厂从 0x40F18DDC 跑到 0x40F18DFC，合成镜像从同一地址跑到同一地址，w0 取 0 到 0xF，w24 取 0、1、2，掩码块设不同状态。

- 掩码为默认全开 {0x5FF, 0x6F1} 时，与原厂不同的只有模式 1（照片与视频都从 0 变成 w10）和模式 2 的照片路径（结果取决于 [sp+0xA4]、[x20+0xAC4]、[x26+0xD8] 三个值）。其余 13 个模式的结果与原厂逐项相同。
- 掩码为全 0 且标记为 ZAF2 时，所有模式都得到 0，包括原厂恒放行的 3、4、5、6、0xC、0xD。这是复选框关闭后的预期结果。
- 逐位关闭测试：去掉某一位，只有对应模式变成 0，其余不变。位与模式的对应是：位 0 对应模式 1，位 1 与位 2 对应模式 2，位 4 对应 3，位 5 对应 4，位 6 对应 0xC，位 7 对应 0xD，位 8 对应 5，位 9 对应 0xB，位 10 对应 6。
- 新门控改写了 w8、w9、w12、x14。本组用到达定义分析（e13）从 0x40F18DFC 出发在原厂代码上追踪这四个寄存器，没有发现先读后写的位置。函数在 0x40F18DFC 之后只有两条路：调用 0x40ED3E24 后返回，或直接走到收尾。


## 4. 9 条 UI message 查找分支与文本查找函数（核查项 3）

### 4.1 文本查找函数族的结构

原厂在 0x4032DAxx 到 0x4032E6xx 有一组按 id 取文本的函数（e22）。它们的共同点是从 RAM 0xA0281CD5C 读「最大 id」，ROM 初值是 0xFFFF。全镜像读取这个地址的代码位置共 11 处（stock 的 movz/movk 扫描，e21 前的 a2scan）：

- 0x4032DAD0：不是查表，是设置函数。w0 等于 0 时写 0xA0281CD58，等于 1 时写 0xA0281CD5C。
- 0x4032DB6C：函数 G，入口，签名是（x0 指向 id）。
- 0x4032E130：函数 F，入口，签名是（w0 语言号，w1 id，x2 指针出参，x3 长度出参）。
- 0x4032E19C、0x4032E258、0x4032E2A0、0x4032E364、0x4032E458、0x4032E4B0、0x4032E554、0x4032E618：8 个变体函数的入口。每个地址的前一个字都是 ret，首条指令都是 mov x8, #0xcd5c。

所以带 id 的查表函数入口一共 10 个，spaf 在 10 个上都挂了桩。唯一没挂桩的 0x4032DAD0 不是查表。

各函数的调用者（原厂，e22）：F 被 0x4032B5DC 与 0x4032B72C 调用；G 被 0x4032B5CC 与 0x4032B714 调用；变体 0x4032E19C 被 0x4032B568、0x4032B578、0x4032B748 调用；0x4032E258 被 0x4032B79C；0x4032E2A0 被 0x4032B758、0x4032B76C；0x4032E364 被 0x4032B788；0x4032E458 被 0x4032B814；0x4032E4B0 被 0x4032B804；0x4032E554 被 0x4032B7D0；0x4032E618 被 0x4032B7B8 与 0x4032D5C0。这些调用者都在 0x4032B5A4 起的分派函数族里，这个族按 w1 的种类（2、3、4）选择不同的取文本方式。

### 4.2 9 条分支逐条核对

| Hook 位 | 原始指令（原厂与底座相同） | 合成镜像分支目标 | 桩内逻辑 | 重放 | 回到 |
|---|---|---|---|---|---|
| 0x4032DB6C | mov x9, #0xcd5c | 0x40F4123C | ldr w8, [x0]；cmp w8, #0xFAD；不等则继续 | mov x9, #0xcd5c | 0x4032DB70 |
| 0x4032E19C | mov x8, #0xcd5c | 0x40F41294 | cmp w1, #0xFAD；不等则继续；相等则 w1 = 0x70F | mov x8, #0xcd5c | 0x4032E1A0 |
| 0x4032E258 | 同上 | 0x40F412A8 | 同上 | 同上 | 0x4032E25C |
| 0x4032E2A0 | 同上 | 0x40F412BC | 同上 | 同上 | 0x4032E2A4 |
| 0x4032E364 | 同上 | 0x40F412D0 | 同上 | 同上 | 0x4032E368 |
| 0x4032E458 | 同上 | 0x40F412E4 | 同上 | 同上 | 0x4032E45C |
| 0x4032E4B0 | 同上 | 0x40F412F8 | 同上 | 同上 | 0x4032E4B4 |
| 0x4032E554 | 同上 | 0x40F4130C | 同上 | 同上 | 0x4032E558 |
| 0x4032E618 | 同上 | 0x40F41320 | 同上 | 同上 | 0x4032E61C |

九条都是 b 指令，偏移解码正确；桩区的 cmp 立即数只有 0xFAD、0x8（不可达处理器 0x40F41254 里的）和 0x1AB、0x1B1（菜单函数的页号比较）；没有 0xC41 残留（e03、e21）。这部分与 A1 报告 4.5 节一致。

### 4.3 语义判断

G 的桩：id 等于 0xFAD 时跳到 0x4032DB54，那里是「读 [0xA02F2AB70] 并返回」的小函数。原厂 G 在消息表里找不到 id 时走到 0x4032DC10 直接 ret，此时 w0 就是 0x4032DB98 装入的 [0xA02F2AB70]。所以桩对 0xFAD 的返回值等于原厂「找不到」时的返回值，区别只是省掉了表扫描，也排除了原厂 G 在 id 不小于最大 id 时把 id 改写成 0 的那条路。G 的两个调用者：0x4032B5CC 处不用返回值；0x4032B714 处把返回值存进 [x20+0x40] 并在 w0 里返回。两处对 0xFAD 得到的都是原厂「找不到」的结果。

8 个变体的桩：id 等于 0xFAD 时把 w1 改成 0x70F 再走原厂代码。0x70F 是原厂已有的菜单项名，本组从语言目录解码得到：日语「被写体検出」，中文「拍摄对象侦测」（e23）。也就是说，凡是原厂按 id 查 secondary 信息（消息记录、分类字节等）的路径，spaf 的条目都借用「被写体検出」这一项的数据。这是上游有意的取舍。界面上实际显示的效果本组没有条件验证。

F 的链（0x4032E130）：原厂入口是 movz x9, #0xac48，底座改成 b 0x401EC618，合成镜像改成 b 0x44F6D0F8。顺序是 card-wav 桩（w1 在 [0xFAE, 0xFC3) 内处理，否则重放 movz x9, #0xac48 并 b 0x40A32040），spaf 入口（分类器 0x40A324CC：x2、x3 非空且 w1 等于 0xFAD 时 *x2 = 0x4327AA00、*x3 = 0x40，w0 等于 8 时改成 0x4327AA40 与 0x14，返回 1；w1 等于 0xC40 时返回空串；其余返回 0），落空时经 0x40A35000 恢复参数、弹出栈帧、b 0x401EC618。fenestra 处理器处理 [0x1F40, 0x1F4B) 与 [0x1F50, 0x1F70) 两个区间（本组从底座反汇编核对：cmp w8, #0xa 与 cmp w8, #0x1f），落空时经 0x401FDD80 重放 movz x9, #0xac48 并回到 0x4032E134。三个区间两两不重叠。

标题数据在 0x4327AA00：英文「Active subject detection options」占 0x40 字节，0x4327AA40 是中文「活动拍摄对象侦测选项」，声明长度 0x14 恰好是 10 个汉字的 20 字节，不含结尾 0。按长度使用的调用方没有问题；如果某个调用方按 0 结尾扫描，会继续读 0x4327AA54 起的原厂数据。这取决于调用方，未验证。

合成镜像里不可达的处理器 0x40F41254 与分类器返回同一组指针和长度，两者一致。

本组没有发现语义错误。可以改进的两点：所有语言号非 8 的界面都显示英文标题，包括日语界面；分类表字节检查对 0xFAD 是空检查。后者见第 10 节。

## 5. 菜单相关写入（核查项 4）

### 5.1 两个入口分支

entry_S2_dualbox_E（0x403852C4）：原厂 cmp w8, #0x13 换成 b 0x40A34D50。该位置有三个前驱：0x403852A8 的 b、0x403852B8 的 b 和 0x403852C0 的顺序落入，都经过这条分支。桩 96 字节（arena 加 0x1D50）：下压 0x20 字节栈保存 x9、x10、x11；当 w8 等于 0x11 或 0x13 且 [x23+0x48] 等于 1 时，把 w8 改成 6，把 [x23+0xA0] 与 [x23+0xA4] 写到 RAM 0xA03227884 与 0xA0322788C，执行 dmb ish；恢复 x9、x10、x11 后重放 cmp w8, #0x13，b 0x403852C8。栈保持 16 字节对齐，x30 不动，标志位由重放的 cmp 提供。本组核对到这里为止；[x23+0x48] 与 [x23+0xA0] 的含义沿用的是上游文档（单点描述符、屏幕坐标的 AF 框），没有独立逆向。

entry_S1_producer（0x40DFF688）：原厂 bl 0x40E236B0 换成 bl 0x40A33000。原厂里只有这一处调用 0x40E236B0。垫片 0x40A33000 到 0x40A33398 先做前置检查，再进入 Z9 切片：

- x0 必须在 [0xA037D68B8, 0xA037D9420) 内，x1 必须等于 0xA038FD9B0，x2 必须落在 [0x800000000, 0x1000000000) 或 [0xA0000000, 0xA0600000) 且 8 字节对齐。
- [0xA034F7998] 非空且小于 0x100000000，其 [加 0x9E0] 处的指针非空且小于 0x100000000，该对象的 [加 0x58] 必须是 1 或 0xC。
- 任何一条不满足就尾调原厂 0x40E236B0，此时 x0、x1、x2 没有被改过。四个尾调分支在 arena 加 0x35C、0x368、0x374、0x380。
- 满足时下压 0x870 字节栈，保存 x19 到 x26 与 x30，调用 0x40A33384 的字节拷贝与 Z9 切片 0x40A33500，恢复后 ret。栈帧 16 字节对齐，局部区最大用到 sp 加 0x86C，没有越界。

Z9 切片 6224 字节来自另一台机身的固件，本组没有参照物，它的语义未验证。前置检查里的地址见 AUDIT-A-10。

### 5.2 自定义菜单入口与组表

原厂 0x4051852C 起的一段先调 0x403AF870 按 id 0x33A5 找到条目，再调 0x403B1ED0 把它隐藏。0x40518548 起的一段对 id 0x31F6 的条目做一组与当前状态有关的处理，spaf 没有动它。0x405185D8 起的一段在 0x31F3 找得到且尚未隐藏时隐藏它。spaf 把 0x4051852C 改成 b 0x40518548（跳过隐藏 0x33A5），把 0x405185D8 改成 b 0x405185FC（跳过隐藏 0x31F3），于是这两个条目保持可见。0x4051AB04 起的一段（给 0x33A5 条目算旧值、新值并设字形）也被跳过，改由刷新包装 0x40F41520 在调用原厂 0x40518D90 之后补做。被跳过的三段在合成镜像里不可达。

组表：原厂 95 条记录在 0x42B0C5E4，每条 0x14 字节。spaf 把三处基址常量改成 0x43279778，把组表查找的条数从 0x5F 改成 0x60，把两个元数据查找的循环上界从 0x5E 改成 0x5F（e14）。

- 新表 96 条占 [0x43279778, 0x43279EF8)，在 span[27] 内，span[27] 末尾是 0x4327AA54。表长够用。
- 新表第 0 到 28 条、第 30 到 94 条与原厂相同。第 29 条由 {0x3E00, 0x33A5, 4, 0xF59, 0x48} 改成 {0x3E00, 0x33A5, 1, 0xD8B, 0x45}。第 95 条是新加的 {0x31F3, 0x31F3, 7, 0xD97, 0x4B}。第 29 条的 0xD8B 与 0x45、第 95 条的 0xD97 与 0x4B，正好是刷新包装 0x40F41520 里传给 0x403F645C 与 0x403F6254 的参数。
- 0x40518790 的查找把 0x60（96）作为 w1、0x14 作为记录长度传给 0x403EB4D4，之后的 umaddl 仍按 0x14 取记录。0x4052EE60 与 0x4052EEAC 两个循环在 w9 或 w8 等于 0x5F 时还执行一次，迭代 96 次，对应 96 条记录。三处上界与表长一致。
- 原厂里组出旧基址 0x42B0C5E4 的代码只有这三处（stock 与 base 各 3 处，aio 0 处），没有 64 位字面量指向旧表。旧表本身在合成镜像里与原厂相同。

### 5.3 custom96 行表与事件表

行表 0x43A99DD8 有 96 行，每行 44 字节；事件表 0x43A9AE58 有 96 个指针，每行一个。两表相邻，行表末尾就是事件表起点。描述符在 0x44D23528：{0x43A99C40, 0x43A99DD8, 0x43A9AE58, 0x2C4003A004C0060}，末字段低 16 位是 0x60，即 96 行。描述符在合成镜像里与原厂相同（e16）。

行表的变化（e15）：

- 第 17 行是新行：标题 id 0xFAD、条目 id 0x33A5、事件指针 0x43AD2AF0（原厂第 29 行的事件记录，原厂这一行是 0x33A5 条目自己的行）。
- 第 18 到 29 行是原厂第 17 到 28 行；第 30 到 33 行不变；第 34 到 94 行是原厂第 35 到 95 行。
- 第 95 行是新行：标题 id 0xFAD、条目 id 0x31F3、事件指针 0x43279498。
- 原厂第 29 行（0x33A5 的旧行）与第 34 行（标题 0x43A、条目 0x33F3 的占位行）在合成镜像里不再出现，腾出的两个位置给了第 17 行与第 95 行两个新行。原厂第 95 行（标题 0x849、条目 0x3578 的占位行）现在是第 94 行。上游 span 的说明是「把两个隐藏的 Disable 占位行移到组尾」，本组从字节上确认的是上面这个对应关系，没有从界面上确认显示顺序。

行数与事件指针数都是 96，没有改计数。事件指针全部落在原厂事件记录区 0x43ACD000 到 0x43ADF000，或 span[27] 的 0x43279498。0x43279498 处的 0x2C0 字节是原厂事件记录 0x43AD2AF0 的副本，只有 4 个页号字段从 0x1AB 改成 0x1B1，其余逐字节相同（e17）。

原厂 0x43279498 起 5564 字节在原厂里只被一个指针引用，就是 0x4327C6B8。底座（NFP）已经把这个指针改指 0x40AEB1E4，那里 5564 字节与原厂逐字节相同。原厂里没有 ADRP+ADD 或 ADRP+LDR 指向 [0x43279498, 0x4327AA54)，没有别的 64 位字面量指向这个区间。spaf 自己对 0x4327C6B8 的改写（指向 0x4320E10C）被对账器跳过。本组核对了 stock 0x4320E10C 起 5564 字节与 0x43279498 起相同，所以上游那条补丁的意图（指到一份相同的副本）本身也是对的。

### 5.4 页面描述符与回调

页描述符表在初始化数据段 0x44D69CE0 起，每条 0x60 字节，按页号 0x1AB、0x1AC 到 0x1B2 排列，每条含回调函数指针与页数据指针。spaf 只改了页 0x1AB（照片）与页 0x1B1（视频）的两个指针（e16）：

| 位置 | 原厂 | 合成镜像 |
|---|---|---|
| 0x44D69D08（页 0x1AB 回调） | 0xA028EA6D0 | 0x4327A550 |
| 0x44D69D30（页 0x1AB 页数据） | 0xA028B9330 | 0x4327A578 |
| 0x44D69F48（页 0x1B1 回调） | 0xA028EA7C0 | 0x4327A948 |
| 0x44D69F70（页 0x1B1 页数据） | 0xA028B9510 | 0x4327A970 |

回调结构 0x4327A550 的前 10 个 8 字节字段是：0x40F41338、0x40F41388、0x403B2210、0x40F4138C、0x40F41394、0x80001020（不是指针，是标志）、0x4327A118、0x4327A2F4、0x4327A4B0、0x2C4003A004C000A（低 16 位 10，行数）。视频结构 0x4327A948 相同布局，行数 7。回调里 5 个代码指针都在 AF 块新代码里：0x40F41338 与 0x40F41360 是进入回调（调 0x403B0048 后调绘制 0x40F41394），0x40F41388 是 ret，0x40F4138C 是返回 1，0x403B2210 是原厂函数且与原厂相同。原厂页 0x1B1 的回调结构在加 0x10 处也是 0x403B2210，布局一致。页数据里的行指针（0x4327A5C8、0x4327A7A4、0x4327A8D8 与 0x4327A118、0x4327A2F4、0x4327A4B0）都落在 span[27] 内。

0x44D54FE8 处的刷新函数指针从 0x40518D90 改成 0x40F41520。包装先调原厂 0x40518D90，再只在页号等于 0x17E 时处理 0x33A5 与 0x31F3 两个条目。描述符里其余 5 个指针（0x40518820、0x403B2210、0x405188E4、0x4051EBC4、0）与原厂相同。

0x44E96070 处的一个字段从 0 改成 0x4327A9F0，那里是 {1, 0x4327A9E8, 「Active subject d…」}。该记录的 RAM 别名是 0xA02A2B050，本组没有找到读它的代码（没有 64 位字面量指向这条记录），消费方未验证。

### 5.5 跳转表

39 张 AF 跳转表的重定向见 3.3 节，表项数量和边界与代码里的上界一致，1448 项全部指向有效目标。


## 6. 掩码写入与条件改写（核查项 5）

### 6.1 11 条掩码写入

11 条都是 32 位 movz wN, #imm16，新值都是在原厂值上按位或出模式 1 与模式 2（e18）。

| 位点 | 寄存器 | 原厂值 | 合成值 | 用法（合成镜像上下文） |
|---|---|---|---|---|
| 0x4042C044 | w10 | 0x3878 | 0x387E | w9 = w20 与 0xFF；w9 不大于 0xD 时 w9 = 1 左移 w9，tst w9, w10 |
| 0x40DB64B4 | w13 | 0x3878 | 0x387E | 同族 |
| 0x40DFC6B8 | w10 | 0x3018 | 0x301E | 同族 |
| 0x40E2CC14 | w10 | 0x3018 | 0x301E | 同族 |
| 0x40E3E698 | w11 | 0x3058 | 0x305A | 同族，只加模式 1 |
| 0x40F18DE8 | w9 | 0x3058 | 0x305A | 原厂门控的掩码；该代码在合成镜像里已被 b 0x40F41100 旁路，不可达 |
| 0x40F2D450 | w10 | 0x3858 | 0x385E | w8 = [x24+0x28]；不大于 0xD 时 tst 1 左移 w8, w10 |
| 0x40F2D7CC | w11 | 0x3838 | 0x383E | w9 = [x0]；同上 |
| 0x40F2CC68 | w10 | 0x3878 | 0x387E | w8 = [x19+0x58]；不大于 0xD 时 tst |
| 0x40F2ED7C | w10 | 0x3018 | 0x301E | 同族 |
| 0x40FDBC7C | w9 | 0x3878 | 0x387E | 下游类型过滤，同族 |

掩码的位号就是模式号：0x3058 的位 3、4、6、12、13 对应模式 3、4、6、0xC、0xD，与 3.7 节原厂门控的放行集合一致。新值增加的位只有 1 与 2（0x305A 只增加位 1）。这些立即数都小于 0x8000，是 32 位寄存器，不存在符号或位宽问题。每条写入的位置底座与原厂相同。

### 6.2 logical_imm_4102fee4

原厂 mov w9, #0x3FF8 改成 mov w9, #0x3FFE（e18）。上下文是：and w8, w2, #0x3FFF；mov w9, 掩码；lsr w8, w9, w8；and w8, w8, #1。即测试掩码的第（w2 与 0x3FFF）位。0x3FF8 是位 3 到 13，0x3FFE 是位 1 到 13，只多出位 1 与位 2。两者都是合法的 ARM64 逻辑立即数（连续位段），32 位，无符号问题。

### 6.3 cond_branch_40f2cb70

原厂在 0x40F2CB6C 是 cmp w27, #2，下一条 b.hi 0x40F2CBD0。spaf 把 b.hi 改成无条件 b。影响要分两种情况看（e18 上下文）：

- w27 大于 2：原厂也跳到 0x40F2CBD0，行为不变。
- w27 等于 0、1、2：原厂落入 0x40F2CB74（w11 = w3 与 4，b 0x40F2CBE0），w10 保持（w3 与 2）再或 1；合成镜像跳到 0x40F2CBD0，w10 还会或上（w3 与 4）与（w3 与 1）。也就是这三个模式的标志位都按「大于 2」的路径计算。

上游补丁说明只写「conditional branch 改成 unconditional」，没有写影响范围是三个模式。模式 1 是目标。模式 2 的改变与新门控对模式 2 的放行配套。模式 0 在门控处恒得 0，所以这里的标志位变化大概率不会产生可见效果，但本组没有证明。记为 AUDIT-A-12。改写是无符号比较 b.hi，没有符号问题。

### 6.4 naturalize_40e2f7e4

原厂 0x40E2F7E4 是跳转表 0x40E2F7B8 的一个 case，内容是 mov w8, #1，随后 0x40E2F7E8 的 str wzr, [x26, #0x178] 与 b 0x40E2F9DC。spaf 把首条指令改成 b 0x40E2F7D0，于是这个 case 改走另一个 case 的代码：str wzr, [x26, #0x178]；bl 0x40E24C60；返回值低位为 0 时调 0x40DFF888 并令 w8 等于 1，否则 w8 等于 5；两种情况都落到 0x40E2F800 把 w8 存到 [x26+0x1B4]，之后的续行与原厂这个 case 的续行（b 0x40E2F9DC）不同。

上游文档说这是「种子自然化」：原厂的辅助函数读字节 0xA0382E890，在单点模式下写 5 而不是 1。本组只核对了指令改写本身（一条 b，偏移正确，目标在同一个函数里），没有逆向 0x40E24C60 与 0x40DFF888 的语义，所以这个 case 的后续流程（0x40E2F800 之后与原厂的 0x40E2F9DC 是否殊途同归）未验证。上游在真机上报告 C1、动态区域、自动区域表现与原厂相同，本组没有条件复现。

## 7. extbank.py 与扩展拍摄菜单库持久化（核查项 6）

### 7.1 设置条目表

DS 引擎按 id 取条目的过程（stock 0x4101553C，e19）：id 的高 8 位是组号，低 8 位是组内条目号；组描述表在 0x440244C8，每组 0x30 字节，加 0x18 是组在条目表里的起始索引，加 0x1A 是条目数；条目表在 0x4400A5C0，每条 0x18 字节 {u32 类型, u32 长度, u64 存储地址, u64 模板地址}。按这个规则算出来的三条与本仓源码的注释一致：

| DS id | 组、条目 | 表索引 | 条目地址 | 类型、长度 | 存储 | 模板 |
|---|---|---|---|---|---|---|
| 0x0200054B | 5、0x4B | 197 | 0x4400B838 | 9、4 | 0xA03D481C8 | 0x4402E3F0 |
| 0x02001D76 | 0x1D、0x76 | 1555 | 0x44013788 | 9、4 | 0xA03D702F4 | 0x440393C4 |
| 0x02000A00 | 0x0A、0 | 491 | 0x4400D3C8 | 0xA、0x20 | 0xA03D49CE4 | 0x4402EA14 |

三条条目在合成镜像里与原厂逐字节相同（e19），base 也相同。

### 7.2 carrier 补丁做了什么

上游 patches-lite.json 的 4 条 carrier 补丁把条目 197 的存储改成 0xA02A60670、模板改成 0x44ECB670，把条目 1555 的存储改成 0xA02A6066C、模板改成 0x44ECB66C。0xA02A6066C 与 0xA02A60670 是上游早期放掩码的位置，在初始化数据段里，每次开机由 0x4016138C 用 ROM 模板重写，也不在序列化表里。上游文档把这 4 个字称为「早期尝试的遗留、无害」，extbank.py 的判断是它们是两条真实设置的字段。本组的核对支持 extbank.py：

- 条目 197 的存储 0xA03D481C8 落在序列化表第 14 条记录 {0xA03D47F74, 0x340} 里，偏移 0x254；条目 1555 的存储落在第 81 条 {0xA03D6F38C, 0x1688} 里，偏移 0xF68。也就是说原厂把这两处当设置存储保存和恢复（e20）。
- 原厂里没有任何代码或数据引用 0xA02A6066C 与 0xA02A60670，只有 carrier 补丁写进去的两个指针。
- 所以打了 carrier 之后，这两条 DS 条目的读写都落到易失的初始化数据段，不再读写真正的存储。界面上的开关值、保存到设置文件里的值、开机恢复的值三者脱节，这就是「会话内一个样、重启后另一个样」的机制。

关于症状的具体描述（会话内显示 ON、重启后回 OFF），本组没有复现，只能确认机制成立。

### 7.3 保存桩

保存桩在 arena 加 0x3E0（合成地址 0x40A333E0），116 字节（e20 逐字对照上游）：

1. 按行号取开关位 w9，读当前掩码字 [x21]，算出新布尔值 w1；取行 id w0；bl 0x4050A5F8 立即重画该行。
2. x21 等于 0xA03D49D08 时选 id 0x02001D76（照片），否则选 0x0200054B（视频），把 id 压栈。
3. 上游在这里 bl 0x41014524（acquire）；合成镜像是 mov x0, xzr。
4. x0 为 0 就跳到收尾；否则 bl 0x4101438C（record，参数是事务缓冲、id、掩码值）、bl 0x41014200（push）。
5. 收尾：sp 加 0x10，重建 x30 为 0x40F414E0，b 0x40F414F0。

合成镜像里 x0 恒为 0，第 4 步永远不执行，栈在第 5 步恢复平衡，返回路径不变。如果不作废，record 会把「id 0x0200054B 的值等于掩码」记进事务，push 之后 DS 引擎按条目表的存储地址写回，掩码值（例如 0x5FF）就会被写进「扩展拍摄菜单库」开关的真存储。所以剔除 carrier 与作废 acquire 必须成对，顺序在 compose.py 里是先剔除后作废，两者都在单元数据上做，与写入镜像的先后无关。

### 7.4 持久化链

- 写入：切换函数 0x40F4143C 先对掩码字做 eor（单条 32 位写入），再调绘制函数 0x40F41394 刷新复选框数组 0xA032F9C04，再进保存桩重画该行。不经过设置事务。
- 保存：掩码块 [0xA03D49D04, 0xA03D49D24) 在序列化表里是独立的第 32 条记录 {0xA03D49D04, 0x20, 0}，与银行 0 的第 31 条 {0xA03D49CE4, 0x20, 0} 并列。序列化表 218 条在 stock、base、aio 三份里相同。本组没有找到读序列化表的代码（表前有 {5, 0xA02957BD0, 0xA02957BF8} 的头，引用可能经 RAM 指针），所以「关机时无条件整块保存」这一步没有从代码上证实。
- 恢复：开机载入设置时整块写回。同理未从代码上证实。
- 初始化：spaf_defaults 的跳板在标记不是 ZAF2 且两个掩码都为 0 时写默认值（A1 已核）。

### 7.5 五个判断

1. 根因是否找对：找对了。两条条目字段被上游改指易失地址，机制如 7.2 节。
2. 修复是否影响其它设置项：不影响。修复只动这两条条目的 4 个字段（回到原厂值）和保存桩的 1 条指令。保存桩只被 0x40F414DC 一处调用，0x40F414DC 只被切换函数 0x40F4143C 调用。
3. 是否存在部分写入恢复失败：掩码的两个字各自是一条 32 位写入，没有多步写入需要回滚。断电时没保存的变化会丢，这与任何未保存的设置一样。事务作废之后，切换不再经过 DS 引擎的「脏」标记路径；如果原厂保存流程只保存被标记过的块，掩码变化可能不被保存。本组没有追到保存流程是否按脏标记筛选，见 7.4 节。上游 v34 与 v35 在真机上报告持久化成功（check、断电、开机后仍勾选），那时事务还在；本仓去掉事务后的真机结果还没有（plan-device-stages.md 记录 r32 底座的真机验证待做）。
4. 是否存在设置值与内部掩码混用：合成镜像里没有了。上游把掩码值当设置值记事务的做法已经去掉。
5. 是否存在开关显示与实际状态不一致：「扩展拍摄菜单库」开关在合成镜像里读的是真存储，显示与保存一致。复选框显示来自掩码字，绘制函数每次进入页面重算，与掩码一致。

### 7.6 与 A1 组 AUDIT-A-02 的关系

A1 指出掩码块是 DS 条目 491 的银行 1 存储，并担心原厂某条路径会把银行 1 整块重置成模板。本组核对了银行指针数组 0x44DB7F38 起 12 项：{0xA03D49CE4, 0xA03D49D04, 0xA03D49D24, 0xA03D49D44, 0xA03D49D64, 0xA03D49D84} 重复两组，条目 491 的存储字段是第一项。这个担心仍然成立，本组没有新证据。A1 提到的「arena 保存桩 0x40A333F8 的 acquire 已作废」，准确位置是 arena 加 0x424（合成地址 0x40A33424）；0x40A333F8 是装 DS id 基址的那条指令，只用于 cmp x21, x9 判断照片或视频，不访存。两处不冲突。

## 8. skipped 45 条逐条解释（核查项 7）

### 8.1 分类

| 类别 | 条数 | 位点 | 处置路径 | 本组核对 |
|---|---|---|---|---|
| fx_native_ui_wait_native | 5 | 0x403FE284、0x40401264、0x40507274、0x40616888、0x40618B84 | drop_passthrough_hooks 剔除 | 桩是 adrp 加 ldr 加 br 的跳板，字面量是原厂被调函数 0x403D7350，10 条逐一核对一致（e21） |
| fx_native_ui_poll_native | 5 | 0x403FE2DC、0x404012B0、0x405072B8、0x4061694C、0x40618BE0 | 同上 | 字面量 0x403D71D4，一致 |
| fx_z8_system_dispatch | 1 | 0x40D60EC8 | 同上，对账器无条目（AUDIT-B-01） | 桩的 4 条指令与原厂 0x40D60EC8 到 0x40D60ED4 的 4 条序言指令逐字相同（stp x25,x24；stp x23,x22；stp x21,x20；stp x19,x30），随后 br 0x40D60ED8，即钩位加 0x10 |
| fx_z8_menu_page | 1 | 0x403DB694 | 同上 | 桩是原厂函数 0x403DB694 的拷贝，只多一个空指针检查 |
| fx_z8_menu_navigate | 1 | 0x403AF53C | 同上 | 桩的 4 条指令与原厂 0x403AF53C 到 0x403AF548 逐字相同（str x22,[sp,#-0x30]！；stp x21,x20；stp x19,x30；mov w20,w0），随后 br 0x403AF54C，即钩位加 0x10，纯跳板 |
| fx_z8_font_enter | 9 | 0x402EDE28、0x402EE174、0x402EE28C、0x402EF13C、0x402EF284、0x402EF3E0、0x402EF598、0x402EF7E4、0x402EF8A0 | 同上 | 桩进到 core 加 0x12C 的一段替代逻辑，它经字面量 [0x40A32578] 调原厂被调函数 0x402E5550，但参数改成（0，指向该函数指针的指针，0，0），之后再做 Fenestra 字体处理。不是跳板 |
| fx_z8_font_leave | 9 | 0x402EDE44、0x402EE190、0x402EE2A8、0x402EF158、0x402EF2A0、0x402EF3FC、0x402EF5B4、0x402EF800、0x402EF8BC | 同上 | 同上 |
| fx_z8_font_line_metrics | 1 | 0x402EEB38 | 同上 | 桩改调 0x4088C620，参数移位 |
| carrier 4 条 | 4 | 0x44013790、0x44013798、0x4400B840、0x4400B848 | drop_carrier_repoints 剔除 | 见第 7 节 |
| 身份 6 条 | 6 | 0x410129FC、0x4164AA90、0x44F64954 各两条（span 与 patch） | 对账器 R4 | 由 z8aio/identity 终写，A1 已核 |
| Language35 目录项 | 1 | 0x4327C6B8 | 对账器 R4 | 底座已改指 0x40AEB1E4，副本与原厂相同（5.3 节） |
| 文本链位 2 条 | 2 | 0x4032E130（span 与 hook） | 对账器 R2 | 由 z8aio/chain 接管，A1 已核 |

合计 45 条。

### 8.2 直通桩在合成镜像里全部不可达

本组扫描了全镜像指向 core [0x40A32000, 0x40A32610) 的分支和数据指针（e11 之后的扫描）：分支只有 0x44F6D10C 的 b 0x40A32040（card-wav 桩的落空分支），另有一个 0x4094C2E8 的字解出 b.cond 指向 core，该地址在 CJK 字库数据里，是巧合；8 字节对齐与非对齐的 32 位字面量里指向 core 的个数是 0；没有 ADRP+ADD 指向 core。所以 core 里只有文本入口 0x40A32040 到 0x40A320C4 和分类器 0x40A324CC 到 0x40A32534 是活代码。32 条被剔除钩子对应的桩（core 加 0x00、0x0C8、0x0CC、0x0D0、0x0DC、0x0E8、0x100、0x110 及其函数体）在合成镜像里没有任何入口。

### 8.3 功能入口是否完整

spaf 保留在合成镜像里的功能入口是：

- 菜单：自定义菜单的行表第 17、95 行（标题 id 0xFAD），事件记录指向页 0x1AB 与 0x1B1，页描述符的回调与页数据指向 span[27] 与 AF 块新代码。这条链全部是数据表加原厂页面机制，不经过 core 的菜单页桩或导航桩。
- 标题：经文本链由分类器提供（第 4 节）。
- 单点检测：生产者垫片（arena 加 0）、门控（AF 块 0x40F41100）、掩码。
- 双框：arena 加 0x1D50 的桩。
- 勾选与持久化：切换函数、保存桩、spaf_defaults 跳板。

32 条被剔除的钩子里，10 条界面等待与轮询、1 条系统分发、1 条菜单导航是纯跳板，剔除后原厂或底座的被调函数照常执行；1 条菜单页桩是原厂函数加空指针检查，剔除后是原厂行为；19 条字体桩是 Fenestra 字体机制的替代实现，它们改掉了原厂字体函数的调用参数，在 v36-lite 里没有运行时支撑，底座有自己的字体覆盖层。合成镜像里 0x40618B84 与 0x40618BE0 两处是底座的 bl 0x40196D44 与 bl 0x40196738，其余 8 处是原厂的 bl 0x403D7350 与 bl 0x403D71D4（e21）。结论：剔除 32 条不丢 spaf 的功能。


## 9. 其它组移交的跨模块线索（核查项 8）

### 9a. AUDIT-C-13：底座在 0x40F3E78C 的 NFP 钩子被 AF 块覆盖

事实（e03、e10 与反汇编）：

- 原厂在 0x40F3E78C 是 str w0, [x19, #0x378]，属于 case 块 0x40F3E768：用 DS 引擎读条目 0x05001261（组 0x12、条目 0x61，存储 0xA03D5C290），存到 [x19+0x378]，然后回出口。底座把这 4 字节改成 b 0x40951510。底座在整块 41680 字节里只有这一处改动。
- 底座处理器 0x40951510 共 10 条指令：w8 = w0；w8 等于 2 则 w8 = 1；等于 3 则 w8 = 0；其它值原样；str w8, [x19, #0x378]；b 0x40F3E790。也就是把 DS 0x05001261 的值 2 与 3 归一成 1 与 0 再存。A1 已对照 refs/NikonFirmwarePatch 的 quality.py：这是 opengate-nraw 画质模块的「捕获快照单项更新归一化」，映射 {0:0, 1:1, 2:1, 3:0}。
- 合成镜像里，同一个 case 块压缩后在 0x40F3D7FC 到 0x40F3D818，DS 号、x1、w2 与存储目标相同。0x40F3D814 的 str 换成 b 0x40A36000。跳板 0x40A36000 的 10 条指令与底座处理器逐字相同，只有末条分支改成 b 0x40F4101C，而 0x40F4101C 正是这个 case 块原来的出口。
- 批量路径 0x40F38EA8 的 bl 0x409514D8 在 AF 块之外，合成镜像与底座相同。0x409514D8 是同样的归一化逻辑的批量版本（调 0x41012CF0 后对 [x19+0x378] 做 2 到 1、3 到 0）。

定性：底座钩子的功能在合成镜像里已经由 z8aio/nraw 在等价点完整恢复，映射规则相同，存储目标相同，出口相同。块内没有第二个被覆盖的 NFP 位点，块外的批量路径没有动，没有遗漏的调用点。底座处理器 0x40951510 在合成镜像里没有分支引用，成为死代码（A1 的 AUDIT-A-09 已登记）。AUDIT-C-13 可以关闭，降为信息性条目。对用户的影响是：N-RAW 画质快照在合成固件里的归一化行为与 r32 底座一致。真机上没有验证。

### 9b. 0x403DB694 与 0x403AF53C 被跳过后的菜单入口

两处在合成镜像里是原厂字节：0x403DB694 是 cmp w0, #6，0x403AF53C 是 str x22, [sp, #-0x30]!。本组的判断依据有三条：

1. spaf 在这两处想挂的桩都是原厂代码的重放。菜单页桩是原厂函数 0x403DB694 的拷贝加一个空指针检查；导航桩逐字重放原厂 4 条指令后回到加 0x10。它们不是 spaf 功能的入口，是上游 r17 时代与 Fenestra 运行时串联留下的残留。
2. spaf 的菜单功能入口是数据表：行表第 17、95 行、事件记录、页描述符 0x1AB 与 0x1B1 的回调与页数据、刷新包装。这条链全部在合成镜像里，并且指向有效目标（5.3、5.4 节）。标题经文本链由 core 的分类器提供（第 4 节）。
3. core 在合成镜像里只有一个可达入口 0x40A32040，菜单页桩与导航桩没有任何分支或数据引用（8.2 节）。

定性：菜单入口完整，跳过这两处没有丢功能。界面上的实际显示没有条件验证。AUDIT-C-14 里「功能是否缺失」的疑问可以否定，剩下的是把「功能已放弃」写进文档。

### 9c. 实况照片落拍时用原厂快门音

这是有意设计，文档一致。src/z8aio/liveguard.py 的模块说明写明「Live 开启期间由 fenestra 接管，听到的是原厂音色（用户关了 Live 快门音则无声）；Live 关闭后自定义 WAV 照常」。README.md 第 53 行、docs/release-user-guide.md 第 150 行、docs/plan-device-stages.md 的 D3 阶段都写了「Live Photo 录制期间不播放自定义 WAV 快门音」。机制是 liveguard 跳板在 wanted() 成立时让 card-wav 的 m2_api 提前返回，请求保留原厂回调，底座的 live_shutter_dispatch 在出队时接管（A1 报告 4.3 节已做差分仿真）。

定性：不是缺陷。有一处措辞可以更准确：用户文档写的是「不播放自定义 WAV」，实际是「播放原厂音色，或按底座的 Live 快门音设置静音」。记为 AUDIT-A-15。

### 9d. AUDIT-B-01 的 3 个交集

| 位点 | spaf 想写入 | 合成镜像实际 | 本组判断 |
|---|---|---|---|
| 0x40D60EC8 | b core 加 0x0CC（系统分发桩） | 底座的 b 0x401EC6BC（live_ui_system_dispatch） | 处置正确。spaf 的桩只是重放原厂 4 条序言指令再跳到加 0x10；底座的处理器自己也重放第一条指令并跳到 0x40D60ECC（C 组已核）。两者只能留一个，留底座的才保留 FENESTRA 的处理 |
| 0x40618B84 | bl core 加 0x0DC（界面等待桩） | 底座的 bl 0x40196D44 | 处置正确。spaf 的桩跳到原厂被调函数 0x403D7350；如果保留，就会绕过底座挂在调用点上的包装 |
| 0x40618BE0 | bl core 加 0x0D0（界面轮询桩） | 底座的 bl 0x40196738 | 同上，原厂被调函数是 0x403D71D4 |

其余 8 个界面等待与轮询位点在底座里是原厂字节，跳过 spaf 的钩子之后执行的就是原厂 bl，与桩的目标相同。三处交集缺对账条目是 B 组指出的记录缺口，处置本身没有问题。

## 10. 字符串 ID（核查项 9）

### 10.1 选 id 的规则与复核

src/z8aio/audit/stringids.py 的 choose_free_id 规则是：取 r17 模块页里界面从不请求的页内序号 75，页号从大到小，不超过 0xFFF，且 id 的 4 字节小端出现位置在底座与各参照镜像里与原厂一致，避开 NFP 区间 [0xC41, 0xCB2) 与 r32 保留区间。序号 75 的候选是 0xCB6 加 76 乘页号再加 75：页 10 得 0xFF9，页 9 得 0xFAD。

本组的扫描（e21）：

- 0xFF9 的 4 字节出现位置：原厂 35 处，底座 39 处，多出的 4 处在 FENESTRA 的 ext_menu 代码里（例如 0x401BACF7、0x401C08D3）。所以 0xFF9 不满足「位置一致」。
- 0xFAD 的 4 字节出现位置：原厂 2 处，底座 2 处，相同。两处都在数据里：0x42020D82 在资源数据里；0x43201ECE 在一张从 0x431FE018 到 0x4320419C 的连续键表里，那张表是 6242 个「id 左移 16 位」的 32 位字，覆盖 0 到 0x1861，0xFAD 出现在其中只是因为表是连续的。
- 区间声明：NFP 的 STRING_IDS 从 3137 起到 3249 止（refs/NikonFirmwarePatch/z8patch/shared.py 第 6 到 8 行），即 [0xC41, 0xCB2)；r32 底座处理器的两个区间是 [0x1F40, 0x1F4B) 与 [0x1F50, 0x1F70)（第 4.3 节反汇编）。0xFAD 与它们都不重叠。

合成器每次构建都重算 choose_free_id 并与 SPAF_NEW_ID 比较，不相等就失败。本组的扫描结果与规则一致。

### 10.2 0xFAD 在原厂和底座里是否空闲

代码里的使用情况（e21，全镜像扫描 cmp 立即数、movz 立即数、add 与 sub 立即数、movk 立即数、4 字节滑窗）：

- cmp #0xFAD：原厂 0 处，底座 0 处，合成镜像 11 处，正是 spaf 的 11 个触点（AF 块 10 处 0x40F41240 到 0x40F41320，core 1 处 0x40A324D8）。
- movz #0xFAD：三份镜像各 1 处，0x411D89C4，上下文是 mov x0, #0xFAD 加 movk 0x44BB，拼出的是资源地址 0x44BB0FAD，不是 id。
- add 或 sub #0xFAD：三份镜像各 3 处，都在 0x42F3xxxx 与 0x42FAxxxx 的资源数据里。
- 自定义菜单的 id 空间：原厂组表第 3 字段用了 0xF3F 到 0xF80 以及 0xFD1、0xFD3、0xFD5 共 64 个值，没有 0xFAD，也没有 card-wav 的 0xFAE 到 0xFC2。原厂行表与事件记录区里落在 [0xC41, 0xFFF] 的 32 位字是 0 个（e25）。

字符串目录（e23，按 NFP 源码给出的目录指针表 0x4327C5A0 解码）：原厂每个语言的目录是 3137 个 i32 偏移，覆盖 id 0 到 0xC40；底座由 NFP 扩到 0xCB1。0xFAD 等于 4013，超出两份目录的范围。用目录规则解码 base 的 0xFAD 得到的是邻接数据里的片段（']の[連動レリー'），不是一条定义过的字符串。分类表在 id 0xFAD 处的字节，原厂、底座、合成镜像的原址与 card-wav 副本都是 0。

结论：0xFAD 在原厂和底座里没有被任何代码使用，也不是一条定义过的字符串，说它「空闲」成立。要补充的一点是它落在目录之外，任何没有被拦截、直接拿 0xFAD 去查目录的代码会读到目录末尾之后的数据。这就是 AUDIT-A-11 的内容。

### 10.3 迁移后的引用点

迁移触点 18 个，全部改到（2.3 节）。合成镜像里 cmp #0xFAD 的 11 处、4 字节 0xFAD 的新增 7 处（core 字面量 0x40A325CC、span[27] 两处、行表四处）与触点清单一一对应。spaf 的 49 条写入范围内 0xC41 的 4 字节出现与 cmp #0xC41 都是 0。原厂里 add w0, w8, #0xC41 这类常量拼装（例如 0x40F3F6C4，DS 号的低位）没有被误改，合成镜像里该指令仍在。

card-wav 的 id 区间 [0xFAE, 0xFC3) 与 0xFAD 相邻但不相交，card-wav 的迁移触点由 chain.py 核对，A1 与 B 组已核。

### 10.4 0x70F 的含义

8 个变体桩把 0xFAD 换成 0x70F。本组解码出 0x70F 在原厂目录里是日语「被写体検出」、中文「拍摄对象侦测」，是原厂已有的菜单项名（按中文文本理解是 Subject detection）；英语界面的文本本组没有解码。spaf 的条目在所有按 id 取 secondary 信息的路径上都借用这一项的数据。选择是否妥当取决于界面效果，未验证。


## 11. 问题条目

### AUDIT-A-10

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

### AUDIT-A-12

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

## 12. 未验证事项

1. Z9 切片（arena 加 0x500 起 6224 字节）在 r32 底座上的行为。没有 Z9 固件参照，也没有真机或 QEMU 对焦流程。
2. 垫片前置条件与双框桩读的对象字段在 r32 运行时的实际取值（AUDIT-A-10）。地址稳定已验证，内容未验证。
3. naturalize_40e2f7e4 改走的 case 后续流程是否与原厂殊途同归。0x40E24C60 与 0x40DFF888 的语义没有逆向。
4. 菜单在真机上的显示：行表重排后的顺序、两个新条目的字形与数值（0xD8B、0xD97、0x45、0x4B 的出处）、0x70F 借用后的 secondary 信息显示、标题按长度使用的假设。
5. 0x44E96070 所指记录的消费方。该记录的 RAM 别名 0xA02A2B050 没有找到引用者。
6. 掩码块随设置保存与恢复的流程：序列化表的读取代码没有找到，不能证明保存是无条件的整块保存；作废事务之后原厂是否仍把该块标为需要保存，未验证。A1 的 AUDIT-A-02（银行 1 存储被整块重置）仍然开放。
7. 上游 v36-lite 真机症状（会话内 ON、重启后 OFF）的具体表现，只验证了机制。
8. 底座把 0x403F645C 入口改指 0x40B62000 之后，spaf 刷新包装调用它得到的行为是否与原厂一致。属于 C 组的 C64 搬迁范围。
9. 异常路径：本组的仿真都是普通调用路径，没有核对 AF 块、门控与跳板是否在中断或异常处理路径上被调用（A1 也列为未验证）。
10. AUDIT-A-13 影响范围：其它审计组的报告里有没有依赖 xref.py 得出的调用者结论，本组没有核对。

## 13. 跨模块依赖

- 交 C 组：0x403F645C 的 C64 搬迁钩子（b 0x40B62000）。spaf 的刷新包装 0x40F41520 用（对象，0xD8B 或 0xD97）调用它，请确认搬迁后的实现保持相同的参数含义。
- 交 C 组：AUDIT-C-13 可以关闭，功能已由 z8aio/nraw 恢复；AUDIT-C-14 的功能疑问可以否定，建议改写为「v36-lite 的菜单页与导航桩是 r17 残留，已放弃」。
- 交 B 组：AUDIT-B-01 的 3 个交集处置正确，建议在对账表补 3 条 va 条目（parties 为 fenestra 与 spaf，action 写「spaf 直通桩钩剔除，保留底座钩字」）。skipped 里 0x4327C6B8 一条的命名见 AUDIT-A-14。
- 交 A1 组：AUDIT-A-02 仍然开放；本组补充了保存桩作废不影响其它设置项的证据，以及保存路径未经事务之后是否仍被标为需要保存这个新问题（7.5 节第 3 点）。
- 交主审计组：build/audit-exp-main/xref.py 漏掉全部 bl（AUDIT-A-13）。凡是用它得出的调用者结论都需要复核。
- 交主审计组（真机阶段）：单点检测与双框、菜单显示、掩码持久化在 r32 底座上都没有真机结果。

## 14. 证据文件清单（docs/review/audit-evidence/，文件名带 a2）

| 文件 | 内容 |
|---|---|
| e01_hashes.a2.txt | 三份镜像与上游重建镜像的哈希 |
| e02_map.a2.txt、e03_preimg.a2.txt | 49 条 applied 与上游同位字节逐条比较；真实前像冲突点；AF 块、span[27]、span[29] 与上游的差异字节；入口分支重编码 |
| e04_blobstruct.a2.txt | AF 块对外调用、对外分支、常量的原厂与合成对照 |
| e05_blobdiff.a2.txt | AF 块差分仿真（180623 个 id，541869 次运行） |
| e09_tables.a2.txt | 39 张跳转表的基址、上界、表项核对与逐项差分 |
| e10_refs.a2.txt | 指向 AF 函数区的全部分支与数据引用普查 |
| e11_reloc.a2.txt | core 与 arena 换窗重编码核对，旧窗残留扫描 |
| e12_gate.a2.txt、e13_liveness.a2.txt | 门控差分仿真；0x40F18DFC 之后的到达定义分析 |
| e15_tables.a2.txt、e16_ptrs.a2.txt、e17_structs.a2.txt | 组表、行表、事件表、页描述符、回调结构对照 |
| e18_masks.a2.txt | 11 条掩码与 3 条条件改写的上下文 |
| e19_ds.a2.txt、e20_stub.a2.txt | DS 条目映射、序列化表记录、保存桩逐字对照 |
| e21_ids.a2.txt | 0xFAD、0xFF9、0xC41 等的全镜像扫描；spaf 写入范围的 0xC41 残留；10 条界面桩的目标核对 |
| e22_textfns.a2.txt | 文本查找函数族的入口、调用者、反汇编 |
| e23_strings.a2.txt | 按目录解码的字符串 id 文本 |
| e25_itemids.a2.txt | 自定义菜单 id 空间里 [0xC41, 0xFFF] 的取值 |
| disasm.a2.newcode.txt、disasm.a2.core.txt、disasm.a2.arena-s1.txt、disasm.a2.gate-stock.txt | 新代码、core、生产者垫片、门控上下文的反汇编 |
| registry.a2.tsv | 地址登记表 |

实验脚本在 build/audit-exp-a2/（a2common.py、a2scan.py、a2xref.py 与 e01 到 e25）。e06、e07、e08、e14、e24 是中间步骤或空脚本，结论已并入上表对应文件。
