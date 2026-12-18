"""FirmwareProfileAdapter normalizing upstream base builders into FirmwareArtifact + Profile."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from framework.core.artifacts import FirmwareArtifact
from framework.knowledge.profile import FirmwareProfile, ProfileRegistry


@dataclass
class FirmwareProfileAdapter:
    """Bridges upstream base builders (e.g., fenestra-z8 from-stock) into ModFusion Profiles."""

    firmware_root: Path

    def adapt_file(
        self,
        path: Path,
        *,
        container_format: str = "raw-main",
        preferred_profile_id: str | None = None,
    ) -> tuple[FirmwareArtifact, FirmwareProfile]:
        artifact = FirmwareArtifact.from_file(path, container_format=container_format)
        registry = ProfileRegistry(self.firmware_root)
        profile = registry.identify(artifact, preferred_profile_id=preferred_profile_id)
        return artifact, profile

    def adapt_bytes(
        self,
        data: bytes,
        *,
        filename: str = "main.main",
        container_format: str = "raw-main",
        preferred_profile_id: str | None = None,
    ) -> tuple[FirmwareArtifact, FirmwareProfile]:
        artifact = FirmwareArtifact.from_bytes(
            data, filename=filename, container_format=container_format
        )
        registry = ProfileRegistry(self.firmware_root)
        profile = registry.identify(artifact, preferred_profile_id=preferred_profile_id)
        return artifact, profile
