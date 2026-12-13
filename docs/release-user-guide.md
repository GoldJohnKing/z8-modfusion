# 普通用户使用说明：生成并刷写 Z8 ModFusion 固件

本文面向不打算配置开发环境的 Nikon Z8 用户。普通用户使用 Windows 图形界面程序，配合自行取得的官方固件包，在本地生成并校验升级包 `Z_8_AIO_0500p1.bin`。

当前固件版本为 5.00，相机内显示为 05.00.p1。固件内容已通过真机验证，人物、动物、鸟类、车辆和飞机五类主体识别模型也已通过真机验证。模型来源和整合说明见 [主体识别模型分析](analysis/pcnnp-r17.md)。

这是第三方修改固件，不是 Nikon 官方产品。刷写前请阅读第七节的风险和回退说明。

## 一、准备文件

从 GitHub Releases 页面下载以下文件：

| 文件 | 说明 | 是否必需 |
|---|---|---|
| `z8-modfusion-gui-v1.0.0-win64.exe` | Windows 图形界面程序，内嵌预编译补丁和 FENESTRA 存储卡文件 | 必需 |
| `SHA256SUMS.txt` | 发布文件的 SHA-256 清单 | 必需，用于核对下载文件 |

你还需要自行准备一个文件：

| 文件 | 说明 |
|---|---|
| `Z_8_0311.bin` | Nikon 官方 Z8 固件 C 3.11 升级包，本项目不分发 |

图形界面程序不需要安装 Python 或其他开发环境，不需要管理员权限，生成过程也不联网。程序已在 Windows 11 上实测。请准备约 500 MB 可用磁盘空间，并把 exe 放在一个可以写入的文件夹里。

官方固件必须恰好是 C 3.11。Nikon 官方下载中心在 2026 年 12 月主推 C 3.12，C 3.11 官方页面已经下线。请通过可信渠道取得 C 3.11 原包，不要使用其他版本。

当前版本的 Build ID 为 `0xD5E590E5`。关键文件的 SHA-256 如下：

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `Z_8_0311.bin` | 99,051,117 字节 | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` |
| GUI 内嵌的 `Z_8_AIO_0500p1.patch` | 7,499,993 字节 | `703ae5c2311ac3c33a3dfdbacf991573554c540ad0d1823a25e4d0264c717627` |
| 生成的 `Z_8_AIO_0500p1.bin` | 99,099,685 字节 | `12290f9faf699984e282fa3903cdcd58bc9bb435b1fbb3ff04c9882f8d2e5079` |

官方 `Z_8_0311.bin` 既提供升级包结构，也提供应用补丁所需的原厂 MAIN。文件被修改或版本不正确时，程序会拒绝生成。

## 二、核对下载文件

第一步，打开 `SHA256SUMS.txt`，找到 `z8-modfusion-gui-v1.0.0-win64.exe` 对应的 SHA-256。

第二步，计算下载文件的 SHA-256，并与清单比较。Windows 用户可以在文件所在文件夹打开 PowerShell，然后执行：

```powershell
Get-FileHash .\z8-modfusion-gui-v1.0.0-win64.exe -Algorithm SHA256
Get-FileHash .\Z_8_0311.bin -Algorithm SHA256
```

第一行结果必须与 `SHA256SUMS.txt` 中的 exe 哈希一致，第二行结果必须与第一节的官方固件哈希一致。任何一项不一致时，不要使用该文件。

这个步骤核对下载来源。图形界面程序之后还会再次校验官方固件、内嵌补丁和生成结果，但这些内部检查不能代替发布文件本身的完整性核对。

## 三、生成并校验固件

1. 双击运行 `z8-modfusion-gui-v1.0.0-win64.exe`。如果 Windows 提示“Windows 已保护你的电脑”，点击“更多信息”，再点击“仍要运行”。程序没有数字签名，因此会出现这个提示。
2. 点击“选择原厂固件…”，选择你自己的 `Z_8_0311.bin`。也可以把文件拖进窗口。
3. 等待状态行显示“SHA-256 与期望值一致”。如果文件版本或哈希不正确，程序会拒绝该文件。
4. 点击“生成并校验”。如果 exe 旁边的 `out` 文件夹已经存在，程序会询问是否删除整个文件夹。确认其中没有需要保留的文件后，再点击“是”。
5. 等待程序显示生成完成。不要在生成期间关闭程序或移除磁盘。

成功时，exe 旁边的 `out` 文件夹包含以下内容：

```text
out/
├── Z_8_AIO_0500p1.bin
├── verification.json
└── FENESTRA/
    ├── STARTUP-Z8.0
    ├── filmsim.wlm
    ├── livephoto.wlm
    ├── lut.wlm
    ├── portrait.wlm
    └── slotcard.wlm
