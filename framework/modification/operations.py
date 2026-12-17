"""Standardized declarative Operation specifications (Spec 4.6) with full round-trip serialization."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class OperationKind(StrEnum):
    BYTE_REPLACE = "ByteReplace"
    INSTRUCTION_PATCH = "InstructionPatch"
    HOOK_INSTALL = "HookInstall"
    CODE_INJECTION = "CodeInjection"
    BRANCH_RELOCATION = "BranchRelocation"
    DATA_REPLACE = "DataReplace"
    STRUCTURE_TRANSFORM = "StructureTransform"
    TABLE_TRANSFORM = "TableTransform"
    RESOURCE_APPEND = "ResourceAppend"
    IDENTITY_UPDATE = "IdentityUpdate"
    COMPOSITE_OPERATION = "CompositeOperation"


@dataclass(frozen=True)
class OperationSpec:
    """Base class for all serializable, auditable modification operations."""

    kind: OperationKind

    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError


@dataclass(frozen=True)
class ByteReplace(OperationSpec):
    """Equal-length byte replacement with mandatory preimage."""

    old_hex: str
    new_hex: str
    kind: OperationKind = field(default=OperationKind.BYTE_REPLACE, init=False)

    def __post_init__(self) -> None:
        old_b = bytes.fromhex(self.old_hex)
        new_b = bytes.fromhex(self.new_hex)
        if len(old_b) != len(new_b):
            raise ValueError(
                f"ByteReplace requires equal-length preimage/postimage "
                f"({len(old_b)} B != {len(new_b)} B)"
            )

    @property
    def old_bytes(self) -> bytes:
        return bytes.fromhex(self.old_hex)

    @property
    def new_bytes(self) -> bytes:
        return bytes.fromhex(self.new_hex)

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind.value, "old_hex": self.old_hex, "new_hex": self.new_hex}


@dataclass(frozen=True)
class InstructionPatch(OperationSpec):
    """Instruction-level replacement (ARM64 4-byte aligned by default)."""

    old_hex: str
    new_hex: str
    architecture: str = "aarch64"
    old_asm: str = ""
    new_asm: str = ""
    kind: OperationKind = field(default=OperationKind.INSTRUCTION_PATCH, init=False)

    def __post_init__(self) -> None:
        old_b = bytes.fromhex(self.old_hex)
        new_b = bytes.fromhex(self.new_hex)
        if len(old_b) != len(new_b):
            raise ValueError(
                f"InstructionPatch requires equal-length encodings ({len(old_b)} != {len(new_b)})"
            )
        if self.architecture in ("aarch64", "arm64") and len(new_b) % 4 != 0:
            raise ValueError(
                f"AArch64 InstructionPatch length must be a multiple of 4, got {len(new_b)}"
            )

    @property
    def old_bytes(self) -> bytes:
        return bytes.fromhex(self.old_hex)

    @property
    def new_bytes(self) -> bytes:
        return bytes.fromhex(self.new_hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "architecture": self.architecture,
            "old_asm": self.old_asm,
            "new_asm": self.new_asm,
        }


@dataclass(frozen=True)
class HookInstall(OperationSpec):
    """Install a registered Hook (must go through HookRegistry; Spec 4.6 & 8.1)."""

    hook_id: str
    mode: str  # PRE | POST | REPLACE | CONDITIONAL | CHAIN | EVENT
    handler_name: str
    priority: int = 100
    target_symbol: str | None = None
    trampoline_resource_id: str | None = None
    trampoline_code_hex: str = ""
    trampoline_va: int | None = None
    old_instruction_hex: str = ""
    new_instruction_hex: str = ""
    preserve_original: bool = True
    preserve_registers: bool = True
    preserve_stack: bool = True
    restore_control_flow: bool = True
    calling_convention: str = "aapcs64"
    kind: OperationKind = field(default=OperationKind.HOOK_INSTALL, init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "hook_id": self.hook_id,
            "mode": self.mode,
            "handler_name": self.handler_name,
            "priority": self.priority,
            "target_symbol": self.target_symbol,
            "trampoline_resource_id": self.trampoline_resource_id,
            "trampoline_code_hex": self.trampoline_code_hex,
            "trampoline_va": hex(self.trampoline_va) if self.trampoline_va is not None else None,
            "old_instruction_hex": self.old_instruction_hex,
            "new_instruction_hex": self.new_instruction_hex,
            "preserve_original": self.preserve_original,
            "preserve_registers": self.preserve_registers,
            "preserve_stack": self.preserve_stack,
            "restore_control_flow": self.restore_control_flow,
            "calling_convention": self.calling_convention,
        }


@dataclass(frozen=True)
class CodeInjection(OperationSpec):
    """Inject an executable code unit via the unified CodeAllocator."""

    resource_id: str
    code_hex: str
    alignment: int = 16
    executable: bool = True
    require_zero_preimage: bool = True
    preferred_va: int | None = None
    branch_reach_from_vas: tuple[int, ...] = ()
    has_embedded_data: bool = False
    kind: OperationKind = field(default=OperationKind.CODE_INJECTION, init=False)

    @property
    def code_bytes(self) -> bytes:
        return bytes.fromhex(self.code_hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "resource_id": self.resource_id,
            "code_hex": self.code_hex,
            "alignment": self.alignment,
            "executable": self.executable,
            "require_zero_preimage": self.require_zero_preimage,
            "preferred_va": hex(self.preferred_va) if self.preferred_va is not None else None,
            "branch_reach_from_vas": [hex(v) for v in self.branch_reach_from_vas],
            "has_embedded_data": self.has_embedded_data,
        }


@dataclass(frozen=True)
class BranchRelocation(OperationSpec):
    """Re-encode or migrate a branch instruction recording source, target, and semantics."""

    source_va: int
    old_target_va: int
    new_target_va: int
    branch_mnemonic: str = "b"  # b | bl
    old_instruction_hex: str = ""
    semantic_note: str = ""
    kind: OperationKind = field(default=OperationKind.BRANCH_RELOCATION, init=False)

    def __post_init__(self) -> None:
        if self.branch_mnemonic not in ("b", "bl"):
            raise ValueError(f"unsupported branch mnemonic: {self.branch_mnemonic!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "source_va": hex(self.source_va),
            "old_target_va": hex(self.old_target_va),
            "new_target_va": hex(self.new_target_va),
            "branch_mnemonic": self.branch_mnemonic,
            "old_instruction_hex": self.old_instruction_hex,
            "semantic_note": self.semantic_note,
        }


@dataclass(frozen=True)
class DataReplace(OperationSpec):
    """Replace a data/payload region (e.g., neural model weights) with preimage & digest checks."""

    payload_id: str
    size: int
    old_sha256: str
    new_sha256: str
    old_hex: str = ""
    new_hex: str = ""
    payload_path: str | None = None
    header_offset: int = 0
    kind: OperationKind = field(default=OperationKind.DATA_REPLACE, init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "payload_id": self.payload_id,
            "size": self.size,
            "old_sha256": self.old_sha256,
            "new_sha256": self.new_sha256,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "payload_path": self.payload_path,
            "header_offset": self.header_offset,
        }


@dataclass(frozen=True)
class StructureTransform(OperationSpec):
    """Transform named fields of an in-firmware data structure."""

    structure_id: str
    field_name: str
    entry_index: int = 0
    old_hex: str = ""
    new_hex: str = ""
    transform_action: str = "replace"  # replace | restore_stock | add_delta
    delta: int = 0
    kind: OperationKind = field(default=OperationKind.STRUCTURE_TRANSFORM, init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "structure_id": self.structure_id,
            "field_name": self.field_name,
            "entry_index": self.entry_index,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "transform_action": self.transform_action,
            "delta": self.delta,
        }


@dataclass(frozen=True)
class TableTransform(OperationSpec):
    """Rebuild or transform an in-firmware table (e.g., menu rows, string class tables)."""

    table_id: str
    action: str  # rebuild | replace_entries | migrate_ids
    entries: tuple[dict[str, Any], ...] = ()
    old_hex: str = ""
    new_hex: str = ""
    kind: OperationKind = field(default=OperationKind.TABLE_TRANSFORM, init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "table_id": self.table_id,
            "action": self.action,
            "entries": list(self.entries),
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
        }


@dataclass(frozen=True)
class ResourceAppend(OperationSpec):
    """Append a resource/payload beyond baseline MAIN end via ResourceAllocator."""

    resource_id: str
    data_hex: str
    alignment: int = 16
    target_offset: int | None = None
    kind: OperationKind = field(default=OperationKind.RESOURCE_APPEND, init=False)

    @property
    def data_bytes(self) -> bytes:
        return bytes.fromhex(self.data_hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "resource_id": self.resource_id,
            "data_hex": self.data_hex,
            "alignment": self.alignment,
            "target_offset": hex(self.target_offset) if self.target_offset is not None else None,
        }


@dataclass(frozen=True)
class IdentityUpdate(OperationSpec):
    """Terminal firmware identity stamp (ONLY permitted for identity feature/module; Spec 4.6)."""

    firmware_version: str
    stamp_build_id: bool = True
    stamp_tail_banner: bool = True
    guard_crc16_neighborhood: bool = True
    kind: OperationKind = field(default=OperationKind.IDENTITY_UPDATE, init=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "firmware_version": self.firmware_version,
            "stamp_build_id": self.stamp_build_id,
            "stamp_tail_banner": self.stamp_tail_banner,
            "guard_crc16_neighborhood": self.guard_crc16_neighborhood,
        }


@dataclass(frozen=True)
class CompositeOperation(OperationSpec):
    """Atomic grouping of multiple sub-operations (all succeed or transaction rolls back)."""

    operations: tuple[OperationSpec, ...]
    description: str = ""
    kind: OperationKind = field(default=OperationKind.COMPOSITE_OPERATION, init=False)

    def __post_init__(self) -> None:
        if not self.operations:
            raise ValueError("CompositeOperation must contain at least one sub-operation")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "description": self.description,
            "operations": [op.to_dict() for op in self.operations],
        }


def _opt_int(val: Any) -> int | None:
    if val is None:
        return None
    return int(val, 0) if isinstance(val, str) else int(val)


def operation_from_dict(data: dict[str, Any]) -> OperationSpec:
    """Deserialize any standardized OperationSpec from a dictionary."""
    kind = OperationKind(str(data["kind"]))
    if kind == OperationKind.BYTE_REPLACE:
        return ByteReplace(old_hex=str(data["old_hex"]), new_hex=str(data["new_hex"]))
    if kind == OperationKind.INSTRUCTION_PATCH:
        return InstructionPatch(
            old_hex=str(data["old_hex"]),
            new_hex=str(data["new_hex"]),
            architecture=str(data.get("architecture", "aarch64")),
            old_asm=str(data.get("old_asm", "")),
            new_asm=str(data.get("new_asm", "")),
        )
    if kind == OperationKind.HOOK_INSTALL:
        return HookInstall(
            hook_id=str(data["hook_id"]),
            mode=str(data["mode"]),
            handler_name=str(data["handler_name"]),
            priority=int(data.get("priority", 100)),
            target_symbol=data.get("target_symbol"),
            trampoline_resource_id=data.get("trampoline_resource_id"),
            trampoline_code_hex=str(data.get("trampoline_code_hex", "")),
            trampoline_va=_opt_int(data.get("trampoline_va")),
            old_instruction_hex=str(data.get("old_instruction_hex", "")),
            new_instruction_hex=str(data.get("new_instruction_hex", "")),
            preserve_original=bool(data.get("preserve_original", True)),
            preserve_registers=bool(data.get("preserve_registers", True)),
            preserve_stack=bool(data.get("preserve_stack", True)),
            restore_control_flow=bool(data.get("restore_control_flow", True)),
            calling_convention=str(data.get("calling_convention", "aapcs64")),
        )
    if kind == OperationKind.CODE_INJECTION:
        return CodeInjection(
            resource_id=str(data["resource_id"]),
            code_hex=str(data["code_hex"]),
            alignment=int(data.get("alignment", 16)),
            executable=bool(data.get("executable", True)),
            require_zero_preimage=bool(data.get("require_zero_preimage", True)),
            preferred_va=_opt_int(data.get("preferred_va")),
            branch_reach_from_vas=tuple(
                int(v, 0) if isinstance(v, str) else int(v)
                for v in (data.get("branch_reach_from_vas") or ())
            ),
            has_embedded_data=bool(data.get("has_embedded_data", False)),
        )
    if kind == OperationKind.BRANCH_RELOCATION:
        return BranchRelocation(
            source_va=_opt_int(data["source_va"]) or 0,
            old_target_va=_opt_int(data["old_target_va"]) or 0,
            new_target_va=_opt_int(data["new_target_va"]) or 0,
            branch_mnemonic=str(data.get("branch_mnemonic", "b")),
            old_instruction_hex=str(data.get("old_instruction_hex", "")),
            semantic_note=str(data.get("semantic_note", "")),
        )
    if kind == OperationKind.DATA_REPLACE:
        return DataReplace(
            payload_id=str(data["payload_id"]),
            size=int(data["size"]),
            old_sha256=str(data["old_sha256"]),
            new_sha256=str(data["new_sha256"]),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
            payload_path=data.get("payload_path"),
            header_offset=int(data.get("header_offset", 0)),
        )
    if kind == OperationKind.STRUCTURE_TRANSFORM:
        return StructureTransform(
            structure_id=str(data["structure_id"]),
            field_name=str(data["field_name"]),
            entry_index=int(data.get("entry_index", 0)),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
            transform_action=str(data.get("transform_action", "replace")),
            delta=int(data.get("delta", 0)),
        )
    if kind == OperationKind.TABLE_TRANSFORM:
        return TableTransform(
            table_id=str(data["table_id"]),
            action=str(data["action"]),
            entries=tuple(data.get("entries") or ()),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
        )
    if kind == OperationKind.RESOURCE_APPEND:
        return ResourceAppend(
            resource_id=str(data["resource_id"]),
            data_hex=str(data["data_hex"]),
            alignment=int(data.get("alignment", 16)),
            target_offset=_opt_int(data.get("target_offset")),
        )
    if kind == OperationKind.IDENTITY_UPDATE:
        return IdentityUpdate(
            firmware_version=str(data["firmware_version"]),
            stamp_build_id=bool(data.get("stamp_build_id", True)),
            stamp_tail_banner=bool(data.get("stamp_tail_banner", True)),
            guard_crc16_neighborhood=bool(data.get("guard_crc16_neighborhood", True)),
        )
    if kind == OperationKind.COMPOSITE_OPERATION:
        sub_ops = tuple(operation_from_dict(x) for x in data["operations"])
        return CompositeOperation(
            operations=sub_ops,
            description=str(data.get("description", "")),
        )
    raise ValueError(f"unsupported OperationKind: {kind!r}")
