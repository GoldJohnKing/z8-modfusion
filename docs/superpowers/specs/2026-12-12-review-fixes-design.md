# 2026-12-12 全面评审三批次修复设计规格

日期：2026-12-12。
状态：已批准（2026-12-12，用户确认采用方案 A 且暂不改动 GUI 帮助页面内容）。
关联评审报告：`docs/review/2026-12-12-comprehensive-review.md`（评审范围 `9de31778..d3744fa6`）。

## 1. 意图与背景

2026-12-12 的全面审查在 `9de31778..d3744fa6` 范围内确认了两项核心能力已可运行（五个 `expeed7-models` 主体检测权重二进制整合正确，Windows 独立 GUI 程序在脱离开发环境的隔离实测中可生成精确冻结的 `Z_8_AIO_0406p1.bin`），同时发现了 4 项 High、9 项 Medium、5 项 Low 问题。

本设计覆盖全部三个批次的代码、构建脚本、测试与文档修复，目标是让普通用户能直接从仓库首页找到并安全使用独立 GUI，让打包产物严格只包含用户侧模块，消除异常半成品、内存放大（1.75 GB 峰值）与多处重复配置，并补齐本地可完成的 `p1` 补丁 12/8 字节残留重测与最终 exe 重编验证。

## 2. 目标、非目标与反目标

### 目标

1. 第一批次（高优先级发布与打包修复）：
   - 补齐 `README.md` 与 `docs/release-notes-v04.06.p1-draft.md` 中的 Windows 独立 GUI 入口、流程、许可与文档链接；重构 `docs/release-user-guide.md` 顺序，使「获取原厂 C 3.11」与「用 `SHA256SUMS.txt` 校验下载资产」成为 GUI 与命令行共同必读步骤；统一套件 zip 顶层目录命令、补齐用户指南 RdWing 署名、明确 `verification.json` 拷卡说明并修正 `docs/release-assets.md` 内置组件清单（问题 1、13）。
   - 收紧 `scripts/build_gui_exe.ps1` 的暂存与打包边界，使其仅复制并编译 `KIT_SRC_MODULES` 的 4 个用户侧 `z8aio` 模块与 `KIT_CARDWAV_FILES` 指定的 `z8cardwav` 文件；在编译前校验 `build/gui-data` 与仓库根目录清单、补丁、卡文件、许可和图标完全一致，并按 `refs/z8-card-wav/source-manifest.json` 校验上游文件哈希（问题 3）。
   - 修复 `controller.generate()` 在 `write_fenestra()` 失败时的事务与错误处理，失败时清理 `out/` 内已写出的固件与报告并返回结构化错误，防止残留带 `PASS` 报告的缺卡文件目录（问题 4）。
2. 第二批次（可靠性、安全、性能与单一事实来源）：
   - 修复 `parse_patch()` 中 `decompressor.flush()` 绕过解压体积上限的问题，限制 `_decode_varuint()` 位宽，并将 `record_count` 设为必填非负整数（问题 5）。
   - 将 `run_build()` 与 `run_verify()` 成功路径的 `write_report()` 移出 `except ReleaseError` 块，并在 `load_manifest()`、`_observed()`、`load_stock()`、`load_patch()`、`run_verify()` 读文件处补齐 `OSError` 处理（问题 6）。
   - 降低用户侧构建内存峰值并消除三倍解包：新增 `envelope.repack_package()` 与 `build_package(..., stock_pkg=...)` 复用已解码的 `stock_pkg`，新增流式补丁校验与应用路径 `load_patch_stream()` / `apply_patch_stream()` 供 `run_build()` 与 `run_verify()` 使用，减少 99 MB 原厂包重复哈希（问题 7；不改动受 `source-manifest.json` 保护的 `refs/z8-card-wav` 源码，也不破坏其对象私有状态，通过清理我们自有生命周期对象将峰值 RSS 从 1,748 MB 压至 850 MB 以下）。
   - `controller.check_input()` 先按 `manifest.stock.size` 短路拒绝错误大小文件并捕获 `OSError`（问题 8）。
   - 为 `release.run_build()` 增加可选进度回调 `on_step` 替代 GUI 对全局 `sys.stdout/stderr` 的劫持，在失败卡片中展示 `verification.json` 里的具体失败原因，并将复制 `FENESTRA` 纳入步骤进度（问题 9）。
   - 修复 `app.py` 关闭确认弹窗期间的模态弹窗竞态、修正关闭确认文案，并在 `__main__.py` 启动报错中增加 Windows 原生 `MessageBoxW` 兜底（问题 10）。
   - 在 `run_build()` 中禁止输出路径覆盖 `stock`、`patch` 或 `manifest` 输入文件；将 `_atomic_write_bytes()` 改为随机唯一临时文件名并在替换前执行 `fsync`（问题 11）。
   - 统一重复硬编码：修复 `compose.py:560` 输出文件名硬编码、`release.py:1406` 版本硬编码、`app.py` 第一步拖放提示硬编码，将 GUI 名称/版本/图标/8 份许可清单集中定义在 `z8aio_gui` 并由 `resources.py`、`scripts/build_gui_data.py` 与 `scripts/build_gui_exe.ps1` 共同读取（问题 12）。
