"""z8-qemu 引导冒烟与带卡探针测试：最终变长合成 MAIN 的格式、卡校验与双态门禁。"""

from __future__ import annotations

import errno
import hashlib
import os
import shutil
import struct
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CARDS_DIR = REPO_ROOT / "build" / "cards"

CHAIN_GATES = (
    "spaf-textquery-stub",
    "chain-head",
    "chain-cardwav-stub",
    "chain-spaf-entry",
    "chain-shim",
    "chain-r31-handler",
)


def _sparse_copy_card(src: Path, dst: Path) -> Path:
    """稀疏复制模板虚拟卡到临时路径，禁止就地挂载修改基准卡。"""
    with src.open("rb", buffering=0) as fsrc, dst.open("xb") as fdst:
        size = src.stat().st_size
        fdst.truncate(size)
        if hasattr(os, "SEEK_DATA"):
            pos = 0
            try:
                while pos < size:
                    try:
                        start = os.lseek(fsrc.fileno(), pos, os.SEEK_DATA)
                    except OSError as exc:
                        if exc.errno == errno.ENXIO:
                            return dst
                        raise
                    end = min(size, os.lseek(fsrc.fileno(), start, os.SEEK_HOLE))
                    fsrc.seek(start)
                    fdst.seek(start)
                    left = end - start
                    while left:
                        chunk = fsrc.read(min(left, 1 << 20))
                        if not chunk:
                            raise EOFError(f"short read copying card template: {src}")
                        fdst.write(chunk)
                        left -= len(chunk)
                    pos = end
                return dst
            except OSError as exc:
                if exc.errno not in (errno.EINVAL, errno.ENOTSUP):
                    raise
        fsrc.seek(0)
        fdst.seek(0)
        shutil.copyfileobj(fsrc, fdst, 1 << 20)
    return dst


def _assert_boot_smoke_ok(smoke) -> None:
    res = smoke.result
    checks = res["checks"]
    assert checks, "no checks recorded"
    failed = [c["name"] for c in checks if not c.get("passed")]
    assert failed == [], f"failed checks: {failed}"
    assert len(checks) >= 200, f"check count dropped: {len(checks)} (reference 208)"

    assert res["error"] is None, f"run error: {res['error']}"
    assert res["owned_qemu_stopped"] is True
    assert not res.get("unexpected_native_stop", False)

    assert "panic" not in smoke.stderr.lower()
    for log in smoke.out_dir.glob("ex-usart*-tx.log"):
        assert "panic" not in log.read_text(errors="replace").lower()

    samples = res["native_samples"]
    assert samples, "no native samples recorded"
    last = samples[-1]
    assert last["raw-pipeline-state"]["frames"] >= 8
    assert last["engine1548-scanout-state"]["frames"] >= 8
    assert last["native-mcu-switch-state"]["frames"] > 0
    assert last["powered_down"] is False


