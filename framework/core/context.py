"""Build configuration, execution context, and build result models."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..audit.engine import AuditReport
    from ..engine.writeset import Write
    from ..knowledge.profile import FirmwareProfile
    from ..knowledge.structures import KnowledgeBase
    from ..planner.build_plan import BuildPlan
    from ..provenance.graph import ProvenanceGraph
    from ..release.manifest import BuildManifest
    from ..validation.models import ValidationReport
    from .artifacts import FirmwareArtifact


@dataclass(frozen=True)
class FeatureSelectionConfig:
    """User selection & options for a single feature (no low-level ordering)."""

    feature_id: str
    enabled: bool = True
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationConfig:
    profile: str = "release"
    emulator: bool = False
    device: bool = False


@dataclass(frozen=True)
class ReleaseConfig:
    output: Path = Path("./build/next")
    include_report: bool = True
    firmware_version: str = "05.01.p1"
    allow_unverified_release: bool = False


@dataclass(frozen=True)
class BuildConfig:
    """Declarative build configuration (modfusion-config/v1)."""

    firmware_input: Path
    profile: str = "auto"
    features: dict[str, FeatureSelectionConfig] = field(default_factory=dict)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    release: ReleaseConfig = field(default_factory=ReleaseConfig)
    schema: str = "modfusion-config/v1"
    dry_run: bool = False
    repo_root: Path | None = None

    def enabled_feature_ids(self) -> list[str]:
        return [fid for fid, cfg in self.features.items() if cfg.enabled]


@dataclass
class BuildContext:
    """Shared read-only context passed to Feature Generators, Planners, and Validators."""

    firmware: FirmwareArtifact
    profile: FirmwareProfile
    config: BuildConfig
    knowledge: KnowledgeBase
    repo_root: Path
    base_image: bytes | None = None
    stock_image: bytes | None = None
    options: dict[str, Any] = field(default_factory=dict)

    def feature_options(self, feature_id: str) -> dict[str, Any]:
        sel = self.config.features.get(feature_id)
        if sel is None:
            return {}
        return dict(sel.options)

    def working_image_view(self) -> bytes:
        """Return immutable baseline bytes for read-only inspection/location."""
        if self.base_image is not None:
            return self.base_image
        if self.stock_image is not None:
            return self.stock_image
        if self.firmware.path is not None and self.firmware.path.is_file():
            return self.firmware.path.read_bytes()
        raise RuntimeError(
            f"no binary image loaded in BuildContext for profile {self.profile.profile_id}"
        )


@dataclass
class BuildResult:
    """Outcome of executing a BuildPlan through the Patch Engine, Audit, and Validation."""

    build_id: int | None
    profile_id: str
    dry_run: bool
    plan: BuildPlan
    output_image: bytes | None
    output_dir: Path | None
    applied_writes: list[Write] = field(default_factory=list)
    skipped_writes: list[Write] = field(default_factory=list)
    idempotent_writes: list[Write] = field(default_factory=list)
    audit_report: AuditReport | None = None
    validation_report: ValidationReport | None = None
    provenance_graph: ProvenanceGraph | None = None
    manifest: BuildManifest | None = None
    artifacts: dict[str, Path] = field(default_factory=dict)
