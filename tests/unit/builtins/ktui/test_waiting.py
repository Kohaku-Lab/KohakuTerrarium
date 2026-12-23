"""What waits for a creature in ktui, and where it shows once a turn took it."""

import time
from types import SimpleNamespace

import pytest
from kohakutui import App

from kohakuterrarium.builtins.ktui.output import KtuiOutput
from kohakuterrarium.builtins.ktui.replay import replay
from kohakuterrarium.builtins.ktui.view import WAITING_ROWS, CreatureView


@pytest.fixture
def app():
    app = App(backend="test", size=(90, 30), interrupt="event").start()
    yield app
    app.stop()


def _until(read, wanted, budget: float = 5.0) -> str:
    deadline = time.monotonic() + budget
    while True:
        seen = "\n".join(read())
        if wanted(seen):
            return seen
        assert time.monotonic() < deadline, seen
        time.sleep(0.02)


def _order(seen: str, *words: str) -> list[str]:
    assert all(word in seen for word in words), seen
    return sorted(words, key=seen.index)


def _waiting(kind: str, wid: str, preview: str, **more) -> dict:
    return {"id": wid, "kind": kind, "preview": preview, **more}


TAKEN = [
    ("wire_inbound", {"from": "alice", "content_preview": "look here"}),
    ("trigger_fired", {"channel": "team", "sender": "carol", "content": "news"}),
]


def test_waiting_events_stand_in_the_live_region_and_not_in_the_reply(app):
    view = CreatureView(app, "bob", "bob")
    output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
    view.render("queue_add", "mine", "typed here")
    view.render("text", "half of ")
    output.on_activity_with_metadata(
        "event_queue",
        "",
        {
            "waiting": [
                _waiting("message", "e1", "look here", **{"from": "alice"}),
                _waiting("user", "mine", "typed here"),
                _waiting("channel", "e2", "news", channel="team", **{"from": "carol"}),
                _waiting("job", "e3", "bash[1]"),
            ]
        },
    )
    seen = _until(app.screen, lambda s: "bash[1]" in s)
    assert "waiting · alice: look here" in seen
    assert "waiting · #team · carol: news" in seen
    assert "waiting · result of bash[1]" in seen
    assert seen.count("typed here") == 1, "a message of one's own has one row"
    assert view.queued_count == 4

    output.on_activity_with_metadata("event_queue", "", {"waiting": []})
    view.render("text", "a sentence")
    view.render("assistant_end")
    for kind, metadata in TAKEN:
        output.on_activity_with_metadata(kind, "", metadata)
    view.render("text", "the answer")
    view.render("assistant_end")
    _until(app.screen, lambda s: "waiting ·" not in s)
    seen = _until(app.history, lambda s: "the answer" in s)
    words = ("half of a sentence", "← alice: look here", "#team · carol: news")
    assert _order(seen, "the answer", *words) == [*words, "the answer"]


def test_many_waiting_events_take_few_rows_and_leave_with_the_creature(app):
    view = CreatureView(app, "bob", "bob")
    view.wait_for([_waiting("trigger", f"e{i}", f"tick {i}") for i in range(20)])
    seen = _until(app.screen, lambda s: "more waiting" in s)
    assert seen.count("waiting · trigger: tick") == WAITING_ROWS
    assert f"{20 - WAITING_ROWS} more waiting" in seen
    view.set_focused(False)
    _until(app.screen, lambda s: "tick" not in s)
    view.set_focused(True)
    _until(app.screen, lambda s: "tick 0" in s)


def test_background_work_that_ends_while_a_reply_is_written_follows_it(app):
    view = CreatureView(app, "bob", "bob")
    view.render("text", "first half ")
    view.render("tool_end", "bg_1", "build", "built well", "", 2.0)
    view.render("text", "second half")
    view.render("assistant_end")
    view.render("divider", "end")
    seen = _until(app.history, lambda s: "end" in s and "build" in s)
    assert _order(seen, "build", "first half second half") == [
        "first half second half",
        "build",
    ]


def test_a_resumed_history_shows_taken_events_at_the_same_place(app):
    view = CreatureView(app, "bob", "bob")
    rows = [
        {"type": "user_input", "content": "go"},
        {"type": "text_chunk", "content": "round one"},
        {"type": "activity:wire_inbound", **TAKEN[0][1]},
        {
            "type": "inbound_message",
            "content": "[team] carol: news",
            "notice": {"activity": "trigger_fired", **TAKEN[1][1]},
        },
        {"type": "background_result", "job_id": "b", "label": "bash[1]"},
        {"type": "text_chunk", "content": "round two"},
    ]
    replay(view, [{**row, "event_id": i} for i, row in enumerate(rows, 1)])
    seen = _until(app.history, lambda s: "resume complete" in s)
    words = ("round one", "← alice: look here", "#team · carol: news", "delivered")
    assert _order(seen, "round two", *words) == [*words, "round two"]
