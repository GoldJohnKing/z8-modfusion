# z8-qemu 迁移设计：用 YCX81/z8-qemu 取代 GoldJohnKing/z8-qemu

> 本文件是 2026-12 冻结的设计记录。迁移完成并通过 release 档冒烟后删除本文。

## 1. 目标与边界

目标：本仓库只用 `refs/z8-qemu-ycx81`（YCX81/z8-qemu，固定 main 的提交）做仿真，删除 `z8-qemu`（GoldJohnKing/z8-qemu，分支 `feature/experimental-grown-main`）子模块。引导冒烟、带卡探针、固定按键巡检三项自动化在 YCX81 的 lab 上继续可用，发布门禁不变。

非目标：不改上游 z8-qemu-ycx81 的源码。不迁移 GoldJohnKing 版独有的实验选项（原生 MCU 镜像、影片回放、原生音频出口）。不改 compose 与固件层。

反目标（做成了也算失败）：门禁弱到放行一份引导不了的固件。测试在缺 QEMU 或缺模板卡的机器上报不出清晰错误。

## 2. 约束

- AGENTS.md 要求涉及界面交互的验证先经用户确认。代理只能自主做启停会话、脚本化采集、读日志。无头引导冒烟和探针不涉及界面交互。固定按键巡检换了模拟器，执行前要把按键映射和序列交给用户确认。
- 用户自备文件不入库：原厂包、模板卡、传感器 RAW。
- 不往 `.md` 写哈希、版本号。
- Python 依赖用 uv 管理，装在项目内。

## 3. 两种做法

A. 一次做完：删子模块、搬输入、重写三项自动化、改测试与文档。结束时 release 档可用。用户选了 A。

B. 分两步：先删子模块并搬输入，QEMU 测试标为待迁移。中间状态发布门禁缺一项。否决理由：发布门禁缺项。

## 4. 两套仿真工具的差异

| 项 | GoldJohnKing z8-qemu | YCX81 z8-qemu lab |
|---|---|---|
| 入口 | `tools/run_native.py`，命令行，限时运行，写 result.json | `lab/z8_lab.py`，常驻 web 服务，`/api/status`、`/api/key`、`/api/screenshot.png`、`/api/stop` |
| MCU | `--mcu EX.bi`，QEMU 内跑真实 EX 单片机固件 | Python 模拟的单片机对端 `service_z9_mcu.Peer`，按 `profiles/z8-c311-bindings.json` 的断点握手 |
| 进程内接口 | `full_guest.Guest`、`virtual_card.attach`、`rom_inputs.attach` | `Z8LabGuest`（qmp、qtest、gdb 三个 socket，`read_bytes`、`rsp`）、`boot_z8_any_firmware` |
| 卡 | `--card`，MBR 加 exFAT，NVMe | `--card` 加 `--reuse-card`，NVMe |
| 输出 | `result.json`（checks、native_samples、native_interactive_inputs、final.png） | `--output/session-001/stderr.log`，`/api/status` 快照 |
| 变长 MAIN | 分支只放宽 Python 侧尺寸检查，QEMU 本体未改 | `-kernel` 加载任意 MAIN，无尺寸检查 |
| 依赖 | 自带 venv | numpy、Pillow |

## 5. 设计

### 5.1 子模块与路径

- `git rm z8-qemu`。删 `.gitmodules` 条目与 `.git/modules/z8-qemu`。
- YCX81 版留在 `refs/z8-qemu-ycx81`。
- `src/z8aio/smoke.py` 的常量：`Z8Q = REPO_ROOT / "refs" / "z8-qemu-ycx81"`，`LAB = Z8Q / "lab" / "z8_lab.py"`，`QEMU_BIN = Z8Q / ".build" / "build" / "qemu-system-aarch64"`，`SENSOR_RAW = Z8Q / ".local" / "input.raw"`。删 `VENV_PY`、`RUN_NATIVE`、`EX_BI`。

### 5.2 用户自备文件的新位置

| 文件 | 原位置 | 新位置 | 原因 |
|---|---|---|---|
| `firmware/` 整个目录（原厂包、三个辅助包、`EX.bi`、实验镜像） | `z8-qemu/.local/firmware/` | `build/inputs/firmware/` | 构建输入。`build/inputs/` 已放下载的输入。`fixtures.FIRMWARE_DIR` 改指这里 |
| `blank-card.raw` | `z8-qemu/.local/` | `build/cards/` | 与其他模板卡同目录。`build_r31_card.DEFAULT_TEMPLATE` 改指这里 |
| `sensor-14bit.raw` | `z8-qemu/.local/` | `refs/z8-qemu-ycx81/.local/` | 可选的第二传感器源。冒烟默认用 lab 自带的 `input.raw` |
| 其余（venv、build、runs、sysroot、debs、downloads、实验卡） | `z8-qemu/.local/` | `build/retired-z8-qemu-local/` | 不删用户文件，由用户决定去留 |

