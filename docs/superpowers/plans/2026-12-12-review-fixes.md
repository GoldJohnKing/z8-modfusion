# 2026-12-12 全面评审三批次修复 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按方案 A 修复 `docs/review/2026-12-12-comprehensive-review.md` 的全部三个批次（问题 1、3 到 18、20 本地残留重测、22），保持 GUI 帮助页面与 `04.06.p1` 冻结产物逐字节不变，并完成 Windows exe 重编与干净环境复验。

**Architecture:** 先加固底层 `z8aio.envelope`、`z8aio.release`、`z8aio.pcnnp` 与 `z8aio.compose`（引入流式补丁应用、`stock_pkg` 复用、可选 `on_step` 进度回调与完整异常边界），再以 `z8aio_gui` 为元数据单一来源收紧暂存与 Nuitka 构建脚本，接着改造 GUI 控制器与窗口状态机消除半成品与竞态，最后补齐用户文档、重测 12/8 字节残留并在 Windows 侧重编和隔离验证 exe。

**Tech Stack:** Python 3.12+（WSL 主环境 `uv`、Windows 构建环境 `tools-src/gui-build/` 的 CPython 3.13 + PySide6-Essentials 6.12.1 + Nuitka 4.4.2）、pytest 9.2、ruff 0.17、PowerShell 5.1（UTF-8 BOM）。

**Spec:** `docs/superpowers/specs/2026-12-12-review-fixes-design.md`

## Global Constraints

- 冻结产物与契约不变：`04.06.p1` 合成 MAIN（81,856,277 B，`1c0e9760ae44a69f71f455ad72ebd5fc391bf2b28ef35fd6ea2911d1bf1bb831`）、预编译补丁 `Z_8_AIO_0406p1.patch`（7,499,991 B，`46bf5addf00d11ba1c9697b833870f766b6c67b4003ab97fedeb6e2d3bb163c7`）、升级包 `Z_8_AIO_0406p1.bin`（99,099,685 B，`2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`）、原厂包 `Z_8_0311.bin`（99,051,117 B，`d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`）、Build ID `0x7F71DFF6`、补丁格式 `Z8MODPT1`、清单格式 `z8-modfusion-release/v2` 与 CLI 退出码（0/1/2）全部保持不变。
- GUI 帮助页面完全不动：`src/z8aio_gui/app.py` 中的 `UPSTREAM_ROWS`、`help_html()`、`HelpWindow` 与 8 份内嵌许可文件内容不得更改（问题 2 明确延后至独立重构任务）。
- GUI 命名保持 `z8-modfusion-gui-v0.0.1-win64.exe`（`APP_VERSION = "v0.0.1"`）；完成弹窗不加刷写风险提示。
- 不修改上游子模块（尤其 `refs/z8-card-wav` 受 `source-manifest.json` 哈希校验，也不删除其 `Package` 实例属性）；用户侧代码不引入 `numpy` 或新第三方依赖。
- PowerShell 规则：`scripts/build_gui_exe.ps1` 保持 UTF-8 BOM；执行多条 PowerShell 命令须先写 `.ps1` 再用 `-File` 执行；不在项目目录和临时目录外安装任何内容。
- 工作区里与本计划无关的未跟踪文件（如 `docs/analysis/fenestra-c311-source-gap.md`、`target`）一律不触碰、不暂存、不删除；只提交本计划明确修改的文件。
- 不创建 GitHub Release、不打 tag、不推送代码、不执行真机刷写。

## Review Focus

1. 补丁解压边界与流式校验一致性：流式 `apply_patch_stream()` 必须与既有 `apply_patch()` 拒绝完全相同的非法记录（越界、重叠、跨越 `stock_len`、追加区空洞、`record_count` 不符、zlib 压缩炸弹、超长 varuint），不得因优化跳过任何不变量。对应测试归属 Task 1。
2. 写盘与报告异常交错：升级包写盘成功但 `verification.json` 写入失败时，不得误入 `except ReleaseError` 覆盖出 `"result": "FAIL"` 的矛盾报告；`out_path` 与输入文件重合时即使带 `--force` 也不得覆盖原厂包。对应测试归属 Task 2。
3. 打包白名单防回退与数据防过期：若仓库根目录更新了 `release-manifest.json` 而未重跑 `build_gui_data.py`，打包暂存必须直接失败；暂存目录的 `src/z8aio/` 只能含 4 个模块，绝不能出现 `compose.py`、`pcnnp.py` 或 `audit/`。对应测试归属 Task 4 与 Task 8。
4. GUI `write_fenestra()` 失败回滚与大文件防卡顿：`write_fenestra()` 抛 `OSError` 后 `out/` 内不得残留 `Z_8_AIO_0406p1.bin` 或 `"result": "PASS"` 的 `verification.json`；拖入错误大小文件必须在不调用 `sha256_file` 的情况下立即拒绝。对应测试归属 Task 5。
5. 关闭确认框期间的模态竞态与帮助页不变性：后台生成在关闭确认弹窗打开期间完成时，点「否」必须正常显示一次结果，点「是」必须静默退出不弹完成框；`help_html()` 渲染结果与修改前保持一致。对应测试归属 Task 6。

## File Structure

- `src/z8aio/envelope.py`：新增 `repack_package()` 复用已解包的 `Package`，清理 Ruff 告警。
- `src/z8aio/release.py`：安全解压与 varuint 限制、流式补丁接口、`stock_pkg` 复用、`on_step` 进度回调、输入防覆与 `OSError`/报告异常修正、`verify_cardwav_vendor()` 提取、死代码与过时文案清理。
- `src/z8aio/pcnnp.py`：`<Q` 64 位字段读取、`Z8M1` 头魔数/长度/双 CRC-32 校验、`image` 侧 `total` 边界检查。
- `src/z8aio/compose.py`：输出升级包文件名从 `version` 派生。
- `src/z8aio_gui/__init__.py`：集中定义 GUI 名称、版本、图标与 8 份许可映射常量。
- `src/z8aio_gui/resources.py`：复用共享常量、补齐图标存在性校验、修正源码模式 `exe_dir()`。
- `scripts/build_gui_data.py`：复用共享常量，新增 `prepare_nuitka_stage()` 负责打包前全量一致性校验与最小白名单暂存。
- `scripts/build_gui_exe.ps1`：改为调用 `build_gui_data.py --prepare-stage` 读元数据并暂存，默认清理临时目录（支持 `-KeepStage`）。
- `src/z8aio_gui/controller.py`：7 步结构化回调替代 `sys.stdout/stderr` 劫持、大文件大小短路与 `OSError` 捕获、`write_fenestra` 失败清理、`verification.json` 失败原因提取、`_force_remove`/`inspect_out`/`bool` 修复。
- `src/z8aio_gui/app.py`：动态拖放提示、修正 `COMPLETION_TEXT` 与 `CLOSE_CONFIRM_TEXT`、关闭确认竞态保护、关闭时断开 `colorSchemeChanged`（帮助页保持不变）。
- `src/z8aio_gui/__main__.py`：Win32 `MessageBoxW` 启动报错兜底、去重 `apply_palette`、自检核对 `FENESTRA` 6 文件。
- `tests/test_release_tool.py`、`tests/test_pcnnp.py`、`tests/test_compose.py`、`tests/test_gui_data.py`、`tests/test_gui_controller.py`、`tests/test_gui_app.py`：逐项 TDD 回归测试与 Ruff 清理。
- `README.md`、`docs/release-user-guide.md`、`docs/release-assets.md`、`docs/release-notes-v04.06.p1-draft.md`、`docs/analysis/pcnnp-r17.md`、`docs/analysis/gui-exe-build.md`、`docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md`：文档对齐、12/8 字节残留实测与最终 exe 重编记录。

