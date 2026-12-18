"""Hybrid Source/Binary Upstream Adapter for `NikonFirmwarePatch` v0.5.1."""

from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from adapters.common import diff_bytes
from adapters.providers import NikonFwKeyToolProvider
from framework.adapter.base import AdapterError, AdapterExecutionContext, AdapterOutput
from framework.adapter.contract import AdapterContract, AdapterValidationResult
from framework.capability.models import (
    CapabilityResolution,
    CapabilityResolutionStatus,
    CapabilitySpec,
)
from framework.core.artifacts import (
    EvidenceRecord,
    EvidenceStatus,
    ModificationSourceType,
    VerificationScope,
)
from framework.core.ids import sha256_bytes
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import ByteWrite
from framework.upstream.manager import UpstreamManager

from .parity import (
    FOUR_GROUP_PROFILE_KEY,
    GROUP_TO_CAPABILITY_ID,
    NFP_FEATURE_GROUPS,
    NFP_PINNED_COMMIT,
    NFP_REF_PACKAGE_SHA256,
    NFP_TOOLKIT_ZIP_PREFIX,
    NFP_TOOLKIT_ZIP_SHA256,
    NFP_UPSTREAM_ID,
    NFP_VERSION,
    STOCK_MAIN_SHA256,
    STOCK_MAIN_SIZE,
    STOCK_PACKAGE_SHA256,
    STOCK_PACKAGE_SIZE,
    audit_nfp_embedded_parity,
    classify_nfp_purpose,
    run_nfp_reference_build,
    verify_nfp_toolkit,
)

_ADAPTER_DIR = Path(__file__).resolve().parent
_NFP_REPO_URL = "https://github.com/XinmiaoZhao/NikonFirmwarePatch.git"
_NFP_LICENSE = "GPL-3.0-only"
_STOCK_PROFILE_ID = "nikon-z8-c3.11-stock"
_BASE_PROFILE_ID = "nikon-z8-c3.11-fenestra-r32"


