"""Tests for Stage 7 Part A: Integration Engine, Registry, and ModFusion Native Features
(`native.spaf_defaults` and `native.identity`)."""

from __future__ import annotations

import ast
import struct
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import capstone
import pytest
import unicorn
import yaml
from unicorn import arm64_const

from features.native.identity.generator import (
    DEFAULT_VERSION,
    encode_pub_ver_words,
    encode_runtime_identity,
    encode_tail_banner,
    module_name_for_version,
    resolve_identity_bindings,
    validate_version,
)
from features.native.identity.generator import (
    generate as generate_identity,
)
from features.native.spaf_defaults.generator import (
    DEFAULT_PHOTO_MASK,
    DEFAULT_VIDEO_MASK,
    ENTRY_LEN,
    HOOK_SITES,
    INIT_MAGIC,
    LITERAL_A_VA,
    LITERAL_B_VA,
    MASK_BASE_VA,
    PHOTO_BITS_VA,
    POLICY_SLOT,
    SHIM_LEN,
    VIDEO_BITS_COUNT,
    VIDEO_BITS_VA,
    _b_cond,
    _cbnz_w,
    _movk_w,
    build_spaf_defaults_spec,
)
from features.native.spaf_defaults.generator import (
    generate as generate_spaf_defaults,
)
from framework.conflict.resolver import ConflictPolicyStore
from framework.core.artifacts import (
    Address,
    AddressSpace,
    EvidenceStatus,
    FirmwareArtifact,
    ModificationSourceType,
)
from framework.core.context import BuildConfig, BuildContext, OutputConfig
from framework.engine.linker import decode_arm64_branch_target
from framework.integration import (
    INTEGRATIONS_SCHEMA,
    IntegrationContext,
    IntegrationEngine,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    load_integration_specs,
    resolve_modfusion_revision,
)
from framework.knowledge import (
    KnowledgeBase,
    ProfileRegistry,
    SemanticSymbol,
    SymbolAddress,
    SymbolKind,
)
from framework.modification.manifest import FeatureManifest
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    ByteWrite,
    CodeInjection,
    FirmwareIdentityModification,
    Hook,
    InstructionPatch,
)
from framework.modification.registry import UnifiedModificationRegistry
from framework.planner.build_plan import GlobalPlanner
from framework.resources import (
    AllocationPolicy,
    CodeAllocator,
    IdAllocator,
    OccupancyMap,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"
INTEGRATIONS_YAML = REPO_ROOT / "integration" / "registry" / "integrations.yaml"
RESOURCE_POLICY_YAML = REPO_ROOT / "policies" / "resource-allocation.yaml"

VA_BASE = 0x40160000

# Synthetic SPAF post-placement image fixtures (matching SPAF v36-lite span[23] & span[27])
_AF_GATE_BASE_LOAD_VA = 0x40F411E4
_AF_GATE_BASE_LOAD_WORD = 0x5800012E  # ldr x14, #0x40f41208
_AF_GATE_TAIL_WORDS = (
    0xB94005C9,  # 0x40F411E8: ldr w9, [x14, #4]
    0xB94009CC,  # 0x40F411EC: ldr w12, [x14, #8]
    0x7100031F,  # 0x40F411F0: cmp w24, #0
    0x1A8C0129,  # 0x40F411F4: csel w9, w9, w12, eq
    0x6A09011F,  # 0x40F411F8: tst w8, w9
    0x1A9F114B,  # 0x40F411FC: csel w11, w10, wzr, ne
)
_MENU_POP_BASE_LOAD_VA = 0x40F413AC
_MENU_POP_BASE_LOAD_WORD = 0x58000A69  # ldr x9, #0x40f414f8
_MENU_POP_ORIG_WORD = 0x7106AD1F  # 0x40F413B0: cmp w8, #0x1ab

_MENU_TOG_BASE_LOAD_VA = 0x40F41464
_MENU_TOG_BASE_LOAD_WORD = 0x580004B5  # ldr x21, #0x40f414f8
_MENU_TOG_ORIG_WORD = 0x7106AD1F  # 0x40F41468: cmp w8, #0x1ab

_PHOTO_BITS = (0x1, 0x2, 0x4, 0x8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x400)
_VIDEO_BITS = (0x1, 0x10, 0x20, 0x40, 0x80, 0x200, 0x400)

_SYNTH_LEN = (VIDEO_BITS_VA - VA_BASE) + VIDEO_BITS_COUNT * 4 + 0x100


def _load_kb(profile_id: str = "nikon-z8-c3.11-fenestra-r32") -> KnowledgeBase:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    return KnowledgeBase.load_for_profile(reg.get(profile_id))


def _make_context(
    profile_id: str = "nikon-z8-c3.11-fenestra-r32",
    *,
    base_image: bytes | None = None,
    stock_image: bytes | None = None,
    feature_options: dict[str, dict[str, Any]] | None = None,
    options: dict[str, Any] | None = None,
    firmware_version: str = DEFAULT_VERSION,
) -> BuildContext:
    kb = _load_kb(profile_id)
    art = FirmwareArtifact(
        artifact_id="artifact:planned-test",
        filename="planned.bin",
        sha256="",
        size=0,
        container_format="planned",
        profile_id=profile_id,
    )
    cfg = BuildConfig(
        firmware_input=REPO_ROOT / "planned.bin",
        profile=profile_id,
        feature_options=dict(feature_options or {}),
        output=OutputConfig(firmware_version=firmware_version),
        repo_root=REPO_ROOT,
    )
    return BuildContext(
        firmware=art,
        profile=kb.profile,
        config=cfg,
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=base_image,
        stock_image=stock_image,
        options=dict(options or {}),
    )


def _make_synthetic_spaf_images() -> tuple[bytearray, bytearray, bytearray]:
    """Build minimal (stock, base, post_spaf_preview) images containing SPAF preimage anchors."""
    stock = bytearray(_SYNTH_LEN)
    base = bytearray(_SYNTH_LEN)
    preview = bytearray(_SYNTH_LEN)

    struct.pack_into("<I", preview, _AF_GATE_BASE_LOAD_VA - VA_BASE, _AF_GATE_BASE_LOAD_WORD)
    for i, w in enumerate(_AF_GATE_TAIL_WORDS):
        struct.pack_into("<I", preview, 0x40F411E8 - VA_BASE + i * 4, w)
    struct.pack_into("<Q", preview, LITERAL_A_VA - VA_BASE, MASK_BASE_VA)

    struct.pack_into("<I", preview, _MENU_POP_BASE_LOAD_VA - VA_BASE, _MENU_POP_BASE_LOAD_WORD)
    struct.pack_into("<I", preview, 0x40F413B0 - VA_BASE, _MENU_POP_ORIG_WORD)

    struct.pack_into("<I", preview, _MENU_TOG_BASE_LOAD_VA - VA_BASE, _MENU_TOG_BASE_LOAD_WORD)
    struct.pack_into("<I", preview, 0x40F41468 - VA_BASE, _MENU_TOG_ORIG_WORD)
    struct.pack_into("<Q", preview, LITERAL_B_VA - VA_BASE, MASK_BASE_VA)

    for i, bit in enumerate(_PHOTO_BITS):
        struct.pack_into("<I", preview, PHOTO_BITS_VA - VA_BASE + i * 4, bit)
    for i, bit in enumerate(_VIDEO_BITS):
        struct.pack_into("<I", preview, VIDEO_BITS_VA - VA_BASE + i * 4, bit)

    return stock, base, preview


def _allocator_at_golden_slot(kb: KnowledgeBase) -> CodeAllocator:
    """Allocate the 5 policy slots preceding `native.spaf_defaults` so CodeAllocator
    dynamically yields 0x40A38000 for `native.spaf_defaults` via policies/resource-allocation.yaml."""
    policy = AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML)
    alloc = CodeAllocator(kb, OccupancyMap(), policy=policy)
    preceding = (
        ("spaf.core", 1552),
        ("spaf.arena", 7600),
        ("integration.text_chain", 32),
        ("integration.nraw", 40),
        ("integration.liveguard", 36),
    )
    for rid, size in preceding:
        alloc.allocate(
            resource_id=rid,
            owner_feature=f"test.{rid}",
            modification_id=f"mod:{rid}",
            size=size,
        )
    return alloc


