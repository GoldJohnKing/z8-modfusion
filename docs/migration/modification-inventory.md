# ModFusion Next 修改点全集清查清单（Modification Inventory）

本文档对应 Master Prompt §2.3，依据工作区 `/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/.worktrees/modfusion-next`（分支 `feat/modfusion-next`）内的真实二进制镜像、构建回执、上游数据文件、反汇编结果与旧版合成代码程序化提取整理而成，系统登记所有独立修改组与关键修改位点。

基线与地址约定如下：

1. 原厂输入基准（Profile `nikon-z8-c3.11-stock`）：升级包 `z8-qemu/.local/firmware/Z_8_0311.bin`（`99,051,117` B，SHA-256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`），解包所得 MAIN 镜像 `build/inputs/stock_main.bi`（`81,807,709` B，SHA-256 `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`）。
2. 中间底座基准（Profile `nikon-z8-c3.11-fenestra-r32`）：`build/base-r32/main.main`（`81,807,709` B，SHA-256 `4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d`，Build ID `0xB5D0BEF5`，运行身份 `04.17.p0`）与 `build/base-r32/Z_8_0417.bin`（`99,051,117` B，SHA-256 `a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a`）。
3. 最终 Golden Baseline 参照：默认推荐组合 Build ID `0xF9CAEA98`（`main.main` `81,856,277` B，SHA-256 `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6`；升级包 `Z_8_AIO_0501p1.bin` `99,099,685` B，SHA-256 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`）与无模型基础版 Build ID `0x97D1176C`（`main.main` SHA-256 `6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b`）。
4. 显式地址换算公式：在 MAIN 镜像内，`VA = file_offset + 0x40160000`，即 `file_offset = VA - 0x40160000`；其中 `card-wav` 尾部追加区文件偏移 `[0x4E04960, 0x4E10715)` 对应 VA `[0x44F64960, 0x44F70715)`。RAM 初始化数据别名窗口为文件偏移 `[0x4B13000, 0x4DC0000)`，运行时映射至 40 位 DRAM 地址起点 `0xA02808000`（`ram_va = file_offset - 0x4B13000 + 0xA02808000`）。
5. 操作类型记法：由于当前工作区分支处于 Phase 3 v0.1.0 过渡骨架阶段（`framework/modification/operations.py` 仅定义 11 种枚举），下文同时列出当前已有操作名与 `2026-12-18-modfusion-next-design.md` §3.2 #8 规定的目标 18 种规范操作类型（`Legacy / Next`）。
6. 证据状态记法：统一采用 Master Prompt §1.6 规范 8 值：`VERIFIED`、`PARTIALLY_VERIFIED`、`INFERRED`、`UNKNOWN`、`UNSUPPORTED`、`BLOCKED`、`NOT_TESTED`、`INVALID`。

---

## 1. 修改组总览与分层构成

ModFusion Next 将全部修改按来源类别 `source_type` 分为三大类共 14 个独立修改组，覆盖基线与叠加层的全部写入字节，确保 Golden Baseline `0xF9CAEA98`（`applied 108` 条、`skipped 51` 条、`idempotent 10` 条，相对 `base_main` 与 `tail +48,568 B`）与 `0x97D1176C`（`applied 101` 条）零字节偏差。

| 组序号 | 组标识 | 功能 Feature | 来源类别 | 来源上游与锁定提交 | 旧版实现路径 | 适用 Profile | 规则统计 / 字节规模 | 证据状态 | 目标 Next 归属 |
|---|---|---|---|---|---|---|---|---|---|
| G01 | `base.fenestra_r32` | `fenestra.pure_el1` | `UPSTREAM_DERIVED` | `refs/fenestra-z8` (`c027a6b64e8c37a64be4e6976674aace52ad90f4`, tag `v71.7-r32`) | `src/z8aio/base.py` | `nikon-z8-c3.11-stock -> nikon-z8-c3.11-fenestra-r32` | 对原厂 775 区间 / 2,302,839 B；对 r31 133 区间 / 614,471 B；95 Stage 1 Hooks；8 ELF 段；12 RAM 初始化补丁；3 特例位点 | `PARTIALLY_VERIFIED` | `adapters/fenestra_z8/` |
| G02 | `embedded.nfp_v051` | `nfp.video_recording` / `nfp.log_colour` / `nfp.still_photo_tools` / `nfp.raw_precapture` | `UPSTREAM_DERIVED` | `refs/NikonFirmwarePatch` (`25fefa1e17f321ee285bea77b3c54427f9912e4b`, tag `v0.5.1`) + `toolkit.zip` (`67112188...`) | `src/z8aio/harvest/nfp.py` | `nikon-z8-c3.11-fenestra-r32`（内嵌免重复） / `nikon-z8-c3.11-stock` | 20 编译单元（216,341 B，10 原位 + 10 重定位）；1,323 配方位点（1,312 覆盖 / 11 NFP noop / 0 缺口 / 275 重定位分叉） | `VERIFIED` | `adapters/nikon_firmware_patch/` |
| G03 | `overlay.spaf_v36lite` | `spaf.single_point_subject_detection` | `UPSTREAM_DERIVED` | `refs/z8-single-point-subject-detection` (`f1f6ac97fc7eff3b04bfbce72c23597a351f88f0`, tag `v36-lite`) | `src/z8aio/harvest/spaf.py`、`menus.py`、`relocate.py`、`audit/stringids.py` | `nikon-z8-c3.11-fenestra-r32`（`stock` 需适配） | 39 spans + 26 patches + 33 hooks + 2 单元（9,152 B）；18 处 `id:3137` 触点；实际落地 49、跳过 45、幂等 6 | `PARTIALLY_VERIFIED` | `adapters/spaf/` |
| G04 | `overlay.card_wav_v011` | `card_wav.custom_shutter_sound` | `UPSTREAM_DERIVED` | `refs/z8-card-wav` (`2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6`, tag `v0.1.1`) | `src/z8aio/harvest/cardwav.py` | `nikon-z8-c3.11-fenestra-r32`（`stock` 标 `NEEDS_ADAPTATION`） | 37 `in_main` + 2 `appended`（+48,568 B）；6 处标签 ID 触点；实际落地 29、跳过 6、幂等 4 | `PARTIALLY_VERIFIED` | `adapters/card_wav/` |
| G05 | `provider.expeed7_models` | `models.subject_detection` | `UPSTREAM_DERIVED` | `refs/expeed7-models` (`ba7270a658793eb3cb0d1136e5aa2241d54ccb0c`, `main`) | `src/z8aio/{pcnnp,qdata,models}.py` | `nikon-z8-c3.11-fenestra-r32` / `stock`（默认等长覆盖 7 类） | 7 类（5 PCNNP IPU + 2 QData NeuPro-S），15 修改版文件，默认落地 7 条（`total 8,808,036 B` 等长载荷） | `PARTIALLY_VERIFIED` | `adapters/providers/expeed7_models.py` |
| G06 | `int.spaf_relocation` | `integration.spaf_relocation` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/relocate.py`、`audit/windows.py` | `nikon-z8-c3.11-fenestra-r32` | 迁入 `[0x40A32000, 0x40A34DB0)`（`core` 0 内部改写 + `arena` 40 字重编码 + 33 hooks + 2 spans + 3 patches 外链重编码） | `VERIFIED` | `integration/composers/spaf_relocation.py` |
| G07 | `int.spaf_menu_filter` | `integration.spaf_menu_filter` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/menus.py` | `nikon-z8-c3.11-fenestra-r32` | 校验 2 菜单入口 + 8 资产零冲突；剔除 32 直通钩；保留 `0x4032E130` 与 `Language35` `0x4327C6B8` | `VERIFIED` | `integration/composers/spaf_menu_filter.py` |
| G08 | `int.extbank_persistence` | `integration.extbank_persistence` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/extbank.py` | `nikon-z8-c3.11-fenestra-r32` | 剔除 4 条 `carrier_*`（DS `0x0200054B`/`0x02001D76`）+ 作废 `0x40A33424`（`mov x0, xzr`） | `PARTIALLY_VERIFIED` | `integration/composers/extbank_persistence.py` |
| G09 | `int.text_resolver_chain` | `integration.text_resolver_chain` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/chain.py` | `nikon-z8-c3.11-fenestra-r32` | 1 链首 `0x4032E130` + 1 跳板 `0x40A35000` (32 B) + 2 落空改写 + `0xFAD`/`[0xFAE, 0xFC3)` 共 24 触点迁移 | `VERIFIED` | `integration/composers/text_chain.py` |
| G10 | `int.nraw_equivalent_hook` | `integration.nraw_equivalent_hook` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/nraw.py` | `nikon-z8-c3.11-fenestra-r32` | 1 钩 `0x40F3D814` + 1 跳板 `0x40A36000` (40 B，拷贝自底座 `0x40951510`) | `VERIFIED` | `integration/composers/nraw_hook.py` |
| G11 | `int.liveguard` | `integration.liveguard` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/liveguard.py` | `nikon-z8-c3.11-fenestra-r32` | 1 钩 `0x44F6C330` + 1 跳板 `0x40A37000` (36 B，调用 Fenestra `runtime()`/`wanted()`) | `PARTIALLY_VERIFIED` | `integration/composers/liveguard.py` |
| G12 | `int.cwburst` | `integration.cwburst` | `INTEGRATION_DERIVED` | ModFusion 自研整合 | `src/z8aio/cwburst.py` | `nikon-z8-c3.11-fenestra-r32` | 5 补丁字（含还原 `0x40F9D00C`、改挂 `0x40F9D06C`、恢复 `0x44F6C454`）+ 3 跳板 `0x40A38200..0x40A382C0` (44+44+56 B) | `PARTIALLY_VERIFIED` | `integration/composers/cwburst.py` |
| G13 | `native.spaf_defaults` | `native.spaf_defaults` | `MODFUSION_NATIVE` | ModFusion 原生 | `src/z8aio/spaf_defaults.py` | `nikon-z8-c3.11-fenestra-r32` | 3 钩（`0x40F411E8`/`3B0`/`468`）+ 192 B（3×64 B）跳板 `0x40A38000` + `'ZAF2'` `0x5FF`/`0x6F1` | `VERIFIED` | `features/native/spaf_defaults/` |
| G14 | `native.identity` | `native.identity` | `MODFUSION_NATIVE` | ModFusion 原生 | `src/z8aio/identity.py`、`envelope.py` | `nikon-z8-c3.11-fenestra-r32` / `stock` | 5 终写位点 + 1 CRC16 邻域守恒 `0x410129D0` + 容器模块名 `eg2070_<ver>.bi` | `VERIFIED` | `features/native/identity/` |

---

## 2. Fenestra V71.7-r32 底座修改盘点（G01）

### 2.1 全镜像差分汇总与多阶段构件

`fenestra-z8` V71.7-r32（提交 `c027a6b6`）通过 `research/z8-live/from-stock-v71r7/build.py --variant nofenestra` 直接以原厂 `Z_8_0311.bin` 构建出纯 EL1、无外部 `.wlm`/`.fbin` 依赖的 `fenestra_base_main`：

1. 相对原厂 `stock_main.bi`（`81,807,709` B）总差异：`2,302,839` 字节，划分为 `485,917` 段连续写入（当间隔不超过 `256` 字节合并时为 `775` 个区间）。底座总长度保持 `81,807,709` B 不变。
2. 相对上一历史底座 `fenestra r31`（`34ab1a4d...`，Build ID `0xB99C5FF2`）差异：`614,471` 字节，合并（间隔 `<= 256` B）共 `133` 个区间（r31 相对原厂改而 r32 恢复 `54,407` B；仅 r32 改动 `84,209` B；两版均改但内容不同 `475,855` B）。133 个区间分布为：回放界面段 6 个（30,059 B）、快门音适配器段 6 个（306 B）、显示库 2 个（152 B）、扩展菜单段 2 个（195,205 B）、Live 主段 1 个（108,845 B）、`.live_extra` 1 个（3,528 B）、照片 LUT 菜单段 9 个（6,567 B）、胶片模拟段 1 个（163,392 B）、LUT 引擎段 30 个（9,706 B）、散落钩子与 NFP/身份位 73 个（2,162 B）、XM6 DSP ELF 固件区 2 个（158,838 B）。
3. 阶段构建 SHA-256 链（来自 `reconstruction-v71r7-nofenestra.json` 与 `stage1-build.json`）：
   - Stage 0（`V36..V71` 底层 + 槽位 + 竖屏 + Pool #6 + C64 UI + 重定位 NFP v0.5.1 + XM6 DSP）：`32a10140b19978c52299375459222c8bd7eccc50d5f1fada224f19299633f08f`。
   - Stage 1（65 个 EL1 单元编译链接：60 标量 + 5 NEON，产出 `changed_bytes_vs_stage0 = 510,115` B，`unexplained_bytes = 0`）：`858634e1be8dbee85e08d43e096834d7326fa9d4f4ce70c4aa83792ca84a7cad`（Stage 1 独立 Build ID `0xB9776F56`）。
   - Stage 2（PortraitPB 竖屏回放）：`cd4d60db7fbb20f2ab9877fb54bffc301f0a1bb3b99c60a48ae9fc3d7f1388aa`。
   - Stage 3（FontCJK-ZhUI + `msyh.ttc` + 身份 `04.17.p0`）：`4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d`（Build ID `0xB5D0BEF5`）。
   - Stage 4（容器重封 `Z_8_0417.bin`）：`a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a`。

### 2.2 Fenestra r32 相对原厂 25 个最大合并差异区间与 8 个 Stage 1 ELF 段

下表列出对 `stock_main.bi` 按 `gap <= 256` 合并的 775 个差异区间中最大的前 25 个区间（`diff_bytes` 合计覆盖底座绝大多数注入数据），并标明所属阶段与与叠加层关系：

