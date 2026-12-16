# 审计提交清单

目标提交：`bb910332ce3c1de07455ee95c7489e95f5c188aa`。基准提交：`0e6bec1d602964cb2bbe11b15273f7b5775fd5b4`（tag `v1.0.0/05.00p1`）。
生成时间：2026-12-15。来源：`git log --reverse 0e6bec1d..bb910332`，共 109 个提交，无合并提交。分类依据是提交标题的前缀和范围，代码内容另行逐文件审查。

## 分类统计

| 分类 | 提交数 |
|---|---|
| 文档 | 38 |
| GUI/工具/冒烟 | 37 |
| 合成流水线/底座 | 10 |
| 固件补丁(spaf/cwburst/extbank) | 7 |
| 模型与发布工具 | 6 |
| 其它修复 | 4 |
| 测试/杂项 | 4 |
| 发布冻结 | 3 |

## 提交列表

| # | SHA | 日期 | 分类 | 标题 | 改动 |
|---|---|---|---|---|---|
| 1 | `f2c4ef92cf` | 2026-12-13 00:57 | 文档 | docs,fix(gui): resolve supplementary review findings | 5 files changed, 8 insertions(+), 6 deletions(-) |
| 2 | `c1a27a8acf` | 2026-12-13 10:29 | 文档 | docs: record HIF FilmSim/HDF, auto-review and XM6 toolchain analysis | 3 files changed, 202 insertions(+) |
| 3 | `c5152452a0` | 2026-12-13 11:01 | 文档 | docs: add acknowledgments to README.md | 1 file changed, 14 insertions(+) |
| 4 | `e19030bc95` | 2026-12-13 12:41 | 合成流水线/底座 | build(base): upgrade fenestra-z8 submodule and base builder to V71.7-r31 | 3 files changed, 23 insertions(+), 13 deletions(-) |
| 5 | `91062fa261` | 2026-12-13 12:50 | 固件补丁(spaf/cwburst/extbank) | fix(liveguard): update r31 wanted() address to 0x4019FB10 and guard photo-mode load | 2 files changed, 208 insertions(+), 16 deletions(-) |
| 6 | `46744a5dac` | 2026-12-13 13:07 | 合成流水线/底座 | refactor(menus,compose,stringids): drop 32 passthrough hooks, guard R4 identity skip order and update r31 string ID bounds | 8 files changed, 497 insertions(+), 1082 deletions(-) |
| 7 | `3dccce71a6` | 2026-12-13 13:24 | 合成流水线/底座 | feat(compose): compose 05.01.p1 on V71.7-r31 base and verify static/determinism gates | 7 files changed, 88 insertions(+), 55 deletions(-) |
| 8 | `3ae6764127` | 2026-12-13 13:52 | GUI/工具/冒烟 | feat(smoke): add card validation, qtest NfControlState probe, r31 card builder and manual verification guide | 4 files changed, 1365 insertions(+), 204 deletions(-) |
| 9 | `20b149fdfa` | 2026-12-13 14:03 | 文档 | docs(verify): fix section cross-reference and template card count wording | 1 file changed, 2 insertions(+), 2 deletions(-) |
| 10 | `a794c7b250` | 2026-12-13 18:19 | 发布冻结 | release(v1.1.0): bump manifest schema to v3 with device_verified and freeze 05.01.p1 patch | 11 files changed, 396 insertions(+), 244 deletions(-) |
| 11 | `3776045831` | 2026-12-13 18:55 | 文档 | docs,fix(release): make user guide rollback section agree with the flash steps | 2 files changed, 29 insertions(+), 5 deletions(-) |
| 12 | `d2b4c04d42` | 2026-12-13 19:37 | GUI/工具/冒烟 | feat(gui): upgrade GUI to v1.1.0 for zero-fenestra r31, 31-item catalog and device_verified indicator | 10 files changed, 459 insertions(+), 365 deletions(-) |
| 13 | `d741626c44` | 2026-12-13 20:20 | 文档 | docs(device): sync plan-device-stages to 05.01.p1 and r31 observation items | 1 file changed, 146 insertions(+), 103 deletions(-) |
| 14 | `16651dad30` | 2026-12-13 21:17 | 文档 | docs(verify): fix SAFE.FLAG recovery wording, pre-frozen status and V9/card notes | 1 file changed, 5 insertions(+), 5 deletions(-) |
| 15 | `6705351d21` | 2026-12-13 22:38 | 固件补丁(spaf/cwburst/extbank) | fix: address valuable deferred review minors across pipeline, card builder, GUI and docs | 23 files changed, 396 insertions(+), 92 deletions(-) |
| 16 | `20f0622831` | 2026-12-13 23:18 | GUI/工具/冒烟 | feat(smoke,docs): archive r31 audit docs, add V5 menu-walk smoke test and sync 05.01 display notes | 11 files changed, 1032 insertions(+), 112 deletions(-) |
| 17 | `03b132c3c5` | 2026-12-13 23:49 | 发布冻结 | release(v1.1.0): mark 05.01.p1 device_verified and verify v1.1.0 GUI exe | 10 files changed, 138 insertions(+), 146 deletions(-) |
| 18 | `90ada06da9` | 2026-12-14 00:09 | 文档 | docs(release): align feature catalog, grain verification scope and track r31 spec/plan/reviews | 9 files changed, 2381 insertions(+), 10 deletions(-) |
| 19 | `015b727bec` | 2026-12-14 00:40 | 其它修复 | fix,docs: document ZF_GRAIN.BIN unavailability and tighten pipeline/test guards | 13 files changed, 188 insertions(+), 48 deletions(-) |
| 20 | `4bbaa2a622` | 2026-12-13 23:31 | 文档 | docs: add spaf default-all-on design spec and implementation plan | 2 files changed, 349 insertions(+) |
| 21 | `b702f4086e` | 2026-12-13 23:38 | 固件补丁(spaf/cwburst/extbank) | feat(spaf): add default-all-on lazy-init shim module and unit tests | 2 files changed, 672 insertions(+) |
| 22 | `22cf4591e5` | 2026-12-13 23:49 | 合成流水线/底座 | feat(compose): wire z8aio/spaf_defaults shim and reconciliation rules | 5 files changed, 204 insertions(+), 7 deletions(-) |
| 23 | `429be4c917` | 2026-12-14 00:11 | 固件补丁(spaf/cwburst/extbank) | chore(release): re-freeze 05.01.p1 hashes and patch after spaf default-all-on | 10 files changed, 51 insertions(+), 51 deletions(-) |
| 24 | `043b0e8353` | 2026-12-14 00:15 | 文档 | docs: register spaf default-all-on fix in feature catalog, README and GUI help | 4 files changed, 21 insertions(+), 11 deletions(-) |
| 25 | `0576547934` | 2026-12-14 00:47 | 固件补丁(spaf/cwburst/extbank) | fix(spaf): correct _movk_w base opcode and signed 19-bit branch range checks | 2 files changed, 47 insertions(+), 9 deletions(-) |
| 26 | `ce4acdccae` | 2026-12-14 01:00 | 其它修复 | fix: address all four deferred review minors (spec, tests, smoke comment, device plan) | 4 files changed, 54 insertions(+), 11 deletions(-) |
| 27 | `8072a0166c` | 2026-12-14 01:22 | 文档 | docs: add custom PCNNP subject-detection model selection design | 1 file changed, 125 insertions(+) |
| 28 | `6856f60188` | 2026-12-14 01:33 | 文档 | docs: refine custom PCNNP design after builder check | 1 file changed, 51 insertions(+), 38 deletions(-) |
| 29 | `81c0ef8f67` | 2026-12-14 01:34 | 文档 | docs(verify): record 2026-12-14 z8-qemu interactive pass for 05.01.p1 (0x35236C7C) | 6 files changed, 18 insertions(+), 17 deletions(-) |
| 30 | `57c78c6553` | 2026-12-14 01:40 | 发布冻结 | release(05.01.p1): mark 0x35236C7C device_verified after real-camera re-verification | 8 files changed, 21 insertions(+), 21 deletions(-) |
| 31 | `28ec722e69` | 2026-12-14 01:41 | 文档 | docs: mark custom PCNNP design as approved (Option A) | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 32 | `3e6e71ee0c` | 2026-12-14 01:42 | 文档 | docs: add implementation plan for custom PCNNP models | 1 file changed, 167 insertions(+) |
| 33 | `8658b32c7e` | 2026-12-14 01:43 | 文档 | docs: simplify user-facing verification summary in README and user guide | 2 files changed, 3 insertions(+), 3 deletions(-) |
| 34 | `8a6b9b3220` | 2026-12-14 08:07 | 其它修复 | fix(pipeline,rules,base): harden assembler, reconciler, string ID, rules and base preflight guards | 23 files changed, 676 insertions(+), 225 deletions(-) |
| 35 | `c24f546ea3` | 2026-12-14 08:07 | GUI/工具/冒烟 | fix(smoke,cards): tighten card builder atomicity, exFAT validation and smoke assertions | 5 files changed, 1496 insertions(+), 406 deletions(-) |
| 36 | `98df98e252` | 2026-12-14 08:07 | GUI/工具/冒烟 | fix(release,gui,docs): harden GUI/release guards, sync help restrictions and align release docs | 17 files changed, 174 insertions(+), 40 deletions(-) |
| 37 | `505be07ab9` | 2026-12-14 01:57 | 模型与发布工具 | feat(pcnnp): upgrade expeed7-models to ba7270a and add multi-variant registry | 3 files changed, 400 insertions(+), 45 deletions(-) |
| 38 | `3d6dd44d43` | 2026-12-14 02:13 | 模型与发布工具 | feat(release): split base patch and generate 120 PCNNP combinations manifest v4 | 5 files changed, 1004 insertions(+), 81 deletions(-) |
| 39 | `82b626b37d` | 2026-12-14 02:32 | 模型与发布工具 | feat(release): support v4 manifest, 7-step model build, and 120-combination verify | 2 files changed, 717 insertions(+), 105 deletions(-) |
| 40 | `01fe56985f` | 2026-12-14 02:38 | 模型与发布工具 | feat(gui-data): bundle PCNNP models, combinations, model-info, and benchmark PNGs | 4 files changed, 677 insertions(+), 7 deletions(-) |
| 41 | `ec5ef13644` | 2026-12-14 03:00 | GUI/工具/冒烟 | feat(gui): add collapsible model selector card and benchmark popover | 6 files changed, 1086 insertions(+), 29 deletions(-) |
| 42 | `f3322bab89` | 2026-12-14 03:07 | 文档 | docs: sync v4 frozen hashes and 120-combo manifest, polish GUI helpers | 8 files changed, 36 insertions(+), 22 deletions(-) |
| 43 | `f5efb16541` | 2026-12-14 07:09 | 其它修复 | fix: toggle pinned benchmark popover on repeat click and fix patch size docstring | 2 files changed, 8 insertions(+), 1 deletion(-) |
| 44 | `106097e896` | 2026-12-14 09:06 | GUI/工具/冒烟 | fix(gui-build): explicitly include .BIN models in Nuitka and verify packed payload | 2 files changed, 23 insertions(+) |
| 45 | `750e542b62` | 2026-12-14 09:18 | GUI/工具/冒烟 | fix(gui): polish model selector styling, circular ? icons, and collapse sizing | 2 files changed, 57 insertions(+), 5 deletions(-) |
| 46 | `4c73bd72da` | 2026-12-14 09:20 | GUI/工具/冒烟 | fix(gui-build): resolve full path before slicing relative path in payload check | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 47 | `b28aa97870` | 2026-12-14 09:50 | GUI/工具/冒烟 | fix(gui): match help icon style, show all-variant text popover, fix combo arrow and collapse height | 3 files changed, 204 insertions(+), 217 deletions(-) |
| 48 | `bcdb9a4487` | 2026-12-14 09:59 | GUI/工具/冒烟 | fix(gui): pad combo box text via proxy style and remove device verified status line | 4 files changed, 30 insertions(+), 49 deletions(-) |
| 49 | `b7b788b2fb` | 2026-12-14 10:18 | GUI/工具/冒烟 | fix(gui): use font-metric combo padding and right-aligned QGridLayout labels | 1 file changed, 24 insertions(+), 16 deletions(-) |
| 50 | `4101b7bb2f` | 2026-12-14 10:48 | 文档 | docs: sync bird V4 default and custom model selector; commit slow 120-combo test | 4 files changed, 48 insertions(+), 3 deletions(-) |
| 51 | `1aab3ad963` | 2026-12-14 13:42 | 文档 | docs: add companion tools embedding design spec | 1 file changed, 237 insertions(+) |
| 52 | `b0d4d013d9` | 2026-12-14 13:50 | 文档 | docs: add implementation plan for companion tools embedding | 1 file changed, 377 insertions(+) |
| 53 | `351f90a245` | 2026-12-14 21:08 | 合成流水线/底座 | fix(compose): restore DS item entries hijacked by spaf carrier patches | 7 files changed, 458 insertions(+), 5 deletions(-) |
| 54 | `a56a4398b5` | 2026-12-14 21:08 | 固件补丁(spaf/cwburst/extbank) | chore(release): re-freeze 05.01.p1 with extbank fix (0x6BBE681E) | 9 files changed, 460 insertions(+), 427 deletions(-) |
| 55 | `afe6c23c41` | 2026-12-14 23:15 | 合成流水线/底座 | fix(compose): card-wav burst kinds and tail-release point (z8aio/cwburst) | 7 files changed, 1129 insertions(+), 281 deletions(-) |
| 56 | `0d42e9db0a` | 2026-12-14 23:15 | 固件补丁(spaf/cwburst/extbank) | chore(release): re-freeze 05.01.p1 with cardwav burst fix (0x3F36A3C0) | 7 files changed, 426 insertions(+), 411 deletions(-) |
| 57 | `9b0f31f1db` | 2026-12-14 14:35 | GUI/工具/冒烟 | feat(gui): add companion tools submodules, catalog, and hash-verified cache sync | 5 files changed, 623 insertions(+) |
| 58 | `1374921e68` | 2026-12-14 14:45 | GUI/工具/冒烟 | fix(gui): reject dotdot traversal and wrap path probe OSErrors in sync_html_tool | 2 files changed, 112 insertions(+), 51 deletions(-) |
| 59 | `9e0b78cb25` | 2026-12-14 15:40 | 模型与发布工具 | feat(gui-data): bundle companion tool HTMLs, MIT license, and help component entries | 8 files changed, 280 insertions(+), 15 deletions(-) |
| 60 | `ecdb68f4a1` | 2026-12-14 16:15 | GUI/工具/冒烟 | feat(gui): add ModeSwitcher, CompanionToolsView widgets and theme styles | 3 files changed, 461 insertions(+), 3 deletions(-) |
| 61 | `1947cfca34` | 2026-12-14 20:43 | GUI/工具/冒烟 | feat(gui): integrate U1 mode switcher, async companion tool launcher, and bundle checks | 3 files changed, 990 insertions(+), 8 deletions(-) |
| 62 | `39f14e40b5` | 2026-12-14 21:07 | GUI/工具/冒烟 | fix(gui): defer companion tool callbacks during close confirmation | 2 files changed, 308 insertions(+), 46 deletions(-) |
| 63 | `c332b70fd5` | 2026-12-14 21:28 | 文档 | docs(gui): add companion tools usage guidance and update repository docs | 5 files changed, 44 insertions(+), 5 deletions(-) |
| 64 | `baea682262` | 2026-12-14 22:07 | GUI/工具/冒烟 | fix(gui): ignore hidden Pages size policies and polish companion tool flow | 5 files changed, 246 insertions(+), 14 deletions(-) |
| 65 | `eb06fc60d1` | 2026-12-14 22:07 | 文档 | docs: add companion tool submodules to BASELINE.md | 1 file changed, 3 insertions(+), 1 deletion(-) |
| 66 | `672cd772c4` | 2026-12-15 00:12 | GUI/工具/冒烟 | test(gui): guard Pages wrapper lifetime and characterize ValueError branches | 2 files changed, 71 insertions(+), 2 deletions(-) |
| 67 | `5830a5c1a9` | 2026-12-15 00:12 | 文档 | docs: move companion tools section after camera upgrade and note new submodules | 2 files changed, 15 insertions(+), 13 deletions(-) |
| 68 | `a5be74c60a` | 2026-12-15 00:41 | GUI/工具/冒烟 | refactor(gui): drop companion tools card from help usage page and tip box from tools page | 4 files changed, 6 insertions(+), 53 deletions(-) |
| 69 | `33d1c21889` | 2026-12-15 00:52 | GUI/工具/冒烟 | feat(gui): add online Chroma Atlas link tool to companion tools page | 7 files changed, 209 insertions(+), 20 deletions(-) |
| 70 | `c96716f718` | 2026-12-15 01:11 | GUI/工具/冒烟 | feat(gui): show a spinning icon with a minimum busy time for companion tools | 4 files changed, 601 insertions(+), 7 deletions(-) |
| 71 | `b1ad48a036` | 2026-12-15 01:24 | GUI/工具/冒烟 | text(gui): reword FENESTRA folder guidance, simplify close confirmation, drop LUT tool note | 6 files changed, 98 insertions(+), 31 deletions(-) |
| 72 | `52e0eed3c7` | 2026-12-15 01:36 | GUI/工具/冒烟 | refactor(gui): rename HTML-only companion tool helpers to embedded-file names | 8 files changed, 89 insertions(+), 89 deletions(-) |
| 73 | `b8fdd2e93f` | 2026-12-15 01:37 | GUI/工具/冒烟 | text(gui): drop the note line from the Chroma Atlas card | 3 files changed, 10 insertions(+), 3 deletions(-) |
| 74 | `3d57d0ca33` | 2026-12-15 01:38 | GUI/工具/冒烟 | text(gui): say that verification.json is a check report that stays on the computer | 3 files changed, 28 insertions(+), 3 deletions(-) |
| 75 | `eb5dd2541d` | 2026-12-15 01:44 | GUI/工具/冒烟 | feat(gui): embed the NikonFirmwarePatch post-production F LUT zip as a file tool | 11 files changed, 580 insertions(+), 55 deletions(-) |
| 76 | `980ea51ff0` | 2026-12-15 01:51 | GUI/工具/冒烟 | text(gui): generalize the open-failure warning and sync tool counts in docs | 5 files changed, 8 insertions(+), 6 deletions(-) |
| 77 | `09fd150e9b` | 2026-12-15 02:10 | GUI/工具/冒烟 | fix(gui): smooth the busy spinner cadence (24 frames at 40 ms, precise timer) | 2 files changed, 14 insertions(+), 4 deletions(-) |
| 78 | `20352a87c9` | 2026-12-15 02:17 | 文档 | docs(release): record the 2026-12-15 GUI rebuild with the 0x3F36A3C0 patch | 2 files changed, 7 insertions(+), 6 deletions(-) |
| 79 | `376f12db25` | 2026-12-15 03:05 | GUI/工具/冒烟 | feat(gui): add custom shutter sound clipper and exporter | 14 files changed, 2796 insertions(+), 16 deletions(-) |
| 80 | `6e04df1c1c` | 2026-12-15 09:25 | GUI/工具/冒烟 | feat(gui): bundle FFmpeg and polish shutter tool workflow | 25 files changed, 1221 insertions(+), 158 deletions(-) |
| 81 | `69aef66e86` | 2026-12-15 11:19 | GUI/工具/冒烟 | feat(gui): slim FFmpeg build and merge sound import into trim card | 18 files changed, 1159 insertions(+), 142 deletions(-) |
| 82 | `fb28a377f1` | 2026-12-15 12:16 | GUI/工具/冒烟 | feat(gui): speed up startup and add waveform zoom and selection pan | 11 files changed, 846 insertions(+), 78 deletions(-) |
| 83 | `c3568bf33b` | 2026-12-15 13:17 | GUI/工具/冒烟 | feat(gui): use wave control icons and trim sound dialog hints | 6 files changed, 219 insertions(+), 125 deletions(-) |
| 84 | `2505fc4ab9` | 2026-12-15 13:31 | GUI/工具/冒烟 | feat(gui): align sound dialog controls and unify input styling | 4 files changed, 90 insertions(+), 29 deletions(-) |
| 85 | `0f0613e74b` | 2026-12-15 13:39 | GUI/工具/冒烟 | fix(gui): shrink waveform handle hit zones and document middle drag | 5 files changed, 83 insertions(+), 9 deletions(-) |
| 86 | `8b46831b00` | 2026-12-15 17:51 | GUI/工具/冒烟 | fix(gui): address review findings and refine help dialog | 27 files changed, 1387 insertions(+), 528 deletions(-) |
| 87 | `1bbd1a5a08` | 2026-12-15 03:16 | 文档 | docs: add fenestra-z8 V71.7-r32 integration design and plan | 2 files changed, 1423 insertions(+) |
| 88 | `d9396bcfc4` | 2026-12-15 03:22 | 合成流水线/底座 | build(base): upgrade fenestra-z8 submodule and base builder to V71.7-r32 | 3 files changed, 19 insertions(+), 19 deletions(-) |
| 89 | `11827d6b8e` | 2026-12-15 03:24 | 测试/杂项 | chore: also ignore a tools symlink in worktrees | 1 file changed, 1 insertion(+) |
| 90 | `130e623b05` | 2026-12-15 03:34 | 文档 | docs(base): state r32 hash provenance from build.py pinned constants | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 91 | `ec5026b84f` | 2026-12-15 03:50 | 测试/杂项 | test,pipeline: pin r32 assertions, probe site and reconciliation wording | 9 files changed, 51 insertions(+), 50 deletions(-) |
| 92 | `934dea87f4` | 2026-12-15 03:52 | 测试/杂项 | test(smoke): sync chain handler name in docstrings to r32 base | 1 file changed, 2 insertions(+), 2 deletions(-) |
| 93 | `d649e3e4a9` | 2026-12-15 04:22 | 合成流水线/底座 | feat(compose): pass r32 pipeline with window and chain-site hardening | 7 files changed, 669 insertions(+), 5 deletions(-) |
| 94 | `79eab0fbca` | 2026-12-15 05:15 | 测试/杂项 | chore(release): freeze 05.01.p1 on V71.7-r32 base | 3 files changed, 381 insertions(+), 380 deletions(-) |
| 95 | `1cbb728c67` | 2026-12-15 08:49 | 文档 | docs,gui: sync wording and docs to V71.7-r32 base | 30 files changed, 303 insertions(+), 166 deletions(-) |
| 96 | `64e1881757` | 2026-12-15 09:20 | 文档 | docs: correct Live Photo 8-slot stall trigger and tidy r32 wording | 9 files changed, 26 insertions(+), 26 deletions(-) |
| 97 | `674dca7373` | 2026-12-15 09:31 | 文档 | docs: carry Live Photo stall condition into design and plan, clarify same-version rollback | 3 files changed, 11 insertions(+), 10 deletions(-) |
| 98 | `5ca47d4b54` | 2026-12-15 09:46 | 合成流水线/底座 | style(compose): clear the two ruff findings in compose.py and test_compose.py | 2 files changed, 14 insertions(+), 10 deletions(-) |
| 99 | `b8f9505352` | 2026-12-15 10:30 | 文档 | docs(verify): record r32 automated gates and prepare device stages | 4 files changed, 181 insertions(+), 15 deletions(-) |
| 100 | `d11340aa99` | 2026-12-15 10:59 | 文档 | docs(verify): persist the r31 rollback package and complete D7 toggles | 4 files changed, 13 insertions(+), 11 deletions(-) |
| 101 | `9565078d1c` | 2026-12-15 13:35 | 合成流水线/底座 | fix(compose): accept a shim at the chain-shim boundary and cover the cwburst shim body | 3 files changed, 97 insertions(+), 4 deletions(-) |
| 102 | `3b2d453fea` | 2026-12-15 13:47 | 文档 | docs: close final-review findings on rollback locations, the unchanged exe name and stale status lines | 8 files changed, 23 insertions(+), 20 deletions(-) |
| 103 | `25ce661468` | 2026-12-15 18:40 | 文档 | docs,compose: refresh post-rebase wording and stale status rows | 10 files changed, 19 insertions(+), 18 deletions(-) |
| 104 | `e2f031f4de` | 2026-12-15 19:04 | 文档 | docs(verify): record the test results after the second rebase | 2 files changed, 2 insertions(+), 1 deletion(-) |
| 105 | `da4f206b0a` | 2026-12-15 19:12 | 文档 | docs,compose: close the re-review findings on rollback paths and stale facts | 8 files changed, 18 insertions(+), 18 deletions(-) |
| 106 | `6b58867f37` | 2026-12-15 19:23 | 模型与发布工具 | feat(models): add QData auto-mode models and grouped focus-model UI | 34 files changed, 12921 insertions(+), 1292 deletions(-) |
| 107 | `954dd9c4e6` | 2026-12-15 19:31 | 文档 | docs(review): add the r32 docs verification report | 1 file changed, 411 insertions(+) |
| 108 | `80b27584e1` | 2026-12-15 19:45 | 文档 | docs(verify): record the final full-suite run and the V1 smoke count flake | 1 file changed, 1 insertion(+) |
| 109 | `bb910332ce` | 2026-12-15 20:32 | 文档 | docs(review): append the docs verification of the 6b58867 delta | 1 file changed, 408 insertions(+) |

