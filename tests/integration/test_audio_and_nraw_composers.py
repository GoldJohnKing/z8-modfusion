"""Tests for Stage 7 Part B-2: N-RAW Equivalent Hook, Liveguard, and Card-WAV Burst Composers.

Covers:
1. AST check asserting ZERO ``z8aio`` imports across all 3 composers and this test module,
   plus ZERO hardcoded trampoline VAs in composer sources.
2. Bit-exact verification against ``build/golden-baseline/default/main.main`` via real
   ``SpafAdapter`` + ``CardWavAdapter`` + ``IntegrationEngine`` + ``GlobalPlanner`` +
   ``OperationExecutor``.
3. Full Unicorn ARM64 execution verification for ``nraw_hook``, ``liveguard`` (including
   ``_has_const_load`` basic-block/clobber safety), and ``cwburst`` (all 32 kinds 0..31
   on SHIM_A & SHIM_B + SHIM_C state transitions).
4. Comprehensive fail-closed negative tests (drifted preimages, non-zero shim regions,
   missing photo-mode load in ``wanted()``, bad branch targets, inapplicability checks).
"""

from __future__ import annotations

import ast
import struct
from dataclasses import replace
from pathlib import Path
from typing import Any

import capstone
import pytest
import unicorn
from unicorn import arm64_const

from adapters.card_wav import CardWavAdapter
from adapters.spaf import SpafAdapter
from framework.adapter.base import AdapterExecutionContext
from framework.conflict.resolver import ConflictPolicyStore
from framework.core.artifacts import (
    FirmwareArtifact,
    ModificationSourceType,
)
from framework.core.context import BuildConfig, BuildContext
from framework.core.ids import sha256_bytes
from framework.engine.executor import OperationExecutor
from framework.engine.linker import decode_arm64_branch_target, encode_arm64_branch
from framework.integration import (
    IntegrationComposer,
    IntegrationContext,
    IntegrationEngine,
    IntegrationError,
    load_integration_specs,
    resolve_modfusion_revision,
)
from framework.knowledge import KnowledgeBase, ProfileRegistry
from framework.modification.models import Modification
from framework.modification.operations import (
    ByteWrite,
    CodeInjection,
    Hook,
    InstructionPatch,
    ResourceAppend,
)
from framework.modification.registry import UnifiedModificationRegistry
from framework.planner.build_plan import GlobalPlanner
from framework.resources import AllocationPolicy, CodeAllocator, OccupancyMap
from integration.composers import cwburst, liveguard, nraw_hook

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"
INTEGRATIONS_YAML = REPO_ROOT / "integration" / "registry" / "integrations.yaml"
RESOURCE_POLICY_YAML = REPO_ROOT / "policies" / "resource-allocation.yaml"
CONFLICTS_YAML = REPO_ROOT / "policies" / "conflicts.yaml"

STOCK_PACKAGE_PATH = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"
STOCK_MAIN_PATH = REPO_ROOT / "build" / "inputs" / "stock_main.bi"
BASE_R32_MAIN_PATH = REPO_ROOT / "build" / "base-r32" / "main.main"
CARDWAV_CACHE_DIR = REPO_ROOT / "build" / "cardwav-ref"
GOLDEN_MAIN_PATH = REPO_ROOT / "build" / "golden-baseline" / "default" / "main.main"

VA_BASE = 0x40160000
GOLDEN_NRAW_SHIM_VA = 0x40A36000
GOLDEN_LIVEGUARD_SHIM_VA = 0x40A37000
GOLDEN_CWBURST_SHIM_A_VA = 0x40A38200
GOLDEN_CWBURST_SHIM_B_VA = 0x40A38240
GOLDEN_CWBURST_SHIM_C_VA = 0x40A38280

CARDWAV_API_VA = 0x44F6C2E0
CARDWAV_STATE_VA = 0xA04B89000
STOCK_CALLBACK_VA = 0x40F9D194
CALLER_STILL_VA = 0x40E31308


def _load_kb(profile_id: str = "nikon-z8-c3.11-fenestra-r32") -> KnowledgeBase:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    return KnowledgeBase.load_for_profile(reg.get(profile_id))


def _load_specs_by_id() -> dict[str, Any]:
    return {s.integration_id: s for s in load_integration_specs(INTEGRATIONS_YAML)}


def _make_golden_allocator(kb: KnowledgeBase, *, up_to: str) -> CodeAllocator:
    """Create a ``CodeAllocator`` with policy slots preceding ``up_to`` already occupied.

    Follows ``policies/resource-allocation.yaml`` slot order so the allocator dynamically
    yields exact golden VAs without hardcoding addresses inside any composer.
    """
    policy = AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML)
    alloc = CodeAllocator(kb, OccupancyMap(), policy=policy)
    ordered_slots = (
        ("spaf.core", 1552),
        ("spaf.arena", 7600),
        ("integration.text_chain", 32),
        ("integration.nraw", 40),
        ("integration.liveguard", 36),
        ("native.spaf_defaults", 192),
    )
    for rid, size in ordered_slots:
        if rid == up_to:
            break
        alloc.allocate(
            resource_id=rid,
            owner_feature=f"test.{rid}",
            modification_id=f"test.mod.{rid}",
            size=size,
        )
    return alloc


def _apply_upstream_mod_subset(image: bytearray, mods: tuple[Modification, ...]) -> None:
    """Apply selected upstream modifications (SPAF AF span + Card-WAV unit/hooks) to scratch preview."""
    for mod in mods:
        op = mod.operation
        assert mod.resolved_target is not None
        off = mod.resolved_target.offset
        if isinstance(op, (ByteWrite, InstructionPatch)):
            image[off : off + len(op.new_bytes)] = op.new_bytes
        elif isinstance(op, Hook):
            new_b = bytes.fromhex(op.new_instruction_hex)
            image[off : off + len(new_b)] = new_b
        elif isinstance(op, ResourceAppend):
            data = op.data_bytes
            assert op.target_offset is not None
            if op.target_offset + len(data) > len(image):
                image.extend(b"\x00" * (op.target_offset + len(data) - len(image)))
            image[op.target_offset : op.target_offset + len(data)] = data


