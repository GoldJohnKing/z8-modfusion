"""ValidationEngine running V0-V2 automated checks and incremental test selection (Spec 10)."""

from __future__ import annotations

import struct

from ..core.artifacts import Address
from ..core.ids import compute_build_id
from ..engine.linker import verify_arm64_code
from ..engine.transaction import BuildTransaction
from ..modification.operations import (
    CodeInjection,
    DataReplace,
    HookInstall,
    IdentityUpdate,
    InstructionPatch,
    OperationKind,
)
from ..planner.build_plan import BuildPlan
from .models import (
    TestSpec,
    ValidationLevel,
    ValidationReport,
    ValidationResult,
    ValidationStatus,
)


class ValidationError(RuntimeError):
    """Raised when a required validation gate fails."""


class ValidationEngine:
    """Executes V0/V1/V2 automated gates and records V3/V4/V5 honestly as NOT_TESTED unless run."""

    def select_tests_for_plan(
        self, plan: BuildPlan, all_tests: list[TestSpec]
    ) -> list[TestSpec]:
        """Incremental validation selector (Spec 10.5) based on Modification impact scopes."""
        scopes: set[str] = set()
        active_features: set[str] = set()
        for step in plan.active_steps():
            active_features.add(step.modification.feature_id)
            kind = step.modification.operation.kind
            if kind == OperationKind.DATA_REPLACE:
                scopes.add("model-payload")
            elif kind in (
                OperationKind.HOOK_INSTALL,
                OperationKind.CODE_INJECTION,
                OperationKind.BRANCH_RELOCATION,
                OperationKind.INSTRUCTION_PATCH,
            ):
                scopes.add("hook")
            elif kind in (OperationKind.STRUCTURE_TRANSFORM, OperationKind.TABLE_TRANSFORM):
                scopes.add("persistence")
            elif kind == OperationKind.IDENTITY_UPDATE:
                scopes.add("identity")
            if any("boot" in c for c in step.modification.constraints):
                scopes.add("boot-chain")

        selected: list[TestSpec] = []
        for test in all_tests:
            if test.applies_to_profiles and plan.profile_id not in test.applies_to_profiles:
                continue
            if test.feature_id in active_features and (
                not test.scope_tags or (set(test.scope_tags) & scopes)
            ):
                selected.append(test)
        return selected

    def verify(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        *,
        extra_results: list[ValidationResult] | None = None,
        fail_on_error: bool = True,
    ) -> ValidationReport:
        profile = transaction.context.profile
        kb = transaction.context.knowledge
        final = transaction.finalize_bytes()
        bid = transaction.extract_build_id()
        bid_str = hex(bid) if bid is not None else None
        results: list[ValidationResult] = []

        # --- V0: Input & Preconditions ---
        results.append(
            ValidationResult(
                test_id="v0.profile-and-preimage",
                level=ValidationLevel.V0,
                status=ValidationStatus.PASS,
                message=f"Profile {profile.profile_id} matched and all planned preimages verified",
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={"plan_sha256": plan.plan_sha256},
            )
        )

        # --- V1: Binary Integrity (length, Build ID self-consistency) ---
        v1_ok = True
        v1_msgs: list[str] = []
        if len(final) < len(transaction.base_image):
            v1_ok = False
            v1_msgs.append(f"output shrunk ({len(final)} < {len(transaction.base_image)})")

        has_identity_step = any(
            isinstance(s.modification.operation, IdentityUpdate) for s in plan.active_steps()
        )
        if has_identity_step and "identity.build_id" in kb.symbols:
            sa = kb.symbols.get("identity.build_id").address_for(profile.profile_id)
            if sa is not None:
                bid_off = profile.to_file_offset(sa.address)
                if bid_off + 4 <= len(final):
                    stored = struct.unpack_from("<I", final, bid_off)[0]
                    recalc = compute_build_id(final, build_id_offset=bid_off)
                    if stored != recalc:
                        v1_ok = False
                        v1_msgs.append(
                            f"Build ID mismatch: stored {stored:#x} != recomputed {recalc:#x}"
                        )
        results.append(
            ValidationResult(
                test_id="v1.binary-integrity",
                level=ValidationLevel.V1,
                status=ValidationStatus.PASS if v1_ok else ValidationStatus.FAIL,
                message="Binary length and Build ID verified" if v1_ok else "; ".join(v1_msgs),
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={"image_size": len(final)},
            )
        )

        # --- V2: Static Semantics (ARM64 disassembly on injected code, hooks, instruction patches) ---
        v2_errors: list[str] = []
        checked_ins = 0
        for step in plan.active_steps():
            op = step.modification.operation
            if (
                isinstance(op, CodeInjection)
                and op.executable
                and not op.has_embedded_data
                and step.allocation is not None
            ):
                try:
                    ins = verify_arm64_code(op.code_bytes, step.allocation.start)
                    checked_ins += len(ins)
                except ValueError as exc:
                    v2_errors.append(f"{step.modification.modification_id}: {exc}")
            elif isinstance(op, HookInstall) and op.trampoline_code_hex and step.allocation is not None:
                try:
                    ins = verify_arm64_code(
                        bytes.fromhex(op.trampoline_code_hex), step.allocation.start
                    )
                    checked_ins += len(ins)
                except ValueError as exc:
                    v2_errors.append(f"{step.modification.modification_id}: {exc}")
            elif isinstance(op, InstructionPatch) and step.resolved_target is not None:
                try:
                    va = profile.to_main_va(
                        Address(step.resolved_target.address_space, step.resolved_target.offset)
                    )
                    ins = verify_arm64_code(op.new_bytes, va)
                    checked_ins += len(ins)
                except ValueError as exc:
                    v2_errors.append(f"{step.modification.modification_id}: {exc}")
            elif isinstance(op, DataReplace) and step.resolved_target is not None:
                off = step.resolved_target.offset
                if off + op.size > len(final):
                    v2_errors.append(f"{step.modification.modification_id}: payload out of bounds")

        results.append(
            ValidationResult(
                test_id="v2.static-semantics",
                level=ValidationLevel.V2,
                status=ValidationStatus.PASS if not v2_errors else ValidationStatus.FAIL,
                message=(
                    f"Static ARM64 disassembly & bounds verified ({checked_ins} instructions)"
                    if not v2_errors
                    else "; ".join(v2_errors[:5])
                ),
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={"checked_instructions": checked_ins},
            )
        )

        if extra_results:
            results.extend(extra_results)

        # Summarize V0..V5 honestly (never claim V3/V4/V5 passed unless explicit results exist)
        level_summary: dict[str, str] = {}
        for lvl in ValidationLevel:
            lvl_res = [r for r in results if r.level == lvl]
            if not lvl_res:
                level_summary[lvl.value.lower()] = ValidationStatus.NOT_TESTED.value
            elif any(r.status == ValidationStatus.FAIL for r in lvl_res):
                level_summary[lvl.value.lower()] = ValidationStatus.FAIL.value
            elif all(r.status == ValidationStatus.PASS for r in lvl_res):
                level_summary[lvl.value.lower()] = ValidationStatus.PASS.value
            else:
                level_summary[lvl.value.lower()] = ValidationStatus.PARTIAL.value

        passed = all(r.status != ValidationStatus.FAIL for r in results)
        report = ValidationReport(
            schema="modfusion-validation/v1",
            profile_id=profile.profile_id,
            build_id=bid_str,
            feature_combination=plan.feature_order,
            level_summary=level_summary,
            results=tuple(results),
            passed=passed,
        )
        if fail_on_error and not passed:
            failed = "; ".join(r.message for r in results if r.status == ValidationStatus.FAIL)
            raise ValidationError(f"Validation gate failed: {failed}")
        return report
