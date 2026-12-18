# 上游依赖与外部资产清查清单

本文档记录 ModFusion Next 架构接入的全部 10 个 Git 子模块、外部发布资产、宿主机依赖文件与原厂固件基准。所有事实均核对自当前工作树内的锁定配置、子模块仓库、清单文件与实际哈希计算结果。

相关机器可读锁定与注册文件如下：

- [upstreams/upstreams.lock.yaml](../../upstreams/upstreams.lock.yaml)（schema `modfusion-upstreams-lock/v1`）
- [upstreams/registry.yaml](../../upstreams/registry.yaml)（schema `modfusion-upstreams-registry/v1`）
- `upstreams/manifests/<upstream_id>.yaml`（10 份独立上游清单，schema `modfusion-upstream-manifest/v1`）

## 1. 范围与锁定原则

本次清查只覆盖当前固定的生产基线，即 Nikon Z8 原厂固件 C 3.11（`Z_8_0311.bin`）、`fenestra-z8` V71.7-r32（提交 `c027a6b64e8c37a64be4e6976674aace52ad90f4`）与 `NikonFirmwarePatch` v0.5.1（提交 `25fefa1e17f321ee285bea77b3c54427f9912e4b`）。历史版本 `fenestra-z8` r31 以及 `NikonFirmwarePatch` v0.5.0 和 v0.5.2 不在本清单和兼容矩阵范围内。

所有上游子模块目录在构建期间保持只读不变。固件修改上游通过独立 Adapter 在隔离目录 `build/work/` 中调用，非固件修改上游通过 Provider 或验证器接入。

## 2. 上游子模块总览

下表列出全部 10 个子模块的标识、路径、仓库地址、锁定提交、引用、角色分类、接入位置、许可与分发状态，以及当前证据状态。

