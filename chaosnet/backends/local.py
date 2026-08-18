from __future__ import annotations

import platform

from chaosnet.backends.base import BackendCapabilities, ChaosBackend
from chaosnet.models.experiment import ChaosProfile
from chaosnet.models.network import ChaosPolicy


class UnavailableLocalBackend(ChaosBackend):
    """Honest local placeholder: capabilities stay unavailable until verified."""

    name = f"{platform.system()} local (not configured)"

    async def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities()

    async def apply(self, profile: ChaosProfile, policy: ChaosPolicy | None = None) -> None:
        raise RuntimeError("No verified real network backend is configured. Use Demo Mode.")

    async def update(self, profile: ChaosProfile, elapsed_seconds: float) -> None:
        raise RuntimeError("No verified real network backend is configured. Use Demo Mode.")

    async def remove(self) -> None:
        return None

    async def verify_removed(self) -> bool:
        return True
