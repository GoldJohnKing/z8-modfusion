# PCNNP 主体检测模型层实施计划（expeed7-models 主线整合）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 expeed7-models 五个 IPU 主体检测模型权重以等长 body 覆盖整合进 compose 主线，产出新冻结版 04.06.p1，配齐测试与文档，不执行任何发布动作。

**Architecture:** 新模块 `src/z8aio/pcnnp.py` 持常量表与写前校验，生成五条等长 `Write`；`compose()` 在 5c（Live 录音保护）与第 6 步（身份终写）之间新增 5d 步，走既有 `reconciler.decide` 对账落地。EG CRC、包 CRC、SHA-1、Build ID 全部由既有 identity/envelope 流程自动收链，模型层零手工重算。重冻结更新 manifest 与发布测试冻结常量。

**Tech Stack:** Python 3.12（uv 项目模式，一律 `uv run`）、pytest（slow 标记金样测试，缺真实输入即失败不跳过）、z8aio 包、git submodule（refs/expeed7-models，已暂存，Task 1 提交）。

**Spec:** `docs/superpowers/specs/2026-12-11-pcnnp-models-design.md`。MODELS 表全部常量与三个哈希族逐字取自该规格附录 A；执行者必须对照规格阅读本计划。

> 2026-12-11 晚间现状：本计划已全部执行完毕（复选框未回填，执行证据见提交历史与测试）；正式 z8-qemu 冒烟已随全量测试通过（文中「本轮不做冒烟」为当日早间的原始约束，后被维护者指令取代）；计划内「4 个功能提交」实际为 7 个；发布与真机验证延后。

## Global Constraints

- 子模块钉版提交：`a42d18480b2ddc098610d267b046e715d3601661`（.gitmodules 与 gitlink 已暂存）。
- 写序：模型步为 5d，位于 5c 之后、第 6 步 `stamp_identity` 之前；Build ID 盖章后不得改任何字节。
- 版本身份 `04.06.p1`；compose 输出文件名 `Z_8_AIO_0406p1.bin`；Release tag `v04.06.p1` 仅写入文档，不执行打 tag。
- MAIN 与包长度不变：81,856,277 与 99,099,685（`FROZEN_MAIN_SIZE`、`FROZEN_PACKAGE_SIZE` 不改）。
- 独立实现：不得移植任何第三方工具代码；替换表常量作为功能数据采用。
- 本轮不做（用户 2026-12-11 拍板「冻结为止」「统一延后」）：打 tag、推送、GitHub Release、套件组装、z8-qemu 冒烟、真机验证。
- 对外文档（README、发布说明、用户指南）不得引用换权探针 208/208；验证状态写保守口径。
- 模型权重与任何 Nikon 派生二进制不得提交进本仓库 git。
- 校验和零手工：模型层不做任何 CRC/SHA-1/Build ID 重算。

## Review Focus

1. 模型文件被换或损坏（上游换版、下载损坏）→ 构建必须失败：`test_derive_pcnnp_rejects_wrong_file_sha`、`test_derive_pcnnp_rejects_wrong_length`（Task 1）。
2. 记录头被其它层改动（基底漂移）→ 构建必须失败：`test_derive_pcnnp_rejects_image_header_drift`、`test_derive_pcnnp_rejects_wrong_header_sha`（Task 1）。
3. body 前像漂移 → 构建期对账拦截：`test_decide_flags_body_drift`（Task 1）。
4. 子模块漂移（上游更新未同步表）→ 构建必须失败：`test_submodule_pin_check`（Task 1）。
5. 版本身份残留 p0（横幅、运行时、尾身份）→ 身份断言失败：`test_compose_pcnnp_identity`（Task 2）。

---

### Task 1: pcnnp 模块（常量表、校验、Write 生成）

**Files:**
- Create: `src/z8aio/pcnnp.py`
- Create: `tests/test_pcnnp.py`
- Commit 一并纳入已暂存的 `.gitmodules`、`refs/expeed7-models`（gitlink），以及 `docs/superpowers/specs/2026-12-11-pcnnp-models-design.md`、`docs/superpowers/plans/2026-12-11-pcnnp-models.md`。

