"""Declarative discovery & registration of Nikon Z8 adapters, providers, and domain audits.

All concrete Z8 adapter, tool-provider, resource-provider, and domain-audit bindings live
here so `framework/orchestrator.py` remains 100% feature-agnostic with ZERO hardcoded
concrete feature or adapter names.
"""

from __future__ import annotations

import importlib
import inspect
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from adapters.providers import (
    CompanionToolsProvider,
    EnvelopeProvider,
    Expeed7ModelsProvider,
    NikonFwKeyToolProvider,
)
from adapters.providers.expeed7_models import (
    EXPEED7_MODELS_PIN,
    EXPEED7_MODELS_REPOSITORY,
    EXPEED7_MODELS_UPSTREAM_ID,
    MODEL_FEATURE_ID,
)
from framework.adapter.base import AdapterOutput, UpstreamAdapter
from framework.adapter.contract import AdapterValidationResult
from framework.adapter.registry import AdapterRegistry
from framework.artifact.graph import BuildStageContract, default_nikon_z8_r32_contracts
from framework.audit.checks import (
    check_boot_copy_end,
    check_cwburst_integrity,
    check_extbank_integrity,
    check_models_applied,
    check_new_string_ids,
    check_pointer_and_ds_audit,
    check_ram_alias_census,
)
from framework.audit.engine import AuditFinding
from framework.core.artifacts import (
    Address,
    FirmwareArtifact,
    LicenseStatus,
)
from framework.engine.transaction import BuildTransaction
from framework.integration.engine import IntegrationReport
from framework.knowledge.profile import FirmwareProfile
from framework.knowledge.structures import KnowledgeBase
from framework.modification.manifest import FeatureManifest, FeatureSource
from framework.modification.models import Modification
from framework.modification.operations import DataReplacement
from framework.planner.build_plan import BuildPlan
from framework.upstream.manager import UpstreamManager


def _instantiate_adapter_from_dir(adapter_dir: Path, repo_root: Path) -> UpstreamAdapter:
    """Dynamically import ``adapters.<dir>.adapter`` and instantiate its UpstreamAdapter."""
    module_name = f"adapters.{adapter_dir.name}.adapter"
    module = importlib.import_module(module_name)
    for _name, obj in inspect.getmembers(module, inspect.isclass):
        if obj.__module__ != module.__name__:
            continue
        if (
            hasattr(obj, "contract")
            and callable(getattr(obj, "verify_upstream", None))
            and callable(getattr(obj, "execute", None))
        ):
            return obj(repo_root)
    raise RuntimeError(
        f"adapter module {module_name!r} defines no concrete UpstreamAdapter class"
    )


def load_default_adapters(repo_root: Path) -> AdapterRegistry:
    """Discover all ``adapters/*/adapter.yaml`` contracts and register their adapters."""
    root = Path(repo_root).resolve()
    adapters_root = root / "adapters"
    registry = AdapterRegistry()
    if not adapters_root.is_dir():
        return registry
    for yaml_path in sorted(adapters_root.glob("*/adapter.yaml")):
        adapter = _instantiate_adapter_from_dir(yaml_path.parent, root)
        registry.register(adapter)
    return registry


@dataclass(frozen=True)
class ResourceProviderSpec:
    """Declarative wrapper for a non-build resource provider (e.g., model weights)."""

    stage_id: str
    adapter_id: str
    capability_id: str
    upstream_id: str
    upstream_revision: str
    version: str
    repository: str
    license: str
    redistribution_status: LicenseStatus
    verify_fn: Callable[[], AdapterValidationResult]
    generate_fn: Callable[..., list[Modification]]

    def to_feature_manifest(self) -> FeatureManifest:
        return FeatureManifest(
            schema="modfusion-feature/v1",
            feature_id=self.capability_id,
            name=f"Resource Provider: {self.capability_id}",
            version=self.version,
            category="resource-provider",
            source=FeatureSource(
                repository=self.repository,
                revision=self.upstream_revision,
                license=self.license,
                redistribution_status=self.redistribution_status,
            ),
        )


