"""Tests for adapters/common utilities and non-patch tool providers."""

from __future__ import annotations

import ast
import binascii
import sys
from pathlib import Path

import pytest

from adapters.common import (
    RawDiffSpan,
    assert_dir_unpolluted,
    controlled_env,
    diff_bytes,
    no_bytecode_import,
    run_isolated_tool,
)
from adapters.providers import (
    CompanionToolsProvider,
    EnvelopeProvider,
    NikonFwKeyToolProvider,
)
from framework.core.ids import sha256_bytes

REPO_ROOT = Path(__file__).resolve().parents[2]
STOCK_PACKAGE_PATH = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"
GOLDEN_MAIN_PATH = REPO_ROOT / "build" / "golden-baseline" / "default" / "main.main"
GOLDEN_PKG_PATH = (
    REPO_ROOT / "build" / "golden-baseline" / "default" / "Z_8_AIO_0501p1.bin"
)

EXPECTED_STOCK_MAIN_SHA256 = (
    "2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853"
)
EXPECTED_STOCK_MAIN_SIZE = 81_807_709
EXPECTED_GOLDEN_MAIN_SHA256 = (
    "8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6"
)
EXPECTED_GOLDEN_PKG_SHA256 = (
    "1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e"
)
EXPECTED_GOLDEN_PKG_SIZE = 99_099_685


