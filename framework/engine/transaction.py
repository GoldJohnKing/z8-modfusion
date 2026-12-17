"""Transactional PatchEngine guaranteeing immutable base, dry-run, rollback, and atomic commit."""

from __future__ import annotations

import shutil
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.context import BuildContext
from ..core.ids import sha256_bytes
from ..planner.build_plan import BuildPlan
from .executor import ExecutionError, OperationExecutor
from .writeset import Write


@dataclass
class BuildTransaction:
    """In-memory transactional execution context (Spec 9.3).

    - Base image is immutable (`bytes`) and verified unchanged.
    - Working image is discarded on any failure.
    - Nothing is written to the final output directory until `commit()`.
    """

    base_image: bytes
    plan: BuildPlan
    context: BuildContext
    dry_run: bool = False
    base_sha256: str = field(init=False)
    working_image: bytearray | None = field(default=None, init=False)
    applied_writes: list[Write] = field(default_factory=list, init=False)
    skipped_writes: list[Write] = field(default_factory=list, init=False)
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
        if self.working_image is None:
            return None
        kb = self.context.knowledge
        if "identity.build_id" not in kb.symbols:
            return None
        sa = kb.symbols.get("identity.build_id").address_for(self.context.profile.profile_id)
        if sa is None:
            return None
        off = self.context.profile.to_file_offset(sa.address)
        if off + 4 > len(self.working_image):
            return None
        return struct.unpack_from("<I", self.working_image, off)[0]

    def commit(self, out_dir: Path, filename: str = "main.main") -> Path:
        if self.dry_run:
            raise ExecutionError("cannot commit a dry-run transaction to flashable artifacts")
        if self.discarded or self.working_image is None:
            raise ExecutionError("cannot commit a discarded transaction")
        out_dir = Path(out_dir)
        staging = out_dir.parent / f".{out_dir.name}.staging"
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True, exist_ok=True)
        try:
            target = staging / filename
            target.write_bytes(self.finalize_bytes())
            if out_dir.exists():
                shutil.rmtree(out_dir)
            staging.rename(out_dir)
            self.committed = True
            return out_dir / filename
        except Exception:
            if staging.exists():
                shutil.rmtree(staging)
            self.discard()
            raise


class PatchEngine:
    """Executes an already-resolved BuildPlan via BuildTransaction (Spec Section 9)."""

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
        """Execute all active steps in `plan` inside a BuildTransaction.

        On any error, the working image is discarded immediately and the error is re-raised.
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
                if step.disposition == "SKIP":
                    # Record a metadata write placeholder for skipped operations when target known
                    if step.resolved_target is not None:
                        tx.skipped_writes.append(
                            Write(
                                offset=step.resolved_target.offset,
                                old=b"",
                                new=b"",
                                owner=step.modification.feature_id,
                                tag=step.modification.tag or step.modification.modification_id,
                            )
                        )
                    continue
                applied, idem = self.executor.execute_step(step, tx.working_image, context)
                tx.applied_writes.extend(applied)
                tx.idempotent_writes.extend(idem)
        except Exception:
            tx.discard()
            raise
        return tx
