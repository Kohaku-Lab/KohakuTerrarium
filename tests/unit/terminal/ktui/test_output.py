"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.output`."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from kohakutui import App

from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.terminal.ktui.history.spent import Usage
from kohakuterrarium.terminal.ktui.output import KtuiOutput
from kohakuterrarium.terminal.ktui.view.drawn import Drawn
from kohakuterrarium.terminal.ktui.view.state import AtLimit, Job
from kohakuterrarium.terminal.ktui.view.view import CreatureView
from kohakuterrarium.testing.output import OutputRecorder


@pytest.fixture
def app():
    app = App(backend="test", size=(80, 30), interrupt="event").start()
    yield app
    app.stop()


def _shell():
    return SimpleNamespace(
        app=SimpleNamespace(batch=nullcontext),
        chrome=SimpleNamespace(chatting=True),
        refresh=lambda: None,
        interactions=SimpleNamespace(
            hold=lambda *args: None, answered_already=lambda *args: None
        ),
    )


class _View(AtLimit):
    tell_wait = CreatureView.tell_wait
    may_allow_more = CreatureView.may_allow_more
    shows_other_versions = CreatureView.shows_other_versions
    _inline = staticmethod(lambda: True)
    processing = False

    def __init__(self):
        names = ("bash_6ebd80", "read_fbce44", "keep_1")
        self.jobs = {name: Job(name, name, "tool") for name in names}
        self.rendered = []
        self.unread = 0
        self.more = False
        self.usage = Usage()

    def end_job(self, job_id, status, output=""):
        return self.jobs.pop(job_id, None)

    def render(self, *args):
        self.rendered.append(args)

    aside = render


def test_background_results_clear_every_delivered_job_and_show_counts():
    view = _View()
    output = KtuiOutput(SimpleNamespace(), view)
    labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]"]
    output.on_activity_with_metadata(
        "background_result",
        "",
        {
            "job_id": "bash_6ebd80",
            "labels": labels,
            "jobs": [{"job_id": "bash_6ebd80"}, {"job_id": "read_fbce44"}],
        },
    )
    assert list(view.jobs) == ["keep_1"]
    assert view.rendered == [
        (
            "notice",
            "↙ background 3 results delivered · read ×2 · bash ×1",
            "accent",
            None,
        )
    ]
    view.rendered.clear()
    output.on_activity_with_metadata(
        "background_result", "", {"job_id": "bash_1", "label": "bash[6ebd80]"}
    )
    assert view.rendered == [
        ("notice", "↙ background result delivered · bash", "accent", None)
    ]


def test_a_call_that_waits_for_another_job_says_so_until_it_goes_on():
    view = _View()
    view.jobs["edit_1"] = job = Job("edit_1", "edit", kind="tool")
    output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
    waiting = {
        "job_id": "edit_1",
        "waiting_for": "bash_6ebd80aa",
        "waiting_for_tool": "bash",
        "waiting_for_about": "npm run build",
    }
    output.on_activity_with_metadata("tool_waiting", "", waiting)
    assert job.where == "waiting for bash npm run build"
    assert job.holder == "bash_6ebd80aa"
    output.on_activity_with_metadata(
        "tool_waiting", "", {"job_id": "edit_1", "waiting_for": ""}
    )
    assert job.where == "foreground" and job.holder == ""
    # A sub-agent's own calls are no jobs of the view.
    output.on_activity_with_metadata("tool_waiting", "", {**waiting, "job_id": "x"})
    assert [r[:2] for r in view.rendered] == [("tool_waits", "edit_1")] * 2


def test_a_call_and_an_output_name_the_machine_they_wait_for():
    view = _View()
    view.jobs["send_1"] = job = Job("send_1", "send_channel", kind="tool")
    output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
    slow = {"waiting_for": "machine:my_desk", "waiting_for_tool": "my_desk"}
    output.on_activity_with_metadata("tool_waiting", "", {"job_id": "send_1", **slow})
    assert job.where == "waiting for my_desk"

    def said():
        found = [one[1] for one in view.rendered if one[0] == "notice"]
        view.rendered.clear()
        return found

    first = {"turn": 1, "to": "far", "machine": "my_desk"}
    second = {"turn": 2, "to": "far", "machine": ""}
    for outputs, words in (
        ([first], ["my_desk"]),
        ([first, second], ["team"]),
        ([second], []),
        ([], []),
    ):
        output.on_activity_with_metadata("output_waits", "", {"outputs": outputs})
        lines = said()
        assert len(lines) == len(words)
        assert all(word in line for word, line in zip(words, lines, strict=True))


def test_a_call_that_never_ran_is_listed_as_not_started_not_as_failed():
    view = _View()
    ended = []
    view.end_job = lambda job_id, status, output="": ended.append((job_id, status))
    output = KtuiOutput(SimpleNamespace(), view)
    for state in ("not_started", "error"):
        md = {"job_id": "bash_1", "error": "Not started.", "final_state": state}
        output.on_activity_with_metadata("tool_error", "[bash[1]] Not started.", md)
    assert ended == [("bash_1", "not_started"), ("bash_1", "error")]
    assert [r[-1] for r in view.rendered] == ["not_started", "error"]


