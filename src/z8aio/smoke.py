"""z8-qemu-ycx81 lab 引导冒烟、带卡探针与固定按键菜单巡检。

`boot_smoke` 以子进程启动 refs/z8-qemu-ycx81/lab/z8_lab.py（不修改上游）：

    z8_lab.py --main <合成 MAIN> --qemu .build/build/qemu-system-aarch64
        --raw .local/input.raw --output <fresh> --card-mode none --lang zh-CN --port P
        [--card <副本> --reuse-card]

端口 P 先绑定空端口取得。每秒 `GET /api/status` 记录快照，`seconds` 秒后
`POST /api/stop`、SIGINT，等进程退出；不退出时依次 SIGTERM、SIGKILL。

门禁条件（任一不满足即抛 RuntimeError，消息列出全部未通过项）：
- 曾到达 `booted` 且 `ready`；末次快照（发停止请求前的最后一次采样）仍为
  `booted` 与 `ready`；
- 末次快照 `raw_frames >= 8`、`lcd_frames >= 8`，且比前三拍每一拍都严格增加，
  证明画面没有冻结；
- 末次快照 `z8_unk == 0`、`z9_unk == 0`、`panics == 0`；
- 每次快照 `error` 为空，`phase` 不以「出错」开头；
- 快照的 `events` 里没有「Guest stopped outside MCU boundary」，末次 `phase`
  不是「已停止」、不含「停机」；
- `session-001/stderr.log` 无 `Z8_UNKNOWN`、`PANIC`、`ABORT`；
- lab 进程自己的 stderr 无 `Traceback`；进程退出码 0。

`execution_probe` 在进程内用 refs/z8-qemu-ycx81/lab 的 `Z8LabGuest`（不修改上游）：
`boot_z8_any_firmware` 握手后客体停在断点上，这时装 gdb 硬件断点，再带 lab 的
MCU、时钟与两个 SPI 对端运行，按断点计数证明合成代码在整机流中执行。

`menu_walk_smoke` 用同一套命令行带卡启动 lab（`--card <副本> --reuse-card`），轮询
`/api/status` 到 `ready` 后逐键 `POST /api/key`（体 `{"key": 名, "hold_s": 0.25}`）。每键
等 lab 记下该键的「按键」事件、虚拟时间比按键前前进 1.0 秒、排队的按键动作清零，记下
`diag.menu.page_id`。末键后 `GET /api/screenshot.png` 存 `out_dir/final.png`，再停进程。
门禁与引导冒烟的 12 项相同（按停止前的快照判定），只有 `frames_advancing` 只比
`lcd_frames`，因为实时取景在菜单里关闭、`raw_frames` 合法地停止前进。另要求 `final.png` 是
非空 PNG、给了 `expect_final_page` 时末键后的页面 id 等于它。`menu_walk_smoke` 仅执行用户已
确认的固定按键序列（如 V5 12 步扩展菜单巡检），不替代页面内容的人工核验。"""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from . import tail

REPO_ROOT = Path(__file__).resolve().parents[2]
Z8Q = REPO_ROOT / "refs" / "z8-qemu-ycx81"
LAB = Z8Q / "lab" / "z8_lab.py"
QEMU_BIN = Z8Q / ".build" / "build" / "qemu-system-aarch64"
SENSOR_RAW = Z8Q / ".local" / "input.raw"

# lab 每次运行只开一个会话（boot_smoke 先清空 out_dir），会话日志固定在 session-001/ 下
LAB_STDERR_LOG = Path("session-001") / "stderr.log"
LAB_LOG_MARKERS = ("Z8_UNKNOWN", "PANIC", "ABORT")
LAB_UNEXPECTED_STOP_EVENT = "Guest stopped outside MCU boundary"
LAB_MIN_FRAMES = 8
LAB_POLL_INTERVAL = 1.0  # 两次 /api/status 采样之间的秒数
LAB_STOP_WAIT = 60.0  # SIGINT 之后等 lab 退出的秒数
LAB_FRESH_WAIT = 5.0  # 末次快照未刷新时再等 lab 刷新状态的上限秒数
LAB_KEY_POLL_INTERVAL = 0.25  # 等一个按键落地时两次 /api/status 采样之间的秒数
LAB_KEY_WAIT = 60.0  # 等一个按键落地的上限秒数（仍受整体 seconds 约束）
LAB_KEY_ADVANCE_VT = 1.0  # 每键落地后虚拟时间至少比按键前前进的秒数
LAB_KEY_SETTLE_VT = 0.5  # 末键落地后、截图前虚拟时间至少再前进的秒数
LAB_KEY_HOLD_S = 0.25  # /api/key 的按住时长（秒，虚拟时间）
LAB_KEY_EVENT_PREFIX = "按键: "  # lab 每处理一次按键记的事件 msg 前缀，后面是键名
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
FINAL_PNG = "final.png"

# No-Fenestra 控制块 Z8NfControlState（0xA1171B090，112 字节，见 refs/z8-extended/core/include/z8_nf_shared.h）。
# r32 底座与 z8-extended 底座的地址、大小和魔数相同。
NF_CTRL_VA = 0xA1171B090
NF_CTRL_SIZE = 112
NF_CTRL_MAGIC = 0x31464E5A  # 'ZNF1'
# z8-extended C 4.71 底座激活时控制块的 enabled_mask（r32 底座是 0x3F）。
# 控制块的地址与魔数不变。
NF_MOD_ALL = 0x1FF
NF_BYPASS_NONE = 0
NF_BYPASS_NO_CARD = 1
NF_BYPASS_SAFE_FLAG = 2

# 用户已确认的 V5 12 步扩展菜单巡检序列
V5_MENU_SEQUENCE: tuple[str, ...] = (
    "menu",
    "left",
    "down",
    "down",
    "down",
    "down",
    "ok",
    "ok",  # enters Z8 Extensions (Page 0x5D5, VIEW_ROOT)
    "ok",  # enters Live Photo (VIEW_LIVE)
    "left",
    "down",
    "ok",  # enters FilmSim / Dynamic Grain / 3-Style HDF (VIEW_FILMSIM)
)

# lab 的 BUTTON_OFFSETS 里可用于巡检的键名；旧仿真器的 i 在 lab 里叫 i_btn，没有 half
MENU_WALK_BUTTONS: frozenset[str] = frozenset(
    {"menu", "up", "down", "left", "right", "ok", "i_btn", "disp", "playback"}
)


@dataclass
class SmokeResult:
    out_dir: Path
    result: dict
    stderr: str


def _validate_seconds(seconds: int) -> None:
    """校验冒烟/探针运行时长（1..3600 秒整数，拒绝 bool）。"""
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, int)
        or not (1 <= seconds <= 3600)
    ):
        raise ValueError(f"seconds must be an integer in 1..3600 (got {seconds!r})")


