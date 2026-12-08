# 基线钉版记录（BASELINE）

日期：2026-12-08。本文件记录整合输入的全部钉版事实。子模块一律按提交哈希固定。

## 七个子模块

| 仓库 | URL | 引用 | 钉版提交 | 备注 |
|---|---|---|---|---|
| NikonFirmwarePatch | https://github.com/XinmiaoZhao/NikonFirmwarePatch.git | tag v0.5.1 | `25fefa1e17f321ee285bea77b3c54427f9912e4b` | 注释 tag 对象为 `23cdedb8`，指向上述提交。git tag 不含预编译单元（.gitignore 排除 *.bin），单元取自 Release 资产 toolkit.zip |
| fenestra-z8 | https://github.com/YCX81/fenestra-z8.git | tag v71.7-r17 | `fe56c7e55abd7ed984de2c0b06b97d91ec2465e4` | 注释 tag 对象为 `0f4abe60`，指向上述提交。设计文档早期表述「提交 0f4abe6」实为 tag 对象哈希，内容一致 |
| z8-single-point-subject-detection | https://github.com/South-Bridge/z8-single-point-subject-detection.git | tag v36-lite | `f1f6ac97fc7eff3b04bfbce72c23597a351f88f0` | 轻量 tag，即提交本身 |
| z8-card-wav | https://github.com/PIPA12344/z8-card-wav.git | tag v0.1.1 | `2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6` | 轻量 tag，即提交本身 |
| z8-qemu-ycx81 | https://github.com/YCX81/z8-qemu.git | main | `d371ead7b3804a90342a6b57bc5bc3d55124ab62` | fenestra from-stock 构建器伴生仓（--qemu-root）。钉 2026-12-08 的 main 头；其与 r17 构建器的兼容性由 P0 固定哈希复现作门禁，复现失败则回到本文件换钉 |
| z8-qemu | https://github.com/GoldJohnKing/z8-qemu.git | 本地分支 feature/experimental-grown-main | `ac94090043fa64b06a1c5104ecad94be8a14d5c2` | **该提交未推送**（本地分支尖端，含变长 MAIN 加载支持，是变长包冒烟的硬前提）。`.local/build/qemu-system-aarch64`（SHA256 `0d388fde…`）即由此树构建。从 GitHub 重新克隆本子模块需要先推送该分支 |
| nikon-fw-key-tool | https://github.com/mkx173/nikon-fw-key-tool.git | main | `33426e892afd329a3b366b73776bcf53b9ac4ee8` | MAIN 解密工具。密钥恢复需要 Z6/Z7II/Z50 三机型原厂包，见下 |

## 原厂固件与夹具（不入 git，位于 z8-qemu/.local/firmware/）

| 文件 | 大小 | SHA256 | 用途 |
|---|---|---|---|
| Z_8_0311.bin | 99,051,117 B | `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96` | 原厂 C 3.11 更新包，统一基准 |
| stock MAIN（解包后前 81,807,709 B） | 81,807,709 B | `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853` | 各层写入集的参照系 |
| Z_6_0380.bin、Z7_2_0170.bin、Z_50_0260.bin | — | 见各自文件 | nikon-fw-key-tool 密钥恢复辅助输入 |

## NFP Release 资产

`NikonFirmwarePatch-v0.5.1-toolkit.zip`：来自 GitHub Release v0.5.1（2026-11-22），以 Release 的 SHA256SUMS.txt 与 tag 内 resources/compiled.json 双重校验后使用（Task 7 下载入 build/inputs/）。

## 合成产物冻结（Task 15，2026-12-09 终审修订版）

| 产物 | 大小 | SHA-256 |
|---|---|---|
| 合成 MAIN | 81,856,277 B | `f4db37c61a0e7af202f4a00643a11a2e74b86ee06777b94468f9180dccdcd2c0` |
| 合成升级包 Z_8_AIO_0406p0.bin | 99,099,685 B | `aeaca267bd73c72c1cfd2fc0e42ff8ce18601c32b8432fd0db17029744f67d9a` |
| Build ID | — | `0xB1BB1860` |

首版（3674d014…）含终审指认的两类错误字节（10 处未迁移 0xC41 比较、
尾部 04.23.w0 横幅），已修复后重冻结。复现与构成明细见
`docs/analysis/freeze-r17.md`；双跑一致性由 `tests/test_compose.py`
门禁。产物文件在 gitignored 的 `build/` 下。
