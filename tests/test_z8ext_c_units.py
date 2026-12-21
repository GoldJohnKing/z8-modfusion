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
    assert meta == {
        "bytes": len(payload),
        "sha256": "sha-of-payload",
        "symbols": {},
        "source_sha256": {"a.c": "s"},
        "compiler": "c",
        "flags": [],
        "resource": "resources/precapture.bin",
    }


def test_non_c_units_delegate_to_the_local_compiler(tmp_path):
    payload = b"UPSTREAM-BYTES"
    mod, profile = _fake_upstream(tmp_path, payload)
    tk = _fake_toolkit(tmp_path, profile, payload)
    cu.wrap_compile_unit(mod, tk)
    assert mod.compile_unit("about") == (b"LOCAL", {"bytes": 5})


@pytest.mark.parametrize(
    "damage, message",
    [
        ("bytes", "prebuilt bytes differ from the profile$"),
        ("compiled", "toolkit compiled.json differs from the module compiled.json$"),
        ("source", "source files differ from the recipe$"),
    ],
)
def test_damaged_inputs_are_refused(tmp_path, damage, message):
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
    with pytest.raises(RuntimeError, match="^precapture: " + message):
        mod.compile_unit("precapture", "clang")


@pytest.mark.parametrize(
    "missing, message",
    [
        ("module-compiled", "cannot read .*resources/compiled\\.json"),
        ("toolkit-compiled", "cannot read .*resources/compiled\\.json"),
        ("toolkit-entry", ".*compiled\\.json has no entry for this unit"),
        ("toolkit-resource", "cannot read .*precapture\\.bin"),
    ],
)
def test_missing_inputs_are_refused_with_the_unit_name(tmp_path, missing, message):
    payload = b"UPSTREAM-BYTES"
    mod, profile = _fake_upstream(tmp_path, payload)
    tk = _fake_toolkit(tmp_path, profile, payload)
    if missing == "module-compiled":
        (mod.ROOT / "resources" / "compiled.json").unlink()
    elif missing == "toolkit-compiled":
        (tk / "resources" / "compiled.json").unlink()
    elif missing == "toolkit-entry":
        (tk / "resources" / "compiled.json").write_text(json.dumps({"units": {}}))
    else:
        (tk / "resources" / "precapture.bin").unlink()
    cu.wrap_compile_unit(mod, tk)
    with pytest.raises(RuntimeError, match="^precapture: " + message):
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
        cu.uninstall()
        sys.path.remove(str(tmp_path))
        for name in list(sys.modules):
            if name == "patches" or name.startswith("patches."):
                del sys.modules[name]