def _validate_card(card: Path) -> Path:
    """校验整盘 MBR + exFAT 虚拟卡镜像。

    必须在 boot_smoke、menu_walk_smoke 与 execution_probe 入口首行执行
    （早于工具存在性检查与 shutil.rmtree），拒绝缺失文件、路径含逗号、缺 MBR
    签名、无 MBR 的裸 exFAT 分区镜像（首分区起始 LBA < 1）、分区类型非 0x07、
    分区扇区数为 0 或超出文件长度，以及首分区不是合规 exFAT（含 VBR 0x55AA）
    的镜像。
    """
    raw = Path(card)
    if not raw.is_file():
        raise ValueError(f"card image does not exist or is not a regular file: {raw}")
    resolved = raw.resolve()
    if "," in str(resolved):
        raise ValueError(f"card image path cannot contain a comma: {resolved}")
    file_size = resolved.stat().st_size
    with resolved.open("rb") as fh:
        header = fh.read(512)
        if len(header) != 512 or header[510:512] != b"\x55\xaa":
            raise ValueError(f"card image missing MBR 0x55AA signature: {resolved}")
        if header[0x1C2] != 0x07:
            raise ValueError(
                f"card image MBR partition 1 type must be 0x07 "
                f"(got {header[0x1C2]:#x}): {resolved}"
            )
        start_lba = struct.unpack_from("<I", header, 454)[0]
        if start_lba < 1:
            raise ValueError(
                f"card image MBR partition 1 start LBA must be >= 1 (got {start_lba}): {resolved}"
            )
        part_secs = struct.unpack_from("<I", header, 458)[0]
        if part_secs <= 0:
            raise ValueError(
                f"card image MBR partition 1 sector count must be > 0 (got {part_secs}): {resolved}"
            )
        part_end = (start_lba + part_secs) * 512
        if part_end > file_size:
            raise ValueError(
                f"card image MBR partition 1 exceeds file size "
                f"({part_end} > {file_size}): {resolved}"
            )
        fh.seek(start_lba * 512)
        boot = fh.read(512)
    if len(boot) != 512 or boot[3:11] != b"EXFAT   " or boot[510:512] != b"\x55\xaa":
        raise ValueError(f"card image partition 1 is not exFAT: {resolved}")
    return resolved


def _validate_buttons(buttons: Sequence[str]) -> tuple[str, ...]:
    """校验按键序列非空且全部是 lab 认得的键名（MENU_WALK_BUTTONS）。"""
    is_bare_text = isinstance(buttons, (str, bytes))
    if is_bare_text:
        raise ValueError("buttons must be a sequence of button names, not str or bytes")
    seq = tuple(buttons)
    if not seq:
        raise ValueError("buttons sequence must not be empty")
    invalid = [b for b in seq if not isinstance(b, str) or b not in MENU_WALK_BUTTONS]
    if invalid:
        raise ValueError(
            f"unknown or unsupported button name(s): {invalid!r}; "
            f"allowed: {sorted(MENU_WALK_BUTTONS)}"
        )
    return seq


def _validate_main_out_dir(main: Path, out_dir: Path) -> None:
    """校验合成 MAIN 镜像与输出目录路径。

    必须在 boot_smoke、menu_walk_smoke 与 execution_probe 里早于工具存在性检查与
    shutil.rmtree(out_dir) 执行：main 缺失，或 main / out_dir 路径含逗号时直接拒绝，
    不清空已有的 out_dir。逗号限制来自 QEMU 逗号分隔参数（-device loader,file=...
    与 -chardev file,id=...,path=...）。
    """
    if not main.is_file():
        raise ValueError(f"main image does not exist or is not a regular file: {main}")
    resolved_main = main.resolve()
    if "," in str(resolved_main):
        raise ValueError(f"main image path cannot contain a comma: {resolved_main}")
    resolved = out_dir.resolve()
    if "," in str(resolved):
        raise ValueError(f"out_dir path cannot contain a comma: {resolved}")


def read_nf_ctrl(guest) -> dict:
    """通过 qtest guest.read_bytes 读取并解包完整 Z8NfControlState（112 字节）。

    禁止使用 GDB rsp 的 m 命令读取，以免在 QMP 密集阶段触发 gdbstub 卡住。
    """
    raw = guest.read_bytes(NF_CTRL_VA, NF_CTRL_SIZE)
    if len(raw) != NF_CTRL_SIZE:
        raise RuntimeError(
            f"short qtest read for Z8NfControlState @ {NF_CTRL_VA:#x}: "
            f"got {len(raw)} bytes, expected {NF_CTRL_SIZE}"
        )
    vals = struct.unpack_from("<20I", raw, 0)
    return {
        "magic": vals[0],
        "boot_phase": vals[1],
        "safe_bypass": vals[2],
        "bypass_reason": vals[3],
        "enabled_mask": vals[4],
        "active_drive": vals[5],
        "c64_status": vals[11],
        "boot_cfg_loaded": vals[19],
    }


def _require_lab_tools() -> None:
    """检查 lab 脚本、QEMU 与传感器 RAW 齐全，缺失时一次报出全部缺失项。"""
    missing = [
        f"missing {what}: {path}"
        for path, what in (
            (LAB, "z8_lab.py"),
            (QEMU_BIN, "qemu-system-aarch64"),
            (SENSOR_RAW, "sensor RAW"),
        )
        if not path.is_file()
    ]
    if not missing:
        return
    hint = (
        ": the refs/z8-qemu-ycx81 submodule is not checked out, "
        "run `git submodule update --init` first"
        if not LAB.parent.is_dir()
        else ""
    )
    raise RuntimeError(f"{'; '.join(missing)}{hint}")


def _import_lab():
    """导入 lab 的 z8_lab 模块，导入前把 LAB 所在目录加到 sys.path 最前。

    z8_lab.py 缺失或导入失败时抛 RuntimeError，带 `git submodule update --init` 提示，
    不留 FileNotFoundError 或 ImportError 的堆栈。
    """
    if not LAB.is_file():
        raise RuntimeError(
            f"missing z8_lab.py: {LAB}: the refs/z8-qemu-ycx81 submodule "
            "is not checked out, run `git submodule update --init` first"
        )
    if str(LAB.parent) not in sys.path:
        sys.path.insert(0, str(LAB.parent))
    try:
        import z8_lab
    except ImportError as exc:
        raise RuntimeError(
            f"cannot import z8_lab from {LAB.parent} ({exc}): if the "
            "refs/z8-qemu-ycx81 submodule is not checked out, "
            "run `git submodule update --init` first"
        ) from exc
    return z8_lab


