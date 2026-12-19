"""Fast unit tests for framework.validation.qemu_runner (zero real QEMU boots)."""

from __future__ import annotations

import ast
import errno
import hashlib
import json
import os
import struct
import subprocess
import sys
import types
from pathlib import Path
from typing import Any, Self

import pytest

from framework.core.artifacts import EvidenceStatus
from framework.validation import qemu_runner as qr
from framework.validation.models import ValidationLevel, ValidationStatus


def _make_minimal_exfat_card(path: Path) -> Path:
    """Create a minimal valid MBR+exFAT virtual card image (512 B sectors, 16 clusters)."""
    ss = 512
    start_lba = 1
    part = start_lba * ss
    heap = 2
    cluster_count = 16
    root = 3
    img = bytearray(part + (heap + cluster_count) * ss)
    # MBR
    img[0x1C2] = 0x07
    struct.pack_into("<II", img, 0x1C6, start_lba, heap + cluster_count)
    img[510:512] = b"\x55\xaa"
    # VBR
    img[part + 3 : part + 11] = b"EXFAT   "
    struct.pack_into("<IIIII", img, part + 80, 1, 1, heap, cluster_count, root)
    img[part + 108] = 9  # 512 B/sector
    img[part + 109] = 0  # 1 sector/cluster
    img[part + 510 : part + 512] = b"\x55\xaa"
    # FAT
    fat_off = part + ss
    struct.pack_into("<4I", img, fat_off, 0xFFFFFFF8, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
    # Allocation bitmap (cluster 2)
    bm_off = part + heap * ss
    img[bm_off] = 0x03
    # Root directory (cluster 3)
    root_off = part + (heap + (root - 2)) * ss
    img[root_off] = 0x81
    struct.pack_into("<IQ", img, root_off + 20, 2, 2)
    path.write_bytes(bytes(img))
    return path


def _make_nf_ctrl_bytes(
    *,
    magic: int = qr.NF_CTRL_MAGIC,
    boot_phase: int = 2,
    safe_bypass: int = 0,
    bypass_reason: int = qr.NF_BYPASS_NONE,
    enabled_mask: int = qr.NF_MOD_ALL,
    active_drive: int = 1,
    c64_status: int = 0,
    boot_cfg_loaded: int = 0,
) -> bytes:
    buf = bytearray(qr.NF_CTRL_SIZE)
    struct.pack_into(
        "<6I",
        buf,
        0,
        magic,
        boot_phase,
        safe_bypass,
        bypass_reason,
        enabled_mask,
        active_drive,
    )
    struct.pack_into("<I", buf, 0x2C, c64_status)
    struct.pack_into("<I", buf, 0x4C, boot_cfg_loaded)
    return bytes(buf)


def _make_passing_result_json(
    *,
    check_count: int = 208,
    failed_check: bool = False,
    error: Any = None,
    owned_qemu_stopped: bool = True,
    unexpected_native_stop: bool = False,
    native_powered_down: bool = False,
    raw_frames: int = 12,
    scanout_frames: int = 14,
    switch_frames: int = 4,
    sample_powered_down: bool = False,
) -> dict[str, Any]:
    checks = [{"name": f"c{i}", "passed": True} for i in range(check_count)]
    if failed_check and checks:
        checks[0]["passed"] = False
    return {
        "checks": checks,
        "error": error,
        "owned_qemu_stopped": owned_qemu_stopped,
        "unexpected_native_stop": unexpected_native_stop,
        "native_powered_down": native_powered_down,
        "native_samples": [
            {
                "raw-pipeline-state": {"frames": raw_frames},
                "engine1548-scanout-state": {"frames": scanout_frames},
                "native-mcu-switch-state": {"frames": switch_frames},
                "powered_down": sample_powered_down,
            }
        ],
    }


def _make_boot_config(tmp_path: Path) -> qr.QemuSmokeConfig:
    z8q = tmp_path / "z8-qemu"
    tools = z8q / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    files = {
        "venv_py": z8q / ".local" / "venv" / "bin" / "python",
        "run_native": tools / "run_native.py",
        "qemu_bin": z8q / ".local" / "build" / "qemu-system-aarch64",
        "ex_bi": z8q / ".local" / "firmware" / "EX.bi",
        "sensor_raw": z8q / ".local" / "sensor-14bit.raw",
    }
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"stub")
    return qr.QemuSmokeConfig(repo_root=tmp_path)


