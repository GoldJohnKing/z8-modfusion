"""0x4032E130 三方链合成测试（真实数据 + unicorn 执行断言）。"""

import struct

import pytest

from z8aio import tail
from z8aio.audit.stringids import enumerate_id_touchpoints, migrate_id
from z8aio.chain import (
    CARDWAV_ID_DELTA,
    CARDWAV_ID_FIRST,
    CARDWAV_ID_LAST_EXCL,
    STOCK_134_WORD,
    apply_chain,
    derive_chain,
    migrate_unit_ids,
)
from z8aio.compose import SPAF_NEW_ID
from z8aio.harvest.cardwav import harvest_cardwav
from z8aio.harvest.spaf import harvest_spaf
from z8aio.relocate import plan_relocation, reencode_branch, relocate
from z8aio.writeset import Write
from z8aio.z8ext_base import reproduce_z8ext_base

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130
CHAIN_OFF = CHAIN_VA - VA_BASE


def _build_pipeline():
    """完整前处理：harvest → id 迁移 → 换窗（尾部窗口）→ 链推导 → 应用。"""
    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    base = reproduce_z8ext_base().main.read_bytes()

    spaf = harvest_spaf()
    tps = enumerate_id_touchpoints(spaf, 3137)
    spaf = migrate_id(spaf, 3137, SPAF_NEW_ID, tps)

    # 换窗窗口显式传入（文件偏移）：tail.spaf_window() 的尾部四页减去 VA_BASE。plan_relocation
    # 要求窗长不小于 core + 0x1000 + arena（0x33C0），三页不够；core 仍落在页 A 起始，arena
    # 落在页 B。窗口只在 tail.spaf_window() 定义一处，这里不重建。
    window_start, window_end = tail.spaf_window()
    plan = plan_relocation(
        spaf, [(window_start - VA_BASE, window_end - VA_BASE)], stock=stock, base=base
    )
    spaf = relocate(spaf, plan)

    cardwav = harvest_cardwav()
    shim_va = tail.UNITS["chain-shim"][0]  # 链跳板：页 A +0x800
    spec = derive_chain(base, spaf, cardwav, shim_va)

    # 镜像先补零到尾部四页的末尾（card-wav 追加区、spaf 单元与链跳板都在其后），再落位
    image = bytearray(base)
    image.extend(bytes(tail.IMAGE_LEN - len(image)))
    apply_chain(image, spaf, cardwav, spec)
    for name in ("core", "arena"):
        u = spaf.units[name]
        image[u.file_offset : u.file_offset + len(u.data)] = u.data
    for w in cardwav.appended:
        image[w.offset : w.offset + len(w.new)] = w.new
    return {
        "stock": stock,
        "base": base,
        "spaf": spaf,
        "cardwav": cardwav,
        "spec": spec,
        "plan": plan,
        "image": bytes(image),
    }


@pytest.fixture(scope="module")
def pipeline():
    return _build_pipeline()


def test_pipeline_places_spaf_and_chain_shim_by_the_tail_layout(pipeline):
    """spaf core 在页 A 起始、arena 在页 B、链跳板在页 A +0x800，与 tail.UNITS 一致。"""
    plan, spec = pipeline["plan"], pipeline["spec"]
    assert plan.core[1] == tail.PAGE_A == tail.UNITS["spaf-core"][0]
    assert plan.arena[1] == tail.PAGE_BC == tail.UNITS["spaf-arena"][0]
    assert spec.shim_va == 0x44F71800 == tail.UNITS["chain-shim"][0]
    assert len(spec.shim) == 8 * 4 == tail.UNITS["chain-shim"][1]
    assert plan.core[1] + len(pipeline["spaf"].units["core"].data) <= spec.shim_va