3. 第三批次（低风险清理与本地可验证收尾）：
   - 清理 `release.py` 死函数 `_record_len`、统一 `_apply_records`、修正 v1 遗留变量名和过时注释、给 `_gram_index()` 增加短输入检查（问题 14）。
   - `resources.load_resources()` 补齐 SVG 图标存在性检查；去除 `__main__.py` 启动时重复的 `apply_palette()` 调用；源码模式下 `exe_dir()` 不再落入 `src/z8aio_gui`；`build_gui_exe.ps1` 默认清理 `%TEMP%\z8modfusion-gui-build` 并提供 `-KeepStage` 开关（问题 15）。
   - `pcnnp.py` 长度字段解包与注释从 32 位改为 64 位（`<Q`），显式校验 `Z8M1` 魔数、头内长度与双 CRC-32，`image` 侧越界判断统一按 `spec.offset + spec.total`（问题 16）。
   - `controller.py` 修复 `_force_remove()` 修改 `out_dir` 父目录权限的问题、`inspect_out()` 感知不可读子目录、以及 `isinstance(size, bool)` 检查（问题 17）。
   - 在 `docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md` 注明 `first_dropped_path` 已移除；修复 `src/z8aio/envelope.py` 与 `tests/test_compose.py` 的 9 项 Ruff 告警；在 `App.closeEvent` 断开 `colorSchemeChanged` 信号（问题 18、22）。
   - 本地重测 `04.06.p1` 补丁对 C 3.11 stock MAIN 的 12/8 字节级 gram 残留并回填 `docs/release-assets.md` 与 `docs/release-notes-v04.06.p1-draft.md`（问题 20 中可在本地代码侧完成的子项）。
   - 全部代码修复与测试通过后，在 Windows 侧重跑 `scripts/build_gui_data.py` 与 `scripts/build_gui_exe.ps1 -Mode onefile`，核实 `z8aio_gui.build` 仅编译 4 个 `z8aio` 模块，在隔离干净环境中跑通 `--verify-bundle --stock`，并更新 `docs/analysis/gui-exe-build.md` 与 `build/gui/SHA256SUMS.txt`。

### 非目标与明确延后项

1. 暂时不改动 GUI 帮助页面内容（用户 2026-12-12 明确指示后续单独重构）：
   - `src/z8aio_gui/app.py` 中的 `UPSTREAM_ROWS`、`help_html()`、`HelpWindow` 保持原样，不改动其文案、表格、副标题、许可列表展示或内部 `Z_8_0311.bin` 字样。
   - 评审报告问题 2（帮助页补齐 `expeed7-models` 署名、厂方派生说明、未上机验证声明、第三方固件风险提示，以及将 Primer Octicons MIT 许可文件加入 `resources.licenses`）整体延后至后续帮助页单独重构任务，在 `docs/release-assets.md` 与 `docs/review/2026-12-12-comprehensive-review.md` 的后续待办中保持记录。
2. 沿用现有 GUI 发布文件名 `z8-modfusion-gui-v0.0.1-win64.exe` 与程序版本号 `v0.0.1`（问题 21 不改名）。
3. 不改变任何固件冻结产物：`04.06.p1` 的合成 MAIN（`1c0e9760…`）、预编译补丁（`46bf5add…`）、升级包（`2d923ca9…`）、Build ID（`0x7F71DFF6`）、补丁文件格式（`Z8MODPT1`）和清单格式（`z8-modfusion-release/v2`）全部逐字节不变。
4. 不执行对外发布动作：不创建 GitHub Release、不打 tag、不推送代码，不执行真机刷写验证，不处理 `expeed7-models` 法律授权谈判，不推送 `z8-qemu` 子模块（问题 20 其余三项人工门禁保持为发布前待办）。
5. GUI 完成弹窗（`COMPLETION_TEXT`）沿用原有决策不加刷写风险提示，但可以统一说明拷卡时需复制升级包和 `FENESTRA` 文件夹（`verification.json` 可留存电脑核查，拷上卡亦无害）。

### 反目标

