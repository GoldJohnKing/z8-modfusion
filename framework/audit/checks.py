"""Self-contained ModFusion Next build-time binary integrity and domain audits.

Ports all legacy build-time checks (boot copy end, string IDs, extbank persistence,
cwburst shims/patches, subject models, RAM alias exclusion & census, and pointer/DS
neighborhood audit) cleanly into `framework.audit` with ZERO imports from `z8aio`.
"""

from __future__ import annotations

import bisect
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..core.artifacts import Address, AddressSpace
from ..core.ids import sha256_bytes
from ..engine.linker import (
    decode_arm64_branch_target,
    encode_arm64_branch,
    verify_arm64_code,
)
from ..engine.writeset import Write
from ..knowledge.structures import KnowledgeBase
from ..knowledge.symbols import SymbolKind
from .engine import AuditFinding

# ARM64 constants used by extbank and cwburst final audits
_EXTBANK_TOGGLE_STUB_OFF = 0x424  # TOGGLE_STUB_ARENA_OFF (0x3E0) + ACQUIRE_BL_STUB_OFF (0x44)
_MOV_X0_XZR = 0xAA1F03E0  # mov x0, xzr
_LDR_W11_ARGS0 = 0xB940000B  # ldr w11, [x0]
_CWBURST_SHIM_KIND_INSNS = 11
_CWBURST_SHIM_SEQ_INSNS = 14
_CWBURST_KIND_MNEMONICS = [
    "cmp",
    "b.hi",
    "mov",
    "lsl",
    "mov",
    "movk",
    "tst",
    "b.eq",
    "mov",
    "cmp",
    "b",
]
_CWBURST_SEQ_MNEMONICS = [
    "mov",
    "movk",
    "movk",
    "ldur",
    "cbz",
    "ldr",
    "cbnz",
    "mov",
    "str",
    "ldr",
    "add",
    "str",
    "mov",
    "b",
]
_DIFF_BLOCK = 64
_CMP_FAMILY = frozenset({"cmp", "subs", "cmn"})
_DEFAULT_DS_OWN_LAYERS = frozenset(
    {
        "spaf",
        "spaf.single_point_subject_detection",
        "native.spaf_defaults",
        "integration.spaf_relocation",
    }
)


# ---------------------------------------------------------------------------
# 1. Boot ROM-to-RAM copy end decoding & coverage audit
# ---------------------------------------------------------------------------


def decode_boot_copy_end(
    image: bytes | bytearray,
    copy_end_va: int,
    va_base: int,
) -> int:
    """Decode the 64-bit boot copy end address assembled into `x8` (`movz` + 3x `movk`)."""
    off = copy_end_va - va_base
    if off < 0 or len(image) < off + 32:
        raise ValueError(
            f"image too short ({len(image):#x}) for boot copy-end site {copy_end_va:#x} (off {off:#x})"
        )
    words = struct.unpack_from("<8I", image, off)
    value = 0
    got: set[int] = set()
    for w in words:
        sf = (w >> 31) & 1
        opc = (w >> 23) & 0x1FF
        rd = w & 31
        if sf != 1 or rd != 8 or opc not in (0x1A5, 0x1E5):
            continue
        imm16 = (w >> 5) & 0xFFFF
        hw = (w >> 21) & 3
        if opc == 0x1A5:  # movz x8
            if hw != 0:
                raise ValueError(f"copy-end site {copy_end_va:#x}: movz with non-zero shift {hw}")
            value = imm16
            got = {0}
        else:  # movk x8
            if 0 not in got:
                raise ValueError(f"copy-end site {copy_end_va:#x}: movk without preceding movz")
            value = (value & ~(0xFFFF << (hw * 16))) | (imm16 << (hw * 16))
            got.add(hw)
    if got != {0, 1, 2, 3}:
        raise ValueError(
            f"copy-end site {copy_end_va:#x}: expected movz + movk lsl 16/32/48, "
            f"got shifts {sorted(got)}"
        )
    if value >> 32:
        raise ValueError(f"decoded boot copy end {value:#x} exceeds 32 bits")
    return value


def _resolve_boot_copy_end_va(knowledge: KnowledgeBase) -> int | None:
    profile = knowledge.profile
    candidates = knowledge.symbols.find_by_kind(SymbolKind.BOOT_COPY_RANGE)
    for sym in candidates:
        sa = sym.address_for(profile.profile_id)
        if sa is not None:
            return profile.to_main_va(sa.address)
    if "nikon.boot.copy_end" in knowledge.symbols:
        sa = knowledge.symbols.get("nikon.boot.copy_end").address_for(profile.profile_id)
        if sa is not None:
            return profile.to_main_va(sa.address)
    return None


