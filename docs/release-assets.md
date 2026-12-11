# Release 资产清单（v04.06.p0，补丁式发布）

本文是 GitHub Release 的资产准备清单：每个文件的用途、来源、大小、
SHA-256 与分发许可状态。发布执行时按「组装步骤」操作，产物哈希以组装
输出为准。本文不创建 Release，只做发布准备。

发布版本一致性约束：Release 标签（建议 `v04.06.p0`）、发布说明、
`release-manifest.json`、脚本内版本信息与产物文件名必须同源于冻结值
（版本 `04.06.p0`，Build ID `0xBD0FEC37`，见 [BASELINE.md](../BASELINE.md)）。

**发布形态（2026-12-11 维护者决定）：只分发预编译补丁，不分发任何
携带原厂固件内容的二进制。** 补丁的 copy/data 记录设计使原厂内容
不出现在补丁中（≥16 字节的原厂子串一律编码为「从用户原厂文件复制」
的指令）。用户自备官方 C 3.11 原厂包，在本地应用补丁生成升级包。

## 一、推荐资产

| 资产名称 | 格式 | 大小 | SHA-256 | 用途 | 是否公开分发 |
|---|---|---:|---|---|---|
| `z8-modfusion-kit-v04.06.p0.zip` | zip | 组装时生成 | 组装时生成 | 固件生成套件：脚本 + 预编译补丁 + vendor 封包代码 + manifest | 是（补丁不含原厂内容） |
| `Z_8_AIO_0406p0.patch` | bin | 2,002,482 B | `577a41335463b87c4641315e0734de8f1e6520bfff46c773254280b9faaac8c6` | 预编译补丁（套件内已附带；单独资产供重新下载） | 是 |
| `fenestra-card-files.zip` | zip | 组装时生成 | 组装时生成 | FENESTRA 存储卡六文件 + 许可文本 | 是（CC BY-NC-SA 4.0 条件下） |
| `SHA256SUMS.txt` | 文本 | 组装时生成 | — | 全部资产的 SHA-256 清单 | 是 |
| `Z_8_AIO_0406p0.bin` | bin | 99,099,685 B | `c38e412710b43bf71504a84a15c18a8c0b19f99b500ad5c16f8f1296e0d9bca2` | 用户本地生成的最终升级包（冻结校验目标） | 否：携带原厂内容，不作为资产分发 |

不提供直接下载的最终升级包 `Z_8_AIO_0406p0.bin`：它携带原厂固件内容
（四个原厂模块与大部分原厂 MAIN 字节），分发它就回到补丁式发布要
规避的问题。用户按指南自行生成并验证。

## 二、文件归类

