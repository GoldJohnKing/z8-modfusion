"""Native Build Adapter for upstream `fenestra-z8` V71.7-r32 (No-Fenestra Pure EL1)."""

from __future__ import annotations

import json
import os
import struct
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from adapters.common import assert_dir_unpolluted, diff_bytes, run_isolated_tool
from adapters.providers import NikonFwKeyToolProvider
from framework.adapter.base import AdapterError, AdapterExecutionContext, AdapterOutput
from framework.adapter.contract import AdapterContract, AdapterValidationResult
from framework.artifact.store import (
    ArtifactRole,
    ArtifactVerificationError,
    IntermediateArtifactRecord,
    IntermediateArtifactStore,
)
from framework.capability.models import CapabilitySpec
from framework.conflict.models import BaseWriteInterval
from framework.core.artifacts import (
    AddressSpace,
    EvidenceRecord,
    EvidenceStatus,
    VerificationScope,
)
from framework.core.ids import (
    compute_build_id,
    deterministic_id,
    sha256_bytes,
    sha256_file,
)
from framework.upstream.manager import UpstreamManager

FENESTRA_UPSTREAM_ID = "fenestra_z8"
FENESTRA_PINNED_COMMIT = "c027a6b64e8c37a64be4e6976674aace52ad90f4"
QEMU_YCX81_UPSTREAM_ID = "z8_qemu_ycx81"
QEMU_YCX81_PINNED_COMMIT = "d371ead7b3804a90342a6b57bc5bc3d55124ab62"
EMBEDDED_NFP_PINNED_COMMIT = "25fefa1e17f321ee285bea77b3c54427f9912e4b"

BUILD_SCRIPT_REL = "research/z8-live/from-stock-v71r7/build.py"
NFP_BUNDLE_MANIFEST_REL = "research/z8-live/from-stock-v71r7/assets/nfp_v050/manifest.json"
NFP_BUNDLE_SCHEMA = "v71r5.nfp_v051_bundle/v1"
EXPECTED_NFP_FEATURES: tuple[str, ...] = (
    "video-recording",
    "log-colour",
    "still-photo-tools",
    "raw-precapture",
)

STOCK_PROFILE_ID = "nikon-z8-c3.11-stock"
BASE_PROFILE_ID = "nikon-z8-c3.11-fenestra-r32"
STOCK_PACKAGE_SHA256 = "d67413c2ede6b9ce8887175f20700bd9fbad2a973a4820968c45503d15d80d96"
STOCK_PACKAGE_SIZE = 99_051_117
STOCK_MAIN_SHA256 = "2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853"
STOCK_MAIN_SIZE = 81_807_709

BASE_MAIN_SHA256 = "4fea9a02842524afa46df6ae1be3f266b51865a80492e003aa32057c90c95f8d"
BASE_MAIN_SIZE = 81_807_709
BASE_PACKAGE_SHA256 = "a14cd17b3de9c5a33ead0af4dc4926bca6121871e469299247f5693e162ed67a"
BASE_PACKAGE_SIZE = 99_051_117
BASE_PACKAGE_FILENAME = "Z_8_0417.bin"
BASE_MAIN_FILENAME = "main.main"
BASE_BUILD_ID = 0xB5D0BEF5
BUILD_ID_OFFSET = 0x9E060
VA_BASE = 0x40160000
INTERVAL_COALESCE_GAP = 255
DEFAULT_FONT_PATH = Path("/mnt/c/Windows/Fonts/msyh.ttc")

EMBEDDED_NFP_CAPABILITIES: tuple[str, ...] = (
    "nfp.video_recording",
    "nfp.log_colour",
    "nfp.still_photo_tools",
    "nfp.raw_precapture",
)