| 编号 | 仓库名称 | 子模块路径 | 锁定提交（40 位 SHA-1） | 引用与标签 | 角色分类 | 接入组件 | 许可证与分发状态 | 证据状态 |
|---|---|---|---|---|---|---|---|---|
| `fenestra_z8` | fenestra-z8 | `refs/fenestra-z8` | `c027a6b64e8c37a64be4e6976674aace52ad90f4` | `refs/tags/v71.7-r32`（tag `v71.7-r32`） | `firmware_modifying_upstream` | `adapters/fenestra_z8/` | CC-BY-NC-SA-4.0（含 `EXCEPTIONS.md` 商业摄影许可；内嵌 GPL-3.0-only NFP v0.5.1 重定位包），`REDISTRIBUTABLE_WITH_CONDITIONS` | `PARTIALLY_VERIFIED` |
| `nikon_firmware_patch` | NikonFirmwarePatch | `refs/NikonFirmwarePatch` | `25fefa1e17f321ee285bea77b3c54427f9912e4b` | `refs/tags/v0.5.1`（tag `v0.5.1`） | `firmware_modifying_upstream` | `adapters/nikon_firmware_patch/` | GPL-3.0-only（文档光谱图采用 CC-BY-SA-4.0），`REDISTRIBUTABLE_WITH_CONDITIONS` | `VERIFIED` |
| `z8_single_point_subject_detection` | z8-single-point-subject-detection | `refs/z8-single-point-subject-detection` | `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0` | `refs/tags/v36-lite`（tag `v36-lite`） | `firmware_modifying_upstream` | `adapters/spaf/` | GPL-3.0（`NOTICE` 说明 `data/` 含少量厂方衍生片段，公开发布排除 `data/` 目录），`REDISTRIBUTABLE_WITH_CONDITIONS` | `PARTIALLY_VERIFIED` |
| `z8_card_wav` | z8-card-wav | `refs/z8-card-wav` | `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6` | `refs/tags/v0.1.1`（tag `v0.1.1`） | `firmware_modifying_upstream` | `adapters/card_wav/` 与 `adapters/providers/envelope.py` | GPL-3.0-only（继承的 z9-firmware-patch 文件保留 GPL-3.0-or-later），`REDISTRIBUTABLE_WITH_CONDITIONS` | `PARTIALLY_VERIFIED` |
| `expeed7_models` | expeed7-models | `refs/expeed7-models` | `ba7270a658793eb3cb0d1136e5aa2241d54ccb0c` | `main`（无 tag） | `model_provider` | `adapters/providers/expeed7_models.py` | 无许可授予（权重派生自厂方固件数据；CAL 文件由贡献者 RdWing 提供），`PERMISSION_REQUIRED` | `PARTIALLY_VERIFIED` |
| `z8_qemu_ycx81` | YCX81/z8-qemu | `refs/z8-qemu-ycx81` | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | `main`（无 tag） | `build_tool` | `adapters/providers/companion_tools.py` | GPL-2.0-or-later，`INTERNAL_ONLY` | `VERIFIED` |
| `nikon_fw_key_tool` | nikon-fw-key-tool | `nikon-fw-key-tool` | `33426e892afd329a3b366b73776bcf53b9ac4ee8` | `main`（无 tag） | `build_tool` | `adapters/providers/nikon_fw_key_tool.py` | GPL-3.0，`INTERNAL_ONLY` | `VERIFIED` |
| `z8_qemu` | z8-qemu | `z8-qemu` | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` | `feature/experimental-grown-main`（本地分支，无 tag） | `simulator` | `framework/validation/qemu_runner.py` | GPL-2.0-or-later（`qemu/nikon-he-public/` 采用 LGPL-2.1/CDDL），`INTERNAL_ONLY` | `VERIFIED` |
| `nikon_slot_manager` | nikon-slot-manager | `refs/nikon-slot-manager` | `c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b` | `main`（无 tag，位于 `v1.3.0` 之后 3 个提交） | `companion_tool` | `adapters/providers/companion_tools.py` | MIT，`REDISTRIBUTABLE` | `PARTIALLY_VERIFIED` |
| `lut_to_np3` | lut-to-np3 | `refs/lut-to-np3` | `1c9efdca1eb596d38611e7e1428cc2de9b9905ba` | `main`（无 tag，位于 `v1.5.5` 之后 2 个提交） | `companion_tool` | `adapters/providers/companion_tools.py` | 无仓库许可授予（内嵌第三方 MIT 声明与预设），`PERMISSION_REQUIRED` | `PARTIALLY_VERIFIED` |

## 3. 各上游详细清单

### 3.1 `fenestra_z8`

- 仓库地址：`https://github.com/YCX81/fenestra-z8.git`
- 子模块路径：`refs/fenestra-z8`
- 锁定提交：`c027a6b64e8c37a64be4e6976674aace52ad90f4`（tag `v71.7-r32`，注释 tag 对象 `fd464fb`）
- 角色分类：`firmware_modifying_upstream`
- 接入方式：`adapters/fenestra_z8/`（Build Adapter），调用 `research/z8-live/from-stock-v71r7/build.py --variant nofenestra`
- 源码与依赖关系：
  - `ARTIFACT_DEPENDENCY` -> `stock_z8_c311_package`：直接读取原厂 `Z_8_0311.bin` 构建底座。
  - `EMBEDDED_CAPABILITY_DEPENDENCY` -> `nikon_firmware_patch`：Stage 0 先执行内嵌的 NFP v0.4.0-rc.2，随后由 `patch_nfp_v050.py` 写入重定位后的 NFP v0.5.1 包 `assets/nfp_v050/v050_bundle.bin`。
  - `VERSION_CONSTRAINT` -> `nikon_firmware_patch`：`assets/nfp_v050/manifest.json` 明确绑定 NFP v0.5.1 提交 `25fefa1e17f321ee285bea77b3c54427f9912e4b`。
  - `BUILD_TOOL_DEPENDENCY` -> `z8_qemu_ycx81`：通过 `--qemu-root` 读取 4 个辅助 Python 模块。
  - `RESOURCE_DEPENDENCY` -> `host_font_msyh`：Stage 3 `FontCJK-ZhUI` 读取宿主机字体 `/mnt/c/Windows/Fonts/msyh.ttc` 以复现固定哈希。