| Modification ID | 区间偏移 (`file_offset`) | 目标 VA 区间 (`offset + 0x40160000`) | 跨度 (B) | 实改字节 (B) | 内容与用途 | 与其他层冲突或关系 | 证据状态 | 目标 Next ID |
|---|---|---|---|---|---|---|---|---|
| `fenestra.diff.iv01` | `0x766000..0x7f1538` | `0x408C6000..0x40951538` | 570,680 | 457,563 | Stage 3 FontCJK (`cjk_ext_1.hif`) + Stage 0 N-RAW 处理函数 `0x40951510` (40 B) | `nraw` 由此处拷贝处理器；Q3 Stash RAM 已避至 `0x40952000` | `VERIFIED` | `fenestra.stage3.cjk_font1` |
| `fenestra.diff.iv02` | `0xA2A000..0xA9FF6D` | `0x40B8A000..0x40BFFF6D` | 483,181 | 388,241 | Stage 3 FontCJK (`cjk_ext_2.hif`) 汉字字库尾部数据 | Stage 0 已通过 Region C 重定位清出此区 | `VERIFIED` | `fenestra.stage3.cjk_font2` |
| `fenestra.diff.iv03` | `0x91C004..0x98E4B0` | `0x40A7C004..0x40AEE4B0` | 468,140 | 301,848 | Stage 0 NFP `prores`/`opengate` 扩展数据与资源区 | 无叠加层写入交叠 | `VERIFIED` | `fenestra.stage0.nfp_ext_tables` |
| `fenestra.diff.iv04` | `0x50000..0x7FF8C` | `0x401B0000..0x401DFF8C` | 196,492 | 162,297 | Stage 1 `.ext_menu` 段 (`0x401B0000..0x401DFF90`, 196,496 B, free 8,304 B, sha `7e67c744...`) | 与 SPAF 原 `core_lite`/`arena_v35` 原窗 `[0x401A0000, 0x401E6000)` 冲突 -> `spaf_relocation` 迁出 | `VERIFIED` | `fenestra.stage1.ext_menu` |
| `fenestra.diff.iv05` | `0x8F0000..0x91B0CD` | `0x40A50000..0x40A7B0CD` | 176,333 | 96,488 | Stage 0/3 C64 菜单数据与 NFP 相关数据表 | 位于 SPAF 目标窗上界 `0x40A40F00` 之上，无交叠 | `VERIFIED` | `fenestra.stage0.c64_tables` |
| `fenestra.diff.iv06` | `0x850000..0x877EE0` | `0x409B0000..0x409D7EE0` | 163,552 | 148,494 | Stage 1 `.filmsim` 段 (`0x409B0000`, 163,552 B, free 288 B, sha `d21cbbe7...`) | 胶片模拟与异步 HDF；无交叠 | `VERIFIED` | `fenestra.stage1.filmsim` |
| `fenestra.diff.iv07` | `0x159EB40..0x15C5BBD` | `0x416FEB40..0x41725BBD` | 159,869 | 148,295 | Stage 0 XM6 DSP Coexist ELF 二进制覆盖区（含 HIF10 等更新） | 不在 ARM64 叠加层区 | `VERIFIED` | `fenestra.stage0.xm6_dsp` |
| `fenestra.diff.iv08` | `0x9C0001..0x9E498C` | `0x40B20001..0x40B4498C` | 149,899 | 40,254 | Stage 0 扩展菜单目录、C64/LUT 页面元数据 | 无交叠 | `VERIFIED` | `fenestra.stage0.ui_catalog` |
| `fenestra.diff.iv09` | `0x830000..0x84FE68` | `0x40990000..0x409AFE68` | 130,664 | 117,564 | 内嵌 NFP `pixelshift.bin` 单元（未重定位原位，`sha 20f2aba1...`） | 嵌入式 NFP `nfp.still_photo_tools` | `VERIFIED` | `fenestra.embedded_nfp.pixelshift` |
| `fenestra.diff.iv10` | `0x82000..0x9C2B5` | `0x401E2000..0x401FC2B5` | 107,189 | 95,095 | Stage 1 `.text` (102,836 B, sha `40b370ec...`) + `.rodata` (`0x401FB1B8`, 4,376 B, sha `5c986090...`) | 含文本链处理器 `0x401EC618` 与 `live_review_pop` `0x401E2784`；与 SPAF 原 `arena` `[0x401E4000, ...)` 重叠 | `VERIFIED` | `fenestra.stage1.primary` |
| `fenestra.diff.iv11` | `0xA10201..0xA29459` | `0x40B70201..0x40B89459` | 103,000 | 32,933 | Stage 0 C64 数据与图片控制槽存储数据库 (`0x40B70000..0x40B8A000`) | 促使 NFP Region A/B 迁出此区 | `VERIFIED` | `fenestra.stage0.c64_bank` |
| `fenestra.diff.iv12` | `0x87B000..0x88A319` | `0x409DB000..0x409EA319` | 62,233 | 55,673 | Stage 1 `.v71r7_lut_core` 段 (`0x409DB000`, 62,236 B, free 7,396 B, sha `b97ab23b...`) | 含 Layer0/Power 钩目标 | `VERIFIED` | `fenestra.stage1.lut_core` |
| `fenestra.diff.iv13` | `0x820F00..0x82E089` | `0x40980F00..0x4098E089` | 53,641 | 41,631 | Stage 1 `.v71r7_lut_menu` 段 (`0x40981000`, 53,392 B, free 8,048 B, sha `db92181c...`) | LUT 照片菜单（Page `0x5D6`） | `VERIFIED` | `fenestra.stage1.lut_menu` |
| `fenestra.diff.iv14` | `0x890000..0x89847C` | `0x409F0000..0x409F847C` | 33,916 | 30,967 | 内嵌 NFP `precapture.bin` 单元（33,917 B，尾零未计入连续运行差） | 嵌入式 NFP `nfp.raw_precapture` | `VERIFIED` | `fenestra.embedded_nfp.precapture` |
| `fenestra.diff.iv15` | `0x36000..0x3E13C` | `0x40196000..0x4019E13C` | 33,084 | 28,692 | Stage 2 PortraitPB 竖屏回放扩展代码与布局 | r32 Stage 2 输出，无叠加层冲突 | `VERIFIED` | `fenestra.stage2.portrait_pb` |
| `fenestra.diff.iv16` | `0x4D574A8..0x4D5EF41` | `0x44EB74A8..0x44EBEF41` | 31,385 | 5,216 | Stage 0 照片/视频扩展项与描述符补丁区 | 位于 RAM 初始化别名区之外 | `VERIFIED` | `fenestra.stage0.descriptors` |
| `fenestra.diff.iv17` | `0xA05E00..0xA0A93D` | `0x40B65E00..0x40B6A93D` | 19,261 | 9,265 | Stage 0 NFP 与扩展菜单辅助表 | 无交叠 | `VERIFIED` | `fenestra.stage0.ext_tables` |
| `fenestra.diff.iv18` | `0x800000..0x8048B9` | `0x40960000..0x409648B9` | 18,617 | 16,251 | 内嵌 NFP `opengate.bin` 主单元（32,576 B 首部强改动区，含 Q3 表） | 嵌入式 NFP `nfp.video_recording` | `VERIFIED` | `fenestra.embedded_nfp.opengate` |
| `fenestra.diff.iv19` | `0x3F020..0x42E50` | `0x4019F020..0x401A2E50` | 15,920 | 13,272 | Stage 1 `.live_shutter` (`0x4019F020`, 3,872 B, sha `025cba77...`) + 显示库（含 `0x401A0100`） | `liveguard` 调用 `0x4019F020`/`0x4019FB10`；与 SPAF 原 `0x401A0000` 冲突 | `VERIFIED` | `fenestra.stage1.shutter_display` |
| `fenestra.diff.iv20` | `0x38F641C..0x38FA1D1` | `0x43A5641C..0x43A5A1D1` | 15,797 | 2,019 | Stage 0/1 菜单项文本与属性补丁区 | 无交叠 | `VERIFIED` | `fenestra.stage0.menu_attrs` |
| `fenestra.diff.iv21` | `0x8C0000..0x8C399A` | `0x40A20000..0x40A2399A` | 14,746 | 14,152 | Stage 0 内部辅助代码与 NFP 表（`0x40A20000..0x40A2399A`） | 低于 SPAF 窗口起点 `0x40A32000` | `VERIFIED` | `fenestra.stage0.aux_code` |
| `fenestra.diff.iv22` | `0x8A2000..0x8A5246` | `0x40A02000..0x40A05246` | 12,870 | 11,647 | Stage 0/3 NFP 与扩展数据区 | 无交叠 | `VERIFIED` | `fenestra.stage0.aux_data` |
| `fenestra.diff.iv23` | `0x995008..0x996FE2` | `0x40AF5008..0x40AF6FE2` | 8,154 | 2,944 | Stage 0 重定位 Region C 边界区 | 无交叠 | `VERIFIED` | `fenestra.stage0.region_c` |
| `fenestra.diff.iv24` | `0x998000..0x999E06` | `0x40AF8000..0x40AF9E06` | 7,686 | 4,277 | 内嵌 NFP Region A（重定位后的 `heif-*` 单元 `0x40AF8000..0x40AFA000`） | 无交叠 | `VERIFIED` | `fenestra.embedded_nfp.region_a` |
| `fenestra.diff.iv25` | `0x8B2004..0x8B3CA2` | `0x40A12004..0x40A13CA2` | 7,326 | 2,654 | 内嵌 NFP `h265.bin` 邻近扩展表 | 无交叠 | `VERIFIED` | `fenestra.embedded_nfp.h265_ext` |

其余 `750` 个合并区间为 Stage 0/1 钩子位（4/8 B）、`.live_extra` 段（`0x401FD218`, `3,300` B, free `260` B, sha `fe76cf85...`）、12 项 RAM 菜单初始化补丁、语言目录项与身份位点，全部被纳入 Next `ConflictDetector` 基线占用图。

### 2.3 Stage 1 的 95 个钩子（含 r32 新增 13 处与 2 处 `sq_motion` 钩子）、12 个 RAM 初始化补丁与 4 个关键特例位点

1. Stage 1 全部 95 个钩子（来自 `r32_receipts/stage1-ranges.json`，涵盖 1,006 个导出符号）按 9 个分组统计：
   - `live_v37`（16 处）：`0x4032E130` (`B -> live_ui_menu_text @ 0x401EC618`)、`0x40D60EC8` (`B -> live_ui_system_dispatch @ 0x401EC6BC`)、`0x40FDC9C8` (`live_press_entry`)、`0x40E90838` (`live_irq_entry`)、`0x40C26804` (`live_start_entry`)、`0x40C26818` (`live_stop_entry`)、`0x40C26828` (`live_hold_entry`)、`0x40E8B328` (`live_pool_wrap`)、`0x408B7C1C` (`live_closed_entry`)、`0x406CD6A0` (`live_finalize_wrap`)、`0x406CD75C` (`live_event_wrap`)、`0x40EA3638` (`live_writer_wrap`)、`0x406CD468` (`live_open_wrap`)、`0x402F2D58` (`live_w5_bringup_entry`)、`0x40F9CB64` (`live_shutter_entry`)、`0x4086BD9C` (`live_dcf_dir_filter`)。
   - `compose_live`（4 处）：`0x40F6CFF0` (`live_shutter_prepare_entry`)、`0x40F6E174` (`live_shutter_fire_entry`)、`0x40E30E3C` (`B -> live_shutter_dispatch @ 0x4019F790`，与 `liveguard` 关联)、`0x401A0100` (`PTR64 -> live_ui_evf_submit @ 0x401FDE9C`)。
   - `review_deferral`（1 处）：`0x40407F84` (`BL -> live_review_pop @ 0x401E2784`)。
   - `duplex_shutter`（11 处）：`0x40E34EB0` (`live_shutter_status`)、`0x40E34FF4` (`live_shutter_open`)、`0x40E35060` (`live_shutter_volume`)、`0x40E35138` (`live_shutter_buffer`)、`0x40E351FC` (`live_shutter_go`)、`0x40E3535C` (`live_shutter_stop`)、`0x40E3527C` (`live_shutter_failure`)、`0x40E3539C` 与 `0x40E35540` (`live_shutter_cleanup`)、`0x40E355E4` (`live_shutter_request_stop`)、`0x40C7E090` (`live_shutter_event_wait`)。
   - `hangfix`（9 处）：`0x40F7A4BC`、`0x40F7679C`、`0x407C5ED8`、`0x407C5F60`、`0x40712808` (`live_layout_switch_wrap`)、`0x40711DA4` (`live_movs_alloc_wrap`)、`0x40CB0F34` (`live_prores_bringup_entry`)、`0x40F81680` (`live_subpool_carve_wrap`)、`0x42AC31B8` (`PTR64 -> live_pb_arbiter_exit_wrap @ 0x401E28B8`)。
   - `filmsim_photo`（25 处）：原有 14 处（`0x40EAAFC0`、`0x40EAB768`、`0x40EA44D0`、`0x40EAB3CC`、`0x40EAB414`、`0x40EAB43C`、`0x40EAB48C`、`0x40EAB910`、`0x40EAEB8C`、`0x40EAF554`、`0x40EAF7D4`、`0x40EAFE58`、`0x40EB00EC`、`0x40EB02DC`）与 r32 新增 11 处（见下表）。
   - `v71r7_layer0_power`（6 处）：`0x40E9A540` (`v71r7_layer0_enqueue_hook`)、`0x40CD862C` (`v71r7_layer0_display_hook`)、`0x40CD72A4` 与 `0x40CD72D4` (`v71r7_layer0_vsync_hook`)、`0x40D67328` 与 `0x40D67340` (`v71r7_power_sync_hook`)。
   - `nf_ptp_ro_diag`（3 处）：`0x407DEA74` (`z8_nf_ptp_lookup`)、`0x407DD4A0` (`z8_nf_ptp_session`)、`0x40356A74` (`z8_nf_ptp_operations`)。
   - `sq_motion`（20 处）：原有 18 处（含 `0x4032DC80` `sq_bmp_desc_entry` 与 `0x4032DD60` `sq_bmp_ptr_entry` 等）与 r32 新增 2 处（见下表）。

2. Stage 1 r32 相对 r31 新增全部 13 个钩子（其中 2 个 `sq_motion` 钩子与 11 个 `filmsim_photo` 钩子）：

| Modification ID | 组别 | 符号 | VA | 文件偏移 | 指令 | 新目标 VA | 原厂前镜像 (hex LE) | 替换字 (hex LE) | 操作类型 (Legacy / Next) | 证据状态 | 目标 Next ID |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `fenestra.hook.sq_01` | `sq_motion` | `sq_nctg_cap_fps_entry` | `0x406D29D4` | `0x5729D4` | `B` | `0x401BE494` | `28a41129` (`stp w8,w9,[x1,#0x8c]`) | `b0aeeb17` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.sq_nctg_cap_fps_entry` |
| `fenestra.hook.sq_02` | `sq_motion` | `sq_pb_cfg_fix_entry` | `0x4071AFF0` | `0x5BAFF0` | `BL` | `0x401BE504` | `03641794` (`bl 0x40cf3ffc`) | `458dea97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.sq_pb_cfg_fix_entry` |
| `fenestra.hook.fs_01` | `filmsim_photo` | `z8_np_review_scaler2_stub` | `0x40EAE0E4` | `0xD4E0E4` | `BL` | `0x409CDF90` | `dc5eff97` | `ab7fec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_review_scaler2_stub` |
| `fenestra.hook.fs_02` | `filmsim_photo` | `z8_np_review_scaler1_stub` | `0x40EAE7BC` | `0xD4E7BC` | `BL` | `0x409CDF88` | `265dff97` | `f37dec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_review_scaler1_stub` |
| `fenestra.hook.fs_03` | `filmsim_photo` | `z8_np_hevc19_start_stub` | `0x40EAF0B0` | `0xD4F0B0` | `BL` | `0x409CDF98` | `474bff97` | `ba7bec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_start_main` |
| `fenestra.hook.fs_04` | `filmsim_photo` | `z8_np_hevc19_finish_stub` | `0x40EAF0F4` | `0xD4F0F4` | `BL` | `0x409CDFA0` | `214bff97` | `ab7bec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_finish_main` |
| `fenestra.hook.fs_05` | `filmsim_photo` | `z8_np_hevc19_start_stub` | `0x40EB0618` | `0xD50618` | `BL` | `0x409CDF98` | `ed45ff97` | `6076ec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_start_preview` |
| `fenestra.hook.fs_06` | `filmsim_photo` | `z8_np_hevc19_finish_stub` | `0x40EB06B4` | `0xD506B4` | `BL` | `0x409CDFA0` | `b145ff97` | `3b76ec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_finish_preview` |
| `fenestra.hook.fs_07` | `filmsim_photo` | `z8_np_hevc19_start_stub` | `0x40EB0AA8` | `0xD50AA8` | `BL` | `0x409CDF98` | `c944ff97` | `3c75ec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_start_medium` |
| `fenestra.hook.fs_08` | `filmsim_photo` | `z8_np_hevc19_finish_stub` | `0x40EB0B2C` | `0xD50B2C` | `BL` | `0x409CDFA0` | `9344ff97` | `1d75ec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_finish_medium` |
| `fenestra.hook.fs_09` | `filmsim_photo` | `z8_np_hevc19_start_stub` | `0x40EB0F2C` | `0xD50F2C` | `BL` | `0x409CDF98` | `a843ff97` | `1b74ec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_start_small` |
| `fenestra.hook.fs_10` | `filmsim_photo` | `z8_np_hevc19_finish_stub` | `0x40EB0FDC` | `0xD50FDC` | `BL` | `0x409CDFA0` | `6743ff97` | `f173ec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc19_finish_small` |
| `fenestra.hook.fs_11` | `filmsim_photo` | `z8_np_hevc20_sync_stub` | `0x40EB3704` | `0xD53704` | `BL` | `0x409CDFA8` | `1739ff97` | `296aec97` | `HookInstall / Hook` | `VERIFIED` | `fenestra.hook.z8_np_hevc20_sync_stub` |

3. Stage 1 的 12 项 RAM 菜单初始化补丁（全部位于 RAM 别名窗口 `[0x4B13000, 0x4DC0000)`，不与整合代码区冲突）：
   - `photo_shooting_menu_parent_desc_ptr` (`0x4C00670`, RAM `0xA028F5670`, 8 B)、`photo_lut_child_page_0x5d6_state` (`0x4C22D00`, RAM `0xA02917D00`, 96 B)、`setup_menu_0x297_parent_desc_ptr` (`0x4C0F5B0`, RAM `0xA029045B0`, 8 B)、`setup_ext_child_page_0x5d5_state` (`0x4C22CA0`, RAM `0xA02917CA0`, 96 B)、`video_menu_0x0fe_parent_desc_ptr` (`0x4C05C50`, RAM `0xA028FAC50`, 8 B)、`video_sq_child_page_0x551_state` (`0x4C1FB20`, RAM `0xA02914B20`, 96 B)、`g2_grid_0x1f6_vec_ptr` (`0x4C0B928`, 8 B)、`g2_pick_0x235_vec_ptr` (`0x4C0D0C8`, 8 B)、`g2_pick_0x235_desc_ptr` (`0x4C0D0F0`, 8 B)、`g1_grid_0x1f4_vec_ptr` (`0x4C0B868`, 8 B)、`g1_pick_0x1f5_vec_ptr` (`0x4C0B8C8`, 8 B)、`g1_pick_0x1f5_desc_ptr` (`0x4C0B8F0`, 8 B)。

4. Fenestra r32 的 3 处超集保留位点与关键底座接口点（含 N-RAW 底座钩、文本链入口、Live Shutter 运行时）：

| Modification ID | 符号 / 用途 | VA | 文件偏移 | 长度 (B) | 原厂前镜像 | r32 底座内容 | 操作类型 (Legacy / Next) | 依赖与冲突 | 证据状态 | 目标 Next ID |
|---|---|---|---|---|---|---|---|---|---|---|
| `fenestra.special.aspect_fix` | 特例 1：`aspect_fix` 替代 NFP `evf_fit_hook` | `0x407138D0` | `0x5B38D0` | 4 | `f75bbda9` | `bc31ea17` (`b 0x4019ffc0`) | `InstructionPatch / InstructionPatch` | 保全本地 EVF/LCD 1280×852 满框与 4:3 倍率不降采样 | `VERIFIED` | `fenestra.special.aspect_fix` |
| `fenestra.special.pool6_slot` | 特例 2：MOVS Pool #6 槽尺寸超集 `0x1C2000` | `0x40CF4620..0x40CF4634` | `0xB94620` | 24 | `0d008352eb031faa0f228252cc010c8bad02a072c9692f38` | `0d008452eb031faa0f228252cc010c8b8d03a072c9692f38` | `InstructionPatch / InstructionPatch` | `0x001C2000` 严格大于 NFP `0x0018D800` 与原厂 `0x00151800`（+215,040 B 裕度） | `VERIFIED` | `fenestra.special.pool6_slot_size` |
| `fenestra.special.loader_copy_end` | 特例 3：启动拷贝终点 `0x40C00000` | `0x41184D8C..0x41184DAC` | `0x1024D8C` | 32 | `081e9fd26811a8f2...` (`0x408BF8F0`) | `080080d20818a8f2...` (`0x40C00000`) | `InstructionPatch / InstructionPatch` | 提供 `boot-copy-extended-40c00000` 能力；禁止被叠加层降回 | `VERIFIED` | `fenestra.special.boot_copy_end` |
| `fenestra.hook.text_resolver` | 底座文本解析器链位点 | `0x4032E130` | `0x1CE130` | 4 | `098995d2` (`mov x9,#0xac48`) | `3af9fa17` (`b 0x401ec618`) | `HookInstall / HookChain` | 与 `card-wav`、`spaf` 冲突（规则 R01），由 `text_resolver_chain` 重组 | `VERIFIED` | `fenestra.hook.text_resolver` |
| `fenestra.hook.nraw_base` | 底座 N-RAW Q3 `derived_update` 钩子 | `0x40F3E78C` | `0xDDE78C` | 4 | `607a03b9` (`ldr w0,[x19,#0x378]`) | `614be817` (`b 0x40951510`) | `HookInstall / Hook` | 被 SPAF S23 AF blob 覆盖（规则 R12），由 `nraw_equivalent_hook` 恢复 | `VERIFIED` | `fenestra.hook.nraw_derived_update` |
| `fenestra.code.nraw_handler` | 底座 N-RAW 40B 重映射处理器 | `0x40951510..0x40951538` | `0x7F1510` | 40 | 全零 | `e803002a...97b41714` | `CodeInjection / CodeInjection` | 作为 `nraw_equivalent_hook` 拷贝至 `0x40A36000` 的指令源 | `VERIFIED` | `fenestra.code.nraw_handler` |
| `fenestra.code.live_shutter` | Live Shutter `runtime()` 与 `wanted()` | `0x4019F020` / `0x4019FB10` | `0x3F020` / `0x3FB10` | 68 / 64 | 全零（`.live_shutter` 段） | `live_shutter_z8.c` 编译码 | `CodeInjection / CodeInjection` | 由 `liveguard` (`0x40A37000`) 只读调用，禁改字节 | `VERIFIED` | `fenestra.code.live_shutter` |
| `fenestra.data.language35` | `Language35` 字符串偏移表目录指针 | `0x4327C6B8` | `0x311C6B8` | 8 | `0x43279498` | `0x40AEB1E4` (NFP/r32 表) | `DataReplace / ResourceReferenceModification` | 跳过 SPAF 同位指针覆写，保留 Fenestra `Language35` 目录（规则 R11） | `VERIFIED` | `fenestra.data.language35_dir` |

