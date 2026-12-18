"""Unified Resource Registry, FKB-driven CodeAllocator, HookRegistry, and IdAllocator."""

from .code_allocator import (
    ARM64_BRANCH_RANGE,
    AllocationPolicy,
    CodeAllocator,
    CodeRegionPolicy,
    CodeSlotPolicy,
    StringIdSlotPolicy,
)
from .hook_registry import (
    HookConflictError,
    HookContract,
    HookEntry,
    HookMode,
    HookParticipant,
    HookRegistry,
)
from .id_allocator import IdAllocation, IdAllocator
from .registry import (
    Allocation,
    OccupancyMap,
    ResourceConflictError,
    ResourceKind,
    ResourceRegistry,
)

__all__ = [
    "ARM64_BRANCH_RANGE",
    "Allocation",
    "AllocationPolicy",
    "CodeAllocator",
    "CodeRegionPolicy",
    "CodeSlotPolicy",
    "HookConflictError",
    "HookContract",
    "HookEntry",
    "HookMode",
    "HookParticipant",
    "HookRegistry",
    "IdAllocation",
    "IdAllocator",
    "OccupancyMap",
    "ResourceConflictError",
    "ResourceKind",
    "ResourceRegistry",
    "StringIdSlotPolicy",
]
