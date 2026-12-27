"""z8-qemu-ycx81 lab 引导冒烟与带卡探针测试：最终变长合成 MAIN 的格式、卡校验与双态门禁。"""

from __future__ import annotations

import errno
import hashlib
import importlib.util
import itertools
import json
import os
import signal
import struct
import subprocess
import sys
import types
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
CARDS_DIR = REPO_ROOT / "build" / "cards"

# Plan B（z8-extended C 4.71 底座上的合成）的期望值。写在这里，不从 z8aio.smoke 取：
# 被测模块里的常量被改坏时，下面的用例要能发现（审计 G-F01、G-F02）。
EXPECTED_PROBE_SITES: dict[int, str] = {
    0x4032DB6C: "spaf-textquery-stub",
    0x4032E130: "chain-head",
    0x44F6D0F8: "chain-cardwav-stub",
    0x44F71040: "chain-spaf-entry",
    0x44F71800: "chain-shim",
    0x401EE070: "chain-base-handler",
    0x44F71840: "nraw-shim",
    0x44F71880: "liveguard-shim",
    0x44F74000: "spaf-defaults-shim",
    0x44F74040: "spaf-defaults-entry-1",
    0x44F74080: "spaf-defaults-entry-2",
    0x44F72000: "spaf-arena",
}
EXPECTED_CHAIN_GATES = frozenset(
    {
        "spaf-textquery-stub",
        "chain-head",
        "chain-cardwav-stub",
        "chain-spaf-entry",
        "chain-shim",
        "chain-base-handler",
    }
)
EXPECTED_EVENT_DRIVEN = frozenset(
    {
        "spaf-defaults-entry-1",
        "spaf-defaults-entry-2",
        "nraw-shim",
        "liveguard-shim",
        "spaf-defaults-shim",
        "spaf-arena",
    }
)
EXPECTED_ENABLED_MASK = 0x1FF  # z8-extended C 4.71 底座激活时的 enabled_mask（r32 是 0x3F）
EXPECTED_PROBE_SITES_HEX = {hex(va): name for va, name in EXPECTED_PROBE_SITES.items()}


@pytest.fixture(scope="module")
def composed_main(shared_compose) -> Path:
    return shared_compose["result"].main


def _load_build_r31_card():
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
    img[0x1C2] = 0x07
    struct.pack_into("<II", img, 0x1C6, start_lba, heap + cluster_count)
    img[510:512] = b"\x55\xaa"
    # VBR
    img[part + 3 : part + 11] = b"EXFAT   "
    struct.pack_into("<IIIII", img, part + 80, 1, 1, heap, cluster_count, root)
    img[part + 108] = 9  # 512 B/sector
    img[part + 109] = 0  # 1 sector/cluster
    img[part + 510 : part + 512] = b"\x55\xaa"
    # FAT（表头 + 位图簇 2 + 根目录簇 3 结束标记）
    fat_off = part + ss
    struct.pack_into("<4I", img, fat_off, 0xFFFFFFF8, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)
    # 分配位图（簇 2）：标记簇 2（位图）和簇 3（根目录）已占用
    bm_off = part + heap * ss
    img[bm_off] = 0x03
    # 根目录（簇 3）：0x81 分配位图目录项
    root_off = part + (heap + (root - 2)) * ss
    img[root_off] = 0x81
    struct.pack_into("<IQ", img, root_off + 20, 2, 2)
    path.write_bytes(bytes(img))
    return path


def _make_nf_ctrl_bytes(
    *,
    magic: int,
    boot_phase: int,
    safe_bypass: int,
    bypass_reason: int,
    enabled_mask: int,
    active_drive: int,
    c64_status: int = 0,
    boot_cfg_loaded: int = 0,
) -> bytes:
    buf = bytearray(112)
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


def _sha256_file(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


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
    mbr_non_exfat[0x1C2] = 0x07
    struct.pack_into("<II", mbr_non_exfat, 454, 1, 3)
    mbr_non_exfat[510:512] = b"\x55\xaa"
    non_exfat_card = tmp_path / "non-exfat.raw"
    non_exfat_card.write_bytes(bytes(mbr_non_exfat))

    valid_mbr_exfat = bytearray(2048)
    valid_mbr_exfat[0x1C2] = 0x07
    struct.pack_into("<II", valid_mbr_exfat, 454, 1, 3)
    valid_mbr_exfat[510:512] = b"\x55\xaa"
    valid_mbr_exfat[512 + 3 : 512 + 11] = b"EXFAT   "
    valid_mbr_exfat[512 + 510 : 512 + 512] = b"\x55\xaa"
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


def test_validate_card_rejects_bad_type_zero_sectors_truncated_and_missing_vbr_sig(tmp_path):
    """_validate_card 校验分区类型 0x07、扇区数 > 0、未截断与 VBR 0x55AA 签名。"""
    from z8aio.smoke import _validate_card

    good = _make_minimal_exfat_card(tmp_path / "good.raw")
    assert _validate_card(good) == good.resolve()
    base = bytearray(good.read_bytes())

    bad_type = bytearray(base)
    bad_type[0x1C2] = 0x0B
    bad_type_path = tmp_path / "bad-type.raw"
    bad_type_path.write_bytes(bytes(bad_type))
    with pytest.raises(ValueError, match="0x07"):
        _validate_card(bad_type_path)

    zero_secs = bytearray(base)
    struct.pack_into("<I", zero_secs, 458, 0)
    zero_secs_path = tmp_path / "zero-secs.raw"
    zero_secs_path.write_bytes(bytes(zero_secs))
    with pytest.raises(ValueError, match="sector count"):
        _validate_card(zero_secs_path)

    trunc = bytearray(base)
    struct.pack_into("<I", trunc, 458, 999)
    trunc_path = tmp_path / "truncated.raw"
    trunc_path.write_bytes(bytes(trunc))
    with pytest.raises(ValueError, match="exceeds file size"):
        _validate_card(trunc_path)

    no_vbr_sig = bytearray(base)
    no_vbr_sig[512 + 510 : 512 + 512] = b"\x00\x00"
    no_vbr_sig_path = tmp_path / "no-vbr-sig.raw"
    no_vbr_sig_path.write_bytes(bytes(no_vbr_sig))
    with pytest.raises(ValueError, match="exFAT"):
        _validate_card(no_vbr_sig_path)


def test_read_nf_ctrl_via_qtest_read_bytes():
    """read_nf_ctrl 只通过 qtest guest.read_bytes 读取 112 字节并解包扩展字段，禁止走 GDB rsp。"""
    from z8aio.smoke import (
        NF_BYPASS_NONE,
        NF_CTRL_MAGIC,
        NF_CTRL_SIZE,
        NF_CTRL_VA,
        NF_MOD_ALL,
        read_nf_ctrl,
    )

    payload = _make_nf_ctrl_bytes(
        magic=NF_CTRL_MAGIC,
        boot_phase=2,
        safe_bypass=0,
        bypass_reason=NF_BYPASS_NONE,
        enabled_mask=NF_MOD_ALL,
        active_drive=1,
        c64_status=2,
        boot_cfg_loaded=0x07,
    )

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
    assert g.calls == [(NF_CTRL_VA, NF_CTRL_SIZE)]
    assert NF_CTRL_SIZE == 112
    assert ctrl == {
        "magic": NF_CTRL_MAGIC,
        "boot_phase": 2,
        "safe_bypass": 0,
        "bypass_reason": 0,
        "enabled_mask": NF_MOD_ALL,
        "active_drive": 1,
        "c64_status": 2,
        "boot_cfg_loaded": 0x07,
    }

    short_guest = _FakeGuest(payload[:24])
    with pytest.raises(RuntimeError, match="112|short|Z8NfControlState"):
        read_nf_ctrl(short_guest)


def test_probe_sites_gates_and_enabled_mask_match_plan_b():
    """断点表、六级门禁、事件驱动位与 enabled_mask 等于 Plan B 接口块的值（不启动模拟器）。"""
    from z8aio import smoke, tail

    assert smoke.NF_MOD_ALL == EXPECTED_ENABLED_MASK
    assert not hasattr(smoke, "NF_MOD_ALL_Z8EXT")
    assert smoke.PROBE_SITES == EXPECTED_PROBE_SITES
    assert smoke.CHAIN_GATES == EXPECTED_CHAIN_GATES
    assert len(smoke.CHAIN_GATES) == 6
    assert smoke.EVENT_DRIVEN == EXPECTED_EVENT_DRIVEN

    # 每个位点恰好属于一类：门禁或事件驱动位，两类不相交
    names = set(smoke.PROBE_SITES.values())
    assert len(names) == len(smoke.PROBE_SITES)
    assert names == EXPECTED_CHAIN_GATES | EXPECTED_EVENT_DRIVEN
    assert not (EXPECTED_CHAIN_GATES & EXPECTED_EVENT_DRIVEN)

    # 自有单元起点的位点就是 tail.UNITS 里的地址，全部落在尾部四页
    for unit in ("chain-shim", "nraw-shim", "liveguard-shim", "spaf-defaults-shim", "spaf-arena"):
        va = tail.UNITS[unit][0]
        assert smoke.PROBE_SITES[va] == unit
        assert tail.PAGE_A <= va < tail.TAIL_END
    core_va = tail.UNITS["spaf-core"][0]
    assert smoke.PROBE_SITES[core_va + 0x40] == "chain-spaf-entry"
    defaults_va = tail.UNITS["spaf-defaults-shim"][0]
    assert smoke.PROBE_SITES[defaults_va + 0x40] == "spaf-defaults-entry-1"
    assert smoke.PROBE_SITES[defaults_va + 0x80] == "spaf-defaults-entry-2"

    # 链上三处底座位点不变（文本链链头、spaf 文本查询桩、card-wav 桩），
    # 处理器换成 z8-extended 的 0x401EE070
    assert smoke.PROBE_SITES[0x4032E130] == "chain-head"
    assert smoke.PROBE_SITES[0x4032DB6C] == "spaf-textquery-stub"
    assert smoke.PROBE_SITES[0x401EE070] == "chain-base-handler"
    assert smoke.PROBE_SITES[0x44F6D0F8] == "chain-cardwav-stub"


def test_validate_card_runs_before_tool_checks(tmp_path, monkeypatch):
    """_validate_card 必须在工具存在性检查与 shutil.rmtree(out_dir) 之前执行。"""
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "LAB", tmp_path / "no-lab")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")
    monkeypatch.setattr(smoke_mod, "SENSOR_RAW", tmp_path / "no-sensor")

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

    # 工具缺失同样报在 shutil.rmtree(out_dir) 之前
    with pytest.raises(RuntimeError, match="missing"):
        smoke_mod.boot_smoke(dummy_main, existing_out)
    assert marker.is_file()


def test_require_lab_tools_reports_missing_files(tmp_path, monkeypatch):
    import z8aio.smoke as smoke_mod

    for attr, what in (("LAB", "z8_lab.py"), ("QEMU_BIN", "qemu-system-aarch64"), ("SENSOR_RAW", "sensor RAW")):
        monkeypatch.setattr(smoke_mod, attr, tmp_path / "missing")
        with pytest.raises(RuntimeError, match=rf"missing {what}"):
            smoke_mod._require_lab_tools()


def test_require_lab_tools_names_the_unchecked_out_submodule(tmp_path, monkeypatch):
    """refs/z8-qemu-ycx81 未检出时报 git submodule update --init 提示；检出后只报缺失项。"""
    import z8aio.smoke as smoke_mod

    empty_ref = tmp_path / "refs" / "z8-qemu-ycx81"
    empty_ref.mkdir(parents=True)
    monkeypatch.setattr(smoke_mod, "LAB", empty_ref / "lab" / "z8_lab.py")
    monkeypatch.setattr(
        smoke_mod, "QEMU_BIN", empty_ref / ".build" / "build" / "qemu-system-aarch64"
    )
    monkeypatch.setattr(smoke_mod, "SENSOR_RAW", empty_ref / ".local" / "input.raw")
    with pytest.raises(RuntimeError, match=r"git submodule update --init") as excinfo:
        smoke_mod._require_lab_tools()
    for what in ("z8_lab.py", "qemu-system-aarch64", "sensor RAW"):
        assert f"missing {what}" in str(excinfo.value)

    (empty_ref / "lab").mkdir()
    with pytest.raises(RuntimeError, match="missing z8_lab.py") as excinfo:
        smoke_mod._require_lab_tools()
    assert "git submodule update" not in str(excinfo.value)


def test_lab_command_opens_the_lab_headless_on_a_free_port():
    import z8aio.smoke as smoke_mod

    main = Path("/mnt/data/main.main")
    out = Path("/tmp/run")
    card = Path("/mnt/data/card.raw")
    no_card = smoke_mod._lab_command(main, out, 43175, None)
    assert no_card[:2] == [sys.executable, str(smoke_mod.LAB)]
    tail = ["--lang", "zh-CN", "--port", "43175"]
    assert no_card[no_card.index("--card-mode") + 1 :] == ["none", *tail]
    assert "--card" not in no_card and "--reuse-card" not in no_card
    for flag, value in (
        ("--main", main),
        ("--qemu", smoke_mod.QEMU_BIN),
        ("--raw", smoke_mod.SENSOR_RAW),
        ("--output", out),
    ):
        assert no_card[no_card.index(flag) + 1] == str(value)

    with_card = smoke_mod._lab_command(main, out, 1, card)
    assert with_card[with_card.index("--card") :] == [
        "--card", str(card), "--reuse-card", "--lang", "zh-CN", "--port", "1"
    ]
    assert "--card-mode" not in with_card

    port = smoke_mod._free_port()
    assert isinstance(port, int) and 1024 <= port <= 65535


