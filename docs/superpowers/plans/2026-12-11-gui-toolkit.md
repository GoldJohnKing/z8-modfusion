# 图形界面固件生成工具实施计划（已取代，历史记录）

> 说明：本计划中的 tkinter + sv_ttk 方案已于 2026-12-11 被 PySide6 方案取代（见 `docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md`）。Tasks 1 到 5 产出的控制器、数据目录和基础脚本沿用至今，其余内容仅保留为历史记录。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 做一个双击即用的 Windows 单文件程序，用户选择原厂 C 3.11 升级包后点一下生成，得到升级包、FENESTRA 卡文件和校验报告。

**Architecture:** 三层。`scripts/build_gui_data.py` 组装并校验内嵌数据目录；`src/z8aio_gui/controller.py` 是不依赖 tkinter 的流程逻辑，调用现成的 `z8aio.release.run_build`；`src/z8aio_gui/app.py` 是 tkinter 加 sv_ttk 的两步向导界面。Nuitka 把三层和内嵌数据编译成单个 exe。

**Tech Stack:** Python 3.12+、tkinter、sv_ttk 2.6.1、tkinterdnd2 0.7.0、Nuitka（单文件）、MSVC、uv。

**Spec:** `docs/superpowers/specs/2026-12-11-gui-toolkit-design.md`

## Global Constraints

- 冻结值来自 `release-manifest.json`（04.06.p1）：补丁 `Z_8_AIO_0406p1.patch` 7,499,991 字节 `46bf5add…`；原厂包 `Z_8_0311.bin` 99,051,117 字节 `d67413c2…`；输出包 `Z_8_AIO_0406p1.bin` 99,099,685 字节 `2d923ca9…`。不改这些值，不改 `src/z8aio/` 的现有行为、补丁格式、清单和命令行入口。
- 不改仓库的 `pyproject.toml` 和 `uv.lock`。构建环境是 `tools-src/gui-build/` 的独立 uv 项目。
- 构建只在 Windows 侧做（uv 管理的 CPython 3.13.9、MSVC、Windows SDK）。WSL 侧只写代码和跑测试。
- 界面全中文，不显示固件版本（文件名里的版本号除外）。左上角固定显示 `Z8 ModFusion`、`GoldJohnKing · v0.0.1`。
- 第三方依赖：sv-ttk 2.6.1、tkinterdnd2 0.7.0、nuitka。tkinterdnd2 的 wheel SHA-256 是 `f93d4f5ad439648ba1673f15db3e271cdd08f075c87f43553ffcdde4e634a717`，`uv.lock` 里的值必须与它一致。
- 多条 PowerShell 命令写进 `.ps1` 再执行。不在项目目录和临时目录之外安装东西，Nuitka 不得自动下载 MinGW。
- 任何会在 Windows 桌面上弹出窗口的验证，先向维护者说明步骤并取得确认。
- 测试沿用仓库约定：需要冻结输入或子模块的测试，缺文件即失败，不跳过。

## Review Focus

1. 用户选错原厂包（哈希不符）：状态行显示「SHA-256 不匹配」，生成按钮禁用，不启动生成。测试在任务 2。
2. `out` 已存在：确认框显示完整路径和文件数量，确认后整个目录删除，取消则不动任何文件。测试在任务 2 和任务 4。
3. `out` 是同名文件而不是目录：报错，不删除。测试在任务 2。
4. 程序所在目录不可写：提示把程序放到可写位置，不让用户去看 `verification.json`。测试在任务 2。
5. 生成失败（`run_build` 返回 1）：不写 FENESTRA 文件夹，提示查看 `out/verification.json`。测试在任务 2。

---

### Task 1: 数据目录组装与资源定位

**Files:**
- Create: `scripts/build_gui_data.py`
- Create: `src/z8aio_gui/__init__.py`
- Create: `src/z8aio_gui/resources.py`
- Test: `tests/test_gui_data.py`

**Interfaces:**
- Consumes: `z8aio.release.load_manifest`、`Manifest`、`sha256_file`（现成，不修改）。
- Produces:
  - `z8aio_gui` 常量：`APP_NAME = "Z8 ModFusion"`、`APP_AUTHOR = "GoldJohnKing"`、`APP_VERSION = "v0.0.1"`、`EXE_NAME = "z8-modfusion-gui-v0.0.1-win64.exe"`、`REPO_URL = "https://github.com/GoldJohnKing/z8-modfusion"`。
  - `build_gui_data`：`FENESTRA_FILES`（六个文件名）、`FENESTRA_EXPECTED`（文件名到 SHA-256）、`build_data(repo_root: Path, out_dir: Path, patch: Path) -> Path`、`main(argv: list[str] | None = None) -> int`。
  - `z8aio_gui.resources`：`DATA_ENV = "Z8AIO_GUI_DATA"`、`DATA_DIR_NAME = "z8aio_gui_data"`、`ResourceError`、`Resources`（字段 `root`、`manifest`、`patch`、`fenestra_dir`、`licenses`）、`data_root() -> Path`、`exe_dir(argv0: str | None = None) -> Path`、`load_resources(root: Path | None = None) -> Resources`。

