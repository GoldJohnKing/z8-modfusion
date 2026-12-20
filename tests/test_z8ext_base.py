import hashlib
import subprocess
import sys
from pathlib import Path

import pytest
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN

from z8aio import env, z8ext_base as zb

VA = 0x40160000


def _b(pc: int, target: int) -> bytes:
    return (0x14000000 | (((target - pc) // 4) & 0x3FFFFFF)).to_bytes(4, "little")


def _bl(pc: int, target: int) -> bytes:
    return (0x94000000 | (((target - pc) // 4) & 0x3FFFFFF)).to_bytes(4, "little")


def _put(img: bytearray, va: int, data: bytes) -> None:
    img[va - VA : va - VA + len(data)] = data


def _handler_bytes() -> bytes:
    ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
    code, _ = ks.asm(
        "mov w8, w0; cmp w8, #2; b.eq one; cmp w8, #3; b.ne store; "
        "mov w8, #0; b store; one: mov w8, #1; store: str w8, [x19, #0x378]",
        zb.NRAW_HANDLER_VA,
    )
    assert code is not None and len(code) == 36
    return bytes(code) + _b(zb.NRAW_HANDLER_VA + 0x24, 0x40F3E790)


def _shape_ok_image() -> bytearray:
    img = bytearray(zb.COPY_END_SITE_VA - VA + 8)
    _put(img, zb.CHAIN_HEAD_VA, _b(zb.CHAIN_HEAD_VA, zb.CHAIN_HANDLER_VA))
    _put(img, zb.CHAIN_MISS_EXIT_VA, _b(zb.CHAIN_MISS_EXIT_VA, zb.CHAIN_CONT_VA))
    _put(img, zb.NRAW_SITE_VA, _b(zb.NRAW_SITE_VA, zb.NRAW_HANDLER_VA))
    _put(img, zb.NRAW_HANDLER_VA, _handler_bytes())
    for va, word in zb.QDATA_CRC_WORDS.items():
        _put(img, va, word.to_bytes(4, "little"))
    _put(img, zb.COPY_END_SITE_VA, bytes.fromhex("080080d20818a8f2"))
    return img


def test_branch_target_decodes_b_and_bl_and_rejects_other():
    assert zb.branch_target(_b(0x1000, 0x1008), 0x1000) == 0x1008
    assert zb.branch_target(_bl(0x1000, 0x0FFC), 0x1000) == 0x0FFC
    with pytest.raises(ValueError):
        zb.branch_target((0xD503201F).to_bytes(4, "little"), 0x1000)


def test_build_command_is_the_fixed_command_line_of_the_spec(tmp_path):
    out = tmp_path / "base-out"
    assert zb.build_command(out) == [
        sys.executable,
        "-B",
        str(zb.z8ext_nfp.Z8EXT_REPO / "build.py"),
        "--stock",
        str(zb.fixtures.STOCK_PACKAGE),
        "--output-dir",
        str(out),
        "--profile",
        "full",
        "--with-nfp-bundle",
        str(zb.z8ext_nfp.BUNDLE_DIR),
        "--version",
        "04.71",
        "--tag",
        "p2",
        "--live-clang",
        str(zb.LIVE_CLANG),
        "--movie-clang",
        str(zb.MOVIE_CLANG),
        "--llvm-bin",
        str(zb.LLVM_BIN),
        "--font",
        str(zb.FONT),
    ]


def test_assert_base_shape_accepts_the_layout_and_names_the_violation():
    img = _shape_ok_image()
    zb.assert_base_shape(img)
    bad = bytearray(img)
    _put(bad, zb.CHAIN_HEAD_VA, _b(zb.CHAIN_HEAD_VA, zb.CHAIN_HANDLER_VA + 4))
    with pytest.raises(AssertionError, match=hex(zb.CHAIN_HEAD_VA)):
        zb.assert_base_shape(bad)
    bad = bytearray(img)
    _put(bad, zb.NRAW_HANDLER_VA + 4, (0xD503201F).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(zb.NRAW_HANDLER_VA)):
        zb.assert_base_shape(bad)
    bad = bytearray(img)
    _put(bad, 0x401923D8, (0x52800008).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(0x401923D8)):
        zb.assert_base_shape(bad)
    bad = bytearray(img)
    _put(bad, zb.COPY_END_SITE_VA + 4, (0xD503201F).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(zb.COPY_END_SITE_VA)):
        zb.assert_base_shape(bad)


def test_payload_symbols_parses_nm_output_and_drops_file_symbols():
    elf = Path("/nonexistent.elf")
    sample = (
        "000000004019f020 t runtime\n"
        "000000004019fb0c t wanted\n"
        "0000000000000000 a runtime.c\n"
        "                 U malloc\n"
        "000000004019fb70 t allowed\n"
    )
    saved = env.run_tool
    env.run_tool = lambda cmd, cwd=None, check=True: subprocess.CompletedProcess(cmd, 0, stdout=sample, stderr="")
    try:
        syms = zb.payload_symbols(elf)
    finally:
        env.run_tool = saved
    assert syms == {"runtime": 0x4019F020, "wanted": 0x4019FB0C, "allowed": 0x4019FB70}


def test_live_symbol_check_names_missing_symbols():
    zb.assert_live_symbols({"runtime": zb.RUNTIME_VA, "wanted": zb.WANTED_VA})
    with pytest.raises(RuntimeError, match="wanted"):
        zb.assert_live_symbols({"runtime": zb.RUNTIME_VA})
    with pytest.raises(RuntimeError, match="runtime"):
        zb.assert_live_symbols({"wanted": zb.WANTED_VA + 4})


def test_build_refuses_existing_dir_and_wrong_font_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(zb.z8ext_nfp, "check_repos", lambda: None)
    existing = tmp_path / "exists"
    existing.mkdir()
    with pytest.raises(RuntimeError, match="exists"):
        zb.build_z8ext_base(existing)
    font = tmp_path / "font.ttf"
    font.write_bytes(b"not the font")
    monkeypatch.setattr(zb, "FONT", font)
    with pytest.raises(RuntimeError, match="a3041811"):
        zb.build_z8ext_base(tmp_path / "out")


def test_preflight_rejects_wrong_z8ext_commit_before_the_font(tmp_path, monkeypatch):
    def refuse():
        raise RuntimeError("refs/z8-extended: expected 98047ab…, found 0…")

    monkeypatch.setattr(zb.z8ext_nfp, "check_repos", refuse)
    monkeypatch.setattr(zb, "FONT", tmp_path / "missing.ttf")
    with pytest.raises(RuntimeError, match="refs/z8-extended"):
        zb.build_z8ext_base(tmp_path / "out")


def _cache_dir(tmp_path: Path) -> Path:
    out = tmp_path / "cache"
    (out / "stage0").mkdir(parents=True)
    (out / "stage1").mkdir()
    (out / "stage2").mkdir()
    files = {
        "main.main": b"m",
        "Z_8_0471.bin": b"p",
        "stage0/stage0.main": b"s0",
        "stage1/stage1.main": b"s1",
        "stage2/stage2.main": b"s2",
    }
    for name, data in files.items():
        (out / name).write_bytes(data)
    return out


def _pin_cache(monkeypatch, skip: str) -> None:
    hashes = {
        "main.main": hashlib.sha256(b"m").hexdigest(),
        "Z_8_0471.bin": hashlib.sha256(b"p").hexdigest(),
        "stage0/stage0.main": hashlib.sha256(b"s0").hexdigest(),
        "stage1/stage1.main": hashlib.sha256(b"s1").hexdigest(),
        "stage2/stage2.main": hashlib.sha256(b"s2").hexdigest(),
    }
    monkeypatch.setattr(zb, "BASE_MAIN_SHA256", "0" * 64 if skip == "main.main" else hashes["main.main"])
    monkeypatch.setattr(zb, "BASE_PACKAGE_SHA256", "0" * 64 if skip == "Z_8_0471.bin" else hashes["Z_8_0471.bin"])
    monkeypatch.setattr(
        zb,
        "BASE_STAGE_SHA256",
        {k: ("0" * 64 if k == skip else v) for k, v in hashes.items() if k.startswith("stage")},
    )


def test_reproduce_uses_cache_only_when_all_five_hashes_match(tmp_path, monkeypatch):
    out = _cache_dir(tmp_path)
    monkeypatch.setattr(zb, "build_z8ext_base", lambda out_dir: pytest.fail("a mismatch must not rebuild"))
    for skip in ("main.main", "Z_8_0471.bin", "stage2/stage2.main"):
        _pin_cache(monkeypatch, skip)
        with pytest.raises(RuntimeError, match="hash"):
            zb.reproduce_z8ext_base(out)
    assert (out / "main.main").read_bytes() == b"m"
    (out / "manifest.json").write_text('{"build_id": "0x99ad0473"}')
    _pin_cache(monkeypatch, "none")
    result = zb.reproduce_z8ext_base(out)
    assert result.main == out / "main.main"
    assert result.main_sha256 == zb.BASE_MAIN_SHA256
    assert result.build_id == zb.BASE_BUILD_ID


@pytest.mark.slow
def test_base_reproduces_twice_and_matches_pins(tmp_path):
    hashes = zb.verify_reproducible(tmp_path)
    assert hashes["main.main"] == zb.BASE_MAIN_SHA256
    assert hashes["Z_8_0471.bin"] == zb.BASE_PACKAGE_SHA256
    for name, digest in zb.BASE_STAGE_SHA256.items():
        assert hashes[name] == digest
    result = zb.reproduce_z8ext_base(tmp_path / "a")
    assert result.main_sha256 == zb.BASE_MAIN_SHA256
    assert result.build_id == zb.BASE_BUILD_ID
    zb.assert_base_shape((tmp_path / "a" / "main.main").read_bytes())
    zb.assert_live_symbols(zb.payload_symbols(tmp_path / "a" / "stage1" / "payload.elf"))
