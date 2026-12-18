"""Binary Upstream Adapter for `refs/z8-single-point-subject-detection` (v36-lite)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from adapters.providers.envelope import EnvelopeProvider
from framework.adapter.base import AdapterError, AdapterExecutionContext, AdapterOutput
from framework.adapter.contract import AdapterContract, AdapterValidationResult
from framework.capability.models import CapabilitySpec
from framework.capability.registry import CapabilityRegistry
from framework.core.artifacts import (
    AddressSpace,
    EvidenceRecord,
    EvidenceStatus,
    ModificationSourceType,
    VerificationScope,
)
from framework.core.ids import sha256_bytes, sha256_file
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import (
    ByteWrite,
    CodeInjection,
    Hook,
    InstructionPatch,
)
from framework.upstream.manager import UpstreamManager

VA_BASE = 0x40160000
STOCK_MAIN_LEN = 81_807_709
STOCK_MAIN_SHA256 = "2b43a31c9de838f84b12416de4348a7004e65be07f853ec56ec2b10f3a8e3853"
SPAF_TARGET_SHA = "84c9b6f66dcd33dacfe89fe98ca61249df79e88c8d6b01cbdab727ac73df493f"

UPSTREAM_ID = "z8_single_point_subject_detection"
UPSTREAM_REVISION = "f1f6ac97fc7eff3b04bfbce72c23597a351f88f0"
UPSTREAM_REPOSITORY = "https://github.com/South-Bridge/z8-single-point-subject-detection.git"
FEATURE_ID = "spaf.single_point_subject_detection"
STOCK_PROFILE_ID = "nikon-z8-c3.11-stock"

CORE_FILE_OFF = 0x40000
CORE_VA = 0x401A0000
CORE_EXPECTED_BYTES = 1552

ARENA_FILE_OFF = 0x84000
ARENA_VA = 0x401E4000
ARENA_EXPECTED_BYTES = 7600

TEXT_RESOLVER_VA = 0x4032E130
MENU_PAGE_VA = 0x403DB694
MENU_NAVIGATE_VA = 0x403AF53C

REQUIRED_DATA_FILES: tuple[str, ...] = (
    "patches-lite.json",
    "af0447-spans-lite.json",
    "core-lite-hooks.json",
    "core_lite.bin",
    "arena_v35.bin",
)

CARRIER_PATCH_NAMES: tuple[str, ...] = (
    "carrier_photo_storage",
    "carrier_photo_aux",
    "carrier_video_storage",
    "carrier_video_aux",
)
IDENTITY_PATCH_NAMES: tuple[str, ...] = (
    "public_version",
    "identity_runtime",
    "identity_trailer",
)
DATA_PATCH_NAMES: frozenset[str] = frozenset(
    {
        "mask_literal_A",
        "mask_literal_B",
        "identity_runtime",
        "identity_trailer",
        *CARRIER_PATCH_NAMES,
    }
)

# Runtime AF mask word addresses in DS group 0x0A entry 0 bank 1 storage
# ([0xA03D49D04, 0xA03D49D24)); upstream documentation refers to them as mask gaps.
DS_GAPS: tuple[int, ...] = (0xA03D49D08, 0xA03D49D0C)

_SPAN_SYMBOL_BY_VA: dict[int, str] = {
    TEXT_RESOLVER_VA: "nikon.text.resolver",
    0x410129FC: "identity.public_version",
    0x4164AA90: "identity.runtime",
    0x44F64954: "identity.trailer",
    0x4327C6B8: "nikon.text.language35_dir",
}

_PATCH_SYMBOL_BY_NAME: dict[str, str] = {
    "public_version": "identity.public_version",
    "identity_runtime": "identity.runtime",
    "identity_trailer": "identity.trailer",
    "carrier_photo_storage": "settings.storage.entry_table",
    "carrier_photo_aux": "settings.storage.entry_table",
    "carrier_video_storage": "settings.storage.entry_table",
    "carrier_video_aux": "settings.storage.entry_table",
}

_HOOK_SYMBOL_BY_VA: dict[int, str] = {
    TEXT_RESOLVER_VA: "nikon.text.resolver",
    MENU_PAGE_VA: "nikon.menu.page_dispatch",
    MENU_NAVIGATE_VA: "nikon.menu.navigate",
}


@dataclass(frozen=True)
class SpafUnitData:
    """Relocatable binary unit harvested from SPAF v36-lite upstream data."""

    name: str
    file_offset: int
    va: int
    data: bytes = field(repr=False)
    sha256: str = ""

    def __post_init__(self) -> None:
        raw = bytes(self.data)
        object.__setattr__(self, "data", raw)
        digest = self.sha256 or sha256_bytes(raw)
        object.__setattr__(self, "sha256", digest)

    @property
    def size(self) -> int:
        return len(self.data)

    @property
    def start(self) -> int:
        return self.file_offset

    @property
    def end(self) -> int:
        return self.file_offset + len(self.data)


@dataclass(frozen=True)
class SpafSpanData:
    """Single harvested span entry from `af0447-spans-lite.json`."""

    index: int
    offset: int
    va: int
    old: bytes = field(repr=False)
    new: bytes = field(repr=False)
    purpose: str = ""
    tag: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "old", bytes(self.old))
        object.__setattr__(self, "new", bytes(self.new))
        if not self.tag:
            object.__setattr__(self, "tag", self.purpose or f"span_{self.index:02d}")

    @property
    def size(self) -> int:
        return len(self.new)

    @property
    def start(self) -> int:
        return self.offset

    @property
    def end(self) -> int:
        return self.offset + len(self.new)


@dataclass(frozen=True)
class SpafPatchData:
    """Single harvested patch entry from `patches-lite.json`."""

    name: str
    offset: int
    va: int
    old: bytes = field(repr=False)
    new: bytes = field(repr=False)
    note: str = ""
    is_carrier: bool = False
    is_identity: bool = False
    is_instruction: bool = False
    tag: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "old", bytes(self.old))
        object.__setattr__(self, "new", bytes(self.new))
        if not self.tag:
            object.__setattr__(self, "tag", self.name)

    @property
    def size(self) -> int:
        return len(self.new)

    @property
    def start(self) -> int:
        return self.offset

    @property
    def end(self) -> int:
        return self.offset + len(self.new)


@dataclass(frozen=True)
class SpafHookData:
    """Single harvested hook entry from `core-lite-hooks.json`."""

    index: int
    offset: int
    va: int
    old: bytes = field(repr=False)
    new: bytes = field(repr=False)
    symbol: str = ""
    hook_kind: str = ""
    is_text_resolver: bool = False
    is_passthrough: bool = False
    tag: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "old", bytes(self.old))
        object.__setattr__(self, "new", bytes(self.new))
        if not self.tag:
            object.__setattr__(self, "tag", self.symbol or hex(self.va))

    @property
    def size(self) -> int:
        return len(self.new)

    @property
    def start(self) -> int:
        return self.offset

    @property
    def end(self) -> int:
        return self.offset + len(self.new)


@dataclass(frozen=True)
class SpafHarvestData:
    """Structured harvest output consumed by Integration Composers without `z8aio` imports."""

    units: dict[str, SpafUnitData]
    spans: tuple[SpafSpanData, ...]
    patches: tuple[SpafPatchData, ...]
    hooks: tuple[SpafHookData, ...]
    ds_gaps: tuple[int, ...] = DS_GAPS
    identity_sites: tuple[SpafPatchData, ...] = ()
    carrier_patches: tuple[SpafPatchData, ...] = ()
    data_hashes: dict[str, str] = field(default_factory=dict)

    def apply_to(self, image: bytearray) -> None:
        """Apply harvested data to a stock MAIN buffer mirroring upstream `build_v36lite.py`."""
        # 1) 39 spans
        for span in self.spans:
            cur = bytes(image[span.offset : span.end])
            if cur != span.old and cur != span.new:
                raise AdapterError(
                    f"span #{span.index} preimage mismatch at VA {span.va:#x}: "
                    f"expected {span.old.hex()[:32]} got {cur.hex()[:32]}"
                )
            image[span.offset : span.end] = span.new

        # 2) core_lite unit (zero preimage asserted)
        core = self.units["core"]
        core_cur = bytes(image[core.file_offset : core.end])
        if any(core_cur):
            raise AdapterError(f"core target region not zero at {core.file_offset:#x}")
        image[core.file_offset : core.end] = core.data

        # 3) 33 hooks (idempotent if already written by spans)
        for hook in self.hooks:
            cur = bytes(image[hook.offset : hook.end])
            if cur == hook.new:
                continue
            if cur != hook.old:
                raise AdapterError(
                    f"hook preimage differs at VA {hook.va:#x} ({hook.symbol}): "
                    f"expected {hook.old.hex()} got {cur.hex()}"
                )
            image[hook.offset : hook.end] = hook.new

        # 4) arena_v35 unit (zero preimage asserted)
        arena = self.units["arena"]
        arena_cur = bytes(image[arena.file_offset : arena.end])
        if any(arena_cur):
            raise AdapterError(f"arena target region not zero at {arena.file_offset:#x}")
        image[arena.file_offset : arena.end] = arena.data

        # 5) 26 patches (idempotent if already written by spans)
        for patch in self.patches:
            cur = bytes(image[patch.offset : patch.end])
            if cur == patch.new:
                continue
            if cur != patch.old:
                raise AdapterError(
                    f"patch preimage differs at VA {patch.va:#x} ({patch.name}): "
                    f"expected {patch.old.hex()} got {cur.hex()}"
                )
            image[patch.offset : patch.end] = patch.new


class SpafAdapter:
    """Binary Upstream Adapter for `z8-single-point-subject-detection` v36-lite."""

    def __init__(self, repo_root: Path | None = None) -> None:
        adapter_dir = Path(__file__).resolve().parent
        self.repo_root = (
            Path(repo_root).resolve() if repo_root is not None else adapter_dir.parents[1]
        )
        self._contract = AdapterContract.from_yaml_file(adapter_dir / "adapter.yaml")
        self._capabilities: tuple[CapabilitySpec, ...] = tuple(
            CapabilityRegistry.from_yaml(adapter_dir / "capabilities.yaml").all_capabilities()
        )
        self.upstream_dir = self.repo_root / "refs" / "z8-single-point-subject-detection"
        self.data_dir = self.upstream_dir / "data"
        self._manager = UpstreamManager(self.repo_root)

    @property
    def contract(self) -> AdapterContract:
        return self._contract

    @property
    def capabilities(self) -> tuple[CapabilitySpec, ...]:
        return self._capabilities

    def verify_upstream(self) -> AdapterValidationResult:
        """Verify pinned commit, clean worktree, all 5 data/ files, and core_lite digest."""
        failures: list[str] = []
        details: dict[str, Any] = {
            "upstream_id": UPSTREAM_ID,
            "expected_commit": self._contract.upstream_revision,
            "data_dir": str(self.data_dir),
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

        file_info: dict[str, dict[str, Any]] = {}
        for filename in REQUIRED_DATA_FILES:
            fpath = self.data_dir / filename
            if not fpath.is_file():
                failures.append(f"missing upstream data file: {fpath}")
                file_info[filename] = {"exists": False}
            else:
                file_info[filename] = {
                    "exists": True,
                    "size": fpath.stat().st_size,
                    "sha256": sha256_file(fpath),
                }
        details["data_files"] = file_info

        core_path = self.data_dir / "core_lite.bin"
        arena_path = self.data_dir / "arena_v35.bin"
        hooks_path = self.data_dir / "core-lite-hooks.json"

        if core_path.is_file():
            core_size = core_path.stat().st_size
            if core_size != CORE_EXPECTED_BYTES:
                failures.append(
                    f"core_lite.bin size {core_size} != expected {CORE_EXPECTED_BYTES}"
                )
        if arena_path.is_file():
            arena_size = arena_path.stat().st_size
            if arena_size != ARENA_EXPECTED_BYTES:
                failures.append(
                    f"arena_v35.bin size {arena_size} != expected {ARENA_EXPECTED_BYTES}"
                )

        if core_path.is_file() and hooks_path.is_file():
            try:
                hooks_doc = json.loads(hooks_path.read_text(encoding="utf-8"))
                core_bytes = core_path.read_bytes()
                core_sha = sha256_bytes(core_bytes)
                expected_len = int(hooks_doc["code_bytes"])
                expected_sha = str(hooks_doc["code_sha256"]).lower()
                details["core_lite_sha256"] = core_sha
                details["core_lite_expected_sha256"] = expected_sha
                if len(core_bytes) != expected_len:
                    failures.append(
                        f"core_lite.bin length {len(core_bytes)} != core-lite-hooks.json {expected_len}"
                    )
                if core_sha != expected_sha:
                    failures.append(
                        f"core_lite.bin sha256 {core_sha} != core-lite-hooks.json {expected_sha}"
                    )
            except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
                failures.append(f"failed to validate core-lite-hooks.json: {exc}")

        passed = len(failures) == 0
        details["failures"] = failures
        return AdapterValidationResult(
            check_id="spaf.upstream_integrity",
            status=EvidenceStatus.VERIFIED if passed else EvidenceStatus.INVALID,
            passed=passed,
            message=(
                f"z8-single-point-subject-detection@{self._contract.upstream_revision[:12]} "
                "verified (5 data files + core_lite digest ok)"
                if passed
                else "; ".join(failures)
            ),
            details=details,
        )

    def harvest(self, stock_main: bytes) -> SpafHarvestData:
        """Parse all 5 upstream `data/` files and verify every preimage against `stock_main`."""
        if len(stock_main) != STOCK_MAIN_LEN:
            raise AdapterError(
                f"stock_main size {len(stock_main)} != expected {STOCK_MAIN_LEN}"
            )

        missing = [
            name for name in REQUIRED_DATA_FILES if not (self.data_dir / name).is_file()
        ]
        if missing:
            raise AdapterError(f"missing SPAF data files in {self.data_dir}: {missing}")

        data_hashes = {
            name: sha256_file(self.data_dir / name) for name in REQUIRED_DATA_FILES
        }

        # 1) Spans (39)
        spans_doc = json.loads(
            (self.data_dir / "af0447-spans-lite.json").read_text(encoding="utf-8")
        )
        raw_spans = spans_doc["spans"]
        spans: list[SpafSpanData] = []
        for idx, entry in enumerate(raw_spans):
            off = int(entry["file_offset"], 16)
            va = int(entry["va"], 16)
            if va != VA_BASE + off:
                raise AdapterError(
                    f"span #{idx} VA {va:#x} != VA_BASE + offset ({VA_BASE + off:#x})"
                )
            blob = bytes.fromhex(entry["bytes"])
            if off < 0 or off + len(blob) > len(stock_main):
                raise AdapterError(
                    f"span #{idx} [{off:#x}, {off + len(blob):#x}) out of stock_main bounds"
                )
            old = bytes(stock_main[off : off + len(blob)])
            purpose = str(entry.get("purpose", f"span_{idx:02d}"))
            spans.append(
                SpafSpanData(
                    index=idx,
                    offset=off,
                    va=va,
                    old=old,
                    new=blob,
                    purpose=purpose,
                    tag=purpose,
                )
            )

        # 2) Patches (26) with strict stock preimage verification
        patches_doc = json.loads(
            (self.data_dir / "patches-lite.json").read_text(encoding="utf-8")
        )
        patches: list[SpafPatchData] = []
        for entry in patches_doc["patches"]:
            name = str(entry["name"])
            off = int(entry["file_offset"], 16)
            va = int(entry["va"], 16)
            width = int(entry["width"])
            if va != VA_BASE + off:
                raise AdapterError(
                    f"patch {name!r} VA {va:#x} != VA_BASE + offset ({VA_BASE + off:#x})"
                )
            old = bytes.fromhex(entry["old_hex"])
            new = bytes.fromhex(entry["new_hex"])
            if len(old) != width or len(new) != width:
                raise AdapterError(
                    f"patch {name!r} width {width} != len(old)={len(old)} / len(new)={len(new)}"
                )
            if off < 0 or off + width > len(stock_main):
                raise AdapterError(
                    f"patch {name!r} [{off:#x}, {off + width:#x}) out of stock_main bounds"
                )
            actual = bytes(stock_main[off : off + width])
            if actual != old:
                raise AdapterError(
                    f"patch {name!r} preimage mismatch at VA {va:#x}: "
                    f"expected {old.hex()} got {actual.hex()}"
                )
            is_carrier = name in CARRIER_PATCH_NAMES
            is_identity = name in IDENTITY_PATCH_NAMES
            is_instruction = (
                name not in DATA_PATCH_NAMES and width % 4 == 0 and off % 4 == 0
            )
            patches.append(
                SpafPatchData(
                    name=name,
                    offset=off,
                    va=va,
                    old=old,
                    new=new,
                    note=str(entry.get("note", "")),
                    is_carrier=is_carrier,
                    is_identity=is_identity,
                    is_instruction=is_instruction,
                    tag=name,
                )
            )

        # 3) Core unit (1,552 B) + 33 hooks with strict stock preimage verification
        hooks_doc = json.loads(
            (self.data_dir / "core-lite-hooks.json").read_text(encoding="utf-8")
        )
        core_bytes = (self.data_dir / "core_lite.bin").read_bytes()
        if len(core_bytes) != CORE_EXPECTED_BYTES or len(core_bytes) != int(
            hooks_doc["code_bytes"]
        ):
            raise AdapterError(
                f"core_lite.bin length {len(core_bytes)} != expected {CORE_EXPECTED_BYTES}"
            )
        core_sha = sha256_bytes(core_bytes)
        if core_sha != str(hooks_doc["code_sha256"]).lower():
            raise AdapterError(
                f"core_lite.bin sha256 {core_sha} != {hooks_doc['code_sha256']}"
            )
        if int(hooks_doc["code_begin"], 16) != CORE_VA:
            raise AdapterError(
                f"core-lite-hooks.json code_begin {hooks_doc['code_begin']} != {CORE_VA:#x}"
            )
        if any(stock_main[CORE_FILE_OFF : CORE_FILE_OFF + len(core_bytes)]):
            raise AdapterError(
                f"stock_main core window [{CORE_FILE_OFF:#x}, {CORE_FILE_OFF + len(core_bytes):#x}) "
                "is not all zeros"
            )

        hooks: list[SpafHookData] = []
        for idx, entry in enumerate(hooks_doc["hooks"]):
            va = int(entry["va"], 16)
            off = va - VA_BASE
            old = bytes.fromhex(entry["before"])
            new = bytes.fromhex(entry["after"])
            if len(old) != 4 or len(new) != 4:
                raise AdapterError(
                    f"hook #{idx} at VA {va:#x} must be 4 bytes, got {len(old)}/{len(new)}"
                )
            if off < 0 or off + 4 > len(stock_main):
                raise AdapterError(
                    f"hook #{idx} at VA {va:#x} out of stock_main bounds"
                )
            actual = bytes(stock_main[off : off + 4])
            if actual != old:
                raise AdapterError(
                    f"hook #{idx} preimage mismatch at VA {va:#x}: "
                    f"expected {old.hex()} got {actual.hex()}"
                )
            is_text_resolver = va == TEXT_RESOLVER_VA
            symbol = str(entry.get("symbol", hex(va)))
            hooks.append(
                SpafHookData(
                    index=idx,
                    offset=off,
                    va=va,
                    old=old,
                    new=new,
                    symbol=symbol,
                    hook_kind=str(entry.get("kind", "")),
                    is_text_resolver=is_text_resolver,
                    is_passthrough=not is_text_resolver,
                    tag=symbol,
                )
            )

        # 4) Arena unit (7,600 B) with zero preimage verification
        arena_bytes = (self.data_dir / "arena_v35.bin").read_bytes()
        if len(arena_bytes) != ARENA_EXPECTED_BYTES:
            raise AdapterError(
                f"arena_v35.bin length {len(arena_bytes)} != expected {ARENA_EXPECTED_BYTES}"
            )
        if any(stock_main[ARENA_FILE_OFF : ARENA_FILE_OFF + len(arena_bytes)]):
            raise AdapterError(
                f"stock_main arena window [{ARENA_FILE_OFF:#x}, {ARENA_FILE_OFF + len(arena_bytes):#x}) "
                "is not all zeros"
            )

        units = {
            "core": SpafUnitData(
                name="core",
                file_offset=CORE_FILE_OFF,
                va=CORE_VA,
                data=core_bytes,
                sha256=core_sha,
            ),
            "arena": SpafUnitData(
                name="arena",
                file_offset=ARENA_FILE_OFF,
                va=ARENA_VA,
                data=arena_bytes,
            ),
        }

        identity_sites = tuple(p for p in patches if p.is_identity)
        carrier_patches = tuple(p for p in patches if p.is_carrier)

        return SpafHarvestData(
            units=units,
            spans=tuple(spans),
            patches=tuple(patches),
            hooks=tuple(hooks),
            ds_gaps=DS_GAPS,
            identity_sites=identity_sites,
            carrier_patches=carrier_patches,
            data_hashes=data_hashes,
        )

    def _resolve_stock_main(self, context: AdapterExecutionContext) -> bytes:
        if context.stock_main is not None:
            return bytes(context.stock_main)
        if context.stock_package_path is not None:
            env_provider = EnvelopeProvider(self.repo_root)
            return env_provider.unpack_stock_main(
                Path(context.stock_package_path).read_bytes()
            )
        raise AdapterError(
            "SpafAdapter.execute requires context.stock_main or context.stock_package_path"
        )

    def _provenance(self, data_hashes: dict[str, str], notes: str) -> Provenance:
        return Provenance(
            source_project="z8-single-point-subject-detection",
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            upstream_id=UPSTREAM_ID,
            source_revision=self._contract.upstream_revision,
            adapter_version=self._contract.version,
            asset_hashes=data_hashes,
            license="GPL-3.0",
            analysis_references=(
                "upstreams/manifests/z8_single_point_subject_detection.yaml",
            ),
            notes=notes,
            source_repository=UPSTREAM_REPOSITORY,
        )

    def _build_modifications(self, harvest: SpafHarvestData) -> tuple[Modification, ...]:
        """Emit standardized UPSTREAM_DERIVED Modifications in upstream application order."""
        mods: list[Modification] = []
        hashes = harvest.data_hashes

        # 1) 39 spans -> ByteWrite
        for span in harvest.spans:
            sym_id = _SPAN_SYMBOL_BY_VA.get(span.va)
            pre_sha = sha256_bytes(span.old)
            target = TargetSpec.from_file_offset(
                span.offset,
                span.size,
                expected_preimage_hex=span.old.hex() if span.size <= 64 else None,
                expected_preimage_sha256=pre_sha,
                symbol_id=sym_id,
                expected_profile=STOCK_PROFILE_ID,
            )
            resolved = ResolvedTarget(
                symbol_id=sym_id,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=span.offset,
                size=span.size,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=pre_sha,
                profile_id=STOCK_PROFILE_ID,
            )
            mods.append(
                Modification(
                    modification_id=f"spaf.span.{span.index:02d}.{span.va:#010x}",
                    feature_id=FEATURE_ID,
                    target=target,
                    operation=ByteWrite(
                        old_hex=span.old.hex(),
                        new_hex=span.new.hex(),
                    ),
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=(FEATURE_ID,),
                    provenance=self._provenance(hashes, notes=span.purpose),
                    priority=100,
                    tag=f"spaf:span:{span.index:02d}:{span.purpose}",
                    resolved_target=resolved,
                )
            )

        # 2) core_lite unit -> CodeInjection at original upstream VA 0x401A0000
        mods.append(self._unit_modification(harvest.units["core"], "spaf.unit.core_lite", hashes, 110))

        # 3) 33 hooks -> Hook (tagging 0x4032E130 vs 32 passthrough hooks)
        for hook in harvest.hooks:
            sym_id = _HOOK_SYMBOL_BY_VA.get(hook.va)
            pre_sha = sha256_bytes(hook.old)
            hook_id = (
                "nikon.text.resolver"
                if hook.is_text_resolver
                else f"spaf.passthrough.{hook.symbol}.{hook.va:#010x}"
            )
            hook_mode = "CHAIN" if hook.is_text_resolver else "PRE"
            tag = (
                f"spaf:hook:text_resolver:{hook.symbol}"
                if hook.is_text_resolver
                else f"spaf:hook:passthrough:{hook.symbol}"
            )
            target = TargetSpec.from_file_offset(
                hook.offset,
                hook.size,
                expected_preimage_hex=hook.old.hex(),
                expected_preimage_sha256=pre_sha,
                symbol_id=sym_id,
                expected_profile=STOCK_PROFILE_ID,
            )
            resolved = ResolvedTarget(
                symbol_id=sym_id,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=hook.offset,
                size=hook.size,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=pre_sha,
                profile_id=STOCK_PROFILE_ID,
            )
            mods.append(
                Modification(
                    modification_id=f"spaf.hook.{hook.index:02d}.{hook.va:#010x}",
                    feature_id=FEATURE_ID,
                    target=target,
                    operation=Hook(
                        hook_id=hook_id,
                        mode=hook_mode,
                        handler_name=hook.symbol,
                        target_symbol=sym_id,
                        old_instruction_hex=hook.old.hex(),
                        new_instruction_hex=hook.new.hex(),
                        calling_convention="aapcs64",
                        preserve_original=True,
                        preserve_registers=True,
                        preserve_stack=True,
                        restore_control_flow=True,
                    ),
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=(FEATURE_ID,),
                    allow_idempotent=True,
                    provenance=self._provenance(
                        hashes,
                        notes=f"core-lite hook ({hook.hook_kind}): {hook.symbol}",
                    ),
                    priority=120,
                    tag=tag,
                    resolved_target=resolved,
                )
            )

        # 4) arena_v35 unit -> CodeInjection at original upstream VA 0x401E4000
        mods.append(self._unit_modification(harvest.units["arena"], "spaf.unit.arena_v35", hashes, 130))

        # 5) 26 patches -> InstructionPatch or ByteWrite (flagging 4 carrier_* semantic conflicts)
        for patch in harvest.patches:
            sym_id = _PATCH_SYMBOL_BY_NAME.get(patch.name)
            pre_sha = sha256_bytes(patch.old)
            target = TargetSpec.from_file_offset(
                patch.offset,
                patch.size,
                expected_preimage_hex=patch.old.hex(),
                expected_preimage_sha256=pre_sha,
                symbol_id=sym_id,
                expected_profile=STOCK_PROFILE_ID,
            )
            resolved = ResolvedTarget(
                symbol_id=sym_id,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=patch.offset,
                size=patch.size,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=pre_sha,
                profile_id=STOCK_PROFILE_ID,
            )
            op = (
                InstructionPatch(
                    old_hex=patch.old.hex(),
                    new_hex=patch.new.hex(),
                    architecture="aarch64",
                    new_asm=patch.note,
                )
                if patch.is_instruction
                else ByteWrite(
                    old_hex=patch.old.hex(),
                    new_hex=patch.new.hex(),
                )
            )
            if patch.is_carrier:
                effects = SemanticEffects(
                    mutates_structures=("settings.storage.entry_table",),
                )
                invariants = SemanticInvariants(
                    violates=("settings.persistence",),
                )
                tag = f"spaf:patch:carrier:{patch.name}"
            elif patch.is_identity:
                effects = SemanticEffects()
                invariants = SemanticInvariants()
                tag = f"spaf:patch:identity:{patch.name}"
            else:
                effects = SemanticEffects()
                invariants = SemanticInvariants()
                tag = f"spaf:patch:{patch.name}"

            mods.append(
                Modification(
                    modification_id=f"spaf.patch.{patch.name}",
                    feature_id=FEATURE_ID,
                    target=target,
                    operation=op,
                    source_type=ModificationSourceType.UPSTREAM_DERIVED,
                    capability_ids=(FEATURE_ID,),
                    allow_idempotent=True,
                    provenance=self._provenance(hashes, notes=patch.note),
                    effects=effects,
                    invariants=invariants,
                    priority=140,
                    tag=tag,
                    resolved_target=resolved,
                )
            )

        return tuple(mods)

    def _unit_modification(
        self,
        unit: SpafUnitData,
        modification_id: str,
        data_hashes: dict[str, str],
        priority: int,
    ) -> Modification:
        zero_sha = sha256_bytes(b"\x00" * unit.size)
        resource_id = f"spaf.{unit.name}"
        target = TargetSpec.from_main_va(
            unit.va,
            unit.size,
            expected_preimage_sha256=zero_sha,
            symbol_id=resource_id,
            expected_profile=STOCK_PROFILE_ID,
        )
        resolved = ResolvedTarget(
            symbol_id=resource_id,
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=unit.file_offset,
            size=unit.size,
            locator_method=LocatorMethod.EXACT_ADDRESS.value,
            confidence=1.0,
            preimage_sha256=zero_sha,
            profile_id=STOCK_PROFILE_ID,
        )
        return Modification(
            modification_id=modification_id,
            feature_id=FEATURE_ID,
            target=target,
            operation=CodeInjection(
                resource_id=resource_id,
                code_hex=unit.data.hex(),
                alignment=16,
                executable=True,
                require_zero_preimage=True,
                preferred_va=unit.va,
                has_embedded_data=True,
            ),
            source_type=ModificationSourceType.UPSTREAM_DERIVED,
            capability_ids=(FEATURE_ID,),
            provenance=self._provenance(
                data_hashes,
                notes=f"SPAF v36-lite unit {unit.name} ({unit.size} B) at original VA {unit.va:#x}",
            ),
            priority=priority,
            tag=f"spaf:unit:{unit.name}",
            resolved_target=resolved,
        )

    def execute(self, context: AdapterExecutionContext) -> AdapterOutput:
        """Verify upstream, harvest v36-lite data, and emit standardized AdapterOutput."""
        up_check = self.verify_upstream()
        if not up_check.passed:
            raise AdapterError(f"SPAF upstream verification failed: {up_check.message}")

        stock_main = self._resolve_stock_main(context)
        harvested = self.harvest(stock_main)
        modifications = self._build_modifications(harvested)

        harvest_check = AdapterValidationResult(
            check_id="spaf.harvest_preimages",
            status=EvidenceStatus.VERIFIED,
            passed=True,
            message=(
                f"harvested {len(harvested.spans)} spans, {len(harvested.patches)} patches, "
                f"{len(harvested.hooks)} hooks, {len(harvested.units)} units with all preimages verified"
            ),
            details={
                "spans": len(harvested.spans),
                "patches": len(harvested.patches),
                "hooks": len(harvested.hooks),
                "units": len(harvested.units),
                "carrier_patches": len(harvested.carrier_patches),
                "passthrough_hooks": sum(1 for h in harvested.hooks if h.is_passthrough),
                "text_resolver_hooks": sum(1 for h in harvested.hooks if h.is_text_resolver),
                "modifications": len(modifications),
            },
        )

        ev = EvidenceRecord(
            evidence_id="ev.adapter.spaf.v36_lite.harvest",
            profile_id=STOCK_PROFILE_ID,
            conclusion=(
                "Harvested all 5 v36-lite data files with stock preimage checks and "
                "carrier settings.persistence conflict annotations"
            ),
            status=EvidenceStatus.PARTIALLY_VERIFIED,
            scope=VerificationScope.STATIC_ANALYSIS,
            image_sha256=sha256_bytes(stock_main),
            source="adapters/spaf/adapter.py",
            references=("upstreams/manifests/z8_single_point_subject_detection.yaml",),
        )

        return AdapterOutput(
            adapter_id=self._contract.adapter_id,
            adapter_version=self._contract.version,
            upstream_id=self._contract.upstream_id,
            upstream_revision=self._contract.upstream_revision,
            modifications=modifications,
            capabilities=self._capabilities,
            validation_results=(up_check, harvest_check),
            evidence=(ev,),
            metadata={
                "spaf_harvest": harvested,
                "counts": {
                    "spans": len(harvested.spans),
                    "patches": len(harvested.patches),
                    "hooks": len(harvested.hooks),
                    "units": len(harvested.units),
                    "carrier_patches": len(harvested.carrier_patches),
                    "identity_patches": len(harvested.identity_sites),
                    "passthrough_hooks": sum(1 for h in harvested.hooks if h.is_passthrough),
                    "text_resolver_hooks": sum(1 for h in harvested.hooks if h.is_text_resolver),
                },
                "data_hashes": dict(harvested.data_hashes),
                "target_standalone_sha256": SPAF_TARGET_SHA,
            },
        )
