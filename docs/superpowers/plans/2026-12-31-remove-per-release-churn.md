# 消除每次发版的机械改动 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让一次固件发版在仓库里只需手改一个版本字符串，并删掉对账表里没有代码读取、已经过时两个字面值字段。

**Architecture:** 固件版本号的权威定义是 `src/z8aio/identity.py` 的 `DEFAULT_VERSION`，所有测试与模板从它派生；GUI 程序版本号的权威定义收敛到 `z8-modfusion-gui/src-tauri/Cargo.toml`。底座派生事实（尾部地址、id 区间、写入条数）只保留一处字面值，测试改为与那一处比对或按镜像独立复算。不改任何构建产物的字节。

**Tech Stack:** Python 3.12（uv、pytest）、JSON、Rust（core-lib，cargo test）、PowerShell 5.1（build_gui_exe.ps1）、Tauri v2、Bun。

**Spec:** 本方案没有独立设计文档。依据是本会话前两轮的分析，关键事实收在下面「背景与事实」一节。

## Global Constraints

- 开始前先提交当前工作区里未提交的 05.04.p0 迁移改动（14 个文件）。本方案的 Task 1、2、3、5 会改同一批文件，不先提交会把迁移和清理混在一个 diff 里。
- 全程不运行 `scripts/build_release_patch.py`、`scripts/build_release_kit.py`、`scripts/build_gui_data.py`。第一个脚本每次运行都把 `device_verified` 写回 false 并重写清单。整个方案执行前后，`git diff release-manifest.json` 必须为空。
- 不改 `refs/` 下的子模块，不改 `DEFAULT_VERSION` 的值，不改 `z8ext_base.py` 里任何哈希、VA、Build ID 的值。
- 每个任务结束时在仓库根目录运行 `uv run pytest`（快速档）并通过。全部任务完成后运行 `uv run pytest -o addopts= -m "not release"`。
- Commit message 用英文。Markdown 文档只写当前状态，不写变更经过，不新增版本号与哈希。`scripts/build_gui_exe.ps1` 必须保留文件头的 UTF-8 BOM（前三字节 ef bb bf）。
- 多条 PowerShell 命令一律写进 .ps1 脚本用 -File 执行；本方案只在 Windows 侧运行单条命令。

## Review Focus

1. `tauri.conf.json` 省略 version 后，Tauri 打包器和关于页读到的版本。期望仍是 Cargo.toml 的 2.0.2。仓库内没有自动化测试，Task 12 的核验放在下一次 Windows 构建。
2. `build_gui_exe.ps1` 的版本正则遇到 Cargo.toml 里 [package] 段之外的 version 行。期望只取 [package] 段。Task 12 用同一条正则在 Python 里对真实 Cargo.toml 核对。
3. 删除 Entry.expected 后所有 Entry 构造点。期望全部导入与测试通过。Task 4 跑 test_rules、test_compose、test_ramalias。
4. fallback 改名后旧名字不存在。期望访问 fallback.DEFAULT_VERSION 抛 AttributeError。Task 11 的测试断言 hasattr 为假。
5. 只改了 Z8EXT_COMMIT 没有重建底座时，派生的 DEFAULT_OUT 指向不存在的目录。期望 reproduce_z8ext_base() 报原有的「call build_z8ext_base again」错误。Task 6 跑真实底座的慢档用例，并断言 DEFAULT_OUT.name 与磁盘目录名一致。

## 背景与事实

- 当前这次迁移（05.03.p1 到 05.04.p0）工作区改 14 个文件 51 行。其中 29 行是版本字符串的手工替换：`tests/test_identity.py` 7 处断言加 2 处注释，`tests/test_release_tool.py` 2 处，Rust core-lib 4 个文件 9 处，`rules/reconciliation.json` 8 个字段，`scripts/build_release_patch.py` 1 行。
- GUI 版本 2.0.2 定义在 4 个文件：package.json、src-tauri/Cargo.toml、core-lib/Cargo.toml、tauri.conf.json。运行时只有 lib.rs:53 读它（env!("CARGO_PKG_VERSION")，取 src-tauri/Cargo.toml）。build_gui_exe.ps1:45 读 tauri.conf.json 的 version 命名 exe。Tauri v2 文档（v2.tauri.app/reference/config）：version 省略时用 Cargo.toml 的版本号。
- reconciliation.json 的 expected 字段：加载器用 e.get("expected", {})，src 里没有任何读取；唯一读者是 tests/test_rules.py:113 到 121（id:spaf-dropped-hooks 条目），而它比对的值全部来自 menus.py。表里约 8 个条目的 expected 还写着两个底座之前的尾部布局（0x44F71000、liveguard-shim、cwburst-shim-a/b/c、0x44F74FF3），site 却已是当前值。
- reconciliation.json 的 action 文字：36 条里 17 条带 VA，其中尾部布局的字面值（0x44F7xxxx、0x44F74FF3、0x4E14FF3、81,874,944）全部过时；4 条带本项目版本号。05.03.p1 发版时这张表停在 05.03.p0，测试照样通过，证明没有代码比对。
- Z8EXT_ID_CLAIMS 的区间在 src/z8aio/audit/stringids.py:46 定义，tests/test_stringids.py:187、:266 和 tests/test_z8ext_facts.py:141 各有一份字面值；tests/test_stringids.py:267 已经把从底座解码的区间与常量比对。
- audit/pointers.py:91 的 image_len 默认值 81_825_792 与 tail.IMAGE_LEN 相同，docstring 写的 81,874,944 已过时。tail.py 只导入 struct，audit 包导入 tail 不会循环。
- test_z8ext_base.py:61 的 build_command 完整快照在最近 5 次迁移里改了 3 次。tests/test_audit.py:953、979、981 的 63 与 27 在 2 次迁移里改过。
- fallback.py:43 的 DEFAULT_VERSION = "05.01.p0" 是第一回退包的冻结身份，与 identity.DEFAULT_VERSION 同名不同值。

