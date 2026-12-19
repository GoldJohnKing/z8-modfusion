"""Comprehensive unit tests for hardened Patch Engine, real V0-V3 Validation, and blocking Release Gates."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any

import pytest

from framework.audit.engine import AuditEngine, AuditFinding, AuditReport
from framework.conflict.models import (
    ConflictCheckKind,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
)
from framework.core.artifacts import (
    Address,
    AddressSpace,
    CompatibilityStatus,
    ConflictClassification,
    EvidenceStatus,
    FirmwareArtifact,
    LicenseStatus,
    VerificationScope,
)
from framework.core.context import (
    BuildConfig,
    BuildContext,
    OutputConfig,
    ValidationConfig,
)
from framework.core.ids import compute_build_id, sha256_bytes, sha256_file
from framework.engine import (
    BuildTransaction,
    ExecutionError,
    OperationExecutor,
    PatchEngine,
    PreimageError,
    encode_arm64_branch,
    encode_pub_ver_words,
    reencode_arm64_branch,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.knowledge.profile import AddressSpaceSpec, FirmwareProfile
from framework.knowledge.structures import KnowledgeBase, RegionDef, RegionPermissions
from framework.knowledge.symbols import SemanticSymbol, SymbolAddress, SymbolKind
from framework.modification.manifest import FeatureManifest, FeatureSource
from framework.modification.models import Modification, TargetSpec
from framework.modification.operations import (
    ByteWrite,
    CodeInjection,
    CodeRelocation,
    CompositeModification,
    ConditionalModification,
    DataReplacement,
    FirmwareIdentityModification,
    FunctionReplacement,
    FunctionWrapper,
    Hook,
    HookChain,
    HookDispatcher,
    InstructionPatch,
    RelativeBranchModification,
    ResourceAppend,
    ResourceReferenceModification,
    ResourceReplacement,
    StructureFieldModification,
    TableTransform,
    Trampoline,
)
from framework.planner.build_plan import BuildPlan, PlannedStep, StepDisposition
from framework.release.gates import ReleaseGateError, ReleaseGateEvaluator
from framework.release.manifest import ReleaseManager
from framework.resources.registry import Allocation, ResourceKind
from framework.upstream.integrity import UpstreamCheckResult, UpstreamIntegrityReport
from framework.validation import (
    ValidationEngine,
    ValidationError,
    ValidationLevel,
    ValidationReport,
    ValidationResult,
    qemu_runner,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
RELEASE_GATES_YAML = REPO_ROOT / "policies" / "release-gates.yaml"
TEST_VA_BASE = 0x40160000
NOP_HEX = "1f2003d5"  # nop
RET_HEX = "c0035fd6"  # ret
MOV_X0_XZR_HEX = "e0031faa"  # mov x0, xzr


def _make_synthetic_env(
    tmp_path: Path,
    *,
    image_size: int = 0x4000,
    gate_profile: str = "release",
    allow_unverified_release: bool = False,
    dry_run: bool = False,
    custom_identity_layout: dict[str, Any] | None = None,
    pin_profile_hashes: bool = True,
    stock_bytes: bytes | None = None,
    base_bytes: bytes | None = None,
) -> tuple[BuildContext, bytes]:
    raw = bytearray(base_bytes if base_bytes is not None else (b"\x00" * image_size))
    # Place recognizable non-zero words at known test offsets when default image
    if base_bytes is None:
        raw[0x100:0x104] = bytes.fromhex(NOP_HEX)
        raw[0x120:0x124] = bytes.fromhex(NOP_HEX)
        raw[0x140:0x144] = bytes.fromhex(NOP_HEX)
        raw[0x160:0x164] = bytes.fromhex(NOP_HEX)
        raw[0x180:0x188] = struct.pack("<Q", 0x1000)
        raw[0x200:0x210] = b"STOCK_DATA_01234"
        raw[0x240:0x244] = struct.pack("<I", 0xC41)  # word32 string id
        # cmp w0, #0xc41 -> 0x7131041f
        raw[0x248:0x24C] = struct.pack("<I", 0x7100001F | (0xC41 << 10))
        # CRC16 guard word at 0x300
        raw[0x300:0x304] = bytes.fromhex("d2ffff17")
        # pub_ver at 0x310 (12 B), runtime at 0x320 (9 B), trailer at 0x330 (9 B), build_id at 0x340 (4 B)
        raw[0x310:0x31C] = encode_pub_ver_words("03.11")
        raw[0x320:0x329] = b"03.11.b0\x00"
        raw[0x330:0x339] = b"03.11.b0\x00"
        raw[0x340:0x344] = struct.pack("<I", 0x01020304)
        # Tail banner at end (13 bytes: 'Ver.03.11.b0\0')
        raw[-13:] = b"Ver.03.11.b0\x00"

    base_img = bytes(raw)
    base_sha = sha256_bytes(base_img)
    stock_img = stock_bytes if stock_bytes is not None else base_img

    id_layout = (
        custom_identity_layout
        if custom_identity_layout is not None
        else {
            "symbols": {
                "crc16_neighborhood": "custom.crc_guard",
                "public_version": "custom.pub_ver",
                "runtime": "custom.runtime_str",
                "trailer": "custom.trailer_str",
                "build_id": "custom.build_id_word",
            },
            "build_id_flag": 0x02000000,
            "tail_banner_len": 13,
            "tail_banner_prefix": "Ver.",
            "package_prefix": "TEST_FW_",
        }
    )

    profile = FirmwareProfile(
        schema="modfusion-firmware/v1",
        profile_id="test-synthetic-profile",
        vendor="TestVendor",
        device="TestCam",
        architecture="aarch64",
        main_sha256=base_sha if pin_profile_hashes else None,
        main_size=len(base_img) if pin_profile_hashes else None,
        stock_main_sha256=sha256_bytes(stock_img) if pin_profile_hashes else None,
        stock_main_size=len(stock_img) if pin_profile_hashes else None,
        address_spaces={
            AddressSpace.FILE_OFFSET.value: AddressSpaceSpec(
                id=AddressSpace.FILE_OFFSET.value, type="file_offset", base=0
            ),
            AddressSpace.MAIN_VA.value: AddressSpaceSpec(
                id=AddressSpace.MAIN_VA.value, type="virtual_address", base=TEST_VA_BASE
            ),
        },
        identity_layout=id_layout,
        capabilities=frozenset({"aarch64", "arm64"}),
    )

    kb = KnowledgeBase(profile)
    syms_cfg = id_layout.get("symbols") or {}
    sym_defs = [
        (syms_cfg.get("crc16_neighborhood", "custom.crc_guard"), 0x300, 4, "d2ffff17"),
        (syms_cfg.get("public_version", "custom.pub_ver"), 0x310, 12, None),
        (syms_cfg.get("runtime", "custom.runtime_str"), 0x320, 9, None),
        (syms_cfg.get("trailer", "custom.trailer_str"), 0x330, 9, None),
        (syms_cfg.get("build_id", "custom.build_id_word"), 0x340, 4, None),
    ]
    for sym_id, off, sz, exp_hex in sym_defs:
        if not sym_id:
            continue
        kb.symbols.register(
            SemanticSymbol(
                symbol_id=sym_id,
                kind=SymbolKind.GLOBAL_VARIABLE,
                description=f"synthetic {sym_id}",
                addresses={
                    profile.profile_id: SymbolAddress(
                        profile_id=profile.profile_id,
                        address=Address(AddressSpace.MAIN_VA.value, TEST_VA_BASE + off),
                        size=sz,
                        expected_bytes_hex=exp_hex,
                        evidence_status=EvidenceStatus.VERIFIED,
                        verification_scope=VerificationScope.STATIC_ANALYSIS,
                    )
                },
                evidence_status=EvidenceStatus.VERIFIED,
            )
        )
    kb.regions["zero.cave"] = RegionDef(
        region_id="zero.cave",
        address_space=AddressSpace.MAIN_VA.value,
        start=TEST_VA_BASE + 0x1000,
        end=TEST_VA_BASE + 0x2000,
        state="AVAILABLE",
        permissions=RegionPermissions(read=True, write=True, execute=True),
        reserved=False,
    )

    fw_art = FirmwareArtifact.from_bytes(
        base_img,
        filename="base.main",
        container_format="raw-main",
        profile_id=profile.profile_id,
    )
    out_dir = tmp_path / "out"
    cfg = BuildConfig(
        firmware_input=tmp_path / "base.main",
        profile=profile.profile_id,
        validation=ValidationConfig(profile=gate_profile),
        output=OutputConfig(
            directory=out_dir,
            include_report=True,
            allow_unverified_release=allow_unverified_release,
            firmware_version="05.01.p1",
        ),
        dry_run=dry_run,
        repo_root=tmp_path,
    )
    ctx = BuildContext(
        firmware=fw_art,
        profile=profile,
        config=cfg,
        knowledge=kb,
        repo_root=tmp_path,
        base_image=base_img,
        stock_image=stock_img,
    )
    return ctx, base_img


def _rt(off: int, size: int) -> ResolvedTarget:
    return ResolvedTarget(
        symbol_id=None,
        address_space=AddressSpace.FILE_OFFSET.value,
        offset=off,
        size=size,
        locator_method=LocatorMethod.EXACT_ADDRESS.value,
        confidence=1.0,
        profile_id="test-synthetic-profile",
    )


def _alloc(rid: str, va: int, size: int, mod_id: str) -> Allocation:
    return Allocation(
        allocation_id=f"alloc:{rid}",
        resource_id=rid,
        kind=ResourceKind.CODE_CAVE,
        owner_feature="test.feat",
        modification_id=mod_id,
        address_space=AddressSpace.MAIN_VA.value,
        start=va,
        end=va + size,
    )


def _make_plan(
    steps: list[PlannedStep],
    *,
    conflicts: tuple[ConflictRecord, ...] = (),
    resolutions: tuple[Any, ...] = (),
    allocations: tuple[Allocation, ...] = (),
    feature_order: tuple[str, ...] | None = None,
) -> BuildPlan:
    fids = feature_order or tuple(dict.fromkeys(s.modification.feature_id for s in steps))
    return BuildPlan(
        plan_id="plan:test001",
        plan_sha256="a" * 64,
        profile_id="test-synthetic-profile",
        feature_order=fids,
        steps=tuple(steps),
        conflicts=conflicts,
        resolutions=resolutions,
        allocations=allocations,
        allocation_map_sha256="b" * 64,
    )


def _make_manifest(
    feature_id: str,
    *,
    license_name: str = "GPL-3.0-only",
    redist: LicenseStatus = LicenseStatus.REDISTRIBUTABLE_WITH_CONDITIONS,
) -> FeatureManifest:
    return FeatureManifest(
        schema="modfusion-feature/v1",
        feature_id=feature_id,
        name=feature_id,
        version="1.0.0",
        category="test",
        source=FeatureSource(
            repository="https://example.invalid/repo",
            revision="deadbeef" * 5,
            license=license_name,
            redistribution_status=redist,
        ),
    )


# ---------------------------------------------------------------------------
# 1. Linker: reencode_arm64_branch
# ---------------------------------------------------------------------------


def test_reencode_arm64_branch_b_bl_and_range_validation() -> None:
    b_word = encode_arm64_branch(0x40160000, 0x40160100, link=False)
    bl_word = encode_arm64_branch(0x40160000, 0x40160100, link=True)

    re_b = reencode_arm64_branch(b_word, 0x40200000, 0x40200400)
    assert (re_b & 0xFC000000) == 0x14000000
    assert re_b == encode_arm64_branch(0x40200000, 0x40200400, link=False)

    re_bl = reencode_arm64_branch(bl_word, 0x40200000, 0x401FF000)
    assert (re_bl & 0xFC000000) == 0x94000000
    assert re_bl == encode_arm64_branch(0x40200000, 0x401FF000, link=True)

    # Non-b/bl opcode rejected
    with pytest.raises(ValueError, match="unsupported ARM64 branch word"):
        reencode_arm64_branch(0xD503201F, 0x40200000, 0x40200100)

    # Misaligned pc/target rejected
    with pytest.raises(ValueError, match="4-byte aligned"):
        reencode_arm64_branch(b_word, 0x40200002, 0x40200100)

    # Strict +/-128 MiB boundaries
    assert reencode_arm64_branch(b_word, 0x40000000, 0x40000000 + (1 << 27) - 4)
    assert reencode_arm64_branch(b_word, 0x48000000, 0x48000000 - (1 << 27))
    with pytest.raises(ValueError, match="128 MiB"):
        reencode_arm64_branch(b_word, 0x40000000, 0x40000000 + (1 << 27))
    with pytest.raises(ValueError, match="128 MiB"):
        reencode_arm64_branch(b_word, 0x48000000, 0x48000000 - (1 << 27) - 4)


# ---------------------------------------------------------------------------
# 2. All 5 Preimage Bypass Fixes & executable=False Refusal
# ---------------------------------------------------------------------------


def test_executor_refuses_non_executable_placeholder_modification(tmp_path: Path) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    mod = Modification(
        modification_id="offline.placeholder.001",
        feature_id="test.feat",
        executable=False,
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    step = PlannedStep(order=0, modification=mod, resolved_target=_rt(0x100, 4))
    working = bytearray(base_img)

    with pytest.raises(ExecutionError, match="refusing to execute non-executable placeholder"):
        OperationExecutor().execute_step(step, working, ctx)
    assert bytes(working) == base_img

    plan = _make_plan([step])
    with pytest.raises(ExecutionError, match="refusing to execute non-executable placeholder"):
        PatchEngine().execute(ctx, plan)


def test_bypass_1_strict_apply_replace_and_guarded_idempotency(tmp_path: Path) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    working = bytearray(base_img)
    working[0x100:0x104] = bytes.fromhex(RET_HEX)  # Already equals new_bytes!

    # Default allow_idempotent=False MUST reject cur == new_bytes when cur != old_bytes
    mod_strict = Modification(
        modification_id="m.strict",
        feature_id="test.feat",
        allow_idempotent=False,
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=ByteWrite(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    step_strict = PlannedStep(order=0, modification=mod_strict, resolved_target=_rt(0x100, 4))
    with pytest.raises(PreimageError, match="preimage mismatch"):
        OperationExecutor().execute_step(step_strict, working, ctx)

    # allow_idempotent=True succeeds when baseline matches old_bytes (base_img has NOP at 0x100)
    mod_idem = Modification(
        modification_id="m.idem",
        feature_id="test.feat",
        allow_idempotent=True,
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=ByteWrite(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    step_idem = PlannedStep(order=0, modification=mod_idem, resolved_target=_rt(0x100, 4))
    applied, idem = OperationExecutor().execute_step(step_idem, working, ctx)
    assert applied == []
    assert len(idem) == 1

    # allow_idempotent=True STILL FAILS when baseline matches NEITHER old_bytes nor new_bytes
    bad_base = bytearray(base_img)
    bad_base[0x100:0x104] = bytes.fromhex(MOV_X0_XZR_HEX)
    ctx_bad, _ = _make_synthetic_env(tmp_path, base_bytes=bytes(bad_base))
    with pytest.raises(PreimageError, match="idempotent baseline mismatch"):
        OperationExecutor().execute_step(step_idem, working, ctx_bad)


def test_bypass_2_hooks_require_old_instruction_hex_and_verify_preimage(tmp_path: Path) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    ex = OperationExecutor()

    # Empty old_instruction_hex MUST fail closed on Hook, HookChain, HookDispatcher, FunctionWrapper
    ops_missing_pre = [
        Hook(
            hook_id="h1",
            mode="PRE",
            handler_name="fn",
            trampoline_code_hex=RET_HEX,
            old_instruction_hex="",
        ),
        HookChain(
            hook_id="hc1",
            chain_order=("a", "b"),
            shim_code_hex=RET_HEX,
            old_instruction_hex="",
        ),
        HookDispatcher(
            hook_id="hd1",
            dispatcher_code_hex=RET_HEX,
            old_instruction_hex="",
        ),
        FunctionWrapper(
            symbol_id="custom.pub_ver",
            wrapper_code_hex=RET_HEX,
            old_instruction_hex="",
        ),
    ]
    for idx, op in enumerate(ops_missing_pre):
        mod = Modification(
            modification_id=f"m.hook.empty.{idx}",
            feature_id="test.feat",
            target=TargetSpec.from_file_offset(0x100, 4),
            operation=op,
        )
        step = PlannedStep(
            order=idx,
            modification=mod,
            resolved_target=_rt(0x100, 4),
            allocation=_alloc(f"slot.{idx}", TEST_VA_BASE + 0x1000 + idx * 0x40, 0x40, mod.modification_id),
        )
        working = bytearray(base_img)
        with pytest.raises(ExecutionError, match="old_instruction_hex"):
            ex.execute_step(step, working, ctx)
        assert bytes(working) == base_img  # zero mutation

    # Wrong old_instruction_hex rolls back trampoline write cleanly
    bad_hook = Modification(
        modification_id="m.hook.bad_pre",
        feature_id="test.feat",
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=Hook(
            hook_id="h_bad",
            mode="PRE",
            handler_name="fn",
            trampoline_code_hex=RET_HEX,
            old_instruction_hex=MOV_X0_XZR_HEX,  # live bytes are NOP_HEX!
        ),
    )
    working = bytearray(base_img)
    with pytest.raises(PreimageError, match="preimage mismatch"):
        ex.execute_step(
            PlannedStep(
                order=0,
                modification=bad_hook,
                resolved_target=_rt(0x100, 4),
                allocation=_alloc("tramp.0", TEST_VA_BASE + 0x1000, 0x40, bad_hook.modification_id),
            ),
            working,
            ctx,
        )
    assert bytes(working) == base_img  # trampoline rollback verified

    # Valid Hook, HookChain, HookDispatcher, FunctionWrapper succeed
    valid_cases = [
        (
            0x100,
            0x1000,
            Hook(
                hook_id="h_ok",
                mode="PRE",
                handler_name="fn",
                trampoline_code_hex=RET_HEX,
                old_instruction_hex=NOP_HEX,
            ),
        ),
        (
            0x120,
            0x1040,
            HookChain(
                hook_id="hc_ok",
                chain_order=("a", "b"),
                shim_code_hex=RET_HEX,
                old_instruction_hex=NOP_HEX,
            ),
        ),
        (
            0x140,
            0x1080,
            HookDispatcher(
                hook_id="hd_ok",
                dispatcher_code_hex=RET_HEX,
                old_instruction_hex=NOP_HEX,
            ),
        ),
        (
            0x160,
            0x10C0,
            FunctionWrapper(
                symbol_id="custom.pub_ver",
                wrapper_code_hex=RET_HEX,
                old_instruction_hex=NOP_HEX,
            ),
        ),
    ]
    working = bytearray(base_img)
    for idx, (off, slot_off, op) in enumerate(valid_cases):
        mod = Modification(
            modification_id=f"m.hook.ok.{idx}",
            feature_id="test.feat",
            target=TargetSpec.from_file_offset(off, 4),
            operation=op,
        )
        applied, idem = ex.execute_step(
            PlannedStep(
                order=idx,
                modification=mod,
                resolved_target=_rt(off, 4),
                allocation=_alloc(f"ok.{idx}", TEST_VA_BASE + slot_off, 0x40, mod.modification_id),
            ),
            working,
            ctx,
        )
        assert len(applied) == 2
        assert idem == []
        assert working[slot_off : slot_off + 4] == bytes.fromhex(RET_HEX)
        expected_br = struct.pack("<I", encode_arm64_branch(TEST_VA_BASE + off, TEST_VA_BASE + slot_off))
        assert working[off : off + 4] == expected_br


def test_bypass_3_data_and_resource_replacement_strict_preimages_and_payload_path(
    tmp_path: Path,
) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    ex = OperationExecutor()
    old_data = b"STOCK_DATA_01234"
    new_data = b"NEW___DATA_56789"
    old_sha = sha256_bytes(old_data)
    new_sha = sha256_bytes(new_data)

    payload_file = tmp_path / "payload.bin"
    payload_file.write_bytes(b"HDR!" + new_data + b"TAIL")

    # 1. Both old_hex and old_sha256 empty -> ExecutionError (DataReplacement & ResourceReplacement)
    for op in (
        DataReplacement(new_hex=new_data.hex(), payload_length=len(new_data)),
        ResourceReplacement(resource_id="res.0", new_hex=new_data.hex(), payload_length=len(new_data)),
    ):
        mod = Modification(
            modification_id=f"m.no_pre.{op.kind.value}",
            feature_id="test.feat",
            target=TargetSpec.from_file_offset(0x200, len(new_data)),
            operation=op,
        )
        with pytest.raises(ExecutionError, match="requires non-empty old_hex or old_sha256"):
            ex.execute_step(PlannedStep(0, mod, _rt(0x200, len(new_data))), bytearray(base_img), ctx)

    # 2. Both provided, old_sha256 wrong -> PreimageError (BOTH verified!)
    mod_bad_both = Modification(
        modification_id="m.bad_both",
        feature_id="test.feat",
        target=TargetSpec.from_file_offset(0x200, len(new_data)),
        operation=DataReplacement(
            old_hex=old_data.hex(),
            old_sha256="f" * 64,
            new_hex=new_data.hex(),
            payload_length=len(new_data),
        ),
    )
    with pytest.raises(PreimageError, match="old_sha256"):
        ex.execute_step(
            PlannedStep(0, mod_bad_both, _rt(0x200, len(new_data))), bytearray(base_img), ctx
        )

    # 3. Load from payload_path with payload_offset + payload_length + old_sha256 + new_sha256
    for op in (
        DataReplacement(
            old_sha256=old_sha,
            new_sha256=new_sha,
            payload_path=str(payload_file),
            payload_offset=4,
            payload_length=len(new_data),
            payload_id="test-model",
        ),
        ResourceReplacement(
            resource_id="res.logo",
            old_hex=old_data.hex(),
            old_sha256=old_sha,
            new_sha256=new_sha,
            payload_path=str(payload_file),
            payload_offset=4,
            payload_length=len(new_data),
        ),
    ):
        working = bytearray(base_img)
        mod = Modification(
            modification_id=f"m.ok.{op.kind.value}",
            feature_id="test.feat",
            target=TargetSpec.from_file_offset(0x200, len(new_data)),
            operation=op,
        )
        applied, _ = ex.execute_step(PlannedStep(0, mod, _rt(0x200, len(new_data))), working, ctx)
        assert len(applied) == 1
        assert bytes(working[0x200 : 0x200 + len(new_data)]) == new_data


def test_bypass_4_structure_field_add_delta_and_restore_stock(tmp_path: Path) -> None:
    stock = bytearray(0x4000)
    stock[0x180:0x188] = struct.pack("<Q", 0x2000)
    base = bytearray(stock)
    base[0x180:0x188] = struct.pack("<Q", 0x9999)  # Diverged from stock
    ctx, base_img = _make_synthetic_env(
        tmp_path, stock_bytes=bytes(stock), base_bytes=bytes(base)
    )
    ex = OperationExecutor()

    # add_delta WITHOUT old_hex or expected_old_int MUST fail closed
    mod_no_pre = Modification(
        modification_id="m.struct.no_pre",
        feature_id="test.feat",
        target=TargetSpec.from_file_offset(0x180, 8),
        operation=StructureFieldModification(
            structure_id="boot.hdr",
            field_name="bss_size",
            transform_action="add_delta",
            delta=0x2000,
        ),
    )
    with pytest.raises(ExecutionError, match="requires old_hex or expected_old_int"):
        ex.execute_step(PlannedStep(0, mod_no_pre, _rt(0x180, 8)), bytearray(base_img), ctx)

    # add_delta with WRONG expected_old_int -> PreimageError
    mod_wrong_pre = Modification(
        modification_id="m.struct.wrong_pre",
        feature_id="test.feat",
        target=TargetSpec.from_file_offset(0x180, 8),
        operation=StructureFieldModification(
            structure_id="boot.hdr",
            field_name="bss_size",
            transform_action="add_delta",
            delta=0x2000,
            expected_old_int=0x1111,
        ),
    )
    with pytest.raises(PreimageError, match="preimage mismatch"):
        ex.execute_step(PlannedStep(0, mod_wrong_pre, _rt(0x180, 8)), bytearray(base_img), ctx)

    # add_delta with matching expected_old_int -> succeeds
    working = bytearray(base_img)
    mod_delta = Modification(
        modification_id="m.struct.delta_ok",
        feature_id="test.feat",
        target=TargetSpec.from_file_offset(0x180, 8),
        operation=StructureFieldModification(
            structure_id="boot.hdr",
            field_name="bss_size",
            transform_action="add_delta",
            delta=0x100,
            expected_old_int=0x9999,
        ),
    )
    ex.execute_step(PlannedStep(0, mod_delta, _rt(0x180, 8)), working, ctx)
    assert struct.unpack_from("<Q", working, 0x180)[0] == 0x9A99

    # restore_stock cleanly restores bytes from context.stock_image
    mod_restore = Modification(
        modification_id="m.struct.restore",
        feature_id="test.feat",
        target=TargetSpec.from_file_offset(0x180, 8),
        operation=StructureFieldModification(
            structure_id="boot.hdr",
            field_name="bss_size",
            transform_action="restore_stock",
            expected_old_int=0x9A99,
        ),
    )
    ex.execute_step(PlannedStep(0, mod_restore, _rt(0x180, 8)), working, ctx)
    assert struct.unpack_from("<Q", working, 0x180)[0] == 0x2000


def test_bypass_5_identity_uses_fkb_layout_strict_preimages_and_computes_build_id_last(
    tmp_path: Path,
) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    ex = OperationExecutor()

    # Drifted CRC16 neighborhood MUST fail closed with zero mutations
    drifted = bytearray(base_img)
    drifted[0x300:0x304] = b"\x00\x00\x00\x00"
    mod_id = Modification(
        modification_id="m.identity",
        feature_id="native.identity",
        target=TargetSpec.from_file_offset(0x340, 4),
        operation=FirmwareIdentityModification(
            firmware_version="05.01.p1",
            expected_preimages={"runtime": (b"03.11.b0\x00").hex()},
        ),
    )
    with pytest.raises(PreimageError, match="CRC16 neighborhood drifted"):
        ex.execute_step(PlannedStep(0, mod_id, _rt(0x340, 4)), drifted, ctx)
    assert drifted[0x310:0x31C] == base_img[0x310:0x31C]

    # Wrong expected_preimages MUST fail closed before mutating anything
    mod_bad_pre = Modification(
        modification_id="m.identity.bad_pre",
        feature_id="native.identity",
        target=TargetSpec.from_file_offset(0x340, 4),
        operation=FirmwareIdentityModification(
            firmware_version="05.01.p1",
            expected_preimages={"tail_banner": (b"Ver.99.99.xx\x00").hex()},
        ),
    )
    working_bad = bytearray(base_img)
    with pytest.raises(PreimageError, match="tail_banner"):
        ex.execute_step(PlannedStep(0, mod_bad_pre, _rt(0x340, 4)), working_bad, ctx)
    assert bytes(working_bad) == base_img

    # Missing FKB symbol MUST fail closed (never silently skip)
    ctx_missing, _ = _make_synthetic_env(
        tmp_path,
        custom_identity_layout={
            "symbols": {
                "crc16_neighborhood": "custom.crc_guard",
                "public_version": "custom.pub_ver",
                "runtime": "custom.runtime_str",
                "trailer": "custom.trailer_str",
                # build_id intentionally omitted
            },
            "build_id_flag": 0x02000000,
            "tail_banner_len": 13,
            "tail_banner_prefix": "Ver.",
        },
    )
    with pytest.raises(ExecutionError, match="missing required role 'build_id'"):
        ex.execute_step(PlannedStep(0, mod_id, _rt(0x340, 4)), bytearray(base_img), ctx_missing)

    # Full valid execution via custom FKB symbol names & custom build_id_flag 0x02000000
    plan = _make_plan([PlannedStep(0, mod_id, _rt(0x340, 4))])
    tx = PatchEngine().execute(ctx, plan)
    final = tx.finalize_bytes()
    assert final[0x310:0x31C] == encode_pub_ver_words("05.01")
    assert final[0x320:0x329] == b"05.01.p1\x00"
    assert final[0x330:0x339] == b"05.01.p1\x00"
    assert final[-13:] == b"Ver.05.01.p1\x00"
    expected_bid = compute_build_id(final, build_id_offset=0x340, flag=0x02000000)
    assert tx.extract_build_id() == expected_bid
    assert struct.unpack_from("<I", final, 0x340)[0] == expected_bid


def test_remaining_operation_kinds_and_skip_dispositions(tmp_path: Path) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    ex = OperationExecutor()
    working = bytearray(base_img)

    # Trampoline, CodeInjection, FunctionReplacement, ResourceReferenceModification (word32 & imm12),
    # RelativeBranchModification, CodeRelocation, CompositeModification (with rollback),
    # ConditionalModification (False & True), TableTransform, ResourceAppend
    steps = [
        PlannedStep(
            0,
            Modification(
                "m.tramp",
                "test.feat",
                TargetSpec.from_main_va(TEST_VA_BASE + 0x1000, 4),
                Trampoline(resource_id="t0", code_hex=RET_HEX, allocated_va=TEST_VA_BASE + 0x1000),
            ),
            None,
            allocation=_alloc("t0", TEST_VA_BASE + 0x1000, 16, "m.tramp"),
        ),
        PlannedStep(
            1,
            Modification(
                "m.codeinj",
                "test.feat",
                TargetSpec.from_main_va(TEST_VA_BASE + 0x1040, 4),
                CodeInjection(resource_id="c0", code_hex=RET_HEX),
            ),
            None,
            allocation=_alloc("c0", TEST_VA_BASE + 0x1040, 16, "m.codeinj"),
        ),
        PlannedStep(
            2,
            Modification(
                "m.fnrep",
                "test.feat",
                TargetSpec.from_file_offset(0x100, 4),
                FunctionReplacement(symbol_id="fn.0", old_hex=NOP_HEX, new_hex=RET_HEX),
            ),
            _rt(0x100, 4),
        ),
        PlannedStep(
            3,
            Modification(
                "m.ref.w32",
                "test.feat",
                TargetSpec.from_file_offset(0x240, 4),
                ResourceReferenceModification(
                    resource_id="str.spaf", old_id=0xC41, new_id=0xFAD, encoding_kind="word32"
                ),
            ),
            _rt(0x240, 4),
        ),
        PlannedStep(
            4,
            Modification(
                "m.ref.imm12",
                "test.feat",
                TargetSpec.from_file_offset(0x248, 4),
                ResourceReferenceModification(
                    resource_id="str.spaf",
                    old_id=0xC41,
                    new_id=0xFAD,
                    old_hex=struct.pack("<I", 0x7100001F | (0xC41 << 10)).hex(),
                    encoding_kind="cmp-imm12",
                ),
            ),
            _rt(0x248, 4),
        ),
        PlannedStep(
            5,
            Modification(
                "m.branch",
                "test.feat",
                TargetSpec.from_file_offset(0x120, 4),
                RelativeBranchModification(
                    old_target_va=TEST_VA_BASE + 0x1000,
                    new_target_va=TEST_VA_BASE + 0x1040,
                    old_hex=NOP_HEX,
                    instruction_kind="b",
                    source_va=TEST_VA_BASE + 0x120,
                ),
            ),
            _rt(0x120, 4),
        ),
        PlannedStep(
            6,
            Modification(
                "m.reloc",
                "test.feat",
                TargetSpec.from_main_va(TEST_VA_BASE + 0x1080, 4),
                CodeRelocation(
                    unit_name="unit.a",
                    old_base_va=TEST_VA_BASE + 0x400,
                    new_base_va=TEST_VA_BASE + 0x1080,
                    code_hex=RET_HEX,
                ),
            ),
            None,
            allocation=_alloc("u0", TEST_VA_BASE + 0x1080, 16, "m.reloc"),
        ),
        PlannedStep(
            7,
            Modification(
                "m.cond.false",
                "test.feat",
                TargetSpec.from_file_offset(0x140, 4),
                ConditionalModification(
                    condition_expr="flag == 1",
                    condition_met=False,
                    inner_operation=ByteWrite(old_hex=NOP_HEX, new_hex=RET_HEX),
                ),
            ),
            _rt(0x140, 4),
        ),
        PlannedStep(
            8,
            Modification(
                "m.cond.true",
                "test.feat",
                TargetSpec.from_file_offset(0x140, 4),
                ConditionalModification(
                    condition_expr="flag == 0",
                    condition_met=True,
                    inner_operation=ByteWrite(old_hex=NOP_HEX, new_hex=RET_HEX),
                ),
            ),
            _rt(0x140, 4),
        ),
        PlannedStep(
            9,
            Modification(
                "m.table",
                "test.feat",
                TargetSpec.from_file_offset(0x160, 4),
                TableTransform(table_id="tbl.0", action="replace_entries", old_hex=NOP_HEX, new_hex=RET_HEX),
            ),
            _rt(0x160, 4),
        ),
        PlannedStep(
            10,
            Modification(
                "m.append",
                "test.feat",
                TargetSpec.from_file_offset(len(base_img), 8, allow_append=True),
                ResourceAppend(
                    region_name="extra.tail",
                    data_hex=b"APPENDED".hex(),
                    expected_base_length=len(base_img),
                    pad_alignment=16,
                ),
            ),
            None,
        ),
        PlannedStep(
            11,
            Modification(
                "m.skipped.super",
                "test.feat",
                TargetSpec.from_file_offset(0x100, 4),
                ByteWrite(old_hex="00000000", new_hex="11111111"),
            ),
            _rt(0x100, 4),
            disposition=StepDisposition.SKIP_SUPERSEDED.value,
        ),
        PlannedStep(
            12,
            Modification(
                "m.skipped.base",
                "test.feat",
                TargetSpec.from_file_offset(0x100, 4),
                ByteWrite(old_hex="00000000", new_hex="22222222"),
            ),
            _rt(0x100, 4),
            disposition=StepDisposition.APPLIED_IN_BASE.value,
        ),
    ]

    tx = PatchEngine().execute(ctx, _make_plan(steps))
    out = tx.finalize_bytes()
    assert struct.unpack_from("<I", out, 0x240)[0] == 0xFAD
    assert ((struct.unpack_from("<I", out, 0x248)[0] >> 10) & 0xFFF) == 0xFAD
    assert out[0x140:0x144] == bytes.fromhex(RET_HEX)
    assert out[0x160:0x164] == bytes.fromhex(RET_HEX)
    assert out[len(base_img) : len(base_img) + 8] == b"APPENDED"
    assert len(tx.skipped_steps) == 2

    # CompositeModification atomically rolls back if 2nd sub-op fails
    comp_mod = Modification(
        "m.comp.rollback",
        "test.feat",
        TargetSpec.from_file_offset(0x100, 4),
        CompositeModification(
            composite_id="c1",
            operations=(
                ByteWrite(old_hex=NOP_HEX, new_hex=RET_HEX),
                ByteWrite(old_hex="deadbeef", new_hex=MOV_X0_XZR_HEX),  # fails preimage!
            ),
        ),
    )
    working = bytearray(base_img)
    with pytest.raises(PreimageError):
        ex.execute_step(PlannedStep(0, comp_mod, _rt(0x100, 4)), working, ctx)
    assert bytes(working) == base_img


# ---------------------------------------------------------------------------
# 3. BuildTransaction.commit(): Atomic staging & preserving unrelated files
# ---------------------------------------------------------------------------


def test_transaction_commit_preserves_unrelated_files_and_cleans_staging_on_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, _ = _make_synthetic_env(tmp_path)
    mod = Modification(
        "m.ok",
        "test.feat",
        TargetSpec.from_file_offset(0x100, 4),
        InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    plan = _make_plan([PlannedStep(0, mod, _rt(0x100, 4))])
    tx = PatchEngine().execute(ctx, plan)

    out_dir = tmp_path / "out"
    out_dir.mkdir(parents=True)
    unrelated_file = out_dir / "keep-me.txt"
    unrelated_file.write_text("user notes must survive", encoding="utf-8")
    unrelated_sub = out_dir / "subdir" / "nested.bin"
    unrelated_sub.parent.mkdir()
    unrelated_sub.write_bytes(b"nested-ok")

    committed = tx.commit(
        out_dir,
        extra_files={"report.json": b'{"ok": true}\n'},
        filename="main.main",
    )
    assert tx.committed is True
    assert committed["main.main"].is_file()
    assert committed["report.json"].read_bytes() == b'{"ok": true}\n'
    # Pre-existing unrelated files survive untouched!
    assert unrelated_file.read_text(encoding="utf-8") == "user notes must survive"
    assert unrelated_sub.read_bytes() == b"nested-ok"
    # Staging directory cleaned up
    assert list(tmp_path.glob(".modfusion-staging-*")) == []

    # Failure during commit cleans up staging, discards tx, and preserves existing files
    tx2 = PatchEngine().execute(ctx, plan)
    import framework.engine.transaction as tx_mod

    def _boom(_src: Path, _dst: Path) -> None:
        raise OSError("simulated atomic replace failure")

    monkeypatch.setattr(tx_mod.os, "replace", _boom)
    with pytest.raises(OSError, match="simulated atomic replace failure"):
        tx2.commit(out_dir, filename="main.main")
    assert tx2.discarded is True
    assert tx2.working_image is None
    assert list(tmp_path.glob(".modfusion-staging-*")) == []
    assert unrelated_file.read_text(encoding="utf-8") == "user notes must survive"


# ---------------------------------------------------------------------------
# 4. Real V0-V5 Validation Engine
# ---------------------------------------------------------------------------


def test_real_v0_rejects_wrong_input_hash_and_dirty_upstream(tmp_path: Path) -> None:
    ctx, base_img = _make_synthetic_env(tmp_path)
    mod = Modification(
        "m.v0",
        "test.feat",
        TargetSpec.from_file_offset(0x100, 4),
        InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    plan = _make_plan([PlannedStep(0, mod, _rt(0x100, 4))])
    tx = PatchEngine().execute(ctx, plan)

    # 1. Valid V0-V2 pass; V3/V4/V5 NOT_TESTED -> overall_status == PARTIALLY_VERIFIED (NEVER VERIFIED!)
    rep_ok = ValidationEngine().verify(tx, plan, fail_on_error=True)
    assert rep_ok.passed is True
    assert rep_ok.overall_status == EvidenceStatus.PARTIALLY_VERIFIED
    assert rep_ok.level_summary["v0"] == EvidenceStatus.VERIFIED.value
    assert rep_ok.level_summary["v1"] == EvidenceStatus.VERIFIED.value
    assert rep_ok.level_summary["v2"] == EvidenceStatus.VERIFIED.value
    assert rep_ok.level_summary["v3"] == EvidenceStatus.NOT_TESTED.value
    assert rep_ok.level_summary["v4"] == EvidenceStatus.NOT_TESTED.value
    assert rep_ok.level_summary["v5"] == EvidenceStatus.NOT_TESTED.value
    v5_res = next(r for r in rep_ok.results if r.level == ValidationLevel.V5)
    assert v5_res.status == EvidenceStatus.NOT_TESTED
    assert v5_res.passed is False
    assert v5_res.scope == VerificationScope.DEVICE_NOT_TESTED
    assert "prohibited" in v5_res.message

    # Verify ValidationResult.passed invariant across ALL EvidenceStatus values
    for st in EvidenceStatus:
        vr = ValidationResult(
            test_id=f"chk.{st.value}",
            level=ValidationLevel.V2,
            status=st,
            message="test",
        )
        assert vr.passed is (st == EvidenceStatus.VERIFIED)

    # 2. Wrong base image hash (mismatch against profile.main_sha256) -> V0 INVALID
    tampered_base = bytearray(base_img)
    tampered_base[0x50] ^= 0xFF
    tx_bad_hash = BuildTransaction(base_image=bytes(tampered_base), plan=plan, context=ctx)
    with pytest.raises(ValidationError, match="v0.input_and_profile_hash"):
        ValidationEngine().verify(tx_bad_hash, plan, fail_on_error=True)
    rep_bad_hash = ValidationEngine().verify(tx_bad_hash, plan, fail_on_error=False)
    assert rep_bad_hash.overall_status == EvidenceStatus.INVALID
    assert rep_bad_hash.level_summary["v0"] == EvidenceStatus.INVALID.value

    # 3. Dirty upstream report -> V0 INVALID
    dirty_upstream = UpstreamIntegrityReport(
        passed=False,
        upstream_results={
            "fenestra_z8": UpstreamCheckResult(
                target_id="fenestra_z8",
                target_kind="upstream",
                status=EvidenceStatus.INVALID,
                passed=False,
                reason="dirty worktree (M foo.c)",
            )
        },
        asset_results={},
        failures=("upstream:fenestra_z8: dirty worktree (M foo.c)",),
    )
    with pytest.raises(ValidationError, match="v0.upstream_integrity"):
        ValidationEngine().verify(tx, plan, upstream_report=dirty_upstream, fail_on_error=True)

    # 4. V3 run_qemu_smoke=True records real QEMU probe statuses honestly (including BLOCKED)
    fake_main = tmp_path / "final.main"
    fake_main.write_bytes(tx.finalize_bytes())
    orig_suite = qemu_runner.run_v3_automated_suite
    try:
        qemu_runner.run_v3_automated_suite = lambda *_a, **_kw: [  # type: ignore[assignment]
            qemu_runner.QemuProbeResult("QEMU-S1", EvidenceStatus.VERIFIED, True, "boot ok"),
            qemu_runner.QemuProbeResult("QEMU-S2", EvidenceStatus.BLOCKED, False, "missing qemu"),
        ]
        rep_v3 = ValidationEngine().verify(
            tx, plan, run_qemu_smoke=True, main_path=fake_main, fail_on_error=False
        )
        assert rep_v3.level_summary["v3"] == EvidenceStatus.BLOCKED.value
        assert rep_v3.overall_status == EvidenceStatus.BLOCKED
        assert rep_v3.passed is False
    finally:
        qemu_runner.run_v3_automated_suite = orig_suite  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# 5. Blocking ReleaseManager & ReleaseGateEvaluator
# ---------------------------------------------------------------------------


def test_release_gate_evaluator_requires_explicit_policy() -> None:
    with pytest.raises(ReleaseGateError, match="explicit policy"):
        ReleaseGateEvaluator({})
    with pytest.raises(ReleaseGateError, match="not found"):
        ReleaseGateEvaluator.from_yaml_file(Path("/nonexistent/release-gates.yaml"))


def test_release_manager_blocks_all_failing_gates_with_zero_files_written(tmp_path: Path) -> None:
    evaluator = ReleaseGateEvaluator.from_yaml_file(RELEASE_GATES_YAML)
    mod = Modification(
        "m.id",
        "feat.clean",
        TargetSpec.from_file_offset(0x100, 4),
        InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    step = PlannedStep(0, mod, _rt(0x100, 4))
    clean_manifests = {"feat.clean": _make_manifest("feat.clean")}
    restricted_manifests = {
        "feat.clean": _make_manifest(
            "feat.clean",
            license_name="NO-LICENSE-PROPRIETARY-DERIVED",
            redist=LicenseStatus.PERMISSION_REQUIRED,
        )
    }

    def _run_case(
        case_name: str,
        *,
        gate_profile: str = "release",
        allow_unverified: bool = False,
        audit_ok: bool = True,
        val_report_override: ValidationReport | None = None,
        conflicts: tuple[ConflictRecord, ...] = (),
        compat: CompatibilityStatus | None = CompatibilityStatus.PARTIALLY_VERIFIED,
        manifests: dict[str, FeatureManifest] | None = None,
    ) -> Path:
        case_dir = tmp_path / case_name
        case_dir.mkdir(parents=True)
        ctx, _ = _make_synthetic_env(
            case_dir,
            gate_profile=gate_profile,
            allow_unverified_release=allow_unverified,
        )
        plan = _make_plan([step], conflicts=conflicts)
        tx = PatchEngine().execute(ctx, plan)
        audit_rep = (
            AuditEngine().verify(tx, plan, fail_on_error=False)
            if audit_ok
            else AuditReport(
                schema="modfusion-audit/v1",
                plan_id=plan.plan_id,
                profile_id=ctx.profile.profile_id,
                passed=False,
                findings=(AuditFinding("undeclared-writes", "ERROR", "injected failure"),),
                modified_bytes_count=4,
                declared_writes_count=1,
            )
        )
        val_rep = (
            val_report_override
            if val_report_override is not None
            else ValidationEngine().verify(tx, plan, fail_on_error=False)
        )
        mgr = ReleaseManager(gate_evaluator=evaluator)
        with pytest.raises(ReleaseGateError):
            mgr.create(
                context=ctx,
                transaction=tx,
                plan=plan,
                audit_report=audit_rep,
                validation_report=val_rep,
                feature_manifests=manifests or clean_manifests,
                compatibility_status=compat,
            )
        assert tx.discarded is True
        out_dir = ctx.config.output.directory
        assert not out_dir.exists() or list(out_dir.iterdir()) == []
        return out_dir

    # (a) Audit fails
    _run_case("audit_fail", audit_ok=False)

    # (b) V0/V1/V2 fails (INVALID)
    bad_val = ValidationReport(
        schema="modfusion-validation/v2",
        profile_id="test-synthetic-profile",
        build_id=None,
        feature_combination=("feat.clean",),
        level_summary={
            "v0": EvidenceStatus.VERIFIED.value,
            "v1": EvidenceStatus.INVALID.value,
            "v2": EvidenceStatus.VERIFIED.value,
            "v3": EvidenceStatus.NOT_TESTED.value,
            "v4": EvidenceStatus.NOT_TESTED.value,
            "v5": EvidenceStatus.NOT_TESTED.value,
        },
        results=(
            ValidationResult("v1.bad", ValidationLevel.V1, EvidenceStatus.INVALID, "corrupt"),
        ),
        passed=False,
        overall_status=EvidenceStatus.INVALID,
    )
    _run_case("v1_fail", val_report_override=bad_val)

    # (c) Unresolved conflict present
    unresolved = ConflictRecord(
        conflict_id="c.unres.1",
        check_kind=ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
        classification=ConflictClassification.UNRESOLVED,
        modification_ids=("m.id", "m.other"),
        features=("feat.clean", "feat.other"),
        offset_start=0x100,
        offset_end=0x104,
        reason="unadjudicated byte overlap",
    )
    _run_case("unresolved_conflict", conflicts=(unresolved,))

    # (d) Compatibility is INCOMPATIBLE
    _run_case("incompatible", compat=CompatibilityStatus.INCOMPATIBLE)

    # (e) release profile with PERMISSION_REQUIRED models
    _run_case("release_restricted_models", gate_profile="release", manifests=restricted_manifests)

    # (f) release profile with allow_unverified_release=True is FORBIDDEN
    _run_case("release_unverified_override_forbidden", gate_profile="release", allow_unverified=True)


def test_release_manager_honest_status_never_verified_when_v4_v5_not_tested_and_dev_vs_release(
    tmp_path: Path,
) -> None:
    evaluator = ReleaseGateEvaluator.from_yaml_file(RELEASE_GATES_YAML)
    mod_patch = Modification(
        "m.patch",
        "feat.models",
        TargetSpec.from_file_offset(0x100, 4),
        InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    mod_id = Modification(
        "m.identity",
        "native.identity",
        TargetSpec.from_file_offset(0x340, 4),
        FirmwareIdentityModification(firmware_version="05.01.p1"),
    )
    steps = [
        PlannedStep(0, mod_patch, _rt(0x100, 4)),
        PlannedStep(1, mod_id, _rt(0x340, 4)),
    ]
    plan = _make_plan(steps)

    # 1. dev profile allows PERMISSION_REQUIRED models with honest RESTRICTED / INTERNAL_ONLY / PARTIALLY_VERIFIED
    dev_dir = tmp_path / "dev_run"
    dev_dir.mkdir()
    ctx_dev, _ = _make_synthetic_env(dev_dir, gate_profile="dev")
    tx_dev = PatchEngine().execute(ctx_dev, plan)
    audit_dev = AuditEngine().verify(tx_dev, plan, fail_on_error=True)
    val_dev = ValidationEngine().verify(tx_dev, plan, fail_on_error=True)
    dev_manifests = {
        "feat.models": _make_manifest(
            "feat.models",
            license_name="NO-LICENSE-PROPRIETARY-DERIVED",
            redist=LicenseStatus.PERMISSION_REQUIRED,
        ),
        "native.identity": _make_manifest(
            "native.identity",
            license_name="AGPL-3.0-only",
            redist=LicenseStatus.REDISTRIBUTABLE_WITH_CONDITIONS,
        ),
    }
    res_dev = ReleaseManager(gate_evaluator=evaluator).create(
        context=ctx_dev,
        transaction=tx_dev,
        plan=plan,
        audit_report=audit_dev,
        validation_report=val_dev,
        feature_manifests=dev_manifests,
        compatibility_status=CompatibilityStatus.PARTIALLY_VERIFIED,
        deterministic_timestamp="2026-12-18T00:00:00Z",
    )
    assert res_dev.manifest is not None
    assert res_dev.manifest.schema == "modfusion-build/v2"
    assert res_dev.manifest.status == EvidenceStatus.PARTIALLY_VERIFIED.value
    assert res_dev.manifest.status != EvidenceStatus.VERIFIED.value
    assert res_dev.manifest.gate.license_status == "RESTRICTED"
    assert res_dev.manifest.gate.redistribution_status == "INTERNAL_ONLY"
    assert res_dev.manifest.gate.release_allowed is True

    # On-disk build-manifest.json matches schema & SHA-256 of main.main
    manifest_json = json.loads(res_dev.artifacts["build_manifest_json"].read_text(encoding="utf-8"))
    assert manifest_json["schema"] == "modfusion-build/v2"
    assert manifest_json["build"]["status"] == "PARTIALLY_VERIFIED"
    assert manifest_json["validation"]["levels"]["v4"] == "NOT_TESTED"
    assert manifest_json["validation"]["levels"]["v5"] == "NOT_TESTED"
    assert sha256_file(res_dev.artifacts["main"]) == manifest_json["output"]["main_sha256"]

    # 2. release profile succeeds for clean redistributable features and STILL never claims VERIFIED
    rel_dir = tmp_path / "rel_run"
    rel_dir.mkdir()
    ctx_rel, _ = _make_synthetic_env(rel_dir, gate_profile="release")
    tx_rel = PatchEngine().execute(ctx_rel, plan)
    audit_rel = AuditEngine().verify(tx_rel, plan, fail_on_error=True)
    val_rel = ValidationEngine().verify(tx_rel, plan, fail_on_error=True)
    clean_manifests = {
        "feat.models": _make_manifest("feat.models"),
        "native.identity": _make_manifest("native.identity"),
    }
    res_rel = ReleaseManager(gate_evaluator=evaluator).create(
        context=ctx_rel,
        transaction=tx_rel,
        plan=plan,
        audit_report=audit_rel,
        validation_report=val_rel,
        feature_manifests=clean_manifests,
        compatibility_status=CompatibilityStatus.PARTIALLY_VERIFIED,
        deterministic_timestamp="2026-12-18T00:00:00Z",
    )
    assert res_rel.manifest is not None
    assert res_rel.manifest.status == EvidenceStatus.PARTIALLY_VERIFIED.value
    assert res_rel.manifest.gate.license_status == "CLEAR"
    assert res_rel.manifest.gate.redistribution_status == "ALLOWED"
    assert res_rel.manifest.gate.validation_status == "PARTIAL"
    assert res_rel.manifest.gate.release_allowed is True

    # 3. dev profile with allow_unverified_release=True permits NOT_TESTED compatibility honestly
    dev_ov_dir = tmp_path / "dev_override"
    dev_ov_dir.mkdir()
    ctx_ov, _ = _make_synthetic_env(
        dev_ov_dir, gate_profile="dev", allow_unverified_release=True, dry_run=True
    )
    tx_ov = PatchEngine().execute(ctx_ov, plan, dry_run=True)
    audit_ov = AuditEngine().verify(tx_ov, plan, fail_on_error=True)
    val_ov = ValidationEngine().verify(tx_ov, plan, fail_on_error=True)
    res_ov = ReleaseManager(gate_evaluator=evaluator).create(
        context=ctx_ov,
        transaction=tx_ov,
        plan=plan,
        audit_report=audit_ov,
        validation_report=val_ov,
        feature_manifests=clean_manifests,
        compatibility_status=CompatibilityStatus.NOT_TESTED,
    )
    assert res_ov.manifest is not None
    assert res_ov.manifest.status == "DRY_RUN_PARTIALLY_VERIFIED"
    assert res_ov.manifest.gate.compatibility_status == "NOT_TESTED"
    assert res_ov.manifest.gate.allow_unverified_override_used is True


def test_release_gate_rejects_unimplemented_or_unapproved_conflict_resolution(tmp_path: Path) -> None:
    from framework.conflict.resolver import ResolvedConflictOutcome

    evaluator = ReleaseGateEvaluator.from_yaml_file(RELEASE_GATES_YAML)
    ctx, _ = _make_synthetic_env(tmp_path, gate_profile="dev")
    mod = Modification(
        "m.a",
        "feat.a",
        TargetSpec.from_file_offset(0x100, 4),
        InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
    )
    conflict = ConflictRecord(
        conflict_id="c.r3",
        check_kind=ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY,
        classification=ConflictClassification.UNRESOLVED,
        modification_ids=("m.a", "m.b"),
        features=("feat.a", "feat.b"),
        offset_start=0x100,
        offset_end=0x104,
        reason="unimplemented R3",
    )
    bad_rec = ConflictResolutionRecord(
        conflict_id="pol.r3",
        check_kind=ConflictCheckKind.STRUCTURE_FIELD_INCOMPATIBILITY,
        classification=ConflictClassification.COMPOSABLE,
        participants=("feat.a", "feat.b"),
        strategy=ConflictStrategy.COMPOSE,
        action="r3 unimplemented",
        executor_implemented=False,
    )
    outcome = ResolvedConflictOutcome(
        conflict=conflict,
        record=bad_rec,
        classification=ConflictClassification.COMPOSABLE,
        strategy=ConflictStrategy.COMPOSE,
        disposition="INTEGRATION_COMPOSER",
        action_taken="unimplemented",
    )
    plan = _make_plan(
        [PlannedStep(0, mod, _rt(0x100, 4))],
        conflicts=(conflict,),
        resolutions=(outcome,),
    )
    tx = PatchEngine().execute(ctx, plan)
    audit = AuditEngine().verify(tx, plan, fail_on_error=True)
    val = ValidationEngine().verify(tx, plan, fail_on_error=True)
    gate = evaluator.evaluate(
        gate_profile="dev",
        plan=plan,
        audit_report=audit,
        validation_report=val,
        feature_manifests={"feat.a": _make_manifest("feat.a")},
    )
    assert gate.release_allowed is False
    assert any("not approved/implemented" in r for r in gate.blocking_reasons)
