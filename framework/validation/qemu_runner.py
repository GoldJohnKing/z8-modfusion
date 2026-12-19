"""Automated non-UI z8-qemu V3 smoke and execution-probe runner.

Migrates the headless boot smoke, chain execution probe, Z8NfControlState
qtest reader, and virtual card safety helpers into ``framework.validation``
without any dependency on ``z8aio``.

Interactive UI inspection (V4) and real-device flashing (V5) are intentionally
excluded and always remain ``NOT_TESTED``.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..core.artifacts import EvidenceStatus
from .models import ValidationLevel, ValidationResult, ValidationStatus

DEFAULT_REPO_ROOT = Path(__file__).resolve().parents[2]
MIN_CHECKS = 200

# r32 No-Fenestra Pure-EL1 control block (0xA1171B090, 112 bytes; z8_nf_shared.h)
NF_CTRL_VA = 0xA1171B090
NF_CTRL_SIZE = 112
NF_CTRL_MAGIC = 0x31464E5A  # 'ZNF1'
NF_MOD_ALL = 0x3F
NF_BYPASS_NONE = 0
NF_BYPASS_NO_CARD = 1
NF_BYPASS_SAFE_FLAG = 2

# Hardware breakpoint sites: 6-stage chain gates + 4 event-driven sites.
PROBE_SITES: dict[int, str] = {
    0x4032DB6C: "spaf-textquery-stub",
    0x4032E130: "chain-head",
    0x44F6D0F8: "chain-cardwav-stub",
    0x40A32040: "chain-spaf-entry",
    0x40A35000: "chain-shim",
    0x401EC618: "chain-base-handler",
    0x40A36000: "nraw-shim",
    0x40A37000: "liveguard-shim",
    0x40A38000: "spaf-defaults-shim",
    0x40A33000: "spaf-arena",
}
EVENT_DRIVEN: frozenset[str] = frozenset(
    {
        "nraw-shim",
        "liveguard-shim",
        "spaf-defaults-shim",
        "spaf-arena",
    }
)
CHAIN_GATES: frozenset[str] = frozenset(
    {
        "spaf-textquery-stub",
        "chain-head",
        "chain-cardwav-stub",
        "chain-spaf-entry",
        "chain-shim",
        "chain-base-handler",
    }
)
CHAIN_GATE_VAS: tuple[int, ...] = tuple(
    va for va, name in PROBE_SITES.items() if name in CHAIN_GATES
)

# Template card filenames expected under build/cards/ for V3 card probes.
V3_EMPTY_CARD_NAME = "fen-empty-r31.raw"
V3_SAFE_CARD_NAME = "fen-safe-r31.raw"
V3_LEGACY_CARD_NAME = "fen-legacy-r17.raw"


@dataclass(frozen=True)
class QemuSmokeConfig:
    """Paths and gate thresholds for automated non-UI z8-qemu V3 probes."""

    repo_root: Path = DEFAULT_REPO_ROOT
    qemu_bin: Path | None = None
    venv_py: Path | None = None
    run_native: Path | None = None
    ex_bi: Path | None = None
    sensor_raw: Path | None = None
    min_checks: int = MIN_CHECKS

    def __post_init__(self) -> None:
        root = Path(self.repo_root)
        z8q = root / "z8-qemu"
        object.__setattr__(self, "repo_root", root)
        object.__setattr__(
            self,
            "qemu_bin",
            Path(self.qemu_bin)
            if self.qemu_bin is not None
            else z8q / ".local" / "build" / "qemu-system-aarch64",
        )
        object.__setattr__(
            self,
            "venv_py",
            Path(self.venv_py)
            if self.venv_py is not None
            else z8q / ".local" / "venv" / "bin" / "python",
        )
        object.__setattr__(
            self,
            "run_native",
            Path(self.run_native)
            if self.run_native is not None
            else z8q / "tools" / "run_native.py",
        )
        object.__setattr__(
            self,
            "ex_bi",
            Path(self.ex_bi)
            if self.ex_bi is not None
            else z8q / ".local" / "firmware" / "EX.bi",
        )
        object.__setattr__(
            self,
            "sensor_raw",
            Path(self.sensor_raw)
            if self.sensor_raw is not None
            else z8q / ".local" / "sensor-14bit.raw",
        )
        if (
            isinstance(self.min_checks, bool)
            or not isinstance(self.min_checks, int)
            or self.min_checks < 1
        ):
            raise ValueError(f"min_checks must be a positive int (got {self.min_checks!r})")

    @property
    def z8_qemu_dir(self) -> Path:
        return self.repo_root / "z8-qemu"

    @property
    def tools_dir(self) -> Path:
        return self.z8_qemu_dir / "tools"

    @property
    def cards_dir(self) -> Path:
        return self.repo_root / "build" / "cards"

    def missing_boot_tools(self) -> list[tuple[str, Path]]:
        required = (
            ("z8-qemu venv python", self.venv_py),
            ("z8-qemu run_native.py", self.run_native),
            ("qemu-system-aarch64", self.qemu_bin),
            ("EX MCU image", self.ex_bi),
            ("synthetic sensor RAW", self.sensor_raw),
        )
        return [(what, path) for what, path in required if path is None or not path.is_file()]

    def missing_probe_tools(self) -> list[tuple[str, Path]]:
        missing: list[tuple[str, Path]] = []
        for what, path in (
            ("qemu-system-aarch64", self.qemu_bin),
            ("synthetic sensor RAW", self.sensor_raw),
        ):
            if path is None or not path.is_file():
                missing.append((what, path if path is not None else Path("")))
        if not self.tools_dir.is_dir():
            missing.append(("z8-qemu tools directory", self.tools_dir))
        return missing


@dataclass(frozen=True)
class QemuProbeResult:
    """Result record for one automated non-UI z8-qemu V3 probe."""

    probe_id: str
    status: EvidenceStatus
    passed: bool
    summary: str
    details: dict[str, Any] = field(default_factory=dict)
    out_dir: Path | None = None
    stderr: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "probe_id": self.probe_id,
            "status": self.status.value,
            "passed": self.passed,
            "summary": self.summary,
            "details": dict(self.details),
            "out_dir": str(self.out_dir) if self.out_dir is not None else None,
            "stderr": self.stderr,
        }

    def to_validation_result(
        self,
        *,
        profile_id: str = "",
        build_id: str | None = None,
    ) -> ValidationResult:
        """Project this probe outcome into a V3 ValidationResult."""
        if self.status == EvidenceStatus.VERIFIED and self.passed:
            v_status = ValidationStatus.PASS
        elif self.status in (EvidenceStatus.NOT_TESTED, EvidenceStatus.BLOCKED):
            v_status = ValidationStatus.NOT_TESTED
        else:
            v_status = ValidationStatus.FAIL
        evidence = dict(self.details)
        evidence["evidence_status"] = self.status.value
        if self.out_dir is not None:
            evidence["out_dir"] = str(self.out_dir)
        return ValidationResult(
            test_id=self.probe_id,
            level=ValidationLevel.V3,
            status=v_status,
            message=self.summary,
            profile_id=profile_id,
            build_id=build_id,
            evidence=evidence,
        )


def _resolve_config(
    repo_root: Path | None = None,
    config: QemuSmokeConfig | None = None,
) -> QemuSmokeConfig:
    if config is not None:
        return config
    return QemuSmokeConfig(repo_root=repo_root if repo_root is not None else DEFAULT_REPO_ROOT)


def _isolated_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["LC_ALL"] = "C"
    env["TZ"] = "UTC"
    return env


def _blocked_result(
    probe_id: str,
    what: str,
    path: Path,
    *,
    details: dict[str, Any] | None = None,
) -> QemuProbeResult:
    info: dict[str, Any] = {"missing_tool": what, "missing_path": str(path)}
    if details:
        info.update(details)
    return QemuProbeResult(
        probe_id=probe_id,
        status=EvidenceStatus.BLOCKED,
        passed=False,
        summary=f"BLOCKED: missing {what}: {path}",
        details=info,
        out_dir=None,
    )


def _invalid_result(
    probe_id: str,
    summary: str,
    *,
    details: dict[str, Any] | None = None,
    out_dir: Path | None = None,
    stderr: str = "",
) -> QemuProbeResult:
    return QemuProbeResult(
        probe_id=probe_id,
        status=EvidenceStatus.INVALID,
        passed=False,
        summary=summary,
        details=dict(details or {}),
        out_dir=out_dir,
        stderr=stderr,
    )


def validate_seconds(seconds: int) -> None:
    """Validate smoke/probe runtime in seconds (integer in 1..3600, rejects bool)."""
    if (
        isinstance(seconds, bool)
        or not isinstance(seconds, int)
        or not (1 <= seconds <= 3600)
    ):
        raise ValueError(f"seconds must be an integer in 1..3600 (got {seconds!r})")


def validate_card(card: Path) -> Path:
    """Validate a whole-disk MBR + exFAT virtual card image.

    Must run before any tool presence check or ``shutil.rmtree(out_dir)``.
    Rejects missing files, commas in the resolved path, missing MBR 0x55AA,
    bare exFAT images without an MBR (start LBA < 1), partition type != 0x07,
    zero sector count, truncated partitions, and non-exFAT VBRs.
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


