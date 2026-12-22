# 基线版本固定记录（BASELINE）

日期：2026-12-08。2026-12-11 新增 expeed7-models 子模块并重冻结 04.06.p1，2026-12-12 更新真机验证状态、并将固件身份改版为 05.00.p1（内容与 04.06.p1 相同）重冻结。本文件记录整合输入的全部固定版本事实。子模块一律按提交哈希固定。

2026-12-13 把 fenestra-z8 子模块升到 V71.7-r31，把固件身份改为 05.01.p1 重新冻结，并完成 z8-qemu 核验与真机分阶段验证 D1 到 D7。05.01.p1 的产物和验证状态见下文「合成产物冻结」一节。

2026-12-14 新增 nikon-slot-manager 与 lut-to-np3 两个子模块，供图形界面程序离线内嵌配套工具，固件冻结值不变。

2026-12-15 图形界面程序新增内嵌 NikonFirmwarePatch v0.5.1 发布的后期 F LUT 压缩包（`build/inputs/lut/NikonFirmwarePatch-v0.5.1-F-LUT.zip`，1,586,899 字节，SHA-256 `a88ecb13365f6c16b777d755e80a4ce7e1dcd8ee0de2351329a5afdb005eed92`，GPL-3.0-only）。该文件不入 git，构建前从 NikonFirmwarePatch 的 v0.5.1 Release 下载放入。

2026-12-15 把 fenestra-z8 子模块升到 V71.7-r32（tag `v71.7-r32`），固件身份保持 05.01.p1 重新冻结。版本号不变，所以升级包、补丁与组合表的文件名都和 r31 底座的上一冻结（Build ID `0x3F36A3C0`）相同，两版靠 Build ID 与 SHA-256 区分。新冻结的默认推荐组合 Build ID 是 `0x81EF5A99`。该冻结没有做真机验证，当时 `release-manifest.json` 的 `device_verified` 为 `false`。设计与实施计划见 `docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md` 与 `docs/superpowers/plans/2026-12-15-fenestra-z8-V71.7-r32-integration.md`。

2026-12-15 用户在 z8-qemu 与 Nikon Z8 真机上核验 Build ID `0xF9CAEA98`（默认推荐组合，r32 底座加自动模式对象分类模型），按阶段确认后签收，2026-12-16 把 `release-manifest.json` 的 `device_verified` 改为 `true`。这次真机验证不是严谨的全覆盖测试，没有逐项结论，D8 场景 4 未通过，发现的问题记在 `docs/manual-verification.md` 第九节与 `README.md` 的「已知限制」。

2026-12-20 把 NikonFirmwarePatch 子模块升到 v0.5.2，并新增 z8-extended 子模块。2026-12-21 换用 z8-extended 的 C 4.71 底座，同日底座升到 main 的头 `80f3a63`，内部身份 `04.71.p3`。r32 流水线在本计划里保持可用，新的合成镜像在计划乙产出。计划乙在 2026-12-21 把 `compose()` 换到这个底座，合成产物记在下文「05.01.p1 合成（z8-extended 80f3a63 底座，2026-12-21）」一节。2026-12-22 移除 fenestra-z8 子模块，底座只从 z8-extended 复现。再往下的各节「合成产物冻结」与「前一冻结版本」是 r32 底座时期的历史记录。

2026-12-22 计划丙把对焦优化模型改成存储卡上的文件，并重建了发布侧。固件仍是 `compose()` 在 `80f3a63` 底座上的那一份合成（Build ID `0x5503F436`），预编译补丁、`card-models.json` 和 `release-manifest.json` 按它重新生成，`device_verified` 是 `false`。同日移除 fenestra-z8 子模块。记录见下文「发布冻结（2026-12-22）」一节。

## 十个子模块

| 仓库 | URL | 引用 | 固定提交 | 备注 |
|---|---|---|---|---|
| NikonFirmwarePatch | https://github.com/XinmiaoZhao/NikonFirmwarePatch.git | tag v0.5.2 | `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf` | 注释 tag 对象为 `0ada3f09dea09a464941713bab7c891cb58747ab`，指向上述提交。git tag 不含预编译单元（.gitignore 排除 *.bin），单元取自 Release 资产 `NikonFirmwarePatch-v0.5.2-toolkit.zip`（1,108,747 字节，SHA-256 `07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5`）。2026-12-20 由 v0.5.1 的 `25fefa1e17f321ee285bea77b3c54427f9912e4b` 升级。tag `v0.4.0` 在 `67807d51231fef3e24e6b9cf4846e3cb8dd5f402`（注释 tag 对象 `1f0099319f0a90c1048306c5682b408c069fa59d`），NFP bundle 的回退窗口需要它 |
| z8-extended | https://github.com/YCX81/z8-extended.git | 无 tag、无 Release | `80f3a63bf7f56cbee4738c138c46f388f0c49529` | z8-extended（GPL-3.0-only，带署名条款）是 C 4.71 底座的来源，自 2026-12-20 起取代 fenestra-z8。第一个固定提交是 `98047ab59787527a43d4fdf0adfa7e3c8e32aec8`（2026-12-20），2026-12-21 升级到 main 的头 `80f3a63`，它比 `98047ab` 多 3 个提交，`98047ab` 是它的祖先 |
| z8-single-point-subject-detection | https://github.com/South-Bridge/z8-single-point-subject-detection.git | tag v36-lite | `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0` | 轻量 tag，即提交本身 |
| z8-card-wav | https://github.com/PIPA12344/z8-card-wav.git | tag v0.1.1 | `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6` | 轻量 tag，即提交本身 |
| z8-qemu-ycx81 | https://github.com/YCX81/z8-qemu.git | main | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | 保留。fenestra from-stock 构建器伴生仓，固定到 2026-12-08 的 main 头。计划甲的 r32 流水线仍用它（`--qemu-root`），计划乙切换底座后退出构建路径。计划丙在 2026-12-22 移除 r32 流水线和 fenestra-z8 子模块后，它不再参与任何构建路径。迁移到它是另行安排（设计 D12）。其与 r32 构建器的兼容性由底座固定哈希复现作门禁（2026-12-13 对 r31、2026-12-15 对 r32 复现通过），复现失败则回到本文件换提交 |
| expeed7-models | https://github.com/YCX81/expeed7-models.git | main（固定到 2026-12-11 上午抓取的头） | `ba7270a658793eb3cb0d1136e5aa2241d54ccb0c` | 主体识别模型权重来源（无 tag 无 Release，按提交固定）。权重无许可授予、派生自厂方固件数据；2026-12-22 起权重不再写入固件，也不再随补丁携带，作为独立文件由图形界面程序放进存储卡的 FWEXT 目录（本地目录 card-assets/，入库清单 rules/card-assets.json）；2026-12-11 决定对外发布统一延后，分发须满足 docs/release-assets.md 的前置项；定位与证据见 docs/analysis/pcnnp-r17.md |
| z8-qemu | https://github.com/GoldJohnKing/z8-qemu.git | 分支 `feature/experimental-grown-main` | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` | 分支 `feature/experimental-grown-main` 已推送到 origin。该提交含变长 MAIN 加载支持，是变长包冒烟的硬前提。`.local/build/qemu-system-aarch64`（SHA256 `0d388fde88cd6a8684ad6c5ad353f8ff3e5c6091529456161d1936f9c92f0c22`）即由此树构建 |
| nikon-fw-key-tool | https://github.com/mkx173/nikon-fw-key-tool.git | main | `33426e892afd329a3b366b73776bcf53b9ac4ee8` | MAIN 解密工具。密钥恢复需要 Z6/Z7II/Z50 三机型原厂包，见下 |
| nikon-slot-manager | https://github.com/YCX81/nikon-slot-manager.git | main（v1.3.0 之后 3 个提交） | `c4753afaa3c910a74b9c1ddbe9a1d9caeb69ff3b` | 路径 `refs/nikon-slot-manager`。存储卡滤镜槽管理工具，采用 MIT 许可证。图形界面程序离线内嵌 `Nikon-Slot-Manager.html` 与 `LICENSE`，2026-12-22 起打包时把文件里 113 处大写 `FENESTRA` 改写成 `FWEXT`（设计 D7），源文件不改。分发说明见 `docs/release-assets.md` |
| lut-to-np3 | https://github.com/YCX81/lut-to-np3.git | main（v1.5.5 之后 2 个提交） | `1c9efdca1eb596d38611e7e1428cc2de9b9905ba` | 路径 `refs/lut-to-np3`。离线 `.cube` LUT 转 `.NP3` 工具，上游仓库无许可授予。图形界面程序离线内嵌 `LUT-to-NP3.html`，分发约束见 `docs/release-assets.md` |

fenestra-z8 子模块（https://github.com/YCX81/fenestra-z8.git）在 2026-12-22 移除（计划丙 Task 6），所以上表是十个。移除时的提交是 `c027a6b64e8c37a64be4e6976674aace52ad90f4`（tag v71.7-r32，注释 tag 对象 `fd464fb`）。它是 r17、r31、r32 三个底座的来源，V71.7-r32 是 No-Fenestra Pure EL1（相机显示 C 4.17，内部身份 04.17.p0）。2026-12-13 从 r17 的 `fe56c7e55abd7ed984de2c0b06b97d91ec2465e4`（tag v71.7-r17）升到 r31 的 `ee81d1801940205261907556d4a2089361e65a97`，2026-12-15 升到 r32。r31 到 r32 共 4 个提交，都是缺陷修复、构建脚本与版本文档更新，r31 是 r32 的祖先。上游只给 r7、r17 和 r32 打过 tag。计划乙起它不再用于构建，计划丙随最后一个引用它的代码一起移除：`.gitmodules` 不再有它的条目，`z8aio.base` 和 `tests/test_base.py` 删除，底座只从 `z8aio.z8ext_base` 复现。主仓库 `.git/modules` 里它的条目保留，属于主检出（设计 D33）。下文「r32 底座」与「r31 底座」两节里的 `z8aio.base.reproduce_base()` 和 `refs/fenestra-z8` 说的是当时的事实，这段代码已经不在。`build/cards/fen-legacy-r17.raw` 里的六个 r17 文件取自这个子模块，卡构建器的 `fen-legacy-r17` 预设从此要调用方用 `--r17-legacy-dir` 指出这六个文件所在的目录。这六个文件来自上游 fenestra-z8 的 tag `v71.7-r17`（提交 `fe56c7e55abd7ed984de2c0b06b97d91ec2465e4`），路径是 `research/z8-live/nfp-builder/z8livefilmsim/FENESTRA/`。主检出的 `refs/fenestra-z8` 还在的时候，也可以只读它。V3c 用的基准卡 `fen-legacy-r17.raw`（SHA-256 `6fd317258b171821280e37ca27b5443bd71ebc643231b043c40c7beb7d34c0b7`）在主检出的 `build/cards/` 里，本 worktree 的 `build/cards` 链接到它。

## 原厂固件与夹具（不入 git，位于 z8-qemu/.local/firmware/）

