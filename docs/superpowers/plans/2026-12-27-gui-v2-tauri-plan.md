# Z8 ModFusion GUI v2 (Tauri v2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite the Nikon Z8 ModFusion Windows desktop GUI from Python/PySide6 into a lightweight, offline-ready Tauri v2 (Rust + Preact/TypeScript/Tailwind) application with pure-Rust firmware patching, single default recipe pruning, FFmpeg shutter workbench, lazy companion tools, and concise about/license views, while removing the legacy Python GUI cleanly.

**Architecture:** A new `z8-modfusion-gui/` Tauri v2 project handles all I/O, SHA-256 streaming, Nikon Z8 firmware unpacking/patching/repacking, card inspection/writing, and FFmpeg audio processing in Rust background threads, communicating with a lightweight Preact + Tailwind UI via Tauri commands and 60 ms-throttled IPC channels. Python remains solely for firmware composition, CLI release kit generation, and build-time resource assembly (`scripts/build_gui_data.py` + `scripts/validate_and_prune_recipes.py`).

**Tech Stack:** Rust (Tauri v2, Tokio, serde, sha2, sha1, flate2, windows-sys), Preact, TypeScript, Vite, Tailwind CSS v3, lucide-preact, Bun, Python 3.12 (uv/pytest for build scripts and repo tests), slim Windows FFmpeg sidecar.

**Spec:** `docs/superpowers/specs/2026-12-27-gui-v2-tauri-design.md`

## Global Constraints

- Windows 10/11 target; WebView2 MUST use Tauri v2 default Bootstrapper (never Fixed Version).
- Zero bundled fonts (use Windows system font stack); zero PySide6/Qt/Python runtime in the GUI package.
- `recipes.json` uses schema_version 1 with the single current default recipe (`stable-recommended`, 16 default models + `ZF_GRAIN.BIN`); UI hides `RecipeSelector` when `recipes.length === 1` and supports 2 recipes cleanly.
- Output firmware filename MUST come from `release-manifest.json` (`output.filename`, currently `Z_8_AIO_0501p1.bin`), never hardcoded as `Z_8_0311.bin`.
- Read-back SHA-256 verification and post-verification old `.bin` deletion (with path-traversal guard and output-filename guard) are mandatory safety constraints.
- Production frontend MUST NOT include the HTML prototype's scenario simulator bar.
- About/help/license copy MUST be concise and non-redundant; include only licenses for actually bundled components plus `ZF_GRAIN.BIN` notice.
- All Python tests run via `uv run pytest`, Rust tests via `cargo test`, frontend checks via `bun run build` / `bun test`.

## Review Focus

- Stock firmware input is wrong Nikon Z8 version vs corrupted bytes: must distinguish `WRONG_VERSION` from `HASH_MISMATCH` without panicking or allocating unbounded memory.
- Switching recipes or re-writing card with existing `FWEXT/`: must delete stale owned model files not in the active recipe, preserve user `.CFG`, `LUTS/`, `FACEGAL2.BIN`, `FACETHM.BIN`, and `SAFE.FLAG`, and refuse to delete the newly written firmware package when cleaning old `.bin` files.
- `FENESTRA` migration edge cases: `FENESTRA` only renames cleanly to `FWEXT`; `FENESTRA` + `FWEXT` coexistence leaves `FENESTRA` untouched and surfaces warning; leftover `.z8aio-tmp` files are cleaned before writing.
- Mid-write cancellation and mid-import FFmpeg cancellation: must stop cleanly at chunk boundary or kill the FFmpeg child process immediately without leaving orphaned processes or half-written target files.
- Companion tool HTML rewriting and missing local PDF manuals: `Nikon-Slot-Manager.html` must have exact `FENESTRA` → `FWEXT` SHA-256 verification; missing optional dev manuals must fail in strict release mode and degrade gracefully in dev mode.

---

### Task 1: Recipe Validation, Pruning, and Tauri Resource Assembler (Phase 1)

