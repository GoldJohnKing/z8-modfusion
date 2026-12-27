# z8-qemu-ycx81 迁移实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 `refs/z8-qemu-ycx81` 的 lab 取代 `z8-qemu` 子模块，引导冒烟、带卡探针、固定按键巡检三项自动化在 lab 上可用，发布门禁不变。

**Architecture:** `boot_smoke` 与 `menu_walk_smoke` 以子进程启动 `lab/z8_lab.py`，经 `/api/status`、`/api/key`、`/api/screenshot.png`、`/api/stop` 驱动，门禁判据与 `result.json` 由 `z8aio.smoke` 自己写。`execution_probe` 在进程内用 `z8_lab.Z8LabGuest` 与 `boot_z8_any_firmware`，断点与运行循环按 lab 的 `_run_worker` 取最小对端集。原厂包与模板卡搬到 `build/` 下，与仿真器仓库脱钩。

**Tech Stack:** Python 3.12、uv、pytest；YCX81/z8-qemu lab（QEMU 11.1.1，Pillow、numpy）。

**Spec:** `docs/superpowers/specs/2026-12-27-z8-qemu-ycx81-migration-design.md`

## Global Constraints

- 不改 `refs/z8-qemu-ycx81` 的源码。
- 用户自备文件不入库：原厂包、模板卡、传感器 RAW。移动用 `mv`，先搬文件再删子模块。
- 不往 `.md` 写哈希、版本号。Commit message 用英文。
- 每步改动后跑 `uv run pytest`（快速档）。收尾跑 `uv run pytest -o addopts= -m "not release"`。
- 固定按键巡检的 release 档测试在用户确认按键映射与序列后才跑（AGENTS.md）。无头冒烟与探针可自主跑。
- 已知基线失败：`tests/test_gui_data.py::test_build_gui_exe_ps1_includes_model_bins_and_verifies_packed_data` 在 HEAD 上就失败，与本次无关，不处理。

## Review Focus

1. lab 进程在引导阶段卡住不退出：`boot_smoke` 必须在 `seconds` 加固定宽限后杀掉进程并抛 RuntimeError，不能挂死。测试：`test_boot_smoke_kills_a_stuck_lab_process`（Task 5）。
2. `/api/status` 在会话停止后仍返回 200 但 `booted` 为假：门禁必须按「曾到达 ready」与「末次快照」分别判定，不能只看末次。测试：`test_boot_smoke_gates_use_reached_ready_and_last_sample`（Task 5）。
3. 探针运行中 lab 对端报「意外停止」而 PC 不在断点表：必须原样抛出带 4 个核 PC 的 RuntimeError，不能当成命中。测试：`test_execution_probe_stops_on_unknown_pc_checks_stderr_and_nf_ctrl`（Task 6）。
4. 请求 `/api/key` 的键名不在 lab 的 `BUTTON_OFFSETS` 里（返回 400）：`menu_walk_smoke` 必须抛 RuntimeError 并停止进程。测试：`test_menu_walk_smoke_rejects_unknown_key_response`（Task 7）。
5. `refs/z8-qemu-ycx81` 未检出（fresh clone 未 `--recursive`）：所有依赖它的入口都报「missing ... 路径」的 RuntimeError 或 ImportError 带 `git submodule update --init` 提示，不是 FileNotFoundError 的堆栈。测试：`test_require_lab_tools_reports_missing_files`（Task 5）、`test_build_r31_card_reports_missing_exfat_card_module`（Task 2）。

---

### Task 1: 原厂包搬到 `build/inputs/firmware/`

**Files:**
- Modify: `src/z8aio/fixtures.py`
- Modify: `tests/test_release_tool.py`、`tests/test_gui_controller.py`、`tests/test_compose.py`
- Modify: `DEVELOPMENT.md`、`docs/release-assets.md`

**Interfaces:**
- Produces: `fixtures.FIRMWARE_DIR: Path = REPO_ROOT / "build" / "inputs" / "firmware"`；`fixtures.STOCK_PACKAGE`、`KEY_AUX_IMAGES` 的解析位置随之改变，名字不变。