@pytest.fixture(scope="module")
def composed_main(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from z8aio.compose import compose

    out_dir = tmp_path_factory.mktemp("aio-smoke")
    return compose(out_dir=out_dir).main


def test_boot_smoke_rejects_missing_or_invalid_card(tmp_path):
    """boot_smoke 与 execution_probe 入口首行拦截非法虚拟卡，且不删已有 out_dir。"""
    from z8aio.smoke import boot_smoke, execution_probe

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("do-not-delete", encoding="utf-8")

    bad_card = tmp_path / "bad.raw"
    bad_card.write_bytes(b"\x00" * 1024)

    bare_exfat = bytearray(1024)
    bare_exfat[3:11] = b"EXFAT   "
    bare_exfat[510:512] = b"\x55\xaa"
    bare_card = tmp_path / "bare-exfat.raw"
    bare_card.write_bytes(bytes(bare_exfat))

    mbr_non_exfat = bytearray(2048)
    struct.pack_into("<I", mbr_non_exfat, 454, 1)
    mbr_non_exfat[510:512] = b"\x55\xaa"
    non_exfat_card = tmp_path / "non-exfat.raw"
    non_exfat_card.write_bytes(bytes(mbr_non_exfat))

    valid_mbr_exfat = bytearray(2048)
    struct.pack_into("<I", valid_mbr_exfat, 454, 1)
    valid_mbr_exfat[510:512] = b"\x55\xaa"
    valid_mbr_exfat[512 + 3 : 512 + 11] = b"EXFAT   "
    comma_card = tmp_path / "a,b.raw"
    comma_card.write_bytes(bytes(valid_mbr_exfat))

    for fn in (boot_smoke, execution_probe):
        for card_path in (
            tmp_path / "missing.raw",
            bad_card,
            bare_card,
            non_exfat_card,
        ):
            with pytest.raises(ValueError, match="exFAT|MBR|LBA|card"):
                fn(dummy_main, existing_out, card=card_path)
            assert marker.is_file()
        with pytest.raises(ValueError, match="comma"):
            fn(dummy_main, existing_out, card=comma_card)
        assert marker.is_file()


def test_read_nf_ctrl_via_qtest_read_bytes():
    """read_nf_ctrl 只通过 qtest guest.read_bytes 读取 24 字节，禁止走 GDB rsp。"""
    from z8aio.smoke import NF_CTRL_MAGIC, NF_CTRL_VA, NF_MOD_ALL, read_nf_ctrl

    payload = struct.pack("<6I", NF_CTRL_MAGIC, 2, 0, 0, NF_MOD_ALL, 1)

    class _FakeGuest:
        def __init__(self, data: bytes):
            self._data = data
            self.calls: list[tuple[int, int]] = []

        def read_bytes(self, addr: int, size: int) -> bytes:
            self.calls.append((addr, size))
            return self._data

        def rsp(self, *args, **kwargs):
            raise AssertionError("read_nf_ctrl must use qtest read_bytes, never gdb rsp")

    g = _FakeGuest(payload)
    ctrl = read_nf_ctrl(g)
    assert g.calls == [(NF_CTRL_VA, 24)]
    assert ctrl == {
        "magic": NF_CTRL_MAGIC,
        "boot_phase": 2,
        "safe_bypass": 0,
        "bypass_reason": 0,
        "enabled_mask": NF_MOD_ALL,
        "active_drive": 1,
    }

    short_guest = _FakeGuest(payload[:20])
    with pytest.raises(RuntimeError, match="24|short|Z8NfControlState"):
        read_nf_ctrl(short_guest)


def test_validate_card_runs_before_tool_checks(tmp_path, monkeypatch):
    """_validate_card 必须在工具存在性检查与 shutil.rmtree(out_dir) 之前执行。"""
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "VENV_PY", tmp_path / "no-python")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    for fn in (smoke_mod.boot_smoke, smoke_mod.execution_probe):
        with pytest.raises(ValueError, match="card"):
            fn(dummy_main, existing_out, card=tmp_path / "missing.raw")
        assert marker.is_file()


def _load_build_r31_card():
    import importlib.util

    script = REPO_ROOT / "tools-src" / "exfat-inject" / "build_r31_card.py"
    spec = importlib.util.spec_from_file_location("build_r31_card_mod", script)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_minimal_exfat_card(path: Path) -> Path:
    """构造最小合规 MBR+exFAT 虚拟卡（512 B 扇区/簇，16 簇）供单测快速验证。"""
    ss = 512
    start_lba = 1
    part = start_lba * ss
    heap = 2
    cluster_count = 16
    root = 3
    img = bytearray(part + (heap + cluster_count) * ss)
    # MBR
    struct.pack_into("<II", img, 0x1C6, start_lba, heap + cluster_count)
    img[510:512] = b"\x55\xaa"
    # VBR
    img[part + 3 : part + 11] = b"EXFAT   "
    struct.pack_into("<IIIII", img, part + 80, 1, 1, heap, cluster_count, root)
    img[part + 108] = 9  # 512 B/sector
    img[part + 109] = 0  # 1 sector/cluster
    # 分配位图（簇 2）：标记簇 2（位图）和簇 3（根目录）已占用
    bm_off = part + heap * ss
    img[bm_off] = 0x03
    # 根目录（簇 3）：0x81 分配位图目录项
    root_off = part + (heap + (root - 2)) * ss
    img[root_off] = 0x81
    struct.pack_into("<IQ", img, root_off + 20, 2, 2)
    path.write_bytes(bytes(img))
    return path


