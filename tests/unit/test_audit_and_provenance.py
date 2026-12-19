"""Comprehensive unit tests for AuditEngine, self-contained checks.py, ProvenanceGraph, and zero-z8aio purity."""

from __future__ import annotations

import ast
import struct
from pathlib import Path

import pytest

from framework.artifact.store import ArtifactRole, IntermediateArtifactRecord
from framework.audit import (
    AuditEngine,
    AuditError,
    AuditFinding,
    check_boot_copy_end,
    check_cwburst_integrity,
    check_extbank_integrity,
    check_models_applied,
    check_new_string_ids,
    check_pointer_and_ds_audit,
    check_ram_alias_census,
    decode_boot_copy_end,
)
from framework.capability.models import CapabilityResolution, CapabilityResolutionStatus
from framework.conflict.models import (
    ConflictCheckKind,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
)
from framework.conflict.resolver import ResolvedConflictOutcome
from framework.core.artifacts import (
    AddressSpace,
    ConflictClassification,
    EvidenceStatus,
    FirmwareArtifact,
    ModificationSourceType,
)
from framework.core.context import BuildConfig, BuildContext, OutputConfig
from framework.core.ids import sha256_bytes
from framework.engine import (
    PatchEngine,
    Write,
    encode_arm64_branch,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.knowledge.profile import ProfileRegistry
from framework.knowledge.structures import KnowledgeBase
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    ByteWrite,
    InstructionPatch,
)
from framework.modification.registry import UnifiedModificationRegistry
from framework.planner.build_plan import BuildPlan, PlannedStep, StepDisposition
from framework.provenance import ProvenanceGraph

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"
Z8_VA_BASE = 0x40160000
NOP_HEX = "1f2003d5"
RET_HEX = "c0035fd6"
MOV_X0_XZR = 0xAA1F03E0
LDR_W11_ARGS0 = 0xB940000B
FRAME_STOP_STOCK = 0xD28E0129  # movz x9, #0x7009
SEQ_END_ORIG = 0xD28E0288  # movz x8, #0x7014
NFP_COMMIT = "25fefa1e17f321ee285bea77b3c54427f9912e4b"
NFP_TOOLKIT_SHA = "e2b21f5e70f4dc03b5fa7e80f3c3f8a6e2b21f5e70f4dc03b5fa7e80f3c3f8a6"


def _load_z8_kb() -> KnowledgeBase:
    prof = ProfileRegistry(FIRMWARE_ROOT).get("nikon-z8-c3.11-fenestra-r32")
    return KnowledgeBase.load_for_profile(prof)


def _make_context_for_z8(tmp_path: Path, base_img: bytes) -> BuildContext:
    kb = _load_z8_kb()
    art = FirmwareArtifact.from_bytes(
        base_img,
        filename="synthetic.main",
        container_format="raw-main",
        profile_id=kb.profile.profile_id,
    )
    cfg = BuildConfig(
        firmware_input=tmp_path / "synthetic.main",
        profile=kb.profile.profile_id,
        output=OutputConfig(directory=tmp_path / "out"),
        repo_root=REPO_ROOT,
    )
    return BuildContext(
        firmware=art,
        profile=kb.profile,
        config=cfg,
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=base_img,
        stock_image=base_img,
    )


def _rt(off: int, size: int) -> ResolvedTarget:
    return ResolvedTarget(
        symbol_id=None,
        address_space=AddressSpace.FILE_OFFSET.value,
        offset=off,
        size=size,
        locator_method=LocatorMethod.EXACT_ADDRESS.value,
        confidence=1.0,
        profile_id="nikon-z8-c3.11-fenestra-r32",
    )


def _encode_copy_end_seq(value: int) -> bytes:
    """Encode real Nikon Z8 `movz x8` + 3x `movk x8` interleaved with x21 loads (8 words)."""
    lo0 = value & 0xFFFF
    lo1 = (value >> 16) & 0xFFFF
    lo2 = (value >> 32) & 0xFFFF
    lo3 = (value >> 48) & 0xFFFF
    words = [
        0xD2800008 | (lo0 << 5),  # movz x8, #lo0
        0xF2A00008 | (lo1 << 5),  # movk x8, #lo1, lsl #16
        0xD2800015,  # movz x21, #0 (interleaved, ignored)
        0xF2C00008 | (lo2 << 5),  # movk x8, #lo2, lsl #32
        0xF2A80415,  # movk x21, #0x4020, lsl #16 (interleaved, ignored)
        0xF2E00008 | (lo3 << 5),  # movk x8, #lo3, lsl #48
        0xD503201F,  # nop
        0xD503201F,  # nop
    ]
    return struct.pack("<8I", *words)


