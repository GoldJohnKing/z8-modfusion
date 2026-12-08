"""N-RAW 画质快照重映射恢复测试（终审 R7 修正项，compose 集成验证）。"""

import struct
from pathlib import Path

import pytest

from z8aio.base import reproduce_base
from z8aio.compose import compose
from z8aio.nraw import BLOB_CONT_VA, NRAW_HOOK_VA, NRAW_HANDLER, NRAW_SHIM_VA
from z8aio.relocate import reencode_branch

VA_BASE = 0x40160000
MAPPING = {0: 0, 1: 1, 2: 1, 3: 0}  # NFP DERIVED.mapping（Fine 当 High、Basic 当 Normal）
SHIM_LEN = 0x28


@pytest.fixture(scope="module")
def composed(tmp_path_factory):
    out = tmp_path_factory.mktemp("aio-nraw")
    r = compose(out_dir=out)
    return {"result": r, "main": r.main.read_bytes()}


@pytest.fixture(scope="module")
def base_main():
    return reproduce_base().main.read_bytes()


def test_nraw_structural_invariants(composed, base_main):
    """钩（blob 等价存储点）→ 跳板 → blob 续行；跳板 = 底座处理器逐字拷贝
    （末条分支重编码）。"""
    main = composed["main"]
    # 钩：0x40F3D814 改写为 b → 跳板（imm26 带符号）
    w = struct.unpack_from("<I", main, NRAW_HOOK_VA - VA_BASE)[0]
    op = (w >> 26) & 0x3F
    assert op == 0x05
    imm = w & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    assert NRAW_HOOK_VA + imm * 4 == NRAW_SHIM_VA
    # 跳板 = 底座处理器 0x28 字节，末 4 字节重编码到 blob 续行
    shim = main[NRAW_SHIM_VA - VA_BASE : NRAW_SHIM_VA - VA_BASE + SHIM_LEN]
    body = base_main[NRAW_HANDLER - VA_BASE : NRAW_HANDLER - VA_BASE + SHIM_LEN]
    assert shim[: SHIM_LEN - 4] == body[: SHIM_LEN - 4]
    shim_tail_va = NRAW_SHIM_VA + SHIM_LEN - 4
    want_tail = reencode_branch(
        struct.unpack_from("<I", base_main, NRAW_HANDLER + SHIM_LEN - 4 - VA_BASE)[0],
        shim_tail_va,
        BLOB_CONT_VA,
    )
    assert struct.unpack_from("<I", shim, SHIM_LEN - 4)[0] == want_tail
    # 钩后一条（blob 原续行分支）保持原样（imm26 带符号）
    cont = struct.unpack_from("<I", main, NRAW_HOOK_VA + 4 - VA_BASE)[0]
    op = (cont >> 26) & 0x3F
    assert op == 0x05
    imm = cont & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    assert NRAW_HOOK_VA + 4 + imm * 4 == BLOB_CONT_VA
    # 登记入 applied（owner z8aio/nraw，2 条：钩 + 跳板）
    nraw_writes = composed["result"].applied.get("z8aio/nraw", [])
    assert len(nraw_writes) == 2
    assert {w.tag for w in nraw_writes} == {"nraw-hook", "nraw-shim"}


@pytest.mark.slow
def test_nraw_execution_mapping(composed):
    """执行级：钩位起跑，5 个输入值的映射与 NFP DERIVED.mapping 全等。"""
    import unicorn
    from unicorn import arm64_const

    img = composed["main"]
    field = 0xA0FF0000  # [x19+0x378] 落点
    for value in (0, 1, 2, 3, 4):
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x40000000, 0x10000000)
        uc.mem_map(0xA0000000, 0x2000000)
        uc.mem_write(0x40160000, img[:81_807_709])
        uc.mem_write(VA_BASE + 0x4E04960, img[0x4E04960:])
        sp = 0xA1001000
        uc.reg_write(arm64_const.UC_ARM64_REG_SP, sp)
        uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
        uc.reg_write(arm64_const.UC_ARM64_REG_X0, value)
        uc.reg_write(arm64_const.UC_ARM64_REG_X19, field - 0x378)
        uc.mem_write(field, b"\xFF" * 4)
        seen = {"cont": False}

        def hook(uc_, address, size, user_data):
            if address == BLOB_CONT_VA:
                seen["cont"] = True
                seen["stored"] = struct.unpack("<I", uc_.mem_read(field, 4))[0]
                seen["w0"] = uc_.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF
                uc_.emu_stop()

        uc.hook_add(unicorn.UC_HOOK_CODE, hook)
        uc.emu_start(NRAW_HOOK_VA, 0x50000000, count=64)
        assert seen["cont"], f"value={value}: blob continuation never reached"
        want = MAPPING.get(value, value)
        assert seen["stored"] == want, (
            f"value={value}: stored {seen['stored']} != mapped {want}"
        )
        assert seen["w0"] == value  # w0 不被跳板破坏
