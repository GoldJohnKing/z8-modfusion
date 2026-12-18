"""Deprecated compatibility re-export shim; canonical implementation lives in `framework.conflict`."""

from __future__ import annotations

from ..conflict.detector import ConflictDetector
from ..conflict.models import (
    LEGACY_RULE_TO_STRATEGY,
    BaseWriteInterval,
    ConflictCheckKind,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
    ConflictType,
)

__all__ = [
    "LEGACY_RULE_TO_STRATEGY",
    "BaseWriteInterval",
    "ConflictCheckKind",
    "ConflictDetector",
    "ConflictRecord",
    "ConflictResolutionRecord",
    "ConflictStrategy",
    "ConflictType",
]
