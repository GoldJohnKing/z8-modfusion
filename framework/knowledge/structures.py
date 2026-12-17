"""Firmware structures, memory/file regions, version diffs, and unified KnowledgeBase."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import Address, AddressSpace
from .profile import FirmwareProfile
from .symbols import SymbolRegistry


@dataclass(frozen=True)
class StructureFieldDef:
    name: str
    offset: int
    size: int
    field_type: str
    description: str = ""
    semantic_role: str | None = None
    invariants: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StructureFieldDef:
        off = data["offset"]
        sz = data["size"]
        return cls(
            name=str(data["name"]),
            offset=int(off, 0) if isinstance(off, str) else int(off),
            size=int(sz, 0) if isinstance(sz, str) else int(sz),
            field_type=str(data.get("type", "bytes")),
            description=str(data.get("description", "")),
            semantic_role=data.get("semantic_role"),
            invariants=tuple(str(x) for x in (data.get("invariants") or ())),
        )


@dataclass(frozen=True)
class StructureDef:
    """Layout definition of an in-firmware data structure or table entry."""

    structure_id: str
    size: int
    description: str = ""
    fields: dict[str, StructureFieldDef] = field(default_factory=dict)
    base_symbol: str | None = None
    profiles: tuple[str, ...] = ()

    def get_field(self, field_name: str) -> StructureFieldDef:
        if field_name not in self.fields:
            raise KeyError(f"structure {self.structure_id!r} has no field {field_name!r}")
        return self.fields[field_name]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StructureDef:
        sz = data["size"]
        fields_map: dict[str, StructureFieldDef] = {}
        for fitem in data.get("fields") or []:
            fd = StructureFieldDef.from_dict(fitem)
            fields_map[fd.name] = fd
        return cls(
            structure_id=str(data["structure_id"]),
            size=int(sz, 0) if isinstance(sz, str) else int(sz),
            description=str(data.get("description", "")),
            fields=fields_map,
            base_symbol=data.get("base_symbol"),
            profiles=tuple(str(p) for p in (data.get("profiles") or ())),
        )


@dataclass(frozen=True)
class RegionPermissions:
    read: bool = True
    write: bool = False
    execute: bool = False


@dataclass(frozen=True)
class RegionDef:
    """Named firmware file/memory region with permissions, state, and allocator constraints."""

    region_id: str
    address_space: str
    start: int
    end: int
    state: str = "RESERVED"  # AVAILABLE | RESERVED | ALLOCATED | PROTECTED | ALIAS_WINDOW
    permissions: RegionPermissions = field(default_factory=RegionPermissions)
    alignment: int = 16
    copied_to_ram: bool = False
    ram_alias_checked: bool = False
    reserved: bool = False
    description: str = ""
    profiles: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def size(self) -> int:
        return self.end - self.start

    @property
    def start_address(self) -> Address:
        return Address(self.address_space, self.start)

    @property
    def end_address(self) -> Address:
        return Address(self.address_space, self.end)

    def applies_to(self, profile_id: str) -> bool:
        return not self.profiles or profile_id in self.profiles

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RegionDef:
        def _to_int(v: Any) -> int:
            return int(v, 0) if isinstance(v, str) else int(v)

        perms_raw = data.get("permissions") or {}
        perms = RegionPermissions(
            read=bool(perms_raw.get("read", True)),
            write=bool(perms_raw.get("write", False)),
            execute=bool(perms_raw.get("execute", False)),
        )
        cons = data.get("constraints") or {}
        return cls(
            region_id=str(data["region_id"]),
            address_space=AddressSpace.normalize(str(data["address_space"])),
            start=_to_int(data["start"]),
            end=_to_int(data["end"]),
            state=str(data.get("state", "RESERVED")).upper(),
            permissions=perms,
            alignment=int(cons.get("alignment", data.get("alignment", 16))),
            copied_to_ram=bool(cons.get("copied_to_ram", False)),
            ram_alias_checked=bool(cons.get("ram_alias_checked", False)),
            reserved=bool(cons.get("reserved", str(data.get("state", "")).upper() != "AVAILABLE")),
            description=str(data.get("description", "")),
            profiles=tuple(str(p) for p in (data.get("profiles") or ())),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass(frozen=True)
class FirmwareDiff:
    """Structured cross-version symbol & layout delta between two profiles."""

    from_profile: str
    to_profile: str
    symbol_shifts: dict[str, dict[str, Any]] = field(default_factory=dict)
    notes: tuple[str, ...] = ()

    @classmethod
    def from_file(cls, path: Path) -> FirmwareDiff:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            from_profile=str(raw["from_profile"]),
            to_profile=str(raw["to_profile"]),
            symbol_shifts=dict(raw.get("symbol_shifts") or {}),
            notes=tuple(str(n) for n in (raw.get("notes") or ())),
        )


class KnowledgeBase:
    """Unified Firmware Knowledge Base loaded for a FirmwareProfile (Spec Section 6)."""

    def __init__(self, profile: FirmwareProfile) -> None:
        self.profile = profile
        self.symbols = SymbolRegistry()
        self.structures: dict[str, StructureDef] = {}
        self.regions: dict[str, RegionDef] = {}
        self.diffs: list[FirmwareDiff] = []

    @classmethod
    def load_for_profile(cls, profile: FirmwareProfile) -> KnowledgeBase:
        kb = cls(profile)
        root = profile.firmware_root
        if root is None:
            return kb

        for rel in profile.symbols_files:
            p = root / rel
            if p.is_file():
                kb.symbols.load_file(p)

        for rel in profile.structures_files:
            p = root / rel
            if p.is_file():
                raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                for item in raw.get("structures") or []:
                    sd = StructureDef.from_dict(item)
                    kb.structures[sd.structure_id] = sd

        for rel in profile.regions_files:
            p = root / rel
            if p.is_file():
                raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                for item in raw.get("regions") or []:
                    rd = RegionDef.from_dict(item)
                    if rd.applies_to(profile.profile_id):
                        kb.regions[rd.region_id] = rd

        for rel in profile.diffs_files:
            p = root / rel
            if p.is_file():
                kb.diffs.append(FirmwareDiff.from_file(p))

        return kb

    def available_code_regions(self) -> list[RegionDef]:
        return [
            r
            for r in self.regions.values()
            if r.state == "AVAILABLE" and not r.reserved and r.permissions.execute
        ]

    def alias_windows(self) -> list[RegionDef]:
        return [r for r in self.regions.values() if r.state == "ALIAS_WINDOW"]

    def reserved_regions(self) -> list[RegionDef]:
        return [r for r in self.regions.values() if r.state in ("RESERVED", "PROTECTED")]

    def summary(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile.profile_id,
            "symbol_count": len(self.symbols),
            "profile_bound_symbols": len(self.symbols.find_for_profile(self.profile.profile_id)),
            "structure_count": len(self.structures),
            "region_count": len(self.regions),
            "available_code_regions": [r.region_id for r in self.available_code_regions()],
            "diff_count": len(self.diffs),
        }