- 内嵌能力：`nfp.video_recording`、`nfp.log_colour`、`nfp.still_photo_tools`、`nfp.raw_precapture`
- 原生提供能力：`fenestra.pure_el1`、`boot-copy-extended-40c00000`
- 所需工具链：`python3`（3.11 及以上，含 `fonttools`、`capstone`）、`llvm-21.1.8-ubuntu`（`clang-21`、`ld.lld`、`llvm-nm`、`llvm-objcopy`、`llvm-objdump`、`llvm-readelf`）、`llvm-18.1.8-noble`（`clang-18`，用于 `movie_hook.c`）、宿主机字体 `msyh.ttc`
- 输入产物：`Z_8_0311.bin`、`z8-qemu-ycx81` 4 个脚本、`msyh.ttc`
- 输出产物：
  - `fenestra_base_main`（`main.main`）：`81,807,709` B，SHA-256 `4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d`，Build ID `0xB5D0BEF5`，运行身份 `04.17.p0`
  - `Z_8_0417.bin`：`99,051,117` B，SHA-256 `a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a`
- 许可与分发状态：CC-BY-NC-SA-4.0（附 `EXCEPTIONS.md` 商业摄影许可；内嵌 GPL-3.0-only 的 NFP v0.5.1 重定位包），`REDISTRIBUTABLE_WITH_CONDITIONS`。`EXCEPTIONS.md` 允许付费摄影与影视拍摄使用，但禁止销售软件、模块或提供有偿刷机、激活与升级服务。
- 证据状态与限制：`PARTIALLY_VERIFIED`。本机复现构建的 `main.main` 与 `Z_8_0417.bin` 与 `build.py` 常量逐字节一致，QEMU 11.1.1 自动化测试通过；上游 `PUBLICATION.json` 记载独立产物 `physical_camera_verified` 为 `false`，ModFusion 合成版 `0xF9CAEA98` 在真机非穷尽阶段验证中 D8 场景 4 未通过。

### 3.2 `nikon_firmware_patch`

- 仓库地址：`https://github.com/XinmiaoZhao/NikonFirmwarePatch.git`
- 子模块路径：`refs/NikonFirmwarePatch`
- 锁定提交：`25fefa1e17f321ee285bea77b3c54427f9912e4b`（tag `v0.5.1`，注释 tag 对象 `23cdedb8`）
- 角色分类：`firmware_modifying_upstream`
- 接入方式：`adapters/nikon_firmware_patch/`（Source/Binary Adapter），解析 v0.5.1 能力、校验工具包完整性并执行 1,323 位点覆盖审计
- 源码与依赖关系：
  - `ARTIFACT_DEPENDENCY` -> `stock_z8_c311_package`：`patch.py` 与 `verify.py` 以原厂 `Z_8_0311.bin` 为输入。
  - `ARTIFACT_DEPENDENCY` -> `nfp_v051_toolkit`：Git tag 不含预编译 `*.bin` 单元，20 个编译单元来自 Release 资产 `NikonFirmwarePatch-v0.5.1-toolkit.zip`。
- 内嵌能力：无（自身作为 `nfp.video_recording`、`nfp.log_colour`、`nfp.still_photo_tools`、`nfp.raw_precapture` 的原始来源）
- 所需工具链：`python3`（3.10 及以上，含 `capstone`）、`NikonFirmwarePatch-v0.5.1-toolkit.zip`
- 输入产物：`Z_8_0311.bin`、`NikonFirmwarePatch-v0.5.1-toolkit.zip`、`NikonFirmwarePatch-v0.5.1-F-LUT.zip`
- 输出产物：四组参考升级包（SHA-256 `73a151f7ce1f033a5eaadb44cfcf5e37c74bc250addc7841061a3a606fc4bab5`）、1,323 位点等价审计报告（1,312 处覆盖、11 处 NFP 自身无操作、0 处真缺口、275 处重定位分叉）、GUI 配套资产 `NikonFirmwarePatch-v0.5.1-F-LUT.zip`
- 许可与分发状态：GPL-3.0-only（文档中 CIE 光谱轨迹图采用 CC-BY-SA-4.0），`REDISTRIBUTABLE_WITH_CONDITIONS`。
- 证据状态与限制：`VERIFIED`。工具包哈希与 `SHA256SUMS.txt` 及 `resources/compiled.json` 一致，1,323 位点审计对 `fenestra_z8` r32 底座实现零缺口覆盖。在启用 `fenestra_z8` r32 时，独立写入步骤记为 `SKIPPED_EMBEDDED`，仅保留能力来源追溯边。