@pytest.fixture(scope="module")
def real_env(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Load real stock/r32/golden MAIN images plus real SpafAdapter & CardWavAdapter outputs."""
    assert STOCK_MAIN_PATH.is_file(), f"missing {STOCK_MAIN_PATH}"
    assert BASE_R32_MAIN_PATH.is_file(), f"missing {BASE_R32_MAIN_PATH}"
    assert GOLDEN_MAIN_PATH.is_file(), f"missing {GOLDEN_MAIN_PATH}"
    assert STOCK_PACKAGE_PATH.is_file(), f"missing {STOCK_PACKAGE_PATH}"

    stock_main = STOCK_MAIN_PATH.read_bytes()
    base_main = BASE_R32_MAIN_PATH.read_bytes()
    golden_main = GOLDEN_MAIN_PATH.read_bytes()

    work_dir = tmp_path_factory.mktemp("b2-adapters")
    spaf_out = SpafAdapter(REPO_ROOT).execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=work_dir / "spaf",
            stock_main=stock_main,
        )
    )
    cw_out = CardWavAdapter(REPO_ROOT).execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=work_dir / "cardwav",
            stock_main=stock_main,
            stock_package_path=STOCK_PACKAGE_PATH,
            allow_cached_intermediate=True,
            options={"out_dir": CARDWAV_CACHE_DIR},
        )
    )

    spaf_af_mod = next(
        m for m in spaf_out.modifications if m.modification_id == "spaf.span.23.0x40f3911c"
    )
    cw_tables_mod = next(
        m for m in cw_out.modifications if m.modification_id == "card_wav.appended.tables"
    )
    cw_unit_mod = next(
        m for m in cw_out.modifications if m.modification_id == "card_wav.appended.unit"
    )
    cw_frame_stop_mod = next(
        m for m in cw_out.modifications if m.modification_id == "card_wav.hook.0x40f9d00c"
    )

    # Pre-integration preview: Fenestra r32 base + SPAF AF span 23 + Card-WAV frame_stop hook & appended tail
    pre_preview = bytearray(base_main)
    _apply_upstream_mod_subset(
        pre_preview,
        (spaf_af_mod, cw_frame_stop_mod, cw_tables_mod, cw_unit_mod),
    )

    return {
        "stock_main": stock_main,
        "base_main": base_main,
        "golden_main": golden_main,
        "pre_preview": bytes(pre_preview),
        "spaf_out": spaf_out,
        "cw_out": cw_out,
        "spaf_af_mod": spaf_af_mod,
        "cw_tables_mod": cw_tables_mod,
        "cw_unit_mod": cw_unit_mod,
        "cw_frame_stop_mod": cw_frame_stop_mod,
    }


# ---------------------------------------------------------------------------
# 1. Architectural Guardrails: ZERO z8aio imports & ZERO hardcoded trampoline VAs
# ---------------------------------------------------------------------------


def test_zero_z8aio_imports_and_no_hardcoded_trampoline_vas() -> None:
    composer_files = (
        REPO_ROOT / "integration" / "composers" / "nraw_hook.py",
        REPO_ROOT / "integration" / "composers" / "liveguard.py",
        REPO_ROOT / "integration" / "composers" / "cwburst.py",
    )
    all_checked = (*composer_files, Path(__file__).resolve())

    for py_path in all_checked:
        src = py_path.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(py_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("z8aio"), (
                        f"forbidden z8aio import {alias.name!r} in {py_path}"
                    )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert not mod.startswith("z8aio"), (
                    f"forbidden z8aio import-from {mod!r} in {py_path}"
                )

    forbidden_vas = (
        "0x40a36000",
        "0x40a37000",
        "0x40a38200",
        "0x40a38240",
        "0x40a38280",
    )
    for py_path in composer_files:
        lower_src = py_path.read_text(encoding="utf-8").lower()
        for va_lit in forbidden_vas:
            assert va_lit not in lower_src, (
                f"hardcoded trampoline VA {va_lit} found in {py_path}"
            )


def test_composers_discovered_by_integration_engine_and_applicability() -> None:
    specs_by_id = _load_specs_by_id()
    kb_r32 = _load_kb("nikon-z8-c3.11-fenestra-r32")
    kb_stock = _load_kb("nikon-z8-c3.11-stock")

    c_nraw = nraw_hook.create_composer(specs_by_id["nraw_equivalent_hook"])
    c_lg = liveguard.create_composer(specs_by_id["liveguard"])
    c_cw = cwburst.create_composer(specs_by_id["cwburst"])
    for comp in (c_nraw, c_lg, c_cw):
        assert isinstance(comp, IntegrationComposer)

    full_ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb_r32.profile,
        knowledge=kb_r32,
        enabled_features=frozenset(
            {
                "fenestra.pure_el1",
                "spaf.single_point_subject_detection",
                "card_wav.custom_shutter_sound",
            }
        ),
    )
    assert c_nraw.is_applicable(full_ctx) is True
    assert c_lg.is_applicable(full_ctx) is True
    assert c_cw.is_applicable(full_ctx) is True

    # Missing required feature -> False
    no_spaf_ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb_r32.profile,
        knowledge=kb_r32,
        enabled_features=frozenset({"fenestra.pure_el1", "card_wav.custom_shutter_sound"}),
    )
    assert c_nraw.is_applicable(no_spaf_ctx) is False
    assert c_lg.is_applicable(no_spaf_ctx) is True
    assert c_cw.is_applicable(no_spaf_ctx) is True

    no_cw_ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb_r32.profile,
        knowledge=kb_r32,
        enabled_features=frozenset({"fenestra.pure_el1", "spaf.single_point_subject_detection"}),
    )
    assert c_nraw.is_applicable(no_cw_ctx) is True
    assert c_lg.is_applicable(no_cw_ctx) is False
    assert c_cw.is_applicable(no_cw_ctx) is False

    # Stock profile lacks boot-copy-extended-40c00000 -> False
    stock_ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb_stock.profile,
        knowledge=kb_stock,
        enabled_features=full_ctx.enabled_features,
    )
    assert c_nraw.is_applicable(stock_ctx) is False
    assert c_lg.is_applicable(stock_ctx) is False
    assert c_cw.is_applicable(stock_ctx) is False


# ---------------------------------------------------------------------------
# 2. Bit-Exact Verification Against build/golden-baseline/default/main.main
#    (+ IntegrationEngine + GlobalPlanner + OperationExecutor E2E)
# ---------------------------------------------------------------------------


def test_bit_exact_against_golden_baseline_and_planner_executor_e2e(
    real_env: dict[str, Any],
) -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    specs_by_id = _load_specs_by_id()
    golden = real_env["golden_main"]
    stock = real_env["stock_main"]
    base = real_env["base_main"]
    expected_rev = resolve_modfusion_revision(REPO_ROOT)

    # Start allocator with the 3 earlier slots (spaf.core, spaf.arena, text_chain) occupied
    allocator = _make_golden_allocator(kb, up_to="integration.nraw")
    registry = UnifiedModificationRegistry()
    preview = bytearray(real_env["pre_preview"])

    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        stock_main=stock,
        base_main=base,
        working_preview=preview,
        code_allocator=allocator,
        registry=registry,
        enabled_features=frozenset(
            {
                "fenestra.pure_el1",
                "spaf.single_point_subject_detection",
                "card_wav.custom_shutter_sound",
            }
        ),
    )

    upstream_subset = (
        real_env["spaf_af_mod"],
        real_env["cw_tables_mod"],
        real_env["cw_unit_mod"],
        real_env["cw_frame_stop_mod"],
    )

    # Phase 1: Run nraw_equivalent_hook and liveguard via IntegrationEngine (dynamic import!)
    engine_1 = IntegrationEngine([specs_by_id["nraw_equivalent_hook"], specs_by_id["liveguard"]])
    rep_1 = engine_1.run(ctx, upstream_modifications=upstream_subset)
    assert rep_1.applied_integrations == ("nraw_equivalent_hook", "liveguard")
    assert len(rep_1.new_modifications) == 4

    # Reserve native.spaf_defaults (192 B at 0x40A38000..0x40A380C0) per resource-allocation.yaml
    spaf_def_alloc = allocator.allocate(
        resource_id="native.spaf_defaults",
        owner_feature="native.spaf_defaults",
        modification_id="native.spaf_defaults.shim",
        size=192,
    )
    assert spaf_def_alloc.va == 0x40A38000

    # Phase 2: Run cwburst via IntegrationEngine (dynamic import!)
    engine_2 = IntegrationEngine([specs_by_id["cwburst"]])
    rep_2 = engine_2.run(ctx)
    assert rep_2.applied_integrations == ("cwburst",)
    assert len(rep_2.new_modifications) == 8

    all_int_mods = (*rep_1.new_modifications, *rep_2.new_modifications)
    assert len(all_int_mods) == 12
    for m in all_int_mods:
        assert m.source_type == ModificationSourceType.INTEGRATION_DERIVED
        assert m.provenance.source_type == ModificationSourceType.INTEGRATION_DERIVED
        assert m.provenance.source_revision == expected_rev
        assert m.provenance.source_revision != "main"
        assert m.supersedes == ()

    # Verify CodeAllocator dynamically yielded exact golden VAs
    assert allocator.occupancy.get("integration.nraw").va == GOLDEN_NRAW_SHIM_VA
    assert allocator.occupancy.get("integration.liveguard").va == GOLDEN_LIVEGUARD_SHIM_VA
    cw_alloc = allocator.occupancy.get("integration.cwburst")
    assert cw_alloc.va == GOLDEN_CWBURST_SHIM_A_VA
    assert cw_alloc.size == 0xC0

    # Verify operation kinds and explicit dependencies
    mods_by_id = {m.modification_id: m for m in all_int_mods}
    assert isinstance(mods_by_id["integration.nraw_equivalent_hook.shim"].operation, CodeInjection)
    assert isinstance(mods_by_id["integration.liveguard.shim"].operation, CodeInjection)
    for shim_id in (
        "integration.cwburst.shim_a",
        "integration.cwburst.shim_b",
        "integration.cwburst.shim_c",
    ):
        assert isinstance(mods_by_id[shim_id].operation, CodeInjection)
    assert "spaf.span.23.0x40f3911c" in mods_by_id["integration.nraw_equivalent_hook.hook"].dependencies
    assert "integration.nraw_equivalent_hook.shim" in mods_by_id["integration.nraw_equivalent_hook.hook"].dependencies

    lg_hook = mods_by_id["integration.liveguard.hook"]
    assert isinstance(lg_hook.operation, InstructionPatch)
    assert lg_hook.operation.old_hex == "68425fb8"
    assert "card_wav.appended.unit" in lg_hook.dependencies
    assert "integration.liveguard.shim" in lg_hook.dependencies

    assert "card_wav.appended.unit" in mods_by_id["integration.cwburst.gate1"].dependencies
    assert "card_wav.appended.unit" in mods_by_id["integration.cwburst.gate2"].dependencies
    assert "card_wav.appended.unit" in mods_by_id["integration.cwburst.kind_const"].dependencies
    assert "card_wav.hook.0x40f9d00c" in mods_by_id["integration.cwburst.frame_stop_revert"].dependencies
    assert "card_wav.appended.unit" in mods_by_id["integration.cwburst.seq_end"].dependencies
    assert "integration.cwburst.shim_c" in mods_by_id["integration.cwburst.seq_end"].dependencies

    # Bit-exact check on scratch working_preview vs build/golden-baseline/default/main.main
    def _assert_bit_exact(buf: bytes | bytearray) -> None:
        # nraw: 40 B shim at 0x40A36000 & hook at 0x40F3D814
        assert (
            bytes(buf[GOLDEN_NRAW_SHIM_VA - VA_BASE : GOLDEN_NRAW_SHIM_VA - VA_BASE + 40])
            == golden[GOLDEN_NRAW_SHIM_VA - VA_BASE : GOLDEN_NRAW_SHIM_VA - VA_BASE + 40]
        )
        assert (
            bytes(buf[0x40F3D814 - VA_BASE : 0x40F3D814 - VA_BASE + 4])
            == golden[0x40F3D814 - VA_BASE : 0x40F3D814 - VA_BASE + 4]
        )
        # liveguard: 36 B shim at 0x40A37000 & hook at 0x44F6C330
        assert (
            bytes(buf[GOLDEN_LIVEGUARD_SHIM_VA - VA_BASE : GOLDEN_LIVEGUARD_SHIM_VA - VA_BASE + 36])
            == golden[GOLDEN_LIVEGUARD_SHIM_VA - VA_BASE : GOLDEN_LIVEGUARD_SHIM_VA - VA_BASE + 36]
        )
        assert (
            bytes(buf[0x44F6C330 - VA_BASE : 0x44F6C330 - VA_BASE + 4])
            == golden[0x44F6C330 - VA_BASE : 0x44F6C330 - VA_BASE + 4]
        )
        # cwburst: 3 shims at 0x40A38200 / 0x40A38240 / 0x40A38280 & all 5 patch words
        for va, length in (
            (GOLDEN_CWBURST_SHIM_A_VA, 44),
            (GOLDEN_CWBURST_SHIM_B_VA, 44),
            (GOLDEN_CWBURST_SHIM_C_VA, 56),
            (0x44F6C3D8, 4),
            (0x44F6C44C, 4),
            (0x44F6C454, 4),
            (0x40F9D00C, 4),
            (0x40F9D06C, 4),
        ):
            assert (
                bytes(buf[va - VA_BASE : va - VA_BASE + length])
                == golden[va - VA_BASE : va - VA_BASE + length]
            ), f"golden mismatch at {va:#x} ({length} B)"
        # Frame-stop reverted strictly back to stock movz x9, #0x7009
        assert (
            bytes(buf[0x40F9D00C - VA_BASE : 0x40F9D00C - VA_BASE + 4])
            == stock[0x40F9D00C - VA_BASE : 0x40F9D00C - VA_BASE + 4]
            == struct.pack("<I", cwburst.FRAME_STOP_STOCK)
        )

    _assert_bit_exact(preview)

    # Now verify full GlobalPlanner + OperationExecutor execution from clean base_main!
    # Rebind stock-harvested upstream mods to the active r32 build profile (as the build pipeline does).
    def _rebind_r32(mod: Modification, *, override_old_hex: str | None = None) -> Modification:
        op = mod.operation
        if override_old_hex is not None and isinstance(op, ByteWrite):
            op = ByteWrite(old_hex=override_old_hex, new_hex=op.new_hex)
        new_target = replace(mod.target, expected_profile=kb.profile.profile_id)
        new_rt = (
            replace(mod.resolved_target, profile_id=kb.profile.profile_id)
            if mod.resolved_target is not None
            else None
        )
        return replace(mod, target=new_target, operation=op, resolved_target=new_rt)

    spaf_af_base = real_env["spaf_af_mod"]
    assert spaf_af_base.resolved_target is not None
    af_off = spaf_af_base.resolved_target.offset
    af_sz = spaf_af_base.resolved_target.size
    spaf_af_for_base = _rebind_r32(
        spaf_af_base,
        override_old_hex=base[af_off : af_off + af_sz].hex(),
    )
    cw_tables_r32 = _rebind_r32(real_env["cw_tables_mod"])
    cw_unit_r32 = _rebind_r32(real_env["cw_unit_mod"])
    cw_frame_stop_r32 = _rebind_r32(real_env["cw_frame_stop_mod"])

    store = ConflictPolicyStore()
    store.load_yaml(CONFLICTS_YAML)
    planner = GlobalPlanner(store)
    build_ctx = BuildContext(
        firmware=FirmwareArtifact(
            artifact_id="artifact:r32-test",
            filename="base-r32.main",
            sha256=sha256_bytes(base),
            size=len(base),
            container_format="raw",
            profile_id=kb.profile.profile_id,
        ),
        profile=kb.profile,
        config=BuildConfig(
            firmware_input=BASE_R32_MAIN_PATH,
            profile=kb.profile.profile_id,
            repo_root=REPO_ROOT,
        ),
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=base,
        stock_image=stock,
    )
    plan = planner.resolve(
        build_ctx,
        [
            spaf_af_for_base,
            cw_tables_r32,
            cw_unit_r32,
            cw_frame_stop_r32,
            *all_int_mods,
        ],
        allocation_policy=AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML),
        active_composers=frozenset(
            {
                "integration.nraw_equivalent_hook",
                "integration.liveguard",
                "integration.cwburst",
            }
        ),
    )

    assert all(r.disposition == "ORDERED_POST_PLACEMENT" for r in plan.resolutions)
    assert len(plan.resolutions) == 6  # nraw hook + liveguard + cwburst (gate1, gate2, kind_const, frame_stop)

    # Execute every PlannedStep onto a fresh bytearray(base) via OperationExecutor!
    fresh_image = bytearray(base)
    executor = OperationExecutor()
    for step in plan.active_steps():
        executor.execute_step(step, fresh_image, build_ctx)

    _assert_bit_exact(fresh_image)


def test_dynamic_code_allocator_placement_at_non_golden_vas(real_env: dict[str, Any]) -> None:
    """Prove all 3 composers dynamically adapt to non-golden CodeAllocator VAs."""
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    specs_by_id = _load_specs_by_id()
    policy = AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML)
    fresh_alloc = CodeAllocator(kb, OccupancyMap(), policy=policy)

    preview = bytearray(real_env["pre_preview"])
    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        stock_main=real_env["stock_main"],
        base_main=real_env["base_main"],
        working_preview=preview,
        code_allocator=fresh_alloc,
        enabled_features=frozenset(
            {
                "fenestra.pure_el1",
                "spaf.single_point_subject_detection",
                "card_wav.custom_shutter_sound",
            }
        ),
    )
    engine = IntegrationEngine(
        [
            specs_by_id["nraw_equivalent_hook"],
            specs_by_id["liveguard"],
            specs_by_id["cwburst"],
        ]
    )
    report = engine.run(ctx)
    assert report.applied_integrations == ("nraw_equivalent_hook", "liveguard", "cwburst")

    # Fresh allocator starts at region base 0x40A32000 (not golden VAs!)
    assert fresh_alloc.occupancy.get("integration.nraw").va == 0x40A32000
    assert fresh_alloc.occupancy.get("integration.liveguard").va == 0x40A33000
    assert fresh_alloc.occupancy.get("integration.cwburst").va == 0x40A33200

    # Verify hooks branch to the dynamically allocated VAs
    w_nraw = struct.unpack_from("<I", preview, 0x40F3D814 - VA_BASE)[0]
    assert decode_arm64_branch_target(w_nraw, 0x40F3D814) == 0x40A32000
    w_lg = struct.unpack_from("<I", preview, 0x44F6C330 - VA_BASE)[0]
    assert decode_arm64_branch_target(w_lg, 0x44F6C330) == 0x40A33000
    w_g1 = struct.unpack_from("<I", preview, 0x44F6C3D8 - VA_BASE)[0]
    assert decode_arm64_branch_target(w_g1, 0x44F6C3D8) == 0x40A33200
    w_g2 = struct.unpack_from("<I", preview, 0x44F6C44C - VA_BASE)[0]
    assert decode_arm64_branch_target(w_g2, 0x44F6C44C) == 0x40A33240
    w_se = struct.unpack_from("<I", preview, 0x40F9D06C - VA_BASE)[0]
    assert decode_arm64_branch_target(w_se, 0x40F9D06C) == 0x40A33280


# ---------------------------------------------------------------------------
# 3. Unicorn ARM64 Execution Tests
# ---------------------------------------------------------------------------


def _build_composed_preview(real_env: dict[str, Any]) -> bytearray:
    """Run all 3 composers at golden CodeAllocator slots and return patched preview image."""
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    specs_by_id = _load_specs_by_id()
    allocator = _make_golden_allocator(kb, up_to="integration.nraw")
    preview = bytearray(real_env["pre_preview"])
    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        stock_main=real_env["stock_main"],
        base_main=real_env["base_main"],
        working_preview=preview,
        code_allocator=allocator,
        enabled_features=frozenset(
            {
                "fenestra.pure_el1",
                "spaf.single_point_subject_detection",
                "card_wav.custom_shutter_sound",
            }
        ),
    )
    nraw_hook.create_composer(specs_by_id["nraw_equivalent_hook"]).compose(ctx)
    liveguard.create_composer(specs_by_id["liveguard"]).compose(ctx)
    allocator.allocate(
        resource_id="native.spaf_defaults",
        owner_feature="native.spaf_defaults",
        modification_id="native.spaf_defaults.shim",
        size=192,
    )
    cwburst.create_composer(specs_by_id["cwburst"]).compose(ctx)
    return preview


@pytest.fixture(scope="module")
def composed_preview(real_env: dict[str, Any]) -> bytes:
    return bytes(_build_composed_preview(real_env))


def test_unicorn_nraw_mapping_and_continuation(composed_preview: bytes) -> None:
    """Unicorn ARM64: N-RAW hook maps {0:0, 1:1, 2:1, 3:0}, stores to [x19,#0x378], exits to 0x40F4101C."""
    expected_map = {0: 0, 1: 1, 2: 1, 3: 0, 4: 4}
    field_va = 0xA0FF0000
    x19_val = field_va - 0x378
    hook_va = 0x40F3D814
    cont_va = nraw_hook.BLOB_CONT_VA

    for val, want in expected_map.items():
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x40A36000, 0x1000)
        uc.mem_map(0x40F3D000, 0x2000)
        uc.mem_map(0x40F41000, 0x1000)
        uc.mem_map(0xA0FF0000, 0x2000)

        uc.mem_write(
            0x40A36000,
            composed_preview[0x40A36000 - VA_BASE : 0x40A36000 - VA_BASE + 0x1000],
        )
        uc.mem_write(
            0x40F3D000,
            composed_preview[0x40F3D000 - VA_BASE : 0x40F3D000 - VA_BASE + 0x2000],
        )
        uc.mem_write(field_va, b"\xff\xff\xff\xff")

        uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0xA0FF1F00)
        uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x40F41FF0)
        uc.reg_write(arm64_const.UC_ARM64_REG_X0, val)
        uc.reg_write(arm64_const.UC_ARM64_REG_X19, x19_val)

        uc.emu_start(hook_va, cont_va, count=64)

        assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == cont_va
        stored = struct.unpack("<I", uc.mem_read(field_va, 4))[0]
        assert stored == want, f"input={val}: stored {stored} != expected {want}"
        assert (uc.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF) == val
        assert uc.reg_read(arm64_const.UC_ARM64_REG_X19) == x19_val
        assert uc.reg_read(arm64_const.UC_ARM64_REG_SP) == 0xA0FF1F00


