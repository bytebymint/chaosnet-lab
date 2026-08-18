from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class EventCategory(StrEnum):
    SYSTEM = "SYSTEM"
    EXPERIMENT = "EXPERIMENT"
    CHAOS = "CHAOS"
    NETWORK = "NETWORK"
    DNS = "DNS"
    HTTP = "HTTP"
    TCP = "TCP"
    APPLICATION = "APPLICATION"
    DEVICE = "DEVICE"
    GROUP = "GROUP"
    PROBE = "PROBE"
    RECOVERY = "RECOVERY"
    WARNING = "WARNING"
    ERROR = "ERROR"


@dataclass(frozen=True, slots=True)
class TimelineEvent:
    category: EventCategory
    message: str
    subject_type: str = "experiment"
    subject_id: str | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