### 3.3 `z8_single_point_subject_detection`

- 仓库地址：`https://github.com/South-Bridge/z8-single-point-subject-detection.git`
- 子模块路径：`refs/z8-single-point-subject-detection`
- 锁定提交：`f1f6ac97fc7eff3b04bfbce72c23597a351f88f0`（tag `v36-lite`）
- 角色分类：`firmware_modifying_upstream`
- 接入方式：`adapters/spaf/`（Binary/Source Adapter），读取 `data/` 下的 5 份 v36-lite 数据文件生成标准修改集
- 源码与依赖关系：
  - `ARTIFACT_DEPENDENCY` -> `stock_z8_c311_main`：前镜像与补丁位点以 `stock_main.bi` 为参照系。
  - `CAPABILITY_DEPENDENCY` -> `fenestra_z8`：需要 `boot-copy-extended-40c00000` 并通过 `spaf_relocation` 将 `core_lite` 与 `arena_v35` 迁出 `0x401A0000`/`0x401E4000`。
  - `RESOURCE_DEPENDENCY` -> `fenestra_z8`：共享 `[0x40A32000, 0x40A40F00)` 零区、文本钩子 `0x4032E130` 与字符串 ID 分配。
  - `RESOURCE_DEPENDENCY` -> `z8_card_wav`：字符串 ID `0xFAD` 与 `0x4032E130` 文本链顺序需要与 `z8_card_wav` 协同分配。
- 内嵌能力：无（提供 `spaf.single_point_subject_detection`）
- 所需工具链：`python3`（3.10 及以上标准库）
- 输入产物：`stock_main.bi`、`data/{core_lite.bin, arena_v35.bin, af0447-spans-lite.json, core-lite-hooks.json, patches-lite.json}`
- 输出产物：上游参考 `MAIN`（`81,807,709` B，SHA-256 `84c9b6f66dcd33dacfe89fe98ca61249df79e88c8d6b01cbdab727ac73df493f`）；ModFusion 接入侧产出 `core_lite`（`1,552` B）、`arena_v35`（`7,600` B）、spans、hooks 与 patches 修改集合，经整合层完成重定位、菜单过滤、扩展拍摄菜单库持久化修复与字符串 ID `0xFAD` 迁移
- 许可与分发状态：GPL-3.0，`REDISTRIBUTABLE_WITH_CONDITIONS`。`NOTICE` 指出 `data/` 内含衍生自厂方固件的短字节切片或代码片段，ModFusion 公开分发资产不原样打包 `data/` 目录。
- 证据状态与限制：`PARTIALLY_VERIFIED`。v36-lite 独立参考产物哈希可稳定复现；上游 `README.md` 记录 AF 区域模式图标旁的 HUD 主体类型图标尚未解决。

### 3.4 `z8_card_wav`

- 仓库地址：`https://github.com/PIPA12344/z8-card-wav.git`
- 子模块路径：`refs/z8-card-wav`
- 锁定提交：`2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6`（tag `v0.1.1`）
- 角色分类：`firmware_modifying_upstream`
- 接入方式：`adapters/card_wav/`（Build Adapter）与 `adapters/providers/envelope.py`（封包 Provider）
- 源码与依赖关系：
  - `ARTIFACT_DEPENDENCY` -> `stock_z8_c311_package`：`python -m z8cardwav build` 只接受原厂 `Z_8_0311.bin`。
  - `CAPABILITY_DEPENDENCY` -> `fenestra_z8`：扩展区布局依赖 `boot-copy-extended-40c00000`。
  - `SOURCE_DEPENDENCY` -> `nikon_firmware_patch`：代码从 NFP v0.3.0-r1 的 04.23 卡内 WAV 实现提取（Z9 上游为 `s3lemming/z9-firmware-patch`）。
  - `RESOURCE_DEPENDENCY` -> `z8_single_point_subject_detection`：共享 `0x4032E130` 文本链并在 `0xFAD` 之后占用字符串 ID `0xFAE..0xFC2`。
