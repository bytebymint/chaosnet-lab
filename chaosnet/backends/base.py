from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from chaosnet.models.experiment import ChaosProfile
from chaosnet.models.network import ChaosPolicy


@dataclass(frozen=True, slots=True)
class BackendCapabilities:
    latency: bool = False
    loss: bool = False
    jitter: bool = False
    bandwidth: bool = False
    duplication: bool = False
    reorder: bool = False
    blackout: bool = False
    dns_failure: bool = False
    mtu: bool = False
    application_scope: bool = False
    safe_demo: bool = False
    local_scope: bool = False
    device_scope: bool = False
    group_scope: bool = False
    network_scope: bool = False
    exclusions: bool = False
    gateway_mode: bool = False
    bridge_mode: bool = False
    container_mode: bool = False

    def as_dict(self) -> dict[str, bool]:
        return {field: getattr(self, field) for field in self.__dataclass_fields__}


class ChaosBackend(ABC):
    name: str

    @abstractmethod
    async def capabilities(self) -> BackendCapabilities: ...

    @abstractmethod
    async def apply(self, profile: ChaosProfile, policy: ChaosPolicy | None = None) -> None: ...

    @abstractmethod
    async def update(self, profile: ChaosProfile, elapsed_seconds: float) -> None: ...

    @abstractmethod
    async def remove(self) -> None: ...

    @abstractmethod
    async def verify_removed(self) -> bool: ...
