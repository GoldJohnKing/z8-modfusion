"""Standard FeatureAdapter protocol (Spec 11.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from framework.core.context import BuildContext
from framework.knowledge.locator import ResolvedTarget
from framework.modification.manifest import FeatureDescriptor
from framework.modification.models import Modification
from framework.validation.models import TestSpec, ValidationResult


@dataclass(frozen=True)
class AdapterInput:
    """Normalized input descriptor passed to any FeatureAdapter."""

    feature_id: str
    source_path: Path | None = None
    repository: str = ""
    revision: str = ""
    license: str = "UNKNOWN"
    options: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class FeatureAdapter(Protocol):
    """Unified Adapter boundary for Legacy, Binary Patch, and Upstream projects (Spec 11.2)."""

    def identify(self, source: AdapterInput) -> bool: ...

    def describe(self, source: AdapterInput) -> FeatureDescriptor: ...

    def resolve_targets(self, context: BuildContext) -> list[ResolvedTarget]: ...

    def generate_modifications(self, context: BuildContext) -> list[Modification]: ...

    def validate(self, context: BuildContext) -> list[ValidationResult]: ...

    def get_tests(self) -> list[TestSpec]: ...