NOTABLE_BASE_MODIFICATIONS: tuple[str, ...] = (
    "fenestra.r32.special_site:0x407138D0:aspect_fix_replaces_nfp_evf_fit_hook",
    "fenestra.r32.special_site:0x40CF4620..0x40CF4634:pool6_slot_size_0x1C2000_superset",
    "fenestra.r32.special_site:0x41184D8C..0x41184D94:loader_copy_end_0x40C00000",
    "fenestra.r32.stage1_hook:0x4032DC80:sq_motion_wrapper",
    "fenestra.r32.stage1_hook:0x4032DD60:sq_motion_wrapper",
    "fenestra.r32.base_nraw_hook:0x40F3E78C:nraw_hook",
)

_ADAPTER_DIR = Path(__file__).resolve().parent


def _load_capabilities_yaml(path: Path) -> tuple[CapabilitySpec, ...]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = raw.get("capabilities") or raw.get("capability_catalog") or ()
    return tuple(CapabilitySpec.from_dict(dict(item)) for item in entries)


def _coalesce_base_intervals(
    stock_main: bytes,
    base_main: bytes,
    *,
    max_gap: int = INTERVAL_COALESCE_GAP,
    owner: str = "fenestra",
) -> tuple[tuple[BaseWriteInterval, ...], int, int]:
    """Compute coalesced BaseWriteInterval records matching base-diff-ranges (gap <= 255 B)."""
    raw_spans = diff_bytes(stock_main, base_main, tag_prefix="fenestra_r32")
    merged: list[tuple[int, int, int]] = []
    total_diff_bytes = 0
    for span in raw_spans:
        span_len = len(span.new)
        end = span.offset + span_len
        total_diff_bytes += span_len
        if merged and span.offset - merged[-1][1] <= max_gap:
            prev_start, _prev_end, prev_diff = merged[-1]
            merged[-1] = (prev_start, end, prev_diff + span_len)
        else:
            merged.append((span.offset, end, span_len))

    intervals: list[BaseWriteInterval] = []
    for idx, (start, end, diff_count) in enumerate(merged):
        span_len = end - start
        va_start = VA_BASE + start
        va_end = VA_BASE + end
        intervals.append(
            BaseWriteInterval(
                interval_id=f"fenestra.r32.diff.{idx:03d}",
                owner_feature=owner,
                offset_start=start,
                offset_end=end,
                address_space=AddressSpace.FILE_OFFSET.value,
                base_bytes_hex=base_main[start:end].hex() if span_len <= 64 else "",
                stock_bytes_hex=stock_main[start:end].hex() if span_len <= 64 else "",
                description=(
                    f"fenestra r32 diff [{va_start:#x}, {va_end:#x}) "
                    f"({diff_count} changed B in {span_len} B span)"
                ),
            )
        )
    return tuple(intervals), len(raw_spans), total_diff_bytes


