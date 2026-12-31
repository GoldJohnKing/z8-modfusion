import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from keystone import KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN, Ks

from z8aio import env
from z8aio import z8ext_base as zb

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
    qva = zb.QDATA_CRC_SCAN_RANGE[0]
    for lo_w, hi_w in zb.QDATA_CRC_PAIRS:
        _put(img, qva, lo_w.to_bytes(4, "little"))
        _put(img, qva + 4, hi_w.to_bytes(4, "little"))
        qva += 16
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
        "--enable",
        "burst-precapture",
        "--enable",
        "gyroflow",
        "--enable",
        "card-wav",
        "--ui-backend",
        "lvgl",
        "--with-z8ui",
        str(zb.Z8UI_REPO),
        "--bird-spaf-gates",
        "--with-nfp-bundle",
        str(zb.z8ext_nfp.BUNDLE_DIR),
        "--version",
        "04.71",
        "--tag",
        "p3",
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
    _put(bad, zb.QDATA_CRC_SCAN_RANGE[0] + 16, (0x52800008).to_bytes(4, "little"))
    with pytest.raises(AssertionError, match=hex(zb.QDATA_CRC_SCAN_RANGE[0])):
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
    monkeypatch.setattr(zb, "_check_ui_repos", lambda: None)
    existing = tmp_path / "exists"
    existing.mkdir()
    with pytest.raises(RuntimeError, match=r"exists.*build\.log.*call build_z8ext_base again"):
        zb.build_z8ext_base(existing)
    assert [entry.name for entry in existing.iterdir()] == []
    font = tmp_path / "font.ttf"
    font.write_bytes(b"not the font")
    monkeypatch.setattr(zb, "FONT", font)
    with pytest.raises(RuntimeError, match="a3041811"):
        zb.build_z8ext_base(tmp_path / "out")


def test_preflight_rejects_wrong_z8ext_commit_before_the_font(tmp_path, monkeypatch):
    def refuse():
        raise RuntimeError("refs/z8-extended: expected 80f3a63…, found 0…")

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
        "stage1/payload.elf": b"elf",
    }
    for name, data in files.items():
        (out / name).write_bytes(data)
    (out / "zone.json").write_text(_zone_json(hex(zb.CARD_WAV_TEXT_VA)))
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
    (out / "manifest.json").write_text(json.dumps({"build_id": hex(zb.BASE_BUILD_ID)}))
    _pin_cache(monkeypatch, "none")
    result = zb.reproduce_z8ext_base(out)
    assert result.main == out / "main.main"
    assert result.main_sha256 == zb.BASE_MAIN_SHA256
    assert result.build_id == zb.BASE_BUILD_ID


_FAKE_BASE_FILES = {
    "main.main": b"main-bytes",
    "Z_8_0471.bin": b"package-bytes",
    "stage0/stage0.main": b"stage0-bytes",
    "stage1/stage1.main": b"stage1-bytes",
    "stage2/stage2.main": b"stage2-bytes",
}
_FAKE_BUILD_ID = 0x12345678
_FAKE_SYMBOLS = {"runtime": zb.RUNTIME_VA, "wanted": zb.WANTED_VA}


def _zone_json(card_wav_text: str) -> str:
    """只含 card_wav_text 符号的最小 zone.json 回执文本。"""
    return json.dumps(
        {
            "schema": "z8-extended.zone/v1",
            "modules": {"card-wav": {"symbols": {"card_wav_text": card_wav_text}}},
        }
    )


