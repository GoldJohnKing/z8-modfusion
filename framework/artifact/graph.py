"""Artifact Transformation Graph contracts modeling real binary input/output DAGs."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

if TYPE_CHECKING:
    from .resolver import ResolvedBuildGraph

ACCEPTED_STATES: frozenset[str] = frozenset({"pristine_stock_only", "verified_intermediate"})

_DEFAULT_PINNED_REVISIONS: dict[str, str] = {
    "fenestra_z8": "c027a6b64e8c37a64be4e6976674aace52ad90f4",
    "nikon_firmware_patch": "25fefa1e17f321ee285bea77b3c54427f9912e4b",
    "z8_single_point_subject_detection": "f1f6ac97fc7eff3b04bfbce72c23597a351f88f0",
    "z8_card_wav": "2e3fdebc84fe3f2fdde0a2dd3d15cb4b41d526a6",
    "expeed7_models": "ba7270a658793eb3cb0d1136e5aa2241d54ccb0c",
    "nikon_fw_key_tool": "33426e892afd329a3b366b73776bcf53b9ac4ee8",
}


class ArtifactGraphError(RuntimeError):
    """Base error for Artifact Transformation Graph and Build Graph Resolver."""


class ArtifactGraphCycleError(ArtifactGraphError):
    """Raised when a cycle exists among BuildStageContract artifact dependencies."""


class MissingArtifactProducerError(ArtifactGraphError):
    """Raised when a required input artifact is neither available nor produced by any stage."""


class ArtifactContractError(ArtifactGraphError):
    """Raised on stage contract violations, duplicate stages/producers, or profile/state mismatch."""


class DuplicateArtifactProducerError(ArtifactContractError):
    """Raised when more than one BuildStageContract claims to produce the same output artifact key."""


@dataclass(frozen=True)
class BuildStageContract:
    """Declarative input/output contract for a single build or transformation stage."""

    stage_id: str
    adapter_id: str
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    accepted_input_profile: str | None = None
    output_profile: str | None = None
    accepted_state: str = "verified_intermediate"
    required_capabilities: tuple[str, ...] = ()
    provides_capabilities: tuple[str, ...] = ()
    embeds_capabilities: tuple[str, ...] = ()
    upstream_id: str | None = None
    upstream_revision: str | None = None
    optional_inputs: tuple[str, ...] = ()
    input_profiles: dict[str, str] = field(default_factory=dict)
    input_states: dict[str, str] = field(default_factory=dict)
    output_state: str = "verified_intermediate"

    def __post_init__(self) -> None:
        if not self.stage_id or not isinstance(self.stage_id, str):
            raise ValueError(f"stage_id must be a non-empty string, got {self.stage_id!r}")
        if not self.adapter_id or not isinstance(self.adapter_id, str):
            raise ValueError(f"adapter_id must be a non-empty string, got {self.adapter_id!r}")
        if self.accepted_state not in ACCEPTED_STATES:
            raise ArtifactContractError(
                f"stage {self.stage_id!r} invalid accepted_state {self.accepted_state!r}; "
                f"expected one of {sorted(ACCEPTED_STATES)}"
            )
        if self.output_state not in ACCEPTED_STATES:
            raise ArtifactContractError(
                f"stage {self.stage_id!r} invalid output_state {self.output_state!r}; "
                f"expected one of {sorted(ACCEPTED_STATES)}"
            )
        for inp_key, st in (self.input_states or {}).items():
            if st not in ACCEPTED_STATES:
                raise ArtifactContractError(
                    f"stage {self.stage_id!r} invalid input_states[{inp_key!r}]={st!r}"
                )
        object.__setattr__(self, "inputs", tuple(str(x) for x in self.inputs))
        object.__setattr__(self, "outputs", tuple(str(x) for x in self.outputs))
        object.__setattr__(self, "optional_inputs", tuple(str(x) for x in self.optional_inputs))
        object.__setattr__(
            self, "required_capabilities", tuple(str(x) for x in self.required_capabilities)
        )
        object.__setattr__(
            self, "provides_capabilities", tuple(str(x) for x in self.provides_capabilities)
        )
        object.__setattr__(
            self, "embeds_capabilities", tuple(str(x) for x in self.embeds_capabilities)
        )
        object.__setattr__(
            self, "input_profiles", {str(k): str(v) for k, v in (self.input_profiles or {}).items()}
        )
        object.__setattr__(
            self, "input_states", {str(k): str(v) for k, v in (self.input_states or {}).items()}
        )

    def expected_profile_for(self, artifact_key: str) -> str | None:
        if artifact_key in self.input_profiles:
            return self.input_profiles[artifact_key]
        return self.accepted_input_profile

    def expected_state_for(self, artifact_key: str) -> str:
        if artifact_key in self.input_states:
            return self.input_states[artifact_key]
        return self.accepted_state

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "adapter_id": self.adapter_id,
            "inputs": list(self.inputs),
            "optional_inputs": list(self.optional_inputs),
            "outputs": list(self.outputs),
            "accepted_input_profile": self.accepted_input_profile,
            "input_profiles": dict(self.input_profiles),
            "output_profile": self.output_profile,
            "accepted_state": self.accepted_state,
            "input_states": dict(self.input_states),
            "output_state": self.output_state,
            "required_capabilities": list(self.required_capabilities),
            "provides_capabilities": list(self.provides_capabilities),
            "embeds_capabilities": list(self.embeds_capabilities),
            "upstream_id": self.upstream_id,
            "upstream_revision": self.upstream_revision,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BuildStageContract:
        return cls(
            stage_id=str(data["stage_id"]),
            adapter_id=str(data["adapter_id"]),
            inputs=tuple(data.get("inputs") or ()),
            optional_inputs=tuple(data.get("optional_inputs") or ()),
            outputs=tuple(data.get("outputs") or ()),
            accepted_input_profile=(
                str(data["accepted_input_profile"])
                if data.get("accepted_input_profile") is not None
                else None
            ),
            output_profile=(
                str(data["output_profile"]) if data.get("output_profile") is not None else None
            ),
            accepted_state=str(data.get("accepted_state", "verified_intermediate")),
            required_capabilities=tuple(data.get("required_capabilities") or ()),
            provides_capabilities=tuple(data.get("provides_capabilities") or ()),
            embeds_capabilities=tuple(data.get("embeds_capabilities") or ()),
            upstream_id=(
                str(data["upstream_id"]) if data.get("upstream_id") is not None else None
            ),
            upstream_revision=(
                str(data["upstream_revision"])
                if data.get("upstream_revision") is not None
                else None
            ),
            input_profiles=dict(data.get("input_profiles") or {}),
            input_states=dict(data.get("input_states") or {}),
            output_state=str(data.get("output_state", "verified_intermediate")),
        )


@dataclass(frozen=True)
class ArtifactEdge:
    """Executable artifact dataflow edge between producer stage and consumer stage."""

    source_stage: str
    target_stage: str
    artifact_key: str
    profile_id: str | None = None

    @property
    def source(self) -> str:
        return self.source_stage

    @property
    def target(self) -> str:
        return self.target_stage

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_stage": self.source_stage,
            "target_stage": self.target_stage,
            "artifact_key": self.artifact_key,
            "profile_id": self.profile_id,
        }


@dataclass(frozen=True)
class ArtifactInputBinding:
    """Binding of an external/cached available input artifact to a stage."""

    artifact_key: str
    target_stage: str
    profile_id: str | None = None
    state: str = "pristine_stock_only"
    sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_key": self.artifact_key,
            "target_stage": self.target_stage,
            "profile_id": self.profile_id,
            "state": self.state,
            "sha256": self.sha256,
        }


class ArtifactTransformationGraph:
    """DAG of BuildStageContracts wired strictly by input/output artifact keys."""

    def __init__(self, contracts: Iterable[BuildStageContract] = ()) -> None:
        self._stages: dict[str, BuildStageContract] = {}
        self._producers: dict[str, str] = {}
        for contract in contracts:
            self.add_contract(contract)

    def add_contract(self, contract: BuildStageContract) -> None:
        if contract.stage_id in self._stages:
            raise ArtifactContractError(f"duplicate stage_id in graph: {contract.stage_id!r}")
        for out_key in contract.outputs:
            if out_key in self._producers:
                raise DuplicateArtifactProducerError(
                    f"artifact {out_key!r} has duplicate producers: "
                    f"{self._producers[out_key]!r} and {contract.stage_id!r}"
                )
        self._stages[contract.stage_id] = contract
        for out_key in contract.outputs:
            self._producers[out_key] = contract.stage_id

    def stage_ids(self) -> list[str]:
        return list(self._stages.keys())

    def stages(self) -> list[BuildStageContract]:
        return list(self._stages.values())

    def get_stage(self, stage_id: str) -> BuildStageContract:
        if stage_id not in self._stages:
            raise ArtifactContractError(
                f"unknown stage_id {stage_id!r}; registered: {sorted(self._stages)}"
            )
        return self._stages[stage_id]

    def producer_for(self, artifact_key: str) -> BuildStageContract | None:
        sid = self._producers.get(artifact_key)
        return self._stages[sid] if sid is not None else None

    def check_cycles(self) -> None:
        """Detect cycles across all registered contracts using Kahn's algorithm."""
        adj: dict[str, set[str]] = {sid: set() for sid in self._stages}
        in_deg: dict[str, int] = {sid: 0 for sid in self._stages}

        for contract in self._stages.values():
            for inp in (*contract.inputs, *contract.optional_inputs):
                prod = self.producer_for(inp)
                if prod is None:
                    continue
                if prod.stage_id == contract.stage_id:
                    raise ArtifactGraphCycleError(
                        f"stage {contract.stage_id!r} depends on its own output {inp!r}"
                    )
                if contract.stage_id not in adj[prod.stage_id]:
                    adj[prod.stage_id].add(contract.stage_id)
                    in_deg[contract.stage_id] += 1

        ready = sorted(sid for sid, deg in in_deg.items() if deg == 0)
        visited = 0
        while ready:
            cur = ready.pop(0)
            visited += 1
            for nxt in sorted(adj[cur]):
                in_deg[nxt] -= 1
                if in_deg[nxt] == 0:
                    ready.append(nxt)
                    ready.sort()

        if visited != len(self._stages):
            stuck = sorted(sid for sid, deg in in_deg.items() if deg > 0)
            raise ArtifactGraphCycleError(
                f"cyclic artifact dependency detected involving stages: {stuck}"
            )

    def resolve(
        self,
        requested_stages: Sequence[str] | None,
        available_inputs: dict[str, Any],
        *,
        enforce_capabilities: bool = False,
    ) -> ResolvedBuildGraph:
        """Resolve an executable DAG from requested stages and available inputs."""
        from .resolver import BuildGraphResolver

        return BuildGraphResolver(self).resolve(
            requested_stages,
            available_inputs,
            enforce_capabilities=enforce_capabilities,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "modfusion-artifact-contracts/v1",
            "stages": [s.to_dict() for s in self._stages.values()],
            "producers": dict(self._producers),
        }


