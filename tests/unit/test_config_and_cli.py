"""Stage 9 tests: strict modfusion-config/v2 validation, 15-command CLI, AST purity, and bit-exact E2E."""

from __future__ import annotations

import ast
import hashlib
import json
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from framework.cli import main as cli_main
from framework.config import (
    CONFIG_SCHEMA_V2,
    ConfigValidationError,
    dump_build_config,
    load_build_config,
)
from framework.orchestrator import CompatibilityError, build_firmware
from framework.release.gates import ReleaseGateError

REPO_ROOT = Path(__file__).resolve().parents[2]
STOCK_PKG = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"
GOLDEN_DEFAULT_MAIN = REPO_ROOT / "build" / "golden-baseline" / "default" / "main.main"
GOLDEN_NOMODELS_MAIN = REPO_ROOT / "build" / "golden-baseline" / "base-nomodels" / "main.main"

EXPECTED_FULL_MAIN_SHA256 = "8bfb5523b3f423464c968f3cb710bbcf39b0b6748215b950928a085ab72cc7e6"
EXPECTED_FULL_PKG_SHA256 = "1abff5b66a03859f07fe0a9ce0b9d37ad1e78d657f4f9ac52625adfe7a3ccb8e"
EXPECTED_FULL_BUILD_ID = 0xF9CAEA98

EXPECTED_NOMODELS_MAIN_SHA256 = "6a49ac51accb32140a0f570f6cb536374c7627f8b9f8d0016b0f57f42a7d090b"
EXPECTED_NOMODELS_BUILD_ID = 0x97D1176C


def _raw_v2_config() -> dict[str, Any]:
    return yaml.safe_load((REPO_ROOT / "modfusion.yaml").read_text(encoding="utf-8"))


def _write_yaml(path: Path, data: dict[str, Any]) -> Path:
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 1. Strict modfusion-config/v2 schema validation & round-trip serialization
# ---------------------------------------------------------------------------


def test_load_real_modfusion_yaml_v2() -> None:
    cfg = load_build_config(REPO_ROOT / "modfusion.yaml")
    assert cfg.schema == CONFIG_SCHEMA_V2
    assert cfg.profile == "nikon-z8-c3.11-stock"
    assert cfg.firmware_input == STOCK_PKG.resolve()
    assert set(cfg.upstreams.keys()) == {
        "fenestra_z8",
        "nikon_firmware_patch",
        "z8_single_point_subject_detection",
        "z8_card_wav",
        "expeed7_models",
    }
    assert cfg.upstreams["fenestra_z8"].revision == "c027a6b64e8c37a64be4e6976674aace52ad90f4"
    assert cfg.upstreams["fenestra_z8"].release == "v71.7-r32"
    assert list(cfg.enabled_feature_ids()) == [
        "fenestra.pure_el1",
        "nfp.video_recording",
        "nfp.log_colour",
        "nfp.still_photo_tools",
        "nfp.raw_precapture",
        "spaf.single_point_subject_detection",
        "card_wav.custom_shutter_sound",
        "models.subject_detection",
        "native.spaf_defaults",
        "native.identity",
    ]
    assert cfg.integration_mode == "auto"
    assert cfg.conflict_overrides == {}
    assert cfg.validation.level == "strict"
    assert cfg.validation.profile == "dev"
    assert cfg.validation.run_qemu_smoke is False
    assert cfg.output.include_report is True
    assert cfg.output.allow_unverified_release is False
    assert cfg.output.firmware_version == "05.01.p1"
    assert cfg.repo_root == REPO_ROOT.resolve()