---

## 3. 内嵌 NikonFirmwarePatch v0.5.1 盘点（G02）

### 3.1 20 个编译单元对比（上游 `compiled.json` 与 Fenestra 重定位包 `assets/nfp_v050/manifest.json`）

NFP v0.5.1（`25fefa1e17f321ee285bea77b3c54427f9912e4b`）在 `refs/NikonFirmwarePatch/resources/compiled.json` 中定义了 `20` 个独立汇编/C 编译单元，未重定位净代码合计 `216,341` B。`fenestra-z8` r32 通过 `assets/nfp_v050/v050_bundle.bin`（zlib 压缩 `407,906` B -> 解压 `1,132,550` B，先执行 `451` 条 v0.4.0 回退，再执行 `1,320` 条应用）完整内嵌该 20 个单元：其中 10 个保持原位、10 个跨 A/B/C/D 四个区域重定位（4 组区段 A/B/C 迁移至 `0x40AF0000..0x40B1B000` 以清空 C64 `0x40B70000..0x40B8A000` 与 FontCJK `0x40B8A000..0x40C00000`；Region D 将 `opengate` 的 `Q3_STASH_RAM` 从 `0xA0FF50000`/`0x40950000` 后移 `+0x2000` 到 `0xA0FF52000`/`0x40952000` 以避开 `cjk_ext_1.hif` 末尾 `0x40950F07`）。

| 单元名称 | 功能组归属 | 长度 (B) | 符号数 | 原位 VA 起点 (`compiled.json`) | r32 重定位？ | r32 最终 VA 区间 | 上游 `sha256` (前 16 位) | r32 实际 `sha256` (前 16 位) | 证据状态 | 目标 Next ID |
|---|---|---|---|---|---|---|---|---|---|---|
| `precapture` | `nfp.raw_precapture` | 33,917 | 78 | `0x409F0000` | 否 | `0x409F0000..0x409F8460+` | `6dc74ff58f0a1bae` | `6dc74ff58f0a1bae` | `VERIFIED` | `nfp.unit.precapture` |
| `precapture-menu` | `nfp.raw_precapture` | 312 | 8 | `0x409F9000` | 否 | `0x409F9000..0x409F9138` | `16271e8013ae619f` | `16271e8013ae619f` | `VERIFIED` | `nfp.unit.precapture_menu` |
| `pixelshift` | `nfp.still_photo_tools` | 130,664 | 211 | `0x40990000` | 否 | `0x40990000..0x409AFE68` | `20f2aba161510064` | `20f2aba161510064` | `VERIFIED` | `nfp.unit.pixelshift` |
| `pixelshift-af` | `nfp.still_photo_tools` | 968 | 6 | `0x409D8000` | 否 | `0x409D8000..0x409D83C8` | `b48022fe904e903f` | `b48022fe904e903f` | `VERIFIED` | `nfp.unit.pixelshift_af` |
| `opengate` | `nfp.video_recording` | 32,576 | 137 | `0x40960000` | 是（Region D RAM `+0x2000`） | `0x40960000..0x40967F40` | `12f6c719453f4f67` | `e5050c1284ef...` | `VERIFIED` | `nfp.unit.opengate` |
| `framing-fixes` | `nfp.video_recording` | 2,096 | 17 | `0x40968000` | 否（底座保留特例 `0x407138D0`） | `0x40968000..0x40968830` | `4f7ad4576b5eaa6e` | `4f7ad4576b5eaa6e` | `VERIFIED` | `nfp.unit.framing_fixes` |
| `anamorphic` | `nfp.video_recording` | 3,200 | 31 | `0x40970000` | 否 | `0x40970000..0x40970C80` | `780913b1064f408c` | `780913b1064f408c` | `VERIFIED` | `nfp.unit.anamorphic` |
| `h265` | `nfp.video_recording` | 2,048 | 13 | `0x40A10000` | 否 | `0x40A10000..0x40A10800` | `3e8864ad98f66913` | `3e8864ad98f66913` | `VERIFIED` | `nfp.unit.h265` |
| `quality` | `nfp.video_recording` | 1,676 | 12 | `0x40A41000` | 否 | `0x40A41000..0x40A4168C` | `4e814dc9b303f853` | `4e814dc9b303f853` | `VERIFIED` | `nfp.unit.quality` |
| `shared` | 共享基础库 | 248 | 2 | `0x40980000` | 否 | `0x40980000..0x409800F8` | `29ce10275d70164c` | `29ce10275d70164c` | `VERIFIED` | `nfp.unit.shared` |
| `log` | `nfp.log_colour` | 2,728 | 31 | `0x40B00000` | 否 | `0x40B00000..0x40B00AA8` | `9a3070e234a33b26` | `9a3070e234a33b26` | `VERIFIED` | `nfp.unit.log` |
| `heif-format` | `nfp.still_photo_tools` | 3,104 | 46 | `0x40B70000` | 是（Region A `-0x78000`） | `0x40AF8000..0x40AF8C20` | `2ff96ebbb82fd015` | `299d509318fb...` | `VERIFIED` | `nfp.unit.heif_format` |
| `heif-capture` | `nfp.still_photo_tools` | 116 | 2 | `0x40B718D0` | 是（Region A `-0x78000`） | `0x40AF98D0..0x40AF9944` | `76813b43952dc198` | `76813b43952d...` | `VERIFIED` | `nfp.unit.heif_capture` |
| `heif-srgb` | `nfp.still_photo_tools` | 92 | 4 | `0x40B71950` | 是（Region A `-0x78000`） | `0x40AF9950..0x40AF99AC` | `86f92d7fd910fb5b` | `002c4412b3d4...` | `VERIFIED` | `nfp.unit.heif_srgb` |
| `heif-drive` | `nfp.still_photo_tools` | 336 | 10 | `0x40B71B00` | 是（Region A `-0x78000`） | `0x40AF9B00..0x40AF9C50` | `ad06c7c5e58f3ad5` | `37a93b5a8ea1...` | `VERIFIED` | `nfp.unit.heif_drive` |
| `heif-icc` | `nfp.still_photo_tools` | 264 | 5 | `0x40B71D00` | 是（Region A `-0x78000`） | `0x40AF9D00..0x40AF9E08` | `08812f870cd19bee` | `5c51dcc9669c...` | `VERIFIED` | `nfp.unit.heif_icc` |
| `area-formula` | `nfp.still_photo_tools` | 136 | 5 | `0x40B7D800` | 是（Region B `-0x6A000`） | `0x40B13800..0x40B13888` | `1d122bde7d4c0b71` | `f4cfe78553af...` | `VERIFIED` | `nfp.unit.area_formula` |
| `area-sizes` | `nfp.still_photo_tools` | 400 | 6 | `0x40B82000` | 是（Region B `-0x6A000`） | `0x40B18000..0x40B18190` | `a71a5b8b9612f98e` | `edf6e4fc0fb6...` | `VERIFIED` | `nfp.unit.area_sizes` |
| `area-thumbnail` | `nfp.still_photo_tools` | 44 | 4 | `0x40B91200` | 是（Region C `-0xA0000`） | `0x40AF1200..0x40AF122C` | `6af1a8175d4bae09` | `7e665c92406f...` | `VERIFIED` | `nfp.unit.area_thumbnail` |
| `area-quick` | `nfp.still_photo_tools` | 1,416 | 36 | `0x40B91800` | 是（Region C `-0xA0000`） | `0x40AF1800..0x40AF1D88` | `f9df8d2f61f53d63` | `dd3ed3f981ee...` | `VERIFIED` | `nfp.unit.area_quick` |

### 3.2 四组 1,323 配方位点分组分布与覆盖审计结论

从 `NikonFirmwarePatch-v0.5.1-toolkit/resources/combinations.json`（总位点池 1,421 条，覆盖 15 种配方组合）提取 4 组完全组合（`video-recording+log-colour+still-photo-tools+raw-precapture`）的 `1,323` 个配方位点，经 `src/z8aio/harvest/nfp.py` `parity_audit()` 对 `fenestra_base_main` 逐位核验：

1. 位点分布与审计总数：合计 `1,323` 位点 -> 已覆盖 `1,312` 处（`base != stock` 且 `nfp_ref != stock`，其中 `275` 处因 Fenestra 重定位及 2 处包装函数产生字节差异、已由 `nfp_v050/manifest.json` 解释）、`11` 处 `nfp_noop`、`0` 处真缺口（独立参考包 `Z_8_0408.bin` SHA-256 `73a151f7ce1f033a5eaadb44cfcf5e37c74bc250addc7841061a3a606fc4bab5`）。
2. 各组配方位点构成：
   - `video-recording`（362 处）：`opengate-nraw` 269、`prores` 57、`anamorphic` 21、`h265` 8、`framing-fixes` 2、`shared video/joint` 过渡页与条件记录 5。
   - `log-colour`（45 处）：`log` 45。
   - `still-photo-tools`（822 处）：`photo-areas` 710、`sdr-heif` 85、`pixelshift` 16、`stars` 8、`show selected menu item` 3。
   - `raw-precapture`（51 处）：`pre-capture RAW recording menu` 9、`pre-capture code` 1、`pre-capture hook/data` 41。
   - `shared/other`（43 处）：36 个语言目录、36 语言偏移表、菜单库刷新与银行分派、特征掩码与选中串等。
3. 11 处 `nfp_noop` 位点明细（全部为 `opengate-nraw` i-menu 读取指针候选位点，在 NFP v0.5.1 参考产物内保持原厂字节，底座同步保留原厂字节）：`0x3799ac`、`0x3799b0`、`0x379adc`、`0x379ae0`、`0x37c2b8`、`0x37c2bc`、`0x3849d8`、`0x3849dc`、`0x3849ec`、`0x384c28`、`0x384c2c`。

在 ModFusion Next 中，当 `fenestra.pure_el1` 激活时，基于 `assets/nfp_v050/manifest.json` 的提交锁定（`25fefa1e`）与 1,323 位点零缺口审计证据，上述全部 NFP v0.5.1 写入标记为 `SKIPPED_EMBEDDED`，仅保留能力声明与 `ProvenanceGraph` 来源边。

---

## 4. SPAF v36-lite 盘点（G03）

上游仓库 `refs/z8-single-point-subject-detection`（提交 `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0`，tag `v36-lite`，独立输出参照 SHA-256 `84c9b6f66dcd33dacfe89fe98ca61249df79e88c8d6b01cbdab727ac73df493f`）通过 `data/` 目录提供 5 份原始工件：`af0447-spans-lite.json`（39 段）、`patches-lite.json`（26 条）、`core-lite-hooks.json`（33 钩）、`core_lite.bin`（1,552 B，SHA-256 `bddb329f746446e61e3641ee7162b5a212a568dddd4689164915db937c4f247a`）、`arena_v35.bin`（7,600 B，SHA-256 `68f01f1cb9df467ce8a9a8d3dc25545c4d7c3fd85529c8fcf5ffb1fa07b0b86f`）。

在旧版 `compose()` 中共产生 100 条写入记录：`applied 49`（`core_lite`、`arena_v35`、32 spans、15 patches）、`skipped 45`（32 条直通桩钩、`4` 条 `carrier_*` 补丁、1 条 `H01` 与 1 条 `S01` 于 `0x4032E130`、1 条 `Language35` `S28`、6 条身份位）、`idempotent 6`（`S14`、`S15`、`P12`、`P16`、`P17`、`P18`）。在 Next 架构中，`P12`/`P16`/`P17`/`P18` 等层内重复改写与 `cur == new` 写入将在规划期先期去重或显式声明幂等策略，避免依赖盲目捷径。

### 4.1 全部 39 条 SPAF Spans (`S00..S38`)

