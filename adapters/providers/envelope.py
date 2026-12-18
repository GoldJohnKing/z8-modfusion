"""Bytecode-free wrapper over `refs/z8-card-wav` envelope packing and unpacking."""

from __future__ import annotations

import binascii
import re
from pathlib import Path
from typing import Any

from adapters.common.isolation import no_bytecode_import

_VERSION_RE = re.compile(r"\d{2}\.\d{2}\.\w{2}")
STOCK_EG_MODULE_NAME = "eg2070_0311b0.bi"


class EnvelopeProvider:
    """Packs and unpacks Nikon Z8 update packages using immutable `refs/z8-card-wav`."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.cardwav_dir = self.repo_root / "refs" / "z8-card-wav"

    def _load_cardwav(self) -> tuple[Any, Any]:
        if not self.cardwav_dir.is_dir():
            raise FileNotFoundError(
                f"z8-card-wav directory not found: {self.cardwav_dir}"
            )
        with no_bytecode_import(self.cardwav_dir):
            from z8cardwav import envelope as z8env
            from z8cardwav import stack as z8stack
        return z8env, z8stack

    @staticmethod
    def module_name_for_version(version: str) -> str:
        """Convert a version like `'05.01.p1'` to `'eg2070_0501p1.bi'`."""
        if not _VERSION_RE.fullmatch(version):
            raise ValueError(
                f"version must match ^\\d{{2}}\\.\\d{{2}}\\.\\w{{2}}$, got {version!r}"
            )
        compact = version.replace(".", "")
        return f"eg2070_{compact}.bi"

    @staticmethod
    def append_crc16(main_bytes: bytes) -> bytes:
        """Append 2-byte big-endian CRC16 (crc_hqx, init=0) so total EG CRC is zero."""
        crc = binascii.crc_hqx(main_bytes, 0)
        eg = main_bytes + crc.to_bytes(2, "big")
        if binascii.crc_hqx(eg, 0) != 0:
            raise RuntimeError("CRC16 trailer does not zero the EG CRC")
        return eg

    def repack(
        self,
        main_bytes: bytes,
        stock_package_bytes: bytes,
        *,
        version: str,
    ) -> bytes:
        """Repack a variable-length Nikon Z8 update package from MAIN bytes."""
        if not main_bytes:
            raise ValueError("main_bytes must be non-empty")
        name = self.module_name_for_version(version)
        eg = self.append_crc16(main_bytes)
        z8env, z8stack = self._load_cardwav()
        stock_pkg = z8env.Package(stock_package_bytes)
        return bytes(z8stack.pack(stock_pkg, eg, name))

    def unpack_main(
        self,
        package_bytes: bytes,
        stock_package_bytes: bytes,
        *,
        module_name: str,
    ) -> bytes:
        """Unpack EG module, verify CRC16 == 0, and return raw MAIN bytes without CRC16."""
        z8env, z8stack = self._load_cardwav()
        stock_pkg = z8env.Package(stock_package_bytes)
        eg = z8stack.unpack(stock_pkg, package_bytes, module_name)
        if len(eg) < 2 or binascii.crc_hqx(eg, 0) != 0:
            raise ValueError(
                f"EG module {module_name!r} failed CRC16 zero check (len={len(eg)})"
            )
        return bytes(eg[:-2])

    def unpack_stock_main(self, stock_package_bytes: bytes) -> bytes:
        """Unpack stock `eg2070_0311b0.bi` directly from `Z_8_0311.bin` and verify CRC16."""
        z8env, _z8stack = self._load_cardwav()
        stock_pkg = z8env.Package(stock_package_bytes)
        eg_entry = stock_pkg.modules[2]
        if eg_entry["name"] != STOCK_EG_MODULE_NAME:
            raise ValueError(
                f"expected stock EG module {STOCK_EG_MODULE_NAME!r}, got {eg_entry['name']!r}"
            )
        eg = stock_pkg.eg
        if len(eg) < 2 or binascii.crc_hqx(eg, 0) != 0:
            raise ValueError(
                f"stock EG module {STOCK_EG_MODULE_NAME!r} failed CRC16 zero check (len={len(eg)})"
            )
        return bytes(eg[:-2])
