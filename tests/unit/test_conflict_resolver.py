"""Unit tests for Stage 5.2: 16-check ConflictDetector, 5-state ConflictResolver, and conflicts.yaml v2."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from framework.conflict import (
    BaseWriteInterval,
    ConflictCheckKind,
    ConflictDetector,
    ConflictPolicyStore,
    ConflictRecord,
    ConflictResolutionError,
    ConflictResolutionRecord,
    ConflictResolver,
    ConflictStrategy,
)
from framework.core.artifacts import (
    Address,
    AddressSpace,
    ConflictClassification,
    ModificationSourceType,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification import (
    ByteWrite,
    CodeInjection,
    CodeRelocation,
    Hook,
    InstructionPatch,
    Modification,
    RelativeBranchModification,
    ResourceReferenceModification,
    SemanticEffects,
    SemanticInvariants,
    StructureFieldModification,
    TargetSpec,
    Trampoline,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
VA_BASE = 0x40160000


def _rt(
    offset: int,
    size: int = 4,
    *,
    symbol_id: str | None = None,
    space: str = AddressSpace.FILE_OFFSET.value,
    profile_id: str = "nikon-z8-c3.11-fenestra-r32",
) -> ResolvedTarget:
    return ResolvedTarget(
        symbol_id=symbol_id,
        address_space=space,
        offset=offset,
        size=size,
        locator_method=LocatorMethod.EXACT_ADDRESS.value,
        confidence=1.0,
        profile_id=profile_id,
    )


def _mod(
    mid: str,
    feat: str,
    op: object,
    *,
    resolved: ResolvedTarget | None = None,
    symbol_id: str | None = None,
    source_type: ModificationSourceType = ModificationSourceType.UPSTREAM_DERIVED,
    capability_ids: tuple[str, ...] = (),
    supersedes: tuple[str, ...] = (),
    dependencies: tuple[str, ...] = (),
    preconditions: tuple[str, ...] = (),
    postconditions: tuple[str, ...] = (),
    constraints: tuple[str, ...] = (),
    resource_requests: tuple[dict[str, object], ...] = (),
    effects: SemanticEffects | None = None,
    invariants: SemanticInvariants | None = None,
    after_all_writes: bool = False,
) -> Modification:
    return Modification(
        modification_id=mid,
        feature_id=feat,
        source_type=source_type,
        capability_ids=capability_ids,
        supersedes=supersedes,
        dependencies=dependencies,
        preconditions=preconditions,
        postconditions=postconditions,
        constraints=constraints,
        resource_requests=resource_requests,
        effects=effects or SemanticEffects(),
        invariants=invariants or SemanticInvariants(),
        after_all_writes=after_all_writes,
        target=TargetSpec(
            method=LocatorMethod.EXACT_ADDRESS.value,
            symbol_id=symbol_id,
            address=(
                Address(resolved.address_space, resolved.offset) if resolved is not None else None
            ),
            size=resolved.size if resolved is not None else 4,
        ),
        operation=op,  # type: ignore[arg-type]
        resolved_target=resolved,
    )


# ---------------------------------------------------------------------------
# 1. All 16 Master Prompt §3.14 Checks (C1..C16)
# ---------------------------------------------------------------------------


def test_all_16_conflict_check_kinds_exist_and_are_detected() -> None:
    assert len(list(ConflictCheckKind)) == 16
    det = ConflictDetector()
    seen: set[ConflictCheckKind] = set()

    # C1: Exact address duplicate
    c1 = det.detect(
        [
            _mod("m1", "fa", ByteWrite("00000000", "11111111"), resolved=_rt(0x100, 4)),
            _mod("m2", "fb", ByteWrite("00000000", "22222222"), resolved=_rt(0x100, 4)),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.EXACT_ADDRESS_DUPLICATE for c in c1)
    seen.add(ConflictCheckKind.EXACT_ADDRESS_DUPLICATE)

    # C2: Partial / unequal range overlap
    c2 = det.detect(
        [
            _mod("m1", "fa", ByteWrite("00" * 8, "11" * 8), resolved=_rt(0x100, 8)),
            _mod("m2", "fb", ByteWrite("00" * 8, "22" * 8), resolved=_rt(0x104, 8)),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.PARTIAL_RANGE_OVERLAP for c in c2)
    seen.add(ConflictCheckKind.PARTIAL_RANGE_OVERLAP)

    # C3: Same instruction conflict
    c3 = det.detect(
        [
            _mod("m1", "fa", InstructionPatch("1f2003d5", "c0035fd6"), resolved=_rt(0x200, 4)),
            _mod("m2", "fb", InstructionPatch("1f2003d5", "00008052"), resolved=_rt(0x200, 4)),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.INSTRUCTION_CONFLICT for c in c3)
    seen.add(ConflictCheckKind.INSTRUCTION_CONFLICT)

    # C4: Same hook site conflict
    c4 = det.detect(
        [
            _mod(
                "m1",
                "fa",
                Hook(hook_id="hk.text", mode="CHAIN", handler_name="h_a"),
                resolved=_rt(0x300, 4),
            ),
            _mod(
                "m2",
                "fb",
                Hook(hook_id="hk.text", mode="CHAIN", handler_name="h_b"),
                resolved=_rt(0x300, 4),
            ),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.HOOK_SITE_CONFLICT for c in c4)
    seen.add(ConflictCheckKind.HOOK_SITE_CONFLICT)

    # C5: Hook chain / control flow conflict (exclusive REPLACE + incompatible calling convention)
    c5 = det.detect(
        [
            _mod(
                "m1",
                "fa",
                Hook(hook_id="hk.cf", mode="REPLACE", handler_name="h_a", calling_convention="aapcs64"),
                resolved=_rt(0x310, 4),
            ),
            _mod(
                "m2",
                "fb",
                Hook(hook_id="hk.cf", mode="PRE", handler_name="h_b", calling_convention="custom"),
                resolved=_rt(0x310, 4),
            ),
        ]
    )
    assert any(
        c.check_kind == ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT
        and c.classification == ConflictClassification.INCOMPATIBLE
        for c in c5
    )
    seen.add(ConflictCheckKind.HOOK_CHAIN_CONTROL_FLOW_CONFLICT)

    # C6: Trampoline overlap (VA overlap)
    c6 = det.detect(
        [
            _mod("m1", "fa", Trampoline("tr.a", "1f2003d5" * 4, allocated_va=0x40A35000)),
            _mod("m2", "fb", Trampoline("tr.b", "1f2003d5" * 4, allocated_va=0x40A35008)),
        ],
        va_base=VA_BASE,
    )
    assert any(c.check_kind == ConflictCheckKind.TRAMPOLINE_OVERLAP for c in c6)
    seen.add(ConflictCheckKind.TRAMPOLINE_OVERLAP)

    # C7: Code cave overlap
    c7 = det.detect(
        [
            _mod("m1", "fa", CodeInjection("cave.a", "1f2003d5" * 8, preferred_va=0x40A32000)),
            _mod("m2", "fb", CodeRelocation("unit.b", 0x401A0000, new_base_va=0x40A32010, resource_id="cave.b", code_hex="1f2003d5" * 8)),
        ],
        va_base=VA_BASE,
    )
    assert any(c.check_kind == ConflictCheckKind.CODE_CAVE_OVERLAP for c in c7)
    seen.add(ConflictCheckKind.CODE_CAVE_OVERLAP)

    # C8: Resource / ID overlap
    c8 = det.detect(
        [
            _mod(
                "m1",
                "fa",
                ResourceReferenceModification("spaf.title", old_id=0xC41, new_id=0xFAD),
            ),
            _mod(
                "m2",
                "fb",
                ResourceReferenceModification("cardwav.lbl0", old_id=0xC54, new_id=0xFAD),
            ),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.RESOURCE_ID_OVERLAP for c in c8)
    seen.add(ConflictCheckKind.RESOURCE_ID_OVERLAP)

    # C9: Behavior / semantic contradiction (INCLUDING intra-feature!)
    c9 = det.detect(
        [
            _mod(
                "m1",
                "same_feat",
                ByteWrite("00", "01"),
                resolved=_rt(0x400, 1),
                effects=SemanticEffects(writes=("settings.storage.entry_table",)),
                invariants=SemanticInvariants(violates=("settings.persistence",)),
            ),
            _mod(
                "m2",
                "same_feat",
                ByteWrite("00", "02"),
                resolved=_rt(0x500, 1),
                effects=SemanticEffects(requires_persistence_of=("settings.storage.entry_table",)),
                invariants=SemanticInvariants(preserves=("settings.persistence",)),
            ),
        ]
    )
    assert any(
        c.check_kind == ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT
        and c.details.get("intra_feature") is True
        for c in c9
    )
    seen.add(ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT)

    # C10: Structure field incompatibility
    c10 = det.detect(
        [
            _mod(
                "m1",
                "card_wav",
                StructureFieldModification("boot.hdr", "bss_size", transform_action="add_delta", delta=8192),
            ),
            _mod(
                "m2",
                "fenestra",
                StructureFieldModification("boot.hdr", "bss_size", transform_action="add_delta", delta=4096),
            ),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY for c in c10)
    seen.add(ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY)

    # C11: Duplicate capability implementation
    c11 = det.detect(
        [
            _mod("m1", "nfp", ByteWrite("00", "01"), resolved=_rt(0x600, 1), capability_ids=("nfp.video_recording",)),
            _mod("m2", "fenestra", ByteWrite("00", "02"), resolved=_rt(0x700, 1), capability_ids=("nfp.video_recording",)),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION for c in c11)
    seen.add(ConflictCheckKind.DUPLICATE_CAPABILITY_IMPLEMENTATION)

    # C12: Ordering / precondition violation
    c12 = det.detect(
        [
            _mod("m_consumer", "fa", ByteWrite("00", "01"), resolved=_rt(0x800, 1), dependencies=("m_producer",)),
            _mod("m_producer", "fb", ByteWrite("00", "02"), resolved=_rt(0x810, 1)),
        ]
    )
    assert any(
        c.check_kind == ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION
        and c.classification == ConflictClassification.INCOMPATIBLE
        for c in c12
    )
    seen.add(ConflictCheckKind.ORDERING_PRECONDITION_VIOLATION)

    # C13: Base artifact vs overlay incompatibility
    base_iv = BaseWriteInterval(
        interval_id="fenestra.lang35",
        owner_feature="fenestra.pure_el1",
        address_space=AddressSpace.MAIN_VA.value,
        offset_start=0x4327C6B8,
        offset_end=0x4327C6C0,
    )
    c13 = det.detect(
        [
            _mod(
                "m_spaf_lang35",
                "spaf.single_point_subject_detection",
                ByteWrite("00" * 8, "ff" * 8),
                resolved=_rt(0x4327C6B8 - VA_BASE, 8),
            )
        ],
        base_intervals=[base_iv],
        va_base=VA_BASE,
    )
    assert any(c.check_kind == ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY for c in c13)
    seen.add(ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY)

    # C14: Semantic target mismatch (same symbol resolved to two different offsets)
    c14 = det.detect(
        [
            _mod("m1", "fa", ByteWrite("00", "01"), resolved=_rt(0x900, 1, symbol_id="nikon.text.resolver")),
            _mod("m2", "fb", ByteWrite("00", "02"), resolved=_rt(0x910, 1, symbol_id="nikon.text.resolver")),
        ]
    )
    assert any(
        c.check_kind == ConflictCheckKind.SEMANTIC_TARGET_MISMATCH
        and c.classification == ConflictClassification.INCOMPATIBLE
        for c in c14
    )
    seen.add(ConflictCheckKind.SEMANTIC_TARGET_MISMATCH)

    # C15: Code space / ARM64 +/-128 MiB branch range violation
    c15_reach = det.detect(
        [
            _mod(
                "m_far",
                "fa",
                RelativeBranchModification(
                    old_target_va=0x40160100,
                    new_target_va=0x40160100 + (1 << 27),
                    source_va=0x40160100,
                ),
            )
        ],
        va_base=VA_BASE,
    )
    assert any(
        c.check_kind == ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION
        and c.classification == ConflictClassification.INCOMPATIBLE
        for c in c15_reach
    )
    c15_space = det.detect(
        [_mod("m_big", "fa", CodeInjection("big.cave", "00" * 128))],
        available_code_bytes=64,
    )
    assert any(c.check_kind == ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION for c in c15_space)
    seen.add(ConflictCheckKind.CODE_SPACE_BRANCH_RANGE_VIOLATION)

    # C16: Conflicting stock assumptions (disagreeing stock preimage & conflicting stock_assumption)
    c16 = det.detect(
        [
            _mod(
                "m1",
                "fa",
                ByteWrite("11223344", "aabbccdd"),
                resolved=_rt(0xA00, 4),
                constraints=("stock_assumption:boot_copy=0x408BF8F0",),
            ),
            _mod(
                "m2",
                "fb",
                ByteWrite("55667788", "aabbccdd"),
                resolved=_rt(0xA00, 4),
                constraints=("stock_assumption:boot_copy=0x40C00000",),
            ),
        ]
    )
    assert any(c.check_kind == ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS for c in c16)
    seen.add(ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS)

    assert seen == set(ConflictCheckKind)


# ---------------------------------------------------------------------------
# 2. Same-Feature Overlap NOT Skipped & Superseded-by-Integration Ignored
# ---------------------------------------------------------------------------


def test_same_feature_overlap_not_skipped_unless_explicit_supersedes() -> None:
    det = ConflictDetector()
    # Same-feature dependency-ordered overlap MUST STILL be detected!
    m1 = _mod("m:blob", "spaf", ByteWrite("00" * 16, "11" * 16), resolved=_rt(0x1000, 16))
    m2 = _mod(
        "m:hook",
        "spaf",
        InstructionPatch("11111111", "22222222"),
        resolved=_rt(0x1004, 4),
        dependencies=("m:blob",),
    )
    conflicts = det.detect([m1, m2])
    assert any(c.check_kind == ConflictCheckKind.PARTIAL_RANGE_OVERLAP for c in conflicts)

    # Explicit supersedes skips pairwise overlap
    m_sup = _mod(
        "m:int.replacement",
        "integration.spaf_relocation",
        ByteWrite("00" * 16, "33" * 16),
        source_type=ModificationSourceType.INTEGRATION_DERIVED,
        supersedes=("m:blob",),
        resolved=_rt(0x1000, 16),
    )
    # m:blob is superseded by active INTEGRATION_DERIVED m:int.replacement -> no conflict with m:blob
    assert det.detect([m1, m_sup]) == []


# ---------------------------------------------------------------------------
# 3. Strict 5-State Enforcement in ConflictResolver
# ---------------------------------------------------------------------------


def test_strict_identical_dedup_and_rejections() -> None:
    det = ConflictDetector()
    store = ConflictPolicyStore()
    resolver = ConflictResolver(store, va_base=VA_BASE)

    # Strictly identical -> deduplicated
    a = _mod("m:a", "fa", ByteWrite("11223344", "aabbccdd"), resolved=_rt(0x100, 4))
    b = _mod("m:b", "fb", ByteWrite("11223344", "aabbccdd"), resolved=_rt(0x100, 4))
    conflicts = det.detect([a, b])
    assert len(conflicts) == 1
    assert conflicts[0].classification == ConflictClassification.IDENTICAL
    outcomes = resolver.resolve_all(conflicts, {"m:a": a, "m:b": b})
    assert len(outcomes) == 1
    assert outcomes[0].classification == ConflictClassification.IDENTICAL
    assert outcomes[0].dropped_modification_ids == ("m:b",)

    # Different old_bytes (same new_bytes) -> MUST NOT dedup -> fail closed!
    b_diff_old = _mod("m:b", "fb", ByteWrite("99999999", "aabbccdd"), resolved=_rt(0x100, 4))
    c_diff_old = det.detect([a, b_diff_old])
    assert all(c.classification != ConflictClassification.IDENTICAL for c in c_diff_old)
    with pytest.raises(ConflictResolutionError):
        resolver.resolve_all(c_diff_old, {"m:a": a, "m:b": b_diff_old})

    # Different operation kind (ByteWrite vs InstructionPatch, identical bytes) -> MUST NOT dedup!
    b_diff_kind = _mod("m:b", "fb", InstructionPatch("11223344", "aabbccdd"), resolved=_rt(0x100, 4))
    c_diff_kind = det.detect([a, b_diff_kind])
    assert all(c.classification != ConflictClassification.IDENTICAL for c in c_diff_kind)
    with pytest.raises(ConflictResolutionError):
        resolver.resolve_all(c_diff_kind, {"m:a": a, "m:b": b_diff_kind})

    # Policy explicitly rejecting an identical write -> fail closed!
    reject_store = ConflictPolicyStore()
    reject_store.add(
        ConflictResolutionRecord(
            conflict_id="reject.ident",
            check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
            classification=ConflictClassification.INCOMPATIBLE,
            participants=("fa", "fb"),
            strategy=ConflictStrategy.REJECT,
            action="forbid duplicate writes here",
            site_va_start=VA_BASE + 0x100,
            site_va_end=VA_BASE + 0x104,
        )
    )
    with pytest.raises(ConflictResolutionError, match="rejected"):
        ConflictResolver(reject_store, va_base=VA_BASE).resolve_all(
            conflicts, {"m:a": a, "m:b": b}
        )


def test_composable_requires_concrete_disposition_and_rejects_unimplemented_r3() -> None:
    store = ConflictPolicyStore()
    assert not hasattr(store, "load_legacy_reconciliation_json")
    store.load_yaml(REPO_ROOT / "policies" / "conflicts.yaml")
    det = ConflictDetector()

    # R3 BSS additive compose has executor_implemented=False -> MUST FAIL CLOSED!
    bss_off = 0x401680E8 - VA_BASE
    m_cw = _mod(
        "m:cw.bss",
        "card_wav.custom_shutter_sound",
        StructureFieldModification("boot.hdr", "bss_size", transform_action="add_delta", delta=8192),
        resolved=_rt(bss_off, 8, symbol_id="boot.bss_size_field"),
        symbol_id="boot.bss_size_field",
    )
    m_fen = _mod(
        "m:fen.bss",
        "fenestra.pure_el1",
        StructureFieldModification("boot.hdr", "bss_size", transform_action="add_delta", delta=4096),
        resolved=_rt(bss_off, 8, symbol_id="boot.bss_size_field"),
        symbol_id="boot.bss_size_field",
    )
    r3_conflicts = det.detect([m_cw, m_fen])
    assert r3_conflicts
    with pytest.raises(ConflictResolutionError, match="executor_implemented=False"):
        ConflictResolver(store, va_base=VA_BASE).resolve_all(
            r3_conflicts, {"m:cw.bss": m_cw, "m:fen.bss": m_fen}
        )

    # Pass-through no-op prohibition: CHAIN with NO dependency, NO winner/drop, and NO active composer FAILS!
    hook_off = 0x4032E130 - VA_BASE
    h1 = _mod(
        "m:h1",
        "card_wav.custom_shutter_sound",
        Hook("hk.text", "CHAIN", "cw_fn", old_instruction_hex="098995d2", new_instruction_hex="f2fb3015"),
        resolved=_rt(hook_off, 4, symbol_id="nikon.text.resolver"),
    )
    h2 = _mod(
        "m:h2",
        "spaf.single_point_subject_detection",
        Hook("hk.text", "CHAIN", "spaf_fn", old_instruction_hex="098995d2", new_instruction_hex="14000010"),
        resolved=_rt(hook_off, 4, symbol_id="nikon.text.resolver"),
    )
    hook_conflicts = det.detect([h1, h2])
    with pytest.raises(ConflictResolutionError, match="pass-through no-op is prohibited"):
        ConflictResolver(store, va_base=VA_BASE).resolve_all(
            hook_conflicts, {"m:h1": h1, "m:h2": h2}
        )

    # Same conflict WITH active integration composer SUCCEEDS with concrete disposition!
    outcomes = ConflictResolver(
        store,
        va_base=VA_BASE,
        active_composers=frozenset({"integration.text_resolver_chain"}),
    ).resolve_all(hook_conflicts, {"m:h1": h1, "m:h2": h2})
    assert len(outcomes) == 1
    assert outcomes[0].disposition == "INTEGRATION_COMPOSER"
    assert outcomes[0].composer_id == "integration.text_resolver_chain"

    # Ordered post-placement hook backed by explicit dependency SUCCEEDS!
    gate_off = 0x40F411E8 - VA_BASE
    m_blob = _mod(
        "m:spaf.blob",
        "spaf.single_point_subject_detection",
        ByteWrite("00" * 16, "c90540b9" + "00" * 12),
        resolved=_rt(gate_off, 16),
    )
    m_def = _mod(
        "m:spaf_defaults.gate",
        "native.spaf_defaults",
        Hook(
            "hook.spaf.defaults_gate",
            "CHAIN",
            "spaf_defaults_gate",
            old_instruction_hex="c90540b9",
            new_instruction_hex="06cbeb17",
        ),
        dependencies=("m:spaf.blob",),
        resolved=_rt(gate_off, 4, symbol_id="hook.spaf.defaults_gate"),
    )
    post_conflicts = det.detect([m_blob, m_def])
    post_outcomes = ConflictResolver(store, va_base=VA_BASE).resolve_all(
        post_conflicts, {"m:spaf.blob": m_blob, "m:spaf_defaults.gate": m_def}
    )
    assert len(post_outcomes) == 1
    assert post_outcomes[0].disposition == "ORDERED_POST_PLACEMENT"


def test_mutually_exclusive_incompatible_and_unresolved_enforcement() -> None:
    store = ConflictPolicyStore()
    store.add(
        ConflictResolutionRecord(
            conflict_id="excl.locked",
            check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
            classification=ConflictClassification.MUTUALLY_EXCLUSIVE,
            participants=("fa", "fb"),
            strategy=ConflictStrategy.EXCLUSIVE,
            action="non-selectable mutual exclusion",
            site_va_start=VA_BASE + 0x100,
            site_va_end=VA_BASE + 0x104,
            user_selectable=False,
        )
    )
    store.add(
        ConflictResolutionRecord(
            conflict_id="excl.selectable",
            check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
            classification=ConflictClassification.MUTUALLY_EXCLUSIVE,
            participants=("fc", "fd"),
            strategy=ConflictStrategy.EXCLUSIVE,
            action="user may pick fc or fd",
            site_va_start=VA_BASE + 0x200,
            site_va_end=VA_BASE + 0x204,
            user_selectable=True,
        )
    )
    store.add(
        ConflictResolutionRecord(
            conflict_id="pol.unresolved",
            check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
            classification=ConflictClassification.UNRESOLVED,
            participants=("fe", "ff"),
            strategy=ConflictStrategy.MANUAL,
            action="pending investigation",
            site_va_start=VA_BASE + 0x300,
            site_va_end=VA_BASE + 0x304,
            user_selectable=True,
        )
    )
    store.add(
        ConflictResolutionRecord(
            conflict_id="pol.incompat",
            check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
            classification=ConflictClassification.INCOMPATIBLE,
            participants=("fg", "fh"),
            strategy=ConflictStrategy.REJECT,
            action="fundamentally incompatible",
            site_va_start=VA_BASE + 0x400,
            site_va_end=VA_BASE + 0x404,
            user_selectable=True,
        )
    )

    det = ConflictDetector()

    # Non-selectable MUTUALLY_EXCLUSIVE fails even when user tries to override
    ma = _mod("m:a", "fa", ByteWrite("00000000", "11111111"), resolved=_rt(0x100, 4))
    mb = _mod("m:b", "fb", ByteWrite("00000000", "22222222"), resolved=_rt(0x100, 4))
    with pytest.raises(ConflictResolutionError, match="not user_selectable"):
        ConflictResolver(store, VA_BASE, conflict_overrides={"excl.locked": "fa"}).resolve_all(
            det.detect([ma, mb]), {"m:a": ma, "m:b": mb}
        )

    # Selectable MUTUALLY_EXCLUSIVE fails without override, succeeds with valid override
    mc = _mod("m:c", "fc", ByteWrite("00000000", "11111111"), resolved=_rt(0x200, 4))
    md = _mod("m:d", "fd", ByteWrite("00000000", "22222222"), resolved=_rt(0x200, 4))
    c_sel = det.detect([mc, md])
    with pytest.raises(ConflictResolutionError, match="requires explicit user selection"):
        ConflictResolver(store, VA_BASE).resolve_all(c_sel, {"m:c": mc, "m:d": md})

    out_sel = ConflictResolver(
        store, VA_BASE, conflict_overrides={"excl.selectable": "fc"}
    ).resolve_all(c_sel, {"m:c": mc, "m:d": md})
    assert out_sel[0].disposition == "USER_OVERRIDE_EXCLUSIVE"
    assert out_sel[0].dropped_modification_ids == ("m:d",)

    # UNRESOLVED and INCOMPATIBLE ALWAYS raise even if user passes conflict_overrides
    me = _mod("m:e", "fe", ByteWrite("00000000", "11111111"), resolved=_rt(0x300, 4))
    mf = _mod("m:f", "ff", ByteWrite("00000000", "22222222"), resolved=_rt(0x300, 4))
    with pytest.raises(ConflictResolutionError, match="UNRESOLVED"):
        ConflictResolver(store, VA_BASE, conflict_overrides={"pol.unresolved": "fe"}).resolve_all(
            det.detect([me, mf]), {"m:e": me, "m:f": mf}
        )

    mg = _mod("m:g", "fg", ByteWrite("00000000", "11111111"), resolved=_rt(0x400, 4))
    mh = _mod("m:h", "fh", ByteWrite("00000000", "22222222"), resolved=_rt(0x400, 4))
    with pytest.raises(ConflictResolutionError, match="INCOMPATIBLE"):
        ConflictResolver(store, VA_BASE, conflict_overrides={"pol.incompat": "fg"}).resolve_all(
            det.detect([mg, mh]), {"m:g": mg, "m:h": mh}
        )


# ---------------------------------------------------------------------------
# 4. Complete Migration Audit: All 24 rules/reconciliation.json Entries in v2 YAML
# ---------------------------------------------------------------------------


def test_policies_conflicts_yaml_v2_covers_all_24_reconciliation_entries() -> None:
    legacy_raw = json.loads(
        (REPO_ROOT / "rules" / "reconciliation.json").read_text(encoding="utf-8")
    )
    legacy_entries = legacy_raw["entries"]
    assert len(legacy_entries) == 24

    store = ConflictPolicyStore()
    loaded = store.load_yaml(REPO_ROOT / "policies" / "conflicts.yaml")
    assert loaded == 26  # 24 reconciliation sites + 2 semantic persistence/toggle-stub rules

    by_site = {rec.site_key: rec for rec in store.all_records() if rec.site_key is not None}
    for entry in legacy_entries:
        site = entry["site"]
        assert site in by_site, f"reconciliation.json site {site!r} missing from policies/conflicts.yaml!"
        rec = by_site[site]
        assert rec.legacy_rule == entry["rule"]
        assert rec.review_status == "approved"
        assert rec.evidence, f"record {rec.conflict_id!r} missing evidence"
        if entry["rule"] == "R3":
            assert rec.executor_implemented is False
        else:
            assert rec.executor_implemented is True
            assert rec.composer_id is not None

    # Verify the two semantic persistence / extbank toggle-stub records also exist
    assert store.get("conflict.settings.persistence.001").check_kind == (
        ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT
    )
    assert store.get("conflict.extbank.toggle_stub.001").composer_id == (
        "integration.extbank_persistence"
    )
    assert isinstance(
        ConflictRecord(
            conflict_id="c:test",
            check_kind=ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY,
            classification=ConflictClassification.UNRESOLVED,
            modification_ids=("m1", "base:b1"),
            features=("fa", "fenestra"),
        ).to_dict(),
        dict,
    )
