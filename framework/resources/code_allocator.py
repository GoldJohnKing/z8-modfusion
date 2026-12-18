"""FKB-driven CodeAllocator & AllocationPolicy enforcing alignment, zero checks,
boot copy range, RAM alias exclusion, and ARM64 +/-128 MiB branch reach."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import Address, AddressSpace
from ..core.ids import deterministic_id
from ..knowledge.structures import KnowledgeBase, RegionDef
from .registry import Allocation, OccupancyMap, ResourceConflictError, ResourceKind

ARM64_BRANCH_RANGE = 1 << 27  # +/- 128 MiB


def _align_up(value: int, alignment: int) -> int:
    if alignment <= 1:
        return value
    return ((value + alignment - 1) // alignment) * alignment


def _to_resource_kind(raw: str) -> ResourceKind:
    mapping = {
        "CODE_CAVE": ResourceKind.CODE_CAVE,
        "TRAMPOLINE": ResourceKind.HOOK_TRAMPOLINE,
        "HOOK_TRAMPOLINE": ResourceKind.HOOK_TRAMPOLINE,
        "DATA_REGION": ResourceKind.DATA_REGION,
    }
    key = raw.strip().upper()
    if key in mapping:
        return mapping[key]
    return ResourceKind(key)


@dataclass(frozen=True)
class CodeSlotPolicy:
    """Declarative slot alignment and region binding loaded from resource-allocation.yaml."""

    resource_id: str
    owner: str
    alignment: int
    kind: ResourceKind
    region_id: str
    order_index: int
    description: str = ""


@dataclass(frozen=True)
class CodeRegionPolicy:
    """Policy rules for an executable zero code region in resource-allocation.yaml."""

    region_id: str
    strategy: str = "deterministic_first_fit"
    require_zero_bytes: bool = True
    enforce_boot_copy_range: bool = True
    enforce_ram_alias_exclusion: bool = True
    enforce_arm64_branch_reach: bool = True
    slots: tuple[CodeSlotPolicy, ...] = ()


@dataclass(frozen=True)
class StringIdSlotPolicy:
    """Declarative string ID allocation entry loaded from resource-allocation.yaml."""

    resource_id: str
    owner: str
    strategy: str
    count: int = 1
    slot_policy: str | None = None
    min_module_page_policy: str | None = None


@dataclass(frozen=True)
class AllocationPolicy:
    """Machine-readable allocation policy (`modfusion-resource-allocation/v1`)."""

    schema: str
    version: str = "1.0.0"
    code_regions: dict[str, CodeRegionPolicy] = field(default_factory=dict)
    string_id_slots: tuple[StringIdSlotPolicy, ...] = ()

    @classmethod
    def from_yaml_file(cls, path: Path) -> AllocationPolicy:
        p = Path(path)
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ResourceConflictError(f"invalid resource allocation policy YAML: {p}")
        schema = str(raw.get("schema", ""))
        if not schema.startswith("modfusion-resource-allocation/"):
            raise ResourceConflictError(
                f"unsupported resource allocation policy schema {schema!r} in {p}"
            )
        regions: dict[str, CodeRegionPolicy] = {}
        for region_id, rdata in (raw.get("code_regions") or {}).items():
            rdata = rdata or {}
            slots: list[CodeSlotPolicy] = []
            for idx, item in enumerate(rdata.get("slots") or ()):
                align_raw = item.get("alignment", 16)
                align_val = int(align_raw, 0) if isinstance(align_raw, str) else int(align_raw)
                slots.append(
                    CodeSlotPolicy(
                        resource_id=str(item["resource_id"]),
                        owner=str(item.get("owner", "")),
                        alignment=align_val,
                        kind=_to_resource_kind(str(item.get("kind", "CODE_CAVE"))),
                        region_id=str(region_id),
                        order_index=idx,
                        description=str(item.get("description", "")),
                    )
                )
            regions[str(region_id)] = CodeRegionPolicy(
                region_id=str(region_id),
                strategy=str(rdata.get("strategy", "deterministic_first_fit")),
                require_zero_bytes=bool(rdata.get("require_zero_bytes", True)),
                enforce_boot_copy_range=bool(rdata.get("enforce_boot_copy_range", True)),
                enforce_ram_alias_exclusion=bool(rdata.get("enforce_ram_alias_exclusion", True)),
                enforce_arm64_branch_reach=bool(rdata.get("enforce_arm64_branch_reach", True)),
                slots=tuple(slots),
            )

        sid_raw = raw.get("string_ids") or {}
        sid_slots = tuple(
            StringIdSlotPolicy(
                resource_id=str(s["resource_id"]),
                owner=str(s.get("owner", "")),
                strategy=str(s.get("strategy", "")),
                count=int(s.get("count", 1)),
                slot_policy=s.get("slot_policy"),
                min_module_page_policy=s.get("min_module_page_policy"),
            )
            for s in (sid_raw.get("deterministic_order") or ())
        )
        return cls(
            schema=schema,
            version=str(raw.get("version", "1.0.0")),
            code_regions=regions,
            string_id_slots=sid_slots,
        )

    def slot_for(self, resource_id: str) -> CodeSlotPolicy | None:
        for rp in self.code_regions.values():
            for slot in rp.slots:
                if slot.resource_id == resource_id:
                    return slot
        return None

    def region_policy(self, region_id: str) -> CodeRegionPolicy | None:
        return self.code_regions.get(region_id)

    def slot_order_key(self, resource_id: str) -> tuple[int, str]:
        slot = self.slot_for(resource_id)
        if slot is not None:
            return (slot.order_index, resource_id)
        return (10_000, resource_id)


class CodeAllocator:
    """Allocates executable code caves and trampoline slots from verified FKB regions.

    Rules enforced:
    1. Only allocates from explicitly registered AVAILABLE regions (never guesses zero bytes).
    2. Reads boot copy end VA dynamically from `self.knowledge.boot_copy_end_va()`.
    3. Verifies zero bytes in the baseline image when image is supplied.
    4. Enforces alignment, ARM64 +/-128 MiB branch reach, boot copy end, and RAM alias exclusion.
    5. Uses monotonic deterministic first-fit so policy-ordered slots produce exact reproducible
       VAs and file offsets for writeback without hardcoding target addresses.
    """

    def __init__(
        self,
        knowledge: KnowledgeBase,
        occupancy: OccupancyMap,
        *,
        policy: AllocationPolicy | None = None,
    ) -> None:
        self.knowledge = knowledge
        self.occupancy = occupancy
        self.policy = policy

    def _in_alias_window(self, file_start: int, file_end: int) -> str | None:
        for aw in self.knowledge.alias_windows():
            aw_lo = self.knowledge.profile.to_file_offset(Address(aw.address_space, aw.start))
            aw_hi = self.knowledge.profile.to_file_offset(Address(aw.address_space, aw.end))
            if file_start < aw_hi and aw_lo < file_end:
                return (
                    f"RAM alias window {aw.region_id!r} [{aw_lo:#x}, {aw_hi:#x}) "
                    f"intersects [{file_start:#x}, {file_end:#x})"
                )
        return None

    def _check_branch_reach(
        self, start_va: int, end_va: int, branch_from_vas: tuple[int, ...]
    ) -> str | None:
        for src in branch_from_vas:
            if abs(start_va - src) >= ARM64_BRANCH_RANGE or abs(end_va - src) >= ARM64_BRANCH_RANGE:
                return (
                    f"ARM64 branch reach exceeded from {src:#x} to "
                    f"[{start_va:#x}, {end_va:#x}) (limit +/-128 MiB)"
                )
        return None

    def _check_zero_bytes(self, image: bytes | None, file_start: int, file_end: int) -> bool:
        if image is None:
            return True
        if file_start < 0 or file_end > len(image):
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
        alignment: int | None = None,
        kind: ResourceKind | None = None,
        preferred_va: int | None = None,
        branch_reach_from_vas: tuple[int, ...] = (),
        image: bytes | None = None,
        require_zero: bool | None = None,
    ) -> Allocation:
        if size <= 0:
            raise ResourceConflictError(f"code allocation size must be > 0, got {size}")

        slot_pol = self.policy.slot_for(resource_id) if self.policy is not None else None
        if alignment is not None and slot_pol is not None:
            eff_req_align = max(alignment, slot_pol.alignment)
        elif alignment is not None:
            eff_req_align = alignment
        elif slot_pol is not None:
            eff_req_align = slot_pol.alignment
        else:
            eff_req_align = 16
        if eff_req_align <= 0 or (eff_req_align & (eff_req_align - 1)) != 0:
            raise ResourceConflictError(
                f"alignment must be a positive power of 2, got {eff_req_align}"
            )
        eff_kind = (
            kind
            if kind is not None
            else (slot_pol.kind if slot_pol is not None else ResourceKind.CODE_CAVE)
        )

        regions = self.knowledge.available_code_regions()
        if not regions:
            raise ResourceConflictError(
                f"no registered AVAILABLE executable regions in profile {self.knowledge.profile.profile_id!r}"
            )

        # Prioritize policy-assigned region when declared
        ordered_regions = sorted(regions, key=lambda r: (self._region_to_va_bounds(r)[0], r.region_id))
        if slot_pol is not None:
            ordered_regions.sort(key=lambda r: (0 if r.region_id == slot_pol.region_id else 1, self._region_to_va_bounds(r)[0], r.region_id))

        copy_end_va = self.knowledge.boot_copy_end_va()
        reasons: list[str] = []

        def _try_place(region: RegionDef, cand_va: int) -> tuple[Allocation | None, str | None]:
            r_lo, r_hi = self._region_to_va_bounds(region)
            rpol = self.policy.region_policy(region.region_id) if self.policy is not None else None
            enforce_boot = rpol.enforce_boot_copy_range if rpol is not None else True
            enforce_alias = rpol.enforce_ram_alias_exclusion if rpol is not None else True
            enforce_reach = rpol.enforce_arm64_branch_reach if rpol is not None else True
            eff_require_zero = (
                require_zero
                if require_zero is not None
                else (rpol.require_zero_bytes if rpol is not None else True)
            )

            eff_align = max(eff_req_align, region.alignment)
            if cand_va % eff_align != 0:
                return None, f"unaligned VA {cand_va:#x} (align {eff_align:#x})"
            cand_end = cand_va + size
            if cand_va < r_lo or cand_end > r_hi:
                return None, f"[{cand_va:#x}, {cand_end:#x}) outside region {region.region_id!r}"
            if enforce_boot and copy_end_va is not None and cand_end > copy_end_va:
                return (
                    None,
                    f"[{cand_va:#x}, {cand_end:#x}) exceeds boot copy end {copy_end_va:#x}",
                )
            if enforce_reach:
                reach_err = self._check_branch_reach(cand_va, cand_end, branch_reach_from_vas)
                if reach_err is not None:
                    return None, reach_err

            file_start = self.knowledge.profile.to_file_offset(
                Address(AddressSpace.MAIN_VA.value, cand_va)
            )
            file_end = file_start + size
            if enforce_alias:
                alias_err = self._in_alias_window(file_start, file_end)
                if alias_err is not None:
                    return None, alias_err
            if not self.occupancy.is_free(AddressSpace.MAIN_VA.value, cand_va, cand_end):
                return None, f"VA [{cand_va:#x}, {cand_end:#x}) already occupied"
            if not self.occupancy.is_free(AddressSpace.FILE_OFFSET.value, file_start, file_end):
                return None, f"file offset [{file_start:#x}, {file_end:#x}) already occupied"
            if eff_require_zero and not self._check_zero_bytes(image, file_start, file_end):
                return None, f"non-zero or out-of-bounds bytes at file offset [{file_start:#x}, {file_end:#x})"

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
                kind=eff_kind,
                owner_feature=owner_feature,
                modification_id=modification_id,
                address_space=AddressSpace.MAIN_VA.value,
                start=cand_va,
                end=cand_end,
                region_id=region.region_id,
                alignment=eff_align,
                metadata={
                    "va": hex(cand_va),
                    "va_end": hex(cand_end),
                    "file_offset": hex(file_start),
                    "file_end": hex(file_end),
                },
            )
            self.occupancy.record(alloc)
            return alloc, None

        # 1. Explicit preferred_va (must lie inside a registered AVAILABLE region)
        if preferred_va is not None:
            for region in ordered_regions:
                r_lo, r_hi = self._region_to_va_bounds(region)
                if r_lo <= preferred_va and preferred_va + size <= r_hi:
                    placed, err = _try_place(region, preferred_va)
                    if placed is not None:
                        return placed
                    raise ResourceConflictError(
                        f"preferred_va {preferred_va:#x} (+{size:#x}) for {resource_id!r} "
                        f"in region {region.region_id!r} rejected: {err}"
                    )
            raise ResourceConflictError(
                f"preferred_va {preferred_va:#x} (+{size:#x}) for {resource_id!r} "
                "is outside all registered AVAILABLE code regions"
            )

        # 2. Deterministic monotonic first-fit (places sequential slots monotonically after HWM,
        # preserving alignment-only layout without backfilling padding gaps between earlier slots)
        for region in ordered_regions:
            r_lo, r_hi = self._region_to_va_bounds(region)
            eff_align = max(eff_req_align, region.alignment)
            occupied = [
                (a.start, a.end)
                for a in self.occupancy.allocations_in(AddressSpace.MAIN_VA.value)
                if a.start < r_hi and r_lo < a.end
            ]
            hwm = max((occ_e for _, occ_e in occupied), default=r_lo)
            cursor = _align_up(max(r_lo, hwm), eff_align)
            placed_alloc: Allocation | None = None
            while cursor + size <= r_hi:
                cand, err = _try_place(region, cursor)
                if cand is not None:
                    placed_alloc = cand
                    break
                if err:
                    reasons.append(f"{region.region_id}@{cursor:#x}: {err}")
                    # Hard regional failures (boot copy end exceeded, alias window, branch reach)
                    # cannot be fixed by advancing past boot_copy_end_va
                    if copy_end_va is not None and cursor + size > copy_end_va:
                        break
                cursor += eff_align
            if placed_alloc is not None:
                return placed_alloc

            # Fallback: scan earlier free gaps ONLY when not a policy-ordered slot and tail was full
            if slot_pol is None and occupied:
                gap_cursor = _align_up(r_lo, eff_align)
                for occ_s, occ_e in occupied:
                    while gap_cursor + size <= occ_s:
                        cand, err = _try_place(region, gap_cursor)
                        if cand is not None:
                            return cand
                        if err:
                            reasons.append(f"{region.region_id}@{gap_cursor:#x}: {err}")
                        gap_cursor += eff_align
                    if occ_e > gap_cursor:
                        gap_cursor = _align_up(occ_e, eff_align)

        detail = f" ({'; '.join(reasons[:4])})" if reasons else ""
        raise ResourceConflictError(
            f"failed to allocate {size:#x} bytes (align={eff_req_align:#x}) for {resource_id!r} "
            f"across {len(ordered_regions)} registered code region(s){detail}"
        )

    def allocate_policy_slots(
        self,
        slot_requests: Mapping[str, int | dict[str, Any]],
        *,
        image: bytes | None = None,
    ) -> dict[str, Allocation]:
        """Deterministically allocate a batch of policy-defined slots in policy slot order."""
        if self.policy is None:
            raise ResourceConflictError("allocate_policy_slots requires an AllocationPolicy")
        ordered_ids = sorted(slot_requests.keys(), key=self.policy.slot_order_key)
        allocated: dict[str, Allocation] = {}
        for rid in ordered_ids:
            req = slot_requests[rid]
            slot_pol = self.policy.slot_for(rid)
            if isinstance(req, int):
                size = req
                owner = slot_pol.owner if slot_pol is not None else rid
                mod_id = f"mod:{rid}"
                reach: tuple[int, ...] = ()
                align = None
                kind = None
                req_zero = None
            else:
                size = int(req["size"])
                owner = str(req.get("owner_feature") or (slot_pol.owner if slot_pol else rid))
                mod_id = str(req.get("modification_id") or f"mod:{rid}")
                reach = tuple(int(v) for v in (req.get("branch_reach_from_vas") or ()))
                align = req.get("alignment")
                kind = req.get("kind")
                req_zero = req.get("require_zero")
            allocated[rid] = self.allocate(
                resource_id=rid,
                owner_feature=owner,
                modification_id=mod_id,
                size=size,
                alignment=align,
                kind=kind,
                branch_reach_from_vas=reach,
                image=image,
                require_zero=req_zero,
            )
        return allocated
