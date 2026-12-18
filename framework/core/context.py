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
class UpstreamSelection:
    """Pinned upstream selection declared in modfusion-config/v2."""

    revision: str
    release: str | None = None
    asset_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"revision": self.revision}
        if self.release is not None:
            data["release"] = self.release
        if self.asset_sha256 is not None:
            data["asset_sha256"] = self.asset_sha256
        return data


@dataclass(frozen=True)
class FeatureSelectionConfig:
    """User selection & options for a single feature (no low-level ordering)."""

    feature_id: str
    enabled: bool = True
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ValidationConfig:
    """Declarative validation settings (`modfusion-config/v2`)."""

    level: str = "strict"
    profile: str = "release"
    run_qemu_smoke: bool = False
    emulator: bool = False
    device: bool = False


@dataclass(frozen=True)
class OutputConfig:
    """Declarative output and release settings (`modfusion-config/v2`)."""

    directory: Path = Path("./build/next")
    include_report: bool = True
    allow_unverified_release: bool = False
    firmware_version: str = "05.01.p1"

    @property
    def output(self) -> Path:
        return self.directory


@dataclass(frozen=True)
class ReleaseConfig:
    """Release settings view aligned with OutputConfig."""

    output: Path = Path("./build/next")
    include_report: bool = True
    firmware_version: str = "05.01.p1"
    allow_unverified_release: bool = False

    @property
    def directory(self) -> Path:
        return self.output


@dataclass(frozen=True)
class BuildConfig:
    """Declarative build configuration (`modfusion-config/v2`)."""

    firmware_input: Path
    profile: str = "auto"
    upstreams: dict[str, UpstreamSelection] = field(default_factory=dict)
    features_enabled: tuple[str, ...] = ()
    feature_options: dict[str, dict[str, Any]] = field(default_factory=dict)
    features: dict[str, FeatureSelectionConfig] = field(default_factory=dict)
    integration_mode: str = "auto"
    conflict_overrides: dict[str, str] = field(default_factory=dict)
    validation: ValidationConfig = field(default_factory=ValidationConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    release: ReleaseConfig | None = None
    schema: str = "modfusion-config/v2"
    dry_run: bool = False
    repo_root: Path | None = None

    def __post_init__(self) -> None:
        # Normalize feature selections across v2 (`features_enabled` + `feature_options`) and `features` map.
        enabled_tuple = tuple(self.features_enabled)
        object.__setattr__(self, "features_enabled", enabled_tuple)

        if enabled_tuple and not self.features:
            synthesized = {
                fid: FeatureSelectionConfig(
                    feature_id=fid,
                    enabled=True,
                    options=dict(self.feature_options.get(fid, {})),
                )
                for fid in enabled_tuple
            }
            object.__setattr__(self, "features", synthesized)
        elif self.features and not enabled_tuple:
            derived_enabled = tuple(fid for fid, cfg in self.features.items() if cfg.enabled)
            object.__setattr__(self, "features_enabled", derived_enabled)
            if not self.feature_options:
                derived_opts = {
                    fid: dict(cfg.options) for fid, cfg in self.features.items() if cfg.options
                }
                object.__setattr__(self, "feature_options", derived_opts)

        # Keep `output` (v2) and `release` (helper view) synchronized.
        if self.release is None:
            object.__setattr__(
                self,
                "release",
                ReleaseConfig(
                    output=self.output.directory,
                    include_report=self.output.include_report,
                    firmware_version=self.output.firmware_version,
                    allow_unverified_release=self.output.allow_unverified_release,
                ),
            )
        elif self.output == OutputConfig():
            object.__setattr__(
                self,
                "output",
                OutputConfig(
                    directory=self.release.output,
                    include_report=self.release.include_report,
                    allow_unverified_release=self.release.allow_unverified_release,
                    firmware_version=self.release.firmware_version,
                ),
            )

    def enabled_feature_ids(self) -> list[str]:
        if self.features_enabled:
            return list(self.features_enabled)
        return [fid for fid, cfg in self.features.items() if cfg.enabled]


@dataclass
class BuildContext:
    """Shared read-only context passed to Adapters, Composers, Planners, and Validators."""

    firmware: FirmwareArtifact
    profile: FirmwareProfile
    config: BuildConfig
    knowledge: KnowledgeBase
    repo_root: Path
    base_image: bytes | None = None
    stock_image: bytes | None = None
    options: dict[str, Any] = field(default_factory=dict)

    def feature_options(self, feature_id: str) -> dict[str, Any]:
        if feature_id in self.config.feature_options:
            return dict(self.config.feature_options[feature_id])
        sel = self.config.features.get(feature_id)
        if sel is not None:
            return dict(sel.options)
        return {}

    def working_image_view(self) -> bytes:
        """Return immutable unpacked MAIN baseline bytes for read-only inspection/location.

        NEVER falls back to reading raw container bytes from `self.firmware.path`
        (which may be an encrypted `.bin` package).
        """
        if self.base_image is not None:
            return self.base_image
        if self.stock_image is not None:
            return self.stock_image
        raise RuntimeError("no unpacked MAIN image available in BuildContext")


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