@dataclass
class WorkspaceProviders:
    """Generic provider bundle exposed to the feature-agnostic Orchestrator."""

    repo_root: Path
    key_tool: NikonFwKeyToolProvider
    envelope: EnvelopeProvider
    companion_tools: CompanionToolsProvider
    resource_providers: dict[str, ResourceProviderSpec] = field(default_factory=dict)
    _by_stage_id: dict[str, ResourceProviderSpec] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._by_stage_id = {
            spec.stage_id: spec for spec in self.resource_providers.values()
        }

    def resource_provider_for_stage(self, stage_id: str) -> ResourceProviderSpec | None:
        return self._by_stage_id.get(stage_id)

    def resource_provider_for_capability(
        self, capability_id: str
    ) -> ResourceProviderSpec | None:
        return self.resource_providers.get(capability_id)

    def unpack_package(
        self,
        package_path: Path,
        profile: FirmwareProfile,
    ) -> tuple[bytes, FirmwareArtifact]:
        return self.key_tool.extract_stock_main(
            package_path,
            expected_stock_pkg_sha256=profile.package_sha256,
            expected_stock_main_sha256=profile.stock_main_sha256,
        )

    def repack_package(
        self,
        final_main: bytes,
        stock_package_bytes: bytes,
        *,
        version: str,
    ) -> bytes:
        return self.envelope.repack(final_main, stock_package_bytes, version=version)

    def stage_contracts(self) -> tuple[BuildStageContract, ...]:
        return default_nikon_z8_r32_contracts(self.repo_root)

    def adapter_cache_options(self, adapter_id: str) -> dict[str, Any]:
        """Provide verified reusable upstream build cache options when present."""
        if adapter_id == "card_wav":
            ref_dir = (self.repo_root / "build" / "cardwav-ref").resolve()
            if (
                (ref_dir / "Z_8_0423.bin").is_file()
                and (ref_dir / "SHA256SUMS.txt").is_file()
                and (ref_dir / "manifest.json").is_file()
            ):
                return {"out_dir": str(ref_dir)}
        return {}

    def run_domain_audits(
        self,
        *,
        stock_main: bytes | None,
        base_main: bytes,
        final_image: bytes,
        knowledge: KnowledgeBase,
        plan: BuildPlan,
        transaction: BuildTransaction,
        integration_report: IntegrationReport | None,
        adapter_outputs: Mapping[str, AdapterOutput],
        feature_manifests: Mapping[str, FeatureManifest],
    ) -> list[AuditFinding]:
        """Run all applicable build-time binary integrity and domain audits."""
        del adapter_outputs, feature_manifests
        findings: list[AuditFinding] = []
        profile = knowledge.profile

        # 1. Boot copy end integrity & coverage over all injected VA ranges
        injected_va_ranges: list[tuple[int, int]] = []
        own_code_file_ranges: list[tuple[int, int]] = []
        for alloc in plan.allocations:
            addr = Address(alloc.address_space, alloc.start)
            va_start = profile.to_main_va(addr)
            va_end = va_start + alloc.size
            f_start = profile.to_file_offset(addr)
            f_end = f_start + alloc.size
            injected_va_ranges.append((va_start, va_end))
            own_code_file_ranges.append((f_start, f_end))

        findings.extend(
            check_boot_copy_end(
                base_main,
                final_image,
                knowledge,
                injected_va_ranges,
            )
        )

        integ_audits = (
            integration_report.audit_metadata.get("integrations", {})
            if integration_report is not None
            else {}
        )

        # 2. String ID & class table zero-zone audit (when text_resolver_chain ran)
        tc_meta = (integ_audits.get("text_resolver_chain") or {}).get("outcome_audit")
        if isinstance(tc_meta, Mapping) and "spaf_id" in tc_meta:
            spaf_id = int(str(tc_meta["spaf_id"]), 0)
            cw_first = int(str(tc_meta["cardwav_first"]), 0)
            cw_last_excl = int(str(tc_meta["cardwav_last_excl"]), 0)
            class_off = int(str(tc_meta["class_table_copy_offset"]), 0)

            spaf_scan_ranges: list[tuple[int, int]] = []
            for step in plan.active_steps():
                fid = step.modification.feature_id
                tag = step.modification.tag or ""
                if (
                    fid in ("spaf.single_point_subject_detection", "integration.spaf_relocation")
                    or (
                        fid == "integration.text_resolver_chain"
                        and ("cardwav" not in tag and "appended" not in tag and "head" not in tag)
                    )
                ):
                    if step.allocation is not None:
                        f0 = profile.to_file_offset(
                            Address(step.allocation.address_space, step.allocation.start)
                        )
                        spaf_scan_ranges.append((f0, f0 + step.allocation.size))
                    elif step.resolved_target is not None and step.resolved_target.size > 0:
                        f0 = profile.to_file_offset(
                            Address(
                                step.resolved_target.address_space,
                                step.resolved_target.offset,
                            )
                        )
                        spaf_scan_ranges.append((f0, f0 + step.resolved_target.size))

            findings.extend(
                check_new_string_ids(
                    final_image,
                    knowledge,
                    spaf_id=spaf_id,
                    cardwav_ids=range(cw_first, cw_last_excl),
                    class_table_copy_offset=class_off,
                    spaf_scan_ranges=spaf_scan_ranges,
                )
            )

        # 3. Extbank persistence integrity (when extbank_persistence ran)
        ext_meta = (integ_audits.get("extbank_persistence") or {}).get("outcome_audit")
        reloc_meta = (integ_audits.get("spaf_relocation") or {}).get("outcome_audit")
        if stock_main is not None and isinstance(ext_meta, Mapping) and ext_meta:
            arena_va_raw = ext_meta.get("arena_va") or (
                reloc_meta.get("arena_va") if isinstance(reloc_meta, Mapping) else None
            )
            if arena_va_raw is not None:
                arena_va = (
                    int(arena_va_raw, 0) if isinstance(arena_va_raw, str) else int(arena_va_raw)
                )
                findings.extend(
                    check_extbank_integrity(
                        stock_main,
                        final_image,
                        knowledge,
                        arena_va=arena_va,
                    )
                )

        # 4. Card-WAV continuous burst integrity (when cwburst ran)
        cw_meta = (integ_audits.get("cwburst") or {}).get("outcome_audit")
        if stock_main is not None and isinstance(cw_meta, Mapping) and "shim_a" in cw_meta:
            def _sym_va(sym_id: str) -> int:
                binding = knowledge.symbols.get(sym_id).require_verified_address(profile.profile_id)
                return profile.to_main_va(binding.address)

            gate1_va = _sym_va("hook.cardwav.burst_gate1")
            gate2_va = _sym_va("hook.cardwav.burst_gate2")
            frame_stop_va = _sym_va("nikon.capture.frame_stop")
            seq_end_va = _sym_va("nikon.capture.sequence_end")
            findings.extend(
                check_cwburst_integrity(
                    stock_main,
                    final_image,
                    knowledge,
                    shim_a_va=int(str(cw_meta["shim_a"]), 0),
                    shim_b_va=int(str(cw_meta["shim_b"]), 0),
                    shim_c_va=int(str(cw_meta["shim_c"]), 0),
                    gate1_va=gate1_va,
                    gate2_va=gate2_va,
                    kind_const_va=gate2_va + 8,
                    frame_stop_va=frame_stop_va,
                    seq_end_va=seq_end_va,
                )
            )

        # 5. Subject detection models applied & hash-verified (when any model step is active)
        expected_models: list[dict[str, Any]] = []
        for step in plan.active_steps():
            op = step.modification.operation
            if (
                step.modification.feature_id == MODEL_FEATURE_ID
                and isinstance(op, DataReplacement)
                and step.resolved_target is not None
            ):
                expected_models.append(
                    {
                        "id": step.modification.tag or step.modification.modification_id,
                        "offset": step.resolved_target.offset,
                        "size": op.payload_length or step.resolved_target.size,
                        "sha256": op.new_sha256,
                        "owner": step.modification.feature_id,
                    }
                )
        if expected_models:
            findings.extend(
                check_models_applied(
                    final_image,
                    transaction.applied_writes,
                    transaction.skipped_writes,
                    expected_models,
                )
            )

        # 6. RAM alias exclusion & census
        ram_findings, _census = check_ram_alias_census(
            final_image,
            knowledge,
            transaction.applied_writes,
            own_code_file_ranges,
        )
        findings.extend(ram_findings)

        # 7. Cross-layer VA pointer & DS neighborhood audit
        ds_own_owners = (
            "spaf",
            "spaf.single_point_subject_detection",
            "native.spaf_defaults",
            "integration.spaf_relocation",
            "integration.extbank_persistence",
            "integration.text_resolver_chain",
        )
        findings.extend(
            check_pointer_and_ds_audit(
                transaction.applied_writes,
                knowledge,
                ds_own_owners=ds_own_owners,
                image_len=len(final_image),
            )
        )

        return findings


