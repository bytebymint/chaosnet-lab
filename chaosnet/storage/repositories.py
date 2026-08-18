from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from chaosnet.models.experiment import ExperimentRecord
from chaosnet.models.network import DeviceGroup
from chaosnet.storage.database import (
    ActiveBackendState,
    DeviceGroupRow,
    DeviceLabelRow,
    ExperimentRow,
)


class ExperimentRepository:
    def __init__(self, sessions: sessionmaker) -> None:
        self.sessions = sessions

    def save(self, record: ExperimentRecord) -> None:
        row = ExperimentRow(
            id=record.id,
            profile_name=record.profile_name,
            target=record.target,
            scope=record.scope.value,
            network_id=record.network_id,
            interface=record.interface,
            affected_devices=record.affected_devices,
            backend=record.backend,
            seed=record.seed,
            started_at=record.started_at.isoformat(),
            completed_at=record.completed_at.isoformat() if record.completed_at else None,
            recovery_score=record.recovery_score,
            recovery_seconds=record.recovery_seconds,
            cleanup_verified=record.cleanup_verified,
            demo_data=record.demo_data,
            payload_json=record.model_dump_json(),
        )
        with self.sessions.begin() as session:
            session.merge(row)

    def list_recent(self, limit: int = 30) -> list[ExperimentRecord]:
        with self.sessions() as session:
            statement = select(ExperimentRow).order_by(ExperimentRow.started_at.desc()).limit(limit)
            return [
                ExperimentRecord.model_validate_json(row.payload_json)
                for row in session.scalars(statement)
            ]

    def set_active_state(self, payload: str | None) -> None:
        with self.sessions.begin() as session:
            row = session.get(ActiveBackendState, "active_experiment")
            if payload is None:
                if row:
                    session.delete(row)
            else:
                session.merge(ActiveBackendState(key="active_experiment", value=payload))

    def active_state(self) -> str | None:
        with self.sessions() as session:
            row = session.get(ActiveBackendState, "active_experiment")
            return row.value if row else None

    def save_device_group(self, group: DeviceGroup) -> None:
        with self.sessions.begin() as session:
            session.merge(
                DeviceGroupRow(
                    id=group.id,
                    name=group.name,
                    device_ids_json=json.dumps(group.device_ids),
                )
            )

    def delete_device_group(self, group_id: str) -> None:
        with self.sessions.begin() as session:
            row = session.get(DeviceGroupRow, group_id)
            if row:
                session.delete(row)

    def list_device_groups(self) -> list[DeviceGroup]:
        with self.sessions() as session:
            return [
                DeviceGroup(id=row.id, name=row.name, device_ids=json.loads(row.device_ids_json))
                for row in session.scalars(select(DeviceGroupRow).order_by(DeviceGroupRow.name))
            ]

    def set_device_label(self, device_id: str, label: str | None) -> None:
        with self.sessions.begin() as session:
            row = session.get(DeviceLabelRow, device_id)
            if label:
                session.merge(DeviceLabelRow(device_id=device_id, label=label))
            elif row:
                session.delete(row)

    def device_labels(self) -> dict[str, str]:
        with self.sessions() as session:
            return {
                row.device_id: row.label
                for row in session.scalars(
                    select(DeviceLabelRow).order_by(DeviceLabelRow.device_id)
                )
            }
