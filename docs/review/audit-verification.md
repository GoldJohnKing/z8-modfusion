# 实际执行的验证记录

目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`
记录时间：2026-12-15（持续更新，最后一轮见文末）
执行环境：WSL2 Ubuntu，worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332`，Python 3.12.13（uv 0.13.15），capstone 5.0.9，keystone-engine 0.9.2，unicorn 2.1.4，numpy 2.5.5，pytest 9.2.0，ruff 0.17.6。

## 1. 版本与输入核对

| 项目 | 命令或方法 | 结果 |
|---|---|---|
| 远端 main | `git fetch origin` 后 `git rev-parse origin/main` | `bb910332`，与任务给定值一致 |
| 基准 tag | `git rev-parse v1.0.0/05.00p1^{commit}` | `0e6bec1d`，一致 |
| 提交数 | `git rev-list --count 0e6bec1d..bb910332` | 109 |
| 文件数 | `git diff --name-status` | 117（新增 50，修改 67） |
| 原厂包 SHA-256 | `sha256sum z8-qemu/.local/firmware/Z_8_0311.bin` | `d67413c2…`，与 manifest 一致 |
| 子模块 | `git submodule status` | 10 个全部位于目标 gitlink |

## 2. 构建复现

| 步骤 | 命令 | 结果 |
|---|---|---|
| r32 底座 | `uv run python -c "from z8aio.base import reproduce_base; reproduce_base()"` | 26.8 秒，退出码 0。main.main `4fea9a02…`，Z_8_0417.bin `a14cd17b…`，与 `base.py` 固定值一致 |
| 合成（默认组合） | `compose(out_dir=build/aio)` | 38.0 秒。main.main `8bfb5523…`，升级包 `1abff5b6…`，Build ID `0xF9CAEA98`，与 manifest 一致 |
| 冻结流水线 | `uv run python scripts/build_release_patch.py --out build/audit-freeze/… --combinations build/audit-freeze/… --manifest build/audit-freeze/… --jobs 12` | 5 分 47 秒，退出码 0 |
| 基础补丁 | 重新生成的 `Z_8_AIO_0501p1.patch` | 1951745 字节，SHA-256 `f17853cd…`，与 manifest 一致 |
| 组合表 | `cmp` 重新生成文件与被跟踪文件 | `model-combinations.json` 逐字节一致（`69f42cb3…`） |
| manifest | `cmp` | `release-manifest.json` 逐字节一致 |
| 组合唯一性 | 脚本统计 | 1920 项，Build ID、target_main_sha256、output_sha256 各 1920 个互不重复，output_size 全部为 99099685 |
| 被跟踪文件 | `git status --short` | 只有 `docs/review/` 下的新增审计文件，没有修改被跟踪文件 |

## 3. 静态检查与测试

| 项目 | 命令 | 结果 |
|---|---|---|
| ruff | `uv run ruff check src scripts tests` | 11 条：`src/z8aio/audit/intersect.py` UP035，`src/z8aio/env.py` PLW1510，`src/z8aio/writeset.py` UP035，`tests/test_cardwav_harvest.py` F841，`tests/test_cwburst.py` 3 条，`tests/test_extbank.py` 2 条，`tests/test_nfp_parity.py` 2 条。GUI 目录和 scripts 零告警 |
| ruff 全仓 | `uv run ruff check .` | 14134 条，因为仓库没有 ruff 配置，子模块目录也被扫描 |
| 非慢速测试（不含 GUI 6 个文件） | `uv run pytest -q -m "not slow" -p no:cacheprovider` | 首次：266 通过，16 失败，8 错误，61 取消选择。失败和错误全部在 `tests/test_release_tool.py`，原因是测试依赖固定路径 `build/aio/Z_8_AIO_0501p1.patch` 的既有产物 |
| 同上（补上补丁文件后重跑） | 把复现的补丁复制到 `build/aio/` 后重跑 `tests/test_release_tool.py` | 93 通过，1 取消选择 |
| 非慢速测试合计 | 266 加 93 | 359 项通过 |

