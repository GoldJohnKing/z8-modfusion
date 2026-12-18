"""Model Resource Provider for `refs/expeed7-models` (5 IPU PCNNP + 2 NeuPro-S QData).

This is a Model Resource Provider (NOT a Build Adapter; Master Prompt §3.5 & §4.10).
It validates pinned model weight payloads (64-byte Z8M1 wrappers for IPU PCNNP and
bare INT16 payloads for NeuPro-S QData) and emits deterministic offset-sorted
`DataReplacement` Modifications tagged `UPSTREAM_DERIVED` with `PERMISSION_REQUIRED`
license provenance.
"""

from __future__ import annotations

import itertools
import struct
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from framework.adapter.contract import AdapterValidationResult
from framework.core.artifacts import (
    AddressSpace,
    EvidenceStatus,
    ModificationSourceType,
)
from framework.core.ids import sha256_bytes
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import DataReplacement
from framework.upstream.manager import UpstreamManager

EXPEED7_MODELS_UPSTREAM_ID = "expeed7_models"
EXPEED7_MODELS_PIN = "ba7270a658793eb3cb0d1136e5aa2241d54ccb0c"
EXPEED7_MODELS_SOURCE = "https://github.com/YCX81/expeed7-models"
EXPEED7_MODELS_REPOSITORY = "https://github.com/YCX81/expeed7-models.git"
MODEL_FEATURE_ID = "models.subject_detection"
Z8M1_HEADER_SIZE = 0x40
TOTAL_MODEL_COMBINATIONS = 1920


class ModelValidationError(RuntimeError):
    """Raised when a model file, Z8M1 header, CRC32, digest, or image preimage fails checks."""


@dataclass(frozen=True)
class ModelVariantSpec:
    """Single candidate variant (modified binary or `stock`) within a model category."""

    variant: str
    label: str
    file: str | None
    file_sha256: str | None
    body_sha256: str | None


@dataclass(frozen=True)
class ModelCategorySpec:
    """Fixed-offset Nikon Z8 C 3.11 subject-detection model category specification."""

    key: str
    label: str
    engine: str  # "pcnnp" | "qdata"
    subdir: str  # "ipu" | "neupro_s"
    symbol_id: str
    offset: int
    header: int
    body: int
    total: int
    header_sha256: str | None
    stock_body_sha256: str
    default_variant: str
    variants: dict[str, ModelVariantSpec]

    @property
    def body_offset(self) -> int:
        return self.offset + self.header

    @property
    def wrapper_header_size(self) -> int:
        return Z8M1_HEADER_SIZE if self.engine == "pcnnp" else 0


