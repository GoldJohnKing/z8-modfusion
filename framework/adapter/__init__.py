"""ModFusion Next Adapter Framework."""

from .base import AdapterError, AdapterExecutionContext, AdapterOutput, UpstreamAdapter
from .contract import (
    AdapterContract,
    AdapterInputContract,
    AdapterKind,
    AdapterValidationResult,
)
from .registry import AdapterRegistry

__all__ = [
    "AdapterContract",
    "AdapterError",
    "AdapterExecutionContext",
    "AdapterInputContract",
    "AdapterKind",
    "AdapterOutput",
    "AdapterRegistry",
    "AdapterValidationResult",
    "UpstreamAdapter",
]
