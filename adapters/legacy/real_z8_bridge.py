"""Shared read-only real-firmware harvest bridge for Phase 5 Z8 Feature Modules.

Used when BuildContext carries a real 81,807,709-byte Nikon Z8 MAIN baseline so
each Feature Module emits concrete, bit-exact ModFusion Next Modifications
without mutating any image directly (all mutations go through GlobalPlanner + PatchEngine).
"""

from __future__ import annotations

import copy
import struct
from dataclasses import dataclass
from typing import Any

from framework.core.context import BuildContext

REAL_Z8_MAIN_LEN = 81_807_709
VA_BASE = 0x40160000


def is_real_z8_build(context: BuildContext) -> bool:
    """Return True when context carries a full-size real Nikon Z8 MAIN image."""
    return context.base_image is not None and len(context.base_image) == REAL_Z8_MAIN_LEN


def load_stock_main(context: BuildContext) -> bytes:
    """Return immutable stock MAIN bytes from context or z8aio.fixtures."""
    if context.stock_image is not None and len(context.stock_image) == REAL_Z8_MAIN_LEN:
        return context.stock_image
    from z8aio import fixtures

    stock = fixtures.ensure_stock_main().read_bytes()
    context.stock_image = stock
    return stock


@dataclass
class RealZ8PreparedState:
    """Read-only prepared harvest/derivation state shared across Feature Generators."""

    stock: bytes
    base: bytes
    spaf_relocated: Any  # SpafLayer after id-3137 migration, relocation, and 32 passthrough hook drop
    relocation_plan: Any
    carrier_patches: list[Any]  # The 4 carrier patches kept separate so Planner drops them via C5 policy
    spaf_active_writes: list[Any]  # Active non-carrier in-MAIN spaf writes (with preimages against base)
    spaf_after_img: bytes  # Read-only preview after spaf in-MAIN writes (used to derive nraw/spaf_defaults/chain)
    spaf_defaults_spec: Any
    nraw_spec: Any
    cardwav: Any
    chain_spec: Any
    cardwav_in_main_active: list[Any]
    cardwav_appended_tables: Any
    cardwav_appended_unit: Any
    spaf_core_chained: bytes
    liveguard_spec: Any
    cwburst_spec: Any


