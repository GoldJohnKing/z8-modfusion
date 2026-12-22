# 人工核验清单（z8-qemu 与真机通用）

日期：2026-12-13。2026-12-15 按底座更换更新，2026-12-16 按真机验证签收更新，2026-12-22 按 z8-extended 底座和卡上模型文件方案更新。本文当前对应在 z8-extended C 4.71 底座（提交 `80f3a63`）上合成的 05.01.p1，被测产物是 `build/aio-z8ext/main.main` 与 `build/aio-z8ext/Z_8_AIO_0501p1.bin`。第三节到第九节是被测产物还在 `build/aio/` 下的 r32 底座合成时的规程和记录，作为历史保留，当前的做法在第一、二、十、十一节。具体 SHA-256、文件大小与 Build ID 以 `BASELINE.md` 冻结表和 `release-manifest.json` 为准，本文不重复抄录。

当前状态说明（2026-12-22 计划丙完成更新）：发布侧按 z8-extended 底座的合成重建，补丁、`card-models.json` 和 `release-manifest.json` 都是新的，`device_verified` 是 `false`，固件不再写模型。合成 MAIN 没有变（Build ID `0x5503F436`，SHA-256 `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f`）。在这份合成上，z8-qemu 自动化冒烟 V1 到 V4 全部通过，其中 V3b 在 `FENESTRA/`、`FWEXT/` 和卡根三个位置各测一次，V3d（空 `FWEXT` 卡激活）已经写成自动化测试，结果见第十一节。交互核验（V5 到 V10）和真机分阶段验证（`docs/plan-device-stages.md` 的 D1 到 D10）由用户在完整包上执行，都没有做。存储卡的目录名改为 `FWEXT`，从 r32 或 r31 的 05.01.p1 升级时把 `FENESTRA` 改名为 `FWEXT`，不并存。

当前状态说明（2026-12-21 换 z8-extended 底座更新）：计划乙把 `compose()` 从 V71.7-r32 换到 z8-extended C 4.71 底座（提交 `80f3a63`），固件身份保持 05.01.p1。合成的 Build ID 是 `0x5503F436`，MAIN 81,874,944 字节，SHA-256 `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f`，固定值见 `BASELINE.md` 的「05.01.p1 合成」一节。这个合成只做了机器侧的自动化项（V1 到 V4）和完整测试套件，结果见第十一节。交互核验、真机分阶段验证和发布物重建没有做，它们属于计划丙。计划乙的 worktree 里 `build/aio/` 仍是 r32 底座的合成，新的合成由 `compose()` 写到 `build/aio-z8ext/`。第三节到第九节的被测产物、命令和结果都是 r32 底座时期的，作为历史保留，当前的做法在第一、二、十、十一节。

当前状态说明（2026-12-16 真机验证签收更新）：当前冻结的 Build ID 是 `0xF9CAEA98`（r32 底座加两类自动模式对象分类模型）。用户于 2026-12-15 完成 z8-qemu 交互核验（V5 到 V10、会话乙 V7、会话丙 `SAFE.FLAG`），并按阶段确认真机分阶段验证 D1 到 D8（含两类自动模式对象分类模型）已验证后签收。D8 场景 4 未通过，场景 1 有新问题，用户知道这两项之后仍然要求把 `device_verified` 改为 `true`，清单已于 2026-12-16 修改。这次验证不是严谨的全覆盖测试，没有逐项结论，用户报告的问题见第九节。Windows 图形界面程序的界面核验待做。下面各段是历史状态说明，只对各自注明的构建有效。

当前状态说明（2026-12-15 换 V71.7-r32 底座重冻结更新）：底座从 V71.7-r31 换成 V71.7-r32，固件身份保持 05.01.p1，当前冻结的 Build ID 是 `0x81EF5A99`，`release-manifest.json` 的 `device_verified` 已置回 `false`。下文 2026-12-13 与 2026-12-14 的通过记录都只对 r31 底座的构建有效。r32 底座换了文本链处理器（`0x401EC618`）、诊断页字样（`C 4.17`）、胶片模拟子菜单（13 行，新增「RAW 预览应用」）与 S&Q 子菜单（13 行，去掉静音开关），下文各节的通过标准已按 r32 更新。按 2026-12-15 的决定，交互核验（V5 到 V10，含 V5b、V8 的黑边核对与 V9 的制式帧率联动）由用户在模拟器里人工完成，代理不做；真机阶段在 D1 到 D7 之外新增 D8（r32 的新功能），`0x3F36A3C0` 没有做完的两项复验并入 D5 与 D7。本版的自动化结果见第六节，r32 新功能的人工核验步骤见第七节，交给用户的事项见第八节，各项结果随进度记入第五节。

当前状态说明（2026-12-14 扩展拍摄菜单库修复重冻结更新）：上一轮结论见下文（基线 `0x1F84ADA1` 全项、`0x35236C7C` 复验、`0x97FB20DB` 发布拆分）。2026-12-14 修复「扩展拍摄菜单库开关不持久化」（spaf 层劫持 DS 条目 `0x0200054B`/`0x02001D76`，分析见 `docs/analysis/extbank-persistence.md`）并重冻结为 Build ID `0x6BBE681E`。本机已完成 `tests/test_smoke.py` 全部 28 项自动化冒烟（含变长包引导、带卡探针、`SAFE.FLAG` 旁路、链上执行证据）。拍摄就绪模式人工核验（V6 默认全开复验）与扩展拍摄菜单库开关的交互验证待做：按本仓规定，涉及界面导航与按键的步骤须先提交用户确认后再执行。

当前状态说明（2026-12-14 更新）：上一冻结构建（05.01.p1，Build ID `0x1F84ADA1`）已于 2026-12-13 完成 z8-qemu 自动化前置（V1 到 V4，含 V3b 与 V3c）、交互会话甲（V5、V6、V8、V9、V10）、会话丙（`SAFE.FLAG` 安全旁路）以及真机分阶段验证 D1 到 D7（含转入 D5 的 V7 自定义快门音与 D4 五类主体识别模型，不含动态 Zf 颗粒）。2026-12-14 合入 `spaf` 默认全开跳板并重冻结为 Build ID `0x35236C7C` 后，新固件已通过 z8-qemu 自动化冒烟与执行探针（V1、V2、V3）、拍摄就绪模式人工交互核验（照片 `a` 组 10 项与视频 `g` 组 7 项默认全勾选、切换即时刷新正常、日志零 panic 与零 `Z8_UNKNOWN`）以及真机复验签收，`release-manifest.json` 的 `device_verified` 已更新为 `true`。动态 Zf 颗粒需要用户自备 `ZF_GRAIN.BIN`，目前没有公开的 `ZF_GRAIN.BIN` 获取方法和途径，所以这项功能无法在真机上验证。

按本仓 `AGENTS.md` 规定，所有涉及 z8-qemu 界面导航、按键操作或快门触发的核验，必须先把启动命令、按键步骤和预期画面提交给用户。获得用户明确确认后，由用户通过 Web 控制台操作，或按用户确认的按键步骤执行。

## 一、存储卡架构变化与老卡迁移规则

底座从 fenestra-z8 换成 z8-extended 之后，存储卡的目录名从 `FENESTRA` 改为 `FWEXT`。V71.7-r31 起移除了旧版 Fenestra 用户态插件框架，改为纯内核态实现，z8-extended 沿用这种做法，全部功能直接在固件里。存储卡准备方式有以下四项。

1. 新卡激活：不需要 `STARTUP-Z8.0` 和任何 `.wlm` 文件。只需在存储卡根目录建立 `FWEXT` 目录，相机开机探测到该目录后就会自动启用全部扩展功能。图形界面程序生成固件时会在输出目录建好这个文件夹，并放入所选的模型文件。如果卡上没有 `FWEXT` 目录，扩展功能会进入安全旁路并保持休眠，单点主体检测（spaf）与自定义快门音（card-wav）仍保持工作。也可以在机内「Z8 扩展设置」的安全旁路页面里选择「在存储卡创建 FWEXT 目录」。
2. 从 r32、r31 的 05.01.p1 升级：把卡上的 `FENESTRA` 目录改名为 `FWEXT`，不要两个并存。z8-extended 在两个目录都在时从 `FWEXT` 读配置，只有一个例外：4 个人脸模型文件在 `FWEXT` 里凑不齐、`FENESTRA` 里齐全时，这 4 个文件转到 `FENESTRA` 读（`core/runtime/cardslot/paths.h`）。目录里原有的双槽配置文件（`live-z8.0`、`FLMSIM0.CFG`、`FXLUT0.CFG`、`SLTCARD0.CFG`、`SCSEL0.CFG`、`PORTRAIT0.CFG` 等）继续读取。只保留 `FENESTRA`、不改名时，z8-extended 把它当兼容路径，V3 用的 `fen-empty-r31.raw` 就是这种卡。
3. 从 05.00.p1（r17）升级：`FENESTRA` 目录里的双槽配置文件被读取，旧的 `STARTUP-Z8.0` 与五个 `.wlm` 文件被忽略，不阻止激活，用户可以删除。V3c 的模板卡 `fen-legacy-r17.raw` 模拟的就是这种卡。旧版的 r17 六文件清单与哈希表已废弃并移除，卡构建器重建这张卡时要用 `--r17-legacy-dir` 指出这六个文件所在的目录（裁定 R67，见第二节）。
4. 物理安全旁路标志：旧版 `BOOT-Z8.FLAG` 已失效。需要临时关闭全部扩展功能进行排查时，在存储卡根目录或 `FWEXT` 目录内放一个 `SAFE.FLAG` 文件（模板卡里写入的是 5 字节的 `SAFE\n`）。相机开机检测到 `SAFE.FLAG` 后会强制进入安全旁路，旧的 `FENESTRA/SAFE.FLAG` 位置也生效（V3b 的三个位置都测过，见第十一节）。恢复使用时，必须用电脑或读卡器从存储卡外部删除 `SAFE.FLAG`，然后重启相机。机内安全旁路页第 1 行仅显示只读提示，按 OK 键不会删除该文件。

## 二、机器侧自动化前置（V1 到 V4）

在发起人工交互核验前，机器侧先完成静态检查、构建期机械校验以及 z8-qemu 自动化冒烟。全部模板卡均由 `tools-src/exfat-inject/build_r31_card.py` 生成，并经 `fsck.exfat -v` 退出码 0 与 `z8-qemu/tools/inspect_virtual_exfat.py` 双重验收。由于 `build/cards/` 属于 git 忽略目录，若本地缺失模板卡，可执行 `uv run python tools-src/exfat-inject/build_r31_card.py --preset all` 重新生成全部基准模板卡。这条命令要加 `--r17-legacy-dir DIR`，指向存放 r17 六个文件（`STARTUP-Z8.0` 和五个 `.wlm`，共 127,988 字节）的目录，因为 `fen-legacy-r17` 预设读这六个文件，它们随 fenestra-z8 子模块离开了仓库（裁定 R67）。主检出 `refs/fenestra-z8/research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/` 下有这六个文件，只读它。不带这个参数时 `--preset all` 报 `FileNotFoundError`，一张卡也不写。用它重建的 `fen-legacy-r17.raw` 与 `build/cards/fen-legacy-r17.raw` 的 SHA-256 相同（`6fd317258b171821280e37ca27b5443bd71ebc643231b043c40c7beb7d34c0b7`）。在计划乙的 worktree 里，这条命令和任何一条生成模板卡的命令都要加 `--template`，指向主检出的空白模板卡，原因见第十节第 3 小节。同一个 worktree 里 `build/cards` 是指向主检出 `build/cards/` 的链接，生成模板卡的命令还要加 `--out-dir`，把输出卡写到仓库之外的目录（例如 `/tmp/opencode/cards`），否则会写进主检出。每次运行均先将模板卡稀疏复制到临时路径再挂载，不直接挂载 `build/cards/` 下的只读基准模板卡。