def test_execution_probe_rejects_expect_active_without_card(tmp_path, monkeypatch):
    """card=None 且显式传 expect_active 时，execution_probe 必须立即抛 ValueError。"""
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "VENV_PY", tmp_path / "no-python")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")
    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    for expect in (True, False):
        with pytest.raises(ValueError, match="expect_active"):
            smoke_mod.execution_probe(
                dummy_main, existing_out, card=None, expect_active=expect
            )
        assert marker.is_file()


def test_build_r31_card_zero_byte_entry_and_directory_size():
    """build_r31_card 对 0 字节文件置 cluster=0、flags=0x01 并拒绝非法 flags，对目录置簇全长。"""
    mod = _load_build_r31_card()

    # 0 字节文件必须忽略非零簇参并强制 cluster=0, flags=0x01
    es_zero = mod._exfat_entry_set("EMPTY.TXT", 0x20, 99, 0)
    assert es_zero[0] == 0x85
    assert es_zero[32] == 0xC0
    assert es_zero[33] == 0x01
    assert struct.unpack_from("<Q", es_zero, 40)[0] == 0
    assert struct.unpack_from("<I", es_zero, 52)[0] == 0
    assert struct.unpack_from("<Q", es_zero, 56)[0] == 0

    # 显式传入 flags=0x01 合法；传入 0x03 等非法标志必须抛 ValueError
    assert mod._exfat_entry_set("EMPTY.TXT", 0x20, 0, 0, flags=0x01)[33] == 0x01
    with pytest.raises(ValueError, match="flags=0x01"):
        mod._exfat_entry_set("EMPTY.TXT", 0x20, 0, 0, flags=0x03)

    # 目录条目必须写整簇长度与 flags=0x03
    es_dir = mod._exfat_entry_set("FENESTRA", 0x10, 10, 131072)
    assert es_dir[33] == 0x03
    assert struct.unpack_from("<Q", es_dir, 40)[0] == 131072
    assert struct.unpack_from("<I", es_dir, 52)[0] == 10
    assert struct.unpack_from("<Q", es_dir, 56)[0] == 131072


def test_build_r31_card_sparse_copy_rejects_same_file(tmp_path):
    """sparse_copy_card 源与目标指向同一文件时必须先抛 ValueError，不得删掉模板卡。"""
    mod = _load_build_r31_card()

    tpl = tmp_path / "template.raw"
    payload = b"template-card-bytes"
    tpl.write_bytes(payload)

    with pytest.raises(ValueError, match="itself"):
        mod.sparse_copy_card(tpl, tpl)
    assert tpl.is_file() and tpl.read_bytes() == payload

    link = tmp_path / "alias.raw"
    try:
        link.symlink_to(tpl)
    except OSError as exc:
        # 只在 Windows 缺少符号链接权限（WinError 1314）时跳过，其余 OSError 原样抛出
        if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
            pytest.skip(f"Windows 符号链接测试需要开发者模式或管理员权限：{exc}")
        raise
    with pytest.raises(ValueError, match="itself"):
        mod.sparse_copy_card(tpl, link)
    assert tpl.is_file() and tpl.read_bytes() == payload


