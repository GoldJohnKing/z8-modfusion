# Nikon Z8 AIO 固件整合实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 产出一份包含 fenestra-z8 V71.7-r17、NikonFirmwarePatch v0.5.1、z8-single-point-subject-detection v36-lite、z8-card-wav v0.1.1 全部功能的 Nikon Z8 可刷固件（变长包，身份 04.06.p0），全部整合代码在本仓库，四个上游子模块零改动。

**Architecture:** P0 原样调用 fenestra 的 from-stock 构建器产出底座镜像（含内嵌 NFP v0.5.1）；P1 把四个上游的写入集统一为「位点 + 前像 + 后像 + 归属」模型；P2 机械求交产出冲突清单与空闲窗口；P3 由对账表驱动的合成器应用 spaf 层（换窗 + id 迁移 + 链重编码）与 card-wav 层，身份最后盖章，card-wav 自带 packer 重封变长包；P4 离线审计加 z8-qemu 冒烟。

**Tech Stack:** Python 3.12（uv 项目模式）、pytest、capstone（AArch64 反汇编）、unicorn（执行级等价测试）、LLVM 19.1.7/18.1.8/21.1.8（tools/，经 tools/env.sh）、z8-qemu 11.1.1（冒烟）。

**Spec:** `docs/superpowers/specs/2026-12-08-z8-aio-integration-design.md`（本计划从该文档论证，执行者须同时读两份）。

## Global Constraints

- 非侵入：`refs/`、`z8-qemu/`、`nikon-fw-key-tool/` 内任何文件不得修改、不得建分支；上游构建器只以子进程或模块导入方式调用，产物输出到 `build/`。
- 原厂基准：`tools/qemu-local-staging/firmware/Z_8_0311.bin`，99,051,117 B，SHA256 `d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96`；其 MAIN 为前 81,807,709 B，SHA256 `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`。
- 子模块按提交哈希钉：fenestra-z8 = `fe56c7e`（tag v71.7-r17 的指向提交，tag 对象为 0f4abe6）；其余三个项目钉各自 tag 的解析哈希（实施时用 `git ls-remote` 解析并写入 `BASELINE.md`）。
- 地址换算：文件偏移 = VA − 0x40160000；MAIN 之外区域（card-wav 单元区 0x44F6C000 起）偏移 = VA − 0x40160000，超出 81,807,709。
- 依赖一律项目内：uv 管理；上游构建器的依赖用 `uv pip install -r refs/<repo>/requirements.txt` 装进本项目 venv，禁止全局安装。
- 身份 04.06.p0；终版包变长，重封用 `refs/z8-card-wav` 的 `z8cardwav.stack` packer（只导入调用）。
- 凡前像不匹配且对账表无记录的位点：构建失败并指名，禁止静默改写（设计文档反目标 2）。
- 3137 id 迁移必须全触点枚举（设计文档决策 7 硬要求），零残留为构建期断言。
- 刷真机前必须先过 z8-qemu 冒烟并征得用户同意；交互核验先报方案（AGENTS.md）。
- 提交信息用英文常规前缀（feat/test/docs），每任务至少一提交。

## Review Focus

1. **3137 漏改触点**（用户点名，r31 返工先例）：id 值可藏在单元二进制立即数、字面量池、span 编码值、页数据里。→ Task 9 的触点清单断言 + Task 15 的零残留构建断言。
2. **链语义错误**（r31 二轮评审发现过成环、双重压栈、跳级丢失）：0x4032E130 链每一级落空口必须指向下一级入口且不成环，被替换的原厂指令必须被恰好重放一次。→ Task 12 的链断言 + unicorn 栈平衡跟踪。
3. **换窗漏改绝对引用**：单元搬家后残留旧地址字面量，运行期跳飞。→ Task 10 的静态扫描完备性（VA 域内全部 4/8 字节候选都要归类）+ 搬前搬后执行轨迹等价。
4. **行表合成行号错位**：spaf 在 a16 后插行使后续行号移位，fenestra 行 47 与索引引用可能失配。→ Task 13 行数与指针完整性断言 + Task 17 人工清单专项。
5. **前像不匹配被静默吞掉**：某层期望原厂字节而底座已改，若自动「再锚定」而不留记录，真冲突会被掩盖。→ Task 15 的覆盖断言：无对账记录的不匹配一律失败。

---

### Task 1: 子模块钉版与 QEMU 产物归位

**Files:**
- Create: `.gitmodules`、`BASELINE.md`
- Create: `refs/NikonFirmwarePatch/`、`refs/fenestra-z8/`、`refs/z8-single-point-subject-detection/`、`refs/z8-card-wav/`、`refs/z8-qemu-ycx81/`、`z8-qemu/`、`nikon-fw-key-tool/`（子模块）
- Move: `tools/qemu-local-staging/{build,firmware,venv,sysroot,sensor-14bit.raw,debs,downloads}` → `z8-qemu/.local/`