| 编号 | 核验内容 | 虚拟卡输入（挂载临时副本） | 通过标准 |
|---|---|---|---|
| V1 | 无卡安全旁路引导冒烟 | 无卡 | 208 项检查全过，零 panic，零 Z8_UNKNOWN，干净退出并到达拍摄就绪 |
| V2 | 无卡安全旁路六级文本链执行探针 | 无卡 | r32 底座：`0x4032DB6C`、`0x4032E130`、`0x44F6D0F8`、`0x40A32040`、`0x40A35000`、`0x401EC618` 六个链位点全部命中（r31 底座的处理器位点是 `0x401EC470`，r32 平移到 `0x401EC618`）。z8-extended 底座的合成：`0x4032DB6C`、`0x4032E130`、`0x44F6D0F8`、`0x44F71040`、`0x44F71800`、`0x401EE070` 六个链位点全部命中 |
| V3 | 带空 `FENESTRA` 目录激活态冒烟与探针 | `build/cards/fen-empty-r31.raw` | 引导冒烟满足 V1，六级文本链全部命中，经 qtest 读取 `0xA1171B090` 确认 `magic = 0x31464E5A`、`boot_phase = 2`、`safe_bypass = 0`、`enabled_mask = 0x3F`（z8-extended 底座是 `0x1FF`） |
| V3b | 带 `SAFE.FLAG` 的负向安全旁路探针，三个位置各做一次（设计 D32）：`FENESTRA/SAFE.FLAG`、`FWEXT/SAFE.FLAG`、卡根 `SAFE.FLAG` | `build/cards/fen-safe-r31.raw`、`build/cards/fwext-safe.raw`、`build/cards/root-safe.raw` | 六级文本链全部命中，经 qtest 读取 `0xA1171B090` 确认 `magic = 0x31464E5A`、`boot_phase = 3`、`safe_bypass = 1`、`bypass_reason = 2`、`enabled_mask = 0` |
| V3d | 带空 `FWEXT` 目录激活态冒烟与探针，对应图形界面程序新建的目录（设计 D32） | `build/cards/fwext-empty.raw` | 引导冒烟满足 V1，六级文本链全部命中，`magic = 0x31464E5A`、`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`active_drive = 1`、`c64_status = 3` |
| V3c | 老卡兼容探针（含旧 `STARTUP-Z8.0`、五个 `.wlm` 与既有 `*.CFG`，无 `SAFE.FLAG`） | `build/cards/fen-legacy-r17.raw` | 六级文本链全部命中，确认 r32 忽略旧插件文件并正常激活（`boot_phase = 2`、`safe_bypass = 0`、`enabled_mask = 0x3F`，z8-extended 底座是 `0x1FF`） |
| V4 | 读卡区间证据 | `build/cards/fen-empty-r31.raw` | 使用 `tools/preadlog.so` 记录带卡 `boot_smoke` 的全部读偏移，确认读卡区间命中 `FENESTRA` 目录簇，证明退出安全旁路来自真实读卡。r32 底座的记录在第六节第 2 小节，z8-extended 底座的合成的记录在第十一节第 2 小节 |
| V4（`FWEXT` 变体） | 读卡区间证据，目录换成 `FWEXT` | `build/cards/fwext-empty.raw`（SHA-256 `a893c7c5f97e67e9012f85f520cb7ef9537c50182a5e2ece062bb8588cb73ae2`，按第十节第 3 小节的命令重建时写到仓库之外的 `/tmp/opencode/cards/`，内容相同） | 做法同 V4。固件读到卡根目录里 `FWEXT` 的目录条目集（`0x340200` 处的扇区），向 `FWEXT` 目录簇（`0x400000`）写一次，运行后卡上多出 `FWEXT/SCSEL1.CFG`。做法与实测记录见第十节第 3 小节 |

2026-12-22 说明：上表 V2、V3、V3c 三行和 V4 行最初是 r32 底座的通过标准，记录在第六节。z8-extended 底座的合成（Build ID `0x5503F436`）上，链位点有三处变了，是两个自有单元的地址和处理器地址，`enabled_mask` 由 `0x3F` 变成 `0x1FF`，其余标准不变。V3b 的三个位置和 V3d 是 2026-12-22 补的测试（设计 D32）。实测值见第十一节。

此外，构建期与单元测试强制检查底座哈希复现、双菜单位点纯净、spaf 32 个直通桩钩子剔除、单写者与身份区边界、新字符串 ID 区间（`0xFAD` 与 `0xFAE` 到 `0xFC2`）以及 liveguard 与 N-RAW 跳板的 Unicorn 执行等价。

## 三、z8-qemu 交互核验规程（V5 到 V10）

本节的交互项全部由用户人工执行。这是 2026-12-15 的决定，代理不做界面导航、按键与快门操作。代理只做第二节的自动化项，以及整理本节的按键步骤与预期画面。

以下只读模板卡保存在 `build/cards/` 目录，都已经通过 `fsck.exfat -v` 退出码 0 验收（第三张为可选的补充检查卡）。

- `build/cards/v5-lut-r31.raw`：包含 `FENESTRA/WarmFilm.cube`（9 阶 3D LUT，19,768 B，满足 r31 2 MiB 上限与命名规范），用于 V5、V6、V8、V9、V10。
- `build/cards/v7-wav-r31.raw`：包含空 `FENESTRA` 目录与 `CUSTOM_SOUND/test_shutter.wav`（48 kHz、立体声、16-bit PCM、48,044 B），用于 V7。
- `build/cards/fen-safe-r31.raw`：包含 `FENESTRA/SAFE.FLAG`（内容 `SAFE\n`），用于可选补充检查安全旁路界面。

### 1. 启动前准备与命令

每次交互启动前，先用稀疏复制把模板卡复制到 `/tmp/opencode/` 临时路径，再把临时副本传给 `--card`。启动命令在仓库根目录执行，`<MAIN_SHA256>` 替换为 `sha256sum build/aio/main.main` 输出的 64 位十六进制哈希。

会话甲（覆盖 V5、V6、V8、V9、V10）：

```sh
cp --sparse=always build/cards/v5-lut-r31.raw /tmp/opencode/v5-run.raw
rm -rf /tmp/opencode/v5-ui-out
z8-qemu/.local/venv/bin/python z8-qemu/tools/run_native.py \
  --firmware build/aio/main.main \
  --experimental-main-sha256 <MAIN_SHA256> \
  --mcu z8-qemu/.local/firmware/EX.bi \
  --qemu z8-qemu/.local/build/qemu-system-aarch64 \
  --raw z8-qemu/.local/sensor-14bit.raw \
  --card /tmp/opencode/v5-run.raw \
  --output /tmp/opencode/v5-ui-out \
  --port 8778 --native-controls --seconds 1800
```

会话乙（覆盖 V7 快门音与读卡证据）：

```sh
cp --sparse=always build/cards/v7-wav-r31.raw /tmp/opencode/v7-run.raw
rm -rf /tmp/opencode/v7-ui-out /tmp/opencode/v7-pread.log
PREAD_LOG=/tmp/opencode/v7-pread.log \
LD_PRELOAD="$(pwd)/tools/preadlog.so" \
z8-qemu/.local/venv/bin/python z8-qemu/tools/run_native.py \
  --firmware build/aio/main.main \
  --experimental-main-sha256 <MAIN_SHA256> \
  --mcu z8-qemu/.local/firmware/EX.bi \
  --qemu z8-qemu/.local/build/qemu-system-aarch64 \
  --raw z8-qemu/.local/sensor-14bit.raw \
  --card /tmp/opencode/v7-run.raw \
  --output /tmp/opencode/v7-ui-out \
  --port 8778 --native-controls --seconds 1800
```

可选会话丙（核对 `SAFE.FLAG` 安全旁路页面）：将上述会话甲命令中的模板卡替换为 `build/cards/fen-safe-r31.raw`，临时副本改为 `/tmp/opencode/safe-run.raw`，输出目录改为 `/tmp/opencode/safe-ui-out`。

打开浏览器访问 `http://127.0.0.1:8778`，等待页面进入拍摄就绪状态后按下列步骤逐项核验，并逐项记录结果（通过或异常现象）。

### 2. V5：扩展菜单入口、七个子页与版本信息

按键步骤：

1. 按 `menu` 打开主菜单，按 `left` 切到左侧标签栏，连续按 4 次 `down` 移到第 5 个标签（设置菜单），再连续按 2 次 `ok`。第 1 次 `ok` 进入设置菜单并选中第 0 行，第 2 次 `ok` 进入 `Z8 Extensions`（中文界面为 `Z8 扩展设置`，页面编号 `0x5D5` 根页）。
2. 在根页按 1 次 `ok` 进入第 0 行实况照片子页，观察内容后按 `left` 返回根页。接着按 1 次 `down` 和 1 次 `ok` 进入第 1 行胶片模拟与 HDF 子页。上述 12 步固定按键序列已固化为自动化冒烟测试 `tests/test_smoke.py::test_v5_extensions_menu_walk`。
3. 按 `left` 返回根页后，依次选定并进入其余 4 个子页（第 2 行 3D LUT 调色、第 3 行 C64 滤镜槽、第 5 行慢与快动作 S&Q、第 6 行诊断与恢复默认），每次进入后观察内容再按 `left` 返回根页。
4. 在根页移到第 4 行竖屏录像，按 `ok` 切换开关状态。
5. 再次进入第 1 行胶片模拟与 HDF 子页，检查动态 Zf 颗粒设置项（胶片颗粒、颗粒强度、颗粒尺寸、颗粒锐度）、光学柔焦 HDF 设置项（强度档位与三风格选项），以及第 8 行的「RAW 预览应用」（r32 新增，可在关闭、仅 HDF、HDF 加颗粒三档之间切换）。这一项是 V5b。
6. 再次进入第 6 行诊断与恢复默认子页，核对第 1 行固件字样。
7. 连续按 `left` 退回设置菜单第 0 行，按 1 次 `up` 绕回最底部的固件版本行，按 `ok` 打开相机固件版本页。

预期画面与通过标准：

- 设置菜单第 0 行显示 `Z8 Extensions`（或 `Z8 扩展设置`），共 45 行，原厂设置行顺序完整无错位。
- `Page 0x5D5` 的七个视图（根页加六个子页）全部可正常进入与返回，无卡死、无花屏、无字符缺失。
- 胶片模拟子页可见动态 Zf 颗粒参数以及光学柔焦 HDF 三风格（标准、黑柔、白柔）。子菜单共 13 行，第 8 行是「RAW 预览应用」（V5b）。
- 诊断页第 1 行显示 `C 4.17 Pure EL1 +USB`。该字符串为上游 r32 固定文案，不读取整合层版本号。r31 底座显示的是 `C 4.16`。
- 相机固件版本页显示整合版本 `05.01`（对应 `05.01.p1` 身份）。
- 如执行可选会话丙（`SAFE.FLAG` 卡），进入 `Page 0x5D5` 后显示安全旁路状态（扩展已休眠，0 占用），第 1 行显示「删除卡上 SAFE.FLAG 后重启」只读提示，按 OK 键不执行删除。

### 3. V6：主体检测勾选页（覆盖菜单共存与标题独立性）

按键步骤：

1. 按 `left` 返回左侧标签栏，移到第 3 个标签（自定义设定菜单，铅笔图标），按 `right` 进入 `a` 对焦分组。
2. 向下滚动到第 17 行（`Active subject detection options` 或对应主体侦测选项条目），按 `ok` 进入勾选页。
3. 观察页面标题、文字显示与默认勾选状态，按 `ok` 切换任意一项侦测对象开关，观察页面刷新情况，然后按 `left` 返回并进入 `g` 视频分组对应勾选页复核。

预期画面与通过标准：

- custom96 第 17 行与原厂行正常共存，行间无空行、无乱码。
- 勾选页标题显示 spaf 自身标题文本（字符串 ID `0xFAD`），未混入 r32 扩展菜单标题。
- 首次进入时照片 `a` 组 10 项与视频 `g` 组 7 项默认全部勾选。
- 切换勾选项后页面立即刷新，无需移动光标。

### 4. V8：照片 LUT 选择页

按键步骤：

1. 返回左侧标签栏，移到第 1 个标签（照片拍摄菜单，相机图标），按 `right` 进入照片拍摄菜单。
2. 按 `up` 快捷绕到底部或向下滚动到第 47 行（`Select LUT` / `选择 LUT`），按 `ok` 进入 `Page 0x5D6`。
3. 在列表选中根目录 LUT 分类并按 `ok`，确认列表出现 `WarmFilm.cube`，可选中后按 `left` 退出。

预期画面与通过标准：

- 照片菜单第 47 行正常进入 `Page 0x5D6`，页标题显示 LUT 选择页自身标题（不串入 spaf 或其他菜单标题）。
- 目录扫描列出 `WarmFilm.cube`，界面操作无报错或死机。
- 页面外圈没有黑色露边，返回分类页时个别行也不被黑框遮住。上游 r32 声称已修复这个问题（上游 Issue #2），这里只核对模拟器里的画面，真机结论归 D8。

### 5. V9：原生慢与快动作 S&Q 入口与快捷键绑定

按键步骤：

1. 返回左侧标签栏，移到第 2 个标签（视频拍摄菜单，摄影机图标），按 `right` 进入，滚到第 45 行进入慢与快动作 S&Q 页（`Page 0x551`），查看升格与降格模式选项后按 `left` 返回。
2. 切换到自定义设定菜单的 `g` 视频分组，依次打开 `g2` 自定义控制（查看第 94 项）与 `g1` 自定义 i 菜单（查看第 39 项），尝试选择 S&Q 项并观察图标与标签。

预期画面与通过标准：

- 视频菜单第 45 行可进入 `Page 0x551`，共 13 行，含 12 项升格与降格模式标签（以及返回行），文字完整清晰。r32 起没有静音开关行，S&Q 激活时录像固定静音。
- 可用的升格与降格档位随当前视频制式与拍摄帧率限定，切换制式或帧率后可选项随之变化（上游 r32 新增的联动）。
- `g2` 第 94 项与 `g1` 第 39 项可见、标签正常且可完成绑定，无崩溃。

### 6. V10：N-RAW 画质标签

按键步骤：

1. 在视频拍摄菜单进入视频文件类型，选择 N-RAW 相关格式。
2. 进入画质选项页，检查四个画质挡位标签。

预期画面与通过标准：

- 菜单中正常显示 High、Fine、Normal、Basic 四个标签。
- 由于 z8-qemu 不具备完整录像落盘通路，Fine 映射为 High、Basic 映射为 Normal 的实际录像文件写盘值归入真机 D2 阶段验证。

### 7. V7：自定义 WAV 快门音与读卡叠加（使用会话乙）

按键步骤：

