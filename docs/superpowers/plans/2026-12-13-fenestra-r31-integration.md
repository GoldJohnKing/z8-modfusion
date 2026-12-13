# fenestra-z8 V71.7-r31 整合实施计划

> 面向执行代理：请使用 `subagent-driven-development` 或 `executing-plans` 技能逐任务实施本计划。步骤采用复选框（`- [ ]`）语法追踪。
>
> 修订说明：本计划已按 2026-12-13 三轮独立评审结论定稿（见 `docs/review/2026-12-13-fenestra-r31-integration-independent-audit.md`、`docs/review/2026-12-13-fenestra-r31-integration-round2-adversarial-review.md` 与 `docs/review/2026-12-13-fenestra-r31-integration-round3-release-gate-review.md`）。

目标：在 `z8-modfusion` 中将底座从 `fenestra-z8` V71.7-r17 升级为 V71.7-r31（No-Fenestra Pure EL1），完成四个叠加层适配、z8-qemu 旁路与激活双态冒烟验证，以及 `05.01.p1` / `v1.1.0` 发布链路更新。

架构：按两道关卡推进。第一关卡先固定上游子模块到 `ee81d1801940205261907556d4a2089361e65a97`（与 `a2bd99b4fb63e370a127e4b5fc690d20d4239420` 代码字节完全一致），在本机复现 V71.7-r31 底座并校验 MAIN 与升级包 SHA-256；哈希通过后再进入第二关卡，依次适配 `liveguard`、`menus`、`compose`、对账表、`stringids`、`identity`、`smoke`、合规建卡脚本、`release` 和 `z8aio_gui`，最后按两轮清单更新顺序冻结 `05.01.p1`（真机前 `device_verified = false`）。

技术栈：Python 3.12+（`uv` 管理）、pytest、Unicorn、Capstone、NumPy、PySide6、LLVM 18.1.8 与 LLVM 21.1.8（位于 `tools/`）、QEMU 11.1.1（`z8-qemu/`）、`fsck.exfat`、`tools/preadlog.so`。

设计规格：`docs/superpowers/specs/2026-12-13-fenestra-r31-integration-design.md`（改动基线提交 `f2c4ef92cf60deddad3f2601495a8ad658457e2c`，已于 2026-12-13 获用户批准）。

## 全局约束

- 所有改动在独立工作分支或独立 git worktree 上实施，`f2c4ef92cf60deddad3f2601495a8ad658457e2c` 保持为干净回退点。
- 不修改任何上游子模块源码；`refs/fenestra-z8` 仅更新子模块指向提交 `ee81d1801940205261907556d4a2089361e65a97`，`refs/z8-qemu-ycx81` 保持 `d371ead7b3804a90342a6b57bc5bc3d55124ab62`。
- 底座固定值：`BASE_MAIN_SHA = "34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"`，`BASE_PACKAGE_SHA = "f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5"`，`BASE_BUILD_ID = 0xB99C5FF2`，产物名 `Z_8_0416.bin`，目录 `build/base-r31`（不覆盖 `build/base-r17`）。
- 固件版本与工具版本：`DEFAULT_VERSION = "05.01.p1"`，`TOOL_VERSION = "1.1.0"`，`APP_VERSION = "v1.1.0"`，`APP_FILE_VERSION = "1.1.0.0"`，`MANIFEST_SCHEMA = "z8-modfusion-release/v3"`。
- 身份位点不得触碰 `0x9C5A6`（r31 该位置是运行数据，没有版本字符串）。
- 真机未验证前，`release-manifest.json` 的 `device_verified` 必须为 `false`，套件 README、GUI 界面与帮助页及全部中英文发布文档严禁写「已通过真机验证」或「real-device verified」。
- 凡涉及 z8-qemu 界面交互（V5 到 V10），必须先提交按键步骤与预期画面，获用户明确确认后再执行。
- 依赖与测试全部通过 `uv run` 在项目 `.venv` 内执行，不安装项目外全局包。

## 重点评审关注点

以下八类最容易造成构建中断、测试失效或固件隐患的边界条件，已分别在对应任务中增加测试与硬门禁加以约束：

1. `liveguard` 漂移、测试依赖解耦与桩地址同步：除更新 `wanted()` 地址（`0x4019FB10`）并校验照片模式全局地址 `0xA03BD062C` 读取序列（测漂移 4 字节或破坏加载序列报错）外，Task 2 必须把 `tests/test_liveguard.py:29` 的 `ENGINE_GET_VA` 改为从 `base_main[FEN_RUNTIME_VA + 8]` 动态解码并断言等于 `0x401EC150`（r31 从 `0x401EC1BC` 平移而来），并新增不依赖 `compose()` 的局部 fixture `liveguard_inputs` 与不打桩直接执行真实 r31 `0x401EC150` 路径的 Unicorn 测试（须额外映射 `0xA1171B000` 4 KiB 清零页）；依赖模块级 `composed` 的 7 组全链测试待 Task 3 就位后再在 Task 3 Step 5 与 Task 4 Step 2 全量执行。
2. `menus` 32 钩直通桩签名与 `0x4032E130` 保留防线：若误剔链位或漏剔 32 个直通桩之一，会丢掉 spaf 标题或往 r31 原厂代码里写进死桩跳转；Task 3 用 8 组精确目标偏移与首指令签名校验全部 32 钩，并测任一桩字节被篡改、数量不等于 32 或缺失 `0x4032E130` 时抛错。
3. `_Reconciler.decide` 修复 `0xEB2A01` 身份落地异常的顺序约束与字符串 ID 审计：R4 身份区非 `z8aio/identity` 写者强制跳过必须放在 `if cur == w.new: return "idempotent"` 之后、`if cur == w.old: return "applied"` 之前，严禁破坏 CardWAV 的 3 条幂等记录（`0xEB29FD`、`0x14EAA91`、`0x4E04955`）；同时更新 `src/z8aio/audit/stringids.py` 的 `NFP_ID_CLAIMS = [(0xC41, 0xCB2)]`、将 `R31_ID_CLAIMS` 冲突检查置于 `if v > ID_MAX`（第 229 行）之前避免不可达，并补充 CardWAV 分类表零区边界断言（Task 3、Task 4 覆盖）。
4. 清单 `schema v3` 与 `device_verified` 校验及 Task 6 到 Task 7 零断裂：`load_manifest` 必须拒绝 `v2` 清单、缺失或非布尔 `device_verified`，`_kit_readme` 第 1818 与 1819 两行都受 `device_verified` 控制且为 `False` 时不得出现「已通过真机验证」；Task 6 同步把 3 份 GUI 测试假清单（`tests/test_gui_data.py:109`、`tests/test_gui_controller.py:38`、`tests/test_gui_app.py:90`）升至 `v3` 并加 `device_verified`，同时更新 `tests/test_release_tool.py` 第 29 行与第 1424 到 1444 行套件名与 r31 新残留数字（Task 6 覆盖）。
5. GUI `write_fenestra` 空目录安全清理、31 项功能目录契约（`[9, 10, 3, 2, 5, 2]`）、双向 `device_verified` 状态标签及老卡升级指引：输出目录里若已存在同名 `FENESTRA` 文件、符号链接或目录，`write_fenestra` 必须拒绝覆盖并触发 `_cleanup_partial_out`，`--verify-bundle` 必须验证 `FENESTRA` 是空目录且不含残留文件；主窗口与帮助页左侧栏按 `manifest.device_verified` 双向展示真机验证状态，帮助页补齐老卡（`05.00.p1`）迁移与 `BOOT-Z8.FLAG` 改为 `SAFE.FLAG` 指引且避开测试禁用词（Task 7 覆盖）。
6. `smoke.py` 带卡验证防线与 V3b 兼容：`_validate_card` 置于 `boot_smoke` 与 `execution_probe` 首行（早于工具存在性检查与 `shutil.rmtree`）并校验 MBR 首分区 `start_lba >= 1`（偏移不小于 512 字节）；无卡和带卡均将 `0x401EC470: "chain-r31-handler"` 纳入 6 级链门禁；通过 `read_nf_ctrl` 用 qtest `g.read_bytes(0xA1171B090, 24)` 取代 GDB `m` 命令并在 6 个链断点命中后等待 `boot_phase in (2, 3)` 终态（加长单次 `stream_run` 时长避免 10 秒切片反复重置 `phase=0`），校验 `magic == 0x31464E5A` 后原样返回 `nf_ctrl` 供 V3、V3b、V3c 分别断言，绝不在 `execution_probe` 内写死 `safe_bypass == 0`；模板卡一律复制到临时路径再挂载，禁止就地污染基准卡（Task 5 覆盖）。
7. 合规空目录 exFAT 虚拟卡制作：停用直接调用未修复的 `exfat-inject` 与旧 r17 专用 `embed_fen_card.py`（已实测空目录产出 `DataLength=32` 导致 `fsck.exfat` 退出码 4 必败，且旧脚本硬编码 r17 六文件），新增独立脚本 `tools-src/exfat-inject/build_r31_card.py` 移植上游 `refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/run_nofenestra_qemu.py` 第 101 到 214 行的纯 Python `exfat_put_tree` 算法并修补 0 字节文件条目缺陷，每张虚拟卡必须通过 `fsck.exfat -v` 退出码 0 验收（Task 5 覆盖）。
8. 原厂长度 `05.01.p0` 第一回退包封包防线：只能复用原厂 `Z_8_0311.bin` 解码表调用 `z8cardwav.stack.pack(stock_pkg, fb_eg, "eg2070_0501p0.bi")`（或给 `src/z8aio/envelope.py::repack_package` 新增显式参数 `allow_stock_length=True`），严禁使用 `nikon-fw-key-tool/repack_firmware.py`（不支持改模块名且缺 `--sig sig.json`）或 `z8cardwav.envelope.Package.replace_eg`（因 `CJK_EXT_2` 占用 `0xB10000` 区间必报 `ValueError`），且须经 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 与 `boot_smoke` 双重校验（Task 8 覆盖）。

## 文件结构与职责划分

