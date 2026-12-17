"""Unified Patch Engine: WriteSet, ARM64 Linker, OperationExecutor, and BuildTransaction."""

from .executor import ExecutionError, OperationExecutor
from .linker import (
    decode_arm64_branch_target,
    encode_arm64_branch,
    encode_pub_ver_words,
    verify_arm64_code,
)
from .transaction import BuildTransaction, PatchEngine
from .writeset import (
    PreimageError,
    Write,
    WriteProvenance,
    WriteSet,
    diff_images,
    intersect,
)

__all__ = [
    "BuildTransaction",
    "ExecutionError",
    "OperationExecutor",
    "PatchEngine",
    "PreimageError",
    "Write",
    "WriteProvenance",
    "WriteSet",
    "decode_arm64_branch_target",
    "diff_images",
    "encode_arm64_branch",
    "encode_pub_ver_words",
    "intersect",
    "verify_arm64_code",
]