- [ ] **Step 1: 写失败测试 `tests/test_gui_data.py`**

数据目录布局（开发目录 `build/gui-data/` 和冻结目录 `<发布目录>/z8aio_gui_data/` 相同）：

```text
release-manifest.json
<清单里的补丁文件名>
FENESTRA/STARTUP-Z8.0  filmsim.wlm  livephoto.wlm  lut.wlm  portrait.wlm  slotcard.wlm
licenses/LICENSE  z8-card-wav-LICENSE  z8-card-wav-NOTICE  fenestra-LICENSE  fenestra-LICENSE-Z8.md  fenestra-NOTICE
```

测试：

```python
def test_build_data_stages_manifest_patch_fenestra_and_licenses(tmp_path, monkeypatch):
    # 假仓库：合法 manifest（版本 04.06.p1）、哈希与 manifest 一致的假补丁、六个假卡文件（用 monkeypatch 改 FENESTRA_EXPECTED）、六个许可文本
    # 断言：out_dir 里四个部分齐全，卡文件内容与源一致
def test_build_data_rejects_patch_mismatch(tmp_path): ...      # 补丁哈希与清单不符 → 抛错，out_dir 不留半成品
def test_build_data_rejects_fenestra_mismatch(tmp_path, monkeypatch): ...
def test_fenestra_expected_matches_upstream_pin():             # 用 ast 解析 refs/fenestra-z8/research/z8-live/nfp-builder/tools/check_repository.py 的 REVIEWED_LIVEFILMSIM_ASSETS，断言六个文件哈希与 FENESTRA_EXPECTED 全等
def test_load_resources_resolves_patch_from_manifest(tmp_path): ...   # patch 路径取清单里的文件名
def test_load_resources_reports_missing_file(tmp_path): ...     # 缺文件 → ResourceError，消息里有缺失路径
def test_data_root_prefers_env_then_frozen_then_dev(tmp_path, monkeypatch): ...
def test_exe_dir_uses_argv0(): assert exe_dir("/tmp/x/app.exe") == Path("/tmp/x")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_gui_data.py -q`
Expected: 收集到 8 个测试，全部失败（`ModuleNotFoundError: z8aio_gui` 或 `build_gui_data`）。

- [ ] **Step 3: 实现 `src/z8aio_gui/__init__.py` 的常量和 `scripts/build_gui_data.py`**

`build_data` 的顺序：加载并校验清单 → 校验补丁大小和 SHA-256 → 校验六个卡文件 SHA-256 → 复制清单、补丁、六个卡文件、六个许可文本。任一步失败就抛错并清掉 `out_dir`。脚本入口照 `scripts/release_firmware.py` 的方式把 `src` 加进 `sys.path`。六个许可文本的来源：`LICENSE`、`refs/z8-card-wav/LICENSE`、`refs/z8-card-wav/NOTICE.md`、`refs/fenestra-z8/LICENSE`、`refs/fenestra-z8/LICENSE-Z8.md`、`refs/fenestra-z8/NOTICE`。

- [ ] **Step 4: 运行数据组装相关的四个测试确认通过**

Run: `uv run pytest tests/test_gui_data.py -q -k "build_data or upstream"`
Expected: 4 passed。

- [ ] **Step 5: 实现 `src/z8aio_gui/resources.py`**

`data_root()` 的顺序：环境变量 `Z8AIO_GUI_DATA` → `Path(__file__).resolve().parent.parent / DATA_DIR_NAME`（冻结布局，存在才用）→ `Path(__file__).resolve().parents[1] / "build" / "gui-data"`（开发布局）。`exe_dir()` 用 `sys.argv[0]`（冻结时是原始 exe），不传参数时读 `sys.argv[0]`。`load_resources()` 用 `load_manifest` 加载清单，补丁路径取 `root / manifest.patch.filename`，缺任何必需文件就抛 `ResourceError`。

- [ ] **Step 6: 运行全部测试确认通过**

Run: `uv run pytest tests/test_gui_data.py -q`
Expected: 8 passed。`test_fenestra_expected_matches_upstream_pin` 需要子模块，先跑 `git submodule update --init refs/fenestra-z8 refs/z8-card-wav`。

