"""Strict loader and serializer for declarative build config `modfusion.yaml` (`modfusion-config/v2`)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from .core.context import (
    BuildConfig,
    OutputConfig,
    UpstreamSelection,
    ValidationConfig,
)

CONFIG_SCHEMA_V2 = "modfusion-config/v2"

_SHA1_40_RE = re.compile(r"^[0-9a-fA-F]{40}$", re.ASCII)
_SHA256_64_RE = re.compile(r"^[0-9a-fA-F]{64}$", re.ASCII)

_ALLOWED_TOP_KEYS = frozenset(
    {
        "schema",
        "firmware",
        "upstreams",
        "features",
        "integration",
        "conflicts",
        "validation",
        "output",
    }
)
_ALLOWED_FIRMWARE_KEYS = frozenset({"profile", "input"})
_ALLOWED_UPSTREAM_ENTRY_KEYS = frozenset({"revision", "release", "asset_sha256"})
_ALLOWED_FEATURES_KEYS = frozenset({"enabled", "options"})
_ALLOWED_INTEGRATION_KEYS = frozenset({"mode"})
_ALLOWED_CONFLICTS_KEYS = frozenset({"overrides"})
_ALLOWED_VALIDATION_KEYS = frozenset(
    {"level", "profile", "run_qemu_smoke", "emulator", "device"}
)
_ALLOWED_OUTPUT_KEYS = frozenset(
    {"directory", "include_report", "allow_unverified_release", "firmware_version"}
)

_ALLOWED_INTEGRATION_MODES = frozenset({"auto", "explicit", "strict", "manual", "disabled"})
_ALLOWED_VALIDATION_LEVELS = frozenset({"strict", "standard", "minimal"})

# Config files MUST stay high-level and declarative; raw addresses/offsets are forbidden (Spec §6.1).
_FORBIDDEN_ADDRESS_KEYS = frozenset(
    {
        "address",
        "addresses",
        "offset",
        "offsets",
        "va",
        "va_start",
        "va_end",
        "main_va",
        "ram_va",
        "file_offset",
        "preferred_va",
        "patch_address",
        "hook_address",
        "code_cave",
        "cave_address",
        "allocated_va",
        "slot_va",
        "target_offset",
        "target_address",
        "target_va",
    }
)


class ConfigValidationError(ValueError):
    """Raised when `modfusion.yaml` violates the strict `modfusion-config/v2` schema."""


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_repo_root(config_path: Path, repo_root: Path | None) -> Path:
    if repo_root is not None:
        return Path(repo_root).resolve()
    parent = config_path.parent
    if (parent / "upstreams").is_dir() and (parent / "policies").is_dir():
        return parent.resolve()
    return _default_repo_root()


def _check_no_address_fields(obj: Any, path_prefix: str = "") -> None:
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            ks = str(k)
            full_key = f"{path_prefix}.{ks}" if path_prefix else ks
            if ks.strip().lower() in _FORBIDDEN_ADDRESS_KEYS:
                raise ConfigValidationError(
                    f"forbidden low-level address/offset field {full_key!r} in modfusion.yaml "
                    "(addresses belong in Firmware Knowledge Base, never in build config)"
                )
            _check_no_address_fields(v, full_key)
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _check_no_address_fields(item, f"{path_prefix}[{idx}]")


def _require_mapping(val: Any, label: str) -> dict[str, Any]:
    if not isinstance(val, dict):
        raise ConfigValidationError(
            f"{label} must be a YAML mapping, got {type(val).__name__}"
        )
    return val


def _check_allowed_keys(mapping: Mapping[str, Any], allowed: frozenset[str], label: str) -> None:
    unknown = sorted(str(k) for k in mapping if str(k) not in allowed)
    if unknown:
        raise ConfigValidationError(
            f"unknown key(s) in {label}: {unknown} (allowed: {sorted(allowed)})"
        )


def _require_non_empty_str(val: Any, label: str) -> str:
    if not isinstance(val, str) or not val.strip():
        raise ConfigValidationError(f"{label} must be a non-empty string, got {val!r}")
    return val.strip()


def _require_bool(val: Any, label: str) -> bool:
    if not isinstance(val, bool):
        raise ConfigValidationError(f"{label} must be a boolean, got {val!r}")
    return val


def _extract_firmware_version(
    output_raw: Mapping[str, Any], feature_options: Mapping[str, Mapping[str, Any]]
) -> str:
    if "firmware_version" in output_raw and output_raw["firmware_version"] is not None:
        return _require_non_empty_str(output_raw["firmware_version"], "output.firmware_version")
    for opts in feature_options.values():
        if "firmware_version" in opts and opts["firmware_version"] is not None:
            return _require_non_empty_str(opts["firmware_version"], "features.options.*.firmware_version")
    return "05.01.p1"


def load_build_config(
    path: Path,
    *,
    dry_run: bool = False,
    repo_root: Path | None = None,
) -> BuildConfig:
    """Strictly parse and validate a `modfusion-config/v2` YAML file into a BuildConfig."""
    p = Path(path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"modfusion config not found: {p}")

    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ConfigValidationError(f"invalid modfusion config YAML (expected mapping): {p}")

    _check_no_address_fields(raw)
    _check_allowed_keys(raw, _ALLOWED_TOP_KEYS, "top-level config")

    schema = raw.get("schema")
    if schema != CONFIG_SCHEMA_V2:
        raise ConfigValidationError(
            f"unsupported config schema {schema!r} in {p} (expected {CONFIG_SCHEMA_V2!r})"
        )

    resolved_repo_root = _resolve_repo_root(p, repo_root)

    # 1. firmware (required: profile + input)
    if "firmware" not in raw:
        raise ConfigValidationError(f"missing required section 'firmware' in {p}")
    fw = _require_mapping(raw["firmware"], "firmware")
    _check_allowed_keys(fw, _ALLOWED_FIRMWARE_KEYS, "firmware")
    if "profile" not in fw:
        raise ConfigValidationError("missing required key 'firmware.profile'")
    if "input" not in fw:
        raise ConfigValidationError("missing required key 'firmware.input'")

    profile_id = _require_non_empty_str(fw["profile"], "firmware.profile")
    raw_input = _require_non_empty_str(fw["input"], "firmware.input")
    input_path = Path(raw_input)
    if input_path.is_absolute():
        input_path = input_path.resolve()
    else:
        cand_cfg = (p.parent / input_path).resolve()
        cand_repo = (resolved_repo_root / input_path).resolve()
        input_path = cand_cfg if cand_cfg.exists() else (cand_repo if cand_repo.exists() else cand_cfg)

    # 2. upstreams (optional mapping of upstream_id -> {revision, release?, asset_sha256?})
    upstreams: dict[str, UpstreamSelection] = {}
    if "upstreams" in raw and raw["upstreams"] is not None:
        up_raw = _require_mapping(raw["upstreams"], "upstreams")
        for uid, ucfg in up_raw.items():
            uid_s = _require_non_empty_str(uid, "upstreams.<id>")
            uentry = _require_mapping(ucfg, f"upstreams.{uid_s}")
            _check_allowed_keys(uentry, _ALLOWED_UPSTREAM_ENTRY_KEYS, f"upstreams.{uid_s}")
            if "revision" not in uentry:
                raise ConfigValidationError(f"upstreams.{uid_s} missing required key 'revision'")
            rev = _require_non_empty_str(uentry["revision"], f"upstreams.{uid_s}.revision")
            if not _SHA1_40_RE.fullmatch(rev):
                raise ConfigValidationError(
                    f"upstreams.{uid_s}.revision must be a 40-char hex git commit SHA, got {rev!r}"
                )
            rel_val = uentry.get("release")
            rel_str = (
                _require_non_empty_str(rel_val, f"upstreams.{uid_s}.release")
                if rel_val is not None
                else None
            )
            asset_sha = uentry.get("asset_sha256")
            asset_sha_str: str | None = None
            if asset_sha is not None:
                asset_sha_str = _require_non_empty_str(
                    asset_sha, f"upstreams.{uid_s}.asset_sha256"
                ).lower()
                if not _SHA256_64_RE.fullmatch(asset_sha_str):
                    raise ConfigValidationError(
                        f"upstreams.{uid_s}.asset_sha256 must be a 64-char hex SHA-256, "
                        f"got {asset_sha!r}"
                    )
            upstreams[uid_s] = UpstreamSelection(
                revision=rev.lower(),
                release=rel_str,
                asset_sha256=asset_sha_str,
            )

    # 3. features (required: enabled list + optional options map)
    if "features" not in raw:
        raise ConfigValidationError(f"missing required section 'features' in {p}")
    feat_raw = _require_mapping(raw["features"], "features")
    _check_allowed_keys(feat_raw, _ALLOWED_FEATURES_KEYS, "features")
    if "enabled" not in feat_raw:
        raise ConfigValidationError("missing required key 'features.enabled'")
    enabled_raw = feat_raw["enabled"]
    if not isinstance(enabled_raw, list):
        raise ConfigValidationError(
            f"features.enabled must be a list of feature IDs, got {type(enabled_raw).__name__}"
        )
    features_enabled: list[str] = []
    seen_enabled: set[str] = set()
    for idx, item in enumerate(enabled_raw):
        fid = _require_non_empty_str(item, f"features.enabled[{idx}]")
        if fid in seen_enabled:
            raise ConfigValidationError(f"duplicate feature ID in features.enabled: {fid!r}")
        seen_enabled.add(fid)
        features_enabled.append(fid)

    feature_options: dict[str, dict[str, Any]] = {}
    if "options" in feat_raw and feat_raw["options"] is not None:
        opts_raw = _require_mapping(feat_raw["options"], "features.options")
        for fid, fopts in opts_raw.items():
            fid_s = _require_non_empty_str(fid, "features.options.<feature_id>")
            fopts_map = _require_mapping(fopts, f"features.options.{fid_s}")
            feature_options[fid_s] = {str(k): v for k, v in fopts_map.items()}

    # 4. integration (optional: {mode: auto|explicit|disabled})
    integration_mode = "auto"
    if "integration" in raw and raw["integration"] is not None:
        integ_raw = _require_mapping(raw["integration"], "integration")
        _check_allowed_keys(integ_raw, _ALLOWED_INTEGRATION_KEYS, "integration")
        if "mode" in integ_raw:
            integration_mode = _require_non_empty_str(integ_raw["mode"], "integration.mode")
            if integration_mode not in _ALLOWED_INTEGRATION_MODES:
                raise ConfigValidationError(
                    f"invalid integration.mode {integration_mode!r}; "
                    f"expected one of {sorted(_ALLOWED_INTEGRATION_MODES)}"
                )

    # 5. conflicts (optional: {overrides: {conflict_id: chosen_feature}})
    conflict_overrides: dict[str, str] = {}
    if "conflicts" in raw and raw["conflicts"] is not None:
        conf_raw = _require_mapping(raw["conflicts"], "conflicts")
        _check_allowed_keys(conf_raw, _ALLOWED_CONFLICTS_KEYS, "conflicts")
        if "overrides" in conf_raw and conf_raw["overrides"] is not None:
            ovr_raw = _require_mapping(conf_raw["overrides"], "conflicts.overrides")
            for cid, choice in ovr_raw.items():
                cid_s = _require_non_empty_str(cid, "conflicts.overrides.<conflict_id>")
                conflict_overrides[cid_s] = _require_non_empty_str(
                    choice, f"conflicts.overrides.{cid_s}"
                )

    # 6. validation (optional)
    val_raw: dict[str, Any] = {}
    if "validation" in raw and raw["validation"] is not None:
        val_raw = _require_mapping(raw["validation"], "validation")
        _check_allowed_keys(val_raw, _ALLOWED_VALIDATION_KEYS, "validation")
    val_level = _require_non_empty_str(val_raw.get("level", "strict"), "validation.level")
    if val_level not in _ALLOWED_VALIDATION_LEVELS:
        raise ConfigValidationError(
            f"invalid validation.level {val_level!r}; "
            f"expected one of {sorted(_ALLOWED_VALIDATION_LEVELS)}"
        )
    val_profile = _require_non_empty_str(val_raw.get("profile", "release"), "validation.profile")
    run_qemu_smoke = _require_bool(
        val_raw.get("run_qemu_smoke", False), "validation.run_qemu_smoke"
    )
    emulator_flag = _require_bool(val_raw.get("emulator", run_qemu_smoke), "validation.emulator")
    device_flag = _require_bool(val_raw.get("device", False), "validation.device")
    val_cfg = ValidationConfig(
        level=val_level,
        profile=val_profile,
        run_qemu_smoke=run_qemu_smoke,
        emulator=emulator_flag,
        device=device_flag,
    )

    # 7. output (optional)
    out_raw: dict[str, Any] = {}
    if "output" in raw and raw["output"] is not None:
        out_raw = _require_mapping(raw["output"], "output")
        _check_allowed_keys(out_raw, _ALLOWED_OUTPUT_KEYS, "output")
    raw_out_dir = _require_non_empty_str(out_raw.get("directory", "./build/next"), "output.directory")
    out_dir = Path(raw_out_dir)
    if not out_dir.is_absolute():
        out_dir = (p.parent / out_dir).resolve()
    else:
        out_dir = out_dir.resolve()
    include_report = _require_bool(out_raw.get("include_report", True), "output.include_report")
    allow_unverified = _require_bool(
        out_raw.get("allow_unverified_release", False),
        "output.allow_unverified_release",
    )
    fw_version = _extract_firmware_version(out_raw, feature_options)

    out_cfg = OutputConfig(
        directory=out_dir,
        include_report=include_report,
        allow_unverified_release=allow_unverified,
        firmware_version=fw_version,
    )

    return BuildConfig(
        firmware_input=input_path,
        profile=profile_id,
        upstreams=upstreams,
        features_enabled=tuple(features_enabled),
        feature_options=feature_options,
        integration_mode=integration_mode,
        conflict_overrides=conflict_overrides,
        validation=val_cfg,
        output=out_cfg,
        schema=CONFIG_SCHEMA_V2,
        dry_run=dry_run,
        repo_root=resolved_repo_root,
    )


def dump_build_config(config: BuildConfig) -> str:
    """Serialize a BuildConfig into a canonical `modfusion-config/v2` YAML document."""
    upstreams_dict: dict[str, Any] = {
        uid: sel.to_dict() for uid, sel in config.upstreams.items()
    }
    features_dict: dict[str, Any] = {
        "enabled": list(config.enabled_feature_ids()),
        "options": {
            fid: dict(opts) for fid, opts in config.feature_options.items() if opts
        },
    }
    validation_dict: dict[str, Any] = {
        "level": config.validation.level,
        "profile": config.validation.profile,
        "run_qemu_smoke": config.validation.run_qemu_smoke,
    }
    if config.validation.emulator and not config.validation.run_qemu_smoke:
        validation_dict["emulator"] = True
    if config.validation.device:
        validation_dict["device"] = True

    output_dict: dict[str, Any] = {
        "directory": str(config.output.directory),
        "include_report": config.output.include_report,
        "allow_unverified_release": config.output.allow_unverified_release,
    }
    version_in_opts = any(
        "firmware_version" in opts for opts in config.feature_options.values()
    )
    if config.output.firmware_version and not version_in_opts:
        output_dict["firmware_version"] = config.output.firmware_version

    data: dict[str, Any] = {
        "schema": CONFIG_SCHEMA_V2,
        "firmware": {
            "profile": config.profile,
            "input": str(config.firmware_input),
        },
        "upstreams": upstreams_dict,
        "features": features_dict,
        "integration": {
            "mode": config.integration_mode,
        },
        "conflicts": {
            "overrides": dict(config.conflict_overrides),
        },
        "validation": validation_dict,
        "output": output_dict,
    }
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