测试日志在 `build/audit-logs/pytest-nonslow.log` 和 `pytest-release-tool.log`。

## 4. 主审计组独立复核

### 4.1 启动拷贝终点

B 组报告底座把 0x41184D8C 处的拷贝终点从原厂 0x408BF8F0 改成 0x40C00000。主审计组用 capstone 反汇编原厂和最终镜像的 0x41184CF0 到 0x41184E48，并扫描全镜像的 direct branch。

- 函数入口 0x41184CF0，参数 w0 是模式。0x41184D38 `cmp w19,#1`，0x41184D3C `b.eq 0x41184D8C`。模式等于 1 时进入拷贝终点块。
- 拷贝终点块：x8 等于终点，x21 等于 0x40200000，w22 等于 x8 减 x21。调用 0x41186718 取目的地址 x23。然后 0x40CA9AA0(x23, x21, w22) 处理长度 w22，0x41184E48(x21, x23, 0xA00000) 固定复制 10 MiB。
- 模式 0 路径：x23 等于目的地址加 0xA00000，x21 等于 0x40C00000。
- 最终镜像 w22 等于 0xA00000，等于固定复制长度，也等于第二块缓冲区的偏移。重映射范围恰好填满缓冲区，不越界，没有余量。
- 原厂、底座、最终镜像在 0x41184CE0 到 0x41184D40 和分配函数 0x41186718 的字节逐字节相同。
- 反汇编输出在 `docs/review/audit-evidence/disasm.main.copyend-stock.txt` 和 `disasm.main.copyend-final.txt`。

### 4.2 升级包封装与真机先例

主审计组用 refs/z8-card-wav 的 XOR 表独立解开原厂包、当前包和三个归档包，逐模块比较。

| 包 | 长度 | 目录 | 包体 CRC | SHA-1 | 模块 0、1、3、4 | 模块 2 长度 |
|---|---|---|---|---|---|---|
| 原厂 | 99051117 | (5,208,0,0) | 通过 | 通过 | 基准 | 81807711 |
| 当前（r32，0xF9CAEA98） | 99099685 | 相同 | 通过 | 通过 | 与原厂逐字节相同 | 81856279 |
| 归档 0x35236C7C（r31，仓库记录为真机验证） | 99099685 | 相同 | 通过 | 通过 | 相同 | 81856279 |
| 归档 0x81EF5A99（r31） | 99099685 | 相同 | 通过 | 通过 | 相同 | 81856279 |
| 归档 0x3F36A3C0（r31） | 99099685 | 相同 | 通过 | 通过 | 相同 | 81856279 |

card-wav 追加区（原厂长度之后的 48568 字节）：当前包与归档 0x81EF5A99、0x3F36A3C0 逐字节相同。与归档 0x35236C7C 只差 11 个字节，位于 0x44F6C3D8、0x44F6C44C、0x44F6C454，就是 cwburst 修复的三条门指令。

结论：变长封装（多 48568 字节）的结构与仓库记录为真机验证过的 0x35236C7C 相同。当前版本相对该先例的新增风险集中在 r32 底座差异和叠加层改动，不在封装结构。真机验证记录本身来自仓库文档，主审计组没有真机，无法独立确认。输出在 `docs/review/audit-evidence/package-compare.main.txt`。

### 4.3 跳板抽查

主审计组反汇编最终 MAIN 的 0x40A38000（spaf_defaults 入口 0）、0x40F411E8、0x40A38200（cwburst 门 1）、0x44F6C3D8、0x40A37000（liveguard）、0x44F6C330，与 A1 组报告第 4 节的描述一致。cwburst 门 1 的 kind 掩码是 0x02222040。

## 5. 尚未执行的项目