- [ ] **Step 1: 搬文件**

```bash
mv z8-qemu/.local/firmware build/inputs/firmware
```
检查：`ls build/inputs/firmware/Z_8_0311.bin build/inputs/firmware/EX.bi` 两个都在，`z8-qemu/.local/firmware` 不存在。

- [ ] **Step 2: 写失败的测试**

在 `tests/test_fixtures.py` 末尾加：

```python
def test_firmware_dir_is_under_build_inputs():
    from z8aio import fixtures
    assert fixtures.FIRMWARE_DIR == fixtures.REPO_ROOT / "build" / "inputs" / "firmware"
    assert fixtures.STOCK_PACKAGE.name == "Z_8_0311.bin"
```

- [ ] **Step 3: 跑测试确认失败**

Run: `uv run pytest tests/test_fixtures.py::test_firmware_dir_is_under_build_inputs -q`
Expected: FAIL，断言的路径不相等。

- [ ] **Step 4: 改 `fixtures.py` 第 3 行与第 17 行**

`FIRMWARE_DIR = REPO_ROOT / "build" / "inputs" / "firmware"`，模块 docstring 里的位置改为 `build/inputs/firmware/`。三个测试文件里的 `STOCK_PATH` 与 `fw_dir` 改为 `fixtures.FIRMWARE_DIR / "Z_8_0311.bin"` 与 `fixtures.FIRMWARE_DIR`（`test_compose.py` 第 379 行）。`DEVELOPMENT.md` 第 40 行、`docs/release-assets.md` 第 122 行与第 129 行里的路径改为 `build/inputs/firmware/`。

- [ ] **Step 5: 跑测试**

Run: `uv run pytest -q`
Expected: 只有 Global Constraints 列的已知失败。

- [ ] **Step 6: Commit**

```bash
git add -u && git commit -m "build: move the stock firmware fixtures out of the z8-qemu submodule"
```

### Task 2: exfat 核对改用 lab 的 `exfat_card.py`

**Files:**
- Modify: `tools-src/exfat-inject/build_r31_card.py`
- Test: `tests/test_smoke.py`（`test_build_r31_card_*` 系列）

**Interfaces:**
- Produces: `build_r31_card.Z8Q_LAB = REPO_ROOT / "refs" / "z8-qemu-ycx81" / "lab"`，`DEFAULT_TEMPLATE = REPO_ROOT / "build" / "cards" / "blank-card.raw"`，`verify_card_catalog(card_path, expected_dirs, expected_files) -> list[dict]` 签名不变。

- [ ] **Step 1: 搬模板卡**

```bash
mv z8-qemu/.local/blank-card.raw build/cards/blank-card.raw
```

- [ ] **Step 2: 写失败的测试**

```python
def test_build_r31_card_reports_missing_exfat_card_module(tmp_path, monkeypatch):
    mod = _load_build_r31_card()
    monkeypatch.setattr(mod, "Z8Q_LAB", tmp_path / "no-lab")
    with pytest.raises(RuntimeError, match="exfat_card.py.*git submodule update --init"):
        mod.verify_card_catalog(tmp_path / "x.raw", set(), {})
```

- [ ] **Step 3: 跑测试确认失败**

Run: `uv run pytest tests/test_smoke.py::test_build_r31_card_reports_missing_exfat_card_module -q`
Expected: FAIL，`AttributeError: Z8Q_LAB`。

- [ ] **Step 4: 改 `build_r31_card.py`**

删 `Z8Q_TOOLS`，加 `Z8Q_LAB`。`verify_card_catalog` 开头检查 `Z8Q_LAB / "exfat_card.py"` 是文件，不是就抛 RuntimeError，消息含 `git submodule update --init`。用 `importlib.util.spec_from_file_location` 从该路径加载 `exfat_card`，`catalog(card_path)` 的行用 `path`、`directory`、`size`、`cluster`、`no_fat_chain`；零字节文件要求 `cluster == 0 and not no_fat_chain`；文件内容用 `extract_file(card_path, row["path"])` 取整文件后算哈希。`DEFAULT_TEMPLATE` 改为 `build/cards/blank-card.raw`。第 17 行 docstring 改为「调用 refs/z8-qemu-ycx81/lab/exfat_card.py 核对」。

