"""Global Modification Planner: Dependency DAG, BuildPlan, and conflict shims."""

from .build_plan import (
    BuildPlan,
    GlobalPlanner,
    PlannedStep,
    PlanningError,
    StepDisposition,
)
from .conflicts import (
    LEGACY_RULE_TO_STRATEGY,
    BaseWriteInterval,
    ConflictCheckKind,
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
    "BaseWriteInterval",
    "BuildPlan",
    "ConflictCheckKind",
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
    "StepDisposition",
]