| 项目 | 状态 | 原因 |
|---|---|---|
| 慢速测试（61 项） | 待执行 | 耗时分钟级到小时级，排在子任务之后 |
| GUI 测试（6 个文件） | 待执行 | 需要 PySide6-Essentials 6.12.1 |
| z8-qemu 无头引导冒烟 | 执行中 | 见文末 |
| z8-qemu 菜单巡检 | 需用户确认 | 涉及界面按键操作 |
| GUI 数据构建、FFmpeg 构建、Windows EXE 构建 | 待执行 | 见后续记录 |
| 真机 | 不执行 | 未获授权 |

## 6. z8-qemu 无头引导冒烟（2026-12-15 23:40 前后）

| 项目 | 结果 |
|---|---|
| 命令 | `boot_smoke(build/aio/main.main, build/audit-qemu/boot-nocard, seconds=120)`，无 `--port`，无按键操作 |
| 耗时 | 120.8 秒 |
| checks | 208 项全部通过（门槛 200） |
| error、unexpected_native_stop | None |
| owned_qemu_stopped | True |
| stderr、EX 串口日志 | 无 panic，无 Z8_UNKNOWN |
| 末采样 | raw pipeline 88 帧，scanout 17 帧，MCU switch 2 帧，未掉电 |
| 加载的固件 | SHA-256 `8bfb5523…`，等于合成 MAIN |
| 仿真器 | `z8-qemu/.local/build/qemu-system-aarch64`，SHA-256 `0d388fde…`；MCU 镜像 EX.bi `8ce129fa…` |

这项测试证明：合成 MAIN 在仿真器里能启动到拍摄就绪状态，引导阶段没有崩溃。
它不证明：菜单、拍照、对焦、存储卡、实况照片、视频等功能正常，也不证明真机行为。
日志在 `build/audit-logs/qemu-boot-smoke.log`，现场在 `build/audit-qemu/boot-nocard/`。

## 7. 慢速测试（2026-12-15 23:50 到 00:00）

| 项目 | 结果 |
|---|---|
| 命令 | `uv run pytest -q -m slow -p no:cacheprovider --deselect tests/test_smoke.py::test_v5_extensions_menu_walk`，并排除 6 个 GUI 测试文件 |
| 结果 | 61 通过，329 取消选择，0 失败，用时 10 分 05 秒 |
| 含 QEMU 的测试 | `test_boot_smoke_final_package`、`test_execution_probe_chain_sites`、`test_boot_smoke_and_probe_with_empty_fenestra_card`、`test_execution_probe_with_safe_flag_enters_bypass`、`test_execution_probe_with_legacy_r17_card_activates`，全部通过 |
| 排除项 | `test_v5_extensions_menu_walk`（需要界面按键，等用户确认），`tests/test_gui_controller.py::test_generate_with_real_inputs`（需要 PySide6） |
| 带卡测试输入 | `build/cards/` 下的模板卡（符号链接到主检出，只读），由测试复制到临时目录后使用 |

`execution_probe` 类测试证明：合成新增的链头、链跳板、card-wav 桩等 6 个断点在引导和菜单流中都被执行到，带卡时 FENESTRA 控制块的状态与预期一致（空 FENESTRA 卡、SAFE.FLAG 旁路、旧版 r17 卡三种情形）。日志在 `build/audit-logs/pytest-slow.log`。

## 8. GUI 测试（2026-12-15 23:58）

| 项目 | 结果 |
|---|---|
| 命令 | `QT_QPA_PLATFORM=offscreen uv run --with PySide6-Essentials==6.12.1 pytest -q -p no:cacheprovider tests/test_gui_app.py tests/test_gui_shutter_sound.py tests/test_gui_shutter_audio.py tests/test_gui_data.py tests/test_gui_controller.py tests/test_gui_companion_tools.py` |
| 结果 | 326 通过，1 跳过，0 失败，用时 20 秒 |
| 跳过项 | `tests/test_gui_shutter_audio.py:627`，只在 Windows 执行的内嵌 FFmpeg 烟雾测试 |

## 9. 测试合计

