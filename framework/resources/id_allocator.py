"""Unified ID Allocator for String IDs, Menu IDs, Module IDs, and Model Slots (Spec 8.4)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .registry import ResourceConflictError

# Default Z8 reserved string ID ranges from src/z8aio/audit/stringids.py
DEFAULT_RESERVED_STRING_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x0C40, 0x0C41, "stock/nfp sentinel 0xC40"),
    (0x0C41, 0x0CB2, "NFP v0.5.1 string IDs [0xC41, 0xCB2)"),
    (0x0C52, 0x0C6C, "Fenestra legacy fixed strings [0xC52, 0xC6C)"),
    (0x0C6C, 0x0CB6, "Fenestra legacy management page [0xC6C, 0xCB6)"),
    (0x1F40, 0x1F4B, "Fenestra r31/r32 LUT menu IDs [0x1F40, 0x1F4B)"),
    (0x1F50, 0x1F70, "Fenestra r31/r32 Ext & S&Q menu IDs [0x1F50, 0x1F70)"),
)


@dataclass(frozen=True)
class IdAllocation:
    namespace: str  # string_id | menu_id | module_id | model_slot
    resource_id: str
    owner_feature: str
    start_id: int
    count: int

    @property
    def end_id(self) -> int:
        return self.start_id + self.count

    def to_dict(self) -> dict[str, Any]:
        return {
            "namespace": self.namespace,
            "resource_id": self.resource_id,
            "owner_feature": self.owner_feature,
            "start_id": hex(self.start_id),
            "end_id_excl": hex(self.end_id),
            "count": self.count,
        }


class IdAllocator:
    """Centralized, collision-free ID allocator across namespaces."""

    def __init__(self, max_string_id: int = 0xFFF) -> None:
        self.max_string_id = max_string_id
        self._reserved: dict[str, list[tuple[int, int, str]]] = {
            "string_id": list(DEFAULT_RESERVED_STRING_RANGES),
            "menu_id": [],
            "module_id": [],
            "model_slot": [],
        }
        self._allocations: dict[str, list[IdAllocation]] = {
            "string_id": [],
            "menu_id": [],
            "module_id": [],
            "model_slot": [],
        }

    def reserve_range(self, namespace: str, lo: int, hi: int, reason: str) -> None:
        self._reserved.setdefault(namespace, []).append((lo, hi, reason))

    def _is_range_available(self, namespace: str, lo: int, hi: int) -> tuple[bool, str]:
        if lo < 0 or hi <= lo:
            return False, f"invalid ID range [{lo:#x}, {hi:#x})"
        if namespace == "string_id" and hi - 1 > self.max_string_id:
            return False, f"string ID {hi - 1:#x} exceeds imm12 limit {self.max_string_id:#x}"
        for rlo, rhi, reason in self._reserved.get(namespace, ()):
            if lo < rhi and rlo < hi:
                return False, f"overlaps reserved range [{rlo:#x}, {rhi:#x}): {reason}"
        for alloc in self._allocations.get(namespace, ()):
            if lo < alloc.end_id and alloc.start_id < hi:
                return (
                    False,
                    (
                        f"overlaps existing allocation {alloc.resource_id!r} ({alloc.owner_feature}) "
                        f"[{alloc.start_id:#x}, {alloc.end_id:#x})"
                    ),
                )
        return True, ""

    def allocate(
        self,
        *,
        namespace: str,
        resource_id: str,
        owner_feature: str,
        count: int = 1,
        preferred_start: int | None = None,
        min_id: int = 0xCB6,
        max_id: int | None = None,
    ) -> IdAllocation:
        if count <= 0:
            raise ResourceConflictError(f"ID allocation count must be > 0, got {count}")
        limit = max_id if max_id is not None else (self.max_string_id if namespace == "string_id" else 0xFFFF)

        if preferred_start is not None:
            ok, reason = self._is_range_available(namespace, preferred_start, preferred_start + count)
            if not ok:
                raise ResourceConflictError(
                    f"cannot allocate {namespace} {resource_id!r} at {preferred_start:#x}+{count}: {reason}"
                )
            alloc = IdAllocation(namespace, resource_id, owner_feature, preferred_start, count)
            self._allocations.setdefault(namespace, []).append(alloc)
            return alloc

        for cand in range(min_id, limit - count + 2):
            ok, _ = self._is_range_available(namespace, cand, cand + count)
            if ok:
                alloc = IdAllocation(namespace, resource_id, owner_feature, cand, count)
                self._allocations.setdefault(namespace, []).append(alloc)
                return alloc

        raise ResourceConflictError(
            f"no free contiguous {count} IDs in namespace {namespace!r} within [{min_id:#x}, {limit:#x}]"
        )

    def all_allocations(self) -> list[IdAllocation]:
        out: list[IdAllocation] = []
        for ns in sorted(self._allocations):
            out.extend(sorted(self._allocations[ns], key=lambda a: a.start_id))
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "allocations": [a.to_dict() for a in self.all_allocations()],
        }