| 文件 | 变更 | 职责 |
|---|---|---|
| `refs/fenestra-z8` | 更新子模块提交 | 指向 `ee81d1801940205261907556d4a2089361e65a97`（V71.7-r31） |
| `src/z8aio/base.py` | 修改 | 复现 V71.7-r31 底座（`--variant nofenestra`）并校验三个固定值 |
| `src/z8aio/liveguard.py` | 修改 | 更新 `FEN_WANTED_VA = 0x4019FB10` 并补充 `0xA03BD062C` 结构校验 |
| `src/z8aio/menus.py` | 修改 | 校验底座双菜单原厂纯净、8 处 `ASSET_RANGES` 零交叠与 32 钩直通桩签名，提供 `drop_passthrough_hooks` |
| `src/z8aio/compose.py` | 修改 | 第 1 步调用 `drop_passthrough_hooks` 剔除 32 钩并全部记入 `skipped`；在 `_Reconciler.decide` 的 `cur == w.new` 之后、`cur == w.old` 之前增加 R4 身份区非 `z8aio/identity` 强制跳过 |
| `rules/reconciliation.json` | 修改 | 删除不再触发的 32 条 R4 记录（48 减为 16 条），修正第 0 条 `fenestra_word` 与非吸收型回原厂链路，同步清理第 1、2、3、4、6、7、9、11、12、15、16、47 条的旧值与过时描述 |
| `src/z8aio/audit/stringids.py` | 修改 | 同步 r31 注释，将 `NFP_ID_CLAIMS` 更正为 `[(0xC41, 0xCB2)]`，将 `R31_ID_CLAIMS` 冲突检查置于 `v > ID_MAX` 之前，并在 `assert_new_ids` 中增加 CardWAV 分类表零区边界校验 |
| `src/z8aio/chain.py` | 仅改注释 | 同步 r31 链尾 `0x401EC470` 说明 |
| `src/z8aio/identity.py` | 修改 | `DEFAULT_VERSION = "05.01.p1"`，并同步更新第 4 到 20、84 行过时 r17 与 `05.00.p1` 注释 |
| `src/z8aio/audit/report.py` | 修改 | 更新第 19、92 行默认报告路径 `CONFLICT_DOC` 与报告标题，由 `r17` 同步为 `r31` |
| `src/z8aio/harvest/nfp.py` | 修改 | 更新第 24、61 行默认报告路径 `NFP_PARITY_DOC` 与报告标题，由 `r17` 同步为 `r31` |
| `src/z8aio/pcnnp.py` | 仅改注释 | 逻辑零改动，更新第 12、117 行中的 `pcnnp-r17.md` 引用 |
| `src/z8aio/envelope.py` | 可选修改 | 可选为 `repack_package` 新增显式参数 `allow_stock_length: bool = False` 以支持原厂长度回退包（也可在 Task 8 直接调用 `z8cardwav.stack.pack`） |
| `src/z8aio/smoke.py` | 修改 | 给 `boot_smoke` 与 `execution_probe` 增加可选 `card: Path \| None = None`，入口首行校验卡与 `start_lba >= 1`，无卡和带卡均将 `0x401EC470` 纳入 6 级链门禁；提供 `read_nf_ctrl` 用 qtest `g.read_bytes` 读 `0xA1171B090`，带卡等待 `boot_phase in (2, 3)` 并校验 `magic` 后原样返回 `nf_ctrl` |
| `tools-src/exfat-inject/build_r31_card.py` | 新增 | 独立纯 Python 合规 exFAT 虚拟卡制作脚本（移植上游 `exfat_put_tree` 算法并修补 0 字节文件条目缺陷，不修改旧 `embed_fen_card.py`），全部模板卡通过 `fsck.exfat -v` 退出码 0 验收 |
| `src/z8aio/release.py` | 修改 | `TOOL_VERSION = "1.1.0"`、`MANIFEST_SCHEMA = "z8-modfusion-release/v3"`、新增 `Manifest.device_verified: bool` 并控制 `_kit_readme` 第 1818 与 1819 两行文案 |
| `release-manifest.json`、`BASELINE.md` | 修改 | 两轮更新 `05.01.p1` 冻结值、`device_verified: false`、`references.freeze_analysis` 与宿主机 `msyh.ttc` 大小及哈希 |
| `src/z8aio_gui/{__init__,resources,controller,app,__main__,help_window}.py` | 修改 | 升级 `v1.1.0`，删除 6 个卡文件依赖，改为仅创建空 `FENESTRA` 目录，更新 31 项功能目录、老卡迁移说明与双向 `device_verified` 状态标签 |
| `scripts/build_gui_data.py` | 修改 | 删除 6 个卡文件校验与复制，白名单从 24 文件减为 18 文件 |
| `README.md`、`docs/release-user-guide.md`、`docs/release-assets.md`、`docs/feature-catalog.md` | 修改 | 同步中英文 `05.01.p1` / `v1.1.0`、废弃 `fenestra-card-files.zip`、更新菜单入口、老卡迁移与 `SAFE.FLAG` 指引、未真机验证诚实声明 |
| `docs/manual-verification.md` | 修改 | 在 Task 5 Step 5 交互核验（V5 到 V10）之前同步到 r31 / `05.01.p1` 并删除 r17 六文件哈希表（前置到 Task 6 冻结之前，与设计方案 9.9 节一致） |
| `docs/plan-device-stages.md` | 修改 | 在 Task 8 Step 3 真机刷写之前同步到 r31 / `05.01.p1`，更新 D1 到 D7 并补入 D3/D5 三项专项观察 |
| `tests/test_{base,liveguard,menus,stringids,identity,pcnnp,compose,smoke,release_tool,gui_data,gui_controller,gui_app}.py` | 修改 | 与各模块同步更新单元测试、合规性测试与冒烟测试 |

---

### Task 1: 关卡一，底座子模块升级与本机逐字节复现门禁

文件：
- Modify: `refs/fenestra-z8`（子模块提交更新至 `ee81d1801940205261907556d4a2089361e65a97`）
- Modify: `src/z8aio/base.py`
- Test: `tests/test_base.py`

接口：
- Consumes: `src/z8aio/env.py::run_tool`, `src/z8aio/fixtures.py::STOCK_PACKAGE`, `refs/z8-qemu-ycx81` (`d371ead7`)
- Produces:
  - `z8aio.base.BASE_MAIN_SHA: str` (`"34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"`)
  - `z8aio.base.BASE_PACKAGE_SHA: str` (`"f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5"`)
  - `z8aio.base.BASE_BUILD_ID: int` (`0xB99C5FF2`)
  - `z8aio.base.DEFAULT_OUT: Path` (`REPO_ROOT / "build" / "base-r31"`)
  - `z8aio.base.reproduce_base(out_dir: Path = DEFAULT_OUT) -> BaseResult`

- [ ] Step 1：准备隔离分支并把 `refs/fenestra-z8` 推进到 `ee81d1801940205261907556d4a2089361e65a97`

确保在从 `f2c4ef92cf60deddad3f2601495a8ad658457e2c` 切出的新分支或 worktree 上操作。在 `refs/fenestra-z8` 执行 fetch 并 checkout 到 `ee81d1801940205261907556d4a2089361e65a97`；确认 `git -C refs/fenestra-z8 rev-parse HEAD` 输出 `ee81d1801940205261907556d4a2089361e65a97` 且 `git -C refs/fenestra-z8 status --porcelain` 为空。

- [ ] Step 2：写失败测试，更新 `tests/test_base.py`

把 `test_base_reproduces_r17` 改名为 `test_base_reproduces_r31`，并增加快速常量测试 `test_base_constants_match_r31`：

```python
def test_base_constants_match_r31():
    assert base.BASE_MAIN_SHA == "34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"
    assert base.BASE_PACKAGE_SHA == "f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5"
    assert base.BASE_BUILD_ID == 0xB99C5FF2
    assert base.DEFAULT_OUT.name == "base-r31"


@pytest.mark.slow
def test_base_reproduces_r31():
    r = base.reproduce_base()
    assert r.main_sha == base.BASE_MAIN_SHA
    assert r.package_sha == base.BASE_PACKAGE_SHA
    assert r.package.name == "Z_8_0416.bin"
    assert r.package.stat().st_size == 99_051_117
```

- [ ] Step 3：运行快速测试确认失败

Run: `uv run pytest tests/test_base.py -k test_base_constants_match_r31 -v`
Expected: FAIL（`BASE_MAIN_SHA` 仍是 r17 的 `9be010ef...`）

- [ ] Step 4：更新 `src/z8aio/base.py`

更新顶部文档说明与常量（`BASE_MAIN_SHA`、`BASE_PACKAGE_SHA`、`BASE_BUILD_ID`、`DEFAULT_OUT`），将两处 `Z_8_0406.bin` 改为 `Z_8_0416.bin`，并在 `env.run_tool(...)` 参数列表中显式加入 `"--variant", "nofenestra"`（保留 `--core-clang` 指向 `clang-18` 以复现精确 `movie_hook` 哈希）。

- [ ] Step 5：执行关卡一门禁（本机完整构建、校验逐字节哈希并记录宿主机字体指纹）

1. 记录 Stage 3 隐式依赖的宿主机字体文件大小与 SHA-256，供 Task 6 写入 `BASELINE.md`：
   Run: `stat -c %s /mnt/c/Windows/Fonts/msyh.ttc && sha256sum /mnt/c/Windows/Fonts/msyh.ttc`
2. 执行本机底座完整构建与校验：
   Run: `uv run pytest tests/test_base.py -v`
   Expected: 3 passed（`test_base_constants_match_r31`、`test_base_reproduces_r31`、`test_base_receipts_captured`）。`build/base-r31/main.main` 的 SHA-256 严格等于 `34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609`，`build/base-r31/Z_8_0416.bin` 严格等于 `f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5`。
3. 硬止损规则与排查提示：如果这一步哈希不符，立刻停止全部后续任务，保留 `build/base-r31/build.log` 现场并向用户汇报，不继续推进。排查时优先核对两项已知差异点：宿主机 `msyh.ttc` 字体版本是否变动，以及上游 `refs/fenestra-z8` 中同时存在 `work/cardslot_v71r4/cardslot.c`（含 `DRIVE_OVERRIDE @ 0xA1171B068`）与 `build/cardslot_v71r4/cardslot.c` 两份不一致副本，须确认 Stage 0 实际编译的是 `work/` 版本。

- [ ] Step 6：提交关卡一改动

```bash
git add refs/fenestra-z8 src/z8aio/base.py tests/test_base.py
git commit -m "build(base): upgrade fenestra-z8 submodule and base builder to V71.7-r31"
```

---

### Task 2: 适配 Live 录音保护（`liveguard.py`）

文件：
- Modify: `src/z8aio/liveguard.py`
- Test: `tests/test_liveguard.py`

接口：
- Consumes: `z8aio.base.reproduce_base`, `z8aio.fixtures.ensure_stock_main`, `z8aio.harvest.cardwav.harvest_cardwav`, `z8aio.relocate.reencode_branch`
- Produces:
  - `z8aio.liveguard.FEN_RUNTIME_VA = 0x4019F020`
  - `z8aio.liveguard.FEN_WANTED_VA = 0x4019FB10`
  - `z8aio.liveguard.SHIM_VA = 0x40A37000`
  - `z8aio.liveguard.derive_liveguard(base_main: bytes, image: bytes | bytearray, stock: bytes) -> LiveguardSpec`
  - `z8aio.liveguard.apply_liveguard(image: bytearray, spec: LiveguardSpec) -> None`

- [ ] Step 1：写失败测试，更新 `tests/test_liveguard.py`

1. 把硬编码的 `0x4019FB08` 更新为 `0x4019FB10`（第 4、187、243 行）。
2. 更新第 29 行 `ENGINE_GET_VA`：删除写死的 `0x401EC1BC`，改为从 `base_main[FEN_RUNTIME_VA + 8]`（`0x4019F028` 的 `bl` 指令）动态解码分支目标并断言 `== 0x401EC150`（r31 中 `live_ui_engine_get` 已从 `0x401EC1BC` 平移到 `0x401EC150`），并将解码后的地址供原有 Unicorn 桩测试使用。
3. 显式新增不依赖 `compose()` 的局部 fixture `liveguard_inputs`：现有模块级 `composed` fixture 会调用 `compose()`，而 Task 2 阶段 `menus.py` 与 `compose.py` 尚未适配 r31，直接运行全量 `tests/test_liveguard.py` 会撞 `menus.py` 必败。因此新增 `liveguard_inputs` 直接读取 `reproduce_base().main`、`fixtures.ensure_stock_main()` 与 `harvest_cardwav().grown_main` 构造最小测试镜像（以 r31 `base` 为底并拼接 CardWAV 追加区，不调用 `compose()`），供下方两条独立单测使用。
4. 针对「重点评审关注点 #1」新增两条不依赖 `compose()` 的独立单测：
   - `test_derive_liveguard_rejects_missing_photo_mode_load(liveguard_inputs)`：破坏 `wanted()` 内加载 `0xA03BD062C`（照片模式标志）的指令区间，断言 `derive_liveguard` 抛含 `"photo-mode"` 的 `RuntimeError`（同时校验地址漂移 4 字节时立即报错）；
   - `test_liveguard_execution_unpatched_r31_preinit(liveguard_inputs)`：在 `liveguard_inputs` 构造的最小测试镜像副本上执行 `derive_liveguard` 与 `apply_liveguard`，不打桩覆盖 `0x401EC150`，并在 Unicorn 中额外映射 `0xA1171B000`（4 KiB，清零，供真实 r31 `0x401EC150 -> 0x401EC1EC` 读取 `[0xA1171B080]`），直接执行真实 r31 `runtime(0x4019F020) -> 0x401EC150 -> wanted(0x4019FB10)` 路径，模拟启动前未初始化状态，断言 `runtime()` 返回 0、`wanted(0)` 返回 0、自定义快门音路径继续执行且不破坏任何被调者保存寄存器（`x19..x29`、`SP`、`x30`）。

