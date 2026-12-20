# z8-extended Integration, Plan A: Foundation (Gates 1 to 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the reproducible z8-extended C 4.71 + NFP v0.5.2 base, write its inventory, and produce the first rollback package `05.01.p0`, while the existing r32 pipeline stays green.

**Architecture:** Plan A leaves the r32 pipeline (`base.py`, `compose()`) untouched. New modules sit beside it: `z8ext_c_units.py` (import hook), `z8ext_nfp.py` (NFP bundle), `z8ext_base.py` (base build), `z8ext_facts.py` (pinned facts and inventory), `fallback.py` (rollback package). `smoke.py` gains parameters whose defaults equal today's behaviour. Plan B switches `compose()` to the new base (card-wav and spaf layers). Plan C does the card-file model scheme, the GUI, the manuals and the release documents.

**Tech Stack:** Python 3.12 in the project `uv` environment (capstone, fonttools, keystone-engine, numpy, unicorn, pytest). LLVM 21.1.8 and 18.1.8 from the main checkout's `tools/`. z8-qemu (GoldJohnKing fork) for the smoke runs.

**Spec:** `docs/superpowers/specs/2026-12-20-z8-extended-c471-nfp-v0.5.2-integration-design.md` (v9). This plan implements sections 4.1 in part, 4.2, 4.3 in part, the facts part of 4.7 with the draft of the reconciliation table, 4.9 in part (the three record documents), 5.1 (S1, S2), 5.2 (V1, V3, V3b, V3c) and 5.4. It closes gates 1, 2 and 3. It closes gate 4 in part: the first rollback package and V1, V3, V3b and V3c. S3 to S6, S9, V2 and V4 close gate 4 in Plan B.

Partial on purpose: section 4.1 keeps `refs/fenestra-z8` and the pin of `refs/z8-qemu-ycx81` (`d371ead7b3804a90342a6b57bc5bc3d55124ab62`), because the r32 pipeline still builds in Plan A. Plan C removes `refs/fenestra-z8`, and the migration of the emulator is a separate plan (D12). Section 4.3 lives in the new module `z8ext_base.py`. The rewrite of `base.py` with the name `reproduce_base()` is Plan B.

Beyond the named sections, the plan also contains: the copy-end check in `assert_base_shape` (a fact of 4.4), the zero-run and bank-diff inventory (facts for 3.2 and C5), `ext_menu_id_literals` (one method for the string id count of 4.7), the parameterization of `execution_probe` in `smoke.py`, and record edits in `docs/plan-device-stages.md` and `docs/manual-verification.md`.

## Global Constraints

- Work only in the worktree `/home/gjk/.local/share/opencode/worktree/d0ebfd/z8-extended-integration` on branch `feat/z8-extended-integration`. Never change a tracked file of the main checkout.
- Never modify anything under `refs/`, nor the upstream toolkits `build/inputs/*.zip` and `build/inputs/nfp-v0.5.2/`. The C-unit hook returns upstream bytes and edits no file.
- Upstream pins: `refs/z8-extended` at `98047ab59787527a43d4fdf0adfa7e3c8e32aec8`, `refs/NikonFirmwarePatch` at `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf` (tag `v0.5.2`; tag `v0.4.0` at `67807d51231fef3e24e6b9cf4846e3cb8dd5f402` must exist).
- Python: the project `uv` environment only (`uv sync`, `uv run`). No pip, no global install. Toolchains come from the main checkout through symlinks in `tools/` (gitignored).
- Font for the base build: `build/inputs/fonts/NotoSansSC[wght].ttf`, SHA-256 `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`. Never use Microsoft YaHei.
- Base identity `04.71.p2`, profile `full`, usb-diag off. Fallback package identity `05.01.p0`, stock length 99,051,117 bytes.
- `card-assets/` and `manuals/` are local only. Never `git add` them.
- Do not call `compose()` with its default output directory inside the worktree.
- Commit messages are in English. Every task ends with a green fast suite: `uv run pytest -m "not slow" -q -p no:cacheprovider`.
- No step asks the user to flash a camera.
- Do not run smoke in this worktree and in the main checkout at the same time. Both use the same `z8-qemu/.local`.

## Review Focus

1. A bundle or base directory that exists with wrong hashes must stop the build and stay untouched. Tests: Task 3 step 1 (`test_existing_bundle_with_other_hash_is_never_overwritten`), Task 4 step 1 (`test_build_refuses_existing_dir_and_wrong_font_hash`).
2. A font file with a wrong hash must fail before the build starts and name expected and got. Test: Task 4 step 1 (same test).
3. An NFP checkout without the two tags, or a z8-extended checkout at another commit, must fail before anything compiles. Tests: Task 3 step 1 (`test_check_repos_rejects_wrong_commit`), Task 4 step 1 (`test_preflight_rejects_wrong_z8ext_commit`).
4. A fallback MAIN whose length is not 81,807,709, or a base that fails a shape assertion, must be refused. Tests: Task 6 step 1, Task 4 step 1.
5. `llvm-nm` output without `runtime` or `wanted` must stop the build and name both. Test: Task 4 step 1 (`test_live_symbol_check_names_missing_symbols`).

---

### Task 1: Worktree environment and baseline

**Files:**
- Modify: `.gitmodules` (add `refs/z8-extended`, pin `refs/NikonFirmwarePatch`)
- Produce (untracked): `tools/`, `build/`, `z8-qemu/.local`, `.venv`

**Interfaces:**
- Produces: the environment every later task uses: `tools/env.sh` plus toolchain symlinks, `build/inputs/` with the font, the r32 cache products, the emulator environment, submodules at the pins, `.venv`.

- [ ] **Step 1: Tools**

Run:
```bash
MAIN=/home/gjk/git-repos/Nikon_Z8_AIO_Firmware
mkdir -p tools && cp "$MAIN/tools/env.sh" tools/env.sh
for d in llvm-18.1.8-noble llvm-19.1.7 llvm-21.1.8-ubuntu llvm-libs preadlog.so; do ln -sfn "$MAIN/tools/$d" "tools/$d"; done
bash -c 'source tools/env.sh && clang-21 --version | head -1 && tools/llvm-18.1.8-noble/usr/lib/llvm-18/bin/clang-18 --version | head -1 && tools/llvm-19.1.7/bin/clang --version | head -1 && llvm-nm --version | head -1'
git status --short
```
Expected: `Ubuntu clang version 21.1.8 (6ubuntu1)`, `Ubuntu clang version 18.1.8 (20ubuntu8)`, a line that starts with `clang version 19.1.7`, one `llvm-nm` version line. `git status --short` prints nothing.

- [ ] **Step 2: Submodules**

This step needs network access: it clones the submodules, adds the new one and fetches the tags.

Run:
```bash
git submodule update --init
git submodule add https://github.com/YCX81/z8-extended.git refs/z8-extended
git -C refs/z8-extended checkout --detach 98047ab59787527a43d4fdf0adfa7e3c8e32aec8
git -C refs/NikonFirmwarePatch fetch origin --tags
git -C refs/NikonFirmwarePatch checkout --detach b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf
git add .gitmodules refs/z8-extended refs/NikonFirmwarePatch
git submodule status
git -C refs/NikonFirmwarePatch rev-parse 'v0.5.2^{commit}' 'v0.4.0^{commit}'
```
Expected: `status` lists `refs/z8-extended` at `98047ab` and `refs/NikonFirmwarePatch` at `b01d1a6`. The last command prints `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf` and `67807d51231fef3e24e6b9cf4846e3cb8dd5f402`. `refs/fenestra-z8` stays in this plan. Plan C removes it together with its last references.

- [ ] **Step 3: Build inputs and cached products**

Run:
```bash
mkdir -p build/inputs/fonts
cp -a "$MAIN/build/inputs/." build/inputs/
cp -a "$MAIN/build/base-r32" "$MAIN/build/cardwav-ref" "$MAIN/build/nfp-ref" "$MAIN/build/aio" build/
ln -sfn "$MAIN/build/cards" build/cards
if [ ! -f '/tmp/opencode/spike-z8ext/fonts/NotoSansSC[wght].ttf' ]; then
  curl -L -o 'build/inputs/fonts/NotoSansSC[wght].ttf' 'https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf'
  curl -L -o build/inputs/fonts/OFL.txt 'https://raw.githubusercontent.com/google/fonts/main/ofl/notosanssc/OFL.txt'
else
  cp '/tmp/opencode/spike-z8ext/fonts/NotoSansSC[wght].ttf' /tmp/opencode/spike-z8ext/fonts/OFL.txt build/inputs/fonts/
fi
sha256sum 'build/inputs/fonts/NotoSansSC[wght].ttf' build/inputs/NikonFirmwarePatch-v0.5.2-toolkit.zip build/inputs/stock_main.bi
```
Expected: `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`, `07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5`, `2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853`.

Then copy the second rollback package of spec 5.4 into the worktree:

```bash
mkdir -p build/archive-0xF9CAEA98
cp /home/gjk/.local/share/opencode/worktree/d0ebfd/audit-bb910332/build/verify-0xF9CAEA98/out/Z_8_AIO_0501p1.bin build/archive-0xF9CAEA98/
sha256sum build/archive-0xF9CAEA98/Z_8_AIO_0501p1.bin
```
Expected: `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`. This is the r32-base 05.01.p1 with Build ID `0xF9CAEA98`, signed off on the camera on 2026-12-16. It is local only, like everything under `build/`.

- [ ] **Step 4: Emulator environment**

Run:
```bash
mkdir -p z8-qemu/.local
for d in build firmware sensor-14bit.raw venv; do ln -sfn "$MAIN/z8-qemu/.local/$d" "z8-qemu/.local/$d"; done
ls z8-qemu/.local/build/qemu-system-aarch64 z8-qemu/.local/firmware/EX.bi z8-qemu/.local/sensor-14bit.raw z8-qemu/.local/venv/bin/python
```
Expected: four paths. `.local` is a real directory with four links. The z8-qemu repository ignores the directory `.local/`. The pattern matches directories only, so a link named `.local` would show as untracked. `smoke.py` reads `.local/venv/bin/python`, `.local/build/qemu-system-aarch64`, `.local/firmware/EX.bi` and `.local/sensor-14bit.raw` under `Z8Q`.

- [ ] **Step 5: Python environment and baseline**

Run:
```bash
uv sync
uv run python -c "import z8aio, capstone, fontTools, keystone, numpy, unicorn; print('env ok')"
uv run pytest -m "not slow" -q -p no:cacheprovider
```
Expected: `env ok`. The suite ends with 0 failed. On 2026-12-16 the main checkout gave 437 passed and 3 skipped. A different skip count is acceptable. A failure is not: stop and report it.

- [ ] **Step 6: Commit**

```bash
git add .gitmodules refs/z8-extended refs/NikonFirmwarePatch
git commit -m "chore(submodules): add z8-extended C 4.71 and pin NikonFirmwarePatch v0.5.2"
```

### Task 2: C-unit import hook

**Files:**
- Create: `src/z8aio/z8ext_c_units.py`
- Test: `tests/test_z8ext_c_units.py`

**Interfaces:**
- Produces:
  - `C_UNITS: frozenset[str]` equal to `{"precapture", "pixelshift", "pixelshift-af"}`
  - `TARGET_MODULE: str` equal to `"patches.z8patch.compiled"`
  - `wrap_compile_unit(module, toolkit_dir: Path)`: replaces `module.compile_unit` in place and returns the original function
  - `install(toolkit_dir: Path) -> None`: idempotent. Inserts a `sys.meta_path` finder. After `TARGET_MODULE` executes, the finder calls `wrap_compile_unit` on it.
  - `uninstall() -> None`: idempotent.

- [ ] **Step 1: Write the failing tests**