def _install_fake_guest_modules(
    monkeypatch: pytest.MonkeyPatch,
    *,
    stream_behavior,
    nf_ctrl_reads: list[bytes] | None = None,
    stderr_content: str = "",
    usart_content: str = "",
) -> dict[str, int]:
    state = {"stream_calls": 0, "cont_calls": 0, "read_idx": 0}

    class _FakeQmp:
        def __init__(self) -> None:
            self.current_pc = 0xDEADBEEF

        def command(self, name: str, **_kwargs: Any) -> dict[str, Any]:
            if name == "cont":
                state["cont_calls"] += 1
            return {}

        def hmp(self, _cmd: str, cpu: int) -> str:
            pc = self.current_pc if cpu == 0 else 0x40000000
            return f"PC={pc:016x} SP=00000000"

    class _FakeGuest:
        def __init__(self, _main: Path, _qemu: Path, _sensor: Path, out: Path) -> None:
            self.command = ["qemu", "-M", "nikon-z8-lab,foo=bar"]
            self.qmp = _FakeQmp()
            self.out = Path(out)
            self.rsp_cmds: list[str] = []

        def __enter__(self) -> Self:
            self.out.mkdir(parents=True, exist_ok=True)
            if stderr_content:
                (self.out / "stderr.log").write_text(stderr_content, encoding="utf-8")
            if usart_content:
                (self.out / "ex-usart0-tx.log").write_text(usart_content, encoding="utf-8")
            return self

        def __exit__(self, *_args: object) -> bool:
            return False

        def rsp(self, cmd: str) -> str:
            self.rsp_cmds.append(cmd)
            return "OK"

        def read_bytes(self, addr: int, size: int) -> bytes:
            assert addr == qr.NF_CTRL_VA
            assert size == qr.NF_CTRL_SIZE
            assert nf_ctrl_reads is not None
            idx = min(state["read_idx"], len(nf_ctrl_reads) - 1)
            state["read_idx"] += 1
            return nf_ctrl_reads[idx]

    fake_full_guest = types.ModuleType("full_guest")
    fake_full_guest.Guest = _FakeGuest  # type: ignore[attr-defined]
    fake_full_guest.MAIN_SHA = ""  # type: ignore[attr-defined]
    fake_rom = types.ModuleType("rom_inputs")
    fake_rom.attach = lambda _g: None  # type: ignore[attr-defined]
    fake_vcard = types.ModuleType("virtual_card")
    fake_vcard.attach = lambda _g, _c, **_kw: None  # type: ignore[attr-defined]
    fake_boot = types.ModuleType("boot_z8")
    fake_boot.boot = lambda _g: None  # type: ignore[attr-defined]
    fake_stream = types.ModuleType("stream")

    def _fake_stream_run(g: _FakeGuest, _secs: int, _ctrl: Any) -> None:
        state["stream_calls"] += 1
        stream_behavior(g, state)

    fake_stream.run = _fake_stream_run  # type: ignore[attr-defined]

    for name, mod in (
        ("full_guest", fake_full_guest),
        ("rom_inputs", fake_rom),
        ("virtual_card", fake_vcard),
        ("boot_z8", fake_boot),
        ("stream", fake_stream),
    ):
        monkeypatch.setitem(sys.modules, name, mod)
    return state