def load_default_providers(repo_root: Path) -> WorkspaceProviders:
    """Instantiate all concrete tool and resource providers for the repository."""
    root = Path(repo_root).resolve()
    key_tool = NikonFwKeyToolProvider(root)
    envelope = EnvelopeProvider(root)
    companion = CompanionToolsProvider(root)
    models = Expeed7ModelsProvider(root)

    # Pull authoritative license/redistribution status from upstreams.lock.yaml
    lic = "NONE"
    redist = LicenseStatus.PERMISSION_REQUIRED
    try:
        up_mgr = UpstreamManager(root)
        up_entry = up_mgr.get_upstream(EXPEED7_MODELS_UPSTREAM_ID)
        lic = up_entry.license
        redist = up_entry.redistribution_status
    except (OSError, KeyError, ValueError):
        pass

    def _generate_models(
        *,
        stock_main: bytes,
        base_main: bytes,
        options: Mapping[str, Any],
        profile_id: str,
    ) -> list[Modification]:
        selection = {str(k): str(v) for k, v in options.items()} if options else None
        return models.generate_modifications(
            stock_main,
            base_main,
            selection=selection,
            profile_id=profile_id,
        )

    models_spec = ResourceProviderSpec(
        stage_id="expeed7_models",
        adapter_id="expeed7_models",
        capability_id=MODEL_FEATURE_ID,
        upstream_id=EXPEED7_MODELS_UPSTREAM_ID,
        upstream_revision=EXPEED7_MODELS_PIN,
        version="1.0.0",
        repository=EXPEED7_MODELS_REPOSITORY,
        license=lic,
        redistribution_status=redist,
        verify_fn=models.verify_upstream,
        generate_fn=_generate_models,
    )

    return WorkspaceProviders(
        repo_root=root,
        key_tool=key_tool,
        envelope=envelope,
        companion_tools=companion,
        resource_providers={MODEL_FEATURE_ID: models_spec},
    )