```python
import importlib
import json
import sys
import types
from pathlib import Path

import pytest

from z8aio import z8ext_c_units as cu


def _fake_upstream(tmp_path: Path, payload: bytes):
    root = tmp_path / "up"
    (root / "resources").mkdir(parents=True)
    profile = {
        "precapture": {
            "bytes": len(payload),
            "sha256": "sha-of-payload",
            "symbols": {},
            "source_sha256": {"a.c": "s"},
            "compiler": "c",
            "flags": [],
            "resource": "resources/precapture.bin",
        }
    }
    (root / "resources" / "compiled.json").write_text(json.dumps({"units": profile}))
    mod = types.ModuleType(cu.TARGET_MODULE)
    mod.ROOT = root
    mod.sha = lambda b: "sha-of-payload" if b == payload else "other"
    mod.source_files = lambda name: {"a.c": "s"}
    mod.compile_unit = lambda name, compiler="clang": (b"LOCAL", {"bytes": 5})
    return mod, profile


def _fake_toolkit(tmp_path: Path, profile: dict, payload: bytes) -> Path:
    tk = tmp_path / "tk"
    (tk / "resources").mkdir(parents=True)
    (tk / "resources" / "compiled.json").write_text(json.dumps({"units": profile}))
    (tk / "resources" / "precapture.bin").write_bytes(payload)
    return tk


def test_c_unit_returns_upstream_bytes_and_meta(tmp_path):
    payload = b"UPSTREAM-BYTES"
    mod, profile = _fake_upstream(tmp_path, payload)
    tk = _fake_toolkit(tmp_path, profile, payload)
    original = cu.wrap_compile_unit(mod, tk)
    assert original("precapture") == (b"LOCAL", {"bytes": 5})
    code, meta = mod.compile_unit("precapture", "clang")
    assert code == payload
    assert meta["bytes"] == len(payload)
    assert meta["sha256"] == "sha-of-payload"
    assert meta["resource"] == "resources/precapture.bin"
    assert meta["source_sha256"] == {"a.c": "s"}


def test_non_c_units_delegate_to_the_local_compiler(tmp_path):
    payload = b"UPSTREAM-BYTES"
    mod, profile = _fake_upstream(tmp_path, payload)
    tk = _fake_toolkit(tmp_path, profile, payload)
    cu.wrap_compile_unit(mod, tk)
    assert mod.compile_unit("about") == (b"LOCAL", {"bytes": 5})


@pytest.mark.parametrize("damage", ["bytes", "compiled", "source"])
def test_damaged_inputs_are_refused(tmp_path, damage):
    payload = b"UPSTREAM-BYTES"
    mod, profile = _fake_upstream(tmp_path, payload)
    tk = _fake_toolkit(tmp_path, profile, payload)
    if damage == "bytes":
        (tk / "resources" / "precapture.bin").write_bytes(b"X" * len(payload))
    elif damage == "compiled":
        drifted = json.loads(json.dumps(profile))
        drifted["precapture"]["sha256"] = "drift"
        (tk / "resources" / "compiled.json").write_text(json.dumps({"units": drifted}))
    else:
        mod.source_files = lambda name: {"a.c": "changed"}
    cu.wrap_compile_unit(mod, tk)
    with pytest.raises(AssertionError):
        mod.compile_unit("precapture", "clang")


def test_install_wraps_a_real_import_and_uninstall_restores(tmp_path):
    pkg = tmp_path / "patches" / "z8patch"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg.parent / "__init__.py").write_text("")
    (pkg / "compiled.py").write_text(
        "from pathlib import Path\n"
        "ROOT = Path(__file__).resolve().parents[2]\n"
        "def sha(b): return 's' if b == b'UPSTREAM-BYTES' else 'other'\n"
        "def source_files(name): return {'a.c': 's'}\n"
        "def compile_unit(name, compiler='clang'): return (b'LOCAL', {})\n"
    )
    payload = b"UPSTREAM-BYTES"
    unit = {
        "bytes": len(payload),
        "sha256": "s",
        "symbols": {},
        "source_sha256": {"a.c": "s"},
        "compiler": "c",
        "flags": [],
        "resource": "resources/precapture.bin",
    }
    (tmp_path / "resources").mkdir()
    (tmp_path / "resources" / "compiled.json").write_text(json.dumps({"units": {"precapture": unit}}))
    tk = _fake_toolkit(tmp_path, {"precapture": unit}, payload)
    sys.path.insert(0, str(tmp_path))
    try:
        cu.install(tk)
        cu.install(tk)  # idempotent
        mod = importlib.import_module(cu.TARGET_MODULE)
        assert mod.compile_unit("about") == (b"LOCAL", {})
        code, meta = mod.compile_unit("precapture", "clang")
        assert code == payload
        assert meta["sha256"] == "s"
        cu.uninstall()
        cu.uninstall()  # idempotent
        sys.modules.pop(cu.TARGET_MODULE, None)
        mod2 = importlib.import_module(cu.TARGET_MODULE)
        assert mod2.compile_unit("precapture", "clang") == (b"LOCAL", {})
    finally:
        sys.path.remove(str(tmp_path))
        for name in list(sys.modules):
            if name == "patches" or name.startswith("patches."):
                del sys.modules[name]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest -q tests/test_z8ext_c_units.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'z8aio.z8ext_c_units'`.

- [ ] **Step 3: Implement `src/z8aio/z8ext_c_units.py`**

`wrap_compile_unit` reads the unit profile from `module.ROOT / "resources" / "compiled.json"` and from `toolkit_dir / "resources" / "compiled.json"`. For a name in `C_UNITS` it asserts three things, each with a message that names the unit: the two profiles are equal, `module.source_files(name)` equals `profile["source_sha256"]`, and the toolkit file `(toolkit_dir / profile["resource"]).read_bytes()` has the profile's `bytes` and `module.sha`. It then returns `(code, meta)` where `meta` has the keys `bytes`, `sha256`, `symbols`, `source_sha256`, `compiler`, `flags`, `resource` taken from the profile. Other names go to the original function. The finder is a `importlib.abc.MetaPathFinder` that matches only `TARGET_MODULE`, delegates to `importlib.machinery.PathFinder.find_spec`, and wraps the loader's `exec_module`. `wrap_compile_unit` itself reads no file. The reads of both `compiled.json` files, the call to `module.source_files(name)` and the three asserts run inside the replacement `compile_unit`, at call time, and only when the name is in `C_UNITS`. The install test puts a `resources/compiled.json` under the fake `ROOT`, so it proves the hook on a C unit call: with the hook installed the call returns the upstream bytes, and after `uninstall` a fresh import returns the local bytes.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest -q tests/test_z8ext_c_units.py`
Expected: 6 passed.

- [ ] **Step 5: Commit**

```bash
git add src/z8aio/z8ext_c_units.py tests/test_z8ext_c_units.py
git commit -m "feat(z8ext): add the import hook that feeds upstream prebuilt C units to the NFP relocator"
```

### Task 3: NFP bundle

**Files:**
- Create: `src/z8aio/z8ext_nfp.py`
- Test: `tests/test_z8ext_nfp.py`

**Interfaces:**
- Consumes: `z8ext_c_units.install` (Task 2), `env.run_tool`, `fixtures.ensure_stock_main`.
- Produces:
  - `REPO_ROOT: Path`, absolute (`Path(__file__).resolve().parents[2]`). Every path constant is built from it, because the child process runs with another working directory.
  - `NFP_REPO: Path` (`refs/NikonFirmwarePatch`), `Z8EXT_REPO: Path` (`refs/z8-extended`)
  - `Z8EXT_COMMIT: str`, `NFP_COMMIT: str`, `REVERTED_COMMIT: str`
  - `LLVM21_BIN: Path` (`tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin`)
  - `TOOLKIT_ZIP: Path`, `TOOLKIT_ZIP_SHA256: str` (`07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5`), `TOOLKIT_DIR: Path` (`build/inputs/nfp-v0.5.2/NikonFirmwarePatch-v0.5.2`)
  - `BUNDLE_DIR: Path` (`build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2`)
  - `BUNDLE_ZLIB_SHA256: str`, `BUNDLE_MANIFEST_SHA256: str`, `RELOC_ON_STOCK_MAIN_SHA256: str`, seeded with `792436d1b83aade12d89abcc772a91dc45c50f67625b649923885392c4ea5d26`, `0048cd7cb0233654911747c6ff6271094b102f32fcc5788ca39a62c720159a3e`, `5db537822f43dafabb5802619548934ee390cdf61877f6295833c429bba0fca5`
  - `check_repos() -> None`: raises `RuntimeError` that names the repository, the expected value and the value found when the HEAD of `Z8EXT_REPO` is not `Z8EXT_COMMIT`, the HEAD of `NFP_REPO` is not `NFP_COMMIT`, `v0.5.2^{commit}` is not `NFP_COMMIT`, `v0.4.0^{commit}` is not `REVERTED_COMMIT`, or a tag is missing. It runs git with `subprocess`, not with `env.run_tool`.
  - `ensure_toolkit() -> Path`: raises `RuntimeError` when `TOOLKIT_ZIP` is missing or its SHA-256 is not `TOOLKIT_ZIP_SHA256`. The message contains `hash`, the expected value and the value found, and nothing is extracted in that case. When `TOOLKIT_DIR` does not exist, it extracts the zip there. Then it compares the three C unit files of `z8ext_c_units.C_UNITS` on three sources: the entry in the zip (read with `zipfile`, no extraction), the file in `TOOLKIT_DIR/resources/`, and the profile in `TOOLKIT_DIR/resources/compiled.json` (`bytes` and `sha256`). It reads no other `.bin` file. A C unit without an entry in `compiled.json` raises `RuntimeError` that names the unit. It returns `TOOLKIT_DIR`.
  - `verify_bundle(bundle_dir: Path = BUNDLE_DIR) -> dict`: keys `zlib_sha256`, `manifest_sha256`, `raw_sha256`, `reloc_on_stock_main_sha256`, `apply_windows`, `revert_windows`, `chained_hooks`. Raises `RuntimeError` on a mismatch with the pinned constants and when `v050_bundle.bin` or `manifest.json` is missing or unreadable. Every message contains the word `hash`.
  - `build_nfp_bundle(out_dir: Path = BUNDLE_DIR) -> Path`. There is no `force` parameter: this function never replaces a directory.
  - `main(argv: list[str] | None = None) -> int`: `--build --output DIR`. This is the child process entry.

- [ ] **Step 1: Write the failing tests**

```python
import hashlib
import json
import subprocess
import zipfile
import zlib
from pathlib import Path

import pytest

from z8aio import z8ext_c_units, z8ext_nfp as nfp


def _synthetic_bundle(tmp_path: Path):
    raw = b"payload-bytes"
    z = zlib.compress(raw, 9)
    d = tmp_path / "bundle"
    d.mkdir()
    (d / "v050_bundle.bin").write_bytes(z)
    manifest = {
        "schema": "z8-extended.nfp_v052_bundle/v1",
        "bundle": {
            "file": "v050_bundle.bin",
            "compression": "zlib",
            "zlib_bytes": len(z),
            "zlib_sha256": hashlib.sha256(z).hexdigest(),
            "raw_bytes": len(raw),
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
        },
        "reloc_on_stock_main_sha256": "abc",
        "chained_hooks": {"k": "v"},
        "apply_v050": [{"va": "0x402ce18c", "size": 4, "purpose": "p"}],
        "revert_v040": [{"va": "0x402ce18c", "size": 4, "purpose": "p"}],
    }
    (d / "manifest.json").write_text(json.dumps(manifest))
    return d, hashlib.sha256(z).hexdigest(), hashlib.sha256((d / "manifest.json").read_bytes()).hexdigest()


def _pin(monkeypatch, zsha, msha):
    monkeypatch.setattr(nfp, "BUNDLE_ZLIB_SHA256", zsha)
    monkeypatch.setattr(nfp, "BUNDLE_MANIFEST_SHA256", msha)
    monkeypatch.setattr(nfp, "RELOC_ON_STOCK_MAIN_SHA256", "abc")


