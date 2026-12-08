"""换窗重编码引擎测试：合成单元 + 真实 spaf 层 + unicorn 执行等价。"""

import struct

import pytest

from z8aio.harvest.spaf import SpafLayer, UnitPlacement, harvest_spaf
from z8aio.relocate import (
    AbsRef,
    RelocationPlan,
    plan_relocation,
    reencode_branch,
    relocate,
    scan_absolute_refs,
)
from z8aio.writeset import Write

VA_BASE = 0x40160000
OLD_CORE_VA = 0x401A0000
OLD_ARENA_VA = 0x401E4000
NEW_BASE = 0x40A40000  # 低 16 位与旧基一致（0x0000），简化 movz/movk 断言


def _b(target: int, pc: int) -> int:
    delta = target - pc
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return 0x14000000 | ((delta // 4) & 0x3FFFFFF)


def _bl(target: int, pc: int) -> int:
    delta = target - pc
    return 0x94000000 | ((delta // 4) & 0x3FFFFFF)


def _synthetic_unit() -> bytes:
    words = [
        _b(OLD_CORE_VA + 0x10, OLD_CORE_VA),      # 0x00 单元内分支：不动
        0x401A0028,                                 # 0x04 自引用字面量（指向单元内 0x28）：改写
        _bl(0x4032E134, OLD_CORE_VA + 0x08),       # 0x08 指向 stock 的 bl：重算位移
        0x4032E134,                                 # 0x0C stock 引用字面量：不动
        0xD503201F,                                 # 0x10 nop
        0x401E4000,                                 # 0x14 arena 引用：改写
        0x52800509,                                 # 0x18 movz w9,#0x28
        0x72A80349,                                 # 0x1C movk w9,#0x401A,lsl#16 → 0x401A0028
    ]
    blob = b"".join(struct.pack("<I", w) for w in words)
    return blob + b"\x00" * (64 - len(blob))


def _synthetic_layer() -> SpafLayer:
    core = UnitPlacement("core", 0x40000, OLD_CORE_VA, _synthetic_unit())
    arena = UnitPlacement("arena", 0x84000, OLD_ARENA_VA, b"\x00" * 7600)
    hook = Write(
        0x1CE130,
        bytes.fromhex("098995d2"),
        struct.pack("<I", _b(OLD_CORE_VA + 0x28, 0x4032E130)),
        "spaf",
        "fx_z8_menu_text",
    )
    return SpafLayer(units={"core": core, "arena": arena}, patches=[], spans=[], hooks=[hook])


def _synthetic_plan() -> RelocationPlan:
    return RelocationPlan(
        core=(NEW_BASE - VA_BASE, NEW_BASE),
        arena=(NEW_BASE + 0x1000 - VA_BASE, NEW_BASE + 0x1000),
        window=(NEW_BASE - VA_BASE, NEW_BASE - VA_BASE + 0x2000),
    )


def test_reencode_branch_roundtrip():
    pc, target = 0x4032E130, OLD_CORE_VA + 0x40
    word = reencode_branch(_b(target, pc), pc, target)
    assert word == _b(target, pc)


def test_synthetic_relocation_rewrites_exactly_expected():
    layer = _synthetic_layer()
    plan = _synthetic_plan()
    out = relocate(layer, plan)
    core = out.units["core"].data
    words = [struct.unpack_from("<I", core, i)[0] for i in range(0, 32, 4)]
    delta = NEW_BASE - OLD_CORE_VA
    # 0x00 单元内分支不动
    assert words[0] == _b(OLD_CORE_VA + 0x10, OLD_CORE_VA)
    # 0x04 自引用字面量 +delta
    assert words[1] == 0x401A0028 + delta
    # 0x08 指向 stock 的 bl 重算位移（目标不变）
    assert words[2] == _bl(0x4032E134, NEW_BASE + 0x08)
    # 0x0C stock 引用不动
    assert words[3] == 0x4032E134
    # 0x14 arena 引用 → 新 arena VA
    assert words[5] == NEW_BASE + 0x1000
    # 0x18/0x1C movz/movk 构建 0x40A40028：低 16 位不变，movk 高半字改写
    assert words[6] == 0x52800509  # movz w9,#0x28 不变（新低 16 位同为 0x0028）
    movk = words[7]
    assert (movk >> 5) & 0xFFFF == 0x40A4
    assert (movk & 0x1F) == 9 and ((movk >> 21) & 0x3) == 1  # Rd=9, lsl#16
    # 外部钩子重定向到新 core+0x28
    new_hook = out.hooks[0]
    assert struct.unpack("<I", new_hook.new)[0] == _b(NEW_BASE + 0x28, 0x4032E130)


def test_scan_absolute_refs_classifies_all():
    refs = scan_absolute_refs(_synthetic_unit(), OLD_CORE_VA)
    assert refs, "no refs found"
    kinds = {r.kind for r in refs}
    assert "branch" in kinds and "word32" in kinds and "movzmovk" in kinds
    # 完备性：VA 域内候选全部带分类，无 unknown
    assert all(r.kind != "unknown" for r in refs)
    # 自引用与 stock 引用都被找出
    vals = {r.value for r in refs}
    assert 0x401A0028 in vals and 0x4032E134 in vals and 0x401E4000 in vals


@pytest.mark.slow
def test_real_relocation_static_completeness():
    from z8aio import fixtures
    from z8aio.audit.intersect import occupancy_map
    from z8aio.audit.windows import free_windows
    from z8aio.base import reproduce_base
    from z8aio.writeset import diff_images

    stock = fixtures.ensure_stock_main().read_bytes()
    base = reproduce_base().main.read_bytes()
    fen = diff_images(stock, base, "fenestra")
    spaf = harvest_spaf()
    img = bytearray(stock)
    spaf.apply_to(img)
    spaf_ws = diff_images(stock, bytes(img), "spaf")
    occ = occupancy_map({"fenestra": fen, "spaf": spaf_ws})
    hooks = [h.offset for h in spaf.hooks]
    need = len(spaf.units["core"].data) + len(spaf.units["arena"].data) + 0x100
    wins = free_windows(occ, need=need, hook_sites=hooks, base=base)
    plan = plan_relocation(spaf, wins, stock=stock, base=base)
    out = relocate(spaf, plan)

    # 新单元：零未分类、旧地址引用零残留
    for name, old_va in (("core", OLD_CORE_VA), ("arena", OLD_ARENA_VA)):
        unit = out.units[name]
        refs = scan_absolute_refs(unit.data, unit.va)
        assert all(r.kind != "unknown" for r in refs)
        assert not any(old_va <= r.value < old_va + 0x10000 for r in refs if r.kind == "word32")
        # 新窗口在 stock 与 base 里均为零区
        s_off = unit.file_offset
        assert not any(stock[s_off : s_off + len(unit.data)])
        assert not any(base[s_off : s_off + len(unit.data)])

    # 外部钩子：全部指向新单元
    for h in out.hooks:
        w = struct.unpack("<I", h.new)[0]
        if (w >> 26) & 0x3F in (0x05, 0x25):
            imm = w & 0x03FFFFFF
            if imm & 0x02000000:
                imm -= 0x04000000
            target = 0x4032E130 + 0  # 占位，实际按各钩子位算
            target = h.offset + VA_BASE + imm * 4
            in_new = plan.core[1] <= target < plan.core[1] + len(out.units["core"].data) or (
                plan.arena[1] <= target < plan.arena[1] + len(out.units["arena"].data)
            )
            assert in_new, f"hook {h.tag} target {hex(target)} not in new units"


@pytest.mark.slow
def test_execution_equivalence():
    import unicorn

    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    spaf = harvest_spaf()
    from z8aio.audit.intersect import occupancy_map
    from z8aio.audit.windows import free_windows
    from z8aio.base import reproduce_base
    from z8aio.writeset import diff_images

    base = reproduce_base().main.read_bytes()
    fen = diff_images(stock, base, "fenestra")
    img = bytearray(stock)
    spaf.apply_to(img)
    spaf_ws = diff_images(stock, bytes(img), "spaf")
    occ = occupancy_map({"fenestra": fen, "spaf": spaf_ws})
    hooks = [h.offset for h in spaf.hooks]
    need = len(spaf.units["core"].data) + len(spaf.units["arena"].data) + 0x100
    wins = free_windows(occ, need=need, hook_sites=hooks, base=base)
    plan = plan_relocation(spaf, wins, stock=stock, base=base)
    relocated = relocate(spaf, plan)

    old_img = bytearray(stock)
    spaf.apply_to(old_img)
    new_img = bytearray(stock)
    relocated.apply_to(new_img)

    entries = [("S1", OLD_ARENA_VA), ("S2", 0x401E5D50)]
    old_core = (OLD_CORE_VA, OLD_CORE_VA + len(spaf.units["core"].data))
    old_arena = (OLD_ARENA_VA, OLD_ARENA_VA + len(spaf.units["arena"].data))
    new_core = (plan.core[1], plan.core[1] + len(spaf.units["core"].data))
    new_arena = (plan.arena[1], plan.arena[1] + len(spaf.units["arena"].data))
    spans = [("core", old_core, new_core, 0x60000000), ("arena", old_arena, new_arena, 0x61000000)]

    def norm(v: int) -> int:
        for _, old_r, new_r, canon in spans:
            if old_r[0] <= v < old_r[1]:
                return canon + (v - old_r[0])
            if new_r[0] <= v < new_r[1]:
                return canon + (v - new_r[0])
        return v

    for name, old_entry in entries:
        new_entry = old_entry - OLD_ARENA_VA + plan.arena[1]
        t_old = _trace(bytes(old_img), old_entry, norm)
        t_new = _trace(bytes(new_img), new_entry, norm)
        assert t_old == t_new, f"trace mismatch at {name}"


def _trace(image: bytes, entry: int, norm, max_instr=200):
    """执行到离开 arena 单元或 max_instr 步，返回归一化的 (pc, 寄存器快照) 序列。"""
    import unicorn
    from unicorn import arm64_const

    uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
    uc.mem_map(0x40000000, 0x10000000)  # 256MB 覆盖 MAIN 与 RAM
    uc.mem_write(0x40160000, image)
    uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0xA1000000)
    trace = []

    def hook_code(uc, address, size, user_data):
        regs = {}
        for i, r in enumerate(
            [arm64_const.UC_ARM64_REG_X0 + j for j in range(29)]
            + [arm64_const.UC_ARM64_REG_X29, arm64_const.UC_ARM64_REG_X30]
        ):
            regs[i] = norm(uc.reg_read(r))
        trace.append((norm(address), regs))
        if len(trace) >= max_instr:
            uc.emu_stop()
        if not (OLD_ARENA_VA <= address < OLD_ARENA_VA + 0x2000 or
                0x61000000 <= norm(address) < 0x61000000 + 0x2000):
            # 离开 arena（按规范化后的归属判断）
            if not (0x401E4000 <= address < 0x401E4000 + 0x2000):
                uc.emu_stop()

    uc.hook_add(unicorn.UC_HOOK_CODE, hook_code)
    try:
        uc.emu_start(entry, 0xFFFFFFFFFFFFFFF0, count=max_instr + 10)
    except unicorn.UcError:
        pass
    return trace


def test_real_relocation_structural_word_equivalence():
    """终审 #8：换窗前后每个变化字的指令形态与绝对目标保持（终审员
    手工复核过 40 个变化字，此处固化为机械断言）。"""
    import capstone
    from z8aio import fixtures
    from z8aio.audit.intersect import occupancy_map
    from z8aio.audit.windows import free_windows
    from z8aio.base import reproduce_base
    from z8aio.writeset import diff_images

    MD = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
    stock = fixtures.ensure_stock_main().read_bytes()
    base = reproduce_base().main.read_bytes()
    fen = diff_images(stock, base, "fenestra")
    spaf = harvest_spaf()
    img = bytearray(stock)
    spaf.apply_to(img)
    spaf_ws = diff_images(stock, bytes(img), "spaf")
    occ = occupancy_map({"fenestra": fen, "spaf": spaf_ws})
    hooks = [h.offset for h in spaf.hooks]
    need = len(spaf.units["core"].data) + len(spaf.units["arena"].data) + 0x100
    wins = free_windows(occ, need=need, hook_sites=hooks, base=base)
    plan = plan_relocation(spaf, wins, stock=stock, base=base)
    out = relocate(spaf, plan)

    def _bt(word, pc):
        op = (word >> 26) & 0x3F
        if op not in (0x05, 0x25):
            return None
        imm = word & 0x03FFFFFF
        if imm & 0x02000000:
            imm -= 0x04000000
        return pc + imm * 4

    def _decode(data, off, va):
        for ins in MD.disasm(data[off : off + 4], va):
            return ins
        return None

    for name in ("core", "arena"):
        old_unit, new_unit = spaf.units[name], out.units[name]
        assert old_unit.file_offset != new_unit.file_offset  # 确实换了窗
        changed = 0
        for off in range(0, len(old_unit.data) - 3, 4):
            old_w = struct.unpack_from("<I", old_unit.data, off)[0]
            new_w = struct.unpack_from("<I", new_unit.data, off)[0]
            if old_w == new_w:
                continue
            changed += 1
            old_va, new_va = old_unit.va + off, new_unit.va + off
            old_t, new_t = _bt(old_w, old_va), _bt(new_w, new_va)
            if old_t is None or new_t is None:
                # 非分支字变化：指令形态必须一致（movz/movk 重编码同族）
                oi = _decode(old_unit.data, off, old_va)
                ni = _decode(new_unit.data, off, new_va)
                assert oi is not None and ni is not None, (
                    f"{name}+{hex(off)}: undecodable change {old_w:08x}->{new_w:08x}"
                )
                assert oi.mnemonic == ni.mnemonic, (
                    f"{name}+{hex(off)}: mnemonic changed {oi.mnemonic}->{ni.mnemonic}"
                )
            else:
                # 分支字变化：绝对目标必须一致
                assert old_t == new_t, (
                    f"{name}+{hex(off)}: branch target {hex(old_t)} -> {hex(new_t)}"
                )
        if name == "core":
            # core 的内部引用均为单元内相对跳或指向外部绝对地址，
            # 无需重编码（重编码发生在钩与 arena）——实测零变化
            assert changed == 0, f"core unexpectedly changed {changed} words"
        else:
            assert changed > 0, f"arena: relocation changed no words?"
