# DEVELOPMENT.md

本文记录开发环境与当前事实：环境怎么搭、固定值在哪里查、工具怎么用。内容
随组件升级而更新（更新时机是发布级变更）。行为规则在仓库根的 AGENTS.md，
验证结果不进本文。

## 一、开发环境

- WSL2 Ubuntu 26.04，JDK 25。
- 本地工具统一放在 `tools/`（已 gitignore）。启用方法：`source tools/env.sh`
  （设置 PATH、JAVA_HOME、GRADLE_USER_HOME、LD_LIBRARY_PATH）。
- `tools/llvm-libs/` 存放 LLVM 官方预编译包需要的旧版库（libxml2、
  libpython3.10、ncurses），clang 和 lldb 共用。
- 克隆后初始化子模块：`git submodule update --init --recursive`。Python 环
  境用 `uv sync` 管理。

| 工具 | 路径 | 用途 |
|---|---|---|
| LLVM 19.1.7 | `tools/llvm-19.1.7/bin` | clang/ld.lld/llvm-objcopy/llvm-nm。AArch64 裸机构建只用这条编译链 |
| LLVM 19.1.5 | `tools/LLVM-19.1.5-Linux-X64/bin` | refs/Fenestra-Z8-C311-source 的 wlm 与底座构建（该仓库定锚工具链）。ld.lld 需 `tools/llvm-libs/usr/lib/x86_64-linux-gnu` 的 libxml2（LD_LIBRARY_PATH） |
| LLVM-MinGW 20261202 | `tools/mingw-w64/bin` | 交叉编译 Windows 精简 FFmpeg（`x86_64-w64-mingw32-clang`，UCRT） |
| Ghidra 12.2 | `tools/ghidra_12.2_PUBLIC` | 逆向。headless 运行用 `support/analyzeHeadless` |
| ReVa | `tools/bin/reva` | AI 辅助 Ghidra 逆向 CLI，用法见第六节。venv 在 `tools/reva-venv`，扩展在 `ghidra_12.2_PUBLIC/Ghidra/Extensions/reva`，源码在 `tools/src/reva` |
| gdb-multiarch 17.1 | `tools/bin/gdb-multiarch` | 包装脚本，自带解包好的依赖。用于 QEMU 联调 |
| LLDB 19.1.7 | `tools/bin/lldb-z8` | QEMU gdb-remote 客户端，A53 侧静态取证。用法与禁令见下 |
| QEMU 11.1.1 | `z8-qemu/`（git 子模块） | Z8 全系统仿真。可执行文件在 `z8-qemu/.local/build/qemu-system-aarch64` |
| YCX81/z8-qemu | `refs/z8-qemu-ycx81`（git 子模块） | fenestra from-stock 构建器的伴生仓，提供 experiments 辅助脚本；已退出当前构建路径，仅保留待迁移 |
| exfat-inject | `tools/exfat-inject/exfat-inject` | 向 exFAT 分区镜像注入目录与文件（纯用户态 .NET，免挂载），用法见第四节 |
| preadlog.so | `tools/preadlog.so` | LD_PRELOAD 的 pread/pwrite 偏移记录器（读卡证据），用法见第四节 |
| ExifTool 13.67 | `tools/exiftool/exiftool` | NEF 元数据与线性化表读取（纯 Perl 免安装） |

LLDB 当前状态是 PARTIAL，只有原始 gdb-remote 包层可用。用法：attach 后先
发 `process plugin packet send vAttach;3` 取得 A53 进程的访问权，再发
`Hgp3.1`。之后用 `g` 或 `m<addr>,<len>` 读寄存器和内存。不要执行 `quit`，
它会向 QEMU 发送 gdb-remote 指令 k（kill），杀死仿真；要退出就直接结束
lldb 进程。也不要通过 M4 线程读 A53 地址，那会把仿真停住。

原厂输入与夹具（都不入库）：

- `z8-qemu/.local/firmware/Z_8_0311.bin`：原厂 C 3.11 更新包（用户自备）。
- 原厂包解包得到的 stock MAIN 等中间产物在 `build/inputs/`；NFP 重定位包在
  `build/inputs/nfp-bundles/`，字体在 `build/inputs/fonts/`。
