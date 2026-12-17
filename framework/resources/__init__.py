"""Unified Resource Registry, Code Allocator, Hook Registry, and ID Allocator (Spec Section 8)."""

from .code_allocator import CodeAllocator
from .hook_registry import (
    ChainBuilder,
    HookChainPlan,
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
    "Allocation",
    "ChainBuilder",
    "CodeAllocator",
    "HookChainPlan",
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
]
