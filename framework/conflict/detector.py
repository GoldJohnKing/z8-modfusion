"""16-check ConflictDetector (Master Prompt §3.14 C1..C16) with zero silent skips."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..core.artifacts import (
    AddressSpace,
    ConflictClassification,
    ModificationSourceType,
)
from ..core.ids import deterministic_id
from ..modification.models import Modification
from ..modification.operations import (
    ByteWrite,
    CodeInjection,
    CodeRelocation,
    CompositeModification,
    ConditionalModification,
    DataReplacement,
    FunctionReplacement,
    FunctionWrapper,
    Hook,
    HookChain,
    HookDispatcher,
    InstructionPatch,
    OperationKind,
    OperationSpec,
    RelativeBranchModification,
    ResourceAppend,
    ResourceReferenceModification,
    ResourceReplacement,
    StructureFieldModification,
    TableTransform,
    Trampoline,
)
from .models import BaseWriteInterval, ConflictCheckKind, ConflictRecord

ARM64_BRANCH_RANGE = 1 << 27  # +/- 128 MiB

_HOOK_KINDS = frozenset(
    {
        OperationKind.HOOK,
        OperationKind.HOOK_CHAIN,
        OperationKind.HOOK_DISPATCHER,
        OperationKind.FUNCTION_WRAPPER,
        OperationKind.FUNCTION_REPLACEMENT,
    }
)

_INSN_KINDS = _HOOK_KINDS | frozenset(
    {
        OperationKind.INSTRUCTION_PATCH,
        OperationKind.RELATIVE_BRANCH_MODIFICATION,
    }
)


def _unwrap_conditional(op: OperationSpec) -> tuple[bool, OperationSpec]:
    """Return (is_active, effective_op) unwrapping nested ConditionalModifications."""
    cur = op
    while isinstance(cur, ConditionalModification):
        if not cur.condition_met:
            return False, cur.inner_operation
        cur = cur.inner_operation
    return True, cur


def _is_after_all_writes(mod: Modification) -> bool:
    if mod.after_all_writes:
        return True
    active, op = _unwrap_conditional(mod.operation)
    if not active:
        return False
    return bool(getattr(op, "after_all_writes", False))


def _flatten_ops(op: OperationSpec) -> list[OperationSpec]:
    active, eff = _unwrap_conditional(op)
    if not active:
        return []
    if isinstance(eff, CompositeModification):
        out: list[OperationSpec] = []
        for sub in eff.operations:
            out.extend(_flatten_ops(sub))
        return out
    return [eff]


def extract_old_bytes(mod: Modification) -> bytes | None:
    """Extract declared preimage bytes from a Modification's operation or target."""
    active, op = _unwrap_conditional(mod.operation)
    if not active:
        return None
    if isinstance(op, (ByteWrite, InstructionPatch, FunctionReplacement)):
        return op.old_bytes
    if isinstance(op, (Hook, HookChain, HookDispatcher, FunctionWrapper)) and op.old_instruction_hex:
        return bytes.fromhex(op.old_instruction_hex)
    if (
        isinstance(
            op,
            (
                StructureFieldModification,
                DataReplacement,
                ResourceReplacement,
                ResourceReferenceModification,
                RelativeBranchModification,
                TableTransform,
            ),
        )
        and op.old_hex
    ):
        return bytes.fromhex(op.old_hex)
    if mod.target.expected_preimage_hex:
        return bytes.fromhex(mod.target.expected_preimage_hex)
    return None


def extract_new_bytes(mod: Modification) -> bytes | None:
    """Extract declared postimage bytes from a Modification's operation."""
    active, op = _unwrap_conditional(mod.operation)
    if not active:
        return None
    if isinstance(op, (ByteWrite, InstructionPatch, FunctionReplacement)):
        return op.new_bytes
    if isinstance(op, (Hook, HookChain, HookDispatcher, FunctionWrapper)) and op.new_instruction_hex:
        return bytes.fromhex(op.new_instruction_hex)
    if (
        isinstance(
            op,
            (
                StructureFieldModification,
                DataReplacement,
                ResourceReplacement,
                ResourceReferenceModification,
                RelativeBranchModification,
                TableTransform,
            ),
        )
        and op.new_hex
    ):
        return bytes.fromhex(op.new_hex)
    if isinstance(op, (CodeInjection, Trampoline, CodeRelocation)) and op.code_hex:
        return op.code_bytes
    if isinstance(op, ResourceAppend) and op.data_hex:
        return op.data_bytes
    return None


def has_semantic_contradiction(a: Modification, b: Modification) -> bool:
    """Return True if a and b contradict each other's invariants or persistence effects."""
    for violator, guardian in ((a, b), (b, a)):
        guarded = set(guardian.invariants.preserves) | set(guardian.invariants.requires)
        if set(violator.invariants.violates) & guarded:
            return True
        mutated = set(violator.effects.writes) | set(violator.effects.mutates_structures)
        if mutated & set(guardian.effects.requires_persistence_of):
            return True
    return False


def is_strict_identical(a: Modification, b: Modification) -> bool:
    """Strict IDENTICAL predicate: offset, length, kind, old_bytes, and new_bytes ALL match,
    with no dependency or semantic contradiction."""
    if a.resolved_target is None or b.resolved_target is None:
        return False
    ra, rb = a.resolved_target, b.resolved_target
    if (
        ra.address_space != rb.address_space
        or ra.offset != rb.offset
        or ra.end != rb.end
        or ra.size <= 0
    ):
        return False
    active_a, op_a = _unwrap_conditional(a.operation)
    active_b, op_b = _unwrap_conditional(b.operation)
    if not active_a or not active_b or op_a.kind != op_b.kind:
        return False
    old_a = extract_old_bytes(a)
    old_b = extract_old_bytes(b)
    if old_a is None or old_b is None or old_a != old_b or len(old_a) != ra.size:
        return False
    new_a = extract_new_bytes(a)
    new_b = extract_new_bytes(b)
    if new_a is None or new_b is None or new_a != new_b or len(new_a) != ra.size:
        return False
    if a.modification_id in b.dependencies or b.modification_id in a.dependencies:
        return False
    return not has_semantic_contradiction(a, b)


def _active_superseded_by_integration(modifications: Sequence[Modification]) -> set[str]:
    """Return IDs superseded by an active INTEGRATION_DERIVED modification (transitively)."""
    by_id = {m.modification_id: m for m in modifications}
    superseded: set[str] = set()
    changed = True
    while changed:
        changed = False
        for m in modifications:
            if (
                m.source_type == ModificationSourceType.INTEGRATION_DERIVED
                and m.modification_id not in superseded
            ):
                for target_id in m.supersedes:
                    if target_id not in superseded:
                        superseded.add(target_id)
                        changed = True
    # Transitive closure
    stack = list(superseded)
    while stack:
        cur = stack.pop()
        mod = by_id.get(cur)
        if mod is not None:
            for target_id in mod.supersedes:
                if target_id not in superseded:
                    superseded.add(target_id)
                    stack.append(target_id)
    return superseded


def _to_file_interval(
    address_space: str, start: int, end: int, va_base: int | None
) -> tuple[int, int] | None:
    space = AddressSpace.normalize(address_space)
    if space == AddressSpace.FILE_OFFSET.value:
        return (start, end)
    if space == AddressSpace.MAIN_VA.value and va_base is not None:
        return (start - va_base, end - va_base)
    return None


