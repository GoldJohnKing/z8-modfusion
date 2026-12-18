"""Shared isolation, subprocess, and binary diff utilities for ModFusion adapters."""

from .diff_extract import RawDiffSpan, diff_bytes
from .isolation import (
    assert_dir_unpolluted,
    controlled_env,
    no_bytecode_import,
    run_isolated_tool,
)

__all__ = [
    "RawDiffSpan",
    "assert_dir_unpolluted",
    "controlled_env",
    "diff_bytes",
    "no_bytecode_import",
    "run_isolated_tool",
]