1. 改动 `04.06.p1` 任何固件字节、补丁字节或清单冻结哈希。
2. 改动 GUI 帮助页面（`UPSTREAM_ROWS`、`help_html()`、`HelpWindow`）或其显示的 8 份许可文本内容。
3. 破坏既有 CLI 参数、退出码（0 / 1 / 2）或 `z8aio.release` 公开函数（`load_manifest`、`parse_patch`、`render_patch`、`serialize_patch`、`apply_patch`、`build_package`、`run_build`、`run_verify`、`build_kit`）的既有调用兼容性。
4. 在 `z8aio_gui` 或用户侧 `release.py` 运行路径中引入 `numpy` 或任何新的第三方运行时依赖。
5. 未经 Windows 干净环境 `--verify-bundle --stock` 复验就在文档中记录新版 exe 哈希。

## 3. 技术路线对比

- 方案 A（已选定，向后兼容的演进修复）：在保持 `parse_patch()` 字典接口与 CLI 契约完全兼容的前提下，为 `release.py` 增加紧凑二进制记录流路径（`load_patch_stream` / `apply_patch_stream`）、`stock_pkg` 复用路径（`envelope.repack_package` / `build_package(..., stock_pkg=...)`）和可选 `on_step` 进度回调；在 `scripts/build_gui_data.py` 提供统一的 Windows 打包前校验与精确暂存逻辑，供 `scripts/build_gui_exe.ps1` 直接调用。优点是一次性解决全部 1.75 GB 内存峰值、线程全局流劫持和 SSOT 重复问题；代价是 `release.py` 改动面中等，需要补充完备的流式与边界测试。
- 方案 B（未采纳，最小改动保守方案）：仅复用 `stock_pkg` 而不引入流式补丁路径，保留 `controller.py` 的全局标准流捕获。虽改动更小，但会留下约 1.3 GB 峰值内存和工作线程改写全局 `sys.stdout/stderr` 的隐患。
- 方案 C（未采纳，拆分 `src/z8aio/release.py` 为多模块）：会改变 `KIT_SRC_MODULES` 与 `tests/test_release_tool.py` 的导入路径，超出评审修复范围且引入无关回归风险。

## 4. 分模块详细设计

### 4.1 共享元数据与单一事实来源（问题 12、15）

1. `src/z8aio_gui/__init__.py` 作为 GUI 元数据的唯一定义源，集中导出：
   - `APP_NAME = "Z8 ModFusion"`
   - `APP_AUTHOR = "GoldJohnKing"`
   - `APP_VERSION = "v0.0.1"`
   - `APP_FILE_VERSION = "0.0.1.0"`（供 Nuitka `--file-version` / `--product-version`）
   - `EXE_NAME = f"z8-modfusion-gui-{APP_VERSION}-win64.exe"`
   - `REPO_URL = "https://github.com/GoldJohnKing/z8-modfusion"`
   - `FENESTRA_FILES = ("STARTUP-Z8.0", "filmsim.wlm", "livephoto.wlm", "lut.wlm", "portrait.wlm", "slotcard.wlm")`
   - `ICON_FILES = ("github.svg", "help.svg")`
   - `LICENSE_SOURCES: tuple[tuple[str, str], ...]`（保持现有 8 份许可路径到暂存文件名的有序映射不变，不增删帮助页内容）
   - `LICENSE_NAMES: tuple[str, ...] = tuple(staged for _rel, staged in LICENSE_SOURCES)`
2. `src/z8aio_gui/resources.py`：
   - 直接从 `.` 导入 `FENESTRA_FILES`、`ICON_FILES`、`LICENSE_NAMES`，不再本地重定义 `LICENSE_NAMES`。
   - `load_resources()` 的必需文件检查清单补入 `*(root / name for name in ICON_FILES)`；缺少 `github.svg` 或 `help.svg` 时同样抛出 `ResourceError`。
   - `exe_dir(argv0: str | None = None) -> Path`：保留显式传入 `argv0` 或编译态（`"__compiled__" in globals()`）时按 `Path(raw).resolve().parent` 解析的行为；在源码运行且未显式传 `argv0`、并且 `Path(raw).resolve()` 位于 `src/z8aio_gui` 目录内时，回落到仓库根目录 `Path(__file__).resolve().parents[2]`，避免源码调试在 `src/z8aio_gui/` 下写出 `out/`。
3. `src/z8aio/compose.py:560`：输出包路径改为 `out_dir / f"Z_8_AIO_{version.replace('.', '')}.bin"`（默认 `04.06.p1` 仍为 `Z_8_AIO_0406p1.bin`）。
4. `src/z8aio/release.py:1406`：`_kit_readme(m)` 中的硬编码 `04.06.p1` 改为 `{m.version}`。
5. `src/z8aio/release.py` 新增 `verify_cardwav_vendor(cardwav_dir: Path) -> None` 公开辅助函数，封装对照 `source-manifest.json` 校验 `KIT_CARDWAV_FILES` 哈希的逻辑，由 `build_kit()` 和 GUI 打包暂存流程共同调用。

