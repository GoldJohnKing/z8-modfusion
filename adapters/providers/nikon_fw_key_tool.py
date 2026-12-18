"""Isolated provider for `nikon-fw-key-tool` decryption and stock MAIN extraction."""

from __future__ import annotations

import binascii
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from adapters.common.isolation import run_isolated_tool
from framework.core.artifacts import FirmwareArtifact
from framework.core.ids import deterministic_id, sha256_bytes, sha256_file
from framework.upstream.manager import UpstreamManager

from .envelope import EnvelopeProvider

_DEC_HEADER_BYTES = 0x20
_MODULE_LINE_RE = re.compile(
    r"^\s+(\S+)\s+off=0x([0-9a-fA-F]+)\s+len=0x([0-9a-fA-F]+)\s*$"
)
_SIZE_LINE_RE = re.compile(r"^\s+size\s+(\d+)\s+bytes\s*$")
_CHECKSUMS_LINE_RE = re.compile(
    r"^\s+checksums\s+(\d+)\s+module CRCs \+ package CRC verified\s*$"
)


class NikonFwKeyToolProvider:
    """Extracts verified stock MAIN and runs independent package CRC verification."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.key_tool_dir = self.repo_root / "nikon-fw-key-tool"
        self.decrypt_script = self.key_tool_dir / "decrypt_firmware.py"
        self._manager = UpstreamManager(self.repo_root)

    def _key_tool_commit(self) -> str:
        return self._manager.get_upstream("nikon_fw_key_tool").commit

    def extract_stock_main(
        self,
        stock_package_path: Path,
        *,
        work_dir: Path | None = None,
        expected_stock_pkg_sha256: str | None = None,
        expected_stock_main_sha256: str | None = None,
    ) -> tuple[bytes, FirmwareArtifact]:
        """Verify stock package and return `(stock_main_bytes, FirmwareArtifact)`.

        Reuses `build/inputs/stock_main.bi` only when both its SHA-256 and byte
        size match the lockfile (or caller-supplied expected hash). Otherwise
        unpacks directly from `stock_package_path` via `EnvelopeProvider`.
        """
        pkg_path = Path(stock_package_path)
        if not pkg_path.is_file():
            raise FileNotFoundError(f"stock package not found: {pkg_path}")

        pkg_asset = self._manager.get_asset("stock_z8_c311_package")
        main_asset = self._manager.get_asset("stock_z8_c311_main")
        stock_profile_id = str(
            self._manager.baseline.get("stock_firmware_profile", "nikon-z8-c3.11-stock")
        )

        expected_pkg_sha = (expected_stock_pkg_sha256 or pkg_asset.sha256).lower()
        expected_main_sha = (expected_stock_main_sha256 or main_asset.sha256).lower()
        check_locked_pkg_size = expected_stock_pkg_sha256 is None
        check_locked_main_size = expected_stock_main_sha256 is None

        pkg_size = pkg_path.stat().st_size
        pkg_sha = sha256_file(pkg_path)
        if check_locked_pkg_size and pkg_size != pkg_asset.size:
            raise ValueError(
                f"stock package size mismatch: {pkg_size} != locked {pkg_asset.size}"
            )
        if pkg_sha != expected_pkg_sha:
            raise ValueError(
                f"stock package sha256 mismatch: {pkg_sha} != expected {expected_pkg_sha}"
            )

        pkg_artifact_id = deterministic_id(
            "artifact",
            {"sha256": pkg_sha, "size": pkg_size, "format": "nikon-update-package"},
        )

        cached_main = main_asset.resolve_path(self.repo_root)
        artifact_path: Path | None = None
        main_bytes: bytes
        upstream_revisions: dict[str, str]

        if (
            cached_main.is_file()
            and (not check_locked_main_size or cached_main.stat().st_size == main_asset.size)
            and sha256_file(cached_main) == expected_main_sha
        ):
            main_bytes = cached_main.read_bytes()
            artifact_path = cached_main.resolve()
            upstream_revisions = {"nikon_fw_key_tool": self._key_tool_commit()}
        else:
            env_provider = EnvelopeProvider(self.repo_root)
            main_bytes = env_provider.unpack_stock_main(pkg_path.read_bytes())
            if check_locked_main_size and len(main_bytes) != main_asset.size:
                raise ValueError(
                    f"unpacked stock MAIN size mismatch: {len(main_bytes)} != locked {main_asset.size}"
                )
            unpacked_sha = sha256_bytes(main_bytes)
            if unpacked_sha != expected_main_sha:
                raise ValueError(
                    f"unpacked stock MAIN sha256 mismatch: {unpacked_sha} != expected {expected_main_sha}"
                )
            if work_dir is not None:
                out_dir = Path(work_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                artifact_path = (out_dir / "stock_main.bi").resolve()
                artifact_path.write_bytes(main_bytes)
            upstream_revisions = {
                "z8_card_wav": self._manager.get_upstream("z8_card_wav").commit
            }

        main_sha = sha256_bytes(main_bytes)
        main_size = len(main_bytes)
        main_artifact_id = deterministic_id(
            "artifact",
            {"sha256": main_sha, "size": main_size, "format": "nikon-main"},
        )
        main_artifact = FirmwareArtifact(
            artifact_id=main_artifact_id,
            filename=artifact_path.name if artifact_path else main_asset.name,
            sha256=main_sha,
            size=main_size,
            container_format="nikon-main",
            firmware_identity=stock_profile_id,
            path=artifact_path,
            role="stock_main",
            profile_id=stock_profile_id,
            parent_artifact_ids=(pkg_artifact_id,),
            upstream_revisions=upstream_revisions,
        )
        return main_bytes, main_artifact

    def verify_package_independent(
        self,
        package_path: Path,
        *,
        key_json_path: Path | None = None,
        work_dir: Path | None = None,
    ) -> dict[str, Any]:
        """Decrypt `package_path` with `nikon-fw-key-tool/decrypt_firmware.py` in isolation.

        Verifies all 5 module CRCs and the package CRC, and extracts the EG module
        size/SHA-256 plus CRC16-stripped MAIN size/SHA-256.
        """
        pkg_path = Path(package_path).resolve()
        if not pkg_path.is_file():
            raise FileNotFoundError(f"package not found: {pkg_path}")
        if not self.decrypt_script.is_file():
            raise FileNotFoundError(
                f"decrypt_firmware.py not found: {self.decrypt_script}"
            )

        key_path = (
            Path(key_json_path).resolve()
            if key_json_path is not None
            else (self.repo_root / "build" / "inputs" / "key.json").resolve()
        )
        if not key_path.is_file():
            raise FileNotFoundError(f"key.json not found: {key_path}")

        if work_dir is not None:
            target_dir = Path(work_dir).resolve()
            target_dir.mkdir(parents=True, exist_ok=True)
            return self._run_decrypt_verification(
                pkg_path, key_path, target_dir, keep_decrypted=True
            )

        with tempfile.TemporaryDirectory(prefix="modfusion-keytool-") as tmp:
            return self._run_decrypt_verification(
                pkg_path, key_path, Path(tmp).resolve(), keep_decrypted=False
            )

    def _run_decrypt_verification(
        self,
        pkg_path: Path,
        key_path: Path,
        work_path: Path,
        *,
        keep_decrypted: bool,
    ) -> dict[str, Any]:
        dec_path = work_path / f"{pkg_path.stem}.dec"
        cmd = [
            sys.executable,
            "-B",
            str(self.decrypt_script),
            "--key",
            str(key_path),
            "--firmware",
            str(pkg_path),
            "--out",
            str(dec_path),
            "--force",
        ]
        proc = run_isolated_tool(
            cmd,
            repo_root=self.repo_root,
            cwd=work_path,
            work_dir=work_path,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"decrypt_firmware.py failed (exit {proc.returncode}) for {pkg_path}\n"
                f"stdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
            )
        if not dec_path.is_file():
            raise RuntimeError(
                f"decrypt_firmware.py exited 0 but did not produce {dec_path}"
            )

        raw_modules: list[tuple[str, int, int]] = []
        dec_size: int | None = None
        verified_module_crcs = 0
        package_crc_verified = False

        for line in proc.stdout.splitlines():
            mod_match = _MODULE_LINE_RE.match(line)
            if mod_match:
                raw_modules.append(
                    (
                        mod_match.group(1),
                        int(mod_match.group(2), 16),
                        int(mod_match.group(3), 16),
                    )
                )
                continue
            size_match = _SIZE_LINE_RE.match(line)
            if size_match:
                dec_size = int(size_match.group(1))
                continue
            chk_match = _CHECKSUMS_LINE_RE.match(line)
            if chk_match:
                verified_module_crcs = int(chk_match.group(1))
                package_crc_verified = True

        actual_dec_size = dec_path.stat().st_size
        if dec_size is None:
            dec_size = actual_dec_size
        elif dec_size != actual_dec_size:
            raise RuntimeError(
                f"reported decrypted size {dec_size} != file size {actual_dec_size}"
            )

        if len(raw_modules) != 5:
            raise RuntimeError(
                f"expected 5 modules in decrypted package, parsed {len(raw_modules)}"
            )
        if verified_module_crcs != len(raw_modules) or not package_crc_verified:
            raise RuntimeError(
                f"checksum verification incomplete: modules={len(raw_modules)}, "
                f"verified_crcs={verified_module_crcs}, package_crc={package_crc_verified}"
            )

        modules_info: list[dict[str, Any]] = []
        eg_info: dict[str, Any] | None = None
        with dec_path.open("rb") as fh:
            for name, body_off, mod_len in raw_modules:
                file_off = _DEC_HEADER_BYTES + body_off
                fh.seek(file_off)
                mod_bytes = fh.read(mod_len)
                if len(mod_bytes) != mod_len:
                    raise RuntimeError(
                        f"truncated module {name}: read {len(mod_bytes)} != {mod_len}"
                    )
                mod_sha = sha256_bytes(mod_bytes)
                crc16_zero = mod_len >= 2 and binascii.crc_hqx(mod_bytes, 0) == 0
                if not crc16_zero:
                    raise RuntimeError(
                        f"module {name} failed independent CRC16 zero check"
                    )
                entry = {
                    "name": name,
                    "body_offset": body_off,
                    "file_offset": file_off,
                    "size": mod_len,
                    "sha256": mod_sha,
                    "crc16_zero": crc16_zero,
                }
                modules_info.append(entry)
                if name.startswith("eg2070_"):
                    main_bytes = mod_bytes[:-2]
                    eg_info = {
                        **entry,
                        "main_size": len(main_bytes),
                        "main_sha256": sha256_bytes(main_bytes),
                    }

        if eg_info is None:
            raise RuntimeError(
                f"no EG module (eg2070_*) found in {pkg_path}; modules={[m['name'] for m in modules_info]}"
            )

        return {
            "passed": True,
            "package_path": str(pkg_path),
            "package_size": pkg_path.stat().st_size,
            "package_sha256": sha256_file(pkg_path),
            "decrypted_size": dec_size,
            "module_count": len(modules_info),
            "modules": modules_info,
            "module_crcs_verified": verified_module_crcs,
            "package_crc_verified": package_crc_verified,
            "eg_module": eg_info,
            "tool_commit": self._key_tool_commit(),
            "key_path": str(key_path),
            "decrypted_path": str(dec_path) if keep_decrypted else None,
            "stdout": proc.stdout,
        }
