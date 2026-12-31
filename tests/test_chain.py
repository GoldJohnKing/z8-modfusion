"""0x4032E130 文本链推导、重编码与 Unicorn 行为验证。"""

import copy
import struct

import capstone
import pytest
from unicorn import UC_ARCH_ARM64, UC_MODE_ARM, Uc
from unicorn.arm64_const import (
    UC_ARM64_REG_SP,
    UC_ARM64_REG_X0,
    UC_ARM64_REG_X1,
    UC_ARM64_REG_X2,
    UC_ARM64_REG_X3,
    UC_ARM64_REG_X19,
    UC_ARM64_REG_X20,
    UC_ARM64_REG_X21,
    UC_ARM64_REG_X22,
    UC_ARM64_REG_X29,
    UC_ARM64_REG_X30,
)

from z8aio import tail, z8ext_base
from z8aio.audit.stringids import enumerate_id_touchpoints, migrate_id
from z8aio.chain import (
    CHAIN_OFF,
    CHAIN_VA,
    STOCK_134_WORD,
    VA_BASE,
    apply_chain,
    derive_chain,
)
from z8aio.compose import SPAF_NEW_ID
from z8aio.harvest.spaf import harvest_spaf
from z8aio.relocate import plan_relocation, relocate
from z8aio.z8ext_base import reproduce_z8ext_base


def _bt(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


@pytest.fixture(scope="module")
def pipeline():
    base = reproduce_z8ext_base().main.read_bytes()
    spaf = harvest_spaf()
    tps = enumerate_id_touchpoints(spaf, target_id=3137)
    spaf = migrate_id(spaf, old=3137, new=SPAF_NEW_ID, touchpoints=tps)
    window = tail.spaf_window()
    plan = plan_relocation(spaf, [(window[0] - VA_BASE, window[1] - VA_BASE)])
    spaf = relocate(spaf, plan)
    shim_va = tail.UNITS["chain-shim"][0]
    spec = derive_chain(base, spaf, shim_va)
    image = bytearray(base)
    image.extend(bytes(tail.IMAGE_LEN - len(image)))
    apply_chain(image, spaf, spec)
    for u in spaf.units.values():
        image[u.file_offset : u.file_offset + len(u.data)] = u.data
    return {"base": base, "spaf": spaf, "spec": spec, "image": bytes(image)}


@pytest.mark.slow
def test_pipeline_places_spaf_and_chain_shim_by_the_tail_layout(pipeline):
    spaf = pipeline["spaf"]
    spec = pipeline["spec"]
    assert spaf.units["core"].va == 0x44F65000 == tail.UNITS["spaf-core"][0]
    assert spaf.units["arena"].va == 0x44F66000 == tail.UNITS["spaf-arena"][0]
    assert spec.shim_va == 0x44F65800 == tail.UNITS["chain-shim"][0]


@pytest.mark.slow
def test_derive_chain_rejects_nonstock_base_word_at_chain_cont(pipeline):
    base = bytearray(pipeline["base"])
    struct.pack_into("<I", base, CHAIN_OFF + 4, STOCK_134_WORD ^ 1)
    spaf = copy.deepcopy(pipeline["spaf"])
    core = bytearray(spaf.units["core"].data)
    struct.pack_into("<I", core, pipeline["spec"].spaf_miss[0], STOCK_134_WORD)
    spaf.units["core"].data = bytes(core)
    with pytest.raises(RuntimeError, match="expected stock"):
        derive_chain(bytes(base), spaf, tail.UNITS["chain-shim"][0])


@pytest.mark.slow
def test_chain_head_and_rewires(pipeline):
    spec = pipeline["spec"]
    img = pipeline["image"]
    head = struct.unpack_from("<I", img, CHAIN_OFF)[0]
    assert _bt(head, CHAIN_VA) == spec.spaf_entry
    assert spec.base_handler == z8ext_base.CHAIN_HANDLER_VA

    core = pipeline["spaf"].units["core"].data
    core_va = pipeline["spaf"].units["core"].va
    miss_off, miss_w = spec.spaf_miss
    assert _bt(miss_w, core_va + miss_off) == spec.shim_va
    assert struct.unpack_from("<I", core, miss_off)[0] == miss_w


def test_module_docstring_names_the_z8_extended_handler():
    import z8aio.chain as chain_mod

    assert "z8ext_base.CHAIN_HANDLER_VA" in (chain_mod.__doc__ or "")
    assert "card_wav_text" in (chain_mod.__doc__ or "")


@pytest.mark.slow
def test_chain_shim_decoding(pipeline):
    spec = pipeline["spec"]
    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(spec.shim, spec.shim_va))
    assert len(insns) == 8
    assert insns[-1].mnemonic == "b"
    assert _bt(struct.unpack_from("<I", spec.shim, 28)[0], spec.shim_va + 28) == spec.base_handler