### 4.2 打包暂存与构建脚本收紧（问题 3、12、15）

1. 在 `scripts/build_gui_data.py` 中复用 `z8aio_gui` 导出的 `FENESTRA_FILES`、`ICON_FILES`、`LICENSE_SOURCES`，并新增函数 `prepare_nuitka_stage(repo_root: Path, data_dir: Path, stage_dir: Path) -> dict`（同时提供 CLI 参数 `--prepare-stage <stage_dir> --data-dir <data_dir>`，执行成功后向 stdout 打印单行 JSON 元数据）：
   - 校验 `$data_dir` 完整且未过期：
     - `data_dir / "release-manifest.json"` 存在且与 `repo_root / "release-manifest.json"` 逐字节一致；
     - `data_dir / manifest.patch.filename` 存在且大小与 SHA-256 等于清单值；
     - `data_dir / "FENESTRA"` 含全部 6 个 `FENESTRA_FILES` 且逐一匹配 `FENESTRA_EXPECTED`；
     - `data_dir / "licenses"` 含全部 8 份 `LICENSE_SOURCES` 文件且与仓库源文件逐字节一致；
     - `data_dir` 含 `ICON_FILES` 且与 `repo_root / "assets"` 源文件逐字节一致；
     - `repo_root / "assets" / "app.ico"` 存在。
   - 调用 `z8aio.release.verify_cardwav_vendor(repo_root / "refs" / "z8-card-wav")` 逐文件核验 `KIT_CARDWAV_FILES` 哈希。
   - 精确复制以下内容到 `stage_dir`（跳过 `__pycache__`）：
     - `src/z8aio/<name>`，仅限 `z8aio.release.KIT_SRC_MODULES` 的 4 个文件（`__init__.py`、`identity.py`、`envelope.py`、`release.py`）；
     - `src/z8aio_gui/*.py` 全部源码文件；
     - `refs/z8-card-wav/<name>`，仅限 `z8aio.release.KIT_CARDWAV_FILES`；
     - `assets/app.ico` 到 `stage_dir/assets/app.ico`；
     - `data_dir` 到 `stage_dir/z8aio_gui_data`。
   - 返回包含 `app_name`、`app_author`、`app_version`、`file_version`、`exe_name` 的元数据字典。
2. 修改 `scripts/build_gui_exe.ps1`（保持 UTF-8 BOM）：
   - 新增开关参数 `[switch]$KeepStage`（默认关闭）。
   - 执行顺序：先用 `vswhere` 检测 MSVC（缺失直接失败）→ 创建 `$stage` 并复制 `tools-src/gui-build/pyproject.toml` 和 `uv.lock` → 运行 `uv sync --locked --project $project` 并校验 `PySide6` → 调用 `uv run --project $project python "$RepoRoot\scripts\build_gui_data.py" --repo-root "$RepoRoot" --data-dir "$DataDir" --prepare-stage "$stage"` 解析返回的 JSON 取得 `$ExeName`、公司名、产品名和版本号 → 执行 Nuitka 编译（此时 `$stage\src\z8aio` 中只存在 4 个模块，彻底杜绝 24 个开发模块编入）→ 取回产物并打印大小和 SHA-256 → 在 `finally` 中若未指定 `-KeepStage` 则删除 `$stage`。

### 4.3 `src/z8aio/envelope.py` 与 `src/z8aio/release.py` 安全、性能与异常处理（问题 5、6、7、9、11、14）

1. `src/z8aio/envelope.py`：
   - 新增 `repack_package(main: bytes, package: object, version: str = DEFAULT_VERSION) -> bytes`：接收已解析的 `z8cardwav.envelope.Package` 实例，校验 `len(main) > 81_807_709`，计算 EG CRC16 尾并调用 `z8stack.pack(package, eg, name)`。
   - 保留既有 `repack(main: bytes, stock_package: bytes, version: str = DEFAULT_VERSION) -> bytes`，内部构造 `z8env.Package(stock_package)` 后委托给 `repack_package()`，保持完全向后兼容。
   - 清理 `envelope.py:32` 的 2 项 Ruff 告警（拆行导入、删除无效 `noqa: PLC0415`）。
