# Z8 ModFusion

Nikon Z8 第三方固件整合项目：把多个已公开的 Z8 固件修改整合成一个升级包，
并提供一套不依赖开发环境的用户侧生成与验证工具。发布形态是独立的预编译
补丁：用户自备官方 C 3.11 固件，在本地打补丁生成升级包，项目不分发任何
携带原厂固件内容的二进制。

本项目与 Nikon 没有任何关联，也未获得 Nikon 的认可或支持。这不是官方固件。

## 项目简介

Z8 ModFusion 是一个面向 Nikon Z8 的第三方固件整合项目，以官方固件 C 3.11 为基础，汇集多个公开的 Z8 功能扩展和优化补丁，将分散于不同社区项目中的功能整合到同一份固件中。

本项目目前整合的功能主要包括：

- **FENESTRA 扩展**：胶片颗粒模拟、高光柔焦 HDF、实况照片（Live Photo）、实时 3D LUT 调色、C64 Picture Control 滤镜槽、竖屏录像等。
- **视频录制扩展**：N-RAW 3:2 / Open Gate、ProRes 画质选项、H.265 码率控制、变形宽银幕反挤压显示等。
- **Log 色彩扩展**：N-Log、S-Log3、Log3G10 等 Log 曲线及色域选择。
- **静态照片扩展**：SDR HEIF、4:3 / 2.39:1 / 65:24 照片画幅、机内 Pixel Shift 像素位移合成。
- **RAW 预拍**：C15 / C30 RAW 预拍。
- **对焦与主体识别扩展**：单点 AF 主体侦测，以及人物、动物、鸟类、车辆、飞机五类 EXPEED 7 主体检测器的优化权重。
- **自定义快门音**：从存储卡加载用户自己的 WAV 文件作为快门声音。

除上述上游功能外，ModFusion 还针对不同功能的整合与共存实现了必要的行为适配，并提供配套的 GUI 固件生成与验证工具。

完整功能清单、具体功能说明及项目来源请参阅：

**[Z8 ModFusion 功能清单](docs/feature-catalog.md)**

本项目将持续关注各上游项目的更新，评估后续公开补丁的适配可能性，并在条件允许时将新的功能扩展整合到 ModFusion 中。

## 整合方式

把各层编译结果按对账规则写入同一份 MAIN 镜像，重封为 Z8 升级包。
所有层、子模块与输入都按哈希钉版，整合结果冻结。构成与复现细节见
[BASELINE.md](BASELINE.md) 与 [docs/analysis/freeze-r17.md](docs/analysis/freeze-r17.md)。

发布时的固件内容以「预编译补丁」形式分发：补丁只包含修改指令（新字节，
以及「从用户原厂文件指定位置复制 N 字节」的复制指令），对用户提供的
C 3.11 不携带 ≥16 字节的原厂子串（生成侧构造保证加独立泄漏测量双
重验证）；用户端脚本从自备的官方 `Z_8_0311.bin` 提取原厂 MAIN、应用
补丁、重封为升级包。补丁应用结果与最终产物都按冻结哈希逐字节校验。

已知边界：颗粒（grain）功能不在验证范围内，所需的 `ZF_GRAIN.BIN` 不由
本项目提供。主体识别模型为等长权重替换，检测效果未上机验证。鸟与车辆
为阈值校准（CAL）版本，取舍不同（上游自述）：鸟版对原厂眼检出与无鸟
帧干净度大升、鸟体检出略降；车辆版对原厂检出大升、干净帧略降，相对
未校准版小车辆约少 2 个百分点。

## 当前版本信息

| 项 | 值 |
|---|---|
| 固件版本身份 | 04.06.p1 |
| 原厂基准 | Nikon Z8 固件 C 3.11（`Z_8_0311.bin`，用户自备） |
| Build ID | `0x7F71DFF6` |
| 适用设备 | Nikon Z8 |
| 预编译补丁 | `Z_8_AIO_0406p1.patch`，7,499,991 字节，SHA-256 `46bf5add…`（随套件分发，不携带原厂内容：对 C 3.11 的 ≥16 字节原厂子串为零，构造与独立测量双保险） |
| 补丁应用结果 | 81,856,277 字节，SHA-256 `1c0e9760…`（冻结值，哈希钉死） |
| 升级包 | `Z_8_AIO_0406p1.bin`，99,099,685 字节，SHA-256 `2d923ca9…`（用户本地生成，哈希钉死） |
| 验证状态 | 04.06.p1 已通过 z8-qemu 引导冒烟与链上执行探针（2026-12-11，208 项检查全过）；真机验证未执行，主体检测效果未上机；04.06.p0 为已真机验证版本（回退锚点，见 BASELINE.md） |

完整冻结数据（哈希、子模块钉版、原厂输入）以 [BASELINE.md](BASELINE.md)
和根目录 `release-manifest.json` 为权威来源，本表只做摘要。04.06.p0 的
真机验证结论见 [docs/manual-verification.md](docs/manual-verification.md)；
模型层的定位与证据见 [docs/analysis/pcnnp-r17.md](docs/analysis/pcnnp-r17.md)。

## 普通用户从这里开始

不需要克隆本仓库，不需要安装任何开发工具。

1. 打开本仓库的 GitHub **Releases** 页面，下载固件生成套件
   （内含预编译补丁与全部脚本）。
2. 自行取得官方 `Z_8_0311.bin`（必须恰好 C 3.11；官方下载中心当前
   主推 C 3.12，C 3.11 页面已下线，需经可信渠道取得并核对哈希）。