**Interfaces:**
- Consumes: `z8aio.writeset.Write(offset, old, new, owner, tag)`（既有）。
- Produces（Task 2 依赖，签名固定）:
  - `@dataclass(frozen=True) class ModelSpec`：`key: str, label: str, file: str, offset: int, header: int, body: int, total: int, header_sha256: str, file_sha256: str, body_sha256: str`
  - `MODELS: dict[str, ModelSpec]`，键恰为 `{"700","740","744","750","754"}`，值逐字取规格附录 A
  - 常量 `SUBMODULE_PIN`、`SOURCE`、`SUBMODULE_DIR`、`MODELS_DIR`（`REPO_ROOT / "refs" / "expeed7-models" / "optimized_models" / "ipu"`）
  - `_submodule_head() -> str`
  - `assert_submodule_pin() -> None`（不符或子模块未初始化抛 RuntimeError，消息含 `git submodule update --init` 提示）
  - `derive_pcnnp(stock: bytes, image: bytes | bytearray, models_dir: Path = MODELS_DIR) -> list[Write]`：成功返回五条 Write，`offset=spec.offset+spec.header`、`old=stock 的 body 切片`、`new=模型文件 [0x40:]`、owner `"z8aio/pcnnp"`、tag `f"pcnnp:{key}"`
  - `pcnnp_report(writes: list[Write]) -> dict`：`source`、`pinned_commit`、`applied=True`、`models` 数组（每项 key/label/file/record_offset/body_offset/body_bytes/body_sha256/diff_bytes）

- [ ] **Step 1: 写失败测试 `tests/test_pcnnp.py`**

全部为快速测试。构造合成 fixture：monkeypatch `z8aio.pcnnp.MODELS` 为两条小表（一条 header=0xF0 仿 700、一条 header=0xB0 仿 740，offset 取 0x10000/0x20000，`total-header-body` 填 4/12 字节零尾），配 tmp_path 下的伪 stock 镜像（含正确魔数与三长度字段的记录头）与伪模型文件（64 字节任意头加 body；`file_sha256`、`header_sha256`、`body_sha256` 按实际构造内容计算填表）。测试清单：