def _verify_base_outputs(
    main_path: Path,
    pkg_path: Path,
    *,
    label: str,
) -> tuple[bytes, str, str, int]:
    """Fail-closed verification of Fenestra r32 `main.main` and `Z_8_0417.bin`."""
    if not main_path.is_file() or not pkg_path.is_file():
        raise AdapterError(
            f"incomplete {label} at {main_path.parent}: "
            f"main_exists={main_path.is_file()}, pkg_exists={pkg_path.is_file()}"
        )

    main_size = main_path.stat().st_size
    if main_size != BASE_MAIN_SIZE:
        raise AdapterError(
            f"{label} main.main size mismatch at {main_path}: "
            f"{main_size} != expected {BASE_MAIN_SIZE}"
        )

    pkg_size = pkg_path.stat().st_size
    if pkg_size != BASE_PACKAGE_SIZE:
        raise AdapterError(
            f"{label} {BASE_PACKAGE_FILENAME} size mismatch at {pkg_path}: "
            f"{pkg_size} != expected {BASE_PACKAGE_SIZE}"
        )

    main_bytes = main_path.read_bytes()
    main_sha = sha256_bytes(main_bytes)
    if main_sha != BASE_MAIN_SHA256:
        raise AdapterError(
            f"{label} main.main SHA-256 mismatch at {main_path}: "
            f"{main_sha} != expected {BASE_MAIN_SHA256}"
        )

    pkg_sha = sha256_file(pkg_path)
    if pkg_sha != BASE_PACKAGE_SHA256:
        raise AdapterError(
            f"{label} {BASE_PACKAGE_FILENAME} SHA-256 mismatch at {pkg_path}: "
            f"{pkg_sha} != expected {BASE_PACKAGE_SHA256}"
        )

    stored_build_id = struct.unpack_from("<I", main_bytes, BUILD_ID_OFFSET)[0]
    computed_build_id = compute_build_id(main_bytes, build_id_offset=BUILD_ID_OFFSET)
    if stored_build_id != BASE_BUILD_ID or computed_build_id != BASE_BUILD_ID:
        raise AdapterError(
            f"{label} Build ID mismatch at {BUILD_ID_OFFSET:#x}: "
            f"stored={stored_build_id:#010x}, computed={computed_build_id:#010x}, "
            f"expected={BASE_BUILD_ID:#010x}"
        )

    if IntermediateArtifactStore.meta_path_for(main_path).is_file():
        store = IntermediateArtifactStore(main_path.parent)
        try:
            store.verify_cached_artifact(
                main_path,
                expected_sha256=BASE_MAIN_SHA256,
                expected_size=BASE_MAIN_SIZE,
                expected_profile_id=BASE_PROFILE_ID,
                role=ArtifactRole.INTERMEDIATE_MAIN,
            )
        except ArtifactVerificationError as exc:
            raise AdapterError(f"{label} companion metadata verification failed: {exc}") from exc

    return main_bytes, main_sha, pkg_sha, stored_build_id