def test_boot_smoke_gates_use_reached_ready_and_last_sample(tmp_path):
    from z8aio.smoke import _validate_lab_run

    out = tmp_path / "out"
    (out / "session-001").mkdir(parents=True)
    (out / "session-001" / "stderr.log").write_text("plain log\n")
    healthy = {
        "booted": True,
        "ready": True,
        "raw_frames": 9,
        "lcd_frames": 12,
        "z8_unk": 0,
        "z9_unk": 0,
        "panics": 0,
        "error": None,
        "phase": "运行中 · 取景",
        "events": [],
    }
    samples = [
        {**healthy, "booted": False, "ready": False, "raw_frames": 0, "lcd_frames": 0},
        {**healthy, "raw_frames": 20, "lcd_frames": 30},
        {**healthy, "raw_frames": 30, "lcd_frames": 40},
        {**healthy, "raw_frames": 40, "lcd_frames": 50},
    ]
    all_true = {
        k: True
        for k in (
            "reached_ready",
            "still_ready",
            "raw_frames",
            "lcd_frames",
            "frames_advancing",
            "no_unknown",
            "no_panic",
            "no_lab_error",
            "no_unexpected_stop",
            "stderr_clean",
            "process_stderr_clean",
            "exit_clean",
        )
    }
    assert _validate_lab_run(out, samples, 0, process_stderr="") == all_true
    with pytest.raises(RuntimeError, match="never reached"):
        _validate_lab_run(out, samples[:1], 0, process_stderr="")
    # ready 为真但同一次快照里 booted 不为真，不算到达过
    with pytest.raises(RuntimeError, match="never reached") as excinfo:
        _validate_lab_run(out, samples[:1] + [{**healthy, "booted": False}], 0, process_stderr="")
    assert "reached_ready" in str(excinfo.value)
    frozen = samples[:3] + [{**healthy, "raw_frames": 30, "lcd_frames": 40}]
    with pytest.raises(RuntimeError, match="frames_advancing"):
        _validate_lab_run(out, frozen, 0, process_stderr="")
    with pytest.raises(RuntimeError, match="no_unknown"):
        _validate_lab_run(out, samples[:3] + [{**healthy, "z9_unk": 1}], 0, process_stderr="")
    with pytest.raises(RuntimeError, match="no_lab_error"):
        _validate_lab_run(
            out,
            samples[:2] + [{**healthy, "error": "AssertionError('x')", "phase": "出错: AssertionError"}] + samples[3:],
            0,
            process_stderr="",
        )
    stopped = samples[:3] + [
        {
            **healthy,
            "ready": False,
            "phase": "虚拟机已暂停/停机",
            "events": [{"kind": "warn", "msg": "Guest stopped outside MCU boundary"}],
        }
    ]
    with pytest.raises(RuntimeError, match="no_unexpected_stop"):
        _validate_lab_run(out, stopped, 0, process_stderr="")
    with pytest.raises(RuntimeError, match="process_stderr_clean"):
        _validate_lab_run(out, samples, 0, process_stderr="Traceback (most recent call last):")


def test_boot_smoke_gate_edges(tmp_path):
    """门禁的边界：帧数下限、三拍窗口内的冻结、非零退出码、会话日志标记、缺失的快照键。"""
    from z8aio.smoke import _validate_lab_run

    out = tmp_path / "out"
    (out / "session-001").mkdir(parents=True)
    log = out / "session-001" / "stderr.log"
    log.write_text("plain log\n")
    healthy = {
        "booted": True,
        "ready": True,
        "raw_frames": 9,
        "lcd_frames": 12,
        "z8_unk": 0,
        "z9_unk": 0,
        "panics": 0,
        "error": None,
        "phase": "运行中 · 取景",
        "events": [],
    }

    def run(rows, exit_code=0, process_stderr=""):
        return _validate_lab_run(out, rows, exit_code, process_stderr=process_stderr)

    advancing = [healthy, {**healthy, "raw_frames": 10, "lcd_frames": 13}]
    # 不足三次采样时与第一次比较
    assert run(advancing)
    # 末次比三拍之前多、但不超过其中的某一拍，也算冻结
    with pytest.raises(RuntimeError, match="frames_advancing"):
        run([healthy, {**healthy, "raw_frames": 20, "lcd_frames": 30}, healthy])
    # 帧数不足 8
    with pytest.raises(RuntimeError, match="raw_frames") as excinfo:
        run([{**healthy, "raw_frames": 7, "lcd_frames": 8}])
    assert "no_unknown" not in str(excinfo.value) and "still_ready" not in str(excinfo.value)
    with pytest.raises(RuntimeError, match="lcd_frames"):
        run([{**healthy, "raw_frames": 8, "lcd_frames": 7}])
    # 非零退出码、未退出
    with pytest.raises(RuntimeError, match="exit_clean") as excinfo:
        run([healthy], exit_code=-9)
    assert "reached_ready" not in str(excinfo.value)
    with pytest.raises(RuntimeError, match="exit_clean"):
        run([healthy], exit_code=None)
    # 会话日志里的标记大小写不敏感；缺日志算不干净
    for text in ("x Z8_UNKNOWN y", "panic", "abort", "Guest ABORT at 0x40"):
        log.write_text(text)
        with pytest.raises(RuntimeError, match="stderr_clean"):
            run([healthy])
    log.write_text("Z8_150C_STOP cpu=0 pc=40c1f848\n")
    assert run(advancing)
    log.unlink()
    with pytest.raises(RuntimeError, match="stderr_clean"):
        run(advancing)
    log.write_text("")
    # 末次快照缺键：计数缺失不算 0，也不算够帧
    for key in ("raw_frames", "lcd_frames", "z8_unk", "z9_unk", "panics", "booted", "ready"):
        row = {k: v for k, v in healthy.items() if k != key}
        with pytest.raises(RuntimeError):
            run([row])
    # 任何一次快照出错都算，不只看末次
    with pytest.raises(RuntimeError, match="no_lab_error"):
        run([healthy, {**healthy, "error": "RuntimeError('x')"}])
    with pytest.raises(RuntimeError, match="no_lab_error"):
        run([{**healthy, "phase": "出错: RuntimeError: x"}, healthy])
    # 停机与意外停止
    with pytest.raises(RuntimeError, match="no_unexpected_stop"):
        run([healthy, {**healthy, "phase": "已停止"}])
    boundary_stop = {"kind": "warn", "msg": "Guest stopped outside MCU boundary"}
    with pytest.raises(RuntimeError, match="no_unexpected_stop"):
        run([{**healthy, "events": [boundary_stop]}, healthy])
    # 只有到达过 ready 不够，末次必须仍是
    with pytest.raises(RuntimeError, match="still_ready"):
        run([healthy, {**healthy, "ready": False, "booted": False, "phase": "等待首帧显示..."}])


FAKE_LAB = r'''
import argparse
import json
import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ap = argparse.ArgumentParser()
for flag in ("--main", "--qemu", "--raw", "--output", "--card", "--card-mode", "--lang"):
    ap.add_argument(flag)
ap.add_argument("--reuse-card", action="store_true")
ap.add_argument("--port", type=int)
args = ap.parse_args()
out = Path(args.output)
(out / "session-001").mkdir(parents=True, exist_ok=True)
(out / "session-001" / "stderr.log").write_text("Z8_150C_STOP cpu=0 ok\n")
(out / "argv.json").write_text(json.dumps(sys.argv[1:]))
state = {"calls": 0, "raw": 0, "lcd": 0, "stopped": False}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/api/status":
            return self._json(404, {"error": "not found"})
        state["calls"] += 1
        if state["calls"] == 1:  # 第一次采样时还没引导完
            return self._json(200, {"booted": False, "ready": False, "phase": "启动中..."})
        state["booted"] = True
        state["ready"] = True
        state["raw"] += 3
        state["lcd"] += 4
        self._json(200, {
            "booted": True, "ready": True, "phase": "运行中 · 取景", "error": None,
            "raw_frames": state["raw"], "lcd_frames": state["lcd"], "wall_s": state["calls"],
            "z8_unk": 0, "z9_unk": 0, "panics": 0, "events": [],
        })

    def do_POST(self):
        if self.path == "/api/stop":
            state["stopped"] = True
            self._json(200, {"ok": True})
        else:
            self._json(404, {"error": "not found"})


def on_sigint(sig, frame):
    (out / "stopped.json").write_text(
        json.dumps({"stopped": state["stopped"], "pid": os.getpid(), "sid": os.getsid(0)})
    )
    raise SystemExit(0)


signal.signal(signal.SIGINT, on_sigint)
HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
'''


def _install_fake_lab(tmp_path, monkeypatch, script: str) -> None:
    """把 script 装成 lab 脚本，QEMU 与传感器 RAW 换成占位文件。"""
    import z8aio.smoke as smoke_mod

    lab = tmp_path / "lab" / "z8_lab.py"
    lab.parent.mkdir()
    lab.write_text(script, encoding="utf-8")
    monkeypatch.setattr(smoke_mod, "LAB", lab)
    for attr in ("QEMU_BIN", "SENSOR_RAW"):
        tool = tmp_path / f"tool-{attr.lower()}"
        tool.write_bytes(b"x")
        monkeypatch.setattr(smoke_mod, attr, tool)


def test_http_json_parses_bodies_and_reports_http_errors():
    """_http_json 返回状态码与解析后的 JSON；非 JSON 正文原样返回，POST 带 JSON 体。"""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from z8aio.smoke import _http_json

    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, ctype, body):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/api/json":
                self._send(
                    200,
                    "application/json; charset=utf-8",
                    br'{"ok": true, "phase": "\u8fd0\u884c\u4e2d"}',
                )
            elif self.path == "/api/text":
                self._send(200, "text/plain", b"plain body")
            elif self.path == "/api/error":
                self._send(503, "application/json", b'{"error": "busy"}')
            else:
                self._send(404, "application/json", b'{"error": "not found"}')

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            seen.append((self.path, self.headers.get("Content-Type"), self.rfile.read(length)))
            self._send(202, "application/json", b'{"ok": true}')

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f"http://127.0.0.1:{server.server_address[1]}"
        assert _http_json(opener, f"{base}/api/json") == (200, {"ok": True, "phase": "运行中"})
        assert _http_json(opener, f"{base}/api/text") == (200, "plain body")
        assert _http_json(opener, f"{base}/api/error") == (503, {"error": "busy"})
        assert _http_json(opener, f"{base}/api/missing") == (404, {"error": "not found"})
        assert (
            _http_json(opener, f"{base}/api/key", method="POST", body={"key": "menu"})
            == (202, {"ok": True})
        )
        assert _http_json(opener, f"{base}/api/stop", method="POST") == (202, {"ok": True})
    finally:
        server.shutdown()
        server.server_close()
    assert seen == [
        ("/api/key", "application/json", b'{"key": "menu"}'),
        ("/api/stop", "application/json", b"{}"),
    ]
    # 服务没监听时抛连接错误，由调用方重试
    with pytest.raises(OSError):
        _http_json(opener, f"{base}/api/json", timeout=1.0)


def test_boot_smoke_runs_a_fake_lab_end_to_end(tmp_path, monkeypatch):
    """boot_smoke 用真实子进程跑通：命令行、采样、停止请求先于 SIGINT、独立会话、result.json 与返回值。"""
    import z8aio.smoke as smoke_mod

    _install_fake_lab(tmp_path, monkeypatch, FAKE_LAB)
    monkeypatch.setattr(smoke_mod, "LAB_POLL_INTERVAL", 0.05)
    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00" * 16)
    out = tmp_path / "out"
    out.mkdir()  # 已有的 out_dir 先清空
    (out / "stale.txt").write_text("x", encoding="utf-8")

    smoke = smoke_mod.boot_smoke(dummy_main, out, seconds=1)

    assert smoke.out_dir == out
    assert smoke.result["gates"] == {name: True for name in smoke.result["gates"]}
    assert len(smoke.result["gates"]) == 12
    assert smoke.result["lab_stopped"] is True and smoke.result["exit_code"] == 0
    assert Path(smoke.result["stderr_log"]) == out / "session-001" / "stderr.log"
    assert "Z8_150C_STOP" in smoke.stderr
    assert json.loads((out / "result.json").read_text(encoding="utf-8")) == smoke.result
    assert not (out / "stale.txt").exists()

    samples = smoke.result["status_samples"]
    assert len(samples) >= 3
    assert samples[0]["booted"] is False and samples[0]["ready"] is False
    assert samples[-1]["booted"] is True and samples[-1]["ready"] is True
    assert all(later["t"] >= earlier["t"] for earlier, later in itertools.pairwise(samples))
    assert all("raw_frames" not in s for s in samples[:1])

    argv = json.loads((out / "argv.json").read_text(encoding="utf-8"))
    port = int(argv[argv.index("--port") + 1])
    assert argv == smoke_mod._lab_command(dummy_main.resolve(), out.resolve(), port, None)[2:]
    stopped = json.loads((out / "stopped.json").read_text(encoding="utf-8"))
    assert stopped["stopped"] is True  # POST /api/stop 先于 SIGINT 到达
    assert stopped["sid"] == stopped["pid"]  # start_new_session=True


