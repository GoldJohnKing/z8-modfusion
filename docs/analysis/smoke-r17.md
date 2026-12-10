# r17 合成固件 z8-qemu 引导冒烟（P2 Task 16）

日期：2026-12-09，2026-12-10 对独立评审修复后的镜像重跑。被测产物：
`build/aio/main.main`，SHA-256 与 Build ID 以 `BASELINE.md` 的冻结表为准
（本次实测的被测镜像哈希与冻结表一致）。

## 一、引导冒烟（自主，已通过）

**门禁范围（终审修正）**：本项验证的是「变长 MAIN（81,856,277 B，含
card-wav 追加区）能被完整加载并引导」——run_native 以 QEMU loader
设备把 `main.main` 作为裸 MAIN 置于 0x40160000，**不解析升级包容器**。
升级包（XOR 封装、模块目录、CRC/SHA1）的机器侧验证由 compose 测试的
独立解包校验承担（不依赖封包库自身的回读）；「真机升级程序是否接受
变长包」没有机器侧检查覆盖，属真机第 1 阶段专项（见
plan-device-stages.md）。

调用 `z8-qemu/tools/run_native.py`（只调用不修改）头 less 运行
（无 `--port`，无 Web 控制台，无任何 UI 交互；符合本仓 AGENTS.md
的自主冒烟边界）：

```
run_native.py --firmware build/aio/main.main \
  --experimental-main-sha256 f4db37c6…（钉内容） \
  --mcu .local/firmware/EX.bi --qemu .local/build/qemu-system-aarch64 \
  --raw .local/sensor-14bit.raw --output <fresh> --seconds 120
```

门禁（`src/z8aio/smoke.py::boot_smoke`，测试
`tests/test_smoke.py::test_boot_smoke_final_package`）与结果：

| 门禁 | 结果 |
|---|---|
| 引导检查全过 | ✅ 208 项全过（与 Nikon_Z8_RE 记录的 208 一致；门禁下限 200） |
| 干净退出 | ✅ error=None、owned_qemu_stopped、无 unexpected stop |
| 零 panic | ✅ stderr 与 6 路 EX 串口日志零命中 |
| 零 Z8_UNKNOWN | ✅（「no unmodeled MMIO」检查项通过） |
| 拍摄就绪 | ✅ 2026-12-10 重跑：末采样 raw pipeline 99 帧、scanout 30 帧、switch 2 帧、未掉电 |

2026-12-10 的重跑由 `tests/test_smoke.py::test_boot_smoke_final_package` 执行，
208 项全过，结果与上表一致。

变长 MAIN 经 z8-qemu 钉版 ac94090 的 grown-main 加载路径完整引导，
A53 四核 + EX MCU 全部到场。

## 二之甲、执行证据（断点计数，终审 #4 项，已通过）

`src/z8aio/smoke.py::execution_probe`（测试
`tests/test_smoke.py::test_execution_probe_chain_sites`）：镜像
run.py 的非 native 冒烟（boot + stream 菜单渲染流），以 Z1 硬件
断点对合成新增代码逐点计数。实测结果（2026-12-09，新镜像
f4db37c6…）：链上五级在整机语境全部命中——

| 位点 | 命中 |
|---|---|
| 0x4032DB6C（spaf 文本查询 span 桩代表位） | ✅ |
| 0x4032E130（链首，0x4032E130 三方链头） | ✅ |
| 0x44F6D0F8（card-wav 换串桩入口） | ✅ |
| 0x40A32040（spaf core 入口，换窗后） | ✅ |
| 0x40A35000（链解栈跳板） | ✅ |

2026-12-10 重跑（`tests/test_smoke.py` 两项全过，另单独跑一次探针记录结果）：
上表五级各命中 1 次。未命中清单如实记录三个事件驱动位：0x40A36000（nraw 跳板，
需 N-RAW 快照单项更新）、0x40A37000（liveguard 跳板，需已选自定义 WAV 的快门
请求）、0x40A33000（spaf arena，需 AF producer 活动）。此前探针在计算未命中
清单之前已经清空了安装表，返回值恒为空集，2026-12-10 已修（smoke.py）。
这三个位由 unicorn 执行级测试（test_nraw、test_liveguard、test_chain）与
人工核验覆盖。

## 二之乙、待用户确认的交互冒烟（拍照/录像）

按本仓 AGENTS.md 的 z8-qemu 交互规则，菜单导航、按键与快门类验证
必须先向用户报告方案并获确认才能执行。以下为拟定步骤（Task 17
人工核验清单的机器侧部分）：

1. **HE 拍照（/capture 路线）**：`run_native.py --port <web端口>
   --card <新虚拟卡> --native-controls --contact-replay
   tools/native-he-capture-contacts.json --experimental-he-still
   --experimental-preparation-profile --experimental-capture-selector5
   --experimental-timed-single --experimental-shared221
   --experimental-boundary-inputs --experimental-sensor-source-clock
   --experimental-yuv-channels --experimental-movie-selector16`
   （z8-qemu 文档 native-he-stills.md 的「reproduce original EX
   capture」既有固定序列）。注意：合成固件的照片菜单在 a16 后插入了
   spaf 行（行 17），若接触序列里含 a17 之后的菜单下移，需用户在
   Web 控制台人工微调或确认调整后的序列。
2. **短录像**：Web 控制台（`--port`）由用户以原生 Movie 模式触发
   Record/停止，或用户提供确认的固定 /button 序列后代跑。
3. 上述两项通过后，才进入真机分阶段刷写讨论。

## 三、结论

