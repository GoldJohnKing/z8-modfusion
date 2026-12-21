# Plan B: compose() on the z8-extended Base Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Switch the composite pipeline `compose()` from the r32 base to the z8-extended `80f3a63` base so that the three ModFusion layers (card-wav, spaf, glue) build, pass every audit, and pass the emulator smoke V1 to V4 on the composite.

**Architecture:** The overlay code paths stay; what changes is where things live and what is checked against the new base. A new module `tail.py` owns the layout of the four appended MAIN pages (design 4.4) and every module takes its trampoline address from it. `compose()` takes the new base from `z8ext_base`, stops writing the seven models into MAIN (the card-file scheme of Plan C supplies them), extends the card-wav executable map record, and runs three new audits. The reconciliation table is rebuilt for the new base (D23). `menus.py` and the string id audit get the rules of design 4.7. The smoke probes move to the new addresses.

**Tech Stack:** Python 3.12 in the project `uv` environment (capstone, keystone-engine, numpy, unicorn, pytest); z8-qemu for the smoke runs; `tools-src/exfat-inject/build_r31_card.py` for card templates.

**Spec:** `docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md` (v11): sections 4.4, 4.5, 4.7, 5.1 (S3 to S6, S9, S12), 5.2 (V2, V3, V4), decisions D22 to D27, and the audit `docs/analysis/overlay-compat-audit-z8ext-80f3a63.md` (sections 2 and 3). Plan A-prime produced the base and its inventory (`docs/analysis/base-z8ext-c471-inventory.json`).

## Global Constraints

- Work only in the worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/z8-extended-integration` on branch `feat/z8-extended-integration`. Never change a tracked file of the main checkout. Never modify anything under `refs/`.
- The base is `z8ext_base.reproduce_z8ext_base()` (`build/base-z8ext-c471-80f3a63/`, identity `04.71.p3`, Build ID `0xABB06030`). The composite identity stays `05.01.p1`. The composite MAIN is 81,874,944 bytes; the package is 99,118,352 bytes.
- Never place any own unit or trampoline below the boot copy end `0x40C00000`, never in a bank of `plan.banks`, and never in an NFP window. The tail pages `0x44F71000..0x44F75000` are the only place.
- No audit, test or acceptance rule is relaxed to make the build pass. A check that must change gets a new rule with its own test.
- ROM keeps the stock QData and PCNNP bodies: `compose()` writes no model. `refs/fenestra-z8` and `z8aio.base` stay in the repository (Plan C removes them); nothing in `compose()` calls them after this plan.
- Python: the project `uv` environment only. Commit messages in English. No step asks the user to flash a camera. Do not run smoke in two checkouts at once.

## Review Focus

1. A trampoline placed outside the tail pages or overlapping another unit. Test: Task 1 `test_assert_layout_rejects_overlap_and_out_of_page`, run by `compose()` on every build.
2. The executable map record's pre-image is not the card-wav record and the step still writes. Test: Task 5 `test_extend_exec_map_refuses_a_wrong_preimage`.
3. The composite differs from the base outside the layer write sets and the reconciled sites, or inside an NFP window without a disposition. Tests: Task 6 `test_base_integrity_flags_a_stray_byte`, `test_nfp_windows_flag_a_stray_byte`.
4. A moved spaf unit that stores into itself or holds a self-referential `adrp`/`adr` outside the dropped stubs. Test: Task 6 `test_units_readonly_rejects_self_store_and_adrp`.
5. `menus.py` accepts a base whose `0x403DB694` window carries anything but the z8-extended page lookup hook. Test: Task 3 `test_derive_menu_dispositions_rejects_a_foreign_hook_in_the_lookup_window`.

---

### Task 1: `tail.py`, the layout of the appended pages

**Files:**
- Create: `src/z8aio/tail.py`
- Test: `tests/test_tail.py`

**Interfaces:**
- Produces:
  - `PAGE_A = 0x44F71000`, `PAGE_BC = 0x44F72000`, `PAGE_D = 0x44F74000`, `TAIL_END = 0x44F75000`
  - `IMAGE_LEN = 81_874_944`, `GROWTH = 67_235`, `BANNER_VA = 0x44F74FF3` (13 bytes)
  - `UNITS: dict[str, tuple[int, int]]` = name to (VA, length): `spaf-core (0x44F71000, 1552)`, `chain-shim (0x44F71800, 32)`, `nraw-shim (0x44F71840, 40)`, `liveguard-shim (0x44F71880, 36)`, `spaf-arena (0x44F72000, 7600)`, `spaf-defaults-shim (0x44F74000, 192)`, `cwburst-shim-a (0x44F74200, 64)`, `cwburst-shim-b (0x44F74240, 64)`, `cwburst-shim-c (0x44F74280, 64)`, `banner (0x44F74FF3, 13)`
  - `CARDWAV_APPEND_END = 0x44F70708` (the appended area without its last 13 bytes)
  - `EXEC_MAP_VA = 0x44F16050` (32 bytes); `EXEC_MAP_PREIMAGE` and `EXEC_MAP_POSTIMAGE` as 32-byte `bytes` (`struct.pack("<IIQQQ", ...)` of `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}` and `{2, 15, 0x44F6C000, 0x44F75000, 0x44F6C000}`)
  - `spaf_window() -> tuple[int, int]` = `(PAGE_A, TAIL_END)`, the four pages (the relocation planner `relocate.plan_relocation` requires a window of at least 0x33C0 bytes, which the three pages of core and arena do not meet; the planner still places core at `PAGE_A` and arena at `PAGE_BC`, and page D stays for the shims)
  - `assert_layout() -> None`: every unit inside the tail, no two units overlapping, every unit after `CARDWAV_APPEND_END`, the banner at `IMAGE_LEN - 13` from `0x40160000`, raises `AssertionError` naming the unit.
  - `assert_branch_range(src: int, dst: int) -> None`: raises `ValueError` when `abs(dst - src) >= 0x8000000`.
  - `padding(image_len_before_units: int) -> bytes`: zeros from `image_len_before_units` up to `PAGE_A`.

- [x] **Step 1: Write the failing tests**

```python
def test_assert_layout_accepts_the_plan_layout():
    tail.assert_layout()

