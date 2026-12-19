"""ARM64 branch encoding, re-encoding, decoding, instruction verification, and identity helpers."""

from __future__ import annotations

import struct

_B_OPCODE = 0x14000000
_BL_OPCODE = 0x94000000
_BRANCH_OP_MASK = 0xFC000000


def encode_arm64_branch(pc: int, target: int, *, link: bool = False) -> int:
    """Encode an AArch64 `b` (link=False) or `bl` (link=True) instruction word."""
    delta = target - pc
    if delta % 4 != 0:
        raise ValueError(f"branch delta not 4-byte aligned: {pc:#x} -> {target:#x}")
    if not (-(1 << 27) <= delta < (1 << 27)):
        raise ValueError(f"branch out of +/-128 MiB range: {pc:#x} -> {target:#x}")
    opcode = _BL_OPCODE if link else _B_OPCODE
    return opcode | ((delta >> 2) & 0x03FFFFFF)


def reencode_arm64_branch(orig_word: int, pc_va: int, target_va: int) -> int:
    """Re-encode an AArch64 unconditional `b` (0x14000000) or `bl` (0x94000000) word.

    Preserves the original `b` vs `bl` opcode while enforcing 4-byte alignment and the
    strict AArch64 +/-128 MiB PC-relative branch range.
    """
    op = orig_word & _BRANCH_OP_MASK
    if op not in (_B_OPCODE, _BL_OPCODE):
        raise ValueError(
            f"unsupported ARM64 branch word for re-encoding: {orig_word:#010x} "
            "(expected unconditional b 0x14000000 or bl 0x94000000)"
        )
    if pc_va % 4 != 0 or target_va % 4 != 0:
        raise ValueError(
            f"branch pc_va/target_va must be 4-byte aligned: {pc_va:#x} -> {target_va:#x}"
        )
    return encode_arm64_branch(pc_va, target_va, link=(op == _BL_OPCODE))


def decode_arm64_branch_target(word: int, pc: int) -> int | None:
    """Decode target VA of an AArch64 `b`/`bl` instruction word, or None if not `b`/`bl`."""
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


def encode_pub_ver_words(public_version: str) -> bytes:
    """Encode 5-char Nikon public version (e.g. '05.01') into 3 ARM64 movz/movk instructions."""
    if len(public_version) != 5 or public_version[2] != ".":
        raise ValueError(f"public version must be VV.VV (5 chars): {public_version!r}")
    c = public_version.encode("ascii")
    w1 = 0x52800000 | (struct.unpack("<H", c[0:2])[0] << 5) | 8
    w2 = 0x72A00000 | (struct.unpack("<H", c[2:4])[0] << 5) | 8
    w3 = 0x52800000 | (c[4] << 5) | 9
    return struct.pack("<III", w1, w2, w3)


def verify_arm64_code(code: bytes, base_va: int) -> list[tuple[int, str, str]]:
    """Decode every 4-byte word in `code` using Capstone; raises ValueError if any fails."""
    if len(code) % 4 != 0:
        raise ValueError(f"ARM64 code length {len(code)} is not a multiple of 4")
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    decoded: list[tuple[int, str, str]] = []
    for off in range(0, len(code), 4):
        ins = next(md.disasm(code[off : off + 4], base_va + off), None)
        if ins is None:
            word = struct.unpack_from("<I", code, off)[0]
            raise ValueError(
                f"undecodable ARM64 instruction {word:#010x} at {base_va + off:#x}"
            )
        decoded.append((ins.address, ins.mnemonic, ins.op_str))
    return decoded
