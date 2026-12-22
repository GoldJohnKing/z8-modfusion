# Plan C: Card Models, GUI, Release and Docs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce the complete 05.01.p1 on the z8-extended base: the firmware comes from the card-file model scheme (no model in MAIN), the GUI creates `FWEXT` and places the chosen model files, the release assets are regenerated without the model combinations, the documents are rewritten, and the old fenestra-z8 base leaves the repository.

**Architecture:** A new module `z8aio.card_assets` owns the manifest `rules/card-assets.json`, the eight owned `FWEXT` names and the placement rules; the GUI controller calls it instead of `compose()` with a model selection. The model catalog keeps its categories and versions as data (new module `z8aio.catalog`), the MAIN-writing model logic retires. The release script builds one firmware, one patch and `card-models.json`; `release.py` loses the model step. The GUI data build reads `card-assets/` and `manuals/` against the manifest, rewrites the slot manager to `FWEXT`, and ships the manuals. Removal of `refs/fenestra-z8` and `z8aio.base` comes last, with the renames the earlier plans deferred.

**Tech Stack:** Python 3.12 in the project `uv` environment; PySide6 only in the GUI build environment (the project tests skip without it); z8-qemu for V3b and V3d; `tools-src/exfat-inject/build_r31_card.py` for card presets. The Windows exe build (`scripts/build_gui_exe.ps1`) is the user's step and not part of this plan.

**Spec:** design v12: sections 4.6, 4.8, 4.9, 5.1 (S7, S8, S10, S11), 5.2 (V3b positions, V3d), decisions D6, D7, D10 to D19, D21, D24, D27, C12, C13, and section 10 (the decisions of this plan).

## Global Constraints

