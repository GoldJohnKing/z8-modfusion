"""Unified CodeAllocator enforcing registered caves, zero checks, branch reach, and alias safety."""

from __future__ import annotations

from ..core.artifacts import Address, AddressSpace
from ..core.ids import deterministic_id
from ..knowledge.structures import KnowledgeBase, RegionDef
from .registry import Allocation, OccupancyMap, ResourceConflictError, ResourceKind

ARM64_BRANCH_RANGE = 1 << 27  # +/- 128 MiB


def _align_up(value: int, alignment: int) -> int:
    if alignment <= 1:
        return value
    return ((value + alignment - 1) // alignment) * alignment


class CodeAllocator:
    """Allocates executable code caves and trampoline slots from verified FKB regions (Spec 8.3).

    Rules enforced:
    1. Only allocates from explicitly registered AVAILABLE regions (never guesses zero bytes).
    2. Verifies zero bytes in the baseline image when image is supplied.
    3. Enforces alignment, ARM64 branch reachability, boot copy range, and RAM alias exclusion.
    4. Updates global OccupancyMap and prevents overlapping allocations.
    """

    def __init__(self, knowledge: KnowledgeBase, occupancy: OccupancyMap) -> None:
        self.knowledge = knowledge
        self.occupancy = occupancy

    def _boot_copy_end_va(self) -> int | None:
        region = self.knowledge.regions.get("main.boot.copy_range")
        if region is None:
            return None
        if region.address_space == AddressSpace.MAIN_VA.value:
            return region.end
        return self.knowledge.profile.to_main_va(Address(region.address_space, region.end))

    def _check_not_in_alias_window(self, file_start: int, file_end: int) -> None:
        for aw in self.knowledge.alias_windows():
            aw_lo = self.knowledge.profile.to_file_offset(Address(aw.address_space, aw.start))
            aw_hi = self.knowledge.profile.to_file_offset(Address(aw.address_space, aw.end))
            if file_start < aw_hi and aw_lo < file_end:
                raise ResourceConflictError(
                    f"code allocation [{file_start:#x}, {file_end:#x}) intersects "
                    f"RAM alias window {aw.region_id!r} [{aw_lo:#x}, {aw_hi:#x})"
                )

    def _check_branch_reach(
        self, start_va: int, end_va: int, branch_from_vas: tuple[int, ...]
    ) -> bool:
        for src in branch_from_vas:
            if abs(start_va - src) >= ARM64_BRANCH_RANGE or abs(end_va - src) >= ARM64_BRANCH_RANGE:
                return False
        return True

    def _check_zero_bytes(self, image: bytes | None, file_start: int, file_end: int) -> bool:
        if image is None:
            return True
        if file_end > len(image):
            return False
        return not any(image[file_start:file_end])

    def _region_to_va_bounds(self, region: RegionDef) -> tuple[int, int]:
        if region.address_space == AddressSpace.MAIN_VA.value:
            return region.start, region.end
        lo = self.knowledge.profile.to_main_va(Address(region.address_space, region.start))
        hi = self.knowledge.profile.to_main_va(Address(region.address_space, region.end))
        return lo, hi

    def allocate(
        self,
        *,
        resource_id: str,
        owner_feature: str,
        modification_id: str,
        size: int,
        alignment: int = 16,
        kind: ResourceKind = ResourceKind.CODE_CAVE,
        preferred_va: int | None = None,
        branch_reach_from_vas: tuple[int, ...] = (),
        image: bytes | None = None,
        require_zero: bool = True,
    ) -> Allocation:
        if size <= 0:
            raise ResourceConflictError(f"code allocation size must be > 0, got {size}")
        if alignment <= 0 or (alignment & (alignment - 1)) != 0:
            raise ResourceConflictError(f"alignment must be a positive power of 2, got {alignment}")

        regions = self.knowledge.available_code_regions()
        if not regions:
            raise ResourceConflictError(
                f"no registered AVAILABLE executable regions in profile {self.knowledge.profile.profile_id!r}"
            )

        copy_end_va = self._boot_copy_end_va()

        def _try_place(region: RegionDef, cand_va: int) -> Allocation | None:
            r_lo, r_hi = self._region_to_va_bounds(region)
            eff_align = max(alignment, region.alignment)
            if cand_va % eff_align != 0:
                return None
            cand_end = cand_va + size
            if cand_va < r_lo or cand_end > r_hi:
                return None
            if copy_end_va is not None and cand_end > copy_end_va:
                return None
            if not self._check_branch_reach(cand_va, cand_end, branch_reach_from_vas):
                return None
            file_start = self.knowledge.profile.to_file_offset(
                Address(AddressSpace.MAIN_VA.value, cand_va)
            )
            file_end = file_start + size
            self._check_not_in_alias_window(file_start, file_end)
            if not self.occupancy.is_free(AddressSpace.MAIN_VA.value, cand_va, cand_end):
                return None
            if not self.occupancy.is_free(AddressSpace.FILE_OFFSET.value, file_start, file_end):
                return None
            if require_zero and not self._check_zero_bytes(image, file_start, file_end):
                return None
            aid = deterministic_id(
                "alloc",
                {
                    "resource_id": resource_id,
                    "owner": owner_feature,
                    "va": cand_va,
                    "size": size,
                },
            )
            alloc = Allocation(
                allocation_id=aid,
                resource_id=resource_id,
                kind=kind,
                owner_feature=owner_feature,
                modification_id=modification_id,
                address_space=AddressSpace.MAIN_VA.value,
                start=cand_va,
                end=cand_end,
                region_id=region.region_id,
                alignment=eff_align,
                metadata={
                    "file_offset": hex(file_start),
                    "file_end": hex(file_end),
                },
            )
            self.occupancy.record(alloc)
            return alloc

        # 1. Preferred VA if explicitly requested (still must lie inside a registered AVAILABLE region)
        if preferred_va is not None:
            for region in sorted(regions, key=lambda r: r.region_id):
                r_lo, r_hi = self._region_to_va_bounds(region)
                if r_lo <= preferred_va and preferred_va + size <= r_hi:
                    placed = _try_place(region, preferred_va)
                    if placed is not None:
                        return placed
                    raise ResourceConflictError(
                        f"preferred_va {preferred_va:#x} (+{size:#x}) for {resource_id!r} "
                        f"in region {region.region_id!r} is occupied, unaligned, non-zero, or out of range"
                    )
            raise ResourceConflictError(
                f"preferred_va {preferred_va:#x} (+{size:#x}) for {resource_id!r} "
                "is outside all registered AVAILABLE code regions"
            )

        # 2. Deterministic first-fit across sorted registered AVAILABLE regions
        for region in sorted(regions, key=lambda r: (self._region_to_va_bounds(r)[0], r.region_id)):
            r_lo, r_hi = self._region_to_va_bounds(region)
            eff_align = max(alignment, region.alignment)
            occupied = [
                (a.start, a.end)
                for a in self.occupancy.allocations_in(AddressSpace.MAIN_VA.value)
                if a.start < r_hi and r_lo < a.end
            ]
            cursor = _align_up(r_lo, eff_align)
            for occ_s, occ_e in occupied:
                if cursor + size <= occ_s:
                    placed = _try_place(region, cursor)
                    if placed is not None:
                        return placed
                if occ_e > cursor:
                    cursor = _align_up(occ_e, eff_align)
            if cursor + size <= r_hi:
                placed = _try_place(region, cursor)
                if placed is not None:
                    return placed

        raise ResourceConflictError(
            f"failed to allocate {size:#x} bytes (align={alignment}) for {resource_id!r} "
            f"across {len(regions)} registered code region(s)"
        )
