"""Tests for Stage 7 Part B-1 Integration Composers:
- ``spaf_relocation``
- ``spaf_menu_filter``
- ``extbank_persistence``
- ``text_resolver_chain``

Includes AST architectural guardrails (zero ``z8aio`` imports & zero hardcoded VAs),
synthetic ARM64 relocation checks, full real-data integration through ``IntegrationEngine``
with bit-exact verification against Golden Baseline ``0xF9CAEA98``, Unicorn ARM64 execution
tests (relocation equivalence, SPAF hit, and three-party miss stack/register preservation),
and fail-closed negative tests.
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
from adapters.fenestra_z8 import FenestraZ8Adapter
from adapters.spaf import SpafAdapter, SpafHarvestData, SpafHookData, SpafUnitData
from framework.adapter.base import AdapterExecutionContext
from framework.core.artifacts import ModificationSourceType
from framework.integration import (
    IntegrationContext,
    IntegrationEngine,
    IntegrationError,
    load_integration_specs,
    resolve_modfusion_revision,
)
from framework.knowledge import KnowledgeBase, ProfileRegistry
from framework.modification.operations import (
    ByteWrite,
    CodeRelocation,
    HookChain,
    ResourceAppend,
    Trampoline,
)
from framework.modification.registry import UnifiedModificationRegistry
from framework.resources import (
    AllocationPolicy,
    CodeAllocator,
    IdAllocator,
    OccupancyMap,
)
from integration.composers.extbank_persistence import (
    ACQUIRE_SITE_ARENA_OFF,
    CARRIER_PATCH_TAGS,
    EXTBANK_ITEM_ENTRY_VA,
    MOV_X0_XZR,
    PHOTO_ITEM_ENTRY_VA,
    drop_carrier_repoints,
    neutralize_toggle_stub,
    verify_extbank_integrity,
)
from integration.composers.spaf_menu_filter import (
    ASSET_RANGES,
    EXPECTED_PASSTHROUGH_COUNT,
    KEEP_HOOK_SITE,
    LANGUAGE35_DIR_VA,
    MENU_NAV_SITE,
    MENU_PAGE_SITE,
    PASSTHROUGH_STUB_SIGNATURES,
    STOCK_BODY_WINDOW,
    derive_menu_dispositions,
)
from integration.composers.spaf_relocation import (
    SpafWorkingState,
    decode_branch_target,
    reencode_branch,
    relocate_spaf_harvest,
    scan_absolute_refs,
)
from integration.composers.text_chain import (
    CARDWAV_ID_COUNT,
    CHAIN_VA,
    OLD_SPAF_STRING_ID,
    STOCK_134_WORD,
    TextChainSpec,
    TextResolverChainComposer,
    enumerate_spaf_id_touchpoints,
    migrate_cardwav_unit_ids,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"
INTEGRATIONS_YAML = REPO_ROOT / "integration" / "registry" / "integrations.yaml"
RESOURCE_POLICY_YAML = REPO_ROOT / "policies" / "resource-allocation.yaml"
STOCK_PACKAGE_PATH = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"
STOCK_MAIN_PATH = REPO_ROOT / "build" / "inputs" / "stock_main.bi"
CARDWAV_CACHE_DIR = REPO_ROOT / "build" / "cardwav-ref"
GOLDEN_MAIN_PATH = REPO_ROOT / "build" / "golden-baseline" / "default" / "main.main"

VA_BASE = 0x40160000
B1_INTEGRATION_IDS: tuple[str, ...] = (
    "spaf_relocation",
    "spaf_menu_filter",
    "extbank_persistence",
    "text_resolver_chain",
)
COMPOSER_FILES: tuple[Path, ...] = (
    REPO_ROOT / "integration" / "composers" / "spaf_relocation.py",
    REPO_ROOT / "integration" / "composers" / "spaf_menu_filter.py",
    REPO_ROOT / "integration" / "composers" / "extbank_persistence.py",
    REPO_ROOT / "integration" / "composers" / "text_chain.py",
)


def _load_r32_kb() -> KnowledgeBase:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    return KnowledgeBase.load_for_profile(reg.get("nikon-z8-c3.11-fenestra-r32"))


def _encode_b(target: int, pc: int) -> int:
    delta = target - pc
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return 0x14000000 | ((delta // 4) & 0x03FFFFFF)


def _encode_bl(target: int, pc: int) -> int:
    delta = target - pc
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return 0x94000000 | ((delta // 4) & 0x03FFFFFF)


# ---------------------------------------------------------------------------
# 1. Architectural Guardrails (AST zero-z8aio imports & zero hardcoded VAs)
# ---------------------------------------------------------------------------


def test_ast_zero_z8aio_imports_and_no_hardcoded_target_vas() -> None:
    """Assert ZERO imports from ``z8aio`` and ZERO hardcoded allocated VAs across all 4 composers."""
    for py_path in COMPOSER_FILES:
        assert py_path.is_file(), f"missing composer file: {py_path}"
        source = py_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_path))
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

        lower_src = source.lower()
        for forbidden_va in ("0x40a32000", "0x40a33000", "0x40a35000"):
            assert forbidden_va not in lower_src, (
                f"hardcoded allocated VA {forbidden_va} found in {py_path.name}"
            )


# ---------------------------------------------------------------------------
# 2. Synthetic ARM64 Relocation & Card-WAV Migration Unit Tests
# ---------------------------------------------------------------------------


def test_reencode_branch_and_synthetic_unit_relocation() -> None:
    old_core_va = 0x401A0000
    old_arena_va = 0x401E4000
    new_core_va = 0x40A40000
    new_arena_va = 0x40A41000

    # Roundtrip + error checks
    pc = 0x4032E130
    w = _encode_b(old_core_va + 0x40, pc)
    assert reencode_branch(w, pc, old_core_va + 0x40) == w
    with pytest.raises(ValueError, match="not a b/bl"):
        reencode_branch(0xD503201F, pc, old_core_va + 0x40)
    with pytest.raises(ValueError, match="out of range"):
        reencode_branch(w, pc, pc + (1 << 28))

    words = (
        _encode_b(old_core_va + 0x10, old_core_va),  # +0x00 intra-unit branch: unchanged
        0x401A0028,  # +0x04 self-ref literal: +delta
        _encode_bl(0x4032E134, old_core_va + 0x08),  # +0x08 stock bl: re-encoded
        0x4032E134,  # +0x0C stock literal: unchanged
        0xD503201F,  # +0x10 nop
        0x401E4000,  # +0x14 arena ref: -> new_arena_va
        0x52800509,  # +0x18 movz w9, #0x28
        0x72A80349,  # +0x1C movk w9, #0x401a, lsl #16 -> 0x401A0028
    )
    core_blob = b"".join(struct.pack("<I", x) for x in words) + b"\x00" * 32

    refs = scan_absolute_refs(core_blob, old_core_va)
    assert {"branch", "word32", "movzmovk"}.issubset({r.kind for r in refs})
    assert {0x401A0028, 0x4032E134, 0x401E4000}.issubset({r.value for r in refs})

    harvest = SpafHarvestData(
        units={
            "core": SpafUnitData("core", old_core_va - VA_BASE, old_core_va, core_blob),
            "arena": SpafUnitData("arena", old_arena_va - VA_BASE, old_arena_va, b"\x00" * 7600),
        },
        spans=(),
        patches=(),
        hooks=(
            SpafHookData(
                index=0,
                offset=CHAIN_VA - VA_BASE,
                va=CHAIN_VA,
                old=bytes.fromhex("098995d2"),
                new=struct.pack("<I", _encode_b(old_core_va + 0x28, CHAIN_VA)),
                symbol="fx_z8_menu_text",
                is_text_resolver=True,
                is_passthrough=False,
            ),
        ),
    )

    relocated, stats = relocate_spaf_harvest(harvest, new_core_va, new_arena_va)
    rel_core = relocated.units["core"].data
    out_words = struct.unpack_from("<8I", rel_core, 0)
    delta = new_core_va - old_core_va

    assert out_words[0] == words[0]
    assert out_words[1] == 0x401A0028 + delta
    assert out_words[2] == _encode_bl(0x4032E134, new_core_va + 0x08)
    assert out_words[3] == 0x4032E134
    assert out_words[5] == new_arena_va
    assert out_words[6] == 0x52800509
    assert ((out_words[7] >> 5) & 0xFFFF) == (new_core_va >> 16)
    assert struct.unpack("<I", relocated.hooks[0].new)[0] == _encode_b(new_core_va + 0x28, CHAIN_VA)
    assert stats["changed_hook_indices"] == [0]


@pytest.mark.parametrize(
    "bad_word",
    [
        0x52818A80,  # mov w0, #0xc54 (movz imm16)
        0x39715128,  # ldrb w8, [x9, #0xc54]
        0x71313C62,  # subs w2, w3, #0xc4f (not cmp/add/sub)
    ],
)
def test_migrate_cardwav_unit_ids_rejects_unexpected_encoding_and_word32(bad_word: int) -> None:
    blob = struct.pack("<III", 0x7131503F, bad_word, 0xD65F03C0)
    with pytest.raises(IntegrationError, match="unexpected encoding"):
        migrate_cardwav_unit_ids(blob, 0x44F6C000, 0x35A)

    lit_blob = struct.pack("<III", 0xD65F03C0, 0xD65F03C0, 0xC55)
    with pytest.raises(IntegrationError, match="word32"):
        migrate_cardwav_unit_ids(lit_blob, 0x44F6C000, 0x35A)


# ---------------------------------------------------------------------------
# 3. Full Real-Data Integration Fixture (Spaf + CardWav + Fenestra r32 -> B-1 Engine)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def real_b1_pipeline(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Execute SpafAdapter + CardWavAdapter + FenestraZ8Adapter (cached r32) through
    IntegrationEngine for all 4 Stage 7 Part B-1 composers."""
    assert STOCK_MAIN_PATH.is_file(), f"missing stock_main.bi at {STOCK_MAIN_PATH}"
    assert STOCK_PACKAGE_PATH.is_file(), f"missing stock Z_8_0311.bin at {STOCK_PACKAGE_PATH}"
    assert GOLDEN_MAIN_PATH.is_file(), f"missing Golden Baseline at {GOLDEN_MAIN_PATH}"

    work_dir = tmp_path_factory.mktemp("b1_composers")
    stock_main = STOCK_MAIN_PATH.read_bytes()
    kb = _load_r32_kb()

    fen_out = FenestraZ8Adapter(REPO_ROOT).execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=work_dir / "fenestra",
            stock_package_path=STOCK_PACKAGE_PATH,
            stock_main=stock_main,
            allow_cached_intermediate=True,
        )
    )
    assert fen_out.intermediate_bytes is not None
    base_main = fen_out.intermediate_bytes

    spaf_out = SpafAdapter(REPO_ROOT).execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=work_dir / "spaf",
            stock_main=stock_main,
        )
    )

    cw_options = {"out_dir": str(CARDWAV_CACHE_DIR)} if CARDWAV_CACHE_DIR.is_dir() else {}
    cw_out = CardWavAdapter(REPO_ROOT).execute(
        AdapterExecutionContext(
            repo_root=REPO_ROOT,
            work_dir=work_dir / "cardwav",
            stock_package_path=STOCK_PACKAGE_PATH,
            stock_main=stock_main,
            allow_cached_intermediate=True,
            options=cw_options,
        )
    )

    all_specs = load_integration_specs(INTEGRATIONS_YAML)
    b1_specs = [s for s in all_specs if s.integration_id in B1_INTEGRATION_IDS]
    engine = IntegrationEngine(b1_specs)

    policy = AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML)
    code_alloc = CodeAllocator(kb, OccupancyMap(), policy=policy)
    id_alloc = IdAllocator.from_knowledge(kb)
    registry = UnifiedModificationRegistry()

    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        stock_main=stock_main,
        base_main=base_main,
        code_allocator=code_alloc,
        id_allocator=id_alloc,
        registry=registry,
        adapter_outputs={
            "fenestra_z8": fen_out,
            "spaf": spaf_out,
            "card_wav": cw_out,
        },
        enabled_features=frozenset(
            {
                "fenestra.pure_el1",
                "spaf.single_point_subject_detection",
                "card_wav.custom_shutter_sound",
            }
        ),
    )

    report = engine.run(ctx)
    return {
        "kb": kb,
        "stock_main": stock_main,
        "base_main": base_main,
        "golden_main": GOLDEN_MAIN_PATH.read_bytes(),
        "fen_out": fen_out,
        "spaf_out": spaf_out,
        "cw_out": cw_out,
        "code_alloc": code_alloc,
        "id_alloc": id_alloc,
        "registry": registry,
        "ctx": ctx,
        "report": report,
    }


