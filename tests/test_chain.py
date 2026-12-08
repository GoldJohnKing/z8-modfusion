"""0x4032E130 三方链合成测试（真实数据 + unicorn 执行断言）。"""

import struct

import pytest

from z8aio.audit.stringids import enumerate_id_touchpoints, migrate_id
from z8aio.audit.windows import free_windows
from z8aio.base import reproduce_base
from z8aio.chain import CARDWAV_ID_DELTA, apply_chain, derive_chain
from z8aio.harvest.cardwav import harvest_cardwav
from z8aio.harvest.spaf import harvest_spaf
from z8aio.relocate import plan_relocation, relocate
from z8aio.audit.intersect import occupancy_map
from z8aio.writeset import diff_images

VA_BASE = 0x40160000
CHAIN_VA = 0x4032E130
CHAIN_OFF = CHAIN_VA - VA_BASE
SPAF_NEW_ID = 0xCB7


def _build_pipeline():
    """完整前处理：harvest → id 迁移 → 换窗 → 链推导 → 应用。"""
    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    base = reproduce_base().main.read_bytes()
    fen_ws = diff_images(stock, base, "fenestra")

    spaf = harvest_spaf()
    tps = enumerate_id_touchpoints(spaf, 3137)
    spaf = migrate_id(spaf, 3137, SPAF_NEW_ID, tps)

    img = bytearray(stock)
    spaf.apply_to(img)
    spaf_ws = diff_images(stock, bytes(img), "spaf")
    occ = occupancy_map({"fenestra": fen_ws, "spaf": spaf_ws})
    hooks = [h.offset for h in spaf.hooks]
    need = len(spaf.units["core"].data) + len(spaf.units["arena"].data) + 0x100
    wins = free_windows(occ, need=need, hook_sites=hooks, base=base)
    plan = plan_relocation(spaf, wins, stock=stock, base=base)
    spaf = relocate(spaf, plan)

    cardwav = harvest_cardwav()
    shim_va = plan.arena[1] + 0x2000
    spec = derive_chain(base, spaf, cardwav, shim_va)

    image = bytearray(base)
    apply_chain(image, spaf, cardwav, spec)
    # 镜像先补零到增长长度（card-wav 追加区），再落位单元
    grown_len = max(w.offset + len(w.new) for w in cardwav.appended)
    grown_len = max(grown_len, *(u.file_offset + len(u.data) for u in spaf.units.values()))
    if len(image) < grown_len:
        image.extend(b"\x00" * (grown_len - len(image)))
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
    assert targets[3] == spec.fenestra_handler
    assert len(set(targets)) == 4


def test_chain_cardwav_id_migration(pipeline):
    spec = pipeline["spec"]
    unit = pipeline["cardwav"].appended[1].new
    entry = spec.cardwav_entry - (VA_BASE + pipeline["cardwav"].appended[1].offset)
    lo = struct.unpack_from("<I", unit, entry)[0]
    hi = struct.unpack_from("<I", unit, entry + 8)[0]
    imm = lambda w: (w >> 10) & 0xFFF  # noqa: E731
    assert imm(lo) == 0xC54 + CARDWAV_ID_DELTA
    assert imm(hi) == 0xC69 + CARDWAV_ID_DELTA
    # 表区 word32 0xC54 已迁移
    tables = pipeline["cardwav"].appended[0].new
    hits = [
        i
        for i in range(0, len(tables) - 3, 4)
        if struct.unpack_from("<I", tables, i)[0] == 0xC54 + CARDWAV_ID_DELTA
    ]
    assert hits == [0xDC]
    # 旧值零残留（区间邻域）
    old = [
        i
        for i in range(0, len(tables) - 3, 4)
        if 0xC4F <= struct.unpack_from("<I", tables, i)[0] <= 0xC69
    ]
    assert old == []


def test_chain_shim_decoding(pipeline):
    spec = pipeline["spec"]
    import capstone

    MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    ins = list(MD.disasm(spec.shim, spec.shim_va))
    assert [i.mnemonic for i in ins] == ["mov", "mov", "mov", "mov", "ldp", "ldp", "ldp", "b"]
    assert ins[-1].op_str == f"#{hex(spec.fenestra_handler)}"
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
def test_chain_execution_miss_path_state_at_fenestra(pipeline):
    """落空路径：进入 fenestra 处理器时的栈与参数必须等于链入口状态。"""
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
    seen = {"fenestra": False, "state": None}

    def hook(uc, address, size, user_data):
        if address == spec.fenestra_handler:
            seen["fenestra"] = True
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
    assert seen["fenestra"], "miss path never reached fenestra handler"
    sp, x0, x1, x2, x3 = seen["state"]
    assert sp == sp_init, f"stack not restored at fenestra entry: {hex(sp)} != {hex(sp_init)}"
    assert (x0, x1, x2, x3) == args, "arguments not restored at fenestra entry"


def _bt(word, pc):
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4
