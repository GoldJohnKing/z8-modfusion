"""Integration Composer: Extended Shooting Menu Banks persistence fix (carrier drop + toggle stub neutralization).

Self-contained ModFusion Next composer (ZERO imports from ``src/z8aio/``):
- Mandatory whenever ``spaf.single_point_subject_detection`` is enabled.
- Verifies exact ``CARRIER_NEW_BYTES`` on the 4 SPAF ``carrier_*`` patches
  (fail-closed on upstream drift or missing carrier entries) and drops them via
  ``superseded_mod_ids`` / ``supersedes`` so Nikon DS ``0x0200054B``
  (``0x4400B838``) and DS ``0x02001D76`` (``0x44013788``) keep stock/base bytes.
- Neutralizes the relocated ``arena_v35`` toggle stub acquire call at
  ``arena + 0x424``: asserts exact ``bl 0x41014524`` (resolved from FKB symbol
  ``nikon.settings.acquire`` at PC ``arena_va + 0x424``), replaces it with
  ``mov x0, xzr`` (``0xAA1F03E0``), emits an ``INTEGRATION_DERIVED``
  ``CodeRelocation`` superseding the pre-extbank ``arena`` and 4 carrier mods,
  and updates ``ctx.shared_state["spaf_working"]``.
"""

from __future__ import annotations

import struct
from dataclasses import replace
from typing import Any