1. 结束会话甲后，启动会话乙并打开 `http://127.0.0.1:8778`。
2. 按 `menu` 进入主菜单，切到设置菜单，向下找到 `照相机声音`（`Camera sounds`）并按 `right` 进入。
3. 选中 `快门音类型`（`Type`），核对原厂 A 到 E 五项以及 `Load WAV from card` 条目。
4. 选中 `Load WAV from card` 并按 `ok`，在文件列表选择 `test_shutter.wav`，按 `ok` 确认并返回上一级查看标签。
5. 在 Web 控制台关闭会话后，检查 `/tmp/opencode/v7-pread.log` 的读卡记录与 `CUSTOM_SOUND/test_shutter.wav` 的分区簇区间是否相交。

预期画面与通过标准：

- 快门音类型页完整显示 A 到 E 与 `Load WAV from card`，选中 `test_shutter.wav` 后外层类型显示 `CUS`。
- 所有菜单与列表标签均显示 card-wav 自身文字（ID `0xFAE` 到 `0xFC2`），不出现 spaf 标题串扰。
- `preadlog.so` 日志存在命中 `CUSTOM_SOUND/test_shutter.wav` 所在簇区间的 `pread64` 记录，证明 r32 激活态与 card-wav 读卡叠加正常。

## 四、真机专项核验边界

以下功能受限于 z8-qemu 硬件模型（缺少真实音频时序、IPU 主体识别模型、物理传感器和完整录像落盘），不能在仿真器里宣称通过，统一归入真机分阶段核验（详细步骤与回退规则见 `docs/plan-device-stages.md`）。

| 阶段 | 真机核验项 | 说明 |
|---|---|---|
| D1 | 变长升级包刷入 | 验证真机升级程序接受 05.01.p1 变长包 |
| D2 | r32 核心功能与 N-RAW 落盘 | 实况照片录制与回放、光学柔焦三风格（标准 / 黑柔 / 白柔）、原生 S&Q 录制、N-RAW 四档画质实际写盘值。动态 Zf 颗粒需要用户自备 `ZF_GRAIN.BIN`，目前没有公开的 `ZF_GRAIN.BIN` 获取方法和途径，所以没有真机结论。2026-12-15 的真机验证里有没有用到这个文件没有记录 |
| D3 | 实况照片与自定义快门音协调及 AF-S 门控 | 实况开启期间自定义 WAV 由 r32 接管静音；专项观察三项边缘情况（Live 开启但 `wanted() == 0` 配自定义音、冷启动首张实况延迟、Cxx 连拍切实况后切音效无 `M2_BUSY` 锁死）；验证 `a2: AF-S 对焦优先` 下白框未合焦按下快门时 `EV_C0` 门控保持 LIVE 图标静止并在 500 ms 后静默丢弃 |
| D4 | EXPEED 7 五类主体识别模型 | 人物、动物、鸟类、车辆、飞机五类优化权重实拍验证 |
| D5 | 自定义快门音听感与卡上读写并发 | 实际播放音质、`M2SND0/1.CFG` 持久化及硬件 DMA 并发稳定性 |
| D6 | S&Q 与主体检测录像共存 | 录像时同时开启 S&Q 与主体检测，观察稳定性 |
| D7 | 待机唤醒与设置保持 | 休眠唤醒后各项配置与老卡配置迁移保持正常。并入 `0x3F36A3C0` 待复验的「扩展拍摄菜单库」开关持久化（设 ON 与设 OFF 各重启复验一次）。r32 新增的「RAW 预览应用」设置在重启后是否保持，以及进回看、照片转视频、关机再开机的等待时长 |
| D8 | r32 的新功能 | HDF 异步连拍与回放、Live Photo 关闭时连拍 9 张以上、HEIF（HIF）实况照片、10-bit `.HIF` 的颗粒与 HDF、RAW 预览应用、拍后自动回看、LUT 页黑边、S&Q 回放与录像静音。完整步骤与通过标准见 `docs/plan-device-stages.md` 的 D8 阶段，场景概要见本文第七节。清单来源是 r32 整合设计 13.4 节 |

## 五、核验记录表

表中前四行是当前冻结 `0xF9CAEA98`（r32 底座加自动模式对象分类模型）的结果。接下来标注 2026-12-15 的五行是 r32 底座首版 `0x81EF5A99` 的结果，这个冻结没有上真机。其余行是 r31 底座时期的历史记录。

| 项目 | 方式 | 状态 | 备注 |
|---|---|---|---|
| V1 到 V3c 自动化冒烟（r32 加自动模式模型，`0xF9CAEA98`） | z8-qemu 自动化 | 已通过（2026-12-15，审计会话执行，代理核对日志） | 无卡引导冒烟 208 项全过。V2、V3、V3b、V3c 随慢速测试通过。V4 读卡证据与 V5 固定 12 步按键巡检没有在这个冻结上执行。明细见第九节 |
| V5 到 V10 交互核验、会话乙 V7 与会话丙 `SAFE.FLAG`（`0xF9CAEA98`） | z8-qemu 交互 | 用户确认通过（2026-12-15） | 用户人工执行并签收。会话甲由代理启动，62 次按键送达，会话 520 条检查记录全过，零 panic，零 `Z8_UNKNOWN` |
| D1 到 D8 真机分阶段验证与两类自动模式对象分类模型（`0xF9CAEA98`） | 真机 | 用户按阶段整体确认并签收（2026-12-15） | 不是严谨的全覆盖测试，没有逐项结论，没有出现卡顿或死机。D8 场景 4 未通过，场景 1 有新问题，用户报告的已知问题见第九节 |
| Windows 图形界面程序的界面核验 | Windows 人工 | 待做 | 用户 2026-12-15 明确未做 |
| V1 到 V4 自动化冒烟与读卡证据（r32，`0x81EF5A99`） | z8-qemu 自动化 | 已通过（2026-12-15） | V1 与 V3 的引导冒烟 208/208 项全过。V2、V3、V3b、V3c 六级链全命中，控制块各字段符合预期。V4 的 26 次 `pread` 命中 `FENESTRA` 目录条目集（`0x340200`），1 次 `pwrite` 写回目录簇（`0x400000`）。明细见第六节 |
| V5 固定 12 步按键巡检（r32） | z8-qemu 自动化 | 已通过（2026-12-15） | 235 项检查全过，12 步按键全部送达，模板卡哈希不变 |
| 第一回退包 `05.01.p0`（r32 底座，Build ID `0xC584B79F`） | 独立验包 + 引导冒烟 | 已通过（2026-12-15） | `validate_firmware` 通过，`boot_smoke` 208 项全过 |
| V5 到 V10 交互核验（r32，`0x81EF5A99`） | z8-qemu 交互 | 没有做，由 `0xF9CAEA98` 取代 | 步骤见第三节。用户在 `0xF9CAEA98` 上完成了交互核验，见本表前四行与第九节 |
| D1 到 D8 真机分阶段验证（r32，`0x81EF5A99`） | 真机 | 没有做，由 `0xF9CAEA98` 取代 | 这个冻结没有上真机。规程见 `docs/plan-device-stages.md` |
| V1 到 V4 自动化冒烟与读卡证据 | z8-qemu 自动化 | 已通过 | V1/V3 208/208 项全过，V2/V3/V3b/V3c 六级链全命中且控制态符合预期，V4 preadlog 命中根目录 FENESTRA 项（0x340200）及目录簇写回 SCSEL1.CFG（0x400000/0x420000） |
| V5 扩展菜单与七个子页 | z8-qemu 交互 + 自动化 | 已通过（2026-12-13） | 会话甲通过。确认设置菜单第 0 行入口、七个视图、`C 4.16 Pure EL1 +USB`，且相机「固件版本」页实测显示 `05.01`。12 步固定按键巡检已固化为 `tests/test_smoke.py::test_v5_extensions_menu_walk` |
| 可选会话丙 `SAFE.FLAG` 安全旁路页面 | z8-qemu 交互 | 已通过（2026-12-13） | 会话丙通过，进入 `Page 0x5D5` 确认显示安全旁路状态 |
| V6 主体检测勾选页与默认全开 | z8-qemu 交互 | 已通过（2026-12-13；2026-12-14 复验通过） | 2026-12-13 会话甲通过行共存与标题独立性；2026-12-14 对 Build ID `0x35236C7C` 拍摄就绪模式人工核验通过，确认照片 10 项与视频 7 项默认全勾选且切换刷新正常，`stderr.log` 零 panic 与零 `Z8_UNKNOWN` |
| V7 自定义 WAV 快门音与读卡 | 真机核验 | 已通过（2026-12-13，真机 D5） | 会话乙延后至真机，随 D5 阶段完成实机验证通过 |
| V8 照片 LUT 选择页 | z8-qemu 交互 | 已通过（2026-12-13） | 会话甲通过，照片菜单第 47 行 `Page 0x5D6` 正常进入并列出 `WarmFilm.cube` |
| V9 原生 S&Q 入口与绑定 | z8-qemu 交互 | 已通过（2026-12-13） | 会话甲通过，视频第 45 行、`g2` 第 94 项与 `g1` 第 39 项正常 |
| V10 N-RAW 画质标签 | z8-qemu 交互 | 已通过（2026-12-13） | 会话甲通过，四档画质标签正常显示 |
| D1 到 D7 真机分阶段验证 | 真机 | 已通过（2026-12-13；`0x35236C7C` 2026-12-14 复验通过） | 基线 `0x1F84ADA1` 于 2026-12-13 通过 D1 到 D7（含 D4 五类主体识别模型与 D5 自定义快门音 V7，不含动态 Zf 颗粒）；合入 `spaf` 默认全开后的 `0x35236C7C` 已于 2026-12-14 通过真机复验并签收，`release-manifest.json` 中 `device_verified` 已更新为 `true` |

## 六、2026-12-15 本版自动化结果（r32 底座，Build ID `0x81EF5A99`）

被测对象是冻结的合成 MAIN `build/aio/main.main`（81,856,277 字节，SHA-256 `09b804870be04ded54131feef26fdeac8287d7dbb55dd0dee6e315eaddacfa51`）和升级包 `Z_8_AIO_0501p1.bin`（99,099,685 字节，SHA-256 `71d5a6f1336bb475ea7e5ec46376f9376ee4d30988a1f5f541aada2a08161367`）。冒烟套件每次现场重新合成，产物哈希与冻结值相同。本节各项都由代理用脚本完成，没有人工看图或按键。

### 1. 冒烟套件

命令是 `uv run pytest tests/test_smoke.py -v -m slow`。2026-12-15 04:31 到 04:41 的关卡三运行结果是 6 项通过，22 项未选，墙钟 577 秒。

| 项 | 测试 | 结果 | 证据 |
|---|---|---|---|
| V1 | `test_boot_smoke_final_package` | 通过 | `result.json` 208 项检查全过，干净退出 |
| V2 | `test_execution_probe_chain_sites` | 通过 | 六个链门禁各至少命中一次，含 r32 链尾处理器 `0x401EC618`。run 层 454 项检查全过 |
| V3 | `test_boot_smoke_and_probe_with_empty_fenestra_card` | 通过 | 引导冒烟 208 项全过。六级链全命中。`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x3F`、`active_drive` 为 1 或 2。run 层 444 项全过 |
| V3b | `test_execution_probe_with_safe_flag_enters_bypass` | 通过 | 六级链全命中。`boot_phase = 3`、`safe_bypass = 1`、`bypass_reason = 2`（`NF_BYPASS_SAFE_FLAG`）、`enabled_mask = 0`。run 层 439 项全过 |
| V3c | `test_execution_probe_with_legacy_r17_card_activates` | 通过 | 六级链全命中。`boot_phase = 2`、`safe_bypass = 0`、`enabled_mask = 0x3F`、`boot_cfg_loaded` 含 `0x07`。run 层 444 项全过 |
| V5 巡检 | `test_v5_extensions_menu_walk` | 通过 | `result.json` 235 项检查全过。12 步按键全部送达。模板卡 `v5-lut-r31.raw` 前后哈希不变 |

带卡的三项挂载的都是模板卡的稀疏副本，没有直接挂载 `build/cards/` 下的基准卡。V2 里没有命中的位点是四个事件驱动位点（要拍照、录像等事件才触发）的子集，属于预期。run 层的检查项数随当次运行的事件数变化（收尾复跑时 V3b 记录到 444 项），判定标准是记录到的检查全部通过。

### 2. V4 读卡证据

V4 不在 pytest 套件里，按 r31 先例单独执行。做法：把 `build/cards/fen-empty-r31.raw` 稀疏复制到临时路径，用 `PREAD_LOG` 加 `LD_PRELOAD=tools/preadlog.so` 包一次带卡的 `boot_smoke`（120 秒），再用 `z8-qemu/tools/inspect_virtual_exfat.py` 的条目解析逻辑比对读卡偏移与卡上区间。引导冒烟 208 项全过，干净退出。日志共 84 行（81 次 `pread64`，3 次 `pwrite64`）。

| 证据 | 值 | 判定 |
|---|---|---|
| 卡几何 | 分区偏移 1,048,576，簇 131,072 字节，根目录 `0x340000` | 与模板卡一致 |
| `FENESTRA` 条目集位置 | `[0x340200, 0x340260)`，首簇 10 | 与 r31 记录 `0x340200` 一致 |
| `pread` 命中条目集扇区 | 26 次，都在 `0x340200` 处的扇区 | 固件枚举到了 `FENESTRA` 目录条目 |
| `pwrite` 命中 `FENESTRA` 目录簇 | 1 次，`off = 0x400000`（簇区间 `[0x400000, 0x420000)`） | 固件把 `FENESTRA` 当配置目录写回 |
| `pwrite` 落在目录簇之外 | `off = 0x200000`（FAT 首扇区）、`off = 0x420000`（`SCSEL1.CFG` 数据簇） | 与 r31 记录逐项一致 |

