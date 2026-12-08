"""fixtures 与 tool-env 包装的测试。

需要分钟级真实解密的测试标 slow。
"""

import hashlib

import pytest

from z8aio import env, fixtures


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_stock_package_exists_and_sha_matches():
    assert fixtures.STOCK_PACKAGE.is_file()
    assert fixtures.STOCK_PACKAGE.stat().st_size == 99_051_117
    assert _sha256(fixtures.STOCK_PACKAGE) == fixtures.EXPECTED_STOCK_PACKAGE_SHA


def test_tool_env_paths_contain_both_llvm_dirs():
    e = env.tool_env()
    path = e["PATH"]
    assert "tools/llvm-19.1.7/bin" in path
    assert "tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin" in path
    assert e.get("JAVA_HOME")


@pytest.mark.slow
def test_ensure_stock_main_decrypts_and_is_idempotent():
    p = fixtures.ensure_stock_main()
    assert p.is_file()
    assert p.stat().st_size == fixtures.MAIN_LEN
    assert _sha256(p) == fixtures.EXPECTED_STOCK_MAIN_SHA
    # 幂等：再次调用不重建（用 mtime 不变作证据）
    mtime = p.stat().st_mtime_ns
    assert fixtures.ensure_stock_main() == p
    assert p.stat().st_mtime_ns == mtime