def test_assert_layout_rejects_overlap_and_out_of_page(monkeypatch):
    units = dict(tail.UNITS); units["chain-shim"] = (0x44F71000 + 100, 32)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(AssertionError, match="chain-shim"):
        tail.assert_layout()
    units = dict(tail.UNITS); units["nraw-shim"] = (0x40A36000, 40)
    monkeypatch.setattr(tail, "UNITS", units)
    with pytest.raises(AssertionError, match="nraw-shim"):
        tail.assert_layout()

def test_assert_branch_range():
    tail.assert_branch_range(0x44F71800, 0x4032E130)
    with pytest.raises(ValueError):
        tail.assert_branch_range(0x44F71800, 0x44F71800 + 0x8000000)

def test_exec_map_records():
    assert tail.EXEC_MAP_PREIMAGE == struct.pack("<IIQQQ", 2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000)
    assert tail.EXEC_MAP_POSTIMAGE[16:24] == struct.pack("<Q", 0x44F75000)
    assert tail.padding(0x44F70708 - 0x40160000) == bytes(0x44F71000 - 0x44F70708)
```

- [x] **Step 2:** Run `uv run pytest -q tests/test_tail.py`. Expected: FAIL, `ModuleNotFoundError: No module named 'z8aio.tail'`.
- [x] **Step 3:** Implement `src/z8aio/tail.py` with the Interfaces block verbatim. `assert_layout` also checks that the lengths in `UNITS` are the real unit lengths (it imports nothing; Task 2 makes the owners of the units assert their own size against `UNITS`).
- [x] **Step 4:** Run the test file. Expected: 4 passed.
- [x] **Step 5:** Commit: `git add src/z8aio/tail.py tests/test_tail.py && git commit -m "feat(z8ext): add the tail page layout module"`

### Task 2: Trampoline addresses from `tail.py`

**Files:**
- Modify: `src/z8aio/liveguard.py` (`FEN_WANTED_VA`, `SHIM_VA`, `PATCH_VA`), `src/z8aio/nraw.py` (`NRAW_SHIM_VA`), `src/z8aio/spaf_defaults.py` (`SHIM_VA`), `src/z8aio/cwburst.py` (`SHIM_BASE`, `SHIM_A_VA`, `SHIM_B_VA`, `SHIM_C_VA`, `SHIM_END`), `tests/test_liveguard.py`, `tests/test_nraw.py`, `tests/test_spaf_defaults.py`, `tests/test_cwburst.py`, `tests/test_chain.py`, `tests/test_relocate.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `liveguard.FEN_WANTED_VA = z8ext_base.WANTED_VA` (0x4019FB0C), `liveguard.SHIM_VA = 0x44F71880`, `nraw.NRAW_SHIM_VA = 0x44F71840`, `spaf_defaults.SHIM_VA = 0x44F74000`, `cwburst.SHIM_BASE = SHIM_A_VA = 0x44F74200`, `cwburst.SHIM_B_VA = 0x44F74240`, `cwburst.SHIM_C_VA = 0x44F74280`, `cwburst.SHIM_END = 0x44F742C0`; every module asserts the length of what it writes against `tail.UNITS[name][1]`. `relocate.plan_relocation` keeps its signature and takes the window `tail.spaf_window()` (`(tail.PAGE_A, tail.TAIL_END)`, ruling R46) from its caller.