def _load_pinned_revisions(repo_root: Path | None) -> dict[str, str]:
    revisions = dict(_DEFAULT_PINNED_REVISIONS)
    candidate = (
        Path(repo_root).resolve() / "upstreams" / "upstreams.lock.yaml"
        if repo_root is not None
        else Path(__file__).resolve().parents[2] / "upstreams" / "upstreams.lock.yaml"
    )
    if candidate.is_file():
        raw = yaml.safe_load(candidate.read_text(encoding="utf-8")) or {}
        for item in raw.get("upstreams") or ():
            uid = str(item.get("id", ""))
            commit = str(item.get("commit", ""))
            if uid and commit:
                revisions[uid] = commit
    return revisions


def default_nikon_z8_r32_contracts(
    repo_root: Path | None = None,
) -> tuple[BuildStageContract, ...]:
    """Return the canonical Nikon Z8 C 3.11 -> Fenestra r32 AIO transformation contracts.

    Models parallel fan-out from pristine `stock_package` / `stock_main` to `fenestra_z8`,
    `spaf`, `card_wav`, `nfp`, and `expeed7_models`, converging at `patch_engine` -> `repack`.
    """
    rev = _load_pinned_revisions(repo_root)
    return (
        BuildStageContract(
            stage_id="unpack_stock",
            adapter_id="nikon_fw_key_tool",
            inputs=("stock_package",),
            outputs=("stock_main",),
            accepted_input_profile="nikon-z8-c3.11-stock",
            output_profile="nikon-z8-c3.11-stock",
            accepted_state="pristine_stock_only",
            output_state="pristine_stock_only",
            provides_capabilities=("firmware.xor_key_recovery", "firmware.stock_decrypt"),
            upstream_id="nikon_fw_key_tool",
            upstream_revision=rev["nikon_fw_key_tool"],
        ),
        BuildStageContract(
            stage_id="fenestra_z8",
            adapter_id="fenestra_z8",
            inputs=("stock_package",),
            outputs=("fenestra_base_main",),
            accepted_input_profile="nikon-z8-c3.11-stock",
            output_profile="nikon-z8-c3.11-fenestra-r32",
            accepted_state="pristine_stock_only",
            output_state="verified_intermediate",
            provides_capabilities=("fenestra.pure_el1", "boot-copy-extended-40c00000"),
            embeds_capabilities=(
                "nfp.video_recording",
                "nfp.log_colour",
                "nfp.still_photo_tools",
                "nfp.raw_precapture",
            ),
            upstream_id="fenestra_z8",
            upstream_revision=rev["fenestra_z8"],
        ),
        BuildStageContract(
            stage_id="spaf",
            adapter_id="spaf",
            inputs=("stock_main",),
            outputs=("spaf_modifications",),
            accepted_input_profile="nikon-z8-c3.11-stock",
            output_profile="nikon-z8-c3.11-stock",
            accepted_state="pristine_stock_only",
            output_state="verified_intermediate",
            provides_capabilities=("spaf.single_point_subject_detection",),
            upstream_id="z8_single_point_subject_detection",
            upstream_revision=rev["z8_single_point_subject_detection"],
        ),
        BuildStageContract(
            stage_id="card_wav",
            adapter_id="card_wav",
            inputs=("stock_package",),
            outputs=("card_wav_modifications",),
            accepted_input_profile="nikon-z8-c3.11-stock",
            output_profile="nikon-z8-c3.11-stock",
            accepted_state="pristine_stock_only",
            output_state="verified_intermediate",
            provides_capabilities=("card_wav.custom_shutter_sound",),
            upstream_id="z8_card_wav",
            upstream_revision=rev["z8_card_wav"],
        ),
        BuildStageContract(
            stage_id="nfp",
            adapter_id="nikon_firmware_patch",
            inputs=("stock_package",),
            outputs=("nfp_capabilities_and_audit",),
            accepted_input_profile="nikon-z8-c3.11-stock",
            output_profile="nikon-z8-c3.11-stock",
            accepted_state="pristine_stock_only",
            output_state="verified_intermediate",
            provides_capabilities=(
                "nfp.video_recording",
                "nfp.log_colour",
                "nfp.still_photo_tools",
                "nfp.raw_precapture",
            ),
            upstream_id="nikon_firmware_patch",
            upstream_revision=rev["nikon_firmware_patch"],
        ),
        BuildStageContract(
            stage_id="expeed7_models",
            adapter_id="expeed7_models",
            inputs=("stock_main",),
            outputs=("model_modifications",),
            accepted_input_profile="nikon-z8-c3.11-stock",
            output_profile="nikon-z8-c3.11-stock",
            accepted_state="pristine_stock_only",
            output_state="verified_intermediate",
            provides_capabilities=("models.subject_detection",),
            upstream_id="expeed7_models",
            upstream_revision=rev["expeed7_models"],
        ),
        BuildStageContract(
            stage_id="patch_engine",
            adapter_id="unified_patch_engine",
            inputs=("fenestra_base_main",),
            optional_inputs=(
                "spaf_modifications",
                "card_wav_modifications",
                "nfp_capabilities_and_audit",
                "model_modifications",
            ),
            outputs=("final_main",),
            accepted_input_profile="nikon-z8-c3.11-fenestra-r32",
            input_profiles={
                "spaf_modifications": "nikon-z8-c3.11-stock",
                "card_wav_modifications": "nikon-z8-c3.11-stock",
                "nfp_capabilities_and_audit": "nikon-z8-c3.11-stock",
                "model_modifications": "nikon-z8-c3.11-stock",
            },
            output_profile="nikon-z8-c3.11-fenestra-r32",
            accepted_state="verified_intermediate",
            output_state="verified_intermediate",
            required_capabilities=("fenestra.pure_el1", "boot-copy-extended-40c00000"),
        ),
        BuildStageContract(
            stage_id="repack",
            adapter_id="z8_card_wav_envelope",
            inputs=("final_main", "stock_package"),
            outputs=("final_package",),
            accepted_input_profile="nikon-z8-c3.11-fenestra-r32",
            input_profiles={"stock_package": "nikon-z8-c3.11-stock"},
            output_profile="nikon-z8-c3.11-fenestra-r32",
            accepted_state="verified_intermediate",
            input_states={"stock_package": "pristine_stock_only"},
            output_state="verified_intermediate",
            provides_capabilities=("envelope.nikon_package_repack",),
            upstream_id="z8_card_wav",
            upstream_revision=rev["z8_card_wav"],
        ),
    )