def test_config_round_trip_and_external_repo_root_forwarding(tmp_path: Path) -> None:
    orig = load_build_config(REPO_ROOT / "modfusion.yaml")
    modified = replace(
        orig,
        conflict_overrides={"conflict.demo.001": "feat_a"},
        output=replace(
            orig.output,
            directory=tmp_path / "custom-out",
            allow_unverified_release=True,
        ),
        release=None,
    )
    dumped = dump_build_config(modified)
    ext_cfg_path = tmp_path / "external_modfusion.yaml"
    ext_cfg_path.write_text(dumped, encoding="utf-8")

    # Loading from outside the repo with explicit repo_root honors the override cleanly
    reloaded = load_build_config(ext_cfg_path, dry_run=True, repo_root=REPO_ROOT)
    assert reloaded.repo_root == REPO_ROOT.resolve()
    assert reloaded.dry_run is True
    assert reloaded.schema == CONFIG_SCHEMA_V2
    assert reloaded.profile == modified.profile
    assert reloaded.firmware_input == modified.firmware_input
    assert reloaded.upstreams == modified.upstreams
    assert reloaded.features_enabled == modified.features_enabled
    assert reloaded.feature_options == modified.feature_options
    assert reloaded.integration_mode == modified.integration_mode
    assert reloaded.conflict_overrides == {"conflict.demo.001": "feat_a"}
    assert reloaded.validation == modified.validation
    assert reloaded.output.directory == (tmp_path / "custom-out").resolve()
    assert reloaded.output.include_report is True
    assert reloaded.output.allow_unverified_release is True
    assert reloaded.output.firmware_version == "05.01.p1"

    # Loading from outside the repo WITHOUT repo_root falls back to default repo root (NOT tmp_path)
    defaulted = load_build_config(ext_cfg_path)
    assert defaulted.repo_root == REPO_ROOT.resolve()


@pytest.mark.parametrize(
    ("mutator", "err_match"),
    [
        (lambda d: d.update({"schema": "modfusion-config/v1"}), "unsupported config schema"),
        (lambda d: d.update({"unexpected_section": {}}), "unknown key"),
        (lambda d: d["firmware"].update({"extra_key": "bad"}), "unknown key"),
        (lambda d: d["firmware"].pop("input"), "firmware.input"),
        (lambda d: d["firmware"].pop("profile"), "firmware.profile"),
        (
            lambda d: d["upstreams"]["fenestra_z8"].update({"revision": "not-a-40-hex-sha"}),
            "40-char hex",
        ),
        (
            lambda d: d["upstreams"]["fenestra_z8"].update({"bogus": 1}),
            "unknown key",
        ),
        (
            lambda d: d["features"]["enabled"].append("fenestra.pure_el1"),
            "duplicate feature ID",
        ),
        (
            lambda d: d["features"].update({"address": "0x40A32000"}),
            "forbidden low-level address",
        ),
        (
            lambda d: d["features"]["options"]["native.identity"].update({"offset": "0x9E060"}),
            "forbidden low-level address",
        ),
        (
            lambda d: d["validation"].update({"run_qemu_smoke": "false"}),
            "must be a boolean",
        ),
        (
            lambda d: d["output"].update({"allow_unverified_release": "yes"}),
            "must be a boolean",
        ),
        (
            lambda d: d["output"].update({"unknown_flag": True}),
            "unknown key",
        ),
        (
            lambda d: d["integration"].update({"mode": "yolo"}),
            "invalid integration.mode",
        ),
    ],
)
def test_strict_config_v2_rejections(
    tmp_path: Path, mutator: Any, err_match: str
) -> None:
    data = _raw_v2_config()
    mutator(data)
    cfg_path = _write_yaml(tmp_path / "bad.yaml", data)
    with pytest.raises(ConfigValidationError, match=err_match):
        load_build_config(cfg_path, repo_root=REPO_ROOT)


# ---------------------------------------------------------------------------
# 2. AST Purity Guardrails (ZERO concrete Z8 names in orchestrator, ZERO z8aio in framework)
# ---------------------------------------------------------------------------