def test_qemu_runner_has_zero_z8aio_imports() -> None:
    source = Path(qr.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("z8aio"), alias.name
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            assert not node.module.startswith("z8aio"), node.module


@pytest.mark.parametrize("bad_seconds", [True, False, 0, -1, -50, 3601, 10000, 1.5, "60"])
def test_validate_seconds_rejects_invalid_values(bad_seconds: Any) -> None:
    with pytest.raises(ValueError, match="seconds"):
        qr.validate_seconds(bad_seconds)


def test_validate_seconds_accepts_bounds() -> None:
    qr.validate_seconds(1)
    qr.validate_seconds(120)
    qr.validate_seconds(3600)


def test_validate_card_rejections_and_valid_acceptance(tmp_path: Path) -> None:
    good = _make_minimal_exfat_card(tmp_path / "good.raw")
    assert qr.validate_card(good) == good.resolve()
    base = bytearray(good.read_bytes())

    # Comma in resolved path
    comma_card = _make_minimal_exfat_card(tmp_path / "a,b.raw")
    with pytest.raises(ValueError, match="comma"):
        qr.validate_card(comma_card)

    # Missing file
    with pytest.raises(ValueError, match="does not exist"):
        qr.validate_card(tmp_path / "missing.raw")

    # Missing MBR 0x55AA signature
    no_mbr = tmp_path / "no-mbr.raw"
    no_mbr.write_bytes(b"\x00" * 1024)
    with pytest.raises(ValueError, match="MBR 0x55AA"):
        qr.validate_card(no_mbr)

    # Bare exFAT without MBR (start LBA == 0)
    bare_exfat = bytearray(1024)
    bare_exfat[3:11] = b"EXFAT   "
    bare_exfat[510:512] = b"\x55\xaa"
    bare_card = tmp_path / "bare-exfat.raw"
    bare_card.write_bytes(bytes(bare_exfat))
    with pytest.raises(ValueError, match="0x07|LBA|MBR"):
        qr.validate_card(bare_card)

    # Valid MBR signature + type 0x07 but start_lba == 0
    zero_lba = bytearray(base)
    struct.pack_into("<I", zero_lba, 454, 0)
    zero_lba_path = tmp_path / "zero-lba.raw"
    zero_lba_path.write_bytes(bytes(zero_lba))
    with pytest.raises(ValueError, match="LBA"):
        qr.validate_card(zero_lba_path)

    # Wrong partition type
    bad_type = bytearray(base)
    bad_type[0x1C2] = 0x0B
    bad_type_path = tmp_path / "bad-type.raw"
    bad_type_path.write_bytes(bytes(bad_type))
    with pytest.raises(ValueError, match="0x07"):
        qr.validate_card(bad_type_path)

    # Zero sector count
    zero_secs = bytearray(base)
    struct.pack_into("<I", zero_secs, 458, 0)
    zero_secs_path = tmp_path / "zero-secs.raw"
    zero_secs_path.write_bytes(bytes(zero_secs))
    with pytest.raises(ValueError, match="sector count"):
        qr.validate_card(zero_secs_path)

    # Partition past EOF
    trunc = bytearray(base)
    struct.pack_into("<I", trunc, 458, 999)
    trunc_path = tmp_path / "truncated.raw"
    trunc_path.write_bytes(bytes(trunc))
    with pytest.raises(ValueError, match="exceeds file size"):
        qr.validate_card(trunc_path)

    # Non-exFAT VBR signature
    non_exfat = bytearray(base)
    non_exfat[512 + 3 : 512 + 11] = b"FAT32   "
    non_exfat_path = tmp_path / "non-exfat.raw"
    non_exfat_path.write_bytes(bytes(non_exfat))
    with pytest.raises(ValueError, match="not exFAT"):
        qr.validate_card(non_exfat_path)

    # Missing VBR 0x55AA signature
    no_vbr_sig = bytearray(base)
    no_vbr_sig[512 + 510 : 512 + 512] = b"\x00\x00"
    no_vbr_sig_path = tmp_path / "no-vbr-sig.raw"
    no_vbr_sig_path.write_bytes(bytes(no_vbr_sig))
    with pytest.raises(ValueError, match="not exFAT"):
        qr.validate_card(no_vbr_sig_path)


def test_card_and_path_guards_run_before_tool_checks_and_rmtree(tmp_path: Path) -> None:
    empty_cfg = qr.QemuSmokeConfig(repo_root=tmp_path / "missing-repo")
    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("do-not-delete", encoding="utf-8")

    missing_main = tmp_path / "missing.main"
    comma_main = tmp_path / "a,b.main"
    comma_main.write_bytes(b"\x00")
    comma_out = tmp_path / "out,comma"
    comma_out.mkdir()
    comma_marker = comma_out / "keep.txt"
    comma_marker.write_text("keep", encoding="utf-8")

    for fn in (qr.boot_smoke, qr.execution_probe):
        with pytest.raises(ValueError, match="card"):
            fn(dummy_main, existing_out, card=tmp_path / "missing.raw", config=empty_cfg)
        assert marker.is_file()

        with pytest.raises(ValueError, match="seconds"):
            fn(dummy_main, existing_out, seconds=True, config=empty_cfg)
        assert marker.is_file()

        with pytest.raises(ValueError, match="main image"):
            fn(missing_main, existing_out, config=empty_cfg)
        assert marker.is_file()

        with pytest.raises(ValueError, match="comma"):
            fn(comma_main, existing_out, config=empty_cfg)
        assert marker.is_file()

        with pytest.raises(ValueError, match="comma"):
            fn(dummy_main, comma_out, config=empty_cfg)
        assert comma_marker.is_file()


def test_sparse_copy_card_preserves_source_and_safety_checks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tpl = _make_minimal_exfat_card(tmp_path / "template.raw")
    original = tpl.read_bytes()
    orig_sha = hashlib.sha256(original).hexdigest()

    dst = qr.sparse_copy_card(tpl, tmp_path / "nested" / "copy.raw")
    assert dst.read_bytes() == original
    # Mutate copy and verify template is untouched.
    with dst.open("r+b") as fh:
        fh.seek(0)
        fh.write(b"\xff" * 16)
    assert hashlib.sha256(tpl.read_bytes()).hexdigest() == orig_sha

    # Fallback when SEEK_DATA raises ENOTSUP
    def _enotsup(_fd: int, _pos: int, _whence: int) -> int:
        raise OSError(errno.ENOTSUP, "unsupported")

    with monkeypatch.context() as mp:
        mp.setattr(qr.os, "lseek", _enotsup)
        dst_fb = qr.sparse_copy_card(tpl, tmp_path / "copy-fallback.raw")
    assert dst_fb.read_bytes() == original

    # Reject copying onto itself, directory, FIFO, and symlink to source
    with pytest.raises(ValueError, match="itself"):
        qr.sparse_copy_card(tpl, tpl)
    assert tpl.read_bytes() == original

    out_dir = tmp_path / "existing-dir"
    out_dir.mkdir()
    with pytest.raises(ValueError, match="non-regular"):
        qr.sparse_copy_card(tpl, out_dir)

    fifo = tmp_path / "target.fifo"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="non-regular"):
        qr.sparse_copy_card(tpl, fifo)

    link = tmp_path / "alias.raw"
    link.symlink_to(tpl)
    with pytest.raises(ValueError, match="itself"):
        qr.sparse_copy_card(tpl, link)
    assert tpl.read_bytes() == original

    # Overwriting dangling symlink succeeds
    dangling = tmp_path / "dangling.raw"
    dangling.symlink_to(tmp_path / "nonexistent-target.raw")
    qr.sparse_copy_card(tpl, dangling, overwrite=True)
    assert not dangling.is_symlink()
    assert dangling.read_bytes() == original

    # Missing source raises FileNotFoundError
    with pytest.raises(FileNotFoundError, match="missing template card"):
        qr.sparse_copy_card(tmp_path / "no-such.raw", tmp_path / "out.raw")


