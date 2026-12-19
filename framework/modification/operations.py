"""Standardized declarative Operation IR (Master Prompt §3.7, 18 canonical types + 2 extensions).

Every operation is immutable, strictly validated, and supports lossless JSON/dict
round-trip serialization via `to_dict()` and `operation_from_dict()`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class OperationKind(StrEnum):
    """All 18 Master Prompt §3.7 operation kinds plus TableTransform and ResourceAppend."""

    BYTE_WRITE = "ByteWrite"
    INSTRUCTION_PATCH = "InstructionPatch"
    HOOK = "Hook"
    HOOK_CHAIN = "HookChain"
    HOOK_DISPATCHER = "HookDispatcher"
    TRAMPOLINE = "Trampoline"
    CODE_INJECTION = "CodeInjection"
    FUNCTION_REPLACEMENT = "FunctionReplacement"
    FUNCTION_WRAPPER = "FunctionWrapper"
    STRUCTURE_FIELD_MODIFICATION = "StructureFieldModification"
    DATA_REPLACEMENT = "DataReplacement"
    RESOURCE_REPLACEMENT = "ResourceReplacement"
    RESOURCE_REFERENCE_MODIFICATION = "ResourceReferenceModification"
    RELATIVE_BRANCH_MODIFICATION = "RelativeBranchModification"
    CODE_RELOCATION = "CodeRelocation"
    COMPOSITE_MODIFICATION = "CompositeModification"
    CONDITIONAL_MODIFICATION = "ConditionalModification"
    FIRMWARE_IDENTITY_MODIFICATION = "FirmwareIdentityModification"
    # Additional retained operation kinds
    TABLE_TRANSFORM = "TableTransform"
    RESOURCE_APPEND = "ResourceAppend"

    # Backwards-compatible aliases (Enum aliases resolve to canonical members)
    BYTE_REPLACE = "ByteWrite"
    HOOK_INSTALL = "Hook"
    DATA_REPLACE = "DataReplacement"
    STRUCTURE_TRANSFORM = "StructureFieldModification"
    BRANCH_RELOCATION = "RelativeBranchModification"
    IDENTITY_UPDATE = "FirmwareIdentityModification"
    COMPOSITE_OPERATION = "CompositeModification"


_KIND_ALIASES: dict[str, OperationKind] = {
    "ByteReplace": OperationKind.BYTE_WRITE,
    "HookInstall": OperationKind.HOOK,
    "DataReplace": OperationKind.DATA_REPLACEMENT,
    "StructureTransform": OperationKind.STRUCTURE_FIELD_MODIFICATION,
    "BranchRelocation": OperationKind.RELATIVE_BRANCH_MODIFICATION,
    "IdentityUpdate": OperationKind.FIRMWARE_IDENTITY_MODIFICATION,
    "CompositeOperation": OperationKind.COMPOSITE_MODIFICATION,
}


def resolve_operation_kind(raw: str) -> OperationKind:
    """Resolve canonical or legacy alias OperationKind strings."""
    if raw in _KIND_ALIASES:
        return _KIND_ALIASES[raw]
    return OperationKind(raw)


def _opt_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, bool):
        raise TypeError(f"expected integer or hex string, got bool {val!r}")
    return int(val, 0) if isinstance(val, str) else int(val)


def _opt_hex(val: int | None) -> str | None:
    return hex(val) if val is not None else None


def _check_hex(value: str, label: str) -> bytes:
    if not value:
        return b""
    try:
        return bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError(f"{label} must be valid hexadecimal: {value!r}") from exc


@dataclass(frozen=True)
class OperationSpec:
    """Base class for all serializable, auditable modification operations."""

    kind: OperationKind

    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# 1. ByteWrite (alias: ByteReplace)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ByteWrite(OperationSpec):
    """Equal-length byte replacement with mandatory preimage."""

    old_hex: str
    new_hex: str
    kind: OperationKind = field(default=OperationKind.BYTE_WRITE, init=False)

    def __post_init__(self) -> None:
        old_b = _check_hex(self.old_hex, "ByteWrite.old_hex")
        new_b = _check_hex(self.new_hex, "ByteWrite.new_hex")
        if len(old_b) != len(new_b):
            raise ValueError(
                f"ByteWrite requires equal-length preimage/postimage "
                f"({len(old_b)} B != {len(new_b)} B)"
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
        }


# ---------------------------------------------------------------------------
# 2. InstructionPatch
# ---------------------------------------------------------------------------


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
        old_b = _check_hex(self.old_hex, "InstructionPatch.old_hex")
        new_b = _check_hex(self.new_hex, "InstructionPatch.new_hex")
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


# ---------------------------------------------------------------------------
# 3. Hook (alias: HookInstall)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Hook(OperationSpec):
    """Install a registered Hook through HookRegistry."""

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
    calling_convention: str = "aapcs64"
    preserve_original: bool = True
    preserve_registers: bool = True
    preserve_stack: bool = True
    restore_control_flow: bool = True
    kind: OperationKind = field(default=OperationKind.HOOK, init=False)

    def __post_init__(self) -> None:
        if not self.hook_id:
            raise ValueError("Hook.hook_id must be non-empty")
        _check_hex(self.trampoline_code_hex, "Hook.trampoline_code_hex")
        _check_hex(self.old_instruction_hex, "Hook.old_instruction_hex")
        _check_hex(self.new_instruction_hex, "Hook.new_instruction_hex")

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
            "trampoline_va": _opt_hex(self.trampoline_va),
            "old_instruction_hex": self.old_instruction_hex,
            "new_instruction_hex": self.new_instruction_hex,
            "calling_convention": self.calling_convention,
            "preserve_original": self.preserve_original,
            "preserve_registers": self.preserve_registers,
            "preserve_stack": self.preserve_stack,
            "restore_control_flow": self.restore_control_flow,
        }


# ---------------------------------------------------------------------------
# 4. HookChain
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HookChain(OperationSpec):
    """Multi-party chained hook installation synthesized by an integration composer."""

    hook_id: str
    chain_order: tuple[str, ...]
    entry_va: int | None = None
    dispatcher_va: int | None = None
    old_instruction_hex: str = ""
    new_instruction_hex: str = ""
    shim_code_hex: str = ""
    shim_va: int | None = None
    shim_resource_id: str | None = None
    kind: OperationKind = field(default=OperationKind.HOOK_CHAIN, init=False)

    def __post_init__(self) -> None:
        if not self.hook_id:
            raise ValueError("HookChain.hook_id must be non-empty")
        order = tuple(str(x) for x in self.chain_order)
        if not order:
            raise ValueError("HookChain.chain_order must be non-empty")
        object.__setattr__(self, "chain_order", order)
        _check_hex(self.old_instruction_hex, "HookChain.old_instruction_hex")
        _check_hex(self.new_instruction_hex, "HookChain.new_instruction_hex")
        _check_hex(self.shim_code_hex, "HookChain.shim_code_hex")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "hook_id": self.hook_id,
            "chain_order": list(self.chain_order),
            "entry_va": _opt_hex(self.entry_va),
            "dispatcher_va": _opt_hex(self.dispatcher_va),
            "old_instruction_hex": self.old_instruction_hex,
            "new_instruction_hex": self.new_instruction_hex,
            "shim_code_hex": self.shim_code_hex,
            "shim_va": _opt_hex(self.shim_va),
            "shim_resource_id": self.shim_resource_id,
        }


# ---------------------------------------------------------------------------
# 5. HookDispatcher
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class HookDispatcher(OperationSpec):
    """Synthesized dispatcher routing a shared hook point to multiple target VAs."""

    hook_id: str
    dispatcher_va: int | None = None
    dispatcher_code_hex: str = ""
    dispatch_targets: tuple[int, ...] = ()
    old_instruction_hex: str = ""
    new_instruction_hex: str = ""
    kind: OperationKind = field(default=OperationKind.HOOK_DISPATCHER, init=False)

    def __post_init__(self) -> None:
        if not self.hook_id:
            raise ValueError("HookDispatcher.hook_id must be non-empty")
        targets = tuple(int(v) for v in self.dispatch_targets)
        object.__setattr__(self, "dispatch_targets", targets)
        _check_hex(self.dispatcher_code_hex, "HookDispatcher.dispatcher_code_hex")
        _check_hex(self.old_instruction_hex, "HookDispatcher.old_instruction_hex")
        _check_hex(self.new_instruction_hex, "HookDispatcher.new_instruction_hex")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "hook_id": self.hook_id,
            "dispatcher_va": _opt_hex(self.dispatcher_va),
            "dispatcher_code_hex": self.dispatcher_code_hex,
            "dispatch_targets": [hex(v) for v in self.dispatch_targets],
            "old_instruction_hex": self.old_instruction_hex,
            "new_instruction_hex": self.new_instruction_hex,
        }


# ---------------------------------------------------------------------------
# 6. Trampoline
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Trampoline(OperationSpec):
    """Executable trampoline stub bridging a hook site to handler and return target."""

    resource_id: str
    code_hex: str
    target_va: int | None = None
    return_va: int | None = None
    alignment: int = 16
    allocated_va: int | None = None
    kind: OperationKind = field(default=OperationKind.TRAMPOLINE, init=False)

    def __post_init__(self) -> None:
        if not self.resource_id:
            raise ValueError("Trampoline.resource_id must be non-empty")
        _check_hex(self.code_hex, "Trampoline.code_hex")

    @property
    def code_bytes(self) -> bytes:
        return bytes.fromhex(self.code_hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "resource_id": self.resource_id,
            "code_hex": self.code_hex,
            "target_va": _opt_hex(self.target_va),
            "return_va": _opt_hex(self.return_va),
            "alignment": self.alignment,
            "allocated_va": _opt_hex(self.allocated_va),
        }


# ---------------------------------------------------------------------------
# 7. CodeInjection
# ---------------------------------------------------------------------------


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

    def __post_init__(self) -> None:
        if not self.resource_id:
            raise ValueError("CodeInjection.resource_id must be non-empty")
        _check_hex(self.code_hex, "CodeInjection.code_hex")
        object.__setattr__(
            self,
            "branch_reach_from_vas",
            tuple(int(v) for v in self.branch_reach_from_vas),
        )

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
            "preferred_va": _opt_hex(self.preferred_va),
            "branch_reach_from_vas": [hex(v) for v in self.branch_reach_from_vas],
            "has_embedded_data": self.has_embedded_data,
        }


# ---------------------------------------------------------------------------
# 8. FunctionReplacement
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FunctionReplacement(OperationSpec):
    """Full in-place replacement of a verified firmware function body."""

    symbol_id: str
    old_hex: str
    new_hex: str
    architecture: str = "aarch64"
    kind: OperationKind = field(default=OperationKind.FUNCTION_REPLACEMENT, init=False)

    def __post_init__(self) -> None:
        if not self.symbol_id:
            raise ValueError("FunctionReplacement.symbol_id must be non-empty")
        old_b = _check_hex(self.old_hex, "FunctionReplacement.old_hex")
        new_b = _check_hex(self.new_hex, "FunctionReplacement.new_hex")
        if len(old_b) != len(new_b):
            raise ValueError(
                f"FunctionReplacement requires equal-length bodies ({len(old_b)} != {len(new_b)})"
            )
        if self.architecture in ("aarch64", "arm64") and len(new_b) % 4 != 0:
            raise ValueError(
                f"AArch64 FunctionReplacement length must be a multiple of 4, got {len(new_b)}"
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
            "symbol_id": self.symbol_id,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "architecture": self.architecture,
        }


# ---------------------------------------------------------------------------
# 9. FunctionWrapper
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FunctionWrapper(OperationSpec):
    """Wrap an existing function entry with a pre/post wrapper stub."""

    symbol_id: str
    wrapper_va: int | None = None
    wrapper_code_hex: str = ""
    old_instruction_hex: str = ""
    new_instruction_hex: str = ""
    resource_id: str | None = None
    kind: OperationKind = field(default=OperationKind.FUNCTION_WRAPPER, init=False)

    def __post_init__(self) -> None:
        if not self.symbol_id:
            raise ValueError("FunctionWrapper.symbol_id must be non-empty")
        _check_hex(self.wrapper_code_hex, "FunctionWrapper.wrapper_code_hex")
        _check_hex(self.old_instruction_hex, "FunctionWrapper.old_instruction_hex")
        _check_hex(self.new_instruction_hex, "FunctionWrapper.new_instruction_hex")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "symbol_id": self.symbol_id,
            "wrapper_va": _opt_hex(self.wrapper_va),
            "wrapper_code_hex": self.wrapper_code_hex,
            "old_instruction_hex": self.old_instruction_hex,
            "new_instruction_hex": self.new_instruction_hex,
            "resource_id": self.resource_id,
        }


# ---------------------------------------------------------------------------
# 10. StructureFieldModification (alias: StructureTransform)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StructureFieldModification(OperationSpec):
    """Transform a named field of an in-firmware data structure with preimage checks."""

    structure_id: str
    field_name: str
    entry_index: int = 0
    transform_action: str = "replace"  # replace | restore_stock | add_delta
    old_hex: str = ""
    new_hex: str = ""
    delta: int = 0
    expected_old_int: int | None = None
    kind: OperationKind = field(
        default=OperationKind.STRUCTURE_FIELD_MODIFICATION, init=False
    )

    def __post_init__(self) -> None:
        if not self.structure_id or not self.field_name:
            raise ValueError("StructureFieldModification requires structure_id and field_name")
        _check_hex(self.old_hex, "StructureFieldModification.old_hex")
        _check_hex(self.new_hex, "StructureFieldModification.new_hex")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "structure_id": self.structure_id,
            "field_name": self.field_name,
            "entry_index": self.entry_index,
            "transform_action": self.transform_action,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "delta": self.delta,
            "expected_old_int": self.expected_old_int,
        }


# ---------------------------------------------------------------------------
# 11. DataReplacement (alias: DataReplace)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class DataReplacement(OperationSpec):
    """Replace a data/payload region (e.g. neural model weights) with preimage & digest checks."""

    old_hex: str = ""
    new_hex: str = ""
    old_sha256: str = ""
    new_sha256: str = ""
    payload_path: str | None = None
    payload_offset: int = 0
    payload_length: int = 0
    payload_id: str = ""
    kind: OperationKind = field(default=OperationKind.DATA_REPLACEMENT, init=False)

    def __post_init__(self) -> None:
        _check_hex(self.old_hex, "DataReplacement.old_hex")
        new_b = _check_hex(self.new_hex, "DataReplacement.new_hex")
        if self.payload_length == 0 and new_b:
            object.__setattr__(self, "payload_length", len(new_b))

    @property
    def size(self) -> int:
        return self.payload_length

    @property
    def header_offset(self) -> int:
        return self.payload_offset

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "old_sha256": self.old_sha256,
            "new_sha256": self.new_sha256,
            "payload_path": self.payload_path,
            "payload_offset": self.payload_offset,
            "payload_length": self.payload_length,
            "payload_id": self.payload_id,
        }


# ---------------------------------------------------------------------------
# 12. ResourceReplacement
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResourceReplacement(OperationSpec):
    """Replace an addressable firmware resource payload (fonts, icons, audio, tables)."""

    resource_id: str
    old_sha256: str = ""
    new_sha256: str = ""
    payload_path: str | None = None
    payload_offset: int = 0
    payload_length: int = 0
    old_hex: str = ""
    new_hex: str = ""
    kind: OperationKind = field(default=OperationKind.RESOURCE_REPLACEMENT, init=False)

    def __post_init__(self) -> None:
        if not self.resource_id:
            raise ValueError("ResourceReplacement.resource_id must be non-empty")
        _check_hex(self.old_hex, "ResourceReplacement.old_hex")
        new_b = _check_hex(self.new_hex, "ResourceReplacement.new_hex")
        if self.payload_length == 0 and new_b:
            object.__setattr__(self, "payload_length", len(new_b))

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "resource_id": self.resource_id,
            "old_sha256": self.old_sha256,
            "new_sha256": self.new_sha256,
            "payload_path": self.payload_path,
            "payload_offset": self.payload_offset,
            "payload_length": self.payload_length,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
        }


# ---------------------------------------------------------------------------
# 13. ResourceReferenceModification
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResourceReferenceModification(OperationSpec):
    """Re-encode a string/menu/resource ID reference (word32, cmp-imm12, etc.)."""

    resource_id: str
    old_id: int
    new_id: int
    old_hex: str = ""
    new_hex: str = ""
    encoding_kind: str = "word32"  # word32 | cmp-imm12 | imm12 | table_index
    kind: OperationKind = field(
        default=OperationKind.RESOURCE_REFERENCE_MODIFICATION, init=False
    )

    def __post_init__(self) -> None:
        if not self.resource_id:
            raise ValueError("ResourceReferenceModification.resource_id must be non-empty")
        _check_hex(self.old_hex, "ResourceReferenceModification.old_hex")
        _check_hex(self.new_hex, "ResourceReferenceModification.new_hex")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "resource_id": self.resource_id,
            "old_id": self.old_id,
            "new_id": self.new_id,
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "encoding_kind": self.encoding_kind,
        }


# ---------------------------------------------------------------------------
# 14. RelativeBranchModification (alias: BranchRelocation)
# ---------------------------------------------------------------------------


_VALID_BRANCH_KINDS = frozenset({"b", "bl", "b.cond", "cbz", "cbnz", "tbz", "tbnz"})


@dataclass(frozen=True)
class RelativeBranchModification(OperationSpec):
    """Re-encode or migrate a PC-relative branch instruction recording targets & encoding."""

    old_target_va: int
    new_target_va: int
    old_hex: str = ""
    new_hex: str = ""
    instruction_kind: str = "b"  # b | bl | b.cond | cbz | cbnz | tbz | tbnz
    source_va: int | None = None
    semantic_note: str = ""
    kind: OperationKind = field(
        default=OperationKind.RELATIVE_BRANCH_MODIFICATION, init=False
    )

    def __post_init__(self) -> None:
        if self.instruction_kind not in _VALID_BRANCH_KINDS:
            raise ValueError(f"unsupported instruction_kind: {self.instruction_kind!r}")
        _check_hex(self.old_hex, "RelativeBranchModification.old_hex")
        _check_hex(self.new_hex, "RelativeBranchModification.new_hex")

    @property
    def branch_mnemonic(self) -> str:
        return self.instruction_kind

    @property
    def old_instruction_hex(self) -> str:
        return self.old_hex

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "old_target_va": hex(self.old_target_va),
            "new_target_va": hex(self.new_target_va),
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
            "instruction_kind": self.instruction_kind,
            "source_va": _opt_hex(self.source_va),
            "semantic_note": self.semantic_note,
        }


# ---------------------------------------------------------------------------
# 15. CodeRelocation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CodeRelocation(OperationSpec):
    """Relocate a compiled code unit from old_base_va to an allocated new_base_va."""

    unit_name: str
    old_base_va: int
    new_base_va: int | None = None
    resource_id: str = ""
    code_hex: str = ""
    relocated_refs_count: int = 0
    alignment: int = 16
    has_embedded_data: bool = False
    kind: OperationKind = field(default=OperationKind.CODE_RELOCATION, init=False)

    def __post_init__(self) -> None:
        if not self.unit_name:
            raise ValueError("CodeRelocation.unit_name must be non-empty")
        _check_hex(self.code_hex, "CodeRelocation.code_hex")

    @property
    def code_bytes(self) -> bytes:
        return bytes.fromhex(self.code_hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "unit_name": self.unit_name,
            "old_base_va": hex(self.old_base_va),
            "new_base_va": _opt_hex(self.new_base_va),
            "resource_id": self.resource_id,
            "code_hex": self.code_hex,
            "relocated_refs_count": self.relocated_refs_count,
            "alignment": self.alignment,
            "has_embedded_data": self.has_embedded_data,
        }


# ---------------------------------------------------------------------------
# 16. CompositeModification (alias: CompositeOperation)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompositeModification(OperationSpec):
    """Atomic grouping of indivisible sub-operations executed in declared order."""

    composite_id: str = ""
    reason_indivisible: str = ""
    operations: tuple[OperationSpec, ...] = ()
    execution_order_notes: str = ""
    sub_validation_checks: tuple[str, ...] = ()
    kind: OperationKind = field(default=OperationKind.COMPOSITE_MODIFICATION, init=False)

    def __post_init__(self) -> None:
        ops = tuple(self.operations)
        if not ops:
            raise ValueError("CompositeModification must contain at least one sub-operation")
        object.__setattr__(self, "operations", ops)
        object.__setattr__(
            self,
            "sub_validation_checks",
            tuple(str(c) for c in self.sub_validation_checks),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "composite_id": self.composite_id,
            "reason_indivisible": self.reason_indivisible,
            "operations": [op.to_dict() for op in self.operations],
            "execution_order_notes": self.execution_order_notes,
            "sub_validation_checks": list(self.sub_validation_checks),
        }


# ---------------------------------------------------------------------------
# 17. ConditionalModification
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConditionalModification(OperationSpec):
    """Guarded operation executed only when a pre-evaluated condition holds."""

    condition_expr: str
    condition_met: bool
    inner_operation: OperationSpec
    kind: OperationKind = field(default=OperationKind.CONDITIONAL_MODIFICATION, init=False)

    def __post_init__(self) -> None:
        if not self.condition_expr:
            raise ValueError("ConditionalModification.condition_expr must be non-empty")
        if not isinstance(self.inner_operation, OperationSpec):
            raise TypeError(
                "ConditionalModification.inner_operation must be an OperationSpec"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "condition_expr": self.condition_expr,
            "condition_met": self.condition_met,
            "inner_operation": self.inner_operation.to_dict(),
        }


# ---------------------------------------------------------------------------
# 18. FirmwareIdentityModification (alias: IdentityUpdate)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class FirmwareIdentityModification(OperationSpec):
    """Terminal firmware identity stamp (runs after all other writes; FKB-governed)."""

    firmware_version: str
    package_module_name: str = ""
    compute_build_id_last: bool = True
    guard_crc16_neighborhood: bool = True
    expected_preimages: dict[str, str] = field(default_factory=dict)
    after_all_writes: bool = True
    stamp_tail_banner: bool = True
    kind: OperationKind = field(
        default=OperationKind.FIRMWARE_IDENTITY_MODIFICATION, init=False
    )

    def __post_init__(self) -> None:
        if not self.firmware_version:
            raise ValueError("FirmwareIdentityModification.firmware_version must be non-empty")
        pre = {str(k): str(v) for k, v in (self.expected_preimages or {}).items()}
        for k, v in pre.items():
            _check_hex(v, f"FirmwareIdentityModification.expected_preimages[{k!r}]")
        object.__setattr__(self, "expected_preimages", pre)

    @property
    def stamp_build_id(self) -> bool:
        return self.compute_build_id_last

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "firmware_version": self.firmware_version,
            "package_module_name": self.package_module_name,
            "compute_build_id_last": self.compute_build_id_last,
            "guard_crc16_neighborhood": self.guard_crc16_neighborhood,
            "expected_preimages": dict(self.expected_preimages),
            "after_all_writes": self.after_all_writes,
            "stamp_tail_banner": self.stamp_tail_banner,
        }


# ---------------------------------------------------------------------------
# 19. TableTransform (retained extension)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TableTransform(OperationSpec):
    """Rebuild or transform an in-firmware table (e.g., menu rows, string class tables)."""

    table_id: str
    action: str  # rebuild | replace_entries | migrate_ids
    entries: tuple[dict[str, Any], ...] = ()
    old_hex: str = ""
    new_hex: str = ""
    kind: OperationKind = field(default=OperationKind.TABLE_TRANSFORM, init=False)

    def __post_init__(self) -> None:
        if not self.table_id:
            raise ValueError("TableTransform.table_id must be non-empty")
        object.__setattr__(self, "entries", tuple(dict(e) for e in self.entries))
        _check_hex(self.old_hex, "TableTransform.old_hex")
        _check_hex(self.new_hex, "TableTransform.new_hex")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "table_id": self.table_id,
            "action": self.action,
            "entries": [dict(e) for e in self.entries],
            "old_hex": self.old_hex,
            "new_hex": self.new_hex,
        }


# ---------------------------------------------------------------------------
# 20. ResourceAppend (retained extension)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResourceAppend(OperationSpec):
    """Append a resource/payload beyond baseline MAIN end with base-length & padding checks."""

    region_name: str = ""
    data_hex: str = ""
    expected_base_length: int | None = None
    pad_alignment: int = 16
    resource_id: str = ""
    target_offset: int | None = None
    kind: OperationKind = field(default=OperationKind.RESOURCE_APPEND, init=False)

    def __post_init__(self) -> None:
        if not self.region_name and self.resource_id:
            object.__setattr__(self, "region_name", self.resource_id)
        elif self.region_name and not self.resource_id:
            object.__setattr__(self, "resource_id", self.region_name)
        if not self.region_name:
            raise ValueError("ResourceAppend requires region_name (or resource_id)")
        _check_hex(self.data_hex, "ResourceAppend.data_hex")

    @property
    def alignment(self) -> int:
        return self.pad_alignment

    @property
    def data_bytes(self) -> bytes:
        return bytes.fromhex(self.data_hex)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "region_name": self.region_name,
            "data_hex": self.data_hex,
            "expected_base_length": self.expected_base_length,
            "pad_alignment": self.pad_alignment,
            "resource_id": self.resource_id,
            "target_offset": _opt_hex(self.target_offset),
        }


# ---------------------------------------------------------------------------
# Backwards-compatible class aliases
# ---------------------------------------------------------------------------

ByteReplace = ByteWrite
HookInstall = Hook
DataReplace = DataReplacement
StructureTransform = StructureFieldModification
BranchRelocation = RelativeBranchModification
IdentityUpdate = FirmwareIdentityModification
CompositeOperation = CompositeModification


# ---------------------------------------------------------------------------
# Deserializer supporting all 20 canonical kinds + all legacy alias names
# ---------------------------------------------------------------------------


def operation_from_dict(data: dict[str, Any]) -> OperationSpec:
    """Deserialize any standardized OperationSpec (canonical or alias kind) from a dict."""
    kind = resolve_operation_kind(str(data["kind"]))

    if kind == OperationKind.BYTE_WRITE:
        return ByteWrite(old_hex=str(data["old_hex"]), new_hex=str(data["new_hex"]))

    if kind == OperationKind.INSTRUCTION_PATCH:
        return InstructionPatch(
            old_hex=str(data["old_hex"]),
            new_hex=str(data["new_hex"]),
            architecture=str(data.get("architecture", "aarch64")),
            old_asm=str(data.get("old_asm", "")),
            new_asm=str(data.get("new_asm", "")),
        )

    if kind == OperationKind.HOOK:
        return Hook(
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
            calling_convention=str(data.get("calling_convention", "aapcs64")),
            preserve_original=bool(data.get("preserve_original", True)),
            preserve_registers=bool(data.get("preserve_registers", True)),
            preserve_stack=bool(data.get("preserve_stack", True)),
            restore_control_flow=bool(data.get("restore_control_flow", True)),
        )

    if kind == OperationKind.HOOK_CHAIN:
        return HookChain(
            hook_id=str(data["hook_id"]),
            chain_order=tuple(str(x) for x in data["chain_order"]),
            entry_va=_opt_int(data.get("entry_va")),
            dispatcher_va=_opt_int(data.get("dispatcher_va")),
            old_instruction_hex=str(data.get("old_instruction_hex", "")),
            new_instruction_hex=str(data.get("new_instruction_hex", "")),
            shim_code_hex=str(data.get("shim_code_hex", "")),
            shim_va=_opt_int(data.get("shim_va")),
            shim_resource_id=data.get("shim_resource_id"),
        )

    if kind == OperationKind.HOOK_DISPATCHER:
        raw_targets = data.get("dispatch_targets") or ()
        return HookDispatcher(
            hook_id=str(data["hook_id"]),
            dispatcher_va=_opt_int(data.get("dispatcher_va")),
            dispatcher_code_hex=str(data.get("dispatcher_code_hex", "")),
            dispatch_targets=tuple(
                int(v, 0) if isinstance(v, str) else int(v) for v in raw_targets
            ),
            old_instruction_hex=str(data.get("old_instruction_hex", "")),
            new_instruction_hex=str(data.get("new_instruction_hex", "")),
        )

    if kind == OperationKind.TRAMPOLINE:
        return Trampoline(
            resource_id=str(data["resource_id"]),
            code_hex=str(data["code_hex"]),
            target_va=_opt_int(data.get("target_va")),
            return_va=_opt_int(data.get("return_va")),
            alignment=int(data.get("alignment", 16)),
            allocated_va=_opt_int(data.get("allocated_va")),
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

    if kind == OperationKind.FUNCTION_REPLACEMENT:
        return FunctionReplacement(
            symbol_id=str(data["symbol_id"]),
            old_hex=str(data["old_hex"]),
            new_hex=str(data["new_hex"]),
            architecture=str(data.get("architecture", "aarch64")),
        )

    if kind == OperationKind.FUNCTION_WRAPPER:
        return FunctionWrapper(
            symbol_id=str(data["symbol_id"]),
            wrapper_va=_opt_int(data.get("wrapper_va")),
            wrapper_code_hex=str(data.get("wrapper_code_hex", "")),
            old_instruction_hex=str(data.get("old_instruction_hex", "")),
            new_instruction_hex=str(data.get("new_instruction_hex", "")),
            resource_id=data.get("resource_id"),
        )

    if kind == OperationKind.STRUCTURE_FIELD_MODIFICATION:
        return StructureFieldModification(
            structure_id=str(data["structure_id"]),
            field_name=str(data["field_name"]),
            entry_index=int(data.get("entry_index", 0)),
            transform_action=str(data.get("transform_action", "replace")),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
            delta=int(data.get("delta", 0)),
            expected_old_int=_opt_int(data.get("expected_old_int")),
        )

    if kind == OperationKind.DATA_REPLACEMENT:
        raw_offset = data.get("payload_offset", data.get("header_offset", 0))
        raw_length = data.get("payload_length", data.get("size", 0))
        return DataReplacement(
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
            old_sha256=str(data.get("old_sha256", "")),
            new_sha256=str(data.get("new_sha256", "")),
            payload_path=data.get("payload_path"),
            payload_offset=int(raw_offset),
            payload_length=int(raw_length),
            payload_id=str(data.get("payload_id", "")),
        )

    if kind == OperationKind.RESOURCE_REPLACEMENT:
        return ResourceReplacement(
            resource_id=str(data["resource_id"]),
            old_sha256=str(data.get("old_sha256", "")),
            new_sha256=str(data.get("new_sha256", "")),
            payload_path=data.get("payload_path"),
            payload_offset=int(data.get("payload_offset", 0)),
            payload_length=int(data.get("payload_length", 0)),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
        )

    if kind == OperationKind.RESOURCE_REFERENCE_MODIFICATION:
        return ResourceReferenceModification(
            resource_id=str(data["resource_id"]),
            old_id=int(data["old_id"], 0) if isinstance(data["old_id"], str) else int(data["old_id"]),
            new_id=int(data["new_id"], 0) if isinstance(data["new_id"], str) else int(data["new_id"]),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
            encoding_kind=str(data.get("encoding_kind", "word32")),
        )

    if kind == OperationKind.RELATIVE_BRANCH_MODIFICATION:
        old_target = _opt_int(data["old_target_va"])
        new_target = _opt_int(data["new_target_va"])
        if old_target is None or new_target is None:
            raise ValueError("RelativeBranchModification requires old_target_va and new_target_va")
        return RelativeBranchModification(
            old_target_va=old_target,
            new_target_va=new_target,
            old_hex=str(data.get("old_hex", data.get("old_instruction_hex", ""))),
            new_hex=str(data.get("new_hex", "")),
            instruction_kind=str(
                data.get("instruction_kind", data.get("branch_mnemonic", "b"))
            ),
            source_va=_opt_int(data.get("source_va")),
            semantic_note=str(data.get("semantic_note", "")),
        )

    if kind == OperationKind.CODE_RELOCATION:
        old_base = _opt_int(data["old_base_va"])
        if old_base is None:
            raise ValueError("CodeRelocation requires old_base_va")
        return CodeRelocation(
            unit_name=str(data["unit_name"]),
            old_base_va=old_base,
            new_base_va=_opt_int(data.get("new_base_va")),
            resource_id=str(data.get("resource_id", "")),
            code_hex=str(data.get("code_hex", "")),
            relocated_refs_count=int(data.get("relocated_refs_count", 0)),
            alignment=int(data.get("alignment", 16)),
        )

    if kind == OperationKind.COMPOSITE_MODIFICATION:
        sub_ops = tuple(operation_from_dict(x) for x in data["operations"])
        return CompositeModification(
            composite_id=str(data.get("composite_id", "")),
            reason_indivisible=str(
                data.get("reason_indivisible", data.get("description", ""))
            ),
            operations=sub_ops,
            execution_order_notes=str(data.get("execution_order_notes", "")),
            sub_validation_checks=tuple(
                str(c) for c in (data.get("sub_validation_checks") or ())
            ),
        )

    if kind == OperationKind.CONDITIONAL_MODIFICATION:
        return ConditionalModification(
            condition_expr=str(data["condition_expr"]),
            condition_met=bool(data["condition_met"]),
            inner_operation=operation_from_dict(data["inner_operation"]),
        )

    if kind == OperationKind.FIRMWARE_IDENTITY_MODIFICATION:
        compute_last = bool(
            data.get("compute_build_id_last", data.get("stamp_build_id", True))
        )
        return FirmwareIdentityModification(
            firmware_version=str(data["firmware_version"]),
            package_module_name=str(data.get("package_module_name", "")),
            compute_build_id_last=compute_last,
            guard_crc16_neighborhood=bool(data.get("guard_crc16_neighborhood", True)),
            expected_preimages=dict(data.get("expected_preimages") or {}),
            after_all_writes=bool(data.get("after_all_writes", True)),
            stamp_tail_banner=bool(data.get("stamp_tail_banner", True)),
        )

    if kind == OperationKind.TABLE_TRANSFORM:
        return TableTransform(
            table_id=str(data["table_id"]),
            action=str(data["action"]),
            entries=tuple(dict(e) for e in (data.get("entries") or ())),
            old_hex=str(data.get("old_hex", "")),
            new_hex=str(data.get("new_hex", "")),
        )

    if kind == OperationKind.RESOURCE_APPEND:
        region = str(data.get("region_name") or data.get("resource_id") or "")
        rid = str(data.get("resource_id") or region)
        pad_align = int(data.get("pad_alignment", data.get("alignment", 16)))
        return ResourceAppend(
            region_name=region,
            data_hex=str(data["data_hex"]),
            expected_base_length=_opt_int(data.get("expected_base_length")),
            pad_alignment=pad_align,
            resource_id=rid,
            target_offset=_opt_int(data.get("target_offset")),
        )

    raise ValueError(f"unsupported OperationKind: {kind!r}")