```python
@pytest.fixture(scope="module")
def liveguard_inputs():
    from z8aio import fixtures
    from z8aio.base import reproduce_base
    from z8aio.harvest.cardwav import harvest_cardwav

    base = reproduce_base().main.read_bytes()
    stock = fixtures.ensure_stock_main().read_bytes()
    cw = harvest_cardwav()
    image = bytearray(base) + bytearray(cw.grown_main[len(base) :])
    return {"base": base, "stock": stock, "image": bytes(image)}


def test_derive_liveguard_rejects_missing_photo_mode_load(liveguard_inputs):
    base_bytes = bytearray(liveguard_inputs["base"])
    # 破坏 wanted() 内加载 0xA03BD062C（照片模式标志）的指令区间（保留首条 cbz 与尾部 ret）
    off = liveguard.FEN_WANTED_VA - liveguard.VA_BASE
    for i in range(1, 24):
        struct.pack_into("<I", base_bytes, off + i * 4, 0xD503201F)  # nop
    with pytest.raises(RuntimeError, match="photo-mode"):
        liveguard.derive_liveguard(
            bytes(base_bytes), liveguard_inputs["image"], liveguard_inputs["stock"]
        )
```

- [ ] Step 2：运行不依赖 `compose()` 的独立单测确认失败

Run: `uv run pytest tests/test_liveguard.py -k "missing_photo_mode_load or unpatched_r31_preinit" -v`
Expected: FAIL（`FEN_WANTED_VA` 仍为 `0x4019FB08`，且缺少 `photo-mode` 校验；此处暂不运行依赖 `composed` 的用例，避免受 Task 3 尚未更新的 `menus.py` 阻塞）

- [ ] Step 3：修改 `src/z8aio/liveguard.py`

1. 将 `FEN_WANTED_VA` 由 `0x4019FB08` 改为 `0x4019FB10`，更新顶部注释说明。
2. 在 `derive_liveguard` 第 3 步检查 `wanted()` 首条 `cbz x0, <ret>` 后，扫描 `[FEN_WANTED_VA, wt)` 指令字，解码其中的 `movz` / `movk` 序列（对任一通用寄存器），断言存在构造 `0xA03BD062C`（照片模式标志地址）的常数加载序列，否则抛出含 `"photo-mode"` 的 `RuntimeError`。

- [ ] Step 4：运行不依赖 `compose()` 的 `liveguard` 独立单测验证通过

Run: `uv run pytest tests/test_liveguard.py -k "missing_photo_mode_load or unpatched_r31_preinit" -v`
Expected: PASS（两项独立单测全部通过，验证 `photo-mode` 守卫、动态解码 `0x401EC150` 与映射 `0xA1171B000` 后的真实 r31 未打桩 Unicorn 路径）。依赖模块级 `composed` fixture 的 7 组全链 Unicorn 与结构测试待 Task 3 完成 `menus.py` 与 `compose.py` 改造后，在 Task 3 Step 5 验证并在 Task 4 Step 2 连同全套核心单测一并执行。

- [ ] Step 5：提交

```bash
git add src/z8aio/liveguard.py tests/test_liveguard.py
git commit -m "fix(liveguard): update r31 wanted() address to 0x4019FB10 and guard photo-mode load"
```

---

### Task 3: 重写菜单、直通桩剔钩、对账规则与字符串审计（`menus.py`、`compose.py`、`rules/reconciliation.json`、`stringids.py`）

文件：
- Modify: `src/z8aio/menus.py`
- Modify: `src/z8aio/compose.py`
- Modify: `rules/reconciliation.json`
- Modify: `src/z8aio/audit/stringids.py`
- Modify: `src/z8aio/chain.py`（仅注释）
- Test: `tests/test_menus.py`, `tests/test_rules.py`, `tests/test_stringids.py`, `tests/test_compose.py`（针对 `_Reconciler.decide` 单元测试）

接口：
- Consumes: `z8aio.harvest.spaf.SpafLayer`, `z8aio.writeset.diff_images`
- Produces:
  - `z8aio.menus.KEEP_HOOK_SITE = 0x4032E130`
  - `z8aio.menus.PASSTHROUGH_STUB_SIGNATURES: dict[int, tuple[int, ...]]`（8 个 `core_lite.bin` 相对偏移到首指令字元组）
  - `z8aio.menus.derive_menu_dispositions(base_main: bytes, stock_main: bytes, spaf: SpafLayer) -> MenuDispositions`
  - `z8aio.menus.drop_passthrough_hooks(spaf: SpafLayer, dispositions: MenuDispositions | None = None) -> tuple[SpafLayer, list[Write]]`（精确剔除 32 钩，仅留 `0x4032E130`，并返回新层与被剔除的 32 条 `Write`）
  - `z8aio.compose._Reconciler.decide`：在 `cur == w.new` 之后、`cur == w.old` 之前对 R4 身份区非 `z8aio/identity` 写者返回 `"skip"`
  - `z8aio.audit.stringids.NFP_ID_CLAIMS = [(0xC41, 0xCB2)]`、`R31_ID_CLAIMS = [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]` 及 `assert_new_ids` 的 CardWAV 分类表零区边界断言

`core_lite.bin` 的 8 组直通桩签名（合计 32 钩，全部已从 `refs/z8-single-point-subject-detection/data/core_lite.bin` 核对）：

| core 相对偏移 | 挂钩数 | 符号 | 首指令字签名（小端 u32） |
|---|---:|---|---|
| `0x000` | 1 | `fx_z8_menu_page` | `(0x7100181F, 0x54000069, 0xAA1F03E0, 0xD65F03C0)` |
| `0x0C8` | 1 | `fx_z8_menu_navigate` | `(0x14000124,)` |
| `0x0CC` | 1 | `fx_z8_system_dispatch` | `(0x1400011B,)` |
| `0x0D0` | 5 | `fx_native_ui_poll_native` | `(0x90000008, 0xF942F101, 0xD61F0020)` |
| `0x0DC` | 5 | `fx_native_ui_wait_native` | `(0x90000008, 0xF942F500, 0xD61F0000)` |
| `0x0E8` | 9 | `fx_z8_font_enter` | `(0xD503201F, 0x10002461, 0xAA1F03E0, 0xAA1F03E2)` |
| `0x100` | 9 | `fx_z8_font_leave` | `(0xD503201F, 0x100023A1, 0xAA1F03E0, 0x14000041)` |
| `0x110` | 1 | `fx_z8_font_line_metrics` | `(0xAA0203E4, 0xAA0103E3, 0xD503201F, 0x100022E1)` |

- [ ] Step 1：写失败测试，更新 `tests/test_menus.py`、`tests/test_stringids.py` 与 `tests/test_compose.py`

1. `tests/test_menus.py`：保留 2 个原厂路径的 Unicorn 执行级测试（`test_nav_stock_target_enters_stock_body`、`test_menu_page_serves_spaf_row`），删除 2 个 Fenestra 专属路径测试（`test_nav_fenestra_special_target`、`test_menu_page_fenestra_special_id_short_circuits`）。静态测试覆盖：
   - `test_base_menu_sites_match_stock`：验证 r31 底座 `0x403DB694` 起 16 条指令（64 B）与 `0x403AF53C` 起 `0x2000` B 与原厂逐字节一致；
   - `test_spaf_menu_assets_no_base_overlap`：验证 `ASSET_RANGES` 8 处区间与 r31 零交叠；
   - `test_passthrough_hooks_signature_and_count`：验证 `drop_passthrough_hooks` 恰好剔除 32 钩，仅剩 `0x4032E130`；
   - 针对「重点评审关注点 #2」新增两条负向测试：`test_derive_rejects_corrupted_passthrough_stub`（篡改 `core` 任一直通桩入口字后抛 `RuntimeError`）与 `test_drop_passthrough_hooks_rejects_missing_keep_site`（传入不含 `0x4032E130` 或钩数不为 33 的层时抛 `RuntimeError`）。
2. `tests/test_compose.py`：新增不依赖完整合成的 `_Reconciler.decide` 单元测试，构造位于 R4 身份区（`0xEB2A01`）且 `cur == w.old`、`owner = "cardwav"` 的 `Write`，断言 `decide` 返回 `"skip"`；再构造同区 `cur == w.new`、`owner = "cardwav"` 的 `Write`（模拟 `0xEB29FD`、`0x14EAA91`、`0x4E04955`），断言 `decide` 仍返回 `"idempotent"`，同时构造 `owner = "z8aio/identity"` 时仍返回 `"applied"`。
3. `tests/test_stringids.py`：新增断言检查 `NFP_ID_CLAIMS == [(0xC41, 0xCB2)]`、`R31_ID_CLAIMS == [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]`，并补测：
   - 传入落入 `0xC52..0xCB1` 的 ID 时按 NFP 区间报错拒绝；传入落入 `0x1F40..0x1F4A` 或 `0x1F50..0x1F6F` 的 ID 时按 r31 保留区间报错拒绝（确认该检查先于 `v > ID_MAX` 执行，不会被 `12-bit` 报错抢先截走）；
   - `class_table_off + 0x1F70 > 0x4E0C000` 时 `assert_new_ids` 抛 `RuntimeError`；
   - `image[class_table_off + 0x1F40 : class_table_off + 0x1F70]` 中任一字节非零时 `assert_new_ids` 抛 `RuntimeError`。

- [ ] Step 2：运行测试确认失败

Run: `uv run pytest tests/test_menus.py tests/test_stringids.py -v`
Expected: FAIL（`drop_passthrough_hooks`、`R31_ID_CLAIMS` 与新断言尚未实现）

- [ ] Step 3：修改 `src/z8aio/menus.py`

1. 删除 r17 专属常量（`FEN_PAGE_VENEER`、`FEN_NAV_HANDLER`、`NAV_FALLBACK_VENEER`、`SPECIAL_LO`、`SPECIAL_HI`），保留 `MENU_PAGE_SITE`、`MENU_NAV_SITE`、`STOCK_BODY_WINDOW`、`ASSET_RANGES`，新增 `KEEP_HOOK_SITE = 0x4032E130`、`EXPECTED_PASSTHROUGH_COUNT = 32` 与上表 8 组 `PASSTHROUGH_STUB_SIGNATURES`。
2. `derive_menu_dispositions(base_main, stock_main, spaf)` 依次执行三条校验：
   - 底座 `0x403DB694` 起 64 B（16 条指令）与 `0x403AF53C` 起 `0x2000` B 与原厂逐字节一致；
   - `ASSET_RANGES` 8 处区间在 `diff_images(stock_main, base_main, "fenestra")` 中交叠数为 0；
   - 遍历 `spaf.hooks`（重定位后），确认恰好 1 条在 `KEEP_HOOK_SITE`（`0x4032E130`），其余 32 条全部解码为 `b`/`bl` 指向 `core_va + off` 且 `off in PASSTHROUGH_STUB_SIGNATURES`，且 `core.data` 中对应偏移处的指令字前缀与签名逐字相符。
3. 实现 `drop_passthrough_hooks(spaf, dispositions=None) -> tuple[SpafLayer, list[Write]]`：仅保留 `offset == KEEP_HOOK_SITE - VA_BASE` 的 1 条钩子，断言剔除数恰好为 32 且保留数恰好为 1，返回 `(dataclasses.replace(spaf, hooks=kept), dropped)`。

- [ ] Step 4：更新 `src/z8aio/compose.py`、`rules/reconciliation.json`、`src/z8aio/audit/stringids.py` 及注释

