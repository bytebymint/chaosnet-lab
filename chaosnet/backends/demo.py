from __future__ import annotations

from chaosnet.backends.base import BackendCapabilities, ChaosBackend
from chaosnet.models.experiment import ChaosProfile
from chaosnet.models.network import ChaosPolicy


class DemoChaosBackend(ChaosBackend):
    """In-memory backend that never changes the host network."""

    name = "Safe Demo"

    def __init__(self) -> None:
        self.active = False
        self.profile: ChaosProfile | None = None
        self.policy: ChaosPolicy | None = None

    async def capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            latency=True,
            loss=True,
            jitter=True,
            bandwidth=True,
            duplication=True,
            reorder=True,
            blackout=True,
            dns_failure=True,
            mtu=True,
            application_scope=True,
            safe_demo=True,
            local_scope=True,
            device_scope=True,
            group_scope=True,
            network_scope=True,
            exclusions=True,
            gateway_mode=True,
            container_mode=True,
        )

    async def apply(self, profile: ChaosProfile, policy: ChaosPolicy | None = None) -> None:
        self.profile = profile.model_copy(deep=True)
        self.policy = policy.model_copy(deep=True) if policy else None
        self.active = True

    async def update(self, profile: ChaosProfile, elapsed_seconds: float) -> None:
        if not self.active:
            raise RuntimeError("Demo backend is not active")
        self.profile = profile.model_copy(deep=True)

    async def remove(self) -> None:
        self.active = False
        self.profile = None
        self.policy = None

    async def verify_removed(self) -> bool:
        return not self.active