---

### Task 1: `envelope.repack_package` 与 `release.py` 补丁安全解析和流式应用（问题 5、7 前半、14）

**Files:**
- Modify: `src/z8aio/envelope.py:1-40`
- Modify: `src/z8aio/release.py:150-165, 317-471, 520-565, 914-939, 1000-1002, 1083-1095, 1160-1277`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Consumes: `z8cardwav.envelope.Package`、`z8cardwav.stack.pack`、`z8aio.identity.module_name`
- Produces:
  - `z8aio.envelope.repack_package(main: bytes, package: object, version: str = DEFAULT_VERSION) -> bytes`
  - `z8aio.release.PatchStream`（`@dataclass(frozen=True)`，字段 `header: dict`、`stream: bytes`、`record_count: int`）
  - `z8aio.release.load_patch_stream(path: Path, manifest: Manifest, log: CheckLog) -> PatchStream`
  - `z8aio.release.apply_patch_stream(patch: PatchStream, stock_main: bytes, manifest: Manifest, log: CheckLog) -> bytes`

- [ ] **Step 1: 在 `tests/test_release_tool.py` 中编写覆盖解压炸弹、varuint 溢出、缺失 `record_count`、短输入 `_gram_index` 与流式补丁应用的失败测试**

```python
def test_parse_patch_enforces_size_cap_before_flush(monkeypatch):
    monkeypatch.setattr(release, "_MAX_PATCH_STREAM", 1024)
    hdr = json.dumps({"schema": release.PATCH_SCHEMA, "record_count": 0}).encode()
    # 压缩 4096 个零字节，远小于 1024 B，但解压后超过 1024 B；
    # 必须在 flush() 把全部字节解入内存之前即按 size limit 拒绝。
    blob = b"Z8MODPT1" + len(hdr).to_bytes(4, "big") + hdr + zlib.compress(b"\x00" * 4096)
    with pytest.raises(release.PatchError, match="exceeds size limit"):
        release.parse_patch(blob)


def test_decode_varuint_rejects_overflow():
    with pytest.raises(release.PatchError, match="overflow"):
        release._decode_varuint(b"\x80" * 10 + b"\x01", 0)


def test_parse_patch_requires_record_count():
    hdr = json.dumps({"schema": release.PATCH_SCHEMA}).encode()
    blob = b"Z8MODPT1" + len(hdr).to_bytes(4, "big") + hdr + zlib.compress(b"")
    with pytest.raises(release.PatchError, match="record_count"):
        release.parse_patch(blob)


def test_gram_index_rejects_short_stock():
    with pytest.raises(release.PatchError, match="16"):
        release._gram_index(b"short")


def test_load_and_apply_patch_stream_synthetic_and_faults(tmp_path):
    stock, target = _synthetic_pair()
    patch_path, m_path = _patch_file_and_manifest(tmp_path, stock, target)
    m = release.load_manifest(m_path)
    log = release.CheckLog()
    ps = release.load_patch_stream(patch_path, m, log)
    assert isinstance(ps, release.PatchStream)
    out = release.apply_patch_stream(ps, stock, m, log)
    assert out == target
    # 篡改 record_count 必须被 apply_patch_stream 拒绝
    bad_ps = release.PatchStream(ps.header, ps.stream, ps.record_count + 1)
    with pytest.raises(release.ReleaseError, match="patch.apply"):
        release.apply_patch_stream(bad_ps, stock, m, release.CheckLog())
```

- [ ] **Step 2: 运行新增测试确认失败**

Run: `uv run pytest tests/test_release_tool.py -k "enforces_size_cap_before_flush or decode_varuint_rejects_overflow or requires_record_count or gram_index_rejects_short_stock or patch_stream_synthetic" -v`
Expected: FAIL（`PatchStream` 未定义、`overflow`/`record_count`/`16` 断言失败）。

- [ ] **Step 3: 实现 `src/z8aio/envelope.py` 的 `repack_package()` 并清理该文件 2 项 Ruff 告警**

在 `src/z8aio/envelope.py` 中新增 `repack_package(main: bytes, package: object, version: str = DEFAULT_VERSION) -> bytes`，完成 `len(main) <= 81_807_709` 校验、模块名派生、EG CRC16 尾部计算与 `z8stack.pack(package, eg, name)`；既有 `repack()` 构造 `z8env.Package(stock_package)` 后委托给 `repack_package()`。把第 32 行 `from z8cardwav import envelope as z8env, stack as z8stack  # noqa: PLC0415` 拆为两行有序导入并移除无用 `noqa`。

- [ ] **Step 4: 在 `src/z8aio/release.py` 中实现安全解压、流式补丁路径与清理项**

具体修改：
1. 新增 `_parse_patch_raw(blob: bytes) -> tuple[dict, bytes, int]`：强制 `record_count` 存在且为非负 `int`（非 `bool`）；用 `decompressor.decompress(payload, _MAX_PATCH_STREAM + 1)` 后立即判定 `len(stream) > _MAX_PATCH_STREAM or decompressor.unconsumed_tail` 抛 `PatchError("patch payload exceeds size limit")`，再安全 `flush()` 并二次检查总长、`eof` 和 `unused_data`。
2. `_decode_varuint(data: bytes | memoryview, pos: int) -> tuple[int, int]`：在 `shift += 7` 后若 `shift > 63` 立即抛 `PatchError("varuint overflow in record stream")`。
3. 新增 `PatchStream` dataclass 与 `_iter_record_stream(stream: bytes)`（基于 `memoryview(stream)` 按序产出 `(op, dst, src, length, data_slice)`），`parse_patch(blob)` 复用二者构造既有字典结构以保持 100% 兼容。
4. 抽取补丁头交叉核对 helper `_validate_patch_header(header: dict, manifest: Manifest, log: CheckLog) -> None`，由 `load_patch()` 与 `load_patch_stream()` 共用；新增 `apply_patch_stream(patch: PatchStream, stock_main: bytes, manifest: Manifest, log: CheckLog) -> bytes`，单遍流式校验所有不变量（含 `count == patch.record_count`、不重叠、界内、不跨 `stock_len`、追加区全覆盖）并直接写入本地 `out` `bytearray`，全部通过且 `target_main.sha256` 匹配才返回 `bytes(out)`。
5. 清理项：删除未调用的 `_record_len`（原第 1000 行）；第 154 行 `main = _require_file_section(...)` 改名为 `patch`；更新第 522、558、563 行的 v1 遗留文案为「补丁结果 MAIN」/「patched main」；更新 `_apply_records` 文档注释注明供 `render_patch` 自检使用；`_gram_index(stock)` 开头对 `len(stock) < MIN_STOCK_MATCH` 抛 `PatchError`。