1. `src/z8aio/compose.py`：
   - 第 56 行与第 342 到 358 行：导入并调用 `spaf, dropped_hooks = drop_passthrough_hooks(spaf, menu_disp)`，将 `dropped_hooks`（32 条）全部 `_register(skipped, "spaf", h)`。保持剔钩发生在 `relocate(spaf, plan)` 之后。
   - `_Reconciler.decide`（第 266 到 302 行）：针对「重点评审关注点 #3」，在 `if cur == w.new: return "idempotent"` 之后、`if cur == w.old: return "applied"` 之前，增加 R4 身份区非 `z8aio/identity` 写者拦截。当 `owner != "z8aio/identity"` 且写入范围 `[w.offset, w.offset + len(w.new))` 内的每个字节都在 `self.byte_entry` 中存在对应条目，并且每个条目均满足 `entry.rule == "R4"` 且 `"z8aio/identity" in entry.parties` 时，直接返回 `"skip"`。严禁把该段拦截放到 `if cur == w.new: return "idempotent"` 之前，以免把 CardWAV 的 `0xEB29FD`、`0x14EAA91`、`0x4E04955` 三条幂等记录改判为 `skipped`。
2. `rules/reconciliation.json`：
   - 删除 0 起始编号第 10、13、14、17 到 45 条（共 32 条，剩余 16 条）。
   - 第 0 条（`va:0x4032E130`）：将 `expected.fenestra_word` 改为 `"17faf8d0"`、`expected.fenestra_handler` 改为 `"0x401EC470"`，并将原失实的「fenestra 处理器是吸收型……链上没有一方跳到 0x4032E134」改写为 r31 纯 EL1 处理器 `0x401EC470` 的真实链路（命中则处理，未命中则弹出 48 字节栈帧恢复 `w0..x3` 后尾跳 `0x401FDE38` 重放首条指令回到原厂 `0x4032E134`）。
   - 同步更新与清理全部保留条目中的旧值与过时描述：第 1 条（将「r17 底座」改为「r31 底座」）；第 2、3、4、16 条（将 `05.00.p1` 改为 `05.01.p1`，含 `expected.final`）；第 6 条（清理过时的 Fenestra `0xCB6` 模块页旧描述，更新为 r31 规则并兼顾 `NFP_ID_CLAIMS` 与 `R31_ID_CLAIMS`）；第 7 条（说明改为 r31 显示库与扩展菜单占用该区间，清理「r17 占用图」旧文）；第 9、11、12 条（清理过时的 `menus-r17.md` 引用，改为对应 r31 整合分析与设计规格）；第 15 条（将 `expected.base_build_id` 与 `action` 文本中的旧值 `0x03492697` 一并改为 `0xB99C5FF2`）；以及第 47 条（将 `expected.fen_wanted` 与 `action` 文本中的旧地址 `0x4019FB08` 一并改为 `0x4019FB10`）。
3. `src/z8aio/audit/stringids.py`（及 `src/z8aio/chain.py` 第 5 行注释更新 `0x401FF134` 为 `0x401EC470`）：
   - 更新第 33 行及顶部注释，将 `0x401FF134` 改为 `0x401EC470`，并注明 SPAF `core_lite.bin` 仍保留对 `0xC40` 的空串拦截。
   - 将 `NFP_ID_CLAIMS` 从 `[(0xC41, 0xC52)]` 改为 `[(0xC41, 0xCB2)]`，新增 `R31_ID_CLAIMS = [(0x1F40, 0x1F4B), (0x1F50, 0x1F70)]`。
   - 在 `assert_new_ids` 中，必须将 `R31_ID_CLAIMS`（`0x1F40..0x1F4B`、`0x1F50..0x1F70`）冲突检查放在 `if v > ID_MAX`（`0xFFF`，第 229 行）之前，否则所有落入 `R31_ID_CLAIMS` 的值都会先触发 `12-bit` 报错导致新检查分支不可达；随后继续执行 `v > ID_MAX` 与 `FIXED_ID_CLAIMS` 冲突检查。
   - 在 `assert_new_ids` 中新增 CardWAV 分类表零区边界断言：验证 `class_table_off + 0x1F70 <= 0x4E0C000`（不越入 CardWAV `0x44F6C000` 代码单元）且 `image[class_table_off + 0x1F40 : class_table_off + 0x1F70]` 全零，否则抛 `RuntimeError`。

- [ ] Step 5：运行菜单、规则、字符串审计、全链 `nraw` / `liveguard` 与对账单测

Run: `uv run pytest tests/test_menus.py tests/test_rules.py tests/test_chain.py tests/test_stringids.py tests/test_nraw.py tests/test_liveguard.py -v`
同时运行新增的 `_Reconciler.decide` 快速单测：
Run: `uv run pytest tests/test_compose.py -k reconciler -v`
Expected: PASS（此时 Task 2 的 `liveguard.py` 与 Task 3 的 `menus.py`、`compose.py`、`rules/reconciliation.json` 均已就位，`compose()` 已可跑通，因此依赖模块级 `composed` fixture 的 `tests/test_nraw.py` 与 `tests/test_liveguard.py` 全部 7 组全链 Unicorn 测试连同 2 个菜单原厂路径 Unicorn 测试、`test_rules.py`、`test_stringids.py` 与 `_Reconciler.decide` 顺序断言均可在此处全部验证通过）

- [ ] Step 6：提交

```bash
git add src/z8aio/menus.py src/z8aio/compose.py rules/reconciliation.json src/z8aio/chain.py src/z8aio/audit/stringids.py tests/test_menus.py tests/test_stringids.py tests/test_compose.py
git commit -m "refactor(menus,compose,stringids): drop 32 passthrough hooks, guard R4 identity skip order and update r31 string ID bounds"
```

---

### Task 4: 身份改版 `05.01.p1` 与全流水线合成验证

文件：
- Modify: `src/z8aio/identity.py`
- Modify: `src/z8aio/audit/report.py`（AUD-P3-01 过时 `r17` 默认报告路径与标题清理）
- Modify: `src/z8aio/harvest/nfp.py`（AUD-P3-01 过时 `r17` 默认报告路径与标题清理）
- Modify: `src/z8aio/pcnnp.py`（AUD-P3-01 仅清理第 12、117 行注释与错误提示，逻辑零改动）
- Test: `tests/test_identity.py`, `tests/test_pcnnp.py`, `tests/test_compose.py`, `tests/test_nfp_parity.py`, `tests/test_liveguard.py`

接口：
- Consumes: Task 1 `reproduce_base()`, Task 2 `derive_liveguard()`, Task 3 `drop_passthrough_hooks()` 与 `_Reconciler.decide`
- Produces:
  - `z8aio.identity.DEFAULT_VERSION = "05.01.p1"`
  - `build/aio/main.main`（81,856,277 B）、`build/aio/Z_8_AIO_0501p1.bin`（99,099,685 B）、`build/aio/report.json`

- [ ] Step 1：更新 `src/z8aio/identity.py`、清理 AUD-P3-01 过时路径与注释，并同步测试中的版本、基线与对账断言

1. `src/z8aio/identity.py`：第 44 行将 `DEFAULT_VERSION` 改为 `"05.01.p1"`（保持 6 处位点偏移不变，不触碰 `0x9C5A6`），并同步更新第 4 到 20 行与第 84 行中写死的 r17（`0x03492697`、`04.06`）与 `05.00.p1` 注释及示例（AUD-P3-01）。
2. 清理其余三处辅助模块中写死的 `r17` 默认路径与注释（AUD-P3-01）：
   - `src/z8aio/audit/report.py` 第 19、92 行：将默认输出路径 `CONFLICT_DOC`（`conflicts-r17.md`）与报告标题同步为 r31，防止生成分析报告时误覆盖旧 r17 文档；
   - `src/z8aio/harvest/nfp.py` 第 24、61 行：将默认输出路径 `NFP_PARITY_DOC`（`nfp-parity-r17.md`）与报告标题同步为 r31；
   - `src/z8aio/pcnnp.py` 第 12、117 行：保持全部模型替换逻辑零改动，仅同步注释与失配提示中的 `pcnnp-r17.md` 引用。
3. `tests/test_identity.py` 逐行更新全部必改位置：
   - 第 26 行：`BASE_BUILD_ID == 0xB99C5FF2`（同步第 25 行注释为 r31）；
   - 第 43 行与第 48 到 55 行：`test_pub_ver_encoding_formula` 保持三套参照编码并可补测 `"04.16"`；`test_stamp_identity_reproduces_base_values` 由 `version="04.06.p0"` 改为 `version="04.16.p0"`（r31 底座实际版本为 `04.16.p0`）；
   - 第 84 到 86 行与第 141 到 146 行：默认版本断言由 `"05.00"` / `"05.00.p1"` / `b"Ver.05.00.p1\x00"` 改为 `"05.01"` / `"05.01.p1"` / `b"Ver.05.01.p1\x00"`（同步第 81、143 行注释）。
4. `tests/test_pcnnp.py` 第 276 到 285 行：把 `05.00.p1` 断言改为 `05.01.p1`。
5. `tests/test_compose.py` 逐行更新：
   - 第 259 到 275 行：把 `05.00`、`05.00.p1`、`Ver.05.00.p1\x00` 更新为 `05.01`、`05.01.p1`、`Ver.05.01.p1\x00`；将第 323、328、374、380 四行中的 `eg2070_0500p1.bi` 全部更新为 `eg2070_0501p1.bi`；
   - 第 283 行：底座 Build ID 参照从 `0x03492697` 更新为 `0xB99C5FF2`；
   - 第 285 到 292 行：删除原断言 `0x403DB694` 与 `0x403AF53C` 为 Fenestra 分支的代码，改为断言合成镜像在这两处与原厂 `stock` 逐字节相等；
   - 第 554 到 585 行及新增断言检查：`len(result.skipped["spaf"]) == 41`、`len(result.applied["cardwav"]) == 29`（即 `cardwav.in_main` 落地 27 条加 `compose.py` 第 454 到 461 行 `cardwav.appended` 2 条）、`len(result.skipped["cardwav"]) == 6`、`len(result.idempotent["cardwav"]) == 4`（保持 `[0x1CE130, 0xEB29FD, 0x14EAA91, 0x4E04955]`）、总登记数 `total == 155`（`cardwav` 合计 `29 + 6 + 4 = 39`，加 `spaf` 100、自有 11、`pcnnp` 5）、`applied["cardwav"]` 与 `IDENTITY_SITES` 零交叠，以及合成镜像与 `build/base-r31/main.main` 的全部差异字节严格落在各层已登记写入范围内。

- [ ] Step 2：运行端到端合成并执行第 13.1 节全部静态检查与核心单测（含全量 `test_liveguard.py`）

Run: `uv run pytest tests/test_identity.py tests/test_nfp_parity.py tests/test_pcnnp.py tests/test_compose.py tests/test_liveguard.py tests/test_audit.py tests/test_ramalias.py tests/test_relocate.py tests/test_stringids.py tests/test_windows.py tests/test_writeset.py -v`
Expected: PASS（全部通过，包括双跑逐字节一致、`nikon-fw-key-tool` 独立解封、NFP 缺口 0、spaf 跳过 41 条、`applied["cardwav"] == 29`（`in_main` 27 加 `appended` 2）且与身份位点零交叠、`cardwav` 跳过 6 条与幂等 4 条、总计 155 条、`tests/test_liveguard.py` 全部 9 组单测含依赖 `composed` 的 7 组全链 Unicorn 测试绿灯、RAM 别名跨层引用 0、启动拷贝终点 `0x40C00000 >= 0x40A37024`、反汇编链尾指向 `0x401EC470`）。

- [ ] Step 3：生成并记录 `05.01.p1` 合成产物到 `build/aio/`

Run: `uv run python -c "from pathlib import Path; from z8aio.compose import compose; r = compose(Path('build/aio')); print(r.main_sha256, r.package_sha256, hex(r.build_id))"`
Expected: 正常输出 `build/aio/main.main`、`build/aio/Z_8_AIO_0501p1.bin` 的 SHA-256 与新的 `build_id`，并写入 `build/aio/report.json`。记下这三个精确值供 Task 6 使用。

- [ ] Step 4：提交

```bash
git add src/z8aio/identity.py src/z8aio/audit/report.py src/z8aio/harvest/nfp.py src/z8aio/pcnnp.py tests/test_identity.py tests/test_pcnnp.py tests/test_compose.py
git commit -m "feat(compose): compose 05.01.p1 on V71.7-r31 base and verify static/determinism gates"
```

---

