# Release 资产清单（v04.06.p0）

本文是 GitHub Release 的资产准备清单：每个文件的用途、来源、大小、
SHA-256 与分发许可状态。发布执行时按「组装步骤」操作，产物哈希以组装
输出为准。本文不创建 Release，只做发布准备。

发布版本一致性约束：Release 标签（建议 `v04.06.p0`）、发布说明、
`release-manifest.json`、脚本内版本信息与产物文件名必须同源于冻结值
（版本 `04.06.p0`，Build ID `0xBD0FEC37`，见 [BASELINE.md](../BASELINE.md)）。

## 一、推荐资产

| 资产名称 | 格式 | 大小 | SHA-256 | 用途 | 是否公开分发 |
|---|---|---:|---|---|---|
| `z8-modfusion-kit-v04.06.p0.zip` | zip | 组装时生成 | 组装时生成 | 固件生成套件（脚本 + vendor 封包代码 + manifest；默认不含固件二进制，`--main` 显式附带） | 是（套件本体：代码与配置） |
| `main.main` | bin | 81,856,277 B | `727d82e880c97f449208f1409858944620bbd3f5db9ac520c9807afe6d4f463b` | 预编译合成 MAIN（必需输入；默认作为独立资产分发） | 是（见人工确认 1） |
| `Z_8_AIO_0406p0.bin` | bin | 99,099,685 B | `c38e412710b43bf71504a84a15c18a8c0b19f99b500ad5c16f8f1296e0d9bca2` | 现成升级包（可选，供不愿自行生成的用户） | 是（见人工确认 1） |
| `fenestra-card-files.zip` | zip | 组装时生成 | 组装时生成 | FENESTRA 存储卡六文件 + 许可文本 | 是（CC BY-NC-SA 4.0 条件下） |
| `SHA256SUMS.txt` | 文本 | 组装时生成 | — | 全部资产的 SHA-256 清单 | 是 |

## 二、用户侧与套件内的文件归类

