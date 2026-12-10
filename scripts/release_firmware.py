#!/usr/bin/env python3
"""用户侧固件生成工具入口（零安装，仅需 Python 3.12+ 标准库）。

把本文件连同套件中的 src/、refs/z8-card-wav、release-manifest.json 保持
原相对布局，即可在任意目录运行：

    python scripts/release_firmware.py build
    python scripts/release_firmware.py verify

完整步骤见 docs/release-user-guide.md。
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from z8aio.release import cli

if __name__ == "__main__":
    raise SystemExit(cli())