**Files:**
- Create: `scripts/validate_and_prune_recipes.py`
- Modify: `scripts/build_gui_data.py`
- Create: `tests/test_gui_v2_data.py`

- [ ] **Step 1: Write failing tests in `tests/test_gui_v2_data.py`**
  Test:
  1. `validate_and_prune_recipes.py` rejects >2 recipes, 0/2 defaults, path traversal, duplicate targets, hash mismatch; accepts valid 1-recipe & 2-recipe manifests; prunes unreferenced model files on `--apply` while preserving referenced files.
  2. `build_gui_data.py` generates valid `recipes.json` (schema_version=1, 1 default recipe with all 16 default models + `ZF_GRAIN.BIN`), rewrites `Nikon-Slot-Manager.html` (`FENESTRA` → `FWEXT`) with exact hash verification, copies only bundled licenses (no Qt/PySide6/Sarasa), prunes unused models from `assets/models/`, and handles missing optional manuals via `--allow-missing-manuals`.
- [ ] **Step 2: Run `uv run pytest tests/test_gui_v2_data.py` and verify failure.**
- [ ] **Step 3: Add `scripts/validate_and_prune_recipes.py` (migrated from reference with clean CLI + importable API) and rewrite `scripts/build_gui_data.py` for the Tauri v2 resource layout.**
- [ ] **Step 4: Run `uv run pytest tests/test_gui_v2_data.py` and run `scripts/build_gui_data.py` against the local repo (with `--allow-missing-manuals`) + `validate_and_prune_recipes.py --verify-hashes` to verify exit code 0 and zero unused models in output.**
- [ ] **Step 5: Commit Phase 1 data contract & resource assembler.**

---

### Task 2: Initialize Tauri v2 Project Skeleton & Pure-Rust Core (`hash.rs`, `recipe.rs`, `patcher.rs`)

**Files:**
- Create: `z8-modfusion-gui/src-tauri/Cargo.toml`
- Create: `z8-modfusion-gui/src-tauri/build.rs`
- Create: `z8-modfusion-gui/src-tauri/tauri.conf.json`
- Create: `z8-modfusion-gui/src-tauri/capabilities/default.json`
- Create: `z8-modfusion-gui/src-tauri/src/main.rs`
- Create: `z8-modfusion-gui/src-tauri/src/lib.rs`
- Create: `z8-modfusion-gui/src-tauri/src/core/mod.rs`
- Create: `z8-modfusion-gui/src-tauri/src/core/hash.rs`
- Create: `z8-modfusion-gui/src-tauri/src/core/recipe.rs`
- Create: `z8-modfusion-gui/src-tauri/src/core/patcher.rs`
- Modify: `.gitignore` (ignore `z8-modfusion-gui/node_modules/`, `z8-modfusion-gui/dist/`, `z8-modfusion-gui/src-tauri/target/`, `z8-modfusion-gui/src-tauri/resources/`, `z8-modfusion-gui/src-tauri/binaries/`)

- [ ] **Step 1: Scaffold `src-tauri` with `Cargo.toml`, `tauri.conf.json` (default WebView2 Bootstrapper, resources & externalBin), `capabilities/default.json`, and icon from `assets/app.ico`.**
- [ ] **Step 2: Write Rust unit tests in `core/hash.rs`, `core/recipe.rs`, and `core/patcher.rs`**
  Test:
  - CRC16-HQX test vectors matching Python `binascii.crc_hqx`.
  - Streaming SHA-256 with cancellation mid-stream.
  - `Z8MODPT1` patch parser rejecting bad magic, oversized stream, overlapping/out-of-bounds records, append gaps, and applying synthetic copy+data records accurately.
  - Firmware version classifier distinguishing wrong-version package vs hash mismatch.
  - Real-artifact integration test (skipped if `build/inputs/firmware/Z_8_0311.bin` absent) verifying `synthesize_package` produces the exact SHA-256 of `build/aio-z8ext/Z_8_AIO_0501p1.bin`!
