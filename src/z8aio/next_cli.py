"""CLI entrypoint bridge exposing `modfusion` from `z8aio` package scripts."""

from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from framework.cli import main as framework_main

    raise SystemExit(framework_main())