def _apply_spaf_defaults_mods(
    image: bytearray,
    mods: list[Modification],
    kb: KnowledgeBase,
) -> tuple[int, bytes, dict[int, int]]:
    """Apply generated CodeInjection + 3 InstructionPatch mods with strict preimage checks."""
    shim_va: int | None = None
    shim_bytes = b""
    hooks_by_va: dict[int, int] = {}

    for mod in mods:
        assert mod.executable is True
        op = mod.operation
        if isinstance(op, CodeInjection):
            assert op.preferred_va is not None
            shim_va = op.preferred_va
            shim_bytes = op.code_bytes
            off = kb.profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, shim_va))
            assert not any(image[off : off + len(shim_bytes)]), "shim slot must be zero"
            image[off : off + len(shim_bytes)] = shim_bytes
        elif isinstance(op, InstructionPatch):
            assert mod.target.symbol_id is not None
            sa = kb.symbols.get(mod.target.symbol_id).require_verified_address(
                kb.profile.profile_id
            )
            hook_va = kb.profile.to_main_va(sa.address)
            off = kb.profile.to_file_offset(sa.address)
            assert bytes(image[off : off + 4]) == op.old_bytes, (
                f"hook preimage mismatch at {hook_va:#x}"
            )
            image[off : off + 4] = op.new_bytes
            hooks_by_va[hook_va] = struct.unpack("<I", op.new_bytes)[0]
        else:
            pytest.fail(f"unexpected operation kind: {op.kind}")

    assert shim_va is not None
    return shim_va, shim_bytes, hooks_by_va


# ---------------------------------------------------------------------------
# 1. Architectural Guardrails (AST zero-z8aio imports & zero hardcoded values)
# ---------------------------------------------------------------------------


def test_zero_z8aio_imports_and_architectural_purity() -> None:
    """Assert ZERO imports from `z8aio` across framework/integration/, integration/, features/native/."""
    roots = (
        REPO_ROOT / "framework" / "integration",
        REPO_ROOT / "integration",
        REPO_ROOT / "features" / "native",
    )
    py_files = sorted(p for root in roots for p in root.rglob("*.py"))
    assert len(py_files) >= 8

    for py_path in py_files:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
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

    # Zero hardcoded Z8 offsets in features/native/identity/generator.py
    id_src = (REPO_ROOT / "features" / "native" / "identity" / "generator.py").read_text(
        encoding="utf-8"
    )
    for forbidden in ("0xEB29FC", "0x14EAA90", "0x4E04954", "0xEB29D0", "0x9E060", "0x40160000"):
        assert forbidden.lower() not in id_src.lower(), (
            f"hardcoded Z8 offset {forbidden} found in features/native/identity/generator.py"
        )

    # Zero hardcoded 0x40A38000 fallback bypassing CodeAllocator in spaf_defaults/generator.py
    spaf_src = (REPO_ROOT / "features" / "native" / "spaf_defaults" / "generator.py").read_text(
        encoding="utf-8"
    )
    assert "0x40a38000" not in spaf_src.lower()

    # Zero hardcoded composer names in framework/integration/engine.py
    eng_src = (REPO_ROOT / "framework" / "integration" / "engine.py").read_text(encoding="utf-8")
    for composer_name in (
        "spaf_relocation",
        "spaf_menu_filter",
        "extbank_persistence",
        "text_resolver_chain",
        "nraw_equivalent_hook",
        "liveguard",
        "cwburst",
    ):
        assert composer_name not in eng_src, (
            f"hardcoded composer name {composer_name!r} found in framework/integration/engine.py"
        )

    # Dynamic revision helper never returns hardcoded "main"
    rev = resolve_modfusion_revision(REPO_ROOT)
    assert rev and rev != "main"


# ---------------------------------------------------------------------------
# 2. Integration Registry & IntegrationEngine Tests
# ---------------------------------------------------------------------------


def test_integration_registry_loads_all_seven_specs_in_dependency_order() -> None:
    specs = load_integration_specs(INTEGRATIONS_YAML)
    assert len(specs) == 7

    ids = [s.integration_id for s in specs]
    expected_ids = {
        "spaf_relocation",
        "spaf_menu_filter",
        "extbank_persistence",
        "text_resolver_chain",
        "nraw_equivalent_hook",
        "liveguard",
        "cwburst",
    }
    assert set(ids) == expected_ids

    # Topological order: spaf_relocation MUST precede every integration depending on it
    reloc_idx = ids.index("spaf_relocation")
    for dep_id in ("spaf_menu_filter", "extbank_persistence", "text_resolver_chain"):
        assert reloc_idx < ids.index(dep_id)

    # Verify every Master Prompt §3.12 & §5.3 field is populated
    raw = yaml.safe_load(INTEGRATIONS_YAML.read_text(encoding="utf-8"))
    assert raw["schema"] == INTEGRATIONS_SCHEMA
    for spec in specs:
        assert spec.problem_solved
        assert spec.involved_upstreams
        assert spec.required_capabilities
        assert spec.strategy
        assert isinstance(spec.replaces_upstream_mods, bool)
        assert isinstance(spec.alters_upstream_behavior, bool)
        assert spec.behavior_change_notes
        assert spec.validation_requirements
        assert spec.mandatory_when_features
        assert spec.composer_module.startswith("integration.composers.")
        d = spec.to_dict()
        assert d["integration_id"] == spec.integration_id