def _free_port() -> int:
    """绑定 0 号端口取一个空闲的回环端口，供 lab 的 HTTP 服务使用。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _lab_command(main: Path, out_dir: Path, port: int, card: Path | None) -> list[str]:
    """拼出 lab 的命令行：无卡用 `--card-mode none`，带卡用 `--card` 加 `--reuse-card`。"""
    cmd = [
        sys.executable,
        str(LAB),
        "--main",
        str(main),
        "--qemu",
        str(QEMU_BIN),
        "--raw",
        str(SENSOR_RAW),
        "--output",
        str(out_dir),
    ]
    if card is None:
        cmd += ["--card-mode", "none"]
    else:
        cmd += ["--card", str(card), "--reuse-card"]
    cmd += ["--lang", "zh-CN", "--port", str(port)]
    return cmd


def _frame_count(value) -> int:
    """快照里的帧计数转成整数；键缺失或不是数字时返回 0。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _pending_actions(status: dict) -> int:
    """lab 还没执行完的按键动作数（peer.pending_actions）；首次诊断刷新前的快照没有 peer。"""
    return int((status.get("peer") or {}).get("pending_actions") or 0)


def _menu_page_id(status: dict) -> int | None:
    """快照里的菜单页 id（diag.menu.page_id）；没有诊断数据的快照返回 None。"""
    menu = (status.get("diag") or {}).get("menu")
    return menu.get("page_id") if isinstance(menu, dict) else None


def _virtual_s(status: dict) -> float:
    """快照里的虚拟时间（秒）；没有时按 0 算。"""
    return float(status.get("virtual_s") or 0.0)


def _status_line(status: dict) -> str:
    """快照的关键字段压成一行，用在超时消息里。"""
    events = [str(e.get("msg")) for e in status.get("events") or [] if isinstance(e, dict)]
    page = _menu_page_id(status)
    page_text = "None" if page is None else f"{page:#x}"
    return (
        f"phase={status.get('phase')!r} ready={status.get('ready')} "
        f"virtual_s={status.get('virtual_s')} pending_actions={_pending_actions(status)} "
        f"page_id={page_text} error={status.get('error')!r} events={events[-5:]}"
    )


def _log_markers(log_path: Path) -> dict[str, int]:
    """大小写不敏感地统计会话 stderr.log 里各异常标记的出现次数。"""
    text = log_path.read_text(errors="replace").upper()
    return {marker: text.count(marker) for marker in LAB_LOG_MARKERS}


def _lab_gates(
    out_dir: Path,
    samples: list[dict],
    exit_code: int | None,
    *,
    process_stderr: str,
    advancing_keys: tuple[str, ...] = ("raw_frames", "lcd_frames"),
) -> dict[str, bool]:
    """按模块说明里的 12 项门禁判定一次 lab 运行，末次快照是发停止请求之前的最后一次采样。

    `frames_advancing` 只比 `advancing_keys` 里的帧计数：末次必须比前三拍（不足三拍时是
    全部更早的）每一拍都多。引导冒烟两项都比；菜单巡检只比 `lcd_frames`，因为实时取景在
    菜单里关闭，`raw_frames` 不再前进。两项的 >= 8 阈值门禁不变。
    """
    last = samples[-1] if samples else {}
    earlier = samples[:-1][-3:]
    phase = str(last.get("phase") or "")
    log_path = out_dir / LAB_STDERR_LOG
    return {
        "reached_ready": any(s.get("booted") is True and s.get("ready") is True for s in samples),
        "still_ready": last.get("booted") is True and last.get("ready") is True,
        "raw_frames": _frame_count(last.get("raw_frames")) >= LAB_MIN_FRAMES,
        "lcd_frames": _frame_count(last.get("lcd_frames")) >= LAB_MIN_FRAMES,
        # 只比三拍之前会漏掉最后一拍的冻结，所以末次必须比前三拍每一拍都多
        "frames_advancing": bool(earlier)
        and all(
            _frame_count(last.get(key)) > _frame_count(sample.get(key))
            for sample in earlier
            for key in advancing_keys
        ),
        "no_unknown": last.get("z8_unk") == 0 and last.get("z9_unk") == 0,
        "no_panic": last.get("panics") == 0,
        "no_lab_error": all(
            sample.get("error") in (None, "")
            and not str(sample.get("phase") or "").startswith("出错")
            for sample in samples
        ),
        "no_unexpected_stop": not any(
            isinstance(event, dict) and event.get("msg") == LAB_UNEXPECTED_STOP_EVENT
            for sample in samples
            for event in (sample.get("events") or [])
        )
        and phase != "已停止"
        and "停机" not in phase,
        "stderr_clean": log_path.is_file() and not any(_log_markers(log_path).values()),
        "process_stderr_clean": "Traceback" not in process_stderr,
        "exit_clean": exit_code == 0,
    }


def _require_lab_gates(
    out_dir: Path,
    gates: dict[str, bool],
    samples: list[dict],
    *,
    process_stderr: str,
    what: str = "boot smoke",
) -> None:
    """有门禁未通过时抛 RuntimeError，消息列出全部未通过项、末次快照与相关日志。"""
    failed = [name for name, passed in gates.items() if not passed]
    if not failed:
        return
    last = samples[-1] if samples else {}
    lines = [f"lab {what} gates failed: {', '.join(failed)}"]
    if not gates["reached_ready"]:
        lines.append(f"the lab never reached ready in {len(samples)} status sample(s)")
    if last:
        lines.append(
            "last status sample: "
            f"phase={last.get('phase')!r} booted={last.get('booted')} "
            f"ready={last.get('ready')} raw_frames={last.get('raw_frames')} "
            f"lcd_frames={last.get('lcd_frames')} z8_unk={last.get('z8_unk')} "
            f"z9_unk={last.get('z9_unk')} panics={last.get('panics')} "
            f"error={last.get('error')!r}"
        )
    if not gates["stderr_clean"]:
        log_path = out_dir / LAB_STDERR_LOG
        found = _log_markers(log_path) if log_path.is_file() else None
        lines.append(
            f"session stderr.log {log_path}: {found if found is not None else 'missing'}"
        )
    if not gates["process_stderr_clean"]:
        lines.append(f"lab process stderr tail:\n{process_stderr[-4000:]}")
    raise RuntimeError("\n".join(lines))


def _validate_lab_run(
    out_dir: Path,
    samples: list[dict],
    exit_code: int | None,
    *,
    process_stderr: str,
    advancing_keys: tuple[str, ...] = ("raw_frames", "lcd_frames"),
) -> dict[str, bool]:
    """判定一次 lab 运行的 12 项门禁：全部通过时返回门禁字典，否则抛 RuntimeError。

    `advancing_keys` 传给 `_lab_gates`，决定 `frames_advancing` 比哪些帧计数。
    """
    gates = _lab_gates(
        out_dir, samples, exit_code, process_stderr=process_stderr, advancing_keys=advancing_keys
    )
    _require_lab_gates(out_dir, gates, samples, process_stderr=process_stderr)
    return gates


def _http_bytes(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    timeout: float = 10.0,
) -> tuple[int, bytes]:
    """向 lab 发一个请求，返回状态码与正文字节。

    POST 一律带 JSON 对象（不给 body 时是 `{}`）。连接失败（服务未监听、连接重置、
    超时）直接抛出，由调用方决定是否重试。
    """
    data = None
    headers = {}
    if method == "POST":
        data = json.dumps(body or {}).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def _http_json(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict | str]:
    """向 lab 发一个 JSON 请求，返回状态码与解析后的 JSON（正文不是 JSON 时返回正文文本）。"""
    code, raw = _http_bytes(opener, url, method=method, body=body, timeout=timeout)
    text = raw.decode("utf-8", errors="replace")
    try:
        return code, json.loads(text)
    except ValueError:
        return code, text


