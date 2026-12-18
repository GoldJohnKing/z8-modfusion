"""Capability Registry and evidence-backed deduplication (Master Prompt §3.6)."""

from .models import (
    CapabilityResolution,
    CapabilityResolutionStatus,
    CapabilitySpec,
    resolve_modfusion_version,
)
from .registry import CapabilityRegistry, default_z8_capability_registry

__all__ = [
    "CapabilityRegistry",
    "CapabilityResolution",
    "CapabilityResolutionStatus",
    "CapabilitySpec",
    "default_z8_capability_registry",
    "resolve_modfusion_version",
]
