"""空闲窗口搜索：为单元换窗找候选区。"""

import pytest

from z8aio.audit.windows import MAIN_LEN, free_windows


def test_window_ceiling_is_stock_main_length():
    assert MAIN_LEN == 81_807_709
    assert MAIN_LEN == 0x4E0495D


def test_gap_past_image_end_is_an_error():
    """占用图为空时唯一的空隙一直伸到上界；镜像比上界短，越界部分不得当作零区。"""
    base = b"\x00" * 0x3000
    with pytest.raises(RuntimeError, match="image end"):
        free_windows([], need=0x1000, hook_sites=[], base=base)


def test_window_inside_image_is_returned():
    base = b"\x00" * 0x41000
    wins = free_windows([], need=0x1000, hook_sites=[], base=base, ceil=0x41000)
    assert wins == [(0x40000, 0x41000)]


def test_default_ceiling_is_the_stock_main_end():
    """free_windows 的默认上界止于原厂 MAIN 尾。

    默认参数是 None，运行时才解析成 MAIN_LEN，只能用行为来固定。用正好
    MAIN_LEN 长的全零底座走默认参数：上界正确时空隙止于镜像尾，返回
    完整窗口；上界偏大（如历史错误值 0x4E04EFD）时空隙越过镜像尾，
    free_windows 直接报错；上界偏小时窗口的终点跟着变小。
    """
    base = b"\x00" * MAIN_LEN
    wins = free_windows([], need=0x1000, hook_sites=[], base=base)
    assert wins == [(0x40000, MAIN_LEN)]