def test_dynamic_allocations_supersedes_and_provenance(real_b1_pipeline: dict[str, Any]) -> None:
    """Verify CodeAllocator VAs, IdAllocator IDs, supersession graph, and dynamic provenance."""
    report = real_b1_pipeline["report"]
    ctx: IntegrationContext = real_b1_pipeline["ctx"]
    registry: UnifiedModificationRegistry = real_b1_pipeline["registry"]
    code_alloc: CodeAllocator = real_b1_pipeline["code_alloc"]
    id_alloc: IdAllocator = real_b1_pipeline["id_alloc"]

    # 1) Exact DAG execution order across all 4 composers
    assert report.applied_integrations == B1_INTEGRATION_IDS
    assert len(report.audit_metadata["pipeline_steps"]) == 12

    # 2) Dynamic CodeAllocator slots (never hardcoded)
    core_a = code_alloc.occupancy.get("spaf.core")
    arena_a = code_alloc.occupancy.get("spaf.arena")
    shim_a = code_alloc.occupancy.get("integration.text_chain")
    assert (core_a.start, core_a.size) == (0x40A32000, 1552)
    assert (arena_a.start, arena_a.size) == (0x40A33000, 7600)
    assert (shim_a.start, shim_a.size) == (0x40A35000, 32)
    assert {a.resource_id for a in report.allocations} == {
        "spaf.core",
        "spaf.arena",
        "integration.text_chain",
    }

    # 3) Dynamic FKB IdAllocator allocations (0xFAD + 0xFAE..0xFC2)
    all_ids = id_alloc.all_allocations()
    assert len(all_ids) == 1 + CARDWAV_ID_COUNT == 22
    assert all_ids[0].resource_id == "spaf.title_string_id"
    assert all_ids[0].start_id == 0xFAD
    cw_ids = [a.start_id for a in all_ids[1:]]
    assert cw_ids == list(range(0xFAE, 0xFC3))

    # 4) Shared state handoff (`chain_spec` & `spaf_working`)
    chain_spec = ctx.shared_state["chain_spec"]
    assert isinstance(chain_spec, TextChainSpec)
    assert chain_spec.spaf_id == 0xFAD
    assert chain_spec.cardwav_ids == range(0xFAE, 0xFC3)
    assert chain_spec.shim_va == 0x40A35000
    assert chain_spec.core_va == 0x40A32000
    assert chain_spec.arena_va == 0x40A33000
    assert chain_spec.cardwav_entry_va == 0x44F6D0F8
    assert chain_spec.fenestra_handler_va == 0x401EC618
    assert chain_spec.class_table_copy_offset == (
        real_b1_pipeline["cw_out"].metadata["card_wav_harvest"].class_table_copy_offset
    )

    working = ctx.shared_state["spaf_working"]
    assert isinstance(working, SpafWorkingState)
    assert len(working.harvest.hooks) == 1
    assert working.harvest.hooks[0].va == KEEP_HOOK_SITE
    assert len(working.dropped_hook_indices) == EXPECTED_PASSTHROUGH_COUNT == 32
    assert len(working.dropped_patch_names) == 4
    assert enumerate_spaf_id_touchpoints(working.harvest, OLD_SPAF_STRING_ID) == []

    # 5) Registry supersession graph: raw SPAF units, 32 passthrough hooks, Language35,
    #    4 carrier patches, raw Card-WAV appended regions, and raw 0x4032E130 hooks are superseded
    active_ids = {m.modification_id for m in registry.active_modifications()}
    assert "spaf.unit.core_lite" not in active_ids
    assert "spaf.unit.arena_v35" not in active_ids
    assert "integration.spaf_relocation.unit.core_lite" not in active_ids
    assert "integration.spaf_relocation.unit.arena_v35" not in active_ids
    assert "spaf.span.28.0x4327c6b8" not in active_ids
    assert "card_wav.appended.tables" not in active_ids
    assert "card_wav.appended.unit" not in active_ids
    assert "card_wav.hook.0x4032e130" not in active_ids
    for tag in CARRIER_PATCH_TAGS:
        assert f"spaf.patch.{tag}" not in active_ids
        assert registry.is_superseded(f"spaf.patch.{tag}")
    assert registry.is_superseded("spaf.span.28.0x4327c6b8")
    assert not any("passthrough" in m.tag for m in registry.active_modifications())

    # 6) Every INTEGRATION_DERIVED mod carries dynamic ModFusion revision (never "main")
    expected_rev = resolve_modfusion_revision(REPO_ROOT)
    assert expected_rev and expected_rev != "main"
    for mod in report.new_modifications:
        assert mod.source_type == ModificationSourceType.INTEGRATION_DERIVED
        assert mod.provenance.source_revision == expected_rev
        assert mod.provenance.source_revision != "main"

    # 7) Capstone verification of 32 B unstacking shim
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(chain_spec.shim, chain_spec.shim_va))
    assert [i.mnemonic for i in insns] == ["mov", "mov", "mov", "mov", "ldp", "ldp", "ldp", "b"]
    assert insns[-1].op_str == f"#{hex(chain_spec.fenestra_handler_va)}"


