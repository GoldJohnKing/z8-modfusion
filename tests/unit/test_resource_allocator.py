"""Unit tests for Stage 5.3: FKB-driven CodeAllocator, AllocationPolicy, IdAllocator, HookRegistry."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

import framework.resources as resources_pkg
import framework.resources.hook_registry as hook_registry_mod
import framework.resources.id_allocator as id_allocator_mod
from framework.core.artifacts import AddressSpace
from framework.knowledge import (
    KnowledgeBase,
    ProfileRegistry,
    RegionDef,
    RegionPermissions,
)
from framework.resources import (
    ARM64_BRANCH_RANGE,
    AllocationPolicy,
    CodeAllocator,
    HookConflictError,
    HookContract,
    HookMode,
    HookParticipant,
    HookRegistry,
    IdAllocator,
    OccupancyMap,
    ResourceConflictError,
    ResourceKind,
    ResourceRegistry,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"
POLICY_PATH = REPO_ROOT / "policies" / "resource-allocation.yaml"


def _load_kb(profile_id: str) -> KnowledgeBase:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    return KnowledgeBase.load_for_profile(reg.get(profile_id))


# ---------------------------------------------------------------------------
# 1. CodeAllocator + AllocationPolicy (Zero Hardcoded VAs -> Exact Golden Layout)
# ---------------------------------------------------------------------------


def test_code_allocator_policy_matches_exact_golden_layout_zero_hardcoded_vas() -> None:
    kb_r32 = _load_kb("nikon-z8-c3.11-fenestra-r32")
    policy = AllocationPolicy.from_yaml_file(POLICY_PATH)
    occ = OccupancyMap()
    alloc = CodeAllocator(kb_r32, occ, policy=policy)

    expected = [
        ("spaf.core", 1552, 0x40A32000, 0x8D2000, ResourceKind.CODE_CAVE),
        ("spaf.arena", 7600, 0x40A33000, 0x8D3000, ResourceKind.CODE_CAVE),
        ("integration.text_chain", 32, 0x40A35000, 0x8D5000, ResourceKind.HOOK_TRAMPOLINE),
        ("integration.nraw", 40, 0x40A36000, 0x8D6000, ResourceKind.HOOK_TRAMPOLINE),
        ("integration.liveguard", 36, 0x40A37000, 0x8D7000, ResourceKind.HOOK_TRAMPOLINE),
        ("native.spaf_defaults", 192, 0x40A38000, 0x8D8000, ResourceKind.HOOK_TRAMPOLINE),
        ("integration.cwburst", 192, 0x40A38200, 0x8D8200, ResourceKind.HOOK_TRAMPOLINE),
    ]

    # Sequential allocation without specifying ANY preferred_va or alignment overrides
    for rid, sz, exp_va, exp_off, exp_kind in expected:
        res = alloc.allocate(
            resource_id=rid,
            owner_feature=f"owner.{rid}",
            modification_id=f"mod:{rid}",
            size=sz,
            branch_reach_from_vas=(0x4032E130, 0x44F6C330),
        )
        assert res.va == exp_va, f"{rid}: got {res.va:#x}, expected {exp_va:#x}"
        assert res.file_offset == exp_off
        assert res.file_end == exp_off + sz
        assert res.kind == exp_kind
        assert res.region_id == "main.zero.region.01"

    # Batch allocation in REVERSED order still produces the EXACT same VAs via policy slot order!
    alloc2 = CodeAllocator(kb_r32, OccupancyMap(), policy=policy)
    reversed_requests = {rid: sz for rid, sz, *_ in reversed(expected)}
    batch = alloc2.allocate_policy_slots(reversed_requests)
    for rid, _sz, exp_va, exp_off, _exp_kind in expected:
        assert batch[rid].va == exp_va
        assert batch[rid].file_offset == exp_off


def test_code_allocator_boot_copy_ram_alias_branch_reach_and_zero_checks() -> None:
    # 1. Boot copy rejection on nikon-z8-c3.11-stock (boot_copy_end_va == 0x408BF8F0)
    kb_stock = _load_kb("nikon-z8-c3.11-stock")
    assert kb_stock.boot_copy_end_va() == 0x408BF8F0
    # Stock naturally has no available code regions
    with pytest.raises(ResourceConflictError, match="no registered AVAILABLE"):
        CodeAllocator(kb_stock, OccupancyMap()).allocate(
            resource_id="test.cave",
            owner_feature="f",
            modification_id="m",
            size=64,
        )
    # Even if an AVAILABLE region at 0x40A32000 is registered on stock, boot copy end 0x408BF8F0 blocks it!
    kb_stock.regions["synthetic.high.zero"] = RegionDef(
        region_id="synthetic.high.zero",
        address_space=AddressSpace.MAIN_VA.value,
        start=0x40A32000,
        end=0x40A40F00,
        state="AVAILABLE",
        permissions=RegionPermissions(read=True, write=True, execute=True),
        reserved=False,
    )
    with pytest.raises(ResourceConflictError, match="boot copy end"):
        CodeAllocator(kb_stock, OccupancyMap()).allocate(
            resource_id="test.beyond_boot",
            owner_feature="f",
            modification_id="m",
            size=64,
        )

    # 2. RAM alias window rejection ([0x4B13000, 0x4DC0000))
    kb_alias = _load_kb("nikon-z8-c3.11-fenestra-r32")
    kb_alias.regions.pop("main.zero.region.01")
    # Extend boot copy range high enough so ONLY RAM alias window blocks this region
    kb_alias.regions["main.boot.copy_range"] = RegionDef(
        region_id="main.boot.copy_range",
        address_space=AddressSpace.MAIN_VA.value,
        start=0x40200000,
        end=0x46000000,
        state="PROTECTED",
        permissions=RegionPermissions(read=True, write=False, execute=True),
        reserved=True,
    )
    kb_alias.regions["synthetic.in_alias"] = RegionDef(
        region_id="synthetic.in_alias",
        address_space=AddressSpace.FILE_OFFSET.value,
        start=0x4B20000,
        end=0x4B21000,
        state="AVAILABLE",
        permissions=RegionPermissions(read=True, write=True, execute=True),
        reserved=False,
    )
    with pytest.raises(ResourceConflictError, match="RAM alias window"):
        CodeAllocator(kb_alias, OccupancyMap()).allocate(
            resource_id="test.alias",
            owner_feature="f",
            modification_id="m",
            size=64,
        )

    # 3. ARM64 +/-128 MiB branch reach rejection
    kb_r32 = _load_kb("nikon-z8-c3.11-fenestra-r32")
    with pytest.raises(ResourceConflictError, match="ARM64 branch reach"):
        CodeAllocator(kb_r32, OccupancyMap()).allocate(
            resource_id="test.far_branch",
            owner_feature="f",
            modification_id="m",
            size=64,
            preferred_va=0x40A32000,
            branch_reach_from_vas=(0x40A32000 + ARM64_BRANCH_RANGE,),
        )

    # 4. Non-zero preimage rejection on preferred_va
    img = bytearray(0x40A33000 - 0x40160000)
    img[0x8D2000:0x8D2004] = b"\xDE\xAD\xBE\xEF"
    with pytest.raises(ResourceConflictError, match="non-zero"):
        CodeAllocator(kb_r32, OccupancyMap()).allocate(
            resource_id="test.nonzero",
            owner_feature="f",
            modification_id="m",
            size=64,
            preferred_va=0x40A32000,
            image=bytes(img),
            require_zero=True,
        )


# ---------------------------------------------------------------------------
# 2. FKB-Driven IdAllocator (Zero Hardcoded Constants -> 0xFAD & 0xFAE..0xFC2)
# ---------------------------------------------------------------------------


def test_id_allocator_is_fkb_driven_and_allocates_0xfad_and_0xfae_0xfc2() -> None:
    assert not hasattr(id_allocator_mod, "DEFAULT_RESERVED_STRING_RANGES")

    kb_r32 = _load_kb("nikon-z8-c3.11-fenestra-r32")
    alloc = IdAllocator.from_knowledge(kb_r32)

    assert alloc.max_string_id == 0xFFF
    assert alloc.module_text_base == 0xCB6
    assert alloc.module_stride == 76
    assert alloc.spaf_slot == 75
    assert alloc.cardwav_min_module_page == 10

    # FKB reserved ranges are enforced (stock, NFP, Fenestra fixed, r32 reserved, >max_id)
    for blocked_id in (0xC40, 0xC41, 0xCB1, 0xCB5, 0x1F40, 0x1F50, 0x1000):
        with pytest.raises(ResourceConflictError):
            alloc.allocate(
                namespace="string_id",
                resource_id=f"blocked:{blocked_id:#x}",
                owner_feature="test",
                preferred_start=blocked_id,
            )

    # Reproduce Fenestra r32 image condition: 0xFF9 (page 10 slot 75) appears in base_image
    # at a position absent from stock, while 0xFAD (page 9 slot 75) has identical positions!
    stock_img = bytearray(0x200)
    struct.pack_into("<I", stock_img, 0x40, 0xFAD)  # same position in both stock and base
    struct.pack_into("<I", stock_img, 0x80, 0xFF9)

    base_img = bytearray(stock_img)
    struct.pack_into("<I", base_img, 0xC0, 0xFF9)  # extra occurrence in Fenestra base (like real r32!)

    spaf_alloc = alloc.allocate_slot_id(
        "integration.text_resolver_chain",
        "mod:spaf.title_id",
        slot=75,
        base_image=bytes(base_img),
        reference_images={"stock": bytes(stock_img)},
        resource_id="spaf.title_string_id",
    )
    assert spaf_alloc.start_id == 0xFAD
    assert spaf_alloc.id == 0xFAD
    assert spaf_alloc.count == 1
    assert spaf_alloc.modification_id == "mod:spaf.title_id"

    # Card-WAV 21 contiguous IDs on module page >= 10 after 0xFAD -> 0xFAE..0xFC2
    cw_allocs = alloc.allocate_contiguous_range(
        "integration.text_resolver_chain",
        "mod:cardwav.label_ids",
        count=21,
        min_page=10,
        start_after=spaf_alloc.start_id,
        resource_id="cardwav.label_string_ids",
    )
    assert len(cw_allocs) == 21
    assert [a.start_id for a in cw_allocs] == list(range(0xFAE, 0xFC3))
    assert cw_allocs[0].start_id == 0xFAE
    assert cw_allocs[-1].start_id == 0xFC2
    assert all(a.modification_id == "mod:cardwav.label_ids" for a in cw_allocs)

    # Subsequent allocation cannot collide with 0xFAD or 0xFAE..0xFC2
    with pytest.raises(ResourceConflictError, match="overlaps existing allocation"):
        alloc.allocate(
            namespace="string_id",
            resource_id="dup.spaf",
            owner_feature="other",
            preferred_start=0xFAD,
        )
    with pytest.raises(ResourceConflictError, match="overlaps existing allocation"):
        alloc.allocate(
            namespace="string_id",
            resource_id="dup.cw",
            owner_feature="other",
            preferred_start=0xFB0,
        )

    # ResourceRegistry initializes its IdAllocator directly from KnowledgeBase
    rr = ResourceRegistry(kb_r32, allocation_policy=AllocationPolicy.from_yaml_file(POLICY_PATH))
    assert rr.ids.max_string_id == 0xFFF
    assert rr.ids.module_text_base == 0xCB6


# ---------------------------------------------------------------------------
# 3. HookRegistry (Dead ChainBuilder & HookChainPlan Removed)
# ---------------------------------------------------------------------------


def test_hook_registry_has_no_dead_chain_builder_and_enforces_contracts() -> None:
    assert not hasattr(hook_registry_mod, "ChainBuilder")
    assert not hasattr(hook_registry_mod, "HookChainPlan")
    assert not hasattr(resources_pkg, "ChainBuilder")
    assert not hasattr(resources_pkg, "HookChainPlan")

    reg = HookRegistry()
    reg.register(
        "hook.text.resolver",
        "nikon.text.resolver",
        HookParticipant(
            feature_id="spaf",
            modification_id="m:spaf",
            handler="spaf_handler",
            priority=20,
            mode=HookMode.CHAIN,
            after_features=("card_wav",),
        ),
        target_va=0x4032E130,
    )
    reg.register(
        "hook.text.resolver",
        "nikon.text.resolver",
        HookParticipant(
            feature_id="card_wav",
            modification_id="m:cw",
            handler="cw_handler",
            priority=30,
            mode=HookMode.CHAIN,
        ),
        target_va=0x4032E130,
    )
    entry = reg.get("hook.text.resolver")
    assert [p.feature_id for p in entry.ordered_participants()] == ["card_wav", "spaf"]

    # Incompatible calling convention fails closed
    with pytest.raises(HookConflictError, match="incompatible hook contract"):
        reg.register(
            "hook.text.resolver",
            "nikon.text.resolver",
            HookParticipant(
                feature_id="bad_cc",
                modification_id="m:bad",
                handler="bad_fn",
                priority=10,
                mode=HookMode.PRE,
                contract=HookContract(calling_convention="custom_abi"),
            ),
            target_va=0x4032E130,
        )

    # Exclusive REPLACE conflicts with existing participants
    with pytest.raises(HookConflictError, match="exclusive REPLACE"):
        reg.register(
            "hook.text.resolver",
            "nikon.text.resolver",
            HookParticipant(
                feature_id="excl",
                modification_id="m:excl",
                handler="excl_fn",
                priority=5,
                mode=HookMode.REPLACE,
            ),
            target_va=0x4032E130,
        )
