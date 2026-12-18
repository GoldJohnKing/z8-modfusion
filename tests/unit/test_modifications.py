"""Unit tests for Stage 5.1: 18+ Operation IR, Modification models, and UnifiedModificationRegistry."""

from __future__ import annotations

import pytest

from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification import (
    BaseIncludedRecord,
    BranchRelocation,
    ByteReplace,
    ByteWrite,
    CodeInjection,
    CodeRelocation,
    CompositeModification,
    CompositeOperation,
    ConditionalModification,
    DataReplace,
    DataReplacement,
    FirmwareIdentityModification,
    FunctionReplacement,
    FunctionWrapper,
    Hook,
    HookChain,
    HookDispatcher,
    HookInstall,
    IdentityUpdate,
    InstructionPatch,
    Modification,
    OperationKind,
    OperationSpec,
    Provenance,
    RegistryError,
    RelativeBranchModification,
    ResourceAppend,
    ResourceReferenceModification,
    ResourceReplacement,
    SemanticEffects,
    SemanticInvariants,
    StructureFieldModification,
    StructureTransform,
    TableTransform,
    TargetSpec,
    Trampoline,
    UnifiedModificationRegistry,
    operation_from_dict,
)


def _all_20_operations() -> list[OperationSpec]:
    inner_bw = ByteWrite(old_hex="11223344", new_hex="55667788")
    inner_ip = InstructionPatch(
        old_hex="1f2003d5",
        new_hex="c0035fd6",
        architecture="aarch64",
        old_asm="nop",
        new_asm="ret",
    )
    return [
        # 1. ByteWrite
        inner_bw,
        # 2. InstructionPatch
        inner_ip,
        # 3. Hook
        Hook(
            hook_id="hook.text.resolver",
            mode="CHAIN",
            handler_name="cardwav_text_entry",
            priority=10,
            target_symbol="nikon.text.resolver",
            trampoline_resource_id="integration.text_chain",
            trampoline_code_hex="c0035fd6",
            trampoline_va=0x40A35000,
            old_instruction_hex="3af9fa17",
            new_instruction_hex="f2fb3015",
            calling_convention="aapcs64",
            preserve_original=True,
            preserve_registers=True,
            preserve_stack=True,
            restore_control_flow=True,
        ),
        # 4. HookChain
        HookChain(
            hook_id="hook.text.resolver_chain",
            chain_order=("card_wav", "spaf", "fenestra"),
            entry_va=0x4032E130,
            dispatcher_va=0x401EC618,
            old_instruction_hex="3af9fa17",
            new_instruction_hex="f2fb3015",
            shim_code_hex="1f2003d5c0035fd6",
            shim_va=0x40A35000,
            shim_resource_id="integration.text_chain",
        ),
        # 5. HookDispatcher
        HookDispatcher(
            hook_id="hook.multi.dispatch",
            dispatcher_va=0x40A35100,
            dispatcher_code_hex="1f2003d5c0035fd6",
            dispatch_targets=(0x40A32040, 0x401EC618),
            old_instruction_hex="098995d2",
            new_instruction_hex="10000014",
        ),
        # 6. Trampoline
        Trampoline(
            resource_id="integration.nraw",
            code_hex="e803002ac0035fd6",
            target_va=0x40951510,
            return_va=0x40F4101C,
            alignment=0x1000,
            allocated_va=0x40A36000,
        ),
        # 7. CodeInjection
        CodeInjection(
            resource_id="spaf.core",
            code_hex="1f2003d5c0035fd6",
            alignment=0x1000,
            executable=True,
            require_zero_preimage=True,
            preferred_va=0x40A32000,
            branch_reach_from_vas=(0x4032E130, 0x40F3D814),
            has_embedded_data=False,
        ),
        # 8. FunctionReplacement
        FunctionReplacement(
            symbol_id="nikon.capture.sequence_end",
            old_hex="88028ed2c0035fd6",
            new_hex="1f2003d5c0035fd6",
            architecture="aarch64",
        ),
        # 9. FunctionWrapper
        FunctionWrapper(
            symbol_id="nikon.settings.acquire",
            wrapper_va=0x40A37000,
            wrapper_code_hex="1f2003d5c0035fd6",
            old_instruction_hex="b85f4268",
            new_instruction_hex="14000001",
            resource_id="integration.liveguard",
        ),
        # 10. StructureFieldModification
        StructureFieldModification(
            structure_id="nikon.ds.item_entry",
            field_name="storage_ptr",
            entry_index=4,
            transform_action="add_delta",
            old_hex="0010000000000000",
            new_hex="0030000000000000",
            delta=8192,
            expected_old_int=0x1000,
        ),
        # 11. DataReplacement
        DataReplacement(
            old_hex="01020304",
            new_hex="05060708",
            old_sha256="a" * 64,
            new_sha256="b" * 64,
            payload_path="models/700_opt.bin",
            payload_offset=64,
            payload_length=4,
            payload_id="pcnnp.700",
        ),
        # 12. ResourceReplacement
        ResourceReplacement(
            resource_id="font.cjk_ui",
            old_sha256="c" * 64,
            new_sha256="d" * 64,
            payload_path="assets/font.bin",
            payload_offset=0,
            payload_length=4,
            old_hex="00000000",
            new_hex="deadbeef",
        ),
        # 13. ResourceReferenceModification
        ResourceReferenceModification(
            resource_id="spaf.title_string_id",
            old_id=0xC41,
            new_id=0xFAD,
            old_hex="410c0000",
            new_hex="ad0f0000",
            encoding_kind="word32",
        ),
        # 14. RelativeBranchModification
        RelativeBranchModification(
            old_target_va=0x401A0040,
            new_target_va=0x40A32040,
            old_hex="04000014",
            new_hex="08000014",
            instruction_kind="bl",
            source_va=0x4032E130,
            semantic_note="relocate spaf core entry branch",
        ),
        # 15. CodeRelocation
        CodeRelocation(
            unit_name="core_lite",
            old_base_va=0x401A0000,
            new_base_va=0x40A32000,
            resource_id="spaf.core",
            code_hex="1f2003d5c0035fd6",
            relocated_refs_count=27,
            alignment=0x1000,
        ),
        # 16. CompositeModification
        CompositeModification(
            composite_id="comp.text_chain.atomic",
            reason_indivisible="head branch and shim must land atomically",
            operations=(inner_bw, inner_ip),
            execution_order_notes="install shim before rewiring entry branch",
            sub_validation_checks=("arm64-disasm", "branch-reach"),
        ),
        # 17. ConditionalModification
        ConditionalModification(
            condition_expr="feature_enabled('integration.liveguard')",
            condition_met=True,
            inner_operation=inner_ip,
        ),
        # 18. FirmwareIdentityModification
        FirmwareIdentityModification(
            firmware_version="05.01.p1",
            package_module_name="eg2070_0501p1.bi",
            compute_build_id_last=True,
            guard_crc16_neighborhood=True,
            expected_preimages={"identity.crc16_neighborhood": "d2ffff17"},
            after_all_writes=True,
        ),
        # 19. TableTransform
        TableTransform(
            table_id="menu.custom96.rows",
            action="migrate_ids",
            entries=({"row": 17, "old_id": 0xC41, "new_id": 0xFAD},),
            old_hex="410c0000",
            new_hex="ad0f0000",
        ),
        # 20. ResourceAppend
        ResourceAppend(
            region_name="cardwav.tail_payload",
            data_hex="cafebabe00000000",
            expected_base_length=81807709,
            pad_alignment=16,
        ),
    ]