- 内嵌能力：无（提供 `card_wav.custom_shutter_sound` 与 `envelope.nikon_package_repack`）
- 所需工具链：`python3`（3.10 及以上标准库）、`llvm-19.1.7`（`clang`、`ld.lld`、`llvm-nm`、`llvm-objcopy`、`llvm-objdump`）
- 输入产物：`Z_8_0311.bin`
- 输出产物：MAIN 内改写位点、BSS 位点、标签分类表副本、`m2_api` 追加单元（`0x44F6C000`），以及 `Z_8_0423.bin`；另外 `z8cardwav.envelope` 作为 ModFusion 统一解包与重封 Provider
- 许可与分发状态：GPL-3.0-only（继承的 z9-firmware-patch 文件保留 GPL-3.0-or-later），`REDISTRIBUTABLE_WITH_CONDITIONS`。随套件和 GUI 分发的 `z8cardwav` 子集原样保留 `LICENSE`、`NOTICE`、`source-manifest.json` 与 `source-provenance.json`。
- 证据状态与限制：`PARTIALLY_VERIFIED`。v0.1.1 独立构建与封装往返验证通过，但上游 `docs/VALIDATION.md` 标明独立包未完成完整 QEMU 或真机验证；整合进 ModFusion 时须叠加 `liveguard` 与 `cwburst` 整合处理器。

### 3.5 `expeed7_models`

- 仓库地址：`https://github.com/YCX81/expeed7-models.git`
- 子模块路径：`refs/expeed7-models`
- 锁定提交：`ba7270a658793eb3cb0d1136e5aa2241d54ccb0c`（分支 `main`，无 tag）
- 角色分类：`model_provider`
- 接入方式：`adapters/providers/expeed7_models.py`（Model Provider）
- 源码与依赖关系：
  - `ARTIFACT_DEPENDENCY` -> `stock_z8_c311_main`：按固定偏移与长度执行等长主体与载荷覆盖。
  - `VERSION_CONSTRAINT` -> `stock_z8_c311_main`：64 字节 Z8M1 头校验和与目标文件偏移绑定至 Nikon Z8 C 3.11。
- 内嵌能力：无（提供 `models.subject_detection`）
- 所需工具链：`python3`（3.10 及以上标准库）
- 输入产物：`stock_main.bi`、`MANIFEST.json`、`optimized_models/ipu/`（9 个 PCNNP 文件）与 `optimized_models/neupro_s/`（6 个 QData 文件）
- 输出产物：覆盖 5 类 IPU 主体识别（PCNNP `700`、`740`、`744`、`750`、`754`）与 2 类 NeuPro-S 自动模式对象分类（`QData Animal` 位于 `0x1CAF7E0` 长 `1,083,248` B，`QData Vehicle` 位于 `0x1BB0E30` 长 `1,042,864` B）的等长 `DataReplacement` 修改记录
- 许可与分发状态：无许可授予（派生自厂方固件数据；CAL 校准文件由贡献者 RdWing 提交），`PERMISSION_REQUIRED`。包含该上游的构建在未获得权利人明确许可前不能通过 `release` 门禁，`dev` 档位下分发状态记为 `INTERNAL_ONLY` 或 `BLOCKED`。
- 证据状态与限制：`PARTIALLY_VERIFIED`。全部 15 个模型文件哈希与 `MANIFEST.json` 及 1,920 组合映射表一致，默认推荐组合在真机阶段 D4 与 `0xF9CAEA98` 签收中经过人工核验；仓库中的 `BIRDNP`、`FACENP`、`LAND5MDL` 与 `FACEMDL_A1A` 未被 ModFusion 使用。

### 3.6 `z8_qemu_ycx81`