- [ ] **Step 3: Implement `core/hash.rs`, `core/recipe.rs`, and `core/patcher.rs` (full XOR table recovery, package unpack, patch stream apply, variable-length repack, CRC16/SHA1/SHA256 verification).**
- [ ] **Step 4: Run `cargo test` in `z8-modfusion-gui/src-tauri` and verify all core tests (including real byte-for-byte firmware synthesis test) pass.**
- [ ] **Step 5: Commit Rust core.**

---

### Task 3: Rust Commands for Firmware Validation, Card Scanning, and Atomic Cancellable Writer

**Files:**
- Create: `z8-modfusion-gui/src-tauri/src/commands/mod.rs`
- Create: `z8-modfusion-gui/src-tauri/src/commands/firmware.rs`
- Create: `z8-modfusion-gui/src-tauri/src/commands/cards.rs`
- Create: `z8-modfusion-gui/src-tauri/src/commands/writer.rs`

- [ ] **Step 1: Write unit tests for `cards.rs` and `writer.rs`**
  Test:
  - `inspect_card_dir`: `clean`, `fenestra_only`, `coexist`, `old_bins`, `readonly`, `low_space`.
  - `writer.rs`:
    - Full write & models-only write with read-back SHA-256 verification.
    - `fenestra_only` lossless rename preserving `.CFG` and `LUTS/`.
    - `coexist` leaves `FENESTRA` untouched and returns `coexistence_warning`.
    - Stale owned model cleanup in `FWEXT/` without touching user files (`.CFG`, `LUTS/`, `FACEGAL2.BIN`, `FACETHM.BIN`, `SAFE.FLAG`).
    - `old_bins` deleted ONLY after verification passes; path traversal and newly written output filename (`Z_8_AIO_0501p1.bin`) are never deleted.
    - Mid-write cancellation returns `CANCELLED` cleanly without leaving partial target files.
    - Read-back `HASH_MISMATCH` reports exact failed file and skips old `.bin` deletion.
- [ ] **Step 2: Implement `commands/firmware.rs`, `commands/cards.rs` (with `#[cfg(windows)]` Win32 removable drive enumeration + cross-platform directory inspection), and `commands/writer.rs` (integrating `core::patcher`, atomic `.z8aio-tmp` writes, 60 ms throttled `Channel<WriteProgress>`, `verification.json` archive, and startup temp cleanup).**
- [ ] **Step 3: Run `cargo test` and verify all firmware/card/writer tests pass.**
- [ ] **Step 4: Commit firmware, cards, and writer commands.**

---

### Task 4: Rust Commands for Shutter Sound Workbench & System/Companion Tools

**Files:**
- Create: `z8-modfusion-gui/src-tauri/src/commands/shutter.rs`
- Create: `z8-modfusion-gui/src-tauri/src/commands/system.rs`
- Modify: `z8-modfusion-gui/src-tauri/src/lib.rs`

- [ ] **Step 1: Write unit tests for `shutter.rs` and `system.rs`**
  Test:
  - WAV rendering & DSP: 48 kHz / 2ch / 16-bit PCM header, 2 ms raised-cosine fade-in/out (first & last frame strictly 0), `-0.3 dBFS` peak normalization, 0.15 s–1.50 s duration clamping, <= 524,288 byte container limit, Windows filename sanitization (reserved names `CON`/`NUL`, illegal chars, <= 111 chars).
  - Downsampled peak computation (fixed-size peak array).
  - FFmpeg decode + export test (when `ffmpeg` is available in PATH) and cancellation handle cleanup.
  - `system.rs`: license path traversal rejection, metadata & resource resolution.
