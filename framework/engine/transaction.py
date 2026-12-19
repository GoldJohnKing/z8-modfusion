"""Transactional PatchEngine guaranteeing immutable base, dry-run, rollback, and atomic commit."""

from __future__ import annotations

import os
import secrets
import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.context import BuildContext
from ..core.ids import sha256_bytes, sha256_file
from ..planner.build_plan import BuildPlan, PlannedStep, StepDisposition
from .executor import ExecutionError, OperationExecutor
from .writeset import Write, WriteProvenance


def _validate_rel_filename(rel_name: str, out_dir: Path) -> Path:
    if not rel_name or not isinstance(rel_name, str):
        raise ExecutionError(f"commit filename must be a non-empty string, got {rel_name!r}")
    rel_path = Path(rel_name)
    if rel_path.is_absolute() or ".." in rel_path.parts:
        raise ExecutionError(f"commit filename escapes output directory: {rel_name!r}")
    resolved_root = out_dir.resolve()
    resolved_target = (resolved_root / rel_path).resolve()
    if not resolved_target.is_relative_to(resolved_root) or resolved_target == resolved_root:
        raise ExecutionError(f"commit filename escapes output directory: {rel_name!r}")
    return rel_path


@dataclass
class BuildTransaction:
    """In-memory transactional execution context.

    - Base image is immutable (`bytes`) and verified unchanged.
    - Working image is discarded on any failure.
    - Nothing is written to the final output directory until `commit()`.
    - `commit()` NEVER deletes `out_dir` or unrelated pre-existing files inside it.
    """

    base_image: bytes
    plan: BuildPlan
    context: BuildContext
    dry_run: bool = False
    base_sha256: str = field(init=False)
    working_image: bytearray | None = field(default=None, init=False)
    applied_writes: list[Write] = field(default_factory=list, init=False)
    skipped_writes: list[Write] = field(default_factory=list, init=False)
    skipped_steps: list[PlannedStep] = field(default_factory=list, init=False)
    idempotent_writes: list[Write] = field(default_factory=list, init=False)
    committed: bool = field(default=False, init=False)
    discarded: bool = field(default=False, init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.base_image, bytes):
            raise TypeError("BuildTransaction requires immutable `bytes` base_image")
        self.base_sha256 = sha256_bytes(self.base_image)
        self.working_image = bytearray(self.base_image)

    def discard(self) -> None:
        self.working_image = None
        self.discarded = True

    def finalize_bytes(self) -> bytes:
        if self.discarded or self.working_image is None:
            raise ExecutionError("transaction has been discarded")
        if sha256_bytes(self.base_image) != self.base_sha256:
            raise ExecutionError("immutable base image was corrupted during transaction")
        return bytes(self.working_image)

    def extract_build_id(self) -> int | None:
        """Read Build ID word exclusively through FKB `knowledge.identity_layout()`."""
        if self.working_image is None:
            return None
        kb = self.context.knowledge
        layout = kb.identity_layout()
        symbols_map = layout.get("symbols") if isinstance(layout, dict) else None
        bid_sym_id = symbols_map.get("build_id") if isinstance(symbols_map, dict) else None
        if not bid_sym_id:
            return None
        sym_name = str(bid_sym_id)
        if sym_name not in kb.symbols:
            return None
        sa = kb.symbols.get(sym_name).address_for(self.context.profile.profile_id)
        if sa is None:
            return None
        off = self.context.profile.to_file_offset(sa.address)
        if off < 0 or off + 4 > len(self.working_image):
            return None
        return struct.unpack_from("<I", self.working_image, off)[0]

    def commit(
        self,
        out_dir: Path,
        *,
        extra_files: dict[str, bytes] | None = None,
        filename: str = "main.main",
    ) -> dict[str, Path]:
        """Atomically stage, SHA-256 verify, and `os.replace()` declared output files into `out_dir`.

        NEVER calls `shutil.rmtree(out_dir)`; unrelated pre-existing files in `out_dir` survive
        untouched. On any error, cleans up the staging directory, discards the transaction, and
        re-raises.
        """
        if self.dry_run:
            raise ExecutionError("cannot commit a dry-run transaction to flashable artifacts")
        if self.discarded or self.working_image is None:
            raise ExecutionError("cannot commit a discarded transaction")

        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        payloads: dict[str, bytes] = {filename: self.finalize_bytes()}
        if extra_files:
            for rel_name, data in extra_files.items():
                if rel_name in payloads:
                    raise ExecutionError(f"duplicate output file in commit: {rel_name!r}")
                if not isinstance(data, (bytes, bytearray)):
                    raise TypeError(
                        f"extra_files[{rel_name!r}] must be bytes, got {type(data).__name__}"
                    )
                payloads[rel_name] = bytes(data)

        validated: list[tuple[str, Path, bytes, str]] = []
        for rel_name, raw_bytes in payloads.items():
            rel_path = _validate_rel_filename(rel_name, out_dir)
            validated.append((rel_name, rel_path, raw_bytes, sha256_bytes(raw_bytes)))

        staging = out_dir.parent / f".modfusion-staging-{os.getpid()}-{secrets.token_hex(6)}"
        staging.mkdir(parents=True, exist_ok=False)
        try:
            staged_entries: list[tuple[str, Path, Path, str]] = []
            for rel_name, rel_path, raw_bytes, expected_sha in validated:
                staged_path = staging / rel_path
                staged_path.parent.mkdir(parents=True, exist_ok=True)
                with staged_path.open("wb") as fh:
                    fh.write(raw_bytes)
                    fh.flush()
                    os.fsync(fh.fileno())
                actual_sha = sha256_file(staged_path)
                if actual_sha != expected_sha:
                    raise ExecutionError(
                        f"staged file SHA-256 mismatch for {rel_name!r}: "
                        f"expected {expected_sha}, got {actual_sha}"
                    )
                dst_path = out_dir / rel_path
                staged_entries.append((rel_name, staged_path, dst_path, expected_sha))

            committed_paths: dict[str, Path] = {}
            for rel_name, staged_path, dst_path, _expected_sha in staged_entries:
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(staged_path, dst_path)
                committed_paths[rel_name] = dst_path

            shutil.rmtree(staging)
            self.committed = True
            return committed_paths
        except Exception:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)
            self.discard()
            raise


