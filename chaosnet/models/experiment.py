from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


class Direction(StrEnum):
    BOTH = "both"
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class Impairment(BaseModel):
    latency_ms: float = Field(default=0, ge=0, le=10_000)
    jitter_ms: float = Field(default=0, ge=0, le=5_000)
    loss_percent: float = Field(default=0, ge=0, le=100)
    bandwidth_mbps: float | None = Field(default=None, gt=0)
    blackout: bool = False
    dns_failure: bool = False
    mtu_bytes: int | None = Field(default=None, ge=576, le=9_000)
    direction: Direction = Direction.BOTH


class ProfilePoint(BaseModel):
    at_seconds: float = Field(ge=0)
    impairment: Impairment


class ChaosProfile(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = ""
    duration_seconds: float = Field(default=60, gt=0, le=86_400)
    points: list[ProfilePoint] = Field(min_length=1)
    simulation_notice: str = (
        "A bounded simulation profile; it does not claim to reproduce a carrier or service exactly."
    )


class MetricSnapshot(BaseModel):
    elapsed_seconds: float = Field(ge=0)
    latency_ms: float | None = None
    jitter_ms: float | None = None
    loss_percent: float | None = None
    dns_ms: float | None = None
    http_ms: float | None = None
    throughput_mbps: float | None = None
    connections: int | None = None


class ExperimentRecord(BaseModel):
    id: str = Field(default_factory=lambda: f"CN-{uuid4().hex[:8].upper()}")
    profile_name: str
    target: str = "Local Computer"
    scope: ChaosScope = Field(default_factory=lambda: _local_host_scope())
    target_ids: list[str] = Field(default_factory=list)
    excluded_target_ids: list[str] = Field(default_factory=list)
    network_id: str | None = None
    interface: str | None = None
    backend: str = "demo"
    seed: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    baseline: MetricSnapshot | None = None
    peak: MetricSnapshot | None = None
    recovered: MetricSnapshot | None = None
    recovery_score: int | None = None
    recovery_seconds: float | None = None
    cleanup_verified: bool = False
    demo_data: bool = True
    detected_devices: int = 0
    affected_devices: int = 0
    device_results: list[DeviceExperimentResult] = Field(default_factory=list)
    network_state_before: NetworkStateSnapshot | None = None
    network_state_after: NetworkStateSnapshot | None = None


def _local_host_scope():
    from chaosnet.models.network import ChaosScope

    return ChaosScope.LOCAL_HOST


from chaosnet.models.network import (  # noqa: E402
    ChaosScope,
    DeviceExperimentResult,
    NetworkStateSnapshot,
)

ExperimentRecord.model_rebuild()
