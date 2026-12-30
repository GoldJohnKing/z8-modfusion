"""Tests for z8aio.bird_spaf (bird-af-menu x spaf call relocation and gate verification)."""

from __future__ import annotations

import struct

import pytest

from z8aio import bird_spaf
from z8aio.relocate import reencode_branch

VA = bird_spaf.VA_BASE


def _put_u32(img: bytearray, va: int, word: int) -> None:
    struct.pack_into("<I", img, va - VA, word)


def _synthetic_images() -> tuple[bytearray, bytearray, bytearray]:
    size = 0x1300000  # covers up to 0x41460000
    stock = bytearray(size)
    base = bytearray(size)
    comp = bytearray(size)

    # Stock targets and relocated targets in blob + bird targets in feature_zone
    for orig_va, moved_va, stock_tgt, bird_tgt in (
        (0x40F39FE8, 0x40F39E80, 0x41008C84, 0x41394AB0),
        (0x40F3EDAC, 0x40F3DC84, 0x41012C84, 0x41394998),
    ):
        _put_u32(stock, orig_va, reencode_branch(0x94000000, orig_va, stock_tgt))
        _put_u32(base, orig_va, reencode_branch(0x94000000, orig_va, bird_tgt))
        _put_u32(comp, moved_va, reencode_branch(0x94000000, moved_va, stock_tgt))

    for gate_va, stub_va, reg in (
        (0x40E3E698, 0x41395404, 11),
        (0x40F18DE8, 0x41395420, 9),
    ):
        hook = reencode_branch(0x14000000, gate_va, stub_va)
        _put_u32(base, gate_va, hook)
        _put_u32(comp, gate_va, hook)
        add_0x5a = 0x11016800 | (reg << 5) | reg
        _put_u32(base, stub_va + 0x10, add_0x5a)
        _put_u32(comp, stub_va + 0x10, add_0x5a)

    return stock, base, comp


def test_derive_and_apply_relocates_both_calls_and_checks_gates():
    stock, base, comp = _synthetic_images()
    spec = bird_spaf.derive_bird_spaf(bytes(stock), bytes(base), bytes(comp))
    assert len(spec.hooks) == 2
    assert spec.hooks[0].moved_va == 0x40F39E80
    assert spec.hooks[0].target_va == 0x41394AB0
    assert spec.hooks[1].moved_va == 0x40F3DC84
    assert spec.hooks[1].target_va == 0x41394998

    bird_spaf.apply_bird_spaf(comp, spec)
    for h in spec.hooks:
        written = struct.unpack_from("<I", comp, h.moved_va - VA)[0]
        assert written == h.hook_word
        assert bird_spaf._branch_target(written, h.moved_va, expect_link=True) == h.target_va


def test_derive_rejects_gate_without_spaf_bit():
    stock, base, comp = _synthetic_images()
    # Replace add w11, w11, #0x5a with #0x58 (missing --bird-spaf-gates)
    _put_u32(base, 0x41395404 + 0x10, 0x11016000 | (11 << 5) | 11)
    with pytest.raises(RuntimeError, match="GATE_AREAS=0x305a"):
        bird_spaf.derive_bird_spaf(bytes(stock), bytes(base), bytes(comp))


def test_derive_rejects_wrong_blob_target():
    stock, base, comp = _synthetic_images()
    _put_u32(comp, 0x40F39E80, reencode_branch(0x94000000, 0x40F39E80, 0x41009990))
    with pytest.raises(RuntimeError, match="expected stock target"):
        bird_spaf.derive_bird_spaf(bytes(stock), bytes(base), bytes(comp))
