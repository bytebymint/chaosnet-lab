from __future__ import annotations

from chaosnet.models.network import DeviceExperimentResult, DeviceMetric


def calculate_device_health(
    metric: DeviceMetric, baseline: DeviceMetric | None = None
) -> int | None:
    """Return a weighted 0-100 score using only metrics that are actually available."""
    factors: list[tuple[float, float]] = []
    if metric.reachable is not None:
        factors.append((1.0 if metric.reachable else 0.0, 0.30))
    if metric.latency_ms is not None:
        reference = max(1.0, (baseline.latency_ms if baseline else None) or 10.0)
        ratio = metric.latency_ms / reference
        factors.append((max(0.0, min(1.0, 1.2 - (ratio - 1) * 0.12)), 0.22))
    if metric.loss_percent is not None:
        factors.append((max(0.0, 1.0 - metric.loss_percent / 20.0), 0.20))
    if metric.connections is not None:
        reference_connections = max(
            1, (baseline.connections if baseline else None) or metric.connections
        )
        factors.append((min(1.0, metric.connections / reference_connections), 0.10))
    if metric.dns_success is not None:
        factors.append((1.0 if metric.dns_success else 0.0, 0.09))
    if metric.probe_success is not None:
        factors.append((1.0 if metric.probe_success else 0.0, 0.09))
    if not factors:
        return None
    weight = sum(item[1] for item in factors)
    return round(100 * sum(value * item_weight for value, item_weight in factors) / weight)


def calculate_device_recovery_score(result: DeviceExperimentResult) -> int:
    recovery_seconds = result.recovery_seconds if result.recovery_seconds is not None else 30
    recovery = max(0, 100 - round(recovery_seconds * 4))
    interruptions = max(0, 100 - result.connection_interruptions * 8)
    recovered_health = calculate_device_health(result.recovered or DeviceMetric(), result.baseline)
    health = recovered_health if recovered_health is not None else 50
    return round(recovery * 0.45 + interruptions * 0.25 + health * 0.30)


def rank_device_resilience(
    results: list[DeviceExperimentResult],
) -> list[DeviceExperimentResult]:
    return sorted(
        results,
        key=lambda item: (
            item.recovery_score if item.recovery_score is not None else -1,
            -(item.recovery_seconds or 10_000),
        ),
        reverse=True,
    )
