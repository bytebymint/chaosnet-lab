from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class ChaosScope(StrEnum):
    ENTIRE_NETWORK = "entire_network"
    DEVICE = "device"
    DEVICE_GROUP = "device_group"
    LOCAL_HOST = "local_host"


class DeploymentMode(StrEnum):
    GATEWAY = "gateway"
    BRIDGE = "bridge"
    CONTAINER = "container_virtual_network"
    LOCAL = "local"


class DeviceRecoveryState(StrEnum):
    NORMAL = "NORMAL"
    IMPAIRED = "IMPAIRED"
    RECOVERING = "RECOVERING"
    STABILIZING = "STABILIZING"
    RECOVERED = "RECOVERED"
    RECOVERY_WARNING = "RECOVERY_WARNING"


class DeviceMetric(BaseModel):
    latency_ms: float | None = Field(default=None, ge=0)
    loss_percent: float | None = Field(default=None, ge=0, le=100)
    traffic_mbps: float | None = Field(default=None, ge=0)
    connections: int | None = Field(default=None, ge=0)
    failures: int = Field(default=0, ge=0)
    reachable: bool | None = None
    dns_success: bool | None = None
    probe_success: bool | None = None


class NetworkDevice(BaseModel):
    id: str
    ip: str
    mac: str | None = None
    detected_name: str | None = None
    user_label: str | None = None
    vendor: str | None = None
    total_transferred_mb: float | None = Field(default=None, ge=0)
    first_seen: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_seen: datetime = Field(default_factory=lambda: datetime.now(UTC))
    online: bool = True
    metric: DeviceMetric = Field(default_factory=DeviceMetric)
    health_score: int | None = Field(default=None, ge=0, le=100)
    experiment_state: DeviceRecoveryState = DeviceRecoveryState.NORMAL

    @property
    def display_name(self) -> str:
        return self.user_label or self.detected_name or "Unknown Device"


class DeviceGroup(BaseModel):
    id: str
    name: str = Field(min_length=1, max_length=80)
    device_ids: list[str] = Field(default_factory=list)


class NetworkStateSnapshot(BaseModel):
    interfaces: list[str] = Field(default_factory=list)
    routing_state: str = "Unknown"
    upstream_gateway: str | None = None
    dns_configuration: str = "Unknown"
    backend_owned_rule_ids: list[str] = Field(default_factory=list)
    known_downstream_device_ids: list[str] = Field(default_factory=list)
    deployment_mode: DeploymentMode = DeploymentMode.LOCAL


class ChaosPolicy(BaseModel):
    experiment_id: str | None = None
    scope: ChaosScope = ChaosScope.ENTIRE_NETWORK
    network_id: str | None = None
    interface: str | None = None
    target_ids: list[str] = Field(default_factory=list)
    excluded_target_ids: list[str] = Field(default_factory=list)
    target_addresses: list[str] = Field(default_factory=list)
    excluded_addresses: list[str] = Field(default_factory=list)
    impairments: list[dict[str, object]] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_targeting(self) -> ChaosPolicy:
        if self.scope in {ChaosScope.DEVICE, ChaosScope.DEVICE_GROUP} and not self.target_ids:
            raise ValueError(f"{self.scope.value} scope requires at least one target ID")
        overlap = set(self.target_ids) & set(self.excluded_target_ids)
        if overlap:
            raise ValueError(f"Targets cannot also be excluded: {sorted(overlap)}")
        if self.scope is ChaosScope.LOCAL_HOST and self.excluded_target_ids:
            raise ValueError("Local host scope does not support downstream exclusions")
        address_overlap = set(self.target_addresses) & set(self.excluded_addresses)
        if address_overlap:
            raise ValueError(f"Target addresses cannot also be excluded: {sorted(address_overlap)}")
        return self


class DeviceExperimentResult(BaseModel):
    device_id: str
    device_name: str
    ip: str
    baseline: DeviceMetric
    peak: DeviceMetric | None = None
    recovered: DeviceMetric | None = None
    recovery_seconds: float | None = Field(default=None, ge=0)
    recovery_score: int | None = Field(default=None, ge=0, le=100)
    connection_interruptions: int = Field(default=0, ge=0)


class OwnedBackendRule(BaseModel):
    experiment_id: str
    scope: ChaosScope
    interface: str | None = None
    network_id: str | None = None
    target_ids: list[str] = Field(default_factory=list)
    excluded_target_ids: list[str] = Field(default_factory=list)
    backend: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
