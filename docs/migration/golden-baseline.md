# 旧架构行为基线（Golden Baseline）

日期：2026-12-18。采集分支：`feat/modfusion-next`（未修改任何旧版 `src/z8aio/` 代码，基线提交 `f60756c329eebe0db6d43550fe9538a4cfb8b297`）。

本文件记录迁移前在隔离 worktree（`.worktrees/modfusion-next`）中运行旧版 `z8aio.compose.compose()` 复现得到的两份冻结基准产物，作为 ModFusion Next 全过程差分回归的只读参照。两份产物输出在 `build/golden-baseline/default/` 与 `build/golden-baseline/base-nomodels/`，禁止在后续迁移步骤中覆盖。

## 1. 输入原厂固件与身份

| 文件 | 角色 | 大小（字节） | SHA-256 |
|---|---|---|---|
| `z8-qemu/.local/firmware/Z_8_0311.bin` | Nikon Z8 原厂 C 3.11 升级包 | 99,051,117 | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` |
| `build/inputs/stock_main.bi` | 从原厂包 EG 模块解包得到的 stock MAIN | 81,807,709 | `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853` |

原厂 Firmware Profile 标识为 `nikon-z8-c3.11-stock`，架构为 AArch64，MAIN 虚拟地址基址 `VA_BASE = 0x40160000`（`file_offset = VA - 0x40160000`）。

## 2. 锁定上游与工具链

| 上游仓库 | 锁定提交 SHA | 引用 |
|---|---|---|
| `refs/fenestra-z8` | `c027a6b64e8c37a64be4e6976674aace52ad90f4` | `tag v71.7-r32` |
| `refs/NikonFirmwarePatch` | `25fefa1e17f321ee285bea77b3c54427f9912e4b` | `tag v0.5.1` |
| `refs/z8-single-point-subject-detection` | `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0` | `tag v36-lite` |
| `refs/z8-card-wav` | `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6` | `tag v0.1.1` |
| `refs/expeed7-models` | `ba7270a658793eb3cb0d1136e5aa2241d54ccb0c` | `main` |
| `refs/z8-qemu-ycx81` | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | `main` |
| `nikon-fw-key-tool` | `33426e892afd329a3b366b73776bcf53b9ac4ee8` | `main` |
| `z8-qemu` | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` | `feature/experimental-grown-main` |
| `refs/nikon-slot-manager` | `c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b` | `main` |
| `refs/lut-to-np3` | `1c9efdca1eb596d38611e7e1428cc2de9b9905ba` | `main` |

外部 Release 与宿主机资产：

- `build/inputs/NikonFirmwarePatch-v0.5.1-toolkit.zip`（882,762 B，SHA-256 `671121880acbd42d21aa1deb967e616b36cfae842d137e9df2b8e4ef51d8b979`）。
- `build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip`（1,586,899 B，SHA-256 `a88ecb13365f6c16b777d755e80a4ce7e1dcd8ee0de2351329a5afdb005eed92`）。
- 宿主机字体 `/mnt/c/Windows/Fonts/msyh.ttc`（19,704,352 B，SHA-256 `d79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f`）。

工具链：Python 3.12.13（`uv 0.14.0`）、`tools/llvm-18.1.8-noble`、`tools/llvm-19.1.7`、`tools/llvm-21.1.8-ubuntu`、`capstone 5.0.9`、`keystone-engine 0.9.2`、`unicorn 2.1.4`、`numpy 2.5.5`、`fonttools 4.69.1`。

## 3. 中间产物与复现说明

| 中间产物 | 大小（字节） | SHA-256 | 说明 |
|---|---|---|---|
| `build/base-r32/main.main` | 81,807,709 | `4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d` | Fenestra V71.7-r32 底座 MAIN（Build ID `0xB5D0BEF5`，Stage 0/1/2 哈希见 `reconstruction-v71r7-nofenestra.json`） |
| `build/base-r32/Z_8_0417.bin` | 99,051,117 | `a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a` | Fenestra V71.7-r32 底座升级包 |
| `build/cardwav-ref/Z_8_0423.bin` | 99,099,685 | `ac82342b4fc8762cba87e7343f089c5c8c1073fc4f1ed501ddefb76b26bb7d99` | 本次在 worktree 内调用 `refs/z8-card-wav` 实时构建并校验 |

说明：沙箱环境无法直接读取 Windows 宿主机字体 `/mnt/c/Windows/Fonts/msyh.ttc`，因此本次基线采集复制了经完整哈希核验的 `build/base-r32/{main.main,Z_8_0417.bin,reconstruction-v71r7-nofenestra.json}` 到 worktree 本地缓存并通过 `reproduce_base()` 的双向 SHA-256 门禁校验；`z8-card-wav`、`spaf`、`expeed7-models` 与全部整合合成均在 worktree 内现场执行。全部 10 个子模块执行后 `git status --porcelain` 均为空。