def test_integration_engine_enforces_mandatory_extbank_persistence_and_runs_12_steps() -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    engine = IntegrationEngine.from_yaml(INTEGRATIONS_YAML)

    # Mandatory enforcement: disabling extbank_persistence when SPAF is enabled MUST raise IntegrationError
    with pytest.raises(IntegrationError, match="mandatory integration 'extbank_persistence'"):
        engine.validate_mandatory(
            enabled_features=("spaf.single_point_subject_detection",),
            disabled_integrations=("extbank_persistence",),
        )

    # Also rejected via integration_mode='disabled' and integration_mode='explicit' omitting it
    with pytest.raises(IntegrationError, match="mandatory integration 'extbank_persistence'"):
        engine.run(
            IntegrationContext(
                repo_root=REPO_ROOT,
                profile=kb.profile,
                knowledge=kb,
                enabled_features=frozenset({"spaf.single_point_subject_detection"}),
                integration_mode="disabled",
            )
        )
    with pytest.raises(IntegrationError, match="mandatory integration 'extbank_persistence'"):
        engine.run(
            IntegrationContext(
                repo_root=REPO_ROOT,
                profile=kb.profile,
                knowledge=kb,
                enabled_features=frozenset({"spaf.single_point_subject_detection"}),
                integration_mode="explicit",
                enabled_integrations=frozenset(),
            )
        )

    # End-to-end 12-step run with injected mock composers exercising allocators, supersedes & provenance
    exec_trace: list[str] = []

    @dataclass
    class _StubRelocComposer:
        spec: IntegrationSpec

        def is_applicable(self, ctx: IntegrationContext) -> bool:
            return "spaf.single_point_subject_detection" in ctx.enabled_features

        def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
            exec_trace.append(self.spec.integration_id)
            assert ctx.code_allocator is not None
            alloc = ctx.code_allocator.allocate(
                resource_id="spaf.core",
                owner_feature="integration.spaf_relocation",
                modification_id="integration.spaf_relocation.core",
                size=64,
            )
            assert alloc.va is not None
            mod = Modification(
                modification_id="integration.spaf_relocation.core",
                feature_id="integration.spaf_relocation",
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                supersedes=("spaf.orig.core",),
                target=TargetSpec.from_main_va(alloc.va, 64),
                operation=CodeInjection(
                    resource_id="spaf.core",
                    code_hex="1f2003d5" * 16,
                    alignment=0x1000,
                    preferred_va=alloc.va,
                ),
                provenance=Provenance(
                    source_project="z8-modfusion",
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    source_revision="auto",
                ),
            )
            return IntegrationOutcome(
                integration_id=self.spec.integration_id,
                modifications=(mod,),
                superseded_mod_ids=("spaf.orig.core",),
                allocations=(alloc,),
                notes=(f"relocated spaf.core to {alloc.va:#x}",),
            )

    @dataclass
    class _StubExtbankComposer:
        spec: IntegrationSpec

        def is_applicable(self, ctx: IntegrationContext) -> bool:
            return "spaf.single_point_subject_detection" in ctx.enabled_features

        def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
            exec_trace.append(self.spec.integration_id)
            assert ctx.id_allocator is not None
            id_alloc = ctx.id_allocator.allocate_slot_id(
                "integration.extbank_persistence",
                "integration.extbank_persistence.arena_nop",
                slot=75,
                resource_id="test.slot_id",
            )
            mod = Modification(
                modification_id="integration.extbank_persistence.arena_nop",
                feature_id="integration.extbank_persistence",
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                supersedes=("spaf.orig.carrier_0",),
                target=TargetSpec.from_main_va(0x40A33424, 4),
                operation=InstructionPatch(
                    old_hex="00000094",
                    new_hex="e0031faa",
                    old_asm="bl #0x41014524",
                    new_asm="mov x0, xzr",
                ),
                provenance=Provenance(
                    source_project="z8-modfusion",
                    source_type=ModificationSourceType.INTEGRATION_DERIVED,
                    source_revision=None,
                ),
            )
            return IntegrationOutcome(
                integration_id=self.spec.integration_id,
                modifications=(mod,),
                superseded_mod_ids=("spaf.orig.carrier_0",),
                id_allocations=(id_alloc,),
                notes=("neutralized arena+0x424 acquire",),
            )

    subset_specs = [
        engine.get_spec("spaf_relocation"),
        engine.get_spec("extbank_persistence"),
    ]
    sub_engine = IntegrationEngine(
        subset_specs,
        composers={
            "spaf_relocation": _StubRelocComposer(subset_specs[0]),
            "extbank_persistence": _StubExtbankComposer(subset_specs[1]),
        },
    )

    orig_core = Modification(
        modification_id="spaf.orig.core",
        feature_id="spaf.single_point_subject_detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        target=TargetSpec.from_main_va(0x401A0000, 64),
        operation=ByteWrite(old_hex="00" * 64, new_hex="11" * 64),
    )
    orig_carrier = Modification(
        modification_id="spaf.orig.carrier_0",
        feature_id="spaf.single_point_subject_detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        target=TargetSpec.from_main_va(0x4400B838, 4),
        operation=ByteWrite(old_hex="00000000", new_hex="11223344"),
    )

    policy = AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML)
    code_alloc = CodeAllocator(kb, OccupancyMap(), policy=policy)
    id_alloc = IdAllocator.from_knowledge(kb)
    registry = UnifiedModificationRegistry()

    ctx = IntegrationContext(
        repo_root=REPO_ROOT,
        profile=kb.profile,
        knowledge=kb,
        code_allocator=code_alloc,
        id_allocator=id_alloc,
        registry=registry,
        enabled_features=frozenset({"fenestra.pure_el1", "spaf.single_point_subject_detection"}),
    )
    report = sub_engine.run(ctx, upstream_modifications=(orig_core, orig_carrier))

    # Dependency order strictly respected
    assert exec_trace == ["spaf_relocation", "extbank_persistence"]
    assert report.applied_integrations == ("spaf_relocation", "extbank_persistence")
    assert report.superseded_mod_ids == ("spaf.orig.carrier_0", "spaf.orig.core")
    assert len(report.new_modifications) == 2
    assert len(report.allocations) == 1
    assert report.allocations[0].va == 0x40A32000
    assert len(report.id_allocations) == 1

    # Superseded upstream mods removed from active set; dynamic revision stamped
    active_ids = {m.modification_id for m in registry.active_modifications()}
    assert "spaf.orig.core" not in active_ids
    assert "spaf.orig.carrier_0" not in active_ids
    assert "integration.spaf_relocation.core" in active_ids
    assert "integration.extbank_persistence.arena_nop" in active_ids
    expected_rev = resolve_modfusion_revision(REPO_ROOT)
    for m in report.new_modifications:
        assert m.source_type == ModificationSourceType.INTEGRATION_DERIVED
        assert m.provenance.source_revision == expected_rev
        assert m.provenance.source_revision != "main"

    # All 12 pipeline steps audited and serializable
    assert len(report.audit_metadata["pipeline_steps"]) == 12
    rep_dict = report.to_dict()
    assert rep_dict["schema"] == "modfusion-integration-report/v1"
    assert rep_dict["applied_integrations"] == ["spaf_relocation", "extbank_persistence"]


