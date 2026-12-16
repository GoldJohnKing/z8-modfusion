"""F 组实验 f11：取消、进程终止、ffmpeg 失败形态、找不到 ffmpeg、超时（--timeout 时跑真实的 120 秒）。

用法：
  uv run python f11_cancel_fail.py --mode host|slim            # 取消 + 失败形态（快）
  uv run python f11_cancel_fail.py --mode host|slim --timeout  # 额外跑 120 秒超时（慢，后台）
结果写到 f11_<mode>[_timeout].json，并在 stderr 打印要点。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from z8aio_gui import shutter_audio as sa  # noqa: E402

MEDIA = HERE / "media"
FAKE = HERE / "fakebin"
REAL_POPEN = subprocess.Popen
SLIM_EXE = "/tmp/opencode/f_ff/ffmpeg.exe"


def count_ffmpeg(mode: str) -> int:
    if mode == "slim":
        p = subprocess.run(["/mnt/c/Windows/System32/tasklist.exe", "/FI", "IMAGENAME eq ffmpeg.exe", "/FO", "CSV", "/NH"],
                           capture_output=True, timeout=30)
        return sum(1 for line in p.stdout.decode("utf-8", errors="replace").splitlines() if "ffmpeg.exe" in line)
        return sum(1 for line in p.stdout.splitlines() if "ffmpeg.exe" in line)
    n = 0
    for pdir in Path("/proc").iterdir():
        if not pdir.name.isdigit():
            continue
        try:
            comm = (pdir / "comm").read_text().strip()
            cmd = (pdir / "cmdline").read_bytes().replace(b"\x00", b" ")
        except OSError:
            continue
        if comm == "ffmpeg" or (b"/ffmpeg " in cmd or cmd.endswith(b"/ffmpeg") or b"ffmpeg -v error -nostdin" in cmd) and comm not in ("bash",):
            n += 1
    return n


def write_wrapper(dirname: str, body: str) -> Path:
    d = FAKE / dirname
    d.mkdir(parents=True, exist_ok=True)
    w = d / "ffmpeg"
    w.write_text("#!/bin/bash\n" + body, encoding="utf-8")
    w.chmod(0o755)
    return d


def with_path(dirs: list[Path]):
    old = os.environ["PATH"]
    os.environ["PATH"] = os.pathsep.join(str(d) for d in dirs) + os.pathsep + old
    try:
        yield
    finally:
        os.environ["PATH"] = old


def attempt(path: Path, mode: str, *, path_dirs: list[Path] | None = None, cancel_after: float | None = None,
            label: str = "", replace_path: list[Path] | None = None) -> dict:
    """跑一次 decode_audio，记录结果、耗时、进程数变化。path_dirs 前置到 PATH；replace_path 整体替换 PATH。"""
    rec: dict = {"label": label, "case": path.name, "mode": mode}
    old_path = os.environ["PATH"]
    if replace_path is not None:
        os.environ["PATH"] = os.pathsep.join(str(d) for d in replace_path)
    elif path_dirs is not None:
        os.environ["PATH"] = os.pathsep.join(str(d) for d in path_dirs) + os.pathsep + old_path
    proc_before = count_ffmpeg(mode)
    state = {"cancel_at": None, "cancelled": False}
    lock = threading.Lock()

    def should_cancel():
        if cancel_after is None:
            return False
        with lock:
            if state["cancel_at"] is None:
                state["cancel_at"] = time.monotonic() + cancel_after
            if not state["cancelled"] and time.monotonic() >= state["cancel_at"]:
                state["cancelled"] = True
        return state["cancelled"]

    t0 = time.monotonic()
    proc_during = 0
    stop = threading.Event()

    def watcher():
        nonlocal proc_during
        while not stop.wait(0.25 if mode == "slim" else 0.02):
            proc_during = max(proc_during, count_ffmpeg(mode))

    th = threading.Thread(target=watcher, daemon=True)
    th.start()
    try:
        audio = sa.decode_audio(path, should_cancel=should_cancel, peak_points=1600)
        rec["result"] = f"OK frames={audio.frame_count}"
    except sa.AudioError as exc:
        rec["result"] = f"AudioError: {exc}"
    except Exception as exc:  # noqa: BLE001
        rec["result"] = f"{type(exc).__name__}: {exc}"
    finally:
        rec["elapsed_s"] = round(time.monotonic() - t0, 3)
        stop.set()
        th.join(timeout=2)
        os.environ["PATH"] = old_path
    rec["proc_before"] = proc_before
    rec["proc_during"] = proc_during
    time.sleep(0.6)
    rec["proc_after_0.6s"] = count_ffmpeg(mode)
    time.sleep(1.4)
    rec["proc_after_2s"] = count_ffmpeg(mode)
    rec["cancel_returned"] = state["cancelled"]
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("host", "slim"), required=True)
    ap.add_argument("--timeout", action="store_true")
    args = ap.parse_args()
    mode = args.mode
    results: list[dict] = []
    if mode == "slim":
        # 真实包装：只翻译 -i 路径
        real_dir = write_wrapper("real", (
            "exe=/tmp/opencode/f_ff/ffmpeg.exe\n"
            "args=(); prev=0\n"
            "while [ $# -gt 0 ]; do a=\"$1\"; if [ \"$prev\" = 1 ]; then a=\"$(wslpath -w \"$a\")\"; prev=0; fi; "
            "if [ \"$a\" = \"-i\" ]; then prev=1; fi; args+=(\"$a\"); shift; done\n"
            "exec \"$exe\" \"${args[@]}\"\n"))
    long_mp4 = MEDIA / "v_long_31min.mp4"
    big_wav = MEDIA / "w_big_15min.wav"
    if not big_wav.exists():
        subprocess.run(["/usr/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000:duration=900", "-c:a", "pcm_s16le", str(big_wav)], check=True)

    # ---- 取消 ----
    for label, path, cancel_after in (
        ("cancel_mid_video", long_mp4, 1.0),
        ("cancel_early_video", long_mp4, 0.05),
        ("cancel_before_start", long_mp4, -1.0),
        ("cancel_mid_wav_python_decoder", big_wav, 1.0),
        ("nocancel_big_wav_baseline", big_wav, None),
    ):
        if cancel_after is None and label.startswith("nocancel_big"):
            continue  # 基线另行计时
        rec = attempt(path, mode, path_dirs=[FAKE / "real"] if mode == "slim" else [], cancel_after=cancel_after, label=label)
        results.append(rec)
        print(json.dumps(rec, ensure_ascii=False), file=sys.stderr)

    # ---- 失败形态（非 WAV 输入，走 ffmpeg）----
    mp3 = MEDIA / "a_mp3_cbr.mp3"
    fakes = {
        "exit1_two_lines": "printf 'first line\\nsecond line\\n' >&2\nexit 1\n",
        "exit0_no_output": "exit 0\n",
        "exit0_1000_bytes": "head -c 1000 /dev/zero\nexit 0\n",
        "exit0_1002_bytes": "head -c 1002 /dev/zero\nexit 0\n",
        "exit0_7_bytes": "head -c 7 /dev/zero\nexit 0\n",
        "sigkill_self": "kill -9 $$\n",
        "exit127": "exit 127\n",
        "stderr_5MB_then_fail": "head -c 5000000 /dev/zero | tr '\\0' 'x' | fold -w 200 >&2; printf '\\nLAST LINE OF NOISE\\n' >&2\nexit 1\n",
        "exit0_8000_bytes_and_stderr_warning": "head -c 8000 /dev/zero\nprintf 'some warning\\n' >&2\nexit 0\n",
        "crash_after_output": "head -c 65536 /dev/zero\nsleep 0.2\nkill -9 $$\n",
    }
    for name, body in fakes.items():
        d = write_wrapper(name, body)
        rec = attempt(mp3, mode, path_dirs=[d], label=f"fake_{name}")
        results.append(rec)
        print(json.dumps(rec, ensure_ascii=False), file=sys.stderr)
    # 找不到 ffmpeg
    empty = FAKE / "empty"
    empty.mkdir(parents=True, exist_ok=True)
    rec2 = attempt(mp3, mode, replace_path=[empty], label="PATH_without_ffmpeg")
    results.append(rec2)
    print(json.dumps(rec2, ensure_ascii=False), file=sys.stderr)
    # ffmpeg 是一个目录 / 不可执行文件
    (FAKE / "dirffmpeg").mkdir(parents=True, exist_ok=True)
    (FAKE / "dirffmpeg" / "ffmpeg").mkdir(exist_ok=True)
    rec3 = attempt(mp3, mode, replace_path=[FAKE / "dirffmpeg", Path("/usr/bin")], label="PATH_ffmpeg_is_directory")
    (FAKE / "noexec").mkdir(parents=True, exist_ok=True)
    ne = FAKE / "noexec" / "ffmpeg"
    ne.write_text("#!/bin/bash\necho hi\n")
    ne.chmod(0o644)
    rec4 = attempt(mp3, mode, replace_path=[FAKE / "noexec", Path("/usr/bin")], label="PATH_ffmpeg_not_executable")
    results += [rec3, rec4]
    print(json.dumps(rec3, ensure_ascii=False), file=sys.stderr)
    print(json.dumps(rec4, ensure_ascii=False), file=sys.stderr)
    # 输入是目录
    try:
        sa.decode_audio(MEDIA / "names" / "dir.mp3")
        r = "OK"
    except sa.AudioError as exc:
        r = f"AudioError: {exc}"
    results.append({"label": "input_is_directory", "result": r})
    print("input_is_directory", r, file=sys.stderr)

    if args.timeout:
        # 输出一部分数据后挂起；另一个完全不输出并挂起。真实超时 120 秒。
        # 用 exec 让包装脚本变成单个 python 进程：被 SIGKILL 后管道写端随之关闭，不留孤儿进程。
        hang1 = write_wrapper("hang_after_output", 'exec python3 -c "import sys,time; sys.stdout.buffer.write(bytes(65536)); sys.stdout.buffer.flush(); time.sleep(1000)"\n')
        hang2 = write_wrapper("hang_silent", 'exec python3 -c "import time; time.sleep(1000)"\n')
        for d, label in ((hang1, "timeout_after_output"), (hang2, "timeout_silent")):
            t0 = time.monotonic()
            rec = attempt(long_mp4, mode, path_dirs=[d], label=label)
            rec["wall_s"] = round(time.monotonic() - t0, 1)
            results.append(rec)
            print(json.dumps(rec, ensure_ascii=False), file=sys.stderr)
    out = HERE / (f"f11_{mode}{'_timeout' if args.timeout else ''}.json")
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())