def test_derive_chain_rejects_nonstock_base_word_at_chain_cont(pipeline):
    """H1（r32 整合设计 9.10）：底座在 0x4032E134 的字必须仍是原厂字。

    链的落空路径最后经底座处理器尾跳重放原厂首指令、回到 0x4032E134；
    底座若在此已有别的字（上游挪了序言或钩形），落空回环断裂，构建期报错。
    此前 STOCK_134_WORD 只用来核对 spaf 落空块数据，不核对底座本身。
    fixture 的 spaf/cardwav 已被 apply_chain 两级落空重编码，这里深拷贝后
    还原两个字（reencode_branch 保留 op 位，可从 spec 复原原件），回到
    derive_chain 的原件输入形态。
    """
    import copy

    spec = pipeline["spec"]
    spaf = copy.deepcopy(pipeline["spaf"])
    cw = copy.deepcopy(pipeline["cardwav"])
    # spaf 落空块首指令还原为原厂字
    core = spaf.units["core"]
    data = bytearray(core.data)
    struct.pack_into("<I", data, spec.spaf_miss[0], STOCK_134_WORD)
    spaf.units["core"] = type(core)(core.name, core.file_offset, core.va, bytes(data))
    # card-wav 落空分支还原为指向 0x4032E134 的原分支（op 位取自 spec 里保留的 op）
    unit_w = cw.appended[1]
    unit = bytearray(unit_w.new)
    miss_pc = VA_BASE + unit_w.offset + spec.cardwav_miss[0]
    orig_op = spec.cardwav_miss[1] & 0xFC000000
    struct.pack_into(
        "<I", unit, spec.cardwav_miss[0], reencode_branch(orig_op, miss_pc, CHAIN_VA + 4)
    )
    cw.appended[1] = Write(unit_w.offset, unit_w.old, bytes(unit), unit_w.owner, unit_w.tag)

    base = bytearray(pipeline["base"])
    off = CHAIN_OFF + 4  # 0x4032E134：F 的续行（原厂 movz x9），落空回环终点
    assert struct.unpack_from("<I", base, off)[0] == STOCK_134_WORD  # r31、r32 与 z8-extended 底座实测均为原厂字
    base[off : off + 4] = struct.pack("<I", STOCK_134_WORD + 1)
    with pytest.raises(RuntimeError, match="0x4032e134"):
        derive_chain(bytes(base), spaf, cw, spec.shim_va)


def test_chain_head_and_rewires(pipeline):
    spec, image = pipeline["spec"], pipeline["image"]
    # 链首：b → card-wav 桩入口
    head = struct.unpack_from("<I", image, CHAIN_OFF)[0]
    tgt = _bt(head, CHAIN_VA)
    assert tgt == spec.cardwav_entry
    # card-wav 落空分支零残留（原指向 0x4032E134 的分支已改指 spaf）
    unit = pipeline["cardwav"].appended[1].new
    unit_va = VA_BASE + pipeline["cardwav"].appended[1].offset
    residue = [
        off
        for off in range(0, len(unit) - 3, 4)
        if _bt(struct.unpack_from("<I", unit, off)[0], unit_va + off) == CHAIN_VA + 4
    ]
    assert residue == []
    # spaf 落空块首指令已改写为跳跳板
    core = pipeline["spaf"].units["core"].data
    off, word = spec.spaf_miss
    assert struct.unpack_from("<I", core, off)[0] == word
    assert _bt(word, spec.spaf_entry - 0x40 + off) == spec.shim_va
    # 无环：各段目标唯一且不自指
    targets = [
        _bt(head, CHAIN_VA),
        _bt(struct.unpack_from("<I", unit, spec.cardwav_miss[0])[0], unit_va + spec.cardwav_miss[0]),
        _bt(word, spec.spaf_entry - 0x40 + off),
        _bt(struct.unpack_from("<I", spec.shim, 7 * 4)[0], spec.shim_va + 7 * 4),
    ]
    assert targets[0] == spec.cardwav_entry
    assert targets[1] == spec.spaf_entry
    assert targets[2] == spec.shim_va
    assert targets[3] == spec.base_handler
    assert len(set(targets)) == 4