@pytest.mark.slow
def test_chain_execution_spaf_hit_stack_balanced(pipeline):
    spec = pipeline["spec"]
    img = pipeline["image"]
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    # Map chain head page, spaf core page, shim page, and stack
    for addr in (0x4032E000, 0x44F65000, 0x44F66000):
        mu.mem_map(addr, 0x1000)
        off = addr - VA_BASE
        mu.mem_write(addr, img[off : off + 0x1000])
    # Map data/rodata referenced by spaf core if needed, and stack
    mu.mem_map(0x70000000, 0x10000)
    mu.mem_map(0x71000000, 0x10000)
    sp_init = 0x70008000
    lr_stop = 0x71000000
    mu.reg_write(UC_ARM64_REG_SP, sp_init)
    mu.reg_write(UC_ARM64_REG_X30, lr_stop)
    mu.reg_write(UC_ARM64_REG_X0, 0)  # language
    mu.reg_write(UC_ARM64_REG_X1, SPAF_NEW_ID)
    mu.reg_write(UC_ARM64_REG_X2, 0x71001000)
    mu.reg_write(UC_ARM64_REG_X3, 0x71002000)
    mu.emu_start(CHAIN_VA, lr_stop, count=200)
    assert mu.reg_read(UC_ARM64_REG_SP) == sp_init


@pytest.mark.slow
def test_chain_execution_miss_path_state_at_base_handler(pipeline):
    spec = pipeline["spec"]
    img = pipeline["image"]
    mu = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    for addr in (0x4032E000, 0x44F65000, 0x44F66000):
        mu.mem_map(addr, 0x1000)
        off = addr - VA_BASE
        mu.mem_write(addr, img[off : off + 0x1000])
    mu.mem_map(0x70000000, 0x10000)
    sp_init = 0x70008000
    mu.reg_write(UC_ARM64_REG_SP, sp_init)
    mu.reg_write(UC_ARM64_REG_X0, 1)
    mu.reg_write(UC_ARM64_REG_X1, 0x123)  # non-matching ID
    mu.reg_write(UC_ARM64_REG_X2, 0x11112222)
    mu.reg_write(UC_ARM64_REG_X3, 0x33334444)
    mu.reg_write(UC_ARM64_REG_X19, 0x19191919)
    mu.reg_write(UC_ARM64_REG_X20, 0x20202020)
    mu.reg_write(UC_ARM64_REG_X21, 0x21212121)
    mu.reg_write(UC_ARM64_REG_X22, 0x22222222)
    mu.reg_write(UC_ARM64_REG_X29, 0x29292929)
    mu.reg_write(UC_ARM64_REG_X30, 0x30303030)
    mu.emu_start(CHAIN_VA, spec.base_handler, count=200)
    assert mu.reg_read(UC_ARM64_REG_SP) == sp_init
    assert mu.reg_read(UC_ARM64_REG_X0) == 1
    assert mu.reg_read(UC_ARM64_REG_X1) == 0x123
    assert mu.reg_read(UC_ARM64_REG_X2) == 0x11112222
    assert mu.reg_read(UC_ARM64_REG_X3) == 0x33334444
    assert mu.reg_read(UC_ARM64_REG_X19) == 0x19191919
    assert mu.reg_read(UC_ARM64_REG_X20) == 0x20202020
    assert mu.reg_read(UC_ARM64_REG_X21) == 0x21212121
    assert mu.reg_read(UC_ARM64_REG_X22) == 0x22222222
    assert mu.reg_read(UC_ARM64_REG_X29) == 0x29292929
    assert mu.reg_read(UC_ARM64_REG_X30) == 0x30303030
