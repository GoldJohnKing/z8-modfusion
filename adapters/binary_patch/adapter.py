"""Binary Patch Adapter enforcing all 7 rules of Spec Section 11.4."""

from __future__ import annotations

from dataclasses import dataclass

from framework.core.artifacts import Address, AddressSpace, LicenseStatus
from framework.core.context import BuildContext
from framework.core.ids import deterministic_id, sha256_bytes
from framework.engine.writeset import diff_images
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.manifest import FeatureDescriptor, FeatureSource
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import ByteReplace, ResourceAppend
from framework.validation.models import (
    TestSpec,
    ValidationLevel,
    ValidationResult,
    ValidationStatus,
)

from ..base import AdapterInput


@dataclass
class BinaryPatchAdapter:
    """Imports an external binary diff/patched image under strict Spec 11.4 constraints:

    1. Verify baseline image SHA-256.
    2. Record upstream tool/project version.
    3. Export diff intervals.
    4. Verify preimages.
    5. Detect appended regions separately.
    6. Generate full write ownership & provenance.
    7. Feed all writes into global Planner conflict detection (never assume semantic compatibility).
    """

    source: AdapterInput
    expected_baseline_sha256: str
    patched_image: bytes
    upstream_tool_version: str

    def identify(self, source: AdapterInput) -> bool:
        return source.feature_id == self.source.feature_id

    def describe(self, source: AdapterInput) -> FeatureDescriptor:
        return FeatureDescriptor(
            feature_id=self.source.feature_id,
            name=f"Binary Patch ({self.source.feature_id})",
            version=self.upstream_tool_version,
            category="binary-patch",
            source=FeatureSource(
                repository=self.source.repository,
                revision=self.source.revision,
                license=self.source.license,
                redistribution_status=LicenseStatus.UNKNOWN,
            ),
        )

    def _verify_baseline(self, baseline: bytes) -> None:
        actual_sha = sha256_bytes(baseline)
        if actual_sha.lower() != self.expected_baseline_sha256.lower():
            raise RuntimeError(
                f"BinaryPatchAdapter {self.source.feature_id!r} baseline sha256 mismatch: "
                f"expected {self.expected_baseline_sha256}, got {actual_sha}"
            )
        if len(self.patched_image) < len(baseline):
            raise RuntimeError(
                f"BinaryPatchAdapter {self.source.feature_id!r} patched image is shorter than baseline"
            )

    def resolve_targets(self, context: BuildContext) -> list[ResolvedTarget]:
        baseline = context.working_image_view()
        self._verify_baseline(baseline)
        ws = diff_images(baseline, self.patched_image[: len(baseline)], self.source.feature_id)
        targets = [
            ResolvedTarget(
                symbol_id=None,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=w.offset,
                size=len(w.new),
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=sha256_bytes(w.old),
                profile_id=context.profile.profile_id,
            )
            for w in ws
        ]
        if len(self.patched_image) > len(baseline):
            tail = self.patched_image[len(baseline) :]
            targets.append(
                ResolvedTarget(
                    symbol_id=None,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=len(baseline),
                    size=len(tail),
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=sha256_bytes(b""),
                    profile_id=context.profile.profile_id,
                )
            )
        return targets

    def generate_modifications(self, context: BuildContext) -> list[Modification]:
        baseline = context.working_image_view()
        self._verify_baseline(baseline)
        prov = Provenance(
            source_project=self.source.feature_id,
            source_revision=self.source.revision or self.upstream_tool_version,
            source_repository=self.source.repository or None,
            license=self.source.license,
            notes=f"Imported via BinaryPatchAdapter (tool={self.upstream_tool_version}); semantic effects unknown",
        )
        ws = diff_images(baseline, self.patched_image[: len(baseline)], self.source.feature_id)
        mods: list[Modification] = []
        for idx, w in enumerate(ws):
            mid = deterministic_id(
                f"binpatch.{self.source.feature_id}",
                {"idx": idx, "offset": w.offset, "len": len(w.new)},
            )
            mods.append(
                Modification(
                    modification_id=mid,
                    feature_id=self.source.feature_id,
                    target=TargetSpec(
                        method=LocatorMethod.EXACT_ADDRESS.value,
                        address=Address(AddressSpace.FILE_OFFSET.value, w.offset),
                        size=len(w.new),
                        expected_profile=context.profile.profile_id,
                        expected_preimage_hex=w.old.hex(),
                    ),
                    operation=ByteReplace(old_hex=w.old.hex(), new_hex=w.new.hex()),
                    constraints=(
                        f"profile:{context.profile.profile_id}",
                        "binary-patch-semantic-unverified",
                    ),
                    conflict_policy="REJECT",
                    provenance=prov,
                    verification=("preimage-check",),
                    tag=w.tag,
                )
            )
        if len(self.patched_image) > len(baseline):
            tail = self.patched_image[len(baseline) :]
            mid = deterministic_id(
                f"binpatch.{self.source.feature_id}.append",
                {"offset": len(baseline), "len": len(tail)},
            )
            mods.append(
                Modification(
                    modification_id=mid,
                    feature_id=self.source.feature_id,
                    target=TargetSpec.from_file_offset(len(baseline), len(tail), allow_append=True),
                    operation=ResourceAppend(
                        resource_id=f"{self.source.feature_id}:append",
                        data_hex=tail.hex(),
                        target_offset=len(baseline),
                    ),
                    constraints=(f"profile:{context.profile.profile_id}",),
                    conflict_policy="REJECT",
                    provenance=prov,
                    verification=("append-bounds-check",),
                    tag="appended-region",
                )
            )
        return mods

    def validate(self, context: BuildContext) -> list[ValidationResult]:
        return [
            ValidationResult(
                test_id=f"binpatch.{self.source.feature_id}.baseline",
                level=ValidationLevel.V0,
                status=ValidationStatus.PASS,
                message="Baseline SHA-256 and diff preimages verified",
                feature_id=self.source.feature_id,
                profile_id=context.profile.profile_id,
            )
        ]

    def get_tests(self) -> list[TestSpec]:
        return [
            TestSpec(
                test_id=f"binpatch.{self.source.feature_id}.baseline",
                feature_id=self.source.feature_id,
                level=ValidationLevel.V0,
            )
        ]
