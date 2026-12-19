"""Unified Patch Engine: ARM64 Linker, OperationExecutor, BuildTransaction, and Write records."""

from .executor import ExecutionError, OperationExecutor
from .linker import (
    decode_arm64_branch_target,
    encode_arm64_branch,
    encode_pub_ver_words,
    reencode_arm64_branch,
    verify_arm64_code,
)
from .transaction import BuildTransaction, PatchEngine
from .writeset import (
    PreimageError,
    Write,
    WriteProvenance,
    diff_images,
)

__all__ = [
    "BuildTransaction",
    "ExecutionError",
    "OperationExecutor",
    "PatchEngine",
    "PreimageError",
    "Write",
    "WriteProvenance",
    "decode_arm64_branch_target",
    "diff_images",
    "encode_arm64_branch",
    "encode_pub_ver_words",
    "reencode_arm64_branch",
    "verify_arm64_code",
]
