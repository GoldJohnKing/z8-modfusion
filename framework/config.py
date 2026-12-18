"""Loader for unified declarative build config `modfusion.yaml` (Spec 14.1)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .core.context import (
    BuildConfig,
    FeatureSelectionConfig,
    ReleaseConfig,
    ValidationConfig,
)


def load_build_config(path: Path, *, dry_run: bool = False) -> BuildConfig:
    """Parse a `modfusion-config/v1` YAML file into a BuildConfig."""
    p = Path(path).resolve()
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError(f"invalid modfusion config YAML: {p}")
    schema = str(raw.get("schema", ""))
    if not schema.startswith("modfusion-config/"):
        raise ValueError(f"unsupported config schema {schema!r} in {p}")

    fw = raw.get("firmware") or {}
    input_path = Path(str(fw["input"]))
    if not input_path.is_absolute():
        input_path = (p.parent / input_path).resolve()

    features: dict[str, FeatureSelectionConfig] = {}
    for fid, fcfg in (raw.get("features") or {}).items():
        if isinstance(fcfg, bool):
            features[str(fid)] = FeatureSelectionConfig(feature_id=str(fid), enabled=fcfg)
        elif isinstance(fcfg, dict):
            features[str(fid)] = FeatureSelectionConfig(
                feature_id=str(fid),
                enabled=bool(fcfg.get("enabled", True)),
                options=dict(fcfg.get("options") or {}),
            )
        else:
            raise TypeError(f"invalid feature config for {fid!r}: {fcfg!r}")

    val_raw = raw.get("validation") or {}
    val_cfg = ValidationConfig(
        profile=str(val_raw.get("profile", "release")),
        emulator=bool(val_raw.get("emulator", False)),
        device=bool(val_raw.get("device", False)),
    )

    rel_raw = raw.get("release") or {}
    out_path = Path(str(rel_raw.get("output", "./build/next")))
    if not out_path.is_absolute():
        out_path = (p.parent / out_path).resolve()
    rel_cfg = ReleaseConfig(
        output=out_path,
        include_report=bool(rel_raw.get("include_report", True)),
        firmware_version=str(rel_raw.get("firmware_version", "05.01.p1")),
        allow_unverified_release=bool(rel_raw.get("allow_unverified_release", False)),
    )

    return BuildConfig(
        firmware_input=input_path,
        profile=str(fw.get("profile", "auto")),
        features=features,
        validation=val_cfg,
        release=rel_cfg,
        schema=schema,
        dry_run=dry_run,
        repo_root=p.parent,
    )


def dump_build_config(config: BuildConfig) -> str:
    data: dict[str, Any] = {
        "schema": config.schema,
        "firmware": {
            "input": str(config.firmware_input),
            "profile": config.profile,
        },
        "features": {
            fid: {
                "enabled": fc.enabled,
                **({"options": fc.options} if fc.options else {}),
            }
            for fid, fc in config.features.items()
        },
        "validation": {
            "profile": config.validation.profile,
            "emulator": config.validation.emulator,
            "device": config.validation.device,
        },
        "release": {
            "output": str(config.release.output),
            "include_report": config.release.include_report,
            "firmware_version": config.release.firmware_version,
        },
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
