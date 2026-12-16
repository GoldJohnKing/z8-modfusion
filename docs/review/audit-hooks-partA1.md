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