- 仓库地址：`https://github.com/YCX81/z8-qemu.git`
- 子模块路径：`refs/z8-qemu-ycx81`
- 锁定提交：`d371ead7b3804a90342a6b57bc5bc3d55124ab62`（分支 `main`，无 tag）
- 角色分类：`build_tool`
- 接入方式：`adapters/providers/companion_tools.py`，供 `fenestra_z8` 的 `build.py --qemu-root` 调用
- 源码与依赖关系：
  - `SOURCE_DEPENDENCY` -> `z8_qemu`：两者共享 `WonderLantern/z8-qemu` EXPEED 7 仿真研究谱系。
- 内嵌能力：无（提供 `fenestra.build_helpers`）
- 所需工具链：`python3`（3.11 及以上）
- 输入产物：`experiments/20261111/v36/from-stock/{z8_slots_image.py, z8_slots_layout.py, z8_orientation_unlock.py}` 与 `experiments/20261114/portrait-full/video_layout_v2.py`
- 输出产物：供 `fenestra_z8` 构建流水线读取的槽位、布局、方向解锁与竖屏视频布局辅助模块
- 许可与分发状态：GPL-2.0-or-later，`INTERNAL_ONLY`（仅作开发构建辅助依赖，不打入用户发布包）。
- 证据状态与限制：`VERIFIED`。全部 4 个路径均通过 `fenestra-z8` `build.py --check-paths` 校验并稳定复现 r32 底座哈希 `4fea9a02...`。

### 3.7 `nikon_fw_key_tool`

- 仓库地址：`https://github.com/mkx173/nikon-fw-key-tool.git`
- 子模块路径：`nikon-fw-key-tool`
- 锁定提交：`33426e892afd329a3b366b73776bcf53b9ac4ee8`（分支 `main`，无 tag）
- 角色分类：`build_tool`
- 接入方式：`adapters/providers/nikon_fw_key_tool.py`
- 源码与依赖关系：
  - `ARTIFACT_DEPENDENCY` -> `stock_z8_c311_package`：联合 `Z_8_0311.bin`、`Z_6_0380.bin`、`Z7_2_0170.bin` 与 `Z_50_0260.bin` 恢复 XOR 密钥表并解密 `Z_8_0311.bin`。
- 内嵌能力：无（提供 `firmware.xor_key_recovery` 与 `firmware.stock_decrypt`）
- 所需工具链：`python3`（3.10 及以上）与 `numpy`
- 输入产物：`z8-qemu/.local/firmware/` 下的 `Z_8_0311.bin`、`Z_6_0380.bin`、`Z7_2_0170.bin`、`Z_50_0260.bin`
- 输出产物：`build/inputs/key.json`、`build/inputs/Z_8_0311.dec`（`99,051,117` B）与 `build/inputs/stock_main.bi`（`81,807,709` B，SHA-256 `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`）
- 许可与分发状态：GPL-3.0，`INTERNAL_ONLY`（仅作本地开发解包与校验，密钥与解密产物绝不对外分发）。
- 证据状态与限制：`VERIFIED`。确定性恢复密钥并解密输出 `stock_main.bi`，与参照 SHA-256 逐字节吻合。

### 3.8 `z8_qemu`

- 仓库地址：`https://github.com/GoldJohnKing/z8-qemu.git`
- 子模块路径：`z8-qemu`
- 锁定提交：`ac94090043fa64b06a1c5104ecad94be8a14d5c2`（本地分支 `feature/experimental-grown-main`，无 tag）
- 角色分类：`simulator`
- 接入方式：`framework/validation/qemu_runner.py`
- 源码与依赖关系：
  - `RUNTIME_DEPENDENCY` -> `stock_z8_c311_package`：在全系统 EXPEED 7 仿真中引导整合后的 `MAIN` 与升级包并执行非 UI 冒烟探针。