class FenestraZ8Adapter:
    """Build adapter invoking `refs/fenestra-z8` V71.7-r32 (`--variant nofenestra`)."""

    def __init__(self, repo_root: Path | None = None) -> None:
        self.repo_root = (
            Path(repo_root).resolve() if repo_root is not None else Path(__file__).resolve().parents[2]
        )
        self._contract = AdapterContract.from_yaml_file(_ADAPTER_DIR / "adapter.yaml")
        self._capabilities = _load_capabilities_yaml(_ADAPTER_DIR / "capabilities.yaml")

    @property
    def contract(self) -> AdapterContract:
        return self._contract

    @property
    def capabilities(self) -> tuple[CapabilitySpec, ...]:
        return self._capabilities

    def verify_upstream(self) -> AdapterValidationResult:
        """Verify pinned commits, clean worktrees, build script, and embedded NFP v0.5.1 manifest."""
        failures: list[str] = []
        details: dict[str, Any] = {}

        manager = UpstreamManager(self.repo_root)

        fen_res = manager.verify_upstream(FENESTRA_UPSTREAM_ID, check_worktree=True)
        details["fenestra_z8"] = fen_res.to_dict()
        if not fen_res.passed:
            failures.append(f"fenestra_z8: {fen_res.reason}")
        elif fen_res.actual_commit != FENESTRA_PINNED_COMMIT:
            failures.append(
                f"fenestra_z8 commit {fen_res.actual_commit} != pinned {FENESTRA_PINNED_COMMIT}"
            )

        qemu_res = manager.verify_upstream(QEMU_YCX81_UPSTREAM_ID, check_worktree=True)
        details["z8_qemu_ycx81"] = qemu_res.to_dict()
        if not qemu_res.passed:
            failures.append(f"z8_qemu_ycx81: {qemu_res.reason}")
        elif qemu_res.actual_commit != QEMU_YCX81_PINNED_COMMIT:
            failures.append(
                f"z8_qemu_ycx81 commit {qemu_res.actual_commit} != pinned {QEMU_YCX81_PINNED_COMMIT}"
            )

        fenestra_dir = self.repo_root / "refs" / "fenestra-z8"
        build_script = fenestra_dir / BUILD_SCRIPT_REL
        if not build_script.is_file():
            failures.append(f"missing fenestra build script: {build_script}")
        details["build_script"] = str(build_script)

        manifest_path = fenestra_dir / NFP_BUNDLE_MANIFEST_REL
        details["nfp_bundle_manifest"] = str(manifest_path)
        if not manifest_path.is_file():
            failures.append(f"missing embedded NFP manifest: {manifest_path}")
        else:
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                schema = manifest.get("schema")
                upstream = manifest.get("upstream") or {}
                target_tag = upstream.get("target_tag")
                target_commit = str(upstream.get("target_commit", "")).lower()
                features = tuple(str(f) for f in (upstream.get("features") or ()))
                details["nfp_bundle"] = {
                    "schema": schema,
                    "target_tag": target_tag,
                    "target_commit": target_commit,
                    "features": list(features),
                    "manifest_sha256": sha256_file(manifest_path),
                }
                if schema != NFP_BUNDLE_SCHEMA:
                    failures.append(
                        f"embedded NFP manifest schema {schema!r} != expected {NFP_BUNDLE_SCHEMA!r}"
                    )
                if target_tag != "v0.5.1":
                    failures.append(
                        f"embedded NFP manifest target_tag {target_tag!r} != expected 'v0.5.1'"
                    )
                if target_commit != EMBEDDED_NFP_PINNED_COMMIT:
                    failures.append(
                        f"embedded NFP manifest target_commit {target_commit!r} != "
                        f"pinned {EMBEDDED_NFP_PINNED_COMMIT!r}"
                    )
                if features != EXPECTED_NFP_FEATURES:
                    failures.append(
                        f"embedded NFP manifest features {list(features)} != "
                        f"expected {list(EXPECTED_NFP_FEATURES)}"
                    )
            except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                failures.append(f"failed to parse embedded NFP manifest {manifest_path}: {exc}")

        passed = len(failures) == 0
        message = (
            "fenestra_z8 r32, z8_qemu_ycx81, and embedded NFP v0.5.1 bundle verified"
            if passed
            else "; ".join(failures)
        )
        return AdapterValidationResult(
            check_id="fenestra_z8.upstream_integrity",
            status=EvidenceStatus.VERIFIED if passed else EvidenceStatus.INVALID,
            passed=passed,
            message=message,
            details=details,
        )

    def _resolve_stock_inputs(
        self, context: AdapterExecutionContext, repo_root: Path
    ) -> tuple[Path, bytes]:
        stock_pkg_path = (
            Path(context.stock_package_path).resolve()
            if context.stock_package_path is not None
            else (repo_root / "z8-qemu" / ".local" / "firmware" / "Z_8_0311.bin").resolve()
        )
        if not stock_pkg_path.is_file():
            raise AdapterError(f"stock package not found: {stock_pkg_path}")

        pkg_size = stock_pkg_path.stat().st_size
        if pkg_size != STOCK_PACKAGE_SIZE:
            raise AdapterError(
                f"stock package size mismatch for {stock_pkg_path}: "
                f"{pkg_size} != expected {STOCK_PACKAGE_SIZE}"
            )
        pkg_sha = sha256_file(stock_pkg_path)
        if pkg_sha != STOCK_PACKAGE_SHA256:
            raise AdapterError(
                f"stock package SHA-256 mismatch for {stock_pkg_path}: "
                f"{pkg_sha} != expected {STOCK_PACKAGE_SHA256}"
            )

        if context.stock_main is not None:
            stock_main = bytes(context.stock_main)
            if len(stock_main) != STOCK_MAIN_SIZE:
                raise AdapterError(
                    f"stock MAIN size mismatch: {len(stock_main)} != expected {STOCK_MAIN_SIZE}"
                )
            main_sha = sha256_bytes(stock_main)
            if main_sha != STOCK_MAIN_SHA256:
                raise AdapterError(
                    f"stock MAIN SHA-256 mismatch: {main_sha} != expected {STOCK_MAIN_SHA256}"
                )
            return stock_pkg_path, stock_main

        try:
            provider = NikonFwKeyToolProvider(repo_root)
            stock_main, _artifact = provider.extract_stock_main(
                stock_pkg_path,
                expected_stock_pkg_sha256=STOCK_PACKAGE_SHA256,
                expected_stock_main_sha256=STOCK_MAIN_SHA256,
            )
        except Exception as exc:
            raise AdapterError(f"failed to extract/verify stock MAIN: {exc}") from exc

        return stock_pkg_path, stock_main

    def _try_verified_cache(
        self, context: AdapterExecutionContext, repo_root: Path
    ) -> tuple[bytes, Path, Path, str, str, int] | None:
        if not context.allow_cached_intermediate:
            return None

        explicit_cache = context.options.get("cache_dir")
        if explicit_cache is not None:
            candidates = (Path(explicit_cache).resolve(),)
        else:
            candidates = (
                (repo_root / "build" / "base-r32").resolve(),
                (repo_root / "build" / "artifacts" / "fenestra-r32").resolve(),
            )

        for cand in candidates:
            if not cand.exists():
                continue
            if not cand.is_dir():
                raise AdapterError(f"fenestra cache path is not a directory: {cand}")
            main_path = cand / BASE_MAIN_FILENAME
            pkg_path = cand / BASE_PACKAGE_FILENAME
            main_bytes, main_sha, pkg_sha, build_id = _verify_base_outputs(
                main_path, pkg_path, label="cached fenestra base"
            )
            return main_bytes, main_path, pkg_path, main_sha, pkg_sha, build_id

        return None

    def _resolve_live_font(self, context: AdapterExecutionContext) -> Path:
        if context.options.get("font") is not None:
            return Path(str(context.options["font"]))
        env_font = os.environ.get("Z8AIO_BASE_FONT")
        if env_font:
            return Path(env_font)
        return DEFAULT_FONT_PATH

    def _run_live_build(
        self,
        context: AdapterExecutionContext,
        repo_root: Path,
        stock_pkg_path: Path,
    ) -> tuple[bytes, Path, Path, str, str, int, Path, Path]:
        core_clang = (
            Path(str(context.options["core_clang"]))
            if context.options.get("core_clang") is not None
            else (
                repo_root
                / "tools"
                / "llvm-18.1.8-noble"
                / "usr"
                / "lib"
                / "llvm-18"
                / "bin"
                / "clang-18"
            )
        )
        live_clang = (
            Path(str(context.options["live_clang"]))
            if context.options.get("live_clang") is not None
            else (
                repo_root
                / "tools"
                / "llvm-21.1.8-ubuntu"
                / "usr"
                / "lib"
                / "llvm-21"
                / "bin"
                / "clang-21"
            )
        )
        font_path = self._resolve_live_font(context)
        fenestra_dir = (repo_root / "refs" / "fenestra-z8").resolve()
        qemu_root = (repo_root / "refs" / "z8-qemu-ycx81").resolve()
        build_script = fenestra_dir / BUILD_SCRIPT_REL

        for req_path, label in (
            (core_clang, "core clang-18"),
            (live_clang, "live clang-21"),
            (font_path, "base build font"),
            (build_script, "fenestra build script"),
        ):
            if not req_path.is_file():
                raise AdapterError(
                    f"missing required {label} for reproducible fenestra_z8 build: {req_path}"
                )
        if not qemu_root.is_dir():
            raise AdapterError(
                f"missing required z8_qemu_ycx81 companion repo: {qemu_root}"
            )

        work_dir = Path(context.work_dir).resolve()
        refs_root = (repo_root / "refs").resolve()
        if work_dir.is_relative_to(refs_root):
            raise AdapterError(f"work_dir must never reside inside refs/: {work_dir}")

        out_dir = (work_dir / "fenestra-r32").resolve()
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        log_path = out_dir / "build.log"

        cmd = [
            sys.executable,
            "-B",
            BUILD_SCRIPT_REL,
            "--variant",
            "nofenestra",
            "--stock",
            str(stock_pkg_path.resolve()),
            "--qemu-root",
            str(qemu_root),
            "--output-dir",
            str(out_dir),
            "--core-clang",
            str(core_clang.resolve()),
            "--live-clang",
            str(live_clang.resolve()),
            "--llvm-bin",
            str(live_clang.resolve().parent),
            "--font",
            str(font_path.resolve()),
        ]
        proc = run_isolated_tool(
            cmd,
            repo_root=repo_root,
            cwd=fenestra_dir,
            work_dir=work_dir,
            check=False,
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            proc.stdout + "\n=== STDERR ===\n" + proc.stderr,
            encoding="utf-8",
            errors="replace",
        )

        for submodule_dir in (fenestra_dir, qemu_root):
            try:
                assert_dir_unpolluted(submodule_dir)
            except AssertionError as exc:
                raise AdapterError(f"upstream submodule polluted during build: {exc}") from exc

        if proc.returncode != 0:
            raise AdapterError(
                f"fenestra from-stock build failed (exit {proc.returncode}); see {log_path}"
            )

        main_path = out_dir / BASE_MAIN_FILENAME
        pkg_path = out_dir / BASE_PACKAGE_FILENAME
        main_bytes, main_sha, pkg_sha, build_id = _verify_base_outputs(
            main_path, pkg_path, label="reproduced fenestra base"
        )
        return main_bytes, main_path, pkg_path, main_sha, pkg_sha, build_id, log_path, font_path

    def execute(self, context: AdapterExecutionContext) -> AdapterOutput:
        """Verify stock inputs, load verified cache or run isolated build, and emit output."""
        repo_root = Path(context.repo_root).resolve()
        stock_pkg_path, stock_main = self._resolve_stock_inputs(context, repo_root)

        cached = self._try_verified_cache(context, repo_root)
        log_path: Path | None = None
        font_path: Path | None = None
        if cached is not None:
            base_main, main_path, pkg_path, main_sha, pkg_sha, build_id = cached
            cache_hit = True
        else:
            (
                base_main,
                main_path,
                pkg_path,
                main_sha,
                pkg_sha,
                build_id,
                log_path,
                font_path,
            ) = self._run_live_build(context, repo_root, stock_pkg_path)
            cache_hit = False

        base_intervals, raw_span_count, total_diff_bytes = _coalesce_base_intervals(
            stock_main, base_main, owner="fenestra"
        )

        asset_hashes: dict[str, str] = {
            BASE_PACKAGE_FILENAME: pkg_sha,
        }
        manifest_path = repo_root / "refs" / "fenestra-z8" / NFP_BUNDLE_MANIFEST_REL
        if manifest_path.is_file():
            asset_hashes["nfp_v050_manifest"] = sha256_file(manifest_path)
        if font_path is not None and font_path.is_file():
            asset_hashes["msyh.ttc"] = sha256_file(font_path)

        included_modifications = (
            f"fenestra.r32.diff_summary:{len(base_intervals)}_intervals:{total_diff_bytes}_bytes",
            *NOTABLE_BASE_MODIFICATIONS,
        )

        artifact_id = deterministic_id(
            "artifact",
            {
                "role": ArtifactRole.INTERMEDIATE_MAIN.value,
                "profile_id": BASE_PROFILE_ID,
                "stage_id": "fenestra_z8",
                "sha256": main_sha,
                "size": len(base_main),
            },
        )
        artifact_record = IntermediateArtifactRecord(
            artifact_id=artifact_id,
            role=ArtifactRole.INTERMEDIATE_MAIN,
            profile_id=BASE_PROFILE_ID,
            path=main_path.resolve(),
            sha256=main_sha,
            size=len(base_main),
            input_sha256s={
                "stock_package": STOCK_PACKAGE_SHA256,
                "stock_main": STOCK_MAIN_SHA256,
            },
            upstream_id=FENESTRA_UPSTREAM_ID,
            upstream_revision=FENESTRA_PINNED_COMMIT,
            asset_hashes=asset_hashes,
            toolchain_versions=UpstreamManager.toolchain_snapshot(repo_root),
            build_parameters={
                "variant": "nofenestra",
                "runtime_identity": "04.17.p0",
                "build_id": f"{build_id:#010x}",
                "source": "verified_cache" if cache_hit else "isolated_live_build",
                "coalesce_gap_bytes": INTERVAL_COALESCE_GAP,
            },
            included_modifications=included_modifications,
            provided_capabilities=self._contract.provides_capabilities,
            embedded_capabilities=EMBEDDED_NFP_CAPABILITIES,
            stage_id="fenestra_z8",
            verification_status=EvidenceStatus.VERIFIED,
        )

        now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        validations = (
            AdapterValidationResult(
                check_id="fenestra_z8.stock_inputs",
                status=EvidenceStatus.VERIFIED,
                passed=True,
                message="verified stock Z_8_0311.bin and stock MAIN SHA-256",
                details={
                    "stock_package_path": str(stock_pkg_path),
                    "stock_package_sha256": STOCK_PACKAGE_SHA256,
                    "stock_main_sha256": STOCK_MAIN_SHA256,
                },
            ),
            AdapterValidationResult(
                check_id="fenestra_z8.base_artifact_integrity",
                status=EvidenceStatus.VERIFIED,
                passed=True,
                message=(
                    f"verified fenestra r32 base ({'cache hit' if cache_hit else 'live build'}): "
                    f"main={main_sha[:12]}..., pkg={pkg_sha[:12]}..., build_id={build_id:#010x}"
                ),
                details={
                    "cache_hit": cache_hit,
                    "main_path": str(main_path),
                    "main_sha256": main_sha,
                    "main_size": len(base_main),
                    "package_path": str(pkg_path),
                    "package_sha256": pkg_sha,
                    "build_id": f"{build_id:#010x}",
                    "base_interval_count": len(base_intervals),
                },
            ),
        )

        evidence = (
            EvidenceRecord(
                evidence_id="ev.fenestra_z8.r32.base_artifact",
                profile_id=BASE_PROFILE_ID,
                conclusion=(
                    f"Verified fenestra-z8 V71.7-r32 No-Fenestra Pure EL1 intermediate MAIN "
                    f"(Build ID {build_id:#010x}, {len(base_intervals)} coalesced base intervals, "
                    f"4 embedded NFP v0.5.1 capabilities)"
                ),
                status=EvidenceStatus.VERIFIED,
                scope=VerificationScope.OFFLINE_BUILD,
                image_sha256=main_sha,
                tool_version=self._contract.version,
                timestamp=now_iso,
                source="adapters.fenestra_z8.FenestraZ8Adapter",
                references=(
                    "refs/fenestra-z8/research/z8-live/from-stock-v71r7/build.py",
                    "refs/fenestra-z8/research/z8-live/from-stock-v71r7/assets/nfp_v050/manifest.json",
                    "docs/analysis/nfp-parity-r32.md",
                ),
            ),
        )

        return AdapterOutput(
            adapter_id=self._contract.adapter_id,
            adapter_version=self._contract.version,
            upstream_id=self._contract.upstream_id,
            upstream_revision=self._contract.upstream_revision,
            modifications=(),
            capabilities=self._capabilities,
            embedded_capabilities=EMBEDDED_NFP_CAPABILITIES,
            intermediate_artifact=artifact_record,
            intermediate_bytes=base_main,
            base_intervals=base_intervals,
            validation_results=validations,
            evidence=evidence,
            metadata={
                "cache_hit": cache_hit,
                "main_path": str(main_path.resolve()),
                "main_sha256": main_sha,
                "package_path": str(pkg_path.resolve()),
                "package_sha256": pkg_sha,
                "build_id": f"{build_id:#010x}",
                "raw_diff_span_count": raw_span_count,
                "coalesced_interval_count": len(base_intervals),
                "total_diff_bytes": total_diff_bytes,
                "build_log": str(log_path) if log_path is not None else None,
            },
        )