2. `src/z8aio/release.py` 补丁解析与流式应用：
   - 抽取 `_parse_patch_raw(blob: bytes) -> tuple[dict, bytes, int]`：
     - 校验魔数 `Z8MODPT1`、头长与 JSON 对象；
     - 强制 `record_count` 存在且为非负整数（排除 `bool`）；
     - 修正解压上限逻辑：先 `stream = decompressor.decompress(payload, _MAX_PATCH_STREAM + 1)`，若 `len(stream) > _MAX_PATCH_STREAM or decompressor.unconsumed_tail` 立即抛出 `PatchError("patch payload exceeds size limit")`；再执行 `tail = decompressor.flush()` 并再次检查 `len(stream) + len(tail) > _MAX_PATCH_STREAM`，最后检查 `decompressor.eof` 与 `decompressor.unused_data`。
   - `_decode_varuint(data: bytes | memoryview, pos: int) -> tuple[int, int]`：循环中限制最大位移（`if shift > 63: raise PatchError("varuint overflow in record stream")`）。
   - 新增 `@dataclass(frozen=True) class PatchStream: header: dict; stream: bytes; record_count: int`，以及流式解码迭代器 `_iter_record_stream(stream: bytes)`（基于 `memoryview(stream)` 按序产出 `(op, dst, src, length, data_view)`，零 hex 编解码、零百万级字典分配）。
   - `parse_patch(blob: bytes) -> dict` 复用 `_parse_patch_raw` 与 `_iter_record_stream`，返回与既有完全一致的字典结构，兼容所有既有调用与测试。
   - 新增 `load_patch_stream(path: Path, manifest: Manifest, log: CheckLog) -> PatchStream` 与 `apply_patch_stream(patch: PatchStream, stock_main: bytes, manifest: Manifest, log: CheckLog) -> bytes`：
     - `load_patch_stream` 复用与 `load_patch` 相同的交叉核对 helper（存在、大小、SHA-256、schema、version、build_id、stock_main、target_main、record_count），但不把 204 万条记录展开为字典列表。
     - `apply_patch_stream` 在单次流式扫描中逐条校验全部不变量（`dst` 升序不重叠、长度大于 0、`copy` 源不越界、目标不越界、不跨越 `stock_len` 边界、追加区无间隙全覆盖、记录总数等于 `record_count`），直接写入本地 `out = bytearray(stock_main) + bytearray(target_len - stock_len)`，全部校验与 `target_main.sha256` 通过后才返回 `bytes(out)`，任一失败即抛 `ReleaseError` 不产出半成品。
     - 既有 `load_patch()` 与 `apply_patch()` 保持原签名和语义不变，供测试或直接调用方使用。
3. `src/z8aio/release.py` 封包复用、输入保护与异常处理：
   - `build_package(main: bytes, stock: bytes, manifest: Manifest, log: CheckLog, *, stock_pkg: object | None = None) -> bytes`：当调用方传入已解码的 `stock_pkg` 时，直接调 `envelope.repack_package(main, stock_pkg, version=manifest.version)` 并复用该 `stock_pkg` 执行 `verify_package_bytes()`；未传入时自动构造一次 `z8env.Package(stock)` 供重封和读回共用（从 2 次降为 1 次）。
   - `load_manifest()`：捕获读取文件的 `OSError` 并包装为 `ManifestError`。
   - `_observed()`：捕获 `OSError`，在文件不可读时返回 `{"path": str(path), "size": None, "sha256": None, "error": str(exc)}`（不抛未捕获异常）。
   - `load_stock()`、`load_patch()`、`load_patch_stream()`、`run_verify()`：捕获 `stat()` / `read_bytes()` 的 `OSError`，记录对应 `FAIL` 检查项并抛出 `ReleaseError`。
   - `run_build()` 新增可选关键字参数 `on_step: Callable[[int, int, str], None] | None = None`（默认 `None`，CLI 输出格式保持逐行不变；有回调时在每个 `[n/6]` 阶段同步调用 `on_step(step_index, 6, step_key)`，其中 `step_key` 依次为 `"manifest"`、`"stock"`、`"extract"`、`"patch"`、`"repack"`、`"verify"`）。
   - `run_build()` 写盘与防误覆改进：
     - 不在进入 `load_stock` 前对 99 MB 原厂包重复预算哈希；改在 `load_stock` / `load_patch_stream` 读完后直接用已算出的大小与 SHA-256 填充 `inputs` 字典（若输入失败无法读出再回退 `_observed`）。
     - `run_build()` 使用 `load_patch_stream()` + `apply_patch_stream()`，在各阶段完成后及时释放不再需要的 `stock_raw`、`stock_main` 与 `patch_stream` 引用（设计裁决：不修改上游 vendored `z8cardwav` 源码，也不删除 `Package` 实例属性），再把 `stock_pkg` 传入 `build_package(..., stock_pkg=stock_pkg)`。
     - 在写入 `out_path` 前校验 `out_path.resolve()` 不等于 `Path(stock).resolve()`、`Path(patch).resolve()`、`m.path.resolve()`；相等时记录 `log.fail("output.collision", ...)` 并抛出 `ReleaseError`，即使传 `--force` 也不允许覆盖输入文件。
     - 将成功路径的 `write_report()` 移出 `try ... except ReleaseError:` 之外（`run_build` 与 `run_verify` 两处均改）；若校验成功但写报告失败，打印报告写盘错误并返回退出码 2，不再误入 `except ReleaseError` 写入虚假的 `FAIL` 报告。
   - `_atomic_write_bytes(path: Path, data: bytes, *, attempts: int = 3, expected_sha256: str | None = None) -> None`：
     - 使用 `tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False)` 生成唯一临时文件；
     - 写入后调用 `handle.flush()` 与 `os.fsync(handle.fileno())`；
     - 复用调用方已知的 `expected_sha256`（未提供时再对内存 `data` 计算）与 `sha256_file(tmp)` 比对。
   - 清理 `release.py` 杂项：删除死函数 `_record_len`；把第 154 行 `main = _require_file_section(payload, "patch", path)` 改为 `patch = ...`；更新第 522、558、563 行过时 v1 注释/消息；修正 `_apply_records` 文档注释（注明供 `render_patch` 自检使用）；在 `_gram_index()` 入口对 `len(stock) < MIN_STOCK_MATCH` 抛出 `PatchError`。