def test_all_20_operations_roundtrip_and_canonical_kinds() -> None:
    ops = _all_20_operations()
    assert len(ops) == 20
    canonical_kinds = {op.kind for op in ops}
    assert len(canonical_kinds) == 20
    assert canonical_kinds == set(OperationKind)

    for op in ops:
        serialized = op.to_dict()
        restored = operation_from_dict(serialized)
        assert restored == op, f"round-trip mismatch for {type(op).__name__}"


def test_backwards_compatible_class_and_kind_aliases() -> None:
    assert ByteReplace is ByteWrite
    assert HookInstall is Hook
    assert DataReplace is DataReplacement
    assert StructureTransform is StructureFieldModification
    assert BranchRelocation is RelativeBranchModification
    assert IdentityUpdate is FirmwareIdentityModification
    assert CompositeOperation is CompositeModification

    assert OperationKind.BYTE_REPLACE is OperationKind.BYTE_WRITE
    assert OperationKind.HOOK_INSTALL is OperationKind.HOOK
    assert OperationKind.DATA_REPLACE is OperationKind.DATA_REPLACEMENT
    assert OperationKind.STRUCTURE_TRANSFORM is OperationKind.STRUCTURE_FIELD_MODIFICATION
    assert OperationKind.BRANCH_RELOCATION is OperationKind.RELATIVE_BRANCH_MODIFICATION
    assert OperationKind.IDENTITY_UPDATE is OperationKind.FIRMWARE_IDENTITY_MODIFICATION
    assert OperationKind.COMPOSITE_OPERATION is OperationKind.COMPOSITE_MODIFICATION

    # Legacy kind strings deserialize to canonical classes
    assert operation_from_dict({"kind": "ByteReplace", "old_hex": "aa", "new_hex": "bb"}) == ByteWrite(
        old_hex="aa", new_hex="bb"
    )
    assert isinstance(
        operation_from_dict(
            {"kind": "HookInstall", "hook_id": "h1", "mode": "PRE", "handler_name": "fn"}
        ),
        Hook,
    )
    assert isinstance(
        operation_from_dict(
            {
                "kind": "DataReplace",
                "payload_id": "m700",
                "size": 4,
                "old_sha256": "a" * 64,
                "new_sha256": "b" * 64,
                "header_offset": 16,
            }
        ),
        DataReplacement,
    )
    assert isinstance(
        operation_from_dict(
            {
                "kind": "StructureTransform",
                "structure_id": "s1",
                "field_name": "f1",
                "old_hex": "00000000",
                "new_hex": "01000000",
            }
        ),
        StructureFieldModification,
    )
    assert isinstance(
        operation_from_dict(
            {
                "kind": "BranchRelocation",
                "source_va": "0x4032E130",
                "old_target_va": "0x401A0040",
                "new_target_va": "0x40A32040",
                "branch_mnemonic": "b",
            }
        ),
        RelativeBranchModification,
    )
    assert isinstance(
        operation_from_dict(
            {"kind": "IdentityUpdate", "firmware_version": "05.01.p1", "stamp_build_id": True}
        ),
        FirmwareIdentityModification,
    )
    assert isinstance(
        operation_from_dict(
            {
                "kind": "CompositeOperation",
                "description": "atomic pair",
                "operations": [{"kind": "ByteReplace", "old_hex": "00", "new_hex": "01"}],
            }
        ),
        CompositeModification,
    )