def test_unicorn_liveguard_wanted_and_unwanted_paths(composed_preview: bytes) -> None:
    """Unicorn ARM64: liveguard replays ldur & returns to 0x44F6C334 when wanted==0,
    and yields to RETURN0_VA (0x44F6C654) returning 0 when wanted!=0."""
    patch_va = 0x44F6C330
    runtime_va = 0x4019F020
    wanted_va = 0x4019FB10
    return0_va = liveguard.RETURN0_VA

    def _run_hook_direct(stub_wanted: int) -> dict[str, Any]:
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x4019F000, 0x2000)
        uc.mem_map(0x40A37000, 0x1000)
        uc.mem_map(0x44F6C000, 0x2000)
        uc.mem_map(0x50000000, 0x1000)
        uc.mem_map(0xA0FF0000, 0x4000)

        uc.mem_write(
            0x40A37000,
            composed_preview[0x40A37000 - VA_BASE : 0x40A37000 - VA_BASE + 0x1000],
        )
        uc.mem_write(
            0x44F6C000,
            composed_preview[0x44F6C000 - VA_BASE : 0x44F6C000 - VA_BASE + 0x2000],
        )
        # Stub runtime() -> non-zero handle; wanted() -> stub_wanted
        uc.mem_write(runtime_va, struct.pack("<II", 0xD2800000 | (0x800 << 5), 0xD65F03C0))
        uc.mem_write(wanted_va, struct.pack("<II", 0x52800000 | (stub_wanted << 5), 0xD65F03C0))

        # Place sentinel value at [x19, #-0xc] to verify replayed `ldur w8, [x19, #-0xc]`
        x19_base = 0xA0FF1068
        uc.mem_write(x19_base - 0xC, struct.pack("<I", 0xCAFE1234))

        # Prepare valid m2_api stack frame for RETURN0_VA epilogue (0x30 bytes)
        sp_entry = 0xA0FF2000
        caller_lr = 0x50000000
        uc.mem_write(
            sp_entry,
            struct.pack(
                "<6Q",
                0xA0FF2100,  # saved x29
                caller_lr,  # saved x30
                0x22222222,  # saved x22
                0x21212121,  # saved x21
                0x20202020,  # saved x20
                0x19191919,  # saved x19
            ),
        )
        x0_sentinel = 0xA0FF0123
        uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_entry)
        uc.reg_write(arm64_const.UC_ARM64_REG_X0, x0_sentinel)
        uc.reg_write(arm64_const.UC_ARM64_REG_X8, 0xDEADBEEF)
        uc.reg_write(arm64_const.UC_ARM64_REG_X19, x19_base)

        stop_va = (patch_va + 4) if stub_wanted == 0 else caller_lr
        visited_return0 = {"hit": False}

        def _code_hook(_uc: Any, addr: int, _sz: int, _ud: Any) -> None:
            if addr == return0_va:
                visited_return0["hit"] = True

        uc.hook_add(unicorn.UC_HOOK_CODE, _code_hook)
        uc.emu_start(patch_va, stop_va, count=128)
        return {
            "pc": uc.reg_read(arm64_const.UC_ARM64_REG_PC),
            "sp": uc.reg_read(arm64_const.UC_ARM64_REG_SP),
            "x0": uc.reg_read(arm64_const.UC_ARM64_REG_X0),
            "w0": uc.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF,
            "w8": uc.reg_read(arm64_const.UC_ARM64_REG_W8) & 0xFFFFFFFF,
            "visited_return0": visited_return0["hit"],
            "sp_entry": sp_entry,
            "x0_sentinel": x0_sentinel,
            "caller_lr": caller_lr,
        }

    # Case A: wanted() == 0 -> replays `ldur w8,[x19,#-0xc]`, returns to 0x44F6C334, preserves x0 & sp
    miss = _run_hook_direct(stub_wanted=0)
    assert miss["pc"] == patch_va + 4 == 0x44F6C334
    assert miss["visited_return0"] is False
    assert miss["x0"] == miss["x0_sentinel"]
    assert miss["sp"] == miss["sp_entry"]
    assert miss["w8"] == 0xCAFE1234

    # Case B: wanted() != 0 -> branches to RETURN0_VA (0x44F6C654) and returns 0 cleanly
    hit = _run_hook_direct(stub_wanted=1)
    assert hit["visited_return0"] is True
    assert hit["pc"] == hit["caller_lr"]
    assert hit["w0"] == 0
    assert hit["sp"] == hit["sp_entry"] + 0x30

    # Case C: Full m2_api execution with REAL Fenestra runtime() & wanted() from base_main
    def _run_m2_api_real_wanted(*, mode_word: int, live_active: bool) -> dict[str, Any]:
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x40000000, 0x10000000)
        uc.mem_map(0xA03BD0000, 0x1000)
        uc.mem_map(CARDWAV_STATE_VA, 0x1000)
        uc.mem_map(0xA0FF0000, 0x10000)
        uc.mem_map(0x50000000, 0x1000)
        uc.mem_write(VA_BASE, composed_preview)

        # Decode real live_ui_engine_get from runtime()+8 (0x4019F028) and return synthetic live_runtime
        bl_word = struct.unpack_from("<I", composed_preview, runtime_va + 8 - VA_BASE)[0]
        engine_get_va = decode_arm64_branch_target(bl_word, runtime_va + 8)
        assert engine_get_va == 0x401EC2F8
        rt_va = 0xA0FF8000
        uc.mem_write(engine_get_va, struct.pack("<IIQ", 0x58000040, 0xD65F03C0, rt_va))

        rt_buf = bytearray(0x5D60)
        struct.pack_into("<II", rt_buf, 0, 0x4C415231, 0x5D60)
        if live_active:
            struct.pack_into("<I", rt_buf, 0x6C0, 1)
            struct.pack_into("<I", rt_buf, 0x46A8, 1)
        uc.mem_write(rt_va, bytes(rt_buf))
        uc.mem_write(liveguard.PHOTO_MODE_VA, struct.pack("<I", mode_word))

        # Card-WAV state: selected=1, pcm=0xA0F00000, pcm_bytes=288000
        uc.mem_write(CARDWAV_STATE_VA + 0x5C4, struct.pack("<I", 1))
        uc.mem_write(CARDWAV_STATE_VA + 0x48, struct.pack("<Q", 0xA0F00000))
        uc.mem_write(CARDWAV_STATE_VA + 0x5C8, struct.pack("<I", 288000))

        args_in = (1, 1, 0, STOCK_CALLBACK_VA) + (0,) * 4 + (CALLER_STILL_VA,) + (0,) * 7
        args_va = 0xA0FF0000
        uc.mem_write(args_va, struct.pack("<16Q", *args_in))
        uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0xA0FFFF00)
        uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
        uc.reg_write(arm64_const.UC_ARM64_REG_X0, args_va)

        uc.emu_start(CARDWAV_API_VA, 0x50000000, count=4000)
        return {
            "pc": uc.reg_read(arm64_const.UC_ARM64_REG_PC),
            "sp": uc.reg_read(arm64_const.UC_ARM64_REG_SP),
            "w0": uc.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF,
            "args": struct.unpack("<16Q", uc.mem_read(args_va, 128)),
            "args_in": args_in,
            "active": struct.unpack("<I", uc.mem_read(CARDWAV_STATE_VA + 8, 4))[0],
        }

    # Live active + photo mode -> yields cleanly, args untouched, active == 0
    real_hit = _run_m2_api_real_wanted(mode_word=0, live_active=True)
    assert real_hit["pc"] == 0x50000000
    assert real_hit["sp"] == 0xA0FFFF00
    assert real_hit["w0"] == 0
    assert real_hit["args"] == real_hit["args_in"]
    assert real_hit["active"] == 0

    # Video mode (mode_word=1) -> wanted() == 0 -> Card-WAV substitutes callback & sets active=1
    real_miss = _run_m2_api_real_wanted(mode_word=1, live_active=True)
    assert real_miss["pc"] == 0x50000000
    assert real_miss["sp"] == 0xA0FFFF00
    assert real_miss["w0"] == 0
    assert 0x44F6CCD0 <= real_miss["args"][3] < 0x44F6D0D0
    assert real_miss["active"] == 1