def test_build_r31_card_write_children_rejects_case_collision(tmp_path):
    """同批次目录项出现大小写碰撞（如 foo.txt 与 FOO.TXT）必须抛 ValueError。"""
    mod = _load_build_r31_card()

    card1 = _make_minimal_exfat_card(tmp_path / "dup-file.raw")
    with pytest.raises(ValueError, match="duplicate"):
        mod.exfat_put_tree(card1, "FENESTRA", {"foo.txt": b"1", "FOO.TXT": b"2"})

    card2 = _make_minimal_exfat_card(tmp_path / "dup-mixed.raw")
    with pytest.raises(ValueError, match="cannot merge|duplicate"):
        mod.exfat_put_tree(card2, "FENESTRA", {"sub": b"1", "SUB": {"a.bin": b"2"}})


def test_build_r31_card_write_children_rejects_same_batch_dir_case_collision(tmp_path):
    """同批次两个目录名只差大小写（sub 与 SUB）必须抛 ValueError，不得静默合并。

    合并到盘上已有的目录（例如 CUSTOM_SOUND）仍然允许，那是另一次调用，
    不算同批次重复。
    """
    mod = _load_build_r31_card()

    card = _make_minimal_exfat_card(tmp_path / "dup-dir.raw")
    with pytest.raises(ValueError, match="duplicate"):
        mod.exfat_put_tree(
            card, "FENESTRA", {"sub": {"a.bin": b"1"}, "SUB": {"b.bin": b"2"}}
        )

    merge_card = _make_minimal_exfat_card(tmp_path / "merge-dir.raw")
    mod.exfat_put_tree(merge_card, "CUSTOM_SOUND", {"a.wav": b"1"})
    mod.exfat_put_tree(merge_card, "custom_sound", {"b.wav": b"2"})
    # summary 记的是字节数：第三次调用只写入 c.wav（3 字节），前两次的文件不在其中
    info = mod.exfat_put_tree(merge_card, "CUSTOM_SOUND", {"c.wav": b"333"})
    assert info["files"] == {"CUSTOM_SOUND/c.wav": 3}
    with merge_card.open("rb") as fh:
        fh.seek(info["cluster_offset"])
        entries, _ = mod._scan_dir_entries(fh.read(info["cluster_size"]))
    assert sorted(entries) == ["A.WAV", "B.WAV", "C.WAV"]


def test_build_r31_card_verify_fsck_falls_back_without_seek_data(tmp_path, monkeypatch):
    """os.SEEK_DATA 不受支持（ENOTSUP）时，verify_card_fsck 必须回落整分区读取。"""
    import subprocess

    mod = _load_build_r31_card()
    card = _make_minimal_exfat_card(tmp_path / "fallback.raw")
    expected_part = card.read_bytes()[512:]
    captured = {}

    def fake_lseek(_fd, _offset, _whence):
        raise OSError(errno.ENOTSUP, "SEEK_DATA unsupported")

    def fake_run(cmd, **_kwargs):
        captured["part_bytes"] = Path(cmd[-1]).read_bytes()
        return subprocess.CompletedProcess(cmd, 0, stdout="fsck ok\n", stderr="")

    monkeypatch.setattr(mod.os, "lseek", fake_lseek)
    monkeypatch.setattr(mod, "_find_fsck_exfat", lambda: "/usr/sbin/fsck.exfat")
    monkeypatch.setattr(mod.subprocess, "run", fake_run)

    out = mod.verify_card_fsck(card)
    assert out == "fsck ok"
    assert captured["part_bytes"] == expected_part


@pytest.mark.slow
def test_boot_smoke_final_package(composed_main, tmp_path):
    """V1 无卡安全旁路引导冒烟：检查全过（≥200，参照 208）、零 panic、干净退出、拍摄就绪。"""
    from z8aio.smoke import boot_smoke

    smoke = boot_smoke(composed_main, out_dir=tmp_path / "smoke-v1", seconds=120)
    _assert_boot_smoke_ok(smoke)


@pytest.mark.slow
def test_execution_probe_chain_sites(composed_main, tmp_path):
    """V2 无卡安全旁路执行证据门禁：链上六级含 chain-r31-handler 在整机流中真实执行。"""
    from z8aio.smoke import EVENT_DRIVEN, execution_probe

    result = execution_probe(composed_main, out_dir=tmp_path / "probe-v2")
    for name in CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EVENT_DRIVEN