- [x] **Step 1:** In each of the four test files, change the expected addresses to the values above (the tests build synthetic images and pin the shim VAs); run the four files. Expected: FAIL on the old constants.
- [x] **Step 2:** Change the constants and add the length assertions (for example in `cwburst.derive_cwburst`: `assert SHIM_END - SHIM_BASE == tail.UNITS["cwburst-shim-a"][1] * 3`). Run the four files plus `tests/test_chain.py` and `tests/test_relocate.py` (their slow tests use the r32 base only through `relocate`; they must pass with the window passed explicitly). Expected: all passed except the slow ones that need `compose()` (they are updated in Task 7).
- [x] **Step 3:** Commit: `git add -u src tests && git commit -m "refactor(z8ext): take the trampoline addresses from the tail layout"`

### Task 3: `menus.py` rules and string id claims for the new base

**Files:**
- Modify: `src/z8aio/menus.py`, `src/z8aio/stringids.py`, `tests/test_menus.py`, `tests/test_stringids.py`

**Interfaces:**
- Consumes: `z8ext_facts.spaf_dropped_hooks_status(stock, base, banks)`, `z8ext_facts.SITES`, `z8ext_facts.text_handler_ranges`, `z8ext_facts.ext_menu_id_literals`, `z8ext_facts.nfp_string_range`.
- Produces:
  - `menus.LOOKUP_HOOK_VA = 0x403DB694`, `menus.LOOKUP_HANDLER_VA = 0x401B7C2C`, `menus.PASSTHROUGH_BASE_HOOKS: frozenset[int] = {0x403DB694, 0x40D60EC8, 0x40618B84, 0x40618BE0}`.
  - `derive_menu_dispositions(...)` rule 1 becomes: the window `0x403AF53C` + 0x2000 equals stock (unchanged); the window `0x403DB694` + 64 equals stock except its first word, which is a `b` to `LOOKUP_HANDLER_VA`; rule 3: each of the 32 dropped hooks is either stock in the base or its VA is in `PASSTHROUGH_BASE_HOOKS` (the base hook stays, spaf does not write there); any other state raises `RuntimeError` naming the VA and its owner from `spaf_dropped_hooks_status`.
  - `stringids.NFP_ID_CLAIMS = (0xC41, 0xCC0)`; `stringids.Z8EXT_ID_CLAIMS = ((0x1F40, 0x1F4B), (0x1F50, 0x1F70))` added to the claims `assert_new_ids` checks; a comment states D24 (the module-page rule and `0xFAD` stay as a conservative constraint from the r17 era).

- [x] **Step 1: Write the failing tests**

```python
def test_derive_menu_dispositions_rejects_a_foreign_hook_in_the_lookup_window(...):
    # a base whose word at 0x403DB694 is a b to another address
    with pytest.raises(RuntimeError, match="0x403db694"):
        menus.derive_menu_dispositions(...)

def test_derive_menu_dispositions_accepts_the_four_base_hooks(...):
    # the 32 hooks: 28 stock, 4 at PASSTHROUGH_BASE_HOOKS with a base branch
    ...  # passes and drops exactly 32 hooks

def test_assert_new_ids_rejects_the_nfp_and_z8ext_ranges():
    # 0xC41, 0xCC0, 0x1F40, 0x1F6F are rejected; 0xFAD and 0xFAE..0xFC2 are accepted
```