- [ ] **Step 7: 提交**

```bash
git add scripts/build_gui_data.py src/z8aio_gui/__init__.py src/z8aio_gui/resources.py tests/test_gui_data.py
git commit -m "feat(gui): add data staging script and resource locator"
```

---

### Task 2: 控制器

**Files:**
- Create: `src/z8aio_gui/controller.py`
- Test: `tests/test_gui_controller.py`

**Interfaces:**
- Consumes: 任务 1 的 `Resources`；`z8aio.release.run_build`、`sha256_file`。
- Produces:
  - `STEP_LABELS: dict[str, str]`：`"[1/6]"` 到 `"读取清单"`、`"[2/6]"` 到 `"校验原厂包"`、`"[3/6]"` 到 `"提取原厂 MAIN"`、`"[4/6]"` 到 `"应用预编译补丁"`、`"[5/6]"` 到 `"重封升级包"`、`"[6/6]"` 到 `"读回校验"`。
  - `InputStatus`（字段 `path`、`name`、`size`、`sha256`、`expected_sha256`、`matches`、`message`）和 `check_input(path: Path, manifest: Manifest) -> InputStatus`。
  - `OutState`（字段 `path`、`exists`、`is_dir`、`file_count`）和 `inspect_out(out_dir: Path) -> OutState`。
  - `OutError` 和 `delete_out(out_dir: Path) -> None`。
  - `first_dropped_path(paths: Sequence[str]) -> Path | None`。
  - `write_fenestra(dest: Path, src: Path) -> list[Path]`。
  - `GenerationResult`（字段 `exit_code`、`steps: tuple[str, ...]`、`result: str`、`output_name: str | None`、`output_size: int | None`、`output_sha256: str | None`、`expected_sha256: str`、`message: str`）和 `generate(stock: Path, resources: Resources, out_dir: Path, on_step: Callable[[str], None] | None = None) -> GenerationResult`。

- [ ] **Step 1: 写失败测试 `tests/test_gui_controller.py`**

```python
def test_check_input_match_and_mismatch(tmp_path):
    # 用临时文件 + 合成清单（照 tests/test_release_tool.py 的 _manifest_dict 写法）
    # 一致 → matches True，message == "SHA-256 与期望值一致"
    # 不一致 → matches False，message == "SHA-256 不匹配"
def test_check_input_missing_file(tmp_path): ...        # message == "文件不存在"
def test_inspect_out_counts_files(tmp_path): ...        # 不存在 / 目录里有 3 个文件 / 同名文件三种情况
def test_delete_out_removes_tree_and_readonly(tmp_path): ...   # 目录里放一个只读子目录，仍能删干净
def test_delete_out_refuses_regular_file(tmp_path): ...        # 抛 OutError，文件不动
def test_first_dropped_path_takes_first(): assert first_dropped_path(["/a b.bin", "/c.bin"]) == Path("/a b.bin"); 空序列 → None
def test_write_fenestra_copies_six_files(tmp_path): ...
def test_generate_pass_writes_fenestra_and_reports(tmp_path, monkeypatch):
    # monkeypatch z8aio_gui.controller.run_build：打印首行（含固件版本）和六步，写 verification.json（output 段 path/size/sha256 等于清单期望），返回 0
    # 断言：result == "PASS"，steps == 六个中文标签，on_step 收到六个标签且不含版本号，out/FENESTRA 有六个文件，message == "生成完成，全部校验通过"
def test_generate_fail_leaves_no_fenestra(tmp_path, monkeypatch):   # 假 run_build 返回 1 → result "FAIL"，没有 FENESTRA，message == "生成失败，请查看 out/verification.json"
def test_generate_error_code_two(tmp_path, monkeypatch):            # 假 run_build 返回 2 → result "ERROR"，message 里没有 verification.json
def test_generate_real_run_build_rejects_unwritable_out(tmp_path):  # out_dir 的父路径是普通文件 → 真 run_build 返回 2 → result "ERROR"
def test_generate_rejects_report_hash_mismatch(tmp_path, monkeypatch): ...  # 假报告的 sha 与清单不符 → result "FAIL"
@pytest.mark.slow
def test_generate_with_real_inputs(tmp_path): ...   # 真实原厂包和补丁，输出哈希等于 2d923ca9…
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_gui_controller.py -q`
Expected: 收集到测试，全部失败（`ModuleNotFoundError: z8aio_gui.controller`）。

- [ ] **Step 3: 实现 `check_input`、`inspect_out`、`delete_out`、`first_dropped_path`、`write_fenestra`**

