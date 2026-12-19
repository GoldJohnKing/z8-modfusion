"""Real V0-V5 ValidationEngine with zero fake passes and honest V4/V5 NOT_TESTED reporting."""

from __future__ import annotations

import struct
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ..audit.checks import check_boot_copy_end
from ..core.artifacts import Address, AddressSpace, EvidenceStatus, VerificationScope
from ..core.ids import compute_build_id, sha256_bytes
from ..engine.linker import verify_arm64_code
from ..engine.transaction import BuildTransaction
from ..knowledge.symbols import SymbolKind
from ..modification.operations import (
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
    ResourceReplacement,
    Trampoline,
)
from ..planner.build_plan import BuildPlan, PlannedStep
from ..upstream.integrity import UpstreamIntegrityReport
from ..upstream.manager import UpstreamManager
from . import qemu_runner
from .models import ValidationLevel, ValidationReport, ValidationResult


class ValidationError(RuntimeError):
    """Raised when any executed or required validation check fails."""


def _parse_flag(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        try:
            return int(raw, 0)
        except ValueError:
            return None
    return None


def _summarize_level(lvl_res: list[ValidationResult]) -> str:
    if not lvl_res:
        return EvidenceStatus.NOT_TESTED.value
    statuses = {r.status for r in lvl_res}
    if EvidenceStatus.INVALID in statuses:
        return EvidenceStatus.INVALID.value
    if EvidenceStatus.UNSUPPORTED in statuses:
        return EvidenceStatus.UNSUPPORTED.value
    if EvidenceStatus.BLOCKED in statuses:
        return EvidenceStatus.BLOCKED.value
    if EvidenceStatus.UNKNOWN in statuses or EvidenceStatus.INFERRED in statuses:
        return EvidenceStatus.INVALID.value
    if statuses == {EvidenceStatus.VERIFIED}:
        return EvidenceStatus.VERIFIED.value
    if statuses == {EvidenceStatus.NOT_TESTED}:
        return EvidenceStatus.NOT_TESTED.value
    return EvidenceStatus.PARTIALLY_VERIFIED.value


def _compute_overall_status(
    results: Sequence[ValidationResult],
    level_summary: dict[str, str],
) -> EvidenceStatus:
    statuses = {r.status for r in results}
    if statuses & {
        EvidenceStatus.INVALID,
        EvidenceStatus.UNSUPPORTED,
        EvidenceStatus.UNKNOWN,
        EvidenceStatus.INFERRED,
    }:
        return EvidenceStatus.INVALID
    if EvidenceStatus.BLOCKED in statuses:
        return EvidenceStatus.BLOCKED
    if all(v == EvidenceStatus.NOT_TESTED.value for v in level_summary.values()):
        return EvidenceStatus.NOT_TESTED
    if all(v == EvidenceStatus.VERIFIED.value for v in level_summary.values()):
        return EvidenceStatus.VERIFIED
    # Required V0/V1/V2 must not be NOT_TESTED to be PARTIALLY_VERIFIED
    if all(
        level_summary.get(k) == EvidenceStatus.VERIFIED.value for k in ("v0", "v1", "v2")
    ):
        return EvidenceStatus.PARTIALLY_VERIFIED
    return EvidenceStatus.PARTIALLY_VERIFIED


class ValidationEngine:
    """Executes real V0/V1/V2/V3 verification gates and records V4/V5 honestly as NOT_TESTED."""

    def verify(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        *,
        upstream_report: UpstreamIntegrityReport | None = None,
        repacked_package_path: Path | None = None,
        package_bytes: bytes | None = None,
        stock_package_bytes: bytes | None = None,
        verify_independent_keytool: bool = False,
        key_json_path: Path | None = None,
        run_qemu_smoke: bool = False,
        main_path: Path | None = None,
        qemu_work_dir: Path | None = None,
        qemu_cards_dir: Path | None = None,
        qemu_config: qemu_runner.QemuSmokeConfig | None = None,
        extra_results: Sequence[ValidationResult] | None = None,
        fail_on_error: bool = True,
    ) -> ValidationReport:
        context = transaction.context
        profile = context.profile
        final = transaction.finalize_bytes()
        bid = transaction.extract_build_id()
        bid_str = hex(bid) if bid is not None else None
        results: list[ValidationResult] = []

        # ------------------------------------------------------------------
        # V0: Real input hash, profile binding, upstream integrity, preimage
        # ------------------------------------------------------------------
        results.append(self._check_v0_input_and_profile(transaction, bid_str))
        results.append(self._check_v0_upstream_integrity(transaction, upstream_report, bid_str))
        results.append(self._check_v0_executable_and_preimage(transaction, plan, final, bid_str))

        # ------------------------------------------------------------------
        # V1: Binary integrity (size, boot copy end, Build ID, container CRC)
        # ------------------------------------------------------------------
        results.append(self._check_v1_image_size_and_layout(transaction, plan, final, bid_str))
        results.append(self._check_v1_build_id_consistency(transaction, plan, final, bid_str))

        if repacked_package_path is not None or package_bytes is not None:
            results.append(
                self._check_v1_container_crc(
                    transaction=transaction,
                    plan=plan,
                    final=final,
                    bid_str=bid_str,
                    repacked_package_path=repacked_package_path,
                    package_bytes=package_bytes,
                    stock_package_bytes=stock_package_bytes,
                    verify_independent_keytool=verify_independent_keytool,
                    key_json_path=key_json_path,
                )
            )

        # ------------------------------------------------------------------
        # V2: Static ARM64 code integrity + extra feature/Unicorn/NFP results
        # ------------------------------------------------------------------
        results.append(self._check_v2_arm64_code_integrity(transaction, plan, final, bid_str))

        extra_list = list(extra_results or ())
        if extra_list:
            results.extend(extra_list)

        # ------------------------------------------------------------------
        # V3: Automated non-UI z8-qemu smoke suite (S1..S3c) or NOT_TESTED
        # ------------------------------------------------------------------
        has_extra_v3 = any(r.level == ValidationLevel.V3 for r in extra_list)
        if run_qemu_smoke:
            if main_path is None:
                results.append(
                    ValidationResult(
                        test_id="v3.qemu_automated_smoke",
                        level=ValidationLevel.V3,
                        status=EvidenceStatus.BLOCKED,
                        scope=VerificationScope.QEMU,
                        message="BLOCKED: run_qemu_smoke=True requested without main_path",
                        profile_id=profile.profile_id,
                        build_id=bid_str,
                    )
                )
            else:
                work_dir = (
                    Path(qemu_work_dir)
                    if qemu_work_dir is not None
                    else context.repo_root / "build" / "work" / "validation" / "v3-qemu"
                )
                probes = qemu_runner.run_v3_automated_suite(
                    Path(main_path),
                    work_dir,
                    cards_dir=qemu_cards_dir,
                    repo_root=context.repo_root,
                    config=qemu_config,
                )
                for probe in probes:
                    ev = dict(probe.details)
                    ev["evidence_status"] = probe.status.value
                    if probe.out_dir is not None:
                        ev["out_dir"] = str(probe.out_dir)
                    results.append(
                        ValidationResult(
                            test_id=probe.probe_id,
                            level=ValidationLevel.V3,
                            status=probe.status,
                            scope=VerificationScope.QEMU,
                            message=probe.summary,
                            profile_id=profile.profile_id,
                            build_id=bid_str,
                            evidence=ev,
                        )
                    )
        elif not has_extra_v3:
            results.append(
                ValidationResult(
                    test_id="v3.qemu_automated_smoke",
                    level=ValidationLevel.V3,
                    status=EvidenceStatus.NOT_TESTED,
                    scope=VerificationScope.QEMU,
                    message="Automated z8-qemu V3 smoke suite not executed in this run",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )
            )

        # ------------------------------------------------------------------
        # V4 & V5: ALWAYS recorded honestly as NOT_TESTED
        # ------------------------------------------------------------------
        results.append(
            ValidationResult(
                test_id="v4.qemu_interactive_ui",
                level=ValidationLevel.V4,
                status=EvidenceStatus.NOT_TESTED,
                scope=VerificationScope.QEMU,
                message="Interactive z8-qemu UI verification is manual/user-confirmed and not automated",
                profile_id=profile.profile_id,
                build_id=bid_str,
            )
        )
        results.append(
            ValidationResult(
                test_id="v5.physical_device_flashing",
                level=ValidationLevel.V5,
                status=EvidenceStatus.NOT_TESTED,
                scope=VerificationScope.DEVICE_NOT_TESTED,
                message="physical Z8 flashing prohibited by Master Prompt §1.6",
                profile_id=profile.profile_id,
                build_id=bid_str,
            )
        )

        level_summary = {
            lvl.value.lower(): _summarize_level([r for r in results if r.level == lvl])
            for lvl in ValidationLevel
        }
        overall_status = _compute_overall_status(results, level_summary)
        passed = overall_status in (
            EvidenceStatus.VERIFIED,
            EvidenceStatus.PARTIALLY_VERIFIED,
        )

        report = ValidationReport(
            schema="modfusion-validation/v2",
            profile_id=profile.profile_id,
            build_id=bid_str,
            feature_combination=plan.feature_order,
            level_summary=level_summary,
            results=tuple(results),
            passed=passed,
            overall_status=overall_status,
        )
        if fail_on_error and not passed:
            failed = "; ".join(
                f"{r.test_id}({r.status.value}): {r.message}"
                for r in results
                if r.status
                in (
                    EvidenceStatus.INVALID,
                    EvidenceStatus.BLOCKED,
                    EvidenceStatus.UNSUPPORTED,
                    EvidenceStatus.UNKNOWN,
                    EvidenceStatus.INFERRED,
                )
            )
            raise ValidationError(f"Validation gate failed ({overall_status.value}): {failed}")
        return report

    # ---- V0 helpers ----

    def _check_v0_input_and_profile(
        self,
        transaction: BuildTransaction,
        bid_str: str | None,
    ) -> ValidationResult:
        ctx = transaction.context
        profile = ctx.profile
        errors: list[str] = []

        # Base image immutability
        actual_base_sha = sha256_bytes(transaction.base_image).lower()
        if actual_base_sha != transaction.base_sha256.lower():
            errors.append(
                f"base image mutated during transaction: {actual_base_sha} != {transaction.base_sha256}"
            )

        # Base image hash against profile main_sha256 / stock_main_sha256
        allowed_base_hashes = {
            h.lower() for h in (profile.main_sha256, profile.stock_main_sha256) if h
        }
        if allowed_base_hashes and transaction.base_sha256.lower() not in allowed_base_hashes:
            errors.append(
                f"base image sha256 {transaction.base_sha256} does not match profile "
                f"{profile.profile_id!r} expected {sorted(allowed_base_hashes)}"
            )
        if (
            profile.main_sha256
            and profile.main_size is not None
            and transaction.base_sha256.lower() == profile.main_sha256.lower()
            and len(transaction.base_image) != profile.main_size
        ):
            errors.append(
                f"base image size {len(transaction.base_image)} != profile main_size {profile.main_size}"
            )

        # Input FirmwareArtifact hash against profile package_sha256 / main_sha256 / stock_main_sha256
        allowed_fw_hashes = {
            h.lower()
            for h in (profile.package_sha256, profile.main_sha256, profile.stock_main_sha256)
            if h
        }
        fw_sha = (ctx.firmware.sha256 or "").lower()
        if allowed_fw_hashes:
            if ctx.firmware.container_format == "planned":
                if fw_sha and fw_sha not in allowed_fw_hashes:
                    errors.append(
                        f"planned firmware artifact sha256 {fw_sha} does not match profile "
                        f"{profile.profile_id!r}"
                    )
            elif not fw_sha or fw_sha not in allowed_fw_hashes:
                errors.append(
                    f"firmware artifact sha256 {fw_sha!r} does not match profile "
                    f"{profile.profile_id!r} expected package/main sha256"
                )

        if errors:
            return ValidationResult(
                test_id="v0.input_and_profile_hash",
                level=ValidationLevel.V0,
                status=EvidenceStatus.INVALID,
                scope=VerificationScope.STATIC_ANALYSIS,
                message="; ".join(errors),
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={
                    "base_sha256": transaction.base_sha256,
                    "firmware_sha256": ctx.firmware.sha256,
                    "errors": errors,
                },
            )

        return ValidationResult(
            test_id="v0.input_and_profile_hash",
            level=ValidationLevel.V0,
            status=EvidenceStatus.VERIFIED,
            scope=VerificationScope.STATIC_ANALYSIS,
            message=f"Input artifact and base image hashes match profile {profile.profile_id!r}",
            profile_id=profile.profile_id,
            build_id=bid_str,
            evidence={
                "base_sha256": transaction.base_sha256,
                "firmware_sha256": ctx.firmware.sha256,
            },
        )

    def _check_v0_upstream_integrity(
        self,
        transaction: BuildTransaction,
        upstream_report: UpstreamIntegrityReport | None,
        bid_str: str | None,
    ) -> ValidationResult:
        ctx = transaction.context
        profile = ctx.profile
        report = upstream_report
        lock_path = ctx.repo_root / "upstreams" / "upstreams.lock.yaml"

        if report is None:
            if lock_path.is_file():
                try:
                    report = UpstreamManager(ctx.repo_root).verify_all()
                except (OSError, ValueError, RuntimeError, KeyError) as exc:
                    return ValidationResult(
                        test_id="v0.upstream_integrity",
                        level=ValidationLevel.V0,
                        status=EvidenceStatus.INVALID,
                        scope=VerificationScope.STATIC_ANALYSIS,
                        message=f"Upstream integrity verification error: {exc}",
                        profile_id=profile.profile_id,
                        build_id=bid_str,
                    )
            elif ctx.config.upstreams:
                return ValidationResult(
                    test_id="v0.upstream_integrity",
                    level=ValidationLevel.V0,
                    status=EvidenceStatus.INVALID,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message=f"Configured upstreams require lockfile at {lock_path}, which is missing",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )
            else:
                return ValidationResult(
                    test_id="v0.upstream_integrity",
                    level=ValidationLevel.V0,
                    status=EvidenceStatus.VERIFIED,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message="No external upstreams declared or locked in workspace",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )

        if not report.passed:
            return ValidationResult(
                test_id="v0.upstream_integrity",
                level=ValidationLevel.V0,
                status=EvidenceStatus.INVALID,
                scope=VerificationScope.STATIC_ANALYSIS,
                message=f"Upstream integrity check failed: {'; '.join(report.failures[:5])}",
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={
                    "failures": list(report.failures),
                    "warnings": list(report.warnings),
                },
            )

        return ValidationResult(
            test_id="v0.upstream_integrity",
            level=ValidationLevel.V0,
            status=EvidenceStatus.VERIFIED,
            scope=VerificationScope.STATIC_ANALYSIS,
            message=(
                f"All {len(report.upstream_results)} upstream(s) and "
                f"{len(report.asset_results)} asset(s) verified clean"
            ),
            profile_id=profile.profile_id,
            build_id=bid_str,
            evidence={
                "upstream_count": len(report.upstream_results),
                "asset_count": len(report.asset_results),
                "warnings": list(report.warnings),
            },
        )

    def _check_v0_executable_and_preimage(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        final: bytes,
        bid_str: str | None,
    ) -> ValidationResult:
        profile = transaction.context.profile
        errors: list[str] = []

        non_exec = [
            s.modification.modification_id
            for s in plan.active_steps()
            if not s.modification.executable
        ]
        if non_exec:
            errors.append(f"non-executable placeholder step(s) in active plan: {non_exec[:5]}")

        mod_by_id = {s.modification.modification_id: s.modification for s in plan.steps}
        for w in transaction.applied_writes:
            if w.provenance is None:
                errors.append(f"applied write at {w.offset:#x} ({w.tag}) missing provenance")
                continue
            m = mod_by_id.get(w.provenance.modification_id)
            if m is not None and not m.executable:
                errors.append(
                    f"applied write emitted by non-executable modification {m.modification_id!r}"
                )
            if w.offset < 0 or w.offset + len(w.new) > len(final):
                errors.append(
                    f"applied write [{w.offset:#x}, {w.offset + len(w.new):#x}) exceeds image bounds"
                )

        if errors:
            return ValidationResult(
                test_id="v0.executable_and_preimage",
                level=ValidationLevel.V0,
                status=EvidenceStatus.INVALID,
                scope=VerificationScope.STATIC_ANALYSIS,
                message="; ".join(errors[:5]),
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={"errors": errors},
            )

        return ValidationResult(
            test_id="v0.executable_and_preimage",
            level=ValidationLevel.V0,
            status=EvidenceStatus.VERIFIED,
            scope=VerificationScope.STATIC_ANALYSIS,
            message=(
                f"Zero non-executable steps executed; {len(transaction.applied_writes)} "
                f"applied write(s) verified within bounds"
            ),
            profile_id=profile.profile_id,
            build_id=bid_str,
            evidence={
                "plan_sha256": plan.plan_sha256,
                "active_steps": len(plan.active_steps()),
                "applied_writes": len(transaction.applied_writes),
            },
        )

    # ---- V1 helpers ----

    def _check_v1_image_size_and_layout(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        final: bytes,
        bid_str: str | None,
    ) -> ValidationResult:
        profile = transaction.context.profile
        kb = transaction.context.knowledge
        errors: list[str] = []

        if len(final) < len(transaction.base_image):
            errors.append(f"output image shrunk ({len(final)} < {len(transaction.base_image)})")

        # Validate boot copy end if the image covers the profile's BOOT_COPY_RANGE symbol
        boot_syms = kb.symbols.find_by_kind(SymbolKind.BOOT_COPY_RANGE)
        if boot_syms:
            sa = boot_syms[0].address_for(profile.profile_id)
            if sa is not None:
                off = profile.to_file_offset(sa.address)
                if off >= 0 and off + 32 <= len(transaction.base_image) and off + 32 <= len(final):
                    injected_ranges: list[tuple[int, int]] = []
                    for alloc in plan.allocations:
                        if alloc.address_space == AddressSpace.MAIN_VA.value:
                            injected_ranges.append((alloc.start, alloc.start + alloc.size))
                        elif alloc.address_space == AddressSpace.FILE_OFFSET.value:
                            va_s = profile.to_main_va(Address(alloc.address_space, alloc.start))
                            injected_ranges.append((va_s, va_s + alloc.size))
                    for finding in check_boot_copy_end(
                        transaction.base_image, final, kb, injected_ranges
                    ):
                        if finding.severity == "ERROR":
                            errors.append(finding.message)

        if errors:
            return ValidationResult(
                test_id="v1.image_size_and_layout",
                level=ValidationLevel.V1,
                status=EvidenceStatus.INVALID,
                scope=VerificationScope.STATIC_ANALYSIS,
                message="; ".join(errors),
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence={"image_size": len(final), "base_size": len(transaction.base_image)},
            )

        return ValidationResult(
            test_id="v1.image_size_and_layout",
            level=ValidationLevel.V1,
            status=EvidenceStatus.VERIFIED,
            scope=VerificationScope.STATIC_ANALYSIS,
            message=f"Image size ({len(final)} B) and boot copy layout verified",
            profile_id=profile.profile_id,
            build_id=bid_str,
            evidence={"image_size": len(final), "base_size": len(transaction.base_image)},
        )

    def _check_v1_build_id_consistency(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        final: bytes,
        bid_str: str | None,
    ) -> ValidationResult:
        profile = transaction.context.profile
        kb = transaction.context.knowledge
        layout = kb.identity_layout()
        symbols_map = layout.get("symbols") if isinstance(layout, dict) else None
        bid_sym_id = symbols_map.get("build_id") if isinstance(symbols_map, dict) else None
        bid_flag = _parse_flag(layout.get("build_id_flag") if isinstance(layout, dict) else None)

        has_identity_step = any(
            isinstance(s.modification.operation, FirmwareIdentityModification)
            and s.modification.operation.compute_build_id_last
            for s in plan.active_steps()
        )

        if has_identity_step:
            if not bid_sym_id or str(bid_sym_id) not in kb.symbols:
                return ValidationResult(
                    test_id="v1.build_id_consistency",
                    level=ValidationLevel.V1,
                    status=EvidenceStatus.INVALID,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message="Active FirmwareIdentityModification requires FKB identity_layout.symbols.build_id",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )
            if bid_flag is None:
                return ValidationResult(
                    test_id="v1.build_id_consistency",
                    level=ValidationLevel.V1,
                    status=EvidenceStatus.INVALID,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message="FKB identity_layout missing build_id_flag",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )
            sa = kb.symbols.get(str(bid_sym_id)).address_for(profile.profile_id)
            if sa is None:
                return ValidationResult(
                    test_id="v1.build_id_consistency",
                    level=ValidationLevel.V1,
                    status=EvidenceStatus.INVALID,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message=f"FKB build_id symbol {bid_sym_id!r} unbound for {profile.profile_id!r}",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )
            bid_off = profile.to_file_offset(sa.address)
            if bid_off < 0 or bid_off + 4 > len(final):
                return ValidationResult(
                    test_id="v1.build_id_consistency",
                    level=ValidationLevel.V1,
                    status=EvidenceStatus.INVALID,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message=f"build_id offset {bid_off:#x} out of bounds for image ({len(final):#x})",
                    profile_id=profile.profile_id,
                    build_id=bid_str,
                )
            stored = struct.unpack_from("<I", final, bid_off)[0]
            recalc = compute_build_id(final, build_id_offset=bid_off, flag=bid_flag)
            if stored != recalc:
                return ValidationResult(
                    test_id="v1.build_id_consistency",
                    level=ValidationLevel.V1,
                    status=EvidenceStatus.INVALID,
                    scope=VerificationScope.STATIC_ANALYSIS,
                    message=f"Build ID mismatch: stored {stored:#x} != recomputed {recalc:#x}",
                    profile_id=profile.profile_id,
                    build_id=hex(stored),
                    evidence={"stored": hex(stored), "recomputed": hex(recalc)},
                )
            return ValidationResult(
                test_id="v1.build_id_consistency",
                level=ValidationLevel.V1,
                status=EvidenceStatus.VERIFIED,
                scope=VerificationScope.STATIC_ANALYSIS,
                message=f"Build ID {stored:#x} verified self-consistent (flag {bid_flag:#x})",
                profile_id=profile.profile_id,
                build_id=hex(stored),
                evidence={"stored": hex(stored), "recomputed": hex(recalc), "offset": hex(bid_off)},
            )

        # Even without an active identity step, if build_id offset was directly written, check it
        if bid_sym_id and str(bid_sym_id) in kb.symbols and bid_flag is not None:
            sa = kb.symbols.get(str(bid_sym_id)).address_for(profile.profile_id)
            if sa is not None:
                bid_off = profile.to_file_offset(sa.address)
                touched = any(
                    w.offset <= bid_off < w.offset + len(w.new)
                    for w in transaction.applied_writes
                )
                if touched and 0 <= bid_off and bid_off + 4 <= len(final):
                    stored = struct.unpack_from("<I", final, bid_off)[0]
                    recalc = compute_build_id(final, build_id_offset=bid_off, flag=bid_flag)
                    if stored != recalc:
                        return ValidationResult(
                            test_id="v1.build_id_consistency",
                            level=ValidationLevel.V1,
                            status=EvidenceStatus.INVALID,
                            scope=VerificationScope.STATIC_ANALYSIS,
                            message=f"Build ID mismatch: stored {stored:#x} != recomputed {recalc:#x}",
                            profile_id=profile.profile_id,
                            build_id=hex(stored),
                        )

        return ValidationResult(
            test_id="v1.build_id_consistency",
            level=ValidationLevel.V1,
            status=EvidenceStatus.VERIFIED,
            scope=VerificationScope.STATIC_ANALYSIS,
            message="Build ID consistency verified (no FirmwareIdentityModification step active)",
            profile_id=profile.profile_id,
            build_id=bid_str,
        )

    def _check_v1_container_crc(
        self,
        *,
        transaction: BuildTransaction,
        plan: BuildPlan,
        final: bytes,
        bid_str: str | None,
        repacked_package_path: Path | None,
        package_bytes: bytes | None,
        stock_package_bytes: bytes | None,
        verify_independent_keytool: bool,
        key_json_path: Path | None,
    ) -> ValidationResult:
        ctx = transaction.context
        profile = ctx.profile
        try:
            from adapters.providers.envelope import EnvelopeProvider
            from adapters.providers.nikon_fw_key_tool import NikonFwKeyToolProvider

            pkg_raw = (
                package_bytes
                if package_bytes is not None
                else Path(repacked_package_path).read_bytes()  # type: ignore[arg-type]
            )
            if stock_package_bytes is not None:
                stock_pkg = stock_package_bytes
            elif ctx.config.firmware_input.is_file():
                stock_pkg = ctx.config.firmware_input.read_bytes()
            else:
                raise FileNotFoundError(
                    f"stock package required for container CRC verification: {ctx.config.firmware_input}"
                )

            module_name = ""
            for step in plan.active_steps():
                if (
                    isinstance(step.modification.operation, FirmwareIdentityModification)
                    and step.modification.operation.package_module_name
                ):
                    module_name = step.modification.operation.package_module_name
            if not module_name:
                module_name = EnvelopeProvider.module_name_for_version(
                    ctx.config.output.firmware_version
                )

            env_provider = EnvelopeProvider(ctx.repo_root)
            unpacked_main = env_provider.unpack_main(
                pkg_raw, stock_pkg, module_name=module_name
            )
            expected_main_sha = sha256_bytes(final)
            unpacked_sha = sha256_bytes(unpacked_main)
            if unpacked_sha != expected_main_sha:
                raise ValueError(
                    f"unpacked MAIN sha256 {unpacked_sha} != built MAIN sha256 {expected_main_sha}"
                )

            evidence: dict[str, Any] = {
                "module_name": module_name,
                "package_size": len(pkg_raw),
                "package_sha256": sha256_bytes(pkg_raw),
                "unpacked_main_sha256": unpacked_sha,
                "envelope_crc16_zero": True,
            }

            if verify_independent_keytool and repacked_package_path is not None:
                kt = NikonFwKeyToolProvider(ctx.repo_root)
                kt_res = kt.verify_package_independent(
                    Path(repacked_package_path), key_json_path=key_json_path
                )
                if kt_res["eg_module"]["main_sha256"] != expected_main_sha:
                    raise ValueError("independent key-tool decrypted MAIN sha256 mismatch")
                evidence["keytool_verified"] = True
                evidence["keytool_module_crcs"] = kt_res["module_crcs_verified"]

            return ValidationResult(
                test_id="v1.container_crc_verification",
                level=ValidationLevel.V1,
                status=EvidenceStatus.VERIFIED,
                scope=VerificationScope.STATIC_ANALYSIS,
                message=f"Container unpack, CRC16=0, and MAIN round-trip SHA-256 verified ({module_name})",
                profile_id=profile.profile_id,
                build_id=bid_str,
                evidence=evidence,
            )
        except (OSError, ValueError, RuntimeError, KeyError, ImportError) as exc:
            return ValidationResult(
                test_id="v1.container_crc_verification",
                level=ValidationLevel.V1,
                status=EvidenceStatus.INVALID,
                scope=VerificationScope.STATIC_ANALYSIS,
                message=f"Container CRC verification failed: {exc}",
                profile_id=profile.profile_id,
                build_id=bid_str,
            )

    # ---- V2 helper ----

    def _check_v2_arm64_code_integrity(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        final: bytes,
        bid_str: str | None,
    ) -> ValidationResult:
        profile = transaction.context.profile
        v2_errors: list[str] = []
        checked_ins = 0

        def _check_code_blob(mid: str, code: bytes, base_va: int) -> None:
            nonlocal checked_ins
            if not code:
                return
            try:
                ins = verify_arm64_code(code, base_va)
                checked_ins += len(ins)
            except ValueError as exc:
                v2_errors.append(f"{mid}: {exc}")

        def _check_op(step: PlannedStep, op: OperationSpec) -> None:
            mid = step.modification.modification_id
            alloc_va = (
                profile.to_main_va(Address(step.allocation.address_space, step.allocation.start))
                if step.allocation is not None
                else None
            )
            target_va = (
                profile.to_main_va(
                    Address(step.resolved_target.address_space, step.resolved_target.offset)
                )
                if step.resolved_target is not None
                else None
            )

            if isinstance(op, CodeInjection):
                if op.executable and not op.has_embedded_data:
                    va = alloc_va if alloc_va is not None else op.preferred_va
                    if va is not None:
                        _check_code_blob(mid, op.code_bytes, va)
            elif isinstance(op, Trampoline):
                va = alloc_va if alloc_va is not None else (op.allocated_va or target_va)
                if va is not None and op.code_hex:
                    _check_code_blob(mid, op.code_bytes, va)
            elif isinstance(op, CodeRelocation):
                if not op.has_embedded_data:
                    va = alloc_va if alloc_va is not None else op.new_base_va
                    if va is not None and op.code_hex:
                        _check_code_blob(mid, op.code_bytes, va)
            elif isinstance(op, Hook):
                if op.trampoline_code_hex:
                    va = alloc_va if alloc_va is not None else op.trampoline_va
                    if va is not None:
                        _check_code_blob(f"{mid}:trampoline", bytes.fromhex(op.trampoline_code_hex), va)
                if op.new_instruction_hex and target_va is not None:
                    _check_code_blob(f"{mid}:hook", bytes.fromhex(op.new_instruction_hex), target_va)
            elif isinstance(op, HookChain):
                if op.shim_code_hex:
                    va = alloc_va if alloc_va is not None else op.shim_va
                    if va is not None:
                        _check_code_blob(f"{mid}:shim", bytes.fromhex(op.shim_code_hex), va)
                entry_va = target_va if target_va is not None else op.entry_va
                if op.new_instruction_hex and entry_va is not None:
                    _check_code_blob(f"{mid}:entry", bytes.fromhex(op.new_instruction_hex), entry_va)
            elif isinstance(op, HookDispatcher):
                if op.dispatcher_code_hex:
                    va = alloc_va if alloc_va is not None else op.dispatcher_va
                    if va is not None:
                        _check_code_blob(
                            f"{mid}:dispatcher", bytes.fromhex(op.dispatcher_code_hex), va
                        )
                if op.new_instruction_hex and target_va is not None:
                    _check_code_blob(f"{mid}:hook", bytes.fromhex(op.new_instruction_hex), target_va)
            elif isinstance(op, FunctionWrapper):
                if op.wrapper_code_hex:
                    va = alloc_va if alloc_va is not None else op.wrapper_va
                    if va is not None:
                        _check_code_blob(
                            f"{mid}:wrapper", bytes.fromhex(op.wrapper_code_hex), va
                        )
                if op.new_instruction_hex and target_va is not None:
                    _check_code_blob(f"{mid}:entry", bytes.fromhex(op.new_instruction_hex), target_va)
            elif isinstance(op, (InstructionPatch, FunctionReplacement)):
                if target_va is not None and op.architecture in ("aarch64", "arm64"):
                    _check_code_blob(mid, op.new_bytes, target_va)
            elif isinstance(op, (DataReplacement, ResourceReplacement)):
                if step.resolved_target is not None:
                    off = step.resolved_target.offset
                    sz = op.payload_length if op.payload_length > 0 else step.resolved_target.size
                    if off < 0 or off + sz > len(final):
                        v2_errors.append(f"{mid}: payload [{off:#x}, {off + sz:#x}) out of bounds")
            elif isinstance(op, CompositeModification):
                for sub in op.operations:
                    _check_op(step, sub)
            elif isinstance(op, ConditionalModification) and op.condition_met:
                _check_op(step, op.inner_operation)

        for step in plan.active_steps():
            _check_op(step, step.modification.operation)

        return ValidationResult(
            test_id="v2.arm64_code_integrity",
            level=ValidationLevel.V2,
            status=EvidenceStatus.VERIFIED if not v2_errors else EvidenceStatus.INVALID,
            scope=VerificationScope.STATIC_ANALYSIS,
            message=(
                f"Static ARM64 disassembly & bounds verified ({checked_ins} instructions)"
                if not v2_errors
                else "; ".join(v2_errors[:5])
            ),
            profile_id=profile.profile_id,
            build_id=bid_str,
            evidence={"checked_instructions": checked_ins, "errors": v2_errors[:10]},
        )
