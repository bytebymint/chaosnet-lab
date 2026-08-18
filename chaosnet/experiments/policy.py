from __future__ import annotations

from chaosnet.backends.base import BackendCapabilities
from chaosnet.models.experiment import ChaosProfile
from chaosnet.models.network import ChaosPolicy, ChaosScope


class UnsupportedPolicy(ValueError):
    """Raised when the selected backend cannot enforce the requested policy."""


def build_policy(
    *,
    scope: ChaosScope,
    profile: ChaosProfile,
    capabilities: BackendCapabilities,
    network_id: str | None = None,
    interface: str | None = None,
    target_ids: list[str] | None = None,
    excluded_target_ids: list[str] | None = None,
    experiment_id: str | None = None,
    target_addresses: list[str] | None = None,
    excluded_addresses: list[str] | None = None,
) -> ChaosPolicy:
    supported = {
        ChaosScope.ENTIRE_NETWORK: capabilities.network_scope,
        ChaosScope.DEVICE: capabilities.device_scope,
        ChaosScope.DEVICE_GROUP: capabilities.group_scope,
        ChaosScope.LOCAL_HOST: capabilities.local_scope,
    }
    if not supported[scope]:
        raise UnsupportedPolicy(f"{scope.value} is unavailable on the active backend")
    exclusions = excluded_target_ids or []
    if exclusions and not capabilities.exclusions:
        raise UnsupportedPolicy("The active backend cannot guarantee device exclusions")
    impairments = [point.impairment.model_dump(mode="json") for point in profile.points]
    return ChaosPolicy(
        experiment_id=experiment_id,
        scope=scope,
        network_id=network_id,
        interface=interface,
        target_ids=target_ids or [],
        excluded_target_ids=exclusions,
        target_addresses=target_addresses or [],
        excluded_addresses=excluded_addresses or [],
        impairments=impairments,
    )