def _stop_lab(
    proc: subprocess.Popen,
    opener: urllib.request.OpenerDirector | None,
    base_url: str | None,
) -> None:
    """尽力停止仍在运行的 lab：先 `POST /api/stop`，再向它的进程组依次发 SIGTERM、SIGKILL。

    lab 的 QEMU 子进程与 lab 同组且不随 lab 退出，所以信号发给整个进程组
    （`start_new_session=True` 让 lab 成为组长）。已退出的进程不发信号。
    """
    if proc.poll() is not None:
        return
    if opener is not None and base_url:
        with contextlib.suppress(urllib.error.URLError, TimeoutError, OSError):
            _http_json(opener, f"{base_url}/api/stop", method="POST", timeout=5.0)
    for sig, grace in ((signal.SIGTERM, 15.0), (signal.SIGKILL, 5.0)):
        if proc.poll() is not None:
            return
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, sig)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=grace)


class _LabSession:
    """一个在跑的 lab 进程、它的 HTTP 服务地址与 `/api/status` 采样器。

    `with _LabSession(main, out_dir, card) as lab:` 启动 lab；with 块结束（正常返回、
    中途抛错或 Ctrl-C）时停掉 lab，不留下 lab 与 QEMU 进程。`samples` 是停止请求之前
    的快照，每项是 `/api/status` 的完整返回加一个键 `t`（启动后的墙钟秒数）。
    """

    def __init__(self, main: Path, out_dir: Path, card: Path | None) -> None:
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._cmd = _lab_command(main, out_dir, self.port, card)
        self.proc: subprocess.Popen | None = None
        self.started = 0.0
        self.samples: list[dict] = []
        self.stop_accepted = False  # POST /api/stop 是否返回 200
        self._files = contextlib.ExitStack()
        self._out_fh = None
        self._err_fh = None

    def __enter__(self) -> Self:
        # lab 的 print 自带 flush；这两项让重定向到文件后的中文输出与错误回溯完整
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        self._out_fh = self._files.enter_context(tempfile.TemporaryFile(mode="w+b"))
        self._err_fh = self._files.enter_context(tempfile.TemporaryFile(mode="w+b"))
        try:
            self.proc = subprocess.Popen(
                self._cmd,
                cwd=REPO_ROOT,
                stdout=self._out_fh,
                stderr=self._err_fh,
                env=env,
                start_new_session=True,
            )
        except BaseException:
            self._files.close()
            raise
        self.started = time.monotonic()
        return self

    def __exit__(self, *_exc) -> None:
        try:
            _stop_lab(self.proc, self.opener, self.base_url)  # 中途出错（含 Ctrl-C）也不留进程
        finally:
            self._files.close()

    def _read(self, fh) -> str:
        fh.flush()
        fh.seek(0)
        return fh.read().decode("utf-8", errors="replace")

    @property
    def exit_code(self) -> int | None:
        return self.proc.poll()

    @property
    def process_stderr(self) -> str:
        """lab 进程自己 stderr 的全文。"""
        return self._read(self._err_fh)

    def ensure_alive(self, phase: str) -> None:
        """lab 在这个阶段自己退出时抛 RuntimeError，消息附退出时刻与进程 stdout、stderr 的末尾。"""
        rc = self.proc.poll()
        if rc is not None:
            raise RuntimeError(
                f"lab exited early with status {rc} "
                f"{time.monotonic() - self.started:.1f}s after launch (during {phase}):\n"
                f"stdout: {self._read(self._out_fh)[-4000:]}\n"
                f"stderr: {self.process_stderr[-4000:]}"
            )

    def sample(self) -> dict | None:
        """读一次状态；服务未监听、连接重置、超时或返回不是 JSON 对象时返回 None。"""
        try:
            code, status = _http_json(self.opener, f"{self.base_url}/api/status", timeout=5.0)
        except (urllib.error.URLError, TimeoutError, OSError):
            return None
        return status if code == 200 and isinstance(status, dict) else None

    def poll(self) -> dict | None:
        """读一次状态并记入 samples（读不到时不记）；lab 已退出时抛 RuntimeError。"""
        self.ensure_alive("status polling")
        status = self.sample()
        if status is not None:
            self.samples.append({"t": round(time.monotonic() - self.started, 2), **status})
        return status

    def await_status(self, deadline: float, phase: str) -> dict:
        """poll 到读回一拍状态为止；到 deadline 还读不到就抛 RuntimeError。"""
        while True:
            status = self.poll()
            if status is not None:
                return status
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f"timed out reading /api/status during {phase}: "
                    f"lab exit code {self.proc.poll()}, {len(self.samples)} sample(s)"
                )
            time.sleep(LAB_KEY_POLL_INTERVAL)

    def poll_until(self, deadline: float) -> None:
        """每 LAB_POLL_INTERVAL 秒采样一次，直到 deadline。"""
        while time.monotonic() < deadline:
            self.poll()
            time.sleep(min(LAB_POLL_INTERVAL, max(0.0, deadline - time.monotonic())))

    def wait_for_fresh_status(self, deadline: float) -> None:
        """停止前等 lab 刷新一次状态（最多等到 deadline），让末次快照不是上一拍的旧值。

        lab 每 1.0 秒刷新一次状态。采样与刷新同频时末次快照偶尔还是旧值；巡检的采样比
        刷新密，末次快照大概率是旧值。不等的话 frames_advancing 会把旧值当成冻结。
        快照按时间顺序排列、wall_s 单调，所以末两次快照的 wall_s 一不同，末次就比前三拍
        每一拍都新。
        """
        while (
            len(self.samples) >= 2
            and self.samples[-1].get("wall_s") == self.samples[-2].get("wall_s")
            and self.proc.poll() is None
            and time.monotonic() < deadline
        ):
            time.sleep(LAB_POLL_INTERVAL / 2)
            self.poll()

    def wait_until_ready(self, deadline: float) -> dict:
        """每 LAB_POLL_INTERVAL 秒采样一次直到快照 ready，返回它；到 deadline 抛 RuntimeError。"""
        status: dict | None = None
        while time.monotonic() < deadline:
            status = self.poll()
            if status is not None and status.get("ready") is True:
                return status
            time.sleep(min(LAB_POLL_INTERVAL, max(0.0, deadline - time.monotonic())))
        raise RuntimeError(
            f"timed out waiting for the lab to become ready ({len(self.samples)} status "
            f"sample(s)): last status sample: {_status_line(status) if status else None}"
        )

    def stop(self) -> None:
        """`POST /api/stop`、SIGINT，等 lab 退出；LAB_STOP_WAIT 内不退出时交给 _stop_lab 强杀。"""
        try:
            code, _ = _http_json(
                self.opener, f"{self.base_url}/api/stop", method="POST", timeout=10.0
            )
            self.stop_accepted = code == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            self.stop_accepted = False
        self.proc.send_signal(signal.SIGINT)
        try:
            self.proc.wait(timeout=LAB_STOP_WAIT)
        except subprocess.TimeoutExpired:
            _stop_lab(self.proc, self.opener, self.base_url)


