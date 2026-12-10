# 普通用户使用说明：生成并验证 Z8 ModFusion 固件

本文面向不打算配置开发环境的 Nikon Z8 用户。按本文操作，你只需要下载
发布文件、准备一个原厂固件包，就能在自己电脑上生成并校验升级包
`Z_8_AIO_0406p0.bin`。

如果你只想直接下载现成的升级包，可以下载 Release 页面同时提供的
`Z_8_AIO_0406p0.bin`，然后从本文第六节开始读。自己生成的好处是：
输入和产物都经过哈希与结构校验，逐字节复现开发者冻结的版本。

阅读本文前，请先了解风险：这是第三方修改固件，不是 Nikon 官方产品。
刷写有风险，可能影响相机正常工作。详见第五节和
[仓库首页](https://github.com/GoldJohnKing/z8-modfusion)的免责声明。

## 一、发布文件说明

从 GitHub Release 页面（Releases）下载以下文件：

| 文件 | 说明 | 是否必需 |
|---|---|---|
| `z8-modfusion-kit-v04.06.p0.zip` | 固件生成套件：生成与验证脚本、manifest、封包代码（默认不含固件二进制） | 是 |
| `main.main` | 预编译合成 MAIN（81,856,277 字节），固件的主体内容 | 是（自行生成时，单独下载） |
| `Z_8_AIO_0406p0.bin` | 已生成的完整升级包（99,099,685 字节），可直接使用 | 可选 |
| `fenestra-card-files.zip` | FENESTRA 功能需要的 6 个存储卡文件 | 刷机后要用 FENESTRA 功能时需要 |
| `SHA256SUMS.txt` | 上述文件的 SHA-256 清单 | 建议下载 |

另外你需要自行准备一个文件：

| 文件 | 说明 | 获取途径 |
|---|---|---|
| `Z_8_0311.bin` | Nikon 官方 Z8 固件 C 3.11 升级包（99,051,117 字节） | Nikon 官方下载中心自行下载。本项目不分发这个文件 |

`Z_8_0311.bin` 的作用：封包骨架。脚本从它恢复 XOR 密钥表，复制头部
骨架和四个不修改的模块，并校验它确实是官方原版。所以这个文件必须
从 Nikon 官方渠道取得，哈希必须与下表一致。

所有关键文件的哈希（也可在套件内的 [release-manifest.json](../release-manifest.json)
与 `SHA256SUMS.txt` 中查到）：

| 文件 | 大小（字节） | SHA-256 |
|---|---:|---|
| `main.main` | 81,856,277 | `727d82e880c97f449208f1409858944620bbd3f5db9ac520c9807afe6d4f463b` |
| `Z_8_0311.bin` | 99,051,117 | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` |
| `Z_8_AIO_0406p0.bin` | 99,099,685 | `c38e412710b43bf71504a84a15c18a8c0b19f99b500ad5c16f8f1296e0d9bca2` |

## 二、环境准备

| 项目 | 要求 |
|---|---|
| 操作系统 | Windows 10/11（已在 Windows 11 实测）；Linux（已在 WSL2 Ubuntu 实测）；macOS 未测试（代码纯标准库、无平台专用调用，理论可运行，发布前未验证） |
| Python | 3.12 或更高。实测：3.12（Linux，含完整测试套件）、3.13.9（Windows 11）、3.14（Linux，命令实测） |
| 第三方库 | 不需要。脚本只用 Python 标准库 |
| 网络 | 不需要。脚本不联网下载任何东西 |
| 管理员权限 | 不需要 |
| 磁盘空间 | 约 500 MB（输入与输出文件合计约 380 MB，另留余量） |

Windows 用户安装 Python：从 python.org 下载安装包，安装时勾选
"Add python.exe to PATH"。之后在 PowerShell 里用 `python` 命令。
Linux / macOS 一般用 `python3` 命令。

## 三、下载与文件准备

第一步，下载第一节列出的 Release 文件，放到一个工作文件夹（本文以
`z8-work` 为例）。

第二步，从 Nikon 官方下载中心取得 `Z_8_0311.bin`，放到同一个文件夹。
注意：必须是恰好 C 3.11 版本，工具按 SHA-256 校验，拿到 C 3.12 等其他
版本会被拒绝。截至 2026-12，Nikon 下载中心主推 C 3.12，C 3.11 的官方
页面疑似已下线（NikonFirmwarePatch issue #11 记录 2026-10-29 起各语言
版本 404）；请以 Release 页面说明的获取途径为准，这一项正在发布前
核实（见 `docs/release-assets.md` 人工确认 5）。

第三步，校验每个文件的 SHA-256，与第一节表格逐项比对。

Windows（PowerShell，在 `z8-work` 目录执行）：

```powershell
Get-FileHash .\main.main -Algorithm SHA256
Get-FileHash .\Z_8_0311.bin -Algorithm SHA256
Get-FileHash .\Z_8_AIO_0406p0.bin -Algorithm SHA256
```

Linux / macOS：

```sh
sha256sum main.main Z_8_0311.bin Z_8_AIO_0406p0.bin
```

任何一个哈希不符都不要继续：删除该文件重新下载。输入文件的哈希
错了，生成步骤也会拒绝并报错，这里先自查可以省时间。

第四步，解压 `z8-modfusion-kit-v04.06.p0.zip`，把 `main.main` 和
`Z_8_0311.bin` 放进解压后文件夹的 `inputs` 目录（若发布说明注明套件
已附带 `main.main`，则只需放入 `Z_8_0311.bin`）。目录结构如下
（文件名保持原样，不要改名）：

```text
z8-modfusion-kit-v04.06.p0/
├── scripts/
│   └── release_firmware.py
├── src/z8aio/…
├── refs/z8-card-wav/…
├── release-manifest.json
└── inputs/
    ├── main.main
    └── Z_8_0311.bin
```

也可以把两个输入文件放在套件根目录，脚本同样能找到。用命令行参数
`--main`、`--stock` 可以指向任意位置。

## 四、固件生成

在套件根目录（`scripts` 的上一级）打开终端：

- Windows：资源管理器进入该目录，地址栏输入 `powershell` 回车。
- Linux / macOS：`cd` 进入该目录。

执行生成命令：

```text
python scripts/release_firmware.py build
```

脚本会依次做五件事：加载 manifest、校验 `main.main`（大小、SHA-256、
六处版本身份）、校验 `Z_8_0311.bin`（大小、SHA-256、官方身份、包
结构）、封包（复用与开发者构建完全相同的封包代码）、读回验证。
全部通过后，产物写入 `out` 目录。典型输出（实际输出打印完整绝对路径，此处以套件内相对路径示意，
路径随你的环境变化）：

```text
z8aio-release 1.0.0 — firmware 04.06.p0 (0xBD0FEC37)
[1/5] load manifest: release-manifest.json
[2/5] verify main: inputs/main.main
[3/5] verify stock package: inputs/Z_8_0311.bin
[4/5] repack upgrade package from pre-compiled main
[5/5] readback verification: PASS
wrote out/Z_8_AIO_0406p0.bin
wrote out/verification.json — result: PASS
```

成功时 `out` 目录里会有两个文件：

```text
out/
├── Z_8_AIO_0406p0.bin      ← 生成的升级包
└── verification.json       ← 验证报告
```

常见失败与处理：

| 现象 | 原因 | 处理 |
|---|---|---|
| `input.main.exists` FAIL | 没找到 `main.main` | 检查文件是否在 `inputs` 或套件根目录，或用 `--main` 指定完整路径 |
| `input.main.sha256` FAIL | `main.main` 损坏或版本不对 | 重新下载，按第三节校验哈希 |
| `input.stock.sha256` 或 `input.stock.official` FAIL | `Z_8_0311.bin` 不是官方原版 | 从 Nikon 官方渠道重新下载 |
| `main.identity.*` FAIL | MAIN 与 manifest 版本身份不符 | 确认下载的是同一 Release 的套件与 `main.main`，不要混用不同版本 |
| `output.exists` FAIL | `out` 里已有不匹配的旧产物 | 按提示删除旧文件，或加 `--force` 重建 |

失败时脚本返回非零退出码，不会留下看似有效的升级包文件。把
`out/verification.json` 发给维护者，可以加速排查。

## 五、固件验证

生成后可以再独立执行一次验证命令（输入和产物全部重新检查一遍）：

```text
python scripts/release_firmware.py verify
```

典型输出：

```text
z8aio-release 1.0.0 — firmware 04.06.p0 (0xBD0FEC37)
[1/4] load manifest: release-manifest.json
[2/4] verify main: inputs/main.main
[3/4] verify stock package: inputs/Z_8_0311.bin
[4/4] verify package: out/Z_8_AIO_0406p0.bin
wrote out/verification.json — result: PASS
```

报告 `out/verification.json` 里每项检查有三种状态：`PASS`（通过）、
`FAIL`（不通过）、`NOT_RUN`（本次未执行）。各项含义：

| 检查项 | 含义 |
|---|---|
| `input.main.*` | `main.main` 存在、大小、SHA-256 与 manifest 一致 |
| `main.identity.pub_ver` / `runtime_id` / `trailer_id` / `tail_banner` | MAIN 内四处版本标记：公共版本指令编码 `04.06`，运行时身份、尾部身份与尾部横幅写 `04.06.p0` |
| `main.identity.crc16_hood` | 重封器管辖的 CRC16 邻域守恒（未被其他改动污染） |
| `main.identity.build_id` | Build ID 字段、公式重算值、manifest 三者一致（`0xBD0FEC37`） |
| `input.stock.*` | `Z_8_0311.bin` 存在、大小、SHA-256、官方身份、包结构全部通过 |
| `output.size` / `output.sha256` | 产物大小 99,099,685 字节、SHA-256 与冻结参考一致 |
| `container.readback` | 升级包独立解包解析：SHA-1、包 CRC16、模块目录、逐模块 CRC16、模块名、四个未修改模块与原厂逐字节一致 |
| `container.eg_matches_main` | 从包里读回的 EG 模块与 `main.main` + CRC16 尾巴逐字节一致 |
| `independent.alternate_decoder` | `NOT_RUN` 是正常的：这是开发者发布前的额外校验（需要四机型原厂固件和 numpy），用户侧不执行 |

只有报告 `result` 为 `PASS`（所有必需项通过，`NOT_RUN` 不影响），
`out/Z_8_AIO_0406p0.bin` 才是当前版本的有效升级包。

对直接下载的 `Z_8_AIO_0406p0.bin` 也可以用同一命令验证：把它当作
`--package` 参数传入即可（仍需 `main.main` 与 `Z_8_0311.bin` 在场）。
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
   详见下文"如果出问题"。
5. 准备一张相机能正常读写的存储卡（按原厂升级要求准备）。

拷贝文件到存储卡：

1. 把 `out/Z_8_AIO_0406p0.bin` 复制到卡根目录，改名为
   `Z_8_0406.bin`。相机升级程序按文件名识别固件，非常规文件名可能
   被忽略，所以必须改名。
2. 要使用 FENESTRA 功能的，把 `fenestra-card-files.zip` 解压出的
   `FENESTRA` 文件夹整体复制到卡根目录（六个文件，哈希见下表）。

```text
<卡根>/
├── Z_8_0406.bin          ← 刷机用（刷完可删）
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
4. 完成后相机重启。进入设定菜单 → 固件版本，确认显示 **04.06.p0**。

关于升级包长度：本升级包比原厂 C 3.11 包长 48,568 字节（变长容器，
FENESTRA 与自定义快门音的功能代码需要更多空间）。本项目的真机验证
已确认这个版本可以按常规升级流程刷入。Nikon 官方文档没有对变长包
格式作出任何确认，这一点请你知悉。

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
python scripts/release_firmware.py build [--input-dir DIR] [--main PATH]
    [--stock PATH] [--output-dir DIR] [--manifest PATH] [--force]

python scripts/release_firmware.py verify [--input-dir DIR] [--main PATH]
    [--stock PATH] [--package PATH] [--output-dir DIR] [--manifest PATH]
```

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--input-dir` | `<套件根>/inputs` | 输入文件搜索目录 |
| `--main` | 搜索 `inputs/` 与套件根 | 预编译 MAIN 路径 |
| `--stock` | 搜索 `inputs/` 与套件根 | 原厂 `Z_8_0311.bin` 路径 |
| `--output-dir` | `<套件根>/out`（build） | 输出目录 |
| `--package` | `<out>/Z_8_AIO_0406p0.bin` | verify 的被验证包路径 |
| `--manifest` | `<套件根>/release-manifest.json` | 版本 manifest |
| `--force` | 关 | `out` 里已有不匹配文件时强制重建 |

退出码：`0` 全部通过；`1` 校验失败（看 `verification.json`）；
`2` 用法或 manifest 错误。