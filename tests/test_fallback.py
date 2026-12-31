import hashlib
import json

import pytest

from z8aio import fallback, identity, z8ext_base


def test_stamp_fallback_main_rejects_wrong_length_and_bad_version():
    with pytest.raises(ValueError):
        fallback.stamp_fallback_main(bytearray(1000))
    img = bytearray(fallback.STOCK_MAIN_LEN)
    img[identity.CRC16_HOOD_OFF : identity.CRC16_HOOD_OFF + 4] = identity.CRC16_HOOD_WORD
    with pytest.raises(ValueError):
        fallback.stamp_fallback_main(img, "05.01.p99")


def test_stamp_fallback_main_writes_the_identity_and_build_id():
    img = bytearray(fallback.STOCK_MAIN_LEN)
    img[identity.CRC16_HOOD_OFF : identity.CRC16_HOOD_OFF + 4] = identity.CRC16_HOOD_WORD
    out, build_id = fallback.stamp_fallback_main(img)
    assert len(out) == fallback.STOCK_MAIN_LEN
    assert bytes(out[-13:]) == b"Ver.05.01.p0\x00"
    assert bytes(out[identity.TRAILER_ID_OFF : identity.TRAILER_ID_OFF + 9]) == b"05.01.p0\x00"
    assert build_id == identity.compute_build_id(out)


def test_build_refuses_an_out_dir_with_foreign_entries(tmp_path):
    out = tmp_path / "fb"
    out.mkdir()
    (out / "keep.txt").write_text("keep")
    with pytest.raises(RuntimeError, match="keep.txt"):
        fallback.check_out_dir_replaceable(out)
    assert (out / "keep.txt").read_text() == "keep"
    (out / "keep.txt").unlink()
    for name in ("main.main", "Z_8_0501p0.bin", "report.json"):
        (out / name).write_bytes(b"x")
    fallback.check_out_dir_replaceable(out)
    # 原厂包和别的版本的包不在允许的三个名字里。
    for name in ("Z_8_0311.bin", "Z_8_0501p1.bin"):
        (out / name).write_bytes(b"x")
        with pytest.raises(RuntimeError, match=name):
            fallback.check_out_dir_replaceable(out)
        (out / name).unlink()
    with pytest.raises(RuntimeError, match=r"Z_8_0501p0\.bin"):
        fallback.check_out_dir_replaceable(out, version="05.01.p1")
    (out / "stage0").mkdir()
    with pytest.raises(RuntimeError, match="stage0"):
        fallback.check_out_dir_replaceable(out)


def test_build_refuses_a_foreign_out_dir_before_it_reads_the_base(tmp_path):
    out = tmp_path / "fb"
    out.mkdir()
    (out / "keep.txt").write_text("keep")
    # 底座文件不存在：拒绝发生在读底座之前。
    with pytest.raises(RuntimeError, match="keep.txt"):
        fallback.build_fallback_package(tmp_path / "missing.main", out)
    assert [entry.name for entry in out.iterdir()] == ["keep.txt"]
    assert (out / "keep.txt").read_text() == "keep"


def test_build_refuses_the_directory_that_holds_the_base(tmp_path):
    out = tmp_path / "fb"
    out.mkdir()
    base = out / "main.main"
    base.write_bytes(b"base")
    fallback.check_out_dir_replaceable(out)  # 只做目录核对的话，这个目录允许重建
    with pytest.raises(RuntimeError, match="base MAIN"):
        fallback.build_fallback_package(base, out)
    assert base.read_bytes() == b"base"
    assert [entry.name for entry in out.iterdir()] == ["main.main"]


def test_build_refuses_an_unpinned_or_shapeless_base_before_it_touches_out_dir(tmp_path):
    base = tmp_path / "zero.main"
    with open(base, "wb") as handle:
        handle.truncate(fallback.STOCK_MAIN_LEN)
    out = tmp_path / "fb"
    found = hashlib.sha256(bytes(fallback.STOCK_MAIN_LEN)).hexdigest()
    assert found != z8ext_base.BASE_MAIN_SHA256
    with pytest.raises(ValueError, match=f"expected {z8ext_base.BASE_MAIN_SHA256}, found {found}"):
        fallback.build_fallback_package(base, out)
    with pytest.raises(AssertionError, match=hex(z8ext_base.CHAIN_HEAD_VA)):
        fallback.build_fallback_package(base, out, allow_unpinned_base=True)
    assert not out.exists()


@pytest.mark.slow
def test_build_fallback_package_end_to_end(tmp_path):
    result = fallback.build_fallback_package(z8ext_base.DEFAULT_OUT / "main.main", tmp_path / "fb")
    assert result.package.stat().st_size == fallback.STOCK_PACKAGE_LEN
    assert result.main.stat().st_size == fallback.STOCK_MAIN_LEN
    assert result.build_id == identity.compute_build_id(result.main.read_bytes())
    names = [name for name, _, _ in result.modules]
    assert len(names) == 5
    assert names[2] == "eg2070_0501p0.bi"
    assert names[0] == "ex2070_030000.bi"
    report = json.loads((result.out_dir / "report.json").read_text())
    assert report["package_sha256"] == result.package_sha256
    assert report["modules"] == [[n, s, l] for n, s, l in result.modules]


def test_fallback_identity_is_frozen_and_not_shared_with_identity():
    assert fallback.FALLBACK_VERSION == "05.01.p0"
    assert not hasattr(fallback, "DEFAULT_VERSION")
    assert fallback.DEFAULT_OUT.name == "fallback-" + fallback.FALLBACK_VERSION.replace(".", "")
