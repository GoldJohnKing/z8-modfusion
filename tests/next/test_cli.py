"""CLI integration tests covering all commands from Spec Section 14.2."""

from __future__ import annotations

import json
from pathlib import Path

from framework.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_cli_firmware_feature_compatibility_and_plan_commands(capsys):
    # firmware inspect
    rc = cli_main(["--repo-root", str(REPO_ROOT), "firmware", "inspect", "nikon-z8-c3.11-fenestra-r32"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["profile"]["profile_id"] == "nikon-z8-c3.11-fenestra-r32"
    assert out["knowledge_base"]["symbol_count"] >= 20

    # feature list
    rc = cli_main(["--repo-root", str(REPO_ROOT), "feature", "list"])
    assert rc == 0
    feats = json.loads(capsys.readouterr().out)
    assert {f["feature"]["id"] for f in feats} >= {"fenestra", "spaf", "card-wav", "extbank", "nfp", "models", "identity"}

    # compatibility card-wav
    rc = cli_main(["--repo-root", str(REPO_ROOT), "compatibility", "card-wav"])
    assert rc == 0
    comp = json.loads(capsys.readouterr().out)
    assert any(e["status"] == "SUPPORTED" and e["profile"] == "nikon-z8-c3.11-fenestra-r32" for e in comp)

    # plan --config modfusion.yaml
    cfg_path = str(REPO_ROOT / "modfusion.yaml")
    rc = cli_main(["--repo-root", str(REPO_ROOT), "plan", "--config", cfg_path])
    assert rc == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["schema"] == "modfusion-plan/v1"
    assert plan["conflict_count"] >= 1
    assert plan["resolved_conflicts"] == plan["conflict_count"]

    # plan conflicts
    rc = cli_main(["--repo-root", str(REPO_ROOT), "plan", "conflicts", "--config", cfg_path])
    assert rc == 0
    cview = json.loads(capsys.readouterr().out)
    assert cview["conflict_count"] >= 1

    # plan resources
    rc = cli_main(["--repo-root", str(REPO_ROOT), "plan", "resources", "--config", cfg_path])
    assert rc == 0
    rview = json.loads(capsys.readouterr().out)
    assert len(rview["hook_chains"]) >= 1
    assert len(rview["id_allocations"]) >= 2


def test_cli_firmware_identify_unknown_returns_nonzero(tmp_path, capsys):
    dummy = tmp_path / "unknown.bin"
    dummy.write_bytes(b"unknown firmware content")
    rc = cli_main(["--repo-root", str(REPO_ROOT), "firmware", "identify", str(dummy)])
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["matches"] == []