def test_read_nf_ctrl_decoding_bypass_codes_and_rejections() -> None:
    class _FakeGuest:
        def __init__(self, data: bytes) -> None:
            self._data = data
            self.calls: list[tuple[int, int]] = []

        def read_bytes(self, addr: int, size: int) -> bytes:
            self.calls.append((addr, size))
            return self._data

        def rsp(self, *_args: Any, **_kwargs: Any) -> str:
            raise AssertionError("read_nf_ctrl must use qtest read_bytes, never gdb rsp")

    for bypass_code, boot_phase, safe_bypass, enabled_mask, active_drive in (
        (qr.NF_BYPASS_NONE, 2, 0, qr.NF_MOD_ALL, 1),
        (qr.NF_BYPASS_NO_CARD, 3, 1, 0, 0),
        (qr.NF_BYPASS_SAFE_FLAG, 3, 1, 0, 0),
    ):
        payload = _make_nf_ctrl_bytes(
            magic=qr.NF_CTRL_MAGIC,
            boot_phase=boot_phase,
            safe_bypass=safe_bypass,
            bypass_reason=bypass_code,
            enabled_mask=enabled_mask,
            active_drive=active_drive,
            c64_status=2,
            boot_cfg_loaded=0x07,
        )
        guest = _FakeGuest(payload)
        ctrl = qr.read_nf_ctrl(guest)
        assert guest.calls == [(qr.NF_CTRL_VA, qr.NF_CTRL_SIZE)]
        assert ctrl == {
            "magic": qr.NF_CTRL_MAGIC,
            "boot_phase": boot_phase,
            "safe_bypass": safe_bypass,
            "bypass_reason": bypass_code,
            "enabled_mask": enabled_mask,
            "active_drive": active_drive,
            "c64_status": 2,
            "boot_cfg_loaded": 0x07,
        }

    # Invalid magic rejected by default
    bad_magic = _make_nf_ctrl_bytes(magic=0xDEADBEEF)
    with pytest.raises(RuntimeError, match="magic mismatch"):
        qr.read_nf_ctrl(_FakeGuest(bad_magic))
    # Explicit validate_magic=False allows polling uninitialized memory
    assert qr.read_nf_ctrl(_FakeGuest(bad_magic), validate_magic=False)["magic"] == 0xDEADBEEF

    # Short buffer rejected
    with pytest.raises(RuntimeError, match="112|short|Z8NfControlState"):
        qr.read_nf_ctrl(_FakeGuest(bad_magic[:24]))


