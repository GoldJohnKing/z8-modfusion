"""16-check ConflictDetector, 5-state ConflictResolver, and ConflictPolicyStore (Master Prompt §3.14)."""

from .detector import (
    ARM64_BRANCH_RANGE,
    ConflictDetector,
    extract_new_bytes,
    extract_old_bytes,
    has_semantic_contradiction,
    is_strict_identical,
)
from .models import (
    CHECK_KIND_TO_CONFLICT_TYPE,
    LEGACY_RULE_TO_STRATEGY,
    BaseWriteInterval,
    ConflictCheckKind,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
    ConflictType,
)
from .resolver import (
    ConflictPolicyStore,
    ConflictResolutionError,
    ConflictResolver,
    ResolvedConflictOutcome,
)

__all__ = [
    "ARM64_BRANCH_RANGE",
    "CHECK_KIND_TO_CONFLICT_TYPE",
    "LEGACY_RULE_TO_STRATEGY",
    "BaseWriteInterval",
    "ConflictCheckKind",
    "ConflictDetector",
    "ConflictPolicyStore",
    "ConflictRecord",
    "ConflictResolutionError",
    "ConflictResolutionRecord",
    "ConflictResolver",
    "ConflictStrategy",
    "ConflictType",
    "ResolvedConflictOutcome",
    "extract_new_bytes",
    "extract_old_bytes",
    "has_semantic_contradiction",
    "is_strict_identical",
]