- [ ] **Step 5: 跑测试**

Run: `uv run pytest tests/test_smoke.py -q -k "build_r31_card"`
Expected: 全部 PASS。

- [ ] **Step 6: Commit**

```bash
git add -u && git commit -m "tools: verify virtual cards with the z8-qemu-ycx81 exfat reader"
```

### Task 3: 加 Pillow

- [ ] **Step 1:** `uv add --dev pillow`
- [ ] **Step 2:** Run: `uv run python -c "import PIL, numpy; print(PIL.__version__)"`，Expected: 打印版本号。
- [ ] **Step 3: Commit** `git add -u && git commit -m "build: add pillow for the z8-qemu-ycx81 lab"`

### Task 4: 探路（不提交）

**Goal:** 在重写之前证明 lab 能引导合成 MAIN，进程内探针能命中链首。任一条不满足就停下向用户报告，不继续 Task 5。

- [ ] **Step 1:** 确认 `build/aio-z8ext/main.main` 存在；不存在就 `uv run python -c "from pathlib import Path; from z8aio.compose import compose; compose(out_dir=Path('/tmp/opencode/spike-compose'))"` 并用它。
- [ ] **Step 2:** 写 `/tmp/opencode/lab-spike.py`：绑定空端口，`subprocess.Popen([sys.executable, "refs/z8-qemu-ycx81/lab/z8_lab.py", "--main", MAIN, "--qemu", QEMU, "--raw", RAW, "--output", "/tmp/opencode/lab-spike-out", "--card-mode", "none", "--port", str(port)], start_new_session=True)`，每秒 `GET /api/status` 记录 `booted ready raw_frames lcd_frames z8_unk panics phase virtual_s`，120 秒后 `POST /api/stop`、发 SIGINT、等 60 秒。
- [ ] **Step 3:** Run: `uv run python /tmp/opencode/lab-spike.py`。Expected: 某次快照 `booted` 与 `ready` 为真，`raw_frames >= 8`、`lcd_frames >= 8`，`z8_unk == 0`、`panics == 0`；`/tmp/opencode/lab-spike-out/session-001/stderr.log` 无 `Z8_UNKNOWN`、`PANIC`；进程退出码 0。把实际字段名与退出行为记到设计文档第 6 节。
- [ ] **Step 4:** 写 `/tmp/opencode/probe-spike.py`：`sys.path.insert(0, "refs/z8-qemu-ycx81/lab")`，`import z8_lab`，`g = z8_lab.Z8LabGuest(firmware=MAIN, binary=QEMU, raw=RAW, out=Path("/tmp/opencode/probe-spike-out"), card=None, scanout_live=None)`，`with g:` 内 `bindings = z8_lab.boot_z8_any_firmware(g, print)`，`g.rsp("Z1,4032e130,4")`、`g.rsp("Z1,401ee070,4")`，按 lab `_run_worker` 构造 `LabMcuPeer`、`make_boundary_peer(g)`、两个 `FastSpiWritePeer`，循环 `cont` → 等停 → `peer.handle()` → 读 PC，命中就摘断点，120 秒内两处都命中即通过。把需要的对端集合记到设计文档第 6 节。

### Task 5: `boot_smoke` 改到 lab

**Files:**
- Modify: `src/z8aio/smoke.py`
- Test: `tests/test_smoke.py`