def test_bit_exact_parity_against_golden_baseline(real_b1_pipeline: dict[str, Any]) -> None:
    """Verify all emitted B-1 integration regions match Golden Baseline ``0xF9CAEA98`` byte-for-byte."""
    registry: UnifiedModificationRegistry = real_b1_pipeline["registry"]
    golden: bytes = real_b1_pipeline["golden_main"]
    stock: bytes = real_b1_pipeline["stock_main"]
    ctx: IntegrationContext = real_b1_pipeline["ctx"]
    active = {m.modification_id: m for m in registry.active_modifications()}

    # 1) core_lite (1,552 B @ 0x40A32000) — 100% bit-exact
    core_mod = active["integration.text_resolver_chain.unit.core_lite"]
    assert isinstance(core_mod.operation, CodeRelocation)
    assert core_mod.operation.new_base_va == 0x40A32000
    core_off = 0x40A32000 - VA_BASE
    assert core_mod.operation.code_bytes == golden[core_off : core_off + 1552]

    # 2) arena_v35 (7,600 B @ 0x40A33000) — 100% bit-exact (including mov x0, xzr at +0x424)
    arena_mod = active["integration.extbank_persistence.unit.arena_v35"]
    assert isinstance(arena_mod.operation, CodeRelocation)
    assert arena_mod.operation.new_base_va == 0x40A33000
    arena_off = 0x40A33000 - VA_BASE
    assert arena_mod.operation.code_bytes == golden[arena_off : arena_off + 7600]
    assert struct.unpack_from("<I", arena_mod.operation.code_bytes, ACQUIRE_SITE_ARENA_OFF)[0] == MOV_X0_XZR

    # 3) 32 B unstacking shim (@ 0x40A35000) — 100% bit-exact
    shim_mod = active["integration.text_resolver_chain.shim"]
    assert isinstance(shim_mod.operation, Trampoline)
    assert shim_mod.operation.allocated_va == 0x40A35000
    shim_off = 0x40A35000 - VA_BASE
    assert shim_mod.operation.code_bytes == golden[shim_off : shim_off + 32]

    # 4) 0x4032E130 head word (b 0x44F6D0F8) — 100% bit-exact
    head_mod = active["integration.text_resolver_chain.head"]
    assert isinstance(head_mod.operation, HookChain)
    assert head_mod.operation.old_instruction_hex == "3af9fa17"
    head_bytes = bytes.fromhex(head_mod.operation.new_instruction_hex)
    assert head_bytes == golden[CHAIN_VA - VA_BASE : CHAIN_VA - VA_BASE + 4]
    assert decode_branch_target(struct.unpack("<I", head_bytes)[0], CHAIN_VA) == 0x44F6D0F8

    # 5) Migrated Card-WAV appended-tables — 100% bit-exact
    tables_mod = active["integration.text_resolver_chain.card_wav.appended_tables"]
    assert isinstance(tables_mod.operation, ResourceAppend)
    t_off = tables_mod.operation.target_offset
    assert t_off is not None
    t_bytes = tables_mod.operation.data_bytes
    assert t_bytes == golden[t_off : t_off + len(t_bytes)]

    # 6) Migrated Card-WAV appended-unit — bit-exact outside downstream liveguard/cwburst/tail banner
    unit_mod = active["integration.text_resolver_chain.card_wav.appended_unit"]
    assert isinstance(unit_mod.operation, ResourceAppend)
    u_off = unit_mod.operation.target_offset
    assert u_off is not None
    u_bytes = unit_mod.operation.data_bytes
    g_unit = golden[u_off : u_off + len(u_bytes)]
    allowed_unit_diff_ranges = (
        (0x44F6C330, 0x44F6C334),  # liveguard hook (Part B-2)
        (0x44F6C3D8, 0x44F6C3DC),  # cwburst gate1 (Part B-2)
        (0x44F6C44C, 0x44F6C450),  # cwburst gate2 (Part B-2)
        (0x44F6C454, 0x44F6C458),  # cwburst slot kind const fix (Part B-2)
        (VA_BASE + len(golden) - 13, VA_BASE + len(golden)),  # native.identity tail banner
    )
    unexpected_unit_diffs = [
        hex(VA_BASE + u_off + i)
        for i in range(len(u_bytes))
        if u_bytes[i] != g_unit[i]
        and not any(lo <= VA_BASE + u_off + i < hi for lo, hi in allowed_unit_diff_ranges)
    ]
    assert unexpected_unit_diffs == []

    # 7) Migrated SPAF spans: spans 27 & 29 100% bit-exact; span 23 bit-exact outside nraw/spaf_defaults
    for span_idx, span_va in ((27, 0x43279498), (29, 0x43A99DD8)):
        sm = active[f"integration.text_resolver_chain.span.{span_idx:02d}.{span_va:#010x}"]
        assert isinstance(sm.operation, ByteWrite)
        sb = sm.operation.new_bytes
        assert sb == golden[span_va - VA_BASE : span_va - VA_BASE + len(sb)]

    af_mod = active["integration.text_resolver_chain.span.23.0x40f3911c"]
    assert isinstance(af_mod.operation, ByteWrite)
    af_bytes = af_mod.operation.new_bytes
    af_off = 0x40F3911C - VA_BASE
    g_af = golden[af_off : af_off + len(af_bytes)]
    allowed_af_diff_ranges = (
        (0x40F3D814, 0x40F3D818),  # nraw_equivalent_hook (Part B-2)
        (0x40F411E8, 0x40F411EC),  # native.spaf_defaults gate
        (0x40F413B0, 0x40F413B4),  # native.spaf_defaults menu populate
        (0x40F41468, 0x40F4146C),  # native.spaf_defaults menu toggle
    )
    unexpected_af_diffs = [
        hex(0x40F3911C + i)
        for i in range(len(af_bytes))
        if af_bytes[i] != g_af[i]
        and not any(lo <= 0x40F3911C + i < hi for lo, hi in allowed_af_diff_ranges)
    ]
    assert unexpected_af_diffs == []

    # 8) Extbank integrity check on composed working_preview (DS entries stock + arena+0x424 mov x0,xzr)
    preview = bytes(ctx.ensure_working_preview())
    working: SpafWorkingState = ctx.shared_state["spaf_working"]
    verify_extbank_integrity(preview, stock, working.harvest.units["arena"])