- `test_models_table_integrity`：键集合；三个哈希字段为 64 位十六进制；按 offset 排序区间互斥（`prev.offset+prev.total <= next.offset`）；`offset+total <= z8aio.compose.MAIN_STOCK_LEN`；`0 <= total-header-body < 16`
- `test_derive_pcnnp_rejects_missing_file`：删一个模型文件 → `pytest.raises(RuntimeError, match="model file")`
- `test_derive_pcnnp_rejects_wrong_length`：文件少一字节 → `match="bytes, expected"`
- `test_derive_pcnnp_rejects_wrong_file_sha`：同长改一字节 → `match="[sS][hH][aA]"`（或实现里 sha 的实际文案关键词，二者取一并在实现时统一）
- `test_derive_pcnnp_rejects_wrong_magic`：stock 记录头魔数改 → `match="PCNNP"`
- `test_derive_pcnnp_rejects_wrong_length_fields`：stock 头 +0x18 值改 → `match="length"`
- `test_derive_pcnnp_rejects_wrong_header_sha`：stock 头非长度字段改一字节（并同步改表内长度自洽）→ `match="record header"`
- `test_derive_pcnnp_rejects_image_header_drift`：image 同位置头与 stock 差一字节 → `match="drift"`
- `test_derive_pcnnp_builds_writes`：成功路径：两条 Write 的 offset/old/new/owner/tag 正确，`len(old)==len(new)`，old 等于 stock body 切片，new 等于文件 `[0x40:]`
- `test_pcnnp_report_shape`：报告字段齐全；`diff_bytes` 等于 old/new 已知差异数；`body_sha256` 等于 new 的哈希
- `test_submodule_pin_check`：monkeypatch `_submodule_head` 返回错值 → RuntimeError；返回钉值 → 不抛
- `test_decide_flags_body_drift`：`compose._Reconciler(entries=[], fen_ws=[])`；构造 image 的 body 与 `Write.old` 有一字节差异 → `decide` 抛 `UncoveredConflict`

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_pcnnp.py -v`
Expected: 全部 FAIL（`ModuleNotFoundError: No module named 'z8aio.pcnnp'`）

- [ ] **Step 3: 实现 `src/z8aio/pcnnp.py`**

常量逐字取规格附录 A；`REPO_ROOT = Path(__file__).resolve().parents[2]`。校验顺序（每模型，任一不符抛 RuntimeError，文案与测试 match 对应）：文件存在 → 文件长度等于 `body+0x40` → 文件 SHA-256 → stock 记录头（魔数 `b"PCNNP"`、`<I` 解 +0x18/+0x20/+0x28 与表逐项比、记录头 SHA-256）→ image 记录头逐字节等于 stock 头（否则 drift）。边界检查 `offset+total <= len(stock)`、`offset+header+body <= len(image)`。`_submodule_head` 用 `subprocess.run(["git","-C",str(SUBMODULE_DIR),"rev-parse","HEAD"], capture_output=True, text=True)`。模块 docstring 声明独立实现与来源（规格 7.3）。

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_pcnnp.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add .gitmodules refs/expeed7-models src/z8aio/pcnnp.py tests/test_pcnnp.py docs/superpowers/
git commit -m "feat: add pcnnp model layer module and pinned expeed7-models submodule"
```

### Task 2: compose 集成与版本 04.06.p1

**Files:**
- Modify: `src/z8aio/compose.py`（5d 步、report 增段、输出文件名、模块 docstring）
- Modify: `src/z8aio/identity.py`（`DEFAULT_VERSION` 与第 20、84 行 docstring 示例）
- Modify: `src/z8aio/envelope.py:8`、`src/z8aio/release.py:85`（docstring 示例 eg2070_0406p0 → eg2070_0406p1）
- Modify: `tests/test_compose.py`、`tests/test_identity.py`（逐项见 Step 3）
- Test: `tests/test_pcnnp.py` 追加 slow 集成测试

**Interfaces:**
- Consumes: Task 1 的 `assert_submodule_pin`、`derive_pcnnp`、`pcnnp_report`。
- Produces: `compose()` 签名不变；`ComposeResult.applied` 新增 owner `"z8aio/pcnnp"`（5 条）；report.json 新增 `"pcnnp"` 段；产物 `Z_8_AIO_0406p1.bin`。

- [ ] **Step 1: 追加失败的 slow 集成测试（module 级 composed fixture，仿 test_liveguard.py）**

- `test_compose_pcnnp_applied`：`r.applied["z8aio/pcnnp"]` 恰 5 条；tag 集合 `{"pcnnp:700","pcnnp:740","pcnnp:744","pcnnp:750","pcnnp:754"}`；main 五处记录头与 `fixtures.ensure_stock_main()` 对应段逐字节相等；五处 body 的 sha256 等于 `MODELS[k].body_sha256`
- `test_compose_pcnnp_report`：`report.json` 的 `pcnnp.models` 按 key 排序后 `diff_bytes` 依次 `[790811, 768759, 1140394, 757023, 1036807]`（合计 4493794）；`pinned_commit` 等于钉值；`applied` 为 True
- `test_compose_pcnnp_identity`：`main[-13:] == b"Ver.04.06.p1\x00"`；`main[0x14EAA90:0x14EAA99] == b"04.06.p1\x00"`；`main[0x4E04954:0x4E04963] == b"04.06.p1\x00"`；`main[0xEB29FC:0xEB29FC+12] == base 对应段`（公共版本 04.06 不变）

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest tests/test_pcnnp.py -v -m slow`
Expected: 新测试 FAIL（compose 无 5d 步；身份断言因版本仍为 p0 失败）

- [ ] **Step 3: 实现**

1. `identity.py`：`DEFAULT_VERSION = "04.06.p1"`（第 44 行）。
2. `compose.py` 导入区（`from .nraw import ...` 之后）：`from .pcnnp import assert_submodule_pin, derive_pcnnp, pcnnp_report`。
3. `compose.py` 在 5c 块末尾（liveguard 的 `for w in (lg_hook, lg_shim):` 循环之后）、`# ---------- 6) 身份终写` 之前插入：

