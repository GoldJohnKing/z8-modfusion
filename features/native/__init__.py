"""ModFusion Native Features (``MODFUSION_NATIVE``)."""

from __future__ import annotations

from pathlib import Path

from framework.integration.base import resolve_modfusion_revision

NATIVE_FEATURES_ROOT = Path(__file__).resolve().parent

__all__ = ["NATIVE_FEATURES_ROOT", "resolve_modfusion_revision"]
