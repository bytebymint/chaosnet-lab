import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect

from chaosnet.backends.base import BackendCapabilities
from chaosnet.backends.demo import DemoChaosBackend
from chaosnet.backends.demo_network import build_demo_devices, build_demo_groups
from chaosnet.experiments.network import (
    calculate_device_health,
    calculate_device_recovery_score,
    rank_device_resilience,
)
from chaosnet.experiments.policy import UnsupportedPolicy, build_policy
from chaosnet.experiments.profiles import PRESET_PROFILES
from chaosnet.models.experiment import ExperimentRecord
from chaosnet.models.network import (
    ChaosPolicy,
    ChaosScope,
    DeviceExperimentResult,
    DeviceMetric,
    OwnedBackendRule,
)
from chaosnet.storage.database import create_session_factory
from chaosnet.ui.bridge import DemoLabController


def test_demo_network_has_fourteen_distinct_devices_and_expected_groups():
    devices = build_demo_devices()
    groups = build_demo_groups()

    assert len(devices) == 14
    assert len({device.id for device in devices}) == 14
    assert all(device.ip.startswith("192.0.2.") for device in devices)
    assert {group.name for group in groups} == {"Gaming", "IoT", "Work"}
    assert devices[-1].display_name == "Unknown Device"


@pytest.mark.parametrize(
    ("scope", "targets"),
    [
        (ChaosScope.ENTIRE_NETWORK, []),
        (ChaosScope.DEVICE, ["phone"]),
        (ChaosScope.DEVICE_GROUP, ["gaming-pc", "ps5", "xbox"]),
        (ChaosScope.LOCAL_HOST, []),
    ],
)
def test_policy_supports_every_scope(scope, targets):
    capabilities = BackendCapabilities(
        network_scope=True,
        device_scope=True,
        group_scope=True,
        local_scope=True,
        exclusions=True,
    )
    policy = build_policy(
        scope=scope,
        profile=PRESET_PROFILES["Unstable Home Network"],
        capabilities=capabilities,
        network_id="demo-authorized-lan",
        interface="DEMO-LAN",
        target_ids=targets,
    )

    assert policy.scope is scope
    assert policy.target_ids == targets
    assert policy.impairments


def test_policy_rejects_unsupported_scope_and_unguaranteed_exclusions():
    profile = PRESET_PROFILES["Bad Wi-Fi"]
    with pytest.raises(UnsupportedPolicy, match="entire_network"):
        build_policy(
            scope=ChaosScope.ENTIRE_NETWORK,
            profile=profile,
            capabilities=BackendCapabilities(local_scope=True),
        )
    with pytest.raises(UnsupportedPolicy, match="exclusions"):
        build_policy(
            scope=ChaosScope.ENTIRE_NETWORK,
            profile=profile,
            capabilities=BackendCapabilities(network_scope=True),
            excluded_target_ids=["camera"],
        )


def test_policy_prevents_target_exclusion_overlap():
    with pytest.raises(ValidationError, match="also be excluded"):
        ChaosPolicy(
            scope=ChaosScope.DEVICE,
            target_ids=["phone"],
            excluded_target_ids=["phone"],
        )


def test_controller_resolves_network_device_group_local_and_exclusions():
    controller = DemoLabController(database_path=Path(":memory:"))
    assert len(controller._active_device_ids()) == 14

    controller.toggleDeviceExclusion("camera")
    assert "camera" not in controller._active_device_ids()
    assert controller.affectedDeviceCount == 13

    controller.selectScope(ChaosScope.DEVICE.value)
    controller.selectDevice("phone")
    assert controller._active_device_ids() == ["phone"]

    controller.selectScope(ChaosScope.DEVICE_GROUP.value)
    controller.selectGroup("gaming")
    assert controller._active_device_ids() == ["gaming-pc", "ps5", "xbox"]

    controller.selectScope(ChaosScope.LOCAL_HOST.value)
    assert controller._active_device_ids() == []


def test_whole_network_recovery_waits_for_devices_and_builds_ranking():
    controller = DemoLabController(database_path=Path(":memory:"))
    controller.setBaselineDuration(5)
    controller.beginBaseline()
    for _ in range(26):
        controller._tick()
    assert controller.state == "READY"

    controller.startChaos()
    controller._phase_elapsed = 30
    controller._tick()
    controller.stopAndRecover()
    for _ in range(50):
        controller._tick()

    assert controller.state == "COMPLETE"
    assert len(controller.resilienceRanking) == 14
    assert controller._record.network_state_before == controller._record.network_state_after
    assert controller._repository.active_state() is None