判定：V4 通过。r32 合成镜像退出安全旁路进入激活态，来自真实读卡。

z8-extended C 4.71 底座上的合成用 `FWEXT` 目录做同一项，模板卡是 `build/cards/fwext-empty.raw`（SHA-256 `a893c7c5f97e67e9012f85f520cb7ef9537c50182a5e2ece062bb8588cb73ae2`），做法与实测记录见第十节第 3 小节。

### 3. 日志扫描

七个运行目录（V1、V2、V3 的引导与探针、V3b、V3c、V5）的全部 `.log` 文件里，`panic` 计数为 0，`Z8_UNKNOWN` 计数为 0。

### 4. 构建期与审计

- 双跑一致性：`compose(Path('build/aio2'))` 与 `build/aio/` 的三份产物逐字节相同（`main.main`、`Z_8_AIO_0501p1.bin`、`report.json`），Build ID 都是 `0x81EF5A99`，等于冻结值。
- 合成报告的计数：spaf 应用 49、跳过 45、幂等 6；card-wav 应用 29、跳过 6、幂等 4；chain、nraw、liveguard 各应用 2；spaf_defaults 4；cwburst 8；pcnnp 5；identity 5。`chain.fenestra_handler` 是 `0x401ec618`。与 r32 整合设计 6.3 节逐项相同。
- S4 叠加层等价复核（`tools-src/r32_overlay_check.py`）：通过。r31 与 r32 两次合成的写入掩码逐字节相同（4,547,614 字节）。两次合成之差相对两个底座之差，额外只有 1 个字节（`0x40A3501C`，链跳板的指令字）。另有 5 个字节的底座差异被两层同值写入盖住，都在掩码内。Build ID 字（`0x9E060`）是已知的另一处差异，因为两个合成各盖各的 Build ID。追加区 48,568 字节逐字节相同。
- NFP 等价审计：配方位点 1,323，已覆盖 1,312，NFP 自身未落地 11，真缺口 0，覆盖内字节分歧 275。与 r32 整合设计 5.6 节相同。
- 审计文档：`docs/analysis/conflicts-r32.md` 与 `docs/analysis/nfp-parity-r32.md`。

### 5. 第一回退包（`05.01.p0`，r32 底座）

从 `build/base-r32/main.main`（`4fea9a02…`）新建，方法见 `docs/plan-device-stages.md` 第 0 步第 3 条。

| 项 | 值 |
|---|---|
| 升级包 `build/fallback-0501p0/Z_8_0501p0.bin` | 99,051,117 字节，SHA-256 `ed60dfe4e499ef40a3ec7755b1fb98143c45d3cb3a5b0234f1c730f55e6f6e9b` |
| Build ID | `0xC584B79F` |
| 盖完身份的 MAIN `build/fallback-0501p0/main.main` | 81,807,709 字节，SHA-256 `1ec329ceb1fdda942e66a26fd004a0ca7040f6f86e321dfc0c51baefd0f4e4cf` |
| `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` | 通过。模块 2 名称 `eg2070_0501p0.bi`，5 个模块 CRC 与包 CRC 全过 |
| `z8aio.smoke.boot_smoke`（120 秒） | 208 项全过，干净退出，零 panic，零 `Z8_UNKNOWN` |

### 6. 测试套件

- 快速：`uv run pytest -m "not slow" -q`，398 通过，1 跳过，62 项慢速未选。跳过的是 `tests/test_gui_app.py` 整个模块，因为 WSL 的项目环境没有 PySide6。文档同步任务用 `uv run --with PySide6-Essentials==6.12.1` 临时叠加界面库跑过三份界面测试文件，259 项全过。这个库不在项目锁文件里，Windows 侧仍要按原流程跑一遍界面测试。
- 慢速全量：`uv run pytest -m slow -v`，62 通过，1 跳过，398 项快速未选，墙钟 1,101 秒（2026-12-15 10:10 到 10:29）。跳过的是同一个模块。当天 09:47 的第一次全量慢速运行有 1 项失败。失败的 1 项是 `test_compose_independent_envelope_decode`，它找不到 `nikon-fw-key-tool/decrypt_firmware.py`，原因是本 worktree 没有检出 `nikon-fw-key-tool` 子模块。从主检出的模块库只读检出该子模块（提交 `33426e89`）之后全量重跑，得到上面的结果。
- rebase 到 `main`（`8b46831`）之后复跑（2026-12-15，提交 `25ce661`）。项目环境里的全量 `uv run pytest -v -rs` 是 491 通过、3 跳过，墙钟 1,231 秒（18:42 到 19:02）。跳过的 3 项是两个需要 PySide6 的模块（`tests/test_gui_app.py`、`tests/test_gui_shutter_sound.py`）和 1 项只在 Windows 执行的 FFmpeg 测试。随后用 `uv run --with PySide6-Essentials==6.12.1` 叠加界面库跑六份界面测试文件，326 通过、1 跳过，18 秒，跳过的仍是那项 Windows 专用测试。六份文件是 `test_gui_app.py`、`test_gui_controller.py`、`test_gui_data.py`、`test_gui_companion_tools.py`、`test_gui_shutter_audio.py`、`test_gui_shutter_sound.py`。慢速测试重新合成的 `main.main` 与升级包哈希等于冻结值（`09b80487…` 与 `71d5a6f1…`）。rebase 前的分支（`d6b15cf`）上快速套件是 400 通过、1 跳过，比上面关卡二记录多出的 2 项是后来加入的 H2 测试。
- 复审修复后复跑（2026-12-15，提交 `da4f206`）。项目环境里的全量 `uv run pytest -v -rs` 是 490 通过、1 失败、3 跳过，墙钟 1,315 秒（19:14 到 19:36）。失败的 1 项是 `tests/test_smoke.py::test_boot_smoke_final_package`，报 `smoke check count 57 below reference floor 200`，记录到的 57 项检查本身全部通过。原因是运行期间主机被另一个会话的 exe 编译占用，模拟变慢，120 秒墙钟窗口内固件只走到四分之一。证据有三条。同一次运行里，结束于 19:26:28 的 `test_menu_walk_smoke_503_retry` 记录到 208 项，结束于 19:31:12 和 19:31:37 的 `test_boot_smoke_and_probe_with_empty_fenestra_card` 记录到 208 项和 444 项，失败运行的窗口是 19:26:44 到 19:28:45。另一个会话的 exe 在 19:29:40 写出。主机空闲时单独重跑这一项（19:40 到 19:42），记录到 208 项并通过，固件哈希与 QEMU 指纹和失败那次相同。`da4f206` 与 `25ce661` 之间只有文档和一句文档字符串不同。这次失败由环境造成，不是代码或固件问题。V1 冒烟的检查项数按墙钟计时，主机被占用时会不足，遇到同样的报错先看同一轮里前后其他冒烟的项数。
- 用户侧重建：`scripts/release_firmware.py build` 用补丁 `f17853cd…` 与原厂包重建，7 步全过，产物哈希等于 `71d5a6f1…`，`verification.json` 的 `result` 是 `PASS`。

## 七、r32 新功能的人工核验步骤

本节的操作全部由用户人工执行（2026-12-15 的决定），代理不做。模拟器里能看的画面已经写进第三节：V5b（胶片模拟子菜单 13 行与第 8 行「RAW 预览应用」）、V8（LUT 页 `0x5D6` 的黑边）、V9（S&Q 子菜单 13 行与制式帧率联动）。拍照后处理、编码、连拍与录像回放在模拟器里能不能触发，没有验证过（r32 整合设计 15.1 节 U6）。用户在模拟器里试做时，能做到的就记录结果，做不到的项归真机 D8。

真机 D8 分八个场景。「Live Photo 关闭时连拍 9 张以上」与「HEIF（HIF）实况照片」是两个独立的场景，前者要求实况照片处于关闭状态。完整的编号步骤与各项通过标准在 `docs/plan-device-stages.md` 的 D8 阶段。

| 序号 | 场景 | 操作要点 | 预期 |
|---|---|---|---|
| 1 | HDF 异步连拍与回放 | HDF 打开，JPEG 高速连拍两组，每组 20 张以上。第二组后立即进回放逐张翻看。有 `ZF_GRAIN.BIN` 时加做 Fine* 加最强颗粒一组 | 连拍不停顿、不报错。回放在约 2 秒内进入，照片都带 HDF，退出不卡死 |
| 2 | Live Photo 关闭时连拍 9 张以上 | 「实况开关」设为关闭，高速连拍三组，每组 20 张以上，再做一组连续两轮。随后打开实况开关拍一张实况照片 | 第 9 张以后快门继续释放，相机不停住、不卡死。随后的实况照片正常 |
| 3 | HEIF（HIF）实况照片 | 图像品质设为拍出 `.HIF` 的档位，打开实况开关，拍 5 张以上，逐张回放并按 `REC` 播放短片，再拷到电脑 | 拍摄不报错、不卡死。照片与实况短片成对，短片能播放 |
| 4 | 10-bit `.HIF` 的颗粒与 HDF | HDF 打开（有颗粒文件时加颗粒），原厂 HLG 模式拍 3 张 `.HIF`，启用了 SDR HEIF 时再拍 3 张，拷到电脑与取景预览对照 | `.HIF` 带 HDF（与颗粒），等待时长不超过约 4 秒 |
| 5 | RAW 预览应用 | 子菜单第 8 行依次设「关闭」「仅 HDF」「HDF 加颗粒」，每档各拍 RAW 单拍与 RAW+JPEG。断电重启后回看设置 | NEF 内嵌预览与所设档位一致，JPEG 都带 HDF，重启后设置保留 |
| 6 | 自动回看（图片查看为开启） | 「图片查看」设为开启，HDF 打开（有 `.cube` 文件时加选一个 LUT），JPEG 单拍 5 张加连拍一组，观察拍后立即出现的回看画面 | 自动回看画面带效果。出现不带效果的原厂画面时，记录张数与拍摄模式 |
| 7 | LUT 页 `0x5D6` 黑边 | 照片拍摄菜单第 47 行进入，滚动到末尾，进出根目录分类三次 | 页面外圈没有黑色露边，返回时没有行被黑框遮住 |
| 8 | S&Q 回放与录像静音 | `Page 0x551` 确认 13 行、没有静音开关行。慢动作与快动作各录一段，切换制式或帧率后再各录一段，机内回放并拷到电脑 | 都能在机内回放，没有一直不消失的沙漏，速率符合所选倍率。可选档位随制式与帧率变化。录像静音 |

## 八、移交清单（2026-12-15）

本版（05.01.p1，r32 底座，Build ID `0x81EF5A99`）的自动化工作已经完成，下面的事项交给用户。代理没有刷写任何设备。

关卡结果：

| 关卡 | 内容 | 结果 |
|---|---|---|
| 一 | 本机构建 r32 底座 | 通过。`build/base-r32/main.main` 等于 `4fea9a02…`，`Z_8_0417.bin` 等于 `a14cd17b…`，Build ID `0xB5D0BEF5` |
| 二 | 合成流水线、单元测试、审计文档 | 通过。合成各层计数与设计相同，快速测试 398 通过，NFP 等价审计是 1,323、1,312、11、0、275 |
| 三 | z8-qemu 自动化冒烟 | 通过。见第六节 |
| 四 | z8-qemu 交互核验（V5 到 V10） | `0x81EF5A99` 上没有做。按 2026-12-15 的决定由用户人工执行，步骤见第三节。2026-12-16 更新：用户已在 `0xF9CAEA98` 上完成，见第九节 |
| 五 | 冻结与发布物 | 通过。用户侧重建的升级包哈希等于冻结值。图形界面程序待在 Windows 侧重建 |

新 Build ID 与哈希：