def test_liveguard_has_const_load_terminator_and_clobber_safety() -> None:
    """Unit test ``_has_const_load`` basic-block terminator, call, and clobber safety + ``_cbz``."""
    target = liveguard.PHOTO_MODE_VA
    start_va = VA_BASE + 0x100

    # 1) Clean movz/movk/movk loads 0xA03BD062C -> True
    clean = bytearray(0x200)
    struct.pack_into("<3I", clean, 0x100, 0xD280C589, 0xF2A077A9, 0xF2C00149)
    assert liveguard._has_const_load(clean, start_va, start_va + 12, target, va_base=VA_BASE) is True

    # 2) Clobbered by ALU (`add x9, x9, #1`) or load (`ldr w9, [x9]`) or call (`bl .+4`) -> False
    for clobber_word in (
        0x91000529,  # add x9, x9, #1
        0xB9400129,  # ldr w9, [x9]
        0x94000001,  # bl .+4 (clobbers caller-saved x0..x18, x30)
    ):
        buf = bytearray(0x200)
        struct.pack_into("<4I", buf, 0x100, 0xD280C589, 0xF2A077A9, clobber_word, 0xF2C00149)
        assert liveguard._has_const_load(buf, start_va, start_va + 16, target, va_base=VA_BASE) is False

    # 3) Unconditional terminators split basic blocks -> False
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    for term_word, exp_mn in (
        (0x14000002, "b"),
        (0xD61F0200, "br"),
        (0xD65F03C0, "ret"),
        (0xD69F03E0, "eret"),
        (0x00000000, "udf"),
        (0xD4000001, "svc"),
        (0xD4200000, "brk"),
        (0xD65F0BFF, "retaa"),
    ):
        ins = next(md.disasm(struct.pack("<I", term_word), start_va + 4), None)
        assert ins is not None and ins.mnemonic == exp_mn
        buf = bytearray(0x200)
        struct.pack_into("<4I", buf, 0x100, 0xD280C589, term_word, 0xF2A077A9, 0xF2C00149)
        assert liveguard._has_const_load(buf, start_va, start_va + 16, target, va_base=VA_BASE) is False

    # 4) Conditional branch (`b.ne .+8`) does NOT terminate fall-through -> True
    cond = bytearray(0x200)
    struct.pack_into("<4I", cond, 0x100, 0xD280C589, 0x54000041, 0xF2A077A9, 0xF2C00149)
    assert liveguard._has_const_load(cond, start_va, start_va + 16, target, va_base=VA_BASE) is True

    # 5) _cbz signed 19-bit boundaries & invalid args
    pc = 0x40200000
    for delta in (0x0C, 0, -4, -0x100000, 0xFFFFC):
        w = liveguard._cbz(0, delta)
        assert liveguard._cbz_target(w, pc) == pc + delta
    for bad_delta in (0x100000, -0x100004, 2, -2):
        with pytest.raises(ValueError):
            liveguard._cbz(0, bad_delta)
    for bad_reg in (-1, 32):
        with pytest.raises(ValueError):
            liveguard._cbz(bad_reg, 0x0C)