引导冒烟（208/208、零 panic、零 Z8_UNKNOWN、干净退出、拍摄就绪）与
链上五级执行证据（断点计数）通过；变长 MAIN 的加载、引导与合成代码
的真实执行获得机器侧门禁。升级包容器的机器侧验证由独立解包校验
（nikon-fw-key-tool）承担；真机对变长包的接受度与功能级（拍照/录像）
验证按上节方案待用户确认后执行。

## 四、B13 卡文件读证据（自动化，2026-12-10 通过）

用户真机验证期间授权的仿真侧补验：FENESTRA 六文件落卡后的读证据。

**卡部署**（tools-src/exfat-inject/，三路验证）：
1. 写入：LTRData.DiscUtils.ExFat（纯托管 .NET，免挂载流写入；用已装的
   Windows SDK 交叉编译 linux-x64 自包含二进制后在 WSL 内运行，零新增
   安装零提权）向 mkfs.exfat 空白分区镜像写入 `FENESTRA/` 六文件。
   修正一处库行为差异：目录流项的 DataLength/ValidDataSize 库写为实际
   用字节数（576），exFAT 规范实现（exfatprogs fsck/Windows/内核）要求
   目录尺寸为簇链全长（128 KiB）——按规范补齐并重算条目集校验和。
2. 嵌回 MBR 卡（build/cards/fen-card.raw）。
3. 验证：fsck.exfat `clean, directories 2, files 6`；z8-qemu
   inspect_virtual_exfat 目录清单；VirtualExfatFile 逐文件哈希回读
   六文件与钉死值全等。

**读证据**（LD_PRELOAD pread64 偏移记录器，tools-src/preadlog.c，
项目自带 clang 编译，无 strace 依赖）：
- 会话：run_native 头 less 150 s + FENESTRA 卡，208 项检查全过、
  liveview 正常（161 帧）、干净退出——卡的存在与内容不破坏引导。
- pread 交集：六文件全部命中（STARTUP-Z8.0 全文 64 B；五个 .wlm 各读
  头部 1-2 KiB——插件启动期的文件头校验形态）；根目录簇（FENESTRA
  目录项所在）读取 3 次——exFAT 挂载扫描成立。
- **插件写回证据**：相机在 FENESTRA/ 内新建 `BOOT-Z8.FLAG`（64 B，
  12 次 pwrite 落在 FAT/目录簇/新文件区）——fenestra 插件在卡上活跃的
  直接证据。
- 会话后六文件内容哈希与钉死值仍全等（相机读写未破坏）。

**结论**：B13 的机器侧证据链完整（挂载 → 读文件 → 插件激活写回 →
内容完好）；.wlm 的功能级读取（胶片模拟/实况照片等生效）为菜单驱动的
懒加载，与人工核验/真机验证合并覆盖。

## 五、B14 拍照（HE★，自动化，2026-12-10 通过）

工具自带固定接触序列（native-he-capture-contacts.json，上游文档的
「reproduce original EX capture」合格复现参数）+ 新虚拟卡，run_native
头 less 运行至虚拟 66 s：

- 会话：280 项检查全过、干净退出、接触 100 条全投递。
- 捕获完成：HE 引擎 jobs=1、acks=1、stop_acks=1（capture_ready /
  capture_retired 置位）。
- 卡上落盘：相机自建完整目录（NIKON001.DSC、DCIM/100NCZ_8/、
  NIKON/Z_8/、CUSTOM_SOUND/——card-wav 功能目录）+
  `DCIM/100NCZ_8/DSC_0001.NEF`（29,337,088 B，抽取回读
  SHA-256 `30fee271…` 与卡上值全等）。
- NEF 审计（上游 audit_he_nef + 自编译 decode_he）：压缩标记 14
  （HE★ 原生）、8280×5520、RAW 带全量解码 45,705,600 样本（恰为
  全幅）、三个内嵌 JPEG（160×120 / 640×424 / 8256×5504）全部解码。
- 像素级比对（上游 audit_he_pixels 对合成传感器输入）：
  45,705,600 样本全比、最大误差 30/16383、平均绝对误差 1.34、
  producer 零失配、receiver 带全等——功能 HE 算术的合格容差
  （上游文档口径，非物理画质鉴定）。

注：lossless14 审计路径（audit_nef.py）不适用于 HE 产物；其钉死
stock 哈希的断言按补丁 MAIN 钉版语义放开一行（副本运行，上游文件
未改动，diff 入档于本次提交说明）。

## 六、B14 录像（有界，2026-12-10）

工具自带固定接触序列（native-movie-recording-contacts.json：进 Movie、
v30/30.4 与 v40/40.4 两次 Record 按放、v50 回 Photo）+ 完整原生档
（HE 四件套 + Movie 档含 selector10）+ 新虚拟卡，运行至虚拟 60 s：

- 会话：153 项检查全过、8/8 接触全投递、干净退出、零未知硬件。
- 视频引擎到达其控制编程段（ENGINE1543 的 `0x103` RMW——上游文档
  记载的录像准备边界）。
- **卡上无录像文件**：与上游自身的合格包络一致（其文档明言
  「no encoded movie, card closure or saved-file playback is qualified
  by these preparation results」；其对照运行的停止卡同样无电影文件）。
  编码图片与落盘属上游未合格化的分立边界（需事件时钟模型 + 主输出
  模型 + 宿主编码器，且即便启用也仅到「有界图片编码」）。

**定级**：录像流程在合成固件上按上游合格包络通过（序列处理干净、
无故障、干净恢复）；实际录像文件的验证归真机 B14（用户既定计划）。
