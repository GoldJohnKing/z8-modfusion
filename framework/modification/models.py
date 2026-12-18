"""Core Modification IR, TargetSpec (all 6 locator methods), Provenance, and Semantic Effects."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any

from ..core.artifacts import Address, AddressSpace, ModificationSourceType
from ..knowledge.locator import LocatorMethod, ResolvedTarget
from .operations import OperationSpec, operation_from_dict


def _opt_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool):
        raise TypeError(f"expected integer or hex string, got bool {val!r}")
    return int(val, 0) if isinstance(val, str) else int(val)


@dataclass(frozen=True)
class TargetSpec:
    """Declarative target specification resolved against a FirmwareProfile via TargetLocator."""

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
    instruction_pattern: tuple[tuple[str, str | None], ...] = ()
    search_range: tuple[int, int] | None = None
    caller_symbol_id: str | None = None
    expected_target_symbol_id: str | None = None
    scan_bytes: int = 0x100
    expected_profile: str | None = None
    expected_preimage_hex: str | None = None
    expected_preimage_sha256: str | None = None
    resource_region_id: str | None = None
    allow_append: bool = False

    def __post_init__(self) -> None:
        if self.instruction_pattern:
            normalized = tuple(
                (str(m), None if op is None else str(op))
                for m, op in self.instruction_pattern
            )
            object.__setattr__(self, "instruction_pattern", normalized)
        if self.search_range is not None:
            lo, hi = self.search_range
            object.__setattr__(self, "search_range", (int(lo), int(hi)))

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
            "instruction_pattern": [[m, op] for m, op in self.instruction_pattern],
            "search_range": (
                [hex(self.search_range[0]), hex(self.search_range[1])]
                if self.search_range is not None
                else None
            ),
            "caller_symbol_id": self.caller_symbol_id,
            "expected_target_symbol_id": self.expected_target_symbol_id,
            "scan_bytes": self.scan_bytes,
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
        raw_sr = data.get("search_range")
        search_range: tuple[int, int] | None = None
        if raw_sr is not None:
            lo = _opt_int(raw_sr[0])
            hi = _opt_int(raw_sr[1])
            if lo is None or hi is None:
                raise ValueError(f"invalid search_range: {raw_sr!r}")
            search_range = (lo, hi)
        raw_ins = data.get("instruction_pattern") or ()
        ins_pat = tuple(
            (str(pair[0]), None if pair[1] is None else str(pair[1]))
            for pair in raw_ins
        )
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
            instruction_pattern=ins_pat,
            search_range=search_range,
            caller_symbol_id=data.get("caller_symbol_id"),
            expected_target_symbol_id=data.get("expected_target_symbol_id"),
            scan_bytes=int(data.get("scan_bytes", 0x100)),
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
        expected_preimage_sha256: str | None = None,
        allow_append: bool = False,
        symbol_id: str | None = None,
        expected_profile: str | None = None,
    ) -> TargetSpec:
        return cls(
            method=LocatorMethod.EXACT_ADDRESS.value,
            symbol_id=symbol_id,
            address=Address(AddressSpace.FILE_OFFSET.value, offset),
            size=size,
            expected_profile=expected_profile,
            expected_preimage_hex=expected_preimage_hex,
            expected_preimage_sha256=expected_preimage_sha256,
            allow_append=allow_append,
        )

    @classmethod
    def from_main_va(
        cls,
        va: int,
        size: int,
        *,
        expected_preimage_hex: str | None = None,
        expected_preimage_sha256: str | None = None,
        symbol_id: str | None = None,
        expected_profile: str | None = None,
    ) -> TargetSpec:
        return cls(
            method=LocatorMethod.EXACT_ADDRESS.value,
            symbol_id=symbol_id,
            address=Address(AddressSpace.MAIN_VA.value, va),
            size=size,
            expected_profile=expected_profile,
            expected_preimage_hex=expected_preimage_hex,
            expected_preimage_sha256=expected_preimage_sha256,
        )


@dataclass(frozen=True)
class Provenance:
    """Traceability record for where a Modification came from and why it is justified."""

    source_project: str
    source_type: ModificationSourceType = ModificationSourceType.MODFUSION_NATIVE
    upstream_id: str | None = None
    source_revision: str | None = None
    adapter_version: str | None = None
    asset_hashes: dict[str, str] = field(default_factory=dict)
    license: str = "UNKNOWN"
    analysis_references: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    notes: str = ""
    source_repository: str | None = None
    author: str = ""

    def __post_init__(self) -> None:
        stype = (
            self.source_type
            if isinstance(self.source_type, ModificationSourceType)
            else ModificationSourceType(str(self.source_type))
        )
        object.__setattr__(self, "source_type", stype)
        object.__setattr__(
            self,
            "asset_hashes",
            {str(k): str(v) for k, v in (self.asset_hashes or {}).items()},
        )
        object.__setattr__(
            self,
            "analysis_references",
            tuple(str(x) for x in (self.analysis_references or ())),
        )
        object.__setattr__(
            self,
            "evidence_ids",
            tuple(str(x) for x in (self.evidence_ids or ())),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_project": self.source_project,
            "source_type": self.source_type.value,
            "upstream_id": self.upstream_id,
            "source_revision": self.source_revision,
            "adapter_version": self.adapter_version,
            "asset_hashes": dict(self.asset_hashes),
            "license": self.license,
            "analysis_references": list(self.analysis_references),
            "evidence_ids": list(self.evidence_ids),
            "notes": self.notes,
            "source_repository": self.source_repository,
            "author": self.author,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Provenance:
        raw_stype = data.get("source_type", ModificationSourceType.MODFUSION_NATIVE.value)
        return cls(
            source_project=str(data.get("source_project", "z8-modfusion")),
            source_type=ModificationSourceType(str(raw_stype)),
            upstream_id=data.get("upstream_id"),
            source_revision=data.get("source_revision"),
            adapter_version=data.get("adapter_version"),
            asset_hashes=dict(data.get("asset_hashes") or {}),
            license=str(data.get("license", "UNKNOWN")),
            analysis_references=tuple(str(x) for x in (data.get("analysis_references") or ())),
            evidence_ids=tuple(str(x) for x in (data.get("evidence_ids") or ())),
            notes=str(data.get("notes", "")),
            source_repository=data.get("source_repository"),
            author=str(data.get("author", "")),
        )


@dataclass(frozen=True)
class SemanticEffects:
    """Explicit semantic reads/writes declared for semantic conflict detection."""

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
    """Invariants preserved, required, or violated by a Modification."""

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
    """Fundamental semantic execution unit of ModFusion Next (Master Prompt §3.7)."""

    modification_id: str
    feature_id: str
    target: TargetSpec
    operation: OperationSpec
    source_type: ModificationSourceType = ModificationSourceType.MODFUSION_NATIVE
    capability_ids: tuple[str, ...] = ()
    supersedes: tuple[str, ...] = ()
    executable: bool = True
    allow_idempotent: bool = False
    preconditions: tuple[str, ...] = ()
    postconditions: tuple[str, ...] = ()
    resource_requests: tuple[dict[str, Any], ...] = ()
    compatibility_requirements: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()
    after_all_writes: bool = False
    dependencies: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    conflict_policy: str = "REJECT"
    provenance: Provenance = field(
        default_factory=lambda: Provenance(source_project="z8-modfusion")
    )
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
        stype = (
            self.source_type
            if isinstance(self.source_type, ModificationSourceType)
            else ModificationSourceType(str(self.source_type))
        )
        object.__setattr__(self, "source_type", stype)
        object.__setattr__(self, "capability_ids", tuple(str(x) for x in self.capability_ids))
        object.__setattr__(self, "supersedes", tuple(str(x) for x in self.supersedes))
        object.__setattr__(self, "preconditions", tuple(str(x) for x in self.preconditions))
        object.__setattr__(self, "postconditions", tuple(str(x) for x in self.postconditions))
        object.__setattr__(
            self,
            "resource_requests",
            tuple(dict(r) for r in self.resource_requests),
        )
        object.__setattr__(
            self,
            "compatibility_requirements",
            tuple(str(x) for x in self.compatibility_requirements),
        )
        object.__setattr__(self, "evidence", tuple(str(x) for x in self.evidence))
        object.__setattr__(self, "dependencies", tuple(str(x) for x in self.dependencies))
        object.__setattr__(self, "constraints", tuple(str(x) for x in self.constraints))
        object.__setattr__(self, "verification", tuple(str(x) for x in self.verification))
        if self.modification_id in self.supersedes:
            raise ValueError(f"Modification {self.modification_id!r} cannot supersede itself")

    def with_resolved_target(self, resolved: ResolvedTarget) -> Modification:
        return replace(self, resolved_target=resolved)

    def to_dict(self) -> dict[str, Any]:
        return {
            "modification_id": self.modification_id,
            "feature_id": self.feature_id,
            "source_type": self.source_type.value,
            "capability_ids": list(self.capability_ids),
            "supersedes": list(self.supersedes),
            "executable": self.executable,
            "allow_idempotent": self.allow_idempotent,
            "preconditions": list(self.preconditions),
            "postconditions": list(self.postconditions),
            "resource_requests": [dict(r) for r in self.resource_requests],
            "compatibility_requirements": list(self.compatibility_requirements),
            "evidence": list(self.evidence),
            "after_all_writes": self.after_all_writes,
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
        raw_stype = data.get("source_type", ModificationSourceType.MODFUSION_NATIVE.value)
        return cls(
            modification_id=str(data["modification_id"]),
            feature_id=str(data["feature_id"]),
            target=TargetSpec.from_dict(data["target"]),
            operation=operation_from_dict(data["operation"]),
            source_type=ModificationSourceType(str(raw_stype)),
            capability_ids=tuple(str(x) for x in (data.get("capability_ids") or ())),
            supersedes=tuple(str(x) for x in (data.get("supersedes") or ())),
            executable=bool(data.get("executable", True)),
            allow_idempotent=bool(data.get("allow_idempotent", False)),
            preconditions=tuple(str(x) for x in (data.get("preconditions") or ())),
            postconditions=tuple(str(x) for x in (data.get("postconditions") or ())),
            resource_requests=tuple(dict(r) for r in (data.get("resource_requests") or ())),
            compatibility_requirements=tuple(
                str(x) for x in (data.get("compatibility_requirements") or ())
            ),
            evidence=tuple(str(x) for x in (data.get("evidence") or ())),
            after_all_writes=bool(data.get("after_all_writes", False)),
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