## 4. 最终基线产物（两份配置）

### 4.1 默认推荐组合（`version="05.01.p1"`, `include_models=True`）

配置：`700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2`。

| 产物 | 大小（字节） | SHA-256 | Build ID |
|---|---|---|---|
| `build/golden-baseline/default/main.main` | 81,856,277 | `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6` | `0xF9CAEA98` |
| `build/golden-baseline/default/Z_8_AIO_0501p1.bin` | 99,099,685 | `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e` | `0xF9CAEA98` |

写入统计：applied 108 条（`cardwav` 29、`spaf` 49、`z8aio/chain` 2、`z8aio/cwburst` 8、`z8aio/identity` 5、`z8aio/liveguard` 2、`z8aio/nraw` 2、`z8aio/pcnnp` 5、`z8aio/qdata` 2、`z8aio/spaf_defaults` 4），skipped 51 条（`cardwav` 6、`spaf` 45），idempotent 10 条（`cardwav` 4、`spaf` 6）。

### 4.2 无模型基础版（`version="05.01.p1"`, `include_models=False`）

| 产物 | 大小（字节） | SHA-256 | Build ID |
|---|---|---|---|
| `build/golden-baseline/base-nomodels/main.main` | 81,856,277 | `6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b` | `0x97D1176C` |
| `build/golden-baseline/base-nomodels/Z_8_AIO_0501p1.bin` | 99,099,685 | `e6418c5c65f67075faa2a0b4a8d428bac42c2d544d007e1dd39448630cfb94de` | `0x97D1176C` |

写入统计：applied 101 条（相对默认版减少 5 条 PCNNP 与 2 条 QData 写入），skipped 51 条，idempotent 10 条。

## 5. 关键 Hook、Trampoline 与资源布局

| 项 | 地址 / 区间（VA） | 文件偏移 | 大小 / 说明 |
|---|---|---|---|
| `spaf` `core_lite` | `0x40A32000..0x40A32610` | `0x8D2000` | 1,552 B，文本链入口 `0x40A32040` |
| `spaf` `arena_v35` | `0x40A33000..0x40A34DB0` | `0x8D3000` | 7,600 B，保存桩作废位点 `0x40A33424`（`0x94178440 -> 0xAA1F03E0`） |
| `text_chain` 解栈跳板 | `0x40A35000..0x40A35020` | `0x8D5000` | 32 B，链首 `0x4032E130 -> 0x44F6D0F8 -> 0x40A32040 -> 0x40A35000 -> 0x401EC618` |
| `nraw` 跳板 | `0x40A36000..0x40A36028` | `0x8D6000` | 40 B，挂钩 `0x40F3D814` |
| `liveguard` 跳板 | `0x40A37000..0x40A37024` | `0x8D7000` | 36 B，挂钩 `0x44F6C330` |
| `spaf_defaults` 跳板 | `0x40A38000..0x40A380C0` | `0x8D8000` | 192 B（3×64 B），挂钩 `0x40F411E8`、`0x40F413B0`、`0x40F41468` |
| `cwburst` 跳板 | `0x40A38200..0x40A382C0` | `0x8D8200` | 192 B（A/B/C 三段），挂钩 `0x44F6C3D8`、`0x44F6C44C`、`0x40F9D06C`，恢复 `0x44F6C454` 与 `0x40F9D00C` |
| `card-wav` 追加表与单元 | `0x44F64960..0x44F70715` | `0x4E04960` | 延长 MAIN 48,568 B，代码单元起点 `0x44F6C000` |
| 字符串 ID 分配 | `spaf`: `0xFAD`；`card-wav`: `0xFAE..0xFC2` | 不适用 | 共 22 个新 ID，全部落于 `<= 0xFFF` 安全槽位 |
| 启动拷贝终点 | `0x41184D8C` 编码值 `0x40C00000` | `0x1024D8C` | 覆盖全部零区单元与 5 组跳板 |
| RAM 别名窗口 | `[0x4B13000, 0x4DC0000)` -> `0xA02808000` | 同左 | 整合代码与跳板零落入，跨层引用 `cross_refs = []` |

## 6. 已有验证状态与边界

- 历史静态构建与 `z8-qemu` 自动化冒烟（`QEMU-S1` 到 `QEMU-S3c`）：已在旧架构 `0xF9CAEA98` 上通过。
- 历史真机验证：用户于 2026-12-15 在 Nikon Z8 上对 `0xF9CAEA98` 按阶段签收，但并非严谨全覆盖测试（D8 场景 4 未通过，HIF 颗粒/HDF 与 JPEG 连拍 HDF 存在已知限制）。
- 本次基线采集仅执行离线构建复现（`VERIFIED` 离线复现），未执行真机刷写（`V5` 为 `NOT_TESTED`）。
