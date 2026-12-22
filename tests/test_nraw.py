"""N-RAW 画质快照重映射恢复测试（终审 R7 修正项，compose 集成验证）。"""

import struct

import pytest

from z8aio import nraw, tail
from z8aio.compose import compose
from z8aio.nraw import BLOB_CONT_VA, NRAW_HANDLER, NRAW_HOOK_VA, NRAW_SHIM_VA
from z8aio.relocate import reencode_branch
from z8aio.z8ext_base import reproduce_z8ext_base

VA_BASE = 0x40160000
MAPPING = {0: 0, 1: 1, 2: 1, 3: 0}  # NFP DERIVED.mapping（Fine 当 High、Basic 当 Normal）
SHIM_LEN = 0x28

# 底座处理器 0x40951510 的 10 条指令（z8ext_base.NRAW_HANDLER_VA；r32 与 z8-extended 底座逐字相同）：
# mov w8,w0; cmp w8,#2; b.eq; cmp w8,#3; b.ne; mov w8,#0; b; mov w8,#1; str w8,[x19,#0x378]; b 0x40F3E790
_HANDLER_WORDS = (
    0x2A0003E8,
    0x7100091F,
    0x540000A0,
    0x71000D1F,
    0x54000081,
    0x52800008,
    0x14000002,
    0x52800028,
    0xB9037A68,
    0x1417B497,
)
_BLOB_STORE_WORD = 0xB9037A60  # str w0, [x19, #0x378]：blob 内等价存储点
_BLOB_CONT_WORD = 0x14000E01  # b 0x40F4101C：等价存储点后一条的 blob 续行分支


def _synthetic_images() -> tuple[bytes, bytearray]:
    """零底的底座与合成镜像，只放处理器、blob 等价存储点与续行分支。

    长度是合成 MAIN 的长度 tail.IMAGE_LEN，尾部四页全零。
    """
    base_main = bytearray(tail.IMAGE_LEN)
    struct.pack_into("<10I", base_main, NRAW_HANDLER - VA_BASE, *_HANDLER_WORDS)
    image = bytearray(tail.IMAGE_LEN)
    struct.pack_into("<II", image, NRAW_HOOK_VA - VA_BASE, _BLOB_STORE_WORD, _BLOB_CONT_WORD)
    return bytes(base_main), image


def test_derive_nraw_shim_at_the_tail():
    """跳板在尾部页 A 的 0x44F71840，40 字节 = 处理器原样拷贝（末条分支重编码到 blob 续行）。

    钩字与末条分支由跳板地址算出，下面按固定值逐项核对。
    """
    assert NRAW_SHIM_VA == 0x44F71840 == tail.UNITS["nraw-shim"][0]
    assert SHIM_LEN == 0x28 == tail.UNITS["nraw-shim"][1] == nraw.NRAW_HANDLER_LEN
    base_main, image = _synthetic_images()
    spec = nraw.derive_nraw(base_main, bytes(image))
    assert spec.shim_va == NRAW_SHIM_VA and spec.hook_va == NRAW_HOOK_VA
    assert len(spec.shim) == SHIM_LEN
    assert spec.hook_word == 0x1500D00B  # b 0x40F3D814 → 0x44F71840
    assert spec.shim[: SHIM_LEN - 4] == struct.pack("<9I", *_HANDLER_WORDS[:9])
    assert struct.unpack_from("<I", spec.shim, SHIM_LEN - 4)[0] == 0x16FF3DEE  # b 0x44F71864 → 0x40F4101C

    nraw.apply_nraw(image, spec)
    off = NRAW_SHIM_VA - VA_BASE
    assert image[off : off + SHIM_LEN] == spec.shim
    assert struct.unpack_from("<I", image, NRAW_HOOK_VA - VA_BASE)[0] == 0x1500D00B
    # 钩后一条（blob 原续行分支）保持原样；页 A 里跳板两侧的字节不动
    assert struct.unpack_from("<I", image, NRAW_HOOK_VA + 4 - VA_BASE)[0] == _BLOB_CONT_WORD
    assert not any(image[off - 0x40 : off])
    assert not any(image[off + SHIM_LEN : off + 0x80])

    # 跳板落位区非零：拒绝
    base_main, image = _synthetic_images()
    image[off + SHIM_LEN - 1] = 0xFF
    with pytest.raises(RuntimeError, match="not zero"):
        nraw.derive_nraw(base_main, bytes(image))