def test_chain_cardwav_id_migration(pipeline):
    spec = pipeline["spec"]
    unit = pipeline["cardwav"].appended[1].new
    entry = spec.cardwav_entry - (VA_BASE + pipeline["cardwav"].appended[1].offset)
    lo = struct.unpack_from("<I", unit, entry)[0]
    hi = struct.unpack_from("<I", unit, entry + 8)[0]
    imm = lambda w: (w >> 10) & 0xFFF
    assert imm(lo) == CARDWAV_ID_FIRST + CARDWAV_ID_DELTA
    assert imm(hi) == CARDWAV_ID_LAST_EXCL + CARDWAV_ID_DELTA
    # 表区 word32 0xC54 已迁移
    tables = pipeline["cardwav"].appended[0].new
    hits = [
        i
        for i in range(0, len(tables) - 3, 4)
        if struct.unpack_from("<I", tables, i)[0] == CARDWAV_ID_FIRST + CARDWAV_ID_DELTA
    ]
    assert hits == [0xDC]
    # 旧值零残留（区间邻域）
    old = [
        i
        for i in range(0, len(tables) - 3, 4)
        if 0xC4F <= struct.unpack_from("<I", tables, i)[0] <= 0xC69
    ]
    assert old == []


def test_migrate_unit_ids_rewrites_add_sub_cmp_imm12_only():
    """id 迁移只改 cmp、add、sub 的 imm12 位域，指令其余位不动。"""
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    words = [
        0x7131503F,  # cmp w1, #0xc54
        0x11313C62,  # add w2, w3, #0xc4f
        0x513154A4,  # sub w4, w5, #0xc55
    ]
    unit = b"".join(struct.pack("<I", w) for w in words)
    assert [f"{i.mnemonic} {i.op_str}" for i in md.disasm(unit, 0x44F6C000)] == [
        "cmp w1, #0xc54",
        "add w2, w3, #0xc4f",
        "sub w4, w5, #0xc55",
    ]
    out, hits = migrate_unit_ids(unit, 0x44F6C000, 0x35A)
    new = struct.unpack("<3I", out)
    assert [(h.offset, h.mnemonic, h.imm) for h in hits] == [
        (0, "cmp", 0xC54),
        (4, "add", 0xC4F),
        (8, "sub", 0xC55),
    ]
    assert [(w >> 10) & 0xFFF for w in new] == [0xC54 + 0x35A, 0xC4F + 0x35A, 0xC55 + 0x35A]
    assert [w & ~0x003FFC00 for w in new] == [w & ~0x003FFC00 for w in words]


@pytest.mark.parametrize(
    "word,expect",
    [
        (0x52818A80, "mov w0, #0xc54"),  # movz：imm16 在位 [20:5]，不是 imm12
        (0x39715128, "ldrb w8, [x9, #0xc54]"),  # 访存偏移
        (0x71313C62, "subs w2, w3, #0xc4f"),  # 不在允许清单里的加减变体
    ],
)
def test_migrate_unit_ids_rejects_unexpected_encoding(word, expect):
    """旧区间内的立即数若出现在别的编码里，构建失败，不静默跳过。"""
    import capstone

    md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    blob = struct.pack("<III", 0x7131503F, word, 0xD65F03C0)
    got = [f"{i.mnemonic} {i.op_str}" for i in md.disasm(blob, 0x44F6C000)]
    assert got[1] == expect, got
    with pytest.raises(RuntimeError, match="0x44f6c004"):
        migrate_unit_ids(blob, 0x44F6C000, 0x35A)


def test_module_docstring_names_the_z8_extended_handler():
    """模块说明写的是 z8-extended 底座的处理器与落空出口（裁定 R54），地址取自 z8ext_base。

    r32 时期写的处理器 0x401EC618 不得再出现。"""
    import z8aio.chain as chain_module
    from z8aio import z8ext_base

    doc = chain_module.__doc__
    handler = "0x" + f"{z8ext_base.CHAIN_HANDLER_VA:X}"
    miss_exit = "0x" + f"{z8ext_base.CHAIN_MISS_EXIT_VA:X}"
    assert (handler, miss_exit) == ("0x401EE070", "0x401FDD84")
    assert handler in doc and miss_exit in doc
    assert "z8ext_base.CHAIN_HANDLER_VA" in doc and "z8ext_base.CHAIN_MISS_EXIT_VA" in doc
    assert "0x401EC618" not in doc