**Interfaces:**
- Produces: 七个子模块（钉版见下）；`z8-qemu/.local/build/qemu-system-aarch64` 可执行；`tools/qemu-local-staging/firmware/` 保留为用户自备固件区（Task 2 消费）。

- [ ] **Step 1: 解析并记录钉版哈希**

```bash
git ls-remote https://github.com/XinmiaoZhao/NikonFirmwarePatch.git refs/tags/v0.5.1
git ls-remote https://github.com/South-Bridge/z8-single-point-subject-detection.git refs/tags/v36-lite
git ls-remote https://github.com/PIPA12344/z8-card-wav.git refs/tags/v0.1.1
git ls-remote https://github.com/YCX81/z8-qemu.git refs/heads/main
git ls-remote https://github.com/GoldJohnKing/z8-qemu.git refs/heads/main   # 与 Nikon_Z8_RE 主仓 z8-qemu HEAD（ac94090 系）核对
git ls-remote https://github.com/mkx173/nikon-fw-key-tool.git HEAD
```

带 `^{}` 的注释 tag 取指向提交。fenestra-z8 固定 `fe56c7e`（勿用本地 tag 名，本地 `v71.7-r7` tag 指向陈旧提交 8d18ee5）。

- [ ] **Step 2: 逐个 `git submodule add <url> <path>`，进入目录 `git checkout <哈希>`，回根目录 `git add <path>`**

- [ ] **Step 3: 归位 QEMU 产物**

```bash
mkdir -p z8-qemu/.local
mv tools/qemu-local-staging/build tools/qemu-local-staging/firmware \
   tools/qemu-local-staging/venv tools/qemu-local-staging/sysroot \
   tools/qemu-local-staging/sensor-14bit.raw tools/qemu-local-staging/debs \
   tools/qemu-local-staging/downloads z8-qemu/.local/
```

- [ ] **Step 4: 写 `BASELINE.md`**：表格列出七仓的 url、tag/分支、哈希、日期；附原厂包与 MAIN 哈希。

- [ ] **Step 5: 验证**

```bash
git submodule status          # 七行，前缀无 +（无改动）
test -x z8-qemu/.local/build/qemu-system-aarch64
sha256sum z8-qemu/.local/build/qemu-system-aarch64   # 前 8 位 0d388fde
```

- [ ] **Step 6: Commit** `feat: pin seven upstream submodules and restore qemu build artifacts`

### Task 2: uv 环境与 fixtures

**Files:**
- Create: `pyproject.toml`、`uv.lock`、`src/z8aio/__init__.py`、`src/z8aio/fixtures.py`、`src/z8aio/env.py`、`tests/conftest.py`、`tests/test_fixtures.py`

**Interfaces:**
- Produces: `fixtures.STOCK_PACKAGE: Path`、`fixtures.STOCK_MAIN: Path`（从原厂包解出，见 Step 3）、`fixtures.EXPECTED_STOCK_PACKAGE_SHA = "d67413c2…"`、`fixtures.EXPECTED_STOCK_MAIN_SHA = "2b43a31c…"`、`fixtures.VA_BASE = 0x40160000`、`fixtures.MAIN_LEN = 81_807_709`；`env.tool_env() -> dict[str, str]`（含 PATH/LD_LIBRARY_PATH/JAVA_HOME，复刻 `tools/env.sh`）、`env.run_tool(cmd: list[str], cwd: Path | None) -> subprocess.CompletedProcess`（以 `bash -c 'source tools/env.sh && exec …'` 执行）。
- pytest 标记：`slow`（需要分钟级真实构建的测试）。

- [ ] **Step 1: 初始化 uv 项目并加依赖**

```bash
uv init --package --name z8aio --python 3.12
uv add capstone unicorn
uv add --dev pytest ruff
```

- [ ] **Step 2: 写失败测试 `tests/test_fixtures.py`**：断言 STOCK_PACKAGE 存在且 SHA256 等于预期；`env.tool_env()` 的 PATH 含 `tools/llvm-19.1.7/bin` 与 `tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin`。

- [ ] **Step 3: 实现 `fixtures.py` 与 `env.py`**：fixtures 提供懒解密——用 `nikon-fw-key-tool`（读其 README 取解密命令，输入三机型辅助包在 `z8-qemu/.local/firmware/`）把 `Z_8_0311.bin` 解成 `build/inputs/Z_8_0311.dec`，`STOCK_MAIN = dec[:81_807_709]` 落盘 `build/inputs/stock_main.bi`，函数 `ensure_stock_main() -> Path` 幂等（已存在且哈希对则跳过）。env.py 用 `bash -c "source tools/env.sh && exec …"` 包子进程。