def test_a_sub_agent_goes_by_its_name_not_by_its_jobs():
    view = _View()
    ended = []
    view.traces = SimpleNamespace(end=lambda *args: ended.append(args))
    output = KtuiOutput(SimpleNamespace(), view)
    md = {"job_id": "agent_explore_1", "result": "found", "total_tokens": 9}
    md |= {"cost_usd": 0.25, "turns": 2, "duration": 3}
    md |= {"prompt_tokens": 2500, "completion_tokens": 60, "cached_tokens": 2200}
    output.on_activity_with_metadata("subagent_done", "[agent_explore[1a]] found", md)
    assert view.rendered[0][:3] == ("subagent_end", "agent_explore_1", "explore")
    assert ended[0][0] == "agent_explore_1"
    said = "2 turns · in 2.5k (cache 2.2k) · out 60 · 3.0s"
    assert (ended[0][-1], view.rendered[0][-1]) == (said, said)
    assert view.usage.whole_cost()["cost_usd"] == 0.25


@pytest.mark.parametrize(
    ("shown", "anew"), [("hello", False), ("of another branch", True)]
)
async def test_a_lost_connection_counts_no_money_twice(shown, anew):
    view = _View()
    view.drawn, view.versions = Drawn(), {}
    view.drawn.note("user_message", (shown, None, 1))
    view.reset = lambda on_screen: view.rendered.clear()
    view.usage.add({"prompt_tokens": 1000, "cost_usd": 0.5})
    running = {"job_id": "agent_explore_1", "total_tokens": 9, "cost_usd": 0.25}
    view.usage.report(running)
    output = KtuiOutput(_shell(), view)
    router = OutputRouter(OutputRecorder())
    output.agent = SimpleNamespace(processing=False, output_router=router)
    events = [
        {"type": "user_input", "content": "hello", "turn_index": 1, "event_id": 1},
        {"type": "token_usage", "prompt_tokens": 1000, "cost_usd": 0.5, "event_id": 2},
        {"type": "token_usage", "prompt_tokens": 10, "cost_usd": 0.1, "event_id": 3},
        {"type": "text", "content": "so far", "event_id": 4},
        {"type": "processing_error", "error": "limit", "stop_parts": {"more": 1}},
    ]
    for _ in range(2):
        assert await output.on_rejoin(events) is anew
        assert view.usage.tokens_in == 1010
        assert view.usage.whole_cost()["cost_usd"] == pytest.approx(0.85)
        assert view.more, "a limit reached meanwhile offers the way on"


@pytest.mark.parametrize(
    ("agent", "shown", "version"),
    [
        (SimpleNamespace(_turn_index=1, _branch_id=1), "old", (1, 2)),
        (SimpleNamespace(_branch_view={1: 1}), "old", (1, 2)),
        (SimpleNamespace(_branch_view={}), "new", (2, 2)),
        (None, "new", (2, 2)),
    ],
    ids=["local agent", "remote proxy", "remote proxy on latest", "no agent"],
)
async def test_resumed_history_shows_the_selected_version(agent, shown, version):
    view = _View()
    view.usage = SimpleNamespace()
    output = KtuiOutput(_shell(), view, agent)
    events = [
        {
            "type": "user_input",
            "content": content,
            "event_id": branch,
            "turn_index": 1,
            "branch_id": branch,
        }
        for branch, content in ((1, "old"), (2, "new"))
    ]
    await output.on_resume(events)
    users = [args[1] for args in view.rendered if args[0] == "user_message"]
    assert (users, view.versions) == ([shown], {1: version})


async def test_resumed_history_names_who_gave_the_copy(app):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    typed = {"type": "user_input", "branch_id": 1}
    events = [
        {
            **typed,
            "content": "hi",
            "event_id": 1,
            "turn_index": 1,
            "written_by": "mira",
        },
        {**typed, "content": "ho", "event_id": 2, "turn_index": 2},
    ]
    await KtuiOutput(_shell(), view, None).on_resume(events)
    app.sync()
    rows = [row.split() for row in app.screen() if row.strip()]
    said = [row for row in rows if {"mira", "hi", "ho"} & {*row}]
    assert [word for row in said for word in row if word.isalpha()] == [
        "mira",
        "hi",
        "ho",
    ]


async def test_resumed_history_shows_how_a_turn_failed():
    view = _View()
    view.usage = SimpleNamespace()
    output = KtuiOutput(_shell(), view, None)
    events = [
        {"type": "user_input", "content": "go"},
        {"type": "text", "content": "trying"},
        {
            "type": "processing_error",
            "error_type": "Stopped",
            "error": "refused [10] times",
        },
        {"type": "processing_end"},
    ]
    await output.on_resume(events)
    drawn = [args[:2] for args in view.rendered if args[0] in ("text", "error")]
    assert drawn == [("text", "trying"), ("error", "Stopped: refused [10] times")]


def test_a_question_beside_the_conversation_is_named_by_what_was_asked():
    view = _View()
    output = KtuiOutput(_shell(), view)
    asked = {"job_id": "agent_fork_1", "title": "What is it?"}
    held = {"code": "cost_reached", "more": True}

    def tell(kind, detail="", **data):
        output.on_activity_with_metadata(kind, detail, {**asked, **data})
        return " ".join(str(part) for part in view.rendered.pop())

    said = [tell("btw_started"), tell("btw_result", "A stone.", status="done")]
    assert not view.more
    said += [tell("btw_result", "", error="the limit", stop_parts=held)]
    assert view.more == "agent_fork_1" and view.may_allow_more
    said += [tell("btw_started")]
    assert not view.more
    assert all("What is it?" in line and "agent_fork_1" not in line for line in said)
    # Where the turn itself ended at the limit, that is what goes on.
    view.more = True
    tell("btw_result", "", error="the limit", stop_parts=held)
    tell("btw_started")
    assert view.more is True
    assert view.rendered == [] and list(view.jobs) == [
        "bash_6ebd80",
        "read_fbce44",
        "keep_1",
    ]
