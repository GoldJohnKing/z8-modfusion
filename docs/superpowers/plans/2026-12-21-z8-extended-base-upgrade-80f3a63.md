# z8-extended Base Upgrade to 80f3a63 (Plan A-prime) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the firmware base from z8-extended `98047ab` to main `80f3a63` (identity `04.71.p3`), re-pin every value that moved with evidence, regenerate the inventory and the first rollback package, and pass the emulator smoke on the new base.

**Architecture:** The pipeline of Plan A stays; this plan changes pins, not code paths: the submodule commit, the base identity, two directory names, the pinned hashes, addresses and site statuses. Every changed value needs evidence from a build, a disassembly or `llvm-nm`. A findings table of everything that moved or changed is a deliverable for the compatibility analysis and Plan B.

**Tech Stack:** Python 3.12 in the project `uv` environment (capstone, keystone-engine, numpy, pytest). LLVM 21.1.8 and 18.1.8 through `tools/`. z8-qemu for the smoke runs.

**Spec:** `docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md` (v10), section 9 and decisions D20, D21.

## Global Constraints

- Work only in the worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/z8-extended-integration` on branch `feat/z8-extended-integration`. Never change a tracked file of the main checkout.
- Never modify anything under `refs/` except by `git checkout` of the pinned commit in `refs/z8-extended`, nor the upstream toolkits in `build/inputs/`.
- Upstream pins: `refs/z8-extended` at `80f3a63bf7f56cbee4738c138c46f388f0c49529`, `refs/NikonFirmwarePatch` at `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf` (tag `v0.5.2`).
- Base identity `04.71.p3`, profile `full`, usb-diag off. Rollback package identity `05.01.p0`.
- The `98047ab` directories `build/base-z8ext-c471/` and `build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2/` stay untouched. The new directories are `build/base-z8ext-c471-80f3a63/` and `build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2/`.
- A pinned value changes only with evidence (design 9.2). A `REGIONS` mismatch, a bundle that differs from the `98047ab` bundle, or two builds that differ stop the task: report, do not adjust.
- Python: the project `uv` environment only. Commit messages are in English. Every task ends with a green fast suite.
- No step asks the user to flash a camera. Do not run smoke in two checkouts at once.

## Review Focus

1. A moved address or word accepted without evidence. The report of Task 2 holds, for each, the old value, the new value and the disassembly or `llvm-nm` line that shows it; the reviewer checks each against the base.
2. A site whose status changed flipped silently. Task 2 step 4 lists each one in the findings table with the decoded new bytes and the bank owner before the expectation changes.
3. Bundle bytes that differ from the `98047ab` bundle. Task 1 step 4: both `cmp` commands print nothing; any difference stops the task.
4. An old directory overwritten. Task 1 step 4 and Task 2 step 2 record `ls -la --time-style=full-iso` of the two old directories with timestamps before the task start.
5. A record that still quotes a `98047ab` value as current. Task 3 step 4 runs a `grep` for `6e842be4`, `78764f24`, `99ad0473`, `0134D646`, `df49620c`, `23ef99a9` over the four record documents; every hit sits in a sentence that names it as the `98047ab` history.

---

### Task 1: Pin, identity and bundle

**Files:**
- Modify: `refs/z8-extended` (gitlink), `src/z8aio/z8ext_nfp.py`, `src/z8aio/z8ext_base.py`, `tests/test_z8ext_base.py`

**Interfaces:**
- Produces: `z8ext_nfp.Z8EXT_COMMIT = "80f3a63bf7f56cbee4738c138c46f388f0c49529"`, `z8ext_nfp.BUNDLE_DIR` (`build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2`), `z8ext_base.BASE_IDENTITY = "04.71.p3"`, `z8ext_base.DEFAULT_OUT` (`build/base-z8ext-c471-80f3a63`). The bundle at the new `BUNDLE_DIR`, byte-identical to the old one.

- [ ] **Step 1: Move the submodule**

Run: `git -C refs/z8-extended fetch origin main && git -C refs/z8-extended checkout --detach 80f3a63bf7f56cbee4738c138c46f388f0c49529 && git -C refs/z8-extended rev-parse HEAD && git -C refs/z8-extended status --short`
Expected: the pin, then an empty status.

- [ ] **Step 2: Write the failing test**

In `tests/test_z8ext_base.py`, `test_build_command_is_the_fixed_command_line_of_the_spec` expects `"04.71"` and `"p3"` in place of `"p2"`. Change nothing else in the test.
Run: `uv run pytest -q tests/test_z8ext_base.py -m "not slow"`
Expected: FAIL on that test (`'p2'` where `'p3'` is expected).

- [ ] **Step 3: Change the constants**

The four values of the Interfaces block, verbatim. Run: `uv run pytest -q tests/test_z8ext_nfp.py tests/test_z8ext_base.py -m "not slow"`
Expected: all passed.

- [ ] **Step 4: Build the bundle and compare it with the old one**

Run: `uv run python -c "from z8aio import z8ext_nfp as n; print(n.build_nfp_bundle())"`
Expected: the new directory path, no error, `verify_bundle` passing with the unchanged pins. A hash refusal means the bundle differs: stop and report DONE_WITH_CONCERNS with both hashes. Do not change a pin.

Run: `cmp build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2/v050_bundle.bin build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2/v050_bundle.bin && cmp build/inputs/nfp-bundles/z8ext-80f3a63-nfp-v0.5.2/manifest.json build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2/manifest.json && echo identical; ls -la --time-style=full-iso build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2 build/base-z8ext-c471 | head -12`
Expected: `identical`, and timestamps of the two old directories before the task start (record them in the report).

- [ ] **Step 5: Commit**

```bash
git add refs/z8-extended src/z8aio/z8ext_nfp.py src/z8aio/z8ext_base.py tests/test_z8ext_base.py
git commit -m "chore(z8ext): pin z8-extended main 80f3a63 and base identity 04.71.p3"
```

### Task 2: Base, shape, symbols, facts and inventory

**Files:**
- Modify: `src/z8aio/z8ext_base.py`, `src/z8aio/z8ext_facts.py`, `tests/test_z8ext_base.py`, `tests/test_z8ext_facts.py`, `BASELINE.md`, `docs/analysis/reconciliation-z8ext-c471-draft.md`
- Regenerate: `docs/analysis/base-z8ext-c471-inventory.md`, `docs/analysis/base-z8ext-c471-inventory.json`

**Interfaces:**
- Consumes: Task 1.
- Produces: the re-pinned constants of `z8ext_base` (`BASE_MAIN_SHA256`, `BASE_PACKAGE_SHA256`, `BASE_BUILD_ID`, `BASE_STAGE_SHA256`, the `*_VA` constants, `QDATA_CRC_WORDS`, `COPY_END_SITE_VA`), the re-pinned `SITES`, decoder addresses and zero runs of `z8ext_facts`, and the findings table (markdown, in the report and in the new `BASELINE.md` section): one row per value that moved or changed, with the old value, the new value and the evidence.

- [ ] **Step 1: Evaluation run**

Run: `uv run pytest -q -m slow tests/test_z8ext_base.py`
Expected: FAIL. Record every failing assertion (the five hashes, the Build ID, each shape site, each symbol) verbatim in the report. This is the evaluation the design asks for.

Run: `uv run python -c "from pathlib import Path; from z8aio import z8ext_base as b; print(b.verify_reproducible(Path('/tmp/opencode/upgrade/repro')))"`
Expected: the five hashes of two identical builds (about 80 seconds). A `RuntimeError` from the comparison of the two builds means the build is not reproducible: stop and report. Then `ls -la --time-style=full-iso build/base-z8ext-c471 | head -6` (the old directory untouched).

- [ ] **Step 2: Re-pin the hashes and the Build ID**

`BASE_MAIN_SHA256`, `BASE_PACKAGE_SHA256`, the three `BASE_STAGE_SHA256` values and `BASE_BUILD_ID` (from `build_id` of the manifest of the first build, `int(value, 16)`) take the values of the double build. Record old and new in the findings table.

- [ ] **Step 3: Re-derive each address that moved, with evidence**

For each failing shape assertion and symbol, find the new value and record old, new and the evidence line:
- Chain head: `zb.branch_target(main[0x4032E130 - VA : +4], 0x4032E130)` gives the new handler VA. Disassemble its first 0x80 bytes with capstone: the `movn w8`/`add`/`cmp w8` pairs and the `b` back to `0x4032E134` (the miss exit). If the handler did not move, say so.
- `runtime` and `wanted`: `tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin/llvm-nm -an build/base-z8ext-c471-80f3a63/stage1/payload.elf | grep -E ' (runtime|wanted)$'`.
- NRAW site `0x40F3E78C` and the ten instructions at its target (compare with `nraw._HANDLER_SHAPE`).
- The four QDATA CRC words: find `0x52929B88` and `0x52823BC8` in the new base (each followed eight bytes later by its `movk`); the pair must stay adjacent. The copy-end pair `0xD2800008`, `0xF2A81808`: find it.
Update the constants; the tests take the addresses from the constants. Run: `uv run pytest -q -m slow tests/test_z8ext_base.py`
Expected: 1 passed.

- [ ] **Step 4: Facts**

Run: `uv run pytest -q -m slow tests/test_z8ext_facts.py`
Expected: FAIL on some pins. Handle each kind:
- `SITES`: a site whose status became CHANGED is a finding. Decode the new bytes with capstone, name the bank owner from `plan.banks`, add the row to the findings table, then set the expectation to `CHANGED`. A site that was CHANGED and is now STOCK is a finding too.
- `REGIONS`: a mismatch is a design-level finding. Stop and report DONE_WITH_CONCERNS with the region and the first differing VA. Do not change the expectation.
- Decoder addresses and ranges: if the handler moved, `text_handler_ranges` reads four new fixed addresses (the `movn`, `cmp`, `movn`, `cmp` words of the new prologue); if the ext_menu bank moved, its range comes from `plan.banks`. Update the expected ranges and literals from the new base and record old and new.
- Zero runs: the two pinned runs take the values of the new inventory.
Run: `uv run pytest -q tests/test_z8ext_facts.py`
Expected: 9 passed.

- [ ] **Step 5: Regenerate the inventory and update the records**

Run: `uv run python scripts/z8ext_inventory.py --output-dir docs/analysis && uv run python scripts/z8ext_inventory.py --output-dir /tmp/opencode/upgrade/inventory-check && cmp docs/analysis/base-z8ext-c471-inventory.md /tmp/opencode/upgrade/inventory-check/base-z8ext-c471-inventory.md && cmp docs/analysis/base-z8ext-c471-inventory.json /tmp/opencode/upgrade/inventory-check/base-z8ext-c471-inventory.json`
Expected: both `cmp` print nothing.

In `docs/analysis/reconciliation-z8ext-c471-draft.md`: the Build ID, the addresses and the site rows that changed; one sentence that the draft now describes the `80f3a63` base.

In `BASELINE.md`: add `## z8-extended C 4.71 底座（build/base-z8ext-c471-80f3a63，2026-12-21）` after the `98047ab` section, with the table of the five hashes, the Build ID, the bundle rows, the font and the toolchain (full values), the sentence on the missing upstream reference hashes, and the findings table. In the heading line of the `98047ab` section add 历史，2026-12-21 被 `80f3a63` 取代. In the submodule table, the `z8-extended` row shows the new commit and names `98047ab` as the first pin.