def _mod_file_interval(mod: Modification, va_base: int | None) -> tuple[int, int] | None:
    if mod.resolved_target is not None and mod.resolved_target.size > 0:
        return _to_file_interval(
            mod.resolved_target.address_space,
            mod.resolved_target.offset,
            mod.resolved_target.end,
            va_base,
        )
    active, op = _unwrap_conditional(mod.operation)
    if not active:
        return None
    if isinstance(op, CodeInjection) and op.preferred_va is not None and op.code_hex:
        return _to_file_interval(
            AddressSpace.MAIN_VA.value,
            op.preferred_va,
            op.preferred_va + len(op.code_bytes),
            va_base,
        )
    if isinstance(op, CodeRelocation) and op.new_base_va is not None and op.code_hex:
        return _to_file_interval(
            AddressSpace.MAIN_VA.value,
            op.new_base_va,
            op.new_base_va + len(op.code_bytes),
            va_base,
        )
    if isinstance(op, Trampoline) and op.allocated_va is not None and op.code_hex:
        return _to_file_interval(
            AddressSpace.MAIN_VA.value,
            op.allocated_va,
            op.allocated_va + len(op.code_bytes),
            va_base,
        )
    if (
        mod.target.address is not None
        and mod.target.size > 0
        and mod.target.address.space in (AddressSpace.FILE_OFFSET.value, AddressSpace.MAIN_VA.value)
    ):
        return _to_file_interval(
            mod.target.address.space,
            mod.target.address.value,
            mod.target.address.value + mod.target.size,
            va_base,
        )
    return None


def _mod_va(mod: Modification, va_base: int | None) -> int | None:
    if mod.resolved_target is not None:
        space = AddressSpace.normalize(mod.resolved_target.address_space)
        if space == AddressSpace.MAIN_VA.value:
            return mod.resolved_target.offset
        if space == AddressSpace.FILE_OFFSET.value and va_base is not None:
            return va_base + mod.resolved_target.offset
    if mod.target.address is not None:
        space = AddressSpace.normalize(mod.target.address.space)
        if space == AddressSpace.MAIN_VA.value:
            return mod.target.address.value
        if space == AddressSpace.FILE_OFFSET.value and va_base is not None:
            return va_base + mod.target.address.value
    return None


@dataclass(frozen=True)
class _Placement:
    mod: Modification
    resource_id: str
    va_start: int | None
    va_end: int | None
    size: int


def _collect_trampolines(mod: Modification, va_base: int | None) -> list[_Placement]:
    out: list[_Placement] = []
    for op in _flatten_ops(mod.operation):
        if isinstance(op, Trampoline):
            sz = len(op.code_bytes)
            va = op.allocated_va if op.allocated_va is not None else _mod_va(mod, va_base)
            out.append(_Placement(mod, op.resource_id, va, va + sz if va is not None and sz else None, sz))
        elif isinstance(op, Hook) and (
            op.trampoline_code_hex or op.trampoline_va is not None or op.trampoline_resource_id
        ):
            sz = len(bytes.fromhex(op.trampoline_code_hex)) if op.trampoline_code_hex else 4
            va = op.trampoline_va
            rid = op.trampoline_resource_id or ""
            out.append(_Placement(mod, rid, va, va + sz if va is not None else None, sz))
        elif isinstance(op, HookChain) and (
            op.shim_code_hex or op.shim_va is not None or op.shim_resource_id
        ):
            sz = len(bytes.fromhex(op.shim_code_hex)) if op.shim_code_hex else 4
            va = op.shim_va
            rid = op.shim_resource_id or ""
            out.append(_Placement(mod, rid, va, va + sz if va is not None else None, sz))
        elif isinstance(op, HookDispatcher) and (
            op.dispatcher_code_hex or op.dispatcher_va is not None
        ):
            sz = len(bytes.fromhex(op.dispatcher_code_hex)) if op.dispatcher_code_hex else 4
            va = op.dispatcher_va
            out.append(_Placement(mod, f"dispatcher:{op.hook_id}", va, va + sz if va is not None else None, sz))
        elif isinstance(op, FunctionWrapper) and (
            op.wrapper_code_hex or op.wrapper_va is not None or op.resource_id
        ):
            sz = len(bytes.fromhex(op.wrapper_code_hex)) if op.wrapper_code_hex else 4
            va = op.wrapper_va
            out.append(_Placement(mod, op.resource_id or "", va, va + sz if va is not None else None, sz))
    return out


def _collect_code_caves(mod: Modification, va_base: int | None) -> list[_Placement]:
    out: list[_Placement] = []
    for op in _flatten_ops(mod.operation):
        if isinstance(op, CodeInjection):
            sz = len(op.code_bytes)
            va = op.preferred_va if op.preferred_va is not None else _mod_va(mod, va_base)
            out.append(_Placement(mod, op.resource_id, va, va + sz if va is not None and sz else None, sz))
        elif isinstance(op, CodeRelocation):
            sz = len(op.code_bytes)
            va = op.new_base_va if op.new_base_va is not None else _mod_va(mod, va_base)
            rid = op.resource_id or op.unit_name
            out.append(_Placement(mod, rid, va, va + sz if va is not None and sz else None, sz))
    return out


def _parse_assumptions(mod: Modification) -> tuple[set[str], dict[str, set[str]], set[str], set[str]]:
    profiles: set[str] = set()
    assumptions: dict[str, set[str]] = {}
    required_caps: set[str] = set()
    forbidden_caps: set[str] = set()
    if mod.target.expected_profile:
        profiles.add(mod.target.expected_profile)
    for token in (*mod.constraints, *mod.compatibility_requirements, *mod.preconditions):
        if token.startswith("profile:"):
            profiles.add(token.split(":", 1)[1])
        elif token.startswith("stock_assumption:"):
            body = token.split(":", 1)[1]
            if "=" in body:
                k, v = body.split("=", 1)
                assumptions.setdefault(k.strip(), set()).add(v.strip())
        elif token.startswith("capability:"):
            required_caps.add(token.split(":", 1)[1])
        elif token.startswith("forbids_capability:"):
            forbidden_caps.add(token.split(":", 1)[1])
    return profiles, assumptions, required_caps, forbidden_caps