- 默认组合 Build ID `0x81EF5A99`，基础 Build ID `0x97D1176C`。
- 合成 MAIN：81,856,277 字节，`09b80487…`。
- 升级包 `Z_8_AIO_0501p1.bin`：99,099,685 字节，`71d5a6f1…`。
- 预编译补丁 `Z_8_AIO_0501p1.patch`：1,951,745 字节，`f17853cd…`。
- 组合表 `pcnnp-combinations.json`：37,389 字节，`ab53e295…`。
- 第一回退包 `Z_8_0501p0.bin`：99,051,117 字节，`ed60dfe4…`，Build ID `0xC584B79F`。
- r31 底座的旧冻结补丁（`9af6501d…`）与旧升级包（`e58a94fc…`，Build ID `0x3F36A3C0`）都归档在 `build/archive-0x3F36A3C0/`。该目录只在 worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/r32-integration-design/` 里，不在 git 里。

待办：

1. Windows 侧：用新补丁（`f17853cd…`）重建图形界面程序 `v1.1.0`（`scripts/build_gui_exe.ps1`），再单独执行 `--verify-bundle`（带 `--stock`），确认生成的升级包哈希等于 `71d5a6f1…`。同一场合按原流程跑一遍界面测试。
2. z8-qemu 交互核验：V5 到 V10 由用户人工执行，步骤见第三节。2026-12-16 更新：用户已在 `0xF9CAEA98` 上完成，见第九节。
3. 真机前置：先确认 `docs/plan-device-stages.md`（已更新到 r32 底座与 D1 到 D8），再开始真机阶段。
4. 真机前置：电池充满电。备齐全部四档回退文件并核对 SHA-256，完整清单见 `docs/plan-device-stages.md` 第 0 步第 3 条：第一回退包 `Z_8_0501p0.bin`，第二回退包 r31 底座的 `Z_8_AIO_0501p1.bin`（在本 worktree 的 `build/archive-0x3F36A3C0/`，`e58a94fc…`。删除 worktree 之前按第 5 条先把它复制出去），第三回退包 `Z_8_AIO_0500p1.bin`，第四回退包原厂 `Z_8_0311.bin`。开始 D1 之前再核对一次哈希。
5. 归档：先做仓内的一件。本 worktree 的 `build/archive-0x3F36A3C0/` 不在 git 里，删除 worktree 时会一起消失，里面的 r31 底座旧包是目前已知的、不会被 `compose()` 覆盖的第二回退包副本。删除本 worktree 之前，先把 `build/archive-0x3F36A3C0/` 整个目录复制到主检出的 `build/archive-0x3F36A3C0/`（或另一个持久位置）并复核 SHA-256。如果这份包已经丢失，在提交 `20352a8` 的检出里运行 `compose()` 重新生成（前提是该检出里有完整的 `build/base-r31/` 目录，即 `main.main`（`34ab1a4d…`）和 `Z_8_0416.bin`（`f3805d44…`），目前只有主检出有），哈希应为 `e58a94fc…`。仓外另有两项：套件目录与 GitHub Release 里 r31 底座的同名旧包（`e58a94fc…`）按发布流程归档。r31 底座的 05.01.p1（`0x3F36A3C0`）是否对外发布过，仓库里没有记录，由用户确认。
6. 真机刷写前的问题（项目 `AGENTS.md` 规定必须先问）：要不要先在 z8-qemu 里人工核验这份待刷固件？同意的话，以拍摄就绪模式启动。

真机 D1 到 D8 全部通过并由用户签收之后，才把 `release-manifest.json` 的 `device_verified` 改回 `true`。

2026-12-16 更新：用户已于 2026-12-15 在 `0xF9CAEA98` 上按阶段整体确认并签收，但没有满足前面的「全部通过」：D8 场景 4 未通过，场景 1 有新问题。用户知道这两项之后仍然要求把 `device_verified` 改为 `true`，清单已按用户的决定修改，见第九节。

## 九、2026-12-15 本版核验结果（r32 底座加自动模式对象分类模型，Build ID `0xF9CAEA98`）

被测产物由提交 `bb910332` 的工具重新生成，哈希等于冻结值：合成 MAIN 81,856,277 字节，SHA-256 `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6`；升级包 `Z_8_AIO_0501p1.bin` 99,099,685 字节，SHA-256 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`；预编译基础补丁 1,951,745 字节，SHA-256 `f17853cd…`（与 r32 首版相同）。产物目录是审计 worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332` 里的 `build/verify-0xF9CAEA98/`，不在 git 里。

### 1. 本轮固件改动（字节级核对）

本版相对上一冻结 `0x81EF5A99` 只有 3 处区域不同。三处合计 2,126,116 字节，其中 1,111,397 字节的内容与上一冻结不同。第一处是自动模式动物载荷，偏移 `0x1CAF7E0`，长 1,083,248 字节，内容等于 `QDATA_ANI_V2.BIN`。第二处是自动模式车辆载荷，偏移 `0x1BB0E30`，长 1,042,864 字节，内容等于 `QDATA_VEH_V2.BIN`。第三处是 Build ID 字，偏移 `0x9E060`，4 字节。镜像其余部分与上一冻结逐字节相同。图形界面的分组卡片与纯文字说明卡片也是本轮改动，不在本文范围。

### 2. 生成与校验（代理执行，2026-12-15）

- 开发侧 `compose()` 按默认配方合成：`main.main` 与升级包的哈希等于冻结值，Build ID `0xF9CAEA98`。不含模型的基础合成 Build ID `0x97D1176C`，MAIN SHA-256 `6a49ac51…`。
- 用户侧 `scripts/release_firmware.py build` 与 `verify`：`verification.json` 的 `result` 是 `PASS`，35 项 PASS，1 项 NOT_RUN。2026-12-16 带日志重跑一遍，退出码与结果相同。NOT_RUN 的一项是 `independent.alternate_decoder`，用户侧工具不执行。用户侧工具生成的升级包与开发侧合成的升级包逐字节相同。

### 3. 自动化冒烟（审计会话执行，代理核对日志）

审计会话在同一个 worktree 里对同一份合成 MAIN 运行下面的测试，日志在该 worktree 的 `build/audit-logs/` 与 `build/audit-qemu/`，不在 git 里。代理在写入本节之前重新读取了日志与 `result.json`。

| 项 | 结果 | 证据 |
|---|---|---|
| V1 无卡引导冒烟 | 208 项检查全过，`error` 为空，零 panic，零 `Z8_UNKNOWN` | `build/audit-qemu/boot-nocard/result.json`，`firmware_sha256` 是 `8bfb5523…` |
| 慢速测试（不含 V5 巡检与 GUI） | 61 通过，0 失败，用时 10 分 05 秒 | `build/audit-logs/pytest-slow.log`。含 V2、V3、V3b、V3c |
| 非慢速测试（不含 GUI） | 不重复的 290 项最终全部通过 | `pytest-nonslow.log` 第一次运行 266 通过，`tests/test_release_tool.py` 有 16 项失败、8 项错误，原因是固定路径 `build/aio/Z_8_AIO_0501p1.patch` 下没有补丁文件。补上以后 `pytest-release-tool.log` 93 项全部通过。93 项里有 69 项在第一次运行已经通过，所以不重复的通过数是 266 加 24，等于 290 |
| GUI 测试（WSL 离屏平台） | 326 通过，1 跳过 | `pytest-gui.log`。跳过的是只在 Windows 执行的一项 |
| V4 读卡证据、V5 固定 12 步按键巡检 | 没有在这个冻结上执行 | V5 巡检涉及按键操作。用户在交互核验里人工走了同一条路径 |

### 4. z8-qemu 交互核验（2026-12-15，用户人工执行）

代理参照第三节的会话甲命令启动模拟器，只把时长从 1800 秒改成 3600 秒：模板卡 `v5-lut-r31.raw` 的稀疏副本，端口 8778，`--native-controls`，MAIN 哈希固定为 `8bfb5523…`。23:26 进入拍摄就绪。用户通过 Web 控制台操作，共 62 次按键送达，第一次在虚拟时间 32.6 秒，最后一次在 87.8 秒。固件在虚拟时间 149.3 秒进入关电待机，会话无法继续操作，2026-12-16 00:24 到时结束。结束时的 `result.json` 有 520 条检查记录，分 4 种检查，全部通过，`error` 为空。`stderr.log` 共 156,932 行，零 panic，零 `Z8_UNKNOWN`。固件在卡上写出了 `FENESTRA/SCSEL1.CFG`，模板卡里没有这个文件。

用户签收的范围（2026-12-15）：

- 本轮新增四项：带新载荷启动到拍摄就绪、诊断页字样 `C 4.17 Pure EL1 +USB`、固件版本页 `05.01`、自动模式相关操作不崩溃。
- 第三节的 V5（含 V5b）、V6、V8、V9、V10，以及会话乙（V7）与会话丙（`SAFE.FLAG`）。会话乙与会话丙不是由代理启动的，结果以用户签收为准。

### 5. 真机验证（2026-12-15，用户执行并签收）

真机上刷入的是默认推荐组合的升级包，Build ID `0xF9CAEA98`，SHA-256 `1abff5b6…`。用户按阶段整体确认 D1 到 D8 已验证并签收，并确认两类自动模式对象分类模型（自动模式动物、自动模式车辆）在真机上验证过。用户同时说明：这次验证不是严谨的全覆盖测试，基础功能可用，没有出现卡顿、死机等严重情况。这次签收不等于 D1 到 D8 的每个场景都通过：D8 场景 4 未通过，场景 1 有新问题，见下表。用户知道这两项之后，仍然要求把 `release-manifest.json` 的 `device_verified` 改为 `true`。除用户明确报告的条目外，各阶段没有逐项记录，下表只写用户报告的内容。

| 阶段或事项 | 结果 | 说明 |
|---|---|---|
| D1 到 D7 | 用户按阶段确认通过 | 含从 `0x3F36A3C0` 并入 D5 与 D7 的两项回归项（扩展拍摄菜单库开关持久化、连拍快门声）。没有逐项记录，这两项回归项没有单独结论 |
| D4 两类自动模式对象分类模型 | 用户确认通过 | `docs/plan-device-stages.md` 的 D4 原来没有这两类模型的步骤，结果以用户签收为准 |
| D8 场景 1：HDF 异步连拍 | 旧问题没有再出现，有新问题 | r31 底座上启用 HDF 后连续拍摄会让相机假死，不响应用户操作，要等很久才恢复。这个问题在本版没有再出现。代价是一组连拍里只有部分照片带 HDF |
| D8 场景 4：10-bit `.HIF` 的颗粒与 HDF | 未通过 | 用户原话是「胶片颗粒和HDF功能对原厂HLG、NFP的SDR HIF图片不生效或不稳定生效」。测试时卡上有没有 `ZF_GRAIN.BIN` 没有记录，所以动态 Zf 颗粒本身在真机上是否生效没有结论 |
| D8 场景 8：S&Q 回放 | 旧问题没有再出现 | S&Q 视频无法在机内回放的问题在本版没有再出现 |
| D8 其余场景（2、3、5、6、7） | 用户确认已验证，没有逐项结论 | 实况照片关闭时连拍 9 张以上、HEIF（HIF）实况照片、RAW 预览应用、拍后自动回看、LUT 页黑边 |

用户报告的已知问题：

1. 胶片颗粒与 HDF 对原厂 HLG 照片和 NFP 的 SDR HEIF（HIF）照片不生效，或者时生效时不生效。
2. 连续拍摄 JPEG 时 HDF 时而生效、时而不生效，一组连拍里只有部分照片带 HDF。用户原话是「疑似是处理队列排满之后，新图片直接丢弃不再进行处理」。这是推测，没有证实。

### 6. 收尾与待办

- 2026-12-16：`release-manifest.json` 的 `device_verified` 改为 `true`，`tests/test_release_tool.py` 的两处断言同步修改。
- 快速测试 `uv run pytest -m "not slow" -q`：437 通过，3 跳过，62 项慢速测试未选，用时 206 秒，退出码 0。运行地点是主检出 `main`，在本节的清单与测试改动之后。测试开始时 HEAD 是 `912cbec`，结束时是 `3c0bec1`。运行时工作区里还有另一个会话尚未提交的图形界面改动。跳过的 3 项没有在这次运行里展开原因。
- 两个慢速测试数来自不同的检出：审计会话的 61 项在 `bb910332` 上运行，主检出的慢速测试是 62 项。
- 待做：
  - Windows 图形界面程序随新清单重建后的界面核验（用户 2026-12-15 明确未做）。
  - 命令行套件与图形界面程序随 `device_verified: true` 的清单重新组装。
  - `independent.alternate_decoder` 独立解封复核。
  - 从本版回退的四条路径的真机测试。
  - HDF 在连拍中只有部分照片生效的原因分析。

## 十、z8-extended 底座的自动化结果（关卡四）

### 1. z8-extended `80f3a63` 底座（2026-12-21，当前底座）

2026-12-21 运行，被测对象是第一回退包 `05.01.p0`（Build ID `0x8F848684`）的盖完身份 MAIN，81,807,709 字节，SHA-256 `91a3b724924beafa660a79f15af6cef5a5909933e1bbcc9083f172bc1eeb58bf`。它是 z8-extended C 4.71 底座（提交 `80f3a63`，内部身份 `04.71.p3`）加身份，不含叠加层。命令是 `uv run pytest -q -s tests/test_smoke_z8ext_base.py`，结果 12 通过（7 项非慢速，5 项慢速），用时 220.85 秒。下表五项是这个文件里的慢速测试，由代理用脚本运行，没有人工看图或按键，当天全部通过。带卡的三项挂的都是模板卡的稀疏副本，没有直接挂载 `build/cards/` 下的基准卡。控制块的值取自每次探针返回的 `nf_ctrl`。表里的 `nf_ctrl` 值是用临时 pytest 插件 `probe_capture` 记下的，这个插件包住 `execution_probe` 和 `boot_smoke`，把两者的结果原样返回，运行结束后已经删除，所以按上面写的命令、不带插件运行，通过数相同。

| 项 | 测试名 | 结果 | 备注 |
|---|---|---|---|
| V1 | `test_base_boot_smoke_without_card` | 通过 | 无卡引导冒烟本次运行 208 项检查全过，干净退出，零 panic，零 `Z8_UNKNOWN` |
| 链首与处理器探针 | `test_base_probe_hits_chain_head_and_handler_without_card` | 通过 | 无卡。`chain-head`（`0x4032E130`）与 `chain-base-handler`（`0x401EE070`）各命中一次，没有未命中的位点。无卡时不读控制块。run 层本次运行 454 项检查全过 |
| V3 | `test_base_probe_with_empty_fenestra_card_is_active` | 通过 | 空 `FENESTRA` 卡 `fen-empty-r31.raw`。两处各命中一次。`magic` 是 `0x31464E5A`，`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`boot_cfg_loaded = 0`、`active_drive = 1`、`c64_status = 3`。run 层本次运行 449 项检查全过 |
| V3b | `test_base_probe_with_safe_flag_card_enters_bypass` | 通过 | `SAFE.FLAG` 卡 `fen-safe-r31.raw`，它的 `SAFE.FLAG` 放在老的 `FENESTRA/` 目录里。放在卡根目录和 `FWEXT/` 里的两种情况在这次运行里没有测（2026-12-22 已在合成上测过，见第十一节）。两处各命中一次。`magic` 是 `0x31464E5A`，`boot_phase = 3`、`safe_bypass = 1`、`bypass_reason = 2`（`NF_BYPASS_SAFE_FLAG`）、`enabled_mask = 0`、`boot_cfg_loaded = 0`、`active_drive = 0`、`c64_status = 0`。run 层本次运行 444 项检查全过 |
| V3c | `test_base_probe_with_legacy_r17_card_is_active` | 通过 | 老卡 `fen-legacy-r17.raw`。两处各命中一次。`magic` 是 `0x31464E5A`，`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`boot_cfg_loaded = 0x07`、`active_drive = 1`、`c64_status = 3`。run 层本次运行 444 项检查全过 |

每个运行的 `result.json` 里 `error` 为空，`owned_qemu_stopped` 为真，`checks` 全部通过，`stderr.log` 里 `panic` 与 `Z8_UNKNOWN` 的计数都是 0。与第六节 r32 底座的结果相比，控制块只有 `enabled_mask` 不同：r32 是 `0x3F`，z8-extended 底座是 `0x1FF`。与下面 `98047ab` 那一次记下的值相比，控制块相同，只有 V3 的 run 层检查数由 444 变成 449。

同日第二条命令 `uv run pytest -q -m slow tests/test_smoke.py -k "probe or boot_smoke"` 在 r32 底座的合成包（Build ID `0xF9CAEA98`，MAIN SHA-256 `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6`）上跑了 V1、V2、V3、V3b、V3c 五项，5 项通过，23 项 deselected，用时 358.25 秒。r32 的合成包没有变：六级链门禁各命中一次，没命中的只有四个事件驱动位，`enabled_mask` 是 `0x3F`，V3c 的 `boot_cfg_loaded` 是 `0x07`，无卡和带卡的两次 `boot_smoke` 各 208 项检查全过。这条命令只证明 r32 流水线仍然可用。这段里的 `enabled_mask` 和 `boot_cfg_loaded` 也是用同一个临时 pytest 插件记下的，底座升级计划的 Task 3 运行这条命令时还加了 `-s`，让插件打印的控制块值进入日志。插件包住 `execution_probe` 和 `boot_smoke`，把两者的结果原样返回，所以按上面写的命令、不带插件运行，通过数相同。

V2（六级链上探针）与 V4（读卡证据）在 z8-extended 底座上属于计划乙，本节第 1、2 小节没有做，结果见第十一节。V4 的 `FWEXT` 变体的做法与实测记录见本节第 3 小节。交互核验与真机分阶段验证由用户执行，代理不做。

2026-12-21 在 `369c115` 上（分支 `feat/z8-extended-integration`，底座升级计划 Task 3 的提交，运行时工作区干净）把整个测试套件连同慢速测试完整跑了一次，命令是 `uv run pytest -q -p no:cacheprovider -rs`：564 通过，4 跳过，0 失败，用时 20 分 48 秒（17:08 到 17:28），退出码 0，71 项慢速测试全部通过。跳过的 4 项里 3 项需要 PySide6（`tests/test_gui_app.py`、`tests/test_gui_shutter_sound.py`、`tests/test_gui_companion_tools.py` 各 1 项），另 1 项只在 Windows 执行（`tests/test_gui_shutter_audio.py` 的内嵌 FFmpeg 烟雾测试）。运行前 `pgrep -fa qemu-system-aarch64` 只显示检查命令自己，没有别的模拟器进程。

### 2. z8-extended `98047ab` 底座（2026-12-21，历史）

下面是 `98047ab` 底座上的那一次运行，属于历史记录。底座已在同日换成 `80f3a63`，那一份回退包（Build ID `0x0134D646`）没有上过真机，`build/fallback-0501p0/` 里的三个文件已经换成 `80f3a63` 的新包。

2026-12-21 运行，被测对象是第一回退包 `05.01.p0`（Build ID `0x0134D646`）的盖完身份 MAIN，81,807,709 字节，SHA-256 `23ef99a9fa1ab459197d5de58b15254fac75c4a607a65744e29fbb2e500772b0`。它是 z8-extended C 4.71 底座（提交 `98047ab`，内部身份 `04.71.p2`）加身份，不含叠加层。下表五项都是 `tests/test_smoke_z8ext_base.py` 里的慢速测试，由代理用脚本完成，没有人工看图或按键，当天全部通过。带卡的三项挂的都是模板卡的稀疏副本，没有直接挂载 `build/cards/` 下的基准卡。

| 项 | 测试名 | 结果 | 备注 |
|---|---|---|---|
| V1 | `test_base_boot_smoke_without_card` | 通过 | 无卡引导冒烟本次运行 208 项检查全过，干净退出，零 panic，零 `Z8_UNKNOWN` |
| 链首与处理器探针 | `test_base_probe_hits_chain_head_and_handler_without_card` | 通过 | 无卡。`chain-head`（`0x4032E130`）与 `chain-base-handler`（`0x401EE070`）各命中一次，没有未命中的位点。run 层本次运行 454 项检查全过 |
| V3 | `test_base_probe_with_empty_fenestra_card_is_active` | 通过 | 空 `FENESTRA` 卡 `fen-empty-r31.raw`。两处各命中一次。`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`。run 层本次运行 444 项检查全过 |
| V3b | `test_base_probe_with_safe_flag_card_enters_bypass` | 通过 | `SAFE.FLAG` 卡 `fen-safe-r31.raw`，它的 `SAFE.FLAG` 放在老的 `FENESTRA/` 目录里。放在卡根目录和 `FWEXT/` 里的两种情况在这次运行里没有测（2026-12-22 已在合成上测过，见第十一节）。两处各命中一次。`boot_phase = 3`、`safe_bypass = 1`、`bypass_reason = 2`（`NF_BYPASS_SAFE_FLAG`）、`enabled_mask = 0`。run 层本次运行 444 项检查全过 |
| V3c | `test_base_probe_with_legacy_r17_card_is_active` | 通过 | 老卡 `fen-legacy-r17.raw`。两处各命中一次。`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`boot_cfg_loaded = 0x07`。run 层本次运行 444 项检查全过 |

