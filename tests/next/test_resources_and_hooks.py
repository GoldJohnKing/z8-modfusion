"""Tests for ResourceRegistry, CodeAllocator, HookRegistry, ChainBuilder, and IdAllocator."""

from __future__ import annotations

from pathlib import Path

import pytest

from framework.knowledge.profile import ProfileRegistry
from framework.knowledge.structures import KnowledgeBase
from framework.resources.hook_registry import (
    HookConflictError,
    HookContract,
    HookMode,
    HookParticipant,
    HookRegistry,
)
from framework.resources.id_allocator import IdAllocator
from framework.resources.registry import ResourceConflictError, ResourceRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]


def _kb_r32() -> KnowledgeBase:
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    return KnowledgeBase.load_for_profile(reg.get("nikon-z8-c3.11-fenestra-r32"))


def test_code_allocator_enforces_registered_regions_alignment_and_no_overlap():
    kb = _kb_r32()
    res = ResourceRegistry(kb)

    a1 = res.code.allocate(
        resource_id="shim-a",
        owner_feature="card-wav",
        modification_id="m1",
        size=0x40,
        alignment=16,
        preferred_va=0x40A38200,
    )
    assert a1.start == 0x40A38200 and a1.end == 0x40A38240

    # Overlapping preferred VA fails closed
    with pytest.raises(ResourceConflictError):
        res.code.allocate(
            resource_id="shim-overlap",
            owner_feature="nfp",
            modification_id="m2",
            size=0x40,
            preferred_va=0x40A38220,
        )

    # Outside registered AVAILABLE region (e.g. inside RAM alias window) fails closed
    with pytest.raises(ResourceConflictError):
        res.code.allocate(
            resource_id="shim-bad-region",
            owner_feature="nfp",
            modification_id="m3",
            size=0x40,
            preferred_va=0x40160000 + 0x4B14000,
        )

    # First-fit automatic placement succeeds deterministically inside main.zero.region.01
    a2 = res.code.allocate(
        resource_id="shim-auto",
        owner_feature="spaf",
        modification_id="m4",
        size=0x100,
        alignment=64,
    )
    assert a2.start == 0x40A32000
    assert a2.region_id == "main.zero.region.01"

    # Branch reachability check rejects targets > 128 MiB away
    with pytest.raises(ResourceConflictError):
        res.code.allocate(
            resource_id="shim-unreachable",
            owner_feature="spaf",
            modification_id="m5",
            size=0x20,
            branch_reach_from_vas=(0x60000000,),
        )


def test_hook_registry_and_chain_builder():
    hr = HookRegistry()
    hr.register(
        "hook.text.resolver_chain",
        "nikon.text.resolver",
        HookParticipant("fenestra", "m_fen", "fenestra_handler", 300, HookMode.CHAIN),
        target_va=0x4032E130,
    )
    hr.register(
        "hook.text.resolver_chain",
        "nikon.text.resolver",
        HookParticipant("card-wav", "m_cw", "cardwav_stub", 100, HookMode.CHAIN),
        target_va=0x4032E130,
    )
    hr.register(
        "hook.text.resolver_chain",
        "nikon.text.resolver",
        HookParticipant("spaf", "m_spaf", "spaf_classifier", 200, HookMode.CHAIN),
        target_va=0x4032E130,
    )

    chains = hr.build_all_chains()
    assert len(chains) == 1
    c = chains[0]
    assert [p.feature_id for p in c.ordered_participants] == ["card-wav", "spaf", "fenestra"]
    assert c.head_handler == "cardwav_stub"
    assert c.tail_action == "restore_original"

    # Duplicate registration fails closed
    with pytest.raises(HookConflictError, match="duplicate"):
        hr.register(
            "hook.text.resolver_chain",
            "nikon.text.resolver",
            HookParticipant("spaf", "m_spaf2", "spaf_classifier", 250, HookMode.CHAIN),
        )

    # Incompatible calling convention fails closed
    with pytest.raises(HookConflictError, match="incompatible"):
        hr.register(
            "hook.text.resolver_chain",
            "nikon.text.resolver",
            HookParticipant(
                "other",
                "m_other",
                "other_fn",
                400,
                HookMode.CHAIN,
                contract=HookContract(calling_convention="custom-reg"),
            ),
        )

    # REPLACE hook cannot coexist with CHAIN hook
    with pytest.raises(HookConflictError, match="REPLACE"):
        hr.register(
            "hook.text.resolver_chain",
            "nikon.text.resolver",
            HookParticipant("hijack", "m_hj", "hijack_fn", 50, HookMode.REPLACE),
        )


def test_id_allocator_enforces_reserved_ranges_and_imm12_limit():
    alloc = IdAllocator()
    # Reserved NFP range [0xC41, 0xCB2) must fail
    with pytest.raises(ResourceConflictError):
        alloc.allocate(namespace="string_id", resource_id="bad-nfp", owner_feature="spaf", preferred_start=0xC41)

    # Exceeding 0xFFF imm12 limit must fail
    with pytest.raises(ResourceConflictError):
        alloc.allocate(namespace="string_id", resource_id="too-high", owner_feature="spaf", preferred_start=0x1000)

    # Valid allocations for SPAF (0xFAD) and CardWAV ([0xFAE, 0xFC3))
    s1 = alloc.allocate(namespace="string_id", resource_id="spaf-title", owner_feature="spaf", count=1, preferred_start=0xFAD)
    s2 = alloc.allocate(namespace="string_id", resource_id="cw-labels", owner_feature="card-wav", count=21, preferred_start=0xFAE)
    assert s1.start_id == 0xFAD
    assert (s2.start_id, s2.end_id) == (0xFAE, 0xFC3)

    # Overlapping allocation fails closed
    with pytest.raises(ResourceConflictError):
        alloc.allocate(namespace="string_id", resource_id="clash", owner_feature="other", count=1, preferred_start=0xFB0)