**Interfaces:**
- Produces: 常量 `Z8Q = REPO_ROOT / "refs" / "z8-qemu-ycx81"`、`LAB = Z8Q / "lab" / "z8_lab.py"`、`QEMU_BIN = Z8Q / ".build" / "build" / "qemu-system-aarch64"`、`SENSOR_RAW = Z8Q / ".local" / "input.raw"`；删 `VENV_PY`、`RUN_NATIVE`、`EX_BI`、`MIN_CHECKS`。
  `_require_lab_tools() -> None`、`_free_port() -> int`、`_lab_command(main: Path, out_dir: Path, port: int, card: Path | None) -> list[str]`、`_http_json(opener, url, *, method="GET", body: dict | None = None, timeout=10.0) -> tuple[int, dict | str]`、`_stop_lab(proc: subprocess.Popen, opener, base_url: str | None) -> None`、`_validate_lab_run(out_dir: Path, samples: list[dict], exit_code: int | None, *, process_stderr: str) -> dict`（返回 12 项 `gates`：reached_ready、still_ready、raw_frames、lcd_frames、frames_advancing、no_unknown、no_panic、no_lab_error、no_unexpected_stop、stderr_clean、process_stderr_clean、exit_clean）、`_launch_lab(main, out_dir, card, seconds) -> tuple[subprocess.Popen, str, list[dict]]`（启动、轮询到 `seconds`、停止，返回进程、base_url、快照）。
  `boot_smoke(main: Path, out_dir: Path, seconds: int = 120, card: Path | None = None) -> SmokeResult` 签名不变。
  `result.json` 键：`gates`、`status_samples`、`lab_stopped`、`exit_code`、`stderr_log`。

- [ ] **Step 1: 写失败的测试**（替换 `test_validate_card_runs_before_tool_checks`、`test_smoke_rejects_missing_main_or_comma_or_bad_seconds_before_rmtree` 里的 `VENV_PY` 为 `LAB`；新增下面三个）

