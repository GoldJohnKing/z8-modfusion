"""Hardened OperationExecutor supporting all 20 OperationSpecs with strict preimage enforcement."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

from ..core.artifacts import Address, AddressSpace
from ..core.context import BuildContext
from ..core.ids import compute_build_id, sha256_bytes
from ..modification.operations import (
    ByteWrite,
    CodeInjection,
    CodeRelocation,
    CompositeModification,
    ConditionalModification,
    DataReplacement,
    FirmwareIdentityModification,
    FunctionReplacement,
    FunctionWrapper,
    Hook,
    HookChain,
    HookDispatcher,
    InstructionPatch,
    OperationSpec,
    RelativeBranchModification,
    ResourceAppend,
    ResourceReferenceModification,
    ResourceReplacement,
    StructureFieldModification,
    TableTransform,
    Trampoline,
)
from ..planner.build_plan import PlannedStep
from ..resources.registry import Allocation
from .linker import encode_arm64_branch, encode_pub_ver_words, reencode_arm64_branch
from .writeset import PreimageError, Write, WriteProvenance

_IMM12_MASK = 0x003FFC00


class ExecutionError(RuntimeError):
    """Raised when executing a PlannedStep fails preimage, bounds, or post-check assertions."""


def _parse_layout_int(raw: Any, label: str) -> int:
    if isinstance(raw, bool) or raw is None:
        raise ExecutionError(f"identity_layout.{label} must be an integer, got {raw!r}")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        try:
            return int(raw, 0)
        except ValueError as exc:
            raise ExecutionError(
                f"identity_layout.{label} must be an integer or hex string, got {raw!r}"
            ) from exc
    raise ExecutionError(f"identity_layout.{label} must be an integer, got {raw!r}")


class OperationExecutor:
    """Executes all 20 standardized OperationSpecs against a working image bytearray."""

    def execute_step(
        self,
        step: PlannedStep,
        working_image: bytearray,
        context: BuildContext,
    ) -> tuple[list[Write], list[Write]]:
        """Execute `step` on `working_image`.

        Returns `(applied_writes, idempotent_writes)`.
        Refuses any non-executable placeholder (`step.modification.executable is False`).
        """
        mod = step.modification
        if not mod.executable:
            raise ExecutionError(
                f"refusing to execute non-executable placeholder modification "
                f"{mod.modification_id!r} (feature={mod.feature_id!r}, "
                f"operation={mod.operation.kind.value})"
            )
        prov = WriteProvenance(
            feature_id=mod.feature_id,
            modification_id=mod.modification_id,
            operation_id=f"{mod.modification_id}:{mod.operation.kind.value}",
            source_revision=mod.provenance.source_revision,
            evidence_ids=mod.provenance.evidence_ids,
        )
        baseline = context.base_image if context.base_image is not None else context.stock_image
        return self._exec_op(
            op=mod.operation,
            step=step,
            prov=prov,
            working_image=working_image,
            context=context,
            baseline_image=baseline,
        )

    def _apply_replace(
        self,
        working_image: bytearray,
        offset: int,
        old_bytes: bytes,
        new_bytes: bytes,
        owner: str,
        tag: str,
        prov: WriteProvenance,
        *,
        allow_idempotent: bool = False,
        baseline_image: bytes | None = None,
    ) -> tuple[list[Write], list[Write]]:
        if len(old_bytes) == 0 or len(new_bytes) == 0:
            raise ExecutionError(
                f"empty preimage/postimage not permitted in {prov.modification_id}"
            )
        if len(old_bytes) != len(new_bytes):
            raise ExecutionError(
                f"non-equal replacement length in {prov.modification_id}: "
                f"{len(old_bytes)} != {len(new_bytes)}"
            )
        if offset < 0 or offset + len(new_bytes) > len(working_image):
            raise ExecutionError(
                f"write [{offset:#x}, {offset + len(new_bytes):#x}) out of image bounds "
                f"({len(working_image):#x}) in {prov.modification_id}"
            )
        cur = bytes(working_image[offset : offset + len(new_bytes)])
        w = Write(
            offset=offset,
            old=old_bytes,
            new=new_bytes,
            owner=owner,
            tag=tag,
            provenance=prov,
        )
        if cur == old_bytes:
            working_image[offset : offset + len(new_bytes)] = new_bytes
            if bytes(working_image[offset : offset + len(new_bytes)]) != new_bytes:
                raise ExecutionError(f"post-write check failed at {offset:#x}")
            return [w], []

        if allow_idempotent and len(old_bytes) > 0 and cur == new_bytes:
            if baseline_image is not None:
                if offset + len(new_bytes) > len(baseline_image):
                    raise PreimageError(
                        f"idempotent baseline bounds mismatch at {offset:#x} "
                        f"({prov.modification_id})"
                    )
                base_cur = baseline_image[offset : offset + len(new_bytes)]
                if base_cur not in (old_bytes, new_bytes):
                    raise PreimageError(
                        f"idempotent baseline mismatch at {offset:#x} ({prov.modification_id}): "
                        f"baseline {base_cur.hex()[:32]} matches neither old {old_bytes.hex()[:32]} "
                        f"nor new {new_bytes.hex()[:32]}"
                    )
            return [], [w]

        raise PreimageError(
            f"preimage mismatch at {offset:#x} ({prov.modification_id}): "
            f"expected {old_bytes.hex()[:32]} got {cur.hex()[:32]}"
        )

    def _write_zero_code_slot(
        self,
        working_image: bytearray,
        context: BuildContext,
        code_bytes: bytes,
        allocation: Allocation | None,
        fallback_va: int | None,
        owner: str,
        tag: str,
        prov: WriteProvenance,
        *,
        allow_idempotent: bool,
        baseline_image: bytes | None,
        mod_id: str,
        op_name: str,
    ) -> tuple[int, list[Write], list[Write]]:
        if not code_bytes:
            raise ExecutionError(f"{op_name} {mod_id!r} has empty code payload")
        profile = context.profile
        if allocation is not None:
            if len(code_bytes) > allocation.size:
                raise ExecutionError(
                    f"{op_name} {mod_id!r} size {len(code_bytes)} exceeds "
                    f"allocated slot {allocation.size}"
                )
            addr = Address(allocation.address_space, allocation.start)
            file_off = profile.to_file_offset(addr)
            slot_va = profile.to_main_va(addr)
        elif fallback_va is not None:
            addr = Address(AddressSpace.MAIN_VA.value, fallback_va)
            file_off = profile.to_file_offset(addr)
            slot_va = fallback_va
        else:
            raise ExecutionError(f"{op_name} {mod_id!r} lacks CodeAllocator allocation")

        applied, idem = self._apply_replace(
            working_image,
            file_off,
            b"\x00" * len(code_bytes),
            code_bytes,
            owner,
            tag,
            prov,
            allow_idempotent=allow_idempotent,
            baseline_image=baseline_image,
        )
        return slot_va, applied, idem

    def _resolve_target_offset_and_va(
        self,
        step: PlannedStep,
        context: BuildContext,
        *,
        fallback_va: int | None = None,
        fallback_symbol_id: str | None = None,
        op_name: str,
    ) -> tuple[int, int]:
        profile = context.profile
        if step.resolved_target is not None:
            addr = Address(step.resolved_target.address_space, step.resolved_target.offset)
            return profile.to_file_offset(addr), profile.to_main_va(addr)
        if fallback_va is not None:
            addr = Address(AddressSpace.MAIN_VA.value, fallback_va)
            return profile.to_file_offset(addr), fallback_va
        if fallback_symbol_id and fallback_symbol_id in context.knowledge.symbols:
            try:
                sa = context.knowledge.symbols.get(fallback_symbol_id).require_verified_address(
                    profile.profile_id
                )
            except ValueError as exc:
                raise ExecutionError(str(exc)) from exc
            return profile.to_file_offset(sa.address), profile.to_main_va(sa.address)
        raise ExecutionError(
            f"{op_name} {step.modification.modification_id!r} has no resolved target"
        )

    def _exec_data_or_resource_replace(
        self,
        op: DataReplacement | ResourceReplacement,
        step: PlannedStep,
        prov: WriteProvenance,
        working_image: bytearray,
        owner: str,
        tag: str,
        baseline_image: bytes | None,
    ) -> tuple[list[Write], list[Write]]:
        mod = step.modification
        op_name = op.kind.value
        if step.resolved_target is None:
            raise ExecutionError(f"{op_name} {mod.modification_id!r} has no resolved target")
        if not op.old_hex and not op.old_sha256:
            raise ExecutionError(
                f"{op_name} {mod.modification_id!r} requires non-empty old_hex or old_sha256"
            )

        off = step.resolved_target.offset
        if op.new_hex:
            new_b = bytes.fromhex(op.new_hex)
        elif op.payload_path:
            payload_file = Path(op.payload_path)
            if not payload_file.is_file():
                raise ExecutionError(
                    f"{op_name} {mod.modification_id!r} payload_path not found: {payload_file}"
                )
            raw = payload_file.read_bytes()
            p_off = op.payload_offset
            p_len = op.payload_length if op.payload_length > 0 else len(raw) - p_off
            if p_off < 0 or p_len <= 0 or p_off + p_len > len(raw):
                raise ExecutionError(
                    f"{op_name} {mod.modification_id!r} payload slice "
                    f"[{p_off:#x}, {p_off + p_len:#x}) out of bounds for {payload_file} ({len(raw):#x})"
                )
            new_b = raw[p_off : p_off + p_len]
        else:
            raise ExecutionError(
                f"{op_name} {mod.modification_id!r} has no new_hex or payload_path"
            )

        declared_len = op.payload_length if op.payload_length > 0 else len(new_b)
        if declared_len <= 0 or len(new_b) != declared_len:
            raise ExecutionError(
                f"{op_name} {mod.modification_id!r} payload length {len(new_b)} "
                f"!= declared {declared_len}"
            )
        if op.new_sha256 and sha256_bytes(new_b).lower() != op.new_sha256.lower():
            raise ExecutionError(
                f"{op_name} {mod.modification_id!r} payload sha256 mismatch: "
                f"expected {op.new_sha256}, got {sha256_bytes(new_b)}"
            )
        if off < 0 or off + declared_len > len(working_image):
            raise ExecutionError(
                f"{op_name} {mod.modification_id!r} range [{off:#x}, {off + declared_len:#x}) "
                f"out of image bounds ({len(working_image):#x})"
            )

        cur = bytes(working_image[off : off + declared_len])
        if op.old_hex:
            old_b = bytes.fromhex(op.old_hex)
            if len(old_b) != declared_len:
                raise ExecutionError(
                    f"{op_name} {mod.modification_id!r} old_hex length {len(old_b)} "
                    f"!= payload length {declared_len}"
                )
            if op.old_sha256 and sha256_bytes(old_b).lower() != op.old_sha256.lower():
                raise PreimageError(
                    f"{op_name} {mod.modification_id!r} declared old_hex sha256 "
                    f"{sha256_bytes(old_b)} != declared old_sha256 {op.old_sha256}"
                )
            # If both old_hex and old_sha256 are supplied, _apply_replace enforces cur == old_b
            # (or idempotent cur == new_b with baseline match), which also verifies cur sha256 == old_sha256.
            return self._apply_replace(
                working_image,
                off,
                old_b,
                new_b,
                owner,
                tag,
                prov,
                allow_idempotent=mod.allow_idempotent,
                baseline_image=baseline_image,
            )

        # Only old_sha256 was provided
        cur_sha = sha256_bytes(cur).lower()
        if cur_sha == op.old_sha256.lower():
            return self._apply_replace(
                working_image,
                off,
                cur,
                new_b,
                owner,
                tag,
                prov,
                allow_idempotent=False,
                baseline_image=baseline_image,
            )
        if mod.allow_idempotent and cur == new_b:
            base_pre = b""
            if baseline_image is not None:
                if off + declared_len > len(baseline_image):
                    raise PreimageError(
                        f"{op_name} {mod.modification_id!r} idempotent baseline out of bounds"
                    )
                base_cur = baseline_image[off : off + declared_len]
                if sha256_bytes(base_cur).lower() != op.old_sha256.lower() and base_cur != new_b:
                    raise PreimageError(
                        f"{op_name} {mod.modification_id!r} idempotent baseline sha256 mismatch"
                    )
                base_pre = base_cur
            w = Write(
                offset=off,
                old=base_pre,
                new=new_b,
                owner=owner,
                tag=tag,
                provenance=prov,
            )
            return [], [w]
        raise PreimageError(
            f"{op_name} {mod.modification_id!r} preimage sha256 mismatch at {off:#x}: "
            f"expected {op.old_sha256}, got {cur_sha}"
        )

    def _exec_op(
        self,
        op: OperationSpec,
        step: PlannedStep,
        prov: WriteProvenance,
        working_image: bytearray,
        context: BuildContext,
        baseline_image: bytes | None,
    ) -> tuple[list[Write], list[Write]]:
        mod = step.modification
        owner = mod.feature_id
        tag = mod.tag or mod.modification_id
        profile = context.profile
        allow_idem = mod.allow_idempotent

        # 1. ByteWrite
        if isinstance(op, ByteWrite):
            if step.resolved_target is None:
                raise ExecutionError(f"ByteWrite {mod.modification_id!r} has no resolved target")
            return self._apply_replace(
                working_image,
                step.resolved_target.offset,
                op.old_bytes,
                op.new_bytes,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 2. InstructionPatch
        if isinstance(op, InstructionPatch):
            if step.resolved_target is None:
                raise ExecutionError(
                    f"InstructionPatch {mod.modification_id!r} has no resolved target"
                )
            return self._apply_replace(
                working_image,
                step.resolved_target.offset,
                op.old_bytes,
                op.new_bytes,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 3. Hook (HookInstall)
        if isinstance(op, Hook):
            if not op.old_instruction_hex:
                raise ExecutionError(
                    f"Hook {mod.modification_id!r} requires non-empty old_instruction_hex"
                )
            snap = bytes(working_image)
            try:
                applied: list[Write] = []
                idempotent: list[Write] = []
                tramp_va = op.trampoline_va
                if op.trampoline_code_hex:
                    tramp_va, a, i = self._write_zero_code_slot(
                        working_image,
                        context,
                        bytes.fromhex(op.trampoline_code_hex),
                        step.allocation,
                        op.trampoline_va,
                        owner,
                        f"{tag}:trampoline",
                        prov,
                        allow_idempotent=allow_idem,
                        baseline_image=baseline_image,
                        mod_id=mod.modification_id,
                        op_name="Hook",
                    )
                    applied.extend(a)
                    idempotent.extend(i)

                site_off, site_va = self._resolve_target_offset_and_va(
                    step,
                    context,
                    fallback_symbol_id=op.target_symbol,
                    op_name="Hook",
                )
                old_b = bytes.fromhex(op.old_instruction_hex)
                if op.new_instruction_hex:
                    new_b = bytes.fromhex(op.new_instruction_hex)
                elif tramp_va is not None:
                    new_b = struct.pack("<I", encode_arm64_branch(site_va, tramp_va))
                elif op.mode == "CHAIN":
                    # Non-head chain participant still strictly verifies site preimage
                    if site_off < 0 or site_off + len(old_b) > len(working_image):
                        raise ExecutionError(
                            f"Hook {mod.modification_id!r} site {site_off:#x} out of bounds"
                        )
                    cur = bytes(working_image[site_off : site_off + len(old_b)])
                    if cur != old_b:
                        raise PreimageError(
                            f"Hook {mod.modification_id!r} CHAIN preimage mismatch at {site_off:#x}: "
                            f"expected {old_b.hex()} got {cur.hex()}"
                        )
                    return applied, idempotent
                else:
                    raise ExecutionError(
                        f"Hook {mod.modification_id!r} specifies neither new_instruction_hex nor trampoline"
                    )
                a, i = self._apply_replace(
                    working_image,
                    site_off,
                    old_b,
                    new_b,
                    owner,
                    f"{tag}:hook",
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )
                applied.extend(a)
                idempotent.extend(i)
                return applied, idempotent
            except Exception:
                working_image[:] = snap
                raise

        # 4. HookChain
        if isinstance(op, HookChain):
            if not op.old_instruction_hex:
                raise ExecutionError(
                    f"HookChain {mod.modification_id!r} requires non-empty old_instruction_hex"
                )
            snap = bytes(working_image)
            try:
                applied = []
                idempotent = []
                shim_va = op.shim_va
                if op.shim_code_hex:
                    shim_va, a, i = self._write_zero_code_slot(
                        working_image,
                        context,
                        bytes.fromhex(op.shim_code_hex),
                        step.allocation,
                        op.shim_va,
                        owner,
                        f"{tag}:shim",
                        prov,
                        allow_idempotent=allow_idem,
                        baseline_image=baseline_image,
                        mod_id=mod.modification_id,
                        op_name="HookChain",
                    )
                    applied.extend(a)
                    idempotent.extend(i)

                site_off, site_va = self._resolve_target_offset_and_va(
                    step,
                    context,
                    fallback_va=op.entry_va,
                    op_name="HookChain",
                )
                old_b = bytes.fromhex(op.old_instruction_hex)
                if op.new_instruction_hex:
                    new_b = bytes.fromhex(op.new_instruction_hex)
                else:
                    branch_target = op.dispatcher_va if op.dispatcher_va is not None else shim_va
                    if branch_target is None:
                        raise ExecutionError(
                            f"HookChain {mod.modification_id!r} specifies neither new_instruction_hex "
                            "nor dispatcher_va/shim_va"
                        )
                    new_b = struct.pack("<I", encode_arm64_branch(site_va, branch_target))
                a, i = self._apply_replace(
                    working_image,
                    site_off,
                    old_b,
                    new_b,
                    owner,
                    f"{tag}:chain_entry",
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )
                applied.extend(a)
                idempotent.extend(i)
                return applied, idempotent
            except Exception:
                working_image[:] = snap
                raise

        # 5. HookDispatcher
        if isinstance(op, HookDispatcher):
            if not op.old_instruction_hex:
                raise ExecutionError(
                    f"HookDispatcher {mod.modification_id!r} requires non-empty old_instruction_hex"
                )
            snap = bytes(working_image)
            try:
                applied = []
                idempotent = []
                disp_va = op.dispatcher_va
                if op.dispatcher_code_hex:
                    disp_va, a, i = self._write_zero_code_slot(
                        working_image,
                        context,
                        bytes.fromhex(op.dispatcher_code_hex),
                        step.allocation,
                        op.dispatcher_va,
                        owner,
                        f"{tag}:dispatcher",
                        prov,
                        allow_idempotent=allow_idem,
                        baseline_image=baseline_image,
                        mod_id=mod.modification_id,
                        op_name="HookDispatcher",
                    )
                    applied.extend(a)
                    idempotent.extend(i)

                site_off, site_va = self._resolve_target_offset_and_va(
                    step,
                    context,
                    op_name="HookDispatcher",
                )
                old_b = bytes.fromhex(op.old_instruction_hex)
                if op.new_instruction_hex:
                    new_b = bytes.fromhex(op.new_instruction_hex)
                elif disp_va is not None:
                    new_b = struct.pack("<I", encode_arm64_branch(site_va, disp_va))
                else:
                    raise ExecutionError(
                        f"HookDispatcher {mod.modification_id!r} specifies neither "
                        "new_instruction_hex nor dispatcher_va"
                    )
                a, i = self._apply_replace(
                    working_image,
                    site_off,
                    old_b,
                    new_b,
                    owner,
                    f"{tag}:hook",
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )
                applied.extend(a)
                idempotent.extend(i)
                return applied, idempotent
            except Exception:
                working_image[:] = snap
                raise

        # 6. Trampoline
        if isinstance(op, Trampoline):
            fallback_va = op.allocated_va
            if step.allocation is None and fallback_va is None and step.resolved_target is not None:
                fallback_va = profile.to_main_va(
                    Address(step.resolved_target.address_space, step.resolved_target.offset)
                )
            _va, applied, idem = self._write_zero_code_slot(
                working_image,
                context,
                op.code_bytes,
                step.allocation,
                fallback_va,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
                mod_id=mod.modification_id,
                op_name="Trampoline",
            )
            return applied, idem

        # 7. CodeInjection
        if isinstance(op, CodeInjection):
            if step.allocation is None:
                raise ExecutionError(
                    f"CodeInjection {mod.modification_id!r} lacks CodeAllocator allocation"
                )
            code = op.code_bytes
            if not code:
                raise ExecutionError(f"CodeInjection {mod.modification_id!r} has empty code_hex")
            if len(code) > step.allocation.size:
                raise ExecutionError(
                    f"CodeInjection {mod.modification_id!r} size {len(code)} exceeds "
                    f"allocated slot {step.allocation.size}"
                )
            file_off = profile.to_file_offset(
                Address(step.allocation.address_space, step.allocation.start)
            )
            if op.require_zero_preimage:
                pre = b"\x00" * len(code)
            elif mod.target.expected_preimage_hex:
                pre = bytes.fromhex(mod.target.expected_preimage_hex)
            else:
                raise ExecutionError(
                    f"CodeInjection {mod.modification_id!r} with require_zero_preimage=False "
                    "requires target.expected_preimage_hex"
                )
            return self._apply_replace(
                working_image,
                file_off,
                pre,
                code,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 8. FunctionReplacement
        if isinstance(op, FunctionReplacement):
            site_off, _site_va = self._resolve_target_offset_and_va(
                step,
                context,
                fallback_symbol_id=op.symbol_id,
                op_name="FunctionReplacement",
            )
            return self._apply_replace(
                working_image,
                site_off,
                op.old_bytes,
                op.new_bytes,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 9. FunctionWrapper
        if isinstance(op, FunctionWrapper):
            if not op.old_instruction_hex:
                raise ExecutionError(
                    f"FunctionWrapper {mod.modification_id!r} requires non-empty old_instruction_hex"
                )
            snap = bytes(working_image)
            try:
                applied = []
                idempotent = []
                wrap_va = op.wrapper_va
                if op.wrapper_code_hex:
                    wrap_va, a, i = self._write_zero_code_slot(
                        working_image,
                        context,
                        bytes.fromhex(op.wrapper_code_hex),
                        step.allocation,
                        op.wrapper_va,
                        owner,
                        f"{tag}:wrapper",
                        prov,
                        allow_idempotent=allow_idem,
                        baseline_image=baseline_image,
                        mod_id=mod.modification_id,
                        op_name="FunctionWrapper",
                    )
                    applied.extend(a)
                    idempotent.extend(i)

                site_off, site_va = self._resolve_target_offset_and_va(
                    step,
                    context,
                    fallback_symbol_id=op.symbol_id,
                    op_name="FunctionWrapper",
                )
                old_b = bytes.fromhex(op.old_instruction_hex)
                if op.new_instruction_hex:
                    new_b = bytes.fromhex(op.new_instruction_hex)
                elif wrap_va is not None:
                    new_b = struct.pack("<I", encode_arm64_branch(site_va, wrap_va))
                else:
                    raise ExecutionError(
                        f"FunctionWrapper {mod.modification_id!r} specifies neither "
                        "new_instruction_hex nor wrapper_va"
                    )
                a, i = self._apply_replace(
                    working_image,
                    site_off,
                    old_b,
                    new_b,
                    owner,
                    f"{tag}:entry",
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )
                applied.extend(a)
                idempotent.extend(i)
                return applied, idempotent
            except Exception:
                working_image[:] = snap
                raise

        # 10. StructureFieldModification (StructureTransform)
        if isinstance(op, StructureFieldModification):
            if step.resolved_target is None:
                raise ExecutionError(
                    f"StructureFieldModification {mod.modification_id!r} has no resolved target"
                )
            off = step.resolved_target.offset
            sz = step.resolved_target.size
            if sz <= 0 or off < 0 or off + sz > len(working_image):
                raise ExecutionError(
                    f"StructureFieldModification {mod.modification_id!r} field "
                    f"[{off:#x}, {off + sz:#x}) out of image bounds ({len(working_image):#x})"
                )

            if op.transform_action == "add_delta":
                if not op.old_hex and op.expected_old_int is None:
                    raise ExecutionError(
                        f"StructureFieldModification {mod.modification_id!r} add_delta requires "
                        "old_hex or expected_old_int preimage"
                    )
                if op.old_hex:
                    old_b = bytes.fromhex(op.old_hex)
                    if len(old_b) != sz:
                        raise ExecutionError(
                            f"StructureFieldModification {mod.modification_id!r} old_hex length "
                            f"{len(old_b)} != field size {sz}"
                        )
                    expected_val = int.from_bytes(old_b, "little")
                    if op.expected_old_int is not None and expected_val != op.expected_old_int:
                        raise ExecutionError(
                            f"StructureFieldModification {mod.modification_id!r} old_hex value "
                            f"{expected_val} != expected_old_int {op.expected_old_int}"
                        )
                else:
                    assert op.expected_old_int is not None
                    if op.expected_old_int < 0 or op.expected_old_int >= (1 << (sz * 8)):
                        raise ExecutionError(
                            f"StructureFieldModification {mod.modification_id!r} "
                            f"expected_old_int {op.expected_old_int} out of {sz}-byte range"
                        )
                    expected_val = op.expected_old_int
                    old_b = expected_val.to_bytes(sz, "little")
                new_val = expected_val + op.delta
                if new_val < 0 or new_val >= (1 << (sz * 8)):
                    raise ExecutionError(
                        f"StructureFieldModification {mod.modification_id!r} add_delta result "
                        f"{new_val} out of {sz}-byte unsigned range"
                    )
                new_b = new_val.to_bytes(sz, "little")
                return self._apply_replace(
                    working_image,
                    off,
                    old_b,
                    new_b,
                    owner,
                    tag,
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )

            if op.transform_action == "restore_stock":
                if context.stock_image is None:
                    raise ExecutionError(
                        f"StructureFieldModification {mod.modification_id!r} restore_stock "
                        "requires context.stock_image"
                    )
                if off + sz > len(context.stock_image):
                    raise ExecutionError(
                        f"StructureFieldModification {mod.modification_id!r} restore_stock "
                        f"range [{off:#x}, {off + sz:#x}) out of stock_image bounds"
                    )
                stock_b = bytes(context.stock_image[off : off + sz])
                if op.new_hex and bytes.fromhex(op.new_hex) != stock_b:
                    raise ExecutionError(
                        f"StructureFieldModification {mod.modification_id!r} declared new_hex "
                        "does not match context.stock_image bytes"
                    )
                if op.old_hex:
                    old_b = bytes.fromhex(op.old_hex)
                elif op.expected_old_int is not None:
                    old_b = op.expected_old_int.to_bytes(sz, "little")
                else:
                    old_b = bytes(working_image[off : off + sz])
                return self._apply_replace(
                    working_image,
                    off,
                    old_b,
                    stock_b,
                    owner,
                    tag,
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )

            if op.transform_action == "replace":
                if not op.old_hex or not op.new_hex:
                    raise ExecutionError(
                        f"StructureFieldModification {mod.modification_id!r} replace requires "
                        "old_hex and new_hex"
                    )
                return self._apply_replace(
                    working_image,
                    off,
                    bytes.fromhex(op.old_hex),
                    bytes.fromhex(op.new_hex),
                    owner,
                    tag,
                    prov,
                    allow_idempotent=allow_idem,
                    baseline_image=baseline_image,
                )

            raise ExecutionError(
                f"StructureFieldModification {mod.modification_id!r} unsupported "
                f"transform_action {op.transform_action!r}"
            )

        # 11. DataReplacement & 12. ResourceReplacement
        if isinstance(op, (DataReplacement, ResourceReplacement)):
            return self._exec_data_or_resource_replace(
                op,
                step,
                prov,
                working_image,
                owner,
                tag,
                baseline_image,
            )

        # 13. ResourceReferenceModification
        if isinstance(op, ResourceReferenceModification):
            if step.resolved_target is None:
                raise ExecutionError(
                    f"ResourceReferenceModification {mod.modification_id!r} has no resolved target"
                )
            off = step.resolved_target.offset
            sz = step.resolved_target.size
            if op.old_hex and op.new_hex:
                old_b = bytes.fromhex(op.old_hex)
                new_b = bytes.fromhex(op.new_hex)
            elif op.encoding_kind in ("word32", "table_index"):
                width = 4 if op.encoding_kind == "word32" else max(1, sz)
                old_b = (
                    bytes.fromhex(op.old_hex)
                    if op.old_hex
                    else op.old_id.to_bytes(width, "little")
                )
                new_b = (
                    bytes.fromhex(op.new_hex)
                    if op.new_hex
                    else op.new_id.to_bytes(width, "little")
                )
            elif op.encoding_kind in ("cmp-imm12", "imm12"):
                if not op.old_hex:
                    raise ExecutionError(
                        f"ResourceReferenceModification {mod.modification_id!r} "
                        f"encoding_kind={op.encoding_kind!r} requires explicit old_hex preimage"
                    )
                old_b = bytes.fromhex(op.old_hex)
                if len(old_b) != 4:
                    raise ExecutionError(
                        f"ResourceReferenceModification {mod.modification_id!r} imm12 word must be 4 B"
                    )
                old_word = struct.unpack("<I", old_b)[0]
                if ((old_word >> 10) & 0xFFF) != op.old_id:
                    raise ExecutionError(
                        f"ResourceReferenceModification {mod.modification_id!r} old_hex imm12 "
                        f"{(old_word >> 10) & 0xFFF:#x} != old_id {op.old_id:#x}"
                    )
                if not (0 <= op.new_id <= 0xFFF):
                    raise ExecutionError(
                        f"ResourceReferenceModification {mod.modification_id!r} new_id "
                        f"{op.new_id:#x} exceeds 12-bit imm12"
                    )
                if op.new_hex:
                    new_b = bytes.fromhex(op.new_hex)
                else:
                    new_word = (old_word & ~_IMM12_MASK) | (op.new_id << 10)
                    new_b = struct.pack("<I", new_word)
            else:
                raise ExecutionError(
                    f"ResourceReferenceModification {mod.modification_id!r} unsupported "
                    f"encoding_kind {op.encoding_kind!r}"
                )
            return self._apply_replace(
                working_image,
                off,
                old_b,
                new_b,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 14. RelativeBranchModification (BranchRelocation)
        if isinstance(op, RelativeBranchModification):
            off, source_va = self._resolve_target_offset_and_va(
                step,
                context,
                fallback_va=op.source_va,
                op_name="RelativeBranchModification",
            )
            if op.old_hex:
                old_bytes = bytes.fromhex(op.old_hex)
            elif op.instruction_kind in ("b", "bl"):
                old_word = encode_arm64_branch(
                    source_va, op.old_target_va, link=(op.instruction_kind == "bl")
                )
                old_bytes = struct.pack("<I", old_word)
            else:
                raise ExecutionError(
                    f"RelativeBranchModification {mod.modification_id!r} with "
                    f"instruction_kind={op.instruction_kind!r} requires explicit old_hex"
                )

            if op.new_hex:
                new_bytes = bytes.fromhex(op.new_hex)
            elif op.instruction_kind in ("b", "bl"):
                orig_word = struct.unpack("<I", old_bytes)[0]
                if (orig_word & 0xFC000000) in (0x14000000, 0x94000000):
                    new_word = reencode_arm64_branch(orig_word, source_va, op.new_target_va)
                else:
                    new_word = encode_arm64_branch(
                        source_va, op.new_target_va, link=(op.instruction_kind == "bl")
                    )
                new_bytes = struct.pack("<I", new_word)
            else:
                raise ExecutionError(
                    f"RelativeBranchModification {mod.modification_id!r} with "
                    f"instruction_kind={op.instruction_kind!r} requires explicit new_hex"
                )
            return self._apply_replace(
                working_image,
                off,
                old_bytes,
                new_bytes,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 15. CodeRelocation
        if isinstance(op, CodeRelocation):
            _va, applied, idem = self._write_zero_code_slot(
                working_image,
                context,
                op.code_bytes,
                step.allocation,
                op.new_base_va,
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
                mod_id=mod.modification_id,
                op_name="CodeRelocation",
            )
            return applied, idem

        # 16. CompositeModification (CompositeOperation)
        if isinstance(op, CompositeModification):
            snap = bytes(working_image)
            all_applied: list[Write] = []
            all_idem: list[Write] = []
            try:
                for idx, sub in enumerate(op.operations):
                    sub_prov = WriteProvenance(
                        feature_id=prov.feature_id,
                        modification_id=prov.modification_id,
                        operation_id=f"{prov.operation_id}#{idx}:{sub.kind.value}",
                        source_revision=prov.source_revision,
                        evidence_ids=prov.evidence_ids,
                    )
                    a, i = self._exec_op(
                        sub, step, sub_prov, working_image, context, baseline_image
                    )
                    all_applied.extend(a)
                    all_idem.extend(i)
            except Exception:
                working_image[:] = snap
                raise
            return all_applied, all_idem

        # 17. ConditionalModification
        if isinstance(op, ConditionalModification):
            if not op.condition_met:
                return [], []
            sub_prov = WriteProvenance(
                feature_id=prov.feature_id,
                modification_id=prov.modification_id,
                operation_id=f"{prov.operation_id}:if({op.condition_expr}):{op.inner_operation.kind.value}",
                source_revision=prov.source_revision,
                evidence_ids=prov.evidence_ids,
            )
            return self._exec_op(
                op.inner_operation,
                step,
                sub_prov,
                working_image,
                context,
                baseline_image,
            )

        # 18. FirmwareIdentityModification (IdentityUpdate)
        if isinstance(op, FirmwareIdentityModification):
            return self._exec_identity(op, prov, working_image, context)

        # 19. TableTransform
        if isinstance(op, TableTransform):
            if step.resolved_target is None:
                raise ExecutionError(
                    f"TableTransform {mod.modification_id!r} has no resolved target"
                )
            if not op.old_hex or not op.new_hex:
                raise ExecutionError(
                    f"TableTransform {mod.modification_id!r} requires old_hex and new_hex"
                )
            return self._apply_replace(
                working_image,
                step.resolved_target.offset,
                bytes.fromhex(op.old_hex),
                bytes.fromhex(op.new_hex),
                owner,
                tag,
                prov,
                allow_idempotent=allow_idem,
                baseline_image=baseline_image,
            )

        # 20. ResourceAppend
        if isinstance(op, ResourceAppend):
            data = op.data_bytes
            if not data:
                raise ExecutionError(
                    f"ResourceAppend {mod.modification_id!r} has empty data_hex"
                )
            if op.expected_base_length is not None:
                if op.target_offset is None and len(working_image) != op.expected_base_length:
                    raise ExecutionError(
                        f"ResourceAppend {op.resource_id!r} expected working_image length "
                        f"{op.expected_base_length}, got {len(working_image)}"
                    )
                if len(working_image) < op.expected_base_length:
                    raise ExecutionError(
                        f"ResourceAppend {op.resource_id!r} working_image length "
                        f"{len(working_image)} < expected_base_length {op.expected_base_length}"
                    )
            if op.target_offset is not None:
                off = op.target_offset
            else:
                cur_len = len(working_image)
                align = max(1, op.alignment)
                off = ((cur_len + align - 1) // align) * align
            if off < 0:
                raise ExecutionError(f"ResourceAppend {op.resource_id!r} negative offset {off}")
            if off < len(working_image):
                region = bytes(working_image[off : min(off + len(data), len(working_image))])
                if any(region):
                    raise ExecutionError(
                        f"ResourceAppend {op.resource_id!r} target {off:#x} is non-zero"
                    )
                if off + len(data) > len(working_image):
                    working_image.extend(b"\x00" * (off + len(data) - len(working_image)))
                working_image[off : off + len(data)] = data
            else:
                if off > len(working_image):
                    working_image.extend(b"\x00" * (off - len(working_image)))
                working_image.extend(data)
            w = Write(
                offset=off,
                old=b"",
                new=data,
                owner=owner,
                tag=tag,
                provenance=prov,
            )
            return [w], []

        raise ExecutionError(f"unsupported operation type: {type(op).__name__}")

    def _exec_identity(
        self,
        op: FirmwareIdentityModification,
        prov: WriteProvenance,
        working_image: bytearray,
        context: BuildContext,
    ) -> tuple[list[Write], list[Write]]:
        kb = context.knowledge
        profile = context.profile
        ver = op.firmware_version
        if len(ver) != 8 or ver[2] != "." or not ver.isascii():
            raise ExecutionError(
                f"FirmwareIdentityModification requires 8-char ASCII version VV.VV.xx, got {ver!r}"
            )

        layout = kb.identity_layout()
        if not isinstance(layout, dict) or not layout:
            raise ExecutionError(
                f"profile {profile.profile_id!r} defines no identity_layout in FKB"
            )
        symbols_map = layout.get("symbols")
        if not isinstance(symbols_map, dict):
            raise ExecutionError(
                f"profile {profile.profile_id!r} identity_layout missing 'symbols' mapping"
            )

        def _resolve_role(role: str) -> tuple[str, int, int, str | None]:
            sym_id_raw = symbols_map.get(role)
            if not sym_id_raw:
                raise ExecutionError(
                    f"identity_layout.symbols missing required role {role!r} "
                    f"for profile {profile.profile_id!r}"
                )
            sym_id = str(sym_id_raw)
            try:
                sym = kb.symbols.get(sym_id)
                sa = sym.require_verified_address(profile.profile_id)
            except (KeyError, ValueError) as exc:
                raise ExecutionError(
                    f"identity role {role!r} ({sym_id!r}) unresolvable for profile "
                    f"{profile.profile_id!r}: {exc}"
                ) from exc
            off = profile.to_file_offset(sa.address)
            if off < 0 or off + sa.size > len(working_image):
                raise ExecutionError(
                    f"identity symbol {sym_id!r} [{off:#x}, {off + sa.size:#x}) "
                    f"out of image bounds ({len(working_image):#x})"
                )
            return sym_id, off, sa.size, sa.expected_bytes_hex

        # Resolve tail banner metadata when needed
        tail_banner_len: int | None = None
        tail_banner_prefix: str | None = None
        if op.stamp_tail_banner or "tail_banner" in op.expected_preimages:
            tail_banner_len = _parse_layout_int(layout.get("tail_banner_len"), "tail_banner_len")
            if tail_banner_len <= 0:
                raise ExecutionError(
                    f"identity_layout.tail_banner_len must be positive, got {tail_banner_len}"
                )
            raw_prefix = layout.get("tail_banner_prefix")
            if not isinstance(raw_prefix, str) or not raw_prefix or not raw_prefix.isascii():
                raise ExecutionError(
                    f"identity_layout.tail_banner_prefix must be non-empty ASCII, got {raw_prefix!r}"
                )
            tail_banner_prefix = raw_prefix
            if len(working_image) < tail_banner_len:
                raise ExecutionError(
                    f"image length {len(working_image):#x} shorter than "
                    f"tail_banner_len {tail_banner_len}"
                )

        # 1. Verify CRC16 neighborhood preimage strictly when enabled
        if op.guard_crc16_neighborhood:
            crc_sym_id, crc_off, crc_sz, crc_expected_hex = _resolve_role("crc16_neighborhood")
            exp_hex = (
                op.expected_preimages.get(crc_sym_id)
                or op.expected_preimages.get("crc16_neighborhood")
                or crc_expected_hex
            )
            if not exp_hex:
                raise ExecutionError(
                    f"CRC16 neighborhood symbol {crc_sym_id!r} lacks expected preimage"
                )
            expected_crc = bytes.fromhex(exp_hex)
            if len(expected_crc) != crc_sz:
                raise ExecutionError(
                    f"CRC16 neighborhood expected preimage length {len(expected_crc)} != {crc_sz}"
                )
            actual_crc = bytes(working_image[crc_off : crc_off + crc_sz])
            if actual_crc != expected_crc:
                raise PreimageError(
                    f"CRC16 neighborhood drifted at {crc_off:#x} ({crc_sym_id}): "
                    f"expected {expected_crc.hex()} got {actual_crc.hex()}"
                )

        # 2. Verify ALL declared expected_preimages before mutating any byte
        for key, exp_hex in op.expected_preimages.items():
            expected_b = bytes.fromhex(exp_hex)
            if key == "tail_banner":
                assert tail_banner_len is not None
                t_off = len(working_image) - tail_banner_len
                if len(expected_b) != tail_banner_len:
                    raise ExecutionError(
                        f"expected_preimages['tail_banner'] length {len(expected_b)} "
                        f"!= tail_banner_len {tail_banner_len}"
                    )
                actual_b = bytes(working_image[t_off : t_off + tail_banner_len])
                if actual_b != expected_b:
                    raise PreimageError(
                        f"identity tail_banner preimage mismatch at {t_off:#x}: "
                        f"expected {expected_b.hex()} got {actual_b.hex()}"
                    )
                continue

            if key in symbols_map:
                sym_id, off, sz, _ = _resolve_role(key)
            else:
                try:
                    sym = kb.symbols.get(key)
                    sa = sym.require_verified_address(profile.profile_id)
                except (KeyError, ValueError) as exc:
                    raise ExecutionError(
                        f"expected_preimages references unknown/unverified symbol {key!r}: {exc}"
                    ) from exc
                sym_id = key
                off = profile.to_file_offset(sa.address)
                sz = sa.size
                if off < 0 or off + sz > len(working_image):
                    raise ExecutionError(
                        f"expected_preimages symbol {sym_id!r} [{off:#x}, {off + sz:#x}) "
                        f"out of image bounds ({len(working_image):#x})"
                    )
            if len(expected_b) != sz:
                raise ExecutionError(
                    f"expected_preimages[{key!r}] length {len(expected_b)} != symbol size {sz}"
                )
            actual_b = bytes(working_image[off : off + sz])
            if actual_b != expected_b:
                raise PreimageError(
                    f"identity preimage mismatch at {off:#x} ({sym_id}): "
                    f"expected {expected_b.hex()} got {actual_b.hex()}"
                )

        # 3. Resolve all writable sites upfront so missing/OOB fails BEFORE any write
        pub_sym_id, pub_off, pub_sz, _ = _resolve_role("public_version")
        rt_sym_id, rt_off, rt_sz, _ = _resolve_role("runtime")
        tr_sym_id, tr_off, tr_sz, _ = _resolve_role("trailer")

        pub_bytes = encode_pub_ver_words(ver[:5])
        if len(pub_bytes) != pub_sz:
            raise ExecutionError(
                f"public_version payload length {len(pub_bytes)} != FKB size {pub_sz} ({pub_sym_id})"
            )
        ident_bytes = ver.encode("ascii") + b"\x00"
        if len(ident_bytes) != rt_sz:
            raise ExecutionError(
                f"runtime identity payload length {len(ident_bytes)} != FKB size {rt_sz} ({rt_sym_id})"
            )
        if len(ident_bytes) != tr_sz:
            raise ExecutionError(
                f"trailer identity payload length {len(ident_bytes)} != FKB size {tr_sz} ({tr_sym_id})"
            )

        banner_bytes: bytes | None = None
        if op.stamp_tail_banner:
            assert tail_banner_prefix is not None and tail_banner_len is not None
            banner_bytes = tail_banner_prefix.encode("ascii") + ver.encode("ascii") + b"\x00"
            if len(banner_bytes) != tail_banner_len:
                raise ExecutionError(
                    f"encoded tail banner length {len(banner_bytes)} != "
                    f"identity_layout.tail_banner_len {tail_banner_len}"
                )

        bid_info: tuple[str, int, int, int] | None = None
        if op.compute_build_id_last:
            bid_sym_id, bid_off, bid_sz, _ = _resolve_role("build_id")
            if bid_sz != 4:
                raise ExecutionError(
                    f"build_id symbol {bid_sym_id!r} size must be 4, got {bid_sz}"
                )
            bid_flag = _parse_layout_int(layout.get("build_id_flag"), "build_id_flag")
            bid_info = (bid_sym_id, bid_off, bid_sz, bid_flag)

        # 4. Apply all identity writes transactionally, computing Build ID last
        snap = bytes(working_image)
        applied: list[Write] = []
        try:
            def _stamp(off: int, new_bytes: bytes, sub_tag: str) -> None:
                old_b = bytes(working_image[off : off + len(new_bytes)])
                working_image[off : off + len(new_bytes)] = new_bytes
                applied.append(
                    Write(
                        offset=off,
                        old=old_b,
                        new=new_bytes,
                        owner=prov.feature_id,
                        tag=sub_tag,
                        provenance=WriteProvenance(
                            feature_id=prov.feature_id,
                            modification_id=prov.modification_id,
                            operation_id=f"{prov.operation_id}:{sub_tag}",
                            source_revision=prov.source_revision,
                            evidence_ids=prov.evidence_ids,
                        ),
                    )
                )

            _stamp(pub_off, pub_bytes, "identity:pub_ver")
            _stamp(rt_off, ident_bytes, "identity:runtime")
            _stamp(tr_off, ident_bytes, "identity:trailer")

            if banner_bytes is not None and tail_banner_len is not None:
                _stamp(len(working_image) - tail_banner_len, banner_bytes, "identity:tail_banner")

            if bid_info is not None:
                _bid_sym_id, bid_off, _bid_sz, bid_flag = bid_info
                bid = compute_build_id(
                    working_image, build_id_offset=bid_off, flag=bid_flag
                )
                _stamp(bid_off, struct.pack("<I", bid), "identity:build_id")
        except Exception:
            working_image[:] = snap
            raise

        return applied, []