def check_boot_copy_end(
    base_image: bytes | bytearray,
    final_image: bytes | bytearray,
    knowledge: KnowledgeBase,
    injected_va_ranges: Sequence[tuple[int, int]],
) -> list[AuditFinding]:
    """Verify boot copy end instruction sequence was not altered and covers all injected VA ranges."""
    copy_end_va = _resolve_boot_copy_end_va(knowledge)
    if copy_end_va is None:
        return [
            AuditFinding(
                "boot-copy-end",
                "ERROR",
                f"FKB defines no BOOT_COPY_RANGE symbol for profile {knowledge.profile.profile_id!r}",
            )
        ]

    va_base = knowledge.profile.main_va_base()
    try:
        base_end = decode_boot_copy_end(base_image, copy_end_va, va_base)
        final_end = decode_boot_copy_end(final_image, copy_end_va, va_base)
    except ValueError as exc:
        return [AuditFinding("boot-copy-end", "ERROR", str(exc))]

    findings: list[AuditFinding] = []
    if final_end != base_end:
        findings.append(
            AuditFinding(
                "boot-copy-end",
                "ERROR",
                f"boot copy end site {copy_end_va:#x} changed by overlay: "
                f"base {base_end:#x} != final {final_end:#x}",
                {"copy_end_va": hex(copy_end_va), "base": hex(base_end), "final": hex(final_end)},
            )
        )

    overruns: list[dict[str, str]] = []
    for lo_va, hi_va in injected_va_ranges:
        if hi_va > final_end:
            overruns.append({"start": hex(lo_va), "end": hex(hi_va), "copy_end": hex(final_end)})
    if overruns:
        findings.append(
            AuditFinding(
                "boot-copy-end-coverage",
                "ERROR",
                f"{len(overruns)} injected VA range(s) exceed boot copy end {final_end:#x}",
                {"copy_end": hex(final_end), "overruns": overruns},
            )
        )

    if not findings:
        findings.append(
            AuditFinding(
                "boot-copy-end",
                "PASS",
                f"Boot copy end {final_end:#x} intact and covers {len(injected_va_ranges)} injected range(s)",
                {"copy_end_va": hex(copy_end_va), "copy_end": hex(final_end)},
            )
        )
    return findings


# ---------------------------------------------------------------------------
# 2. New String ID & Class Table Copy Audit
# ---------------------------------------------------------------------------


def _scan_old_id_residuals(
    image: bytes | bytearray,
    va_base: int,
    scan_ranges: Sequence[tuple[int, int]],
    old_id: int,
) -> list[dict[str, Any]]:
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    hits: list[dict[str, Any]] = []
    for lo, hi in scan_ranges:
        lo_c = max(0, lo)
        hi_c = min(len(image), hi)
        if hi_c - lo_c < 4:
            continue
        blob = bytes(image[lo_c:hi_c])
        # 4-byte little-endian word32 scan
        arr = np.frombuffer(blob, dtype=np.uint8)
        n = len(blob) - 3
        v = (
            arr[0:n].astype(np.uint32)
            | (arr[1 : n + 1].astype(np.uint32) << 8)
            | (arr[2 : n + 2].astype(np.uint32) << 16)
            | (arr[3 : n + 3].astype(np.uint32) << 24)
        )
        for pos in np.nonzero(v == old_id)[0].tolist()[:10]:
            hits.append({"offset": hex(lo_c + int(pos)), "kind": "word32", "value": old_id})
        # ARM64 cmp-family imm12 scan
        for i in range(0, len(blob) - 3, 4):
            ins = next(md.disasm(blob[i : i + 4], va_base + lo_c + i), None)
            if ins is not None and ins.mnemonic in _CMP_FAMILY and "#" in ins.op_str:
                for tok in ins.op_str.split(","):
                    t = tok.strip()
                    if t.startswith("#"):
                        try:
                            imm = int(t[1:], 0)
                        except ValueError:
                            continue
                        if imm == old_id:
                            hits.append(
                                {
                                    "offset": hex(lo_c + i),
                                    "kind": "cmp-imm12",
                                    "insn": f"{ins.mnemonic} {ins.op_str}",
                                }
                            )
                        break
    return hits


