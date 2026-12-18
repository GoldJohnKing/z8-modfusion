"""Unified ResourceRegistry and global OccupancyMap (Master Prompt §3.15)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from ..core.artifacts import AddressSpace
from ..core.ids import deterministic_id, sha256_bytes

if TYPE_CHECKING:
    from .code_allocator import AllocationPolicy


class ResourceConflictError(RuntimeError):
    """Raised when a resource allocation overlaps, exceeds bounds, or violates constraints."""


class ResourceKind(StrEnum):
    CODE_CAVE = "CODE_CAVE"
    HOOK_TRAMPOLINE = "HOOK_TRAMPOLINE"
    DATA_REGION = "DATA_REGION"
    STRING_ID = "STRING_ID"
    MENU_ID = "MENU_ID"
    MODULE_ID = "MODULE_ID"
    SETTINGS_STORAGE = "SETTINGS_STORAGE"
    MODEL_PAYLOAD_SLOT = "MODEL_PAYLOAD_SLOT"
    RUNTIME_STATE = "RUNTIME_STATE"
    BOOT_COPY_RANGE = "BOOT_COPY_RANGE"


@dataclass(frozen=True)
class Allocation:
    """Immutable record of a single allocated resource slice with VA & file offset accessors."""

    allocation_id: str
    resource_id: str
    kind: ResourceKind
    owner_feature: str
    modification_id: str
    address_space: str
    start: int
    end: int
    region_id: str | None = None
    alignment: int = 16
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def size(self) -> int:
        return self.end - self.start

    @property
    def va(self) -> int | None:
        if AddressSpace.normalize(self.address_space) == AddressSpace.MAIN_VA.value:
            return self.start
        raw = self.metadata.get("va")
        if raw is None:
            return None
        return int(raw, 0) if isinstance(raw, str) else int(raw)

    @property
    def file_offset(self) -> int | None:
        if AddressSpace.normalize(self.address_space) == AddressSpace.FILE_OFFSET.value:
            return self.start
        raw = self.metadata.get("file_offset")
        if raw is None:
            return None
        return int(raw, 0) if isinstance(raw, str) else int(raw)

    @property
    def file_end(self) -> int | None:
        off = self.file_offset
        return (off + self.size) if off is not None else None

    def overlaps(self, other: Allocation) -> bool:
        return (
            self.address_space == other.address_space
            and self.start < other.end
            and other.start < self.end
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "allocation_id": self.allocation_id,
            "resource_id": self.resource_id,
            "kind": self.kind.value,
            "owner_feature": self.owner_feature,
            "modification_id": self.modification_id,
            "address_space": self.address_space,
            "start": hex(self.start),
            "end": hex(self.end),
            "size": self.size,
            "region_id": self.region_id,
            "alignment": self.alignment,
            "metadata": dict(self.metadata),
        }


class OccupancyMap:
    """Global occupancy map preventing any overlapping allocations across address spaces."""

    def __init__(self) -> None:
        self._allocations: dict[str, Allocation] = {}
        self._by_resource_id: dict[str, Allocation] = {}

    def record(self, alloc: Allocation) -> None:
        if alloc.end <= alloc.start:
            raise ResourceConflictError(
                f"allocation {alloc.resource_id!r} has non-positive size "
                f"[{alloc.start:#x}, {alloc.end:#x})"
            )
        if alloc.resource_id in self._by_resource_id:
            raise ResourceConflictError(
                f"duplicate resource_id allocation: {alloc.resource_id!r}"
            )
        for existing in self._allocations.values():
            if alloc.overlaps(existing):
                raise ResourceConflictError(
                    f"allocation {alloc.resource_id!r} ({alloc.owner_feature}) "
                    f"[{alloc.start:#x}, {alloc.end:#x}) in {alloc.address_space} "
                    f"overlaps {existing.resource_id!r} ({existing.owner_feature}) "
                    f"[{existing.start:#x}, {existing.end:#x})"
                )
        self._allocations[alloc.allocation_id] = alloc
        self._by_resource_id[alloc.resource_id] = alloc

    def get(self, resource_id: str) -> Allocation:
        if resource_id not in self._by_resource_id:
            raise KeyError(f"no allocation for resource_id {resource_id!r}")
        return self._by_resource_id[resource_id]

    def has(self, resource_id: str) -> bool:
        return resource_id in self._by_resource_id

    def allocations_in(self, address_space: str) -> list[Allocation]:
        return sorted(
            (a for a in self._allocations.values() if a.address_space == address_space),
            key=lambda a: (a.start, a.end),
        )

    def all_allocations(self) -> list[Allocation]:
        return sorted(
            self._allocations.values(),
            key=lambda a: (a.address_space, a.start, a.end, a.allocation_id),
        )

    def is_free(self, address_space: str, start: int, end: int) -> bool:
        for existing in self._allocations.values():
            if (
                existing.address_space == address_space
                and start < existing.end
                and existing.start < end
            ):
                return False
        return True

    def sha256(self) -> str:
        payload = [a.to_dict() for a in self.all_allocations()]
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return sha256_bytes(canonical.encode("utf-8"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "allocation_count": len(self._allocations),
            "sha256": self.sha256(),
            "allocations": [a.to_dict() for a in self.all_allocations()],
        }


class ResourceRegistry:
    """Facade uniting OccupancyMap, FKB-driven CodeAllocator, HookRegistry, and IdAllocator."""

    def __init__(
        self,
        knowledge: Any,
        *,
        allocation_policy: AllocationPolicy | None = None,
    ) -> None:
        from .code_allocator import CodeAllocator
        from .hook_registry import HookRegistry
        from .id_allocator import IdAllocator

        self.knowledge = knowledge
        self.occupancy = OccupancyMap()
        self.code = CodeAllocator(knowledge, self.occupancy, policy=allocation_policy)
        self.hooks = HookRegistry()
        self.ids = IdAllocator.from_knowledge(knowledge)

    def make_allocation_id(
        self,
        resource_id: str,
        owner_feature: str,
        address_space: str,
        start: int,
        end: int,
    ) -> str:
        return deterministic_id(
            "alloc",
            {
                "resource_id": resource_id,
                "owner": owner_feature,
                "space": address_space,
                "start": start,
                "end": end,
            },
        )

    def summary(self) -> dict[str, Any]:
        return {
            "occupancy": self.occupancy.to_dict(),
            "hooks": self.hooks.to_dict(),
            "ids": self.ids.to_dict(),
        }
