"""UnifiedModificationRegistry storing UPSTREAM/NATIVE/INTEGRATION mods and base-included records."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from ..core.artifacts import AddressSpace, ModificationSourceType
from .models import Modification


class RegistryError(ValueError):
    """Raised on duplicate IDs, invalid supersession chains, or registry invariant violations."""


_SOURCE_TYPE_RANK: dict[ModificationSourceType, int] = {
    ModificationSourceType.UPSTREAM_DERIVED: 0,
    ModificationSourceType.MODFUSION_NATIVE: 1,
    ModificationSourceType.INTEGRATION_DERIVED: 2,
}


@dataclass(frozen=True)
class BaseIncludedRecord:
    """Declarative record of a modification/region already baked into an intermediate base artifact.

    Examples: Fenestra r32 diff regions against stock MAIN, or embedded NFP v0.5.1 capabilities.
    """

    record_id: str
    source_project: str
    owner_feature: str
    address_space: str = AddressSpace.FILE_OFFSET.value
    offset_start: int | None = None
    offset_end: int | None = None
    symbol_id: str | None = None
    capability_ids: tuple[str, ...] = ()
    source_revision: str | None = None
    base_bytes_hex: str = ""
    stock_bytes_hex: str = ""
    description: str = ""
    embedded_in_artifact_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.record_id:
            raise ValueError("BaseIncludedRecord.record_id must be non-empty")
        if not self.owner_feature:
            raise ValueError("BaseIncludedRecord.owner_feature must be non-empty")
        object.__setattr__(self, "address_space", AddressSpace.normalize(self.address_space))
        object.__setattr__(self, "capability_ids", tuple(str(c) for c in self.capability_ids))
        object.__setattr__(self, "metadata", dict(self.metadata or {}))
        if (
            self.offset_start is not None
            and self.offset_end is not None
            and self.offset_end < self.offset_start
        ):
            raise ValueError(
                f"BaseIncludedRecord {self.record_id!r} has invalid range "
                f"[{self.offset_start:#x}, {self.offset_end:#x})"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "source_project": self.source_project,
            "owner_feature": self.owner_feature,
            "address_space": self.address_space,
            "offset_start": hex(self.offset_start) if self.offset_start is not None else None,
            "offset_end": hex(self.offset_end) if self.offset_end is not None else None,
            "symbol_id": self.symbol_id,
            "capability_ids": list(self.capability_ids),
            "source_revision": self.source_revision,
            "base_bytes_hex": self.base_bytes_hex,
            "stock_bytes_hex": self.stock_bytes_hex,
            "description": self.description,
            "embedded_in_artifact_id": self.embedded_in_artifact_id,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BaseIncludedRecord:
        def _opt_int(v: Any) -> int | None:
            if v is None:
                return None
            return int(v, 0) if isinstance(v, str) else int(v)

        return cls(
            record_id=str(data["record_id"]),
            source_project=str(data["source_project"]),
            owner_feature=str(data["owner_feature"]),
            address_space=str(data.get("address_space", AddressSpace.FILE_OFFSET.value)),
            offset_start=_opt_int(data.get("offset_start")),
            offset_end=_opt_int(data.get("offset_end")),
            symbol_id=data.get("symbol_id"),
            capability_ids=tuple(str(c) for c in (data.get("capability_ids") or ())),
            source_revision=data.get("source_revision"),
            base_bytes_hex=str(data.get("base_bytes_hex", "")),
            stock_bytes_hex=str(data.get("stock_bytes_hex", "")),
            description=str(data.get("description", "")),
            embedded_in_artifact_id=data.get("embedded_in_artifact_id"),
            metadata=dict(data.get("metadata") or {}),
        )


class UnifiedModificationRegistry:
    """Central registry unifying UPSTREAM_DERIVED, MODFUSION_NATIVE, INTEGRATION_DERIVED
    modifications and base_included records with deterministic iteration and supersedes tracking.
    """

    def __init__(self) -> None:
        self._modifications: dict[str, Modification] = {}
        self._base_included: dict[str, BaseIncludedRecord] = {}
        self._superseded_by: dict[str, set[str]] = {}

    def register(self, mod: Modification) -> None:
        """Register a Modification, rejecting duplicate IDs and cyclic supersedes chains."""
        mid = mod.modification_id
        if mid in self._modifications:
            raise RegistryError(f"duplicate modification_id: {mid!r}")
        if mid in mod.supersedes:
            raise RegistryError(f"modification {mid!r} cannot supersede itself")

        # Check for supersession cycles: if following `supersedes` from any target leads back to mid
        for target_id in mod.supersedes:
            visited: set[str] = set()
            stack = [target_id]
            while stack:
                cur = stack.pop()
                if cur == mid:
                    raise RegistryError(
                        f"cyclic supersedes chain detected involving {mid!r} -> {target_id!r}"
                    )
                if cur in visited:
                    continue
                visited.add(cur)
                existing = self._modifications.get(cur)
                if existing is not None:
                    stack.extend(existing.supersedes)

        self._modifications[mid] = mod
        for target_id in mod.supersedes:
            self._superseded_by.setdefault(target_id, set()).add(mid)

    def register_many(self, mods: Iterable[Modification]) -> None:
        for mod in mods:
            self.register(mod)

    def register_base_included(self, record: BaseIncludedRecord) -> None:
        """Register a base-included region or embedded capability record."""
        if record.record_id in self._base_included:
            raise RegistryError(f"duplicate base_included record_id: {record.record_id!r}")
        self._base_included[record.record_id] = record

    def register_base_included_many(self, records: Iterable[BaseIncludedRecord]) -> None:
        for rec in records:
            self.register_base_included(rec)

    def get(self, modification_id: str) -> Modification:
        if modification_id not in self._modifications:
            raise KeyError(f"unknown modification_id: {modification_id!r}")
        return self._modifications[modification_id]

    def get_base_included(self, record_id: str) -> BaseIncludedRecord:
        if record_id not in self._base_included:
            raise KeyError(f"unknown base_included record_id: {record_id!r}")
        return self._base_included[record_id]

    def __contains__(self, modification_id: str) -> bool:
        return modification_id in self._modifications

    def __len__(self) -> int:
        return len(self._modifications)

    def _sort_key(self, mod: Modification) -> tuple[int, str, int, str]:
        return (
            _SOURCE_TYPE_RANK.get(mod.source_type, 99),
            mod.feature_id,
            mod.priority,
            mod.modification_id,
        )

    def __iter__(self) -> Iterator[Modification]:
        return iter(self.all_modifications())

    def all_modifications(self) -> list[Modification]:
        """Return all registered modifications in deterministic order independent of insertion."""
        return sorted(self._modifications.values(), key=self._sort_key)

    def is_superseded(self, modification_id: str) -> bool:
        return bool(self._superseded_by.get(modification_id))

    def superseded_by(self, modification_id: str) -> tuple[str, ...]:
        """Return sorted IDs of modifications that directly supersede `modification_id`."""
        return tuple(sorted(self._superseded_by.get(modification_id, ())))

    def supersedes_chain(self, modification_id: str) -> tuple[str, ...]:
        """Return deterministic transitive tuple of IDs superseded by `modification_id`."""
        if modification_id not in self._modifications:
            raise KeyError(f"unknown modification_id: {modification_id!r}")
        seen: list[str] = []
        visited: set[str] = set()
        queue = list(self._modifications[modification_id].supersedes)
        while queue:
            cur = queue.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            seen.append(cur)
            mod = self._modifications.get(cur)
            if mod is not None:
                for nxt in mod.supersedes:
                    if nxt not in visited:
                        queue.append(nxt)
        return tuple(seen)

    def replacement_chain(self, modification_id: str) -> tuple[str, ...]:
        """Return deterministic transitive tuple of IDs that supersede `modification_id`."""
        seen: list[str] = []
        visited: set[str] = set()
        queue = sorted(self._superseded_by.get(modification_id, ()))
        while queue:
            cur = queue.pop(0)
            if cur in visited:
                continue
            visited.add(cur)
            seen.append(cur)
            for nxt in sorted(self._superseded_by.get(cur, ())):
                if nxt not in visited:
                    queue.append(nxt)
        return tuple(seen)

    def active_modifications(self) -> list[Modification]:
        """Return all modifications not superseded by another registered modification."""
        return [m for m in self.all_modifications() if not self.is_superseded(m.modification_id)]

    def superseded_modifications(self) -> list[Modification]:
        """Return all modifications superseded by another registered modification."""
        return [m for m in self.all_modifications() if self.is_superseded(m.modification_id)]

    def by_source_type(self, source_type: ModificationSourceType) -> list[Modification]:
        return [m for m in self.all_modifications() if m.source_type == source_type]

    def by_feature(self, feature_id: str) -> list[Modification]:
        return [m for m in self.all_modifications() if m.feature_id == feature_id]

    def by_capability(self, capability_id: str) -> list[Modification]:
        return [m for m in self.all_modifications() if capability_id in m.capability_ids]

    def base_included_records(self) -> list[BaseIncludedRecord]:
        return [self._base_included[k] for k in sorted(self._base_included)]

    def validate_supersedes(self, *, require_targets_registered: bool = False) -> None:
        """Verify all supersedes chains are acyclic and optionally bound to registered targets."""
        for mid, mod in sorted(self._modifications.items()):
            for target_id in mod.supersedes:
                if require_targets_registered and target_id not in self._modifications:
                    raise RegistryError(
                        f"modification {mid!r} supersedes unregistered modification {target_id!r}"
                    )
            # Transitive check catches cycles even if registered out-of-order
            visited: set[str] = set()
            stack = list(mod.supersedes)
            while stack:
                cur = stack.pop()
                if cur == mid:
                    raise RegistryError(f"cyclic supersedes chain detected at {mid!r}")
                if cur in visited:
                    continue
                visited.add(cur)
                target_mod = self._modifications.get(cur)
                if target_mod is not None:
                    stack.extend(target_mod.supersedes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "modification_count": len(self._modifications),
            "active_count": len(self.active_modifications()),
            "superseded_count": len(self.superseded_modifications()),
            "base_included_count": len(self._base_included),
            "modifications": [m.to_dict() for m in self.all_modifications()],
            "base_included": [r.to_dict() for r in self.base_included_records()],
            "supersedes_map": {
                k: sorted(v) for k, v in sorted(self._superseded_by.items()) if v
            },
        }
