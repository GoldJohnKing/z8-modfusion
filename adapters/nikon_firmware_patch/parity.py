"""NikonFirmwarePatch v0.5.1 toolkit verification, reference build, and 1,323-site parity audit."""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapters.common import assert_dir_unpolluted, run_isolated_tool
from adapters.providers import EnvelopeProvider
from framework.adapter.base import AdapterError
from framework.core.ids import sha256_bytes, sha256_file

NFP_UPSTREAM_ID = "nikon_firmware_patch"
NFP_PINNED_COMMIT = "25fefa1e17f321ee285bea77b3c54427f9912e4b"
NFP_VERSION = "v0.5.1"

NFP_TOOLKIT_ZIP_REL = "build/inputs/NikonFirmwarePatch-v0.5.1-toolkit.zip"
NFP_TOOLKIT_ZIP_SHA256 = "671121880acbd42d21aa1deb967e616b36cfae842d137e9df2b8e4ef51d8b979"
NFP_TOOLKIT_ZIP_SIZE = 882_762
NFP_TOOLKIT_ZIP_PREFIX = "NikonFirmwarePatch-v0.5.1"
NFP_EXPECTED_UNIT_COUNT = 20
NFP_EXPECTED_RECIPE_SITES = 1_323

STOCK_PACKAGE_SHA256 = "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96"
STOCK_PACKAGE_SIZE = 99_051_117
STOCK_MAIN_SHA256 = "2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853"
STOCK_MAIN_SIZE = 81_807_709

NFP_REF_PACKAGE_FILENAME = "Z_8_0408.bin"
NFP_REF_PACKAGE_SHA256 = "73a151f7ce1f033a5eaadb44cfcf5e37c74bc250addc7841061a3a606fc4bab5"
NFP_REF_VERSION = "04.08"
NFP_REF_TAG = "p0"
NFP_REF_MODULE_NAME = "eg2070_0408p0.bi"

NFP_FEATURE_GROUPS: tuple[str, ...] = (
    "video-recording",
    "log-colour",
    "still-photo-tools",
    "raw-precapture",
)
FOUR_GROUP_PROFILE_KEY = "+".join(NFP_FEATURE_GROUPS)

GROUP_TO_CAPABILITY_ID: dict[str, str] = {
    "video-recording": "nfp.video_recording",
    "log-colour": "nfp.log_colour",
    "still-photo-tools": "nfp.still_photo_tools",
    "raw-precapture": "nfp.raw_precapture",
}

PREFIX_GROUPS: dict[str, tuple[str, ...]] = {
    "video-recording": (
        "h265",
        "prores",
        "opengate-nraw",
        "anamorphic",
        "framing-fixes",
        "shared video menu",
        "shared final video menu",
        "joint condition",
        "joint E4",
    ),
    "log-colour": ("log",),
    "still-photo-tools": (
        "photo-areas",
        "stars",
        "sdr-heif",
        "pixelshift",
        "show selected menu item",
    ),
    "raw-precapture": ("pre-capture",),
}


def classify_nfp_purpose(purpose: str) -> str:
    """Attribute an NFP combinations.json patch purpose string to its feature group."""
    prefix = purpose.split(":", 1)[0].strip()
    for group, prefixes in PREFIX_GROUPS.items():
        if any(prefix.startswith(p) for p in prefixes):
            return group
    return "shared/other"


@dataclass(frozen=True)
class NfpUnitInfo:
    """Verified metadata for one precompiled NFP v0.5.1 binary unit."""

    name: str
    resource: str
    size: int
    sha256: str
    symbol_count: int
    verified_source: str = "zip"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "resource": self.resource,
            "size": self.size,
            "sha256": self.sha256,
            "symbol_count": self.symbol_count,
            "verified_source": self.verified_source,
        }