MODEL_CATEGORIES: dict[str, ModelCategorySpec] = {
    "700": ModelCategorySpec(
        key="700",
        label="People",
        engine="pcnnp",
        subdir="ipu",
        symbol_id="models.pcnnp.700_people",
        offset=0x1ED0000,
        header=0xF0,
        body=1300972,
        total=1301216,
        header_sha256="448b99b1d227bad73e07b46685d3df30282aec9a1c189587de15c78dbb9ada1b",
        stock_body_sha256="1c3e9753aaf23635b033ad15be3505ae1fdc9477e53363eb302e7954bc2fbbad",
        default_variant="opt",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "opt": ModelVariantSpec(
                variant="opt",
                label="People (Opt)",
                file="PCNNP700.BIN",
                file_sha256="f5b0800857bbe9aacd9e4ae0ff8da704c2f79c941d11779a7a06bc94450df556",
                body_sha256="719f4b12c3f30d520fb08948566447e43459542eb729e36129f2a32f49bc9061",
            ),
        },
    ),
    "740": ModelCategorySpec(
        key="740",
        label="Animal",
        engine="pcnnp",
        subdir="ipu",
        symbol_id="models.pcnnp.740_animal",
        offset=0x2090000,
        header=0xB0,
        body=1165636,
        total=1165824,
        header_sha256="389c45dbc25b2bb129dbf40afde74b7a39916e9883daed6f0a54a892aeee89f2",
        stock_body_sha256="2cd4c959add30076c872a36d4275ebc8e102c469b405a9e034476c0872fac4d0",
        default_variant="opt",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "opt": ModelVariantSpec(
                variant="opt",
                label="Animal (Opt)",
                file="PCNNP740.BIN",
                file_sha256="7601c2aa6877a81c729c79a21ca12973ab5905f1f440818b9fd9cb29e3d15d1b",
                body_sha256="89c0bd9daf6a9dbbc51547b908f8c7aecd91c09c3271626bf817a9f037e8f286",
            ),
        },
    ),
    "744": ModelCategorySpec(
        key="744",
        label="Bird",
        engine="pcnnp",
        subdir="ipu",
        symbol_id="models.pcnnp.744_bird",
        offset=0x21B0000,
        header=0xB0,
        body=1543726,
        total=1543904,
        header_sha256="5f380e8579fa7c36bf962ad3c6ab1666aaaea5a7dd4f3f935e14754a8607eb07",
        stock_body_sha256="e8d371e77efc3035d0c633c8c90aa4851f1675e5abcf7999edb23adc6439722b",
        default_variant="v4",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "v4": ModelVariantSpec(
                variant="v4",
                label="Bird (V4)",
                file="PCNNP744_V4.BIN",
                file_sha256="e8bdffbbd230db63e8e8d451afa4377cdabfc5ac3d24ea759d97af158d12694a",
                body_sha256="b29bb376d3e93c76f5dea2af9b1917122628eb950225b1d54f41c1504f29cfa8",
            ),
            "v3_cal": ModelVariantSpec(
                variant="v3_cal",
                label="Bird (V3_CAL)",
                file="PCNNP744_V3_CAL.BIN",
                file_sha256="8b1d904215e7e967e6b18e6097d199f826082a3f5f0309a88f6617147f927205",
                body_sha256="d829bd0ddc0ce7e0e60a9a5ef7d0488ffc7754e2efddfbf2b131a4109bd7c2a1",
            ),
            "v3": ModelVariantSpec(
                variant="v3",
                label="Bird (V3)",
                file="PCNNP744_V3.BIN",
                file_sha256="76ac843ec014c259cb7078922aa7890ba89bbc3367da5d83ed853858c3ed2543",
                body_sha256="d9eb7e29b9b9de1f10445763a7952a6b8a8953de40c98b374b1eda563db508bd",
            ),
            "v2": ModelVariantSpec(
                variant="v2",
                label="Bird (V2)",
                file="PCNNP744_V2.BIN",
                file_sha256="608ef3d22fa15d9b7522d21735b3a87d3e41c13ae103de785b6c32a41c6b2196",
                body_sha256="de9703fcc8d1711a9121581140cf376c7fe25dbf46fc493ad38da2d95fb0e838",
            ),
        },
    ),
    "750": ModelCategorySpec(
        key="750",
        label="Vehicle",
        engine="pcnnp",
        subdir="ipu",
        symbol_id="models.pcnnp.750_vehicle",
        offset=0x2330000,
        header=0xB0,
        body=1130110,
        total=1130288,
        header_sha256="2ca1da3d55754cb28b5834d352f336b0a3ab28fe1023d43263d8fbb6be39b4e6",
        stock_body_sha256="67e8ff4a578200a9a94f67b27bf49a9e5f29497180d980d71812b72d2457dd34",
        default_variant="cal",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "cal": ModelVariantSpec(
                variant="cal",
                label="Vehicle (CAL)",
                file="PCNNP750_CAL.BIN",
                file_sha256="a5f1bb540d83d3dc44338e595feca75d4634e9330ff0986d0fc70d9d7f150d0c",
                body_sha256="aabf107a4917744c5fe6fa87ca6db3ca602e2df6decbc589052a10be12c3c14e",
            ),
            "opt": ModelVariantSpec(
                variant="opt",
                label="Vehicle (Opt)",
                file="PCNNP750.BIN",
                file_sha256="943f6f89c3da241546383c5d0e1eefa3d5a7907597cddf041e5b227d3152992d",
                body_sha256="fc282213d349b7cf0c314a02b88b6a47bb4059e42ab42fdd799a445645971b3a",
            ),
        },
    ),
    "754": ModelCategorySpec(
        key="754",
        label="Airplane",
        engine="pcnnp",
        subdir="ipu",
        symbol_id="models.pcnnp.754_airplane",
        offset=0x2450000,
        header=0xB0,
        body=1540550,
        total=1540736,
        header_sha256="d22684025b36eb43626b2cce08b8cb07e34c19cafb792575d5a398fd4b4dcfae",
        stock_body_sha256="66a34f2456804699256b3c9d79da3bb241e2d5b617877b18948c37bdd898d32d",
        default_variant="opt",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "opt": ModelVariantSpec(
                variant="opt",
                label="Airplane (Opt)",
                file="PCNNP754.BIN",
                file_sha256="ebfdf5c2a568799c7ecc74f3bfd0fadc8c0f325c96d1368c0e90c8034b332682",
                body_sha256="cf5ff57d979fd3b377e1b15ed9473df993f207f02b26fc2770cc9a67dec90d3f",
            ),
        },
    ),
    "qdata_ani": ModelCategorySpec(
        key="qdata_ani",
        label="Auto-Mode Animal",
        engine="qdata",
        subdir="neupro_s",
        symbol_id="models.qdata.animal",
        offset=0x1CAF7E0,
        header=0,
        body=1083248,
        total=1083248,
        header_sha256=None,
        stock_body_sha256="418f21fae72c525a7d9b598f0375b520464daeabda8018696e1db69405bb2541",
        default_variant="v2",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "v1": ModelVariantSpec(
                variant="v1",
                label="Auto-Mode Animal (V1)",
                file="QDATA_ANI.BIN",
                file_sha256="a897c6798e7d9dbca3f23fb683c7c35a25c324baec45c4b67c53ab25525aade2",
                body_sha256="a897c6798e7d9dbca3f23fb683c7c35a25c324baec45c4b67c53ab25525aade2",
            ),
            "cal": ModelVariantSpec(
                variant="cal",
                label="Auto-Mode Animal (CAL)",
                file="QDATA_ANI_CAL.BIN",
                file_sha256="45e9faaf433bed01e663691e1951ea7b65ad7c86b44629d6da04247623545bbd",
                body_sha256="45e9faaf433bed01e663691e1951ea7b65ad7c86b44629d6da04247623545bbd",
            ),
            "v2": ModelVariantSpec(
                variant="v2",
                label="Auto-Mode Animal (V2)",
                file="QDATA_ANI_V2.BIN",
                file_sha256="1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d",
                body_sha256="1be1ce6e46203a1cbd9b422a4f4c695a121553b01034874aa1ba5b5b9431e82d",
            ),
        },
    ),
    "qdata_veh": ModelCategorySpec(
        key="qdata_veh",
        label="Auto-Mode Vehicle",
        engine="qdata",
        subdir="neupro_s",
        symbol_id="models.qdata.vehicle",
        offset=0x1BB0E30,
        header=0,
        body=1042864,
        total=1042864,
        header_sha256=None,
        stock_body_sha256="1a14b38f7905898d4de87f477d7ec945f4cbcbdcd28482640f16cffc3e156a76",
        default_variant="v2",
        variants={
            "stock": ModelVariantSpec("stock", "Stock", None, None, None),
            "v1": ModelVariantSpec(
                variant="v1",
                label="Auto-Mode Vehicle (V1)",
                file="QDATA_VEH.BIN",
                file_sha256="b8a6e29584106e06206bd24bda07dc279cb5e8eb9ef9da29965cb10f7119a018",
                body_sha256="b8a6e29584106e06206bd24bda07dc279cb5e8eb9ef9da29965cb10f7119a018",
            ),
            "cal": ModelVariantSpec(
                variant="cal",
                label="Auto-Mode Vehicle (CAL)",
                file="QDATA_VEH_CAL.BIN",
                file_sha256="ce48782809f706c3c978b9372a647d8d799be5959b291dfd3e58a86a6e455498",
                body_sha256="ce48782809f706c3c978b9372a647d8d799be5959b291dfd3e58a86a6e455498",
            ),
            "v2": ModelVariantSpec(
                variant="v2",
                label="Auto-Mode Vehicle (V2)",
                file="QDATA_VEH_V2.BIN",
                file_sha256="70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e",
                body_sha256="70e33d0ffe4d7abf89d7da9423f60b15fd84b1ad54a0674fcb9145ac267f9f0e",
            ),
        },
    ),
}

