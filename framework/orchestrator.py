"""Feature-agnostic ModFusion Next Orchestrator (Spec Section 15.1).

By architectural invariant, NO concrete feature names appear in this module.
All features, profiles, and policies are discovered declaratively from repository roots.
"""

from __future__ import annotations

from pathlib import Path

from .audit.engine import AuditEngine
from .core.artifacts import FirmwareArtifact
from .core.context import BuildConfig, BuildContext, BuildResult
from .engine.transaction import PatchEngine
from .knowledge.profile import FirmwareProfile, ProfileRegistry
from .knowledge.structures import KnowledgeBase
from .modification.manifest import FeatureManager, FeatureManifest
from .modification.models import Modification
from .planner.build_plan import BuildPlan, GlobalPlanner
from .planner.resolver import ConflictPolicyStore
from .release.gates import ReleaseGateEvaluator
from .release.manifest import ReleaseManager
from .validation.engine import ValidationEngine
from .validation.models import ValidationResult


def default_repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_policies(repo_root: Path) -> ConflictPolicyStore:
    store = ConflictPolicyStore()
    conflicts_yaml = repo_root / "policies" / "conflicts.yaml"
    if conflicts_yaml.is_file():
        store.load_yaml(conflicts_yaml)
    else:
        legacy_json = repo_root / "rules" / "reconciliation.json"
        if legacy_json.is_file():
            store.load_legacy_reconciliation_json(legacy_json)
    return store


def _resolve_firmware_and_profile(
    config: BuildConfig,
    repo_root: Path,
    *,
    base_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
) -> tuple[FirmwareArtifact, FirmwareProfile, bytes | None]:
    registry = ProfileRegistry(repo_root / "firmware")
    if base_image is not None:
        artifact = FirmwareArtifact.from_bytes(
            base_image,
            filename=config.firmware_input.name,
            container_format="raw-main",
        )
        if profile_override is not None:
            return artifact, profile_override, base_image
        if config.profile != "auto":
            return artifact, registry.get(config.profile), base_image
        return artifact, registry.identify(artifact), base_image

    if config.firmware_input.is_file():
        fmt = (
            "nikon-package"
            if config.firmware_input.suffix.lower() == ".bin"
            else "raw-main"
        )
        artifact = FirmwareArtifact.from_file(config.firmware_input, container_format=fmt)
        profile = (
            profile_override
            if profile_override is not None
            else registry.identify(artifact, preferred_profile_id=config.profile)
        )
        img_bytes = config.firmware_input.read_bytes() if fmt == "raw-main" else None
        return artifact, profile, img_bytes

    # Planning without an input binary on disk is only allowed when an explicit profile is requested
    if profile_override is not None:
        profile = profile_override
    elif config.profile != "auto":
        profile = registry.get(config.profile)
    else:
        raise FileNotFoundError(
            f"firmware input not found: {config.firmware_input} "
            "(provide an existing firmware file or set an explicit firmware.profile for offline planning)"
        )
    placeholder_sha = profile.main_sha256 or profile.stock_main_sha256 or ("0" * 64)
    artifact = FirmwareArtifact(
        artifact_id=f"planned:{profile.profile_id}",
        filename=config.firmware_input.name,
        sha256=placeholder_sha,
        size=profile.main_size or profile.stock_main_size or 0,
        container_format="planned",
        firmware_identity=profile.profile_id,
    )
    return artifact, profile, None


def collect_modifications(
    *,
    feature_manager: FeatureManager,
    enabled_features: list[str],
    context: BuildContext,
) -> tuple[list[Modification], dict[str, FeatureManifest]]:
    """Collect declarative Modifications from all enabled features without mutating any image."""
    modifications: list[Modification] = []
    manifests: dict[str, FeatureManifest] = {}
    for fid in enabled_features:
        manifest = feature_manager.get_manifest(fid)
        feature_manager.check_capabilities(fid, context)
        manifests[fid] = manifest
        generator = feature_manager.load_generator(fid)
        if not generator.identify(context):
            raise RuntimeError(
                f"feature {fid!r} declined compatibility with profile {context.profile.profile_id!r}"
            )
        modifications.extend(generator.generate(context))
    return modifications, manifests


def plan_firmware(
    config: BuildConfig,
    *,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
    feature_manager: FeatureManager | None = None,
    policy_store: ConflictPolicyStore | None = None,
) -> tuple[BuildContext, BuildPlan, dict[str, FeatureManifest]]:
    """Run Steps 1..9 of the ModFusion Next data flow and return a verified BuildPlan."""
    repo_root = config.repo_root or default_repo_root()
    firmware, profile, loaded_bytes = _resolve_firmware_and_profile(
        config, repo_root, base_image=base_image, profile_override=profile_override
    )
    knowledge = KnowledgeBase.load_for_profile(profile)
    context = BuildContext(
        firmware=firmware,
        profile=profile,
        config=config,
        knowledge=knowledge,
        repo_root=repo_root,
        base_image=base_image if base_image is not None else loaded_bytes,
        stock_image=stock_image,
    )
    fm = feature_manager or FeatureManager(repo_root / "features")
    enabled = config.enabled_feature_ids()
    modifications, manifests = collect_modifications(
        feature_manager=fm, enabled_features=enabled, context=context
    )
    store = policy_store or _load_policies(repo_root)
    planner = GlobalPlanner(policy_store=store, feature_manager=fm)
    plan = planner.resolve(context=context, modifications=modifications)
    return context, plan, manifests


def build_firmware(
    config: BuildConfig,
    *,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    profile_override: FirmwareProfile | None = None,
    feature_manager: FeatureManager | None = None,
    policy_store: ConflictPolicyStore | None = None,
    extra_validation_results: list[ValidationResult] | None = None,
    deterministic_timestamp: str | None = None,
) -> BuildResult:
    """Execute the complete ModFusion Next pipeline (Spec Section 3.3 & 15.1):

    Identify -> Profile -> Features -> Modifications -> Plan -> Execute -> Audit -> Validate -> Release.
    """
    repo_root = config.repo_root or default_repo_root()
    fm = feature_manager or FeatureManager(repo_root / "features")
    context, plan, manifests = plan_firmware(
        config,
        base_image=base_image,
        stock_image=stock_image,
        profile_override=profile_override,
        feature_manager=fm,
        policy_store=policy_store,
    )

    engine = PatchEngine()
    transaction = engine.execute(context=context, plan=plan, dry_run=config.dry_run)

    audit = AuditEngine()
    validation = ValidationEngine()

    try:
        audit_report = audit.verify(transaction, plan, fail_on_error=True)

        feature_val_results: list[ValidationResult] = list(extra_validation_results or ())
        for fid in plan.feature_order:
            if fid in manifests:
                gen = fm.load_generator(fid)
                feature_val_results.extend(gen.validate(context, transaction))

        validation_report = validation.verify(
            transaction,
            plan,
            extra_results=feature_val_results,
            fail_on_error=True,
        )

        gates_path = repo_root / "policies" / "release-gates.yaml"
        gate_eval = (
            ReleaseGateEvaluator.from_yaml_file(gates_path)
            if gates_path.is_file()
            else ReleaseGateEvaluator()
        )
        release_mgr = ReleaseManager(gate_evaluator=gate_eval)
        return release_mgr.create(
            context=context,
            transaction=transaction,
            plan=plan,
            audit_report=audit_report,
            validation_report=validation_report,
            feature_manifests=manifests,
            deterministic_timestamp=deterministic_timestamp,
        )
    except Exception:
        transaction.discard()
        raise