`check_input` 用 `sha256_file` 流式算哈希，对比 `manifest.stock.sha256`。`delete_out` 在 `out_dir` 不是目录时抛 `OutError`；用 `shutil.rmtree` 并带 `onexc` 处理，删除失败时清掉只读位再试一次，仍失败就抛 `OutError`。`write_fenestra` 只复制 `FENESTRA_FILES` 里的六个文件，缺文件就抛错。

- [ ] **Step 4: 运行这五个函数的测试确认通过**

Run: `uv run pytest tests/test_gui_controller.py -q -k "check_input or inspect_out or delete_out or first_dropped or write_fenestra"`
Expected: 全部 passed。

- [ ] **Step 5: 实现 `generate`**

同时替换 `sys.stdout` 和 `sys.stderr` 成同一个收集器。逐行处理标准输出：以 `[n/6]` 开头的行按 `STEP_LABELS` 映射成中文标签并调用 `on_step`；其它行（包括含固件版本和 Build ID 的首行）一律不转发。调用 `run_build(stock=stock, patch=resources.patch, output_dir=out_dir, manifest=resources.manifest.path)`。返回 0 时读 `out_dir / "verification.json"` 的 `output` 段和 `result`，`output.sha256` 与 `manifest.output.sha256` 不符就判 FAIL；相符才写 FENESTRA 并判 PASS。返回 1 判 FAIL，返回 2 判 ERROR。原始输出不进入 `message`。

- [ ] **Step 6: 运行全部控制器测试确认通过**

Run: `uv run pytest tests/test_gui_controller.py -q -m "not slow"`
Expected: 全部 passed。

- [ ] **Step 7: 运行真实输入的集成测试**

先把冻结输入复制到本工作目录（都在 gitignore 里）：`/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/build/aio/Z_8_AIO_0406p1.patch` 到 `build/aio/`，`/home/gjk/git-repos/Nikon_Z8_AIO_Firmware/z8-qemu/.local/firmware/Z_8_0311.bin` 到 `z8-qemu/.local/firmware/`。测试自己调用 `build_data` 生成临时数据目录再跑 `generate`。

Run: `uv run pytest tests/test_gui_controller.py -q -m slow`
Expected: 1 passed，输出 SHA-256 等于 `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`。

- [ ] **Step 8: 提交**

```bash
git add src/z8aio_gui/controller.py tests/test_gui_controller.py
git commit -m "feat(gui): add platform-neutral generation controller"
```

---

### Task 3: 界面骨架、主题、第一步与帮助

**Files:**
- Create: `src/z8aio_gui/theme.py`
- Create: `src/z8aio_gui/app.py`
- Create: `src/z8aio_gui/__main__.py`
- Create: `assets/github.png`、`assets/README.md`
- Test: `tests/test_gui_app.py`

**Interfaces:**
- Consumes: 任务 1 的常量和 `Resources`；任务 2 的 `check_input`、`first_dropped_path`、`InputStatus`。
- Produces:
  - `theme.system_theme() -> str`（`"light"` 或 `"dark"`）和 `theme.apply_titlebar(window, dark: bool) -> None`。
  - `app.App(root: tk.Tk, resources: Resources, out_dir: Path)`，本任务实现的命令方法 `_on_select`、`_on_drop`、`_on_help`、`_on_github`、`_poll`。`_on_generate`、`_on_reselect`、`_on_open_out`、`_on_copy_hash`、`_on_close` 在任务 4 实现。
  - `z8aio_gui.__main__.main(argv: list[str] | None = None) -> int`。

- [ ] **Step 1: 写失败测试 `tests/test_gui_app.py`**

```python
def _skip_without_display():
    # tk.Tk() 抛 TclError 时 pytest.skip("no display")
def test_system_theme_defaults_to_light_without_winreg(monkeypatch): ...
def test_app_constructs_with_withdrawn_root(tmp_path):
    # 假数据目录 + load_resources，root.withdraw() 后构造 App，再 root.update()、root.destroy()
    # 断言标题区三段文字存在：APP_NAME、f"{APP_AUTHOR} · {APP_VERSION}"；步骤条两步文字存在
def test_select_button_sets_status_line(tmp_path, monkeypatch):
    # monkeypatch app.filedialog.askopenfilename 返回一个哈希与清单一致的临时文件，调用 app._on_select()，泵事件循环
    # 断言状态行显示文件名和「SHA-256 与期望值一致」
def test_select_button_rejects_wrong_file(tmp_path, monkeypatch): ...   # 状态行显示文件名和「SHA-256 不匹配」
def test_drop_takes_first_file(tmp_path, monkeypatch): ...              # 假 event.data，app._on_drop 后状态行显示第一个文件
def test_help_dialog_lists_upstream_and_licenses(tmp_path, monkeypatch): ...  # 假 messagebox 记录，断言帮助文本含 fenestra-z8、REPO_URL、许可全文片段
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_gui_app.py -q`
Expected: 收集到测试，全部失败或因缺显示而跳过（当前环境 `DISPLAY=:0`，应当失败而不是跳过）。

