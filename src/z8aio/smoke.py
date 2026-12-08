"""z8-qemu 引导冒烟（头 less）：变长合成 MAIN 的格式与引导门禁。

只调用 z8-qemu/tools/run_native.py（不修改上游）：

    run_native.py --firmware <合成 MAIN> --experimental-main-sha256 <sha>
        --mcu .local/firmware/EX.bi --qemu .local/build/qemu-system-aarch64
        --raw .local/sensor-14bit.raw --output <fresh> --seconds N

不传 --port（头 less、无 Web 控制）。这符合本仓 AGENTS.md 的自主冒烟
边界：启动与结束会话、读取和分析日志/状态/产物，无任何 UI 交互；
菜单导航、按键序列与快门类验证留给用户确认后的核验（Task 17）。

门禁条件（任一不满足即抛 RuntimeError）：
- result.json 的 checks 全部通过，数量 ≥ 200（参照系 208，与
  Nikon_Z8_RE 的记录一致）；
- error 为 None、owned_qemu_stopped 为真、无 unexpected stop（干净退出）；
- stderr 与 EX 串口日志零 panic；
- 末采样拍摄就绪：raw pipeline ≥ 8 帧、scanout ≥ 8 帧、
  switch > 0 帧、未掉电。
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
Z8Q = REPO_ROOT / "z8-qemu"
VENV_PY = Z8Q / ".local" / "venv" / "bin" / "python"
RUN_NATIVE = Z8Q / "tools" / "run_native.py"
QEMU_BIN = Z8Q / ".local" / "build" / "qemu-system-aarch64"
EX_BI = Z8Q / ".local" / "firmware" / "EX.bi"
SENSOR_RAW = Z8Q / ".local" / "sensor-14bit.raw"

MIN_CHECKS = 200  # 参照系 208（实测与 Nikon_Z8_RE 记录一致）


@dataclass
class SmokeResult:
    out_dir: Path
    result: dict
    stderr: str


def boot_smoke(main: Path, out_dir: Path, seconds: int = 120) -> SmokeResult:
    """以最终变长合成 MAIN 为引导输入跑 z8-qemu 引导冒烟。"""
    main = Path(main)
    out_dir = Path(out_dir)
    for path, what in (
        (VENV_PY, "z8-qemu venv python"),
        (RUN_NATIVE, "z8-qemu run_native.py"),
        (QEMU_BIN, "qemu-system-aarch64"),
        (EX_BI, "EX MCU image"),
        (SENSOR_RAW, "synthetic sensor RAW"),
    ):
        if not path.is_file():
            raise RuntimeError(f"missing {what}: {path}")
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.parent.mkdir(parents=True, exist_ok=True)  # Guest 要求输出目录本身不存在

    digest = hashlib.file_digest(main.open("rb"), "sha256").hexdigest()
    proc = subprocess.run(
        [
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
        ],
        cwd=Z8Q,
        capture_output=True,
        text=True,
        timeout=seconds + 300,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"run_native failed ({proc.returncode}):\n"
            f"stdout: {proc.stdout[-4000:]}\nstderr: {proc.stderr[-4000:]}"
        )
    result_path = out_dir / "result.json"
    if not result_path.is_file():
        raise RuntimeError(f"no result.json under {out_dir}")
    result = json.loads(result_path.read_text())
    stderr = (out_dir / "stderr.log").read_text(errors="replace")
    smoke = SmokeResult(out_dir=out_dir, result=result, stderr=stderr)

    # ---- 门禁断言 ----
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