## 文件差异统计

共 117 个文件：新增 50 个，修改 67 个，无删除和重命名（`git diff --name-status`）。按顶层目录：

| 目录 | 文件数 |
|---|---|
| `src/z8aio` | 23 |
| `docs/superpowers` | 14 |
| `docs/analysis` | 12 |
| `src/z8aio_gui` | 12 |
| `docs/review` | 4 |
| `tools-src/exfat-inject` | 3 |
| `.gitignore
` | 1 |
| `.gitmodules
` | 1 |
| `BASELINE.md
` | 1 |
| `README.md
` | 1 |
| `assets/FFmpeg-NOTICE.md
` | 1 |
| `assets/LICENSE-CascadiaMono-OFL-1.1.txt
` | 1 |
| `assets/LICENSE-LGPL-2.1.txt
` | 1 |
| `assets/README.md
` | 1 |
| `docs/feature-catalog.md
` | 1 |
| `docs/manual-verification.md
` | 1 |
| `docs/plan-device-stages.md
` | 1 |
| `docs/release-assets.md
` | 1 |
| `docs/release-user-guide.md
` | 1 |
| `model-combinations.json
` | 1 |
| `refs/expeed7-models
` | 1 |
| `refs/fenestra-z8
` | 1 |
| `refs/lut-to-np3
` | 1 |
| `refs/nikon-slot-manager
` | 1 |
| `release-manifest.json
` | 1 |
| `rules/reconciliation.json
` | 1 |
| `scripts/build_ffmpeg_slim.py
` | 1 |
| `scripts/build_gui_data.py
` | 1 |
| `scripts/build_gui_exe.ps1
` | 1 |
| `scripts/build_release_patch.py
` | 1 |
| `tests/test_audit.py
` | 1 |
| `tests/test_base.py
` | 1 |
| `tests/test_chain.py
` | 1 |
| `tests/test_compose.py
` | 1 |
| `tests/test_cwburst.py
` | 1 |
| `tests/test_extbank.py
` | 1 |
| `tests/test_gui_app.py
` | 1 |
| `tests/test_gui_companion_tools.py
` | 1 |
| `tests/test_gui_controller.py
` | 1 |
| `tests/test_gui_data.py
` | 1 |
| `tests/test_gui_shutter_audio.py
` | 1 |
| `tests/test_gui_shutter_sound.py
` | 1 |
| `tests/test_identity.py
` | 1 |
| `tests/test_liveguard.py
` | 1 |
| `tests/test_menus.py
` | 1 |
| `tests/test_models.py
` | 1 |
| `tests/test_nraw.py
` | 1 |
| `tests/test_pcnnp.py
` | 1 |
| `tests/test_release_tool.py
` | 1 |
| `tests/test_relocate.py
` | 1 |
| `tests/test_rules.py
` | 1 |
| `tests/test_smoke.py
` | 1 |
| `tests/test_spaf_defaults.py
` | 1 |
| `tests/test_stringids.py
` | 1 |
| `tools-src/r32_overlay_check.py
` | 1 |