- [ ] **Step 5: 运行 `test_release_tool.py` 非慢速测试与 `ruff check` 验证通过**

Run: `uv run pytest tests/test_release_tool.py -m "not slow" -q && uv run ruff check src/z8aio/envelope.py src/z8aio/release.py tests/test_release_tool.py`
Expected: 全部 PASS，Ruff 0 errors。

- [ ] **Step 6: 提交 Task 1**

```bash
git add src/z8aio/envelope.py src/z8aio/release.py tests/test_release_tool.py
git commit -m "fix(release): bound patch decompression, add streaming apply and repack_package"
```

---

### Task 2: `release.py` 流程加固、`stock_pkg` 复用、`on_step` 进度回调与 `verify_cardwav_vendor`（问题 6、7 后半、9 底层、11、12 底层）

**Files:**
- Modify: `src/z8aio/release.py:129-140, 317-378, 472-514, 573-876, 1387-1542`
- Test: `tests/test_release_tool.py`

**Interfaces:**
- Consumes: Task 1 的 `envelope.repack_package()`、`PatchStream`、`load_patch_stream()`、`apply_patch_stream()`
- Produces:
  - `z8aio.release.verify_cardwav_vendor(cardwav_dir: Path) -> None`
  - `z8aio.release.build_package(main: bytes, stock: bytes, manifest: Manifest, log: CheckLog, *, stock_pkg: object | None = None) -> bytes`
  - `z8aio.release.run_build(*, stock: Path, patch: Path, output_dir: Path, manifest: Path, force: bool = False, on_step: Callable[[int, int, str], None] | None = None) -> int`（6 步 key 依次为 `"manifest"`、`"stock"`、`"extract"`、`"patch"`、`"repack"`、`"verify"`）

- [ ] **Step 1: 在 `tests/test_release_tool.py` 中编写覆盖 `OSError` 处理、成功写报告失败不误写 FAIL、防 `--force` 覆盖输入、`on_step` 回调、单次 `Package` 复用与 `_kit_readme` 动态版本的失败测试**

```python
def test_load_manifest_and_run_build_handle_unreadable_files(tmp_path):
    bad_man = tmp_path / "m.json"
    bad_man.write_text("{}", encoding="utf-8")
    bad_man.chmod(0)
    try:
        with pytest.raises(release.ManifestError):
            release.load_manifest(bad_man)
    finally:
        bad_man.chmod(0o600)

    stock = tmp_path / "Z_8_0311.bin"
    stock.write_bytes(b"x")
    stock.chmod(0)
    try:
        rc = release.run_build(
            stock=stock,
            patch=tmp_path / "missing.patch",
            output_dir=tmp_path / "out",
            manifest=ROOT_MANIFEST,
        )
        assert rc == 1
        rep = json.loads((tmp_path / "out" / "verification.json").read_text(encoding="utf-8"))
        assert rep["result"] == "FAIL"
    finally:
        stock.chmod(0o600)


def test_run_build_report_write_failure_does_not_emit_fail_report(tmp_path, monkeypatch):
    # mock 成功构建链路，仅让 write_report 抛 ReleaseError：断言只调一次（result=="PASS"）且返回 2
    out_dir = tmp_path / "out"
    pkg_bytes = b"fake-package"
    pkg_sha = hashlib.sha256(pkg_bytes).hexdigest()
    m_dict = _manifest_dict()
    m_dict["output"]["size"] = len(pkg_bytes)
    m_dict["output"]["sha256"] = pkg_sha
    m_path = _write_manifest(tmp_path, m_dict)
    stock = tmp_path / "Z_8_0311.bin"
    patch = tmp_path / "p.patch"
    stock.write_bytes(b"s")
    patch.write_bytes(b"p")
    monkeypatch.setattr(release, "load_stock", lambda p, m, log: (b"s", object()))
    monkeypatch.setattr(release, "extract_stock_main", lambda pkg, m, log: b"sm")
    monkeypatch.setattr(release, "load_patch_stream", lambda p, m, log: release.PatchStream({}, b"", 0))
    monkeypatch.setattr(release, "apply_patch_stream", lambda ps, sm, m, log: b"tm")
    monkeypatch.setattr(release, "verify_main_identity", lambda main, m, log: None)
    monkeypatch.setattr(release, "build_package", lambda main, st, m, log, *, stock_pkg=None: pkg_bytes)
    calls = []
    def flaky_write_report(*args, **kwargs):
        calls.append(kwargs.get("result"))
        raise release.ReleaseError("disk full on report")
    monkeypatch.setattr(release, "write_report", flaky_write_report)
    rc = release.run_build(stock=stock, patch=patch, output_dir=out_dir, manifest=m_path)
    assert rc == 2
    assert calls == ["PASS"]


def test_run_build_refuses_output_colliding_with_stock_even_with_force(tmp_path, monkeypatch):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    m = release.load_manifest(ROOT_MANIFEST)
    colliding = out_dir / m.output.filename
    colliding.write_bytes(b"precious-stock")
    patch = tmp_path / "p.patch"
    patch.write_bytes(b"p")
    monkeypatch.setattr(release, "load_stock", lambda p, m, log: (b"precious-stock", object()))
    monkeypatch.setattr(release, "extract_stock_main", lambda pkg, m, log: b"sm")
    monkeypatch.setattr(release, "load_patch_stream", lambda p, m, log: release.PatchStream({}, b"", 0))
    monkeypatch.setattr(release, "apply_patch_stream", lambda ps, sm, m, log: b"tm")
    monkeypatch.setattr(release, "verify_main_identity", lambda main, m, log: None)
    rc = release.run_build(stock=colliding, patch=patch, output_dir=out_dir, manifest=ROOT_MANIFEST, force=True)
    assert rc == 1
    assert colliding.read_bytes() == b"precious-stock"


def test_kit_readme_uses_manifest_version_dynamically():
    m = release.load_manifest(ROOT_MANIFEST)
    m2 = dataclasses.replace(m, version="04.06.p9")
    text = release._kit_readme(m2)
    assert "04.06.p9" in text
    assert "04.06.p1" not in text


def test_verify_cardwav_vendor_detects_tampered_file(tmp_path):
    cw = tmp_path / "z8-card-wav"
    shutil.copytree(REPO_ROOT / "refs" / "z8-card-wav", cw, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    release.verify_cardwav_vendor(cw)
    (cw / "z8cardwav" / "stack.py").write_bytes(b"# tampered
")
    with pytest.raises(release.ReleaseError, match="diverges"):
        release.verify_cardwav_vendor(cw)
```

（同时在 `test_run_build_golden` 或独立测试中通过 monkeypatch 计数确认 `run_build` 全程只构造 1 次 `z8cardwav.envelope.Package`，并且传入 `on_step` 收到 6 条按序事件 `[(1, 6, "manifest"), (2, 6, "stock"), (3, 6, "extract"), (4, 6, "patch"), (5, 6, "repack"), (6, 6, "verify")]`。）