def check_new_string_ids(
    final_image: bytes | bytearray,
    knowledge: KnowledgeBase,
    *,
    spaf_id: int,
    cardwav_ids: Sequence[int] | range,
    class_table_copy_offset: int,
    expected_cardwav_count: int = 21,
    old_spaf_id: int = 3137,
    spaf_scan_ranges: Sequence[tuple[int, int]] = (),
) -> list[AuditFinding]:
    """Verify allocated SPAF & Card-WAV string IDs, class table zero-zone, and zero 3137 residuals."""
    policy = knowledge.string_id_policy()
    if not policy:
        return [
            AuditFinding(
                "string-ids",
                "ERROR",
                f"profile {knowledge.profile.profile_id!r} defines no string_id_policy in FKB",
            )
        ]

    max_id = int(policy["max_id"])
    mod_base = int(policy["module_text_base"])
    mod_stride = int(policy["module_stride"])
    spaf_slot = int(policy["spaf_slot"])
    cw_min_page = int(policy["cardwav_min_module_page"])
    zero_lo, zero_hi = [int(x) for x in policy["class_table_zero_zone"]]
    reserved_ranges: list[tuple[str, int, int]] = [
        (str(r.get("name", "reserved")), int(r["start"]), int(r["end"]))
        for r in (policy.get("reserved_ranges") or ())
    ]

    errors: list[str] = []
    ids = list(cardwav_ids)

    if class_table_copy_offset < 0:
        errors.append(f"class_table_copy_offset {class_table_copy_offset:#x} must be non-negative")

    if not ids or ids != list(range(ids[0], ids[0] + len(ids))):
        errors.append(f"card-wav ids are not a contiguous range: {[hex(i) for i in ids[:8]]}")

    if expected_cardwav_count is not None and len(ids) != expected_cardwav_count:
        errors.append(f"expected {expected_cardwav_count} card-wav ids, got {len(ids)}")

    if spaf_id == old_spaf_id or old_spaf_id in ids:
        errors.append(f"old SPAF string ID {old_spaf_id} ({old_spaf_id:#x}) still allocated")

    needed_len = class_table_copy_offset + max(zero_hi, max_id + 1)
    if class_table_copy_offset >= 0 and len(final_image) < needed_len:
        errors.append(
            f"image length {len(final_image):#x} shorter than required class table end {needed_len:#x}"
        )

    # Validate each ID against reserved ranges BEFORE max_id (catches r32 reserved [0x1F40, 0x1F70))
    for v in [spaf_id, *ids]:
        if v < 0:
            errors.append(f"string id {v:#x} must be non-negative")
            continue
        hit_reserved = [name for name, rlo, rhi in reserved_ranges if rlo <= v < rhi]
        if hit_reserved:
            errors.append(f"string id {v:#x} falls inside reserved range(s): {hit_reserved}")
            continue
        if v > max_id:
            errors.append(f"string id {v:#x} exceeds 12-bit max_id {max_id:#x}")
            continue
        if class_table_copy_offset >= 0 and class_table_copy_offset + v < len(final_image):
            bval = final_image[class_table_copy_offset + v]
            if bval != 0:
                errors.append(
                    f"class table byte for id {v:#x} is {bval:#x} (expected 0) "
                    f"at offset {class_table_copy_offset + v:#x}"
                )

    # Verify r31/r32 class table zero-zone [zero_lo, zero_hi) is strictly zero
    if (
        class_table_copy_offset >= 0
        and class_table_copy_offset + zero_hi <= len(final_image)
    ):
        zslice = final_image[
            class_table_copy_offset + zero_lo : class_table_copy_offset + zero_hi
        ]
        if any(zslice):
            bad_idx = next(i for i, b in enumerate(zslice) if b != 0)
            bad_id = zero_lo + bad_idx
            errors.append(
                f"class table zero-zone polluted at id {bad_id:#x} "
                f"(offset {class_table_copy_offset + bad_id:#x}, byte {zslice[bad_idx]:#x})"
            )

    # SPAF slot check
    spaf_page, slot = divmod(spaf_id - mod_base, mod_stride)
    if spaf_page < 0 or slot != spaf_slot:
        errors.append(
            f"spaf_id {spaf_id:#x} is module page {spaf_page} slot {slot}; "
            f"required non-negative page with slot {spaf_slot}"
        )
    if spaf_id in ids:
        errors.append(f"spaf_id {spaf_id:#x} overlaps cardwav_ids")

    # Card-WAV single module page >= cardwav_min_module_page check
    if ids:
        cw_pages = {(v - mod_base) // mod_stride for v in ids}
        if len(cw_pages) != 1:
            errors.append(f"card-wav ids span multiple module pages: {sorted(cw_pages)}")
        else:
            (cw_page,) = cw_pages
            if cw_page < cw_min_page:
                errors.append(
                    f"card-wav ids sit on module page {cw_page}; required >= {cw_min_page}"
                )

    # Optional residual scan for old_spaf_id in SPAF regions
    if spaf_scan_ranges:
        residuals = _scan_old_id_residuals(
            final_image,
            knowledge.profile.main_va_base(),
            spaf_scan_ranges,
            old_spaf_id,
        )
        if residuals:
            errors.append(
                f"found {len(residuals)} residual occurrence(s) of old_spaf_id {old_spaf_id}: "
                f"{residuals[:5]}"
            )

    if errors:
        return [
            AuditFinding(
                "string-ids",
                "ERROR",
                "; ".join(errors[:5]),
                {
                    "spaf_id": hex(spaf_id),
                    "cardwav_count": len(ids),
                    "errors": errors,
                },
            )
        ]

    return [
        AuditFinding(
            "string-ids",
            "PASS",
            f"String IDs verified: spaf={spaf_id:#x} (page {spaf_page} slot {slot}), "
            f"card-wav={ids[0]:#x}..{ids[-1]:#x} ({len(ids)} IDs), zero-zone clean",
            {
                "spaf_id": hex(spaf_id),
                "cardwav_range": [hex(ids[0]), hex(ids[-1])],
                "cardwav_count": len(ids),
            },
        )
    ]


# ---------------------------------------------------------------------------
# 3. Extbank Persistence Integrity Audit
# ---------------------------------------------------------------------------


def check_extbank_integrity(
    stock_main: bytes | bytearray,
    final_image: bytes | bytearray,
    knowledge: KnowledgeBase,
    *,
    arena_va: int,
) -> list[AuditFinding]:
    """Verify DS 0x0200054B & 0x02001D76 entries match stock and arena+0x424 is `mov x0, xzr`."""
    profile = knowledge.profile
    errors: list[str] = []

    for sym_id in ("settings.ds.extbank_entry", "settings.ds.photo_carrier_entry"):
        if sym_id not in knowledge.symbols:
            errors.append(f"FKB missing required symbol {sym_id!r}")
            continue
        sa = knowledge.symbols.get(sym_id).address_for(profile.profile_id)
        if sa is None:
            errors.append(f"FKB symbol {sym_id!r} unbound for profile {profile.profile_id!r}")
            continue
        off = profile.to_file_offset(sa.address)
        sz = sa.size
        if off < 0 or off + sz > len(stock_main) or off + sz > len(final_image):
            errors.append(f"DS entry {sym_id!r} [{off:#x}, {off + sz:#x}) out of bounds")
            continue
        stock_entry = bytes(stock_main[off : off + sz])
        final_entry = bytes(final_image[off : off + sz])
        if final_entry != stock_entry:
            errors.append(
                f"DS entry {sym_id!r} at {profile.to_main_va(sa.address):#x} diverges from stock "
                f"(got {final_entry.hex()}, expected {stock_entry.hex()})"
            )

    stub_va = arena_va + _EXTBANK_TOGGLE_STUB_OFF
    stub_off = profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, stub_va))
    if stub_off < 0 or stub_off + 4 > len(final_image):
        errors.append(
            f"extbank toggle stub acquire site {stub_va:#x} (off {stub_off:#x}) out of bounds"
        )
    else:
        word = struct.unpack_from("<I", final_image, stub_off)[0]
        if word != _MOV_X0_XZR:
            errors.append(
                f"extbank toggle stub at {stub_va:#x} (arena+{_EXTBANK_TOGGLE_STUB_OFF:#x}) "
                f"is {word:#010x}, expected mov x0, xzr ({_MOV_X0_XZR:#010x})"
            )

    if errors:
        return [
            AuditFinding(
                "extbank-integrity",
                "ERROR",
                "; ".join(errors),
                {"arena_va": hex(arena_va), "errors": errors},
            )
        ]

    return [
        AuditFinding(
            "extbank-integrity",
            "PASS",
            f"Extbank DS entries match stock and toggle stub at {stub_va:#x} is mov x0, xzr",
            {"arena_va": hex(arena_va), "toggle_stub_va": hex(stub_va)},
        )
    ]