## 子模块 gitlink 变化

| 子模块 | 基准 | 目标 | 说明 |
|---|---|---|---|
| refs/fenestra-z8 | fe56c7e5（V71.7-r17） | c027a6b6（V71.7-r32），中途经过 ee81d180（r31，提交 e19030bc95） | 变化 |
| refs/expeed7-models | a42d1848 | ba7270a6 | 变化 |
| refs/lut-to-np3 | 无 | 1c9efdca（v1.5.5-2-g1c9efdc） | 新增 |
| refs/nikon-slot-manager | 无 | c4753afa（v1.3.0-3-gc4753af） | 新增 |
| refs/NikonFirmwarePatch | 25fefa1e（v0.5.1） | 25fefa1e | 未变 |
| refs/z8-card-wav | 2e3fdebc（v0.1.1） | 2e3fdebc | 未变 |
| refs/z8-single-point-subject-detection | f1f6ac97（v36-lite） | f1f6ac97 | 未变 |
| refs/z8-qemu-ycx81 | d371ead7 | d371ead7 | 未变 |
| z8-qemu | ac940900 | ac940900 | 未变 |
| nikon-fw-key-tool | 33426e89 | 33426e89 | 未变 |

逐文件的新增和删除行数见 `docs/review/audit-evidence/files-numstat.tsv`。