### 4.4 `src/z8aio_gui` 控制器、界面与入口加固（问题 4、8、9、10、15、17、22）

1. `src/z8aio_gui/controller.py`：
   - `STEP_LABELS` 改用结构化步骤键映射（7 步，包含 `FENESTRA` 写入），不再依赖解析 `[n/6]` 文本前缀：
     - `"manifest": "读取清单"`
     - `"stock": "校验原厂包"`
     - `"extract": "提取原厂 MAIN"`
     - `"patch": "应用预编译补丁"`
     - `"repack": "重封升级包"`
     - `"verify": "读回校验"`
     - `"fenestra": "写入 FENESTRA 卡文件"`
   - `check_input(path: Path, manifest: Manifest) -> InputStatus`：
     - 保持目录与缺失文件分支；
     - 用 `try ... except OSError as exc:` 包裹 `stat()` 与 `sha256_file()`，读取失败时返回 `InputStatus(path=path, name=path.name, size=0, sha256="", expected_sha256=expected, matches=False, message=f"无法读取文件：{exc}")`；
     - 在计算哈希前先检查 `size != manifest.stock.size`，不匹配时立即返回 `InputStatus(path=path, name=path.name, size=size, sha256="", expected_sha256=expected, matches=False, message=f"文件大小不匹配（应为 {manifest.stock.size:,} 字节）")`，避免对大文件计算全量哈希；
     - 大小一致时再算 SHA-256 并返回「SHA-256 与期望值一致」或「SHA-256 不匹配」。
   - `inspect_out(out_dir: Path) -> OutState`：使用 `os.walk(out_dir, onerror=...)` 递归统计文件数，遇到不可读子目录时不静默当作空目录（记录 `unreadable_dirs: int = 0` 字段或计入状态提示）。
   - `delete_out(out_dir: Path)` 中的 `_force_remove`：传入 `out_dir_resolved`，仅当 `candidate != out_dir_resolved.parent` 时调用 `os.chmod(candidate, 0o700)`，绝不修改 `out_dir` 父目录权限。
   - `write_fenestra(dest: Path, src: Path)`：在重命名前若 `dest.exists()` 则抛出明确 `FileExistsError(f"目标目录已存在：{dest}")`，防止半途异常残留。
   - `generate()`：
     - 直接向 `run_build(..., on_step=...)` 传递进度回调，不再修改全局 `sys.stdout` / `sys.stderr`（删除 `_StreamCollector` 与 `_step_label`）；
     - 校验 `verification.json` 字段时增加 `not isinstance(size, bool)` 排除布尔值；
     - 当 `exit_code == 1` 或报告不为 `PASS` 时，从 `verification.json` 的 `checks` 列表提取首个 `status == "FAIL"` 条目，按常见检查项 id 映射为中文简明原因（如原厂包哈希不符、磁盘写入失败、输出文件被占用等），拼接在「生成失败」提示中（仍保留 `out/verification.json` 路径供排错）；
     - `run_build` 返回 0 且报告校验通过后，触发 `"fenestra"` 进度回调并执行 `write_fenestra(out_dir / "FENESTRA", resources.fenestra_dir)`；用 `try ... except OSError as exc:` 捕获写入失败，失败时删除 `out_dir` 中已写入的半成品（`manifest.output.filename` 与 `verification.json`，以及空的 `out_dir`），返回 `GenerationResult(exit_code=2, steps=steps, result="ERROR", output_name=None, output_size=None, output_sha256=None, expected_sha256=expected, message=f"写入 FENESTRA 卡文件失败：{exc}")`。
