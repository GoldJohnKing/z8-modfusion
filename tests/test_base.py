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
    assert base.DEFAULT_FONT.name == "msyh.ttc"


def _make_fake_toolchains(repo_root):
    core = repo_root / "tools" / "llvm-18.1.8-noble" / "usr" / "lib" / "llvm-18" / "bin" / "clang-18"
    live = repo_root / "tools" / "llvm-21.1.8-ubuntu" / "usr" / "lib" / "llvm-21" / "bin" / "clang-21"
    return core, live


@pytest.mark.parametrize("missing", ["core_clang", "live_clang", "font"])
def test_reproduce_base_preflight_checks_fail_fast(tmp_path, monkeypatch, missing):
    """缺 core_clang、live_clang 或字体时在建目录与拉起子进程前立即抛 FileNotFoundError。"""
    fake_repo = tmp_path / "repo"
    core, live = _make_fake_toolchains(fake_repo)
    font = tmp_path / "msyh.ttc"
    if missing != "core_clang":
        core.parent.mkdir(parents=True, exist_ok=True)
        core.write_text("stub")
    if missing != "live_clang":
        live.parent.mkdir(parents=True, exist_ok=True)
        live.write_text("stub")
    if missing != "font":
        font.write_bytes(b"font")

    monkeypatch.setattr(base, "REPO_ROOT", fake_repo)
    monkeypatch.delenv("Z8AIO_BASE_FONT", raising=False)
    called = []

    def fail_if_called(*args, **kwargs):
        called.append((args, kwargs))
        raise AssertionError("env.run_tool should not have been called")

    monkeypatch.setattr(base.env, "run_tool", fail_if_called)

    out_dir = tmp_path / "nested" / "base-out"
    want_path = {"core_clang": core, "live_clang": live, "font": font}[missing]
    with pytest.raises(FileNotFoundError) as ei:
        base.reproduce_base(out_dir=out_dir, font=font)
    assert str(want_path) in str(ei.value)
    assert called == []
    assert not out_dir.parent.exists()


def test_reproduce_base_passes_font_arg_and_env_override(tmp_path, monkeypatch):
    """未传 font 参数时按 Z8AIO_BASE_FONT 解析，并向 BUILD_SCRIPT 显式传 --font。"""
    fake_repo = tmp_path / "repo"
    core, live = _make_fake_toolchains(fake_repo)
    for p in (core, live):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("stub")
    env_font = tmp_path / "custom-msyh.ttc"
    env_font.write_bytes(b"font")

    monkeypatch.setattr(base, "REPO_ROOT", fake_repo)
    monkeypatch.setenv("Z8AIO_BASE_FONT", str(env_font))

    seen_cmd = []

    class _DummyProc:
        returncode = 1
        stdout = ""
        stderr = "stop after capture"

    def fake_run_tool(cmd, **kwargs):
        seen_cmd.extend(cmd)
        return _DummyProc()

    monkeypatch.setattr(base.env, "run_tool", fake_run_tool)

    with pytest.raises(RuntimeError, match="fenestra from-stock build failed"):
        base.reproduce_base(out_dir=tmp_path / "base-out")
    idx = seen_cmd.index("--font")
    assert seen_cmd[idx + 1] == str(env_font)


def test_reproduce_base_cache_hit_does_not_require_toolchain_or_font(tmp_path, monkeypatch):
    """已有正确哈希的底座产物时直接复用，不依赖本地 clang 或宿主机字体。"""
    out_dir = tmp_path / "cached-base"
    out_dir.mkdir()
    main = out_dir / "main.main"
    package = out_dir / "Z_8_0416.bin"
    main.write_bytes(b"fake-main-bytes")
    package.write_bytes(b"fake-pkg-bytes")

    monkeypatch.setattr(base, "BASE_MAIN_SHA", _sha256(main))
    monkeypatch.setattr(base, "BASE_PACKAGE_SHA", _sha256(package))
    monkeypatch.setattr(base, "REPO_ROOT", tmp_path / "missing-repo")
    monkeypatch.setattr(base, "DEFAULT_FONT", tmp_path / "missing-msyh.ttc")
    monkeypatch.delenv("Z8AIO_BASE_FONT", raising=False)
    monkeypatch.setattr(
        base.env,
        "run_tool",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("should not invoke run_tool")),
    )

    res = base.reproduce_base(out_dir=out_dir)
    assert res.main == main and res.package == package
    assert res.main_sha == _sha256(main) and res.package_sha == _sha256(package)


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
