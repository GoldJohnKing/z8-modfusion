"""Integration Layer core models, dynamic revision resolver, and composer protocol (Master Prompt §3.12)."""

from __future__ import annotations

import subprocess
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from importlib import metadata as importlib_metadata
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from ..adapter.base import AdapterOutput
    from ..capability.registry import CapabilityRegistry
    from ..knowledge.profile import FirmwareProfile
    from ..knowledge.structures import KnowledgeBase
    from ..modification.models import Modification
    from ..modification.registry import UnifiedModificationRegistry
    from ..resources.code_allocator import CodeAllocator
    from ..resources.id_allocator import IdAllocation, IdAllocator
    from ..resources.registry import Allocation


class IntegrationError(RuntimeError):
    """Fail-closed error raised when Integration Layer validation, ordering, or composition fails."""


_REVISION_CACHE: dict[Path, str] = {}


def resolve_modfusion_revision(repo_root: Path | None = None) -> str:
    """Resolve current ModFusion revision dynamically from git HEAD or package metadata.

    NEVER returns a hardcoded branch name such as ``"main"``.
    """
    root = (
        Path(repo_root).resolve()
        if repo_root is not None
        else Path(__file__).resolve().parents[2]
    )
    cached = _REVISION_CACHE.get(root)
    if cached is not None:
        return cached

    if (root / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                check=False,
                timeout=5,
            )
            sha = proc.stdout.strip()
            if proc.returncode == 0 and len(sha) == 40 and all(
                c in "0123456789abcdefABCDEF" for c in sha
            ):
                _REVISION_CACHE[root] = sha.lower()
                return _REVISION_CACHE[root]
        except (OSError, subprocess.SubprocessError):
            pass

    try:
        pkg_ver = importlib_metadata.version("z8aio").strip()
        if pkg_ver:
            _REVISION_CACHE[root] = pkg_ver
            return pkg_ver
    except importlib_metadata.PackageNotFoundError:
        pass

    fallback = "0.1.0-local"
    _REVISION_CACHE[root] = fallback
    return fallback


def _as_str_tuple(raw: Any) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        val = raw.strip()
        return (val,) if val else ()
    return tuple(str(item).strip() for item in raw if str(item).strip())


def _normalize_resource_requirements(raw: Any) -> tuple[dict[str, Any], ...]:
    if not raw:
        return ()
    if isinstance(raw, Mapping):
        return (dict(raw),)
    out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, Mapping):
            raise IntegrationError(f"resource_requirements entry must be a mapping, got {item!r}")
        out.append(dict(item))
    return tuple(out)