- [ ] **Step 2: 运行新增测试确认失败**

Run: `uv run pytest tests/test_release_tool.py -k "unreadable_files or does_not_emit_fail_report or colliding_with_stock or kit_readme_uses_manifest_version or verify_cardwav_vendor" -v`
Expected: FAIL。

- [ ] **Step 3: 实现 `src/z8aio/release.py` 第二批次加固与复用**

具体修改：
1. `load_manifest()` 捕获 `OSError` 转为 `ManifestError`；`_observed()` 捕获 `OSError` 返回 `size=None, sha256=None` 并附 `error`；`load_stock()`、`load_patch()`、`load_patch_stream()`、`run_verify()` 读文件捕获 `OSError` 记 `FAIL` 并抛 `ReleaseError`。
2. `build_package(..., *, stock_pkg: object | None = None)`：复用 `stock_pkg`（为空时仅构造一次 `z8env.Package(stock)`），封包调 `envelope.repack_package()`，读回验证复用同一 `stock_pkg`。
3. `_atomic_write_bytes(path, data, *, attempts=3, expected_sha256=None)`：改用 `tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False)`，写入后 `flush()` + `os.fsync()`；优先用 `expected_sha256` 比对 `sha256_file(tmp)`。
4. `run_build(..., on_step=None)` 与 `run_verify()`：
   - 改为使用 `load_patch_stream()` + `apply_patch_stream()`；
   - `run_build()` 在进入 `load_stock` 前不再预读 99 MB 算 `_observed(stock)`，而在成功读取后用已知大小和哈希填入 `inputs`（若输入提前失败则在 `except ReleaseError` 写报告前以 `_observed` 补齐）；
   - `run_build()` 在各阶段后释放 `stock_raw`、`stock_main`、`patch_stream` 引用，将 `stock_pkg` 传给 `build_package(..., stock_pkg=stock_pkg)`；
   - 写盘前断言 `out_path.resolve()` 不等于 `Path(stock).resolve()`、`Path(patch).resolve()`、`m.path.resolve()`，重合时记录 `output.collision` 并抛 `ReleaseError`（无视 `force`）；
   - 把成功路径的 `write_report()` 移到 `try ... except ReleaseError:` 块外部，单独捕获 `(OSError, ReleaseError)` 打印错误并返回退出码 2（`run_build` 与 `run_verify` 两处均改）；
   - `run_build()` 在 6 个 `[n/6]` 步骤处调用 `if on_step is not None: on_step(idx, 6, key)`。
5. 提取 `verify_cardwav_vendor(cardwav_dir: Path) -> None` 供 `_build_kit_inner()` 调用；将 `_kit_readme(m)` 第 1406 行硬编码 `04.06.p1` 改为 `{m.version}`。

- [ ] **Step 4: 运行 `tests/test_release_tool.py` 全量测试（含 slow）并复测峰值内存**

Run: `uv run pytest tests/test_release_tool.py -q && uv run ruff check src/z8aio/release.py tests/test_release_tool.py`
Expected: 全部 PASS，Ruff 0 errors。

用一次性子进程命令复测 `run_build` 对真实 `04.06.p1` 的峰值 RSS（`ru_maxrss`）：
Expected: 峰值 RSS `<= 850 MB`（较基线 `1,748 MB` 下降超 50%），输出 `Z_8_AIO_0406p1.bin` SHA-256 为 `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`。

- [ ] **Step 5: 提交 Task 2**

```bash
git add src/z8aio/release.py tests/test_release_tool.py
git commit -m "fix(release): reuse stock Package, add on_step callback, harden IO and report error paths"
```

---

### Task 3: `pcnnp.py` `<Q` 与 `Z8M1` 头显式校验、`compose.py` 输出文件名派生与 `test_compose.py` Ruff 清理（问题 12、16、18）

**Files:**
- Modify: `src/z8aio/pcnnp.py:125-199`
- Modify: `src/z8aio/compose.py:555-565`
- Modify: `docs/analysis/pcnnp-r17.md:10`
- Modify: `tests/test_pcnnp.py`
- Modify: `tests/test_compose.py:12, 69, 316, 339, 366, 379`

**Interfaces:**
- Consumes: `src/z8aio/pcnnp.py`、`src/z8aio/compose.py` 现有接口不变
- Produces:
  - `derive_pcnnp()` 显式校验 64 字节 `Z8M1` 头（魔数 `b"Z8M1"`、`+0x10` LE32 长度、`+0x14` body CRC-32、`+0x3C` header CRC-32）、`<Q` 64 位记录头长度字段、`image` 侧 `offset + total` 界限
  - `compose(out_dir, version)` 输出文件名为 `out_dir / f"Z_8_AIO_{version.replace('.', '')}.bin"`

- [ ] **Step 1: 更新 `tests/test_pcnnp.py` 合成夹具生成合法 `Z8M1` 双 CRC 头，并编写覆盖非法 `Z8M1`、64 位长度高半字非零与 `image` 尾填充越界的失败测试**

在 `tests/test_pcnnp.py` 的 `_make_case` 与 `test_derive_pcnnp_rejects_overlapping_models` 中，构造合法 64 字节 `Z8M1` 头（`b"Z8M1"`、`+0x10` 写 `len(body)`、`+0x14` 写 `zlib.crc32(body) & 0xFFFFFFFF`、`+0x3C` 写 `zlib.crc32(hdr[:0x3C]) & 0xFFFFFFFF`），并新增 4 条测试：
- `test_derive_pcnnp_rejects_bad_z8m1_magic`
- `test_derive_pcnnp_rejects_bad_z8m1_length_and_crc`
- `test_derive_pcnnp_rejects_nonzero_high32_record_length`
- `test_derive_pcnnp_rejects_image_missing_tail_padding`

- [ ] **Step 2: 运行新增测试确认失败**

Run: `uv run pytest tests/test_pcnnp.py -k "z8m1 or high32 or tail_padding" -v`
Expected: FAIL。

- [ ] **Step 3: 实现 `pcnnp.py`、`compose.py`、`docs/analysis/pcnnp-r17.md` 与 `tests/test_compose.py` 修改**

1. `src/z8aio/pcnnp.py`：引入 `zlib`；`derive_pcnnp()` 对模型文件校验 `raw[:4] == b"Z8M1"`、`struct.unpack_from("<I", raw, 0x10)[0] == spec.body`、body CRC-32 与 header CRC-32（任一不符抛含 `"Z8M1"` 的 `RuntimeError`）；记录头三长度字段改用 `struct.unpack_from("<Q", hdr, ...)` 并把注释 `LE32` 改为 `LE64`；第 155 行越界检查改为 `spec.offset + spec.total > len(stock) or spec.offset + spec.total > len(image)`。
2. `docs/analysis/pcnnp-r17.md:10`：`LE32` 改为 `LE64`。
3. `src/z8aio/compose.py:560`：`pkg_path = out_dir / f"Z_8_AIO_{version.replace('.', '')}.bin"`。
4. `tests/test_compose.py`：移除未使用的 `DEFAULT_VERSION` 与 `fixtures` 导入、整理第 366 行导入、给两处 `subprocess.run` 补显式 `check=False`、第 379 行 `r0, r1` 改为 `_r0, _r1`。