```

`verification.json` 的 `result` 字段必须为 `PASS`。图形界面程序已经完成输入校验、补丁校验、升级包生成和结果读回校验，不需要再执行命令行验证。

如果生成失败，请保留 `verification.json` 和界面显示的错误信息，排查时把这些信息提供给维护者。不要使用未显示生成完成的升级包。

## 四、复制文件到存储卡

1. 备份存储卡上的重要内容，并准备一张相机可以正常读写的存储卡。
2. 把 `out` 文件夹里的 `Z_8_AIO_0500p1.bin` 和 `FENESTRA` 文件夹复制到存储卡根目录。
3. 确认卡上只保留这一个 `.bin` 文件，即 `Z_8_AIO_0500p1.bin`。先把其他升级包移走或删除，避免相机识别到错误的文件。
4. 保留完整的 `FENESTRA` 文件夹。缺少这些文件时，相关扩展功能无法正常工作。

存储卡根目录应包含：

```text
<卡根>/
├── Z_8_AIO_0500p1.bin
└── FENESTRA/
    ├── STARTUP-Z8.0
    ├── filmsim.wlm
    ├── livephoto.wlm
    ├── lut.wlm
    ├── portrait.wlm
    └── slotcard.wlm
```

`ZF_GRAIN.BIN` 不在发布范围内。颗粒功能需要用户自行从 Zf 固件提取这个文件。

## 五、在相机上升级

1. 确认相机是 Nikon Z8，并且电池已经充满。
2. 把存储卡插入相机并开机。
3. 进入“设定菜单 → 固件版本 → 升级”，按屏幕提示确认。
4. 升级期间不要断电，不要打开存储卡仓门。屏幕可能黑屏一段时间。
5. 相机重启后，再次进入“设定菜单 → 固件版本”，确认显示 05.00.p1。

固件版本号仅作为版本标识，无实际意义，不影响功能和刷机流程。Nikon Z8 允许任意升级和回退，不受版本号影响。

本升级包比原厂 C 3.11 包长 48,568 字节。真机验证已经确认这个升级包可以按常规流程刷入，但 Nikon 官方文档没有确认这种变长包格式。

## 六、已知限制

- 颗粒功能不在验证范围内，所需的 `ZF_GRAIN.BIN` 不由本项目提供。
- A/B 设置银行切换后，单点主体侦测的勾选状态可能丢失。
- “重设全部设置”对单点主体侦测选项的影响尚未测试。
- Live Photo 录制期间不播放自定义 WAV 快门音。关闭 Live Photo 后，自定义快门音恢复。
- 鸟类和车辆模型采用阈值校准版本。上游离线测量中的检出与误报取舍见 [主体识别模型分析](analysis/pcnnp-r17.md)，这些数字不是 ModFusion 的真机测量结果。
- LUT 浏览器页可能出现黑色露边，返回分类页时个别行也可能短暂被黑框遮住。这个问题来自上游 fenestra-z8，详见 [LUT 浏览器页的黑色露边分析](analysis/lut-page-frame.md)。
- 胶片颗粒与高光柔焦 HDF 对 HIF 照片（包括 SDR HEIF 与原厂 HLG）不生效。这些效果仅在实时取景中显示，保存的 `.HIF` 文件不含颗粒或 HDF。这个限制来自上游 fenestra-z8，详见 [HIF 胶片颗粒、HDF 与自动回看分析](analysis/hif-filmsim-and-auto-review.md)。
- 拍摄完成后立即触发的自动回看不会显示胶片模拟、HDF 或 3D LUT 预览效果，需要手动按下 Playback 按钮进入回看界面才能看到已写入 JPEG 文件的效果。这个限制来自上游 fenestra-z8，详见 [HIF 胶片颗粒、HDF 与自动回看分析](analysis/hif-filmsim-and-auto-review.md)。

## 七、风险与回退

刷写第三方固件可能造成相机故障、数据丢失或无法开机。本项目不提供保修、官方支持或安全承诺，使用者自行承担刷写后果。

如果升级中出错或升级后相机异常，请停止操作，不要反复尝试不明的升级步骤。准备回退文件时，可以使用以下两种方法：

1. 优先使用原厂长度的 fenestra 包 `Z_8_0406.bin`。这个包长度与原厂一致，需要另行构建或获取，本 Release 不提供。版本号不影响升级和回退，见第五节的说明。
2. 其次使用官方 `Z_8_0311.bin`，按同样的拷卡和升级流程刷回原厂 C 3.11。

这两条回退路径都没有在本项目的真机验证中测试。相机无法启动时，正常升级流程可能不可用，此时需要联系 Nikon 售后。联系售后前，请如实说明刷写过第三方固件。

## 八、高级用户：命令行备用方式

命令行方式保留给高级用户和开发者。普通用户不需要阅读或使用本节。

### 文件与环境

从 Releases 页面下载以下文件：

| 文件 | 用途 |
|---|---|
| `z8-modfusion-kit-v1.0.0.zip` | 命令行生成与验证脚本、预编译补丁、manifest 和封包代码 |
| `fenestra-card-files.zip` | FENESTRA 功能需要的六个存储卡文件 |
| `SHA256SUMS.txt` | 发布文件的 SHA-256 清单 |

命令行工具支持 Windows、Linux 和 macOS，要求 Python 3.12 或更高，只使用 Python 标准库。Windows 和 Linux 已实测，macOS 未测试。工具不需要网络或管理员权限。

解压套件后，把官方 `Z_8_0311.bin` 放进套件的 `inputs` 目录。目录结构如下：

```text
z8-modfusion-kit-v1.0.0/
├── scripts/
│   └── release_firmware.py
├── src/z8aio/…
├── refs/z8-card-wav/…
├── release-manifest.json
└── inputs/
    ├── Z_8_AIO_0500p1.patch
    └── Z_8_0311.bin
