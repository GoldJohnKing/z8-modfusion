"""Upstream & Legacy Adapter layer (Spec Section 11)."""

from .base import AdapterInput, FeatureAdapter
from .binary_patch.adapter import BinaryPatchAdapter
from .legacy.adapter import LegacyWriteSetAdapter, compare_binary_images
from .registry import (
    ResourceProviderSpec,
    WorkspaceProviders,
    list_all_feature_catalog,
    load_default_adapters,
    load_default_providers,
)
from .upstream.profile_adapter import FirmwareProfileAdapter

__all__ = [
    "AdapterInput",
    "BinaryPatchAdapter",
    "FeatureAdapter",
    "FirmwareProfileAdapter",
    "LegacyWriteSetAdapter",
    "ResourceProviderSpec",
    "WorkspaceProviders",
    "compare_binary_images",
    "list_all_feature_catalog",
    "load_default_adapters",
    "load_default_providers",
]