def test_boot_smoke_reports_a_lab_that_exits_early(tmp_path, monkeypatch):
    """lab 启动后自己退出：boot_smoke 抛 RuntimeError，消息带退出码与进程 stderr 末尾。"""
    import z8aio.smoke as smoke_mod

    _install_fake_lab(
        tmp_path,
        monkeypatch,
        "import sys\n"
        "print('banner', flush=True)\n"
        "print('boom: no QEMU', file=sys.stderr, flush=True)\n"
        "sys.exit(3)\n",
    )
    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00" * 16)
    with pytest.raises(RuntimeError, match="exited early with status 3") as excinfo:
        smoke_mod.boot_smoke(dummy_main, tmp_path / "out", seconds=5)
    assert "stdout: banner" in str(excinfo.value) and "boom: no QEMU" in str(excinfo.value)
    assert not (tmp_path / "out" / "result.json").exists()


def test_boot_smoke_kills_a_stuck_lab_process(tmp_path, monkeypatch):
    """lab 在 seconds 内不退出：_stop_lab 依次 SIGTERM、SIGKILL，boot_smoke 抛 RuntimeError。"""
    import z8aio.smoke as smoke_mod

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00" * 16)
    for attr in ("LAB", "QEMU_BIN", "SENSOR_RAW"):
        tool = tmp_path / f"tool-{attr.lower()}"
        tool.write_bytes(b"x")
        monkeypatch.setattr(smoke_mod, attr, tool)

    class _StuckLab:
        pid = 51515

        def __init__(self):
            self.signals: list[int] = []
            self.exit_code: int | None = None
            self.wait_timeouts: list[float | None] = []

        def poll(self):
            return self.exit_code

        def send_signal(self, sig):
            self.signals.append(sig)

        def wait(self, timeout=None):
            self.wait_timeouts.append(timeout)
            if self.exit_code is None:
                raise subprocess.TimeoutExpired("z8_lab.py", timeout)
            return self.exit_code

    proc = _StuckLab()
    killpg_calls: list[tuple[int, int]] = []

    def _fake_killpg(pgid, sig):
        killpg_calls.append((pgid, sig))
        if sig == signal.SIGKILL:  # 假进程不理会 SIGTERM
            proc.exit_code = -9

    # 假时钟：sleep 按参数前进，poll_until 只采样一次，不会空转真实的 1 秒
    clock = [0.0]

    def _fake_sleep(seconds: float) -> None:
        clock[0] += seconds

    monkeypatch.setattr(
        smoke_mod,
        "time",
        types.SimpleNamespace(monotonic=lambda: clock[0], sleep=_fake_sleep),
    )
    # 按路由计数，内存不随采样次数增长；键的插入顺序是各路由第一次调用的先后
    http_calls: Counter[tuple[str, str]] = Counter()

    def _fake_http_json(_opener, url, *, method="GET", body=None, timeout=10.0):
        http_calls[(method, url.rsplit("/", 1)[-1])] += 1
        return 503, "busy"

    monkeypatch.setattr(smoke_mod.subprocess, "Popen", lambda *args, **kwargs: proc)
    monkeypatch.setattr(smoke_mod.os, "killpg", _fake_killpg)
    monkeypatch.setattr(smoke_mod, "_http_json", _fake_http_json)

    out = tmp_path / "out"
    with pytest.raises(RuntimeError, match="exit_clean"):
        smoke_mod.boot_smoke(dummy_main, out, seconds=1)

    assert proc.signals == [signal.SIGINT]
    assert proc.wait_timeouts == [60, 15, 5]
    assert killpg_calls == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)]
    # 状态采样在停止请求之前：stop 请求一次，等不到退出时 _stop_lab 再请求一次
    assert dict(http_calls) == {("GET", "status"): 1, ("POST", "stop"): 2}
    assert list(http_calls) == [("GET", "status"), ("POST", "stop")]
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))
    assert result["exit_code"] == -9
    assert result["lab_stopped"] is False
    assert result["status_samples"] == []
    assert result["gates"]["exit_clean"] is False and result["gates"]["reached_ready"] is False


def test_execution_probe_entry_guards_and_no_venv_dependency(tmp_path, monkeypatch):
    """execution_probe 入口校验早于 rmtree，检查 LAB 与 SENSOR_RAW，不依赖仿真器 venv。"""
    import z8aio.smoke as smoke_mod

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    missing_main = tmp_path / "missing.main"
    comma_main = tmp_path / "main,comma.main"
    comma_main.write_bytes(b"\x00")
    valid_card = _make_minimal_exfat_card(tmp_path / "valid.raw")

    existing_out = tmp_path / "existing-out"
    existing_out.mkdir()
    marker = existing_out / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    fake_qemu = tmp_path / "qemu"
    fake_qemu.write_bytes(b"q")
    monkeypatch.setattr(smoke_mod, "LAB", tmp_path / "no-lab" / "z8_lab.py")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", fake_qemu)
    monkeypatch.setattr(smoke_mod, "SENSOR_RAW", tmp_path / "no-sensor.raw")

    # 1. 参数组合非法
    for kwargs in (
        {"card": None, "expect_active": True},
        {"card": None, "expect_active": False},
        {"card": None, "expect_bypass_reason": smoke_mod.NF_BYPASS_SAFE_FLAG},
        {"card": None, "expect_boot_cfg_mask": 0x07},
        {
            "card": valid_card,
            "expect_active": True,
            "expect_bypass_reason": smoke_mod.NF_BYPASS_SAFE_FLAG,
        },
        {
            "card": valid_card,
            "expect_active": False,
            "expect_boot_cfg_mask": 0x07,
        },
    ):
        with pytest.raises(ValueError):
            smoke_mod.execution_probe(dummy_main, existing_out, **kwargs)
        assert marker.is_file()

    # 2. 非法 seconds、缺失 main、含逗号 main / out_dir 均在 rmtree 之前拦截
    for bad_seconds in (0, -5, 3601, True):
        with pytest.raises(ValueError, match="seconds"):
            smoke_mod.execution_probe(dummy_main, existing_out, seconds=bad_seconds)
        assert marker.is_file()

    with pytest.raises(ValueError, match="main image"):
        smoke_mod.execution_probe(missing_main, existing_out)
    assert marker.is_file()

    with pytest.raises(ValueError, match="main image.*comma"):
        smoke_mod.execution_probe(comma_main, existing_out)
    assert marker.is_file()

    comma_out = tmp_path / "out,comma"
    comma_out.mkdir()
    comma_marker = comma_out / "keep.txt"
    comma_marker.write_text("keep", encoding="utf-8")
    with pytest.raises(ValueError, match="out_dir.*comma"):
        smoke_mod.execution_probe(dummy_main, comma_out)
    assert comma_marker.is_file()

    # 3. 缺 LAB 但有 QEMU_BIN、缺 SENSOR_RAW：必须报 missing sensor RAW（连同 z8_lab.py）且不删 out_dir
    with pytest.raises(RuntimeError, match="missing z8_lab.py.*missing sensor RAW"):
        smoke_mod.execution_probe(dummy_main, existing_out)
    assert marker.is_file()


def test_import_lab_reports_missing_or_broken_lab(tmp_path, monkeypatch):
    """_import_lab 缺 z8_lab.py 或导入失败时抛带 git submodule update --init 提示的 RuntimeError。"""
    import z8aio.smoke as smoke_mod

    lab_dir = tmp_path / "lab"
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.delitem(sys.modules, "z8_lab", raising=False)

    monkeypatch.setattr(smoke_mod, "LAB", lab_dir / "z8_lab.py")
    with pytest.raises(RuntimeError, match=r"missing z8_lab\.py.*git submodule update --init"):
        smoke_mod._import_lab()

    lab_dir.mkdir()
    (lab_dir / "z8_lab.py").write_text(
        "import no_such_dependency_for_z8_lab\n", encoding="utf-8"
    )
    with pytest.raises(RuntimeError, match=r"z8_lab.*git submodule update --init") as excinfo:
        smoke_mod._import_lab()
    assert "no_such_dependency_for_z8_lab" in str(excinfo.value)
    assert "z8_lab" not in sys.modules

    (lab_dir / "z8_lab.py").write_text("VALUE = 1\n", encoding="utf-8")
    lab = smoke_mod._import_lab()
    assert lab.VALUE == 1
    assert sys.path[0] == str(lab_dir)


