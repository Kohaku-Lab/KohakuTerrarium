"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.frame.data`."""

from types import SimpleNamespace

from kohakuterrarium.builtins.ktui.frame.data import at_work
from kohakuterrarium.builtins.ktui.view_state import Job


def _entry(*jobs: Job) -> SimpleNamespace:
    return SimpleNamespace(view=SimpleNamespace(jobs={j.job_id: j for j in jobs}))


def test_the_live_row_says_what_runs_and_what_the_calls_on_screen_wait_for():
    server = Job("bash_1", "bash", kind="tool")
    waits = {"waiting_for": "bash[1] npm run dev", "holder": "bash_1"}
    behind = [Job(f"write_{i}", "write", kind="tool", **waits) for i in (2, 3)]
    other = _entry(Job("read_4", "read", kind="tool"))
    entries = {"a": _entry(server, *behind), "b": other}
    shell = SimpleNamespace(entries=entries, focus_id="a")
    waiting = "2 waiting for bash[1] npm run dev"
    assert at_work(shell, True) == f"2 running · {waiting}"
    assert at_work(shell, False) == waiting
    shell.focus_id = "b"
    assert "waiting" not in at_work(shell, True)
    other.view.jobs["read_4"].asks = True
    assert at_work(shell, False) == "waiting for your answer"
    shell.entries = {"b": _entry()}
    assert at_work(shell, True) == ""