def test_integration_engine_rejects_bad_source_type_hardcoded_main_and_cycles() -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")
    spec = load_integration_specs(INTEGRATIONS_YAML)[0]

    # Rejects cyclic dependencies in specs
    cyc_a = replace(spec, integration_id="cyc_a", depends_on_integrations=("cyc_b",))
    cyc_b = replace(spec, integration_id="cyc_b", depends_on_integrations=("cyc_a",))
    with pytest.raises(IntegrationError, match="cyclic"):
        IntegrationEngine([cyc_a, cyc_b])

    # Rejects composer emitting non-INTEGRATION_DERIVED modification or hardcoded revision='main'
    @dataclass
    class _BadComposer:
        spec: IntegrationSpec
        stype: ModificationSourceType
        rev: str

        def is_applicable(self, ctx: IntegrationContext) -> bool:
            return True

        def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
            return IntegrationOutcome(
                integration_id=self.spec.integration_id,
                modifications=(
                    Modification(
                        modification_id="bad.mod",
                        feature_id="integration.bad",
                        source_type=self.stype,
                        target=TargetSpec.from_main_va(0x40A32000, 4),
                        operation=ByteWrite("00000000", "11111111"),
                        provenance=Provenance(
                            source_project="z8-modfusion",
                            source_type=self.stype,
                            source_revision=self.rev,
                        ),
                    ),
                ),
            )

    for bad_stype, bad_rev, match in (
        (ModificationSourceType.MODFUSION_NATIVE, "auto", "INTEGRATION_DERIVED"),
        (ModificationSourceType.INTEGRATION_DERIVED, "main", "source_revision='main'"),
    ):
        eng = IntegrationEngine(
            [spec],
            composers={spec.integration_id: _BadComposer(spec, bad_stype, bad_rev)},
        )
        with pytest.raises(IntegrationError, match=match):
            eng.run(
                IntegrationContext(
                    repo_root=REPO_ROOT,
                    profile=kb.profile,
                    knowledge=kb,
                    enabled_features=frozenset(spec.mandatory_when_features),
                )
            )


# ---------------------------------------------------------------------------
# 3. Native Feature: `native.spaf_defaults`
# ---------------------------------------------------------------------------


def test_spaf_defaults_manifest_and_dynamic_0x40a38000_allocation_and_disassembly() -> None:
    yaml_path = REPO_ROOT / "features" / "native" / "spaf_defaults" / "feature.yaml"
    manifest = FeatureManifest.from_yaml_file(yaml_path)
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))

    assert manifest.feature_id == "native.spaf_defaults"
    assert raw["source_type"] == "MODFUSION_NATIVE"
    assert raw["source"]["revision"] != "main"
    assert "spaf.single_point_subject_detection" in manifest.dependencies.requires
    assert "boot-copy-extended-40c00000" in manifest.capabilities_required
    assert raw["resource_request"] == {
        "size": 192,
        "alignment": 0x1000,
        "policy_slot": "native.spaf_defaults",
    }

    stock, base, preview = _make_synthetic_spaf_images()
    ctx = _make_context(stock_image=bytes(stock), base_image=bytes(base))
    allocator = _allocator_at_golden_slot(ctx.knowledge)

    mods = generate_spaf_defaults(
        ctx,
        preview_image=bytes(preview),
        code_allocator=allocator,
        spaf_af_span_mod_id="spaf.span.23",
    )
    assert len(mods) == 4
    expected_rev = resolve_modfusion_revision(REPO_ROOT)

    for m in mods:
        assert m.feature_id == "native.spaf_defaults"
        assert m.source_type == ModificationSourceType.MODFUSION_NATIVE
        assert m.executable is True
        assert m.provenance.source_revision == expected_rev
        assert m.provenance.source_revision != "main"
        assert "spaf.span.23" in m.dependencies

    # CodeAllocator dynamically allocated 0x40A38000 (not hardcoded fallback!)
    alloc = allocator.occupancy.get(POLICY_SLOT)
    assert alloc.va == 0x40A38000
    assert alloc.size == SHIM_LEN == 192

    shim_va, shim_bytes, hooks_by_va = _apply_spaf_defaults_mods(preview, mods, ctx.knowledge)
    assert shim_va == 0x40A38000
    assert len(shim_bytes) == 192
    assert len(hooks_by_va) == 3

    # Verify all 3 hooks encode unconditional `b` -> allocated entry_va
    for idx, site in enumerate(HOOK_SITES):
        word = hooks_by_va[site.hook_va]
        assert (word >> 26) == 0x05
        assert decode_arm64_branch_target(word, site.hook_va) == shim_va + idx * ENTRY_LEN

    # Capstone disassembly of all 3x64 B entries
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    expected_replays = [
        ("ldr", "w9, [x14, #4]", 0x40F411EC),
        ("cmp", "w8, #0x1ab", 0x40F413B4),
        ("cmp", "w8, #0x1ab", 0x40F4146C),
    ]
    for idx, (rep_mn, rep_ops, ret_va) in enumerate(expected_replays):
        entry_va = shim_va + idx * ENTRY_LEN
        chunk = shim_bytes[idx * ENTRY_LEN : (idx + 1) * ENTRY_LEN]
        insns = list(md.disasm(chunk, entry_va))
        assert len(insns) == 16, f"entry {idx} decoded {len(insns)} insns"
        assert [ins.mnemonic for ins in insns] == [
            "ldar",
            "mov",
            "movk",
            "cmp",
            "b.eq",
            "ldr",
            "ldr",
            "orr",
            "cbnz",
            "mov",
            "str",
            "mov",
            "str",
            "stlr",
            rep_mn,
            "b",
        ]
        assert f"#{hex(INIT_MAGIC & 0xFFFF)}" in insns[1].op_str
        assert f"#{hex((INIT_MAGIC >> 16) & 0xFFFF)}" in insns[2].op_str
        assert f"#{hex(DEFAULT_PHOTO_MASK)}" in insns[9].op_str
        assert f"#{hex(DEFAULT_VIDEO_MASK)}" in insns[11].op_str
        assert insns[14].op_str == rep_ops
        tail_word = struct.unpack_from("<I", chunk, 15 * 4)[0]
        assert decode_arm64_branch_target(tail_word, entry_va + 15 * 4) == ret_va

    # Zero RAM literal leakage inside trampoline code
    assert struct.pack("<I", MASK_BASE_VA & 0xFFFFFFFF) not in shim_bytes
    assert struct.pack("<Q", MASK_BASE_VA) not in shim_bytes


