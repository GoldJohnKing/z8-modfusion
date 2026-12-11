# 普通用户使用说明：生成并验证 Z8 ModFusion 固件

本文面向不打算配置开发环境的 Nikon Z8 用户。按本文操作，你可以在
Windows 上直接运行图形界面程序，也可以下载命令行固件生成套件，配合
自行取得的原厂固件包在本地生成并校验升级包 `Z_8_AIO_0406p1.bin`。

工作方式：套件里的脚本从你自备的原厂 `Z_8_0311.bin` 中提取原厂
MAIN，应用套件附带的预编译补丁，再重封为升级包并逐项校验。补丁
本身不携带原厂固件内容（补丁里的修改指令要么是新字节，要么是
「从你的原厂文件指定位置复制 N 字节」的指令）。

阅读本文前，请先了解风险：这是第三方修改固件，不是 Nikon 官方产品。
刷写有风险，可能影响相机正常工作。详见第五节和
[仓库首页](https://github.com/GoldJohnKing/z8-modfusion)的免责声明。

本版本（04.06.p1）的验证状态：已通过 z8-qemu 仿真引导冒烟与链上
执行探针（2026-12-11）；真机验证未执行。新增的主体识别模型优化
权重来自 YCX81 的 expeed7-models
（https://github.com/YCX81/expeed7-models），权重派生自厂方固件数据，
检测效果未在相机上验证。详见仓库 README 的当前版本信息表。

## 一、发布文件说明

从 GitHub Release 页面（Releases）下载以下文件：

| 文件 | 说明 | 是否必需 |
|---|---|---|
| `z8-modfusion-gui-v0.0.1-win64.exe` | 图形界面程序：双击运行，选好原厂固件后生成升级包和 FENESTRA 卡文件 | Windows 用户推荐 |
| `z8-modfusion-kit-v04.06.p1.zip` | 固件生成套件：命令行生成与验证脚本、预编译补丁、manifest、封包代码 | 用命令行方式时必需 |
| `fenestra-card-files.zip` | FENESTRA 功能需要的 6 个存储卡文件 | 用命令行套件、并且刷机后要用 FENESTRA 功能时需要 |
| `SHA256SUMS.txt` | 发布文件的 SHA-256 清单 | 建议下载 |

另外你需要自行准备一个文件：

| 文件 | 说明 | 获取途径 |
|---|---|---|
| `Z_8_0311.bin` | Nikon 官方 Z8 固件 C 3.11 升级包（99,051,117 字节） | 自行取得（见第三节），本项目不分发 |

所有关键文件的哈希（套件内的 [release-manifest.json](../release-manifest.json)
与 `SHA256SUMS.txt` 也可查到）：

| 文件 | 大小（字节） | SHA-256 |
|---|---:|---|
| 预编译补丁 `Z_8_AIO_0406p1.patch`（已含在套件内） | 7,499,991 | `46bf5addf00d11ba1c9697b833870f766b6c67b4003ab97fedeb6e2d3bb163c7` |
| `Z_8_0311.bin` | 99,051,117 | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` |
| 生成的 `Z_8_AIO_0406p1.bin`（校验目标） | 99,099,685 | `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511` |

`Z_8_0311.bin` 的作用有两个：封包骨架（脚本从它恢复 XOR 密钥表、
复制头部骨架和四个不修改的模块）和补丁基底（原厂 MAIN 从它提取）。
所以这个文件必须从可信渠道取得，哈希必须与上表一致。

### 用图形界面程序（Windows）

`z8-modfusion-gui-v0.0.1-win64.exe` 不需要安装 Python 或其它环境。
第二节到第四节的命令行步骤都可以跳过。第五节的命令行验证也不必执行，
其中的 `verification.json` 字段说明可供参考。

1. 把 exe 放在一个可以写入的文件夹里，双击运行。如果 Windows
   提示「Windows 已保护你的电脑」，点「更多信息」，再点「仍要运行」。
   程序没有数字签名，这个提示会出现。
2. 点「选择原厂固件…」，选中你自己的 `Z_8_0311.bin`。也可以把这个
   文件拖进窗口。程序只认 SHA-256：不是 C 3.11 的文件会被拒绝，
   状态行显示「SHA-256 不匹配」。
3. 状态行显示「SHA-256 与期望值一致」后，点「生成并校验」。
4. 如果 exe 旁边的 `out` 文件夹已经存在，程序会先问你是否删除整个
   文件夹。点「是」才开始生成。
5. 生成完成后出现提示。把 `out` 文件夹里的所有文件复制到存储卡
   根目录，卡上只保留这一个 `.bin` 文件（其它 `.bin` 文件先移走或
   删掉），然后按第六节操作相机。

`out` 文件夹在 exe 旁边，里面是 `Z_8_AIO_0406p1.bin`、`FENESTRA`
文件夹和校验报告 `verification.json`。用图形界面程序不需要另外
下载 `fenestra-card-files.zip`。界面右上角的问号图标（帮助）里有使用说明、
包含的上游项目和许可全文。界面的浅色或深色跟随系统设置。

## 二、环境准备

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11（已在 Windows 11 实测）；Linux（已在 WSL2 Ubuntu 实测）；macOS 未测试（代码纯标准库、无平台专用调用，理论可运行，发布前未验证） |
| Python | 3.12 或更高。实测：3.12（Linux，含完整测试套件）、3.13.9（Windows 11）、3.14（Linux，命令实测） |
| 第三方库 | 不需要。脚本只用 Python 标准库 |
| 网络 | 不需要。脚本不联网下载任何东西 |
| 管理员权限 | 不需要 |
| 磁盘空间 | 约 500 MB（输入与输出文件合计约 300 MB，另留余量） |

Windows 用户安装 Python：从 python.org 下载安装包，安装时勾选
"Add python.exe to PATH"。之后在 PowerShell 里用 `python` 命令。
Linux / macOS 一般用 `python3` 命令。

## 三、下载与文件准备

第一步，下载第一节列出的 Release 文件，放到一个工作文件夹。

第二步，取得 `Z_8_0311.bin`（必须恰好是 C 3.11 版本）。工具按
SHA-256 与包结构双重校验，只接受 C 3.11，拿到 C 3.12 等其他版本
会被拒绝。原厂包不随本项目分发，由你自行取得：Nikon 官方下载中心
目前（2026-12）主推 C 3.12，C 3.11 的官方页面已下线
（NikonFirmwarePatch issue #11 记录 2026-10-29 起各语言版本 404）。
请通过你信任的渠道取得恰好 C 3.11 的原包，再用上表哈希核对，哈希
不符就不要用。

第三步，校验文件哈希。

先核对整个套件的完整性（`SHA256SUMS.txt` 随套件附带，其内容应与
Release 页面公布的一致）：

Linux / macOS（在解压后的套件根目录执行）：

```sh
sha256sum -c SHA256SUMS.txt
```

Windows（PowerShell，逐个用 `Get-FileHash` 对照 `SHA256SUMS.txt`
的每一行）：

```powershell
Get-FileHash .\inputs\Z_8_AIO_0406p1.patch -Algorithm SHA256
Get-FileHash .\Z_8_0311.bin -Algorithm SHA256
```

套件校验通过后再核对自备的原厂包。这一步很重要：工具判断通过与否
依据的是套件内的 manifest，如果整个套件（manifest 与补丁一起）被
替换过，工具无法发现；用 Release 页面公布的哈希核对套件，是把信任
建立在页面而不是套件自身上。

第四步，解压 `z8-modfusion-kit-v04.06.p1.zip`（zip 带顶层目录，解压
得到 `z8-modfusion-kit-v04.06.p1/`）。套件的 `inputs` 目录已附带预编译
补丁和放置说明；把 `Z_8_0311.bin` 放进同一目录。目录结构如下
（文件名保持原样，不要改名）：

```text
z8-modfusion-kit-v04.06.p1/
├── scripts/
│   └── release_firmware.py
├── src/z8aio/…
├── refs/z8-card-wav/…
├── release-manifest.json
└── inputs/
    ├── README.txt
    ├── Z_8_AIO_0406p1.patch   ← 套件已附带
    └── Z_8_0311.bin           ← 你自行取得后放入
```

也可以把 `Z_8_0311.bin` 放在套件根目录，脚本同样能找到。用命令行
参数 `--stock` 可以指向任意位置。

## 四、固件生成

在套件根目录（`scripts` 的上一级）打开终端：

- Windows：资源管理器进入该目录，地址栏输入 `powershell` 回车。
- Linux / macOS：`cd` 进入该目录。

执行生成命令：

```text
python scripts/release_firmware.py build
```

脚本会依次做六件事：加载 manifest、校验原厂包（大小、SHA-256、
官方身份、包结构）、提取原厂 MAIN（并核对基准哈希）、应用预编译
补丁（记录校验 + 结果哈希核对 + 六处身份校验）、重封（复用与开发者
构建完全相同的封包代码）、读回验证。全部通过后，产物写入 `out`
目录。典型输出（实际输出打印完整绝对路径，此处以套件内相对路径
示意，路径随你的环境变化）：

```text
z8aio-release 1.0.0 — firmware 04.06.p1 (0x7F71DFF6)
[1/6] load manifest: release-manifest.json
[2/6] verify stock package: inputs/Z_8_0311.bin
[3/6] extract stock main from stock package
[4/6] apply precompiled patch: inputs/Z_8_AIO_0406p1.patch
[5/6] repack upgrade package from patched main
[6/6] readback verification: PASS
wrote out/Z_8_AIO_0406p1.bin
wrote out/verification.json — result: PASS
```

成功时 `out` 目录里会有两个文件：

```text
out/
├── Z_8_AIO_0406p1.bin      ← 生成的升级包
└── verification.json       ← 验证报告
```

建议最后再用公布值独立核对一次产物（不依赖套件自身）：

```sh
sha256sum out/Z_8_AIO_0406p1.bin
# 期望值：2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511
```

Windows 用 `Get-FileHash .\out\Z_8_AIO_0406p1.bin -Algorithm SHA256`
对照同一期望值。

常见失败与处理：

| 现象 | 原因 | 处理 |
|---|---|---|
| `input.stock.exists` FAIL | 没找到 `Z_8_0311.bin` | 检查文件是否在 `inputs` 或套件根目录，或用 `--stock` 指定完整路径 |
| `input.stock.sha256` 或 `input.stock.official` FAIL | `Z_8_0311.bin` 不是官方原版 C 3.11 | 从可信渠道重新取得，按第三节校验哈希 |
| `input.stock_main.sha256` FAIL | 原厂包结构被改动过 | 换官方原版 |
| `input.patch.*` FAIL | 补丁缺失、损坏或与套件 manifest 不配套 | 重新下载套件；不要混用不同版本的套件与补丁 |
| `patch.apply` FAIL | 补丁记录损坏（通常伴随 `input.patch.sha256` FAIL） | 重新下载套件 |
| `main.identity.*` FAIL | 补丁与 manifest 版本身份不符 | 同上，不要混用版本 |
| `output.exists` FAIL | `out` 里已有不匹配的旧产物 | 按提示删除旧文件，或加 `--force` 重建 |

失败时脚本返回非零退出码，不会留下看似有效的升级包文件（一个例外：
带 `--force` 重建时如果旧文件本来就不匹配、中途又失败，旧文件会
原地保留，删除它即可）。把 `out/verification.json` 发给维护者，
可以加速排查。

## 五、固件验证

生成后可以再独立执行一次验证命令（输入和产物全部重新检查一遍）：

```text
python scripts/release_firmware.py verify
```

典型输出：

```text
z8aio-release 1.0.0 — firmware 04.06.p1 (0x7F71DFF6)
[1/5] load manifest: release-manifest.json
[2/5] verify stock package: inputs/Z_8_0311.bin
[3/5] extract stock main and apply patch: inputs/Z_8_AIO_0406p1.patch
[4/5] verify package: out/Z_8_AIO_0406p1.bin
[5/5] readback verification
wrote out/verification.json — result: PASS
```

报告 `out/verification.json` 里每项检查有三种状态：`PASS`（通过）、
`FAIL`（不通过）、`NOT_RUN`（本次未执行）。各项含义：

| 检查项 | 含义 |
|---|---|
| `input.stock.*` | `Z_8_0311.bin` 存在、大小、SHA-256、官方身份、包结构全部通过 |
| `input.stock_main.sha256` | 从原厂包提取的 MAIN 与 BASELINE 基准哈希一致 |
| `input.patch.*` / `patch.schema` / `patch.version` | 补丁存在、大小、SHA-256，格式与版本身份与 manifest 一致 |
| `patch.apply` | 补丁记录全部通过结构校验（界内、不重叠、追加区全覆盖）并成功应用 |
| `main.result.sha256` | 补丁应用结果逐字节等于冻结的合成 MAIN（`1c0e9760…`） |
| `main.identity.pub_ver` / `runtime_id` / `trailer_id` / `tail_banner` | 结果 MAIN 内四处版本标记：公共版本指令编码 `04.06`，运行时身份、尾部身份与尾部横幅写 `04.06.p1` |
| `main.identity.crc16_hood` | 重封器管辖的 CRC16 邻域守恒 |
| `main.identity.build_id` | Build ID 字段、公式重算值、manifest 三者一致（`0x7F71DFF6`） |
| `output.size` / `output.sha256` | 产物大小 99,099,685 字节、SHA-256 与冻结参考一致 |
| `container.readback` | 升级包独立解包解析：SHA-1、包 CRC16、模块目录、逐模块 CRC16、模块名、四个未修改模块与你原厂包逐字节一致 |
| `container.eg_matches_main` | 从包里读回的 EG 模块与补丁结果 MAIN + CRC16 尾巴逐字节一致 |
| `independent.alternate_decoder` | `NOT_RUN` 是正常的：这是开发者发布前的额外校验（需要四机型原厂固件和 numpy），用户侧不执行 |

只有报告 `result` 为 `PASS`（所有必需项通过，`NOT_RUN` 不影响），
`out/Z_8_AIO_0406p1.bin` 才是当前版本的有效升级包。

verify 的报告默认写在被验证包所在目录（`--output-dir` 可改）；验证
存储卡上的文件时会在该目录生成 `verification.json`，验证完可删除。

## 六、后续刷写说明

以下步骤来自本项目的真机验证记录（[plan-device-stages.md](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/plan-device-stages.md)、
[manual-verification.md](https://github.com/GoldJohnKing/z8-modfusion/blob/main/docs/manual-verification.md)）。请先通读再操作。

刷写前确认：

1. 相机是 Nikon Z8。本整合包只针对 Z8，基线是官方 C 3.11；真机验证
   是在 C 3.11 基线上完成的。
2. 相机电池满电，升级过程不能断电。
3. 备份存储卡上重要内容。相机自定义设置无法直接备份的，记下关键项。
4. 手头留好回退文件：官方 `Z_8_0311.bin`（降级回原厂，你已经有了）。
   详见下文「如果出问题」。
5. 准备一张相机能正常读写的存储卡（按原厂升级要求准备）。

拷贝文件到存储卡：

1. 把 `out/Z_8_AIO_0406p1.bin` 复制到卡根目录，文件名不用改。相机
   不按文件名识别固件，只要是 `.bin` 文件并且校验通过就能识别
   （维护者实测）。卡上只保留这一个 `.bin` 文件：回退用的
   `Z_8_0311.bin` 等其它 `.bin` 文件先移走或删掉，否则相机可能
   识别到其中任意一个。
2. 要使用 FENESTRA 功能的，把 `FENESTRA` 文件夹整体复制到卡根目录
   （六个文件，哈希见下表）。图形界面程序已经在 `out/FENESTRA` 里生成
   好这六个文件；用命令行套件时，从 `fenestra-card-files.zip` 解压取得。

```text
<卡根>/
├── Z_8_AIO_0406p1.bin    ← 刷机用（刷完可删）
└── FENESTRA/
    ├── STARTUP-Z8.0
    ├── filmsim.wlm
    ├── livephoto.wlm
    ├── lut.wlm
    ├── portrait.wlm
    └── slotcard.wlm
```

FENESTRA 卡文件哈希（来自 fenestra-z8 v71.7-r17）：

| 文件 | 大小（字节） | SHA-256 |
|---|---:|---|
| `STARTUP-Z8.0` | 64 | `2ec2832aba51a344eda779c13c4bbab56dde6ac82e270df276de7990cd477636` |
| `filmsim.wlm` | 32,540 | `259f58db7f859e808829214675a76a37320e43b0b91706202abfe0eb1dd3817e` |
| `livephoto.wlm` | 15,860 | `65a92348b4a963641c21e6674f42347646595ee294007e05d2160f670ba855f8` |
| `lut.wlm` | 15,624 | `596e37ccfd957b595500206dd3a22a278c50210bdfd5d6493ac6c4e65eaecee2` |
| `portrait.wlm` | 7,348 | `857a234dcafeec087bdcd01d6020f52e8638121e7513ee2b2cc6b78ec52d26b0` |
| `slotcard.wlm` | 56,552 | `299a90e8706495d2bb47ba2431de980e93cdc9fa84f7c51d992f3b9176bc5d9f` |

执行升级：

1. 卡插入相机，开机。
2. 相机菜单：设定菜单 → 固件版本 → 升级，按屏幕提示确认执行。
3. 升级过程屏幕可能黑屏较久，不要断电、不要开仓门。
4. 完成后相机重启。进入设定菜单 → 固件版本，确认显示 **04.06.p1**。

关于升级包长度：本升级包比原厂 C 3.11 包长 48,568 字节（变长容器，
FENESTRA 与自定义快门音的功能代码需要更多空间）。04.06.p0 的真机
验证已确认变长包可以按常规升级流程刷入；04.06.p1 尚未上机验证。
Nikon 官方文档没有对变长包格式作出任何确认，这一点请你知悉。

如果出问题：

1. 升级中出错或升级后相机异常，先停止，不要反复尝试不明的升级操作。
2. 回退预案（按优先级，来自 `docs/plan-device-stages.md` 第 0 步）：
   - 优先：同版本、原厂长度的 fenestra 包 `Z_8_0406.bin`（版本号同为
     04.06、包长与原厂一致，走正常升级流程最稳）。它由 fenestra-z8 的
     from-stock 构建器产出，需要另行构建或获取，本 Release 不提供。
   - 其次：官方 `Z_8_0311.bin`（文件名保持 `Z_8_0311.bin` 不用改）按
     同样的拷卡流程刷回，相机降级回原厂 C 3.11。
3. 这两条回退路径本项目都没有在真机上测试过。`plan-device-stages.md`
   同时提醒：相机起不来时可能无法进入正常升级流程，那时只能联系
   Nikon 售后。回退操作同样要满电并先备份。
4. 联系 Nikon 售后前，如实说明刷过第三方固件的情况，避免误判。
5. 已知限制（来自真机验证记录）：A/B 银行切换可能丢失被摄体侦测的
   勾选状态；"重设全部设置"未测试；Live 视频录制期间自定义快门音
   不发声。颗粒（grain）功能不在验证范围内，需要的 `ZF_GRAIN.BIN`
   须自行从 Zf 固件提取。

## 七、命令参考

```text
python scripts/release_firmware.py build [--input-dir DIR] [--patch PATH]
    [--stock PATH] [--output-dir DIR] [--manifest PATH] [--force]

python scripts/release_firmware.py verify [--input-dir DIR] [--patch PATH]
    [--stock PATH] [--package PATH] [--output-dir DIR] [--manifest PATH]
```

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--input-dir` | `<套件根>/inputs` | 输入文件搜索目录 |
| `--patch` | 搜索 `inputs/` 与套件根 | 预编译补丁路径（套件已附带） |
| `--stock` | 搜索 `inputs/` 与套件根 | 原厂 `Z_8_0311.bin` 路径 |
| `--output-dir` | `<套件根>/out`（build） | 输出目录 |
| `--package` | `<out>/Z_8_AIO_0406p1.bin` | verify 的被验证包路径 |
| `--manifest` | `<套件根>/release-manifest.json` | 版本 manifest |
| `--force` | 关 | `out` 里已有不匹配文件时强制重建 |

退出码：`0` 全部通过；`1` 校验或写盘失败（看 `verification.json`）；
`2` 用法、manifest 或环境错误（含报告无法写出的情形）。
