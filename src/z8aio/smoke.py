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

`menu_walk_smoke` 调用 z8-qemu/tools 的 run_native.py 与 full_guest/virtual_card
（不修改上游）。`menu_walk_smoke` 仅执行用户已确认的固定按键序列（如 V5 12 步扩展
菜单巡检），使用回环临时端口（--port 0）与 --native-controls，按单键时序驱动并干净
停止仿真进程。
"""

from __future__ import annotations

import contextlib
import hashlib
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

# run_native.py --native-controls（无 --experimental-playback）支持的按键及其 EX 接触编号
MENU_WALK_BUTTON_CODES: dict[str, int] = {
    "menu": 67,
    "up": 36,
    "down": 37,
    "left": 35,
    "right": 34,
    "ok": 74,
    "half": 7,
    "i": 72,
    "disp": 83,
}
MENU_WALK_BUTTONS: frozenset[str] = frozenset(MENU_WALK_BUTTON_CODES)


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
    """校验按键序列非空且全部为已知的原生非回放按键名。"""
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


def _require_native_tools() -> None:
    for path, what in (
        (VENV_PY, "z8-qemu venv python"),
        (RUN_NATIVE, "z8-qemu run_native.py"),
        (QEMU_BIN, "qemu-system-aarch64"),
        (EX_BI, "EX MCU image"),
        (SENSOR_RAW, "synthetic sensor RAW"),
    ):
        if not path.is_file():
            raise RuntimeError(f"missing {what}: {path}")


def _validate_smoke_result(out_dir: Path) -> SmokeResult:
    """对 run_native.py 产出的 result.json 与日志执行统一门禁断言。"""
    result_path = out_dir / "result.json"
    if not result_path.is_file():
        raise RuntimeError(f"no result.json under {out_dir}")
    result = json.loads(result_path.read_text())
    stderr = (out_dir / "stderr.log").read_text(errors="replace")
    smoke = SmokeResult(out_dir=out_dir, result=result, stderr=stderr)

    checks = result.get("checks", [])
    failed = [c["name"] for c in checks if not c.get("passed")]
    if failed:
        raise RuntimeError(f"smoke checks failed: {failed}")
    if not checks or len(checks) < MIN_CHECKS:
        raise RuntimeError(
            f"smoke check count {len(checks)} below reference floor {MIN_CHECKS}"
        )
    if result.get("error") is not None:
        raise RuntimeError(f"run error recorded: {result['error']}")
    if not result.get("owned_qemu_stopped"):
        raise RuntimeError("emulator not cleanly stopped (owned_qemu_stopped false)")
    if result.get("unexpected_native_stop"):
        raise RuntimeError("unexpected native stop recorded")
    if result.get("native_powered_down"):
        raise RuntimeError("camera powered down during smoke")
    if "z8_unknown" in stderr.lower():
        raise RuntimeError("Z8_UNKNOWN in qemu stderr")
    if "panic" in stderr.lower():
        raise RuntimeError("panic in qemu stderr")
    for log in out_dir.glob("ex-usart*-tx.log"):
        if "panic" in log.read_text(errors="replace").lower():
            raise RuntimeError(f"panic in {log.name}")

    samples = result.get("native_samples", [])
    if not samples:
        raise RuntimeError("no native samples recorded")
    last = samples[-1]
    if last["raw-pipeline-state"]["frames"] < 8:
        raise RuntimeError("liveview raw pipeline not running at sample end")
    if last["engine1548-scanout-state"]["frames"] < 8:
        raise RuntimeError("display scanout not running at sample end")
    if last["native-mcu-switch-state"]["frames"] <= 0:
        raise RuntimeError("native MCU switch idle at sample end")
    if last.get("powered_down"):
        raise RuntimeError("camera powered down during smoke")
    return smoke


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
) -> dict[str, bool]:
    """按模块说明里的 12 项门禁判定一次 lab 运行，末次快照是发停止请求之前的最后一次采样。"""
    last = samples[-1] if samples else {}
    earlier = samples[:-1][-3:]
    phase = str(last.get("phase") or "")
    log_path = out_dir / LAB_STDERR_LOG
    return {
        "reached_ready": any(s.get("ready") is True for s in samples),
        "still_ready": last.get("booted") is True and last.get("ready") is True,
        "raw_frames": _frame_count(last.get("raw_frames")) >= LAB_MIN_FRAMES,
        "lcd_frames": _frame_count(last.get("lcd_frames")) >= LAB_MIN_FRAMES,
        # 只比三拍之前会漏掉最后一拍的冻结，所以末次必须比前三拍（不足三拍时是全部更早的）每一拍都多
        "frames_advancing": bool(earlier)
        and all(
            _frame_count(last.get(key)) > _frame_count(sample.get(key))
            for sample in earlier
            for key in ("raw_frames", "lcd_frames")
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
) -> None:
    """有门禁未通过时抛 RuntimeError，消息列出全部未通过项、末次快照与相关日志。"""
    failed = [name for name, passed in gates.items() if not passed]
    if not failed:
        return
    last = samples[-1] if samples else {}
    lines = [f"lab boot smoke gates failed: {', '.join(failed)}"]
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
) -> dict[str, bool]:
    """判定一次 lab 运行的 12 项门禁：全部通过时返回门禁字典，否则抛 RuntimeError。"""
    gates = _lab_gates(out_dir, samples, exit_code, process_stderr=process_stderr)
    _require_lab_gates(out_dir, gates, samples, process_stderr=process_stderr)
    return gates


def _http_json(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict | str]:
    """向 lab 发一个 JSON 请求，返回状态码与解析后的 JSON（正文不是 JSON 时返回正文文本）。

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
            code, text = resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        code, text = err.code, err.read().decode("utf-8", errors="replace")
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
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    samples: list[dict] = []
    stop_accepted = False
    # lab 的 print 自带 flush；这两项让重定向到文件后的中文输出与错误回溯完整
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")

    def _read(fh) -> str:
        fh.flush()
        fh.seek(0)
        return fh.read().decode("utf-8", errors="replace")

    def _sample() -> dict | None:
        """读一次状态；服务未监听、连接重置、超时或返回不是 JSON 对象时返回 None。"""
        try:
            code, status = _http_json(opener, f"{base_url}/api/status", timeout=5.0)
        except (urllib.error.URLError, TimeoutError, OSError):
            return None
        return status if code == 200 and isinstance(status, dict) else None

    with (
        tempfile.TemporaryFile(mode="w+b") as out_fh,
        tempfile.TemporaryFile(mode="w+b") as err_fh,
    ):
        proc = subprocess.Popen(
            _lab_command(main, out_dir, port, card),
            cwd=REPO_ROOT,
            stdout=out_fh,
            stderr=err_fh,
            env=env,
            start_new_session=True,
        )
        started = time.monotonic()
        deadline = started + seconds

        def _record(status: dict | None) -> None:
            if status is not None:
                samples.append({"t": round(time.monotonic() - started, 2), **status})

        try:
            while time.monotonic() < deadline:
                rc = proc.poll()
                if rc is not None:
                    raise RuntimeError(
                        f"lab exited early with status {rc} "
                        f"{time.monotonic() - started:.1f}s after launch:\n"
                        f"stdout: {_read(out_fh)[-4000:]}\nstderr: {_read(err_fh)[-4000:]}"
                    )
                _record(_sample())
                time.sleep(
                    min(LAB_POLL_INTERVAL, max(0.0, deadline - time.monotonic()))
                )
            # lab 每 1.0 秒刷新一次状态，与采样同频，末次快照偶尔还是上一拍的旧值。
            # 停止前等它刷新（最多再等 LAB_FRESH_WAIT 秒），否则 frames_advancing 把旧值当成冻结。
            while (
                len(samples) >= 2
                and samples[-1].get("wall_s") == samples[-2].get("wall_s")
                and proc.poll() is None
                and time.monotonic() < deadline + LAB_FRESH_WAIT
            ):
                time.sleep(LAB_POLL_INTERVAL / 2)
                _record(_sample())
            try:
                code, _ = _http_json(
                    opener, f"{base_url}/api/stop", method="POST", timeout=10.0
                )
                stop_accepted = code == 200
            except (urllib.error.URLError, TimeoutError, OSError):
                stop_accepted = False
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=LAB_STOP_WAIT)
            except subprocess.TimeoutExpired:
                _stop_lab(proc, opener, base_url)
        finally:
            _stop_lab(proc, opener, base_url)  # 中途出错（含 Ctrl-C）也不留 lab 与 QEMU 进程
        return proc, base_url, samples, _read(err_fh), stop_accepted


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