# ---------------------------------------------------------------------------
# 4. Card-WAV Continuous Burst (`cwburst`) Integrity Audit
# ---------------------------------------------------------------------------


def check_cwburst_integrity(
    stock_main: bytes | bytearray,
    final_image: bytes | bytearray,
    knowledge: KnowledgeBase,
    *,
    shim_a_va: int,
    shim_b_va: int,
    shim_c_va: int,
    gate1_va: int,
    gate2_va: int,
    kind_const_va: int,
    frame_stop_va: int,
    seq_end_va: int,
) -> list[AuditFinding]:
    """Verify all 5 cwburst patch words, frame-stop stock revert, and Capstone disassembly of 3 shims."""
    profile = knowledge.profile
    errors: list[str] = []

    def _read_u32(img: bytes | bytearray, va: int, label: str) -> int | None:
        off = profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, va))
        if off < 0 or off + 4 > len(img):
            errors.append(f"{label} VA {va:#x} (off {off:#x}) out of image bounds")
            return None
        return struct.unpack_from("<I", img, off)[0]

    # 1. Five patch words
    w_gate1 = _read_u32(final_image, gate1_va, "gate1")
    exp_gate1 = encode_arm64_branch(gate1_va, shim_a_va, link=False)
    if w_gate1 is not None and w_gate1 != exp_gate1:
        errors.append(f"gate1 at {gate1_va:#x}: got {w_gate1:#010x}, expected b {shim_a_va:#x} ({exp_gate1:#010x})")

    w_gate2 = _read_u32(final_image, gate2_va, "gate2")
    exp_gate2 = encode_arm64_branch(gate2_va, shim_b_va, link=False)
    if w_gate2 is not None and w_gate2 != exp_gate2:
        errors.append(f"gate2 at {gate2_va:#x}: got {w_gate2:#010x}, expected b {shim_b_va:#x} ({exp_gate2:#010x})")

    w_kind = _read_u32(final_image, kind_const_va, "kind_const")
    if w_kind is not None and w_kind != _LDR_W11_ARGS0:
        errors.append(
            f"kind_const at {kind_const_va:#x}: got {w_kind:#010x}, "
            f"expected ldr w11,[x0] ({_LDR_W11_ARGS0:#010x})"
        )

    w_frame = _read_u32(final_image, frame_stop_va, "frame_stop")
    w_frame_stock = _read_u32(stock_main, frame_stop_va, "stock frame_stop")
    if w_frame is not None and w_frame_stock is not None and w_frame != w_frame_stock:
        errors.append(
            f"frame_stop at {frame_stop_va:#x} not reverted to stock: "
            f"got {w_frame:#010x}, stock {w_frame_stock:#010x}"
        )

    w_seq = _read_u32(final_image, seq_end_va, "seq_end")
    exp_seq = encode_arm64_branch(seq_end_va, shim_c_va, link=False)
    if w_seq is not None and w_seq != exp_seq:
        errors.append(f"seq_end at {seq_end_va:#x}: got {w_seq:#010x}, expected b {shim_c_va:#x} ({exp_seq:#010x})")

    # 2. Capstone disassembly of shim_a, shim_b (kind gates), and shim_c (seq-end release)
    def _verify_kind_shim(name: str, sva: int, return_va: int) -> None:
        soff = profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, sva))
        slen = _CWBURST_SHIM_KIND_INSNS * 4
        if soff < 0 or soff + slen > len(final_image):
            errors.append(f"{name} at {sva:#x} ({slen} B) out of image bounds")
            return
        chunk = bytes(final_image[soff : soff + slen])
        try:
            decoded = verify_arm64_code(chunk, sva)
        except ValueError as exc:
            errors.append(f"{name} disassembly failed: {exc}")
            return
        mnemonics = [m for _addr, m, _ops in decoded]
        if mnemonics != _CWBURST_KIND_MNEMONICS:
            errors.append(f"{name} mnemonics mismatch: got {mnemonics}")
            return
        if "#0x2040" not in decoded[4][2] or "#0x222" not in decoded[5][2]:
            errors.append(
                f"{name} kind bitmask mismatch: got ({decoded[4][2]!r}, {decoded[5][2]!r})"
            )
            return
        tail_word = struct.unpack_from("<I", chunk, (_CWBURST_SHIM_KIND_INSNS - 1) * 4)[0]
        tail_tgt = decode_arm64_branch_target(
            tail_word, sva + (_CWBURST_SHIM_KIND_INSNS - 1) * 4
        )
        if tail_tgt != return_va:
            errors.append(
                f"{name} return branch target {hex(tail_tgt) if tail_tgt is not None else None} "
                f"!= expected {return_va:#x}"
            )

    _verify_kind_shim("shim_a", shim_a_va, gate1_va + 4)
    _verify_kind_shim("shim_b", shim_b_va, gate2_va + 4)

    sc_off = profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, shim_c_va))
    sc_len = _CWBURST_SHIM_SEQ_INSNS * 4
    if sc_off < 0 or sc_off + sc_len > len(final_image):
        errors.append(f"shim_c at {shim_c_va:#x} ({sc_len} B) out of image bounds")
    else:
        chunk_c = bytes(final_image[sc_off : sc_off + sc_len])
        try:
            decoded_c = verify_arm64_code(chunk_c, shim_c_va)
        except ValueError as exc:
            errors.append(f"shim_c disassembly failed: {exc}")
        else:
            mnemonics_c = [m for _addr, m, _ops in decoded_c]
            if mnemonics_c != _CWBURST_SEQ_MNEMONICS:
                errors.append(f"shim_c mnemonics mismatch: got {mnemonics_c}")
            else:
                w_seq_stock = _read_u32(stock_main, seq_end_va, "stock seq_end")
                replay_word = struct.unpack_from("<I", chunk_c, 12 * 4)[0]
                if w_seq_stock is not None and replay_word != w_seq_stock:
                    errors.append(
                        f"shim_c replay word {replay_word:#010x} != stock seq_end {w_seq_stock:#010x}"
                    )
                tail_c = struct.unpack_from("<I", chunk_c, 13 * 4)[0]
                tail_c_tgt = decode_arm64_branch_target(tail_c, shim_c_va + 13 * 4)
                if tail_c_tgt != seq_end_va + 4:
                    errors.append(
                        f"shim_c return branch target {hex(tail_c_tgt) if tail_c_tgt is not None else None} "
                        f"!= expected {seq_end_va + 4:#x}"
                    )

    if errors:
        return [
            AuditFinding(
                "cwburst-integrity",
                "ERROR",
                "; ".join(errors[:5]),
                {"errors": errors},
            )
        ]

    return [
        AuditFinding(
            "cwburst-integrity",
            "PASS",
            "All 5 cwburst patches, frame-stop stock revert, and 3 Capstone-verified shims intact",
            {
                "shim_a_va": hex(shim_a_va),
                "shim_b_va": hex(shim_b_va),
                "shim_c_va": hex(shim_c_va),
                "frame_stop_va": hex(frame_stop_va),
                "seq_end_va": hex(seq_end_va),
            },
        )
    ]