def _run_unicorn_entry(
    image: bytes,
    shim_va: int,
    entry_index: int,
    initial_words: tuple[int, int, int],
    *,
    af_mode_bit: int = 0x1,
    is_video: int = 0,
    w10_type: int = 7,
    page_id: int = 0x1AB,
) -> dict[str, Any]:
    """Execute one hooked spaf_defaults entry under Unicorn ARM64 and check register preservation."""
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    shim_page = shim_va & ~0xFFF
    uc.mem_map(shim_page, 0x2000)
    uc.mem_map(0x40F41000, 0x2000)
    uc.mem_map(0x0A03D49000, 0x2000)
    uc.mem_map(0x0A04000000, 0x2000)

    uc.mem_write(shim_page, bytes(image[shim_page - VA_BASE : shim_page - VA_BASE + 0x1000]))
    uc.mem_write(0x40F41000, bytes(image[0x40F41000 - VA_BASE : 0x40F41000 - VA_BASE + 0x1000]))
    uc.mem_write(MASK_BASE_VA, struct.pack("<3I", *initial_words))

    sentinel_sp = 0x0A04001000
    sentinel_lr = 0x40F41FFC
    base_regs: dict[int, int] = {
        arm64_const.UC_ARM64_REG_SP: sentinel_sp,
        arm64_const.UC_ARM64_REG_X30: sentinel_lr,
        arm64_const.UC_ARM64_REG_X0: 0x11110000,
        arm64_const.UC_ARM64_REG_X1: 0x11110001,
        arm64_const.UC_ARM64_REG_X2: 0x11110002,
        arm64_const.UC_ARM64_REG_X3: 0x11110003,
        arm64_const.UC_ARM64_REG_X13: 0x11110013,
        arm64_const.UC_ARM64_REG_X15: 0x11110015,
        arm64_const.UC_ARM64_REG_X19: 0x11110019,
        arm64_const.UC_ARM64_REG_X20: 0x11110020,
        arm64_const.UC_ARM64_REG_X22: 0x11110022,
        arm64_const.UC_ARM64_REG_X23: 0x11110023,
        arm64_const.UC_ARM64_REG_X24: is_video,
        arm64_const.UC_ARM64_REG_X25: 0x11110025,
        arm64_const.UC_ARM64_REG_X26: 0x11110026,
        arm64_const.UC_ARM64_REG_X29: 0x11110029,
    }

    if entry_index == 0:
        start_va, stop_va = 0x40F411E8, 0x40F41200
        base_regs[arm64_const.UC_ARM64_REG_X8] = af_mode_bit
        base_regs[arm64_const.UC_ARM64_REG_X10] = w10_type
        base_regs[arm64_const.UC_ARM64_REG_X14] = MASK_BASE_VA
        base_regs[arm64_const.UC_ARM64_REG_X21] = 0x11110021
        preserved = [
            arm64_const.UC_ARM64_REG_SP,
            arm64_const.UC_ARM64_REG_X30,
            arm64_const.UC_ARM64_REG_X0,
            arm64_const.UC_ARM64_REG_X1,
            arm64_const.UC_ARM64_REG_X2,
            arm64_const.UC_ARM64_REG_X3,
            arm64_const.UC_ARM64_REG_X8,
            arm64_const.UC_ARM64_REG_X10,
            arm64_const.UC_ARM64_REG_X13,
            arm64_const.UC_ARM64_REG_X14,
            arm64_const.UC_ARM64_REG_X15,
            arm64_const.UC_ARM64_REG_X19,
            arm64_const.UC_ARM64_REG_X20,
            arm64_const.UC_ARM64_REG_X21,
            arm64_const.UC_ARM64_REG_X24,
            arm64_const.UC_ARM64_REG_X29,
        ]
    elif entry_index == 1:
        start_va, stop_va = 0x40F413B0, 0x40F413B4
        base_regs[arm64_const.UC_ARM64_REG_X8] = page_id
        base_regs[arm64_const.UC_ARM64_REG_X9] = MASK_BASE_VA
        base_regs[arm64_const.UC_ARM64_REG_X21] = 0x11110021
        preserved = [
            arm64_const.UC_ARM64_REG_SP,
            arm64_const.UC_ARM64_REG_X30,
            arm64_const.UC_ARM64_REG_X0,
            arm64_const.UC_ARM64_REG_X8,
            arm64_const.UC_ARM64_REG_X9,
            arm64_const.UC_ARM64_REG_X13,
            arm64_const.UC_ARM64_REG_X15,
            arm64_const.UC_ARM64_REG_X19,
            arm64_const.UC_ARM64_REG_X20,
            arm64_const.UC_ARM64_REG_X21,
            arm64_const.UC_ARM64_REG_X22,
            arm64_const.UC_ARM64_REG_X23,
            arm64_const.UC_ARM64_REG_X29,
        ]
    else:
        start_va, stop_va = 0x40F41468, 0x40F4146C
        base_regs[arm64_const.UC_ARM64_REG_X8] = page_id
        base_regs[arm64_const.UC_ARM64_REG_X21] = MASK_BASE_VA
        preserved = [
            arm64_const.UC_ARM64_REG_SP,
            arm64_const.UC_ARM64_REG_X30,
            arm64_const.UC_ARM64_REG_X0,
            arm64_const.UC_ARM64_REG_X8,
            arm64_const.UC_ARM64_REG_X13,
            arm64_const.UC_ARM64_REG_X15,
            arm64_const.UC_ARM64_REG_X19,
            arm64_const.UC_ARM64_REG_X20,
            arm64_const.UC_ARM64_REG_X21,
            arm64_const.UC_ARM64_REG_X22,
            arm64_const.UC_ARM64_REG_X23,
            arm64_const.UC_ARM64_REG_X29,
        ]

    for reg, val in base_regs.items():
        uc.reg_write(reg, val)

    uc.emu_start(start_va, stop_va, count=64)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == stop_va

    for reg in preserved:
        assert uc.reg_read(reg) == base_regs[reg], (
            f"entry {entry_index} clobbered reg {reg}: got {uc.reg_read(reg):#x}, "
            f"expected {base_regs[reg]:#x}"
        )

    words = struct.unpack("<3I", uc.mem_read(MASK_BASE_VA, 12))
    nzcv = uc.reg_read(arm64_const.UC_ARM64_REG_NZCV)
    w11 = uc.reg_read(arm64_const.UC_ARM64_REG_W11) & 0xFFFFFFFF
    return {"words": words, "z_flag": (nzcv >> 30) & 1, "w11": w11}