def _launch_lab(
    main: Path,
    out_dir: Path,
    card: Path | None,
    seconds: int,
) -> tuple[subprocess.Popen, str, list[dict], str, bool]:
    """启动 lab，每秒采样 `/api/status` 直到 `seconds` 用完，然后停止它。

    返回 `(proc, base_url, samples, process_stderr, stop_accepted)`：
    - proc：已退出的 lab 进程，退出码用 `proc.poll()` 读；
    - base_url：`http://127.0.0.1:{port}`，lab 的 HTTP 服务地址；
    - samples：停止请求之前的快照，每项是 `/api/status` 的完整返回加一个键 `t`
      （启动后的墙钟秒数）；
    - process_stderr：lab 进程自己 stderr 的全文；
    - stop_accepted：`POST /api/stop` 是否返回 200。
    采样阶段 lab 自己退出时抛 RuntimeError，消息附进程 stdout、stderr 的末尾。
    """
    with _LabSession(main, out_dir, card) as lab:
        deadline = lab.started + seconds
        lab.poll_until(deadline)
        lab.wait_for_fresh_status(deadline + LAB_FRESH_WAIT)
        lab.stop()
        return lab.proc, lab.base_url, lab.samples, lab.process_stderr, lab.stop_accepted


def boot_smoke(
    main: Path,
    out_dir: Path,
    seconds: int = 120,
    card: Path | None = None,
) -> SmokeResult:
    """以合成 MAIN 为引导输入在 lab 上跑引导冒烟（可选挂虚拟卡副本）。

    门禁通过与否都写 `out_dir/result.json`（gates、status_samples、lab_stopped、
    exit_code、stderr_log）；`lab_stopped` 表示停止请求被接受且进程已退出。
    """
    card_path = _validate_card(card) if card is not None else None
    _validate_seconds(seconds)
    main = Path(main)
    out_dir = Path(out_dir)
    _validate_main_out_dir(main, out_dir)
    _require_lab_tools()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)  # lab 接受已存在的输出目录；result.json 也写在这里

    proc, _base_url, samples, process_stderr, stop_accepted = _launch_lab(
        main.resolve(), out_dir.resolve(), card_path, seconds
    )
    exit_code = proc.poll()
    gates = _lab_gates(out_dir, samples, exit_code, process_stderr=process_stderr)
    log_path = out_dir / LAB_STDERR_LOG
    result = {
        "gates": gates,
        "status_samples": samples,
        "lab_stopped": stop_accepted and exit_code is not None,
        "exit_code": exit_code,
        "stderr_log": str(log_path),
    }
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    _require_lab_gates(out_dir, gates, samples, process_stderr=process_stderr)
    return SmokeResult(
        out_dir=out_dir,
        result=result,
        stderr=log_path.read_text(errors="replace") if log_path.is_file() else "",
    )


# ---- 执行证据探针（六级链门禁 + 可选带卡控制态读取）----

# 文本链的处理器：r32 底座是 0x401EC618，z8-extended C 4.71 底座是 0x401EE070。
# 合成的断点表与底座自己的断点表（Z8EXT_BASE_PROBE_SITES）共用这一个地址。
CHAIN_BASE_HANDLER_Z8EXT = 0x401EE070

# 断点计数位点：链上六级（含处理器 CHAIN_BASE_HANDLER_Z8EXT）+ 六个事件驱动位。
# 自有层的位点在合成 MAIN 末尾的尾部四页里，单元地址取自 tail.UNITS：
# spaf 入口是 spaf core 的 +0x40，默认全开跳板的两个菜单入口是跳板的 +0x40 与 +0x80。
# 无卡旁路与带卡激活态下，0x4032E130 文本链依次执行 0x44F6D0F8、0x44F71040、
# 0x44F71800，最后到处理器。
# nraw 跳板、liveguard 跳板、spaf-defaults 跳板及其两个入口、spaf arena 在静置流预期不命中，
# 如实记录。
PROBE_SITES = {
    0x4032DB6C: "spaf-textquery-stub",
    0x4032E130: "chain-head",
    0x44F6D0F8: "chain-cardwav-stub",
    tail.UNITS["spaf-core"][0] + 0x40: "chain-spaf-entry",
    tail.UNITS["chain-shim"][0]: "chain-shim",
    CHAIN_BASE_HANDLER_Z8EXT: "chain-base-handler",
    tail.UNITS["nraw-shim"][0]: "nraw-shim",
    tail.UNITS["liveguard-shim"][0]: "liveguard-shim",
    tail.UNITS["spaf-defaults-shim"][0]: "spaf-defaults-shim",
    tail.UNITS["spaf-defaults-shim"][0] + 0x40: "spaf-defaults-entry-1",
    tail.UNITS["spaf-defaults-shim"][0] + 0x80: "spaf-defaults-entry-2",
    tail.UNITS["spaf-arena"][0]: "spaf-arena",
}
# 事件驱动位（静置冒烟预期不命中，不作为门禁）。默认全开跳板的两个菜单入口
# （0x44F74040、0x44F74080）也在其中。
EVENT_DRIVEN = {
    "spaf-defaults-entry-1",
    "spaf-defaults-entry-2",
    "nraw-shim",
    "liveguard-shim",
    "spaf-defaults-shim",
    "spaf-arena",
}
# 六级链门禁（无卡与带卡均强制全部命中）
CHAIN_GATES = {
    "spaf-textquery-stub",
    "chain-head",
    "chain-cardwav-stub",
    "chain-spaf-entry",
    "chain-shim",
    "chain-base-handler",
}
# z8-extended C 4.71 底座（第一回退包 05.01.p0）的断点表与门禁。底座不含叠加层，
# 本模块在底座上只探两处：文本链链头 0x4032E130 和它跳转到的处理器 0x401EE070，
# 两处都是门禁。
Z8EXT_BASE_PROBE_SITES: dict[int, str] = {
    0x4032E130: "chain-head",
    CHAIN_BASE_HANDLER_Z8EXT: "chain-base-handler",
}
Z8EXT_BASE_GATES: frozenset[str] = frozenset({"chain-head", "chain-base-handler"})