def test_execution_probe_stops_on_unknown_pc_checks_stderr_and_nf_ctrl(tmp_path, monkeypatch):
    """execution_probe 对未知停机立刻报错、校验 stderr.log 与 nf_ctrl 新字段。"""
    import z8aio.smoke as smoke_mod

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00" * 16)
    fake_qemu = tmp_path / "qemu"
    fake_qemu.write_bytes(b"q")
    fake_sensor = tmp_path / "sensor.raw"
    fake_sensor.write_bytes(b"s")
    valid_card = _make_minimal_exfat_card(tmp_path / "valid.raw")

    monkeypatch.setattr(smoke_mod, "QEMU_BIN", fake_qemu)
    monkeypatch.setattr(smoke_mod, "SENSOR_RAW", fake_sensor)
    # lab 脚本换成占位文件，本用例不依赖子模块已检出
    lab_script = tmp_path / "z8_lab.py"
    lab_script.write_text("# placeholder\n", encoding="utf-8")
    monkeypatch.setattr(smoke_mod, "LAB", lab_script)

    gate_vas = [va for va, name in smoke_mod.PROBE_SITES.items() if name in smoke_mod.CHAIN_GATES]
    serial_state = json.dumps(
        [
            {"channel": ch, "pio_active": False, "tx_queued": 0, "rx_queued": 0}
            for ch in range(10)
        ]
    )

    def _new_state() -> dict:
        return {
            "clock": 0.0,  # 假时钟，每次 query-status 前进 1 秒
            "trace": [],  # 依次记下 rsp 包、QMP 命令、引导与 qtest 读取
            "guest_ctor": None,
            "boot_bindings": {"rx_after_flag_clear": 0x40C94164},
            "fake_lab": None,
            "fake_service": None,
            "peer": None,
            "peer_ctor": None,
            "peer_closed": False,
            "peer_base_replies": [],
            "ccomp_returns": False,
            "ccomp_offers": [],
            "ticks": 0,
            "spi_ctor": [],
            "spi_clocked": [],
            "mcu_clock_calls": 0,
            "read_idx": 0,
        }

    def _install_fake_lab(state: dict, *, stop_pcs, nf_ctrl_reads=None, stderr_content=""):
        """装上假 lab 模块与假时钟。

        stop_pcs 是客体依次停下的 PC：假 QMP 每次 query-status 弹出一个并报「不在运行」，
        弹完后一直报「在运行」。
        """
        fake_time = types.SimpleNamespace(
            monotonic=lambda: state["clock"], sleep=lambda _s: None
        )
        monkeypatch.setattr(smoke_mod, "time", fake_time)

        class _FakeQmp:
            def __init__(self):
                self.current_pc = 0xDEADBEEF
                self.stop_pcs = list(stop_pcs)
                self.running = False  # boot_z8_any_firmware 返回时客体是停着的

            def command(self, name, **kwargs):
                if name == "cont":
                    state["trace"].append("cont")
                    self.running = True
                elif name == "stop":
                    state["trace"].append("stop")
                    self.running = False
                elif name == "query-status":
                    state["clock"] += 1.0
                    state["trace"].append("query")
                    if self.stop_pcs:
                        self.current_pc = self.stop_pcs.pop(0)
                        self.running = False
                    return {
                        "running": self.running,
                        "status": "running" if self.running else "debug",
                    }
                elif name == "qom-get" and kwargs.get("property") == "serial-state":
                    return serial_state
                return {}

            def hmp(self, _cmd, cpu):
                pc = self.current_pc if cpu == 0 else 0x40000000
                return f"PC={pc:016x} SP=00000000"

        class _FakeGuest:
            def __init__(self, *, firmware, binary, raw, out, card, scanout_live=None):
                state["guest_ctor"] = {
                    "firmware": firmware,
                    "binary": binary,
                    "raw": raw,
                    "out": Path(out),
                    "card": card,
                    "scanout_live": scanout_live,
                }
                self.qmp = _FakeQmp()
                self.out = Path(out)

            def __enter__(self):
                self.out.mkdir(parents=True, exist_ok=True)
                if stderr_content:
                    (self.out / "stderr.log").write_text(
                        stderr_content, encoding="utf-8"
                    )
                return self

            def __exit__(self, *_args):
                return False

            def rsp(self, cmd: str, **_kwargs):
                state["trace"].append(f"rsp:{cmd}")
                return "OK"

            def read_bytes(self, addr: int, size: int) -> bytes:
                assert nf_ctrl_reads is not None
                assert (addr, size) == (smoke_mod.NF_CTRL_VA, smoke_mod.NF_CTRL_SIZE)
                state["trace"].append("read")
                idx = min(state["read_idx"], len(nf_ctrl_reads) - 1)
                state["read_idx"] += 1
                return nf_ctrl_reads[idx]

        fake_z8_lab = types.ModuleType("z8_lab")
        fake_z8_lab.Z8LabGuest = _FakeGuest
        fake_z8_lab.BUTTON_OFFSETS = {"menu": 0x43}

        def _fake_boot(g, progress):
            state["trace"].append("boot")
            progress("启动固件核心 (6/6)")
            return dict(state["boot_bindings"])

        fake_z8_lab.boot_z8_any_firmware = _fake_boot

        class _FakeSpiWritePeer:
            def __init__(self, _g, *, channel, wire_bits):
                state["spi_ctor"].append((channel, wire_bits))

            def clock_if_ready(self, sampled):
                state["spi_clocked"].append(sampled["channel"])
                return False

        fake_z8_lab.FastSpiWritePeer = _FakeSpiWritePeer

        def _fake_fast_pgi_save(guest, _stem, address, length):
            return guest.read_bytes(address, length)

        fake_z8_lab._fast_pgi_save = _fake_fast_pgi_save
        state["fake_lab"] = fake_z8_lab

        class _FakeMcuPeer:
            def __init__(
                self, _g, *, bindings, limit_frames, config_reply, all_mode_replies
            ):
                state["peer"] = self
                state["peer_ctor"] = {
                    "bindings": bindings,
                    "limit_frames": limit_frames,
                    "config_reply": config_reply,
                    "all_mode_replies": all_mode_replies,
                }
                self.record = {"limit_frames": limit_frames, "tx": [], "rx": [], "events": []}

            def handle(self):
                return False  # MCU 边界没有命中

            def clock_if_ready(self, _channels):
                state["mcu_clock_calls"] += 1
                return False

            def queue_reply(self, wire):
                state["peer_base_replies"].append(wire)

            def close(self):
                state["peer_closed"] = True

        fake_service = types.ModuleType("service_z9_mcu")
        fake_service.Peer = _FakeMcuPeer
        fake_service.save = "original save"
        state["fake_service"] = fake_service

        def _fake_ccomp_queue_reply(peer, wire):
            state["ccomp_offers"].append((peer, wire))
            return state["ccomp_returns"]

        fake_ccomp = types.ModuleType("ccomp_command_peer")
        fake_ccomp.queue_reply = _fake_ccomp_queue_reply

        class _FakeClockPeer:
            def __init__(self, _g):
                pass

            def tick(self):
                state["ticks"] += 1

        fake_props = types.ModuleType("z8_properties")
        fake_props.make_boundary_peer = _FakeClockPeer

        monkeypatch.setattr(smoke_mod, "_import_lab", lambda: fake_z8_lab)
        for name, mod in (
            ("service_z9_mcu", fake_service),
            ("ccomp_command_peer", fake_ccomp),
            ("z8_properties", fake_props),
        ):
            monkeypatch.setitem(sys.modules, name, mod)

    # 场景 1：Stopped outside 且 4 核 PC 均不在 installed，第一次观察到停机就必须失败
    state = _new_state()
    _install_fake_lab(state, stop_pcs=[0x41234560])
    with pytest.raises(RuntimeError, match="unexpected VM stop") as excinfo:
        smoke_mod.execution_probe(dummy_main, tmp_path / "probe-unknown")
    assert "cpu0=0x41234560" in str(excinfo.value)
    assert state["trace"].count("query") == 1
    assert "cont" not in state["trace"][state["trace"].index("query") :]

    # 场景 2：全部 6 个链断点命中，支持 boot_cfg_loaded 延迟就绪轮询
    def _nf_bytes(**overrides) -> bytes:
        fields = {
            "magic": smoke_mod.NF_CTRL_MAGIC,
            "boot_phase": 2,
            "safe_bypass": 0,
            "bypass_reason": smoke_mod.NF_BYPASS_NONE,
            "enabled_mask": smoke_mod.NF_MOD_ALL,
            "active_drive": 1,
        }
        return _make_nf_ctrl_bytes(**{**fields, **overrides})

    state = _new_state()
    _install_fake_lab(
        state,
        stop_pcs=list(gate_vas),
        nf_ctrl_reads=[
            _nf_bytes(boot_cfg_loaded=0x01),
            _nf_bytes(c64_status=2, boot_cfg_loaded=0x07),
        ],
    )
    res = smoke_mod.execution_probe(
        dummy_main,
        tmp_path / "probe-ok",
        card=valid_card,
        expect_active=True,
        expect_boot_cfg_mask=0x07,
    )
    assert res["nf_ctrl"]["boot_cfg_loaded"] == 0x07
    assert res["nf_ctrl"]["c64_status"] == 2
    assert res["hits"] == {hex(va): 1 for va in gate_vas}
    assert res["names_hit"] == {name: 1 for name in smoke_mod.CHAIN_GATES}
    assert res["names_unhit"] == sorted(smoke_mod.EVENT_DRIVEN)

    trace = state["trace"]
    # 引导握手之后、停机态装断点：全部 Z1 包都早于第一次 cont
    installs = [trace.index(f"rsp:Z1,{va:x},4") for va in smoke_mod.PROBE_SITES]
    assert trace.index("boot") < trace.index("stop") < min(installs)
    assert max(installs) < trace.index("cont")
    # 命中即时摘除：前 5 处命中后紧接 cont；最后一处门禁命中后到读控制块之间不再 cont
    for va in gate_vas[:-1]:
        assert trace[trace.index(f"rsp:z1,{va:x},4") + 1] == "cont"
    last_gate = trace.index(f"rsp:z1,{gate_vas[-1]:x},4")
    assert "cont" not in trace[last_gate : trace.index("read")]
    # cont 共 7 次：进门禁循环 1 次，前 5 次命中后各 1 次，带卡轮询进循环 1 次
    assert trace.count("cont") == len(gate_vas) + 1

    # 对端按 lab 的 _run_worker 构造：落盘换掉、MCU 对端的边界与上限、两个 SPI 对端、时钟每轮 tick
    assert state["fake_service"].save is state["fake_lab"]._fast_pgi_save
    assert state["guest_ctor"] == {
        "firmware": dummy_main,
        "binary": fake_qemu,
        "raw": fake_sensor,
        "out": tmp_path / "probe-ok",
        "card": valid_card.resolve(),
        "scanout_live": None,
    }
    assert state["peer_ctor"] == {
        "bindings": state["boot_bindings"],
        "limit_frames": 1024,
        "config_reply": True,
        "all_mode_replies": True,
    }
    assert state["peer"].record["limit_frames"] == 1_000_000
    assert state["spi_ctor"] == [(8, 8), (9, (9, 16))]
    assert state["peer_closed"] is True
    assert state["ticks"] == state["mcu_clock_calls"] == len(state["spi_clocked"]) // 2 > 0
    assert set(state["spi_clocked"]) == {8, 9}
    # MCU 对端的应答先交给 ccomp_command_peer，它应答了的不再交给基类
    peer = state["peer"]
    state["ccomp_returns"] = True
    peer.queue_reply(b"wire-1")
    state["ccomp_returns"] = False
    peer.queue_reply(b"wire-2")
    assert state["ccomp_offers"] == [(peer, b"wire-1"), (peer, b"wire-2")]
    assert state["peer_base_replies"] == [b"wire-2"]

    # 场景 3：V3b 旁路原因校验——NO_CARD (1) 不得冒充 SAFE_FLAG (2)
    state = _new_state()
    _install_fake_lab(
        state,
        stop_pcs=list(gate_vas),
        nf_ctrl_reads=[
            _nf_bytes(
                boot_phase=3,
                safe_bypass=1,
                bypass_reason=smoke_mod.NF_BYPASS_NO_CARD,
                enabled_mask=0,
                active_drive=0,
            )
        ],
    )
    with pytest.raises(RuntimeError, match="bypass_reason=2"):
        smoke_mod.execution_probe(
            dummy_main,
            tmp_path / "probe-wrong-bypass",
            card=valid_card,
            expect_active=False,
            expect_bypass_reason=smoke_mod.NF_BYPASS_SAFE_FLAG,
        )

    # 场景 4：active_drive == 0 时 expect_active=True 必须拒绝
    state = _new_state()
    _install_fake_lab(
        state,
        stop_pcs=list(gate_vas),
        nf_ctrl_reads=[_nf_bytes(active_drive=0)],
    )
    with pytest.raises(RuntimeError, match="expected active"):
        smoke_mod.execution_probe(
            dummy_main,
            tmp_path / "probe-bad-drive",
            card=valid_card,
            expect_active=True,
        )

    # 场景 5：stderr.log 含 panic 或 Z8_UNKNOWN 必须报错
    for bad_stderr, pat in (
        ("kernel PANIC here\n", "panic"),
        ("hit Z8_UNKNOWN\n", "Z8_UNKNOWN"),
    ):
        state = _new_state()
        _install_fake_lab(
            state, stop_pcs=list(gate_vas), stderr_content=bad_stderr
        )
        with pytest.raises(RuntimeError, match=pat):
            smoke_mod.execution_probe(dummy_main, tmp_path / f"probe-{pat.lower()}")


def _install_fake_probe_guest(
    monkeypatch, *, stop_pcs, handled=0, mcu_stops_at=None, running_first=0
) -> dict:
    """给 _probe_run_loop 装上最小假客体，返回记录状态的字典。

    假客体放在返回字典的 guest、peer、clock_peer、spi8、spi9 键下，假时钟每次
    query-status 前进 1 秒。stop_pcs 是客体依次停下的 PC：每次 query-status 弹出一个并报「不在运行」，
    弹完后一直报「在运行」；running_first 是开头报「在运行」的次数。handle() 前 handled 次
    返回 True；MCU 对端的 clock_if_ready 第 mcu_stops_at 次返回 True，表示它自己停下了客体。
    """
    import z8aio.smoke as smoke_mod

    serial_state = json.dumps([{"channel": ch} for ch in range(10)])
    state = {"clock": 0.0, "trace": [], "handled": 0, "mcu_clock_calls": 0, "ticks": 0}
    fake_time = types.SimpleNamespace(monotonic=lambda: state["clock"], sleep=lambda _s: None)
    monkeypatch.setattr(smoke_mod, "time", fake_time)

    class _Qmp:
        def __init__(self):
            self.stop_pcs = list(stop_pcs)
            self.pc = 0xDEADBEEF
            self.running = False
            self.running_first = running_first

        def command(self, name, **_kwargs):
            if name == "cont":
                state["trace"].append("cont")
                self.running = True
            elif name == "query-status":
                state["clock"] += 1.0
                state["trace"].append("query")
                if self.running_first > 0:
                    self.running_first -= 1
                    self.running = True
                elif self.stop_pcs:
                    self.pc = self.stop_pcs.pop(0)
                    self.running = False
                return {"running": self.running}
            elif name == "qom-get":
                return serial_state
            return {}

        def hmp(self, _cmd, cpu):
            pc = self.pc if cpu == 0 else 0x40000000
            return f"PC={pc:016x}"

    class _Guest:
        def __init__(self):
            self.qmp = _Qmp()

        def rsp(self, cmd, **_kwargs):
            state["trace"].append(f"rsp:{cmd}")
            return "OK"

    class _Peer:
        def handle(self):
            state["handled"] += 1
            return state["handled"] <= handled

        def clock_if_ready(self, _channels):
            state["mcu_clock_calls"] += 1
            return state["mcu_clock_calls"] == mcu_stops_at

    class _Clock:
        def tick(self):
            state["ticks"] += 1

    class _Spi:
        def clock_if_ready(self, _sampled):
            return False

    state.update(guest=_Guest(), peer=_Peer(), clock_peer=_Clock(), spi8=_Spi(), spi9=_Spi())
    return state


def _run_probe(state: dict, sites: dict, gate_vas, seconds: int):
    import z8aio.smoke as smoke_mod

    return smoke_mod._probe_run_loop(
        state["guest"],
        state["peer"],
        sites,
        gate_vas,
        seconds,
        clock=state["clock_peer"],
        spi8=state["spi8"],
        spi9=state["spi9"],
    )


def test_probe_run_loop_returns_when_the_budget_ends_with_a_gate_unhit(monkeypatch):
    """时限到了还有门禁位点没命中：循环不抛错，正常返回，该位点仍装着断点且没有命中。"""
    sites = {0x1000: "hit-early", 0x2000: "gate-late", 0x3000: "event"}
    state = _install_fake_probe_guest(monkeypatch, stop_pcs=[0x1000])

    hits, installed = _run_probe(state, sites, {0x1000, 0x2000}, 4)

    assert hits == {0x1000: 1}
    assert installed == {0x2000, 0x3000}
    assert state["clock"] == 4.0  # 时限用完才返回
    assert state["trace"].count("rsp:z1,1000,4") == 1
    assert not any(t.startswith("rsp:z1,2000") for t in state["trace"])
    assert state["trace"].count("cont") == 2  # 进循环 1 次，命中后 1 次