- [ ] **Step 2: Implement `commands/shutter.rs` (FFmpeg sidecar discovery + cancellable child process, streaming PCM decode to temp file + peak array, in-memory preview WAV slice, atomic WAV export to `CUSTOM_SOUND/`) and `commands/system.rs` (app metadata, lazy exe SHA-256, license reader, embedded tool HTML reader / temp-cache browser launch, manual/LUT opener).**
- [ ] **Step 3: Register all commands and managed states in `src-tauri/src/lib.rs` and verify `cargo check` & `cargo test` pass.**
- [ ] **Step 4: Commit shutter & system commands.**

---

### Task 5: Frontend Shell, Styling, IPC Layer, and Core Views (`FlashView`, `AboutView`)

**Files:**
- Create: `z8-modfusion-gui/package.json`
- Create: `z8-modfusion-gui/tsconfig.json`
- Create: `z8-modfusion-gui/vite.config.ts`
- Create: `z8-modfusion-gui/tailwind.config.cjs`
- Create: `z8-modfusion-gui/postcss.config.cjs`
- Create: `z8-modfusion-gui/index.html`
- Create: `z8-modfusion-gui/src/main.tsx`
- Create: `z8-modfusion-gui/src/App.tsx`
- Create: `z8-modfusion-gui/src/app.css`
- Create: `z8-modfusion-gui/src/lib/types.ts`
- Create: `z8-modfusion-gui/src/lib/ipc.ts`
- Create: `z8-modfusion-gui/src/components/NavRail.tsx`
- Create: `z8-modfusion-gui/src/components/CardPicker.tsx`
- Create: `z8-modfusion-gui/src/components/RecipeSelector.tsx`
- Create: `z8-modfusion-gui/src/components/OldBinsModal.tsx`
- Create: `z8-modfusion-gui/src/components/CameraChecklist.tsx`
- Create: `z8-modfusion-gui/src/components/Toast.tsx`
- Create: `z8-modfusion-gui/src/views/FlashView.tsx`
- Create: `z8-modfusion-gui/src/views/AboutView.tsx`

- [ ] **Step 1: Initialize frontend workspace with `bun` (Preact, TypeScript, Vite, Tailwind CSS v3, `lucide-preact`, `@tauri-apps/api`, `@tauri-apps/plugin-dialog`, `@tauri-apps/plugin-opener`, `@tauri-apps/cli`).**
- [ ] **Step 2: Implement `types.ts`, `ipc.ts`, `app.css` (system font stack, Nikon dark/light palette, scrollbar/fade animations), `NavRail.tsx` (responsive 196px / 76px / top bar + theme toggle), and `Toast.tsx`.**
- [ ] **Step 3: Implement `FlashView.tsx` and its subcomponents (`CardPicker`, `RecipeSelector` returning `null` when `recipes.length <= 1`, `OldBinsModal`, `CameraChecklist`), matching the prototype design and state machine with zero simulator bar.**
- [ ] **Step 4: Implement concise `AboutView.tsx` (version/baseline/Build ID/SHA-256 copy cards, concise 3-point risk disclaimer, component license table with modal license viewer and `ZF_GRAIN.BIN` notice).**
- [ ] **Step 5: Add frontend unit tests (via `bun test`) for `RecipeSelector` (1 vs 2 recipes), write readiness gating, and mode switching; run `bun test` and `bun run build`.**
- [ ] **Step 6: Commit frontend shell, FlashView, and AboutView.**

---

### Task 6: Frontend `ShutterView` (Canvas Waveform + Web Audio) and `ToolsView` (Lazy Companion Tools)

**Files:**
- Create: `z8-modfusion-gui/src/views/ShutterView.tsx`
- Create: `z8-modfusion-gui/src/views/ToolsView.tsx`
- Modify: `z8-modfusion-gui/src/App.tsx`

- [ ] **Step 1: Implement `ShutterView.tsx`**
  - File drop / picker triggering `import_shutter_media` with live progress overlay and `cancel_shutter_import` button.
  - High-DPI `<canvas>` waveform rendering peak array, draggable selection body, left/right handles clamped to `0.15s..1.50s`, wheel zoom, `Shift+wheel` / middle-drag pan, zoom buttons & reset.
  - Web Audio API preview decoding rendered slice from `preview_shutter_clip`.
  - Filename input + export target selector (selected card `CUSTOM_SOUND` or app directory `CUSTOM_SOUND`) + `export_shutter_wav`.
