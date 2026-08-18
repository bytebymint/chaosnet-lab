from __future__ import annotations

from enum import StrEnum


class ExperimentState(StrEnum):
    IDLE = "IDLE"
    PREPARING = "PREPARING"
    BASELINING = "BASELINING"
    READY = "READY"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"
    RECOVERY = "RECOVERY"
    COMPLETE = "COMPLETE"
    FAILED_TO_PREPARE = "FAILED_TO_PREPARE"
    FAILED_TO_APPLY = "FAILED_TO_APPLY"
    FAILED_TO_STOP = "FAILED_TO_STOP"
    RECOVERY_WARNING = "RECOVERY_WARNING"


TERMINAL_STATES = {
    ExperimentState.COMPLETE,
    ExperimentState.FAILED_TO_PREPARE,
    ExperimentState.FAILED_TO_APPLY,
    ExperimentState.FAILED_TO_STOP,
    ExperimentState.RECOVERY_WARNING,
}