class PatchEngine:
    """Executes an already-resolved BuildPlan via BuildTransaction."""

    def __init__(self, executor: OperationExecutor | None = None) -> None:
        self.executor = executor or OperationExecutor()

    def preview(self, plan: BuildPlan) -> dict[str, Any]:
        """Return a structured plan preview without touching any binary bytes."""
        return plan.to_dict()

    def execute(
        self,
        context: BuildContext,
        plan: BuildPlan,
        *,
        dry_run: bool = False,
    ) -> BuildTransaction:
        """Execute all APPLY steps in `plan` inside a BuildTransaction.

        Steps with disposition starting with `SKIP` or equal to `APPLIED_IN_BASE` are recorded as
        skipped metadata without executing writes. On any error, the working image is discarded
        immediately and the error is re-raised.
        """
        base_img = context.working_image_view()
        tx = BuildTransaction(
            base_image=base_img,
            plan=plan,
            context=context,
            dry_run=dry_run,
        )
        assert tx.working_image is not None
        try:
            for step in plan.steps:
                disp = step.disposition
                if disp.startswith("SKIP") or disp == StepDisposition.APPLIED_IN_BASE.value:
                    tx.skipped_steps.append(step)
                    if step.resolved_target is not None:
                        mod = step.modification
                        tx.skipped_writes.append(
                            Write(
                                offset=step.resolved_target.offset,
                                old=b"",
                                new=b"",
                                owner=mod.feature_id,
                                tag=mod.tag or mod.modification_id,
                                provenance=WriteProvenance(
                                    feature_id=mod.feature_id,
                                    modification_id=mod.modification_id,
                                    operation_id=f"{mod.modification_id}:{mod.operation.kind.value}:{disp}",
                                    source_revision=mod.provenance.source_revision,
                                    evidence_ids=mod.provenance.evidence_ids,
                                ),
                            )
                        )
                    continue
                if disp != StepDisposition.APPLY.value:
                    raise ExecutionError(
                        f"unsupported PlannedStep disposition {disp!r} on "
                        f"{step.modification.modification_id!r}"
                    )
                applied, idem = self.executor.execute_step(step, tx.working_image, context)
                tx.applied_writes.extend(applied)
                tx.idempotent_writes.extend(idem)
        except Exception:
            tx.discard()
            raise
        return tx