- NFP Release 的工具包压缩包与后期 F LUT 压缩包放在 `build/inputs/nfp-v0.5.2/`
  与 `build/inputs/lut/`（构建前从对应 Release 下载）。
- `card-assets/` 与 `manuals/` 是图形界面数据构建的输入，同样不入库。
- QEMU 冒烟（release 档）另需要：`z8-qemu/.local/venv/`、
  `z8-qemu/.local/firmware/EX.bi`、`z8-qemu/.local/sensor-14bit.raw`、
  `z8-qemu/.local/build/qemu-system-aarch64` 与 `build/cards/` 下的模板卡。
- 交互核验会话的启动命令模板见本节末尾。

新 worktree 第一次跑测试时，底座复现（`reproduce_z8ext_base()`）没有缓存
会做一次真实构建（分钟级），之后带缓存只核对哈希（秒级）。

### z8-qemu 会话启动命令模板

先用稀疏复制把模板卡复制到 `/tmp/opencode/` 临时路径，再把临时副本传给
`--card`；`<MAIN_SHA256>` 替换为 `sha256sum build/aio-z8ext/main.main` 的
输出。在仓库根目录执行：

```sh
cp --sparse=always build/cards/<模板卡> /tmp/opencode/<会话名>.raw
rm -rf /tmp/opencode/<会话名>-ui-out
z8-qemu/.local/venv/bin/python z8-qemu/tools/run_native.py \
  --firmware build/aio-z8ext/main.main \
  --experimental-main-sha256 <MAIN_SHA256> \
  --mcu z8-qemu/.local/firmware/EX.bi \
  --qemu z8-qemu/.local/build/qemu-system-aarch64 \
  --raw z8-qemu/.local/sensor-14bit.raw \
  --card /tmp/opencode/<会话名>.raw \
  --output /tmp/opencode/<会话名>-ui-out \
  --port 8778 --native-controls --seconds 1800
```

需要读卡证据时，在命令前加
`PREAD_LOG=<日志> LD_PRELOAD="$(pwd)/tools/preadlog.so"`。打开浏览器访问
`http://127.0.0.1:8778`，等页面进入拍摄就绪后再开始核验。

## 二、固定值位置地图

仓库里不维护任何「冻结值文档」，所有固定值只有一处权威存放：

| 值 | 存放处 |
|---|---|
| 十个子模块的固定提交 | git 子模块索引（`git submodule status` 可见），URL 在 `.gitmodules` |
| 原厂包与 stock MAIN 的哈希 | `src/z8aio/fixtures.py` |
| 底座产物哈希、Build ID、字体哈希 | `src/z8aio/z8ext_base.py` |
| NFP 工具包与 bundle 的哈希、子模块提交号 | `src/z8aio/z8ext_nfp.py` |
| spaf 输入文件哈希 | `src/z8aio/harvest/spaf.py` |
| 合成产物、预编译补丁、card-models、card-assets 的大小与哈希 | `release-manifest.json`（发布脚本重写） |
| 卡上资源文件逐文件清单 | `rules/card-assets.json` |
| 三层写入对账表 | `rules/reconciliation.json`（合成时强制执行） |
| 内嵌配套工具与手册的哈希 | `src/z8aio_gui/companion_tools.py` |
| FFmpeg 源码与产物校验 | `scripts/build_ffmpeg_slim.py` 与 `build/ffmpeg-slim/manifest.json` |

发布侧的构建顺序：`scripts/build_release_patch.py`（补丁与清单）→
`scripts/build_release_kit.py`（命令行套件）与 `scripts/build_gui_data.py`
（图形界面数据目录）→ `scripts/build_gui_exe.ps1`（Windows 侧 exe）。
注意 `build_release_patch.py` 每次运行都会把 `release-manifest.json` 的
`device_verified` 写回 `false`，签收改 `true` 要在最后一次脚本运行之后。

## 三、子模块