```python
def test_require_lab_tools_reports_missing_files(tmp_path, monkeypatch):
    import z8aio.smoke as smoke_mod
    for attr, what in (("LAB", "z8_lab.py"), ("QEMU_BIN", "qemu-system-aarch64"), ("SENSOR_RAW", "sensor RAW")):
        monkeypatch.setattr(smoke_mod, attr, tmp_path / "missing")
        with pytest.raises(RuntimeError, match=rf"missing {what}"):
            smoke_mod._require_lab_tools()

def test_boot_smoke_gates_use_reached_ready_and_last_sample(tmp_path):
    from z8aio.smoke import _validate_lab_run
    out = tmp_path / "out"; (out / "session-001").mkdir(parents=True)
    (out / "session-001" / "stderr.log").write_text("plain log\n")
    healthy = {"booted": True, "ready": True, "raw_frames": 9, "lcd_frames": 12, "z8_unk": 0, "z9_unk": 0,
               "panics": 0, "error": None, "phase": "运行中 · 取景", "events": []}
    samples = [
        {**healthy, "booted": False, "ready": False, "raw_frames": 0, "lcd_frames": 0},
        {**healthy, "raw_frames": 20, "lcd_frames": 30},
        {**healthy, "raw_frames": 30, "lcd_frames": 40},
        {**healthy, "raw_frames": 40, "lcd_frames": 50},
    ]
    all_true = {k: True for k in ("reached_ready", "still_ready", "raw_frames", "lcd_frames", "frames_advancing",
                                  "no_unknown", "no_panic", "no_lab_error", "no_unexpected_stop",
                                  "stderr_clean", "process_stderr_clean", "exit_clean")}
    assert _validate_lab_run(out, samples, 0, process_stderr="") == all_true
    with pytest.raises(RuntimeError, match="never reached"):
        _validate_lab_run(out, samples[:1], 0, process_stderr="")
    frozen = samples[:3] + [{**healthy, "raw_frames": 30, "lcd_frames": 40}]
    with pytest.raises(RuntimeError, match="frames_advancing"):
        _validate_lab_run(out, frozen, 0, process_stderr="")
    with pytest.raises(RuntimeError, match="no_unknown"):
        _validate_lab_run(out, samples[:3] + [{**healthy, "z9_unk": 1}], 0, process_stderr="")
    with pytest.raises(RuntimeError, match="no_lab_error"):
        _validate_lab_run(out, samples[:2] + [{**healthy, "error": "AssertionError('x')", "phase": "出错: AssertionError"}] + samples[3:], 0, process_stderr="")
    stopped = samples[:3] + [{**healthy, "ready": False, "phase": "虚拟机已暂停/停机", "events": [{"kind": "warn", "msg": "Guest stopped outside MCU boundary"}]}]
    with pytest.raises(RuntimeError, match="no_unexpected_stop"):
        _validate_lab_run(out, stopped, 0, process_stderr="")
    with pytest.raises(RuntimeError, match="process_stderr_clean"):
        _validate_lab_run(out, samples, 0, process_stderr="Traceback (most recent call last):")

def test_boot_smoke_kills_a_stuck_lab_process(tmp_path, monkeypatch):
    """lab 在 seconds 内不退出：_stop_lab 依次 SIGTERM、SIGKILL，boot_smoke 抛 RuntimeError。"""
```
用假的 `subprocess.Popen`（`poll()` 先返回 None，收到 `kill` 后返回 -9）、假的 `_http_json`（永远返回 503）和 `monkeypatch.setattr(smoke_mod.time, "sleep", lambda s: None)`，断言 `boot_smoke(...)` 抛 `RuntimeError`，且假进程收到 `terminate` 与 `kill`。

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_smoke.py -q -k "require_lab_tools or gates_use or kills_a_stuck"`
Expected: FAIL，`AttributeError`。

- [ ] **Step 3: 实现**

`_lab_command` 返回 `[sys.executable, str(LAB), "--main", main, "--qemu", QEMU_BIN, "--raw", SENSOR_RAW, "--output", out_dir, "--card-mode", "none" 或 "--card", card, "--reuse-card", "--lang", "zh-CN", "--port", port]`。`_launch_lab`：`Popen(..., start_new_session=True, stdout/stderr 到临时文件)`；base_url 为 `http://127.0.0.1:{port}`；每秒 `GET /api/status` 直到 `seconds` 用完或进程退出；然后 `POST /api/stop`，`proc.send_signal(SIGINT)`，`wait(60)`，超时走 `_stop_lab`（SIGTERM 等 15 秒，SIGKILL 等 5 秒）。`_validate_lab_run` 按设计 5.3 的 12 项门禁判定：`frames_advancing` 比较末次与 3 次采样前的帧计数；`no_lab_error` 要求每次快照 `error` 为空且 `phase` 不以「出错」开头；`no_unexpected_stop` 查 `events` 的 `msg` 与末次 `phase`；`process_stderr_clean` 查 lab 进程 stderr 有无 `Traceback`。`stderr_log` 为 `out_dir/session-001/stderr.log`，大小写不敏感地查 `Z8_UNKNOWN`、`PANIC`、`ABORT`。

- [ ] **Step 4: 跑测试**

Run: `uv run pytest tests/test_smoke.py -q -k "not build_r31_card and not menu_walk and not execution_probe"`
Expected: PASS。

- [ ] **Step 5: Commit** `git add -u && git commit -m "smoke: run the boot smoke on the z8-qemu-ycx81 lab"`

### Task 6: `execution_probe` 改到 `Z8LabGuest`

**Files:**
- Modify: `src/z8aio/smoke.py`（`execution_probe` 函数体与模块 docstring）
- Test: `tests/test_smoke.py`（`test_execution_probe_entry_guards_and_no_venv_dependency`、`test_execution_probe_stops_on_unknown_pc_checks_stderr_and_nf_ctrl`）

**Interfaces:**
- Produces: `execution_probe(main, out_dir, seconds=150, card=None, expect_active=None, expect_bypass_reason=None, expect_boot_cfg_mask=None, probe_sites=None, gates=None, expect_enabled_mask=NF_MOD_ALL) -> dict` 签名与返回键不变。`_import_lab() -> module`（把 `LAB.parent` 加进 `sys.path` 并 `import z8_lab`，`ImportError` 与缺文件时抛 RuntimeError 带 `git submodule update --init` 提示）。`_probe_run_loop(g, peer, sites, gate_vas, seconds) -> tuple[dict[int, int], set[int]]`（返回 `hits` 与未命中的位址）。

