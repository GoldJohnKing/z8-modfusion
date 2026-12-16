"""F 组实验 f11b：复现 _decode_with_ffmpeg 清理阶段在 process.stdout.close() 上的阻塞。

条件：ffmpeg 包装脚本先输出 65536 字节，再派生一个继承标准输出的子进程（sleep），父进程等待子进程。
超时后代码只 kill 父进程；子进程继续握着管道写端，读取线程卡在 read() 里持有缓冲区锁，
于是主线程在 process.stdout.close() 上无限等待。对照组用 exec 换成单个进程，没有子进程。

为了不等 120 秒，运行时把 DECODE_TIMEOUT_SECONDS 改成 3 秒（只改本实验进程内的模块属性）。
"""
from __future__ import annotations

import os
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from z8aio_gui import shutter_audio as sa  # noqa: E402

FAKE = HERE / "fakebin"
MP3 = HERE / "media" / "a_mp3_cbr.mp3"


def wrapper(name: str, body: str) -> Path:
    d = FAKE / name
    d.mkdir(parents=True, exist_ok=True)
    w = d / "ffmpeg"
    w.write_text("#!/bin/bash\n" + body, encoding="utf-8")
    w.chmod(0o755)
    return d


def run(label: str, wdir: Path) -> None:
    old = os.environ["PATH"]
    os.environ["PATH"] = str(wdir) + os.pathsep + old
    sa.DECODE_TIMEOUT_SECONDS = 3.0
    result: dict = {}

    def run_decode() -> None:
        try:
            sa.decode_audio(MP3, peak_points=1600)
            result["r"] = "OK"
        except sa.AudioError as exc:
            result["r"] = f"AudioError: {exc}"
        except BaseException as exc:  # noqa: BLE001
            result["r"] = f"{type(exc).__name__}: {exc}"
        result["done_at"] = round(time.monotonic() - t0, 2)

    t0 = time.monotonic()
    th = threading.Thread(target=run_decode, daemon=True)
    th.start()
    th.join(timeout=15)
    print(f"===== {label}: returned={not th.is_alive()} result={result} elapsed={time.monotonic() - t0:.1f}s", flush=True)
    frames = sys._current_frames()
    for tid, frame in frames.items():
        stack = traceback.format_stack(frame)
        tail = "".join(stack[-6:])
        print(f"--- thread {tid} ({threading.get_ident() == tid and 'main' or 'worker/reader'}):")
        print(tail, flush=True)
    os.environ["PATH"] = old


run("child_holds_stdout", wrapper("deadlock_child", "head -c 65536 /dev/zero\nsleep 1000 &\nwait\n"))
run("single_process_exec", wrapper("deadlock_exec", 'exec python3 -c "import sys,time; sys.stdout.buffer.write(bytes(65536)); sys.stdout.buffer.flush(); time.sleep(1000)"\n'))
print("done", flush=True)