def _fake_build(
    monkeypatch, tmp_path: Path, manifest: str, zone_text: str | None = None
) -> tuple[dict, dict]:
    """让 build_z8ext_base 不构建就走到构建后的核对。

    假的 env.run_tool 按命令行里的 --output-dir 写出五个小文件（_FAKE_BASE_FILES 的副本，测试可以
    先改副本）和 manifest。固定哈希换成这五个文件的哈希，固定 Build ID 换成 _FAKE_BUILD_ID。字体、
    两个编译器和 ld.lld 换成临时文件，仓库和重定位包的核对换成空操作，形态和符号核对换成记录器。
    返回 (文件表, 记录器)。记录器有两个键：shape 是 assert_base_shape 收到的 MAIN，symbols 是
    assert_live_symbols 收到的符号表。
    """
    files = dict(_FAKE_BASE_FILES)
    recorders = {"shape": [], "symbols": []}
    font = tmp_path / "font.ttf"
    font.write_bytes(b"font")
    for name in ("clang-21", "ld.lld"):
        (tmp_path / name).write_bytes(b"")

    def fake_run_tool(cmd, cwd=None, check=True):
        out = Path(cmd[cmd.index("--output-dir") + 1])
        for stage in ("stage0", "stage1", "stage2"):
            (out / stage).mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (out / name).write_bytes(data)
        (out / "manifest.json").write_text(manifest)
        (out / "zone.json").write_text(
            zone_text if zone_text is not None else _zone_json(hex(zb.CARD_WAV_TEXT_VA))
        )
        return subprocess.CompletedProcess(cmd, 0, stdout="built", stderr="")

    monkeypatch.setattr(zb.env, "run_tool", fake_run_tool)
    monkeypatch.setattr(zb.z8ext_nfp, "check_repos", lambda: None)
    monkeypatch.setattr(zb, "_check_ui_repos", lambda: None)
    monkeypatch.setattr(zb.z8ext_nfp, "verify_bundle", lambda bundle_dir=None: {})
    monkeypatch.setattr(zb, "FONT", font)
    monkeypatch.setattr(zb, "FONT_SHA256", hashlib.sha256(b"font").hexdigest())
    monkeypatch.setattr(zb, "LIVE_CLANG", tmp_path / "clang-21")
    monkeypatch.setattr(zb, "MOVIE_CLANG", tmp_path / "clang-21")
    monkeypatch.setattr(zb, "LLVM_BIN", tmp_path)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    monkeypatch.setattr(zb, "BASE_MAIN_SHA256", hashes["main.main"])
    monkeypatch.setattr(zb, "BASE_PACKAGE_SHA256", hashes["Z_8_0471.bin"])
    monkeypatch.setattr(
        zb,
        "BASE_STAGE_SHA256",
        {name: value for name, value in hashes.items() if name.startswith("stage")},
    )
    monkeypatch.setattr(zb, "BASE_BUILD_ID", _FAKE_BUILD_ID)
    monkeypatch.setattr(zb, "assert_base_shape", lambda main: recorders["shape"].append(bytes(main)))
    monkeypatch.setattr(zb, "payload_symbols", lambda elf: dict(_FAKE_SYMBOLS))
    monkeypatch.setattr(zb, "assert_live_symbols", lambda symbols: recorders["symbols"].append(symbols))
    return files, recorders


def test_build_returns_the_result_after_the_post_build_checks(tmp_path, monkeypatch):
    out = (tmp_path / "out").resolve()
    _, seen = _fake_build(monkeypatch, tmp_path, '{"build_id": "0x12345678"}')
    result = zb.build_z8ext_base(out)
    assert result.out_dir == out
    assert result.main == out / "main.main"
    assert result.package == out / "Z_8_0471.bin"
    assert result.manifest == out / "manifest.json"
    assert result.payload_elf == out / "stage1" / "payload.elf"
    assert result.main_sha256 == zb.BASE_MAIN_SHA256
    assert result.package_sha256 == zb.BASE_PACKAGE_SHA256
    assert result.build_id == zb.BASE_BUILD_ID == _FAKE_BUILD_ID
    assert "exit code 0" in (out / "build.log").read_text()
    assert seen["shape"] == [_FAKE_BASE_FILES["main.main"]]
    assert seen["symbols"] == [_FAKE_SYMBOLS]


def test_zone_receipt_drift_from_the_pin_is_rejected(tmp_path, monkeypatch):
    """zone.json 回执里 card_wav_text 偏离 CARD_WAV_TEXT_VA 时，构建与缓存复用都报错。

    底座换提交时特性区符号会平移；没有这道核对时，常量漂移要等到 QEMU 冒烟的
    chain-cardwav-text 门禁才暴露。
    """
    drifted = _zone_json(hex(zb.CARD_WAV_TEXT_VA + 0x12C))
    _fake_build(monkeypatch, tmp_path, '{"build_id": "0x12345678"}', zone_text=drifted)
    with pytest.raises(RuntimeError, match="card_wav_text"):
        zb.build_z8ext_base(tmp_path / "out")

    out = _cache_dir(tmp_path)
    monkeypatch.setattr(
        zb, "build_z8ext_base", lambda out_dir: pytest.fail("a mismatch must not rebuild")
    )
    _pin_cache(monkeypatch, "none")
    (out / "manifest.json").write_text(json.dumps({"build_id": hex(zb.BASE_BUILD_ID)}))
    (out / "zone.json").write_text(drifted)
    with pytest.raises(RuntimeError, match="card_wav_text"):
        zb.reproduce_z8ext_base(out)
    assert (out / "main.main").read_bytes() == b"m"


