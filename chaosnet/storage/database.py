from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import Boolean, Float, Integer, String, Text, create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


def data_directory() -> Path:
    override = os.environ.get("CHAOSNET_DATA_DIR")
    if override:
        path = Path(override)
    elif os.name == "nt":
        path = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ChaosNet"
    else:
        path = Path.home() / ".local" / "share" / "chaosnet"
    path.mkdir(parents=True, exist_ok=True)
    return path


class Base(DeclarativeBase):
    pass


class ExperimentRow(Base):
    __tablename__ = "experiments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    profile_name: Mapped[str] = mapped_column(String(80))
    target: Mapped[str] = mapped_column(String(120))
    scope: Mapped[str] = mapped_column(String(40), default="local_host")
    network_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    interface: Mapped[str | None] = mapped_column(String(80), nullable=True)
    affected_devices: Mapped[int] = mapped_column(Integer, default=0)
    backend: Mapped[str] = mapped_column(String(80))
    seed: Mapped[str] = mapped_column(String(80))
    started_at: Mapped[str] = mapped_column(String(64))
    completed_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recovery_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recovery_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    cleanup_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    demo_data: Mapped[bool] = mapped_column(Boolean, default=True)
    payload_json: Mapped[str] = mapped_column(Text)


class ActiveBackendState(Base):
    __tablename__ = "active_backend_state"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class DeviceGroupRow(Base):
    __tablename__ = "device_groups"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    device_ids_json: Mapped[str] = mapped_column(Text, default="[]")


class DeviceLabelRow(Base):
    __tablename__ = "device_labels"

    device_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))


def create_session_factory(database_path: Path | str | None = None) -> sessionmaker:
    path = database_path or data_directory() / "chaosnet.db"
    url = "sqlite:///:memory:" if str(path) == ":memory:" else f"sqlite:///{path}"
    engine = create_engine(url, future=True)
    Base.metadata.create_all(engine)
    _migrate_experiment_table(engine)
    return sessionmaker(engine, expire_on_commit=False)


def _migrate_experiment_table(engine) -> None:
    """Incrementally add network-scope columns without replacing existing history."""
    existing = {column["name"] for column in inspect(engine).get_columns("experiments")}
    migrations = {
        "scope": "ALTER TABLE experiments ADD COLUMN scope VARCHAR(40) NOT NULL DEFAULT 'local_host'",
        "network_id": "ALTER TABLE experiments ADD COLUMN network_id VARCHAR(80)",
        "interface": "ALTER TABLE experiments ADD COLUMN interface VARCHAR(80)",
        "affected_devices": (
            "ALTER TABLE experiments ADD COLUMN affected_devices INTEGER NOT NULL DEFAULT 0"
        ),
    }
    with engine.begin() as connection:
        for column, statement in migrations.items():
            if column not in existing:
                connection.exec_driver_sql(statement)