DEFAULT_MODEL_SELECTION: dict[str, str] = {
    "700": "opt",
    "740": "opt",
    "744": "v4",
    "750": "cal",
    "754": "opt",
    "qdata_ani": "v2",
    "qdata_veh": "v2",
}


def normalize_selection(selection: dict[str, str] | None = None) -> dict[str, str]:
    """Validate and fill all 7 model categories, defaulting unspecified keys."""
    normalized = dict(DEFAULT_MODEL_SELECTION)
    if selection is None:
        return normalized
    for key, variant in selection.items():
        if key not in MODEL_CATEGORIES:
            raise ValueError(
                f"unknown subject model category {key!r}; expected one of {sorted(MODEL_CATEGORIES)}"
            )
        if variant not in MODEL_CATEGORIES[key].variants:
            raise ValueError(
                f"unknown variant {variant!r} for model category {key!r}; "
                f"expected one of {sorted(MODEL_CATEGORIES[key].variants)}"
            )
        normalized[key] = variant
    return normalized


def combination_key(selection: dict[str, str] | None = None) -> str:
    """Serialize a 7-category model selection into a deterministic canonical key."""
    norm = normalize_selection(selection)
    return "|".join(f"{key}:{norm[key]}" for key in sorted(MODEL_CATEGORIES))


