"""Upstream Dependency Manager and integrity verification."""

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
from .manager import (
    CONTROLLED_SUBPROCESS_ENV,
    PINNED_LLVM_TOOLCHAINS,
    UpstreamManager,
    isolated_work_dir,
    toolchain_snapshot,
)

__all__ = [
    "CONTROLLED_SUBPROCESS_ENV",
    "PINNED_LLVM_TOOLCHAINS",
    "LockedAsset",
    "LockedUpstream",
    "UpstreamCheckResult",
    "UpstreamError",
    "UpstreamIntegrityError",
    "UpstreamIntegrityReport",
    "UpstreamManager",
    "UpstreamRegistryEntry",
    "isolated_work_dir",
    "toolchain_snapshot",
    "verify_git_upstream",
    "verify_locked_asset",
]
