"""Unit tests for Stage 2: Core vocabularies, BuildConfig/Context, FKB, and TargetLocator."""

from __future__ import annotations

import inspect
import struct
from pathlib import Path

import pytest
import yaml

import framework.knowledge as knowledge_pkg
from framework.core import (
    Address,
    AddressSpace,
    BuildConfig,
    BuildContext,
    CompatibilityStatus,
    ConflictClassification,
    EvidenceRecord,
    EvidenceStatus,
    FirmwareArtifact,
    LicenseStatus,
    ModificationSourceType,
    OutputConfig,
    ReleaseConfig,
    UpstreamSelection,
    ValidationConfig,
    VerificationScope,
    compute_build_id,
    sha256_bytes,
)
from framework.knowledge import (
    KnowledgeBase,
    LocatorError,
    LocatorMethod,
    ProfileIdentificationError,
    ProfileRegistry,
    SemanticSymbol,
    SymbolAddress,
    SymbolKind,
    TargetLocator,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIRMWARE_ROOT = REPO_ROOT / "firmware"


# ---------------------------------------------------------------------------
# 1. Canonical Master Prompt Vocabularies & Core Models
# ---------------------------------------------------------------------------


def test_canonical_vocabularies_exact_members() -> None:
    assert [e.value for e in EvidenceStatus] == [
        "VERIFIED",
        "PARTIALLY_VERIFIED",
        "INFERRED",
        "UNKNOWN",
        "UNSUPPORTED",
        "BLOCKED",
        "NOT_TESTED",
        "INVALID",
    ]
    assert [e.value for e in VerificationScope] == [
        "STATIC_ANALYSIS",
        "BINARY_DIFF",
        "OFFLINE_BUILD",
        "EMULATOR",
        "QEMU",
        "HISTORICAL_DEVICE",
        "DEVICE_NOT_TESTED",
    ]
    assert [e.value for e in CompatibilityStatus] == [
        "VERIFIED",
        "PARTIALLY_VERIFIED",
        "INCOMPATIBLE",
        "UNSUPPORTED",
        "BLOCKED",
        "NOT_TESTED",
    ]
    assert [e.value for e in ConflictClassification] == [
        "IDENTICAL",
        "COMPOSABLE",
        "MUTUALLY_EXCLUSIVE",
        "INCOMPATIBLE",
        "UNRESOLVED",
    ]
    assert [e.value for e in ModificationSourceType] == [
        "UPSTREAM_DERIVED",
        "MODFUSION_NATIVE",
        "INTEGRATION_DERIVED",
    ]
    assert [e.value for e in LicenseStatus] == [
        "REDISTRIBUTABLE",
        "REDISTRIBUTABLE_WITH_CONDITIONS",
        "INTERNAL_ONLY",
        "PERMISSION_REQUIRED",
        "UNKNOWN",
    ]


def test_evidence_record_defaults_and_roundtrip() -> None:
    rec = EvidenceRecord(evidence_id="ev:1", profile_id="nikon-z8-c3.11-stock")
    assert rec.status == EvidenceStatus.UNKNOWN
    assert rec.scope == VerificationScope.STATIC_ANALYSIS

    rec2 = EvidenceRecord(
        evidence_id="ev:2",
        profile_id="nikon-z8-c3.11-fenestra-r32",
        conclusion="QEMU boot verified",
        status=EvidenceStatus.VERIFIED,
        scope=VerificationScope.QEMU,
        image_sha256="a" * 64,
        references=("BASELINE.md",),
    )
    rt = EvidenceRecord.from_dict(rec2.to_dict())
    assert rt == rec2


def test_firmware_artifact_metadata_and_placeholder_hash_rejection() -> None:
    # Real artifacts reject empty and all-zero sha256
    with pytest.raises(ValueError, match="sha256"):
        FirmwareArtifact(
            artifact_id="art:empty",
            filename="main.bi",
            sha256="",
            size=16,
            container_format="raw-main",
        )
    with pytest.raises(ValueError, match="sha256"):
        FirmwareArtifact(
            artifact_id="art:zeros",
            filename="main.bi",
            sha256="0" * 64,
            size=16,
            container_format="raw-main",
        )
    with pytest.raises(ValueError, match="sha256"):
        FirmwareArtifact(
            artifact_id="art:nonhex",
            filename="main.bi",
            sha256="z" * 64,
            size=16,
            container_format="raw-main",
        )

    # Planned artifacts allow empty or all-zero placeholder sha256
    planned_empty = FirmwareArtifact(
        artifact_id="planned:1",
        filename="Z_8_0311.bin",
        sha256="",
        size=0,
        container_format="planned",
    )
    assert planned_empty.container_format == "planned"
    planned_zero = FirmwareArtifact(
        artifact_id="planned:2",
        filename="Z_8_0311.bin",
        sha256="0" * 64,
        size=0,
        container_format="planned",
    )
    assert planned_zero.sha256 == "0" * 64

    # Extended metadata fields preserved and serialized
    art = FirmwareArtifact.from_bytes(
        b"hello-main-image",
        filename="base_main.bi",
        container_format="raw-main",
        role="fenestra_base_main",
        profile_id="nikon-z8-c3.11-fenestra-r32",
        parent_artifact_ids=("artifact:stock",),
        upstream_revisions={"fenestra_z8": "c027a6b6"},
        embedded_capabilities=("nfp.video_recording", "nfp.log_colour"),
    )
    assert art.role == "fenestra_base_main"
    assert art.profile_id == "nikon-z8-c3.11-fenestra-r32"
    assert art.parent_artifact_ids == ("artifact:stock",)
    assert art.upstream_revisions == {"fenestra_z8": "c027a6b6"}
    assert art.embedded_capabilities == ("nfp.video_recording", "nfp.log_colour")
    d = art.to_dict()
    assert d["role"] == "fenestra_base_main"
    assert d["parent_artifact_ids"] == ["artifact:stock"]
    assert d["embedded_capabilities"] == ["nfp.video_recording", "nfp.log_colour"]


def test_compute_build_id_requires_explicit_offset() -> None:
    sig = inspect.signature(compute_build_id)
    param = sig.parameters["build_id_offset"]
    assert param.kind is inspect.Parameter.KEYWORD_ONLY
    assert param.default is inspect.Parameter.empty

    buf = bytearray(0x100)
    buf[0x20:0x24] = b"\xAA\xBB\xCC\xDD"

    with pytest.raises(TypeError):
        compute_build_id(buf)  # type: ignore[call-arg]

    bid1 = compute_build_id(buf, build_id_offset=0x20)
    # Input image is not mutated
    assert bytes(buf[0x20:0x24]) == b"\xAA\xBB\xCC\xDD"
    assert (bid1 & 0x01000000) == 0x01000000

    # Zeroing the build_id field before hashing produces the identical Build ID
    buf_zeroed = bytearray(buf)
    buf_zeroed[0x20:0x24] = b"\x00\x00\x00\x00"
    assert compute_build_id(buf_zeroed, build_id_offset=0x20) == bid1

    # Out-of-range or negative offset fails closed
    with pytest.raises(ValueError):
        compute_build_id(buf, build_id_offset=0xFE)
    with pytest.raises(ValueError):
        compute_build_id(buf, build_id_offset=-4)


def test_build_config_v2_and_working_image_view_never_reads_raw_bin(tmp_path: Path) -> None:
    fake_pkg = tmp_path / "Z_8_0311.bin"
    fake_pkg.write_bytes(b"ENCRYPTED_CONTAINER_BYTES" * 16)

    cfg = BuildConfig(
        firmware_input=fake_pkg,
        profile="nikon-z8-c3.11-stock",
        upstreams={
            "fenestra_z8": UpstreamSelection(
                revision="c027a6b64e8c37a64be4e6976674aace52ad90f4",
                release="v71.7-r32",
            ),
            "nikon_firmware_patch": UpstreamSelection(
                revision="25fefa1e17f321ee285bea77b3c54427f9912e4b",
                release="v0.5.1",
                asset_sha256="a" * 64,
            ),
        },
        features_enabled=("fenestra.pure_el1", "native.identity"),
        feature_options={"native.identity": {"firmware_version": "05.01.p1"}},
        integration_mode="auto",
        conflict_overrides={},
        validation=ValidationConfig(level="strict", profile="dev", run_qemu_smoke=False),
        output=OutputConfig(
            directory=tmp_path / "out",
            include_report=True,
            allow_unverified_release=False,
            firmware_version="05.01.p1",
        ),
        repo_root=REPO_ROOT,
        dry_run=True,
    )
    assert cfg.schema == "modfusion-config/v2"
    assert cfg.enabled_feature_ids() == ["fenestra.pure_el1", "native.identity"]
    assert cfg.release is not None
    assert cfg.release.output == tmp_path / "out"
    assert cfg.release.firmware_version == "05.01.p1"
    assert cfg.upstreams["nikon_firmware_patch"].asset_sha256 == "a" * 64

    # Legacy ReleaseConfig construction stays synced with OutputConfig
    cfg_rel = BuildConfig(
        firmware_input=fake_pkg,
        release=ReleaseConfig(output=tmp_path / "legacy_out", firmware_version="05.02.p0"),
    )
    assert cfg_rel.output.directory == tmp_path / "legacy_out"
    assert cfg_rel.output.firmware_version == "05.02.p0"

    reg = ProfileRegistry(FIRMWARE_ROOT)
    stock = reg.get("nikon-z8-c3.11-stock")
    kb = KnowledgeBase.load_for_profile(stock)
    pkg_art = FirmwareArtifact.from_file(fake_pkg, container_format="nikon-package")
    assert pkg_art.path is not None and pkg_art.path.is_file()

    # CRITICAL: even though firmware.path exists on disk, working_image_view MUST raise
    ctx_no_main = BuildContext(
        firmware=pkg_art,
        profile=stock,
        config=cfg,
        knowledge=kb,
        repo_root=REPO_ROOT,
    )
    with pytest.raises(RuntimeError, match="no unpacked MAIN image available in BuildContext"):
        ctx_no_main.working_image_view()

    # Returns stock_image when only stock_image is loaded
    ctx_stock = BuildContext(
        firmware=pkg_art,
        profile=stock,
        config=cfg,
        knowledge=kb,
        repo_root=REPO_ROOT,
        stock_image=b"STOCK_MAIN",
    )
    assert ctx_stock.working_image_view() == b"STOCK_MAIN"

    # Prefers base_image over stock_image
    ctx_base = BuildContext(
        firmware=pkg_art,
        profile=stock,
        config=cfg,
        knowledge=kb,
        repo_root=REPO_ROOT,
        base_image=b"BASE_MAIN",
        stock_image=b"STOCK_MAIN",
    )
    assert ctx_base.working_image_view() == b"BASE_MAIN"
    assert ctx_base.feature_options("native.identity") == {"firmware_version": "05.01.p1"}


# ---------------------------------------------------------------------------
# 2. Firmware Profiles, FKB Consolidation & Resource Allocation Policy
# ---------------------------------------------------------------------------


def test_profile_registry_has_exactly_stock_and_r32_zero_r31() -> None:
    assert not hasattr(knowledge_pkg, "FirmwareDiff")
    assert not (FIRMWARE_ROOT / "nikon-z8" / "diffs").exists()

    reg = ProfileRegistry(FIRMWARE_ROOT)
    ids = [p.profile_id for p in reg.list_profiles()]
    assert ids == ["nikon-z8-c3.11-fenestra-r32", "nikon-z8-c3.11-stock"]
    assert all("r31" not in pid for pid in ids)

    stock = reg.get("nikon-z8-c3.11-stock")
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    assert not hasattr(stock, "diffs_files")
    assert stock.parent_profile is None
    assert r32.parent_profile == "nikon-z8-c3.11-stock"
    assert r32.embedded_capabilities == (
        "nfp.video_recording",
        "nfp.log_colour",
        "nfp.still_photo_tools",
        "nfp.raw_precapture",
    )

    # Stock package and stock MAIN both resolve unambiguously to nikon-z8-c3.11-stock
    assert stock.package_sha256 and stock.package_size
    assert stock.stock_main_sha256 and stock.stock_main_size
    assert r32.main_sha256 and r32.main_size

    pkg_art = FirmwareArtifact(
        artifact_id="test:pkg",
        filename="anything.bin",
        sha256=stock.package_sha256,
        size=stock.package_size,
        container_format="nikon-package",
    )
    assert reg.identify(pkg_art).profile_id == "nikon-z8-c3.11-stock"

    stock_main_art = FirmwareArtifact(
        artifact_id="test:stock-main",
        filename="unpacked.bi",
        sha256=stock.stock_main_sha256,
        size=stock.stock_main_size,
        container_format="raw-main",
    )
    assert reg.identify(stock_main_art).profile_id == "nikon-z8-c3.11-stock"

    r32_main_art = FirmwareArtifact(
        artifact_id="test:r32-main",
        filename="renamed.bi",
        sha256=r32.main_sha256,
        size=r32.main_size,
        container_format="raw-main",
    )
    assert reg.identify(r32_main_art).profile_id == "nikon-z8-c3.11-fenestra-r32"

    # Unknown bytes fail closed regardless of filename
    fake = FirmwareArtifact.from_bytes(b"wrong-content", filename="Z_8_0311.bin")
    with pytest.raises(ProfileIdentificationError):
        reg.identify(fake)


def test_knowledge_base_loads_38_symbols_regions_structures_and_policies() -> None:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    stock = reg.get("nikon-z8-c3.11-stock")
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")

    kb_stock = KnowledgeBase.load_for_profile(stock)
    kb_r32 = KnowledgeBase.load_for_profile(r32)

    # All 38 symbols loaded, zero r31 bindings anywhere, all r32 bindings VERIFIED
    assert len(kb_r32.symbols) == 38
    assert len(kb_stock.symbols) == 38
    assert len(kb_r32.symbols.find_for_profile("nikon-z8-c3.11-fenestra-r32")) == 38
    for sym in kb_r32.symbols.all_symbols():
        assert "nikon-z8-c3.11-fenestra-r31" not in sym.addresses
        binding = sym.require_verified_address("nikon-z8-c3.11-fenestra-r32")
        assert binding.evidence_status == EvidenceStatus.VERIFIED

    # Boot copy range differs between stock (0x408BF8F0) and r32 (0x40C00000)
    assert kb_stock.boot_copy_range_va() == (0x40200000, 0x408BF8F0)
    assert kb_r32.boot_copy_range_va() == (0x40200000, 0x40C00000)
    assert kb_stock.boot_copy_end_va() == 0x408BF8F0
    assert kb_r32.boot_copy_end_va() == 0x40C00000

    # Available code regions, alias windows, reserved regions
    assert [r.region_id for r in kb_stock.available_code_regions()] == []
    assert [r.region_id for r in kb_r32.available_code_regions()] == ["main.zero.region.01"]
    assert [r.region_id for r in kb_r32.alias_windows()] == ["main.init_data.alias_window"]
    assert "protected.identity.build_id" in {r.region_id for r in kb_r32.reserved_regions()}
    assert "reserved.fenestra.core_display" in {r.region_id for r in kb_r32.reserved_regions()}
    assert "reserved.fenestra.core_display" not in {
        r.region_id for r in kb_stock.reserved_regions()
    }

    # Structures include audio, capture, settings, and identity.yaml structures
    for sid in (
        "nikon.ds.item_entry",
        "nikon.capture.capability_snapshot",
        "cardwav.runtime_state",
        "nikon.identity.crc16_neighborhood",
        "nikon.identity.public_version_trio",
        "nikon.identity.runtime_string",
        "nikon.identity.trailer_string",
        "nikon.identity.tail_banner",
        "nikon.identity.build_id_word",
    ):
        assert sid in kb_stock.structures
        assert sid in kb_r32.structures

    # Identity layout metadata
    id_layout = kb_r32.identity_layout()
    assert id_layout["build_id_flag"] == 0x01000000
    assert id_layout["tail_banner_len"] == 13
    assert id_layout["tail_banner_prefix"] == "Ver."
    assert id_layout["package_prefix"] == "Z_8_AIO_"
    assert id_layout["stock_main_size"] == 81807709
    assert id_layout["boot_copy_range_region"] == "main.boot.copy_range"
    assert set(id_layout["symbols"].values()) == {
        "identity.crc16_neighborhood",
        "identity.public_version",
        "identity.runtime",
        "identity.trailer",
        "identity.build_id",
    }

    # String ID policy metadata
    sid_pol = kb_r32.string_id_policy()
    assert sid_pol["max_id"] == 0xFFF
    assert sid_pol["module_text_base"] == 0xCB6
    assert sid_pol["module_stride"] == 76
    assert sid_pol["spaf_slot"] == 75
    assert sid_pol["cardwav_min_module_page"] == 10
    assert sid_pol["class_table_va"] == 0x4320A3CC
    assert sid_pol["class_table_len"] == 0xC40
    assert sid_pol["class_table_zero_zone"] == [0x1F40, 0x1F70]
    reserved_by_name = {r["name"]: (r["start"], r["end"]) for r in sid_pol["reserved_ranges"]}
    assert reserved_by_name == {
        "stock": (0x000, 0xC41),
        "nfp-v0.5.1": (0xC41, 0xCB2),
        "fenestra-fixed": (0xC52, 0xCB6),
        "r32-reserved-1": (0x1F40, 0x1F4B),
        "r32-reserved-2": (0x1F50, 0x1F70),
    }

    # Evidence index loaded cleanly with canonical statuses and scopes
    assert len(kb_r32.evidence) >= 5
    assert kb_r32.evidence["ev.next.device.not_tested"].status == EvidenceStatus.NOT_TESTED
    assert kb_r32.evidence["ev.next.device.not_tested"].scope == VerificationScope.DEVICE_NOT_TESTED


def test_resource_allocation_policy_yaml() -> None:
    policy_path = REPO_ROOT / "policies" / "resource-allocation.yaml"
    raw = yaml.safe_load(policy_path.read_text(encoding="utf-8"))
    assert raw["schema"] == "modfusion-resource-allocation/v1"
    slots = raw["code_regions"]["main.zero.region.01"]["slots"]
    assert [(s["resource_id"], s["alignment"]) for s in slots] == [
        ("spaf.core", 0x1000),
        ("spaf.arena", 0x1000),
        ("integration.text_chain", 0x1000),
        ("integration.nraw", 0x1000),
        ("integration.liveguard", 0x1000),
        ("native.spaf_defaults", 0x1000),
        ("integration.cwburst", 0x200),
    ]


# ---------------------------------------------------------------------------
# 3. Fail-Closed Symbol Evidence Defaults & Enforcement
# ---------------------------------------------------------------------------


def test_symbol_address_defaults_unknown_and_rejects_unverified() -> None:
    sa_default = SymbolAddress(
        profile_id="nikon-z8-c3.11-fenestra-r32",
        address=Address(AddressSpace.MAIN_VA.value, 0x40160100),
    )
    assert sa_default.evidence_status == EvidenceStatus.UNKNOWN
    assert not sa_default.is_executable_evidence()

    sa_from_dict = SymbolAddress.from_dict(
        {"profile": "nikon-z8-c3.11-fenestra-r32", "va": "0x40160100"}
    )
    assert sa_from_dict.evidence_status == EvidenceStatus.UNKNOWN

    reg = ProfileRegistry(FIRMWARE_ROOT)
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    kb = KnowledgeBase(r32)
    loc = TargetLocator(kb)
    assert not hasattr(loc, "_cache")

    non_exec_statuses = (
        EvidenceStatus.UNKNOWN,
        EvidenceStatus.INFERRED,
        EvidenceStatus.INVALID,
        EvidenceStatus.UNSUPPORTED,
        EvidenceStatus.BLOCKED,
        EvidenceStatus.NOT_TESTED,
    )
    for st in non_exec_statuses:
        sid = f"test.sym.{st.value.lower()}"
        sym = SemanticSymbol(
            symbol_id=sid,
            kind=SymbolKind.FUNCTION,
            description=f"status={st.value}",
            addresses={
                r32.profile_id: SymbolAddress(
                    profile_id=r32.profile_id,
                    address=Address(AddressSpace.MAIN_VA.value, 0x40160100),
                    evidence_status=st,
                )
            },
            evidence_status=st,
        )
        kb.symbols.register(sym)
        assert not sym.is_executable_evidence()
        with pytest.raises(ValueError, match="non-executable"):
            sym.require_verified_address(r32.profile_id)
        with pytest.raises(LocatorError, match="non-executable"):
            loc.resolve_symbol(sid, require_verified=True)

    # PARTIALLY_VERIFIED rejected by default, accepted only when allow_partial=True
    sym_partial = SemanticSymbol(
        symbol_id="test.sym.partial",
        kind=SymbolKind.FUNCTION,
        description="partial",
        addresses={
            r32.profile_id: SymbolAddress(
                profile_id=r32.profile_id,
                address=Address(AddressSpace.MAIN_VA.value, 0x40160200),
                evidence_status=EvidenceStatus.PARTIALLY_VERIFIED,
            )
        },
        evidence_status=EvidenceStatus.PARTIALLY_VERIFIED,
    )
    kb.symbols.register(sym_partial)
    assert not sym_partial.is_executable_evidence()
    assert sym_partial.is_executable_evidence(allow_partial=True)
    with pytest.raises(LocatorError, match="non-executable"):
        loc.resolve_symbol("test.sym.partial", require_verified=True)
    rt_partial = loc.resolve_symbol("test.sym.partial", require_verified=True, allow_partial=True)
    assert rt_partial.offset == 0x200


# ---------------------------------------------------------------------------
# 4. All 6 TargetLocator Methods: Success + Fail-Closed Checks
# ---------------------------------------------------------------------------


def test_target_locator_all_six_methods_and_fail_closed_preimage() -> None:
    reg = ProfileRegistry(FIRMWARE_ROOT)
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    kb = KnowledgeBase.load_for_profile(r32)

    # Register small synthetic symbols inside a 0x2000 test image for CONTROL_FLOW & STRUCTURE_FIELD
    kb.symbols.register(
        SemanticSymbol(
            symbol_id="test.caller",
            kind=SymbolKind.FUNCTION,
            description="synthetic caller",
            addresses={
                r32.profile_id: SymbolAddress(
                    profile_id=r32.profile_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x200),
                    size=4,
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )
    kb.symbols.register(
        SemanticSymbol(
            symbol_id="test.callee",
            kind=SymbolKind.FUNCTION,
            description="synthetic callee",
            addresses={
                r32.profile_id: SymbolAddress(
                    profile_id=r32.profile_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x300),
                    size=4,
                    expected_bytes_hex="c0035fd6",
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )
    kb.symbols.register(
        SemanticSymbol(
            symbol_id="test.ds_table",
            kind=SymbolKind.TABLE,
            description="synthetic DS table",
            addresses={
                r32.profile_id: SymbolAddress(
                    profile_id=r32.profile_id,
                    address=Address(AddressSpace.FILE_OFFSET.value, 0x500),
                    size=24,
                    evidence_status=EvidenceStatus.VERIFIED,
                )
            },
            evidence_status=EvidenceStatus.VERIFIED,
        )
    )

    loc = TargetLocator(kb)
    img = bytearray(0x2000)

    # 1) EXACT_ADDRESS
    img[0x100:0x108] = struct.pack("<II", 0x52800000, 0xD65F03C0)  # mov w0, #0; ret
    rt_exact = loc.resolve_exact_address(
        Address(AddressSpace.FILE_OFFSET.value, 0x100),
        size=4,
        image=bytes(img),
        expected_profile=r32.profile_id,
        expected_preimage_hex="00008052",
    )
    assert rt_exact.locator_method == LocatorMethod.EXACT_ADDRESS.value
    assert rt_exact.offset == 0x100
    assert rt_exact.preimage_sha256 == sha256_bytes(bytes(img[0x100:0x104]))

    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_exact_address(
            Address(AddressSpace.FILE_OFFSET.value, 0x100),
            size=4,
            image=bytes(img),
            expected_bytes=b"\x00\x00\x00\x00",
        )
    with pytest.raises(LocatorError, match="requires profile"):
        loc.resolve_exact_address(
            Address(AddressSpace.FILE_OFFSET.value, 0x100),
            size=4,
            expected_profile="nikon-z8-c3.11-stock",
        )

    # 2) SEMANTIC_SYMBOL
    img[0x300:0x304] = bytes.fromhex("c0035fd6")  # ret
    rt_sym = loc.resolve_symbol("test.callee", image=bytes(img))
    assert rt_sym.locator_method == LocatorMethod.SEMANTIC_SYMBOL.value
    assert rt_sym.offset == 0x300
    # Preimage mismatch against binding.expected_bytes_hex fails closed
    bad_img = bytearray(img)
    bad_img[0x300:0x304] = b"\x00\x00\x00\x00"
    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_symbol("test.callee", image=bytes(bad_img))
    # Unknown symbol fails closed
    with pytest.raises(LocatorError, match="not found"):
        loc.resolve_symbol("no.such.symbol", image=bytes(img))

    # 3) BYTE_SIGNATURE (unique, 0 matches, >1 matches, and strict preimage hex/sha256!)
    sig = b"\xDE\xAD\xBE\xEF\x11\x22\x33\x44"
    img[0x400:0x408] = sig
    rt_sig = loc.resolve_byte_signature(
        sig,
        bytes(img),
        expected_preimage_hex=sig.hex(),
        expected_sha256=sha256_bytes(sig),
    )
    assert rt_sig.locator_method == LocatorMethod.BYTE_SIGNATURE.value
    assert rt_sig.offset == 0x400

    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_byte_signature(sig, bytes(img), expected_preimage_hex="00" * 8)
    with pytest.raises(LocatorError, match="preimage sha256 mismatch"):
        loc.resolve_byte_signature(sig, bytes(img), expected_sha256="f" * 64)
    with pytest.raises(LocatorError, match="0 locations"):
        loc.resolve_byte_signature(b"\xFA\xCE\xB0\x0C", bytes(img))

    dup_img = bytearray(img)
    dup_img[0x800:0x808] = sig
    with pytest.raises(LocatorError, match="ambiguous"):
        loc.resolve_byte_signature(sig, bytes(dup_img))

    # 4) INSTRUCTION_PATTERN (unique, 0 matches, >1 matches, preimage mismatch)
    rt_ins = loc.resolve_instruction_pattern(
        [("mov", "w0, #0"), ("ret", "")],
        bytes(img),
        search_range=(0x0, 0x200),
        expected_preimage_hex=bytes(img[0x100:0x108]).hex(),
    )
    assert rt_ins.locator_method == LocatorMethod.INSTRUCTION_PATTERN.value
    assert rt_ins.offset == 0x100

    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_instruction_pattern(
            [("mov", "w0, #0"), ("ret", "")],
            bytes(img),
            search_range=(0x0, 0x200),
            expected_bytes=b"\x00" * 8,
        )
    with pytest.raises(LocatorError, match="0 sites"):
        loc.resolve_instruction_pattern(
            [("nop", ""), ("brk", "#0")],
            bytes(img),
            search_range=(0x0, 0x200),
        )
    dup_ins_img = bytearray(img)
    dup_ins_img[0x140:0x148] = img[0x100:0x108]
    with pytest.raises(LocatorError, match="ambiguous"):
        loc.resolve_instruction_pattern(
            [("mov", "w0, #0"), ("ret", "")],
            bytes(dup_ins_img),
            search_range=(0x0, 0x200),
        )

    # 5) CONTROL_FLOW (bl from 0x208 -> 0x300: delta = +0xF8 = +62 insns -> 0x9400003E)
    bl_word = 0x94000000 | ((0x300 - 0x208) // 4)
    struct.pack_into("<I", img, 0x208, bl_word)
    rt_cf = loc.resolve_control_flow(
        "test.caller",
        bytes(img),
        expected_target_symbol_id="test.callee",
        expected_preimage_hex="c0035fd6",
    )
    assert rt_cf.locator_method == LocatorMethod.CONTROL_FLOW.value
    assert rt_cf.offset == 0x300

    # Preimage mismatch on CONTROL_FLOW fails closed
    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_control_flow(
            "test.caller",
            bytes(img),
            expected_target_symbol_id="test.callee",
            expected_bytes=b"\x11\x22\x33\x44",
        )
    # 0 matching branches fails closed
    no_cf_img = bytearray(img)
    struct.pack_into("<I", no_cf_img, 0x208, 0xD503201F)  # nop
    with pytest.raises(LocatorError, match="0 matching branches"):
        loc.resolve_control_flow("test.caller", bytes(no_cf_img))
    # >1 matching branches fails closed
    amb_cf_img = bytearray(img)
    bl_word2 = 0x94000000 | ((0x300 - 0x20C) // 4)
    struct.pack_into("<I", amb_cf_img, 0x20C, bl_word2)
    with pytest.raises(LocatorError, match="ambiguous"):
        loc.resolve_control_flow(
            "test.caller",
            bytes(amb_cf_img),
            expected_target_symbol_id="test.callee",
        )

    # 6) STRUCTURE_FIELD (indexed + preimage verification + fail-closed)
    field_bytes = struct.pack("<Q", 0xA03D49D04)
    img[0x500 + 0x18 + 0x08 : 0x500 + 0x18 + 0x10] = field_bytes
    rt_field = loc.resolve_structure_field(
        "nikon.ds.item_entry",
        "storage_ptr",
        image=bytes(img),
        entry_index=1,
        base_symbol_id="test.ds_table",
        expected_bytes=field_bytes,
    )
    assert rt_field.locator_method == LocatorMethod.STRUCTURE_FIELD.value
    assert rt_field.offset == 0x520
    assert rt_field.size == 8

    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_structure_field(
            "nikon.ds.item_entry",
            "storage_ptr",
            image=bytes(img),
            entry_index=1,
            base_symbol_id="test.ds_table",
            expected_bytes=b"\x00" * 8,
        )
    with pytest.raises(LocatorError, match="unknown structure"):
        loc.resolve_structure_field("no.such.struct", "field")
    with pytest.raises(LocatorError, match="has no field"):
        loc.resolve_structure_field("nikon.ds.item_entry", "no_such_field")