def _build_cwburst_kind_shim(shim_va: int, return_va: int) -> bytes:
    def _b_cond(cond: int, delta: int) -> int:
        return 0x54000000 | (((delta // 4) & 0x7FFFF) << 5) | cond

    words = [
        0xF1007D1F,  # cmp x8, #31
        _b_cond(0x8, 8 * 4),  # b.hi +9*4
        0xD2800029,  # mov x9, #1
        0x9AC82129,  # lsl x9, x9, x8
        0xD284080A,  # movz x10, #0x2040
        0xF2A0444A,  # movk x10, #0x222, lsl #16
        0xEA0A013F,  # tst x9, x10
        _b_cond(0x0, 2 * 4),  # b.eq +9*4
        0xD28000C8,  # mov x8, #6
        0xF100191F,  # cmp x8, #6
        encode_arm64_branch(shim_va + 10 * 4, return_va, link=False),
    ]
    return struct.pack("<11I", *words)


def _build_cwburst_seq_shim(shim_va: int, seq_end_next_va: int) -> bytes:
    def _cbz_w(rt: int, delta: int) -> int:
        return 0x34000000 | (((delta // 4) & 0x7FFFF) << 5) | rt

    def _cbnz_w(rt: int, delta: int) -> int:
        return 0x35000000 | (((delta // 4) & 0x7FFFF) << 5) | rt

    words = [
        0xD292B289,  # movz x9, #0x9594
        0xF2A09709,  # movk x9, #0x4b8, lsl #16
        0xF2C00149,  # movk x9, #0xa, lsl #32
        0xB85E812A,  # ldur w10, [x9, #-0x18]
        _cbz_w(10, 8 * 4),
        0xB9403D2A,  # ldr w10, [x9, #0x3c]
        _cbnz_w(10, 6 * 4),
        0x5280002A,  # mov w10, #1
        0xB9003D2A,  # str w10, [x9, #0x3c]
        0xB940012A,  # ldr w10, [x9]
        0x1100054A,  # add w10, w10, #1
        0xB900012A,  # str w10, [x9]
        SEQ_END_ORIG,  # movz x8, #0x7014
        encode_arm64_branch(shim_va + 13 * 4, seq_end_next_va, link=False),
    ]
    return struct.pack("<14I", *words)


# ---------------------------------------------------------------------------
# 1. AST Check: ZERO `z8aio` imports across Stage 8 Part B modules
# ---------------------------------------------------------------------------


def test_zero_z8aio_imports_and_no_hardcoded_z8_constants_in_stage8b_modules() -> None:
    target_dirs = (
        REPO_ROOT / "framework" / "engine",
        REPO_ROOT / "framework" / "audit",
        REPO_ROOT / "framework" / "provenance",
        REPO_ROOT / "framework" / "validation",
        REPO_ROOT / "framework" / "release",
    )
    py_files = sorted(p for d in target_dirs for p in d.rglob("*.py"))
    assert len(py_files) >= 14

    for py_path in py_files:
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

    # Zero hardcoded Z8 identity symbol names or 81_807_709 / Z_8_AIO_ in engine/audit/validation/release
    for rel in (
        "framework/engine/executor.py",
        "framework/engine/transaction.py",
        "framework/audit/engine.py",
        "framework/validation/engine.py",
        "framework/release/manifest.py",
    ):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for forbidden in (
            "identity.build_id",
            "identity.public_version",
            "identity.runtime",
            "identity.trailer",
            "81_807_709",
            "Z_8_AIO_",
            "select_tests_for_plan",
        ):
            assert forbidden not in text, f"forbidden hardcoded {forbidden!r} in {rel}"


# ---------------------------------------------------------------------------
# 2. AuditEngine: Undeclared writes & Strict Single-Writer (Cross & Intra-Feature)
# ---------------------------------------------------------------------------


def test_audit_engine_catches_undeclared_writes_and_unauthorized_multi_writers(
    tmp_path: Path,
) -> None:
    base = bytearray(0x2000)
    base[0x100:0x104] = bytes.fromhex(NOP_HEX)
    ctx = _make_context_for_z8(tmp_path, bytes(base))

    # 1. Undeclared write caught
    m1 = Modification("m.1", "feat.a", TargetSpec.from_file_offset(0x100, 4), ByteWrite(NOP_HEX, RET_HEX))
    plan1 = BuildPlan("p1", "a" * 64, ctx.profile.profile_id, ("feat.a",), (PlannedStep(0, m1, _rt(0x100, 4)),))
    tx1 = PatchEngine().execute(ctx, plan1)
    assert tx1.working_image is not None
    tx1.working_image[0x500] = 0xAA  # Secret undeclared mutation
    with pytest.raises(AuditError, match="undeclared modified bytes"):
        AuditEngine().verify(tx1, plan1, fail_on_error=True)

    # 2. Same-feature (intra-feature) overwrite WITHOUT policy MUST be caught!
    m2a = Modification("m.a1", "feat.a", TargetSpec.from_file_offset(0x100, 4), ByteWrite(NOP_HEX, RET_HEX))
    m2b = Modification("m.a2", "feat.a", TargetSpec.from_file_offset(0x100, 4), ByteWrite(RET_HEX, "e0031faa"))
    plan_intra = BuildPlan(
        "p.intra",
        "b" * 64,
        ctx.profile.profile_id,
        ("feat.a",),
        (PlannedStep(0, m2a, _rt(0x100, 4)), PlannedStep(1, m2b, _rt(0x100, 4))),
    )
    tx_intra = PatchEngine().execute(ctx, plan_intra)
    with pytest.raises(AuditError, match="Unsanctioned multi-writer bytes"):
        AuditEngine().verify(tx_intra, plan_intra, fail_on_error=True)

    # 3. Cross-feature overwrite with UNIMPLEMENTED resolution MUST STILL be caught!
    m3a = Modification("m.fa", "feat.a", TargetSpec.from_file_offset(0x100, 4), ByteWrite(NOP_HEX, RET_HEX))
    m3b = Modification("m.fb", "feat.b", TargetSpec.from_file_offset(0x100, 4), ByteWrite(RET_HEX, "e0031faa"))
    conflict = ConflictRecord(
        conflict_id="c.1",
        check_kind=ConflictCheckKind.HOOK_SITE_CONFLICT,
        classification=ConflictClassification.UNRESOLVED,
        modification_ids=("m.fa", "m.fb"),
        features=("feat.a", "feat.b"),
        offset_start=0x100,
        offset_end=0x104,
    )
    unimpl_res = ResolvedConflictOutcome(
        conflict=conflict,
        record=ConflictResolutionRecord(
            conflict_id="pol.unimpl",
            check_kind=ConflictCheckKind.HOOK_SITE_CONFLICT,
            classification=ConflictClassification.COMPOSABLE,
            participants=("feat.a", "feat.b"),
            strategy=ConflictStrategy.CHAIN,
            action="not implemented",
            review_status="approved",
            executor_implemented=False,
        ),
        classification=ConflictClassification.COMPOSABLE,
        strategy=ConflictStrategy.CHAIN,
        disposition="ORDERED_POST_PLACEMENT",
        action_taken="none",
    )
    plan_unimpl = BuildPlan(
        "p.unimpl",
        "c" * 64,
        ctx.profile.profile_id,
        ("feat.a", "feat.b"),
        (PlannedStep(0, m3a, _rt(0x100, 4)), PlannedStep(1, m3b, _rt(0x100, 4))),
        conflicts=(conflict,),
        resolutions=(unimpl_res,),
    )
    tx_unimpl = PatchEngine().execute(ctx, plan_unimpl)
    with pytest.raises(AuditError, match="Unsanctioned multi-writer bytes"):
        AuditEngine().verify(tx_unimpl, plan_unimpl, fail_on_error=True)

    # 4. Cross-feature overwrite WITH approved, executor_implemented COMPOSABLE resolution PASSES
    good_res = ResolvedConflictOutcome(
        conflict=conflict,
        record=ConflictResolutionRecord(
            conflict_id="pol.ok",
            check_kind=ConflictCheckKind.HOOK_SITE_CONFLICT,
            classification=ConflictClassification.COMPOSABLE,
            participants=("feat.a", "feat.b"),
            strategy=ConflictStrategy.CHAIN,
            action="chained hook",
            review_status="approved",
            executor_implemented=True,
        ),
        classification=ConflictClassification.COMPOSABLE,
        strategy=ConflictStrategy.CHAIN,
        disposition="ORDERED_POST_PLACEMENT",
        action_taken="chained",
    )
    plan_ok = BuildPlan(
        "p.ok",
        "d" * 64,
        ctx.profile.profile_id,
        ("feat.a", "feat.b"),
        (PlannedStep(0, m3a, _rt(0x100, 4)), PlannedStep(1, m3b, _rt(0x100, 4))),
        conflicts=(conflict,),
        resolutions=(good_res,),
    )
    tx_ok = PatchEngine().execute(ctx, plan_ok)
    rep_ok = AuditEngine().verify(tx_ok, plan_ok, fail_on_error=True)
    assert rep_ok.passed is True

    # 5. extra_findings with ERROR causes AuditEngine to fail
    with pytest.raises(AuditError, match="domain check failed"):
        AuditEngine().verify(
            tx_ok,
            plan_ok,
            extra_findings=(AuditFinding("custom-domain", "ERROR", "domain check failed"),),
            fail_on_error=True,
        )


# ---------------------------------------------------------------------------
# 3. All Legacy Build-Time Audits in `framework/audit/checks.py`
# ---------------------------------------------------------------------------


def test_check_boot_copy_end_decode_and_coverage() -> None:
    kb = _load_z8_kb()
    copy_va = 0x41184D8C
    copy_off = copy_va - Z8_VA_BASE
    img = bytearray(copy_off + 0x40)
    img[copy_off : copy_off + 32] = _encode_copy_end_seq(0x40C00000)

    assert decode_boot_copy_end(img, copy_va, Z8_VA_BASE) == 0x40C00000

    # PASS: unchanged copy end covering injected ranges
    ok = check_boot_copy_end(
        img, img, kb, [(0x40A32000, 0x40A382C0), (0x40BFFF00, 0x40C00000)]
    )
    assert all(f.severity == "PASS" for f in ok)

    # ERROR: injected range exceeds copy end
    over = check_boot_copy_end(img, img, kb, [(0x40A32000, 0x40C00004)])
    assert any(f.severity == "ERROR" and "exceed boot copy end" in f.message for f in over)

    # ERROR: overlay mutated boot copy end
    mutated = bytearray(img)
    mutated[copy_off : copy_off + 32] = _encode_copy_end_seq(0x408BF8F0)
    changed = check_boot_copy_end(img, mutated, kb, [(0x40A32000, 0x40A382C0)])
    assert any(f.severity == "ERROR" and "changed by overlay" in f.message for f in changed)


def test_check_new_string_ids_pass_and_all_failure_modes() -> None:
    kb = _load_z8_kb()
    table_off = 0x100
    img = bytearray(table_off + 0x2000)

    # PASS: golden SPAF 0xFAD (page 9, slot 75) + 21 Card-WAV IDs 0xFAE..0xFC2 (page 10)
    ok = check_new_string_ids(
        img,
        kb,
        spaf_id=0xFAD,
        cardwav_ids=range(0xFAE, 0xFC3),
        class_table_copy_offset=table_off,
        expected_cardwav_count=21,
    )
    assert all(f.severity == "PASS" for f in ok)

    # ERROR: polluted r32 class table zero-zone [0x1F40, 0x1F70)
    dirty = bytearray(img)
    dirty[table_off + 0x1F45] = 1
    bad_zz = check_new_string_ids(
        dirty, kb, spaf_id=0xFAD, cardwav_ids=range(0xFAE, 0xFC3), class_table_copy_offset=table_off
    )
    assert any(f.severity == "ERROR" and "zero-zone polluted" in f.message for f in bad_zz)

    # ERROR: old_spaf_id (3137 / 0xC41) collision with NFP reserved range
    bad_old = check_new_string_ids(
        img, kb, spaf_id=3137, cardwav_ids=range(0xFAE, 0xFC3), class_table_copy_offset=table_off
    )
    assert any(f.severity == "ERROR" and "3137" in f.message for f in bad_old)

    # ERROR: Card-WAV IDs on page < 10
    bad_page = check_new_string_ids(
        img, kb, spaf_id=0xFAD, cardwav_ids=range(0xCB6, 0xCB6 + 21), class_table_copy_offset=table_off
    )
    assert any(f.severity == "ERROR" and "page" in f.message for f in bad_page)

    # ERROR: residual 3137 word inside spaf_scan_ranges
    res_img = bytearray(img)
    struct.pack_into("<I", res_img, 0x20, 3137)
    bad_res = check_new_string_ids(
        res_img,
        kb,
        spaf_id=0xFAD,
        cardwav_ids=range(0xFAE, 0xFC3),
        class_table_copy_offset=table_off,
        spaf_scan_ranges=[(0x0, 0x80)],
    )
    assert any(f.severity == "ERROR" and "residual" in f.message for f in bad_res)


def test_check_extbank_integrity_pass_and_failures() -> None:
    kb = _load_z8_kb()
    ext_off = 0x4400B838 - Z8_VA_BASE
    photo_off = 0x44013788 - Z8_VA_BASE
    arena_va = 0x40A33000
    stub_off = (arena_va + 0x424) - Z8_VA_BASE

    stock = bytearray(photo_off + 0x40)
    stock[ext_off : ext_off + 24] = b"\x01" * 24
    stock[photo_off : photo_off + 24] = b"\x02" * 24

    final = bytearray(stock)
    struct.pack_into("<I", final, stub_off, MOV_X0_XZR)

    # PASS
    ok = check_extbank_integrity(stock, final, kb, arena_va=arena_va)
    assert all(f.severity == "PASS" for f in ok)

    # ERROR: DS entry hijacked
    hijacked = bytearray(final)
    hijacked[ext_off + 8] ^= 0xFF
    bad_ds = check_extbank_integrity(stock, hijacked, kb, arena_va=arena_va)
    assert any(f.severity == "ERROR" and "diverges from stock" in f.message for f in bad_ds)

    # ERROR: arena+0x424 still calls bl acquire instead of mov x0, xzr
    unpatched = bytearray(final)
    struct.pack_into("<I", unpatched, stub_off, 0x94000010)
    bad_stub = check_extbank_integrity(stock, unpatched, kb, arena_va=arena_va)
    assert any(f.severity == "ERROR" and "mov x0, xzr" in f.message for f in bad_stub)


def test_check_cwburst_integrity_pass_and_failures() -> None:
    kb = _load_z8_kb()
    gate1_va = 0x40A3A000
    gate2_va = 0x40A3A040
    kind_const_va = 0x40A3A048
    frame_stop_va = 0x40F9D00C
    seq_end_va = 0x40F9D06C
    shim_a_va = 0x40A38200
    shim_b_va = 0x40A38240
    shim_c_va = 0x40A38280

    img_len = (seq_end_va - Z8_VA_BASE) + 0x100
    stock = bytearray(img_len)
    struct.pack_into("<I", stock, frame_stop_va - Z8_VA_BASE, FRAME_STOP_STOCK)
    struct.pack_into("<I", stock, seq_end_va - Z8_VA_BASE, SEQ_END_ORIG)

    final = bytearray(stock)
    struct.pack_into("<I", final, gate1_va - Z8_VA_BASE, encode_arm64_branch(gate1_va, shim_a_va))
    struct.pack_into("<I", final, gate2_va - Z8_VA_BASE, encode_arm64_branch(gate2_va, shim_b_va))
    struct.pack_into("<I", final, kind_const_va - Z8_VA_BASE, LDR_W11_ARGS0)
    struct.pack_into("<I", final, frame_stop_va - Z8_VA_BASE, FRAME_STOP_STOCK)
    struct.pack_into("<I", final, seq_end_va - Z8_VA_BASE, encode_arm64_branch(seq_end_va, shim_c_va))
    shim_a = _build_cwburst_kind_shim(shim_a_va, gate1_va + 4)
    shim_b = _build_cwburst_kind_shim(shim_b_va, gate2_va + 4)
    shim_c = _build_cwburst_seq_shim(shim_c_va, seq_end_va + 4)
    final[shim_a_va - Z8_VA_BASE : shim_a_va - Z8_VA_BASE + len(shim_a)] = shim_a
    final[shim_b_va - Z8_VA_BASE : shim_b_va - Z8_VA_BASE + len(shim_b)] = shim_b
    final[shim_c_va - Z8_VA_BASE : shim_c_va - Z8_VA_BASE + len(shim_c)] = shim_c

    kwargs = {
        "shim_a_va": shim_a_va,
        "shim_b_va": shim_b_va,
        "shim_c_va": shim_c_va,
        "gate1_va": gate1_va,
        "gate2_va": gate2_va,
        "kind_const_va": kind_const_va,
        "frame_stop_va": frame_stop_va,
        "seq_end_va": seq_end_va,
    }
    ok = check_cwburst_integrity(stock, final, kb, **kwargs)
    assert all(f.severity == "PASS" for f in ok)

    # ERROR: frame_stop NOT reverted to stock
    bad_fs = bytearray(final)
    struct.pack_into("<I", bad_fs, frame_stop_va - Z8_VA_BASE, 0x14000001)
    res_fs = check_cwburst_integrity(stock, bad_fs, kb, **kwargs)
    assert any(f.severity == "ERROR" and "frame_stop" in f.message for f in res_fs)

    # ERROR: shim_a instruction corrupted
    bad_shim = bytearray(final)
    struct.pack_into("<I", bad_shim, shim_a_va - Z8_VA_BASE, 0xD503201F)  # nop instead of cmp
    res_shim = check_cwburst_integrity(stock, bad_shim, kb, **kwargs)
    assert any(f.severity == "ERROR" and "shim_a" in f.message for f in res_shim)


def test_check_models_applied_pass_skipped_and_hash_mismatch() -> None:
    payload = b"NEURAL_WEIGHTS_700"
    img = bytearray(0x200)
    img[0x40 : 0x40 + len(payload)] = payload

    w = Write(0x40, b"\x00" * len(payload), payload, "models.subject_detection", "pcnnp:700")
    expected = {
        "pcnnp:700": {
            "offset": 0x40,
            "size": len(payload),
            "sha256": sha256_bytes(payload),
            "owner": "models.subject_detection",
        }
    }

    ok = check_models_applied(img, [w], [], expected)
    assert all(f.severity == "PASS" for f in ok)

    # ERROR: skipped model write
    bad_skip = check_models_applied(img, [w], [w], expected)
    assert any(f.severity == "ERROR" and "was skipped" in f.message for f in bad_skip)

    # ERROR: corrupted payload byte
    bad_img = bytearray(img)
    bad_img[0x45] ^= 0xFF
    bad_hash = check_models_applied(bad_img, [w], [], expected)
    assert any(f.severity == "ERROR" and "SHA-256 mismatch" in f.message for f in bad_hash)


def test_check_ram_alias_census_rejects_own_code_and_detects_cross_refs() -> None:
    kb = _load_z8_kb()
    # Alias window in Z8 FKB: [0x4B13000, 0x4DC0000) -> RAM 0xA02808000
    ram_target = 0xA02808010  # corresponds to file offset 0x4B13010
    img = bytearray(0x400)
    img[0x100:0x108] = struct.pack("<Q", ram_target)

    w_writer = Write(0x4B13010, b"\x00" * 8, b"\x11" * 8, "fenestra", "init_cell")
    w_reader = Write(0x100, b"\x00" * 8, struct.pack("<Q", ram_target), "spaf", "ram_ref")

    # PASS when own code is outside alias window; records window_writes & cross_ref
    findings_ok, census = check_ram_alias_census(
        img, kb, [w_writer, w_reader], own_code_file_ranges=[(0x8D2000, 0x8D82C0)]
    )
    assert all(f.severity == "PASS" for f in findings_ok)
    assert census["window_bytes"]["fenestra"] == 8
    assert census["references"]["spaf"] == 1
    assert len(census["cross_refs"]) == 1
    assert census["cross_refs"][0]["owner"] == "spaf"
    assert census["cross_refs"][0]["writers"] == ["fenestra"]

    # ERROR when own code intersects alias window [0x4B13000, 0x4DC0000)
    findings_bad, _ = check_ram_alias_census(
        img, kb, [w_writer, w_reader], own_code_file_ranges=[(0x4B14000, 0x4B14040)]
    )
    assert any(f.severity == "ERROR" and "ram-alias-own-code" == f.check_id for f in findings_bad)


def test_check_pointer_and_ds_audit_detects_foreign_ds_collision_and_va_pointers() -> None:
    kb = _load_z8_kb()
    # Cross-layer VA pointer: layer_b holds VA pointing into layer_a's write range
    target_va = Z8_VA_BASE + 0x200
    w_a = Write(0x200, b"\x00" * 8, b"\xAA" * 8, "layer_a", "data")
    w_b = Write(0x300, b"\x00" * 8, struct.pack("<Q", target_va), "layer_b", "ptr")

    ok = check_pointer_and_ds_audit([w_a, w_b], kb)
    assert all(f.severity == "PASS" for f in ok)
    assert ok[0].details["pointer_hits_count"] == 1

    # Foreign layer referencing RAM inside [0xA03D49D04 - 0x20, 0xA03D49D24 + 0x20) -> ERROR
    w_bad_ds = Write(0x400, b"\x00" * 8, struct.pack("<Q", 0xA03D49D08), "foreign.layer", "ds_hit")
    bad = check_pointer_and_ds_audit([w_a, w_bad_ds], kb)
    assert any(f.severity == "ERROR" and f.check_id == "ds-neighborhood-audit" for f in bad)

    # SPAF own layer referencing 0xA03D49D08 is allowed
    w_spaf_ds = Write(
        0x400, b"\x00" * 8, struct.pack("<Q", 0xA03D49D08), "native.spaf_defaults", "own_ds"
    )
    ok_own = check_pointer_and_ds_audit([w_a, w_spaf_ds], kb)
    assert all(f.severity == "PASS" for f in ok_own)


# ---------------------------------------------------------------------------
# 4. ProvenanceGraph: supersedes chains & embedded NFP v0.5.1 lineage
# ---------------------------------------------------------------------------


def test_provenance_graph_supersedes_chains_and_embedded_nfp_v051_lineage(tmp_path: Path) -> None:
    base = bytearray(0x2000)
    base[0x100:0x104] = bytes.fromhex(NOP_HEX)
    ctx = _make_context_for_z8(tmp_path, bytes(base))

    # Original upstream SPAF modification (superseded by integration)
    orig_spaf_mod = Modification(
        modification_id="spaf.orig.hook_0",
        feature_id="spaf.single_point_subject_detection",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
        provenance=Provenance(
            source_project="z8-single-point-subject-detection",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            upstream_id="z8_single_point_subject_detection",
            source_revision="f1f6ac97fc7eff3b04bfbce72c23597a351f88f0",
            adapter_version="2.0.0",
            asset_hashes={"patches_lite_json": "11" * 32},
            license="GPL-3.0",
        ),
    )

    # Integration-derived modification superseding orig_spaf_mod
    integ_mod = Modification(
        modification_id="integration.spaf_relocation.hook_0",
        feature_id="integration.spaf_relocation",
        source_type=ModificationSourceType.INTEGRATION_DERIVED,
        supersedes=("spaf.orig.hook_0",),
        target=TargetSpec.from_file_offset(0x100, 4),
        operation=InstructionPatch(old_hex=NOP_HEX, new_hex=RET_HEX),
        provenance=Provenance(
            source_project="z8-modfusion",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            source_revision="0a82a20",
            adapter_version="2.0.0",
            license="AGPL-3.0-only",
        ),
    )

    # Embedded NFP modification skipped in plan
    nfp_mod = Modification(
        modification_id="nfp.video.001",
        feature_id="nfp.video_recording",
        source_type=ModificationSourceType.UPSTREAM_DERIVED,
        capability_ids=("nfp.video_recording",),
        target=TargetSpec.from_file_offset(0x200, 4),
        operation=ByteWrite(old_hex="00000000", new_hex="01000000"),
        provenance=Provenance(
            source_project="NikonFirmwarePatch",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            upstream_id="nikon_firmware_patch",
            source_revision=NFP_COMMIT,
            adapter_version="2.0.0",
            asset_hashes={"nikon_firmware_patch_v051_toolkit": NFP_TOOLKIT_SHA},
            license="GPL-3.0-only",
        ),
    )

    registry = UnifiedModificationRegistry()
    registry.register_many([orig_spaf_mod, integ_mod, nfp_mod])

    steps = (
        PlannedStep(
            0,
            orig_spaf_mod,
            _rt(0x100, 4),
            disposition=StepDisposition.SKIP_SUPERSEDED.value,
            superseded_by=("integration.spaf_relocation.hook_0",),
        ),
        PlannedStep(
            1,
            nfp_mod,
            _rt(0x200, 4),
            disposition=StepDisposition.SKIP_EMBEDDED.value,
        ),
        PlannedStep(2, integ_mod, _rt(0x100, 4), disposition=StepDisposition.APPLY.value),
    )
    plan = BuildPlan(
        plan_id="plan:prov",
        plan_sha256="e" * 64,
        profile_id=ctx.profile.profile_id,
        feature_order=(
            "spaf.single_point_subject_detection",
            "nfp.video_recording",
            "integration.spaf_relocation",
        ),
        steps=steps,
    )
    tx = PatchEngine().execute(ctx, plan)

    fenestra_art = IntermediateArtifactRecord(
        artifact_id="artifact:fenestra-r32-base",
        role=ArtifactRole.INTERMEDIATE_MAIN,
        profile_id="nikon-z8-c3.11-fenestra-r32",
        path=tmp_path / "fenestra_base.main",
        sha256="4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d",
        size=81_807_709,
        upstream_id="fenestra_z8",
        upstream_revision="c027a6b64e8c37a64be4e6976674aace52ad90f4",
        embedded_capabilities=("nfp.video_recording", "nfp.log_colour"),
        stage_id="fenestra_z8",
        verification_status=EvidenceStatus.VERIFIED,
    )

    embedded_caps = [
        CapabilityResolution(
            capability_id="nfp.video_recording",
            status=CapabilityResolutionStatus.SKIPPED_EMBEDDED,
            provider_id="nikon_firmware_patch",
            embedded_by_provider="fenestra_z8",
            original_upstream_id="nikon_firmware_patch",
            original_revision=NFP_COMMIT,
            embedded_upstream_id="fenestra_z8",
            embedded_revision="c027a6b64e8c37a64be4e6976674aace52ad90f4",
            embedded_in_artifact="artifact:fenestra-r32-base",
            equivalence_evidence=("nfp_v051_1323_site_zero_gap_audit",),
            verification_status=EvidenceStatus.VERIFIED,
        ),
        {
            "capability_id": "nfp.log_colour",
            "embedded_by": "fenestra_z8",
            "embedded_in_artifact": "artifact:fenestra-r32-base",
            "original_upstream_id": "nikon_firmware_patch",
            "original_revision": NFP_COMMIT,
            "asset_hashes": {"nikon_firmware_patch_v051_toolkit": NFP_TOOLKIT_SHA},
            "verification_status": "VERIFIED",
        },
    ]

    graph = ProvenanceGraph.build(
        plan,
        tx,
        registry=registry,
        intermediate_artifacts=(fenestra_art,),
        embedded_capabilities=embedded_caps,
    )

    # 1. Explicit `supersedes` edge from INTEGRATION_DERIVED -> superseded UPSTREAM_DERIVED
    assert any(
        e.src == "mod:integration.spaf_relocation.hook_0"
        and e.dst == "mod:spaf.orig.hook_0"
        and e.relation == "supersedes"
        for e in graph.edges
    )

    # 2. Explicit `embedded_capability` nodes & edges tracing back to nikon_firmware_patch@25fefa1e + toolkit SHA
    ecap_nodes = {n.node_id: n for n in graph.nodes if n.kind == "embedded_capability"}
    assert "ecap:nfp.video_recording" in ecap_nodes
    assert "ecap:nfp.log_colour" in ecap_nodes
    assert ecap_nodes["ecap:nfp.video_recording"].metadata["original_revision"] == NFP_COMMIT
    assert ecap_nodes["ecap:nfp.video_recording"].metadata["asset_hashes"]  # auto-loaded locked toolkit SHA!
    assert ecap_nodes["ecap:nfp.log_colour"].metadata["asset_hashes"]["nikon_firmware_patch_v051_toolkit"] == NFP_TOOLKIT_SHA
    assert any(
        e.src == "ecap:nfp.video_recording"
        and e.dst == "upstream:nikon_firmware_patch"
        and e.relation == "originates_from_upstream"
        for e in graph.edges
    )
    assert any(
        e.src == "artifact:artifact:fenestra-r32-base"
        and e.dst == "ecap:nfp.video_recording"
        and e.relation == "embeds_capability"
        for e in graph.edges
    )
    assert any(
        e.src == "mod:nfp.video.001"
        and e.dst == "ecap:nfp.video_recording"
        and e.relation == "satisfied_by_embedded"
        for e in graph.edges
    )

    # 3. `trace_offset(0x100)` returns full provenance chain: final write -> integration mod -> superseded upstream mod -> commit & asset hashes!
    hits = graph.trace_offset(0x100)
    assert len(hits) == 1
    hit = hits[0]
    assert hit["modification_id"] == "integration.spaf_relocation.hook_0"
    assert hit["source_type"] == "INTEGRATION_DERIVED"
    assert hit["supersedes"] == ["spaf.orig.hook_0"]
    assert len(hit["superseded_modifications"]) == 1
    sup = hit["superseded_modifications"][0]
    assert sup["modification_id"] == "spaf.orig.hook_0"
    assert sup["source_type"] == "UPSTREAM_DERIVED"
    assert sup["upstream_id"] == "z8_single_point_subject_detection"
    assert sup["source_revision"] == "f1f6ac97fc7eff3b04bfbce72c23597a351f88f0"
    assert sup["adapter_version"] == "2.0.0"
    assert sup["asset_hashes"] == {"patches_lite_json": "11" * 32}

    # Upstream lineage includes superseded upstream commit & asset hashes
    up_ids = {u["upstream_id"]: u for u in hit["upstream_lineage"]}
    assert "z8_single_point_subject_detection" in up_ids
    assert up_ids["z8_single_point_subject_detection"]["asset_hashes"] == {
        "patches_lite_json": "11" * 32
    }

    # JSON serialization works cleanly (modfusion-provenance/v2)
    payload = graph.to_dict()
    assert payload["schema"] == "modfusion-provenance/v2"
    assert len(payload["embedded_capabilities"]) == 2
    assert len(payload["intermediate_artifacts"]) == 1