```python
    # ---------- 5d) PCNNP 主体检测模型权重（等长 body 覆盖；身份终写之前）----------
    assert_submodule_pin()
    pcnnp_writes = derive_pcnnp(stock, bytes(image))
    for w in pcnnp_writes:
        verdict = reconciler.decide(image, w, "z8aio/pcnnp")
        if verdict == "skip":
            _register(skipped, "z8aio/pcnnp", w)
            continue
        image[w.offset : w.offset + len(w.new)] = w.new
        reconciler.note_applied(w)
        if verdict == "idempotent":
            _register(idempotent, "z8aio/pcnnp", w)
        else:
            _register(applied, "z8aio/pcnnp", w)
```

4. report dict 的 `"liveguard"` 段之后加 `"pcnnp": pcnnp_report(pcnnp_writes),`。
5. `pkg_path = out_dir / "Z_8_AIO_0406p1.bin"`（原第 518 行）。
6. 模块 docstring：写序列表加 `5d. PCNNP 主体检测模型权重（z8aio/pcnnp）：五条 PCNNP 记录 body 等长覆盖，走对账 decide。`；第 8 条的 `eg2070_0406p0.bi` 改 `eg2070_0406p1.bi`。
7. `tests/test_compose.py` 既有断言更新（全部列出）：
   - `test_compose_audit_diff_decomposition`：`owner_order` 元组在 `"z8aio/liveguard"` 后插 `"z8aio/pcnnp"`
   - `test_compose_audit_single_writer_and_coverage`：`sets` 字典加 `"z8aio/pcnnp": r.applied.get("z8aio/pcnnp", [])`
   - `test_compose_passes_real_write_sets_to_reconciliation`：`owners` 集合断言加 `"z8aio/pcnnp"`
   - `test_idempotent_bucket_contents`：`total == 150` → `total == 155`（其余不变；pcnnp 五条全为 applied）
   - `test_compose_identity_and_chain_sites`：身份三处断言拆开：`main[0xEB29FC:0xEB29FC+12] == base[...]` 保持；`main[0x14EAA90:0x14EAA90+9] == b"04.06.p1\x00"` 与 trailer 同理替换原 base 比较；`main[-13:] == b"Ver.04.06.p1\x00"`
   - `test_compose_independent_envelope_decode`：stdout 与 label 两处 `eg2070_0406p0.bi` → `eg2070_0406p1.bi`
   - `test_compose_envelope_roundtrip`：`z8stack.unpack(package, pkt, "eg2070_0406p1.bi")` 与 label 断言同步
8. `tests/test_identity.py` 更新（三处，均因 DEFAULT_VERSION 变更而失败）：
   - `test_stamp_identity_reproduces_base_values`：`stamp_identity(img)` 改 `stamp_identity(img, version="04.06.p0")`（保持「复现 base 值」语义）
   - `test_stamp_identity_clears_upstream_versions`：两处期望 `b"04.06.p0\x00"` → `b"04.06.p1\x00"`（测默认盖章路径）
   - `test_stamp_identity_writes_tail_banner`：两处期望 `b"Ver.04.06.p0\x00"` → `b"Ver.04.06.p1\x00"`，同步修正注释（默认盖章不再对 base 幂等）

- [ ] **Step 4: 跑测试确认通过**