@dataclass(frozen=True)
class NfpParitySummary:
    """Structured result of the 1,323-site NFP v0.5.1 vs base image parity audit."""

    total_sites: int
    covered_count: int
    nfp_noop_count: int
    uncovered_count: int
    diverging_count: int
    uncovered_offsets: tuple[str, ...]
    nfp_noop_offsets: tuple[str, ...]
    feature_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_sites": self.total_sites,
            "covered_count": self.covered_count,
            "nfp_noop_count": self.nfp_noop_count,
            "uncovered_count": self.uncovered_count,
            "diverging_count": self.diverging_count,
            "uncovered_offsets": list(self.uncovered_offsets),
            "nfp_noop_offsets": list(self.nfp_noop_offsets),
            "feature_counts": dict(self.feature_counts),
        }


def _find_extracted_toolkit_dir(repo_root: Path) -> Path | None:
    candidates = (
        repo_root / "build" / "inputs" / "nfp-v0.5.1" / NFP_TOOLKIT_ZIP_PREFIX,
        repo_root / "build" / "inputs" / "nfp-v0.5.1",
    )
    for cand in candidates:
        if (cand / "resources" / "compiled.json").is_file() and (
            cand / "resources" / "combinations.json"
        ).is_file():
            return cand
    return None


def verify_nfp_toolkit(repo_root: Path) -> dict[str, Any]:
    """Verify NFP v0.5.1 toolkit zip, all 20 compiled units, and 1,323 4-group recipe sites."""
    root = Path(repo_root).resolve()
    zip_path = root / NFP_TOOLKIT_ZIP_REL
    if not zip_path.is_file():
        raise AdapterError(f"NFP v0.5.1 toolkit zip not found: {zip_path}")

    zip_size = zip_path.stat().st_size
    if zip_size != NFP_TOOLKIT_ZIP_SIZE:
        raise AdapterError(
            f"NFP toolkit zip size mismatch at {zip_path}: "
            f"{zip_size} != expected {NFP_TOOLKIT_ZIP_SIZE}"
        )

    zip_sha = sha256_file(zip_path)
    if zip_sha != NFP_TOOLKIT_ZIP_SHA256:
        raise AdapterError(
            f"NFP toolkit zip SHA-256 mismatch at {zip_path}: "
            f"{zip_sha} != expected {NFP_TOOLKIT_ZIP_SHA256}"
        )

    extracted_dir = _find_extracted_toolkit_dir(root)
    compiled_zip_member = f"{NFP_TOOLKIT_ZIP_PREFIX}/resources/compiled.json"
    combinations_zip_member = f"{NFP_TOOLKIT_ZIP_PREFIX}/resources/combinations.json"

    units: dict[str, NfpUnitInfo] = {}
    with zipfile.ZipFile(zip_path, "r") as zf:
        zip_names = set(zf.namelist())
        if compiled_zip_member not in zip_names:
            raise AdapterError(f"missing {compiled_zip_member} inside {zip_path}")
        if combinations_zip_member not in zip_names:
            raise AdapterError(f"missing {combinations_zip_member} inside {zip_path}")

        compiled_raw_bytes = zf.read(compiled_zip_member)
        combinations_raw_bytes = zf.read(combinations_zip_member)

        if extracted_dir is not None:
            ext_compiled_path = extracted_dir / "resources" / "compiled.json"
            ext_combinations_path = extracted_dir / "resources" / "combinations.json"
            if sha256_file(ext_compiled_path) != sha256_bytes(compiled_raw_bytes):
                raise AdapterError(
                    f"extracted compiled.json at {ext_compiled_path} diverges from verified toolkit zip"
                )
            if sha256_file(ext_combinations_path) != sha256_bytes(combinations_raw_bytes):
                raise AdapterError(
                    f"extracted combinations.json at {ext_combinations_path} diverges from verified toolkit zip"
                )

        compiled_data = json.loads(compiled_raw_bytes.decode("utf-8"))
        raw_units = compiled_data.get("units")
        if not isinstance(raw_units, dict) or len(raw_units) != NFP_EXPECTED_UNIT_COUNT:
            actual_cnt = len(raw_units) if isinstance(raw_units, dict) else 0
            raise AdapterError(
                f"expected {NFP_EXPECTED_UNIT_COUNT} compiled NFP units, found {actual_cnt}"
            )

        for unit_name, meta in sorted(raw_units.items()):
            resource = str(meta["resource"])
            expected_bytes = int(meta["bytes"])
            expected_sha = str(meta["sha256"]).lower()
            symbol_count = len(meta.get("symbols") or {})

            zip_member = f"{NFP_TOOLKIT_ZIP_PREFIX}/{resource}"
            if zip_member not in zip_names:
                raise AdapterError(
                    f"compiled unit {unit_name!r} missing from toolkit zip: {zip_member}"
                )
            zip_unit_bytes = zf.read(zip_member)
            if len(zip_unit_bytes) != expected_bytes:
                raise AdapterError(
                    f"compiled unit {unit_name!r} zip size {len(zip_unit_bytes)} != {expected_bytes}"
                )
            zip_unit_sha = sha256_bytes(zip_unit_bytes)
            if zip_unit_sha != expected_sha:
                raise AdapterError(
                    f"compiled unit {unit_name!r} zip SHA-256 {zip_unit_sha} != {expected_sha}"
                )

            verified_source = "zip"
            if extracted_dir is not None:
                ext_bin = extracted_dir / resource
                if not ext_bin.is_file():
                    raise AdapterError(
                        f"compiled unit {unit_name!r} missing in extracted toolkit: {ext_bin}"
                    )
                ext_size = ext_bin.stat().st_size
                if ext_size != expected_bytes:
                    raise AdapterError(
                        f"compiled unit {unit_name!r} extracted size {ext_size} != {expected_bytes}"
                    )
                ext_sha = sha256_file(ext_bin)
                if ext_sha != expected_sha:
                    raise AdapterError(
                        f"compiled unit {unit_name!r} extracted SHA-256 {ext_sha} != {expected_sha}"
                    )
                verified_source = "extracted+zip"

            units[unit_name] = NfpUnitInfo(
                name=unit_name,
                resource=resource,
                size=expected_bytes,
                sha256=expected_sha,
                symbol_count=symbol_count,
                verified_source=verified_source,
            )

    combinations_data = json.loads(combinations_raw_bytes.decode("utf-8"))
    profiles = combinations_data.get("profiles") or {}
    if FOUR_GROUP_PROFILE_KEY not in profiles:
        raise AdapterError(
            f"combinations.json missing 4-group profile {FOUR_GROUP_PROFILE_KEY!r}"
        )
    profile = profiles[FOUR_GROUP_PROFILE_KEY]
    all_patches = combinations_data.get("patches") or []
    recipe_patches = [all_patches[idx] for idx in profile["patches"]]
    if len(recipe_patches) != NFP_EXPECTED_RECIPE_SITES:
        raise AdapterError(
            f"expected {NFP_EXPECTED_RECIPE_SITES} 4-group recipe sites, found {len(recipe_patches)}"
        )

    feature_counts: dict[str, int] = {}
    for entry in recipe_patches:
        group = classify_nfp_purpose(str(entry["purpose"]))
        feature_counts[group] = feature_counts.get(group, 0) + 1

    return {
        "passed": True,
        "toolkit_zip_path": str(zip_path),
        "toolkit_zip_sha256": zip_sha,
        "toolkit_zip_size": zip_size,
        "extracted_dir": str(extracted_dir) if extracted_dir is not None else None,
        "compiled_json_path": (
            str(extracted_dir / "resources" / "compiled.json")
            if extracted_dir is not None
            else None
        ),
        "combinations_json_path": (
            str(extracted_dir / "resources" / "combinations.json")
            if extracted_dir is not None
            else None
        ),
        "unit_count": len(units),
        "units": units,
        "recipe_profile_id": str(profile.get("id", "")),
        "recipe_site_count": len(recipe_patches),
        "feature_groups": list(NFP_FEATURE_GROUPS),
        "feature_counts": feature_counts,
    }


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> Path:
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target = (dest_resolved / member.filename).resolve()
            if not target.is_relative_to(dest_resolved):
                raise AdapterError(f"zip slip detected in {zip_path}: {member.filename!r}")
            if member.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(member.filename))
    toolkit_root = dest_resolved / NFP_TOOLKIT_ZIP_PREFIX
    if not (toolkit_root / "patch.py").is_file():
        raise AdapterError(f"extracted toolkit missing patch.py under {toolkit_root}")
    return toolkit_root


