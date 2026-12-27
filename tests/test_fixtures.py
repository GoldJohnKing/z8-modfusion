"""fixtures 与 tool-env 包装的测试。

需要分钟级真实解密的测试标 slow。
"""

import hashlib
import os
import subprocess
from pathlib import Path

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

def test_ensure_stock_dec_runs_the_tool_once(tmp_path, monkeypatch):
    """解密文件不存在时调用一次 decrypt_firmware.py；文件已在时不再调用，也不改它。"""
    dec = tmp_path / "Z_8_0311.dec"
    monkeypatch.setattr(fixtures, "STOCK_DEC", dec)
    monkeypatch.setattr(fixtures, "BUILD_INPUTS", tmp_path)
    key_json = tmp_path / "key.json"
    key_json.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(fixtures, "ensure_key", lambda: key_json)
    calls = []

    def fake_run_tool(cmd, cwd=None, check=True):
        calls.append(cmd)
        dec.write_bytes(b"decrypted")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(env, "run_tool", fake_run_tool)

    assert fixtures.ensure_stock_dec() == dec
    assert dec.read_bytes() == b"decrypted"
    assert len(calls) == 1
    assert calls[0][1] == str(fixtures.KEY_TOOL / "decrypt_firmware.py")
    assert calls[0][calls[0].index("--key") + 1] == str(key_json)
    assert calls[0][calls[0].index("--firmware") + 1] == str(fixtures.STOCK_PACKAGE)
    assert calls[0][calls[0].index("--out") + 1] == str(dec)

    dec.write_bytes(b"kept")
    assert fixtures.ensure_stock_dec() == dec
    assert dec.read_bytes() == b"kept"
    assert len(calls) == 1


def test_ensure_key_relinks_a_dangling_symlink_and_keeps_an_existing_key(tmp_path, monkeypatch):
    """key-firmware/ 里的链接悬空（目标已不存在）时 ensure_key 照样把链接改指原厂包位置，不抛
    FileExistsError；key.json 已在时不重建、不碰链接。"""
    build_inputs = tmp_path / "inputs"
    firmware_dir = build_inputs / "firmware"
    firmware_dir.mkdir(parents=True)
    for name in fixtures.KEY_AUX_IMAGES:
        (firmware_dir / name).write_bytes(b"fw-" + name.encode())
    monkeypatch.setattr(fixtures, "BUILD_INPUTS", build_inputs)
    monkeypatch.setattr(fixtures, "FIRMWARE_DIR", firmware_dir)
    key_dir = build_inputs / "key-firmware"
    key_dir.mkdir()
    # 悬空链接：指向一个不存在的旧位置，exists() 对它是 False
    for name in fixtures.KEY_AUX_IMAGES:
        (key_dir / name).symlink_to(tmp_path / "gone" / name)
    assert not (key_dir / fixtures.KEY_AUX_IMAGES[0]).exists()
    assert (key_dir / fixtures.KEY_AUX_IMAGES[0]).is_symlink()
    calls = []

    def fake_run_tool(cmd, cwd=None, check=True):
        calls.append(cmd)
        Path(cmd[cmd.index("--out") + 1]).write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(env, "run_tool", fake_run_tool)

    key_json = fixtures.ensure_key()

    assert key_json == build_inputs / "key.json" and key_json.is_file()
    assert len(calls) == 1
    assert calls[0][calls[0].index("--firmware-dir") + 1] == str(key_dir)
    for name in fixtures.KEY_AUX_IMAGES:
        link = key_dir / name
        assert link.is_symlink()
        assert os.readlink(link) == str(firmware_dir / name)
        assert link.read_bytes() == b"fw-" + name.encode()

    # key.json 已在：不再调用工具，链接原样保留
    first_link = key_dir / fixtures.KEY_AUX_IMAGES[0]
    inode = os.lstat(first_link).st_ino
    assert fixtures.ensure_key() == key_json
    assert len(calls) == 1
    assert os.lstat(first_link).st_ino == inode


def test_ensure_key_leaves_a_regular_file_in_key_firmware_alone(tmp_path, monkeypatch):
    """key-firmware/ 里是普通文件（不是链接）时 ensure_key 不删它也不改它，内容原样；其余名字照常建链接。"""
    build_inputs = tmp_path / "inputs"
    firmware_dir = build_inputs / "firmware"
    firmware_dir.mkdir(parents=True)
    for name in fixtures.KEY_AUX_IMAGES:
        (firmware_dir / name).write_bytes(b"fw-" + name.encode())
    monkeypatch.setattr(fixtures, "BUILD_INPUTS", build_inputs)
    monkeypatch.setattr(fixtures, "FIRMWARE_DIR", firmware_dir)
    key_dir = build_inputs / "key-firmware"
    key_dir.mkdir()
    kept = key_dir / fixtures.KEY_AUX_IMAGES[0]
    kept.write_bytes(b"user copy")
    inode = os.lstat(kept).st_ino
    calls = []

    def fake_run_tool(cmd, cwd=None, check=True):
        calls.append(cmd)
        Path(cmd[cmd.index("--out") + 1]).write_text("{}", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(env, "run_tool", fake_run_tool)

    assert fixtures.ensure_key() == build_inputs / "key.json"
    assert len(calls) == 1
    assert not kept.is_symlink() and kept.read_bytes() == b"user copy"
    assert os.lstat(kept).st_ino == inode
    for name in fixtures.KEY_AUX_IMAGES[1:]:
        assert os.readlink(key_dir / name) == str(firmware_dir / name)


def test_firmware_dir_is_build_inputs_firmware():
    assert fixtures.FIRMWARE_DIR == fixtures.BUILD_INPUTS / "firmware"
    assert fixtures.STOCK_PACKAGE.name == "Z_8_0311.bin"
