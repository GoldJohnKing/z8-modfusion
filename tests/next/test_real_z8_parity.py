"""Phase 0 / Phase 5 real-firmware bit-exact parity test (ModFusion Next vs legacy z8aio).

Marked `@pytest.mark.slow` and auto-skipped when local real firmware fixtures
(`build/base-r32/main.main`, `build/inputs/stock_main.bi`, `build/aio/main.main`)
are absent.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from adapters.legacy import compare_binary_images
from framework.config import load_build_config
from framework.orchestrator import build_firmware

REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_R32 = REPO_ROOT / "build" / "base-r32" / "main.main"
STOCK_MAIN = REPO_ROOT / "build" / "inputs" / "stock_main.bi"
LEGACY_MAIN = REPO_ROOT / "build" / "aio" / "main.main"
LEGACY_PKG = REPO_ROOT / "build" / "aio" / "Z_8_AIO_0501p1.bin"
STOCK_PKG = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"

EXPECTED_BUILD_ID = 0xF9CAEA98
EXPECTED_MAIN_SHA256 = "8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6"
EXPECTED_PKG_SHA256 = "1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e"


@pytest.mark.slow
@pytest.mark.skipif(
    not (BASE_R32.is_file() and STOCK_MAIN.is_file() and LEGACY_MAIN.is_file() and STOCK_PKG.is_file()),
    reason="Real Z8 C 3.11 firmware fixtures and Phase 0 legacy baseline not present locally",
)
def test_real_z8_modfusion_next_bit_exact_parity_with_legacy(tmp_path: Path) -> None:
    base_bytes = BASE_R32.read_bytes()
    stock_bytes = STOCK_MAIN.read_bytes()
    legacy_main = LEGACY_MAIN.read_bytes()

    cfg = load_build_config(REPO_ROOT / "modfusion.yaml")
    cfg = replace(
        cfg,
        repo_root=REPO_ROOT,
        firmware_input=STOCK_PKG,
        release=replace(cfg.release, output=tmp_path, allow_unverified_release=True),
    )

    res = build_firmware(cfg, base_image=base_bytes, stock_image=stock_bytes)

    assert res.output_image is not None
    assert res.build_id == EXPECTED_BUILD_ID
    assert hashlib.sha256(res.output_image).hexdigest() == EXPECTED_MAIN_SHA256
    assert res.audit_report is not None and res.audit_report.passed
    assert res.validation_report is not None and res.validation_report.passed

    cmp_res = compare_binary_images(legacy_main, res.output_image)
    assert cmp_res["identical"] is True
    assert cmp_res["total_diff_bytes"] == 0

    pkg_path = res.artifacts["package"]
    assert pkg_path.is_file()
    pkg_bytes = pkg_path.read_bytes()
    assert hashlib.sha256(pkg_bytes).hexdigest() == EXPECTED_PKG_SHA256
    if LEGACY_PKG.is_file():
        assert pkg_bytes == LEGACY_PKG.read_bytes()