### Task 5: 扩展 `smoke.py`、合规建卡工具、自动化冒烟（V1 到 V4）与交互核验（V5 到 V10）

文件：
- Modify: `src/z8aio/smoke.py`
- Add: `tools-src/exfat-inject/build_r31_card.py`（独立纯 Python 合规 exFAT 虚拟卡制作脚本，移植上游 `refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/run_nofenestra_qemu.py` 第 101 到 214 行的 `exfat_put_tree` 算法并修补 0 字节文件条目缺陷；不修改旧 r17 专用 `embed_fen_card.py`）
- Modify: `docs/manual-verification.md`（在 Step 5 交互核验前同步到 r31 / `05.01.p1`，删除 r17 六文件哈希表）
- Test: `tests/test_smoke.py`

接口：
- Consumes: Task 4 `build/aio/main.main`, `z8-qemu/tools/run_native.py`, `z8-qemu/tools/virtual_card.py`, `z8-qemu/.local/blank-card.raw`
- Produces:
  - `z8aio.smoke.NF_CTRL_VA = 0xA1171B090`
  - `z8aio.smoke.NF_CTRL_MAGIC = 0x31464E5A`
  - `z8aio.smoke.NF_MOD_ALL = 0x3F`
  - `z8aio.smoke.read_nf_ctrl(guest) -> dict`（通过 qtest `guest.read_bytes(NF_CTRL_VA, 24)` 读取并解包 `Z8NfControlState` 6 个小端 u32）
  - `z8aio.smoke.boot_smoke(main: Path, out_dir: Path, seconds: int = 120, card: Path | None = None) -> SmokeResult`
  - `z8aio.smoke.execution_probe(main: Path, out_dir: Path, seconds: int = 150, card: Path | None = None, expect_active: bool | None = None) -> dict`（无卡和带卡均将 `0x401EC470: "chain-r31-handler"` 纳入 6 级链门禁；带卡时通过 `read_nf_ctrl` 等待 `boot_phase in (2, 3)` 终态并校验 `magic == 0x31464E5A` 后将 `nf_ctrl` 原样返回）
  - 3 张只读自动化基准模板卡与 2 张交互核验模板卡（均位于 `build/cards/` 且经 `fsck.exfat -v` 退出码 0 验收）

- [ ] Step 1：写失败测试，更新 `tests/test_smoke.py`

1. 针对「重点评审关注点 #6」扩展快速单元测试（不启 QEMU）：
   - `test_boot_smoke_rejects_missing_or_invalid_card(tmp_path)`：同时遍历 `boot_smoke` 与 `execution_probe` 两个入口，覆盖缺失文件、全零非 MBR 文件、无 MBR 裸 exFAT 分区镜像（前 512 字节含 `b"EXFAT   "` 与末两字节 `0x55 0xAA`，但首分区起始 LBA 为 0）及含逗号路径；在 `out_dir` 已存在且含标记文件 `keep.txt` 时，两者都必须先抛 `ValueError` 且不得删除 `out_dir` 与 `keep.txt`。
   - `test_read_nf_ctrl_via_qtest_read_bytes()`：用假 Guest 对象测试 `read_nf_ctrl(guest)`，验证其调用 `g.read_bytes(0xA1171B090, 24)`（不调用 `g.rsp`），正确解包 6 个小端 u32（`magic`、`boot_phase`、`safe_bypass`、`bypass_reason`、`enabled_mask`、`active_drive`），并在返回字节长度不足 24 时立刻抛 `RuntimeError`。

```python
def test_boot_smoke_rejects_missing_or_invalid_card(tmp_path):
    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("do-not-delete", encoding="utf-8")

    bad_card = tmp_path / "bad.raw"
    bad_card.write_bytes(b"\x00" * 1024)

    bare_exfat = bytearray(1024)
    bare_exfat[3:11] = b"EXFAT   "
    bare_exfat[510:512] = b"\x55\xaa"
    bare_card = tmp_path / "bare-exfat.raw"
    bare_card.write_bytes(bytes(bare_exfat))

    comma_card = tmp_path / "a,b.raw"
    comma_card.write_bytes(b"\x00" * 1024)

    for fn in (boot_smoke, execution_probe):
        for card_path in (tmp_path / "missing.raw", bad_card, bare_card, comma_card):
            with pytest.raises(ValueError, match="exFAT|MBR|LBA|comma|card"):
                fn(dummy_main, existing_out, card=card_path)
            assert marker.is_file()
```

2. 同步更新 `tests/test_smoke.py` 第 53 到 60 行 `test_execution_probe_chain_sites` 的链门禁集合，加入 `"chain-r31-handler"`（共 6 级链门禁）。
3. 增加 3 条必填 `slow` 带卡验证用例（与设计方案 13.3 节完全对齐；每条测试都必须先把基准模板卡从 `build/cards/` 复制到 `tmp_path` 独立副本再挂载，禁止就地污染基准卡）：
   - V3（`test_boot_smoke_and_probe_with_empty_fenestra_card(tmp_path)`）：复制 `build/cards/fen-empty-r31.raw` 分别传给 `boot_smoke` 与 `execution_probe`，断言 6 级链含 `chain-r31-handler` 全命中、`nf_ctrl["magic"] == 0x31464E5A`、`nf_ctrl["boot_phase"] == 2`、`nf_ctrl["safe_bypass"] == 0`、`nf_ctrl["enabled_mask"] == 0x3F`；
   - V3b（`test_execution_probe_with_safe_flag_enters_bypass(tmp_path)`）：复制含 `FENESTRA/SAFE.FLAG` 的模板卡 `build/cards/fen-safe-r31.raw` 传给 `execution_probe`，断言 6 级链含 `chain-r31-handler` 全命中、`nf_ctrl["magic"] == 0x31464E5A`、`nf_ctrl["boot_phase"] == 3`、`nf_ctrl["safe_bypass"] == 1`、`nf_ctrl["enabled_mask"] == 0`；
   - V3c（`test_execution_probe_with_legacy_r17_card_activates(tmp_path)`）：复制含 r17 旧 `STARTUP-Z8.0`、5 个 `.wlm` 与既有 `*.CFG`（无 `SAFE.FLAG`）的老卡模板 `build/cards/fen-legacy-r17.raw` 传给 `execution_probe`，断言 6 级链全命中且 r31 正常激活（`nf_ctrl["magic"] == 0x31464E5A`、`nf_ctrl["boot_phase"] == 2`、`nf_ctrl["safe_bypass"] == 0`、`nf_ctrl["enabled_mask"] == 0x3F`）。

- [ ] Step 2：运行快速测试确认失败

Run: `uv run pytest tests/test_smoke.py -k "rejects_missing or read_nf_ctrl" -v`
Expected: FAIL（`boot_smoke` 与 `execution_probe` 尚无 `card` 参数，且 `read_nf_ctrl` 辅助函数尚未定义）

- [ ] Step 3：修改 `src/z8aio/smoke.py`

1. `_validate_card(card: Path) -> Path` 必须在 `boot_smoke` 与 `execution_probe` 的入口首行执行（早于 `VENV_PY`/`QEMU_BIN` 存在性检查与 `shutil.rmtree(out_dir)`）。检查项依次为：`card.is_file()`、解析后的绝对路径不含 `,`、MBR 前 512 字节末两字节为 `0x55 0xAA`、首分区起始 LBA `start_lba = struct.unpack_from("<I", header, 454)[0]` 满足 `start_lba >= 1`（偏移不小于 512 B），并且该偏移处读取的 512 字节中 `boot[3:11] == b"EXFAT   "`；任一不满足即抛含 `"card"` 的 `ValueError`。
2. 新增 `read_nf_ctrl(guest) -> dict`：彻底改用 qtest `guest.read_bytes(NF_CTRL_VA, 24)` 读取 `Z8NfControlState`（严禁调用 `guest.rsp("ma1171b090,18")`；`z8-qemu/qemu/nikon-z8-lab.c` 明确标注 gdbstub 在 qmp 密集阶段会卡住）。返回字节数不等于 24 时立刻抛 `RuntimeError`，否则用 `struct.unpack("<6I", raw)` 解包为 `magic`、`boot_phase`、`safe_bypass`、`bypass_reason`、`enabled_mask`、`active_drive` 返回。
3. `boot_smoke(..., card: Path | None = None)`：入口首行当 `card is not None` 时调用 `card_path = _validate_card(card)`，后续给 `run_native.py` 命令行追加 `["--card", str(card_path)]`。
4. `execution_probe(..., card: Path | None = None, expect_active: bool | None = None)`：
   - 入口首行当 `card is not None` 时调用 `card_path = _validate_card(card)`。在构造 `full_guest.Guest` 之后、`rom_inputs.attach(g)` 之前调用 `virtual_card.attach(g, card_path, playback=False, native_mcu=False)`（与 `z8-qemu/tools/run.py` 第 64 到 65 行顺序一致）。
   - 在 `PROBE_SITES`（共 9 个位点）与 `chain_gates`（共 6 个链门禁）中统一加入 `0x401EC470: "chain-r31-handler"`（无卡和带卡均将 `0x401EC470` 纳入 6 级链门禁；无卡旁路和带卡激活态下 `0x4032E130` 文本链都会执行到 `0x401EC470`）。
   - 当 `card is not None` 且 6 个链断点均已命中并摘除后，立即调用 `read_nf_ctrl(g)`；若 `nf_ctrl["boot_phase"] not in (2, 3)`（仍处于 `PENDING=0` 或 `PROBING=1`），在剩余时间预算内执行有界流式推进等待，单次 `stream_run` 时长加长到 30 到 40 秒墙钟（确保单次推进大于等于 3 秒虚拟时间以覆盖 `ext_cfg.c:1216` 卡探测窗口，避免 10 秒切片反复重置 `phase=0`），每轮停机后调用 `read_nf_ctrl(g)` 检查，直到 `boot_phase in (2, 3)` 或超出时间预算抛 `RuntimeError`。
   - 终态校验只校验 `nf_ctrl["magic"] == NF_CTRL_MAGIC`（`0x31464E5A`）与 `nf_ctrl["boot_phase"] in (2, 3)`，随后将 `nf_ctrl` 原样写入返回字典（若调用方显式传入 `expect_active=True` 或 `expect_active=False` 再按需核对激活态或旁路态）。严禁在 `execution_probe` 内部对所有 `card is not None` 写死 `safe_bypass == 0`，以免阻塞 V3b 负向旁路校验；由测试按场景分别断言：V3 断言 `boot_phase == 2`、`safe_bypass == 0`、`enabled_mask == 0x3F`；V3b 断言 `boot_phase == 3`、`safe_bypass == 1`、`enabled_mask == 0`；V3c 断言 `boot_phase == 2`、`safe_bypass == 0`、`enabled_mask == 0x3F`。

- [ ] Step 4：实现独立合规纯 Python 建卡工具并运行自动化冒烟 V1 到 V4

