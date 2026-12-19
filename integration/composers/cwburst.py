"""Integration Composer: Card-WAV v0.1.1 continuous-burst kind-mask & tail-release fix.

Self-contained ModFusion Next integration composer (ZERO imports from ``src/z8aio/``).

Without modifying the pinned ``refs/z8-card-wav`` submodule source, this composer:

1. Resolves ``hook.cardwav.burst_gate1``, ``hook.cardwav.burst_gate2``,
   ``nikon.capture.frame_stop``, and ``nikon.capture.sequence_end`` from
   ``ctx.knowledge.symbols``.
2. Validates all preimages in ``working_preview`` and ``stock_main``:
   - ``ldr x8, [x0]`` before both kind gates (``gate1 - 4``, ``gate2 - 4``)
   - ``cmp x8, #6`` at both kind gates (``gate1``, ``gate2``)
   - ``mov w11, #6`` constant-propagated slot kind at ``gate2 + 8``
   - ``frame_stop`` branches into Card-WAV unit ``[0x44F6C000, 0x44F74000)`` and
     equals stock ``0xD28E0129`` (``movz x9, #0x7009``) in ``stock_main``
   - ``sequence_end`` equals ``0xD28E0288`` (``movz x8, #0x7014``) with intact
     tail instructions at ``+4``, ``+8``, and ``+16``.
3. Allocates 192 B (``0xC0``) exclusively through ``ctx.code_allocator`` using policy
   slot ``integration.cwburst`` (alignment ``0x200``; never hardcoded).
4. Verifies the allocated 192 B slot is strictly zero in ``stock_main``, ``base_main``,
   and ``working_preview``.
5. Synthesizes and Capstone-verifies all 3 shims at ``allocated_va + 0x00`` (44 B),
   ``allocated_va + 0x40`` (44 B), and ``allocated_va + 0x80`` (56 B) using
   ``CXX_KIND_MASK = 0x2222040`` (``{6, 13, 17, 21, 25}``) and
   ``STATE_BASE = 0xA04B89594``.
6. Emits 8 ``INTEGRATION_DERIVED`` ``Modification``s:
   - 3 ``CodeInjection`` shims (``shim_a``, ``shim_b``, ``shim_c``)
   - 5 ``InstructionPatch`` mods (``gate1``, ``gate2``, ``kind_const``,
     ``frame_stop_revert`` back to stock ``0xD28E0129``, and ``seq_end`` branch to ``shim_c``)
   each with exact preimages and explicit DAG dependencies on Card-WAV modifications.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.core.ids import sha256_bytes
from framework.engine.linker import decode_arm64_branch_target, encode_arm64_branch
from framework.integration.base import (
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.knowledge.profile import FirmwareProfile
from framework.knowledge.structures import KnowledgeBase
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    CodeInjection,
    InstructionPatch,
    ResourceAppend,
)
from framework.resources.registry import Allocation, ResourceConflictError, ResourceKind

INTEGRATION_ID = "cwburst"
FEATURE_ID = "integration.cwburst"
POLICY_SLOT = "integration.cwburst"
ALIGNMENT = 0x200
SHIM_SUB_ALIGNMENT = 0x40
TOTAL_SHIM_SIZE = 0xC0  # 192 B: shim_a@+0x00 (44 B), shim_b@+0x40 (44 B), shim_c@+0x80 (56 B)

SHIM_A_OFFSET = 0x00
SHIM_B_OFFSET = 0x40
SHIM_C_OFFSET = 0x80
SHIM_A_LEN = 44
SHIM_B_LEN = 44
SHIM_C_LEN = 56

GATE1_SYMBOL = "hook.cardwav.burst_gate1"
GATE2_SYMBOL = "hook.cardwav.burst_gate2"
KIND_CONST_SYMBOL = "hook.cardwav.burst_kind_const"
FRAME_STOP_SYMBOL = "nikon.capture.frame_stop"
SEQ_END_SYMBOL = "nikon.capture.sequence_end"

# Stock cyclic continuous-burst sound kinds (bitmask constructed at 0x40F9CEAC)
CXX_KINDS: tuple[int, ...] = (6, 13, 17, 21, 25)
CXX_KIND_MASK = 0x2222040

# Card-WAV unit address range for frame_stop hook target validation
UNIT_VA = 0x44F6C000
UNIT_WINDOW_SIZE = 0x8000

# Preimage and replacement instruction words
LDR_KIND = 0xF9400008  # ldr x8, [x0]
CMP_KIND6 = 0xF100191F  # cmp x8, #6
MOV_W11_6 = 0x528000CB  # mov w11, #6
LDR_W11_ARGS0 = 0xB940000B  # ldr w11, [x0]
FRAME_STOP_STOCK = 0xD28E0129  # movz x9, #0x7009
SEQ_END_ORIG = 0xD28E0288  # movz x8, #0x7014

# Sequence-end tail instructions relative to seq_end_va (clearing 0xA03BC7014)
SEQ_END_TAIL_CHECKS: tuple[tuple[int, int], ...] = (
    (0x04, 0xF2A07788),  # movk x8, #0x3bc, lsl #16
    (0x08, 0xF2C00148),  # movk x8, #0xa, lsl #32
    (0x10, 0x3900011F),  # strb wzr, [x8]
)

# Card-WAV runtime state layout anchored at &cxx_stops = P + 0x594
STATE_BASE = 0xA04B89594
CXX_ENABLED_OFF = -0x18  # P + 0x57C
CXX_RELEASE_OFF = 0x3C  # P + 0x5D0
CXX_STOPS_OFF = 0  # P + 0x594

DEFAULT_CARDWAV_UNIT_DEP = "card_wav.appended.unit"
DEFAULT_CARDWAV_FRAME_STOP_DEP = "card_wav.hook.0x40f9d00c"
REQUIRED_CAPABILITY = "boot-copy-extended-40c00000"

# Self-contained AArch64 instruction encodings for kind-gate & sequence-end shims
_CMP_X8_31 = 0xF1007D1F  # cmp x8, #0x1f
_MOV_X9_1 = 0xD2800029  # mov x9, #1
_LSL_X9_X9_X8 = 0x9AC82129  # lsl x9, x9, x8
_MOVZ_X10_MASK_LO = 0xD2800000 | ((CXX_KIND_MASK & 0xFFFF) << 5) | 10  # movz x10, #0x2040
_MOVK_X10_MASK_HI = 0xF2A00000 | (((CXX_KIND_MASK >> 16) & 0xFFFF) << 5) | 10  # movk x10, #0x222, lsl #16
_TST_X9_X10 = 0xEA0A013F  # tst x9, x10
_MOV_X8_6 = 0xD28000C8  # mov x8, #6

_MOVZ_X9_STATE = 0xD2800000 | ((STATE_BASE & 0xFFFF) << 5) | 9  # movz x9, #0x9594
_MOVK_X9_4B8 = 0xF2A00000 | (((STATE_BASE >> 16) & 0xFFFF) << 5) | 9  # movk x9, #0x4b8, lsl #16
_MOVK_X9_A = 0xF2C00000 | (((STATE_BASE >> 32) & 0xFFFF) << 5) | 9  # movk x9, #0xa, lsl #32
_LDUR_W10_EN = 0xB85E812A  # ldur w10, [x9, #-0x18]
_LDR_W10_REL = 0xB9403D2A  # ldr w10, [x9, #0x3c]
_MOV_W10_1 = 0x5280002A  # mov w10, #1
_STR_W10_REL = 0xB9003D2A  # str w10, [x9, #0x3c]
_LDR_W10_STOPS = 0xB940012A  # ldr w10, [x9]
_ADD_W10_1 = 0x1100054A  # add w10, w10, #1
_STR_W10_STOPS = 0xB900012A  # str w10, [x9]


@dataclass(frozen=True)
class CwburstSpec:
    """Validated 5 patch words (with preimages) and 3 Capstone-verified shims."""

    gate1_va: int
    gate2_va: int
    kind_const_va: int
    frame_stop_va: int
    seq_end_va: int
    gate1_word: int
    gate2_word: int
    kind_const_word: int
    frame_stop_stock_word: int
    seq_end_word: int
    shim_a: bytes
    shim_b: bytes
    shim_c: bytes
    shim_a_va: int
    shim_b_va: int
    shim_c_va: int
    gate1_pre: int
    gate2_pre: int
    kind_const_pre: int
    frame_stop_pre: int
    seq_end_pre: int


def _va_to_off(profile: FirmwareProfile, va: int) -> int:
    return profile.to_file_offset(Address(AddressSpace.MAIN_VA.value, va))


def _read_slice(
    img: bytes | bytearray,
    profile: FirmwareProfile,
    va: int,
    size: int,
    label: str,
) -> bytes:
    off = _va_to_off(profile, va)
    if off < 0 or off + size > len(img):
        raise IntegrationError(
            f"cwburst: {label} range [{va:#x}, {va + size:#x}) "
            f"(file [{off:#x}, {off + size:#x})) out of bounds ({len(img):#x})"
        )
    return bytes(img[off : off + size])


def _word_at_va(img: bytes | bytearray, profile: FirmwareProfile, va: int, label: str) -> int:
    return struct.unpack("<I", _read_slice(img, profile, va, 4, label))[0]


def _imm19(delta: int, what: str) -> int:
    if delta % 4 != 0:
        raise ValueError(f"{what} delta not multiple of 4: {delta}")
    off = delta // 4
    if not (-0x40000 <= off < 0x40000):
        raise ValueError(f"{what} delta out of signed 19-bit range: {delta}")
    return off & 0x7FFFF


def _b_cond(cond: int, delta: int) -> int:
    """``b.cond pc+delta`` (``cond``: 0x0=eq, 0x8=hi)."""
    if not (0 <= cond <= 0xF):
        raise ValueError(f"b.cond condition out of range: {cond}")
    return 0x54000000 | (_imm19(delta, "b.cond") << 5) | cond


def _cbz_w(rt: int, delta: int) -> int:
    """``cbz Wt, pc+delta``."""
    if not (0 <= rt <= 31):
        raise ValueError(f"cbz register out of range: {rt}")
    return 0x34000000 | (_imm19(delta, "cbz") << 5) | rt


def _cbnz_w(rt: int, delta: int) -> int:
    """``cbnz Wt, pc+delta``."""
    if not (0 <= rt <= 31):
        raise ValueError(f"cbnz register out of range: {rt}")
    return 0x35000000 | (_imm19(delta, "cbnz") << 5) | rt


def _disasm_assert(shim: bytes, va: int, expected: list[tuple[str, str]]) -> None:
    """Disassemble every instruction with Capstone and assert exact mnemonic/operand match."""
    import capstone

    cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    got = [(i.mnemonic, i.op_str) for i in cs.disasm(shim, va)]
    if [f"{m} {o}" for m, o in got] != [f"{m} {o}" for m, o in expected]:
        raise IntegrationError(
            f"cwburst: shim at {va:#x} disassembly mismatch:\n  got      {got}\n  expected {expected}"
        )


def _kind_gate_shim(shim_va: int, return_va: int) -> bytes:
    """Synthesize and Capstone-verify a 44 B (11-insn) kind bitmask membership shim."""
    words = (
        _CMP_X8_31,  # 0: kind > 31 -> not in set
        _b_cond(0x8, 8 * 4),  # 1: b.hi -> 9 (final cmp, x8 != 6)
        _MOV_X9_1,  # 2: x9 = 1
        _LSL_X9_X9_X8,  # 3: x9 = 1 << kind
        _MOVZ_X10_MASK_LO,  # 4: x10 = 0x2040
        _MOVK_X10_MASK_HI,  # 5: x10 = 0x2222040
        _TST_X9_X10,  # 6: (1 << kind) & mask
        _b_cond(0x0, 2 * 4),  # 7: b.eq -> 9 (not in set)
        _MOV_X8_6,  # 8: in set -> x8 = 6
        CMP_KIND6,  # 9: cmp x8, #6 (flags match original b.ne)
        encode_arm64_branch(shim_va + 10 * 4, return_va, link=False),  # 10: b return_va
    )
    shim = b"".join(struct.pack("<I", w) for w in words)
    if len(shim) != SHIM_A_LEN:
        raise IntegrationError(f"cwburst: kind gate shim length {len(shim)} != {SHIM_A_LEN}")
    _disasm_assert(
        shim,
        shim_va,
        [
            ("cmp", "x8, #0x1f"),
            ("b.hi", f"#{hex(shim_va + 9 * 4)}"),
            ("mov", "x9, #1"),
            ("lsl", "x9, x9, x8"),
            ("mov", "x10, #0x2040"),
            ("movk", "x10, #0x222, lsl #16"),
            ("tst", "x9, x10"),
            ("b.eq", f"#{hex(shim_va + 9 * 4)}"),
            ("mov", "x8, #6"),
            ("cmp", "x8, #6"),
            ("b", f"#{hex(return_va)}"),
        ],
    )
    return shim


def _seq_end_shim(shim_va: int, seq_end_next_va: int) -> bytes:
    """Synthesize and Capstone-verify the 56 B (14-insn) sequence-end tail-release shim."""
    words = (
        _MOVZ_X9_STATE,  # 0: x9 = 0xA04B89594 (&cxx_stops)
        _MOVK_X9_4B8,  # 1:
        _MOVK_X9_A,  # 2:
        _LDUR_W10_EN,  # 3: w10 = cxx_enabled
        _cbz_w(10, 8 * 4),  # 4: cbz w10 -> 12 (replay)
        _LDR_W10_REL,  # 5: w10 = cxx_release
        _cbnz_w(10, 6 * 4),  # 6: cbnz w10 -> 12 (replay)
        _MOV_W10_1,  # 7: w10 = 1
        _STR_W10_REL,  # 8: cxx_release = 1
        _LDR_W10_STOPS,  # 9: w10 = cxx_stops
        _ADD_W10_1,  # 10: w10 += 1
        _STR_W10_STOPS,  # 11: cxx_stops = w10
        SEQ_END_ORIG,  # 12: replay movz x8, #0x7014
        encode_arm64_branch(shim_va + 13 * 4, seq_end_next_va, link=False),  # 13: b seq_end+4
    )
    shim = b"".join(struct.pack("<I", w) for w in words)
    if len(shim) != SHIM_C_LEN:
        raise IntegrationError(f"cwburst: seq_end shim length {len(shim)} != {SHIM_C_LEN}")
    _disasm_assert(
        shim,
        shim_va,
        [
            ("mov", "x9, #0x9594"),
            ("movk", "x9, #0x4b8, lsl #16"),
            ("movk", "x9, #0xa, lsl #32"),
            ("ldur", "w10, [x9, #-0x18]"),
            ("cbz", f"w10, #{hex(shim_va + 12 * 4)}"),
            ("ldr", "w10, [x9, #0x3c]"),
            ("cbnz", f"w10, #{hex(shim_va + 12 * 4)}"),
            ("mov", "w10, #1"),
            ("str", "w10, [x9, #0x3c]"),
            ("ldr", "w10, [x9]"),
            ("add", "w10, w10, #1"),
            ("str", "w10, [x9]"),
            ("mov", "x8, #0x7014"),
            ("b", f"#{hex(seq_end_next_va)}"),
        ],
    )
    return shim


def _validate_structure_offsets(knowledge: KnowledgeBase | None) -> None:
    if knowledge is None or "cardwav.runtime_state" not in knowledge.structures:
        return
    struct_def = knowledge.structures["cardwav.runtime_state"]
    stops_off = struct_def.get_field("cxx_stops").offset
    en_off = struct_def.get_field("cxx_enabled").offset - stops_off
    rel_off = struct_def.get_field("cxx_release").offset - stops_off
    if en_off != CXX_ENABLED_OFF or rel_off != CXX_RELEASE_OFF:
        raise IntegrationError(
            f"cwburst: FKB cardwav.runtime_state offsets drifted: "
            f"enabled={en_off:#x} (want {CXX_ENABLED_OFF:#x}), "
            f"release={rel_off:#x} (want {CXX_RELEASE_OFF:#x})"
        )


def _validate_preimages(
    working_preview: bytes | bytearray,
    stock_main: bytes,
    *,
    profile: FirmwareProfile,
    knowledge: KnowledgeBase | None,
    gate1_va: int,
    gate2_va: int,
    frame_stop_va: int,
    seq_end_va: int,
) -> tuple[int, int, int, int, int]:
    """Validate all 5 cwburst sites, preceding loads, stock frame_stop, and seq_end tail."""
    _validate_structure_offsets(knowledge)

    kind_load1_va = gate1_va - 4
    kind_load2_va = gate2_va - 4
    kind_const_va = gate2_va + 8

    # 1) Preceding ldr x8, [x0] at gate1-4 and gate2-4
    for load_va in (kind_load1_va, kind_load2_va):
        w = _word_at_va(working_preview, profile, load_va, "kind load")
        if w != LDR_KIND:
            raise IntegrationError(
                f"cwburst: kind load at {load_va:#x} is not ldr x8,[x0]: {w:#010x}"
            )

    # 2) cmp x8, #6 at gate1 and gate2
    gate1_pre = _word_at_va(working_preview, profile, gate1_va, "burst gate1")
    gate2_pre = _word_at_va(working_preview, profile, gate2_va, "burst gate2")
    if gate1_pre != CMP_KIND6 or gate2_pre != CMP_KIND6:
        raise IntegrationError(
            f"cwburst: kind gates drifted: gate1={gate1_pre:#010x} gate2={gate2_pre:#010x} "
            f"(expected {CMP_KIND6:#010x})"
        )

    # 3) mov w11, #6 at kind_const_va (gate2 + 8)
    kind_const_pre = _word_at_va(working_preview, profile, kind_const_va, "slot-kind constant")
    if kind_const_pre != MOV_W11_6:
        raise IntegrationError(
            f"cwburst: slot-kind constant at {kind_const_va:#x} is not mov w11,#6: "
            f"{kind_const_pre:#010x}"
        )

    # 4) frame_stop must branch into Card-WAV unit [0x44F6C000, 0x44F74000) and be stock 0xD28E0129
    frame_stop_pre = _word_at_va(working_preview, profile, frame_stop_va, "frame_stop hook")
    hook_target = decode_arm64_branch_target(frame_stop_pre, frame_stop_va)
    if hook_target is None or not (UNIT_VA <= hook_target < UNIT_VA + UNIT_WINDOW_SIZE):
        raise IntegrationError(
            f"cwburst: frame-stop site {frame_stop_va:#x} does not branch into the "
            f"card-wav unit [{UNIT_VA:#x}, {UNIT_VA + UNIT_WINDOW_SIZE:#x}): {frame_stop_pre:#010x}"
        )
    stock_word = _word_at_va(stock_main, profile, frame_stop_va, "stock frame_stop")
    if stock_word != FRAME_STOP_STOCK:
        raise IntegrationError(
            f"cwburst: stock word at {frame_stop_va:#x} is not movz x9,#0x7009: "
            f"{stock_word:#010x}"
        )

    # 5) sequence_end entry must be movz x8, #0x7014 with intact tail at +4/+8/+16
    seq_end_pre = _word_at_va(working_preview, profile, seq_end_va, "seq_end entry")
    if seq_end_pre != SEQ_END_ORIG:
        raise IntegrationError(
            f"cwburst: seq-end site {seq_end_va:#x} is not movz x8,#0x7014: {seq_end_pre:#010x}"
        )
    for rel_off, expect in SEQ_END_TAIL_CHECKS:
        tail_va = seq_end_va + rel_off
        w = _word_at_va(working_preview, profile, tail_va, f"seq_end+{rel_off:#x}")
        if w != expect:
            raise IntegrationError(
                f"cwburst: seq-end function tail drifted at {tail_va:#x}: "
                f"{w:#010x} != {expect:#010x}"
            )

    return gate1_pre, gate2_pre, kind_const_pre, frame_stop_pre, seq_end_pre


def derive_cwburst_spec(
    working_preview: bytes | bytearray,
    stock_main: bytes,
    base_main: bytes,
    *,
    allocated_va: int,
    profile: FirmwareProfile,
    gate1_va: int,
    gate2_va: int,
    frame_stop_va: int,
    seq_end_va: int,
    knowledge: KnowledgeBase | None = None,
) -> CwburstSpec:
    """Validate all cwburst invariants and synthesize the 3 shims and 5 patch words.

    ``allocated_va`` MUST come from ``CodeAllocator`` (no hardcoded fallback).
    """
    if allocated_va % 4 != 0:
        raise IntegrationError(f"cwburst: allocated_va {allocated_va:#x} is not 4-byte aligned")

    gate1_pre, gate2_pre, kind_const_pre, frame_stop_pre, seq_end_pre = _validate_preimages(
        working_preview,
        stock_main,
        profile=profile,
        knowledge=knowledge,
        gate1_va=gate1_va,
        gate2_va=gate2_va,
        frame_stop_va=frame_stop_va,
        seq_end_va=seq_end_va,
    )

    # Allocated 192 B region must be all zero in stock, base, and working_preview
    for img_name, img in (
        ("stock", stock_main),
        ("base", base_main),
        ("working_preview", working_preview),
    ):
        region = _read_slice(img, profile, allocated_va, TOTAL_SHIM_SIZE, f"{img_name} shim slot")
        if any(region):
            raise IntegrationError(
                f"cwburst: shim region {allocated_va:#x}..{allocated_va + TOTAL_SHIM_SIZE:#x} "
                f"not zero in {img_name}"
            )

    shim_a_va = allocated_va + SHIM_A_OFFSET
    shim_b_va = allocated_va + SHIM_B_OFFSET
    shim_c_va = allocated_va + SHIM_C_OFFSET
    kind_const_va = gate2_va + 8

    try:
        shim_a = _kind_gate_shim(shim_a_va, gate1_va + 4)
        shim_b = _kind_gate_shim(shim_b_va, gate2_va + 4)
        shim_c = _seq_end_shim(shim_c_va, seq_end_va + 4)
        gate1_word = encode_arm64_branch(gate1_va, shim_a_va, link=False)
        gate2_word = encode_arm64_branch(gate2_va, shim_b_va, link=False)
        seq_end_word = encode_arm64_branch(seq_end_va, shim_c_va, link=False)
    except ValueError as exc:
        raise IntegrationError(f"cwburst: branch/shim encoding failed: {exc}") from exc

    return CwburstSpec(
        gate1_va=gate1_va,
        gate2_va=gate2_va,
        kind_const_va=kind_const_va,
        frame_stop_va=frame_stop_va,
        seq_end_va=seq_end_va,
        gate1_word=gate1_word,
        gate2_word=gate2_word,
        kind_const_word=LDR_W11_ARGS0,
        frame_stop_stock_word=FRAME_STOP_STOCK,
        seq_end_word=seq_end_word,
        shim_a=shim_a,
        shim_b=shim_b,
        shim_c=shim_c,
        shim_a_va=shim_a_va,
        shim_b_va=shim_b_va,
        shim_c_va=shim_c_va,
        gate1_pre=gate1_pre,
        gate2_pre=gate2_pre,
        kind_const_pre=kind_const_pre,
        frame_stop_pre=frame_stop_pre,
        seq_end_pre=seq_end_pre,
    )


def _resolve_verified_va(ctx: IntegrationContext, symbol_id: str) -> int:
    try:
        sym = ctx.knowledge.symbols.get(symbol_id)
        binding = sym.require_verified_address(ctx.profile.profile_id)
    except (KeyError, ValueError) as exc:
        raise IntegrationError(
            f"cwburst: failed to resolve verified FKB symbol {symbol_id!r}: {exc}"
        ) from exc
    return ctx.profile.to_main_va(binding.address)


def _collect_cardwav_mods(ctx: IntegrationContext) -> list[Modification]:
    candidates: list[Modification] = []
    if ctx.registry is not None:
        candidates.extend(ctx.registry.active_modifications())
    for adapter_id in sorted(ctx.adapter_outputs):
        candidates.extend(ctx.adapter_outputs[adapter_id].modifications)
    seen: dict[str, Modification] = {}
    for mod in sorted(candidates, key=lambda m: m.modification_id):
        if (
            mod.feature_id == "card_wav.custom_shutter_sound"
            or mod.modification_id.startswith("card_wav.")
        ):
            seen.setdefault(mod.modification_id, mod)
    return list(seen.values())


def _find_cardwav_unit_mod_id(ctx: IntegrationContext, gate1_va: int) -> str:
    gate1_off = _va_to_off(ctx.profile, gate1_va)
    for mod in _collect_cardwav_mods(ctx):
        if mod.tag == "appended-unit":
            return mod.modification_id
        if isinstance(mod.operation, ResourceAppend) and mod.operation.region_name == "appended-unit":
            return mod.modification_id
        if mod.resolved_target is not None and mod.resolved_target.size > 0:
            lo = ctx.profile.to_file_offset(
                Address(mod.resolved_target.address_space, mod.resolved_target.offset)
            )
            if lo <= gate1_off and gate1_off + 4 <= lo + mod.resolved_target.size:
                return mod.modification_id
    shared_id = ctx.shared_state.get("cardwav_appended_unit_mod_id")
    if isinstance(shared_id, str) and shared_id:
        return shared_id
    return DEFAULT_CARDWAV_UNIT_DEP


def _find_cardwav_frame_stop_mod_id(ctx: IntegrationContext, frame_stop_va: int) -> str:
    fs_off = _va_to_off(ctx.profile, frame_stop_va)
    for mod in _collect_cardwav_mods(ctx):
        start_off: int | None = None
        end_off: int | None = None
        if mod.resolved_target is not None and mod.resolved_target.size > 0:
            start_off = ctx.profile.to_file_offset(
                Address(mod.resolved_target.address_space, mod.resolved_target.offset)
            )
            end_off = start_off + mod.resolved_target.size
        elif mod.target.address is not None and mod.target.size > 0:
            start_off = ctx.profile.to_file_offset(mod.target.address)
            end_off = start_off + mod.target.size
        if start_off is not None and end_off is not None and start_off <= fs_off and fs_off + 4 <= end_off:
            return mod.modification_id
    shared_id = ctx.shared_state.get("cardwav_frame_stop_mod_id")
    if isinstance(shared_id, str) and shared_id:
        return shared_id
    return DEFAULT_CARDWAV_FRAME_STOP_DEP


def _obtain_allocation(
    ctx: IntegrationContext,
    *,
    feature_id: str,
    alloc_mod_id: str,
    reach_vas: tuple[int, ...],
    preview_bytes: bytes,
) -> Allocation:
    allocator = ctx.code_allocator
    if allocator is None:
        raise IntegrationError("cwburst requires ctx.code_allocator")
    if allocator.occupancy.has(POLICY_SLOT):
        alloc = allocator.occupancy.get(POLICY_SLOT)
        if alloc.va is None:
            raise IntegrationError(f"cwburst: allocation {POLICY_SLOT!r} lacks MAIN_VA")
        if alloc.size < TOTAL_SHIM_SIZE:
            raise IntegrationError(
                f"cwburst: allocation {POLICY_SLOT!r} size {alloc.size} < {TOTAL_SHIM_SIZE}"
            )
        if alloc.va % ALIGNMENT != 0:
            raise IntegrationError(
                f"cwburst: allocation {POLICY_SLOT!r} VA {alloc.va:#x} "
                f"not aligned to {ALIGNMENT:#x}"
            )
        return alloc
    try:
        return allocator.allocate(
            resource_id=POLICY_SLOT,
            owner_feature=feature_id,
            modification_id=alloc_mod_id,
            size=TOTAL_SHIM_SIZE,
            alignment=ALIGNMENT,
            kind=ResourceKind.HOOK_TRAMPOLINE,
            branch_reach_from_vas=reach_vas,
            image=preview_bytes,
            require_zero=True,
        )
    except ResourceConflictError as exc:
        raise IntegrationError(
            f"cwburst: CodeAllocator failed for {POLICY_SLOT!r}: {exc}"
        ) from exc


@dataclass
class CwburstComposer:
    """IntegrationComposer fixing Card-WAV v0.1.1 continuous-burst kind gates & tail release."""

    spec: IntegrationSpec

    def is_applicable(self, ctx: IntegrationContext) -> bool:
        return (
            "fenestra.pure_el1" in ctx.enabled_features
            and "card_wav.custom_shutter_sound" in ctx.enabled_features
            and ctx.profile.has_capability(REQUIRED_CAPABILITY)
        )

    def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
        if ctx.stock_main is None:
            raise IntegrationError("cwburst requires ctx.stock_main")
        if ctx.base_main is None:
            raise IntegrationError("cwburst requires ctx.base_main")
        preview = ctx.ensure_working_preview()

        gate1_va = _resolve_verified_va(ctx, GATE1_SYMBOL)
        gate2_va = _resolve_verified_va(ctx, GATE2_SYMBOL)
        frame_stop_va = _resolve_verified_va(ctx, FRAME_STOP_SYMBOL)
        seq_end_va = _resolve_verified_va(ctx, SEQ_END_SYMBOL)

        # Validate preimages BEFORE allocating a CodeAllocator slot
        _validate_preimages(
            preview,
            ctx.stock_main,
            profile=ctx.profile,
            knowledge=ctx.knowledge,
            gate1_va=gate1_va,
            gate2_va=gate2_va,
            frame_stop_va=frame_stop_va,
            seq_end_va=seq_end_va,
        )

        feature_id = self.spec.capability_id or FEATURE_ID
        shim_a_mod_id = f"{feature_id}.shim_a"
        shim_b_mod_id = f"{feature_id}.shim_b"
        shim_c_mod_id = f"{feature_id}.shim_c"
        reach_vas = (gate1_va, gate2_va, seq_end_va)

        alloc = _obtain_allocation(
            ctx,
            feature_id=feature_id,
            alloc_mod_id=shim_a_mod_id,
            reach_vas=reach_vas,
            preview_bytes=bytes(preview),
        )
        assert alloc.va is not None
        allocated_va = alloc.va

        cw_spec = derive_cwburst_spec(
            preview,
            ctx.stock_main,
            ctx.base_main,
            allocated_va=allocated_va,
            profile=ctx.profile,
            gate1_va=gate1_va,
            gate2_va=gate2_va,
            frame_stop_va=frame_stop_va,
            seq_end_va=seq_end_va,
            knowledge=ctx.knowledge,
        )

        unit_dep = _find_cardwav_unit_mod_id(ctx, gate1_va)
        frame_stop_dep = _find_cardwav_frame_stop_mod_id(ctx, frame_stop_va)
        revision = resolve_modfusion_revision(ctx.repo_root)
        prov = Provenance(
            source_project="z8-modfusion",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            source_revision=revision,
            license="AGPL-3.0-only",
            analysis_references=self.spec.evidence_refs,
            evidence_ids=("ev.r32.symbols.static", "ev.r32.device.historical_0xF9CAEA98"),
            notes=(
                f"Card-WAV continuous-burst kind-mask ({CXX_KIND_MASK:#x}) & "
                f"sequence-end ({seq_end_va:#x}) tail-release fix at {allocated_va:#x}"
            ),
        )

        def _make_shim_mod(
            mod_id: str,
            resource_id: str,
            tag: str,
            shim_va: int,
            shim_bytes: bytes,
            shim_reach: tuple[int, ...],
            priority: int,
        ) -> Modification:
            off = _va_to_off(ctx.profile, shim_va)
            zero_pre = b"\x00" * len(shim_bytes)
            return Modification(
                modification_id=mod_id,
                feature_id=feature_id,
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=(feature_id,),
                executable=True,
                target=TargetSpec.from_main_va(
                    shim_va,
                    len(shim_bytes),
                    expected_preimage_hex=zero_pre.hex(),
                    symbol_id=resource_id,
                ),
                operation=CodeInjection(
                    resource_id=resource_id,
                    code_hex=shim_bytes.hex(),
                    alignment=SHIM_SUB_ALIGNMENT,
                    executable=True,
                    require_zero_preimage=True,
                    preferred_va=shim_va,
                    branch_reach_from_vas=shim_reach,
                ),
                preconditions=(f"zero_region:{shim_va:#x}+{len(shim_bytes):#x}",),
                postconditions=(f"cwburst_shim_written:{shim_va:#x}+{len(shim_bytes):#x}",),
                resource_requests=(
                    {
                        "resource_id": resource_id,
                        "policy_slot": POLICY_SLOT,
                        "kind": ResourceKind.HOOK_TRAMPOLINE.value,
                        "size": len(shim_bytes),
                        "alignment": SHIM_SUB_ALIGNMENT,
                        "executable": True,
                    },
                ),
                compatibility_requirements=(f"capability:{REQUIRED_CAPABILITY}",),
                evidence=self.spec.evidence_refs,
                dependencies=(),
                constraints=("capability:aarch64", f"capability:{REQUIRED_CAPABILITY}"),
                provenance=prov,
                verification=self.spec.validation_requirements,
                priority=priority,
                tag=tag,
                resolved_target=ResolvedTarget(
                    symbol_id=resource_id,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=off,
                    size=len(shim_bytes),
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    evidence_ids=prov.evidence_ids,
                    preimage_sha256=sha256_bytes(zero_pre),
                    profile_id=ctx.profile.profile_id,
                ),
            )

        def _make_patch_mod(
            mod_id: str,
            tag: str,
            patch_va: int,
            old_word: int,
            new_word: int,
            old_asm: str,
            new_asm: str,
            *,
            symbol_id: str,
            use_semantic_symbol: bool,
            allow_append: bool,
            dependencies: tuple[str, ...],
            priority: int,
        ) -> Modification:
            off = _va_to_off(ctx.profile, patch_va)
            old_b = struct.pack("<I", old_word)
            new_b = struct.pack("<I", new_word)
            if use_semantic_symbol:
                target = TargetSpec(
                    method=LocatorMethod.SEMANTIC_SYMBOL.value,
                    symbol_id=symbol_id,
                    size=4,
                    allow_append=allow_append,
                )
                loc_method = LocatorMethod.SEMANTIC_SYMBOL.value
            else:
                target = TargetSpec(
                    method=LocatorMethod.EXACT_ADDRESS.value,
                    symbol_id=symbol_id,
                    address=Address(AddressSpace.MAIN_VA.value, patch_va),
                    size=4,
                    allow_append=allow_append,
                )
                loc_method = LocatorMethod.EXACT_ADDRESS.value
            return Modification(
                modification_id=mod_id,
                feature_id=feature_id,
                source_type=ModificationSourceType.INTEGRATION_DERIVED,
                capability_ids=(feature_id,),
                executable=True,
                target=target,
                operation=InstructionPatch(
                    old_hex=old_b.hex(),
                    new_hex=new_b.hex(),
                    architecture="aarch64",
                    old_asm=old_asm,
                    new_asm=new_asm,
                ),
                preconditions=(f"post_placement_preimage:{patch_va:#x}=={old_b.hex()}",),
                postconditions=(f"cwburst_patch:{patch_va:#x}=={new_b.hex()}",),
                compatibility_requirements=(f"capability:{REQUIRED_CAPABILITY}",),
                evidence=self.spec.evidence_refs,
                dependencies=dependencies,
                constraints=("capability:aarch64", f"capability:{REQUIRED_CAPABILITY}"),
                conflict_policy="CHAIN",
                provenance=prov,
                verification=self.spec.validation_requirements,
                priority=priority,
                tag=tag,
                resolved_target=ResolvedTarget(
                    symbol_id=symbol_id,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=off,
                    size=4,
                    locator_method=loc_method,
                    confidence=1.0,
                    evidence_ids=prov.evidence_ids,
                    preimage_sha256=sha256_bytes(old_b),
                    profile_id=ctx.profile.profile_id,
                ),
            )

        mod_shim_a = _make_shim_mod(
            shim_a_mod_id,
            f"{POLICY_SLOT}.shim_a",
            "cwburst-shim-a",
            cw_spec.shim_a_va,
            cw_spec.shim_a,
            (cw_spec.gate1_va, cw_spec.gate1_va + 4),
            340,
        )
        mod_shim_b = _make_shim_mod(
            shim_b_mod_id,
            f"{POLICY_SLOT}.shim_b",
            "cwburst-shim-b",
            cw_spec.shim_b_va,
            cw_spec.shim_b,
            (cw_spec.gate2_va, cw_spec.gate2_va + 4),
            341,
        )
        mod_shim_c = _make_shim_mod(
            shim_c_mod_id,
            f"{POLICY_SLOT}.shim_c",
            "cwburst-shim-c",
            cw_spec.shim_c_va,
            cw_spec.shim_c,
            (cw_spec.seq_end_va, cw_spec.seq_end_va + 4),
            342,
        )

        mod_gate1 = _make_patch_mod(
            f"{feature_id}.gate1",
            "cwburst-gate1",
            cw_spec.gate1_va,
            cw_spec.gate1_pre,
            cw_spec.gate1_word,
            "cmp x8, #6",
            f"b {cw_spec.shim_a_va:#x}",
            symbol_id=GATE1_SYMBOL,
            use_semantic_symbol=True,
            allow_append=True,
            dependencies=(unit_dep, shim_a_mod_id),
            priority=350,
        )
        mod_gate2 = _make_patch_mod(
            f"{feature_id}.gate2",
            "cwburst-gate2",
            cw_spec.gate2_va,
            cw_spec.gate2_pre,
            cw_spec.gate2_word,
            "cmp x8, #6",
            f"b {cw_spec.shim_b_va:#x}",
            symbol_id=GATE2_SYMBOL,
            use_semantic_symbol=True,
            allow_append=True,
            dependencies=(unit_dep, shim_b_mod_id),
            priority=351,
        )
        mod_kind_const = _make_patch_mod(
            f"{feature_id}.kind_const",
            "cwburst-kind-const",
            cw_spec.kind_const_va,
            cw_spec.kind_const_pre,
            cw_spec.kind_const_word,
            "mov w11, #6",
            "ldr w11, [x0]",
            symbol_id=KIND_CONST_SYMBOL,
            use_semantic_symbol=False,
            allow_append=True,
            dependencies=(unit_dep,),
            priority=352,
        )
        mod_frame_stop = _make_patch_mod(
            f"{feature_id}.frame_stop_revert",
            "cwburst-frame-stop-revert",
            cw_spec.frame_stop_va,
            cw_spec.frame_stop_pre,
            cw_spec.frame_stop_stock_word,
            "b cardwav_cxx_stop",
            "movz x9, #0x7009",
            symbol_id=FRAME_STOP_SYMBOL,
            use_semantic_symbol=True,
            allow_append=False,
            dependencies=(frame_stop_dep,),
            priority=353,
        )
        mod_seq_end = _make_patch_mod(
            f"{feature_id}.seq_end",
            "cwburst-seq-end",
            cw_spec.seq_end_va,
            cw_spec.seq_end_pre,
            cw_spec.seq_end_word,
            "movz x8, #0x7014",
            f"b {cw_spec.shim_c_va:#x}",
            symbol_id=SEQ_END_SYMBOL,
            use_semantic_symbol=True,
            allow_append=False,
            dependencies=(unit_dep, shim_c_mod_id),
            priority=354,
        )

        # Update scratch working_preview atomically after all validations pass
        for va, blob in (
            (cw_spec.shim_a_va, cw_spec.shim_a),
            (cw_spec.shim_b_va, cw_spec.shim_b),
            (cw_spec.shim_c_va, cw_spec.shim_c),
        ):
            off = _va_to_off(ctx.profile, va)
            preview[off : off + len(blob)] = blob
        for va, word in (
            (cw_spec.gate1_va, cw_spec.gate1_word),
            (cw_spec.gate2_va, cw_spec.gate2_word),
            (cw_spec.kind_const_va, cw_spec.kind_const_word),
            (cw_spec.frame_stop_va, cw_spec.frame_stop_stock_word),
            (cw_spec.seq_end_va, cw_spec.seq_end_word),
        ):
            off = _va_to_off(ctx.profile, va)
            struct.pack_into("<I", preview, off, word)

        mods = (
            mod_shim_a,
            mod_shim_b,
            mod_shim_c,
            mod_gate1,
            mod_gate2,
            mod_kind_const,
            mod_frame_stop,
            mod_seq_end,
        )
        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=mods,
            allocations=(alloc,),
            notes=(
                (
                    f"cwburst shims placed at {cw_spec.shim_a_va:#x}/{cw_spec.shim_b_va:#x}/"
                    f"{cw_spec.shim_c_va:#x} (mask={CXX_KIND_MASK:#x}, frame_stop reverted, "
                    f"seq_end hooked at {cw_spec.seq_end_va:#x})"
                ),
            ),
            audit_metadata={
                "gate1": hex(cw_spec.gate1_word),
                "gate2": hex(cw_spec.gate2_word),
                "kind_const": hex(cw_spec.kind_const_word),
                "frame_stop": hex(cw_spec.frame_stop_stock_word),
                "seq_end": hex(cw_spec.seq_end_word),
                "shim_a": hex(cw_spec.shim_a_va),
                "shim_b": hex(cw_spec.shim_b_va),
                "shim_c": hex(cw_spec.shim_c_va),
                "cxx_kinds": [hex(k) for k in CXX_KINDS],
                "cxx_kind_mask": hex(CXX_KIND_MASK),
                "cardwav_unit_dep": unit_dep,
                "cardwav_frame_stop_dep": frame_stop_dep,
            },
        )


def create_composer(spec: IntegrationSpec) -> CwburstComposer:
    """Factory function discovered dynamically by ``IntegrationEngine``."""
    return CwburstComposer(spec=spec)
