import pytest

from chaosnet.core.lifecycle import InvalidTransition, Lifecycle
from chaosnet.core.state import ExperimentState


def test_happy_path_has_no_contradictory_states():
    lifecycle = Lifecycle()
    for state in (
        ExperimentState.PREPARING,
        ExperimentState.BASELINING,
        ExperimentState.READY,
        ExperimentState.RUNNING,
        ExperimentState.STOPPING,
        ExperimentState.RECOVERY,
        ExperimentState.COMPLETE,
    ):
        lifecycle.transition(state)
    assert lifecycle.state is ExperimentState.COMPLETE
    assert len(lifecycle.history) == 7


def test_running_cannot_jump_directly_to_complete():
    lifecycle = Lifecycle(state=ExperimentState.RUNNING)
    with pytest.raises(InvalidTransition):
        lifecycle.transition(ExperimentState.COMPLETE)