def _probe_run_loop(
    g, peer, sites, gate_vas, seconds, *, clock, spi8, spi9
) -> tuple[dict[int, int], set[int]]:
    """带 lab 的对端运行客体，直到 gate_vas 全部命中或 seconds 用完。

    每轮照 lab 的 _run_worker：query-status 说客体在运行，就 tick 时钟对端、读
    serial-state、给两个 SPI 对端和 MCU 对端时钟。说不在运行，先让 MCU 对端处理它的
    边界，再读 4 个核的 PC（HMP info registers）；对端处理过也读，因为命中可能与 MCU
    边界落在同一次停机里。PC 在断点表里就计数并当场摘掉断点，链上每处只执行一次，
    摘掉才算单次命中。对端没处理、PC 都不在表里、也不是 MCU 对端自己停下客体
    （clock_if_ready 返回 True）之后的那次停机，才抛「unexpected VM stop」并列出 4 个
    核的 PC。少了 SPI 对端时客体静默停滞，不报错也不停机，所以循环只能靠时限结束。
    gate_vas 为空时没有要等的断点，只按时限运行（带卡轮询控制块用）。

    返回 hits（位址到次数）与仍未命中、断点还装着的位址集合。
    """
    installed = set(sites)
    hits: dict[int, int] = {}
    peer_stopped = False
    deadline = time.monotonic() + seconds

    def gates_pending() -> bool:
        return not gate_vas or bool(gate_vas & installed)

    g.qmp.command("cont")
    while time.monotonic() < deadline and gates_pending():
        if not g.qmp.command("query-status")["running"]:
            handled = peer.handle()
            # 对端处理过也读 PC：命中可能与 MCU 边界落在同一次停机里，跳过会漏计
            pcs = {}
            for cpu in range(4):
                m = re.search(r"\bPC=([0-9a-fA-F]+)", g.qmp.hmp("info registers", cpu))
                if m:
                    pcs[cpu] = int(m.group(1), 16)
            matched = set(pcs.values()) & installed
            for pc in sorted(matched):
                hits[pc] = hits.get(pc, 0) + 1
                g.rsp(f"z1,{pc:x},4")
                installed.discard(pc)
            # 对端没处理、PC 都不在表里、也不是对端自己停的客体，才算意外停机
            if not handled and not matched and not peer_stopped:
                pcs_text = ", ".join(f"cpu{cpu}={pc:#x}" for cpu, pc in sorted(pcs.items()))
                raise RuntimeError(
                    "unexpected VM stop outside installed probe breakpoints "
                    f"({pcs_text or 'no PCs'})"
                )
            peer_stopped = False
            if not gates_pending():
                break
            g.qmp.command("cont")
            continue
        clock.tick()
        channels = json.loads(
            g.qmp.command("qom-get", path="/machine", property="serial-state")
        )
        spi_worked = spi8.clock_if_ready(channels[8]) or spi9.clock_if_ready(channels[9])
        if peer.clock_if_ready(channels):
            peer_stopped = True
            continue
        if not spi_worked:
            time.sleep(0.002)
    return hits, installed