---

### Task 1: Python 测试改读 DEFAULT_VERSION

**Files:**
- Modify: `tests/test_identity.py`
- Modify: `tests/test_release_tool.py`
- Modify: `src/z8aio/identity.py`（只改模块 docstring）

**依据:** 这两个文件里的版本字面量只是 DEFAULT_VERSION 的抄本。改读常量后，test_manifest_loads_and_stays_internally_consistent 多出一条「清单与 identity 一致」的检查，比字面量更强。

- [ ] **Step 1: 改 test_identity.py 的导入**

第 9 行改为：

```python
from z8aio.identity import (
    DEFAULT_VERSION,
    compute_build_id,
    module_name,
    pub_ver_words,
    stamp_identity,
)
from z8aio.z8ext_base import BASE_BUILD_ID, BASE_IDENTITY, reproduce_z8ext_base
```

- [ ] **Step 2: 改 test_stamp_identity_clears_upstream_versions 的断言**

第 85 到 89 行改为（注释里不再写版本号）：

```python
    stamp_identity(img)
    # 终写 = 当前默认版本的公共版本指令族编码
    assert bytes(img[PUB_VER_OFF : PUB_VER_OFF + 12]) == pub_ver_words(
        DEFAULT_VERSION.rsplit(".", 1)[0]
    )
    stamped = DEFAULT_VERSION.encode("ascii") + b"\x00"
    assert bytes(img[RUNTIME_ID_OFF : RUNTIME_ID_OFF + 9]) == stamped
    assert bytes(img[TRAILER_ID_OFF : TRAILER_ID_OFF + 9]) == stamped
```

- [ ] **Step 3: 改 test_stamp_identity_writes_tail_banner**

docstring 改为两句话的当前状态：尾部横幅由 identity 终写为 Ver. 加 DEFAULT_VERSION 加 NUL；底座自己的横幅（z8ext_base.BASE_IDENTITY）被覆盖。删掉「终审发现」一段。函数体里三处断言改为：

```python
    banner = b"Ver." + DEFAULT_VERSION.encode("ascii") + b"\x00"
    assert bytes(img[-TAIL_BANNER_LEN:]) == banner
    assert len(banner) == TAIL_BANNER_LEN == 13
    # 底座自己的横幅是 BASE_IDENTITY，默认盖章后不再是它
    assert bytes(base_main[-TAIL_BANNER_LEN:]) == (
        b"Ver." + BASE_IDENTITY.encode("ascii") + b"\x00"
    )
    img2 = bytearray(base_main)
    stamp_identity(img2)
    assert bytes(img2[-TAIL_BANNER_LEN:]) == banner
```

- [ ] **Step 4: 改 test_module_name**

```python
def test_module_name():
    compact = DEFAULT_VERSION.replace(".", "").encode("ascii")
    assert module_name() == b"eg2070_" + compact + b".bi"
    assert module_name("04.17.p0") == b"eg2070_0417p0.bi"
    assert len(module_name()) == 16
```

- [ ] **Step 5: 改 test_release_tool.py 的清单一致性用例**

第 140 行起改为：

```python
def test_manifest_loads_and_stays_internally_consistent():
    from z8aio.identity import DEFAULT_VERSION

    m = release.load_manifest(ROOT_MANIFEST)
    # 不写模型：补丁结果就是最终 MAIN
    assert m.target_main == m.base_main
    # 清单与 identity 同源：版本等于 DEFAULT_VERSION，文件名由版本拼出
    assert m.version == DEFAULT_VERSION
    compact = DEFAULT_VERSION.replace(".", "")
    assert m.patch.filename == f"Z_8_AIO_{compact}.patch"
    assert m.stock.filename == "Z_8_0311.bin"
    assert m.output.filename == f"Z_8_AIO_{compact}.bin"
```