def test_unicorn_cwburst_shims_a_b_all_kinds_and_shim_c_tail_release(
    composed_preview: bytes,
) -> None:
    """Unicorn ARM64:
    - SHIM_A & SHIM_B accept EXACTLY {6, 13, 17, 21, 25} across kinds 0..31 (+ out-of-range).
    - SHIM_C sets cxx_release=1 & increments cxx_stops iff cxx_enabled && !cxx_release.
    """
    accepted = set(cwburst.CXX_KINDS)
    assert accepted == {6, 13, 17, 21, 25}

    # --- SHIM_A (gate1: 0x44F6C3D8 -> 0x40A38200 -> 0x44F6C3DC) & SHIM_B (gate2: 0x44F6C44C -> 0x40A38240 -> 0x44F6C450) ---
    for gate_va, return_va in ((0x44F6C3D8, 0x44F6C3DC), (0x44F6C44C, 0x44F6C450)):
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x40A38000, 0x1000)
        uc.mem_map(0x44F6C000, 0x2000)
        uc.mem_write(
            0x40A38000,
            composed_preview[0x40A38000 - VA_BASE : 0x40A38000 - VA_BASE + 0x1000],
        )
        uc.mem_write(
            0x44F6C000,
            composed_preview[0x44F6C000 - VA_BASE : 0x44F6C000 - VA_BASE + 0x2000],
        )
        for kind in (*range(32), 32, 33, 64, 0x100000, 0xFFFFFFFF):
            uc.reg_write(arm64_const.UC_ARM64_REG_X8, kind)
            uc.reg_write(arm64_const.UC_ARM64_REG_X9, 0x11111111)
            uc.reg_write(arm64_const.UC_ARM64_REG_X10, 0x22222222)
            uc.reg_write(arm64_const.UC_ARM64_REG_NZCV, 0)
            uc.emu_start(gate_va, return_va, count=32)
            assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == return_va
            z_flag = (uc.reg_read(arm64_const.UC_ARM64_REG_NZCV) >> 30) & 1
            want_eq = 1 if kind in accepted else 0
            assert z_flag == want_eq, (
                f"gate {gate_va:#x} kind={kind}: Z={z_flag}, expected {want_eq}"
            )

    # --- SHIM_C (seq_end: 0x40F9D06C -> 0x40A38280 -> 0x40F9D070..0x40F9D080) ---
    seq_end_va = 0x40F9D06C
    seq_end_after_clear = 0x40F9D080  # right after `strb wzr, [x8]` at 0x40F9D07C
    state_page = cwburst.STATE_BASE & ~0xFFF
    seq_flag_va = 0xA03BC7014
    seq_flag_page = seq_flag_va & ~0xFFF

    for enabled, rel_before, stops_before, want_rel, want_stops in (
        (1, 0, 7, 1, 8),  # cxx_enabled && !cxx_release -> sets cxx_release=1, increments cxx_stops
        (0, 0, 7, 0, 7),  # disabled -> no-op
        (1, 1, 7, 1, 7),  # already released -> no-op
        (0, 1, 7, 1, 7),  # disabled & already released -> no-op
    ):
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x40A38000, 0x1000)
        uc.mem_map(0x40F9D000, 0x1000)
        uc.mem_map(state_page, 0x1000)
        uc.mem_map(seq_flag_page, 0x1000)

        uc.mem_write(
            0x40A38000,
            composed_preview[0x40A38000 - VA_BASE : 0x40A38000 - VA_BASE + 0x1000],
        )
        uc.mem_write(
            0x40F9D000,
            composed_preview[0x40F9D000 - VA_BASE : 0x40F9D000 - VA_BASE + 0x1000],
        )
        uc.mem_write(cwburst.STATE_BASE + cwburst.CXX_ENABLED_OFF, struct.pack("<I", enabled))
        uc.mem_write(cwburst.STATE_BASE + cwburst.CXX_RELEASE_OFF, struct.pack("<I", rel_before))
        uc.mem_write(cwburst.STATE_BASE + cwburst.CXX_STOPS_OFF, struct.pack("<I", stops_before))
        uc.mem_write(seq_flag_va, b"\x01")

        uc.emu_start(seq_end_va, seq_end_after_clear, count=64)
        assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == seq_end_after_clear
        got_rel = struct.unpack(
            "<I", uc.mem_read(cwburst.STATE_BASE + cwburst.CXX_RELEASE_OFF, 4)
        )[0]
        got_stops = struct.unpack(
            "<I", uc.mem_read(cwburst.STATE_BASE + cwburst.CXX_STOPS_OFF, 4)
        )[0]
        assert got_rel == want_rel, f"enabled={enabled} rel={rel_before}: got_rel={got_rel}"
        assert got_stops == want_stops, f"enabled={enabled} rel={rel_before}: got_stops={got_stops}"
        # Original sequence_end function cleared [0xA03BC7014] to 0
        assert uc.reg_read(arm64_const.UC_ARM64_REG_X8) == seq_flag_va
        assert bytes(uc.mem_read(seq_flag_va, 1)) == b"\x00"