| 范围 | 通过 | 跳过或排除 |
|---|---|---|
| 非慢速（不含 GUI） | 290（第二轮回填的更正：第一轮误写成 359，见第 21 节） | |
| 慢速（不含菜单巡检和 GUI） | 61 | 1 项菜单巡检待用户确认 |
| GUI（含 1 项慢速） | 326 | 1 项只在 Windows 运行 |
| 合计 | 746 | 2 |

在 WSL 离屏平台下通过的 GUI 测试不能证明 Windows 真实平台下的字体、几何和高 DPI 表现。

## 10. GUI 数据构建与精简 FFmpeg 构建（2026-12-16 00:05 到 00:15）

| 项目 | 命令 | 结果 |
|---|---|---|
| GUI 数据目录 | `uv run python scripts/build_gui_data.py --out build/gui-data` | 退出码 0，0.13 秒，43 个文件。与主检出 `build/gui-data` 逐文件比较，42 个哈希相同，只有 `model-info.json` 不同（主检出比目标提交新 7 个提交，含模型目录排序改动，属预期） |
| 精简 FFmpeg | `source tools/env.sh && uv run python scripts/build_ffmpeg_slim.py` | 退出码 0，4 分 22 秒（含下载 FFmpeg 9.0.2 源码并核对 SHA-256）。产物 4847104 字节 |
| 二进制可复现性 | 与主检出同一脚本早先的产物 `cmp` | 只差 3 个字节，位于 PE 头时间戳字段（文件偏移 0x80 到 0x82），其余逐字节相同。结论是功能可复现，不是逐位可复现 |
| Windows 版 ffmpeg.exe 在 WSL 运行 | `/tmp/opencode/ffmpeg-slim-audit.exe -version` | 可通过 WSL interop 运行。版本 9.0.2，clang 23.1.7。配置只含音频解码器、`aresample` 滤镜、唯一的编码器和封装器 `pcm_f32le`、协议 `file,pipe`，没有 ffprobe，没有 WAV 封装器，所以 WAV 文件头由图形界面程序自己写 |

## 11. 基础补丁的原厂内容检查（2026-12-16 00:20）

| 项目 | 结果 |
|---|---|
| 对象 | 在 worktree 重新生成的基础补丁 `Z_8_AIO_0501p1.patch`（1951745 字节，492545 条 data 记录，3122 条 copy 记录，data 共 2309903 字节） |
| 方法 | 主审计组自写脚本 `build/audit-exp-main/stock_leak.py`：把原厂 MAIN 的全部 8 字节窗口（8 个对齐相位，共 81807702 个）建成排序索引，对每条 data 记录的每个 8 字节窗口二分查找，命中后核对后续 8 字节，命中再向两侧延伸 |
| 结果 | 长度不小于 16 字节的原厂子串命中数是 0 |
| 结论 | manifest 里「不携带原厂固件内容」的说法在 16 字节阈值下成立。短于 16 字节的原厂片段（被替换的单条指令、记录头等）按设计存在 |

输出在 `docs/review/audit-evidence/stock-leak.main.txt`。耗时 6 分 29 秒。

## 12. 截止点之后的维护者验证记录（不是本审计执行的验证）

审计截止提交 `bb910332` 的 `release-manifest.json` 里 `device_verified` 是 false。审计期间，维护者在另一个会话完成了人工模拟器验证和真机核验，并把记录提交到主检出的 main 分支。主审计组只读取了这些记录，没有参与执行，也无法独立复核真机结果。