- [ ] **Step 3: 准备 GitHub 图标**

下载官方标志 `https://github.githubassets.com/images/modules/logos_page/GitHub-Mark.png` 存为 `assets/github.png`（原样，不改色不改形）。写 `assets/README.md`，说明来源、用途（只用于链接到本项目仓库）和商标注意事项。界面里用 `tk.PhotoImage(file=...).subsample(8)` 缩到约 30 像素。

- [ ] **Step 4: 实现 `src/z8aio_gui/theme.py`**

`system_theme()` 在 Windows 上用 `winreg` 读 `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize\AppsUseLightTheme`（1 为浅色，0 为深色）；读不到、非 Windows 或异常时返回 `"light"`。`apply_titlebar()` 用 ctypes 调 `dwmapi.DwmSetWindowAttribute`，属性号 20（失败再试 19），非 Windows 时什么也不做。

- [ ] **Step 5: 实现 `src/z8aio_gui/app.py` 的骨架和第一步**

窗口结构按设计文档第六节：标题区（左上角 `APP_NAME`、`f"{APP_AUTHOR} · {APP_VERSION}"`）、右上角 GitHub 图标按钮和「帮助」按钮、步骤条（`选择固件`、`生成并校验`）、第一步内容（一个「选择原厂固件…」按钮、提示「或把 Z_8_0311.bin 拖进窗口」、状态行、底部「生成并校验」按钮）。文件对话框用 `filedialog.askopenfilename(filetypes=[("固件包", "*.bin")])`。选中或拖入文件后在后台线程跑 `check_input`，结果用 `queue.Queue` 传回，`_poll` 用 `root.after(50, ...)` 取。窗口建好后遍历所有子控件调用 `dnd.bindtarget(widget, DND_FILES)`，之后新建的控件也要登记。主题：启动时读一次，`<FocusIn>` 时再读一次，变化就调 `sv_ttk.set_theme` 和 `apply_titlebar`。「生成并校验」按钮这一步只建出来，保持禁用且不绑定命令，任务 4 接线。

- [ ] **Step 6: 实现帮助弹窗**

帮助弹窗显示使用说明、上游清单表（设计文档第十节的表）、仓库地址，以及三份许可全文（项目 AGPL、z8-card-wav、fenestra）的只读可滚动文本。

- [ ] **Step 7: 实现 `src/z8aio_gui/__main__.py`**

`main()`：加载资源，失败就弹错误框并返回 2；`out_dir = exe_dir() / "out"`；建 `tk.Tk()`、`App`、`mainloop()`。`python -m z8aio_gui` 可运行。

- [ ] **Step 8: 运行测试确认通过**

Run: `uv run pytest tests/test_gui_app.py -q`
Expected: 全部 passed。

- [ ] **Step 9: 提交**

```bash
git add src/z8aio_gui/theme.py src/z8aio_gui/app.py src/z8aio_gui/__main__.py assets/github.png assets/README.md tests/test_gui_app.py
git commit -m "feat(gui): add window skeleton, first step and help dialog"
```

---

### Task 4: 第二步与生成流程

**Files:**
- Modify: `src/z8aio_gui/app.py`
- Test: `tests/test_gui_app.py`（追加）

**Interfaces:**
- Consumes: 任务 2 的 `inspect_out`、`delete_out`、`generate`、`GenerationResult`、`STEP_LABELS`、`OutError`。
- Produces: `App` 的第二步界面、生成流程，以及命令方法 `_on_generate`、`_on_reselect`、`_on_open_out`、`_on_copy_hash`、`_on_close`。

- [ ] **Step 1: 写失败测试（追加到 `tests/test_gui_app.py`）**

测试里用假的 `messagebox`（记录调用）和假的 `controller.generate`（按需要调 `on_step`、返回构造好的 `GenerationResult`），调用命令方法后循环 `root.update()` 直到后台线程结束。

