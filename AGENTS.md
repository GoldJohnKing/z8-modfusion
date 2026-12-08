## 环境

- WSL2 Ubuntu 26.04，JDK 25。
- 本地工具统一放在 `tools/`（已 gitignore）。启用方法：`source tools/env.sh`（设置 PATH、JAVA_HOME、GRADLE_USER_HOME、LD_LIBRARY_PATH）。
- `tools/llvm-libs/` 存放 LLVM 官方预编译包需要的旧版库（libxml2、libpython3.10、ncurses），clang 和 lldb 共用。

| 工具 | 路径 | 用途 |
|---|---|---|
| LLVM 19.1.7 | `tools/llvm-19.1.7/bin` | clang/ld.lld/llvm-objcopy/llvm-nm。AArch64 裸机构建只用这条编译链 |
| LLVM 19.1.5 | `tools/LLVM-19.1.5-Linux-X64/bin` | refs/Fenestra-Z8-C311-source 的 wlm 与底座构建（该仓库定锚工具链）。ld.lld 需 `tools/llvm-libs/usr/lib/x86_64-linux-gnu` 的 libxml2（LD_LIBRARY_PATH） |
| Ghidra 12.2 | `tools/ghidra_12.2_PUBLIC` | 逆向。headless 运行用 `support/analyzeHeadless` |
| ReVa | `tools/bin/reva` | AI 辅助 Ghidra 逆向 CLI，用法见下节。venv 在 `tools/reva-venv`，扩展在 `ghidra_12.2_PUBLIC/Ghidra/Extensions/reva`，源码在 `tools/src/reva` |
| gdb-multiarch 17.1 | `tools/bin/gdb-multiarch` | 包装脚本，自带解包好的依赖。用于 QEMU 联调 |
| LLDB 19.1.7 | `tools/bin/lldb-z8` | QEMU gdb-remote 客户端，A53 侧静态取证。依赖已解包在 `tools/llvm-libs/`（jammy 的 libpython3.10、ncurses6 等）。当前只部分可用，见下方说明 |
| QEMU 11.1.1 | `z8-qemu/`（git 子模块） | Z8 全系统仿真。可执行文件在 `z8-qemu/.local/build/qemu-system-aarch64` |
| YCX81/z8-qemu | `refs/z8-qemu-ycx81`（git 子模块） | refs/fenestra-z8 的 from-stock-v71r7 构建器伴生仓（`--qemu-root` 指向它），提供 experiments/20261111 与 20261114 辅助脚本 |

LLDB 当前状态是 PARTIAL，只有原始 gdb-remote 包层可用。用法：attach 后先发 `process plugin packet send vAttach;3` 取得 A53 进程的访问权，再发 `Hgp3.1`。之后用 `g` 或 `m<addr>,<len>` 读寄存器和内存。不要执行 `quit`，它会向 QEMU 发送 gdb-remote 指令 k（kill），杀死仿真。要退出就直接结束 lldb 进程。也不要通过 M4 线程读 A53 地址，那会把仿真停住。

## ReVa 用法（AI 辅助 Ghidra）

- 命令行：`tools/bin/reva tools` 列出工具；`reva desc <tool>` 查看某个工具的 schema；`reva call <tool> '<json>'` 做单次调用。每次调用都要冷启动 Ghidra（约 30 到 120 秒），多步操作用 seq 让各行在同一次会话（同一个 mcp-reva 进程）内顺序执行：`printf '工具名\t{json参数}\n...' | tools/bin/reva seq`。某行出错不会中断后面的行，但最终返回码是 1。`#` 开头的行是注释。
- 典型流程：`import-file` → `analyze-program` → `get-functions` / `get-decompilation` / `find-cross-references` / `search-decompilation`。`analyze-program` 默认 10 秒内没跑完就返回 running 和 jobId，之后用 `analysis-status` 轮询到终态。
- 排查：初始化约 60 秒超时表示服务器没就绪，看 `tools/reva-work/last-stderr.<pid>.log` 定位，pid 是本次 `tools/bin/reva` 进程的编号。
- 逆向确定的地址与功能对应结论、验证证据不写进 Ghidra 工程，写进本仓库的 `docs/`。

### 并行模式(默认)

- 不设`REVA_PROJECTS_DIR`环境变量时，每次调用在系统临时目录新建独立工程，会话结束自动删除，多个调用可直接并行。
- 分析产物随会话结束一并删除；要跨会话复用，用下面的持久模式。

### 持久模式/可跨会话复用

- 设 `REVA_PROJECTS_DIR=<目录>`（例如 `tools/reva-projects/`）后，工程跨会话保留；工程名默认 `reva-work`，可用 `REVA_PROJECT_NAME` 指定。持久化和工程名这两项能力来自 `tools/src/reva` 的本地补丁，Java 侧有改动时需要重建 Ghidra 扩展，同步上游时留意。
- 保存规则：分析产物在分析作业真正结束时自动保存。手工修改（重命名、注释、标注、类型）和 `checkin-program`（必须填 programPath 和 message）必须在同一条 `reva seq` 里完成。每次调用结束时进程就退出了，没有 checkin 的修改会丢失，而且不报错。
- 并发：同一个工程名同时只允许一个调用，后来的调用会因文件锁（flock）立刻失败，返回码 3。要并行且要持久，就各用独立工程名，例如 `REVA_PROJECTS_DIR=<目录> REVA_PROJECT_NAME=z8-b tools/bin/reva seq < cmds.tsv`；独立工程名对应的是空白工程，要先 `import-file` 再 `analyze-program`。想复用已有成果，就等锁释放后重试。
- 排查：返回码 3 表示工程名被另一个调用占用，用 `pgrep -af mcp-reva` 查占用者，等它结束或者换独立工程名。初始化超时的常见原因是工程被孤儿 mcp-reva 进程锁住。`.lock` 和 `.lock~` 不要手动删，陈旧锁 Ghidra 能自动识别。

## z8-qemu 交互式验证

- 代理逐帧识别图像、猜菜单结构、试按键序列极其费时间费 Token，而用户直接操作只要一小会儿。用户随时可以通过 web 控制端口（如 `z8-qemu/tools/run_native.py --port`）代为操作。
- 因此，凡是要在 z8-qemu 界面上做交互操作的验证（菜单导航、按按钮或触发快门、确认页面元素等），代理必须先把验证方案和交互步骤告诉用户。得到用户明确确认后才能执行。代理不得自己看截图去理解 UI，也不得自己推测菜单操作流程往下推进。
- 代理可以自主完成的只有不涉及 UI 交互的部分：启动和结束会话、脚本化采集（/capture，以及用户确认过的固定 /button 单键序列）、读取和分析日志、状态与产物。
- 确实需要代理逐帧识别图像时（比如首次探索新菜单），必须先报告预期收益和成本，用户确认后再执行。

## z8-qemu 冒烟验证

- 生成了要请用户刷入真机的固件后，必须先跑通 z8-qemu 的冒烟测试，不能只跑引导测试。
- 要求用户把固件刷入真机之前，必须先问用户要不要在 z8-qemu 里人工核验这份待刷固件。用户同意的话，以拍摄就绪模式启动。