| 类别 | 文件 | 说明 |
|---|---|---|
| 套件自带 | `scripts/release_firmware.py`、`src/z8aio/{__init__,identity,envelope,release}.py`、`refs/z8-card-wav/` vendor 子集、`release-manifest.json` | 生成与验证工具本体。套件布局与仓库一致，同一代码两条入口（`python scripts/release_firmware.py` 与 `uv run z8aio`） |
| 套件自带 | `refs/z8-card-wav/` vendor 子集：`z8cardwav/{__init__,builder,envelope,stack}.py`、`resources/input.json`、`LICENSE`、`NOTICE.md`、`z8cardwav/{LICENSE,NOTICE,source-provenance.json}` | 上游 GPL-3.0-only 代码原样复制，不修改。`builder.py` 仅因 `stack.py` 模块级导入而包含，其功能不被调用 |
| Release 资产 | `main.main`、`Z_8_AIO_0406p0.bin`、`fenestra-card-files.zip` | 用户下载后放入套件 `inputs/`（或套件根目录） |
| 用户自取 | `Z_8_0311.bin`（99,051,117 B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`） | Nikon 官方下载中心自行取得。原厂固件不得随本项目分发；封包必须以它为骨架，工具会校验官方哈希 |
| 绝不分发 | `Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`、`build/inputs/key.json`、`build/inputs/stock_main.bi`、`build/` 全部中间产物、卡镜像 | 密钥恢复与开发流水线专用；用户流程不需要 |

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
| FENESTRA 卡文件 | CC BY-NC-SA 4.0（fenestra-z8，权利人 YCX81 2026） | 允许非商业、署名、相同方式共享的再分发。zip 内附 fenestra-z8 的 `LICENSE`、`LICENSE-Z8.md`、`NOTICE`。EXCEPTIONS.md 的商业摄影豁免不覆盖销售软件或有偿刷机/激活/更新服务 |
| 本项目自有代码（`src/z8aio`、`scripts/`、`tests/`） | 尚未选定 | 见人工确认 2 |
| `main.main`、`Z_8_AIO_0406p0.bin` | 无单一许可覆盖 | 含 Nikon 原厂固件的衍生内容，同时包含第三方修改代码的产物：NFP v0.5.1 与 z8-card-wav v0.1.1 补丁单元（GPL-3.0-only）、spaf v36-lite（GPL-3.0）、fenestra-z8 r17 贡献（CC BY-NC-SA 4.0）。分发时这些许可证的义务（署名、相同方式共享、非商业限制）同样适用，见人工确认 1 |
| `Z_8_0311.bin` | Nikon 版权 | 不分发，用户官方渠道自取 |
| spaf 子模块 `data/` | 上游 NOTICE 警告含 Nikon 衍生短字节序列 | 本发布不包含该目录，只随开发流水线使用 |

## 四、发布前人工确认清单

发布前必须逐项确认，本文不代替这些决定：

1. **固件二进制的分发决定**。`main.main` 与 `Z_8_AIO_0406p0.bin` 包含
   Nikon 原厂固件的衍生内容（合成 MAIN 的大部分字节与包内四个未修改
   模块来自原厂），并包含第三方修改代码的编译产物（GPL-3.0-only 的
   NFP 与 z8-card-wav 单元、GPL-3.0 的 spaf、CC BY-NC-SA 4.0 的
   fenestra 贡献），相应许可义务一并评估。同类项目
   （z8-card-wav、fenestra-z8、NikonFirmwarePatch）均采取只分发源码
   或补丁、不分发固件二进制的姿态。是否把这两个文件作为 Release
   资产公开分发，由维护者在评估版权与许可风险后自行决定；套件组装
   脚本已按「默认不附带」实现，确认分发后经 `--main` 显式附带。
2. **项目 LICENSE 选定**。仓库自有代码目前无许可证。由于发布套件包含
   GPL-3.0-only 的 vendor 代码，套件整体的分发许可需要与 GPL-3.0 相容。
   建议发布前为仓库选定许可证（例如 GPL-3.0 或更严格），并在仓库根
   放置许可证文件。
3. **Release 标签与一致性**。标签建议 `v04.06.p0`，发布说明、
   `release-manifest.json`、脚本内版本与产物文件名同源。
4. **z8-qemu 子模块钉版提交未推送**。`z8-qemu` 钉在本地分支
   `feature/experimental-grown-main` 尖端（`ac94090`），未推送到
   GitHub。全新克隆的开发者无法完整复现开发构建（用户套件不受影响）。
   发布前建议推送该分支。
5. **Nikon 官方下载途径（发布阻挡项）**。`Z_8_0311.bin` 必须恰好是
   C 3.11。截至 2026-12-11，Nikon 下载中心的 C 3.11 页面
   （`downloadcenter.nikonimglib.com/.../download/fw/606.html`，各语言
   版本）疑似已下线（NikonFirmwarePatch issue #11 记录 2026-10-29 起
   404），当前主推 C 3.12（fw/608.html）。发布前必须由维护者确认用户
   仍能取得 C 3.11（官方存档、可信途径或改版基线并重新整合验证），
   否则「自行生成」流程对普通用户不可用，只能直接提供最终升级包。
   工具本身会拒绝任何非 C 3.11 输入，不存在误刷风险。

## 五、组装步骤（发布执行时照做）

前置：本仓库处于要发布的提交上，子模块 `refs/z8-card-wav` 已检出，
`build/aio/main.main` 为冻结版本（SHA-256 与 `release-manifest.json`
一致）。

第一步，组装套件目录（含 vendor 子集、脚本、manifest；默认不附带
固件二进制）：

```sh
uv run python scripts/build_release_kit.py build/kit
```

脚本会逐文件对照上游 `source-manifest.json` 核对 vendor 文件哈希、
校验复制一致性，并在 `build/kit/` 生成 `SHA256SUMS.txt`（覆盖套件内
全部文件）。确认分发 `main.main` 后，加 `--main build/aio/main.main`
把它附带进套件（按 manifest 校验哈希）。

第二步，从 `build/kit` 生成 zip（Linux 示例）：

```sh
cd build/kit && zip -r ../z8-modfusion-kit-v04.06.p0.zip . && cd ../..
```

Windows（PowerShell，在 `build/kit` 内）：

```powershell
Compress-Archive -Path * -DestinationPath ..\z8-modfusion-kit-v04.06.p0.zip
```

第三步，准备 FENESTRA 卡文件包：从 `refs/fenestra-z8`（v71.7-r17 检出）
复制上表六个文件与 `LICENSE`、`LICENSE-Z8.md`、`NOTICE` 到一个
`fenestra-card-files/` 目录并压缩为 `fenestra-card-files.zip`。

第四步，复制 `build/aio/Z_8_AIO_0406p0.bin` 与 `build/aio/main.main`
作为独立资产（若确认分发）。

第五步，为全部资产生成 `SHA256SUMS.txt` 并人工核对每个值与
`release-manifest.json`、上表一致。

第六步，创建 Release：标签 `v04.06.p0`，发布说明引用
[docs/release-user-guide.md](release-user-guide.md) 与
[BASELINE.md](../BASELINE.md)，上传上述资产。发布说明中的哈希以
`SHA256SUMS.txt` 为准。