每个运行的 `result.json` 里 `error` 为空，`owned_qemu_stopped` 为真，日志里 `panic` 与 `Z8_UNKNOWN` 的计数都是 0。与第六节 r32 底座的结果相比，控制块只有 `enabled_mask` 不同：r32 是 `0x3F`，z8-extended 底座是 `0x1FF`。

2026-12-21 在收束本计划的提交上（代码同 `c53dabc`，其后只有文档改动）把整个测试套件连同慢速测试完整跑了一次：551 通过，4 跳过（3 项需要 PySide6，1 项只在 Windows 执行），0 失败，用时 21 分 2 秒，71 项慢速测试全部通过。这次完整运行也在 `98047ab` 的源码上，`80f3a63` 的完整套件由底座升级计划的 Task 4 另跑，结果在本节第 1 小节。

### 3. V4 读卡证据的 `FWEXT` 变体（计划乙合成，Build ID `0x5503F436`）

z8-extended C 4.71 底座探测的目录是 `A:\FWEXT` 与 `B:\FWEXT`，`FENESTRA` 是兼容路径。计划乙把合成换到这个底座，V4 要用带 `FWEXT` 目录的卡再做一次。本小节是 2026-12-21 的实测记录。被测 MAIN 是 `compose()` 在计划乙的源码上的合成：81,874,944 字节，SHA-256 `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f`，Build ID `0x5503F436`，固定值在 `BASELINE.md` 的「05.01.p1 合成」一节。2026-12-21 的两次测量用的是临时目录里的这份合成。2026-12-21 23:58 在提交 `34f3de9` 的源码上又合成了一次，放在本 worktree 的 `build/aio-z8ext/`，`main.main`、升级包和 `report.json` 与测量用的那一份用 `cmp` 比较没有输出。

模板卡是预设 `fwext-empty` 生成的 `fwext-empty.raw`，卡根只有一个空的 `FWEXT` 目录，没有 `FENESTRA`。这张卡有两份相同的内容：一份是 2026-12-21 写进主检出 `build/cards/` 的基准卡，本 worktree 的 `build/cards/` 链接到它，SHA-256 是 `a893c7c5f97e67e9012f85f520cb7ef9537c50182a5e2ece062bb8588cb73ae2`。另一份由下面的第三条命令重建，写到仓库之外的 `/tmp/opencode/cards/`，为的是不覆盖基准卡，产物的 SHA-256 与基准卡相同。做法与第六节第 2 小节相同，换卡，被测 MAIN 也换成 z8-extended 底座的合成。在仓库根目录执行下面的命令。第一条命令把合成做到 `build/aio-z8ext/`，本机用时 17 秒，输出很长，哈希由第二条命令核对，它必须等于上面记的 SHA-256，不等就停下。第三条命令生成模板卡。带 `PREAD_LOG` 的那条命令是 120 秒的带卡引导冒烟。

```sh
uv run python -c "from pathlib import Path; from z8aio import compose; r = compose.compose(out_dir=Path('build/aio-z8ext')); print(r)"
sha256sum build/aio-z8ext/main.main
uv run python tools-src/exfat-inject/build_r31_card.py --preset fwext-empty --out-dir /tmp/opencode/cards --template /home/gjk/git-repos/Nikon_Z8_AIO_Firmware/z8-qemu/.local/blank-card.raw
cp --sparse=always /tmp/opencode/cards/fwext-empty.raw /tmp/opencode/fwext-run.raw
rm -f /tmp/opencode/fwext-pread.log
rm -rf /tmp/opencode/fwext-v4-out
PREAD_LOG=/tmp/opencode/fwext-pread.log LD_PRELOAD="$(pwd)/tools/preadlog.so" \
uv run python -c "from pathlib import Path; from z8aio.smoke import boot_smoke; boot_smoke(Path('build/aio-z8ext/main.main'), Path('/tmp/opencode/fwext-v4-out'), seconds=120, card=Path('/tmp/opencode/fwext-run.raw'))"
z8-qemu/.local/venv/bin/python z8-qemu/tools/inspect_virtual_exfat.py /tmp/opencode/fwext-run.raw
```

`--template` 在计划乙的 worktree 里不能省。卡构建器默认的空白模板是 `z8-qemu/.local/blank-card.raw`，这个 worktree 的 `z8-qemu/.local/` 只链接了主检出的 `build`、`firmware`、`sensor-14bit.raw` 和 `venv` 四项，没有链接空白模板。不带 `--template` 时报 `FileNotFoundError`，`--preset all` 也一样。上面写的是主检出的空白模板，只读它：构建器把它稀疏复制到输出卡旁边的临时文件，注入并验收之后才替换输出卡，模板本身不改。`--out-dir /tmp/opencode/cards` 同样不能省：卡构建器默认把输出卡写进 `build/cards/`，而这个 worktree 的 `build/cards` 是指向主检出 `build/cards/` 的链接，不带它就会写进主检出。主检出的 `build/cards/fwext-empty.raw` 是 2026-12-21 这样写进去的那一份，SHA-256 是 `a893c7c5f97e67e9012f85f520cb7ef9537c50182a5e2ece062bb8588cb73ae2`，上面的命令不再碰它，第四条命令改从 `/tmp/opencode/cards/` 取卡。

`build/aio/main.main` 不是这次测量的镜像。计划乙的 worktree 里 `build/aio/` 是 2026-12-15 的 r32 底座合成：`main.main` 81,856,277 字节，Build ID `0xCB2B4F19`，SHA-256 `f2f3e1887779f61d372829dd31a641a2dbc1d4b5f970a18f094ab79c651097ea`，计划乙没有覆盖它。按上面的命令做时，被测 MAIN 是 `build/aio-z8ext/main.main`。

读卡日志一行是一次调用。读的格式是 `pread64 fd=N n=字节数 off=偏移 ret=返回值`，写的格式相同，开头是 `pwrite64`。比对时取三样东西：`FWEXT` 在卡根目录里的目录条目集的位置，`FWEXT` 目录簇的位置，运行后卡上 `FWEXT` 里的文件。最后一条命令列出运行后卡上的全部条目和各自的首簇。目录条目集的位置这样取：卡根目录在 `0x340000`，按 32 字节一项往后读，`FWEXT` 的文件条目集是 `0x85`、`0xC0`、`0xC1` 三项，从 `0x340200` 开始。

2026-12-21 按上面的步骤跑了两次，两次的日志逐行相同。两次的引导冒烟都是 208 项检查全过，干净退出。两次运行挂的都是模板卡的稀疏副本。两次的被测 MAIN 都放在临时目录里，是 `compose()` 的同一份产物，没有用 `build/aio/main.main`，原因见上。

2026-12-22 00:07 写这份记录时按上面的命令又跑了一次，结果相同：被测 MAIN 是 `build/aio-z8ext/main.main`，引导冒烟 208 项检查全过，`error` 为空，干净退出，`stderr.log` 里 `panic` 与 `Z8_UNKNOWN` 的计数都是 0。读卡日志 144 行，与 2026-12-21 的两次日志用 `cmp` 比较没有输出。运行后卡上多出 `FWEXT/SCSEL1.CFG`（64 字节，首簇 11）。第三条命令这次加了 `--out-dir /tmp/opencode/t8/cards`，为的是不覆盖 `build/cards/` 里的模板卡，产物的 SHA-256 与它相同，`fsck.exfat` 退出码 0。