| 项目 | 记录内容 | 来源 |
|---|---|---|
| 提交 | `fdbd9b800ec1a59473d087442a11899f34d8fb7d`，2026-12-16 00:44 | 主检出 `git show fdbd9b8` |（历史改写前是 83c9ed6，见第二轮更正）
| 被测产物 | Build ID `0xF9CAEA98`（默认组合），升级包 SHA-256 `1abff5b6…`，与本审计在 worktree 复现的产物相同 | 同上 |
| manifest 改动 | `device_verified` 从 false 改为 true | 同上 |
| z8-qemu 交互核验 | V5 到 V10、会话乙 V7、会话丙 SAFE.FLAG。会话甲 62 次按键，520 项检查全过，零 panic | `docs/manual-verification.md` 第九节第 4 小节 |
| 真机 | D1 到 D8 加两类 QData 模型，用户签收。记录写明「不是严谨的全覆盖测试」 | 同上第 5 小节 |
| 真机已解决问题 | r31 的 HDF 连拍假死、S&Q 机内回放失败，在本版没有再出现 | 同上 |
| 真机未解决问题 1 | 胶片颗粒与 HDF 对原厂 HLG 照片和 NFP 的 SDR HEIF 照片不生效，或时生效时不生效（D8 场景 4 未通过） | 同上 |
| 真机未解决问题 2 | 一组 JPEG 连拍里只有部分照片带 HDF，原因未确认（D8 场景 1） | 同上 |
| 未做 | Windows 图形界面程序的界面核验 | 同上 |

本审计对这条记录的使用方式：
- 放行判断里，「真机验证通过」只对 Build ID `0xF9CAEA98` 成立，并且只到维护者签收的范围。其余 1919 种组合没有真机记录。
- 两个未解决问题的来源是维护者的真机报告。本审计没有在模拟器里复现它们。
- 该记录引用了本审计 worktree 里的测试日志（`build/audit-logs/`），这些日志的原始内容与本文件第 3、7、8 节一致。

## 13. z8-qemu 固定按键菜单巡检（2026-12-16 04:30，用户已批准）

| 项目 | 结果 |
|---|---|
| 命令 | `uv run pytest -q tests/test_smoke.py::test_v5_extensions_menu_walk` |
| 用时 | 240 秒 |
| 结果 | 通过。12 步固定序列（menu、left、down×4、ok、ok、ok、left、down、ok）全部送达，进入 Z8 扩展、实况照片、胶片模拟/HDF 页，`final.png` 生成，模板卡 `build/cards/v5-lut-r31.raw` 哈希不变，无 panic |
| 无卡变体 | 没有执行。`menu_walk_smoke` 的 `card` 是必填参数，工具只支持带卡启动 |

这项测试证明固件在仿真器里能按固定序列走完扩展菜单且末页不卡死。它不证明页面内容和功能正确（测试自己的说明也这样写）。日志在 `build/audit-logs/qemu-menu-walk.log`。

## 14. 测试合计（最终）

| 范围 | 通过 | 跳过或排除 |
|---|---|---|
| 非慢速（不含 GUI） | 290（第二轮回填的更正：第一轮误写成 359，见第 21 节） | |
| 慢速（不含 GUI） | 62（61 加菜单巡检 1） | |
| GUI（含 1 项慢速） | 326 | 1 项只在 Windows 运行 |
| 合计 | 678（更正后） | 1 |

## 15. 更正：主审计组 xref.py 的缺陷与复核（2026-12-16 04:45）

A2 组指出主审计组的交叉引用工具 `build/audit-exp-main/xref.py` 第一版有两个缺陷：B/BL 掩码只匹配 `b`，漏掉全部 `bl`；B.cond 掩码把 imm19 的最高位算进了比较，对大负偏移的分支会漏。工具已修正。用修正后的工具复核第 4.1 节：

| 项目 | 第一版结果 | 修正后结果 |
|---|---|---|
| 进入 0x41184D8C 块的直接分支 | 只有 0x41184D3C 的 `b.eq` | 相同，另外没有 `bl` 指向块内地址 |
| 函数 0x41184CF0 的调用者 | 没有检查 | 两个：0x40D6AEA8（`mov w0, wzr`，模式 0）和 0x40D6AFAC（`mov w0, #1`，模式 1） |
| 两个调用点与原厂比较 | 未比较 | 逐字节相同 |