| 文件 | 大小 | SHA256 | 用途 |
|---|---|---|---|
| Z_8_0311.bin | 99,051,117 B | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` | 原厂 C 3.11 更新包，统一基准 |
| stock MAIN（解包后前 81,807,709 B） | 81,807,709 B | `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853` | 各层写入集的参照系 |
| Z_6_0380.bin、Z7_2_0170.bin、Z_50_0260.bin | 无 | 见各自文件 | nikon-fw-key-tool 密钥恢复辅助输入 |

## NFP Release 资产

`NikonFirmwarePatch-v0.5.2-toolkit.zip`：来自 GitHub Release v0.5.2，以 Release 的 SHA256SUMS.txt 校验后使用（1,108,747 字节，SHA-256 `07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5`）。解压在 `build/inputs/nfp-v0.5.2/`，只有 3 个 C 单元的预编译文件被 `z8aio.z8ext_nfp.ensure_toolkit()` 读取。

2026-12-20 起子模块升到 v0.5.2，以下这条是历史记录。`NikonFirmwarePatch-v0.5.1-toolkit.zip`：来自 GitHub Release v0.5.1（2026-11-22），以 Release 的 SHA256SUMS.txt 与 tag 内 resources/compiled.json 双重校验后使用（Task 7 下载入 build/inputs/）。

## r32 底座（build/base-r32，2026-12-15）

底座由 `z8aio.base.reproduce_base()` 生成。它以 `--variant nofenestra` 参数调用 `refs/fenestra-z8`（提交 `c027a6b`，tag `v71.7-r32`）里的 `research/z8-live/from-stock-v71r7/build.py`，从原厂 `Z_8_0311.bin` 在本机构建。构建参数与 r31 底座相同（`--core-clang`、`--live-clang`、`--llvm-bin`、`--font`）。产物的大小和 SHA-256 与上游写死在 `build.py` 里的固定值逐字节一致。`build/base-r31` 与 `build/base-r17` 保持原样，没有覆盖。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 底座 MAIN | 81,807,709 B | `4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d` |
| 底座升级包 Z_8_0417.bin | 99,051,117 B | `a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a` |
| Build ID | 无 | `0xB5D0BEF5` |

参考哈希的来源与 r31 不同。r32 的两个哈希写死在该构建器 `build.py` 的 `EXPECTED_NF_MAIN_SHA` 与 `EXPECTED_NF_PKG_SHA` 两个常量里，上游 `from-stock-v71r7/README.md` 的固定哈希表只列到 r31。上游 r32 回执（`r32_receipts/final-binary-audit.json`）记录的值与此相同。

第 3 阶段（FontCJK-ZhUI）同样读取 Windows 宿主机上的字体文件 `/mnt/c/Windows/Fonts/msyh.ttc`，字体核对要求与下文 r31 底座一节相同。字体不一致时底座无法逐字节复现，`tests/test_base.py` 会失败。

r32 底座相对 r31 的变化：文本链处理器从 `0x401EC470` 平移到 `0x401EC618`，未命中时的尾跳目标从 `0x401FDE38` 平移到 `0x401FDD80`，`live_ui_engine_get` 从 `0x401EC150` 平移到 `0x401EC2F8`，运行时身份从 04.16.p0 改为 04.17.p0，诊断页字样从 C 4.16 改为 C 4.17。钩子从 82 处增到 95 处，新增的 13 个钩子与叠加层写入区间零交叠，另有 3 处落在本仓依赖区间内、已处理（`0x4032E130`、`0x40D60EC8`、`0x40E30E3C`）。逐项差异见 `docs/superpowers/specs/2026-12-15-fenestra-z8-V71.7-r32-integration-design.md` 第 3 章与 `docs/analysis/conflicts-r32.md`。

## z8-extended C 4.71 底座（build/base-z8ext-c471，提交 `98047ab`，2026-12-21，历史，同日被 `80f3a63` 取代）

底座由 `z8aio.z8ext_base.reproduce_z8ext_base()` 生成。它调用 `refs/z8-extended`（提交 `98047ab`，上游没有打 tag）里的 `build.py`，从原厂 `Z_8_0311.bin` 在本机构建，内部身份 `04.71.p2`，profile `full`，usb-diag 关闭。命令行是设计文档 4.3 固定的那一行：`--profile full --with-nfp-bundle build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2 --version 04.71 --tag p2`，加上 `--live-clang`、`--movie-clang`、`--llvm-bin` 和 `--font`。NFP v0.5.2 的内容来自 `z8aio.z8ext_nfp` 预先生成并固定哈希的重定位包（目录 `build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2`，下表记为 NFP bundle），底座构建时不再编译 NFP。字体是 `build/inputs/fonts/` 下的 `NotoSansSC[wght].ttf`，不用微软雅黑。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 底座 MAIN `main.main` | 81,807,709 B | `6e842be40127a05a5b51b7dce873226a3a0c2e4343d97c82dc5583e07e467067` |
| 底座升级包 `Z_8_0471.bin` | 99,051,117 B | `78764f24af9a6360d3defecc9bec1c37510dcf7080d5589f9e4a5d83d40575c7` |
| 阶段文件 `stage0/stage0.main` | 81,807,709 B | `6559c5ecaeeeb8463798120224b915248acc78afd9c411df667b11453b6b5f42` |
| 阶段文件 `stage1/stage1.main` | 81,807,709 B | `e9fcfc3f9fc670699487419db73ca460a1c4034aaf19e2b9c8aa7e2e79618667` |
| 阶段文件 `stage2/stage2.main` | 81,807,709 B | `0337014f7e93991c4e0f6e13fe6231af03e308cbc2f8b28031a08a7fd7a143a0` |
| Build ID | 无 | `0x99ad0473` |
| NFP bundle `v050_bundle.bin` | 455,771 B | `792436d1b83aade12d89abcc772a91dc45c50f67625b649923885392c4ea5d26` |
| NFP bundle `manifest.json` | 903,126 B | `0048cd7cb0233654911747c6ff6271094b102f32fcc5788ca39a62c720159a3e` |
| NFP bundle `manifest.json` 里的 `reloc_on_stock_main_sha256`（字段，不是文件） | 无 | `5db537822f43dafabb5802619548934ee390cdf61877f6295833c429bba0fca5` |
| 字体 `NotoSansSC[wght].ttf`（SIL OFL 1.1，许可是同目录的 `OFL.txt`） | 17,772,300 B | `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da` |
| 工具链（`tools/llvm-21.1.8-ubuntu` 的 clang-21、`ld.lld`、`llvm-nm` 等，`tools/llvm-18.1.8-noble` 的 clang-18） | 无 | Ubuntu clang version 21.1.8 (6ubuntu1)，Ubuntu clang version 18.1.8 (20ubuntu8) |

模块在构建前后各核对一次，任何一项不符就停止，输出目录里已有的内容不改。构建前核对两个上游仓库的提交、字体文件的 SHA-256、两个 clang 和 `ld.lld` 是否存在、重定位包的哈希。构建后核对上表五个文件的 SHA-256、六项底座形态和 `stage1/payload.elf` 里两个符号的地址：`runtime` 在 `0x4019F020`，`wanted` 在 `0x4019FB0C`。六项形态是 `0x4032E130`、`0x401FDD84`、`0x40F3E78C` 三处分支的目标，`0x40951510` 起的 10 条指令，原厂 QData CRC 比较用的四个常量字，以及 `0x41184D8C` 处装进 x8 的启动拷贝终点 `0x40C00000`（原厂是 `0x408BF8F0`）。输出目录已存在时只核对五个文件的哈希，另外要求 `manifest.json` 读得出来、里面的 `build_id` 等于 `98047ab` 的固定值 `0x99ad0473`，并且 `stage1/payload.elf` 是文件，都相符就复用。`build/base-r17`、`build/base-r31` 与 `build/base-r32` 保持原样，没有覆盖。这一阶段只新增这个底座，r32 流水线（`z8aio.base`、`compose()`）不变，现有合成产物仍然使用 r32 底座。设计与实施计划见 `docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md` 与 `docs/superpowers/plans/2026-12-20-z8-extended-integration-plan-a.md`。

工具链文件与 r31、r32 底座用的是同一套。上游没有发布参照哈希，这些值是本机两次构建一致的记录。

### 第一回退包（05.01.p0，`98047ab` 版，历史）

本小节的回退包属于 z8-extended `98047ab` 底座，是历史记录。同日底座换成 `80f3a63`，`build/fallback-0501p0/` 里现在的文件是下一节底座上的包，见下文 `80f3a63` 一节的「第一回退包（05.01.p0）」小节。

2026-12-21 由 `scripts/build_fallback_package.py` 生成（逻辑在 `z8aio.fallback.build_fallback_package`），当时目录是 `build/fallback-0501p0/`。做法是取上表底座 MAIN 的副本，盖 `05.01.p0` 身份，附 2 字节大端 `crc_hqx`，再用原厂包的解码表调用 `z8cardwav.stack.pack` 封包。升级包与原厂包等长，5 个模块里只有 `eg2070_0501p0.bi` 换成盖完身份的 MAIN，解密后其余 4 个模块与原厂包逐字节相同。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 盖完身份的 MAIN `main.main` | 81,807,709 B | `23ef99a9fa1ab459197d5de58b15254fac75c4a607a65744e29fbb2e500772b0` |
| 回退升级包 `Z_8_0501p0.bin` | 99,051,117 B | `df49620cc4e49cf8fb0ba91afffd399e6dd86d53ac97672688ffce6a1486e337` |
| Build ID | 无 | `0x0134D646` |

盖完身份的 MAIN 与底座只在 12 个身份字节上不同（公共版本指令 2 字节，运行时身份 3 字节，尾身份 3 字节，Build ID 4 字节）。构建时 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 通过，5 个模块的 CRC 与包 CRC 全部通过。这个包只含 z8-extended C 4.71 底座（NFP v0.5.2 在内），不含叠加层，用来区分问题来自底座还是叠加层。身份 05.01.p0 与 r32 时期的同名包相同，两份包靠 Build ID 区分。z8-qemu 自动化冒烟（V1、链首与处理器探针、V3、V3b、V3c）2026-12-21 在这个包的 MAIN 上通过，结果见 `docs/manual-verification.md` 第十节。

## z8-extended C 4.71 底座（build/base-z8ext-c471-80f3a63，2026-12-21）

底座由 `z8aio.z8ext_base.reproduce_z8ext_base()` 生成。它调用 `refs/z8-extended`（提交 `80f3a63`，上游 main 在 2026-12-21 的头，没有 tag，比 `98047ab` 多 3 个提交）里的 `build.py`，从原厂 `Z_8_0311.bin` 在本机构建，内部身份 `04.71.p3`，profile `full`，usb-diag 关闭。命令行是设计文档 4.3 固定的那一行：`--profile full --with-nfp-bundle build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2 --version 04.71 --tag p3`，加上 `--live-clang`、`--movie-clang`、`--llvm-bin` 和 `--font`。NFP v0.5.2 的内容仍来自 `z8aio.z8ext_nfp` 预先生成并固定哈希的重定位包（目录 `build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2`，下表记为 NFP bundle），字体和工具链与上一节相同。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 底座 MAIN `main.main` | 81,807,709 B | `fbed84c95c5cbf86e5bb0ab24a51bcff08186ac69e977026b9bea0c8aac5c422` |
| 底座升级包 `Z_8_0471.bin` | 99,051,117 B | `7e23b1e1d78b3ef5fda41813c400495d260438d67a283efacded34ea69535f64` |
| 阶段文件 `stage0/stage0.main` | 81,807,709 B | `f94c0eac327fbc98cd07e306c543f4c7be5b11ed305dd8a7071fded813092426` |
| 阶段文件 `stage1/stage1.main` | 81,807,709 B | `3857ac5ea7e87cbea33392e4ca9cadcfae5d898c6a9e31a9b4c840a0d92fcb20` |
| 阶段文件 `stage2/stage2.main` | 81,807,709 B | `cdc8932f6d34251065eeec51eae3584d96a3e3391202aef1e9be34e43601938d` |
| Build ID | 无 | `0xABB06030` |
| NFP bundle `v050_bundle.bin` | 455,771 B | `792436d1b83aade12d89abcc772a91dc45c50f67625b649923885392c4ea5d26` |
| NFP bundle `manifest.json` | 903,126 B | `0048cd7cb0233654911747c6ff6271094b102f32fcc5788ca39a62c720159a3e` |
| NFP bundle `manifest.json` 里的 `reloc_on_stock_main_sha256`（字段，不是文件） | 无 | `5db537822f43dafabb5802619548934ee390cdf61877f6295833c429bba0fca5` |
| 字体 `NotoSansSC[wght].ttf`（SIL OFL 1.1，许可是同目录的 `OFL.txt`） | 17,772,300 B | `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da` |
| 工具链（`tools/llvm-21.1.8-ubuntu` 的 clang-21、`ld.lld`、`llvm-nm` 等，`tools/llvm-18.1.8-noble` 的 clang-18） | 无 | Ubuntu clang version 21.1.8 (6ubuntu1)，Ubuntu clang version 18.1.8 (20ubuntu8) |

模块在构建前后的核对项目与上一节相同，固定值换成上表和下面变化对照表里的新值。输出目录已存在时只核对五个文件的哈希、`manifest.json` 的 `build_id` 等于 `0xABB06030`、`stage1/payload.elf` 是文件。底座升级计划的 Task 2 一共构建了七次底座，`verify_reproducible` 调用了三次，每次构建两次，默认目录另构建一次。之后完整测试套件的慢速测试又构建了两次，哈希相同（见 `docs/manual-verification.md` 第十节）。每一次调用里的两次构建，五个文件的哈希都相同。后两次调用的四次构建和默认目录那一次，五个文件逐字节比较过，都相同；第一次调用的两次构建只有 MAIN 的哈希留了下来，与另外五次相同。NFP bundle 的 `v050_bundle.bin` 和 `manifest.json` 与 `98047ab` 的 bundle 逐字节相同（`cmp` 无输出），`receipt.txt` 只有输出路径一行不同，因为重定位器 `compat/nfp/relocate_nfp.py` 和 `compat/nfp/apply_nfp.py` 在两个提交之间没有改。

工具链文件与 r31、r32 底座用的是同一套。上游没有发布参照哈希，这些值是本机多次构建一致的记录。`build/base-r17`、`build/base-r31`、`build/base-r32` 与 `build/base-z8ext-c471` 保持原样，没有覆盖。升级计划见 `docs/superpowers/plans/2026-12-21-z8-extended-base-upgrade-80f3a63.md`。

### 变化对照表（设计 9.2）

两张底座逐字节比较，有 609,028 字节不同。其中 608,914 字节在 `plan.banks` 的 63 个 bank 里面，是 bank 里代码的搬动和新增。`payload.elf` 里去掉 `$x`、`$d` 映射符号后有 3,586 个函数名两张底座都有，其中 1,665 个换了地址，1,921 个地址不变；新底座多 14 个函数名（`b1_l5_eye_rescue`、`c64_save_choice`、`v71nf_ext_cfg_c64_pre_shutdown_flush` 等），少 1 个（`z8_bhaf_mbox_read`）。bank 之外有 83 段、114 字节：Build ID 一个字，身份两个字节，64 条 `b` 或 `bl` 的目标跟着 bank 里的代码平移，15 个指针表项同样指向平移后的地址，另有 1 处新钩子 `0x410DB2B0`。63 个 bank 的范围和大小都没有变。

下表逐项列出计划甲的每一个固定值，哈希只写前 8 位，完整值见本节上表和上一节。「旧值」一列是 `98047ab` 底座上的值，「新值」一列是 `80f3a63` 底座上的值。标「不变」的项在新底座上重新解码过，结果与旧值相同。

| 项 | 旧值（98047ab） | 新值（80f3a63） | 证据 |
|---|---|---|---|
| `BASE_MAIN_SHA256`（`main.main`） | `6e842be4…` | `fbed84c9…` | `verify_reproducible` 的两次构建和默认目录的构建，`sha256sum` 三处相同；`manifest.json` 的 `main_sha256` 是同一个值 |
| `BASE_PACKAGE_SHA256`（`Z_8_0471.bin`） | `78764f24…` | `7e23b1e1…` | 同上三处相同；`manifest.json` 的 `package_sha256` 和 `SHA256SUMS.txt` 是同一个值 |
| `BASE_STAGE_SHA256` 的 `stage0/stage0.main` | `6559c5ec…` | `f94c0eac…` | 同上三处相同；`build.log` 的 `[Stage 0 DONE]` 一行 |
| `BASE_STAGE_SHA256` 的 `stage1/stage1.main` | `e9fcfc3f…` | `3857ac5e…` | 同上三处相同；`build.log` 的 `[Stage 1 DONE]` 一行 |
| `BASE_STAGE_SHA256` 的 `stage2/stage2.main` | `0337014f…` | `cdc8932f…` | 同上三处相同；`build.log` 里 stage2 回执的 `final_main_sha256` |
| `BASE_BUILD_ID` | `0x99AD0473` | `0xABB06030` | `manifest.json` 的 `build_id` 是 `"0xabb06030"`；MAIN `0x401FE060` 处的字由 `99ad0473` 变为 `abb06030` |
| `BUNDLE_ZLIB_SHA256`、`BUNDLE_MANIFEST_SHA256`、`RELOC_ON_STOCK_MAIN_SHA256`（NFP bundle 的三个哈希） | `792436d1…`、`0048cd7c…`、`5db53782…` | 相同（不变） | 新 bundle 的 `v050_bundle.bin` 和 `manifest.json` 与 `98047ab` 的 bundle 用 `cmp` 比较，没有输出；重定位器 `compat/nfp/relocate_nfp.py` 和 `compat/nfp/apply_nfp.py` 在两个提交之间没有改 |
| `RUNTIME_VA` | `0x4019F020` | `0x4019F020`（不变） | 下面符号 `runtime` 的那一行 |
| `WANTED_VA` | `0x4019FB0C` | `0x4019FB0C`（不变） | 下面符号 `wanted` 的那一行 |
| `CHAIN_HEAD_VA` | `0x4032E130` | `0x4032E130`（不变） | 字 `d0fffa17`，`b 0x401ee070`，新旧相同；原厂是 `d2958909 mov x9, #0xac48` |
| `CHAIN_HANDLER_VA` | `0x401EE070` | `0x401EE070`（不变） | 处理器没有搬。capstone：`0x401ee08c: 1283e7e8 mov w8, #-0x1f40`，`0x401ee094: 0b080028 add w8, w1, w8`，`0x401ee098: 7100291f cmp w8, #0xa`；`0x401ee0b0: 1283e9e8 mov w8, #-0x1f50`，`0x401ee0b4: 0b0802a8 add w8, w21, w8`，`0x401ee0b8: 71007d1f cmp w8, #0x1f`。前 0x80 字节里有四条 `bl` 的目标变了：`0x401ee0a0`、`0x401ee0c0` 和 `0x401ee0d8` 由 `bl 0x401f0cfc` 到 `bl 0x401f0b64`，`0x401ee0c4` 由 `bl 0x401b777c` 到 `bl 0x401b7a80`；另外三条 `bl`（`0x401ee0a4`、`0x401ee0cc`、`0x401ee0dc`）的目标不变 |
| `CHAIN_MISS_EXIT_VA` | `0x401FDD84` | `0x401FDD84`（不变） | `0x401fdd84: ecc00414 b #0x4032e134`；处理器尾 `0x401ee0e4: 14003f27 b #0x401fdd80`，`0x401fdd80` 是原厂那条 `mov x9, #0xac48` |
| `CHAIN_CONT_VA` | `0x4032E134` | `0x4032E134`（不变） | `0x4032e134: 88ab99d2 mov x8, #0xcd5c`，等于原厂 |
| `NRAW_SITE_VA` | `0x40F3E78C` | `0x40F3E78C`（不变） | `614be817 b #0x40951510`，新旧相同；原厂是 `607a03b9 str w0, [x19, #0x378]` |
| `NRAW_HANDLER_VA` | `0x40951510` | `0x40951510`（不变） | 10 条指令与 `nraw._HANDLER_SHAPE` 逐条一致，40 个字节与旧底座相同；尾跳 `0x40951534: 1417b497 b #0x40f3e790` |
| `COPY_END_SITE_VA` | `0x41184D8C` | `0x41184D8C`（不变） | 全镜像唯一的一对 `d2800008`、`f2a81808`：`mov x8, #0`、`movk x8, #0x40c0, lsl #16`；原厂是 `d29f1e08`、`f2a81168`，装入 `0x408BF8F0` |
| `COPY_END_EXPECTED` | `0x40C00000` | `0x40C00000`（不变） | 同上两条指令装进 x8 的值 |
| 符号 `runtime` | `000000004019f020 t runtime` | 相同（不变） | `llvm-nm -an stage1/payload.elf`，新旧两行相同 |
| 符号 `wanted` | `000000004019fb0c t wanted` | 相同（不变） | 同上 |
| `QDATA_CRC_WORDS` 第一项 | `0x401923BC: 0x52929B88` | `0x40192D98: 0x52929B88` | `0x52929b88` 在新底座只出现一次：`0x40192d98: 52929b88 mov w8, #0x94dc`。`llvm-nm`：`m1_restore_rom_qdata_copy` 由 `00000000401922a0` 移到 `0000000040192c7c`，平移 0x9DC，bank 是 `module:ai-af/core2_hd` |
| `QDATA_CRC_WORDS` 第二项 | `0x401923C4: 0x72A04D48` | `0x40192DA0: 0x72A04D48` | `0x40192da0: 72a04d48 movk w8, #0x26a, lsl #16`，在第一项之后 8 字节，中间是 `mvn w9, w0` |
| `QDATA_CRC_WORDS` 第三项 | `0x401923D8: 0x52823BC8` | `0x40192DB4: 0x52823BC8` | `0x40192db4: 52823bc8 mov w8, #0x11de`。这个字在镜像里出现两次，另一处 `0x41629398` 是原厂代码，后面没有 movk |
| `QDATA_CRC_WORDS` 第四项 | `0x401923DC: 0x72A0D528` | `0x40192DB8: 0x72A0D528` | `0x40192db8: 72a0d528 movk w8, #0x6a9, lsl #16`，紧跟第三项。`0x40192d98` 起 10 条指令与旧底座 `0x401923bc` 起逐条相同 |
| `TEXT_RANGE_WORDS[0]` | `0x401EE08C` | `0x401EE08C`（不变） | `1283e7e8 mov w8, #-0x1f40` |
| `TEXT_RANGE_WORDS[1]` | `0x401EE098` | `0x401EE098`（不变） | `7100291f cmp w8, #0xa` |
| `TEXT_RANGE_WORDS[2]` | `0x401EE0B0` | `0x401EE0B0`（不变） | `1283e9e8 mov w8, #-0x1f50` |
| `TEXT_RANGE_WORDS[3]` | `0x401EE0B8` | `0x401EE0B8`（不变） | `71007d1f cmp w8, #0x1f` |
| 文本处理器解码出的两个区间 | `0x1F40..0x1F4A`、`0x1F50..0x1F6F` | 相同（不变） | `text_handler_ranges(base)` 在两张底座上的结果相同 |
| `EXT_MENU_BANK` | `0x401B0000..0x401E1000` | `0x401B0000..0x401E1000`（不变） | 新 `manifest.json` 的 `plan.banks` 里 `core/ext_menu` 是 `0x401B0000`、`0x401E1000`、200,704 字节，63 个 bank 与旧 manifest 相同 |
| `EXT_MENU_ID_RANGE` | `0x1F00..0x1FFF` | `0x1F00..0x1FFF`（不变） | 常量，不随底座变 |
| `ext_menu_id_literals()["single"]` | `0x1F50, 0x1F51, 0x1F53, 0x1F54, 0x1F60, 0x1F6C, 0x1F6D` | 相同（不变） | 7 个 id 的 `movz` 处数与旧底座相同，VA 都平移 0x304（例如 `0x1F50` 由 `0x401B77AC` 到 `0x401B7AB0`） |
| `ext_menu_id_literals()["ranges"][0]` | `(0x401B77FC, 0x1F5D, 2)` | `(0x401B7B00, 0x1F5D, 2)` | `0x401b7b00: 1283eb88 movn w8, #-0x1f5d`，`0x401b7b04: 0b0802c8 add w8, w22, w8`，`0x401b7b08: 7100091f cmp w8, #2` |
| `ext_menu_id_literals()["ranges"][1]` | `(0x401B7818, 0x1F54, 6)` | `(0x401B7B1C, 0x1F54, 6)` | `0x401b7b1c: 1283ea68 movn w8, #-0x1f54`，`0x401b7b20: add w8, w22, w8`，`0x401b7b24: cmp w8, #6` |
| `ext_menu_id_literals()["ranges"][2]` | `(0x401B788C, 0x1F52, 0xE)` | `(0x401B7B90, 0x1F52, 0xE)` | `0x401b7b90: 1283ea28 movn w8, #-0x1f52`，`0x401b7b94: add w8, w22, w8`，`0x401b7b98: cmp w8, #0xe` |
| `ext_menu_id_literals()["ranges"][3]` | `(0x401B78E8, 0x1F60, 0xB)` | `(0x401B7BEC, 0x1F60, 0xB)` | `0x401b7bec: 1283ebe8 movn w8, #-0x1f60`，`0x401b7bf0: add w8, w22, w8`，`0x401b7bf4: cmp w8, #0xb` |
| 零区段 `(0x40A05246, 0x40A10000)` | 44,474 字节 | 相同（不变） | `zero_runs(base, 0x408BF8F0, 0x40C00000, 4096)` 在两张底座上都有这一段 |
| 零区段 `(0x40ADBBB8, 0x40AE6004)` | 42,060 字节 | 相同（不变） | 同上 |
| `ZERO_RUN_WINDOW` | `0x408BF8F0..0x40C00000` | `0x408BF8F0..0x40C00000`（不变） | 常量 |
| 盘点表按页对齐的零区 | 12 处、143,360 字节；`0x40B06000..0x40B08000` 和 `0x40B56000..0x40B58000` 各 8,192 字节 | 12 处、135,168 字节；`0x40B07000..0x40B08000` 和 `0x40B57000..0x40B58000` 各 4,096 字节 | 原始零段两张底座都是 14 段，4 段的起点升高：`0x4097EC33` 到 `0x4097EF43`，`0x40A3FD90` 到 `0x40A3FED0`，`0x40B05486` 到 `0x40B06616`，`0x40B55F64` 到 `0x40B567F0`。后两段在 `module:face-priority/face_reid_p0` 和 `core/reserve_slot_a` 里，这两个 bank 的代码变长了 |
| `SITES` 的 37 个位点 | 28 处等于原厂，9 处已改 | 相同，没有一个位点改变状态 | `assert_pinned_facts` 通过；盘点表「位点」一节与旧表逐行相同 |
| 位点 `about-lookup`（`0x403DB694`） | `a570f717`，`b 0x401b7928` | `6671f717`，`b 0x401b7c2c` | 状态仍是已改（原厂 `1f180071 cmp w0, #6`）；目标在 `core/ext_menu`，平移 0x304 |
| 位点 `imenu-tile`（`0x404CC4C8`） | `d1d6f317`，`b 0x401c200c` | `92d7f317`，`b 0x401c2310` | 状态仍是已改（原厂 `55d94029`）；目标在 `core/ext_menu`，平移 0x304 |
| 位点 `imenu-banner`（`0x404D3128`） | `e6bbf317`，`b 0x401c20c0` | `a7bcf317`，`b 0x401c23c4` | 状态仍是已改（原厂 `150940b9`）；目标在 `core/ext_menu`，平移 0x304 |
| 新钩子 `0x410DB2B0`（不在 `SITES` 里） | 等于原厂：`97ff3e44 bl 0x410aabc0` | 已改：`97e9fad4 bl 0x40b59e00` | 新目标在 `module:c64-slots/c64_moved_a`：`0x40b59e00: 5100a008 sub w8, w0, #0x28`，`0x40b59e04: cmp w8, #0x36`，`0x40b59e08: b.hi 0x40b59e28`，`0x40b59e18: bl 0x410df0b4`，`0x40b59e24: b 0x410db2bc`，`0x40b59e28: b 0x410aabc0`。上游 `modules/c64-slots/tools/z8_slots_main_menu.py:422`，`98047ab` 没有这一行 |
| `REGIONS` 的 `qdata-vehicle`（`0x41D10E30` 起 1,042,864 字节） | 与原厂相同 | 与原厂相同（不变） | `assert_pinned_facts` 的区域核对 |
| `REGIONS` 的 `qdata-animal`（`0x41E0F7E0` 起 1,083,248 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `pcnnp-700`（`0x42030000` 起 0x140000 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `pcnnp-740`（`0x421F0000` 起 0x120000 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `pcnnp-744`（`0x42310000` 起 0x180000 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `pcnnp-750`（`0x42490000` 起 0x120000 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `pcnnp-754`（`0x425B0000` 起 0x180000 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `pcnnp-descriptor-table`（`0x44C7E258` 起 216 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `label-class-table`（`0x4320A3CC` 起 0xC40 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `menus-window`（`0x403AF53C` 起 0x2000 字节） | 与原厂相同 | 与原厂相同（不变） | 同上 |
| `REGIONS` 的 `main-tail-without-identity`（`0x44F58BA5` 起 48,559 字节） | 与原厂相同 | 与原厂相同（不变） | 新底座末 48,568 字节去掉末 9 字节 `Ver.04.71.p3\0` 后与原厂相同，长度和位置不变 |
| NFP 应用窗口数（`apply_v050`） | 1,576 | 1,576（不变） | bundle 与 `98047ab` 的逐字节相同 |
| NFP 回退窗口数（`revert_v040`） | 451 | 451（不变） | 同上 |
| 底座身份 | `04.71.p2` | `04.71.p3` | `manifest.json` 的 `identity`；`0x4164AA90` 和 `0x44F64954` 起的 9 字节是 `04.71.p3\0`（`0x4164AA97`、`0x44F6495B` 的字节由 `32` 到 `33`）；MAIN 末 13 字节是 `Ver.04.71.p3\0` |
| 与原厂不同的字节数 | 2,822,758 | 2,834,788 | `changed_bytes(stock, base)` |
| 盘点表的 bank 表 | 63 行 | 63 行，范围和大小不变，24 行的「与原厂不同的字节数」变了 | `plan.banks` 新旧相同；盘点表「bank 与零区」一节 |
| spaf 被剔除的 32 个钩子 | 28 处等于原厂，4 处已改（`0x403DB694`、`0x40618B84`、`0x40618BE0`、`0x40D60EC8`），归属都是 `z8ext` | 相同（不变）；`0x403DB694` 的字节变了，见上面该位点的一行 | `spaf_dropped_hooks_status` |
| 底座回执里的 15 个钩子 | 15 个，全部已改 | 相同（不变），VA 和状态不变 | `receipt_hooks` |
| `nfp_string_range` | `3137..3262` | `3137..3262`（不变） | `compat/nfp/apply_nfp.py` 在两个提交之间没有改 |