# ---------------------------------------------------------------------------
# 4. Negative Tests: Drifted Preimages, Non-Zero Shim Regions, Missing Photo-Mode Load
# ---------------------------------------------------------------------------


def test_nraw_negative_drifted_preimages_and_nonzero_shim(real_env: dict[str, Any]) -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    stock = real_env["stock_main"]
    base = real_env["base_main"]
    preview = real_env["pre_preview"]

    # 1) Non-zero shim region in stock, base, or working_preview
    for which in ("stock", "base", "working_preview"):
        s_buf = bytearray(stock)
        b_buf = bytearray(base)
        p_buf = bytearray(preview)
        target = {"stock": s_buf, "base": b_buf, "working_preview": p_buf}[which]
        target[GOLDEN_NRAW_SHIM_VA - VA_BASE + 8] = 0xAA
        with pytest.raises(IntegrationError, match=f"not zero in {which}"):
            nraw_hook.derive_nraw_spec(
                bytes(b_buf),
                p_buf,
                bytes(s_buf),
                allocated_va=GOLDEN_NRAW_SHIM_VA,
                profile=kb.profile,
                handler_va=0x40951510,
                hook_va=0x40F3D814,
            )

    # 2) Drifted handler instruction at 0x40951510
    bad_base = bytearray(base)
    struct.pack_into("<I", bad_base, 0x40951510 - VA_BASE, 0xD503201F)  # nop
    with pytest.raises(IntegrationError, match="handler shape mismatch"):
        nraw_hook.derive_nraw_spec(
            bytes(bad_base),
            preview,
            stock,
            allocated_va=GOLDEN_NRAW_SHIM_VA,
            profile=kb.profile,
            handler_va=0x40951510,
            hook_va=0x40F3D814,
        )

    # 3) Drifted handler tail branch target (!= 0x40F3E790)
    bad_tail = bytearray(base)
    struct.pack_into(
        "<I",
        bad_tail,
        0x40951534 - VA_BASE,
        encode_arm64_branch(0x40951534, 0x40F3E794, link=False),
    )
    with pytest.raises(IntegrationError, match="handler tail branch"):
        nraw_hook.derive_nraw_spec(
            bytes(bad_tail),
            preview,
            stock,
            allocated_va=GOLDEN_NRAW_SHIM_VA,
            profile=kb.profile,
            handler_va=0x40951510,
            hook_va=0x40F3D814,
        )

    # 4) Drifted post-SPAF equivalent store at 0x40F3D814
    bad_store = bytearray(preview)
    struct.pack_into("<I", bad_store, 0x40F3D814 - VA_BASE, 0xD503201F)
    with pytest.raises(IntegrationError, match="equivalent store mismatch"):
        nraw_hook.derive_nraw_spec(
            base,
            bad_store,
            stock,
            allocated_va=GOLDEN_NRAW_SHIM_VA,
            profile=kb.profile,
            handler_va=0x40951510,
            hook_va=0x40F3D814,
        )

    # 5) Drifted continuation branch at 0x40F3D818 (!= 0x40F4101C)
    bad_cont = bytearray(preview)
    struct.pack_into("<I", bad_cont, 0x40F3D818 - VA_BASE, 0xD503201F)
    with pytest.raises(IntegrationError, match="blob continuation"):
        nraw_hook.derive_nraw_spec(
            base,
            bad_cont,
            stock,
            allocated_va=GOLDEN_NRAW_SHIM_VA,
            profile=kb.profile,
            handler_va=0x40951510,
            hook_va=0x40F3D814,
        )

    # 6) Composer rejects non-zero stock/base at CodeAllocator slot
    specs_by_id = _load_specs_by_id()
    bad_stock_for_compose = bytearray(stock)
    bad_stock_for_compose[GOLDEN_NRAW_SHIM_VA - VA_BASE] = 0x01
    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        stock_main=bytes(bad_stock_for_compose),
        base_main=base,
        working_preview=bytearray(preview),
        code_allocator=_make_golden_allocator(kb, up_to="integration.nraw"),
        enabled_features=frozenset({"fenestra.pure_el1", "spaf.single_point_subject_detection"}),
    )
    with pytest.raises(IntegrationError, match="not zero in stock"):
        nraw_hook.create_composer(specs_by_id["nraw_equivalent_hook"]).compose(ctx)


