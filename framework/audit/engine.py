"""Global Audit Engine verifying binary outputs against the approved BuildPlan."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from ..core.artifacts import Address, AddressSpace, ConflictClassification
from ..core.ids import sha256_bytes
from ..engine.transaction import BuildTransaction
from ..engine.writeset import Write
from ..modification.operations import FirmwareIdentityModification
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


@dataclass(frozen=True)
class _SanctionedOverlapRule:
    lo: int
    hi: int
    participants: frozenset[str]
    modification_ids: frozenset[str]
    resolution_id: str


def _identity_managed_ranges(
    transaction: BuildTransaction,
    final_len: int,
) -> list[tuple[int, int]]:
    """Collect file-offset ranges managed by FKB `knowledge.identity_layout()` (zero hardcoding)."""
    kb = transaction.context.knowledge
    profile = transaction.context.profile
    layout = kb.identity_layout()
    if not isinstance(layout, dict) or not layout:
        return []

    ranges: list[tuple[int, int]] = []
    symbols_map = layout.get("symbols")
    if isinstance(symbols_map, dict):
        for role in ("public_version", "runtime", "trailer", "build_id"):
            sym_id = symbols_map.get(role)
            if sym_id and str(sym_id) in kb.symbols:
                sa = kb.symbols.get(str(sym_id)).address_for(profile.profile_id)
                if sa is not None:
                    lo = profile.to_file_offset(sa.address)
                    ranges.append((lo, lo + sa.size))

    raw_tail_len = layout.get("tail_banner_len")
    if (
        isinstance(raw_tail_len, int)
        and not isinstance(raw_tail_len, bool)
        and raw_tail_len > 0
        and final_len >= raw_tail_len
    ):
        ranges.append((final_len - raw_tail_len, final_len))

    return ranges


def _approved_composable_rules(
    plan: BuildPlan,
    va_base: int,
) -> list[_SanctionedOverlapRule]:
    """Extract ONLY approved, executor-implemented COMPOSABLE resolutions from `plan`."""
    rules: list[_SanctionedOverlapRule] = []
    for res in plan.resolutions:
        if res.classification != ConflictClassification.COMPOSABLE:
            continue
        rec = res.record
        if rec.review_status != "approved" or not rec.executor_implemented:
            continue
        c = res.conflict
        lo: int | None = c.offset_start
        hi: int | None = c.offset_end
        if (
            (lo is None or hi is None)
            and rec.site_va_start is not None
            and rec.site_va_end is not None
        ):
            lo = rec.site_va_start - va_base
            hi = rec.site_va_end - va_base
        if lo is None or hi is None or hi <= lo:
            continue
        parts = frozenset(rec.participants) | frozenset(c.features)
        mids = frozenset(c.modification_ids)
        rules.append(
            _SanctionedOverlapRule(
                lo=lo,
                hi=hi,
                participants=parts,
                modification_ids=mids,
                resolution_id=rec.conflict_id,
            )
        )
    return rules


class AuditEngine:
    """Runs mandatory post-execution binary, provenance, single-writer, and domain audits."""

    def verify(
        self,
        transaction: BuildTransaction,
        plan: BuildPlan,
        *,
        extra_findings: Sequence[AuditFinding] = (),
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
                    f"Found undeclared modified bytes outside BuildPlan writes: {undeclared_list[:5]}",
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

        # 4. Strict single-writer audit (catches BOTH cross-feature and intra-feature overwrites).
        # Only allows multi-writer bytes covered by an approved, executor_implemented COMPOSABLE
        # resolution OR FKB identity-managed sites written by a FirmwareIdentityModification.
        identity_ranges = _identity_managed_ranges(transaction, len(final))
        va_base = profile.main_va_base()
        composable_rules = _approved_composable_rules(plan, va_base)
        identity_mod_ids = {
            s.modification.modification_id
            for s in plan.steps
            if isinstance(s.modification.operation, FirmwareIdentityModification)
        }

        def _is_identity_write(w: Write) -> bool:
            if w.provenance is None:
                return False
            if w.provenance.modification_id in identity_mod_ids:
                return True
            return FirmwareIdentityModification.__name__ in w.provenance.operation_id

        def _is_sanctioned_overlap(off: int, prev_w: Write, cur_w: Write) -> bool:
            if (_is_identity_write(prev_w) or _is_identity_write(cur_w)) and any(
                lo <= off < hi for lo, hi in identity_ranges
            ):
                return True
            prev_mid = prev_w.provenance.modification_id if prev_w.provenance else None
            cur_mid = cur_w.provenance.modification_id if cur_w.provenance else None
            for rule in composable_rules:
                if not (rule.lo <= off < rule.hi):
                    continue
                if prev_w.owner == cur_w.owner:
                    # Intra-feature overwrite requires explicit approval naming both modification IDs
                    if (
                        prev_mid is not None
                        and cur_mid is not None
                        and prev_mid != cur_mid
                        and prev_mid in rule.modification_ids
                        and cur_mid in rule.modification_ids
                    ):
                        return True
                elif prev_w.owner in rule.participants and cur_w.owner in rule.participants:
                    return True
            return False

        writes = transaction.applied_writes
        board_dtype = np.int16 if len(writes) < 32767 else np.int32
        board = np.full(len(final), -1, dtype=board_dtype)
        multi_bad: list[dict[str, Any]] = []
        for w_idx, w in enumerate(writes):
            end = min(w.offset + len(w.new), len(final))
            if w.offset >= end:
                continue
            seg = board[w.offset:end]
            overlap_idx = np.nonzero(seg >= 0)[0]
            if overlap_idx.size > 0 and len(multi_bad) < 20:
                for idx in overlap_idx[:32]:
                    off = w.offset + int(idx)
                    prev_w = writes[int(seg[idx])]
                    if _is_sanctioned_overlap(off, prev_w, w):
                        continue
                    multi_bad.append(
                        {
                            "offset": hex(off),
                            "owners": [prev_w.owner, w.owner],
                            "modifications": [
                                prev_w.provenance.modification_id if prev_w.provenance else None,
                                w.provenance.modification_id if w.provenance else None,
                            ],
                            "same_feature": prev_w.owner == w.owner,
                        }
                    )
                    if len(multi_bad) >= 20:
                        break
            board[w.offset:end] = w_idx

        if multi_bad:
            sample = [f"{e['offset']}({e['owners'][0]}->{e['owners'][1]})" for e in multi_bad[:5]]
            findings.append(
                AuditFinding(
                    "single-writer",
                    "ERROR",
                    f"Unsanctioned multi-writer bytes detected: {sample}",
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

        # 6. Merge optional domain-specific build-time findings from checks.py
        if extra_findings:
            findings.extend(extra_findings)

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