def prepare_real_z8_state(context: BuildContext) -> RealZ8PreparedState:
    """Compute and cache read-only harvest derivations for a real 81,807,709-byte Z8 build."""
    cached = context.options.get("_real_z8_prepared")
    if isinstance(cached, RealZ8PreparedState):
        return cached

    assert context.base_image is not None
    base = context.base_image
    stock = load_stock_main(context)

    from z8aio.audit.intersect import occupancy_map
    from z8aio.audit.stringids import enumerate_id_touchpoints, migrate_id
    from z8aio.audit.windows import free_windows
    from z8aio.chain import apply_chain, derive_chain
    from z8aio.compose import SPAF_NEW_ID, _Reconciler, assert_shim_window
    from z8aio.cwburst import derive_cwburst
    from z8aio.extbank import CARRIER_PATCH_TAGS, drop_carrier_repoints
    from z8aio.harvest.cardwav import harvest_cardwav
    from z8aio.harvest.spaf import harvest_spaf
    from z8aio.liveguard import derive_liveguard
    from z8aio.menus import derive_menu_dispositions, drop_passthrough_hooks
    from z8aio.nraw import derive_nraw
    from z8aio.relocate import plan_relocation, relocate
    from z8aio.rules import load_rules
    from z8aio.spaf_defaults import derive_spaf_defaults
    from z8aio.writeset import Write, diff_images

    fen_ws = diff_images(stock, base, "fenestra")
    entries = load_rules(context.repo_root / "rules" / "reconciliation.json")
    reconciler = _Reconciler(entries, fen_ws)

    # 1. Harvest + migrate 3137 -> 0xFAD + relocate + drop 32 passthrough hooks
    spaf = harvest_spaf(stock=stock)
    tps = enumerate_id_touchpoints(spaf, target_id=3137)
    spaf = migrate_id(spaf, old=3137, new=SPAF_NEW_ID, touchpoints=tps)
    scratch = bytearray(stock)
    spaf.apply_to(scratch)
    spaf_ws = diff_images(stock, bytes(scratch), "spaf")
    occ = occupancy_map({"fenestra": fen_ws, "spaf": spaf_ws})
    hook_sites = [h.offset for h in spaf.hooks]
    need = len(spaf.units["core"].data) + len(spaf.units["arena"].data) + 0x100
    wins = free_windows(occ, need=need, hook_sites=hook_sites, base=base)
    plan = plan_relocation(spaf, wins, stock=stock, base=base)
    assert_shim_window(plan, len(spaf.units["arena"].data))
    spaf = relocate(spaf, plan)
    menu_disp = derive_menu_dispositions(base, stock, spaf)
    spaf, _dropped_hooks = drop_passthrough_hooks(spaf, menu_disp)

    # Separate the 4 carrier repoint patches so SPAF emits them with semantic invariant violations
    # and GlobalPlanner drops them when extbank is enabled!
    spaf_clean, dropped_carriers = drop_carrier_repoints(spaf)

    # Build read-only preview after applying spaf in-MAIN writes (using exact legacy reconciliation)
    preview = bytearray(base)
    spaf_active_writes: list[tuple[Write, bytes]] = []
    for w in spaf_clean.spans + spaf_clean.patches + spaf_clean.hooks:
        if w.tag in CARRIER_PATCH_TAGS:
            continue
        verdict = reconciler.decide(preview, w, "spaf")
        if verdict == "skip":
            continue
        if verdict == "idempotent":
            continue
        actual_pre = bytes(preview[w.offset : w.offset + len(w.new)])
        preview[w.offset : w.offset + len(w.new)] = w.new
        reconciler.note_applied(w)
        spaf_active_writes.append((w, actual_pre))

    spaf_after_bytes = bytes(preview)

    # 2. Derive N-RAW + SPAF Defaults on read-only preview
    nraw_spec = derive_nraw(base, spaf_after_bytes)
    spaf_defaults_spec = derive_spaf_defaults(base, spaf_after_bytes, stock)

    # 3. Harvest CardWAV + derive 3-party text chain
    cardwav = harvest_cardwav()
    shim_va = plan.arena[1] + 0x2000
    chain_spec = derive_chain(spaf_after_bytes, spaf_clean, cardwav, shim_va)

    # Apply chain on private copies to extract re-encoded core/tables/unit without touching base
    chain_preview = bytearray(preview)
    spaf_copy = copy.deepcopy(spaf_clean)
    cw_copy = copy.deepcopy(cardwav)
    apply_chain(chain_preview, spaf_copy, cw_copy, chain_spec)
    spaf_core_chained = spaf_copy.units["core"].data

    # Register chain/nraw/spaf_defaults on reconciler preview to mirror compose.py cardwav decisions
    from z8aio.nraw import apply_nraw
    from z8aio.spaf_defaults import apply_spaf_defaults

    chain_shim_w = Write(
        chain_spec.shim_va - VA_BASE,
        b"\x00" * len(chain_spec.shim),
        chain_spec.shim,
        "z8aio/chain",
        "chain-shim",
    )
    chain_head_w = Write(
        0x4032E130 - VA_BASE,
        base[0x1CE130:0x1CE134],
        struct.pack("<I", chain_spec.head_word),
        "z8aio/chain",
        "chain-head",
    )
    reconciler.note_applied(chain_shim_w)
    reconciler.note_applied(chain_head_w)
    apply_nraw(chain_preview, nraw_spec)
    apply_spaf_defaults(chain_preview, spaf_defaults_spec)

    cw_in_main_active: list[tuple[Write, bytes]] = []
    for w in cw_copy.in_main:
        verdict = reconciler.decide(chain_preview, w, "cardwav")
        if verdict in ("skip", "idempotent"):
            continue
        actual_pre = bytes(chain_preview[w.offset : w.offset + len(w.new)])
        chain_preview[w.offset : w.offset + len(w.new)] = w.new
        reconciler.note_applied(w)
        cw_in_main_active.append((w, actual_pre))

    # Grow preview for liveguard & cwburst derivation
    grown = max(
        len(chain_preview),
        *(u.file_offset + len(u.data) for u in spaf_copy.units.values()),
        *(w.offset + len(w.new) for w in cw_copy.appended),
    )
    chain_preview.extend(b"\x00" * (grown - len(chain_preview)))
    for uname in ("core", "arena"):
        u = spaf_copy.units[uname]
        chain_preview[u.file_offset : u.file_offset + len(u.data)] = u.data
    for aw in cw_copy.appended:
        chain_preview[aw.offset : aw.offset + len(aw.new)] = aw.new

    liveguard_spec = derive_liveguard(base, bytes(chain_preview), stock)
    from z8aio.liveguard import apply_liveguard

    apply_liveguard(chain_preview, liveguard_spec)
    cwburst_spec = derive_cwburst(bytes(chain_preview), stock)

    state = RealZ8PreparedState(
        stock=stock,
        base=base,
        spaf_relocated=spaf_clean,
        relocation_plan=plan,
        carrier_patches=dropped_carriers,
        spaf_active_writes=spaf_active_writes,
        spaf_after_img=spaf_after_bytes,
        spaf_defaults_spec=spaf_defaults_spec,
        nraw_spec=nraw_spec,
        cardwav=cw_copy,
        chain_spec=chain_spec,
        cardwav_in_main_active=cw_in_main_active,
        cardwav_appended_tables=cw_copy.appended[0],
        cardwav_appended_unit=cw_copy.appended[1],
        spaf_core_chained=spaf_core_chained,
        liveguard_spec=liveguard_spec,
        cwburst_spec=cwburst_spec,
    )
    context.options["_real_z8_prepared"] = state
    return state