结论不变并加强：拷贝终点块属于正常引导路径，由模式 1 的调用经 `b.eq` 进入。C 组和 D 组的实验如果用过早先版本的 xref.py，「没有调用者」一类的否定结论需要按修正版重看。主审计组已把这一点通知相关组。

## 16. 第二次更正 xref.py 与补充交叉复核（2026-12-16 09:40）

- B.cond 的判据改为 `(w & 0xFF000010) == 0x54000000`。上一版会把 `mov w0, w23` 这类 ORR（移位寄存器）指令误判为条件分支。误判只会多报，不会漏报，所以此前的否定结论不受影响。重跑第 4.1 节和第 15 节的检查，结果相同。
- PCNNP 的两张登记表（文件偏移 0x4B1E330 和 0x4B1E258，VA 0x4567E330 和 0x4567E258）：全镜像没有任何 `adrp` 加 `add` 或 `adrp` 加 `ldr` 指向它们。D 组「没有定位到读取登记表的代码」这项保持未验证，访问方式应是基址加索引或指针字段。
- QData 装载函数 0x40C91F3C 有 4 个 `bl` 调用点（0x40CC71F8、0x40CC721C、0x40CC7248、0x40CC7308），都在 0x40CC71xx 附近的同一个初始化函数里。

## 17. 各项验证的最终执行状态

| 项目 | 状态 | 说明 |
|---|---|---|
| 子模块完整性 | 已执行 | `git submodule status` 10 个子模块都在目标 gitlink |
| 静态检查 ruff | 已执行 | 见第 3 节 |
| 非慢速测试 | 已执行 | 290 通过（更正后） |
| 慢速测试 | 已执行 | 62 通过（含菜单巡检） |
| GUI 测试 | 已执行 | 326 通过，1 项只在 Windows 运行的跳过 |
| 底座构建 | 已执行 | 哈希与固定值一致 |
| 完整合成 | 已执行 | 哈希与冻结值一致 |
| 冻结流水线（补丁、组合表、manifest） | 已执行 | 逐字节一致 |
| 固件补丁审计 | 已执行 | B 组和主审计组分别独立做字节级完整性检查 |
| 模型组合验证 | 已执行 | D 组独立枚举 1920 项，零不一致 |
| 升级包生成与结构检查 | 已执行 | 用户侧 build 和 verify 由 E 组做 250 个对抗用例；封装结构由 B 组和主审计组核对 |
| QEMU 自动化冒烟 | 已执行 | 无头引导冒烟、断点探针、三种带卡情形，全部通过 |
| QEMU 交互核验（固定按键序列） | 已执行，用户批准 | 带卡 V5 12 步巡检通过 |
| GUI 数据构建 | 已执行 | 43 个文件 |
| FFmpeg 构建 | 已执行 | 功能可复现，见第 10 节 |
| Windows GUI EXE 构建 | 没有执行 | 见下 |
| EXE 启动和基本功能 | 没有执行 | 依赖上一项 |

Windows GUI EXE 构建没有执行的原因：`scripts/build_gui_exe.ps1` 在 Windows 的 `%TEMP%\z8modfusion-gui-build` 固定目录里暂存构建环境，启动时先删除该目录。审计期间主检出上有另一个会话在重建 exe，两个构建同时运行会互相破坏暂存目录。替代验证：WSL 侧的两项前置（GUI 数据目录、精简 FFmpeg）已在目标提交下构建并与主检出记录比较；Windows 侧的历史构建记录见 `docs/analysis/gui-exe-build.md`。仍存在的风险：目标提交对应的 exe 没有经过本审计验证。

## 18. G 组报告的环境异常

G 组在机器满载时运行变异实验，观察到 5 次 pytest 进程段错误和 20 个作业的确定性校验失败（CRC、SHA-1、哈希不符），空闲时重跑全部通过，根因没有查明。主审计组自己的全部运行（底座、合成、冻结流水线、678 项测试、QEMU）没有遇到不确定结果。记为 `AUDIT-M-05`。

