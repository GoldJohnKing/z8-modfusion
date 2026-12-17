"""FENESTRA Pure EL1 feature generator declaring its text-resolver hook participation."""

from __future__ import annotations

from framework.core.context import BuildContext
from framework.knowledge.locator import LocatorMethod
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticEffects,
    TargetSpec,
)
from framework.modification.operations import HookInstall
from framework.validation.models import TestSpec, ValidationLevel


def generate(context: BuildContext) -> list[Modification]:
    prov = Provenance(
        source_project="fenestra-z8",
        source_revision=context.profile.source_revision or "c027a6b64e8c37a64be4e6976674aace52ad90f4",
        source_repository="https://github.com/YCX81/fenestra-z8",
        license="CC-BY-NC-SA-4.0",
        analysis_references=("BASELINE.md", "docs/analysis/chain-0x4032e130.md"),
        evidence_ids=("device:0xF9CAEA98",),
    )
    return [
        Modification(
            modification_id="fenestra.hook.text_resolver",
            feature_id="fenestra",
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id="nikon.text.resolver",
                size=4,
            ),
            operation=HookInstall(
                hook_id="hook.text.resolver_chain",
                mode="CHAIN",
                handler_name="fenestra_text_handler",
                priority=300,
                target_symbol="nikon.text.resolver",
                preserve_original=True,
                preserve_registers=True,
                preserve_stack=True,
                restore_control_flow=True,
            ),
            constraints=("capability:pure-el1-fenestra",),
            conflict_policy="CHAIN",
            provenance=prov,
            verification=("text-chain-tail-check",),
            effects=SemanticEffects(reads=("ui.string_id",)),
            priority=30,
            tag="fenestra-text-chain-tail",
        )
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="fenestra.text.chain_tail",
            feature_id="fenestra",
            level=ValidationLevel.V2,
            applies_to_profiles=("nikon-z8-c3.11-fenestra-r31", "nikon-z8-c3.11-fenestra-r32"),
            scope_tags=("hook",),
            assertions=("handler-reachable", "stock-continuation-intact"),
        )
    ]