def test_device_health_uses_only_available_metrics():
    assert calculate_device_health(DeviceMetric()) is None
    assert calculate_device_health(DeviceMetric(reachable=True)) == 100
    assert calculate_device_health(DeviceMetric(reachable=False)) == 0

    baseline = DeviceMetric(latency_ms=10, loss_percent=0, reachable=True)
    impaired = DeviceMetric(latency_ms=180, loss_percent=20, reachable=True)
    assert calculate_device_health(impaired, baseline) < calculate_device_health(baseline, baseline)


def _result(name: str, seconds: float, interruptions: int = 0) -> DeviceExperimentResult:
    baseline = DeviceMetric(latency_ms=10, loss_percent=0, reachable=True)
    recovered = baseline.model_copy(deep=True)
    result = DeviceExperimentResult(
        device_id=name.lower(),
        device_name=name,
        ip="192.0.2.10",
        baseline=baseline,
        recovered=recovered,
        recovery_seconds=seconds,
        connection_interruptions=interruptions,
    )
    result.recovery_score = calculate_device_recovery_score(result)
    return result


def test_device_recovery_scoring_and_ranking_are_measurable():
    fast = _result("Fast", 0)
    medium = _result("Medium", 4)
    slow = _result("Slow", 8, interruptions=3)

    ranked = rank_device_resilience([slow, fast, medium])
    assert [item.device_name for item in ranked] == ["Fast", "Medium", "Slow"]
    assert fast.recovery_score == 100
    assert slow.recovery_score < medium.recovery_score


def test_scope_and_device_results_round_trip_through_json():
    result = _result("Phone", 2.7)
    record = ExperimentRecord(
        profile_name="Unstable Home Network",
        seed="CN-NETWORK",
        scope=ChaosScope.ENTIRE_NETWORK,
        target="Entire Network",
        target_ids=["phone"],
        excluded_target_ids=["camera"],
        network_id="demo-authorized-lan",
        interface="DEMO-LAN",
        detected_devices=14,
        affected_devices=13,
        device_results=[result],
    )

    loaded = ExperimentRecord.model_validate_json(record.model_dump_json())
    assert loaded.scope is ChaosScope.ENTIRE_NETWORK
    assert loaded.device_results[0].device_name == "Phone"
    assert loaded.excluded_target_ids == ["camera"]


def test_legacy_payload_defaults_to_local_host_scope():
    record = ExperimentRecord.model_validate({"profile_name": "Bad Wi-Fi", "seed": "CN-OLD"})
    assert record.scope is ChaosScope.LOCAL_HOST


def test_demo_backend_retains_one_policy_then_removes_only_its_state():
    async def scenario():
        backend = DemoChaosBackend()
        capabilities = await backend.capabilities()
        policy = build_policy(
            scope=ChaosScope.ENTIRE_NETWORK,
            profile=PRESET_PROFILES["Unstable Home Network"],
            capabilities=capabilities,
            excluded_target_ids=["printer"],
        )
        await backend.apply(PRESET_PROFILES["Unstable Home Network"], policy)
        assert backend.policy == policy
        await backend.remove()
        assert backend.policy is None
        assert await backend.verify_removed()

    asyncio.run(scenario())


def test_owned_backend_rule_serialization_is_explicitly_scoped():
    ownership = OwnedBackendRule(
        experiment_id="CN-OWNED",
        scope=ChaosScope.DEVICE_GROUP,
        target_ids=["gaming-pc", "ps5", "xbox"],
        excluded_target_ids=["printer"],
        backend="Safe Demo",
    )
    restored = OwnedBackendRule.model_validate_json(ownership.model_dump_json())
    assert restored.experiment_id == "CN-OWNED"
    assert restored.scope is ChaosScope.DEVICE_GROUP
    assert restored.target_ids == ["gaming-pc", "ps5", "xbox"]


def test_existing_experiment_table_is_incrementally_migrated():
    database = Path("tests/report-output/legacy-network-scope.db")
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    engine = create_engine(f"sqlite:///{database}")
    migrated_engine = None
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                """CREATE TABLE experiments (
                id VARCHAR(32) PRIMARY KEY, profile_name VARCHAR(80) NOT NULL,
                target VARCHAR(120) NOT NULL, backend VARCHAR(80) NOT NULL,
                seed VARCHAR(80) NOT NULL, started_at VARCHAR(64) NOT NULL,
                completed_at VARCHAR(64), recovery_score INTEGER,
                recovery_seconds FLOAT, cleanup_verified BOOLEAN NOT NULL,
                demo_data BOOLEAN NOT NULL, payload_json TEXT NOT NULL
                )"""
            )
        engine.dispose()
        sessions = create_session_factory(database)
        migrated_engine = sessions.kw["bind"]
        columns = {column["name"] for column in inspect(migrated_engine).get_columns("experiments")}
        assert {"scope", "network_id", "interface", "affected_devices"} <= columns
    finally:
        engine.dispose()
        if migrated_engine is not None:
            migrated_engine.dispose()
        database.unlink(missing_ok=True)