Run: `uv run pytest tests/test_pcnnp.py tests/test_compose.py tests/test_identity.py -v -m slow` → PASS
Run: `uv run pytest tests/test_release_tool.py -q` → PASS（发布工具仍用旧 p0 冻结件与旧 manifest，必须不受影响）

- [ ] **Step 5: Commit**

```bash
git add src/z8aio/compose.py src/z8aio/identity.py src/z8aio/envelope.py src/z8aio/release.py tests/test_compose.py tests/test_identity.py tests/test_pcnnp.py
git commit -m "feat: integrate pcnnp model layer into compose, bump version to 04.06.p1"
```

### Task 3: 重冻结（p1 产物、补丁、manifest、发布测试常量）

**Files:**
- Modify: `release-manifest.json`、`tests/test_release_tool.py`
- 生成（gitignored）：`build/aio/main.main`、`build/aio/Z_8_AIO_0406p1.bin`、`build/aio/report.json`、`build/aio/Z_8_AIO_0406p1.patch`
- 备份（gitignored）：`build/aio-p0-backup-20261211/`

**Interfaces:**
- Consumes: Task 2 的 compose 产物；`scripts/build_release_patch.py`（版本与哈希全部取自 manifest，脚本零改动；规格 9 节清单中「scripts/build_release_patch.py 版本常量」一条经核实作废）。
- Produces: p1 冻结三值（main_sha、package_sha、build_id）与补丁两值（size、sha256），供 Task 4 文档引用。

- [ ] **Step 1: 备份 build/aio**（目录内有未入 git 的手写文档与真机物料，compose 会整目录删除重建）

```bash
cp -a build/aio build/aio-p0-backup-20261211
```

- [ ] **Step 2: 构建 p1 并记录三值**

```bash
uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio')); print('main', r.main_sha256); print('pkg', r.package_sha256); print('bid', hex(r.build_id))"
```
Expected: 成功输出三个值；main 长度 81,856,277、包长 99,099,685（由测试承担断言）。

- [ ] **Step 3: 更新 `release-manifest.json`**

`firmware_version` → `"04.06.p1"`；`build_id` → 新值（`"0x…"` 八位大写字符串形态）；`target_main.sha256` → 新 main 哈希；`output.filename` → `"Z_8_AIO_0406p1.bin"`、`output.sha256` → 新包哈希；`patch.filename` → `"Z_8_AIO_0406p1.patch"`（size/sha256 下一步回填）。

- [ ] **Step 4: 生成补丁并回填 manifest**

```bash
uv run python scripts/build_release_patch.py
```
Expected: 打印补丁 size/sha256；回填 `patch.size`、`patch.sha256`。

- [ ] **Step 5: 更新 `tests/test_release_tool.py`**

```bash
sed -i 's/0406p0/0406p1/g; s/04\.06\.p0/04.06.p1/g' tests/test_release_tool.py
```
（覆盖 PATCH_PATH、manifest 字典、约 25 处文件名字面量与约 10 处版本串，含 `FROZEN_VERSION`。）再手工更新：`FROZEN_BUILD_ID` → 新值；`FROZEN_MAIN_SHA`、`FROZEN_PACKAGE_SHA`、`FROZEN_PATCH_SIZE`、`FROZEN_PATCH_SHA` → 新值；`_manifest_dict` 内 `"build_id": "0xBD0FEC37"` 字面量 → 新值字符串（与 FROZEN_BUILD_ID 一致形态）。

- [ ] **Step 6: 跑测试确认通过**

Run: `uv run pytest tests/test_release_tool.py -q`
Expected: PASS（补丁从 build/aio/Z_8_AIO_0406p1.patch 构建，端到端复现 p1 包并比对冻结哈希）

- [ ] **Step 7: Commit**

```bash
git add release-manifest.json tests/test_release_tool.py
git commit -m "feat: refreeze 04.06.p1 with manifest and release test constants"
```

### Task 4: 文档补齐

**Files:**
- Modify: `BASELINE.md`、`docs/release-assets.md`、`docs/release-user-guide.md`、`README.md`
- Create: `docs/analysis/pcnnp-r17.md`