- [ ] **Step 6: Commit**

```bash
git add src/z8aio/z8ext_base.py src/z8aio/z8ext_facts.py tests/test_z8ext_base.py tests/test_z8ext_facts.py BASELINE.md docs/analysis/base-z8ext-c471-inventory.md docs/analysis/base-z8ext-c471-inventory.json docs/analysis/reconciliation-z8ext-c471-draft.md
git commit -m "feat(z8ext): re-pin the base facts for z8-extended 80f3a63"
```

### Task 3: Rollback package, smoke and records

**Files:**
- Modify: `src/z8aio/smoke.py` (only if the handler moved), `scripts/build_fallback_package.py` (its default base path follows `z8ext_base.DEFAULT_OUT`), `BASELINE.md`, `docs/manual-verification.md`, `docs/plan-device-stages.md`, the design spec (Appendix B and the U2 row)

**Interfaces:**
- Consumes: Task 2 (the new pins and the findings table).
- Produces: the rollback package at `build/fallback-0501p0/` on the `80f3a63` base; the smoke results of the new base.

- [ ] **Step 1: Smoke constants**

If the chain handler moved, `smoke.CHAIN_BASE_HANDLER_Z8EXT` takes the new VA (`Z8EXT_BASE_PROBE_SITES` follows it). Otherwise change nothing.

