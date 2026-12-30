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
    assert smoke.NF_MOD_ALL == 0x1FF
    assert not hasattr(smoke, "NF_MOD_ALL_Z8EXT")
    assert smoke.CHAIN_BASE_HANDLER_Z8EXT == z8ext_base.CHAIN_HANDLER_VA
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


@pytest.mark.release
def test_base_boot_smoke_without_card(fallback_main, tmp_path):
    result = smoke.boot_smoke(fallback_main, out_dir=tmp_path / "v1", seconds=120)
    assert result.result["lab_stopped"] is True


@pytest.mark.release
def test_base_probe_hits_chain_head_and_handler_without_card(fallback_main, tmp_path):
    result = _probe(fallback_main, tmp_path / "p")
    assert result["names_hit"]["chain-head"] >= 1
    assert result["names_hit"]["chain-base-handler"] >= 1
    assert result["names_unhit"] == []
    from z8aio import z8ext_base

    assert result["probe_sites"] == {
        hex(z8ext_base.CHAIN_HEAD_VA): "chain-head",
        hex(smoke.CHAIN_BASE_HANDLER_Z8EXT): "chain-base-handler",
    }


@pytest.mark.release
def test_base_probe_with_empty_fenestra_card_is_active(fallback_main, tmp_path):
    card = _sparse_copy()(CARDS_DIR / "fen-empty-r31.raw", tmp_path / "v3.raw")
    result = _probe(
        fallback_main, tmp_path / "p", card=card, expect_active=True, expect_enabled_mask=smoke.NF_MOD_ALL
    )
    nf = result["nf_ctrl"]
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["enabled_mask"] == 0x1FF
    assert nf["active_drive"] in (1, 2)


@pytest.mark.release
def test_base_probe_with_safe_flag_card_enters_bypass(fallback_main, tmp_path):
    card = _sparse_copy()(CARDS_DIR / "fen-safe-r31.raw", tmp_path / "v3b.raw")
    result = _probe(
        fallback_main, tmp_path / "p", card=card, expect_active=False, expect_bypass_reason=smoke.NF_BYPASS_SAFE_FLAG
    )
    nf = result["nf_ctrl"]
    assert nf["boot_phase"] == 3
    assert nf["safe_bypass"] == 1
    assert nf["enabled_mask"] == 0
    print("SAFE.FLAG bypass_reason:", nf["bypass_reason"])


@pytest.mark.release
def test_base_probe_with_legacy_r17_card_is_active(fallback_main, tmp_path):
    card = _sparse_copy()(CARDS_DIR / "fen-legacy-r17.raw", tmp_path / "v3c.raw")
    result = _probe(
        fallback_main,
        tmp_path / "p",
        card=card,
        expect_active=True,
        expect_enabled_mask=smoke.NF_MOD_ALL,
        expect_boot_cfg_mask=0x07,
    )
    assert result["nf_ctrl"]["boot_phase"] == 2
    assert result["nf_ctrl"]["boot_cfg_loaded"] == 0x07
