"""FirmwareProfile model, address space translation, and fail-closed firmware identification."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import Address, AddressSpace, FirmwareArtifact


class ProfileIdentificationError(RuntimeError):
    """Raised when an input firmware cannot be uniquely matched to a known FirmwareProfile."""


@dataclass(frozen=True)
class AddressSpaceSpec:
    """Address space definition in a FirmwareProfile."""

    id: str
    type: str
    base: int = 0
    file_offset_start: int | None = None
    file_offset_end: int | None = None

    @property
    def canonical_id(self) -> str:
        return AddressSpace.normalize(self.id)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AddressSpaceSpec:
        def _opt_int(v: Any) -> int | None:
            if v is None:
                return None
            return int(v, 0) if isinstance(v, str) else int(v)

        raw_base = data.get("base", 0)
        base = int(raw_base, 0) if isinstance(raw_base, str) else int(raw_base)
        return cls(
            id=str(data["id"]),
            type=str(data["type"]),
            base=base,
            file_offset_start=_opt_int(data.get("file_offset_start")),
            file_offset_end=_opt_int(data.get("file_offset_end")),
        )


@dataclass(frozen=True)
class ComponentSpec:
    name: str
    format: str
    address_space: str
    size: int | None = None

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> ComponentSpec:
        size = data.get("size")
        return cls(
            name=name,
            format=str(data.get("format", "raw")),
            address_space=AddressSpace.normalize(str(data.get("address_space", "FILE_OFFSET"))),
            size=int(size) if size is not None else None,
        )


@dataclass(frozen=True)
class FirmwareProfile:
    """Immutable, versioned description of a verified firmware baseline (modfusion-firmware/v1)."""

    schema: str
    profile_id: str
    vendor: str
    device: str
    architecture: str
    version: str = "1.0.0"
    parent_profile: str | None = None
    package_sha256: str | None = None
    package_size: int | None = None
    main_sha256: str | None = None
    main_size: int | None = None
    stock_main_sha256: str | None = None
    stock_main_size: int | None = None
    source_project: str | None = None
    source_revision: str | None = None
    build_id: str | None = None
    address_spaces: dict[str, AddressSpaceSpec] = field(default_factory=dict)
    components: dict[str, ComponentSpec] = field(default_factory=dict)
    symbols_files: tuple[str, ...] = ()
    structures_files: tuple[str, ...] = ()
    regions_files: tuple[str, ...] = ()
    evidence_files: tuple[str, ...] = ()
    identity_layout: dict[str, Any] = field(default_factory=dict)
    string_id_policy: dict[str, Any] = field(default_factory=dict)
    capabilities: frozenset[str] = frozenset()
    embedded_capabilities: tuple[str, ...] = ()
    toolchains: dict[str, Any] = field(default_factory=dict)
    limitations: tuple[str, ...] = ()
    source_path: Path | None = None
    firmware_root: Path | None = None

    def main_va_base(self) -> int:
        spec = self.address_spaces.get(AddressSpace.MAIN_VA.value)
        if spec is None:
            raise KeyError(f"profile {self.profile_id} defines no MAIN_VA address space")
        return spec.base

    def to_file_offset(self, addr: Address) -> int:
        """Convert a typed Address into a MAIN file offset using profile mapping rules."""
        space = AddressSpace.normalize(addr.space)
        if space == AddressSpace.FILE_OFFSET.value:
            return addr.value
        if space == AddressSpace.MAIN_VA.value:
            base = self.main_va_base()
            if addr.value < base:
                raise ValueError(
                    f"MAIN_VA {addr.value:#x} below profile {self.profile_id} base {base:#x}"
                )
            return addr.value - base
        if space == AddressSpace.RAM_VA.value:
            spec = self.address_spaces.get(AddressSpace.RAM_VA.value)
            if (
                spec is None
                or spec.file_offset_start is None
                or spec.file_offset_end is None
            ):
                raise ValueError(
                    f"profile {self.profile_id} has no RAM_VA -> FILE_OFFSET alias window"
                )
            span = spec.file_offset_end - spec.file_offset_start
            if not (spec.base <= addr.value < spec.base + span):
                raise ValueError(
                    f"RAM_VA {addr.value:#x} outside init-data alias window "
                    f"[{spec.base:#x}, {spec.base + span:#x})"
                )
            return spec.file_offset_start + (addr.value - spec.base)
        raise ValueError(
            f"cannot translate address space {addr.space!r} to FILE_OFFSET in profile {self.profile_id}"
        )

    def to_main_va(self, addr: Address) -> int:
        """Convert a typed Address into MAIN_VA using profile mapping rules."""
        space = AddressSpace.normalize(addr.space)
        if space == AddressSpace.MAIN_VA.value:
            return addr.value
        off = self.to_file_offset(addr)
        return self.main_va_base() + off

    def translate(self, addr: Address, target_space: str) -> Address:
        target = AddressSpace.normalize(target_space)
        if addr.space == target:
            return addr
        if target == AddressSpace.FILE_OFFSET.value:
            return Address(AddressSpace.FILE_OFFSET.value, self.to_file_offset(addr))
        if target == AddressSpace.MAIN_VA.value:
            return Address(AddressSpace.MAIN_VA.value, self.to_main_va(addr))
        if target == AddressSpace.RAM_VA.value:
            spec = self.address_spaces.get(AddressSpace.RAM_VA.value)
            if (
                spec is None
                or spec.file_offset_start is None
                or spec.file_offset_end is None
            ):
                raise ValueError(
                    f"profile {self.profile_id} defines no RAM_VA alias window"
                )
            off = self.to_file_offset(addr)
            if not (spec.file_offset_start <= off < spec.file_offset_end):
                raise ValueError(
                    f"file offset {off:#x} outside RAM alias window "
                    f"[{spec.file_offset_start:#x}, {spec.file_offset_end:#x})"
                )
            return Address(AddressSpace.RAM_VA.value, spec.base + (off - spec.file_offset_start))
        raise ValueError(f"unsupported address translation {addr.space} -> {target}")

    def matches_artifact(self, artifact: FirmwareArtifact) -> str | None:
        """Return match role ('package', 'base_main', 'stock_main') or None."""
        if (
            self.package_sha256
            and artifact.sha256.lower() == self.package_sha256.lower()
            and (self.package_size is None or artifact.size == self.package_size)
        ):
            return "package"
        if (
            self.main_sha256
            and artifact.sha256.lower() == self.main_sha256.lower()
            and (self.main_size is None or artifact.size == self.main_size)
        ):
            return "base_main"
        if (
            self.stock_main_sha256
            and artifact.sha256.lower() == self.stock_main_sha256.lower()
            and (self.stock_main_size is None or artifact.size == self.stock_main_size)
        ):
            return "stock_main"
        return None

    def has_capability(self, cap: str) -> bool:
        return cap in self.capabilities

    @classmethod
    def from_yaml_file(cls, path: Path) -> FirmwareProfile:
        p = Path(path).resolve()
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TypeError(f"invalid firmware profile YAML: {p}")
        schema = str(raw.get("schema", ""))
        if not schema.startswith("modfusion-firmware/"):
            raise ValueError(f"unsupported firmware profile schema {schema!r} in {p}")

        inp = raw.get("input") or {}
        base = raw.get("base") or {}
        stock = raw.get("stock") or {}

        spaces: dict[str, AddressSpaceSpec] = {}
        for item in raw.get("address_spaces") or []:
            spec = AddressSpaceSpec.from_dict(item)
            spaces[spec.canonical_id] = spec

        comps: dict[str, ComponentSpec] = {}
        for cname, cdata in (raw.get("components") or {}).items():
            comps[cname] = ComponentSpec.from_dict(cname, cdata or {})

        def _extract_db_list(section: Any) -> tuple[str, ...]:
            if not section:
                return ()
            if isinstance(section, str):
                return (section,)
            if isinstance(section, list):
                return tuple(str(x) for x in section)
            if isinstance(section, dict):
                if "databases" in section:
                    return tuple(str(x) for x in section["databases"])
                if "database" in section:
                    return (str(section["database"]),)
            return ()

        # Firmware root is parent of `profiles/` directory
        fw_root = p.parent.parent if p.parent.name == "profiles" else p.parent

        parent_raw = raw.get("parent_profile")
        return cls(
            schema=schema,
            profile_id=str(raw["profile_id"]),
            vendor=str(raw["vendor"]),
            device=str(raw["device"]),
            architecture=str(raw["architecture"]),
            version=str(raw.get("version", "1.0.0")),
            parent_profile=str(parent_raw) if parent_raw is not None else None,
            package_sha256=inp.get("package_sha256"),
            package_size=int(inp["package_size"]) if inp.get("package_size") is not None else None,
            main_sha256=base.get("main_sha256"),
            main_size=int(base["main_size"]) if base.get("main_size") is not None else None,
            stock_main_sha256=stock.get("main_sha256"),
            stock_main_size=int(stock["main_size"]) if stock.get("main_size") is not None else None,
            source_project=base.get("source_project"),
            source_revision=base.get("source_revision"),
            build_id=str(base["build_id"]) if base.get("build_id") is not None else None,
            address_spaces=spaces,
            components=comps,
            symbols_files=_extract_db_list(raw.get("symbols")),
            structures_files=_extract_db_list(raw.get("structures")),
            regions_files=_extract_db_list(raw.get("regions")),
            evidence_files=_extract_db_list(raw.get("evidence")),
            identity_layout=dict(raw.get("identity_layout") or {}),
            string_id_policy=dict(raw.get("string_id_policy") or {}),
            capabilities=frozenset(str(c) for c in (raw.get("capabilities") or [])),
            embedded_capabilities=tuple(str(c) for c in (raw.get("embedded_capabilities") or ())),
            toolchains=dict(raw.get("toolchains") or {}),
            limitations=tuple(str(x) for x in (raw.get("limitations") or [])),
            source_path=p,
            firmware_root=fw_root,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "profile_id": self.profile_id,
            "version": self.version,
            "vendor": self.vendor,
            "device": self.device,
            "architecture": self.architecture,
            "parent_profile": self.parent_profile,
            "input": {
                "package_sha256": self.package_sha256,
                "package_size": self.package_size,
            },
            "base": {
                "main_sha256": self.main_sha256,
                "main_size": self.main_size,
                "source_project": self.source_project,
                "source_revision": self.source_revision,
                "build_id": self.build_id,
            },
            "address_spaces": [
                {
                    "id": s.canonical_id,
                    "type": s.type,
                    "base": hex(s.base),
                    **(
                        {
                            "file_offset_start": hex(s.file_offset_start),
                            "file_offset_end": hex(s.file_offset_end),
                        }
                        if s.file_offset_start is not None and s.file_offset_end is not None
                        else {}
                    ),
                }
                for s in self.address_spaces.values()
            ],
            "identity_layout": dict(self.identity_layout),
            "string_id_policy": dict(self.string_id_policy),
            "capabilities": sorted(self.capabilities),
            "embedded_capabilities": list(self.embedded_capabilities),
            "limitations": list(self.limitations),
        }


class ProfileRegistry:
    """Registry of all FirmwareProfiles discovered under firmware/*/profiles/*.yaml."""

    def __init__(self, firmware_root: Path) -> None:
        self.firmware_root = Path(firmware_root)
        self._profiles: dict[str, FirmwareProfile] = {}
        self.reload()

    def reload(self) -> None:
        self._profiles.clear()
        if not self.firmware_root.is_dir():
            return
        for path in sorted(self.firmware_root.glob("*/profiles/*.yaml")):
            prof = FirmwareProfile.from_yaml_file(path)
            if prof.profile_id in self._profiles:
                raise ValueError(f"duplicate FirmwareProfile ID: {prof.profile_id}")
            self._profiles[prof.profile_id] = prof

    def list_profiles(self) -> list[FirmwareProfile]:
        return [self._profiles[k] for k in sorted(self._profiles)]

    def get(self, profile_id: str) -> FirmwareProfile:
        if profile_id not in self._profiles:
            raise ProfileIdentificationError(
                f"unknown firmware profile {profile_id!r}; known: {sorted(self._profiles)}"
            )
        return self._profiles[profile_id]

    def match_artifact(self, artifact: FirmwareArtifact) -> list[tuple[FirmwareProfile, str]]:
        """Return all (profile, role) pairs matching artifact SHA-256 + size."""
        matches: list[tuple[FirmwareProfile, str]] = []
        for prof in self.list_profiles():
            role = prof.matches_artifact(artifact)
            if role is not None:
                matches.append((prof, role))
        return matches

    def identify(
        self,
        artifact: FirmwareArtifact,
        preferred_profile_id: str | None = None,
    ) -> FirmwareProfile:
        """Fail-closed identification by cryptographic hash & size (never filename)."""
        matches = self.match_artifact(artifact)
        if not matches:
            raise ProfileIdentificationError(
                f"unrecognized firmware artifact {artifact.filename!r} "
                f"(sha256={artifact.sha256}, size={artifact.size}): no matching FirmwareProfile"
            )
        if preferred_profile_id and preferred_profile_id != "auto":
            for prof, _role in matches:
                if prof.profile_id == preferred_profile_id:
                    return prof
            raise ProfileIdentificationError(
                f"artifact {artifact.filename!r} (sha256={artifact.sha256}) does not match "
                f"requested profile {preferred_profile_id!r}"
            )
        # Prefer exact base_main match over shared stock package/stock_main match
        base_matches = [p for p, role in matches if role == "base_main"]
        if len(base_matches) == 1:
            return base_matches[0]
        if len(matches) == 1:
            return matches[0][0]
        # Multiple profiles share the same official stock package or stock MAIN (e.g., stock and r32):
        # resolve uniquely to the root stock profile when exactly one root stock profile matches.
        stock_exact = [
            p
            for p, role in matches
            if role in ("package", "stock_main")
            and p.source_project is None
            and p.parent_profile is None
        ]
        if len(stock_exact) == 1 and all(r in ("package", "stock_main") for _, r in matches):
            return stock_exact[0]
        raise ProfileIdentificationError(
            f"ambiguous firmware artifact {artifact.filename!r} (sha256={artifact.sha256[:12]}…): "
            f"matches multiple profiles {[p.profile_id for p, _ in matches]}; specify profile explicitly"
        )


def identify_firmware(
    input_path: Path,
    firmware_root: Path,
    container_format: str = "auto",
) -> tuple[FirmwareArtifact, list[tuple[FirmwareProfile, str]]]:
    """Hash input firmware file and look up all matching FirmwareProfiles."""
    p = Path(input_path)
    fmt = container_format
    if fmt == "auto":
        fmt = "nikon-package" if p.suffix.lower() == ".bin" else "raw-main"
    artifact = FirmwareArtifact.from_file(p, container_format=fmt)
    registry = ProfileRegistry(firmware_root)
    return artifact, registry.match_artifact(artifact)


def load_firmware_profile(
    profile_id: str,
    firmware_root: Path,
) -> FirmwareProfile:
    """Load a specific FirmwareProfile by ID."""
    return ProfileRegistry(firmware_root).get(profile_id)