- [ ] **Step 1: 改写两个测试的替身**

假模块改为一个 `z8_lab`（`types.ModuleType`），提供 `Z8LabGuest`、`boot_z8_any_firmware`、`FastSpiWritePeer`、`BUTTON_OFFSETS`；再提供 `service_z9_mcu`（`Peer`）、`ccomp_command_peer`（`queue_reply`）、`z8_properties`（`make_boundary_peer`）三个假模块。`_FakeGuest` 保留 `rsp`、`read_bytes`、`qmp.command`、`qmp.hmp`。`monkeypatch.setattr(smoke_mod, "_import_lab", lambda: fake_z8_lab)`，避免 `sys.path`。断言不变：未知 PC 抛 RuntimeError 含 `unexpected VM stop`；`names_hit` 与 `nf_ctrl` 期望不变；stderr 含 `panic` 抛 RuntimeError。`test_execution_probe_entry_guards_and_no_venv_dependency` 里的 `VENV_PY` 改为 `LAB`。

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_smoke.py -q -k "execution_probe and not release"`
Expected: FAIL。

- [ ] **Step 3: 实现**

`g = lab.Z8LabGuest(firmware=main, binary=QEMU_BIN, raw=SENSOR_RAW, out=out_dir, card=card_path, scanout_live=None)`；`with g:` 内 `bindings = lab.boot_z8_any_firmware(g, lambda m: None)`；停机态装断点；构造对端：`LabMcuPeer(service_z9_mcu.Peer)` 子类（`queue_reply` 先调 `ccomp_command_peer.queue_reply(self, wire)`，返回真则 return），`Peer(g, bindings=bindings, limit_frames=1024, config_reply=True, all_mode_replies=True)`，`clock = z8_properties.make_boundary_peer(g)`，`spi8 = lab.FastSpiWritePeer(g, channel=8, wire_bits=8)`，`spi9 = lab.FastSpiWritePeer(g, channel=9, wire_bits=(9, 16))`。循环体按设计 5.5，每轮 `clock.tick()` 与两个 spi 的 `clock_if_ready`。stderr 检查读 `out_dir/stderr.log`。

- [ ] **Step 4: 跑测试**

Run: `uv run pytest tests/test_smoke.py tests/test_smoke_z8ext_base.py -q -k "not release and not build_r31_card"`
Expected: PASS。

- [ ] **Step 5: Commit** `git add -u && git commit -m "smoke: run the execution probe on Z8LabGuest"`

### Task 7: `menu_walk_smoke` 改到 lab 的 HTTP 接口

**Files:**
- Modify: `src/z8aio/smoke.py`
- Test: `tests/test_smoke.py`

**Interfaces:**
- Produces: `MENU_WALK_BUTTONS: frozenset[str] = frozenset({"menu", "up", "down", "left", "right", "ok", "i_btn", "disp", "playback"})`；`menu_walk_smoke(main: Path, out_dir: Path, card: Path, buttons: Sequence[str] = V5_MENU_SEQUENCE, seconds: int = 240, expect_final_page: int | None = None) -> SmokeResult`；`result.json` 多两个键：`key_events: list[dict]`（每项 `key`、`page_id`、`virtual_s`）、`final_png: str`。

- [ ] **Step 1: 写失败的测试**（替换 `test_menu_walk_smoke_503_retry_stderr_filter_png_and_ui_mode`）

```python
def test_menu_walk_smoke_posts_keys_waits_events_and_saves_png(tmp_path, monkeypatch):
    """每键 POST /api/key，等 events 出现该键且 virtual_s 前进 ≥1.0；最后存 final.png 并停进程。"""
    # 假 Popen + 假 _http_json：/api/status 按 _FakeState 序列返回，/api/key 返回 200 {"ok": true}，
    # /api/screenshot.png 返回 PNG 字节，/api/stop 返回 200。
    smoke = smoke_mod.menu_walk_smoke(main, out, card=card, buttons=("menu", "ok"), seconds=60)
    assert [e["key"] for e in smoke.result["key_events"]] == ["menu", "ok"]
    assert (out / "final.png").read_bytes() == PNG_BYTES

