"""Conflict detection and adjudication data models (Master Prompt §3.14, 16 checks & 5 states)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..core.artifacts import AddressSpace, ConflictClassification
from ..modification.registry import BaseIncludedRecord


class ConflictCheckKind(StrEnum):
    """All 16 Master Prompt §3.14 conflict checks (C1..C16)."""

    EXACT_ADDRESS_DUPLICATE = "EXACT_ADDRESS_DUPLICATE"  # C1
    PARTIAL_RANGE_OVERLAP = "PARTIAL_RANGE_OVERLAP"  # C2
    INSTRUCTION_CONFLICT = "INSTRUCTION_CONFLICT"  # C3
    HOOK_SITE_CONFLICT = "HOOK_SITE_CONFLICT"  # C4
    HOOK_CHAIN_CONTROL_FLOW_CONFLICT = "HOOK_CHAIN_CONTROL_FLOW_CONFLICT"  # C5
    TRAMPOLINE_OVERLAP = "TRAMPOLINE_OVERLAP"  # C6
    CODE_CAVE_OVERLAP = "CODE_CAVE_OVERLAP"  # C7
    RESOURCE_ID_OVERLAP = "RESOURCE_ID_OVERLAP"  # C8
    BEHAVIOR_SEMANTIC_CONFLICT = "BEHAVIOR_SEMANTIC_CONFLICT"  # C9
    STRUCTURE_FIELD_INCOMPATIBILITY = "STRUCTURE_FIELD_INCOMPATIBILITY"  # C10
    DUPLICATE_CAPABILITY_IMPLEMENTATION = "DUPLICATE_CAPABILITY_IMPLEMENTATION"  # C11
    ORDERING_PRECONDITION_VIOLATION = "ORDERING_PRECONDITION_VIOLATION"  # C12
    BASE_OVERLAY_INCOMPATIBILITY = "BASE_OVERLAY_INCOMPATIBILITY"  # C13
    SEMANTIC_TARGET_MISMATCH = "SEMANTIC_TARGET_MISMATCH"  # C14
    CODE_SPACE_BRANCH_RANGE_VIOLATION = "CODE_SPACE_BRANCH_RANGE_VIOLATION"  # C15
    CONFLICTING_STOCK_ASSUMPTIONS = "CONFLICTING_STOCK_ASSUMPTIONS"  # C16


class ConflictType(StrEnum):
    """Legacy 8-class summary taxonomy retained for coarse grouping / shim compatibility."""

    BYTE_OVERLAP = "BYTE_OVERLAP"
    INSTRUCTION_CONFLICT = "INSTRUCTION_CONFLICT"
    FUNCTION_CONFLICT = "FUNCTION_CONFLICT"
    STRUCTURE_CONFLICT = "STRUCTURE_CONFLICT"
    SEMANTIC_CONFLICT = "SEMANTIC_CONFLICT"
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"
    ORDERING_CONFLICT = "ORDERING_CONFLICT"
    VERSION_CONFLICT = "VERSION_CONFLICT"


CHECK_KIND_TO_CONFLICT_TYPE: dict[ConflictCheckKind, ConflictType] = {
    ConflictCheckKind.EXACT_ADDRESS_DUPLICATE: ConflictType.BYTE_OVERLAP,
    ConflictCheckKind.PARTIAL_RANGE_OVERLAP: ConflictType.BYTE_OVERLAP,
    ConflictCheckKind.INSTRUCTION_CONFLICT: ConflictType.INSTRUCTION_CONFLICT,
    ConflictCheckKind.HOOK_SITE_CONFLICT: ConflictType.FUNCTION_CONFLICT,
    ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT: ConflictType.FUNCTION_CONFLICT,
    ConflictCheckKind.TRAMPOLINE_OVERLAP: ConflictType.RESOURCE_CONFLICT,
    ConflictCheckKind.CODE_CAVE_OVERLAP: ConflictType.RESOURCE_CONFLICT,
    ConflictCheckKind.RESOURCE_ID_OVERLAP: ConflictType.RESOURCE_CONFLICT,
    ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT: ConflictType.SEMANTIC_CONFLICT,
    ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY: ConflictType.STRUCTURE_CONFLICT,
    ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION: ConflictType.SEMANTIC_CONFLICT,
    ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION: ConflictType.ORDERING_CONFLICT,
    ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY: ConflictType.BYTE_OVERLAP,
    ConflictCheckKind.SEMANTIC_TARGET_MISMATCH: ConflictType.SEMANTIC_CONFLICT,
    ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION: ConflictType.RESOURCE_CONFLICT,
    ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS: ConflictType.VERSION_CONFLICT,
}


class ConflictStrategy(StrEnum):
    """Standardized conflict resolution strategies."""

    IDENTICAL = "IDENTICAL"
    CHAIN = "CHAIN"
    COMPOSE = "COMPOSE"
    EXCLUSIVE = "EXCLUSIVE"
    REBUILD = "REBUILD"
    RELOCATE = "RELOCATE"
    TRANSFORM = "TRANSFORM"
    OVERRIDE = "OVERRIDE"
    MANUAL = "MANUAL"
    REJECT = "REJECT"


LEGACY_RULE_TO_STRATEGY: dict[str, ConflictStrategy] = {
    "R1": ConflictStrategy.IDENTICAL,
    "R2": ConflictStrategy.CHAIN,
    "R3": ConflictStrategy.COMPOSE,
    "R4": ConflictStrategy.OVERRIDE,
    "R5": ConflictStrategy.REBUILD,
    "R6": ConflictStrategy.RELOCATE,
    "R7": ConflictStrategy.TRANSFORM,
}


@dataclass(frozen=True)
class BaseWriteInterval:
    """Byte range already written by an upstream intermediate base artifact (e.g., Fenestra r32)."""

    interval_id: str
    owner_feature: str
    offset_start: int
    offset_end: int
    address_space: str = AddressSpace.FILE_OFFSET.value
    symbol_id: str | None = None
    base_bytes_hex: str = ""
    stock_bytes_hex: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if not self.interval_id:
            raise ValueError("BaseWriteInterval.interval_id must be non-empty")
        if self.offset_end <= self.offset_start:
            raise ValueError(
                f"BaseWriteInterval {self.interval_id!r} must have offset_end > offset_start, "
                f"got [{self.offset_start:#x}, {self.offset_end:#x})"
            )
        object.__setattr__(self, "address_space", AddressSpace.normalize(self.address_space))

    @classmethod
    def from_base_included(cls, record: BaseIncludedRecord) -> BaseWriteInterval | None:
        if record.offset_start is None or record.offset_end is None:
            return None
        if record.offset_end <= record.offset_start:
            return None
        return cls(
            interval_id=record.record_id,
            owner_feature=record.owner_feature,
            offset_start=record.offset_start,
            offset_end=record.offset_end,
            address_space=record.address_space,
            symbol_id=record.symbol_id,
            base_bytes_hex=record.base_bytes_hex,
            stock_bytes_hex=record.stock_bytes_hex,
            description=record.description,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "interval_id": self.interval_id,
            "owner_feature": self.owner_feature,
            "address_space": self.address_space,
            "offset_start": hex(self.offset_start),
            "offset_end": hex(self.offset_end),
            "symbol_id": self.symbol_id,
            "description": self.description,
        }


@dataclass(frozen=True)
class ConflictRecord:
    """A concrete conflict detected between modifications or against a base artifact."""

    conflict_id: str
    check_kind: ConflictCheckKind
    classification: ConflictClassification
    modification_ids: tuple[str, ...]
    features: tuple[str, ...]
    symbol_id: str | None = None
    address_space: str | None = None
    offset_start: int | None = None
    offset_end: int | None = None
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        ck = (
            self.check_kind
            if isinstance(self.check_kind, ConflictCheckKind)
            else ConflictCheckKind(str(self.check_kind))
        )
        cls_val = (
            self.classification
            if isinstance(self.classification, ConflictClassification)
            else ConflictClassification(str(self.classification))
        )
        object.__setattr__(self, "check_kind", ck)
        object.__setattr__(self, "classification", cls_val)
        object.__setattr__(self, "modification_ids", tuple(str(x) for x in self.modification_ids))
        object.__setattr__(self, "features", tuple(str(x) for x in self.features))
        object.__setattr__(self, "details", dict(self.details or {}))

    @property
    def conflict_type(self) -> ConflictType:
        return CHECK_KIND_TO_CONFLICT_TYPE[self.check_kind]

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "check_kind": self.check_kind.value,
            "classification": self.classification.value,
            "type": self.conflict_type.value,
            "modification_ids": list(self.modification_ids),
            "features": list(self.features),
            "symbol_id": self.symbol_id,
            "address_space": self.address_space,
            "offset_start": hex(self.offset_start) if self.offset_start is not None else None,
            "offset_end": hex(self.offset_end) if self.offset_end is not None else None,
            "reason": self.reason,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class ConflictResolutionRecord:
    """Structured, auditable conflict policy / adjudication record (`modfusion-conflicts/v2`)."""

    conflict_id: str
    check_kind: ConflictCheckKind
    classification: ConflictClassification
    participants: tuple[str, ...]
    strategy: ConflictStrategy
    action: str
    composer_id: str | None = None
    target_symbol: str | None = None
    site_va_start: int | None = None
    site_va_end: int | None = None
    site_key: str | None = None
    reason: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    review_status: str = "approved"  # approved | pending | rejected
    legacy_rule: str | None = None
    executor_implemented: bool = True
    winner_feature: str | None = None
    drop_features: tuple[str, ...] = ()
    user_selectable: bool = False

    def __post_init__(self) -> None:
        ck = (
            self.check_kind
            if isinstance(self.check_kind, ConflictCheckKind)
            else ConflictCheckKind(str(self.check_kind))
        )
        cls_val = (
            self.classification
            if isinstance(self.classification, ConflictClassification)
            else ConflictClassification(str(self.classification))
        )
        strat = (
            self.strategy
            if isinstance(self.strategy, ConflictStrategy)
            else ConflictStrategy(str(self.strategy))
        )
        object.__setattr__(self, "check_kind", ck)
        object.__setattr__(self, "classification", cls_val)
        object.__setattr__(self, "strategy", strat)
        object.__setattr__(self, "participants", tuple(str(p) for p in self.participants))
        object.__setattr__(self, "reason", tuple(str(r) for r in self.reason))
        object.__setattr__(self, "evidence", tuple(str(e) for e in self.evidence))
        object.__setattr__(self, "drop_features", tuple(str(f) for f in self.drop_features))

    @property
    def conflict_type(self) -> ConflictType:
        return CHECK_KIND_TO_CONFLICT_TYPE[self.check_kind]

    def covers_range(self, file_lo: int, file_hi: int, va_base: int) -> bool:
        if self.site_va_start is None or self.site_va_end is None:
            return False
        s_lo = self.site_va_start - va_base
        s_hi = self.site_va_end - va_base
        return s_lo <= file_lo and file_hi <= s_hi

    def covers_participants(self, features: tuple[str, ...]) -> bool:
        return all(f in self.participants for f in features)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "check_kind": self.check_kind.value,
            "classification": self.classification.value,
            "participants": list(self.participants),
            "target": {
                "symbol_id": self.target_symbol,
                "site": self.site_key,
                "va_start": hex(self.site_va_start) if self.site_va_start is not None else None,
                "va_end": hex(self.site_va_end) if self.site_va_end is not None else None,
            },
            "decision": {
                "strategy": self.strategy.value,
                "action": self.action,
                "composer_id": self.composer_id,
                "legacy_rule": self.legacy_rule,
                "executor_implemented": self.executor_implemented,
                "winner_feature": self.winner_feature,
                "drop_features": list(self.drop_features),
                "user_selectable": self.user_selectable,
            },
            "reason": list(self.reason),
            "evidence": list(self.evidence),
            "review": {"status": self.review_status},
        }
