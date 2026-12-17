"""SemanticSymbol models and SymbolRegistry (Spec 4.3, 6.4, 6.5)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import Address, AddressSpace, EvidenceLevel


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
    """Profile-scoped address binding for a SemanticSymbol."""

    profile_id: str
    address: Address
    size: int = 4
    expected_bytes_hex: str | None = None
    expected_sha256: str | None = None
    evidence_level: EvidenceLevel = EvidenceLevel.STATIC_VERIFIED
    evidence_refs: tuple[str, ...] = ()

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
        level_raw = data.get("evidence_level") or EvidenceLevel.STATIC_VERIFIED.value
        return cls(
            profile_id=profile_id,
            address=addr,
            size=size,
            expected_bytes_hex=data.get("expected_bytes_hex"),
            expected_sha256=data.get("expected_sha256"),
            evidence_level=EvidenceLevel(str(level_raw)),
            evidence_refs=tuple(data.get("evidence_refs") or ()),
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
    evidence_level: EvidenceLevel = EvidenceLevel.STATIC_VERIFIED
    evidence_references: tuple[str, ...] = ()
    tags: frozenset[str] = frozenset()

    def address_for(self, profile_id: str) -> SymbolAddress | None:
        """Return address strictly bound to `profile_id` (no silent cross-profile inheritance)."""
        return self.addresses.get(profile_id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SemanticSymbol:
        kind_raw = str(data["kind"]).upper()
        kind = SymbolKind(kind_raw)
        addrs: dict[str, SymbolAddress] = {}
        for item in data.get("addresses") or data.get("versions") or []:
            sa = SymbolAddress.from_dict(item)
            addrs[sa.profile_id] = sa
        sigs = tuple(SymbolSignature.from_dict(s) for s in (data.get("signature") or data.get("signatures") or []))
        ev = data.get("evidence") or {}
        ev_level = EvidenceLevel(str(ev.get("level", EvidenceLevel.STATIC_VERIFIED.value)))
        ev_refs = tuple(str(r) for r in (ev.get("references") or ()))
        return cls(
            symbol_id=str(data["symbol_id"]),
            kind=kind,
            description=str(data.get("description", "")),
            addresses=addrs,
            signatures=sigs,
            semantics=SymbolSemantics.from_dict(data.get("semantics")),
            evidence_level=ev_level,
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
                    "evidence_level": sa.evidence_level.value,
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
                "level": self.evidence_level.value,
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