def iter_all_selections() -> Iterator[dict[str, str]]:
    """Enumerate all 1,920 valid 7-category model combinations in deterministic order."""
    keys = sorted(MODEL_CATEGORIES)
    variant_lists = [list(MODEL_CATEGORIES[k].variants.keys()) for k in keys]
    for combo in itertools.product(*variant_lists):
        yield dict(zip(keys, combo, strict=True))


def total_combinations() -> int:
    """Return total number of valid 7-category model combinations (1,920)."""
    count = 1
    for cat in MODEL_CATEGORIES.values():
        count *= len(cat.variants)
    return count


def validate_z8m1_payload(raw: bytes, cat: ModelCategorySpec, var: ModelVariantSpec) -> bytes:
    """Validate a 64-byte Z8M1 wrapped IPU PCNNP file and return the raw model body."""
    assert var.file is not None and var.file_sha256 is not None and var.body_sha256 is not None
    expected_len = cat.body + Z8M1_HEADER_SIZE
    if len(raw) != expected_len:
        raise ModelValidationError(
            f"model file {var.file} is {len(raw)} bytes, expected {expected_len} (Z8M1 header + body)"
        )
    if raw[:4] != b"Z8M1":
        raise ModelValidationError(
            f"model file {var.file} invalid Z8M1 magic: got {raw[:4]!r}"
        )
    hdr_body_len = struct.unpack_from("<I", raw, 0x10)[0]
    if hdr_body_len != cat.body:
        raise ModelValidationError(
            f"model file {var.file} Z8M1 body length {hdr_body_len} != expected {cat.body}"
        )
    hdr_crc = struct.unpack_from("<I", raw, 0x3C)[0]
    calc_hdr_crc = zlib.crc32(memoryview(raw)[:0x3C]) & 0xFFFFFFFF
    if hdr_crc != calc_hdr_crc:
        raise ModelValidationError(
            f"model file {var.file} Z8M1 header crc32 mismatch: "
            f"header {hdr_crc:#010x} != actual {calc_hdr_crc:#010x}"
        )
    body_crc = struct.unpack_from("<I", raw, 0x14)[0]
    calc_body_crc = zlib.crc32(memoryview(raw)[Z8M1_HEADER_SIZE:]) & 0xFFFFFFFF
    if body_crc != calc_body_crc:
        raise ModelValidationError(
            f"model file {var.file} Z8M1 body crc32 mismatch: "
            f"header {body_crc:#010x} != actual {calc_body_crc:#010x}"
        )
    actual_file_sha = sha256_bytes(raw)
    if actual_file_sha != var.file_sha256:
        raise ModelValidationError(
            f"model file {var.file} sha256 mismatch: {actual_file_sha} != {var.file_sha256}"
        )
    body = raw[Z8M1_HEADER_SIZE:]
    actual_body_sha = sha256_bytes(body)
    if actual_body_sha != var.body_sha256:
        raise ModelValidationError(
            f"model file {var.file} body sha256 mismatch: {actual_body_sha} != {var.body_sha256}"
        )
    return body