@dataclass(frozen=True)
class IntegrationSpec:
    """Declarative Integration metadata loaded from ``integration/registry/integrations.yaml``."""

    integration_id: str
    problem_solved: str
    involved_upstreams: tuple[str, ...]
    required_capabilities: tuple[str, ...]
    strategy: str
    replaces_upstream_mods: bool
    alters_upstream_behavior: bool
    behavior_change_notes: str
    resource_requirements: tuple[dict[str, Any], ...]
    validation_requirements: tuple[str, ...]
    mandatory_when_features: tuple[str, ...]
    composer_module: str
    depends_on_integrations: tuple[str, ...] = ()
    capability_id: str | None = None
    execution_order: int = 100
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.integration_id or not isinstance(self.integration_id, str):
            raise IntegrationError(
                f"IntegrationSpec.integration_id must be a non-empty string, got {self.integration_id!r}"
            )
        if not self.problem_solved or not isinstance(self.problem_solved, str):
            raise IntegrationError(
                f"IntegrationSpec {self.integration_id!r} requires non-empty problem_solved"
            )
        if not self.strategy or not isinstance(self.strategy, str):
            raise IntegrationError(
                f"IntegrationSpec {self.integration_id!r} requires non-empty strategy"
            )
        if not self.composer_module or not isinstance(self.composer_module, str):
            raise IntegrationError(
                f"IntegrationSpec {self.integration_id!r} requires non-empty composer_module"
            )
        object.__setattr__(self, "involved_upstreams", _as_str_tuple(self.involved_upstreams))
        object.__setattr__(self, "required_capabilities", _as_str_tuple(self.required_capabilities))
        object.__setattr__(self, "replaces_upstream_mods", bool(self.replaces_upstream_mods))
        object.__setattr__(self, "alters_upstream_behavior", bool(self.alters_upstream_behavior))
        object.__setattr__(self, "behavior_change_notes", str(self.behavior_change_notes or ""))
        object.__setattr__(
            self,
            "resource_requirements",
            _normalize_resource_requirements(self.resource_requirements),
        )
        object.__setattr__(
            self, "validation_requirements", _as_str_tuple(self.validation_requirements)
        )
        object.__setattr__(
            self, "mandatory_when_features", _as_str_tuple(self.mandatory_when_features)
        )
        object.__setattr__(
            self, "depends_on_integrations", _as_str_tuple(self.depends_on_integrations)
        )
        object.__setattr__(self, "evidence_refs", _as_str_tuple(self.evidence_refs))
        if self.integration_id in self.depends_on_integrations:
            raise IntegrationError(
                f"IntegrationSpec {self.integration_id!r} cannot depend on itself"
            )
        cap_id = (
            str(self.capability_id).strip()
            if self.capability_id
            else f"integration.{self.integration_id}"
        )
        object.__setattr__(self, "capability_id", cap_id)

    def is_mandatory_for(self, enabled_features: Collection[str]) -> bool:
        """Return True iff every feature in ``mandatory_when_features`` is enabled."""
        if not self.mandatory_when_features:
            return False
        enabled_set = set(enabled_features)
        return all(fid in enabled_set for fid in self.mandatory_when_features)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> IntegrationSpec:
        required_keys = (
            "integration_id",
            "problem_solved",
            "involved_upstreams",
            "required_capabilities",
            "strategy",
            "replaces_upstream_mods",
            "alters_upstream_behavior",
            "behavior_change_notes",
            "resource_requirements",
            "validation_requirements",
            "mandatory_when_features",
            "composer_module",
        )
        missing = [k for k in required_keys if k not in data]
        if missing:
            raise IntegrationError(
                f"IntegrationSpec missing required field(s) {missing}: {data.get('integration_id')!r}"
            )
        return cls(
            integration_id=str(data["integration_id"]),
            problem_solved=str(data["problem_solved"]),
            involved_upstreams=_as_str_tuple(data["involved_upstreams"]),
            required_capabilities=_as_str_tuple(data["required_capabilities"]),
            strategy=str(data["strategy"]),
            replaces_upstream_mods=bool(data["replaces_upstream_mods"]),
            alters_upstream_behavior=bool(data["alters_upstream_behavior"]),
            behavior_change_notes=str(data.get("behavior_change_notes") or ""),
            resource_requirements=_normalize_resource_requirements(data["resource_requirements"]),
            validation_requirements=_as_str_tuple(data["validation_requirements"]),
            mandatory_when_features=_as_str_tuple(data["mandatory_when_features"]),
            composer_module=str(data["composer_module"]),
            depends_on_integrations=_as_str_tuple(data.get("depends_on_integrations")),
            capability_id=data.get("capability_id"),
            execution_order=int(data.get("execution_order", 100)),
            evidence_refs=_as_str_tuple(data.get("evidence_refs")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "integration_id": self.integration_id,
            "capability_id": self.capability_id,
            "problem_solved": self.problem_solved,
            "involved_upstreams": list(self.involved_upstreams),
            "required_capabilities": list(self.required_capabilities),
            "strategy": self.strategy,
            "replaces_upstream_mods": self.replaces_upstream_mods,
            "alters_upstream_behavior": self.alters_upstream_behavior,
            "behavior_change_notes": self.behavior_change_notes,
            "resource_requirements": [dict(r) for r in self.resource_requirements],
            "validation_requirements": list(self.validation_requirements),
            "mandatory_when_features": list(self.mandatory_when_features),
            "depends_on_integrations": list(self.depends_on_integrations),
            "composer_module": self.composer_module,
            "execution_order": self.execution_order,
            "evidence_refs": list(self.evidence_refs),
        }


@dataclass
class IntegrationContext:
    """Context provided to IntegrationComposers during Integration Layer execution.

    All firmware baseline images (``stock_main``, ``base_main``), adapter outputs,
    and feature options are read-only. ``working_preview`` is a mutable scratch
    buffer used ONLY to compute post-placement preimages during integration; it is
    NEVER treated as final release firmware (all final writes execute exclusively
    through Unified Patch Engine).
    """

    repo_root: Path
    profile: FirmwareProfile
    knowledge: KnowledgeBase
    stock_main: bytes | None = None
    base_main: bytes | None = None
    working_preview: bytearray | None = None
    code_allocator: CodeAllocator | None = None
    id_allocator: IdAllocator | None = None
    registry: UnifiedModificationRegistry | None = None
    adapter_outputs: Mapping[str, AdapterOutput] = field(default_factory=dict)
    enabled_features: frozenset[str] = frozenset()
    feature_options: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    shared_state: dict[str, Any] = field(default_factory=dict)
    capability_registry: CapabilityRegistry | None = None
    disabled_integrations: frozenset[str] = frozenset()
    integration_mode: str = "auto"
    enabled_integrations: frozenset[str] | None = None

    def __post_init__(self) -> None:
        from ..modification.registry import UnifiedModificationRegistry

        self.repo_root = Path(self.repo_root).resolve()
        if isinstance(self.stock_main, bytearray):
            self.stock_main = bytes(self.stock_main)
        if isinstance(self.base_main, bytearray):
            self.base_main = bytes(self.base_main)
        if self.working_preview is not None and not isinstance(self.working_preview, bytearray):
            self.working_preview = bytearray(self.working_preview)
        if self.registry is None:
            self.registry = UnifiedModificationRegistry()
        self.adapter_outputs = MappingProxyType(dict(self.adapter_outputs))
        self.enabled_features = frozenset(str(f) for f in self.enabled_features)
        self.feature_options = MappingProxyType(
            {
                str(k): MappingProxyType(dict(v))
                for k, v in self.feature_options.items()
            }
        )
        self.disabled_integrations = frozenset(str(i) for i in self.disabled_integrations)
        if self.enabled_integrations is not None:
            self.enabled_integrations = frozenset(str(i) for i in self.enabled_integrations)

    def get_feature_options(self, feature_id: str) -> dict[str, Any]:
        opts = self.feature_options.get(feature_id)
        return dict(opts) if opts is not None else {}

    def ensure_working_preview(self) -> bytearray:
        """Return mutable scratch preview buffer initialized from ``base_main`` or ``stock_main``."""
        if self.working_preview is None:
            source = self.base_main if self.base_main is not None else self.stock_main
            if source is None:
                raise IntegrationError(
                    "cannot initialize working_preview: neither base_main nor stock_main is loaded"
                )
            self.working_preview = bytearray(source)
        return self.working_preview

    def preview_snapshot(self) -> bytes | None:
        """Return an immutable snapshot of the current preview or baseline image."""
        if self.working_preview is not None:
            return bytes(self.working_preview)
        if self.base_main is not None:
            return self.base_main
        return self.stock_main


@dataclass(frozen=True)
class IntegrationOutcome:
    """Immutable result produced by an IntegrationComposer."""

    integration_id: str
    modifications: tuple[Modification, ...] = ()
    superseded_mod_ids: tuple[str, ...] = ()
    allocations: tuple[Allocation, ...] = ()
    id_allocations: tuple[IdAllocation, ...] = ()
    notes: tuple[str, ...] = ()
    audit_metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.integration_id:
            raise IntegrationError("IntegrationOutcome.integration_id must be non-empty")
        object.__setattr__(self, "modifications", tuple(self.modifications))
        object.__setattr__(
            self, "superseded_mod_ids", tuple(str(x) for x in self.superseded_mod_ids)
        )
        object.__setattr__(self, "allocations", tuple(self.allocations))
        object.__setattr__(self, "id_allocations", tuple(self.id_allocations))
        object.__setattr__(self, "notes", tuple(str(x) for x in self.notes))
        object.__setattr__(self, "audit_metadata", dict(self.audit_metadata or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "integration_id": self.integration_id,
            "modification_ids": [m.modification_id for m in self.modifications],
            "superseded_mod_ids": list(self.superseded_mod_ids),
            "allocations": [a.to_dict() for a in self.allocations],
            "id_allocations": [i.to_dict() for i in self.id_allocations],
            "notes": list(self.notes),
            "audit_metadata": dict(self.audit_metadata),
        }


@runtime_checkable
class IntegrationComposer(Protocol):
    """Protocol implemented by every declarative ModFusion Integration Composer."""

    spec: IntegrationSpec

    def is_applicable(self, ctx: IntegrationContext) -> bool: ...

    def compose(self, ctx: IntegrationContext) -> IntegrationOutcome: ...