共 63 行，其中 22 行的值变了，41 行不变。

### 第一回退包（05.01.p0）

2026-12-21 在 `80f3a63` 底座上重新生成，由 `scripts/build_fallback_package.py` 生成（逻辑在 `z8aio.fallback.build_fallback_package`，默认底座路径跟随 `z8ext_base.DEFAULT_OUT`），目录 `build/fallback-0501p0/`，里面 `98047ab` 版的三个旧文件已被替换。做法是取上表底座 MAIN 的副本，先核对它的 SHA-256 等于 `BASE_MAIN_SHA256`（没有用 `--allow-unpinned-base`），再盖 `05.01.p0` 身份，附 2 字节大端 `crc_hqx`，用原厂包的解码表调用 `z8cardwav.stack.pack` 封包。升级包与原厂包等长，5 个模块里只有 `eg2070_0501p0.bi` 换成盖完身份的 MAIN，解密后其余 4 个模块与原厂包逐字节相同。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 盖完身份的 MAIN `main.main` | 81,807,709 B | `91a3b724924beafa660a79f15af6cef5a5909933e1bbcc9083f172bc1eeb58bf` |
| 回退升级包 `Z_8_0501p0.bin` | 99,051,117 B | `a9079e4072478bc6ef2b55075b18f650c4d5c30df9b56a1be32b1b1b8973e9f4` |
| Build ID | 无 | `0x8F848684` |