def test_probe_run_loop_counts_a_hit_that_coincides_with_an_mcu_boundary(monkeypatch):
    """停机与 MCU 边界同时发生（handle 返回 True）：照样读 PC、计数并当场摘断点。"""
    sites = {0x1000: "a", 0x2000: "b"}
    state = _install_fake_probe_guest(monkeypatch, stop_pcs=[0x1000, 0x2000], handled=2)

    hits, installed = _run_probe(state, sites, set(sites), 30)

    assert hits == {0x1000: 1, 0x2000: 1}
    assert installed == set()
    assert state["handled"] == 2
    assert state["clock"] == 2.0  # 门禁齐了就退出，不等到时限
    assert state["trace"][state["trace"].index("rsp:z1,1000,4") + 1] == "cont"
    assert state["trace"][-1] == "rsp:z1,2000,4"  # 末处命中后不再 cont
    assert state["trace"].count("cont") == 2


def test_probe_run_loop_tolerates_the_stop_the_mcu_peer_causes(monkeypatch):
    """MCU 对端自己停下客体之后的那次停机不算意外，只豁免紧接着的一次。"""
    sites = {0x1000: "a"}
    # 对端没停过客体：PC 不在表里的停机立刻报错
    state = _install_fake_probe_guest(monkeypatch, stop_pcs=[0x41234560])
    with pytest.raises(RuntimeError, match="unexpected VM stop"):
        _run_probe(state, sites, set(sites), 5)

    state = _install_fake_probe_guest(
        monkeypatch, stop_pcs=[0x41234560], mcu_stops_at=1, running_first=1
    )
    hits, installed = _run_probe(state, sites, set(sites), 5)
    assert hits == {} and installed == set(sites)
    queries = [i for i, t in enumerate(state["trace"]) if t == "query"]
    assert state["trace"][queries[1] + 1] == "cont"  # 第二次 query 报停机，照常 cont
    assert state["trace"].count("cont") == 2
    assert state["clock"] == 5.0

    # 豁免只有一次：对端停客体之后再来一次 PC 不在表里的停机，照样报错
    state = _install_fake_probe_guest(
        monkeypatch, stop_pcs=[0x41234560, 0x41234568], mcu_stops_at=1, running_first=1
    )
    with pytest.raises(RuntimeError, match="unexpected VM stop") as excinfo:
        _run_probe(state, sites, set(sites), 5)
    assert "cpu0=0x41234568" in str(excinfo.value)


def test_stop_lab_skips_signals_when_exited(monkeypatch):
    """_stop_lab 不得对已退出进程调用 os.killpg，仍在运行时才依次发 SIGTERM、SIGKILL。"""
    import z8aio.smoke as smoke_mod

    killpg_calls: list[tuple[int, int]] = []
    monkeypatch.setattr(smoke_mod.os, "killpg", lambda pid, sig: killpg_calls.append((pid, sig)))

    class _ExitedProc:
        pid = 42424

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    smoke_mod._stop_lab(_ExitedProc(), None, None)
    assert killpg_calls == []

    class _StubbornProc:
        pid = 51515

        def __init__(self):
            self.alive = True
            self.wait_calls = 0

        def poll(self):
            return None if self.alive else -9

        def wait(self, timeout=None):
            self.wait_calls += 1
            if self.wait_calls == 1:
                raise subprocess.TimeoutExpired("qemu", timeout or 1)
            self.alive = False
            return -9

    proc = _StubbornProc()
    smoke_mod._stop_lab(proc, None, None)
    assert killpg_calls == [(51515, signal.SIGTERM), (51515, signal.SIGKILL)]
    assert proc.wait_calls == 2


WALK_PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 8

# 假巡检 lab：真实子进程 + 回环 HTTP 服务，按剧本（script.json）回 /api/status、/api/key、
# /api/screenshot.png、/api/stop。每次请求追加一行到 calls.log，按键事件在按键入队后的
# 第二拍状态里出现，同拍 peer.pending_actions 清零、diag.menu.page_id 换成该键的页面。
# 就绪后 raw_frames 一直是 9（实时取景在菜单里关闭），lcd_frames 每拍加 4。
FAKE_WALK_LAB = r'''
import argparse
import json
import os
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ap = argparse.ArgumentParser()
for flag in ("--main", "--qemu", "--raw", "--output", "--card", "--card-mode", "--lang"):
    ap.add_argument(flag)
ap.add_argument("--reuse-card", action="store_true")
ap.add_argument("--port", type=int)
args = ap.parse_args()
out = Path(args.output)
(out / "session-001").mkdir(parents=True, exist_ok=True)
(out / "session-001" / "stderr.log").write_text("Z8_150C_STOP cpu=0 ok\n")
(out / "argv.json").write_text(json.dumps(sys.argv[1:]))
(out / "lab.pid").write_text(str(os.getpid()))
# 剧本（script.json，与本脚本同目录）：
#   reject_key：/api/key 对这个键回 400 {"error": "unknown key: ..."}；
#   drop_key：这个键被接受，但 events 里永不出现它的按键事件；
#   screenshot 为 "404"：/api/screenshot.png 回 404 {"error": "尚无画面"}；
#   status_extra：并入每拍就绪状态的键（如 {"z8_unk": 1}）。
script = json.loads(Path(__file__).with_name("script.json").read_text())
PAGES = {"menu": 0x5D5, "ok": 0x5D6, "left": 0x5D7, "down": 0x5D8}
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 8
lock = threading.Lock()
st = {
    "calls": 0, "vt": 10.0, "lcd": 0, "pending": 0, "fresh": False,
    "page": 0, "deliver": None,
    "events": [{"ts": "10:00:00", "kind": "boot", "msg": "引导完成"}],
}


def log_call(name):
    with lock:
        with (out / "calls.log").open("a", encoding="utf-8") as fh:
            fh.write(name + "\n")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, "application/json", json.dumps(obj).encode())

    def do_GET(self):
        if self.path == "/api/status":
            log_call("status")
            with lock:
                st["calls"] += 1
                calls = st["calls"]
                if calls == 1:  # 第一次采样时还没引导完，没有 peer 与 diag
                    payload = {"booted": False, "ready": False, "phase": "启动中..."}
                else:
                    st["vt"] = round(st["vt"] + 0.5, 2)
                    if calls > 2:
                        st["lcd"] += 4
                    if st["pending"]:
                        if st["fresh"]:  # 按键刚入队：事件未出现，动作排着 3 个
                            st["fresh"] = False
                        else:  # 按键已按下并释放
                            st["pending"] = 0
                            key, st["deliver"] = st["deliver"], None
                            if key:
                                st["events"].append({
                                    "ts": "10:00:%02d" % calls, "kind": "key",
                                    "msg": "按键: %s (hold=0.25s vT)" % key,
                                })
                                st["page"] = PAGES[key]
                    payload = {
                        "booted": True, "ready": calls > 2, "error": None,
                        "phase": "运行中 · 菜单" if st["page"] else "运行中 · 取景",
                        "virtual_s": st["vt"], "wall_s": calls // 2,
                        "raw_frames": 9, "lcd_frames": st["lcd"],
                        "z8_unk": 0, "z9_unk": 0, "panics": 0,
                        "diag": {"menu": {"page_id": st["page"], "page_name": "Page"}},
                        "peer": {"pending_actions": st["pending"]},
                        "events": list(st["events"]),
                    }
                    payload.update(script.get("status_extra") or {})
            self._json(200, payload)
        elif self.path == "/api/screenshot.png":
            log_call("screenshot")
            if script.get("screenshot") == "404":
                self._json(404, {"error": "尚无画面"})
            else:
                self._send(200, "image/png", PNG)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        # 先读完请求体再回应：带着未读数据关连接会让客户端收到 RST 而不是 200
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if self.path == "/api/key":
            key = body.get("key")
            log_call("key " + json.dumps(body))
            if key == script.get("reject_key"):
                self._json(400, {"error": "unknown key: %s" % key})
                return
            with lock:
                st["pending"] = 3
                st["fresh"] = True
                st["deliver"] = None if key == script.get("drop_key") else key
            self._json(200, {"ok": True})
        elif self.path == "/api/stop":
            log_call("stop")
            self._json(200, {"ok": True})
        else:
            self._json(404, {"error": "not found"})


def on_sigint(sig, frame):
    (out / "stopped.json").write_text(
        json.dumps({"stopped": True, "pid": os.getpid(), "sid": os.getsid(0)})
    )
    raise SystemExit(0)


signal.signal(signal.SIGINT, on_sigint)
HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
'''


def _install_fake_walk_lab(case: Path, monkeypatch, **script) -> None:
    """在 case 下装上假巡检 lab 与剧本，缩短采样间隔。"""
    import z8aio.smoke as smoke_mod

    case.mkdir(parents=True, exist_ok=True)
    _install_fake_lab(case, monkeypatch, FAKE_WALK_LAB)
    (case / "lab" / "script.json").write_text(json.dumps(script), encoding="utf-8")
    monkeypatch.setattr(smoke_mod, "LAB_POLL_INTERVAL", 0.05)
    monkeypatch.setattr(smoke_mod, "LAB_KEY_POLL_INTERVAL", 0.01)


def _walk_case(tmp_path: Path, name: str) -> tuple[Path, Path, Path]:
    """建一个巡检用例目录，返回 (main, card, out_dir)；out_dir 预先放一个旧文件。"""
    case = tmp_path / name
    case.mkdir()
    main = case / "main.main"
    main.write_bytes(b"\x00" * 16)
    card = _make_minimal_exfat_card(case / "valid.raw")
    out = case / "out"
    out.mkdir()
    (out / "stale.txt").write_text("x", encoding="utf-8")
    return main, card, out


def _walk_calls(out: Path) -> list[str]:
    return (out / "calls.log").read_text(encoding="utf-8").splitlines()


