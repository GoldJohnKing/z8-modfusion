"""尾部追加区的布局（设计 4.4）：合成 MAIN 末尾四页里自有单元的地址和长度。

z8-extended 底座里没有可用的零区来放 spaf 单元和各层跳板，所以合成把自有单元全部放到
镜像末尾新追加的四页（0x44F71000..0x44F75000）。其他模块从这里取地址和窗口，不再各自
写死。尾部的内容按地址顺序如下：

| VA | 内容 | 大小 |
|---|---|---|
| 0x44F6495D..0x44F70708 | card-wav 追加区（表区和代码单元），不含它末尾的 13 字节横幅 | 48,555 字节 |
| 0x44F70708..0x44F71000 | 零填充，见 padding | 2,296 字节 |
| 0x44F71000..0x44F72000 | 页 A：spaf core 在 +0x000（1,552 字节），链跳板在 +0x800（32 字节），N-RAW 跳板在 +0x840（40 字节），Live 录音保护跳板在 +0x880（36 字节） | 4,096 字节 |
| 0x44F72000..0x44F74000 | 页 B、C：spaf arena（7,600 字节） | 8,192 字节 |
| 0x44F74000..0x44F75000 | 页 D：默认全开跳板在 +0x000（192 字节），连拍修复跳板在 +0x200、+0x240、+0x280（止于 +0x2C0），13 字节横幅在 +0xFF3 | 4,096 字节 |

合成 MAIN 长 81,874,944 字节，升级包长 99,118,352 字节，两者都比底座多 67,235 字节。
镜像的末 VA 是 0x44F75000。

执行权限：card-wav 的代码单元能在追加区原地执行，靠它改写的一处内存权限记录。它把
RAM 0xA02AAB050（文件 VA 0x44F16050）处的记录从 {1, 15, 0xA02AB5000, 0xA02AB5000, 0}
写成 {2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000}，终点是它自己单元的末尾按页取整。
尾部四页在这条记录之外，所以合成在镜像增长之后新增一步：把记录的终点从 0x44F71000 延到
0x44F75000，格式和属性不变。写入前逐字节核对前像 EXEC_MAP_PREIMAGE，写入后的记录
必须等于 EXEC_MAP_POSTIMAGE。

构建期的断言：assert_layout 核对四页布局，assert_branch_range 核对 b、bl 的距离。本模块
不导入项目里的其他模块，所以 assert_layout 不知道各单元的真实长度。产出单元的模块各自
把写入长度与 UNITS 里的长度对照。
"""

from __future__ import annotations

import struct

VA_BASE = 0x40160000  # 镜像的 VA 基址：文件偏移 = VA - VA_BASE

PAGE_A = 0x44F71000  # spaf core、链跳板、N-RAW 跳板、Live 录音保护跳板
PAGE_BC = 0x44F72000  # spaf arena，占两页
PAGE_D = 0x44F74000  # 默认全开跳板、三个连拍修复跳板、横幅
TAIL_END = 0x44F75000

IMAGE_LEN = 81_874_944  # 合成 MAIN 的长度，末 VA 是 TAIL_END
GROWTH = 67_235  # MAIN 与升级包都比底座多出的字节数：card-wav 追加区 48,555 + 零填充 2,296 + 四页 16,384

CARDWAV_APPEND_END = 0x44F70708  # card-wav 追加区的末尾（不含），已去掉它末尾的 13 字节横幅

BANNER_LEN = 13  # "Ver." + 8 字符身份 + NUL
BANNER_VA = 0x44F74FF3  # 页 D 的末尾 13 字节，也是镜像的末尾 13 字节

PAGES_BC_LEN = 0x2000  # 页 B、C 的长度：8,192 字节

# 单元名到 (VA, 长度)。长度是单元的真实字节数，不是按页取整的大小。
UNITS: dict[str, tuple[int, int]] = {
    "spaf-core": (0x44F71000, 1552),  # 页 A +0x000
    "chain-shim": (0x44F71800, 32),  # 页 A +0x800
    "nraw-shim": (0x44F71840, 40),  # 页 A +0x840
    "liveguard-shim": (0x44F71880, 36),  # 页 A +0x880
    "spaf-arena": (0x44F72000, 7600),  # 页 B、C +0x000
    "spaf-defaults-shim": (0x44F74000, 192),  # 页 D +0x000
    "cwburst-shim-a": (0x44F74200, 64),  # 页 D +0x200
    "cwburst-shim-b": (0x44F74240, 64),  # 页 D +0x240
    "cwburst-shim-c": (0x44F74280, 64),  # 页 D +0x280
    "banner": (0x44F74FF3, 13),  # 页 D +0xFF3
}