| Span ID | 文件偏移 | 目标 VA | 长度 (B) | 前镜像 (`stock`, hex) | 新值 (hex) | 底座改动？ | 处置结果（r32） | 用途与操作类型 (Legacy / Next) | 目标 Next ID |
|---|---|---|---|---|---|---|---|---|---|
| `S00` | `0x1CDB6C` | `0x4032DB6C` | 4 | `89ab99d2` | `b44d3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支（`InstructionPatch`） | `spaf.span.msg_lookup_00` |
| `S01` | `0x1CE130` | `0x4032E130` | 4 | `098995d2` | `c4c7f917` | 是 (`3af9fa17`) | `SKIP (R01 R2)` | `0x4032E130` 文本链首，交 `text_resolver_chain`（`HookInstall / HookChain`） | `spaf.span.chain_head_dropped` |
| `S02` | `0x1CE19C` | `0x4032E19C` | 4 | `88ab99d2` | `3e4c3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 2（`InstructionPatch`） | `spaf.span.msg_lookup_02` |
| `S03` | `0x1CE258` | `0x4032E258` | 4 | `88ab99d2` | `144c3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 3（`InstructionPatch`） | `spaf.span.msg_lookup_03` |
| `S04` | `0x1CE2A0` | `0x4032E2A0` | 4 | `88ab99d2` | `074c3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 4（`InstructionPatch`） | `spaf.span.msg_lookup_04` |
| `S05` | `0x1CE364` | `0x4032E364` | 4 | `88ab99d2` | `db4b3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 5（`InstructionPatch`） | `spaf.span.msg_lookup_05` |
| `S06` | `0x1CE458` | `0x4032E458` | 4 | `88ab99d2` | `a34b3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 6（`InstructionPatch`） | `spaf.span.msg_lookup_06` |
| `S07` | `0x1CE4B0` | `0x4032E4B0` | 4 | `88ab99d2` | `924b3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 7（`InstructionPatch`） | `spaf.span.msg_lookup_07` |
| `S08` | `0x1CE554` | `0x4032E554` | 4 | `88ab99d2` | `6e4b3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 8（`InstructionPatch`） | `spaf.span.msg_lookup_08` |
| `S09` | `0x1CE618` | `0x4032E618` | 4 | `88ab99d2` | `424b3014` | 否 | `APPLIED` | UI 消息扩展标题查询分支 9（`InstructionPatch`） | `spaf.span.msg_lookup_09` |
| `S10` | `0x3B852C` | `0x4051852C` | 4 | `a1748652` | `07000014` | 否 | `APPLIED` | 自定义入口：跳过 `hide33a5` 隐藏检查（`InstructionPatch`） | `spaf.span.custom_entry_skip_33a5` |
| `S11` | `0x3B85D8` | `0x405185D8` | 4 | `613e8652` | `09000014` | 否 | `APPLIED` | 自定义入口：跳过 `hide31f3` 隐藏检查（`InstructionPatch`） | `spaf.span.custom_entry_skip_31f3` |
| `S12` | `0x3B87A4` | `0x405187A4` | 4 | `93bc98d2` | `13ef92d2` | 否 | `APPLIED` | custom 组表指针字 0（`InstructionPatch`） | `spaf.span.custom_grp_ptr_0` |
| `S13` | `0x3B87AC` | `0x405187AC` | 4 | `1356a8f2` | `f364a8f2` | 否 | `APPLIED` | custom 组表指针字 1（`InstructionPatch`） | `spaf.span.custom_grp_ptr_1` |
| `S14` | `0x3B87B0` | `0x405187B0` | 4 | `1300c0f2` | `1300c0f2` | 否 | `IDEMPOTENT` | custom 组表指针字 2（同原厂字，`InstructionPatch`） | `spaf.span.custom_grp_ptr_2` |
| `S15` | `0x3B87BC` | `0x405187BC` | 4 | `1300e0f2` | `1300e0f2` | 否 | `IDEMPOTENT` | custom 组表指针字 3（同原厂字，`InstructionPatch`） | `spaf.span.custom_grp_ptr_3` |
| `S16` | `0x3B87C4` | `0x405187C4` | 4 | `e10b8052` | `010c8052` | 否 | `APPLIED` | custom 组计数 `95 -> 96`（`InstructionPatch`） | `spaf.span.custom_grp_count_96` |
| `S17` | `0x3BAB04` | `0x4051AB04` | 4 | `a1748652` | `2d000014` | 否 | `APPLIED` | 自定义刷新：跳过旧 `hidden33a5` 值块（`InstructionPatch`） | `spaf.span.custom_refresh_skip_33a5` |
| `S18` | `0x3CEE60` | `0x4052EE60` | 16 | `8abc98d20a56a8f2...` | `0aef92d2ea64a8f2...` | 否 | `APPLIED` | custom 元数据表指针加载序列（`InstructionPatch`） | `spaf.span.custom_meta_ptr` |
| `S19` | `0x3CEE9C` | `0x4052EE9C` | 4 | `3f790171` | `3f7d0171` | 否 | `APPLIED` | custom 元数据终索引 `94 -> 95`（`InstructionPatch`） | `spaf.span.custom_meta_max_95` |
| `S20` | `0x3CEEAC` | `0x4052EEAC` | 16 | `89bc98d20956a8f2...` | `09ef92d2e964a8f2...` | 否 | `APPLIED` | custom group-id 查表指针序列（`InstructionPatch`） | `spaf.span.custom_grpid_ptr` |
| `S21` | `0x3CEEE4` | `0x4052EEE4` | 4 | `1f790171` | `1f7d0171` | 否 | `APPLIED` | custom group-id 终索引 `94 -> 95`（`InstructionPatch`） | `spaf.span.custom_grpid_max_95` |
| `S22` | `0xDB8DDC` | `0x40F18DDC` | 4 | `1f340071` | `c9a00014` | 否 | `APPLIED` | 有效主体模式门读取运行时每域掩码（`InstructionPatch`） | `spaf.span.effective_type_gate` |
| `S23` | `0xDD911C` | `0x40F3911C` | 41,680 | `f40f1ef8f37b01a9...` | 同前首部压缩紧致化 AF/UI 码块 | 是（含 `0x40F3E78C`） | `APPLIED (R12 R7)` | AF 调度器压缩与 AF/UI 运行码（含重定位+10 处 `id:3137 -> 0xFAD` 改写；`CompositeOperation / CompositeModification`） | `spaf.span.af_dispatcher_blob` |
| `S24` | `0xE7BC7C` | `0x40FDBC7C` | 4 | `090f8752` | `c90f8752` | 否 | `APPLIED` | 下游类型消费过滤允许 `single(1)`/`dynamic(2)`（`InstructionPatch`） | `spaf.span.downstream_mode_filter` |
| `S25` | `0xEB29FC` | `0x410129FC` | 12 | `08668652c825a672...` | `08868652c885a672...` | 是 | `SKIP (R03 R4)` | SPAF `04.47` 公版指令族（由 `identity` 终写） | `spaf.span.identity_pub_ver_dropped` |
| `S26` | `0x14EAA90` | `0x4164AA90` | 8 | `30332e31312e6230` | `30342e34372e6c31` | 是 | `SKIP (R04 R4)` | SPAF `04.47.l1` 运行身份（由 `identity` 终写） | `spaf.span.identity_runtime_dropped` |
| `S27` | `0x3119498` | `0x43279498` | 5,564 | `0000000030000000...` | `7e02000000000000...` | 否 | `APPLIED` | 勾选页元数据、多语言标题与迁移 AF 表（含 `T12`/`T13` 改 `0xFAD`；`DataReplace / DataReplacement`） | `spaf.span.ui_checkbox_pages` |
| `S28` | `0x311C6B8` | `0x4327C6B8` | 8 | `9894274300000000` | `0ce1204300000000` | 是 (`e4b1ae40...`) | `SKIP (R11 R4)` | `Language35` 目录项保留底座指针（`spaf_menu_filter`） | `spaf.span.lang35_dir_dropped` |
| `S29` | `0x3939DD8` | `0x43A99DD8` | 4,224 | `e3010000b2090000...` | 重排 96 行菜单（含 `T14..T17` 改 `0xFAD`） | 否 | `APPLIED` | `custom96` 菜单行表重排，隐藏项迁尾（`TableTransform / DataReplacement`） | `spaf.span.custom96_rows` |
| `S30` | `0x393AE58` | `0x43A9AE58` | 768 | `f0daac4300000000...` | 同步重排 96 项事件指针 | 否 | `APPLIED` | `custom96` 事件指针表同步重排（`TableTransform / DataReplacement`） | `spaf.span.custom96_events` |
| `S31` | `0x4BF4FE8` | `0x44D54FE8` | 8 | `908d514000000000` | `2015f44000000000` | 否 | `APPLIED` | 自定义菜单刷新包装函数指针（`DataReplace / ResourceReferenceModification`） | `spaf.span.custom_refresh_wrapper` |
| `S32` | `0x4C09D08` | `0x44D69D08` | 8 | `d0a68e020a000000` | `50a5274300000000` | 否 | `APPLIED` | 照片隐藏 custom 状态回调 -> AF 勾选模块（`DataReplace`） | `spaf.span.photo_custom_cb_ptr` |
| `S33` | `0x4C09D30` | `0x44D69D30` | 8 | `30938b020a000000` | `78a5274300000000` | 否 | `APPLIED` | 照片隐藏 custom 状态页 -> AF 勾选页（`DataReplace`） | `spaf.span.photo_custom_page_ptr` |
| `S34` | `0x4C09F48` | `0x44D69F48` | 8 | `c0a78e020a000000` | `48a9274300000000` | 否 | `APPLIED` | 视频隐藏 custom 状态回调 -> AF 勾选模块（`DataReplace`） | `spaf.span.video_custom_cb_ptr` |
| `S35` | `0x4C09F70` | `0x44D69F70` | 8 | `10958b020a000000` | `70a9274300000000` | 否 | `APPLIED` | 视频隐藏 custom 状态页 -> AF 勾选页（`DataReplace`） | `spaf.span.video_custom_page_ptr` |
| `S36` | `0x4D36070` | `0x44E96070` | 8 | `0000000000000000` | `f0a9274300000000` | 否 | `APPLIED` | Raw 动态子类型记录挂接有效类型刷新关联（`DataReplace`） | `spaf.span.raw_dynamic_refresh_ptr` |
| `S37` | `0x4D694B0` | `0x44EC94B0` | 11,584 | `8892f34000000000...` | `7c92f34000000000...` | 否 | `APPLIED` | 重指向 39 组 AF 跳转表（`TableTransform / DataReplacement`） | `spaf.span.af_jump_tables` |
| `S38` | `0x4E04954` | `0x44F64954` | 8 | `30332e31312e6230` | `30342e34372e6c31` | 是 | `SKIP (R05 R4)` | SPAF `04.47.l1` 尾身份（由 `identity` 终写） | `spaf.span.identity_trailer_dropped` |

备注：S00..S09 在主图像分支前实际落盘值为 `id:3137` 等价逻辑，而重定位阶段 `S23`（`0xDD911C`, AF blob）与 `S01`（`0x1CE130`）随单元地址重编码；`S00`/`S02..S09` 目标直落，不受 `spaf` 窗口迁移影响（它们跳向主固件内部分支或已在 S23 处理的逻辑）。

### 4.2 全部 26 条 SPAF Patches (`P00..P25`)