盖完身份的 MAIN 与底座只在 12 个身份字节上不同：公共版本指令 2 字节（`0x410129FD`、`0x41012A01`），运行时身份 3 字节（`0x4164AA91`、`0x4164AA93`、`0x4164AA97`，由 `04.71.p3` 变为 `05.01.p0`），尾身份 3 字节（`0x44F64955`、`0x44F64957`、`0x44F6495B`，末 13 字节由 `Ver.04.71.p3\0` 变为 `Ver.05.01.p0\0`），Build ID 4 字节（`0x401FE060`，由 `0xABB06030` 变为 `0x8F848684`）。构建时 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 通过，5 个模块的 CRC 与包 CRC 全部通过。这个包只含 z8-extended C 4.71 底座（提交 `80f3a63`，内部身份 `04.71.p3`，NFP v0.5.2 在内），不含叠加层，用来区分问题来自底座还是叠加层。身份 05.01.p0 与 r32 时期的同名包、与上一节 `98047ab` 版的同名包都相同，几份包靠 Build ID 区分。`tests/test_smoke_z8ext_base.py` 的夹具在同一份源码上另构建了一次，`main.main` 和 `Z_8_0501p0.bin` 与上表逐字节相同（`cmp` 无输出）。z8-qemu 自动化冒烟（V1、链首与处理器探针、V3、V3b、V3c）2026-12-21 在这个包的 MAIN 上通过，结果见 `docs/manual-verification.md` 第十节。