- Work only in the worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/z8-extended-integration` on branch `feat/z8-extended-integration`. Never change a tracked file of the main checkout. Never modify anything under `refs/`.
- `card-assets/` and `manuals/` stay untracked and git-ignored; only `rules/card-assets.json` (paths, sizes, SHA-256, sources) enters git. Never `git add -A` at the repository root.
- The GUI owns exactly eight `FWEXT` names: `PCNNP700.BIN`, `PCNNP740.BIN`, `PCNNP744.BIN`, `PCNNP750.BIN`, `PCNNP754.BIN`, `QDATA_ANI.BIN`, `QDATA_VEH.BIN`, `ZF_GRAIN.BIN` (C12). Other files are never written or deleted; they are listed in the report.
- A model file is renamed only inside its category (every `PCNNP744_*` becomes `PCNNP744.BIN`); the `slot_id` in the 64-byte `Z8M1` header of an IPU file must equal the slot that belongs to its target name (744 is 0, 754 is 4, 700 is 5, 740 is 6, 750 is 7; S7).
- Bird 744 default version is FIELD1 (D16). Descriptions verbatim (D17): TRUNK1 「来自贴吧用户 残念ながら. 的鸟类对焦模型，据测试是目前效果最好的模型」; FIELD1 「来自贴吧用户 残念ながら. 的另一款鸟类对焦模型，在 TRUNK1 的基础上减少了误报」. Attribution (D18): 百度贴吧尼康吧吧友「残念ながら.」, project "E7.5-preview", https://tieba.baidu.com/p/11307392932.
- `ZF_GRAIN.BIN` is written by default with a checkbox to leave it out (D14). The firmware identity stays `05.01.p1`, GUI `v1.1.0`, kit `1.2.0` (D6). Release file names stay (`Z_8_AIO_0501p1.patch`).
- Commit messages in English. No step asks the user to flash a camera. Do not run smoke in two checkouts at once.

## Review Focus

1. A user's own file in `FWEXT` is deleted or overwritten. Test: Task 1 `test_place_selection_leaves_unowned_files_alone`.
2. A card file whose header `slot_id` disagrees with its target name is placed. Test: Task 1 `test_place_selection_refuses_a_slot_mismatch`.
3. The old same-named release artifacts are overwritten before they are archived. Test: Task 4 `test_build_release_archives_the_previous_artifacts_first`.
4. The slot manager rewrite misses a `FENESTRA` token or is not deterministic. Test: Task 5 `test_rewrite_slot_manager_is_complete_and_deterministic`.
5. `card-assets/` or `manuals/` enters git. Test: Task 5 `test_card_assets_and_manuals_are_not_tracked`.

---

### Task 1: `rules/card-assets.json` and `z8aio.card_assets`

**Files:**
- Create: `rules/card-assets.json`, `src/z8aio/card_assets.py`
- Test: `tests/test_card_assets.py`

**Interfaces:**
- Produces:
  - `rules/card-assets.json`: schema `z8aio-card-assets/v1`; `files`: 18 entries with `path` (relative to `card-assets/`), `size`, `sha256`, `source` (`expeed7-models@ba7270a`, `E7.5-preview (tieba 11307392932)` for TRUNK1 and FIELD1, `Nikon firmware extraction` for `ZF_GRAIN.BIN`), `card_name` (the `FWEXT` name it is placed as), `category` (`700`, `740`, `744`, `750`, `754`, `qdata_ani`, `qdata_veh`, `filmsim`), `version` (`stock`, `opt`, `v2`, `v3`, `v3_cal`, `v4`, `trunk1`, `field1`, `cal`, `v1`, `grain`). The sizes and hashes are the disk facts of `/tmp/opencode/plan-c/inputs.md` section 2 (the design's total of 24,195,434 bytes is superseded: the directory holds 21,936,362 bytes).
  - `OWNED_NAMES: tuple[str, ...]` (the eight names), `CARD_ASSETS_DIR: Path`, `MANIFEST: Path`.
  - `load_manifest() -> dict`; `verify_card_assets(manifest, assets_dir=CARD_ASSETS_DIR) -> dict` (raises `RuntimeError` naming the path, the expected and the found value; returns counts).
  - `slot_id(data: bytes) -> int` (the u32 at `+0x08` of the `Z8M1` header per `refs/z8-extended/modules/ai-af/z8_ai_hub_abi.h:412-425`: 744 is 0, 754 is 4, 700 is 5, 740 is 6, 750 is 7; `+0x20` is the model version; `None` for a file without the magic).
  - `selection_files(manifest, selection: dict[str, str]) -> list[dict]`: for each category with a non-stock version, the manifest entry (card name, source path, sha256).
  - `place_selection(fwext_dir: Path, manifest, selection, zf_grain: bool = True, assets_dir=CARD_ASSETS_DIR) -> dict`: creates `fwext_dir` when missing (no error when it exists); for each owned name: a selected non-stock version is written or overwritten byte for byte after its SHA-256 is verified against the manifest; a stock selection deletes the file when present; `ZF_GRAIN.BIN` written unless `zf_grain` is false (then deleted when present); before writing an IPU file, `slot_id` must equal the slot of the card name (744 is 0, 754 is 4, 700 is 5, 740 is 6, 750 is 7), else `RuntimeError` and nothing written; no other file is touched. Returns `{"written": [...], "deleted": [...], "unowned": [names sorted]}` where each written entry has `card_name`, `source_version`, `sha256`.

- [ ] **Step 1: Write the failing tests** (`tests/test_card_assets.py`): the four Review Focus tests with synthetic files in `tmp_path` (a manifest built in the test; a minimal `Z8M1` header with the magic and a slot id); plus `test_verify_card_assets_reports_a_wrong_hash`, `test_selection_files_renames_inside_the_category`, `test_place_selection_overwrites_and_deletes`.
- [ ] **Step 2:** Run `uv run pytest -q tests/test_card_assets.py`. Expected: FAIL, `ModuleNotFoundError`.
- [ ] **Step 3:** Write the manifest from the disk facts (`sha256sum` and `stat` over `card-assets/`; do not type a hash by hand: generate the file with a small script and commit the result) and implement the module.
- [ ] **Step 4:** Run the test file (all passed) and `uv run python -c "from z8aio import card_assets as c; print(c.verify_card_assets(c.load_manifest()))"` (18 files verified).
- [ ] **Step 5:** Commit: `git add rules/card-assets.json src/z8aio/card_assets.py tests/test_card_assets.py && git commit -m "feat(card): add the card asset manifest and the FWEXT placement rules"`

### Task 2: The catalog and the retirement of the model writes

**Files:**
- Create: `src/z8aio/catalog.py`
- Delete: `src/z8aio/pcnnp.py`, `src/z8aio/qdata.py`, `src/z8aio/models.py`, `tests/test_pcnnp.py`, `tests/test_qdata.py`, `tests/test_models.py`
- Modify: `src/z8aio/compose.py` (the model parameters leave the signature), `src/z8aio_gui/model_catalog.py`, `src/z8aio_gui/controller.py`, `src/z8aio_gui/app.py` (imports), tests that import the old modules

**Interfaces:**
- Produces: `catalog.CATEGORIES` (the seven categories with their keys, labels, variants and file facts, moved from the old modules; the 744 variants gain `trunk1` and `field1` with the D17 descriptions and the D18 attribution), `catalog.DEFAULT_SELECTION` (744 `field1`), `catalog.normalize_selection(selection)`, `catalog.combination_key(selection)` kept for the report.
- `compose()` loses `include_models` and the model-selection parameters (ruling R44 closed); `release.py` and the GUI take the catalog from `z8aio.catalog`.

- [ ] **Step 1:** Write `tests/test_catalog.py`: the seven categories, the 744 variants in order with `field1` first, the two D17 strings verbatim, the attribution fields, `DEFAULT_SELECTION["744"] == "field1"`, `normalize_selection` rejects an unknown version.
- [ ] **Step 2:** Run it (FAIL), implement `catalog.py`, move the data, delete the three modules and their tests, fix every importer (`grep -rn "z8aio.models\\|z8aio.pcnnp\\|z8aio.qdata\\|from .models\\|from .pcnnp\\|from .qdata" src tests scripts`), remove the parameters from `compose()` and the report line `"models": "card-file scheme (Plan C)"` becomes `"models": "card-file scheme"`.
- [ ] **Step 3:** Run the fast suite once (fully green except the GUI tests that need PySide6) and `uv run pytest -q -m slow tests/test_compose.py::test_compose_deterministic` (composite unchanged: MAIN `bae99685…c02f`).
- [ ] **Step 4:** Commit: `git add -A src tests rules && git commit -m "refactor(card): move the model catalog to data and retire the MAIN model writes"` (scoped to `src`, `tests`, `rules`).

### Task 3: GUI controller and companion tools

**Files:**
- Modify: `src/z8aio_gui/controller.py`, `src/z8aio_gui/app.py`, `src/z8aio_gui/__main__.py`, `src/z8aio_gui/companion_tools.py`, `src/z8aio_gui/help_window.py`, `src/z8aio_gui/__init__.py`
- Test: `tests/test_gui_controller.py`, `tests/test_gui_companion_tools.py`

**Interfaces:**
- Produces: `controller.write_fwext(dest: Path) -> Path` (creates the directory when missing, returns it when present, never raises on an existing directory); `controller.generate(...)` builds the firmware through `release.run_build` without models, places the selection with `card_assets.place_selection(out_dir / "FWEXT", ...)`, writes `card-models.json` (fixed name, source version, SHA-256 per placed file, including `ZF_GRAIN.BIN`) into the output directory, and its report lists every write, overwrite and deletion plus the unowned files; the ZF_GRAIN checkbox (`zf_grain: bool = True`) in the step that selects models; `STEP_LABELS` says `FWEXT`; `app.COMPLETION_TEXT` says to copy the `.bin` and the `FWEXT` folder; the `__main__` self-check expects `FWEXT`.
- `companion_tools.COMPANION_TOOLS` gains two entries of kind `file`: `manual_beginner` (title 「入门指南（初级用户）」, source `manuals/Z8-Beginner-Guide.pdf`, staged `Z8-Beginner-Guide.pdf`, 4,214,057 bytes, SHA-256 `76ead8275089f133a7580dd66807313757d48e49f6be1134d7dbb137ddf67d11`) and `manual_full` (title 「固件功能及使用说明（详细）」, source `manuals/YCXz8固件功能及使用说明.pdf`, staged `YCXz8-firmware-manual.pdf`, 4,900,649 bytes, SHA-256 `2b67bd3260a509f6804daef07522968ddb2b03fa12b5df18f79ab59de695aa9e`), descriptions naming the author YCX81; a `MANUAL_KEYS` group so the companion tools page shows a 「使用手册」 section with one 打开 button per entry (the F LUT open flow); `EMBEDDED_TOOL_FILES` grows by the two PDFs; the slot manager description says `FWEXT`.
- `help_window.py`: the FENESTRA texts become `FWEXT` (copy the folder, `SAFE.FLAG`, card migration: rename `FENESTRA` to `FWEXT`, do not keep both); the `ZF_GRAIN.BIN` texts say it is placed by default; the component and license map gains z8-extended (GPL-3.0-only, YCX81) and the E7.5-preview attribution; `__init__.LICENSE_SOURCES` replaces the four fenestra pairs by `refs/z8-extended/LICENSE` and `refs/z8-extended/NOTICE.md`.

- [ ] **Step 1:** Tests first in `tests/test_gui_controller.py` (no PySide6): `write_fwext` on a missing, an existing and a symlinked path; `generate` with a fake `run_build` and fake asset files: the placement report, `card-models.json` content, the ZF_GRAIN checkbox off; in `tests/test_gui_companion_tools.py`: seven tools, five embedded files, the two manual entries with sizes and hashes, `MANUAL_KEYS`. Run (FAIL).
- [ ] **Step 2:** Implement. The slow controller tests that read `build/aio/Z_8_AIO_0501p1.patch` take the patch from `release-manifest.json` under `build/aio-z8ext/` (Task 4 produces it; until then mark them `xfail(strict=False)` with the reason and remove the marker in Task 4).
- [ ] **Step 3:** Run the two files and the fast suite. Commit: `git add -u src tests && git commit -m "feat(gui): create FWEXT, place the card models and ship the manuals"`

### Task 4: Release assets

**Files:**
- Rewrite: `scripts/build_release_patch.py`
- Modify: `src/z8aio/release.py`, `release-manifest.json`, `tests/test_release_tool.py`
- Delete: `model-combinations.json`

**Interfaces:**
- Produces: `build_release_patch.py`: (1) `compose()` into `build/aio-z8ext/`; (2) `render_patch(stock_main, base_main)` with the 16-byte rule unchanged, output `build/aio-z8ext/Z_8_AIO_0501p1.patch`; (3) before any output is written, the previous artifacts (`build/aio/` products and the tracked `release-manifest.json`, `model-combinations.json`) are copied into `build/archive-0xF9CAEA98/` when that directory does not hold them yet (hash check); (4) `card-models.json` (schema `z8-modfusion-card-models/v1`: the eight owned names, the versions available per category from the catalog, the default selection, the SHA-256 of each manifest file); (5) `release-manifest.json` v4 without the combinations block: `build_id` `0x5503F436`, `device_verified` false, `patch` (size, SHA-256, records), `card_models`, `card_assets` (the manifest path and its SHA-256), the stock references; the release notes text names the new Build ID and SHA-256. `release.run_build` applies the patch and repacks, without the model step; `load_combinations` and `_apply_models` are deleted; the kit readme says `FWEXT` and the card-file models.
- The patch is rendered against the stock MAIN; its records and data bytes are new facts to be recorded by the test (S10: the user-side rebuild equals the manifest hash; S11: the independent unpack through `nikon-fw-key-tool/decrypt_firmware.py` gives five modules with correct CRC).

- [ ] **Step 1:** Tests first in `tests/test_release_tool.py`: the archive step (`test_build_release_archives_the_previous_artifacts_first`, with a fake previous directory), the manifest shape (no `combinations`, `card_models` present, `device_verified` false), S10 and S11 as slow tests against the real inputs, `card-models.json` content; the golden constants (patch records, data bytes, SHA-256) are filled from the first real run and then pinned. Run (FAIL).
- [ ] **Step 2:** Implement; run the script once (`uv run python scripts/build_release_patch.py`); fill the golden constants; remove the `xfail` markers of Task 3.
- [ ] **Step 3:** Run the file (slow included) and the fast suite. Commit: `git add -u src scripts tests release-manifest.json && git rm -q model-combinations.json && git commit -m "feat(release): build one firmware and the card model list instead of model combinations"`

### Task 5: GUI data build, slot manager rewrite, manuals, licenses

**Files:**
- Modify: `scripts/build_gui_data.py`, `src/z8aio_gui/companion_tools.py` (the rewritten slot manager hash and size), `src/z8aio_gui/__init__.py`
- Test: `tests/test_gui_data.py`

**Interfaces:**
- Produces: `build_gui_data.py` reads the 18 files of `card-assets/` through `card_assets.verify_card_assets` (S7), `card-models.json`, the two manuals under their ASCII names, the F LUT package v0.5.2 (`build/inputs/lut/NikonFirmwarePatch-v0.5.2-F-LUT.zip`, 1,588,621 bytes, SHA-256 `ab59a1f3259f54bd5f649607abf30a366cec85ec2823a81e2033d5fe25ab4b53`; downloaded from the NikonFirmwarePatch v0.5.2 release when missing, hash checked before use), the licenses `refs/z8-extended/LICENSE` and `NOTICE.md`; `rewrite_slot_manager(src: Path) -> bytes`: verifies the source SHA-256 `5101b1be78f524ca42c6d77fbddd0f7e41d8f3afcf6c7b09fa4817915cb3bf07`, replaces every uppercase `FENESTRA` with `FWEXT` (113 tokens), writes the result into the data dir and records its size and SHA-256 in `companion_tools.py`; the data directory layout adds `manuals/`; the Nuitka stage whitelist grows by the files it now carries (the count in the test follows the list).

- [ ] **Step 1:** Tests first: `test_rewrite_slot_manager_is_complete_and_deterministic` (no `FENESTRA` left, `Fenestra` and `fenestra` untouched, two runs equal, `resolveFenestraDir` text now reads `FWEXT` at the three places the design names, the export name `Nikon-FWEXT-Slots.zip`); `test_slot_manager_dir_lookup_under_fwext` (a Python model of `resolveFenestraDir` on the rewritten text: a root named `FWEXT` returns the root, a child `FWEXT` is found, otherwise it is created); `test_card_assets_and_manuals_are_not_tracked` (`git ls-files card-assets manuals` empty); `test_gui_data_layout_has_manuals_and_assets`; the data build on the real inputs as a slow test.
- [ ] **Step 2:** Implement; download the F LUT package when missing (`curl -L` from the release asset URL recorded in `docs/release-assets.md`; stop and report when the hash differs).
- [ ] **Step 3:** Run the file and the fast suite. Commit: `git add -u src scripts tests && git commit -m "feat(gui-data): build from card assets, rewrite the slot manager to FWEXT and ship the manuals"`

### Task 6: Removal and renames

**Files:**
- Delete: `refs/fenestra-z8` (submodule), `src/z8aio/base.py`, `tests/test_base.py`, `tools-src/exfat-inject/embed_fen_card.py`, `src/z8aio/harvest/__pycache__`
- Modify: `.gitmodules`, `src/z8aio/compose.py` (`fen_ws` becomes `base_ws`; report schema `z8aio-compose/v2`), `src/z8aio/chain.py` (`fenestra_handler` becomes `base_handler`), `src/z8aio/menus.py` (owner label `z8ext`), `src/z8aio/liveguard.py` (`FEN_WANTED_VA` becomes `BASE_WANTED_VA`), `src/z8aio/nraw.py` comments, `src/z8aio/smoke.py` (r32 comments), `tests/test_relocate.py`, `tests/test_chain.py`, `tests/test_identity.py`, `tests/test_nraw.py` (fixtures on the new base), `tools-src/exfat-inject/build_r31_card.py` (presets `fwext-safe`: `FWEXT/SAFE.FLAG`; `root-safe`: `SAFE.FLAG` at the card root), `tests/test_smoke.py`, `tests/test_gui_data.py` (the fenestra exceptions file), `BASELINE.md` (submodule table)

**Interfaces:**
- Produces: no reference to `refs/fenestra-z8`, `reproduce_base` or `z8aio.base` in code; the names above; V3b at three positions (legacy `FENESTRA/SAFE.FLAG`, `FWEXT/SAFE.FLAG`, card root) each a slow test; V3d `test_boot_smoke_with_empty_fwext_card_is_active` (the `fwext-empty` card: `boot_phase` 2, `enabled_mask` 0x1FF); `z8-qemu/.local/blank-card.raw` linked; a slow test that holds `docs/analysis/conflicts-z8ext-c471.md` equal to a fresh generation.

- [ ] **Step 1:** Tests first for the new smoke cases and the conflicts-document sync (RED on the missing presets).
- [ ] **Step 2:** Remove and rename; `git submodule deinit -f refs/fenestra-z8 && git rm -f refs/fenestra-z8 && rm -rf .git/modules/refs/fenestra-z8` is not allowed here (the modules directory belongs to the main repository): run `git submodule deinit -f refs/fenestra-z8` and `git rm -f refs/fenestra-z8` only, and say in the report that the `.git/modules` entry stays (it is the main repository's).
- [ ] **Step 3:** Run the fast suite, then `uv run pytest -q -m slow tests/test_smoke.py -k "probe or boot_smoke"` (V1 to V3d). Commit: `git add -u .gitmodules src tests tools-src docs BASELINE.md && git commit -m "chore: remove the fenestra-z8 base and rename the last fenestra identifiers"`

### Task 7: Documents

- [ ] **Step 1:** `README.md`: 项目简介, 功能概览, 使用说明 (`FWEXT`), 已知限制 (`ZF_GRAIN.BIN` now distributed with its source; the model defaults and the 「策略开关」), 发布方式与许可证 (z8-extended GPL-3.0-only with attribution, NFP v0.5.2, no fenestra), 致谢 (YCX81/z8-extended; 残念ながら. E7.5-preview with the link), English summary.
- [ ] **Step 2:** `docs/feature-catalog.md` (the new base's features, the three layers, the card-file models), `docs/release-assets.md` (the new exe row, the GUI data list with the manuals, the card assets and their sources, the license notes), `docs/release-user-guide.md` (the `FENESTRA` to `FWEXT` rename instruction, no parallel directories, the card model files and the 「策略开关」, the REQ files as the advanced weights-only method (C13), `ZF_GRAIN.BIN`, the manuals).
- [ ] **Step 3:** `BASELINE.md` (submodule table without fenestra-z8; the new freeze: composite hashes, patch, `device_verified` false), `docs/plan-device-stages.md` (5.3 with D21: D3 first on the complete package; the rollback table stays as Plan A-prime wrote it), `docs/manual-verification.md` (V3b at three positions, V3d, S7 to S12 results). Run `grep -n -i fenestra README.md docs/feature-catalog.md docs/release-assets.md docs/release-user-guide.md` and judge every hit (history sections stay).
- [ ] **Step 4:** Commit: `git commit -am "docs: rewrite the user documents for the card-file model scheme and the z8-extended base"` (after `git status` shows no untracked file of ours).

### Task 8: Final verification

- [ ] **Step 1:** `uv run pytest -q -rs -p no:cacheprovider` once, to the end (about 25 minutes, no other emulator user). Expected: 0 failed. Record the line in `docs/manual-verification.md`.
- [ ] **Step 2:** `uv run python scripts/build_release_patch.py` once more and `uv run python scripts/build_gui_data.py` once; record the patch SHA-256, the manifest SHA-256 and the data directory file count in `BASELINE.md`. Commit the documents: `git commit -am "docs: record the complete 05.01.p1 artifacts"`.

---

## Hand-over

The complete 05.01.p1 is `build/aio-z8ext/Z_8_AIO_0501p1.bin` with the patch and `card-models.json` beside it; the user builds the Windows exe with `scripts/build_gui_exe.ps1`, runs the interactive emulator checks, and starts the device stages with the complete package (D21).