def _http_request(
    opener: urllib.request.OpenerDirector,
    url: str,
    *,
    method: str = "GET",
    token: str | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict | str]:
    headers = {}
    if token is not None:
        headers["X-Control-Token"] = token
    data = b"" if method == "POST" else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            if resp.headers.get_content_type() == "application/json":
                return resp.status, json.loads(body)
            return resp.status, body
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="replace")
        return err.code, body


def _stop_process_group(
    proc: subprocess.Popen,
    opener: urllib.request.OpenerDirector | None,
    base_url: str | None,
    token: str | None,
) -> None:
    """尽力干净停止仍在运行的 run_native.py 及其私有进程组，不向已回收进程发信号。"""
    if proc.poll() is not None:
        return
    if opener is not None and base_url and token:
        with contextlib.suppress(
            urllib.error.URLError,
            TimeoutError,
            OSError,
            subprocess.TimeoutExpired,
            ValueError,
        ):
            _http_request(opener, f"{base_url}/stop", method="POST", token=token, timeout=5.0)
            proc.wait(timeout=15)
    if proc.poll() is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGTERM)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=8)
    if proc.poll() is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=5)


def menu_walk_smoke(
    main: Path,
    out_dir: Path,
    card: Path,
    buttons: Sequence[str] = V5_MENU_SEQUENCE,
    seconds: int = 240,
    expect_final_ui_mode: int | None = None,
) -> SmokeResult:
    """带卡启动原生控制回环会话，按顺序注入固定按键序列并验证无卡死且干净退出。

    `buttons` 中的每个按键都预期会触发一次显示帧刷新（`frame_version` 递增）。
    本函数验证带卡启动、按键投递、进入菜单态与末页无卡死无 panic，不替代
    页面内容与 Page 0x5D5 的人工核验。
    """
    card_path = _validate_card(card)
    button_seq = _validate_buttons(buttons)
    _validate_seconds(seconds)
    if expect_final_ui_mode is not None and (
        isinstance(expect_final_ui_mode, bool)
        or not isinstance(expect_final_ui_mode, int)
        or expect_final_ui_mode < 0
    ):
        raise ValueError(
            f"expect_final_ui_mode must be a non-negative int or None (got {expect_final_ui_mode!r})"
        )

    main = Path(main)
    out_dir = Path(out_dir)
    _validate_main_out_dir(main, out_dir)
    _require_native_tools()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)

    with main.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()

    cmd = [
        str(VENV_PY),
        "-u",
        str(RUN_NATIVE),
        "--firmware",
        str(main.resolve()),
        "--experimental-main-sha256",
        digest,
        "--mcu",
        str(EX_BI.resolve()),
        "--qemu",
        str(QEMU_BIN.resolve()),
        "--raw",
        str(SENSOR_RAW.resolve()),
        "--card",
        str(card_path),
        "--output",
        str(out_dir.resolve()),
        "--port",
        "0",
        "--native-controls",
        "--seconds",
        str(seconds),
    ]

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base_url: str | None = None
    token: str | None = None
    proc: subprocess.Popen | None = None
    deadline = time.monotonic() + seconds

    def _read_pipe(fh) -> str:
        fh.flush()
        fh.seek(0)
        return fh.read().decode("utf-8", errors="replace")

    with (
        tempfile.TemporaryFile(mode="w+b") as out_fh,
        tempfile.TemporaryFile(mode="w+b") as err_fh,
    ):
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=Z8Q,
                stdout=out_fh,
                stderr=err_fh,
                start_new_session=True,
            )

            def _ensure_alive(phase: str) -> None:
                rc = proc.poll()
                if rc is not None:
                    raise RuntimeError(
                        f"run_native exited early during {phase} ({rc}):\n"
                        f"stdout: {_read_pipe(out_fh)[-4000:]}\n"
                        f"stderr: {_read_pipe(err_fh)[-4000:]}"
                    )

            # 1. 等待 control-endpoint.json（内核通过 --port 0 分配空闲回环端口）
            endpoint_path = out_dir / "control-endpoint.json"
            ep_deadline = min(deadline, time.monotonic() + 30.0)
            while not endpoint_path.is_file():
                _ensure_alive("endpoint startup")
                if time.monotonic() >= ep_deadline:
                    raise RuntimeError(
                        f"control-endpoint.json did not appear under {out_dir}"
                    )
                time.sleep(0.1)
            endpoint = json.loads(endpoint_path.read_text(encoding="utf-8"))
            base_url = str(endpoint["url"]).rstrip("/")
            if not base_url.startswith("http://127.0.0.1:"):
                raise RuntimeError(f"unexpected control endpoint url: {base_url!r}")
            expected_session = endpoint["session"]

            # 2. 获取 /control-session 令牌
            sess_deadline = min(deadline, time.monotonic() + 20.0)
            while token is None:
                _ensure_alive("control-session")
                try:
                    code, payload = _http_request(
                        opener, f"{base_url}/control-session", timeout=5.0
                    )
                    if code == 200 and isinstance(payload, dict):
                        if payload.get("session") != expected_session:
                            raise RuntimeError(
                                f"session mismatch: endpoint={expected_session!r}, "
                                f"http={payload.get('session')!r}"
                            )
                        token = str(payload["token"])
                        break
                except (urllib.error.URLError, TimeoutError, OSError):
                    pass
                if time.monotonic() >= sess_deadline:
                    raise RuntimeError("timed out polling /control-session")
                time.sleep(0.2)

            def _get_state(stage_deadline: float, phase: str) -> dict:
                last_err: Exception | None = None
                for attempt in range(5):
                    _ensure_alive(phase)
                    try:
                        code, payload = _http_request(
                            opener, f"{base_url}/state", timeout=10.0
                        )
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        last_err = exc
                        if attempt == 4 or time.monotonic() >= stage_deadline:
                            break
                        time.sleep(min(0.25, max(0.0, stage_deadline - time.monotonic())))
                        continue
                    if code != 200 or not isinstance(payload, dict):
                        raise RuntimeError(f"GET /state failed ({code}): {payload!r}")
                    return payload
                raise RuntimeError(
                    f"GET /state failed after retries during {phase}: {last_err!r}"
                ) from last_err

            # 3. 轮询 /state 直到拍摄就绪
            state: dict | None = None
            while time.monotonic() < deadline:
                state = _get_state(deadline, "waiting for shooting-ready")
                if state.get("powered_down"):
                    raise RuntimeError(f"camera powered down before ready: {state}")
                if state.get("ready") is True and state.get("frame_version", 0) > 0:
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError(
                    f"timed out waiting for shooting-ready state: {state}"
                )

            allowed = set(state.get("allowed_buttons", []))
            missing_buttons = sorted(set(button_seq) - allowed)
            if missing_buttons:
                raise RuntimeError(
                    f"emulator does not allow requested buttons {missing_buttons}: "
                    f"allowed={sorted(allowed)}"
                )

            # 4. 逐键投递并等待界面响应刷新
            post_last_display_frames = int(state.get("display_frames", 0))
            post_last_fv = int(state.get("frame_version", 0))
            for idx, btn in enumerate(button_seq, start=1):
                btn_deadline = min(deadline, time.monotonic() + 60.0)
                while True:
                    while True:
                        pre_state = _get_state(
                            btn_deadline, f"before button {idx}/{len(button_seq)} ({btn})"
                        )
                        if pre_state.get("powered_down"):
                            raise RuntimeError(
                                f"camera powered down before button {idx} ({btn}): {pre_state}"
                            )
                        if pre_state.get("ready") is True:
                            break
                        if time.monotonic() >= btn_deadline:
                            raise RuntimeError(
                                f"timed out waiting for ready state before button "
                                f"{idx}/{len(button_seq)} ({btn}): last_state={pre_state}"
                            )
                        time.sleep(0.2)
                    pre_fv = int(pre_state["frame_version"])
                    pre_vt = float(pre_state.get("virtual_seconds", 0.0))

                    code, resp = _http_request(
                        opener,
                        f"{base_url}/button/{btn}",
                        method="POST",
                        token=token,
                        timeout=10.0,
                    )
                    if code == 503:
                        if time.monotonic() >= btn_deadline:
                            raise RuntimeError(
                                f"POST /button/{btn} (#{idx}) failed (503) at deadline: {resp!r}"
                            )
                        time.sleep(min(0.2, max(0.0, btn_deadline - time.monotonic())))
                        continue
                    if code != 202 or not isinstance(resp, dict):
                        raise RuntimeError(
                            f"POST /button/{btn} (#{idx}) failed ({code}): {resp!r}"
                        )
                    break

                queued = int(resp["queued"])
                if queued != idx:
                    raise RuntimeError(
                        f"unexpected queued counter for button {btn} (#{idx}): "
                        f"got {queued}, expected {idx}"
                    )
                while True:
                    cur = _get_state(
                        btn_deadline, f"waiting button {idx}/{len(button_seq)} ({btn})"
                    )
                    if cur.get("powered_down"):
                        raise RuntimeError(
                            f"camera powered down after button {idx} ({btn}): {cur}"
                        )
                    if int(cur.get("cancelled_inputs", 0)) > 0:
                        raise RuntimeError(
                            f"control inputs cancelled during button {idx} ({btn}): {cur}"
                        )
                    sent_ok = int(cur["sent_inputs"]) >= queued and int(
                        cur.get("queued_inputs", 0)
                    ) == 0
                    ready_ok = cur.get("ready") is True
                    frame_ok = int(cur["frame_version"]) > pre_fv
                    # 兼顾按键释放与冷却（0.25s 按住 + 0.25s 冷却）
                    paced_ok = float(cur.get("virtual_seconds", 0.0)) >= pre_vt + 0.55
                    if sent_ok and ready_ok and frame_ok and paced_ok:
                        state = cur
                        post_last_display_frames = int(cur.get("display_frames", 0))
                        post_last_fv = int(cur["frame_version"])
                        break
                    if time.monotonic() >= btn_deadline:
                        raise RuntimeError(
                            f"timed out waiting for button {idx}/{len(button_seq)} "
                            f"({btn}) to take effect (pre_fv={pre_fv}, pre_vt={pre_vt:.2f}): "
                            f"last_state={cur}"
                        )
                    time.sleep(0.25)

            # 5. 最终按键落地后，确认扫描输出继续推进（防末页卡死或冻屏）
            settle_deadline = min(deadline, time.monotonic() + 30.0)
            post_vt = float(state.get("virtual_seconds", 0.0))
            healthy_ticks = 0
            last_seen_df = post_last_display_frames
            while True:
                cur = _get_state(settle_deadline, "post-walk liveness check")
                if cur.get("powered_down"):
                    raise RuntimeError(f"camera powered down on final menu page: {cur}")
                if int(cur.get("cancelled_inputs", 0)) > 0:
                    raise RuntimeError(f"inputs cancelled during settle: {cur}")
                df = int(cur.get("display_frames", 0))
                fv = int(cur["frame_version"])
                vt = float(cur.get("virtual_seconds", 0.0))
                if df > last_seen_df:
                    healthy_ticks += 1
                    last_seen_df = df
                frames_advancing = (
                    (fv >= post_last_fv + 2)
                    or (
                        healthy_ticks >= 2
                        and df >= post_last_display_frames + 2
                        and vt >= post_vt + 0.5
                    )
                )
                if cur.get("ready") is True and frames_advancing:
                    final_state = cur
                    break
                if time.monotonic() >= settle_deadline:
                    raise RuntimeError(
                        f"display frames stopped advancing after final button "
                        f"(post_df={post_last_display_frames}, post_fv={post_last_fv}, "
                        f"ticks={healthy_ticks}): last_state={cur}"
                    )
                time.sleep(0.35)

            # 6. 干净停止并等待 run_native.py 正常写完 result.json 退出
            code, stop_body = _http_request(
                opener, f"{base_url}/stop", method="POST", token=token, timeout=10.0
            )
            if code != 200:
                raise RuntimeError(f"POST /stop failed ({code}): {stop_body!r}")
            try:
                rc = proc.wait(timeout=60)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    "run_native did not exit within 60s after POST /stop"
                ) from exc

            launcher_stdout = _read_pipe(out_fh)
            launcher_stderr = _read_pipe(err_fh)
            if rc != 0:
                raise RuntimeError(
                    f"run_native exited with status {rc} after /stop:\n"
                    f"stdout: {launcher_stdout[-4000:]}\n"
                    f"stderr: {launcher_stderr[-4000:]}"
                )
            stderr_lower = launcher_stderr.lower()
            for marker in ("traceback", "panic", "z8_unknown"):
                if marker in stderr_lower:
                    raise RuntimeError(
                        f"run_native recorded {marker} in stderr:\n{launcher_stderr[-4000:]}"
                    )
        finally:
            if proc is not None:
                _stop_process_group(proc, opener, base_url, token)

    # 7. 复用 boot_smoke 全部门禁，并追加交互投递计数、截图与 UI 模式校验
    smoke = _validate_smoke_result(out_dir)

    if int(final_state["sent_inputs"]) != len(button_seq):
        raise RuntimeError(
            f"sent_inputs mismatch: got {final_state['sent_inputs']}, "
            f"expected {len(button_seq)}"
        )
    if int(final_state["submitted_inputs"]) != len(button_seq):
        raise RuntimeError(
            f"submitted_inputs mismatch: got {final_state['submitted_inputs']}, "
            f"expected {len(button_seq)}"
        )
    if int(final_state.get("cancelled_inputs", 0)) != 0:
        raise RuntimeError(
            f"cancelled_inputs non-zero: {final_state['cancelled_inputs']}"
        )

    events = smoke.result.get("native_interactive_inputs", [])
    if len(events) != len(button_seq):
        raise RuntimeError(
            f"native_interactive_inputs count {len(events)} != {len(button_seq)}: {events}"
        )
    bad_events = [e for e in events if e.get("kind") != "button"]
    if bad_events:
        raise RuntimeError(f"unexpected native_interactive_inputs events: {bad_events}")
    expected_codes = [MENU_WALK_BUTTON_CODES[b] for b in button_seq]
    actual_codes = [e.get("value") for e in events]
    if actual_codes != expected_codes:
        raise RuntimeError(
            f"delivered button code sequence mismatch: got {actual_codes}, "
            f"expected {expected_codes}"
        )

    last_sample = smoke.result["native_samples"][-1]
    if last_sample["engine1548-scanout-state"]["frames"] <= post_last_display_frames:
        raise RuntimeError(
            "display scanout did not advance past final button press in result.json"
        )

    final_png = out_dir / "final.png"
    if not final_png.is_file():
        raise RuntimeError(f"missing final screenshot: {final_png}")
    png_size = final_png.stat().st_size
    if png_size < 8:
        raise RuntimeError(
            f"final screenshot is empty or truncated ({png_size} B): {final_png}"
        )
    with final_png.open("rb") as fh:
        png_sig = fh.read(8)
    if png_sig != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"final screenshot missing PNG header: {final_png}")

    if expect_final_ui_mode is not None:
        ui_hex = last_sample.get("ui_control_hex")
        if not isinstance(ui_hex, str):
            raise RuntimeError(f"final native sample missing ui_control_hex: {last_sample}")
        try:
            ui_bytes = bytes.fromhex(ui_hex)
        except ValueError as exc:
            raise RuntimeError(
                f"invalid ui_control_hex in final native sample: {ui_hex!r}"
            ) from exc
        if len(ui_bytes) < 8:
            raise RuntimeError(
                f"ui_control_hex too short ({len(ui_bytes)} B): {ui_hex!r}"
            )
        actual_ui_mode = int.from_bytes(ui_bytes[4:8], "little")
        if actual_ui_mode != expect_final_ui_mode:
            raise RuntimeError(
                f"final UI mode mismatch: got {actual_ui_mode}, "
                f"expected {expect_final_ui_mode} (ui_control_hex={ui_hex})"
            )

    return smoke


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
    边界；没处理时读 4 个核的 PC（HMP info registers）。PC 在断点表里就计数并当场摘掉
    断点，链上每处只执行一次，摘掉才算单次命中。PC 都不在表里就抛「unexpected VM
    stop」并列出 4 个核的 PC；MCU 对端自己停下客体（clock_if_ready 返回 True）之后的
    那次停机不算意外。少了 SPI 对端时客体静默停滞，不报错也不停机，所以循环只能靠
    时限结束。gate_vas 为空时没有要等的断点，只按时限运行（带卡轮询控制块用）。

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
            if not peer.handle():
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
                if not matched and not peer_stopped:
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