def validate_main_out_dir(main_path: Path, out_dir: Path) -> None:
    """Validate MAIN image and output directory before tool checks or cleanup.

    Commas are rejected because QEMU parses ``-device loader,file=...`` and
    ``-chardev file,id=...,path=...`` on commas.
    """
    if not main_path.is_file():
        raise ValueError(f"main image does not exist or is not a regular file: {main_path}")
    resolved_main = main_path.resolve()
    if "," in str(resolved_main):
        raise ValueError(f"main image path cannot contain a comma: {resolved_main}")
    resolved_out = out_dir.resolve()
    if "," in str(resolved_out):
        raise ValueError(f"out_dir path cannot contain a comma: {resolved_out}")


def _check_regular_or_symlink_target(src_resolved: Path, dst: Path) -> os.stat_result | None:
    try:
        dst_st = dst.lstat()
    except FileNotFoundError:
        return None
    mode = dst_st.st_mode
    if not (stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
        raise ValueError(f"refusing to overwrite non-regular target: {dst}")
    try:
        dst_target = dst.resolve(strict=True)
    except (OSError, RuntimeError):
        dst_target = None
    if dst_target is not None and (
        dst_target == src_resolved or os.path.samefile(src_resolved, dst_target)
    ):
        raise ValueError(f"refusing to copy card onto itself: {src_resolved}")
    return dst_st


def sparse_copy_card(src_card: Path, dst_card: Path, *, overwrite: bool = True) -> Path:
    """Sparse-copy a template card image into a writable temp path.

    Preserves holes via ``SEEK_DATA``/``SEEK_HOLE`` when supported, falls back
    to chunked copy on ``EINVAL``/``ENOTSUP``, and refuses to mutate the source
    or overwrite non-regular targets (directories, FIFOs, devices).
    """
    src = Path(src_card)
    dst = Path(dst_card)
    if not src.is_file():
        raise FileNotFoundError(f"missing template card: {src}")
    src_resolved = src.resolve()
    dst_st = _check_regular_or_symlink_target(src_resolved, dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if overwrite and dst_st is not None:
        dst.unlink()
    created = False
    try:
        with src.open("rb", buffering=0) as fsrc, dst.open("xb") as fdst:
            created = True
            size = src.stat().st_size
            fdst.truncate(size)
            if hasattr(os, "SEEK_DATA") and hasattr(os, "SEEK_HOLE"):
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
                                raise EOFError(f"short read copying template card: {src}")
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
    except Exception:
        if created:
            dst.unlink(missing_ok=True)
        raise
    return dst


def parse_nf_ctrl(raw: bytes, *, validate_magic: bool = True) -> dict[str, int]:
    """Decode a 112-byte ``Z8NfControlState`` buffer."""
    if len(raw) != NF_CTRL_SIZE:
        raise RuntimeError(
            f"short qtest read for Z8NfControlState @ {NF_CTRL_VA:#x}: "
            f"got {len(raw)} bytes, expected {NF_CTRL_SIZE}"
        )
    vals = struct.unpack_from("<20I", raw, 0)
    ctrl = {
        "magic": vals[0],
        "boot_phase": vals[1],
        "safe_bypass": vals[2],
        "bypass_reason": vals[3],
        "enabled_mask": vals[4],
        "active_drive": vals[5],
        "c64_status": vals[11],
        "boot_cfg_loaded": vals[19],
    }
    if validate_magic and ctrl["magic"] != NF_CTRL_MAGIC:
        raise RuntimeError(
            f"Z8NfControlState magic mismatch: got {ctrl['magic']:#x}, "
            f"expected {NF_CTRL_MAGIC:#x} ({ctrl})"
        )
    return ctrl


def read_nf_ctrl(guest: Any, *, validate_magic: bool = True) -> dict[str, int]:
    """Read and decode ``Z8NfControlState`` (112 bytes) exclusively via qtest.

    Never uses GDB RSP ``m`` reads, which can stall QEMU during QMP bursts.
    """
    raw = guest.read_bytes(NF_CTRL_VA, NF_CTRL_SIZE)
    return parse_nf_ctrl(raw, validate_magic=validate_magic)


def _validate_probe_vas(probe_vas: Sequence[int] | None) -> tuple[dict[int, str], set[int]]:
    if probe_vas is None:
        return dict(PROBE_SITES), set(CHAIN_GATE_VAS)
    if isinstance(probe_vas, (str, bytes)):
        raise ValueError(  # noqa: TRY004
            "probe_vas must be a sequence of integer virtual addresses"
        )
    seq = tuple(probe_vas)
    if not seq:
        raise ValueError("probe_vas must not be empty")
    sites: dict[int, str] = {}
    for va in seq:
        if isinstance(va, bool) or not isinstance(va, int) or va < 0:
            raise ValueError(f"probe VA must be a non-negative int (got {va!r})")
        sites[va] = PROBE_SITES.get(va, f"probe-{va:#x}")
    return sites, set(sites)


def _check_ex_usart_logs(out_dir: Path) -> str | None:
    for log in sorted(out_dir.glob("ex-usart*-tx.log")):
        if "panic" in log.read_text(errors="replace").lower():
            return f"panic in {log.name}"
    return None


def _validate_smoke_result(
    probe_id: str,
    out_dir: Path,
    min_checks: int,
    *,
    card_path: Path | None,
    proc_stderr: str = "",
) -> QemuProbeResult:
    result_path = out_dir / "result.json"
    stderr_path = out_dir / "stderr.log"
    stderr = (
        stderr_path.read_text(errors="replace") if stderr_path.is_file() else proc_stderr
    )
    if not result_path.is_file():
        return _invalid_result(
            probe_id,
            f"no result.json under {out_dir}",
            out_dir=out_dir,
            stderr=stderr[-4000:],
        )
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return _invalid_result(
            probe_id,
            f"invalid result.json under {out_dir}: {exc}",
            out_dir=out_dir,
            stderr=stderr[-4000:],
        )

    details: dict[str, Any] = {
        "card": str(card_path) if card_path is not None else None,
        "result": result,
    }
    checks = result.get("checks", [])
    details["check_count"] = len(checks)
    failed = [c["name"] for c in checks if not c.get("passed")]
    if failed:
        details["failed_checks"] = failed
        return _invalid_result(
            probe_id,
            f"smoke checks failed: {failed}",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if not checks or len(checks) < min_checks:
        return _invalid_result(
            probe_id,
            f"smoke check count {len(checks)} below reference floor {min_checks}",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if result.get("error") is not None:
        return _invalid_result(
            probe_id,
            f"run error recorded: {result['error']}",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if not result.get("owned_qemu_stopped"):
        return _invalid_result(
            probe_id,
            "emulator not cleanly stopped (owned_qemu_stopped false)",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if result.get("unexpected_native_stop"):
        return _invalid_result(
            probe_id,
            "unexpected native stop recorded",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if result.get("native_powered_down"):
        return _invalid_result(
            probe_id,
            "camera powered down during smoke",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    stderr_lower = stderr.lower()
    if "z8_unknown" in stderr_lower:
        return _invalid_result(
            probe_id,
            "Z8_UNKNOWN in qemu stderr",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if "panic" in stderr_lower:
        return _invalid_result(
            probe_id,
            "panic in qemu stderr",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    usart_err = _check_ex_usart_logs(out_dir)
    if usart_err is not None:
        return _invalid_result(
            probe_id,
            usart_err,
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )

    samples = result.get("native_samples", [])
    if not samples:
        return _invalid_result(
            probe_id,
            "no native samples recorded",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    last = samples[-1]
    raw_frames = int(last.get("raw-pipeline-state", {}).get("frames", 0))
    scanout_frames = int(last.get("engine1548-scanout-state", {}).get("frames", 0))
    switch_frames = int(last.get("native-mcu-switch-state", {}).get("frames", 0))
    details.update(
        {
            "raw_frames": raw_frames,
            "scanout_frames": scanout_frames,
            "switch_frames": switch_frames,
        }
    )
    if raw_frames < 8:
        return _invalid_result(
            probe_id,
            "liveview raw pipeline not running at sample end",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if scanout_frames < 8:
        return _invalid_result(
            probe_id,
            "display scanout not running at sample end",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if switch_frames <= 0:
        return _invalid_result(
            probe_id,
            "native MCU switch idle at sample end",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )
    if last.get("powered_down"):
        return _invalid_result(
            probe_id,
            "camera powered down during smoke",
            details=details,
            out_dir=out_dir,
            stderr=stderr,
        )

    return QemuProbeResult(
        probe_id=probe_id,
        status=EvidenceStatus.VERIFIED,
        passed=True,
        summary=(
            f"{probe_id} passed: {len(checks)} checks, raw={raw_frames}, "
            f"scanout={scanout_frames}, switch={switch_frames}"
        ),
        details=details,
        out_dir=out_dir,
        stderr=stderr,
    )


def boot_smoke(
    main_path: Path,
    out_dir: Path,
    *,
    seconds: int = 120,
    card: Path | None = None,
    repo_root: Path | None = None,
    config: QemuSmokeConfig | None = None,
    probe_id: str = "QEMU-S1",
) -> QemuProbeResult:
    """Run headless z8-qemu boot smoke (zero UI interaction) and verify all gates."""
    card_path = validate_card(card) if card is not None else None
    validate_seconds(seconds)
    main = Path(main_path)
    out = Path(out_dir)
    validate_main_out_dir(main, out)

    cfg = _resolve_config(repo_root=repo_root, config=config)
    missing = cfg.missing_boot_tools()
    if missing:
        what, path = missing[0]
        return _blocked_result(probe_id, what, path)

    if out.exists():
        shutil.rmtree(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    with main.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()

    assert cfg.venv_py is not None
    assert cfg.run_native is not None
    assert cfg.ex_bi is not None
    assert cfg.qemu_bin is not None
    assert cfg.sensor_raw is not None

    cmd = [
        str(cfg.venv_py),
        "-B",
        str(cfg.run_native),
        "--firmware",
        str(main.resolve()),
        "--experimental-main-sha256",
        digest,
        "--mcu",
        str(cfg.ex_bi.resolve()),
        "--qemu",
        str(cfg.qemu_bin.resolve()),
        "--raw",
        str(cfg.sensor_raw.resolve()),
        "--output",
        str(out.resolve()),
        "--seconds",
        str(seconds),
    ]
    if card_path is not None:
        cmd += ["--card", str(card_path)]

    try:
        proc = subprocess.run(
            cmd,
            cwd=cfg.z8_qemu_dir,
            env=_isolated_env(),
            capture_output=True,
            text=True,
            timeout=seconds + 300,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return _invalid_result(
            probe_id,
            f"run_native timed out after {seconds + 300}s",
            details={"timeout_seconds": seconds + 300},
            out_dir=out,
            stderr=str(exc.stderr or "")[-4000:],
        )

    if proc.returncode != 0:
        return _invalid_result(
            probe_id,
            f"run_native failed ({proc.returncode})",
            details={
                "returncode": proc.returncode,
                "stdout_tail": (proc.stdout or "")[-4000:],
            },
            out_dir=out,
            stderr=(proc.stderr or "")[-4000:],
        )
    return _validate_smoke_result(
        probe_id,
        out,
        cfg.min_checks,
        card_path=card_path,
        proc_stderr=proc.stderr or "",
    )


def _validate_execution_probe_args(
    *,
    card: Path | None,
    expect_active: bool | None,
    expect_bypass_reason: int | None,
    expect_boot_cfg_mask: int | None,
) -> None:
    if card is None and expect_active is not None:
        raise ValueError("expect_active requires card to be provided (got card=None)")
    if card is None and expect_bypass_reason is not None:
        raise ValueError("expect_bypass_reason requires card to be provided (got card=None)")
    if card is None and expect_boot_cfg_mask is not None:
        raise ValueError("expect_boot_cfg_mask requires card to be provided (got card=None)")
    if expect_bypass_reason is not None and (
        isinstance(expect_bypass_reason, bool)
        or not isinstance(expect_bypass_reason, int)
        or expect_bypass_reason < 0
    ):
        raise ValueError(
            f"expect_bypass_reason must be a non-negative int or None "
            f"(got {expect_bypass_reason!r})"
        )
    if expect_boot_cfg_mask is not None and (
        isinstance(expect_boot_cfg_mask, bool)
        or not isinstance(expect_boot_cfg_mask, int)
        or expect_boot_cfg_mask < 0
    ):
        raise ValueError(
            f"expect_boot_cfg_mask must be a non-negative int or None "
            f"(got {expect_boot_cfg_mask!r})"
        )
    if expect_active is True and expect_bypass_reason not in (None, NF_BYPASS_NONE):
        raise ValueError(
            f"expect_active=True conflicts with expect_bypass_reason={expect_bypass_reason}"
        )
    if expect_active is False and expect_boot_cfg_mask:
        raise ValueError(
            f"expect_active=False conflicts with expect_boot_cfg_mask={expect_boot_cfg_mask:#x}"
        )


def execution_probe(
    main_path: Path,
    out_dir: Path,
    *,
    probe_vas: Sequence[int] | None = None,
    seconds: int = 150,
    card: Path | None = None,
    read_nf_ctrl: bool = False,
    expect_active: bool | None = None,
    expect_bypass_reason: int | None = None,
    expect_boot_cfg_mask: int | None = None,
    repo_root: Path | None = None,
    config: QemuSmokeConfig | None = None,
    probe_id: str = "QEMU-S2",
) -> QemuProbeResult:
    """Prove probe VAs execute in z8-qemu and optionally verify ``Z8NfControlState``."""
    _validate_execution_probe_args(
        card=card,
        expect_active=expect_active,
        expect_bypass_reason=expect_bypass_reason,
        expect_boot_cfg_mask=expect_boot_cfg_mask,
    )
    sites, gate_vas = _validate_probe_vas(probe_vas)
    card_path = validate_card(card) if card is not None else None
    validate_seconds(seconds)
    main = Path(main_path)
    out = Path(out_dir)
    validate_main_out_dir(main, out)

    cfg = _resolve_config(repo_root=repo_root, config=config)
    missing = cfg.missing_probe_tools()
    if missing:
        what, path = missing[0]
        return _blocked_result(probe_id, what, path)

    if out.exists():
        shutil.rmtree(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    with main.open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()

    assert cfg.qemu_bin is not None
    assert cfg.sensor_raw is not None

    should_read_nf_ctrl = (
        read_nf_ctrl
        or expect_active is not None
        or expect_bypass_reason is not None
        or expect_boot_cfg_mask is not None
    )

    tools = str(cfg.tools_dir)
    prev_dont_write_bytecode = sys.dont_write_bytecode
    inserted_path = False
    sys.dont_write_bytecode = True
    if tools not in sys.path:
        sys.path.insert(0, tools)
        inserted_path = True

    try:
        try:
            import boot_z8
            import full_guest
            import rom_inputs
            import stream
            import virtual_card
        except ImportError as exc:
            return _blocked_result(
                probe_id,
                f"z8-qemu Python helper ({exc.name or exc})",
                cfg.tools_dir,
            )

        full_guest.MAIN_SHA = digest
        guest = full_guest.Guest(main, cfg.qemu_bin, cfg.sensor_raw, out)
        m_idx = guest.command.index("-M") + 1
        guest.command[m_idx] = guest.command[m_idx].replace(
            "nikon-z8-lab,", "nikon-z8-full-lab,zr-sd-empty-fixture=on,"
        )
        guest.command += [
            "-device",
            f"loader,file={main.resolve()},addr=0x40160000,force-raw=on,cpu-num=0",
        ]
        if card_path is not None:
            virtual_card.attach(guest, card_path, playback=False, native_mcu=False)
        rom_inputs.attach(guest)

        hits: dict[int, int] = {}
        nf_ctrl: dict[str, int] | None = None
        read_ctrl_fn = globals()["read_nf_ctrl"]

        with guest:
            boot_z8.boot(guest)
            guest.qmp.command("stop")
            installed: set[int] = set()
            for va in sites:
                guest.rsp(f"Z1,{va:x},4")
                installed.add(va)

            budget = max(24, len(gate_vas) + 8)
            t0 = time.monotonic()
            while (gate_vas & installed) and budget and (time.monotonic() - t0 < seconds):
                budget -= 1
                remaining = seconds - (time.monotonic() - t0)
                if remaining <= 0:
                    break
                slice_secs = min(35, max(1, int(remaining)))
                guest.qmp.command("stop")
                try:
                    stream.run(guest, slice_secs, None)
                except RuntimeError as exc:
                    if "Stopped outside" not in str(exc):
                        return _invalid_result(
                            probe_id,
                            f"execution probe stream error: {exc}",
                            details={"probe_seconds": seconds},
                            out_dir=out,
                        )
                    matched = False
                    pcs: list[str] = []
                    for cpu in range(4):
                        regs = guest.qmp.hmp("info registers", cpu)
                        match = re.search(r"\bPC=([0-9a-fA-F]+)", regs)
                        if match:
                            pc = int(match.group(1), 16)
                            pcs.append(f"cpu{cpu}={pc:#x}")
                            if pc in installed:
                                hits[pc] = hits.get(pc, 0) + 1
                                guest.rsp(f"z1,{pc:x},4")
                                installed.discard(pc)
                                matched = True
                    if not matched:
                        return _invalid_result(
                            probe_id,
                            (
                                "unexpected VM stop outside installed probe breakpoints "
                                f"({', '.join(pcs) or 'no PCs'}): {exc}"
                            ),
                            details={"pcs": pcs, "probe_seconds": seconds},
                            out_dir=out,
                        )

            guest.qmp.command("stop")
            names_unhit = sorted({sites[va] for va in installed})
            for va in list(installed):
                guest.rsp(f"z1,{va:x},4")
                installed.discard(va)

            names_hit = {sites[va]: count for va, count in hits.items()}
            required_names = {sites[va] for va in gate_vas}
            missing_gates = sorted(required_names - set(names_hit))
            details: dict[str, Any] = {
                "hits": {hex(va): count for va, count in hits.items()},
                "names_hit": names_hit,
                "names_unhit": names_unhit,
                "probe_seconds": seconds,
                "card": str(card_path) if card_path is not None else None,
            }
            if missing_gates:
                details["missing_gates"] = missing_gates
                return _invalid_result(
                    probe_id,
                    f"chain execution sites not hit in firmware flow: {missing_gates}",
                    details=details,
                    out_dir=out,
                )

            if should_read_nf_ctrl:

                def _nf_ctrl_ready(ctrl: dict[str, int]) -> bool:
                    if ctrl["magic"] != NF_CTRL_MAGIC or ctrl["boot_phase"] not in (2, 3):
                        return False
                    return not (
                        expect_boot_cfg_mask is not None
                        and ctrl["boot_phase"] == 2
                        and (ctrl["boot_cfg_loaded"] & expect_boot_cfg_mask)
                        != expect_boot_cfg_mask
                    )

                poll_deadline = max(t0 + seconds, time.monotonic() + 40.0)
                try:
                    nf_ctrl = read_ctrl_fn(guest, validate_magic=False)
                except RuntimeError as exc:
                    return _invalid_result(
                        probe_id,
                        str(exc),
                        details=details,
                        out_dir=out,
                    )
                while not _nf_ctrl_ready(nf_ctrl):
                    remaining = poll_deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    slice_secs = min(35, max(1, int(remaining)))
                    guest.qmp.command("stop")
                    stream.run(guest, slice_secs, None)
                    guest.qmp.command("stop")
                    try:
                        nf_ctrl = read_ctrl_fn(guest, validate_magic=False)
                    except RuntimeError as exc:
                        return _invalid_result(
                            probe_id,
                            str(exc),
                            details=details,
                            out_dir=out,
                        )
    finally:
        sys.dont_write_bytecode = prev_dont_write_bytecode
        if inserted_path and tools in sys.path:
            sys.path.remove(tools)

    stderr_path = out / "stderr.log"
    stderr = stderr_path.read_text(errors="replace") if stderr_path.is_file() else ""
    stderr_lower = stderr.lower()
    if "z8_unknown" in stderr_lower:
        return _invalid_result(
            probe_id,
            "Z8_UNKNOWN in qemu stderr during execution_probe",
            details=details,
            out_dir=out,
            stderr=stderr,
        )
    if "panic" in stderr_lower:
        return _invalid_result(
            probe_id,
            "panic in qemu stderr during execution_probe",
            details=details,
            out_dir=out,
            stderr=stderr,
        )
    usart_err = _check_ex_usart_logs(out)
    if usart_err is not None:
        return _invalid_result(
            probe_id,
            usart_err,
            details=details,
            out_dir=out,
            stderr=stderr,
        )

    if should_read_nf_ctrl:
        details["nf_ctrl"] = nf_ctrl
        if nf_ctrl is None or nf_ctrl["boot_phase"] not in (2, 3):
            return _invalid_result(
                probe_id,
                (
                    f"Z8NfControlState did not reach terminal boot_phase (2 or 3) "
                    f"within {seconds}s: {nf_ctrl}"
                ),
                details=details,
                out_dir=out,
                stderr=stderr,
            )
        if nf_ctrl["magic"] != NF_CTRL_MAGIC:
            return _invalid_result(
                probe_id,
                (
                    f"Z8NfControlState magic mismatch: got {nf_ctrl['magic']:#x}, "
                    f"expected {NF_CTRL_MAGIC:#x} ({nf_ctrl})"
                ),
                details=details,
                out_dir=out,
                stderr=stderr,
            )
        if expect_active is True and not (
            nf_ctrl["boot_phase"] == 2
            and nf_ctrl["safe_bypass"] == 0
            and nf_ctrl["bypass_reason"] == NF_BYPASS_NONE
            and nf_ctrl["enabled_mask"] == NF_MOD_ALL
            and nf_ctrl["active_drive"] in (1, 2)
        ):
            return _invalid_result(
                probe_id,
                f"expected active Z8NfControlState, got {nf_ctrl}",
                details=details,
                out_dir=out,
                stderr=stderr,
            )
        if expect_active is False and not (
            nf_ctrl["boot_phase"] == 3
            and nf_ctrl["safe_bypass"] == 1
            and nf_ctrl["enabled_mask"] == 0
        ):
            return _invalid_result(
                probe_id,
                f"expected bypass Z8NfControlState, got {nf_ctrl}",
                details=details,
                out_dir=out,
                stderr=stderr,
            )
        if (
            expect_bypass_reason is not None
            and nf_ctrl["bypass_reason"] != expect_bypass_reason
        ):
            return _invalid_result(
                probe_id,
                (
                    f"expected Z8NfControlState bypass_reason={expect_bypass_reason}, "
                    f"got {nf_ctrl['bypass_reason']} ({nf_ctrl})"
                ),
                details=details,
                out_dir=out,
                stderr=stderr,
            )
        if (
            expect_boot_cfg_mask is not None
            and (nf_ctrl["boot_cfg_loaded"] & expect_boot_cfg_mask)
            != expect_boot_cfg_mask
        ):
            return _invalid_result(
                probe_id,
                (
                    f"expected Z8NfControlState boot_cfg_loaded mask "
                    f"{expect_boot_cfg_mask:#x}, got {nf_ctrl['boot_cfg_loaded']:#x} ({nf_ctrl})"
                ),
                details=details,
                out_dir=out,
                stderr=stderr,
            )

    summary = f"{probe_id} passed: {len(names_hit)} probe sites hit"
    if nf_ctrl is not None:
        summary += (
            f", nf_ctrl phase={nf_ctrl['boot_phase']} "
            f"bypass={nf_ctrl['bypass_reason']} mask={nf_ctrl['enabled_mask']:#x}"
        )
    return QemuProbeResult(
        probe_id=probe_id,
        status=EvidenceStatus.VERIFIED,
        passed=True,
        summary=summary,
        details=details,
        out_dir=out,
        stderr=stderr,
    )


def run_v3_automated_suite(
    main_path: Path,
    work_dir: Path,
    *,
    cards_dir: Path | None = None,
    repo_root: Path | None = None,
    config: QemuSmokeConfig | None = None,
    boot_seconds: int = 120,
    probe_seconds: int = 150,
) -> list[QemuProbeResult]:
    """Run all 5 automated non-UI V3 z8-qemu probes.

    Probes:
    - ``QEMU-S1``: no-card headless boot smoke (>=200 checks, shooting ready).
    - ``QEMU-S2``: no-card 6-stage chain execution probe.
    - ``QEMU-S3``: empty ``FENESTRA/`` card activation (sparse copy of template).
    - ``QEMU-S3b``: ``SAFE.FLAG`` bypass (sparse copy of template).
    - ``QEMU-S3c``: legacy r17 card activation with ``*.CFG`` mask ``0x07``.

    Returns ``EvidenceStatus.BLOCKED`` with the exact missing path whenever the
    required QEMU binary, tools, or card templates are absent.
    """
    validate_seconds(boot_seconds)
    validate_seconds(probe_seconds)
    main = Path(main_path)
    work = Path(work_dir)
    validate_main_out_dir(main, work)

    cfg = _resolve_config(repo_root=repo_root, config=config)
    tpl_dir = Path(cards_dir) if cards_dir is not None else cfg.cards_dir
    results: list[QemuProbeResult] = []

    # QEMU-S1: no-card headless boot smoke
    results.append(
        boot_smoke(
            main,
            work / "qemu-s1-boot",
            seconds=boot_seconds,
            card=None,
            config=cfg,
            probe_id="QEMU-S1",
        )
    )

    # QEMU-S2: no-card chain execution probe
    results.append(
        execution_probe(
            main,
            work / "qemu-s2-chain",
            probe_vas=None,
            seconds=probe_seconds,
            card=None,
            read_nf_ctrl=False,
            config=cfg,
            probe_id="QEMU-S2",
        )
    )

    card_specs: tuple[tuple[str, str, str, dict[str, Any]], ...] = (
        (
            "QEMU-S3",
            V3_EMPTY_CARD_NAME,
            "qemu-s3-empty",
            {"expect_active": True},
        ),
        (
            "QEMU-S3b",
            V3_SAFE_CARD_NAME,
            "qemu-s3b-safe",
            {"expect_active": False, "expect_bypass_reason": NF_BYPASS_SAFE_FLAG},
        ),
        (
            "QEMU-S3c",
            V3_LEGACY_CARD_NAME,
            "qemu-s3c-legacy",
            {"expect_active": True, "expect_boot_cfg_mask": 0x07},
        ),
    )

    probe_missing = cfg.missing_probe_tools()
    for probe_id, tpl_name, subdir, probe_kwargs in card_specs:
        if probe_missing:
            what, path = probe_missing[0]
            results.append(_blocked_result(probe_id, what, path))
            continue
        tpl_path = tpl_dir / tpl_name
        if not tpl_path.is_file():
            results.append(
                _blocked_result(
                    probe_id,
                    f"virtual card template ({tpl_name})",
                    tpl_path,
                )
            )
            continue
        card_copy = sparse_copy_card(tpl_path, work / "cards" / f"{subdir}.raw")
        results.append(
            execution_probe(
                main,
                work / subdir,
                probe_vas=None,
                seconds=probe_seconds,
                card=card_copy,
                read_nf_ctrl=True,
                config=cfg,
                probe_id=probe_id,
                **probe_kwargs,
            )
        )

    return results