# ---------------------------------------------------------------------------
# 5. Subject Detection Models Applied Audit
# ---------------------------------------------------------------------------


def check_models_applied(
    final_image: bytes | bytearray,
    applied_writes: Sequence[Write],
    skipped_writes: Sequence[Write],
    expected_models: Mapping[str, Mapping[str, Any]] | Sequence[Mapping[str, Any]],
) -> list[AuditFinding]:
    """Verify every expected model payload landed (zero skipped) and matches its expected SHA-256."""
    items: list[tuple[str, Mapping[str, Any]]] = []
    if isinstance(expected_models, Mapping):
        for model_id, spec in sorted(expected_models.items()):
            items.append((str(model_id), spec))
    else:
        for idx, spec in enumerate(expected_models):
            mid = str(spec.get("id") or spec.get("model_id") or spec.get("tag") or f"model#{idx}")
            items.append((mid, spec))

    errors: list[str] = []
    verified: list[str] = []

    for model_id, spec in items:
        offset = int(spec["offset"], 0) if isinstance(spec["offset"], str) else int(spec["offset"])
        size = int(spec["size"], 0) if isinstance(spec["size"], str) else int(spec["size"])
        expected_sha = str(spec.get("sha256") or spec.get("new_sha256") or "").lower()
        expected_owner = spec.get("owner")

        # Must NOT have been skipped
        for sw in skipped_writes:
            if sw.offset == offset or sw.tag == model_id or (
                expected_owner is not None and sw.owner == expected_owner and sw.offset == offset
            ):
                errors.append(
                    f"model {model_id!r} at {offset:#x} was skipped ({sw.owner}/{sw.tag})"
                )
                break

        # Must have a matching applied write covering [offset, offset + size)
        matched_write = next(
            (
                w
                for w in applied_writes
                if w.offset <= offset
                and w.offset + len(w.new) >= offset + size
                and (expected_owner is None or w.owner == expected_owner)
            ),
            None,
        )
        if matched_write is None:
            errors.append(
                f"model {model_id!r} [{offset:#x}, {offset + size:#x}) missing from applied_writes"
            )
            continue

        if offset < 0 or offset + size > len(final_image):
            errors.append(
                f"model {model_id!r} [{offset:#x}, {offset + size:#x}) out of final_image bounds"
            )
            continue

        if expected_sha:
            actual_sha = sha256_bytes(final_image[offset : offset + size]).lower()
            if actual_sha != expected_sha:
                errors.append(
                    f"model {model_id!r} at {offset:#x} SHA-256 mismatch: "
                    f"expected {expected_sha[:16]}..., got {actual_sha[:16]}..."
                )
                continue

        verified.append(model_id)

    if errors:
        return [
            AuditFinding(
                "models-applied",
                "ERROR",
                "; ".join(errors[:5]),
                {"expected_count": len(items), "verified": verified, "errors": errors},
            )
        ]

    return [
        AuditFinding(
            "models-applied",
            "PASS",
            f"All {len(verified)} expected model payload(s) applied and hash-verified (zero skipped)",
            {"expected_count": len(items), "verified": verified},
        )
    ]