```

也可以把官方固件放在套件根目录，或者用 `--stock` 指定完整路径。不要混用不同版本的补丁、脚本和 manifest。

### 生成与验证

在套件根目录执行生成命令：

```text
python scripts/release_firmware.py build
```

脚本会校验官方固件、提取原厂 MAIN、应用预编译补丁、重封升级包并读回验证。成功后，升级包和 `verification.json` 位于 `out` 目录。

如果需要独立再验证一次，执行：

```text
python scripts/release_firmware.py verify
```

只有报告中的 `result` 为 `PASS`，升级包才是当前版本的有效产物。命令行套件不自动生成 FENESTRA 卡文件，请从 `fenestra-card-files.zip` 解压，并把 `FENESTRA` 文件夹复制到存储卡根目录。

建议独立核对生成文件的 SHA-256：

```sh
sha256sum out/Z_8_AIO_0500p1.bin
```

结果必须为 `12290f9faf699984e282fa3903cdcd58bc9bb435b1fbb3ff04c9882f8d2e5079`。

### 命令参数

```text
python scripts/release_firmware.py build [--input-dir DIR] [--patch PATH]
    [--stock PATH] [--output-dir DIR] [--manifest PATH] [--force]

python scripts/release_firmware.py verify [--input-dir DIR] [--patch PATH]
    [--stock PATH] [--package PATH] [--output-dir DIR] [--manifest PATH]
```

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--input-dir` | `<套件根>/inputs` | 输入文件搜索目录 |
| `--patch` | 搜索 `inputs/` 和套件根目录 | 预编译补丁路径 |
| `--stock` | 搜索 `inputs/` 和套件根目录 | 官方 `Z_8_0311.bin` 路径 |
| `--output-dir` | `<套件根>/out` | 输出目录 |
| `--package` | `<out>/Z_8_AIO_0500p1.bin` | verify 检查的升级包 |
| `--manifest` | `<套件根>/release-manifest.json` | 版本 manifest |
| `--force` | 关闭 | 强制替换不匹配的旧输出 |

退出码 `0` 表示全部通过，`1` 表示校验或写盘失败，`2` 表示用法、manifest 或环境错误。失败时请查看 `verification.json`，不要混用不同版本的文件。
