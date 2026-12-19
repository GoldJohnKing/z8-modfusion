"""ModFusion Next Integration Registry and Composers package."""

from __future__ import annotations

from pathlib import Path

INTEGRATION_ROOT = Path(__file__).resolve().parent
REGISTRY_PATH = INTEGRATION_ROOT / "registry" / "integrations.yaml"

__all__ = ["INTEGRATION_ROOT", "REGISTRY_PATH"]