# ---------------------------------------------------------------------------
# 4. Unicorn ARM64 Execution Tests
# ---------------------------------------------------------------------------


def _trace_arena_entry(image: bytes, entry: int, norm, max_instr: int = 200) -> list[tuple[int, dict[int, int]]]:
    """Trace ARM64 execution in Unicorn until leaving arena window or ``max_instr`` steps."""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_write(VA_BASE, image)
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0xA1000000)
    trace: list[tuple[int, dict[int, int]]] = []

    reg_ids = [arm64_const.UC_ARM64_REG_X0 + j for j in range(29)] + [
        arm64_const.UC_ARM64_REG_X29,
        arm64_const.UC_ARM64_REG_X30,
    ]

    def hook_code(uc_, address, size, user_data):
        regs = {i: norm(uc_.reg_read(r)) for i, r in enumerate(reg_ids)}
        trace.append((norm(address), regs))
        if len(trace) >= max_instr:
            uc_.emu_stop()
        if not (0x61000000 <= norm(address) < 0x61000000 + 0x2000):
            uc_.emu_stop()

    uc.hook_add(unicorn.UC_HOOK_CODE, hook_code)
    try:
        uc.emu_start(entry, 0xFFFFFFFFFFFFFFF0, count=max_instr + 10)
    except unicorn.UcError:
        pass
    return trace