- 内嵌能力：无（提供 `validation.v3_qemu_smoke`）
- 所需工具链：预编译二进制 `z8-qemu/.local/build/qemu-system-aarch64`（`126,141,800` B，SHA-256 `0d388fde88cd6a8684ad6c5ad353f8ff3e5c6091529456161d1936f9c92f0c22`）与 `python3`（3.10 及以上）
- 输入产物：最终 `MAIN`（`81,856,277` B）、升级包 `Z_8_AIO_0501p1.bin`（`99,099,685` B）以及虚拟存储卡模板的临时稀疏副本
- 输出产物：`V3` 层级 5 项非 UI 自动化冒烟探针结果（`QEMU-S1`、`QEMU-S2`、`QEMU-S3`、`QEMU-S3b`、`QEMU-S3c`）
- 许可与分发状态：GPL-2.0-or-later（`qemu/nikon-he-public/` 采用 LGPL-2.1/CDDL），`INTERNAL_ONLY`（仅作开发仿真与回归验证）。
- 证据状态与限制：`VERIFIED`。本机 `qemu-system-aarch64` 支持变长 `MAIN` 加载并正常执行 `V3` 非 UI 自动化探针；当前提交 `ac94090043fa64b06a1c5104ecad94be8a14d5c2` 位于本地分支，尚未推送至远端 GitHub 仓库。

### 3.9 `nikon_slot_manager`

- 仓库地址：`https://github.com/YCX81/nikon-slot-manager.git`
- 子模块路径：`refs/nikon-slot-manager`
- 锁定提交：`c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b`（分支 `main`，无 tag，位于 `v1.3.0` 之后 3 个提交）
- 角色分类：`companion_tool`
- 接入方式：`adapters/providers/companion_tools.py`
- 源码与依赖关系：无对其他上游子模块的源码或构建依赖
- 内嵌能力：无（提供 `gui.companion_slot_manager`）
- 所需工具链：离线浏览器运行时（内嵌至 Windows GUI 数据目录）
- 输入产物：`refs/nikon-slot-manager/Nikon-Slot-Manager.html`（`507,419` B，SHA-256 `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07`）与 `LICENSE`
- 输出产物：Windows GUI 数据目录下的 `tools/Nikon-Slot-Manager.html` 与 `tools/nikon-slot-manager-LICENSE`
- 许可与分发状态：MIT，`REDISTRIBUTABLE`（分发时保留 `LICENSE` 原文）。
- 证据状态与限制：`PARTIALLY_VERIFIED`。文件大小与 SHA-256 已在 GUI 注册校验中核实，浏览器交互界面未纳入自动化回归。

### 3.10 `lut_to_np3`

- 仓库地址：`https://github.com/YCX81/lut-to-np3.git`
- 子模块路径：`refs/lut-to-np3`
- 锁定提交：`1c9efdca1eb596d38611e7e1428cc2de9b9905ba`（分支 `main`，无 tag，位于 `v1.5.5` 之后 2 个提交）
- 角色分类：`companion_tool`
- 接入方式：`adapters/providers/companion_tools.py`
- 源码与依赖关系：无对其他上游子模块的源码或构建依赖
- 内嵌能力：无（提供 `gui.companion_lut_to_np3`）
- 所需工具链：离线浏览器运行时（内嵌至 Windows GUI 数据目录）
- 输入产物：`refs/lut-to-np3/LUT-to-NP3.html`（`11,938,038` B，SHA-256 `09366200cd875f633b4f447ce10196eb3838c644c093adef179a53723c74822b`）
- 输出产物：Windows GUI 数据目录下的 `tools/LUT-to-NP3.html`
- 许可与分发状态：无仓库许可授予（仅内嵌第三方 MIT 声明与预设），`PERMISSION_REQUIRED`。公开再分发前须取得仓库权利人明确许可或由维护者显式接受风险。
- 证据状态与限制：`PARTIALLY_VERIFIED`。文件大小与 SHA-256 已在 GUI 注册校验中核实，浏览器交互界面未纳入自动化回归。

## 4. 外部资产、宿主机文件与原厂固件基准

下表汇总非 Git 子模块托管的外部发布包、宿主机字体、原厂固件、预编译模拟器二进制以及 GUI 离线负载的精确大小与 SHA-256。