# 第二轮：bb910332 到 47ae8cc

第二轮目标提交：`47ae8cced5ff0316af1da176475bd0fd676d517f`（main，origin/main 相同）。审计时间 2026-12-16。worktree 已快进到该提交。

## 19. 第二轮基线（2026-12-16 12:30 前后）

| 项目 | 命令 | 结果 |
|---|---|---|
| 非慢速测试（不含 GUI 6 个文件） | 同第 3 节 | 328 通过，62 取消选择，0 失败，198 秒 |
| GUI 测试 | 同第 8 节 | 313 通过，1 项只在 Windows 运行的跳过，22 秒 |
| 合成（默认组合） | `compose(out_dir=build/audit-r2-aio)` | main.main `8bfb5523…`，升级包 `1abff5b6…`，Build ID `0xF9CAEA98`，与第一轮相同 |
| GUI 数据目录 | `build_gui_data.py --out build/audit-r2-gui-data` | 43 个文件。与第一轮在 bb910332 构建的目录逐文件比较，只有 model-info.json 和 release-manifest.json 不同 |
| 固件链路输入 | `git diff --stat bb910332 47ae8cc -- src/z8aio scripts rules refs model-combinations.json assets tools-src` | 空 |
| release-manifest.json | `git diff` | 只有 device_verified 从 false 改成 true |

测试数量与 rebase 后在 b448739 上的运行相同（都是 328 加 313）。比第一轮在 bb910332 上的 359 加 326 少 44 项，变化来自第一轮之后主分支对测试文件的增删和合并。

日志：`build/audit-logs/round2-nonslow.log`、`round2-gui.log`、`round2-baseline.log`。



## 20. 第二轮用户侧套件复现（2026-12-16 14:40 前后）

| 项目 | 结果 |
|---|---|
| 套件组装 | `uv run python scripts/build_release_kit.py build/audit-r2-kit`，退出码 0 |
| 用户侧 build | 套件目录下 `env -i PATH=/usr/bin:/bin /usr/bin/python3 -I -O -B scripts/release_firmware.py build`，退出码 0，7 步全过，7.5 秒 |
| 产出 | 升级包 SHA-256 `1abff5b6…`，与 manifest 的 output.sha256 相同 |
| 用户侧 verify | 退出码 0，PASS，36 项里 1 项 NOT_RUN（alternate_decoder） |
| 套件 README | 写「本版本 05.01.p1 已通过真机验证」，与 manifest 的 device_verified 为 true 一致 |

日志在 `build/audit-logs/round2-kit.log`，套件文件哈希清单在 `round2-kit.sha256`。

## 21. 第二轮对第一轮数字的更正（2026-12-16）

H2 组在第二轮指出，第一轮第 3 节和第 9 节把非慢速测试算成 359 项是重复计数。第一轮第一次运行得到 266 通过、16 失败、8 错误；把复现的补丁放到预期路径后重跑 `tests/test_release_tool.py` 得到 93 通过，其中 69 项在第一次运行里已经通过并计入 266。去重后的非慢速通过数是 266 加 24 等于 290。三轮合计是 290 加 62 加 326 等于 678，第一轮写的 746 和 747 应为 678。上面第 3、9、14、17 节的表格已按更正后的数字回填，原始日志没有改动。

同一次更正：第一轮引用的签收提交 83c9ed6 在 main 的历史改写后变成 fdbd9b8，内容只差三个文件里各 2 行的「视频后期」字样。本目录各文件里的引用已统一改成 fdbd9b8，并在第一处加了说明。

还有一处需要维护者知悉：四份项目文档（manual-verification 第九节等）写「V5 固定 12 步按键巡检没有在这个冻结上执行」，那是 2026-12-16 00:44 之前的状态。用户批准后，主审计组在 04:30 执行了这项巡检并通过，见第 13 节。记为 AUDIT-H-26。