- [ ] **Step 4: 跑 `uv run pytest tests/test_fixtures.py -v`**，Expected: PASS（含首次解密，标 `slow`）。

- [ ] **Step 5: Commit** `feat: uv project env, stock fixtures, tool-env wrapper`

### Task 3: WriteSet 模型与图像差分

**Files:**
- Create: `src/z8aio/writeset.py`、`tests/test_writeset.py`

**Interfaces:**
- Produces: `Write(offset: int, old: bytes, new: bytes, owner: str, tag: str)`（dataclass，不可变）；`WriteSet(writes: list[Write])`，方法 `.apply(img: bytearray) -> None`（前像断言）、`.sites() -> list[tuple[int,int]]`（区间）、`diff_images(old: bytes, new: bytes, owner: str) -> WriteSet`（把 differing 区间切成最大 64 B 对齐块，`old`/`new` 取实值）、`intersect(a: WriteSet, b: WriteSet) -> list[tuple[Write, Write]]`（区间相交对）。

- [ ] **Step 1: 失败测试**：构造 200 B 合成镜像，A 改 [10,20) 与 [50,60)，B 改 [15,25) 与 [90,95)；断言 `diff_images` 产 2 条 Write、`apply` 往返还原、`intersect` 恰命中 [15,20) 一对、前像不符时 `apply` 抛 `PreimageError` 并带位点。

- [ ] **Step 2: 运行确认失败** `uv run pytest tests/test_writeset.py -v` → FAIL（模块不存在）。

- [ ] **Step 3: 实现**，Step 4: 跑绿，Step 5: Commit `feat: write-set model, image diff, interval intersection`

### Task 4: P0 底座复现（fenestra r17）

**Files:**
- Create: `src/z8aio/base.py`、`tests/test_base.py`（`@slow`）

**Interfaces:**
- Produces: `reproduce_base(out_dir: Path = Path("build/base-r17")) -> BaseResult`，`BaseResult(package: Path, main: Path, main_sha: str, package_sha: str)`；常量 `BASE_MAIN_SHA`、`BASE_PACKAGE_SHA`（Step 1 从 README 提取写死）。

- [ ] **Step 1: 读钉版 README 提取固定哈希**

```bash
cd refs/fenestra-z8 && git show fe56c7e:research/z8-live/from-stock-v71r7/README.md | grep -iE "sha|hash" 
```

把 main 与整包两个 SHA256 写进 `base.py` 常量（读不到整值时读 `git show fe56c7e:research/z8-live/from-stock-v71r7/` 下 receipts/manifest 文件补齐）。同时记录该 README 的确切命令行参数（`--stock`、`--qemu-root`、`--output-dir`，可选 `--no-xm6`/`--skip-fontzh` 不用）。

- [ ] **Step 2: 失败测试**：`test_base_reproduces_r17`（slow）——调 `reproduce_base()`，断言 main_sha == BASE_MAIN_SHA、package_sha == BASE_PACKAGE_SHA、包长 99,051,117。`test_base_receipts_captured`：输出目录存在构建日志（`build/base-r17/build.log`，driver 以 `tee` 收集 stdout）。

- [ ] **Step 3: 实现 `reproduce_base`**：`env.run_tool([sys.executable, "-B", "research/z8-live/from-stock-v71r7/build.py", "--stock", str(fixtures.STOCK_PACKAGE), "--qemu-root", str(repo_root/"refs/z8-qemu-ycx81"), "--output-dir", str(out_dir)], cwd=repo_root/"refs/fenestra-z8")`；输出目录已存在则先失败（其 README 要求）。运行后校验哈希，失败则原样保留目录供排查。

- [ ] **Step 4: 跑 `uv run pytest tests/test_base.py -v -m slow`**（首次数分钟）→ PASS。

- [ ] **Step 5: Commit** `feat: P0 fenestra r17 base reproduction with hash assertions`

### Task 5: spaf 层收取

**Files:**
- Create: `src/z8aio/harvest/__init__.py`、`src/z8aio/harvest/spaf.py`、`tests/test_spaf_harvest.py`

**Interfaces:**
- Consumes: `fixtures.ensure_stock_main()`、`WriteSet`。
- Produces: `harvest_spaf() -> SpafLayer`，`SpafLayer(units: dict[str, UnitPlacement], patches: list[Write], spans: list[Write], hooks: list[Write], ds_gaps: list[int], identity_sites: list[Write])`；`UnitPlacement(name: str, file_offset: int, va: int, data: bytes)`——`core` = 0x40000/0x401A0000/`data/core_lite.bin`（1,552 B，SHA `bddb329f…`）、`arena` = 0x84000/0x401E4000/`data/arena_v35.bin`（7,600 B）。全部 Write 的 owner="spaf"，tag 取 JSON 里的 name/purpose。identity_sites = patches 中 tag 含 identity/版本字样的子集（R4 用）。

