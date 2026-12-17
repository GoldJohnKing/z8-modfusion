"""ConflictPolicyStore and ConflictResolver (Spec 7.4, 7.5, 7.7)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .conflicts import (
    LEGACY_RULE_TO_STRATEGY,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
    ConflictType,
)


class ConflictResolutionError(RuntimeError):
    """Fail-closed error raised when a conflict is uncovered, ambiguous, unapproved, or rejected."""


@dataclass(frozen=True)
class ResolvedConflictOutcome:
    """Auditable adjudication outcome for a single detected ConflictRecord."""

    conflict: ConflictRecord
    record: ConflictResolutionRecord
    strategy: ConflictStrategy
    action_taken: str
    dropped_modification_ids: tuple[str, ...] = ()
    chained_hook_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict": self.conflict.to_dict(),
            "resolution_id": self.record.conflict_id,
            "strategy": self.strategy.value,
            "action_taken": self.action_taken,
            "dropped_modification_ids": list(self.dropped_modification_ids),
            "chained_hook_id": self.chained_hook_id,
        }


def _parse_site_va_bounds(site: str) -> tuple[int | None, int | None]:
    if site.startswith("va:"):
        va = int(site[3:], 16)
        return va, va + 4
    if site.startswith("range:"):
        lo_s, hi_s = site[6:].split("-")
        return int(lo_s, 16), int(hi_s, 16)
    return None, None


class ConflictPolicyStore:
    """Loads structured ConflictResolutionRecords from policies/conflicts.yaml
    and/or legacy rules/reconciliation.json."""

    def __init__(self) -> None:
        self._records: dict[str, ConflictResolutionRecord] = {}

    def add(self, record: ConflictResolutionRecord) -> None:
        if record.conflict_id in self._records:
            raise ConflictResolutionError(
                f"duplicate conflict resolution record ID: {record.conflict_id!r}"
            )
        self._records[record.conflict_id] = record

    def all_records(self) -> list[ConflictResolutionRecord]:
        return [self._records[k] for k in sorted(self._records)]

    def load_yaml(self, path: Path) -> int:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        count = 0
        for item in raw.get("conflicts") or []:
            tgt = item.get("target") or {}
            dec = item.get("decision") or {}
            rev = item.get("review") or {}
            site_key = tgt.get("site")
            va_s, va_e = (None, None)
            if site_key:
                va_s, va_e = _parse_site_va_bounds(str(site_key))
            if tgt.get("va_start") is not None:
                va_s = int(str(tgt["va_start"]), 0)
            if tgt.get("va_end") is not None:
                va_e = int(str(tgt["va_end"]), 0)

            participants_raw = item.get("participants") or []
            participants: list[str] = []
            for p in participants_raw:
                if isinstance(p, dict) and "feature" in p:
                    participants.append(str(p["feature"]))
                else:
                    participants.append(str(p))

            legacy_rule = dec.get("legacy_rule")
            strat = ConflictStrategy(str(dec["strategy"]))
            # Spec 7.5: R3 COMPOSE is not auto-implemented unless explicitly marked true
            default_impl = not (strat == ConflictStrategy.COMPOSE and legacy_rule == "R3")
            rec = ConflictResolutionRecord(
                conflict_id=str(item["conflict_id"]),
                conflict_type=ConflictType(str(item["type"])),
                participants=tuple(participants),
                strategy=strat,
                action=str(dec.get("action", "")),
                target_symbol=tgt.get("symbol_id"),
                site_va_start=va_s,
                site_va_end=va_e,
                site_key=site_key,
                reason=tuple(str(r) for r in (item.get("reason") or ())),
                evidence=tuple(str(e) for e in (item.get("evidence") or ())),
                review_status=str(rev.get("status", "approved")),
                legacy_rule=legacy_rule,
                executor_implemented=bool(dec.get("executor_implemented", default_impl)),
                winner_feature=dec.get("winner_feature"),
                drop_features=tuple(str(f) for f in (dec.get("drop_features") or ())),
            )
            self.add(rec)
            count += 1
        return count

    def load_legacy_reconciliation_json(self, path: Path) -> int:
        """Import existing z8aio rules/reconciliation.json (R1..R7) into ConflictPolicyStore."""
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        count = 0
        for idx, e in enumerate(raw.get("entries") or []):
            site = str(e["site"])
            rule = str(e["rule"])
            strategy = LEGACY_RULE_TO_STRATEGY[rule]
            va_s, va_e = _parse_site_va_bounds(site)
            # Spec 7.5: legacy R3 (BSS additive compose) is registered but executor is NOT implemented
            exec_impl = rule != "R3"
            ctype = (
                ConflictType.FUNCTION_CONFLICT
                if rule == "R2"
                else ConflictType.SEMANTIC_CONFLICT
                if rule == "R7"
                else ConflictType.BYTE_OVERLAP
            )
            parties = tuple(str(p) for p in e["parties"])
            winner = "z8aio/identity" if rule == "R4" and "z8aio/identity" in parties else None
            rec = ConflictResolutionRecord(
                conflict_id=f"legacy.reconciliation.{idx:03d}.{site}",
                conflict_type=ctype,
                participants=parties,
                strategy=strategy,
                action=str(e["action"]),
                site_va_start=va_s,
                site_va_end=va_e,
                site_key=site,
                evidence=("rules/reconciliation.json",),
                review_status="approved",
                legacy_rule=rule,
                executor_implemented=exec_impl,
                winner_feature=winner,
            )
            self.add(rec)
            count += 1
        return count


class ConflictResolver:
    """Applies ConflictPolicyStore rules to every detected conflict; fails closed on any gap."""

    def __init__(self, policy_store: ConflictPolicyStore, va_base: int) -> None:
        self.policy_store = policy_store
        self.va_base = va_base

    def _matching_records(self, conflict: ConflictRecord) -> list[ConflictResolutionRecord]:
        hits: list[ConflictResolutionRecord] = []
        for rec in self.policy_store.all_records():
            if not rec.covers_participants(conflict.features):
                continue
            # Match by byte range
            if (
                conflict.offset_start is not None
                and conflict.offset_end is not None
                and rec.covers_range(conflict.offset_start, conflict.offset_end, self.va_base)
            ):
                hits.append(rec)
                continue
            # Match by target symbol for semantic/structure/resource conflicts
            if (
                conflict.symbol_id is not None
                and rec.target_symbol is not None
                and rec.target_symbol == conflict.symbol_id
                and rec.conflict_type == conflict.conflict_type
            ):
                hits.append(rec)
                continue
        return hits

    def resolve_all(
        self,
        conflicts: list[ConflictRecord],
        mod_by_id: dict[str, Any],
    ) -> list[ResolvedConflictOutcome]:
        outcomes: list[ResolvedConflictOutcome] = []
        for conflict in conflicts:
            # Automatic IDENTICAL (R1) only when both modifications write byte-for-byte identical data
            if (
                conflict.conflict_type
                in (ConflictType.BYTE_OVERLAP, ConflictType.INSTRUCTION_CONFLICT)
                and conflict.details.get("identical_bytes") is True
            ):
                hits = self._matching_records(conflict)
                rec = (
                    hits[0]
                    if len(hits) == 1
                    else ConflictResolutionRecord(
                        conflict_id=f"auto.identical.{conflict.conflict_id}",
                        conflict_type=conflict.conflict_type,
                        participants=conflict.features,
                        strategy=ConflictStrategy.IDENTICAL,
                        action="identical postimage bytes; execute once",
                        review_status="approved",
                        legacy_rule="R1",
                    )
                )
                # Drop second duplicate modification cleanly
                outcomes.append(
                    ResolvedConflictOutcome(
                        conflict=conflict,
                        record=rec,
                        strategy=ConflictStrategy.IDENTICAL,
                        action_taken="deduplicated identical write (executed once)",
                        dropped_modification_ids=(conflict.modification_ids[1],),
                    )
                )
                continue

            hits = self._matching_records(conflict)
            if len(hits) == 0:
                raise ConflictResolutionError(
                    f"UNOWNED CONFLICT ({conflict.conflict_type.value}): {conflict.reason} "
                    f"(features={list(conflict.features)}, symbol={conflict.symbol_id!r}); "
                    "add an approved ConflictResolutionRecord to policies/conflicts.yaml"
                )
            if len(hits) > 1:
                raise ConflictResolutionError(
                    f"AMBIGUOUS CONFLICT POLICY for {conflict.conflict_id}: matched multiple records "
                    f"{[h.conflict_id for h in hits]}"
                )

            rec = hits[0]
            if rec.review_status != "approved":
                raise ConflictResolutionError(
                    f"conflict {rec.conflict_id!r} has review status {rec.review_status!r} (must be 'approved')"
                )
            if not rec.executor_implemented:
                raise ConflictResolutionError(
                    f"conflict {rec.conflict_id!r} uses strategy {rec.strategy.value} "
                    f"(legacy {rec.legacy_rule}), which is registered in policy but has no implemented executor"
                )
            if rec.strategy == ConflictStrategy.REJECT:
                raise ConflictResolutionError(
                    f"conflict {rec.conflict_id!r} explicitly REJECTED combination of {list(conflict.features)}: "
                    f"{rec.action}"
                )
            if rec.strategy == ConflictStrategy.EXCLUSIVE:
                raise ConflictResolutionError(
                    f"conflict {rec.conflict_id!r} marks {list(conflict.features)} as EXCLUSIVE: {rec.action}"
                )
            if rec.strategy == ConflictStrategy.MANUAL and not rec.drop_features and not rec.winner_feature:
                raise ConflictResolutionError(
                    f"conflict {rec.conflict_id!r} requires MANUAL adjudication specifying winner_feature or drop_features"
                )

            dropped: list[str] = []
            chained_hook: str | None = None

            if rec.strategy in (ConflictStrategy.OVERRIDE, ConflictStrategy.TRANSFORM, ConflictStrategy.MANUAL):
                if rec.drop_features:
                    for mid in conflict.modification_ids:
                        if mod_by_id[mid].feature_id in rec.drop_features:
                            dropped.append(mid)
                elif rec.winner_feature:
                    for mid in conflict.modification_ids:
                        if mod_by_id[mid].feature_id != rec.winner_feature:
                            dropped.append(mid)
                action_taken = f"{rec.strategy.value}: {rec.action}"
            elif rec.strategy == ConflictStrategy.CHAIN:
                chained_hook = rec.target_symbol or rec.site_key or conflict.symbol_id
                action_taken = f"CHAIN: unified hook chain on {chained_hook}"
            elif rec.strategy == ConflictStrategy.RELOCATE:
                action_taken = f"RELOCATE: managed by ResourceAllocator ({rec.action})"
            elif rec.strategy == ConflictStrategy.REBUILD:
                action_taken = f"REBUILD: {rec.action}"
            elif rec.strategy == ConflictStrategy.COMPOSE:
                action_taken = f"COMPOSE: {rec.action}"
            else:
                action_taken = f"{rec.strategy.value}: {rec.action}"

            outcomes.append(
                ResolvedConflictOutcome(
                    conflict=conflict,
                    record=rec,
                    strategy=rec.strategy,
                    action_taken=action_taken,
                    dropped_modification_ids=tuple(dropped),
                    chained_hook_id=chained_hook,
                )
            )
        return outcomes