def test_unicorn_spaf_relocation_execution_equivalence(real_b1_pipeline: dict[str, Any]) -> None:
    """Unicorn ARM64: un-relocated SPAF vs relocated SPAF execute identical normalized traces."""
    stock_main: bytes = real_b1_pipeline["stock_main"]
    orig_harvest: SpafHarvestData = real_b1_pipeline["spaf_out"].metadata["spaf_harvest"]
    rel_harvest: SpafHarvestData = real_b1_pipeline["ctx"].shared_state["relocated_spaf"]

    old_img = bytearray(stock_main)
    orig_harvest.apply_to(old_img)
    new_img = bytearray(stock_main)
    rel_harvest.apply_to(new_img)

    old_core_va = orig_harvest.units["core"].va
    old_arena_va = orig_harvest.units["arena"].va
    new_core_va = rel_harvest.units["core"].va
    new_arena_va = rel_harvest.units["arena"].va

    old_core = (old_core_va, old_core_va + orig_harvest.units["core"].size)
    old_arena = (old_arena_va, old_arena_va + orig_harvest.units["arena"].size)
    new_core = (new_core_va, new_core_va + rel_harvest.units["core"].size)
    new_arena = (new_arena_va, new_arena_va + rel_harvest.units["arena"].size)
    spans = (
        (old_core, new_core, 0x60000000),
        (old_arena, new_arena, 0x61000000),
    )

    def norm(v: int) -> int:
        for old_r, new_r, canon in spans:
            if old_r[0] <= v < old_r[1]:
                return canon + (v - old_r[0])
            if new_r[0] <= v < new_r[1]:
                return canon + (v - new_r[0])
        return v

    for label, old_entry in (("S1", old_arena_va), ("S2", old_arena_va + 0x1D50)):
        new_entry = old_entry - old_arena_va + new_arena_va
        t_old = _trace_arena_entry(bytes(old_img), old_entry, norm)
        t_new = _trace_arena_entry(bytes(new_img), new_entry, norm)
        assert len(t_old) > 0, f"empty trace for {label}"
        assert t_old == t_new, f"Unicorn execution trace mismatch after relocation at {label}"