## r31 底座（build/base-r31，2026-12-13）

底座由 `z8aio.base.reproduce_base()` 生成。它以 `--variant nofenestra` 参数调用 `refs/fenestra-z8` 里的 `research/z8-live/from-stock-v71r7/build.py`，从原厂 `Z_8_0311.bin` 在本机构建。产物的大小和 SHA-256 与上游声明的值一致。`build/base-r17` 保持原样，没有覆盖。r31 底座对应的子模块提交是 `ee81d1801940205261907556d4a2089361e65a97`。上游没有给 r31 打 tag。`ee81d180` 只换了截图，代码与 `a2bd99b4fb63e370a127e4b5fc690d20d4239420` 逐字节相同。2026-12-15 起本项目的底座换成 r32，本节保留作历史记录，也是 05.01.p1 各冻结（从 `0x1F84ADA1` 到 `0x3F36A3C0`）的底座。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 底座 MAIN | 81,807,709 B | `34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609` |
| 底座升级包 Z_8_0416.bin | 99,051,117 B | `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5` |
| Build ID | 无 | `0xB99C5FF2` |

构建的第 3 阶段（FontCJK-ZhUI）读取 Windows 宿主机上的字体文件 `/mnt/c/Windows/Fonts/msyh.ttc`。换一台机器，或者系统更新了这个字体以后，要先核对下面两项。对不上时底座无法逐字节复现，`tests/test_base.py` 会失败。

| 宿主机文件 | 大小 | SHA-256 |
|---|---|---|
| `/mnt/c/Windows/Fonts/msyh.ttc` | 19,704,352 B | `d79c55e68b1131eea0cc1c47be4f572d964f28c682e143db2ad09c1e4cb07a3f` |

## 05.01.p1 合成（z8-extended 80f3a63 底座，2026-12-21）

本版把合成从 r32 底座换到 z8-extended C 4.71 底座（提交 `80f3a63`，见上文 `build/base-z8ext-c471-80f3a63` 一节），由 `z8aio.compose.compose()` 生成。三层叠加层都在这个底座上合成：card-wav，spaf，以及连接它们的胶水层（三方文本链、N-RAW 跳板、Live 录音保护、spaf 默认全开、连拍修复）。固件身份仍是 05.01.p1，与 r32 时期的各版相同，几版靠 Build ID 与 SHA-256 区分。合成不再把 7 类对焦优化模型写进 MAIN，模型体和 PCNNP 描述表保持原厂，卡上文件方案在计划丙实现（设计 4.6）。所以本版只有下面这一份合成，不分「基础 MAIN」和「默认推荐组合」。设计与计划见 `docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md` 与 `docs/superpowers/plans/2026-12-21-z8-extended-integration-plan-b.md`。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN `main.main` | 81,874,944 B | `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f` |
| 合成升级包 `Z_8_AIO_0501p1.bin` | 99,118,352 B | `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba` |
| Build ID | 无 | `0x5503F436` |

合成 MAIN 比底座长 67,235 字节，末 VA 是 `0x44F75000`。升级包比原厂包也长 67,235 字节。自有单元全部在尾部四页 `0x44F71000..0x44F75000` 里（设计 4.4）：spaf core 在 `0x44F71000`，arena 在 `0x44F72000`。其余跳板也在四页里：链跳板 `0x44F71800`，N-RAW 跳板 `0x44F71840`，Live 录音保护跳板 `0x44F71880`，默认全开跳板 `0x44F74000`、`0x44F74040`、`0x44F74080`，连拍修复跳板 `0x44F74200`、`0x44F74240`、`0x44F74280`。r32 时期这些单元在 `0x40A32000..0x40A40F00`，那里现在是 z8-extended 的 bank `af_r113`。文本链是 `0x4032E130` 到 `0x44F6D0F8`（card-wav 桩）到 `0x44F71040`（spaf 入口）到 `0x44F71800`（链跳板）到 `0x401EE070`（底座的文本链处理器）。Build ID 写在 MAIN 的 `0x9E060` 处，等于 `z8aio.identity.compute_build_id` 对合成 MAIN 重算的值。

可执行映射记录（S12，设计 4.4 与 5.1）。记录在 RAM `0xA02AAB050`，文件 VA `0x44F16050`，32 字节。合成在镜像增长之后多出一步：先核对前像逐字节等于 card-wav 写入的记录 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}`，不等就停止。然后把终点 `0x44F71000` 改成 `0x44F75000`，只有 `0x44F16061` 处一个字节由 `0x10` 变成 `0x50`，格式和属性不变。后像是 `{2, 15, 0x44F6C000, 0x44F75000, 0x44F6C000}`，尾部四页由此进入可执行区间。RAM `0xA02AAB120` 处的只读资源区终点不改。这一步在真机上是否生效排在完整包验证的最前面（设计 5.3 的 D3）。

计划乙新增三项构建期审计（设计 4.7），`compose()` 每次合成都跑，任何一项不过就抛错，不产包。下表的计数取自 `build/aio-z8ext/report.json`。

| 审计 | 计数 | 结论 |
|---|---|---|
| 底座完整性（`z8aio.audit.base_integrity`） | 合成 MAIN 的 81,874,944 字节逐字节与底座比较，底座之外的字节与零比较。69,820 字节不同：底座长度以内 45,268 字节，底座之外的 67,235 字节里 24,552 字节。不同的字节全部落在 102 条登记写入里，对账表放行 19 个条目区间 | 区间外 0 字节 |
| NFP 窗口完整性（`z8aio.audit.nfp_windows`） | NFP v0.5.2 重定位包的 2,027 个窗口逐个与底座比较：应用窗口 1,576 个，回退窗口 451 个，共 2,225,932 字节。与登记写入重叠的 2 个窗口都是 `0x40F3E78C` 处的 4 字节（NFP 的 `opengate-nraw` 钩子位点，应用组和回退组各列一次），对账表里有处置 | 标记 0 个窗口 |
| 自有单元只读（`z8aio.audit.units_readonly`） | spaf core（`0x44F71000` 起 1,552 字节）和 arena（`0x44F72000` 起 7,600 字节）两个单元，2,270 条指令，193 条存储指令，没有一条以单元地址为目标。指向单元内部的 `adrp`、`adr` 共 6 条，都放行：5 条在被剔除的直通桩里（core 偏移 `0xD0`、`0xDC`、`0xEC`、`0x104`、`0x11C`），1 条在可达代码里（core 偏移 `0x4EC`，`adr x9, #0x44F715D4`，按 2026-12-21 复核过的固定值放行，裁定 R50）。单元里没有指向自身的 64 位字面量 | 违规 0 条 |

原有的审计照常通过：单写者与对账覆盖（S5，每字节恰一个终写者，身份位、有多写者依据的字节和横幅在白名单里），字符串 id 审计（spaf 的 `0xFAD` 与 card-wav 的 `0xFAE` 到 `0xFC2` 保持不变，与 NFP v0.5.2 和 z8-extended 申报的区间不冲突），RAM 别名普查与指针审计（S6，`cross_refs` 为空）。拷贝终点仍是底座的 `0x40C00000`。合成报告的计数是 spaf 应用 49、跳过 45、幂等 6，card-wav 应用 29、跳过 6、幂等 4，chain、nraw、liveguard 各应用 2，spaf_defaults 4，cwburst 8，identity 5，尾部层 1（可执行映射的终点），合计 102 条写入。

双跑一致性（S9）的测试是 `tests/test_compose.py::test_compose_deterministic`，它每次合成两遍，比较 MAIN 与升级包逐字节相同。计划乙 Task 5 记录了三次构建相同。2026-12-21 23:58 在提交 `34f3de9` 的源码上为写这份记录又合成了一次，放在 `build/aio-z8ext`，`main.main`、`Z_8_AIO_0501p1.bin` 和 `report.json` 与 Task 7 测量用的那一份用 `cmp` 比较没有输出，MAIN 与升级包的 SHA-256 等于上表。

复现命令在仓库根目录执行：`uv run python -c "from pathlib import Path; from z8aio import compose; r = compose.compose(out_dir=Path('build/aio-z8ext')); print(r)"`，本机用时 17 秒，产物与合成报告 `report.json` 写进 `build/aio-z8ext/`。产物文件在 gitignored 的 `build/` 下。计划乙的 worktree 里 `build/aio/` 没有动，里面仍是 2026-12-15 的 r32 底座合成（`main.main` 81,856,277 字节，Build ID `0xCB2B4F19`，SHA-256 `f2f3e1887779f61d372829dd31a641a2dbc1d4b5f970a18f094ab79c651097ea`），不是本版的产物。

验证状态：z8-qemu 自动化冒烟（V1、V2、V3、V3b、V3c，V4 的 `FWEXT` 变体与 `FENESTRA` 对照）2026-12-21 在这份合成上通过。完整测试套件 2026-12-22 在提交 `34f3de9` 上通过（625 通过，4 跳过，0 失败），计划乙最终评审之后又在 `8a62f7e` 上完整跑过一次（637 通过，4 跳过，0 失败）。计划丙收尾时（Task 8）又在 `64ce193` 上完整跑过一次（713 通过，4 跳过，0 失败，用时 25 分 41 秒）。明细见 `docs/manual-verification.md` 第十一节。这份合成没有上真机，交互核验（V5 到 V10）也没有在它上面做。2026-12-22 计划丙在这份合成上重建了发布侧，记录见下一节。

## 发布冻结（2026-12-22：卡上模型文件方案，Build ID `0x5503F436`，没有上真机）

