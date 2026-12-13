"""P0 底座复现测试（真实构建，分钟级，标 slow）。"""

import hashlib

import pytest

from z8aio import base


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_base_constants_match_r31():
    assert base.BASE_MAIN_SHA == "34ab1a4d092601ce8db1abd3220200e6d7bb481e1d6a32c2dc63c28869e31609"
    assert base.BASE_PACKAGE_SHA == "f3805d446033e5410eb499588ac8458c433aa52f6d2c2101512173ede89ac3f5"
    assert base.BASE_BUILD_ID == 0xB99C5FF2
    assert base.DEFAULT_OUT.name == "base-r31"


@pytest.mark.slow
def test_base_reproduces_r31():
    r = base.reproduce_base()
    assert r.main_sha == base.BASE_MAIN_SHA
    assert r.package_sha == base.BASE_PACKAGE_SHA
    assert r.package.name == "Z_8_0416.bin"
    assert r.package.stat().st_size == 99_051_117


@pytest.mark.slow
def test_base_receipts_captured():
    r = base.reproduce_base()
    log = r.out_dir / "build.log"
    assert log.is_file()
    assert log.stat().st_size > 0