- [ ] **Step 4: 运行测试与 `ruff check` 验证**

Run: `uv run pytest tests/test_pcnnp.py -m "not slow" -q && uv run ruff check src/z8aio/pcnnp.py src/z8aio/compose.py tests/test_pcnnp.py tests/test_compose.py`
Expected: 全部 PASS，Ruff 0 errors。

- [ ] **Step 5: 提交 Task 3**

```bash
git add src/z8aio/pcnnp.py src/z8aio/compose.py docs/analysis/pcnnp-r17.md tests/test_pcnnp.py tests/test_compose.py
git commit -m "fix(pcnnp,compose): validate Z8M1 header and LE64 lengths, derive output name from version"
```

---

### Task 4: GUI 元数据单一来源、资源校验与精确暂存/构建脚本收紧（问题 3、12、15）

**Files:**
- Modify: `src/z8aio_gui/__init__.py:1-20`
- Modify: `src/z8aio_gui/resources.py:1-91`
- Modify: `scripts/build_gui_data.py:1-128`
- Modify: `scripts/build_gui_exe.ps1:1-149`（保持 UTF-8 BOM）
- Test: `tests/test_gui_data.py`

**Interfaces:**
- Consumes: Task 2 的 `z8aio.release.verify_cardwav_vendor()`、`KIT_SRC_MODULES`、`KIT_CARDWAV_FILES`
- Produces:
  - `z8aio_gui` 常量：`APP_NAME`、`APP_AUTHOR`、`APP_VERSION`、`APP_FILE_VERSION`、`EXE_NAME`、`REPO_URL`、`FENESTRA_FILES`、`ICON_FILES`、`LICENSE_SOURCES`、`LICENSE_NAMES`
  - `scripts/build_gui_data.py:prepare_nuitka_stage(repo_root: Path, data_dir: Path, stage_dir: Path) -> dict` 及 CLI 参数 `--prepare-stage <DIR> --data-dir <DIR>`

- [ ] **Step 1: 在 `tests/test_gui_data.py` 中编写覆盖图标缺失校验、源码模式 `exe_dir()`、`prepare_nuitka_stage()` 最小白名单拷贝与防过期校验的失败测试**

新增测试：
- `test_load_resources_rejects_missing_svg_icon`：删除 `data/help.svg` 后 `load_resources(data)` 抛 `ResourceError` 并含 `"help.svg"`。
- `test_exe_dir_in_source_mode_avoids_src_package_dir`：未传 `argv0` 且 `sys.argv[0]` 指向 `src/z8aio_gui/__main__.py` 时，`exe_dir()` 返回仓库根 `REPO_ROOT` 而非 `REPO_ROOT / "src" / "z8aio_gui"`；显式传 `argv0` 或 `__compiled__` 存在时仍返回该文件所在目录。
- `test_prepare_nuitka_stage_copies_only_whitelist_and_returns_metadata`：在假仓库中额外放入 `src/z8aio/compose.py`、`src/z8aio/pcnnp.py`、`src/z8aio/audit/report.py`、`refs/z8-card-wav/tools/extra.py`；运行 `prepare_nuitka_stage()` 后断言 `stage/src/z8aio/` 恰好只含 `KIT_SRC_MODULES`（4 个文件，不含 `compose.py`/`pcnnp.py`/`audit`），`stage/refs/z8-card-wav/` 仅含 `KIT_CARDWAV_FILES`，返回元数据含 `exe_name == EXE_NAME`、`app_name`、`app_author`、`file_version`。
- `test_prepare_nuitka_stage_rejects_stale_manifest_or_tampered_cardwav`：修改 `data_dir/release-manifest.json` 使其落后于仓库根清单，或篡改 `refs/z8-card-wav/z8cardwav/stack.py`，断言 `prepare_nuitka_stage()` 抛出 `RuntimeError` 或 `ReleaseError`。
- 更新 `test_docs_describe_the_gui_exe` 与 `test_build_script_uses_qt_not_tk`：断言 `scripts/build_gui_exe.ps1` 调用 `--prepare-stage`、含 `-KeepStage` 且不再硬编码 `$ExeName = "z8-modfusion-gui-..."` 或整目录复制 `src`。

- [ ] **Step 2: 运行 `tests/test_gui_data.py` 确认新测试失败**

Run: `uv run pytest tests/test_gui_data.py -v`
Expected: 新增与更新的测试 FAIL。

- [ ] **Step 3: 实现 `src/z8aio_gui/__init__.py`、`resources.py`、`scripts/build_gui_data.py` 与 `scripts/build_gui_exe.ps1`**

1. `src/z8aio_gui/__init__.py`：新增 `APP_FILE_VERSION = "0.0.1.0"`、`EXE_NAME = f"z8-modfusion-gui-{APP_VERSION}-win64.exe"`、`ICON_FILES = ("github.svg", "help.svg")`、`LICENSE_SOURCES`（保持原有 8 项映射不变）、`LICENSE_NAMES = tuple(dst for _, dst in LICENSE_SOURCES)`。
2. `src/z8aio_gui/resources.py`：从 `.` 导入 `ICON_FILES`、`LICENSE_NAMES`；`load_resources()` 把 `*(root / name for name in ICON_FILES)` 加入 `required`；`exe_dir(argv0=None)` 在非编译且 `argv0 is None` 且 `resolved.is_relative_to(Path(__file__).resolve().parent)` 时返回仓库根 `Path(__file__).resolve().parents[2]`。
3. `scripts/build_gui_data.py`：从 `z8aio_gui` 导入 `APP_AUTHOR`、`APP_FILE_VERSION`、`APP_NAME`、`APP_VERSION`、`EXE_NAME`、`FENESTRA_FILES`、`ICON_FILES`、`LICENSE_SOURCES`；新增 `prepare_nuitka_stage(repo_root, data_dir, stage_dir) -> dict` 执行全部新鲜度/哈希/`verify_cardwav_vendor` 校验并按白名单复制到 `stage_dir`；在 `main()` 中增加 `--prepare-stage` 与 `--data-dir` 支持，成功时输出单行 JSON。
4. `scripts/build_gui_exe.ps1`（用带 UTF-8 BOM 写出）：新增 `[switch]$KeepStage`；先查 MSVC → 暂存 `tools-src/gui-build` 并 `uv sync --locked` → 调用 `build_gui_data.py --repo-root $RepoRoot --data-dir $DataDir --prepare-stage $stage` 解析 JSON 拿 `$ExeName`、`$CompanyName`、`$ProductName`、`$FileVersion` → 执行 Nuitka 编译（此时 `$stage\src\z8aio` 只有 4 个模块）→ 取回产物并打印大小与 SHA-256 → `finally` 中若未指定 `-KeepStage` 则 `Remove-Item $stage -Recurse -Force`。

- [ ] **Step 4: 运行 `tests/test_gui_data.py` 与 `ruff check` 验证**