移动用 `mv`，同一文件系统内瞬间完成。先搬文件，再删子模块。

### 5.3 引导冒烟 `boot_smoke(main, out_dir, seconds, card)`

子进程方式启动 lab：`sys.executable lab/z8_lab.py --main M --qemu Q --raw R --output out_dir --port P [--card C --reuse-card] --lang zh-CN`。端口 P 由冒烟先绑定空端口取得。每秒 `GET /api/status`，记录快照。`seconds` 秒后 `POST /api/stop`，再向进程发 SIGINT，等它退出。超时依次发 SIGTERM、SIGKILL。

门禁，任一不满足抛 RuntimeError：

- 曾到达 `booted` 且 `ready`。末次快照指发停止请求之前的最后一次采样，它的 `booted` 与 `ready` 为真。
- 末次快照 `raw_frames >= 8`、`lcd_frames >= 8`，且比 3 次采样前严格增加，证明画面没有冻结。
- 末次快照 `z8_unk == 0`、`z9_unk == 0`、`panics == 0`。
- 每次快照 `error` 为空，`phase` 不以「出错」开头。
- 任何快照的 `events` 里没有「Guest stopped outside MCU boundary」。末次 `phase` 不是「已停止」，也不含「停机」。相机在窗口内自己进入待机或停机算失败，与旧门禁一致。
- `session-001/stderr.log` 全文无 `Z8_UNKNOWN`、`PANIC`、`ABORT`。
- lab 进程自己的 stderr 无 `Traceback`。lab 的工作线程出错时只在进程 stderr 打印回溯并把 `error` 写进状态，不写进会话日志。
- 进程退出码 0。

写出 `out_dir/result.json`：`gates`、`status_samples`、`lab_stopped`、`exit_code`、`stderr_log`。`SmokeResult.result` 指向它。

### 5.4 固定按键巡检 `menu_walk_smoke(main, out_dir, card, buttons, seconds, expect_final_page)`

同 5.3 启动，必须带卡。等到 `ready` 后逐键 `POST /api/key`，请求体 `{"key": 名}`。每键后等 `/api/status` 的 `events` 出现该键的「按键」事件，且 `virtual_s` 前进不少于 1.0 秒。lab 对 menu 类按键先释放半按再等 1 秒虚拟时间。每键后记录 `diag.menu.page_id`。结束后 `GET /api/screenshot.png` 存为 `out_dir/final.png`，再停进程。

门禁：每键都被投递。`z8_unk == 0`、`panics == 0`。`stderr.log` 无异常。`final.png` 非空。给了 `expect_final_page` 时末次 `diag.menu.page_id` 等于它。

按键名用 lab 的 `BUTTON_OFFSETS`：menu、up、down、left、right、ok、i_btn、disp、playback 等。`MENU_WALK_BUTTONS` 改为这组名字。

Live Photo 页与 FilmSim 页的 page_id 仓库里没有记录，lab 的 `PAGE_NAMES` 也只到 0x5D6。先做一次探路会话：按同一序列按键，只记录每键之后的 `diag.menu.page_id`，不看截图。按 AGENTS.md，这次会话按键前要用户批准。拿到 page_id 后写进 `expect_final_page`，再跑 release 档巡检测试。

### 5.5 带卡探针 `execution_probe(...)`

进程内运行。`sys.path` 加入 `lab/`，`import z8_lab`。`g = z8_lab.Z8LabGuest(firmware=main, binary=QEMU_BIN, raw=SENSOR_RAW, out=out_dir, card=card)`，不开 bayer、usbip、audio、toplcd。`with g:` 内 `bindings = z8_lab.boot_z8_any_firmware(g, progress)`。

先设 `service_z9_mcu.save = z8_lab._fast_pgi_save`。运行循环照 lab 的 `_run_worker` 取最小集：`LabMcuPeer(service_z9_mcu.Peer)`（`bindings=bindings, limit_frames=1024, config_reply=True, all_mode_replies=True`，`queue_reply` 先过 `ccomp_command_peer.queue_reply`），`FastSpiWritePeer(g, channel=8, wire_bits=8)` 与 `FastSpiWritePeer(g, channel=9, wire_bits=(9, 16))` 两个必需，`make_boundary_peer(g)` 做时钟可选。

循环体：`cont`。等 `query-status` 报不在运行。`peer.handle()`。仍停着就读 4 个核的 PC（`g.qmp.hmp("info registers", cpu)`）。PC 命中断点表就计数并摘断点，否则抛「意外停止」。按 `seconds` 限时。断点用 `g.rsp("Z1,va,4")`，在停机态安装。`read_nf_ctrl` 用 `g.read_bytes`（qtest），不变。

入参与返回字典不变：`hits`、`names_hit`、`names_unhit`、`probe_sites`，以及带卡时的 nf_ctrl 校验。

### 5.6 exfat 核对

