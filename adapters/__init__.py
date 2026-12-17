"""Upstream & Legacy Adapter layer (Spec Section 11)."""

from .base import AdapterInput, FeatureAdapter
from .binary_patch.adapter import BinaryPatchAdapter
from .legacy.adapter import LegacyWriteSetAdapter, compare_binary_images
from .upstream.profile_adapter import FirmwareProfileAdapter

__all__ = [
    "AdapterInput",
    "BinaryPatchAdapter",
    "FeatureAdapter",
    "FirmwareProfileAdapter",
    "LegacyWriteSetAdapter",
    "compare_binary_images",
]