Run: `uv run pytest tests/test_gui_data.py -v && uv run ruff check src/z8aio_gui/__init__.py src/z8aio_gui/resources.py scripts/build_gui_data.py tests/test_gui_data.py`
Expected: 全部 PASS，Ruff 0 errors；且 `scripts/build_gui_exe.ps1` 首 3 字节为 `efbbbf`（UTF-8 BOM）。

- [ ] **Step 5: 提交 Task 4**

```bash
git add src/z8aio_gui/__init__.py src/z8aio_gui/resources.py scripts/build_gui_data.py scripts/build_gui_exe.ps1 tests/test_gui_data.py
git commit -m "build(gui): enforce whitelist staging, metadata SSOT and stage cleanup"
```

---

### Task 5: `z8aio_gui.controller` 事务清理、大文件快速拒绝与结构化进度回调（问题 4、8、9、17）

**Files:**
- Modify: `src/z8aio_gui/controller.py:1-289`
- Test: `tests/test_gui_controller.py`

**Interfaces:**
- Consumes: Task 2 的 `z8aio.release.run_build(..., on_step=...)`
- Produces:
  - `STEP_LABELS: dict[str, str]`（7 步键：`"manifest"`、`"stock"`、`"extract"`、`"patch"`、`"repack"`、`"verify"`、`"fenestra"`）
  - `OutState`（含 `unreadable_dirs: int = 0`）
  - `check_input(path: Path, manifest: Manifest) -> InputStatus`（大小不匹配短路 + `OSError` 安全返回）
  - `generate(stock: Path, resources: Resources, out_dir: Path, on_step: Callable[[str], None] | None = None) -> GenerationResult`（不改全局 `sys.stdout/stderr`，失败提取原因，`write_fenestra` 失败自动清理半成品并返回 `GenerationResult(result="ERROR", ...)`）

- [ ] **Step 1: 在 `tests/test_gui_controller.py` 中编写失败测试**

更新现有 `fake_run_build` 签名接受 `on_step=None` 并触发 6 个步骤回调，并新增/更新以下测试：
- `test_check_input_rejects_wrong_size_without_hashing`：monkeypatch `controller.sha256_file` 为抛错桩，传入大小不符的文件，断言不调用 `sha256_file`、返回 `matches=False` 且 `"大小"` in `message`；传入同大小不同内容的文件，断言调用 `sha256_file` 并返回 `"SHA-256 不匹配"`。
- `test_check_input_handles_oserror`：传入 `chmod 000` 文件，返回 `matches=False` 且 `"无法读取"` in `message`（不抛异常）。
- `test_generate_does_not_mutate_global_stdio`：在 `fake_run_build` 内部断言 `sys.stdout` 与 `sys.stderr` 同调用前对象完全相同。
- `test_generate_surfaces_first_failed_check_reason`：`verification.json` 含 `{"id": "input.stock.sha256", "status": "FAIL", "detail": "..."}` 时，断言 `result.message` 包含可读中文原因且保留 `verification.json` 提示。
- `test_generate_cleans_up_partial_out_when_write_fenestra_fails`：`run_build` 写出假 `.bin` 与 `PASS` `verification.json` 后模拟 `write_fenestra` 抛 `OSError(28, "No space left on device")`，断言 `generate()` 返回 `GenerationResult(result="ERROR", ...)`（不抛未捕获异常），且 `out_dir` 内不再残留 `.bin` 和 `verification.json`。
- `test_write_fenestra_rejects_existing_destination`：目标目录已存在时抛 `FileExistsError`。
- `test_delete_out_force_remove_does_not_chmod_parent`：对 `out_dir` 失败删除时断言不会对 `out_dir.parent` 调 `os.chmod`。
- `test_inspect_out_reports_unreadable_subdir`：含 `chmod 000` 子目录时 `state.unreadable_dirs == 1`。
- `test_generate_rejects_bool_size_in_report`：报告中 `"size": true` 被判定为 `FAIL`。

- [ ] **Step 2: 运行 `tests/test_gui_controller.py` 确认失败**

Run: `uv run pytest tests/test_gui_controller.py -m "not slow" -v`
Expected: 新增测试 FAIL。

- [ ] **Step 3: 实现 `src/z8aio_gui/controller.py`**

1. 将 `STEP_LABELS` 改为 7 步结构化键映射，删除 `_StreamCollector` 与 `_step_label`。
2. `check_input()`：捕获 `OSError` 返回失败 `InputStatus`；在 `sha256_file` 前先检查 `size != manifest.stock.size` 直接短路返回 `f"文件大小不匹配（应为 {manifest.stock.size:,} 字节）"`。
3. `OutState` 增加 `unreadable_dirs: int = 0`；`inspect_out()` 用 `os.walk(out_dir, onerror=...)` 统计文件与不可读子目录数。
4. `delete_out()` 传闭包给 `shutil.rmtree(..., onexc=...)`，仅当 `candidate.resolve() != out_dir_resolved.parent` 时调用 `os.chmod`。
5. `write_fenestra()` 入口检查 `if dest.exists(): raise FileExistsError(f"目标目录已存在：{dest}")`。
6. `generate()`：
   - 向 `run_build(..., on_step=_forward_step)` 传回调，映射 `STEP_LABELS[key]` 并记入 `steps`；不碰 `sys.stdout/stderr`；
   - 新增辅助函数 `_failure_summary(report: dict | None) -> str`，读取首个 `status == "FAIL"` 检查项并映射常见中文原因（如 `input.stock.*`、`output.write`、`output.collision`、`patch.*`）；
   - `size` 类型检查改为 `not isinstance(size, int) or isinstance(size, bool)`；
   - 通过报告核验后，触发 `STEP_LABELS["fenestra"]` 并执行 `write_fenestra(out_dir / "FENESTRA", resources.fenestra_dir)`；若抛 `OSError`，删除 `out_dir / manifest.output.filename`、`out_dir / "verification.json"`（若 `out_dir` 为空则一并 `rmdir`），返回 `GenerationResult(exit_code=2, steps=tuple(steps), result="ERROR", ..., message=f"写入 FENESTRA 卡文件失败：{exc}")`。

- [ ] **Step 4: 运行 `tests/test_gui_controller.py` 与 `ruff check` 验证**

Run: `uv run pytest tests/test_gui_controller.py -m "not slow" -v && uv run ruff check src/z8aio_gui/controller.py tests/test_gui_controller.py`
Expected: 全部 PASS，Ruff 0 errors。

- [ ] **Step 5: 提交 Task 5**

```bash
git add src/z8aio_gui/controller.py tests/test_gui_controller.py
git commit -m "fix(gui): fast size check, callback progress, atomic cleanup on FENESTRA failure"
```

---

### Task 6: `z8aio_gui.app` 与 `z8aio_gui.__main__` 交互加固与启动兜底（问题 10、12、15、22；不改帮助页）

**Files:**
- Modify: `src/z8aio_gui/app.py:42-75, 208-240, 348-356, 742-771, 874-898`（严格不改第 76 到 171 行帮助页代码）
- Modify: `src/z8aio_gui/__main__.py:15-35, 101-120, 141-152`
- Test: `tests/test_gui_app.py`