| 证据 | 值 | 判定 |
|---|---|---|
| 卡几何 | 分区偏移 1,048,576，簇 131,072 字节，根目录 `0x340000` | 与模板卡一致 |
| `FWEXT` 条目集位置 | `[0x340200, 0x340260)`，首簇 10 | 与 `FENESTRA` 卡的位置相同 |
| `pread` 命中条目集扇区 | 56 次，都在 `0x340200` 处的扇区 | 固件读到了 `FWEXT` 的目录条目 |
| `pwrite` 命中 `FWEXT` 目录簇 | 1 次，`off = 0x400000`（簇区间 `[0x400000, 0x420000)`） | 固件把 `FWEXT` 当配置目录写回 |
| `pwrite` 落在目录簇之外 | `off = 0x200000`（FAT 首扇区）、`off = 0x420000`（`SCSEL1.CFG` 数据簇） | 与第六节的记录逐项一致 |
| 日志行数 | 144 行（141 次 `pread64`，3 次 `pwrite64`），每次 512 字节，都是 fd 24 | 没有短读，没有出错 |
| 运行后的卡 | 多出 `FWEXT/SCSEL1.CFG`（64 字节，首簇 11） | 模板卡里没有这个文件 |

判定：V4 的 `FWEXT` 变体通过。合成固件读到了 `FWEXT` 的目录条目集，并把 `FWEXT` 当作配置目录写回。读写的种类和顺序与第六节 r32 的记录相同。开头是 MBR 1 次、卡根目录首扇区 3 次、大小写表 13 个扇区各 1 次、分配位图 13 个扇区各 1 次。随后固件交替读卡根目录的两个扇区（`0x340200` 与 `0x340000`），这是目录搜索，共 56 轮。结尾是 3 次写入。与 r32 不同的只有目录搜索的轮数：r32 底座在 120 秒里是 26 轮，这里是 56 轮，两次运行相同。轮数只作记录，不作通过标准。通过标准是三件不变的事：条目集所在的扇区 `0x340200` 被读到，目录簇 `0x400000` 被写一次，运行后卡上有 `FWEXT/SCSEL1.CFG`。

对照：同一份合成用 `build/cards/fen-empty-r31.raw`（空 `FENESTRA` 目录，没有 `FWEXT`）做同样的运行，也跑了两次，记录是 146 行（143 次 `pread64`，3 次 `pwrite64`），`FENESTRA` 条目集扇区 `0x340200` 读 57 次，卡根目录首扇区共读 59 次，运行后卡上多出 `FENESTRA/SCSEL1.CFG`。同一种卡的两次日志逐行相同。`FENESTRA` 卡的日志比 `FWEXT` 卡的多一轮目录搜索（两次读，57 轮对 56 轮），其余逐行相同：开头的读、结尾的 3 次写入（偏移也是 `0x200000`、`0x400000`、`0x420000`）都一样。两张模板卡运行前后的 SHA-256 不变，分别是 `a893c7c5…` 与 `7004b6ca…`。

补充记录，不在测试套件里：用 `fwext-empty.raw` 的稀疏副本另跑了一次 `smoke.execution_probe`（带卡，不带期望值参数，断点表是合成的 `PROBE_SITES`，用时约 25 秒）。六级链各命中一次，没有命中的只有六个事件驱动位。控制块是 `boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`active_drive = 1`、`c64_status = 3`、`boot_cfg_loaded = 0`。也就是说，卡上只有空的 `FWEXT` 目录、没有 `FENESTRA` 时，合成固件同样进入激活态。带 `FWEXT` 目录的卡还没有写进自动化测试。

## 十一、z8-extended 底座上的合成结果（关卡四到六）

被测对象是 `compose()` 在 z8-extended C 4.71 底座（提交 `80f3a63`，内部身份 `04.71.p3`）上的合成，三层叠加层都在里面：MAIN 81,874,944 字节，SHA-256 `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f`，Build ID `0x5503F436`。升级包 `Z_8_AIO_0501p1.bin` 99,118,352 字节，SHA-256 `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba`。固定值在 `BASELINE.md` 的「05.01.p1 合成」一节。第十节是关卡四（纯底座加身份的回退包）的结果，其中 V2 与 V4 没有做，补在本节。关卡五（card-wav 层与可执行映射的延长）和关卡六（spaf 层与默认全开）在计划乙里一次合成（D21），审计与冒烟结果都在本节。本节的冒烟结果取自 2026-12-21 计划乙 Task 7 的运行，由代理用脚本完成，没有人工看图或按键。带卡的项目挂的都是模板卡的稀疏副本，没有直接挂载 `build/cards/` 下的基准卡。交互核验与真机分阶段验证不在计划乙的合成上做，由用户在计划丙的完整包上执行。2026-12-22 计划丙在同一份合成上补了 V3b 的另两个位置和 V3d，结果在第 5 小节，构建期检查和测试套件的记录在第 6 小节。

### 1. 冒烟套件（V1 到 V3c）

命令是 `uv run pytest -q -p no:cacheprovider -m slow tests/test_smoke.py -k "probe or boot_smoke"`。2026-12-21 23:00 到 23:06 的运行结果是 5 项通过，25 项未选，用时 360 秒。测试的夹具每次现场调用 `compose()`，产物哈希等于上面的值。下表的控制块值取自每次探针返回的 `nf_ctrl`，是 Task 7 用临时 pytest 插件 `probe_capture` 记下的，做法同第十节第 1 小节。

| 项 | 测试 | 结果 | 证据 |
|---|---|---|---|
| V1 | `test_boot_smoke_final_package` | 通过 | 无卡引导冒烟 208 项检查全过，干净退出 |
| V2 | `test_execution_probe_chain_sites` | 通过 | 无卡。六个链位点各命中一次：`0x4032DB6C`、`0x4032E130`、`0x44F6D0F8`、`0x44F71040`、`0x44F71800`、`0x401EE070`。没有命中的只有六个事件驱动位点：`0x44F71840`（N-RAW 跳板）、`0x44F71880`（Live 录音保护跳板）、`0x44F72000`（spaf arena）、`0x44F74000`、`0x44F74040`、`0x44F74080`（默认全开跳板和它的两个入口）。它们要拍摄、录像或进菜单才执行。run 层 454 项检查全过 |
| V3 | `test_boot_smoke_and_probe_with_empty_fenestra_card` | 通过 | 空 `FENESTRA` 卡 `fen-empty-r31.raw`。引导冒烟 208 项全过。六级链全命中。`magic = 0x31464E5A`、`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`active_drive = 1`、`c64_status = 3`、`boot_cfg_loaded = 0`。run 层 449 项全过 |
| V3b | `test_execution_probe_with_safe_flag_enters_bypass` | 通过 | `SAFE.FLAG` 卡 `fen-safe-r31.raw`，它的 `SAFE.FLAG` 放在老的 `FENESTRA/` 目录里，放在卡根目录和 `FWEXT/` 里的两种情况当时没有测，2026-12-22 补测的结果见第 5 小节。六级链全命中。`boot_phase = 3`、`safe_bypass = 1`、`bypass_reason = 2`（`NF_BYPASS_SAFE_FLAG`）、`enabled_mask = 0`、`active_drive = 0`、`c64_status = 0`、`boot_cfg_loaded = 0`。run 层 444 项全过 |
| V3c | `test_execution_probe_with_legacy_r17_card_activates` | 通过 | 老卡 `fen-legacy-r17.raw`。六级链全命中。`boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`active_drive = 1`、`c64_status = 3`、`boot_cfg_loaded = 0x07`。run 层 444 项全过 |

与第六节 r32 底座的结果相比，链位点有三处变了：spaf 入口由 `0x40A32040` 变为 `0x44F71040`，链跳板由 `0x40A35000` 变为 `0x44F71800`，处理器由 `0x401EC618` 变为 `0x401EE070`。`enabled_mask` 由 `0x3F` 变为 `0x1FF`。没有命中的位点由四个事件驱动位点变为六个。其余控制块的值与第十节第 1 小节纯底座的值逐项相同，run 层的检查数也相同。每个运行的 `result.json` 里 `error` 为空，`owned_qemu_stopped` 为真，没有意外停止，没有关电，`stderr.log` 里 `panic` 与 `Z8_UNKNOWN` 的计数都是 0。

### 2. V4 读卡证据

做法、命令和逐项记录在第十节第 3 小节，这里只列结论。`FWEXT` 卡 `fwext-empty.raw` 在 2026-12-21 跑了两次，2026-12-22 写这份记录时按文档里的命令又跑了一次，三次的日志逐行相同。引导冒烟都是 208 项检查全过。`FWEXT` 在卡根目录的条目集（`0x340200` 处的扇区）读 56 次，`FWEXT` 目录簇（`0x400000`）写 1 次，目录簇之外的两处写入（`0x200000`、`0x420000`）与 r32 的记录相同，日志 144 行，运行后卡上多出 `FWEXT/SCSEL1.CFG`。同一份合成用 `FENESTRA` 卡 `fen-empty-r31.raw` 在 2026-12-21 也跑了两次，日志 146 行，条目集扇区读 57 次，运行后卡上多出 `FENESTRA/SCSEL1.CFG`。两次 `FENESTRA` 的日志逐行相同，比 `FWEXT` 的多一轮目录搜索。判定：合成固件读到 `FWEXT` 的目录条目集，把 `FWEXT` 当作配置目录写回，退出安全旁路来自真实读卡。补充记录：用 `fwext-empty.raw` 另跑一次带卡探针，控制块是 `boot_phase = 2`、`enabled_mask = 0x1FF`，卡上只有 `FWEXT` 目录时合成固件同样进入激活态。设计 5.2 的 V3d 在 2026-12-22 写成了自动化测试，结果见第 5 小节。

### 3. 构建期审计与 S12

`compose()` 每次合成都跑全部构建期审计，任何一项不过就抛错，不产包。下表的计数取自 2026-12-21 23:58 在提交 `34f3de9` 上合成到 `build/aio-z8ext/` 的 `report.json`，与 Task 5 到 Task 7 各次合成的哈希相同。

| 审计 | 计数 | 结论 |
|---|---|---|
| 底座完整性（S4） | 81,874,944 字节逐字节与底座比较，69,820 字节不同（底座长度以内 45,268 字节，底座之外的 67,235 字节里 24,552 字节），全部落在 102 条登记写入里，对账表放行 19 个条目区间 | 区间外 0 字节 |
| NFP 窗口完整性（S4） | 2,027 个窗口逐个与底座比较（应用 1,576 个，回退 451 个，共 2,225,932 字节）。与登记写入重叠的 2 个窗口都是 `0x40F3E78C` 处的 4 字节，对账表里有处置 | 标记 0 个窗口 |
| 自有单元只读（S4） | spaf core 与 arena 两个单元，2,270 条指令，193 条存储指令，没有一条以单元地址为目标。指向单元内部的 `adrp`、`adr` 共 6 条：5 条在被剔除的直通桩里，1 条在可达代码里（core 偏移 `0x4EC`，按复核过的固定值放行） | 违规 0 条 |
| 可执行映射记录（S12） | RAM `0xA02AAB050`（文件 VA `0x44F16050`）处 32 字节的记录。前像逐字节等于 card-wav 写入的 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}`，后像是 `{2, 15, 0x44F6C000, 0x44F75000, 0x44F6C000}` | 只有终点延长到 `0x44F75000`，`0x44F16061` 处一个字节由 `0x10` 变成 `0x50` |

原有的审计照常通过：单写者与对账覆盖（S5），字符串 id、RAM 别名普查与指针审计（S6，`cross_refs` 为空），拷贝终点仍是底座的 `0x40C00000`。合成报告的计数是 spaf 应用 49、跳过 45、幂等 6，card-wav 应用 29、跳过 6、幂等 4，chain、nraw、liveguard 各应用 2，spaf_defaults 4，cwburst 8，identity 5，尾部层 1，合计 102 条写入。与第六节相比少了 pcnnp 的 5 条，因为合成不再写模型，多了尾部层的 1 条，就是可执行映射的终点。双跑一致性（S9）的测试是 `tests/test_compose.py::test_compose_deterministic`，它每次合成两遍并比较 MAIN 与升级包。`build/aio-z8ext/` 的三个文件与 Task 7 测量用的合成用 `cmp` 比较没有输出。

### 4. 测试套件

2026-12-22 在 `34f3de9` 上（分支 `feat/z8-extended-integration`，运行时工作区只有本文、`BASELINE.md` 和设计文档三份文档的未提交改动，另有一个不属于本计划的未跟踪目录 `video-production/`）把整个测试套件连同慢速测试完整跑了一次，命令是 `uv run pytest -q -rs -p no:cacheprovider`：625 通过，4 跳过，0 失败，用时 22 分 35 秒（00:10 到 00:33），退出码 0，收集时 `-m slow` 选中的 79 项慢速测试全部通过。跳过的 4 项里 3 项需要 PySide6（`tests/test_gui_app.py` 和 `tests/test_gui_shutter_sound.py` 两个模块在导入时整体跳过，各计 1 项。`tests/test_gui_companion_tools.py` 里还有 1 项），另 1 项只在 Windows 执行（`tests/test_gui_shutter_audio.py` 的内嵌 FFmpeg 烟雾测试）。运行前后 `pgrep -fa qemu-system-aarch64` 都没有别的模拟器进程。套件里的慢速冒烟测试（V1、V2、V3、V3b、V3c）在这次运行里又各跑了一遍，都通过。完整日志在 `/tmp/opencode/t8/pytest-full.log`，不在 git 里。运行时文档里本小节这一行还没有写，套件跑完后才补上，没有测试读这份文档。