# 第二轮范围：截止点之后的提交


范围：`bb910332ce3c` 到 `47ae8cced5ff0316af1da176475bd0fd676d517f`（main，已推送，origin/main 等于本地 main）。
审计时间：2026-12-16。共 29 个项目提交，不含第一轮的审计提交 b448739。29 个文件，新增 2530 行，删除 290 行，新增 4 个文件。
main 的历史在第一轮审计期间被改写过一次（提交 085f6ed 的说明提到 history rewrite），部分提交的 SHA 与改写前不同。本清单以改写后的历史为准。


| 分类 | 提交数 |
|---|---|
| GUI 代码 | 12 |
| 文档 | 11 |
| GUI 构建（exe 记录） | 4 |
| 发布冻结（验证标记） | 1 |
| 测试 | 1 |


| # | SHA | 日期 | 分类 | 标题 | 改动 |
|---|---|---|---|---|---|
| 1 | `a1b4d6076f` | 2026-12-15 21:15 | 文档 | docs(specs): approve the focus model card redesign design | 1 file changed, 129 insertions(+) |
| 2 | `37a3903ce4` | 2026-12-15 21:19 | 文档 | docs(plans): add the focus model card redesign implementation plan | 1 file changed, 714 insertions(+) |
| 3 | `f5a890ad46` | 2026-12-15 21:25 | 文档 | docs(plans): use Task headings and name the screen lookup hook | 1 file changed, 10 insertions(+), 10 deletions(-) |
| 4 | `7af3f82fb7` | 2026-12-15 21:28 | GUI 代码 | feat(gui): add the focus model card rules to the theme stylesheet | 2 files changed, 37 insertions(+) |
| 5 | `318e11bb03` | 2026-12-15 21:28 | GUI 代码 | feat(gui): order the model catalog newest first and shorten the QData names | 2 files changed, 77 insertions(+), 13 deletions(-) |
| 6 | `d0699a7059` | 2026-12-15 21:42 | GUI 代码 | fix(gui): validate the variant order table in load_model_info | 2 files changed, 25 insertions(+), 3 deletions(-) |
| 7 | `f664a6b64d` | 2026-12-15 21:44 | GUI 代码 | feat(gui): redesign the focus model card header and group panels | 2 files changed, 294 insertions(+), 95 deletions(-) |
| 8 | `dfe05e4cfd` | 2026-12-15 21:48 | 文档 | docs: describe the redesigned focus model card | 5 files changed, 16 insertions(+), 4 deletions(-) |
| 9 | `b674822672` | 2026-12-15 21:58 | 文档 | docs: keep the upstream measurement note in the user guide | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 10 | `1faee57fa0` | 2026-12-15 22:10 | GUI 代码 | fix(gui): keep the model info popover full height and inside the screen | 2 files changed, 289 insertions(+), 34 deletions(-) |
| 11 | `299e8da319` | 2026-12-15 23:26 | GUI 构建（exe 记录） | build(gui): record the rebuilt exe with the redesigned focus model card | 1 file changed, 3 insertions(+), 2 deletions(-) |
| 12 | `76f930fe50` | 2026-12-15 23:38 | 文档 | docs(build): polish the rebuilt exe record | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 13 | `a1d498e629` | 2026-12-15 23:50 | GUI 代码 | fix(gui): keep popover colors on theme change and polish the model card | 5 files changed, 110 insertions(+), 30 deletions(-) |
| 14 | `912cbec7b1` | 2026-12-15 23:58 | GUI 构建（exe 记录） | build(gui): record the rebuilt exe after the final-review fixes | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 15 | `e456ed2288` | 2026-12-16 00:40 | 文档 | docs: plan the popover layout, hover-only, fixed windows and tool rename changes | 2 files changed, 343 insertions(+) |
| 16 | `3c0bec15ff` | 2026-12-16 00:40 | 文档 | docs(plans): fix two test details in the popover plan | 1 file changed, 2 insertions(+), 5 deletions(-) |
| 17 | `fdbd9b858e` | 2026-12-16 00:44 | 发布冻结（验证标记） | release(05.01.p1): mark 0xF9CAEA98 device_verified after simulator and real-camera verification | 13 files changed, 138 insertions(+), 36 deletions(-) |
| 18 | `440d5c849a` | 2026-12-16 00:46 | GUI 代码 | feat(gui): rename the F LUT package tool to Video Post-Production F LUT Package | 6 files changed, 19 insertions(+), 9 deletions(-) |
| 19 | `46c2e8d1c4` | 2026-12-16 00:47 | GUI 代码 | fix(gui): keep popover names on one line and show the popover only while hovered | 2 files changed, 127 insertions(+), 64 deletions(-) |
| 20 | `32d7ef3f12` | 2026-12-16 00:55 | GUI 代码 | feat(gui): fix the size of every application window | 5 files changed, 53 insertions(+), 39 deletions(-) |
| 21 | `c01a98789b` | 2026-12-16 09:41 | 文档 | docs(plans): use the English commit message for the tool rename task | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 22 | `7edb323e2d` | 2026-12-16 10:00 | GUI 代码 | fix(gui): hand focus to the popover on click and drop the spurious scrollbar | 2 files changed, 120 insertions(+), 32 deletions(-) |
| 23 | `58f08949ff` | 2026-12-16 09:54 | 文档 | docs(verify): correct the 0xF9CAEA98 sign-off record after review | 10 files changed, 66 insertions(+), 55 deletions(-) |
| 24 | `d90ee05f7c` | 2026-12-16 10:54 | GUI 代码 | fix(gui): measure the popover height correctly when it is already visible | 4 files changed, 90 insertions(+), 22 deletions(-) |
| 25 | `87738eb9ad` | 2026-12-16 11:00 | GUI 构建（exe 记录） | build(gui): record the rebuilt exe with hover-only popover and fixed windows | 1 file changed, 3 insertions(+), 2 deletions(-) |
| 26 | `085f6edac7` | 2026-12-16 11:10 | 文档 | docs(build): fix the record after the history rewrite | 1 file changed, 1 insertion(+), 1 deletion(-) |
| 27 | `e3ce476a20` | 2026-12-16 11:32 | GUI 代码 | fix(gui): close the deferred review minors | 11 files changed, 62 insertions(+), 49 deletions(-) |
| 28 | `9e372fd4ea` | 2026-12-16 11:38 | GUI 构建（exe 记录） | build(gui): record the rebuilt exe after the deferred-minor fixes | 1 file changed, 2 insertions(+), 1 deletion(-) |
| 29 | `47ae8cced5` | 2026-12-16 11:53 | 测试 | test(gui): protect the same-anchor popover fixes | 2 files changed, 19 insertions(+), 3 deletions(-) |