| 类别 | 文件 | 说明 |
|---|---|---|
| 套件自带 | `scripts/release_firmware.py`、`src/z8aio/{__init__,identity,envelope,release}.py`、`refs/z8-card-wav/` vendor 子集、`release-manifest.json`、`README.txt`、`inputs/README.txt` | 生成与验证工具本体。套件布局与仓库一致；套件内入口是 `python scripts/release_firmware.py`（`uv run z8aio` 入口只在仓库开发环境可用） |
| 套件自带 | `refs/z8-card-wav/` vendor 子集：`z8cardwav/{__init__,builder,envelope,stack}.py`、`resources/input.json`、`LICENSE`、`NOTICE.md`、`source-manifest.json`、`z8cardwav/{LICENSE,NOTICE,source-provenance.json}` | 上游 GPL-3.0-only 代码原样复制，不修改。`builder.py` 仅因 `stack.py` 模块级导入而包含，其功能不被调用；组装时逐文件对照上游 `source-manifest.json` 核对哈希 |
| 套件自带 | `inputs/Z_8_AIO_0406p0.patch` | 预编译补丁（copy/data 记录，二进制流 + zlib） |
| 用户自取 | `Z_8_0311.bin`（99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`） | 用户自行取得（必须恰好 C 3.11）。原厂固件不得随本项目分发；它既是封包骨架也是补丁基底，工具会按哈希与结构双重校验 |
| 绝不分发 | `Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`、`build/inputs/key.json`、`build/inputs/stock_main.bi`、`build/aio/main.main`、`build/` 全部中间产物、卡镜像 | 密钥恢复与开发流水线专用；用户流程不需要 |

补丁构成实测（2026-12-11 生成，第二版匹配器）：共 502,095 条记录，
其中 data 记录 499,022 条（新字节合计 2,381,270 B）、copy 记录 3,073
条（复制指令合计 96,821 B）。泄漏双保险：生成器内置独立自检
（`render_patch` 调 `stock_leak_stats`，命中即拒绝生成并写入补丁头的
`stock_leak_check` 字段），发布脚本与自动化测试再各验一次。**data 记录
中 ≥16 字节的原厂子串为零（对 C 3.11 stock MAIN，构造保证 + 独立
测量双重确认）；≥12 字节残留 184,848 B、≥8 字节残留 192,466 B**
（均为 <16 字节的短片段，绝大部分为零块与常见指令模式的巧合命中，
测量方法：对 data 记录逐位置做 16 字节/8 字节 gram 精确成员查询后
合并连续段）。

**对照范围如实说明（2026-12-11 独立评审发现）**：上述「零原厂子串」
的对照物是 C 3.11 stock MAIN（用户唯一提供的原厂输入）。本机
`z8-qemu/.local/firmware/` 另有两张未在 BASELINE.md 登记的镜像
`MAIN_0447n1.bi`、`MAIN_0448p0.bi`（版本串 04.47.n1 / 04.48.p0，
属 04.xx.{tag} 的项目家系命名，疑似历史实验镜像而非 Nikon 原厂），
data 记录与其存在 ≥16 字节重合段：对 0447n1 为 129,013 B（3,326 段）、
对 0448p0 为 144,791 B（3,388 段）；按修改层归属约 88-89% 落在
fenestra 底座层、约 10% 在追加区、约 1-2% 在 spaf/card-wav 层，
其中最长 200 段约 29% 可在 NFP v0.5.1 公开发行的编译单元中找到。
这些镜像的来源未登记，维护者发布前应核实：若确为 Nikon 原厂（其他
版本）镜像，则补丁携带无法从 C 3.11 复制的他版本原厂代码，分发
决定需重新评估；若为项目/上游家系的实验构建（版本命名与
`.local/firmware` 的「历史实验镜像」归类均倾向此判断），则该重合
反映的是与公开分发的上游补丁内容（NFP 单元等）的共同来源。

FENESTRA 卡文件（`fenestra-card-files.zip` 内容，来自 fenestra-z8
v71.7-r17 的 `research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/`）：

| 文件 | 大小 | SHA-256 |
|---|---:|---|
| `STARTUP-Z8.0` | 64 B | `2ec2832aba51a344eda779c13c4bbab56dde6ac82e270df276de7990cd477636` |
| `filmsim.wlm` | 32,540 B | `259f58db7f859e808829214675a76a37320e43b0b91706202abfe0eb1dd3817e` |
| `livephoto.wlm` | 15,860 B | `65a92348b4a963641c21e6674f42347646595ee294007e05d2160f670ba855f8` |
| `lut.wlm` | 15,624 B | `596e37ccfd957b595500206dd3a22a278c50210bdfd5d6493ac6c4e65eaecee2` |
| `portrait.wlm` | 7,348 B | `857a234dcafeec087bdcd01d6020f52e8638121e7513ee2b2cc6b78ec52d26b0` |
| `slotcard.wlm` | 56,552 B | `299a90e8706495d2bb47ba2431de980e93cdc9fa84f7c51d992f3b9176bc5d9f` |

`ZF_GRAIN.BIN` 不在发布范围内（需用户自行从 Zf 固件提取，颗粒功能未
验证）。

## 三、许可与分发注意

| 组件 | 许可证 | 对发布的影响 |
|---|---|---|
| `refs/z8-card-wav` vendor 子集 | GPL-3.0-only（整体；个别文件 GPL-3.0-or-later） | 套件包含其代码，套件作为组合作品须保持 GPL-3.0 相容分发；原样复制并保留 LICENSE、NOTICE 与逐文件来源声明，不得换成更宽松许可 |
| 预编译补丁中的修改字节 | 多来源混合 | data 记录的新字节是各层修改代码的机器码片段：NFP v0.5.1 与 z8-card-wav v0.1.1 单元（GPL-3.0-only）、spaf v36-lite（GPL-3.0）、fenestra-z8 r17 贡献（CC BY-NC-SA 4.0）、本项目自有代码。对 C 3.11 的 ≥16 字节原厂子串为零（构造 + 独立测量双保险，见「补丁构成实测」）；GPL 部分对应源码公开可得（上游仓库钉版于 BASELINE.md + 本仓库）；fenestra 片段按 NC 条款须非商业分发、署名、保持其许可（免费 GitHub Release 满足） |
| FENESTRA 卡文件 | CC BY-NC-SA 4.0（fenestra-z8，权利人 YCX81 2026） | 允许非商业、署名、相同方式共享的再分发。zip 内附 fenestra-z8 的 `LICENSE`、`LICENSE-Z8.md`、`NOTICE`。EXCEPTIONS.md 的商业摄影豁免不覆盖销售软件或有偿刷机/激活/更新服务 |
| 本项目自有代码（`src/z8aio`、`scripts/`、`tests/`） | 尚未选定 | 见人工确认 2（含 AGPL 评估） |
| `Z_8_0311.bin` | Nikon 版权 | 不分发，用户自备 |
| spaf 子模块 `data/` | 上游 NOTICE 警告含 Nikon 衍生短字节序列 | 本发布不包含该目录；spaf 进入补丁的字节若为原厂子串会被 copy 指令化 |

补丁内 GPL 与 CC BY-NC-SA 片段共存于同一文件：GPL 家族禁止对分发
施加进一步限制，而 NC 恰是一种进一步限制，严格意义上两者无法同时
满足于「同一组合作品」的定性。本项目以「各片段保持各自许可、整包
非商业分发、全文署名、GPL 源码可得」执行，并把该定性问题如实列为
人工确认 1 的评估内容。

## 四、发布前人工确认清单

发布前必须逐项确认，本文不代替这些决定：

1. **补丁分发的许可评估**（2026-12-11 维护者已决定分发补丁，本项
   落实执行细节）。补丁对 C 3.11 的 ≥16 字节原厂子串为零（构造 +
   独立测量双保险，见「补丁构成实测」小节），Nikon 版权问题已从
   设计上消除。剩余评估点：GPL 片段的源码对应（BASELINE.md 钉版 +
   本仓库，建议 Release 说明中逐项列明来源与许可）；fenestra 片段的
   NC/署名/相同方式共享义务（Release 说明署名 fenestra-z8 与上游
   链）；上表所述 GPL 与 NC 同文件共存的定性问题由维护者确认接受；
   「对照范围如实说明」小节所述 04.47/04.48 镜像来源的核实。**不
   提供** `main.main` 与最终升级包 `Z_8_AIO_0406p0.bin` 的直接下载
   （它们携带原厂内容，分发即回到补丁式发布要规避的问题）。
2. **项目 LICENSE 选定（含 AGPL 评估，2026-12-11）**。仓库自有代码目前
   无许可证。相容性结论：
   - **AGPL-3.0 可选**。AGPLv3 §13 第二段明确允许把 AGPL 覆盖的作品与
     「以 GPLv3 许可的作品」合并为单一组合作品并分发，因此与套件内
     GPL-3.0-only 的 z8cardwav vendor 代码相容。vendored 文件保持原
     许可，不能也不需要改为 AGPL。
   - **不相容项是 fenestra-z8 的 CC BY-NC-SA 4.0**。NC（非商业）条款与
     GPL/AGPL 家族「不得施加进一步限制」的规则冲突，fenestra 源码
     不得并入 AGPL 代码库。本项目没有 vendor fenestra 源码：FENESTRA
     卡文件按其自身许可单独分发，fenestra 代码只以补丁机器码片段
     形式存在，属第 1 项的评估范围，与仓库源码许可证选择无关。
   - **AGPL 的实际效果**：网络条款（§13 第一段）只约束「用户通过网络
     远程交互」的软件，本项目的 CLI 工具与固件都不触发。对本项目
     而言 AGPL 与 GPL-3.0 约束力实际等价：不引入新问题，也不解决
     补丁片段的许可义务。
   - 子模块 nikon-fw-key-tool（GPL-3.0）与 z8-qemu（GPL-2.0-or-later）
     只在开发期以子进程调用，不随套件或源码包分发，不影响选择。
   维护者确认后放置 LICENSE 文件，并在 README 标注许可证。
3. **Release 标签与一致性**。标签建议 `v04.06.p0`，发布说明、
   `release-manifest.json`、脚本内版本与产物文件名同源。
4. **z8-qemu 子模块钉版提交未推送**。`z8-qemu` 钉在本地分支
   `feature/experimental-grown-main` 尖端（`ac94090`），未推送到
   GitHub。全新克隆的开发者无法完整复现开发构建（用户套件不受影响，
   套件不含 z8-qemu）。发布前建议推送该分支。
5. **Nikon 官方下载途径——已裁决（2026-12-11，维护者）**：接受现状。官方
   C 3.11 页面疑似下线（NikonFirmwarePatch issue #11 记录 2026-10-29 起
   各语言版本 404，当前主推 C 3.12），用户自行通过可信渠道取得恰好的
   C 3.11 原包；工具按 SHA-256 与包结构双重校验，仅接受 C 3.11，任何
   其他版本被拒绝。发布说明如实写明官方页面下线事实与「必须恰好
   C 3.11」的约束。本项不再是发布阻挡项。

## 五、组装步骤（发布执行时照做）

前置：本仓库处于要发布的提交上，子模块 `refs/z8-card-wav` 已检出，
`build/aio/main.main` 为冻结版本（SHA-256 与 `release-manifest.json`
一致），`build/inputs/stock_main.bi` 为基准版本（2b43a31c…）。

第一步，生成预编译补丁（约 10 秒，含应用自检）：

```sh
uv run python scripts/build_release_patch.py
```

脚本打印补丁的 size 与 sha256；若与 `release-manifest.json` 不一致，
先更新 manifest 并提交，再继续。

第二步，组装套件目录（含补丁、vendor 子集、脚本、manifest）：

```sh
uv run python scripts/build_release_kit.py build/kit
```

脚本会逐文件对照上游 `source-manifest.json` 核对 vendor 文件哈希、
校验复制一致性，附带 `inputs/Z_8_AIO_0406p0.patch`，并在 `build/kit/`
生成 `SHA256SUMS.txt`（覆盖套件内全部文件）。

第三步，从 `build/kit` 生成 zip（带顶层目录，Linux 示例）：

```sh
cd build && zip -qr z8-modfusion-kit-v04.06.p0.zip kit
```

Windows（PowerShell，在 `build` 内）：

```powershell
Compress-Archive -Path kit -DestinationPath z8-modfusion-kit-v04.06.p0.zip
```

第四步，准备 FENESTRA 卡文件包：从 `refs/fenestra-z8`（v71.7-r17 检出）
复制上表六个文件与 `LICENSE`、`LICENSE-Z8.md`、`NOTICE` 到一个
`fenestra-card-files/` 目录并压缩为 `fenestra-card-files.zip`。

第五步，为全部资产生成 `SHA256SUMS.txt` 并人工核对每个值与
`release-manifest.json`、上表一致。

第六步，创建 Release：标签 `v04.06.p0`，发布说明引用
[docs/release-user-guide.md](release-user-guide.md) 与
[BASELINE.md](../BASELINE.md)，上传上述资产（不含 `main.main` 与最终
升级包）。发布说明中的哈希以 `SHA256SUMS.txt` 为准，并按人工确认 1
列明补丁片段的来源与许可。
