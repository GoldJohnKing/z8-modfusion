"""ModFusion Next Integration Layer engine and core contracts (Master Prompt §3.12)."""

from .base import (
    IntegrationComposer,
    IntegrationContext,
    IntegrationError,
    IntegrationOutcome,
    IntegrationSpec,
    resolve_modfusion_revision,
)
from .engine import (
    INTEGRATIONS_SCHEMA,
    IntegrationEngine,
    IntegrationReport,
    load_integration_specs,
)

__all__ = [
    "INTEGRATIONS_SCHEMA",
    "IntegrationComposer",
    "IntegrationContext",
    "IntegrationEngine",
    "IntegrationError",
    "IntegrationOutcome",
    "IntegrationReport",
    "IntegrationSpec",
    "load_integration_specs",
    "resolve_modfusion_revision",
]
