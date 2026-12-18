"""Build Graph Resolver producing deterministic executable DAGs from BuildStageContracts."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from ..core.artifacts import EvidenceStatus, FirmwareArtifact
from ..core.ids import sha256_bytes
from .graph import (
    ACCEPTED_STATES,
    ArtifactContractError,
    ArtifactEdge,
    ArtifactGraphCycleError,
    ArtifactInputBinding,
    ArtifactTransformationGraph,
    BuildStageContract,
    MissingArtifactProducerError,
)
from .store import ArtifactRole, IntermediateArtifactRecord


@dataclass(frozen=True)
class ResolvedBuildGraph:
    """Deterministic resolved execution DAG emitted by BuildGraphResolver."""

    execution_order: tuple[str, ...]
    parallel_waves: tuple[tuple[str, ...], ...]
    stages: dict[str, BuildStageContract]
    edges: tuple[ArtifactEdge, ...]
    input_bindings: tuple[ArtifactInputBinding, ...]
    available_inputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    provided_capabilities: tuple[str, ...] = ()
    embedded_capabilities: tuple[str, ...] = ()
    graph_sha256: str = ""

    def upstream_stages_of(self, stage_id: str) -> tuple[str, ...]:
        return tuple(sorted({e.source_stage for e in self.edges if e.target_stage == stage_id}))

    def downstream_stages_of(self, stage_id: str) -> tuple[str, ...]:
        return tuple(sorted({e.target_stage for e in self.edges if e.source_stage == stage_id}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-artifact-graph/v1",
            "graph_sha256": self.graph_sha256,
            "execution_order": list(self.execution_order),
            "parallel_waves": [list(w) for w in self.parallel_waves],
            "available_inputs": {k: dict(v) for k, v in self.available_inputs.items()},
            "stages": {sid: self.stages[sid].to_dict() for sid in self.execution_order},
            "edges": [e.to_dict() for e in self.edges],
            "input_bindings": [b.to_dict() for b in self.input_bindings],
            "provided_capabilities": list(self.provided_capabilities),
            "embedded_capabilities": list(self.embedded_capabilities),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)


def _normalize_available_inputs(available_inputs: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(available_inputs, dict):
        raise TypeError(
            "available_inputs must be a mapping from artifact_key to profile/artifact metadata"
        )
    normalized: dict[str, dict[str, Any]] = {}
    for key, spec in sorted(available_inputs.items()):
        k = str(key)
        default_state = "pristine_stock_only" if k.startswith("stock_") else "verified_intermediate"
        if isinstance(spec, IntermediateArtifactRecord):
            state = (
                "pristine_stock_only"
                if spec.role in (ArtifactRole.STOCK_PACKAGE, ArtifactRole.STOCK_MAIN)
                else "verified_intermediate"
            )
            normalized[k] = {
                "profile_id": spec.profile_id,
                "state": state,
                "sha256": spec.sha256,
                "verified": spec.verification_status == EvidenceStatus.VERIFIED,
                "provided_capabilities": list(spec.provided_capabilities),
                "embedded_capabilities": list(spec.embedded_capabilities),
            }
        elif isinstance(spec, FirmwareArtifact):
            state = (
                "pristine_stock_only"
                if spec.role in ("stock_package", "stock_main", "raw", "package")
                and not spec.parent_artifact_ids
                else "verified_intermediate"
            )
            normalized[k] = {
                "profile_id": spec.profile_id,
                "state": state,
                "sha256": spec.sha256,
                "verified": True,
                "provided_capabilities": [],
                "embedded_capabilities": list(spec.embedded_capabilities),
            }
        elif isinstance(spec, dict):
            profile_id = spec.get("profile_id")
            if profile_id is None:
                profile_id = spec.get("profile")
            state = str(spec.get("state", default_state))
            if state not in ACCEPTED_STATES:
                raise ArtifactContractError(
                    f"available input {k!r} has invalid state {state!r}; "
                    f"expected one of {sorted(ACCEPTED_STATES)}"
                )
            vstat = spec.get("verification_status")
            verified = (
                True
                if vstat is None
                else EvidenceStatus(str(vstat)) == EvidenceStatus.VERIFIED
            )
            normalized[k] = {
                "profile_id": str(profile_id) if profile_id is not None else None,
                "state": state,
                "sha256": str(spec["sha256"]) if spec.get("sha256") is not None else None,
                "verified": verified,
                "provided_capabilities": [str(c) for c in (spec.get("provided_capabilities") or ())],
                "embedded_capabilities": [str(c) for c in (spec.get("embedded_capabilities") or ())],
            }
        elif isinstance(spec, str):
            normalized[k] = {
                "profile_id": spec,
                "state": default_state,
                "sha256": None,
                "verified": True,
                "provided_capabilities": [],
                "embedded_capabilities": [],
            }
        else:
            raise TypeError(
                f"unsupported available_inputs value for {k!r}: {type(spec).__name__}"
            )
    return normalized


def _check_input_contract(
    consumer: BuildStageContract,
    artifact_key: str,
    *,
    actual_profile: str | None,
    actual_state: str,
    verified: bool,
    source_desc: str,
) -> None:
    if not verified:
        raise ArtifactContractError(
            f"stage {consumer.stage_id!r} cannot consume unverified input "
            f"{artifact_key!r} from {source_desc}"
        )
    expected_profile = consumer.expected_profile_for(artifact_key)
    if expected_profile is not None:
        if not actual_profile:
            raise ArtifactContractError(
                f"stage {consumer.stage_id!r} requires profile {expected_profile!r} "
                f"for input {artifact_key!r}, but {source_desc} has unknown profile"
            )
        if actual_profile != expected_profile:
            raise ArtifactContractError(
                f"stage {consumer.stage_id!r} profile mismatch on input {artifact_key!r}: "
                f"expected {expected_profile!r}, got {actual_profile!r} ({source_desc})"
            )
    expected_state = consumer.expected_state_for(artifact_key)
    if actual_state != expected_state:
        raise ArtifactContractError(
            f"stage {consumer.stage_id!r} state mismatch on input {artifact_key!r}: "
            f"expected {expected_state!r}, got {actual_state!r} ({source_desc})"
        )


class BuildGraphResolver:
    """Resolves BuildStageContracts into a deterministic executable artifact DAG."""

    def __init__(self, graph: ArtifactTransformationGraph | None = None) -> None:
        self._graph = graph

    def resolve(
        self,
        requested_stages: Sequence[str] | None,
        available_inputs: dict[str, Any],
        *,
        graph: ArtifactTransformationGraph | None = None,
        enforce_capabilities: bool = False,
    ) -> ResolvedBuildGraph:
        active_graph = graph if graph is not None else self._graph
        if active_graph is None:
            raise ValueError("BuildGraphResolver requires an ArtifactTransformationGraph")

        norm_inputs = _normalize_available_inputs(available_inputs)
        seeds = (
            list(active_graph.stage_ids())
            if requested_stages is None
            else [str(s) for s in requested_stages]
        )
        for sid in seeds:
            active_graph.get_stage(sid)

        requested_set = set(seeds)
        included: dict[str, BuildStageContract] = {}
        visiting: set[str] = set()

        def _include(stage_id: str) -> None:
            if stage_id in included:
                return
            if stage_id in visiting:
                raise ArtifactGraphCycleError(
                    f"cyclic artifact dependency detected involving stage {stage_id!r}"
                )
            visiting.add(stage_id)
            contract = active_graph.get_stage(stage_id)

            for inp in contract.inputs:
                prod = active_graph.producer_for(inp)
                if prod is not None and (prod.stage_id in requested_set or inp not in norm_inputs):
                    if prod.stage_id == contract.stage_id:
                        raise ArtifactGraphCycleError(
                            f"stage {contract.stage_id!r} depends on its own output {inp!r}"
                        )
                    _include(prod.stage_id)
                    _check_input_contract(
                        contract,
                        inp,
                        actual_profile=prod.output_profile,
                        actual_state=prod.output_state,
                        verified=True,
                        source_desc=f"producer stage {prod.stage_id!r}",
                    )
                elif inp in norm_inputs:
                    avail = norm_inputs[inp]
                    _check_input_contract(
                        contract,
                        inp,
                        actual_profile=avail["profile_id"],
                        actual_state=avail["state"],
                        verified=avail["verified"],
                        source_desc="available_inputs",
                    )
                else:
                    raise MissingArtifactProducerError(
                        f"stage {contract.stage_id!r} requires artifact {inp!r}, which is "
                        "neither in available_inputs nor produced by any contract"
                    )

            visiting.remove(stage_id)
            included[stage_id] = contract

        for sid in sorted(requested_set):
            _include(sid)

        edges: list[ArtifactEdge] = []
        bindings: list[ArtifactInputBinding] = []

        for sid in sorted(included):
            contract = included[sid]
            for inp in contract.inputs:
                prod = active_graph.producer_for(inp)
                if prod is not None and prod.stage_id in included and (
                    prod.stage_id in requested_set or inp not in norm_inputs
                ):
                    edges.append(
                        ArtifactEdge(
                            source_stage=prod.stage_id,
                            target_stage=contract.stage_id,
                            artifact_key=inp,
                            profile_id=prod.output_profile,
                        )
                    )
                elif inp in norm_inputs:
                    avail = norm_inputs[inp]
                    bindings.append(
                        ArtifactInputBinding(
                            artifact_key=inp,
                            target_stage=contract.stage_id,
                            profile_id=avail["profile_id"],
                            state=avail["state"],
                            sha256=avail["sha256"],
                        )
                    )

            for opt_inp in contract.optional_inputs:
                prod = active_graph.producer_for(opt_inp)
                if prod is not None and prod.stage_id in included:
                    if prod.stage_id == contract.stage_id:
                        raise ArtifactGraphCycleError(
                            f"stage {contract.stage_id!r} optionally depends on own output {opt_inp!r}"
                        )
                    _check_input_contract(
                        contract,
                        opt_inp,
                        actual_profile=prod.output_profile,
                        actual_state=prod.output_state,
                        verified=True,
                        source_desc=f"optional producer stage {prod.stage_id!r}",
                    )
                    edges.append(
                        ArtifactEdge(
                            source_stage=prod.stage_id,
                            target_stage=contract.stage_id,
                            artifact_key=opt_inp,
                            profile_id=prod.output_profile,
                        )
                    )
                elif opt_inp in norm_inputs:
                    avail = norm_inputs[opt_inp]
                    _check_input_contract(
                        contract,
                        opt_inp,
                        actual_profile=avail["profile_id"],
                        actual_state=avail["state"],
                        verified=avail["verified"],
                        source_desc="optional available_inputs",
                    )
                    bindings.append(
                        ArtifactInputBinding(
                            artifact_key=opt_inp,
                            target_stage=contract.stage_id,
                            profile_id=avail["profile_id"],
                            state=avail["state"],
                            sha256=avail["sha256"],
                        )
                    )

        edges.sort(key=lambda e: (e.source_stage, e.target_stage, e.artifact_key))
        bindings.sort(key=lambda b: (b.target_stage, b.artifact_key))

        # Wave-based deterministic Kahn topological sort
        adj: dict[str, set[str]] = {sid: set() for sid in included}
        in_deg: dict[str, int] = {sid: 0 for sid in included}
        for edge in edges:
            if edge.target_stage not in adj[edge.source_stage]:
                adj[edge.source_stage].add(edge.target_stage)
                in_deg[edge.target_stage] += 1

        wave = sorted(sid for sid, deg in in_deg.items() if deg == 0)
        execution_order: list[str] = []
        parallel_waves: list[tuple[str, ...]] = []
        while wave:
            parallel_waves.append(tuple(wave))
            execution_order.extend(wave)
            next_ready: set[str] = set()
            for cur in wave:
                for nxt in adj[cur]:
                    in_deg[nxt] -= 1
                    if in_deg[nxt] == 0:
                        next_ready.add(nxt)
            wave = sorted(next_ready)

        if len(execution_order) != len(included):
            stuck = sorted(set(included) - set(execution_order))
            raise ArtifactGraphCycleError(
                f"cyclic artifact dependency detected involving stages: {stuck}"
            )

        ordered_stages = {sid: included[sid] for sid in execution_order}

        provided_caps: list[str] = []
        embedded_caps: list[str] = []
        bound_keys = {b.artifact_key for b in bindings}
        for key in sorted(bound_keys):
            for cap in norm_inputs[key]["provided_capabilities"]:
                if cap not in provided_caps:
                    provided_caps.append(cap)
            for cap in norm_inputs[key]["embedded_capabilities"]:
                if cap not in embedded_caps:
                    embedded_caps.append(cap)
        for sid in execution_order:
            st = ordered_stages[sid]
            for cap in st.provides_capabilities:
                if cap not in provided_caps:
                    provided_caps.append(cap)
            for cap in st.embeds_capabilities:
                if cap not in embedded_caps:
                    embedded_caps.append(cap)

        if enforce_capabilities:
            available_caps = set(provided_caps) | set(embedded_caps)
            for sid in execution_order:
                st = ordered_stages[sid]
                missing = [req for req in st.required_capabilities if req not in available_caps]
                if missing:
                    raise ArtifactContractError(
                        f"stage {sid!r} missing required capabilities: {missing}"
                    )

        canonical_payload = {
            "execution_order": execution_order,
            "parallel_waves": [list(w) for w in parallel_waves],
            "stages": {sid: ordered_stages[sid].to_dict() for sid in execution_order},
            "edges": [e.to_dict() for e in edges],
            "input_bindings": [b.to_dict() for b in bindings],
        }
        graph_sha256 = sha256_bytes(
            json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        )

        return ResolvedBuildGraph(
            execution_order=tuple(execution_order),
            parallel_waves=tuple(parallel_waves),
            stages=ordered_stages,
            edges=tuple(edges),
            input_bindings=tuple(bindings),
            available_inputs=norm_inputs,
            provided_capabilities=tuple(provided_caps),
            embedded_capabilities=tuple(embedded_caps),
            graph_sha256=graph_sha256,
        )
