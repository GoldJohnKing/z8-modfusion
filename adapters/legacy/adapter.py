"""Legacy Adapter wrapping existing z8aio WriteSets & Phase 0 diff comparator (Spec 11.3)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from framework.core.artifacts import Address, AddressSpace, LicenseStatus
from framework.core.context import BuildContext
from framework.core.ids import deterministic_id, sha256_bytes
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
class LegacyWriteSetAdapter:
    """Bridges legacy `z8aio.writeset.Write` objects into declarative ModFusion Next Modifications.

    Per Spec 11.3:
    - Attaches unified owner & provenance.
    - Preserves exact byte-level & preimage-level constraints.
    - Never fabricates semantic invariants that the legacy patch does not provide.
    """

    source: AdapterInput
    writes: list[Any]  # Iterable of objects with (offset, old, new, owner, tag)
    capabilities_note: str = "legacy-byte-only: semantic effects undeclared"

    def identify(self, source: AdapterInput) -> bool:
        return source.feature_id == self.source.feature_id

    def describe(self, source: AdapterInput) -> FeatureDescriptor:
        return FeatureDescriptor(
            feature_id=self.source.feature_id,
            name=f"Legacy Adapter ({self.source.feature_id})",
            version="0.1.0-legacy",
            category="legacy-adapter",
            source=FeatureSource(
                repository=self.source.repository,
                revision=self.source.revision,
                license=self.source.license,
                redistribution_status=LicenseStatus.UNKNOWN,
            ),
        )

    def resolve_targets(self, context: BuildContext) -> list[ResolvedTarget]:
        out: list[ResolvedTarget] = []
        for w in self.writes:
            out.append(
                ResolvedTarget(
                    symbol_id=None,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=int(w.offset),
                    size=len(w.new),
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    evidence_ids=(f"legacy:{w.owner}:{w.tag}",),
                    preimage_sha256=sha256_bytes(w.old),
                    profile_id=context.profile.profile_id,
                )
            )
        return out

    def generate_modifications(self, context: BuildContext) -> list[Modification]:
        mods: list[Modification] = []
        prov = Provenance(
            source_project=self.source.feature_id,
            source_revision=self.source.revision or None,
            source_repository=self.source.repository or None,
            license=self.source.license,
            notes=self.capabilities_note,
        )
        for idx, w in enumerate(self.writes):
            mid = deterministic_id(
                f"legacy.{self.source.feature_id}",
                {"idx": idx, "offset": int(w.offset), "tag": str(w.tag), "len": len(w.new)},
            )
            if not w.old:
                op = ResourceAppend(
                    resource_id=f"{self.source.feature_id}:append:{idx}:{w.tag}",
                    data_hex=bytes(w.new).hex(),
                    target_offset=int(w.offset),
                )
                target = TargetSpec.from_file_offset(
                    int(w.offset), len(w.new), allow_append=True
                )
            else:
                op = ByteReplace(
                    old_hex=bytes(w.old).hex(),
                    new_hex=bytes(w.new).hex(),
                )
                target = TargetSpec(
                    method=LocatorMethod.EXACT_ADDRESS.value,
                    address=Address(AddressSpace.FILE_OFFSET.value, int(w.offset)),
                    size=len(w.new),
                    expected_profile=context.profile.profile_id,
                    expected_preimage_hex=bytes(w.old).hex(),
                )
            mods.append(
                Modification(
                    modification_id=mid,
                    feature_id=self.source.feature_id,
                    target=target,
                    operation=op,
                    constraints=(f"profile:{context.profile.profile_id}", "legacy-semantic-unverified"),
                    conflict_policy="REJECT",
                    provenance=prov,
                    verification=("preimage-check",),
                    tag=str(w.tag),
                )
            )
        return mods

    def validate(self, context: BuildContext) -> list[ValidationResult]:
        return [
            ValidationResult(
                test_id=f"legacy.{self.source.feature_id}.preimage",
                level=ValidationLevel.V0,
                status=ValidationStatus.PASS,
                message=f"Wrapped {len(self.writes)} legacy writes with preimage constraints",
                feature_id=self.source.feature_id,
                profile_id=context.profile.profile_id,
            )
        ]

    def get_tests(self) -> list[TestSpec]:
        return [
            TestSpec(
                test_id=f"legacy.{self.source.feature_id}.preimage",
                feature_id=self.source.feature_id,
                level=ValidationLevel.V0,
            )
        ]


def compare_binary_images(
    legacy_image: bytes,
    next_image: bytes,
    *,
    max_diff_samples: int = 32,
) -> dict[str, Any]:
    """Phase 0 differential comparator between legacy compose output and ModFusion Next output."""
    same_len = len(legacy_image) == len(next_image)
    common = min(len(legacy_image), len(next_image))
    diff_spans: list[dict[str, Any]] = []
    in_diff = False
    start = 0
    total_diff_bytes = abs(len(legacy_image) - len(next_image))

    for i in range(common):
        if legacy_image[i] != next_image[i]:
            total_diff_bytes += 1
            if not in_diff:
                in_diff = True
                start = i
        elif in_diff:
            in_diff = False
            if len(diff_spans) < max_diff_samples:
                diff_spans.append(
                    {
                        "offset": hex(start),
                        "length": i - start,
                        "legacy_hex": legacy_image[start : min(i, start + 16)].hex(),
                        "next_hex": next_image[start : min(i, start + 16)].hex(),
                    }
                )
    if in_diff and len(diff_spans) < max_diff_samples:
        diff_spans.append(
            {
                "offset": hex(start),
                "length": common - start,
                "legacy_hex": legacy_image[start : min(common, start + 16)].hex(),
                "next_hex": next_image[start : min(common, start + 16)].hex(),
            }
        )

    return {
        "identical": same_len and total_diff_bytes == 0,
        "legacy_size": len(legacy_image),
        "next_size": len(next_image),
        "legacy_sha256": sha256_bytes(legacy_image),
        "next_sha256": sha256_bytes(next_image),
        "total_diff_bytes": total_diff_bytes,
        "diff_spans_sample": diff_spans,
    }


def writes_from_iterable(items: Iterable[Any]) -> list[Any]:
    return list(items)
