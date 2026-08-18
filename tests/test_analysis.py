from chaosnet.experiments.baseline import calculate_baseline
from chaosnet.experiments.recovery import RecoveryDetector, calculate_recovery_score
from chaosnet.models.experiment import MetricSnapshot


def snapshot(latency: float, loss: float = 0) -> MetricSnapshot:
    return MetricSnapshot(
        elapsed_seconds=1,
        latency_ms=latency,
        jitter_ms=1,
        loss_percent=loss,
        dns_ms=20,
        http_ms=80,
        throughput_mbps=10,
        connections=5,
    )


def test_baseline_uses_observed_samples():
    result = calculate_baseline([snapshot(10), snapshot(12), snapshot(14)])
    assert result.latency_ms == 12
    assert result.connections == 5


def test_recovery_requires_sustained_window():
    detector = RecoveryDetector(snapshot(10), sustained_samples=3)
    assert detector.update(snapshot(11))["latency"] is False
    assert detector.update(snapshot(11))["latency"] is False
    status = detector.update(snapshot(11))
    assert status == {
        "gateway": True,
        "internet": True,
        "dns": True,
        "http": True,
        "latency": True,
    }


def test_cleanup_materially_affects_recovery_score():
    verified, components = calculate_recovery_score(
        recovery_seconds=3,
        residual_latency_percent=2,
        residual_loss_percent=0,
        cleanup_verified=True,
    )
    unverified, _ = calculate_recovery_score(
        recovery_seconds=3,
        residual_latency_percent=2,
        residual_loss_percent=0,
        cleanup_verified=False,
    )
    assert verified - unverified == 20
    assert components["Cleanup"] == 100