- [x] **Step 2:** Run the two files. Expected: FAIL.
- [x] **Step 3:** Implement the rules. The slow test of `tests/test_menus.py` (the real base) must use `z8ext_base.reproduce_z8ext_base()` and stock.
- [x] **Step 4:** Run the two files. Expected: all passed.
- [x] **Step 5:** Commit: `git add -u src tests && git commit -m "feat(z8ext): adapt the menu checks and the string id claims to the new base"`

### Task 4: The reconciliation table for the new base

**Files:**
- Modify: `rules/reconciliation.json`, `src/z8aio/compose.py` (`SANCTIONED_MULTI_WRITERS`), `tests/test_compose.py` (the three `test_reconciler_*` tests), `docs/analysis/reconciliation-z8ext-c471-draft.md` (one sentence: superseded by the table)

**Interfaces:**
- Produces: `rules/reconciliation.json` with owner name `z8ext` in every party list in place of `fenestra`; entries: `va:0x4032E130` (action text rewritten for the handler `0x401EE070`, miss exit `0x401FDD84`, expected `z8ext_word` = the base word `17faffd0`); `va:0x40F3E78C`; `va:0x40F3D814`; the three identity ranges with parties `z8ext`, `spaf`, `cardwav`, `z8aio/identity`; `range:0x4327C6B8-0x4327C6C0` (kept, R4); `va:0x41184D8C` (parties `z8ext` only, overlay does not write); `range:0x44F16050-0x44F16070` (parties `cardwav`, `z8aio/tail`; rule: the tail layer extends the end field; expected pre-image and post-image from `tail.py`); `range:0x44F71000-0x44F75000` in place of `range:0x40A32000-0x40A40F00`; `range:0x44F74FF3-0x44F75000` in place of `range:0x44F70708-0x44F70715`. `SANCTIONED_MULTI_WRITERS` gains the end field of the map record (`0x44F16060`, 4 bytes, parties `cardwav` and `z8aio/tail`, reason: the tail layer extends the executable map).

- [x] **Step 1:** Update the three reconciler tests to the new entries (synthetic images): the chain entry names `0x401EE070`; the map record entry resolves with two writers; a write at `0x44F16060` is sanctioned. Run them. Expected: FAIL.
- [x] **Step 2:** Rebuild the table and the whitelist entry. Keep the schema `z8aio-reconciliation/v1`.
- [x] **Step 3:** Run `uv run pytest -q tests/test_compose.py -k "reconciler or unsanctioned"`. Expected: passed.
- [x] **Step 4:** Commit: `git add -u rules src tests docs && git commit -m "feat(z8ext): rebuild the reconciliation table for the z8-extended base"`

### Task 5: `compose()` on the new base

**Files:**
- Modify: `src/z8aio/compose.py`, `src/z8aio/audit/pointers.py` (`image_len` default `81_874_944`), `src/z8aio/audit/report.py` (base from `z8ext_base`, output `docs/analysis/conflicts-z8ext-c471.md`), `src/z8aio/ramalias.py` (sanctioned writes), `tests/test_compose.py`, `tests/test_audit.py`, `tests/test_ramalias.py`

**Interfaces:**
- Consumes: Tasks 1 to 4, `z8ext_base.reproduce_z8ext_base`, `z8ext_base.assert_base_shape`, `z8ext_base.payload_symbols`, `z8ext_base.assert_live_symbols`.
- Produces: `compose(...)` without the model writes (the parameters that selected models stay in the signature and are ignored; the report records `"models": "card-file scheme (Plan C)"`); new function `extend_exec_map(image: bytearray) -> None` (asserts the 32 bytes at `EXEC_MAP_VA - VA` equal `tail.EXEC_MAP_PREIMAGE`, writes `EXEC_MAP_POSTIMAGE`, asserts the result); the spaf window `tail.spaf_window()`; the chain shim at `tail.UNITS["chain-shim"][0]`; image growth: the card-wav appended bytes minus their last 13 bytes, `tail.padding`, then the four pages, length `tail.IMAGE_LEN`; `copy_end_unchanged` kept, `assert_copy_end` now only asserts the base value `0x40C00000` is unchanged; `ram_alias_census` treats a write as sanctioned when its range lies inside a reconciliation entry.

