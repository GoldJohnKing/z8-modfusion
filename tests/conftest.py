"""共享测试夹具。

五个测试文件原先各自独立调用 compose() 合成同一份镜像（每次约 17 秒），现在
整个会话只合成一次，各文件按自己的形状取用。合成结果是只读共享数据；要做
变异的测试在自己的副本上改，不碰这份镜像。
"""

from __future__ import annotations

import json

import pytest

from z8aio.compose import compose
from z8aio.env import ensure_runtime_libs

# QEMU 冒烟测试启动的 QEMU 需要先找到 tools/libfdt 里的 libfdt.so.1；子进程继承这里的环境。
ensure_runtime_libs()


@pytest.fixture(scope="session")
def shared_compose(tmp_path_factory):
    out = tmp_path_factory.mktemp("aio-shared")
    r = compose(out_dir=out)
    return {
        "result": r,
        "main": r.main.read_bytes(),
        "package": r.package.read_bytes(),
        "report": json.loads(r.report.read_text()),
    }
