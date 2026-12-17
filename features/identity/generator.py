"""Terminal Identity feature generator (sole owner of IdentityUpdate per Spec 4.6)."""

from __future__ import annotations

from framework.core.context import BuildContext
from framework.knowledge.locator import LocatorMethod
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import IdentityUpdate
from framework.validation.models import TestSpec, ValidationLevel


def generate(context: BuildContext) -> list[Modification]:
    opts = context.feature_options("identity")
    ver = str(opts.get("firmware_version", context.config.release.firmware_version))
    prov = Provenance(
        source_project="z8-modfusion",
        source_revision="main",
        source_repository="https://github.com/GoldJohnKing/z8-modfusion",
        license="AGPL-3.0-only",
        analysis_references=("src/z8aio/identity.py",),
        evidence_ids=("device:0xF9CAEA98",),
    )
    return [
        Modification(
            modification_id="identity.terminal.stamp",
            feature_id="identity",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="identity.build_id",
                size=4,
            ),
            operation=IdentityUpdate(
                firmware_version=ver,
                stamp_build_id=True,
                stamp_tail_banner=True,
                guard_crc16_neighborhood=True,
            ),
            constraints=("capability:aarch64",),
            conflict_policy="OVERRIDE",
            provenance=prov,
            verification=("build-id-self-consistent", "crc16-neighborhood-preserved"),
            priority=1000,
            tag="identity:terminal",
        )
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="identity.build_id.consistency",
            feature_id="identity",
            level=ValidationLevel.V1,
            scope_tags=("identity",),
            assertions=("build-id-matches-zeroed-sha256", "crc16-hood-intact"),
        )
    ]
