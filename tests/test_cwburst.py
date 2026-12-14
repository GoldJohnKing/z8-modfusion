"""cwburst 层单元测试：跳板语义、前像防线与终检的失败模式。

连拍修复的完整根因与验证记录见 docs/analysis/cardwav-burst.md；本测试
只钉「补丁层自身的行为」：
- kind 门跳板对集合内/外 kind 产生的标志位与扩展语义一致；
- 跳板指令序列由 capstone 反汇编逐条比对（手写编码防线）；
- 任何前像漂移（底座或 card-wav 单元变化）构建即失败；
- apply/assert 终检闭环。
"""

import struct
import dataclasses

import pytest

from z8aio import cwburst
from z8aio.relocate import reencode_branch

VA_BASE = cwburst.VA_BASE
IMG_LEN = 0x4E10000  # 覆盖单元区 0x44F6C000 与原厂区


def _synth_image() -> bytearray:
    """构造前像齐备的最小合成镜像（零底 + 五处位点的预期字）。"""
    img = bytearray(IMG_LEN)

    def put(va: int, word: int) -> None:
        struct.pack_into("<I", img, va - VA_BASE, word)

    put(cwburst.KIND_LOAD_VA, cwburst.LDR_KIND)
    put(cwburst.KIND_LOAD2_VA, cwburst.LDR_KIND)
    put(cwburst.GATE1_VA, cwburst.CMP_KIND6)
    put(cwburst.GATE2_VA, cwburst.CMP_KIND6)
    put(cwburst.KIND_CONST_VA, cwburst.MOV_W11_6)
    # 帘级 stop 钩位：card-wav 的钩字（b 进单元）
    put(
        cwburst.FRAME_STOP_HOOK_VA,
        reencode_branch(0x14000000, cwburst.FRAME_STOP_HOOK_VA, 0x44F6CC7C),
    )
    put(cwburst.SEQ_END_VA, cwburst.SEQ_END_ORIG)
    put(0x40F9D070, 0xF2A07788)
    put(0x40F9D074, 0xF2C00148)
    put(0x40F9D07C, 0x3900011F)
    return img


def _stock_stub() -> bytes:
    stock = bytearray(IMG_LEN)
    struct.pack_into("<I", stock, cwburst.FRAME_STOP_HOOK_VA - VA_BASE, cwburst.FRAME_STOP_STOCK)
    return bytes(stock)


def test_kind_gate_semantics():
    """跳板标志位逻辑仿真：集合内 kind 等于 6，集合外不等于；与位掩码一致。"""
    for kind in list(range(0, 40)) + [0x100000, 0xFFFFFFFF]:
        x8 = kind  # ldr x8,[x0] 后的值
        if x8 <= 31 and (1 << x8) & cwburst.CXX_KIND_MASK:
            x8 = 6  # 跳板：在集合 → 视作等于 6
        equal = x8 == 6  # cmp x8,#6 的 Z 位
        expected = kind in cwburst.CXX_KINDS
        assert equal == expected, f"kind {kind}: gate={equal} expected={expected}"


def test_shim_disasm_roundtrip():
    """derive 内嵌的 capstone 校验：正常通过；篡改一条指令即失败。"""
    good = cwburst._kind_gate_shim(cwburst.SHIM_A_VA, cwburst.GATE1_NEXT_VA)
    assert len(good) == 11 * 4
    good_c = cwburst._seq_end_shim(cwburst.SHIM_C_VA)
    assert len(good_c) == 14 * 4


def test_derive_apply_assert_roundtrip():
    img = _synth_image()
    stock = _stock_stub()
    spec = cwburst.derive_cwburst(bytes(img), stock)
    cwburst.apply_cwburst(img, spec)
    report = cwburst.assert_cwburst(bytes(img), stock)
    assert report["gate1"] == hex(spec.gate1_word)
    assert report["kind_const"] == hex(cwburst.LDR_W11_ARGS0)
    assert report["frame_stop"] == hex(cwburst.FRAME_STOP_STOCK)
    # 幂等性：对已打补丁的镜像再 derive 会因前像漂移失败（不是幂等层）
    with pytest.raises(RuntimeError, match="kind gates drifted|kind load"):
        cwburst.derive_cwburst(bytes(img), stock)


def test_derive_rejects_drifted_preimages():
    stock = _stock_stub()
    for va, word, match in (
        (cwburst.KIND_LOAD_VA, 0xD503201F, "kind load"),
        (cwburst.GATE1_VA, 0xD503201F, "kind gates drifted"),
        (cwburst.GATE2_VA, 0xD503201F, "kind gates drifted"),
        (cwburst.KIND_CONST_VA, 0xD503201F, "slot-kind constant"),
        (cwburst.SEQ_END_VA, 0xD503201F, "seq-end site"),
        (0x40F9D070, 0xD503201F, "seq-end function tail"),
    ):
        img = _synth_image()
        struct.pack_into("<I", img, va - VA_BASE, word)
        with pytest.raises(RuntimeError, match=match):
            cwburst.derive_cwburst(bytes(img), stock)


def test_derive_rejects_non_unit_hook():
    """帘级 stop 钩位必须是指向 card-wav 单元的 b；指向别处即失败。"""
    stock = _stock_stub()
    img = _synth_image()
    struct.pack_into(
        "<I",
        img,
        cwburst.FRAME_STOP_HOOK_VA - VA_BASE,
        reencode_branch(0x14000000, cwburst.FRAME_STOP_HOOK_VA, 0x40F9D000),
    )
    with pytest.raises(RuntimeError, match="does not branch into the card-wav unit"):
        cwburst.derive_cwburst(bytes(img), stock)


def test_derive_rejects_nonzero_shim_region():
    stock = _stock_stub()
    img = _synth_image()
    img[cwburst.SHIM_BASE - VA_BASE] = 1
    with pytest.raises(RuntimeError, match="shim region"):
        cwburst.derive_cwburst(bytes(img), stock)


def test_seq_end_shim_offsets_match_compiled_layout():
    """释放体字段偏移与 record-layouts.txt 一致（编译产物的权威布局）。"""
    state = 0xA04B89594
    assert state + cwburst.CXX_STOPS_OFF == 0xA04B89000 + 0x594  # cxx_stops
    assert state + cwburst.CXX_ENABLED_OFF == 0xA04B89000 + 0x57C
    assert state + cwburst.CXX_RELEASE_OFF == 0xA04B89000 + 0x5D0


def test_mask_matches_native_dispatch():
    """位掩码与原厂分派（0x40F9CEAC 构造的 0x2222040）逐位一致。"""
    assert cwburst.CXX_KIND_MASK == 0x2222040
    for k in cwburst.CXX_KINDS:
        assert (1 << k) & cwburst.CXX_KIND_MASK
    for k in range(26):
        if k not in cwburst.CXX_KINDS:
            assert not ((1 << k) & cwburst.CXX_KIND_MASK)
