"""Deterministic hashing, ID generation, and firmware Build ID calculation."""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path
from typing import Any


def sha256_bytes(data: bytes | bytearray | memoryview) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of a file."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def deterministic_id(prefix: str, payload: Any, length: int = 12) -> str:
    """Generate a deterministic short ID from canonical JSON representation."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:length]
    return f"{prefix}:{digest}"


def compute_build_id(
    main: bytes | bytearray,
    build_id_offset: int = 0x9E060,
    flag: int = 0x01000000,
) -> int:
    """Compute Nikon Z8 / Fenestra Build ID without mutating input image."""
    if len(main) < build_id_offset + 4:
        raise ValueError(
            f"image too short ({len(main):#x}) for build_id at {build_id_offset:#x}"
        )
    h = hashlib.sha256()
    mv = memoryview(main)
    h.update(mv[:build_id_offset])
    h.update(b"\x00\x00\x00\x00")
    h.update(mv[build_id_offset + 4 :])
    digest = h.digest()
    return struct.unpack("<I", digest[:4])[0] | flag