| 资产名称 | 角色标识 | 路径 | 大小（字节） | SHA-256 | 许可证与分发状态 |
|---|---|---|---|---|---|
| `NikonFirmwarePatch-v0.5.1-toolkit.zip` | `firmware_patch_toolkit` | `build/inputs/NikonFirmwarePatch-v0.5.1-toolkit.zip` | 882762 | `671121880acbd42d21aa1deb967e616b36cfae842d137e9df2b8e4ef51d8b979` | GPL-3.0-only，`REDISTRIBUTABLE_WITH_CONDITIONS` |
| `NikonFirmwarePatch-v0.5.1-F-LUT.zip` | `gui_companion_asset` | `build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip` | 1586899 | `a88ecb13365f6c16b777d755e80a4ce7e1dcd8ee0de2351329a5afdb005eed92` | GPL-3.0-only，`REDISTRIBUTABLE_WITH_CONDITIONS` |
| `msyh.ttc` | `fenestra_stage3_font` | `/mnt/c/Windows/Fonts/msyh.ttc` | 19704352 | `d79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f` | 微软专有字体（仅作宿主机构建输入），`INTERNAL_ONLY` |
| `Z_8_0311.bin` | `stock_firmware_package` | `z8-qemu/.local/firmware/Z_8_0311.bin` | 99051117 | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` | Nikon 专有原厂更新包，`INTERNAL_ONLY` |
| `stock_main.bi` | `stock_main_image` | `build/inputs/stock_main.bi` | 81807709 | `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853` | Nikon 专有解包 MAIN 镜像，`INTERNAL_ONLY` |
| `qemu-system-aarch64` | `qemu_system_emulator_binary` | `z8-qemu/.local/build/qemu-system-aarch64` | 126141800 | `0d388fde88cd6a8684ad6c5ad353f8ff3e5c6091529456161d1936f9c92f0c22` | GPL-2.0-or-later，`INTERNAL_ONLY` |
| `Nikon-Slot-Manager.html` | `gui_companion_webapp` | `refs/nikon-slot-manager/Nikon-Slot-Manager.html` | 507419 | `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07` | MIT，`REDISTRIBUTABLE` |
| `LUT-to-NP3.html` | `gui_companion_webapp` | `refs/lut-to-np3/LUT-to-NP3.html` | 11938038 | `09366200cd875f633b4f447ce10196eb3838c644c093adef179a53723c74822b` | 无仓库许可授予，`PERMISSION_REQUIRED` |

说明：除上表所列资产外，`nikon-fw-key-tool` 密钥恢复步骤还会读取 `z8-qemu/.local/firmware/` 下的 `Z_6_0380.bin`、`Z7_2_0170.bin` 与 `Z_50_0260.bin`；这三份原厂文件仅在本地恢复 XOR 密钥表时使用，不进入任何分发资产。

## 5. 上游依赖关系图与架构边界

ModFusion Next 严格区分源码或嵌入继承关系与实际二进制转换顺序，不在源码继承链上强行串联二进制构建步骤。各上游之间的核心依赖方向如下：

1. `fenestra_z8` 直接以原厂 `Z_8_0311.bin` 为输入构建不可变中间底座 `fenestra_base_main`（Build ID `0xB5D0BEF5`），同时消费 `z8_qemu_ycx81` 的 4 个脚本与宿主机字体 `msyh.ttc`。
2. `fenestra_z8` 在 Stage 0 阶段嵌入了 `nikon_firmware_patch` v0.5.1 的重定位单元包 `v050_bundle.bin`。因此 `fenestra_z8` 持有对 `nikon_firmware_patch` 的 4 条 `EMBEDDED_CAPABILITY_DEPENDENCY` 边与 1 条 `VERSION_CONSTRAINT` 边。
3. `nikon_firmware_patch` 独立读取 `Z_8_0311.bin` 与 `NikonFirmwarePatch-v0.5.1-toolkit.zip`，提供能力声明与 1,323 位点零缺口覆盖审计；在 `fenestra_z8` r32 底座激活时跳过独立写盘并保留来源追溯记录。
4. `z8_single_point_subject_detection`、`z8_card_wav` 与 `expeed7_models` 均以原厂 C 3.11 镜像或更新包为前镜像参照系生成修改集合，随后在整合层与规划层统一基于 `fenestra_base_main` 完成重定位、冲突裁决、跳板串联与补丁写入。
5. `z8_qemu` 作为外部仿真验证器消费最终产物并在隔离临时卡镜像上运行 `V3` 非 UI 冒烟探针，不修改构建输入也不参与补丁生成。