def test_liveguard_negative_drifted_preimages_nonzero_and_missing_photo_mode(
    real_env: dict[str, Any],
) -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    stock = real_env["stock_main"]
    base = real_env["base_main"]
    preview = real_env["pre_preview"]

    # 1) Non-zero shim region in stock, base, or working_preview
    for which in ("stock", "base", "working_preview"):
        s_buf = bytearray(stock)
        b_buf = bytearray(base)
        p_buf = bytearray(preview)
        target = {"stock": s_buf, "base": b_buf, "working_preview": p_buf}[which]
        target[GOLDEN_LIVEGUARD_SHIM_VA - VA_BASE + 4] = 0x55
        with pytest.raises(IntegrationError, match=f"not zero in {which}"):
            liveguard.derive_liveguard_spec(
                bytes(b_buf),
                p_buf,
                bytes(s_buf),
                allocated_va=GOLDEN_LIVEGUARD_SHIM_VA,
                profile=kb.profile,
                runtime_va=0x4019F020,
                wanted_va=0x4019FB10,
                hook_va=0x44F6C330,
            )

    # 2) Missing photo-mode load in wanted() (NOP body) and drifted photo-mode constant (+4)
    nop_wanted = bytearray(base)
    w_off = 0x4019FB10 - VA_BASE
    for i in range(1, 24):
        struct.pack_into("<I", nop_wanted, w_off + i * 4, 0xD503201F)
    with pytest.raises(IntegrationError, match="photo-mode"):
        liveguard.derive_liveguard_spec(
            bytes(nop_wanted),
            preview,
            stock,
            allocated_va=GOLDEN_LIVEGUARD_SHIM_VA,
            profile=kb.profile,
            runtime_va=0x4019F020,
            wanted_va=0x4019FB10,
            hook_va=0x44F6C330,
        )

    drifted_const = bytearray(base)
    movz_off = (0x4019FB10 + 0x34) - VA_BASE
    assert struct.unpack_from("<I", drifted_const, movz_off)[0] == 0xD280C589
    struct.pack_into("<I", drifted_const, movz_off, 0xD280C609)  # 0xA03BD0630
    with pytest.raises(IntegrationError, match="photo-mode"):
        liveguard.derive_liveguard_spec(
            bytes(drifted_const),
            preview,
            stock,
            allocated_va=GOLDEN_LIVEGUARD_SHIM_VA,
            profile=kb.profile,
            runtime_va=0x4019F020,
            wanted_va=0x4019FB10,
            hook_va=0x44F6C330,
        )

    # 3) Oversized wanted() cbz span (> 0x200) and drifted runtime() head/tail
    far_cbz = bytearray(base)
    far_delta = 0x204
    struct.pack_into("<I", far_cbz, w_off, 0xB4000000 | ((far_delta // 4) << 5) | 0)
    struct.pack_into("<I", far_cbz, w_off + far_delta, 0xD65F03C0)
    with pytest.raises(IntegrationError, match=r"wanted\(\) head changed"):
        liveguard.derive_liveguard_spec(
            bytes(far_cbz),
            preview,
            stock,
            allocated_va=GOLDEN_LIVEGUARD_SHIM_VA,
            profile=kb.profile,
            runtime_va=0x4019F020,
            wanted_va=0x4019FB10,
            hook_va=0x44F6C330,
        )

    for rt_va, match in ((0x4019F020, r"runtime\(\) head"), (0x4019F020 + 0x3C, r"runtime\(\) tail")):
        bad_rt = bytearray(base)
        struct.pack_into("<I", bad_rt, rt_va - VA_BASE, 0xD503201F)
        with pytest.raises(IntegrationError, match=match):
            liveguard.derive_liveguard_spec(
                bytes(bad_rt),
                preview,
                stock,
                allocated_va=GOLDEN_LIVEGUARD_SHIM_VA,
                profile=kb.profile,
                runtime_va=0x4019F020,
                wanted_va=0x4019FB10,
                hook_va=0x44F6C330,
            )

    # 4) Drifted m2_api sites (-8, -4, 0, RETURN0_VA)
    for va, match in (
        (0x44F6C328, "selected load"),
        (0x44F6C32C, "selected zero-branch"),
        (0x44F6C330, "patch site word"),
        (0x44F6C654, "return-0 exit"),
    ):
        bad_prev = bytearray(preview)
        struct.pack_into("<I", bad_prev, va - VA_BASE, 0xD503201F)
        with pytest.raises(IntegrationError, match=match):
            liveguard.derive_liveguard_spec(
                base,
                bad_prev,
                stock,
                allocated_va=GOLDEN_LIVEGUARD_SHIM_VA,
                profile=kb.profile,
                runtime_va=0x4019F020,
                wanted_va=0x4019FB10,
                hook_va=0x44F6C330,
            )


def test_cwburst_negative_drifted_preimages_and_nonzero_shim(real_env: dict[str, Any]) -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    stock = real_env["stock_main"]
    base = real_env["base_main"]
    preview = real_env["pre_preview"]

    # 1) Non-zero shim region in stock, base, or working_preview
    for which in ("stock", "base", "working_preview"):
        s_buf = bytearray(stock)
        b_buf = bytearray(base)
        p_buf = bytearray(preview)
        target = {"stock": s_buf, "base": b_buf, "working_preview": p_buf}[which]
        target[GOLDEN_CWBURST_SHIM_A_VA - VA_BASE + 0x50] = 0x77
        with pytest.raises(IntegrationError, match=f"not zero in {which}"):
            cwburst.derive_cwburst_spec(
                p_buf,
                bytes(s_buf),
                bytes(b_buf),
                allocated_va=GOLDEN_CWBURST_SHIM_A_VA,
                profile=kb.profile,
                gate1_va=0x44F6C3D8,
                gate2_va=0x44F6C44C,
                frame_stop_va=0x40F9D00C,
                seq_end_va=0x40F9D06C,
                knowledge=kb,
            )

    # 2) Drifted preimages across all checked sites
    for va, match in (
        (0x44F6C3D4, "kind load"),
        (0x44F6C448, "kind load"),
        (0x44F6C3D8, "kind gates drifted"),
        (0x44F6C44C, "kind gates drifted"),
        (0x44F6C454, "slot-kind constant"),
        (0x40F9D06C, "seq-end site"),
        (0x40F9D070, "seq-end function tail"),
        (0x40F9D074, "seq-end function tail"),
        (0x40F9D07C, "seq-end function tail"),
    ):
        bad_prev = bytearray(preview)
        struct.pack_into("<I", bad_prev, va - VA_BASE, 0xD503201F)
        with pytest.raises(IntegrationError, match=match):
            cwburst.derive_cwburst_spec(
                bad_prev,
                stock,
                base,
                allocated_va=GOLDEN_CWBURST_SHIM_A_VA,
                profile=kb.profile,
                gate1_va=0x44F6C3D8,
                gate2_va=0x44F6C44C,
                frame_stop_va=0x40F9D00C,
                seq_end_va=0x40F9D06C,
                knowledge=kb,
            )

    # 3) frame_stop not branching into Card-WAV unit [0x44F6C000, 0x44F74000)
    bad_fs = bytearray(preview)
    struct.pack_into(
        "<I",
        bad_fs,
        0x40F9D00C - VA_BASE,
        encode_arm64_branch(0x40F9D00C, 0x40F9D000, link=False),
    )
    with pytest.raises(IntegrationError, match="does not branch into the card-wav unit"):
        cwburst.derive_cwburst_spec(
            bad_fs,
            stock,
            base,
            allocated_va=GOLDEN_CWBURST_SHIM_A_VA,
            profile=kb.profile,
            gate1_va=0x44F6C3D8,
            gate2_va=0x44F6C44C,
            frame_stop_va=0x40F9D00C,
            seq_end_va=0x40F9D06C,
            knowledge=kb,
        )

    # 4) Drifted stock word at 0x40F9D00C
    bad_stock = bytearray(stock)
    struct.pack_into("<I", bad_stock, 0x40F9D00C - VA_BASE, 0xD503201F)
    with pytest.raises(IntegrationError, match="stock word"):
        cwburst.derive_cwburst_spec(
            preview,
            bytes(bad_stock),
            base,
            allocated_va=GOLDEN_CWBURST_SHIM_A_VA,
            profile=kb.profile,
            gate1_va=0x44F6C3D8,
            gate2_va=0x44F6C44C,
            frame_stop_va=0x40F9D00C,
            seq_end_va=0x40F9D06C,
            knowledge=kb,
        )