| Patch ID | 标签 (`name`) | 文件偏移 | 目标 VA | 长度 (B) | 前镜像 (`old_hex`) | 新值 (`new_hex`) | 换窗重编码？ | 处置结果 | 说明与 Next ID |
|---|---|---|---|---|---|---|---|---|---|
| `P00` | `entry_S2_dualbox_E` | `0x2252C4` | `0x403852C4` | 4 | `1f4d0071` | 原 `a382f917` (`0x401E5D50`) | 是 -> 指向 `arena+0x1D50` (`0x40A34D50`) | `APPLIED` | 双框 E 入口挂钩 (`spaf.patch.entry_S2_dualbox_E`) |
| `P01` | `entry_S1_producer` | `0xC9F688` | `0x40DFF688` | 4 | `0a900094` | 原 `5e92cf97` (`0x401E4000`) | 是 -> 指向 `arena+0x0` (`0x40A33000`) | `APPLIED` | S1 生产者入口挂钩 (`spaf.patch.entry_S1_producer`) |
| `P02` | `mask_4042C044` | `0x2CC044` | `0x4042C044` | 4 | `0a0f8752` | `ca0f8752` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_4042c044`) |
| `P03` | `mask_40DB64B4` | `0xC564B4` | `0x40DB64B4` | 4 | `0d0f8752` | `cd0f8752` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40db64b4`) |
| `P04` | `mask_40DFC6B8` | `0xC9C6B8` | `0x40DFC6B8` | 4 | `0a038652` | `ca038652` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40dfc6b8`) |
| `P05` | `mask_40E2CC14` | `0xCCCC14` | `0x40E2CC14` | 4 | `0a038652` | `ca038652` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40e2cc14`) |
| `P06` | `mask_40E3E698` | `0xCDE698` | `0x40E3E698` | 4 | `0b0b8652` | `4b0b8652` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40e3e698`) |
| `P07` | `mask_40F18DE8` | `0xDB8DE8` | `0x40F18DE8` | 4 | `090b8652` | `490b8652` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40f18de8`) |
| `P08` | `mask_40F2D450` | `0xDCD450` | `0x40F2D450` | 4 | `0a0b8752` | `ca0b8752` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40f2d450`) |
| `P09` | `mask_40F2D7CC` | `0xDCD7CC` | `0x40F2D7CC` | 4 | `0b078752` | `cb078752` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40f2d7cc`) |
| `P10` | `mask_40F2CC68` | `0xDCCC68` | `0x40F2CC68` | 4 | `0a0f8752` | `ca0f8752` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40f2cc68`) |
| `P11` | `mask_40F2ED7C` | `0xDCED7C` | `0x40F2ED7C` | 4 | `0a038652` | `ca038652` | 否 | `APPLIED` | 模式位掩码 imm16 (`spaf.patch.mask_40f2ed7c`) |
| `P12` | `mask_40FDBC7C` | `0xE7BC7C` | `0x40FDBC7C` | 4 | `090f8752` | `c90f8752` | 否 | `IDEMPOTENT` | 与 `S24` 同位，Next 期去重 (`spaf.patch.mask_40fdbc7c`) |
| `P13` | `cond_branch_40f2cb70` | `0xDCCB70` | `0x40F2CB70` | 4 | `08030054` | `18000014` | 否 | `APPLIED` | 条件分支改无条件 (`spaf.patch.cond_branch_40f2cb70`) |
| `P14` | `logical_imm_4102fee4` | `0xECFEE4` | `0x4102FEE4` | 4 | `e92b1d32` | `e9331f32` | 否 | `APPLIED` | `orr` 立即数拓宽 (`spaf.patch.logical_imm_4102fee4`) |
| `P15` | `naturalize_40e2f7e4` | `0xCCF7E4` | `0x40E2F7E4` | 4 | `e8030032` | `fbffff17` | 否 | `APPLIED` | 种子自然化分支 (`spaf.patch.naturalize_40e2f7e4`) |
| `P16` | `toggle_hook` | `0xDE14DC` | `0x40F414DC` | 4 | `c1070014` | 原 `c18bca17` (`0x401E43E0`) | 是 -> 指向 `arena+0x3E0` (`0x40A333E0`) | `IDEMPOTENT` | 与 `S23` 区间重编码同位，Next 期去重 (`spaf.patch.toggle_hook`) |
| `P17` | `mask_literal_A` | `0xDE1208` | `0x40F41208` | 8 | `001d31110100e0f2` | `049dd4030a000000` | 否 | `IDEMPOTENT` | `0xA03D49D04` 字面量（已被 `S23` 覆盖，`spaf.patch.mask_literal_a`) |
| `P18` | `mask_literal_B` | `0xDE14F8` | `0x40F414F8` | 8 | `0100e0f222ea8052` | `049dd4030a000000` | 否 | `IDEMPOTENT` | `0xA03D49D04` 字面量（已被 `S23` 覆盖，`spaf.patch.mask_literal_b`) |
| `P19` | `public_version` | `0xEB29FC` | `0x410129FC` | 12 | `08668652c825a67229068052` | `08868652c885a672e9068052` | 否 | `SKIP (R03 R4)` | SPAF `04.47` 身份（由 `identity` 终写） |
| `P20` | `identity_runtime` | `0x14EAA90` | `0x4164AA90` | 8 | `30332e31312e6230` | `30342e34372e6c31` | 否 | `SKIP (R04 R4)` | SPAF `04.47.l1` 运行身份（由 `identity` 终写） |
| `P21` | `identity_trailer` | `0x4E04954` | `0x44F64954` | 8 | `30332e31312e6230` | `30342e34372e6c31` | 否 | `SKIP (R05 R4)` | SPAF `04.47.l1` 尾身份（由 `identity` 终写） |
| `P22` | `carrier_photo_storage` | `0x3EB3790` | `0x44013790` | 8 | `f402d7030a000000` | `6c06a6020a000000` | 否 | `DROPPED (extbank)` | DS `0x02001D76` storage 重定向，被 `extbank_persistence` 剔除 |
| `P23` | `carrier_photo_aux` | `0x3EB3798` | `0x44013798` | 4 | `c4930344` | `6cb6ec44` | 否 | `DROPPED (extbank)` | DS `0x02001D76` aux 重定向，被 `extbank_persistence` 剔除 |
| `P24` | `carrier_video_storage` | `0x3EAB840` | `0x4400B840` | 8 | `c881d4030a000000` | `7006a6020a000000` | 否 | `DROPPED (extbank)` | DS `0x0200054B` 扩展库 storage 重定向，被 `extbank_persistence` 剔除 |
| `P25` | `carrier_video_aux` | `0x3EAB848` | `0x4400B848` | 4 | `f0e30244` | `70b6ec44` | 否 | `DROPPED (extbank)` | DS `0x0200054B` aux 重定向，被 `extbank_persistence` 剔除 |

### 4.3 全部 33 个 SPAF Hooks (`H00..H32`) 与菜单直通桩剔除分类

全部 33 个钩子（均 4 B `b`/`bl`）在 `relocate` 时先按 `core_lite` 新基址 `0x40A32000` 重编码，随后由 `spaf_menu_filter` 剔除 `32` 个 `Fenestra-lite` 直通桩钩（涉及 8 个 `core+offset` 桩偏移：偏移 `+0` 1 处、`+200` 1 处、`+204` 1 处、`+208` 5 处、`+220` 5 处、`+232` 9 处、`+256` 9 处、`+272` 1 处），仅保留 `H01`（`0x4032E130` `fx_z8_menu_text`）移交 `text_resolver_chain`。其中 `H02`、`H12`、`H13` 在 r32 底座上本就被 Fenestra Stage 1 `live_v37` 占作真正运行钩子（而非直通桩），余 29 处底座等于原厂。

| Hook ID | 符号 (`symbol`) | 类型 (`kind`) | 文件偏移 | 目标 VA | 原厂前镜像 | 原始替换字 (原目标) | 底座等于原厂？ | r32 处置与 Next ID |
|---|---|---|---|---|---|---|---|---|
| `H00` | `fx_z8_menu_page` | `function-entry` | `0x27B694` | `0x403DB694` | `1f180071` | `5b12f717` (`core+0`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H01` | `fx_z8_menu_text` | `function-entry` | `0x1CE130` | `0x4032E130` | `098995d2` | `c4c7f917` (`core+0x40`) | 否 (`3af9fa17`) | `KEPT -> SKIP (R01 R2, chain 接管 0x40A32040)` |
| `H02` | `fx_z8_system_dispatch` | `function-entry` | `0xC00EC8` | `0x40D60EC8` | `f963bca9` | `81fcd017` (`core+0xCC=204`) | 否 (`fd2dd217`) | `DROPPED (spaf_menu_filter)` |
| `H03` | `fx_z8_menu_navigate` | `function-entry` | `0x24F53C` | `0x403AF53C` | `f60f1df8` | `e3c2f717` (`core+0xC8=200`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H04` | `fx_native_ui_wait_native` | `ui-main-loop` | `0x29E284` | `0x403FE284` | `3364ff97` | `9687f697` (`core+0xDC=220`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H05` | `fx_native_ui_poll_native` | `ui-main-loop` | `0x29E2DC` | `0x403FE2DC` | `be63ff97` | `7d87f697` (`core+0xD0=208`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H06` | `fx_native_ui_wait_native` | `ui-main-loop` | `0x2A1264` | `0x40401264` | `3b58ff97` | `9e7bf697` (`core+0xDC`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H07` | `fx_native_ui_poll_native` | `ui-main-loop` | `0x2A12B0` | `0x404012B0` | `c957ff97` | `887bf697` (`core+0xD0`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H08` | `fx_native_ui_wait_native` | `ui-main-loop` | `0x3A7274` | `0x40507274` | `3740fb97` | `9a63f297` (`core+0xDC`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H09` | `fx_native_ui_poll_native` | `ui-main-loop` | `0x3A72B8` | `0x405072B8` | `c73ffb97` | `8663f297` (`core+0xD0`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H10` | `fx_native_ui_wait_native` | `ui-main-loop` | `0x4B6888` | `0x40616888` | `b202f797` | `1526ee97` (`core+0xDC`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H11` | `fx_native_ui_poll_native` | `ui-main-loop` | `0x4B694C` | `0x4061694C` | `2202f797` | `e125ee97` (`core+0xD0`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H12` | `fx_native_ui_wait_native` | `ui-main-loop` | `0x4B8B84` | `0x40618B84` | `f3f9f697` | `561dee97` (`core+0xDC`) | 否 (`70f8ed97`) | `DROPPED (spaf_menu_filter)` |
| `H13` | `fx_native_ui_poll_native` | `ui-main-loop` | `0x4B8BE0` | `0x40618BE0` | `7df9f697` | `3c1dee97` (`core+0xD0`) | 否 (`d6f6ed97`) | `DROPPED (spaf_menu_filter)` |
| `H14` | `fx_z8_font_enter` | `font-request` | `0x18DE28` | `0x402EDE28` | `caddff97` | `b0c8fa97` (`core+0xE8=232`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H15` | `fx_z8_font_leave` | `font-request` | `0x18DE44` | `0x402EDE44` | `c8ddff97` | `afc8fa97` (`core+0x100=256`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H16` | `fx_z8_font_enter` | `font-request` | `0x18E174` | `0x402EE174` | `f7dcff97` | `ddc7fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H17` | `fx_z8_font_leave` | `font-request` | `0x18E190` | `0x402EE190` | `f5dcff97` | `dcc7fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H18` | `fx_z8_font_enter` | `font-request` | `0x18E28C` | `0x402EE28C` | `b1dcff97` | `97c7fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H19` | `fx_z8_font_leave` | `font-request` | `0x18E2A8` | `0x402EE2A8` | `afdcff97` | `96c7fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H20` | `fx_z8_font_enter` | `font-request` | `0x18F13C` | `0x402EF13C` | `05d9ff97` | `ebc3fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H21` | `fx_z8_font_leave` | `font-request` | `0x18F158` | `0x402EF158` | `03d9ff97` | `eac3fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H22` | `fx_z8_font_enter` | `font-request` | `0x18F284` | `0x402EF284` | `b3d8ff97` | `99c3fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H23` | `fx_z8_font_leave` | `font-request` | `0x18F2A0` | `0x402EF2A0` | `b1d8ff97` | `98c3fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H24` | `fx_z8_font_enter` | `font-request` | `0x18F3E0` | `0x402EF3E0` | `5cd8ff97` | `42c3fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H25` | `fx_z8_font_leave` | `font-request` | `0x18F3FC` | `0x402EF3FC` | `5ad8ff97` | `41c3fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H26` | `fx_z8_font_enter` | `font-request` | `0x18F598` | `0x402EF598` | `eed7ff97` | `d4c2fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H27` | `fx_z8_font_leave` | `font-request` | `0x18F5B4` | `0x402EF5B4` | `ecd7ff97` | `d3c2fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H28` | `fx_z8_font_enter` | `font-request` | `0x18F7E4` | `0x402EF7E4` | `5bd7ff97` | `41c2fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H29` | `fx_z8_font_leave` | `font-request` | `0x18F800` | `0x402EF800` | `59d7ff97` | `40c2fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H30` | `fx_z8_font_enter` | `font-request` | `0x18F8A0` | `0x402EF8A0` | `2cd7ff97` | `12c2fa97` (`core+0xE8`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H31` | `fx_z8_font_leave` | `font-request` | `0x18F8BC` | `0x402EF8BC` | `2ad7ff97` | `11c2fa97` (`core+0x100`) | 是 | `DROPPED (spaf_menu_filter)` |
| `H32` | `fx_z8_font_line_metrics` | `font-line-probe` | `0x18EB38` | `0x402EEB38` | `ba761694` | `76c5fa97` (`core+0x110=272`) | 是 | `DROPPED (spaf_menu_filter)` |

### 4.4 SPAF 两个可执行单元与 `id:3137 -> 4013 (0xFAD)` 全部 18 处迁移触点

1. 两个可执行单元（均迁出被 Fenestra 占用的 `0x401A0000`/`0x401E4000`）：
   - `spaf.unit.core` (`core_lite.bin`, `1,552` B, sha `bddb329f...`)：原始 `0x40000` (`0x401A0000`) -> 重定位至 `0x8D2000` (`0x40A32000..0x40A32610`)；重定位前含 28 个绝对引用，因文本分类器相对位置与主固件调用结构保持不变，重定位本身内部改写 0 个 4 字节字；随后的 `text_resolver_chain` 改写 `+0x68` (`0x40A32068`) 并迁移 2 处 `id:3137` 触点 (`T00`/`T01`)。
   - `spaf.unit.arena` (`arena_v35.bin`, `7,600` B, sha `68f01f1c...`)：原始 `0x84000` (`0x401E4000`) -> 重定位至 `0x8D3000` (`0x40A33000..0x40A34DB0`)；重定位前含 173 个绝对引用，重定位过程中内部重编码 `40` 个 4 字节字；随后 `extbank_persistence` 在 `+0x424` (`0x40A33424`) 作废 `bl 0x41014524` 为 `mov x0, xzr`（`0x94178440 -> 0xAA1F03E0`）。
   - 外部引向 SPAF 单元的重定位计数：`33` 处钩子（其中 32 处后续被 `spaf_menu_filter` 剔除）、`2` 处 spans（`0x1CE130` 与 `0xDD911C`）、`3` 处 patches（`P00 entry_S2_dualbox_E`、`P01 entry_S1_producer`、`P16 toggle_hook`）。

2. SPAF `id:3137` (`0xC41`) 迁移至 `4013` (`0xFAD`) 的全部 `18` 处触点（`11` 处 `cmp-imm12` + `7` 处 `word32`；在 `core` 内 2 处，其余 16 处位于 `spans` 的 `S23`、`S27`、`S29` 内）：

| Touch ID | 所属位置 | 单元内偏移 | 主图像文件偏移 | 迁移前主图像 VA | 编码格式 (`encoding`) | 迁移前 32 位字 | 迁移后 32 位字 |
|---|---|---|---|---|---|---|---|
| `T00` | `core` | `core+0x4D8` | `0x404D8`（迁后 `0x8D24D8`） | `0x401A04D8`（迁后 `0x40A324D8`） | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T01` | `core` | `core+0x5CC` | `0x405CC`（迁后 `0x8D25CC`） | `0x401A05CC`（迁后 `0x40A325CC`） | `word32` | `0x00000C41` | `0x00000FAD` |
| `T02` | `spans` (`S23`) | `span(0xdd911c)+0x8124` | `0xDE1240` | `0x40F41240` | `cmp-imm12` | `0x7131051F` | `0x713EB51F` |
| `T03` | `spans` (`S23`) | `span(0xdd911c)+0x8138` | `0xDE1254` | `0x40F41254` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T04` | `spans` (`S23`) | `span(0xdd911c)+0x8178` | `0xDE1294` | `0x40F41294` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T05` | `spans` (`S23`) | `span(0xdd911c)+0x818C` | `0xDE12A8` | `0x40F412A8` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T06` | `spans` (`S23`) | `span(0xdd911c)+0x81A0` | `0xDE12BC` | `0x40F412BC` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T07` | `spans` (`S23`) | `span(0xdd911c)+0x81B4` | `0xDE12D0` | `0x40F412D0` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T08` | `spans` (`S23`) | `span(0xdd911c)+0x81C8` | `0xDE12E4` | `0x40F412E4` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T09` | `spans` (`S23`) | `span(0xdd911c)+0x81DC` | `0xDE12F8` | `0x40F412F8` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T10` | `spans` (`S23`) | `span(0xdd911c)+0x81F0` | `0xDE130C` | `0x40F4130C` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T11` | `spans` (`S23`) | `span(0xdd911c)+0x8204` | `0xDE1320` | `0x40F41320` | `cmp-imm12` | `0x7131043F` | `0x713EB43F` |
| `T12` | `spans` (`S27`) | `span(0x3119498)+0xCC4` | `0x311A15C` | `0x4327A15C` | `word32` | `0x00000C41` | `0x00000FAD` |
| `T13` | `spans` (`S27`) | `span(0x3119498)+0x1174` | `0x311A60C` | `0x4327A60C` | `word32` | `0x00000C41` | `0x00000FAD` |
| `T14` | `spans` (`S29`) | `span(0x3939dd8)+0x2EC` | `0x393A0C4` | `0x43A9A0C4` | `word32` | `0x00000C41` | `0x00000FAD` |
| `T15` | `spans` (`S29`) | `span(0x3939dd8)+0x2F4` | `0x393A0CC` | `0x43A9A0CC` | `word32` | `0x00000C41` | `0x00000FAD` |
| `T16` | `spans` (`S29`) | `span(0x3939dd8)+0x1054` | `0x393AE2C` | `0x43A9AE2C` | `word32` | `0x00000C41` | `0x00000FAD` |
| `T17` | `spans` (`S29`) | `span(0x3939dd8)+0x105C` | `0x393AE34` | `0x43A9AE34` | `word32` | `0x00000C41` | `0x00000FAD` |

---

## 5. card-wav v0.1.1 盘点（G04）

上游 `refs/z8-card-wav`（提交 `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6`，tag `v0.1.1`）以原厂 `Z_8_0311.bin` 构建出参照升级包 `Z_8_0423.bin`（`99,099,685` B，SHA-256 `ac82342b4fc8762cba87e7343f089c5c8c1073fc4f1ed501ddefb76b26bb7d99`，模块名 `eg2070_0423w0.bi`）。经 `src/z8aio/harvest/cardwav.py` 拆分为 `37` 条 `in_main` 原地改写、1 个 8 字节 `bss_site` 结构记录与 `2` 条追加写操作（共 39 条：旧版 `compose()` 实际落地 `29`、跳过 `6`、幂等 `4`）。

### 5.1 BSS 字段、10 个 KNOWN_HOOK_VAS 与全部 37 条 `in_main` 修改

其中 BSS 尺寸字段位于文件偏移 `0x80E8`（VA `0x401680E8`，宽度 8 B，原厂值 `00e0080200000000` 即 `34,136,064` B -> CardWAV 值 `0000090200000000` 即 `34,144,256` B，`+8192` B；按字节差分表现为 `CW_IN00` 2 字节切片），`KNOWN_HOOK_VAS` 共 `10` 个（注意上游仅断言而不写入 `0x40E314A4`，故该位点不在修改集中）：

| CW ID | 文件偏移 | 目标 VA | 长度 (B) | 前镜像 (`stock`, hex) | 新值 (`cardwav`, hex) | `KNOWN_HOOK`? | r32 底座实测值 | `compose()` 处置 | 用途与语义解释（含反汇编 / 指针上下文） |
|---|---|---|---|---|---|---|---|---|---|
| `CW_IN00` | `0x80E9` | `0x401680E9` | 2 | `e008` | `0009` | 否 | `e008` | `APPLIED` | `boot.bss_size_field` (`0x401680E8`, 8B) `+8192` 差分切片（R02 R3） |
| `CW_IN01` | `0x1CE130` | `0x4032E130` | 4 | `098995d2` | `f2fb3015` | 是 | `3af9fa17` | `IDEMPOTENT` (chain 先置) | `b #0x44f6d0f8`（链首同 `chain-head`，Next 改由 `R01 CHAIN` 去重） |
| `CW_IN02` | `0x28E460` | `0x403EE460` | 3 | `807994` | `006889` | 否 | `807994` | `APPLIED` | `mov x0, #0xa3cc -> mov x0, #0x4b40`（标签分类表重指低 16 位） |
| `CW_IN03` | `0x28E464` | `0x403EE464` | 2 | `0064` | `c09e` | 否 | `0064` | `APPLIED` | `movk x0, #0x4320, lsl #16 -> #0x44f6, lsl #16`（分类表高 16 位） |
| `CW_IN04` | `0x445618` | `0x405A5618` | 4 | `c234f997` | `0c252795` | 否 | `c234f997` | `APPLIED` | `bl #0x403f2920 -> bl #0x44f6ea48`（WAV/音频查找调用改道） |
| `CW_IN05` | `0xBC3C4C` | `0x40D23C4C` | 4 | `ff4302d1` | `d4230915` | 是 | `ff4302d1` | `APPLIED` | `sub sp, sp, #0x90 -> b #0x44f6cb9c` |
| `CW_IN06` | `0xCD133C` | `0x40E3133C` | 4 | `f80f1cf8` | `03ee0415` | 是 | `f80f1cf8` | `APPLIED` | `str x24, [sp, #-0x40]! -> b #0x44f6cb48` |
| `CW_IN07` | `0xCD5420` | `0x40E35420` | 4 | `f37b42a9` | `2cdf0415` | 是 | `f37b42a9` | `APPLIED` | `ldp x19, x30, [sp, #0x20] -> b #0x44f6d0d0` |
| `CW_IN08` | `0xCD5590` | `0x40E35590` | 4 | `e0030032` | `d5de0415` | 是 | `e0030032` | `APPLIED` | `mov w0, #1 -> b #0x44f6d0e4` |
| `CW_IN09` | `0xE3C5CC` | `0x40F9C5CC` | 4 | `ff0301d1` | `8441ff14` | 是 | `ff0301d1` | `APPLIED` | `sub sp, sp, #0x40 -> b #0x44f6cbdc` |
| `CW_IN10` | `0xE3CC64` | `0x40F9CC64` | 4 | `08f88dd2` | `ef3fff14` | 是 | `08f88dd2` | `APPLIED` | `mov x8, #0x6fc0 -> b #0x44f6cc20` |
| `CW_IN11` | `0xE3CDA0` | `0x40F9CDA0` | 4 | `f40f1ef8` | `973fff14` | 是 | `f40f1ef8` | `APPLIED` | `str x20, [sp, #-0x20]! -> b #0x44f6cbfc` |
| `CW_IN12` | `0xE3CFA4` | `0x40F9CFA4` | 4 | `fe0f1ff8` | `273fff14` | 是 | `fe0f1ff8` | `APPLIED` | `str x30, [sp, #-0x10]! -> b #0x44f6cc40` |
| `CW_IN13` | `0xE3D00C` | `0x40F9D00C` | 4 | `29018ed2` | `1c3fff14` | 是 | `29018ed2` | `APPLIED` -> 后续 `cwburst` 还原 | `mov x9, #0x7009 -> b #0x44f6cc7c`（帘级 stop 钩，规则 R20 R2） |
| `CW_IN14` | `0xEB29FD` | `0x410129FD` | 1 | `66` | `86` | 否 | `86` | `IDEMPOTENT` (同 `04.17`) -> 身份由 `identity` 统管 | `pub_ver` 第 2 字节（R03 R4） |
| `CW_IN15` | `0xEB2A01` | `0x41012A01` | 1 | `25` | `45` | 否 | `25` | `SKIP (R03 R4)` | `pub_ver` 第 6 字节（`04.23` vs `04.17`，R03 R4） |
| `CW_IN16` | `0xEB2A04` | `0x41012A04` | 1 | `29` | `69` | 否 | `e9` | `SKIP (R03 R4)` | `pub_ver` 第 9 字节（R03 R4） |
| `CW_IN17` | `0x14EAA91` | `0x4164AA91` | 1 | `33` | `34` | 否 | `34` | `IDEMPOTENT` (同 `04.17`) | `runtime_id` 版本十位 `'3'->'4'`（R04 R4） |
| `CW_IN18` | `0x14EAA93` | `0x4164AA93` | 2 | `3131` | `3233` | 否 | `3137` | `SKIP (R04 R4)` | `runtime_id` 小版本 `'11'->'23'`（R04 R4） |
| `CW_IN19` | `0x14EAA96` | `0x4164AA96` | 1 | `62` | `77` | 否 | `70` | `SKIP (R04 R4)` | `runtime_id` 字母标 `'b'->'w'`（R04 R4） |
| `CW_IN20` | `0x3C3EE68` | `0x43D9EE68` | 4 | `78585a40` | `84dcf644` | 否 | `78585a40` | `APPLIED` | 指针表重指：`0x405A5878 -> 0x44F6DC84`（低 32 位） |
| `CW_IN21` | `0x3C3EE88` | `0x43D9EE88` | 4 | `78585a40` | `84dcf644` | 否 | `78585a40` | `APPLIED` | 指针表重指：`0x405A5878 -> 0x44F6DC84`（槽 2） |
| `CW_IN22` | `0x3C3EF28` | `0x43D9EF28` | 4 | `78585a40` | `84dcf644` | 否 | `78585a40` | `APPLIED` | 指针表重指：`0x405A5878 -> 0x44F6DC84`（槽 3） |
| `CW_IN23` | `0x4BD6040` | `0x44D36040` | 4 | `944dd643` | `6049f644` | 否 | `944dd643` | `APPLIED` | 快门音菜单项指针：`0x43D64D94 -> 0x44F64960` |
| `CW_IN24` | `0x4BD6049` | `0x44D36049` | 3 | `4ed643` | `4af644` | 否 | `4ed643` | `APPLIED` | 快门音子菜单事件指针高字节：`0x43D64E70 -> 0x44F64A70` |
| `CW_IN25` | `0x4BD6050` | `0x44D36050` | 1 | `05` | `06` | 否 | `05` | `APPLIED` | 快门音类型菜单行数 `5 -> 6` (`0x004C0005 -> 0x004C0006`) |
| `CW_IN26` | `0x4BD6058` | `0x44D36058` | 1 | `e0` | `a0` | 否 | `e0` | `APPLIED` | 快门音菜单布局宽度/偏移 `0x004C01E0 -> 0x004C01A0` |
| `CW_IN27` | `0x4BD6060` | `0x44D36060` | 1 | `e0` | `a0` | 否 | `e0` | `APPLIED` | 快门音菜单布局辅助字段 `0x000001E0 -> 0x000001A0` |
| `CW_IN28` | `0x4BF8100` | `0x44D58100` | 4 | `f4575a40` | `14e9f644` | 否 | `f4575a40` | `APPLIED` | WAV 事件回调指针：`0x405A57F4 -> 0x44F6E914` |
| `CW_IN29` | `0x4DB6050` | `0x44F16050` | 1 | `01` | `02` | 否 | `01` | `APPLIED` | EG 追加区装载段描述符计数 `1 -> 2` |
| `CW_IN30` | `0x4DB6059` | `0x44F16059` | 4 | `50ab020a` | `c0f64400` | 否 | `50ab020a` | `APPLIED` | 装载区描述符：`0x0A02AB5000 -> 0x0044F6C000` |
| `CW_IN31` | `0x4DB6061` | `0x44F16061` | 4 | `50ab020a` | `10f74400` | 否 | `50ab020a` | `APPLIED` | 装载区终点：`0x0A02AB5000 -> 0x0044F71000` |
| `CW_IN32` | `0x4DB6069` | `0x44F16069` | 3 | `000000` | `c0f644` | 否 | `000000` | `APPLIED` | 装载区扩展 VA 基址：`0 -> 0x44F6C000` |
| `CW_IN33` | `0x4DB6120` | `0x44F16120` | 2 | `5049` | `00c0` | 否 | `5049` | `APPLIED` | 装载辅助指针：`0x44F64950 -> 0x44F6C000` |
| `CW_IN34` | `0x4E04955` | `0x44F64955` | 1 | `33` | `34` | 否 | `34` | `IDEMPOTENT` (同 `04.17`) | `trailer_id` 版本十位（R05 R4） |
| `CW_IN35` | `0x4E04957` | `0x44F64957` | 2 | `3131` | `3233` | 否 | `3137` | `SKIP (R05 R4)` | `trailer_id` 小版本（R05 R4） |
| `CW_IN36` | `0x4E0495A` | `0x44F6495A` | 1 | `62` | `77` | 否 | `70` | `SKIP (R05 R4)` | `trailer_id` 字母标（R05 R4） |

### 5.2 追加末尾段（+48,568 B）与 21 个标签 ID 迁移触点 `[0xC54, 0xC69) -> [0xFAE, 0xFC3)`

1. `MAIN` 末尾自 `0x4E0495D` 起增长 `48,568` B 至 `0x4E10715`（81,856,277 B = `81,807,709 + 48,568`）：
   - 边界零填充：`0x4E0495D..0x4E04960`（3 B 全零，`VA 0x44F6495D..0x44F64960`）。
   - `CW_APP0` (`cardwav.appended.tables`)：`0x4E04960..0x4E0C000`（`VA 0x44F64960..0x44F6C000`，长度 `30,368` B，SHA-256 `2ea38981853117b2f3412a16443d0ca3f7847082f46be292f8cee5a06a534eae`，`ResourceAppend`）。内部 `0x4E04B40`（`VA 0x44F64B40`，原表 `0x4320A3CC` 逐字节拷贝 0xC40 B + 41 B 标签分类字节），经表内 `+0xDC`（R07 `assert_new_ids` 迁至 `0xFAE..0xFC2` 后对应 `class_off + [0xFAE:0xFC3)` 填 `1` 且 `[0x1F40:0x1F70)` 全零）。
   - `CW_APP1` (`cardwav.appended.unit`)：`0x4E0C000..0x4E10715`（`VA 0x44F6C000..0x44F70715`，长度 `18,197` B，SHA-256 `e7648da0791bfb320f430772574fd4b107900f86ee76ddf9c06a31ab2537a968`，`ResourceAppend` / `CodeInjection`）。含 `m2_api` (`0x44F6C2E0`)、文本桩 `mark2_discovery_label` (`0x44F6D0F8`) 及上游尾横幅 `Ver.04.23.w0\x00`（`0x4E10708..0x4E10715`，由 `identity` 终写覆盖为 `Ver.05.01.p1\x00`）。

2. 全部 6 处 `[0xC54, 0xC69)` 标签 ID 迁移触点（`delta = +0x35A` -> `[0xFAE, 0xFC3)`，避开 NFP `[0xC41, 0xCB2)` 与 Fenestra 固定串/r32 保留区间）：

| Touch ID | 所属区段 | 相对偏移 | 主图像 VA | 编码 / 字段 | 旧立即数 / 值 | 新立即数 / 值 | 语义 |
|---|---|---|---|---|---|---|---|
| `CW_ID0` | `appended-unit` | `unit+0x10F8` | `0x44F6D0F8` | `cmp` (`imm12`) | `0xC54` | `0xFAE` | `mark2_discovery_label` 下界比较 (`Load WAV from card`) |
| `CW_ID1` | `appended-unit` | `unit+0x1100` | `0x44F6D100` | `cmp` (`imm12`) | `0xC69` | `0xFC3` | `mark2_discovery_label` 上界比较（不含） |
| `CW_ID2` | `appended-unit` | `unit+0x2758` | `0x44F6E758` | `add` (`imm12`) | `0xC4F` | `0xFA9` | WAV 标签编号生成加基址（+5 对应 `[0xFAE..0xFC2]`） |
| `CW_ID3` | `appended-unit` | `unit+0x2AA4` | `0x44F6EAA4` | `cmp` (`imm12`) | `0xC54` | `0xFAE` | 次路径标签下界比较 |
| `CW_ID4` | `appended-unit` | `unit+0x2BAC` | `0x44F6EBAC` | `sub` (`imm12`) | `0xC55` | `0xFAF` | 次路径标签相对索引偏移计算 |
| `CW_ID5` | `appended-tables` | `tables+0xDC` | `0x44F64A3C` | `word32` | `0xC54` | `0xFAE` | 表区记录首个自定义 WAV 标签起始 ID（并按分类表 `class_off + id` 重填） |

---

## 6. EXPEED 7 对焦优化模型盘点（G05）

数据源：`refs/expeed7-models`（提交 `ba7270a658793eb3cb0d1136e5aa2241d54ccb0c`）的 `optimized_models/ipu/` 与 `optimized_models/neupro_s/`。覆盖 5 类 EXPEED 7 IPU 主体识别模型（剥离 64 B `Z8M1` 头 + 等长 body 写入，不改动记录头、`0x4B1E330`/`0x4B1E258` 登记表及尾部零填充）与 2 类 EXPEED 7 NeuPro-S 自动模式对象分类模型（`384x256 YUV INT16` 裸载荷等长覆盖），合计 15 个修改版文件与 1,920 种预设组合。全部字节按 `DataReplace` / `DataReplacement` 于身份终写前执行。

### 6.1 7 类模型目标偏移、结构长度与原厂基线哈希

| 类别 Key | 类别名称 | 引擎与输入 | 记录起点偏移 | 记录起点 VA | 头长 (`hdr`) | 载荷起点偏移 | 载荷起点 VA | 载荷长度 (`body`, B) | 尾填充 (B) | 记录总长 (B) | 原厂记录头 `sha256` (前 16 位) | 原厂载荷 `sha256` (前 16 位) | 默认推荐变体 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `700` | 人物识别 | IPU `384x256 RGB FP16` | `0x1ED0000` | `0x42030000` | `0xF0` (240) | `0x1ED00F0` | `0x420300F0` | 1,300,972 | 4 | 1,301,216 | `448b99b1d227bad7` | `1c3e9753aaf23635` | `opt` (`PCNNP700.BIN`) |
| `740` | 动物识别 | IPU `384x256 RGB FP16` | `0x2090000` | `0x421F0000` | `0xB0` (176) | `0x20900B0` | `0x421F00B0` | 1,165,636 | 12 | 1,165,824 | `389c45dbc25b2bb1` | `2cd4c959add30076` | `opt` (`PCNNP740.BIN`) |
| `744` | 鸟类识别 | IPU `384x256 RGB FP16` | `0x21B0000` | `0x42310000` | `0xB0` (176) | `0x21B00B0` | `0x423100B0` | 1,543,726 | 2 | 1,543,904 | `5f380e8579fa7c36` | `e8d371e77efc3035` | `v4` (`PCNNP744_V4.BIN`) |
| `750` | 车辆识别 | IPU `384x256 RGB FP16` | `0x2330000` | `0x42490000` | `0xB0` (176) | `0x23300B0` | `0x424900B0` | 1,130,110 | 2 | 1,130,288 | `2ca1da3d55754cb2` | `67e8ff4a578200a9` | `cal` (`PCNNP750_CAL.BIN`) |
| `754` | 飞机识别 | IPU `384x256 RGB FP16` | `0x2450000` | `0x425B0000` | `0xB0` (176) | `0x24500B0` | `0x425B00B0` | 1,540,550 | 10 | 1,540,736 | `d22684025b36eb43` | `66a34f2456804699` | `opt` (`PCNNP754.BIN`) |
| `qdata_ani` | 自动模式动物 | NeuPro-S `384x256 YUV INT16` | `0x1CAF7E0` | `0x41E0F7E0` | `0` | `0x1CAF7E0` | `0x41E0F7E0` | 1,083,248 | 0 | 1,083,248 | 无 | `418f21fae72c525a` | `v2` (`QDATA_ANI_V2.BIN`) |
| `qdata_veh` | 自动模式车辆 | NeuPro-S `384x256 YUV INT16` | `0x1BB0E30` | `0x41D10E30` | `0` | `0x1BB0E30` | `0x41D10E30` | 1,042,864 | 0 | 1,042,864 | 无 | `1a14b38f7905898d` | `v2` (`QDATA_VEH_V2.BIN`) |

### 6.2 全部 15 个修改版模型文件哈希、差异字节数与非整合清单项

| 类别 / 变体 | 文件名 | `.BIN` 文件大小 (B) | Z8M1 头 (B) | 文件 `sha256` | 写入载荷 `sha256` | 相对原厂变动字节 (B) | 目标 Next Modification ID | 证据状态 |
|---|---|---|---|---|---|---|---|---|
| `700:opt` | `PCNNP700.BIN` | 1,301,036 | 64 | `f5b0800857bbe9aacd9e4ae0ff8da704c2f79c941d11779a7a06bc94450df556` | `719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061` | 790,811 | `models.payload.700.opt` | `PARTIALLY_VERIFIED` |
| `740:opt` | `PCNNP740.BIN` | 1,165,700 | 64 | `7601c2aa6877a81c729c79a21ca12973ab5905f1f440818b9fd9cb29e3d15d1b` | `89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286` | 768,759 | `models.payload.740.opt` | `PARTIALLY_VERIFIED` |
| `744:v4` | `PCNNP744_V4.BIN` | 1,543,790 | 64 | `e8bdffbbd230db63e8e8d451afa4377cdabfc5ac3d24ea759d97af158d12694a` | `b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8` | 1,140,663 | `models.payload.744.v4` | `PARTIALLY_VERIFIED` |
| `744:v3_cal` | `PCNNP744_V3_CAL.BIN` | 1,543,790 | 64 | `8b1d904215e7e967e6b18e6097d199f826082a3f5f0309a88f6617147f927205` | `d829bd0ddc0ce7e0e60a9a5ef7d0488ffc7754e2efddfbf2b131a4109bd7c2a1` | 1,140,394 | `models.payload.744.v3_cal` | `PARTIALLY_VERIFIED` |
| `744:v3` | `PCNNP744_V3.BIN` | 1,543,790 | 64 | `76ac843ec014c259cb7078922aa7890ba89bbc3367da5d83ed853858c3ed2543` | `d9eb7e29b9b9de1f10445763a7952a6b8a8953de40c98b374b1eda563db508bd` | 1,140,391 | `models.payload.744.v3` | `PARTIALLY_VERIFIED` |
| `744:v2` | `PCNNP744_V2.BIN` | 1,543,790 | 64 | `608ef3d22fa15d9b7522d21735b3a87d3e41c13ae103de785b6c32a41c6b2196` | `de9703fcc8d1711a9121581140cf376c7fe25dbf46fc493ad38da2d95fb0e838` | 1,131,771 | `models.payload.744.v2` | `PARTIALLY_VERIFIED` |
| `750:cal` | `PCNNP750_CAL.BIN` | 1,130,174 | 64 | `a5f1bb540d83d3dc44338e595feca75d4634e9330ff0986d0fc70d9d7f150d0c` | `aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e` | 757,023 | `models.payload.750.cal` | `PARTIALLY_VERIFIED` |
| `750:opt` | `PCNNP750.BIN` | 1,130,174 | 64 | `943f6f89c3da241546383c5d0e1eefa3d5a7907597cddf041e5b227d3152992d` | `fc282213d349b7cf0c314a02b88b6a47bb4059e42ab42fdd799a445645971b3a` | 757,021 | `models.payload.750.opt` | `PARTIALLY_VERIFIED` |
| `754:opt` | `PCNNP754.BIN` | 1,540,614 | 64 | `ebfdf5c2a568799c7ecc74f3bfd0fadc8c0f325c96d1368c0e90c8034b332682` | `cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f` | 1,036,807 | `models.payload.754.opt` | `PARTIALLY_VERIFIED` |
| `qdata_ani:v2` | `QDATA_ANI_V2.BIN` | 1,083,248 | 0 | `1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d` | 同文件 `sha256` | 559,916 | `models.payload.qdata_ani.v2` | `PARTIALLY_VERIFIED` |
| `qdata_ani:cal` | `QDATA_ANI_CAL.BIN` | 1,083,248 | 0 | `45e9faaf433bed01e663691e1951ea7b65ad7c86b44629d6da04247623545bbd` | 同文件 `sha256` | 556,029 | `models.payload.qdata_ani.cal` | `PARTIALLY_VERIFIED` |
| `qdata_ani:v1` | `QDATA_ANI.BIN` | 1,083,248 | 0 | `a897c6798e7d9dbca3f23fb683c7c35a25c324baec45c4b67c53ab25525aade2` | 同文件 `sha256` | 556,027 | `models.payload.qdata_ani.v1` | `PARTIALLY_VERIFIED` |
| `qdata_veh:v2` | `QDATA_VEH_V2.BIN` | 1,042,864 | 0 | `70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e` | 同文件 `sha256` | 551,477 | `models.payload.qdata_veh.v2` | `PARTIALLY_VERIFIED` |
| `qdata_veh:cal` | `QDATA_VEH_CAL.BIN` | 1,042,864 | 0 | `ce48782809f706c3c978b9372a647d8d799be5959b291dfd3e58a86a6e455498` | 同文件 `sha256` | 539,549 | `models.payload.qdata_veh.cal` | `PARTIALLY_VERIFIED` |
| `qdata_veh:v1` | `QDATA_VEH.BIN` | 1,042,864 | 0 | `b8a6e29584106e06206bd24bda07dc279cb5e8eb9ef9da29965cb10f7119a018` | 同文件 `sha256` | 539,547 | `models.payload.qdata_veh.v1` | `PARTIALLY_VERIFIED` |

附：模型组合表 `model-combinations.json`（schema `z8-modfusion-model-combinations/v2`，`647,495` B，SHA-256 `69f42cb32f3d86cd877ca179a61685616d0af0ecd689b29cd2f5ea69351a6e60`）预计算 `2 × 2 × 5 × 3 × 2 × 4 × 4 = 1,920` 种组合的 Build ID、目标 MAIN 与升级包 SHA-256。仓库 `MANIFEST.json` 中 4 个明确保持原厂的辅助模型（`PCNNP 770`、`PCNNP 720`、`PCNNP 760` 场景光照分类器、`PCNNP 710` 眼部热图）与 5 个需运行时管线或宿主接口才能接入的新增模型（`BIRDNP` `556,032` B、`FACENP` `849,088` B、`FACENP_V2` `853,952` B、`LAND5MDL` `29,984` B、`FACEMDL_A1A` `106,592` B）均未修改固件。

---

## 7. 7 项跨上游整合修改（INTEGRATION_DERIVED，G06..G12）

全部跨上游整合与原生跳板均落于经 `CodeAllocator` 核验的零执行区 `main.zero.region.01` (`[0x40A32000, 0x40A40F00)`，文件偏移 `[0x8D2000, 0x8E0F00)`，`61,184` B)，严格遵守 `0x1000` 边界取整（`cwburst` 为 `0x200`）、全零前镜像、ARM64 `±128 MiB` 跳转量程、低于启动拷贝终点 `0x40C00000`，且不落入 RAM 别名窗口 `[0x4B13000, 0x4DC0000)`。

### 7.1 `spaf_relocation`（G06）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/relocate.py`、`audit/windows.py`；目标 Next 模块：`integration/composers/spaf_relocation.py`（Feature `integration.spaf_relocation`）。
- 操作类型：`CodeRelocation` / `BranchRelocation` / `TableTransform`。
- 依赖与冲突：依赖 `fenestra.pure_el1`（提供 `boot-copy-extended-40c00000`）与 `spaf`；解决 `range:0x401A0000-0x401E6000` 占用冲突（规则 R08 -> target R09）。
- 精确修改：
  1. `int.spaf_reloc.core`：`core_lite.bin`（1,552 B，`bddb329f...`）从 `0x401A0000` 迁至 `0x40A32000..0x40A32610`（文件偏移 `0x8D2000..0x8D2610`，按 `0x1000` 取整）；内部修改 0 个 4 字节字；关联 `spaf.unit.core` (`supersedes`)。
  2. `int.spaf_reloc.arena`：`arena_v35.bin`（7,600 B，`68f01f1c...`）从 `0x401E4000` 迁至 `0x40A33000..0x40A34DB0`（文件偏移 `0x8D3000..0x8D4DB0`，按 `0x1000` 取整）；内部重编码 40 个绝对引用 4 字节字；关联 `spaf.unit.arena` (`supersedes`)。
  3. 外部指向调整：重编码 33 个 SPAF 钩子（后续 32 个由 `spaf_menu_filter` 剔除）、2 处 spans（`0x1CE130`、`0xDD911C`）、3 处 patches（`P00` `0x403852C4 -> 0x40A34D50`、`P01` `0x40DFF688 -> 0x40A33000`、`P16` `0x40F414DC -> 0x40A333E0`）。
- 证据与测试：`VERIFIED`（旧版 `tests/test_relocate.py` 6 项、`tests/test_windows.py` 4 项、Golden Baseline 逐字节吻合；目标 `tests/integration/test_integration_composers.py`）。

### 7.2 `spaf_menu_filter`（G07）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/menus.py`；目标 Next 模块：`integration/composers/spaf_menu_filter.py`。
- 操作类型：`ConditionalModification` / `CodeInjection`（剔除直通桩、保留冲突项）。
- 依赖与冲突：依赖 `fenestra.pure_el1` 与 `spaf`；覆盖规则 R10（`id:menu-rows`）与 R11（`Language35` `conflict.spaf.lang35.001`）。
- 精确修改与前置核验：
  1. `int.spaf_menu.menu_sites_guard`：校验 `0x403DB694` (`0x27B694`, 64 B) 与 `0x403AF53C` (`0x24F53C`, 8,192 B) 在 `fenestra_base_main` 中逐字节等于 `stock_main.bi`。
  2. `int.spaf_menu.assets_guard`：校验 SPAF 8 段静态资产与 Fenestra 写集零交叠。
  3. `int.spaf_menu.drop_32_stubs`：将 32 个 `Fenestra-lite` 直通桩钩子（对应 `core+0/200/204/208/220/232/256/272`，见 §4.3 `H00, H02..H32`）标为 `SUPERSEDED_BY_INTEGRATION` 不写盘，仅保留 `H01` (`0x4032E130`)。
  4. `int.spaf_menu.keep_lang35`：跳过 SPAF `S28` (`0x4327C6B8` / `0x311C6B8`, 8 B, `0ce1204300000000`)，保留 Fenestra `Language35` 目录项。
- 证据与测试：`VERIFIED`（旧版 `tests/test_menus.py` 7 项；目标 `tests/integration/test_integration_composers.py`）。

### 7.3 `extbank_persistence`（G08）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/extbank.py`；目标 Next 模块：`integration/composers/extbank_persistence.py`。
- 操作类型：`StructureFieldModification` / `InstructionPatch`（结构字段回归 + 保存桩事务作废）。
- 依赖与冲突：强制伴随 `spaf` 启用（禁止在 Next 架构中独立关闭）；覆盖 `conflict.settings.persistence.001` 与 `conflict.extbank.toggle_stub.001`。
- 精确修改点：
  1. `int.extbank.drop_carriers`：强行剔除（`supersedes`）SPAF `P22..P25` 4 条 `carrier_*` 重定向写操作，保证 `DS 0x0200054B` (`0x4400B838` / `0x3EAB838`) 与 `DS 0x02001D76` (`0x44013788` / `0x3EB3788`) 的 `storage_ptr`（+8 B）与 `defaults_template_ptr`（+16 B）逐字节等于原厂（`P22` `0x44013790`: `f402d7030a000000`、`P23` `0x44013798`: `c4930344`、`P24` `0x4400B840`: `c881d4030a000000`、`P25` `0x4400B848`: `f0e30244`）。
  2. `int.extbank.neutralize_toggle_stub`：作废重定位后 `arena+0x3E0`（`0x40A333E0`）保存桩内偏移 `+0x44` 处即 `arena+0x424`（VA `0x40A33424`，文件偏移 `0x8D3424`，4 B）对原厂设置事务 `SETTINGS_ACQUIRE_VA = 0x41014524` 的 `bl` 调用，将 `0x94178440` (`bl 0x41014524`) 改写为 `0xAA1F03E0` (`mov x0, xzr`)，防止借用被挪用的 DS 项破坏扩展拍摄菜单库持久位。
- 证据与测试：`PARTIALLY_VERIFIED`（旧版 `tests/test_extbank.py` 5 项、`assert_extbank_integrity` 通过、历史 `0xF9CAEA98` 真机按阶段签收但标注 A/B 切换限制；目标 `tests/integration/test_integration_composers.py`）。

### 7.4 `text_resolver_chain`（G09）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/chain.py`、`audit/stringids.py`；目标 Next 模块：`integration/composers/text_chain.py`。
- 操作类型：`HookChain` + `Trampoline` + `BranchRelocation` + `InstructionPatch` + `DataReplacement`。
- 依赖与冲突：依赖 `fenestra.pure_el1`、`spaf`、`card_wav`；解决三方共享 `0x4032E130` 入口（R01 -> `conflict.text.resolver.chain.001`）与字符串 ID 碰撞（R07 `id:3137` 与 `[0xC54, 0xC69)`）。
- 完整调用链路径：`0x4032E130` (`b 0x44F6D0F8`) -> CardWAV 入口 `0x44F6D0F8`（命中 `[0xFAE, 0xFC3)` 处理并返回，未命中由 `0x44F6D10C` 跳向 `0x40A32040`）-> SPAF 入口 `0x40A32040`（命中 `0xFAD` 等处理并返回，未命中由 `0x40A32068` 跳向 `0x40A35000`）-> 解栈跳板 `0x40A35000`（32 B，恢复参数并退 48 B 栈帧后尾跳 `0x401EC618`）-> Fenestra 纯 EL1 处理器 `0x401EC618`（命中 `[0x1F40, 0x1F4B)`/`[0x1F50, 0x1F70)` 则返回，未命中尾跳 `0x401FDD80` 重放原厂首条指令 `mov x9, #0xac48` 返回原厂 `0x4032E134` `0xD299AB88`）。
- 精确修改点：
  1. `int.chain.head` (`0x4032E130`, `0x1CE130`, 4 B)：底座前镜像 `0x17FAF93A` (`3af9fa17`) -> `0x1530FBF2` (`f2fb3015` `b 0x44F6D0F8`)，并前置断言 `0x4032E134 == 0xD299AB88`。
  2. `int.chain.cardwav_miss` (`0x44F6D10C`, `0x4E0D10C`, 4 B)：重编码 CardWAV 追加单元内落空分支 -> `0x16EB13CD` (`b 0x40A32040`)（替代原厂续跳 `0x4032E134`）。
  3. `int.chain.spaf_miss` (`0x40A32068`, `0x8D2068`, 4 B)：重编码重定位 `core_lite+0x68` 落空分支 -> `0x14000BE6` (`b 0x40A35000`)。
  4. `int.chain.shim` (`0x40A35000..0x40A35020`, `0x8D5000`, 32 B，全零前镜像，`0x1000` 取整)：完整 8 条 AArch64 指令为 `mov w0, w21` (`e003152a`)、`mov w1, w22` (`e103162a`)、`mov x2, x20` (`e20314aa`)、`mov x3, x19` (`e30313aa`)、`ldp x20, x19, [sp, #0x20]` (`f44f42a9`)、`ldp x22, x21, [sp, #0x10]` (`f65741a9`)、`ldp x29, x30, [sp], #0x30` (`fd7bc3a8`)、`b #0x401ec618` (`7fddde17`)。
  5. `int.chain.string_ids`：迁移 SPAF `id:3137` 18 处触点为 `0xFAD`（见 §4.4）及 CardWAV 6 处触点 `[0xC54, 0xC69) -> [0xFAE, 0xFC3)`（见 §5.2）。
- 证据与测试：`VERIFIED`（旧版 `tests/test_chain.py` 9 项、`tests/test_stringids.py` 17 项、QEMU-S2 `0x401EC618` 断点命中；目标 `tests/integration/test_unicorn_execution.py` 栈平衡测试）。

### 7.5 `nraw_equivalent_hook`（G10）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/nraw.py`；目标 Next 模块：`integration/composers/nraw_hook.py`。
- 操作类型：`HookInstall` / `Hook` + `Trampoline` / `CodeInjection`。
- 依赖与冲突：依赖 `fenestra.pure_el1` 与 `spaf`；联合解决 `R12` (`0x40F3E78C` 落入 `S23` AF blob，规则 `conflict.nraw.derived_update.001`) 与 `R15` (`0x40F3D814` 接管，规则 `conflict.nraw.hook.001`)。批量路径 `0x40F38EA8 -> 0x409514D8` 在 blob 之外原样保持。
- 精确修改点：
  1. `int.nraw.hook` (`0x40F3D814`, `0xDDD814`, 4 B)：SPAF `S23` blob 内等价写入 `[x19, #0x378]` 位点前镜像 `0xB9037A60` (`607a03b9` `str w0, [x19, #0x378]`) -> `0x17EBE1FB` (`fbe1eb17` `b #0x40a36000`)；校验 `0x40F3D818` 跳往 blob 收尾 `0x40F4101C`。
  2. `int.nraw.shim` (`0x40A36000..0x40A36028`, `0x8D6000`, 40 B，全零前镜像，`0x1000` 取整)：拷贝自底座 `0x40951510` 处理器并重编码尾跳到 `0x40F4101C`，完成 `{0:0, 1:1, 2:1, 3:0}` 映射（Fine->High、Basic->Normal）：`mov w8, w0` (`e803002a`)、`cmp w8, #2` (`1f090071`)、`b.eq #0x40a3601c` (`a0000054`)、`cmp w8, #3` (`1f0d0071`)、`b.ne #0x40a36020` (`81000054`)、`mov w8, #0` (`08008052`)、`b #0x40a36020` (`02000014`)、`mov w8, #1` (`28008052`)、`str w8, [x19, #0x378]` (`687a03b9`)、`b #0x40f4101c` (`fe2b1414`)。
- 证据与测试：`VERIFIED`（旧版 `tests/test_nraw.py` 2 项；目标 `tests/integration/test_unicorn_execution.py`）。

### 7.6 `liveguard`（G11）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/liveguard.py`；目标 Next 模块：`integration/composers/liveguard.py`。
- 操作类型：`HookInstall` / `Hook` + `Trampoline` / `CodeInjection`。
- 依赖与冲突：依赖 `fenestra.pure_el1`（`live_shutter` `runtime`/`wanted`）与 `card_wav`；解决规则 R16（`conflict.cardwav.liveguard.001`）。
- 精确修改点：
  1. `int.liveguard.hook` (`0x44F6C330`, `0x4E0C330`, 4 B)：CardWAV `m2_api+0x50`（`0x44F6C2E0+0x50`）处前镜像 `0xB85F4268` (`68425fb8` `ldur w8, [x19, #-0xc]`) -> `0x16EB2B34` (`342beb16` `b #0x40a37000`)。
  2. `int.liveguard.shim` (`0x40A37000..0x40A37024`, `0x8D7000`, 36 B，全零前镜像，`0x1000` 取整)：9 条指令为 `str x0, [sp, #-0x10]!` (`e00f1ff8`)、`bl #0x4019f020` (`07a0dd97`)、`bl #0x4019fb10` (`c2a2dd97`)、`cbz w0, #0x40a37018` (`60000034`)、`ldr x0, [sp], #0x10` (`e00741f8`)、`b #0x44f6c654` (`90d51415` 返回 `m2_api` 零退出口让 Fenestra 接管)、`ldr x0, [sp], #0x10` (`e00741f8`)、`ldur w8, [x19, #-0xc]` (`68425fb8`)、`b #0x44f6c334` (`c5d41415` 回原路径播放 WAV)。
- 证据与测试：`PARTIALLY_VERIFIED`（旧版 `tests/test_liveguard.py` 12 项及 Unicorn 测试通过，真机未做全覆盖极端连拍组合；目标 `tests/integration/test_unicorn_execution.py`）。

### 7.7 `cwburst`（G12）

- 来源类别：`INTEGRATION_DERIVED`；旧版路径：`src/z8aio/cwburst.py`；目标 Next 模块：`integration/composers/cwburst.py`。
- 操作类型：5 处 `HookInstall`/`InstructionPatch` + 3 段 `Trampoline`/`CodeInjection`。
- 依赖与冲突：依赖 `card_wav` 与 `fenestra.pure_el1`；解决规则 R17 (`0x44F6C3D8`)、R18 (`0x44F6C44C`)、R19 (`0x44F6C454`)、R20 (`0x40F9D00C` -> `conflict.cardwav.burst.001`) 与 R21 (`0x40F9D06C`)。将循环连拍 `kind` 从仅限 `6` 扩展为原厂 A–E 快门音集合 `{6, 13, 17, 21, 25}`（位掩码 `0x2222040`），恢复槽 `kind` 实际加载并把释放点从单帧帘级 stop 迁至唯一清 `0xA03BC7014` 的拍摄序列收尾入口。
- 精确修改点：
  1. `int.cwburst.gate1` (`0x44F6C3D8`, `0x4E0C3D8`, 4 B)：`0xF100191F` (`cmp x8, #6`) -> `0x16EB2F8A` (`b #0x40a38200`)。
  2. `int.cwburst.gate2` (`0x44F6C44C`, `0x4E0C44C`, 4 B)：`0xF100191F` (`cmp x8, #6`) -> `0x16EB2F7D` (`b #0x40a38240`)。
  3. `int.cwburst.kind_const` (`0x44F6C454`, `0x4E0C454`, 4 B)：`0x528000CB` (`mov w11, #6`) -> `0xB940000B` (`ldr w11, [x0]`)。
  4. `int.cwburst.frame_stop_revert` (`0x40F9D00C`, `0xE3D00C`, 4 B)：CardWAV `0x14FF3F1C` (`b #0x44f6cc7c`) -> 还原原厂 `0xD28E0129` (`movz x9, #0x7009`)。
  5. `int.cwburst.seq_end_hook` (`0x40F9D06C`, `0xE3D06C`, 4 B)：原厂/底座 `0xD28E0288` (`mov x8, #0x7014`) -> `0x17EA6C85` (`b #0x40a38280`)。
  6. `int.cwburst.shim_a` (`0x40A38200..0x40A3822C`, `0x8D8200`, 占 64 B 槽 / 实际代码 44 B，`0x200` 取整)：测试 `x8 <= 0x1F` 与 `(1 << x8) & 0x2222040`，命中置 `x8 = 6` 后 `cmp x8, #6` 并 `b #0x44f6c3dc`（11 条指令 `1f7d00f1..6dd01415`）。
  7. `int.cwburst.shim_b` (`0x40A38240..0x40A3826C`, `0x8D8240`, 占 64 B 槽 / 实际代码 44 B)：同上逻辑测试后 `b #0x44f6c450`（11 条指令 `1f7d00f1..7ad01415`）。
  8. `int.cwburst.shim_c` (`0x40A38280..0x40A382B8`, `0x8D8280`, 占 64 B 槽 / 实际代码 56 B，窗口总预留至 `0x40A382C0` 共 192 B)：加载 `0xA04B9594` 检查 `cxx_enabled && !cxx_release`，置 `cxx_release=1` 并递增 `cxx_stops`，重放 `mov x8, #0x7014` 后 `b #0x40f9d070`（14 条指令 `89b292d2..6f931514`）。
- 证据与测试：`PARTIALLY_VERIFIED`（旧版 `tests/test_cwburst.py` 8 项及 Capstone 验证通过，`0xF9CAEA98` 在 Z8 真机 D5 连拍快门音确认签收；目标 `tests/integration/test_unicorn_execution.py`）。

---

## 8. ModFusion 原生特征修改（MODFUSION_NATIVE，G13..G14）

### 8.1 `spaf_defaults`（G13）

- 来源类别：`MODFUSION_NATIVE`；旧版路径：`src/z8aio/spaf_defaults.py`；目标 Next 模块：`features/native/spaf_defaults/`（Feature `native.spaf_defaults`）。
- 操作类型：3 处 `HookInstall` / `Hook` + 1 处 `Trampoline` / `CodeInjection`。
- 依赖与冲突：依赖 `spaf.single_point_subject_detection`（需先落地 `S23` AF blob）与 `boot-copy-extended-40c00000`；覆盖规则 R22 (`0x40F411E8`)、R23 (`0x40F413B0`)、R24 (`0x40F41468`)。前置核验 `0x40F41208` 与 `0x40F414F8` 字面量为 `0x0A03D49D04`，并校验表区 `0x4327A528` 照片 10 位 OR 等于 `0x5FF`、`0x4327A92C` 视频 7 位 OR 等于 `0x6F1`。
- 精确修改点：
  1. `native.spaf_defaults.gate_hook` (`0x40F411E8`, `0xDE11E8`, 4 B)：`S23` blob 内前镜像 `0xB94005C9` (`ldr w9, [x14, #4]`) -> `0x17EBDB86` (`b #0x40a38000`)；返回 `0x40F411EC`。
  2. `native.spaf_defaults.menu_populate_hook` (`0x40F413B0`, `0xDE13B0`, 4 B)：前镜像 `0x7106AD1F` (`cmp w8, #0x1ab`) -> `0x17EBDB24` (`b #0x40a38040`)；返回 `0x40F413B4`。
  3. `native.spaf_defaults.menu_toggle_hook` (`0x40F41468`, `0xDE1468`, 4 B)：前镜像 `0x7106AD1F` (`cmp w8, #0x1ab`) -> `0x17EBDB06` (`b #0x40a38080`)；返回 `0x40F4146C`。
  4. `native.spaf_defaults.shim` (`0x40A38000..0x40A380C0`, `0x8D8000`, `192` B = 3 × 64 B，全零前镜像，`0x1000` 取整)：3 段对称懒初始化跳板（起始 `0x40A38000`、`0x40A38040`、`0x40A38080`），均原子检查 `0xA03D49D04` 幻数 `'ZAF2'` (`0x3246415A`)，若非 `'ZAF2'` 且 `+4`（照片）与 `+8`（视频）全零则写入 `0x5FF` 与 `0x6F1` 并原子提交 `'ZAF2'`，若用户已有非零旧配置则保留并仅补盖 `'ZAF2'`，随后重放被替指令并跳回各自返回点。
- 证据与测试：`VERIFIED`（旧版 `tests/test_spaf_defaults.py` 5 项，Z8 真机与 `z8-qemu` 拍摄就绪均已核验照片 10 项/视频 7 项默认全开及关闭持久化；目标 `tests/integration/test_native_features.py`、`tests/integration/test_unicorn_execution.py` 6 场景）。

### 8.2 `identity`（G14）

- 来源类别：`MODFUSION_NATIVE`；旧版路径：`src/z8aio/identity.py`、`envelope.py`；目标 Next 模块：`features/native/identity/`（Feature `native.identity`）。
- 操作类型：`IdentityUpdate` / `FirmwareIdentityModification` + 1 处前置守恒断言。
- 依赖与冲突：必须排在全部代码、模型、整合与追加写之后执行，Build ID 必须全流程最后写入；作为唯一终写者覆盖 `fenestra`、`spaf`、`card-wav` 全部身份字节（规则 R03..R06、R13、R14）。
- 精确修改点与守恒位点（默认 `version = "05.01.p1"`）：
  1. `native.identity.crc16_guard` (`0x410129D0`, `0xEB29D0`, 4 B)：只读断言不可变，在 `stock` / `base` / `golden` 均恒为 `0xd2ffff17`（规则 R06）。
  2. `native.identity.pub_ver` (`0x410129FC`, `0xEB29FC`, 12 B)：前镜像（底座 `04.17`）`08868652c825a672e9068052`（原厂 `08668652c825a67229068052`）-> `08a68652c805a67229068052`（3 条指令：`movz w8, #0x3530; movk w8, #0x302e, lsl #16; movz w9, #0x31` 即 `"05.01"`）。
  3. `native.identity.runtime` (`0x4164AA90`, `0x14EAA90`, 9 B)：前镜像（底座）`30342e31372e703000` (`04.17.p0\x00`) -> `30352e30312e703100` (`05.01.p1\x00`)。
  4. `native.identity.trailer` (`0x44F64954`, `0x4E04954`, 9 B)：前镜像（底座）`30342e31372e703000` (`04.17.p0\x00`) -> `30352e30312e703100` (`05.01.p1\x00`)。
  5. `native.identity.tail_banner` (`0x44F70708..0x44F70715`, `len(main)-13 = 0x4E10708`, 13 B)：覆盖 `card-wav` 带入的 `5665722e30342e32332e773000` (`Ver.04.23.w0\x00`) -> `5665722e30352e30312e703100` (`Ver.05.01.p1\x00`)。
  6. `native.identity.build_id` (`0x401FE060`, `0x9E060`, 4 B)：公式 `LE32(SHA256(image_with_zeroed_field)[:4]) | 0x01000000`；底座 `0xB5D0BEF5` (`f5bed0b5`) -> 默认推荐版 `0xF9CAEA98`（小端字节 `98eacaf9`）或无模型基础版 `0x97D1176C`（`6c17d197`）。
  7. 容器层关联（`envelope.repack`）：写入模块名 `eg2070_0501p1.bi\x00\x00\x00`（body `[112:128]`）并重算 EG CRC16 与全包 CRC16/头摘要。
- 证据与测试：`VERIFIED`（旧版 `tests/test_identity.py` 10 项、`tests/test_compose.py` 双跑确定性与 `verify_package_bytes` 容器解封；目标 `tests/integration/test_native_features.py`）。

---

## 9. rules/reconciliation.json 全部 24 条规则到 policies/conflicts.yaml 映射

经对比 `rules/reconciliation.json`（24 条条目，记为 `R01..R24`）与当前过渡骨架中的 `policies/conflicts.yaml`（13 条记录），逐条核对结论如下：

1. 已有精确位点一对一映射：11 条（`R01..R05`、`R11..R13`、`R15`、`R16`、`R20`）。
2. 当前 `policies/conflicts.yaml` 尚未迁移收录：`13` 条（`R06..R10`、`R14`、`R17..R19`、`R21..R24`，其中 `R17/R18/R19/R21` 语义属于连拍修复组、`R14` 属于尾部身份横幅组，必须在 Stage 5 全部补入 `policies/conflicts.yaml` 以实现 24 条规则零遗漏）。
3. 仅存在 `policies/conflicts.yaml` 而不见于 `reconciliation.json` 的 2 条新增语义/重定位后策略：`conflict.settings.persistence.001`（靶点 `symbol_id: settings.storage.entry_table`）与 `conflict.extbank.toggle_stub.001`（靶点 `range:0x40A33000-0x40A35000`）。

| 对账索引 | 原 `site` | 原 `rule` | 参与方 (`parties`) | 旧规则处置摘要 | 对应 `policies/conflicts.yaml` ID | Next 冲突分类与策略 | 当前映射状态与 Stage 5 目标 ID |
|---|---|---|---|---|---|---|---|
| `R01` | `va:0x4032E130` | `R2` | `fenestra`, `cardwav`, `spaf`, `z8aio/chain` | 三方文本解析链 `cardwav -> spaf -> shim -> 0x401EC618` | `conflict.text.resolver.chain.001` | `COMPOSABLE` / `CHAIN` (`executor_implemented: true`) | 已映射 (`conflict.text.resolver.chain.001`) |
| `R02` | `range:0x401680E8-0x401680F0` | `R3` | `cardwav` | BSS 尺寸字段 `+8192`；无底座冲突时直落，字节冲突阻断 | `conflict.boot.bss.size.001` | `COMPOSABLE` / `COMPOSE` (`executor_implemented: false`) | 已映射 (`conflict.boot.bss.size.001`，待补实施态检查) |
| `R03` | `range:0x410129FC-0x41012A08` | `R4` | `fenestra`, `spaf`, `cardwav`, `z8aio/identity` | 上游跳过，`identity` 终写公共版本指令族 | `conflict.identity.pub_ver.001` | `MUTUALLY_EXCLUSIVE` / `OVERRIDE` (`winner: identity`) | 已映射 (`conflict.identity.pub_ver.001`) |
| `R04` | `range:0x4164AA90-0x4164AA99` | `R4` | `fenestra`, `spaf`, `cardwav`, `z8aio/identity` | 上游跳过，`identity` 终写运行身份串 | `conflict.identity.runtime.001` | `MUTUALLY_EXCLUSIVE` / `OVERRIDE` (`winner: identity`) | 已映射 (`conflict.identity.runtime.001`) |
| `R05` | `range:0x44F64954-0x44F6495D` | `R4` | `fenestra`, `spaf`, `cardwav`, `z8aio/identity` | 上游跳过，`identity` 终写尾身份串 | `conflict.identity.trailer.001` | `MUTUALLY_EXCLUSIVE` / `OVERRIDE` (`winner: identity`) | 已映射 (`conflict.identity.trailer.001`) |
| `R06` | `va:0x410129D0` | `R4` | `z8aio/identity` | CRC16 邻域 (`0xd2ffff17`) 守恒，禁上游覆写 | `UNMAPPED_IN_POLICIES_YAML` | `MUTUALLY_EXCLUSIVE` / `GUARD` (`PROTECTED` 区域不变式) | Stage 5 增补 `conflict.identity.crc16_hood.001` |
| `R07` | `id:3137` | `R6` | `spaf`, `nfp`, `fenestra` | `id:3137 (0xC41)` 迁 `0xFAD`（18 触点）并协同 `[0xFAE, 0xFC3)` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `RELOCATE` (`IdAllocator`) | Stage 5 增补 `conflict.string_id.3137.001` |
| `R08` | `range:0x401A0000-0x401E6000` | `R6` | `spaf`, `fenestra` | SPAF 原窗与 r32 显示库/扩展菜单整窗重叠，强迫换窗 | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `RELOCATE` (`CodeAllocator`) | Stage 5 增补 `conflict.spaf.window_overlap.001` |
| `R09` | `range:0x40A32000-0x40A40F00` | `R6` | `spaf`, `z8aio/chain`, `z8aio/nraw`, `z8aio/liveguard`, `z8aio/spaf_defaults`, `z8aio/cwburst` | 零区资源共同划片且受 `0x40C00000` 与 RAM 别名排斥保护 | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `ALLOCATE` (`OccupancyMap` + `CodeAllocator`) | Stage 5 增补 `conflict.code_cave.region_01.001` |
| `R10` | `id:menu-rows` | `R5` | `fenestra`, `spaf`, `cardwav` | 三方菜单行表/事件表/custom state 指针实测零交叠直落 | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `COEXIST` (`ResourceSlot` 无重叠断言) | Stage 5 增补 `conflict.menu.rows_coexistence.001` |
| `R11` | `range:0x4327C6B8-0x4327C6C0` | `R4` | `spaf`, `fenestra` | 跳过 SPAF 指针，保留 r32 `Language35` 目录项 | `conflict.spaf.lang35.001` | `MUTUALLY_EXCLUSIVE` / `OVERRIDE` (`winner: fenestra`) | 已映射 (`conflict.spaf.lang35.001`) |
| `R12` | `va:0x40F3E78C` | `R7` | `spaf`, `fenestra` | `S23` AF blob 覆盖底座 N-RAW 钩，经 `nraw_equivalent_hook` 恢复 | `conflict.nraw.derived_update.001` | `COMPOSABLE` / `TRANSFORM` (`winner: spaf` + 恢复跳板) | 已映射 (`conflict.nraw.derived_update.001`) |
| `R13` | `range:0x401FE060-0x401FE064` | `R4` | `fenestra`, `z8aio/identity` | `identity` 最后计算并覆写 Build ID（`0xB5D0BEF5 -> 0xF9CAEA98`） | `conflict.identity.build_id.001` | `MUTUALLY_EXCLUSIVE` / `OVERRIDE` (`winner: identity`) | 已映射 (`conflict.identity.build_id.001`) |
| `R14` | `range:0x44F70708-0x44F70715` | `R4` | `cardwav`, `z8aio/identity` | 变长尾横幅 `Ver.04.23.w0` 由 `identity` 终写为 `Ver.05.01.p1` | `UNMAPPED_IN_POLICIES_YAML` | `MUTUALLY_EXCLUSIVE` / `OVERRIDE` (`winner: identity`) | Stage 5 增补 `conflict.identity.tail_banner.001` |
| `R15` | `va:0x40F3D814` | `R2` | `spaf`, `z8aio/nraw` | 挂钩 `S23` blob 等价存储位点 `str w0, [x19,#0x378]` 至 `0x40A36000` | `conflict.nraw.hook.001` | `COMPOSABLE` / `CHAIN` (`executor_implemented: true`) | 已映射 (`conflict.nraw.hook.001`) |
| `R16` | `va:0x44F6C330` | `R2` | `cardwav`, `z8aio/liveguard` | 挂钩 `m2_api+0x50` 至 Live 录音保护跳板 `0x40A37000` | `conflict.cardwav.liveguard.001` | `COMPOSABLE` / `CHAIN` (`executor_implemented: true`) | 已映射 (`conflict.cardwav.liveguard.001`) |
| `R17` | `va:0x44F6C3D8` | `R2` | `cardwav`, `z8aio/cwburst` | 挂钩 `cxx_pending` kind 门至集合测试跳板 `0x40A38200` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `CHAIN` (`cwburst` 组) | Stage 5 增补 `conflict.cardwav.burst_gate1.001` |
| `R18` | `va:0x44F6C44C` | `R2` | `cardwav`, `z8aio/cwburst` | 挂钩 `bootstrap` kind 门至集合测试跳板 `0x40A38240` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `CHAIN` (`cwburst` 组) | Stage 5 增补 `conflict.cardwav.burst_gate2.001` |
| `R19` | `va:0x44F6C454` | `R2` | `cardwav`, `z8aio/cwburst` | 恢复槽 `kind` 常量为 `ldr w11, [x0]` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `TRANSFORM` (`cwburst` 组) | Stage 5 增补 `conflict.cardwav.burst_slot_kind.001` |
| `R20` | `va:0x40F9D00C` | `R2` | `cardwav`, `z8aio/cwburst` | 还原帘级 stop 钩为原厂 `movz x9, #0x7009` 并迁释放点 | `conflict.cardwav.burst.001` | `COMPOSABLE` / `CHAIN` (`executor_implemented: true`) | 已映射 (`conflict.cardwav.burst.001`) |
| `R21` | `va:0x40F9D06C` | `R7` | `z8aio/cwburst` | 挂钩唯一序列收尾函数至释放跳板 `0x40A38280` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `CHAIN` (`cwburst` 组) | Stage 5 增补 `conflict.cardwav.burst_seq_end.001` |
| `R22` | `va:0x40F411E8` | `R2` | `spaf`, `z8aio/spaf_defaults` | AF 门控入口挂接默认全开跳板 `0x40A38000` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `CHAIN` (`spaf_defaults` 组) | Stage 5 增补 `conflict.spaf_defaults.af_gate.001` |
| `R23` | `va:0x40F413B0` | `R2` | `spaf`, `z8aio/spaf_defaults` | 菜单绘制入口挂接默认全开跳板 `0x40A38040` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `CHAIN` (`spaf_defaults` 组) | Stage 5 增补 `conflict.spaf_defaults.menu_populate.001` |
| `R24` | `va:0x40F41468` | `R2` | `spaf`, `z8aio/spaf_defaults` | 菜单切换入口挂接默认全开跳板 `0x40A38080` | `UNMAPPED_IN_POLICIES_YAML` | `COMPOSABLE` / `CHAIN` (`spaf_defaults` 组) | Stage 5 增补 `conflict.spaf_defaults.menu_toggle.001` |
| 策略独有 1 | `symbol_id: settings.storage.entry_table` | `R7` (语义) | `spaf`, `extbank` | 剔除 DS `0x0200054B`/`0x02001D76` 4 条 `carrier_*` 重定向 | `conflict.settings.persistence.001` | `INCOMPATIBLE -> TRANSFORM` (`winner: extbank`) | `policies/conflicts.yaml` 已就位 |
| 策略独有 2 | `range:0x40A33000-0x40A35000` | `R7` (语义) | `spaf`, `extbank` | 将重定位后 `arena+0x424` 保存桩调用改为 `mov x0, xzr` | `conflict.extbank.toggle_stub.001` | `INCOMPATIBLE -> TRANSFORM` (`extbank_persistence`) | `policies/conflicts.yaml` 已就位 |