def validate_qdata_payload(raw: bytes, cat: ModelCategorySpec, var: ModelVariantSpec) -> bytes:
    """Validate a bare NeuPro-S QData payload binary."""
    assert var.file is not None and var.file_sha256 is not None
    if len(raw) != cat.body:
        raise ModelValidationError(
            f"model file {var.file} is {len(raw)} bytes, expected {cat.body} (bare NeuPro-S payload)"
        )
    actual_sha = sha256_bytes(raw)
    if actual_sha != var.file_sha256:
        raise ModelValidationError(
            f"model file {var.file} sha256 mismatch: {actual_sha} != {var.file_sha256}"
        )
    return raw


class Expeed7ModelsProvider:
    """Model Resource Provider for `refs/expeed7-models` (NOT a Build Adapter)."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.submodule_dir = self.repo_root / "refs" / "expeed7-models"
        self.optimized_models_dir = self.submodule_dir / "optimized_models"
        self._manager = UpstreamManager(self.repo_root)

    def resolve_model_path(
        self,
        cat: ModelCategorySpec,
        var: ModelVariantSpec,
        *,
        models_dir: Path | None = None,
    ) -> Path:
        if var.file is None:
            raise ValueError(f"variant {var.variant!r} for {cat.key!r} has no binary file")
        if models_dir is None:
            return (self.optimized_models_dir / cat.subdir / var.file).resolve()
        base = Path(models_dir).resolve()
        nested = base / cat.subdir / var.file
        if nested.is_file():
            return nested
        return base / var.file

    def verify_upstream(self) -> AdapterValidationResult:
        """Verify pinned commit `ba7270a6...`, clean worktree, and all 15 `.BIN` files."""
        failures: list[str] = []
        details: dict[str, Any] = {
            "upstream_id": EXPEED7_MODELS_UPSTREAM_ID,
            "expected_commit": EXPEED7_MODELS_PIN,
            "submodule_dir": str(self.submodule_dir),
        }

        up_check = self._manager.verify_upstream(
            EXPEED7_MODELS_UPSTREAM_ID, check_worktree=True
        )
        details["actual_commit"] = up_check.actual_commit
        details["worktree_clean"] = up_check.worktree_clean
        if not up_check.passed:
            failures.append(up_check.reason)
        if up_check.actual_commit != EXPEED7_MODELS_PIN:
            failures.append(
                f"commit {up_check.actual_commit} != pinned {EXPEED7_MODELS_PIN}"
            )

        checked_files: list[dict[str, Any]] = []
        for key in sorted(MODEL_CATEGORIES):
            cat = MODEL_CATEGORIES[key]
            for variant_key, var in cat.variants.items():
                if variant_key == "stock" or var.file is None:
                    continue
                path = self.resolve_model_path(cat, var)
                if not path.is_file():
                    failures.append(f"missing model file: {path}")
                    checked_files.append(
                        {"category": key, "variant": variant_key, "file": var.file, "passed": False}
                    )
                    continue
                try:
                    raw = path.read_bytes()
                    if cat.engine == "pcnnp":
                        validate_z8m1_payload(raw, cat, var)
                    else:
                        validate_qdata_payload(raw, cat, var)
                    checked_files.append(
                        {
                            "category": key,
                            "variant": variant_key,
                            "file": var.file,
                            "size": len(raw),
                            "sha256": var.file_sha256,
                            "passed": True,
                        }
                    )
                except (OSError, ModelValidationError) as exc:
                    failures.append(f"{var.file}: {exc}")
                    checked_files.append(
                        {
                            "category": key,
                            "variant": variant_key,
                            "file": var.file,
                            "passed": False,
                            "error": str(exc),
                        }
                    )

        details["verified_file_count"] = sum(1 for f in checked_files if f["passed"])
        details["total_modified_files"] = len(checked_files)
        details["files"] = checked_files
        details["failures"] = failures
        passed = len(failures) == 0 and len(checked_files) == 15

        return AdapterValidationResult(
            check_id="expeed7_models.upstream_integrity",
            status=EvidenceStatus.VERIFIED if passed else EvidenceStatus.INVALID,
            passed=passed,
            message=(
                f"expeed7-models@{EXPEED7_MODELS_PIN[:12]} verified "
                f"({len(checked_files)}/15 model binaries valid, clean worktree)"
                if passed
                else "; ".join(failures)
            ),
            details=details,
        )

    def generate_modifications(
        self,
        stock_main: bytes,
        current_main: bytes | bytearray,
        *,
        selection: dict[str, str] | None = None,
        profile_id: str = "nikon-z8-c3.11-fenestra-r32",
        models_dir: Path | None = None,
    ) -> list[Modification]:
        """Validate selected model payloads and emit offset-sorted `DataReplacement` Modifications."""
        norm = normalize_selection(selection)
        mod_entries: list[tuple[int, Modification]] = []

        for key in sorted(MODEL_CATEGORIES):
            cat = MODEL_CATEGORIES[key]
            variant_key = norm[key]
            if variant_key == "stock":
                continue

            var = cat.variants[variant_key]
            assert var.file is not None and var.file_sha256 is not None and var.body_sha256 is not None

            path = self.resolve_model_path(cat, var, models_dir=models_dir)
            if not path.is_file():
                raise ModelValidationError(
                    f"missing model file: {path} (source {EXPEED7_MODELS_SOURCE})"
                )
            raw = path.read_bytes()

            # 1) Validate model binary format, CRCs, and digests
            if cat.engine == "pcnnp":
                new_body = validate_z8m1_payload(raw, cat, var)
            else:
                new_body = validate_qdata_payload(raw, cat, var)

            # 2) Validate image bounds
            rec_end = cat.offset + cat.total
            if rec_end > len(stock_main) or rec_end > len(current_main):
                raise ModelValidationError(
                    f"model {key} record [{cat.offset:#x}, {rec_end:#x}) exceeds image bounds"
                )

            # 3) Validate stock record header/body & current image preimage equality
            body_off = cat.body_offset
            body_end = body_off + cat.body

            if cat.engine == "pcnnp":
                stock_hdr = bytes(stock_main[cat.offset : cat.offset + cat.header])
                if stock_hdr[:5] != b"PCNNP":
                    raise ModelValidationError(
                        f"no PCNNP record header at {cat.offset:#x} (model {key})"
                    )
                got_lens = (
                    struct.unpack_from("<Q", stock_hdr, 0x18)[0],
                    struct.unpack_from("<Q", stock_hdr, 0x20)[0],
                    struct.unpack_from("<Q", stock_hdr, 0x28)[0],
                )
                if got_lens != (cat.header, cat.body, cat.total):
                    raise ModelValidationError(
                        f"PCNNP record lengths at {cat.offset:#x} for model {key} mismatch: "
                        f"got {got_lens} != {(cat.header, cat.body, cat.total)}"
                    )
                if sha256_bytes(stock_hdr) != cat.header_sha256:
                    raise ModelValidationError(
                        f"PCNNP stock record header sha256 mismatch at {cat.offset:#x} (model {key})"
                    )
                cur_hdr = bytes(current_main[cat.offset : cat.offset + cat.header])
                if cur_hdr != stock_hdr:
                    raise ModelValidationError(
                        f"PCNNP record header drifted from stock at {cat.offset:#x} (model {key})"
                    )

            stock_body = bytes(stock_main[body_off:body_end])
            stock_body_sha = sha256_bytes(stock_body)
            if stock_body_sha != cat.stock_body_sha256:
                raise ModelValidationError(
                    f"stock model body at {body_off:#x} (model {key}) sha256 mismatch: "
                    f"{stock_body_sha} != expected {cat.stock_body_sha256}"
                )

            if cat.engine == "qdata" and new_body[:16] != stock_body[:16]:
                raise ModelValidationError(
                    f"QData model file {var.file} 16-byte header does not match stock payload"
                )

            cur_body = bytes(current_main[body_off:body_end])
            if cur_body != stock_body:
                raise ModelValidationError(
                    f"model body drifted from stock at {body_off:#x} (model {key}); "
                    "an earlier layer modified the model region"
                )

            target = TargetSpec.from_file_offset(
                body_off,
                cat.body,
                expected_preimage_sha256=stock_body_sha,
                symbol_id=cat.symbol_id,
                expected_profile=profile_id,
            )
            resolved = ResolvedTarget(
                symbol_id=cat.symbol_id,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=body_off,
                size=cat.body,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=stock_body_sha,
                profile_id=profile_id,
            )

            op = DataReplacement(
                old_sha256=stock_body_sha,
                new_sha256=var.body_sha256,
                payload_path=str(path.resolve()),
                payload_offset=cat.wrapper_header_size,
                payload_length=cat.body,
                payload_id=f"{cat.engine}:{cat.key}:{var.variant}",
            )

            prov = Provenance(
                source_project="expeed7-models",
                source_type=ModificationSourceType.UPSTREAM_DERIVED,
                upstream_id=EXPEED7_MODELS_UPSTREAM_ID,
                source_revision=EXPEED7_MODELS_PIN,
                adapter_version="1.0.0",
                asset_hashes={
                    var.file: var.file_sha256,
                    f"{var.file}:body": var.body_sha256,
                },
                license="PERMISSION_REQUIRED",
                analysis_references=("upstreams/manifests/expeed7_models.yaml",),
                notes=f"{cat.engine.upper()} {cat.key} {var.label} ({cat.body} B at {body_off:#x})",
                source_repository=EXPEED7_MODELS_REPOSITORY,
            )

            mod = Modification(
                modification_id=f"expeed7_models.{cat.key}.{var.variant}",
                feature_id=MODEL_FEATURE_ID,
                target=target,
                operation=op,
                source_type=ModificationSourceType.UPSTREAM_DERIVED,
                capability_ids=(MODEL_FEATURE_ID,),
                provenance=prov,
                priority=200,
                tag=f"{cat.engine}:{cat.key}:{var.variant}",
                resolved_target=resolved,
            )
            mod_entries.append((body_off, mod))

        mod_entries.sort(key=lambda pair: pair[0])

        # Verify pairwise disjointness of emitted write ranges
        prev_end = -1
        for off, mod in mod_entries:
            assert mod.resolved_target is not None
            if off < prev_end:
                raise ModelValidationError(
                    f"overlapping model payload ranges around {off:#x} ({mod.modification_id})"
                )
            prev_end = mod.resolved_target.end

        return [mod for _, mod in mod_entries]