def list_all_feature_catalog(repo_root: Path) -> dict[str, list[dict[str, Any]]]:
    """Return a structured catalog of upstream adapters/providers, native features, and integrations."""
    from framework.integration.engine import IntegrationEngine
    from framework.modification.manifest import FeatureManager

    root = Path(repo_root).resolve()
    adapters = load_default_adapters(root)
    providers = load_default_providers(root)

    upstream_features: list[dict[str, Any]] = []
    for adapter in adapters.list_adapters():
        contract = adapter.contract
        for cap in contract.provides_capabilities:
            upstream_features.append(
                {
                    "feature_id": cap,
                    "source_type": "UPSTREAM_DERIVED",
                    "adapter_id": contract.adapter_id,
                    "adapter_type": contract.adapter_type.value,
                    "upstream_id": contract.upstream_id,
                    "upstream_revision": contract.upstream_revision,
                    "embedded_capabilities": list(contract.embeds_capabilities),
                }
            )
    for cap_id, rspec in sorted(providers.resource_providers.items()):
        upstream_features.append(
            {
                "feature_id": cap_id,
                "source_type": "UPSTREAM_DERIVED",
                "adapter_id": rspec.adapter_id,
                "adapter_type": "resource_provider",
                "upstream_id": rspec.upstream_id,
                "upstream_revision": rspec.upstream_revision,
                "license": rspec.license,
                "redistribution_status": rspec.redistribution_status.value,
            }
        )

    native_dir = root / "features" / "native"
    native_features: list[dict[str, Any]] = []
    if native_dir.is_dir():
        native_fm = FeatureManager(native_dir)
        for manifest in native_fm.list_features():
            native_features.append(
                {
                    "feature_id": manifest.feature_id,
                    "name": manifest.name,
                    "version": manifest.version,
                    "source_type": "MODFUSION_NATIVE",
                    "license": manifest.source.license,
                    "redistribution_status": manifest.source.redistribution_status.value,
                    "compatible_profiles": list(manifest.compatible_profiles),
                }
            )

    integrations: list[dict[str, Any]] = []
    integ_yaml = root / "integration" / "registry" / "integrations.yaml"
    if integ_yaml.is_file():
        eng = IntegrationEngine.from_yaml(integ_yaml)
        for spec in eng.specs:
            integrations.append(
                {
                    "integration_id": spec.integration_id,
                    "capability_id": spec.capability_id,
                    "source_type": "INTEGRATION_DERIVED",
                    "execution_order": spec.execution_order,
                    "strategy": spec.strategy,
                    "replaces_upstream_mods": spec.replaces_upstream_mods,
                    "alters_upstream_behavior": spec.alters_upstream_behavior,
                    "mandatory_when_features": list(spec.mandatory_when_features),
                    "composer_module": spec.composer_module,
                }
            )

    return {
        "upstream_features": upstream_features,
        "native_features": native_features,
        "integrations": integrations,
    }
