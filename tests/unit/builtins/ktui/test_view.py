"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.view`: which finished calls are kept."""

import time

import pytest
from kohakutui import App

from kohakuterrarium.builtins.ktui.view import KEEP_FINISHED, CreatureView
from kohakuterrarium.builtins.ktui.view_state import Job


@pytest.mark.parametrize(
    "kind, background, seconds, kept",
    [
        ("tool", False, 0.0, False),
        ("tool", False, 5.0, True),
        ("tool", True, 0.0, True),
        # its trace is kept instead
        ("subagent", True, 5.0, False),
    ],
)
def test_calls_worth_a_look_are_kept_when_they_end(kind, background, seconds, kept):
    view = CreatureView(App(backend="test", size=(80, 24)), "c", "coder")
    job = Job(job_id="a", name="bash", kind=kind, background=background)
    job.started = time.monotonic() - seconds
    view.jobs["a"] = job
    assert view.job("a") is job
    assert view.end_job("a", "ok", "printed") is job and not view.jobs
    assert (view.job("a") is job) == kept
    assert (job.status, job.output) == ("ok", "printed")
    assert view.end_job("a", "error") is None and job.status == "ok", "it ends once"


def test_only_the_last_finished_calls_are_kept():
    view = CreatureView(App(backend="test", size=(80, 24)), "c", "coder")
    for i in range(KEEP_FINISHED + 5):
        view.jobs[str(i)] = Job(str(i), "bash", kind="tool", background=True)
        view.end_job(str(i), "ok")
    assert len(view.finished) == KEEP_FINISHED and view.job("4") is None