2. `src/z8aio_gui/app.py`（严格不改动 `UPSTREAM_ROWS`、`help_html()`、`HelpWindow`）：
   - 第一步拖放提示文本由 `f"或把 {self._resources.manifest.stock.filename} 拖进窗口"` 派生（保留模块常量 `DROP_HINT` 或函数供兼容）。
   - `COMPLETION_TEXT` 保持简洁且不含刷写风险提示，明确指出拷贝 `out` 中的升级包和 `FENESTRA` 文件夹到存储卡根目录（说明卡上只保留这一个 `.bin` 文件，`verification.json` 可留存电脑核查）。
   - `CLOSE_CONFIRM_TEXT` 改为准确表述：`"正在生成，确定现在关闭窗口？\n关闭后程序会在后台等当前写入安全结束再退出；下次生成前会重新清理 out 文件夹。"`
   - 增加 `self._confirming_close = False` 标志：在 `closeEvent` 弹出确认框前置为 `True`，关闭确认框后恢复为 `False`；若期间后台任务恰好完成，`_on_generated()` 暂存待展示结果，如果用户点了「否」留下窗口再立即展示结果与完成弹窗，如果用户点了「是」关闭窗口则直接丢弃弹窗并退出，彻底消除双模态弹窗竞态。
   - 在 `closeEvent` 接受关闭时安全断开 `QApplication.styleHints().colorSchemeChanged` 信号连接。
3. `src/z8aio_gui/__main__.py`：
   - `_startup_failed()` 在 `PySide6` 弹窗失败后，对 `sys.platform == "win32"` 增加 `ctypes.windll.user32.MessageBoxW(0, text, "程序无法启动", 0x10)` 原生弹窗兜底。
   - 移除 `main()` 第 148 行多余的 `theme.apply_palette(...)` 调用（由紧随其后的 `app.App.__init__` 统一完成）。
   - `_verify_bundle()` 在 `--stock` 端到端自检中额外断言 `scratch / "FENESTRA"` 下 6 个卡文件均存在。

### 4.5 `src/z8aio/pcnnp.py` 加固（问题 16）

1. 记录头长度字段 `+0x18`、`+0x20`、`+0x28` 改用 `struct.unpack_from("<Q", hdr, ...)` 读取，并同步修正 `pcnnp.py` 与 `docs/analysis/pcnnp-r17.md` 中 `LE32` 为 `LE64` 的表述（`docs/superpowers/specs/2026-12-11-pcnnp-models-design.md` 顶栏已声明为历史时间点设计记录，以代码与 `docs/analysis/pcnnp-r17.md` 为准，保持原文不回改）。
2. `derive_pcnnp()` 读取模型文件后，在切片 `raw[0x40:]` 前显式校验：
   - `raw[:4] == b"Z8M1"`；
   - 头内 body 长度字段 `struct.unpack_from("<I", raw, 0x10)[0] == spec.body`；
   - 头内 body CRC-32（`+0x14`）等于 `zlib.crc32(raw[0x40:]) & 0xFFFFFFFF`；
   - 头内 header CRC-32（`+0x3C`）等于 `zlib.crc32(raw[:0x3C]) & 0xFFFFFFFF`。
3. 越界检查统一为 `spec.offset + spec.total > len(stock) or spec.offset + spec.total > len(image)`。
4. 补充对应单元测试覆盖非法 `Z8M1` 魔数、错误头长度字段与损坏 `Z8M1` CRC-32。

### 4.6 文档修正与本地残留测量（问题 1、13、18、20）

1. `README.md`：
   - 「普通用户从这里开始」优先介绍 Windows 独立图形界面程序（下载 `z8-modfusion-gui-v0.0.1-win64.exe`、核对 `SHA256SUMS.txt`、自备 `Z_8_0311.bin`、双击运行生成），并并列说明 Linux/macOS 或命令行用户使用套件；
   - 「用户流程与开发流程」补充 GUI 流程线；
   - 「许可证」补入 `src/z8aio_gui`（AGPL-3.0）、PySide6/Qt（LGPLv3）和 Primer Octicons SVG 图标（MIT）；
   - 「文档导航」补入 `docs/analysis/gui-exe-build.md` 与 `docs/review/2026-12-12-comprehensive-review.md`；
   - 「English summary」同步补入 Windows standalone GUI exe。
2. `docs/release-user-guide.md`：
   - 第 18 行补齐 RdWing 署名；
   - 调整章节顺序：把「取得原厂 `Z_8_0311.bin`（含 C 3.11 下线说明）」与「对照 `SHA256SUMS.txt` 校验所下载资产（exe 或套件）」作为 GUI 与命令行用户的共同前置步骤，再分叉为「方式一：Windows 图形界面程序（跳过命令行步骤）」与「方式二：命令行生成套件」；
   - 统一 `verification.json` 说明：拷贝 `Z_8_AIO_0406p1.bin` 和 `FENESTRA` 文件夹到存储卡根目录，`verification.json` 留在电脑查看即可（一起拷入卡内也无害）。