- [ ] **Step 1: 失败测试**（slow）：`test_spaf_recompose_matches_upstream`——以 `WriteSet.apply` 把 SpafLayer 全部写入（units 按区间展成 Write）应用到 stock MAIN，结果 SHA256 == `84c9b6f66dcd33dacfe89fe98ca61249df79e88c8d6b01cbdab727ac73df493f`（上游参考构建值）。`test_spaf_counts`：patches 26、spans 39、hooks 33；span 与 hook 在 0x4032E130 处同值（`c4c7f917`）。

- [ ] **Step 2: 实现**：解析 `refs/z8-single-point-subject-detection/data/*.json`；同时跑一次上游参考构建存证：`env.run_tool([sys.executable, "tools/build_v36lite.py", "--stock-main", str(stock_main), "--out", "build/spaf-ref/z8-af0447-fenestra-v36lite.main"], cwd=repo_root/"refs/z8-single-point-subject-detection")`，与我们的重组结果逐字节比对。

- [ ] **Step 3: 跑绿**（`uv run pytest tests/test_spaf_harvest.py -v -m slow`），Step 4: Commit `feat: spaf v36-lite write-set harvest with upstream byte-parity check`

### Task 6: card-wav 层收取

**Files:**
- Create: `src/z8aio/harvest/cardwav.py`、`tests/test_cardwav_harvest.py`

**Interfaces:**
- Consumes: `fixtures`、`env.run_tool`、`WriteSet`。
- Produces: `harvest_cardwav() -> CardwavLayer`，字段 `in_main: list[Write]`（owner="cardwav"，VA ≤ MAIN 尾）、`appended: list[Write]`（0x44F6C000 起的单元与表）、`bss_site: Write`（0x401680E8）、`manifest: dict`（上游 manifest.json 原样）。

- [ ] **Step 1: 失败测试**（slow）：跑上游构建（`env.run_tool([sys.executable, "-m", "z8cardwav", "build", str(fixtures.STOCK_PACKAGE), "build/cardwav-ref", "--llvm-bin", str(tools/"llvm-19.1.7/bin")], cwd=repo_root/"refs/z8-card-wav")`；若其 VALIDATION.md 记录的核验编译器不是 19.1.7，改用对应 tools/ 下版本并在 BASELINE.md 记录）。断言：产物包长 99,099,685；in_main 覆盖已知钩子位集合 `0x40E3133C,0x40D23C4C,0x40F9C5CC,0x40F9CDA0,0x40F9CC64,0x40F9CFA4,0x40F9D00C,0x40E35420,0x40E35590,0x40E314A4,0x4032E130`；bss_site 在 0x401680E8 且新旧值差 8192；appended 区间起点文件偏移 0x4E0C000。

- [ ] **Step 2: 实现**：diff 上游产物的 MAIN 区（读其 manifest 的模块边界；无则按其 envelope 解析模块表）对 stock MAIN；单元区整块截取。同时校验上游 `z8cardwav verify` 通过（作为我们对输入理解的旁证）。

- [ ] **Step 3: 跑绿**，Step 4: Commit `feat: card-wav write-set harvest split into in-main and appended regions`

### Task 7: NFP 层收取与等价审计

**Files:**
- Create: `src/z8aio/harvest/nfp.py`、`tests/test_nfp_parity.py`、`docs/analysis/nfp-parity-r17.md`

**Interfaces:**
- Consumes: `fixtures`、`env.run_tool`、`diff_images`、Task 4 的底座 main。
- Produces: `harvest_nfp() -> NfpLayer`（`writes: list[Write]`，owner="nfp"；`feature_groups: dict[str, list[str]]`——组名到位点 tag 的映射，从其 `docs/feature-groups.md` 与 patcher 数据归并）；`parity_audit(nfp: NfpLayer, base_main: bytes, base_ws: WriteSet) -> ParityReport`，`ParityReport(covered: list[str], uncovered: list[str])`（nfp 写入位点中，底座同位点也非原厂字节的为 covered）。

- [ ] **Step 1: 取 Release 资产**：`gh release download v0.5.1 -R XinmiaoZhao/NikonFirmwarePatch -p 'NikonFirmwarePatch-v0.5.1-toolkit.zip' -D build/inputs/`，校验其 SHA256SUMS.txt，解压到 `build/inputs/nfp-v0.5.1/`；对照 `refs/NikonFirmwarePatch/resources/compiled.json` 哈希核验预编译单元。
- [ ] **Step 2: 失败测试**（slow）：跑其构建器（命令读 `build/inputs/nfp-v0.5.1/README*`，输入原厂包，产出 patched MAIN），`harvest_nfp()` 的 writes 非空且含 NFP v0.5.1 已知位点 `0x40D1F790`（H.265 码率）与 `0x40EA3638`（RAW 预拍写文件）；`parity_audit` 对底座运行后 uncovered 为空（不为空则把清单写进报告文档，逐条人工判定，见 Step 3）。
- [ ] **Step 3: 产出 `docs/analysis/nfp-parity-r17.md`**：四个功能组的位点覆盖表 + uncovered 清单及每条的判定（等价/缺口/误报），结论写入设计文档决策 2 的执行回执。
- [ ] **Step 4: 跑绿**，Step 5: Commit `feat: nfp v0.5.1 harvest and base parity audit report`

