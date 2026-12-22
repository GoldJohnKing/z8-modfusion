"""z8-qemu 引导冒烟、带卡探针与固定按键菜单巡检。

只调用 z8-qemu/tools/run_native.py 与 full_guest/virtual_card（不修改上游）：

    run_native.py --firmware <合成 MAIN> --experimental-main-sha256 <sha>
        --mcu .local/firmware/EX.bi --qemu .local/build/qemu-system-aarch64
        --raw .local/sensor-14bit.raw --output <fresh> --seconds N [--card <副本>]

`boot_smoke` 不传 --port（无头模式、无 Web 控制）。`menu_walk_smoke` 仅执行用户
已确认的固定按键序列（如 V5 12 步扩展菜单巡检），使用回环临时端口（--port 0）
与 --native-controls，按单键时序驱动并干净停止仿真进程。

门禁条件（任一不满足即抛 RuntimeError）：
- result.json 的 checks 全部通过，数量 ≥ 200（参照系 208，与
  Nikon_Z8_RE 的记录一致）；
- error 为 None、owned_qemu_stopped 为真、无 unexpected stop（干净退出）；
- stderr 与 EX 串口日志零 panic、零 Z8_UNKNOWN；
- 末采样拍摄就绪：raw pipeline ≥ 8 帧、scanout ≥ 8 帧、
  switch > 0 帧、未掉电。
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import signal
import struct
import subprocess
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
Z8Q = REPO_ROOT / "z8-qemu"
VENV_PY = Z8Q / ".local" / "venv" / "bin" / "python"
RUN_NATIVE = Z8Q / "tools" / "run_native.py"
QEMU_BIN = Z8Q / ".local" / "build" / "qemu-system-aarch64"
EX_BI = Z8Q / ".local" / "firmware" / "EX.bi"
SENSOR_RAW = Z8Q / ".local" / "sensor-14bit.raw"

MIN_CHECKS = 200  # 参照系 208（实测与 Nikon_Z8_RE 记录一致）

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


def boot_smoke(
    main: Path,
    out_dir: Path,
    seconds: int = 120,
    card: Path | None = None,
) -> SmokeResult:
    """以最终变长合成 MAIN 为引导输入跑 z8-qemu 引导冒烟（可选挂载虚拟卡副本）。"""
    card_path = _validate_card(card) if card is not None else None
    _validate_seconds(seconds)
    main = Path(main)
    out_dir = Path(out_dir)
    _validate_main_out_dir(main, out_dir)
    _require_native_tools()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)  # Guest 要求输出目录本身不存在

    with main.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()
    cmd = [
        str(VENV_PY),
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
        "--output",
        str(out_dir.resolve()),
        "--seconds",
        str(seconds),
    ]
    if card_path is not None:
        cmd += ["--card", str(card_path)]

    proc = subprocess.run(
        cmd,
        cwd=Z8Q,
        capture_output=True,
        text=True,
        timeout=seconds + 300,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"run_native failed ({proc.returncode}):\n"
            f"stdout: {proc.stdout[-4000:]}\nstderr: {proc.stderr[-4000:]}"
        )
    return _validate_smoke_result(out_dir)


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
# 自有层的位点在合成 MAIN 末尾的尾部四页里（设计 4.4），单元地址取自 tail.UNITS：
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
# 事件驱动位（静置冒烟预期不命中，不作为门禁）。按裁定 R42，默认全开跳板的两个菜单入口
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

    无卡和带卡均将处理器 0x401EE070 ("chain-base-handler") 纳入 6 级链门禁。
    当 card 不为 None 时，在 6 个链断点全部命中并摘除后，通过 qtest
    read_nf_ctrl(g) 轮询等待 boot_phase in (2, 3) 终态（单次 stream_run
    时长 35 秒墙钟，避免 10 秒切片反复重置 phase=0），校验 magic ==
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
    import re
    import sys
    import time as _time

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
    for path, what in (
        (QEMU_BIN, "qemu-system-aarch64"),
        (SENSOR_RAW, "synthetic sensor RAW"),
    ):
        if not path.is_file():
            raise RuntimeError(f"missing {what}: {path}")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)

    with main.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()
    tools = Z8Q / "tools"
    sys.path.insert(0, str(tools))
    try:
        import full_guest
        import rom_inputs
        import virtual_card
        from boot_z8 import boot
        from stream import run as stream_run

        full_guest.MAIN_SHA = digest  # 补钉 MAIN 换钉（同 run_native 移交）
        g = full_guest.Guest(main, QEMU_BIN, SENSOR_RAW, out_dir)
        g.command[g.command.index("-M") + 1] = g.command[
            g.command.index("-M") + 1
        ].replace("nikon-z8-lab,", "nikon-z8-full-lab,zr-sd-empty-fixture=on,")
        g.command += [
            "-device",
            f"loader,file={main.resolve()},addr=0x40160000,force-raw=on,cpu-num=0",
        ]
        if card_path is not None:
            virtual_card.attach(g, card_path, playback=False, native_mcu=False)
        rom_inputs.attach(g)

        gate_vas = {va for va, name in sites.items() if name in required}
        hits: dict[int, int] = {}
        nf_ctrl: dict | None = None

        with g:
            boot(g)
            g.qmp.command("stop")  # 停止态装断点（gdb 包要求）
            installed: set[int] = set()
            for va in sites:
                g.rsp(f"Z1,{va:x},4")
                installed.add(va)

            budget = 24
            t0 = _time.monotonic()
            while (gate_vas & installed) and budget and (_time.monotonic() - t0 < seconds):
                budget -= 1
                remaining = seconds - (_time.monotonic() - t0)
                if remaining <= 0:
                    break
                slice_secs = min(35, max(1, int(remaining)))
                g.qmp.command("stop")  # stream 的 Peer 构造需停止态
                try:
                    stream_run(g, slice_secs, None)
                except RuntimeError as exc:
                    if "Stopped outside" not in str(exc):
                        raise
                    matched = False
                    pcs: list[str] = []
                    for cpu in range(4):
                        regs = g.qmp.hmp("info registers", cpu)
                        m = re.search(r"\bPC=([0-9a-fA-F]+)", regs)
                        if m:
                            pc = int(m.group(1), 16)
                            pcs.append(f"cpu{cpu}={pc:#x}")
                            if pc in installed:
                                hits[pc] = hits.get(pc, 0) + 1
                                g.rsp(f"z1,{pc:x},4")
                                installed.discard(pc)
                                matched = True
                    if not matched:
                        raise RuntimeError(
                            f"unexpected VM stop outside installed probe breakpoints "
                            f"({', '.join(pcs) or 'no PCs'}): {exc}"
                        ) from exc

            g.qmp.command("stop")
            # 先记下仍未命中的位点，再摘断点（摘除会清空 installed）
            names_unhit = {sites[va] for va in installed}
            for va in list(installed):
                g.rsp(f"z1,{va:x},4")
                installed.discard(va)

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

                poll_deadline = max(t0 + seconds, _time.monotonic() + 40.0)
                nf_ctrl = read_nf_ctrl(g)
                while not _nf_ctrl_ready(nf_ctrl):
                    remaining = poll_deadline - _time.monotonic()
                    if remaining <= 0:
                        break
                    slice_secs = min(35, max(1, int(remaining)))
                    g.qmp.command("stop")
                    stream_run(g, slice_secs, None)
                    g.qmp.command("stop")
                    nf_ctrl = read_nf_ctrl(g)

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
    finally:
        if sys.path and sys.path[0] == str(tools):
            sys.path.remove(str(tools))