- [ ] **Step 6: 清 identity.py 模块 docstring 里的 Build ID 与提交号**

删掉 docstring 第 3 到 11 行里的「80f3a63」「0xABB06030」「0xB5D0BEF5」「04.71」这些字面值，句子改成引用符号（BASE_BUILD_ID、BASE_IDENTITY）。公式的描述保留。

- [ ] **Step 7: 验证**

Run: `grep -nE '05\.0[0-9]\.p[0-9]|04\.71\.p3' tests/test_identity.py tests/test_release_tool.py`
Expected: test_identity.py 没有输出；test_release_tool.py 只剩 SYN_VERSION 与合成夹具里的 05.01.p1。

Run: `uv run pytest tests/test_identity.py tests/test_release_tool.py -q`
Expected: 全部通过。

- [ ] **Step 8: Commit**

```bash
git add tests/test_identity.py tests/test_release_tool.py src/z8aio/identity.py
git commit -m "test: read the firmware version from identity.DEFAULT_VERSION in identity and release-tool tests"
```

### Task 2: Rust core-lib 夹具改用固定假版本

**Files:**
- Modify: `z8-modfusion-gui/src-tauri/core-lib/src/patcher.rs`
- Modify: `z8-modfusion-gui/src-tauri/core-lib/src/recipe.rs`
- Modify: `z8-modfusion-gui/src-tauri/core-lib/src/system.rs`（只改第 332 行）
- Modify: `z8-modfusion-gui/src-tauri/core-lib/src/writer.rs`

**依据:** 6960a8c 已经把 Build ID 换成假值 0x01020304，版本号漏掉了。合成夹具用真实版本号没有任何检查价值。

- [ ] **Step 1: 替换合成夹具里的版本与文件名**

固定假版本用 99.99.z9，对应文件名 Z_8_AIO_9999z9.bin。替换点：patcher.rs 第 816、832、867、890 行；system.rs 第 332 行；writer.rs 第 640、655 行。validate_official_firmware_distinguishes_wrong_version_and_corrupt 里用来触发拒绝的「错误版本」改成另一个假值（例如 98.98.y8），保证与夹具不同。

- [ ] **Step 2: patcher.rs 第 943 行改读清单**

```rust
        let patch_path = repo_root.join("build/aio-z8ext").join(&manifest.patch.filename);
```

manifest 在下一行才加载，把加载语句挪到这一行之前。

- [ ] **Step 3: recipe.rs 第 190 行改结构断言**

```rust
        let name = rel.eg_module_name().unwrap();
        assert!(
            name.starts_with("eg2070_") && name.ends_with(".bi") && name.len() == 16,
            "{name}"
        );
```

- [ ] **Step 4: 验证**

Run: `cargo test --manifest-path z8-modfusion-gui/src-tauri/core-lib/Cargo.toml`（仓库根目录，WSL 内有 cargo）
Expected: 全部通过。

Run: `grep -nE '"05\.[0-9]{2}\.[a-z][0-9]"|Z_8_AIO_0[0-9]{3}p[0-9]' z8-modfusion-gui/src-tauri/core-lib/src/*.rs`
Expected: 只剩 recipe.rs:123 docstring 里的格式示例 05.01.p1。

- [ ] **Step 5: Commit**

```bash
git add z8-modfusion-gui/src-tauri/core-lib/src/
git commit -m "test(gui): use a fixed dummy firmware version in core-lib fixtures"
```

### Task 3: 发布说明模板用占位符填版本与提交号

**Files:**
- Modify: `scripts/build_release_patch.py`
- Test: `tests/test_release_tool.py`

**依据:** 第 70 行手写「05.04.p0」「提交 cf29e91」，而同一文件第 46 行已导入 DEFAULT_VERSION，提交号在 z8ext_nfp.Z8EXT_COMMIT。分支名 merge-20261231 与功能叙述是手写内容，保留。已有的 test_manifest_notes_match_the_release_script_template（第 207 行）把清单 notes 与模板比对，改模板后它必须多传两个参数，同时也就证明了清单不需要重生成。

- [ ] **Step 1: 写失败测试**

在 test_manifest_notes_match_the_release_script_template 之后新增：

```python
def test_release_script_notes_template_takes_version_and_commit(build_script):
    """模板的版本号与提交号来自参数，不是写死的文字。"""
    from z8aio import z8ext_nfp

    commit = z8ext_nfp.Z8EXT_COMMIT[:7]
    notes = build_script.NOTES_TEMPLATE.format(
        version="99.99.z9",
        commit=commit,
        build_id="0x01020304",
        package_sha256="0" * 64,
    )
    assert notes.startswith("发布说明：99.99.z9 基于 z8-extended merge-20261231（提交 ")
    assert f"提交 {commit}，" in notes
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/test_release_tool.py -k template_takes_version -q`
Expected: FAIL，notes 以「发布说明：05.04.p0」开头，不含 99.99.z9。