@pytest.mark.slow
def test_boot_smoke_and_probe_with_empty_fenestra_card(composed_main, tmp_path):
    """V3 带空 FENESTRA/ 虚拟卡激活态：引导冒烟全过 + 六级链全命中 + Z8NfControlState 激活态。"""
    from z8aio.smoke import (
        EVENT_DRIVEN,
        NF_CTRL_MAGIC,
        NF_MOD_ALL,
        boot_smoke,
        execution_probe,
    )

    tpl = CARDS_DIR / "fen-empty-r31.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_smoke = _sparse_copy_card(tpl, tmp_path / "v3-smoke.raw")
    card_probe = _sparse_copy_card(tpl, tmp_path / "v3-probe.raw")

    smoke = boot_smoke(
        composed_main, out_dir=tmp_path / "smoke-v3", seconds=120, card=card_smoke
    )
    _assert_boot_smoke_ok(smoke)

    result = execution_probe(
        composed_main, out_dir=tmp_path / "probe-v3", card=card_probe
    )
    for name in CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["enabled_mask"] == NF_MOD_ALL


@pytest.mark.slow
def test_execution_probe_with_safe_flag_enters_bypass(composed_main, tmp_path):
    """V3b 带 FENESTRA/SAFE.FLAG 虚拟卡负向安全旁路：六级链全命中且 r31 进入旁路态。"""
    from z8aio.smoke import EVENT_DRIVEN, NF_CTRL_MAGIC, execution_probe

    tpl = CARDS_DIR / "fen-safe-r31.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_probe = _sparse_copy_card(tpl, tmp_path / "v3b-probe.raw")

    result = execution_probe(
        composed_main, out_dir=tmp_path / "probe-v3b", card=card_probe
    )
    for name in CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 3
    assert nf["safe_bypass"] == 1
    assert nf["enabled_mask"] == 0


@pytest.mark.slow
def test_execution_probe_with_legacy_r17_card_activates(composed_main, tmp_path):
    """V3c 含 r17 老文件与既有 *.CFG（无 SAFE.FLAG）老卡兼容：六级链全命中且 r31 正常激活。"""
    from z8aio.smoke import EVENT_DRIVEN, NF_CTRL_MAGIC, NF_MOD_ALL, execution_probe

    tpl = CARDS_DIR / "fen-legacy-r17.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_probe = _sparse_copy_card(tpl, tmp_path / "v3c-probe.raw")

    result = execution_probe(
        composed_main, out_dir=tmp_path / "probe-v3c", card=card_probe
    )
    for name in CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["enabled_mask"] == NF_MOD_ALL


def _sha256_file(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def test_menu_walk_smoke_rejects_invalid_card_and_buttons(tmp_path, monkeypatch):
    """menu_walk_smoke 入口先校验虚拟卡与按键序列，早于工具检查且不删已有 out_dir。"""
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "VENV_PY", tmp_path / "no-python")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")

    assert smoke_mod.V5_MENU_SEQUENCE == (
        "menu",
        "left",
        "down",
        "down",
        "down",
        "down",
        "ok",
        "ok",
        "ok",
        "left",
        "down",
        "ok",
    )

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("do-not-delete", encoding="utf-8")

    # 非法卡：缺失、无 MBR、裸 exFAT、非 exFAT 分区、路径含逗号
    bad_card = tmp_path / "bad.raw"
    bad_card.write_bytes(b"\x00" * 1024)

    bare_exfat = bytearray(1024)
    bare_exfat[3:11] = b"EXFAT   "
    bare_exfat[510:512] = b"\x55\xaa"
    bare_card = tmp_path / "bare-exfat.raw"
    bare_card.write_bytes(bytes(bare_exfat))

    valid_card = _make_minimal_exfat_card(tmp_path / "valid.raw")
    comma_card = _make_minimal_exfat_card(tmp_path / "a,b.raw")

    for card_path in (tmp_path / "missing.raw", bad_card, bare_card):
        with pytest.raises(ValueError, match="exFAT|MBR|LBA|card"):
            smoke_mod.menu_walk_smoke(dummy_main, existing_out, card=card_path)
        assert marker.is_file()

    with pytest.raises(ValueError, match="comma"):
        smoke_mod.menu_walk_smoke(dummy_main, existing_out, card=comma_card)
    assert marker.is_file()

    # 非法按键序列：空序列、裸字符串、未知按键、非回放模式不可用按键、非字符串元素
    for bad_buttons in (
        (),
        [],
        "menu",
        ("menu", "unknown_key"),
        ("play",),
        ("menu", 123),
    ):
        with pytest.raises(ValueError, match="button"):
            smoke_mod.menu_walk_smoke(
                dummy_main, existing_out, card=valid_card, buttons=bad_buttons
            )
        assert marker.is_file()

    # 非法时长同样早于工具检查与清理 out_dir
    for bad_seconds in (0, -5, 3601, True):
        with pytest.raises(ValueError, match="seconds"):
            smoke_mod.menu_walk_smoke(
                dummy_main, existing_out, card=valid_card, seconds=bad_seconds
            )
        assert marker.is_file()