def _load_capabilities_yaml(path: Path) -> tuple[CapabilitySpec, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = raw.get("capabilities") or raw.get("capability_catalog") or ()
    return tuple(CapabilitySpec.from_dict(dict(item)) for item in entries)


def _resolve_combinations_json(toolkit_info: dict[str, Any], work_dir: Path) -> Path:
    comb_str = toolkit_info.get("combinations_json_path")
    if comb_str and Path(comb_str).is_file():
        return Path(comb_str)
    zip_path = Path(toolkit_info["toolkit_zip_path"])
    member = f"{NFP_TOOLKIT_ZIP_PREFIX}/resources/combinations.json"
    out_path = Path(work_dir).resolve() / "nfp-combinations.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        out_path.write_bytes(zf.read(member))
    return out_path


class NikonFirmwarePatchAdapter:
    """Hybrid adapter for NikonFirmwarePatch v0.5.1 (embedded audit + standalone extraction)."""

    def __init__(self, repo_root: Path | None = None) -> None:
        self.repo_root = (
            Path(repo_root).resolve() if repo_root is not None else Path(__file__).resolve().parents[2]
        )
        self._contract = AdapterContract.from_yaml_file(_ADAPTER_DIR / "adapter.yaml")
        self._capabilities = _load_capabilities_yaml(_ADAPTER_DIR / "capabilities.yaml")

    @property
    def contract(self) -> AdapterContract:
        return self._contract

    @property
    def capabilities(self) -> tuple[CapabilitySpec, ...]:
        return self._capabilities

    def verify_upstream(self) -> AdapterValidationResult:
        """Verify pinned `refs/NikonFirmwarePatch` commit, clean worktree, toolkit zip, and 20 units."""
        failures: list[str] = []
        details: dict[str, Any] = {}

        manager = UpstreamManager(self.repo_root)
        up_res = manager.verify_upstream(NFP_UPSTREAM_ID, check_worktree=True)
        details["nikon_firmware_patch"] = up_res.to_dict()
        if not up_res.passed:
            failures.append(f"nikon_firmware_patch: {up_res.reason}")
        elif up_res.actual_commit != NFP_PINNED_COMMIT:
            failures.append(
                f"nikon_firmware_patch commit {up_res.actual_commit} != pinned {NFP_PINNED_COMMIT}"
            )

        try:
            toolkit_info = verify_nfp_toolkit(self.repo_root)
            details["toolkit"] = {
                "toolkit_zip_path": toolkit_info["toolkit_zip_path"],
                "toolkit_zip_sha256": toolkit_info["toolkit_zip_sha256"],
                "toolkit_zip_size": toolkit_info["toolkit_zip_size"],
                "unit_count": toolkit_info["unit_count"],
                "recipe_site_count": toolkit_info["recipe_site_count"],
                "feature_counts": toolkit_info["feature_counts"],
                "units": {k: v.to_dict() for k, v in toolkit_info["units"].items()},
            }
        except AdapterError as exc:
            failures.append(str(exc))

        passed = len(failures) == 0
        message = (
            f"NikonFirmwarePatch {NFP_VERSION} ({NFP_PINNED_COMMIT[:12]}), toolkit zip, "
            f"and all 20 compiled units verified"
            if passed
            else "; ".join(failures)
        )
        return AdapterValidationResult(
            check_id="nikon_firmware_patch.upstream_integrity",
            status=EvidenceStatus.VERIFIED if passed else EvidenceStatus.INVALID,
            passed=passed,
            message=message,
            details=details,
        )

    def _resolve_stock_inputs(
        self, context: AdapterExecutionContext, repo_root: Path
    ) -> tuple[Path, bytes]:
        stock_pkg_path = (
            Path(context.stock_package_path).resolve()
            if context.stock_package_path is not None
            else (repo_root / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin").resolve()
        )
        if not stock_pkg_path.is_file():
            raise AdapterError(f"stock package not found: {stock_pkg_path}")
        if stock_pkg_path.stat().st_size != STOCK_PACKAGE_SIZE:
            raise AdapterError(
                f"stock package size mismatch: {stock_pkg_path.stat().st_size} != {STOCK_PACKAGE_SIZE}"
            )
        if context.stock_main is not None:
            stock_main = bytes(context.stock_main)
            if len(stock_main) != STOCK_MAIN_SIZE:
                raise AdapterError(
                    f"stock MAIN size mismatch: {len(stock_main)} != {STOCK_MAIN_SIZE}"
                )
            if sha256_bytes(stock_main) != STOCK_MAIN_SHA256:
                raise AdapterError("stock MAIN SHA-256 mismatch against pinned C 3.11 stock")
            return stock_pkg_path, stock_main

        try:
            provider = NikonFwKeyToolProvider(repo_root)
            stock_main, _artifact = provider.extract_stock_main(
                stock_pkg_path,
                expected_stock_pkg_sha256=STOCK_PACKAGE_SHA256,
                expected_stock_main_sha256=STOCK_MAIN_SHA256,
            )
        except Exception as exc:
            raise AdapterError(f"failed to load/verify stock MAIN: {exc}") from exc
        return stock_pkg_path, stock_main

    def _extract_standalone_modifications(
        self,
        stock_main: bytes,
        nfp_main: bytes,
        combinations_json_path: Path,
    ) -> tuple[Modification, ...]:
        """Extract attributed `UPSTREAM_DERIVED` ByteWrite modifications reproducing `nfp_main`."""
        recipes = json.loads(combinations_json_path.read_text(encoding="utf-8"))
        profile = recipes["profiles"][FOUR_GROUP_PROFILE_KEY]
        all_patches = recipes["patches"]
        recipe_patches = [all_patches[idx] for idx in profile["patches"]]

        all_cap_ids = tuple(GROUP_TO_CAPABILITY_ID[g] for g in NFP_FEATURE_GROUPS)
        base_provenance = Provenance(
            source_project="NikonFirmwarePatch",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            upstream_id=NFP_UPSTREAM_ID,
            source_revision=NFP_PINNED_COMMIT,
            adapter_version=self._contract.version,
            asset_hashes={
                "nfp_v051_toolkit": NFP_TOOLKIT_ZIP_SHA256,
                "nfp_v051_reference_package": NFP_REF_PACKAGE_SHA256,
            },
            license=_NFP_LICENSE,
            analysis_references=(
                "upstreams/manifests/nikon_firmware_patch.yaml",
                "docs/analysis/nfp-parity-r32.md",
            ),
            source_repository=_NFP_REPO_URL,
        )

        scratch = bytearray(stock_main)
        mods: list[Modification] = []

        for entry in recipe_patches:
            off = int(str(entry["offset"]), 16)
            length = int(entry["bytes"])
            purpose = str(entry["purpose"])
            old_bytes = stock_main[off : off + length]
            new_bytes = nfp_main[off : off + length]
            if old_bytes == new_bytes:
                continue

            group = classify_nfp_purpose(purpose)
            if group in GROUP_TO_CAPABILITY_ID:
                cap_id = GROUP_TO_CAPABILITY_ID[group]
                feature_id = cap_id
                cap_ids: tuple[str, ...] = (cap_id,)
            else:
                feature_id = NFP_UPSTREAM_ID
                cap_ids = all_cap_ids

            scratch[off : off + length] = new_bytes
            mods.append(
                Modification(
                    modification_id=f"nfp.v051.recipe.{off:08x}",
                    feature_id=feature_id,
                    target=TargetSpec.from_file_offset(
                        off,
                        length,
                        expected_preimage_hex=old_bytes.hex() if length <= 64 else None,
                        expected_preimage_sha256=sha256_bytes(old_bytes),
                        expected_profile=_STOCK_PROFILE_ID,
                    ),
                    operation=ByteWrite(old_hex=old_bytes.hex(), new_hex=new_bytes.hex()),
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=cap_ids,
                    provenance=base_provenance,
                    tag=purpose,
                )
            )

        # Emit the 3 NFP reference identity windows cleanly before the safety diff sweep.
        identity_windows = (
            ("public_version", 0xEB29FC, 12, "NFP reference public version"),
            ("runtime", 0x14EAA90, 8, "NFP reference runtime identity"),
            ("trailer", len(stock_main) - 9, 8, "NFP reference trailer identity"),
        )
        for ident_name, off, length, desc in identity_windows:
            old_bytes = bytes(scratch[off : off + length])
            new_bytes = nfp_main[off : off + length]
            if old_bytes == new_bytes:
                continue
            scratch[off : off + length] = new_bytes
            mods.append(
                Modification(
                    modification_id=f"nfp.v051.identity.{ident_name}",
                    feature_id=NFP_UPSTREAM_ID,
                    target=TargetSpec.from_file_offset(
                        off,
                        length,
                        expected_preimage_hex=old_bytes.hex(),
                        expected_preimage_sha256=sha256_bytes(old_bytes),
                        expected_profile=_STOCK_PROFILE_ID,
                    ),
                    operation=ByteWrite(old_hex=old_bytes.hex(), new_hex=new_bytes.hex()),
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=all_cap_ids,
                    provenance=base_provenance,
                    tag=desc,
                )
            )

        # Safety sweep: capture any unexpected remaining diffs outside declared windows.
        trailing_spans = diff_bytes(bytes(scratch), nfp_main, tag_prefix="nfp_v051_extra")
        for span in trailing_spans:
            length = len(span.new)
            mods.append(
                Modification(
                    modification_id=f"nfp.v051.extra.{span.offset:08x}",
                    feature_id=NFP_UPSTREAM_ID,
                    target=TargetSpec.from_file_offset(
                        span.offset,
                        length,
                        expected_preimage_hex=span.old.hex() if length <= 64 else None,
                        expected_preimage_sha256=sha256_bytes(span.old),
                        expected_profile=_STOCK_PROFILE_ID,
                    ),
                    operation=ByteWrite(old_hex=span.old.hex(), new_hex=span.new.hex()),
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=all_cap_ids,
                    provenance=base_provenance,
                    tag=f"nfp_v051_extra:{span.tag}",
                )
            )

        mods.sort(
            key=lambda m: (
                m.target.address.value if m.target.address is not None else -1,
                m.modification_id,
            )
        )
        return tuple(mods)

    def execute(self, context: AdapterExecutionContext) -> AdapterOutput:
        """Execute NFP v0.5.1 in SKIPPED_EMBEDDED audit mode or standalone extraction mode."""
        repo_root = Path(context.repo_root).resolve()
        embedded_in_base = bool(context.options.get("embedded_in_base", False))

        requested_rev = context.options.get("requested_revision")
        if requested_rev is not None:
            cleaned_rev = str(requested_rev).strip().lower()
            if cleaned_rev != NFP_PINNED_COMMIT:
                raise AdapterError(
                    f"unsupported NikonFirmwarePatch revision {requested_rev!r}; "
                    f"only pinned {NFP_VERSION} ({NFP_PINNED_COMMIT}) is supported"
                )

        toolkit_info = verify_nfp_toolkit(repo_root)
        units_summary = {name: info.to_dict() for name, info in toolkit_info["units"].items()}
        now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

        validations: list[AdapterValidationResult] = [
            AdapterValidationResult(
                check_id="nikon_firmware_patch.toolkit_integrity",
                status=EvidenceStatus.VERIFIED,
                passed=True,
                message=(
                    f"verified NikonFirmwarePatch {NFP_VERSION} toolkit zip "
                    f"({toolkit_info['unit_count']} units, {toolkit_info['recipe_site_count']} sites)"
                ),
                details={
                    "toolkit_zip_sha256": toolkit_info["toolkit_zip_sha256"],
                    "unit_count": toolkit_info["unit_count"],
                    "recipe_site_count": toolkit_info["recipe_site_count"],
                    "feature_counts": toolkit_info["feature_counts"],
                },
            )
        ]
        evidence: list[EvidenceRecord] = []

        if embedded_in_base:
            resolutions = {
                spec.capability_id: CapabilityResolution(
                    capability_id=spec.capability_id,
                    status=CapabilityResolutionStatus.SKIPPED_EMBEDDED,
                    provider_id=self._contract.adapter_id,
                    embedded_by_provider="fenestra_z8",
                    original_upstream_id=NFP_UPSTREAM_ID,
                    original_revision=NFP_PINNED_COMMIT,
                    embedded_upstream_id=NFP_UPSTREAM_ID,
                    embedded_revision=NFP_PINNED_COMMIT,
                    embedded_in_artifact="fenestra_base_main",
                    implementation_identity=spec.implementation_identity,
                    equivalence_evidence=spec.equivalence_evidence,
                    verification_status=EvidenceStatus.VERIFIED,
                    reason=(
                        f"{spec.capability_id} is already embedded in fenestra_base_main "
                        f"at matching revision {NFP_UPSTREAM_ID}@{NFP_PINNED_COMMIT}; "
                        f"emitting zero duplicate byte writes while preserving NFP v0.5.1 provenance"
                    ),
                ).to_dict()
                for spec in self._capabilities
            }

            metadata: dict[str, Any] = {
                "execution_mode": CapabilityResolutionStatus.SKIPPED_EMBEDDED.value,
                "embedded_in_base": True,
                "upstream_version": NFP_VERSION,
                "upstream_revision": NFP_PINNED_COMMIT,
                "toolkit_zip_sha256": toolkit_info["toolkit_zip_sha256"],
                "unit_count": toolkit_info["unit_count"],
                "units": units_summary,
                "feature_groups": list(NFP_FEATURE_GROUPS),
                "recipe_site_count": toolkit_info["recipe_site_count"],
                "capability_resolutions": resolutions,
            }

            if context.options.get("run_parity_audit", False):
                if context.base_main is None:
                    raise AdapterError("base_main is required when run_parity_audit=True")
                stock_pkg_path, stock_main = self._resolve_stock_inputs(context, repo_root)
                _nfp_pkg_bytes, nfp_main = run_nfp_reference_build(
                    repo_root, stock_pkg_path, context.work_dir
                )
                comb_path = _resolve_combinations_json(toolkit_info, context.work_dir)
                parity = audit_nfp_embedded_parity(
                    stock_main, context.base_main, nfp_main, comb_path
                )
                if parity.uncovered_count != 0:
                    raise AdapterError(
                        f"NFP embedded parity audit failed with {parity.uncovered_count} "
                        f"uncovered sites: {parity.uncovered_offsets[:10]}"
                    )
                metadata["parity_summary"] = parity.to_dict()
                metadata["nfp_ref_package_sha256"] = NFP_REF_PACKAGE_SHA256
                validations.append(
                    AdapterValidationResult(
                        check_id="nikon_firmware_patch.embedded_parity_audit",
                        status=EvidenceStatus.VERIFIED,
                        passed=True,
                        message=(
                            f"1,323-site parity audit passed: {parity.covered_count} covered, "
                            f"{parity.nfp_noop_count} nfp_noop, {parity.uncovered_count} uncovered, "
                            f"{parity.diverging_count} relocated diverging"
                        ),
                        details=parity.to_dict(),
                    )
                )
                evidence.append(
                    EvidenceRecord(
                        evidence_id="ev.nikon_firmware_patch.v051.r32_parity",
                        profile_id=_BASE_PROFILE_ID,
                        conclusion=(
                            f"NFP {NFP_VERSION} embedded parity verified against base MAIN: "
                            f"{parity.total_sites} total, {parity.covered_count} covered, "
                            f"{parity.nfp_noop_count} nfp_noop, 0 uncovered, "
                            f"{parity.diverging_count} relocated diverging"
                        ),
                        status=EvidenceStatus.VERIFIED,
                        scope=VerificationScope.BINARY_DIFF,
                        image_sha256=sha256_bytes(context.base_main),
                        tool_version=self._contract.version,
                        timestamp=now_iso,
                        source="adapters.nikon_firmware_patch.NikonFirmwarePatchAdapter",
                        references=(
                            "upstreams/manifests/nikon_firmware_patch.yaml",
                            "docs/analysis/nfp-parity-r32.md",
                        ),
                    )
                )

            return AdapterOutput(
                adapter_id=self._contract.adapter_id,
                adapter_version=self._contract.version,
                upstream_id=self._contract.upstream_id,
                upstream_revision=self._contract.upstream_revision,
                modifications=(),
                capabilities=self._capabilities,
                embedded_capabilities=(),
                validation_results=tuple(validations),
                evidence=tuple(evidence),
                metadata=metadata,
            )

        # Standalone extraction path against pristine stock MAIN
        stock_pkg_path, stock_main = self._resolve_stock_inputs(context, repo_root)
        _nfp_pkg_bytes, nfp_main = run_nfp_reference_build(
            repo_root, stock_pkg_path, context.work_dir
        )
        comb_path = _resolve_combinations_json(toolkit_info, context.work_dir)
        modifications = self._extract_standalone_modifications(
            stock_main, nfp_main, comb_path
        )

        validations.append(
            AdapterValidationResult(
                check_id="nikon_firmware_patch.standalone_extraction",
                status=EvidenceStatus.VERIFIED,
                passed=True,
                message=(
                    f"extracted {len(modifications)} UPSTREAM_DERIVED ByteWrite modifications "
                    f"from NikonFirmwarePatch {NFP_VERSION} reference build"
                ),
                details={
                    "modification_count": len(modifications),
                    "nfp_ref_package_sha256": NFP_REF_PACKAGE_SHA256,
                    "nfp_main_sha256": sha256_bytes(nfp_main),
                },
            )
        )
        evidence.append(
            EvidenceRecord(
                evidence_id="ev.nikon_firmware_patch.v051.standalone_extract",
                profile_id=_STOCK_PROFILE_ID,
                conclusion=(
                    f"Extracted {len(modifications)} verified UPSTREAM_DERIVED ByteWrite "
                    f"modifications from NFP {NFP_VERSION} reference Z_8_0408.bin"
                ),
                status=EvidenceStatus.VERIFIED,
                scope=VerificationScope.OFFLINE_BUILD,
                image_sha256=sha256_bytes(nfp_main),
                tool_version=self._contract.version,
                timestamp=now_iso,
                source="adapters.nikon_firmware_patch.NikonFirmwarePatchAdapter",
                references=("upstreams/manifests/nikon_firmware_patch.yaml",),
            )
        )

        return AdapterOutput(
            adapter_id=self._contract.adapter_id,
            adapter_version=self._contract.version,
            upstream_id=self._contract.upstream_id,
            upstream_revision=self._contract.upstream_revision,
            modifications=modifications,
            capabilities=self._capabilities,
            embedded_capabilities=(),
            validation_results=tuple(validations),
            evidence=tuple(evidence),
            metadata={
                "execution_mode": CapabilityResolutionStatus.ACTIVE.value,
                "embedded_in_base": False,
                "upstream_version": NFP_VERSION,
                "upstream_revision": NFP_PINNED_COMMIT,
                "toolkit_zip_sha256": toolkit_info["toolkit_zip_sha256"],
                "nfp_ref_package_sha256": NFP_REF_PACKAGE_SHA256,
                "nfp_main_sha256": sha256_bytes(nfp_main),
                "unit_count": toolkit_info["unit_count"],
                "units": units_summary,
                "feature_groups": list(NFP_FEATURE_GROUPS),
                "recipe_site_count": toolkit_info["recipe_site_count"],
                "modification_count": len(modifications),
            },
        )
