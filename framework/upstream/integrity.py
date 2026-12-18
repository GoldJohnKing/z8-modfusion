"""Upstream integrity models and verification routines (commit, clean worktree, assets)."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.artifacts import EvidenceStatus, LicenseStatus
from ..core.ids import sha256_file

_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


class UpstreamError(RuntimeError):
    """Raised when upstream metadata is missing, unknown, or malformed."""


class UpstreamIntegrityError(UpstreamError):
    """Raised when upstream metadata or path isolation constraints are violated."""


def _validate_hex(value: str, expected_len: int, field_name: str) -> str:
    cleaned = str(value).strip().lower()
    if len(cleaned) != expected_len or not all(c in _HEX_CHARS for c in cleaned):
        raise ValueError(
            f"{field_name} must be a {expected_len}-character hex string, got {value!r}"
        )
    return cleaned


def _coerce_license_status(value: LicenseStatus | str | None) -> LicenseStatus:
    if value is None:
        return LicenseStatus.UNKNOWN
    if isinstance(value, LicenseStatus):
        return value
    return LicenseStatus(str(value))


def _coerce_evidence_status(value: EvidenceStatus | str | None) -> EvidenceStatus:
    if value is None:
        return EvidenceStatus.UNKNOWN
    if isinstance(value, EvidenceStatus):
        return value
    return EvidenceStatus(str(value))


@dataclass(frozen=True)
class LockedUpstream:
    """Pinned upstream repository entry declared in `upstreams/upstreams.lock.yaml`."""

    id: str
    path: str
    url: str
    commit: str
    ref: str | None = None
    tag: str | None = None
    category: str = ""
    license: str = ""
    redistribution_status: LicenseStatus = LicenseStatus.UNKNOWN

    def __post_init__(self) -> None:
        if not self.id or not isinstance(self.id, str):
            raise ValueError(f"upstream id must be a non-empty string, got {self.id!r}")
        if not self.path or not isinstance(self.path, str):
            raise ValueError(f"upstream path must be a non-empty string, got {self.path!r}")
        object.__setattr__(self, "commit", _validate_hex(self.commit, 40, "commit"))
        object.__setattr__(
            self, "redistribution_status", _coerce_license_status(self.redistribution_status)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "path": self.path,
            "url": self.url,
            "commit": self.commit,
            "ref": self.ref,
            "tag": self.tag,
            "category": self.category,
            "license": self.license,
            "redistribution_status": self.redistribution_status.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LockedUpstream:
        return cls(
            id=str(data["id"]),
            path=str(data["path"]),
            url=str(data.get("url", "")),
            commit=str(data["commit"]),
            ref=str(data["ref"]) if data.get("ref") is not None else None,
            tag=str(data["tag"]) if data.get("tag") is not None else None,
            category=str(data.get("category", "")),
            license=str(data.get("license", "")),
            redistribution_status=_coerce_license_status(data.get("redistribution_status")),
        )


@dataclass(frozen=True)
class LockedAsset:
    """Pinned binary/toolkit/host asset entry declared in `upstreams/upstreams.lock.yaml`."""

    id: str
    name: str
    role: str
    upstream_id: str | None
    path: str
    size: int
    sha256: str
    license: str = ""
    redistribution_status: LicenseStatus = LicenseStatus.UNKNOWN
    host_only: bool | None = None

    def __post_init__(self) -> None:
        if not self.id or not isinstance(self.id, str):
            raise ValueError(f"asset id must be a non-empty string, got {self.id!r}")
        if not self.path or not isinstance(self.path, str):
            raise ValueError(f"asset path must be a non-empty string, got {self.path!r}")
        if not isinstance(self.size, int) or isinstance(self.size, bool) or self.size < 0:
            raise ValueError(f"asset size must be a non-negative integer, got {self.size!r}")
        digest = _validate_hex(self.sha256, 64, "sha256")
        if digest == "0" * 64:
            raise ValueError("asset sha256 cannot be all zeros")
        object.__setattr__(self, "sha256", digest)
        object.__setattr__(
            self, "redistribution_status", _coerce_license_status(self.redistribution_status)
        )

    @property
    def is_host_only(self) -> bool:
        if self.host_only is not None:
            return self.host_only
        return (
            self.id.startswith("host_")
            or self.path.startswith("/mnt/")
            or "host build input" in self.license.lower()
        )

    def resolve_path(self, repo_root: Path) -> Path:
        p = Path(self.path)
        return p if p.is_absolute() else (Path(repo_root) / p)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "upstream_id": self.upstream_id,
            "path": self.path,
            "size": self.size,
            "sha256": self.sha256,
            "license": self.license,
            "redistribution_status": self.redistribution_status.value,
            "host_only": self.is_host_only,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LockedAsset:
        host_only_raw = data.get("host_only")
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            role=str(data.get("role", "")),
            upstream_id=(
                str(data["upstream_id"]) if data.get("upstream_id") is not None else None
            ),
            path=str(data["path"]),
            size=int(data["size"]),
            sha256=str(data["sha256"]),
            license=str(data.get("license", "")),
            redistribution_status=_coerce_license_status(data.get("redistribution_status")),
            host_only=bool(host_only_raw) if host_only_raw is not None else None,
        )


@dataclass(frozen=True)
class UpstreamRegistryEntry:
    """Upstream metadata entry combining `upstreams/registry.yaml` and optional manifest."""

    id: str
    name: str
    category: str
    integration_mechanism: str
    source_dependencies: tuple[dict[str, Any], ...] = ()
    embedded_capabilities: tuple[str, ...] = ()
    provided_capabilities: tuple[str, ...] = ()
    required_toolchains: tuple[str, ...] = ()
    input_artifacts: tuple[Any, ...] = ()
    output_artifacts: tuple[Any, ...] = ()
    verification_status: EvidenceStatus = EvidenceStatus.UNKNOWN
    role: str = ""
    entry_points: dict[str, Any] = field(default_factory=dict)
    companion_assets: tuple[dict[str, Any], ...] = ()
    verification_notes: tuple[str, ...] = ()
    modfusion_constraints: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "verification_status", _coerce_evidence_status(self.verification_status)
        )
        object.__setattr__(
            self, "source_dependencies", tuple(dict(d) for d in self.source_dependencies)
        )
        object.__setattr__(
            self, "embedded_capabilities", tuple(str(c) for c in self.embedded_capabilities)
        )
        object.__setattr__(
            self, "provided_capabilities", tuple(str(c) for c in self.provided_capabilities)
        )
        object.__setattr__(
            self, "required_toolchains", tuple(str(t) for t in self.required_toolchains)
        )
        object.__setattr__(self, "input_artifacts", tuple(self.input_artifacts))
        object.__setattr__(self, "output_artifacts", tuple(self.output_artifacts))
        object.__setattr__(self, "entry_points", dict(self.entry_points))
        object.__setattr__(
            self, "companion_assets", tuple(dict(a) for a in self.companion_assets)
        )
        object.__setattr__(
            self, "verification_notes", tuple(str(n) for n in self.verification_notes)
        )
        object.__setattr__(
            self, "modfusion_constraints", tuple(str(c) for c in self.modfusion_constraints)
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "role": self.role,
            "integration_mechanism": self.integration_mechanism,
            "source_dependencies": [dict(d) for d in self.source_dependencies],
            "embedded_capabilities": list(self.embedded_capabilities),
            "provided_capabilities": list(self.provided_capabilities),
            "required_toolchains": list(self.required_toolchains),
            "input_artifacts": list(self.input_artifacts),
            "output_artifacts": list(self.output_artifacts),
            "verification_status": self.verification_status.value,
            "entry_points": dict(self.entry_points),
            "companion_assets": [dict(a) for a in self.companion_assets],
            "verification_notes": list(self.verification_notes),
            "modfusion_constraints": list(self.modfusion_constraints),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UpstreamRegistryEntry:
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", data["id"])),
            category=str(data.get("category", "")),
            integration_mechanism=str(data.get("integration_mechanism", "")),
            source_dependencies=tuple(data.get("source_dependencies") or ()),
            embedded_capabilities=tuple(data.get("embedded_capabilities") or ()),
            provided_capabilities=tuple(data.get("provided_capabilities") or ()),
            required_toolchains=tuple(data.get("required_toolchains") or ()),
            input_artifacts=tuple(data.get("input_artifacts") or ()),
            output_artifacts=tuple(data.get("output_artifacts") or ()),
            verification_status=_coerce_evidence_status(data.get("verification_status")),
            role=str(data.get("role", "")),
            entry_points=dict(data.get("entry_points") or {}),
            companion_assets=tuple(data.get("companion_assets") or ()),
            verification_notes=tuple(data.get("verification_notes") or ()),
            modfusion_constraints=tuple(data.get("modfusion_constraints") or ()),
        )


@dataclass(frozen=True)
class UpstreamCheckResult:
    """Outcome of verifying a single locked upstream repository or locked asset."""

    target_id: str
    target_kind: str  # "upstream" | "asset"
    status: EvidenceStatus
    passed: bool
    path: str | None = None
    expected_commit: str | None = None
    actual_commit: str | None = None
    worktree_clean: bool | None = None
    dirty_entries: tuple[str, ...] = ()
    expected_sha256: str | None = None
    actual_sha256: str | None = None
    expected_size: int | None = None
    actual_size: int | None = None
    reason: str = ""
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "target_kind": self.target_kind,
            "status": self.status.value,
            "passed": self.passed,
            "path": self.path,
            "expected_commit": self.expected_commit,
            "actual_commit": self.actual_commit,
            "worktree_clean": self.worktree_clean,
            "dirty_entries": list(self.dirty_entries),
            "expected_sha256": self.expected_sha256,
            "actual_sha256": self.actual_sha256,
            "expected_size": self.expected_size,
            "actual_size": self.actual_size,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class UpstreamIntegrityReport:
    """Aggregated integrity report across all locked upstreams and assets."""

    passed: bool
    upstream_results: dict[str, UpstreamCheckResult]
    asset_results: dict[str, UpstreamCheckResult]
    failures: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-upstream-integrity/v1",
            "passed": self.passed,
            "upstream_count": len(self.upstream_results),
            "asset_count": len(self.asset_results),
            "upstream_results": {k: v.to_dict() for k, v in self.upstream_results.items()},
            "asset_results": {k: v.to_dict() for k, v in self.asset_results.items()},
            "failures": list(self.failures),
            "warnings": list(self.warnings),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


def _clean_git_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for key in ("PATH", "HOME", "USER", "LOGNAME", "TMPDIR"):
        if key in os.environ:
            env[key] = os.environ[key]
    env["LC_ALL"] = "C"
    env["TZ"] = "UTC"
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def _scan_python_bytecode(root: Path) -> list[str]:
    """Detect `__pycache__` directories or `.pyc`/`.pyo` files even if gitignored."""
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        rel_dir = Path(dirpath).relative_to(root)
        kept_dirs: list[str] = []
        for d in dirnames:
            if d == "__pycache__":
                rel = (rel_dir / d).as_posix() if str(rel_dir) != "." else d
                found.append(f"bytecode {rel}/")
            else:
                kept_dirs.append(d)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            if fname.endswith((".pyc", ".pyo")):
                rel = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname
                found.append(f"bytecode {rel}")
    return found


def verify_git_upstream(
    upstream: LockedUpstream,
    repo_root: Path,
    *,
    check_worktree: bool = True,
) -> UpstreamCheckResult:
    """Verify upstream directory exists, matches pinned HEAD commit, and has clean worktree."""
    target = Path(upstream.path)
    target_dir = target if target.is_absolute() else (Path(repo_root) / target)

    if not target_dir.is_dir():
        return UpstreamCheckResult(
            target_id=upstream.id,
            target_kind="upstream",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(target_dir),
            expected_commit=upstream.commit,
            reason=f"upstream directory missing: {target_dir}",
        )

    env = _clean_git_env()

    # Verify target_dir is its own git worktree/repo rather than walking up to parent repo.
    top_proc = subprocess.run(
        ["git", "-C", str(target_dir), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if top_proc.returncode != 0:
        err = top_proc.stderr.strip() or top_proc.stdout.strip() or "git rev-parse failed"
        return UpstreamCheckResult(
            target_id=upstream.id,
            target_kind="upstream",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(target_dir),
            expected_commit=upstream.commit,
            reason=f"not a valid git repository ({target_dir}): {err}",
        )

    toplevel_resolved = Path(top_proc.stdout.strip()).resolve()
    if toplevel_resolved != target_dir.resolve():
        return UpstreamCheckResult(
            target_id=upstream.id,
            target_kind="upstream",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(target_dir),
            expected_commit=upstream.commit,
            reason=(
                f"uninitialized git submodule or nested dir: toplevel {toplevel_resolved} "
                f"!= {target_dir.resolve()}"
            ),
        )

    head_proc = subprocess.run(
        ["git", "-C", str(target_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if head_proc.returncode != 0:
        err = head_proc.stderr.strip() or "git rev-parse HEAD failed"
        return UpstreamCheckResult(
            target_id=upstream.id,
            target_kind="upstream",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(target_dir),
            expected_commit=upstream.commit,
            reason=f"failed to resolve HEAD in {target_dir}: {err}",
        )

    actual_commit = head_proc.stdout.strip().lower()
    commit_ok = actual_commit == upstream.commit

    dirty_entries: list[str] = []
    worktree_clean: bool | None = None
    if check_worktree:
        st_proc = subprocess.run(
            ["git", "-C", str(target_dir), "status", "--porcelain", "--untracked-files=all"],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        if st_proc.returncode != 0:
            err = st_proc.stderr.strip() or "git status failed"
            return UpstreamCheckResult(
                target_id=upstream.id,
                target_kind="upstream",
                status=EvidenceStatus.INVALID,
                passed=False,
                path=str(target_dir),
                expected_commit=upstream.commit,
                actual_commit=actual_commit,
                worktree_clean=False,
                reason=f"git status failed in {target_dir}: {err}",
            )
        for line in st_proc.stdout.splitlines():
            if line.strip():
                dirty_entries.append(line.rstrip())
        for pyc_entry in _scan_python_bytecode(target_dir):
            if pyc_entry not in dirty_entries:
                dirty_entries.append(pyc_entry)
        worktree_clean = len(dirty_entries) == 0

    passed = commit_ok and (worktree_clean if check_worktree else True)
    reasons: list[str] = []
    if not commit_ok:
        reasons.append(f"HEAD commit {actual_commit} != pinned {upstream.commit}")
    if check_worktree and not worktree_clean:
        reasons.append(
            f"dirty worktree ({len(dirty_entries)} entry/entries: {', '.join(dirty_entries[:5])})"
        )
    if not reasons:
        reasons.append(f"commit {actual_commit[:12]} verified and worktree clean")

    return UpstreamCheckResult(
        target_id=upstream.id,
        target_kind="upstream",
        status=EvidenceStatus.VERIFIED if passed else EvidenceStatus.INVALID,
        passed=passed,
        path=str(target_dir),
        expected_commit=upstream.commit,
        actual_commit=actual_commit,
        worktree_clean=worktree_clean,
        dirty_entries=tuple(dirty_entries),
        reason="; ".join(reasons),
    )


def verify_locked_asset(
    asset: LockedAsset,
    repo_root: Path,
    *,
    allow_missing_host_only: bool = False,
) -> UpstreamCheckResult:
    """Verify a locked asset's existence, byte size, and SHA-256 against lockfile."""
    asset_path = asset.resolve_path(repo_root)
    try:
        is_file = asset_path.is_file()
    except OSError as exc:
        is_file = False
        access_err = str(exc)
    else:
        access_err = ""

    if not is_file:
        if asset.is_host_only:
            msg = f"host-only asset {asset.id} inaccessible or missing at {asset_path}"
            if access_err:
                msg = f"{msg} ({access_err})"
            if allow_missing_host_only:
                return UpstreamCheckResult(
                    target_id=asset.id,
                    target_kind="asset",
                    status=EvidenceStatus.BLOCKED,
                    passed=True,
                    path=str(asset_path),
                    expected_sha256=asset.sha256,
                    expected_size=asset.size,
                    reason=f"{msg} (marked BLOCKED; tolerated by policy)",
                    warnings=(msg,),
                )
            return UpstreamCheckResult(
                target_id=asset.id,
                target_kind="asset",
                status=EvidenceStatus.BLOCKED,
                passed=False,
                path=str(asset_path),
                expected_sha256=asset.sha256,
                expected_size=asset.size,
                reason=msg,
            )

        msg = f"required asset {asset.id} missing at {asset_path}"
        if access_err:
            msg = f"{msg} ({access_err})"
        return UpstreamCheckResult(
            target_id=asset.id,
            target_kind="asset",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(asset_path),
            expected_sha256=asset.sha256,
            expected_size=asset.size,
            reason=msg,
        )

    try:
        actual_size = asset_path.stat().st_size
        actual_sha256 = sha256_file(asset_path)
    except OSError as exc:
        if asset.is_host_only:
            msg = f"host-only asset {asset.id} unreadable at {asset_path}: {exc}"
            return UpstreamCheckResult(
                target_id=asset.id,
                target_kind="asset",
                status=EvidenceStatus.BLOCKED,
                passed=bool(allow_missing_host_only),
                path=str(asset_path),
                expected_sha256=asset.sha256,
                expected_size=asset.size,
                reason=msg,
                warnings=(msg,) if allow_missing_host_only else (),
            )
        return UpstreamCheckResult(
            target_id=asset.id,
            target_kind="asset",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(asset_path),
            expected_sha256=asset.sha256,
            expected_size=asset.size,
            reason=f"failed to read asset {asset.id} at {asset_path}: {exc}",
        )

    mismatches: list[str] = []
    if actual_size != asset.size:
        mismatches.append(f"size {actual_size} != expected {asset.size}")
    if actual_sha256.lower() != asset.sha256:
        mismatches.append(f"sha256 {actual_sha256} != expected {asset.sha256}")

    if mismatches:
        return UpstreamCheckResult(
            target_id=asset.id,
            target_kind="asset",
            status=EvidenceStatus.INVALID,
            passed=False,
            path=str(asset_path),
            expected_sha256=asset.sha256,
            actual_sha256=actual_sha256,
            expected_size=asset.size,
            actual_size=actual_size,
            reason=f"asset {asset.id} integrity mismatch: {'; '.join(mismatches)}",
        )

    return UpstreamCheckResult(
        target_id=asset.id,
        target_kind="asset",
        status=EvidenceStatus.VERIFIED,
        passed=True,
        path=str(asset_path),
        expected_sha256=asset.sha256,
        actual_sha256=actual_sha256,
        expected_size=asset.size,
        actual_size=actual_size,
        reason=f"asset {asset.id} verified ({actual_size} B, sha256={actual_sha256[:12]}...)",
    )