3. 按 [docs/release-user-guide.md](docs/release-user-guide.md) 操作：
   把原厂包放入套件 `inputs/` 目录，运行一条命令生成升级包，再运行
   一条命令验证。
4. 生成工具会对原厂包做哈希与结构校验，对补丁做哈希与记录校验，
   对补丁结果与最终产物做冻结哈希比对和结构读回校验，全部通过才会
   输出结果。

生成工具只需要 Python 标准库，不联网，不需要管理员权限。

## 用户流程与开发流程

**普通用户流程**（详见[用户使用说明](docs/release-user-guide.md)）：

```text
下载套件（含预编译补丁）→ 自备官方 Z_8_0311.bin → python scripts/release_firmware.py build
→ python scripts/release_firmware.py verify → 按说明拷卡刷写
```

**开发者流程**（需要完整环境，普通用户不需要）：

```text
克隆仓库并初始化八个钉版子模块 → uv sync → 自备原厂固件与 NFP Release 资产
→ 完整流水线合成（z8aio.compose.compose）→ 自动化测试与审计 → z8-qemu 冒烟
→ 生成预编译补丁（scripts/build_release_patch.py）→ 组装发布套件
```

开发者流程需要 LLVM 工具链、QEMU、四机型原厂固件等输入，见
[BASELINE.md](BASELINE.md) 与仓库内各分析文档。两条流程不要混用：
用户侧工具只做补丁应用与封包校验，不做任何补丁编译。

## 风险与免责声明

- 这是第三方修改固件。刷写第三方固件有风险，可能造成相机故障、数据
  丢失或无法开机。由此产生的后果由使用者自行承担。
- 本项目只针对 Nikon Z8 与官方 C 3.11 基线整合并验证。不要把其他机型
  或其他版本的输入文件用于本项目的工具（工具会拒绝，但请从源头避免）。
- 本升级包比原厂包长 48,568 字节（变长容器）。04.06.p0 的真机验证已确认
  变长包可按常规升级流程刷入；04.06.p1 尚未上机验证。Nikon 官方文档没有
  对变长包格式作出任何确认。
- 刷写前请备份存储卡内容，确保电池满电，并准备回退预案（同版本、
  原厂长度的回退包或官方 `Z_8_0311.bin` 降级）。两条回退路径本项目
  均未在真机测试，详见[用户使用说明](docs/release-user-guide.md)第六节。
- 仿真验证不等于官方保证。本项目的真机验证只代表本项目完成的测试，
  不构成对任何设备状态的承诺。
- 本项目不提供保修、官方支持或任何形式的安全承诺。使用即表示你已
  理解并接受上述风险。

## 许可证

本项目自有代码（`src/z8aio`、`scripts/`、`tests/` 等）采用
**AGPL-3.0** 许可证（见 [LICENSE](LICENSE)）。子模块各自保留原许可：
fenestra-z8（CC BY-NC-SA 4.0）、z8-card-wav（GPL-3.0-only）、
spaf（GPL-3.0）、NikonFirmwarePatch（GPL-3.0-only）、nikon-fw-key-tool
（GPL-3.0）、z8-qemu（GPL-2.0-or-later）、expeed7-models（权重无许可
授予、派生自厂方固件数据；权重字节随 p1 预编译补丁携带，对外发布
延后中，分发须满足 [docs/release-assets.md](docs/release-assets.md) 的
前置项）。本项目不分发 Nikon 原厂固件或携带原厂固件内容的二进制。

## 文档导航

| 文档 | 内容 |
|---|---|
| [BASELINE.md](BASELINE.md) | 整合基线、子模块钉版与冻结产物权威记录 |
| [docs/release-user-guide.md](docs/release-user-guide.md) | 普通用户使用说明（下载、生成、验证、刷写） |
| [docs/release-assets.md](docs/release-assets.md) | Release 资产清单、许可与分发注意事项 |
| [docs/manual-verification.md](docs/manual-verification.md) | 人工核验清单与验证结论 |
| [docs/plan-device-stages.md](docs/plan-device-stages.md) | 真机分阶段刷写方案与执行结果 |
| [docs/analysis/freeze-r17.md](docs/analysis/freeze-r17.md) | r17 合成产物冻结记录 |
| [docs/analysis/pcnnp-r17.md](docs/analysis/pcnnp-r17.md) | 主体识别模型层定位、证据与 p1 冻结记录 |
| [docs/analysis/lut-page-frame.md](docs/analysis/lut-page-frame.md) | LUT 浏览器页黑色露边的实测几何、成因与归属 |
| [docs/review/2026-12-10-third-party-adjudication.md](docs/review/2026-12-10-third-party-adjudication.md) | 第三方独立技术裁决与最终验收报告 |

## English summary

Z8 ModFusion integrates several public Nikon Z8 firmware modifications
(FENESTRA, single-point subject detection, card WAV shutter sound, N-RAW
and Live-recording fixes, plus five optimized subject-detection model
weights from expeed7-models) on top of stock firmware C 3.11 into one
frozen upgrade package, version 04.06.p1. Releases distribute a
precompiled patch instead of firmware binaries: users provide their own
official C 3.11 package, and a zero-dependency Python tool extracts the
stock main, applies the patch (copy/data records carrying no stock
content), repacks, and verifies every step against frozen SHA-256
references. Version 04.06.p1 passed the formal z8-qemu boot-smoke and
execution-probe gates on 2026-12-11; real-device verification is pending
and the swapped detection models remain unverified on a camera; version
04.06.p0 is the real-device-verified rollback anchor. This is an
unofficial, unaffiliated third-party
project; see the risk section. README.md is Chinese-first; the user
guide is [docs/release-user-guide.md](docs/release-user-guide.md).
