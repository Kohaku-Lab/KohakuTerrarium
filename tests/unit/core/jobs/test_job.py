"""Unit tests for :mod:`kohakuterrarium.core.jobs.job` (JobStatus / JobResult / JobStore)."""

import json
from datetime import datetime, timedelta
from threading import Lock

import pytest

from kohakuterrarium.core.jobs.job import (
    JobResult,
    JobState,
    JobStatus,
    JobStore,
    JobType,
    not_named,
    still_running,
    without_job_list,
)
from kohakuterrarium.llm.message import create_message


class TestJobStatusBasics:
    @pytest.mark.parametrize("kind", list(JobType))
    def test_serialization_is_json_safe_and_leaves_the_context_out(self, kind):
        start = datetime(2026, 9, 30, 1, 2, 3)
        # What no copy and no JSON can be made of.
        context = {"handle": Lock()}
        status = JobStatus(
            "job1",
            kind,
            "probe",
            state=JobState.DONE,
            start_time=start,
            end_time=start + timedelta(seconds=2),
            output_lines=3,
            output_bytes=12,
            preview="complete",
            context=context,
        )
        wire = status.to_dict()
        assert json.loads(json.dumps(wire)) == {
            "job_id": "job1",
            "job_type": kind.value,
            "type_name": "probe",
            "state": "done",
            "start_time": "2026-09-30T01:02:03",
            "end_time": "2026-09-30T01:02:05",
            "duration": 2.0,
            "output_lines": 3,
            "output_bytes": 12,
            "preview": "complete",
            "error": None,
            "waiting_for": "",
        }
        assert status.context is context


class TestJobStatusDuration:
    def test_running_duration_uses_now(self):
        start = datetime.now() - timedelta(seconds=2)
        s = JobStatus(
            job_id="j",
            job_type=JobType.TOOL,
            type_name="x",
            state=JobState.RUNNING,
            start_time=start,
        )
        d = s.duration
        # 2s give-or-take wall-clock noise.
        assert 1.5 <= d <= 5.0


@pytest.mark.parametrize(
    "ended, success",
    [
        ({"output": "ok"}, True),
        ({"output": "ok", "exit_code": 0}, True),
        ({"output": "x", "exit_code": 1}, False),
        ({"error": "boom"}, False),
        ({"cancelled": True}, False),
    ],
)
def test_a_result_is_a_success_without_error_stop_or_exit_code(ended, success):
    assert JobResult(job_id="j", **ended).success is success


# ── JobStore ────────────────────────────────────────────────────────


@pytest.fixture
def store() -> JobStore:
    return JobStore(max_completed=5)


def _make_status(jid: str, state: JobState = JobState.PENDING) -> JobStatus:
    return JobStatus(job_id=jid, job_type=JobType.TOOL, type_name="bash", state=state)


class TestJobStoreUpdate:
    def test_an_update_changes_what_it_names_and_an_end_has_its_time(self, store):
        s = _make_status("j", JobState.RUNNING)
        s.output_bytes = 100
        store.register(s)
        out = store.update_status("j", output_lines=10)
        assert (out.output_lines, out.output_bytes) == (10, 100)
        assert out.state is JobState.RUNNING and out.end_time is None
        before = datetime.now()
        out = store.update_status("j", state=JobState.DONE)
        assert out.state is JobState.DONE and out.end_time >= before
        assert (out.output_lines, out.output_bytes) == (10, 100)


class TestJobStoreFilters:
    def test_running_pending_completed_split(self, store):
        store.register(_make_status("r1", JobState.RUNNING))
        store.register(_make_status("p1", JobState.PENDING))
        store.register(_make_status("d1", JobState.DONE))
        store.register(_make_status("e1", JobState.ERROR))
        store.register(_make_status("c1", JobState.CANCELLED))

        running_ids = {j.job_id for j in store.get_running_jobs()}
        pending_ids = {j.job_id for j in store.get_pending_jobs()}
        completed_ids = {j.job_id for j in store.get_completed_jobs()}
        assert running_ids == {"r1"}
        assert pending_ids == {"p1"}
        assert completed_ids == {"d1", "e1", "c1"}


class TestStillRunning:

    def test_running_section_carries_dont_duplicate_hint(self, store):
        # A completion arriving while siblings run reads as "the others
        # failed" without explicit guidance.
        store.register(_make_status("r", JobState.RUNNING))
        out = still_running(store.under_way())
        assert "do not start one again" in out and "take it for failed" in out
        assert still_running([]) == ""

    def test_a_job_the_newest_results_name_is_not_told_again(self, store):
        store.register(_make_status("bash_1", JobState.RUNNING))
        store.register(_make_status("bash_2", JobState.RUNNING))
        before = create_message("user", "bash_2 is what I mean")
        answer = create_message("assistant", "started")
        result = create_message("tool", "bash_1 goes on", tool_call_id="c")
        jobs = not_named(store.under_way(), [before, answer, result])
        assert [job.job_id for job in jobs] == ["bash_2"]

    def test_the_list_comes_off_the_prompt_it_was_put_before(self, store):
        store.register(_make_status("r", JobState.RUNNING))
        said = "## Running Jobs\nis a heading I wrote"
        listed = still_running(store.under_way())
        assert without_job_list(f"{listed}\n\n{said}") == said
        store.register(_make_status("p", JobState.PENDING))
        listed = still_running(store.under_way())
        assert "p, not started" in listed
        assert without_job_list(f"{listed}\n\nhello\n- one") == "hello\n- one"
        assert without_job_list(f"hello {listed}") == f"hello {listed}"

    def test_the_list_of_an_older_session_comes_off_too(self):
        listed = (
            "## Running Jobs\n- bash_1: running\n(These background tasks are ALIVE — "
            "results arrive automatically in later turns. Do NOT restart or duplicate "
            "them, and do NOT treat them as failed.)\n\n## Pending Jobs\n- bash_2: pending"
        )
        assert without_job_list(f"{listed}\n\nhello") == "hello"