# ---------------------------------------------------------------------------
# 6 & 7. Shared Vectorized Pointer / ARM64 movz+movk Scanners
# ---------------------------------------------------------------------------


def _u32_candidates(data: bytes, lo: int, hi: int) -> np.ndarray:
    if len(data) < 4:
        return np.empty((0, 2), dtype=np.uint64)
    arr = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 3
    v = (
        arr[0:n].astype(np.uint32)
        | (arr[1 : n + 1].astype(np.uint32) << 8)
        | (arr[2 : n + 2].astype(np.uint32) << 16)
        | (arr[3 : n + 3].astype(np.uint32) << 24)
    )
    mask = (v >= lo) & (v < hi)
    pos = np.nonzero(mask)[0].astype(np.uint64)
    return np.stack([pos, v[mask].astype(np.uint64)], axis=1)


def _u64_candidates(data: bytes, lo: int, hi: int) -> np.ndarray:
    if len(data) < 8:
        return np.empty((0, 2), dtype=np.uint64)
    arr = np.frombuffer(data, dtype=np.uint8)
    n = len(data) - 7
    parts = arr[0:n].astype(np.uint64)
    for shift in range(1, 8):
        parts = parts | (arr[shift : n + shift].astype(np.uint64) << (8 * shift))
    mask = (parts >= lo) & (parts < hi)
    pos = np.nonzero(mask)[0].astype(np.uint64)
    return np.stack([pos, parts[mask]], axis=1)


