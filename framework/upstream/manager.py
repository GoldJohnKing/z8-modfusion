"""Upstream Dependency Manager loading lockfiles, registries, and manifests."""

from __future__ import annotations

import platform
import sys
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import EvidenceStatus
from ..core.ids import sha256_file
from .integrity import (
    LockedAsset,
    LockedUpstream,
    UpstreamCheckResult,
    UpstreamError,
    UpstreamIntegrityError,
    UpstreamIntegrityReport,
    UpstreamRegistryEntry,
    verify_git_upstream,
    verify_locked_asset,
)

PINNED_LLVM_TOOLCHAINS: tuple[tuple[str, str], ...] = (
    ("llvm-18.1.8-noble", "usr/bin/clang-18"),
    ("llvm-21.1.8-ubuntu", "usr/bin/clang-21"),
    ("llvm-19.1.7", "bin/clang"),
)

CONTROLLED_SUBPROCESS_ENV: dict[str, str] = {
    "LC_ALL": "C",
    "TZ": "UTC",
    "PYTHONDONTWRITEBYTECODE": "1",
}


def _validate_work_segment(value: str, label: str) -> str:
    if not value or not isinstance(value, str):
        raise UpstreamIntegrityError(f"{label} must be a non-empty string, got {value!r}")
    if value in (".", "..") or "/" in value or "\\" in value or "\x00" in value:
        raise UpstreamIntegrityError(
            f"{label} must be a safe single directory component, got {value!r}"
        )
    return value


def toolchain_snapshot(repo_root: Path) -> dict[str, Any]:
    """Capture a reproducible snapshot of Python, pinned LLVM toolchains, QEMU, and env."""
    root = Path(repo_root).resolve()
    llvm_info: dict[str, dict[str, Any]] = {}
    for dir_name, clang_rel in PINNED_LLVM_TOOLCHAINS:
        tdir = root / "tools" / dir_name
        clang_bin = tdir / clang_rel
        llvm_info[dir_name] = {
            "path": str(tdir),
            "exists": tdir.is_dir(),
            "clang_path": str(clang_bin),
            "clang_exists": clang_bin.is_file(),
        }

    qemu_bin = root / "z8-qemu" / ".local" / "build" / "qemu-system-aarch64"
    qemu_exists = qemu_bin.is_file()
    qemu_info: dict[str, Any] = {
        "path": str(qemu_bin),
        "exists": qemu_exists,
        "size": qemu_bin.stat().st_size if qemu_exists else None,
        "sha256": sha256_file(qemu_bin) if qemu_exists else None,
    }

    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_executable": sys.executable,
        "llvm_toolchains": llvm_info,
        "z8_qemu": qemu_info,
        "controlled_env": dict(CONTROLLED_SUBPROCESS_ENV),
    }


def isolated_work_dir(repo_root: Path, adapter_id: str, run_id: str) -> Path:
    """Create and return an isolated work directory under `build/work/<adapter_id>/<run_id>/`.

    Refuses path traversal or any destination inside `refs/`.
    """
    safe_adapter = _validate_work_segment(adapter_id, "adapter_id")
    safe_run = _validate_work_segment(run_id, "run_id")

    root = Path(repo_root).resolve()
    work_root = (root / "build" / "work").resolve()
    refs_root = (root / "refs").resolve()
    target = (work_root / safe_adapter / safe_run).resolve()

    if not target.is_relative_to(work_root):
        raise UpstreamIntegrityError(
            f"isolated work dir {target} escapes build/work root {work_root}"
        )
    if target.is_relative_to(refs_root):
        raise UpstreamIntegrityError(
            f"isolated work dir {target} must never reside inside {refs_root}"
        )

    target.mkdir(parents=True, exist_ok=True)
    return target