def test_composite_validation_and_modification_extended_fields_roundtrip() -> None:
    with pytest.raises(ValueError, match="at least one sub-operation"):
        CompositeModification(composite_id="empty", operations=())

    with pytest.raises(ValueError, match="cannot supersede itself"):
        Modification(
            modification_id="mod:self",
            feature_id="f1",
            target=TargetSpec.from_file_offset(0x10, 4),
            operation=ByteWrite(old_hex="00000000", new_hex="11111111"),
            supersedes=("mod:self",),
        )

    prov = Provenance(
        source_project="z8-single-point-subject-detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        upstream_id="z8_single_point_subject_detection",
        source_revision="f1f6ac97fc7eff3b04bfbce72c23597a351f88f0",
        adapter_version="1.0.0",
        asset_hashes={"core_lite.bin": "e" * 64},
        license="GPL-3.0",
        analysis_references=("docs/analysis/conflicts-r32.md",),
        evidence_ids=("ev.static.spaf",),
        notes="offline symbolic placeholder",
    )
    mod = Modification(
        modification_id="mod:spaf.placeholder",
        feature_id="spaf.single_point_subject_detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        capability_ids=("spaf.single_point_subject_detection",),
        supersedes=("mod:spaf.raw_v0",),
        executable=False,
        allow_idempotent=True,
        preconditions=("boot.copy_end>=0x40C00000",),
        postconditions=("spaf.relocated",),
        resource_requests=({"namespace": "string_id", "resource_id": "spaf.title", "count": 1},),
        compatibility_requirements=("profile:nikon-z8-c3.11-fenestra-r32",),
        evidence=("ev.static.spaf",),
        after_all_writes=False,
        target=TargetSpec(
            method=LocatorMethod.INSTRUCTION_PATTERN.value,
            instruction_pattern=(("mov", "w0, #0"), ("ret", "")),
            search_range=(0x100, 0x200),
            expected_preimage_hex="00008052c0035fd6",
        ),
        operation=ByteWrite(old_hex="00008052c0035fd6", new_hex="1f2003d5c0035fd6"),
        provenance=prov,
        effects=SemanticEffects(reads=("af.state",), writes=("af.gate",)),
        invariants=SemanticInvariants(preserves=("settings.persistence",)),
    )

    rt = ResolvedTarget(
        symbol_id="spaf.gate",
        address_space=AddressSpace.FILE_OFFSET.value,
        offset=0x120,
        size=8,
        locator_method=LocatorMethod.INSTRUCTION_PATTERN.value,
        confidence=0.95,
        profile_id="nikon-z8-c3.11-fenestra-r32",
    )
    mod_resolved = mod.with_resolved_target(rt)
    assert mod_resolved.executable is False
    assert mod_resolved.allow_idempotent is True
    assert mod_resolved.supersedes == ("mod:spaf.raw_v0",)
    assert mod_resolved.resolved_target == rt

    restored = Modification.from_json(mod_resolved.to_json())
    assert restored == mod_resolved
    assert restored.provenance == prov


