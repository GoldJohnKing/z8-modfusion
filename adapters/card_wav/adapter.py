"""Build Upstream Adapter for `refs/z8-card-wav` (v0.1.1)."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from adapters.common.diff_extract import RawDiffSpan, diff_bytes
from adapters.common.isolation import assert_dir_unpolluted, run_isolated_tool
from adapters.providers.envelope import EnvelopeProvider
from framework.adapter.base import AdapterError, AdapterExecutionContext, AdapterOutput
from framework.adapter.contract import AdapterContract, AdapterValidationResult
from framework.artifact.store import ArtifactRole, IntermediateArtifactRecord
from framework.capability.models import CapabilitySpec
from framework.capability.registry import CapabilityRegistry
from framework.core.artifacts import (
    AddressSpace,
    EvidenceRecord,
    EvidenceStatus,
    ModificationSourceType,
    VerificationScope,
)
from framework.core.ids import deterministic_id, sha256_bytes, sha256_file
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import (
    ByteWrite,
    Hook,
    InstructionPatch,
    ResourceAppend,
    StructureFieldModification,
)
from framework.upstream.manager import UpstreamManager

VA_BASE = 0x40160000
MAIN_LEN = 81_807_709
BSS_VA = 0x401680E8
BSS_OFF = BSS_VA - VA_BASE
BSS_SIZE = 8
BSS_EXPECTED_DELTA = 8192
UNIT_VA = 0x44F6C000

CLASS_TABLE_VA = 0x4320A3CC
CLASS_TABLE_LEN = 0xC40

OUTPUT_PACKAGE_NAME = "Z_8_0423.bin"
OUTPUT_EG_NAME = "eg2070_0423w0.bi"
EXPECTED_OUTPUT_PACKAGE_SIZE = 99_099_685
EXPECTED_OUTPUT_PACKAGE_SHA256 = (
    "ac82342b4fc8762cba87e7343f089c5c8c1073fc4f1ed501ddefb76b26bb7d99"
)

UPSTREAM_ID = "z8_card_wav"
UPSTREAM_REVISION = "2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6"
UPSTREAM_REPOSITORY = "https://github.com/PIPA12344/z8-card-wav.git"
FEATURE_ID = "card_wav.custom_shutter_sound"
STOCK_PROFILE_ID = "nikon-z8-c3.11-stock"

_REQUIRED_LLVM_TOOLS: tuple[str, ...] = (
    "clang",
    "ld.lld",
    "llvm-nm",
    "llvm-objcopy",
    "llvm-objdump",
)

# 0x40E314A4 is assertion-only in upstream builder.py (not written), so 10 hook VAs total.
KNOWN_HOOK_VAS: tuple[int, ...] = (
    0x40E3133C,
    0x40D23C4C,
    0x40F9C5CC,
    0x40F9CDA0,
    0x40F9CC64,
    0x40F9CFA4,
    0x40F9D00C,
    0x40E35420,
    0x40E35590,
    0x4032E130,
)

_HOOK_META_BY_VA: dict[int, tuple[str, str, str, str | None]] = {
    0x4032E130: ("nikon.text.resolver", "CHAIN", "cardwav_text_resolver", "nikon.text.resolver"),
    0x40D23C4C: ("cardwav.hook.pcm", "PRE", "cardwav_pcm_adapter", None),
    0x40E3133C: ("cardwav.hook.api", "PRE", "cardwav_api_adapter", None),
    0x40E35420: ("cardwav.hook.retire_a", "PRE", "cardwav_retire_a", None),
    0x40E35590: ("cardwav.hook.retire_b", "PRE", "cardwav_retire_b", None),
    0x40F9C5CC: ("cardwav.hook.flags", "PRE", "cardwav_flags_adapter", None),
    0x40F9CC64: ("cardwav.hook.fast_timer", "PRE", "cardwav_fast_timer_adapter", None),
    0x40F9CDA0: ("cardwav.hook.terminal", "PRE", "cardwav_terminal_adapter", None),
    0x40F9CFA4: ("cardwav.hook.composite", "PRE", "cardwav_composite_adapter", None),
    0x40F9D00C: (
        "nikon.capture.frame_stop",
        "PRE",
        "cardwav_cxx_stop",
        "nikon.capture.frame_stop",
    ),
}

# Known non-hook AArch64 instruction patch VAs (aligned 4-byte instruction sites).
_INSTRUCTION_PATCH_META_BY_VA: dict[int, tuple[str, str]] = {
    0x403EE460: ("label_classifier_movz", "Extended label classifier pointer movz"),
    0x403EE464: ("label_classifier_movk", "Extended label classifier pointer movk"),
    0x405A5618: ("outer_type_text_bl", "Outer Camera sounds Type text bl -> CUS handler"),
}

_IDENTITY_RANGES: tuple[tuple[int, int, str, str], ...] = (
    (0xEB29FC, 0xEB2A08, "identity.public_version", "cardwav:identity:public_version"),
    (0x14EAA90, 0x14EAA99, "identity.runtime", "cardwav:identity:runtime"),
    (0x4E04954, 0x4E0495D, "identity.trailer", "cardwav:identity:trailer"),
)


@dataclass(frozen=True)
class CardWavHarvestData:
    """Structured Card-WAV harvest consumed by Integration Composers (`text_resolver_chain`, `liveguard`, `cwburst`)."""

    in_main: tuple[RawDiffSpan, ...]
    appended: tuple[RawDiffSpan, ...]
    bss_site: RawDiffSpan
    class_table_copy_offset: int
    appended_pad: int
    manifest: dict[str, Any]
    output_package: Path
    output_package_sha256: str
    output_package_size: int
    grown_main: bytes = field(repr=False)
    grown_main_sha256: str = ""
    reused_cache: bool = False

    def __post_init__(self) -> None:
        raw = bytes(self.grown_main)
        object.__setattr__(self, "grown_main", raw)
        if not self.grown_main_sha256:
            object.__setattr__(self, "grown_main_sha256", sha256_bytes(raw))


class CardWavAdapter:
    """Build Upstream Adapter invoking immutable `refs/z8-card-wav` in isolation."""

    def __init__(self, repo_root: Path | None = None) -> None:
        adapter_dir = Path(__file__).resolve().parent
        self.repo_root = (
            Path(repo_root).resolve() if repo_root is not None else adapter_dir.parents[1]
        )
        self._contract = AdapterContract.from_yaml_file(adapter_dir / "adapter.yaml")
        self._capabilities: tuple[CapabilitySpec, ...] = tuple(
            CapabilityRegistry.from_yaml(adapter_dir / "capabilities.yaml").all_capabilities()
        )
        self.cardwav_dir = self.repo_root / "refs" / "z8-card-wav"
        self.llvm_bin = self.repo_root / "tools" / "llvm-19.1.7" / "bin"
        self._manager = UpstreamManager(self.repo_root)

    @property
    def contract(self) -> AdapterContract:
        return self._contract

    @property
    def capabilities(self) -> tuple[CapabilitySpec, ...]:
        return self._capabilities

    def verify_upstream(self) -> AdapterValidationResult:
        """Verify pinned commit, clean worktree, and pinned `llvm-19.1.7` toolchain."""
        failures: list[str] = []
        details: dict[str, Any] = {
            "upstream_id": UPSTREAM_ID,
            "expected_commit": self._contract.upstream_revision,
            "cardwav_dir": str(self.cardwav_dir),
            "llvm_bin": str(self.llvm_bin),
        }

        up_check = self._manager.verify_upstream(UPSTREAM_ID, check_worktree=True)
        details["actual_commit"] = up_check.actual_commit
        details["worktree_clean"] = up_check.worktree_clean
        if not up_check.passed:
            failures.append(up_check.reason)
        if up_check.actual_commit != self._contract.upstream_revision:
            failures.append(
                f"commit {up_check.actual_commit} != contract {self._contract.upstream_revision}"
            )

        tool_status: dict[str, bool] = {}
        for tool_name in _REQUIRED_LLVM_TOOLS:
            tpath = self.llvm_bin / tool_name
            exists = tpath.is_file()
            tool_status[tool_name] = exists
            if not exists:
                failures.append(f"missing llvm-19.1.7 tool: {tpath}")
        details["llvm_tools"] = tool_status

        passed = len(failures) == 0
        details["failures"] = failures
        return AdapterValidationResult(
            check_id="card_wav.upstream_integrity",
            status=EvidenceStatus.VERIFIED if passed else EvidenceStatus.INVALID,
            passed=passed,
            message=(
                f"z8-card-wav@{self._contract.upstream_revision[:12]} verified "
                "(clean worktree + llvm-19.1.7 toolchain ok)"
                if passed
                else "; ".join(failures)
            ),
            details=details,
        )

    @staticmethod
    def _parse_sha256sums(sums_path: Path, expected_filename: str) -> str:
        for line in sums_path.read_text(encoding="utf-8").splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1].lstrip("*") == expected_filename:
                return parts[0].lower()
        raise AdapterError(f"{expected_filename} not listed in {sums_path}")

    def _try_reuse_output(
        self, out_dir: Path, stock_pkg_sha: str
    ) -> tuple[Path, dict[str, Any], str] | None:
        pkg_path = out_dir / OUTPUT_PACKAGE_NAME
        sums_path = out_dir / "SHA256SUMS.txt"
        manifest_path = out_dir / "manifest.json"
        if not (pkg_path.is_file() and sums_path.is_file() and manifest_path.is_file()):
            return None
        try:
            expected_sha = self._parse_sha256sums(sums_path, OUTPUT_PACKAGE_NAME)
            actual_sha = sha256_file(pkg_path)
            if actual_sha != expected_sha:
                return None
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if str(manifest.get("output_sha256", "")).lower() != actual_sha:
                return None
            if str(manifest.get("input_sha256", "")).lower() != stock_pkg_sha.lower():
                return None
            if int(manifest.get("output_bytes", -1)) != pkg_path.stat().st_size:
                return None
            return pkg_path, manifest, actual_sha
        except (OSError, ValueError, KeyError, AdapterError, json.JSONDecodeError):
            return None

    def _ensure_upstream_build(
        self,
        stock_pkg: Path,
        stock_pkg_sha: str,
        out_dir: Path,
        *,
        allow_cached: bool,
    ) -> tuple[Path, dict[str, Any], str, bool]:
        refs_root = (self.repo_root / "refs").resolve()
        resolved_out = out_dir.resolve()
        if resolved_out.is_relative_to(refs_root):
            raise AdapterError(
                f"card_wav output directory {resolved_out} must never reside inside {refs_root}"
            )
        if out_dir.is_symlink():
            raise AdapterError(f"card_wav output directory must not be a symlink: {out_dir}")

        if allow_cached:
            cached = self._try_reuse_output(resolved_out, stock_pkg_sha)
            if cached is not None:
                pkg_path, manifest, pkg_sha = cached
                return pkg_path, manifest, pkg_sha, True

        if resolved_out.exists():
            shutil.rmtree(resolved_out)

        cmd = [
            sys.executable,
            "-B",
            "-m",
            "z8cardwav",
            "build",
            str(stock_pkg.resolve()),
            str(resolved_out),
            "--llvm-bin",
            str(self.llvm_bin.resolve()),
        ]
        try:
            run_isolated_tool(
                cmd,
                repo_root=self.repo_root,
                cwd=self.cardwav_dir,
                work_dir=resolved_out.parent,
                check=True,
            )
        except subprocess.CalledProcessError as exc:
            raise AdapterError(
                f"z8cardwav build failed (exit {exc.returncode})\n"
                f"stdout:\n{(exc.output or '')[-2000:]}\n"
                f"stderr:\n{(exc.stderr or '')[-2000:]}"
            ) from exc
        finally:
            assert_dir_unpolluted(self.cardwav_dir)

        pkg_path = resolved_out / OUTPUT_PACKAGE_NAME
        sums_path = resolved_out / "SHA256SUMS.txt"
        manifest_path = resolved_out / "manifest.json"
        if not pkg_path.is_file():
            raise AdapterError(f"z8cardwav build did not produce {pkg_path}")
        if not sums_path.is_file() or not manifest_path.is_file():
            raise AdapterError(f"z8cardwav build missing SHA256SUMS.txt or manifest.json in {resolved_out}")

        expected_sha = self._parse_sha256sums(sums_path, OUTPUT_PACKAGE_NAME)
        actual_sha = sha256_file(pkg_path)
        if actual_sha != expected_sha:
            raise AdapterError(
                f"{OUTPUT_PACKAGE_NAME} sha256 {actual_sha} != SHA256SUMS.txt {expected_sha}"
            )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if str(manifest.get("output_sha256", "")).lower() != actual_sha:
            raise AdapterError(
                f"{OUTPUT_PACKAGE_NAME} sha256 {actual_sha} != manifest.json {manifest.get('output_sha256')}"
            )
        return pkg_path, manifest, actual_sha, False

    def _provenance(self, asset_hashes: dict[str, str], notes: str) -> Provenance:
        return Provenance(
            source_project="z8-card-wav",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            upstream_id=UPSTREAM_ID,
            source_revision=self._contract.upstream_revision,
            adapter_version=self._contract.version,
            asset_hashes=asset_hashes,
            license="GPL-3.0-only",
            analysis_references=("upstreams/manifests/z8_card_wav.yaml",),
            notes=notes,
            source_repository=UPSTREAM_REPOSITORY,
        )

    @staticmethod
    def _find_class_table_copy_offset(appended_tables: RawDiffSpan, stock_main: bytes) -> int:
        table_off = CLASS_TABLE_VA - VA_BASE
        orig_table = stock_main[table_off : table_off + CLASS_TABLE_LEN]
        rel = appended_tables.new.find(orig_table)
        if rel < 0:
            raise AdapterError(
                "card-wav appended-tables does not contain the copied 0x4320A3CC label class table"
            )
        return appended_tables.offset + rel

    @staticmethod
    def _classify_identity(offset: int, end: int) -> tuple[str | None, str | None, int]:
        for lo, hi, sym_id, tag in _IDENTITY_RANGES:
            if offset < hi and end > lo:
                return sym_id, tag, offset - lo
        return None, None, 0

    def _build_modifications(
        self,
        stock_main: bytes,
        grown_main: bytes,
        harvest: CardWavHarvestData,
    ) -> tuple[Modification, ...]:
        mods: list[Modification] = []
        asset_hashes = {
            OUTPUT_PACKAGE_NAME: harvest.output_package_sha256,
            OUTPUT_EG_NAME: str(harvest.manifest.get("module_sha256", "")),
        }

        # Track 4-byte aligned instruction sites already emitted to avoid double-emission.
        emitted_insn_vas: set[int] = set()
        emitted_bss = False

        # Emit BSS StructureFieldModification (full 8-byte field at 0x401680E8, delta +8192).
        bss_old = harvest.bss_site.old
        bss_new = harvest.bss_site.new
        old_bss_int = struct.unpack("<Q", bss_old)[0]
        new_bss_int = struct.unpack("<Q", bss_new)[0]
        bss_delta = new_bss_int - old_bss_int
        if bss_delta != BSS_EXPECTED_DELTA:
            raise AdapterError(
                f"card-wav BSS size delta {bss_delta} != expected {BSS_EXPECTED_DELTA} at {BSS_VA:#x}"
            )
        bss_pre_sha = sha256_bytes(bss_old)
        bss_target = TargetSpec.from_file_offset(
            BSS_OFF,
            BSS_SIZE,
            expected_preimage_hex=bss_old.hex(),
            expected_preimage_sha256=bss_pre_sha,
            symbol_id="boot.bss_size_field",
            expected_profile=STOCK_PROFILE_ID,
        )
        bss_resolved = ResolvedTarget(
            symbol_id="boot.bss_size_field",
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=BSS_OFF,
            size=BSS_SIZE,
            locator_method=LocatorMethod.EXACT_ADDRESS.value,
            confidence=1.0,
            preimage_sha256=bss_pre_sha,
            profile_id=STOCK_PROFILE_ID,
        )
        mods.append(
            Modification(
                modification_id="card_wav.bss.size_field",
                feature_id=FEATURE_ID,
                target=bss_target,
                operation=StructureFieldModification(
                    structure_id="boot.bss_size_field",
                    field_name="bss_size",
                    entry_index=0,
                    transform_action="add_delta",
                    old_hex=bss_old.hex(),
                    new_hex=bss_new.hex(),
                    delta=bss_delta,
                    expected_old_int=old_bss_int,
                ),
                source_type=ModificationSourceType.UPSTREAM_DERIVED,
                capability_ids=(FEATURE_ID,),
                provenance=self._provenance(
                    asset_hashes,
                    notes=f"Boot BSS size field +{bss_delta} bytes at {BSS_VA:#x}",
                ),
                priority=100,
                tag="cardwav:bss-size-field",
                resolved_target=bss_resolved,
            )
        )
        emitted_bss = True

        # Emit all remaining in_main spans as Hook / InstructionPatch / ByteWrite.
        for idx, span in enumerate(harvest.in_main):
            span_end = span.offset + len(span.new)
            va = VA_BASE + span.offset

            # Skip raw diff inside BSS field since full 8-byte StructureFieldModification covers it.
            if emitted_bss and span.offset < BSS_OFF + BSS_SIZE and span_end > BSS_OFF:
                continue

            # 10 KNOWN_HOOK_VAS -> Hook
            if va in _HOOK_META_BY_VA and len(span.new) == 4:
                hook_id, mode, handler_name, sym_id = _HOOK_META_BY_VA[va]
                pre_sha = sha256_bytes(span.old)
                target = TargetSpec.from_file_offset(
                    span.offset,
                    4,
                    expected_preimage_hex=span.old.hex(),
                    expected_preimage_sha256=pre_sha,
                    symbol_id=sym_id,
                    expected_profile=STOCK_PROFILE_ID,
                )
                resolved = ResolvedTarget(
                    symbol_id=sym_id,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=span.offset,
                    size=4,
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=pre_sha,
                    profile_id=STOCK_PROFILE_ID,
                )
                mods.append(
                    Modification(
                        modification_id=f"card_wav.hook.{va:#010x}",
                        feature_id=FEATURE_ID,
                        target=target,
                        operation=Hook(
                            hook_id=hook_id,
                            mode=mode,
                            handler_name=handler_name,
                            target_symbol=sym_id,
                            old_instruction_hex=span.old.hex(),
                            new_instruction_hex=span.new.hex(),
                            calling_convention="aapcs64",
                            preserve_original=True,
                            preserve_registers=True,
                            preserve_stack=True,
                            restore_control_flow=True,
                        ),
                        source_type=ModificationSourceType.UPSTREAM_DERIVED,
                        capability_ids=(FEATURE_ID,),
                        provenance=self._provenance(
                            asset_hashes,
                            notes=f"card-wav hook {handler_name} at {va:#x}",
                        ),
                        priority=110,
                        tag=f"cardwav:hook:{handler_name}",
                        resolved_target=resolved,
                    )
                )
                continue

            # Known 4-byte aligned instruction patches (expand partial byte diffs to full 4-byte word).
            aligned_off = span.offset & ~3
            aligned_va = VA_BASE + aligned_off
            if aligned_va in _INSTRUCTION_PATCH_META_BY_VA and span_end <= aligned_off + 4:
                if aligned_va in emitted_insn_vas:
                    continue
                emitted_insn_vas.add(aligned_va)
                short_name, note = _INSTRUCTION_PATCH_META_BY_VA[aligned_va]
                old_word = bytes(stock_main[aligned_off : aligned_off + 4])
                new_word = bytes(grown_main[aligned_off : aligned_off + 4])
                pre_sha = sha256_bytes(old_word)
                target = TargetSpec.from_file_offset(
                    aligned_off,
                    4,
                    expected_preimage_hex=old_word.hex(),
                    expected_preimage_sha256=pre_sha,
                    expected_profile=STOCK_PROFILE_ID,
                )
                resolved = ResolvedTarget(
                    symbol_id=None,
                    address_space=AddressSpace.FILE_OFFSET.value,
                    offset=aligned_off,
                    size=4,
                    locator_method=LocatorMethod.EXACT_ADDRESS.value,
                    confidence=1.0,
                    preimage_sha256=pre_sha,
                    profile_id=STOCK_PROFILE_ID,
                )
                mods.append(
                    Modification(
                        modification_id=f"card_wav.insn.{short_name}.{aligned_va:#010x}",
                        feature_id=FEATURE_ID,
                        target=target,
                        operation=InstructionPatch(
                            old_hex=old_word.hex(),
                            new_hex=new_word.hex(),
                            architecture="aarch64",
                            new_asm=note,
                        ),
                        source_type=ModificationSourceType.UPSTREAM_DERIVED,
                        capability_ids=(FEATURE_ID,),
                        provenance=self._provenance(asset_hashes, notes=note),
                        priority=120,
                        tag=f"cardwav:insn:{short_name}",
                        resolved_target=resolved,
                    )
                )
                continue

            # All other in_main diffs -> ByteWrite (with identity symbol tags where applicable).
            sym_id, ident_tag, sym_delta = self._classify_identity(span.offset, span_end)
            pre_sha = sha256_bytes(span.old)
            target = replace(
                TargetSpec.from_file_offset(
                    span.offset,
                    len(span.new),
                    expected_preimage_hex=span.old.hex(),
                    expected_preimage_sha256=pre_sha,
                    symbol_id=sym_id,
                    expected_profile=STOCK_PROFILE_ID,
                ),
                offset_delta=sym_delta,
            )
            resolved = ResolvedTarget(
                symbol_id=sym_id,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=span.offset,
                size=len(span.new),
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=pre_sha,
                profile_id=STOCK_PROFILE_ID,
            )
            mods.append(
                Modification(
                    modification_id=f"card_wav.in_main.{idx:02d}.{va:#010x}",
                    feature_id=FEATURE_ID,
                    target=target,
                    operation=ByteWrite(
                        old_hex=span.old.hex(),
                        new_hex=span.new.hex(),
                    ),
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=(FEATURE_ID,),
                    provenance=self._provenance(
                        asset_hashes,
                        notes=f"card-wav in-MAIN byte write at {va:#x} ({len(span.new)} B)",
                    ),
                    priority=130,
                    tag=ident_tag or f"cardwav:in_main:{va:#010x}",
                    resolved_target=resolved,
                )
            )

        # Appended ResourceAppend #1: appended-tables (with 0x4320A3CC class table copy)
        tables_span, unit_span = harvest.appended
        tables_target = TargetSpec.from_file_offset(
            tables_span.offset,
            len(tables_span.new),
            allow_append=True,
            symbol_id="card_wav.appended_tables",
            expected_profile=STOCK_PROFILE_ID,
        )
        tables_resolved = ResolvedTarget(
            symbol_id="card_wav.appended_tables",
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=tables_span.offset,
            size=len(tables_span.new),
            locator_method=LocatorMethod.EXACT_ADDRESS.value,
            confidence=1.0,
            preimage_sha256=sha256_bytes(b""),
            profile_id=STOCK_PROFILE_ID,
        )
        mods.append(
            Modification(
                modification_id="card_wav.appended.tables",
                feature_id=FEATURE_ID,
                target=tables_target,
                operation=ResourceAppend(
                    region_name="appended-tables",
                    resource_id="card_wav.appended-tables",
                    data_hex=tables_span.new.hex(),
                    expected_base_length=MAIN_LEN,
                    pad_alignment=4,
                    target_offset=tables_span.offset,
                ),
                source_type=ModificationSourceType.UPSTREAM_DERIVED,
                capability_ids=(FEATURE_ID,),
                provenance=self._provenance(
                    asset_hashes,
                    notes=(
                        f"card-wav appended-tables ({len(tables_span.new)} B at {tables_span.offset:#x}; "
                        f"class table copy at {harvest.class_table_copy_offset:#x})"
                    ),
                ),
                priority=140,
                tag="appended-tables",
                resolved_target=tables_resolved,
            )
        )

        # Appended ResourceAppend #2: appended-unit at VA 0x44F6C000
        unit_target = TargetSpec.from_file_offset(
            unit_span.offset,
            len(unit_span.new),
            allow_append=True,
            symbol_id="card_wav.appended_unit",
            expected_profile=STOCK_PROFILE_ID,
        )
        unit_resolved = ResolvedTarget(
            symbol_id="card_wav.appended_unit",
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=unit_span.offset,
            size=len(unit_span.new),
            locator_method=LocatorMethod.EXACT_ADDRESS.value,
            confidence=1.0,
            preimage_sha256=sha256_bytes(b""),
            profile_id=STOCK_PROFILE_ID,
        )
        mods.append(
            Modification(
                modification_id="card_wav.appended.unit",
                feature_id=FEATURE_ID,
                target=unit_target,
                operation=ResourceAppend(
                    region_name="appended-unit",
                    resource_id="card_wav.appended-unit",
                    data_hex=unit_span.new.hex(),
                    expected_base_length=unit_span.offset,
                    pad_alignment=16,
                    target_offset=unit_span.offset,
                ),
                source_type=ModificationSourceType.UPSTREAM_DERIVED,
                capability_ids=(FEATURE_ID,),
                provenance=self._provenance(
                    asset_hashes,
                    notes=(
                        f"card-wav appended-unit m2_api ({len(unit_span.new)} B at VA {UNIT_VA:#x})"
                    ),
                ),
                priority=150,
                tag="appended-unit",
                resolved_target=unit_resolved,
            )
        )

        return tuple(mods)

    def execute(self, context: AdapterExecutionContext) -> AdapterOutput:
        """Build or reuse verified upstream `z8-card-wav`, unpack grown MAIN, and emit AdapterOutput."""
        up_check = self.verify_upstream()
        if not up_check.passed:
            raise AdapterError(f"Card-WAV upstream verification failed: {up_check.message}")

        if context.stock_package_path is None:
            raise AdapterError("CardWavAdapter.execute requires context.stock_package_path")
        stock_pkg_path = Path(context.stock_package_path).resolve()
        if not stock_pkg_path.is_file():
            raise AdapterError(f"stock package not found: {stock_pkg_path}")

        stock_pkg_bytes = stock_pkg_path.read_bytes()
        stock_pkg_sha = sha256_bytes(stock_pkg_bytes)

        out_dir_opt = context.options.get("out_dir")
        out_dir = (
            Path(out_dir_opt).resolve()
            if out_dir_opt is not None
            else (Path(context.work_dir).resolve() / "cardwav-build")
        )

        pkg_path, manifest, pkg_sha, reused_cache = self._ensure_upstream_build(
            stock_pkg_path,
            stock_pkg_sha,
            out_dir,
            allow_cached=context.allow_cached_intermediate,
        )

        env_provider = EnvelopeProvider(self.repo_root)
        try:
            stock_main = (
                bytes(context.stock_main)
                if context.stock_main is not None
                else env_provider.unpack_stock_main(stock_pkg_bytes)
            )
            pkg_bytes = pkg_path.read_bytes()
            grown_main = env_provider.unpack_main(
                pkg_bytes,
                stock_pkg_bytes,
                module_name=OUTPUT_EG_NAME,
            )
        finally:
            assert_dir_unpolluted(self.cardwav_dir)

        if len(stock_main) != MAIN_LEN:
            raise AdapterError(f"stock_main length {len(stock_main)} != expected {MAIN_LEN}")
        if len(grown_main) <= MAIN_LEN:
            raise AdapterError(
                f"grown_main length {len(grown_main)} is not greater than stock MAIN {MAIN_LEN}"
            )

        in_main = tuple(
            diff_bytes(stock_main, grown_main[:MAIN_LEN], tag_prefix="cardwav")
        )

        # Verify all 10 KNOWN_HOOK_VAS are covered by in_main writes.
        covered_hook_vas: set[int] = set()
        for span in in_main:
            s_lo = span.offset
            s_hi = span.offset + len(span.new)
            for hook_va in KNOWN_HOOK_VAS:
                h_off = hook_va - VA_BASE
                if s_lo <= h_off and h_off + 4 <= s_hi:
                    covered_hook_vas.add(hook_va)
        missing_hooks = [hex(v) for v in KNOWN_HOOK_VAS if v not in covered_hook_vas]
        if missing_hooks:
            raise AdapterError(f"card-wav in_main missing known hook VAs: {missing_hooks}")

        # Verify BSS site is covered and build 8-byte BSS span.
        bss_hits = [
            s for s in in_main if s.offset < BSS_OFF + BSS_SIZE and s.offset + len(s.new) > BSS_OFF
        ]
        if not bss_hits:
            raise AdapterError(f"BSS site {BSS_VA:#x} not covered by any card-wav in_main write")
        bss_site = RawDiffSpan(
            offset=BSS_OFF,
            old=bytes(stock_main[BSS_OFF : BSS_OFF + BSS_SIZE]),
            new=bytes(grown_main[BSS_OFF : BSS_OFF + BSS_SIZE]),
            tag="bss-size-field",
        )

        # Split appended tail into appended-tables and appended-unit at VA 0x44F6C000.
        tail = grown_main[MAIN_LEN:]
        nz = next((i for i, b in enumerate(tail) if b != 0), None)
        if nz is None:
            raise AdapterError("card-wav appended tail is all zeros")
        unit_off = UNIT_VA - VA_BASE - MAIN_LEN
        if not (nz < unit_off < len(tail)):
            raise AdapterError(
                f"card-wav appended layout invalid: nz={nz}, unit_off={unit_off}, tail_len={len(tail)}"
            )
        appended_tables = RawDiffSpan(
            offset=MAIN_LEN + nz,
            old=b"",
            new=bytes(tail[nz:unit_off]),
            tag="appended-tables",
        )
        appended_unit = RawDiffSpan(
            offset=MAIN_LEN + unit_off,
            old=b"",
            new=bytes(tail[unit_off:]),
            tag="appended-unit",
        )
        class_table_copy_offset = self._find_class_table_copy_offset(
            appended_tables, stock_main
        )

        harvest = CardWavHarvestData(
            in_main=in_main,
            appended=(appended_tables, appended_unit),
            bss_site=bss_site,
            class_table_copy_offset=class_table_copy_offset,
            appended_pad=nz,
            manifest=manifest,
            output_package=pkg_path,
            output_package_sha256=pkg_sha,
            output_package_size=len(pkg_bytes),
            grown_main=grown_main,
            reused_cache=reused_cache,
        )

        modifications = self._build_modifications(stock_main, grown_main, harvest)

        artifact_id = deterministic_id(
            "artifact",
            {
                "role": ArtifactRole.INTERMEDIATE_PACKAGE.value,
                "profile_id": STOCK_PROFILE_ID,
                "stage_id": "adapter.card_wav",
                "sha256": pkg_sha,
                "size": len(pkg_bytes),
            },
        )
        intermediate_record = IntermediateArtifactRecord(
            artifact_id=artifact_id,
            role=ArtifactRole.INTERMEDIATE_PACKAGE,
            profile_id=STOCK_PROFILE_ID,
            path=pkg_path,
            sha256=pkg_sha,
            size=len(pkg_bytes),
            input_sha256s={
                "stock_package": stock_pkg_sha,
                "stock_main": sha256_bytes(stock_main),
            },
            upstream_id=UPSTREAM_ID,
            upstream_revision=self._contract.upstream_revision,
            asset_hashes={
                OUTPUT_EG_NAME: str(manifest.get("module_sha256", "")),
                "grown_main": harvest.grown_main_sha256,
            },
            toolchain_versions={
                "llvm-19.1.7": str(manifest.get("native", {}).get("compiler", "llvm-19.1.7")),
            },
            build_parameters={
                "output_package": OUTPUT_PACKAGE_NAME,
                "output_eg": OUTPUT_EG_NAME,
                "firmware_version": str(manifest.get("firmware_version", "04.23")),
                "tag": str(manifest.get("tag", "w0")),
                "reused_cache": reused_cache,
            },
            included_modifications=tuple(m.modification_id for m in modifications),
            provided_capabilities=(FEATURE_ID,),
            stage_id="adapter.card_wav",
            verification_status=EvidenceStatus.VERIFIED,
        )

        build_check = AdapterValidationResult(
            check_id="card_wav.build_and_harvest",
            status=EvidenceStatus.VERIFIED,
            passed=True,
            message=(
                f"{OUTPUT_PACKAGE_NAME} ({len(pkg_bytes)} B, sha256={pkg_sha[:12]}...) "
                f"unpacked and split into {len(in_main)} in_main spans + 2 appended regions "
                f"(reused_cache={reused_cache})"
            ),
            details={
                "output_package": str(pkg_path),
                "output_package_size": len(pkg_bytes),
                "output_package_sha256": pkg_sha,
                "grown_main_size": len(grown_main),
                "grown_main_sha256": harvest.grown_main_sha256,
                "in_main_spans": len(in_main),
                "known_hooks_covered": len(covered_hook_vas),
                "bss_delta": BSS_EXPECTED_DELTA,
                "class_table_copy_offset": hex(class_table_copy_offset),
                "appended_pad": nz,
                "appended_tables_bytes": len(appended_tables.new),
                "appended_unit_bytes": len(appended_unit.new),
                "reused_cache": reused_cache,
            },
        )

        ev = EvidenceRecord(
            evidence_id="ev.adapter.card_wav.v011.build",
            profile_id=STOCK_PROFILE_ID,
            conclusion=(
                f"Isolated z8-card-wav v0.1.1 build produced verified {OUTPUT_PACKAGE_NAME} "
                "with zero upstream worktree pollution"
            ),
            status=EvidenceStatus.PARTIALLY_VERIFIED,
            scope=VerificationScope.OFFLINE_BUILD,
            image_sha256=harvest.grown_main_sha256,
            source="adapters/card_wav/adapter.py",
            references=("upstreams/manifests/z8_card_wav.yaml",),
        )

        return AdapterOutput(
            adapter_id=self._contract.adapter_id,
            adapter_version=self._contract.version,
            upstream_id=self._contract.upstream_id,
            upstream_revision=self._contract.upstream_revision,
            modifications=modifications,
            capabilities=self._capabilities,
            intermediate_artifact=intermediate_record,
            intermediate_bytes=grown_main,
            validation_results=(up_check, build_check),
            evidence=(ev,),
            metadata={
                "card_wav_harvest": harvest,
                "class_table_copy_offset": class_table_copy_offset,
                "appended_pad": nz,
                "output_package_path": str(pkg_path),
                "output_package_sha256": pkg_sha,
                "output_package_size": len(pkg_bytes),
                "reused_cache": reused_cache,
            },
        )
