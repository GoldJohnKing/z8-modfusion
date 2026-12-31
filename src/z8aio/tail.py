"""尾部追加区的布局：合成 MAIN 末尾四页里自有单元的地址和长度。

z8-extended 底座里没有可用的零区来放 spaf 单元和各层跳板，所以合成把自有单元全部放到
镜像末尾新追加的四页（0x44F65000..0x44F69000）。card-wav 已内建于 z8-extended 底座的
feature_zone 中，不再占据尾部追加区。尾部的内容按地址顺序如下：

| VA | 内容 | 大小 |
|---|---|---|
| 0x44F6495D..0x44F65000 | 零填充，见 padding | 1,699 字节 |
| 0x44F65000..0x44F66000 | 页 A：spaf core 在 +0x000（1,552 字节），链跳板在 +0x800（32 字节），N-RAW 跳板在 +0x840（40 字节） | 4,096 字节 |
| 0x44F66000..0x44F68000 | 页 B、C：spaf arena（7,600 字节） | 8,192 字节 |
| 0x44F68000..0x44F69000 | 页 D：默认全开跳板在 +0x000（192 字节），13 字节横幅在 +0xFF3 | 4,096 字节 |

合成 MAIN 长 81,825,792 字节，升级包长 99,069,200 字节，两者都比底座多 18,083 字节。
镜像的末 VA 是 0x44F69000。

执行权限：原厂 RAM 0xA02AAB110 的资源只读区止于 0x44F64950（早于 0x44F65000），无需改写。
合成在原厂空槽 RAM 0xA02AAB050（文件 VA 0x44F16050）写入一条可执行映射记录：从原厂
{1, 15, 0xA02AB5000, 0xA02AB5000, 0} 写成 {2, 15, 0x44F65000, 0x44F69000, 0x44F65000}，
尾部四页由此获得执行权限。
"""

from __future__ import annotations

import struct

VA_BASE = 0x40160000  # 镜像的 VA 基址：文件偏移 = VA - VA_BASE
STOCK_MAIN_END = 0x44F6495D  # 原厂与底座 MAIN 的末 VA（81,807,709 字节）

PAGE_A = 0x44F65000  # spaf core、链跳板、N-RAW 跳板
PAGE_BC = 0x44F66000  # spaf arena，占两页
PAGE_D = 0x44F68000  # 默认全开跳板、横幅
TAIL_END = 0x44F69000

IMAGE_LEN = 81_825_792  # 合成 MAIN 的长度，末 VA 是 TAIL_END
GROWTH = 18_083  # MAIN 与升级包都比底座多出的字节数：零填充 1,699 + 四页 16,384

BANNER_LEN = 13  # "Ver." + 8 字符身份 + NUL
BANNER_VA = 0x44F68FF3  # 页 D 的末尾 13 字节，也是镜像的末尾 13 字节

# 单元名到 (VA, 长度)。长度是单元的真实字节数，不是按页取整的大小。
UNITS: dict[str, tuple[int, int]] = {
    "spaf-core": (0x44F65000, 1552),  # 页 A +0x000
    "chain-shim": (0x44F65800, 32),  # 页 A +0x800
    "nraw-shim": (0x44F65840, 40),  # 页 A +0x840
    "spaf-arena": (0x44F66000, 7600),  # 页 B、C +0x000
    "spaf-defaults-shim": (0x44F68000, 192),  # 页 D +0x000
    "banner": (0x44F68FF3, 13),  # 页 D +0xFF3
}

# 可执行映射记录：RAM 0xA02AAB050（文件 VA 0x44F16050）处的 32 字节，格式 <IIQQQ。
# 前像是原厂空闲记录，后像为尾部四页 [PAGE_A, TAIL_END) 建立 RX 映射。
EXEC_MAP_VA = 0x44F16050
EXEC_MAP_PREIMAGE = struct.pack("<IIQQQ", 1, 15, 0xA02AB5000, 0xA02AB5000, 0)
EXEC_MAP_POSTIMAGE = struct.pack("<IIQQQ", 2, 15, PAGE_A, TAIL_END, PAGE_A)

BRANCH_REACH = 0x8000000  # b、bl 的 26 位有符号立即数乘以 4：正负各 128 MiB


def spaf_window() -> tuple[int, int]:
    """spaf core 与 arena 的换窗窗口：尾部四页，即 [PAGE_A, TAIL_END)。"""
    return PAGE_A, TAIL_END


def assert_layout() -> None:
    """断言 UNITS 的布局成立。任何一条不成立都抛 AssertionError，消息带单元名。"""
    placed: list[tuple[str, int, int]] = []
    for name, (va, length) in UNITS.items():
        end = va + length
        if not PAGE_A <= va < end <= TAIL_END:
            raise AssertionError(
                f"tail unit {name} [{va:#x}, {end:#x}) is not inside the tail "
                f"[{PAGE_A:#x}, {TAIL_END:#x})"
            )
        if va < STOCK_MAIN_END:
            raise AssertionError(
                f"tail unit {name} starts at {va:#x}, before the end of stock MAIN "
                f"{STOCK_MAIN_END:#x}"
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