def test_unicorn_text_chain_spaf_hit_and_miss_paths(real_b1_pipeline: dict[str, Any]) -> None:
    """Unicorn ARM64: verify text chain SPAF hit (stack balanced + localized string)
    and miss path (reaches Fenestra 0x401EC618 with w0/w1/x2/x3, x19..x22, x29/x30, sp preserved)."""
    ctx: IntegrationContext = real_b1_pipeline["ctx"]
    chain_spec: TextChainSpec = ctx.shared_state["chain_spec"]
    image = bytes(ctx.ensure_working_preview())

    # ---- Path A: SPAF hit (w1 = spaf_id = 0xFAD) ----
    uc_hit = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc_hit.mem_map(0x40000000, 0x10000000)
    uc_hit.mem_map(0xA0000000, 0x2000000)
    uc_hit.mem_map(0x50000000, 0x1000)  # sentinel LR page
    uc_hit.mem_write(VA_BASE, image)

    sp_init = 0xA1000000
    lr_sentinel = 0x50000000
    saved_callee = {
        arm64_const.UC_ARM64_REG_X19: 0x1111_2222_3333_4444,
        arm64_const.UC_ARM64_REG_X20: 0x2222_3333_4444_5555,
        arm64_const.UC_ARM64_REG_X21: 0x3333_4444_5555_6666,
        arm64_const.UC_ARM64_REG_X22: 0x4444_5555_6666_7777,
        arm64_const.UC_ARM64_REG_X29: 0xA100_0F00,
    }
    uc_hit.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc_hit.reg_write(arm64_const.UC_ARM64_REG_LR, lr_sentinel)
    uc_hit.reg_write(arm64_const.UC_ARM64_REG_X0, 0)  # English language index
    uc_hit.reg_write(arm64_const.UC_ARM64_REG_X1, chain_spec.spaf_id)
    uc_hit.reg_write(arm64_const.UC_ARM64_REG_X2, 0xA0FF0000)
    uc_hit.reg_write(arm64_const.UC_ARM64_REG_X3, 0xA0FF0100)
    for reg, val in saved_callee.items():
        uc_hit.reg_write(reg, val)

    uc_hit.emu_start(CHAIN_VA, lr_sentinel, count=500)

    assert uc_hit.reg_read(arm64_const.UC_ARM64_REG_PC) == lr_sentinel
    assert uc_hit.reg_read(arm64_const.UC_ARM64_REG_SP) == sp_init
    assert uc_hit.reg_read(arm64_const.UC_ARM64_REG_X0) == 1
    for reg, val in saved_callee.items():
        assert uc_hit.reg_read(reg) == val

    out_ptr = struct.unpack("<Q", bytes(uc_hit.mem_read(0xA0FF0000, 8)))[0]
    assert 0x43279498 <= out_ptr < 0x43279498 + 5564
    raw_utf16 = bytes(uc_hit.mem_read(out_ptr, 64))
    decoded = raw_utf16.decode("utf-16le", errors="ignore")
    assert decoded.startswith("Active subject detection options")

    # ---- Path B: Miss path (w1 = 0xC00) -> card-wav -> SPAF -> unstack shim -> Fenestra 0x401EC618 ----
    uc_miss = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc_miss.mem_map(0x40000000, 0x10000000)
    uc_miss.mem_map(0xA0000000, 0x2000000)
    uc_miss.mem_map(0x50000000, 0x1000)
    uc_miss.mem_write(VA_BASE, image)

    sp_miss = 0xA1000400
    args = (0x11223344, 0x0C00, 0xA0FF0000, 0xA0FF0100)
    uc_miss.reg_write(arm64_const.UC_ARM64_REG_SP, sp_miss)
    uc_miss.reg_write(arm64_const.UC_ARM64_REG_LR, lr_sentinel)
    uc_miss.reg_write(arm64_const.UC_ARM64_REG_X0, args[0])
    uc_miss.reg_write(arm64_const.UC_ARM64_REG_X1, args[1])
    uc_miss.reg_write(arm64_const.UC_ARM64_REG_X2, args[2])
    uc_miss.reg_write(arm64_const.UC_ARM64_REG_X3, args[3])
    for reg, val in saved_callee.items():
        uc_miss.reg_write(reg, val)

    seen: dict[str, Any] = {"reached": False, "regs": {}}

    def hook_fenestra(uc_, address, size, user_data):
        if address == chain_spec.fenestra_handler_va:
            seen["reached"] = True
            seen["regs"] = {
                "sp": uc_.reg_read(arm64_const.UC_ARM64_REG_SP),
                "w0": uc_.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF,
                "w1": uc_.reg_read(arm64_const.UC_ARM64_REG_W1) & 0xFFFFFFFF,
                "x2": uc_.reg_read(arm64_const.UC_ARM64_REG_X2),
                "x3": uc_.reg_read(arm64_const.UC_ARM64_REG_X3),
                "x19": uc_.reg_read(arm64_const.UC_ARM64_REG_X19),
                "x20": uc_.reg_read(arm64_const.UC_ARM64_REG_X20),
                "x21": uc_.reg_read(arm64_const.UC_ARM64_REG_X21),
                "x22": uc_.reg_read(arm64_const.UC_ARM64_REG_X22),
                "x29": uc_.reg_read(arm64_const.UC_ARM64_REG_X29),
                "x30": uc_.reg_read(arm64_const.UC_ARM64_REG_X30),
            }
            uc_.emu_stop()

    uc_miss.hook_add(unicorn.UC_HOOK_CODE, hook_fenestra)
    uc_miss.emu_start(CHAIN_VA, lr_sentinel, count=500)

    assert seen["reached"], "miss path never reached Fenestra handler 0x401EC618"
    r = seen["regs"]
    assert r["sp"] == sp_miss
    assert (r["w0"], r["w1"], r["x2"], r["x3"]) == args
    assert r["x19"] == saved_callee[arm64_const.UC_ARM64_REG_X19]
    assert r["x20"] == saved_callee[arm64_const.UC_ARM64_REG_X20]
    assert r["x21"] == saved_callee[arm64_const.UC_ARM64_REG_X21]
    assert r["x22"] == saved_callee[arm64_const.UC_ARM64_REG_X22]
    assert r["x29"] == saved_callee[arm64_const.UC_ARM64_REG_X29]
    assert r["x30"] == lr_sentinel