def test_smoke_rejects_missing_main_or_comma_out_dir_before_rmtree(tmp_path, monkeypatch):
    """boot_smoke 与 menu_walk_smoke 在删除 out_dir 之前校验 main 与 out_dir。

    main 缺失或 out_dir 路径含逗号时必须抛 ValueError，已有 out_dir 里的文件不得被删。
    """
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "VENV_PY", tmp_path / "no-python")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    missing_main = tmp_path / "missing.main"
    valid_card = _make_minimal_exfat_card(tmp_path / "valid.raw")

    def _existing_out(name: str) -> tuple[Path, Path]:
        out = tmp_path / name
        out.mkdir()
        marker = out / "keep.txt"
        marker.write_text("do-not-delete", encoding="utf-8")
        return out, marker

    cases = (
        ("boot_smoke", smoke_mod.boot_smoke, {}),
        ("menu_walk_smoke", smoke_mod.menu_walk_smoke, {"card": valid_card}),
    )
    for label, fn, kwargs in cases:
        existing_out, marker = _existing_out(f"{label}-missing-main")
        with pytest.raises(ValueError, match="main image"):
            fn(missing_main, existing_out, **kwargs)
        assert marker.is_file(), f"{label}: missing main wiped existing out_dir"

        comma_out, marker = _existing_out(f"{label},comma")
        with pytest.raises(ValueError, match="out_dir.*comma"):
            fn(dummy_main, comma_out, **kwargs)
        assert marker.is_file(), f"{label}: comma out_dir wiped existing out_dir"


@pytest.mark.slow
def test_v5_extensions_menu_walk(tmp_path, composed_main):
    """V5 12 步固定按键巡检：进入 Z8 Extensions -> Live Photo -> FilmSim/HDF，零卡死零 panic。"""
    from z8aio.smoke import V5_MENU_SEQUENCE, menu_walk_smoke

    tpl = CARDS_DIR / "v5-lut-r31.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    tpl_sha_before = _sha256_file(tpl)

    card_copy = _sparse_copy_card(tpl, tmp_path / "v5-walk.raw")
    smoke = menu_walk_smoke(
        composed_main,
        tmp_path / "v5-walk-out",
        card=card_copy,
        seconds=300,
    )

    _assert_boot_smoke_ok(smoke)
    assert "z8_unknown" not in smoke.stderr.lower()
    assert "panic" not in smoke.stderr.lower()
    events = smoke.result.get("native_interactive_inputs", [])
    assert len(events) == len(V5_MENU_SEQUENCE) == 12
    assert all(e.get("kind") == "button" for e in events)
    assert (smoke.out_dir / "final.png").is_file()

    # 基准模板卡必须保持逐字节不变
    assert _sha256_file(tpl) == tpl_sha_before