def test_boot_smoke_gates_and_non_ui_invocation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cfg = _make_boot_config(tmp_path / "repo")
    main_path = tmp_path / "main.main"
    main_path.write_bytes(b"\x01\x02\x03\x04")
    captured: dict[str, Any] = {}

    def _run_case(
        case_name: str,
        *,
        returncode: int = 0,
        result_payload: dict[str, Any] | None = None,
        stderr_log: str = "",
        usart_log: str = "",
        timeout: bool = False,
        proc_stderr: str = "",
    ) -> qr.QemuProbeResult:
        out_dir = tmp_path / case_name

        def _fake_run(cmd, cwd=None, env=None, **_kwargs):
            captured["cmd"] = list(cmd)
            captured["cwd"] = cwd
            captured["env"] = dict(env or {})
            if timeout:
                raise subprocess.TimeoutExpired(cmd, 420, stderr="timeout stderr")
            out_dir.mkdir(parents=True, exist_ok=True)
            if result_payload is not None:
                (out_dir / "result.json").write_text(
                    json.dumps(result_payload), encoding="utf-8"
                )
            (out_dir / "stderr.log").write_text(stderr_log, encoding="utf-8")
            if usart_log:
                (out_dir / "ex-usart0-tx.log").write_text(usart_log, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, returncode, stdout="", stderr=proc_stderr)

        monkeypatch.setattr(qr.subprocess, "run", _fake_run)
        return qr.boot_smoke(main_path, out_dir, seconds=60, config=cfg)

    # Passing case (>=200 checks, shooting ready, zero UI args, -B & PYTHONDONTWRITEBYTECODE=1)
    ok = _run_case("ok", result_payload=_make_passing_result_json(check_count=208))
    assert ok.status == EvidenceStatus.VERIFIED
    assert ok.passed is True
    assert ok.details["check_count"] == 208
    assert "-B" in captured["cmd"]
    assert "--port" not in captured["cmd"]
    assert "--native-controls" not in captured["cmd"]
    assert captured["env"]["PYTHONDONTWRITEBYTECODE"] == "1"
    v_ok = ok.to_validation_result(profile_id="nikon-z8-c3.11-fenestra-r32")
    assert v_ok.level == ValidationLevel.V3
    assert v_ok.status == ValidationStatus.PASS

    # Failing gates
    fail_cases = (
        ("panic", {"result_payload": _make_passing_result_json(), "stderr_log": "kernel PANIC\n"}, "panic"),
        ("unknown", {"result_payload": _make_passing_result_json(), "stderr_log": "Z8_UNKNOWN\n"}, "Z8_UNKNOWN"),
        ("usart-panic", {"result_payload": _make_passing_result_json(), "usart_log": "EX panic\n"}, "ex-usart0-tx.log"),
        ("few-checks", {"result_payload": _make_passing_result_json(check_count=199)}, "below reference floor"),
        ("failed-check", {"result_payload": _make_passing_result_json(failed_check=True)}, "checks failed"),
        ("nonzero-rc", {"returncode": 2, "result_payload": _make_passing_result_json(), "proc_stderr": "boom"}, "failed (2)"),
        ("missing-json", {"result_payload": None}, "no result.json"),
        ("run-error", {"result_payload": _make_passing_result_json(error="crash")}, "run error"),
        ("not-stopped", {"result_payload": _make_passing_result_json(owned_qemu_stopped=False)}, "owned_qemu_stopped"),
        ("unexpected-stop", {"result_payload": _make_passing_result_json(unexpected_native_stop=True)}, "unexpected native stop"),
        ("powered-down", {"result_payload": _make_passing_result_json(native_powered_down=True)}, "powered down"),
        ("low-raw", {"result_payload": _make_passing_result_json(raw_frames=7)}, "raw pipeline"),
        ("low-scanout", {"result_payload": _make_passing_result_json(scanout_frames=7)}, "scanout"),
        ("idle-switch", {"result_payload": _make_passing_result_json(switch_frames=0)}, "switch idle"),
        ("sample-off", {"result_payload": _make_passing_result_json(sample_powered_down=True)}, "powered down"),
        ("timeout", {"timeout": True}, "timed out"),
    )
    for name, kwargs, expected_substr in fail_cases:
        res = _run_case(name, **kwargs)
        assert res.status == EvidenceStatus.INVALID, name
        assert res.passed is False, name
        assert expected_substr in res.summary, (name, res.summary)
        assert res.to_validation_result().status == ValidationStatus.FAIL

    # Missing tool returns BLOCKED without deleting existing output directory
    blocked_out = tmp_path / "blocked-out"
    blocked_out.mkdir()
    keep = blocked_out / "keep.txt"
    keep.write_text("keep", encoding="utf-8")
    missing_cfg = qr.QemuSmokeConfig(repo_root=tmp_path / "no-such-repo")
    blocked = qr.boot_smoke(main_path, blocked_out, config=missing_cfg)
    assert blocked.status == EvidenceStatus.BLOCKED
    assert blocked.passed is False
    assert str(missing_cfg.venv_py) in blocked.summary
    assert blocked.to_validation_result().status == ValidationStatus.NOT_TESTED
    assert keep.is_file()


