"""ModFusion Native Feature: 5-site firmware identity & terminal Build ID generator.

Self-contained ModFusion Next generator (zero imports from ``src/z8aio/`` and zero
hardcoded Z8 offsets). Reads ALL 5 identity symbol bindings, ``build_id_flag``,
``tail_banner_len``, ``tail_banner_prefix``, and ``module_name_template`` exclusively
from ``knowledge.identity_layout()`` and ``knowledge.symbols``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from framework.core.artifacts import ModificationSourceType
from framework.core.context import BuildContext
from framework.engine.linker import encode_pub_ver_words as _linker_encode_pub_ver_words
from framework.integration.base import resolve_modfusion_revision
from framework.knowledge.locator import LocatorMethod
from framework.knowledge.structures import KnowledgeBase
from framework.knowledge.symbols import SymbolAddress
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import FirmwareIdentityModification
from framework.validation.models import TestSpec, ValidationLevel

FEATURE_ID = "native.identity"
DEFAULT_VERSION = "05.01.p1"

_FULL_VERSION_RE = re.compile(r"^[0-9]{2}\.[0-9]{2}\.[A-Za-z0-9]{2}$", re.ASCII)
_PUB_VERSION_RE = re.compile(r"^[0-9]{2}\.[0-9]{2}$", re.ASCII)

_REQUIRED_LAYOUT_SYMBOL_ROLES = (
    "crc16_neighborhood",
    "public_version",
    "runtime",
    "trailer",
    "build_id",
)


def validate_version(version: str) -> str:
    """Validate an 8-character ASCII firmware version string (``VV.VV.xx``, e.g. ``05.01.p1``)."""
    if not isinstance(version, str) or not _FULL_VERSION_RE.fullmatch(version):
        raise ValueError(
            f"firmware version must match VV.VV.xx (8 ASCII chars like {DEFAULT_VERSION!r}), "
            f"got {version!r}"
        )
    return version


def encode_pub_ver_words(version: str) -> bytes:
    """Encode a 5-char public version (``05.01``) or 8-char full version (``05.01.p1``)
    into the 3-instruction (12-byte) ARM64 movz/movk sequence."""
    if not isinstance(version, str):
        raise TypeError(f"version must be a string, got {type(version).__name__}")
    if len(version) == 8:
        validate_version(version)
        pub = version[:5]
    elif len(version) == 5 and _PUB_VERSION_RE.fullmatch(version):
        pub = version
    else:
        raise ValueError(
            f"public version must be VV.VV (5 chars) or VV.VV.xx (8 chars), got {version!r}"
        )
    return _linker_encode_pub_ver_words(pub)


def encode_runtime_identity(version: str) -> bytes:
    """Encode an 8-char firmware version as a 9-byte NUL-terminated ASCII identity string."""
    validate_version(version)
    return version.encode("ascii") + b"\x00"


def encode_tail_banner(
    version: str,
    *,
    prefix: str = "Ver.",
    expected_len: int | None = None,
) -> bytes:
    """Encode the variable-length MAIN tail banner (``<prefix><version>\\x00``)."""
    validate_version(version)
    if not prefix.isascii():
        raise ValueError(f"tail banner prefix must be ASCII, got {prefix!r}")
    banner = prefix.encode("ascii") + version.encode("ascii") + b"\x00"
    if expected_len is not None and len(banner) != expected_len:
        raise ValueError(
            f"encoded tail banner {banner!r} length {len(banner)} != expected {expected_len}"
        )
    return banner


def module_name_for_version(
    version: str = DEFAULT_VERSION,
    *,
    template: str = "eg2070_{compact_version}.bi",
) -> str:
    """Derive the package EG module name (e.g. ``'05.01.p1'`` -> ``'eg2070_0501p1.bi'``)."""
    validate_version(version)
    compact = version.replace(".", "")
    name = template.format(compact_version=compact)
    raw = name.encode("ascii")
    if len(raw) > 16:
        raise ValueError(f"package module name exceeds 16 bytes: {name!r}")
    return name


@dataclass(frozen=True)
class IdentityLayoutBindings:
    """FKB-resolved identity symbol bindings and layout parameters (zero hardcoded offsets)."""

    crc16_symbol_id: str
    public_version_symbol_id: str
    runtime_symbol_id: str
    trailer_symbol_id: str
    build_id_symbol_id: str
    crc16_binding: SymbolAddress
    public_version_binding: SymbolAddress
    runtime_binding: SymbolAddress
    trailer_binding: SymbolAddress
    build_id_binding: SymbolAddress
    expected_crc16_hex: str
    build_id_flag: int
    tail_banner_len: int
    tail_banner_prefix: str
    module_name_template: str


def _parse_int(raw: object, label: str) -> int:
    if isinstance(raw, bool) or raw is None:
        raise ValueError(f"identity_layout.{label} must be an integer, got {raw!r}")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        return int(raw, 0)
    raise ValueError(f"identity_layout.{label} must be an integer or hex string, got {raw!r}")


def resolve_identity_bindings(knowledge: KnowledgeBase) -> IdentityLayoutBindings:
    """Load and validate all 5 identity symbol bindings and layout metadata from FKB."""
    layout = knowledge.identity_layout()
    if not layout:
        raise ValueError(
            f"profile {knowledge.profile.profile_id!r} defines no identity_layout in FKB"
        )

    symbols_map = layout.get("symbols")
    if not isinstance(symbols_map, dict):
        raise TypeError(
            f"profile {knowledge.profile.profile_id!r} identity_layout missing 'symbols' mapping"
        )

    missing_roles = [r for r in _REQUIRED_LAYOUT_SYMBOL_ROLES if not symbols_map.get(r)]
    if missing_roles:
        raise ValueError(
            f"profile {knowledge.profile.profile_id!r} identity_layout.symbols missing "
            f"required role(s): {missing_roles}"
        )

    profile_id = knowledge.profile.profile_id
    resolved: dict[str, tuple[str, SymbolAddress]] = {}
    for role in _REQUIRED_LAYOUT_SYMBOL_ROLES:
        sym_id = str(symbols_map[role])
        try:
            sym = knowledge.symbols.get(sym_id)
        except KeyError as exc:
            raise ValueError(
                f"identity_layout role {role!r} references unknown FKB symbol {sym_id!r}"
            ) from exc
        binding = sym.require_verified_address(profile_id)
        resolved[role] = (sym_id, binding)

    crc_sym_id, crc_binding = resolved["crc16_neighborhood"]
    if not crc_binding.expected_bytes_hex:
        raise ValueError(
            f"FKB symbol {crc_sym_id!r} for profile {profile_id!r} must declare expected_bytes_hex"
        )
    expected_crc16_hex = crc_binding.expected_bytes_hex.strip().lower()
    if len(bytes.fromhex(expected_crc16_hex)) != crc_binding.size:
        raise ValueError(
            f"FKB symbol {crc_sym_id!r} expected_bytes_hex length does not match size {crc_binding.size}"
        )

    build_id_flag = _parse_int(layout.get("build_id_flag"), "build_id_flag")
    tail_banner_len = _parse_int(layout.get("tail_banner_len"), "tail_banner_len")
    tail_banner_prefix = layout.get("tail_banner_prefix")
    if not isinstance(tail_banner_prefix, str) or not tail_banner_prefix:
        raise ValueError("identity_layout.tail_banner_prefix must be a non-empty string")
    module_name_template = str(layout.get("module_name_template") or "eg2070_{compact_version}.bi")

    return IdentityLayoutBindings(
        crc16_symbol_id=crc_sym_id,
        public_version_symbol_id=resolved["public_version"][0],
        runtime_symbol_id=resolved["runtime"][0],
        trailer_symbol_id=resolved["trailer"][0],
        build_id_symbol_id=resolved["build_id"][0],
        crc16_binding=crc_binding,
        public_version_binding=resolved["public_version"][1],
        runtime_binding=resolved["runtime"][1],
        trailer_binding=resolved["trailer"][1],
        build_id_binding=resolved["build_id"][1],
        expected_crc16_hex=expected_crc16_hex,
        build_id_flag=build_id_flag,
        tail_banner_len=tail_banner_len,
        tail_banner_prefix=tail_banner_prefix,
        module_name_template=module_name_template,
    )


def generate(context: BuildContext) -> list[Modification]:
    """Generate the terminal ``FirmwareIdentityModification`` governed by FKB."""
    bindings = resolve_identity_bindings(context.knowledge)

    opts = context.feature_options(FEATURE_ID)
    raw_version = opts.get("firmware_version")
    if raw_version is None:
        raw_version = context.config.output.firmware_version or DEFAULT_VERSION
    version = validate_version(str(raw_version))

    # Validate encoded site payloads match FKB-declared field sizes
    pub_bytes = encode_pub_ver_words(version)
    if len(pub_bytes) != bindings.public_version_binding.size:
        raise ValueError(
            f"public version encoding length {len(pub_bytes)} != FKB symbol "
            f"{bindings.public_version_symbol_id!r} size {bindings.public_version_binding.size}"
        )
    ident_bytes = encode_runtime_identity(version)
    if len(ident_bytes) != bindings.runtime_binding.size:
        raise ValueError(
            f"runtime identity length {len(ident_bytes)} != FKB symbol "
            f"{bindings.runtime_symbol_id!r} size {bindings.runtime_binding.size}"
        )
    if len(ident_bytes) != bindings.trailer_binding.size:
        raise ValueError(
            f"trailer identity length {len(ident_bytes)} != FKB symbol "
            f"{bindings.trailer_symbol_id!r} size {bindings.trailer_binding.size}"
        )
    encode_tail_banner(
        version,
        prefix=bindings.tail_banner_prefix,
        expected_len=bindings.tail_banner_len,
    )
    pkg_module_name = module_name_for_version(version, template=bindings.module_name_template)

    # Guard CRC16 neighborhood eagerly when a baseline image is loaded in BuildContext
    loaded_image = (
        context.base_image if context.base_image is not None else context.stock_image
    )
    if loaded_image is not None:
        crc_off = context.profile.to_file_offset(bindings.crc16_binding.address)
        crc_sz = bindings.crc16_binding.size
        if crc_off + crc_sz <= len(loaded_image):
            actual_crc = loaded_image[crc_off : crc_off + crc_sz].hex()
            if actual_crc != bindings.expected_crc16_hex:
                raise ValueError(
                    f"CRC16 neighborhood ({bindings.crc16_symbol_id}) mismatch at {crc_off:#x}: "
                    f"expected {bindings.expected_crc16_hex}, got {actual_crc}"
                )

    revision = resolve_modfusion_revision(context.repo_root)
    prov = Provenance(
        source_project="z8-modfusion",
        source_type=ModificationSourceType.MODFUSION_NATIVE,
        source_revision=revision,
        source_repository="https://github.com/GoldJohnKing/z8-modfusion",
        license="AGPL-3.0-only",
        analysis_references=("firmware/nikon-z8/structures/identity.yaml",),
        evidence_ids=("ev.r32.symbols.static", "ev.stock.c311.identity"),
        notes="ModFusion native 5-site firmware identity and terminal Build ID stamp",
    )

    expected_preimages = {
        bindings.crc16_symbol_id: bindings.expected_crc16_hex,
    }

    return [
        Modification(
            modification_id=f"{FEATURE_ID}.terminal_stamp",
            feature_id=FEATURE_ID,
            source_type=ModificationSourceType.MODFUSION_NATIVE,
            capability_ids=(FEATURE_ID,),
            executable=True,
            after_all_writes=True,
            target=TargetSpec(
                method=LocatorMethod.SEMANTIC_SYMBOL.value,
                symbol_id=bindings.build_id_symbol_id,
                size=bindings.build_id_binding.size,
                expected_profile=context.profile.profile_id,
            ),
            operation=FirmwareIdentityModification(
                firmware_version=version,
                package_module_name=pkg_module_name,
                compute_build_id_last=True,
                guard_crc16_neighborhood=True,
                expected_preimages=expected_preimages,
                after_all_writes=True,
                stamp_tail_banner=True,
            ),
            preconditions=(
                f"symbol:{bindings.crc16_symbol_id}=={bindings.expected_crc16_hex}",
                f"symbol:{bindings.public_version_symbol_id}",
                f"symbol:{bindings.runtime_symbol_id}",
                f"symbol:{bindings.trailer_symbol_id}",
                f"symbol:{bindings.build_id_symbol_id}",
                f"build_id_flag:{bindings.build_id_flag:#x}",
                f"tail_banner:{bindings.tail_banner_prefix}:{bindings.tail_banner_len}",
            ),
            postconditions=(
                "build-id-self-consistent",
                f"identity.version=={version}",
                f"package_module_name=={pkg_module_name}",
            ),
            constraints=("capability:aarch64",),
            conflict_policy="OVERRIDE",
            provenance=prov,
            verification=(
                "build-id-self-consistent",
                "crc16-neighborhood-preserved",
                "identity-sites-match-target-version",
            ),
            priority=1000,
            tag="native.identity:terminal",
        )
    ]


def get_tests() -> list[TestSpec]:
    return [
        TestSpec(
            test_id="native.identity.five_site_and_build_id",
            feature_id=FEATURE_ID,
            level=ValidationLevel.V1,
            applies_to_profiles=("nikon-z8-c3.11-stock", "nikon-z8-c3.11-fenestra-r32"),
            fixture_type="static",
            scope_tags=("identity", "build-id", "crc16"),
            assertions=(
                "pub-ver-words-encoded",
                "runtime-trailer-tail-banner-encoded",
                "build-id-computed-last",
                "crc16-neighborhood-preserved",
            ),
        )
    ]