3. `docs/release-assets.md`：
   - 第 38 行补齐 GUI 内嵌组件清单（`src/z8aio` 的 4 个用户侧模块与 `refs/z8-card-wav` 封包代码及 `resources/input.json`）；
   - 第 171 到 188 行统一套件目录命名为 `build/z8-modfusion-kit-v04.06.p1` 后再压缩，使解压后的顶层目录名与 `docs/release-user-guide.md` 完全一致；
   - 实测并回填 `04.06.p1` 补丁对 C 3.11 stock MAIN 的 12 字节与 8 字节 gram 残留数据，将第四节第 8 条由「发布前须重测」更新为实测结果；
   - 在第四节补充记录「GUI 帮助页重构（含模型署名/风险声明与 Octicons MIT 许可展示）待独立任务完成」。
4. `docs/release-notes-v04.06.p1-draft.md`：补入 `z8-modfusion-gui-v0.0.1-win64.exe` 资产条目与用法指引，同步更新 12/8 字节残留测量状态。
5. `docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md:15`：加注 `first_dropped_path` 已在后续清理中移除。
6. `docs/analysis/gui-exe-build.md`：在第三批次完成最终重编与隔离自检后，更新构建日期、产物大小、SHA-256、standalone 文件数与仅编译 4 个 `z8aio` 模块的核对结果。
7. 清理 `tests/test_compose.py` 的 7 项 Ruff 告警（连同 `envelope.py` 的 2 项，实现全部改动文件 `ruff check` 零告警）。

## 5. 验证与验收标准

1. 静态检查：`git diff --name-only 9de31778..HEAD -- '*.py' | xargs uv run ruff check` 零告警。
2. 单元测试与慢速集成测试：
   - WSL：`uv run pytest tests/test_pcnnp.py tests/test_identity.py tests/test_compose.py tests/test_release_tool.py tests/test_gui_data.py tests/test_gui_controller.py -q` 全过，且所有新增回归测试覆盖问题 1 到 18 的每一项边界。
   - 内存与耗时复测（设计裁决）：在独立 Python 子进程中用同一只读测量脚本对比修复前后（基线 `d3744fa` 实测 1,748 MB），硬性验收条件为：`run_build()` 全程仅构造 `z8cardwav.envelope.Package` 1 次（原 3 次）、流式补丁路径不生成 204 万条 dict/hex 记录、峰值 RSS 降至 850 MB 以下（降幅超 50%，不修改上游 vendored `z8cardwav` 也不删其对象属性）；复测得到的内存与耗时数据记入 `docs/analysis/gui-exe-build.md`。
   - Windows：`QT_QPA_PLATFORM=offscreen` 下 `tests/test_gui_app.py` 全部通过（保留 offscreen 无字体库的 1 项预期跳过）。
3. 冻结产物不变性：`build/aio/main.main`、`build/aio/Z_8_AIO_0406p1.patch`、`build/aio/Z_8_AIO_0406p1.bin`、`release-manifest.json` 哈希全部保持不变；`help_html()` 渲染结果逐字符不变。
4. 独立 Windows exe 最终验收：
   - 使用新 `scripts/build_gui_exe.ps1 -Mode onefile -KeepStage`（核对构建目录后清理）及 `-Mode onefile` 分别验证：确认 `z8aio_gui.build` 中仅存在 `z8aio` 的 4 个模块（无 `compose`/`pcnnp`/`smoke`/`audit`/`harvest`），确认不带 `-KeepStage` 时临时构建目录自动清理。
   - 在裁剪 `PATH` 的隔离 Windows 临时目录中运行新版 exe 的 `--verify-bundle <report> --stock <Z_8_0311.bin>`，确认退出码 0、四项全 PASS、生成包哈希等于 `2d923ca9…`、且 `FENESTRA` 6 文件齐全。

## 6. 留给实施计划与实现者的细节

1. `apply_patch_stream()` 与 `apply_patch()` 共享校验逻辑的具体内部函数划分。
2. `controller.generate()` 从 `verification.json` 失败检查项 id 到中文错误提示的完整映射表文案。
3. 12/8 字节 gram 残留测量脚本的临时执行方式（可在 `/tmp/opencode/` 运行一次性的只读 Python 脚本，无需向仓库引入一次性脚本）。
4. 每个批次拆分为独立可提交、可单测的原子任务及提交粒度（在 `writing-plans` 阶段细化）。
