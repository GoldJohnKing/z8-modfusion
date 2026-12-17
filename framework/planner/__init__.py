"""Global Modification Planner: Dependency DAG, Conflict Detection/Resolution, and BuildPlan."""

from .build_plan import BuildPlan, GlobalPlanner, PlannedStep, PlanningError
from .conflicts import (
    LEGACY_RULE_TO_STRATEGY,
    ConflictDetector,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
    ConflictType,
)
from .dependencies import (
    DependencyError,
    FeatureDependencyPlanner,
    ModificationDependencyPlanner,
)
from .resolver import (
    ConflictPolicyStore,
    ConflictResolutionError,
    ConflictResolver,
    ResolvedConflictOutcome,
)

__all__ = [
    "LEGACY_RULE_TO_STRATEGY",
    "BuildPlan",
    "ConflictDetector",
    "ConflictPolicyStore",
    "ConflictRecord",
    "ConflictResolutionError",
    "ConflictResolutionRecord",
    "ConflictResolver",
    "ConflictStrategy",
    "ConflictType",
    "DependencyError",
    "FeatureDependencyPlanner",
    "GlobalPlanner",
    "ModificationDependencyPlanner",
    "PlannedStep",
    "PlanningError",
    "ResolvedConflictOutcome",
]
