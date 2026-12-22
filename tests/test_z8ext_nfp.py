import hashlib
import json
import subprocess
import zipfile
import zlib
from pathlib import Path

import pytest

from z8aio import z8ext_c_units
from z8aio import z8ext_nfp as nfp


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
    _git(["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", subject], path)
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
    with pytest.raises(RuntimeError, match="hash.*Remove the directory .*receipt.txt"):
        nfp.build_nfp_bundle(out)
    assert calls == []
    assert sorted(p.name for p in out.iterdir()) == ["junk.txt"]
    assert (out / "junk.txt").read_text() == "keep"


def test_failed_child_leaves_the_receipt_and_names_the_next_step(tmp_path, monkeypatch):
    out = tmp_path / "failed"
    monkeypatch.setattr(nfp, "check_repos", lambda: None)
    monkeypatch.setattr(nfp, "ensure_toolkit", lambda: tmp_path)

    def fake_run(cmd, cwd=None, check=True):
        return subprocess.CompletedProcess(cmd, 1, stdout="boom", stderr="")

    monkeypatch.setattr(nfp.env, "run_tool", fake_run)
    with pytest.raises(RuntimeError, match=r"(?s)receipt\.txt.*remove the directory .*build_nfp_bundle again"):
        nfp.build_nfp_bundle(out)
    assert (out / "receipt.txt").read_text().endswith("boom")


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
    _git(["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "moved"], nfp_repo)
    new = _git(["rev-parse", "HEAD"], nfp_repo)
    _git(["tag", "-f", "v0.5.2", new], nfp_repo)
    _git(["tag", "-f", "v0.4.0", new], nfp_repo)
    monkeypatch.setattr(nfp, "NFP_COMMIT", new)
    with pytest.raises(RuntimeError, match="v0.4.0"):
        nfp.check_repos()
    monkeypatch.setattr(nfp, "Z8EXT_COMMIT", "0" * 40)
    with pytest.raises(RuntimeError, match="refs/z8-extended"):
        nfp.check_repos()


@pytest.mark.release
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