class ConflictDetector:
    """Detects ALL 16 Master Prompt §3.14 conflict checks (C1..C16).

    Invariants:
    - Ignores modifications already superseded by an active INTEGRATION_DERIVED modification.
    - NEVER skips same-feature byte overlaps unless one explicitly supersedes the other.
    - Detects intra-feature semantic contradictions (C9).
    - Checks base artifact write intervals against overlays (C13).
    """

    def detect(
        self,
        modifications: Sequence[Modification],
        *,
        base_intervals: Sequence[BaseWriteInterval] = (),
        base_capabilities: frozenset[str] = frozenset(),
        va_base: int | None = None,
        code_regions: Sequence[tuple[int, int]] = (),
        available_code_bytes: int | None = None,
    ) -> list[ConflictRecord]:
        superseded = _active_superseded_by_integration(modifications)

        # Keep execution-order list of active modifications (skipping superseded & unmet conditionals)
        active_mods: list[Modification] = []
        for m in modifications:
            if m.modification_id in superseded:
                continue
            is_active, _ = _unwrap_conditional(m.operation)
            if not is_active:
                continue
            active_mods.append(m)

        records_by_id: dict[str, ConflictRecord] = {}

        def _emit(rec: ConflictRecord) -> None:
            if rec.conflict_id not in records_by_id:
                records_by_id[rec.conflict_id] = rec

        # Order index preserves proposed execution order for C12
        order_idx = {m.modification_id: i for i, m in enumerate(active_mods)}

        # Precompute placements for C6, C7, C15
        all_trampolines: list[_Placement] = []
        all_code_caves: list[_Placement] = []
        for m in active_mods:
            all_trampolines.extend(_collect_trampolines(m, va_base))
            all_code_caves.extend(_collect_code_caves(m, va_base))

        # --- Single-mod checks: C12, C13, C14 (self), C15 (branch reach), C11 (base cap) ---
        for m in active_mods:
            self._check_c12_ordering(m, active_mods, order_idx, _emit)
            self._check_c13_base_overlay(m, base_intervals, va_base, _emit)
            self._check_c14_single(m, _emit)
            self._check_c15_branch_reach(m, va_base, _emit)
            if base_capabilities and m.source_type == ModificationSourceType.UPSTREAM_DERIVED:
                for cap in sorted(set(m.capability_ids) & base_capabilities):
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION.value,
                            "mod": m.modification_id,
                            "base_cap": cap,
                        },
                    )
                    _emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION,
                            classification=ConflictClassification.UNRESOLVED,
                            modification_ids=(m.modification_id, f"base:capability:{cap}"),
                            features=(m.feature_id,),
                            symbol_id=cap,
                            reason=(
                                f"modification {m.modification_id!r} implements capability {cap!r} "
                                "which is already embedded in the base artifact"
                            ),
                            details={"capability_id": cap, "embedded_in_base": True},
                        )
                    )

        # --- C15 global code space capacity check ---
        self._check_c15_code_space(
            active_mods, all_trampolines, all_code_caves, code_regions, available_code_bytes, _emit
        )

        # --- Pairwise checks (C1..C5, C8..C11, C14, C16) ---
        sorted_mods = sorted(active_mods, key=lambda m: m.modification_id)
        n = len(sorted_mods)
        for i in range(n):
            a = sorted_mods[i]
            for j in range(i + 1, n):
                b = sorted_mods[j]
                if a.modification_id in b.supersedes or b.modification_id in a.supersedes:
                    continue
                self._check_pair_c1_to_c4(a, b, _emit)
                self._check_pair_c5_hook_chain(a, b, va_base, _emit)
                self._check_pair_c8_resources(a, b, _emit)
                self._check_pair_c9_semantic(a, b, _emit)
                self._check_pair_c10_structure(a, b, _emit)
                self._check_pair_c11_duplicate_capability(a, b, _emit)
                self._check_pair_c14_semantic_target(a, b, _emit)
                self._check_pair_c16_stock_assumptions(a, b, _emit)

        # --- C6: Trampoline overlaps ---
        self._check_c6_trampoline_overlaps(all_trampolines, va_base, _emit)

        # --- C7: Code cave overlaps (cave-vs-cave and cave-vs-trampoline) ---
        self._check_c7_code_cave_overlaps(all_code_caves, all_trampolines, va_base, _emit)

        return sorted(
            records_by_id.values(),
            key=lambda c: (
                c.check_kind.value,
                c.modification_ids,
                c.offset_start if c.offset_start is not None else -1,
                c.symbol_id or "",
                c.conflict_id,
            ),
        )

    # ------------------------------------------------------------------
    # C1..C4: Address duplicate, partial overlap, instruction, hook site
    # ------------------------------------------------------------------

    def _check_pair_c1_to_c4(
        self,
        a: Modification,
        b: Modification,
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        _, op_a = _unwrap_conditional(a.operation)
        _, op_b = _unwrap_conditional(b.operation)
        emitted_hook_pair = False

        if (
            a.resolved_target is not None
            and b.resolved_target is not None
            and a.resolved_target.address_space == b.resolved_target.address_space
        ):
            ra, rb = a.resolved_target, b.resolved_target
            lo = max(ra.offset, rb.offset)
            hi = min(ra.end, rb.end)
            if lo < hi:
                exact = ra.offset == rb.offset and ra.end == rb.end
                strict_ident = is_strict_identical(a, b)
                old_a = extract_old_bytes(a)
                old_b = extract_old_bytes(b)
                new_a = extract_new_bytes(a)
                new_b = extract_new_bytes(b)

                if op_a.kind in _HOOK_KINDS and op_b.kind in _HOOK_KINDS:
                    check_kind = ConflictCheckKind.HOOK_SITE_CONFLICT
                    emitted_hook_pair = True
                    # Hooks are only IDENTICAL when exact same hook metadata + strict bytes match
                    same_hook_meta = (
                        isinstance(op_a, Hook)
                        and isinstance(op_b, Hook)
                        and op_a.hook_id == op_b.hook_id
                        and op_a.handler_name == op_b.handler_name
                        and op_a.mode == op_b.mode
                        and op_a.calling_convention == op_b.calling_convention
                    )
                    classification = (
                        ConflictClassification.IDENTICAL
                        if (strict_ident and same_hook_meta)
                        else ConflictClassification.UNRESOLVED
                    )
                elif op_a.kind in _INSN_KINDS or op_b.kind in _INSN_KINDS:
                    if exact or (op_a.kind in _INSN_KINDS and op_b.kind in _INSN_KINDS):
                        check_kind = ConflictCheckKind.INSTRUCTION_CONFLICT
                        classification = (
                            ConflictClassification.IDENTICAL
                            if (exact and strict_ident)
                            else ConflictClassification.UNRESOLVED
                        )
                    else:
                        check_kind = ConflictCheckKind.PARTIAL_RANGE_OVERLAP
                        classification = ConflictClassification.UNRESOLVED
                elif exact:
                    check_kind = ConflictCheckKind.EXACT_ADDRESS_DUPLICATE
                    classification = (
                        ConflictClassification.IDENTICAL
                        if strict_ident
                        else ConflictClassification.UNRESOLVED
                    )
                else:
                    check_kind = ConflictCheckKind.PARTIAL_RANGE_OVERLAP
                    classification = ConflictClassification.UNRESOLVED

                mids = (a.modification_id, b.modification_id)
                cid = deterministic_id(
                    "conflict",
                    {"check": check_kind.value, "mods": list(mids), "lo": lo, "hi": hi},
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=check_kind,
                        classification=classification,
                        modification_ids=mids,
                        features=tuple(sorted({a.feature_id, b.feature_id})),
                        symbol_id=ra.symbol_id or rb.symbol_id or a.target.symbol_id or b.target.symbol_id,
                        address_space=ra.address_space,
                        offset_start=lo,
                        offset_end=hi,
                        reason=(
                            f"{check_kind.value} on [{lo:#x}, {hi:#x}) between "
                            f"{a.feature_id} ({a.modification_id}) and "
                            f"{b.feature_id} ({b.modification_id})"
                        ),
                        details={
                            "exact_range": exact,
                            "strict_identical": strict_ident,
                            "same_kind": op_a.kind == op_b.kind,
                            "same_old_bytes": old_a is not None and old_b is not None and old_a == old_b,
                            "same_new_bytes": new_a is not None and new_b is not None and new_a == new_b,
                            "same_feature": a.feature_id == b.feature_id,
                        },
                    )
                )

        # Unresolved hook_id / symbol_id hook-site conflict fallback for C4
        if not emitted_hook_pair and op_a.kind in _HOOK_KINDS and op_b.kind in _HOOK_KINDS:
            hook_id_a = getattr(op_a, "hook_id", None)
            hook_id_b = getattr(op_b, "hook_id", None)
            sym_a = getattr(op_a, "target_symbol", None) or getattr(op_a, "symbol_id", None) or a.target.symbol_id
            sym_b = getattr(op_b, "target_symbol", None) or getattr(op_b, "symbol_id", None) or b.target.symbol_id
            if (hook_id_a and hook_id_a == hook_id_b) or (sym_a and sym_a == sym_b):
                mids = (a.modification_id, b.modification_id)
                key = hook_id_a or sym_a
                cid = deterministic_id(
                    "conflict",
                    {"check": ConflictCheckKind.HOOK_SITE_CONFLICT.value, "mods": list(mids), "key": key},
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.HOOK_SITE_CONFLICT,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({a.feature_id, b.feature_id})),
                        symbol_id=sym_a or hook_id_a,
                        reason=(
                            f"multiple hooks targeting {key!r}: "
                            f"{a.modification_id} and {b.modification_id}"
                        ),
                        details={"hook_id": hook_id_a, "target_symbol": sym_a},
                    )
                )

    # ------------------------------------------------------------------
    # C5: Hook chain & control flow conflict
    # ------------------------------------------------------------------

    def _check_pair_c5_hook_chain(
        self,
        a: Modification,
        b: Modification,
        va_base: int | None,
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        _, op_a = _unwrap_conditional(a.operation)
        _, op_b = _unwrap_conditional(b.operation)
        mids = (a.modification_id, b.modification_id)

        # Two Hooks on same hook_id / site with incompatible chain/control-flow contract
        if isinstance(op_a, Hook) and isinstance(op_b, Hook):
            same_site = op_a.hook_id == op_b.hook_id or (
                a.resolved_target is not None
                and b.resolved_target is not None
                and a.resolved_target.address_space == b.resolved_target.address_space
                and max(a.resolved_target.offset, b.resolved_target.offset)
                < min(a.resolved_target.end, b.resolved_target.end)
            )
            if same_site:
                issues: list[str] = []
                if op_a.mode == "REPLACE" or op_b.mode == "REPLACE":
                    issues.append(f"exclusive REPLACE mode ({op_a.mode} vs {op_b.mode})")
                if op_a.calling_convention != op_b.calling_convention:
                    issues.append(
                        f"calling convention mismatch ({op_a.calling_convention} vs {op_b.calling_convention})"
                    )
                if op_a.preserve_stack != op_b.preserve_stack:
                    issues.append("preserve_stack contract mismatch")
                if not op_a.restore_control_flow or not op_b.restore_control_flow:
                    issues.append("control flow not restored for chaining")
                if issues:
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT.value,
                            "mods": list(mids),
                            "hook_id": op_a.hook_id,
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT,
                            classification=ConflictClassification.INCOMPATIBLE,
                            modification_ids=mids,
                            features=tuple(sorted({a.feature_id, b.feature_id})),
                            symbol_id=op_a.target_symbol or op_a.hook_id,
                            reason=f"hook chain/control flow conflict on {op_a.hook_id!r}: {'; '.join(issues)}",
                            details={"issues": issues, "hook_id": op_a.hook_id},
                        )
                    )

        # Two HookChains on same hook_id with conflicting order or entry/dispatcher VAs
        if (
            isinstance(op_a, HookChain)
            and isinstance(op_b, HookChain)
            and op_a.hook_id == op_b.hook_id
            and (
                op_a.chain_order != op_b.chain_order
                or op_a.entry_va != op_b.entry_va
                or op_a.dispatcher_va != op_b.dispatcher_va
            )
        ):
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT.value,
                        "mods": list(mids),
                        "chain": op_a.hook_id,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({a.feature_id, b.feature_id})),
                        symbol_id=op_a.hook_id,
                        reason=(
                            f"conflicting HookChain definitions on {op_a.hook_id!r}: "
                            f"{op_a.chain_order} vs {op_b.chain_order}"
                        ),
                        details={
                            "chain_order_a": list(op_a.chain_order),
                            "chain_order_b": list(op_b.chain_order),
                        },
                    )
                )

        # Two HookDispatchers on same hook_id with conflicting targets
        if (
            isinstance(op_a, HookDispatcher)
            and isinstance(op_b, HookDispatcher)
            and op_a.hook_id == op_b.hook_id
            and (op_a.dispatch_targets != op_b.dispatch_targets or op_a.dispatcher_va != op_b.dispatcher_va)
        ):
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT.value,
                    "mods": list(mids),
                    "dispatcher": op_a.hook_id,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT,
                    classification=ConflictClassification.UNRESOLVED,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    symbol_id=op_a.hook_id,
                    reason=f"conflicting HookDispatcher definitions on {op_a.hook_id!r}",
                )
            )

        # Two RelativeBranchModifications from the same source targeting different destinations
        if isinstance(op_a, RelativeBranchModification) and isinstance(
            op_b, RelativeBranchModification
        ):
            src_a = op_a.source_va if op_a.source_va is not None else _mod_va(a, va_base)
            src_b = op_b.source_va if op_b.source_va is not None else _mod_va(b, va_base)
            if src_a is not None and src_a == src_b and op_a.new_target_va != op_b.new_target_va:
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT.value,
                        "mods": list(mids),
                        "branch_src": src_a,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({a.feature_id, b.feature_id})),
                        symbol_id=a.target.symbol_id or b.target.symbol_id,
                        reason=(
                            f"conflicting branch targets from {src_a:#x}: "
                            f"{op_a.new_target_va:#x} vs {op_b.new_target_va:#x}"
                        ),
                        details={
                            "source_va": hex(src_a),
                            "target_a": hex(op_a.new_target_va),
                            "target_b": hex(op_b.new_target_va),
                        },
                    )
                )

    # ------------------------------------------------------------------
    # C6: Trampoline overlap
    # ------------------------------------------------------------------

    def _check_c6_trampoline_overlaps(
        self,
        trampolines: list[_Placement],
        va_base: int | None,
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        m = len(trampolines)
        for i in range(m):
            ta = trampolines[i]
            for j in range(i + 1, m):
                tb = trampolines[j]
                if ta.mod.modification_id == tb.mod.modification_id:
                    continue
                if (
                    ta.mod.modification_id in tb.mod.supersedes
                    or tb.mod.modification_id in ta.mod.supersedes
                ):
                    continue
                same_rid = bool(ta.resource_id and ta.resource_id == tb.resource_id)
                va_overlap = (
                    ta.va_start is not None
                    and ta.va_end is not None
                    and tb.va_start is not None
                    and tb.va_end is not None
                    and max(ta.va_start, tb.va_start) < min(ta.va_end, tb.va_end)
                )
                if not same_rid and not va_overlap:
                    continue
                mids = tuple(sorted([ta.mod.modification_id, tb.mod.modification_id]))
                lo_va = max(ta.va_start, tb.va_start) if va_overlap and ta.va_start is not None and tb.va_start is not None else None
                hi_va = min(ta.va_end, tb.va_end) if va_overlap and ta.va_end is not None and tb.va_end is not None else None
                off_s = (lo_va - va_base) if (lo_va is not None and va_base is not None) else lo_va
                off_e = (hi_va - va_base) if (hi_va is not None and va_base is not None) else hi_va
                space = (
                    AddressSpace.FILE_OFFSET.value
                    if (lo_va is not None and va_base is not None)
                    else (AddressSpace.MAIN_VA.value if lo_va is not None else None)
                )
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.TRAMPOLINE_OVERLAP.value,
                        "mods": list(mids),
                        "rid": ta.resource_id if same_rid else "",
                        "lo": lo_va,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.TRAMPOLINE_OVERLAP,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({ta.mod.feature_id, tb.mod.feature_id})),
                        symbol_id=ta.resource_id or tb.resource_id or None,
                        address_space=space,
                        offset_start=off_s,
                        offset_end=off_e,
                        reason=(
                            f"trampoline overlap between {ta.mod.modification_id} and {tb.mod.modification_id}"
                            + (f" (resource_id={ta.resource_id!r})" if same_rid else "")
                            + (f" at [{lo_va:#x}, {hi_va:#x})" if lo_va is not None and hi_va is not None else "")
                        ),
                    )
                )

    # ------------------------------------------------------------------
    # C7: Code cave overlap
    # ------------------------------------------------------------------

    def _check_c7_code_cave_overlaps(
        self,
        caves: list[_Placement],
        trampolines: list[_Placement],
        va_base: int | None,
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        # Cave vs Cave
        n = len(caves)
        for i in range(n):
            ca = caves[i]
            for j in range(i + 1, n):
                cb = caves[j]
                if ca.mod.modification_id == cb.mod.modification_id:
                    continue
                if (
                    ca.mod.modification_id in cb.mod.supersedes
                    or cb.mod.modification_id in ca.mod.supersedes
                ):
                    continue
                same_rid = bool(ca.resource_id and ca.resource_id == cb.resource_id)
                va_overlap = (
                    ca.va_start is not None
                    and ca.va_end is not None
                    and cb.va_start is not None
                    and cb.va_end is not None
                    and max(ca.va_start, cb.va_start) < min(ca.va_end, cb.va_end)
                )
                if not same_rid and not va_overlap:
                    continue
                mids = tuple(sorted([ca.mod.modification_id, cb.mod.modification_id]))
                lo_va = max(ca.va_start, cb.va_start) if va_overlap and ca.va_start is not None and cb.va_start is not None else None
                hi_va = min(ca.va_end, cb.va_end) if va_overlap and ca.va_end is not None and cb.va_end is not None else None
                off_s = (lo_va - va_base) if (lo_va is not None and va_base is not None) else lo_va
                off_e = (hi_va - va_base) if (hi_va is not None and va_base is not None) else hi_va
                space = (
                    AddressSpace.FILE_OFFSET.value
                    if (lo_va is not None and va_base is not None)
                    else (AddressSpace.MAIN_VA.value if lo_va is not None else None)
                )
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.CODE_CAVE_OVERLAP.value,
                        "mods": list(mids),
                        "rid": ca.resource_id if same_rid else "",
                        "lo": lo_va,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.CODE_CAVE_OVERLAP,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({ca.mod.feature_id, cb.mod.feature_id})),
                        symbol_id=ca.resource_id or cb.resource_id or None,
                        address_space=space,
                        offset_start=off_s,
                        offset_end=off_e,
                        reason=(
                            f"code cave overlap between {ca.mod.modification_id} and {cb.mod.modification_id}"
                            + (f" (resource_id={ca.resource_id!r})" if same_rid else "")
                            + (f" at [{lo_va:#x}, {hi_va:#x})" if lo_va is not None and hi_va is not None else "")
                        ),
                    )
                )

        # Cave vs Trampoline VA overlap
        for ca in caves:
            if ca.va_start is None or ca.va_end is None:
                continue
            for tb in trampolines:
                if ca.mod.modification_id == tb.mod.modification_id:
                    continue
                if (
                    ca.mod.modification_id in tb.mod.supersedes
                    or tb.mod.modification_id in ca.mod.supersedes
                ):
                    continue
                if tb.va_start is None or tb.va_end is None:
                    continue
                lo_va = max(ca.va_start, tb.va_start)
                hi_va = min(ca.va_end, tb.va_end)
                if lo_va < hi_va:
                    mids = tuple(sorted([ca.mod.modification_id, tb.mod.modification_id]))
                    off_s = (lo_va - va_base) if va_base is not None else lo_va
                    off_e = (hi_va - va_base) if va_base is not None else hi_va
                    space = AddressSpace.FILE_OFFSET.value if va_base is not None else AddressSpace.MAIN_VA.value
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.CODE_CAVE_OVERLAP.value,
                            "mods": list(mids),
                            "lo": lo_va,
                            "hi": hi_va,
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.CODE_CAVE_OVERLAP,
                            classification=ConflictClassification.UNRESOLVED,
                            modification_ids=mids,
                            features=tuple(sorted({ca.mod.feature_id, tb.mod.feature_id})),
                            symbol_id=ca.resource_id or tb.resource_id or None,
                            address_space=space,
                            offset_start=off_s,
                            offset_end=off_e,
                            reason=(
                                f"code cave {ca.mod.modification_id} overlaps trampoline "
                                f"{tb.mod.modification_id} at [{lo_va:#x}, {hi_va:#x})"
                            ),
                        )
                    )

    # ------------------------------------------------------------------
    # C8: Resource / ID overlap
    # ------------------------------------------------------------------

    def _check_pair_c8_resources(
        self, a: Modification, b: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        _, op_a = _unwrap_conditional(a.operation)
        _, op_b = _unwrap_conditional(b.operation)
        mids = (a.modification_id, b.modification_id)

        # ResourceReferenceModification collisions
        if isinstance(op_a, ResourceReferenceModification) and isinstance(
            op_b, ResourceReferenceModification
        ):
            same_res_diff_id = op_a.resource_id == op_b.resource_id and op_a.new_id != op_b.new_id
            diff_res_same_id = op_a.resource_id != op_b.resource_id and op_a.new_id == op_b.new_id
            if same_res_diff_id or diff_res_same_id:
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.RESOURCE_ID_OVERLAP.value,
                        "mods": list(mids),
                        "id": op_a.new_id,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.RESOURCE_ID_OVERLAP,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({a.feature_id, b.feature_id})),
                        symbol_id=f"id:{op_a.new_id}",
                        reason=(
                            f"resource ID conflict between {op_a.resource_id} (-> {op_a.new_id:#x}) "
                            f"and {op_b.resource_id} (-> {op_b.new_id:#x})"
                        ),
                    )
                )

        # ResourceReplacement / ResourceAppend duplicate resource_id or region_name
        if isinstance(op_a, (ResourceReplacement, ResourceAppend)) and isinstance(
            op_b, (ResourceReplacement, ResourceAppend)
        ):
            rid_a = op_a.resource_id
            rid_b = op_b.resource_id
            if rid_a and rid_a == rid_b:
                cid = deterministic_id(
                    "conflict",
                    {"check": ConflictCheckKind.RESOURCE_ID_OVERLAP.value, "mods": list(mids), "rid": rid_a},
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.RESOURCE_ID_OVERLAP,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=mids,
                        features=tuple(sorted({a.feature_id, b.feature_id})),
                        symbol_id=rid_a,
                        reason=f"duplicate resource slot/region {rid_a!r} between {a.feature_id} and {b.feature_id}",
                    )
                )

        # Modification.resource_requests collisions (string_id, menu_id, model_slot, etc.)
        for ra in a.resource_requests:
            for rb in b.resource_requests:
                rid_a = str(ra.get("resource_id") or "")
                rid_b = str(rb.get("resource_id") or "")
                ns_a = str(ra.get("namespace") or ra.get("kind") or "")
                ns_b = str(rb.get("namespace") or rb.get("kind") or "")
                same_rid = bool(rid_a and rid_a == rid_b)
                id_overlap = False
                lo_id: int | None = None
                if ns_a and ns_a == ns_b:
                    sa = ra.get("start_id", ra.get("preferred_start"))
                    sb = rb.get("start_id", rb.get("preferred_start"))
                    if sa is not None and sb is not None:
                        sa_i = int(sa, 0) if isinstance(sa, str) else int(sa)
                        sb_i = int(sb, 0) if isinstance(sb, str) else int(sb)
                        ca = int(ra.get("count", 1))
                        cb = int(rb.get("count", 1))
                        if max(sa_i, sb_i) < min(sa_i + ca, sb_i + cb):
                            id_overlap = True
                            lo_id = max(sa_i, sb_i)
                if same_rid or id_overlap:
                    sym = f"id:{lo_id}" if lo_id is not None else (rid_a or ns_a)
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.RESOURCE_ID_OVERLAP.value,
                            "mods": list(mids),
                            "sym": sym,
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.RESOURCE_ID_OVERLAP,
                            classification=ConflictClassification.UNRESOLVED,
                            modification_ids=mids,
                            features=tuple(sorted({a.feature_id, b.feature_id})),
                            symbol_id=sym,
                            reason=(
                                f"overlapping resource request ({sym}) between "
                                f"{a.modification_id} and {b.modification_id}"
                            ),
                            details={"site_key": sym},
                        )
                    )

    # ------------------------------------------------------------------
    # C9: Behavior / semantic contradiction (INCLUDING intra-feature!)
    # ------------------------------------------------------------------

    def _check_pair_c9_semantic(
        self, a: Modification, b: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        for violator, guardian in ((a, b), (b, a)):
            guarded = set(guardian.invariants.preserves) | set(guardian.invariants.requires)
            broken = sorted(set(violator.invariants.violates) & guarded)
            mutated = set(violator.effects.writes) | set(violator.effects.mutates_structures)
            shared_persist = sorted(mutated & set(guardian.effects.requires_persistence_of))
            if not broken and not shared_persist:
                continue
            target_sym = (
                shared_persist[0]
                if shared_persist
                else (
                    violator.target.symbol_id
                    or guardian.target.symbol_id
                    or (broken[0] if broken else None)
                )
            )
            reasons: list[str] = []
            if broken:
                reasons.append(
                    f"{violator.feature_id} ({violator.modification_id}) violates {broken} "
                    f"required/preserved by {guardian.feature_id} ({guardian.modification_id})"
                )
            if shared_persist:
                reasons.append(
                    f"{violator.feature_id} ({violator.modification_id}) mutates {shared_persist} "
                    f"whose persistence is required by {guardian.feature_id} ({guardian.modification_id})"
                )
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT.value,
                    "violator": violator.modification_id,
                    "guardian": guardian.modification_id,
                    "broken": broken,
                    "persist": shared_persist,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT,
                    classification=ConflictClassification.UNRESOLVED,
                    modification_ids=(violator.modification_id, guardian.modification_id),
                    features=tuple(sorted({violator.feature_id, guardian.feature_id})),
                    symbol_id=target_sym,
                    reason="; ".join(reasons),
                    details={
                        "violated_invariants": broken,
                        "persistence_targets": shared_persist,
                        "violator": violator.feature_id,
                        "intra_feature": violator.feature_id == guardian.feature_id,
                    },
                )
            )

    # ------------------------------------------------------------------
    # C10: Structure field incompatibility
    # ------------------------------------------------------------------

    def _check_pair_c10_structure(
        self, a: Modification, b: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        _, op_a = _unwrap_conditional(a.operation)
        _, op_b = _unwrap_conditional(b.operation)
        mids = (a.modification_id, b.modification_id)

        if (
            isinstance(op_a, StructureFieldModification)
            and isinstance(op_b, StructureFieldModification)
            and op_a.structure_id == op_b.structure_id
            and op_a.field_name == op_b.field_name
            and op_a.entry_index == op_b.entry_index
        ):
            same_struct_op = (
                op_a.transform_action == op_b.transform_action
                and op_a.delta == op_b.delta
                and bool(op_a.old_hex)
                and op_a.old_hex == op_b.old_hex
                and bool(op_a.new_hex)
                and op_a.new_hex == op_b.new_hex
                and not has_semantic_contradiction(a, b)
                and a.modification_id not in b.dependencies
                and b.modification_id not in a.dependencies
            )
            classification = (
                ConflictClassification.IDENTICAL
                if (same_struct_op and is_strict_identical(a, b))
                else ConflictClassification.UNRESOLVED
            )
            sym = f"{op_a.structure_id}.{op_a.field_name}"
            off_s = a.resolved_target.offset if a.resolved_target is not None else None
            off_e = a.resolved_target.end if a.resolved_target is not None else None
            space = a.resolved_target.address_space if a.resolved_target is not None else None
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY.value,
                    "struct": op_a.structure_id,
                    "field": op_a.field_name,
                    "idx": op_a.entry_index,
                    "mods": list(mids),
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY,
                    classification=classification,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    symbol_id=a.target.symbol_id or b.target.symbol_id or sym,
                    address_space=space,
                    offset_start=off_s,
                    offset_end=off_e,
                    reason=(
                        f"concurrent structure field modification on {sym}[{op_a.entry_index}] "
                        f"({op_a.transform_action} vs {op_b.transform_action})"
                    ),
                    details={
                        "structure_id": op_a.structure_id,
                        "field_name": op_a.field_name,
                        "entry_index": op_a.entry_index,
                    },
                )
            )

        if (
            isinstance(op_a, TableTransform)
            and isinstance(op_b, TableTransform)
            and op_a.table_id == op_b.table_id
        ):
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY.value,
                    "table": op_a.table_id,
                    "mods": list(mids),
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY,
                    classification=ConflictClassification.UNRESOLVED,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    symbol_id=op_a.table_id,
                    reason=(
                        f"concurrent TableTransform on {op_a.table_id!r} "
                        f"({op_a.action} vs {op_b.action})"
                    ),
                )
            )

    # ------------------------------------------------------------------
    # C11: Duplicate capability implementation
    # ------------------------------------------------------------------

    def _check_pair_c11_duplicate_capability(
        self, a: Modification, b: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        if a.feature_id == b.feature_id:
            return
        shared = sorted(set(a.capability_ids) & set(b.capability_ids))
        mids = (a.modification_id, b.modification_id)
        for cap in shared:
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION.value,
                    "mods": list(mids),
                    "cap": cap,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION,
                    classification=ConflictClassification.UNRESOLVED,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    symbol_id=cap,
                    reason=(
                        f"duplicate implementation of capability {cap!r} by "
                        f"{a.feature_id} ({a.modification_id}) and "
                        f"{b.feature_id} ({b.modification_id})"
                    ),
                    details={"capability_id": cap},
                )
            )

    # ------------------------------------------------------------------
    # C12: Ordering / precondition violation
    # ------------------------------------------------------------------

    def _check_c12_ordering(
        self,
        mod: Modification,
        active_mods: list[Modification],
        order_idx: dict[str, int],
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        my_idx = order_idx[mod.modification_id]

        # 1. Dependency inversion (mod executes before one of its dependencies)
        for dep_id in mod.dependencies:
            if dep_id in order_idx and my_idx < order_idx[dep_id]:
                dep_mod = active_mods[order_idx[dep_id]]
                mids = (mod.modification_id, dep_id)
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION.value,
                        "mod": mod.modification_id,
                        "dep": dep_id,
                        "kind": "dep_inversion",
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION,
                        classification=ConflictClassification.INCOMPATIBLE,
                        modification_ids=mids,
                        features=tuple(sorted({mod.feature_id, dep_mod.feature_id})),
                        symbol_id=mod.target.symbol_id,
                        reason=(
                            f"modification {mod.modification_id!r} (pos {my_idx}) runs before "
                            f"its dependency {dep_id!r} (pos {order_idx[dep_id]})"
                        ),
                    )
                )

        # 2. after_all_writes inversion
        if _is_after_all_writes(mod):
            for other in active_mods[my_idx + 1 :]:
                if not _is_after_all_writes(other):
                    mids = (mod.modification_id, other.modification_id)
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION.value,
                            "mod": mod.modification_id,
                            "later": other.modification_id,
                            "kind": "after_all_writes",
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION,
                            classification=ConflictClassification.INCOMPATIBLE,
                            modification_ids=mids,
                            features=tuple(sorted({mod.feature_id, other.feature_id})),
                            reason=(
                                f"after_all_writes modification {mod.modification_id!r} (pos {my_idx}) "
                                f"runs before normal modification {other.modification_id!r} "
                                f"(pos {order_idx[other.modification_id]})"
                            ),
                        )
                    )

        # 3. Preconditions violated by earlier modification or satisfied only by later modification
        earlier_mods = active_mods[:my_idx]
        earlier_posts = {p for em in earlier_mods for p in em.postconditions}
        for pre in mod.preconditions:
            if pre.startswith("after:"):
                req_id = pre.split(":", 1)[1]
                if req_id in order_idx and order_idx[req_id] >= my_idx:
                    req_mod = active_mods[order_idx[req_id]]
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION.value,
                            "mod": mod.modification_id,
                            "pre": pre,
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION,
                            classification=ConflictClassification.INCOMPATIBLE,
                            modification_ids=(mod.modification_id, req_id),
                            features=tuple(sorted({mod.feature_id, req_mod.feature_id})),
                            reason=f"precondition {pre!r} of {mod.modification_id!r} not satisfied before execution",
                        )
                    )
                continue

            if pre.startswith("postcondition:"):
                req_post = pre.split(":", 1)[1]
                if req_post not in earlier_posts:
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION.value,
                            "mod": mod.modification_id,
                            "pre": pre,
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION,
                            classification=ConflictClassification.INCOMPATIBLE,
                            modification_ids=(mod.modification_id,),
                            features=(mod.feature_id,),
                            reason=(
                                f"modification {mod.modification_id!r} requires postcondition "
                                f"{req_post!r} not produced by any preceding modification"
                            ),
                        )
                    )
                continue

            for em in earlier_mods:
                if pre in em.invariants.violates or f"violates:{pre}" in em.postconditions:
                    cid = deterministic_id(
                        "conflict",
                        {
                            "check": ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION.value,
                            "mod": mod.modification_id,
                            "earlier": em.modification_id,
                            "pre": pre,
                        },
                    )
                    emit(
                        ConflictRecord(
                            conflict_id=cid,
                            check_kind=ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION,
                            classification=ConflictClassification.INCOMPATIBLE,
                            modification_ids=(em.modification_id, mod.modification_id),
                            features=tuple(sorted({em.feature_id, mod.feature_id})),
                            reason=(
                                f"earlier modification {em.modification_id!r} invalidates "
                                f"precondition {pre!r} required by {mod.modification_id!r}"
                            ),
                        )
                    )

    # ------------------------------------------------------------------
    # C13: Base artifact vs overlay incompatibility
    # ------------------------------------------------------------------

    def _check_c13_base_overlay(
        self,
        mod: Modification,
        base_intervals: Sequence[BaseWriteInterval],
        va_base: int | None,
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        if not base_intervals:
            return
        m_rng = _mod_file_interval(mod, va_base)
        if m_rng is None:
            return
        m_lo, m_hi = m_rng
        for bi in base_intervals:
            bi_rng = _to_file_interval(bi.address_space, bi.offset_start, bi.offset_end, va_base)
            if bi_rng is None:
                continue
            b_lo, b_hi = bi_rng
            lo = max(m_lo, b_lo)
            hi = min(m_hi, b_hi)
            if lo < hi:
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY.value,
                        "mod": mod.modification_id,
                        "base": bi.interval_id,
                        "lo": lo,
                        "hi": hi,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY,
                        classification=ConflictClassification.UNRESOLVED,
                        modification_ids=(mod.modification_id, f"base:{bi.interval_id}"),
                        features=tuple(sorted({mod.feature_id, bi.owner_feature})),
                        symbol_id=mod.target.symbol_id or bi.symbol_id,
                        address_space=AddressSpace.FILE_OFFSET.value,
                        offset_start=lo,
                        offset_end=hi,
                        reason=(
                            f"overlay {mod.feature_id} ({mod.modification_id}) overlaps "
                            f"base artifact write {bi.interval_id!r} ({bi.owner_feature}) "
                            f"at [{lo:#x}, {hi:#x})"
                        ),
                        details={
                            "base_interval_id": bi.interval_id,
                            "base_owner": bi.owner_feature,
                        },
                    )
                )

    # ------------------------------------------------------------------
    # C14: Semantic target mismatch
    # ------------------------------------------------------------------

    def _check_c14_single(
        self, mod: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        rt = mod.resolved_target
        if rt is None:
            return
        expected_sym = mod.target.symbol_id
        resolved_sym = rt.symbol_id
        if (
            expected_sym
            and resolved_sym
            and expected_sym != resolved_sym
            and rt.locator_method != "STRUCTURE_FIELD"
        ):
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.SEMANTIC_TARGET_MISMATCH.value,
                    "mod": mod.modification_id,
                    "exp": expected_sym,
                    "got": resolved_sym,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.SEMANTIC_TARGET_MISMATCH,
                    classification=ConflictClassification.INCOMPATIBLE,
                    modification_ids=(mod.modification_id,),
                    features=(mod.feature_id,),
                    symbol_id=expected_sym,
                    address_space=rt.address_space,
                    offset_start=rt.offset,
                    offset_end=rt.end,
                    reason=(
                        f"modification {mod.modification_id!r} declared target symbol "
                        f"{expected_sym!r} but resolved to {resolved_sym!r}"
                    ),
                )
            )

    def _check_pair_c14_semantic_target(
        self, a: Modification, b: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        ra, rb = a.resolved_target, b.resolved_target
        if ra is None or rb is None:
            return
        mids = (a.modification_id, b.modification_id)

        # Different profile_ids resolved within the same plan
        if ra.profile_id and rb.profile_id and ra.profile_id != rb.profile_id:
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.SEMANTIC_TARGET_MISMATCH.value,
                    "mods": list(mids),
                    "profiles": [ra.profile_id, rb.profile_id],
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.SEMANTIC_TARGET_MISMATCH,
                    classification=ConflictClassification.INCOMPATIBLE,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    reason=(
                        f"resolved profile mismatch between {a.modification_id} ({ra.profile_id!r}) "
                        f"and {b.modification_id} ({rb.profile_id!r})"
                    ),
                )
            )

        sym_a = ra.symbol_id or a.target.symbol_id
        sym_b = rb.symbol_id or b.target.symbol_id

        # Same semantic symbol resolved to different addresses (when offset_delta == 0)
        if (
            sym_a
            and sym_a == sym_b
            and a.target.offset_delta == 0
            and b.target.offset_delta == 0
            and (ra.address_space != rb.address_space or ra.offset != rb.offset)
        ):
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.SEMANTIC_TARGET_MISMATCH.value,
                    "mods": list(mids),
                    "sym": sym_a,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.SEMANTIC_TARGET_MISMATCH,
                    classification=ConflictClassification.INCOMPATIBLE,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    symbol_id=sym_a,
                    reason=(
                        f"semantic symbol {sym_a!r} resolved to different locations: "
                        f"{ra.address_space}:{ra.offset:#x} vs {rb.address_space}:{rb.offset:#x}"
                    ),
                )
            )

        # Exact same address/size tagged with conflicting non-empty semantic symbols
        if (
            sym_a
            and sym_b
            and sym_a != sym_b
            and ra.address_space == rb.address_space
            and ra.offset == rb.offset
            and ra.size == rb.size
        ):
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.SEMANTIC_TARGET_MISMATCH.value,
                    "mods": list(mids),
                    "off": ra.offset,
                    "syms": sorted([sym_a, sym_b]),
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.SEMANTIC_TARGET_MISMATCH,
                    classification=ConflictClassification.INCOMPATIBLE,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    symbol_id=sym_a,
                    address_space=ra.address_space,
                    offset_start=ra.offset,
                    offset_end=ra.end,
                    reason=(
                        f"conflicting semantic target symbols at {ra.address_space}:{ra.offset:#x}: "
                        f"{sym_a!r} vs {sym_b!r}"
                    ),
                )
            )

    # ------------------------------------------------------------------
    # C15: Code space & ARM64 +/-128 MiB branch range violation
    # ------------------------------------------------------------------

    def _check_c15_branch_reach(
        self, mod: Modification, va_base: int | None, emit: Callable[[ConflictRecord], None]
    ) -> None:
        site_va = _mod_va(mod, va_base)
        pairs: list[tuple[int, int, str]] = []
        for op in _flatten_ops(mod.operation):
            if isinstance(op, RelativeBranchModification):
                src = op.source_va if op.source_va is not None else site_va
                if src is not None:
                    pairs.append((src, op.new_target_va, "RelativeBranchModification"))
            elif isinstance(op, Hook):
                if site_va is not None and op.trampoline_va is not None:
                    pairs.append((site_va, op.trampoline_va, "Hook->trampoline"))
            elif isinstance(op, Trampoline):
                if op.allocated_va is not None:
                    if op.target_va is not None:
                        pairs.append((op.allocated_va, op.target_va, "Trampoline->target"))
                    if op.return_va is not None:
                        pairs.append((op.allocated_va, op.return_va, "Trampoline->return"))
            elif isinstance(op, CodeInjection):
                if op.preferred_va is not None and op.branch_reach_from_vas:
                    end_va = op.preferred_va + len(op.code_bytes)
                    for src in op.branch_reach_from_vas:
                        pairs.append((src, op.preferred_va, "CodeInjection start"))
                        pairs.append((src, end_va, "CodeInjection end"))
            elif isinstance(op, HookChain):
                if op.entry_va is not None:
                    if op.dispatcher_va is not None:
                        pairs.append((op.entry_va, op.dispatcher_va, "HookChain->dispatcher"))
                    if op.shim_va is not None:
                        pairs.append((op.entry_va, op.shim_va, "HookChain->shim"))
            elif isinstance(op, FunctionWrapper) and site_va is not None and op.wrapper_va is not None:
                pairs.append((site_va, op.wrapper_va, "FunctionWrapper"))

        for src, dst, label in pairs:
            delta = abs(dst - src)
            if delta >= ARM64_BRANCH_RANGE:
                cid = deterministic_id(
                    "conflict",
                    {
                        "check": ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION.value,
                        "mod": mod.modification_id,
                        "src": src,
                        "dst": dst,
                    },
                )
                emit(
                    ConflictRecord(
                        conflict_id=cid,
                        check_kind=ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION,
                        classification=ConflictClassification.INCOMPATIBLE,
                        modification_ids=(mod.modification_id,),
                        features=(mod.feature_id,),
                        symbol_id=mod.target.symbol_id,
                        reason=(
                            f"ARM64 branch range violation ({label}): distance "
                            f"{delta:#x} ({src:#x} -> {dst:#x}) exceeds +/-128 MiB ({ARM64_BRANCH_RANGE:#x})"
                        ),
                        details={"source_va": hex(src), "target_va": hex(dst), "distance": delta},
                    )
                )

    def _check_c15_code_space(
        self,
        active_mods: list[Modification],
        trampolines: list[_Placement],
        caves: list[_Placement],
        code_regions: Sequence[tuple[int, int]],
        available_code_bytes: int | None,
        emit: Callable[[ConflictRecord], None],
    ) -> None:
        capacity = (
            available_code_bytes
            if available_code_bytes is not None
            else (sum(max(0, hi - lo) for lo, hi in code_regions) if code_regions else None)
        )
        if capacity is None:
            return
        total_needed = sum(p.size for p in caves) + sum(p.size for p in trampolines)
        if total_needed > capacity:
            mids = tuple(sorted({p.mod.modification_id for p in (*caves, *trampolines)}))
            feats = tuple(sorted({p.mod.feature_id for p in (*caves, *trampolines)}))
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION.value,
                    "kind": "code_space_exhausted",
                    "needed": total_needed,
                    "capacity": capacity,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION,
                    classification=ConflictClassification.INCOMPATIBLE,
                    modification_ids=mids or tuple(m.modification_id for m in active_mods),
                    features=feats,
                    reason=(
                        f"total requested code space ({total_needed} B) exceeds "
                        f"available capacity ({capacity} B)"
                    ),
                    details={"needed_bytes": total_needed, "capacity_bytes": capacity},
                )
            )

    # ------------------------------------------------------------------
    # C16: Conflicting stock assumptions
    # ------------------------------------------------------------------

    def _check_pair_c16_stock_assumptions(
        self, a: Modification, b: Modification, emit: Callable[[ConflictRecord], None]
    ) -> None:
        mids = (a.modification_id, b.modification_id)

        # 16a: Conflicting preimage expectations on overlapping ranges without sequential dependency
        independent = (
            a.modification_id not in b.dependencies
            and b.modification_id not in a.dependencies
            and _is_after_all_writes(a) == _is_after_all_writes(b)
        )
        if (
            independent
            and a.resolved_target is not None
            and b.resolved_target is not None
            and a.resolved_target.address_space == b.resolved_target.address_space
        ):
            ra, rb = a.resolved_target, b.resolved_target
            lo = max(ra.offset, rb.offset)
            hi = min(ra.end, rb.end)
            if lo < hi:
                old_a = extract_old_bytes(a)
                old_b = extract_old_bytes(b)
                if (
                    old_a is not None
                    and old_b is not None
                    and len(old_a) == ra.size
                    and len(old_b) == rb.size
                ):
                    slice_a = old_a[lo - ra.offset : hi - ra.offset]
                    slice_b = old_b[lo - rb.offset : hi - rb.offset]
                    if slice_a != slice_b:
                        cid = deterministic_id(
                            "conflict",
                            {
                                "check": ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS.value,
                                "mods": list(mids),
                                "lo": lo,
                                "hi": hi,
                            },
                        )
                        emit(
                            ConflictRecord(
                                conflict_id=cid,
                                check_kind=ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS,
                                classification=ConflictClassification.UNRESOLVED,
                                modification_ids=mids,
                                features=tuple(sorted({a.feature_id, b.feature_id})),
                                symbol_id=ra.symbol_id or rb.symbol_id,
                                address_space=ra.address_space,
                                offset_start=lo,
                                offset_end=hi,
                                reason=(
                                    f"conflicting stock preimage assumptions at [{lo:#x}, {hi:#x}): "
                                    f"{a.modification_id} expects {slice_a.hex()[:24]} vs "
                                    f"{b.modification_id} expects {slice_b.hex()[:24]}"
                                ),
                                details={
                                    "preimage_a": slice_a.hex(),
                                    "preimage_b": slice_b.hex(),
                                },
                            )
                        )

        # 16b: Conflicting profile, stock_assumption key=val, or capability vs forbids_capability
        prof_a, assump_a, req_a, forb_a = _parse_assumptions(a)
        prof_b, assump_b, req_b, forb_b = _parse_assumptions(b)
        contradictions: list[str] = []
        if prof_a and prof_b and prof_a != prof_b:
            contradictions.append(f"profile mismatch ({sorted(prof_a)} vs {sorted(prof_b)})")
        for key in sorted(set(assump_a) & set(assump_b)):
            if assump_a[key] != assump_b[key]:
                contradictions.append(
                    f"stock_assumption:{key} ({sorted(assump_a[key])} vs {sorted(assump_b[key])})"
                )
        cap_clash = sorted((req_a & forb_b) | (req_b & forb_a))
        if cap_clash:
            contradictions.append(f"capability assumption clash: {cap_clash}")

        if contradictions:
            cid = deterministic_id(
                "conflict",
                {
                    "check": ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS.value,
                    "mods": list(mids),
                    "contradictions": contradictions,
                },
            )
            emit(
                ConflictRecord(
                    conflict_id=cid,
                    check_kind=ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS,
                    classification=ConflictClassification.INCOMPATIBLE,
                    modification_ids=mids,
                    features=tuple(sorted({a.feature_id, b.feature_id})),
                    reason=(
                        f"conflicting stock/profile assumptions between {a.modification_id} and "
                        f"{b.modification_id}: {'; '.join(contradictions)}"
                    ),
                    details={"contradictions": contradictions},
                )
            )