### Task 8: 交叉分析引擎与冲突报告

**Files:**
- Create: `src/z8aio/audit/__init__.py`、`src/z8aio/audit/intersect.py`、`src/z8aio/audit/pointers.py`、`src/z8aio/audit/windows.py`、`tests/test_audit.py`、`docs/analysis/conflicts-r17.md`

**Interfaces:**
- Consumes: Task 4（fenestra 写入集 = `diff_images(stock, base_main, "fenestra")`）、Task 5/6/7 的层。
- Produces: `pairwise_conflicts(layers: dict[str, list[Write]]) -> dict[tuple[str,str], list[Write-pair]]`；`occupancy_map(wses: dict[str, WriteSet]) -> list[Region]`（`Region(start,end,owners)`）；`pointer_census(layer: WriteSet, all_regions) -> list[PointerHit]`（对每条 Write 的 new 值做 4/8 字节滑窗，落在 0x40160000..0xA1000000 的解为指针，`PointerHit(src_offset, value)`；断言其目标不落入他 owner 区间内的非等值改写）；`ds_audit(layers, base_ws) -> list[Conflict]`（设计文档 P2 第 4 项：spaf 掩码载体 0xA03D49D08/0C 与 0xA03D5C 族、各层 DS 类写入（0x1257 族等）与指针目标求交，输出冲突清单，预期空）；`free_windows(occ: list[Region], need: int) -> list[tuple[int,int]]`（≥need、避开全部 Region、对齐 0x1000、且对给定钩子位集合在 b/bl ±128 MB 内）。

- [ ] **Step 1: 失败测试**：合成层（fenestra 占 0x401A0000..0x401E2000；spaf core/arena 两块；card-wav appended）断言 occupancy 归并正确、`free_windows(need=0x2400)` 非空且候选含 r17 重算后仍空闲的区间；pointer_census 对构造的假指针命中。
- [ ] **Step 2: 实现**，Step 3: 对真实四层跑出 `docs/analysis/conflicts-r17.md`：逐对比特级交点表（对应设计文档第 7 节，以实测替换预判）、fenestra 在 0x4032E130/0x4032E134 的实际字、空闲窗口候选表、指针普查结果。**Step 4: 跑绿**，**Step 5: Commit** `feat: cross-analysis engine and r17 conflict report`

### Task 9: 3137 全触点枚举与 id 迁移

**Files:**
- Create: `src/z8aio/audit/stringids.py`、`tests/test_stringids.py`、`docs/analysis/3137-touchpoints.md`

**Interfaces:**
- Consumes: Task 5 的 SpafLayer（core/arena 原始字节、hooks/spans/patches 编码值）、Task 8 的冲突报告（底座字符串表区）。
- Produces: `enumerate_id_touchpoints(spaf: SpafLayer, target_id: int = 3137) -> list[TouchPoint]`（`TouchPoint(where: str, offset: int, encoding: str, context: bytes)`——where ∈ {core,arena,hooks,spans,patches}；扫描方式：单元字节内 movz/movk 立即数（capstone 解码）、32 位字面量 `0xC41`、JSON 数值字段等于 3137）；`choose_free_id(base_main: bytes, nfp_ws: WriteSet) -> int`（从 NFP 字符串表写入区与其 id 编号规则推 occupied 集合，选 3200..3400 内空闲且底座镜像中零出现者；r31 先例 3251 优先验证）；`migrate_id(spaf: SpafLayer, old: int, new: int, touchpoints) -> SpafLayer`（对全部触点同值替换，core/arena 内按编码重写）。

- [ ] **Step 1: 失败测试**：对真实 SpafLayer 跑 `enumerate_id_touchpoints`，断言触点数 ≥ 2（至少 core 立即数 + span 数据各一，实数以扫描结果写死进测试）；`migrate_id` 后重扫 old id 零命中、new id 命中数与触点数相等；迁移后的 SpafLayer 重组到 stock MAIN，除触点字节外与迁移前逐字节一致（差分恰为触点集）。
- [ ] **Step 2: 实现**，**Step 3: 产出 `docs/analysis/3137-touchpoints.md`**（触点清单：位置、编码、前后值；选定的 new id 及其空闲性证据），**Step 4: 跑绿**，**Step 5: Commit** `feat: 3137 full touch-point enumeration and id migration`