**Interfaces:**
- Consumes: Task 5 的 7 步 `controller.STEP_LABELS`、新 `check_input()` 与 `generate()` 返回约定
- Produces:
  - `App` 无关闭弹窗竞态、动态拖放提示、关闭时断开 `colorSchemeChanged`、`help_html()` 保持原样不变
  - `__main__._startup_failed()` 在 Windows 且 Qt 不可用时调用 `ctypes.windll.user32.MessageBoxW`
  - `__main__._verify_bundle()` 在 `--stock` 模式下校验 `FENESTRA` 6 文件

- [ ] **Step 1: 在 `tests/test_gui_app.py` 中补充与更新测试**

1. 适配 `test_select_firmware_rejects_a_wrong_file`（使用与 `_fake_data` 等长的错误字节测 `"SHA-256 不匹配"`）并新增 `test_select_firmware_rejects_wrong_size_file`（测 `"文件大小不匹配"`）。
2. 新增 `test_drop_hint_follows_manifest_stock_filename`（修改测试 manifest 的 `stock_package.filename` 为 `CUSTOM.bin`，断言第一步界面文案显示 `CUSTOM.bin`）。
3. 新增 `test_close_confirm_race_does_not_stack_completion_dialog`：生成期间进入 `closeEvent` 确认框时模拟后台任务在弹窗期间完成，分别测试用户点「否」（确认框关闭后只弹一次完成框并正常显示结果卡片）与用户点「是」（直接静默退出，不弹完成框）。
4. 新增 `test_close_disconnects_color_scheme_signal`：关闭窗口后再发射 `colorSchemeChanged`，断言已关闭窗口不再执行 `_apply_theme`。
5. 新增 `test_startup_failed_falls_back_to_win32_messagebox`：模拟 `sys.platform == "win32"` 且导入 `PySide6` 抛 `ImportError`，通过假 `ctypes.windll.user32.MessageBoxW` 断言兜底弹窗被调用。
6. 更新 `test_verify_bundle_can_run_a_generation`：断言自检校验了 `scratch / "FENESTRA"` 下的 6 个卡文件（缺任意一个则生成项记为 `FAIL`）。
7. 新增 `test_help_html_unchanged_contract`：核实 `help_html()` 仍包含全部 8 个 `<h3>{name}</h3>` 许可标题（等于 `LICENSE_NAMES`）、5 行 `UPSTREAM_ROWS` 且保留 `"上游仓库没有 LICENSE 文件"`。

- [ ] **Step 2: 在 Windows 侧运行 `tests/test_gui_app.py` 确认新测试失败**

通过 `.ps1` 脚本（写入 `/tmp/opencode/` 并以 `-File` 执行）调用 Windows 构建环境运行 `pytest tests/test_gui_app.py -q`：
Expected: 新增测试 FAIL。

- [ ] **Step 3: 实现 `src/z8aio_gui/app.py` 与 `src/z8aio_gui/__main__.py`**

1. `src/z8aio_gui/app.py`（不动第 76 到 171 行 `UPSTREAM_ROWS`、`help_html`、`HelpWindow`）：
   - `DROP_HINT_TEMPLATE = "或把 {filename} 拖进窗口"`（保留 `DROP_HINT = DROP_HINT_TEMPLATE.format(filename="Z_8_0311.bin")` 供兼容），`_build()` 使用 `DROP_HINT_TEMPLATE.format(filename=self._resources.manifest.stock.filename)`。
   - 更新 `COMPLETION_TEXT`（说明拷贝 `out` 中的升级包 `.bin` 和 `FENESTRA` 文件夹到存储卡根目录，卡上只保留这一个 `.bin` 文件，`verification.json` 留在电脑核查即可；不加刷写风险提示）。
   - 更新 `CLOSE_CONFIRM_TEXT` 为准确表述（说明关闭后后台会等当前写入安全结束再退出，下次生成前会重新清理 `out` 文件夹）。
   - 新增 `self._confirming_close = False` 与 `self._pending_generated = None`：在 `closeEvent` 弹确认框前后维护 `_confirming_close`，若期间 `_on_generated` 触发则暂存 `_pending_generated`；确认点「否」后回放 `_pending_generated`，点「是」则丢弃。
   - 在 `closeEvent` 接受关闭时用 `try ... except RuntimeError` 安全断开 `QApplication.styleHints().colorSchemeChanged.disconnect(self.on_color_scheme_changed)`。
2. `src/z8aio_gui/__main__.py`：
   - `_startup_failed()` 在 `PySide6` 弹窗失败的 `except` 分支中，对 `sys.platform == "win32"` 调用 `ctypes.windll.user32.MessageBoxW(0, text, "程序无法启动", 0x10)`（包裹 `except Exception` 防极端环境崩溃）。
   - 删除 `main()` 中第 148 行多余的 `theme.apply_palette(application, theme.system_theme())`（`App.__init__` 已立即执行）。
   - `_verify_bundle()` 在 `result.result == "PASS"` 分支补充校验 `all((scratch / "FENESTRA" / name).is_file() for name in FENESTRA_FILES)`（从 `z8aio_gui` 导入 `FENESTRA_FILES`）。

- [ ] **Step 4: 在 Windows 侧运行 `tests/test_gui_app.py` 与 WSL 侧 `ruff check` 验证**

Run (Windows `.ps1` via `-File`): `QT_QPA_PLATFORM=offscreen` 下跑 `tests/test_gui_app.py -rs -q`
Expected: 全部新旧测试 PASS（仅保留 offscreen 无字体库的 1 项既有跳过）。
Run (WSL): `uv run ruff check src/z8aio_gui/app.py src/z8aio_gui/__main__.py tests/test_gui_app.py`
Expected: 0 errors。

- [ ] **Step 5: 提交 Task 6**

```bash
git add src/z8aio_gui/app.py src/z8aio_gui/__main__.py tests/test_gui_app.py
git commit -m "fix(gui): close-dialog race, Win32 startup fallback, dynamic drop hint and signal cleanup"
```

---

### Task 7: 12/8 字节残留实测与全部发布文档对齐（问题 1、13、18、20 本地项）

**Files:**
- Modify: `README.md`
- Modify: `docs/release-user-guide.md`
- Modify: `docs/release-assets.md`
- Modify: `docs/release-notes-v04.06.p1-draft.md`
- Modify: `docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md:15`
- Test: `tests/test_release_tool.py`、`tests/test_gui_data.py`

**Interfaces:**
- Consumes: `build/aio/Z_8_AIO_0406p1.patch`、`build/inputs/stock_main.bi`、`z8aio_gui.EXE_NAME`
- Produces: 一致的用户与发布文档、实测的 `p1` 12/8 字节残留记录、加强的文档回归测试

- [ ] **Step 1: 在 `/tmp/opencode/` 运行只读测量脚本获取 `04.06.p1` 补丁的 12 字节与 8 字节 gram 残留实测值**

对 `build/aio/Z_8_AIO_0406p1.patch` 的全部 `data` 记录与 `build/inputs/stock_main.bi` 计算精确的 12 字节与 8 字节连续重合字节数和段数（按既有 `stock_leak_stats` 相同的连续重合段规则，同时核对 16 字节残留为 0 段 / 0 字节），记录原始输出以填入 `docs/release-assets.md` 和 `docs/release-notes-v04.06.p1-draft.md`。