计划乙最终评审的修复轮之后，2026-12-22 又在 `8a62f7e` 上把整个测试套件连同慢速测试完整跑了一次，命令相同：637 通过，4 跳过，0 失败，用时 22 分 39 秒，退出码 0。合成镜像、升级包和 `report.json` 与上一段记录的逐字节相同（MAIN SHA-256 `bae99685…c02f`，Build ID `0x5503F436`）。完整日志在 `/tmp/opencode/plan-b-final-suite.log`，不在 git 里。

### 5. 计划丙补测的结果（2026-12-22：V3b 的三个位置与 V3d）

计划丙 Task 6 在提交 `ab4099b` 上给卡构建器加了两个预设：`fwext-safe`（`FWEXT/SAFE.FLAG`，卡 `build/cards/fwext-safe.raw`，SHA-256 `2dfd8d6677e9f4971c8958a4db0a38f1c161884b5402f2f090e2f072faa830e3`）和 `root-safe`（`SAFE.FLAG` 在卡根，卡 `build/cards/root-safe.raw`，SHA-256 `a5641891b417899acca8be95e0e4dda74a363593210592b9efb9e7f75427509e`）。两张卡都是 8,589,934,592 字节，`fsck.exfat -n -v` 退出码 0，目录和逐文件哈希核对通过。`fwext-safe.raw` 的 `FWEXT` 在簇 10，`FWEXT/SAFE.FLAG` 是 5 字节。`root-safe.raw` 的卡根 `SAFE.FLAG` 是 5 字节，卡上没有 `FENESTRA` 或 `FWEXT`。V3d 用已有的 `fwext-empty.raw`。

命令是 `uv run pytest -q -m slow tests/test_smoke.py -k "probe or boot_smoke"`，2026-12-22 在 `ab4099b` 上的结果是 8 项通过，25 项未选，用时 555.44 秒。运行由代理用脚本完成，没有人工看图或按键。挂的都是模板卡的稀疏副本，没有直接挂载 `build/cards/` 下的基准卡。控制块的值是测试之外用 `smoke.execution_probe` 再跑一遍记下的（`/tmp/opencode/plan-c/task6/smoke/values.json`，不在 git 里），测试断言其中的 `boot_phase`、`safe_bypass`、`bypass_reason`、`enabled_mask`。

| 用例 | 测试名（`tests/test_smoke.py`） | 模板卡 | `nf_ctrl` |
|---|---|---|---|
| V3b，旧的 `FENESTRA/SAFE.FLAG` | `test_execution_probe_with_safe_flag_enters_bypass` | `fen-safe-r31.raw` | `boot_phase = 3`、`safe_bypass = 1`、`bypass_reason = 2`、`enabled_mask = 0`、`active_drive = 0`、`c64_status = 0`、`boot_cfg_loaded = 0` |
| V3b，`FWEXT/SAFE.FLAG` | `test_execution_probe_with_safe_flag_in_fwext_enters_bypass` | `fwext-safe.raw` | 与上一行相同 |
| V3b，卡根 `SAFE.FLAG` | `test_execution_probe_with_safe_flag_at_card_root_enters_bypass` | `root-safe.raw` | 与上一行相同 |
| V3d，空的 `FWEXT` 卡 | `test_boot_smoke_with_empty_fwext_card_is_active` | `fwext-empty.raw` | `boot_phase = 2`、`safe_bypass = 0`、`bypass_reason = 0`、`enabled_mask = 0x1FF`、`active_drive = 1`、`c64_status = 3`、`boot_cfg_loaded = 0` |

四个用例的 `magic` 都是 `0x31464E5A`，六级链各命中一次，六个事件驱动位点没有命中。V3d 的引导冒烟 208 项检查全过，`owned_qemu_stopped` 为真。判定：V3b 在三个位置都进入安全旁路，V3d 在卡上只有空的 `FWEXT` 目录时进入激活态。设计 5.2 的 V3b 一行说旧 `FENESTRA/SAFE.FLAG` 的路径「要实测」，三个位置的结果相同。V3d 对应图形界面程序新建的 `FWEXT` 目录（设计 D32）。卡预设本身由快速测试 `test_build_r31_card_safe_flag_presets` 和 `test_build_r31_card_fwext_empty_preset` 核对。

### 6. 计划丙的构建期检查与测试套件（2026-12-22）

S7 到 S12 的结果记在 `BASELINE.md` 的「发布冻结（2026-12-22）」一节，这里只记与本文有关的几项。

- 合成没有变（S9）：计划丙的 Task 2 和 Task 4 各自调用 `compose()`，MAIN 与升级包的哈希等于第十一节开头的值。
- 用户侧流程（S10）：用补丁加原厂包重建的升级包与 `compose()` 写出的那一份逐字节相同。`verification.json` 29 项检查，28 项 PASS，1 项 NOT_RUN。
- 独立解封（S11）：`nikon-fw-key-tool/decrypt_firmware.py` 解出 5 个模块，各模块 CRC 与包 CRC 通过。
- 卡上资源与手册（S7）：`card-assets/` 的 18 个文件与 `rules/card-assets.json` 相同，两份 PDF 的大小和 SHA-256 与 `companion_tools.py` 记的相同，图形界面数据目录 47 个文件。
- 快速套件：Task 6 在 `ab4099b` 上 625 通过，4 跳过，4 xfailed，1 xpassed，用时 187.74 秒。Task 7 重写文档并去掉四个 xfail 标记之后，`uv run pytest -q tests/test_release_tool.py tests/test_gui_data.py -m "not slow"` 的结果是 212 通过，3 项慢速测试未选，两次运行分别是 110.82 秒和 110.91 秒。
- 完整套件（Task 8）：2026-12-22 14:44 到 15:10 在 `64ce193` 上运行，分支 `feat/z8-extended-integration`，运行时 `git status --short` 没有输出。命令是 `uv run pytest -q -rs -p no:cacheprovider`，只运行一次：713 通过，4 跳过，0 失败，用时 25 分 41 秒（pytest 计 1541.28 秒），退出码 0。收集到 715 项，收集时 `-m slow` 选中的 83 项慢速测试全部通过。另有 2 个模块在导入时跳过，各计 1 项，所以通过加跳过一共是 717 项。跳过的 4 项里 3 项需要 PySide6：`tests/test_gui_app.py:28` 和 `tests/test_gui_shutter_sound.py:21` 是模块级的 `importorskip`，`tests/test_gui_companion_tools.py:220` 是一个用例。另 1 项只在 Windows 执行，是 `tests/test_gui_shutter_audio.py:627` 的内嵌 FFmpeg 烟雾测试。运行后工作区仍然干净。完整日志在 `/tmp/opencode/task8/pytest.log`，不在 git 里。
- 发布产物复现（Task 8）：完整套件跑完之后，15:10 到 15:11 把 `uv run python scripts/build_release_patch.py` 和 `uv run python scripts/build_gui_data.py` 各运行一次，退出码都是 0，发布脚本用时 52.9 秒。`main.main`、升级包、补丁和 `card-models.json` 的 SHA-256 与运行前相同。`release-manifest.json` 的内容没有变，SHA-256 仍是 `dad1dfa079996dfb2095dbf4522d276675f858566c46040c770268876de16e11`（4,196 字节）。数据目录仍是 47 个文件，逐个文件的 SHA-256 与运行前相同。归档步骤的输出是 `copied 0, already there 4, absent 1`，缺的那个文件是仓库根目录的 `model-combinations.json`，它已经不在 git 里。`build/aio-z8ext/report.json` 的 SHA-256 从 `32f915e0…` 变成 `69749580…`，大小仍是 25,912 字节。旧文件的哈希与 Task 4 报告记的相同，所以它生成于提交 `f10fc8a` 之前。`f10fc8a`（13:41）把报告的 `schema` 从 `z8aio-compose/v1` 改成 `z8aio-compose/v2`，两个字符串一样长。`compose()` 每次先删除输出目录，旧文件没有留下，所以没有做逐字节比较，也没有核实这是唯一的差别。
- 最终评审修正（Task 7 的第 2 轮修正，2026-12-22）：代码提交是 `a60f90c`。`uv run pytest -q tests/test_card_assets.py tests/test_gui_controller.py tests/test_release_tool.py tests/test_gui_data.py -m "not slow"` 是 295 通过，4 项慢速测试未选，用时 114.89 秒。快速套件 `uv run pytest -q -p no:cacheprovider -m "not slow"` 是 635 通过，4 跳过，83 项未选，用时 217.98 秒。`scripts/build_release_patch.py` 运行一次，用时 52.2 秒，`release-manifest.json` 变为 4,353 字节，SHA-256 `6cfee16e5744f4ab1d8c9561f65596f30d4ae7f7f2c54403fc44932cd129fbb3`，补丁、升级包和 `card-models.json` 的 SHA-256 没变。上一条里的 `dad1dfa0…` 是 15:11 那次运行时的值。之后 `scripts/build_gui_data.py` 运行一次，数据目录 47 个文件里只有 `release-manifest.json` 的哈希变了。完整套件在最终代码上的结果见本节第 8 小节。
- 模拟器纪律：Task 6 三次带模拟器的运行前后，`pgrep -fa qemu-system-aarch64` 都没有别人的进程。Task 7 没有运行模拟器。Task 8 的完整套件运行前后，以及两个构建脚本运行之前，`pgrep -fa qemu-system-aarch64` 也都没有别人的进程。


### 7. z8-qemu 交互核验（2026-12-22，用户人工执行）

会话：完整的 05.01.p1 合成（Build ID `0x5503F436`，MAIN SHA-256 `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f`，`build/aio-z8ext/main.main`，启动前按哈希核对）。卡是 `fwext-empty` 模板的稀疏副本 `/tmp/opencode/manual-fwext-run.raw`，卡上只有空的 `FWEXT` 目录，没有模型文件。命令同第三节会话甲，只是固件路径换成 `build/aio-z8ext/main.main`，`--port 8778 --native-controls --seconds 3600`，浏览器访问 `http://127.0.0.1:8778`。2026-12-22 约 20:00 由代理启动，核验结束后由代理结束进程。运行期间主机负载偏高（另一会话在渲染视频），画面响应偏慢。

结果（用户 2026-12-22 确认）：

| 项 | 内容 | 结果 |
|---|---|---|
| V5 | 扩展菜单入口、各子页与版本信息（第三节第 1 小节的按键步骤，按新底座的菜单结构调整） | 通过 |

没有做的项：V6（主体检测勾选页）、V7（自定义快门音）、V8（照片 LUT 选择页）、V9（S&Q 入口与快捷键）、V10（N-RAW 画质标签）在 z8-extended 底座的合成上还没有做交互核验，仍由用户安排。真机分阶段验证没有开始，`release-manifest.json` 的 `device_verified` 仍是 false。

### 8. 最终代码上的完整套件（2026-12-22）

最终代码的提交是 `a60f90c`（计划丙最终评审的代码修正），其后的提交只改文档。

- 完整套件在 `17edebd` 上运行一次（18:57 到 19:24），命令 `uv run pytest -q -rs -p no:cacheprovider`：714 通过，4 失败，4 跳过，用时 26 分 39 秒。跳过的 4 项同前（3 项要 PySide6，1 项只在 Windows 执行）。
- 4 个失败都是模拟器引导窗口测试：`tests/test_smoke.py::test_boot_smoke_final_package`、`::test_boot_smoke_and_probe_with_empty_fenestra_card`、`::test_boot_smoke_with_empty_fwext_card_is_active`、`tests/test_smoke_z8ext_base.py::test_base_boot_smoke_without_card`。症状相同：120 秒窗口内只有 57、57、2、57 项检查（门槛 200），没有失败的检查项，零 panic，零 `Z8_UNKNOWN`，固件 SHA-256 `bae99685…c02f` 正确，`owned_qemu_stopped` 为真，串口只有 3 行输出。原因是主机负载：运行期间另一个会话在渲染视频并运行语音模型（20 核负载约 6），复审子代理同时跑了 295 个测试。模拟器用指令计数时钟（`icount0-sleep`，输入时钟是 `QEMU_CLOCK_VIRTUAL`）并受墙钟上限约束，CPU 被抢时窗口内推进的虚拟时间变少。
- 负载更高时（渲染进行中，负载 9.5）单独重跑这 4 项（19:25 到 19:33）：4 失败，症状相同。
- 主机空闲后（负载 0.9）单独重跑这 4 项（20:19 起）：4 通过，用时 9 分 15 秒。日志在 `/tmp/opencode/plan-c-rerun4b.log`，不在 git 里。
- 判断：这 4 个测试对主机负载敏感，在空闲主机上通过；冒烟代码、冒烟测试和合成流程自 `ab4099b` 起没有改动，同样的测试在 `64ce193` 上随完整套件通过（713 通过，第 6 小节）。空闲主机上的整套运行没有再做，这是一条待办：下次冻结前在空闲主机上跑一次完整套件。