1. 明确禁令：停用直接调用未修复的 `tools/exfat-inject/exfat-inject` 与旧 r17 专用 `tools-src/exfat-inject/embed_fen_card.py` 制作空目录卡，不再修改旧 `embed_fen_card.py`。第二轮已在 `/tmp/opencode` 实测确认，`exfat-inject` 会把空目录 `DataLength` 写成 `32`，导致 `fsck.exfat` 报 `directory size 32 is not divisible by 131072` 并以退出码 4 失败；旧 `embed_fen_card.py` 既无修正逻辑又硬编码 r17 六文件断言。
2. 独立制卡子步骤：新增独立脚本 `tools-src/exfat-inject/build_r31_card.py`，移植上游 `refs/fenestra-z8@ee81d180:research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/verify_nf/run_nofenestra_qemu.py` 第 101 到 214 行的 `exfat_put_tree` 算法，直接写入 `DataLength = ValidDataLength = cluster_size` 与正确的 16 位条目集校验和；移植时必须明确修补原脚本的 0 字节文件条目缺陷（当 `len(val) == 0` 时设 `first_cluster = 0`、Stream Extension `flags = 0x01` 且不分配数据簇；写入 `SAFE.FLAG` 时使用非空内容 `b"SAFE\n"`）。脚本支持从 `z8-qemu/.local/blank-card.raw` 复制输出整盘镜像，注入空 `FENESTRA/` 目录及可选附加目录与文件。
3. 用 `build_r31_card.py` 生成 3 张只读自动化基准模板卡，并全部按两项硬门禁验收（提取 MBR 首分区执行 `fsck.exfat -v` 必须返回退出码 0；运行 `z8-qemu/tools/inspect_virtual_exfat.py` 核对根目录与子目录内容正确）：
   - `build/cards/fen-empty-r31.raw`：仅含空 `FENESTRA/` 目录（供 V3、V4）；
   - `build/cards/fen-safe-r31.raw`：含 `FENESTRA/SAFE.FLAG`（内容 `b"SAFE\n"`，供 V3b）；
   - `build/cards/fen-legacy-r17.raw`：含 `FENESTRA/` 下的 r17 旧 `STARTUP-Z8.0`、5 个 `.wlm` 与既有 `*.CFG` 样本，无 `SAFE.FLAG`（供 V3c）。
   每次运行均须先把基准模板卡复制到临时路径再挂载，禁止就地读写覆写基准模板卡。
4. 运行 V1、V2（无卡安全旁路）与 V3、V3b、V3c（带卡激活、负向旁路与老卡兼容）：
   Run: `uv run pytest tests/test_smoke.py -v`
   Expected: PASS（无卡 V1/V2 208 项检查全过、链上 6 级含 `0x401EC470` 全命中；V3 208 项检查全过、`boot_phase == 2`、`safe_bypass == 0`、`enabled_mask == 0x3F`；V3b 6 级链全命中且 `boot_phase == 3`、`safe_bypass == 1`、`enabled_mask == 0`；V3c 老卡正常激活 `boot_phase == 2`、`safe_bypass == 0`、`enabled_mask == 0x3F`；3 张基准模板卡哈希保持未改动）。
5. 运行 V4：先把 `build/cards/fen-empty-r31.raw` 复制一份到 `build/cards/v4-run.raw`（禁止挂载基准卡本体），以 `PREAD_LOG=build/cards/v4-pread.log LD_PRELOAD=<绝对路径>/tools/preadlog.so` 包裹一次带卡 `boot_smoke`，核对读卡区间命中 `FENESTRA/` 目录簇，确认退出安全旁路来自真实读卡。

- [ ] Step 5：同步交互核验规程、制作 V5 到 V10 合规模板卡并完成交互核验（暂停关卡，前置到冻结之前）

按设计方案 9.9 节顺序，在冻结 `release-manifest.json` 与生成补丁之前先完成交互核验，确认固件界面与功能无缺陷后再进入 Task 6：
1. 先更新 `docs/manual-verification.md`：同步到 r31 / `05.01.p1` 的全部核验项（设置菜单第 0 行 `Z8 Extensions`、七个子页、诊断页 `C 4.16 Pure EL1 +USB`、S&Q、三风格 HDF、动态 Zf 颗粒、AF-S 门控、老卡迁移与 `SAFE.FLAG`），删除 r17 六文件哈希表；严禁推迟到冻结或真机之后才更新。
2. 用 `tools-src/exfat-inject/build_r31_card.py` 在 `build/cards/` 制作两张交互核验只读模板卡，两张卡都必须经 `fsck.exfat -v` 退出码 0 验收：
   - `build/cards/v5-lut-r31.raw`：含空 `FENESTRA/` 目录与一份 `.cube` 文件（用于 V5、V6、V8、V9、V10）；
   - `build/cards/v7-wav-r31.raw`：含空 `FENESTRA/` 目录与 `CUSTOM_SOUND/` 下测试 WAV（用于 V7，并配合 `preadlog.so` 记录读卡证据）。
   每次交互启动前，必须把模板卡复制到临时运行路径再挂载，禁止直接挂载只读模板卡。
3. 按 `AGENTS.md` 规定，把 V5 到 V10 的启动命令、按键序列与预期画面清单发给用户，等待用户明确确认或通过 `--port` 代为操作完成全部 V5 到 V10 核验，不自主看截图推进。确认无缺陷后再进入 Task 6 冻结产物。

- [ ] Step 6：提交

```bash
git add src/z8aio/smoke.py tools-src/exfat-inject/build_r31_card.py docs/manual-verification.md tests/test_smoke.py
git commit -m "feat(smoke): add card validation, qtest NfControlState probe, r31 card builder and manual verification guide"
```

---

### Task 6: 升级发布工具到 `v1.1.0` / schema `v3` 并两轮冻结 `05.01.p1`

文件：
- Modify: `src/z8aio/release.py`
- Modify: `release-manifest.json`
- Modify: `BASELINE.md`
- Modify: `README.md`, `docs/release-user-guide.md`, `docs/release-assets.md`, `docs/feature-catalog.md`
- Test: `tests/test_release_tool.py`, `tests/test_gui_data.py`, `tests/test_gui_controller.py`, `tests/test_gui_app.py`（后 3 份文件在本任务中仅同步假清单至 `v3` 并加 `device_verified`，消除跨任务测试断裂）

接口：
- Consumes: Task 4 `build/aio/main.main` 与 `build/aio/Z_8_AIO_0501p1.bin` 的实测哈希与 Build ID，以及 Task 1 记录的宿主机 `msyh.ttc` 大小与哈希
- Produces:
  - `z8aio.release.TOOL_VERSION = "1.1.0"`
  - `z8aio.release.MANIFEST_SCHEMA = "z8-modfusion-release/v3"`
  - `z8aio.release.Manifest.device_verified: bool`
  - `build/aio/Z_8_AIO_0501p1.patch` 及 `release-manifest.json`（`device_verified: false`）

- [ ] Step 1：写失败测试，更新 `tests/test_release_tool.py` 并同步 3 份 GUI 测试假清单

1. 更新 `tests/test_release_tool.py` 全部必改范围：
   - 第 29 行 `PATCH_PATH` 更新为 `Z_8_AIO_0501p1.patch`，第 33 到 54 行 `FROZEN_*` 常量替换为 `05.01.p1`（`FROZEN_PATCH_SIZE` 与 `FROZEN_PATCH_SHA` 在 Step 4 两轮回写后再锁定）；
   - 第 60 到 92 行 `_manifest_dict`：将 `"schema"` 改为 `"z8-modfusion-release/v3"`、加入 `"device_verified": False`，同步 `build_id`、`Z_8_AIO_0501p1.patch` 与 `Z_8_AIO_0501p1.bin`；
   - 第 1424 到 1444 行 `test_doc_release_assets_align_kit_dir_and_p1_residuals`：把套件目录与打包命令中的 `v1.0.0` 全部更新为 `v1.1.0`，第 1442 行 4 个 12 字节与 8 字节残留数字在 Step 4 实测后替换为 r31 的 4 个新值；
   - 第 1446 到 1456 行 `test_kit_readme_attributes_model_weights`：按 `m.device_verified` 检查对应文案；
   - 第 1765 行 `test_kit_readme_uses_manifest_version_dynamically`：改为断言 `"05.01.p1" not in text`；
   - 同步更新文件中其余硬编码 `05.00.p1`、`Z_8_AIO_0500p1.patch`、`Z_8_AIO_0500p1.bin`、`0xD5E590E5` 的用例。
2. 针对「重点评审关注点 #4」新增两条测试：
   - `test_load_manifest_rejects_v2_or_missing_device_verified`：传入 schema `v2`、缺少 `device_verified` 或 `device_verified: "false"`（非 bool）时，`load_manifest` 必须抛 `ManifestError`；
   - `test_kit_readme_honest_when_unverified_and_verified`：`device_verified=False` 时 `_kit_readme(m)` 必须包含「尚未完成真机验证」且不得包含「已通过真机验证」或「随 04.06.p1 验证」；`device_verified=True` 时包含「已通过真机验证」。
3. 同步更新 3 份 GUI 测试的假清单以保持 Task 6 到 Task 7 零断裂：在 `tests/test_gui_data.py:109`、`tests/test_gui_controller.py:38`、`tests/test_gui_app.py:90` 将 `"schema"` 升为 `"z8-modfusion-release/v3"` 并新增 `"device_verified": False`。

- [ ] Step 2：运行测试确认失败

Run: `uv run pytest tests/test_release_tool.py -k "rejects_v2 or honest_when" -v`
Expected: FAIL（`MANIFEST_SCHEMA` 仍为 `v2`，`Manifest` 无 `device_verified` 字段）

- [ ] Step 3：修改 `src/z8aio/release.py`

1. `TOOL_VERSION = "1.1.0"`，`MANIFEST_SCHEMA = "z8-modfusion-release/v3"`。
2. 给 `Manifest` dataclass 增加 `device_verified: bool`。
3. 在 `load_manifest` 中校验 `payload.get("device_verified")` 必须存在且 `isinstance(val, bool)`，否则抛 `ManifestError`。
4. 修改 `_kit_readme(m)`：同时改写第 1818 行与第 1819 行，让这两行共同受 `m.device_verified` 控制，彻底删除写死的「已通过真机验证」与「随 04.06.p1 验证」。当 `m.device_verified` 为 `False` 时，如实声明基于 V71.7-r31 的本整合产物尚未完成真机验证；为 `True` 时写明已通过真机验证。同时在卡目录说明中写明用户在存储卡根目录手动建一个空 `FENESTRA` 目录或开机后在设置菜单第 0 行初始化，不再需要下载 `fenestra-card-files.zip`，并提示老卡保留 `FENESTRA/` 配置、安全旁路文件已改为 `SAFE.FLAG`。

- [ ] Step 4：按两轮清单顺序生成 `Z_8_AIO_0501p1.patch`、重测原厂残留并同步全部发布文档

1. 第一轮写 `release-manifest.json`：写入 `"schema": "z8-modfusion-release/v3"`、`"firmware_version": "05.01.p1"`、`"device_verified": false`、Task 4 实测的 `build_id`、`target_main`、`output`（`Z_8_AIO_0501p1.bin`），`patch.filename` 设为 `"Z_8_AIO_0501p1.patch"`，并将 `references.freeze_analysis`（第 38 行）同步更新，不再指向 `docs/analysis/freeze-r17.md`。第一轮暂留合法正整数 `size` 与 64 位十六进制 `sha256` 占位以通过 `load_manifest`；若第一轮中途报错，可直接 `git checkout -- release-manifest.json` 恢复。
2. 运行补丁生成：
   Run: `uv run python scripts/build_release_patch.py --stock build/inputs/stock_main.bi --main build/aio/main.main`
   Expected: 生成 `build/aio/Z_8_AIO_0501p1.patch`，输出 `stock leak check (>=16B): 0` 及补丁精确字节数和 SHA-256。
3. 对 `build/aio/Z_8_AIO_0501p1.patch` 重测 12 字节与 8 字节 gram 残留统计（同 `docs/release-assets.md` 方法）。
4. 第二轮回写 `release-manifest.json` 的 `patch.size` 与 `patch.sha256`，并逐份同步：
   - `tests/test_release_tool.py`：锁定 `FROZEN_PATCH_SIZE`、`FROZEN_PATCH_SHA` 与第 1442 行 4 个新残留数字；
   - `BASELINE.md`：更新底座、合成产物与补丁冻结值，并附记 Task 1 记录的宿主机 `/mnt/c/Windows/Fonts/msyh.ttc` 文件大小与 SHA-256；
   - `README.md`：中文区（第 7、15、29、32、33、37、67、89 行）与英文区（第 101、103 行）全部同步到 `05.01.p1` / `v1.1.0` 与空 `FENESTRA` 目录，严禁残留 `05.00.p1`、`v1.0.0`、`real-device verified`、`FENESTRA card files`；
   - `docs/release-user-guide.md`：同步版本号与 GUI 文件名，将第 5 行（旧真机验证声明）与第 113 行（旧真机刷入声明）改写为诚实的未真机验证说明，将第 132 行第一回退包更新为原厂长度 `05.01.p0`（`Z_8_0416.bin` 同底座形态）并说明降级规则，清理第 148、185 行中废弃的 `fenestra-card-files.zip` 描述（改为说明手动创建空 `FENESTRA` 目录或在设置菜单第 0 行初始化），并补充 `05.00.p1` 升级到 `05.01.p1` 的老卡迁移步骤与 `BOOT-Z8.FLAG` 改为 `SAFE.FLAG` 警示；
   - `docs/release-assets.md`：删除 `fenestra-card-files.zip` 行与组装步骤，版本改为 `v1.1.0`，填入 r31 的 4 个新 12 字节与 8 字节残留数字（与 `tests/test_release_tool.py` 第 1442 行精确一致）并标注 `05.01.p1` 尚未完成真机验证；
   - `docs/feature-catalog.md`：更新到 r31 纯 EL1 架构、菜单入口与全部新增特性。