- [ ] **Step 2: Implement `ToolsView.tsx`**
  - Top sub-tab bar (`滤镜槽管理`, `LUT 转 NP3`, `LUT 包与手册`).
  - Strict lazy mounting: HTML tool iframe loads from bundled offline resource only when its tab is clicked; includes "在浏览器中打开" button to open the cached local HTML in Edge/Chrome for direct card File System Access API.
  - Resources & manuals tab: F LUT archive card, two YCX81 PDF manual cards (gracefully indicating availability), and Chroma Atlas card clearly tagged `需联网 · 浏览器打开`.
- [ ] **Step 3: Run `bun test` and `bun run build` and verify zero TypeScript/Vite errors.**
- [ ] **Step 4: Commit ShutterView and ToolsView.**

---

### Task 7: Windows Build Script (`scripts/build_gui_exe.ps1`), Legacy PySide6 Cleanup, and Documentation Updates

**Files:**
- Modify: `scripts/build_gui_exe.ps1` (UTF-8 BOM)
- Delete: `src/z8aio_gui/` (entire directory)
- Delete: `tools-src/gui-build/` (entire directory)
- Delete: `tests/test_gui_app.py`, `tests/test_gui_companion_tools.py`, `tests/test_gui_controller.py`, `tests/test_gui_data.py`, `tests/test_gui_shutter_audio.py`, `tests/test_gui_shutter_sound.py`
- Delete: unused GUI-only assets (`assets/LICENSE-Sarasa-OFL-1.1.txt`, `assets/LICENSE-CascadiaMono-OFL-1.1.txt`, `assets/LICENSE-LGPL-3.0.txt`, `assets/LICENSE-Octicons-MIT.txt`, `assets/github.svg`, `assets/help.svg`)
- Modify: `src/z8aio/card_assets.py` (clean up obsolete `z8aio_gui_data` frozen-layout comments/code while keeping all `z8aio` CLI/test functionality intact)
- Modify: `DEVELOPMENT.md`, `README.md`, `docs/release-assets.md`, `docs/release-user-guide.md`, `assets/README.md` (and remove/update `docs/analysis/gui-exe-build.md` if linked)

- [ ] **Step 1: Rewrite `scripts/build_gui_exe.ps1` (with UTF-8 BOM) to run slim FFmpeg check via WSL, run `scripts/build_gui_data.py`, build Tauri v2 release binary via `bun run tauri build`, copy output to `build/gui/`, and verify absence of PySide6/Qt/Sarasa artifacts.**
- [ ] **Step 2: Remove legacy Python GUI (`src/z8aio_gui/`, `tools-src/gui-build/`, old `tests/test_gui_*.py`, unused `assets/` files) and update `src/z8aio/card_assets.py` + `tests/test_card_assets.py` if any test targeted the removed Nuitka frozen layout.**
- [ ] **Step 3: Update `DEVELOPMENT.md`, `README.md`, `docs/release-assets.md`, `docs/release-user-guide.md`, and `assets/README.md` to describe the Tauri v2 GUI in current-state-only prose with zero fixed values and zero broken links.**
- [ ] **Step 4: Run full verification gates:**
  1. `uv run pytest` (fast Python gate — all tests + doc link checks green)
  2. `cargo test` in `z8-modfusion-gui/src-tauri` (all Rust unit + real firmware synthesis tests green)
  3. `bun test && bun run build` in `z8-modfusion-gui` (frontend tests & production bundle green)
  4. Windows native build smoke check via PowerShell (if MSVC + Windows Rust/Bun ready, test `scripts/build_gui_exe.ps1` or `cargo check --target x86_64-pc-windows-msvc`!).
- [ ] **Step 5: Commit cleanup, build script, and doc updates.**