class UpstreamManager:
    """Manages locked upstreams, assets, registry metadata, and integrity verification."""

    def __init__(
        self,
        repo_root: Path,
        *,
        lock_path: Path | None = None,
        registry_path: Path | None = None,
        manifests_dir: Path | None = None,
    ) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.lock_path = (
            Path(lock_path) if lock_path else self.repo_root / "upstreams" / "upstreams.lock.yaml"
        )
        self._explicit_registry = registry_path is not None
        self.registry_path = (
            Path(registry_path) if registry_path else self.repo_root / "upstreams" / "registry.yaml"
        )
        self.manifests_dir = (
            Path(manifests_dir) if manifests_dir else self.repo_root / "upstreams" / "manifests"
        )
        self.baseline: dict[str, Any] = {}
        self._upstreams: dict[str, LockedUpstream] = {}
        self._assets: dict[str, LockedAsset] = {}
        self._registry: dict[str, UpstreamRegistryEntry] = {}
        self.reload()

    def reload(self) -> None:
        self.baseline = {}
        self._upstreams.clear()
        self._assets.clear()
        self._registry.clear()

        if not self.lock_path.is_file():
            raise FileNotFoundError(f"upstreams lockfile not found: {self.lock_path}")
        lock_raw = yaml.safe_load(self.lock_path.read_text(encoding="utf-8"))
        if not isinstance(lock_raw, dict):
            raise UpstreamError(f"invalid upstreams lockfile YAML: {self.lock_path}")
        lock_schema = str(lock_raw.get("schema", ""))
        if not lock_schema.startswith("modfusion-upstreams-lock/"):
            raise UpstreamError(
                f"unsupported lockfile schema {lock_schema!r} in {self.lock_path}"
            )
        self.baseline = dict(lock_raw.get("baseline") or {})

        for item in lock_raw.get("upstreams") or ():
            up = LockedUpstream.from_dict(item)
            if up.id in self._upstreams:
                raise UpstreamError(f"duplicate upstream id in lockfile: {up.id!r}")
            self._upstreams[up.id] = up

        for item in lock_raw.get("assets") or ():
            asset = LockedAsset.from_dict(item)
            if asset.id in self._assets:
                raise UpstreamError(f"duplicate asset id in lockfile: {asset.id!r}")
            self._assets[asset.id] = asset

        if self.registry_path.is_file():
            reg_raw = yaml.safe_load(self.registry_path.read_text(encoding="utf-8"))
            if not isinstance(reg_raw, dict):
                raise UpstreamError(f"invalid upstreams registry YAML: {self.registry_path}")
            reg_schema = str(reg_raw.get("schema", ""))
            if not reg_schema.startswith("modfusion-upstreams-registry/"):
                raise UpstreamError(
                    f"unsupported registry schema {reg_schema!r} in {self.registry_path}"
                )
            for item in reg_raw.get("upstreams") or ():
                entry = UpstreamRegistryEntry.from_dict(item)
                if entry.id in self._registry:
                    raise UpstreamError(f"duplicate upstream id in registry: {entry.id!r}")
                self._registry[entry.id] = entry
        elif self._explicit_registry:
            raise FileNotFoundError(f"upstreams registry not found: {self.registry_path}")

        if self.manifests_dir.is_dir():
            for mpath in sorted(self.manifests_dir.glob("*.yaml")):
                mraw = yaml.safe_load(mpath.read_text(encoding="utf-8"))
                if not isinstance(mraw, dict):
                    raise UpstreamError(f"invalid upstream manifest YAML: {mpath}")
                mschema = str(mraw.get("schema", ""))
                if not mschema.startswith("modfusion-upstream-manifest/"):
                    raise UpstreamError(f"unsupported manifest schema {mschema!r} in {mpath}")
                uid = str(mraw["id"])
                if uid in self._upstreams:
                    locked = self._upstreams[uid]
                    if "commit" in mraw and str(mraw["commit"]).lower() != locked.commit:
                        raise UpstreamIntegrityError(
                            f"manifest {mpath} commit {mraw['commit']} != lockfile {locked.commit}"
                        )
                    if "path" in mraw and str(mraw["path"]) != locked.path:
                        raise UpstreamIntegrityError(
                            f"manifest {mpath} path {mraw['path']} != lockfile {locked.path}"
                        )
                self._merge_manifest(uid, mraw)

    def _merge_manifest(self, uid: str, mraw: dict[str, Any]) -> None:
        base = self._registry.get(uid)
        manifest_entry = UpstreamRegistryEntry.from_dict(mraw)
        if base is None:
            self._registry[uid] = manifest_entry
            return
        self._registry[uid] = UpstreamRegistryEntry(
            id=uid,
            name=base.name or manifest_entry.name,
            category=base.category or manifest_entry.category,
            integration_mechanism=base.integration_mechanism
            or manifest_entry.integration_mechanism,
            source_dependencies=base.source_dependencies or manifest_entry.source_dependencies,
            embedded_capabilities=base.embedded_capabilities
            or manifest_entry.embedded_capabilities,
            provided_capabilities=manifest_entry.provided_capabilities
            or base.provided_capabilities,
            required_toolchains=base.required_toolchains or manifest_entry.required_toolchains,
            input_artifacts=base.input_artifacts or manifest_entry.input_artifacts,
            output_artifacts=base.output_artifacts or manifest_entry.output_artifacts,
            verification_status=base.verification_status,
            role=manifest_entry.role or base.role,
            entry_points=manifest_entry.entry_points or base.entry_points,
            companion_assets=manifest_entry.companion_assets or base.companion_assets,
            verification_notes=manifest_entry.verification_notes or base.verification_notes,
            modfusion_constraints=manifest_entry.modfusion_constraints
            or base.modfusion_constraints,
        )

    def list_upstreams(self) -> list[LockedUpstream]:
        return list(self._upstreams.values())

    def get_upstream(self, upstream_id: str) -> LockedUpstream:
        if upstream_id not in self._upstreams:
            raise UpstreamError(
                f"unknown upstream {upstream_id!r}; known: {sorted(self._upstreams)}"
            )
        return self._upstreams[upstream_id]

    def list_registry_entries(self) -> list[UpstreamRegistryEntry]:
        return list(self._registry.values())

    def get_registry_entry(self, upstream_id: str) -> UpstreamRegistryEntry:
        if upstream_id not in self._registry:
            raise UpstreamError(
                f"unknown registry entry {upstream_id!r}; known: {sorted(self._registry)}"
            )
        return self._registry[upstream_id]

    def list_assets(self) -> list[LockedAsset]:
        return list(self._assets.values())

    def get_asset(self, asset_id: str) -> LockedAsset:
        if asset_id not in self._assets:
            raise UpstreamError(
                f"unknown asset {asset_id!r}; known: {sorted(self._assets)}"
            )
        return self._assets[asset_id]

    def list_available_versions(self) -> dict[str, Any]:
        """Return structured summary of all pinned upstream revisions and locked assets."""
        upstreams_info: dict[str, Any] = {}
        for up in self.list_upstreams():
            reg = self._registry.get(up.id)
            upstreams_info[up.id] = {
                "id": up.id,
                "name": reg.name if reg else up.id,
                "commit": up.commit,
                "ref": up.ref,
                "tag": up.tag,
                "version": up.tag or up.ref or up.commit[:8],
                "category": up.category,
                "license": up.license,
                "redistribution_status": up.redistribution_status.value,
                "verification_status": (
                    reg.verification_status.value if reg else EvidenceStatus.UNKNOWN.value
                ),
                "provided_capabilities": list(reg.provided_capabilities) if reg else [],
                "embedded_capabilities": list(reg.embedded_capabilities) if reg else [],
            }
        return {
            "schema": "modfusion-upstream-versions/v1",
            "baseline": dict(self.baseline),
            "upstreams": upstreams_info,
            "assets": {asset.id: asset.to_dict() for asset in self.list_assets()},
        }

    def verify_upstream(
        self, upstream_id: str, *, check_worktree: bool = True
    ) -> UpstreamCheckResult:
        upstream = self.get_upstream(upstream_id)
        return verify_git_upstream(upstream, self.repo_root, check_worktree=check_worktree)

    def verify_asset(
        self, asset_id: str, *, allow_missing_host_only: bool = False
    ) -> UpstreamCheckResult:
        asset = self.get_asset(asset_id)
        return verify_locked_asset(
            asset,
            self.repo_root,
            allow_missing_host_only=allow_missing_host_only,
        )

    def verify_all(
        self,
        *,
        check_assets: bool = True,
        allow_missing_host_only: bool = True,
        check_worktree: bool = True,
    ) -> UpstreamIntegrityReport:
        upstream_results: dict[str, UpstreamCheckResult] = {}
        asset_results: dict[str, UpstreamCheckResult] = {}
        failures: list[str] = []
        warnings: list[str] = []

        for up in self.list_upstreams():
            res = self.verify_upstream(up.id, check_worktree=check_worktree)
            upstream_results[up.id] = res
            if not res.passed:
                failures.append(f"upstream:{up.id}: {res.reason}")
            warnings.extend(res.warnings)

        if check_assets:
            for asset in self.list_assets():
                res = self.verify_asset(
                    asset.id, allow_missing_host_only=allow_missing_host_only
                )
                asset_results[asset.id] = res
                if not res.passed:
                    failures.append(f"asset:{asset.id}: {res.reason}")
                warnings.extend(res.warnings)

        return UpstreamIntegrityReport(
            passed=len(failures) == 0,
            upstream_results=upstream_results,
            asset_results=asset_results,
            failures=tuple(failures),
            warnings=tuple(warnings),
        )

    @staticmethod
    def toolchain_snapshot(repo_root: Path) -> dict[str, Any]:
        return toolchain_snapshot(repo_root)

    @staticmethod
    def isolated_work_dir(repo_root: Path, adapter_id: str, run_id: str) -> Path:
        return isolated_work_dir(repo_root, adapter_id, run_id)