`tools-src/exfat-inject/build_r31_card.py` 的 `verify_card_catalog` 改用 `refs/z8-qemu-ycx81/lab/exfat_card.py`。它只用标准库，认得 MBR 卡。`catalog(card)` 给目录与大小，`extract_file(card, rel)` 给文件字节。`DEFAULT_TEMPLATE` 改为 `build/cards/blank-card.raw`。

### 5.7 依赖

`uv add --dev pillow`。`lab/z8_lab.py` 导入 PIL。进程内探针与 lab 子进程都用仓库的 `.venv`，不再有独立 venv。

### 5.8 文档

- DEVELOPMENT.md：工具表的 QEMU 行改为 YCX81，删「待迁移」行。原厂输入的位置。QEMU 冒烟前置。会话启动命令模板改为 lab 命令。子模块数量与表。删 HE 解码器编译命令，它的源码在 YCX81 版不存在，仓库没有代码用它。
- AGENTS.md：`run_native.py --port` 改为 `lab/z8_lab.py --port`。`/capture`、`/button` 改为 `/api/screenshot.png`、`/api/key`。
- docs/manual-verification.md：两处路径。`inspect_virtual_exfat.py` 改为 `exfat_card.py`。
- docs/release-assets.md：许可行的仓库名。第 4 条改为 YCX81 版固定上游提交，不需要确认推送。04.xx 实验镜像的新路径。前置清单的仓库名。
- README.md：许可段的仓库名。

### 5.9 测试

- `tests/test_smoke.py`：冒烟相关测试改为对 lab 的替身（假 `subprocess.Popen`、假 `/api/status` 序列、假 `z8_lab` 模块）。入口校验、未知 PC 停止、stderr 检查、nf_ctrl 期望的测试意图不变。release 档测试改断言字段：`lab_stopped`、`key_events`、`final_page_id`。
- `tests/test_smoke_z8ext_base.py`：`test_base_boot_smoke_without_card` 的 `checks` 与 `MIN_CHECKS` 断言改为 `lab_stopped`，其余 release 档测试不变。
- `tests/test_release_tool.py`、`tests/test_gui_controller.py`、`tests/test_compose.py`：原厂包路径改用 `fixtures.FIRMWARE_DIR`。
- 新增 `test_require_lab_tools_reports_missing_files`：缺 QEMU 二进制、缺 lab 脚本、缺 RAW 时的报错信息。

### 5.10 验证

1. 每步改动后跑 `uv run pytest`。
2. 探路：对合成 MAIN 跑一次无头 `boot_smoke`（无卡），确认 `booted`、`ready`、帧计数、零异常。再跑一次进程内探针，命中 `chain-head`。探路不过就停下报告，不继续重写。
3. 收尾跑 `uv run pytest -o addopts= -m "not release"`。
4. release 档：先跑 `scripts/build_release_patch.py`，再跑 `uv run pytest -o addopts= -m release`。巡检测试在用户确认按键映射后跑。

## 6. 探路结果

以下是探路会话的实测事实，实现以它为准。

- lab 无卡引导合成 MAIN：`booted` 约 6.5 秒，`ready` 约 21.5 秒。120 秒末 `raw_frames` 1276、`lcd_frames` 1496，`z8_unk`、`z9_unk`、`panics` 都是 0。`stderr.log` 无 `Z8_UNKNOWN`、`PANIC`、`ABORT`。`POST /api/stop` 之后再发 SIGINT，1 秒内退出码 0，不需要 SIGTERM。
- `/api/status` 的 `raw_frames`、`lcd_frames`、`lcd_video_frames`、`stream_fps`、`zero_stop`、`mic`、`peer` 要到 `booted` 变真后的第一次诊断刷新才出现，读取用 `.get()`。启动后 0.5 秒内的 HTTP 请求会连接重置，轮询捕获后继续。`POST /api/stop` 之后服务仍返回 200，`booted` 仍为真、`ready` 变假、`phase` 为「已停止」，所以「末次快照」必须在发停止请求之前取。
- 进程内探针：`boot_z8_any_firmware` 约 5.4 秒。必需的对端是 `LabMcuPeer` 加 `FastSpiWritePeer(8)` 与 `FastSpiWritePeer(9)`。缺 SPI 对端时客体静默停滞，只能靠时限发现。必须先设 `service_z9_mcu.save = z8_lab._fast_pgi_save`，否则每读一个字落盘一个文件。`0x4032E130` 与 `0x401EE070` 各命中一次，约 14 秒。clock 对端、RTC 注入、ccomp 应答在命中之前用不上，更长的带卡运行是否需要 clock 对端未测。
- 静置时 `diag.menu.page_id` 是 1495（取景 / Standby）。按键路径未验证，虚拟时间约以 0.51 倍墙钟前进。

## 7. 留给实现者

- 子进程停止顺序的超时值。
- 探针循环里 `FastSpiWritePeer.clock_if_ready` 的 `stop` 与 `cont` 之间可能越过刚命中的断点，探路没有复现。实现按「命中一次就够」处理，并在报告里记录是否漏命中。