def test_execution_probe_entry_guards_and_no_venv_dependency(tmp_path: Path) -> None:
    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    valid_card = _make_minimal_exfat_card(tmp_path / "valid.raw")

    repo = tmp_path / "repo"
    qemu_bin = repo / "z8-qemu" / ".local" / "build" / "qemu-system-aarch64"
    qemu_bin.parent.mkdir(parents=True)
    qemu_bin.write_bytes(b"q")
    cfg = qr.QemuSmokeConfig(repo_root=repo)

    for kwargs in (
        {"card": None, "expect_active": True},
        {"card": None, "expect_active": False},
        {"card": None, "expect_bypass_reason": qr.NF_BYPASS_SAFE_FLAG},
        {"card": None, "expect_boot_cfg_mask": 0x07},
        {"card": valid_card, "expect_active": True, "expect_bypass_reason": qr.NF_BYPASS_SAFE_FLAG},
        {"card": valid_card, "expect_active": False, "expect_boot_cfg_mask": 0x07},
        {"probe_vas": ()},
        {"probe_vas": (True,)},
        {"probe_vas": "0x4032e130"},
    ):
        with pytest.raises(ValueError):
            qr.execution_probe(dummy_main, tmp_path / "out", config=cfg, **kwargs)

    # Missing sensor_raw (and no venv_py required) -> BLOCKED pointing at sensor_raw
    blocked = qr.execution_probe(dummy_main, tmp_path / "out", config=cfg)
    assert blocked.status == EvidenceStatus.BLOCKED
    assert blocked.passed is False
    assert str(cfg.sensor_raw) in blocked.summary


