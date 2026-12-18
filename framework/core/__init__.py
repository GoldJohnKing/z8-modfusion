"""Core primitives: canonical vocabularies, artifacts, typed addresses, context, deterministic IDs."""

from .artifacts import (
    Address,
    AddressSpace,
    CompatibilityStatus,
    ConflictClassification,
    EvidenceRecord,
    EvidenceStatus,
    FirmwareArtifact,
    LicenseStatus,
    ModificationSourceType,
    VerificationScope,
)
from .context import (
    BuildConfig,
    BuildContext,
    BuildResult,
    FeatureSelectionConfig,
    OutputConfig,
    ReleaseConfig,
    UpstreamSelection,
    ValidationConfig,
)
from .ids import compute_build_id, deterministic_id, sha256_bytes, sha256_file

__all__ = [
    "Address",
    "AddressSpace",
    "BuildConfig",
    "BuildContext",
    "BuildResult",
    "CompatibilityStatus",
    "ConflictClassification",
    "EvidenceRecord",
    "EvidenceStatus",
    "FeatureSelectionConfig",
    "FirmwareArtifact",
    "LicenseStatus",
    "ModificationSourceType",
    "OutputConfig",
    "ReleaseConfig",
    "UpstreamSelection",
    "ValidationConfig",
    "VerificationScope",
    "compute_build_id",
    "deterministic_id",
    "sha256_bytes",
    "sha256_file",
]