def test_menu_walk_smoke_rejects_unknown_key_response(tmp_path, monkeypatch):
    """/api/key 返回 400 时抛 RuntimeError 含 'unknown key'，并发过 /api/stop。"""
```
`test_menu_walk_smoke_rejects_invalid_card_and_buttons` 里的 `VENV_PY` 改为 `LAB`，`"i"` 改为 `"i_btn"`。`test_stop_process_group_skips_killpg_when_exited` 改为 `test_stop_lab_skips_signals_when_exited`。

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_smoke.py -q -k "menu_walk and not release"`
Expected: FAIL。

- [ ] **Step 3: 实现**

用 `_launch_lab` 的变体启动（带卡、不等到 `seconds` 而是等到 `ready`）。每键：记录 `pre_vt`，`POST /api/key` 体 `{"key": 名, "hold_s": 0.25}`，轮询 `/api/status` 直到 `events` 里出现 `msg` 含 `按键: {名}` 的事件且 `virtual_s >= pre_vt + 1.0`，记录 `diag.menu.page_id`。结束后 `GET /api/screenshot.png` 存 `final.png`，`POST /api/stop`，SIGINT，等待。门禁：每键投递、`z8_unk == 0`、`panics == 0`、stderr 干净、`final.png` 非空、给了 `expect_final_page` 时末次 `page_id` 相等。替换模块顶部的 `MENU_WALK_BUTTON_CODES` 与 `MENU_WALK_BUTTONS`。

- [ ] **Step 4: 跑测试**

Run: `uv run pytest tests/test_smoke.py -q -k "menu_walk and not release"`
Expected: PASS。

- [ ] **Step 5: Commit** `git add -u && git commit -m "smoke: drive the menu walk through the lab HTTP API"`

### Task 8: 删 `z8-qemu` 子模块，改文档与 release 档断言

**Files:**
- Delete: `z8-qemu/`（子模块）、`.gitmodules` 条目、`.git/modules/z8-qemu/`
- Modify: `DEVELOPMENT.md`、`AGENTS.md`、`docs/manual-verification.md`、`docs/release-assets.md`、`README.md`、`tests/test_smoke.py`（模块 docstring 与 release 档断言）

- [ ] **Step 1: 搬走其余 `.local` 内容**

```bash
mv z8-qemu/.local/sensor-14bit.raw refs/z8-qemu-ycx81/.local/sensor-14bit.raw
mv z8-qemu/.local build/retired-z8-qemu-local
```
- [ ] **Step 2: 删子模块**

```bash
git rm -f z8-qemu
git config -f .gitmodules --remove-section submodule.z8-qemu
rm -rf .git/modules/z8-qemu
```
检查：`git submodule status` 9 行，无 `z8-qemu`。

- [ ] **Step 3: 改 release 档断言**

`test_boot_smoke_final_package`、`test_boot_smoke_and_probe_with_empty_fenestra_card`、`test_boot_smoke_with_empty_fwext_card_is_active`、`tests/test_smoke_z8ext_base.py` 的 `test_base_boot_smoke_without_card`：`assert len(result.result["checks"]) >= smoke.MIN_CHECKS` 与 `owned_qemu_stopped` 两行改为 `assert result.result["lab_stopped"] is True`。`test_v5_extensions_menu_walk`：`native_interactive_inputs` 改为 `key_events`，`e["kind"] == "button"` 改为 `e["key"]`。`test_smoke.py` 第 1 行 docstring 改为「z8-qemu-ycx81 lab 引导冒烟与带卡探针测试」。

