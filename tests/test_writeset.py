"""WriteSet 模型与图像差分测试（合成数据）。"""

import pytest

from z8aio.writeset import PreimageError, Write, WriteSet, diff_images, intersect


def _mk(old_chunks, new_chunks, base=b"\x00" * 200):
    old = bytearray(base)
    new = bytearray(base)
    for start, data in old_chunks:
        old[start : start + len(data)] = data
    for start, data in new_chunks:
        new[start : start + len(data)] = data
    return bytes(old), bytes(new)


def test_diff_images_produces_writes_for_two_regions():
    old, new = _mk([], [(10, b"\x01" * 10), (50, b"\x02" * 10)])
    ws = diff_images(old, new, owner="t")
    assert len(ws.writes) == 2
    (w,) = [w for w in ws.writes if w.offset == 10]
    assert w.old == b"\x00" * 10 and w.new == b"\x01" * 10
    assert w.owner == "t" and w.tag


def test_apply_roundtrip_restores_original():
    old, new = _mk([], [(10, b"\x01" * 10), (50, b"\x02" * 10)])
    ws = diff_images(old, new, owner="t")
    img = bytearray(old)
    ws.apply(img)
    assert bytes(img) == new
    # 反向应用（交换 old/new）恢复
    rev = WriteSet([Write(w.offset, w.new, w.old, w.owner, w.tag) for w in ws.writes])
    rev.apply(img)
    assert bytes(img) == old


def test_intersect_finds_exactly_one_overlapping_pair():
    a_old, a_new = _mk([], [(10, b"\x01" * 10), (50, b"\x02" * 10)])
    b_old, b_new = _mk([], [(15, b"\x03" * 10), (90, b"\x04" * 5)])
    a = diff_images(a_old, a_new, owner="a")
    b = diff_images(b_old, b_new, owner="b")
    pairs = intersect(a, b)
    assert len(pairs) == 1
    wa, wb = pairs[0]
    assert wa.offset == 10 and wb.offset == 15  # [10,20) 与 [15,25) 相交


def test_apply_raises_preimage_error_with_site_on_mismatch():
    old, new = _mk([], [(10, b"\x01" * 10)])
    ws = diff_images(old, new, owner="t")
    img = bytearray(old)
    img[12] = 0x99  # 破坏前像
    with pytest.raises(PreimageError) as ei:
        ws.apply(img)
    assert "0x" in str(ei.value)  # 报错带位点
    assert hex(10) in str(ei.value)


def test_sites_returns_intervals_sorted():
    old, new = _mk([], [(50, b"\x02" * 10), (10, b"\x01" * 10)])
    ws = diff_images(old, new, owner="t")
    assert ws.sites() == [(10, 20), (50, 60)]