def test_spaf_defaults_unicorn_all_six_scenarios_and_dynamic_relocation() -> None:
    """Unicorn ARM64 6-scenario verification across all 3 hook entry points + dynamic VA test."""
    # (A) Full 6 scenarios at golden CodeAllocator VA 0x40A38000
    stock, base, preview = _make_synthetic_spaf_images()
    ctx = _make_context(stock_image=bytes(stock), base_image=bytes(base))
    allocator = _allocator_at_golden_slot(ctx.knowledge)
    mods = generate_spaf_defaults(ctx, preview_image=bytes(preview), code_allocator=allocator)
    shim_va, _shim_bytes, _hooks = _apply_spaf_defaults_mods(preview, mods, ctx.knowledge)
    assert shim_va == 0x40A38000
    img_bytes = bytes(preview)

    for entry_idx in (0, 1, 2):
        # 1) Fresh all-zero -> writes (ZAF2, 0x5FF, 0x6F1)
        r = _run_unicorn_entry(
            img_bytes, shim_va, entry_idx, (0, 0, 0), af_mode_bit=0x1, is_video=0, w10_type=7, page_id=0x1AB
        )
        assert r["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
        if entry_idx == 0:
            assert r["w11"] == 7
        else:
            assert r["z_flag"] == 1

        # 2) Hot path (ZAF2 already set) -> preserves masks verbatim
        r = _run_unicorn_entry(
            img_bytes, shim_va, entry_idx, (INIT_MAGIC, 0x123, 0x456), af_mode_bit=0x1, is_video=0, w10_type=5, page_id=0x1B1
        )
        assert r["words"] == (INIT_MAGIC, 0x123, 0x456)
        if entry_idx == 0:
            assert r["w11"] == 5
        else:
            assert r["z_flag"] == 0

        # 3a) Pre-existing photo-only mask -> preserves photo mask, video stays 0, writes ZAF2
        r = _run_unicorn_entry(
            img_bytes, shim_va, entry_idx, (0, 0x5F1, 0), af_mode_bit=0x1, is_video=1, w10_type=7
        )
        assert r["words"] == (INIT_MAGIC, 0x5F1, 0)
        if entry_idx == 0:
            assert r["w11"] == 0

        # 3b) Pre-existing video-only mask -> preserves video mask, photo stays 0, writes ZAF2
        r = _run_unicorn_entry(
            img_bytes, shim_va, entry_idx, (0, 0, 0x6F0), af_mode_bit=0x10, is_video=1, w10_type=7
        )
        assert r["words"] == (INIT_MAGIC, 0, 0x6F0)
        if entry_idx == 0:
            assert r["w11"] == 7

        # 4) User-cleared all-zero masks with ZAF2 -> stays (ZAF2, 0, 0), never re-enabled
        r = _run_unicorn_entry(
            img_bytes, shim_va, entry_idx, (INIT_MAGIC, 0, 0), af_mode_bit=0x1, is_video=0, w10_type=7
        )
        assert r["words"] == (INIT_MAGIC, 0, 0)
        if entry_idx == 0:
            assert r["w11"] == 0

        # 5) Factory reset (cleared to 0) -> re-initializes (ZAF2, 0x5FF, 0x6F1) in video mode too
        r = _run_unicorn_entry(
            img_bytes, shim_va, entry_idx, (0, 0, 0), af_mode_bit=0x200, is_video=1, w10_type=3
        )
        assert r["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
        if entry_idx == 0:
            assert r["w11"] == 3

    # 6) Unsupported AF mode bit (w8 == 0, e.g. pinpoint AF) -> initializes masks, w11 == 0
    r = _run_unicorn_entry(img_bytes, shim_va, 0, (0, 0, 0), af_mode_bit=0, is_video=0, w10_type=7)
    assert r["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert r["w11"] == 0

    # (B) Prove dynamic CodeAllocator placement works identically at a non-0x40A38000 VA (0x40A32000)
    stock2, base2, preview2 = _make_synthetic_spaf_images()
    ctx2 = _make_context(stock_image=bytes(stock2), base_image=bytes(base2))
    fresh_alloc = CodeAllocator(
        ctx2.knowledge,
        OccupancyMap(),
        policy=AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML),
    )
    mods2 = generate_spaf_defaults(ctx2, preview_image=bytes(preview2), code_allocator=fresh_alloc)
    shim_va2, _, _ = _apply_spaf_defaults_mods(preview2, mods2, ctx2.knowledge)
    assert shim_va2 == 0x40A32000
    r_alt = _run_unicorn_entry(bytes(preview2), shim_va2, 0, (0, 0, 0), af_mode_bit=0x1, is_video=0, w10_type=7)
    assert r_alt["words"] == (INIT_MAGIC, DEFAULT_PHOTO_MASK, DEFAULT_VIDEO_MASK)
    assert r_alt["w11"] == 7


def test_spaf_defaults_negative_checks_and_offline_symbolic_mode() -> None:
    kb = _load_kb("nikon-z8-c3.11-fenestra-r32")

    # 1) Rejects non-zero shim region in stock, base, or preview
    for which in ("stock", "base", "preview"):
        s, b, prev = _make_synthetic_spaf_images()
        target = {"stock": s, "base": b, "preview": prev}[which]
        target[0x40A38000 - VA_BASE + 0x40] = 0x01
        with pytest.raises(RuntimeError, match="not zero"):
            build_spaf_defaults_spec(
                bytes(prev),
                allocated_va=0x40A38000,
                profile=kb.profile,
                knowledge=kb,
                stock_image=bytes(s),
                base_image=bytes(b),
            )

    # 2) Rejects wrong base-load or hook preimage at all 6 instruction sites
    for va in (
        _AF_GATE_BASE_LOAD_VA,
        0x40F411E8,
        _MENU_POP_BASE_LOAD_VA,
        0x40F413B0,
        _MENU_TOG_BASE_LOAD_VA,
        0x40F41468,
    ):
        s, b, prev = _make_synthetic_spaf_images()
        struct.pack_into("<I", prev, va - VA_BASE, 0xD503201F)
        with pytest.raises(RuntimeError, match="mismatch"):
            build_spaf_defaults_spec(
                bytes(prev),
                allocated_va=0x40A38000,
                profile=kb.profile,
                knowledge=kb,
                stock_image=bytes(s),
                base_image=bytes(b),
            )

    # 3) Rejects wrong literal pools
    for lit_va in (LITERAL_A_VA, LITERAL_B_VA):
        s, b, prev = _make_synthetic_spaf_images()
        struct.pack_into("<Q", prev, lit_va - VA_BASE, 0x0A02A60668)
        with pytest.raises(RuntimeError, match="mask base literal"):
            build_spaf_defaults_spec(
                bytes(prev),
                allocated_va=0x40A38000,
                profile=kb.profile,
                knowledge=kb,
            )

    # 4) Rejects corrupted photo/video bit tables
    s, b, prev = _make_synthetic_spaf_images()
    struct.pack_into("<I", prev, PHOTO_BITS_VA - VA_BASE, 0)
    with pytest.raises(RuntimeError, match="photo bit table"):
        build_spaf_defaults_spec(bytes(prev), allocated_va=0x40A38000, profile=kb.profile)

    s, b, prev = _make_synthetic_spaf_images()
    struct.pack_into("<I", prev, VIDEO_BITS_VA - VA_BASE, 0)
    with pytest.raises(RuntimeError, match="video bit table"):
        build_spaf_defaults_spec(bytes(prev), allocated_va=0x40A38000, profile=kb.profile)

    # 5) Encoder helper boundary validation
    for bad_lsl in (-16, 8, 32):
        with pytest.raises(ValueError):
            _movk_w(1, 0x1234, bad_lsl)
    for bad_delta in (0x100000, -0x100004, 2):
        with pytest.raises(ValueError):
            _cbnz_w(9, bad_delta)
        with pytest.raises(ValueError):
            _b_cond(0, bad_delta)

    # 6) Offline/planning mode (image is None) emits executable=False symbolic mods, NEVER NOPs!
    offline_ctx = _make_context(base_image=None, stock_image=None)
    offline_mods = generate_spaf_defaults(offline_ctx)
    assert len(offline_mods) == 4
    nop_hex = "1f2003d5"
    for m in offline_mods:
        assert m.executable is False
        assert m.source_type == ModificationSourceType.MODFUSION_NATIVE
        d_str = m.to_json().lower()
        assert nop_hex not in d_str, "offline mode must NEVER emit executable NOP placeholders"
    assert isinstance(offline_mods[0].operation, CodeInjection)
    assert offline_mods[0].operation.code_hex == ""
    assert offline_mods[0].operation.executable is False
    for hook_mod in offline_mods[1:]:
        assert isinstance(hook_mod.operation, Hook)
        assert hook_mod.operation.new_instruction_hex == ""
        assert hook_mod.operation.old_instruction_hex != ""


# ---------------------------------------------------------------------------
# 4. Native Feature: `native.identity`
# ---------------------------------------------------------------------------


def test_identity_helpers_encoding_and_version_validation() -> None:
    # Public version instruction trio encoding (verified against known Nikon/ModFusion baselines)
    assert encode_pub_ver_words("03.11") == bytes.fromhex("08668652c825a67229068052")
    assert encode_pub_ver_words("04.06") == bytes.fromhex("08868652c805a672c9068052")
    assert encode_pub_ver_words("04.17") == bytes.fromhex("08868652c825a672e9068052")
    assert encode_pub_ver_words("04.47") == bytes.fromhex("08868652c885a672e9068052")
    assert encode_pub_ver_words("05.01.p1") == bytes.fromhex("08a68652c805a67229068052")
    assert encode_pub_ver_words("05.01") == encode_pub_ver_words("05.01.p1")

    # Capstone verify the 3 instructions for 05.01.p1
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(encode_pub_ver_words("05.01.p1"), 0x410129FC))
    assert [i.mnemonic for i in insns] == ["mov", "movk", "mov"]

    # Runtime/trailer 9-byte NUL-terminated identity, 13-byte tail banner, and EG module name
    assert encode_runtime_identity("05.01.p1") == b"05.01.p1\x00"
    assert len(encode_runtime_identity("05.01.p1")) == 9
    assert encode_tail_banner("05.01.p1", prefix="Ver.", expected_len=13) == b"Ver.05.01.p1\x00"
    assert module_name_for_version("05.01.p1") == "eg2070_0501p1.bi"
    assert module_name_for_version("04.17.p0") == "eg2070_0417p0.bi"
    assert len(module_name_for_version("05.01.p1").encode("ascii")) == 16

    # Strict version validation
    assert validate_version("05.01.p1") == "05.01.p1"
    for bad in ("4.06.p0", "04.06.p01", "05.01", "05.01.p!", "05.01.p_", "05-01-p1", "", "05.01.p１"):
        with pytest.raises(ValueError):
            validate_version(bad)
        with pytest.raises(ValueError):
            module_name_for_version(bad)


def test_identity_generator_uses_fkb_exclusively_and_sets_after_all_writes() -> None:
    yaml_path = REPO_ROOT / "features" / "native" / "identity" / "feature.yaml"
    manifest = FeatureManifest.from_yaml_file(yaml_path)
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    assert manifest.feature_id == "native.identity"
    assert raw["source_type"] == "MODFUSION_NATIVE"
    assert raw["after_all_writes"] is True
    assert raw["source"]["revision"] != "main"

    # Generate with default version ("05.01.p1") on Z8 r32 profile
    ctx = _make_context("nikon-z8-c3.11-fenestra-r32")
    mods = generate_identity(ctx)
    assert len(mods) == 1
    mod = mods[0]

    assert mod.modification_id == "native.identity.terminal_stamp"
    assert mod.feature_id == "native.identity"
    assert mod.source_type == ModificationSourceType.MODFUSION_NATIVE
    assert mod.after_all_writes is True
    assert mod.executable is True
    assert mod.provenance.source_revision == resolve_modfusion_revision(REPO_ROOT)
    assert mod.provenance.source_revision != "main"

    op = mod.operation
    assert isinstance(op, FirmwareIdentityModification)
    assert op.firmware_version == "05.01.p1"
    assert op.package_module_name == "eg2070_0501p1.bi"
    assert op.after_all_writes is True
    assert op.compute_build_id_last is True
    assert op.guard_crc16_neighborhood is True
    assert op.stamp_tail_banner is True
    assert op.expected_preimages == {"identity.crc16_neighborhood": "d2ffff17"}

    # Feature option override works and validates version strictly
    ctx_custom = _make_context(
        "nikon-z8-c3.11-fenestra-r32",
        feature_options={"native.identity": {"firmware_version": "05.02.a9"}},
    )
    custom_mod = generate_identity(ctx_custom)[0]
    assert isinstance(custom_mod.operation, FirmwareIdentityModification)
    assert custom_mod.operation.firmware_version == "05.02.a9"
    assert custom_mod.operation.package_module_name == "eg2070_0502a9.bi"

    ctx_invalid = _make_context(
        "nikon-z8-c3.11-fenestra-r32",
        feature_options={"native.identity": {"firmware_version": "bad-ver"}},
    )
    with pytest.raises(ValueError, match="VV.VV.xx"):
        generate_identity(ctx_invalid)

    # Prove bindings come exclusively from FKB `knowledge.identity_layout()` (custom FKB symbols!)
    kb_custom = _load_kb("nikon-z8-c3.11-fenestra-r32")
    custom_profile = replace(
        kb_custom.profile,
        identity_layout={
            "symbols": {
                "crc16_neighborhood": "custom.id.crc",
                "public_version": "custom.id.pub",
                "runtime": "custom.id.rt",
                "trailer": "custom.id.tr",
                "build_id": "custom.id.bid",
            },
            "build_id_flag": 0x02000000,
            "tail_banner_len": 14,
            "tail_banner_prefix": "VVer.",
            "module_name_template": "m_{compact_version}.bi",
        },
    )
    kb2 = KnowledgeBase(custom_profile)
    for sym_id, kind, va, sz, exp_hex in (
        ("custom.id.crc", SymbolKind.INSTRUCTION, 0x40161000, 4, "cafebabe"),
        ("custom.id.pub", SymbolKind.INSTRUCTION, 0x40161010, 12, None),
        ("custom.id.rt", SymbolKind.STRING, 0x40161020, 9, None),
        ("custom.id.tr", SymbolKind.STRING, 0x40161030, 9, None),
        ("custom.id.bid", SymbolKind.GLOBAL_VARIABLE, 0x40161040, 4, None),
    ):
        kb2.symbols.register(
            SemanticSymbol(
                symbol_id=sym_id,
                kind=kind,
                description=f"synthetic {sym_id}",
                addresses={
                    custom_profile.profile_id: SymbolAddress(
                        profile_id=custom_profile.profile_id,
                        address=Address(AddressSpace.MAIN_VA.value, va),
                        size=sz,
                        expected_bytes_hex=exp_hex,
                        evidence_status=EvidenceStatus.VERIFIED,
                    )
                },
                evidence_status=EvidenceStatus.VERIFIED,
            )
        )
    bindings = resolve_identity_bindings(kb2)
    assert bindings.crc16_symbol_id == "custom.id.crc"
    assert bindings.expected_crc16_hex == "cafebabe"
    assert bindings.build_id_symbol_id == "custom.id.bid"
    assert bindings.build_id_flag == 0x02000000
    assert bindings.tail_banner_len == 14
    assert bindings.tail_banner_prefix == "VVer."

    # Drifted CRC16 neighborhood in loaded image MUST fail closed
    bad_img = bytearray(0x2000)
    bad_img[0x1000:0x1004] = bytes.fromhex("deadbeef")
    art = FirmwareArtifact(
        artifact_id="artifact:custom",
        filename="custom.bin",
        sha256="",
        size=0,
        container_format="planned",
        profile_id=custom_profile.profile_id,
    )
    cfg = BuildConfig(firmware_input=REPO_ROOT / "planned.bin", profile=custom_profile.profile_id)
    ctx_bad_crc = BuildContext(
        firmware=art,
        profile=custom_profile,
        config=cfg,
        knowledge=kb2,
        repo_root=REPO_ROOT,
        base_image=bytes(bad_img),
    )
    with pytest.raises(ValueError, match="CRC16 neighborhood"):
        generate_identity(ctx_bad_crc)


def test_native_features_plan_cleanly_through_global_planner() -> None:
    """Verify native.spaf_defaults + native.identity + SPAF AF span resolve cleanly via GlobalPlanner."""
    stock, base, preview = _make_synthetic_spaf_images()
    # Stamp expected CRC16 neighborhood word in synthetic base image for identity check
    crc_off = 0x410129D0 - VA_BASE
    base[crc_off : crc_off + 4] = bytes.fromhex("d2ffff17")

    ctx = _make_context(stock_image=bytes(stock), base_image=bytes(base))
    allocator = _allocator_at_golden_slot(ctx.knowledge)

    af_span_start = 0x40F411E0
    af_span_len = 0x40F41500 - af_span_start
    af_span_off = af_span_start - VA_BASE
    spaf_af_mod = Modification(
        modification_id="spaf.span.af_blob",
        feature_id="spaf.single_point_subject_detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        target=TargetSpec.from_main_va(
            af_span_start,
            af_span_len,
            expected_preimage_hex=bytes(base[af_span_off : af_span_off + af_span_len]).hex(),
        ),
        operation=ByteWrite(
            old_hex=bytes(base[af_span_off : af_span_off + af_span_len]).hex(),
            new_hex=bytes(preview[af_span_off : af_span_off + af_span_len]).hex(),
        ),
    )

    spaf_def_mods = generate_spaf_defaults(
        ctx,
        preview_image=bytes(preview),
        code_allocator=allocator,
        spaf_af_span_mod_id="spaf.span.af_blob",
    )
    id_mods = generate_identity(ctx)

    store = ConflictPolicyStore()
    store.load_yaml(REPO_ROOT / "policies" / "conflicts.yaml")
    planner = GlobalPlanner(store)
    plan = planner.resolve(
        ctx,
        [spaf_af_mod, *spaf_def_mods, *id_mods],
        allocation_policy=AllocationPolicy.from_yaml_file(RESOURCE_POLICY_YAML),
    )

    active = plan.active_steps()
    active_ids = [s.modification.modification_id for s in active]
    assert active_ids[-1] == "native.identity.terminal_stamp"
    assert active_ids.index("spaf.span.af_blob") < active_ids.index("native.spaf_defaults.hook.gate")
    assert active_ids.index("native.spaf_defaults.shim") < active_ids.index(
        "native.spaf_defaults.hook.gate"
    )
    assert all(r.disposition == "ORDERED_POST_PLACEMENT" for r in plan.resolutions)
    assert len(plan.resolutions) == 3