- [x] **Step 1: Write the failing tests**

```python
def test_extend_exec_map_refuses_a_wrong_preimage():
    img = bytearray(0x44F16070 - VA)
    with pytest.raises(RuntimeError, match="0x44f16050"):
        compose.extend_exec_map(img)
    img[0x44F16050 - VA : 0x44F16070 - VA] = tail.EXEC_MAP_PREIMAGE
    compose.extend_exec_map(img)
    assert img[0x44F16050 - VA : 0x44F16070 - VA] == tail.EXEC_MAP_POSTIMAGE
```
plus in `tests/test_compose.py`: `EXPECTED_MAIN_LEN = 81_874_944`, the identity and chain site test asserts the base word at `0x4032E130` is `17faffd0` and the handler `0x401EE070`, the copy-end test asserts `0x40C00000`, `test_compose_include_models_false` becomes `test_compose_writes_no_model` (the QData and PCNNP regions of the composite equal stock, through `z8ext_facts.REGIONS`), the envelope tests expect 99,118,352 bytes.

- [x] **Step 2:** Run `uv run pytest -q -m slow tests/test_compose.py`. Expected: FAIL.
- [x] **Step 3:** Implement. Call `tail.assert_layout()` at the start of `compose()` and `tail.assert_branch_range` for every own trampoline against its target and against the stock site it hooks. Remove the `free_windows`, `plan_relocation` and `assert_shim_window` calls from `compose()` (the functions and their unit tests stay). `reproduce_base()` is replaced by `z8ext_base.reproduce_z8ext_base()`; the owner name is `z8ext`.
- [x] **Step 4:** Run `uv run pytest -q -m slow tests/test_compose.py tests/test_audit.py tests/test_ramalias.py`. Expected: all passed. Record the composite's MAIN SHA-256 and Build ID in the report.
- [x] **Step 5:** Commit: `git add -u src tests docs && git commit -m "feat(z8ext): compose the overlay layers on the z8-extended base"`

### Task 6: Three new audits

**Files:**
- Create: `src/z8aio/audit/nfp_windows.py`, `src/z8aio/audit/base_integrity.py`, `src/z8aio/audit/units_readonly.py`
- Delete: `src/z8aio/harvest/nfp.py`, `tests/test_nfp_parity.py`
- Modify: `src/z8aio/compose.py` (calls), `tests/test_audit.py`