- [ ] Step 5：运行发布测试套件并核查 3 份 GUI 测试无 `ManifestError` 断裂

Run: `uv run pytest tests/test_release_tool.py -v`
Expected: PASS（全部通过，含补丁零泄漏、流式应用重建精确哈希、套件组装与文档一致性检查）。
同时验证 `tests/test_gui_data.py`、`tests/test_gui_controller.py`、`tests/test_gui_app.py` 不再因 `ManifestError`（schema `v2` 或缺少 `device_verified`）失败。

- [ ] Step 6：提交

```bash
git add src/z8aio/release.py release-manifest.json BASELINE.md README.md docs/release-user-guide.md docs/release-assets.md docs/feature-catalog.md tests/test_release_tool.py tests/test_gui_data.py tests/test_gui_controller.py tests/test_gui_app.py
git commit -m "release(v1.1.0): bump manifest schema to v3 with device_verified and freeze 05.01.p1 patch"
```

---

### Task 7: 改造 GUI 与数据打包脚本（`v1.1.0`、空 `FENESTRA` 目录、18 文件白名单、31 项功能目录）

文件：
- Modify: `src/z8aio_gui/__init__.py`
- Modify: `src/z8aio_gui/resources.py`
- Modify: `src/z8aio_gui/controller.py`
- Modify: `src/z8aio_gui/__main__.py`
- Modify: `src/z8aio_gui/app.py`
- Modify: `src/z8aio_gui/help_window.py`
- Modify: `scripts/build_gui_data.py`
- Test: `tests/test_gui_data.py`, `tests/test_gui_controller.py`, `tests/test_gui_app.py`

接口：
- Consumes: Task 6 `release-manifest.json` (`v3`, `05.01.p1`, `device_verified`) 与 `build/aio/Z_8_AIO_0501p1.patch`
- Produces:
  - `z8aio_gui.APP_VERSION = "v1.1.0"`, `APP_FILE_VERSION = "1.1.0.0"`, `EXE_NAME = "z8-modfusion-gui-v1.1.0-win64.exe"`
  - `z8aio_gui.resources.Resources`（删除 `fenestra_dir` 字段）
  - `z8aio_gui.controller.write_fenestra(dest: Path) -> Path`（单参数，仅创建空目录 `dest`）
  - `scripts/build_gui_data.py::prepare_nuitka_stage`（白名单 18 个数据文件，不含 `FENESTRA/`）
  - `z8aio_gui.help_window.FEATURE_GROUPS`（6 组共 31 项，`[9, 10, 3, 2, 5, 2]`）与主窗口、帮助窗口左侧栏双向 `device_verified` 状态标签

实施粒度建议按两个检查点顺序推进：先改数据脚本、资源加载与控制器并跑绿 `test_gui_data.py` 和 `test_gui_controller.py`，再改主界面、帮助页与入口自检并跑绿 `test_gui_app.py`。

- [ ] Step 1：写失败测试，按精确行号更新 3 份 GUI 测试文件

1. `tests/test_gui_data.py`：
   - 第 18 到 27 行：移除或更新指向旧 r17 `check_repository.py` 的 `UPSTREAM_PIN`（随删除 `test_fenestra_expected_matches_upstream_pin` 一并清理）；
   - 第 29 到 35 行：删除 `FENESTRA_NAMES`；
   - 第 102、110、111、129、138 行：`_fake_repo` 删除 `FENESTRA` 源目录与 6 个卡文件创建，版本改为 `"05.01.p1"`、第 111 行 `build_id` 同步为 Task 4 实测新值、`output.filename` 改为 `"Z_8_AIO_0501p1.bin"`；`_fake_repo`（第 154 行）与 `_fake_stage_repo`（第 159、209 行）返回值移除 `card_bytes` 改为二元组 `(repo, patch)`，并联动更新全文件约 18 处解包调用与 `_expected_for(script, monkeypatch)` 签名及全部调用点（第 212 到 220 行删除 `script.FENESTRA_EXPECTED` 替换，仅保留 `FONT_EXPECTED`）；
   - 第 297 行：`APP_FILE_VERSION == "1.1.0.0"`；
   - 第 324 到 325、331 行：删除对 `out / "FENESTRA"` 6 个文件与 `script.FENESTRA_FILES` 的断言，改为断言 `not (out / "FENESTRA").exists()`；
   - 第 397 到 406 行：删除 `test_build_data_rejects_fenestra_mismatch`；
   - 第 409 到 426 行：删除 `test_fenestra_expected_matches_upstream_pin`（上游 `check_repository.py` 六文件校验）；
   - 第 442 行：删除 `assert res.fenestra_dir == out / "FENESTRA"`；
   - 第 450 到 460 行：`test_load_resources_reports_missing_file` 改删保留资源（如字体文件或补丁）触发 `ResourceError`，不再删 `FENESTRA/lut.wlm`；
   - 第 696 与 715 行：从 `test_prepare_nuitka_stage_rejects_stale_or_missing_assets` 移除 `("fenestra", "lut.wlm")` 参数化用例；
   - 第 782 到 826 行：白名单断言从 24 文件改为 18 文件，删除 `FENESTRA/{name}` 条目，断言 `not (data_dir / "FENESTRA").exists()` 且 `not (stage_dir / "z8aio_gui_data" / "FENESTRA").exists()`；第 793 行 `(data_dir / "FENESTRA" / "extra.wlm").write_bytes(...)` 因 `build_data` 不再创建 `FENESTRA` 目录，必须先执行 `(data_dir / "FENESTRA").mkdir()` 再写测试文件以防 `FileNotFoundError`。
2. `tests/test_gui_controller.py`：
   - 第 19 行：去掉 `FENESTRA_FILES` 导入（同时同步第 25 到 28 行 `PATCH_PATH` 与 `FROZEN_PACKAGE_SHA` 到 `05.01.p1`）；
   - 第 39、40、58 行：`_manifest` 版本改为 `"05.01.p1"`、第 40 行 `build_id` 同步为 Task 4 实测新值、`output.filename` 改为 `"Z_8_AIO_0501p1.bin"`；
   - 第 73 到 80 行：`_resources` 去掉 `fenestra_dir` 参数与 6 个卡文件创建；
   - 第 389 到 404 行与第 412 行：改为单参数 `controller.write_fenestra(dest)` 空目录测试，以及目标已存在目录（第 412 行双参 `controller.write_fenestra(dest, src)` 改单参）、普通文件或符号链接时抛 `FileExistsError` 并触发 `_cleanup_partial_out` 清理不留半成品升级包的测试；
   - 第 444 到 445、450 行：改为检查 `"05.01"`、`"Z_8_AIO_0501p1.bin"`，以及 `(out / "FENESTRA").is_dir()` 且为空目录；
   - 第 559 行：将 `def fail_fenestra(_dest, _src):` 改为单参数 `def fail_fenestra(_dest):`，防止单参调用触发 `TypeError`；
   - 第 690 到 699 行与第 715 行：端到端断言改查 `Z_8_AIO_0501p1.bin` 与空 `FENESTRA` 目录，将拷贝失败清理测试改写为空目录创建失败清理测试，第 715 行双参 `controller.write_fenestra(dest, src)` 改为单参。
3. `tests/test_gui_app.py`：
   - 第 56 行：去掉 `FENESTRA_FILES` 导入；
   - 第 78 到 138 行：`_fake_data` 默认版本改为 `version="05.01.p1"`、新增可选参数 `device_verified: bool = False`，`output.filename` 改为 `"Z_8_AIO_0501p1.bin"`，去掉 `FENESTRA` 目录与 6 个卡文件写入；
   - 第 504 到 523 行：短版本断言从 `"05.00.p1"` / `"5.00"` 改为 `"05.01.p1"` / `"5.01"`；
   - 第 625 行：结果区文件名断言改为 `"Z_8_AIO_0501p1.bin"`；
   - 第 939 行：帮助页左侧栏短版本断言改为 `"内嵌 5.01 版本固件补丁"`；
   - 第 966 到 1023 行：功能总数从 30 改为 31，关键词搜 `"  lut  "` 仍断言命中 2 条：`["Z8 扩展菜单与只读诊断", "实时 3D LUT 调色"]`；新增 `device_verified=False` 与 `device_verified=True` 双向展示测试，核对主窗口与帮助页左侧栏分别显示「真机验证状态：尚未完成真机验证」与「真机验证状态：已完成真机验证」；
   - 第 1060 行：改为断言 `"Z_8_AIO_0501p1.bin" not in flash`；
   - 第 1072 到 1077 行：确认 `usage` 与 `flash` 两页正文不引入禁用词（`"未实测"`、`"已知限制"`、`"如实说明"`）；
   - 第 1366 到 1375 行：`test_verify_bundle_reports_missing_resources` 改删保留资源（如字体或补丁）验证 `"资源: FAIL"`，不再删 `FENESTRA/lut.wlm`；
   - 第 2008 到 2058 行：`gen_ok` 只创建空 `FENESTRA` 目录；负向用例改为目录缺失或目录非空（含多余文件）时返回退出码 1 且报告 `"生成: FAIL"`；
   - 第 2306 到 2344 行：功能分组计数断言改为 `[9, 10, 3, 2, 5, 2]` 共 31 项；
   - 第 2589 到 2590 行：回车不切页用例中的预期标题改为 `["Z8 扩展菜单与只读诊断", "实时 3D LUT 调色"]`。

- [ ] Step 2：运行 GUI 数据与控制器测试确认失败

Run: `uv run pytest tests/test_gui_data.py tests/test_gui_controller.py -v`
Expected: FAIL（`FENESTRA_FILES` 与双参数 `write_fenestra` 仍存在）

- [ ] Step 3：修改 `src/z8aio_gui/` 与 `scripts/build_gui_data.py`

1. `src/z8aio_gui/__init__.py`：`APP_VERSION = "v1.1.0"`、`APP_FILE_VERSION = "1.1.0.0"`；删除 `FENESTRA_FILES`；保留 12 份 `LICENSE_SOURCES`（上游 4 份许可未变）。
2. `src/z8aio_gui/resources.py`：删除 `FENESTRA_FILES` 导入、`Resources.fenestra_dir` 字段及 `load_resources` 中对 `FENESTRA/` 六文件的检查。
3. `src/z8aio_gui/controller.py`：把 `STEP_LABELS["fenestra"]` 改为 `"创建 FENESTRA 目录"`；把 `write_fenestra(dest: Path) -> Path` 改为单参数函数，遇 `dest.exists() or dest.is_symlink()` 抛 `FileExistsError`，否则 `dest.mkdir(parents=True, exist_ok=False)` 并返回 `dest`；`generate()` 改为调用 `write_fenestra(out_dir / "FENESTRA")`，失败时仍执行 `_cleanup_partial_out`。
4. `src/z8aio_gui/__main__.py`：`_verify_bundle` 删除六文件遍历，改为断言 `fenestra_dir.is_dir() and not any(fenestra_dir.iterdir())`。
5. `scripts/build_gui_data.py`：删除 `FENESTRA_REL`、`FENESTRA_EXPECTED` 与 `FENESTRA_FILES` 的校验、复制与白名单条目（`staged_data_files` 仅保留 `release-manifest.json`、补丁、2 份字体、12 份许可、2 份 SVG，共 18 个文件）。
   检查点 A 验证：此时先运行 `uv run pytest tests/test_gui_data.py tests/test_gui_controller.py -v`，确认全部通过后再改界面与帮助页。