def run_nfp_reference_build(
    repo_root: Path,
    stock_package_path: Path,
    work_dir: Path,
) -> tuple[bytes, bytes]:
    """Run NFP v0.5.1 4-group reference build and return `(nfp_package_bytes, nfp_main_bytes)`.

    Reuses `repo_root/build/nfp-ref/Z_8_0408.bin` ONLY when its SHA-256 matches the
    pinned `73a151f7...` reference hash; otherwise invokes `patch.py` in isolation
    under `work_dir` and unpacks MAIN via `EnvelopeProvider`.
    """
    root = Path(repo_root).resolve()
    stock_pkg = Path(stock_package_path).resolve()
    work_path = Path(work_dir).resolve()

    refs_root = (root / "refs").resolve()
    if work_path.is_relative_to(refs_root):
        raise AdapterError(f"work_dir must never reside inside refs/: {work_path}")

    if not stock_pkg.is_file():
        raise AdapterError(f"stock package not found: {stock_pkg}")
    if stock_pkg.stat().st_size != STOCK_PACKAGE_SIZE:
        raise AdapterError(
            f"stock package size mismatch: {stock_pkg.stat().st_size} != {STOCK_PACKAGE_SIZE}"
        )
    stock_pkg_bytes = stock_pkg.read_bytes()
    stock_pkg_sha = sha256_bytes(stock_pkg_bytes)
    if stock_pkg_sha != STOCK_PACKAGE_SHA256:
        raise AdapterError(
            f"stock package SHA-256 mismatch: {stock_pkg_sha} != {STOCK_PACKAGE_SHA256}"
        )

    cached_pkg = root / "build" / "nfp-ref" / NFP_REF_PACKAGE_FILENAME
    nfp_pkg_bytes: bytes | None = None
    if cached_pkg.is_file() and sha256_file(cached_pkg) == NFP_REF_PACKAGE_SHA256:
        nfp_pkg_bytes = cached_pkg.read_bytes()

    if nfp_pkg_bytes is None:
        toolkit_info = verify_nfp_toolkit(root)
        extracted_str = toolkit_info.get("extracted_dir")
        if extracted_str and (Path(extracted_str) / "patch.py").is_file():
            toolkit_dir = Path(extracted_str)
        else:
            toolkit_dir = _safe_extract_zip(
                Path(toolkit_info["toolkit_zip_path"]),
                work_path / "nfp-toolkit-src",
            )

        out_dir = work_path / "nfp-ref-out"
        if out_dir.exists():
            shutil.rmtree(out_dir)
        work_path.mkdir(parents=True, exist_ok=True)

        cmd = [
            sys.executable,
            "-B",
            "patch.py",
            str(stock_pkg),
            "--features",
            *NFP_FEATURE_GROUPS,
            "--version",
            NFP_REF_VERSION,
            "--tag",
            NFP_REF_TAG,
            "--output",
            str(out_dir),
        ]
        proc = run_isolated_tool(
            cmd,
            repo_root=root,
            cwd=toolkit_dir,
            work_dir=work_path,
            check=False,
        )
        log_path = work_path / "nfp-ref.log"
        log_path.write_text(
            proc.stdout + "\n=== STDERR ===\n" + proc.stderr,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise AdapterError(
                f"NFP v0.5.1 reference build failed (exit {proc.returncode}); see {log_path}"
            )

        out_pkg = out_dir / NFP_REF_PACKAGE_FILENAME
        if not out_pkg.is_file():
            raise AdapterError(f"NFP reference build did not produce {out_pkg}; see {log_path}")
        nfp_pkg_bytes = out_pkg.read_bytes()
        out_sha = sha256_bytes(nfp_pkg_bytes)
        if out_sha != NFP_REF_PACKAGE_SHA256:
            raise AdapterError(
                f"NFP reference package SHA-256 mismatch: {out_sha} != {NFP_REF_PACKAGE_SHA256}"
            )

    try:
        env_provider = EnvelopeProvider(root)
        nfp_main_bytes = env_provider.unpack_main(
            nfp_pkg_bytes,
            stock_pkg_bytes,
            module_name=NFP_REF_MODULE_NAME,
        )
    except Exception as exc:
        raise AdapterError(f"failed to unpack NFP reference MAIN via EnvelopeProvider: {exc}") from exc

    if len(nfp_main_bytes) != STOCK_MAIN_SIZE:
        raise AdapterError(
            f"unpacked NFP reference MAIN size {len(nfp_main_bytes)} != expected {STOCK_MAIN_SIZE}"
        )

    for submodule_rel in ("refs/NikonFirmwarePatch", "refs/z8-card-wav"):
        sub_dir = root / submodule_rel
        if sub_dir.is_dir():
            try:
                assert_dir_unpolluted(sub_dir)
            except AssertionError as exc:
                raise AdapterError(f"submodule polluted during NFP reference build: {exc}") from exc

    return nfp_pkg_bytes, nfp_main_bytes


def audit_nfp_embedded_parity(
    stock_main: bytes,
    base_main: bytes,
    nfp_main: bytes,
    combinations_json_path: Path,
) -> NfpParitySummary:
    """Reproduce the exact 1,323-site NFP v0.5.1 embedded parity audit against a base image."""
    if len(stock_main) != len(base_main) or len(stock_main) != len(nfp_main):
        raise AdapterError(
            f"parity audit requires equal-length MAIN images: "
            f"stock={len(stock_main)}, base={len(base_main)}, nfp={len(nfp_main)}"
        )

    comb_path = Path(combinations_json_path)
    if not comb_path.is_file():
        raise AdapterError(f"combinations.json not found: {comb_path}")

    recipes = json.loads(comb_path.read_text(encoding="utf-8"))
    profiles = recipes.get("profiles") or {}
    if FOUR_GROUP_PROFILE_KEY not in profiles:
        raise AdapterError(
            f"combinations.json missing profile {FOUR_GROUP_PROFILE_KEY!r}: {comb_path}"
        )
    profile = profiles[FOUR_GROUP_PROFILE_KEY]
    all_patches = recipes.get("patches") or []
    recipe_patches = [all_patches[idx] for idx in profile["patches"]]

    covered_count = 0
    diverging_count = 0
    nfp_noop_offsets: list[str] = []
    uncovered_offsets: list[str] = []
    feature_counts: dict[str, int] = {}

    for entry in recipe_patches:
        off_str = str(entry["offset"])
        off = int(off_str, 16)
        length = int(entry["bytes"])
        purpose = str(entry["purpose"])
        group = classify_nfp_purpose(purpose)
        feature_counts[group] = feature_counts.get(group, 0) + 1

        stock_slice = stock_main[off : off + length]
        base_slice = base_main[off : off + length]
        nfp_slice = nfp_main[off : off + length]

        if nfp_slice == stock_slice:
            nfp_noop_offsets.append(off_str)
        elif base_slice != stock_slice:
            covered_count += 1
            if base_slice != nfp_slice:
                diverging_count += 1
        else:
            uncovered_offsets.append(off_str)

    return NfpParitySummary(
        total_sites=len(recipe_patches),
        covered_count=covered_count,
        nfp_noop_count=len(nfp_noop_offsets),
        uncovered_count=len(uncovered_offsets),
        diverging_count=diverging_count,
        uncovered_offsets=tuple(uncovered_offsets),
        nfp_noop_offsets=tuple(nfp_noop_offsets),
        feature_counts=feature_counts,
    )
