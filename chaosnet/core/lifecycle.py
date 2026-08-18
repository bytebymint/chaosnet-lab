from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from chaosnet.core.state import ExperimentState


class InvalidTransition(ValueError):
    """Raised when an experiment attempts a contradictory state change."""


ALLOWED_TRANSITIONS: dict[ExperimentState, set[ExperimentState]] = {
    ExperimentState.IDLE: {ExperimentState.PREPARING},
    ExperimentState.PREPARING: {
        ExperimentState.BASELINING,
        ExperimentState.FAILED_TO_PREPARE,
    },
    ExperimentState.BASELINING: {
        ExperimentState.READY,
        ExperimentState.FAILED_TO_PREPARE,
    },
    ExperimentState.READY: {ExperimentState.RUNNING, ExperimentState.IDLE},
    ExperimentState.RUNNING: {
        ExperimentState.STOPPING,
        ExperimentState.FAILED_TO_APPLY,
    },
    ExperimentState.STOPPING: {
        ExperimentState.RECOVERY,
        ExperimentState.FAILED_TO_STOP,
    },
    ExperimentState.RECOVERY: {
        ExperimentState.COMPLETE,
        ExperimentState.RECOVERY_WARNING,
    },
    ExperimentState.COMPLETE: {ExperimentState.PREPARING, ExperimentState.IDLE},
    ExperimentState.RECOVERY_WARNING: {ExperimentState.PREPARING, ExperimentState.IDLE},
    ExperimentState.FAILED_TO_PREPARE: {ExperimentState.PREPARING, ExperimentState.IDLE},
    ExperimentState.FAILED_TO_APPLY: {ExperimentState.STOPPING, ExperimentState.IDLE},
    ExperimentState.FAILED_TO_STOP: {ExperimentState.RECOVERY, ExperimentState.IDLE},
}


@dataclass(slots=True)
class TransitionRecord:
    previous: ExperimentState
    current: ExperimentState
    at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(slots=True)
class Lifecycle:
    state: ExperimentState = ExperimentState.IDLE
    history: list[TransitionRecord] = field(default_factory=list)

    def transition(self, target: ExperimentState) -> TransitionRecord:
        if target not in ALLOWED_TRANSITIONS[self.state]:
            raise InvalidTransition(f"Cannot transition from {self.state} to {target}")
        record = TransitionRecord(previous=self.state, current=target)
        self.state = target
        self.history.append(record)
        return record