def _git(args, cwd):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def _git_repo(path: Path, subject: str) -> str:
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    _git(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", subject], path)
    return _git(["rev-parse", "HEAD"], path)


def test_verify_bundle_reports_hashes_and_counts(tmp_path, monkeypatch):
    d, zsha, msha = _synthetic_bundle(tmp_path)
    _pin(monkeypatch, zsha, msha)
    info = nfp.verify_bundle(d)
    assert info["zlib_sha256"] == zsha
    assert info["manifest_sha256"] == msha
    assert info["apply_windows"] == 1
    assert info["revert_windows"] == 1
    assert info["chained_hooks"] == {"k": "v"}


def test_tampered_blob_is_refused(tmp_path, monkeypatch):
    d, zsha, msha = _synthetic_bundle(tmp_path)
    _pin(monkeypatch, zsha, msha)
    (d / "v050_bundle.bin").write_bytes((d / "v050_bundle.bin").read_bytes() + b"x")
    with pytest.raises(RuntimeError, match="hash"):
        nfp.verify_bundle(d)


def test_missing_bundle_file_is_refused_with_a_hash_message(tmp_path, monkeypatch):
    d, zsha, msha = _synthetic_bundle(tmp_path)
    _pin(monkeypatch, zsha, msha)
    (d / "v050_bundle.bin").unlink()
    with pytest.raises(RuntimeError, match="hash"):
        nfp.verify_bundle(d)


def test_existing_bundle_with_other_hash_is_never_overwritten(tmp_path, monkeypatch):
    out = tmp_path / "existing"
    out.mkdir()
    (out / "junk.txt").write_text("keep")
    calls = []
    monkeypatch.setattr(nfp, "check_repos", lambda: None)
    monkeypatch.setattr(nfp, "ensure_toolkit", lambda: out)

    def fake_run(cmd, cwd=None, check=True):
        calls.append(cmd)
        raise AssertionError("the builder must not run")

    monkeypatch.setattr(nfp.env, "run_tool", fake_run)
    with pytest.raises(RuntimeError, match="hash"):
        nfp.build_nfp_bundle(out)
    assert calls == []
    assert sorted(p.name for p in out.iterdir()) == ["junk.txt"]
    assert (out / "junk.txt").read_text() == "keep"


def test_wrong_toolkit_zip_hash_is_refused_before_extraction(tmp_path, monkeypatch):
    z = tmp_path / "toolkit.zip"
    z.write_bytes(b"not the toolkit")
    out = tmp_path / "tk"
    monkeypatch.setattr(nfp, "TOOLKIT_ZIP", z)
    monkeypatch.setattr(nfp, "TOOLKIT_DIR", out)
    with pytest.raises(RuntimeError, match="hash"):
        nfp.ensure_toolkit()
    assert not out.exists()


def test_tampered_manifest_is_refused(tmp_path, monkeypatch):
    d, zsha, msha = _synthetic_bundle(tmp_path)
    _pin(monkeypatch, zsha, msha)
    manifest = json.loads((d / "manifest.json").read_text())
    manifest["chained_hooks"] = {"k": "tampered"}
    (d / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(RuntimeError, match="hash"):
        nfp.verify_bundle(d)


def test_other_reloc_pin_is_refused(tmp_path, monkeypatch):
    d, zsha, msha = _synthetic_bundle(tmp_path)
    _pin(monkeypatch, zsha, msha)
    monkeypatch.setattr(nfp, "RELOC_ON_STOCK_MAIN_SHA256", "other")
    with pytest.raises(RuntimeError, match="hash"):
        nfp.verify_bundle(d)


def _synthetic_toolkit(tmp_path: Path, names) -> tuple[Path, Path]:
    payload = b"UPSTREAM-BYTES"
    src = tmp_path / "unpacked" / "NikonFirmwarePatch-v0.5.2"
    (src / "resources").mkdir(parents=True)
    units = {}
    for name in names:
        units[name] = {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "symbols": {},
            "source_sha256": {},
            "compiler": "c",
            "flags": [],
            "resource": f"resources/{name}.bin",
        }
        (src / "resources" / f"{name}.bin").write_bytes(payload)
    (src / "resources" / "compiled.json").write_text(json.dumps({"units": units}))
    z = tmp_path / "toolkit.zip"
    with zipfile.ZipFile(z, "w") as archive:
        for f in sorted(src.rglob("*")):
            archive.write(f, f.relative_to(src.parent))
    return z, tmp_path / "nfp-v0.5.2" / "NikonFirmwarePatch-v0.5.2"


def _pin_toolkit(monkeypatch, z: Path, out: Path) -> None:
    monkeypatch.setattr(nfp, "TOOLKIT_ZIP", z)
    monkeypatch.setattr(nfp, "TOOLKIT_ZIP_SHA256", hashlib.sha256(z.read_bytes()).hexdigest())
    monkeypatch.setattr(nfp, "TOOLKIT_DIR", out)


def test_toolkit_extracts_from_a_good_zip_and_refuses_a_damaged_c_unit(tmp_path, monkeypatch):
    z, out = _synthetic_toolkit(tmp_path, sorted(z8ext_c_units.C_UNITS))
    _pin_toolkit(monkeypatch, z, out)
    assert nfp.ensure_toolkit() == out
    assert (out / "resources" / "precapture.bin").read_bytes() == b"UPSTREAM-BYTES"
    (out / "resources" / "precapture.bin").write_bytes(b"X" * 14)
    with pytest.raises(RuntimeError, match="precapture"):
        nfp.ensure_toolkit()


def test_toolkit_refuses_a_c_unit_without_a_compiled_entry(tmp_path, monkeypatch):
    names = sorted(z8ext_c_units.C_UNITS)
    z, out = _synthetic_toolkit(tmp_path, names[:-1])
    _pin_toolkit(monkeypatch, z, out)
    with pytest.raises(RuntimeError, match=names[-1]):
        nfp.ensure_toolkit()


def test_build_passes_an_absolute_output_directory_outside_refs_to_the_child(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(nfp, "check_repos", lambda: None)
    monkeypatch.setattr(nfp, "ensure_toolkit", lambda: tmp_path)
    monkeypatch.setattr(nfp, "verify_bundle", lambda bundle_dir=None: {})
    calls = []

    def fake_run(cmd, cwd=None, check=True):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="receipt", stderr="")

    monkeypatch.setattr(nfp.env, "run_tool", fake_run)
    out = nfp.build_nfp_bundle(Path("rel-out"))
    expected = (tmp_path / "rel-out").resolve()
    assert out == expected
    assert calls[0][-1] == str(expected)
    assert not out.is_relative_to(nfp.Z8EXT_REPO)
    assert "receipt" in (out / "receipt.txt").read_text()


def test_check_repos_rejects_wrong_commit_and_missing_or_moved_tag(tmp_path, monkeypatch):
    nfp_repo = tmp_path / "nfp"
    head = _git_repo(nfp_repo, "nfp")
    _git(["tag", "v0.5.2", head], nfp_repo)
    ext_repo = tmp_path / "ext"
    ext_head = _git_repo(ext_repo, "ext")
    monkeypatch.setattr(nfp, "NFP_REPO", nfp_repo)
    monkeypatch.setattr(nfp, "Z8EXT_REPO", ext_repo)
    monkeypatch.setattr(nfp, "Z8EXT_COMMIT", ext_head)
    monkeypatch.setattr(nfp, "NFP_COMMIT", head)
    monkeypatch.setattr(nfp, "REVERTED_COMMIT", head)
    with pytest.raises(RuntimeError, match="v0.4.0"):
        nfp.check_repos()
    _git(["tag", "v0.4.0", head], nfp_repo)
    nfp.check_repos()
    _git(["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "moved"], nfp_repo)
    new = _git(["rev-parse", "HEAD"], nfp_repo)
    _git(["tag", "-f", "v0.5.2", new], nfp_repo)
    _git(["tag", "-f", "v0.4.0", new], nfp_repo)
    monkeypatch.setattr(nfp, "NFP_COMMIT", new)
    with pytest.raises(RuntimeError, match="v0.4.0"):
        nfp.check_repos()
    monkeypatch.setattr(nfp, "Z8EXT_COMMIT", "0" * 40)
    with pytest.raises(RuntimeError, match="refs/z8-extended"):
        nfp.check_repos()


@pytest.mark.slow
def test_bundle_builds_twice_identically_and_matches_pins(tmp_path):
    a = nfp.build_nfp_bundle(tmp_path / "a")
    b = nfp.build_nfp_bundle(tmp_path / "b")
    for name in ("manifest.json", "v050_bundle.bin"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
    info = nfp.verify_bundle(a)
    assert info["zlib_sha256"] == nfp.BUNDLE_ZLIB_SHA256
    assert info["manifest_sha256"] == nfp.BUNDLE_MANIFEST_SHA256
    assert info["reloc_on_stock_main_sha256"] == nfp.RELOC_ON_STOCK_MAIN_SHA256
    assert info["apply_windows"] == 1576
    assert info["revert_windows"] == 451
    receipt = (a / "receipt.txt").read_text()
    assert "Relocated upstream contract.py PASS" in receipt
    assert "1592/1592" in receipt
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest -q tests/test_z8ext_nfp.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'z8aio.z8ext_nfp'`.

- [ ] **Step 3: Implement `src/z8aio/z8ext_nfp.py`**

`build_nfp_bundle` resolves `out_dir` to an absolute path before it creates it, because the child runs with `refs/z8-extended` as its working directory and a relative path would put the bundle under `refs/`. Then it does in order: `check_repos()`, `ensure_toolkit()`. If `out_dir` exists, it calls `verify_bundle(out_dir)`: on success it returns `out_dir`, on failure it raises `RuntimeError` and leaves the directory untouched. Otherwise it creates `out_dir` and runs the child process with `env.run_tool([sys.executable, "-B", "-m", "z8aio.z8ext_nfp", "--build", "--output", str(out_dir)], cwd=Z8EXT_REPO)`. It writes the child's stdout and stderr to `out_dir/receipt.txt` and calls `verify_bundle(out_dir)`.

The child (`main`) puts `LLVM21_BIN` at the front of `PATH` before it loads the relocator, because the NFP assembly units must compile with LLVM 21.1.8 and the manifest records the compiler string. Then it calls `ensure_toolkit()`, `z8ext_c_units.install(TOOLKIT_DIR)`, loads `Z8EXT_REPO / "compat/nfp/relocate_nfp.py"` with `importlib.util.spec_from_file_location("z8ext_relocate_nfp", …)`, and calls `mod.build_relocated_bundle(NFP_REPO, fixtures.ensure_stock_main(), out_dir)`. The relocation prints its receipts to stdout, so the child must not swallow them.

If the slow test fails only on the three pinned constants, this toolchain produced different bytes. Stop and report DONE_WITH_CONCERNS with the values from the failure message. Do not replace the constants and do not edit `BASELINE.md`. The base of Task 4 contains the bundle bytes, so the controller decides for both together. Any other failure is a real failure.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest -q tests/test_z8ext_nfp.py -m "not slow"` then `uv run pytest -q -m slow tests/test_z8ext_nfp.py`
Expected: 11 passed, then 1 passed (about 20 seconds).

- [ ] **Step 5: Build the default bundle and commit**

Run: `uv run python -c "from z8aio import z8ext_nfp as n; print(n.build_nfp_bundle())"`
Expected: the path `…/build/inputs/nfp-bundles/z8ext-98047ab-nfp-v0.5.2` and no error. Task 4 step 5 records the bundle hashes in `BASELINE.md`.

```bash
git add src/z8aio/z8ext_nfp.py tests/test_z8ext_nfp.py
git commit -m "feat(z8ext): build and pin the relocated NFP v0.5.2 bundle"
```
### Task 4: Base build

**Files:**
- Create: `src/z8aio/z8ext_base.py`
- Test: `tests/test_z8ext_base.py`
- Modify: `BASELINE.md` (new section for the z8-extended base)

**Interfaces:**
- Consumes: `z8ext_nfp.BUNDLE_DIR`, `z8ext_nfp.Z8EXT_REPO`, `z8ext_nfp.LLVM21_BIN`, `z8ext_nfp.REPO_ROOT`, `z8ext_nfp.check_repos`, `z8ext_nfp.verify_bundle`, `env.run_tool`, `fixtures.STOCK_PACKAGE`, `nraw._HANDLER_SHAPE`.
- Produces:
  - `Z8EXT_COMMIT: str`, `DEFAULT_OUT: Path` (`build/base-z8ext-c471`), all paths absolute and built from `z8ext_nfp.REPO_ROOT`
  - `BASE_IDENTITY: str` (`"04.71.p2"`), `BASE_PACKAGE_NAME: str` (`"Z_8_0471.bin"`)
  - `FONT: Path`, `FONT_SHA256: str` (`a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`), `LIVE_CLANG: Path`, `MOVIE_CLANG: Path`, `LLVM_BIN: Path` (equal to `z8ext_nfp.LLVM21_BIN`)
  - `BASE_MAIN_SHA256: str`, `BASE_PACKAGE_SHA256: str`, `BASE_BUILD_ID: int`, `BASE_STAGE_SHA256: dict[str, str]`, seeded with `6e842be40127a05a5b51b7dce873226a3a0c2e4343d97c82dc5583e07e467067`, `78764f24af9a6360d3defecc9bec1c37510dcf7080d5589f9e4a5d83d40575c7`, `0x99AD0473`, and for the keys `stage0/stage0.main`, `stage1/stage1.main`, `stage2/stage2.main` the values `6559c5ecaeeeb8463798120224b915248acc78afd9c411df667b11453b6b5f42`, `e9fcfc3f9fc670699487419db73ca460a1c4034aaf19e2b9c8aa7e2e79618667`, `0337014f7e93991c4e0f6e13fe6231af03e308cbc2f8b28031a08a7fd7a143a0`
  - `RUNTIME_VA = 0x4019F020`, `WANTED_VA = 0x4019FB0C`, `CHAIN_HEAD_VA = 0x4032E130`, `CHAIN_HANDLER_VA = 0x401EE070`, `CHAIN_MISS_EXIT_VA = 0x401FDD84`, `CHAIN_CONT_VA = 0x4032E134`, `NRAW_SITE_VA = 0x40F3E78C`, `NRAW_HANDLER_VA = 0x40951510`, `COPY_END_SITE_VA = 0x41184D8C`, `COPY_END_EXPECTED = 0x40C00000`
  - `QDATA_CRC_WORDS: dict[int, int] = {0x401923BC: 0x52929B88, 0x401923C4: 0x72A04D48, 0x401923D8: 0x52823BC8, 0x401923DC: 0x72A0D528}`. The two pairs build `0x026A94DC` and `0x06A911DE`, the complements of the stock QData CRC32 values `0xFD956B23` (vehicle) and `0xF956EE21` (animal) that `/tmp/opencode/recon-qdata-check.py` confirms. This is the fifth shape assertion of the spec, section 4.3 ("4 条指令等于原厂常量的编码"): the four instructions are the constants of the stock QData check, in the form the stock comparison uses.
  - `@dataclass class Z8ExtBaseResult` with `out_dir: Path`, `main: Path`, `package: Path`, `manifest: Path`, `payload_elf: Path`, `main_sha256: str`, `package_sha256: str`, `build_id: int`
  - `branch_target(word: bytes, va: int) -> int`: decodes the 4-byte instruction word at `va` when it is a `b` or `bl`, raises `ValueError` otherwise
  - `assert_base_shape(main) -> None`: the six shape assertions below. Each `AssertionError` names the VA.
  - `payload_symbols(elf: Path) -> dict[str, int]`: parses `llvm-nm -an` and keeps the lines with a 16-digit address and the type `t` or `T`. File symbols (type `a`) and undefined symbols (`U`) are dropped.
  - `assert_live_symbols(symbols: dict[str, int]) -> None`
  - `build_command(out_dir: Path) -> list[str]`
  - `build_z8ext_base(out_dir: Path) -> Z8ExtBaseResult`: `out_dir` must not exist. Writes `build.log`. Verifies hashes, shape and symbols.
  - `reproduce_z8ext_base(out_dir: Path = DEFAULT_OUT) -> Z8ExtBaseResult`: when `out_dir` does not exist, it calls `build_z8ext_base`. When `out_dir` exists, it hashes the five files (`main.main`, `Z_8_0471.bin` and the three stage files): all five equal the constants is a cache hit, and the result comes from the files and `manifest.json`. A missing file or one different hash raises `RuntimeError` with `hash` in the message, and the directory stays untouched.
  - `verify_reproducible(tmp_root: Path) -> dict`: builds twice, into `tmp_root/a` and `tmp_root/b`, with `build_command` and `env.run_tool` and without the comparison with the constants. It hashes the five files of each build, raises `RuntimeError` when a pair differs, and returns the hashes of the first build.

- [ ] **Step 1: Write the failing tests**

```python
import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN

from z8aio import env, z8ext_base as zb

VA = 0x40160000


def _b(pc: int, target: int) -> bytes:
    return (0x14000000 | (((target - pc) // 4) & 0x3FFFFFF)).to_bytes(4, "little")


def _bl(pc: int, target: int) -> bytes:
    return (0x94000000 | (((target - pc) // 4) & 0x3FFFFFF)).to_bytes(4, "little")


def _put(img: bytearray, va: int, data: bytes) -> None:
    img[va - VA : va - VA + len(data)] = data


def _handler_bytes() -> bytes:
    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    code, _ = ks.asm(
        "mov w8, w0; cmp w8, #2; b.eq one; cmp w8, #3; b.ne store; "
        "mov w8, #0; b store; one: mov w8, #1; store: str w8, [x19, #0x378]",
        zb.NRAW_HANDLER_VA,
    )
    assert code is not None and len(code) == 36
    return bytes(code) + _b(zb.NRAW_HANDLER_VA + 0x24, 0x40F3E790)


def _shape_ok_image() -> bytearray:
    img = bytearray(zb.COPY_END_SITE_VA - VA + 8)
    _put(img, zb.CHAIN_HEAD_VA, _b(zb.CHAIN_HEAD_VA, zb.CHAIN_HANDLER_VA))
    _put(img, zb.CHAIN_MISS_EXIT_VA, _b(zb.CHAIN_MISS_EXIT_VA, zb.CHAIN_CONT_VA))
    _put(img, zb.NRAW_SITE_VA, _b(zb.NRAW_SITE_VA, zb.NRAW_HANDLER_VA))
    _put(img, zb.NRAW_HANDLER_VA, _handler_bytes())
    for va, word in zb.QDATA_CRC_WORDS.items():
        _put(img, va, word.to_bytes(4, "little"))
    _put(img, zb.COPY_END_SITE_VA, bytes.fromhex("080080d20818a8f2"))
    return img


def test_branch_target_decodes_b_and_bl_and_rejects_other():
    assert zb.branch_target(_b(0x1000, 0x1008), 0x1000) == 0x1008
    assert zb.branch_target(_bl(0x1000, 0x0FFC), 0x1000) == 0x0FFC
    with pytest.raises(ValueError):
        zb.branch_target((0xD503201F).to_bytes(4, "little"), 0x1000)


def test_build_command_is_the_fixed_command_line_of_the_spec(tmp_path):
    out = tmp_path / "base-out"
    assert zb.build_command(out) == [
        sys.executable,
        "-B",
        str(zb.z8ext_nfp.Z8EXT_REPO / "build.py"),
        "--stock",
        str(zb.fixtures.STOCK_PACKAGE),
        "--output-dir",
        str(out),
        "--profile",
        "full",
        "--with-nfp-bundle",
        str(zb.z8ext_nfp.BUNDLE_DIR),
        "--version",
        "04.71",
        "--tag",
        "p2",
        "--live-clang",
        str(zb.LIVE_CLANG),
        "--movie-clang",
        str(zb.MOVIE_CLANG),
        "--llvm-bin",
        str(zb.LLVM_BIN),
        "--font",
        str(zb.FONT),
    ]


def test_assert_base_shape_accepts_the_layout_and_names_the_violation():
    img = _shape_ok_image()
    zb.assert_base_shape(img)
    bad = bytearray(img)
    _put(bad, zb.CHAIN_HEAD_VA, _b(zb.CHAIN_HEAD_VA, zb.CHAIN_HANDLER_VA + 4))
    with pytest.raises(AssertionError, match=hex(zb.CHAIN_HEAD_VA)):
        zb.assert_base_shape(bad)
    bad = bytearray(img)
    _put(bad, zb.NRAW_HANDLER_VA + 4, (0xD503201F).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(zb.NRAW_HANDLER_VA)):
        zb.assert_base_shape(bad)
    bad = bytearray(img)
    _put(bad, 0x401923D8, (0x52800008).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(0x401923D8)):
        zb.assert_base_shape(bad)
    bad = bytearray(img)
    _put(bad, zb.COPY_END_SITE_VA + 4, (0xD503201F).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(zb.COPY_END_SITE_VA)):
        zb.assert_base_shape(bad)


def test_payload_symbols_parses_nm_output_and_drops_file_symbols():
    elf = Path("/nonexistent.elf")
    sample = (
        "000000004019f020 t runtime\n"
        "000000004019fb0c t wanted\n"
        "0000000000000000 a runtime.c\n"
        "                 U malloc\n"
        "000000004019fb70 t allowed\n"
    )
    saved = env.run_tool
    env.run_tool = lambda cmd, cwd=None, check=True: subprocess.CompletedProcess(cmd, 0, stdout=sample, stderr="")
    try:
        syms = zb.payload_symbols(elf)
    finally:
        env.run_tool = saved
    assert syms == {"runtime": 0x4019F020, "wanted": 0x4019FB0C, "allowed": 0x4019FB70}


def test_live_symbol_check_names_missing_symbols():
    zb.assert_live_symbols({"runtime": zb.RUNTIME_VA, "wanted": zb.WANTED_VA})
    with pytest.raises(RuntimeError, match="wanted"):
        zb.assert_live_symbols({"runtime": zb.RUNTIME_VA})
    with pytest.raises(RuntimeError, match="runtime"):
        zb.assert_live_symbols({"wanted": zb.WANTED_VA + 4})


def test_build_refuses_existing_dir_and_wrong_font_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(zb.z8ext_nfp, "check_repos", lambda: None)
    existing = tmp_path / "exists"
    existing.mkdir()
    with pytest.raises(RuntimeError, match="exists"):
        zb.build_z8ext_base(existing)
    font = tmp_path / "font.ttf"
    font.write_bytes(b"not the font")
    monkeypatch.setattr(zb, "FONT", font)
    with pytest.raises(RuntimeError, match="a3041811"):
        zb.build_z8ext_base(tmp_path / "out")


def test_preflight_rejects_wrong_z8ext_commit_before_the_font(tmp_path, monkeypatch):
    def refuse():
        raise RuntimeError("refs/z8-extended: expected 98047ab…, found 0…")

    monkeypatch.setattr(zb.z8ext_nfp, "check_repos", refuse)
    monkeypatch.setattr(zb, "FONT", tmp_path / "missing.ttf")
    with pytest.raises(RuntimeError, match="refs/z8-extended"):
        zb.build_z8ext_base(tmp_path / "out")


def _cache_dir(tmp_path: Path) -> Path:
    out = tmp_path / "cache"
    (out / "stage0").mkdir(parents=True)
    (out / "stage1").mkdir()
    (out / "stage2").mkdir()
    files = {
        "main.main": b"m",
        "Z_8_0471.bin": b"p",
        "stage0/stage0.main": b"s0",
        "stage1/stage1.main": b"s1",
        "stage2/stage2.main": b"s2",
    }
    for name, data in files.items():
        (out / name).write_bytes(data)
    return out


def _pin_cache(monkeypatch, skip: str) -> None:
    hashes = {
        "main.main": hashlib.sha256(b"m").hexdigest(),
        "Z_8_0471.bin": hashlib.sha256(b"p").hexdigest(),
        "stage0/stage0.main": hashlib.sha256(b"s0").hexdigest(),
        "stage1/stage1.main": hashlib.sha256(b"s1").hexdigest(),
        "stage2/stage2.main": hashlib.sha256(b"s2").hexdigest(),
    }
    monkeypatch.setattr(zb, "BASE_MAIN_SHA256", "0" * 64 if skip == "main.main" else hashes["main.main"])
    monkeypatch.setattr(zb, "BASE_PACKAGE_SHA256", "0" * 64 if skip == "Z_8_0471.bin" else hashes["Z_8_0471.bin"])
    monkeypatch.setattr(
        zb,
        "BASE_STAGE_SHA256",
        {k: ("0" * 64 if k == skip else v) for k, v in hashes.items() if k.startswith("stage")},
    )


def test_reproduce_uses_cache_only_when_all_five_hashes_match(tmp_path, monkeypatch):
    out = _cache_dir(tmp_path)
    monkeypatch.setattr(zb, "build_z8ext_base", lambda out_dir: pytest.fail("a mismatch must not rebuild"))
    for skip in ("main.main", "Z_8_0471.bin", "stage2/stage2.main"):
        _pin_cache(monkeypatch, skip)
        with pytest.raises(RuntimeError, match="hash"):
            zb.reproduce_z8ext_base(out)
    assert (out / "main.main").read_bytes() == b"m"
    (out / "manifest.json").write_text('{"build_id": "0x99ad0473"}')
    _pin_cache(monkeypatch, "none")
    result = zb.reproduce_z8ext_base(out)
    assert result.main == out / "main.main"
    assert result.main_sha256 == zb.BASE_MAIN_SHA256
    assert result.build_id == zb.BASE_BUILD_ID


@pytest.mark.slow
def test_base_reproduces_twice_and_matches_pins(tmp_path):
    hashes = zb.verify_reproducible(tmp_path)
    assert hashes["main.main"] == zb.BASE_MAIN_SHA256
    assert hashes["Z_8_0471.bin"] == zb.BASE_PACKAGE_SHA256
    for name, digest in zb.BASE_STAGE_SHA256.items():
        assert hashes[name] == digest
    result = zb.reproduce_z8ext_base(tmp_path / "a")
    assert result.main_sha256 == zb.BASE_MAIN_SHA256
    assert result.build_id == zb.BASE_BUILD_ID
    zb.assert_base_shape((tmp_path / "a" / "main.main").read_bytes())
    zb.assert_live_symbols(zb.payload_symbols(tmp_path / "a" / "stage1" / "payload.elf"))
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest -q tests/test_z8ext_base.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'z8aio.z8ext_base'`.

- [ ] **Step 3: Implement `src/z8aio/z8ext_base.py`**

`build_command` returns the fixed command line of the spec, section 4.3, with `sys.executable` first and the paths resolved from the module constants. `build_z8ext_base` checks in this order: `out_dir` does not exist, `z8ext_nfp.check_repos()`, font file present with `FONT_SHA256` (the error names the path, the expected hash and the hash found), `LIVE_CLANG`, `MOVIE_CLANG`, `LLVM_BIN / "ld.lld"`, `z8ext_nfp.BUNDLE_DIR` passes `z8ext_nfp.verify_bundle`. Then it creates `out_dir`, runs `env.run_tool(build_command(out_dir), cwd=Z8EXT_REPO, check=False)`, writes `build.log`, and on a non-zero exit raises with the log path. On success it reads `manifest.json`, takes `build_id` as `int(value, 16)`, hashes the five files, compares them with the constants, runs `assert_base_shape` on `main.main`, `payload_symbols` on `stage1/payload.elf` and `assert_live_symbols`.

`assert_base_shape` has six assertions. (1) `0x4032E130` is a `b` to `0x401EE070`. (2) `0x401FDD84` is a `b` to `0x4032E134`. (3) `0x40F3E78C` is a `b` to `0x40951510`. (4) The ten instructions at `0x40951510`: it disassembles `main[0x40951510 - VA : + 0x28]` with capstone and compares mnemonic and operands with `nraw._HANDLER_SHAPE` entry by entry. Entries with `None` compare the mnemonic only. The message names the handler start VA and the offset of the first instruction that differs. (5) The four words of `QDATA_CRC_WORDS`. (6) The copy-end pair at `0x41184D8C`: `0xD2800008` (`movz x8, #0x0`) and `0xF2A81808` (`movk x8, #0x40c0, lsl #16`) at `0x41184D90`, together `COPY_END_EXPECTED`.

If the slow test fails only on the pinned hashes, this machine produced different bytes. That contradicts the two identical spike builds of 2026-12-20, so stop and report. Do not replace the constants.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest -q tests/test_z8ext_base.py -m "not slow"` then `uv run pytest -q -m slow tests/test_z8ext_base.py`
Expected: 8 passed, then 1 passed (about 2 minutes).

- [ ] **Step 5: Build the default base and record it**

Run: `uv run python -c "from z8aio import z8ext_base as b; r = b.reproduce_z8ext_base(); print(r.main, hex(r.build_id))"`
Expected: `…/build/base-z8ext-c471/main.main` and `0x99ad0473`.

Add a section `## z8-extended C 4.71 底座（build/base-z8ext-c471，2026-12-21）` to `BASELINE.md` (the date is the day of the double build), after the `r32 底座` section, with a table of these rows. Write full hashes. 底座 MAIN (81,807,709 B, `6e842be40127a05a5b51b7dce873226a3a0c2e4343d97c82dc5583e07e467067`), 底座升级包 `Z_8_0471.bin` (99,051,117 B, `78764f24af9a6360d3defecc9bec1c37510dcf7080d5589f9e4a5d83d40575c7`), Build ID `0x99ad0473`, 三个阶段文件 (the three stage hashes from the constants), NFP bundle (`v050_bundle.bin` 455,771 B `792436d1b83aade12d89abcc772a91dc45c50f67625b649923885392c4ea5d26`, `manifest.json` `0048cd7cb0233654911747c6ff6271094b102f32fcc5788ca39a62c720159a3e`, `reloc_on_stock_main_sha256` `5db537822f43dafabb5802619548934ee390cdf61877f6295833c429bba0fca5`), 字体 (`NotoSansSC[wght].ttf` 17,772,300 B `a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da`, OFL 1.1), 工具链 (Ubuntu clang 21.1.8 (6ubuntu1), Ubuntu clang 18.1.8 (20ubuntu8)), and one sentence: 上游没有发布参照哈希，这些值是本机两次构建一致的记录。

- [ ] **Step 6: Commit**

```bash
git add src/z8aio/z8ext_base.py tests/test_z8ext_base.py BASELINE.md
git commit -m "feat(z8ext): build and pin the z8-extended C 4.71 base with NFP v0.5.2"
```
### Task 5: Base facts, inventory and reconciliation draft

**Files:**
- Create: `src/z8aio/z8ext_facts.py`
- Create: `scripts/z8ext_inventory.py`
- Test: `tests/test_z8ext_facts.py`
- Create (generated, committed): `docs/analysis/base-z8ext-c471-inventory.md`, `docs/analysis/base-z8ext-c471-inventory.json`
- Create (written, committed): `docs/analysis/reconciliation-z8ext-c471-draft.md`

**Interfaces:**
- Consumes: `z8ext_base.DEFAULT_OUT`, `z8ext_nfp.BUNDLE_DIR`, `z8ext_nfp.Z8EXT_REPO`, `harvest.spaf.harvest_spaf`, `fixtures.ensure_stock_main`.
- Produces:
  - `VA_BASE = 0x40160000`
  - `SITES: dict[str, tuple[int, int, str]]`: name to (VA, width, expected status). Expected status is `"STOCK"` or `"CHANGED"`.
  - `REGIONS: dict[str, tuple[int, int]]`: name to (VA, length). Every region must be identical to stock.
  - `site_status(stock, base, va, width=4) -> tuple[str, str, str]`: (`"STOCK"` or `"CHANGED"`, base hex, stock hex)
  - `region_identical(stock, base, va, length) -> bool`
  - `assert_pinned_facts(stock, base) -> dict` with keys `sites` and `regions`. Raises `AssertionError` naming the first site or region that differs from its expectation.
  - `zero_runs(main, lo_va, hi_va, min_bytes) -> list[tuple[int, int]]`: start and end VA of each run of zero bytes in the window. Start and end are clipped to `lo_va` and `hi_va`. Only runs whose clipped length is at least `min_bytes` are returned.
  - `nfp_windows(bundle_dir) -> list[dict]`: keys `va` (int), `size`, `purpose`, `group` (`"apply"` or `"revert"`), from `apply_v050` and `revert_v040` of the bundle manifest
  - `dropped_hook_status(stock, base, va, banks=None, width=4) -> dict`: keys `va`, `status`, `stock_hex`, `base_hex`, `owner`. `owner` is `None` when the status is `STOCK`. Otherwise it is `"z8ext"` plus `/<owner>/<name>` of the bank from `banks` that contains `va`, or `"z8ext"` alone when no bank contains it. `banks` has the shape of `base_manifest["plan"]["banks"]` (`owner`, `name`, `lo`, `hi` as hex strings).
  - `spaf_dropped_hooks_status(stock, base, banks=None) -> list[dict]`: the spaf hooks that `compose()` drops (every hook of `core-lite-hooks.json` except the one at `0x4032E130`), through `dropped_hook_status`.
  - `text_handler_ranges(main) -> list[tuple[int, int]]`: the two ID ranges that `live_ui_menu_text` serves, decoded from four fixed words
  - `ext_menu_id_literals(base) -> dict`: keys `single` and `ranges`. `single` is the sorted list of unique ids that a `movz wN, #imm` loads in the bank `0x401B0000..0x401E1000`, with imm in `0x1F00..0x1FFF`. `ranges` is the list of `(va, base, length)` of each `movn w8, #imm` in that bank whose base `imm + 1` is in `0x1F00..0x1FFF`, when the next two words are `add w8, wN, w8` and `cmp w8, #len`.
  - `nfp_string_range(z8ext_repo: Path = z8ext_nfp.Z8EXT_REPO) -> tuple[int, int]`: reads `z8ext_repo / "compat/nfp/apply_nfp.py"` and no other location, finds the line that defines `STRING_ENTRIES`, and returns the last `a..b` pair of numbers in the comment of that line. Raises `ValueError` with `STRING_ENTRIES` in the message when the line or the pair is missing.
  - `receipt_hooks(base_dir, stock) -> list[dict]`: the hooks in the receipts of the base build. `stage0/cardslot/manifest.json` has 7 entries under `hooks` (the site is `entry`), `stage2/stage2-portrait.json` has 8 entries under `hooks` (the site is `address`). Keys `stage`, `name`, `va`, `status` (`"STOCK"` or `"CHANGED"` against stock).
  - `changed_bytes(stock, base) -> int`
  - `bank_diff(stock, base, banks) -> list[dict]`: one row per bank with `owner`, `name`, `lo`, `hi`, `bytes`, `zero` (every byte of the bank is zero in the base) and `changed` (the number of bytes that differ from stock)
  - `inventory(stock, base, bundle_dir, base_manifest: dict, base_dir: Path) -> dict`
  - `render_markdown(report: dict) -> str`
  - `main(argv: list[str] | None = None) -> int` in the script: `--output-dir`, default `docs/analysis`

`SITES` has these entries. Card-wav: `cardwav-api 0x40E3133C`, `cardwav-pcm 0x40D23C4C`, `cardwav-flags 0x40F9C5CC`, `cardwav-terminal 0x40F9CDA0`, `cardwav-fast-timer 0x40F9CC64`, `cardwav-composite 0x40F9CFA4`, `cardwav-cxx-stop 0x40F9D00C`, `cardwav-notice-sync 0x40E35420`, `cardwav-notice-async 0x40E35590`, `cwburst-release 0x40F9D06C`, `bss-size-field 0x401680E8` (width 8, the card-wav builder reads and writes 8 bytes there), `cardwav-menu-ptr-1 0x43D9EE68` (width 8), `cardwav-menu-ptr-2 0x43D9EE88` (width 8), `cardwav-menu-ptr-3 0x43D9EF28` (width 8), `cardwav-outer-text-bl 0x405A5618`, all `STOCK`. spaf and extbank: `spaf-eq-store 0x40F3D814`, `spaf-blob-exit 0x40F4101C`, `spaf-defaults-hook-1 0x40F411E8`, `spaf-defaults-hook-2 0x40F413B0`, `spaf-defaults-hook-3 0x40F41468`, `extbank-ds-1 0x4400B838`, `extbank-ds-2 0x44013788`, `extbank-table 0x4400A5C0`, `extbank-acquire 0x41014524`, `spaf-defaults-switch-1 0x4327A528`, `spaf-defaults-switch-2 0x4327A92C`, `chain-continuation 0x4032E134`, `about-dispatch 0x403AF654`, all `STOCK`. Changed by the base: `chain-head 0x4032E130`, `nraw-site 0x40F3E78C`, `about-lookup 0x403DB694`, `z8ext-dispatch 0x40D60EC8`, `liveguard-dispatch 0x40E30E3C`, `imenu-tile 0x404CC4C8`, `imenu-banner 0x404D3128`, `live-writer 0x40EA3638`, `loader-copy-end 0x41184D8C` (width 8), all `CHANGED`.

`REGIONS` has these entries: `qdata-vehicle (0x41D10E30, 1042864)`, `qdata-animal (0x41E0F7E0, 1083248)`, `pcnnp-700 (0x42030000, 0x140000)`, `pcnnp-740 (0x421F0000, 0x120000)`, `pcnnp-744 (0x42310000, 0x180000)`, `pcnnp-750 (0x42490000, 0x120000)`, `pcnnp-754 (0x425B0000, 0x180000)`, `pcnnp-descriptor-table (0x44C7E258, 216)`, `label-class-table (0x4320A3CC, 0xC40)`, `menus-window (0x403AF53C, 0x2000)`, `main-tail-without-identity (0x44F58BA5, 48559)`. The tail is the last 48,568 bytes of the base, and the identity is its last 9 bytes (`04.71.p2\0`), so the region ends at `0x44F64954`.

- [ ] **Step 1: Write the failing tests**

```python
import json
from pathlib import Path

import pytest

from z8aio import fixtures, z8ext_base, z8ext_facts as zf, z8ext_nfp

VA = zf.VA_BASE


def test_site_status_and_region_identical():
    stock = bytearray(64)
    base = bytearray(64)
    base[8:12] = b"\x01\x02\x03\x04"
    assert zf.site_status(stock, base, VA + 8) == ("CHANGED", "01020304", "00000000")
    assert zf.site_status(stock, base, VA + 16) == ("STOCK", "00000000", "00000000")
    assert zf.region_identical(stock, base, VA, 8)
    assert not zf.region_identical(stock, base, VA, 12)


def test_zero_runs_returns_clipped_runs_of_the_requested_length():
    img = bytearray(0x3000)
    img[0x1000:0x1080] = b"\x01" * 0x80
    assert zf.zero_runs(img, VA + 0x800, VA + 0x2800, 0x400) == [
        (VA + 0x800, VA + 0x1000),
        (VA + 0x1080, VA + 0x2800),
    ]
    assert zf.zero_runs(img, VA + 0x800, VA + 0x2800, 0x1000) == [(VA + 0x1080, VA + 0x2800)]
    assert zf.zero_runs(img, VA + 0xC00, VA + 0x2000, 0x400) == [
        (VA + 0xC00, VA + 0x1000),
        (VA + 0x1080, VA + 0x2000),
    ]


def test_nfp_windows_reads_both_groups(tmp_path):
    (tmp_path / "manifest.json").write_text(
        json.dumps(
            {
                "apply_v050": [{"va": "0x402ce18c", "size": 4, "purpose": "a"}],
                "revert_v040": [{"va": "0x402ce190", "size": 8, "purpose": "r"}],
            }
        )
    )
    assert zf.nfp_windows(tmp_path) == [
        {"va": 0x402CE18C, "size": 4, "purpose": "a", "group": "apply"},
        {"va": 0x402CE190, "size": 8, "purpose": "r", "group": "revert"},
    ]


def test_text_handler_ranges_decode_the_prologue():
    img = bytearray(0x9F000)

    def put(va, word):
        img[va - VA : va - VA + 4] = word.to_bytes(4, "little")

    put(0x401EE08C, 0x12800008 | (0x1F3F << 5))  # movn w8, #-0x1f40: the base is imm16 + 1
    put(0x401EE098, 0x7100011F | (0xA << 10))  # cmp w8, #0xa
    put(0x401EE0B0, 0x12800008 | (0x1F4F << 5))  # movn w8, #-0x1f50
    put(0x401EE0B8, 0x7100011F | (0x1F << 10))  # cmp w8, #0x1f
    assert zf.text_handler_ranges(img) == [(0x1F40, 0x1F4A), (0x1F50, 0x1F6F)]
    put(0x401EE098, 0x7100011F | (0xFFF << 10) | (1 << 22))  # cmp w8, #0xfff, lsl #12
    with pytest.raises(ValueError, match="0x401ee098"):
        zf.text_handler_ranges(img)


def test_ext_menu_id_literals_collects_single_ids_and_ranges():
    img = bytearray(0x81000)
    off = 0x401B0000 - VA
    img[off : off + 4] = (0x52800008 | (0x1F55 << 5)).to_bytes(4, "little")  # mov w8, #0x1f55
    img[off + 4 : off + 8] = (0x12800008 | (0x1F5F << 5)).to_bytes(4, "little")  # movn w8, #-0x1f60
    img[off + 8 : off + 12] = (0x0B080028).to_bytes(4, "little")  # add w8, w1, w8
    img[off + 12 : off + 16] = (0x7100011F | (0xB << 10)).to_bytes(4, "little")  # cmp w8, #0xb
    img[off + 16 : off + 20] = (0x52800009 | (0x0A << 5)).to_bytes(4, "little")  # mov w9, #0xa
    assert zf.ext_menu_id_literals(img) == {"single": [0x1F55], "ranges": [(0x401B0004, 0x1F60, 0xB)]}
    img[off + 8 : off + 12] = (0xD503201F).to_bytes(4, "little")  # nop in place of add
    with pytest.raises(ValueError, match="0x401b0004"):
        zf.ext_menu_id_literals(img)


def test_bank_diff_and_changed_bytes():
    stock = bytearray(0x2000)
    base = bytearray(0x2000)
    base[0x100:0x102] = b"\x01\x02"
    banks = [
        {"owner": "a", "name": "one", "lo": hex(VA), "hi": hex(VA + 0x1000), "bytes": 0x1000},
        {"owner": "b", "name": "two", "lo": hex(VA + 0x1000), "hi": hex(VA + 0x2000), "bytes": 0x1000},
    ]
    rows = zf.bank_diff(stock, base, banks)
    assert [(r["name"], r["zero"], r["changed"]) for r in rows] == [("one", False, 2), ("two", True, 0)]
    assert zf.changed_bytes(stock, base) == 2


def test_nfp_string_range_reads_the_upstream_constant(tmp_path):
    f = tmp_path / "compat" / "nfp" / "apply_nfp.py"
    f.parent.mkdir(parents=True)
    f.write_text("X = 1\nSTRING_ENTRIES = 3264  # native 0..3135 + spacer 3136 + NFP v0.5.2 (no About) 3137..3262 + end sentinel\n")
    assert zf.nfp_string_range(tmp_path) == (3137, 3262)
    f.write_text("STRING_ENTRIES = 3264\n")
    with pytest.raises(ValueError, match="STRING_ENTRIES"):
        zf.nfp_string_range(tmp_path)


def test_dropped_hook_owner_comes_from_the_bank_list():
    stock = bytearray(64)
    base = bytearray(64)
    base[8:12] = b"\x01\x02\x03\x04"
    banks = [{"owner": "core", "name": "x", "lo": hex(VA + 4), "hi": hex(VA + 16), "bytes": 12}]
    assert zf.dropped_hook_status(stock, base, VA + 8, banks) == {
        "va": VA + 8,
        "status": "CHANGED",
        "stock_hex": "00000000",
        "base_hex": "01020304",
        "owner": "z8ext/core/x",
    }
    assert zf.dropped_hook_status(stock, base, VA + 32, banks)["owner"] is None
    base[40:44] = b"\x09"
    assert zf.dropped_hook_status(stock, base, VA + 40, banks)["owner"] == "z8ext"


@pytest.mark.slow
def test_pinned_facts_hold_on_the_real_base():
    stock = fixtures.ensure_stock_main().read_bytes()
    base = (z8ext_base.DEFAULT_OUT / "main.main").read_bytes()
    base_manifest = json.loads((z8ext_base.DEFAULT_OUT / "manifest.json").read_text())
    banks = base_manifest["plan"]["banks"]
    report = zf.assert_pinned_facts(stock, base)
    assert report["sites"] == {name: expected for name, (_, _, expected) in zf.SITES.items()}
    assert all(report["regions"].values())
    hooks = zf.spaf_dropped_hooks_status(stock, base, banks)
    assert len(hooks) == 32
    changed = {h["va"]: h["owner"] for h in hooks if h["status"] == "CHANGED"}
    assert sorted(changed) == [0x403DB694, 0x40618B84, 0x40618BE0, 0x40D60EC8]
    assert all(owner.startswith("z8ext") for owner in changed.values())
    windows = zf.nfp_windows(z8ext_nfp.BUNDLE_DIR)
    assert sum(w["group"] == "apply" for w in windows) == 1576
    assert sum(w["group"] == "revert" for w in windows) == 451
    assert zf.text_handler_ranges(base) == [(0x1F40, 0x1F4A), (0x1F50, 0x1F6F)]
    literals = zf.ext_menu_id_literals(base)
    assert literals["single"] == [0x1F50, 0x1F51, 0x1F53, 0x1F54, 0x1F60, 0x1F6C, 0x1F6D]
    assert literals["ranges"] == [(0x401B77FC, 0x1F5D, 2), (0x401B7818, 0x1F54, 6), (0x401B788C, 0x1F52, 0xE), (0x401B78E8, 0x1F60, 0xB)]
    assert zf.nfp_string_range() == (3137, 3262)
    assert zf.changed_bytes(stock, base) == 2_822_758
    rows = zf.bank_diff(stock, base, banks)
    assert len(rows) == 63
    assert sum(r["changed"] for r in rows) <= 2_822_758
    receipts = zf.receipt_hooks(z8ext_base.DEFAULT_OUT, stock)
    assert len(receipts) == 15
    assert all(VA <= h["va"] < VA + len(base) for h in receipts)
    runs = zf.zero_runs(base, 0x408BF8F0, 0x40C00000, 4096)
    assert (0x40A05246, 0x40A10000) in runs
    assert (0x40ADBBB8, 0x40AE6004) in runs
    assert all((end - start) >= 4096 for start, end in runs)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest -q tests/test_z8ext_facts.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'z8aio.z8ext_facts'`.

- [ ] **Step 3: Implement `src/z8aio/z8ext_facts.py` and `scripts/z8ext_inventory.py`**

The decoder rules, with imm16 at bits 20:5 and imm12 at bits 21:10:

- `movn w8, #imm` matches `(word & 0xFFE0001F) == 0x12800008`. The value is `-(imm + 1)`, so a range base is `imm + 1`.
- `movz wN, #imm` matches `(word & 0xFFE00000) == 0x52800000`.
- `add w8, wN, w8` matches `(word & 0xFFFFFC1F) == 0x0B080008`: `Rm` is `w8`, the shift amount is zero, and only `Rn` (bits 9:5) is free. The form `add w8, w8, wN` does not match. The real word at `0x401B7800` is `0x0B0802C8` (`add w8, w22, w8`).
- `cmp w8, #imm12` matches `(word & 0xFFC003FF) == 0x7100011F`. The form with `lsl #12` does not match.

`text_handler_ranges` reads the four words at `0x401EE08C` (base 1), `0x401EE098` (end 1), `0x401EE0B0` (base 2) and `0x401EE0B8` (end 2). The two words between a `movn` and its `cmp` differ in the two sites, so the function reads the fixed addresses and does not require the `add` form. A range is `(base, base + imm12)` inclusive on both ends. A word of another form raises `ValueError` with `hex()` of the address.

`ext_menu_id_literals` walks the aligned words of `0x401B0000..0x401E1000`. A `movn w8` whose base is in `0x1F00..0x1FFF` must be followed by the `add` form and the `cmp` form, otherwise `ValueError` with `hex()` of the `movn` address. `receipt_hooks` takes the site of a cardslot hook from `entry` and of a portrait hook from `address`.

`inventory` returns a dict with these keys: `base` (`main_sha256` from `base_manifest`), `build_id`, `banks` (from `bank_diff`), `changed_bytes`, `sites` (from `assert_pinned_facts`), `regions`, `zero_runs` (page-aligned usable parts of the runs in `0x408BF8F0..0x40C00000` with at least 4096 usable bytes, each with the banks that contain its start), `nfp_windows` (counts per group and the list), `spaf_dropped_hooks`, `receipt_hooks`, `text_handler_ranges`, `ext_menu_id_literals`, `nfp_string_range`.

`render_markdown` writes one table per key, in this order: 底座, bank 与零区, 位点, 区域, NFP 窗口, spaf 被剔除的钩子, 底座回执里的钩子, 文本处理器区间, 扩展菜单 bank 里的 id 字面量, NFP 字符串 id 区间. Under bank 与零区 it states one sentence: 拷贝终点以下没有一段零区可以给 ModFusion 自有单元使用（设计 2.2、C5），没有 bank 归属的零区段同样不能用。 Under 底座回执里的钩子 it states one fact in a sentence: the main hook table of z8-extended (70 entries) and its 20 pb hooks are in the source of `core/pipeline/builder.py`, not in the receipts, and the survey report `agent-a` section 6 lists them. It uses no timestamp and no path, so two runs produce the same file.

The script loads stock, base and `build/base-z8ext-c471/manifest.json`, calls `inventory`, and writes `base-z8ext-c471-inventory.md` and `base-z8ext-c471-inventory.json` (`json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)`).

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest -q tests/test_z8ext_facts.py`
Expected: 9 passed.

- [ ] **Step 5: Write the draft of the reconciliation table**

Create `docs/analysis/reconciliation-z8ext-c471-draft.md` with this content, after you confirmed each 底座现状 cell against the inventory:

```markdown
# 对账表草案：z8-extended C 4.71 底座

日期：2026-12-21。状态：草案，对应设计 4.7，供关卡三使用。计划乙把它改写成 `rules/reconciliation.json`，没有代码读取本文。底座现状一列取自 `base-z8ext-c471-inventory.json`。

| 位点或区间 | 各方 | 处置 | 底座现状 |
|---|---|---|---|
| `0x4032E130` | `z8ext`（链首）、card-wav（桩）、spaf（经链） | 三方链，终写者是链 | 已改：`b 0x401EE070` |
| 身份位点（`0x410129FC` 起 12 字节、`0x4164AA90` 起 9 字节、`0x44F64954` 起 9 字节、`0x401FE060` 起 4 字节、横幅） | `z8ext`、身份层 | 身份层终写 | 底座身份 `04.71.p2`，Build ID `0x99AD0473` |
| `0x41184D8C` | `z8ext` | 叠加层不改 | 已改：两条指令装入 `0x40C00000` |
| `0x40F3E78C` | NFP、spaf blob | 等价点跳板，规则不变 | 已改：`b 0x40951510` |
| `0x44F16050` 起 32 字节（RAM `0xA02AAB050`） | card-wav、尾部层 | 尾部层延长可执行映射的终点。前像是 card-wav 的记录 | 等于原厂 `{1, 15, 0xA02AB5000, 0xA02AB5000, 0}`。card-wav 层写入 `{2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}` |
| 镜像末 13 字节 | 身份层 | 身份层终写，区间 `0x44F74FF3..0x44F75000` | 底座末 13 字节是 `Ver.04.71.p2\0` |
| `0x401680E8` 起 8 字节 | card-wav | 单写者 | 等于原厂 |
| spaf 被剔除的 32 个钩子 | spaf、`z8ext`（其中 `0x403DB694`、`0x40D60EC8`、`0x40618B84`、`0x40618BE0` 由底座钩住） | spaf 不写，底座的钩子保留 | 28 处等于原厂，4 处已改，归属见盘点表的「spaf 被剔除的钩子」 |

字符串 id 的申报（设计 4.7）：spaf 用 `0xFAD`，card-wav 用 `0xFAE..0xFC2`，NFP v0.5.2 去掉 About 后用 `3137..3262`，z8-extended 的文本处理器用 `0x1F40..0x1F4A` 与 `0x1F50..0x1F6F`，扩展菜单 bank 的 id 字面量见盘点表。这些区间两两不相交。
```

- [ ] **Step 6: Generate the inventory and commit**

Run: `uv run python scripts/z8ext_inventory.py --output-dir docs/analysis` then `uv run python scripts/z8ext_inventory.py --output-dir /tmp/opencode/inventory-check && cmp docs/analysis/base-z8ext-c471-inventory.md /tmp/opencode/inventory-check/base-z8ext-c471-inventory.md && cmp docs/analysis/base-z8ext-c471-inventory.json /tmp/opencode/inventory-check/base-z8ext-c471-inventory.json`
Expected: both `cmp` print nothing.

```bash
git add src/z8aio/z8ext_facts.py scripts/z8ext_inventory.py tests/test_z8ext_facts.py docs/analysis/base-z8ext-c471-inventory.md docs/analysis/base-z8ext-c471-inventory.json docs/analysis/reconciliation-z8ext-c471-draft.md
git commit -m "feat(z8ext): pin the base facts, generate the base inventory and draft the reconciliation table"
```
### Task 6: First rollback package

**Files:**
- Create: `src/z8aio/fallback.py`
- Create: `scripts/build_fallback_package.py`
- Test: `tests/test_fallback.py`
- Modify: `docs/plan-device-stages.md` (the rollback table of step 0, item 3, the two paragraphs after it and item 4)

**Interfaces:**
- Consumes: `identity.stamp_identity`, `identity.module_name`, `identity.compute_build_id`, `fixtures.KEY_TOOL`, `fixtures.ensure_key`, `fixtures.STOCK_PACKAGE`, `fixtures.STOCK_DEC`, `z8ext_base.assert_base_shape`.
- Produces:
  - `STOCK_MAIN_LEN = 81_807_709`, `STOCK_PACKAGE_LEN = 99_051_117`, `DEFAULT_VERSION = "05.01.p0"`, `DEFAULT_OUT: Path` (`build/fallback-0501p0`)
  - `@dataclass class FallbackResult` with `out_dir: Path`, `main: Path`, `package: Path`, `main_sha256: str`, `package_sha256: str`, `build_id: int`, `modules: list[tuple[str, int, int]]`
  - `stamp_fallback_main(base_main: bytes | bytearray, version: str = DEFAULT_VERSION) -> tuple[bytearray, int]`
  - `pack_stock_length(stamped: bytes, stock_package: bytes, version: str) -> bytes`
  - `validate_independently(packet: bytes, stock_dec: bytes, key_json: Path, version: str) -> list[tuple[str, int, int]]`
  - `build_fallback_package(base_main: Path, out_dir: Path = DEFAULT_OUT, version: str = DEFAULT_VERSION, allow_unpinned_base: bool = False) -> FallbackResult`: writes `main.main`, `Z_8_<version without dots>.bin` and `report.json`. An existing `out_dir` is replaced only when it is empty or holds nothing but `main.main`, `report.json` and files named `Z_8_<letters and digits>.bin`. A directory with any other entry, file or subdirectory, is refused with `RuntimeError` that names the foreign entries, and nothing in it is touched. The check is `check_out_dir_replaceable(out_dir) -> None`.
  - Script: `--base-main` (default `build/base-z8ext-c471/main.main`), `--out-dir`, `--version`, `--allow-unpinned-base`. Prints a Markdown table of the results.

- [ ] **Step 1: Write the failing tests**

```python
import json
from pathlib import Path

import pytest

from z8aio import fallback, identity, z8ext_base


def test_stamp_fallback_main_rejects_wrong_length_and_bad_version():
    with pytest.raises(ValueError):
        fallback.stamp_fallback_main(bytearray(1000))
    img = bytearray(fallback.STOCK_MAIN_LEN)
    img[identity.CRC16_HOOD_OFF : identity.CRC16_HOOD_OFF + 4] = identity.CRC16_HOOD_WORD
    with pytest.raises(ValueError):
        fallback.stamp_fallback_main(img, "05.01.p99")


def test_stamp_fallback_main_writes_the_identity_and_build_id():
    img = bytearray(fallback.STOCK_MAIN_LEN)
    img[identity.CRC16_HOOD_OFF : identity.CRC16_HOOD_OFF + 4] = identity.CRC16_HOOD_WORD
    out, build_id = fallback.stamp_fallback_main(img)
    assert len(out) == fallback.STOCK_MAIN_LEN
    assert bytes(out[-13:]) == b"Ver.05.01.p0\x00"
    assert bytes(out[identity.TRAILER_ID_OFF : identity.TRAILER_ID_OFF + 9]) == b"05.01.p0\x00"
    assert build_id == identity.compute_build_id(out)


def test_build_refuses_an_out_dir_with_foreign_entries(tmp_path):
    out = tmp_path / "fb"
    out.mkdir()
    (out / "keep.txt").write_text("keep")
    with pytest.raises(RuntimeError, match="keep.txt"):
        fallback.check_out_dir_replaceable(out)
    assert (out / "keep.txt").read_text() == "keep"
    (out / "keep.txt").unlink()
    for name in ("main.main", "Z_8_0501p0.bin", "report.json"):
        (out / name).write_bytes(b"x")
    fallback.check_out_dir_replaceable(out)
    (out / "stage0").mkdir()
    with pytest.raises(RuntimeError, match="stage0"):
        fallback.check_out_dir_replaceable(out)


@pytest.mark.slow
def test_build_fallback_package_end_to_end(tmp_path):
    result = fallback.build_fallback_package(z8ext_base.DEFAULT_OUT / "main.main", tmp_path / "fb")
    assert result.package.stat().st_size == fallback.STOCK_PACKAGE_LEN
    assert result.main.stat().st_size == fallback.STOCK_MAIN_LEN
    assert result.build_id == identity.compute_build_id(result.main.read_bytes())
    names = [name for name, _, _ in result.modules]
    assert len(names) == 5
    assert names[2] == "eg2070_0501p0.bi"
    assert names[0] == "ex2070_030000.bi"
    report = json.loads((result.out_dir / "report.json").read_text())
    assert report["package_sha256"] == result.package_sha256
    assert report["modules"] == [[n, s, l] for n, s, l in result.modules]
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `uv run pytest -q tests/test_fallback.py`
Expected: FAIL with `ModuleNotFoundError: No module named 'z8aio.fallback'`.

- [ ] **Step 3: Implement `src/z8aio/fallback.py` and `scripts/build_fallback_package.py`**

`stamp_fallback_main` raises `ValueError` when the length is not `STOCK_MAIN_LEN`, then calls `identity.stamp_identity` and returns the image and the Build ID. `build_fallback_package` calls `check_out_dir_replaceable(out_dir)` before it removes anything.

`pack_stock_length` inserts `refs/z8-card-wav` into `sys.path` for the duration of the call, as `envelope.repack` does. It builds `eg = stamped + crc_hqx(stamped)` (2 bytes, big-endian), asserts that the CRC of `eg` is zero, and returns `z8stack.pack(z8env.Package(stock_package), eg, name)` with `name = identity.module_name(version).rstrip(b"\x00").decode("ascii")`.

`validate_independently` loads `fixtures.KEY_TOOL / "decrypt_firmware.py"` with `importlib.util.spec_from_file_location`. It calls `load_key(key_json)`, `decrypt(packet, t1, t2, t3)`, `validate_firmware(memoryview(plain)[HDR:])` on the package and on `stock_dec`. It asserts that the module count is 5, that the name at index 2 equals `module_name(version)` without padding (`validate_firmware` lists the modules in directory order, and the MAIN module `eg2070_*.bi` is the third), and that the four modules at the other indices (0, 1, 3 and 4) are byte-identical to the stock modules. It returns the module list of the new package.

`build_fallback_package` reads the base and compares its SHA-256 with `z8ext_base.BASE_MAIN_SHA256`. On a difference it raises `ValueError` with both hashes, unless `allow_unpinned_base` is true (the script flag passes it through). Then it runs `z8ext_base.assert_base_shape` on it, stamps, packs, validates, writes the three files and returns the result. `report.json` has the keys `version`, `build_id`, `main_sha256`, `package_sha256`, `modules`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run pytest -q tests/test_fallback.py -m "not slow"` then `uv run pytest -q -m slow tests/test_fallback.py`
Expected: 3 passed, then 1 passed.

- [ ] **Step 5: Build the default package and record it**

Run: `uv run python scripts/build_fallback_package.py`
Expected: a Markdown table with `Z_8_0501p0.bin` at 99,051,117 bytes and `main.main` at 81,807,709 bytes.

In `docs/plan-device-stages.md`, step 0 item 3, bring the rollback table into the order of spec 5.4 and fix the stale text. Write full hashes.

- 第一回退包 row: 本 worktree 的 `build/fallback-0501p0/Z_8_0501p0.bin`, the size, the SHA-256 and the Build ID from the table, and the description `05.01.p0（Build ID …，z8-extended C 4.71 底座加身份，不含叠加层，原厂长度，2026-12-20 新建）`. The status cell reads: `validate_firmware` 2026-12-21 通过，`boot_smoke` 待验证，结果由后续记录补上. Task 8 records the smoke result in this cell.
- 第二回退包 row: r32 底座的 05.01.p1, `build/archive-0xF9CAEA98/Z_8_AIO_0501p1.bin` (this worktree, not in git, copied in Task 1 step 3), 99,099,685 字节, SHA-256 `1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e`, Build ID `0xF9CAEA98`, 2026-12-16 在真机上验证并签收.
- 第三回退包 and 第四回退包 rows stay as they are. The r31 05.01.p1 (`0x3F36A3C0`) and the r32 05.01.p0 (`0xC584B79F`) leave the table. Name them in one sentence after the table as history: the r32 05.01.p0 is in the main checkout `build/archive-0x81EF5A99/fallback-0501p0/`, and the r31 05.01.p0 (`0xA764D2CD`) is in the main checkout `build/fallback-0501p0/`. Neither is a rollback file of this version.
- Rewrite the paragraph that starts `第一回退包 `Z_8_0501p0.bin` 只含 V71.7-r32 底座` for the new base. Content: 它只含 z8-extended C 4.71 底座（NFP v0.5.2 在内），不含叠加层，长度与原厂包相同。身份 05.01.p0 与 r32 时期的同名包相同，靠 Build ID 区分，那一份不能复用。Keep the sentence on the packing rule (`z8cardwav.stack.pack`, then `validate_firmware` and `boot_smoke`) and the warning against `nikon-fw-key-tool/repack_firmware.py` and `z8cardwav.envelope.Package.replace_eg`. Replace the 2026-12-15 build record with this one: 取 `build/base-z8ext-c471/main.main`（`6e842be4…`）的副本，盖 `05.01.p0` 身份，附 2 字节大端 `crc_hqx`，再用原厂包的解码表调用 `z8cardwav.stack.pack` 封包。盖完身份的 MAIN 是 `build/fallback-0501p0/main.main`，SHA-256 取自 `report.json`，与底座只在身份字节上不同（差异字节数按实测写，尾身份、两处运行时身份和 Build ID 分开列）。`validate_firmware` 通过：模块 2 的名称是 `eg2070_0501p0.bi`，5 个模块的 CRC 与包 CRC 全部通过，其余 4 个模块与原厂包逐字节相同。
- Rewrite the paragraph that starts `第二回退包放在归档目录` for the new second rollback package. Content: r32 底座的 05.01.p1（Build ID `0xF9CAEA98`）在本 worktree 的 `build/archive-0xF9CAEA98/`，Task 1 第 3 步从审计 worktree `audit-bb910332` 复制并核对了 SHA-256。它不在 git 里。删除本 worktree 之前，把这个目录复制到主检出（或另一个持久位置）并复核 SHA-256。
- In item 4 (回退顺序与故障处置), the full rollback order becomes: 新的 `Z_8_0501p0.bin`（z8-extended 底座），r32 底座的 05.01.p1（Build ID `0xF9CAEA98`），然后是 `Z_8_AIO_0500p1.bin`（05.00.p1）或官方 `Z_8_0311.bin`（C 3.11）. Keep the warning about the version downgrade and the FLMSIM note.
- Do not touch the three 当前验证状态 paragraphs and the 前置条件 paragraph. They are the history of the r32 base. Plan C rewrites the rest of the document.

- [ ] **Step 6: Commit**

```bash
git add src/z8aio/fallback.py scripts/build_fallback_package.py tests/test_fallback.py docs/plan-device-stages.md
git commit -m "feat(z8ext): build the first rollback package from the z8-extended base"
```

### Task 7: Smoke on the new base

**Files:**
- Modify: `src/z8aio/smoke.py` (`execution_probe` and three new constants)
- Test: `tests/test_smoke_z8ext_base.py`

**Interfaces:**
- Consumes: Task 6 (`fallback.build_fallback_package`), the card templates in `build/cards/`.
- Produces:
  - `NF_MOD_ALL_Z8EXT = 0x1FF`, `CHAIN_BASE_HANDLER_Z8EXT = 0x401EE070`
  - `Z8EXT_BASE_PROBE_SITES: dict[int, str] = {0x4032E130: "chain-head", CHAIN_BASE_HANDLER_Z8EXT: "chain-base-handler"}`
  - `Z8EXT_BASE_GATES: frozenset[str] = frozenset({"chain-head", "chain-base-handler"})`
  - `execution_probe(main, out_dir, seconds=150, card=None, expect_active=None, expect_bypass_reason=None, expect_boot_cfg_mask=None, probe_sites: dict[int, str] | None = None, gates: collections.abc.Set[str] | None = None, expect_enabled_mask: int = NF_MOD_ALL) -> dict`. `None` means today's values (`PROBE_SITES`, `CHAIN_GATES`). The result has one new key `probe_sites` (`{hex(va): name}`).

- [ ] **Step 1: Write the failing tests**

```python
import importlib.util
from pathlib import Path

import pytest

from z8aio import fallback, smoke, z8ext_base

REPO_ROOT = Path(__file__).resolve().parents[1]
CARDS_DIR = REPO_ROOT / "build" / "cards"


@pytest.fixture(scope="module")
def fallback_main(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out_dir = tmp_path_factory.mktemp("fallback-0501p0")
    return fallback.build_fallback_package(z8ext_base.DEFAULT_OUT / "main.main", out_dir).main


def _sparse_copy():
    script = REPO_ROOT / "tools-src" / "exfat-inject" / "build_r31_card.py"
    spec = importlib.util.spec_from_file_location("build_r31_card_mod", script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.sparse_copy_card


def _probe(main: Path, out_dir: Path, **kwargs) -> dict:
    return smoke.execution_probe(
        main,
        out_dir=out_dir,
        probe_sites=smoke.Z8EXT_BASE_PROBE_SITES,
        gates=smoke.Z8EXT_BASE_GATES,
        **kwargs,
    )


def test_new_constants():
    assert smoke.NF_MOD_ALL_Z8EXT == 0x1FF
    assert smoke.CHAIN_BASE_HANDLER_Z8EXT == 0x401EE070
    assert smoke.Z8EXT_BASE_GATES == {"chain-head", "chain-base-handler"}


def test_execution_probe_rejects_gate_outside_probe_sites(tmp_path):
    main = tmp_path / "main.main"
    main.write_bytes(b"x")
    with pytest.raises(ValueError, match=r"gates: unknown \['nope'\]"):
        smoke.execution_probe(
            main, out_dir=tmp_path / "out", probe_sites=smoke.Z8EXT_BASE_PROBE_SITES, gates={"nope"}
        )


def test_execution_probe_rejects_empty_gates_and_default_gates_without_sites(tmp_path):
    main = tmp_path / "main.main"
    main.write_bytes(b"x")
    with pytest.raises(ValueError, match="gates must not be empty"):
        smoke.execution_probe(main, out_dir=tmp_path / "out", gates=set())
    with pytest.raises(ValueError, match="probe_sites was given without gates"):
        smoke.execution_probe(main, out_dir=tmp_path / "out", probe_sites=smoke.Z8EXT_BASE_PROBE_SITES)


@pytest.mark.parametrize("bad", [0, -1, True, "1"])
def test_execution_probe_rejects_bad_enabled_mask(tmp_path, bad):
    main = tmp_path / "main.main"
    main.write_bytes(b"x")
    with pytest.raises(ValueError, match="expect_enabled_mask"):
        smoke.execution_probe(main, out_dir=tmp_path / "out", expect_enabled_mask=bad)


@pytest.mark.slow
def test_base_boot_smoke_without_card(fallback_main, tmp_path):
    result = smoke.boot_smoke(fallback_main, out_dir=tmp_path / "v1", seconds=120)
    assert len(result.result["checks"]) >= smoke.MIN_CHECKS
    assert result.result["owned_qemu_stopped"] is True


@pytest.mark.slow
def test_base_probe_hits_chain_head_and_handler_without_card(fallback_main, tmp_path):
    result = _probe(fallback_main, tmp_path / "p")
    assert result["names_hit"]["chain-head"] >= 1
    assert result["names_hit"]["chain-base-handler"] >= 1
    assert result["names_unhit"] == []
    assert result["probe_sites"] == {"0x4032e130": "chain-head", "0x401ee070": "chain-base-handler"}


@pytest.mark.slow
def test_base_probe_with_empty_fenestra_card_is_active(fallback_main, tmp_path):
    card = _sparse_copy()(CARDS_DIR / "fen-empty-r31.raw", tmp_path / "v3.raw")
    result = _probe(
        fallback_main, tmp_path / "p", card=card, expect_active=True, expect_enabled_mask=smoke.NF_MOD_ALL_Z8EXT
    )
    nf = result["nf_ctrl"]
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["enabled_mask"] == 0x1FF
    assert nf["active_drive"] in (1, 2)


@pytest.mark.slow
def test_base_probe_with_safe_flag_card_enters_bypass(fallback_main, tmp_path):
    card = _sparse_copy()(CARDS_DIR / "fen-safe-r31.raw", tmp_path / "v3b.raw")
    result = _probe(fallback_main, tmp_path / "p", card=card, expect_active=False)
    nf = result["nf_ctrl"]
    assert nf["boot_phase"] == 3
    assert nf["safe_bypass"] == 1
    assert nf["enabled_mask"] == 0
    print("SAFE.FLAG bypass_reason:", nf["bypass_reason"])


@pytest.mark.slow
def test_base_probe_with_legacy_r17_card_is_active(fallback_main, tmp_path):
    card = _sparse_copy()(CARDS_DIR / "fen-legacy-r17.raw", tmp_path / "v3c.raw")
    result = _probe(
        fallback_main,
        tmp_path / "p",
        card=card,
        expect_active=True,
        expect_enabled_mask=smoke.NF_MOD_ALL_Z8EXT,
        expect_boot_cfg_mask=0x07,
    )
    assert result["nf_ctrl"]["boot_phase"] == 2
    assert result["nf_ctrl"]["boot_cfg_loaded"] == 0x07
```

- [ ] **Step 2: Run the non-slow tests to verify they fail**

Run: `uv run pytest -q tests/test_smoke_z8ext_base.py -m "not slow"`
Expected: FAIL with `AttributeError: module 'z8aio.smoke' has no attribute 'NF_MOD_ALL_Z8EXT'`.

- [ ] **Step 3: Modify `execution_probe` in `src/z8aio/smoke.py`**

Add the parameter validation at the top of the function, before the existing checks. (1) `gates` given and empty raises `ValueError("gates must not be empty")`. (2) `probe_sites` given without `gates` raises `ValueError` that starts with `probe_sites was given without gates` and then names the default gates. (3) `gates` given with a name that is not in the resolved `sites` raises `ValueError` with the message `gates: unknown <sorted list>, allowed <sorted list>`; the first test matches `gates: unknown ['nope']`. (4) `expect_enabled_mask` must be a positive `int` and not a `bool`; the message names the parameter. Resolve `sites = probe_sites if probe_sites is not None else PROBE_SITES` and `required = set(gates) if gates is not None else CHAIN_GATES`. Replace every use of `PROBE_SITES` in the body with `sites` and every use of `CHAIN_GATES` with `required`. In the `expect_active is True` comparison, compare `enabled_mask` with `expect_enabled_mask`. Add `"probe_sites": {hex(va): name for va, name in sites.items()}` to the result. Nothing else changes. The existing slow tests in `tests/test_smoke.py` must still pass unchanged (they use the defaults).

- [ ] **Step 4: Run the new tests**

Run: `uv run pytest -q -s tests/test_smoke_z8ext_base.py`
Expected: 7 non-slow tests pass (1 + 2 + 4), then 5 slow tests pass. Each slow test takes about 25 seconds.

- [ ] **Step 5: Pin the SAFE.FLAG bypass reason**

Look at the printed `SAFE.FLAG bypass_reason` of the V3b test. If it is `2`, add `expect_bypass_reason=smoke.NF_BYPASS_SAFE_FLAG` to that test and run it again. If it is another value, leave the test as it is and record the value in Task 8. V3b, V3c and the no-card probe never ran on this base before (the spike ran the no-card boot and the empty `FENESTRA` card only). If V3c or the no-card probe fails, keep its assertion, save the probe output in the report, and report DONE_WITH_CONCERNS. Do not weaken a test to make it pass.

- [ ] **Step 6: Run the existing smoke tests to prove the defaults are unchanged**

Run: `uv run pytest -q -m slow tests/test_smoke.py -k "probe or boot_smoke"`
Expected: the same results as on `main` (the r32 composite is unchanged). About 25 minutes.

- [ ] **Step 7: Commit**

```bash
git add src/z8aio/smoke.py tests/test_smoke_z8ext_base.py
git commit -m "feat(smoke): parameterize the execution probe and add the z8-extended base probes"
```

### Task 8: Records and final verification

**Files:**
- Modify: `BASELINE.md`, `docs/manual-verification.md`

- [ ] **Step 1: Record the rollback package**

Add to the `z8-extended C 4.71 底座` section of `BASELINE.md` a subsection `### 第一回退包（05.01.p0）` with the package, the stamped MAIN (size and SHA-256) and the Build ID from Task 6.

- [ ] **Step 2: Update the submodule table of `BASELINE.md`**

Update the submodule table and the NFP asset section of `BASELINE.md`. Write full hashes everywhere.

- Add one dated line at the top of the file: 2026-12-20 把 NikonFirmwarePatch 子模块升到 v0.5.2，新增 z8-extended 子模块，并换用它的 C 4.71 底座。r32 流水线在本计划里保持可用，新的合成镜像在计划乙产出。
- Heading `## 十个子模块` becomes `## 十一个子模块`.
- `NikonFirmwarePatch` row: tag `v0.5.2`, commit `b01d1a6ab7c4db0db5419e74cc57f4c0366f84cf`. Note: 单元取自 Release 资产 `NikonFirmwarePatch-v0.5.2-toolkit.zip`（1,108,747 字节，SHA-256 `07c3a2b55c22ca03f80ad6d9a8ec183efc35d75c7a7b1207c96cb4bd8b6a89d5`）。2026-12-20 由 v0.5.1 的 `25fefa1e17f321ee285bea77b3c54427f9912e4b` 升级。tag `v0.4.0` 在 `67807d51231fef3e24e6b9cf4846e3cb8dd5f402`，NFP bundle 的回退窗口需要它。
- New row `z8-extended`: `https://github.com/YCX81/z8-extended.git`, 无 tag、无 Release, commit `98047ab59787527a43d4fdf0adfa7e3c8e32aec8`. Note: z8-extended C 4.71 底座的来源，自 2026-12-20 起取代 fenestra-z8（GPL-3.0-only，带署名条款）。
- `z8-qemu-ycx81` row: keep the pin `d371ead7b3804a90342a6b57bc5bc3d55124ab62`. Replace the note with: 保留。计划甲的 r32 流水线仍用它（`--qemu-root`），计划乙切换底座后退出构建路径。迁移到它是另行安排（设计 D12）。
- `z8-qemu` row: keep the commit. Note: 分支 `feature/experimental-grown-main` 已推送到 origin。
- `fenestra-z8` row: keep it. Append to its 备注: 自 z8-extended 起不再用于构建，随最后一个引用它的代码一起移除（计划丙）。
- Section `## NFP Release 资产`: add a paragraph for `NikonFirmwarePatch-v0.5.2-toolkit.zip`: 来自 GitHub Release v0.5.2，以 Release 的 SHA256SUMS.txt 校验后使用（1,108,747 字节，SHA-256 同上）。解压在 `build/inputs/nfp-v0.5.2/`，只有 3 个 C 单元的预编译文件被 `z8ext_nfp.ensure_toolkit()` 读取。Mark the v0.5.1 paragraph as history since 2026-12-20.

- [ ] **Step 3: Record the smoke results**

Add a section `## 十、z8-extended 底座的自动化结果（关卡四）` to `docs/manual-verification.md` with one table: V1 (`test_base_boot_smoke_without_card`), 链首与处理器探针 (`test_base_probe_hits_chain_head_and_handler_without_card`), V3 (`…with_empty_fenestra_card_is_active`), V3b (`…with_safe_flag_card_enters_bypass`, with the `bypass_reason` value from Task 7 step 5), V3c (`…with_legacy_r17_card_is_active`). Columns: 项, 测试名, 结果, 备注. State that these ran on the fallback package, that V2 with the six-level chain and V4 belong to Plan B, and that the interactive checks and the device stages are the user's. Then in `docs/plan-device-stages.md`, step 0 item 3, replace 待验证 in the 第一回退包 row with the smoke result of this section, and add one sentence after the table: 排查 r32 底座的 05.01.p1（Build ID `0xF9CAEA98`）时，用同一底座的 05.01.p0（Build ID `0xC584B79F`，主检出 `build/archive-0x81EF5A99/fallback-0501p0/`）区分底座和叠加层。

- [ ] **Step 4: Final verification**

Run: `uv run pytest -q -p no:cacheprovider`
Expected: 0 failed in the whole suite, slow tests included.

- [ ] **Step 5: Commit**

```bash
git add BASELINE.md docs/manual-verification.md
git commit -m "docs: record the z8-extended base, the NFP bundle and the first rollback package"
```

---

## Hand-over to Plan B

Plan B starts from these outputs: `z8ext_base.reproduce_z8ext_base()` (the new base), `z8ext_facts.SITES` and `spaf_dropped_hooks_status` (the base state at every ModFusion site), `z8ext_facts.nfp_windows` (the NFP windows for the window integrity audit), `smoke.Z8EXT_BASE_PROBE_SITES` and `NF_MOD_ALL_Z8EXT`. It also starts from `docs/analysis/reconciliation-z8ext-c471-draft.md`, which it turns into `rules/reconciliation.json`, and from `z8ext_facts.nfp_string_range`, `receipt_hooks` and `bank_diff`. Plan B switches `compose()` to the new base and removes the r32 path from `smoke.py` and `tests/test_smoke.py`. Plan C removes `refs/fenestra-z8` together with its last references.

