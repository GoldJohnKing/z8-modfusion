"""Declarative AdapterRegistry discovering and managing Native Upstream Adapters."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import UpstreamAdapter
from .contract import AdapterContract


class AdapterRegistry:
    """Registry of Native Upstream Adapters and their machine-readable contracts."""

    def __init__(self) -> None:
        self._adapters: dict[str, UpstreamAdapter] = {}
        self._contracts: dict[str, AdapterContract] = {}

    def register(self, adapter: UpstreamAdapter) -> None:
        aid = adapter.contract.adapter_id
        if aid in self._adapters:
            raise ValueError(f"duplicate adapter registration: {aid!r}")
        self._adapters[aid] = adapter
        self._contracts[aid] = adapter.contract

    def register_contract(self, contract: AdapterContract) -> None:
        self._contracts[contract.adapter_id] = contract

    def discover_contracts(self, adapters_root: Path) -> list[AdapterContract]:
        found: list[AdapterContract] = []
        root = Path(adapters_root)
        if not root.is_dir():
            return found
        for path in sorted(root.glob("*/adapter.yaml")):
            contract = AdapterContract.from_yaml_file(path)
            self._contracts[contract.adapter_id] = contract
            found.append(contract)
        return found

    def get(self, adapter_id: str) -> UpstreamAdapter:
        if adapter_id not in self._adapters:
            raise KeyError(f"adapter not registered: {adapter_id!r}")
        return self._adapters[adapter_id]

    def get_contract(self, adapter_id: str) -> AdapterContract:
        if adapter_id not in self._contracts:
            raise KeyError(f"adapter contract not found: {adapter_id!r}")
        return self._contracts[adapter_id]

    def list_adapters(self) -> list[UpstreamAdapter]:
        return [self._adapters[k] for k in sorted(self._adapters)]

    def list_contracts(self) -> list[AdapterContract]:
        return [self._contracts[k] for k in sorted(self._contracts)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapters": [c.to_dict() for c in self.list_contracts()],
        }