# ---------------------------------------------------------------------------
# 5. Negative / Fail-Closed Tests
# ---------------------------------------------------------------------------


def test_negative_wrong_0x4032e134_stock_word_fails(real_b1_pipeline: dict[str, Any]) -> None:
    """Wrong stock word at 0x4032E134 in base_main MUST fail TextResolverChainComposer closed."""
    kb = real_b1_pipeline["kb"]
    stock_main: bytes = real_b1_pipeline["stock_main"]
    bad_base = bytearray(real_b1_pipeline["base_main"])
    off_134 = (CHAIN_VA + 4) - VA_BASE
    assert struct.unpack_from("<I", bad_base, off_134)[0] == STOCK_134_WORD
    struct.pack_into("<I", bad_base, off_134, STOCK_134_WORD + 1)

    all_specs = {s.integration_id: s for s in load_integration_specs(INTEGRATIONS_YAML)}
    policy = AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML)
    code_alloc = CodeAllocator(kb, OccupancyMap(), policy=policy)
    id_alloc = IdAllocator.from_knowledge(kb)
    registry = UnifiedModificationRegistry()

    # Run relocation first so spaf_working is populated
    reloc_engine = IntegrationEngine([all_specs["spaf_relocation"]])
    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        stock_main=stock_main,
        base_main=bytes(bad_base),
        code_allocator=code_alloc,
        id_allocator=id_alloc,
        registry=registry,
        adapter_outputs={
            "fenestra_z8": real_b1_pipeline["fen_out"],
            "spaf": real_b1_pipeline["spaf_out"],
            "card_wav": real_b1_pipeline["cw_out"],
        },
        enabled_features=frozenset(
            {
                "fenestra.pure_el1",
                "spaf.single_point_subject_detection",
                "card_wav.custom_shutter_sound",
            }
        ),
    )
    reloc_engine.run(ctx)

    composer = TextResolverChainComposer(all_specs["text_resolver_chain"])
    with pytest.raises(IntegrationError, match="0x4032e134"):
        composer.compose(ctx)


