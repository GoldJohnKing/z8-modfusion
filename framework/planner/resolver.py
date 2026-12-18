"""Deprecated compatibility re-export shim; canonical implementation lives in `framework.conflict`."""

from __future__ import annotations

from ..conflict.resolver import (
    ConflictPolicyStore,
    ConflictResolutionError,
    ConflictResolver,
    ResolvedConflictOutcome,
)

__all__ = [
    "ConflictPolicyStore",
    "ConflictResolutionError",
    "ConflictResolver",
    "ResolvedConflictOutcome",
]
