"""Standard OperationExecutor translating PlannedSteps into audited Writes (Spec 9.2)."""

from __future__ import annotations

import struct
from pathlib import Path

from ..core.artifacts import Address, AddressSpace
from ..core.context import BuildContext
from ..core.ids import compute_build_id, sha256_bytes
from ..modification.operations import (
    BranchRelocation,
    ByteReplace,
    CodeInjection,
    CompositeOperation,
    DataReplace,
    HookInstall,
    IdentityUpdate,
    InstructionPatch,
    OperationSpec,
    ResourceAppend,
    StructureTransform,
    TableTransform,
)
from ..planner.build_plan import PlannedStep
from .linker import encode_arm64_branch, encode_pub_ver_words
from .writeset import PreimageError, Write, WriteProvenance


class ExecutionError(RuntimeError):
    """Raised when executing a PlannedStep fails preimage, bounds, or post-check assertions."""


class OperationExecutor:
    """Executes standardized OperationSpecs against a working image bytearray."""

    def execute_step(
        self,
        step: PlannedStep,
        working_image: bytearray,
        context: BuildContext,
    ) -> tuple[list[Write], list[Write]]:
        """Execute `step` on `working_image`.

        Returns `(applied_writes, idempotent_writes)`.
        """
        mod = step.modification
        prov = WriteProvenance(
            feature_id=mod.feature_id,
            modification_id=mod.modification_id,
            operation_id=f"{mod.modification_id}:{mod.operation.kind.value}",
            source_revision=mod.provenance.source_revision,
            evidence_ids=mod.provenance.evidence_ids,
        )
        return self._exec_op(
            op=mod.operation,
            step=step,
            prov=prov,
            working_image=working_image,
            context=context,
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
    ) -> tuple[list[Write], list[Write]]:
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
        if cur == new_bytes:
            return [], [w]
        if cur != old_bytes:
            raise PreimageError(
                f"preimage mismatch at {offset:#x} ({prov.modification_id}): "
                f"expected {old_bytes.hex()[:32]} got {cur.hex()[:32]}"
            )
        working_image[offset : offset + len(new_bytes)] = new_bytes
        if bytes(working_image[offset : offset + len(new_bytes)]) != new_bytes:
            raise ExecutionError(f"post-write check failed at {offset:#x}")
        return [w], []

    def _exec_op(
        self,
        op: OperationSpec,
        step: PlannedStep,
        prov: WriteProvenance,
        working_image: bytearray,
        context: BuildContext,
    ) -> tuple[list[Write], list[Write]]:
        mod = step.modification
        owner = mod.feature_id
        tag = mod.tag or mod.modification_id
        profile = context.profile

        if isinstance(op, ByteReplace):
            if step.resolved_target is None:
                raise ExecutionError(f"ByteReplace {mod.modification_id!r} has no resolved target")
            return self._apply_replace(
                working_image,
                step.resolved_target.offset,
                op.old_bytes,
                op.new_bytes,
                owner,
                tag,
                prov,
            )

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
            )

        if isinstance(op, BranchRelocation):
            off = profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, op.source_va))
            new_word = encode_arm64_branch(
                op.source_va, op.new_target_va, link=(op.branch_mnemonic == "bl")
            )
            new_bytes = struct.pack("<I", new_word)
            if op.old_instruction_hex:
                old_bytes = bytes.fromhex(op.old_instruction_hex)
            else:
                old_word = encode_arm64_branch(
                    op.source_va, op.old_target_va, link=(op.branch_mnemonic == "bl")
                )
                old_bytes = struct.pack("<I", old_word)
            return self._apply_replace(working_image, off, old_bytes, new_bytes, owner, tag, prov)

        if isinstance(op, CodeInjection):
            if step.allocation is None:
                raise ExecutionError(
                    f"CodeInjection {mod.modification_id!r} lacks CodeAllocator allocation"
                )
            code = op.code_bytes
            if len(code) > step.allocation.size:
                raise ExecutionError(
                    f"CodeInjection {mod.modification_id!r} size {len(code)} exceeds "
                    f"allocated slot {step.allocation.size}"
                )
            file_off = profile.to_file_offset(
                Address(step.allocation.address_space, step.allocation.start)
            )
            pre = b"\x00" * len(code)
            return self._apply_replace(working_image, file_off, pre, code, owner, tag, prov)

        if isinstance(op, HookInstall):
            applied: list[Write] = []
            idempotent: list[Write] = []
            tramp_va = op.trampoline_va
            if op.trampoline_code_hex:
                if step.allocation is None:
                    raise ExecutionError(
                        f"HookInstall {mod.modification_id!r} with trampoline lacks allocation"
                    )
                tbytes = bytes.fromhex(op.trampoline_code_hex)
                t_off = profile.to_file_offset(
                    Address(step.allocation.address_space, step.allocation.start)
                )
                a, i = self._apply_replace(
                    working_image,
                    t_off,
                    b"\x00" * len(tbytes),
                    tbytes,
                    owner,
                    f"{tag}:trampoline",
                    prov,
                )
                applied.extend(a)
                idempotent.extend(i)
                tramp_va = step.allocation.start

            if step.resolved_target is not None:
                site_off = step.resolved_target.offset
                site_va = profile.to_main_va(
                    Address(step.resolved_target.address_space, site_off)
                )
                if op.new_instruction_hex:
                    new_b = bytes.fromhex(op.new_instruction_hex)
                elif tramp_va is not None:
                    new_b = struct.pack("<I", encode_arm64_branch(site_va, tramp_va))
                elif op.mode == "CHAIN":
                    # Non-head chain participant (head modification owns the site branch)
                    return applied, idempotent
                else:
                    raise ExecutionError(
                        f"HookInstall {mod.modification_id!r} specifies neither new_instruction_hex nor trampoline"
                    )
                old_b = (
                    bytes.fromhex(op.old_instruction_hex)
                    if op.old_instruction_hex
                    else bytes(working_image[site_off : site_off + len(new_b)])
                )
                a, i = self._apply_replace(
                    working_image, site_off, old_b, new_b, owner, f"{tag}:hook", prov
                )
                applied.extend(a)
                idempotent.extend(i)
            return applied, idempotent

        if isinstance(op, DataReplace):
            if step.resolved_target is None:
                raise ExecutionError(f"DataReplace {mod.modification_id!r} has no resolved target")
            off = step.resolved_target.offset
            if op.new_hex:
                new_b = bytes.fromhex(op.new_hex)
            elif op.payload_path:
                raw = Path(op.payload_path).read_bytes()
                new_b = raw[op.header_offset : op.header_offset + op.size]
            else:
                raise ExecutionError(f"DataReplace {mod.modification_id!r} has no payload bytes or path")
            if len(new_b) != op.size:
                raise ExecutionError(
                    f"DataReplace {op.payload_id!r} size {len(new_b)} != declared {op.size}"
                )
            if op.new_sha256 and sha256_bytes(new_b).lower() != op.new_sha256.lower():
                raise ExecutionError(
                    f"DataReplace {op.payload_id!r} payload sha256 mismatch"
                )
            cur = bytes(working_image[off : off + op.size])
            if op.old_hex:
                old_b = bytes.fromhex(op.old_hex)
            else:
                if op.old_sha256 and sha256_bytes(cur).lower() != op.old_sha256.lower():
                    raise PreimageError(
                        f"DataReplace {op.payload_id!r} preimage sha256 mismatch at {off:#x}"
                    )
                old_b = cur
            return self._apply_replace(working_image, off, old_b, new_b, owner, tag, prov)

        if isinstance(op, StructureTransform):
            if step.resolved_target is None:
                raise ExecutionError(
                    f"StructureTransform {mod.modification_id!r} has no resolved target"
                )
            off = step.resolved_target.offset
            if op.transform_action == "add_delta":
                sz = step.resolved_target.size
                cur = bytes(working_image[off : off + sz])
                val = int.from_bytes(cur, "little")
                new_b = (val + op.delta).to_bytes(sz, "little")
                return self._apply_replace(working_image, off, cur, new_b, owner, tag, prov)
            if not op.old_hex or not op.new_hex:
                raise ExecutionError(
                    f"StructureTransform {mod.modification_id!r} requires old_hex and new_hex"
                )
            return self._apply_replace(
                working_image,
                off,
                bytes.fromhex(op.old_hex),
                bytes.fromhex(op.new_hex),
                owner,
                tag,
                prov,
            )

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
            )

        if isinstance(op, ResourceAppend):
            data = op.data_bytes
            if op.target_offset is not None:
                off = op.target_offset
            else:
                cur_len = len(working_image)
                align = max(1, op.alignment)
                off = ((cur_len + align - 1) // align) * align
            if off < len(working_image):
                region = bytes(working_image[off : off + len(data)])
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

        if isinstance(op, IdentityUpdate):
            return self._exec_identity(op, prov, working_image, context)

        if isinstance(op, CompositeOperation):
            # Atomic execution: snapshot and rollback on any sub-op failure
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
                    a, i = self._exec_op(sub, step, sub_prov, working_image, context)
                    all_applied.extend(a)
                    all_idem.extend(i)
            except Exception:
                working_image[:] = snap
                raise
            return all_applied, all_idem

        raise ExecutionError(f"unsupported operation type: {type(op).__name__}")

    def _exec_identity(
        self,
        op: IdentityUpdate,
        prov: WriteProvenance,
        working_image: bytearray,
        context: BuildContext,
    ) -> tuple[list[Write], list[Write]]:
        kb = context.knowledge
        profile = context.profile
        ver = op.firmware_version
        if len(ver) != 8 or ver[2] != ".":
            raise ExecutionError(f"IdentityUpdate requires 8-char version VV.VV.xx, got {ver!r}")

        applied: list[Write] = []

        # Guard CRC16 neighborhood if symbol exists and fits in image
        if op.guard_crc16_neighborhood and "identity.crc16_neighborhood" in kb.symbols:
            sym = kb.symbols.get("identity.crc16_neighborhood")
            sa = sym.address_for(profile.profile_id)
            if sa is not None:
                crc_off = profile.to_file_offset(sa.address)
                if crc_off + 4 <= len(working_image) and sa.expected_bytes_hex:
                    expected = bytes.fromhex(sa.expected_bytes_hex)
                    actual = bytes(working_image[crc_off : crc_off + 4])
                    if actual != expected:
                        raise ExecutionError(
                            f"CRC16 neighborhood drifted at {crc_off:#x}: "
                            f"expected {expected.hex()} got {actual.hex()}"
                        )

        ident_bytes = ver.encode("ascii") + b"\x00"

        def _stamp_sym(sym_id: str, new_bytes: bytes, sub_tag: str) -> None:
            if sym_id not in kb.symbols:
                return
            sa = kb.symbols.get(sym_id).address_for(profile.profile_id)
            if sa is None:
                return
            off = profile.to_file_offset(sa.address)
            if off + len(new_bytes) > len(working_image):
                return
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

        _stamp_sym("identity.public_version", encode_pub_ver_words(ver[:5]), "identity:pub_ver")
        _stamp_sym("identity.runtime", ident_bytes, "identity:runtime")
        _stamp_sym("identity.trailer", ident_bytes, "identity:trailer")

        if op.stamp_tail_banner and len(working_image) >= 13:
            banner = b"Ver." + ver.encode("ascii") + b"\x00"
            off = len(working_image) - 13
            old_b = bytes(working_image[off:])
            working_image[off:] = banner
            applied.append(
                Write(
                    offset=off,
                    old=old_b,
                    new=banner,
                    owner=prov.feature_id,
                    tag="identity:tail_banner",
                    provenance=WriteProvenance(
                        feature_id=prov.feature_id,
                        modification_id=prov.modification_id,
                        operation_id=f"{prov.operation_id}:tail_banner",
                        source_revision=prov.source_revision,
                        evidence_ids=prov.evidence_ids,
                    ),
                )
            )

        if op.stamp_build_id and "identity.build_id" in kb.symbols:
            sa = kb.symbols.get("identity.build_id").address_for(profile.profile_id)
            if sa is not None:
                bid_off = profile.to_file_offset(sa.address)
                if bid_off + 4 <= len(working_image):
                    old_b = bytes(working_image[bid_off : bid_off + 4])
                    bid = compute_build_id(working_image, build_id_offset=bid_off)
                    new_b = struct.pack("<I", bid)
                    working_image[bid_off : bid_off + 4] = new_b
                    applied.append(
                        Write(
                            offset=bid_off,
                            old=old_b,
                            new=new_b,
                            owner=prov.feature_id,
                            tag="identity:build_id",
                            provenance=WriteProvenance(
                                feature_id=prov.feature_id,
                                modification_id=prov.modification_id,
                                operation_id=f"{prov.operation_id}:build_id",
                                source_revision=prov.source_revision,
                                evidence_ids=prov.evidence_ids,
                            ),
                        )
                    )

        return applied, []