- [ ] **Step 3: 改模板与导入**

第 44 行改为 `from z8aio import card_assets, fallback, fixtures, z8ext_base, z8ext_nfp`。NOTES_TEMPLATE 第一段改为：

```python
    "发布说明：{version} 基于 z8-extended merge-20261231（提交 {commit}，full 档并启用 burst-precapture、gyroflow、card-wav 与 Z8UI/LVGL，含 sq-video 安全旁路、AF 区域读取、ext-menu 回退布局与 Z8UI 重排/字体重试修复）底座，Build ID "
```

release_manifest() 里的 format 改为：

```python
        "notes": NOTES_TEMPLATE.format(
            version=version,
            commit=z8ext_nfp.Z8EXT_COMMIT[:7],
            build_id=f"0x{build_id:08X}",
            package_sha256=package_sha256,
        ),
```

- [ ] **Step 4: 改已有用例，让它证明清单不必重生成**

test_manifest_notes_match_the_release_script_template 的 format 调用改为：

```python
    from z8aio import z8ext_nfp

    expected = build_script.NOTES_TEMPLATE.format(
        version=m.version,
        commit=z8ext_nfp.Z8EXT_COMMIT[:7],
        build_id=f"0x{m.build_id:08X}",
        package_sha256=m.output.sha256,
    )
    assert payload["notes"] == expected
```

- [ ] **Step 5: 验证**

Run: `uv run pytest tests/test_release_tool.py -q`
Expected: 全部通过。其中 test_manifest_notes_match_the_release_script_template 通过，说明新模板对当前常量生成的文字与清单里的 notes 逐字节相同，release-manifest.json 一个字节都不用动。

Run: `git diff --stat release-manifest.json`
Expected: 无输出。

- [ ] **Step 6: Commit**

```bash
git add scripts/build_release_patch.py tests/test_release_tool.py
git commit -m "build(release): fill version and base commit in the release notes template from constants"
```
### Task 4: 对账表删除 expected 字段

**Files:**
- Modify: `src/z8aio/rules.py`
- Modify: `rules/reconciliation.json`
- Modify: `tests/test_rules.py`
- Modify: `tests/test_compose.py`（只改第 468 行）

**依据:** expected 在 src 里没有读取者，唯一读者 test_rules.py:113 到 121 比对的值全部来自 menus.py。表里 8 个条目的 expected 还是两个底座之前的布局。

- [ ] **Step 1: 改测试，让它先失败**

test_rules.py 第 28 行 _entry() 去掉 expected={}。test_dropped_passthrough_hooks_row_and_banner_parties 删除第 113 到 121 行（从 expected = entry.expected 到 for 循环结束），保留 parties、rule 与横幅条的断言。若 struct 导入不再使用，删掉导入。test_compose.py 第 468 行去掉 expected={}。

- [ ] **Step 2: 改 rules.py**

Entry 删去 expected 字段；若 field 导入不再使用，删掉。load_rules 里删去 expected=e.get("expected", {}) 一行。

- [ ] **Step 3: 改 reconciliation.json**

用一次性 Python 脚本：读入 JSON，对每个 entry 删除 expected 键，把顶层 note 里「expected 字段是结构性记录，不写随底座构建漂移的字面地址或 Build ID（权威值见 src/z8aio/z8ext_base.py）。」改为「action 记录处置依据，只引用符号名，不写字面地址、Build ID 或版本号；权威值见 src/z8aio/z8ext_base.py 与 src/z8aio/tail.py。」，再以 indent=2、ensure_ascii=False 写回，文件末尾保留一个换行。

- [ ] **Step 4: 验证**

Run: `git diff --stat rules/reconciliation.json`
Expected: 只有删除行与 note 一行替换，没有其他条目被重新排版。

Run: `uv run pytest tests/test_rules.py tests/test_compose.py tests/test_ramalias.py -q`
Expected: 全部通过。

Run: `uv run python -c 'import json;d=json.load(open("rules/reconciliation.json"));assert all("expected" not in e for e in d["entries"]);print(len(d["entries"]))'`
Expected: 36。

- [ ] **Step 5: Commit**

```bash
git add src/z8aio/rules.py rules/reconciliation.json tests/test_rules.py tests/test_compose.py
git commit -m "refactor(rules): drop the unread expected field from the reconciliation table"
```

### Task 5: 对账表 action 文字去版本号与尾部布局字面值

**Files:**
- Modify: `rules/reconciliation.json`

**依据:** 17 条 action 带尾部布局字面值，全部过时；4 条带本项目版本号。文字里的数字没有代码比对，只误导读者。

