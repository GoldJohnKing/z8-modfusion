"""NikonFirmwarePatch v0.5.1 Hybrid Source/Binary Adapter and 1,323-site Parity Audit."""

from .adapter import NikonFirmwarePatchAdapter
from .parity import (
    FOUR_GROUP_PROFILE_KEY,
    GROUP_TO_CAPABILITY_ID,
    NFP_FEATURE_GROUPS,
    NFP_PINNED_COMMIT,
    NFP_REF_PACKAGE_SHA256,
    NFP_TOOLKIT_ZIP_SHA256,
    NFP_TOOLKIT_ZIP_SIZE,
    NFP_VERSION,
    NfpParitySummary,
    NfpUnitInfo,
    audit_nfp_embedded_parity,
    classify_nfp_purpose,
    run_nfp_reference_build,
    verify_nfp_toolkit,
)

__all__ = [
    "FOUR_GROUP_PROFILE_KEY",
    "GROUP_TO_CAPABILITY_ID",
    "NFP_FEATURE_GROUPS",
    "NFP_PINNED_COMMIT",
    "NFP_REF_PACKAGE_SHA256",
    "NFP_TOOLKIT_ZIP_SHA256",
    "NFP_TOOLKIT_ZIP_SIZE",
    "NFP_VERSION",
    "NfpParitySummary",
    "NfpUnitInfo",
    "NikonFirmwarePatchAdapter",
    "audit_nfp_embedded_parity",
    "classify_nfp_purpose",
    "run_nfp_reference_build",
    "verify_nfp_toolkit",
]