def test_execution_probe_chain_gates_nf_ctrl_and_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    tools = repo / "z8-qemu" / "tools"
    tools.mkdir(parents=True)
    qemu_bin = repo / "z8-qemu" / ".local" / "build" / "qemu-system-aarch64"
    qemu_bin.parent.mkdir(parents=True)
    qemu_bin.write_bytes(b"q")
    sensor_raw = repo / "z8-qemu" / ".local" / "sensor-14bit.raw"
    sensor_raw.write_bytes(b"s")
    cfg = qr.QemuSmokeConfig(repo_root=repo)

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00" * 16)
    valid_card = _make_minimal_exfat_card(tmp_path / "valid.raw")

    def _hit_vas(vas: tuple[int, ...]):
        def _behavior(g: Any, st: dict[str, int]) -> None:
            idx = st["stream_calls"] - 1
            if idx < len(vas):
                g.qmp.current_pc = vas[idx]
                raise RuntimeError("Stopped outside known peer observation")

        return _behavior

    # 1. Unexpected VM stop outside installed probe breakpoints
    unknown_calls: list[int] = []

    def _unknown_stop(g: Any, st: dict[str, int]) -> None:
        unknown_calls.append(st["stream_calls"])
        g.qmp.current_pc = 0x41234560
        raise RuntimeError("Stopped outside known peer observation")

    _install_fake_guest_modules(monkeypatch, stream_behavior=_unknown_stop)
    res_unknown = qr.execution_probe(dummy_main, tmp_path / "probe-unknown", config=cfg)
    assert res_unknown.status == EvidenceStatus.INVALID
    assert res_unknown.passed is False
    assert "unexpected VM stop" in res_unknown.summary
    assert unknown_calls == [1]

    # 2. All 6 default chain gates hit + delayed boot_cfg_loaded polling + no extra cont
    nf_loading = _make_nf_ctrl_bytes(boot_phase=2, boot_cfg_loaded=0x01)
    nf_ready = _make_nf_ctrl_bytes(boot_phase=2, c64_status=2, boot_cfg_loaded=0x07)
    st = _install_fake_guest_modules(
        monkeypatch,
        stream_behavior=_hit_vas(qr.CHAIN_GATE_VAS),
        nf_ctrl_reads=[nf_loading, nf_ready],
    )
    res_ok = qr.execution_probe(
        dummy_main,
        tmp_path / "probe-ok",
        card=valid_card,
        read_nf_ctrl=True,
        expect_active=True,
        expect_boot_cfg_mask=0x07,
        config=cfg,
    )
    assert res_ok.status == EvidenceStatus.VERIFIED
    assert res_ok.passed is True
    assert st["cont_calls"] == 0
    assert res_ok.details["nf_ctrl"]["boot_cfg_loaded"] == 0x07
    assert res_ok.details["nf_ctrl"]["c64_status"] == 2
    assert set(res_ok.details["names_hit"]) == qr.CHAIN_GATES
    assert str(tools) not in sys.path

    # 3. Explicit 5-VA subset probe succeeds when all 5 hit, fails when 1 misses
    five_vas = (0x4032E130, 0x44F6D0F8, 0x40A32040, 0x40A35000, 0x401EC618)
    _install_fake_guest_modules(monkeypatch, stream_behavior=_hit_vas(five_vas))
    res_five = qr.execution_probe(
        dummy_main, tmp_path / "probe-five", probe_vas=five_vas, config=cfg
    )
    assert res_five.status == EvidenceStatus.VERIFIED
    assert len(res_five.details["names_hit"]) == 5

    _install_fake_guest_modules(monkeypatch, stream_behavior=_hit_vas(five_vas[:-1]))
    res_miss = qr.execution_probe(
        dummy_main, tmp_path / "probe-miss", probe_vas=five_vas, config=cfg
    )
    assert res_miss.status == EvidenceStatus.INVALID
    assert res_miss.passed is False
    assert "chain-base-handler" in res_miss.details["missing_gates"]

    # 4. Bypass code mismatch: NO_CARD (1) must not satisfy SAFE_FLAG (2)
    nf_no_card = _make_nf_ctrl_bytes(
        boot_phase=3,
        safe_bypass=1,
        bypass_reason=qr.NF_BYPASS_NO_CARD,
        enabled_mask=0,
        active_drive=0,
    )
    _install_fake_guest_modules(
        monkeypatch,
        stream_behavior=_hit_vas(qr.CHAIN_GATE_VAS),
        nf_ctrl_reads=[nf_no_card],
    )
    res_wrong_bypass = qr.execution_probe(
        dummy_main,
        tmp_path / "probe-wrong-bypass",
        card=valid_card,
        expect_active=False,
        expect_bypass_reason=qr.NF_BYPASS_SAFE_FLAG,
        config=cfg,
    )
    assert res_wrong_bypass.status == EvidenceStatus.INVALID
    assert "bypass_reason=2" in res_wrong_bypass.summary

    # 5. No-card NF_CTRL readback works with bypass_reason == NF_BYPASS_NO_CARD
    _install_fake_guest_modules(
        monkeypatch,
        stream_behavior=_hit_vas(qr.CHAIN_GATE_VAS),
        nf_ctrl_reads=[nf_no_card],
    )
    res_nocard_ctrl = qr.execution_probe(
        dummy_main,
        tmp_path / "probe-nocard-ctrl",
        read_nf_ctrl=True,
        config=cfg,
    )
    assert res_nocard_ctrl.status == EvidenceStatus.VERIFIED
    assert res_nocard_ctrl.details["nf_ctrl"]["bypass_reason"] == qr.NF_BYPASS_NO_CARD

    # 6. Invalid NF_CTRL magic fails (advance monotonic clock after chain gates hit)
    nf_bad_magic = _make_nf_ctrl_bytes(magic=0xBAD00001)
    bad_state = _install_fake_guest_modules(
        monkeypatch,
        stream_behavior=_hit_vas(qr.CHAIN_GATE_VAS),
        nf_ctrl_reads=[nf_bad_magic],
    )
    post_calls = [0]

    def _advancing_clock() -> float:
        if bad_state["stream_calls"] < len(qr.CHAIN_GATE_VAS):
            return 0.0
        post_calls[0] += 1
        return 100.0 + post_calls[0] * 50.0

    with monkeypatch.context() as mp:
        mp.setattr(qr.time, "monotonic", _advancing_clock)
        res_bad_magic = qr.execution_probe(
            dummy_main,
            tmp_path / "probe-bad-magic",
            seconds=10,
            card=valid_card,
            read_nf_ctrl=True,
            config=cfg,
        )
    assert res_bad_magic.status == EvidenceStatus.INVALID
    assert "magic mismatch" in res_bad_magic.summary

    # 7. active_drive == 0 rejected when expect_active=True
    nf_bad_drive = _make_nf_ctrl_bytes(active_drive=0)
    _install_fake_guest_modules(
        monkeypatch,
        stream_behavior=_hit_vas(qr.CHAIN_GATE_VAS),
        nf_ctrl_reads=[nf_bad_drive],
    )
    res_bad_drive = qr.execution_probe(
        dummy_main,
        tmp_path / "probe-bad-drive",
        card=valid_card,
        expect_active=True,
        config=cfg,
    )
    assert res_bad_drive.status == EvidenceStatus.INVALID
    assert "expected active" in res_bad_drive.summary

    # 8. stderr.log panic / Z8_UNKNOWN and ex-usart panic fail
    for label, stderr_text, usart_text, expected in (
        ("panic", "kernel PANIC here\n", "", "panic"),
        ("unknown", "hit Z8_UNKNOWN\n", "", "Z8_UNKNOWN"),
        ("usart", "", "EX panic!\n", "ex-usart0-tx.log"),
    ):
        _install_fake_guest_modules(
            monkeypatch,
            stream_behavior=_hit_vas(qr.CHAIN_GATE_VAS),
            stderr_content=stderr_text,
            usart_content=usart_text,
        )
        res_err = qr.execution_probe(dummy_main, tmp_path / f"probe-{label}", config=cfg)
        assert res_err.status == EvidenceStatus.INVALID
        assert expected in res_err.summary


