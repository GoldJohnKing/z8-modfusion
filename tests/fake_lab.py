"""test_smoke.py 用的假 lab，三组：

- 子进程 HTTP 假 lab：源码字符串 FAKE_LAB 与 FAKE_LAB_EXIT_AFTER_TWO_SAMPLES（采集到两拍后
  退出），以及把脚本装成 lab 的 _install_fake_lab；
- 给 _probe_run_loop 用的最小假客体：_install_fake_probe_guest 与 _run_probe；
- 给 execution_probe 用的假 lab 模块（z8_lab、MCU 对端、时钟对端）：_new_probe_state 与
  _install_probe_lab。

本模块不以 test_ 开头，pytest 不收集它；测试文件只导入使用。
"""

import json
import sys
import types
from pathlib import Path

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


FAKE_LAB_EXIT_AFTER_TWO_SAMPLES = r'''
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

state = {"calls": 0}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        state["calls"] += 1
        body = json.dumps({
            "booted": False, "ready": False, "phase": "启动中...", "wall_s": 0.0,
            "call": state["calls"],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        if state["calls"] == 2:
            os._exit(7)  # 采集到两拍后退出


HTTPServer(("127.0.0.1", int(sys.argv[sys.argv.index("--port") + 1])), Handler).serve_forever()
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


def _new_probe_state() -> dict:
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


def _install_probe_lab(
    monkeypatch, state: dict, serial_state: str, *, stop_pcs, nf_ctrl_reads=None, stderr_content=""
):
    """装上 execution_probe 要的假 lab 模块与假时钟，monkeypatch 在用例结束时全部还原。

    serial_state 是 qom-get serial-state 的返回。stop_pcs 是客体依次停下的 PC：假 QMP 每次
    query-status 弹出一个并报「不在运行」，弹完后一直报「在运行」。
    """
    import z8aio.smoke as smoke_mod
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