# 可执行映射记录：RAM 0xA02AAB050 处的 32 字节，格式 <IIQQQ。前两个 32 位字是 2 和 15，
# 后三个 64 位字是起点、终点、0x44F6C000。前像是 card-wav 写入的记录，后像只把终点
# （+0x10，VA 0x44F16060）从 0x44F71000 延到 0x44F75000。
EXEC_MAP_VA = 0x44F16050
EXEC_MAP_PREIMAGE = struct.pack("<IIQQQ", 2, 15, 0x44F6C000, 0x44F71000, 0x44F6C000)
EXEC_MAP_POSTIMAGE = struct.pack("<IIQQQ", 2, 15, 0x44F6C000, 0x44F75000, 0x44F6C000)

BRANCH_REACH = 0x8000000  # b、bl 的 26 位有符号立即数乘以 4：正负各 128 MiB


def spaf_window() -> tuple[int, int]:
    """spaf core 与 arena 的换窗窗口：尾部四页，即 [PAGE_A, TAIL_END)。

    relocate.plan_relocation 要求窗长不小于 core + 0x1000 + arena（0x33C0），只含 core 与
    arena 的三页（页 A、B、C，共 0x3000）不够，所以窗口延到尾部末尾。规划器仍把 core 放在
    PAGE_A、arena 放在 PAGE_BC，页 D 留给各层跳板。返回的是 VA；plan_relocation 取文件
    偏移，调用方减去 VA_BASE。
    """
    return PAGE_A, TAIL_END


def assert_layout() -> None:
    """断言 UNITS 的布局成立。任何一条不成立都抛 AssertionError，消息带单元名。

    1. 每个单元整体落在尾部四页 [PAGE_A, TAIL_END) 内，且长度大于 0。
    2. 每个单元的起点都不早于 card-wav 追加区的末尾 CARDWAV_APPEND_END。
    3. 任何两个单元都不重叠。
    4. 横幅占镜像的末尾 13 字节：起点等于 VA_BASE + IMAGE_LEN - 13，镜像的末 VA
       等于 TAIL_END，所以尾部四页都落在镜像内。

    先对全部单元做第 1、2 条，再做第 3 条：一个单元落出尾部时，报它自己的名字，
    不报它和别的单元的重叠。
    """
    placed: list[tuple[str, int, int]] = []
    for name, (va, length) in UNITS.items():
        end = va + length
        if not PAGE_A <= va < end <= TAIL_END:
            raise AssertionError(
                f"tail unit {name} [{va:#x}, {end:#x}) is not inside the tail "
                f"[{PAGE_A:#x}, {TAIL_END:#x})"
            )
        if va < CARDWAV_APPEND_END:
            raise AssertionError(
                f"tail unit {name} starts at {va:#x}, before the end of the "
                f"card-wav appended area {CARDWAV_APPEND_END:#x}"
            )
        placed.append((name, va, end))
    for index, (name, va, end) in enumerate(placed):
        for other, other_va, other_end in placed[:index]:
            if va < other_end and other_va < end:
                raise AssertionError(
                    f"tail unit {name} [{va:#x}, {end:#x}) overlaps "
                    f"{other} [{other_va:#x}, {other_end:#x})"
                )
    image_end = VA_BASE + IMAGE_LEN
    banner = (image_end - BANNER_LEN, BANNER_LEN)
    if BANNER_VA != banner[0] or UNITS.get("banner") != banner or TAIL_END != image_end:
        found = UNITS.get("banner")
        found_text = "absent" if found is None else f"({found[0]:#x}, {found[1]})"
        raise AssertionError(
            f"tail unit banner must fill the last {BANNER_LEN} bytes of the image, "
            f"[{banner[0]:#x}, {image_end:#x}), with TAIL_END {TAIL_END:#x} equal to "
            f"the image end: found BANNER_VA {BANNER_VA:#x} and UNITS entry {found_text}"
        )


def assert_branch_range(src: int, dst: int) -> None:
    """断言从 src 到 dst 的一条 b 或 bl 可达。距离达到 128 MiB 时抛 ValueError。"""
    distance = abs(dst - src)
    if distance >= BRANCH_REACH:
        raise ValueError(
            f"branch from {src:#x} to {dst:#x} spans {distance:#x} bytes, "
            f"the reach of b and bl is {BRANCH_REACH:#x} bytes"
        )


def padding(image_len_before_units: int) -> bytes:
    """返回零填充：从镜像长度 image_len_before_units（文件偏移）补到 PAGE_A。"""
    return bytes(PAGE_A - VA_BASE - image_len_before_units)
