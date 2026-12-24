"""What the result of a sub-agent becomes as a job."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.core.jobs.job import JobState
from kohakuterrarium.modules.subagent.result import SubAgentJob, SubAgentResult


@pytest.mark.parametrize(
    "result, running, cancelled, state",
    [
        (SubAgentResult(output="done", success=True), False, False, JobState.DONE),
        (SubAgentResult(success=False, error="boom"), False, False, JobState.ERROR),
        (SubAgentResult(success=False, interrupted=True), False, False, "cancelled"),
        (None, True, False, JobState.RUNNING),
        (None, False, True, "cancelled"),
    ],
)
def test_the_state_of_the_job_of_a_sub_agent(result, running, cancelled, state):
    sub_agent = SimpleNamespace(
        config=SimpleNamespace(name="explore"),
        is_running=running,
        _cancelled=cancelled,
    )
    job = SubAgentJob(sub_agent, "j1")
    job._result = result
    assert job.to_job_status().state == JobState(state)
    told = job.to_job_result()
    if result is None:
        assert told is None
    else:
        assert told.exit_code == (0 if result.success else 1)
        assert (told.output, told.error) == (result.output, result.error)


def test_a_long_output_says_how_much_is_missing():
    assert SubAgentResult(output="short").truncated(max_chars=100) == "short"
    cut = SubAgentResult(output="x" * 5000).truncated(max_chars=2000)
    assert cut.startswith("x" * 2000) and "x" * 2001 not in cut and "3000" in cut
