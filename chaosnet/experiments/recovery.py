from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from chaosnet.models.experiment import MetricSnapshot


@dataclass(slots=True)
class RecoveryDetector:
    baseline: MetricSnapshot
    sustained_samples: int = 5
    latency_tolerance: float = 0.20
    loss_tolerance: float = 1.0
    _recent: deque[MetricSnapshot] = field(default_factory=deque)

    def update(self, sample: MetricSnapshot) -> dict[str, bool]:
        self._recent.append(sample)
        while len(self._recent) > self.sustained_samples:
            self._recent.popleft()
        enough = len(self._recent) == self.sustained_samples
        latency_limit = (self.baseline.latency_ms or 0) * (1 + self.latency_tolerance)
        loss_limit = (self.baseline.loss_percent or 0) + self.loss_tolerance

        def within_loss(item: MetricSnapshot) -> bool:
            return item.loss_percent is not None and item.loss_percent <= loss_limit

        return {
            "gateway": enough
            and all((item.latency_ms or 1e9) <= latency_limit for item in self._recent),
            "internet": enough and all(within_loss(item) for item in self._recent),
            "dns": enough and all(item.dns_ms is not None for item in self._recent),
            "http": enough and all(item.http_ms is not None for item in self._recent),
            "latency": enough
            and all((item.latency_ms or 1e9) <= latency_limit for item in self._recent),
        }


def calculate_recovery_score(
    *,
    recovery_seconds: float,
    residual_latency_percent: float,
    residual_loss_percent: float,
    cleanup_verified: bool,
) -> tuple[int, dict[str, int]]:
    connectivity = max(0, round(100 - recovery_seconds * 3))
    latency = max(0, round(100 - max(0, residual_latency_percent) * 1.5))
    stability = max(0, round(100 - max(0, residual_loss_percent) * 8))
    cleanup = 100 if cleanup_verified else 0
    components = {
        "Connectivity": connectivity,
        "DNS / HTTP": connectivity,
        "Latency": latency,
        "Stability": stability,
        "Cleanup": cleanup,
    }
    weighted = (
        connectivity * 0.25
        + connectivity * 0.15
        + latency * 0.20
        + stability * 0.20
        + cleanup * 0.20
    )
    return round(weighted), components