- [ ] **Step 2: Build the rollback package**

Run: `uv run python scripts/build_fallback_package.py`
Expected: a table with `Z_8_0501p0.bin` at 99,051,117 bytes and `main.main` at 81,807,709 bytes, a new Build ID, the base hash check passing (no `--allow-unpinned-base`).

- [ ] **Step 3: Smoke on the new base**

Run: `uv run pytest -q -s tests/test_smoke_z8ext_base.py`
Expected: 12 passed (7 non-slow, 5 slow). Record the control block values of each probe.

Run: `uv run pytest -q -m slow tests/test_smoke.py -k "probe or boot_smoke"`
Expected: 5 passed (the r32 composite is unchanged).

- [ ] **Step 4: Records**

- `BASELINE.md`: `### 第一回退包（05.01.p0）` moves under the new base section with the new hashes and Build ID; the old subsection stays under the `98047ab` section as history.
- `docs/manual-verification.md` section 十: the run of this task on the `80f3a63` base; one sentence that the `98047ab` run of 2026-12-21 is history.
- `docs/plan-device-stages.md`, step 0 item 3: the 第一回退包 row with the new SHA-256 and Build ID; the build record paragraph with the new base hash and MAIN hash; the dated note updated (the rollback files belong to the z8-extended `80f3a63` version).
- The design spec: Appendix B addresses that moved; the U2 row names the double build on `80f3a63`; section 9.1 gets the new hashes and Build ID in one line.
- Review Focus 5: run `grep -n -i '6e842be4\|78764f24\|99ad0473\|0134d646\|df49620c\|23ef99a9' BASELINE.md docs/manual-verification.md docs/plan-device-stages.md docs/analysis/reconciliation-z8ext-c471-draft.md` and check every hit.

- [ ] **Step 5: Commit**

```bash
git add src/z8aio/smoke.py BASELINE.md docs/manual-verification.md docs/plan-device-stages.md docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md
git commit -m "feat(z8ext): rebuild the rollback package and smoke on z8-extended 80f3a63"
```

### Task 4: Final verification

- [ ] **Step 1:** Run `uv run pytest -q -p no:cacheprovider` (the whole suite, about 21 minutes, no other emulator user). Expected: 0 failed. Add the summary line to section 十 of `docs/manual-verification.md`.
- [ ] **Step 2:** Commit the document if it changed: `git commit -am "docs: record the whole-suite result for the 80f3a63 base"`.

---

## Hand-over

The findings table of Task 2 and the new inventory are the inputs of the compatibility analysis of the overlay layers (design 9.4 step 2) and of Plan B.