| 仓库 | 路径 | 固定方式 | 备注 |
|---|---|---|---|
| NikonFirmwarePatch | `refs/NikonFirmwarePatch` | tag v0.5.2 | 底座里的 NFP 单元，GPL-3.0-only。bundle 的回退窗口另需要 v0.4.0 tag（仓库里有该 tag 对象） |
| z8-extended | `refs/z8-extended` | main 的固定提交 | C 4.71 底座来源，GPL-3.0-only 带 NOTICE 署名条款，取代已移除的 fenestra-z8 |
| z8-single-point-subject-detection | `refs/z8-single-point-subject-detection` | tag v36-lite | spaf，GPL-3.0 |
| z8-card-wav | `refs/z8-card-wav` | tag v0.1.1 | 自定义快门音，GPL-3.0-only |
| z8-qemu-ycx81 | `refs/z8-qemu-ycx81` | main 的固定提交 | 已退出任何构建路径，保留待迁移（fenestra 构建器伴生仓） |
| expeed7-models | `refs/expeed7-models` | main 的固定提交 | 对焦优化模型权重来源。CC BY-NC-SA 4.0 加摄影商用例外（LICENSE、EXCEPTIONS.md、NOTICE.md 随 GUI 数据目录分发），分发约束见 docs/release-assets.md |
| z8-qemu | `z8-qemu` | 分支 `feature/experimental-grown-main` | 变长 MAIN 支持的硬前提。分支已推送到 origin；推送状态由维护者在发布前再确认一次 |
| nikon-fw-key-tool | `nikon-fw-key-tool` | main 的固定提交 | MAIN 解密。密钥恢复需要 Z6/Z7II/Z50 三机型原厂包 |
| nikon-slot-manager | `refs/nikon-slot-manager` | main 的固定提交 | MIT。打包时把文件里的 `FENESTRA` 字样改写为 `FWEXT`（改写结果哈希记在 companion_tools.py），源文件不改 |
| lut-to-np3 | `refs/lut-to-np3` | main 的固定提交 | 离线 LUT 转 NP3。上游无许可授予 |

fenestra-z8 子模块已移除（r17、r31、r32 三个旧底座的来源），`.gitmodules`
不再有它的条目；`build/cards/fen-legacy-r17.raw` 的 r17 六文件取自它的
tag `v71.7-r17`，重建该卡时用 `--r17-legacy-dir` 指向这六个文件所在的
目录。

## 四、卡部署与读证据工具

- exfat-inject（源码与配套脚本：`tools-src/exfat-inject/`）：
  `tools/exfat-inject/exfat-inject <分区镜像> <源目录> [目录名]`，向 exFAT
  分区镜像根写入目录与文件，逐文件回读 SHA256 校验。已知缺陷：目录流项的
  DataLength 库写为实际用字节数，而 fsck/Windows/内核要求簇链全长——嵌入
  卡前须补齐到簇链全长并重算条目集校验和。嵌入与三路验证流程：写入 exFAT
  分区镜像 → 修正 DataLength → 嵌回 MBR 卡 → `fsck.exfat`、
  `inspect_virtual_exfat.py` 与逐文件哈希回读（完整流程的历史记录见 Git
  历史里已删除的 docs/analysis/smoke-r17.md 第四节）。
  重建二进制：Windows 侧 `dotnet publish -c Release -r linux-x64
  --self-contained`（包 LTRData.DiscUtils.ExFat 1.0.90，`NUGET_PACKAGES`
  指向临时目录）。
- preadlog.so（源码 `tools-src/preadlog.c`）：
  `PREAD_LOG=<日志> LD_PRELOAD=<绝对路径>/tools/preadlog.so <命令>`，记录
  进程及其子进程的全部 pread/pwrite（fd、字节数、偏移、返回值），用于与
  已知文件簇区间求交、证明读卡。无 strace 环境的替代。编译：
  `tools/llvm-19.1.7/bin/clang -shared -fPIC -O2 -o tools/preadlog.so tools-src/preadlog.c`。
- ExifTool：`perl tools/exiftool/exiftool <参数>`（或把 `tools/exiftool/`
  加入 PATH；NEF 审计脚本按命令名 `exiftool` 调用）。HE 解码器临时编译：
  `tools/llvm-19.1.7/bin/clang++ -O2 -std=c++17 -I z8-qemu/qemu/nikon-he-public -I z8-qemu/qemu -o <输出> z8-qemu/tools/decode_he.cpp z8-qemu/qemu/nikon-he-runtime.cpp z8-qemu/qemu/nikon-he-public/*.cpp`。

## 五、精简 FFmpeg 构建

- `tools/mingw-w64/` 存放 LLVM-MinGW 工具链（SHA-256 记录见
  `scripts/build_ffmpeg_slim.py` 的输入固定），已解包，`tools/env.sh` 会把
  它加入 PATH。