- [ ] **Step 1: 按规则替换 action 里的字面值**

替换规则（只改 action 文字，site 键一律不动）：

| action 里的字面值 | 改成 |
|---|---|
| 05.04.p0（本项目版本） | identity.DEFAULT_VERSION |
| 0x44F71000 | tail.PAGE_A |
| 0x44F72000 | tail.PAGE_BC |
| 0x44F74000 | tail.PAGE_D |
| 0x44F75000 | tail.TAIL_END |
| 0x44F74FF3 | tail.BANNER_VA |
| 0x44F71800 | tail.UNITS["chain-shim"] |
| 0x44F71840 | tail.UNITS["nraw-shim"] |
| 0x44F74040、0x44F74080 | spaf-defaults-shim 加 0x40、加 0x80 |
| 0x4E14FF3 | 删除该短语 |
| 81,874,944 字节 | tail.IMAGE_LEN |
| 0x44F6D0F8、0x44F70708、liveguard、cwburst-shim | 删除所在句子（card-wav 追加区与这些单元已不在叠加层里） |

原厂与底座的 VA（0x40、0x41、0x43 开头）与原厂 MAIN 末尾的 0x44F6495x 保留，它们不随底座漂移。

- [ ] **Step 2: 重写链首条目（site 为 va:0x4032E130）的 action**

按 src/z8aio/chain.py 模块 docstring 描述当前链形态，引用 z8ext_base.CHAIN_HANDLER_VA、z8ext_base.CARD_WAV_TEXT_VA、z8ext_base.CHAIN_MISS_EXIT_VA、tail.UNITS["chain-shim"]，不写尾部字面地址。必须保留子串 z8ext_base.CHAIN_HANDLER_VA（test_compose.py:939 断言它存在）。

- [ ] **Step 3: 验证**

Run: `grep -nE '0x44F7[0-9A-F]{4}|0x4E14FF3|81,874,944|05\.0[0-9]\.p[0-9]|liveguard|cwburst' rules/reconciliation.json`
Expected: 无输出。

Run: `uv run pytest tests/test_rules.py tests/test_compose.py -q`
Expected: 全部通过。

- [ ] **Step 4: Commit**

```bash
git add rules/reconciliation.json
git commit -m "refactor(rules): remove tail-layout literals and version strings from reconciliation actions"
```

### Task 6: DEFAULT_OUT 由 Z8EXT_COMMIT 派生

**Files:**
- Modify: `src/z8aio/z8ext_base.py`（第 51 行）

**依据:** 目录名里的提交短号与 z8ext_nfp.Z8EXT_COMMIT 是同一个值，每次换底座两处同改。

- [ ] **Step 1: 改一行**

```python
DEFAULT_OUT = REPO_ROOT / "build" / f"base-z8ext-c471-{z8ext_nfp.Z8EXT_COMMIT[:7]}"
```

- [ ] **Step 2: 验证**

Run: `uv run python -c 'from z8aio import z8ext_base as zb;print(zb.DEFAULT_OUT.name, zb.DEFAULT_OUT.is_dir())'`
Expected: base-z8ext-c471-cf29e91 True。

Run: `uv run pytest -o addopts= -m slow tests/test_z8ext_facts.py::test_pinned_facts_hold_on_the_real_base -q`
Expected: 通过（它读 DEFAULT_OUT/main.main）。

- [ ] **Step 3: Commit**

```bash
git add src/z8aio/z8ext_base.py
git commit -m "refactor(z8ext): derive DEFAULT_OUT from Z8EXT_COMMIT"
```

### Task 7: pointer_census 的 image_len 默认值改用 tail.IMAGE_LEN

**Files:**
- Modify: `src/z8aio/audit/pointers.py`

**依据:** 第 91 行的 81_825_792 与 tail.IMAGE_LEN 相同，底座长度变时两处同改；docstring 里的 81,874,944 已过时。

- [ ] **Step 1: 改签名、导入与 docstring**

导入加 `from .. import tail`。签名改为 image_len: int | None = None，函数体第一行：

```python
    if image_len is None:
        image_len = tail.IMAGE_LEN
```

docstring 第二段改为：「image_len 省略时取 tail.IMAGE_LEN（合成 MAIN 的长度）：文件映射指针的值域是 [VA_BASE, VA_BASE + image_len)，尾部四页里的单元也在其中。」

- [ ] **Step 2: 验证**

Run: `uv run pytest -q $(grep -l pointer_census tests/*.py)`
Expected: 全部通过。

- [ ] **Step 3: Commit**

```bash
git add src/z8aio/audit/pointers.py
git commit -m "refactor(audit): default pointer_census image_len to tail.IMAGE_LEN"
```

### Task 8: Z8EXT_ID_CLAIMS 只保留一处字面值