- [ ] **Step 4: 改文档**（按设计 5.8）

DEVELOPMENT.md：第 26 到 27 行工具表合并为一行「QEMU 11.1.1 | `refs/z8-qemu-ycx81/.build/build/qemu-system-aarch64` | Z8 全系统仿真，lab 在 `refs/z8-qemu-ycx81/lab/`」；第 46 到 48 行改为「QEMU 冒烟（release 档）另需要 `refs/z8-qemu-ycx81/.build/build/qemu-system-aarch64`、`refs/z8-qemu-ycx81/.local/input.raw` 与 `build/cards/` 下的模板卡」；第 54 到 72 行命令模板改为 `uv run python refs/z8-qemu-ycx81/lab/z8_lab.py --main build/aio-z8ext/main.main --card /tmp/opencode/<会话名>.raw --reuse-card --port 8778`，说明 `--experimental-main-sha256` 与 `--mcu` 不再需要；第 84 行「十个」改「九个」；第 109 行改为「z8-qemu-ycx81 | `refs/z8-qemu-ycx81` | main 的固定提交 | Z8 全系统仿真与 lab，引导冒烟、探针、巡检都跑在它上面」，删第 111 行；删第 141 行 HE 解码器编译命令。AGENTS.md 第 24 行 `z8-qemu/tools/run_native.py --port` 改为 `refs/z8-qemu-ycx81/lab/z8_lab.py --port`，第 25 行 `/capture` 与 `/button` 改为 `/api/screenshot.png` 与 `/api/key`。manual-verification.md 第 34 行改为 `tools-src/exfat-inject/build_r31_card.py` 的 `verify_card_catalog`，第 61 行改为 lab 命令，第 67 行同 AGENTS.md。release-assets.md 第 116 行仓库名改 `z8-qemu-ycx81`；第 118 条改为「z8-qemu-ycx81 子模块固定上游 main 的提交，没有本地分支，不需要确认推送；用户套件不含它」；第 129 行前置清单 `z8-qemu` 改 `refs/z8-qemu-ycx81`。README.md 第 76 行 `z8-qemu` 改 `z8-qemu-ycx81`。

- [ ] **Step 5: 跑测试与残留检查**

Run: `uv run pytest -q && grep -rn "z8-qemu/" src scripts tests docs/*.md docs/analysis/*.md DEVELOPMENT.md AGENTS.md README.md | grep -v "refs/z8-qemu-ycx81/"`
Expected: 只有已知失败；grep 无输出。

- [ ] **Step 6: Commit** `git add -u && git commit -m "chore: replace the z8-qemu submodule with refs/z8-qemu-ycx81"`

### Task 9: 全量验证与收尾

- [ ] **Step 1:** Run: `uv run pytest -o addopts= -m "not release" -q`，Expected: 只有已知失败。
- [ ] **Step 2:** `uv run python scripts/build_release_patch.py`，然后 Run: `uv run pytest -o addopts= -m "release" -q -k "not menu_walk and not v5"`，Expected: 全部 PASS。
- [ ] **Step 3:** 向用户说明探路会话要按的 12 个键（menu、left、down、down、down、down、ok、ok、ok、left、down、ok），说明它只记录 `diag.menu.page_id`、不看截图，取得批准。批准后用 `menu_walk_smoke(..., expect_final_page=None)` 对合成 MAIN 跑一次，从 `result.json` 的 `key_events` 取每键后的 `page_id`。
- [ ] **Step 4:** 把逐键的 page_id 交给用户确认是 Z8 Extensions、Live Photo、FilmSim 三页。确认后在 `test_v5_extensions_menu_walk` 里传 `expect_final_page=<FilmSim 页 id>`，Run: `uv run pytest -o addopts= -m "release" -q -k "v5_extensions_menu_walk"`，Expected: PASS。
- [ ] **Step 5:** 删设计文档与本计划，Commit `docs: remove the completed z8-qemu-ycx81 migration design and plan`。