```python
def test_generate_shows_steps_result_and_completion(tmp_path, monkeypatch):
    # 假 generate 依次调 on_step 六次并返回 PASS 的 GenerationResult
    # 断言：步骤文字停在「读回校验」，结果块显示输出文件名、实际和期望哈希，假 messagebox 记录到一条含「存储卡」的完成提示
def test_generate_deletes_out_after_confirm(tmp_path, monkeypatch):
    # out 里有文件，假 askyesno 返回 True，假 generate 里断言 out 不存在
def test_generate_keeps_out_when_declined(tmp_path, monkeypatch):
    # 假 askyesno 返回 False：out 原样，generate 没被调用
def test_close_during_generation_asks_confirmation(tmp_path, monkeypatch):
    # 假 generate 阻塞在 threading.Event 上；调用 app._on_close()，假 askyesno 返回 False → 窗口没销毁；返回 True → 窗口销毁
def test_reselect_returns_to_first_step(tmp_path, monkeypatch): ...
def test_generate_button_enabled_only_for_valid_file(tmp_path, monkeypatch): ...   # 有效文件 → 可用；不匹配 → 禁用
def test_generate_shows_error_when_out_is_file(tmp_path, monkeypatch): ...         # out 是同名文件 → 弹错误框，文件不动，generate 没被调用
def test_result_buttons_open_folder_and_copy_hash(tmp_path, monkeypatch): ...       # 假 generate 返回 PASS 后，「复制哈希」把实际哈希写进剪贴板；「打开输出文件夹」调用 os.startfile（Linux 上用 monkeypatch.setattr(app.os, "startfile", fake, raising=False)）
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_gui_app.py -q -k "generate or close or reselect"`
Expected: 5 failed。

- [ ] **Step 3: 实现第二步界面和生成流程**

第一步选好有效文件后启用「生成并校验」按钮并绑定 `_on_generate`，不匹配时保持禁用。点下去后先 `inspect_out`，`exists` 为真就弹确认框，写明完整路径和文件数量，说明开始生成会删除整个文件夹；确认才 `delete_out`，`OutError` 弹错误框并回到第一步；取消则回到第一步且不动文件。然后切到第二步，后台线程跑 `generate`，`on_step` 把步骤标签和进度（已完成步数除以 6）送进队列。返回 PASS：结果块显示输出文件名、字节数、实际和期望 SHA-256，并提示与发布页核对。返回 FAIL 或 ERROR：显示 `message`。生成期间按钮禁用。结果块里放三个控件：「打开输出文件夹」（`_on_open_out`，用 `os.startfile`）、「复制哈希」（`_on_copy_hash`，`root.clipboard_append` 写入实际 SHA-256）、「重新选择固件」（`_on_reselect`，回到第一步并清空状态行）。

- [ ] **Step 4: 实现完成弹窗、错误框和关闭确认**

PASS 后弹完成提示：把 out 文件夹里的所有文件拷贝到存储卡根目录，卡上只保留这一个 `.bin` 文件，其它 `.bin` 文件先删掉，然后在相机上执行固件升级。FAIL 和 ERROR 不弹完成提示。`OutError`、`OSError` 和未预期异常都弹错误框，不能让窗口崩掉。生成期间点关闭（`_on_close`）弹确认框，说明正在生成，退出后未完成的产物会在下次生成时删除，确认才销毁窗口。

- [ ] **Step 5: 运行测试确认通过**

Run: `uv run pytest tests/test_gui_app.py -q`
Expected: 全部 passed。

- [ ] **Step 6: 提交**

```bash
git add src/z8aio_gui/app.py tests/test_gui_app.py
git commit -m "feat(gui): add second step and generation flow"
```

---

### Task 5: 构建环境、图标与构建脚本（standalone 验证）

**Files:**
- Create: `tools-src/gui-build/pyproject.toml`、`tools-src/gui-build/uv.lock`
- Create: `scripts/build_gui_exe.ps1`
- Create: `assets/app.ico`
- Modify: `src/z8aio_gui/__main__.py`、`assets/README.md`
- Test: `tests/test_gui_app.py`（追加）

**Interfaces:**
- Consumes: 任务 1 的 `EXE_NAME` 和数据目录；任务 3 的 `App`。
- Produces: `python -m z8aio_gui --verify-bundle <报告路径>`（不开窗口，写报告后退出 0 或 1）；`scripts/build_gui_exe.ps1 -Mode standalone|onefile`。

- [ ] **Step 1: 写失败测试**

```python
def test_verify_bundle_writes_report(tmp_path):
    # 用 tests/test_gui_app.py 里现成的假数据目录，跑 z8aio_gui.__main__.main(["--verify-bundle", str(tmp_path / "report.txt")])
    # 断言返回 0，报告里有资源、主题、拖拽、z8cardwav 四项且都是 PASS
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_gui_app.py -q -k verify_bundle`
Expected: 1 failed。

- [ ] **Step 3: 实现 `--verify-bundle`**