def test_run_v3_automated_suite_blocked_and_sparse_card_isolation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    main_path = tmp_path / "main.main"
    main_path.write_bytes(b"\x00" * 16)

    # Case 1: QEMU binary and tools missing -> all 5 probes BLOCKED with exact missing path
    missing_cfg = qr.QemuSmokeConfig(repo_root=tmp_path / "missing-repo")
    blocked_all = qr.run_v3_automated_suite(
        main_path,
        tmp_path / "work-blocked",
        cards_dir=tmp_path / "no-cards",
        config=missing_cfg,
    )
    assert [r.probe_id for r in blocked_all] == [
        "QEMU-S1",
        "QEMU-S2",
        "QEMU-S3",
        "QEMU-S3b",
        "QEMU-S3c",
    ]
    assert all(r.status == EvidenceStatus.BLOCKED and not r.passed for r in blocked_all)
    assert str(missing_cfg.qemu_bin) in blocked_all[1].summary
    for item in blocked_all[2:]:
        assert str(missing_cfg.qemu_bin) in item.summary

    # Case 2: Tools exist, card templates missing -> card probes BLOCKED with template path
    cfg = _make_boot_config(tmp_path / "repo")
    empty_cards = tmp_path / "empty-cards"
    empty_cards.mkdir()
    monkeypatch.setattr(
        qr,
        "boot_smoke",
        lambda *_a, probe_id="QEMU-S1", **_kw: qr.QemuProbeResult(
            probe_id=probe_id, status=EvidenceStatus.VERIFIED, passed=True, summary="ok"
        ),
    )
    monkeypatch.setattr(
        qr,
        "execution_probe",
        lambda *_a, probe_id="QEMU-S2", card=None, **_kw: qr.QemuProbeResult(
            probe_id=probe_id,
            status=EvidenceStatus.VERIFIED,
            passed=True,
            summary="ok",
            details={"card": str(card) if card is not None else None},
        ),
    )
    res_missing_cards = qr.run_v3_automated_suite(
        main_path,
        tmp_path / "work-no-cards",
        cards_dir=empty_cards,
        config=cfg,
    )
    assert [r.status for r in res_missing_cards] == [
        EvidenceStatus.VERIFIED,
        EvidenceStatus.VERIFIED,
        EvidenceStatus.BLOCKED,
        EvidenceStatus.BLOCKED,
        EvidenceStatus.BLOCKED,
    ]
    assert qr.V3_EMPTY_CARD_NAME in res_missing_cards[2].summary
    assert qr.V3_SAFE_CARD_NAME in res_missing_cards[3].summary
    assert qr.V3_LEGACY_CARD_NAME in res_missing_cards[4].summary

    # Case 3: Card templates exist -> templates are sparse-copied and never mounted directly
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    templates = {
        name: _make_minimal_exfat_card(cards_dir / name)
        for name in (qr.V3_EMPTY_CARD_NAME, qr.V3_SAFE_CARD_NAME, qr.V3_LEGACY_CARD_NAME)
    }
    tpl_shas = {name: hashlib.sha256(p.read_bytes()).hexdigest() for name, p in templates.items()}
    seen_cards: dict[str, str | None] = {}
    seen_kwargs: dict[str, dict[str, Any]] = {}

    def _capture_probe(*_a: Any, probe_id: str = "QEMU-S2", card: Path | None = None, **kw: Any):
        seen_cards[probe_id] = str(card) if card is not None else None
        seen_kwargs[probe_id] = kw
        return qr.QemuProbeResult(
            probe_id=probe_id, status=EvidenceStatus.VERIFIED, passed=True, summary="ok"
        )

    monkeypatch.setattr(qr, "execution_probe", _capture_probe)
    work_dir = tmp_path / "work-cards"
    res_ok = qr.run_v3_automated_suite(
        main_path,
        work_dir,
        cards_dir=cards_dir,
        config=cfg,
    )
    assert all(r.status == EvidenceStatus.VERIFIED and r.passed for r in res_ok)
    assert seen_cards["QEMU-S2"] is None
    for pid, tpl_name in (
        ("QEMU-S3", qr.V3_EMPTY_CARD_NAME),
        ("QEMU-S3b", qr.V3_SAFE_CARD_NAME),
        ("QEMU-S3c", qr.V3_LEGACY_CARD_NAME),
    ):
        card_arg = seen_cards[pid]
        assert card_arg is not None
        assert Path(card_arg) != templates[tpl_name]
        assert Path(card_arg).parent == work_dir / "cards"
        assert hashlib.sha256(templates[tpl_name].read_bytes()).hexdigest() == tpl_shas[tpl_name]
    assert seen_kwargs["QEMU-S3"]["expect_active"] is True
    assert seen_kwargs["QEMU-S3b"]["expect_active"] is False
    assert seen_kwargs["QEMU-S3b"]["expect_bypass_reason"] == qr.NF_BYPASS_SAFE_FLAG
    assert seen_kwargs["QEMU-S3c"]["expect_active"] is True
    assert seen_kwargs["QEMU-S3c"]["expect_boot_cfg_mask"] == 0x07