def test_migrate_unit_ids_rejects_word32_literal_in_range():
    """单元里 4 字节对齐的整字落在旧区间（数据形态的 id）同样让构建失败。"""
    blob = struct.pack("<III", 0xD65F03C0, 0xD65F03C0, 0xC55)
    with pytest.raises(RuntimeError, match="word32"):
        migrate_unit_ids(blob, 0x44F6C000, 0x35A)


def test_chain_shim_decoding(pipeline):
    spec = pipeline["spec"]
    import capstone

    MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    ins = list(MD.disasm(spec.shim, spec.shim_va))
    assert [i.mnemonic for i in ins] == ["mov", "mov", "mov", "mov", "ldp", "ldp", "ldp", "b"]
    assert ins[-1].op_str == f"#{hex(spec.base_handler)}"
    # 跳板就位于镜像零区
    image = pipeline["image"]
    off = spec.shim_va - VA_BASE
    assert image[off : off + len(spec.shim)] == spec.shim


@pytest.mark.slow
def test_chain_execution_spaf_hit_stack_balanced(pipeline):
    import unicorn
    from unicorn import arm64_const

    image = pipeline["image"]
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)
    uc.mem_map(0x50000000, 0x1000)  # LR 魔法页
    uc.mem_write(0x40160000, image[: 81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, image[0x4E04960:])
    sp_init = 0xA1000000
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X1, SPAF_NEW_ID)
    uc.reg_write(arm64_const.UC_ARM64_REG_X2, 0xA0FF0000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X3, 0xA0FF0100)
    uc.emu_start(CHAIN_VA, 0x50000000, count=400)
    assert uc.reg_read(arm64_const.UC_ARM64_REG_PC) == 0x50000000
    assert uc.reg_read(arm64_const.UC_ARM64_REG_SP) == sp_init


@pytest.mark.slow
def test_chain_execution_miss_path_state_at_base_handler(pipeline):
    """落空路径：进入底座处理器时的栈与参数必须等于链入口状态。"""
    import unicorn
    from unicorn import arm64_const

    image = pipeline["image"]
    spec = pipeline["spec"]
    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)
    uc.mem_map(0xA0000000, 0x2000000)
    uc.mem_map(0x50000000, 0x1000)
    uc.mem_write(0x40160000, image[: 81_807_709])
    uc.mem_write(VA_BASE + 0x4E04960, image[0x4E04960:])
    sp_init = 0xA1000400
    args = (0x11223344, 0xC00, 0xA0FF0000, 0xA0FF0100)
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp_init)
    uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
    uc.reg_write(arm64_const.UC_ARM64_REG_X0, args[0])
    uc.reg_write(arm64_const.UC_ARM64_REG_X1, args[1])
    uc.reg_write(arm64_const.UC_ARM64_REG_X2, args[2])
    uc.reg_write(arm64_const.UC_ARM64_REG_X3, args[3])
    seen = {"base": False, "state": None}

    def hook(uc, address, size, user_data):
        if address == spec.base_handler:
            seen["base"] = True
            seen["state"] = (
                uc.reg_read(arm64_const.UC_ARM64_REG_SP),
                uc.reg_read(arm64_const.UC_ARM64_REG_X0),
                uc.reg_read(arm64_const.UC_ARM64_REG_X1),
                uc.reg_read(arm64_const.UC_ARM64_REG_X2),
                uc.reg_read(arm64_const.UC_ARM64_REG_X3),
            )
            uc.emu_stop()

    uc.hook_add(unicorn.UC_HOOK_CODE, hook)
    uc.emu_start(CHAIN_VA, 0x50000000, count=400)
    assert seen["base"], "miss path never reached the base handler"
    sp, x0, x1, x2, x3 = seen["state"]
    assert sp == sp_init, f"stack not restored at base handler entry: {hex(sp)} != {hex(sp_init)}"
    assert (x0, x1, x2, x3) == args, "arguments not restored at base handler entry"


def _bt(word, pc):
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4