def execution_probe(
    main: Path,
    out_dir: Path,
    seconds: int = 150,
    card: Path | None = None,
    expect_active: bool | None = None,
    expect_bypass_reason: int | None = None,
    expect_boot_cfg_mask: int | None = None,
    probe_sites: dict[int, str] | None = None,
    gates: AbstractSet[str] | None = None,
    expect_enabled_mask: int = NF_MOD_ALL,
) -> dict:
    """以断点计数证明合成新增代码在整机引导/菜单流中被执行，并在带卡时读取控制态。

    进程内用 lab 的 Z8LabGuest 引导，在停机态装断点，带 lab 的对端运行；门禁位点的
    断点全部命中或 seconds 用完为止。无卡和带卡均将处理器 0x401EE070
    ("chain-base-handler") 纳入 6 级链门禁。当 card 不为 None 时，在 6 个链断点
    全部命中并摘除后，通过 qtest read_nf_ctrl(g) 轮询等待 boot_phase in (2, 3)
    终态（每段运行 35 秒墙钟，避免 10 秒切片反复重置 phase=0），校验 magic ==
    0x31464E5A 后将 nf_ctrl 原样写入返回字典。

    probe_sites 是断点表（地址到名称），gates 是其中必须全部命中的名称集合。
    两者为 None 时取 PROBE_SITES 与 CHAIN_GATES。
    gates 是空集合时抛 ValueError。给了 probe_sites 而没给 gates 时也抛 ValueError，
    因为默认的 CHAIN_GATES 未必在传入的断点表里。
    z8-extended 底座传 Z8EXT_BASE_PROBE_SITES 与 Z8EXT_BASE_GATES。
    expect_enabled_mask 是 expect_active 为 True 时 enabled_mask 的期望值。
    它的默认值是 NF_MOD_ALL（0x1FF），z8-extended C 4.71 底座与底座上的合成都用这个值。
    返回字典多一个键 probe_sites，值是本次用的断点表（{十六进制地址: 名称}）。
    """
    sites = probe_sites if probe_sites is not None else PROBE_SITES
    required = set(gates) if gates is not None else CHAIN_GATES
    if gates is not None and not required:
        raise ValueError("gates must not be empty")
    if probe_sites is not None and gates is None:
        raise ValueError(
            f"probe_sites was given without gates. "
            f"The default gates are {sorted(CHAIN_GATES)}."
        )
    unknown = sorted(required - set(sites.values()))
    if unknown:
        raise ValueError(
            f"gates: unknown {unknown}, allowed {sorted(set(sites.values()))}"
        )
    if (
        isinstance(expect_enabled_mask, bool)
        or not isinstance(expect_enabled_mask, int)
        or expect_enabled_mask <= 0
    ):
        raise ValueError(
            f"expect_enabled_mask must be a positive int (got {expect_enabled_mask!r})"
        )
    if card is None and expect_active is not None:
        raise ValueError("expect_active requires card to be provided (got card=None)")
    if card is None and expect_bypass_reason is not None:
        raise ValueError("expect_bypass_reason requires card to be provided (got card=None)")
    if card is None and expect_boot_cfg_mask is not None:
        raise ValueError("expect_boot_cfg_mask requires card to be provided (got card=None)")
    if expect_bypass_reason is not None and (
        isinstance(expect_bypass_reason, bool) or not isinstance(expect_bypass_reason, int)
    ):
        raise ValueError(
            f"expect_bypass_reason must be an int or None (got {expect_bypass_reason!r})"
        )
    if expect_boot_cfg_mask is not None and (
        isinstance(expect_boot_cfg_mask, bool)
        or not isinstance(expect_boot_cfg_mask, int)
        or expect_boot_cfg_mask < 0
    ):
        raise ValueError(
            f"expect_boot_cfg_mask must be a non-negative int or None (got {expect_boot_cfg_mask!r})"
        )
    if expect_active is True and expect_bypass_reason not in (None, NF_BYPASS_NONE):
        raise ValueError(
            f"expect_active=True conflicts with expect_bypass_reason={expect_bypass_reason}"
        )
    if expect_active is False and expect_boot_cfg_mask:
        raise ValueError(
            f"expect_active=False conflicts with expect_boot_cfg_mask={expect_boot_cfg_mask:#x}"
        )

    card_path = _validate_card(card) if card is not None else None
    _validate_seconds(seconds)
    main = Path(main)
    out_dir = Path(out_dir)
    _validate_main_out_dir(main, out_dir)
    _require_lab_tools()
    lab = _import_lab()
    import ccomp_command_peer
    import service_z9_mcu
    import z8_properties

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)

    # 与 lab 的 _run_worker 相同：对端读客体内存不再逐字落盘成 .bin 并算 SHA-256
    service_z9_mcu.save = lab._fast_pgi_save

    class LabMcuPeer(service_z9_mcu.Peer):
        """lab 的 MCU 对端：应答先交给 ccomp_command_peer。"""

        def queue_reply(self, wire):
            if ccomp_command_peer.queue_reply(self, wire):
                return
            super().queue_reply(wire)

    g = lab.Z8LabGuest(
        firmware=main,
        binary=QEMU_BIN,
        raw=SENSOR_RAW,
        out=out_dir,
        card=card_path,
        scanout_live=None,
    )
    gate_vas = {va for va, name in sites.items() if name in required}
    hits: dict[int, int] = {}
    nf_ctrl: dict | None = None

    with g:
        bindings = lab.boot_z8_any_firmware(g, lambda _msg: None)
        peer = LabMcuPeer(
            g,
            bindings=bindings,
            limit_frames=1024,
            config_reply=True,
            all_mode_replies=True,
        )
        # Peer.__init__ 只接受 256、512、1024，所以照 lab 自己的运行循环在构造后放宽
        # 记录里的上限，因为 35 秒一段的带卡轮询会超过 1024 帧。
        peer.record["limit_frames"] = 1_000_000
        clock = z8_properties.make_boundary_peer(g)
        spi8 = lab.FastSpiWritePeer(g, channel=8, wire_bits=8)
        spi9 = lab.FastSpiWritePeer(g, channel=9, wire_bits=(9, 16))

        g.qmp.command("stop")  # 停机态装断点（gdb 包要求）
        for va in sites:
            g.rsp(f"Z1,{va:x},4")

        t0 = time.monotonic()
        hits, unhit = _probe_run_loop(
            g, peer, sites, gate_vas, seconds, clock=clock, spi8=spi8, spi9=spi9
        )
        g.qmp.command("stop")
        # 先记下仍未命中的位点，再摘断点
        names_unhit = {sites[va] for va in unhit}
        for va in unhit:
            g.rsp(f"z1,{va:x},4")

        names_hit = {sites[va]: n for va, n in hits.items()}
        missing = required - set(names_hit)
        if missing:
            raise RuntimeError(
                f"chain execution sites not hit in firmware flow: {sorted(missing)}"
            )

        if card_path is not None:
            def _nf_ctrl_ready(ctrl: dict) -> bool:
                if ctrl["magic"] != NF_CTRL_MAGIC or ctrl["boot_phase"] not in (2, 3):
                    return False
                return not (
                    expect_boot_cfg_mask is not None
                    and ctrl["boot_phase"] == 2
                    and (ctrl["boot_cfg_loaded"] & expect_boot_cfg_mask)
                    != expect_boot_cfg_mask
                )

            poll_deadline = max(t0 + seconds, time.monotonic() + 40.0)
            nf_ctrl = read_nf_ctrl(g)
            while not _nf_ctrl_ready(nf_ctrl):
                remaining = poll_deadline - time.monotonic()
                if remaining <= 0:
                    break
                slice_secs = min(35, max(1, int(remaining)))
                _probe_run_loop(
                    g,
                    peer,
                    {},
                    frozenset(),
                    slice_secs,
                    clock=clock,
                    spi8=spi8,
                    spi9=spi9,
                )
                g.qmp.command("stop")
                nf_ctrl = read_nf_ctrl(g)

        peer.close()

    stderr_path = out_dir / "stderr.log"
    if stderr_path.is_file():
        stderr_lower = stderr_path.read_text(errors="replace").lower()
        if "z8_unknown" in stderr_lower:
            raise RuntimeError("Z8_UNKNOWN in qemu stderr during execution_probe")
        if "panic" in stderr_lower:
            raise RuntimeError("panic in qemu stderr during execution_probe")

    result: dict = {
        "hits": {hex(va): n for va, n in hits.items()},
        "names_hit": names_hit,
        "names_unhit": sorted(names_unhit),
        "probe_seconds": seconds,
        "probe_sites": {hex(va): name for va, name in sites.items()},
    }
    if card_path is not None:
        if nf_ctrl is None or nf_ctrl["boot_phase"] not in (2, 3):
            raise RuntimeError(
                f"Z8NfControlState did not reach terminal boot_phase (2 or 3) "
                f"within {seconds}s: {nf_ctrl}"
            )
        if nf_ctrl["magic"] != NF_CTRL_MAGIC:
            raise RuntimeError(
                f"Z8NfControlState magic mismatch: got {nf_ctrl['magic']:#x}, "
                f"expected {NF_CTRL_MAGIC:#x} ({nf_ctrl})"
            )
        if expect_active is True and not (
            nf_ctrl["boot_phase"] == 2
            and nf_ctrl["safe_bypass"] == 0
            and nf_ctrl["bypass_reason"] == NF_BYPASS_NONE
            and nf_ctrl["enabled_mask"] == expect_enabled_mask
            and nf_ctrl["active_drive"] in (1, 2)
        ):
            raise RuntimeError(
                f"expected active Z8NfControlState, got {nf_ctrl}"
            )
        if expect_active is False and not (
            nf_ctrl["boot_phase"] == 3
            and nf_ctrl["safe_bypass"] == 1
            and nf_ctrl["enabled_mask"] == 0
        ):
            raise RuntimeError(
                f"expected bypass Z8NfControlState, got {nf_ctrl}"
            )
        if (
            expect_bypass_reason is not None
            and nf_ctrl["bypass_reason"] != expect_bypass_reason
        ):
            raise RuntimeError(
                f"expected Z8NfControlState bypass_reason={expect_bypass_reason}, "
                f"got {nf_ctrl['bypass_reason']} ({nf_ctrl})"
            )
        if (
            expect_boot_cfg_mask is not None
            and (nf_ctrl["boot_cfg_loaded"] & expect_boot_cfg_mask)
            != expect_boot_cfg_mask
        ):
            raise RuntimeError(
                f"expected Z8NfControlState boot_cfg_loaded mask "
                f"{expect_boot_cfg_mask:#x}, got {nf_ctrl['boot_cfg_loaded']:#x} ({nf_ctrl})"
            )
        result["nf_ctrl"] = nf_ctrl
    return result


# ---- 固定按键菜单巡检（lab 的 HTTP 接口）----


def _key_event_count(status: dict, key: str) -> int:
    """快照 events 里该键的按键事件条数。lab 每处理一次 /api/key 记一条 `按键: <键名> (hold=...)`。"""
    prefix = f"{LAB_KEY_EVENT_PREFIX}{key}"
    return sum(
        1
        for event in status.get("events") or []
        if isinstance(event, dict) and str(event.get("msg") or "").startswith(prefix)
    )