**Files:**
- Modify: `tests/test_stringids.py`
- Modify: `tests/test_z8ext_facts.py`（只改第 141 行）
- Modify: `src/z8aio/audit/stringids.py`（只改第 30 到 37 行注释）

**依据:** 区间在 stringids.py:46 定义，三处测试各抄一份。test_stringids.py:267 已经把底座解码结果与常量比对，其余字面值是第四份。常量保留，因为 assert_new_ids 把它当作拒绝新 id 的保守约束，且测试会 monkeypatch 同族的 R31_ID_CLAIMS。

- [ ] **Step 1: 删两处字面值**

test_stringids.py:187 删除该行，docstring 改为「NFP_ID_CLAIMS 覆盖 NFP v0.5.2 去掉 About 后的 3137..3262 加结束项 3263，即半开区间 (0xC41, 0xCC0)；R31_ID_CLAIMS 是 r31 的两个保守区间。Z8EXT_ID_CLAIMS 与底座的一致性由 test_claims_follow_the_z8ext_base 检查。」test_stringids.py:266 删除该行（下一行已经比对常量）。

- [ ] **Step 2: test_z8ext_facts.py:141 改与常量比对**

```python
    from z8aio.audit.stringids import Z8EXT_ID_CLAIMS

    assert [tuple((lo, hi + 1)) for lo, hi in zf.text_handler_ranges(base)] == list(
        Z8EXT_ID_CLAIMS
    )
```

导入放到文件顶部的导入区。

- [ ] **Step 3: 改 stringids.py 第 30 到 37 行注释**

删掉 0x401EE070、0x401EE08C 等四个指令地址、0x1F40..0x1F4A 与 0x1F50..0x1F6F 这些字面值，改成「z8-extended 底座在 0x4032E130 挂自己的文本处理器（地址常量 z8ext_base.CHAIN_HANDLER_VA），处理的两个 id 区间从处理器序言的立即数解码（z8ext_facts.text_handler_ranges）。Z8EXT_ID_CLAIMS 声明这两个区间，test_claims_follow_the_z8ext_base 核对它与底座一致。R31_ID_CLAIMS 是 r31 起沿用的保守约束，底座升级后仍然有效，所以两个常量分开。」

- [ ] **Step 4: 验证**

Run: `uv run pytest tests/test_stringids.py tests/test_z8ext_facts.py -q`
Expected: 快速档通过。

Run: `uv run pytest -o addopts= -m slow tests/test_stringids.py::test_claims_follow_the_z8ext_base -q`
Expected: 通过。

- [ ] **Step 5: Commit**

```bash
git add tests/test_stringids.py tests/test_z8ext_facts.py src/z8aio/audit/stringids.py
git commit -m "test(stringids): keep the z8-extended id range in one place"
```

### Task 9: 删除构建命令快照测试

**Files:**
- Modify: `tests/test_z8ext_base.py`

**依据:** 用户裁定按删除处理。完整快照在 5 次迁移里改了 3 次；真正的保护是 BASE_MAIN_SHA256 加 reproduce_z8ext_base()，命令一变产物哈希就变。

- [ ] **Step 1: 删除 test_build_command_is_the_fixed_command_line_of_the_spec 整个函数（第 61 到 99 行）**

- [ ] **Step 2: 验证**

Run: `uv run pytest tests/test_z8ext_base.py -q`
Expected: 通过，用例数比删除前少 1。

- [ ] **Step 3: Commit**

```bash
git add tests/test_z8ext_base.py
git commit -m "test(z8ext): drop the build command snapshot test"
```
### Task 10: release 档不再写死层数计数

**Files:**
- Modify: `tests/test_audit.py`（第 972 行起）

**依据:** 慢档的 test_compose_reports_the_three_audits 已经按镜像独立复算三项审计并与 report.json 比对。release 档的 63 与 27 只说明「有人改过数字」，docstring 自己写着「换底座时重算并更新本表」。

- [ ] **Step 1: 删两行，改 docstring**

删除 assert len(registered) == 63 与 assert len(reconciled) == 27。docstring 改为：「发布档对账：report.json 的内部计数一致，NFP 窗口数等于 NikonFirmwarePatch bundle 的固定事实。层数与写入条数不写死，慢档用例按镜像独立复算。」

- [ ] **Step 2: 验证**

Run: `uv run pytest -o addopts= -m 'not release' tests/test_audit.py -q`
Expected: 通过。

- [ ] **Step 3: Commit**

```bash
git add tests/test_audit.py
git commit -m "test(audit): stop pinning per-layer write counts in the release tier"
```

### Task 11: fallback 的版本常量改名

**Files:**
- Modify: `src/z8aio/fallback.py`
- Modify: `scripts/build_fallback_package.py`
- Test: `tests/test_fallback.py`

