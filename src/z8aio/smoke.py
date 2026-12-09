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

    with main.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()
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


# ---- 执行证据探针（终审 #4）----

# 断点计数位点：链上五级 + 代表性 span 桩 + 事件驱动位（后者在静置
# 冒烟中预期不命中，如实记录为「未执行」）。实测（2026-12-09）：
# 前五位于 boot + stream（菜单渲染）流中全部命中——链在整机语境
# 真实执行；nraw 跳板需 N-RAW 快照单项更新、liveguard 跳板需已选自定义 WAV
# 的快门请求、arena 需 AF producer 活动方触发，静置流不命中，由 unicorn
# 执行级测试与人工核验覆盖。
PROBE_SITES = {
    0x4032DB6C: "spaf-textquery-stub",
    0x4032E130: "chain-head",
    0x44F6D0F8: "chain-cardwav-stub",
    0x40A32040: "chain-spaf-entry",
    0x40A35000: "chain-shim",
    0x40A36000: "nraw-shim",
    0x40A37000: "liveguard-shim",
    0x40A33000: "spaf-arena",
}
# 事件驱动位（静置冒烟预期不命中，不作为门禁）
EVENT_DRIVEN = {"nraw-shim", "liveguard-shim", "spaf-arena"}


def execution_probe(main: Path, out_dir: Path, seconds: int = 150) -> dict:
    """以断点计数证明合成新增代码在整机引导/菜单流中被执行。

    形态：z8-qemu tools/run.py 的非 native 冒烟（Guest + boot + 流式
    运行，无 EX MCU、无 Web 控制、无逐帧识别）。引导后先装探针断点，
    再以短窗重跑 stream：断点命中表现为 stream 的「Stopped outside
    known peer observation」，捕获后读 PC 记录并摘除断点续跑。
    门禁：链上五级（span 桩/链首/card-wav 桩/spaf 入口/解栈跳板）
    全部至少命中一次。
    """
    import re
    import sys
    import time as _time

    main = Path(main)
    out_dir = Path(out_dir)
    for path, what in ((VENV_PY, "z8-qemu venv python"), (QEMU_BIN, "qemu")):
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
        import full_guest  # noqa: PLC0415
        import rom_inputs  # noqa: PLC0415
        from boot_z8 import boot  # noqa: PLC0415
        from stream import run as stream_run  # noqa: PLC0415

        full_guest.MAIN_SHA = digest  # 补钉 MAIN 换钉（同 run_native 移交）
        g = full_guest.Guest(main, QEMU_BIN, SENSOR_RAW, out_dir)
        g.command[g.command.index("-M") + 1] = g.command[
            g.command.index("-M") + 1
        ].replace("nikon-z8-lab,", "nikon-z8-full-lab,zr-sd-empty-fixture=on,")
        g.command += [
            "-device",
            f"loader,file={main.resolve()},addr=0x40160000,force-raw=on,cpu-num=0",
        ]
        rom_inputs.attach(g)
        hits: dict[int, int] = {}
        with g:
            boot(g)
            g.qmp.command("stop")  # 停止态装断点（gdb 包要求）
            installed: set[int] = set()
            for va in PROBE_SITES:
                g.rsp(f"Z1,{va:x},4")
                installed.add(va)
            budget = 14
            t0 = _time.monotonic()
            while installed and budget and _time.monotonic() - t0 < seconds:
                budget -= 1
                g.qmp.command("stop")  # stream 的 Peer 构造需停止态
                try:
                    stream_run(g, 10, None)
                except RuntimeError as exc:
                    if "Stopped outside" not in str(exc):
                        raise
                    for cpu in range(4):
                        regs = g.qmp.hmp("info registers", cpu)
                        m = re.search(r"\bPC=([0-9a-fA-F]+)", regs)
                        if m:
                            pc = int(m.group(1), 16)
                            if pc in installed:
                                hits[pc] = hits.get(pc, 0) + 1
                                g.rsp(f"z1,{pc:x},4")
                                installed.discard(pc)
                    g.qmp.command("cont")
                else:
                    g.qmp.command("cont")
            g.qmp.command("stop")
            # 先记下仍未命中的位点，再摘断点（摘除会清空 installed）
            names_unhit = {PROBE_SITES[va] for va in installed}
            for va in list(installed):
                g.rsp(f"z1,{va:x},4")
                installed.discard(va)
        names_hit = {PROBE_SITES[va]: n for va, n in hits.items()}
        # 门禁：链上五级必须全命中
        chain_gates = {
            "spaf-textquery-stub",
            "chain-head",
            "chain-cardwav-stub",
            "chain-spaf-entry",
            "chain-shim",
        }
        missing = chain_gates - set(names_hit)
        if missing:
            raise RuntimeError(
                f"chain execution sites not hit in firmware flow: {sorted(missing)}"
            )
        return {
            "hits": {hex(va): n for va, n in hits.items()},
            "names_hit": names_hit,
            "names_unhit": sorted(names_unhit),
            "probe_seconds": seconds,
        }
    finally:
        if sys.path and sys.path[0] == str(tools):
            sys.path.remove(str(tools))