### Task 10: spaf 单元换窗重编码引擎

**Files:**
- Create: `src/z8aio/relocate.py`、`tests/test_relocate.py`

**Interfaces:**
- Consumes: Task 5 的 SpafLayer、Task 8 的 `free_windows`。
- Produces: `plan_relocation(spaf: SpafLayer, windows: list[tuple[int,int]]) -> RelocationPlan`（core 与 arena 目标窗，优先单块连续 ≥ 9,152 B）；`relocate(spaf: SpafLayer, plan) -> SpafLayer`——重编码三类：(1) 外部 33 钩子 + 39 span 的 b/bl 目标立即数（从钩子位到新窗重算）；(2) core/arena 内部字面量池与 movz/movk 里的 VA 绝对引用（引用旧 core/arena 自身、或指向 stock 代码的引用中指向被替换钩子位的，按映射改写；指向其他 stock 地址的不动）；(3) 内部 PC 相对分支不动（整体搬家自动有效）。`scan_absolute_refs(unit: bytes, base_va: int) -> list[AbsRef]`（供完备性断言：所有 VA 域内候选都被分类为 改写/不动/非引用）。

- [ ] **Step 1: 失败测试**：合成 64 B 单元（含一条 `b` 跳自身 +0x10、一条字面量 0x401A0040、一条指向 stock 0x4032E134 的字面量），搬去 0x40A40000 后断言：字面量 1 改为 0x40A40040、字面量 2 不变、分支字重算正确、`scan_absolute_refs` 无未分类项。真实层测试：relocate 后 `scan_absolute_refs` 对新单元零未分类、对旧地址 0x401A0000/0x401E4000 的引用零残留。
- [ ] **Step 2: 实现**（capstone 解码 + 立即数重编码工具函数 `reencode_branch(instr_word: int, pc: int, new_target: int) -> int`）。
- [ ] **Step 3: 执行等价测试（unicorn）**：`tests/test_relocate.py::test_execution_equivalence`——映射整个 stock MAIN 与单元，从 arena 的 S1 入口（原 0x401E4000）执行 max 200 指令，记录 (pc 序列, 寄存器写序列)；对搬家后镜像同法执行（期望序列按地址映射归一化后逐条相等；遇 stock 函数调用即截断比较）。搬前搬后各跑 S1 与 S2 两条入口。
- [ ] **Step 4: 跑绿**，**Step 5: Commit** `feat: binary relocation engine with static completeness and unicorn equivalence`

### Task 11: 对账表与规则引擎

**Files:**
- Create: `src/z8aio/rules.py`、`rules/reconciliation.json`、`tests/test_rules.py`

**Interfaces:**
- Consumes: Task 8 冲突报告（初始条目来源）。
- Produces: `Rule` 常量 R1..R7；`load_rules(path) -> list[Entry]`（`Entry(site: str, parties: list[str], rule: str, action: str, expected: dict)`，site 支持 `"va:0x4032E130"`、`"range:0x401A0000-0x401E6000"`、`"id:3137"` 三种键）；`assert_coverage(entries, conflicts) -> None`（每个交点有且仅有一条处置；失配抛 `UncoveredConflict` 带位点）；`assert_single_writer(image_diff, owners) -> None`（每字节归属唯一，R4 身份白名单除外）。

- [ ] **Step 1: 失败测试**：合成 conflicts 含 0x4032E130 与某区间，规则文件只覆盖前者 → `assert_coverage` 抛错指名缺失；单写者检查对双写抛错。
- [ ] **Step 2: 实现**；**Step 3: 用 Task 8 实测冲突填 `rules/reconciliation.json` 初始条目**：0x4032E130 链（R2，指向 Task 12）、0x401680E8 BSS（R3，加法合成）、身份五处 + Build ID（R4，我方单写）、3137（R6 变体，id 迁移）、spaf 两单元窗（R6，指向 Task 10 计划）、spaf 身份 04.47.l1 与 card-wav 编号（R4 跳过）、菜单行表（R5，指向 Task 13）。**Step 4: 跑绿**，**Step 5: Commit** `feat: reconciliation table engine with coverage and single-writer assertions`

### Task 12: 0x4032E130 链合成

**Files:**
- Create: `src/z8aio/chain.py`、`tests/test_chain.py`、`docs/analysis/chain-0x4032e130.md`

**Interfaces:**
- Consumes: 底座 main（实测 0x4032E130 处 fenestra 钩字与 fenestra 单元内落空分支）、Task 9 迁移后 + Task 10 换窗后的 SpafLayer、Task 6 的 CardwavLayer（单元二进制）。
- Produces: `derive_chain(base_main: bytes, spaf: SpafLayer, cardwav: CardwavLayer) -> ChainSpec`；`ChainSpec(head_word: int, cardwav_miss_rewrites: list[tuple[int,int]], spaf_miss_rewrite: tuple[int,int])`；`apply_chain(base_img: bytearray, spaf: SpafLayer, cardwav: CardwavLayer, spec: ChainSpec) -> None`。