def test_negative_corrupted_passthrough_stub_and_menu_divergence_fail(
    real_b1_pipeline: dict[str, Any],
) -> None:
    """Corrupting any of the 8 passthrough stubs, menu sites, or asset ranges MUST fail closed."""
    base_main: bytes = real_b1_pipeline["base_main"]
    stock_main: bytes = real_b1_pipeline["stock_main"]
    rel_spaf: SpafHarvestData = real_b1_pipeline["ctx"].shared_state["relocated_spaf"]
    core_u = rel_spaf.units["core"]

    # Corrupt each of the 8 passthrough stub signatures in core_lite
    for rel_off in PASSTHROUGH_STUB_SIGNATURES:
        bad_core = bytearray(core_u.data)
        bad_core[rel_off] ^= 0xFF
        bad_units = dict(rel_spaf.units)
        bad_units["core"] = SpafUnitData(core_u.name, core_u.file_offset, core_u.va, bytes(bad_core))
        bad_spaf = replace(rel_spaf, units=bad_units)
        with pytest.raises(IntegrationError, match="passthrough stub"):
            derive_menu_dispositions(base_main, stock_main, bad_spaf)

    # Diverge 0x403DB694 or 0x403AF53C in base_main
    for site in (MENU_PAGE_SITE, MENU_NAV_SITE):
        bad_base = bytearray(base_main)
        bad_base[site - VA_BASE] ^= 0x01
        with pytest.raises(IntegrationError, match="diverges from stock"):
            derive_menu_dispositions(bytes(bad_base), stock_main, rel_spaf)

    # Overlap inside one of the 8 SPAF menu ASSET_RANGES
    asset_va = ASSET_RANGES[0][0]
    bad_base = bytearray(base_main)
    bad_base[asset_va - VA_BASE] ^= 0xFF
    with pytest.raises(IntegrationError, match="SPAF menu asset"):
        derive_menu_dispositions(bytes(bad_base), stock_main, rel_spaf)

    # Confirm menu site & Language35 checks succeed on clean data
    disp = derive_menu_dispositions(base_main, stock_main, rel_spaf)
    assert disp.keep_site == KEEP_HOOK_SITE
    assert disp.language35_va == LANGUAGE35_DIR_VA
    assert disp.evidence["menu_sites"]["menu_nav_len"] == STOCK_BODY_WINDOW


def test_negative_carrier_drift_and_wrong_arena_0x424_preimage_fail(
    real_b1_pipeline: dict[str, Any],
) -> None:
    """Carrier byte drift, missing carrier patch, and wrong arena+0x424 preimage MUST fail closed."""
    rel_spaf: SpafHarvestData = real_b1_pipeline["ctx"].shared_state["relocated_spaf"]

    # 1) Carrier patch byte drift
    drifted_patches = tuple(
        replace(p, new=b"\x00" * len(p.new)) if p.name == "carrier_video_storage" else p
        for p in rel_spaf.patches
    )
    with pytest.raises(IntegrationError, match="bytes drifted"):
        drop_carrier_repoints(replace(rel_spaf, patches=drifted_patches))

    # 2) Missing carrier patch
    missing_patches = tuple(p for p in rel_spaf.patches if p.name != "carrier_photo_aux")
    with pytest.raises(IntegrationError, match="carrier_photo_aux"):
        drop_carrier_repoints(replace(rel_spaf, patches=missing_patches))

    # 3) Wrong arena+0x424 preimage (nop instead of bl 0x41014524)
    arena = rel_spaf.units["arena"]
    bad_arena_bytes = bytearray(arena.data)
    struct.pack_into("<I", bad_arena_bytes, ACQUIRE_SITE_ARENA_OFF, 0xD503201F)
    bad_arena = SpafUnitData(arena.name, arena.file_offset, arena.va, bytes(bad_arena_bytes))
    bad_spaf = replace(rel_spaf, units={**rel_spaf.units, "arena": bad_arena})
    with pytest.raises(IntegrationError, match="does not bl"):
        neutralize_toggle_stub(bad_spaf)

    # 4) DS integrity rejects corrupted DS entry or un-neutralized arena+0x424
    stock = real_b1_pipeline["stock_main"]
    working: SpafWorkingState = real_b1_pipeline["ctx"].shared_state["spaf_working"]
    preview = bytearray(real_b1_pipeline["ctx"].ensure_working_preview())

    bad_ds_img = bytearray(preview)
    bad_ds_img[EXTBANK_ITEM_ENTRY_VA - VA_BASE + 8 : EXTBANK_ITEM_ENTRY_VA - VA_BASE + 16] = (
        bytes.fromhex("7006a6020a000000")
    )
    with pytest.raises(IntegrationError, match="diverges from stock"):
        verify_extbank_integrity(bytes(bad_ds_img), stock, working.harvest.units["arena"])

    bad_photo_img = bytearray(preview)
    bad_photo_img[PHOTO_ITEM_ENTRY_VA - VA_BASE + 8 : PHOTO_ITEM_ENTRY_VA - VA_BASE + 16] = (
        bytes.fromhex("6c06a6020a000000")
    )
    with pytest.raises(IntegrationError, match="diverges from stock"):
        verify_extbank_integrity(bytes(bad_photo_img), stock, working.harvest.units["arena"])

    bad_stub_img = bytearray(preview)
    struct.pack_into(
        "<I",
        bad_stub_img,
        working.harvest.units["arena"].file_offset + ACQUIRE_SITE_ARENA_OFF,
        0x94178440,
    )
    with pytest.raises(IntegrationError, match="mov x0, xzr"):
        verify_extbank_integrity(bytes(bad_stub_img), stock, working.harvest.units["arena"])