- [ ] **Step 2: 在 `tests/test_gui_data.py` 与 `tests/test_release_tool.py` 中编写文档一致性失败测试**

新增断言：
- `README.md` 包含 `EXE_NAME`、`docs/analysis/gui-exe-build.md`、`src/z8aio_gui`、`LGPL`、`PySide6`；
- `docs/release-notes-v04.06.p1-draft.md` 包含 `EXE_NAME`；
- `docs/release-user-guide.md` 包含 `RdWing`、不含「第二节到第四节的命令行步骤都可以跳过」（改为先完成原厂包与哈希校验再跳过命令行生成步骤）；
- `docs/release-assets.md` 打包命令使用 `z8-modfusion-kit-v04.06.p1` 目录（而非 `kit`），GUI 内置清单列出 `z8cardwav` 与 `src/z8aio` 4 个模块，12/8 字节残留已记录实测数据。

- [ ] **Step 3: 运行文档测试确认失败**

Run: `uv run pytest tests/test_gui_data.py::test_docs_describe_the_gui_exe tests/test_release_tool.py -k "doc" -v`
Expected: FAIL。

- [ ] **Step 4: 按规格第 4.6 节更新 5 份文档**

1. `README.md`：更新「普通用户从这里开始」「用户流程与开发流程」「许可证」「文档导航」「English summary」，突出 Windows 独立 GUI 入口并保留命令行路径。
2. `docs/release-user-guide.md`：第 18 行补齐 RdWing 署名；将「获取原厂 `Z_8_0311.bin`（含 C 3.11 下线说明）」与「对照 `SHA256SUMS.txt` 校验下载文件（exe 或套件）」提为 GUI 与命令行共同前置步骤，再分叉两条路径；统一 `verification.json` 拷卡说明。
3. `docs/release-assets.md`：补齐第 38 行 GUI 内置组件清单；将第 171 到 188 行的套件目录名与打包命令统一为 `build/z8-modfusion-kit-v04.06.p1`；回填 Step 1 实测的 `p1` 12/8 字节 gram 残留数据；在第四节补充「GUI 帮助页重构（含模型署名/未上机声明/Octicons MIT 许可）待独立任务完成」。
4. `docs/release-notes-v04.06.p1-draft.md`：补入 `z8-modfusion-gui-v0.0.1-win64.exe` 条目，更新 12/8 字节残留测量结论。
5. `docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md:15`：标注 `first_dropped_path` 已在后续评审清理中移除。

- [ ] **Step 5: 运行文档一致性测试验证通过**

Run: `uv run pytest tests/test_gui_data.py::test_docs_describe_the_gui_exe tests/test_release_tool.py -k "doc" -v`
Expected: 全部 PASS。

- [ ] **Step 6: 提交 Task 7**

```bash
git add README.md docs/release-user-guide.md docs/release-assets.md docs/release-notes-v04.06.p1-draft.md docs/superpowers/plans/2026-12-11-gui-toolkit-pyside6.md tests/test_gui_data.py tests/test_release_tool.py
git commit -m "docs: add GUI entry to README and release notes, align user guide, assets and p1 residual stats"
```

---

### Task 8: 全量回归、内存剖面验证、Windows exe 重编与干净环境复验

**Files:**
- Modify: `docs/analysis/gui-exe-build.md`
- Output (gitignored): `build/gui-data/`、`build/gui/z8-modfusion-gui-v0.0.1-win64.exe`、`build/gui/SHA256SUMS.txt`

**Interfaces:**
- Consumes: Tasks 1 到 7 全部提交
- Produces: 重编后的 Windows 单文件 exe、隔离自检证据、内存复测数据与更新后的 `docs/analysis/gui-exe-build.md`

- [ ] **Step 1: 全量静态检查与 WSL 自动化测试**

Run:
```bash
git diff --name-only 9de31778f2eb1c25269784a06e54e291f75e905f..HEAD -- '*.py' | xargs uv run ruff check
uv run pytest tests/test_pcnnp.py tests/test_identity.py tests/test_compose.py tests/test_release_tool.py tests/test_gui_data.py tests/test_gui_controller.py -q
```
Expected: Ruff 0 errors；全部测试 PASS。

- [ ] **Step 2: 核验 `04.06.p1` 冻结产物零漂移并测录用户侧 `run_build` 峰值内存与耗时**

核验 `build/aio/main.main`、`build/aio/Z_8_AIO_0406p1.patch`、`build/aio/Z_8_AIO_0406p1.bin`、`release-manifest.json` 哈希与规格完全一致；在独立 Python 子进程中运行 `/tmp/opencode/` 只读内存剖面脚本测量 `run_build` 处理真实 `04.06.p1` 的峰值 RSS（要求 `<= 850 MB`）与耗时，确认 `Package` 仅构造 1 次。

- [ ] **Step 3: 重新生成 `build/gui-data` 并在 Windows 侧重编 exe + 核查编译模块清单与清理逻辑**

1. WSL 执行：`uv run python scripts/build_gui_data.py`
2. Windows 侧先执行 `scripts/build_gui_exe.ps1 -Mode onefile -KeepStage`，核查 `%TEMP%\z8modfusion-gui-build\dist\z8aio_gui.build\module.z8aio*.c`：
   Expected: 仅存在 `module.z8aio.c`、`module.z8aio.envelope.c`、`module.z8aio.identity.c`、`module.z8aio.release.c` 四个 `z8aio` 模块（无 `compose`/`pcnnp`/`smoke`/`audit`/`harvest`），同时在 Windows 侧跑通 `tests/test_gui_app.py` 全部用例。
3. 随后执行默认无 `-KeepStage` 的 `scripts/build_gui_exe.ps1 -Mode onefile`（或验证自动清理行为并确认 `%TEMP%\z8modfusion-gui-build` 不残留），更新 `build/gui/SHA256SUMS.txt`。

- [ ] **Step 4: 在隔离的干净 Windows 环境中复验新版 exe**

将新生成的 `build/gui/z8-modfusion-gui-v0.0.1-win64.exe` 复制到全新 `%TEMP%` 目录，裁剪 `PATH` 仅留系统目录，注入干扰 `Z8AIO_GUI_DATA`，分别从不同 CWD 执行 `--verify-bundle <report> --stock <Z_8_0311.bin>` 与裸名调用测试。
Expected: 退出码 0，资源、界面、z8cardwav、生成四项全部 PASS，输出包 SHA-256 为 `2d923ca9b58f8779f67800c3fd5cab1c33a52ea5a4d3b9f6a48fc67f5fcf7511`，且 `FENESTRA` 6 文件核验通过。

- [ ] **Step 5: 更新 `docs/analysis/gui-exe-build.md` 并提交**

更新日期（`2026-12-12`）、新版 exe 大小与 SHA-256、仅编译 4 个 `z8aio` 模块的实测记录、新增 `run_build` 峰值内存/耗时复测段落与最新隔离自检结果。

```bash
git add docs/analysis/gui-exe-build.md
git commit -m "docs: record post-review exe hash, 4-module build verification and memory profile"
```
