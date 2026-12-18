"""Global Audit Engine verifying binary outputs against the approved BuildPlan (Spec 3.2 & 18.4)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from ..core.artifacts import Address, AddressSpace
from ..core.ids import sha256_bytes
from ..engine.transaction import BuildTransaction
from ..planner.build_plan import BuildPlan


class AuditError(RuntimeError):
    """Raised when any mandatory post-execution audit gate fails."""


@dataclass(frozen=True)
class AuditFinding:
    check_id: str
    severity: str  # PASS | WARNING | ERROR
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "check_id": self.check_id,
            "severity": self.severity,
            "message": self.message,
            "details": dict(self.details),
        }


@dataclass(frozen=True)
class AuditReport:
    schema: str
    plan_id: str
    profile_id: str
    passed: bool
    findings: tuple[AuditFinding, ...]
    modified_bytes_count: int
    declared_writes_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "plan_id": self.plan_id,
            "profile_id": self.profile_id,
            "passed": self.passed,
            "modified_bytes_count": self.modified_bytes_count,
            "declared_writes_count": self.declared_writes_count,
            "findings": [f.to_dict() for f in self.findings],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


class AuditEngine:
    """Runs mandatory post-execution binary & provenance audits (ADR-004, Spec 18.4)."""

    def verify(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        *,
        fail_on_error: bool = True,
    ) -> AuditReport:
        findings: list[AuditFinding] = []
        base = transaction.base_image
        final = transaction.finalize_bytes()
        profile = transaction.context.profile
        kb = transaction.context.knowledge

        # 1. Immutable base integrity
        if sha256_bytes(base) != transaction.base_sha256:
            findings.append(
                AuditFinding(
                    "immutable-base",
                    "ERROR",
                    "Base image SHA-256 changed during execution",
                )
            )
        else:
            findings.append(
                AuditFinding("immutable-base", "PASS", "Immutable base image SHA-256 intact")
            )

        # 2. Provenance completeness on every applied write
        missing_prov = [
            f"{w.owner}/{w.tag}@{w.offset:#x}"
            for w in transaction.applied_writes
            if w.provenance is None
            or not w.provenance.feature_id
            or not w.provenance.modification_id
            or not w.provenance.operation_id
        ]
        if missing_prov:
            findings.append(
                AuditFinding(
                    "provenance-completeness",
                    "ERROR",
                    f"{len(missing_prov)} write(s) missing complete provenance",
                    {"writes": missing_prov[:10]},
                )
            )
        else:
            findings.append(
                AuditFinding(
                    "provenance-completeness",
                    "PASS",
                    f"All {len(transaction.applied_writes)} applied writes carry complete provenance",
                )
            )

        # 3. No undeclared writes: every differing byte (and any appended non-zero byte) must be covered
        covered = bytearray(len(final))
        for w in transaction.applied_writes:
            end = min(w.offset + len(w.new), len(covered))
            if w.offset < end:
                covered[w.offset:end] = b"\x01" * (end - w.offset)

        import numpy as np

        base_len = len(base)
        common_len = min(base_len, len(final))
        a = np.frombuffer(base, dtype=np.uint8, count=common_len)
        b = np.frombuffer(final, dtype=np.uint8, count=common_len)
        cov_arr = np.frombuffer(covered, dtype=np.uint8, count=common_len)
        diff_mask = a != b
        mod_bytes = int(np.count_nonzero(diff_mask))
        undeclared = np.nonzero(diff_mask & (cov_arr == 0))[0]
        undeclared_list = [hex(int(x)) for x in undeclared[:10]]

        # Also check appended tail beyond base_len
        if len(final) > base_len:
            tail = np.frombuffer(final, dtype=np.uint8, offset=base_len)
            tail_cov = np.frombuffer(covered, dtype=np.uint8, offset=base_len)
            tail_nz = tail != 0
            mod_bytes += int(np.count_nonzero(tail_nz))
            tail_undeclared = np.nonzero(tail_nz & (tail_cov == 0))[0]
            undeclared_list.extend(hex(base_len + int(x)) for x in tail_undeclared[:10])

        if undeclared_list:
            findings.append(
                AuditFinding(
                    "undeclared-writes",
                    "ERROR",
                    f"Found undeclared modified bytes outside BuildPlan WriteSet: {undeclared_list[:5]}",
                    {"sample_offsets": undeclared_list[:10]},
                )
            )
        else:
            findings.append(
                AuditFinding(
                    "undeclared-writes",
                    "PASS",
                    f"Zero undeclared writes across {mod_bytes} modified bytes",
                )
            )

        # 4. Single-writer audit (multi-writer only permitted when covered by plan resolutions or identity)
        sanctioned_ranges: list[tuple[int, int]] = []
        for res in plan.resolutions:
            c = res.conflict
            if c.offset_start is not None and c.offset_end is not None:
                sanctioned_ranges.append((c.offset_start, c.offset_end))
        for sym_id in (
            "identity.public_version",
            "identity.runtime",
            "identity.trailer",
            "identity.build_id",
        ):
            if sym_id in kb.symbols:
                sa = kb.symbols.get(sym_id).address_for(profile.profile_id)
                if sa is not None:
                    lo = profile.to_file_offset(sa.address)
                    sanctioned_ranges.append((lo, lo + sa.size))
        if len(final) >= 13:
            sanctioned_ranges.append((len(final) - 13, len(final)))

        # Fast numpy-based owner board for single-writer check
        owner_names = sorted({w.owner for w in transaction.applied_writes})
        oid_map = {o: i for i, o in enumerate(owner_names)}
        board = np.full(len(final), -1, dtype=np.int16)
        multi_bad: list[tuple[str, list[str]]] = []
        for w in transaction.applied_writes:
            oid = oid_map[w.owner]
            end = min(w.offset + len(w.new), len(final))
            if w.offset >= end:
                continue
            seg = board[w.offset:end]
            conflict_idx = np.nonzero((seg >= 0) & (seg != oid))[0]
            for idx in conflict_idx[:20]:
                off = w.offset + int(idx)
                if any(lo <= off < hi for lo, hi in sanctioned_ranges):
                    continue
                other = owner_names[int(seg[idx])]
                multi_bad.append((hex(off), sorted([w.owner, other])))
                if len(multi_bad) >= 10:
                    break
            board[w.offset:end] = oid

        if multi_bad:
            findings.append(
                AuditFinding(
                    "single-writer",
                    "ERROR",
                    f"Unsanctioned multi-writer bytes detected: {multi_bad[:5]}",
                    {"conflicts": multi_bad},
                )
            )
        else:
            findings.append(
                AuditFinding("single-writer", "PASS", "Single-writer invariant verified")
            )

        # 5. Resource allocation bounds & RAM alias window exclusion
        alias_violations: list[str] = []
        for alloc in plan.allocations:
            if alloc.address_space in (AddressSpace.MAIN_VA.value, AddressSpace.FILE_OFFSET.value):
                lo = profile.to_file_offset(Address(alloc.address_space, alloc.start))
                hi = lo + alloc.size
                for aw in kb.alias_windows():
                    aw_lo = profile.to_file_offset(Address(aw.address_space, aw.start))
                    aw_hi = profile.to_file_offset(Address(aw.address_space, aw.end))
                    if lo < aw_hi and aw_lo < hi:
                        alias_violations.append(f"{alloc.resource_id}@{lo:#x}..{hi:#x}")
        if alias_violations:
            findings.append(
                AuditFinding(
                    "ram-alias-exclusion",
                    "ERROR",
                    f"Code allocations intersect RAM alias window: {alias_violations}",
                )
            )
        else:
            findings.append(
                AuditFinding(
                    "ram-alias-exclusion",
                    "PASS",
                    f"All {len(plan.allocations)} resource allocations respect RAM alias bounds",
                )
            )

        passed = all(f.severity != "ERROR" for f in findings)
        report = AuditReport(
            schema="modfusion-audit/v1",
            plan_id=plan.plan_id,
            profile_id=profile.profile_id,
            passed=passed,
            findings=tuple(findings),
            modified_bytes_count=mod_bytes,
            declared_writes_count=len(transaction.applied_writes),
        )
        if fail_on_error and not passed:
            errs = "; ".join(f.message for f in findings if f.severity == "ERROR")
            raise AuditError(f"Audit gate failed: {errs}")
        return report
