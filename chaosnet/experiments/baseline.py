from __future__ import annotations

from statistics import fmean

from chaosnet.models.experiment import MetricSnapshot


def _mean(values: list[float | int | None]) -> float | None:
    present = [float(value) for value in values if value is not None]
    return round(fmean(present), 3) if present else None


def calculate_baseline(samples: list[MetricSnapshot]) -> MetricSnapshot:
    if not samples:
        raise ValueError("At least one metric sample is required")
    return MetricSnapshot(
        elapsed_seconds=samples[-1].elapsed_seconds,
        latency_ms=_mean([sample.latency_ms for sample in samples]),
        jitter_ms=_mean([sample.jitter_ms for sample in samples]),
        loss_percent=_mean([sample.loss_percent for sample in samples]),
        dns_ms=_mean([sample.dns_ms for sample in samples]),
        http_ms=_mean([sample.http_ms for sample in samples]),
        throughput_mbps=_mean([sample.throughput_mbps for sample in samples]),
        connections=(
            round(_mean([sample.connections for sample in samples]) or 0)
            if any(sample.connections is not None for sample in samples)
            else None
        ),
    )
