"""Conflict taxonomy (C1..C8), resolution strategies (R1..R7 -> Next), and ConflictDetector."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..core.ids import deterministic_id
from ..modification.models import Modification
from ..modification.operations import (
    ByteReplace,
    CodeInjection,
    HookInstall,
    InstructionPatch,
    OperationKind,
    StructureTransform,
)


class ConflictType(StrEnum):
    """Eight-class conflict taxonomy (Spec 7.3)."""

    BYTE_OVERLAP = "BYTE_OVERLAP"  # C1
    INSTRUCTION_CONFLICT = "INSTRUCTION_CONFLICT"  # C2
    FUNCTION_CONFLICT = "FUNCTION_CONFLICT"  # C3
    STRUCTURE_CONFLICT = "STRUCTURE_CONFLICT"  # C4
    SEMANTIC_CONFLICT = "SEMANTIC_CONFLICT"  # C5
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"  # C6
    ORDERING_CONFLICT = "ORDERING_CONFLICT"  # C7
    VERSION_CONFLICT = "VERSION_CONFLICT"  # C8


class ConflictStrategy(StrEnum):
    """Ten standardized conflict resolution strategies (Spec 7.4)."""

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


# Legacy R1..R7 mapping (Spec 7.5)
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
class ConflictRecord:
    """A concrete conflict detected between two or more modifications."""

    conflict_id: str
    conflict_type: ConflictType
    modification_ids: tuple[str, ...]
    features: tuple[str, ...]
    symbol_id: str | None = None
    address_space: str | None = None
    offset_start: int | None = None
    offset_end: int | None = None
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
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
    """Structured, auditable conflict policy / adjudication record (Spec 7.7)."""

    conflict_id: str
    conflict_type: ConflictType
    participants: tuple[str, ...]
    strategy: ConflictStrategy
    action: str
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
            "type": self.conflict_type.value,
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
                "legacy_rule": self.legacy_rule,
                "executor_implemented": self.executor_implemented,
                "winner_feature": self.winner_feature,
                "drop_features": list(self.drop_features),
            },
            "reason": list(self.reason),
            "evidence": list(self.evidence),
            "review": {"status": self.review_status},
        }


def _extract_new_bytes(mod: Modification) -> bytes | None:
    op = mod.operation
    if isinstance(op, (ByteReplace, InstructionPatch)):
        return op.new_bytes
    if isinstance(op, StructureTransform) and op.new_hex:
        return bytes.fromhex(op.new_hex)
    if isinstance(op, HookInstall) and op.new_instruction_hex:
        return bytes.fromhex(op.new_instruction_hex)
    return None


class ConflictDetector:
    """Detects C1 (byte), C2 (instruction), C3 (function/hook), C4 (structure),
    C5 (semantic/invariant), and C6 (resource) conflicts across resolved modifications."""

    def detect(self, modifications: list[Modification]) -> list[ConflictRecord]:
        conflicts: list[ConflictRecord] = []
        n = len(modifications)

        for i in range(n):
            a = modifications[i]
            for j in range(i + 1, n):
                b = modifications[j]

                # --- C1 / C2 / C3: Byte / Instruction / Function overlap on resolved targets ---
                # Intra-feature explicitly dependency-ordered modifications (e.g., placing a unit
                # or blob then patching a hook inside it) are intentional staged edits, not conflicts.
                same_feat_ordered = a.feature_id == b.feature_id and (
                    a.modification_id in b.dependencies or b.modification_id in a.dependencies
                )
                if (
                    not same_feat_ordered
                    and a.resolved_target is not None
                    and b.resolved_target is not None
                    and a.resolved_target.address_space == b.resolved_target.address_space
                ):
                    ra, rb = a.resolved_target, b.resolved_target
                    lo = max(ra.offset, rb.offset)
                    hi = min(ra.end, rb.end)
                    if lo < hi:
                        # Classify C3 (both hooks/functions) vs C2 (instruction) vs C1 (byte)
                        if (
                            a.operation.kind == OperationKind.HOOK_INSTALL
                            and b.operation.kind == OperationKind.HOOK_INSTALL
                        ):
                            ctype = ConflictType.FUNCTION_CONFLICT
                        elif (
                            a.operation.kind
                            in (OperationKind.INSTRUCTION_PATCH, OperationKind.HOOK_INSTALL, OperationKind.BRANCH_RELOCATION)
                            or b.operation.kind
                            in (OperationKind.INSTRUCTION_PATCH, OperationKind.HOOK_INSTALL, OperationKind.BRANCH_RELOCATION)
                        ):
                            ctype = ConflictType.INSTRUCTION_CONFLICT
                        else:
                            ctype = ConflictType.BYTE_OVERLAP

                        a_bytes = _extract_new_bytes(a)
                        b_bytes = _extract_new_bytes(b)
                        identical_bytes = (
                            a_bytes is not None
                            and b_bytes is not None
                            and ra.offset == rb.offset
                            and a_bytes == b_bytes
                        )
                        cid = deterministic_id(
                            "conflict",
                            {
                                "type": ctype.value,
                                "mods": sorted([a.modification_id, b.modification_id]),
                                "lo": lo,
                                "hi": hi,
                            },
                        )
                        conflicts.append(
                            ConflictRecord(
                                conflict_id=cid,
                                conflict_type=ctype,
                                modification_ids=(a.modification_id, b.modification_id),
                                features=tuple(sorted({a.feature_id, b.feature_id})),
                                symbol_id=ra.symbol_id or rb.symbol_id,
                                address_space=ra.address_space,
                                offset_start=lo,
                                offset_end=hi,
                                reason=f"overlapping write [{lo:#x}, {hi:#x}) between {a.feature_id} and {b.feature_id}",
                                details={"identical_bytes": identical_bytes},
                            )
                        )

                # --- C4: Structure field conflict ---
                if (
                    isinstance(a.operation, StructureTransform)
                    and isinstance(b.operation, StructureTransform)
                    and a.operation.structure_id == b.operation.structure_id
                    and a.operation.field_name == b.operation.field_name
                    and a.operation.entry_index == b.operation.entry_index
                ):
                    cid = deterministic_id(
                        "conflict",
                        {
                            "type": ConflictType.STRUCTURE_CONFLICT.value,
                            "struct": a.operation.structure_id,
                            "field": a.operation.field_name,
                            "mods": sorted([a.modification_id, b.modification_id]),
                        },
                    )
                    conflicts.append(
                        ConflictRecord(
                            conflict_id=cid,
                            conflict_type=ConflictType.STRUCTURE_CONFLICT,
                            modification_ids=(a.modification_id, b.modification_id),
                            features=tuple(sorted({a.feature_id, b.feature_id})),
                            symbol_id=f"{a.operation.structure_id}.{a.operation.field_name}",
                            reason=(
                                f"concurrent transform on {a.operation.structure_id}."
                                f"{a.operation.field_name}[{a.operation.entry_index}]"
                            ),
                        )
                    )

                # --- C5: Semantic conflict (even with ZERO byte overlap! Spec 7.6) ---
                self._detect_semantic_pair(a, b, conflicts)

                # --- C6: Resource ID / preferred VA conflict ---
                if (
                    isinstance(a.operation, CodeInjection)
                    and isinstance(b.operation, CodeInjection)
                    and a.operation.resource_id == b.operation.resource_id
                ):
                    cid = deterministic_id(
                        "conflict",
                        {
                            "type": ConflictType.RESOURCE_CONFLICT.value,
                            "res": a.operation.resource_id,
                            "mods": sorted([a.modification_id, b.modification_id]),
                        },
                    )
                    conflicts.append(
                        ConflictRecord(
                            conflict_id=cid,
                            conflict_type=ConflictType.RESOURCE_CONFLICT,
                            modification_ids=(a.modification_id, b.modification_id),
                            features=tuple(sorted({a.feature_id, b.feature_id})),
                            symbol_id=a.operation.resource_id,
                            reason=f"duplicate CodeInjection resource_id {a.operation.resource_id!r}",
                        )
                    )

        return conflicts

    def _detect_semantic_pair(
        self, a: Modification, b: Modification, out: list[ConflictRecord]
    ) -> None:
        if a.feature_id == b.feature_id:
            return

        for violator, guardian in ((a, b), (b, a)):
            guarded = set(guardian.invariants.preserves) | set(guardian.invariants.requires)
            broken = sorted(set(violator.invariants.violates) & guarded)
            shared_persist = sorted(
                set(violator.effects.writes) & set(guardian.effects.requires_persistence_of)
            )
            if not broken and not shared_persist:
                continue
            target_sym = (
                shared_persist[0]
                if shared_persist
                else (violator.target.symbol_id or guardian.target.symbol_id or (broken[0] if broken else None))
            )
            reasons: list[str] = []
            if broken:
                reasons.append(
                    f"{violator.feature_id} ({violator.modification_id}) violates {broken} "
                    f"required/preserved by {guardian.feature_id}"
                )
            if shared_persist:
                reasons.append(
                    f"{violator.feature_id} writes {shared_persist} "
                    f"whose persistence is required by {guardian.feature_id}"
                )
            cid = deterministic_id(
                "conflict",
                {
                    "type": ConflictType.SEMANTIC_CONFLICT.value,
                    "violator": violator.modification_id,
                    "guardian": guardian.modification_id,
                    "broken": broken,
                    "persist": shared_persist,
                },
            )
            out.append(
                ConflictRecord(
                    conflict_id=cid,
                    conflict_type=ConflictType.SEMANTIC_CONFLICT,
                    modification_ids=(violator.modification_id, guardian.modification_id),
                    features=tuple(sorted({violator.feature_id, guardian.feature_id})),
                    symbol_id=target_sym,
                    reason="; ".join(reasons),
                    details={
                        "violated_invariants": broken,
                        "persistence_targets": shared_persist,
                        "violator": violator.feature_id,
                    },
                )
            )