计划丙把对焦优化模型从固件里拿出来，改成存储卡 `FWEXT` 目录里的文件（设计 4.6，D10、D11）。合成 MAIN 没有变：上一节的合成本来就不写模型，计划丙只删除了写模型的代码（`z8aio/pcnnp.py`、`z8aio/qdata.py`、`z8aio/models.py`），`compose()` 的产物与上一节逐字节相同。变化在发布侧、图形界面和存储卡的目录名（`FENESTRA` 改为 `FWEXT`，设计 D7）。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN `main.main`（`build/aio-z8ext/`） | 81,874,944 B | `bae9968565c9869bba71d3580f7fc6ddb73dc62755422c2a407f7d112f8dc02f` |
| 升级包 `Z_8_AIO_0501p1.bin` | 99,118,352 B | `89e9f3dcd04106bb2e5d6a42735af56e3f4cb1713f8026c4fd91eec8197142ba` |
| Build ID / 底座 Build ID | 无 | `0x5503F436` / `0xABB06030` |
| 预编译补丁 `Z_8_AIO_0501p1.patch`（`build/aio-z8ext/`，不入库） | 2,471,714 B | `6781275f303e2fdb68933d760ca828bb68a81dfcdbbc09e72721829b3570072b` |
| 卡上模型文件清单 `card-models.json`（`build/aio-z8ext/`，不入库） | 8,397 B | `af5f42892013591819948b238b1da2aeb53c6bfcb0ee60734596cf14e14a0dea` |
| 卡上资源清单 `rules/card-assets.json`（入库） | 6,194 B | `bed122f9ce91c34670e2fc38c2619de8bd8352ddbf325e22f847cea0515debb5` |
| 发布清单 `release-manifest.json`（入库） | 4,353 B | `6cfee16e5744f4ab1d8c9561f65596f30d4ae7f7f2c54403fc44932cd129fbb3` |
| 滤镜槽管理工具（改写后，数据目录的 `tools/Nikon-Slot-Manager.html`） | 507,080 B | `90d8612c9ffdcee3c3c6b8cd9b38b2fa7ade5c035a71805d1e4938c9e49fc53b` |
| 滤镜槽管理工具的源文件 `refs/nikon-slot-manager/Nikon-Slot-Manager.html`（`c4753af`，不改） | 507,419 B | `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07` |
| NikonFirmwarePatch 后期 F LUT 包 v0.5.2（`build/inputs/lut/NikonFirmwarePatch-v0.5.2-F-LUT.zip`，不入库） | 1,588,621 B | `ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53` |
| 使用手册 `manuals/Z8-Beginner-Guide.pdf`（不入库，作者 YCX81） | 4,214,057 B | `76ead8275089f133a7580dd66807313757d48e49f6be1134d7dbb137ddf67d11` |
| 使用手册 `manuals/YCXz8固件功能及使用说明.pdf`（不入库，作者 YCX81，数据目录里叫 `YCXz8-firmware-manual.pdf`） | 4,900,649 B | `2b67bd3260a509f6804daef07522968ddb2b03fa12b5df18f79ab59de695aa9e` |
| 卡上资源目录 `card-assets/`（18 个文件，不入库） | 21,936,362 B 合计 | 逐个文件记在 `rules/card-assets.json` |

预编译补丁由 `scripts/build_release_patch.py` 从原厂 MAIN `2b43a31c…` 到合成 MAIN `bae99685…` 渲染，补丁头的 `build_id` 是底座的 `0xABB06030`。它共 540,364 条记录，data 记录携带新字节 2,856,861 B，copy 指令合计 90,410 B。对 C 3.11 stock MAIN 的 16 字节重合是 0 段。12 字节和 8 字节的残留 2026-12-22 按 `stock_leak_stats` 的合并规则实测：2,686 段 / 34,861 B 和 19,622 段 / 189,545 B，与 `MAIN_0447n1.bi`、`MAIN_0448p0.bi` 的 16 字节重合都是 3,151 段 / 125,521 B。测量前用 r32 的补丁 `f17853cd…` 复核，得到 2026-12-15 记录的全部数值。

卡上资源。`card-assets/` 在 worktree 根目录，不入 Git，只有清单 `rules/card-assets.json` 入库。18 个文件分三个子目录：`ipu/` 11 个（expeed7-models 固定提交 `ba7270a` 的 9 个，加 TRUNK1 和 FIELD1），`neupro_s/` 6 个 QData 文件，`filmsim/` 1 个 `ZF_GRAIN.BIN`（27,588 B，从尼康固件提取）。TRUNK1 和 FIELD1 两个文件各 1,543,790 B，来自百度贴吧尼康吧吧友「残念ながら.」的项目 E7.5-preview（https://tieba.baidu.com/p/11307392932），投放时都改名为 `PCNNP744.BIN`（D30）。IPU 文件的 64 字节 `Z8M1` 头里 `+0x08` 是槽号：`PCNNP744.BIN` 为 0，`PCNNP754.BIN` 为 4，`PCNNP700.BIN` 为 5，`PCNNP740.BIN` 为 6，`PCNNP750.BIN` 为 7。

卡上模型文件清单 `card-models.json`（schema `z8-modfusion-card-models/v1`）记 8 个固定文件名（`PCNNP700.BIN`、`PCNNP740.BIN`、`PCNNP744.BIN`、`PCNNP750.BIN`、`PCNNP754.BIN`、`QDATA_ANI.BIN`、`QDATA_VEH.BIN`、`ZF_GRAIN.BIN`）、7 个类别的可选版本和默认选择（`700:opt|740:opt|744:field1|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2`，D16）、每个模型文件的大小和 SHA-256。`ZF_GRAIN.BIN` 默认写入（D14）。

图形界面数据目录 `build/gui-data/`（2026-12-22 由 `scripts/build_gui_data.py` 生成）共 47 个文件：根目录 7 个（`release-manifest.json`、补丁、`card-models.json`、`card-assets.json`、`model-info.json`、两个图标），`models/` 18 个（相对路径与 `card-assets/` 相同），`tools/` 3 个，`manuals/` 2 个，`fonts/` 3 个，`licenses/` 14 个。滤镜槽管理工具在构建时改写：源文件里 113 处大写 `FENESTRA` 换成 `FWEXT`，`Fenestra` 和 `fenestra` 两种写法（12 处和 20 处）不动，改写结果的大小和哈希记在 `src/z8aio_gui/companion_tools.py`。后期 F LUT 包换成 v0.5.2，LUT 数据与 v0.5.1 相同。两份使用手册核对大小和 SHA-256 后改用 ASCII 文件名放进 `manuals/`。Windows 可执行文件由用户在 Windows 侧用 `scripts/build_gui_exe.ps1` 构建，不在计划丙的自动化里，到本记录为止没有重建。

归档。r32 时期的同名发布文件由 `scripts/build_release_patch.py` 的归档步骤移进 `build/archive-0xF9CAEA98/`（只在本地，裁定 R63），分三组。第一组是真机验证过的升级包 `Z_8_AIO_0501p1.bin`（Build ID `0xF9CAEA98`，SHA-256 `1abff5b6…`）。第二组是 r32 底座 `compose()` 的四个产物，在 `compose-r32-0xCB2B4F19/` 里（补丁 `f17853cd…`、MAIN `f2f3e188…`、升级包 `81c4d860…`、`report.json`）。第三组是重写之前的入库清单 `release-manifest.json` 和从 git 删除的组合表 `model-combinations.json`（`69f42cb3…`）。目录里的 `README.txt` 列出三组文件和它们的 Build ID。删除本 worktree 之前把这个目录整个复制到持久位置。

构建期检查 S7 到 S12 在这份合成上的结果：

