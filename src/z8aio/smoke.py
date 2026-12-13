"""z8-qemu 引导冒烟与带卡探针（头 less）：变长合成 MAIN 的格式、卡校验与双态门禁。

只调用 z8-qemu/tools/run_native.py 与 full_guest/virtual_card（不修改上游）：

    run_native.py --firmware <合成 MAIN> --experimental-main-sha256 <sha>
        --mcu .local/firmware/EX.bi --qemu .local/build/qemu-system-aarch64
        --raw .local/sensor-14bit.raw --output <fresh> --seconds N [--card <副本>]

不传 --port（头 less、无 Web 控制）。这符合本仓 AGENTS.md 的自主冒烟
边界：启动与结束会话、读取和分析日志/状态/产物，无任何 UI 交互；
菜单导航、按键序列与快门类验证留给用户确认后的交互核验（V5 到 V10）。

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
import struct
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

# r31 No-Fenestra Pure-EL1 控制块（0xA1171B090，6 个小端 u32）
NF_CTRL_VA = 0xA1171B090
NF_CTRL_MAGIC = 0x31464E5A  # 'ZNF1'
NF_MOD_ALL = 0x3F


@dataclass
class SmokeResult:
    out_dir: Path
    result: dict
    stderr: str


def _validate_card(card: Path) -> Path:
    """校验整盘 MBR + exFAT 虚拟卡镜像。

    必须在 boot_smoke 与 execution_probe 入口首行执行（早于工具存在性检查与
    shutil.rmtree），拒绝缺失文件、路径含逗号、缺 MBR 签名、无 MBR 的裸 exFAT
    分区镜像（首分区起始 LBA < 1）以及首分区不是 exFAT 的镜像。
    """
    raw = Path(card)
    if not raw.is_file():
        raise ValueError(f"card image does not exist or is not a regular file: {raw}")
    resolved = raw.resolve()
    if "," in str(resolved):
        raise ValueError(f"card image path cannot contain a comma: {resolved}")
    with resolved.open("rb") as fh:
        header = fh.read(512)
        if len(header) != 512 or header[510:512] != b"\x55\xaa":
            raise ValueError(f"card image missing MBR 0x55AA signature: {resolved}")
        start_lba = struct.unpack_from("<I", header, 454)[0]
        if start_lba < 1:
            raise ValueError(
                f"card image MBR partition 1 start LBA must be >= 1 (got {start_lba}): {resolved}"
            )
        fh.seek(start_lba * 512)
        boot = fh.read(512)
    if len(boot) != 512 or boot[3:11] != b"EXFAT   ":
        raise ValueError(f"card image partition 1 is not exFAT: {resolved}")
    return resolved


def read_nf_ctrl(guest) -> dict:
    """通过 qtest guest.read_bytes 读取并解包 Z8NfControlState 前 24 字节。

    禁止使用 GDB rsp 的 m 命令读取，以免在 QMP 密集阶段触发 gdbstub 卡住。
    """
    raw = guest.read_bytes(NF_CTRL_VA, 24)
    if len(raw) != 24:
        raise RuntimeError(
            f"short qtest read for Z8NfControlState @ {NF_CTRL_VA:#x}: "
            f"got {len(raw)} bytes, expected 24"
        )
    magic, boot_phase, safe_bypass, bypass_reason, enabled_mask, active_drive = (
        struct.unpack("<6I", raw)
    )
    return {
        "magic": magic,
        "boot_phase": boot_phase,
        "safe_bypass": safe_bypass,
        "bypass_reason": bypass_reason,
        "enabled_mask": enabled_mask,
        "active_drive": active_drive,
    }


def boot_smoke(
    main: Path,
    out_dir: Path,
    seconds: int = 120,
    card: Path | None = None,
) -> SmokeResult:
    """以最终变长合成 MAIN 为引导输入跑 z8-qemu 引导冒烟（可选挂载虚拟卡副本）。"""
    card_path = _validate_card(card) if card is not None else None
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


# ---- 执行证据探针（六级链门禁 + 可选带卡控制态读取）----

# 断点计数位点：链上六级（含 r31 处理器 0x401EC470）+ 三个事件驱动位。
# 无卡旁路与带卡激活态下，0x4032E130 文本链均会执行到 0x401EC470；
# nraw 跳板、liveguard 跳板、spaf arena 在静置流预期不命中，如实记录。
PROBE_SITES = {
    0x4032DB6C: "spaf-textquery-stub",
    0x4032E130: "chain-head",
    0x44F6D0F8: "chain-cardwav-stub",
    0x40A32040: "chain-spaf-entry",
    0x40A35000: "chain-shim",
    0x401EC470: "chain-r31-handler",
    0x40A36000: "nraw-shim",
    0x40A37000: "liveguard-shim",
    0x40A33000: "spaf-arena",
}
# 事件驱动位（静置冒烟预期不命中，不作为门禁）
EVENT_DRIVEN = {"nraw-shim", "liveguard-shim", "spaf-arena"}
# 六级链门禁（无卡与带卡均强制全部命中）
CHAIN_GATES = {
    "spaf-textquery-stub",
    "chain-head",
    "chain-cardwav-stub",
    "chain-spaf-entry",
    "chain-shim",
    "chain-r31-handler",
}


def execution_probe(
    main: Path,
    out_dir: Path,
    seconds: int = 150,
    card: Path | None = None,
    expect_active: bool | None = None,
) -> dict:
    """以断点计数证明合成新增代码在整机引导/菜单流中被执行，并在带卡时读取控制态。

    无卡和带卡均将 0x401EC470 ("chain-r31-handler") 纳入 6 级链门禁。
    当 card 不为 None 时，在 6 个链断点全部命中并摘除后，通过 qtest
    read_nf_ctrl(g) 轮询等待 boot_phase in (2, 3) 终态（单次 stream_run
    时长 35 秒墙钟，避免 10 秒切片反复重置 phase=0），校验 magic ==
    0x31464E5A 后将 nf_ctrl 原样写入返回字典。
    """
    import re
    import sys
    import time as _time

    if card is None and expect_active is not None:
        raise ValueError("expect_active requires card to be provided (got card=None)")
    card_path = _validate_card(card) if card is not None else None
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

        gate_vas = {va for va, name in PROBE_SITES.items() if name in CHAIN_GATES}
        hits: dict[int, int] = {}
        nf_ctrl: dict | None = None

        with g:
            boot(g)
            g.qmp.command("stop")  # 停止态装断点（gdb 包要求）
            installed: set[int] = set()
            for va in PROBE_SITES:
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
                    for cpu in range(4):
                        regs = g.qmp.hmp("info registers", cpu)
                        m = re.search(r"\bPC=([0-9a-fA-F]+)", regs)
                        if m:
                            pc = int(m.group(1), 16)
                            if pc in installed:
                                hits[pc] = hits.get(pc, 0) + 1
                                g.rsp(f"z1,{pc:x},4")
                                installed.discard(pc)
                    if gate_vas & installed:
                        g.qmp.command("cont")
                else:
                    if gate_vas & installed:
                        g.qmp.command("cont")

            g.qmp.command("stop")
            # 先记下仍未命中的位点，再摘断点（摘除会清空 installed）
            names_unhit = {PROBE_SITES[va] for va in installed}
            for va in list(installed):
                g.rsp(f"z1,{va:x},4")
                installed.discard(va)

            names_hit = {PROBE_SITES[va]: n for va, n in hits.items()}
            missing = CHAIN_GATES - set(names_hit)
            if missing:
                raise RuntimeError(
                    f"chain execution sites not hit in firmware flow: {sorted(missing)}"
                )

            if card_path is not None:
                nf_ctrl = read_nf_ctrl(g)
                while (
                    nf_ctrl["magic"] != NF_CTRL_MAGIC
                    or nf_ctrl["boot_phase"] not in (2, 3)
                ):
                    remaining = seconds - (_time.monotonic() - t0)
                    if remaining <= 0:
                        break
                    slice_secs = min(35, max(1, int(remaining)))
                    g.qmp.command("stop")
                    stream_run(g, slice_secs, None)
                    g.qmp.command("stop")
                    nf_ctrl = read_nf_ctrl(g)

        result: dict = {
            "hits": {hex(va): n for va, n in hits.items()},
            "names_hit": names_hit,
            "names_unhit": sorted(names_unhit),
            "probe_seconds": seconds,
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
                and nf_ctrl["enabled_mask"] == NF_MOD_ALL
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
            result["nf_ctrl"] = nf_ctrl
        return result
    finally:
        if sys.path and sys.path[0] == str(tools):
            sys.path.remove(str(tools))
