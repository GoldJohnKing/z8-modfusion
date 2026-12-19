"""Integration Composer: SPAF menu site verification, 32-hook passthrough filter, and Language35 preservation.

Self-contained ModFusion Next composer (ZERO imports from ``src/z8aio/``):
- Verifies Fenestra r32 base preserves pure stock bytes at ``0x403DB694`` (+64 B)
  and ``0x403AF53C`` (+0x2000 B).
- Verifies all 8 SPAF menu ``ASSET_RANGES`` have zero overlap with Fenestra base
  diff intervals and byte-for-byte match stock in ``base_main``.
- Verifies SPAF's 33 hooks consist of exactly 1 kept hook at ``0x4032E130`` plus
  32 Fenestra-lite passthrough stub hooks whose target instructions in ``core_lite``
  match all 8 ``PASSTHROUGH_STUB_SIGNATURES``.
- Marks the 32 passthrough hook modifications and SPAF's ``Language35`` directory
  pointer (``0x4327C6B8``) as superseded/dropped so Fenestra r32 owns full menus
  and ``Language35`` without byte collision.
"""

from __future__ import annotations

import struct
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from adapters.spaf.adapter import SpafHarvestData, SpafHookData, SpafSpanData
from framework.conflict.models import BaseWriteInterval
from framework.core.artifacts import Address, AddressSpace, ModificationSourceType
from framework.integration.base import (
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from framework.knowledge.locator import LocatorMethod, ResolvedTarget
from framework.modification.models import Modification, Provenance, TargetSpec
from framework.modification.operations import ByteWrite, ConditionalModification

from .spaf_relocation import DEFAULT_VA_BASE, SpafWorkingState, decode_branch_target

INTEGRATION_FEATURE_ID = "integration.spaf_menu_filter"

MENU_PAGE_SITE = 0x403DB694
MENU_PAGE_WINDOW = 64  # 16 stock ARM64 instructions
MENU_NAV_SITE = 0x403AF53C
STOCK_BODY_WINDOW = 0x2000  # verified pure stock menu_navigate body

KEEP_HOOK_SITE = 0x4032E130
LANGUAGE35_DIR_VA = 0x4327C6B8
LANGUAGE35_DIR_LEN = 8
EXPECTED_PASSTHROUGH_COUNT = 32

# 8 passthrough stub signatures inside core_lite.bin (little-endian u32 words, 32 hooks total)
PASSTHROUGH_STUB_SIGNATURES: dict[int, tuple[int, ...]] = {
    0x000: (0x7100181F, 0x54000069, 0xAA1F03E0, 0xD65F03C0),  # fx_z8_menu_page (1)
    0x0C8: (0x14000124,),  # fx_z8_menu_navigate (1)
    0x0CC: (0x1400011B,),  # fx_z8_system_dispatch (1)
    0x0D0: (0x90000008, 0xF942F101, 0xD61F0020),  # fx_native_ui_poll_native (5)
    0x0DC: (0x90000008, 0xF942F500, 0xD61F0000),  # fx_native_ui_wait_native (5)
    0x0E8: (0xD503201F, 0x10002461, 0xAA1F03E0, 0xAA1F03E2),  # fx_z8_font_enter (9)
    0x100: (0xD503201F, 0x100023A1, 0xAA1F03E0, 0x14000041),  # fx_z8_font_leave (9)
    0x110: (0xAA0203E4, 0xAA0103E3, 0xD503201F, 0x100022E1),  # fx_z8_font_line_metrics (1)
}

# 8 SPAF menu asset ranges verified to have zero overlap with Fenestra r32 base
ASSET_RANGES: tuple[tuple[int, int, str], ...] = (
    (0x43279498, 5564, "checkbox page data"),
    (0x43A99DD8, 4224, "custom96 row table"),
    (0x43A9AE58, 768, "custom96 event pointer table"),
    (0x44D69D08, 8, "photo custom state callbacks"),
    (0x44D69D30, 8, "photo custom state page"),
    (0x44D69F48, 8, "video custom state callbacks"),
    (0x44D69F70, 8, "video custom state page"),
    (0x43ACDAF0, 0x43AD5770 - 0x43ACDAF0, "row event record region"),
)


@dataclass
class MenuDispositions:
    """Verified evidence for menu site purity, 32-hook stub filter, and Language35 drop."""

    keep_site: int = KEEP_HOOK_SITE
    dropped_sites: tuple[int, ...] = ()
    dropped_hook_indices: tuple[int, ...] = ()
    language35_span_index: int | None = None
    language35_va: int = LANGUAGE35_DIR_VA
    evidence: dict[str, Any] = field(default_factory=dict)


def _interval_file_bounds(
    iv: BaseWriteInterval, va_base: int
) -> tuple[int, int]:
    space = AddressSpace.normalize(iv.address_space)
    if space == AddressSpace.FILE_OFFSET.value:
        return iv.offset_start, iv.offset_end
    if space == AddressSpace.MAIN_VA.value:
        return iv.offset_start - va_base, iv.offset_end - va_base
    return iv.offset_start, iv.offset_end


def derive_menu_dispositions(
    base_main: bytes,
    stock_main: bytes,
    spaf: SpafHarvestData,
    *,
    va_base: int = DEFAULT_VA_BASE,
    base_intervals: Sequence[BaseWriteInterval] = (),
    menu_page_va: int = MENU_PAGE_SITE,
    menu_nav_va: int = MENU_NAV_SITE,
    keep_hook_va: int = KEEP_HOOK_SITE,
    language35_va: int = LANGUAGE35_DIR_VA,
) -> MenuDispositions:
    """Verify menu purity, zero overlap across 8 asset ranges, 32 stub hooks, and Language35."""
    disp = MenuDispositions(keep_site=keep_hook_va, language35_va=language35_va)

    # 1) Verify menu_page (+64 B) and menu_navigate (+0x2000 B) match stock byte-for-byte
    page_lo = menu_page_va - va_base
    if page_lo < 0 or page_lo + MENU_PAGE_WINDOW > len(base_main) or page_lo + MENU_PAGE_WINDOW > len(stock_main):
        raise IntegrationError(
            f"menu_page window {menu_page_va:#x}+{MENU_PAGE_WINDOW}B out of image bounds"
        )
    if base_main[page_lo : page_lo + MENU_PAGE_WINDOW] != stock_main[page_lo : page_lo + MENU_PAGE_WINDOW]:
        raise IntegrationError(
            f"base {menu_page_va:#x}+{MENU_PAGE_WINDOW}B diverges from stock"
        )

    nav_lo = menu_nav_va - va_base
    if nav_lo < 0 or nav_lo + STOCK_BODY_WINDOW > len(base_main) or nav_lo + STOCK_BODY_WINDOW > len(stock_main):
        raise IntegrationError(
            f"menu_navigate window {menu_nav_va:#x}+{STOCK_BODY_WINDOW:#x} out of image bounds"
        )
    if base_main[nav_lo : nav_lo + STOCK_BODY_WINDOW] != stock_main[nav_lo : nav_lo + STOCK_BODY_WINDOW]:
        raise IntegrationError(
            f"base {menu_nav_va:#x}+{STOCK_BODY_WINDOW:#x} diverges from stock"
        )

    disp.evidence["menu_sites"] = {
        "menu_page_va": hex(menu_page_va),
        "menu_page_len": MENU_PAGE_WINDOW,
        "menu_nav_va": hex(menu_nav_va),
        "menu_nav_len": STOCK_BODY_WINDOW,
        "match_stock": True,
    }

    # 2) Verify all 8 SPAF menu ASSET_RANGES have zero overlap with base diffs & base_intervals
    iv_bounds = [_interval_file_bounds(iv, va_base) for iv in base_intervals]
    for asset_va, asset_len, asset_name in ASSET_RANGES:
        lo = asset_va - va_base
        hi = lo + asset_len
        if lo < 0 or hi > len(base_main) or hi > len(stock_main):
            raise IntegrationError(
                f"SPAF menu asset {asset_name!r} [{asset_va:#x}, {asset_va + asset_len:#x}) out of bounds"
            )
        if base_main[lo:hi] != stock_main[lo:hi]:
            raise IntegrationError(
                f"base_main diverges from stock inside SPAF menu asset {asset_name!r} at {asset_va:#x}"
            )
        overlap_count = sum(1 for iv_lo, iv_hi in iv_bounds if iv_lo < hi and lo < iv_hi)
        if overlap_count > 0:
            raise IntegrationError(
                f"Fenestra base_intervals overlap SPAF menu asset {asset_name!r} at {asset_va:#x} "
                f"({overlap_count} interval(s))"
            )

    disp.evidence["assets"] = {
        "checked_ranges": len(ASSET_RANGES),
        "fenestra_overlaps": 0,
    }

    # 3) Verify 33 SPAF hooks: exactly 1 kept hook at 0x4032E130 + 32 verified passthrough stubs
    keep_off = keep_hook_va - va_base
    keep_hooks = [h for h in spaf.hooks if h.offset == keep_off]
    if len(keep_hooks) != 1:
        raise IntegrationError(
            f"expected exactly 1 keep hook at {keep_hook_va:#x}, found {len(keep_hooks)}"
        )
    passthrough_hooks = [h for h in spaf.hooks if h.offset != keep_off]
    if len(passthrough_hooks) != EXPECTED_PASSTHROUGH_COUNT:
        raise IntegrationError(
            f"expected exactly {EXPECTED_PASSTHROUGH_COUNT} passthrough hooks, "
            f"found {len(passthrough_hooks)}"
        )

    core_u = spaf.units["core"]
    core_data = core_u.data
    core_va = core_u.va
    by_core_off: dict[int, int] = {}

    for h in passthrough_hooks:
        va = va_base + h.offset
        if len(h.new) != 4:
            raise IntegrationError(
                f"passthrough hook at {va:#x} has non-4-byte payload ({len(h.new)} B)"
            )
        word = struct.unpack("<I", h.new)[0]
        target = decode_branch_target(word, va)
        if target is None:
            raise IntegrationError(
                f"passthrough hook at {va:#x} is not a b/bl branch: {word:08x}"
            )
        rel = target - core_va
        sig = PASSTHROUGH_STUB_SIGNATURES.get(rel)
        if sig is None:
            raise IntegrationError(
                f"passthrough hook at {va:#x} targets unexpected core offset {rel:#x}"
            )
        if rel < 0 or rel + len(sig) * 4 > len(core_data):
            raise IntegrationError(
                f"passthrough stub at core+{rel:#x} out of core bounds ({len(core_data)} B)"
            )
        actual = struct.unpack_from(f"<{len(sig)}I", core_data, rel)
        if actual != sig:
            raise IntegrationError(
                f"passthrough stub signature mismatch at core+{rel:#x}: "
                f"got {[f'{w:08x}' for w in actual]}, expected {[f'{w:08x}' for w in sig]}"
            )
        by_core_off[rel] = by_core_off.get(rel, 0) + 1

    if set(by_core_off) != set(PASSTHROUGH_STUB_SIGNATURES):
        missing = sorted(set(PASSTHROUGH_STUB_SIGNATURES) - set(by_core_off))
        raise IntegrationError(
            f"passthrough stub offsets missing from hook set: {[hex(o) for o in missing]}"
        )

    disp.dropped_sites = tuple(va_base + h.offset for h in passthrough_hooks)
    disp.dropped_hook_indices = tuple(h.index for h in passthrough_hooks)
    disp.evidence["passthrough_hooks"] = {
        "keep_site": hex(keep_hook_va),
        "dropped_count": len(passthrough_hooks),
        "by_core_off": {hex(k): v for k, v in sorted(by_core_off.items())},
    }

    # 4) Verify SPAF Language35 entry at 0x4327C6B8 (8 B)
    lang_off = language35_va - va_base
    lang_spans = [s for s in spaf.spans if s.offset == lang_off]
    if len(lang_spans) != 1:
        raise IntegrationError(
            f"expected exactly 1 SPAF Language35 span at {language35_va:#x}, found {len(lang_spans)}"
        )
    lang_span = lang_spans[0]
    if lang_span.size != LANGUAGE35_DIR_LEN:
        raise IntegrationError(
            f"SPAF Language35 span at {language35_va:#x} has unexpected size "
            f"{lang_span.size} != {LANGUAGE35_DIR_LEN}"
        )
    disp.language35_span_index = lang_span.index
    disp.evidence["language35"] = {
        "va": hex(language35_va),
        "span_index": lang_span.index,
        "size": lang_span.size,
        "fenestra_preserved": True,
        "base_differs_from_stock": (
            base_main[lang_off : lang_off + LANGUAGE35_DIR_LEN]
            != stock_main[lang_off : lang_off + LANGUAGE35_DIR_LEN]
        ),
    }

    return disp


def drop_passthrough_hooks_and_language35(
    spaf: SpafHarvestData,
    dispositions: MenuDispositions,
    *,
    va_base: int = DEFAULT_VA_BASE,
) -> tuple[SpafHarvestData, tuple[SpafHookData, ...], SpafSpanData]:
    """Strip the 32 verified passthrough hooks and Language35 span from ``SpafHarvestData``."""
    keep_off = dispositions.keep_site - va_base
    kept_hooks = tuple(h for h in spaf.hooks if h.offset == keep_off)
    dropped_hooks = tuple(h for h in spaf.hooks if h.offset != keep_off)

    if len(kept_hooks) != 1:
        raise IntegrationError(
            f"expected exactly 1 keep hook at {dispositions.keep_site:#x}, found {len(kept_hooks)}"
        )
    if len(dropped_hooks) != EXPECTED_PASSTHROUGH_COUNT:
        raise IntegrationError(
            f"expected exactly {EXPECTED_PASSTHROUGH_COUNT} passthrough hooks, "
            f"found {len(dropped_hooks)}"
        )
    actual_dropped_sites = tuple(va_base + h.offset for h in dropped_hooks)
    if actual_dropped_sites != dispositions.dropped_sites:
        raise IntegrationError("dropped passthrough hook sites do not match dispositions")

    if dispositions.language35_span_index is None:
        raise IntegrationError("dispositions missing language35_span_index")
    lang_matches = [s for s in spaf.spans if s.index == dispositions.language35_span_index]
    if len(lang_matches) != 1:
        raise IntegrationError(
            f"Language35 span index {dispositions.language35_span_index} not found in spaf.spans"
        )
    lang_span = lang_matches[0]
    kept_spans = tuple(s for s in spaf.spans if s.index != lang_span.index)

    filtered = replace(spaf, hooks=kept_hooks, spans=kept_spans)
    return filtered, dropped_hooks, lang_span


def _resolve_symbol_va(ctx: IntegrationContext, symbol_id: str, fallback_va: int) -> int:
    if symbol_id in ctx.knowledge.symbols:
        sa = ctx.knowledge.symbols.get(symbol_id).address_for(ctx.profile.profile_id)
        if sa is not None:
            return ctx.profile.to_main_va(Address(sa.address.space, sa.address.value))
    return fallback_va


class SpafMenuFilterComposer:
    """Verifies Fenestra r32 menu purity and drops SPAF's 32 passthrough hooks + Language35."""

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
        if ctx.base_main is None:
            raise IntegrationError("spaf_menu_filter requires ctx.base_main")
        if ctx.stock_main is None:
            raise IntegrationError("spaf_menu_filter requires ctx.stock_main")

        working = ctx.shared_state.get("spaf_working")
        if not isinstance(working, SpafWorkingState):
            raise IntegrationError(
                "spaf_menu_filter requires ctx.shared_state['spaf_working'] from spaf_relocation"
            )

        va_base = ctx.profile.main_va_base()
        menu_page_va = _resolve_symbol_va(ctx, "nikon.menu.page_dispatch", MENU_PAGE_SITE)
        menu_nav_va = _resolve_symbol_va(ctx, "nikon.menu.navigate", MENU_NAV_SITE)
        keep_hook_va = _resolve_symbol_va(ctx, "nikon.text.resolver", KEEP_HOOK_SITE)

        base_intervals: list[BaseWriteInterval] = []
        for out in ctx.adapter_outputs.values():
            base_intervals.extend(out.base_intervals)

        disp = derive_menu_dispositions(
            ctx.base_main,
            ctx.stock_main,
            working.harvest,
            va_base=va_base,
            base_intervals=base_intervals,
            menu_page_va=menu_page_va,
            menu_nav_va=menu_nav_va,
            keep_hook_va=keep_hook_va,
            language35_va=LANGUAGE35_DIR_VA,
        )
        filtered_harvest, dropped_hooks, lang_span = drop_passthrough_hooks_and_language35(
            working.harvest, disp, va_base=va_base
        )

        # Collect active relocated + original upstream mod IDs for all 32 passthrough hooks + Language35
        superseded_ids_ordered: list[str] = []
        seen_ids: set[str] = set()

        def _add_sup(mid: str) -> None:
            if mid and mid not in seen_ids:
                seen_ids.add(mid)
                superseded_ids_ordered.append(mid)

        for h in dropped_hooks:
            active_mid = working.hook_mod_ids.get(h.index)
            if active_mid:
                _add_sup(active_mid)
            _add_sup(f"spaf.hook.{h.index:02d}.{h.va:#010x}")

        lang_active_mid = working.span_mod_ids.get(
            lang_span.index, f"spaf.span.{lang_span.index:02d}.{lang_span.va:#010x}"
        )
        _add_sup(lang_active_mid)
        _add_sup(f"spaf.span.{lang_span.index:02d}.{lang_span.va:#010x}")

        # Emit non-executing conditional tombstone so registry, ConflictDetector, and GlobalPlanner
        # all mark the 32 passthrough hooks and Language35 span as SKIP_SUPERSEDED cleanly.
        cap_ids = (self.spec.capability_id,) if self.spec.capability_id else ()
        drop_mod = Modification(
            modification_id=f"{INTEGRATION_FEATURE_ID}.drop_passthrough_and_language35",
            feature_id=INTEGRATION_FEATURE_ID,
            target=TargetSpec.from_file_offset(
                lang_span.offset,
                0,
                symbol_id="nikon.text.language35_dir",
            ),
            operation=ConditionalModification(
                condition_expr="preserve_fenestra_r32_menus_and_language35",
                condition_met=False,
                inner_operation=ByteWrite(old_hex="", new_hex=""),
            ),
            source_type=ModificationSourceType.INTEGRATION_DERIVED,
            capability_ids=cap_ids,
            supersedes=tuple(superseded_ids_ordered),
            provenance=self._provenance(
                ctx,
                (
                    f"Dropped {len(dropped_hooks)} SPAF Fenestra-lite passthrough stub hooks "
                    f"and Language35 span at {lang_span.va:#x} to preserve Fenestra r32 menus"
                ),
            ),
            priority=125,
            tag="integration:spaf_menu_filter:drop",
            resolved_target=ResolvedTarget(
                symbol_id="nikon.text.language35_dir",
                address_space=AddressSpace.FILE_OFFSET.value,
                offset=lang_span.offset,
                size=0,
                locator_method=LocatorMethod.EXACT_ADDRESS.value,
                confidence=1.0,
                profile_id=ctx.profile.profile_id,
            ),
        )

        working.harvest = filtered_harvest
        working.dropped_hook_indices.update(h.index for h in dropped_hooks)
        working.dropped_span_indices.add(lang_span.index)
        ctx.shared_state["spaf_menu_dispositions"] = disp

        return IntegrationOutcome(
            integration_id=self.spec.integration_id,
            modifications=(drop_mod,),
            superseded_mod_ids=tuple(superseded_ids_ordered),
            notes=(
                f"verified {menu_page_va:#x}+{MENU_PAGE_WINDOW}B and {menu_nav_va:#x}+{STOCK_BODY_WINDOW:#x} match stock",
                f"verified {len(ASSET_RANGES)} SPAF menu asset ranges have zero Fenestra base overlap",
                f"dropped {len(dropped_hooks)} passthrough hooks (kept sole hook {keep_hook_va:#x}) + Language35 ({lang_span.va:#x})",
            ),
            audit_metadata={
                **disp.evidence,
                "kept_hook_va": hex(keep_hook_va),
                "dropped_hook_count": len(dropped_hooks),
                "dropped_hook_vas": [hex(va) for va in disp.dropped_sites],
                "language35_mod_id": lang_active_mid,
                "superseded_count": len(superseded_ids_ordered),
            },
        )


def create_composer(spec: IntegrationSpec) -> SpafMenuFilterComposer:
    """Factory used by IntegrationEngine to instantiate ``SpafMenuFilterComposer``."""
    return SpafMenuFilterComposer(spec)