| 检查 | 结果 |
|---|---|
| S7 卡上资源文件与手册 | `card-assets/` 的 18 个文件与 `rules/card-assets.json` 逐个相同（大小、SHA-256、IPU 文件的槽号），两份 PDF 的大小和 SHA-256 与 `companion_tools.py` 记的相同，两个目录都不在 Git 里。图形界面投放出的 `FWEXT` 只含清单里的文件，逐字节相同 |
| S8 单元测试 | 计划丙 Task 6 在 `ab4099b` 上快速套件 625 通过，4 跳过（要 PySide6 或 Windows），0 失败。带模拟器的慢速冒烟测试 8 通过。完整套件由 Task 8 在最终评审修正之前的 `64ce193` 上运行一次：713 通过，4 跳过（3 项要 PySide6，1 项只在 Windows 执行），0 失败，用时 25 分 41 秒，明细在 `docs/manual-verification.md` 第十一节。最终代码上的完整套件结果待填，见本节末尾 |
| S9 双跑一致性 | 计划丙的各任务都没有改动合成：Task 2 和 Task 4 各自调用 `compose()`，MAIN 与升级包的哈希等于上表。`build/aio-z8ext/` 现在的三个文件 2026-12-22 用 `sha256sum` 核对，等于上表 |
| S10 用户侧流程 | 用补丁加原厂包重建（`python3 -I -S scripts/release_firmware.py build`），升级包 SHA-256 等于 `89e9f3dc…`，与 `compose()` 写出的那一份逐字节相同。`verification.json` 29 项检查，28 项 PASS，1 项 NOT_RUN（`independent.alternate_decoder`，用户侧不执行）。只有一份固件 |
| S11 独立解封 | `nikon-fw-key-tool/decrypt_firmware.py` 解出 5 个模块（`ex2070_030000.bi`、`_tpj01_0210.bin`、`eg2070_0501p1.bi`、`vr2070_010100.bi`、`li2070_0311b0.bi`），各模块 CRC 与包 CRC 通过，解出的 MAIN 模块等于 `main.main` 加 2 字节 CRC16 尾，其余 4 个模块与原厂包逐字节相同 |
| S12 可执行映射记录 | 前像等于 card-wav 的记录 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}`，后像只把终点延长到 `0x44F75000`（见上一节） |

验证状态：z8-qemu 自动化冒烟 2026-12-22 在这份合成上通过，项目是 V1、V2、V3、V3b（`SAFE.FLAG` 在 `FENESTRA/`、`FWEXT/` 和卡根三个位置）、V3c、V3d（空 `FWEXT` 卡激活）和 V4 的 `FWEXT` 变体，明细见 `docs/manual-verification.md` 第十一节。这份合成没有上真机，交互核验（V5 到 V10）也没有在它上面做，`release-manifest.json` 的 `device_verified` 是 `false`。真机验证从完整的 05.01.p1 开始，D1 通过后 D3 先于其余各阶段做（D21），规程见 `docs/plan-device-stages.md`。

复现命令在仓库根目录执行。`uv run python scripts/build_release_patch.py` 重新合成、归档旧文件、渲染补丁、生成 `card-models.json`，并把实测值写回 `release-manifest.json`。`uv run python scripts/build_gui_data.py` 生成数据目录，它要先备齐 `card-assets/`、`manuals/`、`build/inputs/lut/` 里的 F LUT 包 v0.5.2 和 `build/aio-z8ext/`。命令行套件由 `uv run python scripts/build_release_kit.py build/z8-modfusion-kit-v1.1.0` 组装，套件在根目录附带 `card-models.json`，不带模型文件。设计与实施计划见 `docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md` 与 `docs/superpowers/plans/2026-12-22-z8-extended-integration-plan-c.md`。

计划丙收尾（Task 8，2026-12-22）。完整测试套件在 `64ce193` 上运行一次，这是最终评审修正之前的代码，命令是 `uv run pytest -q -rs -p no:cacheprovider`，14:44 到 15:10。结果是 713 通过，4 跳过，0 失败，用时 25 分 41 秒，退出码 0。跳过的 4 项里 3 项需要 PySide6，1 项只在 Windows 执行。套件跑完后把上面两条命令各运行一次。`uv run python scripts/build_release_patch.py` 用时 52.9 秒，重新合成之后 `main.main`、升级包、补丁和 `card-models.json` 的 SHA-256 与上表相同。补丁 `Z_8_AIO_0501p1.patch` 是 2,471,714 B，SHA-256 `6781275f303e2fdb68933d760ca828bb68a81dfcdbbc09e72721829b3570072b`。`release-manifest.json` 的内容没有变，那次运行之后仍是 4,196 B，SHA-256 `dad1dfa079996dfb2095dbf4522d276675f858566c46040c770268876de16e11`（这是 15:11 那次运行时的值，之后的变化见下一段）。`uv run python scripts/build_gui_data.py` 生成的数据目录仍是 47 个文件，逐个文件的 SHA-256 与运行前相同。只有 `build/aio-z8ext/report.json` 的 SHA-256 变了，原因记在 `docs/manual-verification.md` 第十一节第 6 小节。Windows 可执行文件没有在这里构建。它由用户在 Windows 主机上用 `scripts/build_gui_exe.ps1` 构建，该脚本第 116 行的 `--include-data-files` 三段式写法要到那时才能第一次得到验证。这个写法把 `models/` 下的 `.BIN` 文件递归带进程序。

最终评审修正（计划丙 Task 7 的第 2 轮修正，2026-12-22）。`scripts/build_release_patch.py` 里进入 `release-manifest.json` 的三句文字改了，脚本在代码提交 `a60f90c` 的源码上又运行一次，用时 52.2 秒。`release-manifest.json` 现在是 4,353 B，SHA-256 `6cfee16e5744f4ab1d8c9561f65596f30d4ae7f7f2c54403fc44932cd129fbb3`，只有 `notes`、`card_models.source` 和 `card_assets.source` 三句与上一段不同。`main.main`、升级包、补丁和 `card-models.json` 的 SHA-256 与上表相同。随后 `scripts/build_gui_data.py` 运行一次，数据目录仍是 47 个文件，只有 `release-manifest.json` 的哈希换了。

最终代码的提交是 `a60f90c`（计划丙最终评审的代码修正），其后的提交只改文档。完整套件在 `17edebd` 上运行一次（2026-12-22 18:57 到 19:24）：714 通过，4 失败，4 跳过，用时 26 分 39 秒。4 个失败都是模拟器引导窗口测试（`test_boot_smoke_final_package`、`test_boot_smoke_and_probe_with_empty_fenestra_card`、`test_boot_smoke_with_empty_fwext_card_is_active`、`test_base_boot_smoke_without_card`），症状相同：120 秒窗口内只有 57、57、2、57 项检查，没有失败的检查项，零 panic，固件 SHA-256 正确，模拟器干净退出。原因是主机负载：运行期间另一个会话在渲染视频并运行语音模型，模拟器用指令计数时钟，CPU 被抢时窗口内推进的虚拟时间变少。同样的测试在负载下单独重跑一次仍是 57 项；主机空闲后（负载 0.9）再单独重跑这 4 项：4 通过，用时 9 分 15 秒。冒烟代码、冒烟测试和合成流程自 `ab4099b` 起没有改动。完整的空闲主机上的整套运行没有再做。

## 合成产物冻结（2026-12-15：加入自动模式对象分类模型，Build ID `0xF9CAEA98`，2026-12-15 用户真机验证签收）

本版在 V71.7-r32 底座与既有叠加层之上加入 2 类 NeuPro-S 自动模式对象分类模型：QData Animal 位于 MAIN 偏移 `0x1CAF7E0`（裸载荷 1,083,248 B），QData Vehicle 位于 `0x1BB0E30`（裸载荷 1,042,864 B）。每类提供原厂、V1、CAL、V2 四个选项，默认 V2。基础补丁继续跳过全部 7 类对焦优化模型，字节与哈希保持 r32 冻结值；GUI 与命令行套件改为携带 15 个修改版模型和 1920 组合映射表 `model-combinations.json`（schema v2）。问号说明卡片只显示文字，GUI 数据目录不再打包对比图。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 基础 MAIN（不含 7 类对焦优化模型） | 81,856,277 B | `6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b` |
| 默认推荐组合合成 MAIN（7 类模型，自动模式两项 V2） | 81,856,277 B | `8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6` |
| 默认推荐组合升级包 Z_8_AIO_0501p1.bin | 99,099,685 B | `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e` |
| 预编译基础补丁 Z_8_AIO_0501p1.patch | 1,951,745 B | `f17853cdc46d1523f9318b3e477b743bb4d0b1d712618399bb80f0ce9ae7035e` |
| 1920 组合校验表 model-combinations.json | 647,495 B | `69f42cb32f3d86cd877ca179a61685616d0af0ecd689b29cd2f5ea69351a6e60` |
| 默认推荐组合 Build ID / 基础 Build ID | 无 | `0xF9CAEA98` / `0x97D1176C` |

本版完成了合成、合成报告和组合表生成。z8-qemu 自动化冒烟（V1 到 V3c，V4 读卡证据与 V5 固定巡检没有在这个冻结上执行）与交互核验已通过，用户于 2026-12-15 在真机上按阶段验证并签收，这次验证不是严谨的全覆盖测试，没有逐项结论。`release-manifest.json` 的 `device_verified` 已于 2026-12-16 改为 `true`。Windows GUI 可执行文件的界面核验待做。结果明细见 `docs/manual-verification.md` 第九节。

## 合成产物冻结（2026-12-15：05.01.p1 换 V71.7-r32 底座重冻结，Build ID `0x81EF5A99`，没有上真机，由 `0xF9CAEA98` 取代）

本版把底座从 V71.7-r31 换成 V71.7-r32（子模块 `c027a6b`，tag `v71.7-r32`），固件身份保持 05.01.p1，GUI v1.1.0 与套件 1.2.0 的版本号也不变（用户 2026-12-15 决定）。合成流水线的源代码逻辑没有改动，只有 `src/z8aio/base.py` 的固定值换成 r32 底座，另加两条只读断言（链落空回落点 `0x4032E134` 的底座字、四个跳板落在换窗窗口内）。四叠加层、Live 录音保护、spaf 默认全开、扩展拍摄菜单库修复与 card-wav 连拍修复都按上一冻结的写序落到 r32 底座上。叠加层对 r31 底座与 r32 底座分别求差，两份差的掩码相同。上一冻结（`0x3F36A3C0`）尚未真机复验的两项（扩展拍摄菜单库开关持久化、连拍快门声）并入本版的真机阶段 D5 与 D7 一起复验。本版与上一冻结的 Build ID 不同，升级包、补丁与组合表的文件名相同，落盘与分发前先把旧文件移入带 Build ID 的存档目录，防止同名覆盖。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 基础 MAIN（不含 5 段 PCNNP 模型） | 81,856,277 B | `6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b` |
| 默认推荐组合合成 MAIN（含 `PCNNP744_V4`） | 81,856,277 B | `09b804870be04ded54131feef26fdeac8287d7dbb55dd0dee6e315eaddacfa51` |
| 默认推荐组合升级包 Z_8_AIO_0501p1.bin | 99,099,685 B | `71d5a6f1336bb475ea7e5ec46376f9376ee4d30988a1f5f541aada2a08161367` |
| 预编译基础补丁 Z_8_AIO_0501p1.patch | 1,951,745 B | `f17853cdc46d1523f9318b3e477b743bb4d0b1d712618399bb80f0ce9ae7035e` |
| 120 组合校验表 pcnnp-combinations.json | 37,389 B | `ab53e295b13b8ef18ca6b7f4c15e727ae991e8469236ad7b773bbdd75069ebfc` |
| 默认推荐组合 Build ID / 基础 Build ID | 无 | `0x81EF5A99` / `0x97D1176C` |

已完成的验证与待办：

- 构建期：r32 底座在本机逐字节复现（`tests/test_base.py`）。合成流水线通过全部快速审计（底座哈希复现、单写者与对账覆盖、字符串 ID 审计、RAM 别名普查、extbank 终检），NFP v0.5.1 等价审计结果与 r31 相同，记录在 `docs/analysis/conflicts-r32.md` 与 `docs/analysis/nfp-parity-r32.md`。
- 2026-12-16 说明：这个冻结没有上真机，交互核验也没有做，用户直接验证了加入自动模式模型后的 `0xF9CAEA98`。下面两条是 2026-12-15 当时的待办，保留作记录。
- z8-qemu 自动化冒烟已过（2026-12-15）：V1 无卡引导（208 项检查）、V2 链上探针（处理器 `0x401EC618` 命中）、V3 激活态、V3b `SAFE.FLAG` 旁路、V3c 老卡兼容、V4 读卡证据与 V5 自动化巡检，结果与 r31 对照逐项相同，零 panic。交互核验（V5 到 V10 与 r32 新功能巡检）由用户在模拟器里人工完成，待做。
- 真机验证待做：底座已换，D1 到 D7 全部重做，另加 D8（r32 的新功能）。上游 r32 声称修复的 LUT 页黑边、拍后自动回看、10-bit HIF 的颗粒与 HDF 等问题，在本整合版本上都待真机确认。`release-manifest.json` 的 `device_verified` 已按重冻结先例置回 `false`，验证通过后再更新为 `true`。
- 发布构建物：预编译补丁与 120 组合表已由 `scripts/build_release_patch.py` 重生成（补丁里 16 字节以上的原厂子串为 0，用户侧重建的哈希等于清单值）。命令行套件与 Windows GUI 程序待随新补丁（`f17853cd…`）重建。

复现命令是 `uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio'))"`。合成报告在 `build/aio/report.json`。预编译补丁由 `uv run python scripts/build_release_patch.py` 重生成，这个脚本会把复算出的补丁、组合表、升级包与合成 MAIN 的值写回 `release-manifest.json`。发布侧冻结常量在 `release-manifest.json` 与 `tests/test_release_tool.py`。产物文件在 gitignored 的 `build/` 下。

### 前一冻结版本：05.01.p1（Build ID `0x3F36A3C0`，r31 底座 + 扩展拍摄菜单库修复 + card-wav 连拍修复，复验待做）

本版在上一冻结（`0x97FB20DB`）之上合入「扩展拍摄菜单库开关持久化」修复：剔除 spaf 层对两条原厂 DS 条目表字段的重定向（DS `0x0200054B` 扩展拍摄菜单库开关与 DS `0x02001D76`，存储指针与默认模板各两字段回归原厂值），并作废 spaf 保存桩里借用这两条 id 的设置事务（acquire 恒返回 NULL）。相对 `0x97FB20DB` 的全镜像差异恰为 6 处 22 字节（两组条目字段 + 保存桩 acquire 位 + Build ID），另见 `docs/analysis/extbank-persistence.md` 与 `src/z8aio/extbank.py`。固件身份仍为 05.01.p1。同版合入「card-wav 连拍修复」：m2_api 的两道循环连拍 kind 门从只认 kind 6 扩展为原厂分派位掩码 0x2222040 的全集 {6,13,17,21,25}（快门音类型 A-E），槽 kind 恢复实际值；尾段释放点从帧级 stop 0x40F9D00C 迁到拍摄序列收尾 0x40F9D06C（全固件唯一清 0xA03BC7014 的函数入口），三段跳板落 spaf 窗内零区 0x40A38200。相对 `0x6BBE681E` 的全部差异恰为本修复的 5 处补丁字（17 B）+ 跳板区（123 B）+ Build ID 重算；相对 `0x97FB20DB` 则另含 extbank 的 6 处。详见 `docs/analysis/cardwav-burst.md` 与 `src/z8aio/cwburst.py`。本版建在 r31 底座上。下面各项验证记录与待办是 2026-12-14 当时的状态，本版没有做完的真机复验项已并入上一节当前冻结的真机阶段。

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 基础 MAIN（不含 5 段 PCNNP 模型） | 81,856,277 B | `77ab9a92c1f6eff31054cbf895cd3a1a579333476b4c2fe6abf23e4986d9a40f` |
| 默认推荐组合合成 MAIN（含 `PCNNP744_V4`） | 81,856,277 B | `13af1af4c8f42ced740b44bc091f5ec285f4d6ea0c85ebdef868f58d4c670542` |
| 默认推荐组合升级包 Z_8_AIO_0501p1.bin | 99,099,685 B | `e58a94fc21105c843beceffc57b3a8bfecd201b27ab80444d0a963340b3eae00` |
| 预编译基础补丁 Z_8_AIO_0501p1.patch | 1,922,950 B | `9af6501d2bb9b8cf8d89925798392b8e5c8e9412017905d5e1fe2096b70f5a27` |
| 120 组合校验表 pcnnp-combinations.json | 37,389 B | `eb309438bba202d0316ab863bcc0478031fca99c238b7c97c4793ee8f53c65e5` |
| 默认推荐组合 Build ID / 基础 Build ID | 无 | `0x3F36A3C0` / `0x49CC93BF` |