def test_menu_walk_smoke_posts_keys_waits_events_and_saves_png(tmp_path, monkeypatch):
    """每键 POST /api/key（体 {"key", "hold_s": 0.25}），等 events 出现该键、动作清零、virtual_s 前进 >= 1.0，
    记录 diag.menu.page_id；末键后取 /api/screenshot.png 存 final.png，再 POST /api/stop、SIGINT，写 result.json。"""
    import z8aio.smoke as smoke_mod

    _install_fake_walk_lab(tmp_path, monkeypatch)
    main, card, out = _walk_case(tmp_path, "case")

    smoke = smoke_mod.menu_walk_smoke(main, out, card=card, buttons=("menu", "ok"), seconds=60)

    assert [e["key"] for e in smoke.result["key_events"]] == ["menu", "ok"]
    # 页面 id 取自按键已落地的那一拍：取早了会是上一页（0 与 0x5D5）
    assert [e["page_id"] for e in smoke.result["key_events"]] == [0x5D5, 0x5D6]
    vts = [e["virtual_s"] for e in smoke.result["key_events"]]
    assert vts[1] > vts[0]
    assert smoke.result["final_png"] == str(out / "final.png")
    assert (out / "final.png").read_bytes() == WALK_PNG
    assert set(smoke.result) == {
        "gates", "status_samples", "lab_stopped", "exit_code", "stderr_log", "key_events", "final_png",
    }
    assert smoke.result["gates"] == {name: True for name in smoke.result["gates"]}
    assert len(smoke.result["gates"]) == 12
    assert smoke.result["lab_stopped"] is True and smoke.result["exit_code"] == 0
    assert "Z8_150C_STOP" in smoke.stderr
    assert json.loads((out / "result.json").read_text(encoding="utf-8")) == smoke.result
    assert not (out / "stale.txt").exists()  # 已有的 out_dir 先清空

    samples = smoke.result["status_samples"]
    assert samples[0]["booted"] is False and "peer" not in samples[0]
    assert samples[-1]["ready"] is True and samples[-1]["diag"]["menu"]["page_id"] == 0x5D6
    assert all(later["t"] >= earlier["t"] for earlier, later in itertools.pairwise(samples))
    # 剧本里实时取景在就绪后关闭（raw_frames 一直是 9），LCD 一直在刷。巡检的 frames_advancing
    # 只比 lcd_frames，所以 12 项全过；同一组快照按引导冒烟的默认（两项都比）判，它不过。
    last = samples[-1]
    assert {s["raw_frames"] for s in samples if s.get("ready")} == {9}
    assert all(last["lcd_frames"] > s["lcd_frames"] for s in samples[-4:-1])
    with pytest.raises(RuntimeError, match="frames_advancing") as excinfo:
        smoke_mod._validate_lab_run(out, samples, 0, process_stderr="")
    assert str(excinfo.value).splitlines()[0] == "lab boot smoke gates failed: frames_advancing"
    assert smoke_mod._validate_lab_run(
        out, samples, 0, process_stderr="", advancing_keys=("lcd_frames",)
    ) == smoke.result["gates"]

    # 请求顺序与请求体：两键、截图、停止；每键之后、下一个动作之前至少读了两拍状态
    segments: list[list[str]] = [[]]
    for call in _walk_calls(out):
        if call == "status":
            segments[-1].append(call)
        else:
            segments.append([call])
    assert [seg[0] for seg in segments[1:]] == [
        'key {"key": "menu", "hold_s": 0.25}',
        'key {"key": "ok", "hold_s": 0.25}',
        "screenshot",
        "stop",
    ]
    assert len(segments[1]) >= 2 and len(segments[2]) >= 3  # 末键后还多等一拍（settle）

    argv = json.loads((out / "argv.json").read_text(encoding="utf-8"))
    port = int(argv[argv.index("--port") + 1])
    assert argv == smoke_mod._lab_command(main.resolve(), out.resolve(), port, card.resolve())[2:]
    assert argv[argv.index("--card") + 1] == str(card.resolve()) and "--reuse-card" in argv
    stopped = json.loads((out / "stopped.json").read_text(encoding="utf-8"))
    assert stopped["sid"] == stopped["pid"]  # start_new_session=True
    lab_pid = int((out / "lab.pid").read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(lab_pid, 0)  # lab 已退出并被回收


def test_menu_walk_smoke_rejects_unknown_key_response(tmp_path, monkeypatch):
    """/api/key 回 400（unknown key）时抛 RuntimeError 带状态码与正文，发过 /api/stop，不取截图。"""
    import z8aio.smoke as smoke_mod

    _install_fake_walk_lab(tmp_path, monkeypatch, reject_key="menu")
    main, card, out = _walk_case(tmp_path, "case")

    with pytest.raises(RuntimeError, match=r"POST /api/key.*\(400\).*unknown key: menu") as excinfo:
        smoke_mod.menu_walk_smoke(main, out, card=card, buttons=("menu", "ok"), seconds=60)
    assert "key 1/2" in str(excinfo.value)
    calls = [c for c in _walk_calls(out) if c != "status"]
    assert calls[0].startswith("key ") and calls[-1] == "stop" and "screenshot" not in calls
    assert not (out / "result.json").exists()
    lab_pid = int((out / "lab.pid").read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(lab_pid, 0)


def test_menu_walk_smoke_gate_failures(tmp_path, monkeypatch):
    """按键事件不出现时超时并停进程；lab 门禁、final.png、expect_final_page 在停进程后判定，result.json 照写。"""
    import z8aio.smoke as smoke_mod

    # 1. 按键被接受但事件一直不出现：到按键时限抛 RuntimeError，消息带末拍状态，发过 /api/stop
    _install_fake_walk_lab(tmp_path / "drop", monkeypatch, drop_key="ok")
    monkeypatch.setattr(smoke_mod, "LAB_KEY_WAIT", 0.3)
    main, card, out = _walk_case(tmp_path / "drop", "case")
    with pytest.raises(RuntimeError, match=r"timed out waiting for key 2/2 \(ok\)") as excinfo:
        smoke_mod.menu_walk_smoke(main, out, card=card, buttons=("menu", "ok"), seconds=60)
    assert "pending_actions=0" in str(excinfo.value) and "page_id=0x5d5" in str(excinfo.value)
    assert _walk_calls(out)[-1] == "stop" and not (out / "result.json").exists()

    def _run_failing(name: str, **script):
        expect_final_page = script.pop("expect_final_page", None)
        _install_fake_walk_lab(tmp_path / name, monkeypatch, **script)  # 每个剧本一个假 lab
        monkeypatch.setattr(smoke_mod, "LAB_KEY_WAIT", 60.0)
        main, card, out = _walk_case(tmp_path / name, "case")
        with pytest.raises(RuntimeError) as excinfo:
            smoke_mod.menu_walk_smoke(
                main, out, card=card, buttons=("menu", "ok"), seconds=60,
                expect_final_page=expect_final_page,
            )
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        assert result["lab_stopped"] is True and result["exit_code"] == 0
        assert [e["key"] for e in result["key_events"]] == ["menu", "ok"]
        return out, result, str(excinfo.value)

    # 2. 十二项 lab 门禁同样作用于巡检的停止前快照
    out, result, msg = _run_failing("unknown", status_extra={"z8_unk": 1})
    assert "no_unknown" in msg and result["gates"]["no_unknown"] is False

    # 3. 截图 404：final.png 缺失
    out, result, msg = _run_failing("noshot", screenshot="404")
    assert "final screenshot" in msg and not (out / "final.png").exists()
    assert result["final_png"] == str(out / "final.png")

    # 4. 末键后的页面 id 与 expect_final_page 不符
    out, result, msg = _run_failing("page", expect_final_page=0x5D5)
    assert "final menu page mismatch" in msg and "got 0x5d6, expected 0x5d5" in msg
    assert (out / "final.png").is_file()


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


def test_build_r31_card_utf16_code_units_and_illegal_names():
    """_exfat_entry_set 按 UTF-16LE 码元切分并拦截非法字符、点名与超长文件名。"""
    mod = _load_build_r31_card()

    # 14 个 BMP + 1 个辅助平面 emoji（2 个 UTF-16 码元）= 16 码元 -> 2 个 0xC1，共 128 B
    name = "a" * 14 + "\U0001f600"
    es = mod._exfat_entry_set(name, 0x20, 4, 10)
    assert len(es) == 128
    assert len(es) % 32 == 0
    assert es[1] == 3  # 1 Stream Extension + 2 File Name entries
    assert es[35] == 16  # 16 UTF-16 code units
    parsed, _ = mod._scan_dir_entries(es + b"\x00" * 32)
    assert parsed[name.upper()]["name"] == name

    # 255 码元合法，256 码元（含代理对）拒绝
    assert mod._exfat_entry_set("x" * 255, 0x20, 4, 1)[35] == 255
    with pytest.raises(ValueError, match="1..255"):
        mod._exfat_entry_set("x" * 256, 0x20, 4, 1)
    with pytest.raises(ValueError, match="1..255"):
        mod._exfat_entry_set("\U0001f600" * 128, 0x20, 4, 1)

    for bad_name in (
        "",
        ".",
        "..",
        "a/b",
        "a\\b",
        "a:b",
        "a*b",
        "a?b",
        'a"b',
        "a<b",
        "a>b",
        "a|b",
        "a\x00b",
        "a\x1fb",
    ):
        with pytest.raises(ValueError):
            mod._exfat_entry_set(bad_name, 0x20, 4, 1)


def test_build_r31_card_sparse_copy_rejects_same_file_and_non_regular_and_handles_dangling_link(
    tmp_path,
):
    """sparse_copy_card 与 build_card 拒绝源目标相同与目录/FIFO，且允许覆盖悬空符号链接。"""
    mod = _load_build_r31_card()

    tpl = _make_minimal_exfat_card(tmp_path / "template.raw")
    payload = tpl.read_bytes()

    with pytest.raises(ValueError, match="itself"):
        mod.sparse_copy_card(tpl, tpl)
    assert tpl.is_file() and tpl.read_bytes() == payload

    with pytest.raises(ValueError, match="itself"):
        mod.build_card(tpl, {"FENESTRA": {}}, template=tpl, verify=False)
    assert tpl.is_file() and tpl.read_bytes() == payload

    # 拒绝目录与 FIFO
    out_dir = tmp_path / "existing-dir"
    out_dir.mkdir()
    with pytest.raises(ValueError, match="non-regular"):
        mod.sparse_copy_card(tpl, out_dir)
    with pytest.raises(ValueError, match="non-regular"):
        mod.build_card(out_dir, {"FENESTRA": {}}, template=tpl, verify=False)

    fifo = tmp_path / "target.fifo"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="non-regular"):
        mod.sparse_copy_card(tpl, fifo)
    with pytest.raises(ValueError, match="non-regular"):
        mod.build_card(fifo, {"FENESTRA": {}}, template=tpl, verify=False)

    # 指向源模板的符号链接拒绝，悬空符号链接允许覆盖
    link = tmp_path / "alias.raw"
    try:
        link.symlink_to(tpl)
    except OSError as exc:
        if os.name == "nt" and getattr(exc, "winerror", None) == 1314:
            pytest.skip(f"Windows 符号链接测试需要开发者模式或管理员权限：{exc}")
        raise
    with pytest.raises(ValueError, match="itself"):
        mod.sparse_copy_card(tpl, link)
    assert tpl.is_file() and tpl.read_bytes() == payload

    dangling = tmp_path / "dangling.raw"
    dangling.symlink_to(tmp_path / "nonexistent-target.raw")
    mod.sparse_copy_card(tpl, dangling, overwrite=True)
    assert not dangling.is_symlink()
    assert dangling.read_bytes() == payload


def test_build_r31_card_transactional_put_tree_and_atomic_build_card(tmp_path):
    """exfat_put_tree 中途抛错对原卡零写入；build_card 失败保留既有 output 并清理临时文件。"""
    mod = _load_build_r31_card()

    card = _make_minimal_exfat_card(tmp_path / "tx.raw")
    mod.exfat_put_tree(card, "CUSTOM_SOUND", {"SUB": {}})
    before = card.read_bytes()

    # 先合并进已有子目录写入 ok.bin，随后同批次重复项触发 ValueError
    with pytest.raises(ValueError, match="duplicate"):
        mod.exfat_put_tree(
            card,
            "CUSTOM_SOUND",
            {"SUB": {"ok.bin": b"hello"}, "dup.txt": b"1", "DUP.TXT": b"2"},
        )
    assert card.read_bytes() == before

    # build_card 原子替换：失败时原有 output 字节不变，且不遗留 .tmp 文件
    tpl = _make_minimal_exfat_card(tmp_path / "tpl.raw")
    output = tmp_path / "final.raw"
    output.write_bytes(b"precious-previous-card")
    with pytest.raises(ValueError, match="duplicate"):
        mod.build_card(
            output,
            {"FENESTRA": {"a.txt": b"1", "A.TXT": b"2"}},
            template=tpl,
            verify=False,
        )
    assert output.read_bytes() == b"precious-previous-card"
    leftovers = [p for p in tmp_path.iterdir() if ".tmp." in p.name]
    assert leftovers == []


def test_build_r31_card_alloc_wraps_around_fragmented_bitmap(tmp_path):
    """alloc(n) 首轮扫描越过孤立空簇后，后续小分配必须能回扫命中前端空闲簇。"""
    mod = _load_build_r31_card()

    card = _make_minimal_exfat_card(tmp_path / "frag.raw")
    # 先建好 FENESTRA（占簇 4），再把位图设成：c2..4 已用、c5 空闲、c6 已用、c7..8 空闲、c9..17 已用
    info_init = mod.exfat_put_tree(card, "FENESTRA", {})
    assert info_init["first_cluster"] == 4

    img = bytearray(card.read_bytes())
    bm_off = 512 + 2 * 512  # part=512, heap=2
    # 位 idx = cluster - 2：
    # c2(0)=1, c3(1)=1, c4(2)=1, c5(3)=0, c6(4)=1, c7(5)=0, c8(6)=0, c9(7)=1 -> 0b10010111 = 0x97
    # c10..c17(8..15) 全部已用 -> 0xFF
    img[bm_off] = 0x97
    img[bm_off + 1] = 0xFF
    card.write_bytes(bytes(img))

    # big.bin 需 2 簇 -> 跳过 c5，分配 c7..c8，nxt=9；small.bin 需 1 簇 -> 9..17 全满，回扫命中 c5
    info = mod.exfat_put_tree(
        card, "FENESTRA", {"big.bin": b"B" * 1024, "small.bin": b"S"}
    )
    assert info["files"] == {"FENESTRA/big.bin": 1024, "FENESTRA/small.bin": 1}
    with card.open("rb") as fh:
        fh.seek(info["cluster_offset"])
        entries, _ = mod._scan_dir_entries(fh.read(info["cluster_size"]))
    assert entries["BIG.BIN"]["first_cluster"] == 7
    assert entries["SMALL.BIN"]["first_cluster"] == 5


def test_build_r31_card_put_tree_validates_mbr_vbr_and_bitmap(tmp_path):
    """exfat_put_tree 拒绝坏分区类型、越界分区、缺 VBR 0x55AA、非法位移与跨簇位图。"""
    mod = _load_build_r31_card()
    good = _make_minimal_exfat_card(tmp_path / "good-vbr.raw")
    base = good.read_bytes()

    def _case(name: str, mutate, match: str) -> None:
        buf = bytearray(base)
        mutate(buf)
        p = tmp_path / name
        p.write_bytes(bytes(buf))
        with pytest.raises(ValueError, match=match):
            mod.exfat_put_tree(p, "FENESTRA", {})

    _case("bad-ptype.raw", lambda b: b.__setitem__(0x1C2, 0x0B), "0x07")
    _case("zero-secs.raw", lambda b: struct.pack_into("<I", b, 0x1CA, 0), "partition 1")
    _case("trunc-part.raw", lambda b: struct.pack_into("<I", b, 0x1CA, 999), "exceeds file size")
    _case("no-vbr-aa.raw", lambda b: b.__setitem__(slice(512 + 510, 512 + 512), b"\x00\x00"), "not exFAT")
    _case("bad-shift-s.raw", lambda b: b.__setitem__(512 + 108, 8), "shift geometry")
    _case("bad-shift-sum.raw", lambda b: b.__setitem__(512 + 109, 20), "shift geometry")
    _case(
        "multi-cluster-bm.raw",
        lambda b: struct.pack_into("<Q", b, 512 + 3 * 512 + 24, 1024),
        "bitmap length",
    )


def test_build_r31_card_verify_catalog_case_insensitive_and_dirty_template(tmp_path):
    """verify_card_catalog 大小写不敏感匹配，并拦截被注入顶层目录下的多余文件。"""
    mod = _load_build_r31_card()

    card = _make_minimal_exfat_card(tmp_path / "cat.raw")
    # 模拟模板自有 DCIM/ 与 CUSTOM_SOUND/，再以小写 custom_sound 合并写入
    mod.exfat_put_tree(card, "DCIM", {"keep.jpg": b"baseline"})
    mod.exfat_put_tree(card, "CUSTOM_SOUND", {})
    mod.exfat_put_tree(card, "custom_sound", {"Beep.wav": b"wave-data"})
    mod.exfat_put_tree(card, "FENESTRA", {"SAFE.FLAG": b"SAFE\n"})

    # 1. 小写 custom_sound 可匹配盘上 CUSTOM_SOUND，且不受模板自有 DCIM/ 干扰
    rows = mod.verify_card_catalog(
        card,
        {"custom_sound"},
        {"custom_sound/beep.wav": b"wave-data"},
    )
    assert any(r["path"] == "CUSTOM_SOUND/Beep.wav" for r in rows)

    # 2. 期望空 FENESTRA/ 时，盘上残留 SAFE.FLAG 必须被识别为多余文件并拦截
    with pytest.raises(RuntimeError, match="unexpected entries.*SAFE.FLAG"):
        mod.verify_card_catalog(card, {"FENESTRA"}, {})


def test_build_r31_card_reports_missing_exfat_card_module(tmp_path, monkeypatch):
    """refs/z8-qemu-ycx81 未检出时报带 git submodule update --init 提示的 RuntimeError，不是 AttributeError。"""
    mod = _load_build_r31_card()
    monkeypatch.setattr(mod, "Z8Q_LAB", tmp_path / "no-lab")
    with pytest.raises(RuntimeError, match="exfat_card.py.*git submodule update --init"):
        mod.verify_card_catalog(tmp_path / "x.raw", set(), {})


def test_build_r31_card_verify_catalog_rejects_missing_card(tmp_path):
    """卡文件不存在时核对直接报错，不因为目录表为空而通过。"""
    mod = _load_build_r31_card()
    with pytest.raises(ValueError, match="regular card file required"):
        mod.verify_card_catalog(tmp_path / "absent.raw", set(), {})


def test_build_r31_card_verify_catalog_zero_byte_rule(tmp_path):
    """0 字节文件要求 cluster 为 0 且 NoFatChain 没有置位；盘上标志不对时核对拦下。"""
    mod = _load_build_r31_card()
    card = _make_minimal_exfat_card(tmp_path / "zero.raw")
    mod.exfat_put_tree(card, "FENESTRA", {"EMPTY.BIN": b"", "SAFE.FLAG": b"SAFE\n"})
    expected = {"FENESTRA/EMPTY.BIN": b"", "FENESTRA/SAFE.FLAG": b"SAFE\n"}

    rows = mod.verify_card_catalog(card, {"FENESTRA"}, expected)
    row = next(r for r in rows if r["path"] == "FENESTRA/EMPTY.BIN")
    assert row["cluster"] == 0 and row["no_fat_chain"] is False

    # 把 EMPTY.BIN 的 Stream Extension flags 改成 0x03（NoFatChain 置位），核对必须报错
    img = card.read_bytes()
    ss = 1 << img[512 + 108]
    sc = ss << img[512 + 109]
    heap, _count, root = struct.unpack_from("<III", img, 512 + 88)

    def cluster_off(c: int) -> int:
        return 512 + heap * ss + (c - 2) * sc

    root_entries, _ = mod._scan_dir_entries(img[cluster_off(root) : cluster_off(root) + sc])
    fen_off = cluster_off(root_entries["FENESTRA"]["first_cluster"])
    inner, _ = mod._scan_dir_entries(img[fen_off : fen_off + sc])
    with card.open("r+b") as f:
        f.seek(fen_off + inner["EMPTY.BIN"]["offset"] + 33)
        f.write(b"\x03")
    with pytest.raises(RuntimeError, match="invalid cluster/flags"):
        mod.verify_card_catalog(card, {"FENESTRA"}, expected)


def test_build_r31_card_cli_mutex_and_generator_limits():
    """CLI --preset 与自定义参数互斥；LUT/WAV 生成器按上游规格限制参数范围。"""
    mod = _load_build_r31_card()

    for bad_argv in (
        ["--preset", "fen-empty", "--empty-fenestra"],
        ["--preset", "fen-empty", "--safe-flag"],
        ["--preset", "all", "--add-file", "FENESTRA/a.bin=/dev/null"],
    ):
        with pytest.raises(SystemExit) as excinfo:
            mod.main(bad_argv)
        assert excinfo.value.code == 2

    # LUT grid 范围 [2, 33]
    for bad_grid in (0, 1, -3, 34, True, 9.5):
        with pytest.raises(ValueError, match="grid"):
            mod.make_warmfilm_3d_cube(bad_grid)
    assert b"LUT_3D_SIZE 2\n" in mod.make_warmfilm_3d_cube(2)
    cube_33 = mod.make_warmfilm_3d_cube(33)
    assert b"LUT_3D_SIZE 33\n" in cube_33 and len(cube_33) < 2 * 1024 * 1024

    # WAV 时长 (0, 1.5] 与频率 (0, 24000)
    for bad_dur in (0, -0.1, 1.51, 2.0, float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="duration_s"):
            mod.make_test_wav(duration_s=bad_dur)
    for bad_freq in (0, -100.0, 24000.0, 25000.0, float("nan"), float("inf"), True):
        with pytest.raises(ValueError, match="freq_hz"):
            mod.make_test_wav(freq_hz=bad_freq)
    wav_max = mod.make_test_wav(duration_s=1.5, freq_hz=1000.0)
    assert len(wav_max) <= 288_000 + 64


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


def test_build_r31_card_verify_fsck_flags_bounds_and_fallback(tmp_path, monkeypatch):
    """verify_card_fsck 传 -n -v、校验分区越界，并在 ENOTSUP 时回落整分区读取。"""
    mod = _load_build_r31_card()
    card = _make_minimal_exfat_card(tmp_path / "fallback.raw")
    expected_part = card.read_bytes()[512:]
    captured = {}

    def fake_lseek(_fd, _offset, _whence):
        raise OSError(errno.ENOTSUP, "SEEK_DATA unsupported")

    def fake_run(cmd, **_kwargs):
        captured["cmd"] = list(cmd)
        captured["part_bytes"] = Path(cmd[-1]).read_bytes()
        return subprocess.CompletedProcess(cmd, 0, stdout="fsck ok\n", stderr="")

    monkeypatch.setattr(mod.os, "lseek", fake_lseek)
    monkeypatch.setattr(mod, "_find_fsck_exfat", lambda: "/usr/sbin/fsck.exfat")
    monkeypatch.setattr(mod.subprocess, "run", fake_run)

    out = mod.verify_card_fsck(card)
    assert out == "fsck ok"
    assert captured["cmd"][:3] == ["/usr/sbin/fsck.exfat", "-n", "-v"]
    assert captured["part_bytes"] == expected_part

    trunc = bytearray(card.read_bytes())
    struct.pack_into("<I", trunc, 0x1CA, 999)
    trunc_path = tmp_path / "trunc-fsck.raw"
    trunc_path.write_bytes(bytes(trunc))
    with pytest.raises(ValueError, match="exceeds file size"):
        mod.verify_card_fsck(trunc_path)


def test_build_r31_card_fwext_empty_preset(tmp_path, capsys):
    """预设 fwext-empty 只在卡根建一个空的 FWEXT 目录，没有 FENESTRA；它排在 fen-empty 之后。"""
    mod = _load_build_r31_card()

    assert mod.preset_trees("fwext-empty") == ("fwext-empty.raw", {"FWEXT": {}})
    assert mod.preset_trees("fen-empty") == ("fen-empty-r31.raw", {"FENESTRA": {}})
    assert mod.preset_trees("fen-safe") == ("fen-safe-r31.raw", {"FENESTRA": {"SAFE.FLAG": b"SAFE\n"}})
    assert mod.ALL_PRESETS[:2] == ("fen-empty", "fwext-empty")
    assert len(set(mod.ALL_PRESETS)) == len(mod.ALL_PRESETS)
    with pytest.raises(ValueError, match="unknown preset"):
        mod.preset_trees("fwext")

    # 走一遍命令行入口：输出到 --out-dir，模板是最小合规卡
    tpl = _make_minimal_exfat_card(tmp_path / "template.raw")
    template_bytes = tpl.read_bytes()
    out_dir = tmp_path / "cards"
    rc = mod.main(
        [
            "--preset",
            "fwext-empty",
            "--out-dir",
            str(out_dir),
            "--template",
            str(tpl),
            "--no-verify",
        ]
    )
    assert rc == 0
    info = json.loads(capsys.readouterr().out)
    assert info["card"] == str(out_dir / "fwext-empty.raw")
    assert info["bytes"] == len(template_bytes)
    assert set(info["injected"]) == {"FWEXT"}
    assert info["injected"]["FWEXT"]["files"] == {}

    # 盘上核对：卡根只有 FWEXT 一个文件条目集，它是单簇目录，目录簇全是 0
    img = (out_dir / "fwext-empty.raw").read_bytes()
    part = 512  # 最小卡的分区起始 LBA 是 1
    ss = 1 << img[part + 108]
    sc = ss << img[part + 109]
    heap, _count, root = struct.unpack_from("<III", img, part + 88)

    def cluster(c: int) -> bytes:
        off = part + heap * ss + (c - 2) * sc
        return img[off : off + sc]

    entries, _ = mod._scan_dir_entries(cluster(root))
    assert set(entries) == {"FWEXT"}
    fwext = entries["FWEXT"]
    assert fwext["attr"] & 0x10
    assert fwext["flags"] == 0x03
    assert fwext["size"] == sc
    assert cluster(fwext["first_cluster"]) == bytes(sc)
    assert fwext["first_cluster"] == info["injected"]["FWEXT"]["first_cluster"]

    # 模板卡本身不变
    assert tpl.read_bytes() == template_bytes


def _root_entries(mod, card_path: Path):
    """读卡根目录簇（最小合规卡：分区起始 LBA 是 1），返回 (大写名 -> 条目, 读簇函数)。"""
    img = card_path.read_bytes()
    part = 512
    ss = 1 << img[part + 108]
    sc = ss << img[part + 109]
    heap, _count, root = struct.unpack_from("<III", img, part + 88)

    def cluster(c: int) -> bytes:
        off = part + heap * ss + (c - 2) * sc
        return img[off : off + sc]

    entries, _ = mod._scan_dir_entries(cluster(root))
    return entries, cluster


def test_build_r31_card_safe_flag_presets(tmp_path, capsys):
    """SAFE.FLAG 有三个预设，各在一处（设计 D32，冒烟 V3b 的三个位置）：
    fen-safe 在 FENESTRA/，fwext-safe 在 FWEXT/，root-safe 在卡根。
    fen-empty、fen-legacy-r17 和 fwext-empty 三个预设保留。"""
    mod = _load_build_r31_card()
    safe = {"SAFE.FLAG": b"SAFE\n"}

    assert mod.preset_trees("fen-safe") == ("fen-safe-r31.raw", {"FENESTRA": safe})
    assert mod.preset_trees("fwext-safe") == ("fwext-safe.raw", {"FWEXT": safe})
    assert mod.preset_trees("root-safe") == ("root-safe.raw", {"": safe})
    assert mod.preset_trees("fen-empty") == ("fen-empty-r31.raw", {"FENESTRA": {}})
    assert mod.preset_trees("fwext-empty") == ("fwext-empty.raw", {"FWEXT": {}})
    assert "fen-legacy-r17" in mod.ALL_PRESETS
    for name in ("fwext-safe", "root-safe"):
        assert mod.ALL_PRESETS.count(name) == 1
    assert len(set(mod.ALL_PRESETS)) == len(mod.ALL_PRESETS)
    with pytest.raises(ValueError, match="unknown preset"):
        mod.preset_trees("fwext")

    # 走一遍命令行入口（模板是最小合规卡）：fwext-safe 的卡根只有 FWEXT 目录，目录里是 SAFE.FLAG
    tpl = _make_minimal_exfat_card(tmp_path / "template.raw")
    out_dir = tmp_path / "cards"
    args = ["--out-dir", str(out_dir), "--template", str(tpl), "--no-verify"]
    assert mod.main(["--preset", "fwext-safe", *args]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["card"] == str(out_dir / "fwext-safe.raw")
    assert set(info["injected"]) == {"FWEXT"}
    assert info["injected"]["FWEXT"]["files"] == {"FWEXT/SAFE.FLAG": 5}
    entries, cluster = _root_entries(mod, out_dir / "fwext-safe.raw")
    assert set(entries) == {"FWEXT"}
    fwext = entries["FWEXT"]
    assert fwext["attr"] & 0x10
    inner, _ = mod._scan_dir_entries(cluster(fwext["first_cluster"]))
    assert set(inner) == {"SAFE.FLAG"}
    assert cluster(inner["SAFE.FLAG"]["first_cluster"])[:5] == b"SAFE\n"

    # root-safe：卡根多出 SAFE.FLAG 一个文件条目集，没有新目录，没有 FENESTRA 或 FWEXT
    assert mod.main(["--preset", "root-safe", *args]) == 0
    info = json.loads(capsys.readouterr().out)
    assert info["card"] == str(out_dir / "root-safe.raw")
    assert set(info["injected"]) == {""}
    assert info["injected"][""]["files"] == {"SAFE.FLAG": 5}
    entries, cluster = _root_entries(mod, out_dir / "root-safe.raw")
    assert set(entries) == {"SAFE.FLAG"}
    flag = entries["SAFE.FLAG"]
    assert flag["attr"] & 0x20 and not flag["attr"] & 0x10
    assert flag["size"] == 5
    assert flag["flags"] == 0x03
    assert cluster(flag["first_cluster"])[:5] == b"SAFE\n"


@pytest.mark.release
def test_boot_smoke_final_package(composed_main, tmp_path):
    """V1 无卡安全旁路引导冒烟：十二项门禁全过、零 panic、干净退出、拍摄就绪。"""
    from z8aio.smoke import boot_smoke

    smoke = boot_smoke(composed_main, out_dir=tmp_path / "smoke-v1", seconds=120)
    assert smoke.result["lab_stopped"] is True


@pytest.mark.release
def test_execution_probe_chain_sites(composed_main, tmp_path):
    """V2 无卡安全旁路执行证据门禁：链上六级（处理器 0x401EE070）用新断点表在整机流中真实执行。"""
    from z8aio.smoke import execution_probe

    result = execution_probe(composed_main, out_dir=tmp_path / "probe-v2")
    assert result["probe_sites"] == EXPECTED_PROBE_SITES_HEX
    for name in EXPECTED_CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EXPECTED_EVENT_DRIVEN


@pytest.mark.release
def test_boot_smoke_and_probe_with_empty_fenestra_card(composed_main, tmp_path):
    """V3 带空 FENESTRA/ 虚拟卡激活态：引导冒烟全过 + 六级链全命中 + Z8NfControlState 激活态。"""
    from z8aio.smoke import NF_BYPASS_NONE, NF_CTRL_MAGIC, boot_smoke, execution_probe

    sparse_copy_card = _load_build_r31_card().sparse_copy_card
    tpl = CARDS_DIR / "fen-empty-r31.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_smoke = sparse_copy_card(tpl, tmp_path / "v3-smoke.raw")
    card_probe = sparse_copy_card(tpl, tmp_path / "v3-probe.raw")

    smoke = boot_smoke(
        composed_main, out_dir=tmp_path / "smoke-v3", seconds=120, card=card_smoke
    )
    assert smoke.result["lab_stopped"] is True

    result = execution_probe(
        composed_main,
        out_dir=tmp_path / "probe-v3",
        card=card_probe,
        expect_active=True,
    )
    assert result["probe_sites"] == EXPECTED_PROBE_SITES_HEX
    for name in EXPECTED_CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EXPECTED_EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["bypass_reason"] == NF_BYPASS_NONE
    assert nf["enabled_mask"] == EXPECTED_ENABLED_MASK
    assert nf["active_drive"] in (1, 2)


@pytest.mark.release
def test_boot_smoke_with_empty_fwext_card_is_active(composed_main, tmp_path):
    """V3d 新目录：卡上只有空的 FWEXT 目录时引导冒烟全过，合成进入激活态。"""
    from z8aio.smoke import NF_BYPASS_NONE, NF_CTRL_MAGIC, boot_smoke, execution_probe

    sparse_copy_card = _load_build_r31_card().sparse_copy_card
    tpl = CARDS_DIR / "fwext-empty.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_smoke = sparse_copy_card(tpl, tmp_path / "v3d-smoke.raw")
    card_probe = sparse_copy_card(tpl, tmp_path / "v3d-probe.raw")

    smoke = boot_smoke(
        composed_main, out_dir=tmp_path / "smoke-v3d", seconds=120, card=card_smoke
    )
    assert smoke.result["lab_stopped"] is True

    result = execution_probe(
        composed_main,
        out_dir=tmp_path / "probe-v3d",
        card=card_probe,
        expect_active=True,
    )
    assert result["probe_sites"] == EXPECTED_PROBE_SITES_HEX
    for name in EXPECTED_CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EXPECTED_EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["bypass_reason"] == NF_BYPASS_NONE
    assert nf["enabled_mask"] == EXPECTED_ENABLED_MASK
    assert nf["active_drive"] in (1, 2)


def _probe_safe_flag_card(composed_main, tmp_path, card_name: str, label: str) -> dict:
    """V3b 的公共部分：带 SAFE.FLAG 模板卡做探针，六级链全命中并进入安全旁路态。"""
    from z8aio.smoke import NF_BYPASS_SAFE_FLAG, NF_CTRL_MAGIC, execution_probe

    sparse_copy_card = _load_build_r31_card().sparse_copy_card
    tpl = CARDS_DIR / card_name
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_probe = sparse_copy_card(tpl, tmp_path / f"{label}-probe.raw")

    result = execution_probe(
        composed_main,
        out_dir=tmp_path / f"probe-{label}",
        card=card_probe,
        expect_active=False,
        expect_bypass_reason=NF_BYPASS_SAFE_FLAG,
    )
    assert result["probe_sites"] == EXPECTED_PROBE_SITES_HEX
    for name in EXPECTED_CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EXPECTED_EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 3
    assert nf["safe_bypass"] == 1
    assert nf["bypass_reason"] == NF_BYPASS_SAFE_FLAG
    assert nf["enabled_mask"] == 0
    return result


@pytest.mark.release
def test_execution_probe_with_safe_flag_enters_bypass(composed_main, tmp_path):
    """V3b 第一个位置：旧的 FENESTRA/SAFE.FLAG（fen-safe-r31.raw）进入安全旁路态。"""
    _probe_safe_flag_card(composed_main, tmp_path, "fen-safe-r31.raw", "v3b")


@pytest.mark.release
def test_execution_probe_with_safe_flag_in_fwext_enters_bypass(composed_main, tmp_path):
    """V3b 第二个位置：FWEXT/SAFE.FLAG（fwext-safe.raw）进入安全旁路态。"""
    _probe_safe_flag_card(composed_main, tmp_path, "fwext-safe.raw", "v3b-fwext")


@pytest.mark.release
def test_execution_probe_with_safe_flag_at_card_root_enters_bypass(composed_main, tmp_path):
    """V3b 第三个位置：卡根的 SAFE.FLAG（root-safe.raw）进入安全旁路态。"""
    _probe_safe_flag_card(composed_main, tmp_path, "root-safe.raw", "v3b-root")


@pytest.mark.release
def test_execution_probe_with_legacy_r17_card_activates(composed_main, tmp_path):
    """V3c 含 r17 老文件与既有 *.CFG（无 SAFE.FLAG）老卡兼容：六级链全命中且 3 份配置全加载。"""
    from z8aio.smoke import NF_BYPASS_NONE, NF_CTRL_MAGIC, execution_probe

    sparse_copy_card = _load_build_r31_card().sparse_copy_card
    tpl = CARDS_DIR / "fen-legacy-r17.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    card_probe = sparse_copy_card(tpl, tmp_path / "v3c-probe.raw")

    result = execution_probe(
        composed_main,
        out_dir=tmp_path / "probe-v3c",
        card=card_probe,
        expect_active=True,
        expect_boot_cfg_mask=0x07,
    )
    assert result["probe_sites"] == EXPECTED_PROBE_SITES_HEX
    for name in EXPECTED_CHAIN_GATES:
        assert result["names_hit"].get(name, 0) >= 1
    assert set(result["names_unhit"]) <= EXPECTED_EVENT_DRIVEN
    nf = result["nf_ctrl"]
    assert nf["magic"] == NF_CTRL_MAGIC
    assert nf["boot_phase"] == 2
    assert nf["safe_bypass"] == 0
    assert nf["bypass_reason"] == NF_BYPASS_NONE
    assert nf["enabled_mask"] == EXPECTED_ENABLED_MASK
    assert nf["active_drive"] in (1, 2)
    assert (nf["boot_cfg_loaded"] & 0x07) == 0x07


def test_menu_walk_smoke_rejects_invalid_card_and_buttons(tmp_path, monkeypatch):
    """menu_walk_smoke 入口先校验虚拟卡、按键序列与 expect_final_page，早于工具检查且不删已有 out_dir。"""
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "LAB", tmp_path / "no-lab")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")
    # 按键名是 lab 的 BUTTON_OFFSETS 键名（i_btn 不是 i，没有 half）
    assert smoke_mod.MENU_WALK_BUTTONS == frozenset(
        {"menu", "up", "down", "left", "right", "ok", "i_btn", "disp", "playback"}
    )
    assert smoke_mod._validate_buttons(("menu", "i_btn", "playback", "disp")) == (
        "menu", "i_btn", "playback", "disp",
    )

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

    # 非法按键序列：空序列、裸字符串、未知按键、旧仿真器的按键名（i、half）、非字符串元素
    for bad_buttons in (
        (),
        [],
        "menu",
        ("menu", "unknown_key"),
        ("play",),
        ("menu", "i"),
        ("half",),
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

    # expect_final_page 只接受非负整数或 None（0 是合法页面 id）
    for bad_page in (True, -1, "0x5D5", 1.5):
        with pytest.raises(ValueError, match="expect_final_page"):
            smoke_mod.menu_walk_smoke(
                dummy_main, existing_out, card=valid_card, expect_final_page=bad_page
            )
        assert marker.is_file()


def test_smoke_rejects_missing_main_or_comma_or_bad_seconds_before_rmtree(tmp_path, monkeypatch):
    """boot_smoke 与 menu_walk_smoke 在删除 out_dir 之前校验 main、out_dir 与 seconds。"""
    import z8aio.smoke as smoke_mod

    monkeypatch.setattr(smoke_mod, "LAB", tmp_path / "no-lab")
    monkeypatch.setattr(smoke_mod, "QEMU_BIN", tmp_path / "no-qemu")

    dummy_main = tmp_path / "main.main"
    dummy_main.write_bytes(b"\x00")
    missing_main = tmp_path / "missing.main"
    comma_main = tmp_path / "a,b.main"
    comma_main.write_bytes(b"\x00")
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

        comma_main_out, marker = _existing_out(f"{label}-comma-main")
        with pytest.raises(ValueError, match="main image.*comma"):
            fn(comma_main, comma_main_out, **kwargs)
        assert marker.is_file(), f"{label}: comma main wiped existing out_dir"

        comma_out, marker = _existing_out(f"{label},comma")
        with pytest.raises(ValueError, match="out_dir.*comma"):
            fn(dummy_main, comma_out, **kwargs)
        assert marker.is_file(), f"{label}: comma out_dir wiped existing out_dir"

        bad_sec_out, marker = _existing_out(f"{label}-bad-sec")
        for bad_seconds in (0, -5, 3601, True):
            with pytest.raises(ValueError, match="seconds"):
                fn(dummy_main, bad_sec_out, seconds=bad_seconds, **kwargs)
            assert marker.is_file(), f"{label}: bad seconds wiped existing out_dir"


@pytest.mark.release
def test_v5_extensions_menu_walk(tmp_path, composed_main):
    """V5 12 步固定按键巡检：进入 Z8 Extensions -> Live Photo -> FilmSim/HDF，零卡死零 panic。"""
    from z8aio.smoke import V5_MENU_SEQUENCE, menu_walk_smoke

    sparse_copy_card = _load_build_r31_card().sparse_copy_card
    tpl = CARDS_DIR / "v5-lut-r31.raw"
    assert tpl.is_file(), f"missing template card: {tpl}"
    tpl_sha_before = _sha256_file(tpl)

    card_copy = sparse_copy_card(tpl, tmp_path / "v5-walk.raw")
    smoke = menu_walk_smoke(
        composed_main,
        tmp_path / "v5-walk-out",
        card=card_copy,
        seconds=300,
    )

    events = smoke.result.get("key_events", [])
    assert len(events) == len(V5_MENU_SEQUENCE) == 12
    assert all(isinstance(e["key"], str) for e in events)
    assert (smoke.out_dir / "final.png").is_file()

    # 基准模板卡必须保持逐字节不变
    assert _sha256_file(tpl) == tpl_sha_before
