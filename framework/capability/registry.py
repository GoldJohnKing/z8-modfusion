"""Capability Registry and evidence-backed embedded capability deduplication (Master Prompt §3.6)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

import yaml

from ..core.context import UpstreamSelection
from .models import CapabilityResolution, CapabilityResolutionStatus, CapabilitySpec

_DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "policies" / "compatibility.yaml"


def _normalize_upstreams(
    active_upstreams: Mapping[str, str | UpstreamSelection] | None,
) -> dict[str, str]:
    if not active_upstreams:
        return {}
    normalized: dict[str, str] = {}
    for uid, val in active_upstreams.items():
        if isinstance(val, UpstreamSelection):
            rev = val.revision.strip()
        else:
            rev = str(val).strip()
        normalized[str(uid)] = rev
    return normalized


class CapabilityRegistry:
    """Registry of all provided, required, and embedded capabilities.

    CRITICAL INVARIANT (Master Prompt §3.6 & Design Spec §3.2 #5):
    Sharing the same `capability_id` NEVER implies binary or behavioral equivalence.
    Deduplication (`SKIPPED_EMBEDDED`) is permitted ONLY when:
      (a) the embedded source `upstream_revision` matches the requested revision
          (and the embedding base provider itself matches its verified revision),
      (b) non-empty `implementation_identity` matches AND non-empty `equivalence_evidence`
          verifies equivalence, AND
      (c) `verification_status` is `VERIFIED` or `PARTIALLY_VERIFIED`
          (NEVER `UNKNOWN`, `INVALID`, `INFERRED`, `NOT_TESTED`, `UNSUPPORTED`, or `BLOCKED`).
    """

    def __init__(self) -> None:
        self._specs: dict[tuple[str, str], CapabilitySpec] = {}

    def register(self, spec: CapabilitySpec, *, replace: bool = False) -> None:
        key = (spec.capability_id, spec.provider_id)
        if key in self._specs and not replace:
            raise ValueError(
                f"duplicate capability registration for capability={spec.capability_id!r}, "
                f"provider={spec.provider_id!r}"
            )
        self._specs[key] = spec

    def load_from_dicts(
        self,
        entries: Iterable[Mapping[str, Any]],
        *,
        replace: bool = False,
    ) -> None:
        for item in entries:
            self.register(CapabilitySpec.from_dict(dict(item)), replace=replace)

    def load_from_yaml(self, path: Path, *, replace: bool = False) -> None:
        p = Path(path).resolve()
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TypeError(f"invalid capability catalog YAML: {p}")
        entries = raw.get("capability_catalog")
        if entries is None:
            entries = raw.get("capabilities")
        if not isinstance(entries, list):
            raise TypeError(
                f"YAML {p} must define a 'capability_catalog' or 'capabilities' list"
            )
        self.load_from_dicts(entries, replace=replace)

    @classmethod
    def from_yaml(cls, path: Path) -> CapabilityRegistry:
        reg = cls()
        reg.load_from_yaml(path)
        return reg

    def get(self, capability_id: str, provider_id: str | None = None) -> CapabilitySpec:
        if provider_id is not None:
            key = (capability_id, provider_id)
            if key not in self._specs:
                raise KeyError(
                    f"capability {capability_id!r} for provider {provider_id!r} is not registered"
                )
            return self._specs[key]
        matches = self.find_by_capability(capability_id)
        if not matches:
            raise KeyError(f"capability {capability_id!r} is not registered")
        if len(matches) > 1:
            providers = [m.provider_id for m in matches]
            raise ValueError(
                f"capability {capability_id!r} has multiple providers {providers}; "
                f"specify provider_id explicitly"
            )
        return matches[0]

    def find_by_capability(self, capability_id: str) -> list[CapabilitySpec]:
        return [
            self._specs[k]
            for k in sorted(self._specs)
            if k[0] == capability_id
        ]

    def find_by_provider(self, provider_id: str) -> list[CapabilitySpec]:
        return [
            self._specs[k]
            for k in sorted(self._specs)
            if k[1] == provider_id
        ]

    def all_capabilities(self) -> list[CapabilitySpec]:
        return [self._specs[k] for k in sorted(self._specs)]

    def capability_ids(self) -> list[str]:
        return sorted({cap_id for cap_id, _ in self._specs})

    def provider_ids(self) -> list[str]:
        return sorted({prov_id for _, prov_id in self._specs})

    def embedded_by(self, provider_id: str) -> list[CapabilitySpec]:
        return [
            spec
            for spec in self.find_by_provider(provider_id)
            if spec.is_embedded
        ]

    def __len__(self) -> int:
        return len(self._specs)

    def _find_base_spec_for_embedder(
        self,
        provider_id: str,
        capability_id: str,
    ) -> CapabilitySpec | None:
        provider_specs = [
            s for s in self.find_by_provider(provider_id) if not s.is_embedded
        ]
        for spec in provider_specs:
            if capability_id in spec.embedded_capabilities:
                return spec
        for spec in provider_specs:
            if spec.upstream_id and spec.upstream_revision:
                return spec
        return provider_specs[0] if provider_specs else None

    def resolve_capabilities(
        self,
        requested_capabilities: Iterable[str],
        active_providers: Iterable[str],
        *,
        active_upstreams: Mapping[str, str | UpstreamSelection] | None = None,
    ) -> dict[str, CapabilityResolution]:
        """Resolve requested capabilities against active providers and pinned upstreams."""
        ordered_requested = list(dict.fromkeys(str(c) for c in requested_capabilities))
        active_provider_set = {str(p) for p in active_providers}
        upstreams = _normalize_upstreams(active_upstreams)

        results: dict[str, CapabilityResolution] = {}
        for cap_id in ordered_requested:
            results[cap_id] = self._resolve_single(
                cap_id,
                active_provider_set=active_provider_set,
                upstreams=upstreams,
            )
        return results

    def _resolve_single(
        self,
        cap_id: str,
        *,
        active_provider_set: set[str],
        upstreams: dict[str, str],
    ) -> CapabilityResolution:
        specs = self.find_by_capability(cap_id)
        explicit_embedded = [
            s for s in specs if s.is_embedded and s.provider_id in active_provider_set
        ]
        explicit_embedder_ids = {s.provider_id for s in explicit_embedded}

        implicit_embedded = [
            s
            for s in self.all_capabilities()
            if not s.is_embedded
            and s.provider_id in active_provider_set
            and s.provider_id not in explicit_embedder_ids
            and cap_id in s.embedded_capabilities
        ]
        all_embedders: list[tuple[CapabilitySpec, bool]] = [
            *((s, True) for s in explicit_embedded),
            *((s, False) for s in implicit_embedded),
        ]

        all_standalone = [s for s in specs if not s.is_embedded]
        active_standalone = [
            s for s in all_standalone if s.provider_id in active_provider_set
        ]

        if not specs and not all_embedders:
            return CapabilityResolution(
                capability_id=cap_id,
                status=CapabilityResolutionStatus.MISSING,
                reason=f"capability {cap_id!r} is not registered in CapabilityRegistry",
            )

        # Case 1: No active provider embeds this capability.
        if not all_embedders:
            if not active_standalone:
                return CapabilityResolution(
                    capability_id=cap_id,
                    status=CapabilityResolutionStatus.MISSING,
                    reason=(
                        f"no active provider supplies capability {cap_id!r}; "
                        f"registered providers: {[s.provider_id for s in specs]}"
                    ),
                )
            if len(active_standalone) > 1:
                prov_list = [s.provider_id for s in active_standalone]
                return CapabilityResolution(
                    capability_id=cap_id,
                    status=CapabilityResolutionStatus.CONFLICTING_DUPLICATE,
                    provider_id=active_standalone[0].provider_id,
                    reason=(
                        f"capability {cap_id!r} is provided by multiple active standalone "
                        f"providers {prov_list}; same capability_id never implies equivalence"
                    ),
                )
            spec = active_standalone[0]
            resolved_rev = (
                upstreams.get(spec.upstream_id, spec.upstream_revision)
                if spec.upstream_id
                else spec.upstream_revision
            )
            return CapabilityResolution(
                capability_id=cap_id,
                status=CapabilityResolutionStatus.ACTIVE,
                provider_id=spec.provider_id,
                original_upstream_id=spec.upstream_id,
                original_revision=resolved_rev,
                implementation_identity=spec.implementation_identity,
                equivalence_evidence=spec.equivalence_evidence,
                verification_status=spec.verification_status,
                reason=f"capability {cap_id!r} active via provider {spec.provider_id!r}",
            )

        # Case 2: Multiple active embedders claim the same capability -> ambiguous conflict.
        if len(all_embedders) > 1:
            embedder_names = [s.provider_id for s, _ in all_embedders]
            return CapabilityResolution(
                capability_id=cap_id,
                status=CapabilityResolutionStatus.CONFLICTING_DUPLICATE,
                embedded_by_provider=embedder_names[0],
                reason=(
                    f"capability {cap_id!r} is claimed as embedded by multiple active "
                    f"providers {embedder_names}; cannot disambiguate safely"
                ),
            )

        # Case 3: Exactly one active provider embeds this capability.
        emb_spec, is_explicit_embedded = all_embedders[0]
        base_spec = self._find_base_spec_for_embedder(emb_spec.provider_id, cap_id)

        if len(active_standalone) > 1:
            prov_list = [s.provider_id for s in active_standalone]
            return CapabilityResolution(
                capability_id=cap_id,
                status=CapabilityResolutionStatus.CONFLICTING_DUPLICATE,
                provider_id=active_standalone[0].provider_id,
                embedded_by_provider=emb_spec.provider_id,
                embedded_in_artifact=emb_spec.embedded_in_artifact,
                reason=(
                    f"capability {cap_id!r} has multiple active standalone providers "
                    f"{prov_list} alongside embedder {emb_spec.provider_id!r}"
                ),
            )

        standalone_spec: CapabilitySpec | None
        if len(active_standalone) == 1:
            standalone_spec = active_standalone[0]
        elif len(all_standalone) == 1:
            standalone_spec = all_standalone[0]
        else:
            standalone_spec = None

        requested_upstream_id = (
            standalone_spec.upstream_id
            if (standalone_spec is not None and standalone_spec.upstream_id)
            else emb_spec.upstream_id
        )
        if requested_upstream_id and requested_upstream_id in upstreams:
            requested_revision: str | None = upstreams[requested_upstream_id]
        elif standalone_spec is not None:
            requested_revision = standalone_spec.upstream_revision
        else:
            requested_revision = emb_spec.upstream_revision

        emb_upstream_id = emb_spec.upstream_id if is_explicit_embedded else None
        emb_revision = emb_spec.upstream_revision if is_explicit_embedded else None
        emb_artifact = emb_spec.embedded_in_artifact or (
            base_spec.embedded_in_artifact if base_spec is not None else None
        )

        failures: list[str] = []
        embedding_provider_revision_mismatch = False

        # (a1) Verify the embedding base provider itself is at its verified revision.
        if (
            base_spec is not None
            and base_spec.upstream_id
            and base_spec.upstream_revision
            and base_spec.upstream_id in upstreams
            and upstreams[base_spec.upstream_id] != base_spec.upstream_revision
        ):
            embedding_provider_revision_mismatch = True
            failures.append(
                f"embedding provider {emb_spec.provider_id!r} active revision "
                f"{base_spec.upstream_id}@{upstreams[base_spec.upstream_id]} does not match "
                f"verified revision {base_spec.upstream_id}@{base_spec.upstream_revision}"
            )

        # (a2) Verify embedded source upstream_id and upstream_revision match requested.
        if not is_explicit_embedded:
            failures.append(
                f"provider {emb_spec.provider_id!r} declares {cap_id!r} in embedded_capabilities "
                f"without an explicit embedded CapabilitySpec binding upstream_revision and "
                f"equivalence evidence"
            )
        else:
            if not emb_revision or not requested_revision:
                failures.append(
                    f"missing upstream_revision for embedded deduplication of {cap_id!r} "
                    f"(embedded={emb_revision!r}, requested={requested_revision!r})"
                )
            elif emb_revision != requested_revision:
                failures.append(
                    f"requested upstream revision {requested_upstream_id}@{requested_revision} "
                    f"does not match embedded revision {emb_upstream_id}@{emb_revision} in "
                    f"provider {emb_spec.provider_id!r}"
                )
            if (
                emb_upstream_id
                and requested_upstream_id
                and emb_upstream_id != requested_upstream_id
            ):
                failures.append(
                    f"requested upstream {requested_upstream_id!r} does not match embedded "
                    f"upstream {emb_upstream_id!r} in provider {emb_spec.provider_id!r}"
                )

        # (b) Verify implementation_identity AND non-empty equivalence_evidence.
        if not emb_spec.implementation_identity:
            failures.append(
                f"embedded capability {cap_id!r} in {emb_spec.provider_id!r} lacks "
                f"implementation_identity"
            )
        elif standalone_spec is not None:
            if not standalone_spec.implementation_identity:
                failures.append(
                    f"standalone capability {cap_id!r} in {standalone_spec.provider_id!r} lacks "
                    f"implementation_identity"
                )
            elif emb_spec.implementation_identity != standalone_spec.implementation_identity:
                failures.append(
                    f"implementation_identity mismatch for {cap_id!r}: "
                    f"standalone={standalone_spec.implementation_identity!r} vs "
                    f"embedded={emb_spec.implementation_identity!r}"
                )

        if not emb_spec.equivalence_evidence:
            failures.append(
                f"embedded capability {cap_id!r} in {emb_spec.provider_id!r} lacks "
                f"equivalence_evidence"
            )

        # (c) Verify verification_status is VERIFIED or PARTIALLY_VERIFIED.
        if not emb_spec.is_verified_for_equivalence:
            failures.append(
                f"embedded capability {cap_id!r} in {emb_spec.provider_id!r} has non-verified "
                f"status {emb_spec.verification_status.value}"
            )
        if base_spec is not None and not base_spec.is_verified_for_equivalence:
            failures.append(
                f"embedding base capability {base_spec.capability_id!r} in "
                f"{base_spec.provider_id!r} has non-verified status "
                f"{base_spec.verification_status.value}"
            )
        if standalone_spec is not None and not standalone_spec.is_verified_for_equivalence:
            failures.append(
                f"standalone capability {cap_id!r} in {standalone_spec.provider_id!r} has "
                f"non-verified status {standalone_spec.verification_status.value}"
            )

        if failures:
            toggle_note = (
                "embedded capability is not independently toggleable"
                if not emb_spec.independently_toggleable
                else "embedded deduplication denied"
            )
            return CapabilityResolution(
                capability_id=cap_id,
                status=CapabilityResolutionStatus.CONFLICTING_DUPLICATE,
                provider_id=(
                    standalone_spec.provider_id
                    if standalone_spec is not None
                    else emb_spec.provider_id
                ),
                embedded_by_provider=emb_spec.provider_id,
                original_upstream_id=requested_upstream_id,
                original_revision=requested_revision,
                embedded_upstream_id=emb_upstream_id,
                embedded_revision=emb_revision,
                embedded_in_artifact=emb_artifact,
                implementation_identity=emb_spec.implementation_identity,
                equivalence_evidence=emb_spec.equivalence_evidence,
                verification_status=emb_spec.verification_status,
                reason=f"cannot deduplicate {cap_id!r} ({toggle_note}): " + "; ".join(failures),
                embedding_provider_revision_mismatch=embedding_provider_revision_mismatch,
            )

        return CapabilityResolution(
            capability_id=cap_id,
            status=CapabilityResolutionStatus.SKIPPED_EMBEDDED,
            provider_id=(
                standalone_spec.provider_id
                if standalone_spec is not None
                else emb_spec.provider_id
            ),
            embedded_by_provider=emb_spec.provider_id,
            original_upstream_id=requested_upstream_id,
            original_revision=requested_revision,
            embedded_upstream_id=emb_upstream_id,
            embedded_revision=emb_revision,
            embedded_in_artifact=emb_artifact,
            implementation_identity=emb_spec.implementation_identity,
            equivalence_evidence=emb_spec.equivalence_evidence,
            verification_status=emb_spec.verification_status,
            reason=(
                f"capability {cap_id!r} already embedded by {emb_spec.provider_id!r} in "
                f"artifact {emb_artifact!r} (verified equivalence to "
                f"{requested_upstream_id}@{requested_revision}); standalone application "
                f"skipped while preserving original upstream provenance"
            ),
            embedding_provider_revision_mismatch=False,
        )


def default_z8_capability_registry(policy_path: Path | None = None) -> CapabilityRegistry:
    """Load the declarative Z8 capability catalog from `policies/compatibility.yaml`."""
    path = Path(policy_path) if policy_path is not None else _DEFAULT_POLICY_PATH
    return CapabilityRegistry.from_yaml(path)