已完成的验证与待办：

- 构建期：静态检查和全部审计通过（底座哈希复现、单写者与对账覆盖、字符串 ID 审计、RAM 别名普查、extbank 终检、双跑一致性，`tests/test_compose.py` 与 `tests/test_extbank.py`）；与修复前镜像 A/B 对比恰 6 处 22 字节。
- z8-qemu 自动化冒烟已过：`tests/test_smoke.py` 全部 28 项（含变长包引导、带卡探针、`SAFE.FLAG` 旁路、链上执行证据）。拍摄就绪模式人工核验与扩展拍摄菜单库开关的交互验证待做。
- 真机复验待做：重点新增「扩展拍摄菜单库设 ON → 关机 2 秒 → 开机仍为 ON」回归项；建议连同 spaf 勾选持久化与 A/B 库切换一并复验。`release-manifest.json` 的 `device_verified` 已按重冻结先例置回 `false`，复验通过后再更新为 `true`。
- 发布构建物：预编译补丁与 120 组合表已由 `scripts/build_release_patch.py` 重生成；命令行套件与 Windows GUI 程序待随新补丁（`8c490331…`）重建。（2026-12-15 订正：该冻结的补丁是 `9af6501d…`，`8c490331…` 属 0x6BBE681E）

2026-12-14 当时的复现命令是 `uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio'))"`。底座换成 r32 之后，同一条命令在当前源码上生成的是上一节的当前冻结，不是本版。合成报告在 `build/aio/report.json`（新增 `extbank` 节，记录剔除的 4 条 carrier 补丁与保存桩作废位点）。预编译补丁由 `uv run python scripts/build_release_patch.py` 重生成。发布侧冻结常量在 `release-manifest.json` 与 `tests/test_release_tool.py`。产物文件在 gitignored 的 `build/` 下。

### 前一冻结版本：05.01.p1（Build ID `0x6BBE681E`，extbank 修复，复验待做）

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 基础 MAIN（不含 5 段 PCNNP 模型） | 81,856,277 B | `edab289e5aa1dda33c8909ee2b159f0083beaa0f37400383eaff3afb5b801919` |
| 默认推荐组合合成 MAIN（含 `PCNNP744_V4`） | 81,856,277 B | `fc802b5fa42bce327aebe2ed5640cfaa771204302a910a7c579b6ca37874920e` |
| 默认推荐组合升级包 Z_8_AIO_0501p1.bin | 99,099,685 B | `b2994624d6523e9b86ad2ecc6ccff5e40586ee79bdae3ef49189a5f1e7dcb29b` |
| 预编译基础补丁 Z_8_AIO_0501p1.patch | 1,922,812 B | `8c490331ce3ac90f554ef06006cd8fc562fa481eebd23145d8d249414abe3dd5` |
| 120 组合校验表 pcnnp-combinations.json | 37,389 B | `2db78e09e96a1ab4dd59da07a6d3a624b3115f078b3fb01b60e97107e4da7d4b` |
| 默认推荐组合 Build ID / 基础 Build ID | 无 | `0x6BBE681E` / `0x17A8D8B4` |

本版在 `0x97FB20DB` 之上合入「扩展拍摄菜单库开关持久化」修复（剔除 spaf 层对两条原厂 DS 条目表字段的重定向并作废保存桩事务，相对 `0x97FB20DB` 差异 6 处 22 字节，见 `docs/analysis/extbank-persistence.md`），其余沿 `0x97FB20DB` 的记载。

### 前一冻结版本：05.01.p1（Build ID `0x97FB20DB`，spaf 默认全开，已真机验证）

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 基础 MAIN（不含 5 段 PCNNP 模型） | 81,856,277 B | `66336c0c048af1a51a74f253e675472ffce4cc75d5726e3f01ca52449ed11d1f` |
| 默认推荐组合合成 MAIN（含 `PCNNP744_V4`） | 81,856,277 B | `bc0dc1ee85c398923ee7b68dc18e523e3e73f4ce9cfee03f0d2f0658810fc714` |
| 默认推荐组合升级包 Z_8_AIO_0501p1.bin | 99,099,685 B | `7496c16805e1b97f6bb9f74daf41779dc958d4cdfd02d9a4b0beeb1b28964d35` |
| 预编译基础补丁 Z_8_AIO_0501p1.patch | 1,922,835 B | `d1eb47b6aecade909057bd6e8d4e52a896c649a16c00f580f189039e98b2a957` |
| 120 组合校验表 pcnnp-combinations.json | 37,389 B | `e94a2f79952c681bee78a690a28922b15b8ad96457f6efec8ecec8be610119de` |
| 默认推荐组合 Build ID / 基础 Build ID | 无 | `0x97FB20DB` / `0x95543D2B` |

本版在 `0x97FB20DB` 之上合入「扩展拍摄菜单库开关持久化」修复（见本节上文的当期冻结说明与 `docs/analysis/extbank-persistence.md`），相对 `0x97FB20DB` 差异 6 处 22 字节；其余内容沿 `0x97FB20DB` 的记载（底座 V71.7-r31，固件身份 05.01.p1，四叠加层 + Live 录音保护 + spaf 默认全开按 r31 布局适配）。上一冻结构建（Build ID `0x1F84ADA1`）已于 2026-12-13 完成真机分阶段验证 D1 到 D7；合入 spaf 默认全开跳板并重冻结为 `0x35236C7C` 后，已于 2026-12-14 完成 z8-qemu 人工核验与真机复验，`release-manifest.json` 的 `device_verified` 已更新为 `true`。该版本的验证记录：

- 静态检查和构建期校验通过，包括底座哈希复现、单写者与对账覆盖、字符串 ID 审计、RAM 别名普查和双跑一致性（`tests/test_compose.py`）。
- z8-qemu 自动化冒烟与交互核验通过：基线 `0x1F84ADA1` 通过 V1 到 V4、V3b、V3c、会话甲（V5、V6、V8、V9、V10）、会话丙（`SAFE.FLAG`）及 V5 自动化巡检；重冻结的 `0x35236C7C` 通过无卡与带卡冒烟探针（V1、V2、V3）及拍摄就绪模式人工核验（照片 10 项与视频 7 项主体识别默认全勾选且切换刷新正常，零 panic 与零 `Z8_UNKNOWN`）。详见 `docs/manual-verification.md`。
- 真机分阶段验证通过：基线 `0x1F84ADA1` 于 2026-12-13 通过真机 D1 到 D7（含 D4 五类主体识别模型与 D5 自定义快门音 V7，不含需要自备 `ZF_GRAIN.BIN` 的动态 Zf 颗粒）；重冻结版 `0x35236C7C` 已于 2026-12-14 通过真机复验并签收。详见 `docs/plan-device-stages.md`。

### 前一冻结版本：05.00.p1（r17 底座，真机结论同 04.06.p1）

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN | 81,856,277 B | `9df464f8682bd723cc19780184e5864907b7335f2816cb7a41a493a0fd6452b6` |
| 合成升级包 Z_8_AIO_0500p1.bin | 99,099,685 B | `12290f9faf699984e282fa3903cdcd58bc9bb435b1fbb3ff04c9882f8d2e5079` |
| 预编译补丁 Z_8_AIO_0500p1.patch | 7,499,993 B | `703ae5c2311ac3c33a3dfdbacf991573554c540ad0d1823a25e4d0264c717627` |
| Build ID | 无 | `0xD5E590E5` |

本版为发布前版本标识改版：内容与 04.06.p1 相同，仅五处身份位点（公共版本指令族、运行时身份、尾身份、尾横幅、Build ID）由 identity.py 终写为 05.00.p1（CRC16 邻域只守恒断言、不写入），包容器模块名随之变为 `eg2070_0500p1.bi`。本版（05.00.p1）已通过 z8-qemu 引导冒烟与链上执行探针（2026-12-12，tests/test_smoke.py 门禁：208 项检查全过、零 panic、拍摄就绪、链上五级执行证据）。真机验证与五类主体识别模型验证结论沿用 04.06.p1（内容相同）。复现与证据见 `docs/analysis/pcnnp-r17.md`；双跑一致性由 `tests/test_compose.py` 门禁。本机的 `build/z8-modfusion-kit-v1.0.0/` 里保留着这一版的套件和预编译补丁，配合原厂包可以重新生成 `Z_8_AIO_0500p1.bin`。产物文件在 gitignored 的 `build/` 下。

### 更早的冻结版本：04.06.p1（已真机验证）

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN | 81,856,277 B | `1c0e9760ae44a69f71f455ad72ebd5fc391bf2b28ef35fd6ea2911d1bf1bb831` |
| 合成升级包 Z_8_AIO_0406p1.bin | 99,099,685 B | `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511` |
| Build ID | 无 | `0x7F71DFF6` |

04.06.p1 相对 04.06.p0 新增 PCNNP 主体检测模型层（expeed7-models 五模型等长 body 覆盖，compose 写序 5d、身份终写之前），已通过 z8-qemu 引导冒烟与链上执行探针（2026-12-11，208 项检查全过、零 panic、拍摄就绪、链上五级执行证据），并已完成真机验证，五类主体识别模型也已通过真机验证。产物备份在 gitignored 的 `build/aio-0406p1-backup-20261212/`。

### 回退版本：04.06.p0（已真机验证；对外发布统一延后，2026-12-11 维护者决定）

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN | 81,856,277 B | `727d82e880c97f449208f1409858944620bbd3f5db9ac520c9807afe6d4f463b` |
| 合成升级包 Z_8_AIO_0406p0.bin | 99,099,685 B | `c38e412710b43bf71504a84a15c18a8c0b19f99b500ad5c16f8f1296e0d9bca2` |
| Build ID | 无 | `0xBD0FEC37` |

p0 为 2026-12-10 独立评审修复重冻结版，已通过 z8-qemu 冒烟与真机验证；需要原厂主体检测行为时回退到 p0（回退可得性随发布决策一并解决）。其相对 2026-12-09 终审修订版（提交 50dd1db，MAIN `f4db37c6…`，包
`aeaca267…`，Build ID `0xB1BB1860`）改了两处固件内容：字符串 id 换位（spaf 标题
0xCB7 改 0xFAD，card-wav 标签 0xEBA..0xECE 改 0xFAE..0xFC2），card-wav 单元 m2_api 的
一条指令换成 Live 录音保护跳板（0x44F6C330 跳 0x40A37000）。首版（3674d014…）的两类
错误字节已在前一版修复。复现与构成明细见 `docs/analysis/freeze-r17.md`；双跑一致性由
`tests/test_compose.py` 门禁。产物文件在 gitignored 的 `build/` 下。
