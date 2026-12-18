"""Compatibility Resolver and deterministic pairwise test case generator (Master Prompt §3.10, §7.5)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from ..capability.models import CapabilityResolution, CapabilityResolutionStatus
from ..capability.registry import CapabilityRegistry
from ..core.artifacts import CompatibilityStatus
from ..core.context import BuildConfig, UpstreamSelection
from ..knowledge.profile import (
    FirmwareProfile,
    ProfileIdentificationError,
    ProfileRegistry,
)
from .matrix import CombinationSpec, CompatibilityAssessment, CompatibilityMatrix

_VALID_INTEGRATION_MODES: frozenset[str] = frozenset({"auto", "strict", "manual", "disabled"})

_STATUS_SEVERITY: dict[CompatibilityStatus, int] = {
    CompatibilityStatus.INCOMPATIBLE: 0,
    CompatibilityStatus.UNSUPPORTED: 1,
    CompatibilityStatus.BLOCKED: 2,
    CompatibilityStatus.NOT_TESTED: 3,
    CompatibilityStatus.PARTIALLY_VERIFIED: 4,
    CompatibilityStatus.VERIFIED: 5,
}


def _dedupe_strs(items: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(str(item) for item in items if str(item)))


def _normalize_integration_name(name: str) -> str:
    raw = str(name).strip()
    if raw.startswith("integration."):
        return raw[len("integration.") :]
    return raw


def _normalize_upstreams(
    upstreams: Mapping[str, str | UpstreamSelection] | None,
) -> dict[str, str]:
    if not upstreams:
        return {}
    out: dict[str, str] = {}
    for uid, val in upstreams.items():
        if isinstance(val, UpstreamSelection):
            out[str(uid)] = val.revision.strip()
        else:
            out[str(uid)] = str(val).strip()
    return out


class CompatibilityResolver:
    """Evaluates any firmware, upstream, feature, and integration selection against policy.

    Separates architectural evaluation (always produces a structured `CompatibilityAssessment`
    for any valid or invalid combination without crashing) from release eligibility
    (`release_eligible=True` ONLY when status is `VERIFIED` or `PARTIALLY_VERIFIED` with zero
    adverse findings and zero conflicting duplicate capabilities).
    """

    def __init__(
        self,
        matrix: CompatibilityMatrix,
        capability_registry: CapabilityRegistry | None = None,
        profiles: ProfileRegistry | Mapping[str, FirmwareProfile] | None = None,
    ) -> None:
        self.matrix = matrix
        self.capability_registry = (
            capability_registry
            if capability_registry is not None
            else matrix.build_capability_registry()
        )
        self._profiles = profiles

    def _lookup_profile(
        self,
        profile_id: str,
        explicit_profile: FirmwareProfile | None,
    ) -> FirmwareProfile | None:
        if explicit_profile is not None:
            return explicit_profile
        if self._profiles is None:
            return None
        if isinstance(self._profiles, ProfileRegistry):
            try:
                return self._profiles.get(profile_id)
            except ProfileIdentificationError:
                return None
        return self._profiles.get(profile_id)

    def evaluate_config(
        self,
        config: BuildConfig,
        *,
        firmware_profile: FirmwareProfile | None = None,
        disabled_integrations: Iterable[str] = (),
    ) -> CompatibilityAssessment:
        """Evaluate a declarative `BuildConfig` against the matrix and capability registry."""
        profile_id = config.profile
        if profile_id == "auto" and firmware_profile is not None:
            profile_id = firmware_profile.profile_id
        return self.evaluate(
            input_profile=profile_id,
            upstreams=config.upstreams,
            enabled_features=config.enabled_feature_ids(),
            integration_mode=config.integration_mode,
            disabled_integrations=disabled_integrations,
            feature_options=config.feature_options,
            firmware_profile=firmware_profile,
        )

    def evaluate(
        self,
        input_profile: str | FirmwareProfile | BuildConfig,
        upstreams: Mapping[str, str | UpstreamSelection] | None = None,
        enabled_features: Iterable[str] = (),
        integration_mode: str = "auto",
        disabled_integrations: Iterable[str] = (),
        *,
        feature_options: Mapping[str, Mapping[str, Any]] | None = None,
        firmware_profile: FirmwareProfile | None = None,
    ) -> CompatibilityAssessment:
        """Evaluate an arbitrary combination and return a fail-closed CompatibilityAssessment."""
        if isinstance(input_profile, BuildConfig):
            return self.evaluate_config(
                input_profile,
                firmware_profile=firmware_profile,
                disabled_integrations=disabled_integrations,
            )
        if isinstance(input_profile, FirmwareProfile):
            firmware_profile = input_profile
            profile_id = input_profile.profile_id
        else:
            profile_id = str(input_profile).strip()

        findings: list[tuple[CompatibilityStatus, str]] = []
        warnings: list[str] = []
        matched_negative_combo_id: str | None = None

        def _add_finding(
            status: CompatibilityStatus,
            reason: str,
            negative_combo_id: str | None = None,
        ) -> None:
            nonlocal matched_negative_combo_id
            findings.append((status, reason))
            if negative_combo_id and matched_negative_combo_id is None:
                matched_negative_combo_id = negative_combo_id

        # 1. Validate input profile and loaded FirmwareProfile consistency.
        loaded_profile = self._lookup_profile(profile_id, firmware_profile)
        if profile_id not in self.matrix.profiles:
            _add_finding(
                CompatibilityStatus.UNSUPPORTED,
                f"unknown firmware input profile {profile_id!r}; "
                f"known profiles: {list(self.matrix.known_profiles)}",
            )
        else:
            prof_policy = self.matrix.profiles[profile_id]
            if prof_policy.role != "stock_input":
                _add_finding(
                    CompatibilityStatus.UNSUPPORTED,
                    f"profile {profile_id!r} has role {prof_policy.role!r}; "
                    f"expected a stock input profile ({list(self.matrix.stock_input_profiles)})",
                )
        if loaded_profile is not None and loaded_profile.profile_id != profile_id:
            _add_finding(
                CompatibilityStatus.INCOMPATIBLE,
                f"configured input_profile {profile_id!r} does not match loaded "
                f"FirmwareProfile {loaded_profile.profile_id!r}",
            )

        # Validate integration_mode.
        integ_mode = str(integration_mode).strip()
        if integ_mode not in _VALID_INTEGRATION_MODES:
            _add_finding(
                CompatibilityStatus.UNSUPPORTED,
                f"unsupported integration_mode {integ_mode!r}; expected one of "
                f"{sorted(_VALID_INTEGRATION_MODES)}",
            )

        # 2. Normalize features/upstreams and resolve capabilities via CapabilityRegistry.
        features = _dedupe_strs(enabled_features)
        features_set = set(features)
        norm_upstreams = _normalize_upstreams(upstreams)

        active_providers: set[str] = set()
        for feat_id in features:
            specs = self.capability_registry.find_by_capability(feat_id)
            if not specs:
                _add_finding(
                    CompatibilityStatus.UNSUPPORTED,
                    f"unknown feature/capability {feat_id!r} is not registered in "
                    f"CapabilityRegistry",
                )
                continue
            standalone_specs = [s for s in specs if not s.is_embedded]
            for spec in standalone_specs:
                active_providers.add(spec.provider_id)

        capability_resolutions: dict[str, CapabilityResolution] = (
            self.capability_registry.resolve_capabilities(
                features,
                sorted(active_providers),
                active_upstreams=norm_upstreams,
            )
        )

        for res in capability_resolutions.values():
            if res.status == CapabilityResolutionStatus.CONFLICTING_DUPLICATE:
                if res.embedding_provider_revision_mismatch:
                    _add_finding(CompatibilityStatus.UNSUPPORTED, res.reason)
                else:
                    _add_finding(CompatibilityStatus.INCOMPATIBLE, res.reason)
            elif res.status == CapabilityResolutionStatus.MISSING:
                _add_finding(CompatibilityStatus.UNSUPPORTED, res.reason)

        # 3. Evaluate declarative embedded upstream revision match rules.
        for rule in self.matrix.rules:
            if rule.kind != "embedded_upstream_match":
                continue
            emb_feature = str(rule.params.get("embedding_feature", ""))
            emb_upstream = str(rule.params.get("embedding_upstream", ""))
            emb_expected_rev = str(rule.params.get("embedding_revision", ""))
            target_upstream = str(rule.params.get("embedded_upstream", ""))
            target_rev = str(rule.params.get("embedded_revision", ""))
            if emb_feature not in features_set:
                continue
            # Only apply the known base-embedding conflict rule when the embedding upstream
            # itself matches its known revision (unknown base revisions are reported as UNSUPPORTED).
            if (
                emb_upstream
                and emb_expected_rev
                and emb_upstream in norm_upstreams
                and norm_upstreams[emb_upstream] != emb_expected_rev
            ):
                continue
            if (
                target_upstream
                and target_upstream in norm_upstreams
                and norm_upstreams[target_upstream] != target_rev
            ):
                _add_finding(
                    rule.on_violation,
                    f"{rule.message} (requested {target_upstream}@{norm_upstreams[target_upstream]}, "
                    f"embedded {target_upstream}@{target_rev})",
                    negative_combo_id=rule.combination_id,
                )

        # 4. Validate all selected upstream revisions against pinned matrix (fail-closed).
        for uid, rev in sorted(norm_upstreams.items()):
            if uid not in self.matrix.pinned_upstreams:
                _add_finding(
                    CompatibilityStatus.UNSUPPORTED,
                    f"unknown upstream {uid!r} (revision {rev!r}) is not registered in "
                    f"compatibility matrix",
                )
            else:
                expected_rev = self.matrix.pinned_upstreams[uid]["revision"]
                if rev != expected_rev:
                    _add_finding(
                        CompatibilityStatus.UNSUPPORTED,
                        f"upstream {uid!r} revision {rev!r} is not verified in compatibility "
                        f"matrix (only pinned revision {expected_rev!r} is supported; never "
                        f"auto-inherit verification across revisions)",
                    )

        # Require explicit upstream pins for every active non-embedded upstream capability.
        for cap_id, res in capability_resolutions.items():
            if (
                res.status == CapabilityResolutionStatus.ACTIVE
                and res.original_upstream_id
                and res.original_upstream_id not in norm_upstreams
            ):
                _add_finding(
                    CompatibilityStatus.UNSUPPORTED,
                    f"active feature {cap_id!r} requires explicit upstream revision pin for "
                    f"{res.original_upstream_id!r} (fail-closed; never silently substitute revisions)",
                )

        # 5. Compute available capabilities & effective profile, then check required capabilities.
        available_caps: set[str] = set()
        if loaded_profile is not None:
            available_caps.update(loaded_profile.capabilities)
        elif profile_id in self.matrix.profiles:
            available_caps.update(self.matrix.profiles[profile_id].capabilities)

        for cap_id, res in capability_resolutions.items():
            if res.status in (
                CapabilityResolutionStatus.ACTIVE,
                CapabilityResolutionStatus.SKIPPED_EMBEDDED,
            ):
                available_caps.add(cap_id)

        # Derive auxiliary capabilities provided by active providers (e.g. boot-copy-extended-40c00000).
        changed = True
        while changed:
            changed = False
            for spec in self.capability_registry.all_capabilities():
                if spec.is_embedded or spec.provider_id not in active_providers:
                    continue
                if spec.capability_id in available_caps:
                    continue
                if spec.required_capabilities and all(
                    req in available_caps for req in spec.required_capabilities
                ):
                    available_caps.add(spec.capability_id)
                    changed = True

        effective_profile = profile_id
        for derived_id, prof_policy in self.matrix.profiles.items():
            if (
                prof_policy.parent_profile == profile_id
                and prof_policy.produced_by_feature
                and prof_policy.produced_by_feature in available_caps
            ):
                effective_profile = derived_id
                available_caps.update(prof_policy.capabilities)

        # Evaluate declarative required_capability rules.
        for rule in self.matrix.rules:
            if rule.kind != "required_capability":
                continue
            req_cap = str(rule.params.get("required_capability", ""))
            req_by = set(rule.params.get("required_by_features") or ())
            offending = [f for f in features if f in req_by]
            if offending and req_cap and req_cap not in available_caps:
                _add_finding(
                    rule.on_violation,
                    f"{rule.message} (offending features: {offending}; missing capability: {req_cap!r})",
                    negative_combo_id=rule.combination_id,
                )

        # Check CapabilitySpec.required_capabilities and compatible_profiles for every enabled feature.
        for feat_id in features:
            res = capability_resolutions.get(feat_id)
            if res is None or res.provider_id is None:
                continue
            try:
                spec = self.capability_registry.get(feat_id, res.provider_id)
            except KeyError:
                continue
            for req_cap in spec.required_capabilities:
                if req_cap not in available_caps:
                    _add_finding(
                        CompatibilityStatus.INCOMPATIBLE,
                        f"feature {feat_id!r} requires capability {req_cap!r}, which is not "
                        f"provided by input profile {profile_id!r} or active features",
                    )
            if (
                spec.compatible_profiles
                and profile_id not in spec.compatible_profiles
                and effective_profile not in spec.compatible_profiles
            ):
                mismatch_status = (
                    CompatibilityStatus.INCOMPATIBLE
                    if profile_id in self.matrix.profiles
                    else CompatibilityStatus.UNSUPPORTED
                )
                _add_finding(
                    mismatch_status,
                    f"feature {feat_id!r} requires profile in {list(spec.compatible_profiles)}, "
                    f"incompatible with effective profile {effective_profile!r}",
                )

        # 6. Evaluate mandatory integration invariants.
        disabled_norm = {_normalize_integration_name(x) for x in disabled_integrations}
        required_integrations_list: list[str] = []

        for rule in self.matrix.rules:
            if rule.kind != "mandatory_integration":
                continue
            trigger_feat = str(rule.params.get("when_feature_enabled", ""))
            req_integ = _normalize_integration_name(str(rule.params.get("required_integration", "")))
            if trigger_feat in features_set and req_integ:
                if req_integ not in required_integrations_list:
                    required_integrations_list.append(req_integ)
                if integ_mode == "disabled" or req_integ in disabled_norm:
                    _add_finding(
                        rule.on_violation,
                        rule.message,
                        negative_combo_id=rule.combination_id,
                    )

        # 7. Validate feature options domains (e.g. expeed7_models 700..qdata_veh).
        if feature_options:
            for feat_id, opts in sorted(feature_options.items()):
                if feat_id not in features_set:
                    continue
                domains = self.matrix.option_domains.get(feat_id)
                if not domains:
                    continue
                defaults = self.matrix.option_defaults.get(feat_id, {})
                for opt_key, opt_val in sorted(opts.items()):
                    k = str(opt_key)
                    v = str(opt_val)
                    if k not in domains:
                        _add_finding(
                            CompatibilityStatus.UNSUPPORTED,
                            f"unknown option key {k!r} for feature {feat_id!r}; "
                            f"supported keys: {sorted(domains)}",
                        )
                    elif v not in domains[k]:
                        _add_finding(
                            CompatibilityStatus.UNSUPPORTED,
                            f"unsupported option value {v!r} for {feat_id}.{k}; "
                            f"supported values: {list(domains[k])}",
                        )
                    elif k in defaults and v != defaults[k]:
                        warnings.append(
                            f"non-default option {feat_id}.{k}={v!r} (default {defaults[k]!r}): "
                            f"statically hash-verified in model catalog, but historical Z8 "
                            f"hardware check covered default selection only"
                        )

        # 8. Match against verified combinations in the CompatibilityMatrix (fail-closed).
        matched_combo, implicit_embedded_warning = self._match_exact_combination(
            profile_id=profile_id,
            features_set=features_set,
        )
        if implicit_embedded_warning:
            warnings.append(implicit_embedded_warning)

        evidence_list: list[str] = []
        if matched_combo is not None:
            for integ in matched_combo.required_integrations:
                norm_integ = _normalize_integration_name(integ)
                if norm_integ not in required_integrations_list:
                    required_integrations_list.append(norm_integ)
                if integ_mode == "disabled" or norm_integ in disabled_norm:
                    _add_finding(
                        CompatibilityStatus.INCOMPATIBLE,
                        f"required integration {norm_integ!r} for verified combination "
                        f"{matched_combo.combination_id!r} is disabled",
                    )
            evidence_list.extend(matched_combo.evidence)
            warnings.extend(matched_combo.warnings)
        else:
            default_rule = next(
                (r for r in self.matrix.rules if r.kind == "unverified_combination_default"),
                None,
            )
            default_status = (
                default_rule.on_violation
                if default_rule is not None
                else CompatibilityStatus.NOT_TESTED
            )
            default_msg = (
                default_rule.message
                if default_rule is not None
                else "Requested feature combination has no verified entry in compatibility matrix."
            )
            _add_finding(
                default_status,
                f"{default_msg} (profile={profile_id!r}, enabled_features={list(features)})",
            )

        # 9. Aggregate findings into final fail-closed CompatibilityAssessment.
        adverse = [
            (st, msg)
            for st, msg in findings
            if st
            not in (CompatibilityStatus.VERIFIED, CompatibilityStatus.PARTIALLY_VERIFIED)
        ]

        if adverse:
            final_status = min((st for st, _ in adverse), key=lambda s: _STATUS_SEVERITY[s])
            reasons = _dedupe_strs(msg for _, msg in adverse)
            final_combo_id: str | None = None
            if (
                final_status == CompatibilityStatus.INCOMPATIBLE
                and matched_negative_combo_id is not None
            ):
                final_combo_id = matched_negative_combo_id
                if final_combo_id in self.matrix.combinations:
                    evidence_list.extend(self.matrix.combinations[final_combo_id].evidence)
            return CompatibilityAssessment(
                status=final_status,
                combination_id=final_combo_id,
                reasons=reasons,
                warnings=_dedupe_strs(warnings),
                capability_resolutions=capability_resolutions,
                required_integrations=_dedupe_strs(required_integrations_list),
                evidence=_dedupe_strs(evidence_list),
                release_eligible=False,
            )

        assert matched_combo is not None
        has_bad_cap = any(
            res.status
            in (
                CapabilityResolutionStatus.CONFLICTING_DUPLICATE,
                CapabilityResolutionStatus.MISSING,
            )
            for res in capability_resolutions.values()
        )
        final_status = matched_combo.status
        release_eligible = (
            final_status
            in (CompatibilityStatus.VERIFIED, CompatibilityStatus.PARTIALLY_VERIFIED)
            and not has_bad_cap
        )
        positive_reasons = (
            (matched_combo.notes,)
            if matched_combo.notes
            else (f"matched combination {matched_combo.combination_id!r}",)
        )
        return CompatibilityAssessment(
            status=final_status,
            combination_id=matched_combo.combination_id,
            reasons=positive_reasons,
            warnings=_dedupe_strs(warnings),
            capability_resolutions=capability_resolutions,
            required_integrations=_dedupe_strs(required_integrations_list),
            evidence=_dedupe_strs(evidence_list),
            release_eligible=release_eligible,
        )

    def _match_exact_combination(
        self,
        *,
        profile_id: str,
        features_set: set[str],
    ) -> tuple[CombinationSpec | None, str | None]:
        for combo in self.matrix.list_combinations():
            if combo.match_mode != "exact":
                continue
            if combo.input_profile != profile_id:
                continue
            combo_features = set(combo.features)
            if features_set == combo_features:
                return combo, None
            if (
                combo.allow_implicit_embedded
                and combo.embedded_capabilities
                and features_set == (combo_features - set(combo.embedded_capabilities))
            ):
                return (
                    combo,
                    (
                        f"combination {combo.combination_id!r} implicitly includes non-toggleable "
                        f"embedded capabilities {list(combo.embedded_capabilities)}"
                    ),
                )
        return None, None


def generate_pairwise_cases(
    parameters: Mapping[str, Sequence[Any]],
) -> list[dict[str, Any]]:
    """Generate a deterministic 2-way (pairwise) covering array via IPO (Master Prompt §7.5).

    Guarantees that every value pair `(v_i, v_j)` across every pair of distinct parameters
    `(p_i, p_j)` appears in at least one generated test case.
    """
    if not parameters:
        return []
    original_order = list(parameters.keys())
    domains: dict[str, list[Any]] = {}
    for name, vals in parameters.items():
        deduped = list(dict.fromkeys(vals))
        if not deduped:
            raise ValueError(f"parameter {name!r} has an empty domain")
        domains[name] = deduped

    if len(original_order) == 1:
        p0 = original_order[0]
        return [{p0: v} for v in domains[p0]]

    # Sort descending by domain size (tie-break by parameter name) for compact deterministic output.
    ordered = sorted(original_order, key=lambda k: (-len(domains[k]), k))
    p0, p1 = ordered[0], ordered[1]
    rows: list[dict[str, Any]] = [
        {p0: v0, p1: v1} for v0 in domains[p0] for v1 in domains[p1]
    ]

    for idx in range(2, len(ordered)):
        pk = ordered[idx]
        prev_params = ordered[:idx]
        pk_vals = domains[pk]

        # Track uncovered pairs by (prev_param_idx, prev_val_idx, pk_val_idx) for hashable generality.
        val_index: dict[str, dict[Any, int]] = {
            p: {v: i for i, v in enumerate(domains[p])} for p in (*prev_params, pk)
        }
        uncovered: set[tuple[int, int, int]] = {
            (pi_idx, vi_idx, vk_idx)
            for pi_idx, pi in enumerate(prev_params)
            for vi_idx in range(len(domains[pi]))
            for vk_idx in range(len(pk_vals))
        }

        # Horizontal growth: extend each existing row with the value covering the most uncovered pairs.
        for row in rows:
            best_vk_idx = 0
            best_gain = -1
            for vk_idx in range(len(pk_vals)):
                gain = sum(
                    1
                    for pi_idx, pi in enumerate(prev_params)
                    if (pi_idx, val_index[pi][row[pi]], vk_idx) in uncovered
                )
                if gain > best_gain:
                    best_gain = gain
                    best_vk_idx = vk_idx
            row[pk] = pk_vals[best_vk_idx]
            for pi_idx, pi in enumerate(prev_params):
                uncovered.discard((pi_idx, val_index[pi][row[pi]], best_vk_idx))

        # Vertical growth: add minimal rows covering remaining uncovered pairs.
        while uncovered:
            first_pi_idx, first_vi_idx, vk_idx = min(uncovered)
            new_row: dict[str, Any] = {
                prev_params[first_pi_idx]: domains[prev_params[first_pi_idx]][first_vi_idx],
                pk: pk_vals[vk_idx],
            }
            for pi_idx, pi in enumerate(prev_params):
                if pi in new_row:
                    continue
                best_vi_idx = 0
                best_hit = -1
                for vi_idx in range(len(domains[pi])):
                    hit = 1 if (pi_idx, vi_idx, vk_idx) in uncovered else 0
                    if hit > best_hit:
                        best_hit = hit
                        best_vi_idx = vi_idx
                new_row[pi] = domains[pi][best_vi_idx]
            rows.append(new_row)
            for pi_idx, pi in enumerate(prev_params):
                uncovered.discard((pi_idx, val_index[pi][new_row[pi]], vk_idx))

    return [{k: row[k] for k in original_order} for row in rows]