**Interfaces:**
- Consumes: Task 3 的冻结五值；规格第 6 节（证据基础）、第 7.1/7.3 节、附录 A、第 9/10/12 节内容要求。
- Produces: 无代码接口；对外与维护者的权威记录。

- [ ] **Step 1: `BASELINE.md`**：子模块表加第八行（expeed7-models、URL、钉版提交、备注「权重无许可授予、派生自厂方固件数据、权重字节随 p1 补丁携带，分发约束见规格第 10 节」）；「合成产物冻结」表更新为 04.06.p1 的 MAIN/包/Build ID 三行；其下保留 p0 三行并注明「回退锚点（已真机验证；回退的可得性随发布决策一并解决）」；更新重冻结日期与缘由一句话。
- [ ] **Step 2: 新建 `docs/analysis/pcnnp-r17.md`**：两源交叉定位依据（z8-qemu-ycx81 resource-identities.json、本仓实测重算）；区间表（规格 7.1 原样）；证据基础完整记录（规格第 6 节，含换权探针冒烟 208/208 与 z8-qemu 无 IPU 仿真的边界）；独立实现声明（规格 7.3）；上游性能声明摘录与「检测效果未上机验证」声明；p1 冻结记录（Task 3 五值）。
- [ ] **Step 3: `docs/release-assets.md`**：YCX81 权利条目（来源仓库、钉版提交、五个文件哈希、无许可状态、仅限本地实验约束）与维护者决策记录（主线烘焙已知悉、发布统一延后、探针结果不对外引用）；资产表两行（patch、bin）更新为 p1 值。
- [ ] **Step 4: `README.md`**：功能表加一行「主体识别模型优化（YCX81，expeed7-models，五模型等长 body 覆盖）」；「当前版本信息」表更新为 04.06.p1 与新哈希（预编译补丁行同步新 size/sha）；「验证状态」改保守口径（「04.06.p1 整包未执行正式 z8-qemu 冒烟与真机验证，检测效果未上机；04.06.p0 为已真机验证版本」，不引用探针结果）；English summary 段同步。
- [ ] **Step 5: `docs/release-user-guide.md`**：全部 p0 字面量（文件名、哈希表、示例输出、--package 默认值，约 20 处）更新为 p1 与新值；加一句保守验证状态说明。
- [ ] **Step 6: 核对存活文档无 p0 残留**

Run: `grep -rn '0406p0\|04\.06\.p0' README.md BASELINE.md docs/release-assets.md docs/release-user-guide.md`
Expected: 仅 BASELINE 中有意保留的「p0 回退锚点」行命中；其余零命中（`docs/analysis`、`docs/review`、`docs/manual-verification.md`、`docs/plan-device-stages.md` 为历史记录，本任务不改）。

- [ ] **Step 7: Commit**

```bash
git add BASELINE.md README.md docs/analysis/pcnnp-r17.md docs/release-assets.md docs/release-user-guide.md
git commit -m "docs: add pcnnp analysis record and 04.06.p1 refreeze documentation"
```

### Task 5: 全量验证与收尾

**Files:** 无新增；只修正前序任务的遗漏。

- [ ] **Step 1: 全量测试**：`uv run pytest -q`（含 slow，分钟级）→ 全部 PASS
- [ ] **Step 2: 静态检查**：`uv run ruff check src tests scripts` → 零告警
- [ ] **Step 3: 仓库状态**：`git status` 干净；`git log --oneline` 为 4 个功能提交序列；`git ls-files | grep -i pcnnp` 只命中 src/tests/docs 文件（权重仅在子模块工作区，不入库）
- [ ] **Step 4: 最终评审**：按仓库 AGENTS.md 最终评审规则派发全分支评审（一般复杂度：`glm-5.4 high`），评审意见回主会话处置；评审通过后走 finishing-a-development-branch 流程
- [ ] **Step 5: 收尾提交**（如有评审修正）