链形态（r31 已验证模式在本堆栈的实例，实推导后定稿，写进分析文档）：链首 0x4032E130 = `b card-wav单元入口`；card-wav 单元内原落空分支（`native_text_continue=0x4032E134`）重编码为 `b spaf-core+0x40（换窗后地址）`；spaf 核内落空出口重编码为 `b fenestra 处理器入口`（其地址 = 底座原 0x4032E130 钩字解码目标）；spaf 落空前重放原厂指令 `098995d2`（其自带语义，验证见下）；fenestra 落空自然走 0x4032E134（底座原样）；stock 在 134 续行。底座仅改 0x4032E130 一个字。

- [ ] **Step 1: 实测与推导（先于代码）**：解码底座 0x4032E130 钩字得 fenestra 处理器入口 T；反汇编 card-wav 单元找全部目标为 0x4032E134 的分支（期望恰 1 处，多于 1 处逐处判定）；反汇编 spaf core+0x40 找落空出口与原厂指令重放证据（不满足「重放 098995d2 后跳转」语义则改用备选链序：fenestra → spaf → card-wav，并把 134 号位让给链尾，推导记录进文档）。任何一处与预期不符：停，写进分析文档，按设计文档反目标 2 上报，不猜。
- [ ] **Step 2: 失败测试**：合成小镜像 + 真实层：`apply_chain` 后断言 0x4032E130 解码为 b 且目标为 card-wav 入口；card-wav 单元内 0x4032E134 目标分支零残留；spaf 核内旧落空出口零残留；三段链无环（head→cardwav→spaf→fenestra→0x4032E134，各目标唯一且不自指）；unicorn 整链执行 200 指令，栈指针起点终点相等（无双重压栈）。
- [ ] **Step 3: 实现**，**Step 4: 跑绿**，**Step 5: Commit** `feat: three-party chain synthesis at 0x4032e130 with cycle and stack assertions`

### Task 13: 菜单行表合成

**Files:**
- Create: `src/z8aio/menus.py`、`tests/test_menus.py`、`docs/analysis/menus-r17.md`

**Interfaces:**
- Consumes: 底座 main、各层 WriteSet（行表区间的识别来自 Task 8 报告 + 各上游文档：fenestra 照片菜单行 47 与视频/设定菜单重建、spaf a16 后插行与勾选页、card-wav 快门音类型行）。
- Produces: `MenuPlan`（每张菜单：原厂行数、各方新增行、合成行数、页记录/父描述符/RAM 初始化指针三处接线的改写集）；`synthesize(base_main: bytes, plans) -> list[Write]`（owner="z8aio/menus"）。

- [ ] **Step 1: 行表分析（先于代码）**：从 Task 8 的交集出发定位每张菜单的表区（行表、页记录、父描述符、RAM 初始化指针各在哪个位点被哪方写过），把「谁加了几行、行内结构、行号引用」整理进 `docs/analysis/menus-r17.md`；spaf 插行造成的行号位移列出全部受影响引用。
- [ ] **Step 2: 失败测试**：合成小表（3 行原厂 + fenestra 追加 1 行 + spaf 插 1 行）断言合成表 5 行、行序、行号引用重写正确、指针三处全部指向新表；真实数据断言每张菜单合成行数 == 各方声明行数之和减重叠。
- [ ] **Step 3: 实现**，**Step 4: 跑绿**，**Step 5: Commit** `feat: menu row-table synthesis with pointer rewiring`

### Task 14: 身份盖章

**Files:**
- Create: `src/z8aio/identity.py`、`tests/test_identity.py`

**Interfaces:**
- Consumes: 底座 main（BuildID 公式的对照基准）、fenestra 构建源（只读：从 `refs/fenestra-z8` 的 from-stock-v71r7 构建脚本提取 Build ID 计算公式）。
- Produces: `compute_build_id(main: bytes) -> int`（重实现 fenestra 公式）；`stamp_identity(main: bytearray, version="04.06.p0") -> None`（写 0xEB29FC、0x14EAA90、尾身份、模块名、CRC16、Build ID 0x9E060，五处 + BuildID 只此函数写）。

- [ ] **Step 1: 失败测试**：`compute_build_id(底座 main) == 底座镜像实际 Build ID 值`（先从底座 main 读出实际值——此断言验证我们对公式重实现正确）；`stamp_identity` 后重读六处等于期望且 spaf 的 04.47.l1 / card-wav 编号零残留。
- [ ] **Step 2: 实现**，**Step 3: 跑绿**，**Step 4: Commit** `feat: identity stamping with build-id formula validated against base`

