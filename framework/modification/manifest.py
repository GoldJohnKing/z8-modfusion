"""Feature Manifest schema, FeatureGenerator protocol, and FeatureManager (Spec Section 5)."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

import yaml

from ..core.artifacts import LicenseStatus

if TYPE_CHECKING:
    from ..core.context import BuildContext
    from ..validation.models import TestSpec, ValidationResult
    from .models import Modification


@dataclass(frozen=True)
class FeatureSource:
    repository: str = ""
    revision: str = ""
    license: str = "UNKNOWN"
    redistribution_status: LicenseStatus = LicenseStatus.UNKNOWN
    embedded_assets: tuple[str, ...] = ()
    binary_payload_origin: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> FeatureSource:
        if not data:
            return cls()
        redist_raw = data.get("redistribution_status") or LicenseStatus.UNKNOWN.value
        return cls(
            repository=str(data.get("repository", "")),
            revision=str(data.get("revision", "")),
            license=str(data.get("license", "UNKNOWN")),
            redistribution_status=LicenseStatus(str(redist_raw)),
            embedded_assets=tuple(str(x) for x in (data.get("embedded_assets") or ())),
            binary_payload_origin=str(data.get("binary_payload_origin", "")),
        )


@dataclass(frozen=True)
class FeatureDependencies:
    requires: tuple[str, ...] = ()
    optional: tuple[str, ...] = ()
    conflicts: tuple[str, ...] = ()
    after: tuple[str, ...] = ()
    before: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> FeatureDependencies:
        if not data:
            return cls()
        return cls(
            requires=tuple(str(x) for x in (data.get("requires") or ())),
            optional=tuple(str(x) for x in (data.get("optional") or ())),
            conflicts=tuple(str(x) for x in (data.get("conflicts") or ())),
            after=tuple(str(x) for x in (data.get("after") or ())),
            before=tuple(str(x) for x in (data.get("before") or ())),
        )


@dataclass(frozen=True)
class FeatureResourceRequest:
    resource_id: str
    kind: str  # code | data | string_id | menu_id | model_slot
    size: int = 0
    alignment: int = 16
    executable: bool = False
    preferred_va: int | None = None
    count: int = 1


@dataclass(frozen=True)
class FeatureDescriptor:
    """Lightweight summary returned by FeatureGenerator.describe()."""

    feature_id: str
    name: str
    version: str
    category: str
    source: FeatureSource
    supported_profiles: tuple[str, ...] = ()
    capabilities_required: tuple[str, ...] = ()


@dataclass(frozen=True)
class FeatureManifest:
    """Declarative feature specification loaded from features/<id>/feature.yaml (Spec 5.2)."""

    schema: str
    feature_id: str
    name: str
    version: str
    category: str
    description: str = ""
    source: FeatureSource = field(default_factory=FeatureSource)
    compatible_profiles: tuple[str, ...] = ()
    dependencies: FeatureDependencies = field(default_factory=FeatureDependencies)
    capabilities_required: tuple[str, ...] = ()
    generator_module: str | None = None
    generator_entrypoint: str = "generate"
    validation_required: tuple[str, ...] = ()
    resources: tuple[FeatureResourceRequest, ...] = ()
    feature_dir: Path | None = None

    def descriptor(self) -> FeatureDescriptor:
        return FeatureDescriptor(
            feature_id=self.feature_id,
            name=self.name,
            version=self.version,
            category=self.category,
            source=self.source,
            supported_profiles=self.compatible_profiles,
            capabilities_required=self.capabilities_required,
        )

    def supports_profile(self, profile_id: str) -> bool:
        return not self.compatible_profiles or profile_id in self.compatible_profiles

    @classmethod
    def from_yaml_file(cls, path: Path) -> FeatureManifest:
        p = Path(path).resolve()
        raw = yaml.safe_load(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise TypeError(f"invalid feature manifest YAML: {p}")
        schema = str(raw.get("schema", ""))
        if not schema.startswith("modfusion-feature/"):
            raise ValueError(f"unsupported feature schema {schema!r} in {p}")

        feat = raw["feature"]
        compat = raw.get("compatibility") or {}
        caps = raw.get("capabilities") or {}
        gen = raw.get("generator") or {}
        val = raw.get("validation") or {}
        res_raw = raw.get("resources") or {}

        res_list: list[FeatureResourceRequest] = []
        for rkind, items in res_raw.items():
            for item in items or []:
                pref = item.get("preferred_va")
                res_list.append(
                    FeatureResourceRequest(
                        resource_id=str(item["id"]),
                        kind=str(rkind),
                        size=int(item.get("size", 0)),
                        alignment=int(item.get("alignment", 16)),
                        executable=bool(item.get("executable", rkind == "code")),
                        preferred_va=int(pref, 0) if isinstance(pref, str) else pref,
                        count=int(item.get("count", 1)),
                    )
                )

        return cls(
            schema=schema,
            feature_id=str(feat["id"]),
            name=str(feat["name"]),
            version=str(feat.get("version", "0.1.0")),
            category=str(feat.get("category", "general")),
            description=str(feat.get("description", "")),
            source=FeatureSource.from_dict(raw.get("source")),
            compatible_profiles=tuple(str(x) for x in (compat.get("profiles") or ())),
            dependencies=FeatureDependencies.from_dict(raw.get("dependencies")),
            capabilities_required=tuple(str(x) for x in (caps.get("requires") or ())),
            generator_module=gen.get("module"),
            generator_entrypoint=str(gen.get("entrypoint", "generate")),
            validation_required=tuple(str(x) for x in (val.get("required") or ())),
            resources=tuple(res_list),
            feature_dir=p.parent,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "feature": {
                "id": self.feature_id,
                "name": self.name,
                "version": self.version,
                "category": self.category,
                "description": self.description,
            },
            "source": {
                "repository": self.source.repository,
                "revision": self.source.revision,
                "license": self.source.license,
                "redistribution_status": self.source.redistribution_status.value,
            },
            "compatibility": {"profiles": list(self.compatible_profiles)},
            "dependencies": {
                "requires": list(self.dependencies.requires),
                "optional": list(self.dependencies.optional),
                "conflicts": list(self.dependencies.conflicts),
            },
            "capabilities": {"requires": list(self.capabilities_required)},
            "validation": {"required": list(self.validation_required)},
        }


@runtime_checkable
class FeatureGenerator(Protocol):
    """Standard Feature Generator contract (Spec 5.4)."""

    def identify(self, context: BuildContext) -> bool: ...

    def describe(self, context: BuildContext) -> FeatureDescriptor: ...

    def generate(self, context: BuildContext) -> list[Modification]: ...

    def validate(self, context: BuildContext, result: Any) -> list[ValidationResult]: ...

    def get_tests(self) -> list[TestSpec]: ...


class _CallableGeneratorAdapter:
    """Wraps a plain module `generate(context)` function into a full FeatureGenerator."""

    def __init__(self, manifest: FeatureManifest, mod: Any) -> None:
        self._manifest = manifest
        self._mod = mod
        self._fn = getattr(mod, manifest.generator_entrypoint)

    def identify(self, context: BuildContext) -> bool:
        if hasattr(self._mod, "identify"):
            return bool(self._mod.identify(context))
        return self._manifest.supports_profile(context.profile.profile_id)

    def describe(self, context: BuildContext) -> FeatureDescriptor:
        if hasattr(self._mod, "describe"):
            return self._mod.describe(context)
        return self._manifest.descriptor()

    def generate(self, context: BuildContext) -> list[Modification]:
        return list(self._fn(context))

    def validate(self, context: BuildContext, result: Any) -> list[ValidationResult]:
        if hasattr(self._mod, "validate"):
            return list(self._mod.validate(context, result))
        return []

    def get_tests(self) -> list[TestSpec]:
        if hasattr(self._mod, "get_tests"):
            return list(self._mod.get_tests())
        return []


class FeatureManager:
    """Discovers, validates, and loads Feature Modules from `features/`."""

    def __init__(self, features_root: Path) -> None:
        self.features_root = Path(features_root)
        self._manifests: dict[str, FeatureManifest] = {}
        self._generators: dict[str, FeatureGenerator] = {}
        self.reload()

    def reload(self) -> None:
        self._manifests.clear()
        self._generators.clear()
        if not self.features_root.is_dir():
            return
        for path in sorted(self.features_root.glob("*/feature.yaml")):
            manifest = FeatureManifest.from_yaml_file(path)
            if manifest.feature_id in self._manifests:
                raise ValueError(f"duplicate feature_id: {manifest.feature_id}")
            self._manifests[manifest.feature_id] = manifest

    def register_manifest(
        self,
        manifest: FeatureManifest,
        generator: FeatureGenerator | None = None,
    ) -> None:
        if manifest.feature_id in self._manifests:
            raise ValueError(f"duplicate feature_id: {manifest.feature_id}")
        self._manifests[manifest.feature_id] = manifest
        if generator is not None:
            self._generators[manifest.feature_id] = generator

    def list_features(self) -> list[FeatureManifest]:
        return [self._manifests[k] for k in sorted(self._manifests)]

    def get_manifest(self, feature_id: str) -> FeatureManifest:
        if feature_id not in self._manifests:
            raise KeyError(
                f"unknown feature {feature_id!r}; available: {sorted(self._manifests)}"
            )
        return self._manifests[feature_id]

    def load_generator(self, feature_id: str) -> FeatureGenerator:
        if feature_id in self._generators:
            return self._generators[feature_id]
        manifest = self.get_manifest(feature_id)
        if not manifest.generator_module or manifest.feature_dir is None:
            raise RuntimeError(f"feature {feature_id!r} defines no generator module")
        mod_path = manifest.feature_dir / manifest.generator_module
        if not mod_path.is_file():
            raise FileNotFoundError(
                f"generator module {mod_path} missing for feature {feature_id!r}"
            )
        mod_name = f"modfusion_feature_{feature_id.replace('-', '_').replace('.', '_')}"
        spec = importlib.util.spec_from_file_location(mod_name, mod_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"cannot load generator module {mod_path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        entry = getattr(mod, manifest.generator_entrypoint)
        if isinstance(entry, type):
            gen: FeatureGenerator = entry(manifest)
        elif isinstance(entry, FeatureGenerator):
            gen = entry
        else:
            gen = _CallableGeneratorAdapter(manifest, mod)
        self._generators[feature_id] = gen
        return gen

    def check_capabilities(
        self,
        feature_id: str,
        context: BuildContext,
        *,
        available_capabilities: set[str] | frozenset[str] | None = None,
    ) -> None:
        manifest = self.get_manifest(feature_id)
        if not manifest.supports_profile(context.profile.profile_id):
            raise RuntimeError(
                f"feature {feature_id!r} is not compatible with profile {context.profile.profile_id!r}"
            )
        extra_caps = set(available_capabilities or ()) | set(context.config.enabled_feature_ids())
        missing = [
            cap
            for cap in manifest.capabilities_required
            if not context.profile.has_capability(cap) and cap not in extra_caps
        ]
        if missing:
            raise RuntimeError(
                f"feature {feature_id!r} requires missing capabilities {missing} "
                f"on {context.profile.profile_id!r}"
            )