def _post_key(lab: _LabSession, label: str, key: str) -> None:
    """`POST /api/key` 排一次轻点；lab 不收（如 400 unknown key）时抛 RuntimeError。"""
    code, resp = _http_json(
        lab.opener,
        f"{lab.base_url}/api/key",
        method="POST",
        body={"key": key, "hold_s": LAB_KEY_HOLD_S},
    )
    if code != 200 or not isinstance(resp, dict) or resp.get("ok") is not True:
        raise RuntimeError(f"POST /api/key for {label} failed ({code}): {resp!r}")


def _walk_keys(lab: _LabSession, button_seq: Sequence[str], deadline: float) -> list[dict]:
    """逐键 POST 并等它落地，返回逐键记录（key、page_id、virtual_s）。

    落地指同一拍快照里三件事同时成立：events 里该键的按键事件比按键前多；虚拟时间比
    按键前前进至少 LAB_KEY_ADVANCE_VT 秒；排队的按键动作清零（按下、释放、间隔都执行
    完）。lab 对 menu 类按键先释放引导后一直按着的半按，再等 1 秒虚拟时间才按下，所以
    第一个键的事件来得晚。每键的等待受整体 deadline 与 LAB_KEY_WAIT 的较早者限制。
    """
    key_events: list[dict] = []
    for idx, key in enumerate(button_seq, start=1):
        key_deadline = min(deadline, time.monotonic() + LAB_KEY_WAIT)
        label = f"key {idx}/{len(button_seq)} ({key})"
        pre = lab.await_status(key_deadline, f"before {label}")
        pre_vt = _virtual_s(pre)
        seen = _key_event_count(pre, key)
        _post_key(lab, label, key)
        while True:
            status = lab.await_status(key_deadline, f"waiting for {label}")
            if (
                _key_event_count(status, key) > seen
                and _virtual_s(status) >= pre_vt + LAB_KEY_ADVANCE_VT
                and _pending_actions(status) == 0
            ):
                key_events.append(
                    {
                        "key": key,
                        "page_id": _menu_page_id(status),
                        "virtual_s": status.get("virtual_s"),
                    }
                )
                break
            if time.monotonic() >= key_deadline:
                raise RuntimeError(
                    f"timed out waiting for {label} to land (pre_vt={pre_vt:.2f}): "
                    f"last status sample: {_status_line(status)}"
                )
            time.sleep(LAB_KEY_POLL_INTERVAL)
    return key_events


def _wait_settled(lab: _LabSession, last_vt: float, deadline: float) -> None:
    """末键落地后、截图前，等排队的按键动作清零且虚拟时间再前进 LAB_KEY_SETTLE_VT 秒。"""
    while True:
        status = lab.await_status(deadline, "settling after the last key")
        if _pending_actions(status) == 0 and _virtual_s(status) >= last_vt + LAB_KEY_SETTLE_VT:
            return
        if time.monotonic() >= deadline:
            raise RuntimeError(
                f"timed out settling after the last key (last_vt={last_vt:.2f}): "
                f"last status sample: {_status_line(status)}"
            )
        time.sleep(LAB_KEY_POLL_INTERVAL)


def _save_screenshot(lab: _LabSession, path: Path) -> int:
    """`GET /api/screenshot.png` 把当前 LCD 画面存到 path，返回状态码；非 200 时不写文件。"""
    code, png = _http_bytes(lab.opener, f"{lab.base_url}/api/screenshot.png")
    if code == 200:
        path.write_bytes(png)
    return code


def menu_walk_smoke(
    main: Path,
    out_dir: Path,
    card: Path,
    buttons: Sequence[str] = V5_MENU_SEQUENCE,
    seconds: int = 240,
    expect_final_page: int | None = None,
) -> SmokeResult:
    """带卡在 lab 上跑固定按键序列，逐键记录菜单页 id，末页截图存 final.png。

    等到 `ready` 后逐键 `POST /api/key`，每键等它落地（见 `_walk_keys`）并记下
    `diag.menu.page_id`。门禁与 boot_smoke 的 12 项相同，按停止请求之前的快照判定，只有
    `frames_advancing` 只比 `lcd_frames`：实时取景在菜单里关闭，`raw_frames` 合法地停止
    前进，LCD 必须一直刷新。另要求 `final.png` 是非空 PNG，给了 `expect_final_page` 时
    末键后的页面 id 等于它。

    门禁通过与否都写 `out_dir/result.json`（比引导冒烟多 `key_events` 与 `final_png`
    两个键）。本函数只证明按键投递、无卡死无 panic，不替代页面内容的人工核验。
    """
    card_path = _validate_card(card)
    button_seq = _validate_buttons(buttons)
    _validate_seconds(seconds)
    if expect_final_page is not None and (
        isinstance(expect_final_page, bool)
        or not isinstance(expect_final_page, int)
        or expect_final_page < 0
    ):
        raise ValueError(
            f"expect_final_page must be a non-negative int or None (got {expect_final_page!r})"
        )

    main = Path(main)
    out_dir = Path(out_dir)
    _validate_main_out_dir(main, out_dir)
    _require_lab_tools()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    final_png = out_dir / FINAL_PNG
    with _LabSession(main.resolve(), out_dir.resolve(), card_path) as lab:
        deadline = lab.started + seconds
        lab.wait_until_ready(deadline)
        key_events = _walk_keys(lab, button_seq, deadline)
        _wait_settled(lab, _virtual_s(key_events[-1]), deadline)
        screenshot_code = _save_screenshot(lab, final_png)
        lab.wait_for_fresh_status(deadline + LAB_FRESH_WAIT)
        lab.stop()
        exit_code = lab.exit_code
        process_stderr = lab.process_stderr

    gates = _lab_gates(
        out_dir,
        lab.samples,
        exit_code,
        process_stderr=process_stderr,
        advancing_keys=("lcd_frames",),
    )
    log_path = out_dir / LAB_STDERR_LOG
    result = {
        "gates": gates,
        "status_samples": lab.samples,
        "lab_stopped": lab.stop_accepted and exit_code is not None,
        "exit_code": exit_code,
        "stderr_log": str(log_path),
        "key_events": key_events,
        "final_png": str(final_png),
    }
    (out_dir / "result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    _require_lab_gates(
        out_dir, gates, lab.samples, process_stderr=process_stderr, what="menu walk"
    )
    png = final_png.read_bytes() if final_png.is_file() else b""
    if not png.startswith(PNG_SIGNATURE):
        raise RuntimeError(
            f"final screenshot missing, empty or not a PNG "
            f"(GET /api/screenshot.png returned {screenshot_code}, {len(png)} B): {final_png}"
        )
    last_page = key_events[-1]["page_id"]
    if expect_final_page is not None and last_page != expect_final_page:
        raise RuntimeError(
            f"final menu page mismatch after the last key {key_events[-1]['key']!r}: "
            f"got {last_page:#x}, expected {expect_final_page:#x}"
        )
    return SmokeResult(
        out_dir=out_dir,
        result=result,
        stderr=log_path.read_text(errors="replace") if log_path.is_file() else "",
    )