6. `src/z8aio_gui/help_window.py`：
   - `FEATURE_GROUPS[0]` 的 `source_label` 改为 `"fenestra-z8 V71.7-r31"`，条目改为 9 项（分组计数 `[9, 10, 3, 2, 5, 2]`，总计 31 项，`FEATURES_SUBTITLE` 同步改为「基于 Nikon Z8 官方固件 C 3.11，整合以下六类共 31 项功能。」），条目清单与设计方案 9.6 节完全一致：第 1 项更名为 `Z8 扩展菜单与只读诊断`（正文写明设置菜单第 0 行 `Z8 Extensions`、纯 EL1 内置实况照片、胶片模拟、3D LUT 调色、C64、竖屏录像与 S&Q 及只读诊断页固定显示 `C 4.16 Pure EL1 +USB`，确保搜 `"lut"` 恰好命中本项与 `实时 3D LUT 调色` 共 2 条）；第 2 项更新含动态 Zf 颗粒；第 3 项更新含三风格 HDF；第 4 项更新含 12 Mbps HEVC 与 AF-S 曝光确认门控；保留第 5 到 8 项；新增第 9 项原生慢快动作 S&Q 录像（视频菜单第 45 行、`g1`/`g2` 绑定与双管线）；
   - `COMPONENTS[1]`（`fenestra`）去掉「与存储卡文件」描述；
   - `USAGE_SUBTITLE` 改为 `"按以下三步生成升级包和 FENESTRA 目录。"`；
   - `_build_usage_page` 与 `_build_flash_page` 改为拷贝空 `FENESTRA` 文件夹，并补充从 `05.00.p1` 升级的老卡迁移步骤（保留 `FENESTRA/` 目录与既有 `.CFG` 配置文件、旧 `.wlm` 与 `STARTUP-Z8.0` 可安全删除）及安全旁路文件名改为 `SAFE.FLAG` 的提示；措辞严格避开 `tests/test_gui_app.py` 第 1062 到 1077 行的禁用词列表；
   - 左侧栏 `_build_rail`（第 934 行 `fw_label` 下方）新增一行由 `self._resources.manifest.device_verified` 派生的状态标签：`False` 显示 `"真机验证状态：尚未完成真机验证"`，`True` 显示 `"真机验证状态：已完成真机验证"`（不使用第 975 行禁用词「尚未在真机上验证」）。
7. `src/z8aio_gui/app.py`：
   - 第 232 行 `fw_line` 下方新增一行同源的真机验证状态标签，按 `self._resources.manifest.device_verified` 显示 `"真机验证状态：尚未完成真机验证"` 或 `"真机验证状态：已完成真机验证"`，与帮助窗口左侧栏保持一致；更新完成弹窗文案为拷贝升级包与空 `FENESTRA` 目录。

- [ ] Step 4：重新组装 `build/gui-data` 并运行全部 GUI 测试

Run: `uv run python scripts/build_gui_data.py && uv run pytest tests/test_gui_data.py tests/test_gui_controller.py tests/test_gui_app.py -v`
Expected: `build/gui-data` 组装成功（18 个白名单文件，无 `FENESTRA/`）且全部 GUI 测试 PASS（含无头 PySide6 或按项目既有 Windows/WSL 测试方式执行）。

- [ ] Step 5：提交

```bash
git add src/z8aio_gui scripts/build_gui_data.py tests/test_gui_data.py tests/test_gui_controller.py tests/test_gui_app.py
git commit -m "feat(gui): upgrade GUI to v1.1.0 for zero-fenestra r31, 31-item catalog and device_verified indicator"
```

---

### Task 8: 全量回归、套件自验、原厂长度第一回退包与真机交接

文件：
- Modify (before Step 3): `docs/plan-device-stages.md`
- Optional Modify: `src/z8aio/envelope.py`（若在代码层给 `repack_package` 新增显式参数 `allow_stock_length: bool = False`，否则在 Step 3 直接调用 `z8cardwav.stack.pack`）
- Build outputs only (gitignored under `build/`): `build/z8-modfusion-kit-v1.1.0/`, `build/fallback-0501p0/`
- Post-device update (ONLY after user confirms D1 到 D7 全部通过): `release-manifest.json` (`device_verified: true`), `BASELINE.md`, `README.md`, `docs/release-assets.md`, `docs/release-user-guide.md`, `docs/manual-verification.md`, Windows `scripts/build_gui_exe.ps1` 与单独执行 `--verify-bundle`

接口：
- Consumes: Task 1 到 Task 7 的全部代码、清单、补丁、建卡脚本、Task 5 Step 5 的 V5 到 V10 交互核验结论与测试
- Produces: 全量 pytest 通过证据、发布套件自验报告、更新后的真机分阶段规程、经双重校验的原厂长度第一回退包（`05.01.p0`）

- [ ] Step 1：运行全仓库自动化测试

Run: `uv run pytest -m "not slow" -v`
Expected: 全绿，0 failed。

- [ ] Step 2：组装命令行发布套件并端到端自验

Run: `uv run python scripts/build_release_kit.py build/z8-modfusion-kit-v1.1.0`
随后在临时目录放入 `Z_8_0311.bin`，执行套件内 `python scripts/release_firmware.py build` 与 `verify`，确认生成的 `Z_8_AIO_0501p1.bin` SHA-256 与 `release-manifest.json` 一致且套件 `README.txt` 如实标注未完成真机验证。

- [ ] Step 3：同步真机规程、生成并双重验收原厂长度 `05.01.p0` 第一回退包并等待真机验证 D1 到 D7（暂停关卡）

1. 先更新 `docs/plan-device-stages.md`：同步版本号到 `05.01.p1` 与 r31 核验项（D1 到 D7 全项，涵盖三风格 HDF、动态 Zf 颗粒、12 Mbps HEVC 实况、双管线 S&Q、老卡迁移与 `SAFE.FLAG`），并在 D3 与 D5 明确加入三项专项观察：
   - Live 开启但静音或刚唤醒状态下配合 CardWAV 自定义快门音（覆盖 `exp_signal_epoch` 抑制交互）；
   - 冷启动首张实况照片（已配置 `M2SND0/1.CFG` 时观察 `m2_restore_for_audio()` 在 `liveguard` 钩前同步执行带来的延迟与读卡表现）；
   - CardWAV Cxx 连拍后立刻开启或切换实况照片，再进入快门音菜单换音（覆盖 `cxx_tail_pending` 极窄 `M2_BUSY` 竞态）。
2. 生成原厂长度 `05.01.p0`（精确 `99,051,117` B）第一回退包：
   - 明确禁令：严禁使用 `nikon-fw-key-tool/repack_firmware.py`（无法改写模块目录中的模块名且缺少 `--sig sig.json`），也严禁使用 `z8cardwav.envelope.Package.replace_eg`（因 `CJK_EXT_2` 占用 `0xB10000` 区间必报 `ValueError: Unsupported module directory`）。
   - 唯一允许路径：基于 `build/base-r31/main.main` 副本调用 `stamp_identity(buf, version="05.01.p0")`，附 2 字节大端 `binascii.crc_hqx(buf, 0)`，复用原厂 `Z_8_0311.bin` 的 `z8cardwav.envelope.Package` 解码表调用 `z8cardwav.stack.pack(pkg, eg, "eg2070_0501p0.bi")`（若给 `src/z8aio/envelope.py::repack_package` 新增了显式参数 `allow_stock_length=True`，则调用 `repack_package(bytes(buf), pkg, version="05.01.p0", allow_stock_length=True)`）：

```bash
uv run python -c '
import binascii, hashlib, sys
from pathlib import Path
from z8aio import fixtures
from z8aio.identity import stamp_identity

sys.path.insert(0, "refs/z8-card-wav")
from z8cardwav import envelope as z8env, stack as z8stack

out = Path("build/fallback-0501p0")
out.mkdir(parents=True, exist_ok=True)
buf = bytearray(Path("build/base-r31/main.main").read_bytes())
bid = stamp_identity(buf, version="05.01.p0")
(out / "main.main").write_bytes(buf)
eg = bytes(buf) + binascii.crc_hqx(buf, 0).to_bytes(2, "big")
assert binascii.crc_hqx(eg, 0) == 0
pkg = z8env.Package(fixtures.STOCK_PACKAGE.read_bytes())
fb = z8stack.pack(pkg, eg, "eg2070_0501p0.bi")
assert len(fb) == 99_051_117, len(fb)
(out / "Z_8_0501p0.bin").write_bytes(fb)
print("build_id:", hex(bid), "size:", len(fb), "sha256:", hashlib.sha256(fb).hexdigest())
'
```

3. 对第一回退包执行双重验收（两项均须通过才允许交付刷机）：
   - 第一重，使用 `nikon-fw-key-tool/decrypt_firmware.py::validate_firmware` 独立解封验收精确长度 `99,051,117` B、包 CRC、模块 2 名称 `eg2070_0501p0.bi` 与全部 5 个模块 CRC：

```bash
uv run python -c '
import sys
from pathlib import Path
sys.path.insert(0, "nikon-fw-key-tool")
import decrypt_firmware as df

raw = Path("build/fallback-0501p0/Z_8_0501p0.bin").read_bytes()
assert len(raw) == 99_051_117
t1, t2, t3 = df.load_key("build/inputs/key.json")
plain = df.decrypt(raw, t1, t2, t3)
mods = df.validate_firmware(memoryview(plain)[df.HDR:])
assert mods[2][0] == "eg2070_0501p0.bi", mods
print("validated modules:", [m[0] for m in mods])
'
```

   - 第二重，对 `build/fallback-0501p0/main.main` 跑通一次 `boot_smoke`（208 项检查全过、到达拍摄就绪）：

```bash
uv run python -c '
from pathlib import Path
from z8aio.smoke import boot_smoke
res = boot_smoke(Path("build/fallback-0501p0/main.main"), Path("build/fallback-0501p0/smoke-out"))
print("fallback boot_smoke PASS:", len(res.result["checks"]), res.result["error"])
'
```

4. 提交预真机规程同步（若修改了 `src/z8aio/envelope.py`，一并加入 `git add`），随后与既有 `Z_8_AIO_0500p1.bin` 和 `Z_8_0311.bin` 一起核对哈希，向用户提示拷卡改名规则（如 `Z_8_0501.bin`）并按更新后的 `docs/plan-device-stages.md` 推进 D1 到 D7：

```bash
git add docs/plan-device-stages.md
git commit -m "docs(device): sync plan-device-stages to 05.01.p1 and r31 observation items"
```

- [ ] Step 4：真机全部通过后的收尾提交（未过真机严禁执行）

仅在用户明确回报 D1 到 D7 全部通过后执行以下收尾步骤：
1. 将 `release-manifest.json` 的 `device_verified` 改为 `true`，同步 `BASELINE.md`、`docs/manual-verification.md`、`docs/release-assets.md`、`docs/release-user-guide.md` 与 `README.md`（中英文区）。
2. 重跑 `uv run python scripts/build_gui_data.py` 与 Windows 侧 `scripts/build_gui_exe.ps1`。
3. 由于 `scripts/build_gui_exe.ps1` 自身不调用 `--verify-bundle`，Windows 侧打包完成后必须单独执行以下命令完成自检并确认退出码为 0：
   `z8-modfusion-gui-v1.1.0-win64.exe --verify-bundle <report> --stock <Z_8_0311.bin>`
4. 运行全量自动化回归 `uv run pytest -m "not slow" -v` 确认通过后再提交：

```bash
git add release-manifest.json BASELINE.md README.md docs/release-assets.md docs/release-user-guide.md docs/manual-verification.md
git commit -m "release(v1.1.0): mark 05.01.p1 device_verified after D1-D7 sign-off"
```