"""Semantic & binary TargetLocator with fail-closed uniqueness, evidence, and preimage checks."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from ..core.artifacts import Address, AddressSpace
from ..core.ids import sha256_bytes
from .structures import KnowledgeBase


class LocatorError(RuntimeError):
    """Fail-closed error raised when a target cannot be uniquely and reliably located."""


class LocatorMethod(StrEnum):
    EXACT_ADDRESS = "EXACT_ADDRESS"
    BYTE_SIGNATURE = "BYTE_SIGNATURE"
    INSTRUCTION_PATTERN = "INSTRUCTION_PATTERN"
    CONTROL_FLOW = "CONTROL_FLOW"
    SEMANTIC_SYMBOL = "SEMANTIC_SYMBOL"
    STRUCTURE_FIELD = "STRUCTURE_FIELD"


@dataclass(frozen=True)
class ResolvedTarget:
    """Verified, profile-bound target resolution result."""

    symbol_id: str | None
    address_space: str
    offset: int
    size: int
    locator_method: str
    confidence: float
    evidence_ids: tuple[str, ...] = ()
    preimage_sha256: str = ""
    profile_id: str = ""
    locator_version: str = "1.0.0"

    @property
    def end(self) -> int:
        return self.offset + self.size

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol_id": self.symbol_id,
            "address_space": self.address_space,
            "offset": hex(self.offset),
            "size": self.size,
            "locator_method": self.locator_method,
            "confidence": self.confidence,
            "evidence_ids": list(self.evidence_ids),
            "preimage_sha256": self.preimage_sha256,
            "profile_id": self.profile_id,
            "locator_version": self.locator_version,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResolvedTarget:
        raw_off = data["offset"]
        off = int(raw_off, 0) if isinstance(raw_off, str) else int(raw_off)
        return cls(
            symbol_id=data.get("symbol_id"),
            address_space=str(data["address_space"]),
            offset=off,
            size=int(data["size"]),
            locator_method=str(data["locator_method"]),
            confidence=float(data["confidence"]),
            evidence_ids=tuple(data.get("evidence_ids") or ()),
            preimage_sha256=str(data.get("preimage_sha256", "")),
            profile_id=str(data.get("profile_id", "")),
            locator_version=str(data.get("locator_version", "1.0.0")),
        )


def _normalize_expected_bytes(
    expected_bytes: bytes | None,
    expected_preimage_hex: str | None,
) -> bytes | None:
    if expected_preimage_hex is not None:
        from_hex = bytes.fromhex(expected_preimage_hex.replace(" ", ""))
        if expected_bytes is not None and expected_bytes != from_hex:
            raise LocatorError("conflicting expected_bytes and expected_preimage_hex provided")
        return from_hex
    return expected_bytes


def _find_all_byte_matches(image: bytes, pattern: bytes, mask: bytes | None = None) -> list[int]:
    """Find every match offset of `pattern` (optionally masked) in `image`."""
    if not pattern:
        raise LocatorError("byte signature pattern cannot be empty")
    if mask is None:
        hits: list[int] = []
        start = 0
        while True:
            idx = image.find(pattern, start)
            if idx < 0:
                break
            hits.append(idx)
            start = idx + 1
        return hits
    if len(mask) != len(pattern):
        raise LocatorError("byte signature mask length must match pattern length")
    plen = len(pattern)
    hits = []
    # Anchor on first 0xFF byte if available to speed up masked scans
    anchor = next((i for i, m in enumerate(mask) if m == 0xFF), None)
    if anchor is not None:
        anchor_byte = pattern[anchor : anchor + 1]
        pos = anchor
        limit = len(image) - plen + anchor
        while pos <= limit:
            idx = image.find(anchor_byte, pos, limit + 1)
            if idx < 0:
                break
            base = idx - anchor
            if all((image[base + j] & mask[j]) == (pattern[j] & mask[j]) for j in range(plen)):
                hits.append(base)
            pos = idx + 1
        return hits
    for base in range(len(image) - plen + 1):
        if all((image[base + j] & mask[j]) == (pattern[j] & mask[j]) for j in range(plen)):
            hits.append(base)
    return hits


def _decode_arm64_branch_target(word: int, pc: int) -> int | None:
    op = (word >> 26) & 0x3F
    if op not in (0x05, 0x25):
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc + imm * 4


@dataclass
class TargetLocator:
    """Resolves target specifications into verified ResolvedTargets.

    Enforces fail-closed rules across all 6 locator methods:
    1. Never silently picks the first of multiple matches.
    2. Fails when match count == 0.
    3. Fails when match count > 1 (ambiguous).
    4. Verifies preimage bytes / hex / SHA-256 whenever `image` is provided.
    5. Rejects unverified symbols when `require_verified=True`.
    6. Stamps profile_id and locator_version on every result.
    """

    knowledge: KnowledgeBase
    locator_version: str = "1.0.0"

    def _check_preimage(
        self,
        image: bytes | None,
        file_offset: int,
        size: int,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
        allow_append: bool = False,
    ) -> str:
        if size < 0:
            raise LocatorError(f"resolved target size must be non-negative, got {size}")
        exp_b = _normalize_expected_bytes(expected_bytes, expected_preimage_hex)
        if image is None:
            if exp_b is not None:
                if len(exp_b) != size:
                    raise LocatorError(
                        f"expected preimage length {len(exp_b)} does not match size {size}"
                    )
                return sha256_bytes(exp_b)
            return expected_sha256 or ""
        if allow_append and file_offset >= len(image):
            if exp_b is not None and exp_b != b"":
                raise LocatorError(
                    f"append target at {file_offset:#x} cannot satisfy non-empty expected preimage"
                )
            if expected_sha256 is not None and expected_sha256.lower() != sha256_bytes(b""):
                raise LocatorError(
                    f"append target at {file_offset:#x} preimage sha256 mismatch"
                )
            return sha256_bytes(b"")
        if file_offset < 0 or file_offset + size > len(image):
            raise LocatorError(
                f"resolved range [{file_offset:#x}, {file_offset + size:#x}) "
                f"out of image bounds ({len(image):#x})"
            )
        actual = image[file_offset : file_offset + size]
        actual_sha = sha256_bytes(actual)
        if exp_b is not None and actual != exp_b:
            raise LocatorError(
                f"preimage mismatch at file offset {file_offset:#x}: "
                f"expected {exp_b.hex()[:32]} got {actual.hex()[:32]}"
            )
        if expected_sha256 is not None and actual_sha.lower() != expected_sha256.lower():
            raise LocatorError(
                f"preimage sha256 mismatch at file offset {file_offset:#x}: "
                f"expected {expected_sha256} got {actual_sha}"
            )
        return actual_sha

    def resolve_exact_address(
        self,
        address: Address,
        size: int,
        image: bytes | None = None,
        *,
        expected_profile: str | None = None,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
        symbol_id: str | None = None,
        evidence_ids: tuple[str, ...] = (),
        allow_append: bool = False,
    ) -> ResolvedTarget:
        prof = self.knowledge.profile
        if expected_profile is not None and expected_profile != prof.profile_id:
            raise LocatorError(
                f"EXACT_ADDRESS requires profile {expected_profile!r}, active profile is {prof.profile_id!r}"
            )
        file_off = prof.to_file_offset(address)
        pre_sha = self._check_preimage(
            image,
            file_off,
            size,
            expected_bytes=expected_bytes,
            expected_preimage_hex=expected_preimage_hex,
            expected_sha256=expected_sha256,
            allow_append=allow_append,
        )
        return ResolvedTarget(
            symbol_id=symbol_id,
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=file_off,
            size=size,
            locator_method=LocatorMethod.EXACT_ADDRESS.value,
            confidence=1.0,
            evidence_ids=evidence_ids,
            preimage_sha256=pre_sha,
            profile_id=prof.profile_id,
            locator_version=self.locator_version,
        )

    def resolve_symbol(
        self,
        symbol_id: str,
        image: bytes | None = None,
        *,
        offset_delta: int = 0,
        size_override: int | None = None,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
        require_verified: bool = True,
        allow_partial: bool = False,
    ) -> ResolvedTarget:
        prof = self.knowledge.profile
        try:
            sym = self.knowledge.symbols.get(symbol_id)
        except KeyError as exc:
            raise LocatorError(f"semantic symbol not found in FKB: {symbol_id!r}") from exc

        caller_exp_b = _normalize_expected_bytes(expected_bytes, expected_preimage_hex)
        binding = sym.address_for(prof.profile_id)
        if binding is not None:
            if require_verified:
                try:
                    binding = sym.require_verified_address(
                        prof.profile_id, allow_partial=allow_partial
                    )
                except ValueError as exc:
                    raise LocatorError(str(exc)) from exc
            file_off = prof.to_file_offset(binding.address) + offset_delta
            size = size_override if size_override is not None else binding.size
            exp_b = caller_exp_b
            if exp_b is None and offset_delta == 0 and binding.expected_bytes_hex:
                exp_b = bytes.fromhex(binding.expected_bytes_hex)
            exp_sha = expected_sha256 or (binding.expected_sha256 if offset_delta == 0 else None)
            pre_sha = self._check_preimage(
                image, file_off, size, expected_bytes=exp_b, expected_sha256=exp_sha
            )
            ev_ids = binding.evidence_refs or sym.evidence_references
            return ResolvedTarget(
                symbol_id=symbol_id,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=file_off,
                size=size,
                locator_method=LocatorMethod.SEMANTIC_SYMBOL.value,
                confidence=1.0,
                evidence_ids=ev_ids,
                preimage_sha256=pre_sha,
                profile_id=prof.profile_id,
                locator_version=self.locator_version,
            )

        # Fallback to symbol signature only if image is available and evidence policy allows it
        if image is not None and sym.signatures:
            if require_verified and not sym.is_executable_evidence(allow_partial=allow_partial):
                raise LocatorError(
                    f"semantic symbol {symbol_id!r} has non-executable "
                    f"evidence_status={sym.evidence_status.value!r} for signature fallback"
                )
            for sig in sym.signatures:
                if sig.method == LocatorMethod.BYTE_SIGNATURE.value:
                    pattern = bytes.fromhex(sig.pattern.replace(" ", ""))
                    mask = bytes.fromhex(sig.mask.replace(" ", "")) if sig.mask else None
                    return self.resolve_byte_signature(
                        pattern,
                        image,
                        mask=mask,
                        size=size_override or len(pattern),
                        symbol_id=symbol_id,
                        confidence=sig.confidence,
                        offset_delta=offset_delta,
                        expected_bytes=caller_exp_b,
                        expected_sha256=expected_sha256,
                    )

        raise LocatorError(
            f"semantic symbol {symbol_id!r} has no verified address for profile {prof.profile_id!r}"
        )

    def resolve_byte_signature(
        self,
        pattern: bytes,
        image: bytes,
        *,
        mask: bytes | None = None,
        size: int | None = None,
        symbol_id: str | None = None,
        confidence: float = 0.98,
        offset_delta: int = 0,
        search_range: tuple[int, int] | None = None,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
    ) -> ResolvedTarget:
        if search_range is not None:
            lo, hi = search_range
            if lo < 0 or hi > len(image) or lo >= hi:
                raise LocatorError(f"invalid byte signature search range [{lo:#x}, {hi:#x})")
            view = image[lo:hi]
            base_off = lo
        else:
            view = image
            base_off = 0
        hits = [base_off + h for h in _find_all_byte_matches(view, pattern, mask=mask)]
        if len(hits) == 0:
            raise LocatorError(
                f"BYTE_SIGNATURE matched 0 locations (symbol={symbol_id!r}, pattern={pattern.hex()[:32]})"
            )
        if len(hits) > 1:
            raise LocatorError(
                f"BYTE_SIGNATURE ambiguous: matched {len(hits)} locations "
                f"({[hex(h) for h in hits[:5]]}) for symbol={symbol_id!r}"
            )
        off = hits[0] + offset_delta
        sz = size if size is not None else len(pattern)
        pre_sha = self._check_preimage(
            image,
            off,
            sz,
            expected_bytes=expected_bytes,
            expected_preimage_hex=expected_preimage_hex,
            expected_sha256=expected_sha256,
        )
        return ResolvedTarget(
            symbol_id=symbol_id,
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=off,
            size=sz,
            locator_method=LocatorMethod.BYTE_SIGNATURE.value,
            confidence=confidence,
            preimage_sha256=pre_sha,
            profile_id=self.knowledge.profile.profile_id,
            locator_version=self.locator_version,
        )

    def resolve_instruction_pattern(
        self,
        mnemonics: list[tuple[str, str | None]],
        image: bytes,
        *,
        search_range: tuple[int, int],
        symbol_id: str | None = None,
        confidence: float = 0.95,
        offset_delta: int = 0,
        size: int | None = None,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
    ) -> ResolvedTarget:
        """Locate a unique ARM64 instruction sequence inside `search_range`."""
        import capstone

        if not mnemonics:
            raise LocatorError("instruction pattern cannot be empty")
        lo, hi = search_range
        if lo < 0 or hi > len(image) or lo >= hi:
            raise LocatorError(f"invalid instruction search range [{lo:#x}, {hi:#x})")
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
        va_base = self.knowledge.profile.main_va_base()
        decoded: list[tuple[int, str, str]] = []
        for off in range(lo, hi - 3, 4):
            ins = next(md.disasm(image[off : off + 4], va_base + off), None)
            if ins is not None:
                decoded.append((off, ins.mnemonic, ins.op_str))
            else:
                decoded.append((off, "", ""))

        plen = len(mnemonics)
        hits: list[int] = []
        for i in range(len(decoded) - plen + 1):
            ok = True
            for j, (want_m, want_op) in enumerate(mnemonics):
                _off, got_m, got_op = decoded[i + j]
                if got_m != want_m:
                    ok = False
                    break
                if want_op is not None and got_op != want_op:
                    ok = False
                    break
            if ok:
                hits.append(decoded[i][0])

        if len(hits) == 0:
            raise LocatorError(f"INSTRUCTION_PATTERN matched 0 sites in [{lo:#x}, {hi:#x})")
        if len(hits) > 1:
            raise LocatorError(
                f"INSTRUCTION_PATTERN ambiguous: {len(hits)} hits ({[hex(h) for h in hits[:5]]})"
            )
        off = hits[0] + offset_delta
        sz = size if size is not None else plen * 4
        pre_sha = self._check_preimage(
            image,
            off,
            sz,
            expected_bytes=expected_bytes,
            expected_preimage_hex=expected_preimage_hex,
            expected_sha256=expected_sha256,
        )
        return ResolvedTarget(
            symbol_id=symbol_id,
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=off,
            size=sz,
            locator_method=LocatorMethod.INSTRUCTION_PATTERN.value,
            confidence=confidence,
            preimage_sha256=pre_sha,
            profile_id=self.knowledge.profile.profile_id,
            locator_version=self.locator_version,
        )

    def resolve_control_flow(
        self,
        caller_symbol_id: str,
        image: bytes,
        *,
        expected_target_symbol_id: str | None = None,
        scan_bytes: int = 0x100,
        size: int = 4,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
        require_verified: bool = True,
    ) -> ResolvedTarget:
        """Follow a unique b/bl branch from `caller_symbol_id` within `scan_bytes`."""
        caller = self.resolve_symbol(
            caller_symbol_id, image=image, require_verified=require_verified
        )
        va_base = self.knowledge.profile.main_va_base()
        expected_va: int | None = None
        if expected_target_symbol_id is not None:
            tgt_rt = self.resolve_symbol(
                expected_target_symbol_id, image=image, require_verified=require_verified
            )
            expected_va = va_base + tgt_rt.offset

        hits: list[tuple[int, int]] = []
        end = min(len(image), caller.offset + scan_bytes)
        for off in range(caller.offset, end - 3, 4):
            word = struct.unpack_from("<I", image, off)[0]
            tgt = _decode_arm64_branch_target(word, va_base + off)
            if tgt is None:
                continue
            if expected_va is None or tgt == expected_va:
                hits.append((off, tgt))

        if len(hits) == 0:
            raise LocatorError(
                f"CONTROL_FLOW from {caller_symbol_id!r} found 0 matching branches"
            )
        if len(hits) > 1:
            raise LocatorError(
                f"CONTROL_FLOW from {caller_symbol_id!r} ambiguous: {len(hits)} matching branches"
            )
        branch_off, target_va = hits[0]
        target_off = target_va - va_base
        pre_sha = self._check_preimage(
            image,
            target_off,
            size,
            expected_bytes=expected_bytes,
            expected_preimage_hex=expected_preimage_hex,
            expected_sha256=expected_sha256,
        )
        return ResolvedTarget(
            symbol_id=expected_target_symbol_id,
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=target_off,
            size=size,
            locator_method=LocatorMethod.CONTROL_FLOW.value,
            confidence=0.95,
            evidence_ids=(f"branch_from:{caller_symbol_id}@{branch_off:#x}",),
            preimage_sha256=pre_sha,
            profile_id=self.knowledge.profile.profile_id,
            locator_version=self.locator_version,
        )

    def resolve_structure_field(
        self,
        structure_id: str,
        field_name: str,
        image: bytes | None = None,
        *,
        entry_index: int = 0,
        base_symbol_id: str | None = None,
        expected_bytes: bytes | None = None,
        expected_preimage_hex: str | None = None,
        expected_sha256: str | None = None,
        require_verified: bool = True,
    ) -> ResolvedTarget:
        """Resolve a specific field of a StructureDef (optionally indexed in a table)."""
        if entry_index < 0:
            raise LocatorError(f"structure entry_index must be non-negative, got {entry_index}")
        if structure_id not in self.knowledge.structures:
            raise LocatorError(f"unknown structure in FKB: {structure_id!r}")
        sdef = self.knowledge.structures[structure_id]
        try:
            fdef = sdef.get_field(field_name)
        except KeyError as exc:
            raise LocatorError(str(exc)) from exc
        base_sym = base_symbol_id or sdef.base_symbol
        if not base_sym:
            raise LocatorError(
                f"structure {structure_id!r} has no base_symbol and none was provided"
            )
        base_rt = self.resolve_symbol(base_sym, image=image, require_verified=require_verified)
        off = base_rt.offset + entry_index * sdef.size + fdef.offset
        pre_sha = self._check_preimage(
            image,
            off,
            fdef.size,
            expected_bytes=expected_bytes,
            expected_preimage_hex=expected_preimage_hex,
            expected_sha256=expected_sha256,
        )
        return ResolvedTarget(
            symbol_id=f"{structure_id}.{field_name}",
            address_space=AddressSpace.FILE_OFFSET.value,
            offset=off,
            size=fdef.size,
            locator_method=LocatorMethod.STRUCTURE_FIELD.value,
            confidence=1.0,
            evidence_ids=base_rt.evidence_ids,
            preimage_sha256=pre_sha,
            profile_id=self.knowledge.profile.profile_id,
            locator_version=self.locator_version,
        )