## 第二轮文件变化


| 区域 | 文件 | 说明 |
|---|---|---|
| 固件合成链路 | 无 | src/z8aio、scripts、rules、子模块 gitlink、model-combinations.json 都没有改动 |
| 发布清单 | release-manifest.json | 只把 device_verified 从 false 改成 true（提交 fdbd9b8） |
| GUI 代码 | src/z8aio_gui 7 个文件 | widgets.py 增加约 600 行，model_catalog.py、theme.py、app.py、help_window.py、companion_tools.py、shutter_sound.py |
| 测试 | tests 5 个文件 | test_gui_app.py 增加约 570 行，test_gui_data.py、test_gui_companion_tools.py、test_gui_shutter_sound.py、test_release_tool.py |
| 文档 | README、BASELINE、docs 下 17 份 | 签收记录、用户指南、发布资产、功能清单、exe 构建记录、4 份新设计和计划、5 份分析文档的状态行 |


## 第二轮的分配


| 组 | 对象 | 产物位置 |
|---|---|---|
| F2 | GUI 代码和测试改动，第一轮 GUI 问题状态 | audit-gui.md 第二轮章，audit-tests.md 第二轮章 |
| H2 | 文档、签收记录、exe 记录，第一轮文档问题状态 | audit-docs.md 第二轮章 |
| E2 | device_verified 改动、test_release_tool 改动、用户侧套件在新 HEAD 的复现 | audit-build.md 第二轮章 |
| 主审计组 | 基线测试、合成复现、GUI 数据构建、汇总和裁决 | audit-verification.md 第二轮章，audit-findings.md，audit-summary.md |
