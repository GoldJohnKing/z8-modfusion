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


@pytest.mark.slow
def test_base_reproduces_r17():
    r = base.reproduce_base()
    assert r.main_sha == base.BASE_MAIN_SHA
    assert r.package_sha == base.BASE_PACKAGE_SHA
    assert r.package.stat().st_size == 99_051_117


@pytest.mark.slow
def test_base_receipts_captured():
    r = base.reproduce_base()
    log = r.out_dir / "build.log"
    assert log.is_file()
    assert log.stat().st_size > 0
