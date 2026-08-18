import asyncio
from pathlib import Path

from chaosnet.backends.demo import DemoChaosBackend
from chaosnet.experiments.profiles import PRESET_PROFILES
from chaosnet.models.experiment import ExperimentRecord, MetricSnapshot
from chaosnet.models.network import ChaosScope, DeviceExperimentResult, DeviceMetric
from chaosnet.reporting.report import export_reports, report_markdown


def test_demo_backend_never_claims_real_rules():
    async def scenario():
        backend = DemoChaosBackend()
        capabilities = await backend.capabilities()
        assert capabilities.safe_demo is True
        await backend.apply(PRESET_PROFILES["Bad Wi-Fi"])
        assert backend.active is True
        await backend.remove()
        assert await backend.verify_removed() is True

    asyncio.run(scenario())


def test_report_discloses_demo_data_and_cleanup():
    metric = MetricSnapshot(elapsed_seconds=1, latency_ms=10, loss_percent=0)
    record = ExperimentRecord(
        profile_name="Bad Wi-Fi",
        seed="CN-123",
        baseline=metric,
        peak=metric,
        recovered=metric,
        recovery_score=96,
        recovery_seconds=2.4,
        cleanup_verified=True,
    )
    markdown = report_markdown(record)
    assert "DEMO DATA" in markdown
    assert "Configured conditions and observed impact" in markdown
    outputs = export_reports(record, Path("tests/report-output"))
    assert set(outputs) == {"markdown", "html", "json"}
    assert all(path.exists() for path in outputs.values())
    for path in outputs.values():
        path.unlink()


def test_network_report_includes_scope_exclusions_and_per_device_recovery():
    baseline = DeviceMetric(latency_ms=8, loss_percent=0, reachable=True)
    result = DeviceExperimentResult(
        device_id="gaming-pc",
        device_name="Gaming PC",
        ip="192.0.2.17",
        baseline=baseline,
        peak=DeviceMetric(latency_ms=160, loss_percent=8, reachable=True),
        recovered=baseline,
        recovery_seconds=1.8,
        recovery_score=96,
        connection_interruptions=1,
    )
    record = ExperimentRecord(
        profile_name="Unstable Home Network",
        seed="CN-REPORT",
        scope=ChaosScope.ENTIRE_NETWORK,
        target="Entire Network",
        network_id="demo-authorized-lan",
        interface="DEMO-LAN",
        excluded_target_ids=["printer"],
        detected_devices=14,
        affected_devices=13,
        device_results=[result],
        recovery_score=94,
        cleanup_verified=True,
    )

    markdown = report_markdown(record)
    assert "**Scope:** ENTIRE NETWORK" in markdown
    assert "Affected devices: 13" in markdown
    assert "Gaming PC" in markdown
    assert "Recovery score: 96 / 100" in markdown
    assert "Chaos rules removed: Verified" in markdown