def test_build_stops_at_a_hash_mismatch_before_the_shape_and_symbol_checks(tmp_path, monkeypatch):
    files, seen = _fake_build(monkeypatch, tmp_path, '{"build_id": "0x12345678"}')
    files["main.main"] = b"other-main"
    with pytest.raises(RuntimeError, match="main.main: hash mismatch"):
        zb.build_z8ext_base(tmp_path / "out")
    assert seen["shape"] == []
    assert seen["symbols"] == []


def test_build_stops_when_the_manifest_has_no_build_id(tmp_path, monkeypatch):
    _, seen = _fake_build(monkeypatch, tmp_path, "not json")
    with pytest.raises(RuntimeError, match=r"manifest\.json: cannot read build_id"):
        zb.build_z8ext_base(tmp_path / "out")
    assert seen["shape"] == []
    assert seen["symbols"] == []


def test_check_ui_repos_rejects_mismatched_commit(tmp_path, monkeypatch):
    fake_ui = tmp_path / "ui"
    fake_z8ui = tmp_path / "Z8UI"
    fake_lvgl = fake_z8ui / "lvgl"
    for d in (fake_ui, fake_z8ui, fake_lvgl):
        d.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        subprocess.run(
            ["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "init"],
            check=True,
        )
    ui_sha = subprocess.check_output(["git", "-C", str(fake_ui), "rev-parse", "HEAD"], text=True).strip()
    z8ui_sha = subprocess.check_output(["git", "-C", str(fake_z8ui), "rev-parse", "HEAD"], text=True).strip()
    lvgl_sha = subprocess.check_output(["git", "-C", str(fake_lvgl), "rev-parse", "HEAD"], text=True).strip()
    monkeypatch.setattr(zb, "Z8EXT_UI_REPO", fake_ui)
    monkeypatch.setattr(zb, "Z8EXT_UI_COMMIT", ui_sha)
    monkeypatch.setattr(zb, "Z8UI_REPO", fake_z8ui)
    monkeypatch.setattr(zb, "Z8UI_COMMIT", z8ui_sha)
    monkeypatch.setattr(zb, "Z8UI_LVGL_REPO", fake_lvgl)
    monkeypatch.setattr(zb, "Z8UI_LVGL_COMMIT", lvgl_sha)
    zb._check_ui_repos()
    monkeypatch.setattr(zb, "Z8UI_COMMIT", "0" * 40)
    with pytest.raises(RuntimeError, match="refs/Z8UI"):
        zb._check_ui_repos()


def test_build_refuses_an_out_dir_under_the_upstream_repo(tmp_path, monkeypatch):
    repo = tmp_path / "refs" / "z8-extended"
    monkeypatch.setattr(zb.z8ext_nfp, "Z8EXT_REPO", repo)
    monkeypatch.setattr(zb, "_preflight", lambda: None)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="never writes under refs/"):
        zb.build_z8ext_base(Path("refs/z8-extended/out"))
    with pytest.raises(RuntimeError, match="never writes under refs/"):
        zb.verify_reproducible(Path("refs/z8-extended/tmp"))
    assert not repo.exists()


def test_reproduce_refuses_a_wrong_build_id_and_a_missing_payload_elf(tmp_path, monkeypatch):
    out = _cache_dir(tmp_path)
    monkeypatch.setattr(zb, "build_z8ext_base", lambda out_dir: pytest.fail("a bad cache must not rebuild"))
    _pin_cache(monkeypatch, "none")
    wrong = hex(zb.BASE_BUILD_ID + 1)
    expected = hex(zb.BASE_BUILD_ID)
    (out / "manifest.json").write_text(json.dumps({"build_id": wrong}))
    with pytest.raises(RuntimeError, match=rf"manifest\.json: build_id is {wrong}, expected {expected}"):
        zb.reproduce_z8ext_base(out)
    (out / "manifest.json").write_text(json.dumps({"build_id": expected}))
    (out / "stage1" / "payload.elf").unlink()
    with pytest.raises(RuntimeError, match=r"payload\.elf: missing"):
        zb.reproduce_z8ext_base(out)
    assert (out / "main.main").read_bytes() == b"m"


@pytest.mark.release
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
