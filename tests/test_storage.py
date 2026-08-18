from chaosnet.models.experiment import ExperimentRecord
from chaosnet.models.network import DeviceGroup
from chaosnet.storage.database import create_session_factory
from chaosnet.storage.repositories import ExperimentRepository


def test_experiment_round_trip():
    repository = ExperimentRepository(create_session_factory(":memory:"))
    record = ExperimentRecord(profile_name="Bad Wi-Fi", seed="CN-1", recovery_score=91)
    repository.save(record)
    loaded = repository.list_recent()
    assert loaded[0].id == record.id
    assert loaded[0].recovery_score == 91


def test_active_backend_state_is_explicit():
    repository = ExperimentRepository(create_session_factory(":memory:"))
    repository.set_active_state('{"id":"CN-X","backend":"demo"}')
    assert repository.active_state() is not None
    repository.set_active_state(None)
    assert repository.active_state() is None


def test_device_groups_and_user_labels_are_persisted_separately():
    repository = ExperimentRepository(create_session_factory(":memory:"))
    group = DeviceGroup(id="gaming", name="Gaming", device_ids=["gaming-pc", "ps5"])
    repository.save_device_group(group)
    repository.set_device_label("unknown-14", "Living Room TV")

    assert repository.list_device_groups() == [group]
    assert repository.device_labels() == {"unknown-14": "Living Room TV"}

    repository.set_device_label("unknown-14", None)
    repository.delete_device_group("gaming")
    assert repository.device_labels() == {}
    assert repository.list_device_groups() == []
