"""项目内工具环境：包装 tools/env.sh，供子进程调用上游构建器。"""

from __future__ import annotations

import functools
import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_SH = REPO_ROOT / "tools" / "env.sh"
# QEMU 二进制动态链接 libfdt.so.1；主机没有系统包时，这个目录（从 libfdt1 的 .deb 解包）提供它。
RUNTIME_LIB_DIR = REPO_ROOT / "tools" / "libfdt" / "usr" / "lib" / "x86_64-linux-gnu"


def ensure_runtime_libs() -> None:
    """把 RUNTIME_LIB_DIR 加进本进程的 LD_LIBRARY_PATH，已经在其中时不重复加。

    tools/env.sh 做同样的事；这个函数给没有 source 它的进程用，例如直接运行的测试会话。
    子进程继承本进程的环境，所以之后启动的 QEMU 都能找到库。目录不存在时不做任何事，
    那时主机必须自己提供这个库。
    """
    if not RUNTIME_LIB_DIR.is_dir():
        return
    entry = str(RUNTIME_LIB_DIR)
    current = os.environ.get("LD_LIBRARY_PATH", "")
    if entry in current.split(":"):
        return
    os.environ["LD_LIBRARY_PATH"] = f"{entry}:{current}" if current else entry


@functools.lru_cache(maxsize=1)
def tool_env() -> dict[str, str]:
    """返回 source tools/env.sh 之后的完整环境（缓存）。

    以真实 source 结果为准，避免手工复刻造成漂移。
    """
    proc = subprocess.run(
        ["bash", "-c", f'source "{ENV_SH}" && env -0'],
        capture_output=True,
        check=True,
        text=True,
    )
    out: dict[str, str] = {}
    for entry in proc.stdout.split("\0"):
        if not entry or "=" not in entry:
            continue
        key, _, value = entry.partition("=")
        out[key] = value
    return out


def run_tool(
    cmd: list[str], cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess:
    """在 source tools/env.sh 之后执行 cmd（bash exec 透传参数）。"""
    proc = subprocess.run(
        ["bash", "-c", f'source "{ENV_SH}" && exec "$@"', "run_tool", *cmd],
        cwd=str(cwd or REPO_ROOT),
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {cmd}\n"
            f"stdout:\n{proc.stdout[-4000:]}\nstderr:\n{proc.stderr[-4000:]}"
        )
    return proc