**依据:** fallback.DEFAULT_VERSION = "05.01.p0" 是第一回退包的冻结身份，与 identity.DEFAULT_VERSION 同名不同值，导错模块不会有任何提示。

- [ ] **Step 1: 写测试**

```python
def test_fallback_identity_is_frozen_and_not_shared_with_identity():
    assert fallback.FALLBACK_VERSION == "05.01.p0"
    assert not hasattr(fallback, "DEFAULT_VERSION")
    assert fallback.DEFAULT_OUT.name == "fallback-" + fallback.FALLBACK_VERSION.replace(".", "")
```

- [ ] **Step 2: 运行确认失败**

Run: `uv run pytest tests/test_fallback.py -k frozen -q`
Expected: FAIL，AttributeError: FALLBACK_VERSION。

- [ ] **Step 3: 改名与派生**

fallback.py 第 43、44 行改为：

```python
FALLBACK_VERSION = "05.01.p0"
DEFAULT_OUT = REPO_ROOT / "build" / f"fallback-{FALLBACK_VERSION.replace('.', '')}"
```

文件内其余 DEFAULT_VERSION 的默认参数引用全部改为 FALLBACK_VERSION。build_fallback_package.py 第 75、76 行改为 fallback.FALLBACK_VERSION。

- [ ] **Step 4: 验证**

Run: `uv run pytest tests/test_fallback.py tests/test_smoke_z8ext_base.py -q && grep -rn 'fallback\.DEFAULT_VERSION\|fallback import.*DEFAULT_VERSION' src/ scripts/ tests/`
Expected: 测试通过，grep 无输出。

- [ ] **Step 5: Commit**

```bash
git add src/z8aio/fallback.py scripts/build_fallback_package.py tests/test_fallback.py
git commit -m "refactor(fallback): rename DEFAULT_VERSION to FALLBACK_VERSION"
```

### Task 12: GUI 程序版本号单一来源

**Files:**
- Modify: `z8-modfusion-gui/src-tauri/tauri.conf.json`
- Modify: `z8-modfusion-gui/package.json`
- Modify: `z8-modfusion-gui/src-tauri/core-lib/Cargo.toml` 与 `Cargo.lock`
- Modify: `z8-modfusion-gui/src-tauri/core-lib/src/system.rs`（只改第 361 行）
- Modify: `scripts/build_gui_exe.ps1`
- Modify: `DEVELOPMENT.md`（第二节的固定值位置地图）

**依据:** 运行时只读 src-tauri/Cargo.toml（lib.rs:53）。Tauri v2 在 version 省略时回落到 Cargo.toml。core-lib 的版本没有任何代码读取，package.json 的版本没有脚本读取。

- [ ] **Step 1: 删两处定义**

tauri.conf.json 删除 "version": "2.0.2", 一行。package.json 删除 "version": "2.0.2", 一行。

- [ ] **Step 2: core-lib 版本解耦**

core-lib/Cargo.toml 的 version 改为 "0.0.0"。然后运行 `cargo check --manifest-path z8-modfusion-gui/src-tauri/core-lib/Cargo.toml` 让 Cargo.lock 跟随。system.rs 第 361 行的 "2.0.2" 改为 "0.0.0-test"。

- [ ] **Step 3: ps1 从 Cargo.toml 读版本**

第 25 行之后加一行：

```powershell
$cargoTomlPath = Join-Path $GuiDir "src-tauri\Cargo.toml"
```

第 44、45 行（$tauriConf 与 $version）替换为：

```powershell
$cargoToml = Get-Content -Path $cargoTomlPath -Raw -Encoding UTF8
$versionMatch = [regex]::Match($cargoToml, '(?ms)^\[package\].*?^version\s*=\s*"([^"]+)"')
if (-not $versionMatch.Success) {
    throw "读不到 GUI 版本号：$cargoTomlPath 的 [package] 段没有 version。"
}
$version = $versionMatch.Groups[1].Value
```

用 grep -n tauriConf scripts/build_gui_exe.ps1 确认 $TauriConfPath 与 $tauriConf 没有其他使用；没有就把第 25 行一并删掉。

- [ ] **Step 4: DEVELOPMENT.md 固定值位置地图加一行**

在第二节的表里，于「内嵌配套工具与手册的哈希」一行之后加：

```markdown
| GUI 程序版本号（exe 文件名与关于页） | `z8-modfusion-gui/src-tauri/Cargo.toml`（tauri.conf.json 不写 version，Tauri 回落到它；build_gui_exe.ps1 从它读版本命名 exe） |
```

- [ ] **Step 5: 验证**

Run: `head -c 3 scripts/build_gui_exe.ps1 | xxd -p`
Expected: efbbbf。