from adapters.spaf.adapter import SpafHarvestData, SpafPatchData, SpafUnitData
from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.core.ids import sha256_bytes
from framework.integration.base import (
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.models import (
    Modification,
    Provenance,
    SemanticEffects,
    SemanticInvariants,
    TargetSpec,
)
from framework.modification.operations import CodeRelocation

from .spaf_relocation import (
    DEFAULT_VA_BASE,
    POLICY_SLOT_ARENA,
    UNIT_ALIGNMENT,
    SpafWorkingState,
)

INTEGRATION_FEATURE_ID = "integration.extbank_persistence"

# Nikon DS settings item descriptor table (0x4400A5C0, 0x18 bytes per entry)
EXTBANK_ITEM_ENTRY_VA = 0x4400B838  # DS 0x0200054B (Extended Shooting Menu Banks)
PHOTO_ITEM_ENTRY_VA = 0x44013788  # DS 0x02001D76 (photo-side settings entry)
ITEM_TABLE_VA = 0x4400A5C0
ITEM_ENTRY_LEN = 0x18

CARRIER_PATCH_TAGS: tuple[str, ...] = (
    "carrier_photo_storage",
    "carrier_photo_aux",
    "carrier_video_storage",
    "carrier_video_aux",
)

CARRIER_NEW_BYTES: dict[str, bytes] = {
    "carrier_photo_storage": bytes.fromhex("6c06a6020a000000"),  # 0xA02A6066C
    "carrier_photo_aux": bytes.fromhex("6cb6ec44"),  # 0x44ECB66C
    "carrier_video_storage": bytes.fromhex("7006a6020a000000"),  # 0xA02A60670
    "carrier_video_aux": bytes.fromhex("70b6ec44"),  # 0x44ECB670
}

STOCK_ITEM_FIELDS: dict[int, tuple[bytes, bytes]] = {
    PHOTO_ITEM_ENTRY_VA: (
        bytes.fromhex("f402d7030a000000"),  # storage 0xA03D702F4
        bytes.fromhex("c4930344"),  # defaults 0x440393C4
    ),
    EXTBANK_ITEM_ENTRY_VA: (
        bytes.fromhex("c881d4030a000000"),  # storage 0xA03D481C8
        bytes.fromhex("f0e30244"),  # defaults 0x4402E3F0
    ),
}

TOGGLE_STUB_ARENA_OFF = 0x3E0
ACQUIRE_BL_STUB_OFF = 0x44
ACQUIRE_SITE_ARENA_OFF = TOGGLE_STUB_ARENA_OFF + ACQUIRE_BL_STUB_OFF  # 0x424
SETTINGS_ACQUIRE_VA = 0x41014524
MOV_X0_XZR = 0xAA1F03E0  # mov x0, xzr


def _decode_bl(word: int, pc_va: int) -> int | None:
    """Decode target VA of an AArch64 ``bl`` instruction (strictly opcode 0x94)."""
    if (word & 0xFC000000) != 0x94000000:
        return None
    imm = word & 0x03FFFFFF
    if imm & 0x02000000:
        imm -= 0x04000000
    return pc_va + imm * 4


def drop_carrier_repoints(
    spaf: SpafHarvestData,
) -> tuple[SpafHarvestData, tuple[SpafPatchData, ...]]:
    """Verify exact ``CARRIER_NEW_BYTES`` and drop all 4 ``carrier_*`` patches."""
    dropped: list[SpafPatchData] = []
    kept: list[SpafPatchData] = []

    for p in spaf.patches:
        if p.name in CARRIER_PATCH_TAGS:
            expected = CARRIER_NEW_BYTES[p.name]
            if p.new != expected:
                raise IntegrationError(
                    f"carrier patch {p.name!r} bytes drifted from documented repoint: "
                    f"expected {expected.hex()} got {p.new.hex()}"
                )
            dropped.append(p)
        else:
            kept.append(p)

    got_names = {p.name for p in dropped}
    if len(dropped) != len(CARRIER_PATCH_TAGS) or got_names != set(CARRIER_PATCH_TAGS):
        missing = sorted(set(CARRIER_PATCH_TAGS) - got_names)
        raise IntegrationError(
            f"expected exactly the {len(CARRIER_PATCH_TAGS)} carrier patches "
            f"{CARRIER_PATCH_TAGS}, missing {missing}"
        )

    updated = replace(spaf, patches=tuple(kept), carrier_patches=())
    return updated, tuple(dropped)


def neutralize_toggle_stub(
    spaf: SpafHarvestData,
    *,
    settings_acquire_va: int = SETTINGS_ACQUIRE_VA,
) -> tuple[SpafHarvestData, dict[str, Any]]:
    """Replace ``bl settings_acquire_va`` at ``arena + 0x424`` with ``mov x0, xzr``."""
    arena = spaf.units["arena"]
    off = ACQUIRE_SITE_ARENA_OFF
    if off + 4 > len(arena.data):
        raise IntegrationError(
            f"arena unit too small ({len(arena.data)} B) for toggle stub site at +{off:#x}"
        )
    word = struct.unpack_from("<I", arena.data, off)[0]
    target = _decode_bl(word, arena.va + off)
    if target != settings_acquire_va:
        raise IntegrationError(
            f"toggle stub acquire site at arena+{off:#x} (VA {arena.va + off:#x}) does not bl "
            f"{settings_acquire_va:#x}: word {word:08x} -> "
            f"{hex(target) if target is not None else None}"
        )

    new_data = bytearray(arena.data)
    struct.pack_into("<I", new_data, off, MOV_X0_XZR)

    units = dict(spaf.units)
    units["arena"] = SpafUnitData(
        name=arena.name,
        file_offset=arena.file_offset,
        va=arena.va,
        data=bytes(new_data),
    )
    info = {
        "arena_off": hex(off),
        "va": hex(arena.va + off),
        "old_word": hex(word),
        "new_word": hex(MOV_X0_XZR),
        "acquire_target_va": hex(settings_acquire_va),
    }
    return replace(spaf, units=units), info


def verify_extbank_integrity(
    image: bytes,
    stock: bytes,
    arena_unit: SpafUnitData,
    *,
    va_base: int = DEFAULT_VA_BASE,
    extbank_va: int = EXTBANK_ITEM_ENTRY_VA,
    photo_va: int = PHOTO_ITEM_ENTRY_VA,
) -> None:
    """Verify both DS entries match stock bytes and ``arena + 0x424`` holds ``mov x0, xzr``."""
    expected_by_va = {
        photo_va: STOCK_ITEM_FIELDS[PHOTO_ITEM_ENTRY_VA],
        extbank_va: STOCK_ITEM_FIELDS[EXTBANK_ITEM_ENTRY_VA],
    }
    for entry_va, (storage_bytes, defaults_bytes) in expected_by_va.items():
        off = entry_va - va_base
        if off < 0 or off + ITEM_ENTRY_LEN > len(image) or off + ITEM_ENTRY_LEN > len(stock):
            raise IntegrationError(f"DS item entry {entry_va:#x} out of image bounds")
        fields = (
            bytes(image[off + 8 : off + 16]),
            bytes(image[off + 16 : off + 20]),
        )
        if fields != (storage_bytes, defaults_bytes):
            raise IntegrationError(
                f"DS item entry at {entry_va:#x} diverges from stock: "
                f"storage/defaults {tuple(f.hex() for f in fields)} != "
                f"({storage_bytes.hex()}, {defaults_bytes.hex()})"
            )
        if bytes(stock[off : off + ITEM_ENTRY_LEN]) != bytes(image[off : off + ITEM_ENTRY_LEN]):
            raise IntegrationError(
                f"DS item entry at {entry_va:#x} differs from stock in unexpected bytes"
            )

    stub_off = arena_unit.file_offset + ACQUIRE_SITE_ARENA_OFF
    if stub_off < 0 or stub_off + 4 > len(image):
        raise IntegrationError(f"arena toggle stub offset {stub_off:#x} out of image bounds")
    word = struct.unpack_from("<I", image, stub_off)[0]
    if word != MOV_X0_XZR:
        raise IntegrationError(
            f"toggle stub acquire site at arena+{ACQUIRE_SITE_ARENA_OFF:#x} is not mov x0, xzr: {word:08x}"
        )


def _resolve_symbol_va(ctx: IntegrationContext, symbol_id: str, fallback_va: int) -> int:
    if symbol_id in ctx.knowledge.symbols:
        sa = ctx.knowledge.symbols.get(symbol_id).address_for(ctx.profile.profile_id)
        if sa is not None:
            return ctx.profile.to_main_va(Address(sa.address.space, sa.address.value))
    return fallback_va


class ExtbankPersistenceComposer:
    """Drops SPAF's 4 DS carrier repoints and neutralizes ``arena + 0x424`` acquire call."""

    def __init__(self, spec: IntegrationSpec) -> None:
        self.spec = spec

    def is_applicable(self, ctx: IntegrationContext) -> bool:
        return self.spec.is_mandatory_for(ctx.enabled_features)

    def _provenance(self, ctx: IntegrationContext, notes: str) -> Provenance:
        return Provenance(
            source_project="z8-modfusion",
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            source_revision=resolve_modfusion_revision(ctx.repo_root),
            license="AGPL-3.0-only",
            analysis_references=self.spec.evidence_refs,
            notes=notes,
        )

    def compose(self, ctx: IntegrationContext) -> IntegrationOutcome:
        working = ctx.shared_state.get("spaf_working")
        if not isinstance(working, SpafWorkingState):
            raise IntegrationError(
                "extbank_persistence requires ctx.shared_state['spaf_working'] from spaf_relocation"
            )

        va_base = ctx.profile.main_va_base()
        acquire_va = _resolve_symbol_va(ctx, "nikon.settings.acquire", SETTINGS_ACQUIRE_VA)
        extbank_va = _resolve_symbol_va(ctx, "settings.ds.extbank_entry", EXTBANK_ITEM_ENTRY_VA)
        photo_va = _resolve_symbol_va(ctx, "settings.ds.photo_carrier_entry", PHOTO_ITEM_ENTRY_VA)

        # Verify baseline DS entries match stock bytes before dropping carriers
        if ctx.base_main is not None:
            expected_by_va = {
                photo_va: STOCK_ITEM_FIELDS[PHOTO_ITEM_ENTRY_VA],
                extbank_va: STOCK_ITEM_FIELDS[EXTBANK_ITEM_ENTRY_VA],
            }
            for entry_va, (storage_bytes, defaults_bytes) in expected_by_va.items():
                off = entry_va - va_base
                if off < 0 or off + ITEM_ENTRY_LEN > len(ctx.base_main):
                    raise IntegrationError(f"DS item entry {entry_va:#x} out of base_main bounds")
                got_storage = bytes(ctx.base_main[off + 8 : off + 16])
                got_defaults = bytes(ctx.base_main[off + 16 : off + 20])
                if (got_storage, got_defaults) != (storage_bytes, defaults_bytes):
                    raise IntegrationError(
                        f"base_main DS item entry at {entry_va:#x} diverges from stock: "
                        f"({got_storage.hex()}, {got_defaults.hex()})"
                    )
                if ctx.stock_main is not None and (
                    bytes(ctx.base_main[off : off + ITEM_ENTRY_LEN])
                    != bytes(ctx.stock_main[off : off + ITEM_ENTRY_LEN])
                ):
                    raise IntegrationError(
                        f"base_main DS item entry at {entry_va:#x} differs from stock_main"
                    )

        # Step 1: Verify and drop the exact 4 carrier_* patches
        harvest_no_carriers, dropped_carriers = drop_carrier_repoints(working.harvest)

        # Step 2: Neutralize arena+0x424 (bl 0x41014524 -> mov x0, xzr)
        neutralized_harvest, stub_info = neutralize_toggle_stub(
            harvest_no_carriers, settings_acquire_va=acquire_va
        )
        new_arena = neutralized_harvest.units["arena"]
        orig_arena_va = working.original_harvest.units["arena"].va

        # Collect superseded modification IDs: pre-extbank arena mod + 4 carrier patch mods
        prior_arena_mod_id = working.unit_mod_ids["arena"]
        carrier_mod_ids: list[str] = []
        for cp in dropped_carriers:
            mid = working.patch_mod_ids.get(cp.name, f"spaf.patch.{cp.name}")
            carrier_mod_ids.append(mid)
            orig_mid = f"spaf.patch.{cp.name}"
            if orig_mid != mid:
                carrier_mod_ids.append(orig_mid)

        superseded_ids = (prior_arena_mod_id, *carrier_mod_ids)
        arena_mod_id = f"{INTEGRATION_FEATURE_ID}.unit.arena_v35"
        zero_sha = sha256_bytes(b"\x00" * new_arena.size)
        cap_ids = (self.spec.capability_id,) if self.spec.capability_id else ()

        arena_mod = Modification(
            modification_id=arena_mod_id,
            feature_id=INTEGRATION_FEATURE_ID,
            target=TargetSpec.from_main_va(
                new_arena.va,
                new_arena.size,
                expected_preimage_sha256=zero_sha,
                symbol_id=POLICY_SLOT_ARENA,
            ),
            operation=CodeRelocation(
                unit_name="arena_v35",
                old_base_va=orig_arena_va,
                new_base_va=new_arena.va,
                resource_id=POLICY_SLOT_ARENA,
                code_hex=new_arena.data.hex(),
                relocated_refs_count=1,
                alignment=UNIT_ALIGNMENT,
                has_embedded_data=True,
            ),
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            capability_ids=cap_ids,
            supersedes=superseded_ids,
            provenance=self._provenance(
                ctx,
                (
                    f"Dropped 4 SPAF carrier_* DS repoints (preserving DS 0x0200054B @ {extbank_va:#x} "
                    f"& DS 0x02001D76 @ {photo_va:#x}) and neutralized arena+{ACQUIRE_SITE_ARENA_OFF:#x} "
                    f"({stub_info['old_word']} -> {stub_info['new_word']})"
                ),
            ),
            effects=SemanticEffects(
                requires_persistence_of=("settings.storage.entry_table",),
            ),
            invariants=SemanticInvariants(
                preserves=("settings.persistence", "settings.extbank.persistence"),
            ),
            priority=135,
            tag="integration:extbank_persistence:unit:arena",
            resolved_target=ResolvedTarget(
                symbol_id=POLICY_SLOT_ARENA,
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=new_arena.file_offset,
                size=new_arena.size,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                preimage_sha256=zero_sha,
                profile_id=ctx.profile.profile_id,
            ),
        )

        # Update shared working state so downstream composers & audits see neutralized arena
        working.harvest = neutralized_harvest
        working.unit_mod_ids["arena"] = arena_mod_id
        working.dropped_patch_names.update(cp.name for cp in dropped_carriers)

        if ctx.base_main is not None or ctx.stock_main is not None:
            preview = ctx.ensure_working_preview()
            if new_arena.end <= len(preview):
                preview[new_arena.file_offset : new_arena.end] = new_arena.data

        dropped_carrier_records = [
            {"offset": hex(cp.offset), "va": hex(cp.va), "len": cp.size, "tag": cp.name}
            for cp in dropped_carriers
        ]
        ctx.shared_state["extbank_neutralized"] = {
            **stub_info,
            "dropped_carriers": dropped_carrier_records,
        }

        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=(arena_mod,),
            superseded_mod_ids=superseded_ids,
            notes=(
                f"dropped 4 SPAF carrier_* patches preserving DS 0x0200054B ({extbank_va:#x}) and DS 0x02001D76 ({photo_va:#x})",
                f"neutralized arena+{ACQUIRE_SITE_ARENA_OFF:#x} ({stub_info['va']}): {stub_info['old_word']} -> mov x0, xzr ({stub_info['new_word']})",
            ),
            audit_metadata={
                "dropped_carriers": dropped_carrier_records,
                "toggle_stub_neutralized": stub_info,
                "ds_entries_preserved": [hex(photo_va), hex(extbank_va)],
            },
        )


def create_composer(spec: IntegrationSpec) -> ExtbankPersistenceComposer:
    """Factory used by IntegrationEngine to instantiate ``ExtbankPersistenceComposer``."""
    return ExtbankPersistenceComposer(spec)