def test_unified_modification_registry_ordering_supersedes_and_base_included() -> None:
    def _mk(
        mid: str,
        feat: str,
        stype: ModificationSourceType,
        supersedes: tuple[str, ...] = (),
        caps: tuple[str, ...] = (),
        priority: int = 100,
    ) -> Modification:
        return Modification(
            modification_id=mid,
            feature_id=feat,
            source_type=stype,
            capability_ids=caps,
            supersedes=supersedes,
            priority=priority,
            target=TargetSpec(
                method=LocatorMethod.EXACT_ADDRESS.value,
                address=Address(AddressSpace.FILE_OFFSET.value, 0x100),
                size=4,
            ),
            operation=ByteWrite(old_hex="00000000", new_hex="11111111"),
        )

    m_up = _mk(
        "mod:spaf.core.orig",
        "spaf.single_point_subject_detection",
        ModificationSourceType.UPSTREAM_DERIVED,
        caps=("spaf.single_point_subject_detection",),
    )
    m_nat = _mk(
        "mod:native.identity",
        "native.identity",
        ModificationSourceType.MODFUSION_NATIVE,
        caps=("native.identity",),
    )
    m_int1 = _mk(
        "mod:int.spaf_reloc",
        "integration.spaf_relocation",
        ModificationSourceType.INTEGRATION_DERIVED,
        supersedes=("mod:spaf.core.orig",),
        caps=("spaf.single_point_subject_detection",),
    )
    m_int2 = _mk(
        "mod:int.text_chain_spaf",
        "integration.text_resolver_chain",
        ModificationSourceType.INTEGRATION_DERIVED,
        supersedes=("mod:int.spaf_reloc",),
    )

    base_fen = BaseIncludedRecord(
        record_id="base:fenestra.text_hook",
        source_project="fenestra-z8",
        owner_feature="fenestra.pure_el1",
        address_space=AddressSpace.MAIN_VA.value,
        offset_start=0x4032E130,
        offset_end=0x4032E134,
        symbol_id="nikon.text.resolver",
        capability_ids=("fenestra.pure_el1",),
        source_revision="c027a6b64e8c37a64be4e6976674aace52ad90f4",
    )
    base_nfp = BaseIncludedRecord(
        record_id="base:nfp.embedded_v051",
        source_project="NikonFirmwarePatch",
        owner_feature="fenestra.pure_el1",
        capability_ids=("nfp.video_recording", "nfp.log_colour"),
        source_revision="25fefa1e17f321ee285bea77b3c54427f9912e4b",
    )

    # Register in two opposite orders and verify identical deterministic iteration
    reg_a = UnifiedModificationRegistry()
    reg_a.register_many([m_int2, m_nat, m_int1, m_up])
    reg_a.register_base_included_many([base_nfp, base_fen])

    reg_b = UnifiedModificationRegistry()
    reg_b.register_many([m_up, m_int1, m_nat, m_int2])
    reg_b.register_base_included_many([base_fen, base_nfp])

    assert [m.modification_id for m in reg_a] == [m.modification_id for m in reg_b]
    assert [m.modification_id for m in reg_a.all_modifications()] == [
        "mod:spaf.core.orig",
        "mod:native.identity",
        "mod:int.spaf_reloc",
        "mod:int.text_chain_spaf",
    ]
    assert [m.modification_id for m in reg_a.active_modifications()] == [
        "mod:native.identity",
        "mod:int.text_chain_spaf",
    ]
    assert [m.modification_id for m in reg_a.superseded_modifications()] == [
        "mod:spaf.core.orig",
        "mod:int.spaf_reloc",
    ]
    assert reg_a.is_superseded("mod:spaf.core.orig") is True
    assert reg_a.superseded_by("mod:spaf.core.orig") == ("mod:int.spaf_reloc",)
    assert reg_a.supersedes_chain("mod:int.text_chain_spaf") == (
        "mod:int.spaf_reloc",
        "mod:spaf.core.orig",
    )
    assert reg_a.replacement_chain("mod:spaf.core.orig") == (
        "mod:int.spaf_reloc",
        "mod:int.text_chain_spaf",
    )
    assert [r.record_id for r in reg_a.base_included_records()] == [
        "base:fenestra.text_hook",
        "base:nfp.embedded_v051",
    ]
    assert BaseIncludedRecord.from_dict(base_fen.to_dict()) == base_fen

    # Reject duplicate modification ID
    with pytest.raises(RegistryError, match="duplicate modification_id"):
        reg_a.register(m_up)

    # Reject duplicate base_included ID
    with pytest.raises(RegistryError, match="duplicate base_included"):
        reg_a.register_base_included(base_fen)

    # Reject cyclic supersedes chains regardless of registration order
    cyc_reg = UnifiedModificationRegistry()
    cyc_reg.register(
        _mk("mod:a", "f", ModificationSourceType.INTEGRATION_DERIVED, supersedes=("mod:b",))
    )
    with pytest.raises(RegistryError, match="cyclic supersedes"):
        cyc_reg.register(
            _mk("mod:b", "f", ModificationSourceType.INTEGRATION_DERIVED, supersedes=("mod:a",))
        )
