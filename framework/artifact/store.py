"""Immutable intermediate artifact records and hash-verified artifact store."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from ..core.artifacts import EvidenceStatus
from ..core.ids import deterministic_id, sha256_bytes, sha256_file

_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


class ArtifactVerificationError(RuntimeError):
    """Raised when a cached or stored artifact fails hash, size, or metadata verification."""


class ArtifactRole(StrEnum):
    """Canonical roles for input, intermediate, and final artifacts (Master Prompt §3.11)."""

    STOCK_PACKAGE = "STOCK_PACKAGE"
    STOCK_MAIN = "STOCK_MAIN"
    INTERMEDIATE_MAIN = "INTERMEDIATE_MAIN"
    INTERMEDIATE_PACKAGE = "INTERMEDIATE_PACKAGE"
    FINAL_MAIN = "FINAL_MAIN"
    FINAL_PACKAGE = "FINAL_PACKAGE"
    PATCH_OUTPUT = "PATCH_OUTPUT"
    MODEL_PAYLOAD = "MODEL_PAYLOAD"


def _validate_sha256(value: str, label: str = "sha256") -> str:
    cleaned = str(value).strip().lower()
    if len(cleaned) != 64 or not all(c in _HEX_CHARS for c in cleaned) or cleaned == "0" * 64:
        raise ArtifactVerificationError(
            f"{label} must be a non-zero 64-character hex SHA-256 digest, got {value!r}"
        )
    return cleaned


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _atomic_write_bytes(path: Path, data: bytes | bytearray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _atomic_copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{dst.name}.", dir=str(dst.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        shutil.copyfile(src, tmp_path)
        os.replace(tmp_path, dst)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


@dataclass(frozen=True)
class IntermediateArtifactRecord:
    """Immutable metadata record for a verified intermediate or output artifact (§3.11)."""

    artifact_id: str
    role: ArtifactRole
    profile_id: str
    path: Path
    sha256: str
    size: int
    input_sha256s: dict[str, str] = field(default_factory=dict)
    upstream_id: str = ""
    upstream_revision: str = ""
    asset_hashes: dict[str, str] = field(default_factory=dict)
    toolchain_versions: dict[str, Any] = field(default_factory=dict)
    build_parameters: dict[str, Any] = field(default_factory=dict)
    included_modifications: tuple[str, ...] = ()
    provided_capabilities: tuple[str, ...] = ()
    embedded_capabilities: tuple[str, ...] = ()
    stage_id: str = ""
    verification_status: EvidenceStatus = EvidenceStatus.UNKNOWN

    def __post_init__(self) -> None:
        if not self.artifact_id or not isinstance(self.artifact_id, str):
            raise ValueError(f"artifact_id must be non-empty, got {self.artifact_id!r}")
        role = self.role if isinstance(self.role, ArtifactRole) else ArtifactRole(str(self.role))
        vstatus = (
            self.verification_status
            if isinstance(self.verification_status, EvidenceStatus)
            else EvidenceStatus(str(self.verification_status))
        )
        if not isinstance(self.size, int) or isinstance(self.size, bool) or self.size < 0:
            raise ValueError(f"size must be a non-negative integer, got {self.size!r}")
        digest = _validate_sha256(self.sha256, "sha256")
        object.__setattr__(self, "role", role)
        object.__setattr__(self, "path", Path(self.path))
        object.__setattr__(self, "sha256", digest)
        object.__setattr__(self, "verification_status", vstatus)
        object.__setattr__(self, "input_sha256s", dict(self.input_sha256s or {}))
        object.__setattr__(self, "asset_hashes", dict(self.asset_hashes or {}))
        object.__setattr__(self, "toolchain_versions", dict(self.toolchain_versions or {}))
        object.__setattr__(self, "build_parameters", dict(self.build_parameters or {}))
        object.__setattr__(
            self,
            "included_modifications",
            tuple(str(m) for m in (self.included_modifications or ())),
        )
        object.__setattr__(
            self,
            "provided_capabilities",
            tuple(str(c) for c in (self.provided_capabilities or ())),
        )
        object.__setattr__(
            self,
            "embedded_capabilities",
            tuple(str(c) for c in (self.embedded_capabilities or ())),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-artifact-meta/v1",
            "artifact_id": self.artifact_id,
            "role": self.role.value,
            "profile_id": self.profile_id,
            "path": str(self.path),
            "sha256": self.sha256,
            "size": self.size,
            "input_sha256s": dict(self.input_sha256s),
            "upstream_id": self.upstream_id,
            "upstream_revision": self.upstream_revision,
            "asset_hashes": dict(self.asset_hashes),
            "toolchain_versions": dict(self.toolchain_versions),
            "build_parameters": dict(self.build_parameters),
            "included_modifications": list(self.included_modifications),
            "provided_capabilities": list(self.provided_capabilities),
            "embedded_capabilities": list(self.embedded_capabilities),
            "stage_id": self.stage_id,
            "verification_status": self.verification_status.value,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IntermediateArtifactRecord:
        return cls(
            artifact_id=str(data["artifact_id"]),
            role=ArtifactRole(str(data["role"])),
            profile_id=str(data.get("profile_id", "")),
            path=Path(str(data["path"])),
            sha256=str(data["sha256"]),
            size=int(data["size"]),
            input_sha256s={
                str(k): str(v) for k, v in (data.get("input_sha256s") or {}).items()
            },
            upstream_id=str(data.get("upstream_id", "")),
            upstream_revision=str(data.get("upstream_revision", "")),
            asset_hashes={
                str(k): str(v) for k, v in (data.get("asset_hashes") or {}).items()
            },
            toolchain_versions=dict(data.get("toolchain_versions") or {}),
            build_parameters=dict(data.get("build_parameters") or {}),
            included_modifications=tuple(data.get("included_modifications") or ()),
            provided_capabilities=tuple(data.get("provided_capabilities") or ()),
            embedded_capabilities=tuple(data.get("embedded_capabilities") or ()),
            stage_id=str(data.get("stage_id", "")),
            verification_status=EvidenceStatus(
                str(data.get("verification_status", EvidenceStatus.UNKNOWN.value))
            ),
        )


class IntermediateArtifactStore:
    """Stores and cryptographically verifies immutable intermediate artifacts."""

    def __init__(self, artifacts_root: Path) -> None:
        self.artifacts_root = Path(artifacts_root).resolve()

    @classmethod
    def for_repo(cls, repo_root: Path) -> IntermediateArtifactStore:
        return cls(Path(repo_root).resolve() / "build" / "artifacts")

    @staticmethod
    def meta_path_for(artifact_path: Path) -> Path:
        p = Path(artifact_path)
        return p.with_name(f"{p.name}.artifact-meta.json")

    def _safe_dest_path(self, stage_id: str, filename: str, dest_relpath: str | None) -> Path:
        rel = Path(dest_relpath) if dest_relpath else (Path(stage_id) / Path(filename).name)
        if rel.is_absolute():
            raise ValueError(f"dest_relpath must be relative, got {dest_relpath!r}")
        dest = (self.artifacts_root / rel).resolve()
        if not dest.is_relative_to(self.artifacts_root):
            raise ValueError(f"destination path {dest} escapes artifacts_root {self.artifacts_root}")
        return dest

    def store_artifact(
        self,
        source_path: Path,
        *,
        role: ArtifactRole,
        profile_id: str,
        stage_id: str,
        input_sha256s: dict[str, str] | None = None,
        upstream_id: str = "",
        upstream_revision: str = "",
        asset_hashes: dict[str, str] | None = None,
        toolchain_versions: dict[str, Any] | None = None,
        build_parameters: dict[str, Any] | None = None,
        included_modifications: tuple[str, ...] = (),
        provided_capabilities: tuple[str, ...] = (),
        embedded_capabilities: tuple[str, ...] = (),
        verification_status: EvidenceStatus = EvidenceStatus.VERIFIED,
        dest_relpath: str | None = None,
        artifact_id: str | None = None,
    ) -> IntermediateArtifactRecord:
        src = Path(source_path).resolve()
        if not src.is_file():
            raise ArtifactVerificationError(f"source artifact not found: {src}")
        dest = self._safe_dest_path(stage_id or "default", src.name, dest_relpath)
        if src != dest:
            _atomic_copy_file(src, dest)
        digest = sha256_file(dest)
        size = dest.stat().st_size
        aid = artifact_id or deterministic_id(
            "artifact",
            {
                "role": ArtifactRole(role).value,
                "profile_id": profile_id,
                "stage_id": stage_id,
                "sha256": digest,
                "size": size,
            },
        )
        rec = IntermediateArtifactRecord(
            artifact_id=aid,
            role=role,
            profile_id=profile_id,
            path=dest,
            sha256=digest,
            size=size,
            input_sha256s=dict(input_sha256s or {}),
            upstream_id=upstream_id,
            upstream_revision=upstream_revision,
            asset_hashes=dict(asset_hashes or {}),
            toolchain_versions=dict(toolchain_versions or {}),
            build_parameters=dict(build_parameters or {}),
            included_modifications=tuple(included_modifications),
            provided_capabilities=tuple(provided_capabilities),
            embedded_capabilities=tuple(embedded_capabilities),
            stage_id=stage_id,
            verification_status=verification_status,
        )
        _atomic_write_text(self.meta_path_for(dest), rec.to_json() + "\n")
        return rec

    def write_bytes(
        self,
        data: bytes | bytearray,
        filename: str,
        *,
        role: ArtifactRole,
        profile_id: str,
        stage_id: str,
        input_sha256s: dict[str, str] | None = None,
        upstream_id: str = "",
        upstream_revision: str = "",
        asset_hashes: dict[str, str] | None = None,
        toolchain_versions: dict[str, Any] | None = None,
        build_parameters: dict[str, Any] | None = None,
        included_modifications: tuple[str, ...] = (),
        provided_capabilities: tuple[str, ...] = (),
        embedded_capabilities: tuple[str, ...] = (),
        verification_status: EvidenceStatus = EvidenceStatus.VERIFIED,
        dest_relpath: str | None = None,
        artifact_id: str | None = None,
    ) -> IntermediateArtifactRecord:
        dest = self._safe_dest_path(stage_id or "default", filename, dest_relpath)
        _atomic_write_bytes(dest, data)
        digest = sha256_bytes(data)
        size = len(data)
        aid = artifact_id or deterministic_id(
            "artifact",
            {
                "role": ArtifactRole(role).value,
                "profile_id": profile_id,
                "stage_id": stage_id,
                "sha256": digest,
                "size": size,
            },
        )
        rec = IntermediateArtifactRecord(
            artifact_id=aid,
            role=role,
            profile_id=profile_id,
            path=dest,
            sha256=digest,
            size=size,
            input_sha256s=dict(input_sha256s or {}),
            upstream_id=upstream_id,
            upstream_revision=upstream_revision,
            asset_hashes=dict(asset_hashes or {}),
            toolchain_versions=dict(toolchain_versions or {}),
            build_parameters=dict(build_parameters or {}),
            included_modifications=tuple(included_modifications),
            provided_capabilities=tuple(provided_capabilities),
            embedded_capabilities=tuple(embedded_capabilities),
            stage_id=stage_id,
            verification_status=verification_status,
        )
        _atomic_write_text(self.meta_path_for(dest), rec.to_json() + "\n")
        return rec

    def read_record(self, artifact_path: Path) -> IntermediateArtifactRecord:
        p = Path(artifact_path).resolve()
        if not p.is_file():
            raise ArtifactVerificationError(f"artifact file missing: {p}")
        meta_path = self.meta_path_for(p)
        if not meta_path.is_file():
            raise ArtifactVerificationError(f"companion metadata missing: {meta_path}")
        try:
            raw = json.loads(meta_path.read_text(encoding="utf-8"))
            rec = IntermediateArtifactRecord.from_dict(raw)
        except Exception as exc:
            raise ArtifactVerificationError(
                f"malformed artifact metadata in {meta_path}: {exc}"
            ) from exc

        actual_size = p.stat().st_size
        actual_sha = sha256_file(p)
        if actual_size != rec.size:
            raise ArtifactVerificationError(
                f"artifact size mismatch for {p}: disk {actual_size} != meta {rec.size}"
            )
        if actual_sha != rec.sha256:
            raise ArtifactVerificationError(
                f"artifact SHA-256 mismatch for {p}: disk {actual_sha} != meta {rec.sha256}"
            )
        return rec

    def verify_cached_artifact(
        self,
        path: Path,
        *,
        expected_sha256: str,
        expected_size: int | None = None,
        expected_upstream_revision: str | None = None,
        expected_profile_id: str | None = None,
        expected_input_sha256s: dict[str, str] | None = None,
        expected_asset_hashes: dict[str, str] | None = None,
        role: ArtifactRole = ArtifactRole.INTERMEDIATE_MAIN,
        stage_id: str = "cached",
        profile_id: str = "",
        upstream_id: str = "",
    ) -> IntermediateArtifactRecord:
        """Fail-closed verification of a cached or stored artifact on disk."""
        expected_digest = _validate_sha256(expected_sha256, "expected_sha256")
        p = Path(path).resolve()
        if not p.is_file():
            raise ArtifactVerificationError(f"cached artifact missing: {p}")

        actual_size = p.stat().st_size
        if expected_size is not None and actual_size != expected_size:
            raise ArtifactVerificationError(
                f"cached artifact size mismatch for {p}: "
                f"actual {actual_size} != expected {expected_size}"
            )

        actual_sha = sha256_file(p)
        if actual_sha != expected_digest:
            raise ArtifactVerificationError(
                f"cached artifact SHA-256 mismatch for {p}: "
                f"actual {actual_sha} != expected {expected_digest}"
            )

        meta_path = self.meta_path_for(p)
        if meta_path.is_file():
            rec = self.read_record(p)
            if rec.sha256 != expected_digest:
                raise ArtifactVerificationError(
                    f"metadata SHA-256 mismatch for {p}: {rec.sha256} != {expected_digest}"
                )
            if expected_size is not None and rec.size != expected_size:
                raise ArtifactVerificationError(
                    f"metadata size mismatch for {p}: {rec.size} != {expected_size}"
                )
            if (
                expected_upstream_revision is not None
                and rec.upstream_revision != expected_upstream_revision
            ):
                raise ArtifactVerificationError(
                    f"cached artifact upstream_revision mismatch for {p}: "
                    f"{rec.upstream_revision!r} != {expected_upstream_revision!r}"
                )
            if expected_profile_id is not None and rec.profile_id != expected_profile_id:
                raise ArtifactVerificationError(
                    f"cached artifact profile_id mismatch for {p}: "
                    f"{rec.profile_id!r} != {expected_profile_id!r}"
                )
            if (
                expected_input_sha256s is not None
                and rec.input_sha256s != dict(expected_input_sha256s)
            ):
                raise ArtifactVerificationError(
                    f"cached artifact input_sha256s mismatch for {p}"
                )
            if (
                expected_asset_hashes is not None
                and rec.asset_hashes != dict(expected_asset_hashes)
            ):
                raise ArtifactVerificationError(
                    f"cached artifact asset_hashes mismatch for {p}"
                )
            return IntermediateArtifactRecord(
                artifact_id=rec.artifact_id,
                role=rec.role,
                profile_id=rec.profile_id,
                path=p,
                sha256=actual_sha,
                size=actual_size,
                input_sha256s=rec.input_sha256s,
                upstream_id=rec.upstream_id,
                upstream_revision=rec.upstream_revision,
                asset_hashes=rec.asset_hashes,
                toolchain_versions=rec.toolchain_versions,
                build_parameters=rec.build_parameters,
                included_modifications=rec.included_modifications,
                provided_capabilities=rec.provided_capabilities,
                embedded_capabilities=rec.embedded_capabilities,
                stage_id=rec.stage_id,
                verification_status=EvidenceStatus.VERIFIED,
            )

        # Read-only cache without `.artifact-meta.json` (e.g. `build/base-r32/main.main`)
        # cannot prove provenance fields if caller explicitly demanded revision/input/asset verification.
        if (
            expected_upstream_revision is not None
            or expected_input_sha256s is not None
            or expected_asset_hashes is not None
        ):
            raise ArtifactVerificationError(
                f"companion metadata {meta_path} missing; cannot verify upstream/input provenance"
            )

        effective_profile = expected_profile_id if expected_profile_id is not None else profile_id
        aid = deterministic_id(
            "artifact",
            {
                "role": ArtifactRole(role).value,
                "profile_id": effective_profile,
                "stage_id": stage_id,
                "sha256": actual_sha,
                "size": actual_size,
            },
        )
        return IntermediateArtifactRecord(
            artifact_id=aid,
            role=role,
            profile_id=effective_profile,
            path=p,
            sha256=actual_sha,
            size=actual_size,
            upstream_id=upstream_id,
            stage_id=stage_id,
            verification_status=EvidenceStatus.VERIFIED,
        )
