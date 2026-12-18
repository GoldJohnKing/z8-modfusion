"""ConflictPolicyStore (v2 YAML only) and strict 5-state fail-closed ConflictResolver."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..core.artifacts import ConflictClassification, ModificationSourceType
from ..modification.models import Modification
from .detector import is_strict_identical
from .models import (
    ConflictCheckKind,
    ConflictRecord,
    ConflictResolutionRecord,
    ConflictStrategy,
)


class ConflictResolutionError(RuntimeError):
    """Fail-closed error raised when a conflict is unresolved, incompatible, unapproved,
    unimplemented, ambiguous, or lacks a concrete disposition."""


_BYTE_RANGE_FALLBACK_CHECKS = frozenset(
    {
        ConflictCheckKind.EXACT_ADDRESS_DUPLICATE,
        ConflictCheckKind.PARTIAL_RANGE_OVERLAP,
        ConflictCheckKind.INSTRUCTION_CONFLICT,
        ConflictCheckKind.HOOK_SITE_CONFLICT,
        ConflictCheckKind.BASE_OVERLAY_INCOMPATIBILITY,
        ConflictCheckKind.CONFLICTING_STOCK_ASSUMPTIONS,
    }
)


@dataclass(frozen=True)
class ResolvedConflictOutcome:
    """Auditable adjudication outcome for a single detected ConflictRecord."""

    conflict: ConflictRecord
    record: ConflictResolutionRecord
    classification: ConflictClassification
    strategy: ConflictStrategy
    disposition: str  # DEDUPLICATE_IDENTICAL | WINNER_DROP | BASE_OVERRIDE_WINNER | ORDERED_POST_PLACEMENT | INTEGRATION_COMPOSER | USER_OVERRIDE_EXCLUSIVE
    action_taken: str
    dropped_modification_ids: tuple[str, ...] = ()
    chained_hook_id: str | None = None
    composer_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict": self.conflict.to_dict(),
            "resolution_id": self.record.conflict_id,
            "classification": self.classification.value,
            "strategy": self.strategy.value,
            "disposition": self.disposition,
            "action_taken": self.action_taken,
            "dropped_modification_ids": list(self.dropped_modification_ids),
            "chained_hook_id": self.chained_hook_id,
            "composer_id": self.composer_id,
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
    """Loads structured ConflictResolutionRecords from `policies/conflicts.yaml` (v2 schema)."""

    def __init__(self) -> None:
        self._records: dict[str, ConflictResolutionRecord] = {}

    def add(self, record: ConflictResolutionRecord) -> None:
        if record.conflict_id in self._records:
            raise ConflictResolutionError(
                f"duplicate conflict resolution record ID: {record.conflict_id!r}"
            )
        self._records[record.conflict_id] = record

    def get(self, conflict_id: str) -> ConflictResolutionRecord:
        if conflict_id not in self._records:
            raise KeyError(f"unknown conflict resolution record: {conflict_id!r}")
        return self._records[conflict_id]

    def all_records(self) -> list[ConflictResolutionRecord]:
        return [self._records[k] for k in sorted(self._records)]

    def load_yaml(self, path: Path) -> int:
        p = Path(path)
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ConflictResolutionError(f"invalid conflicts policy YAML: {p}")
        schema = str(raw.get("schema", ""))
        if schema != "modfusion-conflicts/v2":
            raise ConflictResolutionError(
                f"unsupported conflicts policy schema {schema!r} in {p} "
                "(expected 'modfusion-conflicts/v2')"
            )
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
            for entry in participants_raw:
                if isinstance(entry, dict) and "feature" in entry:
                    participants.append(str(entry["feature"]))
                else:
                    participants.append(str(entry))

            check_kind = ConflictCheckKind(str(item["check_kind"]))
            classification = ConflictClassification(str(item["classification"]))
            strategy = ConflictStrategy(str(dec["strategy"]))
            legacy_rule = dec.get("legacy_rule")
            # Fail closed on R3 COMPOSE unless explicitly marked implemented
            default_impl = not (strategy == ConflictStrategy.COMPOSE and legacy_rule == "R3")
            rec = ConflictResolutionRecord(
                conflict_id=str(item["conflict_id"]),
                check_kind=check_kind,
                classification=classification,
                participants=tuple(participants),
                strategy=strategy,
                action=str(dec.get("action", "")),
                composer_id=dec.get("composer_id"),
                target_symbol=tgt.get("symbol_id"),
                site_va_start=va_s,
                site_va_end=va_e,
                site_key=str(site_key) if site_key is not None else None,
                reason=tuple(str(r) for r in (item.get("reason") or ())),
                evidence=tuple(str(e) for e in (item.get("evidence") or ())),
                review_status=str(rev.get("status", "approved")),
                legacy_rule=str(legacy_rule) if legacy_rule is not None else None,
                executor_implemented=bool(dec.get("executor_implemented", default_impl)),
                winner_feature=dec.get("winner_feature"),
                drop_features=tuple(str(f) for f in (dec.get("drop_features") or ())),
                user_selectable=bool(dec.get("user_selectable", False)),
            )
            self.add(rec)
            count += 1
        return count


class ConflictResolver:
    """Strictly enforces the 5-state ConflictClassification model; fails closed on every gap."""

    def __init__(
        self,
        policy_store: ConflictPolicyStore,
        va_base: int,
        *,
        conflict_overrides: Mapping[str, str] | None = None,
        active_composers: frozenset[str] = frozenset(),
    ) -> None:
        self.policy_store = policy_store
        self.va_base = va_base
        self.conflict_overrides: dict[str, str] = dict(conflict_overrides or {})
        self.active_composers: frozenset[str] = frozenset(active_composers)

    def _matching_records(self, conflict: ConflictRecord) -> list[ConflictResolutionRecord]:
        exact_hits: list[ConflictResolutionRecord] = []
        range_fallback_hits: list[ConflictResolutionRecord] = []
        symbol_hits: list[ConflictResolutionRecord] = []

        has_range = conflict.offset_start is not None and conflict.offset_end is not None
        conflict_site_key = conflict.details.get("site_key") or conflict.symbol_id

        for rec in self.policy_store.all_records():
            if not rec.covers_participants(conflict.features):
                continue

            if has_range and rec.covers_range(
                conflict.offset_start,  # type: ignore[arg-type]
                conflict.offset_end,  # type: ignore[arg-type]
                self.va_base,
            ):
                if rec.check_kind == conflict.check_kind:
                    exact_hits.append(rec)
                elif conflict.check_kind in _BYTE_RANGE_FALLBACK_CHECKS:
                    range_fallback_hits.append(rec)
                continue

            if (
                conflict_site_key is not None
                and rec.site_key is not None
                and rec.site_key == conflict_site_key
            ):
                if rec.check_kind == conflict.check_kind:
                    exact_hits.append(rec)
                else:
                    symbol_hits.append(rec)
                continue

            if (
                conflict.symbol_id is not None
                and rec.target_symbol is not None
                and rec.target_symbol == conflict.symbol_id
                and rec.check_kind == conflict.check_kind
            ):
                symbol_hits.append(rec)
                continue

        if exact_hits:
            return exact_hits
        if range_fallback_hits:
            return range_fallback_hits
        return symbol_hits

    def resolve_all(
        self,
        conflicts: Sequence[ConflictRecord],
        mod_by_id: Mapping[str, Modification],
    ) -> list[ResolvedConflictOutcome]:
        outcomes: list[ResolvedConflictOutcome] = []

        for conflict in conflicts:
            # 1. Hard structural INCOMPATIBLE conflicts from detector can NEVER be bypassed
            if conflict.classification == ConflictClassification.INCOMPATIBLE:
                raise ConflictResolutionError(
                    f"INCOMPATIBLE CONFLICT ({conflict.check_kind.value}): {conflict.reason} "
                    f"(features={list(conflict.features)}, mods={list(conflict.modification_ids)})"
                )

            hits = self._matching_records(conflict)
            if len(hits) > 1:
                raise ConflictResolutionError(
                    f"AMBIGUOUS CONFLICT POLICY for {conflict.conflict_id} "
                    f"({conflict.check_kind.value}): matched {[h.conflict_id for h in hits]}"
                )
            matched_rec = hits[0] if len(hits) == 1 else None

            # 2. Strict IDENTICAL auto-deduplication path
            if conflict.classification == ConflictClassification.IDENTICAL:
                outcomes.append(self._resolve_identical(conflict, matched_rec, mod_by_id))
                continue

            # 3. Every non-IDENTICAL conflict requires an explicit approved policy record
            if matched_rec is None:
                raise ConflictResolutionError(
                    f"UNRESOLVED CONFLICT ({conflict.check_kind.value}): {conflict.reason} "
                    f"(features={list(conflict.features)}, symbol={conflict.symbol_id!r}); "
                    "add an approved ConflictResolutionRecord to policies/conflicts.yaml"
                )

            rec = matched_rec
            if rec.review_status != "approved":
                raise ConflictResolutionError(
                    f"conflict policy {rec.conflict_id!r} has review status {rec.review_status!r} "
                    "(must be 'approved')"
                )

            # 4. Enforce canonical 5-state classification from policy record
            if rec.classification == ConflictClassification.INCOMPATIBLE:
                raise ConflictResolutionError(
                    f"INCOMPATIBLE conflict policy {rec.conflict_id!r} blocks "
                    f"{list(conflict.features)}: {rec.action}"
                )

            if rec.classification == ConflictClassification.UNRESOLVED:
                raise ConflictResolutionError(
                    f"UNRESOLVED conflict policy {rec.conflict_id!r} blocks "
                    f"{list(conflict.features)}: {rec.action}"
                )

            if rec.classification == ConflictClassification.MUTUALLY_EXCLUSIVE:
                outcomes.append(self._resolve_mutually_exclusive(conflict, rec, mod_by_id))
                continue

            if rec.classification == ConflictClassification.IDENTICAL:
                outcomes.append(self._resolve_identical(conflict, rec, mod_by_id))
                continue

            if rec.classification == ConflictClassification.COMPOSABLE:
                outcomes.append(self._resolve_composable(conflict, rec, mod_by_id))
                continue

            raise ConflictResolutionError(
                f"unsupported classification {rec.classification!r} on {rec.conflict_id!r}"
            )

        return outcomes

    def _resolve_identical(
        self,
        conflict: ConflictRecord,
        policy_rec: ConflictResolutionRecord | None,
        mod_by_id: Mapping[str, Modification],
    ) -> ResolvedConflictOutcome:
        # Policy may explicitly forbid deduplicating this conflict
        if policy_rec is not None:
            if policy_rec.review_status != "approved":
                raise ConflictResolutionError(
                    f"IDENTICAL dedup blocked by unapproved policy {policy_rec.conflict_id!r}"
                )
            if policy_rec.classification in (
                ConflictClassification.INCOMPATIBLE,
                ConflictClassification.MUTUALLY_EXCLUSIVE,
                ConflictClassification.UNRESOLVED,
            ) or policy_rec.strategy in (ConflictStrategy.REJECT, ConflictStrategy.EXCLUSIVE):
                raise ConflictResolutionError(
                    f"IDENTICAL dedup rejected by policy {policy_rec.conflict_id!r} "
                    f"(classification={policy_rec.classification.value}, strategy={policy_rec.strategy.value})"
                )

        real_mids = [mid for mid in conflict.modification_ids if mid in mod_by_id]
        if len(real_mids) != 2 or len(conflict.modification_ids) != 2:
            raise ConflictResolutionError(
                f"IDENTICAL deduplication requires exactly 2 active modifications, "
                f"got {list(conflict.modification_ids)}"
            )
        ma, mb = mod_by_id[real_mids[0]], mod_by_id[real_mids[1]]
        if not is_strict_identical(ma, mb):
            raise ConflictResolutionError(
                f"IDENTICAL deduplication rejected for {real_mids}: modifications do not satisfy "
                "strict equality (offset, length, kind, old_bytes, new_bytes, and semantic/dep compatibility)"
            )

        # Deterministic tie-break: keep first by (feature_id, modification_id), drop second
        ordered_pair = sorted((ma, mb), key=lambda m: (m.feature_id, m.modification_id))
        drop_mid = ordered_pair[1].modification_id
        rec = policy_rec or ConflictResolutionRecord(
            conflict_id=f"auto.identical.{conflict.conflict_id}",
            check_kind=conflict.check_kind,
            classification=ConflictClassification.IDENTICAL,
            participants=conflict.features,
            strategy=ConflictStrategy.IDENTICAL,
            action="strictly identical modification (offset, length, kind, old_bytes, new_bytes); execute once",
            review_status="approved",
            legacy_rule="R1",
            executor_implemented=True,
        )
        return ResolvedConflictOutcome(
            conflict=conflict,
            record=rec,
            classification=ConflictClassification.IDENTICAL,
            strategy=ConflictStrategy.IDENTICAL,
            disposition="DEDUPLICATE_IDENTICAL",
            action_taken="deduplicated strictly identical modification (executed once)",
            dropped_modification_ids=(drop_mid,),
        )

    def _resolve_mutually_exclusive(
        self,
        conflict: ConflictRecord,
        rec: ConflictResolutionRecord,
        mod_by_id: Mapping[str, Modification],
    ) -> ResolvedConflictOutcome:
        if not rec.user_selectable:
            raise ConflictResolutionError(
                f"MUTUALLY_EXCLUSIVE conflict {rec.conflict_id!r} between {list(conflict.features)} "
                f"is not user_selectable: {rec.action}"
            )
        chosen = self.conflict_overrides.get(rec.conflict_id)
        if not chosen:
            raise ConflictResolutionError(
                f"MUTUALLY_EXCLUSIVE conflict {rec.conflict_id!r} between {list(conflict.features)} "
                "requires explicit user selection in conflict_overrides"
            )
        if chosen not in rec.participants or chosen not in conflict.features:
            raise ConflictResolutionError(
                f"invalid conflict_override {chosen!r} for {rec.conflict_id!r}; "
                f"must choose one of {list(conflict.features)}"
            )
        real_mids = [mid for mid in conflict.modification_ids if mid in mod_by_id]
        dropped = tuple(mid for mid in real_mids if mod_by_id[mid].feature_id != chosen)
        has_base = any(mid.startswith("base:") for mid in conflict.modification_ids)
        if not dropped and not has_base:
            raise ConflictResolutionError(
                f"MUTUALLY_EXCLUSIVE override {chosen!r} for {rec.conflict_id!r} dropped 0 modifications"
            )
        return ResolvedConflictOutcome(
            conflict=conflict,
            record=rec,
            classification=ConflictClassification.MUTUALLY_EXCLUSIVE,
            strategy=ConflictStrategy.EXCLUSIVE,
            disposition="USER_OVERRIDE_EXCLUSIVE",
            action_taken=f"user selected {chosen!r} via conflict_overrides ({rec.action})",
            dropped_modification_ids=dropped,
        )

    def _resolve_composable(
        self,
        conflict: ConflictRecord,
        rec: ConflictResolutionRecord,
        mod_by_id: Mapping[str, Modification],
    ) -> ResolvedConflictOutcome:
        if not rec.executor_implemented:
            raise ConflictResolutionError(
                f"COMPOSABLE policy {rec.conflict_id!r} (strategy={rec.strategy.value}, "
                f"legacy_rule={rec.legacy_rule}) has executor_implemented=False; fail closed"
            )
        if rec.strategy in (ConflictStrategy.REJECT, ConflictStrategy.EXCLUSIVE):
            raise ConflictResolutionError(
                f"policy {rec.conflict_id!r} cannot use {rec.strategy.value} under COMPOSABLE"
            )

        real_mids = [mid for mid in conflict.modification_ids if mid in mod_by_id]
        has_base = any(mid.startswith("base:") for mid in conflict.modification_ids)
        chained_hook = (
            (rec.target_symbol or rec.site_key or conflict.symbol_id)
            if rec.strategy == ConflictStrategy.CHAIN
            else None
        )

        # Concrete Disposition A: explicit winner / drop features
        if rec.drop_features or rec.winner_feature:
            if rec.drop_features:
                dropped = tuple(
                    mid for mid in real_mids if mod_by_id[mid].feature_id in rec.drop_features
                )
            else:
                dropped = tuple(
                    mid for mid in real_mids if mod_by_id[mid].feature_id != rec.winner_feature
                )
            if dropped:
                return ResolvedConflictOutcome(
                    conflict=conflict,
                    record=rec,
                    classification=ConflictClassification.COMPOSABLE,
                    strategy=rec.strategy,
                    disposition="WINNER_DROP",
                    action_taken=f"{rec.strategy.value} winner/drop: {rec.action}",
                    dropped_modification_ids=dropped,
                    chained_hook_id=chained_hook,
                    composer_id=rec.composer_id,
                )
            if (
                has_base
                and len(real_mids) == 1
                and rec.winner_feature == mod_by_id[real_mids[0]].feature_id
            ):
                return ResolvedConflictOutcome(
                    conflict=conflict,
                    record=rec,
                    classification=ConflictClassification.COMPOSABLE,
                    strategy=rec.strategy,
                    disposition="BASE_OVERRIDE_WINNER",
                    action_taken=f"{rec.strategy.value} overlay winner over base: {rec.action}",
                    dropped_modification_ids=(),
                    chained_hook_id=chained_hook,
                    composer_id=rec.composer_id,
                )

        # Concrete Disposition B: ordered post-placement hook backed by explicit dependency
        if len(real_mids) == 2 and rec.strategy in (
            ConflictStrategy.CHAIN,
            ConflictStrategy.TRANSFORM,
            ConflictStrategy.OVERRIDE,
        ):
            m1, m2 = mod_by_id[real_mids[0]], mod_by_id[real_mids[1]]
            if m1.modification_id in m2.dependencies or m2.modification_id in m1.dependencies:
                return ResolvedConflictOutcome(
                    conflict=conflict,
                    record=rec,
                    classification=ConflictClassification.COMPOSABLE,
                    strategy=rec.strategy,
                    disposition="ORDERED_POST_PLACEMENT",
                    action_taken=f"{rec.strategy.value} ordered post-placement hook: {rec.action}",
                    dropped_modification_ids=(),
                    chained_hook_id=chained_hook,
                    composer_id=rec.composer_id,
                )

        # Concrete Disposition C: active integration composer (or integration-derived overlay over base)
        if rec.composer_id is not None and (
            rec.composer_id in self.active_composers
            or (
                has_base
                and len(real_mids) == 1
                and mod_by_id[real_mids[0]].source_type
                == ModificationSourceType.INTEGRATION_DERIVED
            )
        ):
            return ResolvedConflictOutcome(
                conflict=conflict,
                record=rec,
                classification=ConflictClassification.COMPOSABLE,
                strategy=rec.strategy,
                disposition="INTEGRATION_COMPOSER",
                action_taken=f"{rec.strategy.value} via composer {rec.composer_id!r}: {rec.action}",
                dropped_modification_ids=(),
                chained_hook_id=chained_hook,
                composer_id=rec.composer_id,
            )

        # NEVER pass-through no-op for CHAIN/RELOCATE/REBUILD/COMPOSE/TRANSFORM/MANUAL!
        raise ConflictResolutionError(
            f"COMPOSABLE conflict policy {rec.conflict_id!r} (strategy={rec.strategy.value}, "
            f"composer_id={rec.composer_id!r}) has NO concrete disposition for {real_mids} "
            "(no winner/drop elimination, no dependency-backed post-placement ordering, and no active "
            "integration composer); pass-through no-op is prohibited"
        )