def test_derive_nraw_rejects_a_shim_length_that_differs_from_the_tail_unit(monkeypatch):
    """跳板长度与 tail.UNITS 里 nraw-shim 的长度不符：构建失败。"""
    units = dict(tail.UNITS)
    units["nraw-shim"] = (units["nraw-shim"][0], SHIM_LEN + 1)
    monkeypatch.setattr(tail, "UNITS", units)
    base_main, image = _synthetic_images()
    with pytest.raises(RuntimeError, match="tail unit nraw-shim length"):
        nraw.derive_nraw(base_main, bytes(image))


def test_nraw_shim_execution_mapping_on_synthetic_image():
    """执行级（合成镜像）：钩位起跑，5 个输入值的映射与 NFP DERIVED.mapping 全等，并到达 blob 续行。"""
    import unicorn
    from unicorn import arm64_const

    base_main, image = _synthetic_images()
    nraw.apply_nraw(image, nraw.derive_nraw(base_main, bytes(image)))
    field = 0xA0FF0000  # [x19+0x378] 落点
    for value in (0, 1, 2, 3, 4):
        uc = unicorn.Uc(unicorn.UC_ARCH_ARM64, unicorn.UC_MODE_ARM)
        uc.mem_map(0x40000000, 0x10000000)
        uc.mem_map(0xA0000000, 0x2000000)
        uc.mem_write(VA_BASE, bytes(image))
        uc.reg_write(arm64_const.UC_ARM64_REG_SP, 0xA1001000)
        uc.reg_write(arm64_const.UC_ARM64_REG_LR, 0x50000000)
        uc.reg_write(arm64_const.UC_ARM64_REG_X0, value)
        uc.reg_write(arm64_const.UC_ARM64_REG_X19, field - 0x378)
        uc.mem_write(field, b"\xFF" * 4)
        seen = {"cont": False}

        def hook(uc_, address, size, user_data, _seen=seen):
            if address == BLOB_CONT_VA:
                _seen["cont"] = True
                _seen["stored"] = struct.unpack("<I", uc_.mem_read(field, 4))[0]
                _seen["w0"] = uc_.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF
                uc_.emu_stop()

        uc.hook_add(unicorn.UC_HOOK_CODE, hook)
        uc.emu_start(NRAW_HOOK_VA, 0x50000000, count=64)
        assert seen["cont"], f"value={value}: blob continuation never reached"
        want = MAPPING.get(value, value)
        assert seen["stored"] == want, f"value={value}: stored {seen['stored']} != mapped {want}"
        assert seen["w0"] == value  # w0 不被跳板破坏


@pytest.fixture(scope="module")
def composed(tmp_path_factory):
    out = tmp_path_factory.mktemp("aio-nraw")
    r = compose(out_dir=out)
    return {"result": r, "main": r.main.read_bytes()}


@pytest.fixture(scope="module")
def base_main():
    return reproduce_z8ext_base().main.read_bytes()


@pytest.mark.slow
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

        def hook(uc_, address, size, user_data, _seen=seen):
            if address == BLOB_CONT_VA:
                _seen["cont"] = True
                _seen["stored"] = struct.unpack("<I", uc_.mem_read(field, 4))[0]
                _seen["w0"] = uc_.reg_read(arm64_const.UC_ARM64_REG_W0) & 0xFFFFFFFF
                uc_.emu_stop()

        uc.hook_add(unicorn.UC_HOOK_CODE, hook)
        uc.emu_start(NRAW_HOOK_VA, 0x50000000, count=64)
        assert seen["cont"], f"value={value}: blob continuation never reached"
        want = MAPPING.get(value, value)
        assert seen["stored"] == want, (
            f"value={value}: stored {seen['stored']} != mapped {want}"
        )
        assert seen["w0"] == value  # w0 不被跳板破坏
