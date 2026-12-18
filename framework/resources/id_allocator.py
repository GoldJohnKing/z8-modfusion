"""FKB-driven IdAllocator for String IDs, Menu IDs, Module IDs, and Model Slots.

Zero device-specific ranges or constants are hardcoded here; all reserved string ID ranges,
limits, module stride, and slot policies are read dynamically from `knowledge.string_id_policy()`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..knowledge.structures import KnowledgeBase
from .registry import ResourceConflictError


def _word32_positions(data: bytes, value: int) -> set[int]:
    """Return every byte offset in `data` where little-endian u32 `value` appears."""
    if len(data) < 4:
        return set()
    import numpy as np

    a = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 3
    v = (
        a[0:n].astype(np.uint32)
        | (a[1 : n + 1].astype(np.uint32) << 8)
        | (a[2 : n + 2].astype(np.uint32) << 16)
        | (a[3 : n + 3].astype(np.uint32) << 24)
    )
    return {int(i) for i in np.nonzero(v == value)[0]}


def _same_word32_positions(img: bytes, value: int, stock: bytes) -> bool:
    return _word32_positions(img, value) == _word32_positions(stock, value)


def _opt_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool):
        raise TypeError(f"expected integer or hex string, got bool {val!r}")
    return int(val, 0) if isinstance(val, str) else int(val)


@dataclass(frozen=True)
class IdAllocation:
    """Immutable record of an allocated ID (or contiguous ID range) in a namespace."""

    namespace: str  # string_id | menu_id | module_id | model_slot
    resource_id: str
    owner_feature: str
    start_id: int
    count: int
    modification_id: str = ""

    @property
    def id(self) -> int:
        return self.start_id

    @property
    def end_id(self) -> int:
        return self.start_id + self.count

    def to_dict(self) -> dict[str, Any]:
        return {
            "namespace": self.namespace,
            "resource_id": self.resource_id,
            "owner_feature": self.owner_feature,
            "modification_id": self.modification_id,
            "start_id": hex(self.start_id),
            "end_id_excl": hex(self.end_id),
            "count": self.count,
        }


class IdAllocator:
    """Centralized, collision-free, FKB-driven ID allocator across namespaces."""

    def __init__(
        self,
        *,
        max_string_id: int | None = None,
        module_text_base: int | None = None,
        module_stride: int | None = None,
        spaf_slot: int | None = None,
        cardwav_min_module_page: int | None = None,
        reserved_string_ranges: Sequence[tuple[int, int, str]] = (),
    ) -> None:
        self.max_string_id = max_string_id
        self.module_text_base = module_text_base
        self.module_stride = module_stride
        self.spaf_slot = spaf_slot
        self.cardwav_min_module_page = cardwav_min_module_page
        self._reserved: dict[str, list[tuple[int, int, str]]] = {
            "string_id": [(int(lo), int(hi), str(r)) for lo, hi, r in reserved_string_ranges],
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

    @classmethod
    def from_knowledge(cls, knowledge: KnowledgeBase) -> IdAllocator:
        """Construct an IdAllocator entirely from `knowledge.string_id_policy()`."""
        policy = knowledge.string_id_policy()
        reserved: list[tuple[int, int, str]] = []
        for entry in policy.get("reserved_ranges") or ():
            start = _opt_int(entry.get("start"))
            end = _opt_int(entry.get("end"))
            if start is None or end is None:
                raise ResourceConflictError(f"invalid reserved_ranges entry in FKB: {entry!r}")
            reason = str(entry.get("reason") or entry.get("name") or "FKB reserved range")
            reserved.append((start, end, reason))
        return cls(
            max_string_id=_opt_int(policy.get("max_id")),
            module_text_base=_opt_int(policy.get("module_text_base")),
            module_stride=_opt_int(policy.get("module_stride")),
            spaf_slot=_opt_int(policy.get("spaf_slot")),
            cardwav_min_module_page=_opt_int(policy.get("cardwav_min_module_page")),
            reserved_string_ranges=reserved,
        )

    def reserve_range(self, namespace: str, lo: int, hi: int, reason: str) -> None:
        self._reserved.setdefault(namespace, []).append((lo, hi, reason))

    def reserved_ranges(self, namespace: str = "string_id") -> list[tuple[int, int, str]]:
        return list(self._reserved.get(namespace, ()))

    def module_slot_id(self, page: int, slot: int) -> int:
        if self.module_text_base is None or self.module_stride is None:
            raise ResourceConflictError(
                "module_text_base and module_stride must be configured from FKB string_id_policy"
            )
        return self.module_text_base + page * self.module_stride + slot

    def _is_range_available(self, namespace: str, lo: int, hi: int) -> tuple[bool, str]:
        if lo < 0 or hi <= lo:
            return False, f"invalid ID range [{lo:#x}, {hi:#x})"
        if (
            namespace == "string_id"
            and self.max_string_id is not None
            and hi - 1 > self.max_string_id
        ):
            return (
                False,
                f"string ID {hi - 1:#x} exceeds policy max_id {self.max_string_id:#x}",
            )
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

    def allocate_slot_id(
        self,
        owner_feature: str,
        modification_id: str,
        *,
        slot: int | None = None,
        base_image: bytes | None = None,
        reference_images: Mapping[str, bytes] | Sequence[bytes] | None = None,
        resource_id: str | None = None,
        namespace: str = "string_id",
        max_page: int | None = None,
    ) -> IdAllocation:
        """Select and allocate the highest free module-page ID at `slot` <= `max_string_id`.

        When `base_image` and `reference_images` (containing `"stock"` or reference buffers)
        are supplied, enforces identical 4-byte little-endian occurrence positions across stock,
        base, and reference images (reproducing the exact `0xFAD` selection on Fenestra r32).
        """
        target_slot = self.spaf_slot if slot is None else slot
        if (
            self.max_string_id is None
            or self.module_text_base is None
            or self.module_stride is None
            or target_slot is None
        ):
            raise ResourceConflictError(
                "allocate_slot_id requires FKB string_id_policy (max_id, module_text_base, "
                "module_stride, slot)"
            )
        if not (0 <= target_slot < self.module_stride):
            raise ResourceConflictError(
                f"slot {target_slot} out of range [0, {self.module_stride})"
            )

        stock_img: bytes | None = None
        other_imgs: list[bytes] = []
        if isinstance(reference_images, Mapping):
            stock_img = reference_images.get("stock")
            for k, img in reference_images.items():
                if k != "stock":
                    other_imgs.append(img)
            if stock_img is None and other_imgs:
                stock_img = other_imgs[0]
                other_imgs = other_imgs[1:]
        elif reference_images is not None:
            imgs = list(reference_images)
            if imgs:
                stock_img = imgs[0]
                other_imgs = imgs[1:]

        top_page = (self.max_string_id - self.module_text_base) // self.module_stride
        if max_page is not None:
            top_page = min(top_page, max_page)

        for page in range(top_page, -1, -1):
            cand = self.module_slot_id(page, target_slot)
            if cand > self.max_string_id:
                continue
            ok, _ = self._is_range_available(namespace, cand, cand + 1)
            if not ok:
                continue
            if stock_img is not None:
                if base_image is not None and not _same_word32_positions(base_image, cand, stock_img):
                    continue
                if any(not _same_word32_positions(img, cand, stock_img) for img in other_imgs):
                    continue
            alloc = IdAllocation(
                namespace=namespace,
                resource_id=resource_id or f"{owner_feature}:{modification_id}:slot{target_slot}",
                owner_feature=owner_feature,
                start_id=cand,
                count=1,
                modification_id=modification_id,
            )
            self._allocations.setdefault(namespace, []).append(alloc)
            return alloc

        raise ResourceConflictError(
            f"no free string ID found on module slot {target_slot} <= {self.max_string_id:#x}"
        )

    def allocate_contiguous_range(
        self,
        owner_feature: str,
        modification_id: str,
        *,
        count: int,
        min_page: int | None = None,
        start_after: int | None = None,
        resource_id: str | None = None,
        namespace: str = "string_id",
    ) -> list[IdAllocation]:
        """Allocate `count` contiguous string IDs on a single module page >= `min_page`.

        Returns one `IdAllocation` per allocated ID in ascending order (e.g., `0xFAE..0xFC2`
        for 21 labels starting at module page 10 on Nikon Z8 C 3.11 / Fenestra r32).
        """
        if count <= 0:
            raise ResourceConflictError(f"contiguous ID count must be > 0, got {count}")
        if (
            self.max_string_id is None
            or self.module_text_base is None
            or self.module_stride is None
        ):
            raise ResourceConflictError(
                "allocate_contiguous_range requires FKB string_id_policy "
                "(max_id, module_text_base, module_stride)"
            )
        if count > self.module_stride:
            raise ResourceConflictError(
                f"requested contiguous count {count} exceeds single module page stride {self.module_stride}"
            )

        if min_page is not None:
            start_page = min_page
        elif start_after is not None:
            start_page = max(0, (start_after + 1 - self.module_text_base) // self.module_stride)
        elif self.cardwav_min_module_page is not None:
            start_page = self.cardwav_min_module_page
        else:
            start_page = 0

        top_page = (self.max_string_id - self.module_text_base) // self.module_stride
        for page in range(start_page, top_page + 1):
            page_lo = self.module_slot_id(page, 0)
            page_hi = min(page_lo + self.module_stride, self.max_string_id + 1)
            search_lo = max(page_lo, start_after + 1) if start_after is not None else page_lo
            for cand in range(search_lo, page_hi - count + 1):
                ok, _ = self._is_range_available(namespace, cand, cand + count)
                if ok:
                    base_rid = resource_id or f"{owner_feature}:{modification_id}"
                    allocs = [
                        IdAllocation(
                            namespace=namespace,
                            resource_id=f"{base_rid}[{i}]",
                            owner_feature=owner_feature,
                            start_id=cand + i,
                            count=1,
                            modification_id=modification_id,
                        )
                        for i in range(count)
                    ]
                    self._allocations.setdefault(namespace, []).extend(allocs)
                    return allocs

        raise ResourceConflictError(
            f"no free contiguous single-page range of {count} IDs in {namespace!r} "
            f"(min_page={start_page}, start_after={hex(start_after) if start_after is not None else None}, "
            f"max_id={self.max_string_id:#x})"
        )

    def allocate(
        self,
        *,
        namespace: str,
        resource_id: str,
        owner_feature: str,
        count: int = 1,
        preferred_start: int | None = None,
        min_id: int | None = None,
        max_id: int | None = None,
        modification_id: str = "",
    ) -> IdAllocation:
        if count <= 0:
            raise ResourceConflictError(f"ID allocation count must be > 0, got {count}")
        if max_id is not None:
            limit = max_id
        elif namespace == "string_id" and self.max_string_id is not None:
            limit = self.max_string_id
        else:
            limit = 0xFFFF

        eff_min = (
            min_id
            if min_id is not None
            else (
                self.module_text_base
                if namespace == "string_id" and self.module_text_base is not None
                else 0
            )
        )

        if preferred_start is not None:
            ok, reason = self._is_range_available(
                namespace, preferred_start, preferred_start + count
            )
            if not ok:
                raise ResourceConflictError(
                    f"cannot allocate {namespace} {resource_id!r} at {preferred_start:#x}+{count}: {reason}"
                )
            alloc = IdAllocation(
                namespace=namespace,
                resource_id=resource_id,
                owner_feature=owner_feature,
                start_id=preferred_start,
                count=count,
                modification_id=modification_id,
            )
            self._allocations.setdefault(namespace, []).append(alloc)
            return alloc

        for cand in range(eff_min, limit - count + 2):
            ok, _ = self._is_range_available(namespace, cand, cand + count)
            if ok:
                alloc = IdAllocation(
                    namespace=namespace,
                    resource_id=resource_id,
                    owner_feature=owner_feature,
                    start_id=cand,
                    count=count,
                    modification_id=modification_id,
                )
                self._allocations.setdefault(namespace, []).append(alloc)
                return alloc

        raise ResourceConflictError(
            f"no free contiguous {count} IDs in namespace {namespace!r} within [{eff_min:#x}, {limit:#x}]"
        )

    def all_allocations(self) -> list[IdAllocation]:
        out: list[IdAllocation] = []
        for ns in sorted(self._allocations):
            out.extend(sorted(self._allocations[ns], key=lambda a: (a.start_id, a.resource_id)))
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "max_string_id": hex(self.max_string_id) if self.max_string_id is not None else None,
            "module_text_base": (
                hex(self.module_text_base) if self.module_text_base is not None else None
            ),
            "module_stride": self.module_stride,
            "allocations": [a.to_dict() for a in self.all_allocations()],
        }
