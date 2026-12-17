"""Firmware Knowledge Base (FKB): profiles, semantic symbols, structures, regions, and locators."""

from .locator import LocatorError, LocatorMethod, ResolvedTarget, TargetLocator
from .profile import (
    AddressSpaceSpec,
    ComponentSpec,
    FirmwareProfile,
    ProfileIdentificationError,
    ProfileRegistry,
    identify_firmware,
    load_firmware_profile,
)
from .structures import (
    FirmwareDiff,
    KnowledgeBase,
    RegionDef,
    RegionPermissions,
    StructureDef,
    StructureFieldDef,
)
from .symbols import (
    SemanticSymbol,
    SymbolAddress,
    SymbolKind,
    SymbolRegistry,
    SymbolSemantics,
    SymbolSignature,
)

__all__ = [
    "AddressSpaceSpec",
    "ComponentSpec",
    "FirmwareDiff",
    "FirmwareProfile",
    "KnowledgeBase",
    "LocatorError",
    "LocatorMethod",
    "ProfileIdentificationError",
    "ProfileRegistry",
    "RegionDef",
    "RegionPermissions",
    "ResolvedTarget",
    "SemanticSymbol",
    "StructureDef",
    "StructureFieldDef",
    "SymbolAddress",
    "SymbolKind",
    "SymbolRegistry",
    "SymbolSemantics",
    "SymbolSignature",
    "TargetLocator",
    "identify_firmware",
    "load_firmware_profile",
]