### Task 15: 合成器全流水线与冻结

**Files:**
- Create: `src/z8aio/compose.py`、`src/z8aio/envelope.py`、`tests/test_compose.py`（`@slow`）、`build/freeze.json`（产物，gitignored，哈希抄进文档）

**Interfaces:**
- Consumes: Task 4–14 全部产出。
- Produces: `compose(out_dir: Path = Path("build/aio")) -> ComposeResult`（`main: Path, package: Path, report: Path`）；envelope：`repack(main: bytes, stock_package: bytes) -> bytes`（调 `refs/z8-card-wav` 的 `z8cardwav.stack` packer，`sys.path` 注入 `refs/z8-card-wav` 后 import，只调用）。

- [ ] **Step 1: 失败测试**（slow）：跑两次 `compose()` 到不同目录，断言两次 package 逐字节一致（若 packer 内嵌时间戳导致不一致，读其 CLI 找固定日期参数，找不到则以「同日两次一致 + 差异字节定位到日期字段」为过门条件并记录）；断言包长 = 99,051,117 + card-wav 追加量（以 Task 6 实测为准）；MAIN 区与两次一致。
- [ ] **Step 2: 审计断言（同文件测试）**：合成 main 对底座 main 的 diff 恰等于 spaf 层 + card-wav in_main + menus + 链首字 + 身份六处（`assert_single_writer` + 逐 owner 清单比对）；旧 id 3137 在合成镜像 spaf 归属区零残留；`rules.assert_coverage` 对 Task 8 交点全覆盖。
- [ ] **Step 3: 实现 compose**（顺序：底座 → spaf 变换(id 迁移→换窗) → 菜单合成 → 链应用 → card-wav 层 → 身份 → 重封；每步带前像断言与 owner 登记）。
- [ ] **Step 4: 跑绿**（全流水线数分钟），**Step 5: 冻结**：哈希写入 `docs/analysis/freeze-r17.md` + BASELINE.md 附记，**Step 6: Commit** `feat: full compose pipeline, variable-length envelope, freeze hashes`

### Task 16: z8-qemu 引导冒烟

**Files:**
- Create: `src/z8aio/smoke.py`、`tests/test_smoke.py`（`@slow`）、`docs/analysis/smoke-r17.md`

**Interfaces:**
- Consumes: Task 15 的最终 package；`z8-qemu/.local/build/qemu-system-aarch64`。

- [ ] **Step 1: 定位 z8-qemu 冒烟入口**：读 `z8-qemu/README.md` 与 `z8-qemu/tests/`、`z8-qemu/tools/`，找其引导检查套件（Nikon_Z8_RE 记录为 208 项检查、零 panic、零 Z8_UNKNOWN、干净退出的那套）。若套件参数化固件路径，用我们的包；若它内部指向 `.local/firmware`，则把最终包拷贝为 `z8-qemu/.local/firmware/Z_8_0406.aio.bin`（属产物落位，非改代码）。
- [ ] **Step 2: 失败测试**（slow）：`test_boot_smoke_final_package` —— 以最终变长包整体为引导输入跑套件，断言检查全过、零 panic、零 Z8_UNKNOWN、干净退出。这正是变长容器的格式门禁。
- [ ] **Step 3: 最小功能冒烟**：拍摄就绪 + /capture 拍照 + 短录制（仅用 AGENTS.md 允许的自主脚本化采集与已确认按键序列；涉及菜单导航的部分留给 Task 17 人工）。
- [ ] **Step 4: 结果写入 `docs/analysis/smoke-r17.md`**，**Step 5: Commit** `feat: qemu boot smoke gate for final variable-length package`

### Task 17: 人工核验方案与真机分阶段文档

**Files:**
- Create: `docs/manual-verification.md`、`docs/plan-device-stages.md`

**Interfaces:**
- Consumes: 全部前序回执。

- [ ] **Step 1: 写人工核验清单**（按 AGENTS.md 先报方案）：fenestra 主菜单可达、照片菜单行 47 与 spaf a16 行共存、spaf 勾选页标题正常（3137 迁移点）、勾选即刷新、断电保持、单点 AF 框与侦测框共存、快门音类型行 Load WAV 项与 CUS 显示、A–E 恢复、卡上 M2SND 读写、实况照片双工快门音与 CUS 自定义声共存（设计文档第 7 节交互验证项）、FENESTRA 卡文件正常落盘。
- [ ] **Step 2: 写真机分阶段方案**：第 0 步问询（同版本重刷与降级经验、回退版本确认）、第一阶段变长包刷入与回退专项、后续逐功能阶段。
- [ ] **Step 3: 向用户呈报两份文档与冒烟结果，等待人工核验指令**（用户门禁，不可越过）。
- [ ] **Step 4: Commit** `docs: manual verification checklist and device staging plan`
