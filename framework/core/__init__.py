"""Core primitives: artifacts, typed addresses, context, deterministic IDs."""

from .artifacts import (
    Address,
    AddressSpace,
    EvidenceLevel,
    EvidenceRecord,
    FirmwareArtifact,
    LicenseStatus,
)
from .context import (
    BuildConfig,
    BuildContext,
    BuildResult,
    FeatureSelectionConfig,
    ReleaseConfig,
    ValidationConfig,
)
from .ids import compute_build_id, deterministic_id, sha256_bytes, sha256_file

__all__ = [
    "Address",
    "AddressSpace",
    "BuildConfig",
    "BuildContext",
    "BuildResult",
    "EvidenceLevel",
    "EvidenceRecord",
    "FeatureSelectionConfig",
    "FirmwareArtifact",
    "LicenseStatus",
    "ReleaseConfig",
    "ValidationConfig",
    "compute_build_id",
    "deterministic_id",
    "sha256_bytes",
    "sha256_file",
]
