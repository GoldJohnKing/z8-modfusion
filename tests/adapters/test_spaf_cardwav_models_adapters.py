"""Tests for SPAF Binary Adapter, Card-WAV Build Adapter, and expeed7-models Provider."""

from __future__ import annotations

import ast
import shutil
import struct
import zlib
from pathlib import Path

import pytest

from adapters.card_wav import (
    BSS_EXPECTED_DELTA,
    BSS_OFF,
    CLASS_TABLE_LEN,
    CLASS_TABLE_VA,
    EXPECTED_OUTPUT_PACKAGE_SHA256,
    EXPECTED_OUTPUT_PACKAGE_SIZE,
    KNOWN_HOOK_VAS,
    MAIN_LEN,
    UNIT_VA,
    VA_BASE,
    CardWavAdapter,
    CardWavHarvestData,
)
from adapters.common import assert_dir_unpolluted
from adapters.providers import (
    DEFAULT_MODEL_SELECTION,
    EXPEED7_MODELS_PIN,
    MODEL_CATEGORIES,
    TOTAL_MODEL_COMBINATIONS,
    Expeed7ModelsProvider,
    ModelValidationError,
    combination_key,
    iter_all_selections,
    normalize_selection,
    total_combinations,
)
from adapters.spaf import (
    ARENA_FILE_OFF,
    ARENA_VA,
    CARRIER_PATCH_NAMES,
    CORE_FILE_OFF,
    CORE_VA,
    SPAF_TARGET_SHA,
    TEXT_RESOLVER_VA,
    SpafAdapter,
    SpafHarvestData,
    SpafUnitData,
)
from framework.adapter.base import AdapterError, AdapterExecutionContext
from framework.adapter.contract import AdapterContract, AdapterKind
from framework.adapter.registry import AdapterRegistry
from framework.artifact.store import ArtifactRole
from framework.capability.registry import CapabilityRegistry
from framework.conflict.detector import ConflictDetector
from framework.conflict.models import ConflictCheckKind
from framework.core.artifacts import (
    AddressSpace,
    FirmwareArtifact,
    ModificationSourceType,
)
from framework.core.context import BuildConfig, BuildContext
from framework.core.ids import sha256_bytes
from framework.engine.executor import OperationExecutor
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.knowledge.profile import FirmwareProfile
from framework.knowledge.structures import KnowledgeBase
from framework.modification.models import (
    Modification,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import (
    ByteWrite,
    CodeInjection,
    DataReplacement,
    Hook,
    InstructionPatch,
    ResourceAppend,
    StructureFieldModification,
)
from framework.planner.build_plan import PlannedStep

REPO_ROOT = Path(__file__).resolve().parents[2]
STOCK_PACKAGE_PATH = REPO_ROOT / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin"
STOCK_MAIN_PATH = REPO_ROOT / "build" / "inputs" / "stock_main.bi"
PROFILE_FENESTRA_PATH = (
    REPO_ROOT / "firmware" / "nikon-z8" / "profiles" / "c3.11-fenestra-r32.yaml"
)


@pytest.fixture(scope="module")
def stock_main_bytes() -> bytes:
    assert STOCK_MAIN_PATH.is_file(), f"missing stock_main.bi at {STOCK_MAIN_PATH}"
    return STOCK_MAIN_PATH.read_bytes()


# ---------------------------------------------------------------------------
# 1. Strict isolation: ZERO imports from z8aio
# ---------------------------------------------------------------------------


def test_zero_z8aio_imports_in_spaf_cardwav_models() -> None:
    targets: list[Path] = [
        *sorted((REPO_ROOT / "adapters" / "spaf").glob("*.py")),
        *sorted((REPO_ROOT / "adapters" / "card_wav").glob("*.py")),
        REPO_ROOT / "adapters" / "providers" / "expeed7_models.py",
    ]
    assert len(targets) == 5
    for py_file in targets:
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("z8aio"), (
                        f"{py_file} imports {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("z8aio"), (
                    f"{py_file} imports from {node.module}"
                )


def test_contracts_and_capabilities_discovery() -> None:
    spaf_contract = AdapterContract.from_yaml_file(
        REPO_ROOT / "adapters" / "spaf" / "adapter.yaml"
    )
    assert spaf_contract.adapter_id == "spaf"
    assert spaf_contract.adapter_type == AdapterKind.BINARY
    assert spaf_contract.version == "1.0.0"
    assert spaf_contract.upstream_id == "z8_single_point_subject_detection"
    assert spaf_contract.upstream_revision == "f1f6ac97fc7eff3b04bfbce72c23597a351f88f0"
    assert "spaf.single_point_subject_detection" in spaf_contract.provides_capabilities
    assert "boot-copy-extended-40c00000" in spaf_contract.required_capabilities

    cw_contract = AdapterContract.from_yaml_file(
        REPO_ROOT / "adapters" / "card_wav" / "adapter.yaml"
    )
    assert cw_contract.adapter_id == "card_wav"
    assert cw_contract.adapter_type == AdapterKind.BUILD
    assert cw_contract.version == "1.0.0"
    assert cw_contract.upstream_id == "z8_card_wav"
    assert cw_contract.upstream_revision == "2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6"
    assert "card_wav.custom_shutter_sound" in cw_contract.provides_capabilities
    assert "llvm-19.1.7" in cw_contract.toolchains

    registry = AdapterRegistry()
    discovered = {c.adapter_id for c in registry.discover_contracts(REPO_ROOT / "adapters")}
    assert {"spaf", "card_wav"}.issubset(discovered)

    spaf_caps = CapabilityRegistry.from_yaml(
        REPO_ROOT / "adapters" / "spaf" / "capabilities.yaml"
    )
    assert spaf_caps.get("spaf.single_point_subject_detection").upstream_id == (
        "z8_single_point_subject_detection"
    )
    cw_caps = CapabilityRegistry.from_yaml(
        REPO_ROOT / "adapters" / "card_wav" / "capabilities.yaml"
    )
    assert cw_caps.get("card_wav.custom_shutter_sound").upstream_id == "z8_card_wav"


# ---------------------------------------------------------------------------
# 2. SpafAdapter tests
# ---------------------------------------------------------------------------


def _apply_adapter_mods_standalone(
    image: bytearray, mods: tuple[Modification, ...]
) -> None:
    """Apply standardized adapter Modifications sequentially to a stock image buffer."""
    for mod in mods:
        op = mod.operation
        assert mod.resolved_target is not None
        off = mod.resolved_target.offset
        if isinstance(op, (ByteWrite, InstructionPatch)):
            old_b, new_b = op.old_bytes, op.new_bytes
            cur = bytes(image[off : off + len(new_b)])
            if cur == new_b and mod.allow_idempotent:
                continue
            assert cur == old_b, f"preimage mismatch in {mod.modification_id}"
            image[off : off + len(new_b)] = new_b
        elif isinstance(op, Hook):
            old_b = bytes.fromhex(op.old_instruction_hex)
            new_b = bytes.fromhex(op.new_instruction_hex)
            cur = bytes(image[off : off + len(new_b)])
            if cur == new_b and mod.allow_idempotent:
                continue
            assert cur == old_b, f"hook preimage mismatch in {mod.modification_id}"
            image[off : off + len(new_b)] = new_b
        elif isinstance(op, CodeInjection):
            code = op.code_bytes
            cur = bytes(image[off : off + len(code)])
            assert not any(cur), f"non-zero code window in {mod.modification_id}"
            image[off : off + len(code)] = code
        elif isinstance(op, StructureFieldModification):
            assert op.transform_action == "add_delta"
            sz = mod.resolved_target.size
            cur = bytes(image[off : off + sz])
            val = int.from_bytes(cur, "little")
            image[off : off + sz] = (val + op.delta).to_bytes(sz, "little")
        elif isinstance(op, ResourceAppend):
            data = op.data_bytes
            assert op.target_offset is not None
            if op.target_offset > len(image):
                image.extend(b"\x00" * (op.target_offset - len(image)))
            if op.target_offset + len(data) > len(image):
                image.extend(b"\x00" * (op.target_offset + len(data) - len(image)))
            image[op.target_offset : op.target_offset + len(data)] = data
        else:
            raise TypeError(f"unexpected operation type: {type(op).__name__}")


def test_spaf_adapter_verify_harvest_execute_and_reapply(
    stock_main_bytes: bytes, tmp_path: Path
) -> None:
    adapter = SpafAdapter(REPO_ROOT)

    up_check = adapter.verify_upstream()
    assert up_check.passed is True, up_check.message

    ctx = AdapterExecutionContext(
        repo_root=REPO_ROOT,
        work_dir=tmp_path / "spaf-work",
        stock_main=stock_main_bytes,
    )
    output = adapter.execute(ctx)

    assert output.adapter_id == "spaf"
    assert output.upstream_id == "z8_single_point_subject_detection"
    assert output.upstream_revision == "f1f6ac97fc7eff3b04bfbce72c23597a351f88f0"
    assert all(m.source_type == ModificationSourceType.UPSTREAM_DERIVED for m in output.modifications)

    harvest = output.metadata["spaf_harvest"]
    assert isinstance(harvest, SpafHarvestData)
    assert len(harvest.spans) == 39
    assert len(harvest.patches) == 26
    assert len(harvest.hooks) == 33
    assert len(harvest.units) == 2
    assert isinstance(harvest.units["core"], SpafUnitData)
    assert isinstance(harvest.units["arena"], SpafUnitData)
    assert harvest.units["core"].file_offset == CORE_FILE_OFF
    assert harvest.units["core"].va == CORE_VA
    assert harvest.units["core"].size == 1552
    assert harvest.units["arena"].file_offset == ARENA_FILE_OFF
    assert harvest.units["arena"].va == ARENA_VA
    assert harvest.units["arena"].size == 7600

    # Check emitted Modification breakdown: 39 spans + 2 units + 33 hooks + 26 patches = 100
    assert len(output.modifications) == 100
    span_mods = [m for m in output.modifications if m.modification_id.startswith("spaf.span.")]
    patch_mods = [m for m in output.modifications if m.modification_id.startswith("spaf.patch.")]
    hook_mods = [m for m in output.modifications if m.modification_id.startswith("spaf.hook.")]
    unit_mods = [m for m in output.modifications if m.modification_id.startswith("spaf.unit.")]
    assert len(span_mods) == 39
    assert len(patch_mods) == 26
    assert len(hook_mods) == 33
    assert len(unit_mods) == 2

    # Hooks: 1 text resolver at 0x4032E130 vs 32 passthrough hooks
    text_hooks = [m for m in hook_mods if m.tag.startswith("spaf:hook:text_resolver:")]
    passthrough_hooks = [m for m in hook_mods if m.tag.startswith("spaf:hook:passthrough:")]
    assert len(text_hooks) == 1
    assert text_hooks[0].resolved_target is not None
    assert VA_BASE + text_hooks[0].resolved_target.offset == TEXT_RESOLVER_VA
    assert len(passthrough_hooks) == 32
    assert all(isinstance(m.operation, Hook) for m in hook_mods)

    # Units: CodeInjection at original upstream VAs 0x401A0000 and 0x401E4000
    assert all(isinstance(m.operation, CodeInjection) for m in unit_mods)
    unit_vas = {m.operation.preferred_va for m in unit_mods if isinstance(m.operation, CodeInjection)}
    assert unit_vas == {CORE_VA, ARENA_VA}

    # Carrier patches: 4 explicitly tagged with settings.persistence violation & structure mutation
    carrier_mods = [m for m in patch_mods if m.tag.startswith("spaf:patch:carrier:")]
    assert len(carrier_mods) == 4
    assert {m.modification_id.removeprefix("spaf.patch.") for m in carrier_mods} == set(
        CARRIER_PATCH_NAMES
    )
    for cm in carrier_mods:
        assert "settings.persistence" in cm.invariants.violates
        assert "settings.storage.entry_table" in cm.effects.mutates_structures

    # Prove ConflictDetector catches C9 BEHAVIOR_SEMANTIC_CONFLICT on all 4 carrier patches
    guardian = Modification(
        modification_id="extbank.guard",
        feature_id="integration.extbank_persistence",
        target=TargetSpec.from_main_va(0x4400A5C0, 24, symbol_id="settings.storage.entry_table"),
        operation=ByteWrite(old_hex="00" * 4, new_hex="00" * 4),
        invariants=SemanticInvariants(preserves=("settings.persistence",)),
        effects=SemanticEffects(requires_persistence_of=("settings.storage.entry_table",)),
        resolved_target=ResolvedTarget(
            symbol_id="settings.storage.entry_table",
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=0x4400A5C0 - VA_BASE,
            size=4,
            locator_method=LocatorMethod.EXACT_ADDRESS.value,
            confidence=1.0,
        ),
    )
    c9_conflicts = [
        c
        for c in ConflictDetector().detect([*carrier_mods, guardian], va_base=VA_BASE)
        if c.check_kind == ConflictCheckKind.BEHAVIOR_SEMANTIC_CONFLICT
    ]
    assert len(c9_conflicts) == 4

    # Standalone re-application via SpafHarvestData.apply_to reproduces SPAF_TARGET_SHA
    img_harvest = bytearray(stock_main_bytes)
    harvest.apply_to(img_harvest)
    assert sha256_bytes(img_harvest) == SPAF_TARGET_SHA

    # Standalone re-application via emitted Modifications ALSO reproduces SPAF_TARGET_SHA
    img_mods = bytearray(stock_main_bytes)
    _apply_adapter_mods_standalone(img_mods, output.modifications)
    assert sha256_bytes(img_mods) == SPAF_TARGET_SHA

    # Tampered stock_main preimage must fail closed
    tampered = bytearray(stock_main_bytes)
    tampered[0x2252C4] ^= 0xFF
    with pytest.raises(AdapterError, match="preimage mismatch"):
        adapter.harvest(bytes(tampered))


# ---------------------------------------------------------------------------
# 3. CardWavAdapter tests
# ---------------------------------------------------------------------------


def test_card_wav_adapter_fresh_build_harvest_and_clean_submodule(
    stock_main_bytes: bytes, tmp_path: Path
) -> None:
    adapter = CardWavAdapter(REPO_ROOT)

    up_check = adapter.verify_upstream()
    assert up_check.passed is True, up_check.message

    work_dir = tmp_path / "cardwav-work"
    ctx = AdapterExecutionContext(
        repo_root=REPO_ROOT,
        work_dir=work_dir,
        stock_package_path=STOCK_PACKAGE_PATH,
        stock_main=stock_main_bytes,
        allow_cached_intermediate=False,
    )
    output = adapter.execute(ctx)

    assert output.adapter_id == "card_wav"
    assert output.upstream_id == "z8_card_wav"
    assert output.upstream_revision == "2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6"
    assert all(m.source_type == ModificationSourceType.UPSTREAM_DERIVED for m in output.modifications)

    # Verify IntermediateArtifactRecord for Z_8_0423.bin
    art = output.intermediate_artifact
    assert art is not None
    assert art.role == ArtifactRole.INTERMEDIATE_PACKAGE
    assert art.path.name == "Z_8_0423.bin"
    assert art.size == EXPECTED_OUTPUT_PACKAGE_SIZE
    assert art.sha256 == EXPECTED_OUTPUT_PACKAGE_SHA256

    # Verify CardWavHarvestData metadata
    harvest = output.metadata["card_wav_harvest"]
    assert isinstance(harvest, CardWavHarvestData)
    assert harvest.reused_cache is False
    assert harvest.output_package_size == EXPECTED_OUTPUT_PACKAGE_SIZE
    assert harvest.output_package_sha256 == EXPECTED_OUTPUT_PACKAGE_SHA256
    assert harvest.appended_pad == 3
    assert len(harvest.appended) == 2
    assert harvest.appended[0].tag == "appended-tables"
    assert harvest.appended[1].tag == "appended-unit"
    assert VA_BASE + harvest.appended[1].offset == UNIT_VA

    # Verify copied 0x4320A3CC class table exists inside appended-tables at class_table_copy_offset
    orig_class_table = stock_main_bytes[
        CLASS_TABLE_VA - VA_BASE : CLASS_TABLE_VA - VA_BASE + CLASS_TABLE_LEN
    ]
    copy_off = harvest.class_table_copy_offset
    assert harvest.grown_main[copy_off : copy_off + CLASS_TABLE_LEN] == orig_class_table

    # Verify in_main covers all 10 KNOWN_HOOK_VAS
    for hook_va in KNOWN_HOOK_VAS:
        h_off = hook_va - VA_BASE
        assert any(
            s.offset <= h_off and h_off + 4 <= s.offset + len(s.new)
            for s in harvest.in_main
        ), f"missing KNOWN_HOOK_VA {hook_va:#x}"

    # Verify BSS +8192 both in harvest.bss_site and StructureFieldModification
    assert harvest.bss_site.offset == BSS_OFF
    old_bss = struct.unpack("<Q", harvest.bss_site.old)[0]
    new_bss = struct.unpack("<Q", harvest.bss_site.new)[0]
    assert new_bss - old_bss == BSS_EXPECTED_DELTA

    bss_mods = [
        m for m in output.modifications if isinstance(m.operation, StructureFieldModification)
    ]
    assert len(bss_mods) == 1
    assert isinstance(bss_mods[0].operation, StructureFieldModification)
    assert bss_mods[0].operation.delta == BSS_EXPECTED_DELTA

    hook_mods = [m for m in output.modifications if isinstance(m.operation, Hook)]
    assert len(hook_mods) == len(KNOWN_HOOK_VAS)
    assert {VA_BASE + m.resolved_target.offset for m in hook_mods if m.resolved_target} == set(
        KNOWN_HOOK_VAS
    )

    append_mods = [m for m in output.modifications if isinstance(m.operation, ResourceAppend)]
    assert len(append_mods) == 2
    assert [m.tag for m in append_mods] == ["appended-tables", "appended-unit"]

    # Re-applying emitted Modifications to stock_main reproduces grown_main bit-for-bit
    rebuilt = bytearray(stock_main_bytes)
    _apply_adapter_mods_standalone(rebuilt, output.modifications)
    assert len(rebuilt) == len(harvest.grown_main)
    assert len(rebuilt) > MAIN_LEN
    assert sha256_bytes(rebuilt) == harvest.grown_main_sha256

    # Cached reuse with allow_cached_intermediate=True succeeds on the same work_dir
    ctx_cached = AdapterExecutionContext(
        repo_root=REPO_ROOT,
        work_dir=work_dir,
        stock_package_path=STOCK_PACKAGE_PATH,
        stock_main=stock_main_bytes,
        allow_cached_intermediate=True,
    )
    output_cached = adapter.execute(ctx_cached)
    assert output_cached.metadata["card_wav_harvest"].reused_cache is True
    assert output_cached.intermediate_artifact is not None
    assert output_cached.intermediate_artifact.sha256 == EXPECTED_OUTPUT_PACKAGE_SHA256

    # ZERO __pycache__ / dirty git pollution in refs/z8-card-wav
    assert_dir_unpolluted(REPO_ROOT / "refs" / "z8-card-wav")


# ---------------------------------------------------------------------------
# 4. Expeed7ModelsProvider tests
# ---------------------------------------------------------------------------


def test_expeed7_models_provider_verify_generate_and_execute(
    stock_main_bytes: bytes,
) -> None:
    provider = Expeed7ModelsProvider(REPO_ROOT)

    up_check = provider.verify_upstream()
    assert up_check.passed is True, up_check.message
    assert up_check.details["actual_commit"] == EXPEED7_MODELS_PIN
    assert up_check.details["verified_file_count"] == 15

    # Total combinations = 1920
    assert total_combinations() == TOTAL_MODEL_COMBINATIONS == 1920
    all_combos = list(iter_all_selections())
    assert len(all_combos) == 1920
    all_keys = {combination_key(c) for c in all_combos}
    assert len(all_keys) == 1920
    assert combination_key(DEFAULT_MODEL_SELECTION) == (
        "700:opt|740:opt|744:v4|750:cal|754:opt|qdata_ani:v2|qdata_veh:v2"
    )

    # Default selection emits 7 offset-sorted DataReplacement Modifications
    mods = provider.generate_modifications(
        stock_main_bytes,
        stock_main_bytes,
        selection=DEFAULT_MODEL_SELECTION,
    )
    assert len(mods) == 7
    offsets = [m.resolved_target.offset for m in mods if m.resolved_target is not None]
    assert offsets == sorted(offsets)

    for mod in mods:
        assert mod.source_type == ModificationSourceType.UPSTREAM_DERIVED
        assert mod.provenance.source_project == "expeed7-models"
        assert mod.provenance.source_revision == EXPEED7_MODELS_PIN
        assert mod.provenance.license == "PERMISSION_REQUIRED"
        assert isinstance(mod.operation, DataReplacement)
        assert mod.operation.old_sha256
        assert mod.operation.new_sha256
        assert mod.operation.payload_path is not None
        assert Path(mod.operation.payload_path).is_file()
        assert mod.operation.payload_length > 0

    # Execute all 7 DataReplacement Modifications via real OperationExecutor
    profile = FirmwareProfile.from_yaml_file(PROFILE_FENESTRA_PATH)
    kb = KnowledgeBase.load_for_profile(profile)
    fw_art = FirmwareArtifact.from_bytes(
        stock_main_bytes,
        filename="stock_main.bi",
        container_format="nikon-main",
        profile_id=profile.profile_id,
    )
    bctx = BuildContext(
        firmware=fw_art,
        profile=profile,
        config=BuildConfig(firmware_input=STOCK_PACKAGE_PATH),
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=stock_main_bytes,
        stock_image=stock_main_bytes,
    )
    executor = OperationExecutor()
    working = bytearray(stock_main_bytes)
    for idx, mod in enumerate(mods):
        step = PlannedStep(
            order=idx,
            modification=mod,
            resolved_target=mod.resolved_target,
        )
        applied, idempotent = executor.execute_step(step, working, bctx)
        assert len(applied) == 1
        assert len(idempotent) == 0
        assert isinstance(mod.operation, DataReplacement)
        assert mod.resolved_target is not None
        written = bytes(
            working[mod.resolved_target.offset : mod.resolved_target.end]
        )
        assert sha256_bytes(written) == mod.operation.new_sha256

    # All-stock selection emits 0 modifications
    all_stock = {k: "stock" for k in MODEL_CATEGORIES}
    assert provider.generate_modifications(stock_main_bytes, stock_main_bytes, selection=all_stock) == []


def test_expeed7_models_provider_rejects_tampered_z8m1_drifted_preimage_and_invalid_variant(
    stock_main_bytes: bytes, tmp_path: Path
) -> None:
    provider = Expeed7ModelsProvider(REPO_ROOT)

    # 1) Invalid category and invalid variant
    with pytest.raises(ValueError, match="unknown subject model category"):
        normalize_selection({"999": "opt"})
    with pytest.raises(ValueError, match="unknown variant"):
        normalize_selection({"744": "v99"})

    # 2) Tampered Z8M1 magic, header CRC32, and body CRC32 (in isolated tmp_path)
    src_700 = REPO_ROOT / "refs" / "expeed7-models" / "optimized_models" / "ipu" / "PCNNP700.BIN"
    sel_only_700 = {k: ("opt" if k == "700" else "stock") for k in MODEL_CATEGORIES}

    # 2a) Bad Z8M1 magic
    dir_magic = tmp_path / "bad_magic"
    dir_magic.mkdir()
    raw = bytearray(src_700.read_bytes())
    raw[:4] = b"BAD!"
    (dir_magic / "PCNNP700.BIN").write_bytes(raw)
    with pytest.raises(ModelValidationError, match="invalid Z8M1 magic"):
        provider.generate_modifications(
            stock_main_bytes, stock_main_bytes, selection=sel_only_700, models_dir=dir_magic
        )

    # 2b) Bad Z8M1 header CRC32
    dir_hcrc = tmp_path / "bad_hcrc"
    dir_hcrc.mkdir()
    raw = bytearray(src_700.read_bytes())
    raw[0x3C] ^= 0x01
    (dir_hcrc / "PCNNP700.BIN").write_bytes(raw)
    with pytest.raises(ModelValidationError, match="Z8M1 header crc32 mismatch"):
        provider.generate_modifications(
            stock_main_bytes, stock_main_bytes, selection=sel_only_700, models_dir=dir_hcrc
        )

    # 2c) Bad Z8M1 body CRC32 (recompute header CRC so body CRC check triggers specifically)
    dir_bcrc = tmp_path / "bad_bcrc"
    dir_bcrc.mkdir()
    raw = bytearray(src_700.read_bytes())
    raw[0x40] ^= 0xFF
    struct.pack_into("<I", raw, 0x3C, zlib.crc32(memoryview(raw)[:0x3C]) & 0xFFFFFFFF)
    (dir_bcrc / "PCNNP700.BIN").write_bytes(raw)
    with pytest.raises(ModelValidationError, match="Z8M1 body crc32 mismatch"):
        provider.generate_modifications(
            stock_main_bytes, stock_main_bytes, selection=sel_only_700, models_dir=dir_bcrc
        )

    # 2d) Valid Z8M1 CRCs with tampered body fails whole-file SHA-256 check
    dir_sha = tmp_path / "bad_sha"
    dir_sha.mkdir()
    shutil.copyfile(src_700, dir_sha / "PCNNP700.BIN")
    raw = bytearray((dir_sha / "PCNNP700.BIN").read_bytes())
    raw[0x40] ^= 0x01
    struct.pack_into("<I", raw, 0x14, zlib.crc32(memoryview(raw)[0x40:]) & 0xFFFFFFFF)
    struct.pack_into("<I", raw, 0x3C, zlib.crc32(memoryview(raw)[:0x3C]) & 0xFFFFFFFF)
    (dir_sha / "PCNNP700.BIN").write_bytes(raw)
    with pytest.raises(ModelValidationError, match="sha256 mismatch"):
        provider.generate_modifications(
            stock_main_bytes, stock_main_bytes, selection=sel_only_700, models_dir=dir_sha
        )

    # 3) Drifted preimage in current_main (PCNNP header drift, PCNNP body drift, QData drift)
    drifted_hdr = bytearray(stock_main_bytes)
    drifted_hdr[0x1ED0000 + 8] ^= 0x01
    with pytest.raises(ModelValidationError, match="record header drifted"):
        provider.generate_modifications(
            stock_main_bytes, drifted_hdr, selection=sel_only_700
        )

    drifted_body = bytearray(stock_main_bytes)
    drifted_body[0x1ED00F0 + 16] ^= 0x01
    with pytest.raises(ModelValidationError, match="model body drifted"):
        provider.generate_modifications(
            stock_main_bytes, drifted_body, selection=sel_only_700
        )

    sel_only_qdata = {k: ("v2" if k == "qdata_ani" else "stock") for k in MODEL_CATEGORIES}
    drifted_qdata = bytearray(stock_main_bytes)
    drifted_qdata[0x1CAF7E0 + 32] ^= 0x01
    with pytest.raises(ModelValidationError, match="model body drifted"):
        provider.generate_modifications(
            stock_main_bytes, drifted_qdata, selection=sel_only_qdata
        )
