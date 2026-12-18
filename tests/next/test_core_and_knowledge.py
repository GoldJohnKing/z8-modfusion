"""Tests for Core data models, Firmware Profiles, Knowledge Base, and TargetLocator."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from framework.core.artifacts import Address, AddressSpace, FirmwareArtifact
from framework.knowledge.locator import LocatorError, TargetLocator
from framework.knowledge.profile import ProfileIdentificationError, ProfileRegistry
from framework.knowledge.structures import KnowledgeBase

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_profile_registry_loads_real_nikon_z8_profiles():
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    ids = [p.profile_id for p in reg.list_profiles()]
    assert "nikon-z8-c3.11-stock" in ids
    assert "nikon-z8-c3.11-fenestra-r31" in ids
    assert "nikon-z8-c3.11-fenestra-r32" in ids

    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    assert r32.vendor == "Nikon"
    assert r32.device == "Z8"
    assert r32.architecture == "aarch64"
    assert r32.main_va_base() == 0x40160000
    assert r32.has_capability("pure-el1-fenestra")
    assert r32.has_capability("boot-copy-extended-40c00000")


def test_firmware_identification_is_fail_closed_by_hash_not_filename():
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    # Even if filename is Z_8_0311.bin, wrong content/hash MUST fail closed
    fake = FirmwareArtifact.from_bytes(b"not-a-real-firmware", filename="Z_8_0311.bin")
    with pytest.raises(ProfileIdentificationError):
        reg.identify(fake)

    # Exact SHA-256 + size match resolves cleanly
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    assert r32.main_sha256 is not None and r32.main_size is not None
    exact = FirmwareArtifact(
        artifact_id="test:r32",
        filename="renamed_anything.bin",
        sha256=r32.main_sha256,
        size=r32.main_size,
        container_format="raw-main",
    )
    matched = reg.identify(exact)
    assert matched.profile_id == "nikon-z8-c3.11-fenestra-r32"


def test_typed_address_translation_via_profile():
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")

    va = Address(AddressSpace.MAIN_VA.value, 0x4032E130)
    off = r32.to_file_offset(va)
    assert off == 0x1CE130
    assert r32.to_main_va(Address(AddressSpace.FILE_OFFSET.value, off)) == 0x4032E130

    # RAM alias translation inside [0x4B13000, 0x4DC0000) <-> [0xA02808000, ...)
    ram = r32.translate(Address(AddressSpace.FILE_OFFSET.value, 0x4B13000), AddressSpace.RAM_VA.value)
    assert ram == Address(AddressSpace.RAM_VA.value, 0xA02808000)
    back = r32.translate(ram, AddressSpace.FILE_OFFSET.value)
    assert back == Address(AddressSpace.FILE_OFFSET.value, 0x4B13000)

    # Below VA_BASE fails closed
    with pytest.raises(ValueError):
        r32.to_file_offset(Address(AddressSpace.MAIN_VA.value, 0x40000000))


def test_cross_version_semantic_symbols_and_no_silent_inheritance():
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    r31 = reg.get("nikon-z8-c3.11-fenestra-r31")
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    stock = reg.get("nikon-z8-c3.11-stock")

    kb31 = KnowledgeBase.load_for_profile(r31)
    kb32 = KnowledgeBase.load_for_profile(r32)
    kb_stock = KnowledgeBase.load_for_profile(stock)

    # Same semantic symbol resolves to different verified addresses across r31 and r32
    loc31 = TargetLocator(kb31)
    loc32 = TargetLocator(kb32)
    loc_stock = TargetLocator(kb_stock)

    rt31 = loc31.resolve_symbol("fenestra.text.handler")
    rt32 = loc32.resolve_symbol("fenestra.text.handler")
    assert r31.to_main_va(Address(rt31.address_space, rt31.offset)) == 0x401EC470
    assert r32.to_main_va(Address(rt32.address_space, rt32.offset)) == 0x401EC618

    # Stock profile has NO fenestra.text.handler -> must fail closed (no cross-profile inheritance)
    with pytest.raises(LocatorError):
        loc_stock.resolve_symbol("fenestra.text.handler")


def test_target_locator_uniqueness_and_all_methods():
    reg = ProfileRegistry(REPO_ROOT / "firmware")
    r32 = reg.get("nikon-z8-c3.11-fenestra-r32")
    kb = KnowledgeBase.load_for_profile(r32)
    loc = TargetLocator(kb)

    img = bytearray(0x2000)
    # Unique byte signature
    sig = b"\xDE\xAD\xBE\xEF\x11\x22\x33\x44"
    img[0x400:0x408] = sig
    rt = loc.resolve_byte_signature(sig, bytes(img))
    assert rt.offset == 0x400
    assert rt.size == 8

    # Ambiguous byte signature (>1 match) MUST fail closed
    img[0x800:0x808] = sig
    with pytest.raises(LocatorError, match="ambiguous"):
        loc.resolve_byte_signature(sig, bytes(img))

    # 0 matches MUST fail closed
    with pytest.raises(LocatorError, match="0 locations"):
        loc.resolve_byte_signature(b"\xFA\xCE\xB0\x0C", bytes(img))

    # Instruction pattern (mov w0, #0; ret)
    ins_bytes = struct.pack("<II", 0x52800000, 0xD65F03C0)
    img[0x100:0x108] = ins_bytes
    rt_ins = loc.resolve_instruction_pattern(
        [("mov", "w0, #0"), ("ret", "")],
        bytes(img),
        search_range=(0x0, 0x200),
    )
    assert rt_ins.offset == 0x100

    # Preimage mismatch on EXACT_ADDRESS MUST fail closed
    with pytest.raises(LocatorError, match="preimage mismatch"):
        loc.resolve_exact_address(
            Address(AddressSpace.FILE_OFFSET.value, 0x100),
            size=4,
            image=bytes(img),
            expected_bytes=b"\x00\x00\x00\x00",
        )

    # Structure field resolution
    rt_field = loc.resolve_structure_field("nikon.ds.item_entry", "storage_ptr", entry_index=0)
    assert rt_field.size == 8
    assert rt_field.offset == (0x4400A5C0 - 0x40160000) + 0x08