在 `__main__.py` 里：加载资源；建一个 `withdraw()` 的根窗口；调 `sv_ttk.set_theme`；构造 `App`（拖拽登记会触发 tkdnd 加载）；调 `z8aio.release._z8cardwav()`（会导入并读 `resources/input.json`）；四项逐项写进报告，任意一项失败返回 1。报告路径的父目录不存在时返回 2。

- [ ] **Step 4: 运行测试确认通过**

Run: `uv run pytest tests/test_gui_app.py -q -k verify_bundle`
Expected: 1 passed。

- [ ] **Step 5: 生成程序图标**

用一次性命令 `uv run --no-project --with pillow python -c "..."` 画一个蓝色圆角方块加白色 `Z8`，导出包含 16、32、48、64、256 五个尺寸的 `assets/app.ico`。在 `assets/README.md` 里补一段来源说明。

- [ ] **Step 6: 写构建环境并锁依赖**

`tools-src/gui-build/pyproject.toml` 只声明 `nuitka`、`sv-ttk==2.6.1`、`tkinterdnd2==0.7.0`，`requires-python = ">=3.12"`。运行 `uv lock` 生成 `uv.lock`，然后核对 `uv.lock` 里 tkinterdnd2 0.7.0 的 wheel SHA-256 等于 `f93d4f5ad439648ba1673f15db3e271cdd08f075c87f43553ffcdde4e634a717`。再跑 `uv sync --project tools-src/gui-build`，并确认环境里没有 numpy：`uv run --project tools-src/gui-build python -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('numpy') is None else 1)"`，退出码必须是 0。

- [ ] **Step 7: 写 `scripts/build_gui_exe.ps1`**

参数：`-RepoRoot`、`-Mode`（standalone 或 onefile，默认 onefile）、`-DataDir`（默认 `build/gui-data`）、`-OutDir`（默认 `build/gui`）。步骤：

1. 检查 `-DataDir` 齐全（没有就提示先跑 `uv run python scripts/build_gui_data.py`）；检查补丁和 `assets/app.ico`。
2. 用 `vswhere` 找 MSVC，找不到就终止并说明不会让 Nuitka 下载 MinGW。
3. 把 `src/`、`tools-src/gui-build/`、`assets/`、`-DataDir`（改名为 `z8aio_gui_data`）、`refs/z8-card-wav/` 复制到 `%TEMP%\z8modfusion-gui-build\`（每次先清空）。
4. 设 `PYTHONPATH` 为 `<stage>\src;<stage>\refs\z8-card-wav`。
5. `uv sync --project <stage>\tools-src\gui-build`，然后运行 Nuitka，入口 `<stage>\src\z8aio_gui\__main__.py`，参数：

```text
--mode=<standalone|onefile> --msvc=latest --windows-console-mode=disable --enable-plugin=tk-inter
--include-package=z8aio --include-package=z8aio_gui --include-package=z8cardwav
--nofollow-import-to=numpy
--include-data-dir=<stage>\z8aio_gui_data=z8aio_gui_data
--include-data-files=<stage>\refs\z8-card-wav\resources\input.json=resources/input.json
--include-package-data=sv_ttk
--include-data-dir=<site-packages>\tkinterdnd2\tkdnd\win-x64=tkinterdnd2/tkdnd/win-x64
--windows-icon-from-ico=<stage>\assets\app.ico
--company-name=GoldJohnKing --product-name="Z8 ModFusion" --file-version=0.0.1 --product-version=0.0.1
--output-filename=z8-modfusion-gui-v0.0.1-win64.exe --output-dir=<stage>\dist
```

不传 `--assume-yes-for-downloads`。`tkdnd` 的源路径用 `uv run --project ... python -c "import tkinterdnd2, pathlib; print(pathlib.Path(tkinterdnd2.__file__).parent / 'tkdnd' / 'win-x64')"` 取得。

6. 把产物复制到 `-OutDir`，打印大小和 SHA-256。

- [ ] **Step 8: 在 Windows 上跑 standalone 构建并验证**

先确认子模块已初始化（`git submodule update --init refs/fenestra-z8 refs/z8-card-wav`），再在 WSL 侧跑 `uv run python scripts/build_gui_data.py` 生成 `build/gui-data`。再从 WSL 调 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode standalone`。然后在 Windows 上运行 `<OutDir>\z8-modfusion-gui-v0.0.1-win64.exe --verify-bundle <临时报告路径>`，读报告，四项全 PASS 才算通过。不通过就按报告调整 Nuitka 参数后重跑。

- [ ] **Step 9: 提交**