Run: `uv run python -c 'import re;t=open("z8-modfusion-gui/src-tauri/Cargo.toml").read();m=re.search(r"(?ms)^\[package\].*?^version\s*=\s*\"([^\"]+)\"",t);assert m and m.group(1)=="2.0.2",m'`
Expected: 无输出（正则取到 2.0.2）。

Run（在 z8-modfusion-gui 目录）: `bun install --frozen-lockfile && bun run build`
Expected: 成功。bun.lock 不记录根包版本，若 frozen 失败则运行 bun install 并把锁文件变化一起提交。

Run: `cargo test --manifest-path z8-modfusion-gui/src-tauri/core-lib/Cargo.toml`
Expected: 全部通过。

Windows 侧（下一次 GUI 构建时做，不阻塞本任务）: 运行 scripts/build_gui_exe.ps1，期望产物名 z8-modfusion-gui-v2.0.2-win64.exe，关于页显示 v2.0.2。

- [ ] **Step 6: Commit**

```bash
git add z8-modfusion-gui/src-tauri/tauri.conf.json z8-modfusion-gui/package.json \
  z8-modfusion-gui/src-tauri/core-lib/Cargo.toml z8-modfusion-gui/src-tauri/core-lib/Cargo.lock \
  z8-modfusion-gui/src-tauri/core-lib/src/system.rs scripts/build_gui_exe.ps1 DEVELOPMENT.md
git commit -m "chore(gui): single-source the app version in src-tauri/Cargo.toml"
```

### Task 13: 让 GUI 资源装配集成测试重新运行

**Files:**
- Modify: `tests/test_gui_v2_data.py`

**依据:** test_build_gui_data_assembles_pruned_tauri_resources 是 scripts/build_gui_data.py 唯一用真实输入跑完整装配流程并再用 validate_and_prune_recipes.py --verify-hashes 复核的集成测试。它的 skipif 与第 293 行断言写死 Z_8_AIO_0501p1.patch，从 05.02.p1 起四个版本一直跳过。本地输入（card-assets/、build/aio-z8ext/ 当前的补丁、manuals/、LUT 压缩包）现在齐全。不删，改为从清单读补丁文件名。它把资源装配到 tmp_path，不写仓库的 resources/ 目录，不碰清单。

- [ ] **Step 1: 先看它现在确实被跳过**

Run: `uv run pytest tests/test_gui_v2_data.py -q -rs -k assembles`
Expected: 1 skipped，reason 为 local release/card-assets inputs not present。

- [ ] **Step 2: 改 skipif 与断言**

文件顶部 REPO_ROOT 之后加：

```python
_ROOT_MANIFEST = json.loads(
    (REPO_ROOT / "release-manifest.json").read_text(encoding="utf-8")
)
PATCH_NAME = _ROOT_MANIFEST["patch"]["filename"]
```

skipif 第二个条件改为 `not (REPO_ROOT / "build" / "aio-z8ext" / PATCH_NAME).is_file()`。第 293 行改为 `assert (out_resources / "patch" / PATCH_NAME).is_file()`。

- [ ] **Step 3: 运行并计时**

Run: `uv run pytest tests/test_gui_v2_data.py -q -rs -k assembles --durations=1`
Expected: 不再 skipped。若失败，读失败信息：期望过时（例如许可证文件名、文件数）就按当前 build_gui_data.py 的 LICENSE_SOURCES 与 card-models.json 修正断言；装配器本身出错则停下来报告，不在本任务里改装配器。

- [ ] **Step 4: 按耗时定档**

Step 3 的 --durations 显示该用例超过 5 秒时，给它加 @pytest.mark.slow，让它在阶段收尾档跑而不拖慢快速档；否则不加。

- [ ] **Step 5: 验证**

Run: `uv run pytest tests/test_gui_v2_data.py -q`
Expected: 通过。加了 slow 标记时另跑 `uv run pytest -o addopts= -m slow tests/test_gui_v2_data.py -q` 并通过。

- [ ] **Step 6: Commit**

```bash
git add tests/test_gui_v2_data.py
git commit -m "test(gui-data): read the patch filename from the manifest so the assembly test runs"
```
### 收尾门禁

- [ ] Run: `uv run pytest -o addopts= -m "not release"`
Expected: 全部通过。

- [ ] Run: `git diff --stat release-manifest.json && git status --short refs/`
Expected: 两者都无输出。清单逐字节未变，子模块未动。

- [ ] Run: `grep -rnE '05\.04\.p0|0504p0' --include='*.py' --include='*.rs' --include='*.json' --include='*.ps1' --exclude-dir=refs --exclude-dir=build --exclude-dir=target --exclude-dir=node_modules --exclude-dir=.venv . | grep -v release-manifest.json`
Expected: 只剩 src/z8aio/identity.py:45 一行。

- [ ] release 档（产物对账、双跑、QEMU 引导冒烟）按 AGENTS.md 在阶段收尾时跑一次：`uv run pytest -o addopts=`。