def test_ast_zero_z8_feature_names_in_orchestrator_and_zero_z8aio_in_framework() -> None:
    forbidden_terms = (
        "spaf",
        "card-wav",
        "card_wav",
        "fenestra",
        "identity",
        "models",
        "extbank",
        "nfp",
        "cwburst",
        "liveguard",
        "nraw",
        "expeed7",
        "z8aio",
    )

    orch_path = REPO_ROOT / "framework" / "orchestrator.py"
    orch_tree = ast.parse(orch_path.read_text(encoding="utf-8"), filename=str(orch_path))
    literal_violations: list[tuple[int, str, str]] = []
    for node in ast.walk(orch_tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            low = node.value.lower()
            for term in forbidden_terms:
                if term in low:
                    literal_violations.append((node.lineno, term, node.value))
    assert literal_violations == [], f"hardcoded concrete names in orchestrator.py: {literal_violations}"

    z8aio_imports: list[tuple[str, int, str]] = []
    for py_file in sorted((REPO_ROOT / "framework").rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if "z8aio" in alias.name:
                        z8aio_imports.append((str(py_file), node.lineno, alias.name))
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if "z8aio" in mod:
                    z8aio_imports.append((str(py_file), node.lineno, mod))
    assert z8aio_imports == [], f"forbidden z8aio imports found in framework/: {z8aio_imports}"


# ---------------------------------------------------------------------------
# 3. Fast CLI Subcommands (non-E2E inspection, upstream, compatibility, graph, capabilities, features, test)
# ---------------------------------------------------------------------------


def test_cli_inspection_upstream_compat_graph_capabilities_features_and_test(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Copy modfusion.yaml into external tmp_path to verify --repo-root forwarding everywhere
    ext_cfg = tmp_path / "ext_modfusion.yaml"
    ext_data = _raw_v2_config()
    ext_data["firmware"]["input"] = str(STOCK_PKG.resolve())
    ext_data["output"]["directory"] = str((tmp_path / "cli-out").resolve())
    _write_yaml(ext_cfg, ext_data)

    # 1a. inspect-firmware (unknown file returns exit 2)
    dummy = tmp_path / "unknown.bin"
    dummy.write_bytes(b"not a real nikon firmware")
    rc = cli_main(["--repo-root", str(REPO_ROOT), "inspect-firmware", str(dummy)])
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["matches"] == []

    # 1b. inspect-firmware (real stock package when present) & firmware inspect
    if STOCK_PKG.is_file():
        rc = cli_main(["--repo-root", str(REPO_ROOT), "inspect-firmware", str(STOCK_PKG)])
        assert rc == 0
        out = json.loads(capsys.readouterr().out)
        assert "nikon-z8-c3.11-stock" in {m["profile_id"] for m in out["matches"]}

    rc = cli_main(
        ["--repo-root", str(REPO_ROOT), "firmware", "inspect", "nikon-z8-c3.11-fenestra-r32"]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["profile"]["profile_id"] == "nikon-z8-c3.11-fenestra-r32"

    # 2. upstream list
    rc = cli_main(["--repo-root", str(REPO_ROOT), "upstream", "list"])
    assert rc == 0
    up_list = json.loads(capsys.readouterr().out)
    assert {u["id"] for u in up_list["upstreams"]} >= {
        "fenestra_z8",
        "nikon_firmware_patch",
        "z8_single_point_subject_detection",
        "z8_card_wav",
        "expeed7_models",
    }

    # 3. upstream versions
    rc = cli_main(["--repo-root", str(REPO_ROOT), "upstream", "versions"])
    assert rc == 0
    up_vers = json.loads(capsys.readouterr().out)
    assert up_vers["versions"]["fenestra_z8"]["commit"] == "c027a6b64e8c37a64be4e6976674aace52ad90f4"

    # 4. upstream verify
    rc = cli_main(["--repo-root", str(REPO_ROOT), "upstream", "verify"])
    assert rc == 0
    up_ver = json.loads(capsys.readouterr().out)
    assert up_ver["passed"] is True

    # 5a. compatibility check (valid config in external tmp_path)
    rc = cli_main(
        ["--repo-root", str(REPO_ROOT), "compatibility", "check", "--config", str(ext_cfg)]
    )
    assert rc == 0
    compat_ok = json.loads(capsys.readouterr().out)
    assert compat_ok["status"] == "PARTIALLY_VERIFIED"
    assert compat_ok["combination_id"] == "z8_c311_r32_aio_default"

    # 5b. compatibility check (bad upstream revision -> exit 1 fail-closed)
    bad_rev_data = _raw_v2_config()
    bad_rev_data["upstreams"]["nikon_firmware_patch"]["revision"] = "1" * 40
    bad_rev_cfg = _write_yaml(tmp_path / "bad_rev.yaml", bad_rev_data)
    rc = cli_main(
        ["--repo-root", str(REPO_ROOT), "compatibility", "check", "--config", str(bad_rev_cfg)]
    )
    assert rc == 1
    compat_bad = json.loads(capsys.readouterr().out)
    assert compat_bad["status"] in ("INCOMPATIBLE", "UNSUPPORTED")

    # 6. graph (prints BOTH source_dependency_graph and artifact_transformation_graph)
    rc = cli_main(["--repo-root", str(REPO_ROOT), "graph", "--config", str(ext_cfg)])
    assert rc == 0
    gr = json.loads(capsys.readouterr().out)
    assert "source_dependency_graph" in gr
    assert "artifact_transformation_graph" in gr
    assert "fenestra_z8" in gr["artifact_transformation_graph"]["execution_order"]

    # 7. capabilities list
    rc = cli_main(
        ["--repo-root", str(REPO_ROOT), "capabilities", "list", "--config", str(ext_cfg)]
    )
    assert rc == 0
    caps = json.loads(capsys.readouterr().out)
    assert caps["resolutions"]["nfp.video_recording"]["status"] == "SKIPPED_EMBEDDED"
    assert caps["resolutions"]["spaf.single_point_subject_detection"]["status"] == "ACTIVE"

    # 8. feature list (upstream, native, integrations)
    rc = cli_main(["--repo-root", str(REPO_ROOT), "feature", "list"])
    assert rc == 0
    flist = json.loads(capsys.readouterr().out)
    assert {f["feature_id"] for f in flist["upstream_features"]} >= {
        "fenestra.pure_el1",
        "spaf.single_point_subject_detection",
        "card_wav.custom_shutter_sound",
        "models.subject_detection",
    }
    assert {f["feature_id"] for f in flist["native_features"]} == {
        "native.spaf_defaults",
        "native.identity",
    }
    assert len(flist["integrations"]) == 7

    # 16. test --suite unit (verify subprocess invocation without recursing pytest)
    seen_calls: list[tuple[list[str], str | None]] = []

    def _fake_run(cmd: list[str], cwd: str | None = None, check: bool = False) -> Any:
        del check
        seen_calls.append((list(cmd), cwd))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", _fake_run)
    rc = cli_main(["--repo-root", str(REPO_ROOT), "test", "--suite", "unit"])
    assert rc == 0
    assert len(seen_calls) == 1
    assert "pytest" in seen_calls[0][0]
    assert seen_calls[0][1] == str(REPO_ROOT.resolve())


# ---------------------------------------------------------------------------
# 4. Critical Bit-Exact E2E Builds + Plan/Conflicts/Resources/Dry-Run/Audit/Validate/Manifest/Provenance CLI
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    not STOCK_PKG.is_file(),
    reason="Real Nikon Z8 C 3.11 stock package Z_8_0311.bin not present locally",
)
def test_e2e_bit_exact_default_build_and_all_build_cli_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Write an external v2 config pointing at real stock package & tmp output dir
    ext_data = _raw_v2_config()
    ext_data["firmware"]["input"] = str(STOCK_PKG.resolve())
    out_dir = tmp_path / "full-dev-out"
    ext_data["output"]["directory"] = str(out_dir.resolve())
    ext_cfg = _write_yaml(tmp_path / "full_dev.yaml", ext_data)

    # 9-11. plan, conflicts, resources CLI commands (with external config + --repo-root!)
    rc = cli_main(["--repo-root", str(REPO_ROOT), "plan", "--config", str(ext_cfg)])
    assert rc == 0
    plan_json = json.loads(capsys.readouterr().out)
    assert plan_json["conflict_count"] >= 1
    assert plan_json["resolved_conflicts"] == plan_json["conflict_count"]

    rc = cli_main(["--repo-root", str(REPO_ROOT), "conflicts", "--config", str(ext_cfg)])
    assert rc == 0
    conf_json = json.loads(capsys.readouterr().out)
    assert conf_json["conflict_count"] == plan_json["conflict_count"]

    rc = cli_main(["--repo-root", str(REPO_ROOT), "resources", "--config", str(ext_cfg)])
    assert rc == 0
    res_json = json.loads(capsys.readouterr().out)
    alloc_vas = {a["resource_id"]: int(a["metadata"]["va"], 16) for a in res_json["allocations"]}
    assert alloc_vas["spaf.core"] == 0x40A32000
    assert alloc_vas["spaf.arena"] == 0x40A33000
    assert alloc_vas["integration.text_chain"] == 0x40A35000
    assert alloc_vas["integration.nraw"] == 0x40A36000
    assert alloc_vas["integration.liveguard"] == 0x40A37000
    assert alloc_vas["native.spaf_defaults"] == 0x40A38000
    assert alloc_vas["integration.cwburst.shim_a"] == 0x40A38200

    # 12a. build --dry-run (writes ZERO files)
    dry_dir = tmp_path / "dry-run-out"
    dry_data = _raw_v2_config()
    dry_data["firmware"]["input"] = str(STOCK_PKG.resolve())
    dry_data["output"]["directory"] = str(dry_dir.resolve())
    dry_cfg = _write_yaml(tmp_path / "dry.yaml", dry_data)
    rc = cli_main(["--repo-root", str(REPO_ROOT), "build", "--config", str(dry_cfg), "--dry-run"])
    assert rc == 0
    dry_manifest = json.loads(capsys.readouterr().out)
    assert dry_manifest["build"]["status"] == "DRY_RUN_PARTIALLY_VERIFIED"
    assert not dry_dir.exists()

    # 12b. Full real build via build_firmware() -> BIT-EXACT match vs Golden Baseline 0xF9CAEA98!
    cfg = load_build_config(ext_cfg, repo_root=REPO_ROOT)
    res = build_firmware(cfg)
    assert res.output_image is not None
    assert res.build_id == EXPECTED_FULL_BUILD_ID
    main_sha = hashlib.sha256(res.output_image).hexdigest()
    assert main_sha == EXPECTED_FULL_MAIN_SHA256
    assert res.manifest is not None
    assert res.manifest.status == "PARTIALLY_VERIFIED"  # NEVER VERIFIED while V4/V5 NOT_TESTED
    assert res.manifest.validation["v0"] == "VERIFIED"
    assert res.manifest.validation["v1"] == "VERIFIED"
    assert res.manifest.validation["v2"] == "VERIFIED"
    assert res.manifest.validation["v4"] == "NOT_TESTED"
    assert res.manifest.validation["v5"] == "NOT_TESTED"
    assert res.manifest.output_package_sha256 == EXPECTED_FULL_PKG_SHA256
    assert (out_dir / "Z_8_AIO_0501p1.bin").is_file()
    assert hashlib.sha256((out_dir / "Z_8_AIO_0501p1.bin").read_bytes()).hexdigest() == EXPECTED_FULL_PKG_SHA256
    if GOLDEN_DEFAULT_MAIN.is_file():
        assert res.output_image == GOLDEN_DEFAULT_MAIN.read_bytes()

    # 13-15. manifest show, provenance (--offset 0x1ce130), audit, validate on real output dir
    rc = cli_main(["--repo-root", str(REPO_ROOT), "manifest", "show", str(out_dir)])
    assert rc == 0
    m_json = json.loads(capsys.readouterr().out)
    assert m_json["schema"] == "modfusion-build/v2"
    assert m_json["build"]["status"] == "PARTIALLY_VERIFIED"
    assert m_json["output"]["main_sha256"] == EXPECTED_FULL_MAIN_SHA256

    rc = cli_main(
        ["--repo-root", str(REPO_ROOT), "provenance", str(out_dir), "--offset", "0x1ce130"]
    )
    assert rc == 0
    prov_trace = json.loads(capsys.readouterr().out)
    assert prov_trace["offset"] == "0x1ce130"
    assert len(prov_trace["hits"]) >= 1
    assert any(h["feature_id"] == "integration.text_resolver_chain" for h in prov_trace["hits"])
    assert len(prov_trace["embedded_capabilities"]) == 4

    rc = cli_main(["--repo-root", str(REPO_ROOT), "audit", str(out_dir)])
    assert rc == 0
    aud_json = json.loads(capsys.readouterr().out)
    assert aud_json["overall_passed"] is True
    assert aud_json["on_disk_integrity_passed"] is True

    rc = cli_main(["--repo-root", str(REPO_ROOT), "validate", str(out_dir), "--profile", "dev"])
    assert rc == 0
    val_dev = json.loads(capsys.readouterr().out)
    assert val_dev["overall_passed"] is True

    # Validate under `release` fails closed because models.subject_detection is PERMISSION_REQUIRED
    rc = cli_main(["--repo-root", str(REPO_ROOT), "validate", str(out_dir), "--profile", "release"])
    assert rc == 1
    val_rel = json.loads(capsys.readouterr().out)
    assert val_rel["overall_passed"] is False
    assert any("models.subject_detection" in e for e in val_rel["gate_errors"])

    # Tampering 1 byte of main.main MUST fail both validate and audit (proves real on-disk re-hashing!)
    tampered_dir = tmp_path / "tampered-out"
    shutil.copytree(out_dir, tampered_dir)
    main_buf = bytearray((tampered_dir / "main.main").read_bytes())
    main_buf[0x100] ^= 0x01
    (tampered_dir / "main.main").write_bytes(main_buf)

    rc = cli_main(["--repo-root", str(REPO_ROOT), "validate", str(tampered_dir), "--profile", "dev"])
    assert rc == 1
    tampered_val = json.loads(capsys.readouterr().out)
    assert tampered_val["on_disk_integrity_passed"] is False

    rc = cli_main(["--repo-root", str(REPO_ROOT), "audit", str(tampered_dir)])
    assert rc == 1
    tampered_aud = json.loads(capsys.readouterr().out)
    assert tampered_aud["on_disk_integrity_passed"] is False


@pytest.mark.skipif(
    not STOCK_PKG.is_file(),
    reason="Real Nikon Z8 C 3.11 stock package Z_8_0311.bin not present locally",
)
def test_e2e_bit_exact_nomodels_release_gate_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = _raw_v2_config()
    data["firmware"]["input"] = str(STOCK_PKG.resolve())
    data["features"]["enabled"] = [
        f for f in data["features"]["enabled"] if f != "models.subject_detection"
    ]
    data["features"]["options"].pop("models.subject_detection", None)
    data["validation"]["profile"] = "release"
    out_dir = tmp_path / "nomodels-release"
    data["output"]["directory"] = str(out_dir.resolve())
    cfg_path = _write_yaml(tmp_path / "nomodels_release.yaml", data)

    cfg = load_build_config(cfg_path, repo_root=REPO_ROOT)
    res = build_firmware(cfg)

    assert res.output_image is not None
    assert res.build_id == EXPECTED_NOMODELS_BUILD_ID
    assert hashlib.sha256(res.output_image).hexdigest() == EXPECTED_NOMODELS_MAIN_SHA256
    if GOLDEN_NOMODELS_MAIN.is_file():
        assert res.output_image == GOLDEN_NOMODELS_MAIN.read_bytes()

    assert res.manifest is not None
    assert res.manifest.status == "PARTIALLY_VERIFIED"
    assert res.manifest.gate.release_allowed is True
    assert res.manifest.gate.license_status == "CLEAR"
    assert res.manifest.gate.redistribution_status == "ALLOWED"

    # CLI validate under --profile release exits 0 on model-free release artifacts
    rc = cli_main(["--repo-root", str(REPO_ROOT), "validate", str(out_dir), "--profile", "release"])
    assert rc == 0
    val_json = json.loads(capsys.readouterr().out)
    assert val_json["overall_passed"] is True


@pytest.mark.skipif(
    not STOCK_PKG.is_file(),
    reason="Real Nikon Z8 C 3.11 stock package Z_8_0311.bin not present locally",
)
def test_e2e_models_blocked_under_release_profile_writes_zero_files(tmp_path: Path) -> None:
    data = _raw_v2_config()
    data["firmware"]["input"] = str(STOCK_PKG.resolve())
    data["validation"]["profile"] = "release"
    blocked_dir = tmp_path / "blocked-release-out"
    data["output"]["directory"] = str(blocked_dir.resolve())
    cfg_path = _write_yaml(tmp_path / "blocked_release.yaml", data)

    cfg = load_build_config(cfg_path, repo_root=REPO_ROOT)
    with pytest.raises(ReleaseGateError, match="models.subject_detection"):
        build_firmware(cfg)

    # Blocking release gate MUST write ZERO files to output.directory
    assert not blocked_dir.exists()


def test_incompatible_config_fails_closed_before_build_stages(tmp_path: Path) -> None:
    data = _raw_v2_config()
    data["firmware"]["input"] = str(STOCK_PKG.resolve())
    data["integration"]["mode"] = "disabled"
    data["output"]["directory"] = str((tmp_path / "incompat-out").resolve())
    cfg_path = _write_yaml(tmp_path / "incompat.yaml", data)

    cfg = load_build_config(cfg_path, repo_root=REPO_ROOT)
    with pytest.raises(CompatibilityError, match="INCOMPATIBLE"):
        build_firmware(cfg)
    assert not (tmp_path / "incompat-out").exists()
