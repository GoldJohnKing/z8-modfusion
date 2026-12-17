"""Core Modification data model, TargetSpec, Provenance, and Semantic Effects/Invariants."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..core.artifacts import Address, AddressSpace
from ..knowledge.locator import LocatorMethod, ResolvedTarget
from .operations import OperationSpec, operation_from_dict


@dataclass(frozen=True)
class TargetSpec:
    """Declarative target specification resolved against a FirmwareProfile."""

    method: str = LocatorMethod.SEMANTIC_SYMBOL.value
    symbol_id: str | None = None
    address: Address | None = None
    size: int = 4
    offset_delta: int = 0
    structure_id: str | None = None
    field_name: str | None = None
    entry_index: int = 0
    byte_pattern_hex: str | None = None
    byte_mask_hex: str | None = None
    expected_profile: str | None = None
    expected_preimage_hex: str | None = None
    expected_preimage_sha256: str | None = None
    resource_region_id: str | None = None
    allow_append: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "symbol_id": self.symbol_id,
            "address": self.address.to_dict() if self.address is not None else None,
            "size": self.size,
            "offset_delta": self.offset_delta,
            "structure_id": self.structure_id,
            "field_name": self.field_name,
            "entry_index": self.entry_index,
            "byte_pattern_hex": self.byte_pattern_hex,
            "byte_mask_hex": self.byte_mask_hex,
            "expected_profile": self.expected_profile,
            "expected_preimage_hex": self.expected_preimage_hex,
            "expected_preimage_sha256": self.expected_preimage_sha256,
            "resource_region_id": self.resource_region_id,
            "allow_append": self.allow_append,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TargetSpec:
        addr_raw = data.get("address")
        addr = Address.from_dict(addr_raw) if isinstance(addr_raw, dict) else None
        return cls(
            method=str(data.get("method", LocatorMethod.SEMANTIC_SYMBOL.value)),
            symbol_id=data.get("symbol_id"),
            address=addr,
            size=int(data.get("size", 4)),
            offset_delta=int(data.get("offset_delta", 0)),
            structure_id=data.get("structure_id"),
            field_name=data.get("field_name"),
            entry_index=int(data.get("entry_index", 0)),
            byte_pattern_hex=data.get("byte_pattern_hex"),
            byte_mask_hex=data.get("byte_mask_hex"),
            expected_profile=data.get("expected_profile"),
            expected_preimage_hex=data.get("expected_preimage_hex"),
            expected_preimage_sha256=data.get("expected_preimage_sha256"),
            resource_region_id=data.get("resource_region_id"),
            allow_append=bool(data.get("allow_append", False)),
        )

    @classmethod
    def from_file_offset(
        cls,
        offset: int,
        size: int,
        *,
        expected_preimage_hex: str | None = None,
        allow_append: bool = False,
        symbol_id: str | None = None,
    ) -> TargetSpec:
        return cls(
            method=LocatorMethod.EXACT_ADDRESS.value,
            symbol_id=symbol_id,
            address=Address(AddressSpace.FILE_OFFSET.value, offset),
            size=size,
            expected_preimage_hex=expected_preimage_hex,
            allow_append=allow_append,
        )

    @classmethod
    def from_main_va(
        cls,
        va: int,
        size: int,
        *,
        expected_preimage_hex: str | None = None,
        symbol_id: str | None = None,
    ) -> TargetSpec:
        return cls(
            method=LocatorMethod.EXACT_ADDRESS.value,
            symbol_id=symbol_id,
            address=Address(AddressSpace.MAIN_VA.value, va),
            size=size,
            expected_preimage_hex=expected_preimage_hex,
        )


@dataclass(frozen=True)
class Provenance:
    """Traceability record for where a Modification came from and why it is justified."""

    source_project: str
    source_revision: str | None = None
    source_repository: str | None = None
    license: str = "UNKNOWN"
    analysis_references: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    author: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_project": self.source_project,
            "source_revision": self.source_revision,
            "source_repository": self.source_repository,
            "license": self.license,
            "analysis_references": list(self.analysis_references),
            "evidence_ids": list(self.evidence_ids),
            "author": self.author,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Provenance:
        return cls(
            source_project=str(data.get("source_project", "z8-modfusion")),
            source_revision=data.get("source_revision"),
            source_repository=data.get("source_repository"),
            license=str(data.get("license", "UNKNOWN")),
            analysis_references=tuple(str(x) for x in (data.get("analysis_references") or ())),
            evidence_ids=tuple(str(x) for x in (data.get("evidence_ids") or ())),
            author=str(data.get("author", "")),
            notes=str(data.get("notes", "")),
        )


@dataclass(frozen=True)
class SemanticEffects:
    """Explicit semantic reads/writes declared for semantic conflict detection (Spec 7.6)."""

    reads: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()
    mutates_structures: tuple[str, ...] = ()
    requires_persistence_of: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "reads": list(self.reads),
            "writes": list(self.writes),
            "mutates_structures": list(self.mutates_structures),
            "requires_persistence_of": list(self.requires_persistence_of),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SemanticEffects:
        if not data:
            return cls()
        return cls(
            reads=tuple(str(x) for x in (data.get("reads") or ())),
            writes=tuple(str(x) for x in (data.get("writes") or ())),
            mutates_structures=tuple(str(x) for x in (data.get("mutates_structures") or ())),
            requires_persistence_of=tuple(
                str(x) for x in (data.get("requires_persistence_of") or ())
            ),
        )


@dataclass(frozen=True)
class SemanticInvariants:
    """Invariants preserved, required, or violated by a Modification (Spec 7.6)."""

    preserves: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    violates: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "preserves": list(self.preserves),
            "requires": list(self.requires),
            "violates": list(self.violates),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SemanticInvariants:
        if not data:
            return cls()
        return cls(
            preserves=tuple(str(x) for x in (data.get("preserves") or ())),
            requires=tuple(str(x) for x in (data.get("requires") or ())),
            violates=tuple(str(x) for x in (data.get("violates") or ())),
        )


@dataclass(frozen=True)
class Modification:
    """Fundamental semantic execution unit of ModFusion Next (Spec 4.5)."""

    modification_id: str
    feature_id: str
    target: TargetSpec
    operation: OperationSpec
    dependencies: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    conflict_policy: str = "REJECT"
    provenance: Provenance = field(default_factory=lambda: Provenance(source_project="z8-modfusion"))
    verification: tuple[str, ...] = ()
    effects: SemanticEffects = field(default_factory=SemanticEffects)
    invariants: SemanticInvariants = field(default_factory=SemanticInvariants)
    priority: int = 100
    tag: str = ""
    resolved_target: ResolvedTarget | None = None

    def __post_init__(self) -> None:
        if not self.modification_id:
            raise ValueError("Modification.modification_id must be non-empty")
        if not self.feature_id:
            raise ValueError("Modification.feature_id must be non-empty")

    def with_resolved_target(self, resolved: ResolvedTarget) -> Modification:
        return Modification(
            modification_id=self.modification_id,
            feature_id=self.feature_id,
            target=self.target,
            operation=self.operation,
            dependencies=self.dependencies,
            constraints=self.constraints,
            conflict_policy=self.conflict_policy,
            provenance=self.provenance,
            verification=self.verification,
            effects=self.effects,
            invariants=self.invariants,
            priority=self.priority,
            tag=self.tag,
            resolved_target=resolved,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "modification_id": self.modification_id,
            "feature_id": self.feature_id,
            "target": self.target.to_dict(),
            "operation": self.operation.to_dict(),
            "dependencies": list(self.dependencies),
            "constraints": list(self.constraints),
            "conflict_policy": self.conflict_policy,
            "provenance": self.provenance.to_dict(),
            "verification": list(self.verification),
            "effects": self.effects.to_dict(),
            "invariants": self.invariants.to_dict(),
            "priority": self.priority,
            "tag": self.tag,
            "resolved_target": (
                self.resolved_target.to_dict() if self.resolved_target is not None else None
            ),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, indent=2, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Modification:
        rt_raw = data.get("resolved_target")
        return cls(
            modification_id=str(data["modification_id"]),
            feature_id=str(data["feature_id"]),
            target=TargetSpec.from_dict(data["target"]),
            operation=operation_from_dict(data["operation"]),
            dependencies=tuple(str(d) for d in (data.get("dependencies") or ())),
            constraints=tuple(str(c) for c in (data.get("constraints") or ())),
            conflict_policy=str(data.get("conflict_policy", "REJECT")),
            provenance=Provenance.from_dict(data.get("provenance") or {}),
            verification=tuple(str(v) for v in (data.get("verification") or ())),
            effects=SemanticEffects.from_dict(data.get("effects")),
            invariants=SemanticInvariants.from_dict(data.get("invariants")),
            priority=int(data.get("priority", 100)),
            tag=str(data.get("tag", "")),
            resolved_target=ResolvedTarget.from_dict(rt_raw) if isinstance(rt_raw, dict) else None,
        )

    @classmethod
    def from_json(cls, payload: str) -> Modification:
        return cls.from_dict(json.loads(payload))
