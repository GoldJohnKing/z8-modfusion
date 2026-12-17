"""Six-level Validation Architecture (V0-V5) and Compatibility Matrix (Spec Section 10)."""

from .engine import ValidationEngine, ValidationError
from .models import (
    CompatibilityEntry,
    CompatibilityMatrix,
    CompatibilityStatus,
    TestSpec,
    ValidationLevel,
    ValidationReport,
    ValidationResult,
    ValidationStatus,
)

__all__ = [
    "CompatibilityEntry",
    "CompatibilityMatrix",
    "CompatibilityStatus",
    "TestSpec",
    "ValidationEngine",
    "ValidationError",
    "ValidationLevel",
    "ValidationReport",
    "ValidationResult",
    "ValidationStatus",
]
