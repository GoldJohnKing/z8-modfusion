"""Machine-readable Compatibility Matrix loader and data models (Master Prompt §3.10)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..capability.models import CapabilityResolution
from ..capability.registry import CapabilityRegistry
from ..core.artifacts import CompatibilityStatus

_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "policies" / "compatibility.yaml"
_SUPPORTED_SCHEMA = "modfusion-compatibility/v2"
_RULE_CORE_KEYS = frozenset({"rule_id", "kind", "on_violation", "message", "combination_id"})


def _as_str_tuple(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        return (raw,)
    return tuple(str(item) for item in raw)


def _parse_compat_status(raw: Any, context: str) -> CompatibilityStatus:
    if isinstance(raw, CompatibilityStatus):
        return raw
    try:
        return CompatibilityStatus(str(raw))
    except ValueError as exc:
        valid = [s.value for s in CompatibilityStatus]
        raise ValueError(
            f"invalid CompatibilityStatus {raw!r} in {context}; canonical values: {valid}"
        ) from exc


@dataclass(frozen=True)
class ProfilePolicySpec:
    """Declarative firmware profile metadata declared in compatibility policy."""

    profile_id: str
    role: str = "stock_input"
    parent_profile: str | None = None
    produced_by_feature: str | None = None
    boot_copy_end: str | None = None
    capabilities: frozenset[str] = frozenset()
    embedded_capabilities: tuple[str, ...] = ()
    notes: str = ""

    @classmethod
    def from_dict(cls, profile_id: str, data: Mapping[str, Any]) -> ProfilePolicySpec:
        return cls(
            profile_id=str(profile_id),
            role=str(data.get("role", "stock_input")),
            parent_profile=(
                str(data["parent_profile"]) if data.get("parent_profile") else None
            ),
            produced_by_feature=(
                str(data["produced_by_feature"]) if data.get("produced_by_feature") else None
            ),
            boot_copy_end=str(data["boot_copy_end"]) if data.get("boot_copy_end") else None,
            capabilities=frozenset(_as_str_tuple(data.get("capabilities"))),
            embedded_capabilities=_as_str_tuple(data.get("embedded_capabilities")),
            notes=str(data.get("notes", "")),
        )


@dataclass(frozen=True)
class CombinationSpec:
    """Declarative compatibility matrix entry for a firmware + upstream + feature combination."""

    combination_id: str
    input_profile: str
    status: CompatibilityStatus
    base_profile: str | None = None
    upstreams: dict[str, str] = field(default_factory=dict)
    features: tuple[str, ...] = ()
    embedded_capabilities: tuple[str, ...] = ()
    required_integrations: tuple[str, ...] = ()
    build_id: str | None = None
    evidence: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    notes: str = ""
    match_mode: str = "exact"
    allow_implicit_embedded: bool = False

    def __post_init__(self) -> None:
        if not self.combination_id:
            raise ValueError("combination_id must be a non-empty string")
        if not self.input_profile:
            raise ValueError(f"input_profile must be non-empty for {self.combination_id!r}")
        st = _parse_compat_status(self.status, f"combination {self.combination_id!r}")
        object.__setattr__(self, "status", st)
        object.__setattr__(
            self,
            "upstreams",
            {str(k): str(v).strip() for k, v in (self.upstreams or {}).items()},
        )
        object.__setattr__(self, "features", _as_str_tuple(self.features))
        object.__setattr__(
            self, "embedded_capabilities", _as_str_tuple(self.embedded_capabilities)
        )
        object.__setattr__(
            self, "required_integrations", _as_str_tuple(self.required_integrations)
        )
        object.__setattr__(self, "evidence", _as_str_tuple(self.evidence))
        object.__setattr__(self, "warnings", _as_str_tuple(self.warnings))
        object.__setattr__(self, "match_mode", str(self.match_mode or "exact"))
        object.__setattr__(self, "allow_implicit_embedded", bool(self.allow_implicit_embedded))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CombinationSpec:
        cid = str(data["combination_id"])
        return cls(
            combination_id=cid,
            input_profile=str(data["input_profile"]),
            base_profile=str(data["base_profile"]) if data.get("base_profile") else None,
            status=_parse_compat_status(data["status"], f"combination {cid!r}"),
            upstreams={
                str(k): str(v).strip() for k, v in (data.get("upstreams") or {}).items()
            },
            features=_as_str_tuple(data.get("features")),
            embedded_capabilities=_as_str_tuple(data.get("embedded_capabilities")),
            required_integrations=_as_str_tuple(data.get("required_integrations")),
            build_id=str(data["build_id"]) if data.get("build_id") is not None else None,
            evidence=_as_str_tuple(data.get("evidence")),
            warnings=_as_str_tuple(data.get("warnings")),
            notes=str(data.get("notes", "")),
            match_mode=str(data.get("match_mode", "exact")),
            allow_implicit_embedded=bool(data.get("allow_implicit_embedded", False)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "combination_id": self.combination_id,
            "input_profile": self.input_profile,
            "base_profile": self.base_profile,
            "status": self.status.value,
            "match_mode": self.match_mode,
            "allow_implicit_embedded": self.allow_implicit_embedded,
            "build_id": self.build_id,
            "upstreams": dict(self.upstreams),
            "features": list(self.features),
            "embedded_capabilities": list(self.embedded_capabilities),
            "required_integrations": list(self.required_integrations),
            "evidence": list(self.evidence),
            "warnings": list(self.warnings),
            "notes": self.notes,
        }


@dataclass(frozen=True)
class CompatibilityRule:
    """Declarative compatibility invariant rule loaded from policies/compatibility.yaml."""

    rule_id: str
    kind: str
    on_violation: CompatibilityStatus
    message: str
    combination_id: str | None = None
    params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        st = _parse_compat_status(self.on_violation, f"rule {self.rule_id!r}")
        object.__setattr__(self, "on_violation", st)
        object.__setattr__(self, "params", dict(self.params or {}))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CompatibilityRule:
        rid = str(data["rule_id"])
        params = {str(k): v for k, v in data.items() if k not in _RULE_CORE_KEYS}
        return cls(
            rule_id=rid,
            kind=str(data["kind"]),
            on_violation=_parse_compat_status(data["on_violation"], f"rule {rid!r}"),
            message=str(data.get("message", "")),
            combination_id=(
                str(data["combination_id"]) if data.get("combination_id") else None
            ),
            params=params,
        )

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "rule_id": self.rule_id,
            "kind": self.kind,
            "on_violation": self.on_violation.value,
            "combination_id": self.combination_id,
            "message": self.message,
        }
        out.update(self.params)
        return out


@dataclass(frozen=True)
class CompatibilityAssessment:
    """Structured result of evaluating a configuration against the compatibility matrix."""

    status: CompatibilityStatus
    combination_id: str | None = None
    reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    capability_resolutions: dict[str, CapabilityResolution] = field(default_factory=dict)
    required_integrations: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    release_eligible: bool = False

    def __post_init__(self) -> None:
        st = _parse_compat_status(self.status, "CompatibilityAssessment")
        object.__setattr__(self, "status", st)
        object.__setattr__(self, "reasons", _as_str_tuple(self.reasons))
        object.__setattr__(self, "warnings", _as_str_tuple(self.warnings))
        object.__setattr__(
            self, "required_integrations", _as_str_tuple(self.required_integrations)
        )
        object.__setattr__(self, "evidence", _as_str_tuple(self.evidence))
        object.__setattr__(self, "release_eligible", bool(self.release_eligible))

    @property
    def is_compatible(self) -> bool:
        return self.status in (
            CompatibilityStatus.VERIFIED,
            CompatibilityStatus.PARTIALLY_VERIFIED,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "combination_id": self.combination_id,
            "release_eligible": self.release_eligible,
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "required_integrations": list(self.required_integrations),
            "evidence": list(self.evidence),
            "capability_resolutions": {
                k: v.to_dict() for k, v in sorted(self.capability_resolutions.items())
            },
        }


class CompatibilityMatrix:
    """Validated machine-readable Compatibility Matrix (`modfusion-compatibility/v2`)."""

    def __init__(
        self,
        *,
        schema: str,
        profiles: Mapping[str, ProfilePolicySpec],
        pinned_upstreams: Mapping[str, Mapping[str, Any]],
        combinations: Mapping[str, CombinationSpec],
        rules: tuple[CompatibilityRule, ...],
        capability_catalog_raw: tuple[dict[str, Any], ...] = (),
        option_domains: Mapping[str, Mapping[str, tuple[str, ...]]] | None = None,
        option_defaults: Mapping[str, Mapping[str, str]] | None = None,
        source_path: Path | None = None,
    ) -> None:
        if schema != _SUPPORTED_SCHEMA:
            raise ValueError(
                f"unsupported compatibility matrix schema {schema!r}; expected {_SUPPORTED_SCHEMA!r}"
            )
        self.schema = schema
        self.profiles: dict[str, ProfilePolicySpec] = dict(profiles)
        self.pinned_upstreams: dict[str, dict[str, Any]] = {
            str(k): dict(v) for k, v in pinned_upstreams.items()
        }
        self.combinations: dict[str, CombinationSpec] = dict(combinations)
        self.rules: tuple[CompatibilityRule, ...] = tuple(rules)
        self.capability_catalog_raw: tuple[dict[str, Any], ...] = tuple(
            dict(item) for item in capability_catalog_raw
        )
        self.option_domains: dict[str, dict[str, tuple[str, ...]]] = {
            str(fid): {str(k): tuple(str(x) for x in vals) for k, vals in opts.items()}
            for fid, opts in (option_domains or {}).items()
        }
        self.option_defaults: dict[str, dict[str, str]] = {
            str(fid): {str(k): str(v) for k, v in opts.items()}
            for fid, opts in (option_defaults or {}).items()
        }
        self.source_path = source_path

    @property
    def known_profiles(self) -> tuple[str, ...]:
        return tuple(sorted(self.profiles))

    @property
    def stock_input_profiles(self) -> tuple[str, ...]:
        return tuple(
            sorted(pid for pid, spec in self.profiles.items() if spec.role == "stock_input")
        )

    @classmethod
    def from_dict(
        cls,
        raw: Mapping[str, Any],
        *,
        source_path: Path | None = None,
    ) -> CompatibilityMatrix:
        if not isinstance(raw, Mapping):
            raise TypeError("compatibility matrix document must be a mapping")
        schema = str(raw.get("schema", ""))
        if schema != _SUPPORTED_SCHEMA:
            raise ValueError(
                f"unsupported compatibility matrix schema {schema!r}; expected {_SUPPORTED_SCHEMA!r}"
            )

        profiles: dict[str, ProfilePolicySpec] = {}
        for pid, pdata in (raw.get("profiles") or {}).items():
            profiles[str(pid)] = ProfilePolicySpec.from_dict(str(pid), pdata or {})

        pinned_upstreams: dict[str, dict[str, Any]] = {}
        for uid, udata in (raw.get("pinned_upstreams") or {}).items():
            if not isinstance(udata, Mapping) or not udata.get("revision"):
                raise ValueError(f"pinned upstream {uid!r} must declare a non-empty revision")
            entry = dict(udata)
            entry["revision"] = str(entry["revision"]).strip()
            pinned_upstreams[str(uid)] = entry

        combinations: dict[str, CombinationSpec] = {}
        for item in raw.get("combinations") or []:
            spec = CombinationSpec.from_dict(item)
            if spec.combination_id in combinations:
                raise ValueError(f"duplicate combination_id {spec.combination_id!r}")
            combinations[spec.combination_id] = spec

        rules = tuple(CompatibilityRule.from_dict(r) for r in (raw.get("rules") or []))
        catalog_raw = tuple(dict(c) for c in (raw.get("capability_catalog") or []))

        option_domains: dict[str, dict[str, tuple[str, ...]]] = {}
        for fid, opts in (raw.get("option_domains") or {}).items():
            option_domains[str(fid)] = {
                str(k): tuple(str(v) for v in vals) for k, vals in (opts or {}).items()
            }

        option_defaults: dict[str, dict[str, str]] = {}
        for fid, opts in (raw.get("option_defaults") or {}).items():
            option_defaults[str(fid)] = {str(k): str(v) for k, v in (opts or {}).items()}

        return cls(
            schema=schema,
            profiles=profiles,
            pinned_upstreams=pinned_upstreams,
            combinations=combinations,
            rules=rules,
            capability_catalog_raw=catalog_raw,
            option_domains=option_domains,
            option_defaults=option_defaults,
            source_path=source_path,
        )

    @classmethod
    def from_yaml(cls, path: Path) -> CompatibilityMatrix:
        p = Path(path).resolve()
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TypeError(f"invalid compatibility YAML: {p}")
        return cls.from_dict(raw, source_path=p)

    def build_capability_registry(self) -> CapabilityRegistry:
        reg = CapabilityRegistry()
        if self.capability_catalog_raw:
            reg.load_from_dicts(self.capability_catalog_raw)
        return reg

    def get_combination(self, combination_id: str) -> CombinationSpec:
        if combination_id not in self.combinations:
            raise KeyError(
                f"unknown combination_id {combination_id!r}; known: {list(self.combinations)}"
            )
        return self.combinations[combination_id]

    def list_combinations(self) -> list[CombinationSpec]:
        return list(self.combinations.values())

    def query_by_profile(self, profile_id: str) -> list[CombinationSpec]:
        return [
            c
            for c in self.combinations.values()
            if c.input_profile == profile_id or c.base_profile == profile_id
        ]

    def query_by_upstream(
        self,
        upstream_id: str,
        revision: str | None = None,
    ) -> list[CombinationSpec]:
        out: list[CombinationSpec] = []
        for combo in self.combinations.values():
            if upstream_id not in combo.upstreams:
                continue
            if revision is not None and combo.upstreams[upstream_id] != revision:
                continue
            out.append(combo)
        return out

    def query_by_feature(self, feature_id: str) -> list[CombinationSpec]:
        return [
            c
            for c in self.combinations.values()
            if feature_id in c.features or feature_id in c.embedded_capabilities
        ]

    def query(
        self,
        *,
        profile: str | None = None,
        upstream: str | None = None,
        revision: str | None = None,
        feature: str | None = None,
        status: CompatibilityStatus | None = None,
    ) -> list[CombinationSpec]:
        results = self.list_combinations()
        if profile is not None:
            results = [
                c for c in results if c.input_profile == profile or c.base_profile == profile
            ]
        if upstream is not None:
            results = [
                c
                for c in results
                if upstream in c.upstreams
                and (revision is None or c.upstreams[upstream] == revision)
            ]
        if feature is not None:
            results = [
                c
                for c in results
                if feature in c.features or feature in c.embedded_capabilities
            ]
        if status is not None:
            st = _parse_compat_status(status, "query")
            results = [c for c in results if c.status == st]
        return results


def default_z8_compatibility_matrix(policy_path: Path | None = None) -> CompatibilityMatrix:
    """Load the default Z8 compatibility matrix from `policies/compatibility.yaml`."""
    path = Path(policy_path) if policy_path is not None else _DEFAULT_POLICY_PATH
    return CompatibilityMatrix.from_yaml(path)
