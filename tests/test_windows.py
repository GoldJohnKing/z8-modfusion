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