- `scripts/build_ffmpeg_slim.py` 在 WSL/Linux 下用该工具链从固定 SHA-256
  的 FFmpeg 源码交叉编译精简 Windows ffmpeg.exe，输出到
  `build/ffmpeg-slim/win64/ffmpeg.exe`，清单在
  `build/ffmpeg-slim/manifest.json`。源码包缓存 `build/ffmpeg-slim/cache/`；
  需要主机 `make`、`gcc` 和 WSL/Linux `python3`。脚本保留常见音视频容器
  解复用和音频解码，关闭视频解码、GPL 组件、网络与外部库，产物许可为
  LGPL-2.1-or-later。
- `scripts/build_gui_exe.ps1` 已嵌入该步骤：打包前通过 `wsl.exe` 自动调用
  `build_ffmpeg_slim.py`（缓存命中时校验 manifest 后复用，配置或源码变化
  时自动重建），并用 Nuitka `--include-data-files` 把精简 ffmpeg.exe 放到
  `z8aio_gui_data/ffmpeg.exe`，随后核对哈希和内嵌体积（上限 8 MB）。冻结
  程序只调用数据目录内的 `ffmpeg.exe`，源码环境使用系统 PATH 中的
  `ffmpeg`；不使用 imageio-ffmpeg。精简构建过程需保持固定 configure 参数。

## 六、ReVa 用法（AI 辅助 Ghidra）

- 命令行：`tools/bin/reva tools` 列出工具；`reva desc <tool>` 查看某个工具
  的 schema；`reva call <tool> '<json>'` 做单次调用。每次调用都要冷启动
  Ghidra（约 30 到 120 秒），多步操作用 seq 让各行在同一次会话（同一个
  mcp-reva 进程）内顺序执行：`printf '工具名\t{json参数}\n...' | tools/bin/reva seq`。
  某行出错不会中断后面的行，但最终返回码是 1。`#` 开头的行是注释。
- 典型流程：`import-file` → `analyze-program` → `get-functions` /
  `get-decompilation` / `find-cross-references` / `search-decompilation`。
  `analyze-program` 默认 10 秒内没跑完就返回 running 和 jobId，之后用
  `analysis-status` 轮询到终态。
- 排查：初始化约 60 秒超时表示服务器没就绪，看
  `tools/reva-work/last-stderr.<pid>.log` 定位，pid 是本次 `tools/bin/reva`
  进程的编号。

### 并行模式(默认)

- 不设 `REVA_PROJECTS_DIR` 环境变量时，每次调用在系统临时目录新建独立
  工程，会话结束自动删除，多个调用可直接并行。分析产物随会话结束一并
  删除；要跨会话复用，用下面的持久模式。

### 持久模式/可跨会话复用

- 设 `REVA_PROJECTS_DIR=<目录>`（例如 `tools/reva-projects/`）后，工程跨
  会话保留；工程名默认 `reva-work`，可用 `REVA_PROJECT_NAME` 指定。持久
  化和工程名这两项能力来自 `tools/src/reva` 的本地补丁，Java 侧有改动时
  需要重建 Ghidra 扩展，同步上游时留意。
- 保存规则：分析产物在分析作业真正结束时自动保存。手工修改（重命名、注
  释、标注、类型）和 `checkin-program`（必须填 programPath 和 message）
  必须在同一条 `reva seq` 里完成。每次调用结束时进程就退出了，没有
  checkin 的修改会丢失，而且不报错。
- 并发：同一个工程名同时只允许一个调用，后来的调用会因文件锁（flock）
  立刻失败，返回码 3。要并行且要持久，就各用独立工程名；独立工程名对应
  的是空白工程，要先 `import-file` 再 `analyze-program`。想复用已有成果，
  就等锁释放后重试。
- 排查：返回码 3 表示工程名被另一个调用占用，用 `pgrep -af mcp-reva` 查
  占用者，等它结束或者换独立工程名。初始化超时的常见原因是工程被孤儿
  mcp-reva 进程锁住。`.lock` 和 `.lock~` 不要手动删，陈旧锁 Ghidra 能自动
  识别。

逆向确定的地址与功能对应结论、验证证据不写进 Ghidra 工程，写进本仓库的
`docs/`。
