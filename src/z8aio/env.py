"""项目内工具环境：包装 tools/env.sh，供子进程调用上游构建器。"""

from __future__ import annotations

import functools
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_SH = REPO_ROOT / "tools" / "env.sh"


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
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {cmd}\n"
            f"stdout:\n{proc.stdout[-4000:]}\nstderr:\n{proc.stderr[-4000:]}"
        )
    return proc
