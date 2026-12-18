"""Compatibility Matrix and fail-closed Compatibility Resolver (Master Prompt §3.10)."""

from .matrix import (
    CombinationSpec,
    CompatibilityAssessment,
    CompatibilityMatrix,
    CompatibilityRule,
    ProfilePolicySpec,
    default_z8_compatibility_matrix,
)
from .resolver import CompatibilityResolver, generate_pairwise_cases

__all__ = [
    "CombinationSpec",
    "CompatibilityAssessment",
    "CompatibilityMatrix",
    "CompatibilityResolver",
    "CompatibilityRule",
    "ProfilePolicySpec",
    "default_z8_compatibility_matrix",
    "generate_pairwise_cases",
]
