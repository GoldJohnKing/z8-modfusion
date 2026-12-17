"""Unified HookRegistry and ChainBuilder (Spec 8.1 & 8.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class HookConflictError(RuntimeError):
    """Raised on duplicate hooks, incompatible calling conventions, or illegal hook combinations."""


class HookMode(StrEnum):
    PRE = "PRE"
    POST = "POST"
    REPLACE = "REPLACE"
    CONDITIONAL = "CONDITIONAL"
    CHAIN = "CHAIN"
    EVENT = "EVENT"


@dataclass(frozen=True)
class HookContract:
    preserve_original: bool = True
    preserve_registers: bool = True
    preserve_stack: bool = True
    restore_control_flow: bool = True
    calling_convention: str = "aapcs64"

    def is_compatible_with(self, other: HookContract) -> bool:
        if self.calling_convention != other.calling_convention:
            return False
        return self.preserve_stack == other.preserve_stack

    def to_dict(self) -> dict[str, Any]:
        return {
            "preserve_original": self.preserve_original,
            "preserve_registers": self.preserve_registers,
            "preserve_stack": self.preserve_stack,
            "restore_control_flow": self.restore_control_flow,
            "calling_convention": self.calling_convention,
        }


@dataclass(frozen=True)
class HookParticipant:
    feature_id: str
    modification_id: str
    handler: str
    priority: int
    mode: HookMode
    contract: HookContract = field(default_factory=HookContract)
    entry_va: int | None = None
    trampoline_va: int | None = None
    after_features: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature_id": self.feature_id,
            "modification_id": self.modification_id,
            "handler": self.handler,
            "priority": self.priority,
            "mode": self.mode.value,
            "contract": self.contract.to_dict(),
            "entry_va": hex(self.entry_va) if self.entry_va is not None else None,
            "trampoline_va": hex(self.trampoline_va) if self.trampoline_va is not None else None,
        }


@dataclass
class HookEntry:
    """All registered participants targeting a single hook point."""

    hook_id: str
    target_symbol: str
    target_va: int | None = None
    participants: list[HookParticipant] = field(default_factory=list)

    def add(self, participant: HookParticipant) -> None:
        for existing in self.participants:
            if (
                existing.feature_id == participant.feature_id
                and existing.handler == participant.handler
            ):
                raise HookConflictError(
                    f"duplicate hook registration on {self.hook_id!r} by "
                    f"{participant.feature_id!r} ({participant.handler!r})"
                )
            if not existing.contract.is_compatible_with(participant.contract):
                raise HookConflictError(
                    f"incompatible hook contract on {self.hook_id!r} between "
                    f"{existing.feature_id!r} ({existing.contract.calling_convention}) and "
                    f"{participant.feature_id!r} ({participant.contract.calling_convention})"
                )
            if existing.mode == HookMode.REPLACE or participant.mode == HookMode.REPLACE:
                raise HookConflictError(
                    f"exclusive REPLACE hook conflict on {self.hook_id!r} between "
                    f"{existing.feature_id!r} ({existing.mode.value}) and "
                    f"{participant.feature_id!r} ({participant.mode.value})"
                )
        self.participants.append(participant)

    def ordered_participants(self) -> list[HookParticipant]:
        """Deterministic order respecting explicit `after_features` and `(priority, feature_id)`."""
        by_feature = {p.feature_id: p for p in self.participants}
        # Cycle check on after_features
        visiting: set[str] = set()
        visited: set[str] = set()

        def _dfs(fid: str) -> None:
            if fid in visiting:
                raise HookConflictError(f"cycle detected in hook chain {self.hook_id!r} at {fid!r}")
            if fid in visited:
                return
            visiting.add(fid)
            p = by_feature.get(fid)
            if p is not None:
                for dep in p.after_features:
                    if dep in by_feature:
                        _dfs(dep)
            visiting.remove(fid)
            visited.add(fid)

        for p in self.participants:
            _dfs(p.feature_id)

        # Kahn's topological sort with deterministic priority tie-breaking
        in_deg: dict[str, int] = {p.modification_id: 0 for p in self.participants}
        edges: dict[str, list[str]] = {p.modification_id: [] for p in self.participants}
        by_mod = {p.modification_id: p for p in self.participants}
        for p in self.participants:
            for dep_feat in p.after_features:
                for other in self.participants:
                    if other.feature_id == dep_feat and other.modification_id != p.modification_id:
                        edges[other.modification_id].append(p.modification_id)
                        in_deg[p.modification_id] += 1

        ready = sorted(
            (mid for mid, deg in in_deg.items() if deg == 0),
            key=lambda mid: (by_mod[mid].priority, by_mod[mid].feature_id, mid),
        )
        out: list[HookParticipant] = []
        while ready:
            cur = ready.pop(0)
            out.append(by_mod[cur])
            for nxt in edges[cur]:
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort(key=lambda mid: (by_mod[mid].priority, by_mod[mid].feature_id, mid))
        if len(out) != len(self.participants):
            raise HookConflictError(f"unresolvable dependency cycle in hook chain {self.hook_id!r}")
        return out


@dataclass(frozen=True)
class HookChainPlan:
    """Complete, auditable hook chain plan synthesized by ChainBuilder (Spec 8.2)."""

    hook_id: str
    target_symbol: str
    target_va: int | None
    head_handler: str
    tail_action: str  # "restore_original" | "terminate"
    ordered_participants: tuple[HookParticipant, ...]
    preserve_original: bool
    calling_convention: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "hook_id": self.hook_id,
            "target_symbol": self.target_symbol,
            "target_va": hex(self.target_va) if self.target_va is not None else None,
            "head_handler": self.head_handler,
            "tail_action": self.tail_action,
            "preserve_original": self.preserve_original,
            "calling_convention": self.calling_convention,
            "participants": [p.to_dict() for p in self.ordered_participants],
        }


class ChainBuilder:
    """Synthesizes deterministic HookChainPlans from multi-participant HookEntries."""

    def build_chain(self, entry: HookEntry) -> HookChainPlan:
        if not entry.participants:
            raise HookConflictError(f"cannot build hook chain for empty HookEntry {entry.hook_id!r}")
        ordered = entry.ordered_participants()
        preserve_orig = all(p.contract.preserve_original for p in ordered)
        return HookChainPlan(
            hook_id=entry.hook_id,
            target_symbol=entry.target_symbol,
            target_va=entry.target_va,
            head_handler=ordered[0].handler,
            tail_action="restore_original" if preserve_orig else "terminate",
            ordered_participants=tuple(ordered),
            preserve_original=preserve_orig,
            calling_convention=ordered[0].contract.calling_convention,
        )


class HookRegistry:
    """Global registry for all hooks across all features (Spec 8.1)."""

    def __init__(self) -> None:
        self._entries: dict[str, HookEntry] = {}
        self._chain_builder = ChainBuilder()

    def register(
        self,
        hook_id: str,
        target_symbol: str,
        participant: HookParticipant,
        *,
        target_va: int | None = None,
    ) -> HookEntry:
        if hook_id not in self._entries:
            self._entries[hook_id] = HookEntry(
                hook_id=hook_id, target_symbol=target_symbol, target_va=target_va
            )
        entry = self._entries[hook_id]
        if target_va is not None and entry.target_va is not None and entry.target_va != target_va:
            raise HookConflictError(
                f"hook {hook_id!r} target_va mismatch: {entry.target_va:#x} vs {target_va:#x}"
            )
        if target_va is not None and entry.target_va is None:
            entry.target_va = target_va
        entry.add(participant)
        return entry

    def get(self, hook_id: str) -> HookEntry:
        return self._entries[hook_id]

    def build_all_chains(self) -> list[HookChainPlan]:
        return [
            self._chain_builder.build_chain(self._entries[k])
            for k in sorted(self._entries)
        ]

    def to_dict(self) -> dict[str, Any]:
        chains = self.build_all_chains()
        return {
            "hook_count": len(chains),
            "chains": [c.to_dict() for c in chains],
        }