**Interfaces:**
- Produces:
  - `nfp_windows.assert_nfp_windows(image, base, reconciled: set[range]) -> dict`: for every window of `z8ext_facts.nfp_windows(BUNDLE_DIR)`, the composite equals the base unless the window overlaps a reconciled range; returns counts.
  - `base_integrity.assert_base_integrity(image, base, writes: list[Write], reconciled: set[range]) -> dict`: every byte that differs from the base lies inside a write's range or a reconciled range; returns the count of compared bytes and the first stray VA in the error.
  - `units_readonly.assert_units_readonly(units: dict[str, UnitPlacement], dropped_stub_offsets: frozenset[int]) -> dict`: with capstone over each unit's bytes: no store whose address comes from the unit's own address (`adrp`/`adr` to self followed by a store, or an absolute literal inside the unit's range); `adrp`/`adr` with a target inside the unit are allowed only at offsets in `dropped_stub_offsets` (for the spaf core: `{0xD0, 0xDC, 0xEC}`, the three dropped passthrough stubs); returns the counts.

- [x] **Step 1: Write the failing tests** (`tests/test_audit.py`): `test_nfp_windows_flag_a_stray_byte` (a synthetic bundle manifest with one window; a changed byte inside raises `RuntimeError` with the VA; the same byte inside a reconciled range passes), `test_base_integrity_flags_a_stray_byte`, `test_units_readonly_rejects_self_store_and_adrp` (keystone: `adrp x8, .` + `str x8, [x8]` inside the unit raises; the same at a dropped stub offset passes; `adrp x8, <outside>` passes).
- [x] **Step 2:** Run `uv run pytest -q tests/test_audit.py -m "not slow"`. Expected: FAIL.
- [x] **Step 3:** Implement the three modules; call them from `compose()` after `audit_applied` with the reconciled ranges from the reconciliation entries; delete `harvest/nfp.py` and its test.
- [x] **Step 4:** Run `uv run pytest -q -m slow tests/test_audit.py tests/test_compose.py`. Expected: all passed.
- [x] **Step 5:** Commit: `git add -A src tests && git commit -m "feat(z8ext): add the NFP window, base integrity and unit read-only audits"`

### Task 7: Smoke V2 and V3 on the composite, V4 template

**Files:**
- Modify: `src/z8aio/smoke.py`, `tests/test_smoke.py`, `tools-src/exfat-inject/build_r31_card.py` (preset `fwext-empty`), `docs/manual-verification.md` (V4 procedure)

**Interfaces:**
- Produces: `smoke.PROBE_SITES` = `{0x4032DB6C: "spaf-textquery-stub", 0x4032E130: "chain-head", 0x44F6D0F8: "chain-cardwav-stub", 0x44F71040: "chain-spaf-entry", 0x44F71800: "chain-shim", 0x401EE070: "chain-base-handler", 0x44F71840: "nraw-shim", 0x44F71880: "liveguard-shim", 0x44F74000: "spaf-defaults-shim", 0x44F74040: "spaf-defaults-entry-1", 0x44F74080: "spaf-defaults-entry-2", 0x44F72000: "spaf-arena"}`; `EVENT_DRIVEN` = the two defaults entries, `nraw-shim`, `liveguard-shim`, `spaf-defaults-shim`, `spaf-arena`; `CHAIN_GATES` unchanged (six names); `NF_MOD_ALL = 0x1FF` and `NF_MOD_ALL_Z8EXT` removed (its uses take `NF_MOD_ALL`); the card template `build/cards/fwext-empty.raw` from the new preset.

- [x] **Step 1:** Update `tests/test_smoke.py`: the V1 to V3c tests build the composite through `compose()` into a temporary directory (as today), expect `enabled_mask` `0x1FF`, and V2 uses the new `PROBE_SITES`. Run `uv run pytest -q -m slow tests/test_smoke.py -k "probe or boot_smoke"`. Expected: FAIL (old sites).
- [x] **Step 2:** Change the constants; add the preset `fwext-empty` (an empty `FWEXT` directory) to `build_r31_card.py` next to `fen-empty`; build `build/cards/fwext-empty.raw`.
- [x] **Step 3:** Run the smoke tests of step 1. Expected: all passed (V1 208 checks, V2 six gates hit, V3 `0x1FF`).
- [x] **Step 4:** Run V4 by hand with the `fwext-empty` card as `docs/manual-verification.md` describes for `FENESTRA` (120 seconds, `PREAD_LOG`, `tools/preadlog.so`), then record the result and the FWEXT variant of the criteria in that document. Commit: `git add -u src tests tools-src docs && git commit -m "feat(smoke): probe the composite on the z8-extended base and add the FWEXT card preset"`

### Task 8: Records

- [x] **Step 1:** `BASELINE.md`: a section `## 05.01.p1 合成（z8-extended 80f3a63 底座）` with the composite MAIN SHA-256, package SHA-256, Build ID, the length 81,874,944 and 99,118,352, the date; the r32 freeze section stays as history.
- [x] **Step 2:** `docs/manual-verification.md`: a new section `## 十一、z8-extended 底座上的合成结果（关卡四到六）` with V1 to V4 results, the three audits' counts, S12.
- [x] **Step 3:** The spec: section 7.2 rows U3 and U4 already closed; add a line to 9.6 that Plan B is complete with the composite's hashes.
- [x] **Step 4:** Run the whole suite once: `uv run pytest -q -p no:cacheprovider` (about 25 minutes). Expected: 0 failed. Commit: `git commit -am "docs: record the composite on the z8-extended base"`

---

## Hand-over

Plan C starts from `compose()` on the new base, `rules/reconciliation.json`, the three audits, the smoke sites, and the `fwext-empty` card preset. Plan C removes `refs/fenestra-z8`, `z8aio.base`, `harvest` leftovers and the r32 smoke constants, and builds the release assets.