```bash
git add tools-src/gui-build scripts/build_gui_exe.ps1 assets/app.ico assets/README.md src/z8aio_gui/__main__.py tests/test_gui_app.py
git commit -m "build(gui): add Nuitka build environment, script and bundle self-check"
```

---

### Task 6: 单文件构建与 Windows 验收

**Files:**
- Create: `docs/analysis/gui-exe-build.md`

**Interfaces:**
- Consumes: 任务 5 的构建脚本和 `--verify-bundle`。
- Produces: `build/gui/z8-modfusion-gui-v0.0.1-win64.exe`（gitignored）和 `build/gui/SHA256SUMS.txt`；`docs/analysis/gui-exe-build.md`。

- [ ] **Step 1: 跑单文件构建**

Run（从 WSL）: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/build_gui_exe.ps1 -Mode onefile`
Expected: `build/gui/z8-modfusion-gui-v0.0.1-win64.exe` 生成，脚本打印大小和 SHA-256。

- [ ] **Step 2: 验证单文件产物**

在 Windows 上跑 `build\gui\z8-modfusion-gui-v0.0.1-win64.exe --verify-bundle <临时报告路径>`，四项全 PASS。把大小和 SHA-256 写进 `build/gui/SHA256SUMS.txt`。

- [ ] **Step 3: 向维护者说明验收步骤并取得确认**

验收清单：双击 exe 能开窗口；标题区是 `Z8 ModFusion` 和 `GoldJohnKing · v0.0.1`；切换系统深浅色后窗口跟着变；能拖入 `Z_8_0311.bin`；选文件后状态行显示「SHA-256 与期望值一致」；点「生成并校验」后六步进度走完；`out` 里有 `Z_8_AIO_0406p1.bin`、`FENESTRA` 文件夹和 `verification.json`；完成弹窗出现；帮助和 GitHub 按钮可用。这一步会在维护者桌面上弹窗口，先说明再执行。

- [ ] **Step 4: 写构建记录**

`docs/analysis/gui-exe-build.md` 记录：Nuitka 版本、MSVC 版本、完整参数、exe 大小和 SHA-256、`--verify-bundle` 报告、验收清单结果、已知的限制（例如未签名时 SmartScreen 的提示）。

- [ ] **Step 5: 提交**

```bash
git add docs/analysis/gui-exe-build.md
git commit -m "docs: record GUI exe build and acceptance result"
```

---

### Task 7: 文档更新

**Files:**
- Modify: `docs/release-user-guide.md`
- Modify: `docs/release-assets.md`
- Test: `tests/test_gui_app.py`（追加）

**Interfaces:**
- Consumes: 任务 1 的 `EXE_NAME`、`REPO_URL`。
- Produces: 用户指南里的图形界面流程和新的拷卡说明；发布资产说明里的程序文件条目。

- [ ] **Step 1: 写失败测试**

```python
def test_docs_reference_exe_name():
    guide = (REPO_ROOT / "docs/release-user-guide.md").read_text(encoding="utf-8")
    assets = (REPO_ROOT / "docs/release-assets.md").read_text(encoding="utf-8")
    script = (REPO_ROOT / "scripts/build_gui_exe.ps1").read_text(encoding="utf-8")
    assert EXE_NAME in guide and EXE_NAME in assets and EXE_NAME in script
    assert "必须改名" not in guide
```

- [ ] **Step 2: 运行测试确认失败**

Run: `uv run pytest tests/test_gui_app.py -q -k docs_reference`
Expected: 1 failed。

- [ ] **Step 3: 更新用户指南**

加一节图形界面流程：下载 `z8-modfusion-gui-v0.0.1-win64.exe`，双击，选择原厂 `Z_8_0311.bin`，点「生成并校验」，完成后把 `out` 里的所有文件拷贝到卡根目录。命令行流程保留。第六节按维护者的验证结果改写：无需改名，卡上只保留一个 `.bin` 文件，其它 `.bin` 文件先删掉。

- [ ] **Step 4: 更新发布资产说明**

在资产表里加 `z8-modfusion-gui-v0.0.1-win64.exe`，写明它内嵌补丁、六个 FENESTRA 卡文件和许可文本，许可是 AGPL-3.0 加内嵌的 GPL-3.0-only 与 CC BY-NC-SA 4.0 内容，仅限非商业使用。发布页列出它的 SHA-256。

- [ ] **Step 5: 运行测试确认通过**

Run: `uv run pytest tests/test_gui_app.py -q`
Expected: 全部 passed。

- [ ] **Step 6: 提交**

```bash
git add docs/release-user-guide.md docs/release-assets.md tests/test_gui_app.py
git commit -m "docs: document the GUI exe flow and card copy steps"
```