def _movz_movk_values(data: bytes, lo: int, hi: int) -> set[int]:
    """Scan 4-byte-aligned ARM64 instructions for 64-bit `movz`/`movk` constants in `[lo, hi)`."""
    if len(data) < 8:
        return set()
    words = np.frombuffer(data[: len(data) // 4 * 4], dtype="<u4")
    is_mm = ((words >> 31) & 1) == 1
    opc = (words >> 23) & 0x1FF
    cand = np.nonzero(is_mm & ((opc == 0x1A5) | (opc == 0x1E5)) & ((words & 31) != 31))[0]
    tracked: dict[int, tuple[int, int, int]] = {}
    out: set[int] = set()
    for k in cand.tolist():
        w = int(words[k])
        reg = w & 31
        imm = (w >> 5) & 0xFFFF
        hw = (w >> 21) & 3
        if ((w >> 23) & 0x1FF) == 0x1A5:  # movz
            if hw == 0:
                tracked[reg] = (imm, 1, k)
            else:
                tracked.pop(reg, None)
            continue
        cur = tracked.get(reg)
        if cur is None or k - cur[2] > 6 or ((cur[1] >> hw) & 1):
            continue
        value = (cur[0] & ~(0xFFFF << (hw * 16))) | (imm << (hw * 16))
        filled = cur[1] | (1 << hw)
        tracked[reg] = (value, filled, cur[2])
        if (filled & 4) and lo <= value < hi:
            out.add(value)
    return out


def _merged_runs(
    writes: Sequence[Write],
    max_gap: int = 0,
) -> list[tuple[int, int, list[Write]]]:
    runs: list[list[Any]] = []
    for w in sorted(writes, key=lambda x: x.offset):
        if not w.new:
            continue
        if (
            runs
            and runs[-1][0] % 4 == 0
            and w.start % 4 == 0
            and 0 <= w.start - runs[-1][1] <= max_gap
        ):
            runs[-1][1] = max(runs[-1][1], w.end)
            runs[-1][2].append(w)
        else:
            runs.append([w.start, w.end, [w]])
    return [(s, e, ws) for s, e, ws in runs]


# ---------------------------------------------------------------------------
# 6. RAM Alias Exclusion & Census Audit
# ---------------------------------------------------------------------------


def check_ram_alias_census(
    final_image: bytes | bytearray,
    knowledge: KnowledgeBase,
    applied_writes: Sequence[Write],
    own_code_file_ranges: Sequence[tuple[int, int]],
) -> tuple[list[AuditFinding], dict[str, Any]]:
    """Reject own code inside FKB RAM alias windows and compute per-owner alias census."""
    profile = knowledge.profile
    windows: list[tuple[str, int, int, int]] = []
    ram_space = profile.address_spaces.get(AddressSpace.RAM_VA.value)
    for aw in knowledge.alias_windows():
        win_lo = profile.to_file_offset(Address(aw.address_space, aw.start))
        win_hi = profile.to_file_offset(Address(aw.address_space, aw.end))
        raw_ram_base = aw.metadata.get("ram_va_base")
        if raw_ram_base is not None:
            ram_base = int(raw_ram_base, 0) if isinstance(raw_ram_base, str) else int(raw_ram_base)
        elif ram_space is not None:
            ram_base = ram_space.base
        else:
            ram_base = 0
        windows.append((aw.region_id, win_lo, win_hi, ram_base))

    findings: list[AuditFinding] = []

    # 1. Hard exclusion: own code/trampolines MUST NOT intersect any alias window
    violations: list[dict[str, str]] = []
    for s, e in own_code_file_ranges:
        for reg_id, win_lo, win_hi, ram_base in windows:
            if s < win_hi and e > win_lo:
                violations.append(
                    {
                        "region_id": reg_id,
                        "code_start": hex(s),
                        "code_end": hex(e),
                        "window_start": hex(win_lo),
                        "window_end": hex(win_hi),
                        "ram_va_base": hex(ram_base),
                    }
                )
    if violations:
        findings.append(
            AuditFinding(
                "ram-alias-own-code",
                "ERROR",
                f"{len(violations)} own code/trampoline range(s) intersect RAM alias window",
                {"violations": violations},
            )
        )

    # 2. Census across all owners' applied writes
    by_owner: dict[str, list[Write]] = {}
    for w in applied_writes:
        by_owner.setdefault(w.owner, []).append(w)

    window_writes: dict[str, list[list[str]]] = {}
    window_bytes: dict[str, int] = {}
    cell_writers: dict[int, set[str]] = {}

    for owner, ws in sorted(by_owner.items()):
        clipped: list[tuple[int, int]] = []
        for w in ws:
            for _reg_id, win_lo, win_hi, _ram_base in windows:
                if w.start < win_hi and w.end > win_lo:
                    clipped.append((max(w.start, win_lo), min(w.end, win_hi)))
        clipped.sort()
        merged: list[list[int]] = []
        for s, e in clipped:
            if merged and s <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        window_writes[owner] = [[hex(s), hex(e)] for s, e in merged]
        window_bytes[owner] = sum(e - s for s, e in merged)
        for s, e in merged:
            for off in range(s, e):
                cell_writers.setdefault(off, set()).add(owner)

    references: dict[str, int] = {}
    cross_refs: list[dict[str, Any]] = []
    for owner, ws in sorted(by_owner.items()):
        refs: set[int] = set()
        for start, end, _run in _merged_runs(ws, _DIFF_BLOCK):
            if start >= len(final_image):
                continue
            data = bytes(final_image[start : min(end, len(final_image))])
            for _reg_id, win_lo, win_hi, ram_base in windows:
                if ram_base <= 0:
                    continue
                ram_hi = ram_base + (win_hi - win_lo)
                refs.update(int(v) for _, v in _u64_candidates(data, ram_base, ram_hi).tolist())
                if start % 4 == 0:
                    refs.update(_movz_movk_values(data, ram_base, ram_hi))
        references[owner] = len(refs)
        for v in sorted(refs):
            for _reg_id, win_lo, win_hi, ram_base in windows:
                ram_hi = ram_base + (win_hi - win_lo)
                if ram_base > 0 and ram_base <= v < ram_hi:
                    off = win_lo + (v - ram_base)
                    others: set[str] = set()
                    for d in range(8):
                        others |= cell_writers.get(off + d, set())
                    others.discard(owner)
                    if others:
                        cross_refs.append(
                            {
                                "owner": owner,
                                "ram_va": hex(v),
                                "file_off": hex(off),
                                "writers": sorted(others),
                            }
                        )

    census: dict[str, Any] = {
        "windows": [
            {
                "region_id": reg_id,
                "file_start": hex(win_lo),
                "file_end": hex(win_hi),
                "ram_va_base": hex(ram_base),
            }
            for reg_id, win_lo, win_hi, ram_base in windows
        ],
        "window_writes": window_writes,
        "window_bytes": window_bytes,
        "references": references,
        "cross_refs": cross_refs,
    }

    if not violations:
        findings.append(
            AuditFinding(
                "ram-alias-census",
                "PASS",
                f"Zero own code ranges in RAM alias window; {len(cross_refs)} cross-ref(s) recorded",
                census,
            )
        )

    return findings, census


# ---------------------------------------------------------------------------
# 7. Cross-Layer VA Pointer & DS Neighborhood Audit
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _OccRegion:
    start: int
    end: int
    owners: frozenset[str]


def _build_occupancy(writes: Sequence[Write]) -> list[_OccRegion]:
    events: list[tuple[int, int, str]] = []
    for w in writes:
        if w.new:
            events.append((w.start, 1, w.owner))
            events.append((w.end, -1, w.owner))
    events.sort(key=lambda x: (x[0], x[1]))
    active: dict[str, int] = {}
    regions: list[_OccRegion] = []
    prev_pos: int | None = None
    i = 0
    while i < len(events):
        pos = events[i][0]
        if prev_pos is not None and pos > prev_pos and active:
            regions.append(_OccRegion(prev_pos, pos, frozenset(active)))
        while i < len(events) and events[i][0] == pos:
            _, delta, owner = events[i]
            cnt = active.get(owner, 0) + delta
            if cnt <= 0:
                active.pop(owner, None)
            else:
                active[owner] = cnt
            i += 1
        prev_pos = pos
    return regions


def check_pointer_and_ds_audit(
    applied_writes: Sequence[Write],
    knowledge: KnowledgeBase,
    *,
    ds_mask_base: int = 0xA03D49D04,
    ds_mask_len: int = 0x20,
    ds_margin: int = 0x20,
    ds_own_owners: Sequence[str] | None = None,
    ram_lo: int = 0xA00000000,
    ram_hi: int = 0xA40000000,
    image_len: int | None = None,
) -> list[AuditFinding]:
    """Audit cross-layer VA pointers and ensure no foreign layer touches the SPAF DS neighborhood."""
    profile = knowledge.profile
    va_base = profile.main_va_base()
    max_img_len = (
        image_len
        if image_len is not None
        else (profile.main_size or profile.stock_main_size or 0x10000000)
    )
    va_hi = va_base + max_img_len

    # 1. Cross-layer VA pointer census
    regions = _build_occupancy(applied_writes)
    starts = [r.start for r in regions]

    def _find_region(off: int) -> _OccRegion | None:
        idx = bisect.bisect_right(starts, off) - 1
        if idx < 0:
            return None
        r = regions[idx]
        return r if r.start <= off < r.end else None

    pointer_hits: list[dict[str, Any]] = []
    seen: set[tuple[int, int]] = set()
    for w in applied_writes:
        if not w.new:
            continue
        for width, cand in (
            (4, _u32_candidates(w.new, va_base, va_hi)),
            (8, _u64_candidates(w.new, va_base, va_hi)),
        ):
            for pos, value in cand.tolist():
                key = (w.start + int(pos), int(value))
                if key in seen:
                    continue
                reg = _find_region(int(value) - va_base)
                if reg is not None and w.owner not in reg.owners:
                    seen.add(key)
                    pointer_hits.append(
                        {
                            "src_offset": hex(w.start + int(pos)),
                            "value": hex(int(value)),
                            "width": width,
                            "owner": w.owner,
                            "target_owners": sorted(reg.owners),
                        }
                    )

    # 2. DS neighborhood audit: foreign layers must not reference (lo - margin, hi + margin)
    ds_lo = ds_mask_base
    ds_hi = ds_mask_base + ds_mask_len
    allowed_ds_owners = (
        frozenset(ds_own_owners) if ds_own_owners is not None else _DEFAULT_DS_OWN_LAYERS
    )

    by_owner: dict[str, list[Write]] = {}
    for w in applied_writes:
        by_owner.setdefault(w.owner, []).append(w)

    ds_conflicts: list[dict[str, Any]] = []
    for owner, ws in sorted(by_owner.items()):
        if owner in allowed_ds_owners:
            continue
        ram_vals: set[int] = set()
        for _s, _e, run in _merged_runs(ws, 0):
            data = b"".join(w.new for w in run)
            ram_vals.update(int(v) for _, v in _u64_candidates(data, ram_lo, ram_hi).tolist())
            ram_vals.update(_movz_movk_values(data, ram_lo, ram_hi))
        for v in sorted(ram_vals):
            if ds_lo - ds_margin < v < ds_hi + ds_margin:
                ds_conflicts.append(
                    {
                        "owner": owner,
                        "ram_va": hex(v),
                        "ds_unit": [hex(ds_lo), hex(ds_hi)],
                        "margin": hex(ds_margin),
                    }
                )

    findings: list[AuditFinding] = []
    if ds_conflicts:
        findings.append(
            AuditFinding(
                "ds-neighborhood-audit",
                "ERROR",
                f"{len(ds_conflicts)} foreign RAM reference(s) collided with DS unit "
                f"[{ds_lo:#x}, {ds_hi:#x}) +/- {ds_margin:#x}",
                {"ds_conflicts": ds_conflicts, "pointer_hits_count": len(pointer_hits)},
            )
        )
    else:
        findings.append(
            AuditFinding(
                "pointer-and-ds-audit",
                "PASS",
                f"Zero DS neighborhood collisions around [{ds_lo:#x}, {ds_hi:#x}); "
                f"{len(pointer_hits)} cross-layer VA pointer(s) cataloged",
                {
                    "ds_unit": [hex(ds_lo), hex(ds_hi)],
                    "ds_margin": hex(ds_margin),
                    "ds_conflicts": [],
                    "pointer_hits": pointer_hits[:50],
                    "pointer_hits_count": len(pointer_hits),
                },
            )
        )
    return findings