def test_no_z8aio_imports_in_new_modules() -> None:
    module_dirs = (
        REPO_ROOT / "adapters" / "common",
        REPO_ROOT / "adapters" / "providers",
    )
    checked = 0
    for mod_dir in module_dirs:
        for py_file in sorted(mod_dir.glob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert not alias.name.startswith("z8aio"), (
                            f"{py_file} imports {alias.name}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert not node.module.startswith("z8aio"), (
                        f"{py_file} imports from {node.module}"
                    )
            checked += 1
    assert checked >= 7


def test_diff_bytes_equal_changed_and_appended() -> None:
    assert diff_bytes(b"", b"") == []
    assert diff_bytes(b"abcdef", b"abcdef") == []

    spans = diff_bytes(b"abcdef0123", b"XbcYZf0129", tag_prefix="p")
    assert spans == [
        RawDiffSpan(offset=0, old=b"a", new=b"X", tag="p_0"),
        RawDiffSpan(offset=3, old=b"de", new=b"YZ", tag="p_1"),
        RawDiffSpan(offset=9, old=b"3", new=b"9", tag="p_2"),
    ]

    # Shorter target ignores trailing bytes of base.
    assert diff_bytes(b"abcdef", b"abXd") == [
        RawDiffSpan(offset=2, old=b"c", new=b"X", tag="diff_0"),
    ]

    # Longer target appends trailing span only when include_append=True.
    assert diff_bytes(b"abc", b"abcXYZ", include_append=False) == []
    assert diff_bytes(b"abc", b"aXcXYZ", include_append=True) == [
        RawDiffSpan(offset=1, old=b"b", new=b"X", tag="diff_0"),
        RawDiffSpan(offset=3, old=b"", new=b"XYZ", tag="diff_append"),
    ]
    assert diff_bytes(b"", b"tail", include_append=True) == [
        RawDiffSpan(offset=0, old=b"", new=b"tail", tag="diff_append"),
    ]


def test_isolation_helpers(tmp_path: Path) -> None:
    env = controlled_env(REPO_ROOT, extra_env={"MODFUSION_TEST_FLAG": "ok"})
    assert env["PYTHONDONTWRITEBYTECODE"] == "1"
    assert env["LC_ALL"] == "C"
    assert env["TZ"] == "UTC"
    assert env["PYTHONHASHSEED"] == "0"
    assert env["MODFUSION_TEST_FLAG"] == "ok"
    assert str(REPO_ROOT / "tools" / "llvm-19.1.7" / "bin") in env["PATH"].split(":")

    work_dir = tmp_path / "isolated-work"
    proc = run_isolated_tool(
        [
            sys.executable,
            "-c",
            "import sys; print(int(sys.dont_write_bytecode))",
        ],
        repo_root=REPO_ROOT,
        cwd=tmp_path,
        work_dir=work_dir,
    )
    assert work_dir.is_dir()
    assert proc.stdout.strip() == "1"

    probe_dir = tmp_path / "probe_pkg"
    probe_dir.mkdir()
    prev_path = list(sys.path)
    prev_flag = sys.dont_write_bytecode
    with no_bytecode_import(probe_dir) as entered:
        assert entered == probe_dir.resolve()
        assert sys.dont_write_bytecode is True
        assert sys.path[0] == str(probe_dir.resolve())
    assert sys.dont_write_bytecode == prev_flag
    assert sys.path == prev_path

    # Unpolluted check fails when __pycache__ exists.
    dirty_dir = tmp_path / "dirty"
    (dirty_dir / "__pycache__").mkdir(parents=True)
    with pytest.raises(AssertionError, match="bytecode directory"):
        assert_dir_unpolluted(dirty_dir)


def test_envelope_helpers_validation() -> None:
    assert EnvelopeProvider.module_name_for_version("05.01.p1") == "eg2070_0501p1.bi"
    assert EnvelopeProvider.module_name_for_version("03.11.00") == "eg2070_031100.bi"
    for bad in ("5.1.p1", "05.01.p1\n", "05.01.p12", "05_01_p1"):
        with pytest.raises(ValueError, match="version"):
            EnvelopeProvider.module_name_for_version(bad)

    payload = b"nikon-z8-modfusion-crc-test"
    eg = EnvelopeProvider.append_crc16(payload)
    assert len(eg) == len(payload) + 2
    assert binascii.crc_hqx(eg, 0) == 0


def test_envelope_unpack_stock_main_and_clean_cardwav() -> None:
    stock_pkg_bytes = STOCK_PACKAGE_PATH.read_bytes()
    provider = EnvelopeProvider(REPO_ROOT)

    stock_main = provider.unpack_stock_main(stock_pkg_bytes)
    assert len(stock_main) == EXPECTED_STOCK_MAIN_SIZE
    assert sha256_bytes(stock_main) == EXPECTED_STOCK_MAIN_SHA256

    assert_dir_unpolluted(REPO_ROOT / "refs" / "z8-card-wav")


def test_envelope_repack_and_unpack_roundtrip_golden() -> None:
    stock_pkg_bytes = STOCK_PACKAGE_PATH.read_bytes()
    golden_main = GOLDEN_MAIN_PATH.read_bytes()
    provider = EnvelopeProvider(REPO_ROOT)

    repacked = provider.repack(golden_main, stock_pkg_bytes, version="05.01.p1")
    assert len(repacked) == EXPECTED_GOLDEN_PKG_SIZE
    assert sha256_bytes(repacked) == EXPECTED_GOLDEN_PKG_SHA256

    roundtripped_main = provider.unpack_main(
        repacked,
        stock_pkg_bytes,
        module_name=provider.module_name_for_version("05.01.p1"),
    )
    assert len(roundtripped_main) == len(golden_main)
    assert sha256_bytes(roundtripped_main) == EXPECTED_GOLDEN_MAIN_SHA256
    assert_dir_unpolluted(REPO_ROOT / "refs" / "z8-card-wav")


def test_nikon_fw_key_tool_extract_and_verify_golden(tmp_path: Path) -> None:
    provider = NikonFwKeyToolProvider(REPO_ROOT)

    stock_main, main_artifact = provider.extract_stock_main(STOCK_PACKAGE_PATH)
    assert len(stock_main) == EXPECTED_STOCK_MAIN_SIZE
    assert sha256_bytes(stock_main) == EXPECTED_STOCK_MAIN_SHA256
    assert main_artifact.sha256 == EXPECTED_STOCK_MAIN_SHA256
    assert main_artifact.size == EXPECTED_STOCK_MAIN_SIZE
    assert len(main_artifact.parent_artifact_ids) == 1

    work_dir = tmp_path / "keytool-verify"
    report = provider.verify_package_independent(GOLDEN_PKG_PATH, work_dir=work_dir)
    assert report["passed"] is True
    assert report["module_count"] == 5
    assert report["module_crcs_verified"] == 5
    assert report["package_crc_verified"] is True
    assert report["package_size"] == EXPECTED_GOLDEN_PKG_SIZE
    assert report["package_sha256"] == EXPECTED_GOLDEN_PKG_SHA256

    eg = report["eg_module"]
    assert eg["name"] == "eg2070_0501p1.bi"
    assert eg["crc16_zero"] is True
    assert eg["size"] == GOLDEN_MAIN_PATH.stat().st_size + 2
    assert eg["main_size"] == GOLDEN_MAIN_PATH.stat().st_size
    assert eg["main_sha256"] == EXPECTED_GOLDEN_MAIN_SHA256

    assert_dir_unpolluted(REPO_ROOT / "nikon-fw-key-tool")


def test_companion_tools_verify_all() -> None:
    provider = CompanionToolsProvider(REPO_ROOT)
    results = provider.verify_all()

    expected_ids = {
        "z8_qemu_ycx81",
        "nikon_slot_manager",
        "lut_to_np3",
        "z8_qemu",
        "nfp_v051_f_lut",
    }
    assert set(results.keys()) == expected_ids
    for tool_id, entry in results.items():
        assert entry["passed"] is True, f"{tool_id} failed: {entry['failures']}"

    ycx81_assets = results["z8_qemu_ycx81"]["assets"]
    assert len(ycx81_assets) == 4
    assert all(a["exists"] and a["passed"] for a in ycx81_assets)

    expected_hashed_assets = {
        "nikon_slot_manager": "Nikon-Slot-Manager.html",
        "lut_to_np3": "LUT-to-NP3.html",
        "z8_qemu": "qemu-system-aarch64",
        "nfp_v051_f_lut": "NikonFirmwarePatch-v0.5.1-F-LUT.zip",
    }
    for tool_id, asset_name in expected_hashed_assets.items():
        matched = [a for a in results[tool_id]["assets"] if a["name"] == asset_name]
        assert len(matched) == 1, f"missing {asset_name} in {tool_id}"
        assert matched[0]["expected_sha256"] is not None
        assert matched[0]["actual_sha256"] == matched[0]["expected_sha256"]
        assert matched[0]["expected_size"] is not None
        assert matched[0]["actual_size"] == matched[0]["expected_size"]
