"""SemanticSymbol models and SymbolRegistry with fail-closed evidence enforcement."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import Address, AddressSpace, EvidenceStatus, VerificationScope

_HARD_BLOCKED_SYMBOL_STATUSES = frozenset(
    {
        EvidenceStatus.INVALID,
        EvidenceStatus.BLOCKED,
        EvidenceStatus.UNSUPPORTED,
    }
)


class SymbolKind(StrEnum):
    FUNCTION = "FUNCTION"
    BASIC_BLOCK = "BASIC_BLOCK"
    INSTRUCTION = "INSTRUCTION"
    GLOBAL_VARIABLE = "GLOBAL_VARIABLE"
    STRUCTURE = "STRUCTURE"
    STRUCTURE_FIELD = "STRUCTURE_FIELD"
    TABLE = "TABLE"
    STRING = "STRING"
    RESOURCE_REGION = "RESOURCE_REGION"
    HOOK_POINT = "HOOK_POINT"
    ENTRY_POINT = "ENTRY_POINT"
    BOOT_COPY_RANGE = "BOOT_COPY_RANGE"


@dataclass(frozen=True)
class SymbolAddress:
    """Profile-scoped address binding for a SemanticSymbol.

    Defaults to `EvidenceStatus.UNKNOWN` so unverified bindings can NEVER be silently
    treated as verified for execution.
    """

    profile_id: str
    address: Address
    size: int = 4
    expected_bytes_hex: str | None = None
    expected_sha256: str | None = None
    evidence_status: EvidenceStatus = EvidenceStatus.UNKNOWN
    verification_scope: VerificationScope = VerificationScope.STATIC_ANALYSIS
    evidence_refs: tuple[str, ...] = ()

    def is_executable_evidence(self, *, allow_partial: bool = False) -> bool:
        """Return True only for VERIFIED (or PARTIALLY_VERIFIED if explicitly allowed)."""
        if self.evidence_status == EvidenceStatus.VERIFIED:
            return True
        return bool(allow_partial and self.evidence_status == EvidenceStatus.PARTIALLY_VERIFIED)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SymbolAddress:
        profile_id = str(data.get("profile") or data["firmware"])
        if "va" in data:
            raw_v = data["va"]
            val = int(raw_v, 0) if isinstance(raw_v, str) else int(raw_v)
            addr = Address(AddressSpace.MAIN_VA.value, val)
        elif "ram_va" in data:
            raw_v = data["ram_va"]
            val = int(raw_v, 0) if isinstance(raw_v, str) else int(raw_v)
            addr = Address(AddressSpace.RAM_VA.value, val)
        elif "offset" in data:
            raw_v = data["offset"]
            val = int(raw_v, 0) if isinstance(raw_v, str) else int(raw_v)
            space = str(data.get("address_space", AddressSpace.FILE_OFFSET.value))
            addr = Address(space, val)
        elif "address" in data and isinstance(data["address"], dict):
            addr = Address.from_dict(data["address"])
        else:
            raise ValueError(f"SymbolAddress missing va/ram_va/offset/address: {data!r}")

        raw_size = data.get("size", 4)
        size = int(raw_size, 0) if isinstance(raw_size, str) else int(raw_size)
        status_raw = data.get("evidence_status")
        status = (
            EvidenceStatus(str(status_raw)) if status_raw is not None else EvidenceStatus.UNKNOWN
        )
        scope_raw = data.get("verification_scope")
        scope = (
            VerificationScope(str(scope_raw))
            if scope_raw is not None
            else VerificationScope.STATIC_ANALYSIS
        )
        return cls(
            profile_id=profile_id,
            address=addr,
            size=size,
            expected_bytes_hex=data.get("expected_bytes_hex"),
            expected_sha256=data.get("expected_sha256"),
            evidence_status=status,
            verification_scope=scope,
            evidence_refs=tuple(str(r) for r in (data.get("evidence_refs") or ())),
        )


@dataclass(frozen=True)
class SymbolSignature:
    """Byte or instruction signature used for cross-version re-location."""

    method: str  # BYTE_SIGNATURE | INSTRUCTION_PATTERN | CONTROL_FLOW
    pattern: str
    confidence: float = 0.95
    mask: str | None = None
    context: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SymbolSignature:
        return cls(
            method=str(data.get("method", "INSTRUCTION_PATTERN")),
            pattern=str(data["pattern"]),
            confidence=float(data.get("confidence", 0.95)),
            mask=data.get("mask"),
            context=dict(data.get("context") or {}),
        )


@dataclass(frozen=True)
class SymbolSemantics:
    """Optional semantic contract of a firmware symbol."""

    reads: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()
    calls: tuple[str, ...] = ()
    preserves: tuple[str, ...] = ()
    calling_convention: str | None = None
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SymbolSemantics:
        if not data:
            return cls()
        return cls(
            reads=tuple(str(x) for x in (data.get("reads") or ())),
            writes=tuple(str(x) for x in (data.get("writes") or ())),
            calls=tuple(str(x) for x in (data.get("calls") or ())),
            preserves=tuple(str(x) for x in (data.get("preserves") or ())),
            calling_convention=data.get("calling_convention"),
            notes=str(data.get("notes", "")),
        )


@dataclass(frozen=True)
class SemanticSymbol:
    """First-class semantic entity in the Firmware Knowledge Base."""

    symbol_id: str
    kind: SymbolKind
    description: str
    addresses: dict[str, SymbolAddress] = field(default_factory=dict)
    signatures: tuple[SymbolSignature, ...] = ()
    semantics: SymbolSemantics = field(default_factory=SymbolSemantics)
    evidence_status: EvidenceStatus = EvidenceStatus.UNKNOWN
    verification_scope: VerificationScope = VerificationScope.STATIC_ANALYSIS
    evidence_references: tuple[str, ...] = ()
    tags: frozenset[str] = frozenset()

    def address_for(self, profile_id: str) -> SymbolAddress | None:
        """Return address strictly bound to `profile_id` (no silent cross-profile inheritance)."""
        return self.addresses.get(profile_id)

    def is_executable_evidence(self, *, allow_partial: bool = False) -> bool:
        """Return True only for VERIFIED (or PARTIALLY_VERIFIED if explicitly allowed)."""
        if self.evidence_status == EvidenceStatus.VERIFIED:
            return True
        return bool(allow_partial and self.evidence_status == EvidenceStatus.PARTIALLY_VERIFIED)

    def require_verified_address(
        self,
        profile_id: str,
        *,
        allow_partial: bool = False,
    ) -> SymbolAddress:
        """Return profile-bound SymbolAddress only when evidence permits execution.

        Raises ValueError if no binding exists for `profile_id`, if the symbol is
        marked INVALID/BLOCKED/UNSUPPORTED, or if the binding's evidence_status is not
        executable (e.g. UNKNOWN, INFERRED, INVALID, UNSUPPORTED, BLOCKED, NOT_TESTED).
        """
        if self.evidence_status in _HARD_BLOCKED_SYMBOL_STATUSES:
            raise ValueError(
                f"semantic symbol {self.symbol_id!r} has non-executable symbol-level "
                f"evidence_status={self.evidence_status.value!r}"
            )
        binding = self.address_for(profile_id)
        if binding is None:
            raise ValueError(
                f"semantic symbol {self.symbol_id!r} has no address binding for profile {profile_id!r}"
            )
        if not binding.is_executable_evidence(allow_partial=allow_partial):
            raise ValueError(
                f"semantic symbol {self.symbol_id!r} for profile {profile_id!r} has non-executable "
                f"evidence_status={binding.evidence_status.value!r}"
            )
        return binding

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SemanticSymbol:
        kind_raw = str(data["kind"]).upper()
        kind = SymbolKind(kind_raw)
        addrs: dict[str, SymbolAddress] = {}
        for item in data.get("addresses") or data.get("versions") or []:
            sa = SymbolAddress.from_dict(item)
            addrs[sa.profile_id] = sa
        sigs = tuple(
            SymbolSignature.from_dict(s)
            for s in (data.get("signature") or data.get("signatures") or [])
        )
        ev = data.get("evidence") or {}
        ev_status_raw = ev.get("status")
        ev_status = (
            EvidenceStatus(str(ev_status_raw))
            if ev_status_raw is not None
            else EvidenceStatus.UNKNOWN
        )
        ev_scope_raw = ev.get("scope")
        ev_scope = (
            VerificationScope(str(ev_scope_raw))
            if ev_scope_raw is not None
            else VerificationScope.STATIC_ANALYSIS
        )
        ev_refs = tuple(str(r) for r in (ev.get("references") or ()))
        return cls(
            symbol_id=str(data["symbol_id"]),
            kind=kind,
            description=str(data.get("description", "")),
            addresses=addrs,
            signatures=sigs,
            semantics=SymbolSemantics.from_dict(data.get("semantics")),
            evidence_status=ev_status,
            verification_scope=ev_scope,
            evidence_references=ev_refs,
            tags=frozenset(str(t) for t in (data.get("tags") or ())),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol_id": self.symbol_id,
            "kind": self.kind.value,
            "description": self.description,
            "addresses": [
                {
                    "profile": sa.profile_id,
                    "address": sa.address.to_dict(),
                    "size": sa.size,
                    "evidence_status": sa.evidence_status.value,
                    "verification_scope": sa.verification_scope.value,
                }
                for sa in self.addresses.values()
            ],
            "semantics": {
                "reads": list(self.semantics.reads),
                "writes": list(self.semantics.writes),
                "calls": list(self.semantics.calls),
                "preserves": list(self.semantics.preserves),
            },
            "evidence": {
                "status": self.evidence_status.value,
                "scope": self.verification_scope.value,
                "references": list(self.evidence_references),
            },
        }


class SymbolRegistry:
    """Manages all SemanticSymbols for a device/profile family."""

    def __init__(self) -> None:
        self._symbols: dict[str, SemanticSymbol] = {}

    def register(self, symbol: SemanticSymbol) -> None:
        if symbol.symbol_id in self._symbols:
            raise ValueError(f"duplicate SemanticSymbol ID: {symbol.symbol_id}")
        self._symbols[symbol.symbol_id] = symbol

    def load_file(self, path: Path) -> int:
        p = Path(path)
        text = p.read_text(encoding="utf-8")
        raw = json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
        entries = raw.get("symbols", []) if isinstance(raw, dict) else raw
        count = 0
        for item in entries:
            self.register(SemanticSymbol.from_dict(item))
            count += 1
        return count

    def get(self, symbol_id: str) -> SemanticSymbol:
        if symbol_id not in self._symbols:
            raise KeyError(f"unknown semantic symbol: {symbol_id!r}")
        return self._symbols[symbol_id]

    def find_by_kind(self, kind: SymbolKind) -> list[SemanticSymbol]:
        return [s for s in self.all_symbols() if s.kind == kind]

    def find_for_profile(self, profile_id: str) -> list[SemanticSymbol]:
        return [s for s in self.all_symbols() if profile_id in s.addresses]

    def all_symbols(self) -> list[SemanticSymbol]:
        return [self._symbols[k] for k in sorted(self._symbols)]

    def __len__(self) -> int:
        return len(self._symbols)

    def __contains__(self, symbol_id: str) -> bool:
        return symbol_id in self._symbols
